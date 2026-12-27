# Setlists

A **setlist** is the songs of a set in order, each played on one of your rigs.
The same rig can come up more than once: a song is a place in the list, not a
rig. While a setlist plays, **Next** on the page, or **C** on the board, moves
on to the next song, switching to its rig. A song on the rig that is already
up just moves on, with no switch and no gap.

This guide covers making a setlist, playing it, and changing it. Each
setlist is one file in the project's `config/setlists/` folder: see
[The setlist file](../reference/setlist-file.md).

![The desk in Edit with the Setlists tab open over the rack: the setlist friday chosen, with Leave and Delete; its four songs, Opener marked Now, each with Go, Up, Down and Remove; then Add a song with Choose a rig and At the end; the SETLIST plate on the left reads 1 / 4 · friday, Opener, Next · clean](img/setlists.png)

## The SONG plate

The **SONG** plate, on the left (under **MODE** on a phone), says where you
are. While a setlist plays, its legend reads **SETLIST** and its well is lit;
with none it reads **SONG**:

- **1 / 4 · friday**: the first song of four, of the setlist **friday**;
- the song's name, big (or its rig's name, if the song has none);
- **Next · clean**: the song **Next** goes to.

With no setlist playing it says **No setlist**.

Beside it, **Next** goes on to the next song, and from the last song goes
round to the first; a song whose rig is missing is passed over. **Back** goes
to the song before, and stops at the first. Each is one press, in Play and in
Edit, and the message line says where you are: **Song 2 · clean**. Neither
asks first and neither is an **Undo** step, but a song on another rig switches
rig, which **throws away unsaved changes**. Save first if you have turned
dials you want to keep.

Press the plate's well (the song and its name) to open the **Setlists** tab.

## Make a setlist

Making and changing a setlist is held in Play: go into Edit first
([Play and Edit](playing-live.md#play-and-edit)).

1. Press the **SONG** plate's well. The **Setlists** tab opens over the rack.
2. Under **New setlist**, type a name, such as `friday-crown`: lowercase
   letters, digits, `-` and `_`.
3. Press **New setlist**. The setlist is made, with no songs, and chosen
   under **Setlist**.
4. Under **Add a song**, choose a rig from **Choose a rig…**. A rig already
   in the setlist says where, such as **clean · song 2**.
5. Choose where it goes: **At the start**, **After 1 · Opener** and so on,
   or **At the end**.
6. Press **Add**. The line says **Added**.

You can also drag the **Add** key into the list of songs and let go in the
gap where the song should go. That works in Edit, with a rig chosen. On a
phone, hold **Add** still for a moment first, then drag.

A song takes its rig's name. To give it a name of its own, such as
**Opener**, write it into the setlist's file by hand (`name:`, see
[The setlist file](../reference/setlist-file.md)).

## Play a setlist

1. Open the **Setlists** tab (press the **SONG** plate's well) and choose the
   setlist under **Setlist**.
2. Press **Go** beside the song to start from. It plays at once, switching
   to its rig where that is not the one up, with no second question, in Play
   and in Edit. The line says **Playing**; hover over it for the song and
   what switched.
3. From then on, **Next** and **Back** on the **SONG** plate, or **C** on the
   board, move through it. **Go** on any song goes straight to it.

**Leave**, beside the setlist's name, stops following it: the rig you are on
stays up, the line says **Left**, and C steps through all your rigs again.
Leave works in Play too.

A setlist keeps playing through a restart, and through a rig switched from
the **Rigs** tab in the middle of a song: Next then goes on to the song
after. Stopping the rig ends it.

## Change a setlist

In Edit, on the **Setlists** tab, each song's row has:

- **Up** and **Down**, to move it a place;
- **Remove**, to take it out (the line says **Removed**).

**Delete**, beside the setlist's name, deletes the whole setlist. A setlist
that is playing cannot be deleted: Leave it first.

**Undo** takes back each of these, one at a time: a song added, moved or
removed, a new setlist, a deleted one.

## Songs whose rig has gone

If a rig a song uses is deleted, the song stays in the list, marked
**Missing**. **Next** and **C** skip it, and its **Go** is off (hover over it for why). Put
the rig back (**Undo**, or by hand, see
[Building a rig](building-a-rig.md#put-a-deleted-rig-back-by-hand)), or
remove the song.

## On a phone

The **SONG** plate comes straight after **MODE**, with **Next** and **Back**
a thumb's width each, so the next song is on the first screen. The
**Setlists** tab opens over the whole window. **Close**, at the end of the
tabs, closes it.

<img src="img/setlists-phone.png" alt="The Setlists tab on a phone, in Play: friday chosen, Leave, and the four songs, Opener marked Now, each with Go, Up, Down and Remove" width="320">

## Things that may surprise you

- **Go and Next never ask**, even when they switch rig. They are made to be
  pressed mid-set. Save before the set if you have been changing sounds.
- **A song change is not an Undo step.** **Back**, or **Go** on the song
  you were on, goes back.
- **Back stops at the first song.** Next goes round from the last.
- **The page writes the whole file.** Comments you wrote by hand in a setlist
  file are not kept once the page changes it.
- Setlists on the desk have been tried only against a stand-in, not yet on the
  rig or with a real board.

## If something goes wrong

- **"Edit first" on the line.** Adding, moving and removing songs, a new
  setlist and Delete are held in Play.
- **Delete is faded while the setlist plays.** Hover over it: Leave it first.
- **The line says "Changed elsewhere".** The setlist was changed from another
  page or a pedal since you opened it, so nothing was played. The list is
  read again: press again.
