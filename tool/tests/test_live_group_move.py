"""A channel moved between recording groups live (#400): `rigfile.diff`'s
`move_group` step, `live.move_live_sends` against a stand-in elkpy
controller, the agent's live switch carrying the step out on its fake
Sushi (`test_agent.RigLive`), and refusing it while a take records.

What a real Sushi 1.3.0 does with it, and what the master and the groups
hear while a channel moves, is test_live_group_move_sushi.py's (slow)."""

from __future__ import annotations

import asyncio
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


def test_a_send_by_uid_that_is_not_the_channels_own_is_not_moved():
    """A send of Sushi's uid on a channel's track under another name: not one
    of the channel's sends (`channel_sends`), so not a move."""
    def extra(config: dict, destination: str) -> dict:
        config = copy.deepcopy(config)
        track = next(t for t in config["tracks"] if t["name"] == "in1_nam")
        track["plugins"].insert(0, {"name": "in1_nam_extra", "uid": rigfile.SEND_UID, "type": "internal"})
        config["initial_state"].append({"processor": "in1_nam_extra",
                                        "properties": {"destination_name": destination}})
        return config

    running = extra(compiled(RIG), "group_a_return")
    decided = rigfile.diff(running, extra(compiled(RIG), "group_b_return"))
    assert isinstance(decided, rigfile.NeedsRestart) and "properties" in decided.codes, decided


def test_a_send_that_left_from_no_return_is_not_moved():
    running = _with_destination(compiled(RIG), "in1_nam_send", "in2_nam")
    decided = rigfile.diff(running, compiled(with_group(RIG, "in1_nam", "b")))
    assert isinstance(decided, rigfile.NeedsRestart) and decided.codes == ["properties"], decided


def test_a_return_in_the_next_rig_alone_is_not_moved_to():
    """`group_c`'s return renamed in the next rig, its track the same: the
    rename is a restart of its own (`protected`), and the send pointed at
    the new name is no move either (`properties`)."""
    upcoming = copy.deepcopy(compiled(with_group(RIG, "in1_nam", "c")))
    track = next(t for t in upcoming["tracks"] if t["name"] == "group_c")
    track["plugins"][0]["name"] = "group_c_return2"
    upcoming = _with_destination(upcoming, "in1_nam_send", "group_c_return2")
    upcoming = _with_destination(upcoming, "mic_send", "group_c_return2")
    decided = rigfile.diff(compiled(RIG), upcoming)
    assert isinstance(decided, rigfile.NeedsRestart), decided
    assert "track_added" not in decided.codes and "track_removed" not in decided.codes
    said = [r.detail for r in decided.reasons if r.code == "properties"]
    assert any("'in1_nam_send'" in d for d in said) and any("'mic_send'" in d for d in said), decided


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

    def __init__(self, sends=("ch_send",), destination="group_a_return", muted=(), fail=(), silent=()):
        self.audio_graph = self.parameters = self
        self.names = dict(enumerate(sends, start=10))
        self.props = {pid: destination for pid in self.names}
        self.bypassed = {pid: self.names[pid] in muted for pid in self.names}
        self.fail = list(fail)
        # (command, send, held): answered with no notice, ever, each once;
        # the change made only where `held`.
        self.silent = list(silent)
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
        for quiet in self.silent:
            if quiet[:2] == (what, self.names[pid]):
                self.silent.remove(quiet)
                if quiet[2]:
                    change()
                return _Unanswered()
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
        return "take 'riff' is recording", False

    async def finish(origin, why):
        finished.append(why)

    monkeypatch.setattr(agent, "_take_now", recording)
    monkeypatch.setattr(agent, "_finish_take", finish)
    status, body = t.call(agent, "POST", "/rig/switch", json={"config_name": "grouped-moved"})
    assert (status, body["code"]) == (409, "take_running"), body
    assert body["reason"] == ("a take is recording; move the channel after it stops, or stop the take "
                              "(take 'riff' is recording)")
    assert fake.writes() == [] and runner.calls == [] and finished == []
    assert world.written_states == [] and world.written_configs == []


def moved_plus(t, monkeypatch):
    """The grouped rig with in1_dry moved to group b, mic out of its group,
    and a channel `extra` added in b on an input no other channel plays
    from, so the add is live (`rigfile.diff`: two `move_group`s, then one
    `add_track`); and an agent on the grouped rig that can link the graph."""
    raw = with_group(with_group(RIG, "in1_dry", "b"), "mic", None)
    raw["channels"].append({"name": "extra", "input": "in-3", "width": "mono", "level": -9.0, "group": "b",
                            "chain": []})
    monkeypatch.setitem(t._COMPILED, "grouped-moved-plus", compiled(raw))
    agent, fake, world, runner = t.switch_agent("grouped", state=t.NO_AMP)
    agent.linked = []
    agent.channel_input_links = live_links(agent.linked)
    return agent, fake, world, runner


def test_a_switch_that_moves_two_channels_and_adds_one_reads_the_session_once_for_both_moves(
        grouped_rigs, monkeypatch):
    """The whole switch (#428 with #462), not steps by hand: the plan's two
    moves and its add go through `_switch_live`'s one `context`. The first
    move reads the session and the second uses it; the add reads its own
    chains, not the session, and its input is wired from the next rig the
    context holds; and the rig read back is the next rig's. Through
    `_switch_held`, as the add's route and Undo reach it."""
    t = grouped_rigs
    agent, fake, world, runner = moved_plus(t, monkeypatch)

    async def idle():
        return None, False

    monkeypatch.setattr(agent, "_take_now", idle)
    origin = SimpleNamespace(method="POST", path="/rig/channels/add")

    async def go():
        return await agent._switch_held(origin, "grouped-moved-plus", None, lambda entry: None,
                                        add_tracks=("extra",))

    try:
        answer = asyncio.run(go())
    finally:
        agent._executor.shutdown(wait=True, cancel_futures=True)
    assert answer.get("how") == "live" and runner.calls == [], answer
    assert [c[0] for c in fake.writes() if c[0] in ("move_group", "add_track")] == [
        "move_group", "move_group", "add_track"]
    assert len([c for c in fake.calls if c[0] == "walk" and c[1] is True]) == 1, fake.calls
    assert [c[0] for c in fake.calls if c[0] in ("walk", "add_track")][-3:] == ["walk", "add_track", "walk"], \
        "the add's own walks, before and after it"
    assert agent.linked == [("extra", "in-3")], "the add's input wired from the next rig the context holds"
    assert diff_state(t.switch_config("grouped-moved-plus"), fake.reading()) == []


def test_a_switch_that_would_move_a_channel_and_add_one_while_a_take_records_names_the_add(
        grouped_rigs, monkeypatch):
    """A switch that moves a channel between groups and adds one live
    (#428) is refused while a take records, as the move alone is, and the
    refusal names the add too: it waits with the move, and nothing was
    added. Through `_switch_held`, as the add's route and Undo reach it."""
    t = grouped_rigs
    agent, fake, world, runner = moved_plus(t, monkeypatch)
    finished = []

    async def recording():
        return "take 'riff' is recording", False

    async def finish(origin, why):
        finished.append(why)

    monkeypatch.setattr(agent, "_take_now", recording)
    monkeypatch.setattr(agent, "_finish_take", finish)
    origin = SimpleNamespace(method="POST", path="/rig/channels/add")

    async def go():
        await agent._switch_held(origin, "grouped-moved-plus", None, lambda entry: None, add_tracks=("extra",))

    from sushi_rig.agent import SwitchRefused
    try:
        with pytest.raises(SwitchRefused) as refused:
            asyncio.run(go())
    finally:
        agent._executor.shutdown(wait=True, cancel_futures=True)
    assert refused.value.code == "take_running"
    assert str(refused.value) == ("a take is recording; move the channel and add extra after it stops, or stop "
                                  "the take (take 'riff' is recording)")
    assert fake.writes() == [] and runner.calls == [] and finished == []
    assert world.written_states == [] and world.written_configs == []


def live_links(linked=None):
    """A `livechannel.Links` that links nothing and has no graph to check:
    enough for `_addable` to plan an add live. Each track it is asked to
    link, with its source, goes on `linked`."""
    from sushi_rig import livechannel

    def link(track, source, machine):
        if linked is not None:
            linked.append((track["name"], source))
        return {"links": [], "problems": []}

    return livechannel.Links(link=link, unlink=lambda *a: [], check=None)


def test_a_switch_with_no_group_move_does_not_ask_about_a_take(grouped_rigs, monkeypatch):
    t = grouped_rigs
    monkeypatch.setitem(t._COMPILED, "grouped-louder", compiled({**RIG, "master": {**RIG["master"], "level": -3.0}}))
    agent, fake, world, runner = t.switch_agent("grouped", state=t.NO_AMP)
    asked = []

    async def recording():
        asked.append(1)
        return "take 'riff' is recording", True

    monkeypatch.setattr(agent, "_take_now", recording)
    status, body = t.call(agent, "POST", "/rig/switch", json={"config_name": "grouped-louder"})
    assert status == 200 and body["how"] == "live", body
    assert asked == [] and "notes" not in body



@pytest.mark.parametrize("keep_stems", [True, False])
def test_a_move_with_a_keep_buffer_of_every_stem_goes_ahead_and_says_the_cut(grouped_rigs, monkeypatch, keep_stems):
    t = grouped_rigs
    agent, fake, world, runner = t.switch_agent("grouped", state=t.NO_AMP)

    async def idle():
        return None, keep_stems

    monkeypatch.setattr(agent, "_take_now", idle)
    status, body = t.call(agent, "POST", "/rig/switch", json={"config_name": "grouped-moved"})
    assert status == 200 and body["how"] == "live", body
    assert body.get("notes") == (["the keep buffer's group stems have a cut at the move"] if keep_stems else None)


def test_a_move_by_restart_says_no_cut(grouped_rigs, monkeypatch):
    t = grouped_rigs
    agent, fake, world, runner = t.switch_agent("grouped", state=t.NO_AMP)
    fake.move_group = None  # the step fails, and the switch restarts

    async def idle():
        return None, True

    monkeypatch.setattr(agent, "_take_now", idle)
    status, body = t.call(agent, "POST", "/rig/switch", json={"config_name": "grouped-moved"})
    assert body["how"] == "restart" and "notes" not in body, body


def test_a_send_that_is_not_on_its_track_when_the_step_comes_fails_it(grouped_rigs):
    t = grouped_rigs
    agent, fake, world, runner = t.switch_agent("grouped", state=t.NO_AMP)
    walk = fake.walk

    def walk_without(connection, uids=False):
        reading = walk(connection, uids)
        reading["chains"]["in1_dry"] = [p for p in reading["chains"]["in1_dry"] if p != "in1_dry_send_r"]
        return reading

    fake.walk = walk_without
    status, body = t.call(agent, "POST", "/rig/switch", json={"config_name": "grouped-moved"})
    assert body["how"] == "restart", body
    assert "in1_dry_send_r is not on 'in1_dry'" in str(body), body
    assert not [c for c in fake.calls if c[0] == "move_group"]


def test_a_destination_sushi_holds_no_return_of_is_not_pointed_at(grouped_rigs):
    """Sushi stores a destination's name whether or not a return of that name
    exists, so the agent asks its session first (#400's review, L1)."""
    t = grouped_rigs
    agent, fake, world, runner = t.switch_agent("grouped", state=t.NO_AMP)
    fake.plugins["group_b_return"]["uid"] = "sushi.testing.other"
    status, body = t.call(agent, "POST", "/rig/switch", json={"config_name": "grouped-moved"})
    assert body["how"] == "restart", body
    assert "'group_b_return' is not a return on the rig (Sushi's session gives it uid 'sushi.testing.other')" \
        in str(body), body
    assert not [c for c in fake.calls if c[0] == "move_group"]


class _Unanswered:
    """A command Sushi took, whose notice never comes."""

    error = False

    def is_set(self):
        return False


@pytest.fixture
def quick_confirm(monkeypatch):
    monkeypatch.setattr(live, "CONFIRM_TIMEOUT", 0.3)
    monkeypatch.setattr(live, "READBACK_AFTER", 0.02)
    monkeypatch.setattr(live, "READBACK_EVERY", 0.02)


def test_a_point_sushi_took_and_did_not_hold_is_refused_and_put_back(quick_confirm):
    """No notice, and the property reads back as before: not applied, which
    only the read-back can tell (#448's review)."""
    sushi = _Sushi(silent=[("point", "ch_send", False)])
    with pytest.raises(live.LiveError, match="not applied"):
        live.move_live_sends(["ch_send"], "group_b_return", controller=sushi)
    assert sushi.done == [("point", "ch_send", "group_b_return"), ("point", "ch_send", "group_a_return")]
    assert sushi.props[10] == "group_a_return"


def test_a_point_sushi_holds_with_its_notice_lost_is_made(quick_confirm):
    sushi = _Sushi(silent=[("point", "ch_send", True)])
    live.move_live_sends(["ch_send"], "group_b_return", controller=sushi)
    assert sushi.done == [("point", "ch_send", "group_b_return")]
    assert sushi.props[10] == "group_b_return"


def test_a_destination_sushi_does_not_list_at_all_is_not_pointed_at(grouped_rigs):
    t = grouped_rigs
    agent, fake, world, runner = t.switch_agent("grouped", state=t.NO_AMP)
    del fake.plugins["group_b_return"]
    status, body = t.call(agent, "POST", "/rig/switch", json={"config_name": "grouped-moved"})
    assert body["how"] == "restart", body
    assert "'group_b_return' is not a return on the rig (Sushi's session gives it no processor)" in str(body), body
    assert not [c for c in fake.calls if c[0] == "move_group"]


def test_a_switch_reads_the_session_once_for_all_its_moves(grouped_rigs):
    t = grouped_rigs
    agent, fake, world, runner = t.switch_agent("grouped", state=t.NO_AMP)
    status, body = t.call(agent, "POST", "/rig/switch", json={"config_name": "grouped-moved"})
    assert body["how"] == "live", body
    assert len([c for c in fake.writes() if c[0] == "move_group"]) == 2
    assert len([c for c in fake.calls if c[0] == "walk" and c[1] is True]) == 1, fake.calls


def test_a_track_added_in_the_switch_lets_the_session_it_read_go(grouped_rigs):
    """#462's one reading with #428's add in the same switch (`context`):
    the add does its own walks, not the moves' session, and a move after it
    reads the session again, so it finds the send the add put in. Against
    the session from before the add, that send is not on its track."""
    t = grouped_rigs
    agent, fake, world, runner = t.switch_agent("grouped", state=t.NO_AMP)
    origin = SimpleNamespace(method="POST", path="/rig/switch")
    context = {"running": None, "upcoming": None, "state": None, "seen": {}}
    steps = [
        rigfile.SwitchStep("move_group", {"track": "in1_dry", "sends": ["in1_dry_send", "in1_dry_send_r"],
                                          "destination": "group_b_return"}),
        rigfile.SwitchStep("add_track", {"track": "extra", "plugins": [
            {"name": "extra_send", "uri": None, "uid": rigfile.SEND_UID, "type": "internal"}],
            "state": {"extra_send": {"properties": {"destination_name": rigfile.RETURN}}}, "keyboard": []}),
        rigfile.SwitchStep("move_group", {"track": "extra", "sends": ["extra_send"],
                                          "destination": "group_b_return"}),
    ]

    async def go():
        connection = fake.connect()
        for step in steps:
            await agent._switch_step(origin, connection, step, context)

    try:
        asyncio.run(go())
    finally:
        agent._executor.shutdown(wait=True, cancel_futures=True)
    read = [c for c in fake.calls if c[0] in ("walk", "add_track", "move_group")]
    assert read == [("walk", True), ("move_group", ["in1_dry_send", "in1_dry_send_r"], "group_b_return"),
                    ("walk", False), ("add_track", "extra"), ("walk", False),
                    ("walk", True), ("move_group", ["extra_send"], "group_b_return")], fake.calls
    assert fake.properties["extra_send"] == {"destination_name": "group_b_return"}
    assert "extra_send" in context["seen"]["session"]["chains"]["extra"]


@pytest.mark.parametrize("between", [
    rigfile.SwitchStep("bypass", {"processor": "in2_delay", "bypassed": True}),
    rigfile.SwitchStep("parameter", {"processor": "in2_delay", "parameter": "FX Mix", "value": 0.3}),
], ids=["bypass", "parameter"])
def test_a_step_that_changes_no_chain_keeps_the_session_for_the_next_move(grouped_rigs, between):
    """`KEEPS_SEEN`'s own entries: a bypass or a parameter set between two
    moves changes no chain and no uid, so the second move uses the session
    the first read, and the switch reads it once. (Dropped for either, the
    second move would read it again.)"""
    t = grouped_rigs
    agent, fake, world, runner = t.switch_agent("grouped", state=t.NO_AMP)
    origin = SimpleNamespace(method="POST", path="/rig/switch")
    context = {"running": None, "upcoming": None, "state": None, "seen": {}}
    steps = [
        rigfile.SwitchStep("move_group", {"track": "in1_dry", "sends": ["in1_dry_send", "in1_dry_send_r"],
                                          "destination": "group_b_return"}),
        between,
        rigfile.SwitchStep("move_group", {"track": "mic", "sends": ["mic_send"], "destination": rigfile.RETURN}),
    ]

    async def go():
        connection = fake.connect()
        for step in steps:
            await agent._switch_step(origin, connection, step, context)

    try:
        asyncio.run(go())
    finally:
        agent._executor.shutdown(wait=True, cancel_futures=True)
    assert len([c for c in fake.calls if c[0] == "walk" and c[1] is True]) == 1, fake.calls
    assert [c[0] for c in fake.writes()] == ["move_group", {"bypass": "set_bypass",
                                                            "parameter": "set_parameter"}[between.op], "move_group"]
    assert fake.properties["mic_send"] == {"destination_name": rigfile.RETURN}


def _reloaded_with_a_move(tmp_path, monkeypatch):
    """A rig up with in1_dry in group a, its file edited to put it in b, and
    Reload pressed: against a real file and the real compiler, as
    test_agent_reload.py runs a reload. (agent, runner, call, the answer)."""
    pytest.importorskip("aiohttp")
    import yaml
    from test_agent_channel_load import MACHINE, World, call, frozen_checkout, make_agent  # noqa: F401
    from test_recording_groups import MACHINE as GROUPED_MACHINE

    root = frozen_checkout(tmp_path / "checkout")
    (root / MACHINE).write_text(GROUPED_MACHINE)
    path = root / "config" / "rigs" / "grouped.yaml"
    path.write_text(yaml.safe_dump(RIG, sort_keys=False))
    agent, world, fake, runner = make_agent(root, "grouped")

    async def idle():
        return None, True

    monkeypatch.setattr(agent, "_take_now", idle)
    path.write_text(yaml.safe_dump(with_group(RIG, "in1_dry", "b"), sort_keys=False))
    status, body = call(agent, "POST", "/rig/reload", json={"rig": "grouped", "restart": False})
    assert status == 200 and body["how"] == "live", body
    return agent, runner, call, body


def test_a_reload_that_moves_a_channel_says_the_cut_too(tmp_path, monkeypatch):
    """A channel moved by editing the running rig's file and pressing Reload
    says the keep buffer's cut, as a switch does: `_revert_switch`, which a
    reload, a revert, a load and Undo go through, passes the switch's notes
    on (#448's review)."""
    agent, runner, call, body = _reloaded_with_a_move(tmp_path, monkeypatch)
    assert [s["op"] for s in body["plan"]] == ["move_group"], body["plan"]
    assert body.get("notes") == ["the keep buffer's group stems have a cut at the move"], body
    assert runner.calls == []


def test_an_undo_that_moves_the_channel_back_says_the_cut_too(tmp_path, monkeypatch):
    """Undo of that reload puts the file back and switches live, moving the
    channel back to group a: a second cut, said in Undo's answer as the
    reload's was (#462's review). Its switched answer once copied only `why`
    and `seconds` of the switch."""
    agent, runner, call, _ = _reloaded_with_a_move(tmp_path, monkeypatch)
    status, body = call(agent, "POST", "/undo", json={})
    assert status == 200 and body["how"] == "switched", body
    assert body["logged"][0]["args"]["plan"] == {"move_group": 1}, body["logged"]
    assert body.get("notes") == ["the keep buffer's group stems have a cut at the move"], body
    assert runner.calls == []
