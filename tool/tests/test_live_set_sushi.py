"""A page's parameter write and bypass on a real Sushi (#270): read back at once.

PR #269's CI run found that Sushi 1.3.0 answers a set before it holds the
value: read straight after `set_live_parameters` returned, a send still had
its old gain. `set_live_parameter`, the page's single write, now reads its
value back until Sushi holds it, as the pedal's sets do. Here Sushi 1.3.0
headless (its dummy frontend) runs two channels, each ending in its send to
the master's return, as the compiler makes them; each send's gain is set
through `set_live_parameter` on one connection and read on another the
moment the call returns. Every read must be the value set. How long each
call took is said in a warning, for CI's log; nothing is asserted of it.

A bypass the same way: Sushi 1.3.0 answered a channel's send's bypass
before it held it, read on another connection (18 to 28 of 40 here), so
`set_live_bypass` reads it back too; each send is bypassed and un-bypassed
in turn, and read the moment the call returns.

Slow, as every test that starts a Sushi: CI's rig container runs it.
"""

from __future__ import annotations

import json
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


def sends_config() -> dict:
    """Sushi's config: two channels, each with its send, and the master's
    return (internal plugins only), named as the compiler names them."""
    from sushi_rig import rigfile

    def channel(name: str) -> dict:
        return {"name": name, "channels": 2, "inputs": [], "outputs": [], "plugins": [
            {"uid": rigfile.SEND_UID, "name": f"{name}_send", "type": "internal"}]}

    master = {"name": "master", "channels": 2, "inputs": [], "outputs": [], "plugins": [
        {"uid": rigfile.RETURN_UID, "name": rigfile.RETURN, "type": "internal"}]}
    return {"host_config": {"samplerate": 48000}, "tracks": [channel("clean"), channel("lead"), master],
            "initial_state": [{"processor": send, "properties": {"destination_name": rigfile.RETURN}}
                              for send in SENDS]}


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
def test_a_page_set_on_a_running_sushi_is_held_when_the_call_returns(tmp_path):
    pytest.importorskip("elkpy")
    from sushi_rig import live
    from sushi_rig.agent import connect_quietly
    from sushi_rig.verify import TOLERANCE

    path = tmp_path / "sends.json"
    path.write_text(json.dumps(sends_config()))
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    address = f"localhost:{port}"
    proc = started(path, port)
    try:
        writer, reader = connect_quietly(address), connect_quietly(address)
        try:
            ids = {}
            for send in SENDS:
                processor = reader.audio_graph.get_processor_id(send)
                ids[send] = (processor, reader.parameters.get_parameter_id(processor, "gain"))
            stale, took = [], []
            # Forty sets, each to a value its send did not hold, alternating
            # the sends as a page's two faders would.
            for index in range(40):
                send = SENDS[index % 2]
                value = (0.2, 0.7, 0.45, 0.9)[(index // 2) % 4]
                sent = time.monotonic()
                live.set_live_parameter(send, "gain", value, address, writer)
                took.append(time.monotonic() - sent)
                now = reader.parameters.get_parameter_value(*ids[send])
                if abs(now - value) > TOLERANCE:
                    stale.append((index, send, value, round(now, 4)))
            assert stale == [], f"read the moment the set returned, not the value set: {stale}"
            took.sort()
            said = (f"median {took[len(took) // 2] * 1e3:.1f} ms, slowest {took[-1] * 1e3:.1f} ms "
                    f"over {len(took)} sets")
            print(f"page sets on Sushi, call to held: {said}")
            warnings.warn(f"#270 page set on a real Sushi, call to held: {said}", UserWarning)
        finally:
            live.close_controller(writer)
            live.close_controller(reader)
    finally:
        proc.terminate()
        try:
            proc.wait(10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(5)


@needs_sushi
@pytest.mark.slow
def test_a_page_set_smaller_than_the_tolerance_is_held_when_the_call_returns(tmp_path):
    """#358's review: a change smaller than `verify.TOLERANCE` (0.5 to
    0.503) read as held on the first read, the value from before still in
    Sushi. Read at once here, each must be the value set, to float32."""
    pytest.importorskip("elkpy")
    from sushi_rig import live
    from sushi_rig.agent import connect_quietly

    path = tmp_path / "sends.json"
    path.write_text(json.dumps(sends_config()))
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    address = f"localhost:{port}"
    proc = started(path, port)
    try:
        writer, reader = connect_quietly(address), connect_quietly(address)
        try:
            processor = reader.audio_graph.get_processor_id("clean_send")
            ids = (processor, reader.parameters.get_parameter_id(processor, "gain"))
            live.set_live_parameter("clean_send", "gain", 0.5, address, writer)
            stale = []
            for index in range(40):
                value = (0.503, 0.5)[index % 2]
                live.set_live_parameter("clean_send", "gain", value, address, writer)
                now = reader.parameters.get_parameter_value(*ids)
                if abs(now - value) > 1e-6:
                    stale.append((index, value, now))
            assert stale == [], f"read the moment the set returned, not the value set: {stale}"
        finally:
            live.close_controller(writer)
            live.close_controller(reader)
    finally:
        proc.terminate()
        try:
            proc.wait(10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(5)


@needs_sushi
@pytest.mark.slow
def test_a_bypass_on_a_running_sushi_is_held_when_the_call_returns(tmp_path):
    pytest.importorskip("elkpy")
    from sushi_rig import live
    from sushi_rig.agent import connect_quietly

    path = tmp_path / "sends.json"
    path.write_text(json.dumps(sends_config()))
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    address = f"localhost:{port}"
    proc = started(path, port)
    try:
        writer, reader = connect_quietly(address), connect_quietly(address)
        try:
            ids = {send: reader.audio_graph.get_processor_id(send) for send in SENDS}
            stale, took = [], []
            # Forty bypasses, each to the state its send did not hold:
            # on, on, off, off across the two sends, as a pad would.
            for index in range(40):
                send = SENDS[index % 2]
                state = (index // 2) % 2 == 0
                sent = time.monotonic()
                live.set_live_bypass(send, state, address, writer)
                took.append(time.monotonic() - sent)
                now = bool(reader.audio_graph.get_processor_bypass_state(ids[send]))
                if now != state:
                    stale.append((index, send, state))
            assert stale == [], f"read the moment the bypass returned, not the state set: {stale}"
            took.sort()
            said = (f"median {took[len(took) // 2] * 1e3:.1f} ms, slowest {took[-1] * 1e3:.1f} ms "
                    f"over {len(took)} bypasses")
            print(f"bypasses on Sushi, call to held: {said}")
            warnings.warn(f"bypass on a real Sushi, call to held: {said}", UserWarning)
        finally:
            live.close_controller(writer)
            live.close_controller(reader)
    finally:
        proc.terminate()
        try:
            proc.wait(10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(5)
