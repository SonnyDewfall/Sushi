# Playing live

The **stage** screen is the page for playing: everything you might reach for
mid-song is big, and everything that could cut the sound by accident is put out
of reach. This guide covers that screen, switching between rigs, the lock,
pedals, and the visualiser.

A screen as narrow as a phone's opens the stage screen by default. To reach it
from a phone, see
[Getting started](getting-started.md#use-your-phone-as-well), and away from
home [Playing out](playing-out.md). On the laptop,
click **Stage** at the top of the rack; **Rack**, at the bottom of the stage
screen, takes you back.

<img src="img/stage-phone.png" alt="The stage screen at a phone's width, locked: the rig's name as a dropdown beside the Locked button, the master volume on one row with its value, a lock, and its −0.5 and +0.5 buttons either side of the fader, the load, xruns and amp tiles, the Record bar with the next take's name, each channel's volume on one row the same way, and a card for each plugin with a round bypass button" width="320">

## What is on the stage screen

From the top:

- **The rig's name**, beside the **Locked** button. It is also a dropdown of
  your rigs, for switching: see [Switch to another rig](#switch-to-another-rig).
  A name too long for the screen ends in **…**. Under it, whether the rig is up
  and for how long. With no rig up it says **Rig down**.
- **The song band**, only while a setlist is playing: see
  [Setlists](#setlists).
- **MASTER**: the overall volume. See [Mixing](mixing.md).
- **LOAD**: how much of its time budget the rig is using. Near 100% the sound
  starts to break up, and the tile says **over budget**.
- **XRUNS**: how many times the sound has dropped out since you opened the
  page. If it says **rising**, it is dropping out now.
- **AMP**: the amp model that is playing, or **none**.
- **The tuner**: see [Tune](#tune).
- **Record**: see [Recording](recording.md).
- **CHANNELS**: a volume for each channel, under the channel's name.
- **A card for each plugin** (each effect), grouped under its channel's name.

Every volume is one row: its name with its level in dB under it, then a
**−0.5** button, the fader and a **+0.5** button. Tap the level to type one.
A tap on a button moves the volume by exactly half a dB, which is easier on a
phone than nudging the fader. Hold a button and it keeps stepping, about ten
steps a second, for up to 6 dB; let go and hold again to go further. It stops
as soon as your finger slides off the button or you switch to another app.
**MASTER** stops at 0 dB, as its fader does, and a channel's volume at +6 dB.
If the master is above 0 dB because the rig was started before that limit,
**+0.5** does nothing and **−0.5** brings it straight down to 0 dB. The volumes
only move while the page is unlocked: see [The lock](#the-lock).

## Tune

The rig has a tuner built in, always on: it listens to the guitar straight
from the interface, **before the amp and every effect**, so a drive or a
chorus never confuses it. It shows the **note** you are playing with its
octave (**A2**), how far off it is in **cents** (**+3¢** is sharp, **−22¢**
flat; a cent is a hundredth of a semitone), and a **needle** that sits in the
middle when you are in tune. Within 3 cents it is **green**; further off,
**amber**. With nothing played it is greyed out with **—**. The note is named
against A at 440 Hz. On a laptop, hover over it for the frequency.

It is on the stage as a band under the top, on the rack beside **MASTER**,
and on a phone always as a strip. To tune quietly, press **D** (or **Mute
all** on the page): the monitors go silent, your takes keep recording, and
the tuner grows big under the red **MUTED** band, saying **Flat**, **Sharp**
or **In tune** as well. **D** again, or **Unmute**, brings the sound back and
the tuner back to its size.

A rig with no guitar channel has no tuner, and a rig started before the tuner
existed shows none until it is restarted. It replaces fmit, the separate
tuner program the rig used to start. It has not yet been tried with a real
guitar on the rig (#58).

## Turn an effect on or off

Each card has a round button on its right. Tap it to **bypass** the effect,
which switches it off without removing it. Tap again to switch it back on. The
button glows when the effect is on, and the whole card dims when it is bypassed.

To reach an effect's main knobs, tap its name. The card opens; tap the name
again to close it. For every control an effect has, use the rack: see
[Shaping a sound](shaping-a-sound.md).

## The lock

The page starts **Locked**. On the stage screen that holds every volume and
puts stopping and switching the rig out of reach, so a stray thumb cannot cut
the sound or change a level mid-song. The rack keeps its **Stop** and
**Switch** buttons, and its volumes, even while locked: the lock does not
protect you there.

While locked you can still turn knobs, bypass effects, record, and **Mute
all** or **Unmute**. What the lock takes away:

- on the stage screen, every volume: **MASTER** and each channel's volume do
  not move by dragging, tapping, the mouse wheel, the keyboard, a typed value
  or the **−0.5** and **+0.5** buttons. Each shows a small lock beside its
  name, and its fader and buttons are greyed out;
- on the stage screen, switching rigs (the rig's name shows no dropdown arrow
  and does nothing when tapped), **Start** and **Stop**, and the amp;
- on the rack, moving a plugin up or down its chain, changing the amp's
  model, and assigning a pedal (the pedal buttons still open, to show what is
  assigned, but their choices are greyed out).

To unlock:

1. Tap **Locked**. It changes to **Tap again to unlock**.
2. Tap it again within four seconds. It now reads **Lock off · editing**.

To lock again, tap **Lock off · editing** once.

Two things to know. Each browser remembers its own lock, so unlocking the laptop
does not unlock the phone. And it is only this page's lock: it does not stop a
pedal, or another device that is unlocked, from changing the rig.

## Switch to another rig

On the stage screen:

1. Unlock. The rig's name at the top gets a dropdown arrow.
2. Tap the rig's name and choose the rig you want; the one playing is already
   selected. There is no second question: choosing a different rig switches
   to it at once.

While the switch runs, the name cannot be tapped and the bar under the header
says what is happening. With no rig up, choosing a rig does not start it: tap
**Start** and its name, under the tiles. **Stop** is there instead while a rig
is up, and the bar asks **Stop?** before it stops the sound.

On the rack the list of rigs is always there, under **RIGS** on the right: tap
the rig you want, then **Switch**, in the box at the top of **RIGS**.

A line then tells you how it went. **Switched to … live** means the change was
made without restarting anything: on the rig this took about a second or less,
with no click or gap heard. **Switched to … by restart**, followed by the
reason, means the rig had to stop and start again, which is about five seconds
of silence. That happens when the two rigs differ in ways that cannot be changed
on the fly: different channels, a different amp model, or an amp on one and not
the other.

**A switch throws away unsaved changes without asking.** If you have turned
knobs you want to keep, save first: see [Saving and going back](saving.md).

If a take is recording when you switch, the take is finished first (not yet
tried on the rig).

## Setlists

A setlist is the songs of a set in order, each played on one of your rigs; the
same rig can come up more than once. While one is playing, **C** moves on to
the next song, switching to its rig, and from the last song goes round to the
first. A song on the rig that is already up just moves on, with no switch and
no gap. If a rig a song uses has been deleted, that song stays in the list,
marked missing, and C skips it.

A setlist is made, and started with **Play**, on the rack: the **Setlists**
side of the rig column, from the **Rigs | Setlists** switch at its top. The
file is described in [the setlist file](../reference/setlist-file.md).

### On the stage

While a setlist plays, a band under the rig's name says where you are and
what is next:

- **3 / 12**: the third song of twelve, then the song's name (or its rig's).
- **C Next** and the song **C** goes to. On the last song that is song 1, and
  a missing song is passed over, as C passes it. Hover over it, on a laptop,
  for the whole of it.

On a phone, **C Next** comes first and **3 / 12** is at the right, with the
song's name under it.

Locked, the band only shows. Unlocked:

- **Tap the song** for the list of songs, and tap any of them to go to it.
  The song playing says **now**; a missing one is greyed out. **Leave …** is
  at the foot of the list. If the setlist changed meanwhile (left, another
  played, C pressed, or its songs edited elsewhere), nothing switches: the
  page says **Changed elsewhere** and shows the songs as they are now, for
  you to tap again.
- **Back**, beside **Leave** and **Stop** under the tiles, goes to the song
  before; from song 1 it goes round to the last, as C goes round the other
  way. Going round is only on the page. An older machine file whose pedal has
  the `previous-rig` job also goes back a song while a setlist plays, but
  stops at song 1.
- **Leave** stops following the setlist: the rig you are on stays up, the
  band goes, and C steps through all your rigs again.

None of these is an Undo step. While muted (**D**), the band stays, slimmer,
between the red **MUTED** band and the big tuner, and C still moves on.

A setlist keeps playing through a restart, and through switching rigs from
the rig's name in the middle of a song: C then goes on to the song after.
Stopping the rig ends it. The band has not yet been tried on the rig or with
a real board.

## Pedals

A rig can be set up to answer a MIDI pedal or pad controller: a footswitch or
pad that switches one effect, or one channel, on and off, an expression pedal
that sweeps a knob, rides a channel's volume or fades from one channel to
another, and program changes that switch rigs. The pedal itself is described
once, in the machine's file; what each of its controls does on a rig is the
rig's own, and is assigned on the rack (below), or written into the rig's file
by hand. The details are in [MIDI](../reference/midi.md).

The pedalboard is a Line 6 FBV Express MkII, with four footswitches, a pedal
and a toe switch under the pedal:

- **C is Next**: on to the next rig, in the order of the rig list, on every
  rig. From the last rig it goes round to the first. A step may restart the
  rig, which is about five seconds of silence. A press while a switch is
  still running is ignored rather than saved up, so press again once the rig
  is playing. While a setlist is playing (below), C goes on to its next song
  instead.
- **D is Mute all**: one press mutes everything you hear from the monitors,
  the next brings it back. Takes keep recording every channel, so you can
  mute, change guitar, press C and unmute. While muted the tuner is big:
  see [Tune](#tune). It stays muted through a rig
  change and a restart, until D or **Unmute** on the page brings it back. A
  channel you had turned off on its own stays off after Unmute. It is not an
  **Undo** step: D is the way back.
- **A and B** each turn an effect or a channel on and off, as assigned on each
  rig. One press turns it on, the next turns it off. A channel turned off is
  silent in the monitors; its own recording (its stem) still has it. **Undo**
  takes a press back, as it does a tap on the page.
- **The pedal** sweeps a knob, or rides a channel's volume, as assigned on
  each rig. On a volume, the heel is silent and the toe is the channel's own level,
  never louder; half way is about 20 dB quieter. The heel is anywhere the pedal
  reads 20 or less, so a foot that has just come to rest there is silent too.
  The silence at the heel needs the agent running: without it the heel is
  quiet, not silent. It cannot ride the master volume.
- **C and D always do their jobs**, on every rig: a job beats a rig's own
  pedal map. A rig cannot give C or D something else to do, so a song is never
  left without a way on, or a way to mute, from the board. The jobs are the
  machine's file's, and that is the one place to change them (give C or D
  another job, or none). A rig file written before this that gave C or D
  something still plays, without that line: **PEDALS** shows **Old line**
  under C (or D), with a **Drop** button that takes the line out of the rig's
  file. **Undo** puts it back. The line itself is in the rig's file, under
  `midi:`; with a mouse, holding the pointer on **Old line** shows it too.
- **The toe switch** (press hard at the toe; it is stiff) flips the pedal
  between its Vol and Wah lights, and the two are separate pedals to the rig:
  `pedal` in Vol and `wah` in Wah, each assigned on its own. So the pedal can
  ride a volume in one mode and sweep a filter in the other. The toe switch is
  a switch too (`toe`): an effect assigned to it is on in Wah and off in Vol,
  so one click can bring in a wah and hand the pedal to it.

### Assign a pedal on the rack

On the rack, beside each effect's on/off switch and beside each channel's
name, is a small pedal button. It is dashed while nothing is assigned there,
and shows the control's name (**C**, **pedal**) once something is. To assign:

1. Unlock (see [The lock](#the-lock)).
2. Tap the pedal button beside what you want the board to work. A small panel
   opens under it, with a choice for each thing you can assign there:
   - beside an effect: **On/off** (a footswitch turns the effect on and off)
     and **pedal sweeps** (the pedal sweeps one of the effect's knobs, which
     you pick from the list);
   - beside a channel: **On/off** (a footswitch turns the whole channel on and
     off) and **Volume** (the pedal rides its volume); and, where the rig
     plays two channels or more, **Blend** (below).

   Only the controls that can do that are offered: footswitches for on/off,
   the pedal for a volume or a knob. C and D are listed with their jobs,
   **C · Next** and **D · Mute all**, greyed out: they cannot be picked, since
   their jobs win on every rig, and only the machine's file changes them.
3. Pick the control. Pick **none** to take it off again.

**Blend: one pedal fading from one channel to another.** In a channel's panel,
**blend** is the pedal and **with** the other channel (the only other one is
picked already; the master is never offered). Pick both and the blend is on:
at the heel you hear this channel alone, at the toe the other alone, each at
its own level at its loudest, so the blend keeps your mix. In between it is an
even crossfade: half way down the pedal both channels are 3 dB under their
levels, so the two together stay as loud as either alone, and each fades to
silence only at the far end. It plays through the agent, which sets both
channels' volumes as the pedal moves; with the agent not running a blend does
nothing. A rig brought up before this crossfade arrived still plays its blend
the old way, the quieter channel all but silent half way down, until it
restarts, or until a pedal assignment plays at once: **PEDALS** says **New
blend curve** and offers **Restart**. The crossfade follows the pedal's
travel as the machine's file gives it, so at a heel resting below that
travel the other channel is silent. Hold the pointer on
the row to see which end is which. **Swap** turns it round, the other channel
at the heel. Both channels' pedal buttons then show **pedal**, both open to
the same blend, and both volume faders say **driven by pedal**: the pedal sets
them now, so they cannot be moved from the page. **none** in **blend** takes it
off. A channel's volume has one driver: a channel the pedal already rides
(**Volume**), or that is in another blend, is refused, and the page says
"already driven", the whole reason under the pointer. A channel offered with
one is marked in its tip, "(has Volume)" or "(already driven)". Picking the same pedal that rides it
moves the pedal to the blend instead, as below.

If the control you pick is already doing something else on this rig, it moves
at once: a control does one thing on a rig, so moving it takes it off the
other. **Undo**, at the top of the page, puts it back where it was.

**Where each channel fades.** While a channel is in a blend, its volume
fader's track is the pedal's travel, heel at the left, and carries two small
handles in the channel's colour (amber for the heel's channel, blue for the
toe's): its **cuffs**. The heel's channel plays at its level up to its first
cuff, fades out between the two and is silent past the second; the toe's
channel is silent up to its first, fades in between and is at its level past
the second. Drag a cuff (a finger works too), or tab to it and use the arrow
keys, 1% a press; its percent shows while you hover, focus or drag it. Let go
and it plays at once, with no restart, and **Undo** puts it back, one drag at a
time. Each channel's cuffs are its own: the two fades can overlap, or leave a
gap where neither plays. A line on the track is where the pedal is, and the
fader's value is the channel's volume now. **Even**, beside **Swap**, puts
both back to the whole travel (it is greyed when they are), and its tip says
where the two meet: "Both play between 30% and 60%", or "A gap: neither plays
between 40% and 60%". **Swap** mirrors the cuffs with the blend, so it
sounds the same from the other end: a gap stays a gap. A change plays
straight away even with your foot still, at where the pedal rests. Two cuffs
pushed together can be pulled apart again: drag left and the first moves,
right and the second does. Locked, the cuffs do not move. In the rig file they are `fades:` on the blend's line.

What you assign is written into the running rig's file, keeping the file's
comments, and not committed. A footswitch on an effect or a channel works at
once. The pedal on a volume or a knob is tried at once too; where it cannot be,
the rig needs to restart (about five seconds of silence) before it works: the
page says so and offers **Restart**, and **PEDALS** keeps offering it for as
long as the file's pedal settings are ahead of what the rig is playing. If you
have turned knobs since the last save, that restart would lose them, so the
page offers **Save & assign**: it saves, assigns, and offers the restart.
**Undo**, at the top of the page, takes an assignment back, as it does any
change: where the assignment played at once, so does its Undo.

The rig's file says which board its pedals are for. The first assignment on a
rig fills that in for you when the machine's file describes one board; if it
describes several, the **PEDALS** section asks which.

### What each control does, and whether the board is heard

Under the channel strips, **PEDALS** lists each control of the board and what
it does on this rig: for example **A** board/drive on/off, **B** vocal on/off,
**C** Next and **D** Mute all (each marked **every rig**), **pedal** lead volume.
Above the list is the board's state:

- **listening**: the board is plugged in and the agent is reading it, and, on
  a rig where the pedal has a volume or a sweep, has linked it to Sushi,
  which is what those need;
- **listening, not linked**: the pedal has a volume or sweep on this rig, and
  the agent hears the board but Sushi does not, so footswitches work and the
  pedal's volume or sweep does not. Normal for a moment while a rig comes up;
  if it stays, hold the pointer on the line to see why;
- **not connected**: it is not plugged in, and this rig does not need it;
- **waiting**: this rig has pedals assigned and the board is not plugged in.
  Plug it in and it is picked up at once.

Each control has a light that comes on briefly whenever a message from it
arrives, and the pedal's row shows the last value it sent (0 at the heel, 127
at the toe). The pedal button of whatever a control is assigned to lights up
too. Press each switch and rock the pedal to check that the board is connected
and sending: a control whose light never comes on is not sending what the
machine's file says. This is only a check: pressing a control assigns nothing.

### Muted

When D or the page mutes everything, you cannot miss it, on the stage or the
rack: a red **MUTED** band across the top with **Unmute** in it, a red dot
and **Muted** where the rig's state is, **MASTER** reading **Muted**, and the
activity line saying **Muted**, and the [tuner](#tune) big under the band,
with **Tuning** beside **MUTED**. **Unmute** is one tap, locked or not. The
page's own **Mute all** is beside the master on the rack and beside the Lock
on the stage (a speaker on a phone), for when the board is not under your
foot.

### Playing with them

If a pedal is riding or fading a channel, that channel's **VOLUME** says
**driven by** and the pedal's name, and cannot be moved from the page. To change
how loud the toe is, change the channel's level in the rig's file and start the
rig again.

If the pedal is not plugged in, C and D do nothing and nothing is shown as
wrong, unless the rig's own pedal settings are for it: then the page says the
rig is waiting for its pedal. Plug it in (or back in, if it was knocked out
mid-set) and it works at once, without restarting the rig.

The pedals need the agent running: it is what links the board to Sushi, and
it serves the footswitches and the silence at the heel. A rig started with no
agent links the board once as it starts, and not again if the board is
unplugged and plugged back in.

The FBV's settings in the machine file are what the board was heard to send
on the laptop (2026-11-22), after setting it up in Line 6's FBV Control:
[MIDI](../reference/midi.md#when-the-fbv-arrives) says how. On the laptop
(2026-11-23) the board was heard through the agent, and the pedal rode a
volume once it was linked to Sushi by hand. The agent's own link, a channel
turned off by a footswitch being heard, and a pedal's setting taking effect
without a restart are still to be heard on the board:
[MIDI](../reference/midi.md#not-yet-verified-on-the-rig) lists them.

## The visualiser

Leave the laptop alone for a few seconds while a rig is running and the page
turns into a visualisation that moves with your playing, like a screensaver.
Touch the screen, move the mouse or press a key and the page comes straight
back. That touch or key does nothing else: it will not press the button under
your finger.

It only runs on the rig's own laptop, in a browser open at
`http://localhost:8029/` (or `http://127.0.0.1:8029/`), in a window at least
900 pixels wide. Phones do not get it: they are for working the rig.

**What it listens to: the rig's output.** When the visualiser is about to
start, the page asks the agent to offer what the rig sends to your monitors
to the browser, as an input called **Sushi rig output**: the whole mix after
the amp, the effects, the master chain, the master limiter and the master
volume, which is what you EQ. The visualiser listens to that first. While it
listens the page keeps asking for it; when it stops (you touch the page, the
tab is hidden, the page closes), it lets go, and a few minutes later the
agent takes the input away again. If the agent cannot offer it (the rig was
started with `--no-visualiser-tap`, the agent is not the one running the rig,
or PipeWire would not give it realtime priority), the visualiser listens to
the guitar's input on the audio interface, and failing that to the browser's
default input.

Nothing is added to the path to the monitors, and no delay. It is not
nothing to the rig, though: while the rig's output is offered, PipeWire does
a little work for it in each of the rig's cycles, and now and then that work
can be late, which is a cycle the rig did not finish in time (see below).
That is why it is only there while the visualiser is listening.

**The first time it starts, the browser asks to use the microphone.** That is
how the page hears the rig. Choose **Allow**: if the browser offers to allow it only
this time, choose the one that keeps it for this site instead, and in Firefox
tick **Remember this decision** first. Then it will not ask again. Whatever input the question offers, the page then
picks **Sushi rig output**, or the guitar's own input from the rig's machine file.

The line at the very bottom of the page holds its settings:

- **Visualiser**: untick it to turn it off. This browser remembers.
- **after … s without a touch**: how long to wait, 3 to 600 seconds. 10 to start with.
- **listening to**: **automatic** (the rig's output, else the guitar's input)
  or another input, and which channel of it. An input you choose here wins
  whenever it is there. The line says which one it heard, for example
  "Sushi rig output (the rig's output: the master, after its limiter)".
- **Show now**: try it straight away.
- **look**: **random** to begin with: the looks come in a random order, each
  for half a minute to a minute, never the same one twice running, and each a
  little different in colour and movement every time it comes on. **random,
  monochrome** keeps to the black-and-white and one-colour ones; **random,
  equalisers** to the four that show the spectrum. Pick one by name to keep it
  on, say while you work on a sound.

If it does not start, the same line says why: no rig running, the window too
narrow, the browser told not to use the microphone (allow it again in the
browser's site settings for this page), the computer asking for reduced
motion, or a browser that would draw it without the graphics card. That last
would take the processor the rig needs, so it stays off.

**If the rig glitches while it is up, it stops.** If XRUNS rises while the
visualiser is listening, it goes, and the line says "Stopped: the rig
glitched while the visualiser was listening". If it was listening to the
rig's output, that is taken away at once too, and the line says so. It stays
off until you reload the page or tick **Visualiser** again. The glitch may
not have been its doing, but it is not worth finding out on stage.

**Check once that PipeWire can keep up with it.** Run `sushi-rig doctor` and
look for `pulse-realtime` and `visualiser-tap`. "pipewire-pulse runs realtime"
is what you want for the first; the second fails if PipeWire would not give
the rig's output realtime priority (the agent then never offers it, and the
visualiser hears the guitar's input), and says what to install. Even
realtime, the rig's output was late between once in 20 seconds and five
times in 15 seconds when measured (on a busy test machine, not on the rig),
and each time is a cycle the rig did not finish: if you
would rather not have that at all, start the rig with
`sushi-rig up --no-visualiser-tap`, and `restart` and switching rigs keep
that choice; or turn the visualiser off. You can
check by hand too: `ps -L -o tid,cls,rtprio,comm -p "$(pgrep -x pipewire-pulse)"`
should show a thread (`pw-data-loop`) with `FF` in the `CLS` column.

### The looks

Thirteen, all made for the rig. **Embers**, **Tide** and **Bloom** are the
soft, colourful ones. **Tunnel**, **Shutter**, **Smoke**, **Mirror**, **Storm**
and **Eclipse** are stark: black and white or a single colour, with hard
edges, deep zooms and smoke. Some of them flash on a loud attack, never more
than twice in any second. **Bars**, **Curve**, **Aurora** and **Mono bars**
are like an equaliser's display, and show what frequencies you are playing.

### Reading the equaliser looks

Bars, Curve and Aurora all use the same frequency scale and the same colours,
so once you learn them, they read the same in all three. Low notes are on the left and
high ones on the right, and each octave takes the same width: there are eight,
from almost an octave below the low E on the left to 12 kHz on the right. There are no
numbers on screen. Where a colour is lit, and how bright, tells you what is sounding:

- **deep red**: the lowest notes: the low E and drop tunings, boom and thump.
- **red**: the low strings' fundamentals.
- **orange**: low-mids, mud, and the high strings' open notes.
- **yellow**: boxiness, and notes high up the neck.
- **green**: the mids: honk and nasal tones.
- **cyan**: upper mids: bite, where a guitar cuts through a band.
- **blue**: presence: pick attack and edge, where fizz starts.
- **violet**: fizz, hiss and air.

In **Bars**, each colour is a block of six bars with a wider gap between
blocks. A small cap above each bar holds its peak for a moment, then falls
back slowly. **Curve** is a single glowing line, with faint lines at each
octave's edge. In **Aurora** a note you hold builds up a haze in its colour
that stays a few seconds after it stops, so a build-up you keep hitting, such
as mud in orange, shows as a glow that will not go. A picked note flickers
and is gone. Faint marks along the bottom show where each octave starts.
**Mono bars** is Bars in one colour, without the colour map.

The display rescales to the loudest part, so it reads the same whatever your
level is. It shows which parts are louder than the others, not how loud you are.

## If something goes wrong

- **A box appears beside the rig's name saying something "exited".** A part of the rig has
  stopped. The box says which part; hover over it for what it means for the sound. Nothing
  restarts by itself: see [When something's wrong](troubleshooting.md#a-part-of-the-rig-has-stopped).
- **XRUNS is rising, or the sound crackles.** See
  [When something's wrong](troubleshooting.md#crackles-and-dropouts).
- **The bar at the top says "Not switched to".** The agent refused, or the switch failed,
  and the bar at the top gives the reason. The rig that was playing is left playing where
  that is possible.
- **The top reads "Agent not answering".** The agent has stopped. The rig itself
  may well still be playing. Start the agent again: see
  [Getting started](getting-started.md).
