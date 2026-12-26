# The machine file

`machines/<hostname>.yaml` is the one file that names physical ports. Everything
else addresses a **role** (`guitar-in`, `vocal-in`, `monitor-out`), so a rig
file works on another machine with another interface.

```yaml
# machines/sonny-dewfall-XPS-9320.yaml, without its comments
schema_version: 1
interface: Audient iD14
roles:
  guitar-in:
    ports: ["Audient iD14:capture_AUX0"]
    mono_to_stereo: true
  vocal-in:
    ports: ["Audient iD14:capture_AUX1"]
    mono_to_stereo: true
  monitor-out: ["Audient iD14:playback_FL", "Audient iD14:playback_FR"]
controllers:            # MIDI controllers: see the MIDI page
  mpd218:
    port: "MPD218:MPD218 Port A"
    channel: all
    controls:
      knob1: {cc: 3}
      pad1: {note: 36}
  fbv:                  # checked with aseqdump, 2026-11-22
    type: pedal
    port: "FBV Express Mk II:FBV Express Mk II MIDI 1"
    channel: 0
    controls:
      a: {cc: 20, kind: switch, behaviour: single}
      b: {cc: 21, kind: switch, behaviour: single}
      c: {cc: 22, kind: switch, behaviour: single, job: next}       # Next, on every rig
      d: {cc: 23, kind: switch, behaviour: single, job: mute-all}   # Mute all, a toggle
      pedal: {cc: 7, kind: expression, range: [20, 127]}
      wah: {cc: 11, kind: expression, range: [20, 127]}
      toe: {cc: 43, kind: switch, behaviour: latching}
```

Ports are written as qpwgraph shows them, `<client>:<port>`; the device's ALSA
*profile* is deliberately absent, and the live graph supplies it.
`machines/example.yaml` is a pattern to copy for a new machine (its port names
were written without the rig and want checking against a live graph), and
`machines/loopback-test.yaml` is for the loopback test in
`tool/spikes/live_rig/`. The web UI reads the roles for its input pickers; a
role a rig needs and the file lacks is said with the lines to add
([the agent](agent.md#new-rigs-and-channel-edits)). One route writes this
file, `POST /machine`, the set-up screen's Save (#408), and only when the
user presses it: it keeps the file's comments and every key it does not
edit, and refuses a file changed since it was read or a role a rig still
uses ([the agent](agent.md#setting-up-inputs-and-devices-408)). A
controller is described under `controllers:`; see [MIDI](midi.md).

## Labels and kinds (#408)

A role written in the long form may also say what the screens show for it
and what it is; a controller, the pickup's instrument entry included, may
carry a label:

```yaml
roles:
  guitar-in:
    ports: ["Audient iD14:capture_AUX0"]
    mono_to_stereo: true
    label: iD14 input 1     # shown wherever the role is picked; absent, the key is shown
    kind: instrument        # instrument or mic (a role read from), output (one written to)
controllers:
  fbv:
    label: FBV
    # ...as before
```

Both are optional, and the compiler and the patchbay never read them.
`machine check` refuses a label that is blank, more than one line or over
40 characters, and a kind other than the three. Without a kind, a role is
an instrument or an output by its ports' direction in the live graph, or
else by its name (`-in`, `-out`).

## Controllers

Each entry under `controllers:` is a MIDI device: its `port` as `aseqdump -l`
lists it (client, `:`, port), its `channel` (0 to 15, or `all`), and its
`controls`, each of which sends one `cc` or one `note`. A controller with a
`type` (`pedal`, #191) describes each control as well:

- `kind`: `switch` or `expression`;
- a switch's `behaviour`: `momentary` (the press, a rise through 64, toggles),
  `single` (every message is a press) or `latching` (followed);
- an expression pedal's `range`: `[heel, toe]`, what it sends, `[0, 127]` if left
  out. Informational, except that the agent silences a pedalled volume at or
  below the heel;
- a switch's `job` (#224), what it does on every rig, whatever the rig's own
  map says: `next`, on to the next rig of `config/rigs/` in file name
  order and from the last round to the first (`next-rig` is the same job by
  its old name), or, while a setlist plays, on to its next song, round from
  the last song and skipping songs whose rig is gone
  ([the setlist file](setlist-file.md)); `mute-all`, Mute all, the master
  out to the monitors muted or unmuted on each press while takes keep
  recording; `keep`, Keep that, the last minute or so played saved as a take
  ([below](#the-recorder-225)), which does nothing but say so while
  `recorder: keep` is off; or `previous-rig`, back one rig (or one song, while a setlist
  plays), stopping at the first. **A job beats a rig's map** (#266): a rig
  cannot assign a switch that has one (the page shows it disabled, and the
  agent refuses), and a rig file's line on it is not used, with a warning
  (the Pedals tab says "Old line" under the switch and offers Drop). This file is the one place a
  job is changed: give the switch another job, or take its `job:` out to free
  it for the rigs. A controller with a job needs its `port`, since the agent
  reads it.

A machine file written before #224 gave A `previous-rig` and B `next-rig`.
It still loads, and does what it says: A steps back and B steps on (now
round from the last rig to the first, since `next-rig` is `next`), and C
and D stay free. Its A and B win over a rig's map as any job does (#266), so
on such a file it is a rig's line on A or B that is not used. Nothing is moved
onto C and D behind the file's back; `machines/example.yaml` and this machine's
file give C and D the jobs.

`sushi-rig machine check` refuses a control that is not one: a type, kind or
behaviour it does not know, a note on a pedal or on a latching switch, a range
that is not a heel below a toe, a job given twice, and a model on a controller
without a type. What a rig may assign each control, and how the FBV Express
MkII's entry was checked with `aseqdump`, and how another board is, is in [MIDI](midi.md#the-device-model-191). A pedal
that is not plugged in is "not connected", not a fault, unless the running rig's
map is written for it; it is picked up when it is plugged in.

### An instrument: a MIDI pickup (#286)

An entry with `type: instrument` is a MIDI device a rig's synth channels
play from ([the rig file](rig-file.md#synth-channels-286)), not a controller:
it has no `controls`, nothing it sends is bound to anything, and a rig's
`midi:` map cannot name it.

```yaml
controllers:
  pickup:
    type: instrument
    port: "<client>:<port>"      # as `aseqdump -l` lists it
    mode: mono                   # mono: a MIDI channel per string; poly: one channel
    strings: [0, 1, 2, 3, 4, 5]  # mono only: the six channels it sends on; these if left out
    # channel: 0                 # poly only: the one channel it sends on, or all
```

`port` is required, in the same `<client>:<port>` form as a controller's.
`mode` is `mono` or `poly`. A pickup in mono mode sends each string on its
own MIDI channel, so each string can bend on its own and a rig can split
them across channels; `strings` lists those six channels, string 1 (high
E) to string 6, 0 to 15 as everywhere in this file, different from each
other. In poly mode it sends every string on one `channel` (0 to 15, or
`all` when it is not known; 0 if left out, the TriplePlay's default).
`machine check` refuses an instrument without a port, a mode it does not
know, `channel` in mono mode or `strings` in poly, and a `strings` that is
not six different channels. A rig whose synth channel listens on a channel
its instrument never sends on (a split by string on a pickup in poly mode)
is refused when it compiles, as it would be silent.

An instrument that is not plugged in when a rig that plays from it is up is
a fault, as the pedal a rig's map is on is: the agent shows it ("is not
connected ... Waiting for it") and the rig plays on, its other channels
untouched; it is picked up when it is plugged in. On a rig that does not
play from it, it is not opened at all.

### When the pickup arrives

The Fishman TriplePlay Express's port name is not known until it is plugged
in, so it is not in any machine file yet; `tool/tests/fixtures/synth/` has
one with a placeholder. On the day:

1. Plug the receiver in and list the MIDI ports:

   ```sh
   aseqdump -l
   ```

   Each line is a port: its number in the first column, `client:port`
   (`24:0`, say), then the client's name, then the port's. The machine file
   takes the two names, written `"<Client name>:<Port name>"`. To watch it,
   give `aseqdump` the numbers from the first column, not the names:

   ```sh
   aseqdump -p 24:0   # the first column of the pickup's line
   ```

   (`-p` reads the part after the `:` as a port number, so a name there
   works only by luck, and a client name with a `:` or `.` in it not at
   all.) It
   prints what the pickup sends as the strings are played: a note's line
   names its channel, which says whether it is in mono mode (a channel per
   string) and which channels. The numbers can change when it is plugged
   in again; the names do not, which is why the machine file has the names.
2. Add to the machine's file, under `controllers:`, with the name and the
   channels just read (Sonny's file; nothing does this for him):

   ```yaml
     pickup:
       type: instrument
       port: "<Client name>:<Port name>"
       mode: mono
       strings: [<ch>, <ch>, <ch>, <ch>, <ch>, <ch>]   # high E first, as aseqdump showed them
   ```

   or, in poly mode, `mode: poly` and `channel: <ch>` in place of
   `strings`.
3. Run `sushi-rig machine check` and `sushi-rig doctor`.
4. Make a rig with a synth channel. None of the committed rigs has one, so
   this is a new rig file in `config/rigs/` (Sonny's; nothing adds one for
   him). The frozen example, `tool/tests/fixtures/synth/pad-and-bass.yaml`,
   can be copied as a start: give it a new `name:` and file name, check that
   its roles (`guitar-in`, `monitor-out`) are the machine file's and that
   its `midi:` map suits the FBV as it is set up, and set each synth
   channel's `midi_channels` to the channels step 1 showed (or take them out
   to hear every string). The page cannot add a synth channel yet
   ([the rig file](rig-file.md#synth-channels-286)).
5. Bring that rig up. What to listen for the first time is in
   [MIDI](midi.md#open-until-the-pickup-is-here).

## The recorder (#225)

`recorder:` sets **Keep that**, the recorder's buffer of what was just played,
and is optional. It is in this file because what it costs is this machine's:
memory, and a second JACK client copying the take's columns every cycle.

```yaml
recorder:
  keep: mix          # off (the default), mix or stems
  keep_seconds: 90   # 60 to 120; 90 when left out
```

- **`keep: off`**, or no `recorder:` at all, holds nothing: no buffer, no JACK
  client, no ports. The recorder costs nothing until a take, as it always has.
- **`keep: mix`** holds the last `keep_seconds` of `master.wav`, what reached
  the monitors; **`keep: stems`** holds every stem a take of the rig records.
  Either way the buffer captures every column a take would, so a take started
  while it runs reads the same client rather than opening a second.
- **What it holds is memory, from the moment the rig starts:** 4 bytes a
  sample, a channel a column, for `keep_seconds` plus 5 s. A mix (two
  columns) is about 23, 35 and 46 MB at 60, 90 and 120 s; eight columns
  (guitar_vocal's stems) about 92, 138 and 184 MB.

A keep is a take of its own, named, finished and checked like any other, with
`kept` in its take.yaml; how it is made, and what it is refused for, is in
[the agent](agent.md#keep-that-225). The buffer starts again, empty, when the
rig, its stems, the quantum or this setting changes: a rig switch empties it.
`sushi-rig machine check` refuses an unknown key under `recorder:`, a `keep`
other than `off`, `mix` or `stems`, and a `keep_seconds` that is not a whole
number from 60 to 120; with any of those, nothing is kept. YAML reads a bare
`off` as false, which is off too. A switch's `job: keep` is how a pedal keeps;
no machine file gives a switch that job unless its owner writes it.

**Not run on the rig**: the buffer's xruns over an evening at quantum 128,
the memory it leaves free, and how long a keep takes to write while playing.

## Ports by role, not by device name

`Patchbay/rig.qpwgraph` names ALSA device *profiles*, so changing interface (or
profile) silently orphans it: qpwgraph keeps the dead links and nothing reports
them. Three commands address that (issue #54):

**`machines/<hostname>.yaml` is committed, deliberately.** It is the one
hand-authored file naming physical ports, and it is tracked for the same reason
the patchbay is: setting up a second machine proved it the most expensive thing
to recreate, and the next machine should start from a worked example rather than
from scratch. The hostname in the name is what keeps two machines' files from
colliding. Nothing in `.gitignore` excludes them, and nothing should — a
`machines/` entry added later on the assumption that these are per-machine
scratch would quietly undo this.

```bash
sushi-rig patchbay check [FILE]               # saved links whose node is not in the live graph
sushi-rig machine check [machines/x.yaml]     # validate a machine file on its own
sushi-rig patchbay generate rig.yaml -o /tmp/p.qpwgraph   # from machines/<hostname>.yaml
```

With no file named, `patchbay check` checks the patchbay the running rig's
qpwgraph loaded: its patchbay-file argument, read off the process (the rig
review's A2). That is qpwgraph's one positional argument (`qpwgraph [options]
[patchbay-file]`); `-a` is `--activated`, a flag. The process must be the one
the state file names: this user's, not exited, qpwgraph, and in the rig's
process group. So do `doctor` and the page's doctor. That is not the committed
`Patchbay/rig.qpwgraph`, which no rig of channels loads, nor the file beside the
run's compiled config, which a live switch does not write. With no rig up, or
its qpwgraph not running, there is nothing loaded to compare, and that is what
is said (`patchbay check` exits 0 then: the rig is not there to check, which is
not a node gone). When the rig's qpwgraph could not be asked which file it
loaded (its `/proc` entry unreadable, or the pid no longer the rig's qpwgraph),
`patchbay check` exits 2; `patchbay check FILE` and `doctor --patchbay FILE` check a file of
your own. A node missing from the running rig's patchbay has gone since the
start, since the rig writes it from the live graph each time it starts.

`patchbay check` sorts every node the saved file names into three states.
**Missing** (nothing live answers to that name) is the only one that exits 1, so
exit 1 means *a node is definitely gone*, not *something is wrong*. **Not
running** is a node the rig starts itself, absent because the rig is down: it is
listed, it does not fail, and it is not a pass for those links either — run
`sushi-rig up` and check again to cover them. **Present** needs no comment.

> Run it with the rig **up**. The first real run was made with the rig down and
> reported `sushi` and the tuner as gone alongside one genuinely dead profile —
> three findings where there was one. That was the tool's fault, and the two
> states above are the fix.

`generate` builds a patchbay from the machine file's roles and the `source:` /
`sink:` a track names (no fmit tap since fmit was removed, #262; a
patchbay saved with one still checks, its fmit links passed over). A rig of
channels with a guitar channel also links the guitar's port into the
guitar's tuner's input at the top of Sushi's frontend (`sushi:audio_input_7`,
#58), which the amp's patchbay leaves dry ([the rig file](rig-file.md#the-guitars-tuner-58)). It prints to stdout
or the path you give. **`Patchbay/rig.qpwgraph` is generated** — from
guitar_vocal's v1 source, `config/retired/v1/src/guitar_vocal.yaml` since the
v1 configs were retired (#218), and `machines/sonny-dewfall-XPS-9320.yaml` — and
a test asserts the committed file is byte-for-byte what the command produces, so
editing it in qpwgraph's GUI fails the build. It is the v1 layout's patchbay:
a rig of channels (`up`, the web UI) never loads it and brings its own,
generated at start from the rig and the machine file. Regenerate instead:

```bash
sushi-rig patchbay generate config/retired/v1/src/guitar_vocal.yaml -o Patchbay/rig.qpwgraph
```

A role with one port feeding a stereo bus is an error unless the role *declares*
it means to feed both halves:

```yaml
roles:
  guitar-in:
    ports: ["Audient iD14:capture_AUX0"]
    mono_to_stereo: true
    monitor-out: ["Audient iD14:playback_FL", "Audient iD14:playback_FR"]
```

That is stated rather than inferred from the port count because the saved
patchbay shows both wirings: the dead `Pro` profile duplicates one input across a
bus, and the live `Multichannel` profile wires one input per channel. It is also
what centres a mono guitar — one port into both halves of the bus. Without it
the guitar came out of the left speaker only.
