# Implementation plan, 2 Dec 2026

For the owner to approve before any building starts. It replaces the order
of work in `PROPOSAL.md`; that document's findings still stand. Made against
master at `770019b`.

The designs it builds:
**https://claude.ai/artifact/H5U7ZaXMZkiWt59WKMaTvd**, Option 1 (Rack) and
Option 3 (Glass on the sea).

---

## 1. What we are building

One screen with two modes, in two skins.

- **One screen.** A top row of six fixed plates (Rig, Status, Load, Master,
  Mute, Mode), one message line with Undo, and below it three columns: Tuner,
  Song and Record; the rack; the mix.
- **Two modes.** Play and Edit replace the lock and the separate stage
  screen. Dials, lights and Mute work in both. Structural controls stay in
  place and are unlit in Play.
- **Two skins.** Rack is the default, in the page's own colours and type.
  Glass on the sea is the second, on laptop-sized screens only.
- **Nothing moves.** No control changes place or size with state, and a test
  holds that.

## 2. What the owner has decided

| Question | Decision |
|---|---|
| Play and Edit as the two modes | Yes |
| Green means the rig is up and nothing is wrong | Yes |
| One rule for "are you sure?" | Yes: fewer questions |
| Skins | Option 1 and Option 3, both, if upkeep stays low |
| #280 | Built inside the new frame, not on today's page first |
| The separate stage screen on a laptop | Goes |
| A phone | Always gets Option 1, stacked |
| Rack size | Eight units showing. Past eight, the rack scrolls inside its own frame |
| A plugin's other controls | Open over the rack, in the panel |
| Picking a song in Play | Allowed, with a second press when it switches rig |
| Setlists, rigs and plugins | One panel that opens over the rack |

Assumed, as told to the owner and not objected to: channel volumes held in
Play; click sound off by default; skin chosen per browser; the sea photo
bundled so the rig needs no internet.

## 3. How we get there without breaking the rig

The page has 745 browser tests in 32 files. Seventeen of those files use the
stage screen and 22 use the lock. A rewrite in one step would mean days with
the tests red, so the plan does not do that.

**The new screen is built beside the old one**, at its own address
(`#desk`), reading the same agent. The rack and stage at `/` and `#stage`
keep working, untouched, until the new screen can do everything they do.
Then one pull request makes the new screen the page and removes the old.

- Master stays playable after every pull request.
- The owner can open `#desk` on the real rig from the second pull request on,
  and steer early.
- `rig.js`, where the decisions live, is kept and extended. Most of the work
  is in drawing (`app.js`) and styling (`style.css`).
- **Tests are never skipped, weakened or deleted to make a change pass.**
  Each pull request brings tests for what it adds on the new screen. The
  switch-over pull request carries a table: every test it removes, beside
  the test on the new screen that replaces it. A test with no replacement
  stays, and so does the thing it tests.

## 4. The pull requests

One at a time, each on its own branch off master. No pull request is opened
until the owner asks for it.

### Foundations

**1. Named sizes and colours.** The values in `DESIGN-REVIEW.md` section 3
written into `style.css` as named values. No visible change.
*Tests:* the existing suite passes unchanged.

**2. The "nothing moves" test, and a harder stand-in rig.** A test helper
that walks a screen through its states (locked, muted, a problem, a
question, a plugin off, a rig switching, the engine down) and fails if any
named control changed place or size. The tests' stand-in rig gains a
long-named plugin and a channel of nine plugins. Tests only.
*Note:* run against today's page this helper fails, as `REAL-RIG.md`
measured. It is pointed at `#desk` as each part lands.

### The new screen, Rack skin

**3. The frame.** `#desk` with the six plates, the message line and Undo,
reading the real rig. Status lamps drawn from the problems the page already
knows (`R.agentProblems`). Green when up and nothing is wrong.
*Closes:* observations 19, 20, 22, 24; the crushed tiles; the raw error text
in the header (`REAL-RIG.md`).
*On the rig:* open `#desk` beside the old page and compare what each says.

**4. Play and Edit.** The Mode plate. Two presses to enter Edit, per
browser, as the lock is today. One rule for what Play holds, in `rig.js`.
*Closes:* observation 21; `DESIGN-REVIEW.md` 4.1.

**5. The rack unit.** A plugin as one fixed-height unit: light at the far
right (#280.1), name cut with the full name in `title` (#280.5), each dial
with its value and name beside it (#280.6). Eight units show; blank plates
fill the rest; past eight the rack scrolls inside its frame.
*Closes:* #280.1, #280.5, #280.6. Observations 1–4, 10, 11, 47, 48.
*Also:* a plugin's own BYPASS parameter is not drawn as a dial.

**6. The unit's buttons.** Remove on every unit, on or off (#280.4). Move.
The pedal button in the light's family (#280.2). All held in Play.
*Closes:* #280.2, #280.4. Observations 7, 8, 9, 12, 13.
*Before merging:* screenshots of the pedal button to the owner, as #280 asks.

**7. The panel, and a plugin's other controls.** The panel that opens over
the rack. Its first use: all of one plugin's controls, on or off, with its
pedal settings. Held in Play, as #280.3 asks.
*Closes:* #280.3. Observations 6, 17.
*Consequence, as flagged before:* in Play only a unit's three dials can be
reached.

**8. Tuner, Song, Record.** The left column. Next. Record with its meters.
*Closes:* observations 31, 33, 34, 35.

**9. The mix.** Channel faders, held in Play. A channel's actions behind
**More**. Removing a channel cannot be undone today, so by the one rule its
button asks before it acts.
*Closes:* observations 15, 16, 18, 50.

**10. Rigs, setlists and plugins in the panel.** Three tabs. Start, Switch,
Save as, Revert, New rig and Delete live with the rigs. Picking a song in
Play, with a second press when it switches rig.
*Closes:* observations 14, 38–42, 43, 45.

**11. The Rig plate.** Stop confirms on the Stop button (#280.7). Save lit
when there is something to save. The last rig already chosen, so Start is
one press. A start that fails says what to do.
*Closes:* #280.7. Observations 25, 32, 44.
*Note:* the agent does not remember the last rig, so the browser will.

**12. Everything the mock-ups did not show.** Each needs a home on the new
screen before the old page can go:

| Thing | Where it goes |
|---|---|
| The amp, its model and levels | A unit pinned at the head of the guitar's rack; its controls in the panel |
| The master's chain and limiter | A third tab on the rack |
| The pedals list | A tab in the panel |
| Takes | A tab in the panel, opened from Record |
| Earlier messages, and a message's detail | Press the message line: the list opens in the panel |
| Dismissing a problem | In that list |
| Blend cuffs | On the mix faders, in Edit |
| Help | A tab in the panel |
| Visualiser settings | In the panel |

*Closes:* observations 26, 27, 29. This one may split into two or three.

### Switching over

**13. The phone.** The new screen stacked for a narrow screen, Rack skin
only. No sideways scrolling, every target 44 px, both held by tests.
*Closes:* observations 28, 36, 37, 46, 49, 51.

**14. The switch.** `#desk` becomes the page. The old rack, stage and New
rig screens go, with the table of replaced tests from section 3.
*On the rig:* a whole evening's use before this merges.

**15. Words and pictures.** `docs/reference/web-ui.md`, the guides and their
screenshots rewritten for the new screen. This also finishes #224's part 5.

### The second skin

**16. Skins.** A skin is a stylesheet chosen per browser. The Rack skin
moves into its own file. No visible change.

**17. Glass on the sea.** Its stylesheet, its layout and the photo. Offered
on laptop-sized screens. The layout tests of pull request 2 run once per
skin.

## 5. #280, point by point

| Point | Pull request |
|---|---|
| 1. Light on the right, fixed | 5 |
| 2. Pedal icon in the same family (screenshots first) | 6 |
| 3. Fixed length; all controls on or off; held while locked | 5 and 7 |
| 4. Remove while on, always visible | 6 |
| 5. Long names cut, full name in `title` | 5 |
| 6. Value and name beside the dial | 5 |
| 7. Stop confirms on the button | 11 |

## 6. What needs the real rig

A cloud machine ran the real engine (`REAL-RIG.md`) but has no pedals, amp,
interface or real screen. These need the owner's rig:

- The pedals against the new screen: C, D and a pedal's bypass moving
  nothing (after 5 and 6).
- The amp unit, and what a model change looks and sounds like (after 12).
- Readability from playing distance, in the room's light, both skins
  (after 3, and after 17).
- A real phone, once, before 13 merges.
- A full evening before 14.

## 7. Risks

- **Size.** This rebuilds how the page is drawn. It is the largest change
  the page has had. Building beside the old page is what keeps it safe.
- **Two screens for a while.** Until pull request 14 a fix to the old page
  may need making on the new one too. The fewer changes to the old page in
  that time, the better.
- **The second skin lags.** Glass on the sea places every piece by hand, so
  each new control needs a place found for it there. If that grows tiresome
  it can be dropped without touching the rest.
- **Play reaches three dials a plugin.** If that proves too few on stage, the
  cure is letting the panel open in Play, which is a one-line rule in
  `rig.js`.

## 8. Not in this plan

Agent-side work the page will want later: the lock held by the agent (#138),
the last rig remembered by the agent, undo for removing a channel. And the
features that wait: #141, #225–#231, #37, #36, #35.
