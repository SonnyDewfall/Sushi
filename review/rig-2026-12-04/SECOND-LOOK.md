# Rig review, 4 Dec 2026: a second look

A check of the three reports beside this file (`B-failure.md`,
`C-audio-and-latency.md`, `A-debt-and-waste.md`) and of `HANDOFF.md`'s order.
Nothing in the repository was changed except this file and `PLAN.md`.

**Master has not moved.** The review used `bb2eba4`; `origin/master` was
still `bb2eba4` when this was written, so its line numbers hold.

Every claim below is marked:
- **observed**: run here, today;
- **from code**: read on master, not run;
- **needs the real rig**: cannot be settled here.

## 0. What ran here

The real Sushi 1.3.0, the 65 plugins, the agent, the supervisor, the
recorder, qpwgraph and PipeWire's JACK layer, on master at `bb2eba4`, in a
throwaway checkout. The rig was `guitar_vocal`.

Stand-ins: a software plucked string for the guitar, a level meter for the
monitors, a stubbed MIDI sequencer, no Carla. PipeWire here is **1.0.5** with
no WirePlumber; the laptop runs **1.6.2** (section 3, G3). Everything was
started and stopped by recorded pid, and nothing is left running.

| Measured here | Result |
|---|---|
| Start to "Up" (three runs, after a cold first) | 1.84, 1.85, 1.85 s |
| Restart, healthy | 2.2 s |
| Restart with a broken machine file | refused in 0.44 s, **rig left down, silent** |
| Restart with the input ports gone | refused in 0.36 s, **rig left down, silent** |
| `/live` against a frozen Sushi | 504 after 20.01 s; `/health` stayed green |
| Restart of a frozen Sushi | 8.1 s |
| PipeWire killed and restarted | all children alive, no fault, **0 rig ports in the graph, silent** |
| `GET /live` through the agent, healthy | 0.15 to 0.18 s per read |
| Sushi's gRPC port from a non-loopback address | **open** |

---

## 1. Verdict on each finding

### B: failure

| Id | Verdict | How checked | Notes |
|---|---|---|---|
| B1 amp fails silent, not dry | **Confirmed** | from code (`amp.py` `amp_patchbay` removes the direct links); not re-run, no Carla stand-in here | The fix works in principle. Its order depends on the links decision (section 4, X1). See 2.1. |
| B2a page has no request timeout | **Confirmed** | from code (`app.js:322-347`) | Page work: waits for the UI rebuild. |
| B2b dead child invisible after the agent restarts | **Confirmed**, fix in the wrong place | from code | Fix it in the agent, not the page. See 2.2. |
| B2c frozen Sushi takes 20 s to show | **Confirmed** | observed: 20.01 s | |
| B2d PipeWire restart shows green | **Confirmed** | observed | There is a simpler fix. See 2.3. |
| B2e dropped link with qpwgraph dead | Not re-run | from code (`amp_live.py:485`, `WIRING_EVERY = 10.0`, the amp's links only) | Plausible as written. |
| B2f full disk mid-take says "recording" | Not re-run | the writer's error path read (`recorder.py:490-503`) | Plausible. Goes with A7. |
| B2g "Restart failed" has no reason or button | Not re-checked | screenshot only | Page work. |
| B3 Restart leaves the rig down | **Confirmed**, fix needs care | observed, both cases | The proposed fix would write over the running rig's files. See 2.4. |
| B4 recovering a side part costs the sound | **Confirmed** | from code (`restart_amp` exists at `supervisor.py:746`) | Half of it disappears if qpwgraph goes (X1). |
| B5 frozen Sushi takes 9.3 s to restart | **Confirmed, overstated as a live risk** | observed: 8.1 s here | SIGSTOP is a test, not a failure that happens. A simpler fix exists. See 2.5. |
| B6 nothing stops the laptop sleeping | **Confirmed, understated** | from code (no inhibitor anywhere) | The likelier failure is idle auto-suspend, not the lid. See 2.6. |
| B7 one MIDI read error ends the pedals | **Confirmed** | from code (`midi_listener.py:1551-1556`, `1700-1708`; `agent.py:4812-4826`) | Fix is right. |
| B8 wrong words | **Confirmed** | from code for the two "dry" messages (`rig.py:680`, `plugins.py:977`, and a third at `supervisor.py:829`); observed for the stale `last_error` | The "dry" strings are in Python files, so they need not wait for the page. |
| B9 a hung agent is never restarted | **Confirmed** | from code (`Type=simple`, no `WatchdogSec`) | A watchdog makes G9 worse unless G9 is fixed first (X3). |
| B10 xrun storm is an amber tile only | Not re-checked | | Page work. Low. |

Two corrections to B's table, neither changing a finding:

- **"NAM missing from plugins/" is marked observed.** The start and the
  warning were observed. The silence could not have been: the stand-in amp
  exists whether or not the plugin does. The silence is from code.
- **"Append `tail -5 sushi.log`" would tail the wrong file.** See G7.

### C: audio and latency

| Id | Verdict | How checked | Notes |
|---|---|---|---|
| C1 quantum 256 → 128 | **Stale comment confirmed; gain needs the real rig** | from code (`rig.py:76-78` cites a 512 headroom; the fixture and `MANIFEST.md:483` show 128) | See 2.7. |
| C2 overlap and tighten the start | **Confirmed, benefit understated, order depends on X1** | from code (`qpwgraph.py:34,139,258`); start and restart times observed | See 2.8. |
| C3 octave voice 62–65 ms late | Not re-run | | The owner's ear decides. |
| C4–C9, C11, C12 | Not checked | | All need the real rig, as the report says. |
| C10 Sushi's gRPC on all interfaces | **Confirmed, badly understated** | observed, and the fix observed working | A safety and security fault, ranked tenth as "marginal". See G1. |
| C13 rtlat plays one period of its chirp | **Confirmed** | from code (`tool/spikes/live_rig/rtlat.c:199-203`) | The validation against a fake ALSA was not re-run. |
| The loopmeas method | Not re-run | | Sound by construction. The procedure was skimmed, not validated. |

### A: debt and waste

| Id | Verdict | How checked | Notes |
|---|---|---|---|
| A1 CI never runs the rig's Python or elkpy | **Confirmed, understated** | `ci.yml` read; `pip index versions elkpy` on 3.13 offers 1.3.0, which fits the report | CI also runs a different Ubuntu and PipeWire from the rig. See G3. |
| A2 doctor checks the wrong patchbay | **Confirmed** | from code (`doctor.py:1435`); a `doctor` run on 1 Dec named `rig.qpwgraph` | |
| A3 whole-rig read every second | **Confirmed** | from code; 0.15–0.18 s per read observed | Do not slow the poll before B2c and B2d land (X2). |
| A4 qpwgraph is the link daemon | **Confirmed** | from code | Decide this early, not last (X1). One more cost: G14. |
| A5 visualiser on by default | **Confirmed, understated for playing** | from code (`rig.js:3711`) | Ten seconds after the last touch it covers the status. Belongs to the UI rebuild's visualiser step. |
| A6 two lifecycle modes | Plausible, not re-checked | | Owner's decision. |
| A7 `sys.exit` on the recorder's writer thread | **Confirmed** | from code (`_numpy.py:18-25`, `recorder.py:497`) | Small, and it makes a take stop silently. Worth doing early. |
| A8 loose pins | **Confirmed** | `pyproject.toml` read | |
| A9 stale docs and claims | **Confirmed** | 13 files cite `REAL-RIG.md`; it is tracked nowhere on master | Those documents are on an unmerged review branch. |
| A10 `agent.py` is 12,681 lines | **Confirmed** | `wc -l` | Agree it waits. |
| A11 what step 14 removes | Not re-checked | | The UI rebuild's own business. |
| A12 stand-in teardown | **Confirmed** | from code (`ui_fake.py:1368-1389`) | The cause of the `_detach` warning is still unproven, as the report says. |
| A13 copied fixtures | **Confirmed** | 19 copies counted | |
| A14 browser tests are most of CI | **Confirmed** | the last two CI runs on master took about 44 and 46 minutes (GitHub's API) | Its fixes touch browser tests: after the UI rebuild. |
| A15 no CI caching | **Confirmed** | `ci.yml` read | Safe now: it touches only the workflow. |
| A16 retired v1 code | Partly re-checked | `selftest` has no command | Owner's decision. |
| A17 dead functions | **Confirmed** | grep re-run: the five named have one hit each; `/live/undo` has no client in the page or the CLI | |
| A18 unused settings and features | **Confirmed** | no committed rig has a `midi:` section; `config/setlists/` is not on master | Flag only, as the report says. |

**None of the findings is wrong.** Two are understated (B6, C10), one is
overstated as a risk (B5), and four fixes need changing (B2b, B2d, B3, B5).

---

## 2. Where the reasoning needs changing

### 2.1 B1: the dry fallback

- **It will work.** The base patchbay already holds the direct links, and
  qpwgraph leaves an extra link alone.
- **The hazard is real and named in the code.** `amp.py` warns that the
  direct and amped routes live together give "the dry guitar under the amped
  one". Restarting the amp must remove the dry links first, and a test must
  hold that order.
- **Level.** A dry DI into a chain set up for an amp will not be the amp's
  level. It is more likely quieter than louder, and the master's limiter
  caps it. The owner should hear it once before it is trusted.
- **It is an exception to principle 9** (the supervisor does not heal). The
  report says so. qpwgraph already heals links silently today, so the
  principle is already bent; this bends it loudly.

### 2.2 B2b: fix it in the agent

The report adds the fault in the page (`rig.js` `agentProblems` and
`brokenView`). The agent already computes `rig.children[x].alive`. Have the
agent report a dead child of an adopted rig as a supervisor problem. Every
screen already shows supervisor problems, so no page file changes, and it can
land now.

### 2.3 B2d: the agent already knows

`GET /rig/load` answered `nodes: []` and `missing: ['sushi']` while
`/health` was green (observed). The reader exists (`top.py`). The fix is to
raise that as a problem in `/health`, not to write a new check. It should
also say when the graph's driver or quantum is not what the rig asked for
(G10).

### 2.4 B3: do not call `prepare_rig` before `down`

- `prepare_rig` **writes** the compiled config and the patchbay into the run's
  directory (near `rig.py:262`). Called before a refused restart, it would
  overwrite the files the playing rig was started from.
- **Simpler:** a check that compiles and wires without writing. Split
  `prepare_rig` at the write, and call the first half from
  `restart_plugins_refusal`, which today swallows every compile error on
  purpose (`rig.py:188`).
- **"Bring the previous rig back" does not work for a restart.** A restart is
  the same rig name, so the failed attempt has already overwritten the old
  compiled config. It would need the old config copied aside first. With the
  refusal in place it buys little: leave it out.

### 2.5 B5: shorten the wait, skip the detection

- A frozen process is what `kill -STOP` makes. A real Sushi fault is a crash,
  which the rig already handles in one press.
- The proposal adds a detector (process state `T` or `D`, or a timed-out
  read). **Simpler:** give Sushi one second of SIGINT, then SIGKILL. A healthy
  rig stopped in 0.32 to 0.42 s here (observed), and restarts after a
  SIGKILL came up clean (observed, here and in the report).
- Keep the long wait for the recorder, which has stems to close.
- **Needs the real rig:** how long the real Sushi and Carla take to stop
  politely under load.

### 2.6 B6: idle suspend is the likelier failure

- The report tests the lid. While you play, nobody touches the laptop, so
  the desktop sees it as idle. A desktop on battery suspends an idle laptop
  after a set time. Whether JACK audio counts as activity is **not known
  here; needs the real rig**.
- `doctor`'s `lid` check does not look at idle suspend, the screen lock, or
  the battery.
- **The proposed inhibitor may be refused.** Blocking the lid switch needs a
  permission that an active desktop session has and a background service may
  not. If the agent runs from the systemd unit, the inhibitor must be checked
  from there. **Needs the real rig.**
- Rank this with B1 and B3, above B5 and B7.

### 2.7 C1: the headroom probably shrinks with the quantum

`MANIFEST.md:483` records period and headroom as 512/512 at quantum 2048 and
128/128 at quantum 256. So they followed the quantum down once already.
That makes the report's larger saving (about 8 ms) the likelier one.
**Inference; needs the real rig.**

### 2.8 C2: the gain is silence, and it depends on the links decision

- The report counts the saving against time-to-"Up". For a restart, Sushi is
  not even started until qpwgraph's 1.5 s wait ends, so that wait is 1.5 s of
  **silence** in every restart and every switch by restart. That matters more
  than the report says.
- **But** if the agent makes the links itself (A4), qpwgraph's wait vanishes
  and the overlap is wasted work. Do the poll tightening now and leave the
  overlap until A4 is decided.
- Time-to-sound was not measured by either look, only time-to-"Up".

---

## 3. Gaps

Ranked by risk to playing.

**G1. The engine is open to the network.** *Observed.*
- Sushi's gRPC listens on `0.0.0.0:51051` and its OSC on UDP `0.0.0.0:24024`,
  with no password. From a non-loopback address the gRPC port was open.
- Anyone on the same Wi-Fi can change any parameter, mute the rig or raise a
  gain, without touching the agent.
- **The fix was tried here:** with `--grpc-address=127.0.0.1:51051 --no-osc`
  the rig started, read, wrote and played; the port was closed from outside
  and the UDP listener was gone.
- `sushi-rig agent --phone` opens the page to the network with no password
  (`reach.py:181` says so). That is a choice, but on a venue's Wi-Fi it means
  anyone can press Stop.
- Carla's OSC port (22752): **needs the real rig**, `ss -ltnup | grep 22752`.

**G2. Idle suspend, the screen lock and the battery.** See 2.6. Nothing
reports the battery, and a flat battery is total silence. A power-saver
profile on battery is a likely source of dropouts. *Needs the real rig.*

**G3. The review ran on a different PipeWire from the rig.** *From the repo's
own records.*
- The laptop is Ubuntu 26.04.1 with PipeWire 1.6.2
  (`docs/reference/dependencies.md:10`). `HANDOFF.md` says 24.04.
- CI's container, the first review and this one all ran Ubuntu 24.04's
  PipeWire 1.0.5.
- So every "observed" about PipeWire (clients surviving its restart, link
  remaking, `pw-top`'s output) is observed on the wrong version. The
  project has been bitten by exactly this before: `principles.md` records a
  tidy `pw-top` fixture that did not match the real thing.

**G4. An update can break the rig overnight.** *Not looked at by the review.*
A PipeWire, WirePlumber or kernel update can rename a port or a profile, and
the machine file then matches nothing. Nothing records the versions of the
last good run or warns when they change.

**G5. Backups.** *From code.*
- Saving writes the rig file and a snapshot under `.sushi-rig/saves/`. It
  never commits and never pushes (`saves.py`: "committing stays the
  player's").
- Only on the laptop: unsaved-to-git rigs, the save snapshots, setlists,
  takes (`~/sushi-rig-takes`), `plugins/` (untracked, with a hand-built amp
  plugin), the Sushi binary, and the system settings the rig depends on.
- There is no way to rebuild the laptop from the repository alone, and no
  written restore.

**G6. Cold boot to playing.** *From code.* The systemd unit is marked "not yet
installed", so the agent is started by hand in a terminal. Nothing starts the
last rig. The steps from power button to sound were not counted.

**G7. Sushi writes its real log to `/tmp/sushi.log`.** *Observed: 265 KB
there, from this container's runs since 1 Dec.*
- The rig never passes `--log-file`. The file the agent names on a failed
  start, `<run>/logs/sushi.log`, holds only Sushi's terminal output: 145
  bytes here.
- The useful lines of a failed start are in `/tmp/sushi.log`, which no
  message mentions. It is shared by every run and never trimmed.

**G8. An emergency restart can be refused over unsaved work.** *Observed: a
restart here answered 409 after one unsaved change.* When the sound is gone,
a question about unsaved work is in the way. And a crash loses those changes
anyway: the agent keeps a log of every change (`/live/log`), but nothing
replays it after a restart.

**G9. After the agent restarts, it no longer holds the rig.** *From B's own
table, row 7; no finding covers it.* It adopts the rig but cannot see
crashes, and refuses an amp model change as `not_held`. Every agent restart,
including one a watchdog would cause, leaves the rig half-watched until a
full restart.

**G10. Clock, rate and stray audio.** *From code.* `doctor` checks the
driver, the quantum and the rate, but only when run. The page never says if
another device takes the clock mid-session, which this project has seen
before (the webcam, `MANIFEST.md`). Nothing checks that desktop sounds are
not routed to the interface, or that USB power saving is off for the iD14
and the FBV.

**G11. A page left open across an update.** *From code.* The page's files
are served `no-cache`, so a reload gets the new ones. But an open page is
never told to reload: nothing compares the page's version with the agent's.
A phone left on the stage screen keeps running old code against a new agent.

**G12. Two controllers.** *Not tested by the review.* The lock is per browser
(#138), so an unlocked phone can stop a rig the laptop shows as locked. One
stray press of pedal C mid-song switches rig, with a gap if it is by
restart.

**G13. No list of what cuts the sound.** Restart, a switch by restart, an amp
model change and Stop all do. Nothing gathers them, so nothing guards them
together in Play.

**G14. The rig kills every qpwgraph by name.** *From code:*
`pkill -x qpwgraph` (`qpwgraph.py:187`). If the owner has qpwgraph open to
look at the graph, a start closes it.

**G15. The supervisor's watch has no guard.** *From code*
(`supervisor.py:1033-1046`). B mentions it in row 8, but it has no finding
and no place in the order. One exception in a sweep would end crash
detection without a word.

**What neither look ran:** Python 3.14, the agent under systemd, a real
WirePlumber, a real Carla, any real hardware.

---

## 4. Where fixes in different reports collide

**X1. The links.** B1 (dry fallback), B2e (check every link), B4 (restart
qpwgraph alone), C2 (overlap qpwgraph's wait), A2 (doctor's patchbay), A4
(drop qpwgraph) and G14 all change the same code. `HANDOFF.md` puts A4 last.
If A4 is a yes, B4's qpwgraph half, C2's overlap and G14 are wasted work, and
B1 and B2e are written twice. **Decide A4 before any of them.**

**X2. The `/live` poll.** It is the only thing today that notices a hung
Sushi. A3 slows it from 1 s to 5 s. Do B2c and B2d first, or a hang takes
longer to show, not shorter. A3's held connection also shares the timeout
code B2c changes.

**X3. Watchdog and adoption.** B9 has systemd kill a hung agent. The new
agent adopts the rig without holding it (G9). So B9 before G9 trades a frozen
page for a rig nobody is watching.

**X4. A sleep inhibitor is a new child.** B6 adds it to the rig's group. If
it dies, the supervisor would report a crashed child and the page would offer
Restart, for something that never touched the sound. It must be a child whose
exit is a warning, never a fault.

**X5. Quantum and measurement.** C1 halves the time budget per cycle. The
visualiser's tap (A5) and the load reading (C8) both add work to that cycle.
Settle A5 and C8, and make dropouts visible (B10), before trying 128.

**X6. CI before refactors.** A1 makes CI run the rig's Python and elkpy. A3's
held connection and A10's split should come after it, not before.

**X7. Refusing and falling back.** B3 makes a restart refuse when a rig
cannot be built. B1 makes a start with a missing amp model go ahead dry. Both
are right, and they must use the same words for "the rig plays on".
