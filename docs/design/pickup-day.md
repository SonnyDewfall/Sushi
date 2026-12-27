# Pickup day: the prompt for the laptop

The day the Fishman TriplePlay Express arrives, Sonny opens Claude Code in a
terminal on the laptop, in his home folder, and pastes the prompt below. It
runs the whole first day:

- the checks #284 asks for on the day it arrives;
- the steps of "When the pickup arrives" in [the machine file](../reference/machine-file.md);
- everything "Open until the pickup is here" lists in [MIDI](../reference/midi.md);
- a first listen to the #289 shortlist ("Which synth: the #289 findings" in
  [A MIDI rig](midi-rig.md)), in its order: string-machine, the plucked string
  of our own, then mda JX10.

The session writes `~/pickup-day-writeup.md` as it goes, for Sonny to upload
to the session that builds the MIDI rig. It is in the same shape as #207's
prompt: what to read, the rules, the steps, and what to send back.

**What it needs in `~/Sushi` first:** synth channels (#286), the #289 spike
(`tool/spikes/synth_pick/`), and in that folder the day's own two files,
`day-ports.txt` (the ports lines) and `ksvoice-midi.ttl` (the plucked string
a synth channel can lead with). Its first step checks for all of them and
stops if any is missing, so a laptop on an older master stops there and not in
Part 5. Sonny updates `~/Sushi` himself.

**It uses no render figure from #289.** Those results are held back. Where the
day needs a bend range or a CPU figure, the session measures it on the rig.

**What it asks of Sonny:** to play, and to say what he hears. Before anything
gets built or copied into the rig's plugins folder, the session asks. The same
goes for each rig file it would add to `~/Sushi/config/rigs/`, for taking his
rig down, and for turning live mode off (no take can start while it is on),
which it offers to put back at the end. The three lines it appends to
`~/Sushi/plugin-ports.txt` are the exception: Sonny said yes to them on
27 Dec, so the prompt records that yes and the session appends them without
asking. It still checks the file first, keeps a copy, and at the end shows
the diff and asks whether to take them out again.
It also leaves two things for him to do himself: adding the `pickup:` lines to
his machine file, and the Fishman setup on Windows. Each part ends with the
writeup saved, so a part can be left for another day. A new session, given the
same prompt, reads the writeup and carries on from where it stops.

~~~~text
Help me set up and check my new Fishman TriplePlay Express on my Sushi guitar rig (~/Sushi, the sushi-rig tool, Elk Sushi 1.3.0), and play my first synth rig from it. The pickup is on the guitar and its receiver is beside the laptop. My Line 6 FBV Express is the pedal; the pickup is a note source.

I'm at the laptop with headphones or monitors. You run things and tell me what to play and what to listen for; I play and tell you what I hear. You write it up as you go.

If ~/pickup-day-writeup.md already exists, an earlier session got part of the way. Read it, tell me where it stopped, and carry on from there.

## Read first
- docs/reference/machine-file.md, "An instrument: a MIDI pickup (#286)" and "When the pickup arrives": what goes in the machine file, and the steps.
- docs/reference/midi.md, "Synth channels: a MIDI pickup (#286)" and "Open until the pickup is here": how the rig routes the pickup, what Sushi's source says about it, and the open list this session closes.
- docs/reference/rig-file.md, "Synth channels (#286)": how a rig file describes a synth channel. tool/tests/fixtures/synth/pad-and-bass.yaml is a worked example.
- docs/design/midi-rig.md, "The pickup: Fishman TriplePlay Express" and "Which synth: the #289 findings": its modes, its Hardware Mode presets, and why the synths below are in this order.
- tool/spikes/synth_pick/README.md: the plucked string of our own (ksvoice), its controls, and build.sh, which builds it.
- tool/spikes/synth_research/build_extras.sh: how string-machine is built.
- docs/guide/recording.md: how a take is started, and which stem is which.
- docs/reference/agent.md, "Live mode": while it is on, no take can start. Its switch on the desk is **Live**, at the top of the set-up screens (docs/guide/playing-live.md, "Live mode"); `curl` reads and sets it too.

## Rules
- Don't change, commit, push, stash or reset anything in ~/Sushi. Spike files go in ~/midi-spike/: rig files, configs, scripts, logs, recordings. Record `git -C ~/Sushi status -sb` at the start and at the end.
  - One exception, already agreed: `sushi-rig up` and the agent start rigs only from ~/Sushi/config/rigs/, so the spike's rigs go there, named pickup-day-*.yaml. Show me each file before you write it. They are test rigs I'm happy to keep in the repo, so at the end list them and ask which to keep in config/rigs/ and which to move to ~/midi-spike/. Committing the ones I keep is mine to do, unless I ask you to.
  - My machine file is mine. You show me the pickup: lines to add, and I add them.
  - A second exception, which I said yes to on 27 Dec, so don't ask me first: append the spike's ports lines to ~/Sushi/plugin-ports.txt, as Part 5 says, and change nothing else in that file. Just before the append, copy it byte for byte to ~/midi-spike/plugin-ports.txt.before; that copy is how it is put back. The copy is taken fresh at each append, overwriting any older one, so it is always the file as it was just before the lines went in. A resumed day that finds them already in takes no copy and uses the one already there.
    - At the end, show me `diff ~/midi-spike/plugin-ports.txt.before ~/Sushi/plugin-ports.txt`, which is what putting it back would undo, and ask whether to put it back. Don't put it back without asking.
    - To put it back: `cp -p ~/midi-spike/plugin-ports.txt.before ~/Sushi/plugin-ports.txt`, then show me `git -C ~/Sushi diff plugin-ports.txt`. It should show only edits of mine from before the append, if there were any. This restores the file exactly, whatever it held. Then remove the copy, `rm ~/midi-spike/plugin-ports.txt.before`, and record that in the writeup, so no stale copy is left for a later day. If I say not to put it back, leave the copy where it is.
    - Any edit I make to plugin-ports.txt during the day is lost when it is put back. That's acceptable, since you show me the diff and ask first.
    - A pickup-day rig naming string-machine or ksvoice doesn't compile once the file is put back.
- Start by checking the rig. Run `sushi-rig status`. If a rig is up, tell me which one, and ask before you run `sushi-rig down`. Only one Sushi runs at a time. At the end, ask whether to bring my rig back up.
- One agent. Before you start `sushi-rig agent`, check whether one already answers: `curl -s localhost:8029/health`. If it does (my systemd service, say), use that one and don't start a second: a second agent would not see the first's live mode, and could not take its port. Start it at most once, and keep it running across Part 5's rigs.
- Live mode. Read it at the start, with the agent up: `curl -s localhost:8029/live-mode` (`live` true or false). While it is on, a take is refused (`409 live`), and steps 12 and 13 need takes. It holds through `down`, `up`, switches and reboots, so it may still be on from a gig. If it is on, tell me and ask before you turn it off with `curl -X POST localhost:8029/live-mode -d '{"live": false}'`. At the end, tell me what it was at the start and ask before putting it back. Record it in the writeup both times. The desk's **Live** switch, at the top of the set-up screens (Rigs tab, **Set up inputs and devices…**), reads and sets it too; you may use it instead of `curl`.
- Moving between rigs. `sushi-rig up` refuses while a rig is running. To go from one pickup-day rig to the next, either run `sushi-rig down` and then `sushi-rig up pickup-day-<name>`, or switch the running rig through the agent: `curl -X POST localhost:8029/rig/switch -d '{"config_name": "pickup-day-<name>"}'`, or I switch it on the desk: in **Edit**, press the rig's name on the **RIG** plate, and in the **Rigs** tab press **Switch** beside the rig, then press it again within eight seconds (docs/guide/playing-live.md, "Switch to another rig"). A switch that has to restart first checks that the next rig would come up; if not, it is refused (`409 rig_problem`, "Nothing was stopped") and the rig plays on. Quote the refusal in the writeup. Start the first rig that plays from the pickup with `up`, after I have edited the machine file, so the edit is compiled and checked: a switch made live is not checked.
- Processes. Start everything yourself, in the background. Record each pid and stop each by its pid. Never pkill, pkill -f or killall.
- Installing. Install, build or download nothing without asking me first, and that includes copying a plugin into ~/Sushi/plugins/. Check first whether it is already there (`lv2ls | grep -i -E 'string-machine|ksvoice'`, `ls ~/Sushi/plugins`). The rig runs with ~/Sushi/plugins/ alone on its LV2_PATH (tool/src/sushi_rig/supervisor.py), so a plugin found only by `lv2ls` is installed but not yet the rig's. If it isn't, tell me exactly what you'd run, what it fetches and from where, and wait. Building string-machine needs network, git, g++ and lv2-dev. ksvoice and ksvoice-midi need gcc and lv2-dev, and `tool/spikes/synth_pick/build.sh` builds both from ksvoice.c.
- Ears first.
  - Synths can be loud. A rig's master already ends in a limiter. Any config you write by hand must also end every track or bus that reaches the outputs with an mda Limiter, as the rig's master does.
  - Start each synth channel at level -18 and bring it up only when I ask.
  - Tell me before each first note, and before any note you send yourself, so I can turn down.
- Listen-only to the FBV. Never send anything to it. Anything you send goes to Sushi's own MIDI inputs and nowhere else.
- Measure; don't look up. Where you need a bend range, a CPU figure or a latency, measure it here, on this laptop. No figure comes from a render made elsewhere.
- Privacy. My machine file's name contains my login name. In the writeup, call it "the machine file".
- Save as you go. Update ~/pickup-day-writeup.md at the end of every part, so I can stop at any point.

## Part 1: before anything is set up
1. Check that ~/Sushi has what this needs: `grep -n "type: instrument" ~/Sushi/docs/reference/machine-file.md`, `ls ~/Sushi/tool/spikes/synth_pick/day-ports.txt ~/Sushi/tool/spikes/synth_pick/ksvoice-midi.ttl` (both must be there; master had the folder before it had these), and `grep -n "Which synth: the #289 findings" ~/Sushi/docs/design/midi-rig.md`. If any is missing, stop and tell me; I update ~/Sushi myself.
2. Record the git status, `sushi-rig status`, and `sushi-rig doctor` as they stand, and live mode: `curl -s localhost:8029/live-mode` if an agent answers, else `cat ~/.local/state/sushi-rig/live-mode.json` (no file means off; a file that doesn't say true or false means on). If it is on, ask me now before turning it off (Rules), since Part 5's takes need it off.
3. Plug-in check, with the pickup as it came from the box (the factory default should be Poly mode, MIDI channel 1, bend range ±2, Trigger):
   - Run `lsusb` before and after I plug it in, and record its line.
   - Run `aseqdump -l` and record its client and port names exactly.
   - Is it class compliant, as the laptop sees it? Run `lsusb -v -d <its id>` and record its interfaces: an Audio/MIDI Streaming interface, or a vendor-specific one. Check the kernel log (`journalctl -k`, or `dmesg` if I allow it) for which driver took it.
4. With `aseqdump -p <n>:<m>`, the numbers in the first column of the pickup's line in `aseqdump -l` (machine-file.md, "When the pickup arrives": a name there works only by luck), log what it sends while I play. The numbers can change when it is plugged in again, so read them again after each replug. Save each log in ~/midi-spike/:
   - each open string, low E to high E, one at a time;
   - a chord;
   - a bend of a whole tone on the G string, which I check by ear;
   - a muted, scratched string;
   - the receiver's buttons and volume knob, if they send anything in this mode.
   Record each message's MIDI channel (aseqdump counts from 0, as the machine file does), the notes, the velocities, what a bend sends and its largest value, and anything else it sends: CCs, aftertouch, Program Changes.

## Part 2: Hardware Mode
To start Hardware Mode, I hold the Up button while plugging in the USB cable. It starts on preset 001, and Up and Down step through the presets:
- 001: ±2, Trigger, Poly;
- 002: ±12, Auto, Poly;
- 003: ±2, Trigger, Mono;
- 004: ±12, Auto, Mono.
5. On preset 004, repeat step 4's log. Record which MIDI channel each string sends on, from high E to low E.
6. Bend range, from the pickup's side. On 004 and on 002, I bend the G string a whole tone (two semitones), checked by ear. A pitch-bend value b (−8192 to 8191, as aseqdump shows it) for a bend of s semitones means the pickup's range is s × 8192 / b. Work it out for each preset. Record what it sends when I bend past its range.
7. In this mode the buttons send Program Changes and the knob sends CC 7. Log both, with their channel.

## Part 3: the setup on Windows (I do this; it may be another day)
8. Fishman's TriplePlay Utility runs on Windows only. Before I reboot into Windows, save the writeup and tell me what to set:
   - Channel Mode: multi-channel, one channel per string;
   - Bend Mode: Smooth;
   - Bend Range: tell me the choice. The shortlist's first and third synths (string-machine, mda JX10) bend ±2, and Sushi can't change that today, so ±2 matches them. ±12 lets a bend go further, but on those two synths it would bend only a sixth as far. The plucked string of our own can be set to either. Let me choose.
9. When I'm back on Linux, unplug and replug the pickup. Repeat step 5's log, with no Fishman software running. Did the settings survive? Record each string's channel, and the bend range by step 6's method.

If I don't go into Windows today, carry on with Hardware Mode, preset 004 (or 003 if I'd rather have no bends). Record which preset each later step used.

## Part 4: the machine file
10. Write out the pickup: lines for me (machine-file.md, "When the pickup arrives", step 2): the port as "<client>:<port>" (the names here, not the numbers), mode mono, and strings in the order high E first, as step 5 or 9 found them. A `label:` is optional (machine-file.md, "Labels and kinds (#408)"): what the desk's set-up screens show for it, one line of at most 40 characters, such as `label: TriplePlay`; the compiler never reads it. I add them to my machine file by hand: the set-up screens' **Save** (the **Rigs** tab's **Set up inputs and devices…**) can change a controller's port and label, but cannot add one. If the set-up screens are open while I edit, their next **Save** does not write the machine file: the line under the set-up screens' top row says it was not saved and offers **Read again**, and nothing is lost (docs/guide/audio-interface.md, "Naming its sockets, and what each channel uses").
11. Run `sushi-rig machine check` and `sushi-rig doctor`. Record both in full.

## Part 5: the synth rigs
Each rig is a rig file of channels: a guitar channel and one or two synth channels (rig-file.md, "Synth channels (#286)"). For the guitar channel, copy the board channel of config/rigs/clean.yaml, and copy that file's rig-level `amp:` too: clean.yaml's amp is the shared one, in front of every channel on the guitar's input, and the board channel alone would play dry. Keep that one shared amp, and don't give any channel an `amp:` of its own. An amp per channel is built (#128) and starts a Carla per amp, but the compiler refuses it on each channel here: on the board channel, because a channel's own amp is only for a mono channel (a NAM has one input and one output) and the board channel is `width: stereo`; on a synth channel, because it has no audio input for an amp; and alongside the rig's `amp:`, because a rig has the shared amp or channel amps, never both. Recording groups have landed (#416): give the rig no `recording:`, since in a grouped rig the channels have no stems of their own, and steps 12 and 13 need the guitar's dry stem and the synth's. A rig without `recording:` records a stem per channel (rig-file.md, "Recording groups (#400, #416)"). Each rig also gets a midi: map with the FBV's pedal on the first synth channel's volume, so the CC 7 check can be run. The map can use A, B and the pedals only: C and D have jobs in my machine file (Next and Mute all), and a job beats a rig's map, so a rig file's line on C or D is not used, with a warning (midi.md, #266).

Start the agent first, once (see Rules), if one isn't already answering: it runs with no rig up. Before you show me a rig file, check it with the agent: `curl -X POST localhost:8029/layout/check -d '{"rig": <the rig file as JSON>}'`. It compiles and wires the rig against the machine file as a start would, writes nothing, and says any problem in the compiler's words. Start the first rig with `sushi-rig up pickup-day-<name>`; the agent, already running, links the pickup. Move to the next rig as the Rules say.

Check the plugins first. string-machine's synth (`tool/spikes/synth_research/build_extras.sh`: string-machine.lv2, not its chorus) and ksvoice-midi (`tool/spikes/synth_pick/build.sh`: spike-ksvoice-midi.lv2) have to be built and copied into ~/Sushi/plugins/, and ksvoice (spike-ksvoice.lv2) too if Part 6 is to be tried; ask me (Rules). mda JX10 is already in the manifest. Run `LV2_PATH=~/Sushi/plugins sushi-rig probe <uri>` on each, so probe reads the bundles the rig will load and not whatever else is installed, and record what it says. A "not drivable" from probe isn't a reason to stop: start the rig, and record whether it plays.

Then their ports lines. The compiler refuses a plugin that plugin-ports.txt doesn't list ("is not in plugin-ports.txt"), and that table lists none of these three, so without them every rig below except JX10's stops at the layout check. `tool/spikes/synth_pick/day-ports.txt` has the three lines: `0 2 http://jpcima.sdf1.org/lv2/string-machine-mk2`, `0 1 urn:sushi-rig:spike:ksvoice-midi` and `1 1 urn:sushi-rig:spike:ksvoice`. Before appending them:
- Check what `grep -c -E 'string-machine-mk2|spike:ksvoice' ~/Sushi/plugin-ports.txt` prints. A URI listed twice makes every compile refuse.
  - 0: they aren't there yet. Append them, as below.
  - 3, with the writeup recording that an earlier session appended them: a resumed day. Take no copy and don't append again. Check that the copy to put it back from is there: `test -f ~/midi-spike/plugin-ports.txt.before`. If it fails, stop and tell me: there is no safe copy to restore from. If it passes, carry on from where the writeup stops.
  - Anything else, or 3 with no such record: stop and tell me.
- Check that probe's `audio` line for each built bundle matches its line: 0 in / 2 out, 0 in / 1 out and 1 in / 1 out. If one differs, stop and tell me: the line would be wrong.
- ksvoice's `1 1` line goes in with the other two even if its bundle isn't built, since Part 6 is optional. Append the file whole and record that line as unchecked against a bundle. A ports line loads nothing: only a rig naming ksvoice reads it. Its counts come from ksvoice.ttl in ~/Sushi, which the repo's tests hold the line to. Appending the file whole keeps the append, the count of 3 above and the put-back to one block.

Then, when the count was 0, go ahead without asking: I've already said yes to this (27 Dec). In this order:
1. Check that the file ends with a newline: `[ ! -s ~/Sushi/plugin-ports.txt ] || [ -z "$(tail -c1 ~/Sushi/plugin-ports.txt)" ]`. If that fails, the file's last line has no newline, and appending would join the day's first line onto it, so every compile would refuse. Stop and tell me. Don't add the newline yourself: the file is mine. Once I've fixed it, start again from the count.
2. Copy it, fresh, overwriting any older copy: `mkdir -p ~/midi-spike && cp -p ~/Sushi/plugin-ports.txt ~/midi-spike/plugin-ports.txt.before`. Record in the writeup that the copy was taken.
3. Append: `cat ~/Sushi/tool/spikes/synth_pick/day-ports.txt >> ~/Sushi/plugin-ports.txt`. Record it in the writeup.
4. Count again, with the grep above. It should print 3. If it doesn't, stop and tell me.

A rig naming ksvoice-midi or string-machine should then pass `/layout/check`.

12. **string-machine:** one synth channel, all six strings (leave midi_channels out). Its URI is http://jpcima.sdf1.org/lv2/string-machine-mk2, the synth, not its chorus (http://jpcima.sdf1.org/lv2/string-machine-chorus). Check that `LV2_PATH=~/Sushi/plugins lv2ls` lists it, and if it doesn't, stop and tell me. Then, in this order:
    - **The link.** Is the pickup linked to Sushi's second MIDI input? Record `aconnect -l`'s lines for the Sushi client (two inputs, listen:in_1 and listen:in_2, are expected) and what the agent says about the pickup: `curl -s localhost:8029/health`, its `agent.midi` (the pickup's feed, any `faults`, and `problem`). `sushi-rig status` says nothing about MIDI.
    - **First sound.** Warn me, then I play single notes, chords and a strum. What do I hear? Ask me how it sounds, as a pad and against the dry guitar, and write down what I say.
    - **Per-string bend.** I hold a chord and bend one string. Does only that string's note move? Then exactly: write ~/midi-spike/send.py, using the alsa-midi package the agent uses (see how ~/Sushi/tool opens a port). Have it hold a note on channel 0 and another on channel 1 into Sushi's second input, then send a full-scale bend on channel 1 only. Does only the second note bend?
    - **Bend range, from the synth's side.** With send.py, hold A3 (note 57), then send a full-scale bend (8191). Record Sushi's output, either with a take (I press **Record** on the desk's **RECORD** plate) or with `pw-record` from the synth channel's output port (find it with `pw-link -o`). Measure the pitch before and during the bend with a small numpy script (autocorrelation is enough; the rig's tuner.py may help). Range = 12 × log2(f_bent / f_plain).
    - **CPU.** While I hold a six-string chord and let it ring, and again while I strum, run `sushi-rig top --once` a few times. Record Sushi's load and the xruns. Record the quantum and sample rate from `sushi-rig status`.
    - **What reaches the synth.** In Hardware Mode, or on whichever setting has them, I turn the receiver's knob (CC 7) and press its buttons (Program Changes) while a chord rings. Nothing should change: not the synth's sound, and not the volume the FBV's pedal is mapped to. Then I move the FBV's pedal: that volume should follow.
    - **Sustain.** With send.py, hold a note, send CC 64 = 127, then release the note. Expected: it doesn't sustain, because keyboard connections drop CC 64. Ask me whether I'd want a sustain pedal for pads.
    - **Unplugged.** I unplug the pickup while the rig is up. What do `/health`'s `agent.midi` and the desk say? (Expected: the pickup's feed waiting; on the desk, the **STATUS** plate's **Pedals** lamp red, and hovering over it says "Pedals: failed." and that the pickup's port is not connected and is waited for. The **Pedals** tab lists pedals only, never the pickup.) Do the guitar and the rest play on? I plug it back in. Is it linked again with no restart, and does it play?
13. **The plucked string of our own, MIDI only (ksvoice-midi, urn:sushi-rig:spike:ksvoice-midi):** one synth channel, all six strings, with bend_range set to the pickup's range as measured in step 6 or 9. It is ksvoice with no audio input, since a synth channel takes none. ksvoice itself, with its audio input, is refused at the head of a synth channel, and is step 16's.
    - What do I hear? Ask me what I think.
    - Is the per-string bend right by ear? Measure its bend range as in step 12.
    - CPU, as in step 12.
    - **Latency.** Channels can be added to a running rig (#428), so measure only on a rig started with `up`, or by a switch that restarted: a synth channel added live reaches the mix one Sushi chunk (64 frames) late until the next start (agent.md), which is the size of what this measures. I pluck each open string four times, a second apart, while a take records. Run `sushi-rig take check <the take's folder>` on it. Write ~/midi-spike/latency.py: for each pluck, find the onset in the guitar's dry stem and the onset that follows in the synth's stem. Give the difference for each pluck, and the median for each string, the low E above all. ksvoice has no attack, so this is pluck to synth sound. Pluck to note is that less one Sushi buffer (the quantum over the sample rate); say that it's derived. The dry stems run about 5 ms ahead of the others, unmeasured (recording.md, "What is in a take's folder"), which is the same size as the latency: say how latency.py allows for it, or give it as the figure's uncertainty. Ask me how it feels to play.
14. **mda JX10, in Poly mode:** one synth channel, all six strings.
    - What do I hear? Ask me what I think.
    - Per-string bend, as in step 12. Expected: a bend on one channel moves every note, because JX10 ignores the channel.
    - Bend range and CPU, as in step 12.
15. **A split by string.** Two synth channels: string-machine on the top four strings, JX10 on the bottom two (midi_channels from step 5 or 9). midi_channels counts MIDI channels 0 to 15, as aseqdump and the machine file do, so a pickup's channels 1–6 are 0–5. If high E to low E send on 0 to 5, that is `midi_channels: [0, 1, 2, 3]` for string-machine and `[4, 5]` for JX10. Does each string play only its own synth? Can I set each level on its own?

## Part 6: Sushi by hand (only if there is time, and the rig is down)
These need configs the rig can't make yet, so you write them and start Sushi yourself. Copy how the rig starts Sushi: the pw-jack command line is in tool/src/sushi_rig/rig.py, and LV2_PATH, ~/Sushi/plugins/ alone, is set in tool/src/sushi_rig/supervisor.py. Make each config with `sushi-rig emit ~/midi-spike/<rig>.yaml -o ~/midi-spike/<name>.json`, edit the copy, and link the ports with pw-link and aconnect. Put an mda Limiter on every output (Rules). Stop Sushi by its pid after each step.
16. **One track taking audio and MIDI at once.** Put ksvoice (urn:sushi-rig:spike:ksvoice, the one with an audio input, not ksvoice-midi) in the guitar channel's chain of the rig file you emit, with input set to 1. Its line from day-ports.txt lets that rig file compile. In the JSON, add track_connections from Sushi's second input to the guitar's track, on the six strings' channels. Does Sushi load it? Does a pluck set the strings ringing from the guitar's sound and the pickup's notes together? What do I hear?
17. **A raw connection** (raw_midi: true) to one synth track:
    - CC 64 into string-machine: does it sustain now?
    - The bend-range RPN into string-machine on each of the six channels (CC 101 = 0, CC 100 = 0, CC 6 = 12, CC 38 = 0), sent by send.py: does its bend range become 12? Measure it as in step 12.
    - A Program Change into JX10: does its sound change? Read its parameters before and after with `sushi-rig capture`. Do they still show the old values? Expected, from the plugin alone (midi.md, "Answered without the pickup (2026-12-27)"): the sound changes, and the parameters still show the old values, since JX10 tells the host nothing.

## At the end
- Ask whether to bring my rig back up, and whether to keep the pickup-day rigs and the plugins you added.
- If live mode was on at the start and you turned it off, ask whether to turn it back on (`curl -X POST localhost:8029/live-mode -d '{"live": true}'`).
- If the ports lines went into ~/Sushi/plugin-ports.txt, show me `diff ~/midi-spike/plugin-ports.txt.before ~/Sushi/plugin-ports.txt` and ask whether to put it back, as the Rules say. This is the one point where you ask about that file. Don't put it back without asking.
- Stop everything you started, by pid, and say so.

## What to send back
Write ~/pickup-day-writeup.md with:
- The facts at the top, as a short list:
  - the lsusb line, and the ALSA client and port names;
  - whether it's class compliant, and which driver took it;
  - what Poly mode sends: the channel, the notes, the velocities, bends;
  - which MIDI channel each string sends on in Mono mode, high E first;
  - the pickup's bend range in each preset or setting used, and what a bend past it sends;
  - what a muted string sends;
  - what else it sends: CCs, aftertouch, Program Changes, and from what;
  - whether the Windows settings survived an unplug;
  - the machine file's pickup: lines as I added them, and what machine check and doctor said;
  - whether the agent linked it to listen:in_2, and the aconnect line;
  - whether a split by channel sent each string to its own synth;
  - whether the pickup's CC 7 and Program Changes reached anything;
  - for each synth: per-string bend (yes or no), the measured bend range, CPU and xruns;
  - pluck-to-synth-sound latency per string, how it was measured, and the quantum and sample rate;
  - what happened when the pickup was unplugged and plugged back in;
  - whether one track took audio and MIDI at once;
  - what a raw connection did with CC 64, the RPN and a Program Change;
  - what I said about each synth, in my words.
- Each step: the rig file or config (in full, or the part that matters), the port names, the commands run, what happened, what I heard, and whether it worked.
- Every error, quoted exactly.
- What wasn't tried, and why.
- What I chose at the end: my rig back up or left down; live mode as it was at the start and at the end; the pickup-day rigs and plugins kept or removed; plugin-ports.txt's three lines kept or put back.
- What's in ~/midi-spike/, and `git -C ~/Sushi status -s` from before and after.

Keep it factual. I'll upload it to my other Claude session, which will build the MIDI rig from it.
~~~~

## Where the answers go

The writeup's facts replace the "not known" lists in
[A MIDI rig](midi-rig.md) and the open list in
[MIDI](../reference/midi.md). They also close
#284's "What done looks like", and they give #288 (bends), #290 (audio and MIDI
into one track) and #291 (the first synth rig) the measurements those issues
are waiting on.

**Not tried:** this prompt has not been run. Its steps are written against
the docs and the code as they stand. The commands have been checked against
`sushi-rig`'s own help, but nothing has been tried with a pickup. It was
re-checked on 25 Dec against live mode (#420), the switch check (#426), amp
per channel (#417), the set-up back end (#418) and the recording groups and
live channels then about to land (#416, #428). Its prerequisites
(`tool/spikes/synth_pick/` and midi-rig.md's "Which synth: the #289
findings") come to master with the #289 spike's PR (#480). On 26 Dec Part 5's
synth rigs were made to compile: ksvoice-midi for step 13, and
`tool/spikes/synth_pick/day-ports.txt` for the ports lines.
`tool/tests/test_pickup_day_rigs.py` compiles each of those rigs, and step 16's,
against a machine with a pickup, with no bundle built. That proves they
compile and wire, not that they load or play. Also on 26 Dec, its page
instructions were put in the desk's terms (its plates, keys and tabs), checked
against the desk's guide and code, not on the desk itself. On 27 Dec Sonny
said yes to the ports lines' append, and the prompt records it. The whole
prompt was re-checked against master: the desk, the set-up screens and their
**Live** switch, amp per channel, recording groups and live channels, the
dark **Record** lamp in live mode, and the set-up screens' controls.
