"""#289: which synth should the first guitar-MIDI rig drive? Renders in the
real Sushi 1.3.0, offline.

    SUSHI_APPIMAGE=.../squashfs-root/AppRun python3.12 tool/spikes/synth_pick/pick.py \
        --own DIR --extras DIR2 --farm SCRATCH [--extra-lv2 DIR3 ...] [--wavs OUT] [--json OUT]

DIR is what build.sh made (the MIDI player and our own voice); DIR2 is what
../synth_research/build_extras.sh made (string-machine); each --extra-lv2 is a
folder of LV2 bundles unpacked from an upstream release (Surge XT, Cardinal).

Sushi's offline frontend takes MIDI only from the config's events, and those
are notes on channel 1 (json_configurator.cpp, _parse_event). So the notes
come from the spike's player (midiplay.c), first on each track: Sushi hands a
plugin's MIDI output to the next plugin on its track with its channel, notes
and pitch bend included (processor.cpp, output_midi_event_as_internal).

What each synth is put through, all from its default settings unless listed:

  plays    scene 1 on one instance: does anything come out, and is it A3
  range    scene 1: how far a full bend goes, up and down, in semitones,
           each reached in one jump
  glide    scene 5: the same, each reached by a glide (as a finger bends a
           string), and whether the note comes back to where it was
  cross    scene 2: a note on channel 1 while channel 2 bends. 0 semitones
           means the synth keeps channels apart; a full bend's worth means it
           does not, so in one instance a bend on one string bends them all
  listens  scene 3 with the player sending channel k alone, k = 1..6: does
           one instance sound for each channel, and at that channel's note;
           and for channel 3, the bent one, how far its own bend moves it
  six      six tracks, each a player sending one channel and its own synth, as
           six Sushi tracks each connected to one MIDI channel would be: per
           string, the pitch over the render, so that the bent string's bend
           and the other five's steadiness are read off their own outputs.
           One render per string, since the offline frontend writes two
           channels (offline_frontend.h)
  cpu      Sushi's own timings: the synth on scene 4 (a six-note chord struck
           every 0.5 s) in one instance, and the six instances of "six"
  input    scene 3 on one instance, with an audio signal on the track's input
           (a 110 Hz sawtooth plucked every 0.5 s): the level of what that
           changes at the output, against the same render with silence in.
           None of the candidates but our own voice declares an audio input
           Sushi would feed, so for the rest this reads nothing (#290)
  again    scene 1 rendered twice, in two Sushi processes from one config:
           the largest difference between the two outputs. A config is all
           the rig keeps (the probe's rule), so this is "does it come back
           the same"

Pitch is read with YIN on the output (one note at a time, so one pitch), as
the median over a held stretch; a stretch with no stable pitch reads as None.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "synth_research"))
import sushirun as sr  # noqa: E402

SR = sr.SR
PLAYER = "urn:sushi-rig:spike:midiplay"
SIX = {1: 64, 2: 59, 3: 55, 4: 50, 5: 45, 6: 40}   # midiplay.c, scene 3
LENGTH = {1: 4.0, 2: 3.5, 3: 4.0, 4: 8.5, 5: 4.0}

# (label, uri, params by symbol in the port's own units)
SYNTHS = [
    ("mda JX10", "http://drobilla.net/plugins/mda/JX10", {}),
    ("mda DX10", "http://drobilla.net/plugins/mda/DX10", {}),
    ("string-machine", "http://jpcima.sdf1.org/lv2/string-machine-mk2", {}),
    ("Calf Monosynth", "http://calf.sourceforge.net/plugins/Monosynth", {}),
    ("Calf Monosynth, PBend Range 1200", "http://calf.sourceforge.net/plugins/Monosynth", {"pbend_range": 1200.0}),
    ("ZynAddSubFX", "http://zynaddsubfx.sourceforge.net", {}),
    ("Surge XT", "https://surge-synthesizer.github.io/lv2/surge-xt", {}),
    ("Cardinal Synth", "https://distrho.kx.studio/plugins/cardinal#synth", {}),
    ("Sushi simple_synth", "sushi.brickworks.simple_synth", {}),
    ("spike Karplus-Strong voice", "urn:sushi-rig:spike:ksvoice", {}),
    ("spike Karplus-Strong voice, bend range 12", "urn:sushi-rig:spike:ksvoice", {"bend_range": 12.0}),
    ("spike Karplus-Strong voice, bend range 12, decay 20 s, brightness 1",
     "urn:sushi-rig:spike:ksvoice", {"bend_range": 12.0, "decay": 20.0, "brightness": 1.0}),
    ("spike Karplus-Strong voice, input 1", "urn:sushi-rig:spike:ksvoice", {"input": 1.0}),
]


def semis(f: float | None, ref: float | None) -> float | None:
    if f is None or ref is None:
        return None
    return round(12 * float(np.log2(f / ref)), 2)


def note_hz(n: int) -> float:
    return 440.0 * 2 ** ((n - 69) / 12)


def yin_track(y: np.ndarray, fmin: float = 35.0, fmax: float = 1500.0, n: int = 2048, hop: int = 480,
              thr: float = 0.15) -> tuple[np.ndarray, np.ndarray]:
    """(times s, f0 Hz or nan) of a mono signal: YIN (de Cheveigne and
    Kawahara 2002) with parabolic interpolation; silent frames are nan."""
    lo, hi = int(SR / fmax), int(SR / fmin)
    times, f0 = [], []
    peak = float(np.max(np.abs(y))) or 1.0
    for s in range(0, len(y) - n - hi, hop):
        x = y[s:s + n + hi]
        times.append((s + n / 2) / SR)
        if np.sqrt(np.mean(x[:n] ** 2)) < 1e-3 * peak:
            f0.append(np.nan)
            continue
        d = np.array([np.sum((x[:n] - x[t:t + n]) ** 2) for t in range(hi + 1)])
        cum = np.cumsum(d[1:])
        dn = np.ones_like(d)
        dn[1:] = d[1:] * np.arange(1, hi + 1) / np.where(cum > 0, cum, 1)
        tau = None
        for t in range(lo, hi):
            if dn[t] < thr:
                while t + 1 < hi and dn[t + 1] < dn[t]:
                    t += 1
                tau = t
                break
        if tau is None:
            f0.append(np.nan)
            continue
        a, b, c = dn[tau - 1], dn[tau], dn[tau + 1]
        den = a - 2 * b + c
        f0.append(SR / (tau + (0.5 * (a - c) / den if den else 0.0)))
    return np.array(times), np.array(f0)


def held(track: tuple[np.ndarray, np.ndarray], t0: float, t1: float) -> float | None:
    """Median pitch over [t0, t1], or None if under half the frames have one."""
    t, f = track
    sel = f[(t >= t0) & (t <= t1)]
    good = sel[~np.isnan(sel)]
    if len(sel) == 0 or len(good) < len(sel) / 2:
        return None
    return float(np.median(good))


def mono(out: np.ndarray) -> np.ndarray:
    return out.mean(axis=1) if out.ndim == 2 else out


def player(scene: int, only: int = 0) -> dict:
    return {"name": "play", "type": "lv2", "uri": PLAYER}, {
        "processor": "play", "parameters": {"Scene": scene / 5.0, "Only channel": only / 16.0}}


def synth_plugins(name: str, uri: str, params: dict, lv2: str) -> tuple[list[dict], dict | None]:
    if uri.startswith("sushi."):
        plugs = [{"name": name, "type": "internal", "uid": uri}]
        values = {"volume": round(sr._norm(-12.0, -60.0, 12.0), 6)} if uri.endswith("simple_synth") else {}
        return plugs, ({"processor": name, "parameters": values} if values else None)
    info = sr._lv2_ports(uri, lv2)
    plugs = [{"name": name, "type": "lv2", "uri": uri}]
    if info["audio_out"] == 1:
        plugs.append({"name": name + "_to_stereo", "type": "internal", "uid": sr.COPY_UID})
    values = {}
    for k, v in params.items():
        lo, hi, label = info["controls"][k]
        values[label] = round(sr._norm(v, lo, hi), 6)
    return plugs, ({"processor": name, "parameters": values} if values else None)


def config(uri: str, params: dict, lv2: str, scene: int, tracks: int = 1, only: list[int] | None = None,
           heard: int | None = 0, audio_in: bool = False) -> dict:
    """`tracks` tracks, track i a player (sending only[i], 0 for all) then the
    synth; only track `heard` is connected to the output, and with
    `audio_in` track 0 hears the render's input (the player passes it on)."""
    only = only or [0] * tracks
    out_tracks, state = [], []
    for i in range(tracks):
        play, play_state = player(scene, only[i])
        play["name"] = play_state["processor"] = f"play{i}"
        syn, syn_state = synth_plugins(f"synth{i}", uri, params, lv2)
        inputs = [{"engine_bus": 0, "track_bus": 0}] if audio_in and i == 0 else []
        out_tracks.append({"name": f"t{i}", "channels": 2, "inputs": inputs,
                           "outputs": [{"engine_bus": 0, "track_bus": 0}] if i == heard else [],
                           "plugins": [play] + syn})
        state.append(play_state)
        if syn_state:
            state.append(syn_state)
    return {"host_config": {"samplerate": SR}, "tracks": out_tracks, "initial_state": state}


def render(cfg: dict, seconds: float, lv2: str, keep: Path | None = None,
           x: np.ndarray | None = None) -> sr.Result:
    return sr.run(cfg, np.zeros(int(seconds * SR)) if x is None else x, lv2, keep=keep)


def plucked_saw(seconds: float) -> np.ndarray:
    """A 110 Hz sawtooth struck every 0.5 s, falling 40 dB in each, at -12 dB."""
    t = np.arange(int(seconds * SR)) / SR
    saw = 2 * ((110 * t) % 1.0) - 1
    env = np.exp(-(t % 0.5) * np.log(100) / 0.5)
    return 0.25 * saw * env


def synth_cpu(r: sr.Result) -> float | None:
    """Sum of the synth instances' average share of a chunk (Sushi's timings)."""
    vals = [v[0] for k, v in r.timings.items() if "synth" in k and "to_stereo" not in k]
    return round(sum(vals), 2) if vals else None


def failed(r: sr.Result) -> str:
    lines = [ln for ln in r.log.splitlines() if "rror" in ln or "exit" in ln or "short output" in ln]
    return (lines[-1] if lines else r.log.strip().splitlines()[-1] if r.log.strip() else "no log")[:300]


def measure(label: str, uri: str, params: dict, lv2: str, wavs: Path | None) -> dict:
    res: dict = {"synth": label, "uri": uri, "params": params}
    a3 = note_hz(57)

    r = render(config(uri, params, lv2, 1), LENGTH[1], lv2)
    if not r.ok:
        res["plays"] = f"render failed: {failed(r)}"
        return res
    y = mono(r.out)
    res["nan"] = bool(np.isnan(r.out).any())
    res["peak_db"] = float(round(20 * np.log10(max(float(np.max(np.abs(np.nan_to_num(y)))), 1e-9)), 1))
    if wavs:
        sr.write_wav(wavs / f"{label.replace(' ', '_').replace(',', '')}-range.wav", np.nan_to_num(r.out))
    trk = yin_track(np.nan_to_num(y))
    centre, up, down = held(trk, 0.5, 0.95), held(trk, 1.3, 1.95), held(trk, 2.3, 2.95)
    res["plays"] = bool(res["peak_db"] > -60)
    res["centre_vs_A3"] = semis(centre, a3)
    res["bend_up"], res["bend_down"] = semis(up, centre), semis(down, centre)
    if not res["plays"]:
        return res

    r2 = render(config(uri, params, lv2, 1), LENGTH[1], lv2)
    res["again_max_diff"] = None if not r2.ok else float(np.max(np.abs(np.nan_to_num(r.out) - np.nan_to_num(r2.out))))

    r = render(config(uri, params, lv2, 5), LENGTH[5], lv2)
    if r.ok:
        trk = yin_track(np.nan_to_num(mono(r.out)))
        c = held(trk, 0.5, 0.95)
        res["glide_up"], res["glide_down"] = semis(held(trk, 1.35, 1.7), c), semis(held(trk, 2.35, 2.7), c)
        res["glide_back"] = semis(held(trk, 3.1, 3.45), c)
    else:
        res["glide_up"] = f"render failed: {failed(r)}"

    x = plucked_saw(LENGTH[3])
    with_in = render(config(uri, params, lv2, 3, audio_in=True), LENGTH[3], lv2, x=x)
    without = render(config(uri, params, lv2, 3, audio_in=True), LENGTH[3], lv2)
    if with_in.ok and without.ok:
        d = np.nan_to_num(with_in.out) - np.nan_to_num(without.out)
        res["input_changes_output_db"] = float(round(20 * np.log10(max(float(np.sqrt(np.mean(d ** 2))), 1e-12)), 1))
    else:
        res["input_changes_output_db"] = f"render failed: {failed(with_in if not with_in.ok else without)}"

    r = render(config(uri, params, lv2, 2), LENGTH[2], lv2)
    if r.ok:
        trk = yin_track(np.nan_to_num(mono(r.out)))
        res["cross"] = semis(held(trk, 1.3, 1.95), held(trk, 0.5, 0.95))
    else:
        res["cross"] = f"render failed: {failed(r)}"

    listens = {}
    for k in range(1, 7):
        r = render(config(uri, params, lv2, 3, only=[k]), LENGTH[3], lv2)
        if not r.ok:
            listens[k] = f"render failed: {failed(r)}"
            continue
        y = np.nan_to_num(mono(r.out))
        level = 20 * np.log10(max(float(np.sqrt(np.mean(y[int(0.4 * SR):int(0.95 * SR)] ** 2))), 1e-9))
        trk = yin_track(y)
        f = held(trk, 0.45, 0.95)
        listens[k] = {"rms_db": float(round(level, 1)), "vs_note": semis(f, note_hz(SIX[k]))}
        if k == 3:   # the bent string: does one instance bend it on its own channel?
            listens[k]["during_bend"] = semis(held(trk, 1.6, 2.2), f)
    res["listens"] = listens

    six, cpu6 = {}, None
    for k in range(1, 7):
        r = render(config(uri, params, lv2, 3, tracks=6, only=[1, 2, 3, 4, 5, 6], heard=k - 1), LENGTH[3], lv2)
        if not r.ok:
            six[k] = f"render failed: {failed(r)}"
            continue
        cpu6 = cpu6 if cpu6 is not None else synth_cpu(r)
        trk = yin_track(np.nan_to_num(mono(r.out)))
        before, during = held(trk, 0.5, 0.95), held(trk, 1.6, 2.2)
        after = held(trk, 2.95, 3.45)
        six[k] = {"vs_note": semis(before, note_hz(SIX[k])), "during_bend": semis(during, before),
                  "after": semis(after, before)}
        if wavs and k == 3:
            sr.write_wav(wavs / f"{label.replace(' ', '_').replace(',', '')}-six-string3.wav", np.nan_to_num(r.out))
    res["six"] = six
    res["cpu_six_instances_pct"] = cpu6

    r = render(config(uri, params, lv2, 4), LENGTH[4], lv2)
    res["cpu_one_instance_chord_pct"] = synth_cpu(r) if r.ok else f"render failed: {failed(r)}"
    if r.ok and wavs:
        sr.write_wav(wavs / f"{label.replace(' ', '_').replace(',', '')}-strum.wav", np.nan_to_num(r.out))
    return res


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--own", type=Path, required=True)
    ap.add_argument("--extras", type=Path, required=True)
    ap.add_argument("--farm", type=Path, required=True)
    ap.add_argument("--extra-lv2", type=Path, action="append", default=[])
    ap.add_argument("--wavs", type=Path)
    ap.add_argument("--json", type=Path)
    ap.add_argument("--only", help="run only synths whose label contains this")
    args = ap.parse_args(argv)
    lv2 = sr.lv2_farm(args.farm, extra=[args.own, args.extras / "lv2", *args.extra_lv2])
    if args.wavs:
        args.wavs.mkdir(parents=True, exist_ok=True)
    results = []
    for label, uri, params in SYNTHS:
        if args.only and args.only not in label:
            continue
        res = measure(label, uri, params, lv2, args.wavs)
        results.append(res)
        print(json.dumps(res), flush=True)
    if sr.RETRIES:
        print("renders run twice:", *sr.RETRIES, sep="\n  ")
    if args.json:
        args.json.write_text(json.dumps(results, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
