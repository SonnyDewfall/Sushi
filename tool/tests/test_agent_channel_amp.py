"""The agent's channel amps (#128 part 4, ADR-0003): GET
/channels/<name>/amp, POST /channels/<name>/amp/parameter, and undo of one,
against a fake Carla per OSC port (`carla_fake.py`).

What these pin is what the agent decides and records for a channel's own
amp: which Carla a value goes to (its engine's path, its port), what it
knows (what it last sent, seeded from the running config's `_amps`), when it
refuses, and what undo puts back. As test_agent_amp.py does for the shared
amp.

NOT shown: any of it against a real Carla. test_amp_channels_e2e.py starts
two real Carlas with their own names and ports; that a value sent here is
applied by one is not shown anywhere.
"""

from __future__ import annotations

import asyncio
import copy

import pytest

pytest.importorskip("aiohttp")
from aiohttp.test_utils import TestClient, TestServer  # noqa: E402

from sushi_rig.agent import Agent, Switching  # noqa: E402
from sushi_rig.amp import PARAMETER_INDEX  # noqa: E402
from sushi_rig.supervisor import Outcome  # noqa: E402

from carla_fake import FakeCarla  # noqa: E402

BY_INDEX = {index: name for name, index in PARAMETER_INDEX.items()}


@pytest.fixture(autouse=True)
def _agents_release_their_pools(monkeypatch):
    made = []
    original = Agent.__init__

    def recording(self, *args, **kwargs):
        original(self, *args, **kwargs)
        made.append(self)

    monkeypatch.setattr(Agent, "__init__", recording)
    yield
    for agent in made:
        agent._executor.shutdown(wait=True, cancel_futures=True)


def calls(agent, *requests):
    async def go():
        out = []
        async with TestClient(TestServer(agent.app())) as client:
            for method, path, kwargs in requests:
                response = await client.request(method, path, **kwargs)
                out.append((response.status, await response.json()))
        return out

    return asyncio.run(go())


def call(agent, method, path, **kwargs):
    return calls(agent, (method, path, kwargs))[0]


def _entry(channel, port, **parameters):
    return {"channel": channel, "plugin": "nam", "model": f"amp/models/{channel}.nam",
            "parameters": parameters, "engine": f"Carla-{channel}", "client": f"NAM-{channel}",
            "osc_port": port}


# Two channels with amps of their own, one dry, as `_prepare_channel_amps` runs them.
CONFIG = {
    "tracks": [{"name": n} for n in ("in1-amp", "in2-amp", "in1-dry", "master")],
    "_amps": [_entry("in1-amp", 22760, **{"Input Lvl": -2.0, "Output Lvl": 6.0}),
              _entry("in2-amp", 22770, **{"Output Lvl": 1.0})],
    "_wiring": {"in1-amp": {"source": "guitar-in"}, "in2-amp": {"source": "line-in-2"},
                "in1-dry": {"source": "guitar-in"}},
}


class World:
    def __init__(self, config=None, children=None, alive=True):
        self.state = {
            "supervisor_pid": 10, "pgid": 10, "config_name": "board", "config": "/run/rigs/board.json",
            "started_at": "2026-12-24T10:00:00+00:00", "amp_model": None, "amp_requested": True,
            "amp_model_requested": None,
            "children": children if children is not None else {"sushi": 11, "amp-in1-amp": 12, "amp-in2-amp": 13},
        }
        self.config = copy.deepcopy(CONFIG if config is None else config)
        self.alive = alive
        self.running = True
        self.carlas: dict[int, FakeCarla] = {}

    def channel_carla(self, port):
        return self.carlas.setdefault(port, FakeCarla()).carla()

    def described(self):
        if not self.running:
            return {"verdict": "absent", "running": False, "message": "No rig is running."}
        return {"verdict": "running", "running": True, "config_name": "board",
                "children": {n: {"pid": p, "alive": self.alive if n.startswith("amp") else True}
                             for n, p in self.state["children"].items()}}

    def switching(self):
        return Switching(read_state=lambda: dict(self.state), read_config=lambda path: copy.deepcopy(self.config),
                         write_state=lambda state: self.state.update(state))


async def _runner(args):
    return Outcome(True, 0, "", "")


def channel_agent(tmp_path, world=None):
    world = world or World()
    agent = Agent(root=tmp_path, describe=world.described, switching=world.switching(),
                  carla=FakeCarla().carla(), channel_carla=world.channel_carla, run=_runner)
    return agent, world


def by_name(answer):
    return {p["name"]: p for p in answer["parameters"]}


def test_a_channel_amp_is_what_up_replayed_into_it_with_its_own_engine_and_port(tmp_path):
    agent, _ = channel_agent(tmp_path)
    status, body = call(agent, "GET", "/channels/in2-amp/amp")
    assert status == 200, body
    assert (body["channel"], body["engine"], body["osc_port"], body["role"]) == (
        "in2-amp", "Carla-in2-amp", 22770, "line-in-2")
    assert body["known"] == "sent" and body["carla"] == {"pid": 13, "alive": True}
    parameters = by_name(body)
    assert (parameters["Output Lvl"]["value"], parameters["Output Lvl"]["source"]) == (1.0, "replayed")
    assert parameters["Input Lvl"]["value"] is None, "a value the rig did not state was never sent"


def test_a_parameter_goes_to_that_channels_carla_on_its_engines_path_and_no_other(tmp_path):
    agent, world = channel_agent(tmp_path)
    status, body = call(agent, "POST", "/channels/in2-amp/amp/parameter", json={"name": "Input Lvl", "value": 30})
    assert status == 200, body
    assert world.carlas[22770].sent == [("/Carla_in2_amp/0/set_parameter_value", [PARAMETER_INDEX["Input Lvl"], 20.0])]
    assert set(world.carlas) == {22770}, "nothing went to another channel's Carla"
    assert (body["op"], body["args"], body["previous"]) == (
        "channel_amp", {"channel": "in2-amp", "name": "Input Lvl", "value": 20.0}, None)
    assert body["clamped"], "the clamp is said"
    _, after = call(agent, "GET", "/channels/in2-amp/amp")
    assert (by_name(after)["Input Lvl"]["value"], by_name(after)["Input Lvl"]["source"]) == (20.0, "sent")


def test_each_channel_keeps_what_was_sent_it_apart_from_the_others(tmp_path):
    agent, world = channel_agent(tmp_path)
    out = calls(agent,
                ("POST", "/channels/in1-amp/amp/parameter", {"json": {"name": "Output Lvl", "value": 2.0}}),
                ("POST", "/channels/in2-amp/amp/parameter", {"json": {"name": "Output Lvl", "value": -3.0}}),
                ("GET", "/channels/in1-amp/amp", {}), ("GET", "/channels/in2-amp/amp", {}))
    assert [s for s, _ in out] == [200] * 4, out
    assert out[0][1]["previous"] == 6.0 and out[1][1]["previous"] == 1.0
    assert by_name(out[2][1])["Output Lvl"]["value"] == 2.0 and by_name(out[3][1])["Output Lvl"]["value"] == -3.0
    assert world.carlas[22760].sent[0][0] == "/Carla_in1_amp/0/set_parameter_value"


@pytest.mark.parametrize("channel, said", [
    ("in1-dry", "behind the rig's shared amp"),
    ("nowhere", "not a channel of the running rig"),
])
def test_a_channel_with_no_amp_of_its_own_is_404_with_why(tmp_path, channel, said):
    config = {**CONFIG, "_amp": {"plugin": "nam", "model": "amp/models/x.nam"}} if channel == "in1-dry" else None
    agent, _ = channel_agent(tmp_path, World(config=config))
    status, body = call(agent, "GET", f"/channels/{channel}/amp")
    assert (status, body["code"]) == (404, "no_channel_amp"), body
    assert said in body["reason"]


def test_a_channel_set_to_no_amp_says_so(tmp_path):
    agent, _ = channel_agent(tmp_path, World(config={**CONFIG, "_amp_dry": ["in1-dry"]}))
    status, body = call(agent, "GET", "/channels/in1-dry/amp")
    assert (status, body["code"]) == (404, "no_channel_amp") and "amp: none" in body["reason"]


def test_a_channel_amp_whose_carla_did_not_start_is_409_no_amp_and_nothing_is_sent(tmp_path):
    world = World(children={"sushi": 11, "amp-in1-amp": 12})
    agent, _ = channel_agent(tmp_path, world)
    status, body = call(agent, "POST", "/channels/in2-amp/amp/parameter", json={"name": "Output Lvl", "value": 0})
    assert (status, body["code"]) == (409, "no_amp"), body
    assert "plays dry" in body["reason"] and world.carlas == {}


def test_a_dead_channel_carla_is_read_but_not_written(tmp_path):
    agent, world = channel_agent(tmp_path, World(alive=False))
    assert call(agent, "GET", "/channels/in1-amp/amp")[0] == 200
    status, body = call(agent, "POST", "/channels/in1-amp/amp/parameter", json={"name": "Output Lvl", "value": 0})
    assert (status, body["code"]) == (502, "carla_down") and world.carlas == {}


def test_a_channel_carla_that_does_not_answer_is_502_and_nothing_is_recorded(tmp_path):
    agent, world = channel_agent(tmp_path)
    world.carlas[22760] = FakeCarla(answering=False)
    status, body = call(agent, "POST", "/channels/in1-amp/amp/parameter", json={"name": "Output Lvl", "value": 0})
    assert (status, body["code"]) == (502, "carla_not_answering") and "22760" in body["reason"]
    assert world.carlas[22760].sent == []
    assert call(agent, "GET", "/live/log")[1]["log"] == []


def test_no_rig_is_409_no_rig(tmp_path):
    agent, world = channel_agent(tmp_path)
    world.running = False
    status, body = call(agent, "GET", "/channels/in1-amp/amp")
    assert (status, body["code"]) == (409, "no_rig")


def test_a_bad_parameter_is_400_before_any_carla(tmp_path):
    agent, world = channel_agent(tmp_path)
    status, _ = call(agent, "POST", "/channels/in1-amp/amp/parameter", json={"name": "Gain", "value": 1})
    assert status == 400 and world.carlas == {}


def test_undo_puts_a_channel_amps_value_back_on_that_channel(tmp_path):
    agent, world = channel_agent(tmp_path)
    _, (status, body) = calls(
        agent, ("POST", "/channels/in1-amp/amp/parameter", {"json": {"name": "Output Lvl", "value": 3.0}}),
        ("POST", "/live/undo", {}))
    assert status == 200, body
    assert body["args"] == {"of": "channel_amp", "channel": "in1-amp", "name": "Output Lvl", "value": 6.0}
    assert body["previous"] == 3.0 and body["undoes"] == 0
    assert [p for _, p in world.carlas[22760].sent] == [[1, 3.0], [1, 6.0]]


def test_undo_of_a_channel_value_never_sent_before_is_stale_and_can_be_skipped(tmp_path):
    agent, _ = channel_agent(tmp_path)
    out = calls(agent, ("POST", "/channels/in2-amp/amp/parameter", {"json": {"name": "Input Lvl", "value": 1.0}}),
                ("POST", "/live/undo", {}), ("POST", "/live/undo", {"json": {"skip": True}}))
    assert (out[1][0], out[1][1]["code"]) == (409, "stale"), out[1]
    assert "channel in2-amp's amp's Input Lvl" in out[1][1]["reason"]
    assert out[2][0] == 200 and out[2][1]["op"] == "stale"


def test_a_new_run_seeds_each_channel_amp_again(tmp_path):
    agent, world = channel_agent(tmp_path)
    call(agent, "POST", "/channels/in1-amp/amp/parameter", json={"name": "Output Lvl", "value": 3.0})
    world.state["started_at"] = "2026-12-24T11:00:00+00:00"  # a restart replayed the config
    _, body = call(agent, "GET", "/channels/in1-amp/amp")
    assert (by_name(body)["Output Lvl"]["value"], by_name(body)["Output Lvl"]["source"]) == (6.0, "replayed")


# --- POST /channels/<name>/amp/restart -------------------------------------------

class _Held:
    ready, stopping = True, False


class FakeSupervisor:
    """What the agent asks of a supervisor for a channel amp's restart."""

    def __init__(self, result=None, world=None):
        from sushi_rig.supervisor import AmpRestart

        self.world = world
        self.held = _Held()
        self.calls = []
        self.result = result or AmpRestart(True, pid=77)
        self.crashed, self.problems = [], []

    async def restart_channel_amp(self, channel, values, **change):
        self.calls.append((channel, values, *([change] if change else [])))
        if change and (self.result.ok or self.result.code == "not_linked") and self.world is not None:
            # As the real one records a model change (`rig.channel_amp_restarted_state`).
            from sushi_rig.rig import channel_amp_restarted_state

            self.world.state = channel_amp_restarted_state(
                self.world.state, channel=channel, child=f"amp-{channel}", model=change["model"],
                override=change["override"], pid=self.result.pid or 0)
        return self.result

    def describe(self, rig=None):
        return {}


def restart_agent(tmp_path, result=None, world=None, models=("in1-amp",)):
    for name in models:
        (tmp_path / "amp" / "models").mkdir(parents=True, exist_ok=True)
        (tmp_path / "amp" / "models" / f"{name}.nam").write_text("{}")
    world = world or World()
    supervisor = FakeSupervisor(result, world)
    agent = Agent(root=tmp_path, describe=world.described, switching=world.switching(),
                  carla=FakeCarla().carla(), channel_carla=world.channel_carla, run=_runner, supervisor=supervisor)
    return agent, world, supervisor


def test_a_dead_channel_amp_is_restarted_alone_with_the_knobs_last_sent(tmp_path, capsys):
    """Its Carla being dead is the point, so `carla_down` is no refusal here;
    nothing goes into Undo's log."""
    agent, world, supervisor = restart_agent(tmp_path, world=World(alive=False))
    (status, body), (_, log) = calls(agent, ("POST", "/channels/in1-amp/amp/restart", {}), ("GET", "/live/log", {}))
    assert status == 200 and body["ok"] and body["pid"] == 77, body
    assert supervisor.calls == [("in1-amp", {"Input Lvl": -2.0, "Output Lvl": 6.0})]
    assert "channel in1-amp's amp plays in1-amp.nam again" in body["message"]
    assert "ITS SOUND STOPS" in capsys.readouterr().err
    assert log["log"] == []


def test_a_channel_amp_restart_is_refused_before_the_supervisor_for_a_missing_model_or_no_amp(tmp_path):
    agent, _, supervisor = restart_agent(tmp_path, models=())
    status, body = call(agent, "POST", "/channels/in1-amp/amp/restart")
    assert (status, body["code"]) == (409, "model_missing"), body
    status, body = call(agent, "POST", "/channels/in1-dry/amp/restart")
    assert (status, body["code"]) == (404, "no_channel_amp"), body
    assert supervisor.calls == []


def test_a_channel_amp_restart_that_fails_is_502_with_what_became_of_the_channel(tmp_path):
    from sushi_rig.supervisor import AmpRestart

    failed = AmpRestart(False, "channel in1-amp's amp did not come back (x): channel in1-amp is playing DRY",
                        restored=False, code="did_not_start")
    agent, _, _ = restart_agent(tmp_path, result=failed)
    status, body = call(agent, "POST", "/channels/in1-amp/amp/restart")
    assert (status, body["code"]) == (502, "did_not_start") and "playing DRY" in body["reason"]


def test_a_channel_amp_restart_needs_a_rig_this_agent_holds(tmp_path):
    agent, _ = channel_agent(tmp_path)
    status, body = call(agent, "POST", "/channels/in1-amp/amp/restart")
    assert (status, body["code"]) == (409, "not_held"), body


# --- POST /channels/<name>/amp/model (#128 part 5) --------------------------------

def model_agent(tmp_path, result=None):
    """A checkout with each channel's own model and a second one to change to."""
    from test_agent_amp import nam

    models = tmp_path / "amp" / "models"
    models.mkdir(parents=True, exist_ok=True)
    for name in ("in1-amp", "in2-amp", "Second"):
        nam(models / f"{name}.nam", name)
    nam(models / "Slow.nam", "Slow", rate=44100)
    world = World()
    agent, world, supervisor = restart_agent(tmp_path, result=result, world=world, models=())
    return agent, world, supervisor


def test_a_channel_amps_model_change_restarts_its_carla_alone_on_a_project_of_its_own(tmp_path, capsys):
    """The new project names the new model under the channel's own plugin
    name, the knobs go as last sent, and the change is the channel's:
    recorded as an override (the rig file names another), logged, and what
    GET then says it plays."""
    agent, world, supervisor = model_agent(tmp_path)
    (status, body), (_, amp), (_, log), (_, other) = calls(
        agent, ("POST", "/channels/in1-amp/amp/model", {"json": {"model": "Second.nam"}}),
        ("GET", "/channels/in1-amp/amp", {}), ("GET", "/live/log", {}), ("GET", "/channels/in2-amp/amp", {}))
    assert status == 200 and body["ok"] and body["changed"], body
    [(channel, values, change)] = supervisor.calls
    assert (channel, values) == ("in1-amp", {"Input Lvl": -2.0, "Output Lvl": 6.0})
    assert f"<Value>{tmp_path / 'amp/models/Second.nam'}</Value>" in change["project"]
    assert "NAM-in1-amp" in change["project"], "its plugin keeps the channel's client name"
    assert (change["model"], change["override"]) == ("amp/models/Second.nam", "Second.nam")
    assert body["op"] == "channel_amp_model" and body["args"] == {"channel": "in1-amp",
                                                                   "model": "amp/models/Second.nam"}
    assert body["previous"] == "amp/models/in1-amp.nam"
    assert "ITS SOUND STOPS" in capsys.readouterr().err
    assert amp["model"]["path"].endswith("amp/models/Second.nam"), amp["model"]
    assert other["model"]["path"].endswith("amp/models/in2-amp.nam"), "the other channel's amp is untouched"
    assert [e["op"] for e in log["log"]] == ["channel_amp_model"]
    assert world.state["channel_amp_models_requested"] == {"in1-amp": "Second.nam"}


def test_a_channel_amps_model_change_is_undone_by_restarting_it_on_the_model_before(tmp_path):
    agent, world, supervisor = model_agent(tmp_path)
    _, (status, body), (_, amp) = calls(
        agent, ("POST", "/channels/in1-amp/amp/model", {"json": {"model": "Second.nam"}}),
        ("POST", "/live/undo", {"json": {}}), ("GET", "/channels/in1-amp/amp", {}))
    assert status == 200 and body["ok"] and body["op"] == "undo", body
    assert body["state"] == {"channel": "in1-amp", "model": "amp/models/in1-amp.nam"}
    _, undo = supervisor.calls
    assert (undo[2]["model"], undo[2]["override"]) == ("amp/models/in1-amp.nam", None), (
        "the rig file's own model again: no override kept")
    assert amp["model"]["path"].endswith("amp/models/in1-amp.nam")
    assert "channel_amp_models_requested" not in world.state


def test_a_channel_amps_model_change_is_refused_before_anything_stops(tmp_path):
    agent, _, supervisor = model_agent(tmp_path)
    answers = calls(
        agent, ("POST", "/channels/in1-amp/amp/model", {"json": {"model": "Slow.nam"}}),
        ("POST", "/channels/in1-amp/amp/model", {"json": {"model": "Missing.nam"}}),
        ("POST", "/channels/in1-dry/amp/model", {"json": {"model": "Second.nam"}}),
        ("POST", "/channels/in1-amp/amp/model", {"json": {"model": "in1-amp.nam"}}))
    assert [(s, b.get("code")) for s, b in answers[:3]] == [(400, "wrong_rate"), (400, None), (404, "no_channel_amp")]
    assert answers[3][0] == 200 and answers[3][1]["changed"] is False, "already plays it"
    assert supervisor.calls == []


def test_a_channel_amps_model_change_that_fails_says_whether_the_previous_came_back(tmp_path):
    from sushi_rig.supervisor import AmpRestart

    back = AmpRestart(False, "channel in1-amp's amp's model was not changed (x): its previous model was brought back",
                      pid=88, restored=True, code="did_not_start")
    agent, _, _ = model_agent(tmp_path, result=back)
    (status, body), (_, log) = calls(
        agent, ("POST", "/channels/in1-amp/amp/model", {"json": {"model": "Second.nam"}}), ("GET", "/live/log", {}))
    assert (status, body["code"], body["restored"]) == (502, "did_not_start", True), body
    assert log["log"] == [], "nothing changed, nothing to undo"


def test_a_channel_amps_chosen_model_rules_a_live_switch_out_as_the_shared_amps_override_does():
    from sushi_rig.agent import state_blockers

    [reason] = state_blockers({"amp_requested": True, "channel_amp_models_requested": {"in1-amp": "Second.nam"}})
    assert reason.code == "amp_override" and "channel in1-amp's amp runs 'Second.nam'" in reason.detail
    assert state_blockers({"amp_requested": True, "channel_amp_models": {"in1-amp": "amp/models/x.nam"}}) == []


def test_a_channel_amps_changes_are_steps_of_the_history_and_a_drag_of_one_knob_is_one():
    from sushi_rig.history import History

    clock = [0.0]
    history = History(clock=lambda: clock[0])
    for index, value in enumerate((1.0, 2.0)):
        history.push_live(index, {"op": "channel_amp", "args": {"channel": "in1-amp", "name": "Output Lvl",
                                                                "value": value}})
    history.push_live(2, {"op": "channel_amp_model", "args": {"channel": "in1-amp", "model": "amp/models/x.nam"}})
    assert [(e["label"], e["indices"]) for e in history.entries] == [
        ("in1-amp amp Output Lvl", [0, 1]), ("in1-amp amp model", [2])]


# --- a take's channel amps (#128 part 5) ----------------------------------------

def test_a_take_carries_each_running_channel_amp_as_last_sent_and_a_dead_one_as_compiled(tmp_path):
    """After a knob moved and a model changed, each running channel amp goes
    to the take as it plays; one whose Carla is gone is said, and the take
    keeps it as compiled."""
    agent, world, _ = model_agent(tmp_path)
    calls(agent, ("POST", "/channels/in1-amp/amp/parameter", {"json": {"name": "Output Lvl", "value": 3.0}}),
          ("POST", "/channels/in1-amp/amp/model", {"json": {"model": "Second.nam"}}))
    amp, said = asyncio.run(agent._take_amp())
    assert amp == {"channels": {
        "in1-amp": {"model": "amp/models/Second.nam", "parameters": {"Input Lvl": -2.0, "Output Lvl": 3.0}},
        "in2-amp": {"model": "amp/models/in2-amp.nam", "parameters": {"Output Lvl": 1.0}}}}
    assert said["saved"] is True and said["channels"]["in1-amp"]["known"]

    world.state["children"].pop("amp-in2-amp")
    amp, said = asyncio.run(agent._take_amp())
    assert set(amp["channels"]) == {"in1-amp"}
    assert said["channels"]["in2-amp"]["saved"] is False and "as the rig was compiled" in said["channels"]["in2-amp"]["why"]


# --- whether each channel amp is wired (#128 part 5) -----------------------------

def wired_agent(tmp_path, said):
    """`said`: {client: what one look at its links answers}. `looked` records
    each look, by client."""
    world = World()
    looked = []

    def links(client):
        looked.append(client)
        return said.get(client)

    agent = Agent(root=tmp_path, describe=world.described, switching=world.switching(),
                  carla=FakeCarla().carla(), channel_carla=world.channel_carla, channel_links=links, run=_runner)
    return agent, world, looked


def test_get_a_channel_amp_says_whether_its_own_links_are_made(tmp_path):
    """As GET /amp's `wiring` for the shared amp: one look at that channel's
    client, kept for the next GET, not each channel's."""
    unwired = {"wired": False, "problems": ["no link guitar:out -> NAM-in2-amp:Input"]}
    agent, _, looked = wired_agent(tmp_path, {"NAM-in1-amp": {"wired": True, "problems": []},
                                              "NAM-in2-amp": unwired})
    (_, first), (_, again), (_, second) = calls(
        agent, ("GET", "/channels/in1-amp/amp", {}), ("GET", "/channels/in1-amp/amp", {}),
        ("GET", "/channels/in2-amp/amp", {}))
    assert first["wiring"] == {"wired": True, "problems": []} and again["wiring"] == first["wiring"]
    assert second["wiring"] == unwired
    assert looked == ["NAM-in1-amp", "NAM-in2-amp"], "one look per Carla run, kept"


def test_a_dead_channel_amp_has_no_wiring_to_look_at(tmp_path):
    agent, world, looked = wired_agent(tmp_path, {})
    world.alive = False
    status, body = call(agent, "GET", "/channels/in1-amp/amp")
    assert status == 200 and body["wiring"] is None and looked == []


def test_health_says_each_channel_amps_wiring_and_drops_its_start_warning_once_a_later_look_finds_it_made(tmp_path):
    """The start's "THE AMP OF CHANNEL in2-amp IS NOT WIRED" was true when
    said; a look taken after it, finding the links made, takes it out of
    /health's warnings, as the shared amp's is. The other's stays."""
    agent, world, _ = wired_agent(tmp_path, {"NAM-in1-amp": {"wired": False, "problems": ["x"]},
                                             "NAM-in2-amp": {"wired": True, "problems": []}})
    started = {**world.described(), "pgid": 10, "started_at": world.state["started_at"]}
    world.described = lambda: started
    agent.describe = world.described
    warnings = ["THE AMP OF CHANNEL in1-amp IS NOT WIRED: rig-amp.qpwgraph has no link",
                "THE AMP OF CHANNEL in2-amp IS NOT WIRED: rig-amp.qpwgraph has no link"]
    agent._start_warnings = (agent_module_warned_run(started), warnings)
    agent._start_warnings_at = agent.clock() - 1
    status, body = call(agent, "GET", "/health")
    assert status == 200, body
    assert body["agent"]["channel_amp_wiring"] == {"in1-amp": {"wired": False, "problems": ["x"]},
                                          "in2-amp": {"wired": True, "problems": []}}
    assert [w for w in body["agent"]["warnings"] if "OF CHANNEL" in w] == warnings[:1]


def agent_module_warned_run(described):
    from sushi_rig.agent import _warned_run

    return _warned_run(described)


class HeldSupervisor(FakeSupervisor):
    """A channel amp's restart that waits on `release`, with `entered` set
    once it is under way."""

    def __init__(self, result=None):
        super().__init__(result)
        self.entered, self.release = asyncio.Event(), asyncio.Event()

    async def restart_channel_amp(self, channel, values):
        self.calls.append((channel, values))
        self.entered.set()
        await self.release.wait()
        return self.result


@pytest.mark.parametrize("method, path, body", [
    ("POST", "/channels/in2-amp/amp/restart", None),
    ("POST", "/channels/in1-amp/amp/parameter", {"name": "Output Lvl", "value": 0.0}),
    ("POST", "/channels/in2-amp/amp/parameter", {"name": "Output Lvl", "value": 0.0}),
    ("POST", "/rig/switch", {"config_name": "other"}),
])
def test_while_a_channel_amp_restarts_another_restart_a_knob_or_a_switch_is_busy(tmp_path, method, path, body):
    """#128 part 4's review, L2: the restart holds the agent's lifecycle
    (`busy` `amp_restart`), so nothing else reaches a Carla, or the rig,
    until it is done; refused, not queued behind it."""
    for name in ("in1-amp",):
        (tmp_path / "amp" / "models").mkdir(parents=True, exist_ok=True)
        (tmp_path / "amp" / "models" / f"{name}.nam").write_text("{}")
    world = World()
    supervisor = HeldSupervisor()
    agent = Agent(root=tmp_path, describe=world.described, switching=world.switching(),
                  carla=FakeCarla().carla(), channel_carla=world.channel_carla, run=_runner, supervisor=supervisor)

    async def go():
        async with TestClient(TestServer(agent.app())) as client:
            restart = asyncio.ensure_future(client.post("/channels/in1-amp/amp/restart"))
            await asyncio.wait_for(supervisor.entered.wait(), 10)
            try:
                # A deadline: a request that queued behind the restart, not
                # refused, would wait on its lock for ever.
                response = await asyncio.wait_for(
                    client.request(method, path, **({"json": body} if body is not None else {})), 5)
                during = (response.status, await response.json())
            except asyncio.TimeoutError:
                during = (None, {"code": "queued behind the restart, not refused"})
            supervisor.release.set()
            done = await restart
            return during, (done.status, await done.json())

    (status, said), (done, _) = asyncio.run(go())
    assert (status, said.get("code")) == (409, "busy"), said
    assert done == 200
    assert supervisor.calls == [("in1-amp", {"Input Lvl": -2.0, "Output Lvl": 6.0})], "nothing else was restarted"
    assert world.carlas == {}, "no knob reached a Carla"
    assert call(agent, "GET", "/live/log")[1]["log"] == []


def test_a_channel_amp_send_that_fails_is_502_nothing_recorded_and_the_next_send_asks_again(tmp_path):
    """L2: a send that raises OSError is said as Carla not answering, the
    value not taken as sent, and the probe forgotten, so the next write asks
    the port whether it answers before it sends."""
    agent, world = channel_agent(tmp_path)
    carla = world.carlas[22760] = FakeCarla()
    assert call(agent, "POST", "/channels/in1-amp/amp/parameter", json={"name": "Output Lvl", "value": 1.0})[0] == 200
    asked, forgotten = carla.asked, carla.forgotten
    carla.fail = ConnectionRefusedError(111, "Connection refused")
    status, body = call(agent, "POST", "/channels/in1-amp/amp/parameter", json={"name": "Output Lvl", "value": 2.0})
    assert (status, body["code"]) == (502, "carla_not_answering"), body
    assert "sending Output Lvl to channel in1-amp's Carla failed: ConnectionRefusedError" in body["reason"]
    assert carla.forgotten == forgotten + 1, "the connection is let go"
    _, view = call(agent, "GET", "/channels/in1-amp/amp")
    assert (by_name(view)["Output Lvl"]["value"], by_name(view)["Output Lvl"]["source"]) == (1.0, "sent")
    assert [e["args"]["value"] for e in call(agent, "GET", "/live/log")[1]["log"]] == [1.0]
    carla.fail = None
    assert call(agent, "POST", "/channels/in1-amp/amp/parameter", json={"name": "Output Lvl", "value": 3.0})[0] == 200
    assert carla.asked == asked + 1, "asked again whether it answers"


# --- the page's one Undo (#128 part 4's review, M1) -----------------------------

def test_a_channel_amps_knob_is_a_step_of_the_history_and_a_drag_of_one_knob_is_one():
    from sushi_rig.history import History

    clock = [0.0]
    history = History(clock=lambda: clock[0])
    pushed = [("in1-amp", "Output Lvl", 1.0), ("in1-amp", "Output Lvl", 2.0),
              ("in2-amp", "Output Lvl", 2.0), ("in2-amp", "Input Lvl", 2.0)]
    for index, (channel, name, value) in enumerate(pushed):
        history.push_live(index, {"op": "channel_amp", "args": {"channel": channel, "name": name, "value": value}})
    assert [(e["label"], e["indices"]) for e in history.entries] == [
        ("in1-amp amp Output Lvl", [0, 1]), ("in2-amp amp Output Lvl", [2]), ("in2-amp amp Input Lvl", [3])]


def test_get_undo_offers_a_channel_amps_knob_and_post_undo_puts_it_back(tmp_path):
    agent, world = channel_agent(tmp_path)
    out = calls(agent, ("POST", "/channels/in1-amp/amp/parameter", {"json": {"name": "Output Lvl", "value": 3.0}}),
                ("GET", "/undo", {}), ("POST", "/undo", {}), ("GET", "/undo", {}))
    assert [s for s, _ in out] == [200] * 4, out
    assert out[1][1]["next"]["label"] == "in1-amp amp Output Lvl", out[1][1]
    assert out[2][1]["said"] == "Undone: in1-amp amp Output Lvl", out[2][1]
    assert [p for _, p in world.carlas[22760].sent] == [[1, 3.0], [1, 6.0]]
    assert out[3][1]["next"] is None, "nothing is left to undo"


SHARED_TOO = {**CONFIG, "_amp": {"plugin": "nam", "model": "amp/models/x.nam", "parameters": {"Output Lvl": 0.0}}}


def test_a_live_step_before_a_channel_amps_knob_is_not_given_up_on_as_too_old(tmp_path):
    """The review's case: a change of the shared amp, then a channel amp's
    knob. With the knob no step, the page's Undo offered the shared amp's
    change, found the live log's newest was not it, and said too old."""
    world = World(config=SHARED_TOO, children={"sushi": 11, "amp": 14, "amp-in1-amp": 12, "amp-in2-amp": 13})
    shared = FakeCarla()
    agent = Agent(root=tmp_path, describe=world.described, switching=world.switching(),
                  carla=shared.carla(), channel_carla=world.channel_carla, run=_runner)
    out = calls(agent, ("POST", "/amp/parameter", {"json": {"name": "Output Lvl", "value": -4.0}}),
                ("POST", "/channels/in1-amp/amp/parameter", {"json": {"name": "Output Lvl", "value": 3.0}}),
                ("POST", "/undo", {}), ("GET", "/undo", {}), ("POST", "/undo", {}))
    assert [s for s, _ in out] == [200] * 5, out
    assert out[2][1]["said"] == "Undone: in1-amp amp Output Lvl"
    assert out[3][1]["next"]["label"] == "amp Output Lvl", "the shared amp's change is still offered"
    assert out[4][1]["said"] == "Undone: amp Output Lvl", out[4][1]
    assert [p for _, p in world.carlas[22760].sent] == [[1, 3.0], [1, 6.0]]
    assert [p for _, p in shared.sent] == [[1, -4.0], [1, 0.0]]


def test_a_refusal_for_unsaved_changes_names_a_channel_amps_knob_in_words():
    from sushi_rig.agent import describe_change

    said = describe_change({"op": "channel_amp", "args": {"channel": "in1-amp", "name": "Output Lvl", "value": 1.0}})
    assert said == "channel in1-amp's amp Output Lvl"
