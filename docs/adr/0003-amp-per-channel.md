# ADR-0003: An amp per channel, each in a Carla of its own

- **Status:** Accepted
- **Date:** 2026-12-24
- **Decided by:** Sonny, 24 Dec 2026
- **Issue:** #128

## Context

**What Sonny wants (#128, 24 Dec).** Several neural amps at once, one on
each channel that asks for one. A channel is named by its input and whether
it has an amp: "input N through its own NAM" or "input N dry". Nothing is
named for an instrument. One socket of the iD14 can feed several channels,
for example input 2 dry beside input 2 through a NAM. The tuner taps a socket
before any amp. The layout Sonny gave (#128, "Sonny, 24 Dec (5)"):

| Sushi input | From |
|---|---|
| in 0 | iD14 input 1, through its own NAM |
| in 1 | iD14 input 1, dry |
| in 2 | iD14 input 2, through its own NAM |
| in 3 | iD14 input 2, dry |
| in 4–6 | free |
| in 7 | the tuner, before any amp |

```mermaid
flowchart LR
  s1["iD14 input 1"] --> n1["NAM-in1-amp<br/>(Carla-in1-amp)"]
  s1 --> i1["in 1: input 1 dry"]
  s1 --> i7["in 7: the tuner"]
  n1 --> i0["in 0: input 1 through its NAM"]
  s2["iD14 input 2"] --> n2["NAM-in2-amp<br/>(Carla-in2-amp)"]
  s2 --> i3["in 3: input 2 dry"]
  n2 --> i2["in 2: input 2 through its NAM"]
  subgraph sushi["Sushi"]
    i0
    i1
    i2
    i3
    i7
  end
```

The names in the boxes are the ones this ADR proposes, for a rig whose
channels are called `in1-amp` and `in2-amp`. A rig names its own channels.

**How the amp runs today.** Each fact is marked: **read** in this repo's
code, **measured** in this container, or **source**, read in Carla 2.5.8's
source (tag v2.5.8, 4f94d61).

- One `amp:` per rig file. It compiles to the config's `_amp`
  (`rigfile.py`, `compile_rig`), and `amp.prepare` writes one Carla project
  that holds one NAM, named `NAM` (`amp.carla_project`). *Read.*
- `amp.amp_patchbay` redirects every link from the guitar role's socket into
  Sushi through `NAM:Input` and `NAM:Output`. The tuner's link is left alone.
  So **every** channel on that socket hears the one amp. *Read.* Six
  committed rigs have two channels on `guitar-in` (clean-delay, delay,
  godless, hard-feelings-octave, interesting-3 and reverse-reverb), and
  both channels hear that amp. *Read, from `config/rigs/`.*
- Carla is started as `pw-jack carla -n <project>` (`rig.plan_children`). The
  agent talks to it on OSC port 22752, as plugin 0
  (`amp.CARLA_OSC_PORT`, `CARLA_PLUGIN_ID`). *Read.*
- A model change rewrites the project and restarts Carla
  (`supervisor.Supervisor.restart_amp`). *Read.*
- NAM can't run in Sushi, because its model is an `atom:Path` that Sushi's
  LV2 wrapper doesn't bridge (`amp.py`'s docstring). *Read.*

**What Carla does with more than one NAM.** The spike is
`tool/spikes/amp_hosting/`. It ran Ubuntu 24.04's Carla 2.5.8 and
neural-amp-modeler-lv2 v0.2.5, built as #212's `scripts/build-nam.sh` builds
it, with NAM Core's MIT example model. It used its own jackd on the dummy
driver at 48 kHz and a quantum of 256.

1. **Two Carlas started as the rig starts one today clash, and say
   nothing.** *Measured.*
   - The second Carla's plugin became the JACK client `Carla.01/NAM`, with
     ports `Carla.01/NAM:Input` and `:Output`, not `NAM:…`.
   - Its OSC went to port 23753, the next port up from the 23752 it asked
     for.
   - Source: when JACK renames the main client, Carla puts a prefix on every
     plugin client (`CarlaEngineJack.cpp:1503-1520`). When the asked-for OSC
     port is taken, it tries the next four (`CarlaEngineOsc.cpp:94` for TCP, `:127` for UDP).

   So today's code, run twice, would wire the second amp to the first
   amp's port names, and set the second amp's knobs on the first.
2. **An OSC message is for the engine that its path names.** *Measured* (the
   message was refused in Carla's log) *and source*
   (`CarlaEngineOscHandlers.cpp:86-94`). The path starts with the engine's
   JACK client name, with every character that isn't a letter, a digit or `_`
   made `_`. Today's `/Carla/0/…` works only because the engine is called
   `Carla`. An engine called `Carla-in2` answers `/Carla_in2/0/…`.
3. **Option (a), one Carla per amp, works once each has a name and port of
   its own.** *Measured.*
   - Each Carla had its own `CARLA_CLIENT_NAME`, plugin name and
     `CARLA_OSC_TCP_PORT` and `CARLA_OSC_UDP_PORT`. With that, the clients
     were `NAM-in0` and `NAM-in2`, each holding its own `Input` and
     `Output`, on the OSC ports asked for.
   - Output Lvl −20 sent to one moved that amp's output by −20.00 dB and
     the other's by none.
   - One Carla was stopped and started again, as a model change does. Its
     ports were back after 0.32–0.47 s. Across that restart, the other
     amp's output had no silent block in about 250 blocks of 5.3 ms.
4. **Option (b), one Carla holding both NAMs, also exposes each one
   separately, but a model change silences both.** *Measured.*
   - In Carla's default JACK mode, each plugin is a JACK client of its own
     (`NAM-in0`, `NAM-in2`). An OSC message to `/…/1/` set only the second.
   - A restart of that one Carla silenced both amps for 56–58 blocks
     (about 0.3 s here).
   - A model can't be changed without a restart, because Carla 2.5.8's OSC
     `set_custom_data` is a TODO that does nothing
     (`CarlaEngineOscHandlers.cpp:196-197`, *source*). The model is that
     custom data.
5. **Carla's process mode comes from its settings file, not the
   project.** *Source* (`carla_host.py:3330`, `carla_shared.py:315-316`).
   The default with JACK is one client per plugin, and today's names
   (`NAM:Input`) already rely on that. If the rig's
   `~/.config/falkTX/Carla2.conf` said otherwise, the names would differ.
   Not checked on the rig.

**Not known yet, and only measurable on the rig:**
- the CPU of two NAMs at the rig's quantum, with Sonny's models;
- the offset between a socket's dry and amped copies (#128's "Line them
  up", the #50 loopback method);
- how long a model change silences that one amp through PipeWire and the
  supervisor's links.

## Options considered

**(a) One Carla per amped channel**, each with its own engine name, plugin
name, OSC port and project file, and each a child in the rig's held group.
- **For:**
  - a model change, or a crash, stops only that channel's amp (measured
    above);
  - each amp is today's amp, with its names made unique, so the restart
    path, its fallback to dry links and its tests carry over one amp at a
    time.
- **Against:**
  - a process per amp;
  - the names and OSC ports have to be chosen and checked, since Carla
    renames and moves on a clash without a word.

**(b) One Carla holding every NAM**, addressed by plugin id over one OSC port.
- **For:** one process and one OSC port.
- **Against:**
  - every model change, on any channel, restarts every amp;
  - so does a crash;
  - the plugin ids follow the project's order, so adding an amp renumbers
    the ones after it.

**(c) An LV2 host of our own, or a patched Sushi, to run NAM inside Sushi.**
Not considered further here. It is a much larger thing, and Carla works.

## Decision

**The rig will run each amp in a Carla of its own, option (a).** Accepted
by Sonny on 24 Dec, with his answers to the three questions it put to him,
below.

**The rig file.** A channel may carry its own `amp:`, of the same shape as
today's rig-level one (`plugin`, `model`, `parameters`).
- A channel with an `amp:` plays through its own NAM. It must be a mono
  channel: a NAM has one input and one output.
- A channel without one is dry, including a second channel on the same
  socket as an amped one.
- Today's rig-level `amp:` keeps its meaning: one NAM in front of every
  channel on the guitar role. So the six rigs that give it two channels
  still share one amp, and every committed rig compiles to the same JSON,
  `_amp` included.
- **The shared amp's input is the rig's choice** (decided by Sonny,
  24 Dec): the rig-level `amp:` may name the role it sits on with
  `input:`, as a channel names its own, so a channel on iD14 input 2 can
  use the shared amp. Left out, it is the guitar's role, so every
  committed rig compiles as before. Every channel on that role hears the
  shared amp unless it says `amp: none`. The tuner stays on iD14 input 1
  whichever input the amp is on. A save keeps the `input:`, and a change
  of it reloads the rig, as a change of model does.
  - An `input:` that no channel plays from is refused when the rig is
    compiled, naming the roles the channels do play from, since a typo
    there once put the amp in front of input 1 in silence (#417's review).
  - At the start, the role must be exactly one port in the machine file:
    NAM has one input. Off the guitar's role, an amp whose role is not one
    port is never wired by position: the rig starts with that amp unwired,
    and the start says `THE AMP IS NOT WIRED` with the reason. The
    guitar's role keeps its old fallback to Sushi's first input, said out
    loud, where there is no machine file or it gives the guitar two ports
    or more: the start's warnings say it too, so `up` and the agent show
    it, and say that the second port stays dry, since NAM has one input.
    A machine file that gives the guitar no port leaves the amp unwired,
    as another role does (part 4): Sushi's first input is then another
    role's, and NAM by position would amp it.
  - The shared amp's plugin, model and knobs are checked when the rig is
    compiled, as a channel amp's are: a knob past its range, which was sent
    clamped, or a name NAM does not have, is refused (part 4, #445). So is
    a shared amp naming no model, which used to compile and start no amp,
    leaving the user's guitar dry with nothing said: a rig with no amp
    leaves `amp:` out, or gives a channel `amp: none` (decided 25 Dec).
  - **A rig with no amp leaves `amp:` out** (decided by Sonny, 26 Dec). An
    empty `amp: {}` or a blank `amp:` is refused, as one naming no model
    is, and so is a channel's: the error says to name a model, or to leave
    `amp:` out (a channel's, to write `amp: none`). Whatever reads the
    rig-level `amp:` agrees: the amp form reads it as the shared amp's,
    never as a rig with no amp, and the set-up screen's check gives the
    refusal. It holds nothing to lose, so Add amp, and a load "with amp",
    put a real shared amp in its place, and the file compiles.
  - **Two inputs never share one amp** (decided by Sonny, 24 Dec). The
    shared amp sits on one role, and only channels on that role use it.
    Nothing mixes two inputs into one NAM. Converting amps on two inputs to
    one shared amp is refused, saying which input the shared amp would be
    on and to keep an amp per channel for a second amped input.
- A rig uses one form or the other, never both.
- **Any channel can be set to have no amp, in either form** (decided by
  Sonny, 24 Dec), with `amp: none` on the channel.
  - Behind the one shared amp, a channel on the guitar's role with
    `amp: none` takes the socket dry while the others stay behind the NAM.
    The compiled config lists those channels under `_amp_dry`, which is
    absent when no channel says it, so every rig without it compiles as
    before. The amp patchbay leaves their links straight from the socket,
    as it leaves the tuner's (`amp.dry_inputs_of`).
  - With an amp per channel, `amp: none` is what a channel without `amp:`
    already is: dry.
  - Where it can change nothing (a rig with no amp at all, or a channel off
    the shared amp's input), it is accepted and compiles to nothing, so a
    set-up screen can write it whatever the rig's form, and it still means
    "no amp" if the rig gains a shared amp later.
  - A shared amp that every channel on its input opts out of is refused:
    it would run with nothing to feed.
  - Why `none`: a channel's `amp:` is already a mapping, and one word in
    its place reads as "no amp" on the page. YAML's `null`, `false` and
    `off` read as "not set" or a switch, and an empty `amp:` reads as a
    mistake, so each is refused with the error naming `amp: none`.
- **Every existing rig keeps one shared amp** (decided by Sonny, 24 Dec).
  He expects one amp to be the norm most of the time, because of the
  processor load, so a channel `amp:` is opt-in. The six rigs with two
  channels on `guitar-in` keep their one shared NAM.
- **A rig can be switched between the two forms from the UI** (Sonny,
  24 Dec), in the set-up screen (#408, the interface ADR-0002 describes),
  not only by editing the file. The compiler converts between them
  (`rigfile.amp_per_channel` and `rigfile.shared_amp`):
  - **Shared to per channel:** every channel on the shared amp's role gets its
    own `amp:`, a copy of the shared one: the same model and every knob at
    the value it had. A channel with `amp: none` stays dry and gets no
    copy. Nothing else changes. Two such channels become two NAMs, about
    twice the CPU, and the conversion says so.
  - **Per channel to shared:** the shared amp sits on the amped channels'
    input, written as its `input:` when it is not the guitar's, and takes
    the first amped channel's model and knob values, or those of the channel
    the caller names (`keep`). Where the amped channels play different
    models, it is refused unless the caller names the channel to keep, since
    a model is the sound and is not dropped in silence. Where only another
    channel's knobs differ, they are not kept, and the conversion names that
    channel, for the screen to show before it writes. A dry channel on
    the guitar's role is written `amp: none`, so it stays dry behind the
    shared amp, and the conversion says so. It is refused, with the
    reason, when amped channels are on two inputs, since two inputs never
    share one amp.
  - A conversion and back gives the file it started from, when no knob was
    changed in between: the same mapping, not the same key order, as the
    file is written again. A shared amp that stated `input: guitar-in`
    leaves no record of it in the channel amps, so the way back writes it
    only when the caller says it was stated (`state_input`).
  - A shared amp whose knobs the compiler would refuse is refused before
    the conversion, rather than copied into each channel.
- No committed rig is rewritten.

**Names and ports.** Each channel amp is named after its channel, as the rig
names it:
- Carla's engine is `CARLA_CLIENT_NAME=Carla-<channel>`, which gives the OSC
  path `/Carla_<channel>/0/…`;
- the plugin is `<Name>NAM-<channel></Name>`, which gives the JACK client and
  ports `NAM-<channel>:Input` and `NAM-<channel>:Output`.

The OSC ports go up in steps of ten from 22760, in channel order. Carla's
silent retry runs at most four ports past the one asked for, so no amp can
slide onto another's port. The rig-level amp keeps exactly today's names:
`Carla`, `NAM`, 22752.

After a Carla starts, the supervisor checks that its ports have the exact
names asked for, and that its own process holds the OSC port. A mismatch is
said as a failure of that amp. It is never taken as another amp's.

**The compiled config.** The rig-level amp stays `_amp`. Channel amps are a
list, `_amps`, one entry per amped channel: its channel, plugin, model,
parameters, engine name, plugin name and OSC port. Everything that reads an
amp reads both forms as one list, so the rig-level amp is simply the list's
only member.

**The patchbay.** The base patchbay links each channel's role ports into its
Sushi inputs, as today. For each amped channel, `amp_patchbay` redirects only
that channel's links through its NAM. That means only the links into that
channel's own Sushi inputs, not every link from the socket. So in Sonny's
layout:
- iD14 input 1 feeds `NAM-in1-amp:Input`;
- it also feeds in 1 directly, and in 7 for the tuner;
- `NAM-in1-amp:Output` feeds in 0.

When an amp's Carla exits, the supervisor links that channel's socket
straight to its inputs, as it does today for the one amp.

**The vocal mic** (decided by Sonny, 24 Dec). None is needed when an
instrument is on iD14 input 2. Sonny's example layout puts the RØDE USB mic
on a free Sushi input (in 4) and records it into group C (#400, #408), as a
workaround still to be tried, not a rule for every rig. A dry channel on the
mic's role is all it takes; this ADR adds nothing for it.
- The mic is a second audio device beside the iD14. The patchbay links a
  second card's ports as it links any role's, but the two clocks aren't
  locked: PipeWire resamples one to the other, and that is PipeWire's to
  handle. Untested.
- The delay and the drift between the mic and the iD14's inputs are to be
  measured on the rig. Not measured.
- Recording groups are #400's. Until they land, a rig has at most three
  channels, since each channel's stem takes two of Sushi's eight outputs
  (`rigfile.check_rig`). So Sonny's four-channel layout compiles only once
  #400's groups are built (`tool/tests/fixtures/amps/four-inputs.yaml` is
  refused for its outputs alone). This ADR's part of it, amped and dry
  channels on two sockets, doesn't depend on that, and is tested on a
  three-channel rig (`two-amps.yaml`).

**The tuner is always on iD14 input 1** (decided by Sonny, 24 Dec), before
any amp, at Sushi in 7: a fixed rule, not a choice per rig. In every machine
file the guitar's role, `guitar-in`, is iD14 input 1 (`capture_AUX0`), so
this is the compiler's rule as it was (`rigfile.tuner_channel`): the tuner
listens to the first channel on that role, and an amp on that channel or on
input 2 doesn't move it. A rig with nothing on input 1 has no tuner, as
today. Should a machine file ever put input 1 under another role, the
tuner follows the role, not the socket; that is the fallback, and it is
said here because no machine file does it yet.

**Starting them** (part 3). `amp.prepare` writes a Carla project for each
channel amp, `amp-<channel>.carxp`, its plugin named `NAM-<channel>`, and
one amp patchbay. In it, whatever fed the channel's own Sushi inputs feeds
its NAM, and the NAM feeds those inputs; every other link stays as the base
has it, so the socket also feeds a dry channel and the tuner directly
(`amp.channel_amps_patchbay`). Each amp is a child of the rig, `amp-<channel>`,
in the rig's process group, started as the shared amp is (`pw-jack carla -n`)
with `CARLA_CLIENT_NAME`, `CARLA_OSC_TCP_PORT` and `CARLA_OSC_UDP_PORT` in
its environment (`rig.plan_children`). After the start:
- each amp's knobs are sent to its own port, on its engine's OSC path;
- `amp_group` checks that each Carla has its ports by their exact names
  (`NAM-<channel>:Input` and `:Output`), naming a near miss such as
  `Carla-<channel>.01/NAM-<channel>:Input`;
- it checks that each OSC port is held over UDP and TCP by that Carla's own
  process, naming the process that holds it if not, and the port the Carla
  moved to.

Each problem is a warning of the start; the rest of the rig plays. A channel
whose model is missing starts no amp and plays dry, said loudly; the others
start. So does a channel whose role the run's machine file gives other than
one port, since NAM has one input; with one, only that port's links go
through the amp. A take of the rig keeps its channel amps as compiled, since
the agent keeps no record of them until part 4. When a channel amp's Carla exits, the agent links that channel
straight into Sushi, as it does for the shared amp; the other amps play on,
and /health says so per channel (`amp_dry_channels`). Run with real Carlas
on a dummy jackd (`tests/test_amp_channels_e2e.py`): two came up with their
names and ports, one killed left the other with both, and a third given the
first's name and port came up as `Carla-in1-amp.01/NAM-in1-amp` on port
22761, which the checks named. Not run on PipeWire or the rig.

**The agent, the live switch and save** (part 4).
- The amp routes take the channel: `GET /channels/<name>/amp`, `POST
  /channels/<name>/amp/parameter` and `/restart`. The plain `/amp` routes
  stay as the rig-level amp's, or the only amp's. A channel with no amp of
  its own is 404 `no_channel_amp`, saying whether it is behind the shared
  amp, set to no amp, or not a channel.
- Each amp's state is held on its own: what the agent last sent its Carla,
  seeded per run from its `_amps` entry. Its changes are logged as op
  `channel_amp`, which Undo takes back.
- A restart starts that channel's Carla alone, on the model it plays, from
  its plan: its dry links go first, its own links are waited for, and the
  other channels play on.
- `_amp_plan` diffs each amp on its own: a parameter is a live step to that
  channel's Carla; a model change, or a channel gaining or losing its own
  amp, is a restart of the rig, each said by channel.
- Save writes each channel's values into its own `amp:`, and the model it
  plays (part 5).
- A model change of one channel's amp alone (part 5): `POST
  /channels/<name>/amp/model` restarts that channel's Carla on a project of
  the new model, the others playing on. The state file records the model
  each channel amp runs (`channel_amp_models`) and those chosen over the
  rig file's (`channel_amp_models_requested`), which `restart` passes back
  to `up`, as `amp_model_requested` is for the shared amp; a chosen model
  rules a live switch out, as the shared amp's override does. Undo takes it
  back.
- A take carries each running channel amp as last sent, its model and its
  values, in that channel's `_amps` entry (part 5).
- GET `/channels/<name>/amp` says whether that amp's links are made
  (`wiring`), and `/health` says it of each (`channel_amp_wiring`), as
  they do for the shared amp (part 5).

## Consequences

- **Easier:**
  - "input N through its own NAM" beside "input N dry" is two channels in a
    rig file;
  - a model change on one channel leaves the others playing;
  - the CPU of each amp shows as its own process in `sushi-rig top`.
- **Harder:**
  - one Carla process per amp;
  - names and ports that have to be checked, because Carla doesn't fail on
    a clash;
  - two compiled forms of an amp to read (`_amp` and `_amps`), kept so that
    today's rigs don't change by a byte.
  - `--amp-model` sets the one shared amp, so a rig with channel amps
    refuses it; a channel's model is changed in its rig file;
  - the live switch reloads the rig when which channels have amps of their
    own, or which take the shared amp's socket dry, changes, since which
    links go through a NAM is the patchbay's, loaded with the rig; and when
    a channel amp's model changes. A channel amp's levels are live steps to
    its own Carla (part 4).
- **To do, in this order (#128):**
  1. the rig file and compiler, with a fixture rig of Sonny's layout under
     `tool/tests/fixtures/`, and the before-and-after compare of every
     committed rig;
  2. the patchbay, `amp.prepare` and the process group (done; "Starting
     them" above);
  3. the agent, the live switch and save (parts 4 and 5);
  4. the desk, after #318.
- **For Sonny, on the rig:**
  - measure the CPU of two NAMs at the rig's quantum with `sushi-rig top`;
  - measure the offset between a dry and an amped copy of one socket;
  - time a model change on one amp, and hear that the other plays on;
  - check that `~/.config/falkTX/Carla2.conf` has no process mode set, or
    sets multiple clients.

  Nothing above has a CPU figure, on purpose.

## Answered by Sonny (24 Dec)

1. **The tuner:** always on iD14 input 1. See "The tuner" above.
2. **The vocal mic:** none is needed with an instrument on input 2. The USB
   mic on a free input may be a workaround, to be tried later. See "The
   vocal mic" above.
3. **The six rigs with two channels behind one amp:** they keep one shared
   amp, and switching a rig between the two forms is the set-up screen's to
   offer. See "The rig file" above.
4. **No amp on a channel** (a further requirement, the same day): any
   channel can be set to have no amp, in either form, with `amp: none`.
   See "The rig file" above.
5. **The shared amp on another input** (the same day): yes, the shared
   amp's input is the rig's choice (`amp: input:`). Two channels on
   different inputs may not use the same shared amp: refused, not mixed.
   See "The rig file" above.

## What the desk needs (#318, later)

Not built here; the desk is on the #318 stack.
- **A per-rig choice of one shared amp or an amp per channel,** in the
  set-up screen (#408, the interface ADR-0002 describes). It is made with
  `rigfile.amp_per_channel` and `rigfile.shared_amp`, says what the
  conversion does to the knob values (above), and shows the conversion's
  refusal when the shared form can't say what the rig does. Going to an amp
  per channel warns about the CPU: one more NAM for each channel on the
  input, with the measured figure once Sonny has measured one.
- **The shared amp's input** (Sonny, 24 Dec): a choice of the machine's
  input roles, a dropdown, defaulting to the guitar's.
- **"No amp" on each channel, in both forms** (Sonny, 24 Dec): it writes
  `amp: none` on the channel. Behind a shared amp, that channel takes the
  socket dry; with an amp per channel, it removes that channel's amp.
  When every channel on the shared amp's input is set to "no amp", the
  screen offers to take the shared amp out instead, since the compiler
  refuses a shared amp no channel hears.
- **An amp card per amped channel,** on the rack and the stage screen. Each
  has its own model picker and its Input Lvl and Output Lvl faders, read from
  that channel's `/channels/<name>/amp`.
- **On a channel's strip:** whether it has an amp, and an **Add amp** or
  **Remove amp**. Removing it makes the channel dry.
- **A model change says which channel's amp restarts,** and that the others
  keep playing.
- **Before a rig starts:** what it will cost, once the rig's CPU figures
  exist, and a warning when the amps would go over.

Status, 26 Dec: the set-up screen's three are built (#408). On the desk,
the card per amped channel is on the rack: the desk has no stage screen,
so that half is gone with it. The strip's amp tag, Add amp and Remove amp
(in the channel's panel, through the set-up screen's save) and the model
change's words are built too. The CPU before a start is not, since no
figure has been measured: Add amp's key says so instead. All of it is
tested against the stand-in agent only, not on the rig.
