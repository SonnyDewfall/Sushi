# Web UI review material, 30 Nov 2026

## What this is

**The rig.** sushi-rig runs a headless guitar rig: Elk's Sushi hosting LV2
plugins, a NAM amp in Carla, a recorder, and an FBV Express footswitch and
expression pedal. Nothing on the machine has a screen. Its control surface
is a web page served by the rig's agent (`tool/src/sushi_rig/agent.py`), to
a laptop browser and to a phone on the LAN.

**The page.** Plain files, no build step:
`tool/src/sushi_rig/ui/static/app.js` (drawing and events),
`tool/src/sushi_rig/ui/static/rig.js` (pure decisions, unit-tested) and
`tool/src/sushi_rig/ui/static/style.css`. It has two main screens, the
**rack** (`#rack`: channels, a tab per channel with its plugin rows, the
master, the rig box with Save, the rig list or setlists, takes, pedals) and
the **stage** (`#stage`: a narrow, phone-first screen for playing: master,
tuner, record bar, channel volumes, plugin on/off), plus the **New rig**
screen (`#new-rig`) and the **Library** drawer. It is described in
`docs/reference/web-ui.md`; the design principles are in
`docs/design/principles.md`.

**Made from** master at `770019b` (merge of PR #281, the stage's song band,
#224 part 4). Nothing in the repository was changed for this review: the
only files added are under `review/ui-2026-11-30/`, and this branch is not
meant to be merged.

**How the shots were taken.** `review/ui-2026-11-30/take_shots.py` serves
the real page from a real agent over the fake rig of `tool/tests/ui_fake.py`
(the same harness as the browser tests and `tool/tests/guide_shots.py`), in
the same process, and drives it with Playwright's Chromium at **1280×800**
(laptop) and **390×844** (phone), device scale factor 1. Shots named
`*-full.png` are the whole page; the others are the viewport. To retake
them, from the repository root, with the `agent`, `midi` and `ui-test`
extras of `tool/pyproject.toml` installed and `python -m playwright install
chromium` done:

```
PYTHONPATH=tool/src:tool/tests python review/ui-2026-11-30/take_shots.py            # all
PYTHONPATH=tool/src:tool/tests python review/ui-2026-11-30/take_shots.py phone stage_shots
```

The script's docstring lists what it adds to the fake: a fourth plugin on
`board` named `board_x42_compo_cynamic_compressor_stereo` (#280's long name,
MDA Delay's ports under the x42 compressor's URI), a tuner reading of
438 Hz (A4, −8 cents), seven more rigs, and a 12-song setlist `friday-crown`
whose song 7 names a rig that does not exist. The fake's recorder comes with
a machine file that has no FBV, so record-bar shots come from one server and
pedal shots from another. The fake has no amp in these shots, so there is
no amp card.

`review/ui-2026-11-30/audit.py` (with `audit.js`) measures what the
observations below quote: elements past the viewport, clipped text, targets
under 44 px and text contrast under 4.5:1, per screen, into `audit.json`.

**The owner's ground rules for the page**, which the observations are
checked against:

- **Labels are 1–2 words; the detail goes in `title`.** The owner's words
  (#209, quoted in `docs/reference/web-ui.md`): "too much text explaining
  various decisions … give me an undo button and if there does need to be a
  message about deleting something or overwriting something, make it simple
  1-2 words." #280 restates it.
- **Laptop and phone.** The same page serves both. The stage is built for a
  phone on stage: targets a thumb can take (44 px), readable at a glance, no
  sideways scrolling (`tool/tests/test_ui_stage.py` asserts these for the
  stage).
- **The performance lock.** On by default, held in the browser (not yet by
  the agent, #138); two taps to unlock. Locked, the page refuses structural
  changes (move, add, remove, amp model, pedal assignment); knobs, faders and
  bypass still work.

**#280 is the owner's own list** (30 Nov, trying the rig) and must be
covered in full by any redesign: it is quoted whole in the Backlog, and each
of its seven points is tagged `#280.n` in the Observations.

Counts: **98 screenshots** (50 laptop, 48 phone), **29 open issues** that
touch the page (of 60 open), **51 observations**.

---

## Screens

All under `review/ui-2026-11-30/shots/`. "Unlocked" means the performance
lock is off. The rig is `electric_board`: channels `board` (overdrive, the
long-named compressor, octave bypassed, delay) and `vocal` (vocal_delay),
and the master (limiter only).

### Laptop, 1280×800

| File | What it shows |
|---|---|
| `laptop-header-tuner.png` | The rack's header alone: rig name, status, the squeezed LOAD/XRUNS/AMP tiles, tuner pill, master, Mute all, Locked, Stage, Help. |
| `laptop-rack-locked.png` | The rack as it opens, locked: channel strips, board's tab, plugin rows collapsed, octave bypassed (slim row), rig list. |
| `laptop-rack-locked-full.png` | The same, whole page: PEDALS list and the visualiser line at the foot. |
| `laptop-rack-locked-expanded.png` | Locked, overdrive's row opened by tapping its name: the open row still opens while locked, with "Remove (locked)". |
| `laptop-rack-unlocked.png` | The rack unlocked: ▲▼ steps in place of lock icons, "Lock off · editing". |
| `laptop-rack-unlocked-full.png` | The same, whole page: every row, the on/off light wrapped to the bottom-left of each on row. |
| `laptop-rack-long-name.png` | The `board_x42_compo_cynamic_compressor_stereo` row: the name runs over its knobs. |
| `laptop-rack-plugins-expanded.png` | Overdrive and the long-named plugin open, unlocked (the sticky Undo bar over the top). |
| `laptop-rack-plugins-expanded-full.png` | The same, whole page. |
| `laptop-rack-plugin-collapsed.png` | Overdrive closed again, the long-named row still open. |
| `laptop-rack-plugin-off-expanded.png` | The bypassed octave opened: all its controls, dimmed. |
| `laptop-rack-pedal-panel.png` | The pedal assignment panel of channel `board` (on/off, volume, blend, with). |
| `laptop-rack-pedal-panel-full.png` | The same, whole page. |
| `laptop-rack-pedal-panel-plugin.png` | The pedal panel of the delay plugin (on/off, pedal sweeps), under its row. |
| `laptop-rack-master.png` | The Master tab: no plugins, the limiter's note. |
| `laptop-rack-master-full.png` | The same, whole page. |
| `laptop-rack-vocal-tab.png` | The vocal tab. |
| `laptop-rack-stop-confirm.png` | After Stop: the "Stop? Yes No" ask in the activity zone, scrolled to the rig box. |
| `laptop-rack-stop-confirm-top.png` | The same at the top of the page: the ask top-left, the Stop button top-right. |
| `laptop-rack-activity-notice.png` | After Save: a "Not saved" notice in the activity zone (the fake refuses the save; its reason cut short). |
| `laptop-rack-blend-cuffs.png` | A pedal blend of board and vocal: both faders with heel and toe cuffs, "driven by pedal". |
| `laptop-rack-blend-cuffs-strips.png` | The channel column alone, cuffs close up. |
| `laptop-rack-pedals-list.png` | The PEDALS list (A, B, C Next, D Mute all, pedal) after the blend. |
| `laptop-rack-muted-setlist.png` | The rack muted with a setlist playing: MUTED band, big tuner across the page, header tiles cut further. |
| `laptop-rack-muted-setlist-full.png` | The same, whole page. |
| `laptop-library-plugins.png` | The Library drawer, Plugins tab, opened from "Add after delay…" (mono warnings). |
| `laptop-library-rigs.png` | The Library drawer, Rigs tab (from the rack, not from a setlist). |
| `laptop-setlist-panel.png` | The rig column on SETLISTS: friday-crown's 12 songs, grips, ↑↓, ×, a missing song, Add rigs…, Play, More…, New setlist…. |
| `laptop-setlist-panel-full.png` | The same, whole page. |
| `laptop-setlist-add-rigs.png` | Add rigs… from the setlist: the Library's Rigs tab with Place and Add. |
| `laptop-setlist-panel-locked.png` | The setlist panel locked: no edits offered. |
| `laptop-new-rig.png` | The New rig screen, one channel, with its stereo explanation under the form. |
| `laptop-stage-locked.png` | The stage, locked, no setlist: header, master (off while locked), tiles, tuner, record bar ("this run has no recorder"). |
| `laptop-stage-locked-full.png` | The same, whole page: channel volumes, plugin cards, the visualiser line. |
| `laptop-stage-unlocked.png` | The stage unlocked: rig dropdown, step buttons on, Stop electric_board. |
| `laptop-stage-unlocked-full.png` | The same, whole page. |
| `laptop-record-idle.png` | The record bar with a recorder: take name field, Record. |
| `laptop-record-recording.png` | Recording: red bar, 0:47, five stems' meters, Stop. |
| `laptop-stage-recording.png` | The stage's top while recording. |
| `laptop-record-stopped.png` | After Stop: the take's result. |
| `laptop-stage-setlist-locked.png` | A setlist playing, locked: the song band "3 / 12 electric_board · C NEXT electric-delay". |
| `laptop-stage-setlist-unlocked.png` | The same unlocked: Back, Leave, Stop electric_board. |
| `laptop-stage-song-list.png` | The song list open from the band (now, missing, Leave friday-crown). |
| `laptop-stage-song-list-full.png` | The same, whole page. |
| `laptop-stage-muted.png` | Muted (Mute all) with a setlist: MUTED band with Unmute, header Unmute, big tuner. |
| `laptop-stage-muted-full.png` | The same, whole page. |
| `laptop-no-rig-rack.png` | No rig running: "Rig down", empty tiles, "No rig", the rig list with Start. |
| `laptop-no-rig-rack-full.png` | The same, whole page. |
| `laptop-no-rig-stage.png` | The stage with no rig: "Choose a rig to start". |
| `laptop-no-rig-stage-full.png` | The same, whole page. |

### Phone, 390×844

| File | What it shows |
|---|---|
| `phone-rack-locked.png` | The rack on a phone, locked: header cut to "elect…", tuner strip, channel strips. |
| `phone-rack-locked-full.png` | The same, whole page: rows, rig box, rig list; the long name past the right edge. |
| `phone-rack-locked-expanded.png` | Locked, overdrive opened by its name. |
| `phone-rack-unlocked.png` | Unlocked. |
| `phone-rack-unlocked-full.png` | The same, whole page. |
| `phone-rack-long-name.png` | The long-named row: swatch alone on the first line, the name cut by the screen's edge. |
| `phone-rack-plugins-expanded.png` | Overdrive and the long-named plugin open; the page has scrolled sideways (cards at x=0). |
| `phone-rack-plugins-expanded-full.png` | The same, whole page. |
| `phone-rack-plugin-collapsed.png` | Overdrive closed again. |
| `phone-rack-plugin-off-expanded.png` | The bypassed octave opened. |
| `phone-rack-pedal-panel.png` | The channel pedal panel inside board's strip. |
| `phone-rack-pedal-panel-full.png` | The same, whole page. |
| `phone-rack-pedal-panel-plugin.png` | The delay's pedal panel, with the activity notice from an earlier step above. |
| `phone-rack-master.png` | The Master tab. |
| `phone-rack-master-full.png` | The same, whole page. |
| `phone-rack-vocal-tab.png` | The vocal tab. |
| `phone-rack-stop-confirm.png` | Stop's ask, scrolled to the rig box. |
| `phone-rack-stop-confirm-top.png` | The same at the top: "Stop? Yes No" in the activity bar. |
| `phone-rack-activity-notice.png` | The "Not saved" notice in the sticky activity bar over the rig box. |
| `phone-rack-blend-cuffs.png` | The blend cuffs on both strips. |
| `phone-rack-pedals-list.png` | The PEDALS list. |
| `phone-rack-muted-setlist.png` | The rack muted with a setlist playing. |
| `phone-rack-muted-setlist-full.png` | The same, whole page. |
| `phone-library-plugins.png` | The Library drawer, Plugins tab, as a bottom sheet. |
| `phone-library-rigs.png` | The Library drawer, Rigs tab. |
| `phone-setlist-panel.png` | The setlist panel. |
| `phone-setlist-panel-full.png` | The same, whole page. |
| `phone-setlist-add-rigs.png` | Add rigs… on a phone: Place, search, Add per rig. |
| `phone-setlist-panel-locked.png` | The setlist panel locked. |
| `phone-new-rig.png` | The New rig screen. |
| `phone-stage-locked.png` | The stage on a phone, locked (the screen it opens on). |
| `phone-stage-locked-full.png` | The same, whole page: the long-named card runs off the screen. |
| `phone-stage-unlocked.png` | Unlocked: "Lock off · editing" on two lines. |
| `phone-stage-unlocked-full.png` | The same, whole page (446 px wide: the page scrolls sideways). |
| `phone-record-idle.png` | The record bar, idle with a recorder. |
| `phone-record-recording.png` | Recording. |
| `phone-stage-recording.png` | The stage's top while recording. |
| `phone-record-stopped.png` | After Stop. |
| `phone-stage-setlist-locked.png` | The song band, locked. |
| `phone-stage-setlist-unlocked.png` | The song band unlocked, with Back, Leave and Stop. |
| `phone-stage-song-list.png` | The song list open. |
| `phone-stage-song-list-full.png` | The same, whole page. |
| `phone-stage-muted.png` | Muted: MUTED band, Unmute twice, big tuner. |
| `phone-stage-muted-full.png` | The same, whole page. |
| `phone-no-rig-rack.png` | No rig, the rack. |
| `phone-no-rig-rack-full.png` | The same, whole page. |
| `phone-no-rig-stage.png` | No rig, the stage. |
| `phone-no-rig-stage-full.png` | The same, whole page. |

---

## Backlog

Every open issue on 30 Nov 2026 (60, no pull requests among them) was read,
with the comments of those that touch the page. 29 touch it (#280 and 28 more). "Partly done"
is judged from master at 770019b.

### #280, the owner's list of 30 Nov, in full

> **Plugin rows: light on the right, expand and remove when on, names, dial labels; Stop confirms in place**
>
> From the owner, trying the rig on 30 Nov. Changes to the rack's plugin rows and to Stop.
>
> ## Plugin rows
> 1. **The on/off light moves to the right of the row**, at a fixed place, so it lines up from row to row whatever the name's length.
> 2. **The pedal (MIDI) icon** becomes something in the same family as the on/off icon: the same size and stroke weight, in the same kind of round button. Screenshots of the result go to the owner before merging.
> 3. **Fixed length, expandable when on.** A row has a fixed length when collapsed, and can be expanded to all its controls whether the plugin is on or off. While the page is locked, expanding and collapsing are locked too.
> 4. **Remove while on.** A plugin can be removed while it is on. Its remove button is always visible, collapsed or not. Removing is still refused while locked, as now, and stays one Undo step.
> 5. **Long names don't clip.** Names like `board_x42_compo_cynamic_compressor_stereo` run through the parameters. The name is cut short with an ellipsis, and the full name goes in `title`.
> 6. **Parameters line up with the dial.** A parameter's name and value sit beside the dial, as tall as it and centred on it.
>
> ## Stop
> 7. **The confirm is the Stop button itself.** Today a "Stop?" ask appears in the activity zone. Instead, a second press on the same button confirms. The button says so while it waits and times out back to Stop, as the current confirm does.
>
> The UI text rule holds: labels of 1–2 words, with the detail in `title`.

Where each point stands on master, from the shots:

| Point | State | Evidence |
|---|---|---|
| 280.1 light on the right | **Not done.** With pedals on the rig, every on row's light wraps to the bottom-left; a bypassed row keeps it on the right. On a phone it is bottom-left on every on row. | `laptop-rack-unlocked-full.png`, `phone-rack-unlocked-full.png` |
| 280.2 pedal icon | **Not done.** A dashed circle with a ramp glyph beside a solid circle with an LED. | `laptop-rack-locked.png` |
| 280.3 fixed length, expand on or off, locked | **Partly.** Off rows already open to all controls. Collapsed rows are 46, 172 or 236 px tall depending on knob count. Opening still works while locked. | `laptop-rack-plugin-off-expanded.png`, `laptop-rack-locked-expanded.png` |
| 280.4 remove while on | **Partly.** Remove is offered on an on plugin, but only in the open row (`removeParts`). Locked, it reads "Remove (locked)". | `laptop-rack-plugins-expanded.png` |
| 280.5 long names | **Not done.** The name runs over the knobs on the laptop, so the knobs take its click, and past the screen's edge on a phone. | `laptop-rack-long-name.png`, `phone-rack-long-name.png` |
| 280.6 dial labels | **Not done.** Collapsed, the value sits at the dial's top and the label below it, not centred. Open, they are nearer centred but in another typeface. | `laptop-rack-unlocked.png`, `laptop-rack-plugins-expanded.png` |
| 280.7 Stop confirms in place | **Not done.** "Stop? Yes No" appears in the activity zone, top-left; Stop is in the rig box, top-right. | `laptop-rack-stop-confirm-top.png` |

### The other issues that touch the page

| # | Title | What it asks of the page | Partly done? |
|---|---|---|---|
| 224 | Setlists and song scenes | Setlist panel in the rig column, a Rigs tab in the Library to drag rigs from, the stage's song band, C = Next and D = Mute all. Scenes were cut (comment of 28 Nov). | **Mostly.** Parts 1–4 are merged (pedal jobs, agent, panel and Rigs tab, song band at 770019b). Part 5, the docs, remains. |
| 222 | One pedal moves several controls, each with its own range | Tied and Blend second targets for a pedal, Tied or Opposite for switches, heel and toe set as cuffs on the control itself, in its own units. | **Partly.** A channel Blend in the strip's pedal panel and cuffs on the two faders are built. Tied, Opposite, parameter targets and cuffs on knobs are not. |
| 232 | UI redesign: retro skins | Mock-ups of a retro, tactile look (player skins, vintage web, audio gear), perhaps switchable, still usable on a phone mid-song. | No. |
| 231 | Tilt the phone to sweep a control | On the stage, hold a button and tilt the phone to sweep a chosen control. | No. |
| 230 | Something to watch while the rig restarts | A playful busy state on the stage and rack during a restart, never hiding an error. | No. |
| 229 | The visualiser follows the rig | Per-rig and per-scene palettes and transitions in the visualiser. | No (the visualiser exists, #176/#196). |
| 228 | Take covers | Show the latest take's cover image when a take stops. | No. |
| 227 | Tap tempo | A tap button on the page; delays follow it. | No. |
| 226 | Freeze | A freeze toggle on the page (and a footswitch). | No. |
| 225 | Keep that | A button on the rack and stage that saves the last minute or two as a take. | No. |
| 221 | Stage screen: channels side by side | Slim vertical channel strips side by side on the stage. Parked until there is a MIDI channel. | No. |
| 205 | Tests: bring the stand-in FBV in ui_fake.py to the real board | UI tests for assigning `wah` and `toe`, a wah sweep and a toe press. Tests only. | No. |
| 178 | Profile limits enforced by the agent | The page's knobs stay capped to the profile's safe range; the same limit enforced by the agent. A comment adds starting values for a plugin added from the Library. | **Partly.** The page caps by profile; the agent and the starting values are not done. |
| 154 | A Mix control on each reverb | Room's Blend and the hall shown as **Mix**. | **Mostly.** `a-reverb.yaml` and `magigaverb.yaml` profiles exist with a mix. No MVerb profile. |
| 141 | Pan and mute for each channel in the mix | A pan control and a mute switch on each channel strip. | No (a fader per channel only). |
| 138 | A performance lock the agent holds | The page reads the agent's lock, so every page and client agree. | **Partly.** The lock exists, but only in the browser (`localStorage`). |
| 137 | Safety: limiter, ramp, CPU check | Show a refused add's measured load; the limiter's place in the UI. | **Partly.** The limiter is noted on the Master tab and the master fader is capped at 0 dB. Ramp and CPU check are not built. |
| 136 | doctor warns when the iD14's volume fix isn't in place | `/health` carries the finding so the page shows it as a problem at the top. | No. |
| 128 | An amp per channel | An amp card and model picker per amped channel, in the rack and on the stage. | No (one amp card). |
| 37 | Synths: program on the laptop, trigger from the web | Select, start, stop and trigger patterns from the page, including the phone. | No. |
| 36 | Control the rig from a phone, anywhere | The same page through a hosted relay; observable status and connection state on the phone. | **Partly.** The page installs to a phone and works on the LAN (#139). The relay is not built. |
| 35 | Artifact store and a paved road | Steps 2–5 of enrolling a machine triggered from the web UI. | No. |
| 34 | MIDI that's easy | MIDI learn from the page, and the map in plain words ("Pedal 2 → Ambient mix"). | **Partly.** Pedal assignment panels and the PEDALS list exist (#192). MIDI learn does not. |
| 33 | Save and load chains and rigs as library pieces | A library browser with tiles for saved chains and rigs, loaded with a tap. | **Partly.** Rigs load and switch, a channel loads from another rig (#208), and the Library has a Rigs tab. Saved chains do not exist. |
| 32 | Build chains live from a plugin library | Add, remove and reorder from a phone; drag and drop. | **Mostly.** Add from the Library drawer, remove, and ▲▼ moves are built. Drag and drop of plugins is not. |
| 28 | AI-assisted plugin recognition | A profile-driven panel ("Face" over the plugin's own GUI, plus "Controls"). | **Partly.** 13 profiles drive grouping and labels (open row: "Drive and tone", "Output"). No Face. |
| 25 | MIDI: toggle parameters and bypass plugins | Assign a pedal to a parameter or a plugin's bypass from the panel. | **Done in effect** by #192's pedal panels ("on/off", "pedal sweeps"); the issue is still open. |
| 8 | Panel: choose which parameters are visible per plugin | Show only the parameters that matter. | **Done in effect** by profiles (#28); rows without one show "no profile" and every control. |

Read and judged not to touch the page: #274, #270 (a page write's
read-back is agent-side), #240, #239, #233, #220 (A/B double tap is
pedal-side), #219, #216, #215, #214, #213, #212, #211, #207, #193 (FBV LEDs),
#180, #170, #155, #153, #140 (take offsets are `take check`'s), #62, #50,
#49, #48, #30, #27, #21 (a written how-to), #17, #15, #7, #6.

---

## Observations

Each item names the screen, what is wrong and the screenshot that shows it,
tagged with the issue it belongs to where there is one. Measurements come
from `audit.json` (`review/ui-2026-11-30/audit.py`) or the code at 770019b.

### Rack and plugin rows

1. **The on/off light changes place from row to row.** `.unit` is a wrapping flex row
   (`style.css` `.unit { flex-wrap: wrap }`). With the pedal badge in the row
   (any rig with an FBV), the light no longer fits, so on the laptop every
   on row's light wraps to a new line at the bottom-left. The bypassed
   octave's slim row keeps it at the right beside the badge. `laptop-rack-unlocked-full.png`. [#280.1]
2. **Rows have no fixed height.** Collapsed on rows are 172 px (3 knobs)
   or 236 px (6 knobs), and a bypassed row is 46 px, so the lights and badges
   sit at different heights. `laptop-rack-unlocked-full.png`. [#280.3]
3. **The long name runs over the knobs** on the laptop
   ("board_x42_compo_cynamic_compressor_stereo" over Feedback and Fb Tone).
   The knobs then take the click meant for the name: Playwright could not
   open the row without forcing the click. `.unit .who` is a fixed 190 px
   with a `nowrap` name. `laptop-rack-long-name.png`. [#280.5]
4. **The long name does not fit on a phone either.** It is cut by the screen's
   edge, not by an ellipsis, and the rack is 419–420 px wide at a 390 px
   viewport, so it scrolls sideways (opened rows land at x=0).
   `phone-rack-long-name.png`, `phone-rack-plugins-expanded.png`. [#280.5]
5. **The "Add after …" button carries the whole plugin name**: "Add after
   board_x42_compo_cynamic_compressor_stereo…" is 6+ words and 358 px wide on
   a phone, where it wraps to two lines. `phone-rack-long-name.png`,
   `laptop-rack-unlocked-full.png`. [#280.5, label rule]
6. **Opening a row works while locked.** The row opens and shows "Remove
   (locked)"; #280 asks for expand and collapse to be locked too.
   `laptop-rack-locked-expanded.png`, `phone-rack-locked-expanded.png`. [#280.3]
7. **Remove exists only in the open row.** A collapsed row has no remove, on
   or off; it is a text button at the foot of the open row.
   `laptop-rack-plugins-expanded.png`. [#280.4]
8. **"Remove (locked)" breaks the label rule**: a parenthetical in the label
   where the lock's reason is already the `title`. Same for the
   accessible names "Move delay up (locked)". `laptop-rack-locked-expanded.png`. [#280.4, label rule]
9. **The pedal badge and the on/off light look like different families.** Both are 44 px
   circles, but the badge has a dashed 1 px border and a ramp glyph; the
   light is a solid-bordered circle with a 12 px LED. Assigned, the badge
   becomes a pill with text ("pedal"), so it changes width (44 → ~74 px)
   and moves the light. `laptop-rack-locked.png`,
   `laptop-rack-blend-cuffs.png`. [#280.2]
10. **Dial labels are not centred on the dial.** Collapsed, the value sits at
   the dial's top (y 413 for a 34 px dial at 413–447) and the label under it;
   open, value and label sit beside a 58 px dial in another typeface (serif
   labels, mono values) from the collapsed row's (sans labels).
   `laptop-rack-unlocked.png` vs `laptop-rack-plugins-expanded.png`. [#280.6]
11. **Collapsed and open rows use different fonts** for the same parameter
    label: Instrument Sans 11 px when collapsed, Newsreader serif when open
    ("Drive" in both). `laptop-rack-plugins-expanded.png`. [#280.6]
12. **Move steps change glyph family with the lock.** Unlocked, a plugin row has
    text triangles ▲▼ (11 px, no border). Locked, it has two lock icons in
    their place. Channel strips and setlist songs use bordered square
    buttons with SVG arrows ↑↓ for the same job.
    `laptop-rack-locked.png`, `laptop-rack-unlocked.png`,
    `laptop-setlist-panel.png`.
13. **The ▲▼ steps fail contrast**: enabled, #6E717C on #1C1D22 is
    **3.46:1** at 11 px (3.34:1 on an open row). `laptop-rack-unlocked.png`.
14. **Remove words differ across the page for the same act**: "Remove" (plugin, channel),
    "Delete" (rig), "×" (song in a setlist), "Leave" (setlist). Dismissing
    also differs: "×" (activity notice), "Close" (Library), "No" (confirm).
    `laptop-rack-unlocked.png`, `laptop-setlist-panel.png`,
    `laptop-library-plugins.png`, `laptop-rack-activity-notice.png`.
15. **Button heights vary within the rack** for buttons of the same kind:
    the rig box's Stop/New rig…/Save/Save as…/Revert… are 34 px, a strip's
    Change input/Load…/Remove 36 px, "Add after …" 32 px dashed, Open
    folder/Takes/Add channel 48 px, Undo 44 px round.
    `laptop-rack-unlocked.png`.
16. **Pedal panel labels are lower case** ("on/off", "volume", "blend",
    "with", "pedal sweeps"), while the strip above says "VOLUME" in
    upper-case tracking. `laptop-rack-pedal-panel.png`. [#222]
17. **The plugin pedal panel opens under the whole row**, after the
    wrapped light, while a channel's opens inside its strip.
    `laptop-rack-pedal-panel-plugin.png`, `laptop-rack-pedal-panel.png`.
18. **Blend cuffs hide their values until hover or focus** (`.cuff-pct`
    hidden, `test_ui_blend_cuffs.py`). A phone has no hover, so a cuff's
    percentage can only be read by focusing it. The fader thumb is gone while
    driven. `phone-rack-blend-cuffs.png`. [#222]

### Master and header

19. **The status tiles are crushed on a 1280 px laptop.** With the tuner pill
    in the header, LOAD, XRUNS and AMP are squeezed to 24, 24 and 45 px
    (`.zone-status { overflow: hidden }`, tiles `flex: 0 1 auto; min-width:
    0`), so they read "LO", "XR" and nothing. Their values (26%, 0) are
    invisible. `laptop-header-tuner.png`, `laptop-rack-locked.png`.
20. **Muted, the tiles are cut further** ("LOAD", "XRUN" with no value) as
    "Muted" joins the status. `laptop-rack-muted-setlist.png`.
21. **The lock's two labels are not symmetrical.** Locked it says "Locked"
    (1 word). Unlocked it says "Lock off · editing" (3 words with a
    separator). That wraps to two lines on the phone stage and on the
    muted laptop stage. On the phone rack it is an unlabelled icon.
    `laptop-rack-unlocked.png`, `phone-stage-unlocked.png`,
    `laptop-stage-muted.png`, `phone-rack-unlocked.png`. [label rule, #138]
22. **The rig name has no `title` when cut.** On a phone the rack's header
    cuts "electric_board" to "elect…", and the `h1` has no `title`
    (audit: clipped, no title). `phone-rack-locked.png`. [label rule]
23. **Navigation differs between screens.** The laptop rack has Stage and Help
    buttons in its header. The laptop stage has a bottom tab bar (Stage, Rack,
    Help), sized for a phone and spanning only the 520 px column. The New rig
    screen has "Back to the rack" (4 words). `laptop-rack-locked.png`,
    `laptop-stage-locked.png`, `laptop-new-rig.png`. [label rule]
24. **"Mute all" and "Unmute" are on screen twice when muted.** The MUTED
    band has a wide Unmute, and the header has a second, red Unmute.
    "Muted" appears four times (band, status, master, activity).
    `laptop-stage-muted.png`, `laptop-rack-muted-setlist.png`.
25. **Stop's confirm is far from Stop.** On the laptop, Stop is in the
    rig box at x≈1045, y≈192. "Stop? Yes No" appears in the activity zone at
    x≈20–180, y≈98, and Stop greys out meanwhile. On a phone the ask is in
    the sticky bar while Stop is scrolled out of view.
    `laptop-rack-stop-confirm-top.png`, `phone-rack-stop-confirm.png`. [#280.7]
26. **The activity notice cuts its own text** ("Not saved · the capture
    names…"). The reason is in the title by design (#209), but on a phone a
    title cannot be read. `laptop-rack-activity-notice.png`,
    `phone-rack-activity-notice.png`.
27. **The visualiser settings line at the page's foot** breaks the label rule
    and splits a sentence across its controls: "after [10] s without a touch
    listening to [automatic] [both channels] Show now look [random]".
    `laptop-rack-locked-full.png`, `laptop-stage-locked-full.png`. [label rule]

### Stage

28. **The phone stage scrolls sideways.** At 390 px the document is
    **446 px** wide in every stage state (locked, unlocked, setlist, muted,
    recording, song list). The long name on a plugin card (`span.name`,
    402 px of text in a 251 px button) is not cut, and it runs under the
    card's on/off light. `phone-stage-locked-full.png`,
    `phone-stage-unlocked-full.png`. [#280.5]
29. **Plugin cards cut their values with "…" and no title**
    ("L Delay 0.50 · R Delay 0.27 · Feed…") (audit: `span.vals` clipped, no
    title). `phone-stage-locked-full.png`. [label rule]
30. **A bypassed card's values fail contrast**: 2.97:1 (#65676E at
    opacity .55 on #1C1D22, 12 px). `laptop-stage-locked-full.png`.
31. **The song band is laid out differently on each width.** On the laptop:
    count, song, chevron, then "C NEXT / electric-delay" stacked on the
    right. On a phone: "C NEXT electric-delay" on the left and count over
    song on the right. Muted: "Next electric-delay" inline.
    `laptop-stage-setlist-locked.png`, `phone-stage-setlist-locked.png`,
    `laptop-stage-muted.png`. [#224]
32. **"Stop electric_board" has the rig's name in the label.** The label
    grows with the name (3+ words for "electric-spacey-delay"), and on a
    phone it takes the whole row. `phone-stage-unlocked.png`,
    `laptop-stage-setlist-unlocked.png`. [label rule, #280.7]
33. **The record bar's "Stop" and the rig's Stop are on one screen.** Unlocked,
    the stage has the record bar's **Stop** (stops a take) and **Stop
    electric_board** (stops the rig, cuts the sound). Only the rig's asks
    first. `phone-stage-unlocked-full.png`, `laptop-record-recording.png`.
34. **Record and Stop use the display serif**, set large, unlike every
    other button on the page (sans). Disabled ("this run has no recorder")
    they are two large dead targets above the channels on the phone.
    `laptop-stage-locked.png`, `phone-stage-locked.png`.
35. **"Recording is off" plus "this run has no recorder"** say the same
    thing twice, and "About recording" is a 2-word link beside them; the
    heading is 3 words. `laptop-stage-locked.png`. [label rule]
36. **The locked stage's master and channel steps are greyed** (2.89:1,
    disabled), and the lock icon beside "MASTER" is the only cue that this
    is the lock and not an unavailable control. `phone-stage-locked.png`.
37. **The muted big tuner pushes the channels off the first screen** on a
    phone. That is by design, but the song band, the tiles and Back/Leave/Stop
    stay above it, so the tuner's scale is cut at the bottom (−50…+50
    labels at the tab bar). `phone-stage-muted.png`.

### Library and setlists

38. **A missing song's name wraps** ("gone-" / "rig") on the laptop
    because the "missing" tag sits in the name's column. Its ↑↓ arrows turn
    the refused colour though they still work. `laptop-setlist-panel.png`.
    [#224]
39. **Setlist row targets are 36 px** (↑, ↓, ×; song name 40 px) on a phone.
    `phone-setlist-panel.png`. [#224]
40. **The setlist select reads "friday-crown · 1 missing"** in the display
    serif. It is the only select in that face, and its status is in
    the label. `laptop-setlist-panel.png`. [label rule]
41. **Library tabs ("Plugins", "Rigs") are 40 px tall** on a phone, and the
    rig column's "RIGS" and "SETLISTS" tabs are 40 px, in two different
    tab styles (serif small caps there, sans pills in the drawer).
    `phone-library-rigs.png`, `phone-setlist-panel.png`.
42. **The Rigs tab's tags ("in", "in ×2") are 11 px mono with no
    heading.** The meaning (this rig is already in the setlist, twice) is
    only in `title`. `phone-setlist-add-rigs.png`, `laptop-library-rigs.png`.

### No rig, New rig

43. **No rig is said three times on the laptop rack**: "Rig down" plus
    "No rig is running." in the header, "No rig is running" in CHANNELS,
    and "No rig" in the middle. The header keeps empty LOAD and XRUNS tiles
    with no values. `laptop-no-rig-rack.png`.
44. **"Choose a rig to start" is a disabled primary button** (5 words,
    orange). On the rack, Start is a dimmed primary until a rig is picked.
    `phone-no-rig-stage.png`, `laptop-no-rig-rack.png`. [label rule]
45. **The New rig form shows a 100-word machine-file explanation** under
    Channel 1 ("stereo is not offered: role 'guitar-in' has 1 port(s) but…",
    twice over). This is the paragraph #209 removed elsewhere. The Input
    select is cut ("guitar-in · iface:capture_"). `laptop-new-rig.png`,
    `phone-new-rig.png`. [label rule]

### Phone

46. **Rack targets under 44 px on a phone** (from `audit.json`, rack
    screens): the plugin row's move steps **44×30**; a strip's ↑↓ **32×36**,
    Change input 96×36, Load… 56×36, Remove 68×36; "Add after …" and "Add at
    the start…" **32 px** tall; the lock button **40×44**; the header master
    slider 72×32; the collapsed dials **34×34**; the value fields 20–23 px
    tall; the RIGS/SETLISTS and Plugins/Rigs tabs 40 px; Remove on an open
    row 83×40. The stage passes (its tests assert 44 px); the rack has no
    such test. `phone-rack-unlocked.png`, `phone-rack-plugins-expanded.png`.
47. **On/off and the pedal badge sit at the bottom-left of every on row** on
    a phone, under the knobs. A bypassed row has them at the right of its
    single line. `phone-rack-unlocked-full.png`. [#280.1]
48. **The long-named row breaks the phone layout.** Steps and swatch take
    the first line alone, then the name, cut by the screen.
    `phone-rack-long-name.png`. [#280.5]
49. **The phone rack header is icons only** (speaker, lock), while the phone
    stage has "Lock off · editing" in words. One control, two forms.
    `phone-rack-unlocked.png`, `phone-stage-unlocked.png`.
50. **"guitar-in · mono" wraps under the strip's name** on a phone
    ("guitar-in ·" / "mono"), and the strip's actions wrap onto a second row
    with Remove alone. `phone-rack-unlocked.png`.
51. **The rig dropdown on the phone stage cuts the name** ("electric_…",
    "electric_bo…" locked); the full name shows only once the list is opened. `phone-stage-unlocked.png`, `phone-stage-locked.png`. [label rule]

---

## What was not checked

- Touch itself: "a phone" here is Chromium at 390×844 with a mouse. No real
  touch screen, no iOS Safari, no hover-less behaviour beyond what the code
  says.
- The amp card (the fake's amp and a rig file cannot be served together).
- The visualiser, the Help pages, the Takes list and Revert….
- Contrast: computed from CSS colours and opacity only, not from pixels;
  it does not see gradients or the tuner's drawing.
- Nothing here ran on the rig.
