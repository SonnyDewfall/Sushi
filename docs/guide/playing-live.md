# Playing live

The desk is made to be played from: everything you reach for mid-song is
always in the same place, and what could change the rig's shape by accident
is held while you play. This guide covers what is on the desk, **Play** and
**Edit**, the tuner, **Mute**, live mode, switching rigs, pedals, and the
visualiser.
Setlists have a guide of their own: [Setlists](setlists.md).

To reach the page from a phone, see
[Getting started](getting-started.md#use-your-phone-as-well), and away from
home [Playing out](playing-out.md).

![The desk at a laptop's size, in Play: the rig electric_board up for 12 minutes, the tuner reading A4 8 cents flat, the setlist friday on its first song, Record ready for take 01, the board channel's three plugins in the rack and the board and vocal faders in the mix](img/desk.png)

## What is on the desk

Nothing on the desk moves. Every plate and key keeps its place and size
whatever happens; only words, lights and values change. Along the top:

- **RIG**: **Start** or **Stop**, the rig's name with whether it is up and for
  how long, and **Save**. Press the name to open the **Rigs** tab.
- **STATUS**: six lamps, **Agent**, **Engine**, **Amp**, **Links**,
  **Pedals** and **Record**. Green is up and well, red is something wrong,
  dark is off or not known. Hover over one for the detail. Press **Pedals**
  to open the **Pedals** tab.
- **LOAD**: how much of its time budget the rig is using, and **xruns**, how
  many times the sound has dropped out since you opened the page. Near 100%
  the sound starts to break up. Press it to open **Help**.
- **MASTER**: the overall volume ([Mixing](mixing.md)).
- **MUTE**: see [Mute](#mute).
- **MODE**: **Play** and **Edit** ([below](#play-and-edit)).

Under them, the **message line**, with **Undo** at its right
([Shaping a sound](shaping-a-sound.md#take-a-change-back)). Press the line
to open **Messages**: everything said, whole, newest first.

Down the left, **TUNER** ([Tune](#tune)), **SONG** ([Setlists](setlists.md))
and **RECORD** ([Recording](recording.md)). In the middle, the **RACK**: a
tab for each channel and one for **Master**, and the open tab's plugins, one
unit each ([Shaping a sound](shaping-a-sound.md)). On the right, the **MIX**:
a fader for each channel ([Mixing](mixing.md)).

On a phone the same plates are stacked in one column, in the order you reach
for them: the rig, its status, the load and master, the mode, then the song,
the tuner, record, the rack and the mix. The message line, **Undo** and
**Mute** stay at the top of the screen.

## Play and Edit

The **MODE** plate's two keys; the lit one is the mode the page is in.

- **Play** is for playing. Everything you reach for mid-song works: a
  plugin's dials and its light, **Mute**, **MASTER**, **Undo**, **Record**,
  the tuner, **Next** and **Back**, **Go** on a song, **Save**, **Start** and
  **Stop**. Every tab of the panel opens, since looking changes nothing.
- **Edit** is for building. In Play these are held: adding, removing or
  moving a plugin, its other controls (**More**), a pedal's assignment, the
  amp's model, a channel's volume and its **More**, switching rig from the
  **Rigs** tab, a setlist's edits, **New rig**, **Delete**, and the **Save
  as** and **Revert** keys. **Save as…** and **Revert…** themselves open in
  Play, since looking changes nothing.

A key Play holds stays where it is, faded. Press it and nothing happens: the
message line says **Edit first**, and hovering over the key says why it is
held.

To go into Edit, press **Edit** twice. The first press turns the key to
**Edit?** and the line says "Press Edit again to edit"; press again within a
few seconds. Back to **Play** is one press.

The page opens in Play unless this browser was left in Edit. Each browser
keeps its own mode, so editing on the laptop leaves the phone in Play. And
it is only this page's mode: it does not stop a pedal, or another device in
Edit, from changing the rig.

## Tune

The rig has a tuner built in, always on: it listens to the guitar straight
from the interface, **before the amp and every effect**, so a drive or a
chorus never confuses it. The **TUNER** plate shows the **note** you are
playing, big, with its octave (**A** and **4**), how far off it is in
**cents** (**+3¢** is sharp, **−22¢** flat; a cent is a hundredth of a
semitone) with a word, **In tune**, **Flat** or **Sharp**, and a **needle**
over −50 to +50 cents that sits in the box in the middle when you are in
tune. Within 3 cents it is **green**; further off, **amber**. With nothing
played it says **No note**, greyed. The note is named against A at 440 Hz.

To tune quietly, press **D** on the board or **Mute** on the page: the
monitors go silent, your takes keep recording, and the tuner reads on in its
place.

A rig with no guitar channel has no tuner, and the plate says **No tuner**. A
rig started before the tuner existed shows none until it is restarted. It has
not yet been tried with a real guitar on the rig (#58).

## Turn an effect on or off

Each unit in the rack has a round **light** at its right end. Press it to
switch the plugin off without removing it (**bypass**), and again to switch
it back on. The light glows while the plugin is on; off, the unit's name and
dials fade, and it stays where it is. The light works in Play and in Edit.

## Mute

**Mute**, on the **MUTE** plate (at the top right on a phone), silences
everything you hear from the monitors. The key lights red, the message line
says **Muted**, and **MASTER** is greyed. Press it again and the sound comes
back: the line says **Unmuted**. It works in Play and in Edit, with one press
each way.

Takes keep recording every channel while muted, so you can mute, change
guitar, move on a song and unmute. It stays muted through a rig switch and a
restart, until **Mute** or **D** brings it back. A channel you had turned off
on its own stays off after it. It is not an **Undo** step.

## Live mode

Live mode turns recording off for the night and leaves the sound exactly as
it is. Its switch is **Live**, at the top of the set-up screens: open the
**Rigs** tab and press **Set up inputs and devices…**. The key reads **Off**;
press it and it lights and reads **On**. Press it again to turn it off.

While it is on:

- **RECORD** reads **Live mode** and its key is held: hovering over it says
  **Live mode is on: takes are off**. The **Record** lamp is dark, not
  red, since live mode is something you chose, not something wrong. Its
  word is **live mode**, and nothing stands on the message line for it.
  (If the laptop could not save that live mode is on, or the rig has no
  recorder running at all, the lamp is red and says why.)
- A take that was recording when you turned it on is stopped and finished
  first, and kept. If stopping it went wrong, the message line says so in
  red, with what the recorder said.
- It stays on through stopping, starting and switching rigs, and through a
  restart of the laptop, until you turn it off.

It works in Play and in Edit, with one press each way, and it is not an
**Undo** step: press **Live** again instead. If it was turned on or off
somewhere else (another phone, or `curl` on the laptop), the key shows it
within a second or two.

If a press is refused, the message line says **Not changed: live mode on**
(or off), and hovering over the line says why. If the agent does not answer
within 30 seconds, or the connection drops, the line says **Not confirmed:
live mode on**: the press may or may not have landed, and the key shows what
the agent says next.

## Switch to another rig

1. Go into Edit (above).
2. Press the rig's name, on the **RIG** plate. The **Rigs** tab opens over
   the rack, with every rig. The one playing says **Up now**.
3. Press **Switch** beside the rig you want. The key turns red and reads
   **Switch?**, and the line says "Press Switch again to switch to clean".
4. Press it again within eight seconds. Leave it, and it lets go.

It asks because a switch cannot be undone: **it throws away unsaved
changes**. If you have turned dials you want to keep, save first: see
[Saving and going back](saving.md).

The line then says **Switched to** and the rig's name; hover over it for how.
"live in 0.4 s: Sushi was not restarted" means the change was made without
restarting anything: on the rig this took about a second or less, with no
click or gap heard. Otherwise the rig had to stop and start again, which is
about five seconds of silence. That happens when the two rigs differ in ways
that cannot be changed on the fly: different channels, a different amp model,
or an amp on one and not the other.

A switch between rigs whose channels differ still restarts. What can change
on the fly since #428 is a channel added to the rig that is up, or taken out
of it: the agent's `POST /rig/channels/add` and the desk's **Remove**, where
the rest allows ([Building a rig](building-a-rig.md)). A channel added that
way reaches the mix one chunk (64 samples, 1.3 ms at 48 kHz) later than the
channels the rig started with, until the rig next starts
([the agent](../reference/agent.md#adding-and-removing-a-channel-live)).

In Play, a rig is changed from the board, with **C**, or by a song: **Go**,
**Next** and **Back** switch to a song's rig with one press, in Play too
([Setlists](setlists.md)).

With no rig up, the **Rigs** tab offers **Start** beside each rig instead,
which works in Play.

If a take is recording when you switch, the take is finished first (not yet
tried on the rig).

## Pedals

A rig can be set up to answer a MIDI pedal or pad controller: a footswitch or
pad that switches one effect, or one channel, on and off, an expression pedal
that sweeps a knob, rides a channel's volume or fades from one channel to
another, and program changes that switch rigs. The pedal itself is described
once, in the machine's file; what each of its controls does on a rig is the
rig's own, and is assigned on the desk (below), or written into the rig's
file by hand. The details are in [MIDI](../reference/midi.md).

The pedalboard is a Line 6 FBV Express MkII, with four footswitches, a pedal
and a toe switch under the pedal:

- **C is Next**: on to the next rig, in the order of the rig list, on every
  rig. From the last rig it goes round to the first. A step may restart the
  rig, which is about five seconds of silence. A press while a switch is
  still running is ignored rather than saved up, so press again once the rig
  is playing. While a setlist is playing, C goes on to its next song instead
  ([Setlists](setlists.md)).
- **D is Mute all**: one press mutes everything you hear from the monitors,
  the next brings it back, as the page's **Mute** does ([Mute](#mute)).
- **A and B** each turn an effect or a channel on and off, as assigned on each
  rig. One press turns it on, the next turns it off. A channel turned off is
  silent in the monitors; its own recording (its stem) still has it. **Undo**
  takes a press back, as it does a press on the page.
- **The pedal** sweeps a knob, or rides a channel's volume, as assigned on
  each rig. On a volume, the heel is silent and the toe is the channel's own level,
  never louder; half way is about 20 dB quieter. The heel is anywhere the pedal
  reads 20 or less, so a foot that has just come to rest there is silent too.
  The silence at the heel needs the agent running: without it the heel is
  quiet, not silent. It cannot ride the master volume.
- **C and D always do their jobs**, on every rig: a job beats a rig's own
  pedal map. A rig cannot give C or D something else to do, so a song is never
  left without a way on, or a way to mute, from the board. The jobs are the
  machine's file's, and that is the one place to change them. A rig file
  written before this that gave C or D something still plays, without that
  line: the **Pedals** tab shows **Old line** under C (or D), with **Drop**,
  which takes the line out of the rig's file. **Undo** puts it back.
- **The toe switch** (press hard at the toe; it is stiff) flips the pedal
  between its Vol and Wah lights, and the two are separate pedals to the rig:
  `pedal` in Vol and `wah` in Wah, each assigned on its own. So the pedal can
  ride a volume in one mode and sweep a filter in the other. The toe switch is
  a switch too (`toe`): an effect assigned to it is on in Wah and off in Vol,
  so one click can bring in a wah and hand the pedal to it.

### Assign a pedal

Assigning is held in Play: go into Edit first.

**To an effect:** each unit in the rack has a round **pedal key** with a gear
on it, beside its light. The gear is grey while no pedal control works the
plugin, and lit while one does. Press it and a small panel opens under the
unit:

- **On/off**: the footswitch that turns the plugin on and off;
- **Pedal sweeps**: which of the plugin's controls the pedal sweeps. With a
  wah control on the board, a **Wah sweeps** row follows: one row for each
  control that sweeps.

![The rack with the overdrive's pedal key pressed: a small panel under it with On/off set to A, and Pedal sweeps and Wah sweeps set to none](img/pedals.png)

The same two are at the foot of the plugin's **More** panel, under
**Pedal**.

**To a channel:** press **More** under the channel's fader, in the **MIX**
plate. Its panel has, under **Pedal**:

- **On/off**: the footswitch that turns the whole channel on and off;
- **Volume**: the pedal rides the channel's volume;
- **Blend** and **With**, where the rig plays two channels or more (below).

Pick a control from the list, or **none** to take it off again. Only the
controls that can do that are offered: footswitches for on/off, the pedal for
a volume or a sweep. C and D are listed with their jobs, **C · Next** and
**D · Mute all**, greyed out: they cannot be picked, since their jobs win on
every rig. A control that already does something else on this rig says what,
such as "B (now vocal on/off)": pick it and it moves, since a control does
one thing on a rig. **Undo** puts it back where it was.

**Blend: one pedal fading from one channel to another.** In a channel's
panel, **Blend** is the pedal and **With** the other channel (the only other
one is picked already; the master is never offered). Pick both and the blend
is on: at the heel you hear this channel alone, at the toe the other alone,
each at its own level at its loudest, so the blend keeps your mix. In between
it is an even crossfade: half way down the pedal both channels are 3 dB under
their levels, so the two together stay as loud as either alone, and each
fades to silence only at the far end. It plays through the agent, which sets
both channels' volumes as the pedal moves; with the agent not running a blend
does nothing. The crossfade follows the pedal's travel as the machine's file
gives it, so at a heel resting below that travel the other channel is silent.
**Swap** turns it round, the other channel at the heel. **none** in
**Blend** takes it off. A channel's volume has one driver: a channel the
pedal already rides (**Volume**), or that is in another blend, is refused,
and the line says why.

**Where each channel fades.** While a channel is in a blend, a narrow lane
beside its fader is the pedal's travel, heel at the foot and toe at the top,
and carries two small handles: its **cuffs**. The heel's channel plays at its
level up to its first cuff, fades out between the two and is silent past the
second; the toe's channel is silent up to its first, fades in between and is
at its level past the second. Drag a cuff, or tab to it and use the arrow
keys, 1% a press; its percent shows while you drag, hover or focus it. Let go
and it plays at once, with no restart, and **Undo** puts it back, one drag at
a time. Each channel's cuffs are its own: the two fades can overlap, or leave
a gap where neither plays. **Even**, beside **Swap**, puts both back to the
whole travel, and its tip says where the two meet: "Both play between 30% and
60%", or "A gap: neither plays between 40% and 60%". **Swap** mirrors the
cuffs with the blend, so it sounds the same from the other end. In Play the
cuffs are held, like the faders. In the rig file they are `fades:` on the
blend's line.

What you assign is written into the running rig's file, keeping the file's
comments, and not committed. A footswitch on an effect or a channel works at
once. The pedal on a volume or a knob is tried at once too; where it cannot
be, the line says **Not playing yet**: the rig has to restart to play it.
Press **Stop** (it asks: press it again), then **Start**. That is about five
seconds of silence, and it drops changes you have not saved, so save first.
If you have unsaved changes, an assignment that needs the restart is refused
and the line says to save first. **Undo** takes an assignment back, as it
does any change.

The rig's file says which board its pedals are for. The first assignment on a
rig fills that in for you when the machine's file describes one board.

### What each control does, and whether the board is heard

The **Pedals** tab (press the **Pedals** lamp) lists each control of the
board and what it does on this rig: for example **A** board/overdrive
on/off, **B** vocal on/off, **C** Next and **D** Mute all (each marked
**Every rig**), **pedal** lead volume. Above the list, under **Device**, is
the board's name and its state:

- **listening**: the board is plugged in and the agent is reading it, and, on
  a rig where the pedal has a volume or a sweep, has linked it to Sushi,
  which is what those need;
- **listening, not linked**: the pedal has a volume or sweep on this rig, and
  the agent hears the board but Sushi does not, so footswitches work and the
  pedal's volume or sweep does not. Normal for a moment while a rig comes up;
  if it stays, hover over it to see why;
- **not connected**: it is not plugged in, and this rig does not need it;
- **waiting**: this rig has pedals assigned and the board is not plugged in.
  Plug it in and it is picked up at once.

A machine with no pedals described says **No pedals**. Each control has a light that comes on briefly whenever a
message from it arrives, and the pedal's row shows the last value it sent
(0 at the heel, 127 at the toe). Press each switch and rock the pedal to
check that the board is connected and sending: a control whose light never
comes on is not sending what the machine's file says. This is only a check:
pressing a control assigns nothing.

### Playing with them

If a pedal is riding or fading a channel, that channel's fader cannot be
moved from the page: the line says so when you touch it. To change how loud
the toe is, change the channel's level in the rig's file and start the rig
again.

If the pedal is not plugged in, C and D do nothing and nothing is shown as
wrong, unless the rig's own pedal settings are for it: then the **Pedals**
tab says the rig is waiting for its pedal. Plug it in (or back in, if it was
knocked out mid-set) and it works at once, without restarting the rig.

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
[MIDI](../reference/midi.md#not-yet-verified-on-the-rig) lists them. The
desk's pedal keys and **Pedals** tab have been tried only against a
stand-in.

## The visualiser

Leave the laptop alone for half a minute while a rig is running and the page
turns into a visualisation that moves with your playing, like a screensaver.
Touch the screen, move the mouse or press a key and the page comes straight
back. That touch or key does nothing else: it will not press the key under
your finger.

It also shows by itself while a rig starts or restarts, such as a switch
that cannot happen live: the few seconds of silence. It does not listen
then, so it moves calmly on its own. The desk comes back as soon as the rig
is up, or at once if the start failed, so you see what went wrong.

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

On a laptop, the **Visualiser** key on the **LOAD** plate, beside the load,
shows it straight away. Faded, it cannot start here: hover over it for why,
or press it and the message line says.

Its settings are in the **Help** tab (press the load figures on the **LOAD**
plate), under **Visualiser**:

- **Visualiser**: switch it off, or on. This browser remembers.
- **Idle time**: how many seconds without a touch before it shows, 3 to 600.
  30 to start with. If this browser kept a time of its own before, it keeps it.
- **Show now**: try it straight away.
- **Input**: **Automatic** (the rig's output, else the guitar's input) or
  another input; **Channel**, which of a chosen input's channels it hears.
  An input you choose here wins whenever it is there.
- **Look**: **Random** to begin with: the looks come in a random order, each
  for half a minute to a minute, never the same one twice running, and each a
  little different in colour and movement every time it comes on. **Random,
  monochrome** keeps to the black-and-white and one-colour ones; **Random,
  equalisers** to the four that show the spectrum. Pick one by name to keep it
  on, say while you work on a sound.

The note under them says which input it heard, or, if it does not start, why:
no rig running, the window too narrow, the browser told not to use the
microphone (allow it again in the browser's site settings for this page), the
computer asking for reduced motion, or a browser that would draw it without
the graphics card. That last would take the processor the rig needs, so it
stays off.

**If the rig glitches while it is up, it stops.** If xruns rise while the
visualiser is listening, it goes, and the note says "Stopped: the rig
glitched while the visualiser was listening". If it was listening to the
rig's output, that is taken away at once too. It stays off until you reload
the page or switch **Visualiser** on again. The glitch may not have been its
doing, but it is not worth finding out on stage.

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

- **A lamp is red, and the line says something "exited".** A part of the rig
  has stopped. Nothing restarts by itself: see
  [When something's wrong](troubleshooting.md#a-part-of-the-rig-has-stopped).
- **xruns rise, or the sound crackles.** See
  [When something's wrong](troubleshooting.md#crackles-and-dropouts).
- **The line says "Not switched".** The agent refused, or the switch failed,
  and the line gives the reason. The rig that was playing is left playing
  where that is possible.
- **The line says "Edit first".** The key you pressed is held in Play: see
  [Play and Edit](#play-and-edit).
- **The RIG plate reads "Not answering".** The agent has stopped. The rig itself
  may well still be playing. Start the agent again: see
  [Getting started](getting-started.md).
