"""A channel put in or taken out of the running rig whole (#400): the plan
(`rigfile.diff`'s `add_tracks` and `remove_tracks`), the commands that make
it (`live.add_live_track`, `live.remove_live_track`, against a stand-in
elkpy controller that carries each command out and reads back what it
holds), and the graph's links for it (livechannel.py, against a stand-in
`pw-link`).

The plans are of rigs compiled for real, against the frozen machine file
and a copy of it with the synth fixture's pickup: the shapes Sushi is sent
are the compiler's. What Sushi 1.3.0 does with the commands, beside a
channel playing on JACK, is tests/test_live_channels_sushi.py's.
"""

from __future__ import annotations

import copy
import sys
from types import SimpleNamespace

import pytest
import yaml

from sushi_rig import live, livechannel, ramp, rigedit, rigfile
from sushi_rig.machine import MachineSpec
from sushi_rig.rig import compile_rig_draft

from rig_fixtures import FROZEN_MACHINE, FROZEN_SYNTH_MACHINE, frozen_checkout

OVERDRIVE = "http://drobilla.net/plugins/mda/Overdrive"
JX10 = "http://drobilla.net/plugins/mda/JX10"


@pytest.fixture(scope="module")
def checkout(tmp_path_factory):
    """The frozen checkout, its machine file given the synth fixture's pickup
    beside its own controller, so a synth channel compiles against it."""
    root = frozen_checkout(tmp_path_factory.mktemp("live-channels") / "checkout")
    machine = root / "machines" / FROZEN_MACHINE.name
    raw = yaml.safe_load(machine.read_text())
    raw["controllers"]["pickup"] = yaml.safe_load(FROZEN_SYNTH_MACHINE.read_text())["controllers"]["pickup"]
    # A USB mic, an input no channel of the frozen rigs plays from: a channel
    # added live on one a running channel plays is a restart (`shared_input`).
    raw["roles"]["mic-in"] = {"ports": ["USB mic:capture_MONO"], "mono_to_stereo": True}
    machine.write_text(yaml.safe_dump(raw, sort_keys=False))
    return root, machine


def rig(checkout, name="guitar_vocal", change=None):
    root, machine = checkout
    raw = yaml.safe_load((root / "config" / "rigs" / f"{name}.yaml").read_text())
    if change:
        change(raw)
    return raw


def compiled(checkout, raw):
    root, machine = checkout
    return compile_rig_draft(copy.deepcopy(raw), root, machine)


def plus(raw, *entries):
    for entry in entries:
        raw = rigedit.with_channel(raw, entry)
    return raw


VOX2 = {"name": "vox2", "input": "mic-in", "width": "mono", "level": -3.0, "pan": -20,
        "chain": [{"name": "vox2_drive", "uri": OVERDRIVE}]}
LEAD = {"name": "lead", "input": "midi", "device": "pickup", "midi_channels": [5],
        "chain": [{"name": "lead_synth", "uri": JX10}]}
PAD = {"name": "pad", "input": "midi", "device": "pickup", "chain": [{"name": "pad_synth", "uri": JX10}]}


def grouped(raw):
    raw["recording"] = {"groups": ["a", "b"]}
    raw["channels"][0]["group"] = "a"
    raw["channels"][1]["group"] = "b"


# --------------------------------------------------------------------------- #
# The plan
# --------------------------------------------------------------------------- #

def test_a_channel_added_live_is_one_step_holding_everything_its_track_needs(checkout):
    raw = rig(checkout)
    running, upcoming = compiled(checkout, raw), compiled(checkout, plus(raw, VOX2))
    plan = rigfile.diff(running, upcoming, add_tracks=("vox2",))
    assert isinstance(plan, rigfile.SwitchPlan), plan
    assert [s.op for s in plan.steps] == ["add_track"], "nothing else of the rig changes"
    args = plan.steps[0].args
    track = next(t for t in upcoming["tracks"] if t["name"] == "vox2")
    assert args["track"] == "vox2" and args["channels"] == 2 and args["source"] == "mic-in"
    assert args["inputs"] == track["inputs"] and args["outputs"] == track["outputs"]
    assert [p["name"] for p in args["plugins"]] == [p["name"] for p in track["plugins"]] == [
        "vox2_drive", "vox2_send", "vox2_send_r"], "a panned channel's two sends, last, as compiled"
    state = {e["processor"]: e for e in upcoming["initial_state"]}
    for send in ("vox2_send", "vox2_send_r"):
        assert args["state"][send]["parameters"] == state[send]["parameters"]
        assert args["state"][send]["properties"] == {"destination_name": rigfile.RETURN}
    assert args["keyboard"] == []
    # Its stem is the next free pair, and the channels already there keep theirs.
    assert track["outputs"] == [{"engine_bus": 3, "track_bus": 0}]
    assert {t["name"]: t for t in running["tracks"]}["vocal"] == {t["name"]: t for t in upcoming["tracks"]}["vocal"]
    assert rigfile.apply_to_chains({"guitar": ["g"]}, plan) == {"guitar": ["g"], "vox2": [
        "vox2_drive", "vox2_send", "vox2_send_r"]}


def test_a_track_not_named_is_still_the_restart_it_always_was(checkout):
    raw = rig(checkout)
    running, upcoming = compiled(checkout, raw), compiled(checkout, plus(raw, VOX2))
    assert rigfile.diff(running, upcoming).codes == ["track_added"]
    assert rigfile.diff(running, upcoming, add_tracks=("other",)).codes == ["track_added"]
    with pytest.raises(TypeError, match="collection of track names"):
        rigfile.diff(running, upcoming, add_tracks="vox2")


def test_a_grouped_rigs_channel_goes_to_its_groups_return_and_has_no_stem(checkout):
    raw = rig(checkout, change=grouped)
    running = compiled(checkout, raw)
    for group, destination in (("b", rigfile.group_return("b")), (None, rigfile.RETURN)):
        entry = dict(VOX2, pan=0)
        if group:
            entry["group"] = group
        upcoming = compiled(checkout, plus(raw, entry))
        plan = rigfile.diff(running, upcoming, add_tracks=("vox2",))
        assert [s.op for s in plan.steps] == ["add_track"], plan
        args = plan.steps[0].args
        assert args["outputs"] == [], "no stem of its own in a grouped rig"
        assert args["state"]["vox2_send"]["properties"] == {"destination_name": destination}
        assert [p["name"] for p in args["plugins"]][-1] == "vox2_send"


def test_a_synth_channel_on_an_instrument_the_rig_has_is_added_with_its_keyboard_connection(checkout):
    # Grouped: four channels' stems would be more outputs than Sushi has.
    raw = plus(rig(checkout, change=grouped), PAD)
    running, upcoming = compiled(checkout, raw), compiled(checkout, plus(raw, LEAD))
    plan = rigfile.diff(running, upcoming, add_tracks=("lead",))
    assert [s.op for s in plan.steps] == ["add_track"], plan
    args = plan.steps[0].args
    assert args["keyboard"] == [{"port": 1, "channel": 5, "raw_midi": False}]
    assert args["inputs"] == [] and args["source"] is None
    # Taken out again live: its connection goes with it, and the rest of
    # Sushi's MIDI section is the same.
    back = rigfile.diff(upcoming, running, remove_tracks=("lead",))
    assert [s.as_dict() for s in back.steps] == [{"op": "remove_track", "track": "lead"}]


def test_a_synth_channel_on_an_instrument_no_input_is_open_for_is_a_restart(checkout):
    raw = rig(checkout)
    running, upcoming = compiled(checkout, raw), compiled(checkout, plus(raw, LEAD))
    assert rigfile.diff(running, upcoming, add_tracks=("lead",)).codes == ["host"], \
        "Sushi opens its MIDI inputs at the start"


def test_a_guitar_channel_that_brings_the_tuner_is_a_restart_that_names_the_tuner(checkout):
    raw = rig(checkout, change=lambda r: r.__setitem__("channels", [r["channels"][1]]))
    running = compiled(checkout, raw)
    guitar = {"name": "gtr", "input": "guitar-in", "width": "mono", "chain": []}
    upcoming = compiled(checkout, plus(raw, guitar))
    decided = rigfile.diff(running, upcoming, add_tracks=("gtr", rigfile.TUNER_TRACK))
    assert isinstance(decided, rigfile.NeedsRestart)
    assert [r.as_dict() for r in decided.reasons if r.code == "track_added"] == [
        {"code": "track_added", "detail": "track 'tuner'"}], "the tuner is the compiler's, never added live"


def test_a_channel_on_an_input_a_running_channel_plays_is_a_restart_that_says_why(checkout):
    """#428's review, M2: a blend made live would reach the mix a chunk
    (64 samples) behind the channel on the same input, a comb filter with
    its first notch near 375 Hz at 48 kHz, until the next start."""
    raw = rig(checkout)
    running = compiled(checkout, raw)
    upcoming = compiled(checkout, plus(raw, dict(VOX2, input="vocal-in")))
    decided = rigfile.diff(running, upcoming, add_tracks=("vox2",))
    assert decided.codes == ["shared_input"]
    assert decided.reasons[0].detail.startswith("channel 'vox2' plays from vocal-in, as 'vocal' does")
    assert "comb filter" in decided.reasons[0].detail and "375 Hz" in decided.reasons[0].detail
    # By engine input, on a role of its own (a machine file mapping two
    # roles to one port): the same.
    upcoming = compiled(checkout, plus(raw, VOX2))
    vocal = next(t for t in upcoming["tracks"] if t["name"] == "vocal")
    next(t for t in upcoming["tracks"] if t["name"] == "vox2")["inputs"] = copy.deepcopy(vocal["inputs"])
    decided = rigfile.diff(running, upcoming, add_tracks=("vox2",))
    assert decided.codes == ["shared_input"] and "plays from the same Sushi input, as 'vocal' does" in \
        decided.reasons[0].detail
    # On an input no running channel plays from: live.
    assert isinstance(rigfile.diff(running, compiled(checkout, plus(raw, VOX2)), add_tracks=("vox2",)),
                      rigfile.SwitchPlan)


def test_a_channel_on_the_tuners_input_alone_is_no_blend_and_an_engine_bus_is_counted(checkout):
    """#428's re-review: the tuner's track reads its input and plays nothing
    into the mix, so a channel on an input only it reads is live; and an
    input entry by engine bus is its two channels, so one on the bus a
    running channel's channel is in is a blend."""
    raw = rig(checkout)
    running = compiled(checkout, raw)
    upcoming = compiled(checkout, plus(raw, VOX2))
    tuner_r = next(t for t in running["tracks"] if t["name"] == rigfile.TUNER_TRACK)
    tuner_n = next(t for t in upcoming["tracks"] if t["name"] == rigfile.TUNER_TRACK)
    vox2 = next(t for t in upcoming["tracks"] if t["name"] == "vox2")
    taken = {e.get("engine_channel") for t in running["tracks"] if t["name"] != rigfile.TUNER_TRACK
             for e in t.get("inputs") or []}
    free = next(c for c in range(8) if c not in taken and c not in {e.get("engine_channel") for e in vox2["inputs"]})
    for tuner in (tuner_r, tuner_n):
        tuner["inputs"] = [{"engine_channel": free, "track_channel": 0}]
    vox2["inputs"] = [{"engine_channel": free, "track_channel": 0}, {"engine_channel": free, "track_channel": 1}]
    assert isinstance(rigfile.diff(running, upcoming, add_tracks=("vox2",)), rigfile.SwitchPlan), \
        "only the tuner reads it"
    vocal = next(t for t in running["tracks"] if t["name"] == "vocal")
    channel = next(e["engine_channel"] for e in vocal["inputs"] if "engine_channel" in e)
    vox2["inputs"] = [{"engine_bus": channel // 2, "track_bus": 0}]
    decided = rigfile.diff(running, upcoming, add_tracks=("vox2",))
    assert isinstance(decided, rigfile.NeedsRestart) and "shared_input" in decided.codes, decided


def test_a_channel_on_the_amps_input_while_the_amp_runs_is_a_restart(checkout):
    raw = rig(checkout)
    running, upcoming = compiled(checkout, raw), compiled(checkout, plus(raw, dict(VOX2, input="guitar-in")))
    for config in (running, upcoming):
        config["_amp"] = {"model": "amp/models/a.nam"}
    # On the guitar's input beside the guitar channel: a blend as well
    # (`shared_input`, #428's review, M2), whatever the amp.
    assert rigfile.diff(running, upcoming, add_tracks=("vox2",)).codes == ["channel_amp", "shared_input"]
    assert rigfile.diff(running, upcoming, add_tracks=("vox2",), amp_off=True).codes == ["shared_input"], \
        "a run with no amp wires it as the patchbay does: not channel_amp"
    other = compiled(checkout, plus(raw, VOX2))
    other["_amp"] = {"model": "amp/models/a.nam"}
    assert isinstance(rigfile.diff(running, other, add_tracks=("vox2",)), rigfile.SwitchPlan)


def test_a_channel_on_a_shared_amps_input_other_than_the_guitars_is_a_restart(checkout):
    """#428's review, L2, now that #417 lets the shared amp sit on another
    input (its `input:`): the amp on vocal-in stands in front of a channel
    added there, which only a start wires through it; one added on the
    guitar's input is then not behind the amp (a blend still, `shared_input`)."""
    def on_vocal_in(raw):
        raw["amp"] = {"model": "amp/models/a.nam", "input": "vocal-in"}

    raw = rig(checkout, change=on_vocal_in)
    running = compiled(checkout, raw)
    assert running["_amp"]["input"] == "vocal-in", running["_amp"]
    behind = compiled(checkout, plus(raw, dict(VOX2, input="vocal-in")))
    decided = rigfile.diff(running, behind, add_tracks=("vox2",))
    assert isinstance(decided, rigfile.NeedsRestart) and decided.codes == ["channel_amp", "shared_input"], decided
    assert "channel 'vox2' is on vocal-in, which the amp is wired in front of" in decided.reasons[0].detail
    assert rigfile.diff(running, behind, add_tracks=("vox2",), amp_off=True).codes == ["shared_input"], \
        "a run with no amp: not channel_amp"
    on_guitar = rigfile.diff(running, compiled(checkout, plus(raw, dict(VOX2, input="guitar-in"))),
                             add_tracks=("vox2",))
    assert on_guitar.codes == ["shared_input"], on_guitar
    assert isinstance(rigfile.diff(running, compiled(checkout, plus(raw, VOX2)), add_tracks=("vox2",)),
                      rigfile.SwitchPlan), "mic-in, away from the amp: live"


def test_a_channel_added_while_another_moves_group_is_one_live_plan(checkout):
    """#428 with master's group moves (#400): one switch that moves the
    vocal from group b to a and adds a channel in group b is planned live,
    the move first and the add after, and the added track (which has no
    running send to move) is not looked for among the moves."""
    raw = rig(checkout, change=grouped)
    running = compiled(checkout, raw)
    moved = copy.deepcopy(raw)
    moved["channels"][1]["group"] = "a"
    upcoming = compiled(checkout, plus(moved, dict(VOX2, group="b")))
    plan = rigfile.diff(running, upcoming, add_tracks=("vox2",))
    assert isinstance(plan, rigfile.SwitchPlan), plan
    ops = [s.op for s in plan.steps]
    assert ops.count("move_group") == 1 and ops.count("add_track") == 1, ops
    assert ops.index("move_group") < ops.index("add_track"), ops
    (move,) = [s for s in plan.steps if s.op == "move_group"]
    assert move.args["track"] == "vocal" and move.args["destination"] == "group_a_return", move.args
    (added,) = [s for s in plan.steps if s.op == "add_track"]
    sends = {name: e["properties"]["destination_name"] for name, e in added.args["state"].items()
             if (e.get("properties") or {}).get("destination_name")}
    assert set(sends.values()) == {"group_b_return"}, sends


def test_a_channel_with_an_amp_of_its_own_is_a_restart(checkout):
    """An amp per channel (#417): the channel's NAM is a Carla started with
    the rig, so a channel added with one is a restart, said by part 4's
    own reason (#451), rather than a track added live with no amp in front
    of it."""
    raw = rig(checkout)
    running = compiled(checkout, raw)
    upcoming = compiled(checkout, plus(raw, dict(VOX2, width="mono", amp={"model": "amp/models/a.nam"})))
    assert [a["channel"] for a in upcoming["_amps"]] == ["vox2"]
    decided = rigfile.diff(running, upcoming, add_tracks=("vox2",))
    assert isinstance(decided, rigfile.NeedsRestart) and decided.codes == ["amp"], decided
    assert decided.reasons[0].detail == ("channel vox2 has an amp of its own in the next rig, a Carla that is "
                                         "started with the rig")


@pytest.mark.parametrize("change, code", [
    (lambda t, s: t["plugins"][0].update(type="vst3x"), "plugin_type"),
    (lambda t, s: s.append({"processor": "vox2_drive", "program": 2}), "program"),
    (lambda t, s: s.append({"processor": "vox2_drive", "properties": {"file": "x"}}), "properties"),
    (lambda t, s: [e for e in s if e["processor"] == "vox2_send"][0]["properties"].update(other="y"), "properties"),
])
def test_what_no_live_operation_sets_on_an_added_track_is_a_restart(checkout, change, code):
    raw = rig(checkout)
    running, upcoming = compiled(checkout, raw), compiled(checkout, plus(raw, VOX2))
    track = next(t for t in upcoming["tracks"] if t["name"] == "vox2")
    change(track, upcoming["initial_state"])
    assert rigfile.diff(running, upcoming, add_tracks=("vox2",)).codes == [code]


def test_a_channel_added_and_taken_out_again_are_each_one_step_back_to_where_it_was(checkout):
    raw = rig(checkout)
    running, upcoming = compiled(checkout, raw), compiled(checkout, plus(raw, VOX2))
    there = rigfile.diff(running, upcoming, add_tracks=("vox2",))
    back = rigfile.diff(upcoming, running, remove_tracks=("vox2",))
    chains = {t["name"]: [p["name"] for p in t["plugins"]] for t in running["tracks"]}
    assert rigfile.apply_to_chains(rigfile.apply_to_chains(chains, there), back) == chains
    assert [s.op for s in back.steps] == ["remove_track"]


def test_a_mute_in_the_file_stays_bypassed_on_the_track_added(checkout):
    raw = rig(checkout)
    running = compiled(checkout, raw)
    upcoming = compiled(checkout, plus(raw, dict(VOX2, mute=True, pan=0)))
    args = rigfile.diff(running, upcoming, add_tracks=("vox2",)).steps[0].args
    assert args["state"]["vox2_send"]["bypassed"] is True


# --------------------------------------------------------------------------- #
# The commands, against a stand-in Sushi
# --------------------------------------------------------------------------- #

class _Done:
    error = False

    def is_set(self):
        return True


class _Sushi:
    """Tracks, processors, their parameters, bypass and properties, the
    audio routing and the keyboard connections, every command carried out
    at once and recorded (`done`), with the time it was sent (`at`, from
    the stand-in clock). `fail` names a command (by its record) that raises,
    the first time it is sent."""

    def __init__(self, clock, fail=()):
        self.audio_graph = self.parameters = self.audio_routing = self.midi_controller = self
        self.clock = clock
        self.names = {1: "stays", 2: "stays_send"}
        self.tracks = {1: [2]}
        self.values = {(2, "gain"): 0.8}
        self.bypassed = {2: False}
        self.props = {2: rigfile.RETURN}
        self.ins: dict[int, list] = {1: [(0, 0), (1, 0)]}
        self.outs: dict[int, list] = {1: [(0, 2), (1, 3)]}
        self.kbd: list = []
        self.fail = set(fail)
        self.done: list = []
        self.at: list = []

    def _id(self, name):
        return {v: k for k, v in self.names.items()}[name]

    def _new(self, name):
        pid = max(self.names) + 1
        self.names[pid] = name
        return pid

    def _do(self, record, change):
        self.done.append(record)
        self.at.append(self.clock[0])
        if record in self.fail:
            self.fail.discard(record)
            raise RuntimeError(f"Sushi refused {record}")
        change()
        return _Done()

    # reads
    def get_all_tracks(self):
        return [SimpleNamespace(id=t, name=self.names[t]) for t in self.tracks]

    def get_track_id(self, name):
        return self._id(name)

    def get_processor_id(self, name):
        return self._id(name)

    def get_track_processors(self, tid):
        return [SimpleNamespace(id=p, name=self.names[p]) for p in self.tracks[tid]]

    def get_processor_bypass_state(self, pid):
        return self.bypassed[pid]

    def get_parameter_id(self, pid, name):
        return name

    def get_parameter_info(self, pid, param):
        return SimpleNamespace(min_domain_value=0.0, max_domain_value=1.0)

    def get_parameter_value(self, pid, param):
        return self.values.get((pid, param), 0.5)

    def get_processor_properties(self, pid):
        return [SimpleNamespace(id=0, name="destination_name")] if pid in self.props else []

    def get_property_value(self, pid, prop):
        return self.props[pid]

    def get_input_connections_for_track(self, tid):
        return [SimpleNamespace(track_channel=t, engine_channel=e) for t, e in self.ins.get(tid, [])]

    def get_output_connections_for_track(self, tid):
        return [SimpleNamespace(track_channel=t, engine_channel=e) for t, e in self.outs.get(tid, [])]

    def get_all_kbd_input_connections(self):
        return [SimpleNamespace(track=t, channel=c, port=p, raw_midi=r) for t, c, p, r in self.kbd]

    # commands
    def create_track(self, name, channels):
        def make():
            self.tracks[self._new(name)] = []
        return self._do(("create_track", name, channels), make)

    def create_processor_on_track(self, name, uid, path, processor_type, track_id, before_processor, add_to_back):
        def make():
            assert add_to_back, "every processor of a track made live goes on at the back"
            pid = self._new(name)
            self.tracks[track_id].append(pid)
            self.bypassed[pid] = False
            if uid == rigfile.SEND_UID:
                self.props[pid] = ""
        return self._do(("create", name, uid or path), make)

    def set_parameter_value(self, pid, param, value):
        return self._do(("set", self.names[pid], param, value), lambda: self.values.__setitem__((pid, param), value))

    def set_property_value(self, pid, prop, value):
        return self._do(("destination", self.names[pid], value), lambda: self.props.__setitem__(pid, value))

    def set_processor_bypass_state(self, pid, state):
        return self._do(("bypass", self.names[pid], state), lambda: self.bypassed.__setitem__(pid, state))

    def connect_output_channel_from_track(self, tid, t, e):
        return self._do(("out", self.names[tid], t, e), lambda: self.outs.setdefault(tid, []).append((t, e)))

    def connect_input_channel_to_track(self, tid, t, e):
        return self._do(("in", self.names[tid], t, e), lambda: self.ins.setdefault(tid, []).append((t, e)))

    def connect_kbd_input_to_track(self, tid, channel, port, raw):
        return self._do(("kbd", self.names[tid], channel, port, raw), lambda: self.kbd.append((tid, channel, port, raw)))

    def disconnect_output(self, tid, t, e):
        return self._do(("out off", self.names[tid], t, e), lambda: self.outs[tid].remove((t, e)))

    def disconnect_input(self, tid, t, e):
        return self._do(("in off", self.names[tid], t, e), lambda: self.ins[tid].remove((t, e)))

    def disconnect_kbd_input(self, tid, channel, port, raw):
        return self._do(("kbd off", self.names[tid], channel, port), lambda: self.kbd.remove((tid, channel, port, raw)))

    def delete_processor_from_track(self, pid, tid):
        return self._do(("delete", self.names[pid]), lambda: self.tracks[tid].remove(pid))

    def delete_track(self, tid):
        def gone():
            name = self.names[tid]
            assert not self.ins.get(tid) and not self.outs.get(tid), f"{name} deleted while still connected"
            self.tracks.pop(tid)
        return self._do(("delete_track", self.names[tid]), gone)

    def chain(self, name):
        return [self.names[p] for p in self.tracks[self._id(name)]]


@pytest.fixture
def clock(monkeypatch):
    """Stand-in elkpy types, and `time.sleep` as a clock that only moves when
    slept on, so the order of a ramp's wait and the commands round it is read
    exactly."""
    stand_in = SimpleNamespace(PluginType=SimpleNamespace(INTERNAL=1, VST2X=2, VST3X=3, LV2=4))
    monkeypatch.setitem(sys.modules, "elkpy", SimpleNamespace(sushi_info_types=stand_in))
    monkeypatch.setitem(sys.modules, "elkpy.sushi_info_types", stand_in)
    monkeypatch.setattr(live, "CONFIRM_TIMEOUT", 0.5)
    now = [0.0]
    monkeypatch.setattr(live.time, "sleep", lambda s: now.__setitem__(0, now[0] + s))
    return now


def spec(**change):
    out = {"track": "vox2", "channels": 2, "source": "vocal-in",
           "inputs": [{"engine_channel": 1, "track_channel": 0}, {"engine_channel": 1, "track_channel": 1}],
           "outputs": [{"engine_bus": 2, "track_bus": 0}],
           "plugins": [{"name": "vox2_drive", "type": "lv2", "uri": OVERDRIVE},
                       {"name": "vox2_send", "type": "internal", "uid": rigfile.SEND_UID},
                       {"name": "vox2_send_r", "type": "internal", "uid": rigfile.SEND_UID}],
           "state": {"vox2_drive": {"parameters": {"Drive": 0.3}},
                     "vox2_send": {"parameters": {"gain": 0.7, "channel_count": 0.0625},
                                   "properties": {"destination_name": rigfile.RETURN}},
                     "vox2_send_r": {"parameters": {"gain": 0.6, "channel_count": 0.0625, "start_channel": 0.0625,
                                                    "dest_channel": 0.0625},
                                     "properties": {"destination_name": rigfile.RETURN}}},
           "keyboard": []}
    out.update(change)
    return out


def test_a_track_is_built_silent_its_sends_pointed_and_bypassed_then_fed_then_ramped_in(clock):
    sushi = _Sushi(clock)
    live.add_live_track(spec(), controller=sushi)
    assert sushi.chain("vox2") == ["vox2_drive", "vox2_send", "vox2_send_r"]
    done = sushi.done
    first = {}
    for i, record in enumerate(done):
        first.setdefault(record[0], i)
    assert done[0] == ("create_track", "vox2", 2)
    assert [r[1] for r in done if r[0] == "create"] == ["vox2_drive", "vox2_send", "vox2_send_r"]
    points = [i for i, r in enumerate(done) if r[0] == "destination"]
    offs = [i for i, r in enumerate(done) if r[:3] in (("bypass", "vox2_send", True), ("bypass", "vox2_send_r", True))]
    feeds = [i for i, r in enumerate(done) if r[0] in ("in", "out")]
    ons = [i for i, r in enumerate(done) if r[0] == "bypass" and r[2] is False]
    sets = [i for i, r in enumerate(done) if r[0] == "set"]
    assert max(sets) < min(feeds) and max(points) < min(offs) < max(offs) < min(feeds) < max(feeds) < min(ons), done
    assert max(i for i, r in enumerate(done) if r[0] == "out") < min(i for i, r in enumerate(done) if r[0] == "in"), \
        "its outputs before its source"
    # The ramp out runs on silence: a wait between the last bypass and the
    # first connection, `ramp.SETTLE` with no block given (#428's review, L1).
    assert sushi.at[min(feeds)] - sushi.at[max(offs)] >= ramp.SETTLE - 1e-9
    assert [r for r in done if r[0] == "in"] == [("in", "vox2", 0, 1), ("in", "vox2", 1, 1)]
    assert [r for r in done if r[0] == "out"] == [("out", "vox2", 0, 4), ("out", "vox2", 1, 5)], \
        "bus 2 is engine channels 4 and 5"
    assert [r[1:] for r in done if r[0] == "destination"] == [("vox2_send", rigfile.RETURN),
                                                               ("vox2_send_r", rigfile.RETURN)]
    assert sushi.values[(sushi._id("vox2_send_r"), "gain")] == 0.6
    assert sushi.values[(sushi._id("vox2_drive"), "Drive")] == 0.3
    assert not sushi.bypassed[sushi._id("vox2_send")] and not sushi.bypassed[sushi._id("vox2_send_r")]
    assert not any(r[1] in ("stays", "stays_send") for r in done if len(r) > 1), "the playing channel untouched"


def test_a_synth_track_is_fed_by_its_keyboard_connections_on_sushis_midi_channels(clock):
    sushi = _Sushi(clock)
    live.add_live_track(spec(inputs=[], keyboard=[{"port": 1, "channel": "all", "raw_midi": False},
                                                  {"port": 1, "channel": 3, "raw_midi": False}]), controller=sushi)
    assert [r for r in sushi.done if r[0] == "kbd"] == [("kbd", "vox2", 17, 1, False), ("kbd", "vox2", 4, 1, False)], \
        "the gRPC MidiChannel: 1 to 16, and 17 for all"
    assert not [r for r in sushi.done if r[0] == "in"]


def test_a_muted_channels_sends_are_left_bypassed(clock):
    sushi = _Sushi(clock)
    state = spec()["state"]
    state["vox2_send"]["bypassed"] = state["vox2_send_r"]["bypassed"] = True
    live.add_live_track(spec(state=state), controller=sushi)
    assert not [r for r in sushi.done if r[0] == "bypass" and r[2] is False]
    assert sushi.bypassed[sushi._id("vox2_send")] and sushi.bypassed[sushi._id("vox2_send_r")]


def test_an_add_that_fails_part_way_takes_its_track_out_again(clock):
    sushi = _Sushi(clock, fail=[("in", "vox2", 1, 1)])
    with pytest.raises(RuntimeError, match="Sushi refused"):
        live.add_live_track(spec(), controller=sushi)
    assert [sushi.names[t] for t in sushi.tracks] == ["stays"]
    # Taken out as a removal takes it, its sends still bypassed from before
    # its source was connected: what was connected let go (the stand-in's
    # delete_track refuses a connected track), then deleted whole.
    after = sushi.done[sushi.done.index(("in", "vox2", 1, 1)) + 1:]
    assert [r[0] for r in after] == ["in off", "out off", "out off", "delete_track"], after
    assert sushi.ins[1] == [(0, 0), (1, 0)] and sushi.outs[1] == [(0, 2), (1, 3)], "the playing channel untouched"


def test_an_add_whose_taking_out_fails_too_says_both(clock):
    sushi = _Sushi(clock, fail=[("in", "vox2", 1, 1), ("delete_track", "vox2")])
    with pytest.raises(live.LiveError, match="(?s)refused.*taking it out again failed.*restart"):
        live.add_live_track(spec(), controller=sushi)


def test_a_track_that_is_there_already_is_not_added_again(clock):
    sushi = _Sushi(clock)
    with pytest.raises(live.LiveError, match="already a track 'stays'"):
        live.add_live_track(spec(track="stays"), controller=sushi)
    assert sushi.done == []


def test_a_track_is_taken_out_by_its_sends_ramp_then_let_go_then_deleted_whole(clock):
    sushi = _Sushi(clock)
    live.add_live_track(spec(keyboard=[{"port": 1, "channel": 2, "raw_midi": False}]), controller=sushi)
    sushi.done.clear()
    sushi.at.clear()
    live.remove_live_track("vox2", controller=sushi)
    done = sushi.done
    assert done[:2] == [("bypass", "vox2_send", True), ("bypass", "vox2_send_r", True)], done
    assert sushi.at[2] - sushi.at[1] >= ramp.SETTLE - 1e-9, "the ramp runs out before anything is let go"
    assert [r[0] for r in done[2:]] == ["kbd off", "in off", "in off", "out off", "out off", "delete_track"]
    assert not [r for r in done if r[0] == "delete"], "delete_track alone, its processors still on it"
    assert [sushi.names[t] for t in sushi.tracks] == ["stays"] and sushi.kbd == []


def test_the_ramps_wait_is_the_settle_the_caller_gives(clock):
    """#428's review, L1: the agent passes `ramp.settle` of the block pw-top
    measured; at a 2048 quantum that is over 70 ms, where 30 ms left none."""
    wait = ramp.settle(2048 / 48000)
    assert wait > 0.07
    sushi = _Sushi(clock)
    live.add_live_track(spec(), controller=sushi, settle_s=wait)
    done = sushi.done
    offs = [i for i, r in enumerate(done) if r[0] == "bypass" and r[2] is True]
    feeds = [i for i, r in enumerate(done) if r[0] in ("in", "out")]
    # The stand-in clock is a sum of sleeps: compared within a nanosecond of
    # float rounding, which a whole gate's worth of sleeps first showed.
    assert sushi.at[min(feeds)] - sushi.at[max(offs)] >= wait - 1e-9
    sushi.done.clear()
    sushi.at.clear()
    live.remove_live_track("vox2", controller=sushi, settle_s=wait)
    assert sushi.at[2] - sushi.at[1] >= wait - 1e-9


def test_a_muted_track_is_taken_out_without_touching_its_sends(clock):
    sushi = _Sushi(clock)
    state = spec()["state"]
    state["vox2_send"]["bypassed"] = state["vox2_send_r"]["bypassed"] = True
    live.add_live_track(spec(state=state), controller=sushi)
    sushi.done.clear()
    live.remove_live_track("vox2", controller=sushi)
    assert not [r for r in sushi.done if r[0] == "bypass"]
    with pytest.raises(live.LiveError, match="no track 'vox2'"):
        live.remove_live_track("vox2", controller=sushi)


# --------------------------------------------------------------------------- #
# The links
# --------------------------------------------------------------------------- #

def test_a_channels_input_is_linked_as_the_patchbay_would_link_it_at_the_start(checkout):
    root, machine_file = checkout
    machine = MachineSpec.load(machine_file)
    raw = rig(checkout, change=grouped)
    on_vocal = dict(VOX2, input="vocal-in")
    upcoming = compiled(checkout, plus(raw, on_vocal, dict(on_vocal, name="vox3", width="stereo", pan=0, chain=[])))
    tracks = {t["name"]: t for t in upcoming["tracks"]}
    links = livechannel.input_links(tracks["vox2"], "vocal-in", machine, None)
    assert [(l.out_port, l.in_port) for l in links] == [("Audient iD14:capture_AUX1", "sushi:audio_input_2")]
    stereo = livechannel.input_links(tracks["vox3"], "vocal-in", machine, None)
    assert [(l.out_port, l.in_port) for l in stereo] == [("Audient iD14:capture_AUX1", "sushi:audio_input_3"),
                                                          ("Audient iD14:capture_AUX1", "sushi:audio_input_4")], \
        "a one-port role with mono_to_stereo feeds both halves"
    assert livechannel.input_links({"name": "lead", "inputs": []}, None, machine, None) == []
    at = livechannel.Links.at()
    assert at.link is livechannel.link_track and at.unlink is livechannel.unlink_track
    assert at.check is livechannel.check_track
    assert livechannel.sushi_inputs(tracks["vox3"]) == ["sushi:audio_input_3", "sushi:audio_input_4"]
    assert livechannel.sushi_inputs({"name": "lead", "inputs": []}) == []


class _PwLink:
    """`pw-link` as a stand-in: the links it holds, each call recorded.
    `refuse` are pairs a link is refused for; `undeletable`, pairs `-d`
    fails for with `-d`'s `said`."""

    def __init__(self, held=(), refuse=(), undeletable=(), said="failed to unlink ports: Permission denied"):
        self.held = set(held)
        self.refuse = set(refuse)
        self.undeletable = set(undeletable)
        self.said = said
        self.calls = []

    def run(self, args, **kwargs):
        self.calls.append(list(args))
        if args[1:] == ["-l"]:
            lines = []
            for out, into in sorted(self.held):
                lines += [out, f"  |-> {into}"]
            return SimpleNamespace(returncode=0, stdout="\n".join(lines) + "\n", stderr="")
        if args[1] == "-d":
            if (args[2], args[3]) in self.undeletable:
                return SimpleNamespace(returncode=1, stdout="", stderr=self.said)
            self.held.discard((args[2], args[3]))
            return SimpleNamespace(returncode=0, stdout="", stderr="")
        pair = (args[1], args[2])
        if pair in self.refuse:
            return SimpleNamespace(returncode=1, stdout="", stderr="failed to link ports: refused")
        if pair in self.held:
            return SimpleNamespace(returncode=1, stdout="", stderr="failed to link ports: File exists")
        self.held.add(pair)
        return SimpleNamespace(returncode=0, stdout="", stderr="")


def _planned(monkeypatch, wanted, names):
    monkeypatch.setattr(livechannel, "_planned", lambda track, source, machine: (wanted, names))


def test_link_makes_each_planned_link_by_its_live_names_and_takes_one_there_as_made(monkeypatch):
    from sushi_rig.patchbay import Link

    wanted = [Link("Audient iD14", "Audient iD14:capture_AUX1", "sushi", "sushi:audio_input_2"),
              Link("Audient iD14", "Audient iD14:capture_AUX1", "sushi", "sushi:audio_input_3")]
    names = {"Audient iD14:capture_AUX1": ["alsa_input.id14:capture_AUX1"],
             "sushi:audio_input_2": ["sushi:audio_input_2"], "sushi:audio_input_3": ["sushi:audio_input_3"]}
    _planned(monkeypatch, wanted, names)
    pw = _PwLink(held=[("alsa_input.id14:capture_AUX1", "sushi:audio_input_3")])
    monkeypatch.setattr(livechannel.subprocess, "run", pw.run)
    said = livechannel.link_track({}, "vocal-in", "m.yaml")
    assert said == {"links": [("alsa_input.id14:capture_AUX1", "sushi:audio_input_2"),
                              ("alsa_input.id14:capture_AUX1", "sushi:audio_input_3")], "problems": []}
    pw = _PwLink(refuse=[("alsa_input.id14:capture_AUX1", "sushi:audio_input_2")])
    monkeypatch.setattr(livechannel.subprocess, "run", pw.run)
    said = livechannel.link_track({}, "vocal-in", "m.yaml")
    assert said["links"] == [("alsa_input.id14:capture_AUX1", "sushi:audio_input_3")]
    assert said["problems"] == ["not linked: Audient iD14:capture_AUX1 -> sushi:audio_input_2: pw-link "
                                "alsa_input.id14:capture_AUX1 sushi:audio_input_2: failed to link ports: refused"]
    _planned(monkeypatch, wanted, {"sushi:audio_input_2": ["sushi:audio_input_2"]})
    said = livechannel.link_track({}, "vocal-in", "m.yaml")
    assert said["links"] == [] and all("Audient iD14:capture_AUX1 is not in the graph" in p for p in said["problems"])


VOX2_TRACK = {"name": "vox2", "inputs": [{"engine_channel": 2, "track_channel": 0},
                                         {"engine_channel": 2, "track_channel": 1}]}


def _graph(monkeypatch, names):
    """The live graph `unlink_track` reads for `pw-link`'s names: `names`."""
    from sushi_rig import patchbay

    monkeypatch.setattr(patchbay, "read_pw_dump", lambda timeout=None: "a dump (test)")
    monkeypatch.setattr(patchbay, "live_port_names", lambda dump: dict(names))
    monkeypatch.setattr(livechannel, "_planned", lambda *a: pytest.fail("unlink plans nothing from the role"))


def test_unlink_takes_away_every_link_into_the_tracks_inputs_and_nothing_else(monkeypatch):
    _graph(monkeypatch, {"Audient iD14:capture_AUX1": ["alsa:AUX1"], "sushi:audio_input_2": ["sushi:audio_input_2"]})
    pw = _PwLink(held=[("alsa:AUX1", "sushi:audio_input_2"), ("NAM:Output", "sushi:audio_input_2"),
                       ("alsa:AUX1", "sushi:audio_input_1"), ("sushi:audio_output_0", "alsa:playback_FL")])
    monkeypatch.setattr(livechannel.subprocess, "run", pw.run)
    assert livechannel.unlink_track(VOX2_TRACK, "vocal-in", "m.yaml") == []
    assert pw.held == {("alsa:AUX1", "sushi:audio_input_1"), ("sushi:audio_output_0", "alsa:playback_FL")}
    pw.calls.clear()
    assert livechannel.unlink_track({"name": "lead", "inputs": []}, None, "m.yaml") == [] and pw.calls == [], \
        "a synth channel links nothing"


def test_unlink_with_the_roles_device_unplugged_still_takes_its_links_away(monkeypatch):
    """#428's review, L3: the Sushi inputs are the track's own, so a USB mic
    unplugged since (its port gone from the graph) does not leave a link
    into the input a later channel reuses."""
    _graph(monkeypatch, {"sushi:audio_input_2": ["sushi:audio_input_2"]})  # no mic in the graph
    pw = _PwLink(held=[("USB mic:capture_MONO", "sushi:audio_input_2"), ("alsa:AUX0", "sushi:audio_input_0")])
    monkeypatch.setattr(livechannel.subprocess, "run", pw.run)
    assert livechannel.unlink_track(VOX2_TRACK, "mic-in", "m.yaml") == []
    assert pw.held == {("alsa:AUX0", "sushi:audio_input_0")}
    # Sushi's port not listed by its alias: its alias is the name tried.
    _graph(monkeypatch, {})
    pw = _PwLink(held=[("USB mic:capture_MONO", "sushi:audio_input_2")])
    monkeypatch.setattr(livechannel.subprocess, "run", pw.run)
    assert livechannel.unlink_track(VOX2_TRACK, "mic-in", "m.yaml") == [] and pw.held == set()


def test_unlink_counts_a_link_already_gone_as_gone_and_says_one_it_could_not_take(monkeypatch):
    """`pw-link -d` on a link that went meanwhile says so ("No such file or
    directory"): gone, not a problem. Any other refusal is said."""
    _graph(monkeypatch, {"sushi:audio_input_2": ["sushi:audio_input_2"]})
    pair = ("alsa:AUX1", "sushi:audio_input_2")
    for said in ("failed to unlink ports: No such file or directory", "Error: link not found",
                 "the link does not exist"):
        pw = _PwLink(held=[pair], undeletable=[pair], said=said)
        monkeypatch.setattr(livechannel.subprocess, "run", pw.run)
        assert livechannel.unlink_track(VOX2_TRACK, "vocal-in", "m.yaml") == [], said
    pw = _PwLink(held=[pair], undeletable=[pair])
    monkeypatch.setattr(livechannel.subprocess, "run", pw.run)
    assert livechannel.unlink_track(VOX2_TRACK, "vocal-in", "m.yaml") == [
        "alsa:AUX1 -> sushi:audio_input_2: failed to unlink ports: Permission denied"]


def test_link_tries_the_next_name_a_source_is_listed_under(monkeypatch):
    """A port `pw-link -l` lists under two names (a node renamed): the first
    refused, the second takes it."""
    from sushi_rig.patchbay import Link

    wanted = [Link("Audient iD14", "Audient iD14:capture_AUX1", "sushi", "sushi:audio_input_2")]
    _planned(monkeypatch, wanted, {"Audient iD14:capture_AUX1": ["old.name:capture_AUX1", "alsa:capture_AUX1"],
                                   "sushi:audio_input_2": ["sushi:audio_input_2"]})
    pw = _PwLink(refuse=[("old.name:capture_AUX1", "sushi:audio_input_2")])
    monkeypatch.setattr(livechannel.subprocess, "run", pw.run)
    said = livechannel.link_track({}, "vocal-in", "m.yaml")
    assert said == {"links": [("alsa:capture_AUX1", "sushi:audio_input_2")], "problems": []}
    assert [c[1] for c in pw.calls] == ["old.name:capture_AUX1", "alsa:capture_AUX1"]


def test_check_says_a_port_not_in_the_graph_and_links_nothing(monkeypatch):
    from sushi_rig.patchbay import Link, PatchbayError

    wanted = [Link("USB mic", "USB mic:capture_MONO", "sushi", "sushi:audio_input_2")]
    pw = _PwLink()
    monkeypatch.setattr(livechannel.subprocess, "run", pw.run)
    _planned(monkeypatch, wanted, {"sushi:audio_input_2": ["sushi:audio_input_2"]})
    assert livechannel.check_track({}, "mic-in", "m.yaml") == [
        "not linked: USB mic:capture_MONO -> sushi:audio_input_2: USB mic:capture_MONO is not in the graph"]
    _planned(monkeypatch, wanted, {"USB mic:capture_MONO": ["usb:capture_MONO"],
                                   "sushi:audio_input_2": ["sushi:audio_input_2"]})
    assert livechannel.check_track({}, "mic-in", "m.yaml") == []

    def refused(*args):
        raise PatchbayError(["no live port with alias 'USB mic:capture_MONO'"])

    monkeypatch.setattr(livechannel, "_planned", refused)
    assert livechannel.check_track({"name": "vox2"}, "mic-in", "m.yaml") == [
        "vox2's input (mic-in) cannot be wired: no live port with alias 'USB mic:capture_MONO'"]
    assert pw.calls == [], "a check runs no pw-link"
