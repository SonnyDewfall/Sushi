# Mute all on a real Sushi (#224): the master's own mute, and the stems

Whether muting the master track itself silences what the monitors get while
every channel's stem, what a take records, plays on; and whether a channel
muted on its own (its send bypassed, #210) stays muted after Unmute. Run
2026-11-28 in a container, not on the rig: CI's rig image with the real Sushi
1.3.0 release AppImage (`sushi-rig-ci-harness`, built from `ci/Dockerfile`)
plus jackd2, as the tuner spike ran (`tool/spikes/tuner/README.md`). Sushi on
JACK's dummy driver at 48 kHz and a 256 period, with the tuner spike's ALSA
sequencer stand-in preloaded.

## What was run

`guitar_vocal`, compiled by the real compiler against `machines/example.yaml`
(two channels, their plugins, their sends, the master's return and limiter;
the guitar stem on Sushi's outputs 2 and 3, the vocal's on 4 and 5, the
master on 0 and 1). A 220 Hz sine into the guitar's input, 330 Hz into the
vocal's. Each change made by the agent's own calls over gRPC
(`live.read_live_parameter`, `agent.check_parameter`,
`live.set_live_parameter`, `live.set_live_bypass`), a connection each, then
1.5 s of all six outputs recorded after 0.5 s to settle. In the master, each
channel's tone is its fundamental, by correlation.

## What it found (`results/guitar_vocal.json`)

| Phase | Master RMS | Guitar's tone in the master | Vocal's tone in the master | Guitar stem | Vocal stem | `master` `mute` |
|---|---|---|---|---|---|---|
| playing | −14.4 dBFS | −23.3 | −17.0 | −25.5 | −14.7 | 0 |
| vocal muted alone (its send bypassed) | −25.4 | −23.2 | −78.9 | −25.4 | −14.9 | 0 |
| **Mute all on** | **silence (every sample 0)** | — | — | **−25.5** | **−14.7** | 1 |
| Mute all off | −25.5 | −23.2 | −87.6 | −25.5 | −14.7 | 0 |
| vocal unmuted | −14.5 | −23.2 | −17.3 | −25.5 | −14.9 | 0 |
| started muted (`muted_master`, what `up --muted` loads) | **silence** | — | — | −25.4 | −14.7 | 1 |
| Unmute | −14.2 | −23.1 | −18.3 | −25.4 | −14.6 | 0 |

- The master track's `mute` is a parameter Sushi lists as automatable, and
  set over gRPC it takes the master's output to digital silence, while both
  stems play on at their level to a tenth of a dB.
- A channel muted on its own stays muted through Mute all and Unmute: its
  tone in the master stays 60 dB and more below where it plays (what is left
  is the guitar chain's chorus and delay, not the vocal).
- A config with the master's mute in its `initial_state` starts silent, and
  Unmute brings it in.

## What it does not say

- The rig: PipeWire's JACK, the interface, the monitors. Heard by nobody.
- The take's own `master.wav` is the master's output, so it is silent while
  muted, as the monitors are; the channel stems are what keep recording.
- The agent and the page were not run here: their side is the fast suite's
  (`tests/test_mute_all.py`, the Chromium tests), against fakes.

## Running it

```bash
# CI's rig image with jackd2 beside it, as tool/spikes/tuner/Dockerfile builds it
docker run --rm -v "$PWD:/w:ro" -w /w sushi-rig-ci-jackd bash -c '
  gcc -shared -fPIC -O2 -o /tmp/seq.so tool/spikes/tuner/alsa_seq_standin.c &&
  PYTHONPATH=tool/src python3 tool/spikes/master_mute/probe.py --sushi /rig/sushi \
    --lv2-path /rig/plugins --root /w --preload /tmp/seq.so --json result.json'
```

On a machine with `/dev/snd/seq` and jackd, drop `--preload`. It stops every
process it starts (jackd, both Sushis, its JACK client) by its own handle.
pytest never collects this folder.
