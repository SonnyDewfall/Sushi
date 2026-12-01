# Web UI proposal, 1 Dec 2026

For the owner to approve, change or reject. Nothing has been built. Nothing in
the repository was changed except this file and seven extra screenshots in
`shots-extra/`. Made against master at `770019b`.

Screenshots named `laptop-…` and `phone-…` are in `shots/`. Those named
`extra-…` are mine, in `shots-extra/`, taken the same way over the same fake
rig.

---

## 1. The approach

Three things are wrong with the page today, in this order:

1. **The plugin row has no fixed shape.** Its height, the place of its light
   and the reach of its name all depend on what is in it. This is #280, and it
   is the root of most of the phone problems too.
2. **Status loses the fight for space.** On a 1280 px laptop the LOAD and XRUNS
   tiles are 24 px wide and show no value (`laptop-header-tuner.png`).
3. **The page says too much and repeats itself**, against the 1–2 word rule,
   and puts the detail in `title`, which a phone cannot read.

The proposal fixes them in that order, as fifteen small pull requests. The
first seven are #280, whole. No framework, no build step, no restructure:
every change is in the three plain files, with the decisions in `rig.js`.

### The plugin row

Every row is one line of one height, on or off, whatever its name:

```
laptop
┌────────────────────────────────────────────────────────────────────────┐
│ ▲  ▌ overdrive          ◔ 0.62    ◔ 480     ◔ −3.0     (×)  (⌁)  (●) │
│ ▼  ▌ GxTubeScreamer       Drive     Tone      Level                    │
└────────────────────────────────────────────────────────────────────────┘
  move  name, cut with …   dials that fit on one line   remove pedal light
        full name in title                              fixed, same place
                                                        on every row

phone
┌──────────────────────────────────────┐
│ ▲▼ ▌ board_x42_compo…   (×) (⌁) (●) │
└──────────────────────────────────────┘
```

- The three round buttons on the right are the same size and the same family.
  The light is always the last one, so lights line up down the page.
- The name takes the space left over and is cut with an ellipsis.
- A dial has its value and its name beside it, as tall as the dial and centred
  on it, in one typeface whether the row is open or closed.
- Opening a row puts all its controls under that line. The line itself does
  not change. A row opens the same way whether the plugin is on or off.
- Switching a plugin off dims its row. It no longer shrinks it. Today a bypass
  from a pedal moves everything below it by 127 px
  (`extra-laptop-after-bypass.png`); with fixed rows nothing moves.

### The header

```
┌──────────────────────────────────────────────────────────────────────────┐
│ electric_board ● Up 12 min  LOAD 26%  XRUNS 0  AMP none │ MASTER ▬▬▬●    │
│                                                         │ Mute  Locked … │
└──────────────────────────────────────────────────────────────────────────┘
```

- The three tiles never shrink below their value. When room runs out, the
  tuner pill gives way first: it drops to the strip under the header, as it
  already does below 1240 px (`style.css:1229`).
- The lock says **Locked**, **Unlock?** (while it waits for the second tap)
  and **Unlocked**. Today it says "Tap again to unlock" and "Lock off ·
  editing" (`app.js:1267`).
- The rig's name has a `title` when it is cut.

### The phone

- **Nothing scrolls sideways.** A name is cut, never the page. A browser test
  holds the rack to this, as one already holds the stage, and the fake rig
  keeps a long-named plugin so the test can fail.
- **The rack's targets reach 44 px.** A channel strip's five small buttons
  (Change input, ↑, ↓, Load…, Remove) go behind one **More** button. That also
  takes Remove away from the fader.
- **A notice's detail can be read by tapping it.** Today it is hover only.

The stage's order and a wider stage for the laptop are left as questions
(section 7), because they are design choices, not fixes.

### The order of work

#280 first. Inside #280, the row's shape comes first because points 3, 4, 5
and 6 all sit on it. PR 7 (Stop) stands alone and can be taken at any time.

| PR | What | Closes |
|---|---|---|
| 1 | Row shape: one height, light fixed at the right, name cut | #280.1, #280.5 (rack), part of #280.3 |
| 2 | Names never push the page sideways | #280.5 (stage, phone, "Add after…") |
| 3 | Open and close, on or off; held by the lock | #280.3 |
| 4 | Remove on every row, on or off | #280.4 |
| 5 | Dials: value and name beside the dial | #280.6 |
| 6 | Pedal button in the light's family | #280.2 |
| 7 | Stop confirms on the Stop button | #280.7 |
| 8 | Header: tiles never crushed, lock words | status |
| 9 | Words: every label to 1–2 words | label rule |
| 10 | Rack on a phone: 44 px, More menu | phone |
| 11 | Locked looks locked | lock |
| 12 | A notice's detail on a tap | phone |
| 13 | Starting: one tap | starting |
| 14 | Small consistency fixes | contrast, glyphs |
| 15 | Visualiser settings behind one button | label rule |

Each is detailed in section 3.

---

## 2. #280, point by point

All seven are covered as written. I think none of them is wrong. Two have a
consequence the owner should decide on; they are flagged here and asked in
section 7.

| Point | Today | Proposed | PR |
|---|---|---|---|
| **1. Light on the right, fixed** | `.unit` wraps (`style.css:319`). At 1280 px with pedals on the rig the light falls to the bottom-left of every on row (`laptop-rack-unlocked-full.png`). At 1024 px it happens to fit (`extra-rack-1024.png`), so it depends on the window. | The row becomes a grid with fixed columns. The light is the last column on every row. | 1 |
| **2. Pedal icon in the same family** | A dashed 1 px circle with a ramp glyph; assigned, it becomes a pill with text and grows from 44 to about 74 px, which moves the light (`style.css:929`, `app.js:5854`). | A round 44 px button with the light's border and stroke weight. Assigned, it fills with the accent colour and carries the pedal's letter as a small corner mark, so its width never changes. **Screenshots go to the owner before merging**, as #280 asks. | 6 |
| **3. Fixed length; expand on or off; locked** | Closed rows are 46, 173 or 237 px. Off rows shrink by themselves (`rig.js:946`). Opening works while locked (`app.js:2982`, `laptop-rack-locked-expanded.png`). | One height. The name opens and closes the row whether on or off. While locked the name does nothing and says why in its `title`. **Consequence:** see question 2. | 1, 3 |
| **4. Remove while on, always visible** | Remove is a text button at the foot of an open row only (`app.js:3059`). Locked it reads "Remove (locked)" (`app.js:3080`). | A round × button on every row, open or closed, on or off. Locked, it is dimmed and refuses, with the reason in `title`. Still one Undo step. **Consequence:** see question 3. | 4 |
| **5. Long names don't clip** | The name is a fixed 190 px column that does not cut (`style.css:338`). It runs over the knobs, which then take its click (`laptop-rack-long-name.png`). On a phone it runs off the screen. The stage card has the same fault (`style.css:443`, `phone-stage-unlocked-full.png`). | Ellipsis and `title` on the rack row, the stage card, the tab and the "Add after…" button. | 1, 2 |
| **6. Parameters line up with the dial** | Closed: value at the dial's top, name under it, sans. Open: beside a bigger dial, serif (`style.css:200`–`206`). | One layout at both sizes: value over name, the pair as tall as the dial and centred on it, one typeface. | 5 |
| **7. Stop confirms on the button** | "Stop? Yes No" appears top-left in the activity bar; Stop is top-right in the rig box and greys out (`app.js:2056`, `laptop-rack-stop-confirm-top.png`). It times out after 8 s (`app.js:45`). | First press: the button turns red and says **Stop?**. Second press stops. After 8 s it goes back to **Stop**. The same on the stage, where the button drops the rig's name from its label ("Stop electric_board", `rig.js:1785`) and keeps it in `title`. The lock button already works this way, so the pattern is the page's own. | 7 |

---

## 3. The pull requests

Tests are added or rewritten, never skipped or weakened. Where a test holds
behaviour that #280 changes on purpose (the off row shrinking), it is replaced
by a test of the new behaviour, and the PR says so in its description.

**PR 1. Row shape.**
- Changes: `.unit` becomes a grid: move, swatch, name, dials, remove slot,
  pedal, light. One fixed height. Name cut with ellipsis and `title`. Off rows
  dim and keep their height.
- Closes: #280.1, #280.5 on the rack, the height half of #280.3.
  Observations 1, 2, 3, 47. New finding N1.
- Files: `style.css` (`.unit` block, 319–346), `app.js` (`unitParts`, 3015;
  `rowSeen`, 2993), `rig.js` (`unitRow`, 946).
- Tests: new in `test_ui.py`: every row has the same height; every light has
  the same left edge; a bypass moves no other row; the long name does not
  overlap a dial. The #135 tests of the slim row are replaced.
- Risk: medium. It touches the most-used part of the rack. On the rig: turn a
  dial while a pedal bypasses another row, and see the dial keep the hand.

**PR 2. Names never push the page sideways.**
- Changes: ellipsis and `title` on the stage card's name and values
  (`style.css:443`–`446`). "Add after overdrive…" becomes **Add** with the
  place in `title` (`rig.js:1035`). The fake rig keeps a long-named plugin.
- Closes: the rest of #280.5. Observations 4, 5, 28, 29, 48, 51. N12.
- Files: `style.css`, `rig.js`, `app.js` (`card`, 5570), `tests/ui_fake.py`.
- Tests: `test_ui_stage.py` and `test_ui_phone.py` assert no sideways scroll
  with the long name present, on the stage and on the rack.
- Risk: low.

**PR 3. Open and close, on or off; held by the lock.**
- Changes: one rule for the name's button in `rig.js` (`unitTapped`, 954;
  `bypassSeen`, 965). Locked, it does nothing.
- Closes: #280.3. Observation 6.
- Files: `rig.js`, `app.js` (`tapUnit`, 2982).
- Tests: `rig.js` unit tests for the new rule; a browser test that a locked
  tap opens nothing and an open row stays open when the lock goes on.
- Risk: low in code. The design question is 2 in section 7.

**PR 4. Remove on every row.**
- Changes: the × button in the row's fixed columns. "Remove (locked)" goes;
  the lock's reason stays in `title`.
- Closes: #280.4. Observations 7, 8.
- Files: `app.js` (`removeParts`, 3059; `drawRemove`, 3074), `style.css`.
- Tests: remove from a closed row, from an on row, refused while locked, one
  Undo puts it back with its settings.
- Risk: medium. A remove is now one tap away at all times while unlocked. On
  the rig: remove a plugin that is on, mid-note, and listen for a click.

**PR 5. Dials.**
- Changes: one text block beside the dial at both sizes; one typeface.
- Closes: #280.6. Observations 10, 11.
- Files: `style.css` (195–206), `app.js` (`knob`, 1127).
- Tests: the text block's centre is the dial's centre, to a pixel, closed and
  open. The "nothing moves as values change" test still passes.
- Risk: low.

**PR 6. Pedal button.**
- Changes: as in section 2. The plugin's pedal panel opens inside the open
  row, where a channel's already opens inside its strip.
- Closes: #280.2. Observations 9, 17.
- Files: `style.css` (929–935), `app.js` (5854–5890).
- Tests: the button is 44×44 assigned or not; the light does not move when a
  pedal is assigned.
- Risk: low. **Screenshots to the owner before merging.**

**PR 7. Stop confirms on the button.**
- Changes: as in section 2, on the rack's rig box and the stage.
- Closes: #280.7. Observations 25, 32, 33.
- Files: `app.js` (`rigsRegion`, 2047), `rig.js` (1785), `style.css`.
- Tests: `test_ui_rig_box.py` and `test_ui_stage.py`: one press stops
  nothing; two stop; 8 s puts the label back; no ask appears in the bar.
- Risk: low. On the rig: nothing.

**PR 8. Header.**
- Changes: tiles `flex: none`; the tuner pill gives way first; lock words;
  `title` on a cut rig name; the phone rack's lock keeps its word.
- Closes: observations 19, 20, 21, 22, 49. N4.
- Files: `style.css` (976–998, 1209–1229), `app.js` (`lockButton`, 1266).
- Tests: at 768, 1024 and 1280 px each tile shows its whole value.
- Risk: low.

**PR 9. Words.**
- Changes, text only: "Choose a rig to start" → **Start**. "Back to the
  rack" → **Rack**. "Recording is off" + "this run has no recorder" → **No
  recorder**. "No rig" said once, not three times. The New rig screen's
  100-word stereo paragraph → **Mono only**, the rest in `title`. Revert's
  "Commit edc1e72" → the date and time, the hash in `title`. "sound not
  measured" leaves the stage's status line and stays in `title`.
- Closes: observations 23, 35, 40, 43, 44 (label), 45. N7, N10.
- Files: `app.js`, `rig.js`. The guides that quote these labels.
- Tests: the tests that match these strings change with them; `test_guide.py`
  holds the guides to the page.
- Risk: low.

**PR 10. Rack on a phone.**
- Changes: move steps, Add, tabs and setlist buttons to 44 px. A strip's five
  actions behind **More**. One button height for each kind of button.
- Closes: observations 15, 39, 41, 46, 50. N6.
- Files: `style.css`, `app.js` (the strip).
- Tests: a 44 px test for the rack at 390 px, like the stage's
  (`test_ui_stage.py:606`).
- Risk: medium: the strip changes on the laptop too.

**PR 11. Locked looks locked.**
- Changes: while locked, every control the lock refuses is dimmed and carries
  the small lock mark the stage's master already has. A locked tap no longer
  raises a question.
- Closes: N2, N3. Observation 36.
- Files: `app.js`, `rig.js` (`lockRefusal`, 2378), `style.css`.
- Tests: locked, no structural control raises an ask; each has
  `aria-disabled` and a `title`.
- Risk: low.

**PR 12. A notice's detail on a tap.**
- Changes: tapping a notice opens its detail in the list the **+n** chip
  already opens.
- Closes: observations 26, 42. N5.
- Files: `app.js` (the activity bar), `style.css`.
- Tests: `test_ui_activity.py`: a tap shows the whole reason at 390 px.
- Risk: low.

**PR 13. Starting.**
- Changes: with no rig up, the rig that ran last is already chosen, so
  **Start** is live and one tap starts it.
- Closes: observation 44 in full. N8.
- Files: `rig.js` (`rigPicker`, 1764), `app.js`.
- Tests: with no rig up, Start is enabled and names the last rig in `title`.
- Risk: low. On the rig: start after a reboot.
- Note: where the last rig is remembered (the agent or the browser) is to be
  settled when this PR is planned. I have not checked what the agent reports.

**PR 14. Small consistency fixes.**
- Changes: move arrows in one family; × for a setlist's song becomes the
  row's remove button; pedal panel labels in the page's upper-case style;
  Record and Stop in the sans face; bypassed text to 4.5:1; a missing song
  does not wrap; cuff values shown on touch; the "Muted" line leaves the
  activity bar.
- Closes: observations 12, 13, 14, 16, 18, 24, 30, 31, 34, 38.
- Files: `style.css`, `app.js`.
- Tests: contrast and height asserts where a number is promised.
- Risk: low.

**PR 15. Visualiser settings.**
- Changes: one **Visualiser** button opens the settings; the sentence across
  six controls goes.
- Closes: observation 27.
- Files: `screensaver.js`, `style.css` (911–920).
- Tests: `test_ui_visualiser.py`.
- Risk: low.

---

## 4. Verdict on the 51 observations

I checked each against the shots and the code. I agree with 47, part-disagree
with 3 and disagree with 1. Four matter more than REVIEW.md ranks them.

**Matter more than ranked**

- **2 (rows have no fixed height).** It is not only untidy. A pedal's bypass
  moves every row below it: 127 px in my measurement. The page's first rule
  is that nothing moves as values change.
- **19 (tiles crushed).** This is the status the owner cares about, and it is
  not the tuner's fault alone: at 768 and 1024 px, with no tuner in the
  header, the tiles are still 24 px wide (`extra-rack-1024.png`).
- **26 (notice text cut).** It is one case of a general fault: the label rule
  sends detail to `title`, and a phone cannot read a `title`. Observations 29
  and 42 are the same fault.
- **28 (phone stage scrolls sideways).** This breaks ground rule 2 on the one
  screen built for a phone. The stage's tests did not catch it because the
  fake rig has no long name.

**Part-disagree**

- **14 (remove words differ).** "Remove" (from a rig) and "Delete" (a file)
  are different acts and should keep different words. "Leave" is not a remove
  at all. Only the setlist's × should change.
- **24 (Muted said four times).** Muted is the one state that must be
  unmissable, and the owner asked for that. Keep the band and the header
  button. Drop only the line in the activity bar.
- **51 (rig dropdown cuts the name).** A cut name in a dropdown that opens to
  the full name is fine. Add a `title` and leave it.

**Disagree**

- **37 (muted tuner pushes channels down).** This is the design working: you
  mute to tune. Leave it.

**Agree, as ranked:** 1, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 15, 16, 17, 18,
20, 21, 22, 23, 25, 27, 29, 30, 31, 32, 33, 34, 35, 36, 38, 39, 40, 41, 42,
43, 44, 45, 46, 47, 48, 49, 50. One note on 1: the wrap depends on window
width as well as on pedals.

---

## 5. New findings

- **N1. A bypass moves the page.** See 2 above. Fixed by PR 1.
- **N2. Locked controls look live.** Locked, Change input, Load…, Remove and
  every Add look exactly as they do unlocked (`laptop-rack-locked.png`). Only
  the move steps show a lock. Fixed by PR 11.
- **N3. Locked, the page still asks.** Tap a channel's Remove while locked and
  "Remove? Yes No" appears, beside a note that says Locked
  (`extra-laptop-locked-remove-channel.png`). The ask stayed in the bar after
  unlocking and through two other actions, for the ten seconds I watched
  (`extra-laptop-takes.png`, `extra-laptop-revert.png`). Stop's ask times
  out; this one did not.
- **N4. Tiles crushed without the tuner.** See 19 above.
- **N5. `title` is unreadable on a phone.** See 26 above.
- **N6. Remove sits beside the fader** in every channel strip, and Delete
  beside every rig's name. PR 10's More button moves the first. The second is
  left alone: Delete is dimmed for the running rig already.
- **N7. No rig is the starting screen, and it is the weakest.** Three
  messages, a dimmed Start, and nothing chosen. See N8.
- **N8. Starting takes two steps where one would do.** Pick a rig, then Start.
- **N9. Removing a channel asks; removing a plugin does not.** One uses a
  question, the other Undo. See question 5.
- **N10. Git and file words reach the player.** Revert shows "Commit edc1e72"
  (`extra-laptop-revert.png`). TAKES shows a full path, and both **Open
  folder** and **Takes**. The foot shows "Agent on 127.0.0.1:8029".
- **N11. The activity bar is empty most of the time**, 56 px holding only
  Undo, and when the page scrolls it is a blank band over the rows
  (`laptop-rack-plugins-expanded-full.png`). Not in this round: the owner
  asked for the three zones in #245. Noted in case it grates.
- **N12. The tests' fake rig is too tidy.** No long name, so two layout faults
  passed every test. PR 2 fixes it.
- **N13. The stage on a laptop is a phone's column**, 520 px wide in a 1280 px
  window, with a phone's tab bar (`style.css:406`,
  `laptop-stage-locked.png`). See question 6.

### What the known gaps could hide

- **A real touch screen: check on the rig.** A dial takes the thumb's drag
  (`touch-action: none`, `style.css:196`). On the phone rack the dials fill
  the width, so scrolling past an open row may catch a dial and change a
  value. This is the gap most worth an hour with a real phone.
- **iPhone Safari: check before a phone is used on stage.** The page uses
  `100vh` and has no allowance for the home bar (`style.css:63`, `451`). The
  stage's tab bar may sit under it.
- **The amp card: looked at, sound.** I ran the fake with its amp
  (`extra-laptop-amp.png`, `extra-phone-amp.png`). It fits both widths.
  "Input Lvl", "Output Lvl" and "Quality" get PR 9's word pass. What a model
  change sounds like needs the rig.
- **Contrast from pixels: low risk**, with one exception: the tuner's in-tune
  band is a dark green on near-black and hard to see in the shots. Worth a
  look under stage light.
- **The visualiser: check on the rig.** It takes the whole screen after ten
  seconds without a touch. I did not test whether Muted or a problem still
  shows through it. If not, it hides the status the owner cares most about.
- **Takes and Revert: looked at**, minor wording only (N10). **Help: not
  looked at.**

---

## 6. The 29 issues

**In this round**

| # | What of it |
|---|---|
| 280 | All of it. PRs 1–7. |
| 224 | Part 5, the docs. Write them after PR 7, so they describe the new rows. |
| 222 | Only the cuff's value on touch (PR 14). The rest waits. |
| 138 | Only the lock's words (PR 8). The agent holding the lock waits. |

**Done, or no longer apply: close them**

| # | Why |
|---|---|
| 25 | Done by the pedal panels (#192). |
| 8 | Done by profiles (#28). |
| 32 | Add, remove and move are built. If drag and drop is still wanted, it deserves an issue of its own. |

**Wait**

| # | Why wait |
|---|---|
| 232 | Retro skins. Skin the page after its shape settles; fixed rows make a skin far easier. |
| 141 | Pan and mute per channel. PR 10 leaves room in the strip for them. |
| 136 | Needs the agent to report the finding first. The page side is then small. |
| 221 | Parked by the owner. |
| 34, 33, 28 | Partly built; each remaining part is a feature, not a fix. |
| 154 | Needs an MVerb profile, which is profile work, not page work. |
| 178, 137, 128 | Agent work first. |
| 231, 230, 229, 228, 227, 226, 225 | New features. None is blocked by this round, and none should go in before the rows are fixed. |
| 205 | Tests only. Worth doing before more pedal work, but not part of this. |
| 37, 36, 35 | Large and separate. |

---

## 7. Questions only the owner can answer

1. **Does a closed row show any dials?**
   Recommend: yes on a laptop, as many as fit on the one line; none on a
   phone. The alternative, a bare list of names, is calmer but makes every
   tweak two taps.

2. **Locked, a closed row cannot be opened (#280.3). So its other dials
   cannot be reached, though the lock is meant to leave knobs working.**
   Recommend: build it as written, and keep open rows open when the lock goes
   on. Then you open what you want to reach, lock, and play.

3. **Where does Remove sit on the row (#280.4)?**
   Recommend: first of the three round buttons, with a gap before the pedal
   and the light, so the light keeps the far right and a thumb aiming for it
   cannot land on Remove. One tap, no question, one Undo, as now.

4. **Should a row still shrink by itself when its plugin is switched off?**
   Recommend: no. "Fixed length" and "nothing moves" both say a row keeps its
   size until you change it.

5. **Should removing a channel ask, when removing a plugin does not?**
   Recommend: one rule. If Undo can put a channel back whole, drop the
   question. If it cannot, keep the question and move it onto the Remove
   button, as #280.7 does for Stop.

6. **You play from the laptop. Should the stage use the laptop's width?**
   Recommend: yes, after this round: status, song and tuner large on the
   left, the plugins' lights on the right, readable from playing distance. It
   is a bigger change than any PR above, so it should be its own proposal
   with a sketch.

7. **"Add after overdrive…" between every row, or one "Add"?**
   Recommend: keep a button between rows, since place matters in a chain, but
   label it **Add** with the place in `title` (PR 2).

8. **The lock's words: Locked, Unlock?, Unlocked?**
   Recommend: yes.

9. **Is a real phone in scope now?**
   Recommend: fix what breaks ground rule 2 now (PRs 2 and 10). Leave the
   hour with a real iPhone until a phone goes back on stage.
