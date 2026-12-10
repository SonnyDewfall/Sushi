# Use a channel from another rig

Every channel of every rig is there to reuse: its effects, each with its
settings and whether it is on, and the channel's volume. You can load one
onto a channel of the rig you are playing, or start a new channel or a whole
new rig from one. Two examples:

- **Guitar and vocal:** the string machine's `strings` on input 1 and a vocal
  sound on input 2, recorded together.
- **Two guitars:** two guitar sounds on two inputs, for two players, or a
  guitar and a bass.

The lists name each channel as `rig / channel`, such as `string-machine /
strings`. To keep a sound for later, save it in a rig (**Save**, or
**Save as…** for a rig of its own, [Saving and going back](saving.md)).

Loading is held in Play: go into Edit first
([Play and Edit](playing-live.md#play-and-edit)).

## Load a channel onto a channel

1. Save the rig first if you have unsaved changes (see below).
2. Press **More** under the channel's fader, in the **MIX** plate. The
   channel's panel opens over the rack
   ([Building a rig](building-a-rig.md#a-channels-panel)).
3. Under **Load**, pick the `rig / channel` to copy from **From**.
4. Press **Load**.

The channel's effects and volume are replaced by the ones you picked. Its
input stays the same. **Loaded**, on the line, says whether the rig changed
without stopping ("Played live") or had to restart, and why: hover over it.
Where it can, the change is made while the rig plays; where it cannot, the
sound stops for a few seconds while the rig restarts.

Loading writes the rig's file, the same way a save does: the rig's file now
holds the copied effects for that channel, with a comment above them naming
where they came from. The other rig is not changed. Nothing is committed to
git. **Undo** puts the channel back as it was.

**With amp**, beside **Load**, is there when the rig you copy from has an amp
and the rig you are playing has none: it brings that rig's amp, with its
model and levels, along with the channel. The rig restarts for it, so the key
asks **Restart?** first.

### Unsaved changes

Loading replaces what is playing with the rig's file, so changes you have not
saved would be lost. The page refuses the load and the line says so. Press
**Save** first, or, where the key asks **Drop?**, press it again, which drops
the unsaved changes. Dropped means gone, on every channel: each dial and
light you changed goes back to what the rig's file says. If you had added,
removed or moved a plugin, the rig restarts from its file to put that back,
and the line says so.

## Start a channel, or a whole rig, from another rig's channel

When you make a new rig
([Building a rig](building-a-rig.md#make-a-new-rig)), each channel's
**Start from** list has every channel of every rig, grouped by rig:

1. Pick the channel's **Input** and **Width** as usual.
2. Under **Start from**, pick the `rig / channel`.
3. Press **Create**.

## Things that may surprise you

- **Loaded plugins get the channel's name in front.** Every plugin in a rig
  needs a name of its own, so `string-machine / strings`' `compressor` is
  called `lead_compressor` when it is loaded onto a channel called `lead`.
  **Start from** names them the same way.
- **It is a copy, not a link.** Editing the other rig later changes nothing
  in a rig that used its channel. Load it again to bring the change in.
- **The other rig's MIDI map does not come with it.** Pedals and knobs set
  up in that rig stay there.
- **The amp is not part of a channel.** The amp runs in front of the
  `guitar-in` input only, one for the whole rig. When a guitar channel that
  plays through the amp in its own rig lands where no amp is in front of it
  (a second guitar on another input, or a rig without an amp), the line says
  "… has no amp". The rig cannot yet give each guitar channel an amp of its
  own.
- **The channel keeps its width.** Loading onto an existing channel does not
  change mono to stereo or back: the width is the input's. The message says when
  the channel you picked is the other width.
- **Your pedals follow the plugin.** If a pedal or knob on your MIDI
  controller works a plugin on the channel you load onto, and the new chain
  has the same plugin, the mapping is moved to its new name. If it does not,
  the load is refused and the line says so; hover over it, or open
  **Messages**, for each mapping, what it did and why it would work nothing.
  **Load** then asks **Drop?**: a second press takes them out of the rig's
  file and loads. Moving or dropping a mapping for a knob or a pedal
  sweep makes the load a restart.
- **Undo takes a load back**, putting the file and the channel back as they
  were. **Revert…** ([Saving and going back](saving.md)) goes back further.
- **A plugin that is not installed is refused.** If the channel you picked
  uses a plugin missing from `plugins/`, nothing is written and the line says
  which one, and how to add it.
- Loading a channel from another rig has not yet been tried on the rig
  itself, only against a stand-in.

## If something goes wrong

- **The line says "Not loaded".** Nothing was changed. Hover over it for the
  reason: unsaved changes or MIDI mappings that would work nothing (the key
  then asks **Drop?**), a rig file that cannot be read, a plugin that is not
  installed, or a plugin name that another channel of the rig already uses.
- **Load is faded, and a press says "Choose first".** Pick a channel under
  **From** first.
- **The line says "Edit first".** Loading is held in Play.
