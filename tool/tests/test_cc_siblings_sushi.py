"""A CC mapping removed on a real Sushi takes its siblings with it (#425),
and the agent's live change puts them back.

Sushi 1.3.0 headless (its dummy frontend) runs one track with two of its
internal equalizers. Mapped on its one MIDI input:

- `eq`'s frequency and gain on CC 7, channel 0: siblings, one place;
- `eq`'s q on CC 8, and its frequency on CC 7 channel 1: other places;
- `eq2`'s gain on CC 7, channel 0: another processor.

First Sushi alone, through live.py: one disconnect, of `eq`'s frequency on
CC 7 channel 0, and Sushi's own list shows its gain there gone too
(`MidiDispatcher::disconnect_cc_from_parameter` is a `remove_if` on the
processor over the input, CC and channel), the other places untouched.
Then the agent's live change (`Agent._midi_cc_live`, through `Live.at`):
the same remove with an add, answered live, and Sushi's list exactly what
the change leaves; and a change Sushi refuses part way, undone to exactly
the map it started from.

Slow, as every test that starts a Sushi: CI's rig container runs it.
"""

from __future__ import annotations

import asyncio
import json
import socket
import subprocess
import time

import pytest

from sushi_rig.paths import checkout_root

ROOT = checkout_root()
SUSHI = ROOT / "sushi"
needs_sushi = pytest.mark.skipif(not SUSHI.exists(), reason="needs the Sushi binary")
EQ = "sushi.testing.equalizer"


def mapping(parameter, cc=7, plugin="eq", channel=0):
    return {"plugin_name": plugin, "parameter_name": parameter, "cc_number": cc, "port": 0, "channel": channel,
            "min_range": 0.0, "max_range": 1.0, "mode": "absolute"}


FREQUENCY, GAIN = mapping("frequency"), mapping("gain")
Q_ON_8, FREQUENCY_ON_1, EQ2_GAIN = mapping("q", cc=8), mapping("frequency", channel=1), mapping("gain", plugin="eq2")
MAP = [FREQUENCY, GAIN, Q_ON_8, FREQUENCY_ON_1, EQ2_GAIN]


def config() -> dict:
    return {"host_config": {"samplerate": 48000}, "tracks": [{
        "name": "main", "channels": 2, "inputs": [], "outputs": [], "plugins": [
            {"uid": EQ, "name": "eq", "type": "internal"}, {"uid": EQ, "name": "eq2", "type": "internal"}]}],
        "initial_state": []}


def names(mappings) -> list[tuple]:
    return sorted((m["plugin_name"], m["parameter_name"], m["cc_number"], m["channel"]) for m in mappings)


@pytest.fixture
def sushi(tmp_path):
    """Sushi on its dummy frontend with `config()`, its gRPC address; stopped
    by its own handle."""
    path = tmp_path / "eq.json"
    path.write_text(json.dumps(config()))
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    proc = subprocess.Popen([str(SUSHI), "-d", "-c", str(path), f"--grpc-address=localhost:{port}"],
                            cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        deadline = time.monotonic() + 20
        while True:
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                    break
            except OSError:
                assert proc.poll() is None, f"Sushi exited {proc.returncode} before its gRPC answered"
                assert time.monotonic() < deadline, "Sushi's gRPC never answered"
                time.sleep(0.1)
        yield f"localhost:{port}"
    finally:
        proc.terminate()
        try:
            proc.wait(10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(5)


def mapped(address):
    """A connection to Sushi with `MAP` connected, read back as listed."""
    from sushi_rig import live
    from sushi_rig.agent import connect_quietly

    c = connect_quietly(address)
    time.sleep(0.5)  # elkpy's notice subscription up (#190's README)
    for m in MAP:
        live.connect_live_cc(m, controller=c)
    assert names(live.read_live_cc(controller=c)) == names(MAP)
    return c


def change(address, removes, adds, was):
    from sushi_rig.agent import Agent, Live, _MidiOrigin

    agent = Agent(live=Live.at(address))
    try:
        return asyncio.run(agent._midi_cc_live(_MidiOrigin("POST", "/test"), removes, adds, was=was))
    finally:
        agent._executor.shutdown(wait=True, cancel_futures=True)


@needs_sushi
@pytest.mark.slow
def test_sushis_disconnect_takes_every_mapping_of_the_processor_on_that_cc_and_channel(sushi):
    pytest.importorskip("elkpy")
    from sushi_rig import live

    c = mapped(sushi)
    try:
        live.disconnect_live_cc(FREQUENCY, controller=c)
        held = live.read_live_cc(controller=c)
    finally:
        live.close_controller(c)
    assert names(held) == names([Q_ON_8, FREQUENCY_ON_1, EQ2_GAIN]), (
        "Sushi 1.3.0 takes eq's gain off CC 7 with its frequency, and nothing else; if it now takes the one "
        f"alone, #425's reconnect is no longer needed (it is harmless: it connects only what is missing): {held}")


@needs_sushi
@pytest.mark.slow
def test_the_agents_live_change_puts_the_siblings_back_and_reads_the_place_exactly(sushi):
    pytest.importorskip("elkpy")
    pytest.importorskip("aiohttp")
    from sushi_rig import live

    c = mapped(sushi)
    try:
        q_on_7 = mapping("q")
        assert change(sushi, [FREQUENCY], [q_on_7], MAP) == (None, None)
        assert names(live.read_live_cc(controller=c)) == names([GAIN, q_on_7, Q_ON_8, FREQUENCY_ON_1, EQ2_GAIN])
    finally:
        live.close_controller(c)


@needs_sushi
@pytest.mark.slow
def test_a_live_change_sushi_refuses_part_way_is_undone_to_the_map_it_started_from(sushi):
    """The add names a parameter `eq` has not: refused after the remove and
    the sibling's reconnect. Undone: the frequency connected again, and
    Sushi lists exactly the map it started with. The add in flight is taken
    back too, best effort, and that disconnect fails as the connect did, so
    the agent says the map is not known (its rule since #210: a failed undo
    leaves it not known whatever the list says); nothing else is."""
    pytest.importorskip("elkpy")
    pytest.importorskip("aiohttp")
    from sushi_rig import live

    c = mapped(sushi)
    try:
        failure, unknown = change(sushi, [FREQUENCY], [mapping("no such parameter")], MAP)
        held = live.read_live_cc(controller=c)
    finally:
        live.close_controller(c)
    assert failure is not None and "Get parameters for processor" in failure, failure
    assert unknown is not None and unknown.startswith("undoing cc 7 to eq's no such parameter failed") \
        and ";" not in unknown, unknown
    assert names(held) == names(MAP), held
