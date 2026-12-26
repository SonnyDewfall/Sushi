# Setting up inputs, amps and recording on the desk, for any device (#408)

**Status: design.** Nothing here is built into the desk yet. What exists:

- an interactive mock-up, [`tool/spikes/io-setup/mock.html`](../../tool/spikes/io-setup/mock.html),
  standalone (open it in a browser from the repository; no agent, nothing saved);
- its renders, beside it in `tool/spikes/io-setup/` (made by `render.mjs` there);
- a read-only lister of this machine's devices and ports from one `pw-dump`
  snapshot, [`devices.from_pw_dump`](../../tool/src/sushi_rig/devices.py),
  tested against the rig's capture (`tool/tests/test_devices.py`). No
  endpoint uses it yet.

The renders:

| File | Shows |
|---|---|
| `io-sonny-glass.png` | Sonny's layout of 24 Dec on his laptop, in the Glass skin |
| `io-optional-mic.png` | the optional USB mic added on in 4 and open: its source, its amp, its group |
| `io-input-dropdown.png` | a channel's input dropdown held open: the named inputs by device, the rest disabled until named |
| `io-shared-amp.png` | the same rig switched to one shared amp: both channels on iD14 input 1 through it |
| `io-shared-amp-greyed.png` | one shared amp on iD14 input 1, a channel on iD14 input 2 open: "The shared amp" greyed, with the reason |
| `io-shared-amp-input2.png` | the shared amp moved to iD14 input 2 with its input dropdown: those channels through it, iD14 input 1's now dry |
| `io-edit-amped-channel.png` | iD14 input 1's amped channel open |
| `io-refused-inputs.png` | four channels added: nine inputs, refused, with why |
| `io-refused-outputs.png` | a fourth group added: ten outputs, refused, with why |
| `devices-sonny-id14.png`, `devices-sonny-rode.png` | this machine's devices: the iD14's ports, the RØDE's |
| `io-studio-invented.png`, `devices-studio-invented.png` | a second machine, **invented**: another interface, a stereo keyboard input |
| `io-sonny-rack.png` | the first, in the Rack skin |

## What Sonny asked for

On 24 Dec (#408, #400):

- Sushi's 8 inputs, then the tracks, then the 8 outputs, left to right, one
  row per input and per output, with free slots greyed: the tables drawn
  that day. The first says what uses each input and where it comes from;
  the tracks table, what each sends to; the outputs table, which group or
  master uses each output and where it goes.
- Editing in place: pick a row's source, its amp, its group.
- His layout: in 0 and 1, iD14 input 1 through its own NAM and dry; in 2
  and 3, iD14 input 2 the same; in 4 the RØDE USB mic; in 7 the tuner. The
  outputs are the master and recording groups A, B and C; the mic goes to C.
- Later the same day, Sonny's decisions: **the tuner is always on iD14
  input 1**, a fixed row; **existing rigs keep one shared amp**, and the
  screen switches a rig between one shared amp and an amp per channel, with
  a CPU warning on the second; **the vocal mic is not needed** while an
  instrument is on iD14 input 2, so the USB mic is an optional row on a free
  input, a workaround to be tested later, not part of the default layout.
- It must work for other devices, with an interface to set them up, not
  YAML edited by hand.

## Two screens, two files

The split is the one the code already has: **the machine file** says what
this machine's hardware is and names it; **the rig file** says what a rig
does with those names. A rig names roles, never ports, which is why the
same rig file runs on another machine whose file has the same names.

| Screen | Edits | File | Saved by |
|---|---|---|---|
| **Inputs, tracks and outputs** | each channel's source, its own amp, its group; the groups' names; one shared amp or an amp per channel; where the master goes; channels added and removed | the rig file, `config/rigs/<rig>.yaml` | the rig's own Save, as every rig edit today |
| **This machine's devices** | which ports have a name, the name, its label, its kind, stereo pairs | the machine file, `machines/<hostname>.yaml` | its own Save, pressed by the user |

The top row says which file the screen in view writes ("Rig file" or
"Machine file"), and Save and Revert act on that one.

### Inputs, tracks and outputs

Three plates, the desk's own (`io-sonny-glass.png`):

- **Sushi's inputs**, in 0 to 7. A row is a channel (its name, NAM or dry,
  and the named input it comes from, with the device under it), the tuner,
  or free (faded). A stereo source takes two rows, left and right.
- **Sushi's tracks**, one row a track: each channel and what it sends to
  (its group, or "Master only"), the tuner (sends nothing), each group (to
  the master, and the outputs its stem takes), the master. A synth channel
  is here with "MIDI, no input" and takes no input row. Under it: + Channel,
  + Synth channel, + Group.
- **Sushi's outputs**, out 0 to 7: the master's pair (to the monitors, and
  the take's mix), then each group's stem pair (to the recorder), then free.
  A note says dry files come from the devices and use no output.

**Dropdowns wherever there is a choice** (Sonny, 24 Dec): a native
`<select>` for each, and free text only where there is nothing to choose
from (a channel's or group's name, a port's label). The API gives each
dropdown its options (`options` in `GET /devices` and in
`POST /layout/check`'s answer; the amp models are `GET /amp/models`).

Every row is a key. A channel's row opens a panel over the tables
(`io-optional-mic.png`): its name; **comes from**, a dropdown of this
machine's devices (an option group each) and their ports, the named ones to
pick and the rest disabled, "not named" (`io-input-dropdown.png`); **amp**,
a dropdown of No amp and The shared amp or Its own amp, as the rig's form
allows, with the model's dropdown beside it; **records in**, a dropdown of
the rig's groups and None. A group's row renames it
(and every channel's `group:` that names it, in the same edit).
The tuner's row is fixed and read-only: it always hears iD14 input 1 (the
`guitar-in` role), before any amp. The master's row has a dropdown of the named outputs. A free input row adds a channel there; the first free one
offers the optional USB mic, dashed, as a row to add.

Under the inputs, the **Amps** dropdown, One shared amp or An amp per
channel, switches the rig's amp form (`io-shared-amp.png`). Shared: an
**input** dropdown, the role the shared amp sits on (iD14 input 1 unless
changed; `io-shared-amp-input2.png`), and a model dropdown; each channel on
that input shows "shared NAM" unless set to No amp. Per channel: each channel's panel has its own amp and
model dropdowns, and with more than one NAM the line under the switch
and the message line warn that each is a process of its own and its CPU is
not yet measured on the rig.

**What decides which input a channel takes is its order**, as the compiler
allocates today: channels from in 0 up, the tuner at the top of the
frontend (`rigfile._inputs`, `rigfile.tuner_inputs`). So the screen moves a
channel to another input by moving it in the list (the rack's move, which
exists: `POST /rigs/{name}/channels/{channel}/move`), and does not pin a
channel to a number. Sonny's in 4 to 6 are free because nothing comes after
in2-dry, not because the rig says so.

**The checks run on every change**, and say why in the message line, in the
desk's words:

| Check | Refused when | Example |
|---|---|---|
| inputs | the channels' widths and the tuner's are more than 8 | "Refused: needs 9 inputs, Sushi has 8 (channels 8, the tuner 1). Take a channel off, or make one a synth." |
| tracks | channels, the tuner, the groups and the master are more than 32 | "Refused: needs 33 tracks; Sushi has 32." |
| outputs | the master's 2 and 2 per group are more than 8: more than 3 groups | "Refused: needs 10 outputs, Sushi has 8 (the master 2, 4 groups 2 each). Move Group D's channels." |
| names | a channel name breaks the naming rule, repeats, or is the compiler's | "Refused: two channels are called mic." |
| sources | a channel's source, the tuner's or the master's is not named on this machine | "…is not named on this machine. Name it on Devices, or pick another." |

A refused layout cannot be saved; the row that does not fit is drawn red
under the eight (`io-refused-inputs.png`, `io-refused-outputs.png`), and
the "Fits Sushi" plate's count goes red. A named source that is **not
plugged in** (the pickup, until it arrives; the FBV in the capture used
here) is a warning, not a refusal: the rig saves and that channel is
silent until it is.

The 8, the 8 and the 32 are Sushi 1.3.0's: `MAX_FRONTEND_CHANNELS` in its
JACK frontend (`rigfile.MAX_FRONTEND_CHANNELS`), and 32 tracks as #400's
architecture document reads them from Sushi's source. On the desk these
checks are the compiler's, not the page's: the page sends the layout and
shows what came back (below, "The API"). The mock-up does its own sums only
to show the screen.

### This machine's devices

Two plates (`devices-sonny-id14.png`):

- **Devices**: every sound card and MIDI device the snapshot shows, with a
  lamp (lit: in the snapshot; dashed: in the machine file but not plugged
  in), its bus and how many of its ports are named. By default only devices
  with something named; a box shows the rest and each card's monitor ports.
- **Ports** of the device picked: each port as PipeWire names it
  (`Audient iD14:capture_AUX0`, the alias the machine file writes), its
  direction (into the rig, out of it, MIDI in), its **name** and **label**,
  its **kind**, and what uses it. The kind is one dropdown that also names
  the port: Not used, or what it is (instrument or mic for an input, output
  for a playback, pedal board or MIDI instrument for MIDI). Picking a kind
  names an unnamed port; Not used takes a name away, refused while a rig
  uses it ("Refused: amped-and-dry uses guitar-in…"). A named port has its
  label to edit, and a second dropdown, Mono or Stereo with the next port,
  where a pair is possible.

**Name and label.** A role's key (`guitar-in`) is what rig files name;
renaming it would break every rig that uses it. So the screen shows and
edits a **label** ("iD14 input 1"), and the key stays. This is how the
screens name inputs by input and amp rather than by instrument, as Sonny
asked on 24 Dec (#400), without rewriting a rig. A new name's key is made
from the device and port when it is first named, and shown small under it.

**Kind.** Instrument, mic, output, pedal board, MIDI instrument. It decides
what a picker offers (a channel's source lists inputs and, for a synth
channel, MIDI instruments; the master's lists outputs), and it is what the
tuner's warning reads ("listens to … which is not named an instrument").

The machine file gains two optional fields per role, **proposed here**, as
the machine file is #408's to change:

```yaml
roles:
  guitar-in:
    ports: ["Audient iD14:capture_AUX0"]
    mono_to_stereo: true
    label: iD14 input 1        # proposed: what the screens show
    kind: instrument           # proposed: instrument | mic | output
  usb-mic:
    ports: ["RØDE NT-USB Mini:capture_MONO"]
    mono_to_stereo: true
    label: RØDE mic
    kind: mic
```

A role without them reads as today: its key is its label, and its kind is
inferred from its direction (an input is an instrument, a playback an
output). MIDI devices are controllers, as today, typed `pedal` or (since
#286) `instrument`; the screen edits their `port`. A role a new name makes
is mono, `mono_to_stereo: true`, as every input role is today; ticking
"stereo, with the next port" makes it two ports and no `mono_to_stereo`.

Where the list comes from: `devices.from_pw_dump(dump)` groups ports by
card (PipeWire's `device.id`), so the iD14's capture node and playback node
are one device, and lists only physical ports, never Sushi's, Carla's or any
program's. MIDI devices come through PipeWire's ALSA MIDI bridge, one device
per client. What it does not do yet: merge in what the machine file names
but the snapshot lacks (the FBV, the pickup). The agent would do that, from
the machine file, for the "not plugged in" rows.

## The rig file and machine file, together

**Status: approved on 24 Dec; the machine file's half is built (below,
"The API").** One schema for
the two screens, taking #128's amp from ADR-0003 as it stands (Accepted) and
taking #400's groups as approved on 24 Dec (being built alongside). Everything not marked new is
today's schema, unchanged.

### The machine file: what the Devices screen writes

The machine file stays a list of **named ports** (roles) and **MIDI
devices** (controllers). It holds **no device entries**: which device a port
belongs to, and whether it is plugged in, is read from the live graph
(`devices.from_pw_dump`) every time, so unplugging or replugging a device
never makes the file stale. The screen writes only these:

```yaml
schema_version: 1
interface: Audient iD14            # informational, as today; never written by the screen
roles:
  guitar-in:                       # the key: what rig files name. Never renamed by the screen
    ports: ["Audient iD14:capture_AUX0"]   # one port (mono) or two (a stereo pair, left then right)
    mono_to_stereo: true           # as today: a mono port feeding a stereo chain says so
    label: iD14 input 1            # NEW, optional: what the screens show. Default: the key
    kind: instrument               # NEW, optional: instrument | mic (a capture) or output (a playback)
  usb-mic:                         # a port named on the screen: a new key, from its device and port
    ports: ["RØDE NT-USB Mini:capture_MONO"]
    mono_to_stereo: true
    label: RØDE mic
    kind: mic
  monitor-out:
    ports: ["Audient iD14:playback_FL", "Audient iD14:playback_FR"]
    label: Monitors
    kind: output
controllers:
  fbv:                             # as today; the screen edits `port` and `label` only
    type: pedal
    port: "FBV Express Mk II:FBV Express Mk II MIDI 1"
    label: FBV                     # NEW, optional
    channel: 0
    controls: {...}                # never touched by this screen
  pickup:                          # #286's instrument; the screen creates it with #286's
    type: instrument               #   required fields and the port picked
    port: "<the pickup's port, picked once it is plugged in>"
    label: Pickup
    mode: mono
    strings: [0, 1, 2, 3, 4, 5]
```

- **`label`** (new, roles and controllers): free text, shown wherever the
  role or device is picked. Absent, the key is shown. It never reaches the
  compiled config or the patchbay.
- **`kind`** (new, roles): `instrument` or `mic` for a role read from
  (capture ports), `output` for one written to (playback ports). Absent, a
  capture role reads as `instrument` and a playback role as `output`, which
  is what every role in today's files is. A `kind` against the ports'
  direction (an `output` on capture ports) is refused by the machine-file
  save and the set-up check when there is a graph to read; `machine check`
  reads no graph, so it checks only that the kind is one of the three. It
  decides what pickers offer; the compiler ignores it.
- **Stereo**: two `ports` and no `mono_to_stereo`, as today's list form
  already means. The screen's "stereo, with the next port" writes that.
- **Naming a port** adds a role whose key is made from the device and port
  (lowercase, `-` between words, unique in the file); **unnaming** removes
  it, refused while any rig in `config/rigs/` names it.
- **What is never written**: `interface`, a controller's `channel`,
  `controls`, jobs and ranges, and any key the screen does not know, all kept
  as they are with their comments (`yamlmerge.merged`).

### The rig file: what the inputs, tracks and outputs screen writes

```yaml
# An amp per channel. A shared-amp rig has instead today's rig-level
# `amp:` and no channel `amp:` (ADR-0003: one form per rig, never both).
channels:
  - name: in1-nam
    input: guitar-in               # as today: a role. Several channels may name one role
    width: mono                    # as today; must be a width the role can feed
    amp:                           # ADR-0003: this channel's own NAM. Absent: dry
      plugin: nam
      model: amp/models/Neve 2.nam
      parameters: {Input Lvl: 0.0, Output Lvl: 6.0}
    group: a                       # #400: one of recording.groups. Absent: master only
    chain: [...]
  - name: in1-dry
    input: guitar-in               # the same socket, a second channel, no amp
    width: mono
    group: c
    chain: [...]
  - name: pickup-synth
    input: midi                    # #286: a synth channel takes no Sushi input
    device: pickup                 # #286: an `instrument` controller in the machine file
    midi_channels: [0, 1, 2, 3]
    group: b
    chain: [...]
recording:                         # #400, optional: absent, each channel is its own stem, as today
  groups: [a, b, c]                # 1 to 3 names, in output order: out 2-3, 4-5, 6-7
master:
  output: monitor-out              # as today: a role whose kind is output
  chain: []
```

- **Inputs.** A channel's `input` names a role of the machine file (or
  `midi` with a `device`, #286). Several channels may name one role, as two
  do today in six committed rigs: each channel still takes an engine input
  of its own, allocated in channel order from in 0, and the patchbay links
  the role's port to each. Nothing names an engine input number; the
  screen's "move to another input" is moving the channel in the list.
- **Amp** (ADR-0003, accepted by Sonny on 24 Dec, taken as written). A channel may carry its own
  `amp:`, the same shape as the rig-level one (`plugin`, `model`,
  `parameters`). A channel without one is dry, including a second channel
  on an amped channel's socket. The rig-level `amp:` keeps today's meaning
  (one NAM in front of every channel on the guitar role). **A rig uses one
  form or the other, never both**. Channel amps compile to `_amps`, a list
  (channel, plugin, model, parameters, engine name, plugin name, OSC port);
  the rig-level amp stays `_amp`. For the screen this means:
  - the screen's switch, **One shared amp | An amp per channel**, is the
    choice between the two forms. Sonny decided on 24 Dec that every
    existing rig keeps its one shared amp, and that one amp will be the
    usual case because of the processor load, so shared is the default and
    nothing is converted unless the user switches;
  - **any channel can be set to no amp** (Sonny, 24 Dec). Each channel's
    pop-up offers **No amp**, and beside it **The shared amp** in a shared
    rig or **Its own amp** (with the model picker over `amp/models/`) in a
    per-channel rig;
  - shared: the switch's model and input dropdowns edit the rig-level
    `amp:`. Its input is the optional `input:` that #128 adds to the
    rig-level `amp:`, the role the shared amp sits on, `guitar-in` when
    absent; Sonny decided on 24 Dec that a channel on iD14 input 2 can use
    the shared amp. A channel on that role plays through it unless set to
    No amp, which is `amp: none` on the channel (#128; compiled to
    `_amp_dry`, its input dry into its chain). A channel on
    another role is dry, and its "The shared amp" is greyed with the
    reason, "the shared amp is on <role>; use an amp per channel to amp a
    second input". Sonny decided on 24 Dec that the shared amp serves one
    input only: the compiler refuses two inputs through it (#128), and
    `POST /layout/check` returns that refusal as the compiler words it;
  - per channel: No amp is a channel without `amp:`, as ADR-0003 has it;
  - the conversions are the agent's, `POST /rigs/{name}/amps {"form"}`
    (`rigfile.with_amp_form`), not the screen's own, so the screen converts
    as `rigfile.amp_per_channel` and `rigfile.shared_amp` do and is refused
    where they refuse, the refusal shown on the Amps line (25 Dec: the
    screen's own conversion dropped the knobs, and shared two inputs). The
    layout save writes an amp's plugin and knobs where the screen gives
    them, so a converted amp keeps its levels;
  - shared to per channel: each channel playing through the shared amp gets
    an `amp:` that is a copy of the shared one, plugin, model and every
    knob, the rig-level `amp:` goes, and every other channel stays dry;
  - per channel to shared: the first channel amp (model and knobs) becomes
    the rig-level `amp:`, every channel `amp:` goes, and a dry channel on
    its role gets `amp: none`, so no channel changes between amped and dry.
    Refused when the amped channels are on two inputs (Sonny, 24 Dec: two
    channels on different inputs never share one amp), or play two models
    and none is named to keep;
  - **the CPU warning**: per channel with more than one amp, the screen
    warns that each NAM is a process of its own and its load at the rig's
    quantum is not yet measured. A warning, never a refusal: the measurement
    is Sonny's, on the rig.
- **Groups** (#400, approved; its fields, used as given). A rig-level
  `recording:` with `groups:`, 1 to 3 names in output order (out 2-3, 4-5,
  6-7), and a channel's optional `group:` naming one of them; a channel with
  no `group:` is in the master only.
  - **No `recording:`**: exactly today, each channel its own stem, at most
    3 channels with a stem. The screen shows each channel's stem in the
    outputs table, and the "records in" picker offers "+ Group", which adds
    `recording:` with the first group and puts the channel in it.
  - **With it**: no channel stems; a track `group_<name>` per group, empty
    or not, so every group takes its tracks and outputs (the mock-up shows
    an empty one greyed, "no channel yet: its stem is silent"). `group_*`
    names are reserved.
  - **Refused**, by the compiler and so by the screen's checks: a `group:`
    without `recording:`, more than 3 groups, a name twice, and a group
    named as a channel is.
  - **Not in the rig file**: live mode (a switch on the desk, Sonny, 24 Dec)
    and the tuner.
  - The screen edits: "+ Group" appends a name (refused at a fourth); a
    group's row renames it and every `group:` naming it, or removes it,
    leaving its channels master only; removing the last group removes
    `recording:`, which turns channel stems back on, so the screen says so
    first; a channel's "records in" sets or removes its `group:`.
  - "Records" is a dropdown: a stem per channel (no `recording:`), in
    recording groups (once there is one), or the master alone with no
    channel stems (`groups: []`, a different thing from no `recording:`,
    so offered by name and never reached by taking the last group away).
    Either of the first and last takes every group away, and every
    channel's `group:` with it.
  - The tracks plate lists each group after the channels, by the check's
    track `kind`, with the channels in it from the draft; one with none is
    greyed. Saving the running rig's groups restarts it at the reload (a
    group's track added or taken away, or a channel moved between them),
    and the line says so, with why, before Save.
- **Tuner**: decided by Sonny on 24 Dec, **always on iD14 input 1**: the
  machine file's `guitar-in` role, before any amp. No rig key; the screen
  shows a fixed, read-only row at the top of Sushi's inputs. This answers
  ADR-0003's open item 1 and replaces its "first channel with an amp" rule,
  which would hear an amp's output in a per-channel rig. On another machine
  the tuner hears whichever port that machine's `guitar-in` names.
- **Master**: as today, `master.output` names a role, now one whose `kind`
  is `output`.

### The checks, and where each lives

| Check | Of | Lives in |
|---|---|---|
| inputs ≤ 8, outputs ≤ 8, tracks ≤ 32, with the arithmetic | rig against machine | the compiler (`rigfile.compile_rig`'s ceiling today, extended to groups per #400 and to `_amps`) |
| a channel's role exists, has the width it is used at, and is a capture | rig against machine | the compiler and `rigedit.role_options`, as today |
| one amp form per rig; an `amp:` only on an audio channel | rig | the compiler, per ADR-0003 |
| `label`, `kind` one of three, stereo pairs, unique keys | machine | `MachineSpec.validate` (`machine check`) |
| `kind` against the ports' direction | machine against the graph | the machine-file save and the check, when a graph can be read (none offline) |
| a role still named by a rig | machine against every rig | the machine-file save and the check, before writing |
| every rig naming a rewired role (ports, `mono_to_stereo`, `kind`) still compiles and wires | machine against every rig | the machine-file save and the check, through `rig.compile_rig_draft` |
| a role's port or a controller's port not in the live graph | machine against the graph | a warning from `GET /devices`, never a refusal |

## Saving

- **Nothing is written until the user presses Save**, on either screen. Every
  edit before that is the page's, checked by the agent on each change.
- **The rig file** is written as rig edits are today: the agent compiles and
  wires the edited rig against the machine file as `up --rig` would, and
  writes it only if that passes, in place, keeping its comments
  (`rigedit`, `yamlmerge.merged`). The rig is restarted to hear it.
- **The machine file** is written by the agent, on Save only, through the
  same `yamlmerge.merged`, so its comments (the iD14's notes, the FBV's)
  stay. Before writing, it validates the result as `sushi-rig machine check`
  does, checks every rig in `config/rigs/` still names only roles it has,
  and compiles and wires every rig that names a role the edit rewires,
  refusing, with the rig's name and the compiler's words, any the edit
  would stop coming up; one that does not come up before the edit either
  is a warning, not a refusal. A rig file that will not read holds back
  any role taken away or rewired, since what it names is not known. A kind
  that could not be checked against the graph is saved with a warning. It refuses if the file changed on disk since the page read it (the
  page sends the hash it was given). **Tests and CI never write a machine
  file**: they run on copies in a temporary directory, as the frozen
  fixtures' rule already has it (`tests/rig_fixtures.py`).
- **Changing devices is a restart** of the rig, until #400's live add.

```mermaid
sequenceDiagram
    actor User as The user
    participant Desk as The desk (page)
    participant Agent
    participant Files as Machine file / rig file
    User->>Desk: edits a row
    Desk->>Agent: POST .../check (the layout as edited)
    Agent-->>Desk: the three tables, problems
    Desk-->>User: rows, counts, the message line
    User->>Desk: Save
    Desk->>Agent: POST (the layout, the hash it was read at)
    Agent->>Agent: compile and wire (rig) / validate (machine)
    Agent->>Files: write, keeping comments
    Agent-->>Desk: saved, or refused with why
```

## The API the desk would need

**Built** (agent.py's set-up block, iosetup.py; tests
`tests/test_iosetup.py`, `tests/test_agent_setup.py`): the four routes
below. **Not built**: the rig half (the routes after them), which waits for
#128's channel amp and #400's groups to land in the compiler; until then a
rig is written through the existing channel routes.

- `GET /devices`: this machine's devices from one `pw-dump` snapshot
  (`patchbay.read_pw_dump`, called as it stands; `devices.from_pw_dump`),
  each port with `direction` ("from" a port the rig reads, "to" one it
  writes) and `named`, the roles and controllers that name it; the
  machine file's `roles` and `controllers`, each with `present` and its
  label, a role with its `kind` (as written, else from its ports'
  direction, else its name); and `warnings`: a port not plugged in, a
  `kind` the wrong way round for its ports; and `options`, the dropdowns'
  lists (`inputs`, `outputs`, `kinds` by direction, `controllers`, each
  option `{value, label, present}`). Without a graph, `devices` is null,
  `graph_error` says why and nothing is called missing. Read only.

  ```json
  {"devices": [{"name": "Audient iD14", "api": "alsa", "bus": "usb",
                "ports": [{"alias": "Audient iD14:capture_AUX0", "direction": "from", "media": "audio",
                           "monitor": false, "named": [{"role": "guitar-in", "label": "iD14 input 1"}]}]}],
   "roles": {"guitar-in": {"label": "iD14 input 1", "kind": "instrument", "kind_written": true,
                           "ports": ["Audient iD14:capture_AUX0"], "mono_to_stereo": true,
                           "present": true, "missing": []}},
   "controllers": {"fbv": {"label": "fbv", "port": "FBV Express Mk II:FBV Express Mk II MIDI 1",
                           "type": "pedal", "present": false}},
   "warnings": ["fbv (fbv): FBV Express Mk II:FBV Express Mk II MIDI 1 is not plugged in"],
   "graph_error": null, "problems": []}
  ```

- `GET /machine`: the machine file's `roles` and `controllers` as data,
  its `problems` as `machine check` finds them, and `hash`, which a save
  sends back.
- `POST /layout/check {"machine"?: {"roles"?, "controllers"?}, "rig"?}`:
  the machine file with that edit and, given a rig file's data, the rig on
  it, compiled and wired as `up --rig` would (`rig.compile_rig_draft`), so
  the screen and the compiler cannot disagree. `ok`, `refused` (every
  reason), `machine_problems`, `rig_problems`, and `layout`: each of
  Sushi's inputs and outputs with the tracks on it, the tracks with their
  inputs, outputs and source role, `counts` and `limits` (8, 8, 32); and,
  given a rig, `options`: its `groups` (and None), the `amp_forms`, the
  `amp_form` it uses, the `amps` a channel may choose in it, `amp_input`
  (the role the shared amp sits on), and `channel_amps`, each channel's
  amp options by name, "shared" disabled off that role, with the reason
  "the shared amp is on <role>; use an amp per channel to amp a second
  input". The
  32 tracks are the one check of its own: the compiler does not count
  tracks, since no rig it takes today comes near. Writes nothing.
- `POST /machine {"roles"?, "controllers"?, "hash"}`: the save. A role's
  entry patches it (`ports`, `mono_to_stereo`, `label`, `kind`): a key
  given replaces, a key given null is taken away, a key left out is kept;
  a new role needs its `ports`; null for the whole role takes it away. A
  controller's names only its `port` or `label`. `ports` is a list of port
  names; a label or port with a tab or other control character is a 400.
  Refused (409, `problems`), nothing written: `stale` when the file is not
  the one read; `busy` while another lifecycle step holds the lock;
  `machine` when `machine check` refuses the result, a new role's key
  breaks the naming rule, the edit names a controller the file lacks, a
  role it takes away is used by a rig of config/rigs/, a rig naming a role
  it rewires would not come up, a rig file will not read while a role is
  taken away or rewired, or, with a graph, a kind its ports contradict.
  Written through `yamlmerge.merged`, so comments and every key the screen
  does not edit stay; a role written short stays short until it says more.
  A running rig keeps its wiring until it is next started, reloaded or
  switched. No test writes a machine file of machines/: they use copies.

Still to build, for the rig half:

- `GET /rigs/{name}/io` **new**: the three tables as the compiler
  allocates them for this rig on this machine.

  ```json
  {"inputs":  [{"n": 0, "use": "channel", "channel": "in1-nam", "part": null,
                "role": "guitar-in"}, {"n": 5, "use": "free"}, {"n": 7, "use": "tuner"}],
   "tracks":  [{"name": "in1-nam", "sends_to": "group_a"}, {"name": "tuner"},
               {"name": "group_a", "outputs": [2, 3]},
               {"name": "master", "outputs": [0, 1]}],
   "outputs": [{"n": 0, "use": "master", "part": "left", "role": "monitor-out"}],
   "counts":  {"inputs": 6, "tracks": 11, "outputs": 8},
   "problems": [{"refused": false, "text": "pickup-synth: Pickup is not plugged in…"}]}
  ```

- `POST /rigs/{name}/io/check` **new**: the rig's channels as edited; the
  same answer as the GET, from a dry compile. Writes nothing. The page calls
  it on each change.
- `POST /rigs/{name}/io` **new**, or the existing channel routes
  (`/rigs/{name}/channels/add`, `…/{channel}/input`, `…/{channel}/move`,
  `/live/remove`) one change at a time, then `/rig/save`. Which is the
  build's choice; a whole-layout POST makes Revert and the checks one
  thing.

A channel as the page sends it, in the rig file's own shape (the section
above):

```json
{"name": "in1-nam", "input": "guitar-in", "width": "mono",
 "amp": {"plugin": "nam", "model": "amp/models/Neve 2.nam", "parameters": {}},
 "group": "a"}
```

with `"amp": null` for a dry channel (ADR-0003), and the rig's
`"amp_form": "shared" | "channel"`, the shared `"amp"` when shared, and
`"recording": {"groups": ["a", "b", "c"]}` or none. The tuner is not sent:
it is fixed.

## What this depends on

- **#128, an amp per channel** (ADR-0003, accepted: `amp:` on a channel,
  compiled to `_amps`). The amp switch, the "own amp" toggle and model
  picker, and the NAM chip on a row, are its. Today a rig
  has one `amp:` and `amp.amp_patchbay` puts it in front of **every** link
  from the guitar's port, so both channels on iD14 input 1 would hear it:
  Sonny's amped-and-dry pair needs #128's per-channel wiring, where the
  amp sits between the port and that one channel's input. Until #128 lands
  the screen can show the rig's one amp and no toggle.
- **#400, recording groups** (fields approved 24 Dec, being built). The
  "records in" picker, the groups in the tracks table and their stems in
  the outputs table are its, and so is how a group is built in Sushi.
  Until it lands each channel has its own stem, as today, and the outputs
  table shows that: three channels' stems fill outputs 2 to 7. A live mode with recording
  off is #400's; Sonny wants it as a switch on the desk.
- **#318, the desk switch**: the screens are desk screens, in its glass and
  rack skins, opened from the Set up plate. Not buildable as desk UI before
  it merges; the mock-up is a spike for that reason.
- **#286, synth channels**: "+ Synth channel" and a MIDI instrument as a
  source are its `input: midi` channels and `instrument` controllers.
- Independent of all four, and buildable now: `GET /devices`, the machine
  file's `label` and `kind`, `POST /machine/check`, and the Devices screen.

## Still to settle

- **A second device has its own clock.** The RØDE is not the iD14, so
  PipeWire resamples it to the iD14's clock. Measure the added latency and
  any drift on the rig before calling #408 done (#408).
- **The USB mic as a vocal workaround.** Sonny will test later whether the
  RØDE on a free input is worth having alongside an instrument on iD14
  input 2.
- **Renaming a role.** This design keeps keys and edits labels. If Sonny
  wants keys renamed too (`guitar-in` to `input-1`), Save would have to
  rewrite every rig that uses the key, in the same write.
- **A MIDI device's port in a dump.** The capture used here has neither the
  FBV nor the pickup plugged in, so how their ports appear through
  PipeWire's MIDI bridge is not seen; the FBV's is as the machine file
  writes it, from `aseqdump`.
- **The invented machine is invented.** Its ports (`Scarlett 4i4:capture_AUX0`
  and so on) are a guess at what such an interface shows, made for the
  mock-up; no machine or capture behind them.

## What is verified and what is not

Verified:

- `devices.from_pw_dump` against the rig's capture and the latency
  fixture: the iD14 as one device of ten captures and four playbacks, the
  RØDE's `capture_MONO`, programs and video left out, monitors only when
  asked and only a card's, every port the laptop's frozen machine file names
  found the right way round (`tests/test_devices.py`, 18 tests; eight
  mutants of it, all killed).
- The mock-up renders without page errors in Chromium (Playwright 1.63) and
  each render was looked at.

Not verified:

- Nothing on the rig. No endpoint exists, nothing was written to a machine
  file or a rig file, and the mock-up's arithmetic is its own, not the
  compiler's.
- The mock-up was not tried in Firefox or on a phone's width, and its
  controls are not keyboard-tested.
- How the screens behave with #128's and #400's real schemas, which do not
  exist yet.
