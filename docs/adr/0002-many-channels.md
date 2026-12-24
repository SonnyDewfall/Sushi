# ADR-0002: Many channels, and adding one without a restart

- **Status:** Proposed
- **Date:** 2026-12-24
- **Decided by:** (open: Sonny)
- **Issue:** #400, part of #283

The evidence, the diagrams and the detail are in
[Many channels, easily](../design/channels.md). This record is the decision
to be made.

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
  restart. All of this is read from source, not tried on the rig.
- **Live removal has failed before.** #190's probe saw Sushi stick in 3 of
  300 removals. `delete_track` alone was clean 300 times in 300.
- **Recording uses the outputs.** A stem is a Sushi output. The master is
  recorded from its own output, which the monitors also hear, and a dry file
  from the interface's socket, so neither takes an output of its own.
- **Sonny's notes, 24 Dec:** if Sushi stays at eight outputs, recording
  shouldn't decide how many channels a rig can have. He suggests a recording
  panel, a live mode with recording off, and a single recording of
  everything.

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

**Open for Sonny.** What is proposed:

1. **B now.** A rig says how it records. Channels without a stem are heard
   through the master only. Until a rig has more than three channels it
   behaves as it does today, so no rig file or sound reference changes.
2. **C1 next, for synth channels.** Live add, after a probe on the JACK
   frontend shows it is clean every time. Remove by muting at once and
   dropping at the next restart. Use C2 only if the 1.3 ms turns out to
   matter.
3. **Not A for now.** Revisit with its own ADR if Sonny wants more than
   three separate stems in one take.

Left for Sonny to say:

- whether B's limit (three stems at most in one take) is acceptable;
- whether live mode should be a setting of the rig file or of the desk;
- whether a live-added channel should be allowed to differ from the rig
  file's order until the next restart.

## Consequences

If accepted as proposed:

- A rig can have as many channels as its inputs, Sushi's 32 tracks and the
  CPU allow. A synth channel uses no input.
- New work, after #286 has merged:
  - a `recording:` setting and the desk's recording panel;
  - `emit` allocating stems by it;
  - the take planner and `take check` accepting channels without a stem;
  - the live-add probe, then live add for synth channels;
  - the mute-then-drop remove.
- A take of a rig with more than three channels has stems for at most
  three. The rest are in `master.wav`, and socket channels also have their
  dry files.
- Sushi stays Elk's release. Nothing is installed on the rig for this.
- Not yet known: whether a live add is clean on the laptop, whether 1.3 ms is
  heard, and the CPU of many channels on the laptop.
