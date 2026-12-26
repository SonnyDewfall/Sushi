# Shaping a sound

This is how you change what the rig sounds like: pick a channel, turn a
plugin's dials, open all its controls, switch it off and on, add a plugin or
take one out, change its place in the chain, set the amp, and take a change
back. All of it is in the **RACK**, the middle of the desk.

A **plugin** is one effect: a compressor, an overdrive, a delay. A channel's
plugins sit one under another, in the order the sound passes through them;
that is its **chain**. Each plugin is a **unit** in the rack, like a piece of
gear screwed into a real one.

Every change is heard at once. None of it is kept until you save: see
[Saving and going back](saving.md).

## Pick the channel to work on

The rack shows one channel's chain at a time. Above it is a row of tabs: one
for each channel, named as the channel is, then **Master**, the chain the
finished mix passes through. **Master** ends with the rig's **Limiter**, which
is always last: anything you add to the master goes in front of it (see
[Mixing](mixing.md#what-each-one-changes)).

- Press a tab to see that channel's plugins.
- Or press a channel's name in the **MIX** plate: it opens the same tab. The
  name of the channel open in the rack is underlined there.

Changing tab changes only what you see: every channel keeps playing, and it
works in Play. The page remembers the tab you were on, on that device.

## The units

Each unit, from left to right:

- its **ears**, the handles at each end, for moving it (below);
- its **name**, and under it the plugin it is, such as **GxTubeScreamer**;
  a name too long for the unit ends in **…**: hover over it for all of it;
- up to **three dials**, each with its value and its name beside it;
- **More**, which opens all its controls;
- **×**, which takes it out;
- the **pedal key**, with a gear, for a pedal on it
  ([Playing live](playing-live.md#assign-a-pedal));
- its **light**, which switches it on and off.

The rack has room for eight units. Fewer leave blank plates; more scroll
inside the rack, and the tab row says **+2 more** (or however many are out of
sight).

## Turn a dial

The three dials on a unit are the ones you reach for most. Change one in any
of these ways:

- **Drag** it up or down (on a phone, sideways). Hold Shift, or put a second
  finger down, to move ten times more finely.
- **Scroll** with the wheel or trackpad over it.
- **Keys**: press the dial, then use the arrow keys for a step, Page Up and
  Page Down for ten, Home and End for the ends.

Dials work in Play and in Edit. Values are shown in each plugin's own range;
the value beside a dial is the number alone, and hovering over it gives the
unit too.

## Open all of a plugin's controls: More

Press **More** on a unit. A panel opens over the rack with all the plugin's
controls, in groups, whether the plugin is on or off. The rack's other units
stay in sight to the right.

![The desk in Edit with the overdrive's More pressed: a panel over the rack headed overdrive, with its light and Close, the Drive and Tone dials under Drive and tone, and Level under Output](img/shaping-a-sound.png)

In the panel each dial has its value as a field: click it, type a value and
press Enter. Some controls are switches, which you press, and some are lists,
which you pick from. The panel's own light works as the unit's does. **Close**,
**More** again, or Escape closes it; **More** on another unit switches it to
that plugin.

More is held in Play: go into Edit first
([Play and Edit](playing-live.md#play-and-edit)).

Each reverb has a **Mix**: how much reverb you hear against the dry guitar.
The room's runs from 0 (dry) to 1 (only the room). The hall's runs from 0 %
to 100 % and moves three of the plugin's own levels together; **Undo** takes
a turn of it back as it does any dial's. Even at 100 % the hall keeps a
smeared copy of the guitar, which the plugin has no control for. A hall saved
before Mix existed may not be on its curve: Mix shows the nearest setting,
nothing changes until you turn it, and then each level moves on from where it
was, reaching the curve's own levels at 0 % and 100 %. The shimmer reverb and
the tape echo have a Mix too, of their own kind: see
[Tremolo, flanger, tape echo and shimmer](effects.md).

A plugin with a profile shows the controls its profile chose. If it hides
some, **All** shows them too, by the plugin's own names; press it again to
hide them. A plugin with no profile shows every control it has, in a plain
list. A dial with a very wide range there, such as a frequency from 20 Hz to
20 kHz, turns evenly by ratio, so the low end is not squeezed into the first
bit of the turn.

## Switch a plugin off and on

Press the round **light** at the right of the unit. This is **bypass**: it
switches the effect off without removing it. The light glows while the effect
is on. Off, the unit's name and dials fade, and it keeps its place, so the
rack still reads as the path the sound takes. You can still turn its dials,
or open **More**, to set it up before you bring it in.

The light works in Play and in Edit. The same happens whoever does the
switching: a pedal, or another phone or laptop. Within a second the light
changes on every device.

## Add a plugin

1. Go into Edit.
2. Open the tab of the channel it goes on, and press **Add**, at the right of
   the tabs. The **Plugins** tab opens over the rack, headed **Add to** and
   the channel, such as **Add to board**.
3. Choose where it goes, in the list at the left: **At the start**, or
   **After** a plugin. It starts at the end of the chain.
4. Find the plugin. The plugins are in groups by what each does: **Drive**,
   **Mod**, **Delay**, **Reverb**, **Dynamics**, **EQ**, and **Other** for the
   rest. Or type into **Search**: a word from the plugin's name, or a group's
   name such as "reverb".
5. Press **Add** beside it. The line says **Added** and the plugin's name, and
   it is in the chain, switched on, at its own starting settings. You hear it
   at once. The tab stays open, for another.

![The Plugins tab opened by Add: Add to board, After delay chosen, the Search field, then the plugins in groups, each with its name, its folder and Add: GxTubeScreamer under Drive marked Narrows, GxChorus-Stereo under Mod, MDA Delay under Delay, MVerb under Reverb](img/add-a-plugin.png)

Under each plugin's name is the folder it comes from on the rig. **Mono**
beside it means it works on one side only. **Narrows** means that, at the
place you chose, it would flatten a stereo plugin's width: hover over it for
which. Put it earlier in the chain to avoid that.

The page gives the new plugin a name of its own, from its name in the
library: "MDA Delay" becomes **mda_delay**, and a second one **mda_delay_2**.

**Close**, Escape or **Add** again closes the tab. In Play the rack's **Add**
is held; the **Plugins** tab can still be opened from the panel's other tabs,
to look through, but every **Add** in it is held.

## Take a plugin out

1. Go into Edit.
2. Press **×** on the unit. It goes at once, with no question.

The plugin and its settings leave the chain. **Undo** puts it back where it
was, with the settings it had.

## Move a plugin along its chain

1. Go into Edit.
2. Take the unit by one of its **ears**, the handles at either end, and drag
   it up or down. The others make room. Let go where it should be. Escape, or
   letting go outside the rack, puts it back.

With the keyboard: press the left ear, then ArrowUp or ArrowDown moves it a
place. One drag is one **Undo** step, however many places it moved.

A plugin marked **mono** has a hidden partner that copies its sound to both
sides. It always moves with it, and is added and taken out with it, so you
never see it.

## The short dip when the chain changes

When you add, take out or move a plugin, the whole rig goes quiet for a
moment, a few hundredths of a second, and comes back at the level it was.
Changing a chain while it plays can make a pop; the dip hides it. Switching to
another rig does the same once, while its plugins change.

- Dials, the light and the volumes never dip.
- The **MASTER** fader does not move during the dip, and a dip never counts as
  a change: Undo and Save do not see it.
- If you move **MASTER** during a dip, your new level is the one you end up
  with.

The dip has been tried only against a stand-in for the rig, not heard on the
rig itself.

## When the rig is too busy to add a plugin

Before a plugin goes in, the rig checks how hard the computer is working, the
figure on the **LOAD** plate. Above 80 %, one more plugin could make the sound
drop out, so the add is refused, and the line says **Not added**; hover over
it for how busy the rig is. Switch off or take out a plugin you are not using,
then add again. If the load cannot be read, the plugin is added anyway.

## Set the amp

The amp is a unit of its own at the top of one tab: the channel the guitar
plays through, because the amp comes before that channel's effects. It reads
**Amp** over the model's name, and has two dials, **Input** and **Output**,
its levels in dB. It has no **×**, no pedal key and no ears: the rig puts it
there, and nothing on the desk moves it. Its light only shows whether the amp
is playing its model; it has nothing to press. The dials work in Play.

Press its **More** (in Edit) for the rest:

![The amp's panel: Amp · Clean Room, with its light and Close; under Model the model list showing Clean Room and Load; Model notes; under Levels the Input Lvl and Output Lvl dials, and Quality 1.00](img/amp.png)

- **Model** changes which amp is playing:
  1. Pick a model from the list.
  2. Press **Load**. It turns red and reads **Restart?**, and the line says
     what a second press does.
  3. Press it again.

  The sound cuts out for a moment while the amp restarts (a little over a
  second on the rig); the rest of the rig keeps running.
- **Model notes** opens what is known about the model.
- **Input Lvl** and **Output Lvl** are the same levels as the unit's dials,
  each with a value to type.
- **Quality** is shown but cannot be changed here. It trades computer effort
  for accuracy, not tone.

The values are what the page last sent the amp: it cannot be asked what it is
set to.

If the **Amp** lamp is red and says the amp is **not wired**, the amp is
running but the guitar is not going through it, so you hear it dry. Hover over
the lamp to see which link is missing. Stop the rig and start it again; if it
still says so, check the patchbay and the machine file. If the amp stopped,
the line says **Amp exited · Stop, then Start**, and the channel's tab is
marked.

**A rig with no amp playing** has no amp unit. Where its file has an amp but
it was started without one, or its file has none, the channel the amp would
play in front of has it in its panel (press **More** under its fader, in the
**MIX** plate), under **Amp**:

- **Amp on** starts the rig again with the file's amp;
- **Add amp**, with a model chosen, writes an amp into the rig's file, its
  levels at their defaults, and starts the rig again with it.

Each asks **Restart?** on its own key first, since the whole rig restarts and
the sound cuts out for a few seconds. If you have changes you have not saved,
it asks again, **Drop?**: a press then drops them. **Undo** takes an added amp
out again. Switching to another rig also brings the amp back if that rig has
one.

A rig file edited by hand to an empty `amp:` (nothing after it, or `amp: {}`)
is refused, saying its amp is empty. **Add amp** puts a real amp in
its place. For a rig with no amp, leave `amp:` out of the file.

When you load a channel from a rig that has an amp onto a rig that has none,
the channel's panel also offers **With amp** beside **Load** (see
[Use a channel from another rig](channel-from-another-rig.md)).

Amp on, Add amp, With amp and the **not wired** check have not yet been tried
on the rig itself, only against a stand-in.

### An amp per channel

A rig can give each channel an amp of its own instead of one shared amp
(you choose which in **Set up**, under **Amps**). Then each channel with an
amp has its own amp unit at the top of its own tab, read **board's amp:
Clean Room** and so on when you hover over it, with its own **Input** and
**Output** dials and its own **More**. Its panel is the shared amp's: pick a
model, press **Load**, and press it again at **Restart?**. Only that
channel's amp restarts: that channel goes quiet for a moment, and the other
channels keep playing. The line says which channel's amp it was.

Each strip in the **MIX** plate says whether its channel plays through an
amp: **Amp** at the top right of its fader, or **Dry** for a channel with
none. A rig with no amp at all shows neither.

In a channel's panel (its **More**), **Amp** says what the rig's file gives
that channel, with **Add amp** or **Remove amp**:

- **With one shared amp**, **Remove amp** takes the channel out from behind
  it, so it plays dry while the others on that input stay behind it; **Add
  amp** puts it back. A channel on another input cannot be put behind the
  shared amp: the key says so, and **Set up** can give the rig an amp per
  channel instead.
- **With an amp per channel**, **Add amp** gives the channel an amp of its
  own: choose its model first. **Remove amp** takes it out, and the channel
  plays dry. Each amp is another copy of NAM running; what that costs the
  laptop has not been measured yet.

Each changes the rig's file at once, as **Apply** does for an input, and
**Undo** takes it back. The rig keeps playing as it was until you press
**Reload**, which plays the file: an amp added or removed restarts the rig,
and the sound stops for a few seconds.
Until then the panel says **Reload** beside what the file has.

None of this has been tried on the rig itself yet, only against a stand-in.

## Take a change back

**Undo** is at the right end of the message line. Hover over it (or
long-press on a phone) to see what it would take back, for example **Undo
overdrive Drive**. Press it to put that change back; the line says
**Undone:** and the change. Press again for the one before, up to 50 changes
back.

- It takes back dials, lights, moves, plugins added or taken out, volumes,
  the amp's levels and its model, newest first. One drag of a dial or fader is
  one change. A plugin added goes again; a plugin taken out comes back where
  it was, with its settings.
- It takes back the rest too: a rig deleted, an input changed, a channel
  moved or removed, a pedal assigned, a setlist's edits, a **Save** (the file
  goes back to how it was, and the changes count as unsaved again) and a
  **Revert**.
- Where taking a change back restarts the rig, or drops changes you have not
  saved, **Undo** asks on its own key: it turns red and reads **Undo?**, and
  the line says what a second press does, such as "Undo again restarts the
  rig". Press again within eight seconds, or leave it.
- In Play it takes back what you play with (dials, lights, volumes) and holds
  the rest, such as a plugin moved: hover over it for why.
- It remembers until the agent restarts, so reloading the page keeps it, and
  your phone and laptop share it.
- There is no redo. A rig switch, a song change and **Mute** are not steps.
  A **Save as** is one that cannot be taken back: **Undo** then says
  **Can't undo**.
- **A rig switch, a stop or a start ends the steps before it that changed
  what played** (dials, lights, plugins added or moved): they were made to
  another run. What changed a file (a save, a rig deleted, an input changed)
  stays, and Undo goes on to it.
- If something cannot be taken back (it has changed since, or a rig of that
  name is there again), hovering over **Undo** says **Can't undo** and why.
  Pressing it then gives up on that change, and the next press goes on to the
  one before.

Undo has not yet been tried on the rig itself, only against a stand-in.

Adding, taking out and moving plugins count as unsaved changes, the same as a
dial: see [Saving and going back](saving.md).

## If something goes wrong

- **The line says "Edit first".** What you pressed is held in Play: see
  [Play and Edit](playing-live.md#play-and-edit).
- **A dial or key is marked, and the line starts "Not changed".** The agent
  would not make the change; hover over the line for the reason, or press it
  to open **Messages**.
- **A tab is marked.** Something behind it needs a look: the amp on it has
  stopped, or its models cannot be listed. Hover over the tab, or open it.
- **A plugin you expected is not in the rack.** It is on another channel's
  tab, or past the eighth unit: scroll the rack.
- **The line starts "Not added".** The rig would not take that plugin; hover
  over it for why. If it says the rig is using a percentage, the rig is too
  busy for one more: see
  [When the rig is too busy to add a plugin](#when-the-rig-is-too-busy-to-add-a-plugin).
- **An Add in the Plugins tab is faded, and a press says "Can't add".** That
  plugin cannot go in a chain at all, or not now: hover over it for why. The amp, for one, has its
  own unit.
- **The Plugins tab says "Rig changed", and its Adds are faded.** The rig
  was switched or restarted while the tab was open. Close it and press **Add** again: it adds
  only to the rig it was opened on.
- **The Plugins tab says "Place gone", and its Adds are faded.** The plugin
  you were adding after was
  taken out, from another phone or laptop. Choose another place.
- **The sound went away after a plugin was added, taken out or moved, and
  MASTER reads −∞.** The dip could not put the level back. Set **MASTER**
  again.
- **The line starts "Amp model not changed".** The model did not load; hover
  over it for whether the previous model was brought back. If it was not, see
  [When something's wrong](troubleshooting.md#a-part-of-the-rig-has-stopped).
