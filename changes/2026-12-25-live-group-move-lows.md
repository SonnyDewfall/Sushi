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
  exponent sign (`e[-+]\d\d`). A figure of 1 or more prints as `e+00` or
  higher. The old pattern did not match it, so a badly wrong master failed
  on a missing match instead of on the bound, which names the figure.

The page's two outcomes were run in the browser tests, with the
container's Chromium, and each new assertion fails without the change it
holds. Untested: anything on the rig.
*(2026-12-25)*
