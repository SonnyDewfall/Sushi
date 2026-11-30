"""A blend served by the agent (#267): how long from a pedal's CC to both
sends' gain, and how fast a pedal the agent keeps up with.

The real agent (`agent.Agent`, its MIDI listener thread, its event loop, its
Sushi pool, `Live.at` and elkpy 1.3.0 over gRPC on localhost) serves a blend
compiled by the real compiler (`rigfile.compile_midi`), against
`standin_sushi.py` in a process of its own, which applies each set at the
next period boundary of a model clock and prints when. The pedal is a queue
the listener reads in place of ALSA's sequencer: what the probe writes into
it is what `AlsaPort.read` would have handed over.

    PYTHONPATH=tool/src python3 tool/spikes/blend_curve/probe.py --period 256 --json result.json

Phases, for each `--modes` (`together`: `Live.set_parameters`, both sets
sent back to back, confirmations polled every millisecond; `sequential`:
the fallback, `set_parameter` twice, each `live.set_live_parameter` with its
20 ms poll, which is what a volume's heel snap uses):

- `held`: `--single` CCs `--spacing` apart (shorter than the agent's
  `MIDI_PEDAL_LINGER`, so the connection is kept between them): from the CC
  written to each send's gain applied;
- `fresh`: `--fresh` CCs `--fresh-spacing` apart (longer than the linger, so
  each pays a new elkpy connection);
- `rates`: a sweep, heel to toe and back, at each of `--rates` CCs a second
  for `--seconds`: how many of the values were applied, how many pairs a
  second, how stale each applied value was (from its CC to its set), and how
  long after the last CC its value landed.

Not Sushi: what Sushi itself costs beyond the period model is not here, and
nor is the old cc_mapping path, which needs Sushi's own MIDI input. Every
process it starts (the stand-in) it stops by its handle. pytest never
collects this folder.
"""

from __future__ import annotations

import argparse
import asyncio
import bisect
import dataclasses
import json
import os
import queue
import shutil
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
SENDS = ("clean_send", "lead_send")
CC = 7
CHANNEL = 0


def compiled_blend() -> list[dict]:
    """The blend's `_midi_agent`, as the real compiler writes it."""
    from sushi_rig import rigfile

    rig = rigfile.parse_rig({
        "kind": "rig", "schema_version": 1, "name": "blend",
        "channels": [{"name": "clean", "input": "guitar-in", "width": "mono", "chain": []},
                     {"name": "lead", "input": "guitar-in", "width": "mono", "chain": [], "level": -6.0}],
        "master": {"output": "monitor-out", "chain": []},
        "midi": {"controller": "fbv", "controls": [{"control": "pedal", "blend": ["clean", "lead"]}]},
    })
    controller = {"port": "FBV", "channel": CHANNEL, "controls": {"pedal": ("cc", CC)},
                  "model": {"pedal": {"kind": "expression"}}}
    section, agent = rigfile.compile_midi(rig, controller)
    assert section == {} and len(agent) == 1, (section, agent)
    return agent


class QueuePort:
    """What `AlsaPort` hands the listener, from a queue the probe writes."""

    attached = True

    def __init__(self) -> None:
        self.inbox: queue.Queue = queue.Queue()

    def read(self, timeout: float):
        try:
            return self.inbox.get(timeout=timeout)
        except queue.Empty:
            return None

    def send(self, value: int) -> float:
        at = time.monotonic()
        self.inbox.put(bytes((0xB0 | CHANNEL, CC, value)))
        return at

    def close(self) -> None:
        pass


class Standin:
    """standin_sushi.py in a process of its own, its applied sets read off
    its stdout as `(time, processor, value)`."""

    def __init__(self, port: int, period: int, scratch: Path) -> None:
        self.applied: list[tuple[float, str, float]] = []
        self.changed = threading.Condition()
        self.proc = subprocess.Popen(
            [sys.executable, str(HERE / "standin_sushi.py"), "--port", str(port), "--period", str(period),
             *SENDS], cwd=scratch, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        first = self.proc.stdout.readline()
        while first.startswith("ELKPY:"):  # elkpy's own word on compiling the proto
            first = self.proc.stdout.readline()
        if not first.startswith("ready"):
            self.stop()
            raise SystemExit(f"the stand-in did not start: {first!r}")
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self) -> None:
        for line in self.proc.stdout:
            at, name, value = line.split()
            with self.changed:
                self.applied.append((float(at), name, float(value)))
                self.changed.notify_all()

    def mark(self) -> int:
        with self.changed:
            return len(self.applied)

    def since(self, mark: int) -> list[tuple[float, str, float]]:
        with self.changed:
            return list(self.applied[mark:])

    def wait_for(self, predicate, timeout: float) -> bool:
        deadline = time.monotonic() + timeout
        with self.changed:
            while not predicate():
                left = deadline - time.monotonic()
                if left <= 0:
                    return False
                self.changed.wait(left)
        return True

    def stop(self) -> None:
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait()


class Running:
    """The real agent, serving the compiled blend, its loop in a thread."""

    def __init__(self, address: str, raw: list[dict], together: bool, scratch: Path) -> None:
        from sushi_rig import midi_listener
        from sushi_rig.agent import Agent, Live, Switching

        self.port = QueuePort()
        bindings = midi_listener.parse_bindings(raw)
        plan = midi_listener.Plan("blend", feeds=(midi_listener.Feed("fbv", "FBV", bindings, True),))
        world = midi_listener.World(open_port=lambda name, link=None: self.port,
                                    plan=lambda described, root: plan, rigs=lambda root: [])
        live = Live.at(address)
        if not together:
            live = dataclasses.replace(live, set_parameters=None)
        described = {"running": True, "verdict": "running", "config_name": "blend", "rig": None}
        switching = Switching(compile=lambda *a: {}, read_config=lambda path: {}, write_config=lambda *a: "",
                              read_state=lambda: {}, write_state=lambda state: None, plugins=lambda *a: {})
        self.agent = Agent(describe=lambda: dict(described), live=live, midi=world, switching=switching,
                           root=Path(tempfile.mkdtemp(prefix="root-", dir=scratch)))
        self.loop = asyncio.new_event_loop()
        self.ready = threading.Event()
        self.done: asyncio.Event | None = None
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()
        if not self.ready.wait(10):
            raise SystemExit("the agent's listener did not start")

    def _run(self) -> None:
        asyncio.set_event_loop(self.loop)

        async def main() -> None:
            self.done = asyncio.Event()
            await self.agent.midi_adopt()
            while self.agent._midi["state"] != "listening":
                await asyncio.sleep(0.01)
            self.ready.set()
            await self.done.wait()
            await self.agent.midi_release()
            self.agent._executor.shutdown(wait=True, cancel_futures=True)

        self.loop.run_until_complete(main())

    def idle(self, timeout: float = 10.0) -> None:
        """Until the pedal's task has ended (its connection closed)."""
        deadline = time.monotonic() + timeout
        while self.agent._midi_snapping and time.monotonic() < deadline:
            time.sleep(0.01)

    def stop(self) -> None:
        self.loop.call_soon_threadsafe(self.done.set)
        self.thread.join(15)


def tables(raw: list[dict]) -> dict[str, list[float]]:
    """Each send's gain at each CC value, as float32 carries it."""
    import struct

    from sushi_rig import midi_listener

    (binding,) = midi_listener.parse_bindings(raw).controls

    def f32(x: float) -> float:
        return struct.unpack("f", struct.pack("f", x))[0]

    pairs = [binding.blend_at(v) for v in range(128)]
    return {SENDS[0]: [f32(p[0][1]) for p in pairs], SENDS[1]: [f32(p[1][1]) for p in pairs]}


def value_of(table: list[float], gain: float) -> int:
    return min(range(128), key=lambda v: abs(table[v] - gain))


def summary(values: list[float]) -> dict:
    if not values:
        return {"n": 0}
    ordered = sorted(values)
    return {"n": len(ordered), "min_ms": round(ordered[0] * 1e3, 3),
            "median_ms": round(statistics.median(ordered) * 1e3, 3),
            "p95_ms": round(ordered[min(len(ordered) - 1, int(0.95 * len(ordered)))] * 1e3, 3),
            "max_ms": round(ordered[-1] * 1e3, 3)}


def singles(running: Running, standin: Standin, table, count: int, spacing: float) -> dict:
    """`count` CCs `spacing` apart: from each CC to each send's gain."""
    heel, toe, order, missed = [], [], [], 0
    value = 0
    for index in range(count):
        value = (value + 37) % 128 or 1
        mark = standin.mark()
        sent = running.port.send(value)

        def both() -> bool:
            got = {name: value_of(table[name], v) for _, name, v in standin.applied[mark:]}
            return got.get(SENDS[0]) == value and got.get(SENDS[1]) == value

        if not standin.wait_for(both, 5.0):
            missed += 1
            continue
        landed = standin.since(mark)
        times = {}
        for at, name, gain in landed:
            if value_of(table[name], gain) == value:
                times.setdefault(name, at)
        heel.append(times[SENDS[0]] - sent)
        toe.append(times[SENDS[1]] - sent)
        order.append([name for _, name, _ in landed][:2])
        time.sleep(max(0.0, spacing - (time.monotonic() - sent)))
    return {"spacing_s": spacing, "heel_send": summary(heel), "toe_send": summary(toe),
            "both": summary([max(a, b) for a, b in zip(heel, toe)]),
            "gap_between_the_two": summary([b - a for a, b in zip(heel, toe)]),
            "heel_first_every_time": all(o == list(SENDS) for o in order), "missed": missed}


def sweep(running: Running, standin: Standin, table, rate: float, seconds: float) -> dict:
    """A heel-to-toe-and-back sweep at `rate` CCs a second for `seconds`."""
    sent: list[tuple[float, int]] = []
    mark = standin.mark()
    cpu = os.times()
    start = time.monotonic()
    index = 0
    while True:
        due = start + index / rate
        if due - start >= seconds:
            break
        now = time.monotonic()
        if due > now:
            time.sleep(due - now)
        step = index % 254
        value = step if step <= 127 else 254 - step
        sent.append((running.port.send(value), value))
        index += 1
    last_at, last_value = sent[-1]
    standin.wait_for(lambda: any(at > last_at and name == SENDS[1] and value_of(table[name], v) == last_value
                                 for at, name, v in standin.applied[mark:]), 5.0)
    running.idle()
    used = os.times()
    landed = [(at, name, value_of(table[name], v)) for at, name, v in standin.since(mark)]
    heel_sets = [(at, v) for at, name, v in landed if name == SENDS[0]]
    toe_sets = [(at, v) for at, name, v in landed if name == SENDS[1]]
    times = [at for at, _ in sent]
    stale = []
    for at, value in heel_sets:
        # The newest CC of that value sent before it landed.
        upto = bisect.bisect_right(times, at)
        for i in range(upto - 1, -1, -1):
            if sent[i][1] == value:
                stale.append(at - sent[i][0])
                break
    final = [at for at, v in toe_sets if at > last_at and v == last_value]
    wall = time.monotonic() - start
    return {"rate_hz": rate, "seconds": seconds, "ccs": len(sent), "pairs_set": min(len(heel_sets), len(toe_sets)),
            "pairs_per_s": round(min(len(heel_sets), len(toe_sets)) / seconds, 1),
            "share_of_ccs_set": round(min(len(heel_sets), len(toe_sets)) / len(sent), 3),
            "staleness": summary(stale),
            "last_cc_to_its_gain_ms": round((final[0] - last_at) * 1e3, 3) if final else None,
            "agent_cpu_pct": round(100 * ((used.user - cpu.user) + (used.system - cpu.system)) / wall, 1)}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--port", type=int, default=51099)
    parser.add_argument("--period", type=int, default=256, help="the stand-in's period, frames at 48 kHz; 0 at once")
    parser.add_argument("--modes", default="together,sequential")
    parser.add_argument("--single", type=int, default=100)
    parser.add_argument("--spacing", type=float, default=0.1)
    parser.add_argument("--fresh", type=int, default=15)
    parser.add_argument("--fresh-spacing", type=float, default=1.3)
    parser.add_argument("--rates", default="25,50,100,200,500,1000")
    parser.add_argument("--seconds", type=float, default=3.0)
    parser.add_argument("--json")
    parser.add_argument("--scratch", help="where the run's files go (a folder of its own is made in it); "
                                          "the system's temporary folder if left out")
    args = parser.parse_args()
    if args.json:
        args.json = os.path.abspath(args.json)

    from sushi_rig import agent as agent_module

    raw = compiled_blend()
    table = tables(raw)
    scratch = Path(tempfile.mkdtemp(prefix="blend-curve-", dir=args.scratch))
    # elkpy compiles its proto into the directory of the script it is run
    # from when that is first on the path (`grpc_gen`): into the scratch one.
    os.chdir(scratch)
    sys.path[0] = str(scratch)
    report = {"period_frames": args.period, "linger_s": agent_module.MIDI_PEDAL_LINGER, "binding": raw[0],
              "python": sys.version.split()[0], "cpus": os.cpu_count(), "modes": {}}
    standin = Standin(args.port, args.period, scratch)
    try:
        for mode in args.modes.split(","):
            running = Running(f"localhost:{args.port}", raw, together=(mode == "together"), scratch=scratch)
            try:
                # The first set opens the pedal's connection: a warm-up, not counted in `held`.
                found = {"first": singles(running, standin, table, 1, args.spacing)}
                found["held"] = singles(running, standin, table, args.single, args.spacing)
                running.idle()
                found["fresh"] = singles(running, standin, table, args.fresh, args.fresh_spacing)
                running.idle()
                found["rates"] = []
                for rate in (float(r) for r in args.rates.split(",")):
                    found["rates"].append(sweep(running, standin, table, rate, args.seconds))
                    print(f"{mode} {rate:g}/s: {found['rates'][-1]}", file=sys.stderr, flush=True)
                found["errors"] = running.agent._midi.get("last_error")
                report["modes"][mode] = found
            finally:
                running.stop()
    finally:
        standin.stop()
        shutil.rmtree(scratch, ignore_errors=True)
    text = json.dumps(report, indent=2)
    if args.json:
        Path(args.json).write_text(text + "\n")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
