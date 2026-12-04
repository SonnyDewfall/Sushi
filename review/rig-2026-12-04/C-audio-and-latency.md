# C: the audio path, its latency, and what could be cut

Review of `origin/master` of SonnyDewfall/Sushi, read-only. Run in a private
worktree and a private PipeWire 1.x in the container, with the real Sushi 1.3.0
binary and the rig's own LV2 bundles. Nothing in the repo, the machine files
or the iD14 routing was changed. The owner's procedure is next to this report,
in `C-latency-procedure.md`.

Labels used throughout:
- **measured**: run here, numbers below.
- **read**: taken from the code or a RESULTS file, with the path given.
- **hypothesis**: reasoned, not run. Each one says what would settle it.

Frames are at 48 kHz, so 48 frames is 1 ms. Q is the graph quantum, which the
rig sets to 256 (`rig.py:79`).

---

## 0. The short version

- **Sushi adds no latency of its own, and neither does the amp.** An empty rig
  measured exactly one quantum port-to-port, and that quantum is the
  measurement loop's own cycle break (measured). Carla/NAM runs in the same
  cycle (MANIFEST.md:489-493, issue #50).
- **The real round trip is device buffering plus converters.** That is about
  2 x Q, plus PipeWire's ALSA headroom in each direction, plus the iD14's
  converters and USB.
  - Predicted at Q=256: about 840 frames, roughly 17.5 ms (hypothesis).
  - The repo's "≈21 ms" (MANIFEST.md:484) is computed, not measured, as
    issue #50 says.
  - The procedure measures it.
- **Plugins add almost nothing, with one exception.** Most add 0 to 2 ms (all
  measured).
  - **The exception is Rubber Band `livemono`**, the octave voice in
    electric-octave and string-machine. It arrives about 62 to 65 ms after the
    dry signal (measured by onset), because Sushi does not compensate latency
    and the octave channel runs parallel to an undelayed dry channel.
- **The biggest audio gain available is Q=128.**
  - Predicted to save about 5.3 ms, more if PipeWire's headroom shrinks with it
    (hypothesis).
  - The code comment arguing against it cites a 512-frame headroom
    (`rig.py:76-78`). MANIFEST.md:483 and the pw-dump fixture both show 128
    now, so the argument is stale.
- **Start and switch times are almost all fixed waits.**
  - qpwgraph's unconditional 1.5 s settle runs before Sushi is even spawned.
  - The link check then sleeps 1.0 s between polls.
  - Sushi itself loads a full rig in 25 to 50 ms (measured here).
- **rtlat's 0.17 ms is a bug in rtlat, not a fact about the iD14.** It plays
  only the first period of its 2048-frame chirp. Against a known delay it
  reads 46 frames short at period 256 and garbage at 128 (measured).

---

## 1. The path, hop by hop

This is the real machine file (`machines/sonny-dewfall-XPS-9320.yaml`) with an
amp rig such as electric-clean. The sources are the machine file, the
`compile_rig` output, `amp.amp_patchbay`, `rig.plan_children`, and
`tool/tests/fixtures/pw-dump-rig.json`, which is a dump of the owner's graph.

| # | Hop | Buffering it adds | Conversion | In the RT graph? | Removable or mergeable? |
|---|---|---|---|---|---|
| H0 | Guitar into iD14 Input 1 (DI), then the ADC | converter group delay (part of the "converters + USB" term) | analogue to 24-bit | hardware | no |
| H1 | USB isochronous capture, `snd-usb-audio` | URB packets, about 1 ms scale (hypothesis); `lowlatency` module parameter decides it | none | kernel | no. The device sits behind two hubs, at `3-1.2.1` (RESULTS-loopback: "opened 2708:0002 at 3-1.2.1"). See C4 |
| H2 | ALSA capture ring `hw:1`, 10 ch, S32_LE | period-size 128, period-num 256, headroom 128 (fixture `api.alsa.*`); PipeWire reads with a timer, Q frames per cycle | none (`hw`, no plug) | IRQ/timer side | the settings are PipeWire's defaults; the repo sets none of them (grep). See C5 |
| H3 | PipeWire capture node `alsa_input...multichannel-input`, the **graph driver** (`priority.driver` 2100 vs 1109) | about 1 Q on the input side, plus headroom (hypothesis on exact placement) | S32 to F32, deinterleave (audioconvert); no resampling (allowed rates are 48000 only) | yes, the data thread | no |
| H4 | pipewire-jack (libjack): `capture_AUX0` to `NAM:Input` | **0**: same cycle | none | yes | n/a |
| H5 | Carla (`carla -n`), NAM model, `NAM:Output` to `sushi:audio_input_0` (and `_1` for two-channel rigs) | **0**: same cycle (MANIFEST.md:489-493: NAM in to Sushi out is 257, the same as Sushi alone) | none | yes, its own JACK client | C11 (marginal) |
| H6 | Sushi, JACK callback of Q, processed internally in 64-frame chunks | **0** (measured: empty config = 256 = the loop break; `kd1000` + Sushi = 1256) | none | yes | n/a |
| H6a | per channel: a 2-channel track, mono duplicated to both (`engine_channel` 0 to both track channels), plugin chain, `<name>_to_stereo` after single-output LV2 plugins | plugin-specific, see §3 | none | yes | n/a |
| H6b | `<name>_send` (`sushi.testing.send`) to `master_return` | **0** (measured: the whole electric-clean chain = 257.85, the same as its EQ alone) | none | yes | n/a |
| H6c | stems: each track's output to engine bus 1+i, `sushi:audio_output_2..` | 0; feeds the recorder, not the monitors | none | yes | n/a |
| H6d | tuner track, dry `capture_AUX0` on engine input 7, `gxtuner` | 0; no output | none | yes | n/a |
| H7 | master: `master_return`, master chain, **mda Limiter** (Thresh 0.975, Output 0.5, Attack 0.15, Knee 0) on bus 0, `sushi:audio_output_0/1` | **0**: no latency port (lilv), and measured 0 | none | yes | n/a |
| H8 | recorder (`sushi-rig recorder` under pw-jack) | 0 on the monitor path; **no JACK client until a take** (`recorder_process.py`) | none | only during a take | already as lean as it can be |
| H9 | visualiser tap (`pw-loopback`, vistap.py) | 0 on the monitor path, but one more node in the cycle; "too slow" about once per 20 s when not realtime (docs/reference/web-ui.md:2181-2199) | none | yes, **leased**: only while a visualiser listens | close the visualiser while playing (C8) |
| H10 | PipeWire playback node `alsa_output...analog-surround-40`, a follower | about 1 Q on the output side, plus headroom 128 | F32 to S32; **2 to 4 channels** (FL FR RL RR, `surround40`); soft-mixer volume (`51-id14-soft-volume.conf`, `api.alsa.soft-mixer=true`) | yes | the channel map and volume cost microseconds, not latency. See C9 |
| H11 | ALSA `surround40:1`, then USB, then the DAC, the iD14 routing (`idctl daw` or default), Output 1 | period 128, headroom 128; converter and USB on the way out | `surround40` for USB-Audio is `type hw` (`/usr/share/alsa/cards/USB-Audio.conf`): no plug conversion | hardware | no |

**Summary of the buffering.** Everything between H3 and H10 adds nothing.
Sushi, NAM, the send/return, the limiter and the recorder all run inside one
graph cycle. The whole round trip is therefore:

- capture buffering (about Q plus headroom),
- plus playback buffering (about Q plus headroom),
- plus the iD14's converters and USB on both sides,
- plus the latency of whichever plugins are in the dry path.

**The latency port is reported but not used.** Sushi reports "Updated output
latency: 0 samples" to JACK (its own log, measured). It reads plugin latency
ports for display only and **does not compensate** for them
(docs/reference/plugins.md).

---

## 2. Settings: which come from the repo and which from the system

| Setting | Value | Set by | Where |
|---|---|---|---|
| Graph quantum and rate | 256 / 48000, sent to every child as `PIPEWIRE_QUANTUM` (Sushi, Carla, recorder) | **repo** | `rig.py:79,85,546-576` |
| Quantum lock | `node.lock-quantum` (JACK clients); pins whatever the quantum was at Sushi's start | PipeWire's JACK layer | `rig.py:63-72` comment |
| Graph defaults | `clock.quantum 1024`, `min 32`, `max 2048`, `allowed-rates [48000]` | **system** (PipeWire config) | RESULTS-sonny-dewfall-XPS-9320-2026-10-31.md:35-43 |
| ALSA period-size / period-num / headroom | 128 / 256 / 128 on both iD14 nodes | **system** (PipeWire defaults for this device; nothing in the repo sets `api.alsa.*` except soft-mixer) | fixture; grep of the repo |
| Soft volume | `api.alsa.soft-mixer = true` | **system**, from the spike file `tool/spikes/live_rig/51-id14-soft-volume.conf`, installed in `~/.config/wireplumber/wireplumber.conf.d` | RESULTS-loopback:406-421 |
| iD14 internal routing | `idctl apply daw` (Main/HP ← DAW 1/2) or the default | **device**, written by `idctl` or MixiD; survives a USB reset but not a replug | RESULTS-loopback:22-75, 350-400 |
| Ports per role | guitar-in `capture_AUX0` (mono to stereo), vocal-in `AUX1`, monitor-out FL/FR | **repo**, machine file | `machines/sonny-dewfall-XPS-9320.yaml` |
| LV2 bundles | `LV2_PATH` = `plugins/` | **repo** | rig.py / cli.py |
| Realtime priority | none asked for: the systemd unit has no `LimitRTPRIO`; Sushi's and Carla's data threads get RT through PipeWire's JACK layer and rtkit, **if** rtkit is present | **system** | `systemd/sushi-rig-agent.service`; doctor.py:880-960 checks only pipewire-pulse and the tap |
| CPU governor / EPP, P- vs E-cores, `threadirqs` | unknown | **system** | not recorded anywhere; the procedure captures them |
| Kernel | 7.0.0-42-generic, PREEMPT_DYNAMIC; Ubuntu 26.04.1 (the brief said 24.04) | **system** | RESULTS files |
| Sushi gRPC / OSC | gRPC on Sushi's default `[::]:51051` (all interfaces; the client connects to 127.0.0.1); OSC on by default | **repo** (the command line passes no `--grpc-address`) | `rig.py:546-553`; Sushi `--help` |

---

## 3. Plugin latencies

### Declared

A lilv scan of every plugin URI in the rigs, written to the scratchpad file
`latency-ports.txt`, found that only two declare a latency port:
- `lv2-rubberband#livemono`, by designation and `reportsLatency`;
- `gx_detune`, by designation.

gx_detune is not in any current rig. Everything else declares none.

### Measured

Measured in the container, one plugin at a time. Every other LV2 plugin on the
track was bypassed, the burst went from `loopmeas` through Sushi, and the
figure is in frames above the 256-frame loop break. Correlation peak and onset
are both given. Where they differ, the plugin is modulating or pitch-shifting,
and the onset is the honest figure.

| Rig / channel | Plugin | Added frames | ms | Note |
|---|---|---|---|---|
| all | Sushi itself, send/return, `_to_stereo`, mda Limiter | 0 | 0 | exact |
| electric-clean board | gx_compressor, gx_chorus_stereo, gx_oc_2 (octaver), mda Delay, MaGigaverb, a-reverb | 0 | 0 | the dry signal is undelayed |
| | 3BandEQ | +1.85 | 0.04 | filter phase, not a delay |
| | gxts9 overdrive | +4.7 | 0.10 | filter phase |
| | **whole channel** | **+1.85** | **0.04** | |
| electric-octave octave | **Rubber Band livemono** (`octave_up`) | correlation +2240; **onset +3000 to +3140** | **62 to 65** | arrives after the board channel; Sushi does not compensate |
| pedals board | gx_tremolo, shimmizita | 0 | 0 | |
| | gx_flanger | +30 to +144 | 0.6 to 3 | LFO sweep, by design |
| | **gxechocat** | **+37.4 to +37.9** | **0.78** | the dry path itself is late (hypothesis: the tape model's buffer) |
| | **whole channel** | **+37.5** | **0.78** | |
| synth-lead lead | gx_bmp fuzz | +40.9 | 0.85 | polarity inverted |
| | Calf EnvelopeFilter | +21.2 | 0.44 | |
| | gxechocat | +37.4 | 0.78 | |
| | **whole channel** | **+85.8** | **1.79** | polarity inverted |
| string-machine strings | gate (swell) | 0 when open | 0 | |
| | **string-machine-chorus** (ensemble) | +211 to +310 | 4.4 to 6.5 | wet only, modulated; inherent to the effect |
| | zita rev1 | 0 | 0 | |
| | **whole channel** | **+195 to +210** | **about 4.2** | |
| string-machine octave | Rubber Band livemono | +2500 to +3300 | about 52 to 69 | |
| guitar_vocal vocal | Dynamics, DeEss, 3BandEQ, Limiter | 0 | 0 | |
| | MVerb | +0.14 | 0 | |

The **same frame counts at Q=128** were checked for string-machine: none = 128
exactly, ensemble +195 to +279. Plugin latency is fixed in frames, so it does
not shrink with the quantum.

Not measured: the NAM model itself, since there was no Carla here. MANIFEST.md
says NAM adds no latency at 256; the owner's procedure re-checks it through
the hardware.

---

## 4. Load near the audio thread

| Source | Cost (estimate unless marked) | Can it contend with the audio thread? |
|---|---|---|
| Sushi DSP, electric-clean | **55 to 62 µs per 5333 µs cycle, about 1%**, measured with pw-top in the container (non-RT, different CPU); MANIFEST says 7–8% total DSP with the chain and amp on the laptop | it is the audio thread |
| gRPC flood (8 parallel full reads; **84 RPCs per full read, mean 30.8 ms, worst 60 ms**) | measured; **one** pw-top sample during the flood showed Sushi busy at 910 µs (17%), the others 54 µs | **hypothesis**: Sushi's gRPC threads are non-RT and hand events over through lock-free queues, so the spike is more likely CPU or cache contention in a non-RT container than a lock. One sample is a hint, not a finding. C10 measures it on the laptop |
| Web page polls (`ui/static/app.js`): `POLL_MS` 1000 (/health, /live, /live/log, /amp, /record), `METER_MS` 100, `RELOAD_MS` and `SETLISTS_MS` 3000, `MODELS_MS` 30000 | agent CPU plus gRPC into Sushi on each read (how many RPCs each poll triggers was not counted) | indirect, through gRPC and the CPU (hypothesis) |
| `/rig/load` every 2 s (`LOAD_MS`) runs `pw-top -b -n 2` (top.py:335,445), about 1 s each | pw-top turns on PipeWire's profiler, which adds per-cycle bookkeeping in the data loop (hypothesis: small, microseconds) | yes, slightly: it is the only item here that touches the RT loop itself. C8 |
| Tuner lease (`TUNER_PERIOD_S` 0.1) | gxtuner runs in the cycle always (measured ~0 latency); its readout is leased | negligible |
| Visualiser tap (leased) | one node in the cycle while a visualiser listens; documented late once per 20 s without RT | yes, while open. C8 |
| supervisor watch every 0.2 s; Carla OSC | non-RT | negligible |
| Other devices in the graph (BRIO, RØDE, DisplayLink dock, SOF internal card: fixture) | idle followers, unless something links them | each linked device joins the cycle; the dock shares the USB tree (C4) |

---

## 5. Why start and switch take about 2.1 to 2.4 s

This comes from reading `rig.start_children` (rig.py:760-860), `qpwgraph.py`
and `procs.py`. Children are started **serially**, in the order qpwgraph,
recorder, Sushi, Carla.

| Step | Time | Kind |
|---|---|---|
| `stop_existing_qpwgraph`: `pkill -x qpwgraph`, then poll every 0.25 s until it is gone (qpwgraph.py:180-200) | 0 to 0.25+ s | wait |
| `start_qpwgraph`: Popen, then an **unconditional `time.sleep(1.5)`** to see whether it died (qpwgraph.py:213,258) | **1.5 s** | fixed |
| recorder Popen (no JACK client) | ~0 | |
| Sushi Popen, then `wait_for_grpc` polling every 0.25 s (procs.py:244) | Sushi loads a full rig in **25 to 50 ms** (measured: electric-clean 25, electric-octave 51, string-machine 36 ms by its own log); the poll rounds this up to **0.25 s** | poll |
| Carla Popen (spawned before the gRPC wait, so it overlaps) | NAM model load; not measured | |
| `link_problems`, then `wait_for_links`: runs `pw-link -l`, and **sleeps 1.0 s** if any link is missing (qpwgraph.py:127-139) | **0 or 1.0 s**, likely 1.0 when Carla's NAM ports are not up yet at the first poll | poll |
| `_replay_amp`: polls Carla's OSC TCP port every 0.2 s (rig.py:1078) | 0 to 0.2 s | poll |
| a restart-type switch also runs `down` first | SIGINT and reap | |

This is consistent with the observed 2.1 to 2.4 s: 1.5 + ~0.25 + ~0.5 to 1.0
plus process start-up (hypothesis; the procedure's optional step times it).

**The 1.5 s is not a readiness wait.** It is the crash detector for issue #14,
where qpwgraph exits with status 2 within about a second. So it cannot simply
be shortened. It can, however, be **overlapped**: start Sushi and Carla during
it (C2).

A **live switch** (`agent._switch_live`, `rigfile.diff`) skips all of this
where the diff allows. agent.py:245 says its time "is not measured".

---

## 6. Part 2: the measurement method, validated

### 6.1 The method

`loopmeas.py` is in the scratchpad's `rc/tools/` folder, and its full text is
in the procedure.

- One JACK client plays a 4096-frame Hann-windowed log chirp (100 Hz to
  10 kHz) on its output.
- It records its input **in the same process callbacks**. Output frame k and
  input frame k therefore share a graph position by construction, which is the
  principle `jack_iodelay` uses.
- The delay is the cross-correlation peak, with parabolic sub-sample
  refinement.
- It also reports:
  - the peak-to-background ratio (≤ 20 = do not trust);
  - polarity;
  - gain;
  - a 64-frame-RMS **onset**, for paths that do not correlate, such as a pitch
    shifter.
- It prints what its ports are actually linked to, so an unlinked run shows
  up as "NOTHING", not as a number.

### 6.2 Known-delay checks (measured)

All of these ran on a private PipeWire at Q=256 with a real Sushi 1.3.0.

| Path | Expected | Read |
|---|---|---|
| `kd1000` (a JACK client delaying by exactly 1000) then Sushi (empty config) | 1000 + 256 (loop break) = 1256 | **1256.00**, ratio about 7.7e12, every burst |
| Sushi, empty config | 256 | **256.00** |
| Sushi at Q=128 (string-machine, all bypassed) | 128 | **128.00** |
| the same through `jack_iodelay` (cross-check) | known + one quantum | agreed |

**An in-graph loop adds exactly one quantum.** PipeWire has to break the cycle
somewhere, so in-graph figures are "reading − Q".

**Through the hardware there is no in-graph cycle.** The return comes from the
driver, so the reading is the true round trip as a zero-latency in-graph
processor would experience it, with nothing to subtract (hypothesis, by the
same construction; step 2 of the procedure checks it, because it must equal
step 1).

What failed and was abandoned:
- `sushi.testing.sample_delay` gave silence even at delay 0.
- A direct self-link is silent under pw-jack.
- `jack_latent_client` and a WirePlumber-less `pw-loopback` make no ports.

### 6.3 Why rtlat read 0.17 ms (measured)

`tool/spikes/live_rig/rtlat.c` emits the chirp like this:

```c
if (written <= emit_at && emit_at < written + (long)p_play) {
    for (long n = 0; n < CHIRP_N; n++) {
        long idx = emit_at - written + n;
        if (idx < 0 || idx >= (long)p_play) continue;   /* <- drops n >= p_play */
        put(out, idx, ch_play, chirp[n]);
```

`emit_at` (36096) is period-aligned, so this fires for one period only. Only
`chirp[0 .. period-1]` is ever played: 256 or 128 of 2048 samples. That is
the window's ramp-up at the chirp's lowest frequencies. Correlating that
fragment against the full reference puts the peak where the fragment best
overlaps the louder body of the reference, not at the true lag.

**Validation.** rtlat.c was run unchanged against a stand-in libasound,
`fakealsa.c` in the scratchpad's `rc/tools/` folder. It loops playback to
capture with a delay of exactly `FAKE_DELAY` frames in rtlat's own
stream-position terms. Its own analyser, `rtlat_analyse.py`, reported:

| Period | True delay | rtlat says | Ratio |
|---|---|---|---|
| 256 | 0 | −46 | 87 "ok" |
| 256 | 100 | 54 | 87 "ok" |
| 256 | 300 | 255 | 89 "ok" |
| 128 | 0 | −297 | 9 weak |
| 128 | 100 | −215 | 8 weak |
| 128 | 300 | 206 | 9 weak |

What this shows:
- **At period 256 rtlat is about 46 frames short, consistently**, with a
  confident ratio.
- **At 128 it is meaningless.**
- The owner's 12 Nov readings were +29 frames at period 256 (ratio 1715) and
  +8 frames at 128 (ratio 123).
- If the real device has the same bias as the flat fake, the period-256
  reading corrects to **about 75 frames, about 1.6 ms**, of converter and USB
  round trip. That is plausible for a USB interface.
- This stays a **hypothesis**: the bias depends on the device's frequency
  response.
- The period-128 reading cannot be corrected.
- Even a fixed rtlat measures only the ALSA-level loop, not PipeWire's
  buffering, which is the larger part.

**Recommendation.** Retire rtlat for latency in favour of loopmeas. If it is
kept, emit the whole chirp across periods (C13).

### 6.4 Prediction for the owner's step 1

This is a hypothesis to be tested. It assumes PipeWire places about Q plus
headroom on each side and that the converters take about 75 frames:

| Q | Predicted round trip |
|---|---|
| 256 | 2(256+128) + 75 ≈ 840 frames ≈ **17.5 ms** |
| 128 | 2(128+128) + 75 ≈ 587 ≈ 12.2 ms, or about 459 ≈ 9.6 ms if headroom scales to 64 |
| 64 | about 6.9 to 9.6 ms |

If step 1 lands far from these numbers, the prediction is wrong and the
measured number stands.

### 6.5 Getting Sushi running here

- The release AppImage was extracted.
- A small `/dev/snd/seq` stand-in was preloaded: the repo's
  `tool/spikes/tuner/alsa_seq_standin.c`, built to a scratch `.so`.
- It ran on a private PipeWire with the dummy driver.
- gRPC was on 127.0.0.1:51151 and OSC on 24124, so nothing collided with a
  sibling agent's Sushi.

This took well under the 60-minute budget.

---

## 7. Part 3: candidates, ranked by expected gain per unit of risk

"Owner approves" marks anything that changes the system, a machine file,
routing, or a repo constant. None of it was done.

| # | Candidate | Expected gain | Risk | Measure (one variable) | Needs owner's rig? |
|---|---|---|---|---|---|
| **C1** | **Q 256 → 128** (`rig.py` `QUANTUM`; repo constant, owner approves) | **about 5.3 ms** round trip (2 x 128 frames); up to about 8 ms if headroom scales with Q (hypothesis). The comment against it cites a 512 headroom that is now 128 (MANIFEST.md:483, fixture). DSP is about 1 to 8% of the budget, so the budget per cycle is ample | xruns under load or with the visualiser open; Rubber Band's internal block may behave differently at smaller blocks (unmeasured) | step 1 at 256 then 128 (no rig); then the step 3 rig run at 128 using direct Sushi with `PIPEWIRE_QUANTUM=128/48000`, and `pw-top` ERR over 10 minutes of playing | **yes** |
| **C2** | **Overlap and tighten the start**: spawn Sushi and Carla right after qpwgraph's Popen and check qpwgraph's survival at T+1.5 s afterwards; poll `pw-link -l` every 0.1 s instead of 1.0 s; gRPC every 0.05 s instead of 0.25 s; Carla OSC every 0.05 s (repo code) | **about 0.5 to 1.5 s per start or restart-switch** (hypothesis from §5: the 1.5 s overlaps Sushi and Carla's start; the link poll saves about 0.5 s on average) | low. qpwgraph's patchbay is activated, so links are made whenever it comes up; a qpwgraph retry still happens. Keep the 10 s deadline | time `up`/`restart` five times before and after, one change at a time | **yes** (timing is machine-specific) |
| **C3** | **Octave voice latency (Rubber Band livemono, about 62 to 65 ms)**: options are a lower-latency shifter, gx_oc_2 (0 ms, measured, but a different sound), or accepting it | about 60 ms on the octave voice only | tone; an artistic choice | perplugin onset with only `octave_up` on | yes (listening) |
| **C4** | **Plug the iD14 straight into the laptop**, not through hubs or the dock (`3-1.2.1`; DisplayLink dock in the fixture) | latency about 0 (hypothesis); fewer USB-side xruns, which is margin for C1 and C5 | none; replug resets the iD14 routing (RESULTS-loopback: "a replug does"), so `idctl apply daw` again | step 1 before and after; xruns in `pw-top` | **yes** |
| **C5** | ALSA **headroom 128 → 64 or 0** and/or **period-size 64** via a WirePlumber rule for the iD14 nodes (system, owner approves) | up to about 2.7 ms per 128 frames removed per direction (hypothesis) | underruns, since USB is a batch device; the headroom exists for that | step 1 at each setting, with the rig down; xruns | **yes** |
| **C6** | **RT hygiene**: confirm Sushi, Carla and PipeWire data threads are SCHED_FIFO (rtkit present? `ulimit -r`); performance governor or EPP while playing; optionally `threadirqs` and IRQ priority for xhci; keep the audio threads on P-cores (system, owner approves) | no latency by itself; the **margin** that makes C1, C5 and C7 safe | low for the governor; medium for kernel arguments | the state capture in the procedure, then `pw-top` ERR and Sushi `--timing-statistics` before and after | **yes** |
| **C7** | **Q 128 → 64**, after C1 | about 2.7 ms more | xruns; per-cycle overheads double | as C1 | **yes** |
| **C8** | **Leave measurement off while playing**: read `/rig/load` (pw-top with profiler) only while the panel is open or every 10 s; keep the visualiser closed | marginal: no latency; slightly less RT-loop work | none | `pw-top` busy figures and ERR with the page open, then closed | yes |
| **C9** | iD14 **Pro Audio profile**, avoiding the 2→4 channel map and soft volume | marginal: microseconds of audioconvert | **changes port names, so the machine file and routing change: owner must approve**; soft volume is what fixed the right-channel volume bug | step 1 before and after | yes |
| **C10** | Sushi **`--grpc-address=127.0.0.1:51051`** and `--no-osc` if nothing uses Sushi's OSC (not verified that nothing does) | not latency: security and less idle work; possibly fewer gRPC spikes (§4, a hypothesis) | low; check the agent and Carla do not use Sushi's OSC first | gRPC flood with pw-top, before and after | yes |
| **C11** | Carla single-client mode | marginal (one node fewer) | low | pw-top | yes |
| **C12** | `sushi -m 2` (multicore) | none at today's 1–8% DSP; would only help a CPU-bound Q=64 | sync overhead | Sushi `--timing-statistics` | yes |
| **C13** | **Fix or retire rtlat**: emit the chirp across periods, or use loopmeas | measurement correctness | none | the fakealsa known-delay test | no |

**Suggested order.** C13/loopmeas (done) → step 1 at 256/128/64 → C4 → C6 →
C1 → C2 → C5/C7 if C1 has margin. C3 is the owner's ear.

---

## 8. What is untested here

- Anything through the real iD14, NAM, Carla or qpwgraph: none of them run in
  the container.
- The procedure's qpwgraph-dependent parts are written not to depend on
  qpwgraph's matching. Links to the rig's inputs are made by hand.
- The timing of the live switch.

## 9. Files

All in the scratchpad.

**Reports:** this report, and `C-latency-procedure.md` beside it.

**Tools**, in `rc/tools/`:
- `loopmeas.py`
- `bypass.py`
- `perplugin.py`
- `kdelay.py`
- `fakealsa.c`
- `measure_through.sh`
- `sushi_up.sh`

**Data:**
- per-plugin results: the `res-*.json` files in `rc/`
- rtlat runs: `rc/rtlat/`
- the LV2 latency-port scan: `latency-ports.txt`
