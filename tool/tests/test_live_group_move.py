"""A channel moved between recording groups live (#400): `rigfile.diff`'s
`move_group` step, `live.move_live_sends` against a stand-in elkpy
controller, the agent's live switch carrying the step out on its fake
Sushi (`test_agent.RigLive`), and refusing it while a take records.

What a real Sushi 1.3.0 does with it, and what the master and the groups
hear while a channel moves, is test_live_group_move_sushi.py's (slow)."""

from __future__ import annotations

import copy
from types import SimpleNamespace

import pytest

from sushi_rig import live, ramp, rigfile
from sushi_rig.verify import diff_state

from test_recording_groups import RIG, compiled, destinations, with_group


def plan(before: dict, after: dict, **kwargs) -> rigfile.SwitchPlan:
    decided = rigfile.diff(compiled(before), compiled(after), **kwargs)
    assert isinstance(decided, rigfile.SwitchPlan), decided
    return decided


def steps(decided: rigfile.SwitchPlan) -> list[dict]:
    return [step.as_dict() for step in decided.steps]


def codes(before: dict, after: dict) -> list[str]:
    decided = rigfile.diff(compiled(before), compiled(after))
    assert isinstance(decided, rigfile.NeedsRestart), decided
    return decided.codes


# --------------------------------------------------------------------------- #
# The plan (pure)
# --------------------------------------------------------------------------- #

def test_a_channel_moved_to_another_group_is_one_live_step_and_nothing_else():
    assert steps(plan(RIG, with_group(RIG, "in1_nam", "b"))) == [
        {"op": "move_group", "track": "in1_nam", "sends": ["in1_nam_send"], "destination": "group_b_return"}]


def test_a_panned_channel_moves_both_its_sends_in_one_step_left_first():
    assert steps(plan(RIG, with_group(RIG, "in1_dry", "c"))) == [
        {"op": "move_group", "track": "in1_dry", "sends": ["in1_dry_send", "in1_dry_send_r"],
         "destination": "group_c_return"}]


def test_a_channel_moves_out_of_its_group_to_the_master_and_back_into_one():
    assert steps(plan(RIG, with_group(RIG, "in1_nam", None))) == [
        {"op": "move_group", "track": "in1_nam", "sends": ["in1_nam_send"], "destination": rigfile.RETURN}]
    assert steps(plan(RIG, with_group(RIG, "in2_dry", "c"))) == [
        {"op": "move_group", "track": "in2_dry", "sends": ["in2_dry_send"], "destination": "group_c_return"}]


def test_two_channels_moved_are_a_step_each_in_the_rigs_order():
    after = with_group(with_group(RIG, "mic", "a"), "in1_nam", "c")
    assert [(s["track"], s["destination"]) for s in steps(plan(RIG, after))] == [
        ("in1_nam", "group_c_return"), ("mic", "group_a_return")]


def test_the_plan_reaches_the_next_rigs_destinations():
    after = with_group(with_group(RIG, "in1_dry", "b"), "in2_dry", "a")
    reached = destinations(compiled(RIG))
    for step in plan(RIG, after).steps:
        reached.update({send: step.args["destination"] for send in step.args["sends"]})
    assert reached == destinations(compiled(after))


def test_a_move_comes_after_the_bypasses_that_go_on_and_before_the_rest():
    """A channel the next rig mutes and moves goes silent first, so it moves
    silent; its level, and a plugin's change, come after."""
    after = with_group(RIG, "in1_nam", "b")
    for entry in after["channels"]:
        if entry["name"] == "in1_nam":
            entry["mute"] = True
        if entry["name"] == "in2_dry":
            entry["level"] = -3.0
    ops = [(s["op"], s.get("processor") or s.get("track")) for s in steps(plan(RIG, after))]
    assert ops[:2] == [("bypass", "in1_nam_send"), ("move_group", "in1_nam")], ops
    assert ("parameter", "in2_dry_send") in ops[2:], ops


def test_a_muted_channel_brought_in_moves_first_and_comes_in_last():
    before = copy.deepcopy(RIG)
    for entry in before["channels"]:
        if entry["name"] == "mic":
            entry["mute"] = True
    after = with_group(RIG, "mic", "b")
    assert [(s["op"], s.get("processor") or s.get("track")) for s in steps(plan(before, after))] == [
        ("move_group", "mic"), ("bypass", "mic_send")]


def test_a_move_is_not_structural_so_the_master_is_not_dipped_for_it():
    decided = plan(RIG, with_group(RIG, "in1_nam", "b"))
    assert "move_group" not in ramp.STRUCTURAL
    assert ramp.switch_span([s.op for s in decided.steps]) is None


def test_adding_removing_or_renaming_a_group_is_still_a_restart():
    added = with_group({**RIG, "recording": {"groups": ["a", "b"]}}, "mic", None)
    assert "track_added" in codes(added, RIG)
    assert "track_removed" in codes(RIG, added)
    renamed = copy.deepcopy(RIG)
    renamed["recording"] = {"groups": ["a", "b", "d"]}
    renamed = with_group(renamed, "mic", "d")
    assert {"track_added", "track_removed"} <= set(codes(RIG, renamed))


def _with_destination(config: dict, processor: str, destination: str) -> dict:
    config = copy.deepcopy(config)
    for entry in config["initial_state"]:
        if entry["processor"] == processor:
            entry["properties"] = {"destination_name": destination}
    return config


def test_only_a_channels_send_moves_and_only_to_a_return():
    running = compiled(RIG)
    for processor, destination in (
            ("in1_nam_send", "in2_nam"),                 # not a return
            ("in1_nam_send", "group_d_return"),          # a return neither rig has
            ("group_a_send", "group_b_return"),          # a group's own send
            ("group_a_send", rigfile.RETURN + "_x")):
        decided = rigfile.diff(running, _with_destination(running, processor, destination))
        assert isinstance(decided, rigfile.NeedsRestart) and decided.codes == ["properties"], (processor, decided)


def test_a_send_with_another_property_changed_too_is_a_restart():
    running = compiled(RIG)
    upcoming = copy.deepcopy(compiled(with_group(RIG, "in1_nam", "b")))
    for entry in upcoming["initial_state"]:
        if entry["processor"] == "in1_nam_send":
            entry["properties"]["other"] = "x"
    decided = rigfile.diff(running, upcoming)
    assert isinstance(decided, rigfile.NeedsRestart) and decided.codes == ["properties"]


def test_a_move_the_rig_did_not_take_is_unapplied():
    decided = plan(RIG, with_group(RIG, "in1_dry", "b"))
    reading = {"processors": {"in1_dry_send": {"properties": {"destination_name": "group_b_return"}},
                              "in1_dry_send_r": {"properties": {"destination_name": "group_a_return"}}}}
    assert rigfile.unapplied(decided, reading) == [
        "in1_dry_send_r: was pointed at group_b_return and reads back 'group_a_return'"]
    reading["processors"]["in1_dry_send_r"]["properties"]["destination_name"] = "group_b_return"
    assert rigfile.unapplied(decided, reading) == []


# --------------------------------------------------------------------------- #
# The step on Sushi: `live.move_live_sends` against a stand-in controller
# --------------------------------------------------------------------------- #

class _Done:
    error = False

    def is_set(self):
        return True


class _Sushi:
    """A channel's sends, each pointed at a return, each bypassed or not;
    every command recorded, in order. `fail`
    lists (command, send) pairs that raise, each once for each time it is
    listed."""

    def __init__(self, sends=("ch_send",), destination="group_a_return", muted=(), fail=()):
        self.audio_graph = self.parameters = self
        self.names = dict(enumerate(sends, start=10))
        self.props = {pid: destination for pid in self.names}
        self.bypassed = {pid: self.names[pid] in muted for pid in self.names}
        self.fail = list(fail)
        self.done: list[tuple[str, str, object]] = []

    def get_processor_id(self, name):
        return {v: k for k, v in self.names.items()}[name]

    def get_processor_properties(self, pid):
        return [SimpleNamespace(id=4, name="destination_name")]

    def get_property_value(self, pid, prop):
        return self.props[pid]

    def get_processor_bypass_state(self, pid):
        return self.bypassed[pid]

    def _command(self, what, pid, value, change):
        self.done.append((what, self.names[pid], value))
        if (what, self.names[pid]) in self.fail:
            self.fail.remove((what, self.names[pid]))
            raise RuntimeError(f"Sushi refused {what} on {self.names[pid]}")
        change()
        return _Done()

    def set_processor_bypass_state(self, pid, state):
        return self._command("bypass", pid, state, lambda: self.bypassed.__setitem__(pid, state))

    def set_property_value(self, pid, prop, value):
        assert prop == 4
        return self._command("point", pid, value, lambda: self.props.__setitem__(pid, value))


def test_a_playing_send_is_pointed_as_it_plays_and_nothing_else():
    sushi = _Sushi()
    live.move_live_sends(["ch_send"], "group_b_return", controller=sushi)
    assert sushi.done == [("point", "ch_send", "group_b_return")]
    assert sushi.props == {10: "group_b_return"} and sushi.bypassed == {10: False}


def test_a_panned_channels_sides_are_pointed_left_first():
    sushi = _Sushi(sends=("ch_send", "ch_send_r"))
    live.move_live_sends(["ch_send", "ch_send_r"], rigfile.RETURN, controller=sushi)
    assert sushi.done == [("point", "ch_send", rigfile.RETURN), ("point", "ch_send_r", rigfile.RETURN)]


def test_a_muted_send_is_pointed_and_left_muted():
    sushi = _Sushi(sends=("ch_send", "ch_send_r"), muted=("ch_send", "ch_send_r"))
    live.move_live_sends(["ch_send", "ch_send_r"], "group_c_return", controller=sushi)
    assert sushi.done == [("point", "ch_send", "group_c_return"), ("point", "ch_send_r", "group_c_return")]
    assert all(sushi.bypassed.values())


def test_a_send_already_there_is_not_touched():
    sushi = _Sushi(destination="group_b_return")
    live.move_live_sends(["ch_send"], "group_b_return", controller=sushi)
    assert sushi.done == []


def test_a_side_that_fails_puts_the_other_back_in_its_group_and_says_why(monkeypatch):
    monkeypatch.setattr(live, "CONFIRM_TIMEOUT", 0.5)
    sushi = _Sushi(sends=("ch_send", "ch_send_r"), fail=[("point", "ch_send_r")])
    with pytest.raises(RuntimeError, match="Sushi refused point on ch_send_r"):
        live.move_live_sends(["ch_send", "ch_send_r"], "group_b_return", controller=sushi)
    assert sushi.props == {10: "group_a_return", 11: "group_a_return"}
    # Both put back: the one that failed may have landed (`live.may_have_landed`).
    assert sushi.done[-2:] == [("point", "ch_send", "group_a_return"), ("point", "ch_send_r", "group_a_return")]
    assert sushi.bypassed == {10: False, 11: False}, "nothing is bypassed"


def test_a_failure_whose_putting_back_fails_too_says_both():
    sushi = _Sushi(fail=[("point", "ch_send"), ("point", "ch_send")])
    with pytest.raises(live.LiveError, match="Sushi refused point on ch_send; and putting them back failed too "
                                             r"\(RuntimeError: Sushi refused point on ch_send\).*until the rig "
                                             "is restarted"):
        live.move_live_sends(["ch_send"], "group_b_return", controller=sushi)


def test_sends_are_a_list_of_names_never_one_name():
    with pytest.raises(TypeError):
        live.move_live_sends("ch_send", "group_b_return", controller=_Sushi())
    with pytest.raises(TypeError):
        live.move_live_sends([], "group_b_return", controller=_Sushi())


# --------------------------------------------------------------------------- #
# The agent's live switch, on its fake Sushi
# --------------------------------------------------------------------------- #

@pytest.fixture
def grouped_rigs(monkeypatch):
    pytest.importorskip("aiohttp")
    import test_agent

    moved = with_group(with_group(RIG, "in1_dry", "b"), "mic", None)
    monkeypatch.setitem(test_agent._COMPILED, "grouped", compiled(RIG))
    monkeypatch.setitem(test_agent._COMPILED, "grouped-moved", compiled(moved))
    return test_agent


def test_a_switch_that_moves_channels_between_groups_is_made_live_and_verified(grouped_rigs):
    t = grouped_rigs
    agent, fake, world, runner = t.switch_agent("grouped", state=t.NO_AMP)
    status, body = t.call(agent, "POST", "/rig/switch", json={"config_name": "grouped-moved"})
    assert status == 200, body
    assert body["ok"] and body["how"] == "live" and runner.calls == []
    assert [c for c in fake.writes() if c[0] == "move_group"] == [
        ("move_group", ["in1_dry_send", "in1_dry_send_r"], "group_b_return"),
        ("move_group", ["mic_send"], rigfile.RETURN)]
    assert diff_state(t.switch_config("grouped-moved"), fake.reading()) == []
    assert fake.properties["in1_dry_send_r"] == {"destination_name": "group_b_return"}


def test_a_link_that_cannot_point_a_send_restarts_rather_than_move(grouped_rigs):
    t = grouped_rigs
    agent, fake, world, runner = t.switch_agent("grouped", state=t.NO_AMP)
    fake.move_group = None
    status, body = t.call(agent, "POST", "/rig/switch", json={"config_name": "grouped-moved"})
    assert status == 200, body
    assert body["how"] == "restart" and runner.calls, body
    assert "cannot point a send at another return" in str(body)


def test_a_switch_that_would_move_a_channel_while_a_take_records_is_refused_and_changes_nothing(
        grouped_rigs, monkeypatch):
    t = grouped_rigs
    agent, fake, world, runner = t.switch_agent("grouped", state=t.NO_AMP)
    finished = []

    async def recording():
        return "take 'riff' is recording"

    async def finish(origin, why):
        finished.append(why)

    monkeypatch.setattr(agent, "_take_recording", recording)
    monkeypatch.setattr(agent, "_finish_take", finish)
    status, body = t.call(agent, "POST", "/rig/switch", json={"config_name": "grouped-moved"})
    assert (status, body["code"]) == (409, "take_running"), body
    assert body["reason"] == ("a take is recording; move the channel after it stops, or stop the take "
                              "(take 'riff' is recording)")
    assert fake.writes() == [] and runner.calls == [] and finished == []
    assert world.written_states == [] and world.written_configs == []


def test_a_switch_with_no_group_move_does_not_ask_about_a_take(grouped_rigs, monkeypatch):
    t = grouped_rigs
    monkeypatch.setitem(t._COMPILED, "grouped-louder", compiled({**RIG, "master": {**RIG["master"], "level": -3.0}}))
    agent, fake, world, runner = t.switch_agent("grouped", state=t.NO_AMP)
    asked = []

    async def recording():
        asked.append(1)
        return "take 'riff' is recording"

    monkeypatch.setattr(agent, "_take_recording", recording)
    status, body = t.call(agent, "POST", "/rig/switch", json={"config_name": "grouped-louder"})
    assert status == 200 and body["how"] == "live", body
    assert asked == []

