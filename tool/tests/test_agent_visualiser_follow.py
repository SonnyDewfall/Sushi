"""The visualiser following the rig (#229), on the agent's side.

The running rig's `visualiser:` on /health and /rig, read from its compiled
config (a `Switching` standing in for the read, a `describe` for the rig),
and the expression pedal's position pushed on /events as a `pedal` event,
throttled, moving no `seq` (`Feed.position`, `Hub.position`). The rig file's
`visualiser:` itself is test_rigfile_visualiser.py's; what the page draws is
the UI's. Nothing here is Sushi, a phone or a pedal.
"""

from __future__ import annotations

import asyncio
import json
import os

import pytest

aiohttp = pytest.importorskip("aiohttp")

from test_agent import UP, FakeRunner, call  # noqa: E402
from test_agent_events import next_event, opened, served  # noqa: E402
from test_midi_listener import FBV_MACHINE, OLD_FBV_MACHINE, UNMAPPED_RIG, rig_files  # noqa: E402
from ui_fake import FBV_HEEL  # noqa: E402

from sushi_rig import events as events_module  # noqa: E402
from sushi_rig import midi_listener, rigfile  # noqa: E402
from sushi_rig.agent import Agent, Switching  # noqa: E402
from sushi_rig.midi_listener import Feed, Message, Plan, plan_for  # noqa: E402

LOOK = {"palette": ["deep red", "violet"], "looks": ["Tide", "Aurora"]}


@pytest.fixture(autouse=True)
def _agents_release_their_pools(monkeypatch):
    """As test_agent.py's: each Agent's pool of Sushi-call threads is shut."""
    made = []
    original = Agent.__init__

    def recording(self, *args, **kwargs):
        original(self, *args, **kwargs)
        made.append(self)

    monkeypatch.setattr(Agent, "__init__", recording)
    yield
    for agent in made:
        agent._executor.shutdown(wait=True, cancel_futures=True)


class Configs:
    """`Switching.read_config` standing in: the configs by path, and each read."""

    def __init__(self, configs):
        self.configs = configs
        self.reads = []

    def __call__(self, path):
        self.reads.append(str(path))
        answer = self.configs[str(path)]
        if isinstance(answer, Exception):
            raise answer
        return json.loads(json.dumps(answer))


def written(tmp_path, name, config):
    path = tmp_path / name
    path.write_text(json.dumps(config))
    return str(path)


def agent_on(described, configs):
    return Agent(describe=lambda: dict(described), run=FakeRunner(), switching=Switching(read_config=configs))


# --------------------------------------------------------------------------- #
# /health and /rig
# --------------------------------------------------------------------------- #

def test_health_and_rig_say_the_running_rigs_visualiser_from_its_compiled_config(tmp_path):
    path = written(tmp_path, "lead.json", {})
    configs = Configs({path: {"tracks": [], rigfile.VISUALISER: LOOK}})
    agent = agent_on({**UP, "config": path}, configs)
    status, health = call(agent, "GET", "/health")
    assert status == 200 and health["rig"]["visualiser"] == LOOK
    status, rig = call(agent, "GET", "/rig")
    assert status == 200 and rig["visualiser"] == LOOK


def test_a_rig_with_no_visualiser_has_no_key(tmp_path):
    """As `setlist`: there only when there is one, so /health answers for a
    rig without one as before."""
    path = written(tmp_path, "clean.json", {})
    configs = Configs({path: {"tracks": []}})
    agent = agent_on({**UP, "config": path}, configs)
    assert "visualiser" not in call(agent, "GET", "/health")[1]["rig"]
    assert "visualiser" not in call(agent, "GET", "/rig")[1]
    assert configs.reads == [path], "read once, and the none kept"


def test_a_rig_that_is_down_has_no_visualiser_key_and_nothing_is_read(tmp_path):
    path = written(tmp_path, "lead.json", {})
    configs = Configs({path: {rigfile.VISUALISER: LOOK}})
    down = {"verdict": "absent", "running": False, "message": "No rig is running.", "config": path}
    agent = agent_on(down, configs)
    assert "visualiser" not in call(agent, "GET", "/health")[1]["rig"]
    assert "visualiser" not in call(agent, "GET", "/rig")[1]
    assert configs.reads == []


def test_a_config_that_cannot_be_read_is_none_and_is_read_again_next_time(tmp_path):
    """/health answers the rest; nothing is kept, so a config readable later
    is read then."""
    path = written(tmp_path, "lead.json", {})
    configs = Configs({path: OSError("gone")})
    agent = agent_on({**UP, "config": path}, configs)
    status, health = call(agent, "GET", "/health")
    assert status == 200 and health["rig"]["running"] and "visualiser" not in health["rig"]
    configs.configs[path] = {rigfile.VISUALISER: LOOK}
    assert call(agent, "GET", "/health")[1]["rig"]["visualiser"] == LOOK
    assert len(configs.reads) == 2


@pytest.mark.parametrize("said", [["Tide"], "Tide", 3, None])
def test_anything_but_a_mapping_under_the_key_is_none(tmp_path, said):
    path = written(tmp_path, "lead.json", {})
    agent = agent_on({**UP, "config": path}, Configs({path: {rigfile.VISUALISER: said}}))
    assert "visualiser" not in call(agent, "GET", "/health")[1]["rig"]


def test_the_config_is_read_once_per_file_as_written_not_per_poll(tmp_path):
    """The desk polls /health every second: the config is read again only
    when it is another file (a switch) or the same one written again."""
    first = written(tmp_path, "lead.json", {})
    second = written(tmp_path, "clean.json", {})
    configs = Configs({first: {rigfile.VISUALISER: LOOK}, second: {rigfile.VISUALISER: {"looks": ["Bars"]}}})
    described = {**UP, "config": first}
    agent = Agent(describe=lambda: dict(described), run=FakeRunner(), switching=Switching(read_config=configs))
    for _ in range(3):
        assert call(agent, "GET", "/health")[1]["rig"]["visualiser"] == LOOK
    assert call(agent, "GET", "/rig")[1]["visualiser"] == LOOK
    assert configs.reads == [first]
    described["config"] = second
    assert call(agent, "GET", "/health")[1]["rig"]["visualiser"] == {"looks": ["Bars"]}
    assert configs.reads == [first, second]
    # The first written again (a live switch back, a reload): read again.
    configs.configs[first] = {rigfile.VISUALISER: {"palette": ["green"]}}
    described["config"] = first
    stamp = os.stat(first).st_mtime_ns
    os.utime(first, ns=(stamp + 10**9, stamp + 10**9))
    assert call(agent, "GET", "/health")[1]["rig"]["visualiser"] == {"palette": ["green"]}
    assert configs.reads == [first, second, first]
    # And written again in place, with no switch between: read again.
    configs.configs[first] = {rigfile.VISUALISER: {"palette": ["cyan"]}}
    os.utime(first, ns=(stamp + 2 * 10**9, stamp + 2 * 10**9))
    assert call(agent, "GET", "/health")[1]["rig"]["visualiser"] == {"palette": ["cyan"]}
    assert configs.reads == [first, second, first, first]


@pytest.mark.parametrize("how", ["renamed into place", "rewritten in place"])
def test_a_config_rewritten_within_one_tick_is_read_again(tmp_path, how):
    """#375's review: a key of the path and modification time alone served
    the old look for a config rewritten within one tick of the clock. The
    agent writes a config whole and renames it into place (a new inode);
    one rewritten in place to another length is a new size."""
    path = written(tmp_path, "lead.json", {"a": 1})
    configs = Configs({path: {rigfile.VISUALISER: LOOK}})
    agent = agent_on({**UP, "config": path}, configs)
    stamp = os.stat(path).st_mtime_ns
    assert call(agent, "GET", "/health")[1]["rig"]["visualiser"] == LOOK
    configs.configs[path] = {rigfile.VISUALISER: {"looks": ["Storm"]}}
    if how == "renamed into place":
        fresh = tmp_path / "lead.json.tmp"
        fresh.write_text(json.dumps({"a": 2}))  # the same length
        os.replace(fresh, path)
    else:
        with open(path, "w") as rewritten:
            rewritten.write(json.dumps({"a": 22}))
    os.utime(path, ns=(stamp, stamp))  # the same tick
    assert call(agent, "GET", "/health")[1]["rig"]["visualiser"] == {"looks": ["Storm"]}
    assert configs.reads == [path, path]


def test_a_config_that_cannot_be_looked_at_is_read_each_time_and_nothing_kept(tmp_path):
    """No stat (a path the stand-in serves that is not on this disk): read
    at each poll, so a rewrite is never missed."""
    path = str(tmp_path / "not-here.json")
    configs = Configs({path: {rigfile.VISUALISER: LOOK}})
    agent = agent_on({**UP, "config": path}, configs)
    assert call(agent, "GET", "/health")[1]["rig"]["visualiser"] == LOOK
    configs.configs[path] = {rigfile.VISUALISER: {"looks": ["Storm"]}}
    assert call(agent, "GET", "/health")[1]["rig"]["visualiser"] == {"looks": ["Storm"]}
    assert configs.reads == [path, path] and agent._visualiser_seen is None


def test_the_config_is_looked_at_and_read_off_the_loop(tmp_path, monkeypatch):
    """The stat as well as the read: neither on the loop's thread."""
    import threading

    path = written(tmp_path, "lead.json", {})
    threads: list = []
    real_stat = os.stat

    def stat(*args, **kwargs):
        threads.append(threading.current_thread())
        return real_stat(*args, **kwargs)

    agent = agent_on({**UP, "config": path}, Configs({path: {rigfile.VISUALISER: LOOK}}))

    async def go():
        monkeypatch.setattr(os, "stat", stat)
        try:
            return await agent._visualiser_of({**UP, "config": path}), threading.current_thread()
        finally:
            monkeypatch.setattr(os, "stat", real_stat)

    look, loop_thread = asyncio.run(go())
    assert look == LOOK and threads and loop_thread not in threads


def test_what_one_answer_carries_cannot_change_the_next(tmp_path):
    path = written(tmp_path, "lead.json", {})
    agent = agent_on({**UP, "config": path}, Configs({path: {rigfile.VISUALISER: LOOK}}))

    async def go():
        first = await agent._visualiser_of({**UP, "config": path})
        first["looks"].append("Storm")
        return await agent._visualiser_of({**UP, "config": path})

    assert asyncio.run(go()) == LOOK


def test_a_compiled_rig_carries_it_to_the_agent_end_to_end(tmp_path):
    """The rig file's `visualiser:` through `emit_compiled` and the real
    `Switching.read_config` to /health."""
    rig = rigfile.parse_rig({
        "kind": "rig", "schema_version": 1, "name": "lead",
        "channels": [{"name": "lead", "input": "guitar-in", "width": "mono", "chain": []}],
        "master": {"output": "monitor-out", "chain": []},
        "visualiser": {"looks": ["Smoke"]},
    })
    path = written(tmp_path, "lead.json", rigfile.emit_rig(rig))
    agent = Agent(describe=lambda: {**UP, "config": path}, run=FakeRunner())
    assert call(agent, "GET", "/health")[1]["rig"]["visualiser"] == {"looks": ["Smoke"]}


# --------------------------------------------------------------------------- #
# Where the pedal is
# --------------------------------------------------------------------------- #

def board(sweeps=(("pedal", 0, 127),)):
    return Feed("fbv", "FBV", midi_listener.Bindings(), True,
                (("d", "cc", 23), ("pedal", "cc", 7)), 0, sweeps=sweeps)


@pytest.mark.parametrize("sweeps, message, expected", [
    ((("pedal", 0, 127),), Message("cc", 0, 7, 0), ("pedal", 0.0)),
    ((("pedal", 0, 127),), Message("cc", 0, 7, 127), ("pedal", 1.0)),
    ((("pedal", 0, 127),), Message("cc", 0, 7, 64), ("pedal", 64 / 127)),
    # A pedal set to a shorter travel: its own ends are 0 and 1, and past them clamped.
    ((("pedal", 10, 110),), Message("cc", 0, 7, 60), ("pedal", 0.5)),
    ((("pedal", 10, 110),), Message("cc", 0, 7, 5), ("pedal", 0.0)),
    ((("pedal", 10, 110),), Message("cc", 0, 7, 120), ("pedal", 1.0)),
    # Reversed: the heel sends the most. The machine file refuses this
    # (machine.py: a range is [heel, toe], heel below toe), so a feed planned
    # from one never has it: a guard of `position` alone.
    ((("pedal", 127, 0),), Message("cc", 0, 7, 127), ("pedal", 0.0)),
    ((("pedal", 127, 0),), Message("cc", 0, 7, 32), ("pedal", 95 / 127)),
])
def test_a_pedals_cc_is_where_it_is_between_heel_and_toe(sweeps, message, expected):
    control, where = board(sweeps).position(message)
    assert control == expected[0] and where == pytest.approx(expected[1])


@pytest.mark.parametrize("feed, message", [
    (board(), Message("cc", 0, 23, 127)),  # a footswitch
    (board(), Message("cc", 1, 7, 64)),  # another channel
    (board(), Message("program", 0, 7)),
    (board(), Message("note_on", 0, 7, 64)),
    (board(()), Message("cc", 0, 7, 64)),  # a controller with no typed pedal
    # No travel: nowhere to be. The machine file refuses heel == toe, so a
    # planned feed never has it: a guard of `position` alone, against dividing by 0.
    (board((("pedal", 64, 64),)), Message("cc", 0, 7, 64)),
])
def test_anything_else_is_no_position(feed, message):
    assert feed.position(message) is None


def test_the_plan_gives_a_typed_boards_pedal_its_range(tmp_path):
    """From the machine file: a pedal with no `range` sends the full 0 to
    127 (`MachineSpec.controller`); one with a range sweeps that. The
    board's own entry (#204) has a range on both its pedal and its wah.
    The no-range file is the one written before the board came, which
    gives its pedal none."""
    plan = plan_for(rig_files(tmp_path / "a", bindings_=False, machine=OLD_FBV_MACHINE, rig=UNMAPPED_RIG), tmp_path / "a")
    assert plan.feeds[0].sweeps == (("pedal", 0, 127),)
    ranged = OLD_FBV_MACHINE.replace("pedal: {cc: 7, kind: expression}", "pedal: {cc: 7, kind: expression, range: [5, 120]}")
    assert ranged != OLD_FBV_MACHINE
    plan = plan_for(rig_files(tmp_path / "b", bindings_=False, machine=ranged, rig=UNMAPPED_RIG), tmp_path / "b")
    assert plan.feeds[0].sweeps == (("pedal", 5, 120),)
    assert plan.feeds[0].position(Message("cc", 0, 7, 120)) == ("pedal", 1.0)
    plan = plan_for(rig_files(tmp_path / "c", bindings_=False, machine=FBV_MACHINE, rig=UNMAPPED_RIG), tmp_path / "c")
    assert plan.feeds[0].sweeps == (("pedal", 20, 127), ("wah", 20, 127))
    assert plan.feeds[0].position(Message("cc", 0, 11, 20)) == ("wah", 0.0)
    assert plan.feeds[0].position(Message("cc", 0, 7, FBV_HEEL)) == ("pedal", 0.0), "the heel at rest, below 20"


def test_an_untyped_controller_has_no_sweeps(tmp_path):
    plan = plan_for(rig_files(tmp_path), tmp_path)
    assert plan.feeds and all(feed.sweeps == () for feed in plan.feeds)


async def next_pedal(stream):
    """The next `pedal` event, past the `changed` ones: a pedal's CC is a
    named control's, so it is also "midi" (its count, on /health), as before."""
    while True:
        event = await next_event(stream)
        if event["event"] == "pedal":
            return event


def test_the_pedal_is_pushed_as_a_pedal_event_with_no_id():
    async def go():
        async with served() as server:
            agent = server.agent
            agent._midi_plan = Plan(None, feeds=(board(),))
            stream = await opened(server)
            agent._midi_heard(agent._midi_generation, Message("cc", 0, 7, 127))
            assert await next_pedal(stream) == {"event": "pedal", "data": {"pedals": [
                {"controller": "fbv", "control": "pedal", "position": 1.0}]}}
            # A footswitch is a change as before, and no position.
            agent._midi_heard(agent._midi_generation, Message("cc", 0, 23, 127))
            agent.events.publish("marker")
            said = []
            while not said or "marker" not in said[-1].get("data", {}).get("what", ()):
                said.append(await next_event(stream))
            assert all(event["event"] == "changed" for event in said)
            stream.close()

    asyncio.run(go())


def test_a_position_moves_no_seq_and_is_no_change():
    async def go():
        async with served() as server:
            hub = server.agent.events
            stream = await opened(server)
            seq = hub.seq
            hub.position("fbv", "pedal", 0.5)
            assert (await next_event(stream))["event"] == "pedal"
            assert hub.seq == seq
            (only,) = hub.streams
            assert not only.pending
            stream.close()

    asyncio.run(go())


def test_a_rocked_pedal_sends_its_newest_position_at_most_every_gap():
    """A hundred CCs in a burst go as the first and then the newest, the
    second no sooner than `POSITION_GAP` after the first.

    The gap is timed where the agent keeps it: on the loop's clock, from the
    first `pedal` write's end to the second's start. Timed from when this
    side has read the first, it came up short whenever anything held the
    process up between the two (85 ms in CI, 44 ms on a loaded machine),
    while the agent's own gap was never under 100 ms."""
    async def go():
        async with served() as server:
            agent = server.agent
            agent._midi_plan = Plan(None, feeds=(board(),))
            clock = asyncio.get_running_loop().time
            pedal_writes = []
            send = agent._events_send

            async def timed(response, data):
                pedal = data.startswith(b"event: pedal")
                began = clock()
                await send(response, data)
                if pedal:
                    pedal_writes.append((began, clock()))

            agent._events_send = timed
            stream = await opened(server)
            generation = agent._midi_generation
            agent._midi_heard(generation, Message("cc", 0, 7, 0))
            first = await next_pedal(stream)
            for value in range(1, 101):
                agent._midi_heard(generation, Message("cc", 0, 7, value))
            second = await next_pedal(stream)
            assert first["data"]["pedals"][0]["position"] == 0.0
            assert second["data"]["pedals"] == [
                {"controller": "fbv", "control": "pedal", "position": round(100 / 127, 3)}]
            assert events_module.POSITION_GAP == 0.1, "the throttle agent.md documents: ten a second"
            (_, first_ended), (second_began, _) = pedal_writes
            # The agent sends only once its clock reaches the first write's
            # end plus the gap, and both are read on that same clock just
            # outside its own reads: the whole gap, nothing forgiven.
            assert second_began >= first_ended + events_module.POSITION_GAP, (first_ended, second_began)
            # Nothing more was waiting: no third position comes.
            agent.events.publish("marker")
            said = []
            while not said or "marker" not in said[-1].get("data", {}).get("what", ()):
                said.append(await next_event(stream))
            assert all(event["event"] == "changed" for event in said)
            stream.close()

    asyncio.run(go())


@pytest.mark.parametrize("order", ["together", "a position, then a change", "a change, then a position"])
def test_positions_do_not_hold_up_a_change_nor_changes_a_position(monkeypatch, order):
    """Each kind keeps its own gap: a change goes at once after a position
    has just gone, a position after a change, and the two published together
    go together. Both gaps are made far longer than the wait for the events,
    so one that waited out the other's gap would not come at all; nothing
    rests on how fast this machine is."""
    monkeypatch.setattr(events_module, "GAP", 60.0)
    monkeypatch.setattr(events_module, "POSITION_GAP", 60.0)

    async def go():
        async with served() as server:
            hub = server.agent.events
            stream = await opened(server)

            async def heard(count):
                return sorted([(await next_event(stream, timeout=10.0))["event"] for _ in range(count)])

            if order == "together":
                hub.position("fbv", "pedal", 0.25)
                hub.publish("midi")
                assert await heard(2) == ["changed", "pedal"]
            elif order == "a position, then a change":
                hub.position("fbv", "pedal", 0.25)
                assert await heard(1) == ["pedal"]
                hub.publish("midi")
                assert await heard(1) == ["changed"]
            else:
                hub.publish("midi")
                assert await heard(1) == ["changed"]
                hub.position("fbv", "pedal", 0.25)
                assert await heard(1) == ["pedal"]
            stream.close()

    asyncio.run(go())


@pytest.mark.parametrize("first", ["change", "position"])
def test_what_waits_out_its_gap_still_goes_when_the_other_kind_has_gone(first):
    """A change and a position together, the one just sent so it waits out
    its gap while the other goes at once: the one waiting still goes, after
    its gap, with nothing more published to wake the stream."""
    async def go():
        async with served() as server:
            hub = server.agent.events
            stream = await opened(server)
            if first == "change":
                hub.publish("x")
            else:
                hub.position("fbv", "pedal", 0.0)
            await next_event(stream)
            hub.publish("y")
            hub.position("fbv", "pedal", 1.0)
            got = [await next_event(stream, timeout=1.0) for _ in range(2)]
            assert sorted(event["event"] for event in got) == ["changed", "pedal"]
            stream.close()

    asyncio.run(go())


def test_two_pedals_go_in_one_event_each_at_its_newest():
    """In the order of their names, whichever moved first."""
    async def go():
        async with served() as server:
            hub = server.agent.events
            stream = await opened(server)
            hub.position("fbv", "pedal", 0.0)
            await next_event(stream)
            hub.position("mpd218", "knob1", 0.5)
            hub.position("fbv", "pedal", 0.5)
            hub.position("mpd218", "knob1", 0.25)
            hub.position("fbv", "pedal", 0.75)
            assert (await next_event(stream))["data"]["pedals"] == [
                {"controller": "fbv", "control": "pedal", "position": 0.75},
                {"controller": "mpd218", "control": "knob1", "position": 0.25}]
            stream.close()

    asyncio.run(go())


def test_a_quiet_stream_sleeps_after_a_position():
    """Once sent, nothing waits: the stream is asleep again, not spinning."""
    async def go():
        async with served() as server:
            hub = server.agent.events
            stream = await opened(server)
            hub.position("fbv", "pedal", 0.5)
            await next_event(stream)
            (only,) = hub.streams
            await asyncio.sleep(events_module.POSITION_GAP * 2)
            assert not only.wake.is_set() and not only.positions
            stream.close()

    asyncio.run(go())


def test_a_stream_waiting_out_a_gap_sleeps_through_it_not_spins():
    """While a change waits out `GAP` the stream sleeps until it is due: a
    handful of wakes for the lot, not one per turn of the loop."""
    class Counting(asyncio.Event):
        waits = 0

        async def wait(self):
            Counting.waits += 1
            return await super().wait()

    async def go():
        async with served() as server:
            hub = server.agent.events
            stream = await opened(server)
            (only,) = hub.streams
            only.wake = Counting()
            hub.publish("x")
            await next_event(stream)
            hub.publish("y")
            hub.position("fbv", "pedal", 0.5)
            got = [(await next_event(stream))["event"] for _ in range(2)]
            assert sorted(got) == ["changed", "pedal"]
            assert Counting.waits < 20, Counting.waits
            stream.close()

    asyncio.run(go())
