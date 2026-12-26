# sushi-rig

A headless guitar rig built on [Sushi](https://github.com/elk-audio/sushi), Elk
Audio's plugin host. Guitar goes in through an audio interface, through a neural
amp and a chain of LV2 plugins, and back out, with no DAW in the signal path.
You play it, shape it, save it and record it from a web page on a laptop or a
phone.

![The desk: along the top the rig with Stop and Save, six status lamps, the load, the master, Mute, and Play and Edit; down the left the tuner, the song and Record; in the middle the rack, a tab for each channel and Master with a unit for each plugin; on the right a fader for each channel](docs/guide/img/desk.png)

## What it is

- **A rig** is one saved setup: its channels (a guitar, a microphone), the
  effects on each, and the amp. Each rig is one readable file in
  `config/rigs/`, which the rig itself writes when you save.
- **The agent** (`sushi-rig agent`) is the one program that owns the rig. It
  starts and stops it, changes it while it plays, saves it, records it, and
  serves the page.
- **The page** is one screen, the **desk**, laid out like a mixing desk, with
  a **Play** mode for playing and an **Edit** mode for building. A phone gets
  the same desk, stacked to fit.
- **`sushi-rig`**, the Python tool under `tool/`, is everything else: the
  compiler that turns a rig file into what Sushi loads, the checks, the
  recorder, and the commands.

## What you need

- A Linux machine with PipeWire and its JACK layer (`pw-jack`). Sushi's LV2
  support is Linux-only.
- An audio interface, described in `machines/<hostname>.yaml`. The rig's own is
  an Audient iD14, which needs [a one-time volume fix](docs/guide/audio-interface.md).
- Sushi 1.3.0, as `./sushi` at the root of this checkout, and the plugins in
  `plugins/`. Neither is tracked here. Two plugins are built from source:
  the octave's Rubber Band 4.0, by `scripts/build-rubberband4.sh`, and the
  string machine's ensemble, by `scripts/build-string-machine-chorus.sh`.
- For the amp, Carla and the neural amp modeler's LV2 plugin; qpwgraph for the
  connections.
- Python 3.11 or later.

Setting all of that up from scratch is in
[Environment](docs/reference/environment.md), and
[Plugins and portability](docs/reference/plugins.md).

## Start it

```bash
sushi-rig doctor     # once, or when in doubt: is this machine fit to run the rig?
sushi-rig agent      # leave this running
```

Then open <http://127.0.0.1:8029/>, press the rig's name at the top left to
see the rigs, and press **Start** beside one. The first guide, [Getting started](docs/guide/getting-started.md),
walks through it, including how to reach it from a phone.

After a `git pull`, stop the agent and start it again: it keeps running the
code it was started with.

The page is the rig's only control surface, and a rig is always a rig of
channels from `config/rigs/`. The Open Stage Control panel and the v1 configs,
`config/*.json`, that came before them are retired (#139, #218):
`sushi-rig up` starts no panel and runs no v1 config, and
[the v1 workflow](docs/reference/v1-workflow.md#the-open-stage-control-panel-retired)
says how each of the panel's jobs is done now.

## User guides

For playing the rig. Plain steps, a few minutes each.

| Guide | What it covers |
|---|---|
| [Getting started](docs/guide/getting-started.md) | Start the agent, open the page, start a rig |
| [Playing live](docs/guide/playing-live.md) | The desk, Play and Edit, the tuner, Mute, switching rigs, pedals |
| [Setlists](docs/guide/setlists.md) | The songs of a set in order: make one, play it, Next and Back |
| [Playing out](docs/guide/playing-out.md) | The phone at home or on its hotspot, when it cannot reach the laptop, the lid closed |
| [Shaping a sound](docs/guide/shaping-a-sound.md) | Plugins, dials, the light, the amp, undo |
| [Mixing](docs/guide/mixing.md) | Channel volumes and the master |
| [Saving and going back](docs/guide/saving.md) | Save, Save as, Revert |
| [Building a rig](docs/guide/building-a-rig.md) | A new rig, channels and inputs, deleting a rig |
| [Use a channel from another rig](docs/guide/channel-from-another-rig.md) | Any rig's channel, loaded onto a channel of yours |
| [Tremolo, flanger, tape echo and shimmer](docs/guide/effects.md) | Four effects, their knobs, and how to try one |
| [String machine and synth lead](docs/guide/string-machine.md) | The string-machine and synth-lead rigs, and what to try on each |
| [Recording](docs/guide/recording.md) | Takes, what is in a take's folder, names |
| [The audio interface](docs/guide/audio-interface.md) | The iD14's volume fix, and one side going quiet |
| [When something's wrong](docs/guide/troubleshooting.md) | No sound, restarting the agent after an update, `doctor`, the terminal commands |

[The guides' index](docs/guide/README.md) has the few words they all use.

## Reference

For looking things up.

| Page | What is in it |
|---|---|
| [The rig file](docs/reference/rig-file.md) | `config/rigs/<name>.yaml`, and what the compiler makes of it |
| [The setlist file](docs/reference/setlist-file.md) | `config/setlists/<name>.yaml`: the songs of a set, each a rig, which C steps through |
| [The machine file](docs/reference/machine-file.md) | Which physical ports play which role |
| [Commands](docs/reference/commands.md) | Every `sushi-rig` command |
| [The agent](docs/reference/agent.md) | Its routes and rules |
| [The web UI](docs/reference/web-ui.md) | How the page behaves, control by control |
| [MIDI](docs/reference/midi.md) | Pedals and controllers |
| [Takes](docs/reference/takes.md) | What a recording is on disk |
| [Plugins and portability](docs/reference/plugins.md) | `plugins/`, the manifest, choosing a plugin |
| [Environment](docs/reference/environment.md) | Setting up a machine, and `doctor` |
| [Dependencies](docs/reference/dependencies.md) | What the rig runs on, the versions, and how to check for newer ones |
| [Tests and CI](docs/reference/testing.md) | Running the suites; the rule about `config/rigs/` |
| [The v1 workflow](docs/reference/v1-workflow.md) | The retired v1 configs and Open Stage Control panel: what each part, and each of the panel's jobs, is now |
| [Repository layout](docs/reference/repository-layout.md) | What each folder is for |

## Design

For why it is built this way: [the problem and the architectural
decision](docs/design/problem-and-decision.md), the
[quality principles](docs/design/principles.md),
[where v2 is going](docs/design/v2.md),
[what this project owns](docs/design/ownership.md), and the
[original brief](docs/design/IMPLEMENTATION_BRIEF.md), kept as history. They are
indexed in [docs/design](docs/design/README.md). Decisions from 24 Dec 2026 on
are [architecture decision records](docs/adr/README.md).

## What changed, and when

[changes/](changes/README.md) is the dated record, a file per change: what
was done, what was found on the rig, and what was decided (`sushi-rig
changes` prints it newest first). Before 2026-12-24 it is
[MANIFEST.md](MANIFEST.md), kept as it stood then. The backlog is in
[GitHub Issues](https://github.com/SonnyDewfall/Sushi/issues).
