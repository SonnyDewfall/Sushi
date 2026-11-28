"""Mute all on a real Sushi 1.3.0: the master's own mute, and the stems (#224).

Mute all mutes the master track itself (`rigfile.MASTER_MUTE`), and the
claim it rests on is Sushi's: a track's `mute` acts after the track's
plugins, so on the master it silences exactly what the monitors get, while
each channel's stem, its own track's output upstream of the master, plays on
for the takes. A channel's own mute (its send bypassed, #210) is another
switch, which Unmute must leave as it was. This runs the rig's own compiled
rig on a running Sushi and listens to all three outputs at once.

Starts a JACK server on its dummy driver, Sushi on it with `guitar_vocal`
compiled by the real compiler (`rig._compile_named_rig`, against
machines/example.yaml), and this process as a JACK client: a 220 Hz sine
into the guitar's input and a 330 Hz sine into the vocal's, and Sushi's six
outputs read back -- the master (bus 0, what the monitors get) and the two
stems (buses 1 and 2, what a take records, `transport.plan_stems`). Each
phase is changed over gRPC by the agent's own calls (`live.read_live_parameter`,
`agent.check_parameter`, `live.set_live_parameter`, `live.set_live_bypass`),
each on a connection of its own as the agent makes them, and measured for
`--hold` seconds after `--settle`: the level of each output, and in the
master how much of each channel's tone (its fundamental, correlated over
the block) is there.

Phases: playing; the vocal muted alone (its send bypassed); Mute all on;
Mute all off (the vocal must still be muted); the vocal unmuted. Then the
same rig started muted (`rigfile.muted_master`, what `up --muted` loads), and
Unmute.

    python3 tool/spikes/master_mute/probe.py --preload /tmp/seq.so --json result.json

Needs jackd (jackd2), elkpy, JACK-Client, numpy and the rig's plugins on
`--lv2-path`; where there is no /dev/snd/seq, Sushi on JACK needs the
tuner spike's `alsa_seq_standin.so` preloaded (tool/spikes/tuner/README.md).
README.md here says how it was run. Not a test: pytest never collects it.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import numpy as np

SR = 48000
GUITAR_HZ, VOCAL_HZ = 220.0, 330.0
LEVEL = 0.25  # -12 dBFS peak
OUTPUTS = {"master": (0, 1), "guitar": (2, 3), "vocal": (4, 5)}


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def dbfs(x: float) -> float:
    return round(20 * math.log10(max(x, 1e-12)), 1)


class Client:
    """A JACK client: two sines into Sushi, its six outputs read back."""

    def __init__(self):
        import jack

        self.client = jack.Client("mute-probe", no_start_server=True)
        self.outs = [self.client.outports.register(n) for n in ("guitar", "vocal")]
        self.ins = [self.client.inports.register(f"back_{i}") for i in range(6)]
        self.phase = [0.0, 0.0]
        self.lock = threading.Lock()
        self.recording: list[np.ndarray] | None = None
        self.xruns = 0
        self.client.set_process_callback(self._process)
        self.client.set_xrun_callback(lambda delay: setattr(self, "xruns", self.xruns + 1))

    def _process(self, frames: int) -> None:
        for i, hz in enumerate((GUITAR_HZ, VOCAL_HZ)):
            step = 2 * math.pi * hz / SR
            self.outs[i].get_array()[:] = LEVEL * np.sin(self.phase[i] + step * np.arange(frames))
            self.phase[i] = (self.phase[i] + step * frames) % (2 * math.pi)
        if self.recording is not None:
            block = np.stack([p.get_array().copy() for p in self.ins], axis=1)
            with self.lock:
                if self.recording is not None:
                    self.recording.append(block)

    def record(self, seconds: float) -> np.ndarray:
        with self.lock:
            self.recording = []
        time.sleep(seconds)
        with self.lock:
            blocks, self.recording = self.recording, None
        return np.concatenate(blocks) if blocks else np.zeros((0, 6))


def tone(x: np.ndarray, hz: float) -> float:
    """The amplitude of `hz` in `x`, by correlation with a sine and a cosine."""
    if len(x) == 0:
        return 0.0
    t = np.arange(len(x)) / SR
    return float(2 * math.hypot(np.dot(x, np.sin(2 * math.pi * hz * t)), np.dot(x, np.cos(2 * math.pi * hz * t))) / len(x))


def measure(rec: np.ndarray) -> dict:
    out = {}
    for name, (l, r) in OUTPUTS.items():
        both = rec[:, [l, r]]
        out[name] = {"rms_dbfs": dbfs(float(np.sqrt(np.mean(both ** 2)))) if len(both) else None,
                     "peak": round(float(np.max(np.abs(both))), 6) if len(both) else None}
    left = rec[:, 0]
    out["master"]["guitar_tone_dbfs"] = dbfs(tone(left, GUITAR_HZ))
    out["master"]["vocal_tone_dbfs"] = dbfs(tone(left, VOCAL_HZ))
    out["frames"] = len(rec)
    return out


class Rig:
    """jackd, Sushi on it and the client, each stopped by `close` by its own handle."""

    def __init__(self, sushi: str, lv2_path: str, tmp: Path, preload: str | None):
        self.sushi_path, self.lv2_path, self.tmp, self.preload = sushi, lv2_path, tmp, preload
        self.procs: list[subprocess.Popen] = []
        self.client: Client | None = None
        self.logs: list = []

    def start_jack(self) -> None:
        import jack

        log = (self.tmp / "jackd.log").open("wb")
        self.logs.append(log)
        self.jackd = subprocess.Popen(["jackd", "--no-realtime", "-d", "dummy", "-r", str(SR), "-p", "256"],
                                      stdout=log, stderr=subprocess.STDOUT)
        self.procs.append(self.jackd)
        deadline = time.monotonic() + 10
        while True:
            try:
                jack.Client("mute-probe-wait", no_start_server=True).close()
                return
            except jack.JackOpenError:
                if self.jackd.poll() is not None or time.monotonic() > deadline:
                    raise RuntimeError("jackd did not start")
                time.sleep(0.1)

    def start_sushi(self, config: dict, name: str) -> None:
        path = self.tmp / f"{name}.json"
        path.write_text(json.dumps(config))
        self.port = free_port()
        self.address = f"localhost:{self.port}"
        env = dict(os.environ, LV2_PATH=self.lv2_path)
        if self.preload:
            env["LD_PRELOAD"] = self.preload
        log = (self.tmp / f"sushi-{name}.log").open("wb")
        self.logs.append(log)
        self.sushi = subprocess.Popen(
            [self.sushi_path, "-j", "-c", str(path), f"--grpc-address={self.address}",
             "-L", str(self.tmp / f"sushi-{name}-elk.log")],
            stdout=log, stderr=subprocess.STDOUT, env=env)
        self.procs.append(self.sushi)
        deadline = time.monotonic() + 30
        while True:
            try:
                socket.create_connection(("127.0.0.1", self.port), timeout=0.5).close()
                break
            except OSError:
                if self.sushi.poll() is not None or time.monotonic() > deadline:
                    raise RuntimeError(f"Sushi did not start ({self.sushi.poll()}); see {log.name}")
                time.sleep(0.1)
        client = self.client = Client()
        client.client.activate()
        for i, out in enumerate(client.outs):
            client.client.connect(out, f"sushi:audio_input_{i}")
        for i, port in enumerate(client.ins):
            client.client.connect(f"sushi:audio_output_{i}", port)

    def stop_sushi(self) -> None:
        if self.client is not None:
            try:
                self.client.client.deactivate()
                self.client.client.close()
            except Exception:  # noqa: BLE001 -- going anyway
                pass
            self.client = None
        self._stop(self.sushi)

    @staticmethod
    def _stop(proc: subprocess.Popen) -> None:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(10)

    def close(self) -> None:
        if self.client is not None:
            self.stop_sushi()
        for proc in reversed(self.procs):
            self._stop(proc)
        for log in self.logs:
            log.close()


def master_mute(address: str) -> dict:
    """The master's mute as the agent reads it (`_mute_all`): its value and
    whether Sushi lists it as automatable."""
    from sushi_rig import live
    from sushi_rig.agent import check_parameter

    reading = live.read_live_parameter("master", "mute", address)
    return {"value": check_parameter(reading, "master", "mute"),
            "listed": (reading.get("parameters") or {}).get("mute")}


def set_mute(address: str, muted: bool) -> None:
    from sushi_rig import live

    live.set_live_parameter("master", "mute", 1.0 if muted else 0.0, address)


def set_send(address: str, send: str, bypassed: bool) -> None:
    from sushi_rig import live

    live.set_live_bypass(send, bypassed, address)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--sushi", default="./sushi")
    parser.add_argument("--lv2-path", default="plugins")
    parser.add_argument("--root", default=str(Path(__file__).resolve().parents[3]), help="the checkout whose rig is compiled")
    parser.add_argument("--rig", default="guitar_vocal")
    parser.add_argument("--preload")
    parser.add_argument("--settle", type=float, default=0.5)
    parser.add_argument("--hold", type=float, default=1.5)
    parser.add_argument("--json")
    parser.add_argument("--keep", action="store_true")
    args = parser.parse_args()

    from sushi_rig import rig as rig_module
    from sushi_rig.rigfile import muted_master

    root = Path(args.root).resolve()
    _, _, _, _, compiled = rig_module._compile_named_rig(args.rig, root, root / "machines" / "example.yaml")
    report: dict = {"rig": args.rig, "sushi": args.sushi, "phases": [], "started_muted": []}
    tmp = Path(tempfile.mkdtemp(prefix="mute-probe-"))
    rig = Rig(args.sushi, args.lv2_path, tmp, args.preload)

    def phase(into: list, name: str, change=None) -> None:
        if change is not None:
            change()
        time.sleep(args.settle)
        said = {"phase": name, **measure(rig.client.record(args.hold)), "master_mute": master_mute(rig.address)}
        into.append(said)
        print(json.dumps(said), flush=True)

    try:
        rig.start_jack()
        rig.start_sushi(compiled, "plain")
        a = rig.address
        phase(report["phases"], "playing")
        phase(report["phases"], "vocal muted alone (its send bypassed)", lambda: set_send(a, "vocal_send", True))
        phase(report["phases"], "Mute all on", lambda: set_mute(a, True))
        phase(report["phases"], "Mute all off", lambda: set_mute(a, False))
        phase(report["phases"], "vocal unmuted", lambda: set_send(a, "vocal_send", False))
        rig.stop_sushi()
        rig.start_sushi(muted_master(compiled), "muted")
        a = rig.address
        phase(report["started_muted"], "started muted (up --muted)")
        phase(report["started_muted"], "Unmute", lambda: set_mute(a, False))
        report["xruns"] = rig.client.xruns if rig.client else None
    except Exception as exc:  # noqa: BLE001 -- the report says it
        report["error"] = f"{type(exc).__name__}: {exc}"
        print(report["error"], file=sys.stderr)
    finally:
        rig.close()
        if args.keep:
            report["logs"] = str(tmp)
        else:
            for f in tmp.iterdir():
                f.unlink()
            tmp.rmdir()
    if args.json:
        Path(args.json).write_text(json.dumps(report, indent=1) + "\n")
    return 1 if "error" in report else 0


if __name__ == "__main__":
    sys.exit(main())
