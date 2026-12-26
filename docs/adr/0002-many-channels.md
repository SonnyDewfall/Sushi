# ADR-0002: Many channels, and adding one without a restart

- **Status:** Accepted
- **Date:** 2026-12-24 (proposed and accepted that day)
- **Decided by:** Sonny
- **Issue:** #400, part of #283

The evidence, the diagrams and the detail are in
[Many channels, easily](../design/channels.md). This record is the decision,
with Sonny's answers, and says which of its facts are measured and which are
still read from Sushi's source.

## Context

- **A rig has at most three channels.** Sushi 1.3.0's JACK frontend has eight
  audio outputs and eight inputs. That number is a constant in its source
  (`MAX_FRONTEND_CHANNELS`, `base_audio_frontend.h:27`) and can't be changed
  by config or while Sushi runs. Our compiler gives the master two outputs
  and every channel two for its stem, so three channels fill them
  (`rigfile.py:1508-1513`).
- **A MIDI rig needs more.** An amped guitar, a dry guitar (#128), a pad and
  a bass split by string (#286) make four channels.
- **Adding or removing a channel is a restart:** a few seconds without sound.
- **Sushi can change its graph while it plays.** Over gRPC, Sushi 1.3.0 can
  create a track, its plugins and its send, and connect its outputs and its
  MIDI, all without locks in the audio thread. It cannot add an audio or
  MIDI port while it runs. A track it adds runs after the master, so that
  channel is one 64-sample chunk (1.3 ms) late in the mix until the next
  restart: the master's return takes what a track sends before the return
  has run that chunk, and anything later a chunk later
  (`return_plugin.cpp:58-60`). Read from source; what has been tried is in
  "What is measured" below.
- **Live removal has failed before.** #190's probe saw Sushi stick in 3 of
  300 removals. `delete_track` alone was clean 300 times in 300.
- **Recording uses the outputs.** A stem is a Sushi output. The master is
  recorded from its own output, which the monitors also hear, and a dry file
  from the interface's socket, so neither takes an output of its own.
- **Sonny's notes, 24 Dec:** if Sushi stays at eight outputs, recording
  shouldn't decide how many channels a rig can have. He suggests a recording
  panel, a live mode with recording off, and a single recording of
  everything. Then (#400's body): three recording groups that each rig names
  and fills, and channels named by input and amp, not by instrument.

## Options considered

| | Option | Gives | Costs |
|---|---|---|---|
| A | **Rebuild Sushi** with more outputs | every channel keeps a stem | a build of our own on the rig and in CI, carried through upgrades; Sonny's yes to install it; still a restart to add |
| B | **Recording decides the stems**: a recording panel, an "everything" recording (the master and dry files), a live mode with no stems | more than three channels on today's Sushi; live mode for playing out | `emit`, the take planner and `take check` change; a channel without a stem is recorded only in the mix; a mode switch is a restart until it is probed live |
| C1 | **Add live, as a new track** | a synth layer added without a gap | 1.3 ms late until the next restart; a probe on the JACK frontend first; a socket channel also needs a PipeWire link made live |
| C2 | **Add live into spare tracks** the compiler leaves ahead of the master | in order, no delay | a track can't be renamed, so the agent maps channels to spare tracks; an empty track's cost is unknown |
| D | **Leave it** | nothing to build | doesn't meet #400 |

For any live option, removing a channel would mute its send at once (ramped
over 10 ms, as a mute is today) and take the channel out at the next
restart, so `delete_track` is never needed while the sound plays.

## Decision

**Accepted by Sonny, 24 Dec: B now, then C1 for synth channels, not A.**

1. **B: recording decides the stems.** A rig says how it records. Channels
   without a stem are heard through the master only. Until a rig has more
   than three channels it behaves as it does today, so no rig file or sound
   reference changes.
2. **C1: add live, as a new track, for synth channels first.** Live add is
   turned on only after the probe on the JACK frontend shows it clean every
   time. Remove by muting the send at once (ramped) and dropping the track at
   the next restart. C2 only if the 1.3 ms turns out to matter.
3. **Not A.** Revisit with its own ADR if more than three separate stems in
   one take are ever wanted.

Sonny's decisions, 24 Dec:

- **Three separate stems in one take is enough.** B's limit is accepted.
- **A live-added channel may sit out of the rig file's order** until the next
  restart, 1.3 ms late in the mix. So C1, not C2.
- **Live mode is a switch on the desk.** It turns recording off for the
  night, whatever the rigs say. Each rig's recording groups stay a setting of
  the rig, and come back when live mode is off.
- **Three recording groups, A, B and C,** on outputs 2-3, 4-5 and 6-7, beside
  the master on 0-1. Each rig names them and fills them: any channel in any
  group, or in none. His own layout (a guitar group, vocals, an aux guitar
  group) is one rig's choice, not something fixed in code.
- **Channels are named by input and amp,** "input N, through its own NAM" or
  "input N, dry", never by instrument. One iD14 input may feed several
  channels. A MIDI channel takes the pickup and uses no input.
- **The input layout, the tuner and the amps** are
  ADR-0003's (`0003-amp-per-channel.md`, #128; accepted by Sonny on 24 Dec,
  not yet merged here, so not linked): an amp per channel, each in a Carla
  of its own; the tuner always on iD14 input 1 (Sushi in 7); no vocal mic
  when an instrument is on iD14 input 2; existing rigs keep one shared amp.
  The USB mic (in 4) is a workaround to be tested later, not part of the
  default layout; when it is used, it goes to group C.
- **The set-up screen is #408:** the inputs, tracks and outputs tables on the
  desk, for any device. The recording groups, and ADR-0003's switch between
  a shared amp and an amp per channel, are set there.

## What is measured, and what is still a hypothesis

"Measured" here means by the probe below, on Sushi 1.3.0 (the release's
AppImage) on a dummy JACK server in a Linux container, on 24 Dec: twelve
runs of twenty adds and mutes, under four busy loops. Not yet in CI's own
image, which is what counts for merging, and not on the laptop.

| Fact | Where it stands |
|---|---|
| Eight outputs, fixed in Sushi's build | Read from source (`base_audio_frontend.h:27`); the compiler's limit is tested |
| Sushi 1.3.0 can create a track, an LV2 plugin, a send, and connect inputs, outputs and keyboard MIDI while it plays | Measured: every call answered and read back, 8 to 61 ms each. The keyboard connection carried no MIDI (no sequencer in a container) |
| A live-added track is one 64-frame chunk (1.3 ms) late in the master | Measured: exactly 64 frames, every add, plain and JX10. Its own stem is not late |
| The channels already playing are untouched by an add | Measured: the playing channel's stem equal to its input at every frame of every run |
| Muting the send removes a channel with no click | Measured: the send's gain never stepped more than 0.29 in 2 ms, in or out (a 10 ms ramp is about 0.2, a cut 0.5 or more); nothing of it in the master afterwards |
| Clean twenty times running | Measured: 240 adds and mutes in all, every one clean |
| **The order of an add matters** | Measured, and new: a send bypassed before it has a destination leaves its ramp half-way, and once pointed plays about 9 ms of its source into the master, at -11 to -14 dBFS, before it is un-bypassed. Clean when the send is pointed at the master first, then bypassed, the ramp left to run out, and the source connected last |
| `delete_track` while the sound plays | Measured offline: stuck 3 in 300 with processors removed first (#190). Never done here |
| Clean on the laptop, under PipeWire, with realtime scheduling and the iD14 | Not tried; for Sonny to run on his rig |
| Whether 1.3 ms is heard | Not tried; for Sonny's ear on the rig |
| The CPU of many channels on the laptop | Not measured |

**The probe** is `tool/tests/test_live_add_sushi.py` (#400), a `slow` test
for CI's rig container: Sushi 1.3.0 on a dummy jackd, with ALSA's sequencer
stood in for, so the keyboard connection carries no MIDI and the synth's
note is sent over gRPC. It runs in JACK's freewheel mode, held to the
clock, so it shows what a graph change does to the audio, not whether a
machine keeps time while one is made: that is the laptop's to show. Its
analysis is also tested on simulated recordings.

## Consequences

- A rig can have as many channels as its inputs, Sushi's 32 tracks and the
  CPU allow. A synth channel uses no input.
- New work, now that #286 has merged (#407, 24 Dec):
  - a `recording:` setting and the desk's recording panel;
  - `emit` allocating stems by it;
  - the take planner and `take check` accepting channels without a stem;
  - the desk's live-mode switch;
  - live add for synth channels, in the probe's order (send pointed,
    bypassed and its ramp run out before the source is connected), once the
    probe passes in CI;
  - the mute-then-drop remove;
  - the set-up screen, #408.
- A take of a rig with more than three channels has stems for at most
  three. The rest are in `master.wav`, and socket channels also have their
  dry files.
- Sushi stays Elk's release. Nothing is installed on the rig for this.
- Not yet known: the probe's result in CI, whether a live add is clean on
  the laptop, whether 1.3 ms is heard, and the CPU of many channels on the
  laptop.
