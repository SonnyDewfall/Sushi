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
import json
import os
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
            "machine": {"name": "laptop.yaml", "sha256": "ab" * 32},
            "sushi": {"version": "1.3.0", "api": "1.2.0", "timings_enabled": False, "plugins": []}}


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
        while log.samples < 4:
            await asyncio.sleep(0.02)
            assert (await client.get("/health")).status == 200

    serve(agent, steps)
    lines = read(directory)
    assert lines[0]["type"] == "meta" and lines[0]["why"] == "file"
    assert {line["type"] for line in lines} == {"meta", "event", "sample", "latency"}
    events = [line["event"] for line in lines if line["type"] == "event"]
    assert events[0] == "agent_start" and events[-1] == "agent_stop"
    latency = next(line for line in lines if line["type"] == "latency")
    assert latency["why"] == "rig_seen" and latency["label"] == "reported, not measured"
    assert latency["predicted"]["frames"] == 544.0 and latency["sushi_timings"]["enabled"] is False
    rig_meta = [line for line in lines if line["type"] == "meta" and line["why"] == "rig_seen"]
    assert rig_meta and rig_meta[0]["sushi"] == "1.3.0" and rig_meta[0]["machine_file"]["name"] == "laptop.yaml"
    samples = [line for line in lines if line["type"] == "sample"]
    assert len(samples) >= 4
    first, later = samples[0], samples[1:]
    assert first["xruns"]["total"] is None, "an agent that finds a rig up has nothing to count from"
    assert all(s["xruns"]["total"] == 0 for s in later), "the same pw-top counts, so nothing since"
    for s in samples:
        assert (s["rig"], s["quantum"], s["rate"], s["driver"]) == ("electric_board", 1024, 48000,
                                                                     "alsa_input.usb-Audient")
        assert s["load"]["total"] == pytest.approx(0.26)
        assert set(s["procs"]) >= {"sushi", "carla", "agent"}
        assert s["recording"] is False and s["pages"] == 0 and s["midi"] == 0
        assert s["cost"]["cpu_ms"] >= 0 and s["cost"]["pw_top"] in ("own", "shared")
        assert "sys" not in s, "nothing could be read from this /sys: left out, not an error"
    assert sum((s["http"].get("GET /health") or {}).get("n", 0) for s in samples) >= 3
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

