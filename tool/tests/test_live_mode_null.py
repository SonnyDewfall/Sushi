"""Live mode leaves the sound as it was (slow, on Sushi 1.3.0).

Live mode is the agent's: recording off for the night. It makes no call to
Sushi, writes no config and no state file of the rig's, and moves no track,
send or output. Here, against a Sushi on its dummy frontend, through an agent
reading that Sushi (`Live.at`):

- what Sushi runs is read straight from it (`live.capture`) and through the
  agent (GET /live) with live mode off, then on, then off again: the same
  each time, and the same as the config compiled (`diff_state`);
- the config file the run loaded is the same bytes before and after;
- and the master rendered offline from that file with live mode on nulls,
  sample for sample, against the master rendered with it off.

The rig is two channels of mda and DPF plugins and the compiler's master
(its limiter included), which CI's image has (rig-container.yml).
"""

from __future__ import annotations

import asyncio
import copy
import json
import socket
import subprocess
import time

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("aiohttp")

from aiohttp.test_utils import TestClient, TestServer  # noqa: E402

from sushi_rig import rigfile  # noqa: E402
from sushi_rig.paths import checkout_root  # noqa: E402
from sushi_rig.render import Stimulus, offline_problem, render_offline  # noqa: E402

ROOT = checkout_root()
SUSHI = ROOT / "sushi"
needs_sushi = pytest.mark.skipif(
    not SUSHI.exists() or not (ROOT / "plugins").is_dir(),
    reason="needs the Sushi binary and the rig's plugins",
)
MDA = "http://drobilla.net/plugins/mda/"
EQ = "http://distrho.sf.net/plugins/3BandEQ"

RIG = {
    "kind": "rig", "schema_version": 1, "name": "live-mode-null",
    "channels": [
        {"name": "in1_nam", "input": "in-1", "width": "mono", "level": -12.0,
         "chain": [{"name": "in1_amp", "uri": MDA + "Overdrive"}, {"name": "in1_eq", "uri": EQ}]},
        {"name": "in2_dry", "input": "in-2", "width": "mono", "level": -9.0, "pan": -30,
         "chain": [{"name": "in2_delay", "uri": MDA + "Delay"}]},
    ],
    "master": {"output": "monitor-out", "chain": []},
}


def compiled() -> dict:
    rig = rigfile.parse_rig(copy.deepcopy(RIG))
    return rigfile.emit_compiled(rig, *rigfile.compile_rig(rig))


def offline(config: dict) -> dict:
    """The master alone on the offline frontend's one stereo bus: each
    channel's stem output taken away, its sends still running, and both
    channels fed from the stimulus's two sides."""
    out = copy.deepcopy(config)
    for track in out["tracks"]:
        if track["inputs"]:
            side = 0 if track["name"] == "in1_nam" else 1
            track["inputs"] = [{"engine_channel": side, "track_channel": 0},
                               {"engine_channel": side, "track_channel": 1}]
        if track["name"] != rigfile.MASTER:
            track["outputs"] = []
    assert offline_problem(out) is None
    return out


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@needs_sushi
@pytest.mark.slow
def test_live_mode_moves_nothing_sushi_runs_and_the_master_nulls(tmp_path):
    pytest.importorskip("elkpy")
    from sushi_rig import live
    from sushi_rig.agent import Agent, Live, connect_quietly
    from sushi_rig.verify import diff_state, sushi_env

    config = compiled()
    path = tmp_path / "run.json"
    path.write_text(json.dumps(config, indent=2) + "\n")
    before_bytes = path.read_bytes()
    port = _free_port()
    address = f"localhost:{port}"
    proc = subprocess.Popen([str(SUSHI), "-d", "-c", str(path), f"--grpc-address={address}"],
                            cwd=tmp_path, env=sushi_env(ROOT), stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    described = {"verdict": "running", "running": True, "config_name": "live-mode-null", "config": str(path),
                 "rig": None, "children": {}, "message": "live-mode-null, up 1m"}
    agent = Agent(root=tmp_path, describe=lambda: described, live=Live.at(address), takes_dir=tmp_path / "takes",
                  live_mode_path=tmp_path / "state" / "live-mode.json")

    def captured() -> dict:
        c = connect_quietly(address)
        try:
            return live.capture(address, c)
        finally:
            live.close_controller(c)

    async def through_the_agent() -> list:
        readings = []
        async with TestClient(TestServer(agent.app())) as client:
            for want in (None, True, False):
                if want is not None:
                    response = await client.post("/live-mode", json={"live": want})
                    assert response.status == 200 and (await response.json())["live"] is want
                state = await asyncio.to_thread(captured)
                response = await client.get("/live")
                assert response.status == 200, await response.text()
                read = await response.json()
                assert read["processors"] and read["tracks"], "GET /live read nothing to compare"
                readings.append((state, {k: read[k] for k in ("processors", "tracks", "mix")}))
        return readings

    try:
        deadline = time.monotonic() + 20
        while True:
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                    break
            except OSError:
                if proc.poll() is not None:
                    said = proc.stderr.read().decode(errors="replace")[-1500:]
                    pytest.fail(f"Sushi exited {proc.returncode} before its gRPC answered: {said}")
                assert time.monotonic() < deadline, "Sushi's gRPC never answered"
                time.sleep(0.1)
        try:
            readings = asyncio.run(through_the_agent())
        finally:
            agent._executor.shutdown(wait=True, cancel_futures=True)
    finally:
        proc.terminate()
        try:
            proc.wait(10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(5)

    (off, off_read), (on, on_read), (off_again, off_again_read) = readings
    assert diff_state(config, off) == [], "the rig as compiled is what runs"
    assert on == off and off_again == off, "live mode moved something Sushi runs"
    assert on_read == off_read and off_again_read == off_read, "GET /live reads otherwise in live mode"
    assert path.read_bytes() == before_bytes, "the run's config was written"

    # The master offline, from the run's config as it is with live mode off
    # and as it is with it on: the agent wrote neither, so they null.
    sweep = Stimulus(duration_s=1.0)
    rendered = []
    for name in ("off", "on"):
        view = tmp_path / f"{name}.json"
        view.write_text(json.dumps(offline(json.loads(path.read_text()))))
        rendered.append(render_offline(view, ROOT, tmp_path / name, stimulus=sweep, sushi_bin=str(SUSHI))["rendered"])
    off_master, on_master = rendered
    assert float(np.max(np.abs(off_master))) > 1e-3, "the master is silent: nothing was compared"
    assert float(np.max(np.abs(on_master - off_master))) == 0.0, "the master differs in live mode"
