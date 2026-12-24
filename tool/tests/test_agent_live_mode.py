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

from test_agent_keep import against, arms, keep_agent  # noqa: E402
from test_agent_record import START, STATUS, STOP, World, call, calls, record_agent, root  # noqa: E402,F401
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
    (status, _), = calls(agent, START)
    assert status == 200
    asked = link.ask

    def timing_out(request, timeout):
        if request["op"] == "stop":
            raise RecorderTimeout("the recorder did not answer a stop within 30 s")
        return asked(request, timeout)

    link.ask = timing_out
    (status, said), (_, mode) = calls(agent, ON, MODE)
    assert status == 502 and said["code"] == "take_running"
    assert said["reason"].startswith("live mode is still off: a take may still be recording")
    assert mode["live"] is False and not path.exists()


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

def test_in_live_mode_a_keep_is_refused_and_an_armed_buffer_is_let_go(root):
    agent, world, link = keep_agent(root, "recorder:\n  keep: mix\n")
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
