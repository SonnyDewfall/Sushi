# sushi-rig: tech debt, waste and simplicity (review A)

Reviewed `origin/master` at `bb2eba4` (PR #309 merged), read-only, from a detached worktree.
Nothing in the repository was changed. File:line references are to that commit.

How claims were checked:
- "Unused" means a `grep -w` over `tool/src`, `tool/tests` and `tool/spikes` found only the definition.
- JS reachability comes from a call graph of `app.js` and `rig.js` built with comments stripped. Roots are the old screens' frames and renders against `deskFrame`/`renderDesk` plus the top-level code. It is approximate, and the code it does name was spot-checked.
- Timings come from GitHub's job API for run 47242076536/47242076474, a CI log with timestamps, and local runs (Python 3.13.18, aiohttp 3.14.5, playwright 1.65.2).
- Local runs:
  - the non-UI fast suite: 6162 passed, 29 skipped, 6 min;
  - `tests/test_ui_desk_rig.py` four times;
  - 72 rig.js unit tests;
  - one out-of-repo pytest plugin experiment on the stand-in teardown.

## Ranked summary

Ranked by risk to playing first, then by cost.

| id | finding | risk to playing | cost |
|---|---|---|---|
| A1 | CI never runs the rig's Python (3.14) or its elkpy (1.3.0) | medium | S |
| A2 | `doctor` and the page's `/doctor` check `Patchbay/rig.qpwgraph`, a v1-layout file the rig never loads | medium | S |
| A3 | Every open page reads the whole rig over gRPC once a second, on a new elkpy controller each time | medium (CPU on the audio laptop) | S for the poll, M for the connection |
| A4 | qpwgraph, a Qt desktop app, is the link daemon | medium | L |
| A5 | The visualiser is on by default on the audio laptop, with its own realtime tap | low to medium | S |
| A6 | Two lifecycle modes: the agent's held supervisor, and the CLI's forked one with `--direct` | low | M |
| A7 | Inconsistent error handling, including `sys.exit` in library code reached from the recorder's writer thread | low | M |
| A8 | Dependencies pinned loosely where behaviour depends on the version | low | S |
| A9 | Stale docs and claims: false "NOT VERIFIED" notes, missing cited docs, dead paths in machine and rig files | low | S to M |
| A10 | `agent.py` is 12,681 lines, one class of about 8,900; the seams already exist | low | M |
| A11 | `app.js` and `rig.js`: what step 14 makes dead (~3,500 lines of JS, ~20k lines of tests), what blocks it, and the seams | low | M (L for step 14 itself) |
| A12 | Stand-in teardown (`ui_fake.Served.close`) can leave a server running; the unraisable `_detach` warning | none | S |
| A13 | Test infrastructure: leaked threads, a fixture copied into 19 files, four stand-in harnesses | none | S |
| A14 | Browser tests are 86% of CI time and run three times per push; 335 pure rig.js tests each build a full stand-in agent | none | S to M |
| A15 | CI: no caching, Node 20 actions, the container job reruns every browser test | none | S |
| A16 | Retired v1 and panel paths still shipped: commands, modules, compat code, configs, patchbays | none | M |
| A17 | Dead functions and an endpoint with no client (grep-verified) | none | S |
| A18 | Settings with one value ever used, and features with no committed user (flag only) | none | S |

Appendix B lists every moving part between the page and the sound.

---

## A1. CI never runs the rig's Python or its elkpy

**What**
- `.github/workflows/ci.yml:13` runs the fast suite on Python 3.11 and 3.13. It installs `tool[dev,audio,agent,capture,midi,ui-test]`, without `live` (elkpy), so every elkpy-guarded test skips there.
- The container (`ci/Dockerfile`) runs on Ubuntu 24.04's Python 3.12 with `live` unpinned, which resolves elkpy **1.4.0**.
- The rig runs **Python 3.14.4 with elkpy 1.3.0** (`docs/reference/dependencies.md:51,97`).

**Evidence**
- `dependencies.md:51` records real behaviour differences between elkpy 1.3.0 and 1.4.0 (#241: `auto_update_async_command_responses` defaults differ; notices lost).
- The supervisor's docstring (`supervisor.py:33-40`) records an asyncio difference between 3.11 and 3.13 that decides whether the rig dies when the agent stops.
- Nothing runs 3.14.

**Risk to playing:** medium. A regression specific to the agent's Sushi calls or its subprocess and asyncio behaviour on the rig's interpreter reaches the rig untested.

**Cost:** S

**Proposed change**
- Make the matrix `["3.14"]`, plus `3.12` if the floor matters, and add `live` to the fast job's extras. elkpy 1.3.0 installs on 3.14 per `dependencies.md`.
- Pin `elkpy==1.3.0` (see A8), so the container matches too.
- Either drop 3.11, or raise `requires-python` to the versions actually tested.

**What could break:** tests that silently skipped without elkpy will run, and some may fail. That is the point. elkpy 1.3.0 prints chatter to stdout (`live.ELKPY_CHATTER`).

---

## A2. `doctor` checks a patchbay the rig never loads

**What:** `doctor.run` defaults `patchbay_file` to `root / "Patchbay" / "rig.qpwgraph"` (`doctor.py:1435`). The agent's `/doctor`, shown on the page, calls it with no patchbay (`agent.py:2284-2291`). `sushi-rig doctor --patchbay` and `patchbay check` default to the same file (`cli.py:1219,1295`).

**Evidence**
- Every run of a rig of channels generates its own patchbay, `<runtime>/<name>.qpwgraph`. `rig.prepare_rig` (`rig.py:219-264`) says the committed `rig.qpwgraph` "describes the v1 layout: on guitar_vocal it would feed the guitar into input 1 ... and wire the microphone to inputs the rig does not read".
- `doctor`'s fault advice (`doctor.py:525`) is "regenerate it with `sushi-rig patchbay generate`". That command takes only a v1 rig.yaml of tracks (`docs/reference/v1-workflow.md`).
- The machine file says to run `patchbay generate config/src/guitar_vocal.yaml` (`machines/sonny-dewfall-XPS-9320.yaml:17-18`), but `config/src/` no longer exists. It moved to `config/retired/v1/src/`.
- Related, documented in code: the start-up link check never waits for the amp's links (`rig.py:1006-1013`, "That is a bug, filed as #274"). It is mitigated by `amp_live.unmade_amp_links`.

**Risk to playing:** medium. When a channel is silent, the one diagnostic meant for "healthy-looking silence" compares the graph with the wrong file. It can report a fault that isn't real, or miss one that is.

**Cost:** S

**Proposed change:** when a rig is up, check the run's patchbay: `Path(state["config"]).with_suffix(".qpwgraph")`, since `prepare_rig` writes it beside the compiled config. With no rig up, say "no rig, nothing to compare". Then retire `Patchbay/rig.qpwgraph` (see A16).

**What could break:** `test_doctor.py` and `test_patchbay.py` cases that assert on the committed file.

---

## A3. A whole-rig gRPC read every second per page, on a new connection each time

**What:** the page polls `/health`, `/live`, `/live/log`, `/amp`, `/record` and `/undo` every `POLL_MS = 1000` (`app.js:14,662-776`). It also keeps an SSE stream (`/events`) that already pushes every change the agent makes or hears.

**Evidence**
- `GET /live` is "hundreds of Sushi calls" (`agent.py:2988`).
- Each request opens a new elkpy `SushiController` and closes it afterwards (`_connected`, `agent.py:2841-2874`). Building one is "a dozen sub-controllers, an RPC, a thread" (`agent.py:2940-2942`).
- The reason given for keeping the 1 s poll alongside the push is "what the agent cannot see (the OSC panel talks to Sushi itself)" (`app.js:8-13`). That panel was retired (#139, #218).
- MIDI the agent hears is pushed too, with "live" when it moved a parameter (`app.js` `pushed`).
- Concurrent readers are already shared (`_live_shared_read`, `agent.py:2985-3003`), but one page alone is still one full read a second for as long as it is open, on the laptop that is processing audio.
- Also per page:
  - `/rig/load`: about a 1 s `pw-top` run every ~3 s, shared across pages (`agent.py:4237-4258`, `LOAD_MS`);
  - `/rig/reload` every 3 s.

**Risk to playing:** low to medium. This is control-thread and CPU load during a set, not the audio thread. Not measured on the rig.

**Cost**
- S: while the stream is open, poll `/live` at, say, 5 s, and keep 1 s only while the stream is down. `/health` can stay at 1 s.
- M: hold one controller per run in the agent and reconnect on failure, instead of one per request.

**What could break**
- Changes Sushi makes on its own, through its own MIDI CC mappings, would show up to 5 s late. Check that the agent's listener pushes "live" for every mapped CC before relaxing the poll.
- Connection reuse touches the timeout and abandoned-call logic (`_close_when_it_returns`).
- Browser tests that count `/live` reads.

---

## A4. qpwgraph, a Qt desktop app, is the link daemon

**What:** every run starts `qpwgraph -a <run>.qpwgraph -m` as a child (`rig.py:509-523`). qpwgraph makes the graph's links. The agent separately checks them with `pw-dump` and `pw-link -l` (`rig._unmade_link_problems`, `amp_live.unmade_amp_links`), and links the pedals itself (`midi_listener`).

**Evidence of fragility**
- Because of qpwgraph:
  - `SESSION_MANAGER` has to be unset or Qt quits silently (`rig.py:514-523`);
  - the systemd unit must be `WantedBy=graphical-session.target` for DISPLAY (`systemd/sushi-rig-agent.service:52-57`);
  - start-up retries it (`QPWGRAPH_ATTEMPTS`);
  - `qpwgraph_problem` exists.
- "qpwgraph would exit silently, as it is already known to (#14)".

**Risk to playing:** medium. The links are the signal path, and qpwgraph is the one child that depends on the desktop session.

**Cost:** L

**Proposed change:** the agent already generates the full link plan (`patchbay_for`) and can read the graph. Make the links itself with `pw-link` from the same plan, check them, and drop qpwgraph as a child. Keep qpwgraph as a viewer only.

**What could break:** hot-plug re-linking, which qpwgraph's activated patchbay does for free. That would need a watch. Exclusive-mode behaviour. Any doc or test that assumes a qpwgraph child.

---

## A5. The visualiser runs by default on the audio laptop

**What:** `rig.js:3711` has `on: true` by default. After 10 s idle on a window at least 900 px wide, with a rig up, it runs butterchurn WebGL at 30 fps (`VISUALISER.fps`) and starts a `pw-loopback` realtime tap through the agent (`supervisor.tap`, `vistap.py`). It has a lease (`LEASE 30`, `RENEW 10`, `LINGER 180` s).

**Evidence:** there is an xrun safeguard (`visualiserTripped`). I found no measurement in MANIFEST of load or xruns with it running.

**Risk to playing:** low to medium. GPU and CPU are shared with Sushi and NAM, and it adds an extra realtime client attached to the guitar's port.

**Cost:** S

**Proposed change:** default it off while a rig is up, or measure once on the rig (xruns and DSP load with it on and off) and record the result.

**What could break:** the owner's expectation of the screensaver, and `test_ui_visualiser.py` defaults.

---

## A6. Two lifecycle modes

**What:** with the agent running, the agent starts and holds the children (`supervisor.py`). Without it, or with `--direct`, `sushi-rig up` forks `_supervise` (`rig.py:890, 1098-1121, 1283-1350`). It links the pedals once (`_link_pedals_once`, `rig.py:1353`).

**Evidence:** `rig.py:25-31` says "There are two of them since #29". Without the agent, a pedal's blend, mute and bypass don't work (`rig.py:1355-1360`). There are tests for both modes (`test_rig.py`, `test_child_signals.py`, `test_supervisor.py`). Forking from a threaded test process already raises `DeprecationWarning: ... multi-threaded, use of fork()` (`rig.py:1111`, seen in the local run).

**Risk to playing:** low. Two code paths start the rig, and the less-used one plays a reduced rig.

**Cost:** M

**Proposed change:** have `up`, `down` and `restart` always go through the agent, starting it if none is running. Then delete `_supervise`, `_fork_supervisor`, `_link_pedals_once` and `--direct`.

**What could break**
- Using the rig with no agent at all.
- `restart`/`status` against a rig an old forked supervisor started. This is transitional only.
- About a third of `test_rig.py`, and `test_child_signals.py`.

---

## A7. Inconsistent error handling

**What:** in `agent.py`, refusals are raised five ways:
- `_conflict(reason, code)`, 64 call sites;
- bare `raise web.HTTP…(reason=…)`, 78;
- ad hoc `exc.agent_code = …`, 11;
- eight `AgentError` subclasses mapped by middleware;
- `(reason, code)` tuples from `*_refusal` helpers (`save_refusal`, `record_refusal`, `panel_run_refusal` …).

There are 57 `except Exception` in `agent.py`.

**Evidence of one real hazard:** `_numpy.require_numpy` calls `sys.exit` (`_numpy.py:23`). It is called on the recorder's writer thread (`Ring.pull`, `recorder.py:357`). `SystemExit` is not caught by `_drain`'s `except Exception` (`recorder.py:497`), so the thread dies without setting `self._error`. One local run showed exactly this: `Exception in thread recorder-writer ... SystemExit: numpy not found`. That came from a leaked thread, see A13. Other library-level `sys.exit` calls: `dump.py:40-52`, `live.py:1185`, `probe.py:102,327`.

**Risk to playing:** low. Production installs numpy with `capture`, but a take could stop writing without saying so.

**Cost:** M for the agent refusal helper, S for the `sys.exit` calls.

**Proposed change**
- One `refuse(status, code, reason)` helper, with every 4xx and 5xx carrying a code.
- Library code raises an exception, and only `cli.py` exits.
- `_drain` catches `BaseException` for its report.

**What could break:** clients matching on `reason` text. The page uses codes, which should be checked.

---

## A8. Dependencies pinned loosely

**What:** `tool/pyproject.toml`
- `live = ["elkpy", "python-osc"]` is unpinned. The rig and CI already get different elkpy versions (A1).
- `aiohttp>=3.9` has no upper bound. The agent depends on shutdown semantics, and the tests reach into private `site._server` (`ui_fake.py:1358`, `test_agent_events.py:79`).
- `numpy>=1.24` has no upper bound.
- `ruamel.yaml>=0.19,<0.20` is correctly pinned, because `yamlmerge.py` depends on its comment layout. It is fragile, but contained.
- Two YAML libraries (PyYAML for reads, ruamel for round-trip writes) are justified.

**Risk to playing:** low. A fresh `pip install` on the laptop can pick up a different elkpy or aiohttp than CI tested.

**Cost:** S

**Proposed change:** pin `elkpy==1.3.0`, `python-osc~=1.10` and `aiohttp>=3.14,<4`, or add a constraints or lock file. Install it on both the rig and CI.

**What could break:** nothing at runtime. The container image would change from elkpy 1.4.0 to 1.3.0.

---

## A9. Stale docs and claims

**What, with evidence**
- **False "NOT VERIFIED" notes**:
  - `transport.py:123` and `recorder_process.py:67` say "no take has been recorded this way". MANIFEST.md:3366 records the first take that captured audio: `take-20261106-203817`, `take check` ok.
  - `midi_listener.py:76-81` says "Nothing here has heard a real pedal". The machine file records the FBV checked with aseqdump on the laptop (2026-11-22), and #210 tuned the heel by ear.
  - `systemd/sushi-rig-agent.service:9` says "NOT YET INSTALLED ON A REAL MACHINE". Whether it is installed now is unverified.
- **Cited documents not in the repo**: `REAL-RIG.md` is cited as a rule in `app.js:7260`, `rig.js:5357,5855`, `ui_fake.py`, 8 test files and `web-ui.md`. `DESIGN-REVIEW.md` is cited in `rig.js:5692` and others. Neither file is tracked. `DESIGN.md` and `RUNBOOK.md` do not exist in this repo: no file and no reference.
- **Dead paths**:
  - `machines/sonny-dewfall-XPS-9320.yaml:17-18` (`config/src/…`);
  - `machines/loopback-test.yaml:11-13` uses retired `up --rig … --no-tuner`;
  - 10 rig files carry `meta.source: config/src/electric_board.yaml` (moved);
  - `.gitignore:34-36` keeps `catalogue.json`/`state.json` "regenerate with `sushi-rig emit` / `capture`", which are v1 artefacts;
  - `app.js:8-13` gives the retired OSC panel as the reason for the 1 s poll (A3).
- **User guide**: `docs/guide/` is served in-app at `/help` (`guide.py`, `agent.py:11025-11028`). It describes only the rack and stage: 0 to 1 mentions of the desk per page. The screenshots in `docs/guide/img/` and `docs/ui/` are of the old page.
- **`docs/design/IMPLEMENTATION_BRIEF.md`** is correctly labelled as history (`docs/design/README.md`).

**Risk to playing:** low. The false "not verified" notes mislead whoever reads them during a failure.

**Cost:** S for the notes and paths, M for the guide (which belongs with step 14).

**Proposed change:** correct or delete the notes, either commit `REAL-RIG.md` and `DESIGN-REVIEW.md` or drop the citations, and fix the paths. Do not change routing values in the machine files. Only their comments are stale.

**What could break:** `test_docs.py` (8 tests) if it pins wording.

---

## A10. `agent.py`: 12,681 lines, and where the seams are

**What:** `class Agent` spans `agent.py:2136-11079`: about 8,900 lines, 146 sync and 185 async methods. Before it, 1,500 lines of request parsers and undo helpers. After it, 1,600 lines of switch, save, record and rig-file helpers.

**Seams that already exist:** `Agent.app()` (`agent.py:2295-2330`) registers each feature through a `_xxx_routes(app)` method, and each block's handlers follow it:

| block | starts |
|---|---|
| events | 3797 |
| edits (library, add, remove) | 3950 |
| ui | 4203 |
| midi | 5404 |
| switch | 5906 |
| amp | 6359 |
| save | 6999 |
| rigfile | 7365 |
| bin | 7939 |
| setlist | 8166 |
| revert | 8951 |
| undo | 9248 |
| channel load | 9687 |
| channel remove | 9995 |
| reload | 10224 |
| record | 10623 |
| help | 11024 |

Each block's module-level helpers sit at the bottom, for example `switch_*` 11134-11437, `save_*` 11439-11830, `record_*` 11827-12000 and `cc_*` 12145-12260.

**Risk to playing:** low, indirectly: review and regression risk.

**Cost:** M, mechanical.

**Proposed change:** an `agent/` package. `core.py` holds `__init__`, locks, `_connected`, the log, history and events. One mixin module per route block takes its handlers and its bottom-of-file helpers, and `class Agent(CoreMixin, SaveRoutes, …)`. Move code only, with no edits in the same PR.

**What could break**
- Monkeypatches in tests that target `sushi_rig.agent.<name>`. There are many, so re-export them.
- Circular imports between blocks.

---

## A11. `app.js` and `rig.js`: what step 14 kills, what blocks it, and the seams

**Old-page-only code**, from the call graph described at the top:
- **`app.js`: 122 functions, about 3,200 lines**, of 11,220. These include `rackFrame`, `renderRack`, `stageFrame`, `renderStage`, `newRigFrame`, `renderNewRig`, `chainRegion` (112), `drawerRegion` (137), `stripsRegion` (156), `rigsRegion` (106), `pedalsRegion` (101), `recordRegion`, `saveRegion`, `nameField`, `tabsRegion`, `setlistRegion`/`setlistParts`/`songRow`, `songBandRegion`/`bandParts`, `activityRegion` and friends, `brokenRegion`, `ampRegion`/`ampFader`/`stageAmpRegion`, `undoRegion`, `lockButton`, `wiringRow`, `loadPanel` and `removePanel`.
- **`rig.js`: 21 functions, about 310 lines**: `tabMarks`, `unitRow`, `rigSelect`, `lastSaveText`, `stageAmp`, `agentLine`, `activityView`, `setlistActs`, `bandSongs`, `jumpCall` and others. Add the old lock rule `lockRefusal` once its shared callers are converted (below).
- **`style.css`**: 954 of its 1,376 rules have no `desk` in the selector. Some are shared (tokens, knobs, value fields), so roughly half of its ~2,500 lines go. Not counted precisely.
- **Tests**: 33 non-desk `test_ui_*.py` files, about 20,300 lines, most of the ~1,089 browser tests. Keep the ~335 rig.js unit tests that run on a blank page, plus the visualiser, tokens, help, install and cross-site tests. `tests/guide_shots.py` screenshots the old page.
- **The desk reuses a lot of old code**, and that must stay: `knob`, `bindGestures`, `valueField`, `volumeFader`, `cuffTrack`, `pedalPanel`, `setlistApply`, `addPlugin`, `removeUnit`, `deleteRig`, `undo`, `reload`, `placeAmp`, `sendPedal`. That is why the dead share is only about 30%.

**Already dead now**
- `deskTabbables` (`app.js:7685`) has no caller anywhere.
- `R.channelLevels` (`rig.js:759`) is called only by `test_ui.py:619`.

**What blocks the removal**
1. **Phones**:
   - `currentScreen()` sends widths up to 640 px to `stage` (`app.js:11093-11101`).
   - The PWA manifest starts at `/#stage` (`manifest.webmanifest:5`).
   - `index.html:8` says it "opens on the stage".
   - The desk has no phone layout ("narrower ones scroll until the phone's layout comes", `web-ui.md`).
   - Phones that installed the app keep the old start URL until it is reinstalled.
2. **Two lock rules on shared paths**: 19 `R.lockRefusal` calls in `app.js`. Several are inside functions the desk calls: `setMuted` (1627), amp on and add amp (2070, 2080), model (2109), `removeUnit` (3211), the pedal (6121), load and remove channel (6903-7063), move channel (7155), reload (7167, 7184). These all sit on top of the desk's own `playRule`/`playHeld` (`rig.js:5682-5700`). They need converting before `lockRefusal` can go.
3. **`poll()` branches per screen** (`app.js:744-768`), and per-screen updater arrays in `renderOnce`.
4. **The user guide and `/help`** (A9) describe only the rack and stage.
5. **Tests that compare old and new**, for example `test_ui_desk_rig.py:507` `test_start_stop_and_save_make_the_old_pages_calls`, lose their reference half.
6. **The visualiser footer and `screensaver.js`** key off the `on-desk` class (`app.js:11134`).

**Seams after step 14**
- `app.js` already has section rules. With ES modules and no build step (`rig.js` is imported this way already):
  - `net.js`: `request`, `poll`, `listen`, `kick`, `inBackground`, `refresh*`; `app.js:320-916`;
  - `controls.js`: knob, fader, gestures, value field; 917-1329;
  - one module per desk plate: left column (7406), rack (7588), panel (7714), amp and limiter (8812), mix (9252), channel panel (9668), library (9937), panel tabs (10539), Rig plate (10776).
- `rig.js` (7,636 lines):
  - move the visualiser's pure functions (3657-4122, used only by `screensaver.js` and `visualiser*.js`) into the visualiser modules;
  - split the rest by domain: values and controls (72-604), rack and unsaved (605-1358), lifecycle, save and revert (1700-2188), volume, amp and recording (2189-3021), pedals and blend (4150-4696), the desk's rules (5347-7636).

**Risk to playing:** low.

**Cost:** M for the splits, L for step 14.

**What could break:** phone users, if step 14 lands before the desk has a phone layout.

---

## A12. Stand-in teardown: servers left running, and the `_detach` warning

**Where the stand-ins are torn down**
- **`tests/ui_fake.py:1368-1389`**, `Served.close`, used by every browser test and by `test_agent_midi_assign.py` and `test_agent_undo.py`.
- `tests/test_agent_events.py:84-90`, `Served.stop`/`__aexit__`.
- `tests/test_agent_client.py:331-354`, an ad hoc loop in a thread.
- About 60 `TestClient(TestServer(...))` blocks, each closed by its context manager.

**A definite bug (read, and seen once):**

```python
asyncio.run_coroutine_threadsafe(stop(), self._loop).result(10)   # raises TimeoutError past 10 s
self._loop.call_soon_threadsafe(self._loop.stop)                  # never reached
self._thread.join(10)                                             # result never checked
```

If `stop()` takes longer than 10 s, `close` raises. The loop is never stopped, the daemon `ui-agent` thread keeps serving, and nothing else is cleaned up: executor, recorder, temp checkout. aiohttp's graceful shutdown waits up to 60 s for a handler. A run under `PYTHONTRACEMALLOC` hit exactly this `TimeoutError` (`concurrent/futures/_base.py:462`). That is one way a server is "left running between browser tests". A writer left running is also what made `test_take.py:892`'s fsync count flaky ("CI once counted 9"; the test now counts only its own thread's syncs).

**The unraisable warning, reproduced and partly isolated**
- `tests/test_ui_desk_rig.py` showed `Exception ignored in: _SelectorTransport.__del__ … base_events.py:303 _detach … _wakeup … TypeError: 'NoneType' object is not iterable` in 2 of 4 local runs. Each time it came with 4 `ResourceWarning: unclosed transport` warnings, reported against `test_start_opens_the_rigs_and_takes_them_over_from_the_rigs_name`.
- tracemalloc puts the sockets' allocation at `ui_fake.py:1366` (`run_forever`) → `selector_events.py:178` `sock.accept()`. So they are connections the stand-in accepted.
- Mechanism (Python 3.13, `base_events.py:300-310`): a transport still holding its socket when collected calls `Server._detach` from `__del__`. The server's `_wakeup` already ran at close, and set `_waiters = None`.
- **Tried out of repo** (a pytest `-p` plugin replacing `Served.close`):
  - adding `server.abort_clients()` + `wait_closed()` after `runner.cleanup()` did **not** remove the warning;
  - instrumenting showed the server's client set was already **0 after `runner.cleanup()` in every close**.
- So the leaked transports never reached `_clients`. The likely cause is a connection accepted while the site was stopping: Chromium's EventSource reconnects at once when the agent's shutdown closes `/events`, its transport is created after `server.close()`, and `_attach` fails. This is a **hypothesis, not verified**.

**Proposed proper fix (S)**
1. Make `Served.close` total. Run `stop()` with a deadline, and **whatever happens** stop the loop, join the thread, and `assert not thread.is_alive()`. Then:
   - cancel the remaining tasks;
   - `loop.shutdown_asyncgens()`;
   - `loop.shutdown_default_executor()`;
   - close the loop;
   - run the rest of the cleanup in a `finally`.
2. Stop the page first, deterministically. Close the Playwright page or context before `Served.close` (already done in most tests, but not when a test fails midway, since it is not in a `finally`). Then stop the listening site (`site.stop()`) before the app's on_shutdown closes the SSE streams, so a reconnect cannot be accepted mid-teardown. Use a `shutdown_timeout` of about 2 s on the `AppRunner`, so a stuck handler cannot hold teardown for 60 s.
3. Use one harness for everything: `ui_fake.Served`, the `test_agent_events` one and `test_agent_client`'s, built on the same total close.
4. Make leaks fail where they happen (see A13), so the test that leaks is the one named, not the one after it.
   - Add `filterwarnings = ["error::pytest.PytestUnraisableExceptionWarning"]` to `pyproject.toml`.
   - Turn the warning on for unclosed transports.
   - Set `PYTHONTRACEMALLOC=10` in one CI leg.

**What could break:** tests that currently pass with a leak will fail until fixed. A shorter shutdown timeout may cut a deliberately slow handler test.

---

## A13. Test infrastructure: leaked threads and copied fixtures

**Evidence**
- **Leaked threads, seen in the non-UI run**:
  - a `recorder-writer` thread died inside `tests/test_signals.py::test_wav_info_agrees_with_read_wav_on_every_subtype[pcm16]`, which starts no recorder, so a writer outlived the test that started it;
  - `DeprecationWarning: multi-threaded … fork()` at `test_child_signals.py:109` and `rig.py:1111` (`test_rig.py`), because threads from earlier tests are alive;
  - `ResourceWarning: unclosed <socket … type=2>` (UDP) in `test_agent_midi_assign.py::test_a_channel_load_leaves_a_stale_line_on_c_as_it_was`;
  - unclosed files in `test_phone.py`, `test_stereo_check.py` and `test_cli_defaults.py`.
- **A copied fixture**: `_agents_release_their_pools`, an autouse fixture that shuts each `Agent`'s pool, is pasted into 19 test files. Nine files that build Agents lack it (`test_agent_client`, `test_agent_midi`, `test_agent_midi_assign`, `test_agent_setlists`, `test_agent_undo`, `test_tuner`, `test_mute_all`, `test_supervisor`, `test_setlist`) and shut down by hand or not at all.
- **Four stand-in harnesses** (A12).
- **The UI fake's runs look like old v1 runs to the recorder** (no `config` in `describe_up`, `ui_fake.py:566-578`), so desk tests have to route `/record` (`test_ui_desk.py:632-640`). The fake models a state the real agent no longer produces.

**Cost:** S

**Proposed change**
- One autouse fixture in `conftest.py`. It shuts every `Agent`'s pool, then snapshots `threading.enumerate()` before and after the test, joins any new `recorder-writer`, `ui-agent`, `sushi-live*`, `midi-listener` or `sushi-rig-tuner*` thread with a short timeout, and fails the test that left one.
- Delete the 19 copies.
- Give the fake a `config` path.

**What could break:** tests that leak start failing, which is the point.

---

## A14. Browser tests are most of CI time and run three times

**Evidence**
- Job API, run 47242076536: fast-tests (3.11) 42 min, fast-tests (3.13) 43 min. rig-container "Full suite": 44 min 50 s.
- The 3.13 log's progress lines put the non-UI tests at 01:18:07-01:24:17 (**about 6 min**) and the browser tests at 01:24:17-02:00:33 (**about 36 min, 86%**). That is about 2 s per browser test. Locally the non-UI fast suite takes 6 min.
- The ~1,089 browser tests run in all three jobs, on two Python versions and in the container, though they need neither Sushi nor lilv. About 2 h of runner time per push.
- **335 rig.js unit tests** (`def test_…(blank…)`) each get a fresh full stand-in (`blank` → `served` → `Served()`: a temporary frozen checkout, an agent, a thread, a loop) and a new page, only to `import('/ui/rig.js')` and evaluate a pure function. Measured on 72 of them in `test_ui.py`: **2.8 s in test bodies, 31.5 s in setup**.
- Many tests wait on real timers. 30+ `wait_for_timeout`/`time.sleep` calls run up to 2.5 s each; `test_stops_arm_left_alone_is_let_go_by_its_own_time` waits out the 8 s arm (9.2 s). Some files already use Playwright's clock (`test_ui_takes.py`, `test_ui_visualiser.py`).

**Cost:** S to M

**Proposed change**
1. Run browser tests once per push, in one job, with a `browser` marker. The other jobs use `-m "not slow and not browser"`. Keep a collection check so every test runs somewhere (`testing.md`'s rule).
2. Make `blank` module-scoped (one stand-in and one page per module), and reset `localStorage` between tests.
3. Use `page.clock` for the arm, confirm and linger waits.
4. Consider `pytest-xdist` for the browser job. Stand-ins use port 0 and temp dirs; parallel safety is unverified.

**What could break:** order-dependence between tests that share a module-scoped page, and coverage on 3.11 if that is still wanted.

---

## A15. CI: caching and maintenance

**What, with evidence**
- `ci.yml` has no `cache: pip` on `setup-python`, and `playwright install --with-deps` runs apt each time.
- The container is rebuilt from a floating `ubuntu:24.04` with unpinned plugin packages every run. This is acknowledged in the workflow (`rig-container.yml:120-127`); the build took 1 min 44 s.
- `actions/checkout@v4` and `setup-python@v5` trigger "Node.js 20 is deprecated" in the log.
- rig-container's `paths:` include `tool/**` and `config/**`, so in practice it runs on every PR.

**Risk to playing:** none.

**Cost:** S

**Proposed change**
- `cache: pip`, plus an `actions/cache` of `~/.cache/ms-playwright`.
- `docker/build-push-action` with a GHA cache for the two compile stages.
- Bump the actions.

**What could break:** a stale cache masking a dependency change. Key the caches on `pyproject.toml`.

---

## A16. Retired v1 and panel paths still shipped

**What, all reachable today**
- **CLI commands for the retired v1 path** (`cli.py:932-968, 1206-1235, 1271-1282`):
  - `emit` (a rig.yaml of tracks), `convert` (all ten v1 configs were converted, #30), `push`, `capture` (state.json);
  - `patchbay generate` (only from a rig.yaml of tracks);
  - `probes` ("where selftest *would* inject", `commands.md:22`).
- **Modules with no production importer**:
  - `selftest.py` (458 lines): grep finds no importer in `tool/src`, and there is no `selftest` command;
  - `probes.py` (725), used only by `cli.py`'s `probes` and by `selftest.py`;
  - `convert.py` (319), used only by `cli convert`.
- **Upgrade-compat for runs started before #139 and #218** (2026-11-26):
  - `rig.started_with_panel`/`PANEL_CHILDREN` (`rig.py:1512-1530`);
  - `agent.panel_run_refusal`, with call sites at `agent.py:11255, 11738-11773, 11902, 12050, 12391, 12434, 12459`;
  - the `409 v1` refusals (`agent.py:275, 7023, 11768-11773, 11897-11911`);
  - `amp_live.KNOWN_PANEL` (`amp_live.py:27-71, 163-182, 433`);
  - `state.RETIRED_CHILDREN` (`agent_client.py:249-262`, `patchbay.py:860-875`, `rig.py:52`);
  - `rigfile.RETIRED_META`;
  - `R.RETIRED_KEYS` (`app.js:136-141`);
  - hidden no-op `up` flags `--rig`, `--headless` and `--no-tuner` (`cli.py`, `argparse.SUPPRESS`).
  - All of these only matter for a rig started before the upgrade and still playing, or a browser that never loaded the page since.
- **`nulltest` and `verify` still handle v1 `.json` configs** (`cli.py:499-582, 797`).
- **Files**:
  - `config/retired/` (224 KB) and `config/archive/` (148 KB, which nothing reads: `save.py:16`);
  - `Patchbay/rig.qpwgraph` (v1 layout, see A2);
  - `Patchbay/Default.qpwgraph` and `Test_1.qpwgraph` ("hand-made, not read", `repository-layout.md:31-33`; only a spike's RESULTS mentions them);
  - `tool/examples/rig.example.yaml` (a v1 rig.yaml).
- **Tests of these**: `test_convert.py` (39 tests), `test_selftest.py` (28), `test_probes.py` (47), plus panel and v1 refusal cases in 14 files (`test_rig.py` 5, `test_agent_record.py` 4, `test_agent_save.py` 4 …).
- **`tool/spikes/`** (1.5 MB, 109 files): only two files are read by tests (`live_rig/live-paths-1.json`, `live_rig/stereo_check.py`). The rest is research record.

**Risk to playing:** none.

**Cost:** M

**Proposed change**
- Delete the compat code and the hidden flags.
- Delete `convert`, `push`, `capture` and `probes` with their modules and tests.
- Decide whether `selftest` is going to be wired into a command (#49) or moved to `tool/spikes`.
- Move `config/archive` and `Default`/`Test_1.qpwgraph` out of the tree (git history keeps them).
- Make `patchbay generate` and `patchbay check` take a rig of channels, or remove them.

**What could break**
- Recovering a retired tone. It would need `git checkout` of the file, or keeping `config/retired/v1` plus `verify`'s `.json` support.
- `emit_rig` is shared with the compiler. Only the CLI's rig.yaml-of-tracks entry is v1.

---

## A17. Dead functions and an endpoint with no client

**No caller anywhere** (src, tests, spikes):
- `plugins.binaries_on` (`plugins.py:427`)
- `profile.save_profile` (`profile.py:592`)
- `render.runs_detune` (`render.py:635`)
- `stereo.copy_entry` (`stereo.py:186`)
- `deskTabbables` (`app.js:7685`)

**Called only by tests:**
- `R.channelLevels` (`rig.js:759`)
- `amp.relative_model` (`amp.py:160`)
- `analysis.channel_balance` / `safety_findings` / `estimate_latency` / `frequency_response` / `null_test` (`analysis.py:135, 272, 519, 634, 581`)
- `live.move_live_processor` (`live.py:1008`)
- `live.remove_live_track` (`live.py:1475`; production removes a channel by restart, and the spike uses it)
- `probe.parameter_units` (`probe.py:354`)
- `reach.bind_problem` (`reach.py:298`)
- `rigfile.is_rig_file` (`rigfile.py:347`)
- `rigfile.apply_to_chains` (`rigfile.py:2867`)
- `profile.driven_value` (`profile.py:338`)
- `signals.pink_noise`/`impulse`, and `selftest`'s `measure_*`/`*_findings`, which are reached only via `selftest` (A16)

**An endpoint with no client:** `POST /live/undo` (`agent.py:2314, 3529`). The page uses `POST /undo` (#209, `rig.js:4702`). The CLI never calls it. Tests reference it 73 times, and `docs/reference/agent.md:54-55` documents it. The underlying `_live_undo` is shared with `/undo`'s live step, so only the route and its `skip` protocol are extra.

**Risk to playing:** none.

**Cost:** S. Deleting the function and its tests; `/live/undo` means moving 73 test references to `/undo`.

**What could break:** spike scripts that import `remove_live_track`. Scripts outside the repo, which I could not check.

---

## A18. Settings with one value, and features with no committed user (flag only)

**From the 16 committed rigs** (tally of every key):
- `host.samplerate: 48000` in 15 of 16 (one omits it). Any other value is refused (`rig.RATE`, `transport.plan_for_run`), so the key cannot vary.
- `amp.plugin: nam` in 14 of 14.
- Channel `width: mono` in 21 of 21. Stereo-input channel support is never used.
- `strip` is `{gain: 0.833333, pan: 0.5, mute: 0.0}` in all 16.
- `master.output: monitor-out` in 16 of 16, plus `kind: rig` and `schema_version: 1`.

**Features with no committed user**
- **No committed rig has a `midi:` section**, so pedal A, B, the expression pedal, wah, toe and any Program Change map are assigned in none. Only C (Next) and D (Mute all) are used, through the machine file's `job:`. This is a large feature (`midi_listener.py` 1,784 lines; `test_agent_midi_assign.py` 1,953; `test_agent_midi.py` 1,934). The owner's laptop may hold uncommitted rig changes; **unverified**.
- **`config/setlists/` does not exist on master.** `.gitignore` ignores only its `.deleted/`, so a setlist would normally be committed. Unverified on the laptop.
- **The `mpd218` controller** is in both machine files (`sonny-dewfall-XPS-9320.yaml`, `loopback-test.yaml`) and is used by no rig. **Flagged only**: no change proposed to machine-file values.

**Proposed change:** none to routing. Consider
- making `host.samplerate`, `strip` and `master.output` optional with defaults and leaving them out of writes;
- dropping stereo-input channels if they will never be used. Ask the owner first.

**Risk to playing:** none.

---

## Appendix B. Every moving part between the page and the sound

| part | what it is for | needed? |
|---|---|---|
| agent (aiohttp, systemd user unit, `Restart=on-failure`) | owns the rig and serves the page | yes |
| agent `ThreadPoolExecutor` (`LIVE_WORKERS = 8`, `agent.py:2220`) | blocking elkpy calls | yes; fewer would do with one held connection (A3) |
| new elkpy controller per request (`_connected`) | isolation per request | could become one per run (A3) |
| supervisor watch task, every 0.2 s (`supervisor.py:104, 1033`) | notices crashed children (waitpid) | yes; cheap |
| group holder process (`HOLDER`, `supervisor.py:110`) | leads the process group so `down` signals all | yes |
| qpwgraph child | makes the graph's links | replaceable (A4) |
| `start_qpwgraph` attempts and link wait (`QPWGRAPH_ATTEMPTS`, `wait_for_links`) | qpwgraph exiting silently | goes with A4 |
| Sushi (`pw-jack ./sushi`) | the chain | yes |
| Carla + NAM (`pw-jack carla`), OSC from the agent, knob replay | Sushi cannot set NAM's model | yes, given that constraint |
| recorder child (`sushi-rig recorder`, Unix socket) | takes; idle it builds no engine | yes, optional |
| recorder writer thread, polling every quantum (5.3 ms) when idle, fsync every 2 s | writes stems | yes; an Event would replace the poll |
| MIDI listener thread (`port.read`, 0.25 s) | footswitch jobs, blend, bypass | yes |
| Sushi's own MIDI input, linked by the agent | sweeps and volumes Sushi maps | yes; a second MIDI path by design |
| tuner reader (10 Hz on a 2 s lease, own executor) | GxTuner readout | yes; only while a page asks |
| visualiser tap (`pw-loopback`, realtime, 30 s lease, 180 s linger) + butterchurn at 30 fps | screensaver | optional (A5) |
| SSE `/events` (1 s idle check, 15 s heartbeat, 0.25 s gap) | pushes changes | yes |
| page poll, 1 s: `/health`, `/live`, `/live/log`, `/amp`, `/record`, `/undo` | state | `/live` at 1 s is redundant with SSE (A3) |
| page `/rig/load` (~1 s `pw-top` every ~3 s, shared, `LOAD_SHARED` 1.5 s) | load and xruns | could slow down or run only when shown |
| page `/rig/reload` every 3 s, `/setlists` every 3 s while shown, `/amp/models` every 30 s | File changed, lists | fine; throttled |
| page tick 250 ms (elapsed take time), meters 100 ms while recording | display | fine |
| `doctor` on demand: one `pw-dump` | diagnosis | yes, but the wrong patchbay (A2) |
| CI: 3 × ~42 min (A14), container rebuild | gate | browser tests once |

## Not verified

- How the leaked transports in A12 are created. The accept-during-shutdown explanation is a hypothesis; `abort_clients` was tried and did not fix it.
- Which test leaks the `recorder-writer` thread (A13). It was seen once, in a later test.
- Load from the `/live` poll and the visualiser on the real rig (A3, A5). Not measured.
- Whether the laptop holds uncommitted rig `midi:` sections or setlists (A18), and whether the systemd unit is installed (A9).
- Whether `pytest-xdist` is safe for the browser tests (A14).
- Old-page-only line counts (A11) come from a regex call graph and are approximate. CSS was not counted per rule.
