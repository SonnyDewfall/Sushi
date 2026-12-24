# ADR-0003: An amp per channel, each in a Carla of its own

- **Status:** Proposed
- **Date:** 2026-12-24
- **Decided by:**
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

Proposed: **the rig will run each amp in a Carla of its own, option (a).**
What is left for Sonny is under "Open" below.

**The rig file.** A channel may carry its own `amp:`, of the same shape as
today's rig-level one (`plugin`, `model`, `parameters`).
- A channel with an `amp:` plays through its own NAM.
- A channel without one is dry, including a second channel on the same
  socket as an amped one.
- Today's rig-level `amp:` keeps its meaning: one NAM in front of every
  channel on the guitar role. So the six rigs that give it two channels
  still share one amp, and every committed rig compiles to the same JSON,
  `_amp` included.
- A rig uses one form or the other, never both.
- No committed rig is rewritten. If Sonny later wants them in the channel
  form, that is a separate change, asked first.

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

**The tuner.** Today's behaviour stays: one tuner. It listens to the socket
of the first channel with an amp; with no channel amps, to the guitar role,
as now. In Sonny's layout that is iD14 input 1, at in 7.

**The agent, the live switch and save.**
- The amp routes take the channel: `/channels/<name>/amp`. The plain `/amp`
  routes stay as the rig-level amp's, or the only amp's.
- Each amp's state is held on its own.
- A model change restarts that channel's Carla alone.
- `_amp_plan` diffs each amp on its own: a parameter is a live step, a
  model change is a restart of that amp.
- Save writes each channel's values into its own `amp:`.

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
- **To do, in this order (#128):**
  1. the rig file and compiler, with a fixture rig of Sonny's layout under
     `tool/tests/fixtures/`, and the before-and-after compare of every
     committed rig;
  2. the patchbay, `amp.prepare` and the process group;
  3. the agent, the live switch and save;
  4. the desk, after #318.
- **For Sonny, on the rig:**
  - measure the CPU of two NAMs at the rig's quantum with `sushi-rig top`;
  - measure the offset between a dry and an amped copy of one socket;
  - time a model change on one amp, and hear that the other plays on;
  - check that `~/.config/falkTX/Carla2.conf` has no process mode set, or
    sets multiple clients.

  Nothing above has a CPU figure, on purpose.

## Open, for Sonny

1. **Which input the tuner listens to,** or one tuner per instrument input.
   - **One tuner, on a chosen input:** a rig key such as `tuner: <channel>`,
     defaulting to today's rule. Nothing else changes. It stays at in 7.
   - **One tuner per instrument socket:** each tuner takes an input from the
     top down (in 7, then in 6), so two sockets use two of the three free
     inputs. The page's tuner shows one at a time, or one per channel, and
     `GET /tuner` names its socket. The compiler's one `tuner` track becomes
     one per socket, and every check that treats it as reserved has to
     learn more than one name.
2. **Where a vocal mic goes when both iD14 inputs are instruments.** The iD14
   has two inputs.
   - **On another interface's input:** a third role in the machine file,
     dry, on a free Sushi input (in 4). Nothing in this ADR changes.
   - **One of the two iD14 inputs switched to the mic for that rig:** it is a
     rig with a dry channel on that socket and no amp, which this ADR
     already allows.
   - **A USB mic beside the iD14:** a second audio device, so the patchbay
     links a second card's ports. The rig already does that for any role,
     but the two clocks aren't locked, which is PipeWire's to handle.
     Untested.
3. **The six rigs with two channels behind one amp.** They keep one shared
   NAM. Writing them in the channel form would give each channel its own
   NAM, with knobs of its own and twice the CPU. Proposed: leave them as
   they are.

## What the desk needs (#318, later)

Not built here; the desk is on the #318 stack.
- **An amp card per amped channel,** on the rack and the stage screen. Each
  has its own model picker and its Input Lvl and Output Lvl faders, read from
  that channel's `/channels/<name>/amp`.
- **On a channel's strip:** whether it has an amp, and an **Add amp** or
  **Remove amp**. Removing it makes the channel dry.
- **A model change says which channel's amp restarts,** and that the others
  keep playing.
- **Before a rig starts:** what it will cost, once the rig's CPU figures
  exist, and a warning when the amps would go over.
