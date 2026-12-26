# Synth pick (#289): a string-like synth that Sushi can drive

Which synth should the first guitar-MIDI rig (#291) drive? This spike holds
the tools to put every candidate through the same renders in Sushi 1.3.0,
offline, and what could be read from the candidates' source and TTL. The
summary and the recommendation are in
[the MIDI rig design page](../../../docs/design/midi-rig.md#which-synth-the-289-findings).
Written 2026-12-24.

**No render result is published here yet.** The renders were run once, on a
copy of Sushi that was not cleared for use, so their results are held back
until Sonny decides whether they stand; they can also be run again on a
cleared Sushi (CI's container image, or the rig's own `./sushi`). Everything
below is read from source or from TTL. Nothing ran on the rig, and nothing
was heard.

## The tools

Sushi's offline frontend takes MIDI only from the config's events, and those
carry notes on channel 1 alone (Sushi 1.3.0 `json_configurator.cpp`,
`_parse_event`). So a small LV2 plugin of the spike's, `midiplay.c`, sits
first on each track and plays a fixed script. Sushi hands a plugin's MIDI
output to the next plugin on its track with the channel kept, notes, pitch
bend, aftertouch and CC 1 included; every other CC is dropped there
(`processor.cpp`, `output_midi_event_as_internal`).

| Scene | What it sends |
|---|---|
| 1 range | A3 on channel 1; a full bend up in one jump, then full down, then centre |
| 2 cross | A3 on channel 1 while channel 2, with no note, bends full up |
| 3 six | six strings on channels 1–6 (E4 B3 G3 D3 A2 E2), strummed; channel 3 glides up a full bend and back |
| 4 strum | scene 3's chord struck every 0.5 s for 8 s |
| 5 glide | scene 1 with each bend reached by a 0.25–0.5 s glide, as a finger bends a string |

`pick.py` renders each synth through them and reads the output: the pitch
(YIN, as a median over a held stretch), whether a bend on one channel moves a
note on another, whether one instance sounds on each of the six channels and
bends on its own, six instances each fed one channel, Sushi's own timings,
two renders from one config compared, and whether an audio input reaches the
output. Its docstring says how each is read.

- **Six instances** stand in for six Sushi tracks each connected to one MIDI
  channel of the pickup's port, which Sushi supports: `connect_kb_to_track`
  takes a channel, and `midi_dispatcher.cpp` sends a message only to that
  channel's tracks and to omni ones.
- **`ksvoice.c`** is a plucked string of our own (Karplus-Strong), written so
  that "write our own" can go through the same renders. One string per MIDI
  channel, each bent by its own channel; the bend range, decay, brightness,
  how much of the audio input feeds the strings, and the level are control
  ports. Its MIDI input supports MIDI events alone.
- **ksvoice-midi** (`urn:sushi-rig:spike:ksvoice-midi`, `ksvoice-midi.ttl`)
  is `ksvoice.c` built with `-DKS_MIDI_ONLY`: the same strings with no audio
  input, and so no `input` control, its ports numbered from 0. It is the one
  a synth channel can lead with. A rig file's synth is a plugin with no audio
  input and an output (#286, rig-file.md, "Synth channels"), so the compiler
  refuses ksvoice itself at the head of a synth channel. ksvoice, fed audio,
  stays for #290's one track taking audio and MIDI at once (pickup day's
  step 16).
- **`build.sh`** builds the three plugins (the player, ksvoice and
  ksvoice-midi); string-machine comes from
  `../synth_research/build_extras.sh`.
- **`day-ports.txt`** holds the `plugin-ports.txt` lines for string-machine's
  synth, ksvoice-midi and ksvoice, which pickup day appends to the rig's table once
  the bundles are built (docs/design/pickup-day.md, Part 5). None is in
  the committed table, because CI's image builds none of them.
  `tool/tests/test_pickup_day_rigs.py` compiles the day's rigs with
  them.

## The candidates

| Candidate | Version | Where from |
|---|---|---|
| mda JX10, DX10 | 1.2.10-2build1 | Ubuntu 24.04 `mda-lv2`; source at v1.2.10 (gitlab.com/drobilla/mda-lv2) |
| Calf Monosynth | 0.90.3-4build2 | Ubuntu 24.04 `calf-plugins` |
| ZynAddSubFX | 3.0.6-6build3 | Ubuntu 24.04 `zynaddsubfx-lv2` |
| ACE Fluid Synth | Ardour's, in Ubuntu 24.04's `/usr/lib/lv2` | |
| string-machine | 7050cb1 | built by `../synth_research/build_extras.sh` |
| Surge XT | 1.3.4 | source at `release_xt_1.3.4`, read in part |
| Cardinal | 26.02 | not read |
| sfizz | 1.2.3 | the LV2 TTL template in `sfizz-ui` 1.2.3 (`plugins/lv2/sfizz.ttl.in`) |
| Sushi simple_synth | Sushi 1.3.0 | its source |
| our own plucked string | this spike | `ksvoice.c`; ksvoice-midi is the same source with `-DKS_MIDI_ONLY` |

Surge XT, Cardinal and sfizz have no Ubuntu 24.04 package. Their upstream
Linux releases were fetched once, by a route that went round a refusal, so
nothing from them is used here: Surge XT's and Cardinal's TTL included.

## What the probe says

`sushi-rig probe` from master as it was on 2026-12-24 (7e326c1), before #285,
said every candidate it was run on was not drivable. The column below is
`sushi-rig probe` run with the #285 change as it stood that day, before it was
merged (an atom input that declares `atom:supports midi:MidiEvent` and nothing
else no longer fails). #285 has since merged, so it is what master's probe
says today. It is not run again here.

| Synth | With #285's rule | What its TTL declares |
|---|---|---|
| mda JX10 | **drivable** | one atom input, MIDI only; 24 control ports; no state, no `patch:writable` |
| mda DX10 | **drivable** | one atom input, MIDI only; 16 control ports |
| string-machine | **drivable** | one atom input, MIDI only; 29 control ports; extension data: programs and options, no state |
| our own plucked string | **drivable** | one atom input, MIDI only; 5 control ports |
| ksvoice-midi (added 2026-12-26) | **drivable** | one atom input, MIDI only; 4 control ports; no audio input (master's probe, over a bundle built by `build.sh`) |
| Calf Monosynth | not drivable | `state:interface`; its MIDI input also supports `atom:Property`. A `PBend Range` port (0–2400 cents) and a `MIDI Channel` port (0–16) |
| ZynAddSubFX | not drivable | `state:interface`, worker; its input also supports `atom:String`; 16 generic control ports |
| ACE Fluid Synth | not drivable | `state:interface`, one `patch:writable` (`sf2file`), worker |
| sfizz 1.2.3 (template) | (not probed) | `state:interface`, `patch:writable` `sfzfile` (the library), worker; its input also supports `patch:Message`, `time:Position` and two of its own |

## Read from source

- **string-machine keeps each channel apart** (`StringSynth.cpp` at 7050cb1):
  a `Controllers` per channel, each voice tagged with its channel and bent by
  that channel's bend. So one instance can bend one string of a chord. Its
  bend range is that channel's RPN 0, default 2, with no control port. It
  also reads CC 7 and CC 11 as the channel's volume and expression.
- **mda JX10 and DX10 ignore the channel** ("status byte (all channels)",
  `mdaJX10.cpp` and `mdaDX10.cpp` at v1.2.10), so one instance bends every
  note together. JX10's bend is fixed at ±2: exp(0.000014102 × 8191) = 1.1224,
  and it reads no RPN. DX10 applies a bend only when a note starts ("pitch
  bend not updated during note"). Both take CC 7 as volume.
- **Surge XT starts with MPE off** (`SurgeSynthesizer.cpp` at
  `release_xt_1.3.4`). Only an MPE Configuration Message (RPN 6) or saved
  state turns it on. RPN 0 on channel 1 sets the global bend range and on
  channel 2 the per-note one, which defaults to 48.
- **Sushi passes few CCs to a synth.** A track connected to a MIDI port for
  keyboard events gets notes, pitch bend, aftertouch and CC 1; every other CC
  goes only to CC mappings (`midi_dispatcher.cpp`, `send_midi`). A
  `raw_midi` connection passes everything, RPNs included. So an RPN that sets
  a bend range or switches MPE on reaches a synth only through a `raw_midi`
  connection, and only if something sends it after every start: neither the
  pickup (not known) nor a Sushi config (which can't send CCs) does today.
- **Sushi registers only control ports** as an LV2 plugin's parameters
  (`lv2_wrapper.cpp`, `_register_parameters`). A `patch:writable` is never a
  parameter, so a config cannot set sfizz's library, or anything else a
  plugin keeps that way.
- **Sushi's simple_synth drops pitch bend** and plays one note, the highest
  held (`simple_synth_plugin.cpp`).
- **Sushi 1.3.0 provides the LV2 worker and implements LV2 state**
  (`lv2_worker.cpp`, `lv2_state.cpp`), so neither stops a plugin loading.
  What a rig can't do is keep state that lives outside a config.

## Not done

- **Every render.** Held back, as above. Until they are run on a cleared
  Sushi, nothing here says how any candidate plays, bends, costs in CPU or
  comes back after a restart.
- **Surge XT's and Cardinal's TTL,** and anything about Cardinal.
- **Sushi's MIDI input.** No ALSA sequencer exists in the container, so the
  renders send notes from a plugin on the track, never from a port.
- **sfizz,** beyond its TTL template; and any SFZ library.
- **Anything on the rig, and any listening.**

## Running it

Needs python3.12 with Ubuntu's `python3-lilv` and numpy, gcc, `lv2-dev`, and
a cleared Sushi 1.3.0: CI's container image, or the rig's own `./sushi`
unpacked with `--appimage-extract`.

```
tool/spikes/synth_pick/build.sh OWN
tool/spikes/synth_research/build_extras.sh EXTRAS
SUSHI_APPIMAGE=.../squashfs-root/AppRun python3.12 tool/spikes/synth_pick/pick.py \
    --own OWN --extras EXTRAS --farm SCRATCH [--extra-lv2 DIR ...] \
    --json results.json [--only LABEL] [--wavs DIR]
```

All the candidates take about an hour, one after another. Run nothing else
alongside, or the CPU figures mean little.
