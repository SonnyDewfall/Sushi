"""The agent's amp: GET /amp, GET /amp/models, POST /amp/parameter and
/amp/model, and undo of each, against a fake Carla (`carla_fake.py`).

What these pin is what the agent decides and records: what it knows of the
amp (what it last sent, never what Carla holds), when it refuses, what it
logs and what undo puts back. Carla is `FakeCarla` (in memory) or `OscCarla`
(a real UDP and TCP listener, reached by the agent's own sender). The model
change is shown here against a stand-in supervisor, for what the agent does
around it; the Carla-only restart itself, with real processes in a held
group, is in test_supervisor.py.

NOT shown: any of it against a real Carla. Whether Carla applies a value,
how long a restart silences the amp, and what Carla makes of a TCP
connection opened and closed per send are all unverified.
"""

from __future__ import annotations

import asyncio
import copy
import json
from pathlib import Path

import pytest

pytest.importorskip("aiohttp")
from aiohttp.test_utils import TestClient, TestServer  # noqa: E402

from sushi_rig import amp_live  # noqa: E402
from sushi_rig.agent import MODEL_NAME, Agent, Switching  # noqa: E402
from sushi_rig.rig import startup_exit_problem  # noqa: E402
from sushi_rig.supervisor import AmpRestart, Outcome  # noqa: E402

from carla_fake import FakeCarla, OscCarla  # noqa: E402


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


def call(agent, method, path, **kwargs):
    async def go():
        async with TestClient(TestServer(agent.app())) as client:
            response = await client.request(method, path, **kwargs)
            return response.status, await response.json()

    return asyncio.run(go())


def calls(agent, *requests):
    """Several requests against one served agent, in order, as (status, json)."""
    async def go():
        out = []
        async with TestClient(TestServer(agent.app())) as client:
            for method, path, kwargs in requests:
                response = await client.request(method, path, **kwargs)
                out.append((response.status, await response.json()))
        return out

    return asyncio.run(go())


def nam(path: Path, name: str, rate=48000, tiers=1):
    """A `.nam` as describe_model reads one: invented, with no real weights."""
    layer = {"channels": 8}
    if tiers > 1:
        model = {"architecture": "SlimmableContainer", "config": {"submodels": [
            {"model": {"architecture": "WaveNet", "config": {"layers": [layer]}, "weights": [0.0] * (4 * (i + 1))}}
            for i in range(tiers)]}}
    else:
        model = {"architecture": "WaveNet", "config": {"layers": [layer]}, "weights": [0.0] * 4}
    if rate is not None:
        model["sample_rate"] = rate
    model["metadata"] = {"name": name, "gear_make": "Test", "gear_type": "amp"}
    path.write_text(json.dumps(model))
    return path


@pytest.fixture
def root(tmp_path):
    """A checkout with three models: two at the rig's rate, one not."""
    models = tmp_path / "amp" / "models"
    models.mkdir(parents=True)
    nam(models / "First.nam", "First", tiers=2)
    nam(models / "Second.nam", "Second")
    nam(models / "Slow.nam", "Slow", rate=44100)
    (models / "Broken.nam").write_text("not json")
    return tmp_path


CONFIG = {"tracks": [], "_amp": {"plugin": "nam", "model": "amp/models/First.nam",
                                 "parameters": {"Input Lvl": -2.0, "Output Lvl": 6.0}}}


class World:
    """The state file, the running config, `describe_rig`'s answer and Carla."""

    def __init__(self, root, amp=True, alive=True, config=None):
        self.root = root
        self.state = {
            "supervisor_pid": 10, "pgid": 10, "config_name": "board",
            "config": "/run/rigs/board.json", "started_at": "2026-11-02T10:00:00+00:00",
            "amp_model": "amp/models/First.nam" if amp else None, "amp_requested": True,
            "amp_model_requested": None, "children": {"sushi": 11, **({"amp": 12} if amp else {})},
        }
        self.config = copy.deepcopy(CONFIG if config is None else config)
        self.running = True
        self.alive = alive
        self.carla = FakeCarla()

    def described(self):
        if not self.running:
            return {"verdict": "absent", "running": False, "message": "No rig is running."}
        return {"verdict": "running", "running": True, "config_name": "board",
                "children": {n: {"pid": p, "alive": self.alive if n == "amp" else True}
                             for n, p in self.state["children"].items()},
                "message": "board, up 2m"}

    def switching(self):
        return Switching(read_state=lambda: dict(self.state), read_config=lambda path: copy.deepcopy(self.config),
                         write_state=lambda state: self.state.update(state))


def amp_agent(root, world=None, supervisor=None, **kwargs):
    world = world or World(root)
    extra = {"supervisor": supervisor} if supervisor is not None else {}
    agent = Agent(root=root, describe=world.described, switching=world.switching(),
                  carla=world.carla.carla(), run=_runner, **extra, **kwargs)
    return agent, world


async def _runner(args):
    return Outcome(True, 0, "", "")


class Clock:
    """The agent's clock, moved by hand."""

    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def by_name(answer):
    return {p["name"]: p for p in answer["parameters"]}


# --------------------------------------------------------------------------- #
# GET /amp: what the agent last sent, and saying so
# --------------------------------------------------------------------------- #

def test_the_amp_is_what_up_replayed_until_something_is_sent_and_says_it_is_not_carlas(root):
    agent, world = amp_agent(root)
    status, body = call(agent, "GET", "/amp")
    assert status == 200, body
    assert body["known"] == "sent" and "not what Carla holds" in body["known_note"]
    params = by_name(body)
    assert list(params) == ["Input Lvl", "Output Lvl", "Quality"], "Carla's order"
    assert params["Input Lvl"] == {"name": "Input Lvl", "value": -2.0, "min": -20.0, "max": 20.0, "unit": "dB",
                                   "panel": True, "source": "replayed"}
    assert params["Output Lvl"]["value"] == 6.0 and params["Output Lvl"]["panel"] is True
    assert params["Quality"]["value"] is None and params["Quality"]["source"] is None, \
        "unstated, so never sent: unknown, not a guessed default"
    assert params["Quality"]["panel"] is False and params["Quality"]["unit"] is None
    model = body["model"]
    assert model["stored"] == "amp/models/First.nam" and model["path"] == str(root / "amp/models/First.nam")
    assert model["name"] == "First" and model["sample_rate"] == 48000 and model["tiers"] == 2
    assert model["description"].startswith("First  (") and "matches the rig" in model["description"]
    assert body["carla"] == {"pid": 12, "alive": True} and body["held"] is False
    assert world.carla.sent == [], "a read sends nothing"


def test_a_config_value_up_would_not_send_is_not_claimed_as_sent(root):
    config = {"_amp": {"plugin": "nam", "model": "amp/models/First.nam",
                       "parameters": {"Input Lvl": "loud", "Output Lvl": 99.0, "Gain": 1.0}}}
    agent, world = amp_agent(root, World(root, config=config))
    params = by_name(call(agent, "GET", "/amp")[1])
    assert params["Input Lvl"]["value"] is None, "replay refuses it, so it was not sent"
    assert params["Output Lvl"]["value"] == 20.0, "replay clamps, so this is what was sent"


@pytest.mark.parametrize("change, status, code, said", [
    (lambda w: setattr(w, "running", False), 409, "no_rig", "no rig is running"),
    (lambda w: (w.state["children"].pop("amp"), w.state.update(amp_requested=False)), 409, "no_amp", "--no-amp"),
    (lambda w: (w.state["children"].pop("amp"), w.state.update(amp_model=None), w.config.pop("_amp")),
     409, "no_amp", "no _amp"),
    # Review of #329: no model recorded and an `_amp` in the config is a
    # model missing at the start (B1), which started the rig dry.
    (lambda w: (w.state["children"].pop("amp"), w.state.update(amp_model=None)), 409, "no_amp",
     "its model (amp/models/First.nam) could not be found when it started"),
    (lambda w: w.state["children"].pop("amp"), 409, "no_amp", "Carla did not start"),
])
def test_no_amp_to_read_is_refused_with_the_reason(root, change, status, code, said):
    world = World(root)
    change(world)
    agent, _ = amp_agent(root, world)
    got, body = call(agent, "GET", "/amp")
    assert (got, body["code"]) == (status, code) and said in body["reason"]


def test_a_carla_that_died_is_shown_and_not_written_to(root):
    agent, world = amp_agent(root, World(root, alive=False))
    status, body = call(agent, "GET", "/amp")
    assert status == 200 and body["carla"]["alive"] is False
    status, body = call(agent, "POST", "/amp/parameter", json={"name": "Output Lvl", "value": 1.0})
    assert (status, body["code"]) == (502, "carla_down") and "/rig/restart" in body["reason"]
    assert "POST /amp/restart" in body["reason"], "review of #329: Carla alone comes back so"
    assert world.carla.sent == []


# --------------------------------------------------------------------------- #
# The amp back on, and whether it is wired (#246)
# --------------------------------------------------------------------------- #

def test_a_rig_started_with_no_amp_whose_config_has_one_offers_the_amp_on(root):
    """A run started with --no-amp kept it through every restart and switch
    of that rig, and the page could not turn it back on. GET /amp's 409
    `no_amp` says `amp_on` when the running config has an amp: `POST
    /rig/restart {"amp": true}` brings it, for the rig `rig` names."""
    world = World(root)
    world.state["children"].pop("amp")
    world.state.update(amp_requested=False, rig="config/rigs/board.yaml")
    agent, _ = amp_agent(root, world)
    status, body = call(agent, "GET", "/amp")
    assert (status, body["code"]) == (409, "no_amp") and "--no-amp" in body["reason"]
    assert body["amp_on"] is True and body["rig"] == "board"


@pytest.mark.parametrize("change", [
    lambda w: w.state.update(amp_requested=True),        # Carla did not start: the amp was asked for
    lambda w: w.config.pop("_amp"),                      # the rig has no amp to bring
])
def test_amp_on_is_offered_only_for_a_rig_run_with_none_that_has_one(root, change):
    world = World(root)
    world.state["children"].pop("amp")
    world.state["amp_requested"] = False
    change(world)
    agent, _ = amp_agent(root, world)
    status, body = call(agent, "GET", "/amp")
    assert (status, body["code"]) == (409, "no_amp") and body["amp_on"] is False


def test_the_restart_route_turns_the_amp_on_when_asked():
    from sushi_rig.agent import lifecycle_arguments

    assert lifecycle_arguments("restart", {"amp": True}) == ["restart", "--amp"]
    assert lifecycle_arguments("restart", {"amp": False}) == ["restart"]
    with pytest.raises(Exception, match="'amp' must be true or false"):
        lifecycle_arguments("restart", {"amp": "on"})
    asked = []

    async def runner(args):
        asked.append(list(args))
        return Outcome(True, 0, "", "")

    agent = Agent(describe=lambda: {"running": True, "children": {}}, run=runner,
                  switching=Switching(read_state=lambda: {}), carla=FakeCarla().carla())
    status, body = call(agent, "POST", "/rig/restart", json={"amp": True, "discard": True})
    assert status == 200, body
    assert asked == [["restart", "--amp"]]


def test_an_amp_whose_links_are_not_made_is_said_by_get_amp_and_health(root):
    """Carla runs, and the link from the guitar into NAM, or from NAM into
    Sushi, is not made: the guitar goes in dry and the amp looked healthy.
    GET /amp and /health say `wiring` (`wired` False, and what is missing),
    one look per Carla run and `WIRING_EVERY`."""
    clock = Clock()
    world = World(root)
    world.carla.wiring = amp_live.wiring_said(["not linked: iface:capture_AUX0 -> NAM:Input"])
    agent, _ = amp_agent(root, world, clock=clock)
    body = call(agent, "GET", "/amp")[1]
    assert body["wiring"] == {"wired": False, "problems": ["not linked: iface:capture_AUX0 -> NAM:Input"]}
    health = call(agent, "GET", "/health")[1]
    assert health["agent"]["amp_wiring"] == body["wiring"]
    assert world.carla.looked == 1, "looked at once, for both"
    clock.now += amp_live.WIRING_EVERY
    world.carla.wiring = amp_live.wiring_said([])
    assert call(agent, "GET", "/amp")[1]["wiring"] == {"wired": True, "problems": []}
    assert world.carla.looked == 2


def test_one_look_at_a_time_is_shared_and_health_answers_the_last_without_waiting(root):
    """#246's review: once a look was old, every poll of /health and GET /amp
    started its own `pw-dump` and `pw-link -l` and waited on them. A look in
    flight is shared, and /health answers the last look of the Carla run
    while a new one runs behind it."""
    import threading

    clock = Clock()
    world = World(root)
    world.carla.wiring = amp_live.wiring_said(["not linked: a -> NAM:Input"])
    agent, _ = amp_agent(root, world, clock=clock)
    described = world.described()
    gate = threading.Event()
    looks = []

    def slow():
        looks.append(1)
        gate.wait(5)
        return world.carla.wiring

    agent.carla = amp_live.Carla(answering=lambda: True, send=lambda a, p: None, links=slow)

    async def go():
        first = asyncio.ensure_future(agent._amp_wiring(described))
        second = asyncio.ensure_future(agent._amp_wiring(described))
        await asyncio.sleep(0.05)
        gate.set()
        got = await asyncio.gather(first, second)
        assert len(looks) == 1, "two callers, one look"
        gate.clear()
        clock.now += amp_live.WIRING_EVERY
        world.carla.wiring = amp_live.wiring_said([])
        health = await agent._amp_wiring(described, wait=False)
        assert health == got[0], "the last look, at once, while the new one runs"
        assert not agent._amp_wiring_look[1].done(), "a new look is under way behind it"
        await asyncio.sleep(0.05)
        assert len(looks) == 2
        gate.set()
        await agent._amp_wiring_look[1]
        return got, await agent._amp_wiring(described, wait=False)

    got, later = asyncio.run(go())
    assert got[0] == got[1] == {"wired": False, "problems": ["not linked: a -> NAM:Input"]}
    assert later == {"wired": True, "problems": []} and len(looks) == 2


def test_a_dead_carla_or_no_amp_is_not_looked_at_for_links(root):
    world = World(root, alive=False)
    world.carla.wiring = amp_live.wiring_said(["x"])
    agent, _ = amp_agent(root, world)
    assert call(agent, "GET", "/amp")[1]["wiring"] is None
    assert call(agent, "GET", "/health")[1]["agent"]["amp_wiring"] is None
    assert world.carla.looked == 0


def test_a_model_that_cannot_be_read_is_said_in_the_answer(root):
    world = World(root)
    world.state["amp_model"] = "amp/models/Gone.nam"
    agent, _ = amp_agent(root, world)
    body = call(agent, "GET", "/amp")[1]
    assert body["model"]["stored"] == "amp/models/Gone.nam" and body["model"]["description"] is None
    assert "amp model not found" in body["model"]["problem"]


def test_the_amp_is_read_again_for_each_run_of_the_rig(root):
    """A restart replays the config: what was sent before it is gone."""
    agent, world = amp_agent(root)
    first, second = calls(agent, ("POST", "/amp/parameter", {"json": {"name": "Output Lvl", "value": 1.0}}),
                          ("GET", "/amp", {}))
    assert by_name(second[1])["Output Lvl"] == {**by_name(second[1])["Output Lvl"], "value": 1.0, "source": "sent"}
    world.state["started_at"] = "2026-11-02T11:00:00+00:00"
    assert by_name(call(agent, "GET", "/amp")[1])["Output Lvl"]["value"] == 6.0


# --------------------------------------------------------------------------- #
# GET /amp/models
# --------------------------------------------------------------------------- #

def test_the_models_are_listed_with_their_rate_and_the_ones_at_another_refused(root):
    agent, world = amp_agent(root)
    status, body = call(agent, "GET", "/amp/models")
    assert status == 200 and body["rate"] == 48000
    models = {m["model"]: m for m in body["models"]}
    assert list(models) == ["Broken.nam", "First.nam", "Second.nam", "Slow.nam"]
    assert models["First.nam"]["usable"] and models["First.nam"]["playing"] and models["First.nam"]["tiers"] == 2
    assert models["Second.nam"]["usable"] and not models["Second.nam"]["playing"]
    assert not models["Slow.nam"]["usable"] and "44100 Hz" in models["Slow.nam"]["why"]
    assert not models["Broken.nam"]["usable"] and "not valid JSON" in models["Broken.nam"]["why"]


def test_a_model_with_no_rate_is_listed_usable_and_warned_of_as_doctor_does(root):
    nam(root / "amp" / "models" / "Old.nam", "Old", rate=None)
    agent, _ = amp_agent(root)
    old = next(m for m in call(agent, "GET", "/amp/models")[1]["models"] if m["model"] == "Old.nam")
    assert old["usable"] and "declares no sample rate" in old["warning"]


def test_a_model_is_read_once_until_its_file_changes(root):
    shelf = amp_live.ModelShelf()
    seen = []
    shelf.describe = lambda path: seen.append(path) or {"name": "x"}
    path = root / "amp" / "models" / "Second.nam"
    shelf.read(path), shelf.read(path)
    assert len(seen) == 1
    nam(path, "Second again", tiers=3)
    shelf.read(path)
    assert len(seen) == 2


# --------------------------------------------------------------------------- #
# POST /amp/parameter
# --------------------------------------------------------------------------- #

def test_a_parameter_is_sent_to_carla_logged_and_remembered(root):
    agent, world = amp_agent(root)
    status, body = call(agent, "POST", "/amp/parameter", json={"name": "Output Lvl", "value": 3.5})
    assert status == 200, body
    assert world.carla.sent == [("/Carla/0/set_parameter_value", [1, 3.5])]
    assert world.carla.asked == 1, "Carla was asked whether it answers first"
    assert (body["op"], body["args"], body["previous"], body["clamped"]) == (
        "amp", {"name": "Output Lvl", "value": 3.5}, 6.0, None)
    (entry,) = call(agent, "GET", "/live/log")[1]["log"]
    assert entry["op"] == "amp" and entry["previous"] == 6.0


def test_a_value_out_of_range_is_clamped_and_said(root):
    agent, world = amp_agent(root)
    status, body = call(agent, "POST", "/amp/parameter", json={"name": "Input Lvl", "value": 35})
    assert status == 200
    assert world.carla.values() == {"Input Lvl": 20.0}
    assert body["asked"] == 35 and body["args"]["value"] == 20.0
    assert body["clamped"] == "Input Lvl 35 is outside -20 to 20 dB, so 20 was sent"


@pytest.mark.parametrize("payload, said", [
    ({"name": "Gain", "value": 1}, "one of the amp's parameters"),
    ({"name": "Output Lvl"}, "'value' is required"),
    ({"name": "Output Lvl", "value": "loud"}, "must be a number"),
    ({"name": "Output Lvl", "value": True}, "must be a number"),
    ({"name": "Output Lvl", "value": None}, "must be a number"),
    (["Output Lvl", 1], "JSON object"),
])
def test_a_request_that_is_not_a_parameter_and_a_number_is_refused_before_carla(root, payload, said):
    agent, world = amp_agent(root)
    status, body = call(agent, "POST", "/amp/parameter", json=payload)
    assert status == 400 and said in body["reason"]
    assert world.carla.sent == [] and world.carla.asked == 0


def test_nan_is_refused_not_clamped_to_the_loudest_setting(root):
    agent, world = amp_agent(root)
    status, body = call(agent, "POST", "/amp/parameter", data='{"name": "Output Lvl", "value": NaN}',
                        headers={"content-type": "application/json"})
    assert status == 400 and world.carla.sent == []


def test_a_carla_that_does_not_answer_is_502_and_nothing_is_recorded(root):
    agent, world = amp_agent(root)
    world.carla.answering = False
    (sent, read, log, health) = calls(
        agent, ("POST", "/amp/parameter", {"json": {"name": "Output Lvl", "value": 3.0}}),
        ("GET", "/amp", {}), ("GET", "/live/log", {}), ("GET", "/health", {}))
    assert (sent[0], sent[1]["code"]) == (502, "carla_not_answering")
    assert "Carla is not answering" in sent[1]["reason"] and world.carla.sent == []
    assert by_name(read[1])["Output Lvl"]["value"] == 6.0, "still what was last sent"
    assert log[1]["log"] == []
    assert "Carla is not answering" in health[1]["agent"]["last_error"]["message"]


def test_a_send_that_fails_is_502_and_not_recorded(root):
    agent, world = amp_agent(root)
    world.carla.fail = OSError("network is unreachable")
    status, body = call(agent, "POST", "/amp/parameter", json={"name": "Output Lvl", "value": 3.0})
    assert status == 502 and "network is unreachable" in body["reason"]
    assert call(agent, "GET", "/live/log")[1]["log"] == []


def test_a_parameter_is_refused_while_a_lifecycle_command_runs(root):
    agent, world = amp_agent(root)

    async def go():
        async with TestClient(TestServer(agent.app())) as client:
            async with agent._lock:
                agent.busy = "up"
                response = await client.post("/amp/parameter", json={"name": "Output Lvl", "value": 3.0})
                return response.status, await response.json()

    status, body = asyncio.run(go())
    assert (status, body["code"]) == (409, "busy") and world.carla.sent == []


def test_the_agents_own_sender_reaches_a_real_osc_port(root):
    """`Carla.at`, the agent's default, against a UDP and TCP listener: the
    message that arrives is Carla's address with the index and the value,
    and once the TCP side is gone the agent says Carla is not answering."""
    with OscCarla() as carla:
        world = World(root)
        clock = Clock()
        agent = Agent(root=root, describe=world.described, switching=world.switching(), run=_runner,
                      carla=amp_live.Carla.at(port=carla.port), clock=clock)
        status, body = call(agent, "POST", "/amp/parameter", json={"name": "Output Lvl", "value": -3.5})
        assert status == 200, body
        assert carla.got.wait(2)
        assert carla.received == [("/Carla/0/set_parameter_value", [1, -3.5])]
        assert carla.connected.wait(2), "asked over TCP whether Carla answers"
        carla.stop_answering()
        clock.now += amp_live.PROBE_EVERY  # the next send asks again
        status, body = call(agent, "POST", "/amp/parameter", json={"name": "Output Lvl", "value": 0.0})
        assert (status, body["code"]) == (502, "carla_not_answering")


# --------------------------------------------------------------------------- #
# Undo of a parameter
# --------------------------------------------------------------------------- #

def test_undo_puts_back_what_was_last_sent_before_the_change(root):
    agent, world = amp_agent(root)
    _, undone = calls(agent, ("POST", "/amp/parameter", {"json": {"name": "Output Lvl", "value": 3.0}}),
                      ("POST", "/live/undo", {}))
    status, body = undone
    assert status == 200, body
    assert body["op"] == "undo" and body["undoes"] == 0
    assert body["args"] == {"of": "amp", "name": "Output Lvl", "value": 6.0} and body["previous"] == 3.0
    assert body["state"] == {"name": "Output Lvl", "value": 6.0}
    assert world.carla.values() == {"Output Lvl": 6.0}
    status, again = call(agent, "POST", "/live/undo")
    assert (status, again["code"]) == (409, "nothing_to_undo")


def test_undo_of_a_value_never_sent_before_is_stale_and_can_be_skipped(root):
    agent, world = amp_agent(root)
    _, undo, skip, after = calls(
        agent, ("POST", "/amp/parameter", {"json": {"name": "Quality", "value": 0.0}}),
        ("POST", "/live/undo", {}), ("POST", "/live/undo", {"json": {"skip": True}}), ("POST", "/live/undo", {}))
    assert (undo[0], undo[1]["code"]) == (409, "stale") and "nothing had been sent" in undo[1]["reason"]
    assert '{"skip": true}' in undo[1]["reason"]
    assert skip[0] == 200 and skip[1]["op"] == "stale" and skip[1]["skipped"]["op"] == "amp"
    assert after[1]["code"] == "nothing_to_undo"
    assert world.carla.values() == {"Quality": 0.0}, "nothing was sent by the refusal or the skip"


def test_undo_compares_with_what_was_last_sent_and_refuses_a_value_changed_since(root):
    """A restart replays the config, so what the change sent is no longer
    what was last sent: stale."""
    agent, world = amp_agent(root)
    call(agent, "POST", "/amp/parameter", json={"name": "Output Lvl", "value": 3.0})
    world.state["started_at"] = "2026-11-02T11:00:00+00:00"
    status, body = call(agent, "POST", "/live/undo")
    assert (status, body["code"]) == (409, "stale") and "no longer as the change left it" in body["reason"]


def test_a_skip_of_an_amp_change_that_can_be_undone_is_refused(root):
    agent, world = amp_agent(root)
    _, skip = calls(agent, ("POST", "/amp/parameter", {"json": {"name": "Output Lvl", "value": 3.0}}),
                    ("POST", "/live/undo", {"json": {"skip": True}}))
    assert (skip[0], skip[1]["code"]) == (409, "not_stale")


def test_an_undo_carla_does_not_answer_is_502_and_the_entry_stays(root):
    clock = Clock()
    agent, world = amp_agent(root, clock=clock)
    call(agent, "POST", "/amp/parameter", json={"name": "Output Lvl", "value": 3.0})
    world.carla.answering = False
    clock.now += amp_live.PROBE_EVERY
    status, body = call(agent, "POST", "/live/undo")
    assert (status, body["code"]) == (502, "carla_not_answering")
    world.carla.answering = True
    assert call(agent, "POST", "/live/undo")[0] == 200


@pytest.mark.parametrize("entry, now, stale", [
    ({"op": "amp", "args": {"name": "Output Lvl", "value": 3.0}, "previous": 6.0}, {"Output Lvl": 3.0}, False),
    ({"op": "amp", "args": {"name": "Output Lvl", "value": 3.0}, "previous": 6.0}, {"Output Lvl": 2.0}, True),
    ({"op": "amp", "args": {"name": "Output Lvl", "value": 3.0}, "previous": 6.0}, {}, True),
    ({"op": "amp", "args": {"name": "Output Lvl", "value": 3.0}, "previous": None}, {"Output Lvl": 3.0}, True),
    ({"op": "amp_model", "args": {"model": "amp/models/Second.nam"}, "previous": "amp/models/First.nam"},
     "amp/models/Second.nam", False),
    ({"op": "amp_model", "args": {"model": "amp/models/Second.nam"}, "previous": "amp/models/First.nam"},
     "amp/models/First.nam", True),
])
def test_an_amp_entry_is_undone_only_where_the_last_sent_is_what_it_left(root, entry, now, stale):
    if isinstance(now, dict):
        amp = amp_live.AmpState((), "amp/models/First.nam", dict(now))
    else:
        amp = amp_live.AmpState((), now, {})
    if stale:
        with pytest.raises(amp_live.AmpRefused) as refused:
            amp_live.undo_check(entry, amp, root)
        assert refused.value.code == "stale"
    else:
        amp_live.undo_check(entry, amp, root)


def test_the_page_offers_amp_undo_in_the_same_log_as_sushis(root):
    """One log: an amp change and a Sushi change are undone newest first."""
    from sushi_rig.agent import pick_undo

    log = [{"op": "parameter", "args": {}, "previous": 0.1},
           {"op": "amp", "args": {"name": "Output Lvl", "value": 3.0}, "previous": 6.0}]
    assert pick_undo(log, 0) == (1, log[1])


# --------------------------------------------------------------------------- #
# POST /amp/model, against a stand-in supervisor
# --------------------------------------------------------------------------- #

class Held:
    ready, stopping = True, False


class FakeSupervisor:
    """The two things the agent asks a supervisor for a model change: whether
    it holds the rig, and `restart_amp`. `result` is what the restart says."""

    def __init__(self, world, result=None):
        self.world = world
        self.held = Held()
        self.calls = []
        self.result = result or AmpRestart(True, pid=99)
        self.crashed, self.problems = [], []

    async def restart_amp(self, project, values, *, model, override):
        self.calls.append({"project": project, "values": values, "model": model, "override": override})
        if self.result.ok or self.result.code == "not_linked":  # the model recorded, as the real one
            self.world.state.update(amp_model=model, amp_model_requested=override)
        return self.result

    def describe(self, rig=None):
        return {}


def model_agent(root, result=None, world=None):
    world = world or World(root)
    supervisor = FakeSupervisor(world, result)
    agent, world = amp_agent(root, world, supervisor=supervisor)
    return agent, world, supervisor


def test_a_model_change_restarts_carla_alone_with_the_new_project_and_the_values_sent(root, capsys):
    agent, world, supervisor = model_agent(root)
    _, (status, body), (_, amp), (_, log) = calls(
        agent, ("POST", "/amp/parameter", {"json": {"name": "Output Lvl", "value": 3.0}}),
        ("POST", "/amp/model", {"json": {"model": "Second.nam"}}), ("GET", "/amp", {}), ("GET", "/live/log", {}))
    assert status == 200 and body["changed"], body
    (asked,) = supervisor.calls
    assert f"<Value>{root / 'amp/models/Second.nam'}</Value>" in asked["project"]
    assert asked["values"] == {"Input Lvl": -2.0, "Output Lvl": 3.0}, "the knobs as last sent"
    assert (asked["model"], asked["override"]) == ("amp/models/Second.nam", "Second.nam")
    assert body["op"] == "amp_model" and body["args"] == {"model": "amp/models/Second.nam"}
    assert body["previous"] == "amp/models/First.nam"
    assert "The sound stopped" in body["message"] and "rest of the rig played on" in body["message"]
    assert "THE SOUND STOPS while Carla restarts" in capsys.readouterr().err
    assert amp["model"]["name"] == "Second" and by_name(amp)["Output Lvl"]["value"] == 3.0
    assert [e["op"] for e in log["log"]] == ["amp", "amp_model"]


def test_a_dead_amp_is_restarted_alone_on_its_model_with_the_knobs_last_sent(root, capsys):
    """POST /amp/restart (the rig review of 4 Dec, B1): an amp that exited,
    while the guitar plays dry, is started again alone, on the model it
    played (recorded as no change: `model` None) with the knobs as last
    sent. Carla being dead is the point, so `carla_down` is not a refusal
    here as it is for a model change; nothing goes into Undo's log."""
    agent, world, supervisor = model_agent(root, world=World(root, alive=False))
    (status, body), (_, log) = calls(agent, ("POST", "/amp/restart", {}), ("GET", "/live/log", {}))
    assert status == 200 and body["ok"] and body["pid"] == 99, body
    (asked,) = supervisor.calls
    assert f"<Value>{root / 'amp/models/First.nam'}</Value>" in asked["project"]
    assert asked["values"] == {"Input Lvl": -2.0, "Output Lvl": 6.0}
    assert (asked["model"], asked["override"]) == (None, None)
    assert "plays First.nam again" in body["message"]
    assert "THE SOUND STOPS while Carla starts" in capsys.readouterr().err
    assert log["log"] == []


def test_an_amp_restart_is_refused_with_the_guitar_as_it_is_when_the_model_or_the_rig_is_not_there(root):
    gone = World(root, alive=False)
    (root / "amp" / "models" / "First.nam").unlink()
    agent, _, supervisor = model_agent(root, world=gone)
    [(status, body)] = calls(agent, ("POST", "/amp/restart", {}))
    assert (status, body["code"]) == (409, "model_missing"), body
    assert "the guitar plays on as it is" in body["reason"] and "First.nam" in body["reason"]
    assert supervisor.calls == []

    agent, _, supervisor = model_agent(root, world=World(root, amp=False))
    assert calls(agent, ("POST", "/amp/restart", {}))[0][1]["code"] == "no_amp"
    agent, _, supervisor = model_agent(root, world=World(root, alive=False))
    supervisor.held = None
    assert calls(agent, ("POST", "/amp/restart", {}))[0][1]["code"] == "not_held"
    assert supervisor.calls == []


def test_an_amp_restart_that_fails_is_502_with_what_became_of_the_guitar_and_remembered(root):
    failed = AmpRestart(False, "Carla exited as it started; and the guitar is playing dry", restored=False,
                        code="did_not_start")
    agent, _, supervisor = model_agent(root, failed, world=World(root, alive=False))
    (status, body), (_, health) = calls(agent, ("POST", "/amp/restart", {}), ("GET", "/health", {}))
    assert status == 502 and body["code"] == "did_not_start" and body["restored"] is False
    assert body["reason"] == "the amp was not restarted: Carla exited as it started; and the guitar is playing dry"
    assert health["agent"]["last_error"]["command"] == ["POST", "/amp/restart"]


def test_an_amp_restart_whose_model_came_back_at_the_second_try_is_a_success_for_the_route(root):
    """Review of #329: POST /amp/restart asks for the model it played, and
    `restored` is that model playing again after the first try failed; it
    answered 502 and left a last error in /health while the amp played."""
    again = AmpRestart(False, "Carla exited as it started (status 1): see amp.log", pid=98, restored=True,
                       code="did_not_start")
    agent, _, _ = model_agent(root, again, world=World(root, alive=False))
    (status, body), (_, health) = calls(agent, ("POST", "/amp/restart", {}), ("GET", "/health", {}))
    assert status == 200 and body["ok"] and body["pid"] == 98 and body["restored"] is True, body
    assert "plays First.nam again, at the second try (the first: Carla exited as it started" in body["message"]
    assert health["agent"]["last_error"] is None


# What `Supervisor.restart_amp` answers when Carla came up unlinked: it was
# stopped again, so no pid (B5's review), and the guitar linked dry again.
UNLINKED = ("Carla started, but its links were not made (not linked: g -> NAM:Input), so it was stopped "
            "again and the guitar is linked dry again, straight into Sushi")


def test_an_amp_restart_whose_carla_is_not_linked_is_502_with_the_guitar_dry(root):
    """B5's review: the unlinked Carla is stopped, so there is no pid and
    nothing restored, which the route took for a refusal before Carla was
    touched (409, nothing remembered)."""
    unlinked = AmpRestart(False, UNLINKED, code="not_linked")
    agent, _, _ = model_agent(root, unlinked, world=World(root, alive=False))
    (status, body), (_, health) = calls(agent, ("POST", "/amp/restart", {}), ("GET", "/health", {}))
    assert status == 502 and body["code"] == "not_linked" and "linked dry again" in body["reason"], body
    assert body["restored"] is None and "pid" not in body, body
    assert health["agent"]["last_error"]["command"] == ["POST", "/amp/restart"]


def test_a_model_change_whose_carla_is_not_linked_is_made_and_502(root):
    """Review of #329: Carla plays the new model, recorded as the rig's by
    the supervisor, but unlinked: the change is logged (Undo puts the old
    model back), GET /amp names the new model, and the answer is a 502
    saying the guitar is dry again."""
    unlinked = AmpRestart(False, UNLINKED, code="not_linked")
    agent, world, supervisor = model_agent(root, unlinked)
    (status, body), (_, amp), (_, log) = calls(
        agent, ("POST", "/amp/model", {"json": {"model": "Second.nam"}}), ("GET", "/amp", {}),
        ("GET", "/live/log", {}))
    assert status == 502 and body["code"] == "not_linked" and body["changed"] is True, body
    assert body["reason"].startswith("the amp's model was changed to Second.nam: Carla started, but its links")
    assert amp["model"]["name"] == "Second"
    assert [e["op"] for e in log["log"]] == ["amp_model"]


def test_a_model_change_whose_old_model_came_back_unlinked_does_not_say_it_was_brought_back(root):
    """B5's review: the new model did not start, the old one came back but
    unlinked and was stopped again (`not_linked`, `restored` True): the
    answer said "the previous model was brought back" while the guitar was
    dry and no Carla ran. Not changed, a 502, and not said brought back."""
    unlinked = AmpRestart(False, "Carla exited as it started; and " + UNLINKED, restored=True, code="not_linked")
    agent, _, _ = model_agent(root, unlinked)
    (status, body), (_, amp), (_, log) = calls(
        agent, ("POST", "/amp/model", {"json": {"model": "Second.nam"}}), ("GET", "/amp", {}),
        ("GET", "/live/log", {}))
    assert status == 502 and body["code"] == "not_linked" and body["restored"] is True, body
    assert "changed" not in body and "brought back" not in body["reason"], body
    assert body["reason"].startswith("the amp's model was not changed to Second.nam: Carla exited"), body
    assert amp["model"]["name"] == "First" and log["log"] == []


# What `up` says of an amp that exited as the rig came up, in its own words.
AMP_EXITED = startup_exit_problem("amp", 1, Path("/run/logs"))


@pytest.mark.parametrize("result, kept", [
    (AmpRestart(True, pid=99, problems=("1 link(s) in rig-amp.qpwgraph were not made: NAM:Output -> x",)),
     ["no machine file at box.yaml", "1 link(s) in rig-amp.qpwgraph were not made: NAM:Output -> x"]),
    (AmpRestart(False, "did not come up", pid=98, restored=True), ["no machine file at box.yaml"]),
    (AmpRestart(False, "did not come back", restored=False), [AMP_EXITED, "no machine file at box.yaml"]),
])
def test_a_model_change_that_brings_carla_back_drops_the_starts_no_amp(root, result, kept):
    """#246's review: the start's warnings are kept by the run, and a model
    change restarts Carla alone in the same run (`started_at` unchanged), so
    "NO AMP" stayed in /health with the amp playing. Once Carla plays again,
    new model or old, the amp's warnings go, the restart's own link
    problems take their place, and the rest stay. One that left no Carla
    keeps them."""
    agent, world, supervisor = model_agent(root, result=result)

    async def warned(args):
        return Outcome(True, 0, "", f"warning: {AMP_EXITED}\nwarning: no machine file at box.yaml\n")

    agent.run = warned
    _, (_, before), _, (_, after) = calls(
        agent, ("POST", "/rig/restart", {"json": {"discard": True}}), ("GET", "/health", {}),
        ("POST", "/amp/model", {"json": {"model": "Second.nam"}}), ("GET", "/health", {}))
    assert before["agent"]["warnings"] == [AMP_EXITED, "no machine file at box.yaml"]
    assert after["agent"]["warnings"] == kept


def test_choosing_the_rigs_own_model_again_is_no_override(root):
    """So `restart` and a live switch treat the rig as its own again."""
    world = World(root)
    world.state["amp_model"] = "amp/models/Second.nam"
    agent, world, supervisor = model_agent(root, world=world)
    status, body = call(agent, "POST", "/amp/model", json={"model": "First.nam"})
    assert status == 200 and supervisor.calls[0]["override"] is None


def test_the_model_already_playing_restarts_nothing(root):
    agent, world, supervisor = model_agent(root)
    status, body = call(agent, "POST", "/amp/model", json={"model": "First.nam"})
    assert status == 200 and body["changed"] is False and supervisor.calls == []
    assert call(agent, "GET", "/live/log")[1]["log"] == []


@pytest.mark.parametrize("model, code, said", [
    ("Slow.nam", "wrong_rate", "44100 Hz"),
    ("Broken.nam", "unreadable", "not valid JSON"),
    ("Missing.nam", None, "there is no 'Missing.nam' in amp/models"),
    ("../First.nam", None, "invalid amp model"),
    ("..", None, "the name of a file in amp/models"),
    ("-x.nam", None, "the name of a file in amp/models"),
    ("amp/models/First.nam", None, "an absolute path"),
    (7, None, "the name of a file in amp/models"),
])
def test_a_model_that_is_not_a_playable_file_in_the_library_is_refused_before_carla_stops(root, model, code, said):
    agent, world, supervisor = model_agent(root)
    status, body = call(agent, "POST", "/amp/model", json={"model": model})
    assert status == 400 and said in body["reason"], body
    assert body.get("code") == code
    assert supervisor.calls == []


def test_a_path_is_taken_from_this_machine_only(root, tmp_path):
    outside = nam(tmp_path / "Elsewhere.nam", "Elsewhere")
    with pytest.raises(amp_live.AmpRefused, match="taken only from this machine"):
        amp_live.model_request({"model": str(outside)}, local=False, root=root, name_pattern=MODEL_NAME)
    assert amp_live.model_request({"model": str(outside)}, local=True, root=root, name_pattern=MODEL_NAME) == \
        (str(outside), outside)
    agent, world, supervisor = model_agent(root)
    status, body = call(agent, "POST", "/amp/model", json={"model": str(outside)})  # the test client is local
    assert status == 200 and supervisor.calls[0]["override"] == str(outside)


@pytest.mark.parametrize("change, code", [
    (lambda w: w.state["children"].pop("amp"), "no_amp"),
    (lambda w: setattr(w, "running", False), "no_rig"),
])
def test_a_model_change_is_refused_where_a_parameter_is(root, change, code):
    world = World(root)
    change(world)
    agent, world, supervisor = model_agent(root, world=world)
    status, body = call(agent, "POST", "/amp/model", json={"model": "Second.nam"})
    assert (status, body["code"]) == (409, code) and supervisor.calls == []


def test_a_model_change_needs_a_rig_this_agent_holds(root):
    agent, world = amp_agent(root)  # the real supervisor, holding nothing
    status, body = call(agent, "POST", "/amp/model", json={"model": "Second.nam"})
    assert (status, body["code"]) == (409, "not_held") and "up --direct" in body["reason"]


def test_a_model_change_is_busy_while_a_lifecycle_command_runs_and_busy_itself(root):
    agent, world, supervisor = model_agent(root)
    seen = {}
    # The restart runs until the test has asked, not for a time: under a
    # loaded runner a 0.2 s restart was over before /rig/down came (#331's
    # 3.11 leg), and the refusal it was meant to see was a 200 with no code.
    restarting, done = {}, {}

    async def slow(project, values, *, model, override):
        restarting["now"].set()
        await done["asking"].wait()
        return AmpRestart(True, pid=99)

    supervisor.restart_amp = slow

    async def go():
        restarting["now"], done["asking"] = asyncio.Event(), asyncio.Event()
        async with TestClient(TestServer(agent.app())) as client:
            change = asyncio.ensure_future(client.post("/amp/model", json={"model": "Second.nam"}))
            try:
                await asyncio.wait_for(restarting["now"].wait(), 10)
                seen["health"] = await (await client.get("/health")).json()
                other = await client.post("/rig/down")
                knob = await client.post("/amp/parameter", json={"name": "Output Lvl", "value": 1.0})
                seen["other"] = (other.status, await other.json())
                seen["knob"] = (knob.status, await knob.json())
            finally:
                done["asking"].set()
            return (await change).status

    assert asyncio.run(go()) == 200
    assert seen["health"]["agent"]["busy"] == "amp_model"
    assert (seen["other"][0], seen["other"][1].get("code")) == (409, "busy"), seen["other"]
    assert (seen["knob"][0], seen["knob"][1].get("code")) == (409, "busy"), seen["knob"]


def test_a_restart_that_failed_says_whether_the_previous_model_came_back(root, capsys):
    result = AmpRestart(False, "Carla exited during startup (status 1) — see amp.log", pid=98, restored=True)
    agent, world, supervisor = model_agent(root, result)
    (status, body), (_, health), (_, log) = calls(
        agent, ("POST", "/amp/model", {"json": {"model": "Second.nam"}}), ("GET", "/health", {}),
        ("GET", "/live/log", {}))
    assert status == 502 and body["restored"] is True
    assert "the previous model was brought back" in body["reason"]
    assert "Carla exited during startup" in health["agent"]["last_error"]["message"]
    assert log["log"] == [], "nothing changed, so nothing is logged"
    assert call(agent, "GET", "/amp")[1]["model"]["name"] == "First"


def test_undo_of_a_model_change_restarts_carla_on_the_one_before(root):
    agent, world, supervisor = model_agent(root)
    _, (status, body) = calls(agent, ("POST", "/amp/model", {"json": {"model": "Second.nam"}}),
                              ("POST", "/live/undo", {}))
    assert status == 200, body
    assert body["op"] == "undo" and body["args"] == {"of": "amp_model", "model": "amp/models/First.nam"}
    assert body["undone"]["op"] == "amp_model" and body["state"] == {"model": "amp/models/First.nam"}
    assert [c["model"] for c in supervisor.calls] == ["amp/models/Second.nam", "amp/models/First.nam"]
    assert supervisor.calls[1]["override"] is None, "the rig's own model again"


def test_undo_of_a_model_change_is_stale_once_the_model_changed_again(root):
    world = World(root)
    agent, world, supervisor = model_agent(root, world=world)
    call(agent, "POST", "/amp/model", json={"model": "Second.nam"})
    world.state["amp_model"] = "amp/models/First.nam"  # a restart that dropped it
    world.state["started_at"] = "2026-11-02T11:00:00+00:00"
    status, body = call(agent, "POST", "/live/undo")
    assert (status, body["code"]) == (409, "stale") and len(supervisor.calls) == 1
    status, body = call(agent, "POST", "/live/undo", json={"skip": True})
    assert status == 200 and body["op"] == "stale"


def test_the_override_is_recorded_as_up_takes_it_and_put_back_by_name_or_path(root):
    assert amp_live.stored_model("Second.nam") == "amp/models/Second.nam"
    assert amp_live.stored_model("/m/x.nam") == "/m/x.nam"
    assert amp_live.override_of("amp/models/Second.nam", root) == "Second.nam"
    assert amp_live.override_of("/m/x.nam", root) == "/m/x.nam"
    assert amp_live.override_of("models/x.nam", root) == str(root / "models/x.nam")


# --------------------------------------------------------------------------- #
# The decisions around a Carla-only restart, pure
# --------------------------------------------------------------------------- #

def test_the_amps_project_is_read_off_the_plan_as_plan_children_builds_it(tmp_path):
    from sushi_rig.rig import amp_project_of, plan_children

    config = tmp_path / "c.json"
    with_amp = plan_children(tmp_path, config, amp_project=tmp_path / "amp.carxp")
    assert amp_project_of(with_amp) == tmp_path / "amp.carxp"
    assert amp_project_of(plan_children(tmp_path, config)) is None


def test_the_state_after_a_model_change_is_what_restart_brings_back(tmp_path):
    from sushi_rig.rig import amp_restarted_state, restart_arguments

    state = {"config_name": "board", "children": {"sushi": 1, "amp": 2}, "amp_model": "amp/models/A.nam",
             "amp_model_requested": None, "amp_requested": True, "rig": "config/rigs/board.yaml"}
    after = amp_restarted_state(state, model="amp/models/B.nam", override="B.nam", pid=7)
    assert after["children"] == {"sushi": 1, "amp": 7} and state["children"]["amp"] == 2, "a copy"
    assert (after["amp_model"], after["amp_model_requested"]) == ("amp/models/B.nam", "B.nam")
    assert restart_arguments(after) == ("board", {"amp": True,
                                                  "amp_model": "B.nam", "machine": None,
                                                  "visualiser_tap": True})


def test_a_planned_child_is_started_with_its_own_environment_and_log(tmp_path):
    from sushi_rig.rig import start_child

    asked = {}

    def spawn(command, *, cwd, env, log):
        asked.update(command=command, cwd=cwd, env=env, log=log)
        return "proc"

    child = {"name": "amp", "command": ["pw-jack", "carla", "-n", "p"], "optional": True,
             "env_set": {"PIPEWIRE_QUANTUM": "512/48000"}}
    assert start_child(child, root=tmp_path, env={"PIPEWIRE_QUANTUM": "64/48000", "X": "1"}, logs=tmp_path,
                       spawn=spawn) == ("proc", tmp_path / "amp.log")
    assert asked["command"] == ["pw-jack", "carla", "-n", "p"]
    assert asked["env"] == {"PIPEWIRE_QUANTUM": "512/48000", "X": "1"}, "the child's own quantum wins"


def test_a_seed_is_what_replay_sends_and_a_run_is_its_group_start_and_config():
    state = {"pgid": 5, "started_at": "t", "config": "/c.json", "amp_model": "amp/models/A.nam"}
    seeded = amp_live.seed(state, CONFIG)
    assert seeded.run == (5, "t", "/c.json") and seeded.model == "amp/models/A.nam"
    assert seeded.sent() == {"Input Lvl": -2.0, "Output Lvl": 6.0, "Quality": None}
    assert seeded.sources == {"Input Lvl": "replayed", "Output Lvl": "replayed"}
    assert amp_live.seed(state, None).sent() == {"Input Lvl": None, "Output Lvl": None, "Quality": None}
    assert amp_live.seed(state, {"_amp": {"parameters": "garbage"}}).values == {}


@pytest.mark.parametrize("asked, sent, said", [
    (3.0, 3.0, None), (-25, -20.0, "Output Lvl -25 is outside -20 to 20 dB, so -20 was sent"),
])
def test_a_parameter_request_is_clamped_and_the_clamp_said(asked, sent, said):
    name, got_asked, got_sent = amp_live.parameter_request({"name": "Output Lvl", "value": asked})
    assert (name, got_asked, got_sent) == ("Output Lvl", asked, sent)
    assert amp_live.clamped_said(name, got_asked, got_sent) == said


@pytest.mark.parametrize("mode", [None, "headless"])
def test_a_run_without_the_panel_has_the_agent_as_the_amps_writer(root, mode):
    """The panel is retired (#139): nothing else writes to Carla for a run
    this `up` started (no mode) or an older one started headless, so the
    agent sets the amp, says its values are what it sent, and a restart
    asks for no mode."""
    from sushi_rig.agent import state_blockers
    from sushi_rig.rig import restart_arguments

    world = World(root)
    if mode is not None:
        world.state["mode"] = mode
    agent, _ = amp_agent(root, world)
    status, body = call(agent, "POST", "/amp/parameter", json={"name": "Output Lvl", "value": 1.0})
    assert status == 200, body
    assert world.carla.sent
    assert call(agent, "GET", "/amp")[1]["known"] == "sent"
    assert state_blockers(world.state) == []
    assert "headless" not in restart_arguments(world.state)[1]


@pytest.mark.parametrize("legacy", [{"mode": "panel"}, {"child": "listen"}, {"child": "open-stage-control"}])
def test_a_run_an_older_up_started_with_the_panel_is_not_written_until_it_is_restarted(root, legacy):
    """A run an older `up` started with the panel, before the pull that
    retired it: its listener still writes to Carla, behind the agent's back.
    So GET /amp says its values are only what the rig started with (`known:
    "panel"`), every write is refused, 409 `panel`, saying to restart, and
    nothing reaches Carla. The restart that fixes it asks for no panel."""
    from sushi_rig.rig import restart_arguments

    world = World(root)
    if "mode" in legacy:
        world.state["mode"] = legacy["mode"]
    else:
        world.state["children"] = {**world.state["children"], legacy["child"]: 4999}
    agent, _ = amp_agent(root, world)
    status, body = call(agent, "POST", "/amp/parameter", json={"name": "Output Lvl", "value": 1.0})
    assert (status, body["code"]) == (409, "panel"), body
    assert "restart the rig, which stops the panel" in body["reason"]
    assert world.carla.sent == []
    view = call(agent, "GET", "/amp")[1]
    assert view["known"] == "panel" and "restart the rig" in view["known_note"]
    assert "headless" not in restart_arguments(world.state)[1]


@pytest.mark.parametrize("code", ["not_held", "no_amp", "project_unreadable", "no_state"])
def test_a_restart_refused_before_carla_was_touched_is_answered_with_its_own_code(root, code):
    agent, world, supervisor = model_agent(root, AmpRestart(False, f"refused ({code})", code=code))
    status, body = call(agent, "POST", "/amp/model", json={"model": "Second.nam"})
    assert (status, body["code"]) == (409, code) and body["reason"] == f"refused ({code})"
    assert call(agent, "GET", "/live/log")[1]["log"] == []


def test_carla_is_asked_on_the_first_send_after_a_failure_and_every_few_seconds_not_per_fader_step(root):
    """A fader's stream of sends costs one TCP probe (review): the first send
    to a Carla run asks, the rest within `PROBE_EVERY` do not, a failure
    makes the next ask again, and a new Carla (another pid) is asked, with
    a new UDP client."""
    clock = Clock()
    agent, world = amp_agent(root, clock=clock)
    move = ("POST", "/amp/parameter", {"json": {"name": "Output Lvl", "value": 1.0}})
    assert [r[0] for r in calls(agent, move, move, move)] == [200, 200, 200]
    assert (world.carla.asked, len(world.carla.sent)) == (1, 3)
    clock.now += amp_live.PROBE_EVERY - 0.1
    call(agent, *move[:2], **move[2])
    assert world.carla.asked == 1
    clock.now += 0.2
    call(agent, *move[:2], **move[2])
    assert world.carla.asked == 2, "asked again once the interval is up"
    world.carla.fail = OSError("gone")
    assert call(agent, *move[:2], **move[2])[0] == 502
    world.carla.fail = None
    forgotten = world.carla.forgotten
    call(agent, *move[:2], **move[2])
    assert world.carla.asked == 3 and world.carla.forgotten == forgotten, "a failure: asked again at once"
    world.state["children"]["amp"] = 99  # a new Carla run
    call(agent, *move[:2], **move[2])
    assert world.carla.asked == 4 and world.carla.forgotten == forgotten + 1, "a new run: a new client"


def test_the_agents_sender_keeps_one_udp_client_until_it_is_forgotten(monkeypatch):
    made = []

    class Client:
        def __init__(self, host, port):
            made.append((host, port))
            self.sent = []

        def send_message(self, address, payload):
            self.sent.append((address, payload))

    import pythonosc.udp_client

    monkeypatch.setattr(pythonosc.udp_client, "SimpleUDPClient", Client)
    carla = amp_live.Carla.at(port=1)
    carla.send("/a", [0, 1.0])
    carla.send("/a", [0, 2.0])
    assert len(made) == 1
    carla.forget()
    carla.send("/a", [0, 3.0])
    assert len(made) == 2


@pytest.mark.parametrize("last, run, now, asks", [
    (None, 1, 0.0, True), ((1, 0.0), 1, 1.9, False), ((1, 0.0), 1, 2.0, True), ((1, 0.0), 2, 0.1, True),
])
def test_when_carla_is_asked(last, run, now, asks):
    assert amp_live.needs_probe(last, run, now, every=2.0) is asks


def test_the_model_view_is_read_once_per_run_and_model_not_per_poll(root, monkeypatch):
    agent, world, supervisor = model_agent(root)
    made = []
    original = amp_live.model_view
    monkeypatch.setattr(amp_live, "model_view", lambda *a: made.append(a[0]) or original(*a))
    get = ("GET", "/amp", {})
    assert [r[1]["model"]["name"] for r in calls(agent, get, get, get)] == ["First"] * 3
    assert made == ["amp/models/First.nam"]
    call(agent, "POST", "/amp/model", json={"model": "Second.nam"})
    assert call(agent, "GET", "/amp")[1]["model"]["name"] == "Second"
    world.state["started_at"] = "2026-11-02T11:00:00+00:00"  # a restart: a new run
    call(agent, "GET", "/amp")
    assert made == ["amp/models/First.nam", "amp/models/Second.nam", "amp/models/Second.nam"]


def test_a_model_is_named_by_its_file_and_its_own_name_is_declared(root):
    """The NAM file's metadata name is not the model's name: on the rig the
    rack called Neve 2.nam "Rupert Tape 1 Silk RED Tape rupert Tape 1"."""
    nam(root / "amp" / "models" / "Neve 2.nam", "Rupert Tape 1 Silk RED Tape rupert Tape 1")
    shelf = amp_live.ModelShelf()
    view = amp_live.model_view("amp/models/Neve 2.nam", root, shelf)
    assert view["name"] == "Neve 2" and view["declared"] == "Rupert Tape 1 Silk RED Tape rupert Tape 1"
    assert view["description"].startswith("Rupert Tape 1 Silk RED Tape rupert Tape 1  ("), "what it declares, in full"
    listed = {m["model"]: m for m in amp_live.library(root, shelf)}
    assert listed["Neve 2.nam"]["name"] == "Neve 2"
    assert listed["Neve 2.nam"]["declared"] == "Rupert Tape 1 Silk RED Tape rupert Tape 1"
    assert listed["First.nam"]["declared"] is None, "a model calling itself by its file declares nothing more"
    assert listed["Broken.nam"]["name"] == "Broken" and listed["Broken.nam"]["declared"] is None


def test_the_starts_amp_not_linked_warning_goes_once_a_later_look_finds_it_wired(root):
    """#344's review: since #274 the start waits its settle for the amp's
    links as well, so a Carla whose NAM registered late was warned of as not
    linked, a Broken band with Restart, and the warning stayed for the run
    though GET /amp said wired. A look at the amp's links taken after the
    warning that finds them made takes it out of /health's warnings; the
    rest stay, and a look that still finds them unmade keeps it."""
    late = "1 of the amp's link(s) in rig-amp.qpwgraph were not made: iface:capture_AUX0 -> NAM:Input"
    clock = Clock()
    world = World(root)
    world.carla.wiring = amp_live.wiring_said(["not linked: iface:capture_AUX0 -> NAM:Input"])
    agent, _ = amp_agent(root, world, clock=clock)

    async def warned(args):
        return Outcome(True, 0, "", f"warning: {late}\nwarning: no machine file at box.yaml\n")

    agent.run = warned
    _, (_, first), (_, unwired) = calls(
        agent, ("POST", "/rig/restart", {"json": {"discard": True}}), ("GET", "/health", {}), ("GET", "/amp", {}))
    assert first["agent"]["warnings"] == [late, "no machine file at box.yaml"]
    assert unwired["wiring"]["wired"] is False
    assert call(agent, "GET", "/health")[1]["agent"]["warnings"] == [late, "no machine file at box.yaml"]
    clock.now += amp_live.WIRING_EVERY
    world.carla.wiring = amp_live.wiring_said([])
    assert call(agent, "GET", "/amp")[1]["wiring"] == {"wired": True, "problems": []}
    wired = call(agent, "GET", "/health")[1]
    assert wired["agent"]["amp_wiring"] == {"wired": True, "problems": []}
    assert wired["agent"]["warnings"] == ["no machine file at box.yaml"]


def test_a_wired_look_taken_before_the_warning_does_not_take_it_back(root):
    """Only a look after the start's warning decides: one kept from before
    it (inside `WIRING_EVERY`) says nothing of the links the start found
    unmade."""
    late = "1 of the amp's link(s) in rig-amp.qpwgraph were not made: iface:capture_AUX0 -> NAM:Input"
    clock = Clock()
    world = World(root)
    world.carla.wiring = amp_live.wiring_said([])
    agent, _ = amp_agent(root, world, clock=clock)

    async def warned(args):
        return Outcome(True, 0, "", f"warning: {late}\n")

    agent.run = warned
    assert call(agent, "GET", "/amp")[1]["wiring"]["wired"] is True
    clock.now += 1.0
    _, (_, health) = calls(agent, ("POST", "/rig/restart", {"json": {"discard": True}}), ("GET", "/health", {}))
    assert health["agent"]["amp_wiring"]["wired"] is True and world.carla.looked == 1, "the kept look"
    assert health["agent"]["warnings"] == [late]


def test_a_look_at_the_amps_links_is_stamped_when_it_began(root):
    """#344's re-review: "taken after the warnings were kept" is of when a
    look began, not when it finished: a look under way as a restart kept
    its warnings may have seen the links before it."""
    clock = Clock()
    clock.now = 5.0
    world = World(root)
    agent, _ = amp_agent(root, world, clock=clock)

    def slow():
        clock.now = 7.0
        return amp_live.wiring_said([])

    agent.carla = amp_live.Carla(answering=lambda: True, send=lambda a, p: None, links=slow)
    asyncio.run(agent._amp_wiring_once(("run",)))
    assert agent._amp_wiring_seen[1] == 5.0


def test_get_amp_says_the_role_the_shared_amp_sits_on_and_its_dry_channels(root):
    """#128's review, M3: the page placed the card by guitar-in."""
    agent, _ = amp_agent(root)
    assert {k: call(agent, "GET", "/amp")[1][k] for k in ("role", "dry")} == {"role": "guitar-in", "dry": []}
    config = copy.deepcopy(CONFIG)
    config["_amp"] = {**config["_amp"], "input": "vocal-in"}
    config["_amp_dry"] = ["mic2"]
    agent, _ = amp_agent(root, world=World(root, config=config))
    status, body = call(agent, "GET", "/amp")
    assert status == 200 and (body["role"], body["dry"]) == ("vocal-in", ["mic2"]), body
    assert amp_live.role_view(None) == {"role": "guitar-in", "dry": []}


def test_a_take_of_a_rig_with_channel_amps_keeps_them_as_compiled(root):
    """#128 part 3: GET /amp is the shared amp's, `no_amp` here, and a take
    once carried `{"model": None}`, which `write_amp` now reads as no amp in
    any form (#417's review, L3), dropping the channels' amps that ran. With
    --no-amp none ran, and the take says so."""
    import asyncio

    config = {"tracks": [], "_amps": [{"channel": "a", "model": "amp/models/A.nam"}]}
    world = World(root, amp=False, config=config)
    agent, _ = amp_agent(root, world=world)
    amp, said = asyncio.run(agent._take_amp())
    assert amp is None and said["saved"] is False and "amps of their own" in said["why"]
    world.state["amp_requested"] = False
    amp, said = asyncio.run(amp_agent(root, world=world)[0]._take_amp())
    assert amp == {"model": None, "parameters": {}}
