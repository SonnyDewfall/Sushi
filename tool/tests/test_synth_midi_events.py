"""What mda JX10 and DX10 do with a pitch bend on another MIDI channel, and
JX10 with a Program Change (midi.md, "Open until the pickup is here").

A synth channel hands its synth every string's notes on that string's MIDI
channel (Sushi's keyboard connections keep the channel, and its LV2 wrapper
writes it into the MIDI the plugin gets). In Mono mode each string's bend is
on its own channel too, so a synth that keeps the strings' bends apart has
to read the channel. Sushi's offline config cannot send a bend or a Program
Change (its `events` are notes and parameter changes, events_schema.json),
so each plugin is run here on its own through lilv, as a host that writes
the MIDI bytes Sushi's wrapper would: a note on channel 0, another on
channel 1, and a bend on channel 1. Pitch is read from the spectrum.

Read in mda-lv2 1.2.10's source (src/mdaJX10.cpp and src/mdaDX10.cpp,
`processEvent`: `switch(midiData[0] & 0xf0)`, "all channels"), and shown
here:

- JX10 keeps one bend for every note: a bend on channel 1 moves the note
  on channel 0 as much as its own.
- DX10 also ignores the channel, and applies a bend only to a note as it
  starts: a held note does not move, and a note started on channel 0
  after a bend on channel 1 starts bent.
- A Program Change to JX10 (below its 64 programs) changes a held note's
  sound to that program's, and JX10 has no output control port to tell its
  host: a host's controls (Sushi's parameters, the desk) still show the old
  program's values. One to the program it is on, or past its last, changes
  nothing.

So per-string bend (#288) needs a synth that reads the channel, or an
instance per string, and none of this depends on the pickup. Slow, as the
other renders: it needs lilv and Ubuntu's mda-lv2, which CI's rig container
has; it skips where they are not installed.
"""

from __future__ import annotations

import ctypes
import struct

import pytest

JX10 = "http://drobilla.net/plugins/mda/JX10"
DX10 = "http://drobilla.net/plugins/mda/DX10"
RATE = 48000
BLOCK = 256
A2, E4, A3 = 45, 64, 57
WHOLE_TONE = 2 ** (2 / 12)


class Host:
    """One plugin instance, its controls at their defaults (or as given by
    symbol), MIDI in, the left output kept; played once."""

    def __init__(self, uri: str, **controls: float):
        self.lilv = lilv = pytest.importorskip("lilv")
        self.np = np = pytest.importorskip("numpy")
        # The world is kept as long as the instance is, which is freed first
        # (`play`): lilv's library goes with the world, and the instance's
        # cleanup is in it.
        self.world = world = lilv.World()
        world.load_all()
        plugin = world.get_all_plugins().get_by_uri(world.new_uri(uri))
        if plugin is None:
            pytest.skip(f"{uri} is not installed (Ubuntu's mda-lv2)")
        self.uris = uris = {}  # the map's closure holds the dict, not self: no cycle for the collector

        def urid(_handle, uri_bytes):
            return uris.setdefault(uri_bytes, len(uris) + 1)

        self._map_fn = lilv.LV2_URID_Map._fields_[1][1](urid)
        self._map = lilv.LV2_URID_Map(None, self._map_fn)
        self._feature = lilv.LV2_Feature(b"http://lv2plug.in/ns/ext/urid#map",
                                         ctypes.cast(ctypes.pointer(self._map), ctypes.c_void_p))
        self._features = (ctypes.POINTER(lilv.LV2_Feature) * 2)(ctypes.pointer(self._feature), None)
        self.instance = lilv.Instance(plugin, RATE, self._features)
        is_a = {name: world.new_uri(u) for name, u in (
            ("control", lilv.LILV_URI_CONTROL_PORT), ("audio", lilv.LILV_URI_AUDIO_PORT),
            ("atom", lilv.LILV_URI_ATOM_PORT), ("input", lilv.LILV_URI_INPUT_PORT),
            ("output", lilv.LILV_URI_OUTPUT_PORT))}
        self.buffers = []
        self.out = None
        self.output_controls = 0
        for i in range(plugin.get_num_ports()):
            port = plugin.get_port_by_index(i)
            if port.is_a(is_a["control"]) and port.is_a(is_a["input"]):
                symbol = str(port.get_symbol())
                value = controls.pop(symbol, None)
                buf = np.array([float(port.get_range()[0]) if value is None else value], dtype=np.float32)
            elif port.is_a(is_a["control"]):
                self.output_controls += 1
                buf = np.zeros(1, dtype=np.float32)
            elif port.is_a(is_a["audio"]):
                buf = np.zeros(BLOCK, dtype=np.float32)
                if self.out is None:
                    self.out = buf
            elif port.is_a(is_a["atom"]):
                buf = np.zeros(8192, dtype=np.uint8)
                self.events = buf
            else:
                buf = None
            self.buffers.append(buf)
            self.instance.connect_port(i, buf)
        assert not controls, f"no such control: {controls}"
        self.sequence = self.uris.setdefault(b"http://lv2plug.in/ns/ext/atom#Sequence", len(self.uris) + 1)
        self.midi = self.uris.setdefault(b"http://lv2plug.in/ns/ext/midi#MidiEvent", len(self.uris) + 1)
        self.instance.activate()

    def __del__(self):
        self.instance = None  # before the world, whatever the order its attributes go in

    def play(self, seconds: float, events: list[tuple[float, bytes]]):
        """The left output over `seconds`, with each (time in s, MIDI bytes)
        given at its frame."""
        np = self.np
        out, pending = [], sorted((int(t * RATE), data) for t, data in events)
        for at in range(0, int(seconds * RATE), BLOCK):
            body = b""
            while pending and pending[0][0] < at + BLOCK:
                frame, data = pending.pop(0)
                event = struct.pack("<qII", frame - at, len(data), self.midi) + data
                body += event + b"\0" * (-len(event) % 8)
            sequence = struct.pack("<IIII", 8 + len(body), self.sequence, 0, 0) + body
            self.events[:len(sequence)] = np.frombuffer(sequence, dtype=np.uint8)
            self.instance.run(BLOCK)
            out.append(self.out.copy())
        self.instance.deactivate()
        self.instance = None  # freed now, while its library is loaded
        return np.concatenate(out)


def strength(np, x, start, end, hz):
    """The spectrum's peak within 3% of `hz`, over `start` to `end` s."""
    segment = x[int(start * RATE):int(end * RATE)]
    spectrum = np.abs(np.fft.rfft(segment * np.hanning(len(segment)), n=1 << 18))
    freqs = np.fft.rfftfreq(1 << 18, 1 / RATE)
    return float(spectrum[(freqs > hz * 0.97) & (freqs < hz * 1.03)].max())


def hz(note: int) -> float:
    return 440.0 * 2 ** ((note - 69) / 12)


def note_on(channel: int, note: int) -> bytes:
    return bytes([0x90 | channel, note, 100])


def bend_up(channel: int) -> bytes:
    return bytes([0xE0 | channel, 0x7F, 0x7F])  # 8191: the top of the wheel


def held(np, x, start, end, note):
    """How a note held over `start` to `end` s sounds: at its pitch, or a
    whole tone up."""
    return strength(np, x, start, end, hz(note)), strength(np, x, start, end, hz(note) * WHOLE_TONE)


@pytest.mark.slow
def test_jx10_bends_every_note_whatever_channel_the_bend_is_on():
    """A2 on channel 0 and E4 on channel 1, then channel 1's bend at the top:
    both notes go up a whole tone (JX10's range is fixed at 2). One oscillator
    and the filter open, so each note is a clean peak."""
    host = Host(JX10, osc_mix=0.0, vcf_freq=1.0)
    np = host.np
    x = host.play(2.0, [(0.0, note_on(0, A2)), (0.0, note_on(1, E4)), (1.0, bend_up(1))])
    for note in (A2, E4):
        plain, bent = held(np, x, 0.4, 0.9, note)
        assert plain > 50 * bent, f"note {note} before the bend: {plain:.1f} at pitch, {bent:.1f} a tone up"
        plain, bent = held(np, x, 1.4, 1.9, note)
        assert bent > 50 * plain, (
            f"note {note} after channel 1's bend: {plain:.1f} at pitch, {bent:.1f} a tone up; "
            "if channel 0's note no longer moves, JX10 now keeps each channel's bend apart")


@pytest.mark.slow
def test_dx10_bends_only_a_note_that_starts_after_the_bend_on_any_channel():
    """A2 on channel 0 held; channel 1's bend at the top at 0.5 s; E4 on
    channel 0 at 1 s. The held A2 does not move; the E4 starts a whole tone
    up, though its channel had no bend. Compared with the same notes and no
    bend, since DX10's default program does not sound at the note's own
    pitch."""
    host = Host(DX10)
    np = host.np
    notes = [(0.0, note_on(0, A2)), (1.0, note_on(0, E4))]
    bent_run = host.play(2.0, notes + [(0.5, bend_up(1))])
    plain_run = Host(DX10).play(2.0, notes)
    assert np.abs(bent_run[:RATE] - plain_run[:RATE]).max() < 1e-6, "the held A2 moved with the bend"
    pitch = max(((f, strength(np, plain_run, 1.3, 1.8, f)) for f in np.arange(300.0, 450.0, 0.5)),
                key=lambda p: p[1])[0]
    plain = strength(np, bent_run, 1.3, 1.8, pitch)
    bent = strength(np, bent_run, 1.3, 1.8, pitch * WHOLE_TONE)
    assert bent > 20 * plain, (
        f"E4 on channel 0 after channel 1's bend: {plain:.1f} where it sounds unbent ({pitch} Hz), "
        f"{bent:.1f} a tone up")


@pytest.mark.slow
def test_a_program_change_to_jx10_changes_its_sound_and_nothing_tells_the_host():
    """A held A3; a Program Change at 1 s. To program 5 (of 64), what is heard
    changes, with every control port as it was; to program 0, the one it is
    on, or to 80, past its last, nothing changes. JX10 has no output control
    port, so a host's knobs keep the old program's values."""
    np = pytest.importorskip("numpy")
    note = [(0.0, note_on(0, A3))]
    alone = Host(JX10).play(2.0, note)
    for program, changes in ((5, True), (0, False), (80, False)):
        host = Host(JX10)
        before = [b.copy() for b in host.buffers if b is not None and b.dtype == np.float32 and b.size == 1]
        x = host.play(2.0, note + [(1.0, bytes([0xC0, program]))])
        after = [b for b in host.buffers if b is not None and b.dtype == np.float32 and b.size == 1]
        assert all((b == a).all() for b, a in zip(before, after))
        assert np.abs(x[:RATE] - alone[:RATE]).max() == 0.0
        moved = float(np.abs(x[RATE:] - alone[RATE:]).max())
        assert (moved > 0.05) is changes, f"program {program}: the sound moved by {moved}"
        assert host.output_controls == 0, "JX10 now reports its controls back: a program change may show"
