# A blend served by the agent (#267): CC to gain, and the rate it keeps up with

How long the agent takes from a pedal's CC to both sends' gain, and how fast
a pedal it keeps up with, now that a blend is the agent's equal-power
crossfade and not two Sushi `cc_mappings`. Run 2026-11-30 in this session's
container (4 cores, Xeon at 2.1 GHz, Python 3.13), **not on a real Sushi**:
see [what was not measured](#what-was-not-measured), first.

## What was not measured

- **No real Sushi, and so no old path.** The issue asked for both paths on a
  real Sushi 1.3.0 in docker, as the master-mute and tuner spikes ran it.
  dockerd started here, and `ubuntu:24.04` pulled, but CI's image
  (`ci/Dockerfile`) was not on disk and needs the Sushi 1.3.0 AppImage from
  elk-audio/sushi's release, which this session was not allowed to fetch. So
  no Sushi ran (dockerd was stopped by its pid). The old cc_mapping path
  runs inside Sushi, from its MIDI input to the parameter, and cannot run
  without one: **its latency and rate are not measured here at all.** By its
  shape (no Python and no gRPC between the CC and the parameter) it should
  be the faster path; how much faster is a number for a real Sushi.
- **Sushi's own cost.** `standin_sushi.py` answers elkpy's calls in Python and
  applies each set at the next boundary of a model clock (`--period` frames
  at 48 kHz), then confirms it: a model of an audio thread taking its events
  at the start of each period, not Sushi. Its RPCs are slower than Sushi's
  C++ would be (about 1 ms each here, client and server both Python; the
  tuner spike read a held connection to the real Sushi in 0.5 ms).
- **ALSA.** The pedal is a queue the agent's listener thread reads in place
  of `AlsaPort`: the sequencer's own delivery is not in these numbers, and
  would be in both paths.
- **The rig and the ear.** Nothing here was heard.

## What was run

The real agent (`agent.Agent`: its listener thread, its loop, its Sushi
pool, `Live.at` and elkpy 1.3.0 over gRPC on localhost) serving the blend
the real compiler writes (`rigfile.compile_midi`: `clean` at 0 dB and `lead`
at -6 dB on the pedal's CC 7, the pedal given no `range`, so its travel is 0
to 127; a range moves only which gains each CC gives, not the path), against the stand-in in a process of its own.
Times are `time.monotonic()` (CLOCK_MONOTONIC) in both processes: from the
CC written into the listener's queue to the stand-in applying each send's
gain. Two ways of setting, each a run of its own agent:

- **together**, what the agent does: `Live.set_parameters`
  (`live.set_live_parameters`), the two sets sent back to back, the
  connection's ids looked up once, each confirmation polled every 1 ms;
- **sequential**, the fallback where the connection has no
  `set_parameters`: `set_parameter` twice, each `live.set_live_parameter`,
  which looks its ids up and polls for its confirmation every 20 ms, as a
  volume's heel snap does.

Phases: `held`, 100 CCs 0.1 s apart (inside the agent's
`MIDI_PEDAL_LINGER`, 1 s, so on one connection), after one warm-up (`first`,
the connection opened); `fresh`, 15 CCs 1.3 s apart (each on a new
connection); `rates`, a sweep heel to toe and back at 25 to 1000 CCs a
second for 3 s each. Three runs: the model period at 256 frames (the rig's
quantum, 5.33 ms) twice, and at 0 (sets applied at once: the agent's own
cost alone).

## What it found

### Latency, CC to both gains (ms: median, p95, max)

| | period 256, run a | period 256, run b | period 0 |
|---|---|---|---|
| together, held connection | 6.7, 9.3, 14.0 | 6.1, 8.5, 9.8 | **3.1, 4.8, 7.4** |
| together, new connection | 15.9, 34.5, 34.5 | 14.8, 21.3, 21.3 | 12.0, 15.0, 15.0 |
| together, the first set of all | 54.7 | 70.6 | 59.3 |
| sequential, held | 30.5, 34.0, 40.4 | 31.0, 34.1, 36.5 | 27.8, 29.2, 31.7 |
| sequential, new connection | 35.8, 41.5, 41.5 | 35.9, 38.5, 38.5 | 33.3, 53.7, 53.7 |

- **Together, the two sends land 0.2 ms apart** at period 256 (median: the
  same model period, every time), 0.8 to 1.2 ms at period 0. Sequential, the
  toe's lands 21 to 24 ms after the heel's: its first set's 20 ms
  confirmation poll stands between them.
- **The heel channel's send is always first**, in every one of the 696 CCs
  timed (`heel_first_every_time`).
- **A new connection costs about 9 ms** (fresh against held), and the first
  of all, which also imports and compiles elkpy's modules, 55 to 70 ms:
  why the agent keeps the connection `MIDI_PEDAL_LINGER` after the pedal's
  last value.
- At period 0 the agent's own path, listener to loop to pool to two gRPC
  sets, is about 2 ms for the first send and 3 ms for both.

### Sustained rate (together)

| CCs a second | pairs set a second, period 256 (a; b) | staleness median, max (ms) | last CC to its gain (ms) | the agent's CPU | period 0: pairs a second |
|---|---|---|---|---|---|
| 25 | 25; 25 | 5.4, 13.6 | 8.2 | 5.5% | 25 |
| 50 | 50; 50 | 4.7, 12.9 | 3.7 | 8.8% | 50 |
| 100 | 100; 100 | 3.9, 14.0 | 5.4 | 16% | 100 |
| 200 | 183; 184 | 6.4, 13.4 | 5.2 | 27% | 199 |
| 500 | 185; 184 | 5.0, 11.1 | 5.8 | 32% | 313 |
| 1000 | 185; 185 | 4.8, 10.8 | 10.9 | 37% | 323 |

(Staleness: from the newest CC of a value to that value's set landing.
Columns from run a but the pairs; run b within a millisecond or two.)

- **Every value is set up to 100 CCs a second**; past that the agent sets
  about 185 pairs a second at period 256, one a model period, since each
  pair waits for its confirmation and a set is confirmed at the period
  after it lands. At period 0, about 320 a second, the agent's own ceiling
  here.
- **No backlog at any rate.** The values that come while a pair is being set
  are not queued: the next pair is the latest value, so what lands is never
  more than one pair behind the pedal (staleness at most 17 ms in either
  run), and the last CC's value lands 4 to 11 ms after it, at 1000 CCs a
  second as at 25.
- **Sequential keeps 21 to 25 pairs a second whatever the rate**, the 20 ms
  poll's ceiling, with the last CC's value landing 33 to 78 ms late: the
  reason a blend sets its two sends together.
- The agent's CPU, the whole process (listener, loop, pool, elkpy's
  threads), rises with the rate of pairs: 16% of a core at 100 a second,
  37% flat out. An FBV's pedal swept heel to toe in half a second sends
  about 250.

### With the read-back (after CI's real Sushi, `results/period-256-readback.json`)

CI's rig container then ran the blend on a real Sushi 1.3.0
(`tests/test_blend_sushi.py`): read straight after `set_live_parameters`
returned, the heel's send still had its old gain and the toe's its new one.
The call returned before Sushi held its sets (`live.py`'s `_wait` returns at
once on an answer that is no async response, and reads back only when a
notice is late), and both landed between the two reads. It now reads each
set back until Sushi holds it, sending one not held once more. Run again,
together, period 256: CC to both gains 6.5 ms median (p95 8.7, max 11.2) on
a held connection and 15.2 on a new one, the sends 0.2 ms apart, heel first
every time; the gains land when they did, and the read-back costs the rate
behind them: every value up to 100 CCs a second, about 145 pairs a second
past that (185 before), staleness at most 16 ms, the last CC's value 5 to
17 ms after it. The stand-in confirms each set only once it holds it, so it
never needed the read-back: these numbers say what it costs, not that it
works, which is the CI test's.

## Against the old mapping

Not measured (above). What can be said, by its shape and not by a
measurement: the old path set both sends inside Sushi, with no process
between, so it should be faster than anything here; the agent's path adds, on these numbers, about 3 ms
(median; 7 at most) on a held connection and 12 on a new one, plus a
period's wait that both paths share, and sets the two sends within one
period of each other. Whether that is felt on a fade is for the rig.

## Running it

```bash
PYTHONPATH=tool/src python3 tool/spikes/blend_curve/probe.py --period 256 \
    --json tool/spikes/blend_curve/results/period-256-a.json
```

It needs elkpy, grpcio and aiohttp (`pip install -e "tool[live,agent]"`).
`--period` is the stand-in's model period (0: at once), `--modes`
(`together,sequential`), `--single` and `--spacing` the held phase, `--fresh`
and `--fresh-spacing` the new-connection phase, `--rates` and `--seconds`
the sweeps, `--scratch` where its files go (elkpy compiles its proto into a
folder of its own there, removed after). About two minutes. It stops the
stand-in, the one process it starts, by its handle. `results/` holds the
three runs quoted. pytest never collects this folder.

To measure the old path, run Sushi 1.3.0 as tool/spikes/master_mute/ does,
with a sequencer stand-in that feeds Sushi's MIDI input from a pipe (the
tuner spike's `alsa_seq_standin.c` gives it none), and time a CC to the
send's gain read back on a held connection: not written.
