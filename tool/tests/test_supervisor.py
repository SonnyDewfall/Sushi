"""The agent's supervisor (#29): the agent starts the rig's children, holds
their process group, notices a crash and stops what it holds.

The children are fake, the processes are not. Every command the plan names is
swapped for a Python that sleeps (or exits, for a crash), started for real into
a real process group led by the real holder, so what these pin -- that the
group is the holder's and not the agent's, that `down` takes every member,
that an exit is seen and a stop is not taken for one, that the state file
`status` reads is the one the agent wrote -- is the kernel's answer and not a
mock's. Standing in: Sushi's gRPC, qpwgraph's retries, the patchbay check and
the amp's knobs, which need the rig's own programs.

NOT covered, and not claimed: starting real Sushi, qpwgraph or Carla
this way, under PipeWire. That is the check MANIFEST.md
describes.

Everything a test starts is killed by its recorded process group at the end,
never by pattern.
"""

from __future__ import annotations

import asyncio
import json
import dataclasses
import os
import re
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from sushi_rig import rig, supervisor as supervisor_module
from sushi_rig import state as state_file
from sushi_rig.procs import pgid_alive
from sushi_rig.rig import QUANTUM, Launch, plan_children
from sushi_rig.supervisor import (
    Outcome, Supervisor, World, crash_message, exit_record, parse_lifecycle,
)

SLEEPER = [sys.executable, "-c", "import time; time.sleep(60)"]
QUICK_STEPS = ((signal.SIGINT, 1.0), (signal.SIGKILL, 1.0))


def crasher(code: int, after: float = 0.3) -> list[str]:
    return [sys.executable, "-c", f"import sys, time; time.sleep({after}); sys.exit({code})"]


def crash_when(go: Path, code: int) -> list[str]:
    """A child that exits with `code` once `go` exists, so a test makes it
    crash while the rig is up whatever the start took. A timed crasher
    raced the start: `crasher(3, after=0.3)` read as a start's exit on a
    slow CI runner (PR #200), and does on master too with a start 0.35 s
    slower."""
    return [sys.executable, "-c",
            f"import os, sys, time\nwhile not os.path.exists({str(go)!r}): time.sleep(0.02)\nsys.exit({code})"]


class Spawner:
    """`World.spawn` for real, with each command the plan names swapped for a
    stand-in: a sleeper unless `scripts` says otherwise for that program. The
    holder (this Python) runs as itself. Records what it was asked to start
    (`asked`, a refused command too), every process it started (`started`),
    and each of those with the command it was started for (`spawned`): after
    a refusal, `asked` has one more than `started`, so the two cannot be
    paired by position."""

    def __init__(self, scripts: dict[str, list[str]] | None = None) -> None:
        self.scripts = scripts or {}
        self.asked: list[tuple[list[str], int]] = []
        self.started: list[subprocess.Popen] = []
        self.spawned: list[tuple[list[str], subprocess.Popen]] = []
        self.refuse: set[str] = set()

    def __call__(self, command, *, cwd, env, log, process_group):
        command = list(command)
        self.asked.append((command, process_group))
        if command[0] in self.refuse:
            raise FileNotFoundError(2, "No such file or directory", command[0])
        real = command if command[0] == sys.executable else self.scripts.get(command[0], SLEEPER)
        proc = supervisor_module._spawn(real, cwd=cwd, env=env, log=log, process_group=process_group)
        self.started.append(proc)
        self.spawned.append((command, proc))
        return proc

    def commands(self) -> list[str]:
        return [command[0] for command, _ in self.asked]


@pytest.fixture
def world(runtime, tmp_path, monkeypatch):
    """A World whose processes are stand-ins, a real state file in a private
    runtime dir, and teardown that kills every group a test left behind.
    A restart's check before `down` (`rig.check_rig`, compiling and wiring
    the rig against the live graph) stands in as passing, as the patchbay
    check does; a test of the check says otherwise."""
    monkeypatch.setattr(rig, "port_is_open", lambda *a, **k: False)
    monkeypatch.setattr(rig, "check_rig", lambda name, root, machine_file=None, **kw: {})
    spawner = Spawner()
    asked: list[dict] = []
    root = tmp_path / "checkout"
    (root / "config").mkdir(parents=True)
    config = root / "config" / "t.json"
    config.write_text("{}")

    def launch(name="t", *, children=None, **over):
        plan = children if children is not None else plan_children(root, config)
        fields = dict(
            root=root, config_name=name, config=config, children=plan,
            amp_model=None, amp_values={}, amp_requested=False,
            amp_model_requested=None, rig_source=None, machine_file=None,
        )
        fields.update(over)
        return Launch(**fields)

    state = {"launch": launch}

    def prepare(config_name, *, amp, amp_model, warn, visualiser_tap):
        # The tap asked for is recorded as asked for; whether it is planned is
        # the test's (a plan of its own, through `launch(children=...)`).
        asked.append(dict(config_name=config_name, amp=amp,
                          amp_model=amp_model, visualiser_tap=visualiser_tap))
        return state["launch"](config_name, visualiser_tap_requested=visualiser_tap)

    def launch_qpwgraph(child, root, env, logs, process_group=None):
        return spawner(child["command"], cwd=root, env=env, log=logs / "qpwgraph.log",
                       process_group=process_group)

    made = World(
        prepare=prepare, spawn=spawner, launch_qpwgraph=launch_qpwgraph,
        keep_qpwgraph=lambda proc, *a, **k: proc,
        sushi_ready=lambda alive: True,
        link_problems=lambda plan, root, running, rig_run: [],
        replay_amp=lambda values: None, shutdown_steps=QUICK_STEPS, watch_interval=0.05,
        link_tap=lambda config: [],
        # No test asks this machine's PipeWire (B2d): Sushi is in the graph.
        graph_look=lambda: None,
    )
    made_ns = type("W", (), {})()
    made_ns.world, made_ns.spawner, made_ns.asked, made_ns.state, made_ns.root = (
        made, spawner, asked, state, root)
    yield made_ns
    for proc in spawner.started:
        try:
            os.killpg(proc.pid, signal.SIGKILL) if os.getpgid(proc.pid) == proc.pid else proc.kill()
        except (ProcessLookupError, PermissionError):
            pass
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            pass


def run(coro):
    return asyncio.run(coro)


async def settle_until(condition, seconds: float = 5.0) -> None:
    deadline = asyncio.get_running_loop().time() + seconds
    while not condition():
        if asyncio.get_running_loop().time() > deadline:
            raise AssertionError("timed out waiting")
        await asyncio.sleep(0.02)


def as_rig_of_channels(monkeypatch, world):
    """`prepare_rig` and `compile_named_rig` give back `world.root`'s
    config/t.json as rig t's compiled config, with no live graph or machine
    file: every `up` is a rig of channels since the v1 configs were retired
    (#218), and these tests are about the plugin check and the refusals of
    `prepare_launch`, not the wiring (test_rig.py's)."""
    import json

    def compile_named(name, root, machine_file=None):
        return json.loads((root / "config" / f"{name}.json").read_text())

    monkeypatch.setattr(rig, "compile_named_rig", compile_named)
    monkeypatch.setattr(rig, "check_rig", lambda name, root, machine_file=None, **kw: compile_named(name, root))
    monkeypatch.setattr(rig, "prepare_rig", lambda name, root, runtime, **kw: {
        "config": root / "config" / f"{name}.json", "patchbay": None, "source": f"config/rigs/{name}.yaml",
        "warnings": [], "machine": None})


# --------------------------------------------------------------------------- #
# The decisions, pure
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("body, command", [
    ({"config_name": "guitar_vocal"}, "up"),
    ({"config_name": "x", "rig": True, "tuner": False, "amp": False,
      "amp_model": "Some Amp.nam"}, "up"),
    ({"config_name": "x", "visualiser_tap": False}, "up"),
    (None, "down"),
    ({"force": True}, "down"),
    ({}, "restart"),
    ({"amp": True}, "restart"),
])
def test_the_steps_the_agent_plans_are_read_back_as_they_were_meant(body, command):
    """`parse_lifecycle` is `lifecycle_arguments` backwards, so a route, a
    Program Change switch and whatever else calls `_run_lifecycle` with CLI
    arguments get the supervisor call those arguments mean."""
    agent = pytest.importorskip("sushi_rig.agent")
    parsed_command, options = parse_lifecycle(agent.lifecycle_arguments(command, body))
    assert parsed_command == command
    if command == "up":
        body = body or {}
        assert options == {
            "config_name": body["config_name"],
            "amp": body.get("amp", True), "amp_model": body.get("amp_model"), "machine": None,
            "visualiser_tap": body.get("visualiser_tap", True),
        }
    elif command == "down":
        assert options == {"force": bool((body or {}).get("force"))}
    else:
        assert options == ({"amp": True} if body.get("amp") else {})


def test_a_machine_file_the_agent_carries_is_read_back_as_up_s_machine():
    """A switch by restart passes the run's machine file (`switch_steps`),
    which only the agent supplies, never a request; it reaches `up` intact."""
    agent = pytest.importorskip("sushi_rig.agent")
    args = agent.lifecycle_arguments("up", {"config_name": "x", "rig": True}, machine="/m/stage.yaml")
    assert args == ["up", "x", "--machine", "/m/stage.yaml"]
    assert parse_lifecycle(args) == ("up", {"config_name": "x",
                                            "amp": True, "amp_model": None, "machine": "/m/stage.yaml",
                                            "visualiser_tap": True})
    with pytest.raises(agent.AgentError, match="an absolute path"):
        agent.lifecycle_arguments("up", {"config_name": "x"}, machine="m/stage.yaml")
    assert "--machine" not in agent.lifecycle_arguments("up", {"config_name": "x", "machine": "/etc/x"}), \
        "a request's body never names one"


@pytest.mark.parametrize("args", [
    [], ["shell"], ["up"], ["up", "--headless"], ["up", "x", "--headless"], ["up", "x", "--rig"], ["up", "x", "--force"],
    ["up", "x", "--amp-model"],
    ["down", "--headless"], ["restart", "now"], ["restart", "--amp", "--amp"], ["restart", "--no-amp"],
])
def test_anything_else_is_not_a_lifecycle_step(args):
    with pytest.raises(ValueError):
        parse_lifecycle(args)


def test_an_exit_by_signal_is_named_and_the_message_says_nothing_was_done():
    record = exit_record("amp", 4003, -11, at="t", phase="running", config_name="board",
                         log=Path("/x/amp.log"))
    assert record["signal"] == "SIGSEGV"
    message = crash_message(record)
    assert "amp (pid 4003) was killed by SIGSEGV while it was up in board" in message
    assert "/x/amp.log" in message
    assert "Not restarted" in message and "POST /rig/restart" in message
    assert exit_record("fmit", 5, 3, at="t", phase="startup", config_name="b", log=None)["signal"] is None


# --------------------------------------------------------------------------- #
# up: the agent holds the group, and status reads what it wrote
# --------------------------------------------------------------------------- #

def test_up_starts_what_plan_children_plans_in_one_group_the_agent_holds(world, capsys):
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        outcome = await supervisor.up("t")
        assert outcome.ok, outcome
        held = supervisor.held
        groups = {os.getpgid(child.proc.pid) for child in held.children.values()}
        assert groups == {held.pgid}, "every child is in the holder's group"
        assert held.pgid != os.getpgrp(), "and that group is not the agent's own"
        assert os.getpgid(held.holder.pid) == held.holder.pid, "the holder leads it"
        assert os.getsid(held.holder.pid) == os.getsid(0), "in the agent's session, so it can be joined"
        await supervisor.down()
        return outcome

    outcome = run(go())
    planned = [c["command"][0] for c in plan_children(
        world.root, world.root / "config" / "t.json")]
    assert world.spawner.commands() == [sys.executable, *planned], "the holder, then the plan, in order"
    assert "Rig up: t\n" in outcome.stdout
    assert world.asked == [dict(config_name="t", amp=True,
                                amp_model=None, visualiser_tap=True)]


def test_the_state_file_the_agent_writes_round_trips_through_status(world, capsys):
    """Same shape as the forked supervisor's: `liveness` says running, and
    `status` and `describe_rig` read it with no change to either."""
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t")).ok
        recorded = state_file.read_state()
        described = rig.describe_rig()
        rig.status()
        await supervisor.down()
        return recorded, described

    recorded, described = run(go())
    assert recorded["supervisor_pid"] == recorded["pgid"], "the holder is the supervisor of record"
    assert set(recorded) == set(rig.state_record(
        world.state["launch"](), supervisor_pid=2, pgid=2, children={}, log_dir=Path("l"),
        started_at="s"))
    assert "mode" not in recorded and "tuner_requested" not in recorded
    assert described["verdict"] == "running"
    assert set(described["children"]) == {"qpwgraph", "sushi"}
    assert all(child["alive"] for child in described["children"].values())
    printed = capsys.readouterr().out
    assert printed.startswith("t, up ")
    assert f"  group      {recorded['pgid']}" in printed
    assert "(DEAD)" not in printed
    assert recorded["visualiser_tap_requested"] is True, "what was asked for, as the amp's is"
    assert rig.restart_arguments(recorded) == ("t", {
        "amp": False, "amp_model": None, "machine": None,
        "visualiser_tap": True})


def test_a_second_up_is_refused_by_the_state_file_the_agent_wrote(world, monkeypatch):
    """Not a check of the agent's own: `prepare_launch` refuses a second rig,
    and the agent's rig is a rig like any other to it."""
    world.world = dataclasses.replace(world.world, prepare=rig.prepare_launch)
    monkeypatch.setattr(rig, "checkout_root", lambda: world.root)
    as_rig_of_channels(monkeypatch, world)
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        first = await supervisor.up("t", amp=False)
        second = await supervisor.up("t", amp=False)
        await supervisor.down()
        return first, second

    first, second = run(go())
    assert first.ok, first
    assert not second.ok and "a rig is already running" in second.reason


def test_an_up_through_the_agent_whose_plugins_are_not_all_in_plugins_is_refused_in_ups_words(
        world, monkeypatch, tmp_path):
    """#188, through the agent's own route with the real supervisor and the
    real `prepare_launch`: the page's Start and `sushi-rig up` with an agent
    running both come this way. Refused before anything starts (409), the
    reason the one `up --direct` prints, and the CLI exits 1 with it."""
    pytest.importorskip("aiohttp")
    import json

    from aiohttp.test_utils import TestClient, TestServer

    from rig_fixtures import declaring, fake_lv2_system
    from sushi_rig import agent_client
    from sushi_rig.agent import Agent

    calf = "http://calf.sourceforge.net/plugins/EnvelopeFilter"
    gate = "http://hippie.lt/lv2/gate"
    (world.root / "config" / "t.json").write_text(json.dumps(
        {"tracks": [{"name": "lead", "plugins": [{"name": "gate", "uri": gate}, {"name": "filter", "uri": calf}]}]}))
    declaring(world.root / "plugins", "abGate", gate)
    multiarch = fake_lv2_system(tmp_path, monkeypatch)
    declaring(multiarch, "calf", calf)
    world.world = dataclasses.replace(world.world, prepare=rig.prepare_launch)
    monkeypatch.setattr(rig, "checkout_root", lambda: world.root)
    as_rig_of_channels(monkeypatch, world)
    agent = Agent(supervisor=Supervisor(world.world, say=lambda m: None))

    async def go():
        async with TestClient(TestServer(agent.app())) as client:
            up = await client.post("/rig/up", json={"config_name": "t", "tuner": False,
                                                    "amp": False})
            answer = up.status, await up.json()
            agent._executor.shutdown(wait=True)
            return answer

    status, body = run(go())
    assert status == 409 and body["ok"] is False, body
    plugins = world.root / "plugins"
    assert body["reason"].splitlines() == [
        f"t was not started: 1 plugin(s) it loads are not in {plugins}, the only folder Sushi loads plugins "
        "from (LV2_PATH), so Sushi would quit at startup saying only \"Failed to load tracks from the Json "
        "config file\":",
        f"  {calf}: installed in {multiarch}, which `sushi-rig plugins add` copies from",
        "Nothing was started. To fix it, run this, then start the rig again:",
        "  sushi-rig plugins add",
    ]
    assert world.spawner.asked == [], "nothing was started, not even the holder"
    assert state_file.read_state() is None
    code, _, said = agent_client.lifecycle_result(status, body)
    assert code == 1 and calf in said


# --------------------------------------------------------------------------- #
# A crash is noticed and said, and nothing is restarted
# --------------------------------------------------------------------------- #

def test_a_child_that_crashes_is_reported_and_not_restarted(world):
    world.spawner.scripts["qpwgraph"] = crash_when(world.root / "go", 3)
    lines: list[str] = []
    supervisor = Supervisor(world.world, say=lines.append)

    async def go():
        assert (await supervisor.up("t")).ok
        (world.root / "go").touch()  # the crash, once the rig is up
        await settle_until(lambda: supervisor.crashed)
        await asyncio.sleep(0.3)  # long enough for a restart, if there were one
        described = supervisor.describe()
        await supervisor.down()
        return described

    described = run(go())
    [crash] = described["crashed"]
    assert (crash["name"], crash["returncode"], crash["phase"]) == ("qpwgraph", 3, "running")
    assert crash["log"].endswith("qpwgraph.log")
    assert described["holds"]["children"]["qpwgraph"] == {
        "pid": crash["pid"], "running": False, "returncode": 3}
    assert described["holds"]["children"]["sushi"]["running"] is True
    assert world.spawner.commands().count("qpwgraph") == 1, "principle 9: nothing restarted it"
    assert any("qpwgraph" in line and "Not restarted" in line for line in lines), "and it was said"


def test_a_child_killed_from_outside_is_a_crash_named_by_its_signal(world):
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t")).ok
        os.kill(supervisor.held.children["sushi"].proc.pid, signal.SIGKILL)
        await settle_until(lambda: supervisor.crashed)
        crashed = list(supervisor.crashed)
        await supervisor.down()
        return crashed

    [crash] = run(go())
    assert crash["name"] == "sushi" and crash["signal"] == "SIGKILL"


def test_a_crash_shows_in_health(world):
    """Through the agent's own route, with the real supervisor behind it."""
    pytest.importorskip("aiohttp")
    from aiohttp.test_utils import TestClient, TestServer

    from sushi_rig.agent import Agent

    world.spawner.scripts["qpwgraph"] = crash_when(world.root / "go", 255)
    supervisor = Supervisor(world.world, say=lambda m: None)
    agent = Agent(supervisor=supervisor)

    async def go():
        async with TestClient(TestServer(agent.app())) as client:
            up = await client.post("/rig/up", json={"config_name": "t"})
            assert up.status == 200, await up.text()
            (world.root / "go").touch()  # the crash, once the rig is up
            await settle_until(lambda: supervisor.crashed)
            health = await (await client.get("/health")).json()
            down = await client.post("/rig/down")
            assert down.status == 200
            after = await (await client.get("/health")).json()
            agent._executor.shutdown(wait=True)
            return health, after

    health, after = run(go())
    seen = health["agent"]["supervisor"]
    assert [c["name"] for c in seen["crashed"]] == ["qpwgraph"]
    assert seen["crashed"][0]["returncode"] == 255
    assert seen["holds"]["state"] == "up"
    assert health["rig"]["running"] is True
    assert health["rig"]["children"]["qpwgraph"]["alive"] is False, "describe_rig sees it too"
    assert after["agent"]["supervisor"]["holds"] is None
    assert [c["name"] for c in after["agent"]["supervisor"]["crashed"]] == ["qpwgraph"], \
        "still readable after the down that followed it"
    assert after["rig"]["running"] is False


def test_an_optional_child_that_dies_at_start_is_a_warning_and_a_crash(world):
    world.spawner.scripts["qpwgraph"] = crasher(1, after=0.0)

    gone: list[bool] = []  # what each wait saw: asserted below, where nothing swallows it

    def slow_ready(alive):
        gone.append(_gone(world, "qpwgraph"))  # gone during startup, however slow the machine
        return True

    world.world = dataclasses.replace(world.world, sushi_ready=slow_ready)
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        outcome = await supervisor.up("t")
        crashed = list(supervisor.crashed)
        await supervisor.down()
        return outcome, crashed

    outcome, crashed = run(go())
    assert gone == [True], "the stand-in was waited for, and exited"
    assert outcome.ok
    assert "warning: qpwgraph exited during startup (status 1)" in outcome.stderr
    assert [(c["name"], c["phase"]) for c in crashed] == [("qpwgraph", "startup")]


def _with_sleep_lock(world) -> None:
    """The world's launches plan the sleep lock, as `prepare_launch` does."""
    launch = world.state["launch"]
    world.state["launch"] = lambda name="t", **over: launch(name, children=plan_children(
        world.root, world.root / "config" / "t.json", sleep_lock=True), **over)


def test_the_sleep_lock_is_held_in_the_rigs_group_and_down_releases_it(world):
    """The sleep lock (B6) is started first, in the group the agent holds,
    and lasts as long as the rig: `down` stops it with the rest, and that is
    not a crash. A stand-in sleeper for `systemd-inhibit`."""
    _with_sleep_lock(world)
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        outcome = await supervisor.up("t")
        held = supervisor.held
        lock = held.children["sleep-lock"].proc
        in_group = os.getpgid(lock.pid) == held.pgid
        alive = lock.poll() is None
        await supervisor.down()
        return outcome, lock, in_group, alive, list(supervisor.crashed)

    outcome, lock, in_group, alive, crashed = run(go())
    assert outcome.ok, outcome
    assert world.spawner.commands()[:3] == [sys.executable, "systemd-inhibit", "qpwgraph"]
    assert in_group and alive
    assert lock.poll() is not None, "released by down"
    assert crashed == []


def test_a_sleep_lock_logind_refuses_leaves_a_rig_that_plays_and_says_the_machine_may_sleep(world):
    """`systemd-inhibit` exits at once when logind refuses the lock (polkit,
    or no logind): the rig comes up all the same, with a warning. The exit
    is not a crash, which the page shows as a rig broken with a Restart
    that could not help (the review of #339): it is `sleep_lock_lost`, in
    CHILD_ROLES's words, and said once on stderr."""
    _with_sleep_lock(world)
    world.spawner.scripts["systemd-inhibit"] = crasher(1, after=0.0)

    gone: list[bool] = []  # what each wait saw: asserted below, where nothing swallows it

    def slow_ready(alive):
        gone.append(_gone(world, "systemd-inhibit"))  # gone during startup, however slow the machine
        return True

    world.world = dataclasses.replace(world.world, sushi_ready=slow_ready)
    said: list[str] = []
    supervisor = Supervisor(world.world, say=said.append)

    async def go():
        outcome = await supervisor.up("t")
        playing = supervisor.held.children["sushi"].proc.poll() is None
        described = supervisor.describe()
        await supervisor.down()
        return outcome, playing, described

    outcome, playing, described = run(go())
    assert gone == [True], "the stand-in was waited for, and exited"
    assert outcome.ok and playing
    assert "warning: sleep-lock exited during startup (status 1)" in outcome.stderr
    assert described["crashed"] == [] and described["problems"] == []
    record = described["sleep_lock_lost"]
    assert (record["name"], record["phase"]) == ("sleep-lock", "startup")
    assert record["label"] == "the sleep lock (systemd-inhibit)"
    assert record["means"].startswith("the sound is unaffected, but nothing now stops this machine sleeping")
    [line] = [s for s in said if s.startswith("sleep-lock")]
    assert "exited with status 1" in line and "The rig plays on" in line, line


def test_a_sleep_lock_that_goes_while_the_rig_plays_is_not_a_crash(world):
    """The lock killed, or logind restarted, after the rig is up: the same
    as a lock refused at the start, `sleep_lock_lost`, not a crash, and
    pushed to the pages as a crash is (`changed`). A `down` that works
    forgets it (#339's re-review: /health said an old run's loss after a
    stop), and so does the next start."""
    _with_sleep_lock(world)
    supervisor = Supervisor(world.world, say=lambda m: None)
    pushed: list[object] = []
    supervisor.changed = lambda: pushed.append(supervisor.sleep_lock_lost)

    async def go():
        assert (await supervisor.up("t")).ok
        lock = supervisor.held.children["sleep-lock"].proc
        lock.kill()
        for _ in range(100):
            if supervisor.sleep_lock_lost:
                break
            await asyncio.sleep(0.05)
        described = supervisor.describe()
        assert (await supervisor.down()).ok
        stopped = supervisor.sleep_lock_lost
        again = await supervisor.up("t")
        lock = supervisor.held.children["sleep-lock"].proc
        lock.kill()
        for _ in range(100):
            if supervisor.sleep_lock_lost:
                break
            await asyncio.sleep(0.05)
        await supervisor.down()  # forgotten by the stop; the start must forget it too
        supervisor.sleep_lock_lost = {"name": "sleep-lock"}
        third = await supervisor.up("t")
        forgotten = supervisor.sleep_lock_lost
        await supervisor.down()
        return described, stopped, again, third, forgotten

    described, stopped, again, third, forgotten = run(go())
    assert described["crashed"] == []
    assert described["sleep_lock_lost"]["name"] == "sleep-lock"
    assert described["sleep_lock_lost"]["phase"] != "startup"
    assert any(isinstance(p, dict) and p.get("name") == "sleep-lock" for p in pushed), pushed
    assert stopped is None, "a down that worked forgets it"
    assert again.ok and third.ok and forgotten is None


def test_a_sleep_lock_that_cannot_be_started_is_a_warning_not_a_failed_start(world):
    """No `systemd-inhibit` on the machine: the rig is up without the lock,
    and `up` warns of it."""
    _with_sleep_lock(world)
    world.spawner.refuse.add("systemd-inhibit")
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        outcome = await supervisor.up("t")
        await supervisor.down()
        return outcome

    outcome = run(go())
    assert outcome.ok, outcome
    assert "warning: sleep-lock did not start" in outcome.stderr


def test_a_failed_start_does_not_list_the_sleep_locks_exit_beside_its_cause(world):
    """A start that fails for another reason, with the lock refused by
    logind too: the failure is the reason, and the lock is not among the
    children said to have exited while starting, as if it were a cause."""
    _with_sleep_lock(world)
    world.spawner.scripts["systemd-inhibit"] = crasher(1, after=0.0)

    gone: list[bool] = []  # what each wait saw: asserted below, where nothing swallows it

    def never(alive):
        gone.append(_gone(world, "systemd-inhibit"))  # gone while starting, so it could be listed: it must not be
        return False

    world.world = dataclasses.replace(world.world, sushi_ready=never)
    supervisor = Supervisor(world.world, say=lambda m: None)
    outcome = run(supervisor.up("t"))
    assert gone == [True], "the stand-in was waited for, and exited"
    assert not outcome.ok
    assert "Sushi's gRPC never came up" in outcome.reason
    assert "sleep-lock" not in outcome.stderr, outcome.stderr


# --------------------------------------------------------------------------- #
# The power hold (Sonny's crackle of 22 Dec)
# --------------------------------------------------------------------------- #

# A stand-in for `powerprofilesctl launch` and the daemon behind it. The
# daemon is a folder: `base` is the profile set by hand, each `hold-<pid>`
# a hold its holder took. The daemon's interface says a hold lasts "until
# either the caller quits, "ReleaseProfile" is called, or the
# "ActiveProfile" is changed by the user" (power.py), so a hold counts only
# while its holder runs (`ppd_look`), and a change by hand drops them all
# (`set_by_hand`). No folder is no daemon; a `refuse` file is polkit
# refusing the hold. Both exit at once, as `powerprofilesctl` does when
# HoldProfile fails, before running its command. A hold is written under
# another name and moved into place, as the daemon answers whole: written
# where it is read, it was there empty for a moment, and a look then failed
# on it (JSONDecodeError, 3 runs in 40 under load).
FAKE_POWERPROFILESCTL = """
import json, os, sys, time
daemon = sys.argv[1]
if not os.path.isdir(daemon):
    sys.stderr.write("GDBus.Error:org.freedesktop.DBus.Error.ServiceUnknown\\n")
    sys.exit(1)
if os.path.exists(os.path.join(daemon, "refuse")):
    sys.stderr.write("GDBus.Error:org.freedesktop.DBus.Error.AccessDenied\\n")
    sys.exit(1)
writing = os.path.join(daemon, f".writing-{os.getpid()}")
with open(writing, "w") as f:
    json.dump({"app": "sushi-rig", "profile": "performance", "reason": "a rig is up"}, f)
os.replace(writing, os.path.join(daemon, f"hold-{os.getpid()}"))
time.sleep(3600)
"""


def _running(pid: int) -> bool:
    """Whether `pid` runs: not gone, and not a zombie nobody has reaped."""
    try:
        return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0] != "Z"
    except (OSError, IndexError):
        return False


def ppd_look(daemon: Path):
    """What the stand-in daemon answers, as `power.look` would read it:
    the holds whose holder still runs, and the profile they make (a
    power-saver hold wins, as the daemon's interface says)."""
    from sushi_rig import power

    holds = tuple(power.Hold(**json.loads(f.read_text())) for f in sorted(daemon.glob("hold-*"))
                  if _running(int(f.name.removeprefix("hold-"))))
    base = (daemon / "base").read_text()
    profiles = {h.profile for h in holds}
    active = "power-saver" if "power-saver" in profiles else "performance" if profiles else base
    return power.Look(active, holds)


def set_by_hand(daemon: Path, profile: str) -> None:
    """`powerprofilesctl set <profile>`: every hold dropped, its holder left running."""
    (daemon / "base").write_text(profile)
    for hold in daemon.glob("hold-*"):
        hold.unlink()


def _with_power_hold(world, base: str = "power-saver", *, daemon: bool = True) -> Path:
    """The world's launches plan the sleep lock and the power hold, as
    `prepare_launch` does, and its `powerprofilesctl` is the stand-in,
    over a daemon whose profile set by hand is `base` (none at all when
    not `daemon`). The daemon's folder."""
    folder = world.root / "ppd"
    if daemon:
        folder.mkdir()
        (folder / "base").write_text(base)
    launch = world.state["launch"]
    world.state["launch"] = lambda name="t", **over: launch(name, children=plan_children(
        world.root, world.root / "config" / "t.json", sleep_lock=True, power_hold=True), **over)
    world.spawner.scripts["powerprofilesctl"] = [sys.executable, "-c", FAKE_POWERPROFILESCTL, str(folder)]
    return folder


def _gone(world, *command: str, timeout: float = 10.0) -> bool:
    """Block until the stand-in started last for `command` (the first words
    of what was asked, e.g. "pw-jack", "carla") has exited, for a step that
    must come after it, in place of a sleep long enough for it to have gone.
    Never reaped here (`WNOWAIT`), so the agent sees the exit as its own; the
    agent's watch may have reaped it already, and then its Popen has the code
    (or will have, a moment after `waitid` says there is no such child). One
    that never exits is left to the test's own assertions, after `timeout`.
    Whether it exited is returned, for the test to assert where nothing
    swallows it; with nothing started for `command`, which every caller has
    started by then, that is False at once, not after `timeout`."""
    procs = [proc for asked, proc in world.spawner.spawned if asked[:len(command)] == list(command)]
    if not procs:
        return False
    proc = procs[-1]
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if proc.returncode is not None:
            return True  # the agent reaped it
        try:
            if os.waitid(os.P_PID, proc.pid, os.WEXITED | os.WNOWAIT | os.WNOHANG) is not None:
                return True
        except ChildProcessError:
            pass  # being reaped by the agent this moment: its code comes next
        time.sleep(0.01)
    return False


def test_gone_waits_on_the_command_it_is_given_after_a_refused_spawn(tmp_path):
    """A refused spawn is asked and never started: `_gone` still waits on
    the process started for the command it names, not on the one beside it
    by position."""
    spawner = Spawner(scripts={"quick": [sys.executable, "-c", "pass"]})
    spawner.refuse.add("refused")
    made = type("W", (), {"spawner": spawner})()
    def spawn(command):
        return spawner(command, cwd=tmp_path, env=dict(os.environ), log=None, process_group=None)

    with pytest.raises(FileNotFoundError):
        spawn(["refused"])
    slow, quick = spawn(["slow"]), spawn(["quick"])
    try:
        assert len(spawner.asked) == len(spawner.started) + 1, "the refusal is asked, not started"
        assert [c for c, _ in spawner.spawned] == [["slow"], ["quick"]]
        assert _gone(made, "quick") is True, "the quick one exits"
        assert _gone(made, "slow", timeout=0.3) is False, "the slow one is still running"
        assert _gone(made, "never") is False, "nothing was started for it: not taken for gone"
        assert slow.poll() is None
    finally:
        for proc in (slow, quick):
            proc.kill()
            proc.wait()


async def _held_until(what, timeout: float = 5.0):
    """`what()` once it is truthy, or its last answer after `timeout`."""
    deadline = time.monotonic() + timeout
    while not (said := what()) and time.monotonic() < deadline:
        await asyncio.sleep(0.02)
    return said


def test_the_power_hold_holds_performance_while_the_rig_is_up_and_down_puts_back_what_was_set(world):
    """Up holds performance, in the rig's own group, after the sleep lock;
    `down` lets it go with the rest, not as a crash, and the profile set
    before (power-saver, as Sonny's laptop was) is back."""
    daemon = _with_power_hold(world, "power-saver")
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        outcome = await supervisor.up("t")
        held = supervisor.held
        hold = held.children["power-hold"].proc
        in_group = os.getpgid(hold.pid) == held.pgid
        during = await _held_until(lambda: ppd_look(daemon).profile == "performance" and ppd_look(daemon))
        stopped = await supervisor.down()
        after = await _held_until(lambda: ppd_look(daemon).profile == "power-saver" and ppd_look(daemon))
        return outcome, in_group, during, stopped, after, list(supervisor.crashed), supervisor.power_hold_lost

    outcome, in_group, during, stopped, after, crashed, lost = run(go())
    assert outcome.ok, outcome
    assert world.spawner.commands()[:4] == [sys.executable, "systemd-inhibit", "powerprofilesctl", "qpwgraph"]
    assert in_group
    assert during and during.ours(), during
    assert stopped.ok and after and after.holds == (), after
    assert crashed == [] and lost is None


def test_the_power_hold_is_let_go_when_the_rig_dies_without_a_down(world):
    """Never left in performance after a crash: the hold's holder is a
    member of the rig's group, so a rig killed whole, with no `down`,
    takes the hold with it, and the daemon puts the profile back."""
    daemon = _with_power_hold(world, "balanced")
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t")).ok
        held = await _held_until(lambda: ppd_look(daemon).ours())
        os.killpg(supervisor.held.pgid, signal.SIGKILL)
        after = await _held_until(lambda: ppd_look(daemon).profile == "balanced" and ppd_look(daemon))
        await supervisor.down()
        return held, after

    held, after = run(go())
    assert held
    assert after and after.holds == (), after


def test_a_power_hold_kept_over_a_restart_is_held_again_by_the_new_group(world):
    """`restart` is a `down` and an `up`: the old group's hold goes with it
    and the new group holds performance again."""
    daemon = _with_power_hold(world, "power-saver")
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t")).ok
        first = supervisor.held.children["power-hold"].proc.pid
        restarted = await supervisor.restart()
        second = supervisor.held.children["power-hold"].proc
        after = await _held_until(lambda: ppd_look(daemon).ours() and ppd_look(daemon))
        out = restarted, first, second.pid, second.poll(), after
        await supervisor.down()
        return out

    restarted, first, second, polled, after = run(go())
    assert restarted.ok, restarted
    assert first != second and polled is None
    assert after and after.profile == "performance"


def test_a_power_hold_refused_leaves_a_rig_that_plays_and_up_says_how_to_set_it_by_hand(world):
    """Polkit refuses the hold (it allows it only to an active local
    session): `powerprofilesctl` exits at once. The rig comes up all the
    same, the exit is `power_hold_lost`, not a crash, and `up` says what
    it costs with the command that sets the profile by hand."""
    daemon = _with_power_hold(world, "power-saver")
    (daemon / "refuse").write_text("")

    gone: list[bool] = []  # what each wait saw: asserted below, where nothing swallows it

    def slow_ready(alive):
        # Ready once the hold has gone, so that it went during startup: a
        # 0.3 s sleep was not always long enough on a loaded machine, and
        # the exit then came after.
        gone.append(_gone(world, "powerprofilesctl"))
        return True

    world.world = dataclasses.replace(world.world, sushi_ready=slow_ready)
    said: list[str] = []
    supervisor = Supervisor(world.world, say=said.append)

    async def go():
        outcome = await supervisor.up("t")
        playing = supervisor.held.children["sushi"].proc.poll() is None
        described = supervisor.describe()
        await supervisor.down()
        return outcome, playing, described

    outcome, playing, described = run(go())
    assert gone == [True], "the stand-in was waited for, and exited"
    assert outcome.ok and playing, outcome
    assert "warning: power-hold exited during startup (status 1)" in outcome.stderr
    assert "the performance power profile is not held" in outcome.stderr
    assert "`powerprofilesctl set performance`" in outcome.stderr
    assert described["crashed"] == [] and described["problems"] == []
    assert described["sleep_lock_lost"] is None
    record = described["power_hold_lost"]
    assert (record["name"], record["phase"]) == ("power-hold", "startup")
    assert record["label"] == "the power hold (powerprofilesctl)"
    assert "`powerprofilesctl set performance`" in record["means"]
    assert ppd_look(daemon).profile == "power-saver"


def test_no_power_profiles_daemon_leaves_a_rig_that_plays_and_says_so(world):
    """No daemon on the system bus: the hold exits at once, as a refused
    one does. A rig that plays, a warning, no crash."""
    _with_power_hold(world, daemon=False)

    gone: list[bool] = []  # what each wait saw: asserted below, where nothing swallows it

    def slow_ready(alive):
        gone.append(_gone(world, "powerprofilesctl"))  # gone during startup, however slow the machine
        return True

    world.world = dataclasses.replace(world.world, sushi_ready=slow_ready)
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        outcome = await supervisor.up("t")
        described = supervisor.describe()
        await supervisor.down()
        return outcome, described

    outcome, described = run(go())
    assert gone == [True], "the stand-in was waited for, and exited"
    assert outcome.ok, outcome
    assert "warning: power-hold exited during startup (status 1)" in outcome.stderr
    assert described["crashed"] == [] and described["power_hold_lost"]["name"] == "power-hold"


def test_no_powerprofilesctl_is_a_warning_that_says_it_is_not_installed(world):
    """`powerprofilesctl` missing: the rig is up without the hold, and `up`
    says why and how to set the profile by hand."""
    _with_power_hold(world)
    world.spawner.refuse.add("powerprofilesctl")
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        outcome = await supervisor.up("t")
        await supervisor.down()
        return outcome

    outcome = run(go())
    assert outcome.ok, outcome
    assert "warning: power-hold did not start" in outcome.stderr
    assert "`powerprofilesctl` is not installed" in outcome.stderr
    assert "`powerprofilesctl set performance`" in outcome.stderr


def test_a_power_hold_that_goes_while_the_rig_plays_is_not_a_crash_and_a_down_forgets_it(world):
    """The holder killed after the rig is up: `power_hold_lost`, not a
    crash, pushed to the pages, the daemon's profile put back. A `down`
    that works forgets it. A change by hand drops the hold but leaves its
    holder running: that is /health's `power` look to say, not this."""
    daemon = _with_power_hold(world, "power-saver")
    supervisor = Supervisor(world.world, say=lambda m: None)
    pushed: list[object] = []
    supervisor.changed = lambda: pushed.append(supervisor.power_hold_lost)

    async def go():
        assert (await supervisor.up("t")).ok
        await _held_until(lambda: ppd_look(daemon).ours())
        set_by_hand(daemon, "balanced")
        await asyncio.sleep(0.3)
        by_hand = supervisor.power_hold_lost, supervisor.held.children["power-hold"].proc.poll(), ppd_look(daemon)
        supervisor.held.children["power-hold"].proc.kill()
        lost = await _held_until(lambda: supervisor.power_hold_lost)
        described = supervisor.describe()
        assert (await supervisor.down()).ok
        return by_hand, lost, described, supervisor.power_hold_lost

    by_hand, lost, described, after = run(go())
    assert by_hand[0] is None and by_hand[1] is None, "dropped by hand: the holder runs on"
    assert by_hand[2].profile == "balanced" and not by_hand[2].ours()
    assert lost["name"] == "power-hold" and lost["phase"] != "startup"
    assert described["crashed"] == [] and described["power_hold_lost"] == lost
    assert any(isinstance(p, dict) and p.get("name") == "power-hold" for p in pushed), pushed
    assert after is None, "a down that worked forgets it"


def test_a_failed_start_does_not_list_the_power_holds_exit_beside_its_cause(world):
    """A start that fails for another reason, the hold refused too: the
    hold is not among the children said to have exited while starting."""
    daemon = _with_power_hold(world)
    (daemon / "refuse").write_text("")

    gone: list[bool] = []  # what each wait saw: asserted below, where nothing swallows it

    def never(alive):
        gone.append(_gone(world, "powerprofilesctl"))  # gone while starting, so it could be listed: it must not be
        return False

    world.world = dataclasses.replace(world.world, sushi_ready=never)
    supervisor = Supervisor(world.world, say=lambda m: None)
    outcome = run(supervisor.up("t"))
    assert gone == [True], "the stand-in was waited for, and exited"
    assert not outcome.ok
    assert "Sushi's gRPC never came up" in outcome.reason
    assert "power-hold" not in outcome.stderr, outcome.stderr


# --------------------------------------------------------------------------- #
# down and restart act on what the agent holds
# --------------------------------------------------------------------------- #

def test_down_stops_every_member_and_is_not_a_crash(world):
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t")).ok
        pgid = supervisor.held.pgid
        outcome = await supervisor.down()
        return pgid, outcome

    pgid, outcome = run(go())
    assert outcome.ok, outcome
    assert outcome.stdout == "Stopping t...\nRig offline.\n"
    assert not pgid_alive(pgid)
    assert all(proc.poll() is not None for proc in world.spawner.started)
    assert supervisor.crashed == [] and supervisor.held is None
    assert state_file.read_state() is None


def test_a_down_abandoned_at_the_time_limit_leaves_the_rig_watched(world, monkeypatch):
    """A `down` that hangs past the limit is cancelled mid-await. The rig it
    did not stop is still playing, so a crash after it must still be seen:
    left marked as stopping, every exit would pass as part of the stop."""
    release = threading.Event()
    real_down = rig.down

    def hangs(*args, **kwargs):
        release.wait(30)
        return 1

    world.spawner.scripts["qpwgraph"] = crash_when(world.root / "go", 3)
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        try:
            assert (await supervisor.up("t")).ok
            monkeypatch.setattr(supervisor_module.rig_module, "down", hangs)
            supervisor.timeout = 0.3
            outcome = await supervisor.run(["down"])
            assert outcome.abandoned, outcome
            assert supervisor.held is not None and not supervisor.held.stopping
            (world.root / "go").touch()  # the crash, after the abandoned down
            await settle_until(lambda: supervisor.crashed)  # qpwgraph's, after the abandoned down
            return supervisor.crashed
        finally:
            release.set()
            monkeypatch.setattr(supervisor_module.rig_module, "down", real_down)
            supervisor.timeout = 30
            await supervisor.down()

    [crash] = run(go())
    assert crash["name"] == "qpwgraph"


def test_down_stops_the_held_rig_even_with_its_state_file_gone(world):
    """What the agent holds, it stops: a deleted rig.json does not leave a
    rig playing that `down` cannot reach."""
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t")).ok
        pgid = supervisor.held.pgid
        state_file.clear_state()
        return pgid, await supervisor.down()

    pgid, outcome = run(go())
    assert outcome.ok and not pgid_alive(pgid)


def test_down_with_nothing_held_is_the_clis_down_through_the_state_file(world):
    supervisor = Supervisor(world.world, say=lambda m: None)
    outcome = run(supervisor.down())
    assert outcome == Outcome(True, 0, "No rig is running.\n", "")


def test_restart_brings_back_what_was_asked_for_in_a_new_group(world):
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t", amp=False)).ok
        first = supervisor.held.pgid
        outcome = await supervisor.restart()
        second = supervisor.held.pgid
        await supervisor.down()
        return first, second, outcome

    first, second, outcome = run(go())
    assert outcome.ok, outcome
    assert first != second and not pgid_alive(first)
    assert outcome.stdout.startswith("Restarting t...\nStopping t...\nRig offline.\n")
    assert "Rig up: t\n" in outcome.stdout
    assert world.asked[0] == world.asked[1] == dict(
        config_name="t", amp=False, amp_model=None, visualiser_tap=True)


def test_a_muted_rig_restarts_muted(world):
    """Mute all (#224): the agent keeps `muted` in the state file, and a
    restart asks `up` for the master muted, so the new Sushi is silent from
    its first sample and the state file it writes still says so."""
    asked = []
    base = world.world.prepare

    def prepare(config_name, *, muted=False, **kwargs):
        asked.append(muted)
        return dataclasses.replace(base(config_name, **kwargs), muted=muted)

    supervisor = Supervisor(dataclasses.replace(world.world, prepare=prepare), say=lambda m: None)

    async def go():
        assert (await supervisor.up("t", amp=False)).ok
        state_file.write_state({**state_file.read_state(), "muted": True})  # as `Agent._mute_all` keeps it
        assert (await supervisor.restart()).ok
        after = state_file.read_state()
        await supervisor.down()
        return after

    after = run(go())
    assert asked == [False, True]
    assert after["muted"] is True


def test_a_muted_rig_restarts_muted_from_the_held_record_when_the_state_file_is_gone(world):
    """PR #258's review: a restart falls back to the agent's own record of
    the rig it holds when the state file is gone, and that record keeps Mute
    all as the agent sets it (`keep_muted`)."""
    asked = []
    base = world.world.prepare

    def prepare(config_name, *, muted=False, **kwargs):
        asked.append(muted)
        return dataclasses.replace(base(config_name, **kwargs), muted=muted)

    supervisor = Supervisor(dataclasses.replace(world.world, prepare=prepare), say=lambda m: None)

    async def go():
        assert (await supervisor.up("t", amp=False)).ok
        supervisor.keep_muted(True)
        assert supervisor.held.record["muted"] is True and supervisor.held.launch.muted is True
        state_file.clear_state()
        assert (await supervisor.restart()).ok
        supervisor.keep_muted(False)
        record = dict(supervisor.held.record)
        await supervisor.down()
        return record

    record = run(go())
    assert asked == [False, True]
    assert "muted" not in record


def test_a_rig_following_a_setlist_restarts_following_it_at_its_song(world):
    """#224: `up --setlist NAME --song N` records the setlist in the state
    file, the agent moves its song there as C steps on, and a restart asks
    `up` for it at the song it is on, as it asks for Mute all."""
    asked = []
    base = world.world.prepare

    def prepare(config_name, *, setlist=None, song=0, **kwargs):
        asked.append((setlist, song))
        return dataclasses.replace(base(config_name, **kwargs), setlist=setlist, song=song)

    supervisor = Supervisor(dataclasses.replace(world.world, prepare=prepare), say=lambda m: None)

    async def go():
        assert (await supervisor.run(["up", "t", "--no-amp", "--setlist", "gig", "--song", "2"])).ok
        first = state_file.read_state()
        state_file.write_state({**first, "setlist": {"name": "gig", "song": 3}})  # as the agent keeps it
        assert (await supervisor.restart()).ok
        after = state_file.read_state()
        await supervisor.down()
        return first, after

    first, after = run(go())
    assert first["setlist"] == {"name": "gig", "song": 2}
    assert asked == [("gig", 2), ("gig", 3)]
    assert after["setlist"] == {"name": "gig", "song": 3}


def test_the_held_record_keeps_the_setlist_for_a_restart_without_a_state_file(world):
    asked = []
    base = world.world.prepare

    def prepare(config_name, *, setlist=None, song=0, **kwargs):
        asked.append((setlist, song))
        return dataclasses.replace(base(config_name, **kwargs), setlist=setlist, song=song)

    supervisor = Supervisor(dataclasses.replace(world.world, prepare=prepare), say=lambda m: None)

    async def go():
        assert (await supervisor.up("t", amp=False)).ok
        supervisor.keep_setlist(("gig", 1))
        state_file.clear_state()
        assert (await supervisor.restart()).ok
        record = dict(supervisor.held.record)
        await supervisor.down()
        return record

    record = run(go())
    assert asked == [(None, 0), ("gig", 1)]
    assert record["setlist"] == {"name": "gig", "song": 1}


@pytest.fixture
def sigint_ignored():
    """This process started with SIGINT ignored, as an agent started from a
    script, a service wrapper or a background job of a non-interactive shell
    is, and as pytest itself then is (#236). Put back after the test."""
    before = signal.signal(signal.SIGINT, signal.SIG_IGN)
    try:
        yield
    finally:
        signal.signal(signal.SIGINT, before)


def test_a_restart_by_an_agent_started_with_sigint_ignored_stops_its_children_at_sigint(world, sigint_ignored):
    """A child inherited the ignored SIGINT, so `down`'s escalation (the
    real one, `rig.down`'s SHUTDOWN_STEPS) waited out its SIGINT step, 3 s,
    on every restart. Each child now starts with SIGINT at its default."""
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t", amp=False)).ok
        children = {name: child.proc for name, child in supervisor.held.children.items()}
        started = time.monotonic()
        outcome = await supervisor.restart()
        took = time.monotonic() - started
        await supervisor.down()
        return children, outcome, took

    children, outcome, took = run(go())
    assert outcome.ok, outcome
    # Each died of SIGINT: by the signal, or with status 1 when it came while
    # the stand-in's Python was still starting. Not of a later step's.
    assert {name: proc.returncode for name, proc in children.items()
            if proc.returncode not in (-signal.SIGINT, 1)} == {}, "each child honoured the polite signal"
    assert took < rig.SHUTDOWN_STEPS[0][1], f"waited out the SIGINT step: {took:.2f}s"


def test_restart_with_the_amp_on_brings_the_amp_to_a_run_started_without_it(world):
    """`restart --amp` (#246): a run started with --no-amp keeps it through a
    plain restart; this one asks `up` for the amp, the rest as asked before."""
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t", amp=False)).ok
        assert (await supervisor.restart()).ok
        outcome = await supervisor.run(["restart", "--amp"])
        await supervisor.down()
        return outcome

    outcome = run(go())
    assert outcome.ok, outcome
    assert [a["amp"] for a in world.asked] == [False, False, True]
    assert world.asked[2] == dict(
        config_name="t", amp=True, amp_model=None, visualiser_tap=True)


def test_up_quantum_reaches_sushis_environment_and_restarts_keep_it(world):
    """`up --quantum N` (8 Dec 2026, the default 128): asked of `prepare`,
    set on Sushi as `PIPEWIRE_QUANTUM`, recorded in the state file, kept by
    a plain restart, replaced by `restart --quantum`."""
    asked: list = []
    envs: list = []

    def prepare(config_name, *, amp, amp_model, warn, visualiser_tap, quantum=None):
        asked.append(quantum)
        planned = QUANTUM if quantum is None else quantum
        return world.state["launch"](config_name, children=plan_children(
            world.root, world.root / "config" / "t.json", quantum=planned),
            quantum=planned, quantum_requested=quantum)

    spawn = world.world.spawn

    def spawning(command, **kwargs):
        if list(command[:2]) == ["pw-jack", "./sushi"]:
            envs.append(kwargs["env"].get("PIPEWIRE_QUANTUM"))
        return spawn(command, **kwargs)

    supervisor = Supervisor(dataclasses.replace(world.world, prepare=prepare, spawn=spawning),
                            say=lambda m: None)

    async def go():
        assert (await supervisor.run(["up", "t", "--quantum", "64"])).ok
        recorded = [state_file.read_state()["quantum"]]
        assert (await supervisor.run(["restart"])).ok
        recorded.append(state_file.read_state()["quantum"])
        assert (await supervisor.run(["restart", "--quantum", "256"])).ok
        assert (await supervisor.run(["restart"])).ok
        recorded.append(state_file.read_state()["quantum"])
        await supervisor.down()
        assert (await supervisor.up("t")).ok
        recorded.append(state_file.read_state()["quantum"])
        await supervisor.down()
        return recorded

    recorded = run(go())
    assert asked == [64, 64, 256, 256, None]
    assert envs == ["64/48000", "64/48000", "256/48000", "256/48000", f"{QUANTUM}/48000"]
    assert recorded == [64, 64, 256, QUANTUM]


def test_a_restart_whose_up_would_refuse_is_refused_before_down_and_the_rig_plays_on(world, monkeypatch, tmp_path):
    """Review of PR #198: the agent's restart took the rig down, then `up`
    refused it for a plugin plugins/ lacked, and left no rig. Now the
    restart's rig is checked first (`rig.restart_plugins_refusal`) and the
    one running is left as it was."""
    import json
    import shutil

    from rig_fixtures import declaring, fake_lv2_system

    calf = "http://calf.sourceforge.net/plugins/EnvelopeFilter"
    (world.root / "config" / "t.json").write_text(json.dumps(
        {"tracks": [{"name": "lead", "plugins": [{"name": "filter", "uri": calf}]}]}))
    bundle = declaring(world.root / "plugins", "calf", calf)
    fake_lv2_system(tmp_path, monkeypatch)
    monkeypatch.setattr(rig, "checkout_root", lambda: world.root)
    as_rig_of_channels(monkeypatch, world)
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t", amp=False)).ok
        held = supervisor.held
        shutil.rmtree(bundle)
        outcome = await supervisor.restart()
        still = supervisor.held is held and held.holder.poll() is None
        await supervisor.down()
        return outcome, still

    outcome, still = run(go())
    assert not outcome.ok
    assert outcome.reason.startswith(f"t was not restarted: 1 plugin(s) it loads are not in {world.root / 'plugins'}")
    assert "Nothing was stopped: t plays on." in outcome.reason
    assert still, "the running rig was left as it was"
    assert len(world.asked) == 1, "no second up"


def playing_world(world):
    """The world's rig t, its compiled config saying it plays rig file bytes
    PLAYED (`rig.stamp_source`), and a `prepare` that records what each `up`
    asked, `rig_bytes` included. Sushi's command (`pw-jack`) is refused for
    every `up` not handed those bytes once `world.fail` is set: a restart
    whose `up` fails, by a child that would not start, and whose bringing
    back the rig as it was playing works. `world.fail_back` refuses that
    too."""
    played = b"name: t\nkind: rig\n"
    (world.root / "config" / "t.json").write_text(json.dumps(rig.stamp_source({"tracks": []}, played)))
    world.fail = world.fail_back = False
    asked = []

    def prepare(config_name, *, warn, rig_bytes=None, **kwargs):
        asked.append({"config_name": config_name, "rig_bytes": rig_bytes, **kwargs})
        world.spawner.refuse.discard("pw-jack")
        if (world.fail and rig_bytes is None) or (world.fail_back and rig_bytes is not None):
            world.spawner.refuse.add("pw-jack")
        return world.state["launch"](config_name, visualiser_tap_requested=kwargs["visualiser_tap"])

    world.world = dataclasses.replace(world.world, prepare=prepare)
    return played, asked


def test_a_restart_whose_up_fails_brings_back_the_rig_that_was_playing(world):
    """The rig review of 4 Dec (B3): a restart whose `up` failed after
    `down` left no rig at all. Now the rig that was playing is brought back
    as it was playing (the bytes its compiled config records, with the
    options it ran with: no amp here, whatever `restart --amp` asked), and
    the answer is still the failure, with that said after it."""
    played, asked = playing_world(world)
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t", amp=False)).ok
        first = supervisor.held
        world.fail = True
        outcome = await supervisor.run(["restart", "--amp"])
        held = supervisor.held
        up = held is not None and held is not first and held.holder.poll() is None and held.ready
        described = rig.describe_rig()
        await supervisor.down()
        return outcome, up, described

    outcome, up, described = run(go())
    assert not outcome.ok
    assert "sushi did not start" in outcome.reason
    assert outcome.reason.endswith(rig.brought_back("t"))
    assert up, "a rig is held and up after the restart that failed"
    assert described["verdict"] == "running" and described["config_name"] == "t"
    assert [(a["amp"], a["rig_bytes"]) for a in asked] == [(False, None), (True, None), (False, played)]


def test_a_restart_whose_up_fails_counts_the_qpwgraph_of_the_rig_brought_back(world):
    """#349's review: a restart that fails and brings the rig back records
    the bringing back's qpwgraph count, as documented: it is the qpwgraph
    that now runs. The failed start's retries are each a line of the
    agent's log all the same. Each start here takes one more attempt than
    the one before, so the counts differ."""
    playing_world(world)
    counts: list[int] = []

    def keep(proc, child, root, env, logs, *, since, process_group=None, retried):
        for attempt in range(2, len(counts) + 2):
            retried(attempt, 2)
        counts.append(len(counts) + 1)
        return proc

    world.world = dataclasses.replace(world.world, keep_qpwgraph=keep)
    lines: list[str] = []
    supervisor = Supervisor(world.world, say=lines.append)

    async def go():
        assert (await supervisor.up("t", amp=False)).ok
        world.fail = True
        outcome = await supervisor.run(["restart"])
        attempts = supervisor.qpwgraph_attempts
        await supervisor.down()
        return outcome, attempts

    outcome, attempts = run(go())
    assert not outcome.ok and "so t was brought back" in outcome.reason, outcome.reason
    assert len(counts) >= 2 and attempts == counts[-1] != counts[0], (counts, attempts)
    assert len([line for line in lines if line.startswith("qpwgraph exited")]) == sum(n - 1 for n in counts)


def test_a_restart_whose_up_fails_and_whose_rig_will_not_come_back_says_both(world):
    played, asked = playing_world(world)
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t", amp=False)).ok
        world.fail = world.fail_back = True
        return await supervisor.restart()

    outcome = run(go())
    assert not outcome.ok
    assert "sushi did not start" in outcome.reason
    assert "Bringing t back as it was playing failed too: " in outcome.reason
    assert supervisor.held is None and state_file.read_state() is None
    assert [a["rig_bytes"] for a in asked] == [None, None, played]


def test_a_restart_of_a_rig_that_is_not_playing_brings_nothing_back(world, monkeypatch):
    """Only a rig that was playing is brought back: one that crashed had no
    sound to keep, and its restart's failure is said as it always was."""
    played, asked = playing_world(world)
    supervisor = Supervisor(world.world, say=lambda m: None)
    monkeypatch.setattr(rig, "restart_is_playing", lambda state: False)

    async def go():
        assert (await supervisor.up("t", amp=False)).ok
        world.fail = True
        return await supervisor.restart()

    outcome = run(go())
    assert not outcome.ok and "sushi did not start" in outcome.reason
    assert "brought back" not in outcome.reason
    assert [a["rig_bytes"] for a in asked] == [None, None]


def test_a_restart_whose_rig_cannot_be_wired_is_refused_before_down_and_the_rig_plays_on(world, monkeypatch):
    """The rig review of 4 Dec (B3): with the machine file broken, or the
    interface unplugged, the restart stopped the rig and `up` then refused
    to wire it. The wiring is now checked first (`rig.check_rig`, its own
    tests in test_rig.py), and the rig is left playing."""
    def unwireable(name, root, machine_file=None, **kw):
        raise rig.RigError(f"{name}.yaml cannot be wired on this machine:\n  role 'guitar-in': no live port")

    monkeypatch.setattr(rig, "check_rig", unwireable)
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t", amp=False)).ok
        held = supervisor.held
        outcome = await supervisor.restart()
        still = supervisor.held is held and held.holder.poll() is None
        await supervisor.down()
        return outcome, still

    outcome, still = run(go())
    assert not outcome.ok
    assert outcome.reason.startswith("t was not restarted: t.yaml cannot be wired on this machine:")
    assert "Nothing was stopped: t plays on." in outcome.reason
    assert still, "the running rig was left as it was"
    assert len(world.asked) == 1, "no second up"


def test_a_refused_restart_of_a_rig_whose_sushi_died_does_not_say_it_plays_on(world, monkeypatch):
    """Review of PR #324: the holder outlives a crash of Sushi, so "Nothing
    was stopped: t plays on." was said of a rig that was silent. What the
    watch knows of the children is said instead."""
    def unwireable(name, root, machine_file=None, **kw):
        raise rig.RigError(f"{name}.yaml cannot be wired on this machine")

    monkeypatch.setattr(rig, "check_rig", unwireable)
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t", amp=False)).ok
        sushi = supervisor.held.children["sushi"]
        os.kill(sushi.proc.pid, signal.SIGKILL)
        await settle_until(lambda: supervisor.crashed)
        outcome = await supervisor.restart()
        await supervisor.down()
        return outcome, sushi

    outcome, sushi = run(go())
    assert not outcome.ok and "plays on" not in outcome.reason
    assert (f"Nothing was stopped, but t is NOT playing: sushi (pid {sushi.proc.pid}) has exited; "
            f"its log is {sushi.log}.") in outcome.reason


def test_a_restart_whose_rig_comes_back_with_warnings_says_them_and_not_that_it_plays_on(world):
    """Review of PR #324: the bringing back's own start warnings were
    dropped, so a rig whose amp died as it came back was said to play on.
    They are said after it, kept for /health as any start's are (the
    `back` the agent reads), and "plays on" is not claimed."""
    played, asked = playing_world(world)
    prepare = world.world.prepare

    def warning_prepare(config_name, *, warn, rig_bytes=None, **kwargs):
        if rig_bytes is not None:
            warn("amp did not start (no carla): the guitar through the amp is SILENT")
        return prepare(config_name, warn=warn, rig_bytes=rig_bytes, **kwargs)

    world.world = dataclasses.replace(world.world, prepare=warning_prepare)
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t", amp=False)).ok
        world.fail = True
        outcome = await supervisor.restart()
        await supervisor.down()
        return outcome

    outcome = run(go())
    assert not outcome.ok and "plays on" not in outcome.reason
    assert outcome.reason.endswith(rig.brought_back(
        "t", warnings=["amp did not start (no carla): the guitar through the amp is SILENT"]))
    assert outcome.back is not None and outcome.back.ok
    assert "warning: amp did not start (no carla)" in outcome.back.stderr
    assert outcome.cause.startswith("sushi did not start")


def test_a_restart_whose_start_will_not_stop_brings_nothing_back_beside_it(world):
    """Review of PR #324: bringing the rig back over a start whose teardown
    left processes replaced the held group, so they ran on beside the new
    rig with /health and `down` forgetting them. Nothing is brought back;
    the group stays held and said, for `down` to stop."""
    played, asked = playing_world(world)
    world.world = dataclasses.replace(world.world, stop_group=lambda pgid, steps, poll=None: False)
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t", amp=False)).ok
        world.fail = True
        outcome = await supervisor.restart()
        described = supervisor.describe()
        stuck = supervisor.held
        again = await supervisor.down()
        return outcome, described, stuck, again

    outcome, described, stuck, again = run(go())
    assert not outcome.ok and "did NOT all stop" in outcome.reason
    assert outcome.reason.endswith(rig.not_brought_back_stuck("t", held=True))
    assert [a["rig_bytes"] for a in asked] == [None, None], "nothing brought back"
    assert stuck is not None and stuck.stuck
    assert described["holds"]["state"] == "stuck" and [p["kind"] for p in described["problems"]] == ["stuck"]
    assert again.ok and not pgid_alive(stuck.pgid)


def test_a_restart_that_brings_the_rig_back_keeps_the_failed_starts_logs_and_points_at_them(world):
    """Review of PR #324: the rig brought back wrote over the failed start's
    logs, and the failure named a sushi.log that held the healthy run's.
    They are moved to logs/failed-restart/ first (an earlier one's
    emptied), and the failure names them there."""
    played, asked = playing_world(world)
    which = world.root / "which"
    world.spawner.scripts["pw-jack"] = [
        sys.executable, "-c", f"import time; print(open({str(which)!r}).read(), flush=True); time.sleep(60)"]
    prepare = world.world.prepare

    def marking_prepare(config_name, *, warn, rig_bytes=None, **kwargs):
        which.write_text("brought back" if rig_bytes is not None else "first")
        launch = prepare(config_name, warn=warn, rig_bytes=rig_bytes, **kwargs)
        world.spawner.refuse.discard("pw-jack")  # it starts; its gRPC is what fails
        return launch

    ready = {"ok": True}

    def sushi_ready(alive):
        time.sleep(0.3)  # what it prints is in its log
        now, ready["ok"] = ready["ok"], True  # the start after a failed one comes up
        return now

    world.world = dataclasses.replace(world.world, prepare=marking_prepare, sushi_ready=sushi_ready)
    logs = world.world.log_dir()
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t", amp=False)).ok
        (logs / "failed-restart").mkdir()
        (logs / "failed-restart" / "an-earlier.log").write_text("an earlier failure's")
        ready["ok"] = False
        outcome = await supervisor.restart()
        await supervisor.down()
        return outcome

    outcome = run(go())
    kept = logs / "failed-restart"
    assert f"see {kept / 'sushi.log'}" in outcome.reason and f"see {logs / 'sushi.log'}" not in outcome.reason
    # The first line: SIGINT, as it was stopped, says more after it.
    assert (kept / "sushi.log").read_text().splitlines()[0] == "first"
    assert (logs / "sushi.log").read_text().splitlines()[0] == "brought back"
    assert not (kept / "an-earlier.log").exists()
    assert outcome.reason.endswith(rig.brought_back("t"))


def test_a_restart_abandoned_while_bringing_the_rig_back_still_says_why_it_was(world):
    """Review of PR #324: the whole restart is one LIFECYCLE_TIMEOUT, so one
    that runs out while bringing the rig back answered a 504 that lost the
    failure it was bringing it back for.

    The deadline counts from the bringing back (`DeadlineFromTheHang`): from
    the restart's start it raced the stop and the failed start before it,
    and a stall of 0.7 s in that start ended the step there, the agent
    right to say so."""
    played, asked = playing_world(world)
    prepare = world.world.prepare
    loops, answered = [], []

    def slow_back(config_name, *, warn, rig_bytes=None, **kwargs):
        if rig_bytes is not None:
            loops[0].hang()
            time.sleep(1.0)
        return prepare(config_name, warn=warn, rig_bytes=rig_bytes, **kwargs)

    world.world = dataclasses.replace(world.world, prepare=slow_back)
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        loops.append(asyncio.get_running_loop())
        assert (await supervisor.up("t", amp=False)).ok
        world.fail = True
        supervisor.timeout = 0.6
        loops[0].hold(supervisor.timeout)
        outcome = await supervisor.run(["restart"])
        # Given up while preparing the rig brought back, nothing of it started
        # yet: no teardown to time, as the start's test does. Its answer is
        # the moment, on the same clock.
        answered.append(asyncio.get_running_loop().time())
        supervisor.timeout = 30
        await asyncio.sleep(1.0)  # the abandoned bringing back gives up
        if supervisor.held is not None:
            await supervisor.down()
        return outcome

    with asyncio.Runner(loop_factory=DeadlineFromTheHang) as runner:
        outcome = runner.run(go())
    hung_at = loops[0].hung_at
    assert hung_at is not None and loops[0].held is not None, "the bringing back, its deadline held for it"
    assert outcome.abandoned
    # At the deadline, from the hang: not before it (a deadline other than
    # the one held, gone already), and under 1.0 s, the length of
    # `slow_back`'s sleep: the answer came while the prepare was still hung,
    # not once it had finished.
    (given_up,) = answered
    assert 0.6 <= given_up - hung_at < 1.0, given_up - hung_at
    assert "Before that, the restart's own start had failed, and the rig was being brought back as it was: " \
           "sushi did not start" in outcome.reason


def test_the_rig_bytes_a_restart_brings_back_are_read_before_its_up_writes_over_the_config(world):
    """Review of PR #324: `up` writes the compiled config the state file
    names, which records the bytes played; read after it, the rig brought
    back would be the one that failed."""
    played, asked = playing_world(world)
    config = world.root / "config" / "t.json"
    prepare = world.world.prepare

    def rewriting(config_name, *, warn, rig_bytes=None, **kwargs):
        if rig_bytes is None and world.fail:
            config.write_text(json.dumps(rig.stamp_source({"tracks": []}, b"name: t\nbroken: [\n")))
        return prepare(config_name, warn=warn, rig_bytes=rig_bytes, **kwargs)

    world.world = dataclasses.replace(world.world, prepare=rewriting)
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t", amp=False)).ok
        world.fail = True
        outcome = await supervisor.restart()
        await supervisor.down()
        return outcome

    outcome = run(go())
    assert outcome.back is not None
    assert [a["rig_bytes"] for a in asked] == [None, None, played]


def test_up_hands_prepare_the_rig_bytes_it_is_given(world):
    """Review of PR #324: nothing failed if `up` dropped `rig_bytes`."""
    played, asked = playing_world(world)
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t", amp=False, rig_bytes=b"name: t\n")).ok
        await supervisor.down()

    run(go())
    assert [a["rig_bytes"] for a in asked] == [b"name: t\n"]


@pytest.mark.parametrize("hung", [True, False])
def test_a_down_while_sushi_is_not_answering_kills_it_after_half_a_second(hung, world):
    """The rig review of 4 Dec (B5): a hung Sushi was given 3 s of SIGINT
    and 3 s of SIGTERM before SIGKILL. With the agent's calls to it timed
    out (`sushi_hung`), a `down` gives SIGINT half a second
    (`procs.HUNG_STEPS`). The stand-in Sushi handles SIGINT and never
    exits, as a hung one does; the control waits out the whole SIGINT."""
    world.spawner.scripts["pw-jack"] = [
        sys.executable, "-c",
        "import signal, time\nsignal.signal(signal.SIGINT, lambda *_: time.sleep(60))\ntime.sleep(60)"]
    supervisor = Supervisor(world.world, say=lambda m: None)
    supervisor.sushi_hung = lambda: hung

    async def go():
        assert (await supervisor.up("t")).ok
        await asyncio.sleep(0.3)  # its handler is in place
        started = time.monotonic()
        stopped = await supervisor.down()
        return stopped, time.monotonic() - started

    stopped, took = run(go())
    assert stopped.ok and "Rig offline." in stopped.stdout
    if hung:
        assert "Sushi is not answering" in stopped.stdout
        assert took < 2.0, f"{took:.2f}s"
    else:
        assert "Sushi is not answering" not in stopped.stdout
        assert took >= 3.0, f"the polite stop, as before: {took:.2f}s"


def test_restart_with_nothing_running_refuses_and_says_how_to_start(world):
    outcome = run(Supervisor(world.world, say=lambda m: None).restart())
    assert not outcome.ok and "nothing to restart" in outcome.reason


# --------------------------------------------------------------------------- #
# The rig outlives the agent, and the next one can stop it
# --------------------------------------------------------------------------- #

def test_the_rig_outlives_the_agent_and_the_next_agent_stops_it(world):
    lines: list[str] = []
    first = Supervisor(world.world, say=lines.append)

    async def start_then_leave():
        assert (await first.up("t")).ok
        pgid = first.held.pgid
        await first.release()
        return pgid

    pgid = run(start_then_leave())
    assert pgid_alive(pgid), "the agent's loop ended and the rig is still up"
    assert any("leaving t running" in line for line in lines)
    assert rig.describe_rig()["verdict"] == "running"

    second = Supervisor(world.world, say=lambda m: None)
    assert second.describe(rig.describe_rig())["holds"] is None
    assert "not started by this agent" in second.describe(rig.describe_rig())["note"]
    # A dead agent's children are reparented and reaped by init (or the
    # systemd user manager). Here the test process is still their parent, and
    # a zombie counts as a group member, so this thread stands in for init.
    done = threading.Event()

    def reap():
        while not done.is_set():
            for proc in world.spawner.started:
                proc.poll()
            time.sleep(0.02)

    reaper = threading.Thread(target=reap)
    reaper.start()
    try:
        outcome = run(second.down())
    finally:
        done.set()
        reaper.join()
    assert outcome.ok, outcome
    assert "Rig offline." in outcome.stdout
    assert not pgid_alive(pgid)


def test_a_holder_that_dies_alone_is_a_problem_and_the_children_are_still_judged_each_on_its_own(world):
    """A kill of the recorded supervisor pid, or the OOM killer: the rig is
    still playing, so /health must not call it stopping, and a child that
    crashes after is a crash."""
    lines: list[str] = []
    supervisor = Supervisor(world.world, say=lines.append)

    async def go():
        assert (await supervisor.up("t")).ok
        holder = supervisor.held.holder
        os.kill(holder.pid, signal.SIGKILL)
        await settle_until(lambda: supervisor.problems)
        playing = supervisor.describe()
        os.kill(supervisor.held.children["qpwgraph"].proc.pid, signal.SIGTERM)
        await settle_until(lambda: supervisor.crashed)
        later = supervisor.describe()
        verdict = rig.describe_rig()["verdict"]
        stopped = await supervisor.down()
        return playing, later, verdict, stopped

    playing, later, verdict, stopped = run(go())
    [problem] = playing["problems"]
    assert problem["kind"] == "holder_lost" and "killed by SIGKILL" in problem["message"]
    assert playing["holds"]["state"] == "up", "a playing rig is not 'stopping'"
    assert playing["holds"]["holder"]["running"] is False
    assert playing["crashed"] == []
    assert [(c["name"], c["signal"]) for c in later["crashed"]] == [("qpwgraph", "SIGTERM")]
    assert verdict == "orphaned", "status says what the state file now amounts to"
    assert stopped.ok, "down still stops the group by its id"
    assert any("group holder" in line for line in lines)


# --------------------------------------------------------------------------- #
# A start that fails leaves nothing behind
# --------------------------------------------------------------------------- #

def test_a_required_child_that_cannot_start_fails_up_and_takes_the_group_down(world):
    world.spawner.refuse.add("pw-jack")  # Sushi's command
    supervisor = Supervisor(world.world, say=lambda m: None)

    outcome = run(supervisor.up("t"))
    assert not outcome.ok and "sushi did not start" in outcome.reason
    assert all(proc.poll() is not None for proc in world.spawner.started), "what did start was stopped"
    assert state_file.read_state() is None and supervisor.held is None
    assert supervisor.crashed == [], "a teardown is not a crash"


def test_a_sushi_that_never_answers_fails_up_with_where_to_look(world):
    world.world = dataclasses.replace(world.world, sushi_ready=lambda alive: False)
    supervisor = Supervisor(world.world, say=lambda m: None)
    outcome = run(supervisor.up("t"))
    assert not outcome.ok
    assert "Sushi's gRPC never came up on 127.0.0.1:51051" in outcome.reason
    assert "sushi.log" in outcome.reason
    assert all(proc.poll() is not None for proc in world.spawner.started)
    assert state_file.read_state() is None


def test_a_refusal_keeps_the_warnings_said_before_it(world):
    def prepare(config_name, *, warn, **kwargs):
        warn("SAVE is off for t")
        raise rig.RigError("no such config: t")

    world.world = dataclasses.replace(world.world, prepare=prepare)
    outcome = run(Supervisor(world.world, say=lambda m: None).up("t"))
    assert not outcome.ok
    assert outcome.reason == "warning: SAVE is off for t\nno such config: t"
    assert world.spawner.asked == [], "nothing started for a refusal"


def test_a_bug_while_starting_still_stops_what_started(world):
    def broken(plan, root, running, rig_run):
        raise KeyError("boom")

    world.world = dataclasses.replace(world.world, link_problems=broken)
    supervisor = Supervisor(world.world, say=lambda m: None)
    with pytest.raises(KeyError):
        run(supervisor.up("t"))
    assert world.spawner.started and all(proc.poll() is not None for proc in world.spawner.started)
    assert state_file.read_state() is None


def test_a_held_rig_is_held_in_a_group_the_holder_keeps_through_the_polite_signal(world):
    """The holder dies of SIGINT at once, as the forked supervisor did; the
    group lives on while a slower member does, so `down`'s escalation (the
    CLI's, shared) is still what ends it."""
    deaf = world.root / "deaf"  # written once SIGINT is ignored, so the signal cannot win the race
    world.spawner.scripts["pw-jack"] = [
        sys.executable, "-c",
        "import signal, sys, time; signal.signal(signal.SIGINT, signal.SIG_IGN); "
        "open(sys.argv[1], 'w').close(); time.sleep(60)", str(deaf),
    ]
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t")).ok
        sushi = supervisor.held.children["sushi"].proc
        await settle_until(deaf.exists)
        outcome = await supervisor.down()
        return sushi, outcome

    sushi, outcome = run(go())
    assert outcome.ok
    # `rig.down`'s own escalation, the CLI's: SIGINT, then SIGTERM.
    assert sushi.returncode == -signal.SIGTERM, "it took the next step to end it"


# --------------------------------------------------------------------------- #
# No step holds the lifecycle lock for ever
# --------------------------------------------------------------------------- #

def test_a_preparation_that_hangs_is_abandoned_with_what_was_running(world):
    release = threading.Event()

    def hangs(config_name, **kwargs):
        release.wait(30)
        raise rig.RigError("too late to matter")

    world.world = dataclasses.replace(world.world, prepare=hangs)
    supervisor = Supervisor(world.world, say=lambda m: None, timeout=0.3)

    async def go():
        try:
            return await supervisor.run(["up", "t"])
        finally:
            release.set()  # before the loop closes, which waits for its threads

    outcome = run(go())
    assert outcome.abandoned
    assert "'up t' did not finish within 0.3s" in outcome.reason
    assert "preparing the rig (rig.prepare_launch" in outcome.reason
    assert "Nothing had been started." in outcome.reason
    assert world.spawner.asked == [] and supervisor.doing is None


class DeadlineFromTheHang(asyncio.SelectorEventLoop):
    """A loop that holds a step's deadline back until the step hangs.

    `hold(seconds)` just before the step: the first timer of that many
    seconds set after it, which is `Supervisor.run`'s (through
    `asyncio.wait`'s `call_later`), is armed only at `hang()`, for its whole
    length from then (`hung_at`). The loop's clock and every other timer are
    its own, so what the step does and waits on before it hangs runs as
    ever, however long it takes."""

    def __init__(self) -> None:
        super().__init__()
        self.holding: float | None = None
        self.held: HeldTimer | None = None
        self.hung_at: float | None = None

    def hold(self, seconds: float) -> None:
        self.holding = seconds

    def call_later(self, delay, callback, *args, context=None):
        if self.holding is not None and delay == self.holding:
            self.holding = None
            self.held = HeldTimer(self, delay, callback, args, context)
            return self.held
        return super().call_later(delay, callback, *args, context=context)

    def hang(self) -> None:
        """From the step's thread: it hangs now."""
        self.call_soon_threadsafe(self._hung)

    def _hung(self) -> None:
        if self.hung_at is None:
            self.hung_at = self.time()
            if self.held is not None:
                self.held.arm()


class HeldTimer:
    """A timer `DeadlineFromTheHang` holds: cancelled as any is, armed later."""

    def __init__(self, loop, delay, callback, args, context) -> None:
        self.loop, self.delay, self.callback, self.args, self.context = loop, delay, callback, args, context
        self.handle: asyncio.TimerHandle | None = None
        self.called_off = False

    def arm(self) -> None:
        if not self.called_off and self.handle is None:
            self.handle = asyncio.SelectorEventLoop.call_later(
                self.loop, self.delay, self.callback, *self.args, context=self.context)

    def cancel(self) -> None:
        self.called_off = True
        if self.handle is not None:
            self.handle.cancel()


def test_a_start_that_hangs_is_abandoned_and_what_it_started_is_stopped(world):
    """The deadline counts from the hang (`DeadlineFromTheHang`): from the
    step's start it was raced by the start's own steps, and a stall of half
    a second before qpwgraph ended the step with nothing started, or another
    step running, the agent right both times."""
    release = threading.Event()
    loops = []

    def stuck_qpwgraph(child, root, env, logs, process_group=None):
        proc = world.spawner(child["command"], cwd=root, env=env, log=logs / "qpwgraph.log",
                             process_group=process_group)
        loops[0].hang()
        release.wait(30)
        return proc

    world.world = dataclasses.replace(world.world, launch_qpwgraph=stuck_qpwgraph)
    supervisor = Supervisor(world.world, say=lambda m: None, timeout=0.5)
    # When the deadline gave the start up: its teardown begins then.
    torn_at = []
    tear_down = supervisor._tear_down

    async def timed_tear_down(held):
        torn_at.append(asyncio.get_running_loop().time())
        return await tear_down(held)

    supervisor._tear_down = timed_tear_down

    async def go():
        loops.append(asyncio.get_running_loop())
        try:
            loops[0].hold(supervisor.timeout)
            outcome = await supervisor.run(["up", "t"])
            pgid = world.spawner.started[0].pid
            return outcome, pgid
        finally:
            release.set()

    with asyncio.Runner(loop_factory=DeadlineFromTheHang) as runner:
        outcome, pgid = runner.run(go())
    hung_at = loops[0].hung_at
    assert hung_at is not None and loops[0].held is not None, "the step hung, and its deadline was held for it"
    assert outcome.abandoned
    # At the deadline, from the hang: not before it, nor at twice it.
    (given_up,) = torn_at
    assert 0.5 <= given_up - hung_at < 1.0, given_up - hung_at
    assert "It was starting qpwgraph" in outcome.reason
    assert "What it had started was stopped." in outcome.reason
    assert not pgid_alive(pgid) and supervisor.held is None
    for proc in world.spawner.started:
        proc.wait(timeout=5)  # the late one too, killed once the start saw it was abandoned
    assert [c for c, _ in world.spawner.asked if c[0] == "pw-jack"] == [], "nothing started after"
    assert state_file.read_state() is None


def test_a_hung_up_is_a_504_and_frees_the_lock_for_the_next_request(world):
    pytest.importorskip("aiohttp")
    from aiohttp.test_utils import TestClient, TestServer

    from sushi_rig.agent import Agent

    release = threading.Event()

    def hangs(config_name, **kwargs):
        release.wait(30)
        raise rig.RigError("too late")

    world.world = dataclasses.replace(world.world, prepare=hangs)
    agent = Agent(supervisor=Supervisor(world.world, say=lambda m: None, timeout=0.3))

    async def go():
        try:
            async with TestClient(TestServer(agent.app())) as client:
                up = await client.post("/rig/up", json={"config_name": "t"})
                body = await up.json()
                down = await client.post("/rig/down")
                return up.status, body, down.status
        finally:
            release.set()
            agent._executor.shutdown(wait=True)

    status, body, down = run(go())
    assert status == 504 and "did not finish within 0.3s" in body["reason"]
    assert down == 200, "not 409 busy: the lock was let go"


# --------------------------------------------------------------------------- #
# A start that fails says what it leaves, and keeps its exits to itself
# --------------------------------------------------------------------------- #

def test_a_start_whose_group_will_not_stop_keeps_it_held_and_says_which_pids_are_left(world):
    world.world = dataclasses.replace(
        world.world, sushi_ready=lambda alive: False, stop_group=lambda pgid, steps, poll=None: False)
    lines: list[str] = []
    supervisor = Supervisor(world.world, say=lines.append)

    async def go():
        outcome = await supervisor.up("t")
        described = supervisor.describe()
        pgid = supervisor.held.pgid if supervisor.held else None
        again = await supervisor.down()  # the real escalation, through rig.down
        return outcome, described, pgid, again, supervisor.describe()

    outcome, described, pgid, again, after = run(go())
    assert not outcome.ok
    assert f"did NOT all stop: pid(s) {pgid}" in outcome.reason
    assert "POST /rig/down (or sushi-rig down) tries again" in outcome.reason
    assert described["holds"]["state"] == "stuck" and pgid in described["holds"]["left"]
    assert [p["kind"] for p in described["problems"]] == ["stuck"]
    assert any("did NOT all stop" in line for line in lines)
    assert state_file.read_state() is None, "no state file was ever written for it"
    assert again.ok and "Rig offline." in again.stdout
    assert not pgid_alive(pgid) and after["holds"] is None and after["problems"] == []


def test_a_child_that_exits_during_a_failed_start_is_the_failures_not_a_crash(world):
    world.spawner.scripts["qpwgraph"] = crasher(1, after=0.0)

    gone: list[bool] = []  # what each wait saw: asserted below, where nothing swallows it

    def never(alive):
        gone.append(_gone(world, "qpwgraph"))  # gone while starting, however slow the machine
        return False

    world.world = dataclasses.replace(world.world, sushi_ready=never)
    lines: list[str] = []
    supervisor = Supervisor(world.world, say=lines.append)
    outcome = run(supervisor.up("t"))
    assert gone == [True], "the stand-in was waited for, and exited"
    assert not outcome.ok
    assert "Sushi's gRPC never came up" in outcome.reason
    assert "qpwgraph exited with status 1 while starting; see " in outcome.reason
    assert supervisor.crashed == []
    assert "restart" not in outcome.reason and not any("restart" in line for line in lines), \
        "there is no state file for a restart to bring back"


def test_restart_brings_back_the_rig_the_state_file_names_after_a_live_switch(world):
    """A live switch (#93) rewrites the state file to the rig it switched to;
    the agent's record of what it started is older than that."""
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t")).ok
        state_file.write_state({**state_file.read_state(), "config_name": "u"})
        outcome = await supervisor.restart()
        await supervisor.down()
        return outcome

    outcome = run(go())
    assert outcome.ok and outcome.stdout.startswith("Restarting u...\nStopping u...")
    assert [a["config_name"] for a in world.asked] == ["t", "u"]


# --------------------------------------------------------------------------- #
# The amp alone: Carla stopped and started again inside the held group
# --------------------------------------------------------------------------- #
#
# Carla is a stand-in that starts a helper of its own and sleeps, so that
# "stopped by its pid, with what it started" is the kernel's answer. The
# project file is real; what Carla would make of it is not shown.

CARLA = [sys.executable, "-c",
         "import subprocess, sys, time; "
         "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)']); time.sleep(60)"]


class Carlas(Spawner):
    """A Spawner whose Carla (`pw-jack carla ...`; Sushi is under pw-jack
    too) is each of `carlas` in turn, the last one for ever after."""

    def __init__(self, carlas):
        super().__init__()
        self.carlas = list(carlas)

    def __call__(self, command, *, cwd, env, log, process_group):
        command = list(command)
        if command[:2] == ["pw-jack", "carla"]:
            script = self.carlas.pop(0) if len(self.carlas) > 1 else self.carlas[0]
            self.asked.append((command, process_group))
            proc = supervisor_module._spawn(script, cwd=cwd, env=env, log=log, process_group=process_group)
            self.started.append(proc)
            self.spawned.append((command, proc))
            return proc
        return super().__call__(command, cwd=cwd, env=env, log=log, process_group=process_group)

    def carla_starts(self):
        return [command for command, _ in self.asked if command[:2] == ["pw-jack", "carla"]]


@pytest.fixture
def amp_world(world, runtime):
    """`world`, with a rig that has an amp: its project in the runtime dir,
    planned as `plan_children` plans it, and `replays` recording each
    `replay_amp` (`replay_fails` says how many raise first)."""
    from sushi_rig.supervisor import child_pids

    runtime.mkdir(parents=True, exist_ok=True)
    project = runtime / "amp.carxp"
    project.write_text("<old project/>")
    world.project = project
    world.replays = []
    world.replay_fails = 0
    world.spawner = Carlas([CARLA])

    def replay(values):
        world.replays.append(dict(values))
        if world.replay_fails > 0:
            world.replay_fails -= 1
            raise RuntimeError("Carla's OSC server never came up")

    def launch(name="t", **over):
        plan = plan_children(world.root, world.root / "config" / "t.json", amp_project=project)
        fields = dict(
            root=world.root, config_name=name, config=world.root / "config" / "t.json", children=plan,
            amp_model="amp/models/Old.nam", amp_values={"Output Lvl": 6.0},
            amp_requested=True, amp_model_requested=None, rig_source=None,
            machine_file=None)
        fields.update(over)
        return Launch(**fields)

    def launch_qpwgraph(child, root, env, logs, process_group=None):
        return world.spawner(child["command"], cwd=root, env=env, log=logs / "qpwgraph.log",
                             process_group=process_group)

    # The new Carla's links, as qpwgraph would have made them
    # (`World.amp_wired`); a test sets `wired` to one it did not.
    world.wired = {"wired": True, "problems": []}
    # One look at them, taken when no qpwgraph runs (`World.amp_links_now`).
    world.links_now = {"wired": True, "problems": []}
    world.world = dataclasses.replace(world.world, spawn=world.spawner, replay_amp=replay,
                                      launch_qpwgraph=launch_qpwgraph, amp_wired=lambda patchbay: world.wired,
                                      amp_links_now=lambda patchbay: world.links_now)
    world.state["launch"] = launch
    world.child_pids = child_pids
    yield world
    for proc in world.spawner.started:
        try:
            os.killpg(proc.pid, signal.SIGKILL) if os.getpgid(proc.pid) == proc.pid else proc.kill()
        except (ProcessLookupError, PermissionError):
            pass
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            pass


def test_the_power_hold_is_kept_over_an_amp_restarted_alone(amp_world):
    """POST /amp/restart restarts Carla alone, in the held group: the power
    hold is the same process, holding, before and after."""
    world = amp_world
    daemon = world.root / "ppd"
    daemon.mkdir()
    (daemon / "base").write_text("power-saver")
    launch = world.state["launch"]
    world.state["launch"] = lambda name="t", **over: launch(name, children=plan_children(
        world.root, world.root / "config" / "t.json", amp_project=world.project, power_hold=True), **over)
    world.spawner.scripts["powerprofilesctl"] = [sys.executable, "-c", FAKE_POWERPROFILESCTL, str(daemon)]
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t")).ok
        before = supervisor.held.children["power-hold"].proc
        await _held_until(lambda: ppd_look(daemon).ours())
        result = await supervisor.restart_amp("<old project/>", {"Output Lvl": 6.0}, model=None, override=None)
        after = supervisor.held.children["power-hold"].proc
        out = result, before.pid, after.pid, after.poll(), ppd_look(daemon), state_file.read_state()
        await supervisor.down()
        return out

    result, before, after, polled, look, recorded = run(go())
    assert result.ok, result
    assert before == after and polled is None
    assert look.ours() and look.profile == "performance"
    assert recorded["children"]["power-hold"] == after


GUITAR_DRY = ("guitar:out", "sushi:audio_input_0")


@pytest.fixture
def dry_world(amp_world, monkeypatch):
    """`amp_world`, with the dry links stood in (`World.link_dry`,
    `unlink_dry`, whose effects test_amp.py shows with a stand-in pw-link),
    and every step in `events` in the order it was taken: each link, each
    unlink, each Carla started, each `stop_child`. `dry_result` is what
    linking dry answers."""
    world = amp_world
    world.events = []
    world.dry_result = {"links": [GUITAR_DRY], "problems": []}
    world.dry_gone = []  # what a look a moment later finds gone (`World.dry_gone`)
    world.unlink_left = []  # what unlinking could not remove
    spawn = world.world.spawn

    def link_dry(patchbay):
        world.events.append(("link", patchbay))
        return world.dry_result

    def unlink_dry(links):
        world.events.append(("unlink", [tuple(link) for link in links]))
        return list(world.unlink_left)

    def spawning(command, **kwargs):
        if list(command[:2]) == ["pw-jack", "carla"]:
            world.events.append(("carla",))
        return spawn(command, **kwargs)

    real_stop = supervisor_module.stop_child

    def stop_child(proc, steps):
        world.events.append(("stop", proc.pid))
        return real_stop(proc, steps)

    monkeypatch.setattr(supervisor_module, "stop_child", stop_child)
    world.world = dataclasses.replace(world.world, link_dry=link_dry, unlink_dry=unlink_dry, spawn=spawning,
                                      dry_gone=lambda links: list(world.dry_gone), dry_recheck=0.0)
    return world


async def crash_the_amp(supervisor):
    """SIGKILL the held rig's Carla by its pid, as the review killed it, and
    wait until the guitar has been linked dry."""
    os.kill(supervisor.held.children["amp"].proc.pid, signal.SIGKILL)
    await settle_until(lambda: supervisor.dry is not None)


def test_an_amp_that_exits_leaves_the_guitar_playing_dry_and_says_so_loudly(dry_world):
    """The rig review of 4 Dec (B1): Carla killed, and the guitar went
    silent within 0.5 s with the rest of the rig healthy. Now the guitar is
    linked straight into the Sushi inputs the amp fed, from the patchbay
    qpwgraph loaded, and that is said: on stderr, in /health's
    `amp_dry`, and in the exit record's `means`, which the page shows."""
    world = dry_world
    lines: list[str] = []
    supervisor = Supervisor(world.world, say=lines.append)

    async def go():
        assert (await supervisor.up("t")).ok
        await crash_the_amp(supervisor)
        crashed = [dict(record) for record in supervisor.crashed]
        described = supervisor.describe()
        await supervisor.down()
        return crashed, described, supervisor.describe()

    crashed, described, after = run(go())
    planned = rig._patchbay_in(world.state["launch"]().children, world.root)
    assert world.events[-1] == ("link", planned)
    [record] = crashed
    assert record["name"] == "amp" and record["signal"] == "SIGKILL" and record["dry"] is True
    assert record["means"].startswith("the guitar is playing DRY, linked straight into Sushi with no amp")
    assert "POST /amp/restart" in record["means"]
    assert described["amp_dry"]["links"] == [list(GUITAR_DRY)] and described["amp_dry"]["problems"] == []
    assert any(line.startswith("THE AMP IS GONE: the guitar is playing DRY") and "guitar:out -> sushi" in line
               for line in lines)
    assert after["amp_dry"] is None, "the dry links went with the rig"


@pytest.mark.parametrize("linked", [True, False])
def test_a_refused_restart_with_the_amp_gone_says_plays_on_only_when_the_guitar_is_linked_dry(
        linked, dry_world, monkeypatch):
    """A refused restart says "plays on" only of a rig that sounds (review
    of PR #324): with the amp gone and the guitar linked dry it does, and
    /health's `amp_dry` says how; with the dry link failed it does not."""
    world = dry_world
    if not linked:
        world.dry_result = {"links": [], "problems": ["not linked dry: no port"]}
    monkeypatch.setattr(rig, "check_rig", lambda name, root, machine_file=None, **kw: (
        _ for _ in ()).throw(rig.RigError(f"{name}.yaml cannot be wired on this machine")))
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t")).ok
        amp = supervisor.held.children["amp"]
        await crash_the_amp(supervisor)
        outcome = await supervisor.restart()
        await supervisor.down()
        return outcome, amp

    outcome, amp = run(go())
    if linked:
        assert "Nothing was stopped: t plays on." in outcome.reason
    else:
        assert (f"Nothing was stopped, but t is NOT playing: amp (pid {amp.proc.pid}) has exited; "
                f"its log is {amp.log}.") in outcome.reason


def test_an_amp_that_exits_and_cannot_be_linked_dry_says_the_guitar_is_silent(dry_world):
    world = dry_world
    world.dry_result = {"links": [], "problems": ["the guitar's port (Audient iD14:capture_AUX0) is not in the graph"]}
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t")).ok
        await crash_the_amp(supervisor)
        crashed = [dict(record) for record in supervisor.crashed]
        await supervisor.down()
        return crashed

    [record] = run(go())
    assert record["dry"] is False
    assert record["means"].startswith("the guitar through the amp is SILENT: linking it dry failed (the guitar's port")


def test_the_amp_restarted_after_it_exited_takes_the_dry_links_away_first(dry_world):
    """POST /amp/restart's step (B1): the dry links go before the new Carla
    starts, so the dry guitar never sounds under the amped one; the dead
    Carla is not signalled (its pid may be another process's); the exit
    leaves `crashed`, and only the pid is recorded."""
    world = dry_world
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t")).ok
        await crash_the_amp(supervisor)
        world.events.clear()
        result = await supervisor.restart_amp("<old project/>", {"Output Lvl": 6.0}, model=None, override=None)
        held = supervisor.held
        alive = held.children["amp"].proc.poll() is None
        recorded = state_file.read_state()
        out = (result, alive, recorded, list(supervisor.crashed), supervisor.dry, held.children["amp"].proc.pid)
        await supervisor.down()
        return out

    result, alive, recorded, crashed, dry, pid = run(go())
    assert result.ok, result
    assert world.events == [("unlink", [GUITAR_DRY]), ("carla",)], "unlinked first, and nothing stopped"
    assert alive and recorded["children"]["amp"] == pid
    assert recorded["amp_model"] == "amp/models/Old.nam", "the model it played"
    assert crashed == [] and dry is None


def _killing(supervisor, name, kills):
    """A `link_problems` that, once armed, SIGKILLs the held child `name` (the
    Carla just started) inside the restart's patchbay check, the step just
    before its links are looked at: `kills` times, then no more. `killed`
    is each pid it killed."""
    left: list[int] = []
    killed: list[int] = []

    def link_problems(plan, root, running, rig_run):
        if left and left[0] > 0:
            left[0] -= 1
            proc = supervisor.held.children[name].proc
            os.kill(proc.pid, signal.SIGKILL)
            proc.wait(timeout=5)
            killed.append(proc.pid)
        return []

    return link_problems, lambda: left.append(kills), killed


@pytest.mark.parametrize("kills", [1, 2])
def test_a_new_model_whose_carla_exits_while_its_links_are_waited_for_is_not_kept(dry_world, kills):
    """#128 part 4's second review, L1: Carla started on the new model and
    exited before its links were looked at. Its model was recorded first,
    so `restart` brought the model that crashed back. Now it is a start that
    failed (`did_not_start`, not `not_linked`: nothing was left unlinked):
    the previous model is put back, and the state file never names the new
    one. Both exiting: neither came back, the guitar linked dry, and no dead
    pid signalled."""
    world = dry_world
    supervisor = Supervisor(world.world, say=lambda m: None)
    link_problems, arm, killed = _killing(supervisor, "amp", kills)
    world.world = dataclasses.replace(world.world, link_problems=link_problems)
    supervisor.world = world.world

    async def go():
        assert (await supervisor.up("t")).ok
        world.events.clear()
        arm()
        result = await supervisor.restart_amp("<new project/>", {}, model="amp/models/New.nam",
                                              override="New.nam")
        out = (result, supervisor.dry, state_file.read_state(), world.project.read_text(),
               supervisor.held.children["amp"].proc.poll(), supervisor.held.launch.amp_model)
        await supervisor.down()
        return out

    result, dry, recorded, project, code, launched = run(go())
    assert (result.ok, result.code) == (False, "did_not_start"), result
    assert "Carla exited once it had started on amp/models/New.nam" in result.reason, result.reason
    assert "exited (status -9) before its links could be looked at" in result.reason
    assert recorded["amp_model"] == "amp/models/Old.nam", "the model that crashed is not recorded"
    assert recorded.get("amp_model_requested") is None and launched == "amp/models/Old.nam"
    assert len(killed) == kills
    assert project == "<old project/>", "the previous model's project, back"
    assert not {e[1] for e in world.events if e[0] == "stop"} & set(killed), "no Carla that had exited signalled"
    if kills == 1:
        assert result.restored is True and code is None and result.pid is not None
        assert dry is None and [e[0] for e in world.events] == ["stop", "carla", "carla"]
    else:
        assert result.restored is False and "previous model either" in result.reason
        assert dry["links"] == [list(GUITAR_DRY)]
        assert [e[0] for e in world.events] == ["stop", "carla", "carla", "link"]



def test_an_amp_restart_that_brings_no_amp_back_links_the_guitar_dry_again(dry_world):
    world = dry_world
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t")).ok
        await crash_the_amp(supervisor)
        world.events.clear()
        world.replay_fails = 2  # neither Carla's OSC answers
        result = await supervisor.restart_amp("<old project/>", {}, model=None, override=None)
        out = (result, supervisor.dry, list(supervisor.problems))
        await supervisor.down()
        return out

    result, dry, problems = run(go())
    assert not result.ok and result.restored is False
    assert [e[0] for e in world.events] == ["unlink", "carla", "stop", "carla", "stop", "link"]
    assert dry["links"] == [list(GUITAR_DRY)]
    assert "the guitar is playing dry, linked straight into Sushi" in problems[-1]["message"]


def test_an_amp_restarted_whose_links_are_not_made_is_stopped_and_leaves_the_guitar_dry(dry_world):
    """Review of #329: `link_problems` left the amp's own links out
    (#274), so a Carla that came back with the guitar not linked into NAM
    was healed and answered ok, the dry links gone, and the guitar silent.
    Now its links are waited for, and without them the guitar is linked dry
    again, the exit stays in `crashed`, and the answer is not-ok. B5's
    review: that Carla was left running beside the dry links, and anything
    linking it later would sum the dry guitar with the amped one; it is
    stopped before the guitar is linked dry, and the answer has no pid."""
    world = dry_world
    lines: list[str] = []
    supervisor = Supervisor(world.world, say=lines.append)

    async def go():
        assert (await supervisor.up("t")).ok
        await crash_the_amp(supervisor)
        world.events.clear()
        world.wired = {"wired": False, "problems": ["not linked: guitar:out -> NAM:Input"]}
        result = await supervisor.restart_amp("<old project/>", {"Output Lvl": 6.0}, model=None, override=None)
        carla = supervisor.held.children["amp"]
        out = (result, supervisor.dry, list(supervisor.crashed), carla.proc.poll(), carla.exit)
        await supervisor.down()
        return out

    result, dry, crashed, returncode, exit = run(go())
    assert not result.ok and result.code == "not_linked" and result.pid is None, result
    assert not result.refused and result.restored is None
    assert "guitar:out -> NAM:Input" in result.reason and "stopped again" in result.reason
    assert "linked dry again" in result.reason
    assert [e[0] for e in world.events] == ["unlink", "carla", "stop", "link"], (
        "the unlinked Carla stopped, then the guitar linked dry again")
    assert returncode is not None and exit is not None, "no Carla left running unlinked"
    assert dry["links"] == [list(GUITAR_DRY)]
    assert [r["name"] for r in crashed] == ["amp"], "not healed, and its stop is not a second crash"
    assert not any(line.startswith("the amp is back") for line in lines)


def test_an_amp_restart_leaves_the_amps_own_links_to_its_wiring_look(dry_world):
    """#274: the patchbay check now takes `NAM` to the amp, so asked with
    the amp among the children running it would wait for the amp's links
    too. After an amp restart those are the wiring look's (`World.amp_wired`),
    which decides on them: the patchbay check is asked for the rest, with
    the amp left out, so a Carla left unlinked is not waited for and said
    twice."""
    world = dry_world
    asked: list[set] = []

    def link_problems(plan, root, running, rig_run):
        asked.append(set(running))
        return []

    world.world = dataclasses.replace(world.world, link_problems=link_problems)
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t")).ok
        await crash_the_amp(supervisor)
        asked.clear()
        result = await supervisor.restart_amp("<old project/>", {"Output Lvl": 6.0}, model=None, override=None)
        await supervisor.down()
        return result

    result = run(go())
    assert result.ok, result
    assert asked and all("qpwgraph" in running and "amp" not in running for running in asked), asked


def test_an_amp_restarted_with_qpwgraph_gone_is_looked_at_once_and_not_healed_unlinked(dry_world):
    """B5's review: qpwgraph exits on its own (#14), and with it gone the
    new Carla's links were not looked at (taken as wired): a Carla restarted
    with nothing to link it was healed, ok, the dry links gone and the
    guitar silent. Now one look, no waiting (`World.amp_links_now`), and
    unwired is `not_linked`: the Carla stopped, the guitar dry again."""
    world = dry_world
    looked: list = []

    def links_now(patchbay):
        looked.append(patchbay)
        return {"wired": False, "problems": ["not linked: guitar:out -> NAM:Input"]}

    world.world = dataclasses.replace(world.world, amp_links_now=links_now)
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t")).ok
        patchbay = supervisor.held.children["qpwgraph"].proc
        os.kill(patchbay.pid, signal.SIGKILL)
        await settle_until(lambda: supervisor.held.children["qpwgraph"].exit is not None)
        await crash_the_amp(supervisor)
        world.events.clear()
        result = await supervisor.restart_amp("<old project/>", {"Output Lvl": 6.0}, model=None, override=None)
        out = (result, supervisor.dry, [r["name"] for r in supervisor.crashed],
               supervisor.held.children["amp"].proc.poll())
        await supervisor.down()
        return out

    result, dry, crashed, returncode = run(go())
    assert not result.ok and result.code == "not_linked" and result.pid is None, result
    assert "qpwgraph is not running, so nothing links Carla" in result.reason, result.reason
    assert "guitar:out -> NAM:Input" in result.reason
    assert len(looked) == 1, "one look, no waiting"
    assert [e[0] for e in world.events] == ["unlink", "carla", "stop", "link"]
    assert returncode is not None and dry["links"] == [list(GUITAR_DRY)]
    assert "amp" in crashed, "not healed"


@pytest.mark.parametrize("said, ok", [
    ({"wired": True, "problems": []}, True),
    ({"wired": None, "problems": ["the amp's links could not be looked at: pw-dump timed out"]}, False),
])
def test_with_qpwgraph_gone_a_linked_carla_plays_and_a_look_that_fails_is_unlinked(dry_world, said, ok):
    """The other answers of that one look: linked (by hand, say) is healed
    as ever; a look that failed is taken as unlinked, since nothing runs
    that would have linked the new Carla's ports."""
    world = dry_world
    world.links_now = said
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t")).ok
        os.kill(supervisor.held.children["qpwgraph"].proc.pid, signal.SIGKILL)
        await settle_until(lambda: supervisor.held.children["qpwgraph"].exit is not None)
        await crash_the_amp(supervisor)
        result = await supervisor.restart_amp("<old project/>", {}, model=None, override=None)
        out = (result, supervisor.dry)
        await supervisor.down()
        return out

    result, dry = run(go())
    assert result.ok is ok, result
    if ok:
        assert result.pid is not None and dry is None
    else:
        assert result.code == "not_linked" and "pw-dump timed out" in result.reason
        assert dry["links"] == [list(GUITAR_DRY)]


def test_an_unlinked_carla_that_would_not_stop_is_not_linked_dry_beside(dry_world):
    """#330's re-review: an unlinked Carla that would not stop was linked dry
    beside, so a later link of it doubled the guitar. Not linked dry; said
    SILENT, with POST /rig/restart."""
    world = dry_world
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t")).ok
        await crash_the_amp(supervisor)
        world.events.clear()
        world.wired = {"wired": False, "problems": ["not linked: guitar:out -> NAM:Input"]}
        stopping = supervisor_module.stop_child
        supervisor_module.stop_child = lambda proc, steps: world.events.append(("stop", proc.pid)) or [proc.pid]
        try:
            result = await supervisor.restart_amp("<old project/>", {}, model=None, override=None)
        finally:
            supervisor_module.stop_child = stopping
        out = (result, supervisor.dry, list(supervisor.problems))
        await supervisor.down()
        return out

    result, dry, problems = run(go())
    stopped = [e[1] for e in world.events if e[0] == "stop"]
    assert not result.ok and result.code == "not_linked", result
    assert result.pid == stopped[0], "the Carla still running, not None (#334's review)"
    assert [e[0] for e in world.events] == ["unlink", "carla", "stop"], "not linked dry beside it"
    assert not (dry or {}).get("links")
    assert "would not stop" in result.reason and "SILENT" in result.reason
    assert "POST /rig/restart is needed" in result.reason and "linked dry again" not in result.reason
    assert problems[-1]["kind"] == "no_amp" and "SILENT" in problems[-1]["message"]


def test_with_qpwgraph_gone_a_patchbay_file_that_cannot_be_read_is_unlinked(dry_world):
    """#330's re-review: with qpwgraph down, `read_links` answering None (the
    amp's patchbay file gone) was taken as linked, and the restarted Carla
    healed with the dry links gone: the guitar silent, as before B5's
    review. Now it is `not_linked`, the Carla stopped, the guitar dry."""
    world = dry_world
    world.links_now = None
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t")).ok
        os.kill(supervisor.held.children["qpwgraph"].proc.pid, signal.SIGKILL)
        await settle_until(lambda: supervisor.held.children["qpwgraph"].exit is not None)
        await crash_the_amp(supervisor)
        world.events.clear()
        result = await supervisor.restart_amp("<old project/>", {}, model=None, override=None)
        out = (result, supervisor.dry)
        await supervisor.down()
        return out

    result, dry = run(go())
    assert not result.ok and result.code == "not_linked", result
    assert "the amp's patchbay file could not be read" in result.reason
    assert [e[0] for e in world.events] == ["unlink", "carla", "stop", "link"]
    assert dry["links"] == [list(GUITAR_DRY)]


def test_a_carla_that_would_not_stop_leaves_the_guitar_linked_dry_as_it_was(dry_world):
    """B5's review: the dry links now go before Carla is stopped, so a Carla
    that would not stop (`would_not_stop`) left the guitar silent. The dry
    links are made again before the answer."""
    world = dry_world
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t")).ok
        held = supervisor.held
        # Dry beside a Carla still running, as an amp left unlinked was.
        await supervisor._go_dry(held, None)
        world.events.clear()
        stopping = supervisor_module.stop_child
        supervisor_module.stop_child = lambda proc, steps: world.events.append(("stop", proc.pid)) or [proc.pid]
        try:
            result = await supervisor.restart_amp("<new project/>", {}, model="amp/models/New.nam", override=None)
        finally:
            supervisor_module.stop_child = stopping
        out = (result, supervisor.dry)
        await supervisor.down()
        return out

    result, dry = run(go())
    assert not result.ok and result.code == "would_not_stop" and result.restored is False, result
    assert [e[0] for e in world.events] == ["unlink", "stop", "link"], "linked dry again, not left silent"
    assert dry["links"] == [list(GUITAR_DRY)]


def test_an_amp_restart_is_refused_when_a_dry_link_cannot_be_removed(dry_world):
    """Review of #329: a dry link that could not be removed was said and
    Carla started next to it anyway, the dry guitar under the amped one.
    Now nothing is started, and the guitar is linked dry again, whole."""
    world = dry_world
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t")).ok
        await crash_the_amp(supervisor)
        world.events.clear()
        world.unlink_left = ["guitar:out -> sushi:audio_input_0: Device or resource busy"]
        result = await supervisor.restart_amp("<old project/>", {}, model=None, override=None)
        out = (result, supervisor.dry, list(supervisor.crashed))
        await supervisor.down()
        return out

    result, dry, crashed = run(go())
    assert not result.ok and result.code == "dry_stuck" and result.pid is None and result.restored is None
    assert "Device or resource busy" in result.reason
    assert [e[0] for e in world.events] == ["unlink", "link"], "no Carla started, and linked dry again"
    assert dry["links"] == [list(GUITAR_DRY)] and [r["name"] for r in crashed] == ["amp"]


def test_a_dry_link_taken_away_again_is_said_and_not_counted(dry_world):
    """Review of #329: qpwgraph exclusive after all (its own config) would
    take the dry link away again, and the guitar was said to play dry while
    it was silent. The links are looked at again a moment later."""
    world = dry_world
    world.dry_gone = [GUITAR_DRY]
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t")).ok
        await crash_the_amp(supervisor)
        crashed = [dict(record) for record in supervisor.crashed]
        dry = supervisor.dry
        await supervisor.down()
        return crashed, dry

    [record], dry = run(go())
    assert dry["links"] == [] and record["dry"] is False
    assert record["means"].startswith("the guitar through the amp is SILENT")
    assert "taken away again within a second" in record["means"] and "guitar:out -> sushi:audio_input_0" in record["means"]


def test_an_amp_that_exits_while_the_rig_starts_leaves_the_guitar_dry_once_it_is_up(dry_world):
    """An amp that exits during the start (a model Carla cannot load) left
    the rig up with the guitar wired only into it: silent, while the start's
    warning said "the guitar is running dry". Now it is."""
    world = dry_world
    world.spawner.carlas = [crasher(1, after=0.0)]
    world.world = dataclasses.replace(world.world, sushi_ready=lambda alive: time.sleep(0.6) or True)
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        outcome = await supervisor.up("t")
        await settle_until(lambda: supervisor.dry is not None)
        out = (outcome, [dict(r) for r in supervisor.crashed])
        await supervisor.down()
        return out

    outcome, crashed = run(go())
    assert outcome.ok and "NO AMP in the signal path" in outcome.stderr
    [record] = crashed
    assert record["phase"] == "startup" and record["dry"] is True
    assert [e[0] for e in world.events][-1] == "link"


def test_the_amp_alone_is_restarted_on_a_new_project_in_the_held_group(amp_world):
    world = amp_world
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t")).ok
        held = supervisor.held
        before = {name: child.proc.pid for name, child in held.children.items()}
        await settle_until(lambda: world.child_pids(before["amp"]))
        helper = world.child_pids(before["amp"])
        result = await supervisor.restart_amp(
            "<new project/>", {"Output Lvl": 3.0}, model="amp/models/New.nam", override="New.nam")
        await asyncio.sleep(0.2)  # long enough for the watch to have seen any exit
        after = {name: child.proc.pid for name, child in held.children.items()}
        groups = {os.getpgid(pid) for pid in after.values()}
        alive = {name: held.children[name].proc.poll() is None for name in after}
        recorded = state_file.read_state()
        crashed = list(supervisor.crashed)
        described = supervisor.describe()
        await supervisor.down()
        return result, before, after, helper, groups, alive, recorded, crashed, described, held

    result, before, after, helper, groups, alive, recorded, crashed, described, held = run(go())
    assert result.ok and result.pid == after["amp"], result
    assert after["amp"] != before["amp"], "a new Carla"
    assert {n: p for n, p in after.items() if n != "amp"} == {n: p for n, p in before.items() if n != "amp"}, \
        "nothing else was restarted: Sushi and qpwgraph kept their pids"
    assert all(alive.values()), "and everything was running afterwards"
    assert groups == {held.pgid}, "the new Carla is in the held group"
    from sushi_rig.supervisor import running

    assert not running(before["amp"]) and not any(running(pid) for pid in helper), \
        "the old Carla and the helper it started are gone (a zombie is gone: CI runs as pid 1)"
    assert world.project.read_text() == "<new project/>"
    assert world.replays == [{"Output Lvl": 6.0}, {"Output Lvl": 3.0}], "up's replay, then the restart's"
    assert world.spawner.carla_starts() == [["pw-jack", "carla", "-n", str(world.project)]] * 2, \
        "Carla started by the planned command, twice"
    assert crashed == [], "the stop was the restart's, not a crash"
    assert described["holds"]["children"]["amp"] == {"pid": after["amp"], "running": True, "returncode": None}
    assert recorded["children"]["amp"] == after["amp"]
    assert (recorded["amp_model"], recorded["amp_model_requested"]) == ("amp/models/New.nam", "New.nam")
    assert rig.restart_arguments(recorded)[1]["amp_model"] == "New.nam", "restart keeps the model"
    assert held.launch.amp_model_requested == "New.nam"


def test_a_new_model_that_does_not_come_up_puts_the_previous_one_back(amp_world):
    world = amp_world
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t")).ok
        world.replay_fails = 1
        result = await supervisor.restart_amp(
            "<new project/>", {"Output Lvl": 3.0}, model="amp/models/New.nam", override="New.nam")
        await asyncio.sleep(0.2)
        recorded = state_file.read_state()
        crashed = list(supervisor.crashed)
        amp = supervisor.held.children["amp"].proc
        running = amp.poll() is None
        await supervisor.down()
        return result, recorded, crashed, amp.pid, running

    result, recorded, crashed, pid, running = run(go())
    assert not result.ok and result.restored is True and "never came up" in result.reason
    assert running and result.pid == pid
    assert world.project.read_text() == "<old project/>", "the previous model's project, back"
    assert len(world.spawner.carla_starts()) == 3, "up's, the new model's, the previous one's"
    assert recorded["children"]["amp"] == pid
    assert (recorded["amp_model"], recorded["amp_model_requested"]) == ("amp/models/Old.nam", None)
    assert crashed == []


def test_a_carla_that_exits_on_its_new_model_is_said_and_the_previous_one_comes_back(amp_world):
    world = amp_world
    world.spawner.carlas = [CARLA, crasher(1, after=0.0), CARLA]

    gone: list[bool] = []  # what each wait saw: asserted below, where nothing swallows it

    def slow_replay(values):
        world.replays.append(dict(values))
        if len(world.spawner.carla_starts()) == 2:
            gone.append(_gone(world, "pw-jack", "carla"))  # the new model's Carla has exited, however slow the machine

    world.world = dataclasses.replace(world.world, replay_amp=slow_replay)
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t")).ok
        result = await supervisor.restart_amp("<new/>", {}, model="amp/models/New.nam", override="New.nam")
        crashed = list(supervisor.crashed)
        await supervisor.down()
        return result, crashed

    result, crashed = run(go())
    assert gone == [True], "the stand-in was waited for, and exited"
    assert not result.ok and result.restored is True
    assert "Carla exited as it started (status 1)" in result.reason and "amp.log" in result.reason
    assert crashed == []


def test_an_amp_that_comes_back_on_neither_model_is_a_problem_said_loudly(amp_world):
    world = amp_world
    lines = []
    supervisor = Supervisor(world.world, say=lines.append)

    async def go():
        assert (await supervisor.up("t")).ok
        world.replay_fails = 2
        result = await supervisor.restart_amp("<new/>", {}, model="amp/models/New.nam", override="New.nam")
        await asyncio.sleep(0.2)
        described = supervisor.describe()
        await supervisor.down()
        return result, described

    result, described = run(go())
    assert not result.ok and result.restored is False and "NO AMP" in result.reason
    assert [p["kind"] for p in described["problems"]] == ["no_amp"]
    assert described["crashed"] == [], "a problem, said once, not a crash too"
    assert any("NO AMP" in line for line in lines)
    assert world.project.read_text() == "<old project/>"


def test_the_amp_is_restarted_only_in_a_rig_this_agent_holds_and_that_has_one(amp_world):
    world = amp_world
    supervisor = Supervisor(world.world, say=lambda m: None)
    result = run(supervisor.restart_amp("<new/>", {}, model="m", override="m"))
    assert not result.ok and result.restored is None and "does not hold a running rig" in result.reason
    assert result.code == "not_held"

    no_amp = world.state["launch"]
    world.state["launch"] = lambda name="t", **kw: dataclasses.replace(
        no_amp(name, **kw), children=plan_children(world.root, world.root / "config" / "t.json"))

    async def go():
        assert (await supervisor.up("t")).ok
        result = await supervisor.restart_amp("<new/>", {}, model="m", override="m")
        await supervisor.down()
        return result

    result = run(go())
    assert not result.ok and result.restored is None and "no amp" in result.reason
    assert result.code == "no_amp"
    assert world.project.read_text() == "<old project/>"


def test_post_amp_model_restarts_carla_alone_through_the_agent(amp_world, tmp_path):
    """The agent's route, with the real supervisor and a real state file:
    the model changes, Sushi keeps its pid, and the state file says what
    `restart` will bring back."""
    pytest.importorskip("aiohttp")
    import json

    from aiohttp.test_utils import TestClient, TestServer

    from sushi_rig.agent import Agent

    from carla_fake import FakeCarla

    world = amp_world
    models = world.root / "amp" / "models"
    models.mkdir(parents=True)
    for name in ("Old", "New"):
        (models / f"{name}.nam").write_text(json.dumps(
            {"architecture": "WaveNet", "sample_rate": 48000, "config": {"layers": []}, "weights": [],
             "metadata": {"name": name}}))
    carla = FakeCarla()
    supervisor = Supervisor(world.world, say=lambda m: None)
    agent = Agent(root=world.root, supervisor=supervisor, carla=carla.carla())

    async def go():
        async with TestClient(TestServer(agent.app())) as client:
            assert (await client.post("/rig/up", json={"config_name": "t"})).status == 200
            sushi = supervisor.held.children["sushi"].proc.pid
            knob = await client.post("/amp/parameter", json={"name": "Output Lvl", "value": 2.0})
            assert knob.status == 200, await knob.text()
            changed = await client.post("/amp/model", json={"model": "New.nam"})
            body = await changed.json()
            amp = await (await client.get("/amp")).json()
            health = await (await client.get("/health")).json()
            same = supervisor.held.children["sushi"].proc.pid == sushi
            await client.post("/rig/down")
            agent._executor.shutdown(wait=True)
            return changed.status, body, amp, health, same

    status, body, amp, health, same = run(go())
    assert status == 200 and body["changed"], body
    assert same, "Sushi was not restarted"
    assert world.replays[-1] == {"Output Lvl": 2.0}, "the knob as last sent, replayed to the new Carla"
    assert amp["model"]["name"] == "New" and amp["held"] is True
    assert health["rig"]["amp_model"] == "amp/models/New.nam"
    assert health["rig"]["children"]["amp"]["pid"] == body["pid"]
    assert health["agent"]["supervisor"]["crashed"] == []


def test_after_a_live_switch_the_new_model_is_recorded_into_the_switched_rig_not_the_one_up_started(amp_world):
    """A live switch rewrites the state file to the next rig; the held launch
    is still the rig `up` started. The model goes into the run as it is now:
    the switch's config, name and start, so `restart` brings back the rig
    that is playing and the agent does not reseed the amp (review)."""
    world = amp_world
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t")).ok
        switched = {**state_file.read_state(), "config_name": "u", "config": "/run/rigs/u.json",
                    "rig": "config/rigs/u.yaml", "switched_at": "later"}
        state_file.write_state(switched)
        result = await supervisor.restart_amp("<new/>", {}, model="amp/models/New.nam", override="New.nam")
        recorded = state_file.read_state()
        await supervisor.down()
        return switched, result, recorded

    switched, result, recorded = run(go())
    assert result.ok, result
    assert {k: v for k, v in recorded.items() if k not in ("children", "amp_model", "amp_model_requested")} == \
        {k: v for k, v in switched.items() if k not in ("children", "amp_model", "amp_model_requested")}
    assert recorded["config"] == "/run/rigs/u.json" and recorded["started_at"] == switched["started_at"]
    assert rig.restart_arguments(recorded)[0] == "u"


@pytest.mark.parametrize("how, code", [("gone", "no_state"), ("another", "no_state"), ("project", "project_unreadable")])
def test_a_restart_that_could_not_be_recorded_or_put_back_is_refused_with_carla_untouched(amp_world, how, code):
    world = amp_world
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t")).ok
        pid = supervisor.held.children["amp"].proc.pid
        if how == "gone":
            state_file.clear_state()
        elif how == "another":
            state_file.write_state({**state_file.read_state(), "pgid": 1234})
        else:
            world.project.unlink()
        result = await supervisor.restart_amp("<new/>", {}, model="m", override="m")
        same = supervisor.held.children["amp"].proc.pid == pid and supervisor.held.children["amp"].proc.poll() is None
        await supervisor.down()
        return result, same

    result, same = run(go())
    assert not result.ok and result.restored is None and result.pid is None and result.code == code, result
    assert same, "Carla was not touched"
    assert len(world.spawner.carla_starts()) == 1


def test_the_restart_reads_and_writes_its_files_off_the_event_loop(amp_world, monkeypatch):
    world = amp_world
    supervisor = Supervisor(world.world, say=lambda m: None)
    seen = []
    for name in ("read_state", "write_state"):
        original = getattr(supervisor_module, name)

        def watched(*args, _original=original, _name=name):
            seen.append((_name, threading.current_thread() is threading.main_thread()))
            return _original(*args)

        monkeypatch.setattr(supervisor_module, name, watched)

    async def go():
        assert (await supervisor.up("t")).ok
        # The watch names a rig by reading the state file when a child exits
        # (`_running_name`), as it always has; the old Carla's exit is one.
        # That is the watch's read, not the restart's, and is set aside here.
        supervisor._running_name = lambda held: "t"
        seen.clear()
        result = await supervisor.restart_amp("<new/>", {}, model="m", override="m")
        calls = list(seen)
        await supervisor.down()
        return result, calls

    result, calls = run(go())
    assert result.ok
    restart_io = [c for c in calls if c[0] in ("read_state", "write_state")]
    assert ("write_state", False) in restart_io
    assert all(not on_loop for _, on_loop in restart_io), restart_io


# --------------------------------------------------------------------------- #
# The visualiser's tap (#195): started on demand, held by leases, realtime or
# nothing. `pw-loopback` is a sleeper unless a test says otherwise; links and
# threads are stood in, but for the tests that run fake programs.
# --------------------------------------------------------------------------- #

FIFO = (("pw-loopback", 0, 0), ("pw-data-loop", 1, 83))
NORMAL = (("pw-loopback", 0, 0), ("pw-data-loop", 0, 0))


class Ticks:
    """A clock a test moves on (`World.clock`)."""

    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def tap_world(world, **over):
    """The fixture's world with the tap's effects stood in: links made, a
    realtime thread, a clock the test moves, a short linger."""
    ticks = Ticks()
    linked: list = []
    fields = dict(link_tap=lambda config: linked.append(config) or [], tap_threads=lambda pid: FIFO,
                  clock=ticks, tap_lease=30.0, tap_linger=60.0)
    fields.update(over)
    world.world = dataclasses.replace(world.world, **fields)
    return ticks, linked


def taps_started(world) -> list[subprocess.Popen]:
    return [p for command, p in world.spawner.spawned if command[0] == "pw-loopback"]


def test_up_never_starts_a_tap(world):
    tap_world(world)
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t")).ok
        await asyncio.sleep(0.2)
        report = supervisor.tap_report()
        await supervisor.down()
        return report

    report = run(go())
    assert "pw-loopback" not in world.spawner.commands()
    assert report["running"] is False and report["offered"] is True


def test_a_tap_is_started_for_a_page_linked_checked_and_held_in_the_rigs_group(world):
    ticks, linked = tap_world(world)
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t")).ok
        answer = await supervisor.tap("page-a")
        tap = supervisor.held.children["vistap"].proc
        group = os.getpgid(tap.pid) == supervisor.held.pgid
        report = supervisor.tap_report()
        again = await supervisor.tap("page-a")
        await supervisor.down()
        return answer, tap, group, report, again

    answer, tap, group, report, again = run(go())
    assert answer.ok and answer.source == {"node": "sushi_rig_output", "label": "Sushi rig output"}
    assert (answer.lease, answer.renew) == (30.0, 10.0)
    assert group, "in the rig's group, so down takes it"
    assert linked == [world.root / "config" / "t.json"], "linked, from the config Sushi runs"
    assert report["running"] and report["pid"] == tap.pid and report["pages"] == 1
    assert again.ok and len(taps_started(world)) == 1, "a renewal starts nothing"
    assert tap.poll() is not None, "down took it with the group"


def test_two_pages_share_one_tap_and_it_stops_by_pid_after_the_linger_with_no_crash(world):
    ticks, _ = tap_world(world)
    lines: list[str] = []
    supervisor = Supervisor(world.world, say=lines.append)

    async def go():
        assert (await supervisor.up("t")).ok
        assert (await supervisor.tap("a")).ok and (await supervisor.tap("b")).ok
        tap = supervisor.held.children["vistap"].proc
        await supervisor.tap_release("a")
        await asyncio.sleep(0.2)
        still = tap.poll() is None
        await supervisor.tap_release("b")
        ticks.now += 59
        await asyncio.sleep(0.2)
        lingering = tap.poll() is None
        ticks.now += 2
        await settle_until(lambda: supervisor.tap_report()["stopped"] is not None)
        report = supervisor.tap_report()
        crashed = list(supervisor.crashed)
        children = set(supervisor.held.children)
        await supervisor.down()
        return still, lingering, report, crashed, children, tap

    still, lingering, report, crashed, children, tap = run(go())
    assert still, "b still held it"
    assert lingering, "kept for the linger after the last page let go"
    assert len(taps_started(world)) == 1
    assert tap.poll() is not None and report["stopped"]["why"] == "no page held its lease for 60s"
    assert crashed == [] and "vistap" not in children, "stopped on purpose: no crash, not held"


def test_a_lease_not_renewed_runs_out_and_the_tap_is_stopped(world):
    ticks, _ = tap_world(world)
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t")).ok
        assert (await supervisor.tap("a")).ok
        tap = supervisor.held.children["vistap"].proc
        ticks.now += 29
        await asyncio.sleep(0.2)
        held = tap.poll() is None
        ticks.now += 62  # the lease out at 30, then the 60 s linger
        await settle_until(lambda: supervisor.tap_stopped is not None)
        await supervisor.down()
        return held, list(supervisor.crashed)

    held, crashed = run(go())
    assert held and crashed == []


def test_a_trip_stops_the_tap_at_once_unless_another_page_holds_it(world):
    tap_world(world)
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t")).ok
        assert (await supervisor.tap("a")).ok and (await supervisor.tap("b")).ok
        tap = supervisor.held.children["vistap"].proc
        first = await supervisor.tap_release("a", at_once=True)
        alive = tap.poll() is None
        second = await supervisor.tap_release("b", at_once=True)
        report = supervisor.tap_report()
        await supervisor.down()
        return first, alive, second, tap, report

    first, alive, second, tap, report = run(go())
    assert first["stopped"] is False and alive, "b still listens"
    assert second == {"running": False, "stopped": True} and tap.poll() is not None
    assert "xrun safeguard tripped" in report["stopped"]["why"]


def test_a_tap_that_cannot_be_linked_is_refused_stopped_and_no_crash(world):
    tap_world(world, link_tap=lambda config: ["the visualiser tap could not be linked ..., so it was stopped"])
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t")).ok
        answer = await supervisor.tap("a")
        await asyncio.sleep(0.3)  # several watches, to see an exit if one were taken for a crash
        children, crashed, report = set(supervisor.held.children), list(supervisor.crashed), supervisor.tap_report()
        await supervisor.down()
        return answer, children, crashed, report

    answer, children, crashed, report = run(go())
    assert not answer.ok and answer.code == "not_linked" and "could not be linked" in answer.reason
    [tap] = taps_started(world)
    assert tap.poll() is not None and "vistap" not in children and crashed == []
    assert report["refused"]["code"] == "not_linked"


def test_a_tap_with_no_realtime_thread_is_refused_and_stopped_by_its_pid(world):
    """The threads of the stand-in itself, a Python sleeper at normal
    priority, read from /proc as the agent reads a real tap's."""
    tap_world(world, tap_threads=supervisor_module.threads_of, tap_realtime_wait=0.2)
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t")).ok
        answer = await supervisor.tap("a")
        report = supervisor.tap_report()
        await supervisor.down()
        return answer, report

    answer, report = run(go())
    [tap] = taps_started(world)
    assert not answer.ok and answer.code == "not_realtime"
    assert f"pid {tap.pid}" in answer.reason and "rtkit" in answer.reason
    assert tap.poll() is not None, "stopped"
    assert report["refused"]["code"] == "not_realtime" and report["running"] is False


def test_no_visualiser_tap_and_no_rig_held_are_refusals_that_start_nothing(world):
    tap_world(world)
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        nothing = await supervisor.tap("a")
        assert (await supervisor.up("t", visualiser_tap=False)).ok
        off = await supervisor.tap("a")
        await supervisor.down()
        return nothing, off

    nothing, off = run(go())
    assert (nothing.ok, nothing.code) == (False, "not_held")
    assert (off.ok, off.code) == (False, "off") and "--no-visualiser-tap" in off.reason
    assert "pw-loopback" not in world.spawner.commands()


def test_a_tap_that_stops_while_held_is_a_crash_with_the_sound_unaffected_and_is_started_again_when_asked(world):
    tap_world(world)
    go_file = world.root / "go"
    world.spawner.scripts["pw-loopback"] = crash_when(go_file, 1)
    lines: list[str] = []
    supervisor = Supervisor(world.world, say=lines.append)

    async def go():
        assert (await supervisor.up("t")).ok
        assert (await supervisor.tap("a")).ok
        go_file.touch()
        await settle_until(lambda: supervisor.crashed)
        crashed = list(supervisor.crashed)
        go_file.unlink()
        again = await supervisor.tap("a")
        await supervisor.down()
        return crashed, again

    (crash,), again = run(go())
    assert crash["name"] == "vistap" and crash["returncode"] == 1 and crash["phase"] == "running"
    assert crash["label"] == "the visualiser tap (pw-loopback)"
    assert crash["means"].startswith("the visualiser tap stopped: the sound is unaffected")
    assert any("vistap" in line and "Not restarted" in line for line in lines)
    assert again.ok and len(taps_started(world)) == 2, "started again because a page asked"


def test_an_exit_on_purpose_is_never_a_crash_whenever_the_sweep_sees_it(world):
    """The race of PR #200's review: a child stopped on purpose that a sweep
    sees go while it is still held is not a crash."""
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t")).ok
        child = supervisor.held.children["qpwgraph"]
        child.on_purpose = True
        child.proc.kill()
        child.proc.wait()
        supervisor._sweep(supervisor.held)
        crashed = list(supervisor.crashed)
        await supervisor.down()
        return crashed

    assert run(go()) == []


def test_the_agents_end_stops_the_tap_by_its_pid_and_leaves_the_rig_playing(world):
    tap_world(world)
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t")).ok
        assert (await supervisor.tap("a")).ok
        tap = supervisor.held.children["vistap"].proc
        sushi = supervisor.held.children["sushi"].proc
        pgid = supervisor.held.pgid
        await supervisor.release()
        return tap, sushi, pgid

    tap, sushi, pgid = run(go())
    try:
        assert tap.poll() is not None, "the tap went with the agent"
        assert sushi.poll() is None and pgid_alive(pgid), "the rig outlives the agent"
    finally:
        os.killpg(pgid, signal.SIGKILL)


def test_restart_takes_the_tap_and_starts_none(world):
    tap_world(world)
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t")).ok
        assert (await supervisor.tap("a")).ok
        tap = supervisor.held.children["vistap"].proc
        assert (await supervisor.restart()).ok
        await asyncio.sleep(0.2)
        report = supervisor.tap_report()
        await supervisor.down()
        return tap, report

    tap, report = run(go())
    assert tap.poll() is not None and report["running"] is False and len(taps_started(world)) == 1


FAKE_LINK = """import json, os, sys
db = os.environ["FAKE_GRAPH"]
links = json.load(open(db)) if os.path.exists(db) else []
if sys.argv[1:] == ["-l"]:
    for a, b in links:
        print(a); print("  |-> " + b)
    sys.exit(0)
links.append(sys.argv[1:3]); json.dump(links, open(db, "w")); sys.exit(0)
"""
FAKE_LOOPBACK = """import os, sys, time
open(os.environ["FAKE_TAP_ENV"], "w").write(os.environ.get("PIPEWIRE_CONFIG_NAME", ""))
time.sleep(60)
"""


def test_a_tap_is_linked_by_pw_link_from_the_master_and_started_realtime(world, tmp_path, monkeypatch):
    """With fake `pw-loopback` and `pw-link` programs, through the real
    `vistap.link`: the master's two ports into the tap's two, and the tap
    started with the realtime client config."""
    from sushi_rig import vistap

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for name, text in (("pw-link", FAKE_LINK), ("pw-loopback", FAKE_LOOPBACK)):
        (bin_dir / name).write_text(f"#!{sys.executable}\n{text}")
        (bin_dir / name).chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("FAKE_GRAPH", str(tmp_path / "graph.json"))
    monkeypatch.setenv("FAKE_TAP_ENV", str(tmp_path / "tap.env"))
    (world.root / "config" / "t.json").write_text(json.dumps(
        {"tracks": [{"name": "master", "outputs": [{"engine_bus": 0, "track_bus": 0}]}]}))
    tap_world(world, link_tap=vistap.link)
    world.spawner.scripts["pw-loopback"] = [str(bin_dir / "pw-loopback")]
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t")).ok
        answer = await supervisor.tap("a")
        await supervisor.down()
        return answer

    answer = run(go())
    assert answer.ok, answer
    assert json.loads((tmp_path / "graph.json").read_text()) == [
        ["sushi:audio_output_0", "sushi_rig_output_tap:input_FL"],
        ["sushi:audio_output_1", "sushi_rig_output_tap:input_FR"]]
    assert (tmp_path / "tap.env").read_text() == "client-rt.conf"


def test_the_tap_routes_answer_as_the_supervisor_does_and_only_this_machine(world, monkeypatch):
    pytest.importorskip("aiohttp")
    from aiohttp.test_utils import TestClient, TestServer

    from sushi_rig import agent as agent_module
    from sushi_rig.agent import Agent

    tap_world(world)
    supervisor = Supervisor(world.world, say=lambda m: None)
    agent = Agent(supervisor=supervisor)

    async def go():
        async with TestClient(TestServer(agent.app())) as client:
            refused = await client.post("/visualiser/tap", json={"page": "a"})
            refused = (refused.status, await refused.json())
            up = await client.post("/rig/up", json={"config_name": "t", "tuner": False})
            assert up.status == 200, await up.text()
            ok = await client.post("/visualiser/tap", json={"page": "a"})
            ok = (ok.status, await ok.json())
            bad = (await client.post("/visualiser/tap", json={"page": "a b"})).status
            extra = (await client.post("/visualiser/tap", json={"page": "a", "x": 1})).status
            health = await (await client.get("/health")).json()
            released = await client.post("/visualiser/tap/release", json={"page": "a", "now": True})
            released = (released.status, await released.json())
            monkeypatch.setattr(agent_module, "is_local", lambda remote: False)
            far = await client.post("/visualiser/tap", json={"page": "a"})
            far = (far.status, await far.json())
            await client.post("/rig/down")
            agent._executor.shutdown(wait=True)
            return refused, ok, bad, extra, health, released, far

    refused, ok, bad, extra, health, released, far = run(go())
    assert refused[0] == 409 and refused[1]["code"] == "not_held"
    assert ok == (200, {"ok": True, "source": {"node": "sushi_rig_output", "label": "Sushi rig output"},
                        "lease_s": 30.0, "renew_s": 10.0})
    assert bad == extra == 400
    tap = health["agent"]["supervisor"]["visualiser_tap"]
    assert tap["running"] is True and tap["pages"] == 1 and health["agent"]["supervisor"]["holds"]["children"]["vistap"]
    assert released == (200, {"ok": True, "running": False, "stopped": True})
    assert far[0] == 403 and far[1]["code"] == "not_local"


def test_the_load_counts_the_taps_nodes_only_while_it_runs(world):
    """XRUNS and LOAD count the tap while the agent runs one, and not once it
    has stopped (review of PR #200: the tile must not keep rising for a tap
    no page holds)."""
    pytest.importorskip("aiohttp")
    from sushi_rig.agent import Agent

    tap_world(world)
    supervisor = Supervisor(world.world, say=lambda m: None)
    agent = Agent(supervisor=supervisor)
    described = {"running": True, "children": {"sushi": {"pid": 1, "alive": True}}}

    async def go():
        assert (await supervisor.up("t")).ok
        before = agent._load_children(described)
        assert (await supervisor.tap("a")).ok
        during = agent._load_children(described)
        await supervisor.tap_release("a", at_once=True)
        after = agent._load_children(described)
        await supervisor.down()
        agent._executor.shutdown(wait=True)
        return before, during, after

    before, during, after = run(go())
    assert set(before) == {"sushi"} and set(during) == {"sushi", "vistap"} and set(after) == {"sushi"}


def test_no_visualiser_tap_reaches_prepare_and_restart_keeps_it(world):
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t", visualiser_tap=False)).ok
        assert (await supervisor.restart()).ok
        await supervisor.down()

    run(go())
    assert [a["visualiser_tap"] for a in world.asked] == [False, False]


def test_a_lease_left_from_a_tap_that_crashed_does_not_hold_up_the_next(world):
    """Page a's tap crashed; page b's started anew. a's lease was on the
    dead tap: left, it held the new one up after b let go (review of PR #200)."""
    tap_world(world)
    go_file = world.root / "go"
    world.spawner.scripts["pw-loopback"] = crash_when(go_file, 1)
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t")).ok
        assert (await supervisor.tap("a")).ok
        go_file.touch()
        await settle_until(lambda: supervisor.crashed)
        go_file.unlink()
        assert (await supervisor.tap("b")).ok
        released = await supervisor.tap_release("b", at_once=True)
        await supervisor.down()
        return released

    assert run(go()) == {"running": False, "stopped": True}


def test_a_release_from_a_page_whose_tap_has_gone_is_still_taken():
    """give_back when no tap runs: the lease goes too (`Leases` is per rig)."""
    from sushi_rig import vistap

    leases = vistap.Leases(30, 60)
    leases.take("a", 0)
    leases.give_back("a", 1)
    assert leases.pages(1) == []


def test_a_tap_that_exits_once_linked_is_refused_as_not_started_and_is_no_crash(world):
    """It exited between the links and the thread check: refused as an exit
    (`did_not_start`), not as `not_realtime`, and no crash recorded."""
    def link_then_die(config):
        tap = supervisor.held.children["vistap"].proc
        tap.kill()
        time.sleep(0.3)  # several watches see it gone, before the start does
        return []

    tap_world(world, link_tap=link_then_die)
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t")).ok
        answer = await supervisor.tap("a")
        await asyncio.sleep(0.3)  # watches, which would take the exit for a crash
        crashed = list(supervisor.crashed)
        await supervisor.down()
        return answer, crashed

    answer, crashed = run(go())
    assert not answer.ok and answer.code == "did_not_start" and "exited as it started" in answer.reason
    assert crashed == []


def test_the_tap_reads_no_file_on_the_loop(world, monkeypatch):
    """The state file (the running config, the rig's name) is read in the
    worker, not on the event loop, as the tap starts and stops."""
    import threading as threads

    tap_world(world)
    on_loop: list[str] = []
    real = supervisor_module.read_state

    def watched():
        if threads.current_thread() is threads.main_thread():
            on_loop.append("read_state")
        return real()

    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t")).ok
        monkeypatch.setattr(supervisor_module, "read_state", watched)
        assert (await supervisor.tap("a")).ok
        await supervisor.tap_release("a", at_once=True)
        monkeypatch.setattr(supervisor_module, "read_state", real)
        await supervisor.down()

    run(go())
    assert on_loop == []


def test_a_tap_is_recorded_beside_the_state_file_while_it_runs(world):
    from sushi_rig import vistap

    tap_world(world)
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t")).ok
        assert (await supervisor.tap("a")).ok
        pid, pgid = supervisor.held.children["vistap"].proc.pid, supervisor.held.pgid
        during = vistap.read_record()
        described = rig.describe_rig()
        await supervisor.tap_release("a", at_once=True)
        after = vistap.read_record()
        assert (await supervisor.tap("a")).ok
        await supervisor.down()
        return pid, pgid, during, described, after, vistap.read_record()

    pid, pgid, during, described, after, downed = run(go())
    assert (during["pid"], during["pgid"]) == (pid, pgid) and during["starttime"]
    assert described["visualiser_tap"] == {"pid": pid, "alive": True, "owner_alive": True}
    assert after is None, "removed when it stopped"
    assert downed is None, "and when down stopped the group"


def left_tap(tmp_path, name="pw-loopback"):
    """A process standing in for a tap an agent left: a Python run by a link
    named `name`, so its comm, as /proc says it, is that name."""
    link = tmp_path / name
    if not link.exists():
        link.symlink_to(sys.executable)
    return subprocess.Popen([str(link), "-c", "import time; time.sleep(60)"], start_new_session=True)


def test_a_tap_an_earlier_agent_left_is_stopped_by_its_pid_at_the_next_agents_start(world, tmp_path):
    """The agent died by SIGKILL with a tap running: its leases and watch
    went with it, KillMode=process kept the tap. The next agent finds it by
    its record, checks it is that process, and stops it by pid."""
    from sushi_rig import vistap

    gone = subprocess.Popen([sys.executable, "-c", "pass"])
    gone.wait()
    left = left_tap(tmp_path)
    other = left_tap(tmp_path)
    try:
        vistap.write_record(left.pid, left.pid, owner=gone.pid)  # its agent is gone
        described = rig.describe_rig(
            {"supervisor_pid": left.pid, "pgid": left.pid, "children": {}, "started_at": "x",
             "config_name": "t"},
            alive=lambda pid: True, group_alive=lambda pgid: True)
        supervisor = Supervisor(world.world, say=lambda m: None)
        run(supervisor.tidy_orphan_tap())
        assert left.wait(timeout=10) is not None, "stopped"
        assert vistap.read_record() is None and supervisor.tap_orphan["pid"] == left.pid
        assert supervisor.tap_orphan["stopped"] is True
        assert described["visualiser_tap"] == {"pid": left.pid, "alive": True, "owner_alive": False}
        assert "  vistap     pid %d  (the visualiser's tap on the rig's output)" % left.pid in rig.status_lines(described)

        # A record whose pid is now another process (a reused pid): not touched.
        vistap.write_record(other.pid, other.pid, owner=gone.pid)
        record = vistap.read_record()
        vistap.record_path().write_text(json.dumps({**record, "starttime": record["starttime"] + 1}))
        run(Supervisor(world.world, say=lambda m: None).tidy_orphan_tap())
        assert other.poll() is None, "not the tap it recorded: left alone"
        assert vistap.read_record() is None, "and the stale record cleared"
    finally:
        for proc in (left, other):
            if proc.poll() is None:
                proc.kill()
            proc.wait()


def test_a_tap_whose_agent_still_runs_is_left_to_it(world, tmp_path):
    """A second agent (another port, a dev run) must not stop the tap the
    first holds for its pages: the record names its owner, which still runs."""
    from sushi_rig import vistap

    owner = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    tap = left_tap(tmp_path)
    try:
        vistap.write_record(tap.pid, tap.pid, owner=owner.pid)
        supervisor = Supervisor(world.world, say=lambda m: None)
        run(supervisor.tidy_orphan_tap())
        assert tap.poll() is None and supervisor.tap_orphan is None, "left to the agent that holds it"
        assert vistap.read_record()["pid"] == tap.pid
        owner.kill()
        owner.wait()
        run(supervisor.tidy_orphan_tap())
        assert tap.wait(timeout=10) is not None, "its agent gone: stopped"
    finally:
        for proc in (owner, tap):
            if proc.poll() is None:
                proc.kill()
            proc.wait()


def test_a_recorded_pid_that_is_not_a_pw_loopback_is_never_signalled(world, tmp_path):
    """The start time matches, the name does not: refused, nothing signalled."""
    from sushi_rig import vistap

    gone = subprocess.Popen([sys.executable, "-c", "pass"])
    gone.wait()
    impostor = left_tap(tmp_path, name="not-a-tap")
    try:
        vistap.write_record(impostor.pid, impostor.pid, owner=gone.pid)
        supervisor = Supervisor(world.world, say=lambda m: None)
        run(supervisor.tidy_orphan_tap())
        time.sleep(0.3)
        assert impostor.poll() is None, "not signalled"
        assert supervisor.tap_orphan["stopped"] is False and "not-a-tap" in supervisor.tap_orphan["refused"]
    finally:
        impostor.kill()
        impostor.wait()

def test_a_tap_no_agent_holds_still_counts_in_the_load():
    pytest.importorskip("aiohttp")
    from sushi_rig.agent import Agent

    agent = Agent()
    described = {"running": True, "children": {"sushi": {"pid": 1, "alive": True}},
                 "visualiser_tap": {"pid": 12, "alive": True}}
    try:
        assert set(agent._load_children(described)) == {"sushi", "vistap"}
        assert set(agent._load_children({**described, "visualiser_tap": {"pid": 12, "alive": False}})) == {"sushi"}
    finally:
        agent._executor.shutdown(wait=True)


def test_a_steps_timing_marks_are_its_phases_in_order_and_end_with_its_end(world):
    """The play log's phases (playlog.phases) come from these marks, which
    change nothing the step does: the start is the one the test above pins."""
    from sushi_rig.playlog import phases

    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        up = await supervisor.run(["up", "t"])
        up_marks = list(supervisor.marks)
        down = await supervisor.run(["down"])
        return up, up_marks, down, list(supervisor.marks)

    up, up_marks, down, down_marks = run(go())
    assert up.ok and down.ok
    assert up_marks[-1][0] == "end" and down_marks[-1][0] == "end"
    times = [at for _, at in up_marks]
    assert times == sorted(times)
    named = [p["phase"] for p in phases(up_marks)]
    assert named[0] == "prepare" and "sushi_up" in named and "links" in named
    assert all(p["s"] >= 0 for p in phases(up_marks))
    assert [p["phase"] for p in phases(down_marks)] == ["stop"], "the marks are the last step's own"


# --------------------------------------------------------------------------- #
# Sushi's place in the audio graph (the rig review's B2d)
# --------------------------------------------------------------------------- #

def _graph_world(world, said: list):
    """`world`, its graph looked at every tick, each look answering the
    first of `said` (kept once it is the last): None is Sushi in the graph,
    an exception a look that could not be made."""
    looks: list[int] = []

    def look():
        looks.append(1)
        answer = said.pop(0) if len(said) > 1 else said[0]
        if isinstance(answer, Exception):
            raise answer
        return answer

    world.world = dataclasses.replace(world.world, graph_look=look, graph_every=0.0)
    return looks


async def _until(test, timeout=5.0):
    deadline = time.monotonic() + timeout
    while not test():
        assert time.monotonic() < deadline, "timed out"
        await asyncio.sleep(0.02)


def test_sushi_dropped_from_the_audio_graph_is_a_supervisor_problem_said_and_pushed(world):
    """B2d: a PipeWire restarted left every child alive and Sushi out of the
    graph, the rig silent for good and /health green. Two looks in a row
    that find it so are a problem (`kind: graph`), said on stderr and pushed
    to the pages; one is not, so a slow answer under load is no alarm."""
    gone = "Sushi is not in the audio graph, though it is running: (test)"
    said = [None, gone, None, gone, gone]
    looks = _graph_world(world, said)
    lines: list[str] = []
    pushed: list[int] = []
    supervisor = Supervisor(world.world, say=lines.append)
    supervisor.changed = lambda: pushed.append(1)

    async def go():
        assert (await supervisor.up("t")).ok
        await _until(lambda: any(p["kind"] == "graph" for p in supervisor.problems))
        out = (len(looks), list(supervisor.problems), list(supervisor.crashed))
        await supervisor.down()
        return out

    seen, problems, crashed = run(go())
    assert seen >= 5, "one miss alone (the second look) was not a problem"
    [problem] = problems
    assert problem["kind"] == "graph" and problem["message"] == gone
    assert crashed == []
    assert lines.count(gone) == 1 and pushed, (lines, pushed)


def test_a_graph_that_answers_again_takes_the_problem_away(world):
    """A PipeWire that was only stalled comes back by itself: the problem
    goes, said and pushed, and nothing else changes."""
    stalled = "the audio graph is not answering (test)"
    said = [stalled, stalled, stalled, None]
    _graph_world(world, said)
    lines: list[str] = []
    supervisor = Supervisor(world.world, say=lines.append)

    async def go():
        assert (await supervisor.up("t")).ok
        await _until(lambda: any(p["kind"] == "graph" for p in supervisor.problems))
        await _until(lambda: not any(p["kind"] == "graph" for p in supervisor.problems))
        await supervisor.down()

    run(go())
    assert lines.count(stalled) == 1, "said once, not every look"
    assert "Sushi is in the audio graph again, and PipeWire answers" in lines


def test_the_graph_is_not_looked_at_for_a_sushi_that_exited_or_by_a_failing_look(world):
    """A Sushi that exited is its crash's to say, not the graph's; and a
    look that raises is no finding."""
    def broken():
        raise OSError("no pw-dump (test)")

    world.world = dataclasses.replace(world.world, graph_look=broken, graph_every=0.0)
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t")).ok
        await asyncio.sleep(0.3)
        out = list(supervisor.problems)
        await supervisor.down()
        return out

    assert run(go()) == []
    looks = _graph_world(world, ["gone (test)"])
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def crash():
        assert (await supervisor.up("t")).ok
        # Exited, before the watch looks again: a kill takes effect when the
        # process is next run, and on a loaded machine the watch looked twice
        # first, at a Sushi still running, and found it gone each time
        # (the stand-in's answer), which is a graph problem. A look Sushi
        # exits during is the next test's.
        sushi = supervisor.held.children["sushi"].proc
        sushi.kill()
        sushi.wait(timeout=5)
        await _until(lambda: supervisor.crashed)
        before = len(looks)
        await asyncio.sleep(0.3)
        out = (len(looks) - before, list(supervisor.problems))
        await supervisor.down()
        return out

    more, problems = run(crash())
    assert more <= 1 and not any(p["kind"] == "graph" for p in problems), (more, problems)


def test_a_look_that_sushi_exits_during_is_no_finding(world):
    """A look begun while Sushi ran, which it exited during, lands after the
    watch has seen the exit: its crash's to say, so it is no miss. Counted,
    it made GRAPH_MISSES with the misses before it, and a graph problem
    beside the crash (seen under 40 busy loops, 9 runs in 40 of the test
    above). Here the look itself kills Sushi and waits for it to go."""
    from sushi_rig.supervisor import GRAPH_MISSES

    supervisor = None
    looks: list[int] = []

    def look():
        looks.append(1)
        if len(looks) == GRAPH_MISSES:
            sushi = supervisor.held.children["sushi"].proc
            sushi.kill()
            sushi.wait(timeout=5)
        return "gone (test)"

    world.world = dataclasses.replace(world.world, graph_look=look, graph_every=0.0)
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t")).ok
        await _until(lambda: supervisor.crashed)
        await asyncio.sleep(0.3)
        out = (len(looks), list(supervisor.problems), [c["name"] for c in supervisor.crashed])
        await supervisor.down()
        return out

    made, problems, crashed = run(go())
    assert made == GRAPH_MISSES and crashed == ["sushi"], (made, crashed)
    assert not any(p["kind"] == "graph" for p in problems), problems


def test_pipewire_stalling_then_dying_keeps_its_problem_and_a_failed_look_counts_neither_way(world, monkeypatch):
    """#344's review: a pw-dump that failed was None, "Sushi is in the
    graph", so a PipeWire that stalled and then died cleared its own
    warning, saying "in the audio graph again" while the rig was silent.
    Through the real look, `pw-dump` standing in: stalled twice is a
    problem, and dead after it keeps one. And a look that could not be made
    (no `pw-dump`) between two misses neither resets the count nor clears."""
    from sushi_rig import patchbay as patchbay_module
    from sushi_rig.patchbay import PatchbayError
    from sushi_rig.supervisor import sushi_graph_problem

    answers = ["stalled", "stalled", "down", "down", "down", "down"]

    def dump(timeout):
        answer = answers.pop(0) if len(answers) > 1 else answers[0]
        raise PatchbayError({
            "stalled": [f"pw-dump did not answer within {timeout:g}s"],
            "down": ["pw-dump failed (exit 255): can't connect: Host is down"],
            "missing": ["pw-dump is not installed, so the live graph cannot be read"],
        }[answer])

    monkeypatch.setattr(patchbay_module, "read_pw_dump", dump)
    world.world = dataclasses.replace(world.world, graph_look=lambda: sushi_graph_problem(), graph_every=0.0)
    lines: list[str] = []
    supervisor = Supervisor(world.world, say=lines.append)

    async def go(until):
        assert (await supervisor.up("t")).ok
        await _until(until)
        await asyncio.sleep(0.2)
        out = [p["message"] for p in supervisor.problems]
        await supervisor.down()
        return out

    problems = run(go(lambda: len(answers) == 1))
    assert len(problems) == 1 and problems[0].startswith("PipeWire is not running"), problems
    assert not any("in the audio graph again" in line for line in lines), lines

    answers[:] = ["stalled", "missing", "stalled", "missing"]
    lines.clear()
    problems = run(go(lambda: len(answers) == 1))
    assert len(problems) == 1 and problems[0].startswith("the audio graph is not answering"), problems


def test_a_graph_problem_changing_its_words_is_said_and_pushed_once(world):
    """#344's review: a PipeWire stalled one look and missing Sushi the
    next said and pushed a new problem every 5 s. While a graph problem
    stands its words follow the last look, quietly."""
    stalled = "the audio graph is not answering (test)"
    gone = "Sushi is not in the audio graph, though it is running: (test)"
    said = [stalled, gone, stalled, gone, stalled, gone, gone]
    _graph_world(world, said)
    lines: list[str] = []
    pushed: list[int] = []
    supervisor = Supervisor(world.world, say=lines.append)
    supervisor.changed = lambda: pushed.append(1)

    async def go():
        assert (await supervisor.up("t")).ok
        await _until(lambda: len(said) == 1)
        await asyncio.sleep(0.1)
        out = [dict(p) for p in supervisor.problems]
        await supervisor.down()
        return out

    problems = run(go())
    [problem] = problems
    assert problem["message"] == gone, "the words follow the last look"
    assert [line for line in lines if line in (stalled, gone)] == [gone], lines
    assert len(pushed) == 1, pushed


def test_a_graph_problem_goes_with_a_stop(world):
    """#344's review: after a clean Stop the Agent lamp stayed red with a
    graph problem of a rig no longer playing."""
    _graph_world(world, ["Sushi is not in the audio graph, though it is running: (test)"])
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t")).ok
        await _until(lambda: any(p["kind"] == "graph" for p in supervisor.problems))
        assert (await supervisor.down()).ok
        return list(supervisor.problems)

    assert run(go()) == []


# The real default look, taken before conftest stands in for it.
_REAL_GRAPH_NOW = supervisor_module._graph_now

# What the graph's words say to do about PipeWire (#344's re-review): a
# Restart, which guards unsaved work, once PipeWire answers.
RESTART_PIPEWIRE = 'restart PipeWire (systemctl --user restart pipewire), then restart the rig; if the start is refused as cannot be wired, wait a moment and try again'


def test_a_supervisor_looks_at_the_graph_through_sushi_graph_problem_by_default(monkeypatch):
    """`World()`'s look is `sushi_graph_problem`, through the module's name
    (conftest stands in for it there, so no test asks this machine)."""
    reads = []
    monkeypatch.setattr(supervisor_module, "sushi_graph_problem", lambda read=None: reads.append(read) or "asked (test)")
    monkeypatch.setattr(supervisor_module, "_graph_now", _REAL_GRAPH_NOW)
    assert World().graph_look() == "asked (test)"
    assert len(reads) == 1 and callable(reads[0]), "on the dump the looks share (test_shared_dump.py)"


def test_what_the_graph_says_is_read_off_pw_dump(monkeypatch):
    """`sushi_graph_problem`: the captured rig's graph has Sushi; one
    without it says so; a `pw-dump` that does not answer in time is a
    graph not answering; no `pw-dump` at all is nothing to say."""
    from sushi_rig import patchbay as patchbay_module
    from sushi_rig.patchbay import PatchbayError
    from sushi_rig.supervisor import sushi_graph_problem

    dump = (Path(__file__).parent / "fixtures" / "pw-dump-rig.json").read_text()
    monkeypatch.setattr(patchbay_module, "read_pw_dump", lambda timeout: dump)
    assert sushi_graph_problem() is None
    objects = [o for o in json.loads(dump)
               if (o.get("info") or {}).get("props", {}).get("node.name") != "sushi"]
    monkeypatch.setattr(patchbay_module, "read_pw_dump", lambda timeout: json.dumps(objects))
    assert sushi_graph_problem().startswith("Sushi is not in the audio graph, though it is running")

    def slow(timeout):
        raise PatchbayError([f"pw-dump did not answer within {timeout:g}s"])

    monkeypatch.setattr(patchbay_module, "read_pw_dump", slow)
    stalled = sushi_graph_problem()
    assert stalled.startswith("the audio graph is not answering (pw-dump did not answer within 2s)")
    assert stalled.endswith("If it goes on, " + RESTART_PIPEWIRE), "a rig restart is refused while it is stalled"
    monkeypatch.setattr(patchbay_module, "read_pw_dump", lambda timeout: json.dumps(objects))
    absent = sushi_graph_problem()
    assert "POST /rig/restart" not in absent, "a player's words, not the API's"
    assert absent.endswith("restart the rig (Save first if you've changed it)"), (
        "a Restart, which guards unsaved work; a Stop and Start reloads the rig file and loses it")
    assert "stop the rig" not in absent


def test_pipewire_down_is_said_and_only_a_look_that_cannot_be_made_says_nothing(monkeypatch):
    """#344's review: with no PipeWire, pw-dump exits 255 at once ("can't
    connect: Host is down"). That was None, Sushi in the graph: a PipeWire
    plainly down was never said. It is a finding now; no `pw-dump` at all,
    one that cannot be run, or an answer that cannot be read, is a look
    that could not be made (`GraphUnseen`), which counts neither way."""
    from sushi_rig import patchbay as patchbay_module
    from sushi_rig.patchbay import PatchbayError
    from sushi_rig.supervisor import GraphUnseen, sushi_graph_problem

    def down(timeout):
        raise PatchbayError(["pw-dump failed (exit 255): can't connect: Host is down"])

    monkeypatch.setattr(patchbay_module, "read_pw_dump", down)
    said = sushi_graph_problem()
    assert said.startswith("PipeWire is not running (pw-dump failed (exit 255): can't connect: Host is down)")
    assert said.endswith(RESTART_PIPEWIRE) and "stop the rig" not in said
    for problem in ("pw-dump is not installed, so the live graph cannot be read",
                    "pw-dump could not be run: [Errno 13] Permission denied"):
        def cannot(timeout, problem=problem):
            raise PatchbayError([problem])

        monkeypatch.setattr(patchbay_module, "read_pw_dump", cannot)
        with pytest.raises(GraphUnseen, match=re.escape(problem)):
            sushi_graph_problem()
    monkeypatch.setattr(patchbay_module, "read_pw_dump", lambda timeout: "not json")
    with pytest.raises(GraphUnseen):
        sushi_graph_problem()
    monkeypatch.setattr(patchbay_module, "read_pw_dump", lambda timeout: "[]")
    assert sushi_graph_problem().startswith("Sushi is not in the audio graph"), "an empty graph has no Sushi"


# --------------------------------------------------------------------------- #
# Every link of the loaded patchbay, while a rig plays (the rig review's B2e)
# --------------------------------------------------------------------------- #

def _links_world(world, said: list):
    """`world`, its patchbay's links looked at every tick, each look
    answering the first of `said` (kept once it is the last), and every
    look's (patchbay, running) recorded."""
    looks: list[tuple] = []

    def look(patchbay, running):
        looks.append((patchbay, set(running)))
        return said.pop(0) if len(said) > 1 else said[0]

    world.world = dataclasses.replace(world.world, links_look=look, links_every=0.0)
    return looks


LINKED = {"linked": True, "missing": []}
DROPPED = {"linked": False, "missing": [["sushi:audio_output_0", "iface:playback_FL"]]}


def test_a_link_dropped_while_a_rig_plays_is_kept_for_health_said_and_pushed(world):
    """B2e: with qpwgraph gone, a link dropped is never made again, and the
    channel it fed is silent while /health said nothing. Every link of the
    loaded patchbay is looked at while the rig plays: /health's
    `supervisor.links` says which are missing, the log says so once, the
    pages are pushed, and a link made again is said and pushed too."""
    said = [LINKED, DROPPED, DROPPED, DROPPED, LINKED]
    looks = _links_world(world, said)
    lines: list[str] = []
    pushed: list[int] = []
    supervisor = Supervisor(world.world, say=lines.append)
    supervisor.changed = lambda: pushed.append(1)
    seen: list = []

    async def go():
        assert supervisor.describe()["links"] is None, "no rig, no look"
        assert (await supervisor.up("t")).ok
        await _until(lambda: (supervisor.describe()["links"] or {}).get("linked") is False)
        seen.append(supervisor.describe()["links"])
        seen.append(rig._patchbay_in(supervisor.held.launch.children, supervisor.held.launch.root))
        await _until(lambda: len(said) == 1 and supervisor.describe()["links"]["linked"] is True)
        await supervisor.down()

    run(go())
    dropped, patchbay = seen
    assert (dropped["linked"], dropped["missing"]) == (False, DROPPED["missing"])
    assert dropped["patchbay"] == patchbay.name and dropped["at"]
    assert looks[0][0] == patchbay
    assert all("amp" not in running and "sushi" in running for _, running in looks), looks
    missing = [line for line in lines if line.startswith("not linked now in ")]
    assert missing == [f"not linked now in {patchbay.name}: sushi:audio_output_0 -> iface:playback_FL. A channel "
                       "fed by one is silent; qpwgraph is running and has not made them: a device missing from "
                       "the graph (an interface unplugged) is linked again when it is back; otherwise restart "
                       "the rig (Save first if you've changed it)"], lines
    assert lines.count(f"every link in {patchbay.name} is made again") == 1
    assert len(pushed) == 2, "the drop and the link made again; not the first look, nor the same again"
    assert supervisor.describe()["links"] is None, "a rig gone down has no links to say"


def test_the_links_are_not_looked_at_while_a_child_is_restarted_alone_and_a_failing_look_says_nothing(world):
    """A child restarted alone (`restarting`) has its links coming and going;
    a look that raises is no finding, and keeps no answer."""
    def broken(patchbay, running):
        raise OSError("no pw-link (test)")

    world.world = dataclasses.replace(world.world, links_look=broken, links_every=0.0)
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t")).ok
        await asyncio.sleep(0.3)
        out = (supervisor.describe()["links"], list(supervisor.problems))
        await supervisor.down()
        return out

    assert run(go()) == (None, [])
    looks = _links_world(world, [LINKED])
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def restarting():
        assert (await supervisor.up("t")).ok
        await _until(lambda: looks)
        supervisor.held.restarting.add("amp")
        await asyncio.sleep(0.1)
        before = len(looks)
        await asyncio.sleep(0.3)
        out = len(looks) - before
        supervisor.held.restarting.discard("amp")
        await _until(lambda: len(looks) > before)
        await supervisor.down()
        return out

    assert run(restarting()) == 0


# The real default look, taken before conftest stands in for it.
_REAL_LINKS_NOW = supervisor_module._links_now


def test_a_supervisor_looks_at_the_links_through_patchbay_links_now_by_default(monkeypatch, tmp_path):
    asked = []
    dumps = []
    monkeypatch.setattr(rig, "patchbay_links_now",
                        lambda patchbay, running, dump=None, listing=None: dumps.append((dump, listing))
                        or asked.append((patchbay, running)) or DROPPED)
    monkeypatch.setattr(supervisor_module, "_links_now", _REAL_LINKS_NOW)
    assert World().links_look(tmp_path / "p.qpwgraph", {"sushi"}) == DROPPED
    assert asked == [(tmp_path / "p.qpwgraph", {"sushi"})]
    assert callable(dumps[0][0]) and callable(dumps[0][1]), "on the dump and listing the looks share (test_shared_dump.py)"
    assert World().links_every == supervisor_module.LINKS_EVERY == 10.0


def test_the_amps_own_links_are_left_to_its_wiring_look(amp_world):
    """The amp's two links are `amp_wiring`'s (#246), said as "Amp not
    wired": this look leaves them out, as the start's check does after an
    amp restart (#274), so one dropped link is not said twice."""
    looks = _links_world(amp_world, [LINKED])
    supervisor = Supervisor(amp_world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t")).ok
        assert "amp" in supervisor.held.children
        await _until(lambda: looks)
        await supervisor.down()

    run(go())
    assert all("amp" not in running and {"sushi", "qpwgraph"} <= running for _, running in looks), looks


# #347's review of B2e
# --------------------------------------------------------------------------- #

def test_one_look_that_finds_a_link_missing_is_not_a_drop(world):
    """A profile change, a re-enumeration or qpwgraph remaking a link (about
    0.2 s) was one look said as "not linked now", and "made again" a look
    later, with two pushes. A drop is said once a look `links_settle`
    seconds later finds the same links missing."""
    said = [LINKED, DROPPED, LINKED]
    looks = _links_world(world, said)
    lines: list[str] = []
    pushed: list[int] = []
    supervisor = Supervisor(world.world, say=lines.append)
    supervisor.changed = lambda: pushed.append(1)

    async def go():
        assert (await supervisor.up("t")).ok
        await _until(lambda: len(said) == 1 and len(looks) > 3)
        out = supervisor.describe()["links"]
        await supervisor.down()
        return out

    links = run(go())
    assert links["linked"] is True
    assert not [line for line in lines if "linked now" in line or "made again" in line], lines
    assert pushed == []


def test_links_whose_child_exited_are_not_made_again(world):
    """A Sushi that dies takes its links out of the wanted ones, and the
    next look found every link made: "made again" of links that were not.
    Said made again only of a look over the children that found them
    missing; a crash is the crash's to say."""
    def look(patchbay, running):
        return DROPPED if "sushi" in running else LINKED

    world.world = dataclasses.replace(world.world, links_look=look, links_every=0.0)
    lines: list[str] = []
    supervisor = Supervisor(world.world, say=lines.append)

    async def go():
        assert (await supervisor.up("t")).ok
        await _until(lambda: (supervisor.describe()["links"] or {}).get("linked") is False)
        os.kill(supervisor.held.children["sushi"].proc.pid, signal.SIGKILL)
        await _until(lambda: supervisor.describe()["links"]["linked"] is True)
        await supervisor.down()

    run(go())
    assert [line for line in lines if line.startswith("not linked now")], lines
    assert not [line for line in lines if "made again" in line], lines


def test_a_look_whose_child_exited_while_it_looked_is_dropped(world):
    """A child of the look's `running` that exits while it is in flight
    makes its answer of a rig that is not there any more."""
    gate = threading.Event()
    answered: list[int] = []

    def look(patchbay, running):
        if "sushi" not in running:
            gate.wait(5)  # no answer once Sushi is gone: only the look under way counts
            return LINKED
        if len(answered) < 2:
            answered.append(1)
            return DROPPED
        proc = supervisor.held.children["sushi"].proc
        proc.kill()
        proc.wait()
        answered.append(1)
        return LINKED

    world.world = dataclasses.replace(world.world, links_look=look, links_every=0.0)
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t")).ok
        await _until(lambda: len(answered) >= 3)
        await asyncio.sleep(0.2)
        out = supervisor.describe()["links"]
        gate.set()
        await supervisor.down()
        return out

    assert run(go())["linked"] is False


def test_links_the_start_warned_of_are_not_said_again_and_the_advice_follows_qpwgraph(world):
    """The first look repeated the start's warning within a moment, with
    advice wrong while qpwgraph runs and for an interface unplugged. A
    first look finding links missing after a start that warned of links not
    made is kept quietly; a drop later is said with advice for whether
    qpwgraph runs, and its links capped as the start caps them."""
    many = {"linked": False, "missing": [[f"sushi:audio_output_{i}", "iface:playback_FL"] for i in range(8)]}
    world.world = dataclasses.replace(
        world.world, link_problems=lambda plan, root, running, rig_run: [
            "1 link(s) in t.qpwgraph were not made: sushi:audio_output_0 -> iface:playback_FL. (test)"])
    _links_world(world, [DROPPED])
    lines: list[str] = []
    supervisor = Supervisor(world.world, say=lines.append)

    async def go(until):
        assert (await supervisor.up("t")).ok
        await _until(until)
        await asyncio.sleep(0.2)
        out = supervisor.describe()["links"]
        await supervisor.down()
        return out

    links = run(go(lambda: supervisor.describe()["links"] is not None))
    assert links["linked"] is False, "kept for /health"
    assert not [line for line in lines if "linked now" in line], lines

    world.world = dataclasses.replace(world.world, link_problems=lambda plan, root, running, rig_run: [])
    said = [LINKED, many]
    _links_world(world, said)
    lines.clear()
    supervisor = Supervisor(world.world, say=lines.append)
    run(go(lambda: (supervisor.describe()["links"] or {}).get("linked") is False))
    [line] = [line for line in lines if "linked now" in line]
    assert "sushi:audio_output_5 -> iface:playback_FL and 2 more." in line, line
    assert "qpwgraph is running and has not made them" in line, line
    assert "Save first if you've changed it" in line, line


def test_links_are_not_said_for_a_rig_stopping(world):
    looks = _links_world(world, [LINKED])
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t")).ok
        await _until(lambda: supervisor.describe()["links"] is not None)
        supervisor.held.stopping = True
        stopping = supervisor.describe()["links"]
        supervisor.held.stopping = False
        supervisor.held.stuck = True
        stuck = supervisor.describe()["links"]
        supervisor.held.stuck = False
        await supervisor.down()
        return stopping, stuck

    assert run(go()) == (None, None)


def test_a_drop_seen_once_before_a_child_is_restarted_alone_is_not_said_on_one_look_after(world):
    """A drop seen once waits for a second look (`LINKS_SETTLE`); a child
    restarted alone between the two makes a rig whose links are not the
    first look's, so the look after the restart starts the wait again."""
    calls: list[int] = []
    lines: list[str] = []
    supervisor = Supervisor(world.world, say=lines.append)

    def look(patchbay, running):
        calls.append(1)
        if len(calls) == 2:
            supervisor.held.restarting.add("sushi")
        return DROPPED if len(calls) in (2, 3) else LINKED

    supervisor.world = dataclasses.replace(world.world, links_look=look, links_every=0.0)

    async def go():
        assert (await supervisor.up("t")).ok
        await _until(lambda: len(calls) >= 2)
        await asyncio.sleep(0.3)
        supervisor.held.restarting.discard("sushi")
        await _until(lambda: len(calls) >= 5)
        await supervisor.down()

    run(go())
    assert not [line for line in lines if line.startswith("not linked now in ")], lines


def test_a_drop_is_looked_at_again_a_settle_after_not_a_whole_look_after(world):
    """The second look that makes a drop said comes `links_settle` seconds
    after the first, not `links_every`: a drop is said within seconds."""
    looks = _links_world(world, [DROPPED])
    world.world = dataclasses.replace(world.world, links_every=60.0, links_settle=0.05)
    lines: list[str] = []
    supervisor = Supervisor(world.world, say=lines.append)

    async def go():
        assert (await supervisor.up("t")).ok
        await _until(lambda: any(line.startswith("not linked now in ") for line in lines), timeout=3.0)
        await supervisor.down()

    run(go())
    assert len(looks) == 2, looks


def test_with_qpwgraph_gone_the_advice_is_to_restart_the_rig(world):
    """qpwgraph makes nothing once it has exited: a drop said then is not
    waited on as one it may make again."""
    def look(patchbay, running):
        return LINKED if "qpwgraph" in running else DROPPED

    world.world = dataclasses.replace(world.world, links_look=look, links_every=0.0)
    lines: list[str] = []
    supervisor = Supervisor(world.world, say=lines.append)

    async def go():
        assert (await supervisor.up("t")).ok
        await _until(lambda: (supervisor.describe()["links"] or {}).get("linked") is True)
        os.kill(supervisor.held.children["qpwgraph"].proc.pid, signal.SIGKILL)
        await _until(lambda: any(line.startswith("not linked now") for line in lines))
        await supervisor.down()

    run(go())
    missing = [line for line in lines if line.startswith("not linked now")]
    assert len(missing) == 1 and missing[0].endswith(
        "A channel fed by one is silent; qpwgraph is not running to make them again: restart the rig "
        "(Save first if you've changed it)"), lines


def test_two_looks_finding_different_links_missing_are_not_one_drop(world):
    """A drop is said when a second look finds the same links missing; a
    graph still changing between the two looks is waited on again."""
    other = {"linked": False, "missing": [["sushi:audio_output_1", "iface:playback_FR"]]}
    looks = _links_world(world, [LINKED, DROPPED, other, LINKED])
    lines: list[str] = []
    supervisor = Supervisor(world.world, say=lines.append)

    async def go():
        assert (await supervisor.up("t")).ok
        await _until(lambda: len(looks) >= 6)
        await supervisor.down()

    run(go())
    assert not [line for line in lines if line.startswith("not linked now")], lines


FLAPPING = {"linked": False, "missing": [["sushi:audio_output_0", "iface:playback_FL"],
                                         ["iface:capture_1", "sushi:audio_input_1"]]}


def test_a_drop_with_a_link_flapping_beside_it_is_said_and_the_looks_slow_again(world):
    """A link really gone and a second one coming and going between looks
    made every look a new set: the drop waited for ever, unsaid, and the
    links were looked at every settle instead of every look. A link missing
    from two looks in a row is said, whatever else comes and goes; the one
    that flaps is not, and the looks go back to their own pace."""
    looks: list[float] = []

    def look(patchbay, running):
        looks.append(time.monotonic())
        return DROPPED if len(looks) % 2 else FLAPPING

    world.world = dataclasses.replace(world.world, links_look=look, links_every=10.0, links_settle=0.05)
    lines: list[str] = []
    supervisor = Supervisor(world.world, say=lines.append)

    async def go():
        assert (await supervisor.up("t")).ok
        await asyncio.sleep(1.5)
        out = supervisor.describe()["links"]
        await supervisor.down()
        return out

    links = run(go())
    missing = [line for line in lines if line.startswith("not linked now in ")]
    assert len(missing) == 1 and "sushi:audio_output_0 -> iface:playback_FL. " in missing[0], lines
    assert "capture_1" not in missing[0], missing
    assert (links["linked"], links["missing"]) == (False, DROPPED["missing"]), links
    assert len(looks) <= 4, f"{len(looks)} looks in 1.5 s: still at the settle's pace"


def test_the_amps_start_warning_does_not_quiet_a_first_drop(world):
    """The start's warning of the amp's own links ("N of the amp's link(s)
    in … were not made", common and harmless) was read as one of the
    patchbay's: a first look's passing drop was kept unconfirmed and then
    said "made again" with nothing said before it."""
    world.world = dataclasses.replace(
        world.world, link_problems=lambda plan, root, running, rig_run: [
            "1 of the amp's link(s) in t.qpwgraph were not made: amp:out_1 -> iface:playback_FL. (test)"])
    looks = _links_world(world, [DROPPED, LINKED])
    states: list = []
    lines: list[str] = []
    supervisor = Supervisor(world.world, say=lines.append)
    supervisor.changed = lambda: states.append(supervisor.describe()["links"])

    async def go():
        assert (await supervisor.up("t")).ok
        await _until(lambda: len(looks) >= 4)
        await supervisor.down()

    run(go())
    assert not [line for line in lines if "linked now" in line or "made again" in line], lines
    assert not [s for s in states if s and s["linked"] is False], states


def test_links_the_start_warned_of_and_kept_quiet_are_not_said_made_again(world):
    """Links missing that the start warned of are kept without a word, so
    their being made later is not said either: "made again" of a drop the
    log never said."""
    world.world = dataclasses.replace(
        world.world, link_problems=lambda plan, root, running, rig_run: [
            "1 link(s) in t.qpwgraph were not made: sushi:audio_output_0 -> iface:playback_FL. (test)"])
    said = [DROPPED, DROPPED, DROPPED, LINKED]
    _links_world(world, said)
    seen: list = []
    lines: list[str] = []
    supervisor = Supervisor(world.world, say=lines.append)

    async def go():
        assert (await supervisor.up("t")).ok
        await _until(lambda: (supervisor.describe()["links"] or {}).get("linked") is False)
        seen.append(supervisor.describe()["links"]["linked"])
        await _until(lambda: len(said) == 1 and supervisor.describe()["links"]["linked"] is True)
        await supervisor.down()

    run(go())
    assert seen == [False]
    assert not [line for line in lines if "linked now" in line or "made again" in line], lines


def test_a_drop_found_first_after_the_amps_start_warning_is_said(world):
    """The amp's own links not made at the start are not the patchbay's
    links the start warned of: a drop of those found by the first looks is
    said, not kept quietly as one the start had said already."""
    world.world = dataclasses.replace(
        world.world, link_problems=lambda plan, root, running, rig_run: [
            "1 of the amp's link(s) in t.qpwgraph were not made: amp:out_1 -> iface:playback_FL. (test)"])
    _links_world(world, [DROPPED])
    lines: list[str] = []
    supervisor = Supervisor(world.world, say=lines.append)

    async def go():
        assert (await supervisor.up("t")).ok
        await _until(lambda: (supervisor.describe()["links"] or {}).get("linked") is False)
        await supervisor.down()

    run(go())
    assert len([line for line in lines if line.startswith("not linked now in ")]) == 1, lines


COULD_NOT_LOOK = {"linked": None, "missing": [], "problem": "could not look at t.qpwgraph's links (test)"}


def test_a_look_that_could_not_be_made_during_a_drop_does_not_turn_it_green(world):
    """A look that fails (a `pw-dump` timing out, PipeWire stalled) during a
    drop said already forgot it: the next look found the link missing as if
    for the first time, and /health was pushed every link made, then the drop
    was said again. A look that cannot be made is no finding either way."""
    said = [DROPPED, DROPPED, COULD_NOT_LOOK, DROPPED, DROPPED, DROPPED]
    looks = _links_world(world, said)
    world.world = dataclasses.replace(world.world, links_every=0.05, links_settle=0.05)
    lines: list[str] = []
    pushed: list = []
    supervisor = Supervisor(world.world, say=lines.append)
    supervisor.changed = lambda: pushed.append(dict(supervisor.describe()["links"] or {}))

    async def go():
        assert (await supervisor.up("t")).ok
        await _until(lambda: len(looks) >= 8)
        await supervisor.down()

    run(go())
    shown = [(p.get("linked"), p.get("missing")) for p in pushed]
    assert (True, []) not in shown, shown
    assert shown[-1] == (False, DROPPED["missing"]), shown
    assert len([line for line in lines if line.startswith("not linked now in ")]) == 1, lines


def test_links_missing_in_turn_go_back_to_their_own_pace(world):
    """Two links missing in turn, never both, are neither a drop nor a reason
    to look every settle for ever: a few looks at the settle's pace, then
    back to every look."""
    other = {"linked": False, "missing": [["iface:capture_1", "sushi:audio_input_1"]]}
    looks: list[int] = []

    def look(patchbay, running):
        looks.append(1)
        return DROPPED if len(looks) % 2 else other

    world.world = dataclasses.replace(world.world, links_look=look, links_every=10.0, links_settle=0.05)
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t")).ok
        await asyncio.sleep(1.0)
        await supervisor.down()

    run(go())
    assert len(looks) == 1 + supervisor_module.LINKS_SETTLES, len(looks)


def test_a_drop_made_again_just_after_a_look_that_failed_is_said(world):
    """A drop said, a look that could not be made, then every link made: it
    is made again, said once, the failed look between being no finding."""
    said = [LINKED, DROPPED, DROPPED, COULD_NOT_LOOK, LINKED]
    _links_world(world, said)
    lines: list[str] = []
    supervisor = Supervisor(world.world, say=lines.append)

    async def go():
        assert (await supervisor.up("t")).ok
        await _until(lambda: len(said) == 1 and supervisor.describe()["links"]["linked"] is True)
        await supervisor.down()

    run(go())
    assert len([line for line in lines if line.startswith("not linked now in ")]) == 1, lines
    assert len([line for line in lines if line.endswith("is made again")]) == 1, lines


def test_the_settle_looks_come_back_once_nothing_waits(world):
    """The looks a settle apart are capped while links go missing in turn,
    and the cap is lifted once nothing waits: a later drop is looked at again
    a settle after it is found, not a whole look after."""
    other = {"linked": False, "missing": [["iface:capture_1", "sushi:audio_input_1"]]}
    turns = [DROPPED, other] * supervisor_module.LINKS_SETTLES
    seq = turns + [LINKED, DROPPED]
    looks: list[float] = []

    def look(patchbay, running):
        looks.append(time.monotonic())
        return seq[min(len(looks), len(seq)) - 1]

    world.world = dataclasses.replace(world.world, links_look=look, links_every=0.4, links_settle=0.01)
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t")).ok
        await _until(lambda: len(looks) >= len(seq) + 1, timeout=10)
        await supervisor.down()

    run(go())
    found = len(turns) + 1  # the look that found the drop
    assert looks[found + 1] - looks[found] < 0.2, [round(b - a, 2) for a, b in zip(looks, looks[1:])]


# --------------------------------------------------------------------------- #
# When the sound stops (#230's review): past every refusal that leaves it playing
# --------------------------------------------------------------------------- #

def _hearing(supervisor, world=None):
    """The supervisor's `sound_stops` calls, each as what it was doing then
    (and how many of the world's events had happened, where it has them)."""
    heard = []
    supervisor.sound_stops = lambda: heard.append(
        (supervisor.doing, len(world.events) if world is not None else None))
    return heard


def test_the_sound_stops_as_a_down_begins_and_as_a_start_starts_the_children(world):
    supervisor = Supervisor(world.world, say=lambda m: None)
    heard = _hearing(supervisor)

    async def go():
        assert (await supervisor.up("t", amp=False)).ok
        started = list(heard)
        assert (await supervisor.restart()).ok
        restarted = heard[len(started):]
        await supervisor.down()
        return started, restarted, heard[len(started) + len(restarted):]

    started, restarted, stopped = run(go())
    # A start's: once prepared (its refusals past), before a child starts.
    assert len(started) == 1 and started[0][0].startswith("preparing the rig"), started
    assert [doing.split(" (")[0] for doing, _ in restarted] == ["stopping the rig", "preparing the rig"], restarted
    assert [doing.split(" (")[0] for doing, _ in stopped] == ["stopping the rig"], "a down's own"


def test_a_restart_refused_before_down_and_a_second_up_never_say_the_sound_stops(world, monkeypatch):
    def unwireable(name, root, machine_file=None, **kw):
        raise rig.RigError(f"{name}.yaml cannot be wired on this machine")

    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t", amp=False)).ok
        heard = _hearing(supervisor)
        monkeypatch.setattr(rig, "check_rig", unwireable)
        refused = await supervisor.restart()
        monkeypatch.undo()
        said = list(heard)
        await supervisor.down()
        return refused, said

    refused, said = run(go())
    assert not refused.ok and "plays on" in refused.reason
    assert said == [], "the rig played on"

    world.world = dataclasses.replace(world.world, prepare=rig.prepare_launch)
    monkeypatch.setattr(rig, "checkout_root", lambda: world.root)
    as_rig_of_channels(monkeypatch, world)
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def again():
        assert (await supervisor.up("t", amp=False)).ok
        heard = _hearing(supervisor)
        second = await supervisor.up("t", amp=False)
        said = list(heard)
        await supervisor.down()
        return second, said

    second, said = run(again())
    assert not second.ok and "a rig is already running" in second.reason
    assert said == []


def test_the_sound_stops_before_an_amp_restart_takes_the_dry_links_away(dry_world):
    world = dry_world
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t")).ok
        await crash_the_amp(supervisor)
        world.events.clear()
        heard = _hearing(supervisor, world)
        result = await supervisor.restart_amp("<old project/>", {"Output Lvl": 6.0}, model=None, override=None)
        said = list(heard)
        await supervisor.down()
        return result, said

    result, said = run(go())
    assert result.ok, result
    assert [events for _, events in said] == [0], "said once, before the dry links were unlinked"


def test_a_qpwgraph_started_again_while_kept_is_in_the_rigs_group(world):
    """`keep_qpwgraph` starts qpwgraph again when the first died: that one
    must be in the group the agent holds, as the first is, or `down` would
    leave it running."""
    asked: list = []

    def keep(proc, child, root, env, logs, *, since, process_group=None, retried=None):
        asked.append(process_group)
        return proc

    world.world = dataclasses.replace(world.world, keep_qpwgraph=keep)
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t")).ok
        pgid = supervisor.held.pgid
        await supervisor.down()
        return pgid

    pgid = run(go())
    assert asked == [pgid]


def test_a_qpwgraph_started_again_is_said_in_the_agents_log_counted_and_warned_of(world):
    """#349's run on the rig: a retry was said nowhere. Each is a line of the
    agent's log as it is made, the count is kept for the play log, and `up`
    warns that it took one; a start with none counts 1, and says nothing."""
    def keep(proc, child, root, env, logs, *, since, process_group=None, retried):
        retried(2, 2)
        return proc

    lines: list[str] = []
    supervisor = Supervisor(world.world, say=lines.append)

    async def go(supervisor):
        outcome = await supervisor.up("t")
        attempts = supervisor.qpwgraph_attempts
        await supervisor.down()
        return outcome, attempts

    first, attempts = run(go(supervisor))
    assert first.ok and attempts == 1 and "qpwgraph" not in first.stderr
    assert not any(line.startswith("qpwgraph exited") for line in lines)
    world.world = dataclasses.replace(world.world, keep_qpwgraph=keep)
    supervisor = Supervisor(world.world, say=lines.append)
    outcome, attempts = run(go(supervisor))
    assert outcome.ok and attempts == 2
    assert [line for line in lines if line.startswith("qpwgraph exited")] == [rig.qpwgraph_retry_line(2, 2)]
    assert f"warning: {rig.qpwgraph_kept_problem([2])}\n" in outcome.stderr

    # #349's review: a step refused before any start (an `up` while a rig
    # runs, which `rig.prepare_launch` refuses; stood in here) carries none
    # either, not the running start's.
    def second_rig(*args, **kwargs):
        raise rig.RigError("a rig is already running (t): take it down first")

    async def refused(supervisor):
        assert (await supervisor.up("t")).ok and supervisor.qpwgraph_attempts == 2
        prepare, supervisor.world = supervisor.world, dataclasses.replace(supervisor.world, prepare=second_rig)
        try:
            return await supervisor.run(["up", "t"]), supervisor.qpwgraph_attempts
        finally:
            supervisor.world = prepare
            await supervisor.down()

    again, attempts = run(refused(supervisor))
    assert not again.ok and attempts is None, again
    # A later start that fails before qpwgraph is kept counts nothing: not
    # the last start's attempts, which the play log would give it.
    supervisor.world = dataclasses.replace(supervisor.world, sushi_ready=lambda alive: False)
    failed, attempts = run(go(supervisor))
    assert not failed.ok and attempts is None


def test_the_agents_state_file_lists_the_children_in_the_plans_order(world):
    """#349's review: qpwgraph is handed on once kept, after the children
    started while it was watched, and the agent's state file listed it after
    them. The children are kept in the plan's order, as before."""
    supervisor = Supervisor(world.world, say=lambda m: None)

    async def go():
        assert (await supervisor.up("t")).ok
        recorded = list(state_file.read_state()["children"])
        described = list(supervisor.held.children)
        plan = [entry["name"] for entry in supervisor.held.launch.children]
        await supervisor.down()
        return recorded, described, plan

    recorded, described, plan = run(go())
    assert "qpwgraph" in recorded and recorded[0] == "qpwgraph", recorded
    assert recorded == [name for name in plan if name in recorded] == described, (recorded, plan)


# --- an amp per channel (#128): a Carla each, in the held group --------------

CHANNEL_AMPS = ("in1-amp", "in2-amp")


@pytest.fixture
def channel_amp_world(world, runtime):
    """`world`, with a rig whose two channels have amps of their own, each a
    stand-in Carla (`CARLA`, a process with a child, in the held group),
    planned as `plan_children` plans them. `channel_replays` records each
    knob replay by child, `identity` each post-start check, and `events`
    each dry link with the amp's client."""
    runtime.mkdir(parents=True, exist_ok=True)
    amps = []
    for index, channel in enumerate(CHANNEL_AMPS):
        project = runtime / f"amp-{channel}.carxp"
        project.write_text("<project/>")
        amps.append({"channel": channel, "child": f"amp-{channel}", "engine": f"Carla-{channel}",
                     "client": f"NAM-{channel}", "osc_port": 22760 + 10 * index, "model": "amp/models/M.nam",
                     "values": {"Input Lvl": float(index)}, "project": project})
    world.amps = amps
    world.channel_replays, world.identity, world.events = [], [], []
    world.spawner = Carlas([CARLA])

    def link_dry(patchbay, client=None):
        world.events.append(("link", patchbay, client))
        return {"links": [("guitar:out", f"sushi:audio_input_{CHANNEL_AMPS.index(client[4:]) * 2}")],
                "problems": []}

    def identity(running, procs):
        world.identity.append(([a["child"] for a in running], sorted(procs)))
        return []

    def launch(name="t", **over):
        plan = plan_children(world.root, world.root / "config" / "t.json", channel_amps=amps)
        fields = dict(
            root=world.root, config_name=name, config=world.root / "config" / "t.json", children=plan,
            amp_model=None, amp_values={}, amp_requested=True, amp_model_requested=None, rig_source=None,
            machine_file=None, channel_amps=tuple(rig._launch_amp(a) for a in amps))
        fields.update(over)
        return Launch(**fields)

    def launch_qpwgraph(child, root, env, logs, process_group=None):
        return world.spawner(child["command"], cwd=root, env=env, log=logs / "qpwgraph.log",
                             process_group=process_group)

    world.world = dataclasses.replace(
        world.world, spawn=world.spawner, launch_qpwgraph=launch_qpwgraph,
        replay_channel_amp=lambda amp: world.channel_replays.append(amp["child"]),
        channel_amp_problems=identity, link_dry=link_dry, dry_gone=lambda links: [], dry_recheck=0.0)
    world.state["launch"] = launch
    yield world
    for proc in world.spawner.started:
        try:
            os.killpg(proc.pid, signal.SIGKILL) if os.getpgid(proc.pid) == proc.pid else proc.kill()
        except (ProcessLookupError, PermissionError):
            pass
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            pass


def test_each_channel_amp_is_a_carla_of_its_own_in_the_group_with_its_knobs_and_its_check(channel_amp_world):
    world = channel_amp_world
    supervisor = Supervisor(world.world, say=lambda line: None)

    async def go():
        outcome = await supervisor.up("t")
        children = {name: child.proc for name, child in supervisor.held.children.items()}
        pgid = supervisor.held.pgid
        await supervisor.down()
        return outcome, children, pgid

    outcome, children, pgid = run(go())
    assert outcome.ok, outcome
    assert len(world.spawner.carla_starts()) == 2
    assert {"amp-in1-amp", "amp-in2-amp"} <= set(children) and "amp" not in children
    assert all(group == pgid for command, group in world.spawner.asked if command[:2] == ["pw-jack", "carla"])
    assert world.channel_replays == ["amp-in1-amp", "amp-in2-amp"]
    assert world.identity == [(["amp-in1-amp", "amp-in2-amp"], ["amp-in1-amp", "amp-in2-amp"])]


def test_a_channel_amp_that_exits_leaves_that_channel_dry_and_the_other_amp_playing(channel_amp_world):
    world = channel_amp_world
    lines: list[str] = []
    supervisor = Supervisor(world.world, say=lines.append)

    async def go():
        assert (await supervisor.up("t")).ok
        os.kill(supervisor.held.children["amp-in1-amp"].proc.pid, signal.SIGKILL)
        await settle_until(lambda: "in1-amp" in supervisor.dry_channels)
        other = supervisor.held.children["amp-in2-amp"].proc.poll()
        crashed = [dict(record) for record in supervisor.crashed]
        described, quiet = supervisor.describe(), supervisor._not_sounding()
        await supervisor.down()
        return other, crashed, described, quiet, supervisor.describe()

    other, crashed, described, quiet, after = run(go())
    assert other is None, "the other channel's Carla plays on"
    planned = rig._patchbay_in(world.state["launch"]().children, world.root)
    assert world.events == [("link", planned, "NAM-in1-amp")]
    [record] = crashed
    assert record["name"] == "amp-in1-amp" and record["dry"] is True
    assert record["means"].startswith("channel in1-amp is playing DRY")
    assert described["amp_dry"] is None
    assert described["amp_dry_channels"]["in1-amp"]["links"] == [["guitar:out", "sushi:audio_input_0"]]
    assert quiet == [], "a channel linked dry still sounds"
    assert any(line.startswith("CHANNEL in1-amp'S AMP IS GONE") for line in lines)
    assert after["amp_dry_channels"] == {}


def test_a_child_of_the_agents_own_in_the_group_that_it_does_not_know_does_not_keep_the_rig_up(channel_amp_world):
    """#439's CI: there pytest is pid 1, so a stand-in Carla's own child,
    orphaned when that Carla is killed, became the agent's child, which no
    one waited for; its zombie kept the group a group, `down` failed as
    "survived SIGKILL", and the rig and its channel's dry links stayed held.
    Forced here, whatever the machine: a child of this process, put in the
    held group, which the watch does not know."""
    world = channel_amp_world
    supervisor = Supervisor(world.world, say=lambda line: None)
    stray: list[subprocess.Popen] = []

    async def go():
        assert (await supervisor.up("t")).ok
        pgid = supervisor.held.pgid
        os.kill(supervisor.held.children["amp-in1-amp"].proc.pid, signal.SIGKILL)
        await settle_until(lambda: "in1-amp" in supervisor.dry_channels)
        stray.append(subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"],
                                      process_group=pgid))
        assert os.getpgid(stray[0].pid) == pgid
        stopped = await supervisor.down()
        return pgid, stopped, supervisor.describe()

    try:
        pgid, stopped, after = run(go())
    finally:
        for proc in stray:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=5)
    assert stopped.ok, stopped
    assert not pgid_alive(pgid)
    assert supervisor.held is None
    assert after["amp_dry_channels"] == {}


def test_a_channel_amp_gone_and_not_linked_dry_is_not_sounding(channel_amp_world):
    world = channel_amp_world
    world.world = dataclasses.replace(
        world.world, link_dry=lambda patchbay, client=None: {"links": [], "problems": ["no port"]})
    supervisor = Supervisor(world.world, say=lambda line: None)

    async def go():
        assert (await supervisor.up("t")).ok
        os.kill(supervisor.held.children["amp-in2-amp"].proc.pid, signal.SIGKILL)
        await settle_until(lambda: "in2-amp" in supervisor.dry_channels)
        said = supervisor._not_sounding(), [dict(r) for r in supervisor.crashed]
        await supervisor.down()
        return said

    quiet, crashed = run(go())
    assert len(quiet) == 1 and quiet[0].startswith("amp-in2-amp (pid ")
    assert crashed[0]["means"].startswith("channel in2-amp is SILENT: linking it dry failed (no port)")


# --- restarting one channel's amp alone (#128 part 4) ----------------------------

def _restartable(world, wired=True):
    """The channel world, with the dry links' removal and the new Carla's own
    links stood in for: `world.unlinked` records each removal, and each look
    at a client's links answers `wired`."""
    world.unlinked, world.looked = [], []

    def amp_wired(patchbay, client=None):
        world.looked.append(client)
        return {"wired": wired, "problems": [] if wired else [f"not linked: guitar:out -> {client}:Input"]}

    world.world = dataclasses.replace(
        world.world, unlink_dry=lambda links: world.unlinked.append([list(link) for link in links]) or [],
        amp_wired=amp_wired, amp_links_now=amp_wired,
        replay_channel_amp=lambda amp: world.channel_replays.append((amp["child"], dict(amp["values"]))))
    return world


def test_a_channel_amp_that_exited_is_restarted_alone_its_dry_links_gone_first(channel_amp_world):
    """POST /channels/<name>/amp/restart's work: the channel's dry links are
    removed before its Carla starts, the Carla is started again from its plan
    in the held group, sent the knobs given, its own links waited for, and
    the state file names its new pid. The other channel's Carla is the same
    process throughout."""
    world = _restartable(channel_amp_world)
    lines: list[str] = []
    supervisor = Supervisor(world.world, say=lines.append)

    async def go():
        assert (await supervisor.up("t")).ok
        other = supervisor.held.children["amp-in2-amp"].proc.pid
        os.kill(supervisor.held.children["amp-in1-amp"].proc.pid, signal.SIGKILL)
        await settle_until(lambda: "in1-amp" in supervisor.dry_channels)
        world.channel_replays.clear()
        result = await supervisor.restart_channel_amp("in1-amp", {"Output Lvl": 2.0})
        after = {name: child.proc.pid for name, child in supervisor.held.children.items()}
        alive = supervisor.held.children["amp-in1-amp"].proc.poll() is None
        recorded = state_file.read_state()["children"]
        crashed, dry, pgid = list(supervisor.crashed), dict(supervisor.dry_channels), supervisor.held.pgid
        await supervisor.down()
        return result, other, after, alive, recorded, crashed, dry, pgid

    result, other, after, alive, recorded, crashed, dry, pgid = run(go())
    assert result.ok and result.pid == after["amp-in1-amp"] and alive, result
    assert after["amp-in2-amp"] == other, "the other channel's Carla played on"
    assert recorded["amp-in1-amp"] == result.pid
    assert world.unlinked == [[["guitar:out", "sushi:audio_input_0"]]], "its dry links went first"
    assert world.channel_replays == [("amp-in1-amp", {"Output Lvl": 2.0})]
    assert world.looked == ["NAM-in1-amp"], "its own client's links were waited for"
    assert dry == {} and crashed == [], "healed: its exit is no longer what the rig is"
    assert any(line == "channel in1-amp's amp is back: it plays through it again" for line in lines)
    assert all(group == pgid for command, group in world.spawner.asked if command[:2] == ["pw-jack", "carla"])


def test_a_restarted_channel_carla_left_unlinked_is_stopped_and_the_channel_linked_dry(channel_amp_world):
    world = _restartable(channel_amp_world, wired=False)
    supervisor = Supervisor(world.world, say=lambda line: None)

    async def go():
        assert (await supervisor.up("t")).ok
        result = await supervisor.restart_channel_amp("in2-amp", {})
        gone = supervisor.held.children["amp-in2-amp"].proc.poll() is not None
        dry = dict(supervisor.dry_channels)
        await supervisor.down()
        return result, gone, dry

    result, gone, dry = run(go())
    assert (result.ok, result.code, result.refused) == (False, "not_linked", False)
    assert gone, "a Carla that plays unlinked is stopped again"
    assert "in2-amp" in dry and dry["in2-amp"]["links"], "the channel is linked dry again"
    assert "channel in2-amp's amp did not come back" in result.reason


def test_a_channel_with_no_amp_of_its_own_is_refused_before_anything_is_touched(channel_amp_world):
    world = _restartable(channel_amp_world)
    supervisor = Supervisor(world.world, say=lambda line: None)

    async def go():
        assert (await supervisor.up("t")).ok
        pids = {name: child.proc.pid for name, child in supervisor.held.children.items()}
        result = await supervisor.restart_channel_amp("nowhere", {})
        same = pids == {name: child.proc.pid for name, child in supervisor.held.children.items()}
        await supervisor.down()
        return result, same

    result, same = run(go())
    assert (result.ok, result.code, result.refused) == (False, "no_amp", True) and same
    assert run(Supervisor(world.world, say=lambda line: None).restart_channel_amp("in1-amp", {})).code == "not_held"


def test_a_channel_carla_still_playing_is_stopped_first_and_its_stop_is_no_crash(channel_amp_world):
    """#128 part 4's review, L1: a channel's Carla restarted while it plays
    is stopped before its new one starts, never left beside it, and that stop
    is the restart's (`held.restarting`): no exit said, nothing linked dry."""
    world = _restartable(channel_amp_world)
    lines: list[str] = []
    supervisor = Supervisor(world.world, say=lines.append)

    async def go():
        assert (await supervisor.up("t")).ok
        old = supervisor.held.children["amp-in2-amp"].proc
        lines.clear()
        result = await supervisor.restart_channel_amp("in2-amp", {"Output Lvl": 1.0})
        new = supervisor.held.children["amp-in2-amp"].proc
        out = (result, old.poll(), old.pid, new.pid, new.poll(), list(supervisor.crashed),
               dict(supervisor.dry_channels), [e for e in world.events if e[0] == "link"])
        await supervisor.down()
        return out

    result, old_code, old_pid, new_pid, new_code, crashed, dry, linked = run(go())
    assert result.ok and result.pid == new_pid != old_pid, result
    assert old_code is not None, "the Carla that played was stopped, not left beside the new one"
    assert new_code is None
    assert crashed == [] and dry == {} and linked == [], "its stop was the restart's, not a crash"
    assert not any("amp-in2-amp" in line and "exited" in line for line in lines), lines
    assert not any("AMP IS GONE" in line for line in lines), lines


def test_a_channel_amp_restart_leaves_that_carlas_own_links_to_its_wiring_look(channel_amp_world):
    """As `test_an_amp_restart_leaves_the_amps_own_links_to_its_wiring_look`:
    the patchbay check after the restart is asked with the restarted
    channel's Carla left out, and the other channel's Carla in."""
    world = _restartable(channel_amp_world)
    asked: list[set] = []

    def link_problems(plan, root, running, rig_run):
        asked.append(set(running))
        return []

    world.world = dataclasses.replace(world.world, link_problems=link_problems)
    supervisor = Supervisor(world.world, say=lambda line: None)

    async def go():
        assert (await supervisor.up("t")).ok
        asked.clear()
        result = await supervisor.restart_channel_amp("in1-amp", {})
        await supervisor.down()
        return result

    result = run(go())
    assert result.ok, result
    assert asked and all({"qpwgraph", "amp-in2-amp"} <= running and "amp-in1-amp" not in running
                         for running in asked), asked
    assert world.looked == ["NAM-in1-amp"]


@pytest.mark.parametrize("said, ok", [
    ({"wired": False, "problems": ["not linked: guitar:out -> NAM-in1-amp:Input"]}, False),
    ({"wired": True, "problems": []}, True),
    (OSError("pw-dump timed out"), False),
])
def test_with_qpwgraph_gone_a_restarted_channel_carla_is_looked_at_once(channel_amp_world, said, ok):
    """As the shared amp's B5 tests: with qpwgraph gone nothing links the new
    Carla, so one look (`World.amp_links_now`, for its client) and no wait.
    Linked (by hand, say) plays; unlinked, or a look that fails, is
    `not_linked`: the new Carla stopped and the channel linked dry."""
    world = _restartable(channel_amp_world)
    looked: list = []

    def links_now(patchbay, client=None):
        looked.append(client)
        if isinstance(said, Exception):
            raise said
        return said

    world.world = dataclasses.replace(world.world, amp_links_now=links_now)
    supervisor = Supervisor(world.world, say=lambda line: None)

    async def go():
        assert (await supervisor.up("t")).ok
        os.kill(supervisor.held.children["qpwgraph"].proc.pid, signal.SIGKILL)
        await settle_until(lambda: supervisor.held.children["qpwgraph"].exit is not None)
        result = await supervisor.restart_channel_amp("in1-amp", {})
        out = (result, supervisor.held.children["amp-in1-amp"].proc.poll(), dict(supervisor.dry_channels))
        await supervisor.down()
        return out

    result, returncode, dry = run(go())
    assert looked == ["NAM-in1-amp"], "one look, no waiting, at its own client"
    assert world.looked == [], "not the wait qpwgraph's settle would be"
    if ok:
        assert result.ok and returncode is None and dry == {}, result
    else:
        assert (result.ok, result.code) == (False, "not_linked"), result
        assert "qpwgraph is not running, so nothing links its Carla" in result.reason, result.reason
        assert ("pw-dump timed out" if isinstance(said, Exception) else "NAM-in1-amp:Input") in result.reason
        assert returncode is not None, "the unlinked Carla was stopped again"
        assert dry["in1-amp"]["links"], "the channel is linked dry"


def test_a_channel_carla_that_would_not_stop_leaves_the_channel_linked_dry_and_nothing_started(channel_amp_world):
    """As `test_a_carla_that_would_not_stop_leaves_the_guitar_linked_dry_as_it_was`:
    a channel dry beside a Carla still running, whose Carla will not stop,
    is `would_not_stop`, no new Carla started over it, and the channel
    linked dry again, not left silent."""
    world = _restartable(channel_amp_world)
    supervisor = Supervisor(world.world, say=lambda line: None)
    stopped: list[int] = []

    async def go():
        assert (await supervisor.up("t")).ok
        held = supervisor.held
        await supervisor._go_dry_channel(held, {"name": "amp-in1-amp"})
        starts = len(world.spawner.carla_starts())
        world.events.clear()
        stopping = supervisor_module.stop_child
        supervisor_module.stop_child = lambda proc, steps: stopped.append(proc.pid) or [proc.pid]
        try:
            result = await supervisor.restart_channel_amp("in1-amp", {})
        finally:
            supervisor_module.stop_child = stopping
        out = (result, len(world.spawner.carla_starts()) - starts, dict(supervisor.dry_channels),
               [e[0] for e in world.events], held.children["amp-in1-amp"].proc.pid)
        await supervisor.down()
        return out

    result, started, dry, events, pid = run(go())
    assert (result.ok, result.code, result.restored) == (False, "would_not_stop", False), result
    assert stopped == [pid] and str(pid) in result.reason
    assert started == 0, "no Carla started over one still running"
    assert world.unlinked == [[["guitar:out", "sushi:audio_input_0"]]]
    assert events == ["link"] and dry["in1-amp"]["links"], "linked dry again, not left silent"


@pytest.mark.parametrize("how", ["gone", "another"])
def test_a_channel_amp_restart_that_could_not_be_recorded_is_refused_with_its_carla_untouched(
        channel_amp_world, how):
    """As the shared amp's: the state file gone, or naming another group,
    refuses the restart (`no_state`) before its Carla is touched."""
    world = _restartable(channel_amp_world)
    supervisor = Supervisor(world.world, say=lambda line: None)

    async def go():
        assert (await supervisor.up("t")).ok
        proc = supervisor.held.children["amp-in1-amp"].proc
        starts = len(world.spawner.carla_starts())
        if how == "gone":
            state_file.clear_state()
        else:
            state_file.write_state({**state_file.read_state(), "pgid": 1234})
        result = await supervisor.restart_channel_amp("in1-amp", {})
        same = supervisor.held.children["amp-in1-amp"].proc is proc and proc.poll() is None
        out = (result, same, len(world.spawner.carla_starts()) - starts)
        await supervisor.down()
        return out

    result, same, started = run(go())
    assert (result.ok, result.code, result.refused, result.pid) == (False, "no_state", True, None), result
    assert same and started == 0, "its Carla was not touched"


@pytest.mark.parametrize("model, kills", [(False, 1), (True, 1), (True, 2)])
def test_a_channel_carla_that_exits_while_its_links_are_waited_for_is_a_start_that_failed(
        channel_amp_world, model, kills):
    """L1 of part 4's second review, for a channel's own amp: its Carla gone
    before the look at its links is `did_not_start`, not `not_linked`, and
    is not signalled again. On a model change, the previous model is put
    back and the state file never names the new one; both gone, the
    channel is linked dry."""
    world = _restartable(channel_amp_world)
    supervisor = Supervisor(world.world, say=lambda line: None)
    link_problems, arm, killed = _killing(supervisor, "amp-in1-amp", kills)
    world.world = dataclasses.replace(world.world, link_problems=link_problems)
    supervisor.world = world.world
    stopped: list[int] = []
    project = world.amps[0]["project"]

    async def go():
        assert (await supervisor.up("t")).ok
        real = supervisor_module.stop_child
        supervisor_module.stop_child = lambda proc, steps: stopped.append(proc.pid) or real(proc, steps)
        try:
            arm()
            result = await supervisor.restart_channel_amp(
                "in1-amp", {}, **({"project": "<new/>", "model": "amp/models/New.nam", "override": "New.nam"}
                                  if model else {}))
        finally:
            supervisor_module.stop_child = real
        new = supervisor.held.children["amp-in1-amp"].proc
        out = (result, dict(supervisor.dry_channels), state_file.read_state(), project.read_text(),
               new.pid, new.poll())
        await supervisor.down()
        return out

    result, dry, recorded, text, pid, code = run(go())
    assert (result.ok, result.code, result.refused) == (False, "did_not_start", False), result
    assert "exited (status -9) before its links could be looked at" in result.reason, result.reason
    assert len(killed) == kills and not set(killed) & set(stopped), "no Carla that had exited was signalled"
    assert world.looked == (["NAM-in1-amp"] if model and kills == 1 else []), \
        "no wait for a Carla that had exited; the put-back one's links waited for"
    assert recorded["channel_amp_models"]["in1-amp"] == "amp/models/M.nam", "the model that crashed is not recorded"
    assert "channel_amp_models_requested" not in recorded
    # Part 5's review, L2: the put-back, too, is looked at before it is
    # recorded, so no Carla that exited before its look is the state file's.
    assert recorded["children"].get("amp-in1-amp") not in killed, (recorded["children"], killed)
    if model and kills == 1:
        assert result.restored is True and result.pid == pid and code is None
        assert "previous model was brought back" in result.reason and text == "<project/>"
        assert "in1-amp" not in dry
        assert recorded["children"]["amp-in1-amp"] == pid, "the put-back Carla, recorded once it plays linked"
    else:
        assert result.restored is False and dry["in1-amp"]["links"], "the channel is linked dry"



def test_a_down_that_lands_while_a_channel_is_being_linked_dry_leaves_no_dry_record(channel_amp_world):
    """#128 part 3's review, L3 (mutant V2): a channel amp exits, and while
    its dry links are being made the rig is taken down. The linking that
    returns after is the gone rig's: nothing is recorded as dry and nothing
    said, as `_go_dry` does for the shared amp."""
    import threading

    world = channel_amp_world
    entered, go = threading.Event(), threading.Event()

    def link_dry(patchbay, client=None):
        entered.set()
        go.wait(10)
        return {"links": [("guitar:out", "sushi:audio_input_0")], "problems": []}

    world.world = dataclasses.replace(world.world, link_dry=link_dry)
    lines: list[str] = []
    supervisor = Supervisor(world.world, say=lines.append)

    async def go_down():
        assert (await supervisor.up("t")).ok
        held = supervisor.held
        os.kill(held.children["amp-in1-amp"].proc.pid, signal.SIGKILL)
        await settle_until(entered.is_set)
        down = asyncio.ensure_future(supervisor.down())
        await settle_until(lambda: held.stopping)
        go.set()
        await down
        tasks = [t for t in held.channel_dry_tasks.values() if t is not None]
        await asyncio.gather(*tasks, return_exceptions=True)
        return dict(supervisor.dry_channels), [dict(r) for r in supervisor.crashed]

    try:
        dry, crashed = run(go_down())
    finally:
        go.set()
    assert dry == {}, "the gone rig's channel is not recorded as dry"
    assert not any("AMP IS GONE" in line for line in lines), lines
    assert crashed and all("dry" not in record for record in crashed), crashed


# --- one channel amp's model changed alone (#128 part 5) -------------------------

def test_a_channel_amps_model_change_starts_it_on_the_new_project_and_records_it_for_restart(channel_amp_world):
    """POST /channels/<name>/amp/model's work: the channel's project file is
    the new one when its Carla starts again, the other channel's Carla plays
    on, and the state file and the held launch record the new model and the
    override, so `restart` brings it back (`restart_arguments`)."""
    world = _restartable(channel_amp_world)
    supervisor = Supervisor(world.world, say=lambda line: None)
    project = world.amps[0]["project"]

    async def go():
        assert (await supervisor.up("t")).ok
        other = supervisor.held.children["amp-in2-amp"].proc.pid
        result = await supervisor.restart_channel_amp("in1-amp", {"Output Lvl": 2.0}, project="<new/>",
                                                      model="amp/models/New.nam", override="New.nam")
        state = state_file.read_state()
        same = supervisor.held.children["amp-in2-amp"].proc.pid == other
        launch = supervisor.held.launch
        await supervisor.down()
        return result, state, same, launch

    result, state, same, launch = run(go())
    assert result.ok, result
    assert project.read_text() == "<new/>"
    assert same, "the other channel's Carla played on"
    assert state["children"]["amp-in1-amp"] == result.pid
    assert state["channel_amp_models"] == {"in1-amp": "amp/models/New.nam", "in2-amp": "amp/models/M.nam"}
    assert state["channel_amp_models_requested"] == {"in1-amp": "New.nam"}
    assert rig.restart_arguments(state)[1]["channel_amp_models"] == {"in1-amp": "New.nam"}
    assert launch.channel_amp_models_requested == {"in1-amp": "New.nam"}
    assert [a["model"] for a in launch.channel_amps] == ["amp/models/New.nam", "amp/models/M.nam"]


def test_a_channel_carla_that_exits_on_its_new_model_gets_the_previous_project_back(channel_amp_world):
    world = _restartable(channel_amp_world)
    world.spawner.carlas = [CARLA, CARLA, crasher(1, after=0.0), CARLA]
    project = world.amps[0]["project"]

    def slow_replay(amp):
        world.channel_replays.append(amp["child"])
        time.sleep(0.3)  # long enough for the stand-in to have exited

    world.world = dataclasses.replace(world.world, replay_channel_amp=slow_replay)
    supervisor = Supervisor(world.world, say=lambda line: None)

    async def go():
        assert (await supervisor.up("t")).ok
        result = await supervisor.restart_channel_amp("in1-amp", {}, project="<new/>",
                                                      model="amp/models/New.nam", override="New.nam")
        state = state_file.read_state()
        running = supervisor.held.children["amp-in1-amp"].proc.poll() is None
        await supervisor.down()
        return result, state, running

    result, state, running = run(go())
    assert not result.ok and result.restored is True and result.code == "did_not_start", result
    assert "previous model was brought back" in result.reason and running
    assert project.read_text() == "<project/>", "the previous model's project, back"
    assert state["children"]["amp-in1-amp"] == result.pid
    assert state["channel_amp_models"]["in1-amp"] == "amp/models/M.nam"
    assert "channel_amp_models_requested" not in state


def test_a_put_back_channel_carla_that_exits_before_its_links_are_looked_at_is_not_said_brought_back(
        channel_amp_world):
    """L3 of part 4's review, for a model change's put-back: the previous
    model's Carla started again, and exited before the look at its links. It
    is not healed or said brought back: the channel is linked dry, and its
    dead pid is not signalled."""
    world = _restartable(channel_amp_world)
    world.spawner.carlas = [CARLA, CARLA, crasher(1, after=0.0), CARLA]

    def slow_replay(amp):
        world.channel_replays.append(amp["child"])
        time.sleep(0.3)  # long enough for the stand-in to have exited

    armed: list[bool] = []
    supervisor = None

    def link_problems(plan, root, running, rig_run):
        if armed:  # the put-back's check, not up's
            proc = supervisor.held.children["amp-in1-amp"].proc
            os.kill(proc.pid, signal.SIGKILL)
            proc.wait(timeout=5)
        return []

    world.world = dataclasses.replace(world.world, replay_channel_amp=slow_replay, link_problems=link_problems)
    supervisor = Supervisor(world.world, say=lambda line: None)
    stopped: list[int] = []

    async def go():
        assert (await supervisor.up("t")).ok
        real = supervisor_module.stop_child
        supervisor_module.stop_child = lambda proc, steps: stopped.append(proc.pid) or real(proc, steps)
        try:
            armed.append(True)
            result = await supervisor.restart_channel_amp("in1-amp", {}, project="<new/>",
                                                          model="amp/models/New.nam", override="New.nam")
        finally:
            supervisor_module.stop_child = real
        out = (result, supervisor.held.children["amp-in1-amp"].proc.pid, dict(supervisor.dry_channels))
        await supervisor.down()
        return out

    result, last, dry = run(go())
    assert not result.ok and result.restored is not True, result
    assert "brought back" not in result.reason, result.reason
    assert last not in stopped, "the dead Carla's pid was not signalled"
    assert dry["in1-amp"]["links"], "the channel is linked dry"


def test_a_channel_amps_model_change_is_refused_when_its_project_cannot_be_read(channel_amp_world):
    world = _restartable(channel_amp_world)
    supervisor = Supervisor(world.world, say=lambda line: None)

    async def go():
        assert (await supervisor.up("t")).ok
        world.amps[0]["project"].unlink()
        pid = supervisor.held.children["amp-in1-amp"].proc.pid
        result = await supervisor.restart_channel_amp("in1-amp", {}, project="<new/>",
                                                      model="amp/models/New.nam", override="New.nam")
        same = supervisor.held.children["amp-in1-amp"].proc.pid == pid
        await supervisor.down()
        return result, same

    result, same = run(go())
    assert (result.ok, result.code, result.refused) == (False, "project_unreadable", True) and same


def test_a_restart_asks_up_for_the_models_chosen_for_channel_amps(world):
    """#128 part 5: a model changed on one channel's amp alone is kept in
    the state file as chosen (`channel_amp_models_requested`), and a restart
    asks `up` for it, so the rig file's own does not silently come back."""
    asked = []
    base = world.world.prepare

    def prepare(config_name, *, channel_amp_models=None, **kwargs):
        asked.append(channel_amp_models)
        return dataclasses.replace(base(config_name, **kwargs),
                                   channel_amp_models_requested=dict(channel_amp_models or {}))

    supervisor = Supervisor(dataclasses.replace(world.world, prepare=prepare), say=lambda m: None)

    async def go():
        assert (await supervisor.up("t", amp=False)).ok
        state_file.write_state({**state_file.read_state(), "channel_amp_models_requested": {"in1-amp": "New.nam"}})
        assert (await supervisor.restart()).ok
        after = state_file.read_state()
        await supervisor.down()
        return after

    after = run(go())
    assert asked == [None, {"in1-amp": "New.nam"}]
    assert after["channel_amp_models_requested"] == {"in1-amp": "New.nam"}


# --- #439's review of the down fix: its two Lows ----------------------------------

def test_the_agents_reap_keeps_a_killed_known_childs_status_through_the_group_wait():
    """L1: a child the watch knows that is killed between its own poll and
    the look at the rest of the held group: its Popen waits for it, so its
    exit record says killed, not "exited with status 0" (the group wait had
    reaped it from under its Popen)."""
    from types import SimpleNamespace

    from test_reap_group import ExitsAfterItsPoll

    holder = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], process_group=0)
    carla = ExitsAfterItsPoll([sys.executable, "-c", "import time; time.sleep(60)"], process_group=holder.pid)
    held = SimpleNamespace(pgid=holder.pid, holder=holder, children={"carla": SimpleNamespace(proc=carla)})
    try:
        Supervisor._reap(held)
        assert carla.returncode == -signal.SIGKILL, carla.returncode
        record = supervisor_module.exit_record("carla", carla.pid, carla.returncode, at="now",
                                               phase="running", config_name="t", log=None)
        assert supervisor_module.how_it_ended(record) == "was killed by SIGKILL"
        assert holder.poll() is None
    finally:
        for proc in (carla, holder):
            if proc.poll() is None:
                proc.kill()
            proc.wait(timeout=5)


def test_down_of_a_rig_the_agent_does_not_hold_reaps_its_orphan_under_a_subreaper(world, runtime):
    """L2: a rig started --direct, or by an agent before this one, is stopped
    through its state file with no `poll`. Where the agent is a reaper (pid 1
    in CI's container, or a subreaper) a crashed member's orphan in that
    group is the agent's child, and its zombie made `down` fail as "survived
    SIGKILL"; now `stop_group` reaps the group itself there."""
    from test_reap_group import Orphaning, _set_subreaper

    from sushi_rig.procs import is_reaper

    was = is_reaper()
    _set_subreaper(True)
    group = Orphaning()
    try:
        group.orphan()
        state_file.write_state({"supervisor_pid": group.pgid, "pgid": group.pgid, "config_name": "t",
                                "started_at": "2026-12-25T00:00:00+00:00"})
        supervisor = Supervisor(world.world, say=lambda m: None)
        assert supervisor.held is None
        stopped = run(supervisor.down(force=True))
        assert stopped.ok, stopped
        assert not pgid_alive(group.pgid)
    finally:
        group.clean()
        _set_subreaper(was and os.getpid() != 1)
