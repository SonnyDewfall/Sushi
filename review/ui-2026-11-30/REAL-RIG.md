# A real rig, run and played from the page: 1 Dec 2026

The earlier documents judged the page over the tests' stand-in rig. This one
ran the real thing and used the page as a player would. It also sets out the
"nothing moves" rule and the hardware look the owner asked for. Nothing in
the repository was changed.

Screenshots are in `shots-real/`.

---

## 1. What ran, and what did not

**Real:** Sushi 1.3.0, all 65 of the manifest's plugins (both source builds
included), the agent, the recorder, qpwgraph making the links, PipeWire's
JACK layer, and the page in a browser. Master at `770019b`, in a separate
checkout. The rig was `guitar_vocal`, then `electric-delay`.

**Stand-ins**, because the host is a cloud machine with no hardware:

| On your rig | Here |
|---|---|
| A guitar into the iD14 | A plucked string made in software, 6 cents flat |
| A microphone | A held tone |
| The monitors | A listener that measures level, and found sound on both sides |
| The FBV | Nothing. Sushi's MIDI was stubbed so it would start |
| The amp in Carla | Not installed. Rigs with an amp ran without it |
| The iD14's clock | PipeWire's own timer |
| A hand on a trackpad | A scripted browser |

So this tests the page against a real engine, real plugins and real timings.
It does not test sound quality, pedals, the amp, or a real screen.

---

## 2. What the real rig showed

### It is fast. Speed is not the problem.

| Action | Time |
|---|---|
| Turn a dial | 10–17 ms |
| Switch a plugin on or off | 12 ms |
| Mute all | 20 ms |
| Add a plugin | 0.1 s (on screen in 0.4 s) |
| Remove, or Undo | 0.09 s |
| Start recording | 0.7 s |
| Start a rig, to "Up" on the page | 2.1 s |
| Switch rig | 2.4 s |
| Restart after the engine died | 2.3 s |
| Stop | 0.4 s |

The tuner read the plucked string correctly and went green within 3 cents.
A take recorded with live meters and wrote all five stems
(`real-recording.png`). Killing the engine showed on the page within 1.3 s,
and Restart brought it back. The rig does its job well. What follows is about
how the page shows it.

### Things move. Measured.

Where the same control sat, in each state, on a 1280 px laptop:

| What happened | What moved |
|---|---|
| Unlocked | The lock button grew from 100 to 156 px. **Mute all and the master slider moved 56 px left.** |
| Muted | The header's controls dropped **82 px**. The tabs, channels and rig list dropped **458 px**. |
| A problem appeared in the header | Everything dropped 13 to 26 px. |
| The engine died | The header's controls dropped 51 px, the rest 102 px. The header grew to 165 px, mostly empty (`real-engine-killed.png`). |
| One plugin switched off | Its row shrank from 183 to 46 px. Its light moved 68 px. Everything below moved 137 px. |

The whole page was between 1364 and 2184 px tall, depending on state.
**Mute all is the control you most need to find without looking, and it is
in three different places.**

### A failure does not say what to do

- **A start that fails** says so in three places and explains in none.
  The reason is cut to "Sushi exited during startup — see…". The full
  message is a path to a log file. "Start again" repeats the failure
  (`real-start-failed.png`). This is very likely what you met on 30 Nov. Mine
  failed for a reason that cannot happen on your rig (no MIDI device), so I
  cannot tell you your cause from here: the last lines of
  `sushi.log` in the rig's log folder would.
- **When the engine dies**, the header shows a raw program error: "Up, but
  Sushi did not answer: Sushi is not reachable … SushiUnavailableError:
  ('failed to connect to all addresses; last error: UNKNOWN:
  ipv4:127.0.0.1:51051…". The band at the foot shows a file path.
- **The AMP tile says "Neve 2" while two messages beside it say "No amp"**
  and "The amp (Carla) exited" (`real-switched-no-amp.png`).

### The real rig is busier than the stand-in

- **Six plugins on the guitar, five on the vocal.** The rack is 1726 px tall.
  On the laptop's stage the first plugin switch is at 906 px, below the fold
  of an 800 px window (`real-rack.png`, `real-stage.png`).
- **Two bypasses on one row.** GxCompressor and GxChorus have a parameter of
  their own called BYPASS, shown as a dial beside the row's own on/off light.
- **Four of the guitar's six plugins have no profile.** Their labels are the
  plugin's own, some in capitals (RATIO, KNEE), and one row ends "+5 more".
- **The status tiles are crushed on the real rig too**: "LC" and "XI".
- **While switching, the rig's name reads "rig"** and the status reads
  "switch is running" for about a second (`real-switching.png`).

---

## 3. The rule: nothing moves

The owner's words: "I should be able to look into the same place and see, or
click the same thing every time." As rules a review can fail:

1. **Every state has a reserved place.** A thing that can happen has a lamp
   that is always there, lit or dark. Nothing is added to the page or taken
   away when the state changes. Muted, a problem, a question and a notice
   all get a fixed place.
2. **A control never changes size.** A label may change ("Stop" to "Stop?").
   The button's width may not.
3. **Messages go on one line of fixed height.** Longer text is cut there and
   read in full on a tap.
4. **A row keeps its height**, on or off, whatever is in it.
5. **A test holds it.** The measurement in section 2 becomes a browser test:
   walk the states, and fail if any of a named list of controls moved. The
   script that produced those numbers is most of that test already.

Rule 1 replaces today's three moving parts (the MUTED band, the problem
chips, the band at the foot) with one fixed status panel.

---

## 4. The look: the original, as a rack

The owner's steer, after a first mock-up that went too far: keep the
original's colours, and make each plugin feel like the panel of a
rack-mounted effect.

A working mock-up is at
**https://claude.ai/artifact/H5U7ZaXMZkiWt59WKMaTvd**. Press things: the
mode switch, each panel's light, Mute, Stop, and drag the dials. Its Tweaks
panel can show three faults and turn the click sound off. I have not seen it
rendered, so treat its proportions as a first draft.

What it keeps from the page today: every colour, the serif for names, the
sans for labels and buttons, the mono for numbers, and the amber.

What it adds, all in plain CSS and JavaScript:

| Idea | Why it helps here |
|---|---|
| **A plugin is one rack unit**: a panel with ears and screws, one fixed height | It is the #280 row. A unit cannot change size, which is the "nothing moves" rule made physical |
| **The rack always has eight units.** Empty ones are blank plates | The rack is the same size whatever is in it. Eight is your longest chain today |
| **Separate plates** for Rig, Status, Load, Master, Mute and Mode | The separation between entities the owner asked for |
| **A lamp panel** | Status in one fixed place: green is fine, red is wrong, dark is off |
| **One display line** | It tells. It never asks and never grows |
| **Keys with travel** | A button moves down 3 px when pressed and lights when on |
| **Dials with a pointer and detents** | A dial ticks as it turns |

**Play and Edit are the same screen.** Nothing appears or disappears between
them. In Play the structural controls (Add, move, Remove, pedal, More) stay
where they are, unlit, and say why in their `title`. Dials, lights and Mute
work in both. This is stricter than the earlier idea of hiding them, and it
follows from the owner's rule: the same thing in the same place every time.

**Sound and touch.** The mock-up clicks. On the rig, a click from the browser
may come out of the monitors with the guitar, so sound should be **off unless
switched on**. A phone can buzz instead, on Android only: iPhones do not
allow it. The press travel and the lamps work everywhere and are most of the
feel.

**This is #232 (retro skins), brought forward** in a milder form. It is cheap
once the named sizes and colours from `DESIGN-REVIEW.md` are in place.

---

## 5. What this changes in the plan

- **"Nothing moves" becomes the first rule**, with its test (rule 5) written
  before PR 1 so every later change is held to it.
- **The header work (PR 8) becomes the fixed status panel**: lamps, the
  display line, and a lock that does not change width.
- **Play and Edit moves up**, from "its own proposal later" to the frame the
  rest is built in, since the owner has agreed to it.
- **Two new items from the real rig:** a failed start that says what to do,
  and a plugin's own BYPASS dial hidden where the row's light does that job.
- **#280 is unchanged** and still goes first. The plugin row in the
  mock-up's Edit mode is the #280 row.

---

## 6. Questions only the owner can answer

1. **Eight units a rack, fixed?** Your longest chains today are eight
   (`electric-clean`, `electric-chorus`). A ninth plugin would be refused
   with a reason. The alternative is a rack that scrolls, which breaks the
   rule. Recommend: eight, fixed.
2. **In Play, are the structural controls unlit in place, or hidden?** The
   mock-up leaves them in place, unlit. Recommend: in place. Hidden is
   calmer, but then Edit moves things.
3. **Three dials a panel?** That is what fits one unit at this width with
   the buttons at 44 px. The rest open below, as #280.3 asks. Recommend:
   three, chosen by the plugin's profile.
4. **Click sound on the rig: off by default?** Recommend: yes.
5. **Channel volumes in Play: held, as the mock-up has them?** Recommend:
   held, with the master and Mute always live.
