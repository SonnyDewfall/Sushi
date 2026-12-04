# How the rig fails: review B, 4 Dec 2026

Master at `bb2eba4`, read with `git show` and run from a detached worktree
(`/home/user/worktrees/review-b`, removed at the end). Nothing in the repository
was changed.

The owner's rule: **the sound is the last thing to go.** A failed amp, recorder,
page, network or pedal should leave the guitar playing. The page should say what
failed and what to do. Nothing should need a full restart that could be avoided.

---

## 0. What ran here, and what did not

**Real:**
- Sushi 1.3.0, from the AppImage CI uses;
- PipeWire 1.0.5 and its JACK layer (`pw-jack`);
- qpwgraph 0.6.2;
- the real agent and supervisor (master);
- the real recorder process;
- the `clean` rig, compiled by the real compiler with plugins/ assembled from Ubuntu's packages;
- the page in Chromium (Playwright), on a phone-sized screen (stage) and a laptop-sized one (rack and desk).

**Stand-ins**, because this is a cloud VM with no sound card, no MIDI and no NAM:

| On the owner's rig | Here |
|---|---|
| iD14 inputs and outputs | Two JACK clients: `fakeguitar:out` (a 110 Hz sine) and `fakemon:in_FL/in_FR`, which logs the peak of every 100 ms. "Sound" below means that log reads above 0.01. |
| Carla + NAM | A JACK client named `NAM` (`Input` → `Output`, ×0.8) that answers on Carla's OSC port 22752, put on `PATH` as `carla`. It exercises the supervisor's real amp path and the real patchbay. It is not Carla. |
| The FBV | None. Sushi's ALSA sequencer is stubbed with the repo's own `tool/spikes/tuner/alsa_seq_standin.c`, since there is no `/dev/snd/seq`. |
| The machine file | My own file in the scratchpad naming the stand-in ports, symlinked as `machines/vm.yaml` in the throwaway worktree. The owner's machine file was only read. |
| WirePlumber | Not running: it would not stay connected in this container. PipeWire assigned its dummy driver to the clients itself. Device hot-plug and driver hand-over are therefore not modelled. |
| Realtime scheduling | None. |

The setup took about 25 minutes. Every row marked **observed** was done against
this setup by killing or stopping a process by its recorded pid, dropping a link
with `pw-link -d`, dropping packets with an iptables rule (removed afterwards),
or recording onto a 3 MB tmpfs.

The fast tests for the supervisor, the MIDI listener and the Broken band also
pass on master: `test_supervisor.py`, `test_child_signals.py`,
`test_midi_listener.py` and `test_ui_broken_meters.py`, 295 passed in 66 s.

### Timings measured here

| What | Time |
|---|---|
| A child's crash in `/health` | 0.1–0.6 s (watch interval 0.2 s) |
| Silence after the amp died | ≤ 0.5 s |
| Full Restart, healthy Sushi | 2.3–2.4 s of silence (matches REAL-RIG.md) |
| Full Restart, Sushi frozen (SIGSTOP) | **9.3 s**: SIGINT 3 s, then SIGTERM 3 s, then SIGKILL (`procs.py:27`) |
| Page first says anything about a frozen Sushi | **21 s** (`LIVE_TIMEOUT = 20.0`, `agent.py:648`) |
| qpwgraph remaking a dropped link | ≤ 0.2 s (one silent 100 ms window) |
| Restart refused for a bad machine file | 0.34 s, **with the rig left down** |

---

## 1. The table

**Sound:** whether the guitar keeps sounding. **Recovery:** auto, one press, or
full restart (≈2.4 s of silence, and a 409 asking to discard unsaved work if
there is any).

### 1. The iD14 (unplugged, or not seen by PipeWire)

**During play** — *observed with a stand-in; needs the real rig.*
- **Now:** I stopped the stand-in's ports for 4 s and brought them back. qpwgraph remade every link and the sound came back on its own. While the ports were gone, `/health` said only the amp link `fakeguitar:out -> NAM:Input` was not made, so the page showed **"Amp not wired"**. On the real rig the iD14 is also the graph's clock: losing it hands the graph to another driver, and the profile may come back renamed (`patchbay.py:1-20`). Neither is modelled here.
- **Sound:** none, which is unavoidable with no interface.
- **Page:** "Amp not wired", which is misleading. With no amp, nothing at all.
- **Recovery:** automatic if qpwgraph is alive. If it is dead, a full restart.
- **Should:** say "Audio interface not found (Audient iD14)" and that the rig will relink when it is plugged back in.
- **Smallest fix:** a check of the machine file's ports in the agent's periodic look (B2e).

**At start** — *observed.*
- **Now:** `up` refuses with "cannot be wired on this machine: role 'guitar-in': no live port … is the interface connected" (`rig.py:257`). The page has words for this (`rig.js:7245`). A **Restart** pressed while the interface is out stops the playing rig first and then refuses (B3).
- **Sound:** none.
- **Page:** the refusal, with advice.
- **Recovery:** plug it in, then Start.
- **Should:** do the same, but never stop a rig in order to refuse its restart.
- **Smallest fix:** B3.

### 2. PipeWire / its JACK layer (restarted, or stalls)

**Stall (SIGSTOP, 12 s)** — *observed.*
- **Now:** 12 s of silence. `/health` was all green and `/live` answered 200 (Sushi's gRPC does not need the graph). `/rig/load` returned `nodes: []`, so LOAD shows "— no rig nodes". Sound came back on SIGCONT.
- **Sound:** stops.
- **Page:** "Up · sound not measured" and LOAD "—". Nothing says the audio graph is stuck.
- **Recovery:** automatic once PipeWire resumes.
- **Should:** say "The audio graph is not running (PipeWire)".
- **Smallest fix:** B2d.

**Restart (SIGKILL, then a new `pipewire`)** — *observed.*
- **Now:** Sushi, the recorder, qpwgraph and the amp all **stayed alive with no ports in the graph**. `pw-link -o` listed nothing of the rig, and nothing reconnected after 10 s. `/health` showed every child alive and no crash.
- **Sound:** **stops for good.**
- **Page:** "Up 3 min", "Amp not wired", LOAD "— no rig nodes". The Broken band blames the amp. A rig with no amp would show no fault at all.
- **Recovery:** full restart (2.3 s, observed working).
- **Should:** notice that Sushi has left the graph and say "PipeWire restarted: press Restart".
- **Smallest fix:** B2d.

### 3. Sushi (crash, hang, xrun storm)

**Crash (SIGKILL)** — *observed.*
- **Now:** `/health` `crashed` within 0.1 s. Its `means` is "there is no sound: every channel runs in it" (`supervisor.py:212`).
- **Sound:** stops. Unavoidable.
- **Page:** "Sushi exited", with the band, Restart and Stop.
- **Recovery:** one press, 2.4 s.
- **Should:** today's behaviour is right. Optionally restart Sushi alone, without stopping Carla, the recorder and qpwgraph.
- **Smallest fix:** B4 (optional).

**Hang (SIGSTOP, 31 s)** — *observed.*
- **Now:** silent for exactly as long as it was stopped. The process was alive and `crashed` was empty. `/live` returned 504 only after 20 s, and the page's whole poll waits on `/live` meanwhile (`app.js:662-700`). Restart worked but took **9.3 s**.
- **Sound:** stops.
- **Page:** "Up · sound not measured" for 20 s, then "Up, but Sushi did not answer: …within 20s".
- **Recovery:** one press, 9.3 s.
- **Should:** say "Sushi is not answering" within 2–3 s, and restart a hung Sushi in about 2 s.
- **Smallest fix:** B5.

**Xrun storm** (the amp client stalled every 20 ms for 6 s; NAM 434 xruns, Sushi 8) — *observed.*
- **Now:** `/health` had nothing. The XRUNS tile turns amber, "rising" (`rig.js:1661`).
- **Sound:** keeps going, with dropouts.
- **Page:** an amber tile only.
- **Recovery:** none needed.
- **Should:** add a problem box when the count keeps rising, saying what helps (close the visualiser, open the lid, check doctor).
- **Smallest fix:** B10.

**At start** — *observed (REAL-RIG.md and here).*
- **Now:** "Sushi exited during startup — see …/sushi.log". Its first cause here was the missing ALSA MIDI.
- **Sound:** none.
- **Page:** "Start failed" and "Start again", with the reason cut to a path.
- **Recovery:** fix the cause, then Start.
- **Should:** put the last lines of sushi.log in the answer.
- **Smallest fix:** S: append `tail -5 sushi.log` to the failure.

### 4. Carla and the amp (crash, model fails to load)

**Crash** — *observed.*
- **Now:** the guitar went **silent** within 0.5 s, with Sushi and the rest healthy. The amp's patchbay sends the guitar only to `NAM:Input` and takes `NAM:Output` into Sushi (`amp.py:259-375`; the live graph confirmed it). With Carla gone, nothing feeds the guitar channel; only the tuner's dry tap remains. `POST /amp/model` is refused with `carla_down` (`amp_live.py:186-190`). Restart is the only way back. A manual `pw-link fakeguitar:out sushi:audio_input_0/1` brought the guitar back at once, and qpwgraph (`-a … -m`) left that link alone.
- **Sound:** **stops (guitar).**
- **Page:** "Amp exited", saying the guitar through the amp is silent, then "Restart the rig to bring it back" (`rig.js:1465`).
- **Recovery:** full restart, 2.4 s.
- **Should:** fall back to a dry link at once and say "Amp crashed: playing DRY", with one press to restart the amp alone.
- **Smallest fix:** B1.

**Crash under an agent that did not start the rig** (after the agent restarted) — *observed.*
- **Now:** `crashed` is empty, and the amp shows only as `alive: false` under `rig.children`. The **stage (phone) and rack (laptop) screens show nothing**: "Up 41 s", AMP "Justin Ch…". Screenshot: `shots/amp-dead-adopted-phone-stage.png`. Only the desk screen's lamp says "Amp: not running" (`rig.js:5466`).
- **Sound:** **stops (guitar).**
- **Page:** **nothing**, on the phone and the rack.
- **Recovery:** full restart.
- **Should:** say "Amp not running", as the desk does.
- **Smallest fix:** B2b.

**Model fails to load** — *from code; needs the real rig.*
- **Now:** at `up`, the model file is only checked to exist (`amp.py:179-206`). A missing file refuses the **whole rig** (`AmpError` from `prepare`, `amp.py:645`), so there is no sound at all. A file that exists but does not load: Carla runs with nothing loaded, which `principles.md` #8 records as "processing silence while looking perfectly healthy". `POST /amp/model` reads the model first (`agent.py` `amp_model_route`, `_amp_shelf.read`); `up` does not.
- **Sound:** a missing model at start means no sound at all. A bad model is probably silent.
- **Page:** a missing model gives "Start failed". A bad one gives nothing.
- **Recovery:** edit the rig file, or start with `--no-amp`.
- **Should:** start without the amp, playing dry, and say why.
- **Smallest fix:** B1 (start side).

**NAM missing from plugins/** — *observed.*
- **Now:** a warning, and the rig starts. The warning says "**the guitar runs dry**" (`plugins.py:977`), and `startup_exit_problem` says the same (`rig.py:679`). It is not true: the guitar is wired only to the amp, so it is **silent**.
- **Sound:** silent (real Carla).
- **Page:** "No amp", with wrong words.
- **Recovery:** full restart.
- **Should:** say "silent", or make it actually dry (B1).
- **Smallest fix:** B1 and B8.

### 5. The recorder (crash, disk full)

**Crash mid-take** — *observed.*
- **Now:** sound unaffected. `crashed` within 0.1 s. The take's stems kept what was written (2.4 s here), and `take check` says it was cut off. `/record` says "unavailable: … POST /rig/restart brings it back".
- **Sound:** keeps going.
- **Page:** "Recorder exited", with the band offering only **Restart**.
- **Recovery:** full restart, so 2.4 s of **silence to fix something that never touched the sound**.
- **Should:** restart the recorder alone, with one press and no gap.
- **Smallest fix:** B4.

**Disk fills mid-take** — *observed* (a 3 MB tmpfs over `~/sushi-rig-takes`).
- **Now:** Record was allowed to start with "3 s left", turned red, with no refusal. When the disk filled, `/record` kept saying `recording` with the time counting up and **no error**. The meters went to nothing, which looks like silence. Only **Stop** said "the recorder stopped early: OSError: [Errno 28] No space left on device" (`recorder.py:496-501`; the status at `recorder_process.py:312` carries no writer error).
- **Sound:** keeps going.
- **Page:** "recording", which is wrong until Stop.
- **Recovery:** Stop.
- **Should:** say "Disk full: recording stopped at m:ss" at once, and refuse a start with under 1 minute left.
- **Smallest fix:** B2f.

**At start** — *from code.*
- **Now:** the recorder is optional (`rig.py:545`). If it fails, `/record` says why.
- **Sound:** keeps going.
- **Page:** the record bar says why.
- **Recovery:** full restart.
- **Should:** be restartable alone.
- **Smallest fix:** B4.

### 6. The links / patchbay (a link dropped)

**Link dropped, qpwgraph alive** — *observed.*
- **Now:** I dropped three links (the monitor pair and `NAM:Output→sushi`). All were remade within about 0.2 s.
- **Sound:** a blip of ≤ 0.2 s.
- **Page:** nothing, and nothing is needed.
- **Recovery:** automatic.
- **Should:** stay as it is.

**qpwgraph dies** — *observed.*
- **Now:** the links it made stayed (10 of 10), and sound continued.
- **Sound:** keeps going.
- **Page:** "Patchbay exited", Restart.
- **Recovery:** full restart, with a 2.4 s gap.
- **Should:** restart qpwgraph alone.
- **Smallest fix:** B4.

**Link dropped while qpwgraph is dead** — *observed.*
- **Now:** the link is not remade. `/health` still says `amp_wiring: wired`; the agent only polls the amp's two links (`amp_live.py:485`, every 10 s).
- **Sound:** **silent for good.**
- **Page:** only the earlier "Patchbay exited". **Nothing says the monitors are disconnected.**
- **Recovery:** full restart.
- **Should:** say "Not linked: sushi → monitors", and remake it.
- **Smallest fix:** B2e and B4.

**At start** — *from code.*
- **Now:** links not made within the wait are a warning, "N link(s) … were not made" (`rig.py:994-1056`).
- **Sound:** maybe none.
- **Page:** "Links not made".
- **Recovery:** check the device.
- **Should:** stay as it is.

### 7. The agent (crash, hang)

**Crash (SIGKILL)** — *observed.*
- **Now:** the rig played on: the children were reparented to init and the holder kept the group (`supervisor.py:33-40`, `KillMode=process` at `sushi-rig-agent.service:35`). A new agent adopts it but does not *hold* it, so crashes are no longer in `crashed`, and changing the amp's model is refused `not_held`. The undo log is lost. The FBV's agent-side jobs (C Next, D Mute all, bypass toggles, blends) stop until an agent is back; Sushi's own `cc_mappings` (volume, wah) go on.
- **Sound:** keeps going.
- **Page:** "Agent not answering", once a fetch fails. Connection refused fails at once.
- **Recovery:** automatic only if the systemd unit is installed (`Restart=on-failure`, `sushi-rig-agent.service:46`). The unit says "NOT YET INSTALLED ON A REAL MACHINE".
- **Should:** be restarted by systemd. After adoption, the dead-child faults should still show (B2b).
- **Smallest fix:** install the unit; B2b.

**Hang (SIGSTOP, 30 s)** — *observed.*
- **Now:** the rig played on. The page **froze on its last answer**: "Up 29 s · sound not measured" stayed for 30 s, and the clock stopped. The page's `fetch` has no timeout (`app.js:322-347`). systemd has no watchdog, so a hung agent is never restarted.
- **Sound:** keeps going.
- **Page:** **nothing. Stale "Up".**
- **Recovery:** kill the agent by hand.
- **Should:** say "Agent not answering (last heard 4 s ago)" within about 3 s, and have systemd restart it.
- **Smallest fix:** B2a and B9.

### 8. The supervisor

**Now** — *observed and from code.* The supervisor is a task inside the agent, so the agent's rows apply. Its holder process was killed (observed):
- the children played on;
- `/health` problems said "the group holder … was killed";
- `rig.running` became **false**, verdict `orphaned`.

So the page's header reads **"Rig down" while the rig plays**. Restart worked. The `_watch` task (`supervisor.py:1033`) has no guard: an exception in `_sweep` would end crash detection silently (from code; not seen).

- **Sound:** keeps going.
- **Page:** "Rig down", which is wrong, plus "The rig's supervisor: …".
- **Recovery:** one press.
- **Should:** read as "Up (orphaned)" and keep watching.
- **Smallest fix:** B8, plus a done-callback on the watch task that logs an exception and restarts the watch.

### 9. The page / browser (closed, or a slow phone)

**Closed** — *from code.*
- **Now:** nothing on the rig depends on a page. The visualiser tap stops after its lease lingers (`supervisor.py` `_tap_tick`), and the recorder's meters disarm (`recorder.py`, METER_LEASE_S).
- **Sound:** keeps going.
- **Page:** none open.
- **Recovery:** none needed.
- **Should:** stay as it is.

**Slow phone** — *from code.*
- **Now:** one poll runs at a time, about 6 requests a second. A slow phone only updates slowly. Writes are serialised (`R.Sender`).
- **Sound:** keeps going.
- **Page:** late, but right.
- **Recovery:** none needed.
- **Should:** show how stale the view is, as in B2a.

### 10. The network (laptop Wi-Fi drops while a phone is the controller)

*Observed, with iptables dropping packets to the agent's port for 45 s.*
- **Now:** the phone page **kept saying "Up 1 min · sound not measured"** for the whole 45 s. No fetch failed, because there is no timeout. Screenshot: `shots/net-drop-phone-stage.png`. A real Wi-Fi drop on the laptop's side behaves like this: the phone's TCP connection gets no answer and nothing errors until the OS gives up, which takes minutes.
- **Sound:** keeps going.
- **Page:** **stale "Up"; the controls look live but do nothing.** Taps queue until the fetch fails.
- **Recovery:** automatic when the network returns.
- **Should:** say "Lost the laptop: last heard 4 s ago. The rig keeps playing; use the FBV", and grey the controls.
- **Smallest fix:** B2a.

### 11. The FBV (unplugged mid-song, sends junk)

**Unplugged mid-song** — *from code; needs the real rig.*
- **Now:** the agent's listener waits for the pedal and re-subscribes when ALSA announces it again (`midi_listener.py:1370-1420`, 1560-1580). "Pedals: not plugged in" appears only if the rig's own map needs that controller. Sushi's link to the pedal goes with the device and is remade on attach. Sushi's own mappings hold their last value: a volume pedal resting at the heel leaves its channel silent, and the page's fader is the way out.
- **Sound:** keeps going, unless it was left at the heel.
- **Page:** "Pedals …" where the rig's map needs it.
- **Recovery:** automatic on replug. **Not verified**: "Nothing here has heard a real pedal" (`midi_listener.py:70-76`).
- **Should:** stay as it is, and also show "FBV unplugged" when only C and D (the machine file's jobs) use it.

**Sends junk / floods** — *from code.*
- **Now:** `decode` drops what it does not understand, presses are debounced at 40 ms, and blends are coalesced. A Program Change switches rigs only on a rig whose map says `programs: rigs`. But any read error, including the sequencer's input overflow (ALSA returns `-ENOSPC`, which alsa-midi raises as `ALSAError`), **ends the listener for good**: `midi_listener.py:1553-1556` and 1707-1708, then `agent.py:4820-4822`, "off until the rig is next brought up or restarted".
- **Sound:** keeps going. A stray C press switches rig, which is a 2.4 s gap if done by restart.
- **Page:** "Pedals: stopped reading …".
- **Recovery:** full restart, so pedals cost sound.
- **Should:** reopen the port after a pause, without touching the rig.
- **Smallest fix:** B7.

**At start** — *from code.*
- **Now:** a pedal that is not plugged in is waited for (#191).
- **Sound:** keeps going.
- **Page:** "absent", shown quietly.
- **Recovery:** automatic.
- **Should:** stay as it is.

### 12. The disk (full, or read-only)

*From code, except the takes, which were observed in row 5.*
- **Now:** the state file, compiled configs and logs are in `$XDG_RUNTIME_DIR` (tmpfs, `paths.py:29-48`), so a full home disk does not stop a start or a restart. Writes that touch the disk refuse and say so: Save is a 500 naming the file (`agent.py:7282-7285`), and rig edits likewise. A read-only disk is the same. Logs in tmpfs are never rotated, so a chatty child could fill `/run/user` and then `write_state` fails. That is theoretical; I did not see it.
- **Sound:** keeps going.
- **Page:** "Not saved: …" for a failed save. The takes are as in row 5.
- **Recovery:** free some space.
- **Should:** show a disk-full warning on the page before Save or Record fails.
- **Smallest fix:** B2f; `space` is already in `/record`.

### 13. The laptop sleeping or the lid closing

*From code; needs the real rig.*
- **Now:** nothing holds a sleep or lid inhibitor while a rig is up; no `inhibit` appears anywhere in `tool/src`. `doctor` reports what the lid does (`doctor.py:1018`), but **the page never reads `/doctor`**. The guide asks the owner to change logind settings by hand (`docs/guide/playing-out.md:213-300`, "None of this is yet tried"). On wake, PipeWire and the USB interface come back, which is probably row 2's restart plus row 1's replug. Unverified.
- **Sound:** **stops** while asleep. On wake, unknown; probably Sushi is out of the graph (row 2).
- **Page:** nothing before sleep. On wake, probably as in row 2.
- **Recovery:** probably a full restart.
- **Should:** never sleep while a rig is up.
- **Smallest fix:** B6.

### 14. A bad rig file or machine file

**At start** — *observed (machine file) and from code.*
- **Now:** a clear refusal with the parse error (`rig.py:209-275`). Nothing starts.
- **Sound:** none.
- **Page:** "Start failed" with the reason.
- **Recovery:** fix the file, then Start.
- **Should:** stay as it is.

**During play, then a Restart** — *observed.*
- **Now:** I broke the machine file and pressed Restart. The rig was **stopped, then `up` refused**, leaving no rig. `restart_plugins_refusal` swallows any compile or wiring error so that `up` can "refuse in its own words" (`rig.py:173-197`, line 188), but by then `down` has run (`supervisor.py:962`). The phone showed "**Restart failed**" with **no button and no reason**: the reason is only in a hover title (`rig.js:3065-3105`; screenshot `shots/restart-failed-phone-stage.png`).
- **Sound:** **stops for good.**
- **Page:** "Restart failed", and nothing to do.
- **Recovery:** edit the file, then Start.
- **Should:** refuse before `down`: "Not restarted: machine file … line 11. The rig plays on."
- **Smallest fix:** B3.

**During a live switch (C, or a Program Change)** — *from code.*
- **Now:** a switch to a broken rig is refused and the playing rig goes on ("Nothing was changed: X plays on", `rig.py:145`). A switch by restart puts the previous rig back if `up` fails.
- **Sound:** keeps going.
- **Page:** "Not switched …".
- **Recovery:** none needed.
- **Should:** stay as it is.

---

## 2. Findings, ranked by risk to playing

### B1. When the amp fails, the guitar goes silent, not dry. Risk: high. Cost: M.

**Evidence:**
- Observed: killing Carla silenced the guitar within 0.5 s while Sushi played on.
- The amp's patchbay links the guitar only through `NAM` (`amp.py:259-375`; `pw-link -l` confirmed it).
- The only way back is a full restart. `/amp/model` is refused with `carla_down` (`amp_live.py:186-190`).
- At start, a missing model file refuses the whole rig (`amp.py:199`, 645).
- Two messages say "the guitar runs dry" when it is silent (`rig.py:679`, `plugins.py:977`).

**Change:**
1. In `Supervisor._sweep`, when the child named `amp` exits and nothing asked it to, link the guitar's port straight to the Sushi inputs that `NAM:Output` fed, with `pw-link`. The base patchbay already holds those links, since `amp_patchbay` derived its rewiring from them. Record that the guitar is playing dry, and make the crash's `means` say "playing DRY (no amp) until the amp is restarted". qpwgraph does not remove an extra link (observed with `-a … -m`).
2. Add `POST /amp/restart`: `restart_amp` with the current model. It already works on a held rig and handles a dead child (`supervisor.py:746`). It must remove the dry links before Carla's links come back.
3. In `prepare`, a missing model warns and starts the rig without the amp, on the base (dry) patchbay, instead of raising.

**What could break:**
- The dry DI level differs from the amp's output, perhaps by a lot. Consider sending the dry signal at a set trim, and have the owner judge it by ear.
- Dry and amped could double if both links are live at once. This is the hazard the docstring at `amp.py:305` warns of, so the order of removal must be tested.
- `test_supervisor.py` and the amp tests that pin "not restarted" and `means` will need updating.
- Principle 9 says the supervisor does not heal. This is a loud fallback, not a quiet one, and it should be stated as an exception to that principle.

### B2. The page says nothing, or the wrong thing, while the sound is gone or the view is stale. Risk: high. Cost: S each.

**a. Hung agent, or the laptop's Wi-Fi drops** (observed both): `fetch` has no timeout (`app.js:326`), so the page freezes on "Up".
- **Change:** give the GETs in `request()` `AbortSignal.timeout(4000)`. Show "last heard N s ago" once a poll is more than 3 s late, and grey the write controls.
- **Could break:** a slow `/live` (B5) would start reading as "agent not answering". Keep the 4 s limit for `/health` and let `/live` run longer.

**b. After the agent restarts, a dead child is shown only on the desk** (observed).
- **Change:** in `agentProblems` and `brokenView` (`rig.js:1525`, 3042), add a fault for each `rig.children[x].alive === false` while the rig is running and no crash record covers it. This is the desk's own rule at `rig.js:5466`.

**c. A frozen Sushi takes 20 s to show** (observed), and the whole poll waits on `/live`.
- **Change:** a 2 s gRPC deadline on reads (`get_engine_info`), separate from the 20 s limit for changes. Or poll `/live` outside the `/health` poll.

**d. PipeWire stalled or restarted shows green** (observed).
- **Change:** in the supervisor's watch, every 2–5 s, check that the node named `sushi` is in the graph and that a cycle counter moves (`pw-top` / `pw-dump`, already wrapped with timeouts in `top.py` and `patchbay.py`). Report it as a supervisor problem: "Sushi is not in the audio graph (PipeWire restarted or stalled): Restart".

**e. A dropped link with qpwgraph dead shows nothing** (observed).
- **Change:** extend the amp's 10 s wiring look to every link in the loaded patchbay (`rig._unmade_link_problems` already does this once at start).

**f. A full disk mid-take shows "recording"** (observed).
- **Change:** put `Recorder.error` and the lost frames in the recording status (`recorder_process.py:312`), and have the record bar say "stopped writing: disk full". Refuse Record under 60 s of space.

**g. "Restart failed" on a phone has no reason and no button** (observed).
- **Change:** show the first line of the reason in the band, and offer Start with the last rig.

### B3. Restart can take the rig down and leave it down. Risk: high. Cost: S.

**Evidence:**
- Observed with a bad machine file; the same happens with the interface unplugged.
- `restart_plugins_refusal` returns None on any compile or wiring error (`rig.py:188`), and `Supervisor.restart` then runs `down` (`supervisor.py:962`) before `up` refuses.

**Change:**
- In the restart refusal, run `prepare_rig` (compile and wiring) against the run's machine file. Refuse with "Nothing was stopped: X plays on" if it fails.
- Also, as the live switch already does, if `up` fails after `down`, start the previous compiled config again.

**What could break:** a restart meant to *fix* a rig whose file is broken is refused. That is right: the file has to be fixed first. The CLI's `restart` shares this code.

### B4. Recovering a part that is not in the sound path costs the sound. Risk: medium-high. Cost: M.

**Evidence:**
- The recorder, qpwgraph and visualiser crashes offer only **Restart** (`rig.js:3100`). That is 2.4 s of silence (observed) and a 409 that asks to discard unsaved tone work (`agent.py:12361`).
- `restart_amp` (`supervisor.py:746`) already shows how to restart one child inside the held group.

**Change:**
- Generalise it to `restart_child(name)` for the optional children: the recorder, qpwgraph (re-run `start_qpwgraph` with the same patchbay) and the amp (B1).
- Add `POST /rig/child/{name}/restart`.
- For rank-4 faults, the band offers "Restart recorder" or "Restart patchbay" instead of "Restart".
- Optionally restart Sushi alone too; qpwgraph relinks its ports (seen with the interface returning).

**What could break:**
- qpwgraph started twice: `start_qpwgraph` already clears a stale one.
- A recorder restarted mid-take: refuse that while a take is recording.

### B5. A frozen Sushi takes 9.3 s to restart, after 20 s of an unchanged page. Risk: medium. Cost: S.

**Evidence:** observed, 9.27 s. The `SHUTDOWN_STEPS` are 3 s of SIGINT, then 3 s of SIGTERM, then SIGKILL (`procs.py:27-31`).

**Change:** when `/live` has timed out, or the process state is `T` or `D`, stop Sushi with SIGKILL after 0.5 s. Use the polite escalation only for a responsive rig.

**What could break:** JACK ports left held after a SIGKILL. PipeWire frees a dead client's ports, and the restarts observed here (after SIGKILL) came up clean.

### B6. Nothing stops the laptop sleeping while a rig is up. Risk: medium. Cost: S.

**Evidence:** no inhibitor in `tool/src`. `doctor` reports the lid (`doctor.py:1018`), but no page shows `/doctor`.

**Change:**
- Plan one more optional child: `systemd-inhibit --what=sleep:idle:handle-lid-switch --who=sushi-rig --why="a rig is up" --mode=block sleep infinity`. It dies with the group on `down`.
- Show doctor's `lid` check as a lamp or box.

**What could break:**
- Battery drain if the owner forgets the rig is up.
- A desktop that holds the lid switch itself ignores the inhibitor (doctor already detects this).

### B7. One MIDI read error turns the pedals off until a full restart. Risk: medium. Cost: S.

**Evidence:** `midi_listener.py:1553-1556` and 1707-1708; `agent.py:4820-4822`.

**Change:**
- On a read failure, close the port and reopen it after 1 s, 2 s, then 5 s, capped. That is not a hot loop.
- Or offer a "Reconnect pedals" button that restarts only the listener, through `_midi_generation`.

**What could break:** a port that fails forever logs every 5 s. Say it once, then count.

### B8. Words that are wrong. Risk: medium (they mislead during recovery). Cost: S.

- "the guitar runs dry" (`rig.py:679`, `plugins.py:977`): it is silent.
- After the holder dies, `running: false` makes the header read "Rig down" while the rig plays (observed). `describe_rig` and `rigStatus` should treat `orphaned` with live children as "Up (orphaned)".
- A recovered hang leaves `last_error` "Sushi did not answer within 20s" up after a successful restart and successful reads (observed). Clear a `kind: live` timeout once a `/live` read works or the rig is restarted.
- After a PipeWire restart, the band blames "Amp not wired" (fixed by B2d).

### B9. A hung agent is never restarted. Risk: low-medium. Cost: S-M.

**Evidence:** the unit has `Restart=on-failure` only and no `WatchdogSec` (`systemd/sushi-rig-agent.service`). The unit is not yet installed on the laptop.

**Change:**
- `Type=notify` and `WatchdogSec=10`, with the event loop sending `WATCHDOG=1` from a 2 s task.
- Install the unit on the rig.

**What could break:** a long blocking call on the loop would now get the agent killed. That is arguably right, and the rig outlives it (observed).

### B10. An xrun storm is an amber tile only. Risk: low. Cost: S.

**Change:** when XRUNS has risen in three samples in a row, add a box: "Dropouts: N in the last 10 s". Name the node `pw-top` blames, and say what helps.

---

## 3. What the owner should do on the rig

Before starting:
- Have the rig up with `clean`, or any rig with the amp, through the agent (the page's Start).
- Have a phone on the stage screen and the laptop on the rack.
- Keep the guitar sounding: a sustained chord, or a looper into the iD14.
- For each step, note how long the sound stops, read the page's words on **both** screens, then press what the page offers and time the gap.
- Have `journalctl --user -u sushi-rig-agent -f`, or the agent's terminal, open.

### iD14

1. **Unplug the iD14's USB mid-chord** and wait 10 s.
   - Note what the page says. Expect "Amp not wired", or nothing.
   - Run `pw-dump | grep -c '"node.name": "sushi"'`: is Sushi still in the graph?
   - Run `pw-top -b -n 2`: which node is the driver now?
2. **Plug it back in.** Does the sound come back by itself?
   - Within how many seconds?
   - Which profile did it come back as? Run `pactl list cards | grep -A2 'Active Profile'` (or `wpctl status`). It should be "Multichannel".
   - Run `pw-link -l | grep -A1 'Audient'`: are the links back?
3. If the sound did not come back:
   - Note it.
   - Run `sushi-rig status` and `sushi-rig doctor`.
   - Then press Restart and time the gap.
4. **Start with the iD14 unplugged.**
   - Note the page's words.
   - Plug it in and press Start again.
5. **Unplug the iD14 and press Restart** (the B3 case). Does the rig end up down?

### FBV

6. **Unplug the FBV mid-song** with the volume pedal half-way.
   - Does the sound stay?
   - What does the page say? Look at Pedals on the rack and the desk.
   - Does `GET /health` → `agent.midi` show `absent`?
7. **Plug it back in.**
   - Do A–D and the pedal work again without a restart?
   - Does `aconnect -l` show the FBV linked to `Sushi:0`?
8. **Unplug it with the volume pedal at the heel.** Is the channel silent? Can the page's fader bring it back?
9. **Junk.**
   - Rock the expression pedal as fast as you can for 30 s, toggling the toe switch.
   - Then press D twice.
   - Does `agent.midi.state` ever read `failed`? Check the journal for "stopped reading MIDI port".
   - Press C once, by accident, mid-song: how long is the gap?

### Lid and sleep

10. Run `sushi-rig doctor` and note `lid` and `wifi-power-save`.
11. **Close the lid for 60 s** while playing, with the phone open.
    - Did the sound stop?
    - Did the phone lose the page?
12. **Suspend on purpose** (`systemctl suspend`), wake, and leave it 30 s.
    - Does the sound come back?
    - Is `sushi` in `pw-dump`?
    - What does the page say?
    - Press Restart if needed, and time it.

### PipeWire, the amp and the agent on the real rig

13. **PipeWire restart:** `systemctl --user restart pipewire pipewire-pulse wireplumber` while playing.
    - Expect silence, with the page showing green (observed here).
    - Confirm, then press Restart.
14. **The amp, with a real Carla:** find Carla's pid in the page's `/health` (`rig.children.amp.pid`) and run `kill <that pid>`.
    - Confirm the guitar goes silent, not dry.
    - Restart and time it.
15. **A bad model:** copy a `.nam`, truncate it (`head -c 1000 good.nam > amp/models/broken.nam`), choose it on the page, and listen. Is it silence, or an error?
16. **The agent:** `systemctl --user status sushi-rig-agent`. Is it installed? Then `kill -STOP <agent pid>` for 20 s.
    - Does the phone say anything?
    - `kill -CONT` it afterwards.

Report each as: sound gap (s), the page's words on the phone, the page's words on the laptop, and what fixed it.

---

## 4. Not tested here, and why

- **Real hardware rows**: iD14 hot-plug, FBV hot-plug and junk, lid and suspend. There is no USB audio, MIDI or logind here. The iD14 rows were approximated with JACK clients that vanish and return, without a driver hand-over.
- **A real Carla and NAM**: not installed. The amp's crash path was run with a stand-in JACK client on the real patchbay and the real supervisor. "Model fails to load" is from code and the project's own notes.
- **WirePlumber**: it would not run in this container. Behaviour that depends on the session manager (device profiles, driver choice after a device leaves) is unknown here.
- **Realtime**: no RT scheduling, so the xrun figures are not the laptop's.
- **The systemd unit**: not exercised (no user systemd here).
- **The CLI's `up --direct` forked supervisor**: not exercised.

Screenshots: `shots/` beside this file.
Probe scripts: `…/scratchpad/rb/` (`fakehw.py`, `fakecarla.py`, `watch.py`, `shoot.py`, `net_page.py`).
