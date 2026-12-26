"""The guitar's tuner (#58): the compiler's, the cents, and the agent's reading.

GxTuner on a track of its own that hears the guitar's port dry, compiled
into every rig with a channel on the guitar's role; `verify` holding a
compiled rig to it; the note and cents against A4 at 440 Hz; and GET
/tuner, read on one held connection at about 10 Hz on a lease, against a
fake Sushi. The real Sushi reading a real GxTuner is tests/test_tuner_sushi.py.
"""

from __future__ import annotations

import asyncio
import copy
import math
import threading
import time

import pytest

from sushi_rig import rigfile, tuner
from sushi_rig.amp import amp_patchbay, dry_inputs_of
from sushi_rig.patchbay import GUITAR_ROLE, generate_patchbay, parse_patchbay, routes_from_rig
from sushi_rig.rigfile import (
    MASTER, TUNER, TUNER_SETTINGS, TUNER_TRACK, TUNER_URI, RigFileError, compile_rig, emit_compiled, parse_rig,
)
from sushi_rig.tuner import TunerReader, note_of


def rig(*channels, **top) -> dict:
    raw = {"kind": "rig", "schema_version": 1, "name": "t", "channels": list(channels),
           "master": {"output": "monitor-out"}}
    raw.update(top)
    return raw


def channel(name, input=GUITAR_ROLE, width="mono", chain=None):
    return {"name": name, "input": input, "width": width, "chain": chain or []}


def compiled(raw) -> dict:
    loaded = parse_rig(copy.deepcopy(raw))
    return emit_compiled(loaded, *compile_rig(loaded))


def track(config, name):
    return next((t for t in config["tracks"] if t["name"] == name), None)


# --------------------------------------------------------------------------- #
# The note and the cents
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("hz, note, octave, cents", [
    (440.0, "A", 4, 0.0),          # the reference, fixed
    (110.0, "A", 2, 0.0),
    (82.407, "E", 2, 0.0),         # the low string
    (329.628, "E", 4, 0.0),
    (261.626, "C", 4, 0.0),        # middle C: the octave turns at C
    (246.942, "B", 3, 0.0),        # and B is the octave below
    (110 * 2 ** (5 / 1200), "A", 2, 5.0),
    (110 * 2 ** (-20 / 1200), "A", 2, -20.0),
    (82.407 * 2 ** (12 / 1200), "E", 2, 12.0),
    (466.164, "A#", 4, 0.0),
    (27.5, "A", 0, 0.0),
])
def test_a_frequency_is_its_nearest_note_and_the_cents_off_it_against_a440(hz, note, octave, cents):
    got = note_of(hz)
    assert (got["note"], got["octave"]) == (note, octave)
    assert got["cents"] == pytest.approx(cents, abs=0.01)


def test_half_way_between_two_notes_is_the_upper_one_fifty_cents_flat():
    """Cents run from -50 up to, not including, +50: exactly between A2 and
    A#2 is A#2 at -50, and a hair below it A2 at +49.99."""
    middle = 110 * 2 ** (50 / 1200)
    assert (note_of(middle)["note"], note_of(middle)["cents"]) == ("A#", -50.0)
    below = 110 * 2 ** (49.99 / 1200)
    assert (note_of(below)["note"], note_of(below)["cents"]) == ("A", 49.99)
    for c in range(-50, 50):
        assert -50 <= note_of(110 * 2 ** (c / 1200))["cents"] < 50


def test_a_cent_never_reads_minus_zero():
    assert math.copysign(1, note_of(440.0 * 2 ** (-0.001 / 1200))["cents"]) == 1


@pytest.mark.parametrize("hz", [0, 0.0, -110.0, float("nan"), float("inf"), float("-inf"), None, "110", True, False])
def test_no_note_for_nothing_heard_or_anything_that_is_not_a_frequency(hz):
    """0 is GxTuner's FREQ with nothing heard: no note, not A-something."""
    assert note_of(hz) is None


def test_in_tune_is_three_cents_as_the_page_rounds_them():
    assert tuner.in_tune(3.4) and tuner.in_tune(-3.49) and tuner.in_tune(0)
    assert not tuner.in_tune(3.6) and not tuner.in_tune(-4)


@pytest.mark.parametrize("cents, shown, tuned", [
    (3.49, 3, True), (-3.49, -3, True), (3.5, 4, False), (-3.5, -4, False),
    (0.5, 1, True), (-0.5, -1, True), (-0.4, 0, True), (2.5, 3, True), (-2.5, -3, True),
])
def test_the_in_tune_zone_is_the_same_either_side(cents, shown, tuned):
    """Decided on the size alone, a half away from zero: Python's round(-3.5)
    is -4 and JavaScript's Math.round(-3.5) is -3, and either alone made the
    green zone lopsided. test_ui_tuner.py holds the page to the same table."""
    assert tuner.shown_cents(cents) == shown
    assert tuner.in_tune(cents) is tuned
    assert math.copysign(1, tuner.shown_cents(-0.2)) == 1, "never -0"


# --------------------------------------------------------------------------- #
# The compiler's
# --------------------------------------------------------------------------- #

def test_a_rig_with_a_guitar_channel_has_the_tuner_on_its_own_track_hearing_the_guitar_dry():
    config = compiled(rig(channel("guitar"), channel("vocal", input="vocal-in")))
    assert [t["name"] for t in config["tracks"]] == ["guitar", "vocal", TUNER_TRACK, MASTER]
    tuned = track(config, TUNER_TRACK)
    assert tuned == {
        "name": TUNER_TRACK, "channels": 1,
        # The top of the frontend: no channel's input moves for it.
        "inputs": [{"engine_channel": rigfile.MAX_FRONTEND_CHANNELS - 1, "track_channel": 0}],
        "outputs": [],  # nothing of it reaches the mix, a stem or a take
        "plugins": [{"name": TUNER, "type": "lv2", "uri": TUNER_URI}],
    }
    assert config[rigfile.WIRING][TUNER_TRACK] == {"source": GUITAR_ROLE, "sink": None}
    state = [e for e in config["initial_state"] if e["processor"] == TUNER]
    assert state == [{"processor": TUNER, "bypassed": False, "parameters": {"MIDI_ON": 0.0}}], \
        "always on, and its MIDI out pinned off"
    # The channels are where they were without it.
    assert track(config, "guitar")["inputs"][0]["engine_channel"] == 0
    assert track(config, "vocal")["inputs"][0]["engine_channel"] == 1


def test_a_stereo_guitar_gives_the_tuner_two_inputs_at_the_top_as_its_own_are_paired():
    config = compiled(rig(channel("guitar", width="stereo")))
    tuned = track(config, TUNER_TRACK)
    assert tuned["channels"] == 2
    assert tuned["inputs"] == [{"engine_channel": 6, "track_channel": 0}, {"engine_channel": 7, "track_channel": 1}]


def test_one_tuner_for_two_channels_on_the_guitar_and_none_for_a_rig_without_one():
    two = compiled(rig(channel("clean"), channel("dirty")))
    assert [t["name"] for t in two["tracks"]].count(TUNER_TRACK) == 1
    vocal = compiled(rig(channel("vocal", input="vocal-in")))
    assert track(vocal, TUNER_TRACK) is None
    assert not any(e["processor"] == TUNER for e in vocal["initial_state"])


def test_the_tuner_is_the_compilers_even_for_routing_and_its_names_are_refused():
    spec, _ = compile_rig(parse_rig(rig(channel("guitar"))), routing_only=True)
    assert [t.name for t in spec.tracks] == ["guitar", TUNER_TRACK, MASTER]
    for bad in (rig(channel(TUNER_TRACK)), rig(channel(TUNER)),
                rig(channel("guitar", chain=[{"name": TUNER, "uri": TUNER_URI}]))):
        with pytest.raises(RigFileError) as caught:
            compile_rig(parse_rig(bad))
        assert any("the guitar's tuner" in p for p in caught.value.problems), caught.value.problems


def test_the_ceiling_counts_the_tuners_inputs():
    """Three stereo channels use six inputs and the tuner two: eight, the most
    Sushi's frontend has, so the outputs, not the inputs, still cap a rig."""
    loaded = parse_rig(rig(channel("a", width="stereo"), channel("b", width="stereo"), channel("c", width="stereo")))
    assert rigfile.check_rig(loaded) == []
    spec, _ = compile_rig(loaded, routing_only=True)
    used = [e["engine_channel"] for t in spec.tracks for e in t.inputs]
    assert sorted(set(used)) == list(range(8))


def test_the_patchbay_links_the_guitars_port_into_the_tuner_and_the_amp_leaves_that_link_dry():
    loaded = parse_rig(rig(channel("guitar")))
    spec, fixed = compile_rig(loaded, routing_only=True)
    feeds, sinks = routes_from_rig(spec)
    roles = {GUITAR_ROLE: ["iface:capture_AUX0"], "monitor-out": ["iface:playback_FL", "iface:playback_FR"]}
    base = generate_patchbay(roles, feeds, sinks)
    links = {(l.out_port, l.in_port) for l in parse_patchbay(base)}
    assert ("iface:capture_AUX0", "sushi:audio_input_0") in links
    assert ("iface:capture_AUX0", "sushi:audio_input_7") in links
    dry = dry_inputs_of(emit_compiled(parse_rig(rig(channel("guitar"))), *compile_rig(parse_rig(rig(channel("guitar"))))))
    assert dry == ["sushi:audio_input_7"]
    amped = {(l.out_port, l.in_port) for l in parse_patchbay(amp_patchbay(base, "iface:capture_AUX0", dry_inputs=dry))}
    assert ("iface:capture_AUX0", "sushi:audio_input_7") in amped, "the tuner hears the string, not the amp"
    assert ("NAM:Output", "sushi:audio_input_0") in amped and ("NAM:Output", "sushi:audio_input_7") not in amped
    assert ("iface:capture_AUX0", "NAM:Input") in amped
    assert dry_inputs_of({"tracks": [{"name": "guitar", "inputs": [{"engine_channel": 0}]}]}) == []
    assert dry_inputs_of("not a config") == []


def test_the_tuner_is_not_rendered_saved_or_taken_from_a_capture():
    raw = rig(channel("guitar"))
    config = compiled(raw)
    # Not rendered: it reaches no output, so the monitors never hear it.
    views = rigfile.heard(config)
    assert [name for name, _ in views] == ["t"]
    assert not any(t["name"] == TUNER_TRACK for _, v in views for t in v["tracks"])
    assert not any(e["processor"] == TUNER for _, v in views for e in v["initial_state"])
    # A capture of it, retuned and bypassed beside the agent, is not baked in.
    captured = {"processors": {TUNER: {"bypassed": True, "parameters": {"MIDI_ON": 1.0, "THRESHOLD": 0.2}},
                               TUNER_TRACK: {"parameters": {"gain": 0.1}}},
                "tracks": {"guitar": ["guitar_send"], TUNER_TRACK: [TUNER], MASTER: ["master_return", "master_limiter"]}}
    loaded = parse_rig(copy.deepcopy(raw))
    spec, fixed = compile_rig(loaded)
    state = rigfile.merged_state(fixed, captured)
    assert state["processors"][TUNER] == TUNER_SETTINGS and TUNER_TRACK not in state["processors"]
    # Not saved: a save folds a capture holding it into a file with no word of it.
    folded = rigfile.fold_state(copy.deepcopy(raw), captured)
    assert TUNER not in str(folded) and TUNER_TRACK not in [c["name"] for c in folded["channels"]]


def test_a_change_to_the_tuner_is_refused_but_putting_it_right():
    assert rigfile.tuner_problem(TUNER, bypassed=True)
    assert rigfile.tuner_problem(TUNER, bypassed=False) is None
    assert rigfile.tuner_problem(TUNER, "MIDI_ON", 1.0)
    assert rigfile.tuner_problem(TUNER, "MIDI_ON", 0.0) is None
    assert rigfile.tuner_problem(TUNER, "THRESHOLD", 0.5)
    assert rigfile.tuner_problem(TUNER_TRACK, "gain", 0.5)
    assert rigfile.tuner_problem("guitar_overdrive", "Drive", 0.5) is None
    from sushi_rig.live import protected_processor

    assert protected_processor(TUNER_TRACK, TUNER) == f"{TUNER!r} is the guitar's tuner"
    assert protected_processor("guitar", TUNER) is None, "by name on its own track, as the limiter is"


def test_a_live_switch_between_two_rigs_with_a_guitar_leaves_the_tuner_alone():
    a = compiled(rig(channel("guitar", chain=[{"name": "eq", "uri": "http://distrho.sf.net/plugins/3BandEQ"}])))
    b = compiled(rig(channel("guitar")))
    plan = rigfile.diff(a, b)
    assert isinstance(plan, rigfile.SwitchPlan)
    assert not any(TUNER in str(step.args) for step in plan.steps)
    gone = rigfile.diff(a, compiled(rig(channel("vocal", input="vocal-in"))))
    assert "track_removed" in gone.codes


# --------------------------------------------------------------------------- #
# verify
# --------------------------------------------------------------------------- #

def test_verify_holds_a_compiled_rig_to_its_tuner():
    from sushi_rig.verify import tuner_problems

    good = compiled(rig(channel("guitar")))
    assert tuner_problems(good) == []
    assert tuner_problems(compiled(rig(channel("vocal", input="vocal-in")))) == []
    assert tuner_problems({"tracks": [{"name": "main"}]}) == [], "a v1 config has no _wiring and is held to nothing"

    def broken(change):
        config = copy.deepcopy(good)
        change(config)
        return [str(p) for p in tuner_problems(config)]

    assert any("no tuner track" in p for p in broken(
        lambda c: c.__setitem__("tracks", [t for t in c["tracks"] if t["name"] != TUNER_TRACK])))
    assert any("reaches nothing" in p for p in broken(
        lambda c: track(c, TUNER_TRACK).__setitem__("outputs", [{"engine_bus": 3, "track_bus": 0}])))
    assert any("top of the frontend" in p for p in broken(
        lambda c: track(c, TUNER_TRACK)["inputs"][0].__setitem__("engine_channel", 0)))
    assert any("not the tuner alone" in p for p in broken(
        lambda c: track(c, TUNER_TRACK)["plugins"].append({"name": "x", "type": "lv2", "uri": "u"})))
    assert any("fixed" in p for p in broken(
        lambda c: next(e for e in c["initial_state"] if e["processor"] == TUNER)["parameters"].update(MIDI_ON=1.0)))
    assert any("fixed" in p for p in broken(
        lambda c: next(e for e in c["initial_state"] if e["processor"] == TUNER).update(bypassed=True)))
    assert any("not wired" in p for p in broken(lambda c: c[rigfile.WIRING][TUNER_TRACK].update(source="vocal-in")))
    vocal = compiled(rig(channel("vocal", input="vocal-in")))
    vocal["tracks"].insert(1, copy.deepcopy(track(good, TUNER_TRACK)))
    assert any("no channel on the guitar's role" in str(p) for p in tuner_problems(vocal))


def test_verify_checks_that_the_running_tuner_is_on_and_pinned():
    """`diff_state` reads the running rig: the tuner's bypass and MIDI_ON
    are in the config's initial_state, so a Sushi that did not apply them
    is found as any other processor is."""
    from sushi_rig.verify import diff_state

    config = compiled(rig(channel("guitar")))
    live = {"processors": {e["processor"]: {"bypassed": e.get("bypassed"), "parameters": dict(e.get("parameters") or {}),
                                            "properties": dict(e.get("properties") or {})}
                           for e in config["initial_state"]},
            "tracks": {t["name"]: [p["name"] for p in t["plugins"]] for t in config["tracks"]}}
    assert diff_state(config, live) == []
    live["processors"][TUNER] = {"bypassed": True, "parameters": {"MIDI_ON": 1.0}}
    said = [str(p) for p in diff_state(config, live)]
    assert any(TUNER in p and "MIDI_ON" in p for p in said) and any(TUNER in p and "bypass" in p for p in said)


def test_probe_counts_no_atom_output_against_a_plugin():
    """GxTuner's one atom port is the MIDI it writes: an output carries
    nothing in, so it is drivable; an atom input still is not."""
    from sushi_rig.probe import is_config_drivable

    assert is_config_drivable(atom_ports=1, patch_writables=[], state_interface=False, output_atom_ports=1)
    assert not is_config_drivable(atom_ports=2, patch_writables=[], state_interface=False, output_atom_ports=1)
    assert not is_config_drivable(atom_ports=1, patch_writables=["x"], state_interface=False, output_atom_ports=1)
    assert not is_config_drivable(atom_ports=1, patch_writables=[], state_interface=True, output_atom_ports=1)


def test_the_manifest_and_the_port_table_carry_it_mono():
    from sushi_rig import stereo
    from sushi_rig.paths import checkout_root
    from sushi_rig.plugins import read_manifest

    root = checkout_root()
    assert TUNER_URI in read_manifest((root / "plugin-manifest.txt").read_text())
    assert stereo.load_ports(root)[TUNER_URI] == stereo.Ports(1, 1)


# --------------------------------------------------------------------------- #
# The reader: one connection, about ten reads a second, only while asked
# --------------------------------------------------------------------------- #

class FakeSushi:
    """A Sushi with a tuner whose FREQ is `hz`, recording every call and
    every connection. `find_none` is a rig with no tuner; `fail` an
    exception every call raises; `hang` a call that blocks until released."""

    def __init__(self, hz=110.0):
        self.hz = hz
        self.find_none = False
        self.fail = None
        self.hang = None
        self.released = threading.Event()
        self.entered: set = set()  # the hanging calls that have begun
        self.opened, self.closed, self.reads, self.finds = [], [], 0, 0
        self.threads = set()
        self.lock = threading.Lock()

    def _enter(self, name):
        self.threads.add(threading.current_thread().name)
        if self.fail is not None:
            raise self.fail
        if self.hang == name:
            self.entered.add(name)
            self.released.wait(10)

    def connect(self):
        self._enter("connect")
        with self.lock:
            self.opened.append(len(self.opened) + 1)
            return self.opened[-1]

    def disconnect(self, c):
        with self.lock:
            self.closed.append(c)

    def find(self, c):
        assert c in self.opened and c not in self.closed, "found on a connection that is not open"
        self._enter("find")
        self.finds += 1
        return None if self.find_none else (7, 0)

    def read(self, c, ids):
        assert c in self.opened and c not in self.closed, "read on a connection that is not open"
        assert ids == (7, 0)
        self._enter("read")
        self.reads += 1
        return self.hz


def reader(fake, *, up=True, busy=False, **kwargs):
    state = {"up": up, "busy": busy}
    kwargs = {"lease_s": 0.4, "period_s": 0.02, "call_timeout": 0.3, "find_s": 10.0, "retry_s": 0.05,
              "stale_s": 0.5, **kwargs}
    made = TunerReader(connect=fake.connect, disconnect=fake.disconnect, find=fake.find, read=fake.read,
                       rig_up=lambda: state["up"], busy=lambda: state["busy"], **kwargs)
    return made, state


def run(body):
    return asyncio.run(body())


async def keep_asking(client):
    """GET /tuner a quarter of the lease apart, as a page open on the tuner
    asks (once a second, on a two-second lease), until cancelled."""
    while True:
        await client.get("/tuner")
        await asyncio.sleep(tuner.TUNER_LEASE_S / 4)


async def until(check, timeout=3.0):
    began = time.monotonic()
    while not check():
        assert time.monotonic() - began < timeout, "waited too long"
        await asyncio.sleep(0.01)


def test_the_lease_is_two_seconds_from_the_last_ask_on_the_readers_own_clock():
    """The rig's lease, by a clock the test steps (#467's review): the
    reader made as the agent makes it, with the module's lease, reads on to
    just under 2 s after an ask and stops just over; an ask mid-lease moves
    the deadline to 2 s after it. Every other test here gives the reader its
    own short lease, so none held its length, or that an ask renews it."""
    now = [100.0]
    fake = FakeSushi()

    async def step(_seconds):  # the period passes on the test's clock, not here
        await asyncio.sleep(0.002)

    async def body():
        r = TunerReader(connect=fake.connect, disconnect=fake.disconnect, find=fake.find, read=fake.read,
                        rig_up=lambda: True, busy=lambda: False, clock=lambda: now[0], sleep=step)
        assert r.lease_s == tuner.TUNER_LEASE_S == 2.0, "the page asks once a second on a two-second lease"

        async def reads_on(at):
            now[0] = at
            reads = fake.reads
            await until(lambda: fake.reads >= reads + 3, timeout=2)
            assert r.reading, f"stopped {at - asked:.2f}s after the ask"

        async def stops(at):
            now[0] = at
            await until(lambda: not r.reading, timeout=2)
            assert fake.closed == [1], "the connection let go with the lease"

        asked = now[0]
        r.ask()
        await reads_on(asked + 1.99)
        await stops(asked + 2.01)
        # Asked again: a new lease. Half way through it, an ask moves the
        # deadline to 2 s after that ask, past where the first would end.
        asked = now[0]
        r.ask()
        await reads_on(asked + 1.0)
        asked = now[0]
        r.ask()
        await reads_on(asked + 1.5)  # 2.5 s after the first ask of this lease
        await reads_on(asked + 1.99)
        now[0] = asked + 2.01
        await until(lambda: not r.reading, timeout=2)
        assert fake.opened == [1, 2] and fake.closed == [1, 2], "one connection a lease"
        await r.close()

    run(body)
    # And the reader the agent makes has that lease: it passes its own
    # (#468's review), which the reader above, made here, never sees.
    agent = served(LiveWithTuner())
    made = agent._tuner_reader()
    assert made.lease_s == tuner.TUNER_LEASE_S == 2.0, made.lease_s
    made._executor.shutdown(wait=True)
    agent._executor.shutdown(wait=True)


def test_a_reading_is_the_note_on_one_held_connection_off_the_loop():
    fake = FakeSushi(110 * 2 ** (5 / 1200))

    async def body():
        r, _ = reader(fake)
        first = r.ask()
        assert first["state"] == "starting" and first["hz"] is None, "nothing read on the first ask"
        await until(lambda: fake.reads >= 5)
        said = r.ask()
        assert (said["state"], said["note"], said["octave"]) == ("note", "A", 2)
        assert said["cents"] == pytest.approx(5.0, abs=0.01) and said["hz"] == pytest.approx(110.318, abs=0.001)
        assert said["a4_hz"] == 440.0 and 0 <= said["age_s"] < 0.5
        assert fake.opened == [1] and fake.finds == 1, "one connection, the ids found once"
        assert fake.threads == {t for t in fake.threads if t.startswith("sushi-rig-tuner")}, fake.threads
        await r.close()
        assert fake.closed == [1]

    run(body)


def test_it_reads_at_about_its_period_and_stops_when_no_one_asks():
    fake = FakeSushi()

    async def body():
        r, _ = reader(fake, lease_s=0.5, period_s=0.05)
        r.ask()
        await asyncio.sleep(0.45)
        reads = fake.reads
        # 0.45 s at 20 a second is 9: about that, never flat out (the spike's
        # thousands a second) and never one a page's ask. Loose below, for a
        # loaded machine.
        assert 3 <= reads <= 12, reads
        await until(lambda: not r.reading, timeout=2)
        assert fake.closed == [1], "the lease ran out: the connection is let go"
        quiet = fake.reads
        await asyncio.sleep(0.2)
        assert fake.reads == quiet, "with no page asking it costs nothing"
        # And it starts again on the next ask, on a new connection.
        assert r.ask()["state"] == "starting"
        await until(lambda: fake.reads > quiet)
        assert fake.opened == [1, 2]
        await r.close()

    run(body)


def test_every_page_shares_the_one_reading():
    fake = FakeSushi()

    async def body():
        r, _ = reader(fake)
        for _ in range(20):
            r.ask()
            await asyncio.sleep(0.01)
        assert fake.opened == [1]
        await r.close()

    run(body)


def test_nothing_heard_is_no_note_and_no_tuner_is_said_as_such():
    fake = FakeSushi(0.0)

    async def body():
        r, _ = reader(fake)
        r.ask()
        await until(lambda: fake.reads >= 2)
        said = r.ask()
        assert (said["state"], said["hz"]) == ("quiet", 0.0) and "note" not in said
        fake.find_none = True
        r._found_at = float("-inf")  # the next look for it, as a second on
        await until(lambda: r.ask()["state"] == "no_tuner")
        assert "no channel on the guitar" in r.ask()["reason"]
        await r.close()

    run(body)


def test_a_rig_with_no_tuner_is_looked_at_once_a_second_not_every_read():
    """The page asks about a rig with none once a second, which keeps the
    lease: the reader then looks for the tuner every `find_s`, not every
    tick (review of PR #277)."""
    fake = FakeSushi()
    fake.find_none = True

    async def body():
        r, _ = reader(fake, period_s=0.02, find_s=0.3, lease_s=5.0)
        r.ask()
        await until(lambda: r.ask()["state"] == "no_tuner")
        began = fake.finds
        await asyncio.sleep(0.95)
        r.ask()
        looked = fake.finds - began
        # 0.95 s at one look every 0.3 s is 3 or 4 (it was ~47, one a tick).
        assert 2 <= looked <= 4, looked
        assert fake.reads == 0 and fake.opened == [1]
        await r.close()

    run(body)


def test_a_tuner_found_is_looked_for_again_only_every_find_s():
    fake = FakeSushi()

    async def body():
        r, _ = reader(fake, period_s=0.02, find_s=0.3, lease_s=5.0)
        r.ask()
        await until(lambda: fake.reads >= 1)
        await asyncio.sleep(0.95)
        r.ask()
        assert 3 <= fake.finds <= 5, fake.finds
        assert fake.reads >= 20
        await r.close()

    run(body)


def test_a_connection_that_arrives_after_close_is_closed():
    """`close` while a connect is in flight: the connection it returns,
    however late, is closed, not left open (review of PR #277)."""
    fake = FakeSushi()
    fake.hang = "connect"

    async def body():
        r, _ = reader(fake, call_timeout=5.0)
        r.ask()
        await until(lambda: "connect" in fake.entered)
        await r.close()
        assert fake.opened == []
        fake.released.set()
        await until(lambda: fake.opened == [1] and fake.closed == [1])

    run(body)


def test_a_close_queued_behind_a_stuck_read_still_runs_after_close():
    """A read Sushi does not answer holds the reader's thread; the close of
    its connection is queued behind it, and `close` must not cancel it."""
    fake = FakeSushi()

    async def body():
        r, _ = reader(fake, call_timeout=0.3)
        r.ask()
        await until(lambda: r.ask()["state"] == "note")
        fake.hang = "read"
        await until(lambda: "read" in fake.entered)
        # Closed while the read is still inside Sushi: the reader's close of
        # its connection is queued behind it, waited for, and outlasts that.
        await r.close()
        assert fake.closed == []
        fake.released.set()
        await until(lambda: fake.closed == [1])

    run(body)


def test_no_rig_up_connects_to_nothing():
    fake = FakeSushi()

    async def body():
        r, state = reader(fake, up=False)
        r.ask()
        await until(lambda: r.ask()["state"] == "no_rig")
        assert fake.opened == []
        state["up"] = True
        await until(lambda: r.ask()["state"] == "note")
        await r.close()

    run(body)


def test_while_a_lifecycle_command_runs_it_holds_no_connection_and_finds_the_tuner_again_after():
    """An id from before a restart may name another processor in the next
    Sushi, so nothing is held across one."""
    fake = FakeSushi()

    async def body():
        r, state = reader(fake)
        r.ask()
        await until(lambda: r.ask()["state"] == "note")
        state["busy"] = True
        await until(lambda: r.ask()["state"] == "busy")
        assert fake.closed == [1]
        state["busy"] = False
        await until(lambda: r.ask()["state"] == "note")
        assert fake.opened == [1, 2] and fake.finds == 2
        await r.close()

    run(body)


def test_a_failed_read_is_said_and_the_next_is_on_a_new_connection():
    fake = FakeSushi()

    async def body():
        r, _ = reader(fake)
        r.ask()
        await until(lambda: r.ask()["state"] == "note")
        fake.fail = RuntimeError("Sushi went away")
        await until(lambda: r.ask()["state"] == "unreachable")
        assert "Sushi went away" in r.ask()["reason"] and fake.closed == [1]
        fake.fail = None
        await until(lambda: r.ask()["state"] == "note")
        assert fake.opened == [1, 2]
        await r.close()

    run(body)


def test_a_read_sushi_does_not_answer_is_waited_for_and_nothing_else_is_asked_meanwhile():
    fake = FakeSushi()

    async def body():
        r, _ = reader(fake, call_timeout=0.1)
        r.ask()
        await until(lambda: r.ask()["state"] == "note")
        fake.hang = "read"
        await until(lambda: r.ask()["state"] == "unreachable")
        assert "did not answer" in r.ask()["reason"] or "has not answered" in r.ask()["reason"]
        stuck = fake.reads
        await asyncio.sleep(0.2)
        assert fake.reads == stuck, "no read while one is stuck"
        fake.hang = None
        fake.released.set()
        await until(lambda: r.ask()["state"] == "note")
        assert 1 in fake.closed and len(fake.opened) == 2, "the stuck one's connection closed once back, a new one opened"
        await r.close()

    run(body)


def test_a_reading_that_stops_coming_is_stale_not_the_string():
    fake = FakeSushi()

    async def body():
        r, _ = reader(fake, stale_s=0.5)
        r.ask()
        await until(lambda: r.ask()["state"] == "note")
        await r.close()
        r._closed = False  # as if it were still reading, but with nothing new
        r._read_at = time.monotonic() - 1.0
        said = r._answer({"state": "note", "hz": 110.0, "note": "A", "octave": 2, "cents": 0.0})
        assert said["state"] == "stale" and "1.0s old" in said["reason"]

    run(body)


# --------------------------------------------------------------------------- #
# GET /tuner, through the agent
# --------------------------------------------------------------------------- #

pytest.importorskip("aiohttp")

from aiohttp.test_utils import TestClient, TestServer  # noqa: E402

from sushi_rig.agent import Agent  # noqa: E402

UP = {"verdict": "running", "running": True, "config_name": "electric_board", "message": "up"}


class LiveWithTuner(FakeSushi):
    """The agent's `Live` with the tuner's two calls (the rest unused here)."""

    def tuner_find(self, c):
        return self.find(c)

    def tuner_read(self, c, ids):
        return self.read(c, ids)

    def snapshot(self, c):
        return {"processors": {TUNER: {"bypassed": False, "parameters": {"MIDI_ON": 0.0}},
                               "eq": {"bypassed": False, "parameters": {"Low": 0.5}}},
                "tracks": {"guitar": ["eq", "guitar_send"], TUNER_TRACK: [TUNER], MASTER: ["master_return"]},
                "parameter_info": {TUNER: {"MIDI_ON": {}}, TUNER_TRACK: {"gain": {}}, "eq": {"Low": {}}}}


@pytest.fixture
def fast(monkeypatch):
    for name, value in {"TUNER_LEASE_S": 0.4, "TUNER_PERIOD_S": 0.02, "TUNER_RETRY_S": 0.05}.items():
        monkeypatch.setattr(tuner, name, value)


def served(live, describe=lambda: dict(UP)):
    return Agent(live=live, describe=describe)


def test_get_tuner_reads_on_a_lease_and_live_never_shows_it(fast):
    fake = LiveWithTuner(82.407 * 2 ** (-12 / 1200))
    agent = served(fake)

    async def body():
        async with TestClient(TestServer(agent.app())) as client:
            first = await (await client.get("/tuner")).json()
            assert first["ok"] is True and first["state"] == "starting"
            await until(lambda: fake.reads >= 3)
            said = await (await client.get("/tuner")).json()
            assert (said["state"], said["note"], said["octave"]) == ("note", "E", 2)
            assert said["cents"] == pytest.approx(-12.0, abs=0.01)
            # /live is the rack's: the tuner and its track are not there.
            live = await (await client.get("/live")).json()
            assert TUNER_TRACK not in live["tracks"] and TUNER not in live["processors"]
            assert TUNER not in live["parameter_info"] and TUNER_TRACK not in live["parameter_info"]
            assert live["tracks"]["guitar"] == ["eq", "guitar_send"]
            reads = fake.reads
            await until(lambda: not agent._tuner.reading, timeout=2)
            # Its connection (the first: /live's read made and closed its own) let go.
            assert sorted(fake.closed) == [1, 2] and fake.reads - reads < 40
            # No answer of it is a fault: /health says nothing of the tuner.
            health = await (await client.get("/health")).json()
            assert health["agent"]["last_error"] is None
        assert agent._tuner._closed, "the app's cleanup stopped the reader"

    asyncio.run(body())
    agent._executor.shutdown(wait=True, cancel_futures=True)


def test_get_tuner_with_no_rig_up_and_from_a_stand_in_without_a_tuner(fast):
    fake = LiveWithTuner()
    agent = served(fake, describe=lambda: {"verdict": "absent", "running": False})

    async def body():
        async with TestClient(TestServer(agent.app())) as client:
            await client.get("/tuner")
            for _ in range(100):
                said = await (await client.get("/tuner")).json()
                if said["state"] == "no_rig":
                    break
                await asyncio.sleep(0.01)
            assert said["state"] == "no_rig" and fake.opened == []

    asyncio.run(body())
    agent._executor.shutdown(wait=True, cancel_futures=True)

    plain = Agent(live=object(), describe=lambda: dict(UP))

    async def bare():
        async with TestClient(TestServer(plain.app())) as client:
            response = await client.get("/tuner")
            return response.status, await response.json()

    status, said = asyncio.run(bare())
    assert status == 200 and said["state"] == "unavailable"
    plain._executor.shutdown(wait=True, cancel_futures=True)


@pytest.mark.parametrize("path, body", [
    ("/live/bypass", {"processor": TUNER, "bypassed": True}),
    ("/live/parameter", {"processor": TUNER, "parameter": "MIDI_ON", "value": 1.0}),
    ("/live/parameter", {"processor": TUNER, "parameter": "THRESHOLD", "value": 0.5}),
    ("/live/parameter", {"processor": TUNER_TRACK, "parameter": "gain", "value": 0.5}),
    ("/live/parameters", {"processor": TUNER, "parameters": {"MIDI_ON": 1.0}}),
])
def test_the_agent_refuses_to_change_the_tuner_before_it_touches_sushi(path, body):
    fake = LiveWithTuner()
    agent = served(fake)

    async def go():
        async with TestClient(TestServer(agent.app())) as client:
            response = await client.post(path, json=body)
            return response.status, await response.json()

    status, said = asyncio.run(go())
    assert status == 400 and "the guitar's tuner" in said["reason"], said
    assert fake.opened == [] or fake.reads == 0
    agent._executor.shutdown(wait=True, cancel_futures=True)


def test_a_live_add_onto_the_tuners_track_or_under_its_names_is_refused():
    from sushi_rig import agent as agent_module
    from sushi_rig.agent import AgentError, Conflict

    reading = {"chains": {"guitar": ["guitar_send"], TUNER_TRACK: [TUNER], MASTER: ["master_return"]},
               "ids": {"guitar": 1, "guitar_send": 2, TUNER_TRACK: 3, TUNER: 4, MASTER: 5, "master_return": 6}}
    library = {"plugins": [{"uri": "http://distrho.sf.net/plugins/3BandEQ", "name": "3 Band EQ", "addable": True,
                            "audio": {"in": 2, "out": 2}}]}
    request = agent_module.add_request({"track": TUNER_TRACK, "uri": "http://distrho.sf.net/plugins/3BandEQ",
                                        "name": "eq"}, library)
    with pytest.raises(Conflict, match="the guitar's tuner's own track"):
        agent_module.check_add(reading, request)
    for name in (TUNER, TUNER_TRACK):
        with pytest.raises(AgentError, match="the guitar's tuner"):
            agent_module.add_request({"track": "guitar", "uri": "http://distrho.sf.net/plugins/3BandEQ",
                                      "name": name}, library)


def test_a_save_or_any_command_but_a_start_stop_or_switch_leaves_the_reader_reading(fast, monkeypatch):
    """The lifecycle lock is held by saves, rig file and setlist edits, an
    amp change, an undo and the MIDI follow-up too: none of them changes
    Sushi, so none greys the tuner or drops its connection. Only a start,
    a stop, a restart or a switch does (`_changes_sushi`). Review of PR #277."""
    # A lease no stall of the test's process runs out. `fast`'s 0.4 s, asked
    # every 0.1 s, left 0.3 s: a runner that paused the process that long,
    # anywhere from the first read to the save's last, had the reader let go
    # for want of an ask and open a second connection (CI, #461: [1, 2] after
    # 9 reads; a 0.45 s pause in the save gives exactly that). The lease is
    # not what this test holds; this one is:
    # test_get_tuner_reads_on_a_lease_and_live_never_shows_it.
    monkeypatch.setattr(tuner, "TUNER_LEASE_S", 30.0)
    fake = LiveWithTuner()
    agent = served(fake)
    held = asyncio.Event()
    let_go = asyncio.Event()

    async def run(args):
        held.set()
        await let_go.wait()
        from sushi_rig.supervisor import Outcome

        return Outcome(True, 0, "", "")

    agent.run = run

    async def body():
        async with TestClient(TestServer(agent.app())) as client:
            await client.get("/tuner")
            # A page open on the tuner asks on and keeps the reader's lease:
            # the test's own waits, run out on a slow thread, closed the
            # connection and had the next ask say "starting".
            asking = asyncio.ensure_future(keep_asking(client))
            try:
                await steps(client)
            finally:
                asking.cancel()
                await asyncio.gather(asking, return_exceptions=True)

    async def steps(client):
        await until(lambda: fake.reads >= 2)
        # A save, as the agent does one: the lifecycle lock, `busy` "save".
        async with agent._lock:
            agent.busy = "save"
            try:
                reads = fake.reads
                await asyncio.sleep(0.25)
                said = await (await client.get("/tuner")).json()
                assert said["state"] == "note", said
                assert fake.reads > reads and fake.opened == [1] and fake.closed == [], "still on its connection"
            finally:
                agent.busy = None
        # A restart: the reader stands back, connection closed, until it is done.
        restart = asyncio.ensure_future(agent._lifecycle_steps([["restart"]]))
        await held.wait()
        await until(lambda: 1 in fake.closed)
        said = await (await client.get("/tuner")).json()
        assert said["state"] == "busy" and "starting, stopping or switching" in said["reason"]
        # Standing back, it reads nothing: a read counted past this one is
        # on the new connection, and its answer is said as it is counted
        # (`TunerReader._tick`); the connection's opening is a step before.
        before = agent._tuner.reads
        let_go.set()
        await restart
        await until(lambda: len(fake.opened) == 2 and agent._tuner.reads > before)
        said = await (await client.get("/tuner")).json()
        assert said["state"] == "note"

    asyncio.run(body())
    agent._executor.shutdown(wait=True, cancel_futures=True)


def test_live_plugins_leaves_the_tuner_out_as_live_does():
    """GET /live/plugins once called guitar_tuner a "return" (review of PR
    #277): it is the compiler's and no channel's, left out as /live leaves it."""
    fake = LiveWithTuner()

    def plugins(c):
        return {"eq": {"track": "guitar", "uri": "http://distrho.sf.net/plugins/3BandEQ", "uid": None, "type": "lv2"},
                "guitar_send": {"track": "guitar", "uri": None, "uid": rigfile.SEND_UID, "type": "internal"},
                TUNER: {"track": TUNER_TRACK, "uri": TUNER_URI, "uid": None, "type": "lv2"},
                "master_return": {"track": MASTER, "uri": None, "uid": rigfile.RETURN_UID, "type": "internal"}}

    fake.plugins = plugins
    agent = served(fake)

    async def body():
        async with TestClient(TestServer(agent.app())) as client:
            response = await client.get("/live/plugins")
            return response.status, await response.json()

    status, said = asyncio.run(body())
    agent._executor.shutdown(wait=True, cancel_futures=True)
    assert status == 200, said
    assert TUNER not in said["processors"] and TUNER_TRACK not in said["processors"]
    assert said["processors"]["guitar_send"]["role"] == "send"
    assert said["processors"]["master_return"]["role"] == "return"
    assert said["processors"]["eq"]["role"] is None
