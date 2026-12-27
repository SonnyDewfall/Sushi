# Pedal check: the prompt for the laptop

A short session at the rig for Sonny, the FBV plugged in, that hears what
[MIDI](../reference/midi.md#not-yet-verified-on-the-rig)'s "Not yet verified
on the rig" still lists for the pedals. Pickup day doesn't cover any of it.
Sonny opens Claude Code in a terminal on the laptop, in his home folder, and
pastes the prompt below. It is in the same shape as
[Pickup day](pickup-day.md): what to read, the rules, the steps, and what to
send back. The session writes `~/pedal-check-writeup.md` as it goes.

**What it asks of Sonny:** to press and rock the board, and to say what he
hears. Everything happens on one test rig, `config/rigs/pedal-check.yaml`,
copied from a rig of his with two channels. Each assignment the check makes
is written into that file and no other. The session asks before it writes
the copy, takes his rig down or restarts, and before he presses **C**
(Next), which brings another rig up. Live mode is
read and recorded but not changed, since nothing here records.

**The steps that restart come last**, so a refused restart can't cut the
check short. Step 9's unplug needs no restart, so it comes before them.

**Not in this check:** DX10's bend and Program Change by ear. They need a
note source, so they wait for the pickup.

~~~~text
Help me check my Line 6 FBV Express on my Sushi guitar rig (~/Sushi, the sushi-rig tool, Elk Sushi 1.3.0). The rig's docs list what the pedals do that nobody has heard on the rig yet. This session hears it.

I'm at the laptop with the FBV plugged in and headphones or monitors on. You run things and tell me what to press and what to listen for; I press and tell you what I hear. You write it up as you go.

If ~/pedal-check-writeup.md already exists, an earlier session got part of the way. Read it, tell me where it stopped, and carry on from there.

## Read first
- docs/reference/midi.md: "Not yet verified on the rig" (the list this session closes), "C is Next and D is Mute all (#224)", "A mute is the channel's send bypassed (#210)", "A pedal on a channel's volume", "A pedal blending two channels (#267)" with "Where each channel fades: the cuffs (#222)", "Assigning from the page (#192)" and "Linking the pedals to Sushi (#210)".
- docs/reference/agent.md, "Assigning a pedal": the route, and its **Linked**, **Opened again** and **Heard** paragraphs, which say what `/health`'s `agent.midi` shows.
- docs/guide/playing-live.md: "Pedals", "Assign a pedal", "What each control does, and whether the board is heard" and "Switch to another rig": the desk's side.

## Rules
- Don't change, commit, push, stash or reset anything in ~/Sushi. Your own files (logs, notes) go in ~/pedal-check/. Record `git -C ~/Sushi status -sb` at the start and at the end.
  - One exception: the test rig, ~/Sushi/config/rigs/pedal-check.yaml (step 2). Show it to me before you write it. The check's assignments are written into it, by the agent, and into no other rig's file. If a step would write any other file, stop and tell me. While the file is there it is in the rig order, so Next and Program Change numbers count it. At the end, ask whether to keep it or move it to ~/pedal-check/.
  - A Save may write pedal-check.yaml, and only that file, each time with my yes (steps 7, 8 and 10). Right before any save, by `curl` or by the desk's **Save** key, confirm that `curl -s localhost:8029/rig/reload`'s `rig` is `pedal-check`. Only then run `curl -s -X POST localhost:8029/rig/save`, or ask me to press **Save**. Afterwards, check that the file named is pedal-check.yaml: the save's answer's `file` for the curl, `GET /rig/reload`'s `file` (with `unsaved` 0) for the desk. Never save any other rig of mine. If my own rig has unsaved changes, saving them is mine to do on the desk.
  - My machine file is mine. Nothing in it changes. If it doesn't describe the FBV, stop and tell me.
- Start by checking the rig. Run `sushi-rig status`. If a rig is up, tell me which one, and ask before you run `sushi-rig down`. Before you ask, read `curl -s localhost:8029/rig/reload`'s `unsaved`: `down` has no unsaved-work guard, so if it is above 0, tell me that `down` would lose that many changes, and ask whether I want to save them on the desk first. Only one Sushi runs at a time. At the end, ask whether to bring my rig back up.
- One agent. Before you start `sushi-rig agent`, check whether one already answers: `curl -s localhost:8029/health`. If it does (my systemd service, say), use that one and don't start a second. If you start it, start it once, in the background, with its stderr to ~/pedal-check/agent.log. Its stderr is where the pedal's links and faults are said. For my service, read them with `journalctl --user -u sushi-rig-agent`.
- Live mode. Read it at the start and at the end, with the agent up: `curl -s localhost:8029/live-mode` (`live` true or false). Record it in the writeup both times. Nothing here records, so leave it as it is.
- Moving between rigs. Only steps 2 and 11 change which rig plays, and each asks me first. `sushi-rig up` refuses while a rig is running. A switch goes through the agent: `curl -X POST localhost:8029/rig/switch -d '{"config_name": "<name>"}'`, or on the desk: in **Edit**, press the rig's name on the **RIG** plate, then in the **Rigs** tab press **Switch** beside the rig, and press it again within eight seconds. A switch that has to restart first checks that the next rig would come up. If it wouldn't, it is refused (`409 rig_problem`, "Nothing was stopped"). Quote any refusal in the writeup.
- Unsaved changes. A restart that would drop changes no save has written is refused (`409 unsaved`), and so is a pedal assignment that needs one. The foot presses of steps 5 and 6 count: each is a logged change of the running rig. Quote the refusal and ask me what to do. In steps 7 and 8 the only offer is a Save of pedal-check.yaml (above), since a discard there would be a restart in Part 2. Step 10 may also offer a restart with `--discard` (`{"discard": true}`). Never discard unless I say so.
- Processes. Start everything yourself, in the background. Record each pid and stop each by its pid. Never pkill, pkill -f or killall.
- Installing. Install, build or download nothing without asking me first.
- Ears first. A pedal check moves levels. Tell me before anything you do changes what I hear.
- Listen-only to the FBV. Never send anything to it, or to Sushi's MIDI input. Every message in this check comes from my feet. `aseqdump` reading the FBV is fine.
- Reading the agent's JSON: pipe it through `python3 -m json.tool`, or `jq` if it's installed. Use `python3 -c` to pick out a field.
- Privacy. My machine file's name contains my login name. In the writeup, call it "the machine file".
- Save as you go. Update ~/pedal-check-writeup.md after every step, so I can stop at any point.

## Part 1: before anything changes
1. **The checks.**
   - Record the git status, `sushi-rig status` and `curl -s localhost:8029/live-mode`.
   - Run `curl -s localhost:8029/midi`. Record the FBV's controller name (`fbv` in machines/example.yaml), its port, and each control's `sends` (`{"cc": n}`), `kind`, `range` and `job`. Expected: C is `next` and D is `mute-all`; A and B have no job; the pedal is an expression with `range` [20, 127]. Say if any of that differs.
   - From `curl -s localhost:8029/health`, record:
     - `agent.midi`'s `state`, `reason` and `feeds`. If a feed's `reason` or `problem` says "alsa-midi is not installed", the agent can't read pedals and this check can't run. Stop there.
     - `rig.setlist`, present only while a setlist plays: its `name` and `song`. While a setlist plays, C goes to its next song, not the next rig. With no rig up, `rig.kept_setlist` instead: the `rig`, `name` and `song` a start would play on in. `sushi-rig up pedal-check` leaves either, so the end of this check offers it back.
     - `rig.muted`, present only while Mute all is on. A muted master hears nothing, so tell me if it is.
   - Make sure the FBV is in Vol mode, not Wah (the toe switch flips it). In Wah the pedal sends the `wah` control, which nothing here uses.
2. **The test rig.**
   - Ask me which of my rigs to copy. It needs two channels that both play the guitar, neither panned, and an effect on one of them to switch: hard-feelings-octave or reverse-reverb, say. Call its channels X and Y below.
   - Write config/rigs/pedal-check.yaml as a copy of it, with `name: pedal-check`, and its `midi:` replaced by this:
     ```yaml
     midi:
       controller: fbv          # the FBV's name from step 1
       controls:
       - {control: pedal, volume: X}
       - {control: b, mute: Y}
     ```
     Check it with the agent before you show it to me, and before my rig goes down: `curl -X POST localhost:8029/layout/check -d '{"rig": <the rig file as JSON>}'`. It compiles and wires the rig against the machine file as a start would, writes nothing, and says any problem in the compiler's words. Then show it to me.
   - With my yes, take my rig down (asked, per the Rules), then run `sushi-rig up pedal-check`. Check that its stderr says `asking the agent at`, so the agent started it. Record what `up` printed.

## Part 2: on the running rig, with no restart
3. **The agent links the pedal at the start.** Closes "that the agent links the pedal itself, at the start" (the restart, switch and plug-in follow in steps 9 to 11).
   - Read `agent.midi.feeds` in `/health`. Expected: the FBV's feed is `listening`, `link_wanted` true, `linked_to_sushi` true, and `link` starts "linked by the agent". "linked already, not by this agent" means `up` linked it itself (`up --direct`'s once-only link), so the agent's own link wasn't shown. Say which.
   - Run `aconnect -l`. Record the FBV's line, connected to `Sushi`'s port 0 (`listen:in`).
   - Ask me to rock the pedal slowly. Does X follow it, smoothly, with no steps?
4. **The heel is silent.** Closes "that the agent's silence at the heel lands after Sushi's floor, and that a foot come to rest at 14 to 17 is now silent (the heel at 20)".
   - Read X's send with this: `curl -s localhost:8029/live | python3 -c 'import json,sys; p=json.load(sys.stdin)["processors"]["X_send"]; print(p["parameters"]["gain"], p.get("bypassed"))'`.
   - Read the pedal's last value from `/health`'s `agent.midi.seen["fbv"]["pedal"]["value"]`.
   - Ask me to rock from the toe to the heel, fast, five times, coming to rest at the heel each time. After each one, read the pedal's value v from `seen` straight away, then the gain.
     - 0.0 means the agent's silence landed last, which is what is wanted.
     - Anything else is Sushi's own mapping landing after it. Sushi maps CC 0 to 127 over the whole sweep, from 40 dB below X's level to the level, so at rest value v its gain is (level − 40 + 40·v/127 + 120) / 144, normalised. Work that number out from v and X's `level:` in the rig file (0 dB when it has none), and give it beside each reading.
   - Ask me to rest my foot lightly at the heel so the pedal reads 14 to 17, and to say whether X is silent. Record the value and the gain.
5. **A mute is heard.** Closes "that a mute is heard on the rig: the send bypassed silences the channel in the monitors".
   - Tell me first. Ask me to press B. Does Y go silent in the monitors, with X still playing?
   - Read Y's send as in step 4. Expected: `bypassed` true.
   - Read the last entry of `curl -s localhost:8029/live/log`. Expected: `source: "midi"`.
   - Ask me to press B again. Does Y come back?
6. **The Pedals tab, and an assignment made on the desk.** Closes "an assignment made on the page (#192) and heard: one applied live answering the next press, and the Pedals tab's lights following a real board".
   - On the desk, press the **Pedals** lamp on the **STATUS** plate to open the **Pedals** tab. Ask me to press A, then B twice, then D twice (D is Mute all: everything goes silent and comes back), to rock the pedal, and to click the toe switch to Wah and back to Vol. Don't ask me to press C here (step 11 does). Does each control's light come on as it's pressed? Does the pedal's row show its value? Does the device row say **listening**? Record anything that doesn't.
   - Then, on the desk, press **Edit**, and press the round pedal key (the gear) beside the effect on X that you chose in step 2. Ask me to set **On/off** to **A**. What does the message line say?
   - Run `curl -s localhost:8029/midi`. Record `assignments` (A on the effect) and `behind`. Expected: nothing behind, since a footswitch's assignment plays at once.
   - Ask me to press A. Does the effect switch on the very next press, with no restart, and does its light on the desk follow?
7. **Sushi takes a pedal's mapping live.** Closes "that Sushi takes a pedal's mapping live (an assignment answered `how: "live"` for a volume or a sweep, and the pedal following it with no restart)".
   - Ask me to put the pedal at the toe and leave it there, so X stays at its level once the pedal leaves it.
   - Tell me what it will do first: it writes pedal-check.yaml, moving the pedal from X's volume to Y's. Then run `curl -s -X POST localhost:8029/rig/midi/assign -d '{"control": "pedal", "volume": "Y"}'`. Record the whole answer. Expected: `how: "live"`, with `change.moved` saying the pedal came from X's volume.
     - If it is `409 unsaved`, quote it: it would need a restart, and steps 5 and 6's presses are unsaved. Offer me a Save of pedal-check.yaml only (the Rules), then assign again.
     - If it is `how: "restart"`, quote `why` and don't restart now. Y's volume then plays only after step 10's restart. Skip this step's listen below, all of step 8 (its blend starts from Y's volume) and step 9's "Does Y follow it", and carry on with step 9's other checks. After step 10, whose last bullet is this step's listen, do step 9's "Does Y follow it", then step 8, then step 11.
   - Run `curl -s localhost:8029/midi`. Record `behind`. Expected: `midi` false.
   - Ask me to rock the pedal. Does Y follow it, with X still at its level? Then ask me to come to rest at the heel. Is Y silent? (B's mute is on Y as well; it and the volume shouldn't fight.)
8. **A blend, and its cuffs.** Closes "a blend's crossfade heard (#267): even through the sweep, and how its latency feels against the old mapping's, which ran in the engine".
   - On the desk, in **Edit**, press **More** under X's fader on the **MIX** plate. Under **Pedal**, set **Blend** to the pedal and **With** to Y. The pedal moves off Y's volume. Read `curl -s localhost:8029/midi`, and record its `assignments` and `behind`. Expected: nothing behind.
   - Read `/health`'s FBV feed. Expected: `link_wanted` false, since a blend is the agent's and Sushi maps nothing of the pedal now.
   - Ask me to sweep heel to toe, slowly, then fast. At the heel I should hear X alone and at the toe Y alone. Is it even all the way, with no dip or jump in loudness in the middle? Ask me how its response feels against step 7's volume, which ran in Sushi itself.
   - The cuffs (#222): ask me to move the pedal to the middle and leave it there. Then ask me to drag one of X's cuffs (beside its fader) a long way. Does the sound change at once, with the pedal not moving? Then press **Even**, beside **Swap** in X's **More** panel.
   - Put the pedal back on Y's volume. Ask me to come to rest at the heel first: there the blend has X at its level and Y silent. Tell me what the assignment will do (it writes pedal-check.yaml, moving the pedal from the blend to Y's volume), then run `curl -s -X POST localhost:8029/rig/midi/assign -d '{"control": "pedal", "volume": "Y"}'`. Record `how` (a `409 unsaved` is handled as in step 7), and read X's send gain, which should be back at its level. Read the FBV feed. Expected: `link_wanted` and `linked_to_sushi` true, and `link` "linked by the agent", since the re-plan wants the link again.
     - If it is `how: "restart"`, quote `why` and don't restart for it. The next restart plays it: step 10's, or step 11's switch back when this step runs after step 10. Its link checks, and anything that needs the pedal on Y's volume, wait until then.
9. **Unplugged and plugged in again.** Closes "that the agent links the pedal… when it is plugged in" and "that a pedal plugged in or unplugged is announced by ALSA as `AlsaPort` expects". It also watches the port being opened again after a read failure on a real sequencer, if one happens. That can't be made to happen on purpose.
   - Ask me to unplug the FBV's USB cable. Read the FBV feed and the agent's stderr. Expected: `state` `waiting` (this rig needs it). On the desk, the **Pedals** tab says **waiting**. Record `read_failures` and `reopen_in`.
   - Ask me to plug it back in. Without restarting anything, read the feed again. Expected: `listening`, and `linked_to_sushi` true with `link` "linked by the agent". Run `aconnect -l` again.
   - Ask me to rock the pedal. Does Y follow it with no restart?
   - Record the agent's stderr lines from the unplug to now, exactly. If any says a read failed, record whether the port read again, and `read_failures` after.

## Part 3: the restarts, last
10. **A restart.** Closes "that the agent links the pedal itself… after a restart", and the restart half of "how long a step that restarts takes".
    - Read `curl -s localhost:8029/rig/reload`'s `unsaved` first. If it is above 0, tell me that the foot presses and changes since the start count as unsaved changes, so a plain restart is refused (`409 unsaved`). Offer me a Save of pedal-check.yaml, or `sushi-rig restart --discard`, and do whichever I say yes to.
    - Ask me before the restart. Start this logger in the background, record its pid, and stop it by pid straight after: `while :; do echo "$(date +%T.%N) $(curl -s -m 1 localhost:8029/health | python3 -c 'import json,sys; a=json.load(sys.stdin)["agent"]; print(a["busy"], a["busy_detail"])')"; sleep 0.25; done > ~/pedal-check/restart-timing.log`.
    - Run `time sushi-rig restart` (or `time sushi-rig restart --discard`, with my yes). Record what it printed, and the time.
    - From the log, give how long `busy_detail.silent` was true. Ask me how long the sound was gone, by ear.
    - Read the FBV feed. Expected: linked by the agent. Ask me to rock the pedal: does Y follow it?
11. **A step by C that restarts, and a switch back.** Closes "that the agent links the pedal itself… after a switch", and "how long a step that restarts takes".
    - From `/health`'s `rig.setlist` and the `rigs` list in `GET /midi`, say where C goes: the rig after pedal-check by file name, or a setlist's next song. Ask me before I press it: that rig will play.
    - Start the logger from step 10 again, writing to ~/pedal-check/step-timing.log. Ask me to press C once. Stop the logger by its pid once the rig is playing.
    - Read the last entry of `/live/log`. Expected: `op: "rig"`, `source: "midi"`. Record its `args`, whose `how` says `live` or `restart`. Give the silence from the log, and ask me for it by ear.
    - Read `/health`'s FBV feed on that rig. It links the pedal only if that rig's own map gives the pedal a volume or a sweep. Record what `link` says.
    - Ask me before switching back to pedal-check. Then, timed: `time curl -s -X POST localhost:8029/rig/switch -d '{"config_name": "pedal-check"}'`. Record its `how`, then the FBV feed. Expected: linked by the agent. Ask me to rock the pedal: does Y follow it?
    - If neither C's step nor the switch back restarted, say so. Step 10's restart is then the only restart timed.

## At the end
- Ask whether to bring my rig back up (the one that was up at the start), and whether to keep config/rigs/pedal-check.yaml or move it to ~/pedal-check/. If a setlist was playing at the start, or kept with no rig up, bring it back with `sushi-rig up <rig> --setlist <name> --song <song>`, from what step 1 recorded, in place of a plain `up`. Ask first, and before the `down` that comes before it, read `unsaved` as the Rules say.
- If you started the agent and a rig is up at the end, ask whether to leave the agent running: the pedals need it.
- Read live mode again and record it. Nothing here should have changed it.
- Stop everything you started, by pid, and say so.

## What to send back
Write ~/pedal-check-writeup.md with:
- The facts at the top, as a short list, each with the midi.md bullet it closes:
  - whether the agent linked the pedal at the start, after the unplug, after the restart and after the switch, and what `link` said each time;
  - the heel: the five gain readings against Sushi's floor, and whether a foot resting at 14 to 17 was silent;
  - whether B's mute silenced Y in the monitors;
  - whether the Pedals tab's lights followed the board, and whether A, assigned on the desk, worked on the next press;
  - whether the pedal's move to Y's volume was `how: "live"`, and whether Y then followed it;
  - how the blend sounded through its sweep, how its response felt against the volume's, and whether a cuff moved with the pedal at rest was heard at once;
  - what the unplug and the plug-in did: the feed's states, and the agent's stderr lines;
  - any read failure, and whether the port read again;
  - how long the restart and the step took: from the logs, and by ear.
- Each step: the commands run, the answers (in full, or the part that matters), what I heard, and whether it worked.
- Every error and refusal, quoted exactly.
- What wasn't tried, and why.
- What I chose at the end: my rig back up or left down; pedal-check.yaml kept or moved; live mode at the start and at the end.
- What's in ~/pedal-check/, and `git -C ~/Sushi status -s` from before and after.

Keep it factual. I'll upload it to my other Claude session, which will update the rig's docs from it.
~~~~

## Where the answers go

The writeup's facts close the pedal bullets of MIDI's
[Not yet verified on the rig](../reference/midi.md#not-yet-verified-on-the-rig),
and the "not run on the rig" notes in [the agent](../reference/agent.md)'s
"Assigning a pedal" and in the guide's
[Pedals](../guide/playing-live.md#pedals).

**Not tried:** this prompt has not been run. The routes, fields and desk
paths it names were checked against master's code on 27 Dec:
- the agent's routes;
- `/health`'s `agent.busy_detail` and `agent.midi`: its feeds' `state`,
  `link_wanted`, `linked_to_sushi`, `link`, `reopen_in` and `read_failures`,
  and `seen`;
- `/live`'s processors;
- `GET /rig/reload`'s `unsaved`, which counts a foot's presses, and `POST /rig/save`;
- `POST /layout/check`, and `/health`'s `rig.setlist`, `rig.kept_setlist` and `rig.muted`;
- Sushi's volume mapping, CC 0 to 127 over the whole sweep;
- `/live/log`'s `op: "rig"` entries with `how`;
- `sushi-rig up`'s and `restart`'s help;
- the desk's words in `rig.js` and `app.js`.

Nothing has been run on the rig.
