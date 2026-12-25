# Many channels, easily (#400)

How a rig could have more than three channels, and how a channel could be
added without stopping the sound. Written 2026-12-24 for Sonny to discuss.
Nothing here is built. The decision it led to is
[ADR-0002](../adr/0002-many-channels.md), which Sonny accepted on 24 Dec: B,
then C1, with live mode a switch on the desk. The ADR lists his decisions,
and what is measured and what is still read from source. Where this page and
the ADR differ, the ADR is the later word.

## In short

- **The three-channel limit is ours, not Sushi's.** Sushi 1.3.0 has eight
  outputs, fixed when it is built. Our compiler gives every channel two of
  them for its stem, so three channels and the master fill all eight. If
  some channels go without a stem, a rig can have many more channels with
  the same Sushi.
- **What then limits a rig** is Sushi's eight inputs (a guitar or a mic
  channel needs one; a synth channel needs none), its 32 tracks, and CPU.
- **Sushi 1.3.0 can add a channel while it plays**, over gRPC: a track, its
  plugins, its send into the master and its MIDI connection. What it cannot
  do while running is add an output or an input port. A new track is put after
  the master, so its sound reaches the master one 64-sample chunk (1.3 ms)
  late until the next restart.
- **Recommended:** (1) a rig says how it records, and channels without a
  stem are heard through the master only. That lifts the limit with no new
  Sushi. (2) A synth channel can then be added live, once a probe like #190's
  shows it is reliable. (3) Raising Sushi's eight outputs by rebuilding it
  waits until it is wanted for something else.

Terms used here:

- A **stem** is a channel recorded on its own: its track's own output, after
  its chain and before its volume ([Takes](../reference/takes.md)).
- A **dry file** is what went into a channel, recorded from the interface's
  socket. It uses no Sushi output.
- **Live** means the sound does not stop. A **restart** stops it for a few
  seconds.

How each finding is marked:

- **Measured**: run, here or on the rig, with how.
- **Read from source**: with the repository, file and line. Sushi's source is
  the 1.3.0 tag of elk-audio/sushi. Its gRPC API is elk-audio/sushi-grpc-api
  at the commit that tag pins (`d4584f9`), and elkpy is its 1.3.0 tag, whose
  copy of `sushi_rpc.proto` is the same file, byte for byte.
- **Estimate** or **unknown**: said as such.

## The problem

Once the guitar plays MIDI, a rig fills up fast. An amped guitar, a dry
guitar (#128), a pad on the top four strings and a bass on the low two
(#286) is four channels. A rig can have three, and the fourth is refused
([The rig file](../reference/rig-file.md#what-emit-makes-of-it)).

Adding or removing a channel also restarts the rig, and the sound stops for
a few seconds ([Building a rig](../guide/building-a-rig.md#add-a-channel-to-the-rig-that-is-playing)).
That's fine between songs, but not for bringing a layer in.

## The constraints

- **Sushi 1.3.0**, the release AppImage. Rebuilding or patching it is
  possible, but principle 4 says to customise it as little as possible
  ([principles](principles.md)).
- **Eight outputs and eight inputs** in its JACK frontend (below).
- **The agent is never in the sound's path.** It sets things up and changes
  them. Sushi, the amp and PipeWire carry the sound.
- **Nothing on the rig changes without Sonny's yes.** That covers installing a
  new Sushi, changing the machine file, and changing the iD14's routing.
- **A failure must be loud** (principle 8), and **the rig comes straight back
  as it was** (principle 9). A live edit that half-applies has to say so.

## Where things sit today

```mermaid
flowchart TB
  %% C4 system context, drawn as a flowchart: Mermaid's C4Context put labels over boxes
  user(["<b>The user</b><br/>[Person]<br/>Plays the guitar, builds rigs on the desk"])
  pickup["<b>Fishman TriplePlay Express</b><br/>[External: hardware]<br/>Hex MIDI pickup on the guitar"]
  fbv["<b>Line 6 FBV pedal</b><br/>[External: hardware]<br/>Switches, the volume pedal, the wah"]
  id14["<b>Audient iD14</b><br/>[External: hardware]<br/>Guitar and mic sockets, the monitors"]
  desk["<b>The desk</b><br/>[External: a browser]<br/>The agent's page, on the laptop or elsewhere"]
  rig["<b>The rig</b><br/>[Software system]<br/>A Linux laptop running Sushi 1.3.0, the amp and the agent"]

  user -- plays --> pickup
  user -- "presses, sweeps" --> fbv
  user -- "builds, mixes, records" --> desk
  pickup -- "MIDI notes and bends<br/>[USB MIDI]" --> rig
  fbv -- "MIDI CC and PC<br/>[USB MIDI]" --> rig
  id14 <-- "audio in, the mix out<br/>[USB audio]" --> rig
  desk -- "edits, reads<br/>[HTTP]" --> rig

  classDef person fill:#08427b,stroke:#052e56,color:#fff
  classDef system fill:#1168bd,stroke:#0b4884,color:#fff
  classDef container fill:#438dd5,stroke:#2e6295,color:#fff
  classDef component fill:#85bbf0,stroke:#5d82a8,color:#000
  classDef external fill:#999999,stroke:#6b6b6b,color:#fff
  class user person
  class rig system
  class pickup,fbv,id14,desk external
```

```mermaid
flowchart TB
  %% C4 containers, drawn as a flowchart: Mermaid's C4Container put labels over boxes
  user(["<b>The user</b><br/>[Person]"])
  desk["<b>The desk</b><br/>[External: a browser]"]
  subgraph laptop ["The laptop"]
    agent["<b>Agent</b><br/>[Container: Python, aiohttp]<br/>Serves the desk. Compiles rig files,<br/>starts and switches rigs, makes live edits"]
    supervisor["<b>Supervisor</b><br/>[Container: in the agent]<br/>Starts and holds Sushi, the amp,<br/>qpwgraph and the recorder"]
    rigs[("<b>Rig files</b><br/>[YAML, config/rigs/]<br/>Channels, chains, levels, MIDI map")]
    machine[("<b>Machine file</b><br/>[YAML, machines/]<br/>Which socket is which input;<br/>the pedal and the pickup")]
    sushi["<b>Sushi 1.3.0</b><br/>[Container: C++, JACK frontend, gRPC :51051]<br/>Every channel and the master.<br/>8 audio inputs, 8 outputs, fixed at start"]
    amp["<b>Carla with NAM</b><br/>[Container: LV2 host]<br/>The neural amp"]
    pw["<b>PipeWire and qpwgraph</b><br/>[Container: JACK API, patchbay]<br/>Links sockets, the amp and Sushi's ports"]
    recorder["<b>Recorder</b><br/>[Container: Python, JACK client]<br/>Stems from Sushi's outputs,<br/>dry files from the sockets"]
  end

  user -- uses --> desk
  desk -- "[HTTP]" --> agent
  agent -- "reads, writes" --> rigs
  agent -- "reads only" --> machine
  agent -- "starts, stops" --> supervisor
  supervisor -- "starts Sushi with the compiled config" --> sushi
  agent -- "live edits [gRPC]" --> sushi
  pw -- "guitar socket" --> amp
  amp -- "amped guitar" --> sushi
  pw -- "other sockets, MIDI" --> sushi
  sushi -- "master to the monitors" --> pw
  recorder -- "taps stems and sockets" --> pw

  classDef person fill:#08427b,stroke:#052e56,color:#fff
  classDef system fill:#1168bd,stroke:#0b4884,color:#fff
  classDef container fill:#438dd5,stroke:#2e6295,color:#fff
  classDef component fill:#85bbf0,stroke:#5d82a8,color:#000
  classDef external fill:#999999,stroke:#6b6b6b,color:#fff
  class user person
  class desk external
  class agent,supervisor,sushi,amp,pw,recorder,rigs,machine container
```

## What the spike found

### 1. Outputs: where the eight comes from

- **In Sushi it is a constant, fixed when Sushi is built.**
  `MAX_FRONTEND_CHANNELS = 8` (read from source:
  `src/audio_frontends/base_audio_frontend.h:27`). The JACK frontend sets the
  engine to that many inputs and outputs (`jack_frontend.cpp:43`) and
  registers exactly that many ports, `audio_input_0` to `_7` and
  `audio_output_0` to `_7`, once, when it opens its JACK client
  (`jack_frontend.cpp:152-182`, arrays sized by it in `jack_frontend.h:129-130`).
  The frontend registers ports nowhere else (`jack_frontend.cpp:157, 171, 190,
  203` are the only `jack_port_register` calls, the last two for CV), so the
  count cannot change while Sushi runs. The engine refuses a connection to
  an output past the count (`audio_engine.cpp:950`).
- **It cannot be raised by config, or by a command-line option.** Nothing in
  the JSON config or `include/sushi/options.h` reaches it (read from source).
  The other frontends have their own counts: offline 2 and dummy 10
  (`offline_frontend.h:36-37`). PortAudio takes the device's own count
  (`portaudio_frontend.cpp:346-366`), but it is off by default in a Linux
  build (`CMakeLists.txt:121`). Whether the release AppImage has PortAudio is
  **unknown**: the AppImage could not be run here (see [CPU](#4-cpu-per-channel)).
  Even if it has, PortAudio opens a device rather than free JACK ports, so
  the patchbay as it works today would not apply.
- **CV ports are no way round it.** The JACK frontend can register up to four
  `cv_output_N` ports (`jack_frontend.cpp:186-215`), but they carry a
  parameter's value, ramped once per chunk (`jack_frontend.cpp:371-374`), not
  audio.
- **In our code** it is `rigfile.MAX_FRONTEND_CHANNELS = 8`
  (`tool/src/sushi_rig/rigfile.py:121`; its comment names
  `jack_frontend.h`, where it is used, but it is defined in
  `base_audio_frontend.h`). The check that refuses a fourth channel is
  `rigfile.py:1508-1513`: outputs = 2 × (1 + channels). Each channel's stem
  is `engine_bus: MASTER_BUS + 1 + index` (`rigfile.py:2010`), and the master
  is bus 0 (`rigfile.py:2060`). The tuner takes the top inputs
  (`rigfile.py:1095`). `probes.py:107-110` also counts on free outputs for
  selftest's probe track.

**What a rebuild involves** (read from source, not tried): change the
constant in `base_audio_frontend.h`, then build Sushi 1.3.0 with its CMake,
which brings its dependencies through vcpkg, gRPC among them (`vcpkg.json`;
`CMakeLists.txt` options at lines 131-152), plus the `twine`, `elklog` and
`sushi-grpc-api` submodules. Then package it as the rig's `./sushi`. Nothing
in Sushi's source says whether a larger count costs anything; each JACK port
is a buffer copied every chunk (`jack_frontend.cpp:339-375`), so the cost is
probably small (an estimate). **Sonny would have to approve:**

- installing a Sushi we built ourselves on the laptop, in place of Elk's
  release;
- CI building the same binary, or keeping it as a release asset of this
  repository;
- carrying the patch through every later Sushi upgrade.

### 2. Channels without a stem

A channel without a stem is heard through its send into the master, and is
not recorded on its own. Nothing in Sushi stops it:

- **A track with no output loads and plays.** The guitar's tuner is one
  already: `outputs=[]` (`rigfile.py:1099-1107`, `tuner_track`), loaded and read in
  CI's real Sushi 1.3.0 (`tests/test_tuner_sushi.py`; measured there). The
  send passes the track's sound to the master's return whatever the track's
  outputs are (read from source: `src/plugins/send_plugin.cpp:124-151`).
- **The master is recorded from its own output already.** A take records
  `master.wav` from `sushi:audio_output_0` and `_1`, the ports the patchbay
  links to the monitors (`transport.py`'s docstring, "Which ports a take
  records"). A two-channel take was recorded on the rig that way and
  listened back to as `master.wav` (MANIFEST, 7–12 Nov). So a master-only
  recording needs no output of its own.
- **A dry file uses no Sushi output.** It is the interface's socket
  (`transport.rig_stems`), so a channel without a stem can still keep its
  dry file.

**What `emit` would need** (read from our source, not built):

- a setting saying which channels get a stem;
- `rigfile.py:1508-1513` to count stems, not channels;
- stems numbered among the channels that have one, in place of
  `MASTER_BUS + 1 + index` (`rigfile.py:2010`);
- `outputs: []` for the others.

The input check (`rigfile.py:1500`) stays as it is. Every socket channel
gets an engine input of its own, even when two channels play from one
socket ([The rig file](../reference/rig-file.md#what-emit-makes-of-it)). So
with the tuner taking one, seven mono socket channels fill the inputs.
Synth channels take none. Whether two tracks could share one engine input
was not checked.

**What recording would need:** `transport.rig_stems` refuses a whole take
today when a channel has no output ("track … has no output on Sushi to
record", `transport.py:607`). It would skip that channel's stem and keep
its dry file. `take.yaml` would say which channels have no stem, and
`take check` would accept a take without them.

**What a take loses** for a channel with no stem: its sound alone, after its
chain. It is still in `master.wav`, mixed. If its input was a socket, it can
be re-amped from its dry file through the rig in the take. A synth channel
has no dry file (it has no audio input), so without a stem only the mix
keeps it. Recording the pickup's MIDI would let a synth channel be
re-rendered later. Nothing records MIDI today.

**In-Sushi recording is not the way round it.** Sushi's own `wav_writer`
plugin records a track to a file with no output. But it is stereo only
(`wav_writer_plugin.h:35`), and each writer is started by its own parameter
(`wav_writer_plugin.cpp:44, 84`), so the files start at different chunks.
#190's probe saw two writers drift 11,168 frames apart on the dummy
frontend (measured, `tool/spikes/live_remove_track/README.md`).

### 3. Live add and remove

What Sushi 1.3.0's gRPC API can do while it plays (read from source:
`sushi_rpc.proto` at `d4584f9`; elkpy 1.3.0 wraps each one):

| Change | gRPC (`sushi_rpc.proto` line) | elkpy 1.3.0 | Live? |
|---|---|---|---|
| Create a track | `CreateTrack` (73), `CreateMultibusTrack` (74) | `audio_graph.create_track(name, channels)` (`audiographcontroller.py:429`) | yes, read from source |
| Delete a track | `DeleteTrack` (81) | `audio_graph.delete_track` (674) | yes, but **measured**: stuck 3 in 300 (#190) |
| Add, move, remove a plugin | `CreateProcessorOnTrack` (77), `MoveProcessorOnTrack` (78), `DeleteProcessorFromTrack` (80) | `create_processor_on_track` (525) and the rest | yes: the agent does it now (`/live/add`, #32) |
| Connect a track to an engine input or output | `ConnectInputChannelToTrack` (148), `ConnectOutputChannelFromTrack` (149), `DisconnectInput`/`Output` (151-152) | `audio_routing.connect_input_channel_to_track` (`audioroutingcontroller.py:132`), `connect_output_channel_from_track` (157) | yes, read from source |
| Connect a MIDI port to a track, by MIDI channel | `ConnectKbdInputToTrack` (128), `DisconnectKbdInput` (133) | `midi.connect_kbd_input_to_track(track, channel, port, raw_midi)` (`midicontroller.py:217`) | yes, read from source |
| Map a CC to a parameter | `ConnectCCToParameter` (130) | `connect_cc_to_parameter` (269) | yes: the agent does it (#210) |
| Add an audio port or a MIDI port | none | none | **no**: ports are made at start |

How Sushi applies them (read from source):

- **Without locks in the audio thread.** A track, a plugin or a connection
  is built on the control thread and handed to the audio thread as an event
  in a lock-free queue, which it reads at the start of a chunk
  (`audio_engine.cpp:1036-1075`, called from `process_chunk` at 431). The
  control thread waits up to 200 ms for each to be taken
  (`audio_engine.cpp:39`, `RT_EVENT_TIMEOUT`). The audio graph reserves room
  for 32 tracks up front, "as add() and remove() could be called from an rt
  thread they must not (de)allocate memory" (`audio_graph.h:43-45`,
  `audio_graph.cpp:89, 104`; `MAX_TRACKS = 32` at `audio_engine.cpp:45`).
  A track is built (`_register_new_track`, `audio_engine.cpp:850-911`)
  and an audio connection added (`_connect_audio_channel`, 930-985) the same
  way. MIDI connections are taken under a mutex on the MIDI thread, not the
  audio thread (`src/engine/midi_dispatcher.cpp:342-362`).
- **A new track goes after every other one.** `AudioGraph::add` appends it
  (`audio_graph.cpp:109-116`), and the rig runs Sushi on one core (`rig.py:776`
  passes no `-m`), so a new track runs after the master. A send that runs
  after its return has already run lands one buffer later
  (`return_plugin.cpp:59-60`). This repository measured the same effect with
  a master listed first: every channel 64 samples late (`rigfile.py`'s
  docstring, `test_send_return.py`). So a channel added live is **1.3 ms late
  in the mix** at 48 kHz, until the next restart puts it in order. That is
  read from source and not measured live. It probably doesn't matter for a
  synth layer, but it could for a dry guitar under its amped copy (#128).
- **Clicks.** Sushi's source says nothing about dropouts during a graph
  change. A send's bypass is ramped over 10 ms (`send_plugin.cpp:145-151`,
  `processor.h:651`), so a channel brought in with its send bypassed, then
  un-bypassed, fades in rather than cutting in. Whether making a plugin
  (an LV2 `instantiate`, on the control thread) disturbs the audio thread on
  the laptop is **unknown**.
- **What still forces a restart:** a new socket, because each audio input
  needs a link from the iD14's port into a Sushi input. That link is
  PipeWire's (qpwgraph keeps the patchbay), not Sushi's, and the patchbay
  is written only at `up`. Also: more MIDI ports than the rig started with
  (`host_config.midi_inputs`, read at start, `json_configurator.cpp:113-115`),
  and a channel moved in front of another (`RESTART_REASONS`' `track` and
  `track_order`, `rigfile.py:2833-2834`). A synth channel needs none of
  these: no socket, and the pickup's MIDI port is there from the start.
- **Removal is the risky half.** #190's probe removed a playing channel
  about 900 times. `delete_track` alone was clean 300 times in 300, but
  removing the processors first left Sushi stuck in 3 of 300 runs, applying
  nothing and then ignoring SIGTERM (measured, on the dummy frontend,
  `tool/spikes/live_remove_track/README.md`). So the agent restarts to
  remove (`agent.py:2296-2307`).
- **Already in our code, unused:** `live.push` creates tracks
  (`live.py:1553`), `live.remove_live_track` removes them (`live.py:1929`),
  and `rigfile.diff` plans a `remove_track` step. Selftest's probe track
  (`probes.py`) is a track made in a running Sushi by design, but the MANIFEST
  records making one live as untested.

### 4. CPU per channel

**Not measured here.** The Sushi AppImage could not be fetched into this
container: the release download was refused with "HTTP 403: GitHub access to
this repository is not enabled for this session." So the figures below are
earlier measurements, and the totals are estimates.

| What | Cost | Where measured |
|---|---|---|
| The whole rig, electric-chorus and the amp, quantum 256 | 7–8 % DSP load, no xruns | the laptop (MANIFEST, the quantum-256 table's "total DSP load") |
| A guitar channel's chain (string-machine rig's `strings`, `octave`) | 2.4–3.2 %, 6.0–6.4 % of a core | Sushi 1.3.0 offline, a 2.1 GHz Xeon container (MANIFEST) |
| mda JX10 | under 1.5 % | the same, #166 ([its README](../../tool/spikes/synth_research/README.md)) |
| string-machine synth, holding chords | up to 16 % (20 % with GuitarMidi in front) | the same, #166 |
| GxTuner, running | 4.3–5.0 µs of a 1,333 µs chunk | CI's Sushi 1.3.0 on JACK's dummy driver (MANIFEST) |

**Estimate:** the amp runs outside Sushi, and Sushi runs on one core. So
somewhere around six to ten light channels (a JX10 pad, a few effects each)
would fit beside the amp in half a core. Two or three heavy pads like
string-machine would use as much. This is an estimate from the figures
above, not from the laptop. Sushi's 32 tracks, less the master, the tuner and
selftest's probe track when it runs, allow about 29 channels. Multicore (`-m`, `options.h:401-403`) would spread the
load. But a send to a return on another core is also one buffer late
(`return_plugin.cpp:59-60`), so it costs latency.

### 5. Quick shapes worth a press

Proposals for the desk's New rig screen and Add channel. Which MIDI channel
each string sends in Mono mode is **unknown** until the pickup arrives (#284).

| Shape | Channels | Needs |
|---|---|---|
| **Synth doubling the guitar** | the amped guitar, plus a pad on every string (Poly mode) | #286 |
| **Dry under the amp** | the amped guitar, plus the same guitar dry | #128 (an amp per channel) |
| **String split** | a bass on the low two strings, a pad on the top four (Mono mode) | #286's MIDI-channel filter, #288 |
| **The blend** (#290's target) | the dry guitar, plus a string pad its loudness shapes | #290 |
| **Add a layer, live** | one synth channel added to the playing rig, fading in from muted | ADR-0002's step 2 |

The split with both guitars is four channels, past today's limit. So the
shapes need option B below, or option A, before they can all be offered.

## Recording, if Sushi stays at eight outputs (Sonny, 24 Dec)

Sonny's notes: if the rig is stuck with eight outputs, recording shouldn't
decide how many channels a rig can have. Three ways to record follow from
that. Each is a choice the rig makes, not a new Sushi.

- **A recording panel** on the desk chooses how a rig records: which channels
  get a stem (three at most, with the master), and whether dry files are
  kept.
- **Live mode:** recording off. No channel takes a stem, so the outputs are
  the master's two alone, and the channels are limited only by the inputs,
  the 32 tracks and CPU. This is the set-up for playing live.
- **Everything as one recording:** the master mix as one stereo file, plus
  the dry files if wanted. Many channels are still captured, mixed.

What the spike found about them:

- **The allocation can change per rig at `up`, with no rebuild.** Stems are
  numbered by the compiler (`rigfile.py:2010`), and the config Sushi loads
  says each track's outputs. A `recording:` setting in the rig file, or one
  the desk keeps, would change what is compiled (read from source).
- **Switching modes is a restart today.** A track whose outputs differ is
  `RESTART_REASONS["track"]` (`rigfile.py:2834`). But connecting and
  disconnecting a track's outputs is live in Sushi
  (`audio_routing_controller.cpp:125-171`), and nothing hears a stem. So a
  switch between modes could be made live. Read from source, not tried, and
  never during a take.
- **Takes in each mode.** A take is planned at RECORD from the config Sushi
  loaded (`transport.record_session`, `rig_stems`):

  | Mode | Files | Changes needed |
  |---|---|---|
  | Today (every channel a stem) | each channel's stem and dry file, and `master.wav` | none |
  | Panel: some channels without a stem | stems for the chosen ones, dry files as chosen, `master.wav` | `rig_stems` to skip a channel without an output; `take.yaml` to say so |
  | Everything as one | `master.wav`, dry files as chosen | the same |
  | Live mode | none: RECORD says the rig is in live mode | `record_session` gives a `NoEngine` with that sentence |

- **The master-only recording taps the master's own output** (above), so it
  needs no output of its own.

```mermaid
flowchart TD
  start([A rig is compiled at up]) --> mode{How does it record?}
  mode -->|"every channel, as today"| all["Each channel: a stem. 2 + 2 per channel outputs: at most 3 channels"]
  mode -->|"recording panel"| some["Chosen channels get a stem, at most 3. The rest: master only"]
  mode -->|"everything as one"| one["No stems. master.wav, and dry files if kept"]
  mode -->|"live mode"| live["No stems, no take"]
  all --> out["Outputs 0-1: the master, to the monitors and the recorder"]
  some --> out
  one --> out
  live --> out
  out --> cap{"What limits the channels?"}
  cap --> c1["8 inputs: a socket channel takes 1 or 2, a synth channel 0, the tuner 1 or 2"]
  cap --> c2["32 Sushi tracks, less the master and the tuner"]
  cap --> c3["CPU on one core"]
```

```mermaid
sequenceDiagram
  autonumber
  actor User
  participant Desk
  participant Agent
  participant Sushi
  User->>Desk: Live mode on (a switch on the desk)
  Desk->>Agent: recording off for the night, whatever the rig says
  Agent->>Agent: recompile with no stems, the rig file and its groups unchanged
  alt the outputs can be changed live (to be probed)
    Agent->>Sushi: disconnect each stem's outputs
    Sushi-->>Agent: done
    Agent-->>Desk: Live mode. No stems, RECORD is off
  else they cannot
    Agent-->>Desk: Restart?
    User->>Desk: Yes
    Agent->>Sushi: restart with the new config
    Agent-->>Desk: Live mode, after a restart
  end
  Note over Desk,Agent: A take in progress refuses the change
```

## The options

### A. Rebuild Sushi with more outputs

Change `MAX_FRONTEND_CHANNELS` from 8 to, say, 32, and build Sushi 1.3.0
ourselves.

- **Gives:** every channel keeps its stem; nothing else in recording changes;
  the compiler's limit becomes a number.
- **Costs:** a build of Sushi and its dependencies, which hasn't been tried; a
  binary that is ours, not Elk's, on the rig and in CI; the patch carried
  through every upgrade (principle 4); Sonny's yes to install it. It does not
  make an add live.

### B. Recording decides the stems, not the channels

The rig says how it records: the panel's choice, everything as one, or live
mode. Channels without a stem are heard through the master only.

- **Gives:** more than three channels with today's Sushi; live mode for
  playing out; the master always recorded.
- **Costs:** `emit`, `rig_stems`, `take.yaml`, `take check` and the desk's
  panel change. A channel without a stem can't be re-mixed from its own file
  later, only re-amped from its dry file. A switch of mode is a restart until
  it is probed live.

### C. Add and remove channels live

Use the gRPC calls above to add a channel while the rig plays.

- **C1, a new track:** `create_track`, its chain, its send (bypassed, then
  faded in), and its MIDI connection. A synth channel needs nothing else. A
  socket channel also needs a PipeWire link made live, which nothing here
  does yet.
  - **Costs:** 1.3 ms late in the mix until the next restart. The rig file
    and Sushi differ in track order until then. A probe on the JACK frontend
    is needed first, as #190 did for removal.
- **C2, spare tracks:** the compiler adds two or three empty tracks ahead of
  the master, and a live add fills one.
  - **Gives:** the new channel is in order, with no delay.
  - **Costs:** a track's name can't be changed over gRPC (there is no rename
    in `sushi_rpc.proto`), so the agent would carry a map from channel to
    track, and saves, captures and takes would follow it. Each spare is a
    track on every rig. What an empty track costs is **unknown**.
- **Removal, either way:** mute the channel's send now (live, ramped, as
  `mute: true` is today), and take it out at the next restart. That avoids
  `delete_track`'s stuck runs.

### D. Leave it

Three channels, a restart to add. That is cheapest, but it doesn't meet
#400.

## The recommendation

**B first, then C1 for synth channels; A only if it is wanted later.**

1. **B, recording decides the stems.** It lifts the limit with the Sushi the
   rig already has, and gives live mode for playing out. Default to today's
   behaviour while a rig has three channels or fewer, so no rig file changes
   and every null test holds.
2. **C1, live add, for synth channels first.** They need no socket and no
   PipeWire link, and a layer is the case Sonny wants live. The 1.3 ms is
   inside a synth's own attack. Before turning it on, run a probe on the JACK
   frontend: many adds while playing, checking the sound and Sushi's answers.
   Use C2 only if the probe or Sonny's ear finds the 1.3 ms matters. Remove
   by muting at once and dropping at the next restart.
3. **A only if wanted.** It is the one way for more than three channels to
   each have their own stem in a take. If Sonny wants that, it is a separate
   decision with its own ADR.

```mermaid
flowchart LR
  %% C4 components, drawn as a flowchart: Mermaid's C4Component put lines through boxes
  rigfile[("<b>Rig file</b><br/>[YAML]<br/>Channels, inputs, chains, levels,<br/>and recording: how it records")]
  subgraph agent ["Agent"]
    compiler["<b>Compiler</b><br/>[Component: rigfile.compile_rig]<br/>Allocates inputs, the stems<br/>recording asks for, sends, the master"]
    emit["<b>emit</b><br/>[Component: emit.py]<br/>Writes Sushi's JSON config"]
    planner["<b>Live planner</b><br/>[Component: rigfile.diff]<br/>Plans a live change,<br/>or says why it needs a restart"]
    live["<b>Live edits</b><br/>[Component: live.py, elkpy 1.3.0]<br/>Track, plugins, send, MIDI connection;<br/>mutes for a remove"]
    takes["<b>Take planner</b><br/>[Component: transport.rig_stems]<br/>Stems where a channel has one,<br/>dry files, master.wav"]
  end
  sushi["<b>Sushi 1.3.0</b><br/>[Container: JACK frontend, gRPC]<br/>8 in, 8 out, up to 32 tracks"]
  recorder["<b>Recorder</b><br/>[Container: JACK client]"]

  rigfile -- read --> compiler
  compiler -- RigSpec --> emit
  emit -- "config, at start" --> sushi
  compiler -- "next config" --> planner
  planner -- steps --> live
  live -- "gRPC, while it plays" --> sushi
  compiler -- "outputs per channel" --> takes
  takes -- "ports to record" --> recorder
  recorder -- "taps outputs" --> sushi

  classDef person fill:#08427b,stroke:#052e56,color:#fff
  classDef system fill:#1168bd,stroke:#0b4884,color:#fff
  classDef container fill:#438dd5,stroke:#2e6295,color:#fff
  classDef component fill:#85bbf0,stroke:#5d82a8,color:#000
  classDef external fill:#999999,stroke:#6b6b6b,color:#fff
  class rigfile,sushi,recorder container
  class compiler,emit,planner,live,takes component
```

### Adding a channel, today and under the recommendation

```mermaid
sequenceDiagram
  autonumber
  title Today: adding a channel is a restart
  actor User
  participant Desk
  participant Agent
  participant Sushi
  participant PipeWire
  User->>Desk: Add channel
  Desk->>Agent: add the channel to the rig file
  Agent->>Agent: compile, check it fits: at most 3 channels
  Agent-->>Desk: Added. Restart?
  User->>Desk: Reload, Yes
  Agent->>Sushi: stop
  Note over Sushi,PipeWire: the sound stops for a few seconds
  Agent->>Sushi: start with the new config
  Agent->>PipeWire: the patchbay for the new rig
  Agent-->>Desk: Restarted
```

```mermaid
sequenceDiagram
  autonumber
  title Recommended: a synth channel added live
  actor User
  participant Desk
  participant Agent
  participant Sushi
  User->>Desk: Add channel: a pad on the pickup
  Desk->>Agent: add the channel to the rig file
  Agent->>Agent: compile with its recording setting: no new stem
  Agent->>Agent: plan the live steps (rigfile.diff)
  Agent->>Sushi: create_track(pad, 2)
  Agent->>Sushi: create its plugins, then its send, bypassed
  Agent->>Sushi: set their parameters
  Agent->>Sushi: connect the pickup's MIDI port, by MIDI channel
  Agent->>Sushi: un-bypass the send: it fades in over 10 ms
  Sushi-->>Agent: each step confirmed and read back
  Agent-->>Desk: Added, live. In order at the next restart
  Note over Agent,Sushi: If a step fails, the agent undoes what it made<br/>and says so. Failing that, it offers a restart.
```

## What is not known yet

- Whether adding a track, its plugins and its connections while Sushi plays
  on the laptop's JACK frontend is clean every time, and whether a plugin's
  instantiate disturbs the audio. That needs a probe like #190's.
- Whether the 1.3 ms of a live-added channel is heard.
- What an empty track costs, for C2.
- Whether the release AppImage has PortAudio, and what a rebuild takes in
  practice.
- The pickup's MIDI channels per string in Mono mode (#284).
- CPU on the laptop with many channels. The figures above are from a
  container, and the totals are estimates.

## Diagrams

The diagrams on this page are Mermaid, written as code in ```mermaid blocks,
so they live in the repository and GitHub draws them. Each was rendered with
mermaid-cli before it was committed, to check that it parses and can be read
([how](../../tool/spikes/channels/README.md)).

The three C4 views (context, containers, components) are drawn as flowcharts
in C4's style: boxes marked `[Person]`, `[Container: …]` or
`[Component: …]`, coloured as C4 colours them. They were first written in
Mermaid's own C4 syntax (`C4Context`, `C4Container`, `C4Component`), which
Mermaid marks experimental. Those versions parsed, but they rendered with
labels on top of boxes and lines through them, and couldn't be read.
See also [Design](README.md#diagrams).

## Sources

- Sushi 1.3.0: github.com/elk-audio/sushi at tag 1.3.0; its gRPC API,
  github.com/elk-audio/sushi-grpc-api at `d4584f9`; elkpy 1.3.0,
  github.com/elk-audio/elkpy at tag 1.3.0.
- #190's probe: `tool/spikes/live_remove_track/README.md`.
- #166's synth research: `tool/spikes/synth_research/README.md`.
- [The rig file](../reference/rig-file.md), [Takes](../reference/takes.md),
  [Building a rig](../guide/building-a-rig.md), [A MIDI rig](midi-rig.md).
