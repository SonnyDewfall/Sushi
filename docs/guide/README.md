# User guides

How to play, shape, save and record with the rig, one guide for each thing you
do with it. Each takes a few minutes to read. Start with the first; after that,
read whichever you need. On the rig's page, **Help** opens them, served by
the rig itself, so they work without the internet, on a phone too.

A few words used throughout:

- A **rig** is one saved setup: its channels, the effects on each, and the amp.
- A **channel** is one input (a guitar, a microphone) with its own row of effects.
- A **plugin** is one effect. On the page each plugin is a **unit** in the rack.
- The **agent** is the small program that runs the rig and serves the page you
  control it from.
- The **desk** is the page: one screen, laid out like a mixing desk, made of
  **plates** with their names on them (**RIG**, **STATUS**, **RACK**,
  **MIX** and the rest). On a phone the same plates are stacked one under
  another.
- **Play** and **Edit** are the page's two modes. Play is for playing: what
  could change the rig's shape by accident is held. Edit is for building. See
  [Playing live](playing-live.md#play-and-edit).
- The **panel** opens over the rack with the rest: the rigs, setlists,
  plugins, takes, pedals, messages and help, each a tab, and a plugin's or a
  channel's whole set of controls.

The page's messages use a few names of their own:

- **Sushi** is the effects engine: the program the plugins run in. "Sushi
  exited" and "Sushi did not answer" are about that program.
- **Carla** is the program the amp runs in. "Carla is not running" means the amp
  has stopped.
- **Stems** are a take's sound files, one for each thing recorded: "5 stems"
  is five files.

![The desk at a laptop's size: along the top the RIG plate with Stop, the rig's name and Save, then STATUS with six lamps, LOAD, MASTER, MUTE and MODE with Play lit; under them the message line and Undo; down the left TUNER, SETLIST and RECORD; in the middle the RACK with a tab for each channel and Master, and a unit for each plugin with its dials, More, a remove key, a pedal key and its light; on the right MIX with a fader for each channel](img/desk.png)

## Where the page tells you things

- **The RIG plate**, at the top left: the rig's name, and under it whether it
  is up and for how long (**Up 12 min**). **Unmeasured** beside it is normal:
  nothing in the rig listens to its own sound yet, so the page says the rig
  is up but never claims it sounds right.
- **The STATUS plate**: six lamps, **Agent**, **Engine**, **Amp**, **Links**,
  **Pedals** and **Record**. Green is up and well, red is something wrong,
  dark is off or not known. Hover over a lamp for what it means.
- **The message line**, under the top row. Every answer to something you did
  is said there: what worked ("Saved electric_board"), what was refused, and
  what a second press of a key would do. It is one line; hover over it for
  all of it, or press it to open **Messages**, which lists everything said,
  whole, with its time. **Undo** is at its right.

The page never asks a question in a box. Where a press could lose something
that **Undo** cannot bring back, the key itself asks: **Stop** turns red and
reads **Sure?**, and the message line says what a second press does. Press it
again within eight seconds to go ahead, or leave it and it lets go.

| Guide | What it covers |
|---|---|
| [Getting started](getting-started.md) | Start the agent, open the page, start a rig, reach it from a phone |
| [Playing live](playing-live.md) | Play and Edit, the tuner, Mute, switching rigs, pedals, the visualiser |
| [Setlists](setlists.md) | The songs of a set in order: make one, play it, Next and Back |
| [Playing out](playing-out.md) | The phone at home, on its hotspot or the laptop's, when it cannot reach the laptop, the lid closed |
| [Shaping a sound](shaping-a-sound.md) | Plugins, dials, the light, the amp, undo |
| [Mixing](mixing.md) | Each channel's volume, and the master |
| [Saving and going back](saving.md) | Save, Save as, Revert |
| [Building a rig](building-a-rig.md) | A new rig, a channel's input and order, removing a channel, deleting a rig |
| [Use a channel from another rig](channel-from-another-rig.md) | Any rig's channel, loaded onto a channel of yours |
| [Tremolo, flanger, tape echo and shimmer](effects.md) | Four effects: what each knob does, and how to try one |
| [String machine and synth lead](string-machine.md) | The string-machine and synth-lead rigs, and what to try on each |
| [Recording](recording.md) | Takes, what is in a take's folder, names |
| [The audio interface](audio-interface.md) | The iD14's volume fix, and what to do if one side goes quiet |
| [When something's wrong](troubleshooting.md) | No sound, restarting the agent after an update, `doctor`, the terminal commands |

The pictures in these guides are of the real page, run against a stand-in rig,
so the rig's name, its plugins and its values are examples. Yours will differ.

For the detail behind any of this (the files, the commands, what the agent
does), see the [reference](../reference/README.md).
