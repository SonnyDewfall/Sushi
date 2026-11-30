"""A blend on a real Sushi (#267's review): the agent's path, end to end.

Sushi 1.3.0 headless (its dummy frontend) runs two channels, each ending in
its send to the master's return, as the compiler makes them; the real agent
serves the blend the real compiler writes, through `Live.at` and
`live.set_live_parameters`, from a pedal stood in by a queue its listener
reads (no ALSA in the container). Each CC's two gains are read back from
Sushi on a connection of the test's own: they must land at the curve's
values. The CC-to-both-gains times are said in a warning, for CI's log to
carry; nothing is asserted of them.

Slow, as every test that starts a Sushi: CI's rig container runs it.
"""

from __future__ import annotations

import asyncio
import json
import queue
import socket
import subprocess
import time
import warnings

import pytest

from sushi_rig.paths import checkout_root

ROOT = checkout_root()
SUSHI = ROOT / "sushi"
needs_sushi = pytest.mark.skipif(not SUSHI.exists(), reason="needs the Sushi binary")

SENDS = ("clean_send", "lead_send")
CC = 7


def blend_config() -> tuple[dict, list]:
    """Sushi's config (internal plugins only: each channel's send, the
    master's return) and the blend's `_midi_agent`, from the compiler."""
    from sushi_rig import rigfile

    rig = rigfile.parse_rig({
        "kind": "rig", "schema_version": 1, "name": "blend",
        "channels": [{"name": "clean", "input": "guitar-in", "width": "mono", "chain": []},
                     {"name": "lead", "input": "guitar-in", "width": "mono", "chain": [], "level": -6.0}],
        "master": {"output": "monitor-out", "chain": []},
        "midi": {"controller": "fbv", "controls": [{"control": "pedal", "blend": ["clean", "lead"]}]},
    })
    controller = {"port": "FBV", "channel": 0, "controls": {"pedal": ("cc", CC)},
                  "model": {"pedal": {"kind": "expression", "range": [20, 127]}}}
    section, agent = rigfile.compile_midi(rig, controller)
    assert section == {}, "a blend is no cc_mapping"

    def channel(name: str) -> dict:
        return {"name": name, "channels": 2, "inputs": [], "outputs": [], "plugins": [
            {"uid": rigfile.SEND_UID, "name": f"{name}_send", "type": "internal"}]}

    master = {"name": "master", "channels": 2, "inputs": [], "outputs": [], "plugins": [
        {"uid": rigfile.RETURN_UID, "name": rigfile.RETURN, "type": "internal"}]}
    config = {"host_config": {"samplerate": 48000}, "tracks": [channel("clean"), channel("lead"), master],
              "initial_state": [{"processor": send, "properties": {"destination_name": rigfile.RETURN}}
                                for send in SENDS]}
    return config, agent


class QueuePort:
    attached = True

    def __init__(self) -> None:
        self.inbox: queue.Queue = queue.Queue()

    def read(self, timeout: float):
        try:
            return self.inbox.get(timeout=timeout)
        except queue.Empty:
            return None

    def close(self) -> None:
        pass


def started(config_path, port: int) -> subprocess.Popen:
    proc = subprocess.Popen([str(SUSHI), "-d", "-c", str(config_path), f"--grpc-address=localhost:{port}"],
                            cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    deadline = time.monotonic() + 20
    while True:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                return proc
        except OSError:
            assert proc.poll() is None, f"Sushi exited {proc.returncode} before its gRPC answered"
            assert time.monotonic() < deadline, "Sushi's gRPC never answered"
            time.sleep(0.1)


@needs_sushi
@pytest.mark.slow
def test_a_blend_on_a_running_sushi_lands_both_sends_on_the_curve(tmp_path):
    pytest.importorskip("elkpy")
    pytest.importorskip("aiohttp")
    from sushi_rig import live, midi_listener
    from sushi_rig.agent import Agent, Live, Switching, connect_quietly
    from sushi_rig.verify import TOLERANCE

    config, raw = blend_config()
    path = tmp_path / "blend.json"
    path.write_text(json.dumps(config))
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    address = f"localhost:{port}"
    (binding,) = midi_listener.parse_bindings(raw).controls
    proc = started(path, port)
    timings: list[tuple[int, float]] = []
    try:
        reader = connect_quietly(address)
        try:
            ids = {}
            for send in SENDS:
                processor = reader.audio_graph.get_processor_id(send)
                ids[send] = (processor, reader.parameters.get_parameter_id(processor, "gain"))

            def gains() -> list[float]:
                return [reader.parameters.get_parameter_value(*ids[s]) for s in SENDS]

            # The call itself, before the agent: both sends, heel first.
            live.set_live_parameters([(SENDS[0], "gain", 0.25), (SENDS[1], "gain", 0.5)], address, reader)
            assert gains() == pytest.approx([0.25, 0.5], abs=TOLERANCE)

            pedal = QueuePort()
            plan = midi_listener.Plan("blend", feeds=(
                midi_listener.Feed("fbv", "FBV", midi_listener.parse_bindings(raw), True),))
            world = midi_listener.World(open_port=lambda name, link=None: pedal,
                                        plan=lambda described, root: plan, rigs=lambda root: [])
            switching = Switching(compile=lambda *a: {}, read_config=lambda p: {}, write_config=lambda *a: "",
                                  read_state=lambda: {}, write_state=lambda state: None, plugins=lambda *a: {})
            agent = Agent(describe=lambda: {"running": True, "verdict": "running", "config_name": "blend"},
                          live=Live.at(address), midi=world, switching=switching, root=tmp_path)

            async def drive() -> None:
                await agent.midi_adopt()
                try:
                    deadline = time.monotonic() + 5
                    while agent._midi["state"] != "listening":
                        assert time.monotonic() < deadline, agent._midi
                        await asyncio.sleep(0.01)
                    for value in (127, 13, 100, 20, 40, 73, 127, 0):  # no two in a row at the same gains
                        want = [g for _, g in binding.blend_at(value)]
                        sent = time.monotonic()
                        pedal.inbox.put(bytes((0xB0, CC, value)))
                        while True:
                            now = await asyncio.to_thread(gains)
                            if now == pytest.approx(want, abs=TOLERANCE):
                                timings.append((value, time.monotonic() - sent))
                                break
                            assert time.monotonic() - sent < 5, (value, now, want, agent._midi.get("last_error"))
                        await asyncio.sleep(0.2)
                finally:
                    await agent.midi_release()
                    agent._executor.shutdown(wait=True, cancel_futures=True)

            asyncio.run(drive())
        finally:
            live.close_controller(reader)
    finally:
        proc.terminate()
        try:
            proc.wait(10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(5)
    # The pedal's travel is [20, 127]: at a resting heel the toe channel is silent.
    assert [g for _, g in binding.blend_at(13)][1] == 0.0
    said = ", ".join(f"cc {v}: {t * 1e3:.1f} ms" for v, t in timings)
    print(f"blend on Sushi, CC to both gains read back: {said}")
    warnings.warn(f"#267 blend timings on a real Sushi (CC to both gains read back, polled): {said}", UserWarning)
