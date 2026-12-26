"""Keep that (#225): the recorder's buffer of what was just played.

Three layers, as the recorder's own tests have. The machine file's
`recorder:` setting. The buffer (`keep.KeepBuffer`) on a small plan, fed
blocks that count frames, so what a keep writes can be read back frame by
frame. Then the recorder's core planning real takes from real files (the
two-channel rig of test_record_session), with only the engines stood in:
`Held`, which captures when a test plays it.

NOT run, and not claimed: a buffer under `pw-jack` against a live PipeWire,
its xruns over an evening, its memory on the rig, how long a keep takes to
write while playing, a pedal press. Those are the owner's checks (keep.py).
"""

from __future__ import annotations

import json
import os
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

np = pytest.importorskip("numpy")

from sushi_rig import recorder_process  # noqa: E402
from sushi_rig.capture import CaptureError  # noqa: E402
from sushi_rig.keep import COUNTERS, KeepBuffer, SharedEngine, kept_columns  # noqa: E402
from sushi_rig.machine import KEEP_SECONDS, MachineSpec  # noqa: E402
from sushi_rig.recorder_process import RecorderCore, RequestError, parse_request  # noqa: E402
from sushi_rig.rigfile import load_rig  # noqa: E402
from sushi_rig.signals import read_wav  # noqa: E402
from sushi_rig.take import DRY, PROCESSED, Stem, check_take, load_take, take_summary  # noqa: E402

from test_record_session import MACHINE, TWO_CHANNELS, config_of, write  # noqa: E402
from ui_fake import FakeClock, Pushing  # noqa: E402
from sushi_rig.rig import QUANTUM  # noqa: E402


# --------------------------------------------------------------------------- #
# A stand-in for the JACK side
# --------------------------------------------------------------------------- #

class Held:
    """A capture engine that pushes only when a test plays it (`play`), with
    counters a test moves (`counts`), as `CaptureEngine.counters` reads a
    running pump's. Every one made is in `made`."""

    made: list = []
    refuse: Exception | None = None

    def __init__(self, rate, quantum):
        self.rate, self.quantum = rate, quantum
        self.push = None
        self.stems = None
        self.columns = 0
        self.frame = 0
        self.stopped = 0
        self.counts = {**dict.fromkeys(COUNTERS, 0), "blocks": 0, "error": "",
                       "slowest_callback_us": 120.0, "sources": {"in": "out"}}
        Held.made.append(self)

    def start(self, stems, push):
        if Held.refuse is not None:
            error, Held.refuse = Held.refuse, None
            raise error
        self.stems, self.push = stems, push
        self.columns = sum(n for _, n in stems)

    def play(self, blocks=1, *, silent=()):
        """`blocks` blocks of the quantum, each column carrying the frame's
        number plus one (so no frame is zero), the master's columns positive
        and the others negative; a column in `silent` carries zeros."""
        for _ in range(blocks):
            frames = np.arange(self.frame + 1, self.frame + 1 + self.quantum, dtype=np.float32)
            block = np.repeat(frames[:, None], self.columns, axis=1)
            block[:, :-2] *= -1
            for column in silent:
                block[:, column] = 0
            self.frame += self.quantum
            self.counts["blocks"] += 1
            self.push(block)

    def counters(self):
        return dict(self.counts, sources=dict(self.counts["sources"]))

    def stop(self):
        self.stopped += 1
        self.push = None
        return self.counters()


@pytest.fixture(autouse=True)
def _held_is_fresh():
    Held.made = []
    Held.refuse = None
    Pushing.refuse = None
    yield


def plan_of(stems, rate=1000, quantum=10, takes_dir=None):
    return SimpleNamespace(stems=tuple(stems), sample_rate=rate, quantum=quantum,
                           takes_dir=takes_dir, config={}, rig_path=None)


GUITAR = (Stem("guitar", PROCESSED, "sushi:audio_output_0"), 1)
GUITAR_DRY = (Stem("guitar", DRY, "iface:capture_AUX0"), 1)
MASTER = (Stem("master", PROCESSED, "sushi:audio_output_2"), 2)
STEMS = (GUITAR, GUITAR_DRY, MASTER)  # four columns, the master's two last


def buffer_of(mode="stems", seconds=2, **kw):
    engine = Held(1000, 10)
    # A clock the test moves, so a slow run is never taken for a stalled
    # capture (`KeepBuffer.stalled`).
    kw.setdefault("clock", FakeClock())
    buffer = KeepBuffer(plan_of(STEMS), mode, seconds, engine, poll_s=None, in_flight=10, **kw)
    buffer.start()
    return buffer, engine


def paths_for(tmp_path, buffer):
    return {stem.filename: tmp_path / stem.filename for stem, _ in buffer.stems}


def frames_in(path):
    return read_wav(path).samples


# --------------------------------------------------------------------------- #
# The machine file
# --------------------------------------------------------------------------- #

def machine_with(tmp_path, recorder_text):
    return MachineSpec.load(write(tmp_path / "box.yaml", MACHINE + recorder_text))


@pytest.mark.parametrize("text, setting", [
    ("", ("off", KEEP_SECONDS)),
    ("recorder:\n  keep: off\n", ("off", KEEP_SECONDS)),
    ("recorder:\n  keep: mix\n", ("mix", 90)),
    ("recorder:\n  keep: stems\n  keep_seconds: 60\n", ("stems", 60)),
    ("recorder:\n  keep: mix\n  keep_seconds: 120\n", ("mix", 120)),
])
def test_keep_is_off_unless_the_machine_file_says_mix_or_stems(tmp_path, text, setting):
    machine = machine_with(tmp_path, text)
    assert machine.validate() == []
    assert machine.keep_setting() == setting


@pytest.mark.parametrize("text, said", [
    ("recorder: mix\n", "recorder must be a mapping"),
    ("recorder:\n  keep: all\n", "keep must be off, mix or stems (got 'all')"),
    ("recorder:\n  keep: mix\n  keep_seconds: 59\n", "keep_seconds must be a whole number of seconds from 60 to 120"),
    ("recorder:\n  keep: mix\n  keep_seconds: 121\n", "(got 121)"),
    ("recorder:\n  keep: mix\n  keep_seconds: 90.5\n", "(got 90.5)"),
    ("recorder:\n  keep: mix\n  keep_seconds: true\n", "(got True)"),
    ("recorder:\n  keep: mix\n  seconds: 90\n", "recorder: unknown key 'seconds'"),
])
def test_a_recorder_setting_the_schema_does_not_allow_is_named_and_keeps_nothing(tmp_path, text, said):
    machine = machine_with(tmp_path, text)
    assert any(said in problem for problem in machine.validate()), machine.validate()
    assert machine.keep_setting() == ("off", KEEP_SECONDS)


# --------------------------------------------------------------------------- #
# The buffer
# --------------------------------------------------------------------------- #

def test_mix_keeps_the_master_alone_and_stems_keeps_every_column():
    assert kept_columns(STEMS, "mix") == ([MASTER], 2, 4)
    assert kept_columns(STEMS, "stems") == (list(STEMS), 0, 4)
    with pytest.raises(CaptureError, match="no master stem last"):
        kept_columns((MASTER, GUITAR), "mix")


def test_a_keep_holds_the_last_seconds_oldest_first_after_the_history_has_wrapped(tmp_path):
    buffer, engine = buffer_of("stems", seconds=2, margin_s=1.0)  # 3000 frames of history
    engine.play(700)  # 7000 frames: wrapped twice and then some
    start, end = buffer.window()
    assert (start, end) == (5000, 7000)
    written, error = buffer.save(paths_for(tmp_path, buffer), start, end)
    assert (written, error) == (2000, "")
    master = frames_in(tmp_path / "master.wav")
    assert master.shape == (2000, 2)
    assert master[:, 0].tolist() == list(range(5001, 7001)), "frames 5000..6999, in order"
    assert frames_in(tmp_path / "guitar-dry.wav")[:, 0].tolist() == [-f for f in range(5001, 7001)]


def test_a_keep_shortly_after_arming_holds_only_what_was_played(tmp_path):
    buffer, engine = buffer_of("mix", seconds=2)
    engine.play(25)
    start, end = buffer.window()
    assert (start, end) == (0, 250) and buffer.status()["held_s"] == 0.2
    assert buffer.status()["state"] == "filling"
    written, _ = buffer.save(paths_for(tmp_path, buffer), start, end)
    assert written == 250 and list(paths_for(tmp_path, buffer)) == ["master.wav"]
    assert frames_in(tmp_path / "master.wav")[:, 1].tolist() == list(range(1, 251))
    engine.play(200)
    assert buffer.status()["state"] == "ready" and buffer.status()["held_s"] == 2.0


def test_the_witnesses_are_counted_for_the_kept_window_alone():
    """An xrun and a silent column long before the window are not the
    window's; the same inside it are, once each, at where they happened."""
    buffer, engine = buffer_of("stems", seconds=2)
    engine.play(10)
    engine.play(1, silent=[0])  # guitar.wav goes silent at frame 100: before the window
    engine.counts["xruns"] += 3
    buffer.poll()
    engine.play(290)  # 3010 frames in all: the window is the last 2000
    engine.play(1, silent=[3])  # master.wav[1] goes silent at frame 3010
    engine.counts["xruns"] += 1
    engine.counts["quantum_changes"] += 2
    engine.counts["skipped_blocks"] += 1
    engine.counts["skipped_frames"] += 10
    buffer.poll()
    engine.play(98)
    start, end = buffer.window()
    assert (start, end) == (2000, 4000)
    capture = buffer.window_capture(start, end - start, "")
    assert capture["silent_blocks"] == {"master.wav[1]": {"count": 1, "first_at_seconds": 1.01}}
    engine_said = capture["engine"]
    assert (engine_said["xruns"], engine_said["quantum_changes"]) == (1, 2)
    assert (engine_said["skipped_blocks"], engine_said["skipped_frames"]) == (1, 10)
    assert engine_said["errors"] == 0 and engine_said["error"] == ""
    assert capture["lost_frames"] == 0 and capture["error"] == ""


def test_an_engine_error_in_the_window_is_said_and_one_before_it_is_not():
    buffer, engine = buffer_of("mix", seconds=2)
    engine.counts.update(errors=1, error="ValueError: before")
    buffer.poll()
    engine.play(400)
    start, end = buffer.window()
    assert buffer.window_capture(start, end - start, "")["engine"]["error"] == ""
    engine.counts.update(errors=2, push_errors=1)
    start, end = buffer.window()
    capture = buffer.window_capture(start, end - start, "")
    assert capture["engine"]["errors"] == 1 and capture["engine"]["push_errors"] == 1
    assert capture["engine"]["error"] == "ValueError: before", "the engine's first error, as its account keeps it"


def test_a_window_whose_silence_marks_were_written_over_says_so():
    buffer, engine = buffer_of("stems", seconds=2, max_silent_marks=4)
    for _ in range(6):
        engine.play(1)
        engine.play(1, silent=[0])
    capture = buffer.window_capture(0, buffer.end, "")
    assert capture["silent_blocks_incomplete"] is True
    assert capture["silent_blocks"]["guitar.wav"]["count"] == 4


def test_a_keep_overtaken_by_playing_is_cut_where_it_was_and_says_so(tmp_path, monkeypatch):
    """The write gains on the overwrite front only if it is faster than real
    time; here every chunk written lets two seconds be played, so the front
    reaches the frames being kept and the take stops there."""
    buffer, engine = buffer_of("mix", seconds=2, margin_s=1.0)
    engine.play(300)
    start, end = buffer.window()
    from sushi_rig import signals

    real_write = signals.WavWriter.write

    def slow(self, block):
        real_write(self, block)
        engine.play(80)  # 0.8 s played while 0.5 s was written

    monkeypatch.setattr(signals.WavWriter, "write", slow)
    written, error = buffer.save(paths_for(tmp_path, buffer), start, end)
    assert 0 < written < end - start and "wrote over what was being kept" in error
    master = frames_in(tmp_path / "master.wav")
    assert len(master) == written
    assert master[:, 0].tolist() == list(range(start + 1, start + 1 + written)), "nothing written over is kept"


def test_a_take_sharing_the_buffers_client_gets_every_block_and_its_own_account():
    buffer, engine = buffer_of("mix", seconds=2)
    engine.play(5)
    got = []
    engine.counts["xruns"] = 4
    shared = SharedEngine(buffer)
    assert SharedEngine.fits(buffer, plan_of(STEMS)) and not SharedEngine.fits(buffer, plan_of(STEMS[1:]))
    shared.start(STEMS, lambda block: got.append(block.copy()) or len(block))
    engine.play(3)
    engine.counts["xruns"] = 5
    account = shared.stop()
    engine.play(2)
    assert [b.shape for b in got] == [(10, 4)] * 3, "the whole block, every column, while attached"
    assert got[0][0].tolist() == [-51, -51, 51, 51]
    assert account["xruns"] == 1 and account["blocks"] == 3 and account["client"] == "sushi-rig-keep"
    assert buffer.end == 100, "the history carried on throughout"
    with pytest.raises(CaptureError, match="other stems"):
        SharedEngine(buffer).start(STEMS[1:], lambda block: 0)


# --------------------------------------------------------------------------- #
# The recorder's core
# --------------------------------------------------------------------------- #

KEEP_MIX = "recorder:\n  keep: mix\n  keep_seconds: 60\n"


@pytest.fixture
def closing():
    """`closing(recorder)`: the recorder, closed as the recorder process
    closes it at its end (`RecorderCore.close`) once the test is done, and
    then no keep buffer watcher (`keep-marks`) or take writer
    (`recorder-writer`) the test started is left running. Left, a
    watcher polled on for the rest of the run (#470's review). Asked for
    after `monkeypatch`, so it closes with the test's patches still on."""
    names = ("keep-marks", "recorder-writer")

    def alive():
        return {t for t in threading.enumerate() if t.name in names and t.is_alive()}

    before, made = alive(), []

    def register(recorder):
        made.append(recorder)
        return recorder

    yield register
    for recorder in made:
        recorder.close()
    assert alive() - before == set(), "a keep buffer's watcher or a take's writer outlived the recorder's close"


@pytest.fixture
def duo(tmp_path):
    """The two-channel rig, its config, a machine file with `recorder: keep`
    as a test writes it, and where takes go: a run as the agent sends it."""
    rig_path = write(tmp_path / "config" / "rigs" / "duo.yaml", TWO_CHANNELS)
    write(tmp_path / "config" / "rigs" / "solo.yaml", TWO_CHANNELS.replace("name: duo", "name: solo"))
    machine_path = write(tmp_path / "machines" / "box.yaml", MACHINE)
    config = config_of(load_rig(rig_path))
    config.setdefault("_meta", {})["source"] = "config/rigs/duo.yaml"
    config_path = write(tmp_path / "run" / "rigs" / "duo.json", json.dumps(config))
    return {"root": str(tmp_path), "rig": str(rig_path), "config": str(config_path),
            "machine": str(machine_path), "takes_dir": str(tmp_path / "takes")}


def keep_in(run, text):
    """The run's machine file with `text` as its `recorder:`, and a stamp
    that differs from the last, as an edit an instant later would have."""
    path = Path(run["machine"])
    path.write_text(MACHINE + text)
    stat = path.stat()
    os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000))


def core(clock=None):
    return RecorderCore(engine=Pushing, keep_engine=Held, clock=clock or FakeClock(), say=lambda m: None,
                        now=lambda: datetime(2026, 12, 11, 21, 0, 0, tzinfo=timezone.utc))


def asked(recorder, request):
    return recorder.handle(parse_request(json.dumps(request).encode()))


@pytest.mark.parametrize("line, said", [
    (b'{"op": "arm"}', "arm needs the run's files"),
    (b'{"op": "arm", "run": {}, "name": "x"}', "arm does not take name"),
    (b'{"op": "keep", "name": "x"}', "keep needs the run's files"),
    (b'{"op": "keep", "run": {}}', "keep needs a take name"),
])
def test_arm_and_keep_take_the_run_and_keep_a_name(line, said):
    with pytest.raises(RequestError, match=said):
        parse_request(line)


@pytest.mark.parametrize("text", ["", "recorder:\n  keep: off\n", "recorder:\n  keep_seconds: 60\n"])
def test_with_keep_off_nothing_is_armed_no_client_no_ports(duo, text):
    """Off is the default: an arm, a status, a take and a keep all leave the
    keep engine unmade, so no client is opened and no port registered."""
    keep_in(duo, text)
    recorder = core()
    armed = asked(recorder, {"op": "arm", "run": duo})
    assert armed["keep"]["state"] == "off" and "recorder: keep turns it on" in armed["keep"]["reason"]
    assert asked(recorder, {"op": "status", "run": duo})["keep"]["state"] == "off"
    asked(recorder, {"op": "start", "name": "riff", "run": duo, "amp": None})
    assert asked(recorder, {"op": "status", "run": duo})["keep"]["state"] == "off"
    asked(recorder, {"op": "stop"})
    refused = asked(recorder, {"op": "keep", "name": "that", "run": duo, "amp": None})
    assert (refused["ok"], refused["code"]) == (False, "not_armed")
    assert Held.made == [], "a keep engine was made with keep off"
    assert not (Path(duo["takes_dir"]) / "that").exists()


def test_a_keep_shortly_after_arming_is_a_whole_take_that_says_it_was_kept(duo, closing):
    keep_in(duo, KEEP_MIX)
    recorder = closing(core())
    armed = asked(recorder, {"op": "arm", "run": duo})
    assert armed["keep"] == {"state": "filling", "mode": "mix", "length_s": 60, "held_s": 0.0,
                             "stems": ["master.wav"]}
    (engine,) = Held.made
    assert [stem.filename for stem, _ in engine.stems] == ["guitar.wav", "guitar-dry.wav", "keys.wav",
                                                          "keys-dry.wav", "master.wav"], "every stem captured"
    engine.play(96000 // QUANTUM)  # 2 s
    kept = asked(recorder, {"op": "keep", "name": "that-riff", "run": duo, "amp": None})
    assert kept["ok"] and kept["kept"] is True and kept["problems"] == [] and kept["complete"] is True
    assert kept["seconds"] == 2.0 and kept["mode"] == "mix" and [s["file"] for s in kept["stems"]] == ["master.wav"]
    assert kept["recording"] is None and kept["said"] == "kept that-riff: 2.0 s"
    take = load_take(Path(duo["takes_dir"]) / "that-riff")
    assert check_take(take) == []
    assert take.metadata["kept"] == {"seconds": 2.0, "mode": "mix"}
    assert take_summary(take.folder)["kept"] == {"seconds": 2.0, "mode": "mix"}
    assert take.metadata["recorded_at"] == "2026-12-11T20:59:58+00:00", "when the playing it holds began"
    assert take.metadata["capture"]["engine"]["client"] == "sushi-rig-keep"
    master = read_wav(take.folder / "master.wav").samples
    assert master[:, 0].tolist() == list(range(1, 96001))
    assert asked(recorder, {"op": "status", "run": duo})["keep"]["held_s"] == 2.0, "the buffer carries on"


def test_stems_keeps_every_stem_a_take_records(duo, closing):
    keep_in(duo, "recorder:\n  keep: stems\n  keep_seconds: 60\n")
    recorder = closing(core())
    asked(recorder, {"op": "arm", "run": duo})
    Held.made[0].play(10)
    kept = asked(recorder, {"op": "keep", "name": "all-of-it", "run": duo, "amp": None})
    assert [s["file"] for s in kept["stems"]] == ["guitar.wav", "guitar-dry.wav", "keys.wav", "keys-dry.wav",
                                                 "master.wav"]
    assert kept["problems"] == []


def test_a_switch_to_another_rig_starts_the_buffer_again_empty(duo, closing):
    keep_in(duo, KEEP_MIX)
    recorder = closing(core())
    asked(recorder, {"op": "arm", "run": duo})
    Held.made[0].play(100)
    asked(recorder, {"op": "arm", "run": duo})  # nothing changed: the same buffer
    assert len(Held.made) == 1 and Held.made[0].stopped == 0
    config = Path(duo["config"])
    saved = json.loads(config.read_text())
    saved["_meta"]["saved"] = "later"
    config.write_text(json.dumps(saved))  # a SAVE: the same rig, so the same buffer, its config refreshed
    assert asked(recorder, {"op": "arm", "run": duo})["keep"]["held_s"] == round(100 * QUANTUM / 48000, 1)
    assert len(Held.made) == 1 and Held.made[0].stopped == 0
    assert recorder._keep.plan.config["_meta"]["saved"] == "later"
    switched = {**duo, "rig": str(Path(duo["root"]) / "config" / "rigs" / "solo.yaml")}
    armed = asked(recorder, {"op": "arm", "run": switched})
    assert len(Held.made) == 2 and Held.made[0].stopped == 1, "the old rig's client closed"
    assert armed["keep"]["held_s"] == 0.0
    refused = asked(recorder, {"op": "keep", "name": "x", "run": switched, "amp": None})
    assert refused["code"] == "empty" and "holds nothing yet" in refused["reason"]


def test_turning_keep_off_closes_the_buffer(duo):
    keep_in(duo, KEEP_MIX)
    recorder = core()
    asked(recorder, {"op": "arm", "run": duo})
    keep_in(duo, "recorder:\n  keep: off\n")
    assert asked(recorder, {"op": "arm", "run": duo})["keep"]["state"] == "off"
    assert Held.made[0].stopped == 1


def test_a_keep_during_a_take_is_a_take_of_its_own_and_the_take_carries_on(duo, closing):
    keep_in(duo, KEEP_MIX)
    clock = FakeClock()
    recorder = closing(core(clock))
    asked(recorder, {"op": "arm", "run": duo})
    (engine,) = Held.made
    engine.play(100)
    started = asked(recorder, {"op": "start", "name": "the-take", "run": duo, "amp": None})
    assert started["ok"] and started["state"] == "recording"
    engine.play(50)
    kept = asked(recorder, {"op": "keep", "name": "just-now", "run": duo, "amp": None})
    assert kept["ok"] and kept["recording"] == "the-take"
    assert kept["seconds"] == round(150 * QUANTUM / 48000, 3)
    assert asked(recorder, {"op": "status", "run": duo})["state"] == "recording", "the take carries on"
    engine.play(30)
    stopped = asked(recorder, {"op": "stop"})
    assert stopped["ok"] and stopped["problems"] == []
    assert stopped["seconds"] == round(80 * QUANTUM / 48000, 3), "the take holds what was played while it ran"
    assert len(Held.made) == 1, "the take read the buffer's client, not a second one"
    take = load_take(Path(duo["takes_dir"]) / "the-take")
    assert take.metadata["capture"]["engine"]["client"] == "sushi-rig-keep"
    assert "kept" not in take.metadata
    assert check_take(load_take(Path(duo["takes_dir"]) / "just-now")) == []
    assert asked(recorder, {"op": "start", "name": "again", "run": duo, "amp": None})["ok"]
    refused = asked(recorder, {"op": "keep", "name": "again", "run": duo, "amp": None})
    assert (refused["code"], refused["ok"]) == ("name", False) and "is the take being recorded" in refused["reason"]
    asked(recorder, {"op": "stop"})


def test_a_keep_is_refused_for_each_reason_with_its_code(duo, monkeypatch, closing):
    recorder = closing(core())
    keep_in(duo, "recorder:\n  keep: everything\n")
    refused = asked(recorder, {"op": "keep", "name": "x", "run": duo, "amp": None})
    assert refused["code"] == "not_armed" and "keep must be off, mix or stems" in refused["reason"]
    keep_in(duo, KEEP_MIX)
    Held.refuse = CaptureError(["no JACK port is called 'sushi:audio_output_0'"])
    refused = asked(recorder, {"op": "keep", "name": "x", "run": duo, "amp": None})
    assert refused["code"] == "not_armed" and "could not capture: no JACK port" in refused["reason"]
    assert asked(recorder, {"op": "status", "run": duo})["keep"]["state"] == "error"
    keep_in(duo, KEEP_MIX)  # changed files: planned again at once
    asked(recorder, {"op": "arm", "run": duo})
    refused = asked(recorder, {"op": "keep", "name": "Bad Name", "run": duo, "amp": None})
    assert refused["code"] == "name"
    assert asked(recorder, {"op": "keep", "name": "x", "run": duo, "amp": None})["code"] == "empty"
    Held.made[-1].play(400)
    monkeypatch.setattr(recorder_process, "free_bytes", lambda path: 1000)
    refused = asked(recorder, {"op": "keep", "name": "x", "run": duo, "amp": None})
    assert refused["code"] == "space" and "only 1000 bytes are free" in refused["reason"]
    assert not (Path(duo["takes_dir"]) / "x").exists()


def test_a_buffer_that_could_not_be_planned_says_why_and_is_tried_again_later(duo, monkeypatch, closing):
    """The graph changes without the files (a device plugged in): a plan
    refused for it is made again after `REPLAN_S`, not at every arm."""
    from sushi_rig import transport

    keep_in(duo, KEEP_MIX)
    clock = FakeClock()
    recorder = closing(core(clock))
    graph = transport._live_jack_names

    def unreadable():
        raise transport.GraphUnreadable(["pw-dump is not installed"])

    monkeypatch.setattr(transport, "_live_jack_names", unreadable)
    said = asked(recorder, {"op": "arm", "run": duo})["keep"]
    assert said["state"] == "error" and "nothing can be kept for this run: pw-dump" in said["reason"]
    monkeypatch.setattr(transport, "_live_jack_names", graph)
    assert asked(recorder, {"op": "arm", "run": duo})["keep"]["state"] == "error"
    assert Held.made == [], "planned again before REPLAN_S with the files unchanged"
    clock.advance(recorder_process.REPLAN_S)
    assert asked(recorder, {"op": "arm", "run": duo})["keep"]["state"] == "filling"


def test_no_jack_client_is_an_error_not_a_buffer(duo):
    keep_in(duo, KEEP_MIX)
    recorder = core()
    recorder.engine_problem = "JACK-Client is not installed"
    said = asked(recorder, {"op": "arm", "run": duo})["keep"]
    assert said["state"] == "error" and "JACK-Client is not installed" in said["reason"]
    assert Held.made == []


def test_close_finishes_the_take_and_then_closes_the_buffer(duo):
    keep_in(duo, KEEP_MIX)
    recorder = core()
    asked(recorder, {"op": "arm", "run": duo})
    asked(recorder, {"op": "start", "name": "the-take", "run": duo, "amp": None})
    Held.made[0].play(10)
    finished = recorder.close()
    assert finished["name"] == "the-take" and finished["problems"] == []
    assert Held.made[0].stopped == 1 and recorder._keep is None


def test_a_switch_while_a_take_reads_the_buffer_waits_for_the_take(duo, closing):
    keep_in(duo, KEEP_MIX)
    recorder = closing(core())
    asked(recorder, {"op": "arm", "run": duo})
    asked(recorder, {"op": "start", "name": "the-take", "run": duo, "amp": None})
    switched = {**duo, "rig": str(Path(duo["root"]) / "config" / "rigs" / "solo.yaml")}
    said = asked(recorder, {"op": "arm", "run": switched})["keep"]
    assert "once the take stops" in said["note"] and Held.made[0].stopped == 0
    Held.made[0].play(10)
    assert asked(recorder, {"op": "stop"})["problems"] == []
    asked(recorder, {"op": "arm", "run": switched})
    assert len(Held.made) == 2 and Held.made[0].stopped == 1


def test_a_running_capture_engines_counters_are_its_account_so_far():
    """What the buffer marks its history with: the pump's account while it
    runs, with the sources it linked and a server's shutdown as its error."""
    from sushi_rig.capture import BlockPump, CaptureEngine

    engine = CaptureEngine(48000, 128)
    assert engine.counters() is None, "nothing before a start"

    class Port:
        def get_array(self):
            return np.ones(128, dtype=np.float32)

    pump = BlockPump([Port()], len, 128)
    engine._pump, engine._sources = pump, {"master.wav": "sushi:audio_output_2"}
    pump(128)
    pump.xrun()
    counted = engine.counters()
    assert (counted["blocks"], counted["xruns"]) == (1, 1)
    assert counted["sources"] == {"master.wav": "sushi:audio_output_2"} and counted["error"] == ""
    engine._shutdown = "the JACK/PipeWire server shut the client down: gone"
    assert engine.counters()["error"].endswith("gone")


def test_the_buffers_engine_is_a_client_of_its_own(monkeypatch):
    from sushi_rig import capture

    monkeypatch.setattr(capture, "load_jack", lambda: None)
    assert recorder_process._keep_engine(48000, 128).client_name == "sushi-rig-keep"
    from sushi_rig.transport import _capture_engine

    assert _capture_engine(48000, 128).client_name == capture.CLIENT_NAME


# --------------------------------------------------------------------------- #
# #361's review
# --------------------------------------------------------------------------- #

def test_the_machine_file_is_parsed_once_per_change_not_at_every_arm(duo, monkeypatch):
    """The arm comes every `KEEP_ARM_S` all evening, in the process whose
    callback captures: YAML is parsed only when a stat of the file differs."""
    parsed = []
    real = MachineSpec.load

    def counted(path, *args, **kwargs):
        parsed.append(path)
        return real(path, *args, **kwargs)

    monkeypatch.setattr(MachineSpec, "load", staticmethod(counted))
    keep_in(duo, KEEP_MIX)
    recorder = core()
    assert asked(recorder, {"op": "arm", "run": duo})["keep"]["state"] == "filling"
    first = len(parsed)  # the setting, and the plan the buffer is armed for
    for _ in range(5):
        assert asked(recorder, {"op": "arm", "run": duo})["keep"]["state"] == "filling"
    assert len(parsed) == first, "parsed at every arm"
    keep_in(duo, "recorder:\n  keep: off\n")
    assert asked(recorder, {"op": "arm", "run": duo})["keep"]["state"] == "off"
    assert asked(recorder, {"op": "arm", "run": duo})["keep"]["state"] == "off"
    assert len(parsed) == first + 1, "a changed file is read again, once"


class Dying(Held):
    """A buffer's engine whose client the server shuts down (`shut_down`,
    as `CaptureEngine` says it)."""

    def __init__(self, rate, quantum):
        super().__init__(rate, quantum)
        self.gone = ""

    def shut_down(self):
        return self.gone


def test_a_keep_from_a_capture_the_server_shut_down_is_refused_stale_and_armed_again(duo, closing):
    keep_in(duo, KEEP_MIX)
    recorder = closing(RecorderCore(engine=Pushing, keep_engine=Dying, clock=FakeClock(), say=lambda m: None,
                            now=lambda: datetime(2026, 12, 11, 21, 0, 0, tzinfo=timezone.utc)))
    asked(recorder, {"op": "arm", "run": duo})
    (engine,) = Held.made
    engine.play(1000)
    engine.gone = "the JACK/PipeWire server shut the client down: gone"
    status = asked(recorder, {"op": "status", "run": duo})["keep"]
    assert status["state"] == "stalled" and "shut the client down" in status["reason"]
    refused = asked(recorder, {"op": "keep", "name": "stale", "run": duo, "amp": None})
    assert (refused["ok"], refused["code"]) == (False, "stale") and "shut the client down" in refused["reason"]
    assert not (Path(duo["takes_dir"]) / "stale").exists(), "nothing was saved"
    assert engine.stopped == 1 and len(Held.made) == 2, "let go, and armed again, empty"
    assert asked(recorder, {"op": "status", "run": duo})["keep"]["state"] == "filling"


def test_a_capture_no_longer_called_is_stale_after_stall_s_and_an_arm_starts_it_again(duo, closing):
    keep_in(duo, KEEP_MIX)
    clock = FakeClock()
    recorder = closing(core(clock))
    asked(recorder, {"op": "arm", "run": duo})
    (engine,) = Held.made
    engine.play(1000)
    clock.advance(1.5)
    asked(recorder, {"op": "status", "run": duo})
    engine.play(10)  # still called: what moves the history keeps it fresh,
    asked(recorder, {"op": "status", "run": duo})  # as a poll sees it (every POLL_S on the rig)
    clock.advance(1.5)
    assert asked(recorder, {"op": "status", "run": duo})["keep"]["state"] == "filling"
    clock.advance(0.6)
    said = asked(recorder, {"op": "status", "run": duo})["keep"]
    assert said["state"] == "stalled" and "nothing has reached it for 2.1 s" in said["reason"]
    asked(recorder, {"op": "arm", "run": duo})
    assert engine.stopped == 1 and len(Held.made) == 2, "the arm let it go and armed afresh"


def test_a_keeps_write_runs_outside_the_lock_and_a_take_of_its_name_waits(duo, monkeypatch, closing):
    """The write takes as long as the seconds held: an arm, a start or a
    stop is not held up by it, a take of the keep's own name is refused
    meanwhile, and the take's `doing` is not the keep's to set."""
    keep_in(duo, KEEP_MIX)
    recorder = closing(core())
    asked(recorder, {"op": "arm", "run": duo})
    Held.made[0].play(500)
    seen = {}
    real_save = KeepBuffer.save

    def save(self, paths, start, end):
        # Taken here first, bounded: a write under the lock would deadlock
        # the calls below (it is not reentrant), and must fail, not hang.
        seen["locked"] = not recorder._lock.acquire(timeout=1)
        assert not seen["locked"], "the write holds the recorder's lock"
        recorder._lock.release()
        seen["status"] = asked(recorder, {"op": "status", "run": duo})
        seen["same"] = asked(recorder, {"op": "start", "name": "late", "run": duo, "amp": None})
        seen["other"] = asked(recorder, {"op": "start", "name": "the-take", "run": duo, "amp": None})
        return real_save(self, paths, start, end)

    monkeypatch.setattr(KeepBuffer, "save", save)
    kept = asked(recorder, {"op": "keep", "name": "late", "run": duo, "amp": None})
    assert seen["locked"] is False, "the write held the recorder's lock"
    assert kept["ok"] and kept["recording"] == "the-take"
    assert seen["status"]["keep"]["saving"] == ["late"] and seen["status"]["doing"] is None
    assert (seen["same"]["ok"], seen["same"]["code"]) == (False, "name")
    assert "being kept" in seen["same"]["reason"]
    assert seen["other"]["ok"], "a take of another name starts while the keep writes"
    assert "saving" not in asked(recorder, {"op": "status", "run": duo})["keep"]
    assert check_take(load_take(Path(duo["takes_dir"]) / "late")) == []
    asked(recorder, {"op": "stop"})


def test_room_for_a_keep_counts_a_take_recording_meanwhile(duo, monkeypatch, closing):
    keep_in(duo, KEEP_MIX)
    recorder = closing(core())
    asked(recorder, {"op": "arm", "run": duo})
    Held.made[0].play(400)
    buffer = recorder._keep
    start, end = buffer.window()
    rate = buffer.plan.sample_rate
    held = (end - start) * recorder_process.bytes_per_second(buffer.stems, rate) // rate
    floor = recorder_process.MIN_RECORD_S * recorder_process.bytes_per_second(buffer.plan.stems, rate)
    monkeypatch.setattr(recorder_process, "free_bytes", lambda path: held + floor + 10)
    assert asked(recorder, {"op": "keep", "name": "fits", "run": duo, "amp": None})["ok"]
    assert asked(recorder, {"op": "start", "name": "the-take", "run": duo, "amp": None})["ok"]
    Held.made[0].play(400)
    start, end = buffer.window()
    held = (end - start) * recorder_process.bytes_per_second(buffer.stems, rate) // rate
    monkeypatch.setattr(recorder_process, "free_bytes", lambda path: held + floor + 10)
    refused = asked(recorder, {"op": "keep", "name": "crowded", "run": duo, "amp": None})
    assert refused["code"] == "space" and "the-take, recording, to carry on" in refused["reason"]
    asked(recorder, {"op": "stop"})


def test_a_shared_take_relinks_the_buffers_client_before_it_reads_it():
    """`CaptureEngine.start` matches and links every take's ports, since the
    graph can change between takes; a take on the buffer's client has the
    same done (`relink`), and is refused with its problems when it cannot."""
    calls = []

    class Relinking(Held):
        fail: Exception | None = None

        def relink(self, stems):
            calls.append(stems)
            if Relinking.fail is not None:
                raise Relinking.fail

    engine = Relinking(1000, 10)
    buffer = KeepBuffer(plan_of(STEMS), "mix", 2, engine, poll_s=None, in_flight=10, clock=FakeClock())
    buffer.start()
    shared = SharedEngine(buffer)
    shared.start(STEMS, lambda block: len(block))
    assert calls == [STEMS]
    shared.stop()
    Relinking.fail = CaptureError(["no JACK port is called 'iface:capture_AUX0'"])
    with pytest.raises(CaptureError, match="capture_AUX0"):
        SharedEngine(buffer).start(STEMS, lambda block: len(block))
    assert buffer._tee is None, "a take refused at its links does not read the buffer"


def test_a_link_dropped_between_arming_and_the_take_is_made_again(monkeypatch):
    """Against the JACK stand-in (jack_fake.py): the buffer's real
    `CaptureEngine` links its ports at the arm; one link goes (an interface
    replugged); a take sharing the client links it again, and reads it."""
    from jack_fake import JACK_NAME, FakeJack

    from sushi_rig.capture import CaptureEngine

    jack = FakeJack(levels={JACK_NAME: 0.5, "sushi:audio_output_0": 0.25})
    jack.install(monkeypatch)
    stems = ((Stem("guitar", PROCESSED, "sushi:audio_output_0"), 1), (Stem("guitar", DRY, JACK_NAME), 1))
    engine = CaptureEngine(48000, 256, settle_s=0.0, link_retry_s=0.0, client_name="sushi-rig-keep")
    buffer = KeepBuffer(SimpleNamespace(stems=stems, sample_rate=48000, quantum=256, takes_dir=None,
                                        config={}, rig_path=None),
                        "stems", 1, engine, poll_s=None, clock=FakeClock())
    buffer.start()
    (client,) = jack.clients
    dry = client.inports[1]
    del client.links[dry.name]  # gone with the interface
    before = len(jack.connected)
    got = []
    shared = SharedEngine(buffer)
    shared.start(stems, lambda block: got.append(block.copy()) or len(block))
    assert jack.connected[before:] == [(JACK_NAME, dry.name)], "only the missing link is made"
    client.process(256)
    assert got[0][:, 1].tolist() == [0.5] * 256, "the dry column reads its source again"
    shared.stop()
    buffer.stop()


def test_a_take_whose_source_is_gone_from_the_graph_is_refused_not_recorded_silent(monkeypatch):
    from jack_fake import JACK_NAME, FakeJack

    from sushi_rig.capture import CaptureEngine

    jack = FakeJack()
    jack.install(monkeypatch)
    stems = ((Stem("guitar", DRY, JACK_NAME), 1),)
    engine = CaptureEngine(48000, 256, settle_s=0.0, link_retry_s=0.0)
    engine.start(stems, lambda block: len(block))
    del jack.ports[JACK_NAME]
    with pytest.raises(CaptureError, match=f"no JACK port is called '{JACK_NAME}'"):
        engine.relink(stems)
    engine.stop()
    with pytest.raises(CaptureError, match="not running"):
        engine.relink(stems)


def test_a_shared_takes_own_push_errors_are_its_own_and_not_the_buffers(tmp_path):
    buffer, engine = buffer_of("mix", seconds=2)
    engine.play(50)

    def failing(block):
        raise OSError("the take's ring is gone")

    shared = SharedEngine(buffer)
    shared.start(STEMS, failing)
    engine.play(3)  # each raises inside the take's push, not the buffer's
    account = shared.stop()
    assert (account["errors"], account["push_errors"]) == (3, 3)
    assert account["error"] == "OSError: the take's ring is gone", "the take's own, not the engine's first"
    assert buffer.end == 530, "the history held every block"
    start, end = buffer.window()
    capture = buffer.window_capture(start, end - start, "")
    assert capture["engine"]["errors"] == 0 and capture["engine"]["push_errors"] == 0, \
        "the take's errors are not the keep window's"
    engine.counts.update(errors=1, error="ValueError: before the take")
    shared = SharedEngine(buffer)
    shared.start(STEMS, lambda block: len(block))
    engine.counts.update(errors=3)
    account = shared.stop()
    assert account["errors"] == 2 and "2 error(s) in the take" in account["error"]
    assert "before the take" in account["error"], "the engine's message, said as from before"


def test_a_shared_take_says_the_slowest_callback_of_its_own_window():
    class Marking(Held):
        def __init__(self, rate, quantum):
            super().__init__(rate, quantum)
            self.mark = 900.0

        def mark_slowest(self):
            self.mark = 0.0

        def counters(self):
            return {**super().counters(), "slowest_since_mark_us": self.mark}

    engine = Marking(1000, 10)
    engine.counts["slowest_callback_us"] = 900.0  # before the take: the buffer's
    buffer = KeepBuffer(plan_of(STEMS), "mix", 2, engine, poll_s=None, in_flight=10, clock=FakeClock())
    buffer.start()
    shared = SharedEngine(buffer)
    shared.start(STEMS, lambda block: len(block))
    engine.mark = 140.0
    account = shared.stop()
    assert account["slowest_callback_us"] == 140.0 and "slowest_since_mark_us" not in account
    buffer, held = buffer_of("mix")
    shared = SharedEngine(buffer)
    shared.start(STEMS, lambda block: len(block))
    assert shared.stop()["slowest_callback_us"] == 120.0, "an engine with no mark: its own, since armed"


def test_a_capture_engine_marks_its_slowest_callback_apart_from_its_account():
    from sushi_rig.capture import BlockPump, CaptureEngine

    class Port:
        def get_array(self):
            return np.ones(128, dtype=np.float32)

    ticks = iter([0, 500_000, 1_000_000, 1_100_000])
    engine = CaptureEngine(48000, 128)
    engine._pump = BlockPump([Port()], len, 128, clock=lambda: next(ticks))
    engine._pump(128)  # 500 us
    engine.mark_slowest()
    engine._pump(128)  # 100 us
    counted = engine.counters()
    assert (counted["slowest_callback_us"], counted["slowest_since_mark_us"]) == (500.0, 100.0)
    assert "slowest_since_mark_us" not in engine._pump.account(48000), "no take.yaml carries it"


def test_a_frame_is_overtaken_while_a_block_may_be_in_flight_past_the_end():
    """The callback may be writing one block past `_end`: a frame within a
    block of the overwrite front is no longer safe to read."""
    buffer, engine = buffer_of("mix", seconds=2, margin_s=1.0)  # capacity 3000, in flight 10
    engine.play(300)
    assert buffer.capacity == 3000 and buffer.end == 3000
    assert not buffer._overtaken(15)
    assert buffer._overtaken(5), "within a block of the front"
    assert not buffer._overtaken(10)


def test_the_callback_says_it_is_busy_before_it_reads_the_take():
    """`detach` clears the tee, then waits while the callback is busy: that
    is safe only if the callback is busy before it reads the tee."""
    seen = []

    class Watched(KeepBuffer):
        @property
        def _tee(self):
            seen.append(self._busy)
            return self.__dict__.get("_tee_value")

        @_tee.setter
        def _tee(self, value):
            self.__dict__["_tee_value"] = value

    engine = Held(1000, 10)
    buffer = Watched(plan_of(STEMS), "mix", 2, engine, poll_s=None, in_flight=10, clock=FakeClock())
    buffer.start()
    buffer.attach(lambda block: len(block))
    seen.clear()
    engine.play(1)
    assert seen == [True]


def test_a_mark_at_the_windows_first_frame_is_from_before_it():
    """A mark's frame is the history's end when the rise was seen: what rose
    did so before that frame, so a mark at the window's start is not the
    window's, and one at its end is."""
    buffer, engine = buffer_of("mix", seconds=2)
    engine.play(100)
    engine.counts["xruns"] = 1
    buffer.poll()  # marked at 1000
    engine.play(100)
    engine.counts["xruns"] = 3
    buffer.poll()  # marked at 2000
    assert buffer.window_capture(1000, 1000, "")["engine"]["xruns"] == 2
    assert buffer.window_capture(999, 1001, "")["engine"]["xruns"] == 3


def test_a_take_at_another_quantum_or_rate_does_not_share_the_buffer():
    buffer, _ = buffer_of("mix")
    assert SharedEngine.fits(buffer, plan_of(STEMS))
    assert not SharedEngine.fits(buffer, plan_of(STEMS, quantum=20))
    assert not SharedEngine.fits(buffer, plan_of(STEMS, rate=2000))


def test_a_link_made_again_that_never_shows_is_refused_after_trying(monkeypatch):
    from jack_fake import JACK_NAME, FakeJack

    from sushi_rig.capture import CaptureEngine

    jack = FakeJack()
    jack.install(monkeypatch)
    stems = ((Stem("guitar", DRY, JACK_NAME), 1),)
    engine = CaptureEngine(48000, 256, settle_s=0.0, link_retry_s=0.0)
    engine.start(stems, lambda block: len(block))
    jack.visible_after = 10**6  # the graph stops showing the link
    with pytest.raises(CaptureError, match=f"should be fed by {JACK_NAME} alone"):
        engine.relink(stems)
    engine.stop()


# --------------------------------------------------------------------------- #
# #361's re-review
# --------------------------------------------------------------------------- #

def test_a_shared_take_whose_client_the_server_shut_down_says_so_and_its_keep_is_stale(duo, closing):
    """A take on its own engine says "the capture engine failed: … shut the
    client down"; one reading the buffer's client says it too, and a keep
    meanwhile is refused `stale`. The buffer is let go once the take stops,
    not under it."""
    keep_in(duo, KEEP_MIX)
    recorder = closing(RecorderCore(engine=Pushing, keep_engine=Dying, clock=FakeClock(), say=lambda m: None,
                            now=lambda: datetime(2026, 12, 11, 21, 0, 0, tzinfo=timezone.utc)))
    asked(recorder, {"op": "arm", "run": duo})
    (engine,) = Held.made
    engine.play(1000)
    assert asked(recorder, {"op": "start", "name": "the-take", "run": duo, "amp": None})["ok"]
    engine.play(100)
    engine.gone = "the JACK/PipeWire server shut the client down: gone"
    refused = asked(recorder, {"op": "keep", "name": "stale", "run": duo, "amp": None})
    assert (refused["ok"], refused["code"]) == (False, "stale") and "once that take stops" in refused["reason"]
    assert not (Path(duo["takes_dir"]) / "stale").exists(), "nothing was saved"
    assert engine.stopped == 0 and recorder._keep is not None, "the take still reads it"
    stopped = asked(recorder, {"op": "stop"})
    assert any("the capture engine failed" in p and "shut the client down" in p for p in stopped["problems"])
    asked(recorder, {"op": "arm", "run": duo})
    assert engine.stopped == 1 and len(Held.made) == 2, "let go once the take stopped, and armed again"


def test_close_waits_for_a_keep_still_being_written(duo, monkeypatch):
    import threading

    keep_in(duo, KEEP_MIX)
    said = []
    recorder = RecorderCore(engine=Pushing, keep_engine=Held, clock=FakeClock(), say=said.append,
                            now=lambda: datetime(2026, 12, 11, 21, 0, 0, tzinfo=timezone.utc))
    asked(recorder, {"op": "arm", "run": duo})
    Held.made[0].play(500)
    inside, go = threading.Event(), threading.Event()
    real_save = KeepBuffer.save

    def save(self, paths, start, end):
        inside.set()
        assert go.wait(5), "the test never let the write go"
        return real_save(self, paths, start, end)

    monkeypatch.setattr(KeepBuffer, "save", save)
    monkeypatch.setattr(recorder_process, "KEEP_CLOSE_S", 3.0)  # bounded, should it never be woken
    kept = {}
    keeping = threading.Thread(target=lambda: kept.update(
        asked(recorder, {"op": "keep", "name": "late", "run": duo, "amp": None})), daemon=True)
    keeping.start()
    assert inside.wait(5)
    closing = threading.Thread(target=recorder.close, daemon=True)
    closing.start()
    closing.join(0.3)
    assert closing.is_alive(), "close returned with the keep still being written"
    began = time.monotonic()
    go.set()
    closing.join(5)
    keeping.join(5)
    assert not closing.is_alive() and kept["ok"]
    assert time.monotonic() - began < 2, "close was woken by the keep's end, not its timeout"
    assert load_take(Path(duo["takes_dir"]) / "late").complete
    assert recorder._keep is None


def test_close_gives_up_on_a_keep_after_keep_close_s_and_says_so(duo, monkeypatch):
    import threading

    keep_in(duo, KEEP_MIX)
    said = []
    recorder = RecorderCore(engine=Pushing, keep_engine=Held, clock=FakeClock(), say=said.append,
                            now=lambda: datetime(2026, 12, 11, 21, 0, 0, tzinfo=timezone.utc))
    asked(recorder, {"op": "arm", "run": duo})
    monkeypatch.setattr(recorder_process, "KEEP_CLOSE_S", 0.1)
    recorder._keeping.add("stuck")  # a write that never ends
    done = threading.Thread(target=recorder.close, daemon=True)
    done.start()
    done.join(5)
    assert not done.is_alive() and any("stuck still being kept after 0.1 s" in m for m in said)


class Linked(Held):
    """A buffer's engine whose links a test drops (`missing`), and which
    counts each `relink`, failing with `fail` when set."""

    def __init__(self, rate, quantum):
        super().__init__(rate, quantum)
        self.missing, self.relinked, self.fail = [], 0, None

    def links_missing(self):
        if isinstance(self.missing, Exception):
            raise self.missing
        return list(self.missing)

    def relink(self, stems):
        self.relinked += 1
        if self.fail is not None:
            raise CaptureError([self.fail])
        self.missing = []


def test_each_arm_checks_the_buffers_own_links_and_makes_a_dropped_one_again(duo, closing):
    keep_in(duo, KEEP_MIX)
    said = []
    recorder = closing(RecorderCore(engine=Pushing, keep_engine=Linked, clock=FakeClock(), say=said.append,
                            now=lambda: datetime(2026, 12, 11, 21, 0, 0, tzinfo=timezone.utc)))
    asked(recorder, {"op": "arm", "run": duo})
    (engine,) = Held.made
    asked(recorder, {"op": "arm", "run": duo})
    assert engine.relinked == 0, "nothing made while every link holds"
    engine.missing = ["system:capture_1"]
    asked(recorder, {"op": "arm", "run": duo})
    assert engine.relinked == 1 and engine.missing == []
    engine.missing, engine.fail = ["system:capture_1"], "no JACK port is called 'system:capture_1'"
    first = asked(recorder, {"op": "arm", "run": duo})["keep"]
    asked(recorder, {"op": "arm", "run": duo})
    assert "no JACK port" in first["links"]
    assert len([m for m in said if "links could not be made again" in m]) == 1, "said once, not every arm"
    engine.fail = None
    assert "links" not in asked(recorder, {"op": "arm", "run": duo})["keep"]


def test_the_buffers_own_dropped_link_is_made_again_against_the_jack_stand_in(monkeypatch):
    from jack_fake import JACK_NAME, FakeJack

    from sushi_rig.capture import CaptureEngine

    jack = FakeJack(levels={JACK_NAME: 0.5, "sushi:audio_output_0": 0.25})
    jack.install(monkeypatch)
    stems = ((Stem("guitar", PROCESSED, "sushi:audio_output_0"), 1), (Stem("guitar", DRY, JACK_NAME), 1))
    engine = CaptureEngine(48000, 256, settle_s=0.0, link_retry_s=0.0, client_name="sushi-rig-keep")
    buffer = KeepBuffer(SimpleNamespace(stems=stems, sample_rate=48000, quantum=256, takes_dir=None,
                                        config={}, rig_path=None),
                        "stems", 1, engine, poll_s=None, clock=FakeClock())
    buffer.start()
    (client,) = jack.clients
    dry = client.inports[1]
    assert engine.links_missing() == [] and buffer.links_held() is None
    before = len(jack.connected)
    assert buffer.links_held() is None and jack.connected[before:] == [], "nothing made while held"
    del client.links[dry.name]  # gone with the interface
    assert engine.links_missing() == [JACK_NAME]
    assert buffer.links_held() is None
    assert jack.connected[before:] == [(JACK_NAME, dry.name)] and engine.links_missing() == []
    del client.links[dry.name]
    del jack.ports[JACK_NAME]
    assert f"no JACK port is called '{JACK_NAME}'" in buffer.links_held()
    buffer.stop()


def test_a_link_look_that_fails_as_the_graph_changes_is_said_not_an_arm_that_fails(duo, closing):
    """JACK-Client's `get_all_connections` names each linked port, and one
    gone in between (the replug's own race) raises "not available"."""
    keep_in(duo, KEEP_MIX)
    said = []
    recorder = closing(RecorderCore(engine=Pushing, keep_engine=Linked, clock=FakeClock(), say=said.append,
                            now=lambda: datetime(2026, 12, 11, 21, 0, 0, tzinfo=timezone.utc)))
    asked(recorder, {"op": "arm", "run": duo})
    (engine,) = Held.made
    engine.missing = RuntimeError("Port 'system:capture_1' not available")
    answer = asked(recorder, {"op": "arm", "run": duo})
    assert answer["ok"] and "not available" in answer["keep"]["links"] and engine.relinked == 0
    engine.play(500)
    assert asked(recorder, {"op": "keep", "name": "meanwhile", "run": duo, "amp": None})["ok"]


def test_the_buffers_links_are_looked_at_while_a_take_reads_it_too(duo, closing):
    keep_in(duo, KEEP_MIX)
    recorder = closing(RecorderCore(engine=Pushing, keep_engine=Linked, clock=FakeClock(), say=lambda m: None,
                            now=lambda: datetime(2026, 12, 11, 21, 0, 0, tzinfo=timezone.utc)))
    asked(recorder, {"op": "arm", "run": duo})
    (engine,) = Held.made
    assert asked(recorder, {"op": "start", "name": "the-take", "run": duo, "amp": None})["ok"]
    started = engine.relinked  # the take's own start links it (`SharedEngine.start`)
    engine.missing = ["system:capture_1"]
    asked(recorder, {"op": "arm", "run": duo})
    assert engine.relinked == started + 1 and engine.missing == [], "the take's columns are the same links"
    engine.play(10)
    asked(recorder, {"op": "stop"})


def test_close_is_woken_by_a_keep_whose_write_fails(duo, monkeypatch):
    import threading

    keep_in(duo, KEEP_MIX)
    recorder = core()
    asked(recorder, {"op": "arm", "run": duo})
    Held.made[0].play(500)
    inside, go = threading.Event(), threading.Event()

    def save(self, paths, start, end):
        inside.set()
        go.wait(5)
        raise OSError("the card is full")

    monkeypatch.setattr(KeepBuffer, "save", save)
    monkeypatch.setattr(recorder_process, "KEEP_CLOSE_S", 3.0)
    kept = {}
    keeping = threading.Thread(target=lambda: kept.update(
        asked(recorder, {"op": "keep", "name": "late", "run": duo, "amp": None})), daemon=True)
    keeping.start()
    assert inside.wait(5)
    closing = threading.Thread(target=recorder.close, daemon=True)
    closing.start()
    began = time.monotonic()
    go.set()
    closing.join(5)
    keeping.join(5)
    assert not closing.is_alive() and kept["code"] == "failed"
    assert time.monotonic() - began < 2, "close was woken by the failed keep, not its timeout"
