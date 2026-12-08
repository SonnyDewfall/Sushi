# Measuring the rig's real latency: a procedure for the laptop

This finds out how long a note takes from the guitar jack to the speakers.
It measures the interface on its own, then the interface with Sushi, then each
rig, and then single plugins where they matter.

**Time:** about 40 minutes.

**What it changes:**
- Nothing in `~/Sushi`.
- No machine file.
- No iD14 or MixiD routing. Do **not** run `idctl` or MixiD during this.

Everything it writes goes to `/tmp/lat`.

**Temporary routing that is not in any machine file:** the scripts make a few
links with `pw-link` and record them as they go. They are listed in each step.
They disappear by themselves when the measuring script exits, because its
ports go away with it.

**Note:** the brief said Ubuntu 24.04. The repo's notes from your machine say
**Ubuntu 26.04.1**, kernel 7.0.0-42, PipeWire 1.6.2. Step 0 records what it
really is.

## What you need

- **One mono jack cable** from **Output 1** (Main L, back panel) into
  **Input 1** (the guitar/DI input). This is the same as on 12 November.
- **48V off.** Guitar unplugged; the cable takes its place.
- **Monitor knob turned down to about a quarter.** You will hear short chirps,
  quieter than a pick attack.
- **Safety:** if you ever hear a rising howl, pull the cable out of Input 1
  straight away. That would mean the iD14 is sending its input to its own
  outputs, and the cable makes that a loop no software can stop.
- Use **one terminal for everything**. Steps 0.4 and 3.2 set names that later
  steps use.

---

## Step 0: set up (5 min)

**0.1** Bring the rig down:

```
~/Sushi/tool/.venv/bin/sushi-rig down
```

**0.2** Make the folder and save the four files. Paste each block into the
terminal exactly as it is. Each one ends at the line `EOF`.

```
mkdir -p /tmp/lat
```

`/tmp/lat/loopmeas.py` plays a short sweep and records it coming back:

```
cat > /tmp/lat/loopmeas.py <<'EOF'
"""Round trip on the graph's own clock: one JACK client plays a burst on `out`
and records `in` in the same process callbacks, so output frame k and input
frame k are the same graph cycle position by construction (what jack_iodelay
relies on too). The delay is the correlation peak minus the emit frame.

    pw-jack python loopmeas.py [--bursts 5] [--gap 0.5] [--level -20] [--json out.json]
                               [--name lm] [--out-port out] [--in-port in]

Link `loopmeas:out` to the path's start and the path's end to `loopmeas:in`
with pw-link before it starts emitting (it waits `--wait` seconds first).
"""
import argparse
import json
import signal
import sys
import threading
import time

import jack
import numpy as np

ap = argparse.ArgumentParser()
ap.add_argument("--bursts", type=int, default=5)
ap.add_argument("--gap", type=float, default=0.5, help="seconds between bursts")
ap.add_argument("--level", type=float, default=-20.0, help="dBFS peak of the burst")
ap.add_argument("--wait", type=float, default=2.0, help="seconds before the first burst")
ap.add_argument("--name", default="loopmeas")
ap.add_argument("--out-port", default="out", help="name of the port the burst leaves on")
ap.add_argument("--in-port", default="in", help="name of the port the return is recorded on")
ap.add_argument("--json")
args = ap.parse_args()

client = jack.Client(args.name, no_start_server=True)
out = client.outports.register(args.out_port)
inp = client.inports.register(args.in_port)
sr = client.samplerate

# Burst: a windowed log chirp, 4096 frames, 100 Hz -> 10 kHz (broadband,
# one sharp correlation peak, nothing below the DI input's high-pass).
N = 4096
t = np.arange(N) / sr
f0, f1, T = 100.0, 10000.0, N / sr
k = np.log(f1 / f0)
burst = np.sin(2 * np.pi * f0 * T / k * (np.exp(t / T * k) - 1)) * np.hanning(N)
burst = (burst / np.max(np.abs(burst)) * 10 ** (args.level / 20)).astype(np.float32)

gap = int(args.gap * sr)
start = int(args.wait * sr)
emits = [start + i * gap for i in range(args.bursts)]
total = emits[-1] + gap + N
play = np.zeros(total, dtype=np.float32)
for e in emits:
    play[e:e + N] = burst
rec = np.zeros(total, dtype=np.float32)
frame = 0
done = threading.Event()


@client.set_process_callback
def process(frames):
    global frame
    o = out.get_array()
    i = inp.get_array()
    a, b = frame, min(frame + frames, total)
    o[:] = 0.0
    if a < total:
        o[: b - a] = play[a:b]
        rec[a:b] = i[: b - a]
    else:
        done.set()
    frame += frames


for s in (signal.SIGINT, signal.SIGTERM):
    signal.signal(s, lambda *_: done.set())
with client:
    print(f"{args.name}: rate {sr}, block {client.blocksize}; link {args.name}:{args.out_port} -> path -> {args.name}:{args.in_port}", flush=True)
    time.sleep(max(args.wait - 0.5, 0.0))
    links = {"out": [p.name for p in client.get_all_connections(out)],
             "in": [p.name for p in client.get_all_connections(inp)]}
    print(f"linked: {args.out_port} -> {links['out'] or 'NOTHING'}; {args.in_port} <- {links['in'] or 'NOTHING'}", flush=True)
    done.wait(timeout=total / sr + 30)
    block = client.blocksize

results = []
n = 1 << int(np.ceil(np.log2(gap + N)))
for e in emits:
    seg = rec[e:e + gap].astype(np.float64)
    corr = np.fft.irfft(np.fft.rfft(seg, n) * np.conj(np.fft.rfft(burst.astype(np.float64), n)), n)[:gap]
    mag = np.abs(corr)
    peak = int(np.argmax(mag))
    mask = np.ones(len(mag), bool)
    mask[max(0, peak - N):peak + N] = False
    bg = float(np.median(mag[mask])) if mask.any() else 0.0
    # sub-sample: parabolic interpolation of the peak
    if 0 < peak < len(mag) - 1:
        y0, y1, y2 = mag[peak - 1], mag[peak], mag[peak + 1]
        frac = 0.5 * (y0 - y2) / (y0 - 2 * y1 + y2) if (y0 - 2 * y1 + y2) != 0 else 0.0
    else:
        frac = 0.0
    gain_db = 20 * np.log10(max(np.max(np.abs(seg)), 1e-12) / (10 ** (args.level / 20)))
    # onset: where the output's 64-frame RMS envelope first reaches 10 % of its
    # own peak, minus where the burst's does. For paths that do not correlate
    # with the burst (a pitch shifter), and as a cross-check on the others.
    def env(x):
        k = np.ones(64) / 64
        return np.sqrt(np.convolve(x.astype(np.float64) ** 2, k, mode="same"))
    e_ref, e_out = env(burst), env(seg)
    onset = None
    if e_out.max() > 1e-6:
        onset = int(np.argmax(e_out >= 0.1 * e_out.max()) - np.argmax(e_ref >= 0.1 * e_ref.max()))
    results.append({"delay_frames": peak, "delay_frac": round(peak + frac, 2),
                    "ms": round(1000 * (peak + frac) / sr, 3),
                    "ratio": round(float(mag[peak]) / max(bg, 1e-12), 1),
                    "polarity": "+" if corr[peak] > 0 else "-", "gain_db": round(float(gain_db), 2),
                    "onset": onset})
report = {"rate": sr, "block": block, "links": links, "bursts": results,
          "delay_frames": sorted(r["delay_frames"] for r in results)[len(results) // 2]}
print(json.dumps(report, indent=1))
for r in results:
    trust = "ok" if r["ratio"] > 20 else "WEAK - do not trust"
    print(f"burst: {r['delay_frac']:9.2f} frames = {r['ms']:7.3f} ms  ratio {r['ratio']:.0f} ({trust})  "
          f"polarity {r['polarity']}  gain {r['gain_db']:+.1f} dB  onset {r['onset']}")
print(f"MEDIAN {report['delay_frames']} frames = {1000 * report['delay_frames'] / sr:.2f} ms at block {block}")
if args.json:
    with open(args.json, "w") as f:
        json.dump(report, f, indent=1)
EOF
```

`/tmp/lat/run.sh` runs one measurement and makes its temporary links:

```
cat > /tmp/lat/run.sh <<'EOF'
#!/bin/bash
# run.sh LABEL QUANTUM "SEND_TO_PORT..." RETURN_FROM_PORT [more loopmeas options]
#
# One latency measurement. Starts loopmeas as JACK client "lm", links lm:out to
# each SEND_TO port and RETURN_FROM to lm:in (temporary links: they vanish when
# lm exits), records what the graph and the iD14 were doing meanwhile, and
# appends one summary line to /tmp/lat/results.txt.
# QUANTUM is 256, 128 or 64, or "-" to leave the graph's quantum alone.
set -u
L=$1; Q=$2; TO=$3; FROM=$4; shift 4
D=/tmp/lat; PY=${PY:-$HOME/Sushi/tool/.venv/bin/python}
cd "$D" || exit 1

# Refuse if the return port already feeds anything: that would be a feedback loop.
feeds=$(pw-link -l | awk -v p="$FROM" '$0==p{f=1;next} /^[^ ]/{f=0} f && /\|->/{print $2}')
if [ -n "$feeds" ]; then
    echo "STOP: $FROM already feeds: $feeds"
    echo "The rig would hear its own output. Bring the rig down, or use the loopback machine file."
    exit 1
fi

(
  sleep 1.5
  for t in $TO; do pw-link lm:out "$t" || echo "LINK FAILED: lm:out -> $t"; done
  pw-link "$FROM" lm:in || echo "LINK FAILED: $FROM -> lm:in"
  sleep 2
  { date; echo "== links"; pw-link -l
    for f in /proc/asound/iD14/pcm0p/sub0/hw_params /proc/asound/iD14/pcm0c/sub0/hw_params; do echo "== $f"; cat "$f"; done
    echo "== pw-top"; pw-top -b -n 2; } > "$D/$L.during.txt" 2>&1
) &

if [ "$Q" = "-" ]; then
    pw-jack "$PY" -I "$D/loopmeas.py" --name lm --level -30 --bursts 5 --wait 4 --json "$D/$L.json" "$@" > "$D/$L.txt" 2>&1
else
    PIPEWIRE_QUANTUM=$Q/48000 pw-jack "$PY" -I "$D/loopmeas.py" --name lm --level -30 --bursts 5 --wait 4 --json "$D/$L.json" "$@" > "$D/$L.txt" 2>&1
fi
wait
grep -E "^(linked|burst|MEDIAN)" "$D/$L.txt"
echo "$L  $(grep '^MEDIAN' "$D/$L.txt")" >> "$D/results.txt"
EOF
chmod +x /tmp/lat/run.sh
```

`/tmp/lat/bypass.py` turns plugins off one at a time and puts them back:

```
cat > /tmp/lat/bypass.py <<'EOF'
"""Bypass plugins in a running Sushi, one variable at a time, and put them back.

    python bypass.py list                  every track and plugin, with its bypass state
    python bypass.py only TRACK PLUGIN     on TRACK, bypass every plugin except PLUGIN
                                           (PLUGIN "none" bypasses them all)
    python bypass.py restore               put back the states saved by the first `only`

Talks to Sushi's gRPC at --address (default 127.0.0.1:51051). Saves the states it
found to /tmp/lat/bypass-orig.json before changing anything; `restore` reads that.
The internal send, return and stereo helpers are never touched.
"""
import json
import os
import sys

from elkpy import sushicontroller as sc

SAVE = os.environ.get("BYPASS_SAVE", "/tmp/lat/bypass-orig.json")
args = sys.argv[1:]
address = "127.0.0.1:51051"
if "--address" in args:
    i = args.index("--address")
    address = args[i + 1]
    del args[i:i + 2]
c = sc.SushiController(address)
g = c.audio_graph


def touchable(p):
    return not (p.name.endswith(("_send", "_return", "_to_stereo")) or "mono_summing" in p.name)


def state():
    out = {}
    for t in g.get_all_tracks():
        out[t.name] = {p.name: {"id": p.id, "bypassed": g.get_processor_bypass_state(p.id), "touch": touchable(p)}
                       for p in g.get_track_processors(t.id)}
    return out


cmd = args[0] if args else "list"
if cmd == "list":
    for track, procs in state().items():
        print(track)
        for name, s in procs.items():
            print(f"    {name:28s} {'bypassed' if s['bypassed'] else 'on'}{'' if s['touch'] else '  (internal, left alone)'}")
elif cmd == "only":
    track, keep = args[1], args[2]
    now = state()
    if track not in now:
        sys.exit(f"no track {track!r}; tracks: {', '.join(now)}")
    if not os.path.exists(SAVE):
        os.makedirs(os.path.dirname(SAVE), exist_ok=True)
        json.dump({t: {n: s["bypassed"] for n, s in ps.items()} for t, ps in now.items()}, open(SAVE, "w"), indent=1)
        print(f"saved the current states to {SAVE}")
    names = [n for n, s in now[track].items() if s["touch"]]
    if keep != "none" and keep not in names:
        sys.exit(f"no plugin {keep!r} on {track}; plugins: {', '.join(names)}")
    for n in names:
        g.set_processor_bypass_state(now[track][n]["id"], n != keep)
    print(f"{track}: only {keep} is on" if keep != "none" else f"{track}: every plugin bypassed")
elif cmd == "restore":
    saved = json.load(open(SAVE))
    now = state()
    for t, ps in saved.items():
        for n, b in ps.items():
            if t in now and n in now[t] and now[t][n]["touch"]:
                g.set_processor_bypass_state(now[t][n]["id"], b)
    os.remove(SAVE)
    print("restored, and the saved file removed")
else:
    sys.exit(__doc__)
c.close()
EOF
```

`/tmp/lat/empty.json` is the empty rig (board with no plugins, tuner, master
limiter), as `sushi-rig emit` compiles it:

```
cat > /tmp/lat/empty.json <<'EOF'
{"_meta": {"name": "empty"}, "host_config": {"samplerate": 48000}, "tracks": [{"name": "board", "channels": 2, "inputs": [{"engine_channel": 0, "track_channel": 0}, {"engine_channel": 0, "track_channel": 1}], "outputs": [{"engine_bus": 1, "track_bus": 0}], "plugins": [{"name": "board_send", "type": "internal", "uid": "sushi.testing.send"}]}, {"name": "tuner", "channels": 1, "inputs": [{"engine_channel": 7, "track_channel": 0}], "outputs": [], "plugins": [{"name": "guitar_tuner", "type": "lv2", "uri": "http://guitarix.sourceforge.net/plugins/gxtuner#tuner"}]}, {"name": "master", "channels": 2, "inputs": [], "outputs": [{"engine_bus": 0, "track_bus": 0}], "plugins": [{"name": "master_return", "type": "internal", "uid": "sushi.testing.return"}, {"name": "master_limiter", "type": "lv2", "uri": "http://drobilla.net/plugins/mda/Limiter"}]}], "initial_state": [{"processor": "board_send", "properties": {"destination_name": "master_return"}}, {"processor": "master_limiter", "bypassed": false, "parameters": {"Thresh": 0.975, "Output": 0.5, "Release": 0.5, "Attack": 0.15, "Knee": 0.0}}, {"processor": "guitar_tuner", "bypassed": false, "parameters": {"MIDI_ON": 0.0}}], "_wiring": {"board": {"source": "guitar-in", "sink": null}, "tuner": {"source": "guitar-in", "sink": null}, "master": {"source": null, "sink": "monitor-out"}}}
EOF
```

**0.3** Check that the tools it needs are in the rig's own Python:

```
~/Sushi/tool/.venv/bin/python -I -c "import jack, numpy, elkpy; print('tools ok')"
```

It should print `tools ok`. If it does not, stop and send me what it printed.

**0.4** Find the iD14's real port names:

```
AUX0=$(pw-link -o | grep -m1 'iD14.*:capture_AUX0'); FL=$(pw-link -i | grep -m1 'iD14.*:playback_FL')
echo "AUX0=$AUX0" | tee /tmp/lat/ports.txt; echo "FL=$FL" | tee -a /tmp/lat/ports.txt
```

You should see two lines like these:

```
AUX0=alsa_input.usb-Audient_Audient_iD14-00.multichannel-input:capture_AUX0
FL=alsa_output.usb-Audient_Audient_iD14-00.analog-surround-40:playback_FL
```

If either is empty, stop, run `pw-link -o > /tmp/lat/ports-o.txt; pw-link -i > /tmp/lat/ports-i.txt`
and send me those two files.

**0.5** Record the machine's state. This only reads things; it changes
nothing.

```
{
echo "== os"; uname -a; lsb_release -ds; cat /proc/cmdline; pipewire --version
echo "== pw settings"; pw-metadata -n settings 0
echo "== cpu"; lscpu | grep -E 'Model name|^CPU\(s\)'; cat /sys/devices/cpu_core/cpus /sys/devices/cpu_atom/cpus
cat /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor | sort | uniq -c
cat /sys/devices/system/cpu/cpu*/cpufreq/energy_performance_preference | sort | uniq -c
powerprofilesctl get
echo "== rt"; ulimit -r; ulimit -l; systemctl is-active rtkit-daemon; ls /etc/security/limits.d/
echo "== usb"; cat /sys/module/snd_usb_audio/parameters/lowlatency; lsusb -t; cat /proc/asound/cards
echo "== iD14 nodes"; pw-dump | grep -E '"(node.name|api.alsa.(headroom|period-size|period-num|path|disable-batch)|clock.name|priority.driver)"' | grep -B1 -A6 -i id14
echo "== agent"; systemctl --user is-active sushi-rig-agent
} > /tmp/lat/state.txt 2>&1; echo saved
```

---

## Step 1: the iD14 on its own, rig down (5 min)

This is the floor: what you would hear through a rig that adds nothing at all.

**Temporary links made by run.sh:**
- `lm:out → $FL`, which is Output 1;
- `$AUX0 → lm:in`, which is Input 1.

**1.1** Check that nothing of the rig is running:

```
pw-link -o | grep -cE '^(sushi|NAM):'
```

This should print `0`.

**1.2** Measure at the rig's buffer size, then at the two smaller ones:

```
/tmp/lat/run.sh s1-q256 256 "$FL" "$AUX0"
/tmp/lat/run.sh s1-q128 128 "$FL" "$AUX0"
/tmp/lat/run.sh s1-q64  64  "$FL" "$AUX0"
/tmp/lat/run.sh s1-q256b 256 "$FL" "$AUX0"
```

Each run takes about 8 seconds and prints something like this:

```
linked: out -> ['alsa_output...:playback_FL']; in <- ['alsa_input...:capture_AUX0']
burst:    843.12 frames =  17.565 ms  ratio 2400 (ok)  polarity +  gain -12.3 dB  onset 845
...
MEDIAN 843 frames = 17.56 ms at block 256
```

What to look for:
- **All 5 bursts `ok` and within a frame or two of each other.**
- **`gain` between −35 and +20 dB.**
  - If it says `WEAK`, or gain is below −35, turn Input 1's gain up a little
    and run that line again.
  - If gain is above +20, turn Input 1's gain down and run it again.
- **`linked:` shows both ports.** If it says `NOTHING`, stop and send me the
  folder (step 6).
- **The last line repeats the first.** It is there to show the result is
  repeatable.

---

## Step 2: through Sushi with an empty rig (5 min)

This checks that Sushi itself adds nothing. The result should equal s1-q256
to within a frame or two.

**2.1** Start Sushi on its own, without qpwgraph, the amp or the agent. It
uses a gRPC port of its own (51152) so the agent does not take it for the rig:

```
cd ~/Sushi
LV2_PATH=$HOME/Sushi/plugins PIPEWIRE_QUANTUM=256/48000 pw-jack ./sushi -j -c /tmp/lat/empty.json --grpc-address=127.0.0.1:51152 --no-osc -L /tmp/lat/sushi-empty.log > /tmp/lat/sushi-empty.out 2>&1 &
echo $! > /tmp/lat/sushi.pid; sleep 3; pw-link -o | grep -c '^sushi:audio_output'
```

This should print `8`.

**2.2** Link Sushi's master to Output 1. This is a **temporary link, not in
any machine file**, and step 2.4 removes it with Sushi.

```
pw-link sushi:audio_output_0 "$FL"
```

**2.3** Measure. `-` means "leave the buffer size as Sushi set it". The
temporary links are `lm:out → sushi:audio_input_0` and `$AUX0 → lm:in`.

```
/tmp/lat/run.sh s2-empty-q256 - "sushi:audio_input_0" "$AUX0"
```

**2.4** Stop that Sushi:

```
kill -INT $(cat /tmp/lat/sushi.pid); sleep 3; pw-link -o | grep -c '^sushi:'
```

This should print `0`. If it does not, run `pgrep -a sushi`, then `kill -INT`
**that number**, and check again.

**2.5 (optional, but it is the main question for C1).** Do 2.1 to 2.4 again
with `PIPEWIRE_QUANTUM=128/48000` in 2.1, and name the run `s2-empty-q128` in
2.3. This is the rig's Sushi at half the buffer, previewed without touching
the repo.

---

## Step 3: each rig, started the normal way, on the loopback machine file (3 min per rig)

`machines/loopback-test.yaml` is in the repo for exactly this. Its guitar and
vocal inputs are test-tone ports, so **the rig never listens to Input 1**, and
the monitors are the iD14 as usual. You are not editing it, only naming it.

**3.0** Start the test tones first, once, and leave them running for all of
step 3. Without them the guitar's port `stereo-check-guitar:output_MONO` does
not exist, and `up` refuses to start anything (this is what stopped step 3 on
8 Dec). Note the pid it prints, so you can stop it at the end:

```
cd ~/Sushi
python3 -I tool/spikes/live_rig/stereo_check.py tones &
echo "TONES=$!"
```

Your machine file needs the FBV entry in `machines/loopback-test.yaml` for
rigs that name the FBV. That comes with the quantum change (#334). Until it
has merged, a rig that uses the FBV is refused with a message naming the
missing controller.

**3.1** Start a rig. electric-clean is first:

```
~/Sushi/tool/.venv/bin/sushi-rig up electric-clean --machine machines/loopback-test.yaml --direct
```

It will take about 10 seconds. The measuring script feeds the rig directly
(step 3.3), so the tones themselves are never measured.

**Buffer size.** Once #334 has merged, `up` starts at **128** by default. To
measure a rig at the old size, add `--quantum 256` to the `up` line, and put
the size in the label in 3.3 (for example `s3-electric-clean-q256`).

**3.2** Find where the guitar enters the rig. It is the amp if the rig has
one, otherwise Sushi's first input:

```
if pw-link -i | grep -qx 'NAM:Input'; then IN="NAM:Input"; else IN="sushi:audio_input_0"; fi; echo "IN=$IN"
```

**3.3** Measure. The temporary links are `lm:out → $IN` and `$AUX0 → lm:in`.
The longer gap lets reverb and echo tails die away between bursts.

```
/tmp/lat/run.sh s3-electric-clean - "$IN" "$AUX0" --gap 1.5
```

**3.4** Bring it down:

```
~/Sushi/tool/.venv/bin/sushi-rig down --direct
```

**3.5** Repeat 3.1 to 3.4 for each rig you play, changing the name in 3.1 and
in the label in 3.3. When you have finished, stop the tones with
`kill "$TONES"`, using the pid from 3.0. Where they exist in `config/rigs/`,
do at least these. If one has been deleted, skip it and pick a rig you play
that has a similar chain:

- `electric-octave`
- `pedals`
- `synth-lead`
- `string-machine`
- `guitar_vocal`

How to read the step 3 results:
- **Step 3 minus step 2 is what that rig's plugins add to what you hear.**
- In the container the predictions were:
  - electric-clean: about +2 frames;
  - pedals: +38 frames;
  - synth-lead: +86 frames;
  - string-machine: about +200 frames.
- The octave rigs measure their dry channel. The octave voice is late by much
  more, and step 4 measures that.
- The amp: if a rig with `NAM:Input` reads the same as without it, NAM adds
  nothing, as the repo says.

---

## Step 4: single plugins, only where step 3 shows more than about 48 frames (1 ms), and the octave voice (10 min)

This runs inside the graph, not through the cable, so a plugin is measured on
its own.

**Read the result as "MEDIAN − 256".** A measuring loop inside the graph
always reads one buffer extra.

**4.1** Start the rig as in 3.1 and set `IN` as in 3.2. Then list its
plugins:

```
~/Sushi/tool/.venv/bin/python -I /tmp/lat/bypass.py list
```

**4.2** Each channel has its own output, called a stem:
- the **first** channel listed is `sushi:audio_output_2`;
- the **second** is `sushi:audio_output_4`.

For example, the octave voice of electric-octave:

```
~/Sushi/tool/.venv/bin/python -I /tmp/lat/bypass.py only octave none
/tmp/lat/run.sh s4-eoct-octave-none - "$IN" "sushi:audio_output_4" --gap 1.5
~/Sushi/tool/.venv/bin/python -I /tmp/lat/bypass.py only octave octave_up
/tmp/lat/run.sh s4-eoct-octave_up - "$IN" "sushi:audio_output_4" --gap 1.5
~/Sushi/tool/.venv/bin/python -I /tmp/lat/bypass.py restore
```

The temporary links are `lm:out → $IN` and `sushi:audio_output_4 → lm:in`.

For a pitch shifter, the **`onset`** column is the honest figure, not the
frame count. Container prediction for `octave_up`: onset about 3000 to 3140,
which is about 62 to 65 ms after the dry signal.

**4.3** Do the same for any other plugin you want to check, with
`only <channel> <plugin>`. Always run `restore` before bringing the rig down.
Then:

```
~/Sushi/tool/.venv/bin/sushi-rig down --direct
```

---

## Step 5: start time, with the cable OUT (5 min, optional)

**Pull the loop cable out first.** This uses your real machine file, where
Input 1 is the guitar.

```
cd ~/Sushi
for i in 1 2 3; do { time ~/Sushi/tool/.venv/bin/sushi-rig up electric-clean --direct ; } 2>&1 | tail -3 | tee -a /tmp/lat/starttime.txt; ~/Sushi/tool/.venv/bin/sushi-rig down --direct; done
```

---

## Step 6: put things back, and send it

1. Cable out, guitar back into Input 1.
2. Start your rig the usual way, from the page or with `sushi-rig up <rig>`.

Nothing else needs undoing: no file outside `/tmp/lat` was written.

Pack the results and send me `~/lat-results.tgz`, plus anything you noticed,
such as a howl, clicks, or a step that printed something unexpected:

```
tar czf ~/lat-results.tgz -C /tmp lat
```

**Not tested yet:** everything here except loopmeas, run.sh, bypass.py and the
empty config ran in the container against a real Sushi 1.3.0 on PipeWire,
without the iD14, qpwgraph or Carla. These parts never ran:

- the iD14 port names and `hw_params` paths;
- `NAM:Input` detection;
- the `sushi-rig up --machine machines/loopback-test.yaml` start;
- step 5.

They follow the repo's own files and your 12 November notes. If a step
prints something different from what is described, stop and send the folder.
