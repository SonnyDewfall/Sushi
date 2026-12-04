# Rig review, 4 Dec 2026: the plan

An ordered list of pull requests from the three reports and from
`SECOND-LOOK.md`, which has the evidence for every change of order below.
Nothing here has been built. `HANDOFF.md`'s rules apply in full.

Ids: B, C and A are the reports' findings. G and X are the gaps and the
collisions in `SECOND-LOOK.md`.

## How this differs from the handover's order

1. **The engine's open network port moves from last to second** (C10, G1).
   It is a one-line fix, tried here, for the only fault that lets a stranger
   change the sound.
2. **Sleep moves up beside the amp and Restart** (B6, G2). Idle suspend
   mid-set is likelier than most of what ranks above it.
3. **The links decision comes first, not last** (A4, X1). Five other items
   change the same code and three of them are wasted if the answer is yes.
4. **The amp's dry fallback waits for that decision** (B1). It is the top
   risk after Restart, but writing it before the decision means writing it
   twice.
5. **Four fixes are simpler than proposed** (B2b, B2d, B3, B5).
6. **Nothing touches the page** (`app.js`, `rig.js`, `style.css`,
   `screensaver.js`, the browser tests) until the owner says the UI rebuild
   is done. Those items are gathered in part 3.

Sizes: **S** is under a day, **M** is two or three, **L** is a week or more.

---

## Part 1. Safe to do now

No decision needed, and no page file touched. One PR at a time, in this
order.

### PR 1. Restart never stops a rig it cannot bring back

- **Changes:** split `rig.prepare_rig` into a check that compiles and wires
  without writing, and the write. `restart_plugins_refusal` calls the check
  and refuses with the reason and "Nothing was stopped: X plays on".
- **Closes:** B3 (backend half).
- **Test that fails without it:** `test_supervisor.py`: with a machine file
  that will not parse, and again with a role's port missing from the graph,
  `restart` returns the refusal and the held rig's children are still alive.
  Today both end with no rig (observed).
- **Risk:** a restart meant to cure a broken graph is refused when the
  interface is missing. That is right: nothing could have started. The CLI's
  `restart` shares the code.
- **Size:** S. **Needs you:** no. Worth one try on the rig: unplug the iD14,
  press Restart, and see the rig stay.

### PR 2. Sushi's gRPC listens on this machine only

- **Changes:** add `--grpc-address=127.0.0.1:51051` to Sushi's command in
  `rig.plan_children`.
- **Closes:** C10 (the gRPC half), G1 (the worst of it).
- **Test that fails without it:** `test_rig.py`: the planned Sushi command
  carries the address.
- **Risk:** low. Tried here: the rig started, read, wrote and played, and the
  port was closed from outside. Anything of yours that drives Sushi's gRPC
  from another machine would stop; see question 4.
- **Size:** S. **Needs you:** one start on the rig, on Python 3.14.

### PR 3. The rig holds a sleep lock while it is up

- **Changes:** one more optional child, `systemd-inhibit … sleep infinity`,
  for idle and sleep, and the lid where the desktop allows it. Its exit is a
  warning, never a crashed child (X4). `doctor` gains checks for idle
  suspend and the battery, beside `lid`.
- **Closes:** B6 (backend half), G2 (part).
- **Test that fails without it:** `test_rig.py`: the plan holds the child,
  and it is absent where `systemd-inhibit` is missing. `test_supervisor.py`:
  its exit raises a warning and no crash. `test_doctor.py` for the two
  checks, from captured output.
- **Risk:** the battery drains if a rig is left up. A desktop that holds the
  lid itself ignores it, which `doctor` already detects.
- **Size:** S. **Needs you: yes.** Whether the lock is granted, from a
  terminal and from the systemd unit, can only be seen on the laptop. I will
  send the exact commands.

### PR 4. The pedals come back after a read error

- **Changes:** on a read failure the listener closes the port and reopens it
  after 1, 2, then 5 s. It says so once, then counts.
- **Closes:** B7.
- **Test that fails without it:** `test_midi_listener.py`: a port that raises
  once and then reads; the listener is reading again and `/health` shows no
  failure.
- **Risk:** a port that fails for ever retries every 5 s. Harmless.
- **Size:** S. **Needs you:** the FBV steps in `B-failure.md` section 3,
  when convenient.

### PR 5. The agent says when the rig is not in the graph or a child is dead

- **Changes:** three supervisor problems, all shown already by every screen:
  1. Sushi missing from the audio graph, using the reader `/rig/load`
     already has (B2d);
  2. a dead child of a rig the agent adopted, from `rig.children` (B2b);
  3. the graph's driver, quantum or rate not what the rig asked for (G10).
  Also a guard on the watch task, so an exception is logged and the watch
  restarts (G15).
- **Closes:** B2b, B2d, G10 (part), G15.
- **Test that fails without it:** `test_supervisor.py` and `test_agent.py`:
  a graph reading with no `sushi` node gives a problem within one check; an
  adopted rig with a dead pid gives a problem; a sweep that raises does not
  end the watch.
- **Risk:** a false alarm while a rig is starting or switching. Hold the
  check until the rig is ready, and require two readings in a row.
- **Size:** M. **Needs you:** step 13 of `B-failure.md` (restart PipeWire
  while playing) to see it on PipeWire 1.6.2.

### PR 6. A stuck Sushi is stopped in a second, and noticed in two

- **Changes:** Sushi's stop is SIGINT for 1 s, then SIGKILL; the recorder
  keeps its longer wait. Reads of Sushi get a 2 s deadline; changes keep
  20 s. A read that works clears an old "did not answer" error.
- **Closes:** B5, B2c, B8 (the stale error).
- **Test that fails without it:** `test_child_signals.py`: a child that
  ignores SIGINT is gone within about 2 s. `test_agent.py`: a read against a
  Sushi that never answers returns in about 2 s; a later good read clears the
  error.
- **Risk:** a real Sushi that needs more than 1 s to stop politely is killed.
  PipeWire frees a killed client's ports (observed).
- **Size:** S. **Needs you:** time a normal Stop on the rig once.

### PR 7. A take that stops writing says so

- **Changes:** the writer thread reports any exit, including `SystemExit`;
  library code raises and only the CLI exits. The recording status carries
  the writer's error and lost frames. Record is refused with under a minute
  of space.
- **Closes:** A7, B2f (backend half).
- **Test that fails without it:** `test_recorder.py`: a writer whose pull
  raises `SystemExit` leaves an error in the status. Today the thread dies
  silently.
- **Risk:** low.
- **Size:** S. **Needs you:** no.

### PR 8. Sushi's own log goes with the run

- **Changes:** pass `--log-file=<run>/logs/sushi-engine.log`. A failed start
  quotes the last lines of that file.
- **Closes:** G7, and B's "append the log's tail" item, against the right
  file.
- **Test that fails without it:** `test_rig.py`: the planned command names
  the log; a start whose Sushi exits includes the tail in its reason.
- **Risk:** low. The run's directory is in memory and is cleared at logout.
- **Size:** S. **Needs you:** no.

### PR 9. The wrong words, where they are not on the page

- **Changes:** the three "the guitar is running dry" messages in `rig.py`,
  `plugins.py` and `supervisor.py` say "silent" (until B1 makes them true).
  An orphaned rig that is playing reads as up, not down, in `describe_rig`.
- **Closes:** B8 (the Python half).
- **Test that fails without it:** the tests that pin these strings change
  with them; a new one for the orphaned verdict.
- **Risk:** low.
- **Size:** S. **Needs you:** no.

### PR 10. `doctor` checks the patchbay the rig loaded

- **Changes:** with a rig up, compare against the run's own patchbay. With
  none, say so. Fix the advice text.
- **Closes:** A2.
- **Test that fails without it:** `test_doctor.py`: a run whose patchbay
  differs from `Patchbay/rig.qpwgraph` is judged against its own.
- **Risk:** tests that assert on the committed file change.
- **Size:** S. **Needs you:** no.

### PR 11. CI runs what the rig runs

- **Changes:** add Python 3.14 with the `live` extra to the matrix. Pin
  `elkpy==1.3.0` and bound `aiohttp`. Add pip caching to the workflow.
- **Closes:** A1, A8, A15 (the caching).
- **Test:** the run itself. Tests that skipped without elkpy now run.
- **Risk:** some of those tests may fail. Each failure is then fixed or
  reported, never skipped.
- **Size:** S to M. **Needs you:** no. Question 9 asks about the container.

### PR 12. The stand-in servers always stop

- **Changes:** `ui_fake.Served.close` stops the loop and joins the thread
  whatever happens. One shared fixture replaces the 19 copies.
- **Closes:** A12 (the definite bug), A13.
- **Test that fails without it:** a stand-in whose shutdown is held past the
  deadline is still stopped, and its thread is gone.
- **Risk:** tests that pass with a leak start failing. The `_detach`
  warning's cause stays unproven and is not claimed.
- **Size:** S to M. **Needs you:** no.
- **Note:** `ui_fake.py` is shared with the browser tests. If the UI rebuild
  is touching it, this one waits.

### PR 13. Faster polls at start

- **Changes:** the link poll from 1.0 s to 0.1 s, the gRPC poll from 0.25 s
  to 0.05 s, Carla's from 0.2 s to 0.05 s. The 10 s deadline stays.
- **Closes:** C2 (the polls only; the overlap waits for question 1).
- **Test:** the existing start tests, plus `up` and `restart` timed five
  times before and after, one change at a time.
- **Risk:** low.
- **Size:** S. **Needs you:** the same timing on the rig, since it is
  machine-specific.

---

## Part 2. Needs your decision first

Each is a question with my recommendation. Nothing below starts unasked.

**1. Should the agent make the audio links itself, and qpwgraph become a
viewer only?** (A4, X1)
- *Recommend: yes, as the next thing after part 1.* The agent already builds
  the link plan and checks it. qpwgraph is the one part that needs a desktop
  session, exits silently, and costs 1.5 s of silence in every restart.
- It is the riskiest change here, because the links are the sound. It needs
  an evening on the rig: start, replug the iD14, switch rigs.
- It decides how B1, B2e, B4 and C2's overlap are built. If the answer is
  no, those go ahead on qpwgraph as the reports describe.

**2. When the amp dies, should the guitar fall back to dry by itself?** (B1)
- *Recommend: yes, automatic and loud*, with "Restart amp" as one press, and
  a missing model at start meaning "no amp" with a warning. Built on the
  answer to question 1.
- You should hear the dry level once before trusting it. It is an exception
  to "the supervisor does not heal", and should be written down as one.

**3. Should the recorder and the amp be restartable alone?** (B4)
- *Recommend: yes.* Today a dead recorder costs 2.2 s of silence to fix.

**4. May Sushi's OSC be switched off?** (C10, G1)
- It listens on every interface. Nothing in the agent uses it.
- *Recommend: yes*, unless you drive Sushi by OSC from something of your
  own. If you do, I will bind it to this machine only where Sushi allows.

**5. Install the agent's systemd unit, and should systemd restart a hung
agent?** (B9, G6, G9, X3)
- *Recommend: install it; add the watchdog only after the agent can take a
  rig back fully when it restarts (G9).* Installing is yours to do; I will
  send exact steps.

**6. When the sound is gone, should Restart skip the question about unsaved
work?** (G8)
- *Recommend: yes for a rig that is broken, and keep the question for one
  that plays.* A further step, replaying unsaved changes after a restart, is
  worth an issue of its own.

**7. Latency: try quantum 128?** (C1, C3–C9)
- *Recommend: measure first.* Run `C-latency-procedure.md`, then decide. Do
  PR 5 and the visualiser question (part 3) before trying 128, so dropouts
  are visible (X5). C9 changes the machine file, so it is yours alone.

**8. What may be deleted?** (A16, A17, A18, A6, A10)
- *Recommend: the five functions with no caller (A17) now; everything else
  as an exact list you tick.* Nothing you might use goes without a yes.

**9. Move CI's container to Ubuntu 26.04, to match the laptop's PipeWire
1.6.2?** (G3)
- *Recommend: yes*, if the image is available. Both reviews ran on PipeWire
  1.0.5.

**10. Backups: what, and where to?** (G5)
- *Recommend: a `sushi-rig backup` command* that copies rigs, setlists, save
  snapshots, the machine file and a list of the system's settings to a
  folder you choose. It reads only. Takes are large and are your call.

**11. Should updates to PipeWire, WirePlumber and the kernel be held before
a gig?** (G4)
- *Recommend: a `doctor` check that records the versions of the last good
  start and warns when they change.* Holding packages is a change to the
  laptop, so it is yours.

**12. A password or pairing for `--phone`?** (G1)
- *Recommend: a short code shown on the laptop, typed once on the phone.*
  Not urgent on your own hotspot; needed on anyone else's Wi-Fi.

---

## Part 3. Waits for the UI rebuild

These touch `app.js`, `rig.js`, `style.css`, `screensaver.js` or the browser
tests. None starts until you say the rebuild is done.

| What | Closes |
|---|---|
| A 4 s timeout on page requests, "last heard N s ago", controls greyed | B2a |
| "Restart failed" with a reason and a Start button | B2g, B3 (page half) |
| The page's own wrong words | B8 (page half) |
| `/live` polled every 5 s while the event stream is up; one held Sushi connection in the agent | A3 (after PR 6, X2) |
| The visualiser off by default while a rig is up, or measured once on the rig | A5 |
| A box when dropouts keep rising | B10 |
| A lamp for sleep and battery | B6 (page half), G2 |
| The page asks for a reload when the agent's version changes | G11 |
| Browser tests run once per push; the pure `rig.js` tests share one stand-in | A14 |
| A guard on what cuts the sound in Play, and on a stray pedal C | G12, G13 |

---

## What I need from you on the rig

In order of use. Each comes as exact steps when its PR is ready.

1. PR 2: one start on Python 3.14.
2. PR 3: whether the sleep lock is granted, and what an idle laptop on
   battery does mid-song.
3. `ss -ltnup | grep 22752` with a rig up: is Carla's OSC port open to the
   network?
4. The hardware rows in `B-failure.md` section 3, when you have an evening.
5. `C-latency-procedure.md`, before question 7.
