# The rig file

A rig is one file, `config/rigs/<name>.yaml`: a list of channels, each a name,
an input role, `mono` or `stereo`, and a chain, plus a master that says where
the mix goes. No engine bus or channel number is written by hand. The web UI's
Save, Save as, New rig and channel edits write these files
([Saving and going back](../guide/saving.md), [Building a rig](../guide/building-a-rig.md));
they can also be edited by hand.

```yaml
kind: rig
schema_version: 1
name: guitar_vocal
description: ...                # optional, as are meta: and host:
amp:                            # optional: the neural amp, in front of the board; with none, leave amp: out
  plugin: nam
  model: amp/models/Neve 2.nam
  parameters: {Input Lvl: 0.0, Output Lvl: 6.0, Quality: 1.0}   # in the amp's own units
channels:
  - name: guitar
    input: guitar-in            # a role in the machine file, or midi: a synth channel (#286, below)
    width: mono                 # what the input is; the chain is always stereo
    chain:
      - name: guitar_compressor
        uri: http://guitarix.sourceforge.net/plugins/gx_compressor#_compressor
        bypassed: false
        parameters: {RATIO: 0.07, THRESHOLD: 0.8}   # Sushi's normalised 0 to 1
    level: -3.0                 # optional, dB: the channel's volume in the mix
    pan: -25                    # optional, -100 (left) to 100 (right), a percentage: where it sits in the mix
    mute: false                 # optional: true starts it out of the mix
master:
  output: monitor-out           # a role in the machine file
  chain: []
  level: -3.0                   # optional, dB: the master volume, 0 at most
midi: ...                       # optional: see the MIDI page
visualiser:                     # optional: the laptop visualiser's look for this rig (#229)
  palette: [deep red, violet]
  looks: [Tide, Aurora]
```

A chain entry carries its settings (`bypassed`, `program`, `parameters`,
`properties`), a channel may carry a `strip` (gain, pan, mute), and the rig its
`amp`; the strip's pan is the stem's, and where a channel sits in the mix is
its `pan:` ([Pan and mute](#pan-and-mute-141)). `meta:` is provenance (`status`, `source`), carried into the compiled
config's `_meta` and never into the sound. A rig has no version number (#143,
dropped 2026-11-26: a rig is its name, and git is its history): a
`meta.version` in an older file is ignored, without a message, and the next
Save or Save as writes the file without it. A channel's name becomes its track's, its stem's file name in a take and
its send's prefix, so it follows the naming rule takes and rigs share
(lowercase letters, digits, `-` and `_`); `master`, `master_return`,
`<channel>_send` and `<channel>_send_r` belong to the compiler, and so do `master_limiter` (#137) and the guitar's tuner, `tuner` and `guitar_tuner` (#58). The roles are the
[machine file](machine-file.md)'s; the `midi:` section is in [MIDI](midi.md):
a `controller` the machine file describes, and its `controls`, each binding
one control to a `bypass`, a `mute`, a channel's `volume` (#191: silent at
the heel, the channel's `level` at the toe, never the master's), a
`parameter` or a `blend` (#267: an equal-power crossfade of two channels,
which the agent plays, [MIDI](midi.md#a-pedal-blending-two-channels-267)),
with an optional `fades: {channel: [from, to]}` (#222: where each of its
channels fades, in whole percent of the pedal's travel,
[MIDI](midi.md#where-each-channel-fades-the-cuffs-222)). A typed device's control may take only what its
kind can (a switch an on or off, a pedal a sweep), and anything else is
refused when the rig compiles. A switch with a job in the machine file (#224:
the FBV's C, Next, and D, Mute all) is not a rig's to assign: **a job beats a
rig's map** (#266). A line on one is not refused, so an older rig file still
compiles and plays, but the line is not used: it is left out of the compile,
the switch does its job, and `up` warns, naming the rig, the control, its job
and the line ("C is Next on every rig (its job in the machine file), so this
rig's `{control: c, bypass: lead/drive}` is not used: …"). What such a line
names is not checked (a plugin or channel gone, say), so it never stops the
rig: a map's targets are checked when it is compiled against the machine
file's controller. The Pedals tab says "Old line" under that switch and offers Drop,
which takes the line out. Only the machine file changes a job
([MIDI](midi.md#c-is-next-and-d-is-mute-all-224)).

## Levels

A channel's level in the mix is `level:` on the channel, in dB, 0 being unity.
It is the send's gain: the stem is unaffected, which is why it is not a strip
(a strip acts after the send and would change the stem). This is where the
expression pedal's blend between two channels lives (#34): one CC driving two
channels' sends in opposite directions, each from its `level` (its loudest)
on an equal-power crossfade, both 3 dB down at the middle (#267), each over
its own span of the pedal's travel where the blend's `fades:` sets one
(#222). The agent
sets the two sends' gain at each CC; with no agent running, a blend does
nothing. SAVE writes a level moved live back as dB to a thousandth, but never
a blended channel's, whose gain is the pedal's position.

The master's volume is `level:` on `master`, in dB, compiled to the master
track's own gain as a channel's `level:` is to its send's. Unity writes nothing.
**It stops at 0 dB** (#137, `rigfile.MASTER_LEVEL_MAX`): Sushi applies a track's
gain after its plugins, so the master's gain comes after the limiter, and above
unity it would lift what the limiter let through. A file that says more (one
written before the cap) still loads: it is compiled at 0 dB, and the next save
writes `level: 0.0`, so the file comes to say what plays. The agent refuses a
master volume above 0 dB (`400`), as it refuses any value outside a
parameter's range, and the web UI's master fader stops there. The master's
pan is held at the centre for the same reason (Sushi's pan law lifts a
panned side by up to 3 dB, after the limiter); a rig file has no key for it.

## Pan and mute (#141)

A channel's place in the mix is `pan:` on the channel, a whole percentage
from -100 (hard left) to 100 (hard right); 0 is the centre and writes
nothing. A pan written as a fraction (`pan: 0.25`) is refused, with the
percentage to write instead (`25`). Its mute
is `mute: true`, which starts the rig with the channel out of the mix; false
writes nothing. Both are the channel's sends', never its strip's: Sushi
applies a track's own pan and mute after its plugins, so after the send,
where they change the stem and not what the monitors hear.

- **A channel at the centre has one send, as before.** A file without `pan:`
  (or with `pan: 0` or `mute: false`) compiles to the same config, byte for
  byte, as it did before #141.
- **A panned channel has two sends**: `<channel>_send` carries the left side
  and `<channel>_send_r` the right, each one channel wide, each at its side's
  gain on Sushi's own pan law (`calc_l_r_gain` in `track.cpp`, the one a
  track's pan uses): unity on both sides at the centre, and hard over, +3.00
  dB on that side (1.412537, 10^(3/20)) and the send's floor on the other,
  -120 dB, which is not silence but is far below hearing. Rendered offline on Sushi 1.3.0,
  the compiled sends came out on that law to the sample, with no delay, and
  the stem was the same with one send or two.
- **Hard over, the level is 21 dB at most.** The send's gain stops at +24 dB,
  and a panned channel's louder side is up to 3.00 dB above its level, so a
  level and pan that would put it over the top are refused, with the
  arithmetic.
- **Nor can the quieter side go under the floor.** The send's gain stops at
  -120 dB, and a side there reads back as nothing, so as a pan all the way
  over. A level and pan that would put the quieter side at the floor, or so
  near it that the compiled config writes its gain as 0 (to six decimals),
  are refused, naming the lowest level that pan takes (at 40, -115.562 dB);
  hard over and at the centre the floor is not in the way.
- **On a stereo input it is a balance, not a pan.** The left send carries the
  chain's left half and the right send its right half: turning it right turns
  the left half down, and never moves the left half to the right. On a mono
  input the chain's two halves are the same, so it is a pan.
- **`mute: true` bypasses the channel's sends** in the config's
  `initial_state`, which keeps their gain, so the level is there on unmute.
  On Sushi 1.3.0 in dummy mode the bypass was read back held after load, on
  one send and on two. After `up` or a restart the agent reads each muted
  send's bypass and sets it where Sushi does not hold it. (An offline render
  hears a bypassed send anyway: [MIDI](midi.md#a-mute-is-the-channels-send-bypassed-210).
  So a muted channel's sound reference, made by that render, is recorded
  as if the channel were not muted.)
- **SAVE writes them back.** A level and pan moved live are read from the two
  sends, the level to a thousandth of a dB and the pan to a whole percent; a
  pan brought back to the centre writes no `pan:`. Sends that read back as
  the file's own level and pan (within float32's rounding) leave the file as
  it is, so a SAVE that moved nothing rewrites nothing. Two sends are read
  as a pan only when they are routed one channel a side as compiled; if not,
  the file's level and pan are kept and the save says so. A mute is written
  `mute: true`, and `mute: false` only over a file that said `true`; where
  the two sends disagree, or the agent could not check or set their bypass
  after the start, the file's mute is kept and the save says so. A blended
  channel's level and pan are the pedal's position and are not written; its
  mute is.

**A channel a pedal drives takes its pan from the rig file.** A volume pedal
on a panned channel drives each side from 40 dB below that side's level
to that level (a
channel panned hard over, only the side it is on), and a blend blends each
side from its own; both are compiled from the file's `level:` and `pan:`. The
agent refuses a level or a pan set live on such a channel (`409`, `code:
"pedal"`), so to pan a channel a pedal drives, set `pan:` in the rig file and
bring the rig up again, or switch to it. Its mute is the agent's as any
channel's is.

Setting a pan live is the agent's `POST /live/pan` ([the
agent](agent.md#a-channels-level-pan-and-mute-141)). A channel at the centre
panned live gets its right send added while it plays; it keeps it until the
rig is loaded again, even panned back to the centre, so the next switch to
another rig is a restart rather than a live switch. A switch between two
rigs where a channel is at the centre in one and panned in the other is a
restart too, since the live switch does not add or take away a send; one
between two pans of it, or a mute and none, is live, the sends' gains and
bypass set as any processor's are (`rigfile.diff`; tested on configs, not run
on the rig).

## Recording groups (#400, #416)

How a take records the rig's channels. A rig without `recording:` records a
stem per channel, as before: each channel has an output of its own, and the
file compiles exactly as it did before groups.

```yaml
recording:
  groups: [a, b, c]      # 0 to 3 names, in output order: out 2-3, 4-5, 6-7
channels:
- name: board
  input: guitar-in
  group: a               # one of the rig's groups, or none
```

With `recording:`, no channel has an output of its own. `groups: []`, no
group at all, is a rig recorded as its master alone. Each group is a track
of the compiler's, `group_<name>`, which its channels' sends reach in place
of the master's, and which sends on, at unity, into the master. Its own
output is the group's stem: what the master hears of its channels, at their
level, pan and mute. A channel with no `group:` is heard only in the master.
A group no channel is in keeps its track and outputs, silent, and a take
does not record it. In a rig with recording groups, each group's
`group_<name>`, `group_<name>_return` and `group_<name>_send` belong to the
compiler, and a channel whose name would collide with one is refused by
name; other names starting `group_` are a channel's to use. The tuner (#58) is
never in a group.

The group tracks come after every channel and the tuner, before the master:
Sushi renders tracks in config order, and a send to a track that has already
run lands one chunk (64 samples) late. The compiler's own account is
"Recording groups" in `tool/src/sushi_rig/rigfile.py`'s docstring; the
design is [io-setup.md](../design/io-setup.md).

## The visualiser's look (#229)

`visualiser:` is optional. It gives the laptop's visualiser a look for this
rig: `palette`, a list of colours, and `looks`, a list of its looks. Either
may be given alone.

```yaml
visualiser:
  palette: [deep red, violet]
  looks: [Tide, Aurora]
```

The names are the page's own, and a file can name nothing the page cannot
draw:

- **Colours:** `deep red`, `red`, `orange`, `yellow`, `green`, `cyan`,
  `blue`, `violet`. These are the octave colours the equaliser looks draw in
  (`EQ_COLOURS` in the page).
- **Looks:** `Embers`, `Tide`, `Bloom`, `Tunnel`, `Shutter`, `Smoke`,
  `Mirror`, `Storm`, `Eclipse`, `Bars`, `Curve`, `Aurora`, `Mono bars`.
  These are the names the visualiser's menu gives them.

Names are written as shown, with the same capitals and spaces. A test holds
these lists to the page's, so a look added to the page and not here fails the
build rather than the rig.

Anything else is refused by name when the rig is loaded, as the rest of the
file is:

- `visualiser:` that is not a mapping;
- one that names neither `palette` nor `looks`;
- a key other than those two;
- a list that is empty, or not a list;
- a name that is not one of the above;
- a name given twice.

The look is carried into the compiled config as `_visualiser`, which Sushi
ignores, and the agent serves it on `/health` and `/rig` ([the
agent](agent.md#the-visualiser-following-the-rig-229)). A Save keeps it as
written. A switch between two rigs that differ only in their looks is a live
switch, not a restart.

The page does not read it yet; what it does with a palette and a list of
looks is the page's work, still to come. Scenes per song are left out,
pending #224.

## Synth channels (#286)

A channel can play from a MIDI instrument rather than an audio input: a
pickup, described in the machine file as `type: instrument`
([the machine file](machine-file.md#an-instrument-a-midi-pickup-286)). Its
`input` is `midi`, its `device` names the instrument, and its chain starts
with a synth:

```yaml
channels:
  - name: guitar                 # the strings themselves, as any channel
    input: guitar-in
    width: mono
    chain: [...]
  - name: pad
    input: midi                  # a synth channel
    device: pickup               # an instrument of the machine file
    midi_channels: [0, 1, 2, 3]  # optional: the MIDI channels it hears; all of them if left out
    chain:
      - {name: pad_synth, uri: "http://drobilla.net/plugins/mda/JX10"}
    level: -6.0
  - name: bass
    input: midi
    device: pickup
    midi_channels: [4, 5]        # the other two strings, on a pickup in mono mode
    chain:
      - {name: octave_down, uid: sushi.testing.transposer, type: internal, parameters: {transpose: 0.25}}   # -12 semitones
      - {name: bass_synth, uri: "http://drobilla.net/plugins/mda/DX10"}
```

(`tool/tests/fixtures/synth/pad-and-bass.yaml`, the frozen example.)

- **No width.** A synth channel has no audio input for a width to describe,
  and its chain is stereo, as every channel's is: leave `width` out
  (`width: stereo` is allowed, and anything else refused). It takes none of
  Sushi's audio inputs, so it does not count towards the channels' inputs,
  and no role or patchbay line is asked for it.
- **`midi_channels`** is the string split. A pickup in mono mode sends each
  string on its own MIDI channel, so two channels hearing different strings
  play different synths from one guitar. It is a list of different
  channels, 0 to 15 as the machine file counts them. Left out, the channel
  hears everything the instrument sends. A channel that names a channel its
  instrument never sends on (a split by string on a pickup in poly mode) is
  refused when the rig compiles against the machine file (`up`, a switch,
  the page's edits), since that part of it would be silent.
- **The chain starts with its synth**, with only MIDI effects before it.
  A synth is a plugin with no audio input and an output: an LV2 plugin
  whose `plugin-ports.txt` line is `0 <n>` (JX10 and DX10 are `0 2`), or
  Sushi's own `sushi.brickworks.simple_synth` or `sushi.testing.sampleplayer`.
  A MIDI effect has neither: an LV2 plugin listed `0 0`, or Sushi's
  `sushi.testing.transposer` or `sushi.testing.arpeggiator`. After the synth
  the chain is any channel's chain, with the compiler's copy to stereo where
  a plugin needs it. A chain that starts with anything else (an audio effect,
  which would only hear silence) is refused by name. So is an empty chain,
  or one of MIDI effects alone. The compiler does not check that the synth
  is one a config can drive: `sushi-rig probe` says ([plugins](plugins.md)).
- `device` and `midi_channels` belong to synth channels: on a channel with a
  role they are refused.

The compiler gives each instrument a MIDI input of its own on Sushi, after
the pedal's, and connects each synth channel's track to it, once for each
MIDI channel it hears. Nothing the instrument sends can reach the pedal's
mappings, and a synth hears notes, bend, aftertouch and the mod wheel, never
a Program Change. Its stem in a take is its sound, with no dry tap. A
missing instrument is a fault the agent shows while the rig plays on. All of
it, with what Sushi's source says and what is still to be heard on the rig,
is in [MIDI](midi.md#synth-channels-a-midi-pickup-286).

The web page cannot add a synth channel yet, so one is written by hand, and
how the page shows one has not been tried.

## What `emit` makes of it

```bash
sushi-rig emit config/rigs/guitar_vocal.yaml -o /tmp/gv.json
```

`emit` reads either kind of file. For this kind it allocates everything: one
engine input per mono channel (feeding both halves of its stereo chain), each
channel's own output for its stem, a send at the end of each chain, and a
master track — last, on output bus 0, with its own chain — that
is all the monitors hear, ending with [the master's limiter](#the-masters-limiter-137); and, in a rig with a channel on the
guitar's role, [the guitar's tuner](#the-guitars-tuner-58) on a track of its own. A rig has at most three channels, because the master
and three stereo stems fill Sushi's eight outputs; more is refused with the
arithmetic.

Two channels may take the same input. `electric-octave` (#164) plays the
guitar through its board and, beside it, through an octave on a channel of
its own, and the blend is the two channels' levels: the octave's plugin can
mix in the dry signal itself, but delays it to match, which would make the
whole guitar late ([Plugins](plugins.md#rubber-band-40-built-for-the-octave)).
Each channel gets an engine input of its own, the patchbay links the role's
port to both, and the amp, when it runs, is put in front of every link from
that port into Sushi, so both channels hear it (`amp.amp_patchbay`), and
`sushi-rig probes --amp` plans the amp's probe once and each channel through
it. Not yet run with the amp. Processor names are the whole rig's, so the second
channel's plugins carry its name (`octave_compressor`, `octave_hall`).

A rig of channels can be made, and a channel added, moved to another
input or removed, from the web UI's Rigs tab (New rig) and a channel's panel
([the agent](agent.md#new-rigs-and-channel-edits),
[removing a channel](agent.md#removing-a-channel)). Those write these files, in place and keeping their
comments, and only once the rig compiles and wires against the machine file
as `up --rig` would compile and wire it; the machine file itself is never
written, and a role it lacks is said with what to add.

## The master's limiter (#137)

Every compiled rig's master ends with `master_limiter`, mda/Limiter, placed by
the compiler after the master's own chain, as it places the sends and the
return: it is never written in a rig file (a plugin of that name is refused),
never saved into one, and the agent never moves, removes, bypasses or retunes
it. A plugin added to the end of the master goes in front of it. Chosen
2026-11-17 (option 2): a **soft safety net**, not a ceiling.

| Setting | Value | What it means (mdaLimiter.cpp) |
|---|---|---|
| Thresh | 0.975 | threshold 10^(2·0.975 − 2): **−1 dBFS** |
| Output | 0.5 | output trim 10^(2·0.5 − 1): exactly 1 |
| Attack | 0.15 | its default |
| Release | 0.5 | its default |
| Knee | 0 | hard |

Below −1 dBFS it passes the signal **bit for bit** (its gain is held at exactly
1.0 there), and it has no latency, so no sound reference changed when it went
in: the loudest peaks at −1.69 dBFS. Above it, it catches a hot input: in
Sushi 1.3.0, +12 dBFS of sweep or sine comes out at about −0.9 dBFS. **What it
does not do**, measured (`tool/spikes/master_limiter/README.md`, and
`tests/test_limiter_sushi.py`'s docstring): very loud input still gets out
(+20 dBFS of noise at between −0.4 and +4.7 dBFS in Sushi, +2.6 in lv2apply;
+26 dBFS at about +12; +40 dBFS can come out louder than it went in); a
signal in opposite phase on the two sides passes, since it watches their sum;
and an infinity reaching it leaves the master NaN until the rig restarts (a
NaN passes, and it recovers). x42's dpl, which holds a ceiling and looks
1.33 ms ahead, is the upgrade if this is not enough. Its own defaults are not
transparent (a −16 dBFS threshold, +2 dB of trim), so every setting is stated
in the compiled config, and the compiler's win over any capture.

A rig started before the limiter has none until it restarts: a live switch
from it says so (`protected`) and restarts, and the Master tab says it.

## The guitar's tuner (#58)

Every compiled rig with a channel on the **`guitar-in`** role has the
guitar's tuner: **GxTuner** (`http://guitarix.sourceforge.net/plugins/gxtuner#tuner`,
from guitarix-lv2), `guitar_tuner`, on a track of its own, `tuner`, before the
master. It is the compiler's, as the limiter is: never written in a rig file
(a channel or plugin of either name is refused), never saved into one, never
rendered, and the agent never moves, removes, bypasses or retunes it. It
replaces fmit, the external tuner the rig ran until #262. **Always on**, never
bypassed. The page shows it on the desk's Tuner plate
while a rig is up, and the agent reads it only then, on a lease that each
of the page's asks renews ([the agent](agent.md#the-guitars-tuner-58),
[the web UI](web-ui.md)): with no page asking, nothing reads it.

**It hears the guitar before the amp and every effect.** The amp is not in
Sushi: `amp.amp_patchbay` puts Carla's NAM between the guitar's port and the
guitar channel's input, so a plugin on that channel would hear the amp. So
the tuner's track has an input of its own, **the top of Sushi's frontend**
(engine channel 7, or 6 and 7 for a stereo guitar channel, paired as the
channel's are), which the patchbay generated from the rig links straight
from the guitar's port (its `source` is `guitar-in`), and which the amp's
patchbay leaves alone (`dry_inputs`, read off the compiled config), as it
always left fmit's tap. It has **no output**: nothing of it reaches the
monitors, a stem or a take. Two channels on the guitar's role share one
tuner, as wide as the first of them. A rig with no guitar channel has none.

| Setting | Value | Why |
|---|---|---|
| bypassed | false | always on |
| MIDI_ON | 0 | GxTuner writes MIDI notes from its atom output while it is 1, which nothing wants, and Sushi copies each event a plugin writes into 4 bytes (`tool/spikes/tuner/README.md`) |

Everything else is at GxTuner's defaults. Its reference (`REFFREQ`) does not
change the frequency it reports, and A4 is fixed at 440 Hz where the agent
names the note. Measured in CI's image (`tests/test_tuner_sushi.py`, the
spike): a sine reads back to within 0.003 cents, about 11 readings a second.

The track takes the guitar channel's width in inputs more, so the ceiling is
counted with it; three stereo channels and a stereo guitar's tuner are
exactly Sushi's eight inputs, so the outputs, not the inputs, still cap a
rig at three channels. A rig started before the tuner has none until it
restarts, and a live switch between a rig with a guitar channel and one
without is a restart (a track added or removed). `verify` holds a compiled
rig to it (`verify.tuner_problems`) and, deep, to Sushi having applied it.
Not run on the rig: the JACK frontend's input 7 under PipeWire, the link
into it, and a real string.

## A mono plugin on a stereo channel

A guitar is one input, and reaches both monitors the same, as a DAW puts a
mono source on a stereo track: the machine file's `mono_to_stereo` (or the
compiler's mono input) feeds it to both halves of its channel, every channel
is a stereo track, and the master goes out on both monitors. A plugin with
one audio output used to undo that. Sushi 1.3.0 runs a plugin on a track
with the lesser of its own ports and the track's channels, and then
**clears every channel the plugin did not write** (its `track.cpp`), so from
the first mono plugin on, the right channel is silent; bypassing the plugin
changes nothing, since a bypassed plugin keeps its channel count. Every
guitar chain here starts with the Guitarix compressor, which is mono, as are
the Tube Screamer and the octavers (gx_oc_2_, Rubber Band's live shifter,
and the gx_detune_ pair every rig had until #152 took it out; #423 removed
the plugin). Measured in CI's container (2026-11-02): seven of
the eleven rigs had nothing on the right at all, and the other four only
what a later reverb or delay fed across, 5 to 18 dB down. That is "I only get
the left channel out."

So **the compiler puts a mono plugin's output back on both channels.** After
every plugin with one output it inserts `<plugin>_to_stereo`: Sushi's own
internal `sushi.testing.mono_summing`, which writes the sum of its inputs to
every output. Straight after a mono plugin the right channel has just been
cleared, so the sum is the left channel, exactly, on both sides. It is never
put after a stereo plugin, where it would fold the image to mono and add
6 dB. Measured: with it, every rig's left and right are within 0.3 dB for a
mono source, and CI holds them within 1 dB (`tests/test_stereo.py`).

The copy is the compiler's, like the sends and the return: it is never in a
rig file and never saved, the web UI does not show it, and it is never moved,
removed or bypassed by itself. It goes with its plugin: a move steps the
plugin and its copy as one past their neighbour (and past a neighbour and
its copy as one), a remove takes both, a live add of a mono plugin adds its
copy in the same operation, a rig switch adds and removes them with their
plugins, and undo of a move knows the pair. A name ending in `_to_stereo` is
refused for anything else.

Sushi does not report a plugin's channel counts (neither `--dump-plugins` nor
gRPC's processor info carries them), so the compiler reads them from
`plugin-ports.txt`, committed beside the manifest and checked against lilv in
CI. A plugin the table does not list is refused by name, with how to add it:
guessing would be the silent right channel again, or a stereo plugin folded.

What this does not do:

- **The v1 configs lose the right channel.** They were left as they were,
  their null-test references named `<name>.v1-mono.yaml` for what they are,
  and are retired to `config/retired/v1/` (#218): `up`, the agent's switches
  and the web UI run only rigs of channels, which are stereo.
- On a **stereo** channel a mono plugin hears the left input alone, and its
  copy puts that on both sides. No committed rig has a stereo channel.
- A plugin with no audio output would silence everything after it, and is
  refused.
- Moving, adding or removing a mono plugin is two of Sushi's commands; for
  the moment between them the right channel can be silent, or a stereo
  plugin's image folded. If the second fails, the first is undone; if that
  fails too, the agent says what the chain holds, and a copy left with no
  plugin before it may then be moved or removed, which is the repair.
- The patchbay compiles for routing only, without the copies, and needs no
  `plugin-ports.txt`; everything whose chains Sushi loads (`up`,
  `emit`, the renders, the probes) has the copies and refuses a plugin the
  table lacks.
- **Measured on the rig, not judged by ear.** Offline renders in CI's container
  hold it, and a loopback on the rig on 2026-11-12 found each plugin of
  guitar_vocal's chains, alone on a channel, within 0.1 dB between the sides
  (MaGigaverb within 1.2), so the copy does its job in the live engine
  (`tool/spikes/live_rig/RESULTS-loopback-2026-11-12.md`).

The patchbay and selftest's probes read these files too:

```bash
sushi-rig patchbay generate config/rigs/guitar_vocal.yaml -o /tmp/rig.qpwgraph
sushi-rig probes config/rigs/guitar_vocal.yaml --amp
```

## A channel copied from another rig

A channel of any rig in `config/rigs/` can be loaded onto a channel of the
running rig (#208; the web UI's **Load…**, [Use a channel from another
rig](../guide/channel-from-another-rig.md), [the
agent](agent.md#a-channel-from-another-rig)). Its `chain` and `level` are
copied from that rig's file as it stands; never its input, width or strip,
which stay the target channel's, and never the source rig's `midi:` entries.
Each plugin is named for the channel it lands on: the source channel's
prefix is taken off and the target's put on, always (`strings_hall` on
`strings` becomes `lead_hall` on `lead`; a name that kept a prefix, `lead_eq`
beside `eq`, becomes `lead_lead_eq`). The copy says where it came from in a
comment directly above the channel's `chain:`, which the next load onto that
channel replaces:

```yaml
  - name: lead
    input: vocal-in
    width: mono
    # Chain copied from string-machine / strings (config/rigs/string-machine.yaml), 2026-11-23.
    #   Editing that rig later changes nothing here.
    chain:
      - name: lead_compressor
```

A comment, not a key, so the rig file's schema, the compiler and a sound
reference's `made_from` are unchanged by it. A line left by a channel preset
before #208 (`# From channel preset …`) is replaced the same way.

## Rigs converted from v1 configs

Every tone of the v1 configs, `config/*.json` until they were retired to
`config/retired/v1/` (#218), has a rig of the same name, first written by
`convert`, which refuses to write one that does not compile back to every
plugin and setting the config held:

```bash
sushi-rig convert config/retired/v1/electric-clean.json -o /tmp/electric-clean.yaml   # its rig exists already
sushi-rig convert x.json --input vocal=vocal-in:mono   # more than one track
```

The rig in `config/rigs/` is the one to edit, and is no longer compared with
the config it came from: rigs are saved into from the web UI, and some have
moved on (electric-chorus-2 has a vocal channel its v1 config lacks; `clean`
and `hard-feelings-record` have no v1 config at all). The conversions as they
were first made are held to their v1 configs in the tests' frozen fixtures
([Tests and CI](testing.md)). Nor do the two sound the same: a rig puts a mono
plugin's output on both channels and the v1 config does not (see
[A mono plugin on a stereo channel](#a-mono-plugin-on-a-stereo-channel)), so
each has a sound reference of its own, the rig's `config/sound/<name>.yaml`
(`<name>.<channel>.yaml` for a rig of more than one channel) and the v1
config's `<name>.v1-mono.yaml` (with it in `config/retired/v1/sound/`). A rig's reference records the rig file it was
made from (`made_from`, a hash of the part of the file the render is made
from: the channels, the master and `host`, not the amp, the MIDI map or the
description), so a rig saved with a setting changed is reported stale, with
a new reference to commit, and does not fail CI ([Tests and CI](testing.md#ci)).

Rig files keep their comments when the tool rewrites them: `write_rig` updates
the file in place (comments, blank lines and key order stay), and `convert
--force` on an existing file does the same.

Each input is linked once, the master's outputs go to the monitors, and the
stems are linked to nothing. The probes follow each channel through its stem
and, through its send, out of the master. This is what `up` and the web
UI run.

## v1: a rig.yaml of tracks

The older form, which `emit`, `push`, `probes` and `patchbay generate` still
read, and the retired v1 configs were built from
([the v1 workflow](v1-workflow.md); the sources are in
`config/retired/v1/src/` since #218). There a channel is a role, a chain and an engine bus. `guitar_vocal.yaml`
is the first rig with two: a guitar on bus 0 and a vocal on bus 1, summing into
one monitor pair.

Adding a third is a declaration, not an edit in five places — which is the
actual deliverable of issue #18. Give the track a `source:` role, put the role
in the machine file, and regenerate the patchbay. In particular the amp follows
the **`guitar-in` role**, not an input index (as the tuner did while the rig
ran one): it used to take whatever fed `sushi:audio_input_0` to be the guitar,
which is a position, and positions move. Put the vocal channel on bus 0 and the amp would have been
reprofiling the singer.

Plugin names carry their channel (`guitar_eq`, `vocal_eq`) because Sushi's
processor names are global rather than per track — two plugins called `eq` are
refused outright — and because those names are what a plugin is called on the
page, in the log and in a capture, so the prefix is what says which channel a
plugin belongs to.
