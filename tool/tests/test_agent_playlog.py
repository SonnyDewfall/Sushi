"""The play log in the agent: a rig up for a few samples writes well-formed
lines, a start through the agent is an event with the rig, and a log that
cannot write leaves every route and the rig as they were.

The agent is test_agent.py's: its rig is a `describe` stand-in, pw-top is the
fixture a real rig printed, the runner is a stand-in. /proc is the real one
(the "rig's" children are this process), /sys a fake tree. The latency facts
are a stand-in built from the real pw-dump fixture test_playlog.py reads.
"""

from __future__ import annotations

import asyncio
import inspect
import json
import os
import time
from pathlib import Path

import pytest

aiohttp = pytest.importorskip("aiohttp")
from aiohttp.test_utils import TestClient, TestServer  # noqa: E402

from sushi_rig import playlog as playlog_module  # noqa: E402
from sushi_rig.agent import Agent, Outcome  # noqa: E402
from sushi_rig.playlog import PlayLog, SysReader  # noqa: E402

FIXTURES = Path(__file__).parent / "fixtures"
PW_TOP = (FIXTURES / "pw-top-b-n2.txt").read_text(encoding="utf-8")
PW_DUMP = json.loads((FIXTURES / "pw-dump-latency.json").read_text(encoding="utf-8"))
DAY = "2026-12-05"
UP = {"verdict": "running", "running": True, "config_name": "electric_board", "message": "electric_board, up 2m",
      "started_at": "2026-12-05T20:00:00", "pgid": 4040,
      "children": {"sushi": {"pid": os.getpid()}, "amp": {"pid": os.getpid()}}}
DOWN = {"verdict": "absent", "running": False, "message": "No rig is running."}


def latency_facts():
    return {"rig": "electric_board", "pw_dump": PW_DUMP,
            "roles": {"guitar-in": ["Fake Capture:capture_FL"], "monitor-out": ["Fake Playback:playback_FL"]},
            "machine_name": "laptop.yaml", "machine_sha256": "ab" * 32,
            "sushi": {"version": "1.3.0", "api": "1.2.0", "plugins": []}}


def make(tmp_path, directory, state, said, run=None):
    log = PlayLog(directory, interval=0.05, latency_facts=latency_facts, say=said.append,
                  sys_reader=SysReader(tmp_path / "no-sys"), today=lambda: DAY)
    agent = Agent(describe=lambda: dict(state[0]), pw_top=lambda timeout: PW_TOP, playlog=log,
                  **({"run": run} if run is not None else {}))
    return agent, log


def serve(agent, steps):
    async def go():
        try:
            async with TestClient(TestServer(agent.app())) as client:
                return await steps(client)
        finally:
            agent._executor.shutdown(wait=True, cancel_futures=True)
    return asyncio.run(go())


def read(directory: Path) -> list[dict]:
    return [json.loads(line) for line in (directory / f"{DAY}.jsonl").read_text().splitlines()]


def test_a_rig_up_for_a_few_samples_writes_well_formed_lines(tmp_path):
    directory, said = tmp_path / "playlogs", []
    agent, log = make(tmp_path, directory, [UP], said)

    async def steps(client):
        for _ in range(3):
            assert (await client.get("/health")).status == 200
        # A request is counted into the next sample to take the counts. The
        # one under way now may have taken them before these three ended, so
        # wait for the one after it, not for any four: under load the three
        # could end after the fourth, and no sample said them.
        counted, deadline = log.samples + 2, time.monotonic() + 30.0
        while log.samples < max(4, counted):
            assert time.monotonic() < deadline, f"{log.samples} samples in 30 s: the play log stalled"
            await asyncio.sleep(0.02)
            assert (await client.get("/health")).status == 200

    serve(agent, steps)
    lines = read(directory)
    assert lines[0]["type"] == "meta" and lines[0]["why"] == "file"
    assert {line["type"] for line in lines} == {"meta", "event", "sample", "sys", "latency"}
    events = [line["event"] for line in lines if line["type"] == "event"]
    assert events[0] == "agent_start" and events[-1] == "agent_stop"
    latency = next(line for line in lines if line["type"] == "latency")
    assert latency["why"] == "rig_seen" and latency["label"] == "reported, not measured"
    assert latency["quantum_from"].startswith("pw-top") and "sushi_timings" not in latency
    assert latency["predicted"]["frames"] == 2080.0, \
        "2 x 1024 + 32: the quantum this pw-top shows granted, not the 256 the pw-dump settings request"
    rig_meta = [line for line in lines if line["type"] == "meta" and line["why"] == "rig_seen"]
    assert rig_meta and rig_meta[0]["sushi"] == "1.3.0" and rig_meta[0]["machine_file_sha256"] == "ab" * 32
    assert "machine_file" not in rig_meta[0] and "laptop" not in json.dumps(lines)
    (start,) = [line for line in lines if line["type"] == "sys" and line["why"] == "rig_start"]
    assert set(start["scheduling"]) >= {"sushi", "carla"}
    samples = [line for line in lines if line["type"] == "sample"]
    assert len(samples) >= 4
    first, later = samples[0], samples[1:]
    assert first["cost"]["pw_top"] == "own" and first["xruns"]["total"] is None, \
        "an agent that finds a rig up has nothing to count from"
    assert (first["rig"], first["quantum"], first["rate"], first["driver"]) == (
        "electric_board", 1024, 48000, "alsa_input.usb-Audient")
    assert first["load"]["total"] == pytest.approx(0.26)
    assert all(s["cost"]["pw_top"] == "none" and "load" not in s and "load_error" not in s for s in later), \
        "no page polled: pw-top is not run again within a minute"
    for s in samples:
        assert set(s["procs"]) >= {"sushi", "carla", "agent"}
        assert s["recording"] is False and s["pages"] == 0 and s["midi"] == 0
        assert s["cost"]["cpu_ms"] >= 0
        assert "sys" not in s, "nothing could be read from this /sys: left out, not an error"
    assert sum((s["http"].get("/health") or {}).get("n", 0) for s in samples) >= 3
    assert said == []


def test_no_sample_is_written_while_no_rig_is_up(tmp_path):
    directory, said = tmp_path / "playlogs", []
    agent, log = make(tmp_path, directory, [DOWN], said)

    async def steps(client):
        await asyncio.sleep(0.3)

    serve(agent, steps)
    assert [line.get("event", line["type"]) for line in read(directory)] == ["meta", "agent_start", "agent_stop"]


def test_a_start_through_the_agent_is_an_event_with_its_rig_and_a_latency_line_follows(tmp_path):
    directory, said = tmp_path / "playlogs", []
    state = [DOWN]

    async def runner(args):
        state[0] = UP
        return Outcome(True, 0, "Rig up: electric_board\n", "")

    agent, log = make(tmp_path, directory, state, said, run=runner)

    async def steps(client):
        response = await client.post("/rig/up", json={"config_name": "electric_board"})
        assert response.status == 200
        while log.samples < 2:
            await asyncio.sleep(0.02)

    serve(agent, steps)
    lines = read(directory)
    start = next(line for line in lines if line.get("event") == "start")
    assert start["ok"] is True and start["rig"] == "electric_board" and start["phases"] == []
    whys = [line["why"] for line in lines if line["type"] == "latency"]
    assert whys == ["rig_start"], "one latency line for the start, not one more when its run is first seen"
    samples = [line for line in lines if line["type"] == "sample"]
    assert samples[0]["xruns"]["total"] == 2, \
        "a run started while the agent watched counts its own nodes' xruns from 0, the device's from now"
    assert samples[0]["xruns"]["nodes"] == {"NAM": 2}
    assert any(line.get("event") == "xrun_burst" for line in lines) is False


def test_a_start_by_the_agents_own_supervisor_carries_its_qpwgraph_attempts(tmp_path):
    """#349: the count the supervisor kept (`qpwgraph_attempts`) goes in the
    start event; a stop has none."""
    directory, said = tmp_path / "playlogs", []
    state = [DOWN]
    agent, log = make(tmp_path, directory, state, said)

    async def runner(args):
        state[0] = UP if args[0] == "up" else DOWN
        if args[0] == "up":  # a stop leaves it, as the supervisor's does
            agent.supervisor.qpwgraph_attempts = 3
        return Outcome(True, 0, "ok\n", "")

    agent.supervisor.run = agent.run = runner  # the agent's own supervisor, as `serve` runs it

    async def steps(client):
        assert (await client.post("/rig/up", json={"config_name": "electric_board"})).status == 200
        assert (await client.post("/rig/down")).status == 200

    serve(agent, steps)
    lines = read(directory)
    start = next(line for line in lines if line.get("event") == "start")
    stop = next(line for line in lines if line.get("event") == "stop")
    assert start["qpwgraph_attempts"] == 3 and "qpwgraph_attempts" not in stop


@pytest.mark.parametrize("how", ["a folder that cannot be made", "a full disk"])
def test_a_log_that_cannot_write_leaves_the_routes_and_the_rig_as_they_were(tmp_path, how):
    said = []
    if how == "a full disk":
        directory = tmp_path / "playlogs"
        directory.mkdir()
        (directory / f"{DAY}.jsonl").symlink_to("/dev/full")
    else:
        (tmp_path / "a-file").write_text("")
        directory = tmp_path / "a-file" / "playlogs"
    state = [DOWN]
    ran = []

    async def runner(args):
        ran.append(list(args))
        state[0] = UP if args[0] == "up" else DOWN
        return Outcome(True, 0, "ok\n", "")

    agent, log = make(tmp_path, directory, state, said, run=runner)

    async def steps(client):
        answers = [(await client.post("/rig/up", json={"config_name": "electric_board"})).status]
        while log.samples < 3:
            await asyncio.sleep(0.02)
            answers.append((await client.get("/health")).status)
        answers.append((await client.get("/rig/load")).status)
        answers.append((await client.post("/rig/down")).status)
        health = await (await client.get("/health")).json()
        return answers, health

    answers, health = serve(agent, steps)
    assert set(answers) == {200}
    assert ran == [["up", "electric_board"], ["down"]]
    assert health["agent"]["last_error"] is None
    assert len(said) == 1 and "cannot write" in said[0] and "not affected" in said[0]
    assert log.writer.dropped > 0


def test_the_agent_with_no_play_log_has_no_timing_middleware_and_no_hooks(tmp_path):
    agent = Agent(describe=lambda: dict(DOWN), pw_top=lambda timeout: PW_TOP)
    try:
        app = agent.app()
        assert agent._timed_for_playlog not in app.middlewares
        assert agent.playlog is None
    finally:
        agent._executor.shutdown(wait=True, cancel_futures=True)



def test_with_no_page_polling_pw_top_runs_at_most_once_a_minute_and_a_pages_run_is_reused(tmp_path):
    """Before, a sample ran pw-top (and so PipeWire's profiler) every 10 s
    with no page open. Now: its own run at most every PW_TOP_OWN_EVERY s, a
    page's run whenever there is a fresh one, and nothing in between."""
    now, runs = [0.0], []

    def pw_top(timeout):
        runs.append(now[0])
        return PW_TOP

    log = PlayLog(tmp_path / "playlogs", interval=10.0, latency_facts=latency_facts, say=lambda text: None,
                  sys_reader=SysReader(tmp_path / "no-sys"), today=lambda: DAY)
    agent = Agent(describe=lambda: dict(UP), pw_top=pw_top, playlog=log, clock=lambda: now[0])

    async def go():
        hows = {}
        for t in range(0, 360, 10):  # six minutes of samples, no page
            now[0] = float(t)
            hows[t] = (await agent._playlog_snapshot())["pw_top_run"]
        own = [t for t, how in hows.items() if how == "own"]
        assert own == [0, 60, 120, 180, 240, 300] and runs == own, hows
        assert {how for t, how in hows.items() if t not in own} == {"none"}

        now[0] = 365.0  # a page polls LOAD: the sample after uses its run, once
        page = await agent._pw_top_sample()
        assert page == PW_TOP and len(runs) == 7
        now[0] = 370.0
        assert (await agent._playlog_snapshot())["pw_top_run"] == "shared"
        now[0] = 380.0
        assert (await agent._playlog_snapshot())["pw_top_run"] == "none", "the page's run is not used twice"
        assert len(runs) == 7

        now[0] = 390.0  # a page's run under way: the sample waits for it and starts none
        gate = asyncio.get_running_loop().create_future()
        agent._load_run = gate
        sample = asyncio.ensure_future(agent._playlog_snapshot())
        await asyncio.sleep(0)
        gate.set_result(PW_TOP)
        agent._load_run = None
        snap = await sample
        assert snap["pw_top_run"] == "shared" and snap["pw_top"] == PW_TOP and len(runs) == 7

        for t in (420.0, 440.0):  # the page has gone: a minute from the last load the log had
            now[0] = t
            assert (await agent._playlog_snapshot())["pw_top_run"] == "none"
        now[0] = 450.0
        assert (await agent._playlog_snapshot())["pw_top_run"] == "own" and len(runs) == 8

    try:
        asyncio.run(go())
    finally:
        agent._executor.shutdown(wait=True, cancel_futures=True)


class RaisingPlayLog:
    """Every PlayLog method and attribute raises: a hook, `start`, `stop`
    and what the agent's constructor reads and sets."""

    def __init__(self):
        object.__setattr__(self, "asked", [])

    def __getattr__(self, name):
        self.asked.append(name)
        member = getattr(PlayLog, name, None)
        # inspect's, not asyncio's: asyncio.iscoroutinefunction is deprecated
        # (removed in Python 3.16), and the two agree on every PlayLog member.
        if inspect.iscoroutinefunction(member):
            async def raising(*args, **kwargs):
                raise RuntimeError(f"play log {name} broke")
            return raising
        if callable(member):
            def raising(*args, **kwargs):
                raise RuntimeError(f"play log {name} broke")
            return raising
        raise RuntimeError(f"play log {name} broke")

    def __setattr__(self, name, value):
        raise RuntimeError(f"play log {name} broke")


def test_a_play_log_whose_every_method_raises_changes_no_outcome_of_up_switch_fallback_or_down():
    import test_agent as ta

    class UpOfNextFails(ta.FakeRunner):
        async def __call__(self, args):
            self.calls.append(list(args))
            if args[:2] == ["up", "electric-chorus-2"]:
                return Outcome(False, 1, "", "Sushi never came up")
            return Outcome(True, 0, "", "")

    def quiet(value):  # what differs between any two runs: how long things took
        if isinstance(value, dict):
            return {k: quiet(v) for k, v in value.items() if k not in ("ms", "seconds", "at", "switched_at")}
        if isinstance(value, (list, tuple)):
            return [quiet(v) for v in value]
        return value

    def scenario(broken):
        outcomes, agents, logs = [], [], []
        # Up, a live switch and down on one rig; a switch whose restart fails
        # and falls back to the previous rig on another.
        for running, state, steps in [
                ("electric-delay", None, [("POST", "/rig/up", {"config_name": "electric-delay"}),
                                          ("POST", "/rig/switch", {"config_name": "electric-octave-up"}),
                                          ("POST", "/rig/down", None)]),
                ("electric_board", ta.NO_AMP, [("POST", "/rig/switch", {"config_name": "electric-chorus-2"})])]:
            runner = UpOfNextFails()
            agent, fake, world, _ = ta.switch_agent(running, state=state, runner=runner)
            agents.append(agent)
            if broken:
                agent.playlog = logs_made = RaisingPlayLog()
                logs.append(logs_made)
            for method, path, body in steps:
                outcomes.append((path, *ta.call(agent, method, path, **({"json": body} if body else {}))))
            outcomes.append(("runner", runner.calls))
            outcomes.append(("states", world.written_states, world.written_configs))
            outcomes.append(("sushi", fake.reading(), [c[0] for c in fake.writes()]))
            outcomes.append(("log", ta.call(agent, "GET", "/live/log")))
            health = ta.call(agent, "GET", "/health")[1]
            outcomes.append(("last_error", health["agent"]["last_error"]))
        return quiet(outcomes), agents, logs

    try:
        plain, plain_agents, _ = scenario(broken=False)
        broken, broken_agents, logs = scenario(broken=True)
        made = Agent(describe=lambda: dict(DOWN), pw_top=lambda timeout: PW_TOP, playlog=RaisingPlayLog())
        broken_agents.append(made)
    finally:
        for agent in [*plain_agents, *broken_agents]:
            agent._executor.shutdown(wait=True, cancel_futures=True)

    assert broken == plain
    fell_back = next(o for o in plain if o[0] == "/rig/switch" and o[1] == 409)
    assert "electric_board was brought back" in fell_back[2]["reason"]
    assert ["up", "electric_board", "--machine", "/m/box.yaml"] in next(
        o for o in reversed(plain) if o[0] == "runner")[1], "the fallback ran in both"
    asked = {name for log in logs for name in log.asked}
    assert {"start", "stop", "request", "lifecycle", "event"} <= asked, asked


def test_a_restart_with_a_page_open_counts_no_xruns_from_the_old_runs_pw_top(tmp_path):
    """The re-review: a page's pw-top output from just before a restart was
    taken for the new run's first sample, and the old Sushi's cumulative ERR
    counts read as the new run's xruns (and a burst)."""
    def top_text(nam):
        return PW_TOP.replace("0.23    2                   + NAM", f"0.23 {nam:4d}                   + NAM")

    now, state, shown = [0.0], [dict(UP)], [top_text(40)]
    restarted = {**UP, "started_at": "2026-12-05T20:05:00", "pgid": 5050}
    log = PlayLog(tmp_path / "playlogs", interval=10.0, latency_facts=latency_facts, say=lambda text: None,
                  sys_reader=SysReader(tmp_path / "no-sys"), today=lambda: DAY, clock=lambda: now[0])
    agent = Agent(describe=lambda: dict(state[0]), pw_top=lambda timeout: shown[0], playlog=log,
                  clock=lambda: now[0])

    async def sample(at):
        now[0] = at
        await log._tick()
        if log._latency_task is not None:
            await log._latency_task
        await log._flush()

    async def go():
        log._loop = asyncio.get_running_loop()
        await sample(0.0)  # the old run, its own run: 40 of NAM's, nothing to count from
        now[0] = 8.0
        await agent._pw_top_sample()  # a page polls
        await sample(10.0)
        now[0] = 15.0
        await agent._pw_top_sample()  # the page's last poll of the old Sushi
        state[0], shown[0] = restarted, top_text(0)  # restarted: a new Sushi, its ERR from 0
        await sample(20.0)
        now[0] = 22.0
        await agent._pw_top_sample()  # the page polls the new one
        await sample(30.0)

    try:
        asyncio.run(go())
    finally:
        agent._executor.shutdown(wait=True, cancel_futures=True)
    lines = read(tmp_path / "playlogs")
    new = [line for line in lines if line["type"] == "sample" and line["run"] == restarted["started_at"]]
    assert [s["cost"]["pw_top"] for s in new] == ["none", "shared"], "the old run's output is not the new run's"
    assert all((s.get("xruns") or {}).get("total") in (None, 0) for s in new), new
    assert not any(line.get("event") == "xrun_burst" for line in lines)
