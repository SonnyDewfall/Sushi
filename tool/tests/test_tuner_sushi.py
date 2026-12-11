"""The guitar's tuner on a real Sushi (#58): compiled, hosted, and read through the agent.

Sushi 1.3.0 headless (its dummy frontend, which keeps real time and serves
gRPC) loads a rig the real compiler made, with the guitar's tuner on its own
track, from plugins/ as the rig does (`verify.sushi_env`). The real agent
reads it through GET /tuner, on its own held connection (`agent.Live.at`,
counted here), as the page does.

The dummy frontend has no audio device, and what it gives the tuner's input
is not silence: as compiled, GxTuner names a different note in it at every
read (measured 2026-11-30, between about 37 and 243 Hz), so that run shows
the compiled tuner loading and being read, and nothing of the reading. For
a known signal the test puts mda TestTone (in the manifest, so in plugins/)
in front of GxTuner on the tuner's track, standing in for the guitar's
string, as the spike fed it a sine through JACK (tool/spikes/tuner/README.md):
its "MIDI #" mode plays a MIDI note's exact frequency (A2 at 110 Hz, E2 at
82.407 Hz), its sine mode a third-octave centre, 10^2.2 = 158.489 Hz, which
is D#3 and about 32 cents sharp, and its "---" mode nothing at all, with its
input not passed: true silence, which GxTuner reads as 0, the "no note" path. What the dummy cannot show: the JACK frontend's input 7, the
patchbay's link into it, the amp in front of the guitar and not the tuner,
and a real string. Those are the rig's.

Slow, as every test that starts a Sushi: CI's rig container runs it.
"""

from __future__ import annotations

import asyncio
import copy
import dataclasses
import json
import math
import socket
import subprocess
import time
import warnings

import pytest

from sushi_rig.paths import checkout_root

ROOT = checkout_root()
SUSHI = ROOT / "sushi"
# And the rig's plugins/: the tuner is GxTuner, and every config the compiler
# writes has the master's limiter in it, both loaded from there.
needs_sushi = pytest.mark.skipif(
    not SUSHI.exists() or not (ROOT / "plugins").is_dir(),
    reason="needs the Sushi binary and the rig's plugins",
)

TONE = "tone"
TONE_URI = "http://drobilla.net/plugins/mda/TestTone"
# mda TestTone's Mode is int(8.9 * Mode): 0 is "MIDI #", the note int(128 * F1)
# at its equal-tempered frequency (A4 = 440); 5 is "Sine", a third-octave
# centre. Read off what GxTuner heard of each (2026-11-30, CI's image): 110.000
# for note 45, 82.407 for 40, 158.489 for Sine at F1 0.3.
MIDI_MODE, SINE_MODE, SILENT_MODE = 0.0, 5 / 8.9 + 0.01, 4 / 8.9 + 0.01


def midi_note(n: int) -> dict:
    return {"Mode": MIDI_MODE, "F1": (n + 0.5) / 128, "Level": 0.85}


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
    """A rig with a guitar channel, compiled as `up --rig` compiles one
    (no MIDI map): the tuner's track is the compiler's, unchanged here."""
    from sushi_rig import rigfile

    rig = rigfile.parse_rig({
        "kind": "rig", "schema_version": 1, "name": "tuned",
        "channels": [{"name": "guitar", "input": "guitar-in", "width": "mono", "chain": []}],
        "master": {"output": "monitor-out", "chain": []},
    })
    return rigfile.emit_compiled(rig, *rigfile.compile_rig(rig))


def with_a_tone(config: dict, params: dict) -> dict:
    """`config` with mda TestTone in front of the tuner on its track: the
    string the dummy frontend cannot give it."""
    from sushi_rig.rigfile import TUNER_TRACK

    out = copy.deepcopy(config)
    track = next(t for t in out["tracks"] if t["name"] == TUNER_TRACK)
    track["plugins"].insert(0, {"name": TONE, "type": "lv2", "uri": TONE_URI})
    out["initial_state"].append({"processor": TONE, "parameters": params})
    return out


class Counted:
    """The agent's `Live`, its connects and tuner reads counted."""

    def __init__(self, address: str):
        from sushi_rig.agent import Live

        real = Live.at(address)
        self.connects = 0
        self.reads: list[float] = []

        def connect():
            self.connects += 1
            return real.connect()

        def read(c, ids):
            hz = real.tuner_read(c, ids)
            self.reads.append(time.monotonic())
            return hz

        self.live = dataclasses.replace(real, connect=connect, tuner_read=read)


async def asked_until(client, check, timeout=10.0) -> dict:
    began = time.monotonic()
    while True:
        said = await (await client.get("/tuner")).json()
        if check(said):
            return said
        assert time.monotonic() - began < timeout, said
        await asyncio.sleep(0.1)


@needs_sushi
@pytest.mark.slow
def test_the_compiled_tuner_loads_as_the_compiler_made_it_and_the_agent_reads_it(tmp_path):
    """The tuner's track as compiled -- one channel, on the frontend's input
    7, no output -- is a track Sushi 1.3.0 loads, with GxTuner on and its
    MIDI out pinned off as the config says; and the agent reads it, and the
    rack's /live does not show it. What it reads here is the dummy
    frontend's input, not a note (the module's docstring)."""
    pytest.importorskip("elkpy")
    pytest.importorskip("aiohttp")
    from aiohttp.test_utils import TestClient, TestServer

    from sushi_rig import live
    from sushi_rig.agent import Agent
    from sushi_rig.rigfile import TUNER, TUNER_TRACK
    from sushi_rig.verify import diff_state, tuner_problems

    config = compiled_rig()
    assert tuner_problems(config) == []
    path = tmp_path / "tuned.json"
    path.write_text(json.dumps(config))
    port = free_port()
    address = f"localhost:{port}"
    proc = started(path, port)
    try:
        assert diff_state(config, live.capture(address)) == [], "the tuner as compiled is what runs"
        counted = Counted(address)
        agent = Agent(live=counted.live, describe=lambda: {"running": True, "verdict": "running",
                                                           "config_name": "tuned"}, root=tmp_path)

        async def drive():
            async with TestClient(TestServer(agent.app())) as client:
                said = await asked_until(client, lambda s: s["state"] not in ("starting",))
                assert said["state"] in ("note", "quiet") and math.isfinite(said["hz"]), said
                assert counted.connects == 1 and counted.reads, "read, on its own held connection"
                rig = await (await client.get("/live")).json()
                assert TUNER_TRACK not in rig["tracks"] and TUNER not in rig["processors"]

        asyncio.run(drive())
        agent._executor.shutdown(wait=True, cancel_futures=True)
    finally:
        stopped(proc)


@needs_sushi
@pytest.mark.slow
def test_a_known_tone_is_read_through_the_agent_as_its_note_and_cents(tmp_path):
    pytest.importorskip("elkpy")
    pytest.importorskip("aiohttp")
    from aiohttp.test_utils import TestClient, TestServer

    from sushi_rig import live
    from sushi_rig.agent import Agent, connect_quietly
    from sushi_rig.tuner import note_of
    from sushi_rig.verify import diff_state

    config = with_a_tone(compiled_rig(), midi_note(45))
    path = tmp_path / "toned.json"
    path.write_text(json.dumps(config))
    port = free_port()
    address = f"localhost:{port}"
    proc = started(path, port)
    timings = []
    try:
        assert diff_state(config, live.capture(address)) == []
        counted = Counted(address)
        agent = Agent(live=counted.live, describe=lambda: {"running": True, "verdict": "running",
                                                           "config_name": "toned"}, root=tmp_path)
        hand = connect_quietly(address)  # the test's own, to change the tone

        def tone(params: dict) -> None:
            for name, value in params.items():
                live.set_live_parameter(TONE, name, value, address, hand)

        async def drive():
            async with TestClient(TestServer(agent.app())) as client:
                said = await asked_until(client, lambda s: s["state"] == "note")
                assert (said["note"], said["octave"]) == ("A", 2), said
                assert said["hz"] == pytest.approx(110.0, abs=0.01) and abs(said["cents"]) < 0.5, said
                # The low string, then a tone between notes: each as it
                # reaches the agent's reading, timed from the change.
                for params, hz, note, octave in [
                    (midi_note(40), 82.407, "E", 2),
                    ({"Mode": SINE_MODE, "F1": 0.3}, 10 ** 2.2, "D#", 3),
                    ({"Mode": SILENT_MODE}, 0.0, None, None),
                    (midi_note(45), 110.0, "A", 2),
                ]:
                    if note is None:
                        # Nothing played: no note, said as such, not hidden.
                        sent = time.monotonic()
                        await asyncio.to_thread(tone, params)
                        said = await asked_until(client, lambda s: s["state"] == "quiet")
                        timings.append(("silence", time.monotonic() - sent))
                        assert said["hz"] == 0.0 and "note" not in said, said
                        continue
                    sent = time.monotonic()
                    await asyncio.to_thread(tone, params)
                    said = await asked_until(client, lambda s: s["state"] == "note" and abs(s["hz"] - hz) < 0.05)
                    timings.append((note + str(octave), time.monotonic() - sent))
                    want = note_of(hz)
                    assert (said["note"], said["octave"]) == (note, octave) == (want["note"], want["octave"]), said
                    assert said["cents"] == pytest.approx(want["cents"], abs=0.5), said
                # About ten reads a second, on one connection, whatever asked.
                before, began = len(counted.reads), time.monotonic()
                for _ in range(20):
                    await client.get("/tuner")
                    await asyncio.sleep(0.05)
                rate = (len(counted.reads) - before) / (time.monotonic() - began)
                assert 5 <= rate <= 15, rate
                assert counted.connects == 1, "one held connection, not one a read"

        asyncio.run(drive())
        live.close_controller(hand)
        agent._executor.shutdown(wait=True, cancel_futures=True)
    finally:
        stopped(proc)
    sharp = note_of(10 ** 2.2)
    assert sharp["note"] == "D#" and math.isclose(sharp["cents"], 32.3, abs_tol=0.1)
    said = ", ".join(f"{name}: {t * 1e3:.0f} ms" for name, t in timings)
    print(f"tuner on Sushi, tone changed to read through GET /tuner: {said}")
    warnings.warn(f"#58 tuner on a real Sushi (tone change to the agent's reading, polled at 10 Hz): {said}",
                  UserWarning)
