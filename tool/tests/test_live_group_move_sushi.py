"""A playing channel moved between recording groups on a real Sushi (#400):
what the master and each group hear while `live.move_live_sends` carries out
the `move_group` step `rigfile.diff` plans.

Sushi 1.3.0 runs on a dummy JACK server (jackd2), as the probe of #421 runs
it (test_live_add_sushi.py on that branch, whose harness this follows), with
a rig the real compiler makes: groups `a` and `b`; channel `moves` on input
0 in group `a`, channel `stays` on input 1 in group `b`; the master on
outputs 0 and 1 (its limiter, mda Limiter, included), group `a`'s stem on 2
and 3, group `b`'s on 4 and 5. This process is a JACK client beside it,
playing noise into inputs 0 and 1 (a fixed seed each) and recording outputs
0 to 5, every frame.

Then, on one gRPC connection, `moves` is moved ten times, `a` to `b` and
back, each move the one step `rigfile.diff` plans between the two compiled
rigs, made by `live.move_live_sends` (bypass, the ramp left to run out,
point, un-bypass), and held for `HOLD_S` before the next.

What it measures, on the recording, against the channels as fitted before
the first move:

- **The group the channel leaves and the one it reaches:** the channel is
  exactly in the one it leaves before the move and exactly absent after;
  absent from the one it reaches before and exactly in it after, at the same
  lag and gain (both groups sit between the channels and the master, so no
  chunk is gained or lost). `stays` is exactly in group `b` throughout.
- **No click:** across each move, the channel's level in either stem and in
  the master (2 ms windows) never steps more than `MAX_STEP` from one window
  to the next. Sushi's 10 ms bypass ramp moves about 0.2 a window.
- **The master's gap:** the master hears every group, so the channel goes out
  of it with the ramp out and comes back with the ramp in. How long it is
  under half its level is said for every move, in a warning CI's log
  carries; asserted only to be under `MAX_GAP_S`, since it is the gRPC calls'
  time, not Sushi's audio.
- **No xrun**, and Sushi still running.

Freewheel, paced, as #421's probe: each cycle waits for every client, and
this client holds each cycle to the clock, so the calls land in the audio
when they would.

Where: CI's rig container (Sushi, plugins/, jackd, the sequencer stand-in
ci/Dockerfile builds from tool/spikes/tuner/alsa_seq_standin.c), or a
checkout with those. Not shown: the rig itself (PipeWire, the iD14, the
laptop's CPU, realtime scheduling).
"""

from __future__ import annotations

import copy
import json
import os
import shutil
import signal
import socket
import subprocess
import threading
import time
import warnings
from pathlib import Path

import pytest

from sushi_rig.paths import checkout_root

np = pytest.importorskip("numpy")

ROOT = checkout_root()
SUSHI = ROOT / "sushi"
PLUGINS = ROOT / "plugins"
JACKD = shutil.which("jackd")
SEQUENCER = Path("/dev/snd/seq")
STANDIN = Path(os.environ.get("SUSHI_RIG_SEQ_STANDIN", "/opt/alsa-seq-standin/alsa_seq_standin.so"))

SR = 48000
PERIOD = 256
CHUNK = 64
MOVES = 10            # a to b and back, five times each way
HOLD_S = 0.6          # between moves
BASELINE_S = 1.5      # before the first, to fit both channels
RECORD_S = 40.0
LEVEL = 0.05          # the noise's RMS, -26 dBFS: two channels stay well under the limiter
WINDOW = 96           # 2 ms
MAX_STEP = 0.35       # as #421's probe: a 10 ms ramp is about 0.2 a window, a cut 0.5 or more
MARGIN = 3 * PERIOD   # output frames that may still carry a change made just before
SETTLE = int(0.03 * SR)
MAX_LAG = 4 * PERIOD
EXACT = 1e-4          # float rounding, relative to the stem's peak
MAX_GAP_S = 1.0       # the master's gap, said always, held only to this

needs_rig_on_jack = pytest.mark.skipif(
    not (SUSHI.exists() and (PLUGINS / "mda.lv2").is_dir() and JACKD
         and (SEQUENCER.exists() or STANDIN.is_file())),
    reason="needs ./sushi, mda's plugins in plugins/, jackd, and /dev/snd/seq or the sequencer "
           "stand-in (ci/Dockerfile has them all)",
)

RIG = {
    "kind": "rig", "schema_version": 1, "name": "moving",
    "recording": {"groups": ["a", "b"]},
    "channels": [
        {"name": "moves", "input": "in-1", "width": "mono", "group": "a", "chain": []},
        {"name": "stays", "input": "in-2", "width": "mono", "group": "b", "chain": []},
    ],
    "master": {"output": "monitor-out", "chain": []},
}


def config_with(group: str) -> dict:
    """The compiled rig with `moves` in `group`."""
    from sushi_rig import rigfile

    raw = copy.deepcopy(RIG)
    raw["channels"][0]["group"] = group
    rig = rigfile.parse_rig(raw)
    return rigfile.emit_compiled(rig, *rigfile.compile_rig(rig))


# --------------------------------------------------------------------------- #
# The measurements, pure
# --------------------------------------------------------------------------- #

def shifted(x, lag: int):
    x = np.asarray(x, dtype=np.float64)
    out = np.zeros_like(x)
    if lag < len(x):
        out[lag:] = x[:len(x) - lag]
    return out


def fit(reference, recorded, max_lag: int) -> tuple[int, float]:
    """`(lag, gain)` with `recorded[t]` nearest `gain * reference[t - lag]`,
    every lag from 0 to `max_lag` tried (#421's probe's fit)."""
    ref = np.asarray(reference, dtype=np.float64)
    rec = np.asarray(recorded, dtype=np.float64)[max_lag:]
    m = len(rec)
    size = 1 << (len(ref) + m).bit_length()
    corr = np.fft.irfft(np.fft.rfft(ref, size) * np.conj(np.fft.rfft(rec, size)), size)
    starts = max_lag - np.arange(max_lag + 1)
    dots = corr[starts]
    run = np.concatenate([[0.0], np.cumsum(ref * ref)])
    power = run[starts + m] - run[starts]
    with np.errstate(divide="ignore", invalid="ignore"):
        left = np.where(power > 0, float(np.dot(rec, rec)) - dots * dots / power, np.inf)
    lag = int(np.argmin(left))
    gain = float(dots[lag] / power[lag]) if power[lag] > 0 else 0.0
    if abs(gain) < 1e-6:
        raise ValueError("nothing of the reference is in the recording")
    return lag, gain


def envelope(heard, source, start: int, stop: int, width: int = WINDOW):
    """The gain, window by window, at which `source` is in `heard`."""
    n = max(0, (stop - start) // width)
    a = np.asarray(heard[start:start + n * width], dtype=np.float64).reshape(n, width)
    s = np.asarray(source[start:start + n * width], dtype=np.float64).reshape(n, width)
    power = (s * s).sum(axis=1)
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(power > 1e-9 * width, (a * s).sum(axis=1) / power, np.nan)


def largest_step(gains) -> float:
    g = np.asarray(gains, dtype=np.float64)
    g = g[~np.isnan(g)]
    return float(np.max(np.abs(np.diff(g)))) if len(g) >= 2 else float("nan")


def gap_s(gains, width: int = WINDOW) -> float:
    """How long the gain is under one half, in seconds."""
    g = np.asarray(gains, dtype=np.float64)
    return float(np.sum(g < 0.5)) * width / SR


def worst(residual, start: int, stop: int) -> float:
    part = np.abs(np.asarray(residual)[start:stop])
    return float(part.max()) if len(part) else 0.0


def analyse(columns: dict, moves: list[dict], baseline_end: int, xruns: list[int]) -> tuple[list[str], str]:
    """The problems the recording shows, and the numbers. Each of `moves`
    has `from` and `to` ("a" or "b") and the frames `start` and `end` the
    move's call began and returned at."""
    in0, in1 = columns["in0"], columns["in1"]
    stems = {"a": columns["a_l"], "b": columns["b_l"]}
    master = columns["master_l"]
    fitted = slice(int(0.25 * SR), baseline_end)
    d_g, g_g = fit(in0[fitted], stems["a"][fitted], MAX_LAG)
    d_s, g_s = fit(in1[fitted], stems["b"][fitted], MAX_LAG)
    # The master hears both: each one's lag fitted alone, then both gains
    # together, since either one's is off by the other's noise alone.
    d_m0, _ = fit(in0[fitted], master[fitted], MAX_LAG)
    d_m1, _ = fit(in1[fitted], master[fitted], MAX_LAG)
    both = np.stack([shifted(in0, d_m0)[fitted], shifted(in1, d_m1)[fitted]], axis=1)
    (g_m0, g_m1), *_ = np.linalg.lstsq(both, master[fitted], rcond=None)
    moving = g_g * shifted(in0, d_g)              # the channel as a group hears it
    parts = {"a": stems["a"], "b": stems["b"] - g_s * shifted(in1, d_s)}
    in_master = g_m0 * shifted(in0, d_m0)
    master_part = master - g_m1 * shifted(in1, d_m1)
    tol = EXACT * float(np.max(np.abs(moving[fitted])))
    tol_m = EXACT * float(np.max(np.abs(master[fitted])))

    problems: list[str] = []
    if xruns:
        problems.append(f"{len(xruns)} xrun(s), at frames {xruns[:10]}")
    rows = []
    quiet_from = baseline_end
    for index, move in enumerate(moves):
        where = f"move {index + 1} ({move['from']} to {move['to']})"
        settled = move["end"] + SETTLE + MARGIN
        until = moves[index + 1]["start"] if index + 1 < len(moves) else move["stop"]
        span = (move["start"] - 4 * WINDOW, settled + 4 * WINDOW)
        # Before: in the group it leaves, exactly, and not in the other.
        for group, want in ((move["from"], moving), (move["to"], 0.0)):
            off = worst(parts[group] - want, quiet_from, move["start"])
            if off > tol:
                problems.append(f"{where}: group {group} before the move is {off:.2e} off "
                                f"{'the channel' if want is moving else 'silence'}")
        # After: the other way round, at the same lag and gain.
        for group, want in ((move["from"], 0.0), (move["to"], moving)):
            off = worst(parts[group] - want, settled, until)
            if off > tol:
                problems.append(f"{where}: group {group} after the move is {off:.2e} off "
                                f"{'the channel' if want is moving else 'silence'}")
        master_off = worst(master_part - in_master, settled, until)
        if master_off > tol_m:
            problems.append(f"{where}: the master after the move is {master_off:.2e} off the channel as before")
        out = largest_step(envelope(parts[move["from"]], moving, *span))
        into = largest_step(envelope(parts[move["to"]], moving, *span))
        heard = envelope(master_part, in_master, *span)
        step_m = largest_step(heard)
        gap = gap_s(heard)
        for what, step in ((f"out of group {move['from']}", out), (f"into group {move['to']}", into),
                           ("in the master", step_m)):
            if not step < MAX_STEP:
                problems.append(f"{where}: a click {what}: the channel's gain stepped {step:.2f} in 2 ms")
        if not gap < MAX_GAP_S:
            problems.append(f"{where}: the master was without the channel for {gap * 1000:.0f} ms")
        rows.append(f"{where}: took {move['took'] * 1000:.0f} ms; the master without it {gap * 1000:.0f} ms "
                    f"(lowest {np.nanmin(heard):.2f}); steps out {out:.2f}, in {into:.2f}, master {step_m:.2f}")
        quiet_from = settled
    summary = (f"live group move on JACK ({PERIOD}-frame period): input 0 to a group {d_g} frames at "
               f"{g_g:.4f}, to the master {d_m0} at {g_m0:.4f}; input 1 to group b {d_s} at {g_s:.4f}; "
               f"xruns {len(xruns)}; {len(master) / SR:.1f} s recorded\n  " + "\n  ".join(rows))
    return problems, summary


def _simulated(*, cut: bool = False, late_after: int = 0, moves: int = 4):
    """A recording as a clean run makes one: each move ramps the channel out
    of one group over 10 ms and, 60 ms later, into the other (or cuts)."""
    rng = np.random.default_rng(3)
    n = int((BASELINE_S + moves * 1.0 + 0.5) * SR)
    in0, in1 = LEVEL * rng.standard_normal(n), LEVEL * rng.standard_normal(n)
    gains = {"a": np.ones(n), "b": np.zeros(n)}
    plan, at, where = [], int(BASELINE_S * SR), "a"
    for _ in range(moves):
        to = "b" if where == "a" else "a"
        ramp = 1 if cut else 480
        down, up = at + PERIOD, at + PERIOD + int(0.06 * SR)
        gains[where][down:down + ramp] = np.linspace(1.0, 0.0, ramp, endpoint=False) if ramp > 1 else 0.0
        gains[where][down + ramp:] = 0.0
        gains[to][up:up + ramp] = np.linspace(0.0, 1.0, ramp, endpoint=False) if ramp > 1 else 1.0
        gains[to][up + ramp:] = 1.0
        end = at + int(0.07 * SR)
        plan.append({"from": where, "to": to, "start": at, "end": end, "took": 0.07, "stop": n})
        at, where = end + int(0.9 * SR), to
    src = shifted(in0, PERIOD)
    a = src * gains["a"]
    b = shifted(src * gains["b"], late_after) + shifted(in1, PERIOD)
    columns = {"in0": in0, "in1": in1, "a_l": a, "b_l": b, "master_l": a + b}
    return columns, plan, int(BASELINE_S * SR)


def test_the_analysis_passes_a_clean_run_and_reads_the_masters_gap():
    columns, plan, baseline_end = _simulated()
    problems, summary = analyse(columns, plan, baseline_end, [])
    assert problems == [], problems
    assert "the master without it 60 ms" in summary or "the master without it 62 ms" in summary, summary


@pytest.mark.parametrize("change, said", [
    ({"cut": True}, "a click out of group a"),
    ({"cut": True}, "a click into group b"),
    ({"late_after": CHUNK}, "group b after the move is"),
])
def test_the_analysis_names_what_is_wrong(change, said):
    columns, plan, baseline_end = _simulated(**change)
    problems, _ = analyse(columns, plan, baseline_end, [])
    assert any(said in p for p in problems), problems


def test_the_rigs_are_one_move_apart():
    from sushi_rig import rigfile

    there = rigfile.diff(config_with("a"), config_with("b"))
    back = rigfile.diff(config_with("b"), config_with("a"))
    assert [s.as_dict() for s in there.steps] == [
        {"op": "move_group", "track": "moves", "sends": ["moves_send"], "destination": "group_b_return"}]
    assert [s.as_dict() for s in back.steps] == [
        {"op": "move_group", "track": "moves", "sends": ["moves_send"], "destination": "group_a_return"}]
    outputs = {t["name"]: t["outputs"] for t in config_with("a")["tracks"]}
    assert outputs == {"moves": [], "stays": [],
                       "group_a": [{"engine_bus": 1, "track_bus": 0}], "group_b": [{"engine_bus": 2, "track_bus": 0}],
                       "master": [{"engine_bus": 0, "track_bus": 0}]}


# --------------------------------------------------------------------------- #
# The rig on JACK
# --------------------------------------------------------------------------- #

class Recorder:
    """Noise into Sushi's inputs 0 and 1; its outputs 0, 1 (the master), 2, 3
    (group a) and 4, 5 (group b) recorded, with the noise as played."""

    COLUMNS = ("in0", "in1", "master_l", "master_r", "a_l", "a_r", "b_l", "b_r")

    def __init__(self, server: str):
        import jack

        self.client = jack.Client("live-group-move", servername=server, no_start_server=True)
        self.outs = [self.client.outports.register(n) for n in ("in0", "in1")]
        self.ins = [self.client.inports.register(n) for n in self.COLUMNS[2:]]
        rng = np.random.default_rng(400)
        self.noise = (LEVEL * rng.standard_normal((2, 1 << 20))).astype(np.float32)
        self.data = np.zeros((int(RECORD_S * SR), len(self.COLUMNS)), dtype=np.float32)
        self.played = self.n = self.stopped_at = 0
        self.recording = self.full = self.freewheeling = False
        self.xruns: list[int] = []
        self.started = threading.Event()
        self.t0 = 0.0
        self.client.set_process_callback(self._process)
        self.client.set_xrun_callback(self._xrun)
        self.client.set_freewheel_callback(self._freewheel)

    def _xrun(self, delayed_usecs: float) -> None:
        if self.freewheeling:
            self.xruns.append(self.n)

    def _freewheel(self, starting: bool) -> None:
        self.freewheeling = starting
        if starting:
            self.started.set()

    def pace(self) -> None:
        self.started.clear()
        self.client.set_freewheel(True)
        assert self.started.wait(10), "the JACK server never entered freewheel"
        self.t0 = time.monotonic() - self.played / SR

    def _process(self, frames: int) -> None:
        size = self.noise.shape[1]
        idx = (self.played % size + np.arange(frames)) % size
        for i, port in enumerate(self.outs):
            port.get_array()[:] = self.noise[i, idx]
        self.played += frames
        if self.freewheeling:
            ahead = self.t0 + self.played / SR - time.monotonic()
            if ahead > 0:
                time.sleep(ahead)
        if not self.recording:
            return
        if self.n + frames > len(self.data):
            self.full = True
            return
        row = self.data[self.n:self.n + frames]
        row[:, 0], row[:, 1] = self.noise[0, idx], self.noise[1, idx]
        for i, port in enumerate(self.ins):
            row[:, 2 + i] = port.get_array()
        self.n += frames

    def now(self) -> int:
        return self.n

    def stop(self) -> int:
        self.recording = False
        last, deadline = -1, time.monotonic() + 10
        while self.n != last:
            assert time.monotonic() < deadline, "the recording would not stop"
            last = self.n
            time.sleep(4 * PERIOD / SR)
        self.stopped_at = last
        return last

    def column(self, name: str):
        return self.data[:self.stopped_at, self.COLUMNS.index(name)].astype(np.float64)


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _stop(proc: subprocess.Popen) -> str:
    """By the process group this module started it in (its own pid)."""
    if proc.poll() is not None:
        return ""
    os.killpg(proc.pid, signal.SIGTERM)
    try:
        proc.wait(10)
        return ""
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid, signal.SIGKILL)
        proc.wait(10)
        return "ignored SIGTERM and was killed"


@pytest.fixture
def rig_on_jack(tmp_path):
    """jackd on its dummy driver, Sushi on it with `moves` in group a, and the
    recorder linked to both; each stopped by its own handle."""
    import jack

    from sushi_rig.verify import sushi_env

    server = f"group-move-{os.getpid()}"
    procs: list[subprocess.Popen] = []
    recorder = None
    logs = {"jackd": tmp_path / "jackd.log", "sushi": tmp_path / "sushi.log", "elk": tmp_path / "sushi-elk.log"}
    said: list[str] = []
    try:
        with open(logs["jackd"], "wb") as log:
            jackd = subprocess.Popen([JACKD, "--no-realtime", "-n", server, "-d", "dummy", "-r", str(SR),
                                      "-p", str(PERIOD)], stdout=log, stderr=subprocess.STDOUT,
                                     start_new_session=True)
        procs.append(jackd)
        deadline = time.monotonic() + 15
        while True:
            assert jackd.poll() is None, f"jackd exited: {logs['jackd'].read_text()[-2000:]}"
            try:
                jack.Client("group-move-wait", servername=server, no_start_server=True).close()
                break
            except jack.JackError:
                assert time.monotonic() < deadline, "jackd never answered"
                time.sleep(0.1)
        config = tmp_path / "rig.json"
        config.write_text(json.dumps(config_with("a")))
        port = _free_port()
        address = f"localhost:{port}"
        env = sushi_env(ROOT)
        if not SEQUENCER.exists():
            env["LD_PRELOAD"] = str(STANDIN)
        with open(logs["sushi"], "wb") as log:
            sushi = subprocess.Popen(
                [str(SUSHI), "-j", f"--server-name={server}", "-c", str(config),
                 f"--grpc-address={address}", "-L", str(logs["elk"])],
                cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        procs.append(sushi)
        deadline = time.monotonic() + 30
        while True:
            try:
                socket.create_connection(("127.0.0.1", port), timeout=0.5).close()
                break
            except OSError:
                if sushi.poll() is not None or time.monotonic() > deadline:
                    raise AssertionError(
                        f"Sushi on JACK did not start (exit {sushi.poll()}): "
                        f"{logs['sushi'].read_text(errors='replace')[-1500:]}")
                time.sleep(0.1)
        recorder = Recorder(server)
        recorder.client.activate()
        for i, out in enumerate(recorder.outs):
            recorder.client.connect(out, f"sushi:audio_input_{i}")
        for i, into in enumerate(recorder.ins):
            recorder.client.connect(f"sushi:audio_output_{i}", into)
        recorder.pace()
        time.sleep(0.5)
        recorder.recording = True
        yield address, recorder, sushi
    finally:
        if recorder is not None:
            recorder.recording = False
            try:
                recorder.client.set_freewheel(False)
                recorder.client.deactivate()
                recorder.client.close()
            except Exception:  # noqa: BLE001 -- stopping anyway
                pass
        for proc in reversed(procs):
            how = _stop(proc)
            if how:
                said.append(f"{proc.args[0]} {how}")
    assert not said, "; ".join(said)


@needs_rig_on_jack
@pytest.mark.slow
def test_a_playing_channel_moves_between_groups_without_a_click_ten_times(rig_on_jack):
    pytest.importorskip("elkpy")
    pytest.importorskip("jack")
    from sushi_rig import live, rigfile
    from sushi_rig.agent import connect_quietly

    address, recorder, sushi = rig_on_jack
    configs = {group: config_with(group) for group in ("a", "b")}
    time.sleep(BASELINE_S)
    baseline_end = recorder.now()
    moves, where = [], "a"
    c = connect_quietly(address)
    try:
        time.sleep(0.5)  # elkpy's notice subscription up (#190's README)
        for _ in range(MOVES):
            to = "b" if where == "a" else "a"
            (step,) = rigfile.diff(configs[where], configs[to]).steps
            start, t0 = recorder.now(), time.monotonic()
            live.move_live_sends(step.args["sends"], step.args["destination"], controller=c)
            took, end = time.monotonic() - t0, recorder.now()
            moves.append({"from": where, "to": to, "start": start, "end": end, "took": took})
            time.sleep(HOLD_S)
            where = to
        held = live.read_rig(address, c)
    finally:
        live.close_controller(c)
    stop = recorder.stop()
    for move in moves:
        move["stop"] = stop
    alive = sushi.poll() is None

    assert not recorder.full, f"the recording ran out at {RECORD_S} s: raise RECORD_S"
    assert (held["processors"]["moves_send"].get("properties") or {}).get("destination_name") == \
        rigfile.group_return(where)
    problems, summary = analyse({name: recorder.column(name) for name in Recorder.COLUMNS},
                                moves, baseline_end, recorder.xruns)
    if not alive:
        problems.insert(0, f"Sushi exited ({sushi.returncode})")
    warnings.warn(summary)
    assert not problems, "\n".join(problems) + "\n\n" + summary
