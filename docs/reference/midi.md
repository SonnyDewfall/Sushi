# MIDI: pedals and controllers

How a pedal or pad controller is described, what a rig can map to it, and which
half of that Sushi does and which the agent does. For what it is like to play
with, see [Playing live](../guide/playing-live.md#pedals).

## The map

A rig can carry its MIDI map (#34). The machine file describes the
controller, since pedals vary by machine and venue, and the rig names its
controls:

```yaml
# machines/<hostname>.yaml
controllers:
  mpd218:                        # no type: each control is what it sends
    port: "MPD218:MPD218 Port A"
    channel: all                 # or 0 to 15, as Sushi counts it
    controls:
      knob1: {cc: 3}
      knob2: {cc: 9}
      knob3: {cc: 12}
      pad1: {note: 36}
  fbv:                           # a device with a model (#191): see below
    type: pedal
    port: "FBV Express Mk II:FBV Express Mk II MIDI 1"
    channel: 0
    controls:
      a: {cc: 20, kind: switch, behaviour: single}
      b: {cc: 21, kind: switch, behaviour: single}
      c: {cc: 22, kind: switch, behaviour: single, job: next}       # Next, on every rig (#224)
      d: {cc: 23, kind: switch, behaviour: single, job: mute-all}   # Mute all, on every rig
      pedal: {cc: 7, kind: expression, range: [20, 127]}   # Vol mode
      wah: {cc: 11, kind: expression, range: [20, 127]}     # Wah mode, by the toe switch
      toe: {cc: 43, kind: switch, behaviour: latching}

# config/rigs/<name>.yaml, on the MPD218
midi:
  controller: mpd218
  controls:
  - {control: knob1, blend: [clean, lead]}        # one pedal fades clean out as lead comes in: the agent's
#   {control: knob1, blend: [clean, lead], fades: {clean: [0, 60], lead: [30, 100]}}   # where each fades (#222)
  - {control: knob2, parameter: lead/hall/Mix}     # a sweep, 0 to 1 normalised, or range: [a, b]
  - {control: knob3, mute: lead}                   # a whole channel, native
  - {control: pad1, bypass: lead/drive}            # one plugin: the agent's, Sushi has no CC-to-bypass; a CC here is a switch

# config/rigs/<name>.yaml, on the FBV
midi:
  controller: fbv
  controls:
  - {control: a, bypass: lead/drive}               # A turns the drive on and off
  - {control: b, mute: vocal}                      # B turns the vocal channel on and off
  - {control: pedal, volume: lead}                 # the pedal is lead's volume: silent at the heel, its level at the toe
```

Parameter and volume compile into Sushi's own `cc_mappings` and run in the
engine with no Python in the path, once the pedal is linked to Sushi's MIDI
input ([below](#linking-the-pedals-to-sushi-210)). A blend is an equal-power
crossfade the agent draws (#267, [below](#a-pedal-blending-two-channels-267)),
each channel's own level being its loudest. Every blend, bypass, every mute
([a mute](#a-mute-is-the-channels-send-bypassed-210)),
a volume pedal's silence at the heel, the switches' jobs (Next and Mute all) and
rig switching by Program Change go through the agent,
which reads them from the compiled config's `_midi_agent` (the jobs from the
machine file) and opens the controller's port itself while the rig is up
(`sushi-rig agent`, with the `midi` extra; see
[the agent](agent.md#what-it-needs-and-what-it-refuses)): so they work only with
the agent running. To switch rigs by Program Change, add `programs: rigs` to
`midi:`; program 0 is the first rig in `config/rigs/` by file name, and every
rig you switch to needs it too for the next switch to work. A pedal's channel
volume (a blend's or a `volume`) is a pedal position, so SAVE does not write it
back as the level. A rig with a map refuses to compile to a config without its
controller, since a rig running without its pedals would be the silent failure.

Sushi maps a CC by its number and channel on its MIDI input, not by which
device sent it. Two controllers patched into Sushi must not send the same CC on
overlapping channels, or one's knob moves the other's mapping. The agent reads
each controller's port on its own and has no such clash.

## The device model (#191)

A controller with a `type` (today only `pedal`) describes each of its controls,
and a rig's map is checked against that description when it compiles. A
controller without one (the MPD218's entry) is read as it always was.

| Key | On | What |
|---|---|---|
| `kind` | every control | `switch` (a footswitch) or `expression` (a pedal that sweeps) |
| `behaviour` | a switch | `momentary`: 64 or more when pressed and less when let go. `single`: one message a press, whatever its value. `latching`: its value alternates on each press |
| `range` | an expression pedal | `[heel, toe]`, what it sends at either end, whole numbers 0 to 127; `[0, 127]` if left out. Informational, but for the heel: see [the volume](#a-pedal-on-a-channels-volume) |
| `job` | a switch | `next` (`next-rig` is the same, by its old name), `mute-all` or `keep` (#225), and `previous-rig` from an older file: the device's own job, on every rig, whatever the rig's map says ([below](#c-is-next-and-d-is-mute-all-224)) |

What a control may be given in a rig's `midi:`:

| Control | May take |
|---|---|
| a switch | `bypass: channel/plugin` (an effect on or off), `mute: channel` (a channel on or off) |
| an expression pedal | `volume: channel`, `parameter: channel/plugin/parameter`, `blend: [channel, channel]` |
| a switch with a `job` | nothing: **a job beats a rig's map** (#266). The map's line on it is not used, with a warning, and the job goes on |
| an untyped CC (the MPD218's knob) | any of them |
| an untyped note (a pad) | `bypass`, `mute` |

A parameter is everything after the plugin, as Sushi names it, a slash and all:
`parameter: board/delay/Dry/Wet level` is SWH lcrDelay's mix. A bypass is
`channel/plugin` exactly.

A rig map that names a control the device does not have, gives a switch a
volume or a parameter, or gives the pedal a bypass or a mute, is refused when it
compiles (`up`, a switch, the new-rig screen), naming the control and what it
can take. So is a line that names a channel or a plugin the rig does not have,
the master's volume, a control bound twice, or a second driver of a channel's
volume (`rigfile.map_problems`). All of that is checked where the map is
compiled against its controller (`compile_midi`), not when the file is read
(#266), because only the machine file says which lines a switch's job wins
over. A line on a switch with a job is never refused, whatever it names, so an
older rig file still loads and plays: the line is left out of the compile, with
a warning ([below](#c-is-next-and-d-is-mute-all-224)).

**A footswitch's press depends on how it sends.** Read as "on at 64 and
above", a switch that sends 127 when pressed and 0 when let go would be on only
while held. So:

- **momentary**: a press is the rise, a value of 64 or more after one below 64.
  A value resent while the switch is held is not a second press.
- **single**: every message is a press, whatever its value (FBV Control's
  "Single", which sends one message a press). FBV Control's names are what it
  calls them, not what comes out: on the FBV Express MkII its "Momentary" sent
  CC *n* = 0 on a press and CC 0 = 0 on release, which is `single` here.
- **latching**: the switch is followed. Its effect is on at 64 and above and
  bypassed below, acting only when the value crosses 64; its channel is
  muted at 64 and above, by the agent, the same way; a job (a step, or Mute
  all's toggle) goes on each crossing (FBV Control's "Toggle", which
  alternates 127 and 0).

A momentary or single press toggles its effect's bypass or its channel's mute,
or does its job: steps the rig, or toggles Mute all. A press within 40 ms of the last one accepted on the same
switch is a bounce or a resend, and does nothing, and so is a momentary
switch's rise within 40 ms of its release (a release that bounces). A switch described as the
wrong one misbehaves in a way that says which it is: a Toggle switch read as
momentary acts on every other press, and a Single switch read as momentary acts
once and then not again until a release that never comes, unless it sends 0.

### A mute is the channel's send bypassed (#210)

`mute: <channel>` bypasses the channel's send (`<channel>_send`, the last
plugin of every channel, which copies it into the master's return). So the
master, which is what the monitors hear, has nothing of the channel, and the
channel's own output, its stem, still plays.

It used to set the track's `mute` parameter, natively in `cc_mappings` for a
latching switch and through the agent for a press. Sushi 1.3.0 applies a
track's gain, pan and mute after the track's plugins (`track.cpp`), so after
the send: only the stem went silent. On the laptop (2026-11-23) the live log
showed C (cc 22) toggling the octave channel's `mute` 0, 1, 0, 1 and nothing was heard
to change. The compiler had said so all along for a strip
(`rigfile._strip_problems`: "acts after its send").

Why the send's bypass, of the three ways Sushi 1.3.0 could do it:

- **The send bypassed**: no new processor, every channel already has one, and
  a volume pedal on the same channel drives the send's `gain`, which a bypass
  leaves where it is, so the two never fight. Sushi has no CC-to-bypass
  mapping, so every mute is the agent's now (a press toggles it, a latching
  switch or an untyped CC follows its value, muted at 64 and above), and works
  only with the agent running.
- A gain processor of the compiler's before each send: it would be heard, but
  it is a processor in every chain that the save, the live switch and the page
  would each have to know is the compiler's, as the copies to
  stereo are.
- The master's return: it is the sum of every channel, so it cannot mute one.

(D, on the delay's bypass, toggled the delay and was heard: a plugin's bypass
was never the problem.)

**A bypassed send sends nothing, on a running Sushi; an offline render cannot
show it.** `tests/test_send_return.py` holds both, on Sushi 1.3.0 (the release
AppImage CI uses, run by hand here first, 2026-11-23):

- Running (the dummy frontend, which processes on its own thread): a sine
  played into a channel's send, the master's return recorded by Sushi's own
  `wav_writer`, and the send's bypass set and cleared over gRPC by
  `live.set_live_bypass`, the call the agent's mute makes. The master is the
  channel exactly, then nothing at all while the bypass holds, then the
  channel exactly again; the channel's own output plays throughout.
- Offline (`-o`, how `verify`, `nulltest` and the render tests run): a send
  bypassed in `initial_state` goes on sending at full level for the whole
  render. Not the send: `SendPlugin::set_bypassed` posts a bypass event and
  applies it only when the audio thread receives it (send_plugin.cpp), and
  the offline frontend's blocking loop delivers only the config's own
  `events` (offline_frontend.cpp). An LV2 plugin sets its bypass directly,
  which is why a bypassed plugin renders as bypassed. CI found this on
  8a798de: the first version of the test asked a render to show the mute.

So an offline render of a config with a send bypassed in it hears that
channel; a running rig does not.

**A panned channel has two sends** (#141, [the rig
file](rig-file.md#pan-and-mute-141)), `<channel>_send` and `<channel>_send_r`,
and its mute bypasses both, or neither. The agent looks the sends up on the
running rig as it acts, so a channel panned live is muted whole: one with one
send is the one bypass it always was, logged `op: "bypass"`, and one with two
is logged `op: "mute"`.

The page has no mute of its own to fix: a channel's volume at **-∞** is the
send's gain at its floor, which is heard, and the volume of a channel a pedal
drives is not movable from the page.

## C is Next and D is Mute all (#224)

A switch with a `job` in the machine file does it on every rig, including a
rig with no `midi:` at all. **A job beats a rig's map** (#266): whatever a rig
file says of that switch, the switch does its job, and only the machine file
changes or removes it. On the FBV, C is Next and D is Mute all
(`machines/example.yaml`); A and B have no job, and are a rig's to assign.

**Next** (`job: next`, or `next-rig` by its old name) steps on to the next rig,
or, while a setlist plays, to its next song.

- **The order** is `config/rigs/*.yaml` by file name, as Program Change counts
  (`GET /midi` lists it as `rigs`), chosen in one place, the agent's
  `_next_order`, while no setlist plays.
- **With a setlist playing** ([the setlist file](setlist-file.md), [the
  agent](agent.md#setlists-224)) C steps to its next song instead: a switch to
  that song's rig by the same path, the state file naming the song with the
  rig, and round from the last song to the first. A song whose rig is gone is
  skipped; with every song's rig gone the press is refused and said, naming
  them. A song on the rig already up moves the song and switches nothing, so
  nothing stops. The same rig twice in a row is two songs: C goes on to the
  second. It is decided under the agent's lifecycle lock from the state file
  as it is then (`Agent._song_change`, which the page's Next calls too), and
  refused, not queued, as any step is. An older machine file's `previous-rig`
  steps back through the songs while one plays, stopping at the first, as the
  page's Back does; Back has no pedal job of its own. `/health`'s
  `rig.setlist.next` says where C goes.
- **From the last rig it goes round to the first**, as a set does. A rig alone
  in the order has nowhere else to go, and a press there is refused, in
  `/health` (`agent.midi.last_error`, and `last` says so) and on the agent's
  stderr. A `previous-rig` switch (an older machine file's A) steps back and
  stops at the first rig, refused past it, as it always did.
- **It counts only from a rig of `config/rigs/`.** A rig running from any other
  file (a v1 config an older `up` started, or a retired rig.yaml) is not in the order,
  even where a file of `config/rigs/` has the same name, and a step from it is
  refused and said the same way.
- **It switches by `POST /rig/switch`'s path**: live where it can be, otherwise a
  restart, about five seconds of silence. The log entry is `op: "rig"`,
  `source: "midi"`, with the switch's `control` (and, for a song, `setlist`
  and `song` in its `args`).
- **A press while a switch is running is refused, not queued.** That holds for
  a step or a Program Change while any rig switch, `up`, `down` or `restart` is
  running. For most of a switch the ports are closed, and a press is not heard
  at all; a press that is heard is refused and said. A guard against a double
  tap is not built (`midi_listener._press` and `Agent._midi_switch_refusal` are
  where it would go).

**Mute all** (`job: mute-all`) mutes the master out to the monitors, and a
second press unmutes it: a toggle, from what Sushi holds when it is pressed.
It is the page's Mute all too (`POST /rig/mute`, [the agent](agent.md#mute-all-224)).

- **What it mutes is the master track itself**, its own `mute`, which Sushi
  applies after the master's plugins: exactly what the monitors get. Each
  channel's stem is its own track's output, upstream of the master, so takes
  keep recording every channel (the take's `master.wav`, what reached the
  monitors, is silent while muted, as the monitors are). Measured on a running
  Sushi 1.3.0: the master to digital silence, both stems at their level
  (`tool/spikes/master_mute/`).
- **A channel muted on its own stays muted when Mute all is released.** A
  channel's mute is its send bypassed
  ([above](#a-mute-is-the-channels-send-bypassed-210)), a switch of its own,
  which Mute all never touches.
- **It holds across a rig switch and a restart**, kept in the state file
  (`muted`). A live switch never sets the master's mute; a switch by restart,
  and a restart, start the next Sushi with it already set (`up --muted`), so a
  muted rig never comes back loud.
- **It is not an Undo step**: D, or the desk's **Mute** key, is the way back.
  Nor is it held in Play: being stuck silent is worse than a stray tap.
- A press while a lifecycle command or a switch runs is refused and said, as
  a step is.

**Keep that** (`job: keep`, #225) saves what the recorder holds of the last
minute or so as a take, as the page's `POST /record/keep` does ([the
agent](agent.md#keep-that-225)): named like any take, `<rig>-<date>-take-<nn>`,
and a take recording meanwhile carries on. No machine file gives a switch this
job; its owner chooses which, and the buffer is off until the machine file's
`recorder: keep` turns it on ([the machine file](machine-file.md#the-recorder-225)).
While it is off a press is refused and said, in `/health`'s
`agent.midi.last_error`, as any refused press is. A keep is logged as `op:
"record"`, `action: "keep"`, with the switch as `by`. The keep is written as a
task of its own, so a press of another switch meanwhile is not held up by it;
what it did is said in `agent.midi.last` once it is written (about a third of a
second for eight columns of 120 s on a development machine; **not timed on the
rig**). **Not pressed on a real FBV.**

**A rig's map cannot take C or D** (#266). From the owner's test on the real
FBV (29 Nov): C and D worked, apart from on a rig whose own map had already
assigned them, where #224 had let the map win and the job was lost. Now the job
always wins:

- **`POST /rig/midi/assign` refuses** a switch with a job, 409 `job`, saying
  the job is the machine file's ([the agent](agent.md#assigning-a-pedal)). The
  page shows such a switch disabled in its selects ("C · Next", the reason in
  the option's title).
- **A rig file that already has a line on C or D** still compiles and plays.
  The line is left out of the compile (`rigfile.ignored_controls`): nothing of
  it reaches Sushi or the agent's bindings, and `up` warns, naming the rig, the
  control, its job and the line: "electric-clean: C is Next on every rig (its
  job in the machine file), so this rig's `{control: c, bypass: lead/drive}` is
  not used: …". The compiled config keeps the warnings in `_meta.midi_ignored`.
  A config compiled before #266 may still bind the switch; the listener drops
  that binding and keeps the job (`midi_listener.plan_for`).
- **Whatever such a line names is not checked**: a plugin or a channel the rig
  no longer has, the master's volume, a second driver of a volume, C twice.
  It never stops the rig loading, playing, switching or reloading, and it is
  no pedal anywhere else: it drives no channel's volume (the page does not say
  "driven by C", a save writes the channel's level, and a real pedal on that
  volume is assigned), and removing or loading a channel it names is not
  refused for it (`rigfile.map_jobs` gives these the machine file's job
  switches).
- **The Pedals tab says "Old line"** under that switch's row, on a line of its own so
  that it is not read as the job not being used, the line in its title, with
  a one-tap **Drop** that takes the line out of the file: `POST
  /rig/midi/assign` with `none`, which is never refused for a job (and takes
  out each of the control's lines), so it is one Undo step, and held in
  Play as every pedal edit is. `GET /midi`'s `ignored` lists the lines,
  even when what they name is gone.
- **To give C or D to a rig**, change its job in the machine file: give it
  another job, or none (take the `job:` key out). That is the one place a job
  is changed.

**An older machine file** (A `previous-rig`, B `next-rig`) still loads and does
what it says: A steps back, B steps on (round from the last rig, now that
`next-rig` is `next`), and C and D are free. Its A and B win over a rig's map
too (#266), as any switch with a job does: there, a rig's line on A or B is the
one not used. Nothing is moved onto C and D by itself; give them `job: next`
and `job: mute-all` and take A's and B's away, as `machines/example.yaml` does.

The agent listens to every controller with a job on its port, on every rig it
runs. A rig whose map is on another controller is two ports: the MPD218's map,
and the FBV's C and D.

**A pedal that is not plugged in is not a fault unless the rig needs it.** Each
port in `/health`'s `agent.midi.feeds` is `required` when the running rig's
`midi:` is written for that controller, whether or not its map has anything for
the agent (a map of sweeps alone still needs its pedal), and not otherwise.

- A pedal that is not plugged in, or is unplugged mid-set, leaves its listener
  open and waiting, subscribed to ALSA's announcements. It is picked up as soon
  as it is plugged in again, with no `up`, restart or switch.
- Not required, and not plugged in: the port is `absent`, "not connected", and
  `agent.midi` is not `failed`. With no pedal connected at all it is `absent`.
  So the laptop without its FBV shows no Pedals problem.
- Required, and not plugged in: the port is `waiting`, and `agent.midi` is
  `failed`, saying which pedal the rig is waiting for, until it is plugged in.
- No alsa-midi, or no ALSA sequencer (`/dev/snd/seq`), is the same: `absent`
  for a pedal no rig map needs, and a fault for one it does. The listener ends
  there, since there is nothing to wait on; the next `up` or restart looks
  again.
- Any other port that will not open, or will not read, is `failed`, naming it,
  while the other ports still serve.

## A pedal on a channel's volume

`volume: <channel>` is one mapping on the channel's send, parameter `gain`, the
same gain a channel's `level` sets, and a job for the agent:

- **Toe**: the channel's own `level` from the rig file, as compiled. Never above
  it.
- **The sweep starts 40 dB below the level.** Sushi's mapping is linear in the
  send's normalised gain, which is linear in dB over -120 to +24 dB, so a sweep
  from -120 put half the travel at -60 dB and left only its last third audible.
  From 40 dB down, half way is about -20 dB below the level and three quarters
  about -10 dB.
- **Heel: silent, by the agent.** At or below the pedal's heel (the first of its
  `range`, 0 without one) the agent sets the send to silence, on the port it
  already reads. Refused because the agent is busy (a lifecycle command, a
  rig file edit such as a pedal's assignment), it waits until the agent is
  free and goes again from where the pedal is then; a `down` or a switch ends
  the wait. Above the heel it leaves the send to Sushi's mapping. If the
  pedal leaves the heel while the agent is still silencing it, the agent finishes
  on the value Sushi's mapping gives for where the pedal is, so the two do not
  fight; and the first message above the heel after the agent silenced it has
  the agent set Sushi's value once more, in case its silence landed after
  Sushi had followed that rise. **With the agent not running, the heel is 40 dB down, not silent.**
- **The pedal's `range` is informational, but for the heel.** Sushi scales its
  own 0 to 127 whatever the range says. A mapping scaled to a range would need
  Sushi to clamp a value outside it, and Sushi 1.3.0 does not. Read in its
  source (2026-12-27): a CC's value goes to the parameter as
  `min_range + (max_range - min_range) * value / 127`, and nothing on the way
  clamps it (`midi_dispatcher.cpp`, `make_param_change_event`;
  `InternalPlugin::_handle_parameter_event` and `ParameterValue::set`). Only
  gRPC's `set_parameter_value` clamps, to 0 to 1 (`parameter_controller.cpp:214`).
  So a mapping stretched to make 20 to 120 the pedal's whole sweep would take
  the send past its range at both ends. The compiler's floor is 0, the
  send's silence, however low the level. A pedal whose toe stops short of 127 stops
  short of the level, never above it: a toe at 120 is about 2 dB short.
- **On the master: refused.** The master ends in its limiter, and its own gain
  comes after that and stops at 0 dB (#172, #137). A pedal riding it would be a
  second master volume beside the page's capped one. A pedal on a parameter of
  a plugin in the master's chain is allowed, as any effect's parameter is; the
  limiter cannot be named.
- **One driver per channel.** A channel's volume driven by both a blend and a
  `volume`, or by two controls, is refused.

**The top is the rig file's level, as the rig was compiled.** The page shows a
pedalled channel's volume as **driven by** the control and does not let it be
moved, as for a blend. If the level is changed some other way while the rig
runs, through `POST /live/parameter` on the send's `gain`, the next movement of
the pedal puts it back on the pedal's scale, whose top is still the compiled
level. SAVE does not write the pedal's position into the file. To change the top,
change `level:` in the rig file and bring the rig up again, or switch to it.

**On a panned channel (#141)** the pedal drives both sends, each side from
40 dB below its own level to that level, so the pan holds through the sweep:
two mappings, one a side, and the agent's heel silences both. A channel panned
hard over has a side that is silent at any position, and only the side it is
on is mapped. The pan, like the top, is the rig file's: the agent refuses a
pan or a level set live on a channel a pedal drives (`409`, code `pedal`), so
**set `pan:` on the channel in the rig file** and bring the rig up again, or
switch to it. The compiled snap carries the right side's ends as `"right":
{"low", "high"}`; a channel at the centre compiles as before.

## A pedal blending two channels (#267)

`blend: [heel channel, toe channel]` fades one channel out as the other comes
in, on one pedal. It is an **equal-power crossfade**, with x the pedal's
position in its travel, 0 at the heel and 1 at the toe: (CC − heel) / (toe −
heel), the heel and toe being the pedal's `range` in the machine file
(`[0, 127]` if left out, and for an untyped control, so CC/127), as for
[a volume's heel](#a-pedal-on-a-channels-volume). A value below the heel is
the heel end: the owner's FBV is `range: [20, 127]` and its heel comes to
rest at 8 to 13, where the toe channel is silent (with the full 0 to 127 it
would be 12 to 20 dB down there, and heard).

- the heel channel (the first) is at its `level` + 20·log10(cos(x·π/2));
- the toe channel (the second) is at its `level` + 20·log10(sin(x·π/2));
- both are 3 dB down at the middle, so the two together keep their loudness
  through the sweep;
- each is silent at its far end: its send's gain at the send's minimum (0.0,
  -120 dB), as the volume pedal's heel silences it. A blend never touches the
  send's bypass, which is a mute's, so a mute and a blend on one channel do not
  fight.

| CC, a pedal of `range: [0, 127]` | 0 | 16 | 32 | 48 | 64 | 80 | 96 | 112 | 126 | 127 |
|---|---|---|---|---|---|---|---|---|---|---|
| heel channel, dB below its level | 0 | 0.2 | 0.7 | 1.6 | 3.1 | 5.2 | 8.5 | 14.7 | 38.2 | silent |
| toe channel, dB below its level | silent | 14.1 | 8.3 | 5.0 | 3.0 | 1.6 | 0.7 | 0.2 | 0 | 0 |
| before #267, heel channel at 0 dB | 0 | 15.1 | 30.2 | 45.4 | 60.5 | 75.6 | 90.7 | 105.8 | 119.1 | 120 |

The last row is why: a blend was two Sushi `cc_mappings` on the sends' gain,
each a straight line in the send's normalised domain, which is linear in dB
from -120 to +24, so the channel fading out was 60 dB down, silence in
practice, half way down the pedal. The owner heard it on 29 November: "the
midpoint on the pedal still has the quieter channel muted". A cc_mapping cannot
draw a curve, so **the agent serves blends**: `compile_midi` writes the blend
into `_midi_agent` and no longer as cc_mappings,

```json
{"control": "pedal", "cc": 7, "channel": 0, "blend": ["clean", "lead"],
 "sends": ["clean_send", "lead_send"], "levels": [0.833333, 0.791667],
 "curve": "equal-power", "heel": 20, "toe": 127}
```

with each channel's level as its send's normalised gain, and the curve's ends
(the pedal's travel), and, where either channel's cuffs are not the whole
travel, `"fades": [[0, 60], [30, 100]]`, the heel channel's first
([below](#where-each-channel-fades-the-cuffs-222)).
A panned channel (#141) is blended a side at a time: its `levels` entry is
its left side's gain, and `"right_sends"` and `"right_levels"` give its right
send and that side's gain, `null` in both for a channel of the pair at the
centre, written only when one of the two is panned. Each CC sets the left
sends and then the right, on the same curve, so the pan holds through the
blend. A live pan or level on a blended channel is refused, as a volume's is
(above): its pan is the rig file's.
The curve, its ends and its cuffs are set in one place (`midi_listener.BLEND_CURVE`,
`BLEND_HEEL`, `BLEND_TOE`, `BLEND_FADES`, `blend_db`, `blend_gains`).

- **Each CC sets both sends' `gain`**, over the agent's Sushi connection, the
  heel channel's send first and then the toe channel's, always in that order.
  Where the connection can (`Live.set_parameters`), both sets are sent back to
  back and then each is confirmed, not one confirmation apart.
- **A burst is coalesced.** One task a pedal sets what the pedal's latest value
  says; values that arrive while it is setting are not queued: when Sushi has
  answered it sets the latest, once, and the values between are never sent.
- **The connection is kept a second** (`MIDI_PEDAL_LINGER`) after the pedal's
  last value, for the next, so a pedal moved slowly does not pay a new
  connection for every value; then it is closed.
- **Busy**: refused while a lifecycle command or a rig file edit holds the
  agent, it waits and sets where the pedal is once the agent is free, as the
  volume's heel does. Not in the live log: a pedal's position is not a change
  to undo or to save, and SAVE never writes a blended channel's gain as its
  `level`.
- **Assigned from the page it plays at once**: a blend is the agent's bindings
  alone, so an assignment, a Swap and their Undo are live with no restart and
  ask nothing of Sushi's mappings.
- **Without the agent, a blend does nothing.** The pedal moves no send, as a
  mute or a bypass does nothing without the agent: both channels play at
  their levels. Run the rig through the agent (`sushi-rig agent`, which `up`
  asks) to have it.
- **A blended channel's `level:` moved in the file**, or the pedal's
  `range:` in the machine file, plays when the rig restarts, as a volume's
  range does: `GET /midi`'s `behind` says `ranges`
  and `restart`, and the message line says **Ranges changed**, how to
  restart in its title.
- **Upgrading: restart the agent too.** An agent from before this change
  does not know the `blend` binding: it refuses the compiled config's whole
  `_midi_agent`, and every pedal of the rig (its switches, its jobs, its
  volume's heel) is off until an agent that knows it is started.
- **A rig brought up before this change** still has its blend in Sushi's
  `cc_mappings`, and nothing of it in `_midi_agent`. It keeps playing as it
  was, the old straight line, alone: the listener serves no blend for it and
  the pedal stays linked to Sushi for it. `GET /midi`'s `behind` says `curve:
  true` (with `midi` and `restart`, and only for that exact shape: one CC
  falling on one blended send and rising on the other), and the message line
  says **New blend curve**, how to restart in its title. A restart, any switch into the rig,
  or any assignment from the page that Sushi takes live (which takes the old
  mappings off with it, [below](#assigning-from-the-page-192)) moves it onto
  the curve.

Measured against the old mapping: [tool/spikes/blend_curve/](../../tool/spikes/blend_curve/README.md).
Not yet heard on the rig.

### Where each channel fades: the cuffs (#222)

Each channel of a blend fades over its own span of the pedal's travel, its
two **cuffs**, in whole percent: 0 the pedal's heel (its typed `range`'s
first value), 100 its toe. With y running from 0 at a channel's first cuff
to 1 at its second:

- the heel channel is at its level up to its first cuff, at its level +
  20·log10(cos(y·π/2)) between, and silent from its second;
- the toe channel is silent up to its first cuff, at its level +
  20·log10(sin(y·π/2)) between, and at its level from its second.

```yaml
- {control: pedal, blend: [clean, lead], fades: {clean: [0, 60], lead: [30, 100]}}
```

`fades:` is keyed by channel. **Swap** turns the blend round and mirrors
each channel's span, `[100 - to, 100 - from]`, so the crossfade is the mirror
image of what it was: a channel fading out over the first 40% at the heel
fades in over the last 40% at the toe, and a gap stays a gap (the swapped
blend at x is the original at 100 - x). Each channel's cuffs are its own: the two spans
may overlap (both heard between the toe channel's first cuff and the heel
channel's second: above, 30% to 60%) or leave a gap where neither plays. A
channel not in `fades:` fades over the whole travel, `[0, 100]`, and both at
`[0, 100]` is the even crossfade above, exactly: such a blend is written with
no `fades:`, and compiles with no `fades` in its binding, so a file or a
compiled config from before the cuffs is as it was. Equal spans meet 3 dB
down each at their middle.

Refused when the file is read, naming the line: `fades:` on anything but a
blend, a channel not one of the blend's two, or a span that is not two whole
numbers from 0 to 100, the first below the second.

- **Set from the page, it plays at once**: `POST /rig/midi/assign` with the
  blend and `fades` ([assigning](#assigning-from-the-page-192)), the agent's
  bindings alone, live with no restart, held in Play, one Undo step, the
  file written in place with its comments. The desk sets them by dragging
  each blended channel's cuffs beside its fader in the mix ([the
  guide](../guide/playing-live.md#assign-a-pedal)). A request
  naming one channel's fades leaves the other's as they were.
- **A pedal at rest plays the new curve at once**: a change of a blend's
  curve on the same control and the same two sends (its cuffs moved, a Swap,
  Even), set from the page, has the agent set both sends again at the
  pedal's last value, through the pedal's own task (heel channel first,
  each read back until Sushi holds it), without the pedal moving. A pedal
  not heard since the rig came up sends nothing until it moves.
- **Edited in the file by hand**, they play when the rig restarts: `GET
  /midi`'s `behind` says `ranges` and `restart`, and the message line says **Ranges
  changed**, how to restart in its title, as for a blended channel's `level:`
  (`agent.BLEND_SCALE`).
- Set from the page only by dragging or the arrow keys; setting a cuff from where the pedal is
  now is not there.
- **Upgrading**: an agent from before this change refuses a binding with
  `fades` (and with it the config's whole `_midi_agent`, as for the blend
  itself, [above](#a-pedal-blending-two-channels-267)); restart the agent.
  Not yet heard on the rig: the curve, and a pedal at rest set again, are
  tested against the fake Sushi only.

## What the page uses (#192)

`GET /midi` is what the desk's pedal assignments and Pedals tab read. It changes nothing.

```bash
curl localhost:8029/midi
```

```json
{"ok": true, "machine": "sonny-dewfall-XPS-9320.yaml", "machine_problem": null,
 "controllers": [{"name": "fbv", "type": "pedal", "port": "FBV Express Mk II:FBV Express Mk II MIDI 1", "channel": 0,
   "controls": [
     {"name": "a", "sends": {"cc": 20}, "kind": "switch", "behaviour": "momentary", "range": null, "job": null, "takes": ["bypass", "mute"]},
     {"name": "c", "sends": {"cc": 22}, "kind": "switch", "behaviour": "momentary", "range": null, "job": "next", "takes": []},
     {"name": "pedal", "sends": {"cc": 7}, "kind": "expression", "behaviour": null, "range": [0, 127], "job": null,
      "takes": ["volume", "parameter", "blend"]}]}],
 "targets": {"bypass": "channel/plugin", "mute": "a channel name", "volume": "a channel name, not the master", "...": "..."},
 "rig": "electric-clean", "rig_problem": null,
 "assignments": {"controller": "fbv", "port": 0, "programs": null,
   "controls": [{"control": "c", "bypass": "lead/drive"}, {"control": "pedal", "volume": "lead"}]},
 "ignored": [{"control": "c", "job": "next", "line": {"control": "c", "bypass": "lead/drive"},
   "said": "{control: c, bypass: lead/drive}",
   "warning": "electric-clean: C is Next on every rig (its job in the machine file), so this rig's `{control: c, bypass: lead/drive}` is not used: ..."}],
 "rigs": ["accustomed", "clean", "..."], "listening": "listening",
 "behind": {"midi": false, "agent": false, "restart": false}}
```

- `controllers` lists every controller in the machine file the running rig was
  compiled against, or this host's file when no rig is up. A control's `job`
  is what it does on every rig (#224); a switch with one `takes` nothing
  (#266).
- `ignored` is each line of the running rig file's `midi:` on a switch with a
  job (#266), `{control, job, line, said, warning}`: not used, since the job
  wins, with the line in YAML's flow style (`said`) and the warning `up` gives.
  It is read from the rig file, since that is what Drop changes; the Pedals tab
  shows each as "Old line". `[]` when there are none. It replaces #224's `jobs_lost`: a job
  is never lost now.
- `assignments` is the running rig file's `midi:`, as the file says it, or
  null when it has none.
- `rigs` is the order Next steps through.
- `listening` is `/health`'s `agent.midi.state`.
- `behind` says whether the running rig's mappings are behind its file
  (#210, [above](#assigning-from-the-page-192)).
- A machine file that will not read is `machine_problem`, with no controllers.

## Assigning from the page (#192)

The desk assigns a device's controls to targets on the running rig, from a
unit's pedal key and a channel's panel (see
[Playing live](../guide/playing-live.md#assign-a-pedal)), through
`POST /rig/midi/assign` ([the agent](agent.md#assigning-a-pedal)). It writes
the rig file's `midi:` as you would by hand, keeping the file's comments,
compiled and refused as above, so a page cannot write a map a compile would
refuse:

- a control takes only what its kind may (`takes`); a switch with a job takes
  nothing, and assigning it is refused (`job`, #266), while taking it off
  (`none`, the page's Drop) is allowed, to drop a stale line;
- a target holds one control of a binding, and a control does one thing on a
  rig: assigning one in use moves it, after the page asks;
- the map's `controller` is filled in on the first assignment when the
  machine file describes one device with a type; with several, the page asks
  which;
- the last control taken off takes the map out with it, unless it has
  `programs`.

A footswitch on a bypass or a mute is the agent's, and plays at once, when
what it switches is on the running rig: the running listeners take the edited
file's bindings without stopping, so a press on its way or a heel's silencing
goes on as it was. One whose effect or channel is in the file but not on the
rig as it runs (a channel added to the file and not yet restarted, a plugin
taken out live and not saved) plays after a restart, as an edit of the file by
hand would; the page offers it.

What Sushi maps (a sweep, a volume) is tried live (#210): elkpy's
`MidiController.connect_cc_to_parameter` and `disconnect_cc` take the running
Sushi's mappings to the edited file's, and Sushi's own list of them
(`get_all_cc_input_connections`) is read back, each mapping with its ranges and
mode (the ranges compared within 1e-6: the API carries them as 32-bit floats),
so a change of ranges alone (a volume whose channel's `level:` moved) is a
change Sushi is seen to make, and a mapping Sushi holds
with other ranges is not the one asked for. Taken, the answer is `how:
"live"` and the running config records the new `midi` section. Refused, not
confirmed, or not in the list read back, what was done is undone, the call in
flight when it failed included (a connect Sushi may have made before it
refused or timed out is disconnected), and the answer is the restart it always
was, `why` saying `midi_live` and what Sushi said. Sushi's list is then read
once more: if it is not the running config's, or a call timed out (and may
still land), or the list cannot be read, the running config is marked
(`_midi_unconfirmed`, with why), `GET /midi`'s `behind` says `unconfirmed`
and offers the restart, and the next switch restarts (`midi_unconfirmed`)
rather than trust a config that may not say what Sushi maps. Not
tried where the mapping is on a MIDI input Sushi did not open at its start, or
names a processor the running rig does not have. **Shown on a real Sushi
1.3.0** (its dummy frontend, `tests/test_cc_siblings_sushi.py`): it honours
these calls on a running rig. A connect and a disconnect each change what
`GetAllCCInputConnections` lists, and the agent's live change is answered
live, with Sushi's list then exactly what the change leaves. A mapping
connected live is the same route in Sushi as a config's: both go through
`MidiDispatcher::connect_cc_to_parameter` (`json_configurator.cpp:428`,
`midi_controller.cpp:269`). **Not yet heard**: that a CC on the wire
then moves the parameter. Offline and on the dummy frontend Sushi has no
MIDI input, so that needs the rig ([below](#not-yet-verified-on-the-rig)).

**A disconnect takes its siblings with it (#425).** Sushi 1.3.0's
`disconnect_cc` takes off every mapping of the processor on that MIDI input,
CC and channel, whatever the parameter (`MidiDispatcher::disconnect_cc_from_parameter`,
a `remove_if` on the processor), shown on 1.3.0 by
`tests/test_cc_siblings_sushi.py`. So after its removes the agent reads
Sushi's list and connects again each mapping of the running config that stays
at a place a remove reached and that Sushi no longer lists (never a second of
one it still lists), before the adds; the read-back is then exact at each such
place: Sushi must list there what the change leaves, and nothing else. An
add's own place is read back as an add, not exactly, whether or not a remove
happened elsewhere. An entry Sushi lists at a sibling's place without a name
it could read stands for that sibling (so it is not connected beside it) only
when its processor is unnamed, or is the sibling's with its parameter
unnamed. An undo's disconnect takes siblings too, so after an undo the running config's
mappings at the places it touched are connected again where Sushi no longer
lists them, before the list is checked against the running config. A sibling
is unmapped for the two gRPC calls between, so a pedal moved in that moment
moves its parameter only once it moves again. No rig file makes siblings today:
the compiler refuses a control bound twice and two controls on one CC.

A restart is refused while the rig holds unsaved changes, and so is an
assignment that needs one, which the restart would drop: the page says
so, and the player saves (the desk's Save key) and assigns again. An
assignment that is tried live is not refused for unsaved work: if it falls
back, the restart it offers asks for the save itself.

**The file ahead of the rig.** `GET /midi`'s `behind` compares the running
config with a compile of the rig file as it is now: `{"midi": true, ...}`
when Sushi's mappings differ, `"ranges"` when they are the same mappings and
only their ranges differ (a Save that moved a channel's `level:` moves its
volume's range, and a blended channel's `level:` the blend's levels, which
are the agent's), `"agent"` when the agent's bindings do (a blend's `fades:` edited by hand
is `ranges` too, #222), `"curve"` when Sushi still plays a blend as its old straight-line
mappings (#267, [above](#a-pedal-blending-two-channels-267)),
`"unconfirmed"` (why, or null) when a live change left Sushi's mappings not
known, and `"restart": true` when only a restart brings the file's map in
(null when either cannot be read). The message line says so whenever it is
so, however the file got ahead (a hand edit, a save, an assignment that could
not be live), in a few words, **Not playing yet**, **Ranges changed** for
ranges alone, or **New blend curve** for an old blend; the whole of it, and
how to restart (Stop, then Start), is its title. The line draws no Restart
key. A Save does not apply them live.

**The running rig keeps the pedal it started with.** A compiled config with a
map records its controller (`_meta`'s `midi_controller`), and the listener
plans from that, not from the rig file as it is now: a file given a map, or
having its map taken out, for the next restart does not change which pedal
the running rig needs, or turn its C and D off. A config with nothing of a
map in it needs no pedal. One compiled before the controller was recorded
there has its rig file read, as before.

`/health`'s `agent.midi.seen` is the last message from each control, bound or
not (`{controller: {control: {count, value, ago}}}`), which the Pedals tab's
lights read: a check that the board sends what the machine file
says, not a learn.

## When the FBV arrives

The FBV Express MkII's entry in `machines/example.yaml` and
`machines/sonny-dewfall-XPS-9320.yaml` was checked with `aseqdump` on the
laptop on 2026-11-22. Out of the box the board's switches sent MMC transport
SysEx (Record, Stop, Play, Rewind) and its pedal nothing at all, so it was set
up in Line 6's FBV Control, which runs on Windows or Mac only. That setup is
`machines/fbv/sushi-rig-line-6.fbv`, to load back into FBV Control if the board
is ever reset. With it:

- A to D send CC 20 to 23 on channel 1 (0 here), on the first port. FBV
  Control's "Momentary" made each press CC *n* = 0 and each release CC 0 = 0,
  never a 127, so they are `behaviour: single`: any message on the switch's
  own CC is a press, and the release, on CC 0, is bound to nothing.
- The pedal is two, by the toe switch: CC 7 in Vol (`pedal`) and CC 11 in Wah
  (`wah`). Its heel rests at 8 to 13, never 0, and at 14 to 17 just after a
  move, so the range is `[20, 127]`, with a little margin over that, and a
  volume is silenced at 20 or below. A heel of 15 left a foot that had come
  to rest at 16 or 17 about 35 dB down, not silent (the laptop, 2026-11-23,
  #210).
- The toe switch sends CC 43, 127 on one press and 0 on the next, as it flips
  Vol and Wah: `toe`, `behaviour: latching`.

For another board, or this one set up afresh, check it the same way:

1. Plug it in by USB and list the sequencer's ports:

   ```bash
   aseqdump -l
   ```

   The board is a class-compliant USB MIDI device with one MIDI In and four MIDI
   Out ports, by Line 6's guide. Its controls send on **Out port 1**. FBV
   Control talks to the board on port 4, which is not the one to read. The
   machine file's `port` is the client name, `:`, and the first port's name,
   from the two name columns: `FBV Express Mk II:FBV Express Mk II MIDI 1` for
   this board.
2. Watch that port:

   ```bash
   aseqdump -p "FBV Express Mk II:FBV Express Mk II MIDI 1"   # or the client:port numbers aseqdump -l shows
   ```

   - Press each of A, B, C and D once, holding it a second, then twice
     quickly. Count the lines each press prints:
     - two lines a press, 127 when it goes down and 0 when it comes up, is
       `behaviour: momentary`;
     - one line a press, the same value each time, is FBV Control's Single:
       `behaviour: single`;
     - one line a press, 127 and 0 on alternate presses, is FBV Control's
       Toggle: `behaviour: latching`.

     A press that prints CC *n* and a release that prints another CC (this
     board's CC 0) is `single` too: the release is bound to nothing.
   - Note each switch's CC.
   - Sweep the pedal from heel to toe. Note its CC and the values at either
     end, and where the heel rests: that resting value, with a little margin,
     is the heel of its `range`, where the agent silences a volume.
   - Click the toe switch and sweep again: a second CC means two modes, each
     its own expression control (this board's `pedal` and `wah`). The toe
     switch's own message makes it a switch too.
   - Note the channel, which aseqdump counts from 0, as the machine file does.
3. Write what you saw into the machine file and check it with
   `sushi-rig machine check`.

Once the entry is right, `GET /health` shows `agent.midi.feeds` with the FBV
`listening`; unplug it and it goes to `absent` (or `waiting`, on a rig mapped
on it), and plugging it back in brings it back without restarting anything.

The board does not take MIDI from the host over USB (Line 6's guide), so its
LEDs show only what it sends, never the rig's state. Nothing here sends to it.

## Linking the pedals to Sushi (#210)

Sushi's mappings act only on what reaches Sushi's own MIDI input, and nothing
linked the pedal to it: the patchbay links audio alone, and the agent reads the
pedal on a sequencer client of its own. Found on the laptop (2026-11-23): Sushi
1.3.0, started with `-j` as `up` starts it, is ALSA sequencer client **`Sushi`**,
its MIDI input port 0 **`listen:in`** (port 1 `read:out` is its output). Its
client number is given at run time (129 there), so it is linked by name. A
manual `aconnect "FBV Express Mk II:0" "Sushi:0"` made the volume pedal follow,
smoothly, from -35 dB to the top.

The agent links it now, and only where Sushi maps something of the pedal
(#210's review: it linked every pedal it listened to, and a link it made
stayed after an assignment had made it wrong). Each listener it starts (the
rig coming up, a restart, a switch, a re-plan after an assignment)
subscribes Sushi's input to the pedal through alsa-midi, as `aconnect` does,
as soon as both are listed, and again when the pedal is plugged in or a
Sushi starts (from ALSA's announcements, as for a hot-plugged pedal):

- **Which pedal, which input.** The controller the running rig's map is
  written for, when the running config's `cc_mappings` are not empty (a
  volume, a sweep; a blend only in a config compiled before #267), goes to the input they name (the map's `port`, 0
  unless it says; the host opens `port + 1` inputs, `compile_midi`). No other
  controller is linked: one whose only bindings are rig steps or the agent's
  (a bypass, a mute, a heel, a blend) needs nothing of Sushi's input, and `/health`
  says why. One that sends a CC the running rig's mappings use, on an
  overlapping channel, says that too: Sushi would move that mapping from
  either device, so it must not be linked even by hand.
- **As the plan changes.** An assignment that gives the board its first
  volume or sweep links it; one that takes the last away unlinks it. A
  listener asked for no link, or for another input, takes down the links to
  Sushi that this agent made (it keeps a list: ALSA does not say who made a
  link), and only those; a re-plan that drops a pedal altogether has a port
  opened for it to do the same.
- **A link the agent did not make** (by hand, by `up --direct`, by an agent
  before this one) is never taken down, and is said as linked: `/health`
  reads ALSA's own list of the pedal's links, not the plan. One taken down by
  hand while that Sushi still runs is left down until that Sushi goes
  (whichever ALSA announces first, the link going or Sushi going), or the
  next `up`, restart or switch, which make it again, and stays down across
  the pedal's port opened again or its listener restarted by a re-plan
  (#233). An `up` or restart that changes nothing (refused, or failed
  before the rig went down) leaves it down. It is that link that stays
  down: a re-plan onto another of Sushi's inputs makes that one, and the
  hold goes with it, so a re-plan back makes the first again. A listener's
  port left reading past its listener's stop only reads and reports: it
  makes no link and takes none down. So does one its thread was still
  opening as the stop came: a port is of its listener's time, not of the
  moment it opened. The link outlives the agent: it is the
  pedal's and Sushi's, and goes when either does.
- **Which Sushi.** ALSA gives a client the lowest free number, so the next
  Sushi often has the last one's. The agent tells them apart by their
  process (ALSA's client info's `pid`, #233): its list of the links it made,
  and a link taken down by hand, are each for the Sushi they were made to,
  so a link to the next Sushi made by hand is never the agent's to take
  down. Where ALSA gives no `pid` (an older kernel or libasound), or will not
  say it at a look, the list of the agent's links goes by the number as
  before, and a link taken down by hand stays down only for the port that
  saw it go, as before #233: in doubt, the link is made again.
- **`/health`**: each of `agent.midi.feeds` has `linked_to_sushi` (what ALSA
  lists), `link_wanted` (whether the plan links it) and `link`, why: "linked
  by the agent: ...", "linked already, not by this agent ...", or "not linked
  ..." (the pedal not plugged in, no `Sushi` listed yet, a clash, nothing of
  the map is Sushi's, what ALSA refused). The agent says each change on its
  stderr. The Pedals tab's device row says **listening, not linked** while a
  pedal that is to be linked is not, with the reason as its title.
- **With the agent not running** nothing is linked by it, and nothing keeps a
  link across a restart or a replug. `sushi-rig up` with no agent to ask, and
  `up --direct`, link the rig's own pedal once, after Sushi answers, by the
  same rule (`midi_listener.link_once`, printed as `pedals` under the rig's
  summary): without it the rig's sweeps and volumes are silent, which is the
  failure #210 was. A blend, a mute, a bypass, a heel's silence and the
  switches' jobs are the agent's, and do nothing without it. Once only, since there is no agent to watch for a
  replug; the agent, started later, leaves that link alone, as not its own.

Seen on the laptop: the names, and that a link made with `aconnect` works.
**Not yet run with the agent making it**: `AlsaPort`'s link has been shown
only against a stand-in for alsa-midi.

## Synth channels: a MIDI pickup (#286)

A synth channel plays from an **instrument** in the machine file (a MIDI
pickup, [the machine file](machine-file.md#an-instrument-a-midi-pickup-286))
rather than an audio input: `input: midi`, `device: pickup`, and a chain that
starts with a synth ([the rig file](rig-file.md#synth-channels-286)). An
instrument is not a controller. Nothing it sends is bound to anything, a
rig's `midi:` map cannot name it, and the agent acts on none of it: its
notes are Sushi's, for the synths.

**Its own input on Sushi.** The compiler gives each instrument a rig plays
from a MIDI input of its own, after the pedal's: the map's `port` (0 without
a map, where a pedal assigned live goes) is the pedal's, and the first
instrument has the next (1 on every rig so far), the next instrument the one
after. The host opens one past the last. Each synth channel's track is
connected to its instrument's input once for each MIDI channel it hears
(`midi_channels`, or once on all of them), in Sushi's `midi.track_connections`:

```json
"host_config": {"samplerate": 48000, "midi_inputs": 2},
"midi": {
  "cc_mappings": [{"port": 0, "channel": 0, "cc_number": 7, "plugin_name": "pad_send", "...": "..."}],
  "track_connections": [
    {"port": 1, "channel": 0, "track": "pad", "raw_midi": false},
    {"port": 1, "channel": 1, "track": "pad", "raw_midi": false},
    {"port": 1, "channel": 4, "track": "bass", "raw_midi": false}
  ]
}
```

and the compiled config's `_meta.midi_instruments` says which input each is
on (`{"pickup": 1}`), for the agent.

**Nothing of the pickup reaches the pedal's mappings.** The TriplePlay's
volume knob sends CC 7, which is the FBV's volume pedal too, and in Hardware
Mode its buttons send Program Changes (#284). Sushi looks a CC up by the
input it came in on (`MidiDispatcher::send_midi`,
`src/engine/midi_dispatcher.cpp:628` at Sushi's 1.3.0 tag,
`_cc_routes.find(port)`), so CC 7 from the pickup on input 1 cannot move a
mapping on input 0.

**What reaches a synth: notes and performance, never a Program Change.**
Every track connection is `raw_midi: false`, a keyboard connection
(`src/engine/json_configurator.cpp:297-336`, `connect_kb_to_track`). Sushi hands such
a track note on and off, pitch bend, polyphonic and channel aftertouch, and
the mod wheel (CC 1), and nothing else (`send_midi`, lines 594-771). Every
other CC goes only to a CC mapping on its input, and a Program Change only to
a Program Change connection on its input, of which the compiler makes none
for an instrument. So the pickup's knob and buttons reach no synth. That
matters, because a synth's MIDI input is where it would take a Program
Change and load one of its own presets, changing every sound behind its
knobs, which would still show what they did (#285's review). A raw
connection would pass everything on. The cost of keyboard connections is
that the sustain pedal (CC 64) and any CC but the mod wheel do not reach a
synth either. A rig that wants one is a change to make on purpose, and
later.

**Each note keeps its MIDI channel.** The events Sushi makes for a keyboard
connection carry the channel the message came in on
(`midi_dispatcher.cpp:35-87`, `make_note_on_event` and its fellows), and the
LV2 wrapper writes that channel into the MIDI it hands the plugin
(`src/library/lv2/lv2_wrapper.cpp:832-893`,
`_convert_event_to_midi_buffer`). So one track hearing six channels hands its
synth six channels, kept apart. Whether the synth keeps each string's bend
to its own notes is the synth's business: a synth that treats every channel
as one bends every note together (#288).

**Linking it.** The agent links each instrument the running rig plays from
to its Sushi input, as it links a pedal (#210, [above](#linking-the-pedals-to-sushi-210)),
not the patchbay, which links audio alone. It finds Sushi's input by its
place among the `Sushi` client's inputs, not by name. That matters here,
because with two inputs Sushi names them `listen:in_1` and `listen:in_2`, not
`listen:in` (`src/control_frontends/alsa_midi_frontend.cpp:262-288`, inputs
first, then `read:out`). `up` with no agent links it once, as it does the
pedal (`link_once`).

**A missing pickup is a fault, and the rig plays on.** Its feed is
`required`, as the pedal the rig's map is on is: unplugged, the agent's MIDI
is failed, the pickup's feed `waiting`, and on the desk the **Pedals** lamp
is red, its hover saying the port is not connected and is waited for (the
**Pedals** tab lists pedals, never an instrument). The rig is not taken down
and its other channels play. Plugged in, it is picked up and linked, with
no restart. A rig that does not play from it does not open it. A machine file edited after `up` so that it no longer
describes the instrument is a fault too (`agent.midi.faults`, and in
`problem`): its synth channels are silent, and the pedal keeps its feed,
its link and its bindings.

**Run offline (2026-12-24), with Sushi 1.3.0's release AppImage** (Git commit
08f24e9) in a container, with mda's plugins from Ubuntu 24.04's `mda-lv2`:

- The frozen example rig, `tool/tests/fixtures/synth/pad-and-bass.yaml`
  (cut to its pad as a render cuts a channel), loads: Sushi logs
  `Connected MIDI port "1" to track` four times, the pad's four channels,
  and the FBV's CC 7 mapping.
- JX10, on a track with no audio input, sounds a note given in the config's
  `events`: silent before it, sounding during it. That is
  `test_synth_channels.py`'s slow test.
- A track connection on an input Sushi did not open is refused (exit 5,
  "Invalid port").

What that run cannot show is the dispatcher at work. Offline, Sushi has no
MIDI input (`NullMidiFrontend`), and a config's `events` go straight to the
plugin, so the routing above is from the source, not heard.

### Answered without the pickup (2026-12-27)

- **Per-string bend (#288): neither mda synth keeps the strings apart.**
  Each reads a MIDI message's status with its channel masked off ("all
  channels", `switch(midiData[0] & 0xf0)` in `processEvent`, mda-lv2
  1.2.10's `src/mdaJX10.cpp` and `src/mdaDX10.cpp`). Run on Ubuntu's mda-lv2
  through lilv, with the bytes Sushi's LV2 wrapper writes
  (`tests/test_synth_midi_events.py`):
  - **JX10** keeps one bend for every note. With A2 on channel 0 and E4 on
    channel 1, a bend at the top on channel 1 moves both up a whole tone.
    A Mono-mode pickup through one JX10 bends every string with any one.
  - **DX10** applies a bend only as a note starts ("pitch bend not updated
    during note", `mdaDX10.cpp:417`). A held note does not move, and a note
    started on channel 0 after a bend on channel 1 starts bent.

  So per-string bend needs a synth that reads the channel (string-machine,
  the plucked string of our own: [A MIDI rig](../design/midi-rig.md#which-synth-the-289-findings)),
  or an instance per string.
- **What JX10 does with a Program Change: it changes its sound and says
  nothing.** Below its 64 programs, a Program Change makes that program
  current (`setProgram`), and a held note takes on its sound at once. JX10
  has no output control port, so nothing tells its host. Sushi's parameters,
  and the desk's knobs, keep the old program's values. A knob turned after
  it writes into the new program (the wrapper's `lvz_run` passes a port
  only when it changes, and `setParameter` writes the current program). A
  Program Change to the program it is on, or past its last, changes nothing.
  Shown by the same test. That is why none may reach a synth: the
  compiler's keyboard connections pass none (`tests/test_synth_channels.py`).
- **Sushi's routing, from its source.** Read again in 1.3.0's
  `midi_dispatcher.cpp:616-764`. A keyboard connection gets notes, pitch
  bend, poly and channel pressure, and CC 1 as modulation, each with its
  channel. A Program Change goes only to a program change connection, and
  a CC only to a CC mapping on the same input. The compiler gives the
  pickup input 1 and the pedal's mappings input 0, and makes no program
  change connection for the pickup (`tests/test_synth_channels.py`). So
  the pickup's CC 7 and Program Changes reach nothing. That is still to be
  heard (below).
- **A track taking audio and MIDI at once: Sushi takes it.** A track with an
  audio input and six keyboard connections on Sushi's second MIDI input
  loads in Sushi 1.3.0. Its audio comes out sample for sample as it does
  with no connections (`tests/test_audio_and_midi_track_sushi.py`, offline).
  What reaches it over MIDI, with the guitar playing, is still to be heard
  (below).

### Open until the pickup is here

Each is a step of [the pickup day](../design/pickup-day.md):

- **Its port and its channels.** The name `aseqdump -l` gives it, whether
  the receiver is class compliant as the laptop sees it, and which channel
  each string sends on in mono mode: [When the pickup arrives](machine-file.md#when-the-pickup-arrives).
  Steps 3 to 5, and 9.
- **The link.** That the agent links it to `listen:in_2` (Sushi's second
  input), and that the pad then plays from the strings. The link has been
  shown only against a stand-in for alsa-midi, as the pedal's was. Step 12,
  "The link". The input's name, and that Sushi opens a second one, need
  ALSA's sequencer, which the container these answers were checked in has
  not.
- **Sushi's routing, heard.** That a split by channel sends each string to
  its own track, and that the pickup's CC 7 and Program Changes reach
  nothing. Both are read from the source above, not heard. Steps 15 and
  12, "What reaches the synth".
- **Per-string bend on the strings themselves.** JX10's is answered above;
  step 14 hears it. string-machine's and the plucked string's are steps 12
  and 13.
- **A track taking audio and MIDI at once, played.** Step 16.
- **The sustain pedal and other CCs**, which keyboard connections do not
  pass. Whether they are wanted is to be found by playing. Step 12,
  "Sustain", and step 17.
- **Latency** from string to sound, through the pickup, ALSA and the synth.
  Step 13.

## Not yet verified on the rig

No committed rig carries a map yet. The FBV entry is from `aseqdump` on the
laptop (2026-11-22): [above](#when-the-fbv-arrives). The machine file's MPD218
entry is from `aseqdump` on the rig (2026-11-01): its pads send notes on
channel 0, a knob sends CC 3 over its full travel, and a held pad also sends
aftertouch.

Seen on the laptop with the FBV on 2026-11-23 (#210): the agent hears the pedal
while Sushi is also subscribed to it; the machine file's `port` names it; its
footswitches and pedal send what the entry says; Sushi counts a mapping's
channel from 0 (a mapping on channel 0 followed the pedal on the wire's
channel 0); Sushi's MIDI input is ALSA client `Sushi`, port 0 `listen:in`; and
a pedal on a volume, linked by hand, followed smoothly. Still to verify:

- that the agent links the pedal itself, at the start, after a restart and a
  switch, and when it is plugged in (above);
- that the agent's silence at the heel lands after Sushi's floor, as it must,
  and that a foot come to rest at 14 to 17 is now silent (the heel at 20);
- that a mute is heard on the rig: the send bypassed silences the channel in
  the monitors, as it does on a running Sushi with no sound card
  ([a mute](#a-mute-is-the-channels-send-bypassed-210));
- that Sushi takes a pedal's mapping live (an assignment answered `how:
  "live"` for a volume or a sweep, and the pedal following it with no
  restart). Sushi's side, the calls honoured and listed, is shown on a real
  Sushi ([assigning from the page](#assigning-from-the-page-192)); the pedal
  following is not;
- a blend's crossfade heard (#267): even through the sweep, and how its
  latency feels against the old mapping's, which ran in the engine;
- that a pedal plugged in or unplugged is announced by ALSA as `AlsaPort`
  expects (shown against a stand-in for alsa-midi only);
- how long a step that restarts takes;
- an assignment made on the page (#192) and heard: one applied live answering
  the next press, and the Pedals tab's lights following a real board.

[Pedal check](../design/pedal-check.md) is the prompt for a laptop session
with Sonny on the rig that hears each of these, a step for each naming the
bullet it closes.

## What the agent does with a pedal

What a rig's MIDI map asks of the agent (#34, #93, #191, #267) — a bypass, a pad or a
momentary footswitch on a mute, a blend, Program Change rig switching — and the
machine's switches with jobs (Next, Mute all), the agent serves while the rig is up, by
opening each controller's port itself (the port the machine file names, through
the ALSA sequencer), and links each to Sushi's MIDI input
([above](#linking-the-pedals-to-sushi-210)). Sushi does the sweeps and the
volumes itself; the blends are the agent's (#267).

- A pad press (note on) toggles its plugin's bypass, exactly as
  `POST /live/bypass` would; a pad on a mute toggles the bypass of the
  channel's send ([a mute](#a-mute-is-the-channels-send-bypassed-210)).
- A momentary or single footswitch's press toggles its bypass or mute; a
  momentary one's release does nothing, and a bounce within 40 ms is ignored.
- A pedal on a volume at or below its heel has its channel's send silenced.
- A pedal on a blend sets both channels' sends at every value, on the
  equal-power curve, the heel channel's first, a burst coalesced into its
  latest value ([a blend](#a-pedal-blending-two-channels-267)).
- A latching CC bound to a bypass or a mute, and an untyped controller's CC
  (the MPD218's) on either, is a switch: the effect on, or the channel muted,
  at 64 and above and the other way below,
  acting only when it crosses 64, so an expression pedal or a chattering
  switch does nothing between crossings.
- Releases and aftertouch (an MPD218 pad sends it while held) do nothing.
- A step goes one rig on (round from the last) or, from an older file, back,
  as above; Mute all toggles the master's mute.
- A Program Change on the controller switches rigs: program *n* is the *n*th
  file of `config/rigs/*.yaml` sorted by file name, counted from 0 (a pedal may
  display it as *n*+1), and `GET /rig` lists the order as `programs` while the
  running rig switches by them. A Program Change for the rig already playing
  does nothing; one past the last rig is refused and said.

A switch, by Program Change or step, is
[`POST /rig/switch`'s](agent.md#switching-rigs-live): live where it can be,
otherwise `down` then `up` with the amp and visualiser tap choices `restart`
would keep (not an `--amp-model` override, which belonged to the rig being
left), about five seconds of silence. Switched by Program Change, the next rig
switches on only if its own map says `programs: rigs`; Next works on every rig
whose map does not take its switch. The rig switched to is compiled first, and one that would not
is refused with the running rig left playing; if its `up` fails anyway, the rig
that was playing is brought back. `/live/undo` stops at a rig switch: what came
before it was done to the other rig. Each change is in `/live/log` with
`source: "midi"` and the control that made it.

The listener starts when a rig comes up through the agent (the CLI's `up`
included, now that it asks the agent), or is already up when the agent starts,
and stops before `down`, `restart` or a switch, and starts again after; a rig
brought up with `up --direct` while the agent runs is not heard until the agent
is restarted. `/health` shows it under `agent.midi`: `listening`, `off` with the
reason, `absent` (no pedal connected, and none the rig needs missing), or
`failed` with the problem. `feeds` gives each port's controller, whether the rig
needs it (`required`), its state (`opening`, `listening`, `absent`, `waiting` or
`failed`), its reason and its problem, and whether it is linked to Sushi's
MIDI input (`linked_to_sushi`, and why: `link`); `controller` and `port` are the first's,
the rig map's when it has one; `link_wanted` says whether the plan links it. `rig_problem` says when the running rig's file
could not be read to say which pedal its map of sweeps needs: C and D still
work, but a missing pedal that map needs is then only "not connected". A port that will not open is said once, naming the port, the
controller and what ALSA does list, and not retried until the next `up` or
`restart`; a pedal that is only unplugged is waited for instead (above). A
port that fails to read once open (the sequencer's input overflowing, say) is
closed and opened again after 1 s, then 2 s, then every 5 s, the pedals off
meanwhile: `failed`, with the wait (`reopen_in`) and the count
(`read_failures`, which stays once it reads again); a try that finds the
pedal unplugged waits for it, `reopen_in` null. Each fault is said once on
stderr, and once when it reads again, however many tries it takes; a port
that reads for 30 s starts again at 1 s, and a failure before then keeps the
count, but is said again, since its reading again was said. Reading again is
a read that did not fail with the pedal plugged in, never the port opening,
so a port that opens and fails its first read each time is said once. The port opened again subscribes to
the pedal again and asks for the same link to Sushi, so a link taken down by
hand is made again. Shown with stand-in ports, not yet with a real
sequencer.
`heard` and `last` (the last message and what it did) are what to
read when a pedal seems to do nothing. Channels are counted from 0 there, as
`aseqdump` prints them. Heard from the FBV on the laptop (2026-11-23); what is
still to hear is [the list above](#not-yet-verified-on-the-rig).
