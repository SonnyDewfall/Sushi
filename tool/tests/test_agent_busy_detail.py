"""What `busy` means for the sound (#230): /health's `agent.busy_detail`,
silent while a command has the sound stopped to bring a rig up or restart
its amp, so a page can show something then (the visualiser, #333) and not
during a live switch, which plays on, or a command refused before the sound
stops. Against the stand-in runner and rig of test_agent.py and the amp's
stand-in supervisor of test_agent_amp.py, each saying the sound stops
(`Supervisor.sound_stops`) where the supervisor does; nothing here is a
real Sushi or Carla."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta

import pytest
from aiohttp.test_utils import TestClient, TestServer

import sushi_rig.agent as agent_module
from sushi_rig.agent import Agent
from sushi_rig.supervisor import AmpRestart, Outcome

from test_agent import DOWN, NO_AMP, UP, FakeRunner, call, switch_agent
from test_agent_amp import FakeSupervisor, World, amp_agent, calls, root  # noqa: F401 (root: a fixture)

REFUSED = "refused"  # an outcome so marked is refused before the sound stops, as `up` refuses a second rig


class Watching(FakeRunner):
    """A runner that says the sound stops as the supervisor does, for a
    `down`, `up` or `restart` not refused, then notes `busy` and
    `busy_detail` as each command runs, and answers each from `outcomes` in
    turn (ok when they run out): an `Outcome`, `(REFUSED, Outcome)`, or an
    exception to raise once the sound has stopped."""

    def __init__(self, outcomes=()):
        super().__init__()
        self.agent = None
        self.outcomes = list(outcomes)
        self.seen = []

    async def __call__(self, args):
        self.calls.append(list(args))
        said = self.outcomes.pop(0) if self.outcomes else Outcome(True, 0, "", "")
        refused = isinstance(said, tuple) and said[0] == REFUSED
        if args[0] in ("down", "up", "restart") and not refused:
            self.agent.supervisor.sound_stops()
        self.seen.append((list(args), self.agent.busy, self.agent.busy_detail))
        if isinstance(said, BaseException):
            raise said
        return said[1] if refused else said


def watched(describe, outcomes=()):
    runner = Watching(outcomes)
    agent = Agent(describe=describe, run=runner)
    runner.agent = agent
    return agent, runner


def silent(rig):
    def match(detail):
        return (isinstance(detail, dict) and detail.get("silent") is True and detail.get("rig") == rig
                and isinstance(detail.get("since"), str))
    return match


def test_nothing_running_has_no_busy_detail():
    agent, _ = watched(lambda: dict(UP))
    status, health = call(agent, "GET", "/health")
    assert status == 200 and health["agent"]["busy"] is None and health["agent"]["busy_detail"] is None


def test_an_up_is_silent_for_the_rig_it_brings_up_and_not_once_it_returns():
    agent, runner = watched(lambda: dict(DOWN))
    status, _ = call(agent, "POST", "/rig/up", json={"config_name": "electric_board"})
    assert status == 200
    ((args, busy, detail),) = runner.seen
    assert args[:2] == ["up", "electric_board"] and busy == "up"
    assert silent("electric_board")(detail), detail
    assert agent.busy is None and agent.busy_detail is None


def test_a_restart_is_silent_for_the_rig_up_now():
    agent, runner = watched(lambda: dict(UP))
    status, _ = call(agent, "POST", "/rig/restart", json={"discard": True})
    assert status == 200, _
    ((args, busy, detail),) = runner.seen
    assert args[0] == "restart" and busy == "restart"
    assert silent("electric_board")(detail), detail


def test_a_down_is_busy_but_not_silent_for_a_rig_coming_up():
    agent, runner = watched(lambda: dict(UP))
    status, _ = call(agent, "POST", "/rig/down")
    assert status == 200
    ((args, busy, detail),) = runner.seen
    assert (args, busy, detail) == (["down"], "down", {"silent": False})


def test_the_health_answer_says_it_while_the_command_runs():
    started, release = asyncio.Event(), asyncio.Event()

    async def slow(args):
        agent.supervisor.sound_stops()
        started.set()
        await release.wait()
        return Outcome(True, 0, "", "")

    agent = Agent(describe=lambda: dict(DOWN), run=slow)

    async def go():
        async with TestClient(TestServer(agent.app())) as client:
            up = asyncio.ensure_future(client.post("/rig/up", json={"config_name": "electric_board"}))
            await started.wait()
            during = (await (await client.get("/health")).json())["agent"]
            release.set()
            assert (await up).status == 200
            after = (await (await client.get("/health")).json())["agent"]
            return during, after

    during, after = asyncio.run(go())
    assert during["busy"] == "up" and silent("electric_board")(during["busy_detail"]), during
    assert after["busy"] is None and after["busy_detail"] is None


def test_the_sound_back_ends_the_silence_while_the_command_still_runs():
    # The checks after a start run under `busy`, with the rig playing.
    agent, runner = watched(lambda: dict(DOWN))
    after = []

    async def checking():
        after.append((agent.busy, agent.busy_detail))

    agent._muted_after_start = checking
    assert call(agent, "POST", "/rig/up", json={"config_name": "electric_board"})[0] == 200
    assert after == [("up", {"silent": False})]


def test_the_silence_is_pushed_as_it_starts_and_as_it_ends():
    # A page shows the visualiser at once, and puts it away at once.
    agent, runner = watched(lambda: dict(DOWN))
    pushed = []
    publish = agent.events.publish

    def noting(what):
        pushed.append((what, agent.busy, (agent.busy_detail or {}).get("silent")))
        publish(what)

    agent.events.publish = noting
    assert call(agent, "POST", "/rig/up", json={"config_name": "electric_board"})[0] == 200
    busy = [p for p in pushed if p[0] == "busy"]
    assert busy[0] == ("busy", "up", True), "as the silence starts"
    assert ("busy", "up", False) in busy, "as the sound comes back"
    assert busy[-1] == ("busy", None, None), "and as the command ends, as before"


@pytest.fixture
def ticking(monkeypatch):
    """The agent's clock a minute on at every reading, so a `since` taken
    again would differ from the first."""
    start = datetime(2026, 1, 1, 12, 0)
    readings = []

    class Ticking(datetime):
        @classmethod
        def now(cls, tz=None):
            readings.append(None)
            return (start + timedelta(minutes=len(readings))).replace(tzinfo=tz)

    monkeypatch.setattr(agent_module, "datetime", Ticking)
    return readings


def test_a_switch_that_restarts_is_silent_for_the_next_rig_through_both_steps(ticking):
    runner = Watching()
    agent, fake, world, _ = switch_agent("electric_board", state=NO_AMP, runner=runner)
    runner.agent = agent
    pushed = []
    publish = agent.events.publish
    agent.events.publish = lambda what: (pushed.append(agent.busy_detail) if what == "busy" else None,
                                         publish(what))
    status, body = call(agent, "POST", "/rig/switch", json={"config_name": "electric-delay"})
    assert status == 200 and body["how"] == "restart", body
    assert all(a != b for a, b in zip(pushed, pushed[1:])), ("each push a change, not the up's again", pushed)
    assert [args[0] for args, _, _ in runner.seen] == ["down", "up"]
    for args, busy, detail in runner.seen:
        assert busy == "switch" and silent("electric-delay")(detail), (args, detail)
    assert runner.seen[0][2]["since"] == runner.seen[1][2]["since"], "one silence, from the down"


def test_a_switch_made_live_is_busy_and_not_silent():
    agent, fake, world, runner = switch_agent("electric-delay")
    seen = {}

    def during(rig):
        seen["detail"] = agent.busy_detail

    fake.drift = during
    status, body = call(agent, "POST", "/rig/switch", json={"config_name": "electric-octave-up"})
    assert status == 200 and body["how"] == "live", body
    assert seen["detail"] == {"silent": False}


def test_a_switch_whose_up_fails_is_silent_for_the_rig_brought_back(ticking):
    runner = Watching([Outcome(True, 0, "", ""), Outcome(False, 1, "", "no interface")])
    agent, fake, world, _ = switch_agent("electric_board", state=NO_AMP, runner=runner)
    runner.agent = agent
    status, body = call(agent, "POST", "/rig/switch", json={"config_name": "electric-delay"})
    assert status == 409 and not body["ok"], body
    assert [args[0] for args, _, _ in runner.seen] == ["down", "up", "up"]
    *_, (fallback, busy, detail) = runner.seen
    assert fallback[1] == "electric_board" and silent("electric_board")(detail), (fallback, detail)
    assert detail["since"] == runner.seen[0][2]["since"]
    assert agent.busy_detail is None


# --------------------------------------------------------------------------- #
# #372's review
# --------------------------------------------------------------------------- #

def test_a_command_refused_before_the_sound_stops_is_never_silent():
    # A restart `World.restart_refusal` refuses, or an `up` against a rig
    # already up: the rig plays on, so no silence is said, or pushed.
    for path, body, describe in (("/rig/restart", {"discard": True}, UP), ("/rig/up", {"config_name": "x"}, UP)):
        agent, runner = watched(lambda: dict(describe), [(REFUSED, Outcome(False, 1, "", "refused"))])
        pushed = []
        publish = agent.events.publish
        agent.events.publish = lambda what: (pushed.append(agent.busy_detail), publish(what))
        status, _ = call(agent, "POST", path, json=body)
        assert status == 409, (path, _)
        ((args, busy, detail),) = runner.seen
        assert detail == {"silent": False}, (path, detail)
        assert not any((d or {}).get("silent") for d in pushed), (path, pushed)


def test_a_switch_whose_down_is_refused_is_not_silent_and_runs_no_fallback():
    runner = Watching([(REFUSED, Outcome(False, 1, "", "no rig to stop"))])
    agent, fake, world, _ = switch_agent("electric_board", state=NO_AMP, runner=runner)
    runner.agent = agent
    status, body = call(agent, "POST", "/rig/switch", json={"config_name": "electric-delay"})
    assert status == 409, body
    assert [(args[0], detail) for args, _, detail in runner.seen] == [("down", {"silent": False})]


def test_an_up_that_fails_once_the_sound_stopped_leaves_no_silence_for_the_next_command():
    agent, runner = watched(lambda: dict(DOWN), [Outcome(False, 1, "", "Sushi did not come up")])
    assert call(agent, "POST", "/rig/up", json={"config_name": "electric_board"})[0] == 409
    assert silent("electric_board")(runner.seen[0][2]), "silent while it failed"
    assert agent.busy_detail is None
    assert call(agent, "POST", "/rig/down")[0] == 200
    assert runner.seen[1][2] == {"silent": False}, "a down after it is not silent"


def test_a_runner_that_raises_once_the_sound_stopped_leaves_no_silence():
    agent, runner = watched(lambda: dict(DOWN), [RuntimeError("a bug in the runner")])
    status, _ = call(agent, "POST", "/rig/up", json={"config_name": "electric_board"})
    assert status == 500, _
    assert silent("electric_board")(runner.seen[0][2])
    assert agent._silent is None and agent._silent_for is None and agent.busy_detail is None


def test_the_rig_coming_up_is_the_first_argument_and_not_an_option():
    assert agent_module._rig_coming_up(["up", "electric_board", "--machine", "m"]) == "electric_board"
    assert agent_module._rig_coming_up(["up", "--machine", "m"]) is None
    assert agent_module._rig_coming_up(["up"]) is None


class SilentAmp(FakeSupervisor):
    """test_agent_amp.py's supervisor, saying the sound stops as the real
    one does once it gets past its refusals, and noting `busy_detail` then."""

    agent = None

    def __init__(self, world, result=None):
        super().__init__(world, result)
        self.during = []

    async def restart_amp(self, project, values, *, model, override):
        if not self.result.refused:
            self.sound_stops()
        self.during.append(self.agent.busy_detail)
        return await super().restart_amp(project, values, model=model, override=override)


@pytest.mark.parametrize("path, body, alive", [
    ("/amp/restart", {}, False),
    ("/amp/model", {"json": {"model": "Second.nam"}}, True),
])
def test_an_amp_restart_is_silent_while_carla_is_down_and_not_after(root, path, body, alive):
    # The review: THE SOUND STOPS while Carla restarts, said as {"silent": false}.
    world = World(root, alive=alive)
    supervisor = SilentAmp(world)
    agent, world = amp_agent(root, world, supervisor=supervisor)
    supervisor.agent = agent
    pushed = []
    publish = agent.events.publish
    agent.events.publish = lambda what: (pushed.append(agent.busy_detail), publish(what))
    (status, answer), (_, health) = calls(agent, ("POST", path, body), ("GET", "/health", {}))
    assert status == 200, answer
    (during,) = supervisor.during
    assert during["silent"] is True and during["rig"] == agent._restarting_rig(), during
    assert health["agent"]["busy_detail"] is None
    assert any((d or {}).get("silent") for d in pushed) and pushed[-1] in (None, {"silent": False}), pushed


def test_an_amp_restart_refused_before_carla_is_touched_is_not_silent(root):
    refused = AmpRestart(False, "the state file does not name the rig this agent holds", code="no_state")
    assert refused.refused, "a refusal, as the supervisor's are"
    world = World(root, alive=False)
    supervisor = SilentAmp(world, refused)
    agent, world = amp_agent(root, world, supervisor=supervisor)
    supervisor.agent = agent
    [(status, answer)] = calls(agent, ("POST", "/amp/restart", {}))
    assert status == 409, answer
    assert supervisor.during == [{"silent": False}]


def test_a_fallback_refused_before_it_starts_is_still_silent_for_the_rig_it_was_to_bring_back():
    # The sound stopped at the switch's `down`; the fallback is named at once,
    # not only once its own start begins (which a refusal never reaches).
    runner = Watching([Outcome(True, 0, "", ""), Outcome(False, 1, "", "no interface"),
                       (REFUSED, Outcome(False, 1, "", "electric_board cannot be prepared"))])
    agent, fake, world, _ = switch_agent("electric_board", state=NO_AMP, runner=runner)
    runner.agent = agent
    status, body = call(agent, "POST", "/rig/switch", json={"config_name": "electric-delay"})
    assert status == 409, body
    *_, (fallback, busy, detail) = runner.seen
    assert fallback[:2] == ["up", "electric_board"] and silent("electric_board")(detail), (fallback, detail)
    assert agent.busy_detail is None
