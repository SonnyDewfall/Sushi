# Building a rig

This is how you make a new rig, change which input a channel listens to,
change the order of the channels, remove a channel, play a change to the
rig's file, and delete a rig you no longer play.

A **rig** is one saved setup. A **channel** is one input with its own effects: a
guitar, a microphone. A rig has between one and three channels, and they all mix
into one **master** that goes to the monitors.

All of this is held in Play: go into Edit first
([Play and Edit](playing-live.md#play-and-edit)).

## Make a new rig

1. Press the rig's name on the **RIG** plate. The **Rigs** tab opens.
2. Press **New rig**. A form opens under it (the key now reads **Close
   form**; what you have typed is kept if you close it).
3. Type a name under **Rig name**, such as `two-guitars`. Names are lowercase
   letters, digits, `-` and `_`. The line under the box tells you the file it
   will write, or what is wrong with the name.
4. Fill in **Channel 1**:
   - its **name**: what to call it, such as `guitar`. This name is also
     the name of its file in a recording.
   - **Input**: where it listens. Each choice is an input's name and the socket
     behind it, such as `guitar-in` or `vocal-in`.
   - **Width**: **mono** for one socket, **stereo** for a pair. If an input
     cannot give one of them, that choice is greyed out; hover over it for why.
   - **Start from**: leave it at **Nothing: an empty chain** for a channel with
     no effects, or pick a channel of another rig, listed as `rig / channel`,
     to copy its effects and its volume
     ([Use a channel from another rig](channel-from-another-rig.md)).
5. For another channel, press **Add channel** and fill it in the same way.
   Each channel then has a key to take it out again, **Remove channel 1**,
   **Remove channel 2** and so on. Beside **Channels**, **1 of at most 3**
   says how many you have.
6. Press **Create**.

<img src="img/new-rig.png" alt="The Rigs tab with New rig's form open over the rack: Close form, Save as… and Revert… in a row; Rig name with two-guitars typed; Channels, 1 of at most 3; Channel 1 with its Name guitar, Input guitar-in · iface:capture_AUX0, Width mono and Start from Nothing: an empty chain; then Add channel and Create two-guitars" width="480">

The line says **Made** and the rig's name; hover over it for the file and
what git thinks of it. The new rig is in the list under the form: press
**Switch** beside it (twice: it asks, as a switch always does), or **Start**
if no rig is up.

A rig with a channel on `guitar-in` gets the guitar's tuner by itself: you
do not add it, and it is not in the rig's file
([Tune](playing-live.md#tune)).

## A channel's panel

Everything else about a channel is in its panel. Press **More** under the
channel's fader, in the **MIX** plate. The panel opens over the rack:

![The vocal channel's panel over the rack: Input, with vocal-in · mono, Apply, and the Input and Width lists; Order, with Left and Right; Reload, saying No change; Load, with From, Load and With amp; Remove, saying vocal · 1 plugin; and Pedal, with On/off and Volume](img/channel.png)

**Close**, **More** again or Escape closes it.

## Change a channel's input

1. Save first if you have unsaved changes: the rig plays a new input only
   once it restarts from its file, which would drop them.
2. In the channel's panel, under **Input**, the box says what it listens to
   now, such as **vocal-in · mono**. Pick the new **Input**, and the
   **Width** if that changes too.
3. Press **Apply**. The line says **Changed** and the channel's input.
4. The channel is changed in the rig's file but not yet in the sound: an input
   is wired only when the rig starts. Press **Reload** (below) to play it.
   **Undo** puts the old input back.

## Change the order of the channels

The channels' order is their order in the rig's file, left to right in the
**MIX** plate.

1. Save first, as above.
2. In the channel's panel, under **Order**, press **Left** or **Right**. The
   first channel's **Left** and the last one's **Right** are faded: pressing
   one says **First** or **Last** on the message line, and does nothing.
3. The channel and its comments moved in the rig's file, and nothing else in
   it changed. A channel's place is its place in the sound engine, so moving
   one is never played live: press **Reload** (below) to play it. **Undo**
   moves it back.

## Play a change to the rig's file: Reload

When the rig's file no longer says what is playing (after a change of input
or order, or after you edit the file by hand in a text editor), **Reload**,
in any channel's panel, plays it. The box beside it says what a reload would
do:

- **Live**: the reload plays the file with no gap: a plugin's settings, its
  on/off, a plugin added, removed or moved.
- **Restarts**: the rig has to restart to play it, which stops the sound for
  a few seconds: a channel added, removed or moved, an input changed, the
  pedals' map, the amp's model.
- **No change**: the file says what is playing. **Won't load**: the file does
  not load; hover over it for why, and fix the file.

Hover over the box for what would change. A live reload happens at once. One
that restarts asks on its own key first, **Restart?**, and one that would drop
unsaved changes asks **Drop?**: press again to go ahead, or leave it.
**Undo** puts the file and the sound back as they were before the reload.

## Remove a channel

1. In the channel's panel, under **Remove**, the box says what goes: the
   channel, how many plugins its chain has and, if any, how many pedal
   assignments name it (**MIDI**). Hover over it for each one by name.
2. Press **Remove**. It turns red and reads **Sure?**, and the line says
   "Press Remove again to remove vocal and its chain".
3. Press it again within eight seconds, or leave it to keep the channel.
4. Where the agent needs to know more, the key asks again: **Restart?** when
   the rig has to restart to lose the channel (the sound stops for a few
   seconds), **Drop?** when there are unsaved changes, or pedal assignments
   that name the channel (the line says which). Press again to go ahead.

The strip goes, and the line says **Removed** and the channel's name.
**Undo** puts the channel back, with its chain and its pedals; it asks first
where that needs a restart.

A rig's only channel cannot be removed: its **Remove** is faded, and
pressing it says **Last channel** on the message line. Hover over it for why.

## Add a channel

The desk has no way to add a channel to a rig that is up. Make a new rig
with the channels you want instead (**Start from** copies any channel of any
rig), or add the channel to the rig's file by hand
([The rig file](../reference/rig-file.md)) and press **Reload**.

## Delete a rig

1. In the **Rigs** tab, press **Delete** beside the rig. The rig that is
   playing has its **Delete** faded; hover over it for why: switch to another
   rig, or stop it, first.

The rig goes at once, with no question: the line says **Deleted** and its
name, and **Undo** puts it back. Undo is there after a reload too, and on
any other page of the same agent, until the agent restarts.

The file is not gone: it is moved into `config/rigs/.deleted/`, a folder the
page, the pedal numbers and git all leave alone. If the rig was committed to
git, `git checkout HEAD -- config/rigs/<name>.yaml` brings it back too.
A setlist with a song on that rig keeps the song, marked **Missing**
([Setlists](setlists.md#songs-whose-rig-has-gone)).

### Put a deleted rig back by hand

Each deleted rig is one file in `config/rigs/.deleted/`, named after the rig
and the moment it was deleted, in UTC: `clean` deleted at 10:15:02 on 16
November 2026 is `clean-20261116T101502Z.yaml`. A rig deleted twice in the same
second gets `-2`, `-3` before `.yaml`. To put one back, in the checkout on the
rig's laptop:

```sh
ls config/rigs/.deleted/
mv config/rigs/.deleted/clean-20261116T101502Z.yaml config/rigs/clean.yaml
```

Check first that there is no `config/rigs/clean.yaml` already: `mv` would
replace it. Reload the page to see the rig in the picker again. Leave the
folder's `.gitignore` where it is.

## Things that may surprise you

- **Moving a channel or changing an input needs the rig to restart**,
  which is a few seconds of silence. Nothing changes in the sound until you
  **Reload**. So does **removing** a channel, and putting it back with
  **Undo**. A setting changed by hand in the file reloads live.
- **A new channel with an empty chain has no effects.** Add them in the rack
  once the rig is running ([Shaping a sound](shaping-a-sound.md#add-a-plugin)),
  or use **Start from** to copy another channel's chain.
- **Two channels in one rig cannot both be copied from the same rig's
  channel.** Every plugin in a rig needs a name of its own, and a second copy
  would repeat the first's names. The page refuses it and says so. **Load**,
  in a channel's panel, names the plugins for the channel they land on instead
  ([Use a channel from another rig](channel-from-another-rig.md)).
- **Three channels is the most a rig can have.** Asking for a fourth is refused
  with the reason.
- **The inputs on offer come from the machine's own file**, which lists the
  sockets on this laptop's interface. The page never changes that file. If a
  rig needs an input it does not list, the refusal gives the lines to add to
  it by hand (hover over it, or open **Messages**) ([The machine file](../reference/machine-file.md)).
- **Nothing here is committed to git.** Hover over **Made** or **Saved** on
  the line for what git thinks of the file; the commit is yours to make. Pushing a new rig leaves the checks
  green, with a warning and a sound reference for it to commit
  ([Saving](saving.md#when-you-push-a-saved-rig)).
- **A new rig can move the other rigs' pedal numbers.** If you switch rigs by
  program change from a pedal, the rigs are numbered in name order, so a new
  name can shift the ones after it. Hover over **Made** on the line, or open
  **Messages**, for which moved.
- **Deleting a rig moves the pedal numbers of the rigs after it** down by one,
  as a new rig moves them up. **Undo** moves them back.
- **Undo cannot put a rig back if a rig of that name has been made since**, so
  a new file is never replaced: hover over **Undo** and it says **Can't
  undo**, and why. The deleted file stays in `config/rigs/.deleted/`, to move
  back by hand if you want it
  ([Put a deleted rig back by hand](#put-a-deleted-rig-back-by-hand)).
- **`git clean -x` empties `config/rigs/.deleted/`**, because git is told to
  ignore it. A deleted rig that was never committed is then gone for good.
- **Undo goes back 50 steps, until the agent restarts.** After that the file
  is still in `config/rigs/.deleted/` for anyone to move back.
- The page has no way to rename a rig. A rig is one file in the project's
  `config/rigs/` folder.
- A vocal channel was added to a guitar rig from the page before the desk,
  and played after a restart, on the rig. Making a new rig, changing an
  input, **Remove**, **Delete**, moving a channel and **Reload** are not yet
  recorded as tried on the rig, and the desk's own keys for them have been
  tried only against a stand-in.

## If something goes wrong

- **The line says "Edit first".** All of this is held in Play.
- **The line says "Not deleted".** Hover over it for the reason: usually it is
  the rig that is playing, switched to from another page or a pedal meanwhile
  (switch away, then try again), or the agent was busy with another command,
  such as a rig starting (try again in a moment).
- **"Can't undo", when you hover over Undo.** A rig of that name is there
  again (the deleted one is still in `config/rigs/.deleted/`), or the deleted
  file is no longer there. The next press goes on to the change before.
- **The line says "Not made", "Not changed" or "Not removed".** The agent
  checks that the rig would really run before it writes anything, and
  refused. Hover over it for the reason; nothing was written.
- **It mentions unsaved changes.** Save, then try again, or press again to
  drop them where the key asks **Drop?**.
- **The channel's panel is faded, and a press says "No rig" or "No file".**
  No rig is running, or it was started from a "v1 config" before an update. Start a rig
  from the **Rigs** tab first.
