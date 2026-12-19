# The web UI

How the page the agent serves is built and how it behaves, control by control.
To use it, read the [user guides](../guide/README.md); this page is for
changing it, or for finding out exactly what a control does.

```bash
sushi-rig agent                      # then open http://127.0.0.1:8029/ (the rack)
                                     # or http://127.0.0.1:8029/#stage (the stage screen; the default on a phone)
```

![The rack as a mixing desk: the master volume in the header; on the left a strip per channel with its input and a volume fader, the board's marked as the open tab's, and the master's strip; in the middle the tabs board, vocal and Master, and under them the board's chain, the overdrive open with its profile's groups and each knob's value as a text field, the bypassed octave a slim row, and the delay; on the right the rigs of config/rigs, Save with a count of the unsaved changes, Save as, Revert, and the takes](../ui/rack.png)

<img src="../ui/stage.png" alt="The stage screen at phone width: the rig's name and state, the master volume, load and xruns from pw-top, each channel's volume as a fader, one card per plugin with a big bypass switch, and the lock, with start, stop and switch hidden while it is on (taken before #182: no rig dropdown or step buttons; docs/guide/img/stage-phone.png is current)" width="300">

The agent serves the UI at `/`, from `tool/src/sushi_rig/ui/static/`: plain HTML, CSS
and JavaScript with no build step and no framework, because the rig machine has
no Node and the UI has to run from a checkout. Two screens from the mockups
(the `S` numbers below are the mockups' frame names), and the New rig screen:

- **The rack (S1), laid out as a mixing desk (2026-11-06).** Three columns,
  because that is how a desk is read: a **strip per channel on the left** (its
  name, a small, quiet input line, and its volume as the large part, then a
  strip for the master), **one chain at a time in the middle**, the widest
  part, behind a tab per channel and Master (below), and **the files on the
  right**: under **RIGS**, the rig box (Start or Switch, Stop and New rig…,
  then Save, Save as… and Revert…, #257) and the rig picker's list, then the
  takes folder. The one **Undo** is in the
  activity zone under the header (#209, #245, below). The **master volume is in the header**,
  not in a column. At phone width the columns stack in that order, strips
  first, since volume is what a hand reaches for. A chain is a row of
  plugin cards, each with its knobs: the profile's controls in its groups and
  labels for a plugin that has one (`tool/examples/profiles/`), every
  parameter in a plain list for one that does not. Values are in the plugin's
  own range, never 0 to 1. A knob no profile judged (a plugin with no
  profile, a parameter its profile does not name, one shown by **All**) turns
  on a log scale where its range is above zero and its top more than ten
  times its bottom (`R.plainScale`, `LOG_RANGE_RATIO`), as the retired Open
  Stage Control panel's wide faders did; linear otherwise. An open card whose
  profile hides parameters the plugin has and can set has an **All** toggle
  (`aria-pressed`): on, they are drawn under "Hidden by the profile", plainly,
  by the plugin's own names and in its units (`R.unitPanel`'s `hidden`,
  `R.plainEntry`); allowed locked, since it changes only what is shown (#139). A turned knob is sent at once. A profile may also
  give a knob that sets several of the plugin's parameters at once (its
  `controls`, `profile.py`): the hall's **Mix**, 0 to 100 %, sets its dry
  level, early reflections and tail along an equal-power curve. A control
  may drive one parameter over part of its range instead: the shimmer's Mix
  (its Dry/Wet, 0 to 0.15, short of the plugin's own 0.5) and the tape echo's
  Mix (Swell, to 0.7), Repeats (Sustain, to 0.3) and Level (Output, 0.725 to
  1.17, where the plugin's own knob reaches +78 dB). These bound the page
  only: a rig file can still set the parameters to anything; see
  [the effects guide](../guide/effects.md). Each step
  of it is one `POST /live/parameters` of the three: all or none (a level
  Sushi refuses part-way puts back the ones already set), one change in the
  log, one Undo, and Save writes them as it writes any parameter. It is
  shown from what those parameters are, at the nearest point of its curve
  when a rig's saved values are not on it (and its note says so), and
  nothing is sent until it is turned; turned from off the curve, each level
  goes from where it is to the curve's own value at 0 % or 100 %, at the
  curve's pace, so the first step moves each a little and one way
  (`R.mixPath`). A value asked for while a send that then failed was in
  flight is still sent, and the failure said. **Nothing comes,
  goes or moves as values change** (the player's first request: "was 0.5 dB"
  labels that popped in and out). Each knob's text, label and note have a
  size of their own whatever they hold, and the one sign of unsaved work is a
  count on the Save button, in a box that is always there; the itemised list
  of changes and the per-knob "was" are gone. Undo is an action, not a view
  of history: one button, in the activity zone (#209, #245). A browser test compares every
  element's box before and after four changes.
- **The top of each screen: status, activity, controls (#245, 2026-11-26).**
  The owner, after #209: "a lot of scrolling is required to read and
  address some of the messages", and then: "show status information in one
  area, changes and any action needed in another, and then anything that we
  can change (eg. volume) in another." So the top is three zones:
  - **Status**, read only, in the header: the rig's name, up or down and for
    how long (`R.rigStatus`; its "· sound not measured" is the line's
    `title` on the rack, as the note always was), the LOAD, XRUNS and AMP
    tiles, and the rig's problems in a word or two (`R.agentProblems`: "No
    amp", "Amp not wired", "Links not made" from `agent.warnings` and
    `amp_wiring`, a child that exited, the last error, a profile that would
    not load), each a small box whose `title` is the whole of it; and **File
    changed** (#142) while the running rig's file differs from what plays
    (`GET /rig/reload`, read every three seconds and at once after an edit,
    `R.fileChanged`), its title saying what a reload would do. They are
    states of the rig, not answers to a tap, so they stay here. On a phone
    the status is the rig's name and its dot; the words are the dot's
    `title`, and a tap on it (a button there only: on a laptop the line is
    no control, and not in the tab order) shows them and the tiles
    (`state.statusOpen`). On a laptop the name and the state are never cut:
    the tiles give way first, their second words ("of 21.3 ms", "since
    opened") in their titles, the amp's last.
  - **Controls**, in the header beside the status: the master volume, the
    Lock (an icon on a phone, its label its `aria-label` and `title`), and
    the Stage and Help links, which on a phone are a bar at the foot, as on
    the stage. Nothing else is there: a channel's volume belongs to its
    strip, and Start, Stop and Switch to the rig picker, beside what they
    act on.
  - **Activity**, a bar under the header, `position: sticky`, so once the
    header has scrolled away it is pinned at the top of the window. It holds
    the **question** open (Stop?, Restart?, Restart amp?, Drop changes?,
    Remove?), the newest only, with Yes and No; what is **running**
    ("Switching to clean…", "Restarting electric_board…", "Saving…",
    `R.activityBusy`); the **last results**, three on a laptop with their
    times and one on a phone, newest first, each with its second tap
    (Restart, Restart anyway, Load anyway, Remove anyway, Add anyway, Save &
    assign) and ×, a second tap not drawn while its own question is asked
    (the question is then the one place for it); and **Undo**, at its right end, beside what it would take
    back. The rest is a **+n** chip that drops a list over the page (Escape
    closes it; "2 asks" when more than one question waits, so the newest
    never hides an older one, and every strip with one waiting is marked):
    the older questions, still answerable there, the results
    not shown, and **the past**, the last 20 results gone (dismissed,
    answered, expired or replaced), newest first with their times, their
    words only (`R.activityRemember`).
  - **Changes made elsewhere** (#242's pushes). A push still only brings a
    poll; the log (`GET /live/log`) does not say who made a change, so the
    page says "elsewhere" of one it did not make. Each of its own writes'
    answers carries the entries the agent logged for it (inline, under
    `entry`, or, where neither carries them, as an Undo's did not, under
    `logged`: [the agent](agent.md#one-undo), `R.answerEntries`), kept by its signature (op, time and
    arguments, `R.logSignature`); a new entry in the log that changes the
    rig's shape (a switch, a save, a plugin added, removed or moved, an
    undo, an amp model) whose signature is not one of those is said in the
    bar, tagged **elsewhere**, for 15 s, in a word ("Switched", "Moved")
    with the rest on hover (`R.elsewhereSeen`,
    `R.elsewhereSaid`). It is judged only while none of the page's own
    writes is in flight, since its entry is known as the page's only once
    its answer is in; the first log seen, and that of an agent started
    again (a known start that differs: a poll that did not say one is no
    sign), are where the page starts from. A write whose answer never came
    (the network dropped it) may still have been made: for 10 s after one,
    nothing new is said as elsewhere, the lesser fault than calling the
    page's own change another's. Knobs, faders and bypasses are
    never said: a pedal moves them by the dozen. Not said either: a rig
    file edit from elsewhere (a channel added, an input changed), which is
    not in the log.
    Each result or question about a channel has the channel's **chip**: a
    tap shows that strip (and opens its tab); the strip a question came from
    is marked with an edge in the refused colour (`.strip.asking`). Which is
    shown is `R.activityView`'s: a result keeps the place and the time it
    was first seen (`R.activitySeen`), so the newest is the one drawn last.
    Every region still decides what it says and runs what it ran before:
    it hands its result or its question to the zone as it draws
    (`actResult`, `actAsk` in `app.js`), with the same buttons calling the
    same functions, so an answer still goes to the strip and the rig it was
    asked for, as each action's own code checks. A result that worked and
    goes by itself still goes after 15 s (Undo's, a take's, Open folder's);
    the rest stay until dismissed or answered.
  - **What stays in place**: what belongs to an open editor, which is where
    the hand is: a picker's own check (Save as's name, a take's name, Add
    channel's name, the New rig form's checks and its result with Start or
    Switch, on a screen that is one form), the Library drawer's "why", a
    knob's or a fader's own "refused:" note, the amp card's state (Carla
    down, Amp not wired), "Last channel" and what a removal takes in a
    strip's Remove panel, and an add's "Adding…" on its place.
  - **The stage** has the same bar under its header, with Undo (no longer
    in its first row) and Stop?; it is narrow, so it shows a question or
    the latest result, as a phone does.
- **One Undo for everything, and few words (#209, 2026-11-23).** The
  owner's words: "too much text explaining various decisions … give me an
  undo button and if there does need to be a message about deleting
  something or overwriting something, make it simple 1-2 words." So:
  - **One Undo button**, in the activity zone of the rack and of the stage
    (#245; in the header beside the Lock until then). It steps back the newest change, whatever it was, and pressed
    again goes further back, to 50 steps. It reads `GET /undo` with every
    poll and sends `POST /undo` ([the agent](agent.md#one-undo)). It covers
    a knob, a fader or a bypass (a drag is one step), a move, a plugin added
    or removed, an amp parameter or model; a channel added, an input
    changed, a pedal assigned (rig file writes, put back byte for byte);
    a Save over the running rig's file; a revert; a new rig (it goes into
    the bin); a rig deleted (back from the bin). Its `title` (and name, for
    a screen reader) says what the next press does ("Undo delete clean"),
    "Nothing to undo", or "Can't undo: …" with the reason, for a step the
    agent cannot put back (the file changed since, the bin entry gone, a
    Save as, a live change too old for the live log); pressed then, it says
    "Can't undo: delete clean", naming the step on the page (a phone shows
    no title), and the step is dropped, so the next press goes on. A press
    names the step it was shown (`seq`): one another page, or a change since,
    put on top is "Changed: press again", not undone in its place. Sushi or
    the agent not answering is said so ("Sushi not answering", "Timed out",
    "Agent not answering"). After a press, a few words in the activity zone say what it
    did ("Undone: delete clean"), for 15 s; where the rig plays the change
    until a restart, "· restart" and a **Restart** button, which asks
    **Restart?** with **Yes** and **No**. The history is the agent's, so a
    reload keeps it and every page shares it; an agent restart clears it.
  - **The lock.** Locked, the button holds what the lock holds of the change
    itself: a move, an add, a remove, the amp's model, a pedal's assignment
    (title "Locked: pedal c"), and the Undo of a revert or a channel load,
    which switches the rig. A knob, a fader and a bypass are let through,
    and so are the rack's file edits that are not behind the lock (a
    channel, an input, a Save, a delete). **On the stage** it is for the live edits: a step of a file
    or the bin is off there, its title "Undo … on the rack".
  - **What it replaced.** The live-edit Undo above Save, its "Skip it" after
    a refusal, and the 15 s "Undo: put back" offers under the rig picker
    (#129, #189) are gone, and their behaviour is the one button's.
  - **Confirms.** None is left over what Undo takes back: **Delete** on a
    rig, **Remove** on a plugin, a point in **Revert…**, and a pedal moved
    off what it did act at once. What still asks is what cuts the sound or
    cannot be taken back, in one or two words with **Yes** and **No**:
    **Stop?** (still a second tap, forgotten after eight seconds),
    **Restart?** (after an edit, a pedal, a Save as or an Undo that waits
    for one; and before a revert, or the Undo of a revert or a load, whose
    switch would restart Sushi: the page sends `restart: false` first and
    asks on `restarts`; and before **Amp on**, **Add amp**'s model and
    **Load with amp**), **Restart amp?** (a model change), and **Drop
    changes?** (a revert, or the Undo of one, that would drop unsaved work,
    which no Undo brings back).
    A restart the agent refuses for unsaved work offers **Restart anyway**.
  - **Text.** Paragraphs explaining choices are gone from the sidebars,
    panels and results: what is left is a heading, the control, and a short
    status or error. A result says its title ("Saved electric_board", "Not
    assigned: C"); everything else it said (the file written, what git
    says, the agent's reason) is its `title`, for a hover. A refusal says
    what is wrong beside its title, cut to its first clause (`R.shortSaid`,
    which passes over a leading "error: ", "nothing was written: " or a
    repeat of the title), the whole of it in the `title`; so does a take
    that is not whole ("1 problem"). PEDALS' pedal-map line (#210) is "Not
    playing yet" or "Ranges changed" with **Restart**, and an assignment
    refused for unsaved work offers **Save & assign**. The "About …" and
    Help links stay: the guide keeps the explanations.
- **A tab per channel, and bypassed plugins minimised (#135, 2026-11-15).**
  The middle column is a tablist: **one tab per channel in the rig's order,
  then Master**, and the open tab's chain under them, nothing of another
  channel's. A rig of one channel has two tabs, so the layout is the same on
  every rig of channels; a v1 run has a tab per track and no Master; with no
  rig up there are no tabs, and while the rig is up and `/live` is not read (a
  command running) or fails, the tabs stay as they were, so nothing above the
  chain moves. **The strips stay together**, since they are the
  mix: a strip's name is a button that opens its tab (so is a tap on the strip
  that lands on nothing else; its fader, its value and Change input are their
  own gestures and do not), the master's strip opens Master, and the open
  tab's strip is marked. On a phone a strip tapped also brings the tabs into
  view, since the chain is below the strips. **The amp's card is in one tab**,
  the channel it is in front of: the first channel **the running rig** plays
  from `guitar-in` (`patchbay.GUITAR_ROLE`), as `GET /machine/roles`'s
  `used_by` says from the running config's own wiring, so Change input, which
  writes the file, does not move it before the reload that plays the edit.
  Only when the running rig cannot say (the answer failed, or its config was
  not read) is the rig's file asked (`GET /rigs/<rig>/channels`); the first
  channel where neither says, or the run has nothing on that role, or there
  is no rig file (a v1 run). It is decided **once a run**: until then the
  open chain is held back with the card, "Reading the rig…", for at most two
  seconds and then the first channel, so the chain is never drawn and then
  pushed down by the card arriving above it. With no tabs at all (no chain
  read) the card is shown on its own, as before #135.
  **The open tab is remembered per device**, in the browser's storage, as one
  record of the rig and the tab (`sushi-rig.tab`): a reload comes back to it,
  another rig opens on its first channel (even one seen before), as does a
  remembered channel the rig no longer has, and a browser that refuses storage
  remembers nothing and works. **A bypassed plugin is a slim row**: its name,
  its switch and its mono badge, in its place in the chain. Switching it on
  opens it and switching it off minimises it, **from anywhere**: every page
  follows the bypass it reads, so a pedal's or another device's shows within a
  poll. Its name is a button (`aria-expanded`): on a slim row it, or a tap on
  the row, **opens the row without switching it on**, with all its controls,
  to set it up; that lasts until the name is tapped again or the tab changes.
  On a row that is on, the name shows all the controls or the main ones, as
  before. A plugin being used when its bypass arrives (a knob mid-drag, a
  value half typed) is not minimised under the hand: its row stays open as one
  tapped open does. A slim row has no move buttons: open it to move it.
  **Nothing moves on a poll**: a row changes size only when its bypass changes
  or the player taps it, and a browser test compares every element's box
  across values changing on an open row, a slim row and a closed tab. **A
  view change never interrupts a gesture**: each plugin's row is drawn on its
  own, and a bypass only hides or shows what the row already holds, so a
  bypass from a pedal, a neighbour opening, or a plugin added, removed or
  moved from elsewhere rebuilds nothing under a drag or a half-typed value
  (the rows are put in their new order round the ones in use, which hold the
  focus or a drag, and are never taken out of the page). The chains of the
  same rig changing are shown at once with the plugins already known, and
  `/live/plugins` read after, so only a new plugin's row is rebuilt when it
  answers. Another rig (a switch, a restart) is shown at once, so nothing of
  the rig before stays on the page taking input, with its chain held back,
  "Reading the rig…", until its plugins are read (at most two seconds, then
  drawn without them). A change still waiting to be sent when the page comes
  to show another rig is dropped, not sent to it; one already in flight
  cannot be, since the agent's `/live` routes take no word of which rig a
  change is meant for. "Another rig" is a new name or start in `/health`,
  or a live switch the log shows by an `op: "rig"` entry newer than any
  seen (`R.switchesSeen`); a log trimmed past that entry (it keeps 500) or
  one `/live/log` that fails is never one. The agent numbers its log from 0
  again when it starts again (Sushi keeps running), so a log of another
  agent start (`/health`'s `agent.started_at`) counts any rig entry in it. The first chain is drawn once the
  profiles have answered (at most two seconds), so its rows are not drawn
  plain and again a moment later; the plugin's name under a unit's, which
  the library may give later still, is written in place. A row rebuilt all
  the same gives the focus back to the control that had it, found by what it
  is in the row (`data-focus`: the dial or value of a parameter, the switch,
  a move button, the name), never by a label that its state changes. A row
  with a knob being dragged is not rebuilt (its profile arriving late): it
  takes the change when the drag ends. Tabs held while `/live` fails are
  held for their own run only, and the amp's tab is decided only against
  this run's tabs, and kept by the page for the run, not by the rack: leaving
  for the stage and coming back does not decide it again. A drag ends when
  its pointer capture is lost, so a press after it is a drag of its own. A
  bypass that hides the control with the focus (a knob, a value not typed
  into) moves the focus to the row's name, which opens it again.
  Tabs and opening a row are **allowed while locked**: they change what is
  shown, not the rig. **Nothing that matters is behind a closed tab**: a
  refusal is in the activity zone and a child that exited in the status
  zone, both above the tabs (#245); and a
  tab carries a red dot, with the reason as its title, while a change to one
  of its plugins stands refused or anything the amp's card says is wrong
  (Carla not running, the amp not wired, the amp unreadable, a problem with its model, the
  model's rate warning, the models not listed: `ampFaults`); while the amp's
  tab is not decided yet, every channel's tab carries its faults. Undo, Save, the unsaved count and Revert take no notice of the tab: a
  change on a closed tab counts and is undone as any other. The keyboard: the
  tabs are `role="tab"` in a `tablist`, the open one alone in the tab order,
  the left and right arrows, Home and End move and open, and the panel is a
  `tabpanel` labelled by its tab. The decisions are rig.js's (`rackTabs`,
  `openTab`, `rememberedTab`, `tabKey`, `ampTab`, `ampFaults`, `tabMarks`, `unitRow`,
  `unitTapped`, `bypassSeen`), tested on their own and through the page in
  `tool/tests/test_ui_tabs.py`. The stage screen is unchanged: its cards do
  not minimise.
- **Adding, removing and moving plugins: the Library drawer (#130,
  2026-11-16).** The open tab's chain has a place to add a plugin **at its
  start** ("Add at the start…") and **under each plugin** ("Add after
  overdrive…"), each a dashed line of its own height that goes where its
  plugin goes, since "after" names the plugin. A place opens **the Library
  drawer** for it: every plugin of the manifest (`GET /library`), searchable
  (every word typed, in any case, in the plugin's name, its bundle or its
  group's name, hidden in place, nothing rebuilt), grouped by kind, Drive,
  Mod, Delay, Reverb, Dynamics and EQ, then **Other**. A plugin's kind is its
  own bundle's LV2 class (`library.KINDS`: a reverb is lv2:ReverbPlugin, a
  compressor lv2:CompressorPlugin), never a guess from its name: a plugin
  whose bundle declares none of the six (a pitch shifter, an instrument, a
  filter) or was not read is under Other. Of the manifest's 55, 27 were under
  Other over Ubuntu 24.04's packages as installed where this was written, the
  amp and the four Rubber Band shifters among them (zynaddsubfx's chorus was
  not installed there, so is counted as Other unread); the Live shifter the
  octave added (#164) declares no kind either, and is a 28th. Each entry shows its
  name, its bundle and a **mono** badge where `plugin-ports.txt` gives it one
  output, with the rack's own tooltip; the amp is listed, off, with the
  library's reason. **The add** (`POST /live/add`) sends `after` the plugin
  above the place, or `"first": true` from the start, which no `after` can
  say (the agent keeps the master's return in front of it). Its name is the
  agent's own (`R.addName`): none is sent when the name the agent would
  derive is free across the whole rig (Sushi's names are one namespace,
  tracks included), its copy to stereo's name too for a mono plugin; else
  that name and a number, `mda_delay_2`, the first free, never past 64
  characters or ending as the compiler's copies do. The names of this page's
  adds still in flight count as taken, so the same plugin added twice at once
  is named twice; a name another device took since the last read comes back
  `409` with `code: "name_taken"`, and the page reads `/live` again and sends
  the next free name, once, saying "try again" if that is taken too, never
  the agent's "give a name", which is for a client that chooses none. The drawer closes, the
  place reads "Adding mda_delay…" (`aria-busy`, and it keeps the focus)
  until the agent has confirmed and the row is drawn in its place, and a
  refusal is said in the activity zone (#245), "board · Add · Not
  added", the agent's reason on hover and a
  dismiss that gives the focus back to the place: a plugin Sushi cannot host is refused from the manifest (400)
  before Sushi is asked anything, and an add while the rig's load is over
  80 % of its block (409 `over_budget`, #137) is refused with the load
  measured ("Not added: the rig is using 86% of its 21.333 ms block, over
  the 80% a live add may start from…"), the page adding nothing of its own
  to it. No other row is rebuilt: the new plugin's
  row is drawn once, as what it is, since the page already knows from the add
  which plugin it is and does not wait for `/live/plugins` to say. **The
  collapse** a mono plugin makes of a stereo one before it (#119) is said on
  the entry, in amber, before it is added ("after delay: this collapses its
  stereo width", the badge's own words), as is a stereo plugin put in front of
  a mono one ("od comes after it and collapses its stereo width"); a width the
  ports table does not give is not guessed. **Remove** is at the foot of an
  open row, one tap with no confirm (#209: Undo puts the plugin back with its
  settings); a slim row is opened first, as it is to move it. It is never offered on the send,
  the return or a copy to stereo, none of which is a row. **Moves** are the
  row's ▲ and ▼, as before; the agent steps a mono plugin and its copy as one
  and steps past a neighbour's pair whole, so nothing ever lands between
  them. All three are **live work**: in the log, counted on Save, undone by
  Undo (an add's undo takes the copy too; a remove's puts the plugin back with
  its settings and its bypass), written by Save and dropped by Revert or a
  restart with discard. **Locked**, the places still open the drawer to look
  through, and every entry is off with the lock's reason; Remove's refusal,
  "delay · Locked", is in the activity zone, the lock's reason on hover. With no rig up, the centre column offers "Browse the
  library…" and the drawer says why nothing can be added; a drawer open while
  a command runs says that command is running, and comes back on after. **At
  a phone's width** the drawer is a sheet from the bottom of the screen, its
  full width and at most 88 % of its height, over the page and not a column
  beside the rack; its list scrolls inside it, and nothing is wider than the
  screen. **The drawer is modal**: the rest of the page is inert while it is
  open, Tab and Shift+Tab go round its own controls, Escape closes it
  wherever the focus is (as do Close and a tap outside it), and the focus is
  put back in it if it is lost (an entry with the focus turned off, say). It
  goes into the search on opening, or Close on a touch screen, where a
  field brings up the keyboard over the list. On closing, the focus goes back
  to the place it was opened from, found by its key, or if that has gone the
  place before it, the start, then the open tab; after a remove, to the row
  that took the removed one's place, or the place there. **It is for the rig
  it was opened on** (`rigIdentity`, with #135's positive signs): when the
  page comes to show another rig or a restart of this one, it says so ("The
  rig changed since the library was opened…") and adds nothing until it is
  opened again; an add or a remove in flight across that change is said as
  the rig it was sent to, in the activity zone. A `/health` that does not
  answer is not another rig: which rig is shown is then not known, an answer
  arriving meanwhile is held and placed once it answers again (on its row or
  place, or as the rig's where that is not drawn), and every add
  or remove in flight ends, so a place never says "Adding…" for good; a
  drawer opened then is for the rig that comes back, and adds nothing until
  then, saying why. Nothing that stops an add from the drawer is silent. A Remove armed, an
  "Adding…" or a refusal said on a place, belong to the rig shown too, and go
  when it changes or the chain is drawn again (a tab chosen); every "Locked:"
  line said of a refused edit goes when the page is unlocked. **Nothing moves under the hand**: the drawer is over the page; an add
  or a remove from another device rebuilds nothing in it (the list, its
  scroll, the search and its focus stay), and if the plugin the place
  follows is removed, it says so and adds nothing. A drag on a knob keeps
  going through an add or a remove from elsewhere, as through a move
  (#135). The decisions are rig.js's (`libraryGroups`, `libraryMatch`,
  `libraryEntry`, `addSlots`, `addName`, `addCall`, `addWarning`,
  `addBlocked`, `removable`), tested on their own and through the page in
  `tool/tests/test_ui_library.py`.
- **Knobs that can be set (2026-11-06).** A knob is dragged **vertically, 320
  px for its whole travel**, with the pointer
  captured, so leaving the knob mid-drag does not drop it; **shift, or a
  second finger, is a tenth of the speed**. **The wheel and a trackpad** step
  it a notch at a time, but only over the dial or fader itself (never its
  label or text), only when it can be set, and only when meant: the pointer
  has rested on it 300 ms since it arrived and since the page last scrolled,
  or it has the focus. Otherwise the wheel scrolls the page, so a scroll down
  a rack of knobs passes over them rather than stopping at one and turning
  it. A step is about 1 % of the range, rounded to 1, 2 or 5
  times a power of ten so steps land on values one would type (a send's 144
  dB in 1 dB steps, the overdrive's 24 dB Level in 0.2, a 0-to-1 Drive in
  0.01, a 900 Hz Tone in 5 Hz; an integer one at a time; a log scale 1 % of
  its travel); the profiles have no step of their own to give. The keys do
  the same: arrows a step, PageUp and PageDown ten, Home and End the ends.
  **The value under each knob is a text field** in the knob's units: a click
  selects it, Enter or leaving commits, Escape puts it back; it is read with
  or without the unit, a typographic minus, a comma, "-inf"; clamped to the
  range; exact, never snapped; and nonsense is refused in place (red, its
  reason in the title) and not sent. A poll never writes into a field that
  has the focus, and only what was typed is ever committed: a field left
  untouched while the value moved under it shows the value again. **Whole
  numbers are sticky**: within 0.15 of a whole number in the units shown
  (dB, %, plain numbers), a drag lands on it and holds it until 0.35 away; a
  scroll notch always moves the value the way it was turned, and lands on a
  whole number it crosses; a normalised 0-to-1 parameter with no unit is held
  to hundredths instead. Fine control does not snap: it is for the
  values between. The amp's faders and every volume take a typed value and
  the wheel the same way. The decisions are rig.js's (`dragPosition`,
  `sticky`, `stepped`, `scrolled`, `wheelNotches`, `parseTyped`), each
  tested on its own.
- **Volume (2026-11-06): the master's and each channel's.** One fader for
  both, in dB: **−∞, then −60 to +6 dB** (the master's to 0 dB since #137,
  below), a range safe to reach for in the
  dark, where −∞ is the gain's own floor (−120 dB on the −120 to +24 range a
  track's gain and a send's have, below hearing) rather than a mute
  parameter, so one parameter is the volume, one undo puts it back and one
  line of the file holds it. Each takes a drag (sticky to whole dB), the wheel
  (0.5 dB a notch, a tenth with shift), the keys (Home is −∞) and a typed
  value ("-6", "−6 dB", "mute", "-inf"). **The master's** is in both screens'
  headers, on the master track's own gain, through the same POST
  /live/parameter as a knob: it is in the log, Undo takes it back, Save writes
  it as `master: level: <dB>` (new, compiled to that gain as a channel's
  `level:` is to its send's; unity writes nothing, so every committed rig
  compiles exactly as before, checked byte for byte), and a live switch sets
  it as a step, never a restart. **A channel's** is its send's gain, its
  `level:` (#101), at the top of its strip on the rack and in the stage's
  levels; it replaces the small "send to master" knob that ended each row, so
  there is one control per channel. On the rack both are **usable while
  locked**, with no confirm: volume is a performance control. On the stage
  the lock holds them (#182, below). **A channel a MIDI blend drives**
  says "driven by <control>" on its fader and cannot be set from here: the
  pedal's next move would undo it, and a save does not write a blended
  channel's gain as its level (`fold_state`), so a move would be neither kept
  nor heard for long. Which channels are blended comes from `GET
  /rigs/<rig>/channels`'s `blended`.
- **The master's top and its limiter (#137, 2026-11-17).** The master's fader
  stops at **0 dB** (`rig.js` `MASTER_VOLUME_MAX_DB`; a channel's keeps +6):
  Sushi applies the master's gain after the master's limiter, so above unity
  it would lift what the limiter let through. A value typed over it is held
  to 0 dB, and the agent refuses one sent past it (400). On a rig started
  before the cap, a master over 0 dB says "over the top": a step up (wheel,
  arrows, Page Up, End) sends nothing, and a step down goes to 0 dB
  (`volumeStepped`'s `unchanged` and `hard`, `overTopNote`); a channel over
  its +6 likewise sends nothing on a step up. The limiter, last on
  the master (`/live/plugins` role "limiter"), is never a unit: the **Master**
  tab ends with one read-only line saying what it is and where its threshold
  sits (`limiterLine`, from the Thresh Sushi reports), with nothing offered
  after it, and says instead that a restart puts it in on a rig started before
  it, or that Sushi has it bypassed. Not seen on the rig or a phone.
- **The stage screen (S5).** One glance: the rig, up or down, load and xruns,
  each channel's level, and the last error. One tap: a 56 px bypass per plugin,
  or a card opened for its knobs. Locked by default; unlocking takes two taps.
  While a setlist plays, the song band under its first row (below).
- **The stage's volumes, its lock and its rig dropdown (#182, 2026-11-18).**
  For a phone. **The lock holds every stage volume**, the master's and each
  channel's (`volumeFader` with `where` "stage", `R.lockRefusal`
  "stage_volume"): the fader is disabled (no drag, tap or key), the wheel is
  left to the page, the value field is read-only and refuses a commit, and
  the step buttons are off; each shows the lock's icon (`lockIcon`, the Lock
  button's) and says why in its title. Knobs, bypass and Record are not held.
  *Decided:* the rack's volumes are not behind the lock, as before: the rack's
  lock already leaves Stop and Switch to usable, so it is not the stage's.
  **−0.5 dB and +0.5 dB buttons** either side of each stage fader, on one
  row with a cell holding the name over the value field, which fills the
  cell so it is 44 px to tap (`R.volumeNudged`): a tap is exactly
  `VOLUME_STEP_DB` from the level rounded to 0.1 dB (Sushi's 32-bit float
  reads 0 dB back as −0.0000029, and a step from that drifted and, at the
  master's top, sent a redundant request; `VOLUME_SAME_DB` is the tolerance),
  never held to whole dB as a wheel notch is. Held `VOLUME_HOLD_MS` (400 ms)
  it repeats every `VOLUME_REPEAT_MS` (100 ms), at most `VOLUME_REPEAT_MAX`
  (12, so 6 dB) a hold, and stops on a release anywhere, `pointercancel`
  (a press the browser takes for a scroll moves nothing), `pointerleave`,
  the window's blur, the page hidden (`visibilitychange`), the lock, the
  button drawn again, or an end. The ends are `volumeStepped`'s: the master
  stops at 0 dB, and over it + sends nothing and − goes to 0 dB; a channel
  stops at +6. 46 by 44 px each.
  **The rig dropdown** (`rigsRegion` with `dropdown`, `R.rigSelect`,
  `R.rigSelected`) replaces the stage's list of rigs, in the header's first
  row in the rig's name's place, beside the Lock button: a native select of
  `config/rigs/`, the running rig selected, else the one chosen, else the
  screen's title ("Rig down", "Agent not answering"), styled as the title
  and cut short with an ellipsis, its `title` the whole name (the `h1` is
  kept for screen readers). Choosing another rig with one up switches to it
  through `lifecycle("switch")`, as the list's Switch to did (live or by
  restart, the same notices, busy and refusals); with none up it chooses
  the rig for Start. Shown but off while locked (no border, no arrow), while
  a command runs, or with no agent. Start and Stop and the guide's link are
  one row under the tiles, only unlocked, and the rig's problems in a word
  or two under the tiles; **Stop?**, the busy line and every result are in
  the activity zone under the header (#245). The locked header is no taller than before
  #182 (234 px at 320 by 568, against 240), and the same in any font: its
  lines have fixed heights and a tile's lines never wrap, cut short with an
  ellipsis instead (with DejaVu Sans in place of Inter, as in CI, master's
  was 250 and the first draft's 244). Tested in Chromium at 320 (and
  320 by 568), 390 and 1280 px (`test_ui_stage.py`); not on a real phone or
  a touch screen.
- **Start, stop and switch (v0.1, #111).** The rigs of `config/rigs/` in a
  list (the rack's right column; on the stage screen a dropdown since #182, and
  Start and Stop there only while the lock is
  off): pick one and Start it (a rig of channels), Switch to it, or Stop the one that is up, which takes a
  second tap because it cuts the sound: **Stop?**, **Yes** or **No**, asked in
  the activity zone (#245), where Stop is off meanwhile. A switch says whether it was made live
  or by restart, and why. While a command runs, from this page or another,
  nothing else is offered and what is running is said, in the activity
  zone; a refusal shows the agent's reason there.
- **The rig box (#257, 2026-11-28).** The owner's words: "I have to scroll
  to save rigs and things. I would like stop rig, new rig, save, save as and
  revert to all be together at the top of the rigs section in a smaller
  box." On the rack, the column's head is **RIGS** (since #224's part 3 the
  **Rigs | Setlists** switch, below), and under it one bordered box of two
  rows: **Start** (with no rig up) or **Switch** (with another rig chosen),
  **Stop** and **New rig…**; then **Save**, **Save as…** and **Revert…**,
  with the last save's time ("Saved 14:02"), why Save is off when it is,
  and the guide's link on one line under them. Save as's form and Revert's
  list open inside the box. The list of rigs is under it, with its Delete
  on each row; the takes folder after. The **SAVE** heading that stood
  between the picker and Save is gone: nothing else hung off it, and the
  count of unsaved changes is on Save as before. Each button shows a word
  or two and its `title` says the rest; a button's accessible name is its
  whole label, so a screen reader (and the tests) still hear "Stop
  electric_board", "Switch to electric-delay", "Save to electric_board, 1
  unsaved change". Save as… and Revert… keep their ellipses, as Load… does:
  each opens something before it acts. What each button does is unchanged:
  Stop still asks **Stop?** in the activity zone and is off meanwhile,
  Start and Switch still go through the same `lifecycle`, Save, Save as…
  and Revert… are `saveRegion`'s as before, and none of the five is behind
  the lock on the rack (the stage's dropdown and its Start and Stop are, as
  before). On a laptop the buttons are 34 px tall at 13 px, and the rows
  of the list 36 px: with twelve rigs listed and a rig up, the five are
  in view without scrolling at 1440 by 900 and 1280 by 800, their tops
  at 171 and 211 px, against Stop at 790 and Save at 1023 px before
  (`test_ui_rig_box.py`, Chromium against `ui_fake`). At phone width
  (640 px and under) the box is the same two rows, wrapping where a word
  does not fit, with each button and row its full 48 px; it is above the
  list there too. The stage is untouched: its dropdown and its Start and
  Stop say the whole label, as they did.
- **Setlists (#224, part 3, 2026-11-30).** The rig column's head is a
  switch, **Rigs | Setlists**, kept in this browser as the open tab is
  (`sushi-rig.column`). Rigs is the rig box and the list, as above;
  **Setlists** is the setlists of `config/setlists/` ([the setlist
  file](setlist-file.md)) in a select, one open (the playing one, or the
  first), "playing" beside it while the agent follows it, and its songs in
  order: each a grip, its number, its name (a tap chooses it, for Play or
  Go to start from), what it is ("now" for the song playing, "missing" for a
  song whose rig is not in `config/rigs/`, struck through, "added" for the
  rig just added), **↑**, **↓** and **×**. Under them **Add rigs…**, then
  **Play** (from song 1, the first whose rig is there, or from the song
  chosen; `POST /rig/setlist/play`), or while it plays **Leave** (`POST
  /rig/setlist/leave`: the rig that is up stays, and C steps through every
  rig again) and **Go** (to the song chosen); **More…** (Delete, into
  `config/setlists/.deleted/`, with no confirm, off for the playing
  setlist); and **New setlist…**, just a name, checked as typed by the new
  rig's rule, then **Create** (`POST /setlists/new`). Every edit sends the
  whole list (`POST /setlists/<name>/songs`) and is one step of the one
  Undo, whose title says it ("Undo songs of friday"); for the playing
  setlist the page sends which song is current after it (`song`), so a song
  moved is followed exactly, two on the same rig included, and the current
  song removed hands on to the song that followed it. Each edit also sends
  what it was made on (`base`: the songs as the page read them, the row or
  the drag's own, and the song it believed current); the agent refuses it
  (`409 changed`) when either has changed since, an Undo, another page or a
  press of C between two reads, and the page says **Changed elsewhere**
  (the agent's words on hover), reads the setlist again, and does not send
  the edit again. A song change is not an Undo step. What each did is said in
  the activity zone, the rig in its chip's place: "fuzz-lead · Added · song
  2", "Moved up · song 5", "Removed", "Playing · song 3", "Left", and a
  refusal kept until dismissed, the agent's words on hover. **Adding a
  rig.** Add rigs… opens the Library drawer on its new **Rigs** tab (the
  drawer now has **Plugins | Rigs**; a chain's "Add after…" opens it on
  Plugins, and switching to Rigs shows the Setlists side): every rig of
  `config/rigs/` with its channels in a word ("2 channels") and each
  channel's input and plugins on hover (`GET /rigs/<rig>/channels`), where
  it already is in the setlist ("in", "in ×2", "song 4" for the one just
  added), a search, and **Place** (At the start, After each song, At the
  end), where **Add** puts a rig; after an Add, Place follows the song
  added. On a laptop (wider than 640 px) the drawer is **docked** beside the
  rig column, which stays in reach (the rest of the rack is faded and inert,
  the activity zone and its Undo are not), and a rig is **dragged** from it
  with a mouse or a pen into the setlist: a gap opens between the songs
  where it would land ("2 fuzz-lead"), and the drop is one edit; let go
  elsewhere, nothing is added. On a phone the drawer is the sheet, and Add
  with Place is the way in: a finger on a rig's card scrolls the list and
  never drags it (a song's grip, below, does drag by touch).
  A song moves by its grip the same way (pointer events, captured, a move
  of 5 px before it is a drag, by a mouse, a pen or a finger, Escape or a
  lost pointer cancelling it), or
  by ↑ and ↓, the focus staying on the song moved. A song may repeat a rig.
  **The lock** holds every edit (`setlistEditBlocked`, `SETLIST_LOCKED`: ↑ ↓ ×, the
  grips, Add, New setlist…, Delete, and their Undo), each off with the
  reason as its title; Play, Go and Leave are allowed locked, as the rack's
  picker switches rigs locked. The playing setlist can be edited unlocked.
  **A rig deleted** from the Rigs side names the setlists that keep a song
  on it, in the activity zone ("Deleted clean · In friday", the agent's
  words on hover), and the song shows as missing there. The setlists are
  read while they are on screen, every 3 s and at once when the playing
  song, the Undo's next step or the rigs change. The decisions are
  rig.js's (`setlistEdit`, `setlistSongsCall`, `gapAt`, `placeChoices`,
  `placeIndex`, `placeAfterAdd`, `rigShelf`, `rigMatch`, `setlistRows`,
  `setlistActs`, `setlistChoices`, `checkSetlistName`, `songChangeSaid`,
  `setlistRefused`), tested on their own and in Chromium against the
  agent's real routes over `ui_fake` (`tool/tests/test_ui_setlists.py`:
  the drag on a laptop, Add and Place at a phone's width, reorder, remove,
  missing, Play, Go and Leave, Undo, locked). The stage's song band is
  below.
- **The stage's song band (#224, part 4, 2026-11-30).** While a setlist
  plays, a band under the stage's first row, over the status line: **"3 /
  12"** in the accent's chip, **the song** (its name, else its rig), then
  **C's disc, NEXT and the song C goes to** (the mock-ups' 3a), all from
  `/health`'s `rig.setlist` ([the agent](agent.md#setlists-224)): where C
  goes is the agent's `next`, never worked out on the page, so a missing
  song is skipped and the last song goes round to the first exactly as C
  does, and the `title` says so ("C goes round to song 1 of friday-crown,
  clean. This is the last song.", "It skips 1 missing song."). The disc is
  the switch whose job is Next on the machine file's device (`GET /midi`,
  read on the stage only while a setlist plays); with none, the band says
  Next without one. On a phone (640 px and narrower) C's Next comes first and
  the count sits at the right with the song small under it (5a). With no
  setlist playing there is no band and the stage is as it was. **Locked**,
  nothing in it is a button. **Unlocked**, the song is a button with a
  chevron that opens the setlist's songs over the page (3d), read from `GET
  /setlists/<name>` when it opens and again when the song, the count or the
  Undo's next step moves, every time it opens; until that read is in, it
  says "Reading…" and nothing in it can be tapped. A song is played by `POST
  /rig/setlist/song` with `base` (`R.jumpCall`): the setlist and song the
  band showed playing and the songs as read, so a Leave, a Play or a press
  of C elsewhere, or a reorder or hand edit of the file, is refused `409
  changed` and nothing switches; the page says **Changed elsewhere**, keeps
  the list open and reads it again, and never sends the tap again (#224's
  part 4 review: a play with no base had started a setlist just left, or
  played whatever now sat at that number). The one playing ("now") and a
  missing one are there, off, with why in the title; **Leave <setlist>** is
  at its foot. Escape (the
  focus back on the song), a tap outside, a song played or the Lock close
  it. **Back** and **Leave** join Stop in the slim row under the tiles (3e):
  Back is the page's alone, `POST /rig/setlist/back` with `round`, the song
  before, round from the first song to the last as C goes round the other
  way, missing songs skipped, its target the agent's `back` in its title
  (an older machine file's `previous-rig` pedal also goes back, stopping at
  the first song). The row is drawn again while a change runs; the focus
  stays on the button that had it, Back after Back, and Stop after Leave
  takes Back and Leave away. A current song past the end (the file
  shortened by hand) is counted as the last, as the agent steps from it:
  "3 / 3", never "6 / 3", and Back from it is a step back, not round.
  None is an Undo step; what each said goes to the activity zone, as the
  rack's ("Playing · song 5", "Back · song 1", "Left"). **Muted**, the band
  stays, between the MUTED band and the big tuner, slimmer (44 px, NEXT
  inline, the song's name dropped on a phone) so the tuner keeps its room;
  none covers another, and C still moves the song with the mute held. With
  it, the MUTED band was made to fit a phone: D's disc, MUTED, Tuning and
  Unmute were wider than it, and Unmute went past the screen's edge; MUTED
  is smaller there, and under 361 px Tuning is left to the big tuner. The
  decisions are rig.js's (`songBand`, `bandSongs`, `nextControl`), tested on
  their own and in Chromium in `tool/tests/test_ui_song_band.py` (shown and
  hidden, "n / N" and the next song with the wrap and a missing song skipped,
  a press of C, locked and unlocked, the list's jump, Back round, Leave from
  the row and the list, 320, 390 and 1280 px, muted with the tuner). Not seen
  on the rig, on its touch screen or a real phone, and no C pressed on a real
  board with a setlist playing.
- **The amp.** A card at the top of its channel's tab (above), since the amp
  is in front of the board: the model's name and what it declares, faders for Input and Output in
  dB, Quality shown but not on a fader (it trades CPU for accuracy, not tone),
  and a model picker that asks **Restart amp?** (**Yes**, **No**), since
  the sound cuts out for a moment, refused while locked. Values are labelled as what was last sent,
  never as read back. On the stage screen, only the model's name and the
  output level, and only while the lock is off, as Start and Stop are.
  **Amp not wired** (#246) on the card, the links missing in its title,
  when Carla runs and `GET /amp`'s `wiring` says the guitar's link into NAM,
  or NAM's into Sushi, is not made (`wiringTag`). A rig started with
  `--no-amp` whose file has an amp shows **Amp on** on the card (behind the
  lock), which asks **Restart?** and restarts with the amp (`POST
  /rig/restart {"amp": true}`); a restart refused for unsaved work offers
  **Restart anyway**, still with the amp. A rig whose file has no `amp:`
  (`GET /amp`'s `add_amp`, #246) shows **Add amp** instead (behind the
  lock, `lockRefusal(…, "add_amp")`): it opens a **Model** picker of the
  models `GET /amp/models` lists (one that cannot be played here is listed
  and off), and the one chosen asks **Restart?**; **Yes** sends `POST
  /amp/add {"model", "rig"}`, which writes the amp into the file and
  restarts the rig with it. The notice says "Amp: <model>", with the
  restart's warnings in a word or two (`warningsTag`); a refusal for
  unsaved work offers **Add anyway**. Its Undo is held while locked, as a
  load's is. The decisions are rig.js's (`ampCard`'s `addAmp`,
  `addAmpOffer`, `addAmpCall`, `addAmpOutcome`).
- **Save (S4).** In the rig box (#257): Save writes the
  running rig's own file of `config/rigs/` in place, keeping its comments, and
  is offered whenever a rig that can be saved from here is up, since the
  count on it is only what the agent saw (its title says since when, and
  that a count of none is not proof the file holds what is playing); for a
  run an older `up` started from a v1 config (retired, #218), or with the
  retired panel, whose SAVE listener still runs beside it (/health's
  `panel`), both buttons are off and say to restart it to save; the amp card
  of such a panel run offers no change either ("Started with the panel").
  Save as… asks for a name, checks it by
  the rule the agent saves by (lowercase letters, digits, `-` and `_`) before
  sending, and writes a new rig that becomes the running one. The answer, in
  the activity zone (#245), says
  what was written, that it is **not committed** (the agent never commits) and
  the commit it sits on, or the agent's reason for refusing (another rig's
  name, a plugin on the rig the agent did not add, or one gone that it did
  not remove). A Save as whose file waits for a restart (a pedal or a
  channel written for it, #192: the answer's `restart`) says the rig plays
  as it was loaded until then, with why, and offers **Restart**, which asks
  **Restart?**, as an edit of the rig's file does. A Save over the file is a
  step of the one Undo, which puts the file back as it was and counts what
  it wrote as unsaved again; a Save as is recorded as a step it cannot take
  back (#209). The count then
  starts from that save: a change after it, or an undo past it, is unsaved
  again. Allowed while locked, since it changes neither the sound nor the
  structure. Not on the stage screen: saving is not a stage action.
- **The compiler's copies to stereo, and "mono" (2026-11-06).** A copy to
  stereo (`<plugin>_to_stereo`, stereo.py) is the compiler's, and is shown
  nowhere: not as a card on either screen, nor among bypasses, unsaved
  changes or undo. The page knows one by whatever says so first, its uid,
  the reserved suffix no other name may carry, or a role of "stereo", before
  any role `/live/plugins` gives (on the rig, copies were drawn as plugins;
  a browser test makes `/live/plugins` give one a null role and finds it
  nowhere). The plugin a copy follows carries a small **mono** badge, its
  title "mono: processes the left side and its output is copied to both";
  where it follows a stereo plugin on the same chain, with nothing mono
  between, the badge is amber and says "after <that plugin>: this collapses
  its stereo width", since Sushi gives a mono plugin channel 0 alone (#119).
  Each plugin's width comes from plugin-ports.txt, the compiler's own table,
  as `width` on `/live/plugins`.
- **Revert to a previous save (2026-11-06).** The only view of history the
  rack has, beside Save. **Every save from here keeps a snapshot** of the file
  exactly as it was written, with when, the rig, and the commit it sat on, in
  `<checkout>/.sushi-rig/saves/<rig>/`: with the checkout, because a snapshot
  is a version of one of its files (the runtime dir is tmpfs and forgets them
  at logout, and the user's state dir would need keying by checkout and would
  outlive one deleted). The directory ignores itself (a `.gitignore` of `*`
  inside, beside the line in the repository's own), so `git status` stays
  clean in any checkout. **The 50 written last per rig are kept**, pruned by
  the order they were written, never by the clock (the rig's can run behind),
  and never the one just written; the commits are there for anything older.
  A git that does not answer leaves the saves listed and says why the
  commits are not. "Revert…" lists the saves by time and how long
  ago, the one the file is now marked, then **the file's own commits** (`git
  log`, read-only, off the agent's loop, with a timeout). Tapping one
  **reverts to it at once** (#209: until then a confirm named what was lost;
  the one Undo now puts the file back, and switches the rig back to it). The agent
  writes the point back **byte for byte** (a plain write, not `write_rig`,
  which merges into the file that is there and so keeps *its* comments, not
  the snapshot's), compiling it first and refusing with the compiler's reason
  if it no longer compiles. **The running rig is switched to it through the
  live switch** (#112): live where it can be (values, bypasses, plugins added,
  removed or moved), by restart where it must be, and the result says which
  and why. With unsaved live work the agent refuses (409 `unsaved`, as an edit
  of the file does), and the panel asks **Drop changes?** (**Yes** reverts
  with `discard`). The revert's entry in the log is the new baseline: nothing is
  unsaved after it, and the live edits before it are another run's: the one
  Undo goes past them to the revert itself. `GET /rigs/<name>/saves` and `POST
  /rigs/<name>/revert {"save", "discard"?}` are the agent's routes.
- **New rig, and a channel's input.** "New rig…", in the rig box at the top of RIGS (#257),
  opens the New rig screen (`#new-rig`): a name, then a channel per row, each
  with a name, an input picked from the machine file's roles (each shown with
  its port), mono or stereo, and optionally a channel of another rig to start
  from. Stereo is offered only where the role can give it: otherwise the
  option is there but off, with the patchbay's reason under it (one port
  needs `mono_to_stereo`). "Add channel" adds rows up to three, and past that
  refuses with the compiler's own arithmetic; the agent's reasons for those
  hints come from `GET /machine/roles`, which asked the compiler. Create
  writes the file and offers to start it (or switch to it, with a rig up);
  the agent's refusal is shown in place, with the lines to add to the machine
  file when a role is missing. On the rack, each channel's strip shows its input as the running
  rig's file has it, with "Change input", and "Add channel" is under the
  strips. With no rig of channels up, the column still says CHANNELS and, in
  a few words, why nothing can be edited there (the whole reason on hover):
  on the rig, a v1 run drew nothing at all, and nothing said why a vocal
  channel could not be added. Each edit writes the file, says what it did in
  a title (the file and what git says of it on hover), and offers
  **Reload** (#142), beside a word from the agent's diff: **Live**, or
  **Restart?** (a channel added or moved, an input changed), for which Reload
  asks **Restart?** first since the sound stops for a few seconds. Each edit
  is a step of the one Undo, which puts the file back (#209), until the
  reload, whose one step then holds them. Add channel and Change input are
  not behind the page's lock (they write a file); **the reload is**
  (`lockRefusal(…, "reload")`: locked, Reload says "Not reloaded" and
  "Locked"), and so is a channel's move. With unsaved changes the agent
  refuses an edit until a Save. A change made after the edit makes the
  reload refuse too, with **Reload anyway** as a second tap.
- **Moving a channel (#142).** Each strip's input line has **↑** and **↓**
  (`Move vocal up`, `Move vocal down`), off for the file's first channel up
  and its last down (`R.canMoveChannel`, by the file's order). A move swaps
  the channel with its neighbour in the file, comments kept, and is said and
  offered a reload as the other edits are; the strips stay in the order the
  rig plays until then. A channel's place is its track's in Sushi and the
  engine inputs and bus it is given, so the reload is always **Restart?**.
  Behind the lock (`lockRefusal(…, "move_channel")`), its Undo too.
- **Reload and File changed (#142).** While the running rig's file differs
  from what plays (after an edit, or a hand edit in a text editor), the
  status zone says **File changed** and the activity zone offers **Reload**
  beside **Live** or **Restart?**, unless an edit's own answer offers it
  already; a file that will not compile says **Won't load** and offers
  nothing, its reason on hover. Reload sends `POST /rig/reload` with
  `restart: false` and the rig drawn; one the diff says restarts asks
  **Restart?** first and then sends `restart: true`. **Reloaded** with
  **Live** or **Restarted**, the plan's file and reasons on hover; **Not
  reloaded** with **Reload anyway** for unsaved work. A Yes or Reload anyway
  given after the lock came on is said **Not reloaded**, "Locked". An edit's
  Reload goes once the file is what plays again (`GET /rig/reload` says
  `changed: false`: another page reloaded it, an Undo put it back) and on
  any Undo, the edit's words staying, so it never hides File changed. Its Undo, behind the
  lock (`UNDO_LOCKED_ACTS`), puts the file back as it played and switches
  the rig into it. The decisions are rig.js's (`reloadCall`, `reloadWord`,
  `fileChanged`, `reloadOutcome`, `moveChannelCall`, `canMoveChannel`),
  tested on their own and through the page in `tool/tests/test_ui_reload.py`. A new rig that moves other rigs' Program
  Change numbers says so under Create, with a table of before and after.
  Nothing of this is on the stage screen.
- **Delete (#129, #209).** Each row of the rack's rig picker has a
  **Delete** beside the rig's name (the stage's picker has none). On the
  running rig's row it is off, its `title` saying why: switch away or stop it
  first. Which row that is, `GET /rigs` says (`running`, the rig file the
  agent refuses to delete), and the page reads `/rigs` again whenever
  `/health`'s run changes, so a switch from a pedal or another page moves it.
  Delete moves the file into `config/rigs/.deleted/` **at once, with no
  confirm**, and the one Undo puts it back (#209). Until #209 it asked the
  agent for a dry run and showed a confirm naming the file, what git holds of
  it and the Program Change numbers that move, then offered an Undo of its
  own under the list for 15 s (#189); the agent's dry run (`{"dry_run":
  true}`) is still there for curl. A refusal is said under the list in a few
  words, the agent's reason on hover, until its × is pressed. The page
  removes the record its Undos once kept in this browser
  (`sushi-rig.binned`, `R.RETIRED_KEYS`) as it loads, and never reads it.
- **A channel from another rig (#208).** Each strip's input line has
  **Load…** beside Change input, which opens a panel in the strip (a group,
  "Load onto board"): a picker, **From**, of every channel of every rig of config/rigs
  (`GET /rigs`, then `GET /rigs/<rig>/channels` for each, read again as the
  panel opens), grouped by rig and labelled `rig / channel`, the strip's own
  channel left out; and **Load**. It is behind the lock, as an add or a
  remove is (`lockRefusal(…, "load_channel")`), since it changes the rig's
  structure. The answer is shown in the panel in a few words (#209): its
  title ("Loaded accustomed / board onto vocal") and, refused, what is
  wrong; the rest (live, or the restart and its reasons, that Revert… goes
  back, and the notes: the amp, another width, a MIDI mapping that followed
  its plugin, or one dropped) is the box's title. Locked, the panel says
  "Locked", the lock's words its title. The one Undo puts a load back. A
  refusal a second tap answers offers it, keeping any yes
  already given: **Load anyway** (`discard`, dropping the unsaved changes),
  **Drop N and load** (`drop_midi`, dropping N MIDI mappings, each mapping listed with
  what it did and why it would do nothing). **Load with amp** (#246) is
  beside **Load** when the channel chosen is of a rig whose file has an
  `amp:` and the running rig's has none (`GET /rigs/<rig>/channels`'s
  `amp`, `loadWithAmp`): it asks **Restart?**, since the amp comes with a
  restart, and loads with `"with_amp": true`, the source rig's amp written
  into the file with the channel; its title ends "with amp", and a second
  tap keeps the amp. **Load** is as it was. The call names the rig the
  page drew (`rig`), which the agent refuses as `changed` if another is
  running by then. An answer is its channel's: it is said in the activity
  zone with that channel's chip (#245), for the rig it was asked on only, its second tap loads onto that
  channel, and it goes when another strip's Load… is opened; Load with amp's
  **Restart?** is asked there too. While a load
  waits its panel stays open: **Close** and every strip's **Load…** are
  off until the answer is in, so it is seen. After a load the page reads the
  rig's file again; the chain itself follows `/live` as it always does.
  "Start from" on Add channel and the New rig screen offers the same
  channels with the same labels. This replaced #127's channel presets and
  its Save channel as…. The decisions are rig.js's (`sourceChoices`,
  `sourceValue`, `sourceFrom`, `channelLoadCall`, `loadOutcome`), tested on
  their own and through the page in `tool/tests/test_ui_channel_load.py`.
- **Removing a channel (#190).** Each strip's input line has **Remove**
  beside Load…, which opens a panel in the strip (a group, "Remove vocal?",
  with Close) and asks **Remove?** with **Yes** and **No** in the activity
  zone, the channel's chip beside it and the strip marked (#245); the panel
  says what goes, in one line:
  "vocal · 1 plugin · 2 MIDI", its title the whole of it (the chain's
  plugins, the send, and each control of the rig's MIDI map that names the
  channel, read from `GET /midi`: a parameter or bypass of its plugins, its
  mute, its volume, a blend with another). On the rig's last channel it says
  **Last channel** and asks nothing (a rig needs one). It is behind the lock,
  as a load is (`lockRefusal(…, "remove_channel")`): locked, Yes is off and
  the panel says "Locked". Yes sends `restart: false` and the rig the page
  drew; a removal of a channel that plays is a restart, so it comes back
  asking **Restart?**, and Yes sends it again with `restart: true` (one
  added to the file and not yet playing is taken out of the file with no
  restart, said "Removed from file"). A refusal is said in the activity zone in a few words with the second tap
  it offers, keeping any yes already given: **Remove anyway** (`discard`),
  **Drop N and remove** (`drop_midi`), the controls named on the page ("MIDI:
  d, knob1") and each with why in the title. Once removed the strip goes,
  and "Removed vocal" is said in the activity zone (the restart and why, and
  that Revert… goes back, on hover) until its × is pressed, while that
  rig is drawn only. A removal written and not played (`not_switched`, or
  a timeout, `written: true`) is said there too, **Not switched**, the
  reason and the pedals' note on hover, since the strip has nothing of the
  channel left to show it in. A load and a removal wait for each other: while
  one is in flight, the other's buttons are off. The one
  Undo puts the channel back, held by the lock as a load's is
  (`UNDO_LOCKED_ACTS`); that is a restart, which it asks about. The
  decisions are rig.js's (`channelRemoveCall`, `midiNaming`, `channelGoes`,
  `removeOutcome`), tested on their own and through the page in
  `tool/tests/test_ui_channel_remove.py`.
- **Pedals: assigning a device's controls on the rack (#192).** Where the
  machine file describes a device (`GET /midi`'s `controllers`), each unit
  row has a pedal badge between its knobs and its on/off, and each playing
  channel's strip one beside its name: a 44 px pill, dashed while nothing is
  on that target, else naming the control (**C**, **pedal**), lit while a
  control on it is heard. Tapping it opens a panel in the row (a group,
  "Pedal for overdrive"), as a strip's Load… panel opens in the strip: a
  select a target, **none** then each control whose `takes` has that
  binding, one in use elsewhere saying where (**A (now vocal on/off)**) and
  a switch with a job shown, **disabled**, in two words (#224: **C · Next**,
  **D · Mute all**), the reason in the option's `title`: a job beats a rig's
  map (#266), and the machine file is where it changes. An effect's panel has **On/off** (`bypass`)
  and, for each expression control, **pedal sweeps** with the unit's
  parameters in its panel's order and labels (`R.pedalParameters`: not a
  profile's control of several, not one it hides, not a read-only one); a
  channel's has **On/off** (`mute`) and **Volume**, and, where two or more
  channels play, a **Blend** row (#222, a group whose `title` says which
  channel is at the heel and which at the toe): **blend**, the expression
  control (none, then each whose `takes` has `blend`), **with**, the other
  channel (each playing channel but this one, never the master; "choose"
  first while none is picked among several, the only one picked already
  where there are two; a blend's other channel the rig does not play yet,
  in the file and not reloaded, offered too, "(not playing)" in its
  `title`), and **Swap** once a blend is on. Both picked sends
  `blend: [this, other]`, this channel at the heel; a half-picked row is held
  as the page's draft. A blend on is shown from either strip (each badge
  names the control, each panel has the row filled in, each fader says
  "driven by"); its other channel or its control changed keeps each channel
  at its end, so a control changed is the same target and the one it had
  comes off it (`replaced`; a blend's pair is the same target in either
  order), and a new other channel is said as "pedal now blends board and
  keys, not board and vocal", not as a move; **Swap** sends the same control on
  `[toe, heel]`, which the agent answers as `swapped`, not a move ("Heel and
  toe swapped" in the result's title); **Even** (#222), beside it, sends the
  blend with both channels' `fades` at `[0, 100]`, disabled when they are
  already, its `title` saying where the two lanes meet (`R.blendEven`,
  `R.blendNote`: "Both play between 30% and 60%." or "A gap: neither plays
  between 40% and 60%."); **none** takes the control off. A blended
  channel's cuffs are on its strip's volume fader, not in the panel
  (`cuffTrack`, `R.blendCuffs`): while the running rig's file blends the
  channel, the fader's track is the pedal's travel, heel at the left, its
  thumb put away (`.has-cuffs`), and two `role="slider"` cuffs sit on it in
  the channel's colour (`--accent` for the heel's channel, `--toe` for the
  toe's), each 44 px high to grab, the visible mark 4 px wide, with a thin
  fade between them; their percent shows on hover, focus or drag only. A
  drag (pointer events, so a touch too) or the arrow keys (1%; Page Up and
  Down 10%; Home and End) move one, never onto the other (`R.cuffMoved`,
  `R.cuffKey`); where the two are closer than a cuff's grab width
  (`R.cuffPick`, 28 px), a press drags whichever the first move goes
  towards, the start leftwards and the end rightwards, so a pair stacked at
  [99, 100] can be pulled apart. It is sent when let go, one POST /rig/midi/assign
  (`R.cuffCall`: the blend with both channels' `fades`), one Undo step; one
  let go while another assignment is on its way waits for it, the latest
  only. Off while locked (`aria-disabled`, the lock's reason in the cuff's
  `title`). A refusal opens the strip's pedal panel, where refusals are
  said. The pedal's position is a line on the track, from `/health`'s
  `agent.midi.seen` value for the blend's control over the pedal's typed
  `range` (`R.pedalTravel`), and the fader's value stays the channel's
  volume as `/live` has it. A cuff is named, as a fader is, so the strips
  rebuilt give it the focus back; a list rebuilt empty and then whole again
  (a `/live` read refused while `/health` said the agent was free, which an
  assignment's re-plan can bring) gives it back on the second rebuild, and
  only that: the first rebuild with live strips, or the focus going
  anywhere else, drops what was kept. Not on the stage. One
  driver per channel is the compiler's to refuse; the row says it ahead only
  in a **with** option's `title` ("vocal (has Volume): …" for a pedal on
  its volume, "vocal (already driven): …" for another blend), and a refusal of
  it is said in the activity zone as "Not assigned · vocal already driven"
  (`pedalRefusedWords`), the compiler's sentence on hover. The master's strip has
  none (its mute and its volume cannot be a pedal's), its units do. Choosing
  sends POST /rig/midi/assign ([the agent](agent.md#assigning-a-pedal));
  **none** takes the control off. A control in use elsewhere is moved at
  once, with no confirm: the one Undo puts the assignment back (#209; until
  then it asked **Move C** or **Keep it**). The badge names its panel
  (`aria-controls`), and the focus goes back to it when an assignment closes
  the panel. Behind the
  lock (`lockRefusal(…, "pedal")`): locked, the badge opens to show what is
  assigned and every select is disabled, with "Locked" under it (the reason
  on hover). A refusal is said in the panel in a few words (the compiler's
  on hover) and **Save & assign** for unsaved work, and what worked is said by its title, with
  **Restart** and its **Restart?** when the answer is `restart`: all three in the activity zone (#245),
  where the focus goes to that Restart. After an answer the page reads `GET /midi` again
  (it is otherwise read once a run, kept by `runKey`) and the running rig's
  channels, whose `blended` gives a pedalled volume its "driven by". **PEDALS**,
  under the strips: the device, its state from `/health`'s
  `agent.midi.feeds` (**listening**, **not connected** for `absent`,
  **waiting: this rig needs it, and it is not plugged in**, or the problem),
  then each control and what it does on this rig, with a light and, for an
  expression pedal, its last value. A switch with a job (#224) says it in a
  word, marked **every rig** (C **Next**, D **Mute all**), its `title` saying
  the rest: it does its job on every rig (#266). Where the running rig's file
  still has a line on it (`GET /midi`'s `ignored`), a line of its own under the
  row says **Old line** (so it is not read as "Next is not used"), the line
  and why in its `title`, with a one-tap **Drop** beside it, which sends POST
  /rig/midi/assign with `none` for that control: the line taken out of the
  file, one Undo step, behind the lock (disabled while locked, the lock's
  reason in its `title`), what it said in the activity zone ("Dropped C's old
  line", or "Not dropped" with the reason, busy for one). A Drop refused for
  unsaved work (it would play by a restart) offers **Save & drop** there, as
  an assignment offers Save & assign. #224's **Taken** and the struck-through
  job are gone. A
  light comes on for 1.5 s when the control's count in `agent.midi.seen`
  moves between two polls (`R.pedalLights`, counted rather than timed, so a
  phone's clock does not matter), on the first sight of one only if it was
  heard in the last 1.5 s; drawn in place, so a light rebuilds nothing, with
  the same in words in the row for a screen reader ("heard just now",
  "heard before", "not heard yet"). An assignment that changes nothing is
  said as "Nothing to change", and nothing is written.
  Where the machine file describes several typed devices and the rig's map
  names none, **PEDALS** asks which ("Device for this rig's map"), and the
  assignment carries it. A rig whose machine file describes no device sees
  none of this. The decisions are rig.js's (`pedalBoard`, `pedalOptions`,
  `pedalOn`, `pedalUse`, `pedalChoice`, `pedalCall`, `pedalSaid`,
  `pedalSummary`, `pedalLights`, `pedalDeviceState`, `pedalOutcome`,
  `pedalParameters`, `jobWord`; for a blend `pedalBlend`, `blendOffered`,
  `blendRow`, `blendChoice`, `blendSwap`, `volumeDriver`,
  `pedalRefusedWords`), tested on their own and through the page in
  `tool/tests/test_ui_midi_assign.py`, `test_ui_pedal_blend.py` and
  `test_ui_mute_all.py`. **PEDALS** says a blend as "blend board → vocal",
  heel first, with heel and toe in its `title`.
- **Mute all (#224).** The master out to the monitors muted, from D on the
  board or from the page ([the agent](agent.md#mute-all-224)); takes keep
  recording every channel. While it holds, it is unmissable on both
  screens: a red **MUTED** band over the head (`.muted-band`), with the
  pedal that did it in a disc (**D**; none for the page's) and a one-tap
  **Unmute**; the status's dot red (`tone-muted`) and its line starting
  **Muted**; MASTER reading **Muted** with its fader greyed (still movable:
  its level is kept for Unmute); a red rule under the head; and the
  activity zone saying it in a word (**D Mute all Muted**). The page's own
  **Mute all** (**Unmute** while muted, `aria-pressed`) is beside the master
  in the rack's controls zone and in the stage's top row beside the Lock,
  a speaker alone on a phone (in the rack's header it gives way to the
  band's Unmute while muted). Neither is behind the lock: Unmute must never
  be a second tap away, and a stray mute is undone by one more tap. What a
  tap said goes to the activity zone (**Unmuted** for a moment; **Not
  muted** and why for a refusal). Not an Undo step. The decisions are
  rig.js's (`muteView`, `muteCall`, `muteOutcome`, and `rigStatus`'s
  `muted` tone), tested on their own and in Chromium in
  `tool/tests/test_ui_mute_all.py`. While muted, the guitar's tuner is big
  under the band, with **Tuning** beside **MUTED** (below).
- **The guitar's tuner (#58, 2026-11-30).** GxTuner on the guitar before
  the amp and every effect, always on ([the rig file](rig-file.md#the-guitars-tuner-58)),
  replacing fmit. It shows the **note and octave** (Newsreader, the octave
  small in Geist Mono), the **cents** as a signed whole number (**+3¢**,
  **−22¢**, **0¢**), and a **needle** over −50 to +50 cents with the centre
  and the in-tune zone marked: **green** (`--in-tune`) within ±3 cents as
  shown, **amber** outside; a half cent is rounded away from zero, the same
  either side, so ±3.49 is green and ±3.5 shows ±4 and is amber, as
  `tuner.in_tune` says too. **No note** (FREQ 0, nothing played, or
  nothing read) is greyed, **—** and no needle, and never hidden. Cents
  only, A4 fixed at 440 Hz (decided with the owner); the detail is in the
  `title`: the note, the hertz, the cents against A4 = 440 Hz, flat or sharp,
  and that it hears the guitar before the amp. Where: **small in the rack's
  header, beside MASTER** (a pill the master's size, no word, its name
  "Tuner"); a **band** the stage's width under the stage's head and activity
  zone; on a **phone** a strip, always, on the stage and on the rack, and on
  a laptop narrower than 1241 px the rack's strip in place of the pill, since
  the rig's name and its state are never cut. **While muted** (Mute all, D
  or the page's) the tuner is **big** under the MUTED band on both screens,
  with **Flat**, **Sharp** or **In tune** under the cents, and **Tuning**
  beside MUTED; Unmute, or D again, puts it back. No second mute: it is Mute
  all's. Shown only where there is a tuner: none with no rig up or on a rig
  with no guitar channel, and never shown first by an answer that read
  nothing (a rig without one does not flash it). Read from `GET /tuner`
  ([the agent](agent.md#the-guitars-tuner-58)) every 100 ms while a rig is
  up, the rack or the stage is shown and the page is in view, once a second
  while the agent says there is none, never through `/live` or the poll;
  drawn in place, as the meters are. The decisions are rig.js's
  (`tunerView`, `tunerPollMs`), tested on their own and in Chromium in
  `tool/tests/test_ui_tuner.py`. **Not seen on the rig**, nor with a real string.
- **Record (S7, S8).** A record bar on the stage screen, as the canvas's Record
  frame has it: a take name, a big Record and a big Stop, and while a take
  runs its name and elapsed time in red. Both work locked (recording is a stage
  action), and Stop takes no confirm, since stopping a take loses nothing.
  Whether a take is running is the agent's answer, never the page's, so a page
  opened mid-take shows it running. The name field is filled in with the
  agent's default for the next take (`<rig>-<date>-take-<nn>`,
  [Takes](takes.md#names)), so Record can be pressed straight away. Entering
  the field selects the whole default, so typing replaces it; what was typed
  is the player's to edit and is left alone, and it stays through polls, a rig
  switch and other pages' takes until it is recorded with or cleared. A field
  left empty shows the default again. Only what was typed is sent as a name:
  Record on an untouched field sends none, and the agent names the take by its
  count at that moment. **Selecting the default on a tap is untested on
  WebKit, so on a real phone**: only Chromium is in the tests, and the
  selection is deferred past the tap because WebKit places the caret after the
  focus event (`app.js`, `nameField`). A name the field is too narrow to
  show whole is also written out on a line under the field, wrapped
  (`drawNameWhole`, `.take-whole`), so the take's number is always on the
  page: at 390 px the field holds about 31 characters, and a default is the
  rig's name and 19 more with its number last, so every rig but the shortest
  gets the line on a phone (`docs/guide/img/stage-phone.png`), and the
  longest defaults get it on a desktop too, where the stage is 520 px at
  most: 62 characters for a rig whose name is cut to 43, and 64, the name
  rule's limit, from that rig's thousandth take of a day. A name the field
  shows whole has no such line. The line is of the name Record would use: a
  typed name, or with the field empty or holding only spaces the default,
  which the placeholder shows cut. So emptying the field and leaving it,
  which puts the default back, moves nothing: nothing in the bar changes
  height between a press on Record or Stop and its release. The width is
  measured in the page's own layout (`nameCut`): a hidden ruler in the bar
  (`.take-rule`, out of the flow and clipped, so it moves and widens nothing)
  carries the field's type by the same CSS rule, and its width with the name
  in it is compared with the room inside the field, each time the bar is
  drawn and on each key. So text the browser enlarges past its computed size
  (text-only zoom, a phone's font scale) is measured as it is drawn. Where
  the field holds the name its own `scrollWidth` is asked too, and a cut
  either sees shows the line; a measure that cannot be made shows it as well,
  and never stops the page drawing. The field itself, its 16 px type (under
  16, a phone's browser zooms the page when a field is entered), its caret
  and its scroll are untouched. **Untested on WebKit** like the selection,
  **and with a real text-zoom setting**: Chromium has none, so the tests
  emulate one (`text-size-adjust` under phone emulation). A name
  already taken says the earlier take moves to `_archive/`. Why recording is
  off is said on the bar (no rig, a v1 run, no recorder, or the
  recorder's own reason). A stop's result, in the activity zone (#245; it
  was a box in the record bar), names the take, its folder and `take
  check`'s verdict: whole, or the number of problems and the first, a take
  with problems in the refusal colour and as an alert (until #189 a take
  with problems lost its verdict there: the box showed only a refusal's
  reason). A stop that failed (502, the take stopped) is never called whole:
  it shows `take check`'s problems if there are any, and its reason unless
  that is the read-back failure a problem already says. The take's name is
  said whole there, wrapping on a phone, never cut. A whole take's result,
  like a start's note that an earlier take moved to the archive, goes after
  15 s; a take with problems, a failed stop and a refusal stay until
  dismissed. **The rack lists no takes, and nothing polls `GET /takes`
  (#189)**: the list stayed for ever, and the takes folder is where takes are
  looked at; **Takes** (below) reads it once, when opened. Beside Save, one line names the folder (`takesFolder`, from
  `/health`'s `agent.takes`), and **Open folder** asks the agent to open it
  in the desktop's file manager (`POST /takes/open`) where `/health` says
  this request came from a loopback peer (`can_open`), the one peer that
  route serves. So it is offered on the laptop at `localhost` or
  `127.0.0.1`, not on a phone, which sees the path and no button, nor on the
  laptop by its LAN address, whose requests do not come from loopback. What
  an open said, in the activity zone, goes after 15 s if it worked and stays until dismissed if not:
  "nothing here opens a folder" when neither `xdg-open` nor `gio` is
  installed. **Not run on a desktop**: only a stand-in opener is in the
  tests.
- **The record bar's meters, room left and takes (#139),** as the canvas's
  Record frame (S7) has them, from the agent ([the agent](agent.md)):
  - **Meters.** While a take runs, under its name, one meter a stem, labelled
    by its file (`board`, `board-dry`, `master`): a thin bar of the stem's
    peak (its loudest channel) on a −60 to 0 dBFS scale, a tick at the
    highest peak of the last 1.5 s, and the whole meter red at −0.1 dBFS and
    over, for 3 s, so a clip a glance missed is there for the next
    (`R.METER`, `meterStep`, `meterView`; chosen, not measured). The bar
    falls back 24 dB a second between reads. Each channel's level and the
    hold, in dBFS, are the meter's title. Read from `GET /record/levels`
    every 100 ms (`METER_MS`), and only while the stage shows a take running
    and the page is in view (`metersWanted`); drawn in place by transform,
    so the bar is never rebuilt for them (`drawMeters`). A read that fails
    fades the meters and says nothing: the bar says what is wrong with the
    recorder. The recorder measures in its writer thread, never the capture
    callback, and only for 2 s after a read, so a page that stops showing
    them stops the measuring. What that costs is in [the agent](agent.md).
  - **Room left.** At the bar's foot, how long a take of the stems it would
    record now fits in the free space of the takes folder's disk, rounded
    down: "41 h left", "50 min left" (`R.spaceView`, `hoursLeft`), from `GET
    /record`'s `space`; the free space, the folder and the bytes a second in
    its title. Amber under an hour (doctor's `MIN_RECORDING_HOURS`), red under
    ten minutes; "Space unknown" with why, for a drive not there. Drawn in
    place (`drawSpace`), since it moves with every poll while a take writes.
  - **Takes,** beside it, and on the rack beside **Open folder**: a take
    chosen from `GET /takes` (read when it opens and by ↻, never polled; the
    newest chosen, and again after a stop), and each of its stems in the
    browser's own `<audio controls preload="none">`, from `GET
    /takes/{take}/{file}`, with **Save** (`?download=1`). Its own element,
    keyed by what it lists, so a poll never rebuilds a stem that is playing
    (`playerRegion`, `R.takeChoices`, `takeFileUrl`). A list that cannot be
    read is said in the activity zone. On a phone too: the files are read-only.
- **Broken (S9, #139).** The canvas's "Something broke" frame: what is wrong,
  why, and the one fix. **A state of the stage and the rack, not a screen of
  its own**: the canvas reached it by a "Health" tab in a bottom bar the
  page does not have; a page that jumped to a screen of its own would take
  the player off the one they chose, mid-song, and a tab would have to be
  found; and a broken rig often still plays (the recorder gone, the amp gone
  and the rest on), so the master, the record bar and Stop belong in reach. So,
  on both screens, a red band held at the foot (sticky, over the page and
  just above the screens' bar where one shows; in the flow only at the
  page's end, so nothing on the page moves when it comes: a fader under a
  finger stays put, and the fix is where a thumb is) (`brokenRegion`,
  `R.brokenView`): what is wrong in a word or two, the worst first and how
  many more beside it (**Sushi unreachable**, **Sushi exited**, **Start
  failed**, **Restart failed**, **Amp exited**, **No amp**, **Amp not
  wired**, **Links not made**, then the children that play on, **Patchbay
  exited**, **Recorder exited**); every fault and the log in its title; the
  log's path under it (the crash record's, else the run's `log_dir`); and the
  fix. For a rig up: **Restart** (the agent's restart from the rig's file,
  refused for unsaved work with "Restart anyway", as every restart is) and
  **Stop**, each asked first in the activity zone ("Restart?", "Stop?"),
  since each cuts the sound. Not behind the lock: it keeps a working rig from
  stray taps, not a broken one from its fix, and S9 offers the fix with the
  stage locked. For a start that failed, the rig down: **Start again**, the
  same rig, one tap. The header takes S9's red too (`.is-broken`). Broken is
  the running rig's state: a child that exited in an earlier run, a rig
  simply down, an agent not answering (nothing here could act) and a
  command running are not. The status zone's words stay as they were: the
  band is the fix, they are the record. Of S9, the measured tone test
  ("0.00 % THD") and the list "everything else · measured" are not built,
  since nothing measures the sound (#49), nor is "Play on without the amp".
- **A child of the rig that exits** (the amp, Sushi, qpwgraph, the
  recorder) is on both screens, in the status zone (#245), in the same box and colour as the agent's last
  error, from `agent.supervisor.crashed`: which process, how it ended, what it
  means for the sound ("the recorder ... sound is unaffected, but Record
  cannot start a take"), and that restarting the rig brings it back, since
  nothing restarts it on its own. The supervisor's own problems (a group that would not stop, its
  holder lost) are shown the same way. A crash outlives its rig in the record,
  and once that rig is down the box says so instead of telling you to restart.
- **No tuner (#262, 2026-11-30).** The rig no longer starts fmit, the
  external tuner, so the page has no **Tuner** word for a child. An agent
  from before then, serving this page from an updated checkout, can still
  report fmit's crash or list it among the rig's children: the page passes
  over both quietly (`R.retiredChild`), with no box and no Broken band, and
  never says a tuner is broken or missing. The tuner in the rig replaces it
  (#58, the guitar's tuner, above): a plugin in Sushi, no child.
- **Dismissing a problem (#261, 2026-11-29).** The owner: "Is there a way I
  can get rid of an error message on the bottom bar once it appears? e.g.
  the 'Tuner exited' error." The bar at the foot on a laptop is Broken's
  band; the status zone's boxes say the same in their own words. Each box,
  on the rack, the stage and the New rig screen, and the band, has an ×
  (`problem-dismiss`, `broken-dismiss`; its name "Dismiss <title>", its
  `title` "Hide this until it happens again", the × itself drawn by CSS so a
  box's text is still its words) that hides it in this browser. Not behind
  the lock and no route of the agent's: hiding a message changes nothing on
  the rig. What is hidden is kept in `localStorage` (`sushi-rig.dismissed`,
  every read and write in a try, so storage that refuses keeps it for the
  page's life only), and a reload does not bring it back; another tab of
  the page sees it at once. A problem's identity is its title, reason and
  `at` (`R.problemKey`): the same child exiting again is a new `at`, a
  warning that changes is a new reason, and either shows again; a problem
  with no `at` (a warning, an amp not wired, the pedals failed) is its
  reason, so the same standing warning stays hidden until it changes or
  clears. The band's faults are keyed as the boxes that say them
  (`R.brokenView`'s `keys`), so one × hides both: one problem, one
  dismissal. Once a dismissed problem has cleared its key is forgotten
  (`R.keepDismissed`), but only once the read it came from is in (`/health`
  answered with the agent not busy; `GET /live` for this run, for **Sushi
  unreachable**; the running rig's `GET /rig/reload`; the profiles), so a
  page just loaded does not forget what it has not read yet. **Sushi
  unreachable** and the status zone's **Last error (GET /live)** are one
  failure, keyed alike by the command, the kind of failure (Sushi gone, not
  answering in time, or failed: the status of /live's answer, the start of
  the agent's words) and the run (`R.unreachableKey`, `R.liveReadKey`), not
  by the words or the `at`, which the agent writes afresh on every failed
  read: hidden, both stay hidden for that outage, and the next one, after
  /live has answered, is said again. A failed read's record the agent keeps
  after the outage is keyed by its own words and time again, and the
  dismissal is carried to it (`R.carryLiveRead`), so it does not come back
  when Sushi does.
  **A dismissal never hides that the rig is broken**: the header keeps
  Broken's red, and with every fault the band would say hidden the status
  zone shows **Show N hidden**, its `title` naming what is hidden; a tap
  brings the band and its Restart back, after a stray tap on a stage. That
  link is the only thing it adds: with nothing broken, every box dismissed
  leaves the zone empty. On a phone the band's × is beside its word, above
  Restart and Stop; on the rack at phone width a box is behind the status
  dot's tap, as before. Tested in Chromium against the fake rig
  (`test_ui_dismiss.py`); not on the rig or a real phone.
- **What `up` warned of** (#246) as the running rig came up, by a start, a
  restart or any switch by restart (the picker's, a revert's, a channel load's,
  an Undo's, a pedal's), is in the same boxes from `/health`'s
  `agent.warnings`, in a word or two (`warningsTag`): **No amp** for an amp
  that did not start, exited or is missing, **Amp not wired**, or **Links
  not made**, every line in the title. Only those are boxes for the whole
  run (`boxedWarnings`, so the page is not longer to scroll, #245); any
  other warning ("no machine file ...") is on the notice of the start or
  switch that said it, and in `agent.warnings`. An amp whose links are not
  made (`agent.amp_wiring`) is **Amp not wired** there too. A start, restart
  or switch by restart that warned adds the same words to its notice
  ("Switched to lead · No amp", "Restarted lead · 1 warning").
- **The amp is named by its file** on both screens and in the picker
  (`Neve 2`), and the name the `.nam` gives itself is shown under it as what
  the file calls itself, with the rest of its metadata under "What the model
  declares".

## How it reads the rig

It polls `/health` once a second, and `/live` only while a rig is up: a rig
that is down is shown as a state, in grey, not as an error a second in the
console (#111), while a `/live` failure with the rig up is still shown as the
failure it is. Load and xruns come from `GET /rig/load`, asked every two seconds
while a rig is up: one `pw-top -b -n 2` at a time, its sample shared by every page
asking within 1.5 s, so two pages do not keep pw-top running beside the rig. LOAD is the rig's nodes' share of the
block (B/Q, summed as `sushi-rig top` sums it) against the block's length from
Sushi's driver, XRUNS how many since the page opened, counted per node, marked
when rising. A
pw-top that is missing or fails shows as "unreadable" with the reason. The
same sample is what the agent reads before an add (#137), so the figure in an
`over_budget` refusal is the one LOAD showed. Read during the master's dip
around an add, a remove or a move (#137, [the agent](agent.md#the-dip-around-a-chain-edit)),
`/live` gives the master's `gain` as the level the dip puts back, so the
MASTER fader does not flick to −∞ and back. Each
change is sent as it happens. A change the agent refuses shows the agent's
reason on screen, beside the knob; nothing is put back without saying why.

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

## The named values

Every colour in `style.css` is named in its `:root`, once, and a rule names
a colour, never writes one (#232): no hex, `rgb()`, `rgba()`, `hsl()` or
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
before and after, over 26 states of the rack, the stage, the Library, the
New rig screen and a rig that is down, at 1280 and at 390 px, and none of
9,596 differed; for the seven `rgba()` names, over 54 states (a crashed amp
and a problem's × pointed at among them), none of 23,024, and each of the
nine declarations that changed computed the same on its own. `--ok` is new
and not used yet: green for a rig that is up with nothing wrong, the owner's
decision of 2 Dec, which the screen being built will show (today's rules
keep green for a sound that was measured, #49, and show an up rig in the
accent).

`:root` also holds **the scale** the review set, for rules written from now
on: five type sizes (`--size-small` 12 px, `--size-body` 14, `--size-strong`
16, `--size-name` 20, `--size-title` 28), four steps of space (`--space-1`
to `--space-4`: 4, 8, 12, 16 px), two corners (`--radius-box` 10 px,
`--radius-round`), a control's height (`--control` 44 px, a thumb, and
`--control-large` 64) and one fade for anything that cannot be used now
(`--fade`). The rules that were there before it are left as they are, with
their 22 type sizes and ten control heights, and move onto the scale as each
screen is rebuilt; rewriting them in place would have changed how the page
looks, which this change set out not to do.

`tests/test_ui_tokens.py` holds it, reading the sheet as text: no colour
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

## The desk (`#desk`)

**A new screen is being built beside the old one**, at its own address,
`/#desk`, reading the same agent (the UI plan of 2 Dec 2026, from the design
review of 1 Dec; the mock-up is "Rack", Option 1). The rack at `/` and
`#rack`, the stage at `#stage` and New rig are untouched, and stay the page
until the desk can do everything they do; then one change makes it the page.
Nothing links to it yet: type the address.

It is one screen at 1280x800, and **nothing on it moves**: every part has a
fixed place and size, built once, and only its words, lights and titles
change (REAL-RIG.md's rule, which `tests/test_ui_desk.py` holds with
`assert_holds`, watching 30 parts, through muted, a problem, two, Undo
asking, a plugin off, a rig switching, the engine down, the agent not
answering, the lock off on the rack, Edit's first press, Edit, and a press
Play holds).
Wider windows show it centred at that size; narrower ones scroll until the
phone's layout comes. The visualiser's settings line is not shown under it;
its settings are in the panel's Help (below).

What works in it so far:

- **The top row, six plates.** **Rig**: the rig's name and its state in a
  word or two ("Up 12 min" in green, red while muted, "No sound" when the
  rig is up but Sushi does not answer, "Switching", "Off", "Not
  answering"); while a switch runs or the agent is silent it keeps the
  last name seen, never "rig"; with no rig up, the rig Start would start.
  Either side of it, **Start or Stop** and **Save** (below). **Status**: six lamps (Agent, Engine, Amp, Links,
  Pedals, Record), green when that part is up and nothing is wrong, red when
  something is, dark when it is off or not known. They are drawn from what
  the rack's problem boxes are drawn from, from /health and /live, and for
  Record from GET /record (green only when a take can be recorded; red
  whenever a rig is up and the recorder cannot record: no recorder, one not
  answering, a run started before recording from the web UI existed (an old
  run), or no take that can be planned, by the owner's decision of 2 Dec;
  dark only with no rig, or before GET /record is read). The agent's last error lights a lamp only for a kind the
  agent clears once it is over, while it holds: a failed start, stop or
  switch (Agent), a failed call to Sushi (Engine) or the recorder (Record),
  the master left down (Engine). One it keeps until another replaces it
  (Mute all's check, an error it did not expect) is said once on the
  message line and kept in the Agent lamp's title, as are the exits of the
  group holder and the visualiser tap, which leave the sound as it was. With
  an amp, Links is green only once its links were seen made. The agent's
  own words are in each lamp's `title`, never on the screen. A red lamp
  ignores a dismissal on the rack, which hides what is said, not that it is
  so.
  **Load**: the rack's LOAD and XRUNS, on a plate of their own, never cut
  (past 999% and 9999 xruns, ">999%" and ">9999", the count in the title).
  **Master**: the rack's master fader and its value. **Mute**: Mute all,
  lit red while muted. **Mode**: Play and Edit (below).
- **The message line, with Undo.** One line of fixed height that tells:
  the newest of what the rack's activity zone would say (a refusal, Muted,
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
  (the lock on, nothing left), or the screen is left, where the rack's own
  question for the step stands. Undo's offer to restart after an undo that
  needs one is not on the desk yet.
- **Play and Edit.** The Mode plate's two keys; the lit one is the mode.
  **Play is the lock on, Edit the lock off**: one flag, kept in this browser
  under the lock's own key, so the rack's and the stage's Lock button show
  what the desk set, and the desk what they set, and a first press on one is
  the first tap on the other. Into Edit takes two presses of Edit inside
  four seconds, as unlocking always has: the first turns the key to "Edit?"
  in the accent's outline and the line says "Press Edit again to edit";
  left alone, or with Play pressed, it is let go. Back to Play is one press.
  A page opens in Play unless this browser was left in Edit. Neither key
  changes place or size.
  **What Play holds is one rule** in `rig.js` (`PLAY_RULE`, asked through
  `playRule` and `playHeld`), the only one the desk asks:

  | In Play | Actions |
  |---|---|
  | Live, as in Edit | a dial (a plugin's or the amp's levels), a plugin's light, Mute, the master, Undo, Record and Stop the take, the tuner, Next (pedal C's job, which never asks twice), picking a song from a setlist (the library's Go: one press, even where it switches rig, the owner's of 3 Dec 2026), Save, Start, Stop (which asks on its own key), dismissing a problem, leaving a setlist, opening the library (looking changes nothing) |
  | Held | adding, removing or moving a plugin; a pedal's assignment; the amp's model, turning it on, adding one; a channel's volume; a plugin's other controls (#280.3); a pedal's blend; adding, loading, removing or moving a channel, or changing its input; a reload; a setlist's edits; switching rig from the rigs; Revert; New rig, Save as, rename and Delete |

  An action not in the table is held. Play holds everything the rack's and
  the stage's lock refuses (`lockRefusal`, which the old screens keep; the
  ops it refuses are `LOCK_OPS`, and a test holds that each has a held row
  of its own in `PLAY_RULE`), and
  also what the rack let through locked: channel volumes, switching rig, a
  plugin's other controls and the rigs' management, so the two rules of
  today's lock (the design review's 4.1) are one. A control Play holds
  **stays where it is, unlit** (faded, `aria-disabled`), its `title` saying
  why ("Held in Play: … Edit to change it."); a press sends nothing, and the
  message line says **"Edit first"** in red, the why in its `title`, for
  fifteen seconds, until Edit is on, or until the screen changes. Undo works
  in Play, and the step it would take back is held as what it takes back
  is: in Play, Undo of a plugin moved is held ("move delay: held in Play,
  since moving a plugin changes the rig's shape. Edit to undo it."; the
  rack's Undo still says "Locked: move delay"), Undo of a dial or a light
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
  not stated as read (the old line's fallback, which the old page keeps). Its light only shows, lit while the limiter is in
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
  (`deskMoreKey`, the "panel" row of the Play rule). The old rack's open
  rows are its own: neither opens the other. `tests/test_ui_desk_panel.py`
  holds it, and walks what the panel does not cover through it opening,
  switching, closing for Play and opening on a plugin that is off, and its
  own head while it is used; the rack's walk adds More pressed in Play and
  the panel opened and closed.
- **The left column: Tuner, Song and Record** (the review's observations
  31, 33, 34 and 35). Three plates, one under another, each a fixed size,
  their figures tabular in boxes of their own; the serif only for names
  (the tuner's note, the song).
  **Tuner**: GET /tuner's answer, read ten times a second whenever a rig
  is up, as the stage reads it (the stage draws it big only while muted;
  that was its drawing, not when it reads): the note big, its octave, the
  cents signed ("−14¢") and a word ("In tune", "Flat", "Sharp"), and a
  needle over −50 to +50 cents with the in-tune box (±3 cents) at its
  centre; green in tune, amber out. Nothing heard, or nothing read yet:
  "—", "No note", greyed, the needle at the centre; a rig with no tuner says
  "No tuner" in the same place. The note's box holds the widest name the
  agent sends whole (D#; a sharp is "#"). Only the needle moves (`deskTuner`).
  **Song**: "3 / 12 · friday-crown", the song now, "Next · electric-delay",
  and **Next**, which makes pedal C's call (POST /rig/setlist/next, the
  agent's `_song_change` "next"), going round from the last song as C does,
  said on the message line as the stage says a song change ("Song 4 ·
  electric-delay"; not an Undo step). One press, in Play and in Edit: C
  never asks twice. Its `title` is "Next song. Pedal C does the same." where
  the pedal board gives C that job. With no setlist the plate keeps its size
  and says "No setlist", and Next is held in place with the reason in its
  `title` (no rig, no setlist playing, the agent not answering); held too
  with no next song, or the setlist unreadable, and while the agent is busy
  (another page's switch, or C's), "Waiting", the line saying it is busy
  (`deskSong`). The old rack's activity zone says a desk Next in its own
  words ("Playing", "song 4").
  **Record**: one key, **Record**, and **Stop** while a take runs (red, lit;
  the take's Stop, never the rig's, its detail in its `title`: "Stop the
  take, NAME. Nothing is lost."), and a well saying the state once ("Ready ·
  take 02", "Recording · take 02"), the take's time, a meter a stem (the
  stage's record bar's, GET /record/levels, standing bars, red at a clip),
  and "5 stems · 11 h left". The key keeps its one word while a take
  starts or stops; the well says "Starting…" or "Stopping…". After a stop
  the agent accepted, the plate is ready at once ("Ready", then "Ready ·
  take 03" once GET /record answers), never "Asking" between
  (`recordStopped`); the stage's record bar shares this. They send what the stage's record bar sends
  (POST /record/start with the agent's name, POST /record/stop), in Play and
  in Edit, as the stage recorded locked; a take is not an Undo step. Where
  nothing can be recorded the well says why in a word or two ("No
  recorder", "Old run", "Not answering", "No rig") and the reason is in the
  `title`s; Record stays in place, held, and a press says it on the message
  line and sends nothing (`deskRecord`).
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
  "channel_volume" and "channel_panel" rows; the stage held the volumes,
  the rack did not). Mute and the master are not held. A fader a MIDI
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
  off. **New rig** opens the New rig screen's own form in the panel, its
  width picker's reasons in its `title` (observation 45). **Save as** takes
  a name in the field beside it. **Revert**: the running rig's saves, a
  key a point, how long ago in a word. Each makes the old page's call
  (`lifecycle`, `deleteRig`, `save`, `revertTo`, the New rig form's).
  **Setlists**: a select of the setlists by name alone, their state in the
  `title` (observation 40); **Leave** and **Delete**; its songs, a row
  each, the name cut and never wrapped, "Now" or "Missing" in a box of its
  own, and **Go**, **Up**, **Down** and **Remove**; **Add**, a rig chosen
  from a select that says where each is already ("clean · songs 2, 10",
  observation 42) at the place chosen; and a new setlist by its name. The
  calls are the old setlist side's (`openSetlistNamed`, `setlistSong`,
  `setlistApply`, `createSetlist`, `deleteSetlist`); the focus follows a
  song moved. Up and Down stand in for the old drag.
  **Plugins**: the old Library's list by kind, searchable, a plugin's
  bundle under its name and "Narrows" or "Mono" beside it, each with
  **Add**, onto the rack's open chain at the place chosen ("After delay",
  the end unless another is chosen), through the drawer's own add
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
  it on the Rigs tab's return. The saves listed are the running rig's,
  whatever the rack's Revert… was left showing. Rows are rebuilt only when what they list changes; a rig's
  channels, a save's age and the song playing are drawn in place, so no
  key is rebuilt under a finger. Stop and Save are the Rig plate's (below).
  Not on the desk yet: Save as's offer to restart
  into the new rig; dragging songs and rigs. `tests/test_ui_desk_library.py`
  holds it, and walks it through Play, a key armed, a name typed, a
  setlist playing and a song played that switches rig.
- **The Rig plate's keys** (the plan's eleventh step; #280.7, observations
  25, 32 and 44). Left of the rig's name, one key, 84x64, that is **Start**
  with no rig up and **Stop** with one; right of it **Save**, 72x64. The
  rig's name still opens the Rigs tab. Both go through the old page's
  calls (`lifecycle`: POST /rig/up `{config_name, rig: true}` and /rig/down;
  `save`: POST /rig/save), and both are live in Play, as Start, Stop and
  Save always were under the lock (`PLAY_RULE`; none is in `LOCK_OPS`).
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
  name and `title`; unlit it still saves, as the old Save does; busy while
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
  `sushi-rig.dismissed`), so the old rack hides it too; **Show hidden**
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
  read" is the old player's failure too: Dismiss takes it off the desk's
  line only, and the Takes tab and the old page still say it. **Takes**: the takes folder (the old
  rack's line) and **Open folder** (POST /takes/open), which works on the
  rig's own machine only: from a phone it stays in its place, off, "Not
  here", its `title` saying why. Then the old player's takes (GET /takes,
  read when the tab opens, with Read again and after a take stops while it
  shows; nothing asks for the takes otherwise; one asked for while a read
  is out is made once that one is in, on the old page too): a take to
  choose, its cover over its stems where it has one ([A take's
  cover](#a-takes-cover)), and each stem in the browser's own audio element with **Save**,
  paused once the tab no longer shows (another tab, the panel closed, the
  screen changed), as the old player stops on close. **Pedals**: the
  old rack's PEDALS: the device and its state, each control with its light
  (lit while heard), what it does on this rig, "Every rig" where its job
  is the machine's, an expression pedal's value; a rig file's line that is
  not used says "Old line" under its row, with **Drop** (POST
  /rig/midi/assign, the old Drop's call; Undo puts the line back). Where
  the machine has no pedals it says "No pedals". Assigning a pedal stays
  the rack's badge, as before. **Help**: the old page's links into the
  guide, eleven keys of a word or two, each `?from=desk`, so the guide's
  "Back to the rig" comes back to the desk (`guide.BACK`). **In Play**
  every tab opens, as looking is live; Dismiss, Show hidden, Open folder
  and the takes are live, as the old page has them (the x was never behind
  the lock; the takes have a `PLAY_RULE` row of their own, "live", and are
  not in `LOCK_OPS`); Drop is held, "Edit first", as the old lock holds
  every pedal edit. None of these asks: Drop is taken back by Undo, and
  the others change nothing on the rig. Not on the desk yet: the old
  pedal result's offer to restart (as Undo's restart is not), and the old
  Broken band's fixes. `tests/test_ui_desk_tabs.py` holds it, and walks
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
  held**, as the old lock holds them (the "blend" row; "pedal" in
  `LOCK_OPS`): in place, faded, `aria-disabled`, a press or a key saying
  "Edit first" and sending nothing. A blend made from another page shows
  once the page reads the rig's MIDI again (a run changed, or a reload),
  as on the old page. **Reload** (#142's, the old activity zone's, the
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
  "reload" row, as the old lock refuses it). **The visualiser's settings**
  are a Visualiser section in Help, after the guide's keys (seven tabs and
  Close fill the head's row, so an eighth would cut a label): a
  **Visualiser** switch, **Idle time** in seconds (3 to 600; a value out
  of range is put back to the one kept), **Show now**, and the **Input**,
  **Channel** and **Look** pickers, with screensaver.js's note in a well
  under them (`deskVisualiser`). Each label is a word or two, the old foot
  line's sentence in its `title`. They are the foot line's own settings
  (`sushi-rig.visualiser`, in this browser), set through screensaver.js
  (its `sushi-rig:visualiser-set` event) and drawn from what it says
  (`sushi-rig:visualiser`), so a change on the desk shows on the old page
  and back. The inputs are named once the browser has listened; focusing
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
in, nothing reflows. Two places their metrics moved are set to hold: the
record head's Help link takes 20 px of the row (Newsreader's line at 22 px is
22), and on a wide screen LOAD and XRUNS hold a reading's width from the start
(164 px), since at 1200 px the header otherwise rewrapped, moving Stage, Help
and Lock, as the first reading came in. A browser test with every request to anywhere but the
agent refused shows each kind of text drawn in its font (`test_ui_install.py`,
by what Chromium reports it drew with).

**The stage installs to a phone's home screen (#139).**
`ui/static/manifest.webmanifest`: `display: standalone`, opening on the stage
(`start_url: /#stage`), in the page's ground colour (`theme_color` and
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

**Help**, in the rack's header and at the end of the stage's nav, opens the
user guides of [docs/guide/](../guide/README.md), which the agent serves
itself at `/help/` (`sushi_rig/guide.py`, #167): no network is needed, so they
open at a venue and from a phone. A feature with a guide of its own has a
quiet link to it: the record bar, takes, Save, a strip's Load…, the rigs,
the amp card and the New rig screen (`HELP` in `rig.js`). Each is a full
44 px to tap, and none changes the stage's layout: the record bar's sits in
its head without making it taller, and the lock note has none (the stage's
Help opens Playing live, which covers the lock).
Each page has **Back to the rig** at the top, kept there while reading, which
returns to the screen the guide was opened from (`?from=`). The Markdown is
rendered by a small renderer of the project's own, for what the guide uses;
a link out of `docs/guide/` (into the reference) is shown as the file's
path, since only the guide is served.

The guide is read from the checkout the agent was installed from with
`pip install -e` ([environment](environment.md)), as the rig runs it. An agent
installed any other way has no guide: the Help links stay, and each opens a
page saying so and where it looked (`guide.py` says why they are not hidden).

## The visualiser

A screensaver for the laptop (#176): after a spell with no pointer, touch or
key on the page (10 s unless set otherwise), a visualisation fills
the window and moves with the guitar. Any input puts the page back at once,
and that input reaches nothing under it. Its settings are a line at the foot
of the page, kept in this browser (`sushi-rig.visualiser` in localStorage):
on or off, the idle time (3 to 600 s), the input and its channel, **Show
now**, and the **Look** (below). The line says why it will not start when it will not, and what it
heard last.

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
  its own lease, and "Sushi rig output" chosen on the line by hand holds one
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
`/rig/load` (`top.CHILD_NODES`), so its load is in LOAD and its xruns in
XRUNS; once it is stopped they are not there to count. And while the visualiser listens, the page watches the XRUNS
count (pw-top's, as the tile reads it, sent to `screensaver.js` as a
"sushi-rig:xruns" event after each sample, about every 2 s): if it rises, the
capture and the visualiser stop and the line says why ("Stopped: the rig
glitched while the visualiser was listening"), and it stays off until the
page is reloaded or **Visualiser** is ticked again. Any rise counts, whatever
caused it: the tap's own included. The trip lets the tap go at once (above),
and the line says so. Which input: one chosen on the line; otherwise **Sushi
rig output**, by the label the tap's answer gives (so a 409 from
`/machine/roles` loses nothing), both channels (said on the
line as "the rig's output: the master, after its limiter"); otherwise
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
`screensaver.js` (the timer and the line) and not the drawing;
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

**When it cannot run.** If butterchurn cannot be made (no WebGL on its
canvas, say), its AudioContext is closed and it is not tried again until the
page is reloaded or **Visualiser** is ticked again; the line says why. If the
browser takes the WebGL context away (`webglcontextlost`), it stops, says so,
and starts afresh on a new canvas next time; a second loss leaves it off
until a reload. A stop that comes while the context is still resuming wins:
nothing is drawn after it.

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
the settings line offers them before the drawing is loaded. Nine are
butterchurn presets (`visualiser-presets.js`): Embers, Tide and Bloom, and
six stark ones, each black and white or one colour (Tunnel, Shutter, Smoke,
Mirror, Storm, Eclipse). Some of the six use butterchurn's `warp` or `comp`
GLSL body, kept short. Four are equaliser looks drawn by the page itself on a
2D canvas beside butterchurn's (`visualiser-eq.js`): Bars, Curve, Aurora and
Mono bars. One session (`visualiser.js`) owns both canvases, the capture and
the timing, so `screensaver.js` starts, stops, resizes and loses it the same
way whichever kind is showing. A lost context on either canvas (`webglcontextlost`,
or the 2D canvas's `contextlost`) disposes of the whole session, as before.

The **Look** choice on the settings line is kept with the other settings:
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
- **The frame itself.** butterchurn's canvas is WebGL without
  `preserveDrawingBuffer`, so once a frame is on the screen its buffer
  reads as blank. The session's `snapshot` renders a frame and copies it
  in the same task; an equaliser look's 2D canvas keeps its frame and is
  copied as it is. The frame kept as the visualiser goes is one more such
  copy, made as it closes or its tab is hidden.
- **Sent and kept.** The page sends it as a PNG to `POST
  /record/cover?take=NAME`, once a take, and nothing waits for it or says
  it. Once a take is by its name and when it began (GET /record's
  `started_at`), so a retake under the same name on a page left open is
  sent one too. The agent writes it into the folder of the take it last stopped,
  checked as a PNG, at most 2 MiB and 1024 a side, atomically, and only
  once: with several pages open, the first written is kept and the others
  are refused (`409 cover_exists`). No page open, or none with the
  visualiser on during the take: no cover, and nothing fails.
- **Shown.** The Record plate's well takes the last take's cover as its
  ground, under a shade, from the take's stop until the next take starts
  (GET /record's `last_take`): nothing in the well moves for it, and its
  title names it. In Takes, the chosen take's cover is shown over its stems
  where it has one (GET /takes's `cover`). Each is at an address that
  says which cover it is (`?v=`, the agent's `cover_v`), so after a retake
  under the same name the page shows the new cover, not the one it had.

Tested in Chromium with no GPU (SwiftShader passed off as one, as the
visualiser's own tests do), a chord for the guitar, against the stand-in
rig's recorder; not on the rig, a real GPU or a phone, and nobody has looked
at a cover to say it is a good one.

## Not built yet

Not done yet, and said on screen where it shows: the sound (nothing measures
it, so an up rig reads "sound not measured" and is never green, #49);
the lock is the page's own, since the agent has no performance lock yet (#29);
"unsaved" counts only changes made through the agent since the rig came up or
was last saved through it, so a change by a MIDI mapping Sushi serves, or a
`sushi-rig save` since, is not reflected. Of the
canvas's Save, the commit (with its message), "throw all away" and the rig
file shown on screen are not built; of its history, Revert is the whole of
it, by the player's choice (2026-11-06). Of its Record, the meters show only
while a take runs, not before one, since only the recorder's take measures
(a meter before a take would be a new client in the audio graph); and a
take's "offset carried" is not measured (#57). Of its Broken, the measured
checks and "Play on without the amp" (above). Pedals from the canvas is not built
(the rack's **PEDALS** section, #192, is the assignments and their lights, not that frame).
Of its Library, the drawer (above) is the whole: there is no screen of its own,
no drag and drop into a chain (#32), and a plugin's profile groups, which
`/library` gives, are not shown in it.

## What has run on the real rig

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
(MANIFEST, 2026-11-02): the stage screen is tested at a phone's width in
Chromium.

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
The guides' screenshots predate the fonts.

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
seen. Nor has the drawer been opened on a phone or the rig's touch screen.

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
file (which is also what the New rig screen and the rack's channel edits
write into), `--record` to give
that checkout a recorder, whose takes are real folders made by a stand-in engine,
`--pedals` to give that checkout the FBV in its machine file and the agent's real
MIDI listener on a fake port, for the rack's pedal badges and **PEDALS**).
`/ui/` and `/ui` redirect to the page. The page and its files are served
with `Cache-Control: no-cache`, so a browser asks again on every load (an
unchanged file is a 304 against its ETag): without it, a browser kept the
app.js it had before the agent was updated and ran it against the new one.

The user guides' screenshots (`docs/guide/img/`) are taken from that same fake:
`cd tool && PYTHONPATH=src:tests python tests/guide_shots.py` writes them all
afresh, at twice the screen's density. Run it after the page changes, and read
the guide beside each picture: the guides name every control in words, taken
from `app.js` and `rig.js`.
