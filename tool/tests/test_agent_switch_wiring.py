"""A switch by restart to a rig that `up` would refuse is refused before
anything is touched (the live switch's check, 24 Dec, and #426's review).

Before: the switch's check compiled the next rig (`compile_named_rig`) and
neither wired it nor asked the graph. A rig the patchbay refuses, or one
whose device is unplugged, passed it; the switch, deciding a restart, took
the running rig down, the restart's `up` failed at the wiring and the
previous rig was brought back: two restarts of silence mid-gig. Now a
switch decided as a restart asks `Switching.check_restart` first:
`rig.check_rig`, `up`'s own check against the live graph, as a plain
restart asks it (`restart_plugins_refusal`). Refused with `rig_problem`,
the running rig still playing. A live switch asks nothing of the wiring:
it touches none, and a machine file edited since the rig started does not
hold up a pedal's Next (M1), nor a save as the running rig (M2).

Every way a switch is asked for goes through `_switch_held`: the route, a
pedal's Next/Back (`StepTo`), a Program Change or a footswitch assigned to
a rig (`SelectRig`), a setlist's song, a revert, a reload (which compiles
the file wired before it switches as well). Each but the setlist's song is
covered here against the real compile and the real patchbay over a
temporary checkout, with a graph of the test's own as pw-dump, with
`test_agent.RigLive` as Sushi and a `FakeRunner` that records any command
run: "nothing is stopped" is that no command ran, Sushi saw no change, and
the state file is as it was.

NOT shown: on the rig. The check's cost is measured by
`test_the_check_adds_little_to_a_restart_switch`, on this container.
"""

from __future__ import annotations

import asyncio
import copy
import time

import pytest

pytest.importorskip("aiohttp")
from aiohttp.test_utils import TestClient, TestServer  # noqa: E402

import json  # noqa: E402

from sushi_rig import agent as agent_module, midi_listener, patchbay  # noqa: E402
from sushi_rig.agent import Agent, Switching, SwitchRefused, _restart_switch_check  # noqa: E402
from sushi_rig.rig import RigError, check_rig, compile_named_rig  # noqa: E402

from rig_fixtures import whole_plugins  # noqa: E402

from sushi_rig.agent import Outcome  # noqa: E402
from test_agent import FakeRunner, RigLive  # noqa: E402
from ui_fake import MACHINE_FILE, RIG_FILE  # noqa: E402

# Compiles, and cannot be wired: a stereo channel on guitar-in, one port with
# no `mono_to_stereo` in MACHINE_FILE. The patchbay's refusal, not the compiler's.
WIDE = (RIG_FILE.replace("name: electric_board", "name: wide")
        .replace("  input: guitar-in\n  width: mono", "  input: guitar-in\n  width: stereo"))
# Wires on MACHINE_FILE (keys-in is one port with `mono_to_stereo`), and its
# board on another role is a restart: refused only when keys-in is unplugged.
KEYS = (RIG_FILE.replace("name: electric_board", "name: keys")
        .replace("  input: guitar-in\n  width: mono", "  input: keys-in\n  width: stereo"))
ALL_PORTS = ["capture_AUX0", "capture_AUX1", "capture_AUX2", "capture_AUX4", "capture_AUX5"]


def graph(captures=tuple(ALL_PORTS)):
    """A pw-dump of the interface MACHINE_FILE names, with `captures` plugged in."""
    objects = [{"id": 1, "type": "PipeWire:Interface:Node",
                "info": {"props": {"node.name": "iface", "node.description": "iface"}}}]
    ports = [(p, "out") for p in captures] + [("playback_FL", "in"), ("playback_FR", "in")]
    for n, (port, direction) in enumerate(ports, start=2):
        objects.append({"id": n, "type": "PipeWire:Interface:Port", "info": {"props": {
            "node.id": 1, "port.name": port, "port.alias": f"iface:{port}", "port.direction": direction}}})
    return json.dumps(objects)


@pytest.fixture(autouse=True)
def live_graph(monkeypatch):
    """The real check, against the test's own graph (every port plugged in
    unless a test unplugs one), rather than conftest's that passes."""
    seen = {"dump": graph()}
    monkeypatch.setattr(agent_module, "_restart_switch_check", _restart_switch_check)
    monkeypatch.setattr(patchbay, "read_pw_dump", lambda timeout=None: seen["dump"])
    return seen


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
    (rigs / "keys.yaml").write_text(KEYS)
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
    compile_named_rig("wide", root, machine)  # a switch's compile: passes
    with pytest.raises(RigError, match=r"wide\.yaml cannot be wired on this machine:") as caught:
        check_rig("wide", root, machine, dump=graph())
    assert "guitar-in" in str(caught.value)
    check_rig("keys", root, machine, dump=graph())  # a rig that wires is not refused


def refused_once(reason):
    """The stereo problem said once, not again for the hidden tuner track
    on the same role (#426's review, L1)."""
    assert reason.count("engine channel(s)") == 1, reason
    assert "(0, 1)" in reason and "(6, 7)" not in reason


def test_a_switch_from_the_page_to_a_rig_that_cannot_be_wired_is_refused_and_nothing_stops(root):
    agent, world, fake, runner = make_agent(root)
    state, reading = copy.deepcopy(world.state), fake.reading()
    status, body = call(agent, "POST", "/rig/switch", json={"config_name": "wide"})
    assert status == 409 and body["code"] == "rig_problem", body
    assert "not switched to wide, which would not come up: wide.yaml cannot be wired on this machine" in body["reason"]
    assert body["reason"].endswith("Nothing was stopped: electric_board plays on."), body["reason"]
    refused_once(body["reason"])
    untouched(world, fake, runner, state, reading)


def test_a_restart_switch_to_a_rig_whose_device_is_unplugged_is_refused_and_nothing_stops(root, live_graph):
    """#426's review, M3: wired offline the rig passes; its keys-in is not
    in the graph, which `up` would find once the running rig was down."""
    live_graph["dump"] = graph([p for p in ALL_PORTS if p != "capture_AUX2"])
    agent, world, fake, runner = make_agent(root)
    state, reading = copy.deepcopy(world.state), fake.reading()
    status, body = call(agent, "POST", "/rig/switch", json={"config_name": "keys"})
    assert status == 409 and body["code"] == "rig_problem", body
    assert "not switched to keys, which would not come up" in body["reason"]
    assert "no live port with alias 'iface:capture_AUX2'" in body["reason"], body["reason"]
    untouched(world, fake, runner, state, reading)
    # Plugged in, the same switch goes ahead, by restart.
    live_graph["dump"] = graph()
    status, body = call(agent, "POST", "/rig/switch", json={"config_name": "keys"})
    assert body.get("code") != "rig_problem" and runner.calls and runner.calls[0][0] == "down", (body, runner.calls)


def test_a_check_that_fails_another_way_is_a_refusal_too(root, monkeypatch):
    """Whatever the check raises refuses the switch, said, the running rig
    playing: not a 500 with the rig half-switched."""
    def broken(name, root, machine):
        raise ValueError("a graph that will not parse")

    monkeypatch.setattr(agent_module, "_restart_switch_check", broken)
    agent, world, fake, runner = make_agent(root)
    state, reading = copy.deepcopy(world.state), fake.reading()
    status, body = call(agent, "POST", "/rig/switch", json={"config_name": "keys"})
    assert status == 409 and body["code"] == "rig_problem", body
    assert "ValueError: a graph that will not parse" in body["reason"]
    untouched(world, fake, runner, state, reading)


def without_vocal_in(root):
    """The machine file edited by hand since the rig started: a role the
    running rig is wired with taken out."""
    path = root / "machines" / "box.yaml"
    path.write_text(path.read_text().replace('  vocal-in: ["iface:capture_AUX1"]\n', ""))
    assert "vocal-in" not in path.read_text()


def test_a_live_switch_is_not_held_up_by_a_machine_file_edited_since_the_rig_started(root, live_graph):
    """#426's review, M1: a live switch wires nothing, so the check is not
    asked of it. Same channels, so live; refused, every pedal Next was."""
    agent, world, fake, runner = make_agent(root)
    without_vocal_in(root)
    live_graph["dump"] = "not a graph: a live switch must not read it"
    status, body = call(agent, "POST", "/rig/switch", json={"config_name": "vocal_only"})
    assert status == 200 and body["ok"] and body["how"] == "live", body
    assert runner.calls == []


def test_a_save_as_the_running_rig_is_not_held_up_by_a_machine_file_edited_since(root):
    """#426's review, M2: nothing restarts, so it compiles as it did."""
    agent, world, fake, runner = make_agent(root)
    without_vocal_in(root)
    status, body = call(agent, "POST", "/rig/save", json={"name": "copy_of_board"})
    assert status == 200 and body.get("recorded") is not False, body
    assert (root / "config" / "rigs" / "copy_of_board.yaml").exists()
    assert world.state["config_name"] == "copy_of_board"
    assert runner.calls == []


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
    """A revert's switch goes through `_switch_held` too."""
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


def test_the_check_adds_little_to_a_restart_switch(root, capsys):
    """Measured, not asserted tight: the check is a second compile and the
    wiring against a parsed graph. Printed for the report; held under a
    bound so a check that slept or spawned would show. The pw-dump itself,
    a subprocess on the rig, is not in it."""
    machine = root / "machines" / "box.yaml"
    dump = graph()

    def best(run):
        times = []
        for _ in range(30):
            began = time.perf_counter()
            run()
            times.append(time.perf_counter() - began)
        return min(times), sorted(times)[len(times) // 2]

    bare = best(lambda: compile_named_rig("keys", root, machine))
    checked = best(lambda: check_rig("keys", root, machine, dump=dump))
    with capsys.disabled():
        print(f"\ncompile alone: best {bare[0] * 1000:.2f} ms, median {bare[1] * 1000:.2f} ms; "
              f"the check (compiled and wired against the graph): best {checked[0] * 1000:.2f} ms, "
              f"median {checked[1] * 1000:.2f} ms")
    assert checked[0] - bare[0] < 0.05


# --------------------------------------------------------------------------- #
# #426's follow-up
# --------------------------------------------------------------------------- #

def octave_on(root):
    """electric_board with its octave on: a switch to it is live, one
    bypass step, and wires as electric_board does."""
    path = root / "config" / "rigs" / "octave_on.yaml"
    path.write_text(RIG_FILE.replace("name: electric_board", "name: octave_on").replace("    bypassed: true\n", ""))
    return "octave_on"


def refusing(monkeypatch, why="octave_on.yaml cannot be wired on this machine:\n  a port went (test)"):
    asked = []

    def check(name, root, machine):
        asked.append(name)
        raise RigError(why)

    monkeypatch.setattr(agent_module, "_restart_switch_check", check)
    return asked


def test_a_live_switch_that_fails_part_way_into_a_rig_that_would_not_come_up_restarts_the_rig_it_was(
        root, monkeypatch):
    """L2: a live switch that fails part way restarts into the next rig.
    Asked first, as a restart switch is: that `up` would refuse it, so the
    rig it was is restarted instead, at once, rather than a `down`, a
    failed `up` and then the fallback, and the answer says so."""
    name = octave_on(root)
    asked = refusing(monkeypatch)
    agent, world, fake, runner = make_agent(root)
    fake.fail, fake.fail_on = RuntimeError("Sushi went away (test)"), "set_bypass"
    status, body = call(agent, "POST", "/rig/switch", json={"config_name": name})
    assert asked == [name], "asked only after the live switch failed"
    assert body["ok"] is False and body["switched_back"] is True and body["code"] == "rig_problem", body
    assert [c[0] for c in runner.calls] == ["down", "up"], runner.calls
    assert "electric_board" in " ".join(runner.calls[1]) and name not in " ".join(runner.calls[1]), runner.calls
    assert "its live switch failed part way" in body["reason"] and "Sushi went away (test)" in body["reason"]
    assert "a port went (test)." in body["reason"]
    assert "So the rig it was is restarted instead of octave_on: electric_board was restarted, and plays." \
        in body["reason"], body["reason"]
    assert body["entry"]["args"]["not_switched_to"] == name


def test_a_live_switch_that_sent_nothing_into_a_rig_that_would_not_come_up_stops_nothing(root, monkeypatch):
    """L2: failed before any step was planned (Sushi could not be read):
    Sushi is as it was, so nothing is restarted, as for a switch decided
    as a restart that the check refuses."""
    name = octave_on(root)
    refusing(monkeypatch)
    agent, world, fake, runner = make_agent(root)
    state = copy.deepcopy(world.state)
    fake.fail = RuntimeError("Sushi would not answer (test)")
    status, body = call(agent, "POST", "/rig/switch", json={"config_name": name})
    assert status == 409 and body["code"] == "rig_problem", body
    assert runner.calls == [] and world.state == state
    assert "its live switch failed" in body["reason"] and "would not come up by restart" in body["reason"]
    assert body["reason"].endswith("Nothing was stopped: electric_board plays on."), body["reason"]


def test_a_live_switch_that_fails_into_a_rig_that_comes_up_restarts_into_it_as_before(root, monkeypatch):
    name = octave_on(root)
    agent, world, fake, runner = make_agent(root)
    fake.fail, fake.fail_on = RuntimeError("Sushi went away (test)"), "set_bypass"
    status, body = call(agent, "POST", "/rig/switch", json={"config_name": name})
    assert "switched_back" not in body, body
    assert [c[0] for c in runner.calls[:2]] == ["down", "up"] and name in " ".join(runner.calls[1]), runner.calls


def test_a_refusal_says_the_rig_it_leaves_is_not_playing_when_it_is_not(root):
    """L3: `rig.nothing_stopped`'s words, as a restart's refusal says them:
    "plays on" only when the rig's Sushi is alive."""
    agent, world, fake, runner = make_agent(root)
    described = world.described

    def silent():
        out = described()
        out["children"]["sushi"]["alive"] = False
        return out

    agent.describe = silent
    status, body = call(agent, "POST", "/rig/switch", json={"config_name": "wide"})
    assert status == 409 and body["code"] == "rig_problem", body
    assert body["reason"].endswith(
        "Nothing was stopped, but electric_board is NOT playing: sushi (pid 11) is not running."), body["reason"]
    assert "plays on" not in body["reason"]


def test_a_problem_that_ends_with_a_question_takes_no_stray_full_stop(root, monkeypatch):
    """L4: the patchbay asks "is this its current name?"; the refusal
    read "…name?. Nothing was stopped"."""
    refusing(monkeypatch, "keys.yaml cannot be wired on this machine:\n  no port iface:capture_AUX9: "
                          "is this its current name?")
    agent, world, fake, runner = make_agent(root)
    status, body = call(agent, "POST", "/rig/switch", json={"config_name": "keys"})
    assert status == 409 and body["code"] == "rig_problem", body
    assert "is this its current name? Nothing was stopped: electric_board plays on." in body["reason"], body["reason"]
    assert "?." not in body["reason"]


# --------------------------------------------------------------------------- #
# #442's review
# --------------------------------------------------------------------------- #

class StepRunner(FakeRunner):
    """`down` and `up` answered each as a test says: `fails`, a command's
    first word to the stderr it fails with."""

    def __init__(self, fails=None):
        super().__init__()
        self.fails = dict(fails or {})

    async def __call__(self, args):
        self.calls.append(list(args))
        if args[0] in self.fails:
            return Outcome(False, 1, "", self.fails[args[0]] + "\n")
        return Outcome(True, 0, f"{args[0]} done\n", "")


def failing_part_way(root, monkeypatch, *, runner=None, second_step=False):
    """A live switch into octave_on that fails at its octave's bypass, the
    restart check refusing octave_on. With `second_step`, the delay is
    bypassed first (bypass on goes first), so one step of two is applied."""
    name = octave_on(root)
    if second_step:
        path = root / "config" / "rigs" / f"{name}.yaml"
        path.write_text(path.read_text().replace(
            "  - name: delay\n    uri: http://drobilla.net/plugins/mda/Delay\n",
            "  - name: delay\n    uri: http://drobilla.net/plugins/mda/Delay\n    bypassed: true\n", 1))
    refusing(monkeypatch)
    agent, world, fake, _ = make_agent(root)
    if runner is not None:
        agent.run = runner
    original = fake.set_bypass

    def set_bypass(connection, processor, bypassed):
        if processor == "octave":
            raise RuntimeError("Sushi went away (test)")
        return original(connection, processor, bypassed)

    fake.set_bypass = set_bypass
    return name, agent, world, fake


def test_a_switch_back_whose_down_fails_with_no_step_applied_says_sushi_may_hold_part(root, monkeypatch):
    runner = StepRunner({"down": "could not stop the group (test)"})
    name, agent, world, fake = failing_part_way(root, monkeypatch, runner=runner)
    status, body = call(agent, "POST", "/rig/switch", json={"config_name": name})
    assert body["switched_back"] is True and body["half_switched"] is True, body
    assert [c[0] for c in runner.calls] == ["down"], "no up after a down that failed"
    reason = body["reason"]
    assert ("So electric_board was to be restarted, but it could not be taken down (could not stop the group "
            "(test)): the rig is HALF-SWITCHED. Sushi may hold part of octave_on under electric_board's name") \
        in reason, reason
    assert "restarted instead" not in reason and "still holds" not in reason


def test_a_switch_back_whose_down_fails_after_a_step_says_how_many_were_applied(root, monkeypatch):
    runner = StepRunner({"down": "could not stop the group (test)"})
    name, agent, world, fake = failing_part_way(root, monkeypatch, runner=runner, second_step=True)
    status, body = call(agent, "POST", "/rig/switch", json={"config_name": name})
    assert body["half_switched"] is True and body["applied"] == 1 and len(body["plan"]) == 2, body
    assert "1 of 2 steps were applied, so Sushi holds part of octave_on" in body["reason"], body["reason"]


def test_a_switch_back_whose_up_fails_says_nothing_is_running(root, monkeypatch):
    """L1 and L4: the old rig taken down and its `up` failing leaves no rig:
    said, with how to start one."""
    runner = StepRunner({"up": "the interface went away (test)"})
    name, agent, world, fake = failing_part_way(root, monkeypatch, runner=runner)
    status, body = call(agent, "POST", "/rig/switch", json={"config_name": name})
    assert body["switched_back"] is True and "half_switched" not in body, body
    assert [c[0] for c in runner.calls] == ["down", "up"] and "electric_board" in " ".join(runner.calls[1])
    assert ("So electric_board was to be restarted instead, but it was taken down and its up failed "
            "(the interface went away (test)): nothing is running. POST /rig/up starts a rig.") in body["reason"], \
        body["reason"]


def test_a_switch_back_and_a_refusal_with_nothing_sent_name_the_take_they_finished(root, monkeypatch):
    """L2: the take recording was finished before the live switch, as before
    any switch: "Nothing was stopped" alone would hide it."""
    async def finish(origin, by):
        return {"name": "riff-idea", "by": by, "problems": []}

    name = octave_on(root)
    refusing(monkeypatch)
    agent, world, fake, runner = make_agent(root)
    monkeypatch.setattr(agent, "_finish_take", finish)
    fake.fail = RuntimeError("Sushi would not answer (test)")
    status, body = call(agent, "POST", "/rig/switch", json={"config_name": name})
    assert status == 409 and runner.calls == [], body
    assert body["reason"].endswith("Nothing was stopped: electric_board plays on. The take 'riff-idea' that was "
                                   "recording was finished first, as before any switch: start another to go on "
                                   "recording."), body["reason"]
    name, agent, world, fake = failing_part_way(root, monkeypatch)
    monkeypatch.setattr(agent, "_finish_take", finish)
    status, body = call(agent, "POST", "/rig/switch", json={"config_name": name})
    assert body["switched_back"] is True and "The take 'riff-idea' that was recording was finished first" \
        in body["reason"], body["reason"]


def test_a_failed_live_switch_with_no_rig_to_go_back_to_restarts_into_the_next(root, monkeypatch):
    """L3: with no rig to bring back (`fallback_arguments` None) and steps
    sent, the restart into the next rig is all there is: it goes ahead, as
    before, though the check refuses it."""
    monkeypatch.setattr(agent_module, "fallback_arguments", lambda state: None)
    name, agent, world, fake = failing_part_way(root, monkeypatch)
    runner = agent.run
    status, body = call(agent, "POST", "/rig/switch", json={"config_name": name})
    assert "switched_back" not in body, body
    assert [c[0] for c in runner.calls[:2]] == ["down", "up"] and name in " ".join(runner.calls[1]), runner.calls


def test_a_failed_live_switch_with_no_rig_to_go_back_to_and_nothing_sent_stops_nothing(root, monkeypatch):
    """#442's review, L3, the other half: no rig to go back to and nothing
    sent is the refusal with nothing sent (nothing to go back from), and
    its 409 carries the take the switch finished."""
    async def finish(origin, by):
        return {"name": "riff-idea", "by": by, "problems": []}

    monkeypatch.setattr(agent_module, "fallback_arguments", lambda state: None)
    name = octave_on(root)
    refusing(monkeypatch)
    agent, world, fake, runner = make_agent(root)
    monkeypatch.setattr(agent, "_finish_take", finish)
    state = copy.deepcopy(world.state)
    fake.fail = RuntimeError("Sushi would not answer (test)")
    status, body = call(agent, "POST", "/rig/switch", json={"config_name": name})
    assert status == 409 and body["code"] == "rig_problem", body
    assert runner.calls == [] and world.state == state
    assert "Nothing was stopped: electric_board plays on." in body["reason"], body["reason"]
    assert body["take"] == {"name": "riff-idea", "by": "switch", "problems": []}, body
