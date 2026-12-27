# The web UI

How the page the agent serves is built and how it behaves, control by control.
To use it, read the [user guides](../guide/README.md); this page is for
changing it, or for finding out exactly what a control does.

```bash
sushi-rig agent                      # then open http://127.0.0.1:8029/ (the desk)
```

![The desk at 1280x800: along the top the Rig plate (Stop, the rig's name with Up 12 min and Unmeasured, Save), Status with six lamps, Load, Master, Mute and Mode with Play lit; the message line and Undo; down the left Tuner, Setlist and Record; in the middle the rack with a tab per channel and Master and a unit per plugin; on the right the mix, a strip per channel](../guide/img/desk.png)

The agent serves the UI at `/`, from `tool/src/sushi_rig/ui/static/`: plain
HTML, CSS and JavaScript with no build step and no framework, because the rig
machine has no Node and the UI has to run from a checkout. `rig.js` decides
(pure functions, which the `tests/test_ui_*.py` tests call in the browser as
well as driving the page) and `app.js` draws.

**One screen, the desk** (the UI plan of 2 Dec 2026, from the design review
of 1 Dec; the mock-up is "Rack", Option 1). It was built beside the old
screens at `/#desk` and became the page in step 14 of that plan: the rack,
the stage and the New rig screen it replaced are gone, and `#rack`,
`#stage` and `#new-rig` are put back to `/` (`R.deskAddress`), each
opening the desk with what it meant where the desk has it
(`tests/test_ui_desk_switch.py`); any other address, `#desk` among them,
is the desk, left as it is. Where the sections below say "the old"
rack's, stage's or row's call, they name the code path the desk reuses (in
`app.js`: `lifecycle`, `save`, `addPlugin`, `revertTo`, `pedalPanel` and the
rest), which the old screens' tests held and the desk's tests hold now
(REPLACED-TESTS.md mapped each old test to its desk counterpart: see
[Old features left off the desk](#old-features-left-off-the-desk)).

**On a phone** (a viewport up to 932 px wide, `R.deskPhoneQuery`; the class
`.desk-stacked`) the same desk is stacked in one column: the message line,
Undo and Mute held at the top of the screen, then the Rig plate, Status, Load
and Master side by side, Mode, Song, Tuner, Record, the rack and the mix, so
the next song is on the first screen even at 320x568. Every target is at least
44 px each way (`R.DESK_THUMB`), nothing scrolls sideways with one to six
channels and long names, and what is laid out by count (the rack's tab rows,
the mix's columns) changes only when a rig loads, switches or restarts with
other channels, or the phone is turned. The panel opens over the whole
column. A dial takes a sideways drag under a finger, and the Master a drag
that starts across, so a swipe up the page moves nothing
(`tests/test_ui_desk_phone.py`).

<img src="../guide/img/desk-phone.png" alt="The desk at 390x844: the message line, Undo and Mute at the top, then the Rig plate, the six lamps, Load and Master, Mode with Play lit, the Setlist plate with Next and Back, and the tuner" width="300">

## The desk

It is one screen at 1280x800, and **nothing on it moves**: every part has a
fixed place and size, built once, and only its words, lights and titles
change (REAL-RIG.md's rule, which `tests/test_ui_desk.py` holds with
`assert_holds`, watching 30 parts, through muted, a problem, two, Undo
asking, a plugin off, a rig switching, the engine down, the agent not
answering, Edit's first press, Edit, and a press
Play holds).
Wider windows show it centred at that size; narrower ones scroll until the
phone's layout comes. The visualiser's settings are in the panel's Help
(below).

From the top:

- **The top row, six plates.** **Rig**: the rig's name and its state in a
  word or two ("Up 12 min" in green, red while muted, "No sound" when the
  rig is up but Sushi does not answer, "Switching", "Off", "Not
  answering"); while a switch runs or the agent is silent it keeps the
  last name seen, never "rig"; with no rig up, the rig Start would start.
  Either side of it, **Start or Stop** and **Save** (below). **Status**: six lamps (Agent, Engine, Amp, Links,
  Pedals, Record), green when that part is up and nothing is wrong, red when
  something is, dark when it is off or not known. They are drawn from /health and /live, and for
  Record from GET /record (green only when a take can be recorded; red
  whenever a rig is up and the recorder cannot record: no recorder, one not
  answering, a run started before recording from the web UI existed (an old
  run), or no take that can be planned, by the owner's decision of 2 Dec;
  dark only with no rig, before GET /record is read, or in live mode, by
  Sonny's decision of 26 Dec 2026, which narrows that of 2 Dec: live mode
  is chosen, not a fault, so red keeps meaning something is wrong. In live
  mode it is red only where the agent has a problem with it to say, its
  state file not read or written, and where the run has no recorder at
  all, none started or one that exited, which GET /record says as
  `no_recorder` in live mode too). The agent's last error lights a lamp only for a kind the
  agent clears once it is over, while it holds: a failed start, stop or
  switch (Agent), a failed call to Sushi (Engine) or the recorder (Record),
  the master left down (Engine). One it keeps until another replaces it
  (Mute all's check, an error it did not expect) is said once on the
  message line and kept in the Agent lamp's title, as are the exits of the
  group holder and the visualiser tap, which leave the sound as it was. With
  an amp, Links is green only once its links were seen made. The
  supervisor's look at Sushi's place in the audio graph (`kind: graph`,
  agent.md, #344) lights Engine, not Agent: "Not in audio graph",
  "PipeWire stalled" or "PipeWire not running", the line's "· Stop, then
  Start" with, in its title, to restart PipeWire first for the last two,
  and to Save first where the rig has unsaved changes, since Stop and Start
  reload the rig file. The agent's own words name a Restart, which guards
  unsaved work; the desk has no Restart key (the owner, 5 Dec 2026), so it
  says its own keys (`deskRestartTell`); the rack's Broken band keeps its
  Restart. Its look at every link of the patchbay (`supervisor.links`,
  #347) lights Links red with the links missing named as the owner knows
  them ("Not linked: Sushi out 1 → iface playback FL", at most four, then
  how many more; the patchbay's own names after, `portWords`), and the
  same keys; a look that could not be made is dark, "could not look", its
  problem the title. It does not guess at the interface being unplugged:
  every link of the patchbay touches the interface, so links missing
  cannot tell it from one link taken away by hand. The agent's
  own words are in each lamp's `title`, never on the screen. A red lamp
  ignores a dismissal in Messages, which hides what is said, not that it is
  so. Beside the rig's state, "Unmeasured" says that up is not proof of
  sound (#49, #316). While the poll is slow, past 4 s, whichever of its
  questions waits (/health, /live, /live/plugins), that place says so and
  counts ("Slow · 6 s"), and the desk keeps what the agent said
  last: its keys, its lamps, Mute all, the record clock and the visualiser
  (review of #345: on the rig /health can take seconds). Once one is given
  up, at 15 s, the agent is not answering: that place says when it was last
  heard ("5 s ago", counting each second; "Never" if it has not answered
  since the page opened), as does the Agent lamp's title (the rig review of
  4 Dec 2026, B2a: a hung agent left the page on "Up"). The page's GETs
  have limits (`R.requestTimeout`): /health 15 s, /live and /live/plugins
  45 s (longer than the agent's 20 s to reach Sushi and 20 s for its
  snapshot, so a slow Sushi is said in the agent's words), any other 30 s;
  Mute all's press 15 s, live mode's 30 s (longer than the recorder's
  20 s to stop a take, which turning it on waits for; a press that also
  waits on the agent's record lock past that is "Not confirmed", and the
  switch shows what each poll after reads); any other write has none, and
  nor has the
  visualiser's one read of the roles
  for its input (the Help pages open as pages of their own). While the agent is not answering,
  every key that writes is faded, as the agent being gone has always made
  it, except Mute all and live mode's **Live** on the set-up screens: each
  stays lit as the agent last said and a press is still sent, never faded
  or unlit on a timeout alone. A press of either says "Sending…" on the
  line while it waits, and is given up (Mute all's at 15 s, Live's at
  30 s) as "Not confirmed": it may or may not have landed, and the key
  shows what the agent says next. So the line says it only until a poll
  begun after the press has /health answered, and Messages keeps it
  (`R.unconfirmedOver`). A press answered shows its answer on the key
  until such a poll too, so a second press made before it turns the
  first back rather than sending it again (#482's review). A
  child of the run that is gone with no crash record (an agent restarted
  and adopting the rig) is red on its lamp, laid out for a laptop or a
  phone alike (B2b).
  **Load**: the load and xruns pw-top reads (`/rig/load`), on a plate of their own, never cut
  (past 999% and 9999 xruns, ">999%" and ">9999", the count in the title), and beside them,
  on the laptop only, the **Visualiser** key: one press shows the visualiser now, as Help's
  Show now does; where it cannot start here it is faded in place, its title says why and a
  press says it on the message line (`deskVisualiserKey`, from screensaver.js's `why`). The
  desk stacked has none (932 px wide or less). A phone could never show it, held either way
  (sideways, 912 to 932 px is wide enough): it opens the agent over the network, which is no
  secure context, so it cannot hear the rig. A laptop window 900 to 932 px wide is stacked, so
  it has no key, but still shows the visualiser after the idle time and from Help's Show now.
  The owner chose this layout
  on 8 Dec 2026: Load 216 px, Status 234 and Master 126 (they were 126, 270 and 180), the Rig
  plate as it was, every lamp's word, the load and the master's value whole.
  **Master**: the master fader and its value (below, under Dials and faders). **Mute**: Mute all,
  lit red while muted. **Mode**: Play and Edit (below).
- **The message line, with Undo.** One line of fixed height that tells:
  the newest of what the page has to say (a refusal, Muted,
  what Undo did), and each red lamp in a word or two ("Engine: not
  answering"), always in the page's own words ("Not muted", never the
  agent's "500 Internal Server Error", which is in the `title`). What does
  not fit is cut, and its `title` holds all of it. It never asks: where the
  agent holds an Undo for an answer (it would drop unsaved changes, or
  restart the rig), the Undo key itself turns red and reads "Undo?", the
  line says what a second press does, and left alone for eight seconds it
  goes back. The second press answers for the step held, by its number, so
  a change made since is refused (`changed`), not undone instead; and the
  key lets go at once when the next step changes or Undo cannot be pressed
  (Play on, nothing left), or the screen is left. The line draws no keys
  and no offers (the owner, 5 Dec 2026: OFFERS, dropped): where something
  waits for a restart, it says so in words, with which keys do it ("Not
  playing yet", its title ending "press Stop (it asks: press it again), then
  Start"; #315).
- **Play and Edit.** The Mode plate's two keys; the lit one is the mode.
  **Play is the old lock on, Edit off**: one flag, kept in this browser
  (`sushi-rig.locked` in localStorage, `on` for Play). Into Edit takes two presses of Edit inside
  four seconds, as unlocking always has: the first turns the key to "Edit?"
  in the accent's outline and the line says "Press Edit again to edit";
  left alone, or with Play pressed, it is let go. Back to Play is one press.
  A page opens in Play unless this browser was left in Edit. Neither key
  changes place or size.
  **What Play holds is one rule** in `rig.js` (`PLAY_RULE`, asked through
  `playRule` and `playHeld`), the only one the desk asks:

  | In Play | Actions |
  |---|---|
  | Live, as in Edit | a dial (a plugin's or the amp's levels), a plugin's light, Mute, live mode's **Live** switch, the master, Undo, Record and Stop the take, the tuner, Next (pedal C's job, which never asks twice), Back (a song back, one press, as Next), picking a song from a setlist (the library's Go: one press, even where it switches rig, the owner's of 3 Dec 2026), Save, Start, Stop (which asks on its own key), dismissing a problem, leaving a setlist, opening the library (looking changes nothing) |
  | Held | adding, removing or moving a plugin; a pedal's assignment; the amp's model, turning it on, adding one; a channel's volume; a plugin's other controls (#280.3); a pedal's blend; adding, loading, removing or moving a channel, or changing its input; a reload; a setlist's edits; switching rig from the rigs; Revert; New rig, Save as, rename and Delete |

  An action not in the table is held. Play holds everything the old lock
  refused (the lock went with the old page; test_ui_desk.py keeps the ops
  it refused as `OLD_LOCK_OPS`, and holds that each has a held row of its
  own in `PLAY_RULE`), and also what
  the old rack let through locked: channel volumes, switching rig, a
  plugin's other controls and the rigs' management, so the old lock's two
  rules (the design review's 4.1) are one. A control Play holds
  **stays where it is, unlit** (faded, `aria-disabled`), its `title` saying
  why ("Held in Play: … Edit to change it."); a press sends nothing, and the
  message line says **"Edit first"** in red, the why in its `title`, for
  fifteen seconds, until Edit is on, or until the screen changes. Undo works
  in Play, and the step it would take back is held as what it takes back
  is: in Play, Undo of a plugin moved is held ("move delay: held in Play,
  since moving a plugin changes the rig's shape. Edit to undo it."), Undo of a dial or a light
  is not. Play also holds a rack unit's ears (moving it), Remove and pedal
  key (below);
  the rack's dials and lights are live in both; the mix holds its faders
  and its More (below), and the panels bring the rest.
- **The rack** (#280's points 1, 5 and 6). A tab per channel and a third,
  **Master**, for the master's own plugins and, pinned at its foot, its
  limiter (below); the open tab is the rack's, kept in this browser. Under them a frame
  of fixed size with the open chain as **rack units**, eight showing: fewer
  plugins leave **blank plates**, more **scroll inside the frame**, which
  never grows (its scrollbar's room is always kept, so a ninth plugin
  narrows nothing). A unit is one fixed height, with ears and screws: the
  plugin's name at the left, **cut with an ellipsis, all of it in its
  `title`**; **up to three dials**, each with its **value over its name
  beside it, as tall as the dial and centred on it**, the value its number
  alone ("23", not "23 %"; `deskDialText`), all of it in the pair's
  `title` and the dial's `aria-valuetext`, and in full in a panel's typed
  field; and its **light at the
  far right, at the same place on every unit**, lit while the plugin is on
  (off, the name and dials fade). Round each dial's face, inside its 36 px
  box (the face 26 px across), **eleven ticks** at 0, 10 … 100 % of the
  pointer's sweep, those at 0, 50 and 100 % longer and lighter
  (`deskDialTicks`); they fade with the dial when the plugin is off. Which dials: the profile's choice by its
  phone priorities, else the first of what the rack's row shows, never the
  plugin's own BYPASS or Enable (the light does that job), nor a control
  that cannot be set (`deskDials`). A dial takes a drag, the wheel and the
  keys as a knob does and sends the same call; the light sends what the
  rack's bypass button sends. Both work in Play and in Edit. While the agent or Sushi does not
  answer, the chain last read for this run stays. The chain waits where the
  rack's does, for the profiles' first answer and while another rig's
  plugins are read, so dials are drawn once, never plain and then
  reordered. The keyboard's focus follows its plugin when the chain changes,
  and never passes to another. `tests/test_ui_desk_rack.py`
  holds it, and walks it with `assert_holds` through a plugin off, a long
  name added, Edit, the engine down and the agent not answering.
- **The amp and the limiter** (the plan's pull request 12, its rack side).
  Two **pinned units**, each with a unit's plate, ears, height, name width
  and light place, and neither with grips, Remove or a pedal key: what puts
  them there is the rig, so nothing on the desk moves or removes them.
  Each takes **one of the eight places** (`deskRackPins`): the chain beside
  it shows seven and scrolls past them, the frame never grows, and "+N
  more" counts against seven. Both are built once with the rack and shown
  or hidden by tab; only their words, lights and the amp's dials change.
  **The amp**, where the running rig has one (`deskHasAmp`: /health's
  model or a Carla child), is pinned at the head of the chain it plays in
  front of, the old rack's own tab for its card (`placeAmp`, decided once a
  run, kept while the agent is busy or silent). The unit shows "Amp" over
  the model's name, cut, its file and what the model calls itself in the
  `title`; its levels (the old card's faders, Input Lvl and Output Lvl) as
  dials named "Input" and "Output" (`deskAmpLevelName`), each value and
  name beside it, all of both in the pair's `title`,
  sent with the old fader's call (POST /amp/parameter, keyed as the old
  fader is, so a refusal marks it the same way) and **live in Play**, as
  the lock left them. Its light only shows (lit while the amp plays its
  model; dark with Carla down, its links not made or the model faulty, the
  why in its `title`): the amp has no switch, and none is invented. Its
  **More** (held in Play, by the "panel" row) opens the panel on the amp:
  **Model** (the model's bar, the old card's notes, each cut with all of
  it in its `title`, and the model's description; the bar is described
  under the rest of the twelfth step, below) and
  **Levels** (each level a dial with its value to type, and Quality shown,
  not set). Load makes the old picker's call (POST /amp/model) and asks on
  its own key, as the old card asked "Restart amp?": a first press arms it
  ("Restart?", the line saying what a second press does), a second loads;
  Escape, the focus leaving, Play or time let it go, and so does a model
  loaded underneath it (from another tab, say: `arm.over`, the model
  playing when it was asked). In Play, the model,
  Amp on and Add amp are held, as `PLAY_RULE` holds them
  (`amp_model`, `amp_on`, `add_amp`). **A rig with no amp** has no amp
  unit; what the old card offered it is in the panel of the channel the
  amp would play in front of (`deskAmpChannel`: the first fed from the
  guitar's input, else the first), under **Amp**: **Amp on** (a run
  started with no amp whose file has one: the old restart with the amp) or
  **Add amp** with a model picker (a file with none: the old POST
  /amp/add). Each asks "Restart?" first; refused over unsaved changes, it
  asks again "Drop?", and a press then drops them, as the old "Restart
  anyway" and "Add anyway" did. **The limiter** is pinned at the foot of
  Master: "Master" over "Limiter", and where a unit's dials are, the old
  Master tab's read-only line made short (`deskLimiter`: "−1.0 dBFS
  ceiling · not set from here", "Bypassed · restart the rig" or "None ·
  restart to put it in", the last two in the warning colour), the old line
  whole in its `title`; where Sushi has not given its threshold, "Ceiling
  not read · not set from here", the rig's own −1.0 dBFS in the `title`,
  not stated as read (the fallback the old line had). Its light only shows, lit while the limiter is in
  and not bypassed; it has nothing to press. `tests/test_ui_desk_amp.py`
  holds both, and walks them with `assert_holds` through a level turned, a
  model loaded, the amp down, More pressed in Play, a bypassed limiter,
  Play and Edit, the engine down and the agent not answering.
- **A unit's keys and ears** (#280's points 2 and 4, and the owner's
  changes of 2 Dec). **Moving is by the ears**, the handles at both ends of
  a unit, with a grip between their screws and a hit area past them into
  the gap beside each (54 px tall; 32 px wide on the left, 26 px on the
  right; the same in Play and Edit): dragged, the unit lifts and follows the
  pointer and the others make room; dropped, it moves there by the old
  rack's own call, POST /live/move a step at a time, which the agent keeps
  as **one Undo step** (a run of moves of one plugin within two seconds,
  `history.py`, as a fader's drag is). While its steps go, the desk's Undo
  is held ("Moving NAME…" in its `title`), so a press cannot fall between
  two of them; the places stay as dropped until the run ends, each step
  given nine seconds to answer, and a step refused is marked on the ear
  whenever it comes. Escape, or a drop outside the rack's
  frame, sends nothing; past eight, the pointer near the frame's top or
  bottom scrolls it; a drop below the last plugin puts it last; blank
  plates have no handles. The left ear takes the keyboard: ArrowUp and
  ArrowDown move a place, the focus following the plugin, and at a chain's
  end its `title` says why it cannot go. Between the dials and the light,
  **Remove**, on every unit, the plugin on or off; and the **pedal key**,
  a round key the light's size, edge and shadow, beside it, its **gear**
  grey while no pedal control is on the plugin and lit in the light's
  colour, with its glow, while one is. Where Move keys were, **More**
  (40 px, and the 12 px gap), so nothing else moved. Remove sends what the old
  row's Remove sends (one Undo step; a channel's last plugin removed leaves
  blank plates), and the pedal key opens the old row's pedal panel, the
  same selects and call, in a **popover over the rack** under the unit, its
  right edge at the key's (above the unit where there is no room below).
  Escape, a press outside, the key again, the frame scrolled, Play, or the
  focus leaving it and its key close it; Shift+Tab from its first control
  goes back to its key, Tab from its last on to the light, or past it to
  the next that can take the focus where the light is disabled (Sushi not
  saying whether the plugin is on). In Play the ears,
  Remove and the pedal are held, in place: unlit, `aria-disabled`, an ear
  not grabbed, and a press, drag or arrow says "Edit first" (`deskUnitKeys`,
  asking `playHeld`). A refusal marks the key or ear as a refused dial is.
  Past eight plugins the tab row says "+N more" at its right, all of them
  and that the rack scrolls in its `title`, in a place kept empty at eight
  or fewer (`deskRackCount`). `tests/test_ui_desk_keys.py` holds them, and
  walks the rack through Play, a plugin moved by drag, one removed and
  undone, the popover open and a pedal assigned.
- **The panel** (#280's point 3). A unit's **More** opens one panel over
  the rack's frame, from its left edge to 8 px short of the More keys, its
  full height: the frame and units do not move or resize, and every unit's
  More, Remove, pedal key, light and right ear stay in view and pressable.
  Its head: the plugin's tape, its name (cut, all of it in its `title`),
  its own light, which works as the unit's, and **Close**; a hidden tab
  slot is kept for the panel's later uses. Its body scrolls inside it and
  holds **all of the plugin's controls, on or off**, as the old rack's open
  row has them: the profile's groups and labels, its advanced ones under
  "More", the ones it hides behind an **All** of the desk's own, or every
  port plainly where there is no profile; dials are the desk's, with ticks
  and a value to type into; switches and selectors are the old row's,
  styled for the desk; each sends what the old row's sends, and a refusal
  is marked as on the rack's dials. Under them, where the rig has pedals,
  the plugin's **pedal settings** (`pedalPanelIn`, the gear's popover's):
  an assignment leaves the panel open and the focus on its select. More
  again, Close or Escape closes it, the focus back on More; another unit's
  More switches it to that plugin. It is kept by the plugin's name
  (`deskPanelKept`): a plugin moved keeps it, and it closes when the plugin
  is removed, the tab, the rig or the screen changes, or Play is pressed.
  Its focus goes in on Close; Shift+Tab from its first control is More,
  Tab from its last goes on to what follows More; what it covers (the
  dials, the left ears) is `inert` while it is open. In Play More is held
  in place, `aria-disabled` and unlit, and a press says "Edit first"
  (`deskMoreKey`, the "panel" row of the Play rule). `tests/test_ui_desk_panel.py`
  holds it, and walks what the panel does not cover through it opening,
  switching, closing for Play and opening on a plugin that is off, and its
  own head while it is used; the rack's walk adds More pressed in Play and
  the panel opened and closed.
- **The left column: Tuner, Song and Record** (the review's observations
  31, 33, 34 and 35). Three plates, one under another, each a fixed size,
  their figures tabular in boxes of their own; the serif only for names
  (the tuner's note, the song).
  **Tuner**: GET /tuner's answer, read ten times a second whenever a rig
  is up, muted or not (muted, it reads on in its place: nothing moves): the note big, its octave, the
  cents signed ("−14¢") and a word ("In tune", "Flat", "Sharp"), and a
  needle over −50 to +50 cents with the in-tune box (±3 cents) at its
  centre; green in tune, amber out. Nothing heard, or nothing read yet:
  "—", "No note", greyed, the needle at the centre; a rig with no tuner says
  "No tuner" in the same place. The note's box holds the widest name the
  agent sends whole (D#; a sharp is "#"). Only the needle moves (`deskTuner`).
  **Song**: "3 / 12 · friday-crown", the song now, "Next · electric-delay",
  and **Next**, which makes pedal C's call (POST /rig/setlist/next, the
  agent's `_song_change` "next"), going round from the last song as C does,
  said on the message line ("Song 4 ·
  electric-delay"; not an Undo step). **Back**, under it (#317), goes to the
  song before, and stops at the first: the owner was told and has not asked
  for it to go round. One press, in Play and in Edit: C
  never asks twice. Its `title` is "Next song. Pedal C does the same." where
  the pedal board gives C that job. With no setlist the plate keeps its size
  and says "No setlist", and Next is held in place with the reason in its
  `title` (no rig, no setlist playing, the agent not answering); held too
  with no next song, or the setlist unreadable, and while the agent is busy
  (another page's switch, or C's), "Waiting", the line saying it is busy
  (`deskSong`, `deskBack`).
  **Record**: one key, **Record**, and **Stop** while a take runs (red, lit;
  the take's Stop, never the rig's, its detail in its `title`: "Stop the
  take, NAME. Nothing is lost."), and a well saying the state once ("Ready ·
  take 02", "Recording · take 02"), the take's time, a meter a stem (GET /record/levels, standing bars, red at a clip),
  and "5 stems · 11 h left". The key keeps its one word while a take
  starts or stops; the well says "Starting…" or "Stopping…". After a stop
  the agent accepted, the plate is ready at once ("Ready", then "Ready ·
  take 03" once GET /record answers), never "Asking" between
  (`recordStopped`). They send POST /record/start with the agent's name and
  POST /record/stop, in Play and in Edit; a take is not an Undo step. A
  stop is said on the message line, "Recorded NAME", with `take check`'s
  verdict and the take's folder in its detail (`recordOutcome`,
  `takeVerdict`): "0:42 · Whole · 3 stems · nothing lost", gone after
  `NOTICE_MS`; with problems, their number and the first, and it stays
  until it is dismissed. The take's time is the
  recorder's (GET /record's `elapsed`, by its clock), counted on by this
  page's clock between answers (`elapsedNow`), so a phone whose clock is
  wrong still shows the take's length. A take
  is never named on the desk (the owner, 5 Dec 2026: TAKENAME, dropped). Where
  nothing can be recorded the well says why in a word or two ("No
  recorder", "Old run", "Not answering", "No rig") and the reason is in the
  `title`s; Record stays in place, held, and a press says it on the message
  line and sends nothing (`deskRecord`). A take that stopped writing (GET
  /record's `error`, a disk that filled) says "Not writing · take 02" in
  the well, red, and that it loses what it captures until Stop; one losing
  frames while it still writes (`lost_frames`), "Audio lost · take 02",
  with how long that is; either lights the Record lamp red, and the key
  stays Stop (`recordTrouble`). A Record refused for want of room (409
  `space`) says "Disk full · not recording" on the line, the seconds that
  would fit and the agent's sentence in its title.
  Every key in the column is built once and drawn in place, `aria-disabled`
  (never `disabled`) while it cannot act, so the keyboard's focus stays on
  it. `tests/test_ui_desk_left.py` holds it, and walks the column through
  the tuner's values, a song changed by Next, no setlist, recording on and
  off, no recorder, and Play and Edit.
- **The mix: a strip per channel** (the plan's ninth step; the review's
  observations 15, 16, 18 and 50), in the plate right of the rack. Two
  strips in sight, each a fixed size: the channel's name (the serif, cut,
  all of it in its `title`), a vertical **fader** (a 6 px track, the
  accent's fill from the bottom, a 24 px cap), its level in a well
  ("+0.0", "−6.0", "−∞") and **More**, a key a thumb high. One channel
  leaves a blank strip in the second place; three or more scroll sideways
  inside the plate, a strip a wheel notch (or by the keyboard, which brings
  a strip it lands on into sight), and "+N more" in the plate's head says
  how many are out of sight. A strip's size never depends on its name, its
  level or how many channels there are, and strips are kept by their
  channel's name, so a channel coming or going moves no other strip and
  leaves the focus where it was. Left of each fader a lane of the fader's
  height holds the blend's cuffs where the channel is in one, and stays
  empty, its room kept, where it is not (below).
  The fader is the old strip's volume: the same scale (−∞, then −60 to
  +6 dB, sticky at whole dB), keys (arrows half a dB, with Shift a twentieth
  of a dB, PageUp and PageDown 5 dB, Home −∞, End the top, never down to it from
  over the top; `volumeKey`, which the old fader now uses too), wheel and
  call (POST /live/parameter, the send's `gain`), sent as it is dragged
  where the well's tenth of a dB changes (`deskFaderMoved`; never by
  comparing floats, which most tenths do not give back), the newest value
  winning, so a drag is one Undo step (`history.py`
  merges a parameter's changes). Taken by its cap it follows by the
  distance moved; pressed elsewhere on it the cap jumps there. It is a
  `slider` (vertical) to the keyboard and a screen reader, its value said
  as the old fader says it. **In Play the faders and More are held**: in
  place, faded, `aria-disabled`, and a press, a key or a drag says "Edit
  first" on the message line and sends nothing (the Play rule's
  "channel_volume" and "channel_panel" rows). Mute and the master are not held. A fader a MIDI
  blend drives is off in both modes, its title saying so (`deskFader`).
  **More opens the panel over the rack for the channel**: its input (the
  file's, in a well, and Change input's pickers with **Apply**), its order
  (**Left** and **Right**, the old strip's move up and down in the file),
  **Load** (a channel of any rig, #208; **With amp** where the old Load…
  offers it), **Remove** (what goes, in a well) and, where the rig has
  pedals, the channel's **pedal settings**, the old strip's, their labels
  in sentence case (observation 16, here and in the gear's popover). Each
  key makes the old strip's own call (`changeInput`, `moveChannel`,
  `loadChannel`, `removeChannel`), and what it said is said on the message
  line in the old strip's words. A key that can do nothing now (no change
  to apply, first or last in the file, nothing chosen to load, the rig's
  last channel) stays in place, `aria-disabled`, and a press says why on
  the line (`deskChannelKeys`). The panel is kept by its kind and name
  (`deskPanelKept`'s `{kind: "channel", name}`: a plugin and a channel may
  share one), stays open as the rack's tab changes, and closes as a
  plugin's does: More again, Close, Escape, Play, another rig, and its
  channel removed (the focus then on the More of the first strip shown,
  brought into sight). Its focus
  goes in on Close and comes back to More, Tab from its last control going
  on to the next strip. **Remove asks on its own key**, the one rule for
  "are you sure?" (only what cannot simply be undone asks): a first press
  arms it in place, red, "Sure?", the line saying "Press Remove again to
  remove vocal and its chain"; a second press removes. Left alone 8 s
  (`CONFIRM_MS`), Escape, or the focus leaving it lets it go
  (`deskArmPress`). Where the agent asks a second question (the removal
  restarts the rig, unsaved changes, MIDI that names the channel) the key
  arms again, "Restart?" or "Drop?", and the next press sends the old
  strip's second call. An armed key that can no longer act (the file read
  again says it is the last channel; a rig starting or restarting) lets
  go, and the line stops asking (`deskArmKept`). Load, With amp and Remove
  also wait while this page starts, stops, switches or restarts a rig, as
  the old strip's do. The Input picker follows the file: an Undo, another
  page or the agent changing the input puts the picker back to the file's,
  and a choice part made is kept while the file is as it was
  (`deskInputDraft`). With amp asks the same way, since it restarts the
  rig; Load acts at once, Undo taking it back. An input changed or a
  channel moved plays once **Reload**, beside Order, is pressed (below).
  `tests/test_ui_desk_mix.py` holds it, and walks the
  plate through a fader moved, a level from −60 to +6, Play and Edit, a
  channel's panel, Remove armed, a long-named channel, and one, three and
  six channels.
- **The library: Rigs, Setlists and Plugins** (the plan's tenth step; the
  review's observations 14, 38 to 42, 43 and 45). Three tabs of the one
  panel over the rack, which for them takes the rack's whole frame. **What
  opens it**: the Rig plate's name opens Rigs, the Song plate's well
  Setlists, and the rack's **Add** (in the rack's head, between the tabs
  and the count) Plugins; each is a key, its edge lit while its tab shows,
  pressed again it closes, and the panel follows it in the keyboard's
  order. The focus goes to the tab shown; the arrows move along the tabs
  (one tab stop for the three); Close, Escape and an opener close it, the
  focus back on the opener pressed (or, for Close and Escape, the one that
  opened it). While it shows, every unit under it is out of the keyboard's
  way (`inert`), so Tab from its last control leaves the rack. The Rig
  plate and the Song plate open it in Play too (looking changes nothing),
  and it stays open as Play comes on, across a rig switched and the rack's
  tabs; Add is held in Play, as every key that adds a plugin is, except on
  its Plugins tab shown, where it closes it (closing wins). The Song plate
  opens on the setlist playing, whichever was last looked at.
  **Rigs**: every rig of config/rigs/, its name in the serif, its channels
  in a word ("2 channels", the detail in its `title`), with **Start** (no
  rig up) or **Switch**, and **Delete**; the rig up says "Up now", its keys
  off. **New rig**, **Save as…** and **Revert…** are one row above the list
  (#319, the owner's #257: in view with a dozen rigs), each opening its part
  under the row, one at a time: New rig's form (the old New rig screen's,
  its width picker's reasons in its `title`, observation 45; its key reads
  "Close form" while it is open; each field a row, its word then its control
  at 44 px, a channel's name field saying Name under its Channel N legend),
  Save as's name and key (the name checked before it is sent by the rule
  the agent saves by, `checkRigName` on `NAME_PATTERN`, save.NAME_PATTERN:
  the key says "Name first" or "Check name" until it passes, the reason
  in its `title`), and the running
  rig's saves, each with its Revert and how long ago in a word. Opening a
  part is looking, so Save as… and Revert… open in Play, what is in them
  held. Each goes through the code the old screens used
  (`lifecycle`, `deleteRig`, `save`, `revertTo`, the New rig form's).
  **Setlists**: a select of the setlists by name alone, their state in the
  `title` (observation 40); **Leave** and **Delete**; its songs, a row
  each, the name cut and never wrapped, "Now" or "Missing" in a box of its
  own, and **Go**, **Up**, **Down** and **Remove**; **Add**, a rig chosen
  from a select that says where each is already ("clean · songs 2, 10",
  observation 42) at the place chosen; and a new setlist by its name. The
  calls are the old setlist side's (`openSetlistNamed`, `setlistLeave`,
  `setlistApply`, `createSetlist`, `deleteSetlist`); the focus follows a
  song moved. Up and Down stand in for the old drag.
  **Plugins**: the old Library's list by kind, searchable, a plugin's
  bundle under its name and "Narrows" or "Mono" beside it, each with
  **Add**, onto the rack's open chain at the place chosen ("After delay",
  the end unless another is chosen), through the old drawer's own add
  (`addPlugin`), said on the line ("Added mda_delay").
  **Play holds** Switch, Delete, New rig, Save as, Revert, every setlist
  edit (Up, Down, Remove, Add, a new setlist, Delete) and every plugin's
  Add, in place, the reason in the `title`, a press saying "Edit first".
  Start, Leave and Go are live. **"Are you sure?" is asked on the key only
  for what Undo cannot take back** (history.py): Switch (not an Undo step,
  and it ends the run's live steps and what was unsaved): a first press
  arms the key in place, red, "Switch?", the line saying "Press Switch
  again to switch to clean"; a second acts; Escape, the focus leaving or
  8 s lets it go (`deskArmPress`). **Go on a song never asks** (the
  owner's decision of 3 Dec 2026), in Play or in Edit, on the rig up or
  another, from the setlist playing or another: its first press plays the
  song, switching rig where its rig is not the one up, and the line says
  what happened, as for any song changed. Its `title` says what it does
  ("Play friday from song 2, clean, on clean: switches rig from
  electric_board. saturday is playing: this plays friday instead. Not an
  Undo step."). Delete,
  Revert, New rig, the setlist edits and Add act at once, Undo taking them
  back; Save as acts at once too (Undo cannot take it back, but it changes
  no sound and loses nothing). A revert the agent refuses over unsaved
  work or a restart arms its key with that question ("Drop?",
  "Restart?"); where the agent answers after another tab was opened, the
  line says "Not reverted", the question in its `title`, and the key asks
  it on the Rigs tab's return. The saves listed are the running rig's. Rows are rebuilt only when what they list changes; a rig's
  channels, a save's age and the song playing are drawn in place, so no
  key is rebuilt under a finger. Stop and Save are the Rig plate's (below).
  Save as offers no restart into the new rig (OFFERS, dropped). A rig
  is added to a setlist by dragging the Add key into a gap in the songs too
  (#316). `tests/test_ui_desk_library.py`
  holds it, and walks it through Play, a key armed, a name typed, a
  setlist playing and a song played that switches rig.
- **The Rig plate's keys** (the plan's eleventh step; #280.7, observations
  25, 32 and 44). Left of the rig's name, one key, 84x64, that is **Start**
  with no rig up and **Stop** with one; right of it **Save**, 72x64. The
  rig's name still opens the Rigs tab. Both go through the calls the old
  screens made (`lifecycle`: POST /rig/up `{config_name, rig: true}` and /rig/down;
  `save`: POST /rig/save), and both are live in Play, as Start, Stop and
  Save always were under the lock (`PLAY_RULE`; none is in `OLD_LOCK_OPS`).
  **Save** is lit while the agent has seen changes no save has written,
  their count in its `title`, and pressable unlit too ("Nothing unsaved
  seen: Save writes FILE anyway", and "No unsaved changes seen since
  …"), since the agent sees only the changes made through it
  (`deskSaveKey`, `saveView`). With no rig file to save into it is off,
  "No file": a v1 run, started from a v1 config by an older sushi-rig, is
  told to restart it, which runs config/rigs/NAME.yaml, and save that.
  **Stop asks on its own key**: a first press turns it red, "Sure?", and
  the line says "Press Stop again to stop electric_board: the sound
  stops"; a second press asks the agent which rig is up (GET /rig) and
  stops it only if it is still the one armed for, else says "Rig changed ·
  not stopped" (a pedal may have switched rig since the last poll, and
  POST /rig/down names no rig; a switch in the moment between the two
  calls is not caught); Escape, the focus leaving, the screen changing,
  another key's question, the rig stopping or switching elsewhere, or
  eight seconds let it go (`deskArmPress`, the desk's one arm rule). Its label is "Stop" alone,
  the rig's name in its `title` and accessible name (observation 32).
  **Start is one press**: this browser keeps the last rig it saw up
  (`sushi-rig.last-rig` in localStorage; a rig started from a pedal or
  another page counts, and another tab's is this tab's at once; only a
  name the agent's `CONFIG_NAME` takes), and with no rig up the plate shows that name and
  Start, green, starts it. With none kept, or one config/rigs/ no longer
  lists, Start is still "Start", never held (observation 44), and a press
  opens the Rigs tab with the focus on it, closing back to Start. Where
  storage refuses (a private window), the rig is kept for the page's life
  only. The agent does not remember the last rig; the browser does.
  **Save is lit** while the agent counts unsaved changes, the count in its
  name and `title`; unlit it still saves; busy while
  a save, start, stop or switch runs (the agent's or this page's); with no
  rig up it is off ("No rig"), a press saying so.
  **A refused start says what to do** (`deskRefusalWords`), from the
  agent's own words (POST /rig/up's 409 carries no code: its `reason` is
  `up`'s warnings, then the supervisor's `RigError`). The audio interface
  missing ("role 'guitar-in': no live port with alias 'Audient
  iD14:capture_AUX0' — is the interface connected…") reads **"Interface
  not connected · plug it in"**, the `title` naming the device and what to
  press next, then the agent's words whole. The others it knows: the rig
  file gone, plugins or an amp model missing, PipeWire not read, wiring
  refused, a rig or an old rig's processes still up, another Sushi, Sushi
  not starting, the machine file or the rig file unreadable, a timeout, the
  agent busy or silent; anything else is "Not started ·" and the agent's
  first words. The Agent lamp the agent's record of it lights says the same
  words on the line while no rig is up; once one is (started from the CLI,
  say), that advice is over and the lamp says its own "Agent: last error". `tests/test_ui_desk_rig.py` holds it, the refusals
  made by the real code (`prepare_rig` over the rig machine's PipeWire
  graph with the interface taken out), and walks the plate through Stop
  asking, Save lit, no rig, a refused start, and Play and Edit.
- **The panel's Takes, Pedals, Messages and Help** (the plan's twelfth
  step, its second part; the review's observation 26). Four more tabs in
  the panel over the rack, after Rigs, Setlists and Plugins: seven in the
  head's one row, 80 px each, a word each, the panel's name and light
  hidden while the library shows (it never showed them). Each is opened
  by a part already on the desk, which keeps its place, size, words and
  roles: a key with no words of its own lies over it (`deskHitKey`), the
  keyboard's and the reader's, while the pointer presses the part itself;
  the part's edge is in the accent while its tab shows, and pressed again
  it closes the panel. **The message line** opens Messages; **the Record
  plate's well** (its state, time and meters) opens Takes; **the Status
  plate's Pedals lamp** opens Pedals, its key a thumb high from the lamp's
  top into the plate's margin, over no other lamp. **The Load plate's
  well** opens Help, for the visualiser's settings in it (the plan's open
  choice, made in its third part: the visualiser costs load). Escape gives
  the focus back to the part's key; the panel follows it in tab order. A
  drag across a part, or a press that ends a selection of its words, is
  not a press; a double click leaves the panel as it was before it. The
  line's live region is its words alone, not the key over it.
  **Messages**: the rig's problems (the old status zone's boxes,
  `problems`), each with **Dismiss**, which hides it in this browser until
  it happens again, by the old x's rule and storage (#261: `dismissKeys`,
  `sushi-rig.dismissed`); **Show hidden**
  (`showAgain`) with "n hidden" beside it, off in its place while none is
  hidden; "All hidden" where every one is. The lamps still say what is
  dismissed, as before. Then every message the page keeps, newest first:
  those on the line now and those gone from it (the old activity zone's
  "+n" past, `activityRemember`, now kept by the desk too), each with its
  time, its few words and **the whole of what it said, wrapped, never cut**,
  so a phone reads it without hovering; a line that only repeats the title
  or begins a later one is said once. A red lamp is one message for as
  long as its fault lasts, its words (a count of stuck calls, say) drawn
  in place: its id is the lamp and the fault's kind, not its words, so a
  hung Sushi does not fill the past and push real messages out. A message
  its region can take back (the old zone's x) has Dismiss, which takes it
  off the line; it stays in the list, with the earlier ones. "Takes not
  read" is the old player's failure too: Dismiss takes it off the line only, and the Takes tab still says it. **Takes**: the takes folder (the old
  rack's line) and **Open folder** (POST /takes/open), which works on the
  rig's own machine only: from a phone it stays in its place, off, "Not
  here", its `title` saying why. Then the old player's takes (GET /takes,
  read when the tab opens, with Read again and after a take stops while it
  shows; nothing asks for the takes otherwise; one asked for while a read
  is out is made once that one is in): a take to
  choose, its cover over its stems where it has one ([A take's
  cover](#a-takes-cover)), and each stem in the browser's own audio element with **Save**,
  paused once the tab no longer shows (another tab, the panel closed, the
  screen changed), as the old player stops on close. **Pedals**: the device and its state, each control with its light
  (lit while heard), what it does on this rig, "Every rig" where its job
  is the machine's, an expression pedal's value; a rig file's line that is
  not used says "Old line" under its row, with **Drop** (POST
  /rig/midi/assign, the old Drop's call; Undo puts the line back). Where
  the machine has no pedals it says "No pedals". Assigning a pedal is a unit's pedal key and a channel's panel (above). **Help**: links into the
  guide, twelve keys of a word or two, each `?from=desk`, so the guide's
  "Back to the rig" comes back to the desk (`guide.BACK`). Under them, the Visualiser's settings (below) and **Phone**:
  the address a phone can open, as a link, or "Localhost only" where the
  agent listens on this machine alone (`R.deskPhone`, #316). **In Play**
  every tab opens, as looking is live; Dismiss, Show hidden, Open folder
  and the takes are live, as they were on the old screens (the x was never behind
  the lock; the takes have a `PLAY_RULE` row of their own, "live", and are
  not in `OLD_LOCK_OPS`); Drop is held, "Edit first", as the old lock held
  every pedal edit. None of these asks: Drop is taken back by Undo, and
  the others change nothing on the rig. The old pedal result's offer to restart and the old Broken band's fix
  keys are not on the desk (OFFERS, dropped): a failure a restart brings
  back is said on the line with the keys that do it, "Amp exited · Stop,
  then Start" (`deskBroken`, #315). `tests/test_ui_desk_tabs.py` holds it, and walks
  the message line, the Record plate and the Status plate through each tab
  opening, and the tabs and keys through Play, a problem dismissed and
  shown again, each tab in turn and a pedal heard.
- **The rest of the twelfth step** (the plan's pull request 12, its third
  part; the review's observation 27; the owner's request of 3 Dec 2026).
  **The blend's cuffs** (#222) are on a blended channel's strip, in the
  lane PR 9 kept left of its fader: the pedal's travel upright, heel at
  the foot and toe at the top, as the fader's scale runs, with the span
  between the cuffs lit and the pedal's own place marked where it is read
  (`deskCuffs`). They are the old strip's cuffs: the same limits, keys
  (`cuffKey`), stacked cuffs pulled apart by the way the drag goes
  (`deskCuffPick`, the old `cuffPick` turned upright) and call (`cuffCall`,
  the old pedal assignment, POST /rig/midi/assign), sent once let go, so a
  drag or a key held is one change and one Undo step (a key is let go on
  the key-up of the key that began the change, so Shift tapped while an
  arrow is held sends nothing). Each is a vertical
  `slider` 44 px wide, its percent in a chip beside it while dragged,
  keyed, hovered or focused. A channel in no blend has none, and its lane
  stays empty; the cuffs coming or going move nothing. **In Play they are
  held**, as the old lock held them (the "blend" row; "pedal" in
  `OLD_LOCK_OPS`): in place, faded, `aria-disabled`, a press or a key saying
  "Edit first" and sending nothing. A blend made from another page shows
  once the page reads the rig's MIDI again (a run changed, or a reload). **Reload** (#142's, the old activity zone's, the
  same call: POST /rig/reload) is in a channel's panel, beside Order,
  where the edits it plays are made. The well beside it says what a
  reload would do ("Live" or "Restarts", the file's diff in its `title`),
  or why it cannot: "No rig", "Reading", "Won't load", "No change", the
  key then off in its place (`deskReloadKey`). A live reload with nothing
  unsaved acts at once, Undo taking it back. One that restarts the rig
  asks first ("Restart?"), and one that drops unsaved changes asks
  "Drop?", by the desk's one arm rule: Escape, the focus leaving, another
  arm, a screen change, Play or 8 s let it go, and so does the file or
  the unsaved count changing under it (`arm.over`). Where the agent asks
  after a press, the key arms again with its question; where the panel
  has closed (or shows another channel) by the time it asks, the line
  says "Not reloaded", nothing is kept to be asked elsewhere, and the
  next press asks again (`deskReloadUnasked`). Held in Play (the
  "reload" row, as the old lock refused it). **The visualiser's settings**
  are a Visualiser section in Help, after the guide's keys (seven tabs and
  Close fill the head's row, so an eighth would cut a label): a
  **Visualiser** switch, **Idle time** in seconds (3 to 600; a value out
  of range is put back to the one kept), **Show now**, and the **Input**,
  **Channel** and **Look** pickers, with screensaver.js's note in a well
  under them (`deskVisualiser`). Each label is a word or two, the old foot
  line's sentence in its `title`. They are the foot line's own settings
  (`sushi-rig.visualiser`, in this browser), set through screensaver.js
  (its `sushi-rig:visualiser-set` event) and drawn from what it says
  (`sushi-rig:visualiser`). The inputs are named once the browser has listened; focusing
  Input asks for them. Live in Play (the "visualiser" row): they change
  nothing on the rig. The Load plate's well opens Help, its key over the
  well as the other openers' are. **The amp's model bar**: in the amp's
  panel the bar the model's name was in is the model picker, showing the
  model playing until another is chosen, with **Load** at its end
  (`deskAmpBar`); the separate Model line is gone and the levels moved
  up. The model's notes and description are under the bar, as before
  ("Model notes" with a chevron that turns in place as they open),
  and Load is as it was (a first press "Restart?", the same let-go rules,
  held in Play, let go when the model changes under it). While the agent
  is busy, Load is put away but keeps its room, so the bar holds its
  width. **Six channels**: the rack's tab row (509 px) cuts the fifth
  channel's tab by 3 px, and the sixth's and Master's are past its edge.
  Not fixed: fitting them needs narrower tabs, which moves and resizes
  every tab. `tests/test_ui_desk_rest.py` holds it, and walks the cuffs
  coming and going, dragged, in Play and with a percent shown; Reload's
  panel through a file changed, armed and played; Help through each
  setting and Play; and the amp's bar through a model chosen, Load armed,
  a long name and the agent busy.

## Dials and faders

What every dial and fader on the desk shares, from the page before it
(2026-11-06 and #137), decided in `rig.js` (`dragPosition`, `sticky`,
`stepped`, `scrolled`, `wheelNotches`, `parseTyped`, `volumeKey`), each tested
on its own.

- **A dial** is dragged **vertically, 320 px for its whole travel** (on a
  phone, sideways), with the pointer captured, so leaving the dial mid-drag
  does not drop it; **shift, or a second finger, is a tenth of the speed**.
  **The wheel and a trackpad** step it a notch at a time, but only over the
  dial or fader itself, only when it can be set, and only when meant: the
  pointer has rested on it 300 ms since it arrived and since the page last
  scrolled, or it has the focus. Otherwise the wheel scrolls the page. A step
  is about 1 % of the range, rounded to 1, 2 or 5 times a power of ten, so
  steps land on values one would type (a 0-to-1 Drive in 0.01, a 900 Hz Tone
  in 5 Hz; an integer one at a time; a log scale 1 % of its travel). The keys
  do the same: arrows a step, PageUp and PageDown ten, Home and End the ends.
  **Whole numbers are sticky**: within 0.15 of a whole number in the units
  shown, a drag lands on it and holds it until 0.35 away; a normalised 0-to-1
  parameter with no unit is held to hundredths instead. Fine control does not
  snap.
- **A typed value** (a dial's field in the panel, a strip's level, the
  Master's): a click selects it, Enter or leaving commits, Escape puts it
  back; it is read with or without the unit, a typographic minus, a comma,
  "-inf"; clamped to the range; exact, never snapped; and nonsense is refused
  in place (its reason in the title) and not sent. A poll never writes into a
  field that has the focus.
- **A scale.** A control no profile judged (a plugin with no profile, a
  parameter its profile does not name, one shown by **All**) turns on a log
  scale where its range is above zero and its top more than ten times its
  bottom (`R.plainScale`, `LOG_RANGE_RATIO`); linear otherwise. A profile may
  give a control that sets several of the plugin's parameters at once (its
  `controls`, `profile.py`): the hall's **Mix**, 0 to 100 %, sets its dry
  level, early reflections and tail along an equal-power curve, each step one
  `POST /live/parameters` of the three, all or none, one change in the log
  and one Undo (`R.mixPath`). A control may drive one parameter over part of
  its range instead: the shimmer's Mix (its Dry/Wet, 0 to 0.15) and the tape
  echo's Mix, Repeats and Level ([the effects guide](../guide/effects.md)).
  These bound the page only: a rig file can still set the parameters to
  anything.
- **A volume** is one fader in dB: **−∞, then −60 to +6 dB**, where −∞ is the
  gain's own floor (−120 dB), so one parameter is the volume, one undo puts
  it back and one line of the file holds it. A channel's is its send's gain,
  its `level:` (#101); the master's is the master track's own gain, saved as
  `master: level: <dB>`, and stops at **0 dB** (`MASTER_VOLUME_MAX_DB`, #137):
  Sushi applies it after the master's limiter, so above unity it would lift
  what the limiter let through. The agent refuses one sent past it (400). On
  a rig started before the cap, a master over 0 dB says "over the top": a
  step up sends nothing, and a step down goes to 0 dB (`overTopNote`). The
  wheel is 0.5 dB a notch (a tenth with Shift); the arrows 0.5 dB (a
  twentieth with Shift), PageUp and PageDown 5 dB, Home −∞, End the top. A
  channel a MIDI blend or a volume pedal drives cannot be set from the page
  (the pedal's next move would undo it), and says "Pedal sets it".
- **The compiler's copies to stereo, and "mono".** A copy to stereo
  (`<plugin>_to_stereo`, stereo.py) is the compiler's, and is shown nowhere:
  not as a unit, nor among lights, unsaved changes or undo. The plugin a copy
  follows is marked mono on its unit (#316); where it follows a stereo plugin
  on the same chain, with nothing mono between, the Plugins tab says
  "Narrows" before it is added, since Sushi gives a mono plugin channel 0
  alone (#119). Each plugin's width comes from plugin-ports.txt, the
  compiler's own table, as `width` on `/live/plugins`.

## How it reads the rig

It polls `/health` once a second, and `/live` only while a rig is up: a rig
that is down is shown as a state, in grey, not as an error a second in the
console (#111), while a `/live` failure with the rig up is still shown as the
failure it is. `/live` is a full read of Sushi, on the laptop that plays, so
while the agent's push stream (`/events`) is open the poll reads it every 5
s (`R.LIVE_STREAM_MS`, `R.pollReadsLive`; the rig review of 4 Dec 2026, A3):
the agent pushes every change it makes or hears, a CC Sushi maps included,
and a push reads `/live` at once, as does a gesture of the page's own. A
poll starts a second after the last one ends, so the read is due a second
short of the 5 s and comes by then and one poll's own time. With
the stream down, or no good answer of this run held, it reads it every
second as before. The stream counts only while the agent is heard on it
(`R.streamHeard`): its `hello` as it opens, each `changed`, and on a quiet
stream a `heartbeat` every 15 s. One left open with nothing on it for 30
polls (a phone that roamed off the Wi-Fi, a laptop gone without closing the
connection, which an EventSource reports as open for as long as its socket
is) is taken for gone, `/live` read every second, and opened again; a quiet
stream that is fine has had two heartbeats by then and is kept. The
stream's first open reads the rig at once when a read of it began before the
stream was there to say what changed since. A change Sushi makes that the agent neither makes nor
hears (a MIDI device linked to Sushi by hand, which the agent does not
listen to) shows up to 5 s late, and so does Sushi going quiet
("Sushi unreachable"), which no one pushes: a crash the supervisor records
is pushed. Load and xruns come from `GET /rig/load`, asked every two seconds
while a rig is up: one `pw-top -b -n 2` at a time, its sample shared by every page
asking within 1.5 s, so two pages do not keep pw-top running beside the rig. The Load plate's load is the rig's nodes' share of the
block (B/Q, summed as `sushi-rig top` sums it) against the block's length from
Sushi's driver, and its xruns count those since the page opened, per node, marked
when rising. A
pw-top that is missing or fails shows as "unreadable" with the reason. The
same sample is what the agent reads before an add (#137), so the figure in an
`over_budget` refusal is the one the Load plate showed. Read during the master's dip
around an add, a remove or a move (#137, [the agent](agent.md#the-dip-around-a-chain-edit)),
`/live` gives the master's `gain` as the level the dip puts back, so the
MASTER fader does not flick to −∞ and back. Each
change is sent as it happens. A change the agent refuses shows the agent's
reason on screen, beside the knob; nothing is put back without saying why.
A refusal is certain, and said so: "Not changed: delay · Feedback" on the
line, "Refused: " and the reason in the control's title, "A change to delay
was refused." on its tab. A change that may have been made all the same is
said as that (`R.writeUncertain`): no answer at all (the connection
dropped), a 504, or a 502 the agent marks `not_held` (Sushi did not
confirm the set within about 0.5 s, and the value may land after): "Not
confirmed: …", "Not confirmed: " and the reason, and "A change to delay
may not have been applied." A 504 is said so even where nothing was
changed (the agent's first question to Sushi, its version, not answered
within 2 s: Sushi not answering), which errs on the safe side. The page
tells a 502 by its code alone, never its words: a 502 with no code is
said as a refusal. That is not yet true of every 502 the agent gives
with no code: a set past the agent's strict timeout ("may or may not
have been applied"), Sushi gone during the change, and
/live/parameters (the mix's knob, whose answer drops the code) may have
landed too. #367, an agent change, marks each of those `not_held`.
Mute all ("Not confirmed" on the line, past its 15 s limit as before), a
pedal's assignment ("Not confirmed: A: …"), a unit's keys (remove, move,
its pedal: "Not confirmed: " in the title, and the line's "Not
confirmed: move delay up" or "Not confirmed: remove delay", not "Not
moved" or "Not removed", `R.failedTitle`) and the channel panel's Load,
Remove and Reload (their titles, and the line's "Not confirmed: load
spare / lead onto vocal", "Not confirmed: remove vocal" or "Not
confirmed: reload electric_board", not "Not loaded", "Not removed" or
"Not reloaded") take the same decision.

**Changes are pushed (#139).** While it is shown, the page holds
`GET /events` open ([the agent](agent.md#pushed-changes)): a server-sent event
stream on which the agent says, as it happens, that something changed: a
knob, fader, bypass, move, add or remove from any page, an Undo, a rig
started, stopped or switched (from a page or a pedal), a save, a recording,
a pedal heard (its light), a crashed child. The page then polls at once, the
same poll it makes every second, so a knob turned on the phone moves on the
laptop within a fraction of a second rather than up to a second later
(measured in Chromium against the fake rig: about 0.1 s for a bypass, 0.2 s
for a knob turned 0.6 s after it). The event names what changed and carries
no state: the poll is the one place the page puts its answers together. What
a push costs is bounded: an event that names only `midi` (a control's
count, its light; a Program Change; what became of the last message) reads
`/health` alone, kept only if no poll began meanwhile and it shows the same
run and nothing running (else it is a whole poll); a pedal that moves a
parameter through Sushi's own mapping (a sweep, a volume, a blend, a heel's
snap) is pushed as `live` too, and read as any change is; and a push reads the whole rig at most
twice a second a page (`PUSH_LIVE_MS`, one read at the end covering
everything pushed meanwhile). A swept pedal or a knob dragged on another
device is then the second's poll and two reads a second on each page, and
the agent answers pages that ask for `/live` together with one read of Sushi
([the agent](agent.md#pushed-changes)). Measured against the fake rig, three
pages, two seconds each: 40 footswitch presses cost 6 reads of the rig (27
before this bound), 40 knob changes 18. The poll stays,
at its second: for what the agent cannot see (Sushi's own MIDI mappings
change Sushi without it), and as the fallback when the
stream is down. The browser opens the stream again by itself after the agent
restarts or the network drops, and the page polls as it does, so what it
missed meanwhile shows; a stream the agent refused (too many open, 503) is
tried again after 10 s. A push that comes while the page's own write is in
flight, or within 0.3 s of its end (`PUSH_HELD_MS`), is read when that time
has passed: a read landing between a write and what the page does with its
answer (closing a panel, giving the focus back) took the focus away. By
time, not by the write being in flight, since its answer usually comes
before the push. A command starting (a
start, a switch, a save) is not pushed, only its end: while one runs the page
draws no chain, and most take a fraction of a second, so pushing the start
made every open page drop its chain and draw it again for each. A long one
shows at the next poll, as before. A tab in the background gives its stream up, and
takes it again when shown: a stream is one of the six connections a browser
keeps to the agent over HTTP/1.1, which all its tabs of the page share. A
page of another site cannot open one (the cross-site guard, 403).

## Skins

A skin is a stylesheet chosen per browser, loaded after `style.css` (the UI
plan's pull request 16). Rack, the desk as the mock-up "Rack" drew it, is
the default: `skins/rack.css`. A skin holds what a skin changes: the
palette, every colour either sheet uses, by name (below), and the desk's
paint, each surface's ground and shading in its states (`background`,
`box-shadow` and `filter`, under the same selectors as in `style.css` and
in the same order). `style.css` keeps where everything is and how big, the
type, the scale, and the comments that say what each rule is for; its
colours are the skin's names. The page's other sheet, the guide's
`guide.css`, is not skinned. The choice is `sushi-rig.skin` in the
browser's storage, read by `skin.js`, a plain script `index.html` runs
before the body is drawn, so a choice is the page's from its first paint;
one the page does not know is Rack, and so is storage that refuses. It is
said on `<html>` as `data-skin`. Moving the paint into Rack's sheet changed
nothing drawn: over ten states of the desk (Play, Edit, Messages, the
Setlists, Rigs and plugins panels, the Pedals list, muted, a plugin off and
the engine down) at seven sizes (1280x800, 1440x900, 320, 360, 390, 430
and 844 sideways), every element's computed style was the same before and
after, none of 29.4 million values differing, and 60 of the 70 screenshots
were the same bytes, the other ten differing by at most 5 in 255 on a
channel, less than two runs of the same page differ.

**Glass** (the plan's pull request 17), the mock-up "Glass on the sea":
glass plates, gel keys and lit lenses over a photo of the sea. Chosen in
Help, under Visualiser: **Skin**, Rack or Glass, a key each, the one in use
lit (`R.deskSkinChoice`), kept in this browser. Offered on a laptop's width
only: the desk stacked (a phone, or a window 932 px wide or under) has no
Skin in Help and is always Rack (the owner: "a phone always gets Option 1,
stacked"), whatever was chosen, and widened again is Glass.

- *Laid over Rack.* `skins/glass.css` is linked after `rack.css`, which
  stays; what Glass does not paint is Rack's, so a part added to the desk
  later is drawn in Rack's paint until Glass gives it its own. Its link's
  media is `not all and (max-width: 932px)`, the complement of
  `R.deskPhoneQuery`, so the browser applies it only where the desk is not
  stacked.
- *Paint only.* Glass sets a surface's `background` (and its attachment),
  `box-shadow`, `filter`, `backdrop-filter`, `border-color`, `color`,
  `text-shadow` and a focus ring's `outline-color`, and one name of its own
  in a rule, `--glass-ring`, used only in a shadow; never a size, a place,
  a border's width, a face or a transform (`test_ui_tokens.py` holds the
  list), so nothing on the desk is
  anywhere else in Glass. The desk's layout tests, the 32 that walk the
  laptop's desk with `assert_holds` (all but the visualiser key's, which
  runs in a browser of its own), run once in each skin (`[rack]` and `[glass]`,
  the `desk_skin` fixture in `tests/conftest.py`, which fails a Glass run
  whose desk was not drawn in Glass's sheet, its sea's gradient on the
  page, as well as one that never asked for it), and changing the skin in
  Help moves nothing on the desk or in Help. Its type is the page's own: the
  mock-up's faces would have to be bundled, and are not.
- *Its colours* are named in its own `:root`, beside Rack's and never
  Rack's again: lime for going and on, coral for what stops or is armed,
  sun for what is lit, aqua for what is open or shown, the gel's ink and
  rim, the lens and the glass. A lamp's word is the lens's light where it
  is on and a dimmer blue where it is off (`--lens-text-dim`).
- *The focus ring* is three bands, 2 px each, white, orchid (`--orchid`)
  and near-black (`--orchid-ink`) from the control outward, where the
  page's is an outline in the amber accent, which a key lit in the sun hid,
  and where orchid alone was lost in a lit key's glow and on the glass
  (about 1:1 against both, measured). At every point round a focused
  control, one band or another, as drawn, is 3:1 or more against what it
  covers there, the glass, a lens, a key's face or a lit key's glow:
  measured band by band, each band's own pixels against the same pixels
  unfocused, on Play lit, Start lit, Mute lit, a plain key, a lens, a dial
  and a key in the mix, 3.41 at the worst (Play lit, beside Edit), 4.1 or
  more on the rest. The orchid between is 3:1 or more against the white
  and the near-black. A focused desk key, well, tab, dial, unit key or
  light is raised above its neighbours (`z-index: 1` in `style.css`, which
  moves nothing), since a key 4 px away would otherwise cover the outer
  band, Play's under Edit. Below 3:1 at some point, or with points where
  no band shows, measured over all 50 controls the desk draws and not
  fixed: Next, Back and Record held and a pedal's faded keys (about 1.13);
  the Visualiser key, faded (no band's own pixel found); a unit's lights
  (1.07 to 1.1); its round remove keys (1.12 to 1.16); the rack's "board"
  tab (2.71, points missing); a unit's dials (1.16 to 1.17, the ring cut
  top and bottom by the unit's frame); `.desk-hit` (2.2, clipped); and a
  unit's ears, `.desk-handle-left` (1.0, points missing). On screen most
  of these bands are visible: they fall short where a frame cuts or covers
  the ring, or the control is faded. The help link,
  `a.desk-key.desk-help-link`, is static inside `li.desk-help-item`, so
  the raise does nothing there and its ring is not raised. It is drawn as
  shadows, so nothing moves, the control's outline made transparent (forced colours, which drop
  shadows, repaint the outline: not tested). The focus never writes `box-shadow`:
  it sets `--glass-ring`, and each focusable control's shadow in Glass
  names it first, before its own shadows, so a key keeps its drop and its
  glow under the ring; a control whose shadow is Rack's or `style.css`'s
  has it repeated in Glass with the ring first. Where `style.css` draws the
  ring inside a control (a negative offset: a key in the mix, whose frame
  cuts what passes its edge, a rack unit's ear), the bands are inside too,
  the near-black at the edge. `test_ui_skins.py` focuses every such
  control the desk draws, its panel at each tab and on each unit, Play,
  Mute lit and the rig down, and checks its shadow is the bands and then
  its own, and that no other shadow and no box changes. A value field's
  focus is its border, orchid.
- *First paint.* `skin.js` writes Glass's link with `document.write`, the
  one way of adding it that holds the first paint until the sheet is in (a
  link added as a node, or its media changed, does not, in Chromium); on a
  phone, whose link's media is unmet, nothing waits for it. A choice made in
  Help links or unlinks it at once.
- *The sea* is a photograph bundled with the page (`skins/sea/sea.jpg`,
  1920x1080, 97 KB), so the rig needs no internet, and asked for only where
  Glass is drawn. `skins/sea/SOURCE.txt` says whose it is (Angelo Pantazis,
  on Unsplash, under the Unsplash License), where it came from, how it was
  made and its checksum, which `test_ui_skins.py` holds. The mock-up's own
  photo could not be traced to a source or a licence, so it is not used;
  this is the nearest found that can be bundled, and a dark wash is laid
  over it, as it is lighter than the mock-up's. Until it has loaded the sea
  is its deep blue.

`test_ui_skins.py` holds the link and the choice, Glass where it is drawn
and where it is not, its first paint, Help's Skin, and the sea; the layout
tests hold where everything is.

## The named values

Every colour the page's sheets use is named in the skin's `:root`
(`skins/rack.css`), once, and a rule in either sheet names a colour, never
writes one (#232): no hex, `rgb()`, `rgba()`, `hsl()` or
`hsla()`, and no colour by its CSS name, outside `:root`. The page's scripts
are not held to it and set a few colours of their own: app.js a unit's
swatch (`SWATCHES`, and the amp card's), visualiser-eq.js its drawing. Until
the design review of 1 Dec 2026 twenty colours were written by hand in the
rules that used them, beside the 24 that had names: the same dark amber as
the text on a primary button in six places, the grey of a light that is off
in three. Seven more, with a transparency of their own, were written as
`rgba()`: three shadows under what is lifted over the page, the Library's
backdrop, a hover wash under a box's ×, the busy pulse's ring and the
visualiser's hint. Each now has a name that says what it is for
(`--on-accent`, `--led-off`, `--lamp-off`, `--note`, the muted band's five,
`--shadow`, `--backdrop`, `--accent-halo` and the rest), with the value it
had. Two greys have more than one use, said beside them in the sheet, so a
skin that changes one knows what else changes: `--led-off` is also the
dashed edge of a pedal badge with no pedal, and `--lamp-off` also the record
bar's dot while nothing records. Naming them changed no pixel: every
element's computed colours, box shadows and opacity were read in a browser
before and after, over 26 states of the screens of the time (the old rack,
the stage, the Library drawer, the New rig screen and a rig that is down), at 1280 and at 390 px, and none of
9,596 differed; for the seven `rgba()` names, over 54 states (a crashed amp
and a problem's × pointed at among them), none of 23,024, and each of the
nine declarations that changed computed the same on its own. `--ok` is green
for a part that is up with nothing wrong, the owner's decision of 2 Dec: the desk's lamps, the rig's state word, its Start key, a pedal's light and
the Visualiser switch use it.

`style.css`'s `:root` holds **the scale** the review set, for rules written from now
on: five type sizes (`--size-small` 12 px, `--size-body` 14, `--size-strong`
16, `--size-name` 20, `--size-title` 28), four steps of space (`--space-1`
to `--space-4`: 4, 8, 12, 16 px), two corners (`--radius-box` 10 px,
`--radius-round`), a control's height (`--control` 44 px, a thumb, and
`--control-large` 64) and one fade for anything that cannot be used now
(`--fade`). The rules that were there before it are left as they are, with
their 22 type sizes and ten control heights, and move onto the scale as each
screen is rebuilt; rewriting them in place would have changed how the page
looks, which this change set out not to do.

`tests/test_ui_tokens.py` holds it, reading both sheets as text: no colour
in `style.css`'s `:root`, every name in the skin's a colour, no colour
written in a declaration outside `:root` (a hex, `rgb()`, `rgba()`, `hsl()`,
`hsla()` or a newer colour function, or a colour's CSS name in a property
that takes a colour; `transparent`, `currentColor`, `inherit` and `none` are
not colours of the sheet's own), no value under two names however it is
spelt (`#000` is `#000000`, `.2` is `0.2`; but the one green, whose three
names mean three things), every `var(--name)` a rule uses declared (a
browser drops a property whose name is a typo and says nothing), and the
scale's values. It reads declarations only, so an ID selector such as
`#add` is not taken for a colour. `guide.css`, the Help pages' sheet, has a
palette of its own and is not held to it, nor are the scripts.

## The fonts, and the home screen

**The three fonts are the page's own (#139).** Newsreader (display),
Instrument Sans (body) and Geist Mono (numbers), as the mockups set them, are
bundled in `tool/src/sushi_rig/ui/static/fonts/` and served by the agent, so
the page and the guide are drawn in them with no network. Each is its
project's variable WOFF2, byte for byte, with its OFL licence beside it;
`fonts/README.md` says where each came from, at which commit and version,
and its checksum, which a test holds. Upright only, 375 KB together: nothing
in `style.css` sets italic (the guide's emphasis is the browser's slant of the
upright). `index.html` preloads them, and the page waits for them before its
first draw and before opening its stream (up to 0.5 s), so it is
not laid out in the system's fonts and again a moment later in its own; once
in, nothing reflows. The desk's plates and wells are of fixed size, so a reading
coming in moves nothing (`assert_holds`, in the desk's tests). A browser test with every request to anywhere but the
agent refused shows each kind of text drawn in its font (`test_ui_install.py`,
by what Chromium reports it drew with).

**The desk installs to a phone's home screen (#139).**
`ui/static/manifest.webmanifest`: `display: standalone`, opening on the desk
(`start_url: /`), in the page's ground colour (`theme_color` and
`background_color`, `--ground`), with the page's knob as its icon at 192 and
512 px and a maskable 512 px one (`ui/static/icons/`, drawn as SVG and
rasterised by `tests/ui_icons.py`), and a 180 px `apple-touch-icon` for iOS.
There is **no service worker**: Chromium finds the page installable without
one (`Page.getInstallabilityErrors` is empty), so nothing can serve an old
`app.js` after an update or keep an answer of the agent's. The page's files
are `no-cache` (asked again against their ETag on every load, as before), and
every answer of the agent's is `no-store`. Installing needs what the phone's
browser asks of a web app: **Android's Chrome installs only from HTTPS** (or
localhost), so from the rig's plain `http://<address>:8029/` it adds a
shortcut that opens in a tab, with its bars; behind HTTPS (Tailscale Serve,
a reverse proxy, with `--allow-host`, [the agent](agent.md#another-sites-page-and-dns-rebinding))
it installs and opens without them. iOS's Safari adds the page from **Share →
Add to Home Screen**. Neither is tried on a real phone yet.

## The Help links

The panel's **Help** tab (also opened by the Load plate) opens the user
guides of [docs/guide/](../guide/README.md), which the agent serves itself at
`/help/` (`sushi_rig/guide.py`, #167): no network is needed, so they open at
a venue and from a phone. Its **User guide** section is twelve keys, each a
word or two: User guide, Playing live, Pedals, Recording, Takes, Saving,
Rigs, Switching rigs, New rig, Load channel, The amp and Setlists
(`DESK_HELP`, over `HELP` in `rig.js`), each a full 44 px to tap, the
guide's page in its `title`. Setlists, the last, fills the fourth row of
three, so no other key moved for it.
Each page has **Back to the rig** at the top, kept there while reading, which
returns to the desk at `/` (`?from=desk`, `guide.BACK`; the old screens'
`from` values, from a bookmark, lead there too, and `new-rig` to `/#new-rig`,
which opens the Rigs tab with New rig's form in Edit (the tab alone in
Play), the address put back to `/`). The Markdown is
rendered by a small renderer of the project's own, for what the guide uses;
a link out of `docs/guide/` (into the reference) is shown as the file's
path, since only the guide is served.

The guide is read from the checkout the agent was installed from with
`pip install -e` ([environment](environment.md)), as the rig runs it. An agent
installed any other way has no guide: the Help links stay, and each opens a
page saying so and where it looked (`guide.py` says why they are not hidden).

## The visualiser

A screensaver for the laptop (#176): after a spell with no pointer, touch or
key on the page (30 s unless set otherwise; 10 s before 8 Dec 2026. The
whole setting was always kept, so a browser holding 10 s it was never asked
for waits 30 s now; a time typed in Help is kept, marked `idleSet`), a
visualisation fills
the window and moves with the guitar. Any input puts the page back at once,
and that input reaches nothing under it. Its settings are the Visualiser
section of the panel's Help tab, kept in this browser (`sushi-rig.visualiser`
in localStorage): on or off, the idle time (3 to 600 s), the input and its
channel, **Show now**, and the **Look** (below). The well under them (its
"note") says why it will not start when it will not, and what it heard last.
It runs only on a window at least 900 px wide (`R.VISUALISER.minWidth`), so
never on a phone.

**Where the sound comes from.** The browser's own capture of an input
(`getUserMedia`), through PipeWire's PulseAudio server (pipewire-pulse), not
the agent, which carries no audio: first **the rig's output** (#195), else the
guitar's input. Nothing is added to the signal's path: Sushi's input and
output are as they were, and no delay is added.

**The rig's output** is the master: the master track's outputs (engine bus 0),
after the master chain, the master limiter (#137) and the master volume, so
what the monitors are sent.
Chromium lists no monitor sources, so it cannot be captured from the
interface's sink. The agent offers it **on demand** (`vistap.py`, review of
PR #200), only while a visualiser listens:

- **Asked for.** When the visualiser is about to listen, the page
  (`visualiser-tap.js`) sends `POST /visualiser/tap {"page"}` (from this
  machine only: 403 `not_local` otherwise). The agent starts a `pw-loopback`
  in the rig's group, the child `vistap`, whose playback side is an
  `Audio/Source` named `sushi_rig_output`, described **Sushi rig output**,
  which is what the browser lists. Its capture side, `sushi_rig_output_tap`,
  is linked from Sushi's two master outputs with `pw-link` and read back with
  `pw-link -l`; both sides have `node.autoconnect = false`, so the session
  manager links neither, and the source is never linked to the interface.
  Then its threads are read from `/proc`: one with no SCHED_FIFO or SCHED_RR
  thread is stopped by its pid and refused. The answer, once it is linked and
  realtime, is 200 with the `source` (`node`, `label`), `lease_s` and
  `renew_s`; otherwise 409 with `code` (`not_held`: this agent holds no
  running rig; `off`: started with `--no-visualiser-tap`; `did_not_start`,
  `not_linked`, `not_realtime`) and why, and the page listens to the guitar's
  input instead, as it does if the agent does not answer within 9 s (and
  then gives back a lease the agent may still grant it). A tab hidden while
  the agent answers gives the lease back and hears nothing.
- **Leased.** The page asks again every `renew_s` (10 s) while it listens;
  a lease lasts `lease_s` (30 s) from then. Two pages share one tap, each with
  its own lease, and "Sushi rig output" chosen in Help by hand holds one
  as the automatic choice does. The linger starts when the last lease ends. When the page stops listening (the visualiser goes, the tab
  is hidden, the page closes) it sends `POST /visualiser/tap/release`. With no
  lease held, the tap is kept 3 minutes more, so an idle spell does not change
  the graph every time, then stopped by its pid. On an xrun trip the page
  releases with `"now": true` and, with no other page holding it, the tap is
  stopped at once.
- **Tidied.** It is stopped by its pid when the agent stops (the rig plays
  on), and goes with the group on `down`, a `restart` and a switch by
  restart; the next request starts one for the new rig. While it runs it is
  recorded beside the state file (`vistap.json`, written whole by a rename:
  its pid, group and start time, and its agent's pid and start time), so an
  agent that dies without stopping it (SIGKILL, the OOM killer;
  `KillMode=process` keeps the rig and the tap) leaves it findable: `status`
  shows it (`vistap`), `/rig/load` counts it, doctor's `visualiser-tap` is a
  fault while no agent holds it, and the next agent stops it as it starts.
  Only when its owner is gone (a second agent, on another port, leaves the
  first's tap be), and only that process: a pidfd is opened, then its start
  time and its name (`pw-loopback`) are checked, and the signals go through
  the pidfd. A live switch keeps
  Sushi, its ports and the links (every rig's master is on bus 0). `up` from
  the command line never starts one. A tap stopped on purpose is never
  reported as a crash; one that stops by itself is, as any child ("the
  visualiser tap stopped: the sound is unaffected"), the page's capture of it
  ends, and the page chooses an input again and hears that (the track's
  `ended`), rather than drawing silence. `up --no-visualiser-tap` (or
  `"visualiser_tap": false` on `POST /rig/up`) means it is never offered, and
  `restart` and switches keep that.

What is and is not kept apart from Sushi (review of PR #183):

- **Kept apart: the browser.** pipewire-pulse keeps a buffer of its own and
  the browser reads from it over a socket, so a browser that stalls only
  loses its own samples.
- **Not kept apart: pipewire-pulse's capture stream.** It is a node in the
  graph Sushi's driver runs, a follower of the interface, doing a small copy
  every cycle in pipewire-pulse's data thread (`pw-top` shows it, BUSY about
  17 to 22 µs at the rig's 256 frames). If that thread is late (no realtime
  priority, or preempted), the cycle is late, and Sushi can xrun. This is the
  same exposure as any other client of the graph. A
  `pw-record` or JACK tap would be a node in the cycle in the same way, with
  its own process doing the work (and `pw-record` writing a file from it),
  so it would not be safer, only not via pipewire-pulse.
- **Not kept apart: the tap, while it runs.** Its two nodes are one node
  group linked to Sushi, so followers of Sushi's driver every cycle while it
  runs, and the driver waits for them: when one is late PipeWire 1.0 logs
  `client too slow!` beside `graph not finished`, a cycle the rig did not
  finish in time. Measured in a container (PipeWire 1.0.5, 256 frames, a JACK
  stand-in for Sushi; `tool/spikes/visualiser_audio/README.md`, "The rig's
  output"): BUSY 5 to 13 µs for the capture side and 2 to 3 µs for the source,
  against a 5333 µs cycle; "too slow" about once a second with a
  normal-priority data thread, and with a realtime one once in 20 s in one
  run and five times in 15 s in another (the stand-in Sushi itself three
  times in those 15 s): at once in 20 s, some 360 unfinished cycles over a
  two-hour set. That is why
  it runs only while a visualiser listens, and is refused without realtime.
  `pw-loopback` reads `client.conf`, which loads no `module-rt`, so it is
  started with `PIPEWIRE_CONFIG_NAME=client-rt.conf`. A stream never drives
  the graph, so it cannot take the clock from the interface.
  It is not the default source on the rig: WirePlumber prefers a higher
  `priority.session`, and the tap's is 0 against the ALSA inputs' 1680 to
  2109 (the rig's captured graph); on a machine with no other input it is.

So three safeguards. `sushi-rig doctor`'s `pulse-realtime` says whether
pipewire-pulse runs a thread at realtime priority (from
`/proc/<pid>/task/*/stat`; never a fault, since the rig plays without it).
`visualiser-tap` is a fault when a running tap has no realtime thread, when
the agent refused one for want of it, or when nothing here would give one
(the agent's `Max realtime priority` limit is 0 and `rtkit-daemon` is not
running); the fix is rtkit (`sudo apt install rtkit`), or a realtime limit
for the agent's service: `systemctl --user edit sushi-rig-agent.service`,
`[Service]` and `LimitRTPRIO=95`, only where your account's hard limit allows
it (PipeWire's `limits.d` file gives it to the `pipewire` group): a user
service asking for more than that fails to start, which is why the shipped
unit does not set it. While the tap runs, its nodes are among the rig's in
`/rig/load` (`top.CHILD_NODES`), so its load and its xruns are in the Load
plate's; once it is stopped they are not there to count. And while the visualiser listens, the page watches the xruns
count (pw-top's, as the Load plate reads it, sent to `screensaver.js` as a
"sushi-rig:xruns" event after each sample, about every 2 s): if it rises, the
capture and the visualiser stop and the note says why ("Stopped: the rig
glitched while the visualiser was listening"), and it stays off until the
page is reloaded or the **Visualiser** switch is turned on again. Any rise counts, whatever
caused it: the tap's own included. The trip lets the tap go at once (above),
and the note says so. Which input: one chosen in Help; otherwise **Sushi
rig output**, by the label the tap's answer gives (so a 409 from
`/machine/roles` loses nothing), both channels (said in the
note as "the rig's output: the master, after its limiter"); otherwise
the machine file's `guitar-in` port, by name (the browser lists
`Audient iD14 Multichannel` for the JACK client `Audient iD14`), on the
channel of that port (PipeWire gives the browser a multichannel input's first
two channels as left and right, so `capture_AUX0` is the left); otherwise the
browser's default input, both channels. Chromium's context plays nowhere
(`sinkId: {type: "none"}`), so it adds no output stream; Firefox has no such
option and opens one to the default output, silent. The capture is opened when
the visualiser starts and let go when it goes, and while the tab is hidden it
is let go too (drawing stops and the context is suspended) and opened again
when the tab is shown.

**When it starts.** Only while `/health` says a rig is running (app.js tells
`screensaver.js` after each poll); only in a window at least 900 px wide, so
never on a phone (a phone reaches the agent over plain HTTP on the LAN, which
is not a secure context, so it could not capture anything anyway, and what it
could hear is its own microphone, not the rig); only at `http://localhost` or
`http://127.0.0.1` on the laptop, for the same reason; never under
`prefers-reduced-motion`; never on a software WebGL renderer (SwiftShader,
llvmpipe), which took 1.6 of four cores at 640 by 360 when measured; and
not while the tab is hidden. The decisions are `visualiserGate` and its
neighbours in `rig.js`.

**What it costs.** Nothing until it first starts: the page loads
`screensaver.js` (the timer and the note) and not the drawing;
`visualiser.js`, its presets and butterchurn (192 KB) are loaded on the first
start, and kept for the next. It draws at most 30 frames a second into a
buffer of at most 1280 by 800, scaled to the window, and stops drawing when
the tab is hidden. Measured in a container (no GPU, PipeWire 1.0.5, Chromium
153, a JACK stand-in for Sushi at 256 frames): the capture alone costs
PipeWire's PulseAudio server 1.6% of a core and Chromium about 5%, and left
the graph's quantum at 256 (`tool/spikes/visualiser_audio/README.md` has the
figures and how to run them again). Not measured: a GPU's load, or any of it
on the rig.

**Dismissing.** While it is up, a listener on the window takes every press,
release, click, key, wheel and move before the page does, and the
visualiser itself stays over the page, invisible, until no button or key is
held and 350 ms have passed with no press, so the release and click of the
press that dismissed it land on it too. A pointer that keeps moving does not
hold it there, and nothing holds it longer than 1.5 s: what is held is
forgotten when the window loses focus or the tab is hidden (a key whose
release went to another window, as with Alt+Tab or Ctrl+T, is never seen to
come up), and a ceiling ends it whatever is held. Found in review: without
both, the invisible visualiser took every click until a reload.

**While a rig is brought up (#230).** When `/health` says a command that
brings a rig up runs (`agent.busy`) and no rig is up
(`R.visualiserRestarting`): a Start (`up`), or one that can restart a rig
(`R.VISUALISER_RESTARTS`: a restart, a switch, a reload, Add amp, a revert,
an undo, a song change, a channel loaded or removed) between its down and
its up, when a rig was up as it began (`R.visualiserCommand`, kept from one
answer to the next; a page opened during one takes it as not). Any other
command (a setlist's or a rig file's edit, a save, the amp's model) and any
command run with no rig (a restart or a switch is refused, `no_rig`; a
revert, or an undo of a file's write, writes the file alone) show nothing,
so nothing covers the desk and swallows a press (#333's review). One
/health that goes unanswered changes nothing, so a showing is not closed
and opened again with a fresh ceiling. Then the laptop shows
it at once, without the idle time, if it is on and can run here
(`R.visualiserRestartGate`: the gate without the rig, which is not up yet,
and without the microphone, which it does not use). It hears nothing then:
no capture is opened and no tap asked for, so nothing is added to the graph
the start is wiring, and an interface that goes and comes back mid-restart
has nothing open to break; it draws its look on silence. One that was
showing and listening lets its input go and draws on, as does one still
opening its input when the command begins: once it opens it is stopped, and
the tap is let go. When the command
ends, however it ended (the rig up, the previous rig brought back by #324,
or the failure), the desk is back at once, so a failure is on the message
line, never behind it; then a whole idle time passes before it can show
again. After `R.VISUALISER.restartMax` (60 s) it gives the desk back
whatever the start does. A touch or a key puts it away as ever, and it is
not shown again for that start. A switch that goes live (the rig up
throughout), a restart refused before anything stopped (#324) and a Stop
(the rig up until the command is done, and `down` is never one that brings
a rig up) show nothing. The Help tab's note
says "Shown while the rig starts" while it does. `test_ui_visualiser.py`
holds it, with the agent held between a restart's down and up, and the
desk's own Start against the stand-in's start held 3 s.

**When it cannot run.** If butterchurn cannot be made (no WebGL on its
canvas, say), its AudioContext is closed and it is not tried again until the
page is reloaded or the **Visualiser** switch is turned on again; the note says why. If the
browser takes the WebGL context away (`webglcontextlost`), it stops, says so,
and starts afresh on a new canvas next time; a second loss leaves it off
until a reload. A stop that comes while the context is still resuming wins:
nothing is drawn after it. Help's note says either in a few words of its own,
"Stopped by a glitch", "Graphics lost" (taken away twice) or "Could not
start here" (`R.visualiserShort`), not
"Stopped" or "Off", which read as switched off. On a window at least 900 px
wide with it on, WebGL is probed once (a canvas of its own, let go at once)
and the microphone's permission read from `navigator.permissions` (which
never prompts) as the page loads, so a software renderer, no WebGL 2 or a
refused microphone fades the key with its reason from the start; a Show now
the gate refuses only at its start says the reason on the message line.

**The library.** [butterchurn](https://github.com/jberg/butterchurn) 2.6.7,
MIT, vendored byte for byte under `ui/static/vendor/butterchurn-2.6.7/` with
its licence and `SOURCE.txt` (where it came from, its checksums, what loading
it adds to `window` and `Math`). Chosen over audioMotion-analyzer (AGPL-3.0)
and Wave.js (MIT, but a set of 2D canvas bars, lines and circles rather than a
visualisation to leave running).
No preset pack: butterchurn-presets is labelled MIT, but its presets are
MilkDrop authors' work with no licence from them. Its looks,
`visualiser-presets.js`, were written for the rig.

**The looks (#196).** Thirteen, named in `rig.js` (`VISUALISER_LOOKS`), since
Help offers them before the drawing is loaded. Nine are
butterchurn presets (`visualiser-presets.js`): Embers, Tide and Bloom, and
six stark ones, each black and white or one colour (Tunnel, Shutter, Smoke,
Mirror, Storm, Eclipse). Some of the six use butterchurn's `warp` or `comp`
GLSL body, kept short. Four are equaliser looks drawn by the page itself on a
2D canvas beside butterchurn's (`visualiser-eq.js`): Bars, Curve, Aurora and
Mono bars. One session (`visualiser.js`) owns both canvases, the capture and
the timing, so `screensaver.js` starts, stops, resizes and loses it the same
way whichever kind is showing. A lost context on either canvas (`webglcontextlost`,
or the 2D canvas's `contextlost`) disposes of the whole session, as before.

The **Look** choice in Help is kept with the other settings:
`random` (the default), `random-mono`, `random-eq`, or a look's name, which
holds that look. At random, each look is shown for 30 to 60 s, never the same
one twice running (`nextLook`), and each time a look comes on, its colour and
movement are varied within bounds it declares itself (`lookVariation`, from a
seeded generator, `seededRandom`, so the tests can repeat it). The equaliser
looks' colours do not vary: they are the map.

**Flashes.** A look that flashes on a loud attack does it at most once every
0.55 s and once every 16 frames (`VISUALISER.flashGap`, `flashFrames`), so
no second ever holds more than two, which is under WCAG 2.3.1's three (with
14 frames, frames 0, 14 and 28 put three in one second). Both
limits are needed because butterchurn's clock is its own estimate of the frame
rate, not wall time. A flash fades within four frames. It counts as an attack
when the level is loud and at least 1.6 times its own average over about the
last second. Butterchurn's own `_att` levels follow the signal too closely: on
plucked chords the level never went past 1.2 times them. The limit is the
whole visualiser's, not each look's: one gate (`sushiRigFlashGate` on
`globalThis`, made afresh with each session) that every look's flash checks
and sets. During a blend butterchurn runs both looks' frame equations every
frame, with the same clock, and draws both, so with a gate of each look's own
the two schedules added up: Shutter into Tunnel, strummed every 0.3 s,
flashed four times in a second (PR #201's review). Now whichever flashes first
in a frame shuts the other out.

The equaliser looks are not in that limit: they never flash the screen. What
keeps them under it is how slowly a level falls. A level rises at once (a pick
attack shows), and falls back over about half a second, so the display falls
by at most about 6% of its height a frame. Choked staccato at 3 to 5 notes a
second swings a level by about a quarter of the display; with the 0.2 s
release it first had, it was about half, bright to near black (in the model
of PR #201's review, held by a test). The rise is not limited: that would hide
the attack the looks are there to show.

**The equaliser looks.** Two AnalyserNodes on the capture: 8192 points for the
bands under 750 Hz, for resolution, and 4096 from there up, so an attack shows
within a frame or two. Each does its FFT only when asked, so they cost nothing
while a butterchurn look is up. The axis is logarithmic: eight octaves of the
same width, from 46.875 Hz (12 kHz / 256) to 12 kHz, each in a fixed colour
(`EQ_COLOURS`, deep red to violet), with no number or label on screen. The
mapping from FFT bins to bands is `eqBands`. Each bin's power is shared out
between the bands it overlaps, so the bands together carry it once, and a
band's level is its bins' power summed (`eqBandDb`). A level rises at once and
falls back over about 0.5 s (`eqSmooth`). Peak caps hold for 0.8 s, then fall
(`eqPeak`). The display's top follows the loudest band and falls back 3 dB a
second, never below -40 dB (`eqTop`), so a quiet input still reads. The foot
is 54 dB under the top but never under -70 dB (`eqLevel`), so hum stays
dark: mains hum at -60 dBFS peak, with its second and third harmonics, reads
-74 dB in the loudest band (measured in Chromium at 50 and 60 Hz), and with the
foot under the top's floor it lit half the display in silence. Hum at
-50 dBFS peak shows. Aurora's lingering glow is a slow average of each band (`eqGlow`),
not a fade on the canvas: a slow fade in 8-bit pixels leaves a haze that never
clears.

**What a frame costs.** The equaliser canvas is drawn at half the drawing
buffer's width and height and scaled up by CSS (`eqDrawSize`), and Curve's
line is two passes over twelve points an octave. Measured in a container's
Chromium with no GPU (Skia in software, the worst case), median and 95th
percentile a frame: at 640 by 400 (a 1280 by 800 buffer), Bars and Mono bars
0.5 and 1.1 ms, Aurora 2.3 and 3.8, Curve 5.0 and 7.8; at 960 by 540 (half of
1080p), Curve 7.4 and 11.4, Aurora 4.7 and 9.5. Curve at full size with four
passes over 24 points took 15 ms at 1280 by 800 and 37 at 1920 by 1080. If the
median of an equaliser look's last frames is over 10 ms, it draws at 15
frames a second instead of 30 (`eqFps`). Not measured with a GPU.

## A take's cover

Each take can have a small cover, `cover.png` in its folder (#228): a frame
of the visualiser, 512 px square, the middle of what it showed, scaled.

- **When.** A page asks for one when it sees a take stop: a GET /record
  answer that says the take it last saw running is running no longer
  (`R.takeEnded`), however it stopped (this page's Stop, another device's, a
  rig stop or switch that finished it). An answer that failed is not taken
  for a stop, nor is one that says the recorder did not answer
  (`unavailable` with `no_recorder` or `recorder_timeout`): the take may
  be running still, and a missed poll taken for a stop sent the cover
  early, to be refused, and left the real stop unasked. The run's own
  `unavailable` answers (no rig, an old run) are a stop: the agent finishes
  a take before the rig goes down. A page that never saw the take running
  asks nothing.
- **Which frame** (screensaver.js, `coverFrame`). The visualiser drawing at
  that moment gives the frame it is drawing. Put away by then, it gives the
  last frame it drew before it went, if it went while the take was running:
  the usual way a take ends on the laptop is a touch that puts the
  visualiser away (the touch reaches nothing) and then Stop, so the frame
  it showed as the player came back is the cover. Nothing is drawn afresh
  for a cover. A visualiser that did not show during the take (put away
  before it began, never started, a hidden tab) or is switched off gives
  none, and there is no cover: that was chosen over drawing a frame
  offscreen, which would need butterchurn loaded, a WebGL context and the
  input heard, at the end of a take, for a picture of nothing heard.
  Only a frame drawn as it heard the input counts. A take a restart, a
  switch or an amp change finished is seen to stop only once the rig is
  back, and the showing for the rig being brought up draws on silence: it
  gives no frame. One that was listening as the restart began keeps the
  frame it drew then, as it lets the input go, and gives that.
- **The frame itself.** butterchurn's canvas is WebGL without
  `preserveDrawingBuffer`, so once a frame is on the screen its buffer
  reads as blank. The session's `snapshot` renders a frame and copies it
  in the same task; an equaliser look's 2D canvas keeps its frame and is
  copied as it is. The frame kept as the visualiser goes is one more such
  copy, made as it closes or its tab is hidden.
- **Sent and kept.** The page sends it as a PNG to `POST
  /record/cover?take=NAME&take_id=ID` (`take_id` where GET /record said
  one), once a take, and nothing waits for it or says it. Once a take is
  by its name and which start it was (GET /record's `take_id`, or
  `started_at` where none is said), so a retake under the same name on a
  page left open is sent one too. A take has ended when GET /record no
  longer shows it running: idle, or another take recording, told apart by
  `name`, `started_at` and `take_id` where both sides say them. Only a take
  seen ending to idle is sent a cover. One seen ending as another take
  records, started from another page between two polls, is sent none: the
  agent has no take to give a cover while one runs. The agent writes it into the folder of the take it last stopped,
  checked as a PNG, at most 2 MiB and 1024 a side, atomically, and only
  once: with several pages open, the first written is kept and the others
  are refused (`409 cover_exists`). No page open, or none with the
  visualiser on during the take: no cover, and nothing fails.
- **Shown.** The Record plate's well takes the last take's cover as its
  ground, under a shade (the skin's paint: Rack's is the ground's, Glass's
  the lens's, deeper), with its words in the skin's light text (`--text`
  in Rack, `--lens-text` in Glass, not `--muted`; the foot's warning stays
  `--accent-soft` and its refusal is `--refused-light`) and, in Glass, a
  dark shadow in place of the lens's glow, so they read over the brightest
  cover. Measured as drawn (each line's words made transparent, its shadow
  kept, every pixel of its box), over an all-white cover and a busy one, no
  pixel is under 4.5:1: 6.05:1 at the worst in Rack and 6.3:1 in Glass, the
  foot's warning and refusal 4.95:1 or more. `--muted` was 2.84:1 and 2.77:1,
  and Glass's glow brought the clock to 3.77:1. The cover shows
  from the take's stop until the next take starts
  (GET /record's `last_take`): nothing in the well moves for it, and its
  title names it. In Takes, the chosen take's cover is shown over its stems
  where it has one (GET /takes's `cover`). Each is at an address that
  says which cover it is (`?v=`, the agent's `cover_v`), so after a retake
  under the same name the page shows the new cover, not the one it had.

Tested in Chromium with no GPU (SwiftShader passed off as one, as the
visualiser's own tests do), a chord for the guitar, against the stand-in
rig's recorder; not on the rig, a real GPU or a phone, and nobody has looked
at a cover to say it is a good one.

## Old features left off the desk

When the desk replaced the old screens (step 14),
`tool/tests/REPLACED-TESTS.md` listed every old-page test the switch
removed, replaced or ported, beside the desk test that holds it now. It was
removed once nothing was left to move (its section 4 empty); the test files
still cite it by name. Its last version is in git history, read from
anywhere in the checkout with:

    git show "$(git log -1 --format=%H --diff-filter=D -- :/tool/tests/REPLACED-TESTS.md)^:tool/tests/REPLACED-TESTS.md"

Its "Feature gaps for the owner" is here as it was, every row, with the
owner's decision of 5 Dec 2026 (and what was built since) first in each.
"Section 1" and "section 4" below are that file's: section 1 its table of
removed and ported tests, section 4 the old-page tests still in the tree
while the desk lacked what they tested.

Every gap section 4 had, grouped by what the player loses, the owner's decision (5 Dec 2026) first in each, with the three gaps removed in section 1 and the steps missing from its "ported (part)" rows where the missing step is a feature. Size is a rough guess at the work on the desk: S a day or less, M a few days, L a week or more.

| feature | what it does for the player | size | old tests that hold it |
|---|---|---|---|
| TAKENAME | **Dropped by the owner (5 Dec 2026): "leave it".** Name a take before recording: a field prefilled with the agent's next name, typed over, checked against the naming rule before it is sent, and the take number always in view. | M | `test_ui.py::test_a_default_selected_whole_stays_selected_whole_when_a_longer_one_replaces_it`<br>`test_ui.py::test_a_measure_that_cannot_be_made_shows_the_line_and_never_takes_the_page_down[no 2D context]`<br>`test_ui.py::test_a_measure_that_cannot_be_made_shows_the_line_and_never_takes_the_page_down[the ruler has no width]`<br>`test_ui.py::test_a_measure_that_cannot_be_made_shows_the_line_and_never_takes_the_page_down[the ruler throws]`<br>`test_ui.py::test_a_measure_that_cannot_be_made_shows_the_line_and_never_takes_the_page_down[there is no ruler]`<br>`test_ui.py::test_a_name_the_rule_refuses_is_said_before_sending_and_a_reused_one_warns`<br>`test_ui.py::test_a_new_default_keeps_the_caret_the_player_placed`<br>`test_ui.py::test_a_press_into_the_untouched_field_leaves_the_default_selected_once_released[0]`<br>`test_ui.py::test_a_press_into_the_untouched_field_leaves_the_default_selected_once_released[250]`<br>`test_ui.py::test_an_emptied_field_goes_back_to_the_default`<br>`test_ui.py::test_an_untouched_field_follows_the_agent_through_midnight_and_a_rig_switch`<br>`test_ui.py::test_record_and_stop_do_not_move_between_a_press_and_its_release[bottom]`<br>`test_ui.py::test_record_and_stop_do_not_move_between_a_press_and_its_release[top]`<br>`test_ui.py::test_text_the_browser_enlarges_past_its_computed_size_is_measured_as_it_is_drawn`<br>`test_ui.py::test_the_line_under_the_field_follows_what_is_typed_and_the_field_is_left_alone`<br>`test_ui.py::test_the_take_name_is_prefilled_with_the_agents_default_which_record_uses`<br>`test_ui.py::test_the_take_number_is_always_on_the_page_whatever_the_rigs_name[1280-900]`<br>`test_ui.py::test_the_take_number_is_always_on_the_page_whatever_the_rigs_name[390-844]`<br>`test_ui.py::test_two_pages_show_the_same_next_name_and_each_gets_a_take_of_its_own`<br>`test_ui.py::test_typing_replaces_the_default_and_what_is_typed_is_kept_until_it_is_used`<br>`test_ui_tabs.py::test_the_take_name_on_the_stage_survives_a_pedal_and_a_tab_switch_on_the_rack` |
| OFFERS | **Dropped by the owner (5 Dec 2026): "leave it".** Offers on the message line: a Restart, Save & drop or Switch button attached to a result, pressed from where the result is said. The desk says these things in words only. Since 9 Dec 2026 one is back in another place: the 'Not playing yet' row in Messages has a Restart key where a row's key goes, which asks, then sends the agent's restart, as the old offer did (`test_ui_desk_messages.py::test_restart_beside_a_setting_waiting_plays_it_with_one_restart_in_play`); the line still has no key. | L | `test_ui_mute_all.py::test_a_drop_refused_for_unsaved_work_offers_save_and_drop`<br>`test_ui_midi_assign.py::test_a_pedal_on_a_parameter_from_the_effects_row_offers_the_restart` (ported (part): the Restart offer)<br>`test_ui_midi_assign.py::test_a_save_as_whose_file_waits_for_a_restart_says_so_and_offers_it` (ported (part): the Restart offer)<br>`test_ui_midi_assign.py::test_a_sweep_refused_for_unsaved_work_is_saved_then_assigned_and_the_restart_offered` (ported (part): the Restart offer)<br>`test_ui.py::test_a_new_rig_is_made_from_the_pickers_screen_and_offered_to_switch_to` (ported (part): the Switch offer) |
| SAVEASSIGN | **Dropped by the owner (5 Dec 2026): "leave it".** Save & assign: a pedal sweep refused for unsaved work saves the rig and then assigns, in one press, following only its own save. It was an offer, so it rides on OFFERS. | M | `test_ui_midi_assign.py::test_save_then_assign_waits_for_its_own_save_and_is_off_while_one_runs` (gap, removed in section 1)<br>`test_ui_midi_assign.py::test_save_then_assign_assigns_nothing_when_its_save_is_refused` (gap, removed in section 1)<br>`test_ui_midi_assign.py::test_a_sweep_refused_for_unsaved_work_is_saved_then_assigned_and_the_restart_offered` (ported (part): Save & assign) |
| BROKEN | **Done on the desk (#315), as messages on the message line and in the Messages tab; its eight ids ported (part), the old tests out.** The broken state: when Sushi or the amp has crashed or a start failed, a band at the foot says so with the fix (Start again, Stop) to press, without moving anything. | M | `test_ui_broken_meters.py::test_a_crashed_amp_is_broken_on_both_screens_with_its_fix_working_locked[rack]` (ported (part), in section 1)<br>`test_ui_broken_meters.py::test_a_crashed_amp_is_broken_on_both_screens_with_its_fix_working_locked[stage]` (ported (part), in section 1)<br>`test_ui_broken_meters.py::test_a_failed_start_is_broken_and_start_again_runs_it_once_more` (ported (part), in section 1)<br>`test_ui_broken_meters.py::test_broken_coming_moves_nothing_on_the_page_and_sits_at_the_foot_in_view[rack-1280]` (ported (part), in section 1)<br>`test_ui_broken_meters.py::test_broken_coming_moves_nothing_on_the_page_and_sits_at_the_foot_in_view[rack-390]` (ported (part), in section 1)<br>`test_ui_broken_meters.py::test_broken_coming_moves_nothing_on_the_page_and_sits_at_the_foot_in_view[stage-390]` (ported (part), in section 1)<br>`test_ui_broken_meters.py::test_broken_fits_a_phone_without_sideways_scroll` (ported (part), in section 1)<br>`test_ui_broken_meters.py::test_stop_from_broken_asks_and_a_no_changes_nothing` (ported (part), in section 1) |
| STEPS | **Dropped by the owner (5 Dec 2026): "leave it".** The stage's half-dB step buttons on a volume: one press moves 0.5 dB, a hold repeats and always stops, and the master stops at 0 dB. The tests named here were removed (the limiter's when the owner dropped it, the stage's with the old page's buttons and their code, `volumeNudged`); none is in the tree. | M | `test_ui_limiter.py::test_a_master_over_the_top_is_not_turned_down_by_a_step_up`<br>`test_ui_stage.py::test_a_held_step_button_repeats_at_a_steady_rate_and_stops_when_let_go`<br>`test_ui_stage.py::test_a_hold_keeps_the_visualiser_away_and_its_dismissal_steps_nothing`<br>`test_ui_stage.py::test_a_hold_stops_sending_however_the_press_is_lost[slid off the button]`<br>`test_ui_stage.py::test_a_hold_stops_sending_however_the_press_is_lost[the lock engaged]`<br>`test_ui_stage.py::test_a_hold_stops_sending_however_the_press_is_lost[the page hidden]`<br>`test_ui_stage.py::test_a_hold_stops_sending_however_the_press_is_lost[the region drawn again]`<br>`test_ui_stage.py::test_a_hold_stops_sending_however_the_press_is_lost[the window losing the focus]`<br>`test_ui_stage.py::test_a_hold_whose_release_is_never_heard_stops_at_six_db`<br>`test_ui_stage.py::test_a_step_button_moves_exactly_half_a_db_and_the_master_stops_at_0[1280]`<br>`test_ui_stage.py::test_a_step_button_moves_exactly_half_a_db_and_the_master_stops_at_0[320]`<br>`test_ui_stage.py::test_a_step_button_moves_exactly_half_a_db_and_the_master_stops_at_0[390]`<br>`test_ui_stage.py::test_on_a_master_over_its_top_plus_does_nothing_and_minus_goes_to_0[1280]`<br>`test_ui_stage.py::test_on_a_master_over_its_top_plus_does_nothing_and_minus_goes_to_0[320]`<br>`test_ui_stage.py::test_on_a_master_over_its_top_plus_does_nothing_and_minus_goes_to_0[390]` |
| ADDCHAN | **Dropped by the owner (5 Dec 2026): "leave it".** Add channel to the running rig, new or copied from another rig's channel, with the reload it then offers; and a channel in the file but not yet playing shown as one (the desk draws strips from what plays, so it has none to remove). The tests named here are no longer in the tree: they went when the owner dropped it, and the old page's code they held (`addChannelCall`) went with the old page. | M | `test_ui.py::test_a_channel_is_added_to_the_running_rig_and_a_reload_is_offered`<br>`test_ui_channel_load.py::test_a_channel_is_added_from_another_rigs_channel`<br>`test_ui_channel_remove.py::test_a_channel_not_yet_playing_is_said_as_removed_from_the_file` |
| SONGGUARD | **Done on the desk (#314); its four ids ported.** A song pressed goes with what its list showed: a list changed since (a hand edit, a leave or another setlist played elsewhere) is refused as 'Changed elsewhere' and read again, and a list reopened shows nothing to press until it is read again. The desk's Go sends only the setlist and the song's place, so a reordered list plays a song its key did not name. | S | `test_ui_song_band.py::test_a_song_tapped_after_a_hand_reorder_is_refused_then_the_list_is_read_again`<br>`test_ui_song_band.py::test_a_song_tapped_after_a_leave_or_a_play_elsewhere_is_refused_and_nothing_switches[another played]`<br>`test_ui_song_band.py::test_a_song_tapped_after_a_leave_or_a_play_elsewhere_is_refused_and_nothing_switches[left]`<br>`test_ui_song_band.py::test_reopened_the_list_shows_nothing_to_tap_until_it_is_read_again` |
| HELDSLOT | **Dropped: held dial freezes the rack (#314), the owner's choice of 5 Dec 2026; its four ids removed.** The rack drawn as the chain is while a dial is held: on the desk, a plugin added from elsewhere ahead of a held unit leaves that unit's place as it was until the dial is let go, so a name is shown twice and another not at all. | S | `test_ui_library.py::test_another_devices_add_and_remove_keep_a_drag_under_way_and_rebuild_no_row`<br>`test_ui_tabs.py::test_a_drag_and_a_typed_value_survive_a_plugin_added_and_one_moved_from_elsewhere`<br>`test_ui_tabs.py::test_a_drag_ends_cleanly_when_its_pointer_is_lost_and_a_reorder_keeps_the_dragged_row`<br>`test_ui_tabs.py::test_a_drag_survives_a_plugin_added_and_moved_while_their_plugins_are_read_slowly` |
| RUNGUARD | **Done on the desk (#314); its two ids ported.** A library opened for one run adds nothing to the next: after a switch or a restart it says the rig changed since it was opened, and its adds stay off until it is opened again. The desk's Plugins tab follows the rig up and adds to the new run at the place chosen before. | S | `test_ui_library.py::test_a_drawer_open_across_a_switch_adds_nothing_to_the_rig_switched_to`<br>`test_ui_library.py::test_the_open_drawer_turns_its_adds_off_while_the_rig_restarts_and_stays_off_for_the_new_run` |
| STRIPTAB | **Done on the desk (#316); its id ported (part), the old test out. The desk has no master strip.** A channel's strip opens its chain's tab, and the strip of the tab open is marked as open; before #316 a desk strip opened nothing and none was marked. | S | `test_ui_tabs.py::test_a_strip_opens_its_tab_and_the_open_tabs_strip_is_marked` (ported (part), in section 1)<br>`test_ui_tabs.py::test_a_rig_of_one_channel_still_has_its_tab_and_master` (ported (part): the open tab's strip marked) |
| AMPALONE | **Built on the desk (#319): the amp's unit on its own at the head of the rack's frame while no chain of this run is read, its levels turned (`R.deskAmpAlone`); its two ids ported, in section 1.** The amp shown on its own when no chain has been read (Sushi not answering from the first, or a new run's first polls), so Carla's levels still work; before #319 the desk drew no amp unit without tabs. | S | `test_ui_tabs.py::test_a_failed_live_keeps_the_amp_card_where_it_is_and_a_drag_on_its_fader` (ported, in section 1)<br>`test_ui_tabs.py::test_the_amps_tab_waits_for_the_new_runs_own_tabs` (ported, in section 1) |
| PLUGNAME | **Done on the desk (#316); its id replaced, the old test out.** The plugin's own name, from the library, under a unit's name ("GxTubeScreamer · profile"). Before #316 the desk fetched the names and drew none. | S | `test_ui_tabs.py::test_the_plugins_names_arriving_late_change_a_rows_text_and_nothing_else` (replaced, in section 1) |
| RIGBOX | **Built on the desk (#319): New rig, Save as… and Revert… one row above the Rigs tab's list, each opening its part under it, in sight with a dozen rigs; its two ids re-pointed, still ported (part), in section 1: the row is not in the window's top third, where the old box was.** New rig, Save as and Revert at the top of the rigs, in view with a dozen rigs (the owner's #257). Before #319 they were under the Rigs tab's list, out of view with a dozen rigs; Stop and Save, on the Rig plate, are always in view. | S | `test_ui_rig_box.py::test_on_a_laptop_the_five_are_in_view_without_scrolling_with_a_dozen_rigs[1440x900]` (ported (part), in section 1: the top third)<br>`test_ui_rig_box.py::test_on_a_laptop_the_five_are_in_view_without_scrolling_with_a_dozen_rigs[1280x800]` (ported (part), in section 1: the top third) |
| NOTPLAYING | **Done on the desk (#315), as a message on the message line and in the Messages tab; its id ported (part).** Pedals says 'Not playing yet' for a pedal map the file has and the running rig does not, with Restart beside it. | S | `test_ui_midi_assign.py::test_a_file_whose_map_waits_for_a_restart_offers_it_in_pedals` (ported (part), in section 1) |
| DRIVENVOL | **Done on the desk (#315), as a message on the line when the fader is touched; its row's missing step now held.** A volume fader with a pedal on it says 'driven by pedal' (the desk says 'Pedal sets it' only for a blend). | S | `test_ui_midi_assign.py::test_a_pedal_on_a_channels_volume_from_its_strip` (ported (part): 'driven by pedal') |
| BACK | **Done on the desk (#317), under Next on the Song plate; its two ids ported (part), the old tests out. It stops at the first song: the owner was told and has not asked for it to go round.** Back: go to the song before in the setlist, and round from the first to the last. | S | `test_ui_song_band.py::test_back_and_leave_in_the_slim_row_keep_the_focus` (ported (part), in section 1)<br>`test_ui_song_band.py::test_back_goes_to_the_song_before_and_round_from_the_first` (ported (part), in section 1) |
| SETLISTDRAG | **Done on the desk (#316), the rig carried by the Add key; its two ids ported (part), the old tests out.** Drag a rig from the library into a gap in a setlist (before #316 the desk added only by its Add key at a chosen place). | S | `test_ui_setlists.py::test_a_drag_let_go_away_from_the_setlist_adds_nothing` (ported (part), in section 1)<br>`test_ui_setlists.py::test_a_rig_dragged_from_the_library_lands_in_the_gap_and_undo_takes_it_out` (ported (part), in section 1) |
| TABMARKS | **Done on the desk (#316); its two ids ported (part), the old tests out.** A channel's tab is marked when its amp stops or its models cannot be listed, so a fault on a hidden channel shows. | S | `test_ui_tabs.py::test_an_amp_that_stops_is_said_on_its_tab_while_another_is_open` (ported (part), in section 1)<br>`test_ui_tabs.py::test_an_amp_whose_models_cannot_be_listed_marks_its_tab` (ported (part), in section 1) |
| MONOMARK | **Done on the desk (#316); its three ids ported (part), the old tests out.** A plugin that turns the chain mono is marked mono on its unit in the rack. | S | `test_ui_knobs.py::test_a_copy_given_a_null_role_is_nowhere_and_its_plugin_is_marked_mono[rack]` (ported (part), in section 1)<br>`test_ui_knobs.py::test_a_copy_given_a_null_role_is_nowhere_and_its_plugin_is_marked_mono[stage]` (ported (part), in section 1)<br>`test_ui_knobs.py::test_a_mono_plugin_with_nothing_stereo_before_it_is_marked_mono_quietly` (ported (part), in section 1)<br>`test_ui_library.py::test_a_mono_plugin_comes_with_its_hidden_copy_and_its_remove_takes_both` (ported (part): the mono badge on the unit)<br>`test_ui_library.py::test_the_collapse_warning_is_shown_before_a_mono_plugin_follows_a_stereo_one` (ported (part): the mono badge on the unit) |
| TYPEDVOL | **Done on the desk (#316); its two ids ported (part), the old tests out.** A volume half typed into a strip is kept and given back when the strips are drawn again. | S | `test_ui_knobs.py::test_a_half_typed_volume_is_given_back_when_the_strips_must_be_rebuilt` (ported (part), in section 1)<br>`test_ui_knobs.py::test_a_half_typed_volume_survives_a_master_chain_change` (ported (part), in section 1) |
| PHONEURL | **Done on the desk (#316), in Help; its two ids ported (part), the old tests out.** The page says the address a phone can open, or that the agent listens on this machine only. | S | `test_ui_phone.py::test_the_rack_says_localhost_only_when_it_is` (ported (part), in section 1)<br>`test_ui_phone.py::test_the_rack_shows_the_phones_url_when_the_agent_listens_on_the_network` (ported (part), in section 1) |
| NOTMEASURED | **Done on the desk (#316), 'Unmeasured' beside Up; its id ported (part), the old test out.** The status says the rig is up and, beside it, that its sound is not measured, so up is never read as proof of sound (R.rigStatus's detail; before #316 the desk's Rig plate did not show it). | S | `test_ui.py::test_one_glance_says_which_rig_whether_it_is_up_and_what_is_not_measured` (ported (part), in section 1) |

## Not built yet

Not done yet, and said on screen where it shows: the sound (nothing measures
it, so an up rig reads "Unmeasured" beside its state, #49);
Play and Edit are this browser's own, since the agent has no performance
lock yet (#29), so a phone in Edit can change what the laptop holds in Play;
"unsaved" counts only changes made through the agent since the rig came up or
was last saved through it, so a change by a MIDI mapping Sushi serves, or a
`sushi-rig save` since, is not reflected. Of the
canvas's Save, the commit (with its message), "throw all away" and the rig
file shown on screen are not built; of its history, Revert is the whole of
it, by the player's choice (2026-11-06). Of its Record, the meters show only
while a take runs, not before one, since only the recorder's take measures
(a meter before a take would be a new client in the audio graph); and a
take's "offset carried" is not measured (#57). Of its Broken, the measured
checks and "Play on without the amp": a failure is a line, "Amp exited ·
Stop, then Start" (#315). Pedals from the canvas is not built (the panel's
**Pedals** tab, #192, is the device, the assignments and their lights, not
that frame). Of its Library, the panel's Rigs, Setlists and Plugins tabs are
the whole: a plugin cannot be dragged from Plugins into a chain (#32), and a
plugin's profile groups, which `/library` gives, are not shown there.

## What has run on the real rig

**The desk itself has not been run on the rig.** Every run below was made on
the screens it replaced (the old rack, the stage, the Library drawer and the
New rig screen), which made the same calls to the agent; the desk's tests
run in headless Chromium against the fake rig. Where a run below names an
old control, the desk's is the one that makes the same call.

On the rig machine on 2026-11-02 (`tool/spikes/live_rig/RESULTS-ui-2026-11-02.md`):
start, stop and a live switch from the page, load and xruns read from a real
`pw-top`, a crashed child shown, the amp's output fader and a model change,
Save and Save as. A take recorded on 2026-11-06 (MANIFEST). Everything is
also tested against the agent over a fake rig (`tool/tests/ui_fake.py`, which
says what in it is observed). Which plugin each processor is comes from
Sushi's saved session; that its `path` holds an LV2 plugin's URI is an
assumption `live.py` records as unverified against 1.3.0.

Used on the rig since, at Sonny's word (MANIFEST, 2026-11-14): each channel's
volume fader, Add channel followed by the restart it offers, and a take of a
two-channel rig.

Not recorded as run against a live Sushi (MANIFEST, 2026-11-07): Undo, the
master volume on the master track's `gain` (its range is read from Sushi's
parameter_info, and rigfile.py records it as -120 to +24 dB from 1.3.0's
source, unobserved), a revert's live switch into the rig already up, the New
rig screen and a channel's input change, and the knobs' feel on the rig's
touch screen. Nor is the page recorded as opened from a phone's own browser
(MANIFEST, 2026-11-02): the stacked desk is tested at a phone's width in
Chromium (`tests/test_ui_desk_phone.py`).

Not run on the rig (2026-11-16): deleting a rig from the picker and its Undo
(#129). Tested in headless Chromium against the agent's real routes moving
real files in a temporary checkout; no Program Change has been sent from a
pedal after a delete. The 15 s an outcome and its Undo stay (#189) is passed
on Playwright's fake clock, paused, and a reload, which offers no Undo, is
Playwright's reload in one browser context.

Not run on the rig (2026-11-26): Broken, the meters, the room left and a
take's players (#139). Tested in headless Chromium against the agent over the
fake rig (`test_ui_broken_meters.py`): a crash, a failed start and Sushi not
answering as the fake makes them; the meters from `ui_fake.Playing`, a thread
pushing made-up blocks into the real recorder, its writer and its meter;
the free space stood in; the stems of real takes played in Chromium's audio
element and saved. The agent's side without a browser
(`test_agent_record_levels.py`), path traversal included. No take's levels
have been read from a live PipeWire, nothing has been played from the page on
a phone, and the recorder process has not measured on the rig.

Not run on the rig (2026-11-24): the bundled fonts, the home-screen
install and the pushed changes (#139). Tested in headless Chromium against
the agent over the fake rig: two pages, the watching one's clock stopped so
its poll never fires (`test_ui_push.py`); the stream itself without a browser
(`test_agent_events.py`). Not opened on a phone, not installed to a home
screen from a phone's browser, and not tried through a proxy or with a pedal.
The guides' screenshots were taken again for the desk, in the fonts.

Not run on the rig (2026-11-23): the one Undo and the cut text (#209).
Tested in headless Chromium against the agent's real routes over the fake
rig and a temporary checkout (`test_ui_undo.py`), and the agent's history
through its routes (`test_agent_undo.py`); a revert's Undo switches through
the fake's stand-in for the live switch. Not opened on a phone or the touch
screen, and no step undone on a live Sushi.

Not run on the rig (2026-11-24): removing a channel (#190), the strip's
Remove. Tested in headless Chromium against the agent's real route writing
the real rig file in a temporary checkout, over the fake rig, whose switch
into the edited file is the fake's own (`ui_fake.UiSave.switched`); the real
switch, and its `remove_track` step, are driven in
`test_agent_channel_remove.py` against a fake Sushi. No channel has been
removed from a live Sushi, nor the panel opened on a phone or the touch
screen.

Not run on the rig (2026-11-23): a channel from another rig (#208), the
strip's Load… panel. Tested in headless Chromium against the agent's real
route writing the real rig file in a temporary checkout, over the fake rig,
whose live switch into a loaded file is the fake's own
(`ui_fake.UiSave.switched`); the real switch is driven in
`test_agent_channel_load.py` against a fake Sushi. No channel has been loaded
and heard, nor the panel opened on a phone or the touch screen.

Not run on the rig (2026-11-20): assigning pedal controls on the rack, the
**PEDALS** section and its lights (#192). Tested in headless Chromium against
the agent's real route writing the rig file in a temporary checkout through
the real compiler, and its real MIDI listener reading a fake port
(`ui_fake.UiPedals`) into which the tests put the CCs machines/example.yaml
gives the FBV, which are placeholders. No board has been plugged in; no
assignment has been heard; nor the badges tapped on a phone or the touch
screen.

Not run on the rig (2026-11-16): the master's dip around an add, a remove or
a move, and the load check before an add (#137), tested against the fakes
only; nothing of them has been heard.

Not run on the rig (2026-11-16): the Library drawer, and adding, removing and
moving a plugin from the page (#130). Tested in headless Chromium against the
fake rig, which applies the agent's adds, removes and moves as the agent sends
them; that a real Sushi places a processor as `create_processor_on_track` and
`move_processor_on_track` are told is the agent's assumption (`live.py`), not
seen. Nor was the drawer opened on a phone or the rig's touch screen before
it went, and the desk's Plugins tab, which does its adds now, is not
recorded as opened on either.

Not run on the rig (2026-11-15): the tabs and the minimised rows (#135). They
are tested in headless Chromium against the fake rig, where a tap is a click
and "a pedal" is the fake Sushi's bypass changed under the agent: not on the
rig's touch screen, not from a phone, and not with a real pedal's bypass
arriving through the MIDI listener.

Not run on the rig (2026-11-30): the setlist panel and the Library's Rigs
tab (#224, part 3). Tested in headless Chromium against the agent's real
setlist and song routes over the fake rig, where a drag is Playwright's mouse
and "a phone" a 390 px viewport with a click for a tap: not on the rig's touch
screen, not on a real phone, and no song change from the page has been heard.

Not run on the rig (2026-11-29): a blend assigned from a strip's Blend row
(#222), its Swap and its Undo. Tested in headless Chromium against the
agent's real route writing the real rig file in a temporary checkout, over
the fake rig with two channels (`test_ui_pedal_blend.py`); a rig of three or
more playing channels (the "choose" and the draft) only in rig.js's own
tests; Swap and its Undo going live only against `test_agent_midi_assign.py`'s
stand-in for Sushi's live mappings. No blend has been heard from a real
pedal, nor the row opened on a phone or the touch screen.

## Trying it without a rig

`cd tool && PYTHONPATH=src:tests python tests/ui_fake.py`
serves the UI against the tests' fake rig on port 8029 (`--down` to start with no rig up,
`--amp` to give it an amp, with invented models and a stand-in Carla, `--save`
to give it a rig file to save into, in a temporary checkout with a machine
file (which is also what the Rigs tab's New rig and a channel's panel
write into), `--record` to give
that checkout a recorder, whose takes are real folders made by a stand-in engine,
`--pedals` to give that checkout the FBV in its machine file and the agent's real
MIDI listener on a fake port, for a unit's pedal key, a channel's Pedal and
the **Pedals** tab).
`/ui/` and `/ui` redirect to the page. The page and its files are served
with `Cache-Control: no-cache`, so a browser asks again on every load (an
unchanged file is a 304 against its ETag): without it, a browser kept the
app.js it had before the agent was updated and ran it against the new one.

The user guides' screenshots (`docs/guide/img/`) are taken from that same fake:
`cd tool && PYTHONPATH=src:tests python tests/guide_shots.py` writes them all
afresh, at twice the screen's density. Run it after the page changes, and read
the guide beside each picture: the guides name every control in words, taken
from `app.js` and `rig.js`.
