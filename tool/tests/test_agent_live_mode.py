"""Live mode (Sonny, 24 Dec: "a switch on the desk"): recording off for the
night, from the agent. GET and POST /live-mode, /health's `live`, the
refusals of a take and a Keep that, the keep buffer let go, a take running
finished first, and the state kept in the state directory.

The recorder is real (`RecorderCore`, through `ui_fake.CoreLink`), as in
test_agent_record.py and test_agent_keep.py; its engines are stood in. The
sound is the slow test's: test_live_mode_null.py renders the master with live
mode on and off. NOT run: any of it against a live PipeWire.
"""

from __future__ import annotations

import json

import pytest

pytest.importorskip("aiohttp")
pytest.importorskip("numpy")

from sushi_rig.agent import LIVE_MODE_REFUSAL  # noqa: E402
from sushi_rig.recorder_process import LIVE_MODE_OFF, RequestError, parse_request  # noqa: E402

from test_agent_keep import against, arms, closing, keep_agent  # noqa: E402,F401
from test_agent_record import START, STATUS, STOP, World, call, calls, finish_take, record_agent, root, writers_alive  # noqa: E402,F401
from test_keep import Held, _held_is_fresh  # noqa: E402,F401

ON = ("POST", "/live-mode", {"json": {"live": True}})
OFF = ("POST", "/live-mode", {"json": {"live": False}})
MODE = ("GET", "/live-mode", {})
KEEP = ("POST", "/record/keep", {"json": {}})
HEALTH = ("GET", "/health", {})


def kept_agent(root, world=None):
    """An agent that keeps live mode in a state directory of the test's."""
    agent, world, link, clock = record_agent(root, world)
    path = root / "state" / "sushi-rig" / "live-mode.json"
    agent._live_mode_init(path)
    return agent, world, link, path


# --------------------------------------------------------------------------- #
# The switch, and what it refuses
# --------------------------------------------------------------------------- #

def test_live_mode_is_off_until_it_is_turned_on_and_health_says_which(root):
    agent, _, _, path = kept_agent(root)
    (_, before), (_, health), (status, on), (_, after), (_, health_on) = calls(agent, MODE, HEALTH, ON, MODE, HEALTH)
    assert before == {"ok": True, "live": False, "since": None, "by": None, "kept": True, "problem": None}
    assert health["agent"]["live"] is False
    assert status == 200 and on["live"] is True and on["was"] is False and on["by"] == "page" and on["kept"]
    assert "stopped" not in on, "no take was running"
    assert after["live"] is True and after["since"] == on["since"]
    assert health_on["agent"]["live"] is True and health_on["agent"]["live_mode"]["since"] == on["since"]
    assert json.loads(path.read_text()) == {"live": True, "since": on["since"], "by": "page"}


def test_in_live_mode_a_take_is_refused_and_record_says_why(root):
    agent, _, link, _ = kept_agent(root)
    (_, _), (status, start), (_, now) = calls(agent, ON, START, STATUS)
    assert (status, start["code"], start["reason"]) == (409, "live", LIVE_MODE_REFUSAL)
    assert now == {"ok": True, "state": "unavailable", "code": "live", "reason": LIVE_MODE_REFUSAL}
    assert [r["op"] for r in link.asked if r["op"] in ("start", "status")] == [], \
        "the recorder is not asked to start, or to plan, a take in live mode"
    assert not (root / "takes" / "riff-idea").exists()



@pytest.mark.parametrize("gone", ["none started", "exited"])
def test_in_live_mode_a_run_with_no_recorder_is_said_as_no_recorder_still(root, gone):
    """A run with no recorder (none started for it, or one that exited) is
    a fault that live mode beside it does not hide: GET /record says
    `no_recorder`, as at any other time, so the Record lamp stays red (the
    rule of 2 Dec), from the state file and the supervisor alone. The
    recorder is still not asked in live mode."""
    world = World(root, recorder=gone != "none started")
    if gone == "exited":
        world.alive["recorder"] = False
    agent, world, link, _ = kept_agent(root, world)
    link.down = "no recorder is listening on /run/recorder.sock (Connection refused)"
    if gone == "exited":
        agent.supervisor.crashed.append({"name": "recorder", "pid": 13, "log": "/run/logs/recorder.log",
                                         "pgid": world.state["pgid"], "started_at": world.state["started_at"]})
    (_, before), (status, on) = calls(agent, STATUS, ON)
    assert status == 200 and on["live"] is True
    asked = len(link.asked)
    (_, now), = calls(agent, STATUS)
    assert (now["state"], now["code"]) == ("unavailable", "no_recorder")
    assert now == before, "said as it was before live mode"
    assert link.asked[asked:] == [], "the recorder is not asked in live mode"



def test_in_live_mode_an_earlier_runs_recorder_crash_is_not_this_runs(root):
    """The supervisor keeps a crash until it starts a run itself, so a run
    it did not start (another group, another start) can be up beside an
    earlier run's recorder crash. That crash is not this run's (`same_run`,
    as doctor reads them): live mode is said, not no_recorder, and off
    again the recorder that is up is asked and answers."""
    agent, world, link, _ = kept_agent(root)
    agent.supervisor.crashed.append({"name": "recorder", "pid": 99, "log": "/run/logs/recorder.log",
                                     "pgid": world.state["pgid"] + 1, "started_at": "2026-11-01T09:00:00+00:00"})
    (_, on), = calls(agent, ON)
    assert on["live"] is True
    (_, now), (_, _), (_, after) = calls(agent, STATUS, OFF, STATUS)
    assert now == {"ok": True, "state": "unavailable", "code": "live", "reason": LIVE_MODE_REFUSAL}
    assert after["state"] == "idle", after

def test_in_live_mode_a_recorder_that_should_be_running_is_not_asked_and_record_says_live(root):
    """One the state file names and nothing says has exited: live mode is
    what is said, without asking it, as before."""
    agent, _, link, _ = kept_agent(root)
    link.down = "no recorder is listening on /run/recorder.sock (Connection refused)"
    (_, on), = calls(agent, ON)
    assert on["live"] is True
    asked = len(link.asked)
    (_, now), = calls(agent, STATUS)
    assert now == {"ok": True, "state": "unavailable", "code": "live", "reason": LIVE_MODE_REFUSAL}
    assert link.asked[asked:] == [], "the recorder is not asked in live mode"

def test_off_again_a_take_records_as_before(root):
    agent, _, _, path = kept_agent(root)
    (_, _), (_, off), (status, start), (_, stop) = calls(agent, ON, OFF, START, STOP)
    assert off["live"] is False and off["was"] is True
    assert status == 200 and start["name"] == "riff-idea"
    assert stop["ok"] and (root / "takes" / "riff-idea").is_dir()
    assert json.loads(path.read_text()) == {"live": False}


def test_live_mode_needs_no_rig_and_holds_through_one_coming_up(root):
    world = World(root)
    world.running = False
    agent, world, _, _ = kept_agent(root, world)
    (status, on), = calls(agent, ON)
    assert status == 200 and on["live"] is True
    world.running = True
    (status, start), = calls(agent, START)
    assert (status, start["code"]) == (409, "live")


@pytest.mark.parametrize("body", [{}, {"live": 1}, {"live": "on"}, {"live": True, "by": "x"}, [True]])
def test_a_body_that_is_not_live_true_or_false_is_refused(root, body):
    agent, _, _, path = kept_agent(root)
    status, said = call(agent, "POST", "/live-mode", json=body)
    assert status == 400 and agent.live_mode is False and not path.exists()


def test_turning_it_on_twice_is_on_once(root):
    agent, _, _, _ = kept_agent(root)
    (_, first), (_, again) = calls(agent, ON, ON)
    assert again["was"] is True and again["since"] == first["since"]


# --------------------------------------------------------------------------- #
# A take running when it is turned on
# --------------------------------------------------------------------------- #

def test_a_take_running_is_stopped_and_finished_before_live_mode_is_on(root):
    agent, _, link, _ = kept_agent(root)
    (status, start), (on_status, on), (_, now) = calls(agent, START, ON, STATUS)
    assert status == 200 and on_status == 200
    assert on["live"] is True and on["stopped"]["ok"] and on["stopped"]["name"] == "riff-idea"
    assert on["stopped"]["entry"]["args"]["by"] == "live mode"
    stops = [r for r in link.asked if r["op"] == "stop"]
    assert stops == [{"op": "stop", "by": "live mode"}]
    assert now["code"] == "live"
    from sushi_rig.take import check_take, load_take

    take = load_take(root / "takes" / "riff-idea")
    assert take.complete and check_take(take) == [], "the take was finished whole"


def test_a_take_that_cannot_be_confirmed_stopped_leaves_live_mode_off(root):
    from sushi_rig.recorder_process import RecorderTimeout

    agent, _, link, path = kept_agent(root)
    before = writers_alive()
    (status, _), = calls(agent, START)
    assert status == 200
    asked = link.ask

    def timing_out(request, timeout):
        if request["op"] == "stop":
            raise RecorderTimeout("the recorder did not answer a stop within 30 s")
        return asked(request, timeout)

    link.ask = timing_out
    try:
        (status, said), (_, mode) = calls(agent, ON, MODE)
        assert status == 502 and said["code"] == "take_running"
        assert said["reason"].startswith("live mode is still off: a take may still be recording")
        assert mode["live"] is False and not path.exists()
    finally:
        finish_take(link, before)  # the stop the agent asked for never reached the take


# --------------------------------------------------------------------------- #
# Kept through a restart of the agent
# --------------------------------------------------------------------------- #

def test_a_new_agent_comes_back_in_live_mode(root):
    agent, _, _, path = kept_agent(root)
    (_, on), = calls(agent, ON)
    again, _, _, _ = kept_agent(root)
    assert again.live_mode is True
    assert again.live_mode_status() == {"live": True, "since": on["since"], "by": "page", "kept": True,
                                        "problem": None}
    (status, start), = calls(again, START)
    assert (status, start["code"]) == (409, "live")


def test_a_new_agent_after_live_mode_was_turned_off_records(root):
    agent, _, _, _ = kept_agent(root)
    calls(agent, ON, OFF)
    again, _, _, _ = kept_agent(root)
    assert again.live_mode is False


@pytest.mark.parametrize("text", ["{not json", "[]", '{"live": "yes"}', "null"])
def test_a_file_that_cannot_be_read_is_live_mode_on_and_said(root, text):
    """A crash mid-gig must not turn recording back on: a file that does not
    say off is taken as on, and turning it off writes it right."""
    path = root / "state" / "sushi-rig" / "live-mode.json"
    path.parent.mkdir(parents=True)
    path.write_text(text)
    agent, _, _, _ = kept_agent(root)
    status = agent.live_mode_status()
    assert status["live"] is True and status["kept"] is False and str(path) in status["problem"]
    (_, off), = calls(agent, OFF)
    assert off["live"] is False and off["kept"] is True and off["problem"] is None
    assert json.loads(path.read_text()) == {"live": False}


def test_a_state_directory_that_cannot_be_written_is_said_and_live_mode_still_holds(root):
    agent, _, _, path = kept_agent(root)
    path.parent.parent.mkdir(parents=True)
    path.parent.write_text("a file where the directory goes")
    (status, on), (start_status, _) = calls(agent, ON, START)
    assert status == 200 and on["live"] is True and on["kept"] is False
    assert "could not be written" in on["problem"] and "the next agent starts as that file says" in on["problem"]
    assert start_status == 409


def test_an_agent_with_no_path_keeps_it_in_memory_alone(root):
    agent, _, _, _ = record_agent(root)
    (_, on), = calls(agent, ON)
    assert on["live"] is True and on["kept"] is False and on["problem"] is None


# --------------------------------------------------------------------------- #
# Keep that, and the keep buffer
# --------------------------------------------------------------------------- #

def test_in_live_mode_a_keep_is_refused_and_an_armed_buffer_is_let_go(root, closing):
    agent, world, link = keep_agent(root, "recorder:\n  keep: mix\n")
    closing(link.core)
    agent._live_mode_init(root / "state" / "live-mode.json")

    async def test(client):
        assert (await agent.keep_arm())["keep"]["state"] == "filling"
        on = await (await client.post("/live-mode", json={"live": True})).json()
        assert on["live"] is True
        answer = await agent.keep_arm()
        assert answer["keep"]["state"] == "off" and answer["keep"]["reason"] == LIVE_MODE_OFF
        assert arms(link)[-1]["live"] is True
        assert Held.made[0].stopped == 1, "the buffer's client and memory were let go"
        sent = len(arms(link))
        assert await agent.keep_arm() is None and len(arms(link)) == sent, "nothing more once it is off"
        response = await client.post("/record/keep", json={})
        body = await response.json()
        assert response.status == 409 and body["code"] == "live"
        await client.post("/live-mode", json={"live": False})
        assert (await agent.keep_arm())["keep"]["state"] == "filling", "armed again once it is off"
        assert "live" not in arms(link)[-1]

    against(agent, test)


def test_with_keep_off_live_mode_sends_the_recorder_nothing(root):
    agent, world, link = keep_agent(root)

    async def test(client):
        await client.post("/live-mode", json={"live": True})
        assert await agent.keep_arm() is None
        assert arms(link) == []

    against(agent, test)


def test_the_recorder_takes_live_only_as_true_on_an_arm():
    run = {"root": "/r", "rig": "/r/x.yaml", "config": "/r/x.json", "machine": None, "takes_dir": "/r/t"}
    assert parse_request(json.dumps({"op": "arm", "run": run, "live": True}).encode())["live"] is True
    assert "live" not in parse_request(json.dumps({"op": "arm", "run": run}).encode())
    for bad in ({"op": "arm", "run": run, "live": False}, {"op": "status", "live": True}):
        with pytest.raises(RequestError):
            parse_request(json.dumps(bad).encode())


# --------------------------------------------------------------------------- #
# #420's review
# --------------------------------------------------------------------------- #

def test_an_older_recorder_that_refuses_live_keeps_its_buffer_and_says_restart_the_rig(root, closing):
    """M1: a recorder from before live mode answers an arm with `live` as
    `bad_request` (`arm does not take live`), and the buffer it armed before
    stays held. /health's keep buffer and live mode's problem say so, and to
    restart the rig, rather than nothing armed."""
    agent, world, link = keep_agent(root, "recorder:\n  keep: mix\n")
    closing(link.core)
    asked = link.ask

    def older(request, timeout):
        if request["op"] == "arm" and "live" in request:
            link.asked.append(request)
            return {"ok": False, "code": "bad_request", "reason": "arm does not take live"}
        return asked(request, timeout)

    link.ask = older

    async def test(client):
        assert (await agent.keep_arm())["keep"]["state"] == "filling"
        await client.post("/live-mode", json={"live": True})
        answer = await agent.keep_arm()
        assert answer["code"] == "bad_request"
        assert Held.made[0].stopped == 0, "the older recorder still holds its buffer"
        health = await (await client.get("/health")).json()
        buffer = health["agent"]["keep"]["buffer"]
        assert buffer["state"] == "error" and "bad_request: arm does not take live" in buffer["reason"]
        mode = await (await client.get("/live-mode")).json()
        assert mode["live"] is True and "Restart the rig" in mode["problem"]
        assert "a keep buffer it armed before is still held" in mode["problem"]
        sent = len(arms(link))
        await agent.keep_arm()
        assert len(arms(link)) == sent + 1, "asked again at the next tick, in case it was restarted"

    against(agent, test)


def held_recorder(agent, op):
    """`agent`'s recorder calls of `op` held until `release` is set; `entered`
    set once one is waiting."""
    import asyncio

    entered, release = asyncio.Event(), asyncio.Event()
    real = agent._recorder_call

    async def held(origin, state, described, ask, timeout):
        if ask["op"] == op:
            entered.set()
            await release.wait()
        return await real(origin, state, described, ask, timeout)

    agent._recorder_call = held
    return entered, release


def test_live_mode_turned_on_while_a_keep_is_written_waits_for_it(root, closing):
    """L1: the switch takes the record lock, so it lands after a keep the
    recorder is writing, never beside it."""
    import asyncio

    agent, world, link = keep_agent(root, "recorder:\n  keep: mix\n")
    closing(link.core)
    entered, release = held_recorder(agent, "keep")

    async def test(client):
        await agent.keep_arm()
        Held.made[0].play(50)
        keep = asyncio.ensure_future(client.post("/record/keep", json={}))
        await asyncio.wait_for(entered.wait(), 5)
        on = asyncio.ensure_future(client.post("/live-mode", json={"live": True}))
        done, _ = await asyncio.wait({on}, timeout=0.5)
        assert on not in done and agent.live_mode is False, "live mode went on while the keep was written"
        release.set()
        kept, turned = await keep, await on
        assert kept.status == 200, await kept.json()
        assert turned.status == 200 and (await turned.json())["live"] is True

    against(agent, test)


def test_a_keep_that_waited_on_a_take_being_stopped_for_live_mode_is_refused(root, closing):
    """L1: Keep that checks live mode again under the record lock: one that
    passed the first check while a take was being stopped for live mode is
    refused once it gets the lock, and the recorder is never asked."""
    import asyncio

    agent, world, link = keep_agent(root, "recorder:\n  keep: mix\n")
    closing(link.core)

    async def test(client):
        await agent.keep_arm()
        Held.made[0].play(50)
        started = await client.post("/record/start", json={"name": "riff-idea"})
        assert started.status == 200, await started.json()
        entered, release = held_recorder(agent, "stop")
        on = asyncio.ensure_future(client.post("/live-mode", json={"live": True}))
        await asyncio.wait_for(entered.wait(), 5)
        keep = asyncio.ensure_future(client.post("/record/keep", json={}))
        done, _ = await asyncio.wait({keep}, timeout=0.5)
        assert keep not in done, "the keep waits for the record lock"
        release.set()
        turned, refused = await on, await keep
        assert turned.status == 200 and (await turned.json())["live"] is True
        body = await refused.json()
        assert refused.status == 409 and body["code"] == "live", body
        assert not [r for r in link.asked if r["op"] == "keep"], "the recorder was asked to keep in live mode"

    against(agent, test)


def test_a_change_wakes_the_arm_loop_at_once(root, closing):
    """L1: turning live mode on lets the buffer go now, and off arms it
    again now, not at the next `KEEP_ARM_S`."""
    import asyncio

    agent, world, link = keep_agent(root, "recorder:\n  keep: mix\n")
    closing(link.core)

    async def waited(count, until=lambda: True):
        # A second, well inside KEEP_ARM_S. An arm is in `link.asked` as it
        # is sent, before the recorder has handled it (off the loop), so
        # what it did is waited for too, inside the same second.
        for _ in range(100):
            if len(arms(link)) >= count and until():
                return True
            await asyncio.sleep(0.01)
        return False

    async def test(client):
        await agent.keep_arm_start()
        try:
            assert await waited(1)
            await client.post("/live-mode", json={"live": True})
            assert await waited(2, lambda: Held.made[0].stopped == 1), "live mode on did not let the buffer go at once"
            assert arms(link)[1].get("live") is True and Held.made[0].stopped == 1
            await client.post("/live-mode", json={"live": False})
            assert await waited(3), "live mode off did not arm again at once"
            assert "live" not in arms(link)[2]
        finally:
            await agent.keep_arm_stop()

    against(agent, test)


@pytest.mark.parametrize("why", ["v1", "no_rig"])
def test_a_recorder_the_state_file_names_is_asked_when_no_take_can_start_here(root, why):
    """L2: a run the agent cannot start a take on (a v1 run, or no rig up
    while the state file still names a recorder, Sushi crashed mid-take)
    may still have a take in its recorder: it is asked for its status, and
    the take is stopped before live mode goes on."""
    agent, world, link, _ = kept_agent(root)
    (status, _), = calls(agent, START)
    assert status == 200
    if why == "v1":
        world.state.pop("rig")
    else:
        world.running = False
    (status, on), = calls(agent, ON)
    assert status == 200 and on["live"] is True
    assert on["stopped"]["ok"] and on["stopped"]["name"] == "riff-idea"
    assert [r["op"] for r in link.asked][-2:] == ["status", "stop"]


def test_with_no_take_held_and_none_to_start_the_recorder_is_only_asked(root):
    agent, world, link, _ = kept_agent(root)
    world.state.pop("rig")
    (status, on), = calls(agent, ON)
    assert status == 200 and on["live"] is True and "stopped" not in on
    assert [r["op"] for r in link.asked] == ["status"]


def test_with_no_recorder_named_nothing_is_asked(root):
    world = World(root, recorder=False)
    world.state.pop("rig")
    agent, world, link, _ = kept_agent(root, world)
    (status, on), = calls(agent, ON)
    assert status == 200 and on["live"] is True and link.asked == []


@pytest.mark.parametrize("text", ["{not json", '{"live": "yes"}'])
def test_live_mode_on_from_a_file_that_would_not_read_says_so_where_a_take_is_refused(root, text):
    """L3: nobody turned it on, so the record bar's reason and the 409s say
    why it is on: the file's problem, after the usual refusal."""
    path = root / "state" / "sushi-rig" / "live-mode.json"
    path.parent.mkdir(parents=True)
    path.write_text(text)
    agent, _, _, _ = kept_agent(root)
    (status, start), (_, now) = calls(agent, START, STATUS)
    assert status == 409 and start["code"] == "live"
    assert start["reason"].startswith(LIVE_MODE_REFUSAL) and str(path) in start["reason"]
    assert now["code"] == "live" and now["reason"] == start["reason"]


def test_live_mode_on_whose_file_could_not_be_written_says_so_where_a_take_is_refused(root):
    agent, _, _, path = kept_agent(root)
    path.parent.parent.mkdir(parents=True)
    path.parent.write_text("a file where the directory goes")
    (_, on), (status, start) = calls(agent, ON, START)
    assert status == 409 and "could not be written" in start["reason"]
    assert start["reason"].startswith(LIVE_MODE_REFUSAL)


# --------------------------------------------------------------------------- #
# #420's review: its Lows, and the mutants that lived
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("how", ["mode", "child"])
def test_live_mode_is_refused_beside_a_run_still_holding_the_retired_panel(root, how):
    """The panel's own record bar records outside the agent, so live mode on
    beside it would say recording is off while it may not be: 409 `panel`,
    restart the rig first; live mode left off, and nothing written. Off is
    never refused."""
    agent, world, link, path = kept_agent(root)
    if how == "mode":
        world.state["mode"] = "panel"
    else:
        world.state["children"]["open-stage-control"] = 4300
    (status, said), (_, mode), (off_status, off) = calls(agent, ON, MODE, OFF)
    assert status == 409 and said["code"] == "panel", said
    assert "restart it" in said["reason"] and said["reason"].endswith("then turn live mode on")
    assert mode["live"] is False and not path.exists()
    assert link.asked == [], "nothing asked of a recorder beside the panel's"
    assert off_status == 200 and off["live"] is False


def test_an_off_that_could_not_be_written_takes_the_file_away_and_the_next_agent_records(root, monkeypatch):
    """A full disk refuses the write but not the removal: no file is off
    too, so the off is kept after all, and nothing is said."""
    from sushi_rig import state as state_module

    agent, _, _, path = kept_agent(root)
    (status, _), = calls(agent, ON)
    assert status == 200 and json.loads(path.read_text())["live"] is True

    def refusing(target, text):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(state_module, "write_atomically", refusing)
    (status, off), = calls(agent, OFF)
    assert status == 200 and off["live"] is False and off["kept"] is True and off["problem"] is None, off
    assert not path.exists()
    monkeypatch.undo()
    again, _, _, _ = kept_agent(root)
    assert again.live_mode is False and again.live_mode_status()["problem"] is None


def test_an_off_not_written_where_no_file_is_left_holds_and_says_nothing(root, monkeypatch):
    """#446's review, L1: the write fails and there is no file to take away
    (gone since live mode went on): no file is off, so the off holds."""
    from sushi_rig import state as state_module

    agent, _, _, path = kept_agent(root)
    calls(agent, ON)
    path.unlink()

    def refusing(target, text):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(state_module, "write_atomically", refusing)
    (status, off), = calls(agent, OFF)
    assert status == 200 and off["live"] is False and off["kept"] is True and off["problem"] is None, off
    monkeypatch.undo()
    again, _, _, _ = kept_agent(root)
    assert again.live_mode is False


@pytest.mark.parametrize("held", ["absent", "off", "on", "unreadable", "other"])
def test_on_a_read_only_mount_what_the_file_holds_decides_whether_the_off_holds(root, monkeypatch, held):
    """#446's review, M and L2: a read-only mount refuses the write and the
    removal both, the removal with EROFS even for a name that is not there.
    No file, or one that says off, and the off holds: nothing said. One
    that says on, or cannot be read, or says neither, and the next agent
    starts in live mode: said."""
    import errno
    from pathlib import Path

    from sushi_rig import state as state_module

    agent, _, _, path = kept_agent(root)
    calls(agent, ON)
    if held == "absent":
        path.unlink()
    elif held == "off":
        path.write_text('{"live": false}\n')
    elif held == "unreadable":
        path.write_text("{not json")
    elif held == "other":
        path.write_text('{"live": 0}\n')  # neither on nor off, so on, as `_live_mode_init` reads it

    def read_only(*args, **kwargs):
        raise OSError(errno.EROFS, "Read-only file system")

    real_unlink = Path.unlink

    def unlink(self, missing_ok=False):
        if self == path:
            raise OSError(errno.EROFS, "Read-only file system")  # missing or not, as a real mount does
        return real_unlink(self, missing_ok=missing_ok)

    monkeypatch.setattr(state_module, "write_atomically", read_only)
    monkeypatch.setattr(Path, "unlink", unlink)
    (status, off), = calls(agent, OFF)
    assert status == 200 and off["live"] is False
    if held in ("absent", "off"):
        assert off["kept"] is True and off["problem"] is None, off
    else:
        assert off["kept"] is False and off["problem"].endswith("so the next agent starts in live mode again"), off
    monkeypatch.undo()
    again, _, _, _ = kept_agent(root)
    assert again.live_mode is (held in ("on", "unreadable", "other"))


def test_an_off_that_could_neither_be_written_nor_removed_is_said_and_so_is_the_next_agents_on(root, monkeypatch):
    """A folder that cannot be written: the file still says on, so the next
    agent does start in live mode, and this one says so outright; the next
    one says why too, seeing the folder it cannot write (#420's re-review:
    it came back on without saying so)."""
    import os
    from pathlib import Path

    from sushi_rig import state as state_module

    agent, _, _, path = kept_agent(root)
    (status, _), = calls(agent, ON)
    assert status == 200 and json.loads(path.read_text())["live"] is True

    def refusing(target, text):
        raise PermissionError(13, "Permission denied")

    real_unlink = Path.unlink

    def unlink(self, missing_ok=False):
        if self == path:
            raise PermissionError(13, "Permission denied")
        return real_unlink(self, missing_ok=missing_ok)

    monkeypatch.setattr(state_module, "write_atomically", refusing)
    monkeypatch.setattr(Path, "unlink", unlink)
    (status, off), = calls(agent, OFF)
    assert status == 200 and off["live"] is False and off["kept"] is False
    assert off["problem"].endswith("so the next agent starts in live mode again"), off["problem"]
    assert json.loads(path.read_text())["live"] is True, "the file still says on"

    real_access = os.access
    monkeypatch.setattr(os, "access", lambda p, mode: False if Path(p) == path.parent else real_access(p, mode))
    again, _, _, _ = kept_agent(root)
    status_again = again.live_mode_status()
    assert again.live_mode is True and status_again["kept"] is False
    assert "its folder cannot be written, so an off given since may not have been kept" in status_again["problem"]
    (status, start), = calls(again, START)
    assert status == 409 and "may not have been kept" in start["reason"], start


def test_a_new_agent_in_live_mode_whose_folder_can_be_written_says_nothing_more(root):
    agent, _, _, _ = kept_agent(root)
    calls(agent, ON)
    again, _, _, _ = kept_agent(root)
    assert again.live_mode is True and again.live_mode_status()["problem"] is None


def test_a_recorder_refusing_the_live_arm_for_another_reason_is_said_in_its_own_words(root, closing):
    """Only `bad_request` is the older recorder's refusal of `live`: any
    other refusal is given as the recorder said it, with no guess at its age."""
    agent, world, link = keep_agent(root, "recorder:\n  keep: mix\n")
    closing(link.core)
    asked = link.ask

    def failing(request, timeout):
        if request["op"] == "arm" and "live" in request:
            link.asked.append(request)
            return {"ok": False, "code": "failed", "reason": "the keep engine would not stop"}
        return asked(request, timeout)

    link.ask = failing

    async def test(client):
        assert (await agent.keep_arm())["keep"]["state"] == "filling"
        await client.post("/live-mode", json={"live": True})
        answer = await agent.keep_arm()
        assert answer["code"] == "failed"
        mode = await (await client.get("/live-mode")).json()
        assert mode["live"] is True
        assert "failed: the keep engine would not stop" in mode["problem"]
        assert "older than this agent" not in mode["problem"] and "Restart the rig" not in mode["problem"]
        assert "is not known" in mode["problem"]

    against(agent, test)


def test_a_status_that_times_out_where_no_take_can_start_leaves_live_mode_off(root):
    """K8: a recorder the state file names, asked whether it holds a take
    where none can be started from here, and not answering: 502
    `take_running`, live mode left off, nothing written."""
    from sushi_rig.recorder_process import RecorderTimeout

    agent, world, link, path = kept_agent(root)
    world.state.pop("rig")

    def timing_out(request, timeout):
        link.asked.append(request)
        raise RecorderTimeout("the recorder did not answer a status within 2 s")

    link.ask = timing_out
    (status, said), (_, mode) = calls(agent, ON, MODE)
    assert status == 502 and said["code"] == "take_running", said
    assert "did not say whether it holds one" in said["reason"]
    assert mode["live"] is False and not path.exists()
    assert [r["op"] for r in link.asked] == ["status"]


def test_a_recorder_named_but_down_where_no_take_can_start_lets_live_mode_on(root):
    """K13: the state file names a recorder that no longer answers (gone
    with Sushi, say): none is holding a take, so live mode goes on, with
    nothing stopped."""
    from sushi_rig.recorder_process import RecorderDown

    agent, world, link, path = kept_agent(root)
    world.state.pop("rig")

    def down(request, timeout):
        link.asked.append(request)
        raise RecorderDown("nothing listens on the recorder's socket")

    link.ask = down
    (status, on), = calls(agent, ON)
    assert status == 200 and on["live"] is True and "stopped" not in on, on
    assert [r["op"] for r in link.asked] == ["status"]
    assert json.loads(path.read_text())["live"] is True
