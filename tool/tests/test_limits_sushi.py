"""A profile's limit (#178) held on a real Sushi (#409's re-review): the agent's path, end to end.

Sushi 1.3.0 headless (its dummy frontend) runs a channel the real compiler
made, GxEchoCat then a Calf Multi Chorus, from plugins/ as the rig does
(`verify.sushi_env`). What the stand-ins of test_limits.py cannot show, held
here: that Sushi's session names each processor's plugin by the URI its
profile has (`read_live_plugins`, which the limits are looked up by), that
Sushi's range for EchoCat's Output is the plugin's own, which a set's
normalised value is read over, and that the real agent refuses a set one
step past the profile's limit and lets one at it through. And that a knob's
stream of sets asks Sushi which plugin each processor is once: that look is
a SaveSession, whose time is said in a warning for CI's log to carry.

Slow, as every test that starts a Sushi: CI's rig container runs it.
"""

from __future__ import annotations

import asyncio
import dataclasses
import json
import shutil
import socket
import subprocess
import time
import warnings
from pathlib import Path

import pytest

from sushi_rig.paths import checkout_root

ROOT = checkout_root()
SUSHI = ROOT / "sushi"
# And the rig's plugins/: the channel's two, and the master's limiter every
# compiled config has, all loaded from there.
needs_sushi = pytest.mark.skipif(
    not SUSHI.exists() or not (ROOT / "plugins").is_dir(),
    reason="needs the Sushi binary and the rig's plugins",
)
pytestmark = [pytest.mark.slow, needs_sushi]

HERE = Path(__file__).parent
ECHO = "http://guitarix.sourceforge.net/plugins/gxechocat#echocat"
CHORUS = "http://calf.sourceforge.net/plugins/MultiChorus"
PROFILES = {"echo": ("gxechocat.yaml", ECHO), "chorus": ("calf-multichorus.yaml", CHORUS)}
# GxEchoCat's Output, as its Turtle has it (the probe's read of it,
# tests/fixtures/probe_gxechocat.json), and its profile's limit: 0 to 1.5.
OUTPUT_RANGE = (0.0, 4.0)
AT_LIMIT = 1.5 / 4.0
# The smallest step past a limit that is not a float's error (test_limits.py).
STEP = 2e-6


def started(config_path, port: int) -> subprocess.Popen:
    from sushi_rig.verify import sushi_env

    proc = subprocess.Popen([str(SUSHI), "-d", "-c", str(config_path), f"--grpc-address=localhost:{port}"],
                            cwd=ROOT, env=sushi_env(ROOT), stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    deadline = time.monotonic() + 20
    while True:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                return proc
        except OSError:
            if proc.poll() is not None:
                said = proc.stderr.read().decode(errors="replace")[-1500:]
                pytest.fail(f"Sushi exited {proc.returncode} before its gRPC answered: {said}")
            assert time.monotonic() < deadline, "Sushi's gRPC never answered"
            time.sleep(0.1)


def stopped(proc: subprocess.Popen) -> None:
    proc.terminate()
    try:
        proc.wait(10)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(5)


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def compiled_rig() -> dict:
    """A channel of EchoCat then the chorus, compiled as `up --rig` compiles one."""
    from sushi_rig import rigfile

    rig = rigfile.parse_rig({
        "kind": "rig", "schema_version": 1, "name": "limited",
        "channels": [{"name": "board", "input": "guitar-in", "width": "mono",
                      "chain": [{"name": "echo", "uri": ECHO}, {"name": "chorus", "uri": CHORUS}]}],
        "master": {"output": "monitor-out", "chain": []},
    })
    return rigfile.emit_compiled(rig, *rigfile.compile_rig(rig))


def test_a_limit_is_held_on_a_real_sushi_and_a_drag_asks_which_plugin_once(tmp_path):
    pytest.importorskip("elkpy")
    pytest.importorskip("aiohttp")
    from aiohttp.test_utils import TestClient, TestServer

    from sushi_rig import library, live
    from sushi_rig.agent import Agent, Live, Switching, connect_quietly
    from sushi_rig.verify import diff_state

    config = compiled_rig()
    path = tmp_path / "limited.json"
    path.write_text(json.dumps(config))
    profiles = tmp_path / library.PROFILES_DIR
    profiles.mkdir(parents=True)
    for file, _ in PROFILES.values():
        shutil.copy(ROOT / library.PROFILES_DIR / file, profiles / file)
    port = free_port()
    address = f"localhost:{port}"
    proc = started(path, port)
    looks: list[float] = []
    try:
        assert diff_state(config, live.capture(address)) == [], "the rig as compiled is what runs"
        reader = connect_quietly(address)
        try:
            session = live.read_live_plugins(address, reader)
            for name, (_, uri) in PROFILES.items():
                assert session[name]["uri"] == uri, (name, session.get(name))
            processor = reader.audio_graph.get_processor_id("echo")
            output = next(p for p in reader.parameters.get_processor_parameters(processor) if p.name == "Output")
            assert (output.min_domain_value, output.max_domain_value) == pytest.approx(OUTPUT_RANGE)
            fixture = json.loads((HERE / "fixtures" / "probe_gxechocat.json").read_text())
            port_of = next(p for p in fixture["parameters"] if p["name"] == "Output")
            assert (port_of["min"], port_of["max"]) == pytest.approx(OUTPUT_RANGE), "the Turtle, as probed"
        finally:
            live.close_controller(reader)

        real = Live.at(address)

        def plugins(c):
            began = time.monotonic()
            try:
                return real.plugins(c)
            finally:
                looks.append(time.monotonic() - began)

        state = {"config": str(path), "started_at": "2026-12-24T12:00:00+00:00", "pgid": proc.pid,
                 "children": {"sushi": proc.pid}}
        agent = Agent(live=dataclasses.replace(real, plugins=plugins), root=tmp_path,
                      describe=lambda: {"running": True, "verdict": "running", "config_name": "limited"},
                      switching=Switching(read_state=lambda: dict(state), read_config=lambda p: {"midi": {}}))

        async def drive():
            async with TestClient(TestServer(agent.app())) as client:
                async def set_output(value):
                    response = await client.post("/live/parameter", json={
                        "processor": "echo", "parameter": "Output", "value": value})
                    return response.status, await response.json()

                status, body = await set_output(AT_LIMIT)
                assert status == 200, body
                status, body = await set_output(AT_LIMIT + STEP)
                assert status == 400 and "held to 0 to 1.5" in body["reason"], body
                for value in (0.1, 0.2, 0.3, AT_LIMIT, 0.25):  # a drag
                    status, body = await set_output(value)
                    assert status == 200, body
                assert len(looks) == 1, "a knob's stream of sets: one look at the session"

        asyncio.run(drive())
        agent._executor.shutdown(wait=True, cancel_futures=True)
        reader = connect_quietly(address)
        try:
            value = reader.parameters.get_parameter_value(processor, output.id)
        finally:
            live.close_controller(reader)
        assert value == pytest.approx(0.25, abs=1e-4), "the last set landed; the refused one never did"
    finally:
        stopped(proc)
    said = ", ".join(f"{t * 1e3:.1f} ms" for t in looks)
    print(f"limits on Sushi, which plugin each processor is (SaveSession): {said}")
    warnings.warn(f"#409 the limits' look at Sushi's session (SaveSession) on a real Sushi: {said}", UserWarning)
