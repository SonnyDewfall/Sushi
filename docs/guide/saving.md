# Saving and going back

Everything you change on the page is heard at once but kept only when you save.
This guide covers the three buttons that deal with that: **Save**, which keeps
the rig as it sounds now; **Save as…**, which keeps it under a new name; and
**Revert…**, which goes back to an earlier save.

**Save** is on the **RIG** plate, right of the rig's name, always in view.
**Save as…** and **Revert…** are at the top of the **Rigs** tab: press the
rig's name to open it.

A **rig** is one saved setup, and each rig is one file on the laptop, in the
`config/rigs/` folder of the project.

## Save

1. Look at **Save**. It is lit while you have changes you have not saved.
   Hover over it for how many, and the file it writes: it saves to the rig
   that is playing, whose name is beside it.
2. Press it.

**Saved** and the rig's name, on the message line, tells you it worked; hover
over it for the file and what git thinks of it. **Save** goes dark.
**Undo** puts the file back as it was before the save.

Saving works in Play and in Edit, and does not interrupt the sound. With no
rig up, **Save** is faded, and pressing it says **No rig** on the message line.

## Save under a new name

Use this to keep a variation without touching the rig you started from. It is
held in Play: go into Edit first.

1. Press the rig's name to open the **Rigs** tab, and press **Save as…**. A
   name field opens under it.
2. Type a name. Names are lowercase letters, digits, `-` and `_`, such as
   `electric-board-2`. Until the name will do, **Save as** beside it is faded,
   and pressing it says what is wrong on the message line: **Name first**, or
   **Check name**. Hover over it for why.
3. Press **Save as**.

The line says **Saved as** and the name. The new rig is in the list, and it
becomes the rig that is playing: from now on **Save** writes to the new name,
and the old rig is left as it was at its last save. **Undo** cannot take a
Save as back: delete the new rig instead if you did not want it.

<img src="img/save-and-revert.png" alt="The Rigs tab with Revert… open: New rig, Save as… and Revert… in a row, Set up inputs and devices… under them, then the saves, newest first, each with Revert: the latest save marked Now, an earlier save, and a commit; then the rigs, each with its channels, Switch and Delete, electric_board marked Up now" width="480">

## Go back to an earlier save

Every time you save, the rig keeps a copy of the file as it was written. The
newest 50 for each rig are kept.

1. Go into Edit, open the **Rigs** tab and press **Revert…**. The list opens
   under it. Each line starting **Saved** is one of your saves, with its time
   and how long ago; the one marked **Now** is what the file holds at this
   moment. Lines starting **Commit** are older versions kept by git, if there
   are any.
2. Press **Revert** beside the one you want to go back to. It happens at once:
   **Undo** takes it back.
3. If you have unsaved changes, the key asks first: it turns red, reads
   **Drop?**, and the line says a second press drops them and reverts. Press
   it again to go ahead (Undo cannot bring those changes back), or leave it.
4. If going back means restarting the rig, the key asks the same way,
   **Restart?**, since the sound stops for a few seconds.

The rig then changes to that save, without stopping where it can.
**Reverted**, on the line, says how.

Usually you can come back the same way, because the save you left is still in
the list. The question in step 3 tells you when it is not.

Reverting has not yet been tried on the rig itself, only against a stand-in.

## When you push a saved rig

The project's checks run on every push. One of them plays each rig through
Sushi and compares how it sounds with a recording of the numbers kept for it,
its sound reference. What happens to a rig you saved:

- **You changed a setting, or added a rig.** The checks stay green. They play
  the rig anyway and make sure it makes a sound on both sides and nothing
  broke, and then leave a warning on the run that names the rig and says its
  reference is out of date ("STALE"). The warning has the new reference in
  it, and the run keeps it as a download called `stale-sound-references`.
- **To clear the warning**, commit that file as `config/sound/<name>.yaml`,
  with the name the warning gives. From then on the rig is compared with it
  exactly again. Until you do, the rig is only checked for working, not for
  sounding as it did.
- **You renamed or removed a rig or a channel.** Its old reference is left
  behind. The checks stay green and warn about it ("orphaned"); delete the
  file the warning names.
- **The checks go red when the sound changed and you did not change the
  rig**: an update to the code or a plugin changed it. That is for whoever
  changed them, not for you. They also go red if a rig plays nothing, or plays
  on one side only, whatever its reference says.

Saving the file again with a number written differently (`1` where it said
`1.0`), or with its comments or layout changed, does not count as a change.
Nor does a change to the amp, the pedals' MIDI map, the rig's description or
which inputs it plays from: the check plays the rig's effects through Sushi,
and none of those reaches it.

## Things that may surprise you

- **Switching to another rig, or stopping the rig, throws away unsaved
  changes.** The Rigs tab's **Switch** asks first (**Switch?**), and so does
  **Stop** (**Sure?**). Pedal C, **Go** on a song, **Next** and **Back**
  switch without asking. Save first.
- **A save writes the file and does not commit it.** If you use git to keep the
  project's history, or to move rigs between machines, the commit is yours to
  make. Hover over **Saved** on the line for what git thinks of the file.
- **Save lights only for what the agent has seen**: changes made through the
  page since the rig started or was last saved. After the agent has been
  restarted it starts again from nothing, so a dark **Save** does not prove
  the file matches what you hear. That is why **Save** always works. If in
  doubt, save.
- **Undo is not Revert.** **Undo**, at the right of the message line, takes back one
  change at a time; **Revert…** goes back to a whole saved version (and Undo
  takes a revert back too). See [Shaping a sound](shaping-a-sound.md#take-a-change-back).
- **The amp is saved as the page last set it.** The amp cannot be asked what it
  is set to.
- **The copies Revert lists live on this laptop only**, in a hidden folder of
  the project called `.sushi-rig`. They are not part of what git shares.

## If something goes wrong

- **The line says "Not saved" or "Not saved as".** The agent refused; hover
  over it for the reason. A name that another rig already has is refused.
- **Save is faded, and a press says "No rig".** No rig is running. If it
  says **No file**, the rig was started in a way that has no file to save
  to, before an update: stop it and start it from the page.
- **The line says "Edit first".** Save as and Revert are held in Play.
- **The line says "Not reverted".** Nothing was changed; hover over it for
  why. If it asks about unsaved changes or a restart, open **Revert…** again:
  the key asks there.
- **The line says the file was reverted but the rig is not playing it.** The
  file went back but the running rig did not follow. Stop the rig and start
  it again to hear the reverted version.
