# Design system, look and feel, and experience: review, 1 Dec 2026

A companion to `PROPOSAL.md`. That document fixes faults one at a time. This
one asks the wider question: is the page simple, intuitive and easy to use,
and what would make it so? Nothing has been built or changed. Made against
master at `770019b`, from the same screenshots and the code.

---

## 1. The verdict

**The look is good. The system under it has drifted. The experience asks the
player to hold too many rules.**

- **Look and feel: keep it.** Dark, calm, amber on near-black, serif names,
  mono numbers. It reads as an instrument, not an admin page. Nothing here
  needs a restyle.
- **Design system: there is half of one.** Colours are named and reused.
  Sizes, button shapes, type sizes and states are not: each feature brought
  its own. That is why the same job looks different in different places.
- **Experience: the parts are sound, the whole is not simple.** The player
  has to learn two screens, a lock that means different things on each, and
  four different ways the page asks "are you sure?".

Three changes would do most of the work:

1. **Two modes, not two screens and a lock.** Play and Edit. (Section 4. A
   big decision, with a smaller alternative beside it.)
2. **One rule for "are you sure?".** (Section 4.)
3. **A small written set of sizes, button kinds and colour meanings**, used
   everywhere. (Section 3.)

---

## 2. What the system is today, in numbers

Counted from `style.css` with comments removed.

| Thing | Today | What a simple system has |
|---|---|---|
| Colours | 24 named (`style.css:23`–`57`), plus 20 more written in by hand, 36 times | Named only |
| Type sizes | About 20 different sizes; 13 px, 12 px and 14 px do most of the work | 5 or 6 |
| Typefaces | 3, with no stated rule for which goes where | 3, each with one job |
| Button styles | About 40 separate classes | 3 kinds |
| Button heights | 10: from 28 to 64 px | 1 (44 px), plus one large for the stage |
| Corner sizes | 14, from 2 to 24 px | 2: boxes, and round |
| "Disabled" looks | 6 different fades: .25, .35, .45, .5, .6 and none | 1 |
| Spacing steps | 2, 3, 4, 6, 8, 10, 12, 14, 18, 20 px | 4: 4, 8, 12, 16 |

None of this is visible as a single fault. It shows as a general unevenness:
buttons that don't line up, text that is nearly but not quite the same size.

### What is already right

- **Colour is named and mostly used by name** (617 uses by name against 36 by
  hand). The hard half of a system is done.
- **Section headings are consistent**: CHANNELS, PEDALS, RIGS, TAKES, AMP all
  look the same.
- **Mono for every number.** Values never jitter as they change.
- **The stage holds 44 px for every target**, and a test keeps it there.
- **Answers arrive in one place**, the bar under the header.

---

## 3. A design system small enough to remember

All of it fits in `style.css` as named values. No framework, no build step.

### Type: three faces, one job each

| Face | Its one job | Today it also does |
|---|---|---|
| Serif (Newsreader) | The names of things: a rig, a channel, a plugin, a song | Record and Stop buttons, tabs, open-row dial labels, one dropdown |
| Sans (Instrument Sans) | Everything you press or read | |
| Mono (Geist Mono) | Numbers | Input names, tags, paths |

Five sizes: 12 (small print), 14 (body and buttons), 16 (emphasis), 20
(names), 28 (the rig's name). The tuner and MUTED keep their own large sizes.

### Buttons: three kinds, one height

| Kind | Looks like | Used for |
|---|---|---|
| **Main** | Filled amber | The one thing you most likely want here: Save, Start, Play. At most one in view per area. |
| **Plain** | Bordered | Everything else with a word on it. |
| **Round** | 44 px circle with an icon | On/off, pedal, remove, move, undo, close. |

All 44 px high. The stage may use one larger size for Record. A button that
destroys something has red text; nothing else about it changes.

### Every control has the same five states

Rest, pressed or focused, on, unavailable, and locked. Unavailable is one
fade. Locked is that fade plus the small lock mark the stage's master already
shows. Today a locked control on the rack looks exactly like a live one
(`laptop-rack-locked.png`).

### Colour: one meaning each

This is the one place the look itself misleads.

| Colour | Means today | Should mean |
|---|---|---|
| **Amber** | On. Selected. The main button. Locked. A fader's fill. The tuner's note. *And* "the rig is up" | On, selected, yours to press |
| **Green** | Reserved for "sound measured", which nothing measures yet (#49). So no rig is ever green | The rig is up and nothing is wrong |
| **Red, three of them** | Refused (salmon), recording (red), muted (another red) | Two: **red** for stopped, muted, recording; **salmon** for a message that refused |

Because amber means both "on" and "up", a healthy rig's status dot looks like
a warning for its whole life. See question 1.

### Shape and space

Two corner sizes: 10 px for boxes, fully round for icon buttons. Four
spacing steps: 4, 8, 12, 16 px.

---

## 4. The experience

### 4.1 Two modes, not two screens and a lock

Today there are two screens (rack, stage) and a lock (on, off). That makes
four states, and the lock's rule differs between screens:

| | Rack | Stage |
|---|---|---|
| Locked: volumes | **Move** | **Held** |
| Locked: switch rig | **Allowed** | **Held** |
| Locked: add, remove, move | Held | (not offered) |

The code says so itself: "The rack's volumes and picker are not behind the
lock" (`rig.js:2386`–`2389`). So "Locked" cannot be explained in one
sentence, and ground rule 3 ("faders still work") is true on one screen and
false on the other.

A player needs two states, not four:

- **Play.** Big status, the song, the tuner, each plugin's light, Mute.
  Nothing structural is on screen at all, so nothing needs refusing.
- **Edit.** Everything: the chain, the dials, add, remove, save, rigs.

**Proposal (a big decision):** the lock becomes the switch between them.
Locked *is* Play; unlocking (two taps, as now) opens Edit. One control, one
rule, and the question "which screen am I on, and is it locked?" goes away.
Play fills a laptop's width, since that is where the owner plays, and
collapses to today's stage on a phone.

**The smaller alternative:** keep both screens and the lock, and make the
lock's rule the same on both. That fixes the table above and nothing else.

Either way, PRs 1–7 of `PROPOSAL.md` (#280) are unaffected: the plugin row
is the same row in both.

### 4.2 One rule for "are you sure?"

Today there are four:

| How it asks | Used by |
|---|---|
| A question in the bar at the top, with Yes and No | Stop, removing a channel, Restart |
| A second tap on the same button | The lock |
| A panel that opens in place | Revert |
| Nothing: it just does it, and Undo takes it back | Removing a plugin |

**Proposal:** two cases, and the player never has to think which.

- **Undo can take it back:** do it at once. Say so in the bar.
- **Undo cannot take it back** (Stop, Delete a rig): the button itself asks.
  It turns red, says the one word with a question mark, and waits. This is
  #280.7's pattern, applied everywhere.

The bar at the top then only ever *tells*. It never asks.

### 4.3 One drawing for each thing

The same thing is drawn more than one way, so each has to be learnt twice:

| Thing | Drawn as |
|---|---|
| Master volume | A slider (rack header); a stepper row with −0.5 and +0.5 (stage) |
| A plugin | A row (rack); a card (stage) |
| The lock | A word (laptop, phone stage); a bare icon (phone rack) |
| Getting around | Header buttons (rack); a bottom tab bar (stage); "Back to the rack" (New rig) |
| Tabs | Serif small caps (RIGS / SETLISTS); sans pills (Library) |
| Move up, move down | Text triangles; bordered arrow buttons; lock icons |

**Proposal:** pick one for each. Most fall out of sections 3 and 4.1.

### 4.4 Things that are there but don't say so

- **A plugin's name opens its row.** Nothing shows that. The song band has a
  chevron for the same job; the row should too.
- **A dial turns by dragging up and down.** Nothing shows that either. The
  value beside it can be typed, which is the easier way and equally hidden.
  A first-use hint in `title` is not enough on a phone.
- **Choosing a rig and starting it are in different places.** You tap a name
  in the list, then find Start in the box above it. One row should do both.

### 4.5 Too much on the rack at rest

Over 40 buttons before anything is opened (`laptop-rack-locked.png`). Most are for
building, and building is rare. `PROPOSAL.md` already moves a strip's five
buttons behind **More** (PR 10) and the visualiser's settings behind one
button (PR 15). With Play and Edit as modes, the rest stops mattering while
playing, because it is not on screen.

---

## 5. How this fits the plan

It adds to `PROPOSAL.md`; it does not replace it. #280 still goes first.

| Step | What | When |
|---|---|---|
| A | Write the sizes, button kinds and colour meanings into `style.css` as named values. No visible change. | Before PR 1, so PRs 1–7 are built on them |
| — | PRs 1–7, #280 | As proposed |
| B | One rule for "are you sure?" (4.2) | With PR 7, which builds the pattern |
| C | Colour meanings: green for a healthy rig, two reds (3) | With PR 8, the header |
| D | Move every remaining button, size and corner onto the named values | After PR 15, as one sweep, screen by screen |
| E | Play and Edit (4.1) | Its own proposal with sketches, after the above |

Step D is where the 40 button styles become 3. It is safe to do last and in
pieces, because the browser tests hold the behaviour while the looks change.

One more gain: #232 (retro skins) becomes small. Once every colour, size and
corner has a name, a skin is a second list of values.

---

## 6. Questions only the owner can answer

1. **May green mean "the rig is up and nothing is wrong"?** Today it is kept
   for "sound measured" (#49), which is why a healthy rig is amber.
   Recommend: yes. If sound is measured one day, a silent rig becomes a
   problem shown in red, which is clearer than a missing green.

2. **Play and Edit as the two modes, with the lock as the switch?**
   Recommend: yes in principle, decided from sketches before any building.
   If no, take the smaller alternative: one lock rule on both screens.

3. **If the screens stay as they are, which is right for volumes while
   locked: the rack's (they move) or the stage's (they are held)?**
   Recommend: held on both, with Mute always free. A fader is the easiest
   thing on the page to knock.

4. **One rule for "are you sure?", as in 4.2?**
   Recommend: yes.

5. **Serif for names only?** Record, Stop, the tabs and the open row's dial
   labels would move to the sans face.
   Recommend: yes. It is the cheapest way to make the page look like one
   thing.

---

## 7. What this review did not do

- It judged the look from screenshots of a stand-in rig in Chromium. It did
  not see the page on the real laptop's screen, under stage light, or on a
  real phone.
- It did not test with a player. "Intuitive" here is my reading of the page
  against its own rules, not an observation of someone using it.
- The counts in section 2 are of the stylesheet, not of what is on screen at
  once. Some of the 40 button styles are rare.
