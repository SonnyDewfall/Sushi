**A channel's group move, from #448's review.**
*Before:*
- A reload, a revert, a channel load or an Undo that moved a channel between
  recording groups dropped the switch's `notes`, because `_revert_switch`
  copied a fixed list of keys. So the page gave no "the keep buffer's group
  stems have a cut at the move" for them.
- On a switch, the note was only in the notice's hover, which a touch screen
  never shows.
- A switch that moved two channels read Sushi's session once for each.

*Now:*
- `notes` is carried through `_revert_switch`, and the reload's result shows
  it where it is visible (`Live · Note: …`) as well as in its hover.
- A switch notice puts it in its title, the visible text.
- The session is read once for the whole switch: the first `move_group`
  reads it, and the rest use that reading. The plan keeps its moves
  together, and pointing a send changes no chain or uid.
- New tests cover what the review found untested:
  - a destination Sushi's session does not list at all is refused;
  - a run the agent cannot record from (a panel run) counts as idle, and
    the recorder is not asked;
  - `move_live_sends`' read-back is checked both ways, with a stand-in that
    takes a command and sends no notice. Where the change is not held, the
    point is refused and put back; where it is held, the move is made.
  - one session read per switch;
  - a reload's note, through the real route and compiler.
- Each test was checked against a mutant of the code it guards.
- The group move's analysis test reads the master's figure with either
  exponent sign (`e[-+]\d\d`). This guards the format only. A master off
  by 1 or more already fails earlier, on `problems == []`, whose message
  names the figure, so the `+` case is not reached in this order.

*And from #462's review:*
- **A revert, a channel load and an Undo say the cut as a reload does.**
  - Revert and load answered `notes` but did not show them. Each now puts
    the note in its title, which shows, and in its hover.
  - The Undo's switched answer dropped `notes`, because it copied only `why`
    and `seconds` of the switch. It now carries them, and Undo's visible
    words end with "· Note: …", with the note in the hover too.
  - A restart has no cut and says no note.
- **New tests:**
  - An Undo of a reload that moved a channel moves it back live and says
    the cut. This runs through the real route and compiler.
  - The page's revert, load and Undo outcomes, in one parametrised test,
    each show the note and its hover, and a restart shows none.
  - Each part of the change fails its test when it is taken out.

The page's outcomes were run in the browser tests, with the
container's Chromium, and each new assertion fails without the change it
holds. Untested: anything on the rig.
*(2026-12-25)*
