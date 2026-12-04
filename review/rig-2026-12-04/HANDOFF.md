# Rig review, 4 Dec 2026: handover

This brief is for an agent picking up the rig review's fixes. Read all of it
before starting. The three reports beside it are the evidence. This file says
what to do with them, in what order, and under which rules.

## What this is

sushi-rig is a headless guitar rig. It runs Elk Sushi 1.3.0 on the owner's
laptop (Dell XPS 9320, Ubuntu 24.04). It uses PipeWire and its JACK layer, an
Audient iD14 interface, a Line 6 FBV pedalboard over MIDI, and an amp model
(NAM) hosted in Carla. qpwgraph makes the audio links.

`tool/` is the Python package `sushi-rig`. It contains:

- the **agent**, an aiohttp server the page talks to (`agent.py`);
- the **supervisor**, which starts and watches Sushi, Carla, qpwgraph, the
  recorder and the links (`supervisor.py`, `rig.py`);
- the CLI;
- the web page in `tool/src/sushi_rig/ui/static/` (`app.js`, `rig.js`,
  `style.css`).

`MANIFEST.md` is the log of past work.

The review was run read-only against master `bb2eba4`. The software was real:
Sushi 1.3.0, PipeWire's JACK layer, qpwgraph, the agent, the supervisor, the
recorder, and the page in Chromium. Stand-ins replaced the iD14, the FBV and
Carla/NAM.

| File | What it holds |
|---|---|
| `B-failure.md` | What happens when each of 14 parts fails, during play and at start. Findings B1–B10. Section 3 has the owner's hardware test steps. |
| `C-audio-and-latency.md` | The audio path hop by hop, plugin latencies, why start takes 2.1–2.4 s, the validated latency method, and candidates C1–C13. |
| `C-latency-procedure.md` | Written for the owner: how to measure the real round trip with a loopback cable. Hand it to them; don't run it. |
| `A-debt-and-waste.md` | Tech debt, waste and simplicity. A ranked table at the top, findings A1–A18, and an appendix listing every moving part. |
| `shots/` | Screenshots from the failure tests in B. |

Every finding has file:line references, evidence, risk, cost (S/M/L), a
proposed change and what could break. Line numbers are as of `bb2eba4`; check
them against current master before editing.

## The owner's rule for failures

**The sound is the last thing to go.** A failed amp, recorder, page, network
or pedal should leave the guitar playing. The page should say what failed and
what to do. Nothing should need a full restart that could be avoided.

## Order of work

Do one PR at a time, in this order unless the owner says otherwise. Each item
names the finding that has the detail.

**Tier 1: the sound stays up and the page tells the truth.**

1. **B3**, cost S: Restart can take the rig down and leave it down.
   - Compile the rig and check its wiring *before* `down`.
   - If the start still fails, bring the previous rig back.
   - Give the phone's "Restart failed" band a reason and a Start button.
2. **B1**, cost M: the amp exits and the guitar goes silent, not dry.
   - When Carla/NAM exits, link the guitar dry and say so loudly.
   - Allow the amp to restart on its own after a crash.
   - Treat a missing model file at start as "no amp" with a warning, instead
     of refusing the rig.
   - B already showed that a manual dry link brings the sound back, and that
     qpwgraph leaves that link alone.
3. **B5**, cost S: go straight to SIGKILL for a Sushi that doesn't answer,
   instead of SIGINT 3 s, then SIGTERM 3 s.
4. **B7**, cost S: reopen the pedals' MIDI port after a read error. Today one
   error turns the pedals off until a full restart.
5. **B6**, cost S: hold a `systemd-inhibit` sleep lock while a rig is up. Show
   the lid check on the page.
6. **B2**, cost S each, as separate small PRs:
   - a 4 s timeout on page requests, with "last heard N s ago";
   - dead child processes shown on every screen;
   - a short read deadline for Sushi;
   - a check that Sushi is still in the PipeWire graph;
   - a periodic check of every expected link;
   - the recorder's write error, such as a full disk, shown in its status.
7. **B8**, cost S: correct the wrong words, including the two "the guitar runs
   dry" messages.

**Tier 2: start time and waste.**

8. **C2**: start Sushi and Carla during qpwgraph's 1.5 s survival wait, then
   tighten the polls: links 1.0 s → 0.1 s, gRPC 0.25 s → 0.05 s, Carla OSC
   0.05 s. Keep the 10 s deadline. Time `up` and `restart` five times before
   and after, one change at a time.
9. **A3**: poll `/live` about every 5 s while the event stream is up, instead
   of every 1 s. A3 also proposes reusing one Sushi connection instead of a new
   elkpy controller per request (cost M).
10. **A2**: `doctor` and `/doctor` check `Patchbay/rig.qpwgraph`, which the rig
    never loads (`doctor.py:1435`). Check the patchbay the run actually
    generated, and fix the advice text.

**Tier 3: tests and CI.** These carry no risk to playing.

11. **A1**: make CI run what the rig runs, Python 3.14 with elkpy 1.3.0, at
    least in one job. See `docs/reference/dependencies.md`.
12. **A12** and **A13**: fix the stand-in teardown.
    - Make `ui_fake.Served.close` stop the loop and join the thread even when
      shutdown times out.
    - Use one shared harness instead of the cleanup fixture copied into 19
      files.
    - The unraisable `_detach` warning's cause is **not proven**. A has a
      hypothesis; prove it before claiming a fix.
13. **A14** and **A15**: cut CI time. Run the pure rig.js unit tests without a
    full stand-in agent each, and add caching. Don't rerun every browser test
    in the container job.

**Tier 4: needs the owner's decision first. Do not start these unasked.**

- **B4**: restart one part (recorder, qpwgraph, amp) without stopping the
  rest. Cost M.
- **B9**: a systemd watchdog, and installing the unit on the laptop.
- **A4**: replace qpwgraph with links made by the agent. This is the biggest
  simplification, cost L. Do it after B1/B2, which touch the same link code.
- **A16** and **A17**: remove retired v1 and panel code and dead functions. List
  exactly what goes and get a yes first. **Nothing the owner uses is removed
  without asking.**
- **A10**: split `agent.py` along its `_xxx_routes` seams.
- **C1** (quantum 256 → 128) and C5–C12: all are system or repo-constant
  changes. They wait for the owner's measurements from
  `C-latency-procedure.md`.
- **C3**: the octave voice's 62–65 ms latency. This is a tone choice for the
  owner.
- **C9**: the Pro Audio profile. It changes port names and therefore the
  machine file. Only the owner can approve that.

## Working alongside the UI plan

A separate stream of work is finishing a 17-step UI rebuild on the same
repository (steps 13–17: the phone layout, the switch-over that removes the
old page, words and pictures, skins, and the visualiser). Those steps change
`app.js`, `rig.js`, `style.css`, `screensaver.js` and the browser tests.

- Until the UI plan is finished, stick to items that don't touch the page:
  B3's backend half, B1, B5, B7, B6, C2, A2, A1, A12/A13, A14/A15.
- Leave B2's page parts, B8, A3 and the page half of B3 until the UI plan has
  merged. Step 14 removes the old page, so "every screen" will mean the desk
  and the phone only.
- Before each PR, fetch master and check whether it moved under you.

## Rules

These are the owner's standing rules for this repository.

**Git**

- Branches are `claude/<name>` off `origin/master`, one PR at a time.
- Never `git pull` on a feature branch. Never rebase, amend or force-push.
- No bare `git stash`. No empty commits.
- Merge only when CI is green **and** a review of the diff has happened.
- No model names in any repo file. No branch names in `MANIFEST.md`.

**Tests**

- Never skip, xfail, quarantine, weaken or loosen a test to get green.
- Each fix comes with a test that fails without it.
- Run pytest in the foreground, in chunks of under about 9 minutes each.
- From `tool/`, install with
  `pip install -e ".[dev,audio,agent,capture,midi,ui-test]"`. The fast suite
  is `python -m pytest -q -m "not slow"`. The browser tests are the slow part.
- Never `pkill -f`. Kill only by a pid you recorded, and stop everything you
  start in the same turn.

**The rig and the machine files**

- **Machine files (`machines/`) and the MixiD/iD14 routing values are never
  changed or "corrected" without the owner's yes.** Read them only.
- Never install or upgrade anything on the rig.
- Anything that needs the real hardware (iD14, FBV, lid, a real Carla crash)
  goes to the owner as exact steps. Don't claim it tested.

**The page**

- Plain files, no build step.
- Decisions live in `rig.js`, with unit tests.
- Labels are 1–2 words in sentence case, with detail in `title`.
- Keys are 44 px.
- Nothing moves: see the `assert_holds` tests.

**Honesty**

- Verify before asserting. Say what is untested.
- Mark each claim **observed**, **from code** or **needs the real rig**, as
  the reports do.

## What needs the owner

- **The latency numbers.** They run `C-latency-procedure.md` with a loopback
  cable and paste back the results. It changes no machine files and no
  routing; its temporary links vanish when it exits.
- **The hardware failure rows.** They follow the steps in section 3 of
  `B-failure.md`: unplug the iD14 or the FBV, close the lid, crash a real
  Carla, load a bad model.
- **Decisions.** Everything in tier 4.

## Reporting back

For each PR:

- what it fixes, and the finding's id;
- how it was tested;
- what is still untested;
- anything the owner has to do on the rig.

When a tier is done, record each finding's outcome (fixed with its PR,
skipped and why, or not needed) in `OUTCOMES.md` beside this file.
