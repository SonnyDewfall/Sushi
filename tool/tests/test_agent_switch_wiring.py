"""A switch to a rig that compiles but cannot be wired on this machine is
refused before anything is touched (the live switch's check, 24 Dec).

Before: the switch's check compiled the next rig (`compile_named_rig`) and
wired nothing. A rig the patchbay refuses passed it; the switch, deciding a
restart, took the running rig down, the restart's `up` failed at the wiring
and the previous rig was brought back: two restarts of silence mid-gig.
Now `Switching.compile` wires the next rig offline too (`patchbay_for` with
no graph, as `compile_rig_draft` wires a rig file's edit), and the switch is
refused with `rig_problem`, the running rig still playing.

Every way a switch is asked for goes through that one compile: the route,
a pedal's Next/Back (`StepTo`), a Program Change or a footswitch assigned to
a rig (`SelectRig`), a revert, a reload (which compiles the file wired
before it switches as well). Each is covered here against the real compile
and the real patchbay over a temporary checkout, with `test_agent.RigLive`
as Sushi and a `FakeRunner` that records any command run: "nothing is
stopped" is that no command ran, Sushi saw no change, and the state file is
as it was.

NOT shown: on the rig. The cost of the extra wiring is measured by
`test_the_wiring_adds_little_to_a_switchs_check`, on this container.
"""

from __future__ import annotations

import asyncio
import copy
import time

import pytest

pytest.importorskip("aiohttp")
from aiohttp.test_utils import TestClient, TestServer  # noqa: E402

from sushi_rig import midi_listener  # noqa: E402
from sushi_rig.agent import Agent, Switching, SwitchRefused  # noqa: E402
from sushi_rig.rig import RigError, compile_named_rig  # noqa: E402

from rig_fixtures import whole_plugins  # noqa: E402

from test_agent import FakeRunner, RigLive  # noqa: E402
from ui_fake import MACHINE_FILE, RIG_FILE  # noqa: E402

# Compiles, and cannot be wired: a stereo channel on guitar-in, one port with
# no `mono_to_stereo` in MACHINE_FILE. The patchbay's refusal, not the compiler's.
WIDE = (RIG_FILE.replace("name: electric_board", "name: wide")
        .replace("  input: guitar-in\n  width: mono", "  input: guitar-in\n  width: stereo"))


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


@pytest.fixture
def root(tmp_path):
    rigs = tmp_path / "config" / "rigs"
    rigs.mkdir(parents=True)
    (rigs / "electric_board.yaml").write_text(RIG_FILE)
    (rigs / "vocal_only.yaml").write_text(RIG_FILE.replace("name: electric_board", "name: vocal_only"))
    (rigs / "wide.yaml").write_text(WIDE)
    (tmp_path / "machines").mkdir()
    (tmp_path / "machines" / "box.yaml").write_text(MACHINE_FILE)
    return tmp_path


class World:
    """electric_board up from its file, with no amp; the compile is
    `Switching`'s own default, the one every switch uses."""

    def __init__(self, root):
        self.machine = root / "machines" / "box.yaml"
        self.state = {
            "supervisor_pid": 10, "pgid": 10, "config_name": "electric_board",
            "config": "/run/rigs/electric_board.json", "rig": "config/rigs/electric_board.yaml",
            "started_at": "2026-12-24T10:00:00+00:00", "amp_requested": False, "amp_model": None,
            "amp_model_requested": None, "children": {"sushi": 11}, "machine": str(self.machine),
        }
        self.configs = {self.state["config"]: compile_named_rig("electric_board", root, self.machine)}
        self.writes = []

    def write_config(self, name, compiled):
        self.writes.append(("config", name))
        path = f"/run/rigs/{name}.json"
        self.configs[path] = copy.deepcopy(compiled)
        return path

    def write_state(self, state):
        self.writes.append(("state", state.get("config_name")))
        self.state = copy.deepcopy(state)

    def described(self):
        return {"verdict": "running", "running": True, "config_name": self.state["config_name"],
                "rig": self.state["rig"], "config": self.state["config"],
                "children": {"sushi": {"pid": 11, "alive": True}}, "message": "electric_board, up 2m"}

    def switching(self):
        return Switching(read_state=lambda: copy.deepcopy(self.state), write_state=self.write_state,
                         read_config=lambda path: copy.deepcopy(self.configs[path]),
                         write_config=self.write_config, plugins=whole_plugins)


def make_agent(root):
    world = World(root)
    fake = RigLive(world.configs[world.state["config"]])
    runner = FakeRunner()
    agent = Agent(root=root, describe=world.described, switching=world.switching(), live=fake, run=runner,
                  midi=midi_listener.World(plan=lambda described, root: midi_listener.Off("no pedals here")))
    return agent, world, fake, runner


def call(agent, method, path, **kwargs):
    async def go():
        async with TestClient(TestServer(agent.app())) as client:
            response = await client.request(method, path, **kwargs)
            return response.status, await response.json()

    return asyncio.run(go())


def untouched(world, fake, runner, state, reading):
    assert runner.calls == [], "a command ran: the running rig was stopped or restarted"
    assert world.writes == [] and world.state == state
    assert fake.reading() == reading, "Sushi was changed"


def test_the_rig_compiles_and_only_its_wiring_refuses_it(root):
    machine = root / "machines" / "box.yaml"
    compile_named_rig("wide", root, machine)  # the check as it was: passes
    with pytest.raises(RigError, match=r"wide\.yaml cannot be wired on this machine:") as caught:
        compile_named_rig("wide", root, machine, wired=True)
    assert "guitar-in" in str(caught.value)
    compile_named_rig("vocal_only", root, machine, wired=True)  # a rig that wires is not refused


def test_a_switch_from_the_page_to_a_rig_that_cannot_be_wired_is_refused_and_nothing_stops(root):
    agent, world, fake, runner = make_agent(root)
    state, reading = copy.deepcopy(world.state), fake.reading()
    status, body = call(agent, "POST", "/rig/switch", json={"config_name": "wide"})
    assert status == 409 and body["code"] == "rig_problem", body
    assert "not switched to wide, which would not come up: wide.yaml cannot be wired on this machine" in body["reason"]
    untouched(world, fake, runner, state, reading)
    # A rig that wires still switches: the check refuses only what will not come up.
    status, body = call(agent, "POST", "/rig/switch", json={"config_name": "vocal_only"})
    assert status == 200 and body["ok"], body


@pytest.mark.parametrize("action", [
    midi_listener.StepTo("c", "next", 2, "wide"),   # Next on the pedal
    midi_listener.StepTo("b", "back", 2, "wide"),   # Back
    midi_listener.SelectRig(5, "wide"),             # a Program Change, or A/B assigned to a rig
], ids=["next", "back", "program"])
def test_a_pedals_switch_to_a_rig_that_cannot_be_wired_is_refused_and_nothing_stops(root, action):
    agent, world, fake, runner = make_agent(root)
    state, reading = copy.deepcopy(world.state), fake.reading()

    async def go():
        await agent._midi_switch(action)

    with pytest.raises(SwitchRefused) as caught:
        asyncio.run(go())
    assert caught.value.code == "rig_problem"
    assert "wide.yaml cannot be wired on this machine" in str(caught.value)
    untouched(world, fake, runner, state, reading)


def test_a_reload_of_a_file_that_cannot_be_wired_is_refused_and_nothing_stops(root):
    agent, world, fake, runner = make_agent(root)
    state, reading = copy.deepcopy(world.state), fake.reading()
    path = root / "config" / "rigs" / "electric_board.yaml"
    path.write_text(path.read_text().replace("  input: guitar-in\n  width: mono", "  input: guitar-in\n  width: stereo"))
    status, body = call(agent, "POST", "/rig/reload", json={"rig": "electric_board"})
    assert status == 409 and body["code"] == "rig_problem", body
    assert "cannot be wired" in body["reason"]
    untouched(world, fake, runner, state, reading)


def test_a_revert_to_a_file_that_cannot_be_wired_writes_nothing_and_nothing_stops(root):
    """A revert's switch compiles through the same seam."""
    agent, world, fake, runner = make_agent(root)
    state, reading = copy.deepcopy(world.state), fake.reading()

    async def go():
        async with agent._lock:
            return await agent._switch_held(_Origin(), "wide", None, None)

    with pytest.raises(SwitchRefused) as caught:
        asyncio.run(go())
    assert caught.value.code == "rig_problem" and "wide.yaml cannot be wired" in str(caught.value)
    untouched(world, fake, runner, state, reading)


class _Origin:
    method, path = "POST", "/rigs/wide/revert"


def test_the_wiring_adds_little_to_a_switchs_check(root, capsys):
    """Measured, not asserted tight: the offline wiring is a few
    milliseconds beside a compile. Printed for the report; held under a
    bound so a wiring that read the live graph or slept would show."""
    machine = root / "machines" / "box.yaml"

    def best(wired):
        times = []
        for _ in range(30):
            began = time.perf_counter()
            compile_named_rig("vocal_only", root, machine, wired=wired)
            times.append(time.perf_counter() - began)
        return min(times), sorted(times)[len(times) // 2]

    bare, wired = best(False), best(True)
    with capsys.disabled():
        print(f"\ncompile alone: best {bare[0] * 1000:.2f} ms, median {bare[1] * 1000:.2f} ms; "
              f"compiled and wired: best {wired[0] * 1000:.2f} ms, median {wired[1] * 1000:.2f} ms")
    assert wired[0] - bare[0] < 0.05
