"""A channel added to a running Sushi on JACK, and muted again (#400, ADR-0002
option C1): the probe the ADR asks for before live add is built.

Sushi 1.3.0 runs on a dummy JACK server (jackd2, from ci/Dockerfile), as the
rig runs it on PipeWire's JACK, with a rig in the compiler's shape: one
channel, `stays`, on input 0, its stem on outputs 2 and 3 and its send into
the master's return, and the master on outputs 0 and 1. This process is a
JACK client beside it, playing noise into inputs 0 and 1 (a fixed seed each)
and recording outputs 0 to 3, every frame, for the whole run.

Then, on one gRPC connection, as the agent would make the calls (`live.py`'s
helpers, each read back until Sushi holds it), twenty times over:

1. CreateTrack `live_N`, two channels: after the master, since a track made
   live is appended (the ADR's reading of the source).
2. Its source: a plain channel takes input 1 on both its channels
   (ConnectInputChannelToTrack) and mda Overdrive; a synth channel, every
   other one, takes mda JX10 (#407's synth) and a keyboard connection on MIDI
   input 0 (ConnectKbdInputToTrack), and a note held over gRPC.
3. Its send, created, pointed at the master's return while the track is
   silent, then bypassed, and the bypass ramp left to run out before the
   source is connected (the order matters: see `_add_channel`), so nothing
   of it is heard yet; then un-bypassed, Sushi's 10 ms ramp in.
4. Heard for half a second, then removed as the ADR proposes: its send
   bypassed at once (the ramp out), the track left in place until a restart.

What it measures, on the recording:

- **The channel already playing is untouched throughout:** its stem is
  input 0, at the gain and delay fitted before the first add, to within
  float rounding, for every frame of the run. A dropout, a click or an xrun
  on it is a frame that is not.
- **The master the same:** with the stem's part taken out (as fitted before
  the first add), what is left is the new channel alone: nothing before its
  send is un-bypassed, nothing after it is bypassed again.
- **No click in or out:** across each ramp, the level of what the new
  channel adds (2 ms windows) never jumps by half its own level from one
  window to the next. A step cut does; a 10 ms ramp moves about a fifth.
- **How late the new channel is:** the plain channel's lag from input 1 to
  the master, against the playing channel's from input 0 to the master. The
  ADR expects one 64-sample chunk (1.3 ms), as a track after the master's is
  read by the master's return a chunk later.
- **No xrun** reported while the server freewheels.

**Freewheel, paced.** The dummy jackd runs without realtime scheduling, and
on a loaded machine a client misses its cycle, which would show here as a
dropout that is the runner's, not Sushi's (#212's amp test met it). So the
run is in JACK's freewheel mode, where each cycle waits for every client,
and this client holds each cycle to the clock, so the gRPC calls land in
the audio at the times they would. What is measured is what a graph change
does to the audio, not whether a CI runner keeps time; whether the laptop
does is for Sonny to run on his rig.

The numbers go into a warning, which CI's log shows: the delays, each ramp's
largest step, how long each add took.

Where: CI's rig container only, which has Sushi, plugins/, jackd and the
sequencer stand-in. Sushi's JACK frontend opens ALSA's sequencer for MIDI
and will not start without `/dev/snd/seq`, which the container has not, so
the stand-in (tool/spikes/tuner/alsa_seq_standin.c, built by ci/Dockerfile)
is preloaded into Sushi alone: it answers the sequencer's calls and never
delivers an event. So the keyboard connection is made and read back, but no
MIDI byte crosses it; the note reaches JX10 by gRPC (the keyboard
controller). What MIDI from the pickup does is the rig's to show.

Not shown here: the rig (PipeWire, the iD14, the laptop's CPU, realtime
scheduling), and taking a track out with `delete_track`, which is never done
while the sound plays (#190).
"""

from __future__ import annotations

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
# Where ci/Dockerfile builds it; elsewhere, SUSHI_RIG_SEQ_STANDIN names a build.
STANDIN = Path(os.environ.get("SUSHI_RIG_SEQ_STANDIN", "/opt/alsa-seq-standin/alsa_seq_standin.so"))

SR = 48000
PERIOD = 256          # the JACK period, as the rig's quantum
CHUNK = 64            # Sushi's own block inside it (AUDIO_CHUNK_SIZE)
OVERDRIVE = "http://drobilla.net/plugins/mda/Overdrive"
JX10 = "http://drobilla.net/plugins/mda/JX10"
NOTE = 81             # A5, 880 Hz: about two periods in a 2 ms window
CYCLES = 20           # adds and removes: even ones plain, odd ones JX10
HOLD_S = 0.5          # how long each added channel is heard
AFTER_S = 0.25        # and how long after its send is bypassed
BASELINE_S = 1.5      # recorded before the first add, to fit the playing channel
RECORD_S = 90.0       # room for the whole run
LEVEL = 0.1           # the noise's RMS, -20 dBFS

# 2 ms: long enough for a level, short enough that a 10 ms ramp spans five.
WINDOW = 96
# The largest change of the send's gain allowed between two neighbouring
# windows. Sushi's bypass ramp is linear over 10 ms, about 0.2 a window; a cut
# is 0.5 or more, wherever in a window it falls (half a window each side).
MAX_STEP = 0.35
# Output frames that may still carry a change made just before: three JACK
# periods, then 30 ms for the ramp and its last chunk.
MARGIN = 3 * PERIOD
SETTLE = int(0.03 * SR)
# Time for a send's 10 ms bypass ramp to run out, with a chunk to spare.
RAMP_OUT_S = 0.03
# The most frames any path here is searched for: four JACK periods.
MAX_LAG = 4 * PERIOD
# What "untouched" means for a sample: float rounding, not a dropout.
EXACT = 1e-4

needs_rig_on_jack = pytest.mark.skipif(
    not (SUSHI.exists() and (PLUGINS / "mda.lv2").is_dir() and JACKD
         and (SEQUENCER.exists() or STANDIN.is_file())),
    reason="needs ./sushi, mda's plugins in plugins/, jackd, and /dev/snd/seq or the sequencer "
           "stand-in (ci/Dockerfile has them all)",
)


# --------------------------------------------------------------------------- #
# The measurements, pure: tested below on signals whose answer is known
# --------------------------------------------------------------------------- #

def shifted(x, lag: int):
    """`x` delayed by `lag` frames on the same timeline, zeros before."""
    x = np.asarray(x, dtype=np.float64)
    out = np.zeros_like(x)
    if lag < len(x):
        out[lag:] = x[:len(x) - lag]
    return out


def fit(reference, recorded, max_lag: int) -> tuple[int, float]:
    """`(lag, gain)` such that `recorded[t]` is `gain * reference[t - lag]`
    with the least left over, for a lag from 0 to `max_lag`. Every lag is
    tried: a synth's note is near-periodic, and correlation alone can pick a
    period's worth off. Both signals are on one timeline; the first `max_lag`
    frames of `recorded` are not counted."""
    ref = np.asarray(reference, dtype=np.float64)
    rec = np.asarray(recorded, dtype=np.float64)[max_lag:]
    m = len(rec)
    if m < max_lag or len(ref) != m + max_lag:
        raise ValueError("needs two signals of one length, longer than twice the lags searched")
    # For each lag, the window of `ref` lined up with `rec` is
    # ref[max_lag - lag : max_lag - lag + m]: its dot with `rec` for every
    # lag at once by FFT, and its power from a running sum.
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


def first_off(residual, tolerance: float, start: int = 0, stop: int | None = None) -> int | None:
    """The first frame of `residual[start:stop]` beyond `tolerance`, or None."""
    over = np.flatnonzero(np.abs(np.asarray(residual)[start:stop]) > tolerance)
    return None if len(over) == 0 else int(over[0]) + start


def envelope(heard, source, start: int, stop: int, width: int = WINDOW):
    """The gain, window by window over `[start, stop)`, at which `source`
    (already on the timeline of `heard`) is in `heard`: least squares in each
    window, so it reads the send's gain whatever the signal is. A window in
    which `source` is silent reads NaN."""
    n = max(0, (stop - start) // width)
    a = np.asarray(heard[start:start + n * width], dtype=np.float64).reshape(n, width)
    s = np.asarray(source[start:start + n * width], dtype=np.float64).reshape(n, width)
    power = (s * s).sum(axis=1)
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(power > 1e-9 * width, (a * s).sum(axis=1) / power, np.nan)


def largest_step(gains) -> float:
    """The largest change of gain between two neighbouring windows: about
    0.2 across Sushi's 10 ms ramp in 2 ms windows, 0.5 or more at a cut."""
    g = np.asarray(gains, dtype=np.float64)
    g = g[~np.isnan(g)]
    return float(np.max(np.abs(np.diff(g)))) if len(g) >= 2 else float("nan")


def test_shifted_and_first_off_line_up():
    x = np.arange(1.0, 11.0)
    assert list(shifted(x, 3)) == [0, 0, 0, 1, 2, 3, 4, 5, 6, 7]
    assert list(shifted(x, 0)) == list(x)
    assert not shifted(x, 20).any()
    r = np.zeros(100)
    assert first_off(r, 1e-6) is None
    r[60] = 1.0
    assert first_off(r, 1e-6) == 60
    assert first_off(r, 1e-6, start=61) is None
    assert first_off(r, 1e-6, stop=60) is None


def test_fit_finds_the_lag_and_gain():
    rng = np.random.default_rng(2)
    ref = rng.standard_normal(SR // 2)
    assert fit(ref, 0.5 * shifted(ref, 320), 1024) == (320, pytest.approx(0.5))
    assert fit(ref, shifted(ref, 64), 1024) == (64, pytest.approx(1.0))
    note = np.sign(np.sin(2 * np.pi * 880 * np.arange(SR // 2) / SR)) * (1 + 0.01 * ref)
    assert fit(note, shifted(note, 64), 1024) == (64, pytest.approx(1.0))
    assert fit(note, shifted(note, 0), 1024) == (0, pytest.approx(1.0))
    with pytest.raises(ValueError):
        fit(ref, np.zeros_like(ref), 1024)


def _sent(source, gains_per_sample):
    return source * gains_per_sample


def test_the_envelope_reads_a_ten_ms_ramp_as_no_step_and_a_cut_as_one():
    rng = np.random.default_rng(1)
    for source in (LEVEL * rng.standard_normal(SR),                                  # noise
                   0.3 * np.sign(np.sin(2 * np.pi * 880 * np.arange(SR) / SR))):     # a square, as a synth
        ramp = np.ones(SR)
        ramp[SR // 2:SR // 2 + 480] = np.linspace(1.0, 0.0, 480)   # Sushi's: linear, 10 ms
        ramp[SR // 2 + 480:] = 0.0
        g = envelope(_sent(source, ramp), source, SR // 4, 3 * SR // 4)
        assert largest_step(g) < MAX_STEP
        assert g[0] == pytest.approx(1.0) and g[-1] == pytest.approx(0.0, abs=1e-12)
        for at in (SR // 2, SR // 2 + WINDOW // 2, SR // 2 + WINDOW // 3):  # on a window's edge, and inside one
            cut = np.ones(SR)
            cut[at:] = 0.0
            assert largest_step(envelope(_sent(source, cut), source, SR // 4, 3 * SR // 4)) > MAX_STEP
        held = envelope(_sent(source, 0.7 * np.ones(SR)), source, 0, SR)
        assert largest_step(held) < 1e-9 and held[0] == pytest.approx(0.7)
    assert np.isnan(envelope(np.ones(SR), np.zeros(SR), 0, SR)).all()
    assert np.isnan(largest_step([np.nan, 1.0]))


def analyse(columns: dict, cycles: list[dict], baseline_end: int, xruns: list[int]) -> tuple[list[str], str]:
    """What the recording shows: the problems found, and a summary of the
    numbers. `columns` is `Recorder.COLUMNS`, each a frame-for-frame array;
    `cycles` the frame at which each step of each add was made."""
    in0, in1 = columns["in0"], columns["in1"]
    stem, master, new = columns["stem_l"], columns["master_l"], columns["new_l"]

    # The playing channel, fitted before the first add: input 0 to its stem,
    # and its stem to the master.
    fitted = slice(int(0.25 * SR), baseline_end)
    d_stem, g_stem = fit(in0[fitted], stem[fitted], MAX_LAG)
    lag_m, g_master = fit(stem[fitted], master[fitted], MAX_LAG)
    tol = EXACT * float(np.max(np.abs(stem[fitted])))
    stem_off = first_off(stem - g_stem * shifted(in0, d_stem), tol, start=d_stem + PERIOD)
    added_part = master - g_master * shifted(stem, lag_m)

    problems: list[str] = []
    if stem_off is not None:
        problems.append(f"the playing channel's stem left input 0 at frame {stem_off} "
                        f"({stem_off / SR:.3f} s): a dropout or click on it")
    if xruns:
        problems.append(f"{len(xruns)} xrun(s), at frames {xruns[:10]}")
    lates, rows = [], []
    quiet_from = baseline_end
    for cyc in cycles:
        kind = "JX10" if cyc["synth"] else "plain"
        where = f"{cyc['name']} ({kind})"
        steady = slice(cyc["on"] + SETTLE + MARGIN, cyc["off_call"])
        late = g_send = d_new = None
        try:
            lag_new, g_send = fit(new[steady], added_part[steady], MAX_LAG)
            late = lag_new - lag_m
        except ValueError as exc:
            problems.append(f"{where}: not found in the master once its send was un-bypassed ({exc})")
        if late is not None:
            lates.append(late)
            source = shifted(new, lag_new)
            rise = largest_step(envelope(added_part, source, cyc["armed"], steady.start))
            fall = largest_step(envelope(added_part, source, steady.stop, cyc["off"] + SETTLE + MARGIN))
            if not cyc["synth"]:
                d_new, _ = fit(in1[steady], new[steady], MAX_LAG)
            residual = added_part - g_send * source
            off_in_steady = first_off(residual, EXACT * float(np.max(np.abs(new[steady]))),
                                      start=steady.start, stop=steady.stop)
            rows.append(f"{cyc['name']} {kind}: {late} samples later than the playing channel, send gain "
                        f"{g_send:.4f}, step in {rise:.2f}, step out {fall:.2f}"
                        + (f", input 1 to its stem {d_new} frames" if d_new is not None else "")
                        + f"; took {cyc['took']}")
            if late != CHUNK:
                problems.append(f"{where}: {late} samples later than the playing channel in the master, "
                                f"not one chunk ({CHUNK})")
            if not abs(g_send - 1.0) < 0.01:
                problems.append(f"{where}: in the master at gain {g_send:.4f}, not unity")
            if not rise < MAX_STEP:
                problems.append(f"{where}: a click coming in: the send's gain stepped {rise:.2f} in 2 ms")
            if not fall < MAX_STEP:
                problems.append(f"{where}: a click going out: the send's gain stepped {fall:.2f} in 2 ms")
            if off_in_steady is not None:
                problems.append(f"{where}: the master left its stem at frame {off_in_steady} while it played")
            if d_new is not None and d_new != d_stem:
                problems.append(f"{where}: input 1 to its stem is {d_new} frames, the playing channel's {d_stem}")
        quiet_before = first_off(added_part, tol, start=quiet_from, stop=cyc["armed"])
        quiet_after = first_off(added_part, tol, start=cyc["off"] + SETTLE + MARGIN, stop=cyc["quiet_end"])
        if quiet_before is not None:
            problems.append(f"{where}: heard in the master at frame {quiet_before}, before its send was un-bypassed")
        if quiet_after is not None:
            problems.append(f"{where}: still in the master at frame {quiet_after}, after its send was bypassed")
        quiet_from = cyc["off"] + SETTLE + MARGIN

    summary = (f"live-add probe on JACK ({PERIOD}-frame period, {CHUNK}-frame chunk): "
               f"input 0 to stem {d_stem} frames at gain {g_stem:.6f}, stem to master {lag_m} at "
               f"{g_master:.6f}; added channels late by {sorted(set(lates))} samples; "
               f"xruns {len(xruns)}; {len(master) / SR:.1f} s recorded\n  " + "\n  ".join(rows))
    return problems, summary


def _simulated_run(*, cut: bool = False, late: int = CHUNK, dropout_at: int | None = None,
                   heard_early: bool = False, cycles: int = 4):
    """A recording as the probe expects Sushi on JACK to make one: the
    playing channel a period behind input 0, each added channel a chunk
    behind its stem in the master, faded in and out over 10 ms (or cut)."""
    rng = np.random.default_rng(7)
    lag_io = PERIOD
    n = int((BASELINE_S + cycles * 1.0 + 0.5) * SR)
    in0 = LEVEL * rng.standard_normal(n)
    in1 = LEVEL * rng.standard_normal(n)
    stem = shifted(in0, lag_io)
    new = np.zeros(n)
    master = stem.copy()
    baseline_end = int(BASELINE_S * SR)
    plan = []
    at = baseline_end
    for index in range(cycles):
        start, armed = at, at + int(0.05 * SR)
        on, off_call = armed + 2 * PERIOD, armed + 2 * PERIOD + int(HOLD_S * SR)
        off, quiet_end = off_call + 2 * PERIOD, off_call + 2 * PERIOD + int(AFTER_S * SR)
        synth = index % 2 == 1
        span = slice(start, quiet_end)
        if synth:
            t = np.arange(quiet_end - start)
            new[span] = 0.2 * np.sign(np.sin(2 * np.pi * 880 * t / SR + 0.3))
        else:
            new[span] = np.tanh(3 * shifted(in1, lag_io)[span])
        gain = np.zeros(n)
        up, down = on + PERIOD + 17, off + PERIOD + 5      # in the middle of a period, as Sushi's chunk is
        ramp = 1 if cut else 480
        gain[up:up + ramp] = np.linspace(0.0, 1.0, ramp, endpoint=False) if ramp > 1 else 1.0
        gain[up + ramp:down] = 1.0
        gain[down:down + ramp] = np.linspace(1.0, 0.0, ramp, endpoint=False) if ramp > 1 else 0.0
        if heard_early and index == 2:
            gain[armed - 200:armed - 100] = 0.5
        master += shifted(new * gain, late)
        plan.append({"name": f"live_{index}", "synth": synth, "start": start, "armed": armed, "on": on,
                     "off_call": off_call, "off": off, "quiet_end": quiet_end, "took": {}})
        at = quiet_end + int(0.05 * SR)
        new[quiet_end:] = 0.0  # the stem taken off outputs 4 and 5
    if dropout_at is not None:
        stem[dropout_at:dropout_at + CHUNK] = 0.0
        master[dropout_at:dropout_at + CHUNK] = 0.0
    columns = {"in0": in0, "in1": in1, "master_l": master, "master_r": master, "stem_l": stem,
               "stem_r": stem, "new_l": new, "new_r": new}
    return columns, plan, baseline_end


def test_the_analysis_passes_a_clean_run_and_reads_its_numbers():
    columns, plan, baseline_end = _simulated_run()
    problems, summary = analyse(columns, plan, baseline_end, [])
    assert problems == [], problems
    assert f"input 0 to stem {PERIOD} frames" in summary and "stem to master 0" in summary
    assert f"late by [{CHUNK}] samples" in summary
    assert f"input 1 to its stem {PERIOD} frames" in summary


@pytest.mark.parametrize("change, said", [
    ({"cut": True}, "a click coming in"),
    ({"cut": True}, "a click going out"),
    ({"late": 0}, "0 samples later than the playing channel in the master, not one chunk"),
    ({"late": PERIOD}, f"{PERIOD} samples later"),
    ({"dropout_at": int((BASELINE_S + 1.3) * SR)}, "the playing channel's stem left input 0"),
    ({"heard_early": True}, "live_2 (plain): heard in the master"),
])
def test_the_analysis_names_what_is_wrong(change, said):
    columns, plan, baseline_end = _simulated_run(**change)
    problems, _ = analyse(columns, plan, baseline_end, [])
    assert any(said in p for p in problems), problems


def test_the_analysis_counts_an_xrun_as_a_problem():
    columns, plan, baseline_end = _simulated_run(cycles=1)
    problems, _ = analyse(columns, plan, baseline_end, [12345])
    assert problems == ["1 xrun(s), at frames [12345]"]


# --------------------------------------------------------------------------- #
# The rig on JACK
# --------------------------------------------------------------------------- #

def rig_config() -> dict:
    """The rig: `stays` on input 0 (mono into both sides, as the compiler
    feeds a mono channel), its stem on outputs 2 and 3, its send into the
    master's return; the master on outputs 0 and 1. Named as the compiler
    names them; internal plugins only."""
    from sushi_rig import rigfile

    stays = {"name": "stays", "channels": 2,
             "inputs": [{"engine_channel": 0, "track_channel": 0}, {"engine_channel": 0, "track_channel": 1}],
             "outputs": [{"engine_bus": rigfile.MASTER_BUS + 1, "track_bus": 0}],
             "plugins": [{"uid": rigfile.SEND_UID, "name": "stays" + rigfile.SEND_SUFFIX, "type": "internal"}]}
    master = {"name": rigfile.MASTER, "channels": 2, "inputs": [],
              "outputs": [{"engine_bus": rigfile.MASTER_BUS, "track_bus": 0}],
              "plugins": [{"uid": rigfile.RETURN_UID, "name": rigfile.RETURN, "type": "internal"}]}
    return {"host_config": {"samplerate": SR}, "tracks": [stays, master],
            "initial_state": [{"processor": "stays" + rigfile.SEND_SUFFIX,
                               "properties": {"destination_name": rigfile.RETURN}}]}


class Recorder:
    """The JACK client: noise into Sushi's inputs 0 and 1, Sushi's outputs
    0 to 5 recorded (the master, the playing channel's stem, the added
    channel's stem), and the noise as played, frame for frame."""

    COLUMNS = ("in0", "in1", "master_l", "master_r", "stem_l", "stem_r", "new_l", "new_r")

    def __init__(self, server: str):
        import jack

        self.client = jack.Client("live-add-probe", servername=server, no_start_server=True)
        self.outs = [self.client.outports.register(n) for n in ("in0", "in1")]
        self.ins = [self.client.inports.register(n) for n in self.COLUMNS[2:]]
        rng = np.random.default_rng(400)
        self.noise = (LEVEL * rng.standard_normal((2, 1 << 20))).astype(np.float32)
        self.data = np.zeros((int(RECORD_S * SR), len(self.COLUMNS)), dtype=np.float32)
        self.played = 0       # frames played since activation
        self.n = 0            # frames recorded
        self.recording = False
        self.full = False
        self.stopped_at = 0
        self.xruns: list[int] = []   # the frame at each xrun told while freewheeling
        self.freewheeling = False
        self.started = threading.Event()
        self.t0 = 0.0
        self.client.set_process_callback(self._process)
        self.client.set_xrun_callback(self._xrun)
        self.client.set_freewheel_callback(self._freewheel)

    # Both on the client's one notification thread, in the server's order.
    def _xrun(self, delayed_usecs: float) -> None:
        if self.freewheeling:
            self.xruns.append(self.n)

    def _freewheel(self, starting: bool) -> None:
        self.freewheeling = starting
        if starting:
            self.started.set()

    def pace(self) -> None:
        """Freewheel, held to the clock by this client: each cycle waits
        until its time has come, and the server waits for every client, so
        no cycle can be missed however loaded the machine."""
        self.started.clear()
        self.client.set_freewheel(True)
        assert self.started.wait(10), "the JACK server never entered freewheel"
        self.t0 = time.monotonic() - self.played / SR

    def _process(self, frames: int) -> None:
        size = self.noise.shape[1]
        at = self.played % size
        idx = (at + np.arange(frames)) % size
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
        row[:, 0] = self.noise[0, idx]
        row[:, 1] = self.noise[1, idx]
        for i, port in enumerate(self.ins):
            row[:, 2 + i] = port.get_array()
        self.n += frames

    def now(self) -> int:
        return self.n

    def stop(self) -> int:
        """Recording stopped, and the frames recorded once no cycle is still
        writing: a cycle that began before `recording` went false may be
        mid-way (the first runs under load read columns a period apart)."""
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
    """By the group this module started it in (its own pid). A Sushi stuck
    in a graph change ignores SIGTERM (#190), so it is killed after 10 s."""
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
    """jackd on its dummy driver, Sushi on it with `rig_config`, and the
    recorder linked to both; each stopped by its own handle."""
    import jack

    from sushi_rig.verify import sushi_env

    server = f"live-add-{os.getpid()}"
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
                jack.Client("live-add-wait", servername=server, no_start_server=True).close()
                break
            except jack.JackError:
                assert time.monotonic() < deadline, "jackd never answered"
                time.sleep(0.1)

        config = tmp_path / "rig.json"
        config.write_text(json.dumps(rig_config()))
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
                        f"Sushi on JACK did not start (exit {sushi.poll()}); /dev/snd/seq "
                        f"{'exists' if SEQUENCER.exists() else 'absent, stand-in preloaded'}; "
                        f"its output: {logs['sushi'].read_text(errors='replace')[-1500:]}; its log: "
                        f"{logs['elk'].read_text(errors='replace')[-1500:] if logs['elk'].exists() else 'none'}")
                time.sleep(0.1)

        recorder = Recorder(server)
        recorder.client.activate()
        for i, out in enumerate(recorder.outs):
            recorder.client.connect(out, f"sushi:audio_input_{i}")
        for i, into in enumerate(recorder.ins):
            recorder.client.connect(f"sushi:audio_output_{i}", into)
        recorder.pace()
        time.sleep(0.5)  # links made, the graph settled
        recorder.recording = True
        yield address, recorder, sushi, logs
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


def _add_channel(c, live, rigfile, index: int) -> dict:
    """Channel `live_<index>` added as option C1 would add it: its stem on
    outputs 4 and 5, its send left bypassed and pointed at the master's
    return. Returns its names and how long each step took."""
    from elkpy import sushi_info_types as info

    name = f"live_{index}"
    synth = index % 2 == 1
    send = name + rigfile.SEND_SUFFIX
    took: dict[str, float] = {}

    def step(what: str, fn) -> None:
        t0 = time.monotonic()
        fn()
        took[what] = round(time.monotonic() - t0, 3)

    def routed(read, track: int, track_channel: int, engine_channel: int) -> bool:
        return any(a.track_channel == track_channel and a.engine_channel == engine_channel for a in read(track))

    step("CreateTrack", lambda: live._wait(
        c.audio_graph.create_track(name, 2), strict=True,
        applied=lambda: name in [t.name for t in c.audio_graph.get_all_tracks()]))
    track = c.audio_graph.get_track_id(name)
    if synth:
        step("JX10", lambda: live.add_live_processor(f"{name}_synth", JX10, track, 0, True, controller=c))
        step("ConnectKbdInputToTrack", lambda: live._wait(
            c.midi_controller.connect_kbd_input_to_track(track, 0, 0, False), strict=True,
            applied=lambda: any(k.track == track for k in c.midi_controller.get_all_kbd_input_connections())))
    else:
        step("Overdrive", lambda: live.add_live_processor(f"{name}_drive", OVERDRIVE, track, 0, True,
                                                          controller=c))
    step("send", lambda: live._wait(
        c.audio_graph.create_processor_on_track(
            name=send, uid=rigfile.SEND_UID, path="", processor_type=info.PluginType.INTERNAL,
            track_id=track, before_processor=0, add_to_back=True),
        strict=True, applied=lambda: live._on_track(c, track, name=send)))
    send_id = c.audio_graph.get_processor_id(send)
    prop = next(p.id for p in c.parameters.get_processor_properties(send_id) if p.name == "destination_name")
    # The order matters, and the first runs on Sushi 1.3.0 (24 Dec) showed
    # why: a send is created playing, and its bypass ramp only moves while it
    # has a destination (send_plugin.cpp: `should_process() && _destination`).
    # Bypassed before it was pointed, it stayed half-way, and once pointed
    # it played 10 ms of its source into the master, fading, before anyone
    # un-bypassed it: about 447 frames at -11 to -14 dBFS, every plain channel.
    # So: point it at the master while the track is silent, bypass it, let
    # the ramp run out on silence, and only then connect the source.
    step("send to the master", lambda: live._wait(
        c.parameters.set_property_value(send_id, prop, rigfile.RETURN), strict=True,
        applied=lambda: c.parameters.get_property_value(send_id, prop) == rigfile.RETURN))
    step("send bypassed", lambda: live.set_live_bypass(send, True, controller=c))
    time.sleep(RAMP_OUT_S)
    if not synth:
        for ch in (0, 1):
            step(f"ConnectInputChannelToTrack {ch}", lambda ch=ch: live._wait(
                c.audio_routing.connect_input_channel_to_track(track, ch, 1), strict=True,
                applied=lambda: routed(c.audio_routing.get_input_connections_for_track, track, ch, 1)))
    for ch in (0, 1):
        step(f"ConnectOutputChannelFromTrack {ch}", lambda ch=ch: live._wait(
            c.audio_routing.connect_output_channel_from_track(track, ch, 4 + ch), strict=True,
            applied=lambda: routed(c.audio_routing.get_output_connections_for_track, track, ch, 4 + ch)))
    if synth:
        c.keyboard.send_note_on(track, 0, NOTE, 0.8)
    return {"name": name, "synth": synth, "send": send, "track": track, "took": took}


def _stem_off(c, live, track: int) -> None:
    """The removed channel's stem taken off outputs 4 and 5, so the next one
    has them to itself. Not ramped; the master is what is measured."""
    for ch in (0, 1):
        live._wait(c.audio_routing.disconnect_output(track, ch, 4 + ch), strict=True,
                   applied=lambda ch=ch: not any(a.track_channel == ch
                                                 for a in c.audio_routing.get_output_connections_for_track(track)))


@needs_rig_on_jack
@pytest.mark.slow
def test_a_channel_added_live_is_clean_and_a_chunk_late_twenty_times(rig_on_jack):
    pytest.importorskip("elkpy")
    pytest.importorskip("jack")
    from sushi_rig import live, rigfile
    from sushi_rig.agent import connect_quietly

    address, recorder, sushi, logs = rig_on_jack
    time.sleep(BASELINE_S)
    baseline_end = recorder.now()
    cycles = []
    c = connect_quietly(address)
    try:
        time.sleep(0.5)  # elkpy's notice subscription up (#190's README)
        for index in range(CYCLES):
            start = recorder.now()
            added = _add_channel(c, live, rigfile, index)
            armed = recorder.now()
            t0 = time.monotonic()
            live.set_live_bypass(added["send"], False, controller=c)
            added["took"]["send un-bypassed"] = round(time.monotonic() - t0, 3)
            on = recorder.now()
            time.sleep(HOLD_S)
            off_call = recorder.now()
            t0 = time.monotonic()
            live.set_live_bypass(added["send"], True, controller=c)
            added["took"]["send bypassed (removed)"] = round(time.monotonic() - t0, 3)
            off = recorder.now()
            time.sleep(AFTER_S)
            quiet_end = recorder.now()
            if added["synth"]:
                c.keyboard.send_note_off(added["track"], 0, NOTE, 0.0)
            _stem_off(c, live, added["track"])
            cycles.append({**added, "start": start, "armed": armed, "on": on, "off_call": off_call,
                           "off": off, "quiet_end": quiet_end})
        time.sleep(0.3)
    finally:
        live.close_controller(c)
    recorder.stop()
    alive = sushi.poll() is None

    assert not recorder.full, f"the recording ran out at {RECORD_S} s: raise RECORD_S"
    problems, summary = analyse({name: recorder.column(name) for name in Recorder.COLUMNS},
                                cycles, baseline_end, recorder.xruns)
    if not alive:
        problems.insert(0, f"Sushi exited ({sushi.returncode})")
    warnings.warn(summary)
    assert not problems, "\n".join(problems) + "\n\n" + summary
