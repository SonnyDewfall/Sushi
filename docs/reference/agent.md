# The agent

One process that owns the rig: it starts and stops it, changes it while it
plays, saves it, records it, and serves the [web UI](web-ui.md). Everything the
web UI does, it does through the routes on this page. For how to use the rig,
read the [user guides](../guide/README.md); this page is the detail.

## The routes

```bash
sushi-rig agent                      # serve the rig over HTTP on 127.0.0.1:8029
sushi-rig agent --phone              # on 0.0.0.0, printing the URL a phone opens on each Wi-Fi or ethernet address (#181)
sushi-rig agent install-service      # or run it as a systemd user service (prints the systemctl commands)
curl localhost:8029/health           # the agent and the rig in one answer, crashed children included
curl localhost:8029/rig              # `status` as data
curl localhost:8029/doctor           # `doctor` as data
curl localhost:8029/                 # the web UI (its files are under /ui/)
curl localhost:8029/help/            # the user guide, docs/guide/, as HTML (#167); pages at /help/<name>, pictures at /help/img/
curl localhost:8029/rigs             # the rigs of config/rigs/ a start or switch can name, and which is the running rig's
curl localhost:8029/rig/load         # one pw-top sample of the rig's nodes: load, xruns, the block budget
curl -N localhost:8029/events        # the pushed changes (#139): an event each time something changes, until Ctrl+C
curl -X POST localhost:8029/rig/up -d '{"config_name": "guitar_vocal", "rig": true}'
curl -X POST localhost:8029/rig/down
curl -X POST localhost:8029/rig/restart                             # refused (409 unsaved) if it would drop changes no save has written
curl -X POST localhost:8029/rig/restart -d '{"discard": true}'      # ... so this drops them, as `sushi-rig restart --discard` does
curl -X POST localhost:8029/rig/restart -d '{"amp": true}'          # with the amp on, for a rig started with --no-amp (#246), as `sushi-rig restart --amp`
curl -X POST localhost:8029/rig/restart -d '{"quantum": 256}'      # back at another quantum (64, 128, 256 or 512), as `sushi-rig restart --quantum 256`; "quantum" on /rig/up likewise
curl -X POST localhost:8029/rig/switch -d '{"config_name": "electric-delay"}'   # live where it can be (#93)
curl localhost:8029/midi             # the machine's MIDI devices, what each control may take, the rig's assignments (#191)
curl -X POST localhost:8029/rig/midi/assign -d '{"control": "c", "bypass": "board/drive"}'   # a pedal control in the running rig's file (#192)
curl -X POST localhost:8029/rig/midi/assign -d '{"control": "c", "none": true}'               # ... and off again
curl -X POST localhost:8029/rig/mute -d '{"muted": true}'      # Mute all (#224): the master out to the monitors; takes keep recording
curl -X POST localhost:8029/rig/mute -d '{"muted": false}'     # ... and Unmute
curl -X POST localhost:8029/live-mode -d '{"live": true}'     # live mode: recording off for the night, the sound untouched
curl -X POST localhost:8029/live-mode -d '{"live": false}'    # ... and recording back
curl localhost:8029/setlists         # the setlists of config/setlists/, and which plays (#224)
curl localhost:8029/setlists/friday  # one's songs, each with missing: true when its rig is not in config/rigs/
curl -X POST localhost:8029/setlists/new -d '{"name": "friday"}'   # a new setlist, with no songs
curl -X POST localhost:8029/setlists/friday/songs -d '{"songs": [{"rig": "electric_board", "name": "Opener"}, {"rig": "guitar_vocal"}]}'   # the whole list
curl -X POST localhost:8029/setlists/friday/rename -d '{"name": "saturday"}'
curl -X POST localhost:8029/setlists/friday/delete
curl -X POST localhost:8029/rig/setlist/play -d '{"setlist": "friday", "song": 0}'   # follow it, switching to the song's rig
curl -X POST localhost:8029/rig/setlist/next     # what C does while it plays: the next song, round from the last
curl -X POST localhost:8029/rig/setlist/back     # the song before, stopping at the first
curl -X POST localhost:8029/rig/setlist/back -d '{"round": true}'   # round from the first song to the last (the old stage's Back)
curl -X POST localhost:8029/rig/setlist/song -d '{"song": 3}'   # go to song 3 (from 0); "base" refuses it if the list changed
curl -X POST localhost:8029/rig/setlist/leave    # stop following it; the rig stays up
curl localhost:8029/live             # the running rig's parameters, bypass and chains, with ranges
curl localhost:8029/tuner            # the guitar's tuner (#58): note, octave and cents, A4 = 440 Hz
curl -X POST localhost:8029/live/parameter -d '{"processor": "reverb", "parameter": "Mix", "value": 0.4}'
curl -X POST localhost:8029/live/parameters -d '{"processor": "hall", "parameters": {"dry": 0.7, "early": 0.57}}'   # all or none, one change (#154)
curl -X POST localhost:8029/live/preset -d '{"processor": "tape", "preset": "Slapback"}'   # a saved preset put on the running plugin, one change (#370)
curl localhost:8029/plugin-presets?uri=http://guitarix.sourceforge.net/plugins/gxtape%23tape   # one plugin's presets; no uri: every plugin's
curl -X POST localhost:8029/plugin-presets/save -d '{"processor": "tape", "name": "Slapback"}'   # the running plugin's values as a preset, in config/presets/
curl -X POST localhost:8029/live/bypass -d '{"processor": "drive", "bypassed": true}'
curl -X POST localhost:8029/live/level -d '{"channel": "guitar", "level": -3.0}'   # a channel in the mix (#141), dB
curl -X POST localhost:8029/live/pan -d '{"channel": "guitar", "pan": -25}'       # -100 left to 100 right, percent
curl -X POST localhost:8029/live/mute -d '{"channel": "guitar", "muted": true}'   # out of the mix; its stem still plays
curl -X POST localhost:8029/live/move -d '{"processor": "drive", "direction": "up"}'
curl localhost:8029/live/plugins     # which plugin each running processor is, with its role and width
curl localhost:8029/profiles         # the component profiles of tool/examples/profiles/
curl localhost:8029/live/log         # what was changed through /live, newest last
curl -X POST localhost:8029/live/undo   # put back what the newest change not yet undone replaced
curl -X POST localhost:8029/live/undo -d '{"skip": true}'   # give up on the newest one that cannot be
curl localhost:8029/undo             # what the one Undo would step back next, of any kind (#209)
curl -X POST localhost:8029/undo     # step it back: a live edit, a rig file write, a Save, a revert, a delete
curl -X POST localhost:8029/undo -d '{"seq": 12, "restart": false}'   # the page's press: that step only, and ask before a restart
curl localhost:8029/amp              # the amp as last SENT to Carla: its model, each parameter
curl localhost:8029/amp/models       # amp/models, each model's rate and whether it can be played
curl -X POST localhost:8029/amp/parameter -d '{"name": "Output Lvl", "value": -3}'   # dB, clamped and said
curl -X POST localhost:8029/amp/model -d '{"model": "Some Model.nam"}'   # restarts Carla alone: the sound stops for a moment
curl -X POST localhost:8029/amp/restart     # Carla alone, on the model it had, after it exited: the sound stops for a moment
curl -X POST localhost:8029/rig/save                                # the running rig into its own rig file, in place (S4)
curl -X POST localhost:8029/rig/save -d '{"name": "electric-board-2"}'   # save as a new rig, which becomes the running one
curl localhost:8029/rigs/electric_board/saves                       # the points a rig can be reverted to: its saves, and its file's commits
curl -X POST localhost:8029/rigs/electric_board/revert -d '{"save": "<an id from saves>"}'   # write one back and play it; "discard": true drops unsaved work, "restart": false refuses one that would restart Sushi
curl localhost:8029/record           # recording, idle, or why recording is off (S7)
curl -X POST localhost:8029/record/start -d '{"name": "riff-idea"}'   # a take; no name is <rig>-<date>-take-<nn>
curl -X POST localhost:8029/record/stop                              # finish it: take check's verdict in the answer
curl -X POST 'localhost:8029/record/cover?take=riff-idea' -H 'Content-Type: image/png' --data-binary @frame.png   # the cover of the take just stopped (#228)
curl localhost:8029/record/levels    # the running take's levels: each stem's peak per channel in dBFS since the last read (#139)
curl -X POST localhost:8029/record/keep -d '{}'   # Keep that: the last minute or so played, as a take (#225); off unless the machine file turns it on
curl localhost:8029/takes            # the takes, newest first, each with take check's verdict
curl -O localhost:8029/takes/riff-idea/master.wav   # one file of a take, read-only; ?download=1 to save it (#139)
curl -X POST localhost:8029/takes/open   # open the takes folder in this machine's file manager; loopback only (#189)
curl localhost:8029/machine/roles    # the machine file's roles: ports, the widths each can feed, who uses each
curl localhost:8029/devices          # this machine's devices and ports from one pw-dump, which role names each, what is not plugged in (#408)
curl localhost:8029/machine          # the machine file as data, and the hash a save sends back (#408)
curl -X POST localhost:8029/layout/check -d '{"rig": {...}, "machine": {"roles": {"usb-mic": {"ports": ["RØDE NT-USB Mini:capture_MONO"], "mono_to_stereo": true}}}}'   # does it fit Sushi; writes nothing
curl -X POST localhost:8029/machine -d '{"hash": "<from GET /machine>", "roles": {"guitar-in": {"ports": ["Audient iD14:capture_AUX0"], "mono_to_stereo": true, "label": "iD14 input 1", "kind": "instrument"}}}'   # the Save
curl localhost:8029/rigs/guitar_vocal/layout                        # a rig file as data, for the set-up screen's draft, and the hashes its save sends back (#408)
curl -X POST localhost:8029/rigs/guitar_vocal/layout -d '{"hash": "<from GET /rigs/guitar_vocal/layout>", "amps_hash": "<from the same GET>", "layout": {"channels": [{"name": "guitar", "input": "guitar-in", "amp": "none"}, {"name": "vocal", "input": "vocal-in"}], "master_output": "monitor-out"}}'   # the set-up screen's rig Save
curl localhost:8029/rigs/guitar_vocal/channels                      # a rig file's channels, as the file has them
curl -X POST localhost:8029/rigs/new -d '{"name": "two-guitars", "channels": [{"name": "clean", "input": "guitar-in", "width": "mono"}, {"name": "dirty", "input": "guitar-in", "width": "stereo", "from": {"rig": "electric_board", "channel": "board"}}]}'
curl -X POST localhost:8029/rigs/guitar_vocal/channels/add -d '{"name": "keys", "input": "vocal-in", "width": "stereo"}'
curl -X POST localhost:8029/rigs/guitar_vocal/channels/vocal/input -d '{"input": "guitar-in"}'   # or "width", or both
curl -X POST localhost:8029/rigs/guitar_vocal/channels/vocal/move -d '{"direction": "up"}'   # one place up (or "down") in the file (#142)
curl -X POST localhost:8029/rigs/guitar_vocal/amps -d '{"form": "per_channel"}'   # the rig in another amp form ("none", "shared", "per_channel"), or why not; writes nothing
curl localhost:8029/rig/reload       # whether the running rig's file differs from what plays, and what a reload would do (#142)
curl -X POST localhost:8029/rig/reload -d '{"restart": false}'   # play the file as it is now: live where it can be, else 409 restarts with why
curl -X POST localhost:8029/rigs/electric-delay/delete -d '{"dry_run": true}'   # what deleting it would do, moving nothing
curl -X POST localhost:8029/rigs/electric-delay/delete                           # into config/rigs/.deleted/ (#129); never the running rig
curl -X POST localhost:8029/rigs/electric-delay/restore -d '{"entry": "electric-delay-20261116T101502Z.yaml"}'   # back from the bin; no entry: the newest
curl localhost:8029/rigs/bin             # what is in the bin, newest first, and which agent's bin it is
curl -X POST localhost:8029/rig/channels/vocal/load -d '{"from": {"rig": "string-machine", "channel": "strings"}}'   # writes the rig file, then plays it live where it can
curl -X POST localhost:8029/rig/channels/vocal/remove -d '{"restart": false}'   # the channel out of the running rig (#190): a restart, so refused (409 restarts) until "restart": true
curl -X POST localhost:8029/rig/channels/vocal/load -d '{"from": {"rig": "accustomed", "channel": "board"}, "with_amp": true}'   # and that rig's amp, onto a rig with none (#246): a restart
curl -X POST localhost:8029/amp/add -d '{"model": "<a file of amp/models>"}'   # an amp for a rig whose file has none (#246): written, then a restart

curl localhost:8029/health | jq .agent.midi   # the pedals: listening, or why not, and what was last heard
```

## The agent is the supervisor

The control plane every v2 feature needs: one process that owns the rig.
**The agent is the supervisor.** `POST /rig/up` starts Sushi, the patchbay,
the amp and the recorder, as one process group the agent holds; it plans them with the same `plan_children`
and writes the same state file as `up` always has, so `status`, `restart` and
`describe_rig` cannot tell which started a rig. `down` and `restart` act on
what the agent holds. A child that exits with no `down` asking it to is
noticed within a fifth of a second and reported: in `/health` under
`agent.supervisor.crashed` (its name, pid, exit status or the signal that
killed it, when, and its log), on the agent's stderr, and as `CRASHED` in
`sushi-rig status`. Each child is judged on its own, so a group signalled from
outside the agent (`down --direct`, a `kill`) shows its children's exits there
too, by signal. It is **not restarted** ([principle 9](../design/principles.md)): the agent heals nothing
on its own, and the way back is `restart`, which you ask for. The amp is the one
exception in part: when Carla exits, the guitar is linked straight into the
Sushi inputs the amp fed (from the patchbay the run loaded, with `pw-link`), so
it plays dry rather than not at all. That is said in `agent.supervisor.amp_dry`
(when, the links made, what could not be linked), in the crash's `means`, and
on stderr. `POST /amp/restart` restarts Carla alone, on the model it had and
with the parameters last sent: the dry links are taken away first, so the dry
guitar never sounds under the amped one, and if no amp comes back the guitar is
linked dry again. It answers `409` with nothing touched when no rig is held or
the model file is gone, or when a dry link could not be removed (`dry_stuck`:
Carla is not started next to it, and the guitar is linked dry again), and `502`
with what became of the guitar when Carla does not start, or starts and the
patchbay does not link it within its settle (`not_linked`: that Carla is
stopped again and the guitar is linked dry again; with no qpwgraph running,
the links are looked at once, with no wait). The model it had coming back at the second try is a `200` with
`"restored": true`. The dry links are looked at again a second after they are
made, and one taken away is said in `amp_dry.problems`; qpwgraph is started
with `-n` (non-exclusive) so that it leaves them alone. The dry link is made
only for a rig this agent started and holds: not for `up --direct`, not for a
rig an earlier agent started, and not when Carla could not be spawned at all as
the rig came up (an `OSError`: there is no exit to see). There the guitar,
patched through the amp, is silent until the rig is restarted. A rig whose amp
model file is gone starts without the amp, dry, with a `NO AMP` warning. What is wrong
beyond a child, `agent.supervisor.problems` says (and `status`, as `PROBLEM`):
the group holder dying on its own (the rig plays on, but `status` reads it as
orphaned and `up` refuses until `down`), or a failed start whose processes
would not stop, named by pid and still held, so `down` can be asked again. A
child that exits during a start that fails is part of that failure's answer,
not a crash, since there is no rig to restart.

**Sushi's place in the audio graph** (the rig review's B2d). While a rig this
agent holds plays and its Sushi runs, the supervisor looks at a `pw-dump` every
10 s (`supervisor.GRAPH_EVERY`) off its watch, the one its look at
the patchbay's links and the agent's at the amp's wiring share
(`patchbay.SHARED`: one dump about every 10 s for the three). Its own read is
given 2 s (`supervisor.GRAPH_TIMEOUT`), and it is handed a shared dump only if
that one was read within 2 s, so a PipeWire slow to answer is still a miss. Two
looks in a row that find Sushi missing from the graph, or PipeWire not
answering, are a problem of `kind: graph`, so a PipeWire stopped or stalled is
said within about 20 to 30 s (it was about 10 s while the look came every 5 s
with a dump of its own). The problem is said on stderr and pushed to the
pages: "Sushi is
not in the audio graph, though it is running … restart the rig (Save first if
you've changed it)" (PipeWire restarted: every child alive, no ports), "the
audio graph is not answering … PipeWire may be stalled" (it did not answer in
time), or "PipeWire is not running" (`pw-dump` could not reach it). For the
last two the words say to restart PipeWire (`systemctl --user restart
pipewire`), then restart the rig, and if that start is refused as cannot be
wired, to wait a moment and try again (WirePlumber may not have the interface
back yet): a rig restart is refused while PipeWire does not answer. A Restart,
never Stop and Start, which reloads the rig file and loses unsaved changes
with no guard. A look
that finds it right again takes the problem away, said, since a stalled
PipeWire comes back by itself; while it stands, a look that finds it wrong
another way changes its words without saying it again, and a clean stop takes
it away. A look that cannot be made (no `pw-dump`, one that cannot be run, an
answer that cannot be read) is no finding either way: it neither counts as a
miss nor clears the problem. On the
page, from rig.js as it is, a supervisor problem is the Agent lamp red, "The
rig's supervisor: …"; it is not the Broken band. **Not run against a real
PipeWire**: the two failures were seen in the review on the rig's stand-in, and
these looks are tested with stand-ins for `pw-dump`. A graph whose driver has
stopped while PipeWire itself still answers is not caught: nothing here counts
the graph's cycles.

**Every link of the loaded patchbay** (the rig review's B2e). While a rig this
agent holds plays, the supervisor looks at every link of the patchbay qpwgraph
loaded every 10 s (`supervisor.LINKS_EVERY`, as often as the amp's own look),
off its watch: one `pw-link -l` and one `pw-dump`, no waiting
(`rig.patchbay_links_now`), each shared with the agent's look at the amp's
wiring (`patchbay.SHARED_LINKS` and `patchbay.SHARED`: one of each about
every 10 s, never one begun before the look's last or within its 2 s settle
of it, `supervisor.LINKS_SETTLE`). The links wanted are the start's: those of a child
not running are left out, and so are the amp's own two, which `amp_wiring`
says. /health has the last look as `supervisor.links`: `linked` (true, false,
or null when it could not be looked at, with `problem`), `missing` (each link
the graph lacks, `[out, in]` by the patchbay's names), the `patchbay` file's
name and `at`; null before the first look, with no rig held, and for a rig
stopping or stuck. It is kept through an amp restarted alone, whose links are
not among them. A change is said on stderr and pushed to the pages:

- links missing ("not linked now in …", at most six named, then "and N
  more"). `missing` holds only links missing from two looks in a row: a link
  one look finds missing is looked at again `supervisor.LINKS_SETTLE` (2 s)
  later, so a link qpwgraph remakes at once, or a device gone for a moment,
  is not said, and one that comes and goes beside a link really gone does
  not hold that one back. Looks go back to every 10 s once nothing waits to
  be seen again, and after three a settle apart (`LINKS_SETTLES`). A look
  that cannot be made keeps what two looks found missing. The advice follows
  qpwgraph: running, a device that comes back is linked again by it,
  otherwise restart the rig; gone, restart the rig (Save first if you've
  changed it);
- "every link in … is made again" only of links that were said missing, and
  only when a look over the same children finds them made: a child that exits
  takes its links out of the wanted ones, and that is the crash's to say, not
  links made.

A look whose children changed while it was under way is dropped. Links the
start already warned of ("N link(s) in … were not made"; not the amp's own,
"N of the amp's link(s) …") are kept, once two looks find them, without
being said again, and their being made is not said either. No look is taken while a child is
restarted alone, and a drop seen once before it is looked at afresh after.
It says, it does not remake: with qpwgraph running a dropped link comes back
in about 0.2 s; with it gone, a restart makes them. The page does not read
`links` yet; it belongs to the Links lamp ("Not linked: sushi → monitors").
**Not run against a real PipeWire**: tested with a stand-in `pw-link -l` and
looks stood in.

**The laptop is kept awake while a rig is up** (the rig review's B6). The
first child planned is the sleep lock, `sleep-lock` in the state file:
`systemd-inhibit --no-ask-password --what=sleep:idle:handle-lid-switch
--who=sushi-rig --why="a rig is up" --mode=block sleep infinity`, in the
rig's group, so `down` releases it with the rest. It is optional, as the
patchbay is: one that will not start, or that logind refuses (polkit, or no
logind; `--no-ask-password` refuses at once rather than wait on a prompt
nobody sees), leaves a rig that plays. Its exit is never a crash: it is not in
`agent.supervisor.crashed` but in `agent.supervisor.sleep_lock_lost` (an exit
record, whose `means` is that nothing now stops the machine sleeping; null
while the lock holds, cleared by a `down` that works and by the next start,
and pushed to open pages as a crash is), and the agent says it once on its
stderr. `sushi-rig status` asked of the agent prints it as `NO LOCK`, with
what it means and its log, and the play log has it as a `child_exit` event. One that went during the start is also `up`'s warning
(`sleep-lock exited during startup` or `sleep-lock did not start`), so in
`agent.warnings`. **What the page shows for it**, from rig.js as it is: the
notice a Start from the page leaves, "Started *rig* · 1 warning", with the
warning in its text; no lamp, the Rig plate up, no Broken band and nothing
more on the message line (none of the warning's words are ones
`boxedWarnings` boxes). A lock lost after the start shows nothing on the page.
**The laptop is held in the performance power profile while a rig is up**
(Sonny's crackle of 22 Dec: power-saver, the CPU near 1.3 GHz, periods lost
though the DSP had time to spare). Next after the sleep lock comes the power
hold, `power-hold` in the state file: `powerprofilesctl launch --profile
performance --reason "a rig is up" --appid sushi-rig -- sleep infinity`,
in the rig's group, so `down` lets it go with the rest. power-profiles-daemon's
D-Bus interface (org.freedesktop.UPower.PowerProfiles, `HoldProfile`) holds
a profile "until either the caller quits, "ReleaseProfile" is called, or the
"ActiveProfile" is changed by the user", and puts back the profile in place
before
([its documentation](https://freedesktop-team.pages.debian.net/power-profiles-daemon/gdbus-org.freedesktop.UPower.PowerProfiles.html)).
So it is held until `down`, or until the rig's whole group goes (killed
whole, with no `down`), as the sleep lock is. A crash of Sushi or Carla
leaves the group up, and the hold with it, until `down`. Stopping the
agent's service leaves the rig and its hold running (`KillMode=process`).
A live switch and an amp restarted alone keep it. A restart is a `down` and
an `up`, so the new group holds it again.

It is optional, and its exit is never a crash, as the sleep lock's is. There
are three ways it can exit:

- polkit refuses the hold (its `hold-profile` action is allowed only to an
  active local session);
- no daemon answers;
- `powerprofilesctl` is missing.

The exit is then `agent.supervisor.power_hold_lost`, an exit record whose
`means` gives `powerprofilesctl set performance`. It is cleared by a `down`
that works and by the next start, and pushed to pages. `status` prints it as
`NO HOLD`, and the play log has it as a `child_exit`. One that went during
the start is `up`'s warning (`power-hold exited during startup … the
performance power profile is not held …`, or `power-hold did not start …
powerprofilesctl is not installed …`), so in `agent.warnings`.

A change made by hand drops the hold but leaves its holder running, so no
exit says it. That is `/health`'s `agent.power`: doctor's `power-profile`
check (`{name, state, message, remedy}`) plus `warning`. The warning is a
line while a rig is up, its `power-hold` runs, the daemon answers, and the
profile is not performance. Otherwise it is null: a hold that never
started, was refused or has gone was already said by `up` or as
`power_hold_lost` (one cause, one warning). A machine with no daemon has
doctor's `unchecked` and `up`'s note, not a warning for the whole run. It
says:

- the profile, and who holds it;
- why the rig's hold is not doing its job: dropped by hand, or outranked (a
  power-saver hold wins);
- the command that fixes it;
- that a profile set by hand outlasts the rig.

That line is appended to `agent.warnings`, and `status` prints it as `POWER`.
It is looked at as the lid is: never waited on, one look at a time on a
thread of its own. A new look starts on the first `/health` 10 s
(`POWER_REFRESH`) after the last, or at once when a rig comes up or goes, or
its power hold starts or exits. A look is up to three `busctl --json=short
get-property` calls: `ActiveProfile`, `ActiveProfileHolds` and
`PerformanceDegraded`.

**What the page shows for it.** `boxedWarnings` boxes the line (it starts
"the laptop is in X, not performance"), as it boxes the amp's and the
links'. So on the desk it lights the Engine lamp red, "not in Performance",
and the message line says "Engine: not in Performance", the whole line in
its title and in Messages. The old page has a "Not in Performance" problem
box. A hold that exited during the start is `up`'s warning only: the
Start notice's "1 warning", no lamp.

**Read from power-profiles-daemon 0.30's source, not run on the rig**:
`powerprofilesctl launch` prints an error and exits 1 without running its
command when `HoldProfile` is refused; on SIGTERM it forwards the signal,
releases the hold and exits; the daemon releases a hold when its holder's
bus name goes. Tested with a stand-in `powerprofilesctl` whose daemon
counts a hold only while its holder runs.
**Not tried from the user service.** Polkit maps a process in no login
session to the user's display session (`sd_uid_get_display`), so the hold
should be granted while that session is active, but this is not verified
([polkit#96](https://gitlab.freedesktop.org/polkit/polkit/-/issues/96)).

`/health`'s `agent.lid` is doctor's `lid` check (`{name, state, message,
remedy}`, as `/doctor` gives it). `/health` never waits for it: it answers
the last look, or `unchecked` "looking at what closing the lid does" before
the first, and starts a new look on a thread of its own, one at a time, on
the first `/health` 30 s or more after the last look, or the first after the
sleep lock starts or goes. A look is up to four `busctl` calls, each allowed
5 s; one that fails is `unchecked`, saying why. With the lock held the check
says so first, and a desktop that holds the lid switch too is named after it
(on the laptop GNOME's gsd-power held one beside the lock, and the check named
only the desktop). Who wins when both hold it, from logind's documentation
(logind.conf(5), `HandleLidSwitch=`; systemd.io's "Inhibitor Locks";
org.freedesktop.login1(5), `Inhibit()`), not tried: while any
`handle-lid-switch` block lock is held logind does nothing on the lid, so
neither outranks the other, and the desktop holding one does what its own
power settings say. A suspend it asks for then meets the lock's `sleep`
block, which refuses it from systemd 257 unless the desktop asks to skip
inhibitors; before 257 a block lock did not bind the user who holds it, so a
desktop running as the rig's user gets through. The check says this and tells
the player to set the desktop not to suspend on the lid. A holder logind
lists by this login's name (gsd-power gives the user's) is said as "a program
of this login's session", so the login name is not in `/health`, doctor or
the play log. **Not yet tried on the rig**: in particular whether
polkit grants the lock to the agent running as a user service, which is in
no login session.

**No lifecycle step holds the agent for ever.** `up`, `down` and `restart` are
each given two minutes (`supervisor.LIFECYCLE_TIMEOUT`): past it the answer is `504`, saying what was still running (compiling the
rig, clearing a stale qpwgraph, waiting for Sushi...), and what the step had
started is stopped. The stuck part runs in a thread that cannot be interrupted;
it is left to finish and nothing it does afterwards is kept. `agent.supervisor.doing`
in `/health` says what a step is doing while it runs.

**Silent or playing (#230).** `/health`'s `agent.busy` names the command
running; `agent.busy_detail` says what it means for the sound, so a page can
tell a rig that has gone quiet from one that plays on. It is `null` when
nothing runs; `{"silent": true, "rig", "since"}` while a command has the
sound stopped to bring a rig up (`up`, `restart`, a switch that restarts, a
failed switch's `up` of the rig it was on included) or to restart its amp
alone (`POST /amp/restart`, `/amp/model`); and `{"silent": false}` for
anything else: a live switch, a save, a `down`, a command refused, and the
mute checks and the rest a start still does after Sushi is up. `rig` is the
one coming up (`null` where it is not known), and `since` is when the sound
stopped, the same through every step. `busy` keeps its values and is never
left out.

The silence begins when the supervisor says the sound stops, past every
refusal that leaves the rig playing: as a `down` begins its escalation (a
switch's, or a restart's once `World.restart_refusal` has passed it), as a
start begins the rig's children (once `up` has been prepared, so an `up`
refused against a rig already running says nothing), and as an amp restart
begins taking the dry links away and stopping Carla. It ends when the
command's steps return, however they end. What remains: a `down` that fails
partway may leave some of the rig playing while it is said silent, until
the command returns; and an amp restart whose dry links cannot all be
removed (`dry_stuck`) is said silent for the moment it took to put them
back. Each change into or out of silence is pushed as `busy` on `/events`,
unlike `busy`'s own start. In the agent's and the supervisor's tests
against stand-ins; not yet seen on the rig.

## The CLI asks the agent when it is running

A running agent writes where it
listens to `agent.json` beside the state file (and removes it when it stops),
so `up`, `down`, `restart` and `status` look there first, on whatever `--host`
and `--port` the agent was given, and at 127.0.0.1:8029 when there is no file
or its agent is gone. If one answers, they go through it; if nothing is
listening, they do what they always did, forking their own supervisor. Each
says which in one line on stderr (`asking the agent at ...`, or `no agent is
running at ... (where that address came from), so acting directly`), so stdout
is unchanged. Something there that does not answer as the agent does (an
agent that is stuck, another program) is refused with nothing done, rather
than guessed at; `--direct` on any of the four acts without asking. `up
--amp-model <path>` works through the agent: the CLI makes the path absolute
against the checkout, as `up` always resolved it, and the agent takes a model
by path only from this machine (a loopback peer); from anywhere else a model
is a name in `amp/models/`.

How the group is held, because the obvious ways do not work: the agent cannot
fork a supervisor, since a fork from a threaded server is where deadlocks come
from, and it cannot lead the group itself, since `down` signals the group. So
it starts a tiny **group holder** (a Python that waits for a signal) as the
leader of a new group, and each child straight into that group, with
`subprocess`'s fork-and-exec, which runs no Python in between. The holder is
the state file's `supervisor_pid`, which is why the file reads as before. The
children are the agent's own, which is how it reads a crash's exit status.

Each child starts with SIGINT and SIGTERM at their defaults (#236), so `down`'s
SIGINT is heard however the agent was started. The running agent handles both
(aiohttp), and exec resets a handled signal, so there nothing runs between fork
and exec; only a process that *ignores* one (started that way by a script, a
service wrapper or a non-interactive shell's `&`, and not yet handling it) gives
its children `procs.stop_signals_preexec`, which resets the two and does
nothing else. A stop step whose signal every member left in the group ignores
is not waited out either: the next signal is sent at once. Nor is one a frozen member cannot
act on: half a second after SIGINT or SIGTERM, a group with a stopped member
is sent SIGCONT once, so the member can act on the signal pending for it, and
SIGKILL if one is still stopped half a second later (`procs.frozen_members`).
A member in uninterruptible sleep is not counted: it acts on its signal once it
leaves it, and SIGKILL would reach it no sooner. And while a call to
Sushi has timed out and not returned (`stuck_live_calls` in /health), a `down`
or `restart` stops the rig with `procs.HUNG_STEPS`: SIGINT, half a second for
the rest of the group to let go, then SIGKILL; a call that never returns keeps
it so until the agent is restarted. The rig review of 4 Dec saw a frozen Sushi
take 9.3 s to restart.

## The rig outlives the agent

Stopping or restarting the agent leaves the rig
playing: the holder keeps the group and the state file describes it. The next
agent finds it there and can stop or restart it, but does not watch it (its
children are not that agent's to wait on), so a crash in it shows as a `DEAD`
child in `/rig` and `status` rather than in `crashed`, and `/health` says so in
`agent.supervisor.note`. The same holds for a rig started with `--direct` or
before the agent was. What the agent holds in memory goes with it: its log
(so Undo and the count of unsaved changes start again) and the amp as last
sent, which the next agent seeds from the running config. **An agent runs the
code it was started with**: after a `git pull` it must be stopped and started
again to run the new code (the browser re-reads the page's own files; the
agent's Python is read once, when it starts).

## As a service

`sushi-rig agent install-service` writes
`systemd/sushi-rig-agent.service` to `~/.config/systemd/user/` with this
checkout's path filled in, enables it for `graphical-session.target` (by the
link `systemctl --user enable` would make), and prints the `systemctl --user
daemon-reload` and `start` to run; it never runs systemctl itself. The unit's
comments say why each line is what it is: the graphical session because the
patchbay is a desktop program that inherits the agent's
`DISPLAY`; `KillMode=process` so a service restart does not take the rig with
it. `curl localhost:8029/doctor` checks the machine as the service sees it.
**The unit has not yet been installed on a real machine** (its own header says
so). The agent itself, run from a terminal, has started, switched, saved and
stopped rigs on the rig machine since 2026-11-02
(`tool/spikes/live_rig/RESULTS-ui-2026-11-02.md`).

`install-service --phone` (or `--host ADDR`, `--port N`) writes the unit with
`sushi-rig agent --phone` in its `ExecStart`, and its `Description` saying
`0.0.0.0`, so the service listens on the network without a `systemctl --user
edit` override; with none of them the unit is the committed one as it is.

## From a phone

`--phone` is `--host 0.0.0.0` (with another `--host` beside it, refused), and
once it listens it prints a `http://<address>:<port>/` for each interface a
phone may be on, labelled `Wi-Fi` (`/sys/class/net/<if>/wireless`) or
`ethernet`, Wi-Fi first; loopback, and Docker's, VMs' and tunnels'
interfaces (under `/sys/devices/virtual`, or named `docker`, `virbr`, `veth`,
`tun`, `wg`, …) are left out (`reach.py`: `socket.if_nameindex` and two
unprivileged `ioctl`s; IPv4 only). `/health`'s `agent.listen` is `{host,
port, network, urls}`, the interfaces looked at again every 5 s, and the
desk's Help tab draws it, under Phone.

Before it starts anything, the agent tries the address (`reach.bind_problem`).
When the port is taken it says, instead of a traceback, who has it: the
`sushi-rig-agent` user service (its `/proc/<pid>/cgroup`, or `systemctl --user
show`'s `MainPID`), another agent (its command line, or the pid in
`agent.json`), another program (its pid and name), or a process this user
cannot see; and whether what has it listens on localhost only, which is why
a phone cannot reach it. It ends with the command that stops it. The
[guide's Playing out](../guide/playing-out.md) is the player's side of this.
**Not yet tried from a real phone with these commands**, nor as a service.

## What it needs, and what it refuses

Needs `pip install -e tool[agent]` (aiohttp), and `tool[agent,midi]`
(alsa-midi, and libasound) for the pedals; starting a rig through the agent
needs Python 3.11 or later, which is also the package's floor (`requires-python`). One lifecycle command at a
time: a second request while one runs gets `409 busy`, because `up` and `down`
racing is a second rig on top of a running one. `up` must be told which
config (`config_name` is required, so a stray empty POST starts nothing). Every argument is checked
before anything runs — a config name is a name, not a path — and nothing from a
request is passed through as text. A successful `up`'s answer carries its
`warnings` (an unmade patchbay link, an amp that died at start), which the CLI
prints as it always printed them, and so does a restart's, and every switch's
(#246): the page's, a revert's, a channel load or removal's and an Undo's
(`[]` for one made live, which ran no `up`). `/health`'s `agent.warnings` keeps
the warnings of the start that brought the running rig up, for as long as that
run is up (a live switch keeps the run; a model change that brings Carla back,
which keeps it too, drops the amp's own warnings and adds what it said of the
links; and a warning of the amp's links not made goes once a look at them
taken after it, `amp_wiring`, finds them made, since a NAM that registers
after the start's settle is wired a moment later), since a switch by a pedal
has no page to answer: before #246 a switch by restart kept only `up`'s stdout, and an amp
that did not start, exited, or was not wired came up silent. The agent binds to localhost; `--host 0.0.0.0`
opens it to the LAN, and until the local/remote permission split in #29 exists
that is your call, not a default.

### Another site's page, and DNS rebinding

One guard, a middleware (`Agent._same_site_only`, #161), stands in front of
every route, those above and any added later, and answers `403` with
`code: "cross_site"` before the route reads anything. It exists because any
web page open in a browser on the rig machine, or on a phone that can reach
the agent, can send
`fetch("http://localhost:8029/rig/down", {method: "POST", mode: "no-cors"})`
with no preflight. It refuses:

- **a write from another site's page**: a `POST`, `PUT`, `PATCH` or
  `DELETE` with `Sec-Fetch-Site: cross-site`, or an `Origin` that is not the
  agent's own scheme, host and port (a page of another port on this
  machine, `Origin: null` from a sandboxed or file page);
  `cross_site_refusal`. A `GET` from another site is not refused, since a
  link to the page from elsewhere is one, and that site cannot read the
  answer, which carries no CORS header. No `GET` route changes anything;
  `test_agent_cross_site.py` lists them, so a new one is reviewed. The one
  `GET` held to this check as a write is, `GET /events` ([pushed
  changes](#pushed-changes)), is a stream another site's page could
  otherwise hold open.
- **any request by a name the agent does not answer to** (DNS rebinding),
  reads and page loads included: a page of an attacker's name whose DNS is
  then pointed at this machine is same-origin to the browser, so it could
  read every answer and send every write. The `Host` must be an IP
  address, `localhost`, this machine's hostname (and its first label), that
  label with `.local`, the `--host` it was bound to, or a name given with
  `sushi-rig agent --allow-host NAME` (repeatable; a name alone: a scheme,
  a port or an IP is refused at the command line); `rebinding_refusal`.
  An IP is always allowed because a page loaded by IP has no name to rebind.
  Binding to localhost does not stop rebinding, since localhost is what the
  name is rebound to. The check does not wait for a browser's headers,
  because there are none to wait for: Chromium sends no `Sec-Fetch-*` to a
  plain-http name other than localhost, and no `Origin` on a GET or a page
  load (captured from Chromium 153 on 2026-11-17), so a rebound page's read
  carries only its `Host`.

Allowed: curl, the CLI (`agent_client`, urllib, at the address the agent
wrote, so the bound `--host` or 127.0.0.1) and scripts, by any of those
names; curl pointed at another name (`--resolve`, `/etc/hosts`) is refused
like a browser, and `--allow-host` allows it. The pedals' MIDI listener runs
inside the agent and sends no request at all. The agent's own page is allowed
from this machine and from a phone on the LAN, by the rig's IP or its
`.local` name: its `fetch` calls are same-origin, relative paths.

**Behind a reverse proxy** (a tunnel, Tailscale Serve, nginx), give the
proxy's public name with `--allow-host`. That name is then also trusted as
an `Origin` whatever `Host` says, on any scheme and port, so both kinds of
proxy work: one that passes `Host` through (`proxy_set_header Host $host`),
and one that rewrites it to the address it forwards to (nginx's
`proxy_pass` default sends `Host: 127.0.0.1:8029`). What does not work, or
is not covered:

- a proxy that rewrites `Host` to a name of its own (an upstream or
  container name): that name needs `--allow-host` as well;
- a proxy that rewrites `Host` to 127.0.0.1 and answers any name: the agent
  sees an IP and cannot tell a rebound name from the proxy's, so reads by a
  rebound name of the proxy are not refused (writes still are, by their
  `Origin`). Make the proxy answer only its own name (nginx's
  `server_name`, with a default server that refuses the rest), or pass
  `Host` through;
- a proxy that strips `Origin` and `Sec-Fetch-Site`: writes then look like
  curl's, and another site's page is no longer refused;
- trusting a name trusts every port of it: allow only a name that serves the
  agent and nothing else.

Not covered: a device on the LAN that sends no `Origin`, which is anything
that is not a browser, and a browser too old to send `Origin` on a `POST`.
Stopping that needs authentication, #29's local/remote split. Shown in
Chromium against the agent over the UI's fake (`test_ui_cross_site.py`, with
the names mapped by the resolver rules, not DNS); **not tried on the rig,
from a real phone, behind a real proxy, or with a pedal.**

## Pushed changes

`GET /events` (#139) is how a change made on one page shows on another
without waiting for a poll: a [server-sent
event](https://html.spec.whatwg.org/multipage/server-sent-events.html) stream,
`text/event-stream`, which the page opens with the browser's `EventSource`.

```
retry: 1000

event: hello
id: 41
data: {"seq":41}

event: changed
id: 44
data: {"seq":44,"what":["/live/parameter","log"]}
```

`seq` counts the changes since the agent started; `what` names them: the path
of a write answered (any `POST`, whatever its answer, but the visualiser's
tap lease), `log` (an entry in the operation log: a pedal's change too),
`busy` (a lifecycle command, a switch, a save ending; not starting, since
while one runs a page draws no chain, and most take a fraction of a second;
but also as a rig goes silent to come up and as its sound is back,
`agent.busy_detail`), `midi` (a
message of a control the machine file names, a Program Change, or what
`/health` says became of the last message or action: the page reads
`/health` alone for it), `live` (with `midi`, for a message that moves a
parameter with no write of the agent's: a CC the running rig's cc_mappings
map, a sweep or a volume, or a heel's snap; and after each of a blend's sets,
which are the agent's, #267) and `supervisor` (a child of the rig that
exited with no `down`), or `many` past sixteen at once. An event says what
changed and carries no state: the page polls `/health`, `/live` and the rest
at once (its own poll is every second, and reads `/live` every 5 s while
the stream is open: A3 of the rig review), because its poll is the one place its
answers are put together, and a `/live` made for every change would be a full
read of Sushi whether a page was open or not.

One event is not a change: `pedal` (#229), where an expression pedal is, for
the visualiser ([below](#the-visualiser-following-the-rig-229)). It has no
`id`, moves no `seq`, and asks for no poll.

Server-sent events, not a WebSocket: the push is one way (the page still
sends each change over HTTP), it is aiohttp's own streamed answer behind the
same middlewares, so the cross-site guard covers it, and it needs no new
dependency.

- **Coalesced.** Changes that come within 0.25 s of a stream's last event go
  in its next one (`events.GAP`), so a swept pedal is at most four events a
  second to each page; the page reads the whole rig for them at most twice a
  second ([the web UI](web-ui.md#how-it-reads-the-rig)).
- **One read for pages reading together.** `GET /live` requests that come
  while a read of Sushi is under way, with no change since it began
  (`events.seq`), share that read (`Agent._live_shared_read`): the pages a
  push brings poll within a few milliseconds of one another. Never a read
  once done, and never one begun before a change, so no page is given a
  reading older than what it was told of.
- **A slow or gone client holds up nothing.** Publishing never waits; each
  stream is written by its own handler, and one whose write does not finish
  within 5 s (`WRITE_TIMEOUT`) is dropped. Writes are a few hundred bytes,
  which aiohttp never waits to drain, so that alone would not notice a phone
  that left the Wi-Fi without closing: each stream's socket has
  `TCP_USER_TIMEOUT` of 30 s and keepalive from 10 s of quiet (Linux;
  elsewhere what the platform has), so the kernel gives such a peer up in
  about 30 s rather than the 15 minutes of its own retransmission limit. A
  `heartbeat` event (`data: {}`, no `id`) every 15 s of quiet keeps the
  stream open through a proxy and tells the page it is still there: a page
  gives up one with nothing on it for 30 polls, and an EventSource never
  hands it a comment line, which the heartbeat was until the review of
  #356. A page that has closed is noticed within a second.
- **At most 32 streams** (`MAX_STREAMS`), **and 4 from one address**
  (`MAX_PER_PEER`; loopback is held to the total alone, since a reverse
  proxy on the rig brings every phone from 127.0.0.1); past either, `503
  too_many_streams`, and the page polls alone and tries again in 10 s.
- **The guard.** Another site's page asking for it is refused, `403
  cross_site`, as for a write (`GUARDED_READS`).
- **Shutdown.** Every stream ends when the agent stops, before aiohttp waits
  for its handlers, so a stop is not held up by open pages.

What it cannot see is not pushed: Sushi's own MIDI mappings change Sushi
without the agent, and a CLI run with no agent writes the
state file alone. The page's poll stays at its second for those.

Every answer that sets no `Cache-Control` of its own is `no-store`, so nothing
the agent says is kept by a browser, a proxy or a page installed to a home
screen. The page's own files are `no-cache`, as before: asked again on every
load against their ETag. The page has no service worker
([the web UI](web-ui.md#the-fonts-and-the-home-screen)).

Shown against the agent over aiohttp's runner (`test_agent_events.py`) and
in Chromium, two pages, over the UI's fake rig (`test_ui_push.py`); **not
tried on the rig, from a phone, through a proxy, or with a pedal.**

## The visualiser following the rig (#229)

The laptop's visualiser can take two things from the rig: the running rig's
look, and where the wah pedal is.

**The rig's look.** A rig file's `visualiser:` ([the rig
file](rig-file.md#the-visualisers-look-229)), compiled into the config as
`_visualiser`, is on `/health`'s `rig.visualiser` and on `/rig`'s
`visualiser`, as written: `{"palette": [...], "looks": [...]}`, either list
alone. Like `rig.setlist`, it is there only while a rig with one runs; a rig
without one answers as before.

```bash
curl localhost:8029/health | jq .rig.visualiser
# {"palette": ["deep red", "violet"], "looks": ["Tide", "Aurora"]}
```

It is read from the running config, not from the rig file, so it is the rig
as it runs. After a live switch it is the new rig's look. If the file has been
edited since, the edit does not show until it is loaded: a Reload loads it,
live, even when the look is all that changed. The config is looked at and
read off the loop, once for each file as written, not on every one of the
desk's polls each second. "As written" is its path, inode, modification time
and size: a config is written whole and renamed into place, so one rewritten
within a tick of the clock is still a new file. A config that cannot be
looked at that way is read at each poll. One that cannot be read gives no
`visualiser`, and nothing is kept, so it is read again on the next poll; the
rest of `/health` says what is wrong with it.

**Where the pedal is.** An expression pedal's CC (a control of `kind:
expression` in the machine file, so the FBV's pedal) is pushed on `/events`
as it moves:

```
event: pedal
data: {"pedals":[{"controller":"fbv","control":"pedal","position":0.638}]}
```

`position` runs from 0 at the heel to 1 at the toe, over the machine file's
`range` for that pedal (0 to 127 when it gives none). It is clamped, so a
pedal set to send less than its range still reads within 0 to 1, and it is
rounded to three places. It is pushed only while the agent listens to that
controller: when the running rig's `midi:` map names it, or when the machine
file gives one of its switches a job (#224: C as Next and D as Mute all on
the FBV), which holds on every rig. Then it goes whatever the pedal itself is bound to: a wah,
a volume, a blend, or nothing. A controller that is neither is not listened
to, and its pedal sends nothing here (`midi_listener.plan_for`).

- **Throttled to ten a second.** At most one `pedal` event goes on a stream
  every 0.1 s (`events.POSITION_GAP`). It carries the newest position of each
  pedal that moved, and earlier positions are dropped. A pedal rocked heel to
  toe sends a CC per step, a hundred and more a second. The visualiser draws
  at 30 frames a second at most and eases its swirl between positions, so ten
  a second keeps it smooth for a few hundred bytes a second. Ten is a guess,
  not measured on the rig.
- **Its own gap.** The `changed` events keep their 0.25 s gap, and neither
  kind waits for the other. A pedal's CC is still a `midi` change, as it was
  before (its count on `/health`), so a page that polls on `changed` keeps
  doing so; `pedal` adds nothing to that.
- **No change, no poll.** A position is not something `/health` or `/live`
  would answer differently, so `pedal` has no `id` and moves no `seq`. A page
  that reconnects has missed nothing it needs back, since the next move sends
  the next one.
- **No flashes from here.** A position changes the visualiser's colours,
  never its brightness. Anything that flashes on the page is held to the
  page's own limit (`rig.js` `VISUALISER.flashGap`: at most two flashes a
  second, under the photosensitivity guidance of three a second, WCAG
  2.3.1), whatever this sends. A page that ever drove a flash from `pedal`
  events would have to hold to that limit itself, since ten events a second
  is above it.

The page does not read either yet: it listens for `changed` alone, so a
`pedal` event is ignored by the page as it is today. Scenes are left out,
pending #224.

Shown with a `describe` and a stand-in config read, and over aiohttp's runner
with stand-in feeds (`test_agent_visualiser_follow.py`; the rig file's side
is in `test_rigfile_visualiser.py`). **Not tried on the rig, with the FBV's
pedal, from a phone, or with a page that draws it.**

## Live operations

Live operations (`/live`) read and change the rig that is running, by name,
over gRPC. A parameter `value` is Sushi's normalised 0 to 1 for now; real units
come with the profiles. A request is refused with `400` before anything changes
if it is mistyped or out of range, or names a processor or parameter the running
rig does not have (or a read-only one, or a track where a pedal is meant); what
the rig has is read for that one request, not by walking every parameter, so a
fader can send many changes a second. `503` means no rig is up; `502` that Sushi
went away, refused, or did not confirm the change, with the reason, and nothing
is logged for it. **`code: "not_held"`** on a `502` means the rig may not be
as it was before this request: read `/live`. A `502` carries it whenever the
change, or any undo or put-back of it, may have landed, or certainly left the
rig partly changed: a change not held after it was sent twice and read back;
one Sushi did not confirm in time that a reading could not show unapplied
(`live.LiveUncertain`); Sushi going away once a change was under way; an add
or remove Sushi confirmed whose read-back is not what was meant; a
`/live/parameters` batch with a parameter it could not put back (a `503`, the
pool full, is then a `502` too); an edit whose dip could not put the master
back (the same); an undo's plugin, put back, that could be neither set as it
was nor removed again; and a move, add or remove of a plugin and its copy to
stereo left anything but as it was, the answer naming each state the pair may
be in ("…: either nothing moved, or 'x' and its copy moved together: read
/live"). A `502` has no code
only when the rig is certainly as it was: a refusal, so a page can tell the
two apart. Two are a known gap, uncoded though they may come after a command
landed: a `TimeoutError` raised by the call itself, and a raw gRPC error elkpy
passes on (CANCELLED, INTERNAL).
`500` means elkpy is not installed; `504` that Sushi did not
answer within 20 seconds (`LIVE_TIMEOUT`), where the agent stops waiting and
frees the next request, but the stuck call itself cannot be cancelled (its
connection is closed when it does return), and a change that timed out may or
may not have been applied: read `/live` before trying again. `GET /live` first
asks Sushi its version with a gRPC deadline of 2 s (`live.ANSWER_DEADLINE`, the
rig review's B2c), on a connection of its own: a stopped or hung Sushi, which
takes the connection and never answers, is a `504` "Sushi is not answering"
within about 2 s, with nothing else asked, instead of after 20 s; that call
ends at its deadline, so it holds no thread. The 2 s is a guess with room in
it, not a measurement on the rig; the reads and the changes keep the 20 s. Calls to Sushi run
in a pool of their own, eight at a time; if a Sushi that never answers has them
all, a request is `503` with the count rather than queued, and
`GET /health` shows `agent.stuck_live_calls`. They are `409 busy` while a lifecycle command runs. Changes are
made one at a time so each `previous` is true; reading `/live` does not wait for
them and they do not wait for it, so a page can poll it. Each request makes one
connection to Sushi and does its reading and changing on it. A move is decided
once, from one look at the chains, and what is sent is what was decided: a
processor already at that end of its chain is `changed: false`, even if it only
got there since the request arrived. Each change that Sushi confirmed is appended to an
in-memory log of the last 500 (`/live/log`: `at`, `op`, `args`, and the
`previous` value where it was known), which is where undo comes from.

**How a change is confirmed (#241).** Sushi carries a change out and says so
on a notice stream of its own, which elkpy opens on a thread of its own when
the connection is made; each request's connection is new, so the change is
its first command. (elkpy 1.4.0, which Python 3.12 got before the `live`
extra was pinned to the rig's 1.3.0, subscribes to the notices only when
asked; the agent asks.) elkpy loses that notice two ways: when it comes before the
command's own answer has been read (it is now kept, and confirms the command
when the answer is), and when it comes before the stream is up (Sushi never
sends it; nothing on the client recovers it). So a change with no notice
after a quarter of a second (`live.READBACK_AFTER`) is read back from Sushi,
and again every quarter second: the parameter's value (within
`verify.TOLERANCE`), the bypass, the chain's order, the processor or track
there or gone, the CC mapping held or not. One Sushi holds is done; one it
does not hold when `live.CONFIRM_TIMEOUT` (5 s) is up is `502` "not applied",
with no code; a parameter that reads back as some other value, or a reading
that cannot tell, is `502` "may or may not have been applied", with `code:
"not_held"`, since a stepped parameter is held at its step. A notice that
says the change failed is a failure whatever a reading says. Tested against
the real elkpy and a gRPC stand-in that loses the notice each way
(`tests/test_live_confirm.py`), not against a real Sushi.

**A parameter is done when Sushi holds it (#270).** Sushi 1.3.0 answers a
parameter's set before it holds the value: read the moment the answer came,
a send still had its old gain (#269's CI run, and 26 to 32 of 40 sets on a
real Sushi here). So every parameter the agent sets (`POST /live/parameter`
and `/live/parameters`, an undo, a live switch's step, the master's dip and
its putting back, an added plugin's copied values) goes through
`live.set_live_parameter`, which reads the value Sushi held before the set,
sends it, and reads it back every 2 ms until Sushi holds it: until a reading
is no longer the value from before, whether the value asked or a step or
clamp next to it (`live._holds_value`). A set to the value already held is
held at once. "No longer" is any difference over 1e-6 (`live.UNCHANGED`),
both values being Sushi's own readings. "Already" is by 1e-6 too, or, on a
parameter whose domain lies far from zero for its width, by a few of
float32's steps at its far end over the width (`live._unchanged_margin`,
from the parameter's domain, one more call): Sushi holds the float32 domain
value nearest the one sent, so on [990, 1000] a value worked out outside
Sushi can come back 3e-6 from itself and would otherwise never read as
held. Where the value from before could not be read, a reading
within `verify.TOLERANCE` (0.005) of the value asked is held instead, so a
change smaller than that can be taken for held before it is; a pedal's sets
(`set_live_parameters`), which read nothing first, are held that way. One
not held within a quarter of a second (`live.HELD_TIMEOUT`) is sent once
more, and one still not held is `502` "Sushi does not hold ...", with
`code: "not_held"` (`live.LiveNotHeld`) and nothing logged; a refusal from
Sushi is `502` with no code, so a page can tell the two apart. The set may still land after that, so the error says it may
or may not be applied yet; one that lands is in Sushi and not in the log. Otherwise
a `GET /live`, a switch's check or a Save straight after reads the value
set. On a real Sushi 1.3.0 here, a call took 4 to 7 ms (median), 17 ms at
most, to the value held (`tests/test_live_set_sushi.py`, which the container
runs), and a change of 0.003 was held when the call returned where before it
read stale 20 to 25 times in 40. A set Sushi does not hold keeps the live
lock for the two windows and the resend, about half a second, and a pedal's
set or a page's next change waits behind it that long: never seen on a real
Sushi, where every set was held in the first window. A set to a stepped
parameter at a value that rounds to the step it already holds cannot be told
from a set not yet held, and is that `502` (`tests/test_live_set.py` pins
it); whether Sushi holds such a parameter at its step has not been seen.

**A bypass is done when Sushi holds it, too.** Sushi 1.3.0 answered a
channel's send's bypass before it held it: read on another connection the
moment the answer came, 18 to 28 of 40 still had the state from before (the
internal gain and passthrough plugins never did; no LV2 plugin was tried).
So `live.set_live_bypass`, behind `POST /live/bypass`, a pad or CC switch
(and a mute, which bypasses the channel's send), an undo (of a bypass, and
of a remove, whose plugin comes back bypassed) and a live switch's steps,
reads the state back the same way (`live._not_held`, the loop a parameter's
set uses): held is exactly the state asked, sent once more if not held
within `HELD_TIMEOUT`, and `502` "Sushi does not hold <processor> bypassed"
(or "not bypassed"), `code: "not_held"`, if still not. From a pad, that is the page's last error,
"MIDI" and the pad, and nothing is logged; the next press reads Sushi's
state again, so the pad is not left out of step. On a real Sushi 1.3.0 here
a bypass took 3 to 4 ms (median), 14 ms at most, to be held. A move read
straight after was never stale (0 of 39, five runs), so a move is read back
only as before (#241).

### A channel's level, pan and mute (#141)

A channel's place in the mix is its sends': one, `<channel>_send`, at the
centre, and two once panned, `<channel>_send` carrying the left side and
`<channel>_send_r` the right, their gains on Sushi's own pan law ([the rig
file](rig-file.md#pan-and-mute-141)). Three routes set them together, each
read back until Sushi holds it as any parameter or bypass is, and each logged
as one change:

- `POST /live/level`, `{"channel", "level"}`: the level in dB (-120 to 24) at
  the channel's pan as Sushi holds it.
- `POST /live/pan`, `{"channel", "pan"}`: a whole percentage, -100 (left)
  to 100 (right), as the rig file holds it, at the channel's level; a
  fraction (`0.25`) is refused with the percentage to send instead. A channel at
  the centre with one send gets its right send added, at the back of its
  chain, inside the master's dip (the answer's `dip`, as a move's), muted if
  the channel is. One panned back to the centre keeps both sends until the
  rig is loaded again, both at the level; SAVE then writes no `pan:`. The
  rig no longer matches its config after an add, so the next switch to any
  rig is a restart (`drifted`), and a discard of unsaved work that holds
  the add counts it as structural, as a plugin's add. If the add fails and
  its right send cannot be taken off again, or Sushi did not confirm the
  add and a reading cannot rule it out, the channel may be heard twice on
  the right: the master is left down (`502`, `code: "not_held"`, said in
  `/health` as `master_down`) until the rig is restarted.
- On two sends, a level or pan whose second set fails puts both gains back
  as they were read and says so; one that cannot be put back is `502` with
  `code: "not_held"`, since the channel may be half panned.
- `POST /live/mute`, `{"channel", "muted"}`: every send of the channel
  bypassed, or none, their gain kept. If the second of two fails, the first
  is put back and the error says so, with `code: "not_held"` where the
  second was not held, since it may yet be bypassed, or where the first
  could not be put back. Logged `op: "mute"`, `args: {channel,
  muted, sends}`, `previous` the state before.

A level or pan whose louder side would be over the send's top of +24 dB (a
level over 21 dB hard over), or whose quieter side would be at its floor of
-120 dB short of hard over, or near enough that a config would write its
gain as 0 (where it reads back as panned all the way), is
`400`, with the arithmetic; so is a channel
the running rig does not have, the master or the tuner, a value out of range
and any other key. A level or pan is logged `op: "level"` or `"pan"`, `args:
{channel, level, pan}` (the mix it left), `previous: {level, pan, gains}`.
`GET /live` carries `mix`: each channel's `{level, pan, muted}` read from its
sends (the level to a thousandth of a dB, the pan as a whole percentage).

**Refused, with a `code`:**

- `409 pedal`: a level or pan of a channel a pedal drives, a volume pedal's
  or either channel of a blend. The pedal's mapping is compiled from the rig
  file's `level:` and `pan:`, so a value set here would last only until the
  pedal's next message, and a right send added live has no mapping at all.
  **To pan a channel a pedal drives, set `pan:` on it in the rig file and
  bring the rig up again, or switch to it.** Its mute is allowed. Looked
  for once the change holds the live lock, and on an undo of a level or
  pan (or an older gain of its send) on a channel a pedal drives now,
  which a skip can give up on.
- `409 two_sends`: `POST /live/parameter` or `/live/parameters` on a send of
  a channel that has two, or `/live/bypass` on one: one side's gain is half a
  pan, and one side's bypass half a mute. The page's channel fader and its
  mute use those routes today, so on a panned channel they are refused with
  this until the page uses `/live/level` and `/live/mute`; the routes above,
  a pedal and a switch are not affected, and an undo is as below. A channel with one send
  takes them as before. (The page also knows one send a channel, and from
  its code it would show the right send's gain as a panned channel's volume:
  read, not seen.)
- `409 restart`: a pan of a channel with one send where the agent has no
  way to add a send live (a stand-in without it).

A MIDI mute (#210) looks the sends up on the running rig as it acts: a
channel with one send is the one bypass it always was, logged `op:
"bypass"`; a channel with two bypasses both, logged `op: "mute"`. Whether
it is muted is read from both: two that disagree (one bypassed, after a
mute that failed part-way) are neither, so a switch that says its state
sets both and a toggle mutes both.

After `up` or a restart, the agent reads the bypass of each send the config
loads bypassed (a channel's `mute: true`) and sets it where Sushi does not
hold it, logging nothing, and says on stderr each one it set. Every send
is checked, one that fails not stopping the next (a timeout stops the rest,
said as not checked). One it cannot check or set is said on stderr and in
`/health` (`last_error`, kind `"mute"`, or in its `also` beside a failure
already there, such as a Mute all that did not apply), and a SAVE keeps the
file's mute for its channel until the channel is next muted or unmuted
live. On Sushi 1.3.0 in dummy mode the config's
bypass was held at load on one send and on two, so this has not been seen
to set anything. A live switch checks bypass with the rest of its state.

Undo puts a level or pan back to the level and pan before, with both gains,
`stale` if either was moved since (within a hundredth of a dB, and the
same whole percent of pan), and a mute to the state before. An older entry
on a channel's one send, from before it was panned live, is undone as the
channel's: a `gain` (from `/live/parameter` or `/live/parameters`) as its
level at today's pan, `stale` if the level moved since, and a bypass as its
mute. Any other parameter of that send (its `channel_count`, say) is
`stale`, alone or with the gain: put back on one side alone, it would undo
half of the pan. Not run against a live
Sushi: shown against the fake. The right send's add, on its own, was run
against Sushi 1.3.0 in dummy mode (2026-12-11): it went on at the back of
the chain, one channel wide from 1 to 1, to the master's return, bypassed
when asked, and the left send became one channel wide at its side's gain,
each read back. What it sounds like while it is added, inside the dip, has
not been heard.

### Undo

The page's one Undo button is [One Undo](#one-undo) (#209), which steps back
any kind of change and calls this for a live one. `POST /live/undo`, with no body, puts back the newest change that is not an
undo and has not been undone: a parameter to its previous value, a bypass to its
previous state, a move by the opposite step, an add by removing what it added
and a remove by adding the plugin back (both under [The library and chain
edits](#the-library-and-chain-edits) below), each through the same call the route makes, under the same lock and timeout and with the same `503`/`502`/`504`
and `409 busy`. The answer is the undo's log entry (`op: "undo"`, `undoes`: the
index of the entry it put back, `args` what it applied, `previous` what that
replaced), the entry `undone`, and the `state` now. An index counts entries since
the agent started, not places in the list, because the list is trimmed at the
front; `/live/log` says the index of the first it holds (`first`). It refuses
rather than guess, with nothing applied or logged, and a `409` carries a `code`
beside its `reason`: `busy`; `nothing_to_undo` (an empty log or one of undos
only, said without a Sushi to ask, or a rig switch, `up`, `restart` or
`down` since the newest entry: the rig was loaded again, so what came before
was done to the run before); `stale`, when the rig is not as the entry
assumes — a move's processor is not exactly where the move left it, a parameter
or bypass was changed since (so an undo never overwrites a change made from
outside the agent),
the track an add went on is not as the add left it, the place a removed plugin
came from is gone, or Sushi never said what to put back. A processor the rig has lost is `400`, as
on the other routes. A refused entry is not skipped for an older one, so the
way past a stuck one is explicit: `{"skip": true}` checks the newest entry, and
if it is refused marks it `op: "stale"` in the log (it is not removed) so the
next undo goes on to the one before; an entry that can be undone is `409
not_stale`. Any other body is `400`. Undoing an undo (redo) is not built. **Not run against a live Sushi**: shown
against the fake only.

### The library and chain edits

Pick a plugin, add it to a chain, take one out (#32). The web UI does all
three from the desk: the Plugins tab adds, a unit's × takes out, and its ears
move it (#130, [the web UI](web-ui.md)).

```bash
curl localhost:8029/library          # every plugin in plugin-manifest.txt: uri, name, ports, kind, profile, groups
curl -X POST localhost:8029/live/add -d '{"track": "guitar", "uri": "http://guitarix.sourceforge.net/plugins/gxts9#ts9sim"}'
curl -X POST localhost:8029/live/add -d '{"track": "guitar", "uri": "http://drobilla.net/plugins/mda/Delay", "name": "slap", "after": "guitar_overdrive"}'
curl -X POST localhost:8029/live/add -d '{"track": "guitar", "uri": "http://drobilla.net/plugins/mda/Delay", "first": true}'
curl -X POST localhost:8029/live/remove -d '{"processor": "slap"}'
```

`/library` lists the manifest, not the machine: names and port counts come from
the bundles in `plugins/`, read without lilv (and checked against lilv on every
bundle the packages provide), never from the system's LV2 paths. A name that
could not be read is the URI's last segment, marked `name_from: "uri"` with a
`note` saying why; a profile's groups come with its plugin. Each entry's `kind`
(drive, mod, delay, reverb, dynamics, EQ, or null) is read from the plugin's
own LV2 classes in its bundle (`classes`, null where the bundle was not read),
never from its name, and the answer's `kinds` lists them in the order the
Plugins tab groups by (`library.KINDS`). It is built once,
on first use, and kept until the agent restarts. The amp is listed but
`addable: false`: it runs in Carla, and on a Sushi chain it would have no model.
An add needs a manifest URI and a track; with no `name` it is named from the
plugin (`MDA Delay` is `mda_delay`), and with no `after` it goes last but in
front of the channel's send, never behind it, since the send is what reaches the
monitors. `"first": true` in place of `after` puts it at the start of the
chain, which no `after` can say: in front of the first plugin, or of the send
on a channel with none, and on the master behind its return, which stays
first; both together are `400`. The send is known by its uid in Sushi's session as well as by its
name, and `/live/move` now refuses (`400`) to move a send or the return, or a
pedal past one. A bad request is `400` with Sushi untouched; a name the rig already
has, a track it lacks, an `after` not on that track, or a remove of a send,
the master's return, a track or something not there, is `409`; a name taken
(the plugin's, its copy's, or a track's) carries `code: "name_taken"`, for a
client that chooses names to choose again. Both edits are
confirmed by reading the chain back, and one that does not read back as asked
is `502` and not logged. The log entry for an add has the chain before
(`previous`) and in `args` the name used, `first: true` for one put first, its `copy` to stereo (or null), the
`chain` it left, and `defaults`: the plugin's parameter values read straight
after the add, which are what a save compares with. Defaults Sushi will not
give, or do not give in time, leave the add standing and logged, `null`,
with a `note` saying a save will write every value. A remove's entry has the chain before, the plugin's URI, uid and
type from Sushi's saved session, its `copy`, the chain before as `units`
(each plugin with its copy, grouped as the remove grouped it, with Sushi's
uids), and its `parameters` and `bypassed`, read just before the remove (a remove whose values cannot be read
is `502` and removes nothing).

### The master's limiter and the master volume's top

Every compiled rig's master ends with `master_limiter`, mda/Limiter at fixed
settings (#137, option 2; [the rig file](rig-file.md#the-masters-limiter-137)).
The agent treats it as the compiler's, by the one rule a send and the return
go by (`live.protected_processor`): a remove of it is `409`, a move of it or
past it is refused, an add with no place, or after the master's last plugin,
goes in front of it, and one `after` it is `409` (`live.is_tail`); a live
switch never adds behind it. It is never bypassed, and none of its
parameters is set to anything but its fixed value (`400`,
`rigfile.limiter_problem`), through `POST /live/parameter`,
`/live/parameters`, `/live/bypass`, an undo or a switch's step; setting it to
its own value, or bypass off, is allowed, since that puts it right, and is
what a live switch does when Sushi had it otherwise. `GET /live/plugins`
gives it the role `"limiter"`.

A plugin cannot be added live under the compiler's names (`master`,
`master_return`, `master_limiter`; `400`, `agent.add_request`, as `check_rig`
refuses them in a file): on a rig started before the limiter, one added as
`master_limiter` would be protected by its name, and then could be neither
removed, bypassed nor saved. Nor under a channel's send's name,
`<channel>_send` or `<channel>_send_r` (#141): `400` on its own track, and
`409 name_taken` on another's, even one with no right send yet, since a pan
adds it, and a plugin of that name would be taken for it by the mix, its
mute and a save.

**The master volume stops at 0 dB**, because Sushi applies the master's gain
after its plugins, the limiter included. A set of the master's `gain` above
`rigfile.MASTER_GAIN_MAX` (120/144 normalised, a float32's worth of slack)
is refused with `400`, as a value outside 0 to 1 is, rather than clamped: a
fader asked for +3 dB that played 0 dB would say one thing and do another.
That holds for the route, `/live/parameters`, an undo (an undo back to a
level over 0 dB, from a rig started before the cap, is refused) and a
switch's step. **The master's pan stays at the centre** (0.5, `rigfile.MASTER_PAN`)
for the same reason: Sushi pans with the gain, after the plugins, and its pan
law lifts the side panned to by up to 3 dB (a +12 dBFS sine through the
limiter came out at +2.0 dBFS on the left with the pan at 0.0, −1.0 at the
centre, measured in Sushi in PR #172's review). Every pan but the centre lifts
one side above unity, so the rule is the centre: any other pan is refused
(`400`, `rigfile.master_pan_problem`) on the same paths, a captured one is put
back in the compiled config, a rig file has no key for it and the page no
control. The dip below never puts more than 0 dB back. A master over it is
there by design on a rig started before the cap from a file whose master
level was above 0, or was set beside the agent; the next dip brings it to
0 dB and says so: `dip.capped` and `master_capped` in the edit's answer (a
live switch's too), a line on stderr, and `agent.master_capped` in `/health`
(`at`, `from_db`, `message`) until a lifecycle command works. A save
writes no more than `level: 0.0`, and a rig file that says more still
loads, compiled at 0 dB. **Not run against a live Sushi**: the refusals are
shown against the fakes; the limiter's sound in Sushi's offline renders
(`tests/test_limiter_sushi.py`).

### The guitar's tuner (#58)

Every compiled rig with a guitar channel has GxTuner on a track of its own,
`tuner`, hearing the guitar's port before the amp ([the rig
file](rig-file.md#the-guitars-tuner-58)). It replaces fmit (#262). The agent
treats it as the compiler's as it does the limiter: a remove or move of it is
refused (`live.protected_processor`), nothing is added to its track (`409`),
neither name may be taken by a plugin added live (`400`), and it is never
bypassed and none of its parameters is set, its track's strip included
(`400`, `rigfile.tuner_problem`), through `/live/parameter`,
`/live/parameters`, `/live/bypass`, an undo or a switch's step; bypass off,
or `MIDI_ON` set to the 0 it is pinned at, is allowed, since that puts it
right. **`GET /live` leaves the tuner and its track out**: they are no
channel, and the page shows the tuner from its own route.

```bash
curl localhost:8029/tuner
# {"ok": true, "state": "note", "hz": 110.318, "note": "A", "octave": 2, "cents": 4.99, "midi": 45,
#  "age_s": 0.04, "a4_hz": 440.0, "period_s": 0.1, "lease_s": 2.0}
```

**`GET /tuner`** is the page's: `state` is `note` (with `hz`, `note`,
`octave`, `cents` from -50 up to +50 against A4 fixed at 440 Hz,
`tuner.note_of`, and `age_s`), `quiet` (GxTuner's FREQ is 0: nothing heard),
`starting` (the first ask in a while, nothing read yet), `stale` (the last
reading is over half a second old), `no_rig`, `no_tuner` (no channel on the
guitar's role, or a rig started before the tuner: restart it), `busy` (the
rig is being started, stopped, restarted or switched), `unreachable` or
`unavailable`; every state but
`note` with its `reason`. Always `200`: a page asks ten times a second while
a tuner is on screen, so nothing here is remembered for `/health` or said as
a fault.

**How it is read** (`tuner.TunerReader`, modelled on the record meters'
lease, `recorder.METER_LEASE_S`): one connection to Sushi, held, on a thread
of its own (not the live pool, so a stuck read never takes a fader's
worker), reading GxTuner's `FREQ` output (`get_parameter_value_in_domain`,
`live.read_tuner`) about ten times a second (`TUNER_PERIOD_S`; the plugin
itself updates about 11 times a second). Each ask arms it for
`TUNER_LEASE_S` (2 s) more, and every page shares its one reading; once no
page asks, it closes the connection and stops, so with no page asking it
costs nothing. The processor's ids are looked up when a connection is
made and then once a second (`TUNER_FIND_S`), whether the tuner was found
or not, so a rig with none is asked no more often than one with
(`live.find_tuner`). While the rig is being started, stopped, restarted or
switched (`_lifecycle_steps` and `_switch_held`, marked `_changes_sushi`) it
holds no connection at all, since an id from before a restart may name
another processor in the next Sushi; everything else the agent does under
its lifecycle lock (a save, a rig file or setlist edit, a revert that
writes no switch, an amp change, an undo, the MIDI follow-up) leaves it
reading, and the page's tuner as it was. A read Sushi does not answer within
`TUNER_CALL_TIMEOUT` is said (`unreachable`), and nothing more is asked until
it returns; then the next read is on a new connection. The reader stops
with the agent (the app's cleanup), and a connection that arrives after it
has stopped, or whose close was queued behind a call Sushi had not
answered, is closed when it comes back, never left open. `GET /live/plugins`
leaves the tuner and its track out, as `GET /live` does.

Measured in CI's image (`tests/test_tuner_sushi.py`): the compiled tuner
loaded as compiled, silence read as `quiet`, and a tone stood in front of
GxTuner on its track (mda TestTone: A2, E2, and a third-octave sine at
158.489 Hz, D#3 +32 cents) read back through `GET /tuner` as its note and
cents on one held connection at about ten reads a second. **Not run on the
rig**: a real string, PipeWire's JACK and the link into the tuner's input,
the amp in front of the guitar and not the tuner.

### The dip around a chain edit

An add, a remove and a move change Sushi's graph while it plays, which can pop
(#137). So each is sent inside a **dip of the master**: the agent reads the
master track's own `gain` (the master volume, #131), sets it to 0 (Sushi's
-120 dB floor), waits (`ramp.settle`), sends the edit and confirms it as
the route always has (an add and a remove from a walk of the chains, a move
from Sushi's strict answer), then reads the gain again and puts the level it
read back. **One set each way**: Sushi 1.3.0 smooths a track's gain itself
(a one-pole filter with a 20 ms rise, stepped every 64 samples and ramped
across each, read from its source), so the level falls about 0.95 dB a
millisecond, is 30 dB down when the edit goes in, and is back within 1 dB about
20 ms after the second set. The wait is the 32 ms the smoother takes to fall
30 dB, plus one block of the rig, since Sushi takes an event at the start of
the block after it arrives: the block pw-top last measured (any `GET /rig/load`,
or the load read before an add, keeps it until a lifecycle command), and
1024 samples at 48 kHz where none has been measured, since the rig's own
captured pw-top sample ran at 1024 though the rig asks for 128 (256 until
8 Dec 2026). So the wait is about 34 ms at 128, 37 ms at 256 and 53 ms at 1024
or unmeasured (the answer's `dip.wait_ms`), and the master is more than 1 dB
down for about 54, 57 or 73 ms plus the edit's own commands, which have not
been timed on the rig.
The undo of an add, a remove or a move dips as the route does, and so does the
remove that takes back a plugin an undo could not set as it was; parameters, bypasses and
the volumes never dip. A live switch dips once, around all its structural steps
(below).

The dip is no change of the rig's: it is **never logged**, Undo never offers it,
and a save, which captures under the live lock the dip holds, never sees it;
`GET /live`, which does not wait for the lock, gives the master's `gain` as the
level the dip will put back, when a dip was under way as its read began or as
it ended, or ran within it. The level comes back when the edit fails part-way
or raises, too. **A master volume set during the dip is not lost**: one through
the agent (the page's MASTER fader is `POST /live/parameter`) waits for the live
lock and lands after the level is back, its `previous` the player's level; one
that reaches Sushi beside the agent (a MIDI mapping Sushi serves itself) is seen when the agent reads the gain again, since it is neither
the floor nor the level from before, and is left as it is. Not seen: a change in
the instant between that read and the agent's set, or one to exactly the floor
or exactly the level it started at.

The answer to each edit carries `dip`: `made`, `ms` (how long the master was
down as the agent timed its two sets), `kept` (a level someone else set during
it, left), or `made: false` with `why` (a rig with no master track, a master
already at its floor, a gain Sushi will not read: the edit goes ahead). A gain
Sushi will not turn down stops the edit (502), after an attempt to put the level
back; one it did not confirm turning down is `not_held` like any change that
may have landed, though the edit was never sent, which errs on the safe side.
A level that cannot be put back after an edit that worked leaves the edit
standing and logged, with `dip.restored: false` and a `warning` saying the rig
may be silent, printed on stderr and in `/health`: in `last_error` (kind
`master`), which a later change may replace, and in `agent.master_down` (`at`,
`message`, and `level`, the level the dip meant to put back), which stays until
the master volume is set through the agent (by the page, an undo or a
live switch), a later dip puts a level back, or a
lifecycle command succeeds. **A save while it stands** writes `level` as the
master's, not the floor, and says so in the answer's `master`; once the player
has set the master again, a save writes theirs. After an edit that failed, the
answer's reason says both, as the edit's own error, with `code: "not_held"`:
a 504 stays a 504 with the call it left running, so its connection, a pedal's
included, is closed only once that call returns, and a 503 is a 502. **Not run against a live Sushi**: the order of the
calls and every failure above are shown against the fakes only, and nothing of
it has been heard.

### The load before an add

Before an add, the agent reads the load `GET /rig/load` reads, from the same
shared pw-top sample, so an add while a page polls costs no second run (#137).
Over 80 % of the block (`top.ADD_BUDGET`, the rig's `total_load`, the figure
the page's LOAD tile shows) the add is refused, `409` with `code:
"over_budget"`, the figure in its reason ("the rig is using 86% of its
21.333 ms block, over the 80% a live add may start from...") and `load`
beside it, before Sushi is asked anything. Every add, by any path, drops the
sample held and the pw-top run under way, so the next reading is of the rig
with it in; an add that waited for the live lock while another went in reads
the load again once it has the lock (a fresh pw-top run, about a second, which
other live changes wait behind), so two queued adds cannot both pass on one
reading. A load that cannot be read, for any reason (pw-top missing, failing,
slow or not runnable, a state file that cannot be read, a sample that cannot be
parsed, or nothing of the rig's measured), refuses nothing: the add's answer
says why in `load.why`, and the agent prints a warning; `load.measured` and
`load.budget` are there when it was read. Only `POST /live/add` is checked; an undo that
puts a removed plugin back, and a live switch's adds, are not. 80 % is a margin,
not a prediction: what the next plugin costs is not known until it runs. Not
run on the rig.

### Undoing an add or a remove

An add is undone by removing what it
added, its copy to stereo with it, through the remove's own path (read,
values, remove, read back), and only while the track is exactly the `chain`
the add left: anything else on it since is a chain the entry knows nothing
about, so that is `409 stale`. A remove is undone by adding the plugin back
through the add's own path, after the unit it followed in the chain before
as the remove grouped it (first on the track if it was first), with its copy
if it had one. It is bypassed by the very next command, so it is not heard at
the plugin's defaults while its values arrive; then every parameter value it
recorded is set, and then the bypass it had (on, if the remove could not
read it). The add's own command takes no bypass, so the moment between the
add and the bypass is one command long. If that place is
gone — the predecessor is no longer on the track, the track is gone, the
name or its copy's is taken — it is `409 stale` with the reason, and it is
not put anywhere else. What follows the predecessor now is not checked: it
goes straight after it. If Sushi refuses, fails or does not answer in time
anything after the add (the bypass, the read-back, a value), the plugin is
removed again and the answer is `502` saying nothing was put back and the
track is as it was (and, if that fails too, what the track holds, with `code:
"not_held"`); a call
still running keeps the connection open until it returns. Only an LV2 plugin is put back: a stray copy to stereo
removed as a repair is not recreated. Each undo is logged in the shape of
what it applied, an add's undo as a remove and a remove's as an add, with
`of` naming the op it undid; undoing an undo is still not built. A program
is not recorded, so a plugin whose state is a program alone comes back at its
default one. **Not yet run against a live Sushi**: that a processor added live
starts at the plugin's defaults and un-bypassed, and the values read and set
around an add and a remove, are shown against the fakes only.

## The amp

The neural amp runs in Carla, not Sushi, and
Carla cannot be read back, so what the agent holds is **what it last sent**:
`GET /amp` answers the model (its path and what the `.nam` declares) and each
parameter with its value, range, unit and whether the amp card puts it on a
fader (`panel`), with `known: "sent"` so nothing can present it as what Carla holds. It
is seeded for each run of the rig from the running config's `_amp`, which `up`
replays, and a parameter the config does not state is `null`, not a guessed
default. `POST /amp/parameter {"name", "value"}` sends one parameter, in its
own unit; a value outside the range is clamped and the answer says so. The
agent opens a TCP connection to Carla's OSC port (Carla serves OSC over TCP and
UDP; the send itself is UDP, which succeeds whether anything listens or not)
on the first send to a Carla, after any failure, and at most every two seconds
otherwise, so a fader's stream of sends costs one: no connection is `502` and
nothing is recorded. Every send also checks Carla's process is alive. That
proves a Carla is listening, not that it applied the value. Each change is in
`/live/log` (op `amp`), and `/live/undo` puts back what was last sent before
it, refusing as `stale` once something else was sent since. `POST /amp/model
{"model"}` plays another model of `amp/models` (a path only from this machine,
as `--amp-model`), refusing one trained at another rate than the rig's as
`doctor` faults it: **the sound stops for a moment**, because Carla is stopped
and started again on a rewritten project, alone, inside the group the agent
holds, with its knobs replayed; Sushi and everything else play on. If the new
model does not come up, the previous one is put back, and the answer says
whether that worked. The state file records the model, so `restart` keeps it.
It needs a rig this agent started (`409 not_held` otherwise), and is refused
while a lifecycle command runs, and while the state file does not name the rig
the agent holds. The agent is the only thing that writes to Carla: the Open
Stage Control panel's faders, which once did too through its listener, are
retired (#139). The one exception is a rig an older `up` started with the
panel, before the pull that retired it: its panel and listener keep running
the old code beside the rig until it is stopped, so for that run GET /amp
says `known: "panel"` and every amp write is `409 panel`, until a restart
stops them ([below](#a-run-started-with-the-retired-panel)). Run on the rig on 2026-11-02 from the web UI: the
output level followed its fader with no crackle, and a model change was about
1.2 seconds of silence (`tool/spikes/live_rig/RESULTS-ui-2026-11-02.md`,
step 6). In the tests Carla is a stand-in (an in-memory one, and a real UDP and
TCP listener).

**Whether the amp is wired** (#246). Carla can run, with its model loaded,
while the link from the guitar into `NAM:Input` or from `NAM:Output` into
Sushi is not made: the guitar goes in dry and the rig looks healthy. `GET
/amp`'s `wiring` and `/health`'s `agent.amp_wiring` say it: `{"wired": false,
"problems": [...]}` naming what is missing, `true` when every link NAM's
patchbay (`rig-amp.qpwgraph`) asks for is in the graph, `null` with why when
the graph could not be read, and `null` for the whole when no live Carla
runs. One look (`pw-dump` and `pw-link -l`, as `up`'s own check of the links)
per Carla run and ten seconds, shared by both and by a switch's decision, and
one at a time: callers while a look runs share it, and `/health` answers the
last look of the Carla run without waiting while a new one runs behind it. A
not-wired look is looked at again before a switch or the page's "Restart?"
rests on it, so one taken before qpwgraph made the links is no restart.
Not run against a real Carla and PipeWire: the parsing is `rig.link_problems`'s,
which is.

**Amp on** (#246). A run started with `--no-amp` keeps it through every
restart, and through every switch into the same rig (a revert, a channel
loaded or removed, an Undo). `GET /amp`'s `409 no_amp` then says `amp_on: true`
and the `rig`, when the running config has an amp, and `POST /rig/restart
{"amp": true}` restarts with the amp, refused for unsaved work as any restart
is. A switch to another rig drops the request: see below.

**Add amp** (#246's cause 1). A rig whose file has no `amp:` (one made with
New rig, or one whose amp was never written) gets none from a
restart, Amp on or a save. `GET /amp`'s `409 no_amp` says `add_amp: true`
and the `rig` when the running rig's file has no `amp:` (a rig of channels),
whether or not the run asked for the amp: a different case
from `amp_on`, which is a run with no amp on a file that has one. `POST
/amp/add {"model", "rig"?, "discard"?}` writes `amp:` into the file, above
its channels (`rigedit.with_amp`): NAM, `amp/models/<model>`, and each
parameter at the amp's default (`amp.DEFAULTS`, as a save writes an amp,
`rigedit.new_amp`). It goes the way a channel load goes: the lifecycle lock
(`busy: "amp add"`), then the live lock; written in place with `write_rig`,
comments kept; the file as it was kept for Revert… (`kept_before`); one
Undo (`act: "add_amp"`, `apply="switch"`, label "add amp <model>"); what git
says of the file (`library`), read outside the lock. Then the running rig is
switched into its file (`_revert_switch`), always by restart, since Carla
comes with the rig (`why` has `amp`), and with the amp even for a run
started with `--no-amp` (`amp_on`: the switch sees the run as asking for
the amp, and its `up` drops `--no-amp`). The answer carries the switch's
`how`, `why`, `warnings` (what that `up` said of the amp) and `entry`
(`args.amp_added`). Refused, nothing written: 400 for a body of the wrong
shape, or a model that is not a file of amp/models (a path from this
machine only, as `POST /amp/model`), cannot be read (`unreadable`) or was
trained at another rate (`wrong_rate`); 409 `busy`, `no_rig`,
`v1`, `changed` (`rig` is not the running rig), `has_amp` (the file has an
`amp:` already: a model is changed with `POST /amp/model`), `rig_problem`,
`plugins_missing`, and `unsaved` for live work no save has written, unless
`"discard": true`, since the restart drops it. 409 `not_switched` (or 504)
with `written: true` when the file was written and the rig did not come up
playing it. Not run against a real Carla or on the rig.

## Switching rigs live

`POST /rig/switch {"config_name"}` (and a
rig-stepping footswitch (#191), or a
Program Change, which takes the same path) turns the running rig into another
rig of `config/rigs/` without restarting Sushi where the live operations can
do it: the processors that differ are removed, moved and added, the
parameters and bypasses that differ are set, the amp's parameters that differ
from what the agent last sent are sent to Carla (the call `POST
/amp/parameter` makes), and the rig is read back and checked against the next
rig's config, and against every value the switch set, before the state file
names it. Carla cannot be read back, so an amp step is checked only by Carla
answering. The
answer says `how`: `live`, or `restart` with `why` -- every reason, by code.
What restarts: a different amp model, or an amp in one rig and not the other
(Carla loads a model only as it starts, and is started, with the patchbay
wired through it, only with the rig), a track added, removed or
reordered or of another shape, a channel on another input, a different host
config or MIDI map (`cc_mappings`, which Sushi loads only with the config), a
program or property to set, a rig run with `--amp-model` or a model chosen through
`POST /amp/model`, a next rig with an amp while the running rig's Carla is not
running (`amp_down`) or runs with its links not made (`amp_unwired`, from the
wiring above; #246: with no amp step, a live switch used to keep a dead or
unwired Carla and the guitar played dry), a rig changed by hand
since it came up in a way the plan cannot follow, a step that fails, and a
read-back that is not the next rig. A switch that fails part-way restarts into
the next rig, and brings the previous rig back if that restart fails; if the
restart cannot even take the rig down, `/health` and the answer say the rig is
**half-switched**, naming both rigs, and nothing more is tried: read `/live`
and bring it down and up by hand. Of the eleven rigs as they were on 2026-11-07
(kept under `tool/tests/fixtures/rigs/`), 72 of the 110 ordered pairs are
live (26 while the amp's parameters were a restart); the rest have an amp on
one side only, or other tracks. The rigs in `config/rigs/` have changed since
and will again, so no count of them is kept here or pinned by a test. A rig run with `--no-amp` keeps it
only into the same rig (`keeps_no_amp`); a switch to another rig drops it
(#246), so a next rig with an amp is a restart that brings Carla (`amp_down`),
its `up` without `--no-amp`, and a next rig with none switches live and asks
for the amp from then on. Before, the request was carried into every switch,
and the owner switched to a rig with an amp and heard none. One `op: "rig"` entry goes in
`/live/log` either way, and undo stops at it. A rig that would not compile is
refused (`409 rig_problem`) with the running one left playing, by the page, a
pedal or a reload alike. So is a switch decided as a restart whose `up` would
refuse the next rig: it is checked as `up` checks it, compiled and wired
against the live graph, before anything stops (a stereo channel on a one-port
role without `mono_to_stereo`, or a device unplugged), and the refusal ends
"Nothing was stopped: <rig> plays on." (or, when the rig's Sushi or amp is
not alive, "Nothing was stopped, but <rig> is NOT playing: ..."). A live
switch wires nothing, so it is not asked first: a machine file edited since
the rig started does not hold it up. It is asked if the live switch fails:
a failed live switch restarts into the next rig, and where that `up` would
refuse it, the rig it was is restarted instead, at the song it was on
(`ok: false`, `switched_back: true`, `rig_problem`; `half_switched`, with
how many steps were applied, if it could not be taken down; "nothing is
running" if its `up` failed), or, when no step had been sent, nothing is
stopped. A take finished before the switch is named either way. With no rig
to go back to, the restart into the next rig goes ahead.
So is one
that loads a plugin `plugins/` lacks (`409 plugins_missing`, #188), with the
words `sushi-rig up` refuses it in: each plugin, where it is instead, and the
command that puts it there ([Plugins](plugins.md)). A revert or a channel
load that would switch the running rig into such a file is refused
the same way before the file is written. `POST /rig/up` refuses such a rig
(`409`), through `up`'s own check, before anything is started, and
`POST /rig/restart` before the running rig is stopped, so it plays on. Run on the rig on
2026-11-02 between electric-chorus-2 and electric-delay: both switches were
live, in about 0.4 to 1.2 seconds, with no pops or clicks heard
(`tool/spikes/live_rig/RESULTS-ui-2026-11-02.md`, step 7); switches by restart
were measured through a loopback on 2026-11-12
(`tool/spikes/live_rig/RESULTS-loopback-2026-11-12.md`). The steps of a live
switch that add, remove or move a plugin, or set the amp, are not recorded as
run on the rig. Those that add, remove or move are made inside **one dip of the
master** (#137, [the dip](#the-dip-around-a-chain-edit)), from before the first
to after the bypass that follows the last add; the parameters, which may set
the next rig's master volume, come after the level is back. A switch that fails
part-way puts the level back before it restarts. Its answer carries `dip`.

## Saving the running rig

`POST /rig/save` is the web UI's Save. It captures the running Sushi under the agent's live lock (and the
amp's), so no change lands between the capture and the log entry, and folds it
into the running rig's file with the same `save_rig` `sushi-rig save` uses:
in place, keeping the file's comments, a send level moved live written back as
the channel's `level:`. The amp is what the agent last sent Carla; a run with
no amp leaves the file's `amp` alone. `{"name": ...}` is "save as": a new
`config/rigs/<name>.yaml` beside it (another rig's name is refused, `409
taken`), written fresh, so without the source's comments, which then **is the
running rig**: the state file names it as a live switch would, so `restart`
brings it back, the next plain save writes there, and `/health` and `/rigs`
say it. If the new file cannot be made the running rig, the answer is a 500
saying the file was written and the rig still runs under its old name, and
nothing is logged as saved. **Plugins added and removed live are saved** (#32): the agent hands
`save_rig` its log's account of them (`agent.live_edits`: what was added, to
which track, with its URI and defaults, and what was removed, since the
newest save, rig switch or the rig's start, whichever is latest, each name
as its last edit left it, an undo counted as what it applied). It is found
by walking the log back from its newest entry to that point, under the live
lock, so a save costs the entries since the last one; a save's entry carries
the plugins added live it wrote, with their defaults (`args.added`), which
the next save starts from. `rigfile.fold_state` then writes the
chains as they run: a removed plugin's entry goes, with the comment lines
above, inside and beside it (yamlmerge's rule for an entry that moves: the
comment directly above a chain's first entry is that entry's unless a blank
line sets it apart as a heading; this is a chain's rule only, and the comment
above a rig file's first channel stays); an added one gets an entry at its captured
place, written as the rig files write a plugin — `name`, `uri`,
`bypassed: true` only if it is, and `parameters` only for the values that
differ from its defaults — and keeps to that on later saves; a move keeps
working as it did. The compiler's sends, return and copies to stereo never
appear. The log only explains a capture, it never changes one: a processor
the capture names that is neither the file's nor added to that track by the
log, or a plugin of the file missing from its chain with no remove of it in
the log, is still `409 not_saved`, as a capture of a different rig. What the
file holds is known by track and name: a name removed and added back on the
same track with the file's URI (an undone remove) is the file's own entry,
comments and all; with another URI, a new entry in its place; on another
track (removed from one channel, added to the next), an entry on that one.
`sushi-rig save` has no log, so they refuse any plugin added
or removed live, saying only the agent's save can write it. Tested on copies
of committed rigs: an add, a remove and a move saved into
`config/rigs/accustomed.yaml` change exactly those entries. A save in place
writes the file the rig runs from whatever it is called (`Guitar.Vocal.yaml`
compiles, so it saves); only a name chosen for a new file is checked. Refused
for a run an older `up` started from a v1 config (`409
v1`: it has no rig file to save into; a restart runs the rig of its name,
since the v1 configs were retired, #218), and while a lifecycle command runs
(`409 busy`). **The file is written, never committed**: committing in your
checkout is your call, and the answer gives the commit it sits on, what git
says of the file itself (untracked, changed, unchanged) and whether other
tracked files are changed (`take.library_state`, `save.file_git_state`). **A Save as whose file waits for a restart** (a pedal assigned to a volume,
or a channel added to the file, #192) makes the running rig the new file's
by name only: the config recorded for the run stays the one Sushi loaded,
renamed (`renamed_running`), since a compile of the new file would claim
cc_mappings, MIDI inputs or tracks Sushi never loaded, which the pedals'
listener and the next live switch read. The answer's `restart` says why,
as `rigfile.diff` gives it, and the note says it plays at the restart. A
save is `op: "save"` in `/live/log`, logged only once it has wholly happened,
with the file and that state; undo passes over it to the change before, which
leaves the rig unsaved again. Save and Save as were run on the rig on
2026-11-02 (`tool/spikes/live_rig/RESULTS-ui-2026-11-02.md`, step 8; the
fifteen lines a first save rewrote there are what #117 fixed), and rigs saved
from the laptop are committed in `config/rigs/`. **Saving a plugin added or
removed live has not been run against a live Sushi**: shown against a fake
capture and real rig files.

### A run started with the retired panel

A pull does not stop a rig that is playing. A run an older `up` started with
the Open Stage Control panel (its state file says `"mode": "panel"`, or
records a `listen` or `open-stage-control` child) still has the panel and its
SAVE listener running the old code in the rig's group: the listener's SAVE
writes the rig's file, and its faders write to Carla, where the agent cannot
see. So until it is restarted (`sushi-rig restart`, or the page's Restart),
which stops them and starts the rig without:

- Save, Save as, recording, an edit of the running rig's file, Add amp,
  loading or removing a channel, and every amp write are refused, `409
  panel`, saying to restart. A revert, and an Undo that switches the rig
  back, are refused too, and answered with `"discard": true`, since they
  restart it.
- A switch, from the Rigs tab, a setlist or a Program Change, is a restart
  (`why` says `panel`), never live: switched live, the old SAVE would write
  the next rig's sound into the previous rig's file.
- /health's rig says `"panel": true`, and the page offers no Save and no amp
  change, and says why.

Live parameter, bypass and chain changes are not refused, as they were not
while the panel was current. Shown against stand-ins only: no panel run has
been upgraded on the rig.

## New rigs and channel edits

What the Rigs tab's New rig and a channel's panel call. `POST /rigs/new` writes
a new `config/rigs/<name>.yaml`: the channels asked for, each a name, an input
role and `mono` or `stereo`, and a master on `monitor-out` (as `convert`
writes every rig's), with empty chains, unless a channel says `from: {rig,
channel}`, which copies that channel's chain and `level:` from that rig's
file as it stands now (not as git last committed it: a tone saved and not yet
committed is the one you hear; the answer says what git says of that file,
read just before the lifecycle lock is taken, so before anything is written). Each plugin is named for the new
channel as a load names it (`<channel>_<base>`, below), so two channels may
start from one channel, and a rig's channel from that rig's own.
`POST /rigs/<rig>/channels/add` adds a channel to the end of a rig file, and
`POST /rigs/<rig>/channels/<channel>/input` sets a channel's input, its
width, or both. Both edit the file in place with `write_rig`, keeping its
comments: tested on copies of the committed rigs, an add changes exactly the
channel's four lines and an input change exactly its line (two with the
width). **The compiler decides, not the agent and not the page**: every
draft goes through `rig.compile_rig_draft`, which parses, compiles and wires
it offline exactly as `up --rig` does, against the run's machine file (the
one the running rig was compiled against, or this host's with no rig of
channels up), and nothing is written unless it passes. A refusal is `409`
with the compiler's or the patchbay's own words and a `code`: `rig_problem`
(more than three channels, with the arithmetic; a channel name used twice or
not a name; a width the role cannot give; a role the machine file lacks),
`name` (the naming rule, `save.validate_name`), `taken`, `no_source` (a
`from` naming no rig or channel), `no_channel`. The wiring is the part that
knows the roles: a stereo channel on a one-port role without
`mono_to_stereo`, a mono one on a pair and an unknown role are refused by
`patchbay_for`, which compiling alone does not call, so `compile_named_rig`
on its own would accept a rig `up` then refuses. **The machine file is never
written**: a role you need and do not have is said with the lines to add
under `roles:` (`machine_hint`), and you add them. Two channels may share an
input (one port fanned to two engine inputs). `GET /machine/roles` gives the
page each role's ports, `mono_to_stereo`, the widths it can feed and whether
it can take the master (each the patchbay's answer, with its reason), which
of the running rig's tracks use it, and the ceiling as the compiler refuses
a fourth channel. Which roles are inputs and which outputs is read from
their names (`-in`, `-out`), since the machine file does not say.

**An edit of the running rig's own file** plays once the rig is reloaded
from it (`POST /rig/reload`, below, #142): the answer has `takes_effect:
"reload"`, `offer: "reload"`, and `how_reload`, what the reload would do now,
`live` or `restart` with `why` (`rigfile.diff`'s reasons and the state's
blockers, as `_would_restart` decides them for a revert: `track_added`,
`wiring`, `track`, `track_order`), and the page offers Reload saying "Live"
or "Restart?". It is **refused while the rig holds changes the agent saw and
no save has written** (`409 unsaved`, naming the newest): the reload that
plays the edit would drop them. Save, then edit. (Save
itself would still work after an edit: a capture says nothing of a track the
rig does not have yet, so the file keeps the new channel. It is the reload
or restart that would lose the work.) `POST
/rigs/<rig>/channels/<channel>/move {"direction": "up" | "down"}` swaps a
channel with its neighbour in the file by the same rules, the channel's
comments moving with it (`yamlmerge` matches entries by name); `edge` for a
channel already first or last, `no_channel` for one the file lacks.
`POST /rigs/<rig>/amps {"form": "none" | "shared" | "per_channel", "rig"?,
"model"?, "keep"?}` writes nothing: it answers the rig (`rig`, the set-up
screen's draft, else the file) in that amp form, as
`rigfile.with_amp_form` converts it (ADR-0003): to an amp per channel each
channel behind the shared amp gets a copy of it, plugin, model and knobs;
to one shared amp the first channel amp's (or `keep`'s), refused `409
amp_form` with `problems` for amps on two inputs or two models and no
`keep`; `model` for a shared amp where there was none. Counted, not netted out, so a knob turned and turned back still asks
for a Save, which loses nothing. Another rig's file can
be edited whatever is playing. A write is refused while a lifecycle command
runs (`409 busy`, as every route is), and holds the lifecycle lock itself
and, for the running rig, the live lock, so no restart, switch or live change
lands between the check and the write. **Never committed**: the answer gives the commit and
what git says of the file, as a save's does, read once the lifecycle lock is
let go and within the write's deadline: a git that does not answer leaves
`library: null` with `library_note` saying so, never a rig stuck busy. A new
rig whose name sorts before others **moves their Program Change numbers**
(program *n* is the *n*th file by name): the answer then has `programs`,
which rigs moved from which number to which, and the page shows the table,
since a pedal preset set for one rig would select another. The order rule
itself is unchanged.

**The machine file goes with the run.** A draft is checked against the
machine file the running rig was started against (the state file's
`machine`), and the restart and the switch that play it are started against it too: `restart` passes it to `up` (`up --machine`,
which the CLI takes with `--direct` only, since the agent takes no path from
a request), and every switch by restart carries it (`switch_steps`); this host's file
(`machines/<hostname>.yaml`) need not be the file the rig was checked or
compiled against.

### A restart refuses to drop unsaved work

Every `POST /rig/restart` (the
page's restart after an edit, the picker's, the CLI's `sushi-rig restart`
through the agent) reloads the rig's file, so it is refused, `409 unsaved`
naming the newest change, while the agent saw changes since the last save;
`{"discard": true}` (`sushi-rig restart --discard`, or the page's second
tap, "Restart anyway, dropping them") restarts anyway. Not refused when
there is nothing to keep or no way to know: Sushi's process is gone (the
work went with it, and recovery must not wait on a Save). A stop and a switch to
another rig still drop unsaved work, as they always have. Remote callers are treated as
`POST /rig/save` treats them, no differently: a write needs no loopback peer,
since Save writes the same files without one; the agent binds to localhost,
and `--host 0.0.0.0` stays your call. **On the rig**: a channel added from the
page and played after the restart it offers has been done (a vocal channel on
electric-chorus-2, at Sonny's word; MANIFEST, 2026-11-14). `POST /rigs/new` and
a channel's input change are not recorded as run against a live Sushi: the
rigs they write are shown to compile and wire as `up --rig` would.

## Setting up inputs and devices (#408)

The set-up screens' four routes (agent.py's set-up block; decisions in
iosetup.py; design and the screens still to build in
`docs/design/io-setup.md`).

- `GET /devices` reads one `pw-dump` and lists this machine's devices and
  their physical ports, each with the roles and controllers of the machine
  file that name it, and gives every role and controller with whether its
  port is plugged in. Unplugged is a warning, never a refusal. Without
  PipeWire the roles still come back, with `devices` null and
  `graph_error` saying why. `options` are the set-up screens' dropdown
  lists: the roles a channel can come from, those the master can go to,
  and what a port can be named as.
- `GET /machine` gives the machine file's roles and controllers and a
  `hash` of the file as read.
- `POST /layout/check` takes an edit of the machine file and, optionally,
  a rig file's data, and answers whether they fit Sushi's 8 inputs, 8
  outputs and 32 tracks, with which input and output each track takes and
  each track's `kind` (`channel`, `tuner`, `group` with its `group`, or
  `master`, by the compiler's own tests of a track). The rig is compiled and wired as `up --rig` would compile and wire it, so a
  refusal is the compiler's own words. Given the rig's `name` as well, it
  says whether that rig is the one up (`running`) and, if so, what a save
  would restart (`restart`, the reasons a reload would restart rather than
  apply live). Writes nothing.
- `GET /rigs/{name}/layout` gives a rig file as data (`raw`), for the set-up
  screen to edit as a draft, whether it is the rig up (`running`), and two
  hashes of the file as read: `hash`, of what a layout save overwrites
  (each channel's name, input, amp model and group, the shared amp's model
  and `input`, the master's output and the recording groups), and
  `amps_hash`, of every amp's plugin and knobs, the shared amp's and each
  channel's.
- `POST /rigs/{name}/layout {"layout": {"channels", "amp", "master_output",
  "groups"}, "hash", "amps_hash"}` writes what the set-up screen edits of a rig: its channels'
  order, input, amp (`"none"`, an own amp's `{model}`, or null for the
  shared amp's or none) and recording group, the shared amp's model and
  `input`, the master's output and the recording groups: `null` for none
  (a stem per channel, no `recording:`), `[]` for the master alone with no
  channel stems. An amp that gives `parameters` (not empty) is written
  whole, plugin and knobs, over the file's: the set-up screen sends them
  after an Amps conversion. Any other amp keeps the file's plugin and knobs
  while its model stays. It is a rig file
  edit like the others: compiled and wired before it writes, comments kept,
  refused over unsaved work on the running rig, and answered with
  `takes_effect` and `how_reload`, and with `hash` and `amps_hash` as
  written, for the next save. It needs the `hash` the read answered (400,
  nothing written, without one) and refuses (409 `stale`, nothing written)
  a file whose `hash` has changed since, checked under the rig files' lock:
  another writer's change to what it overwrites. A change only to what it
  keeps (knobs, chains, comments) is not refused. It also needs the
  `amps_hash` the read answered (400 without). That is checked, under the
  same lock, only when the write would change any amp's plugin or knobs
  (an Amps conversion either way, with knobs or none, Remove amp, a new
  model): then it is refused 409 `stale`, nothing written, if any amp's
  plugin or knobs changed since the read. A save that leaves every amp's
  plugin and knobs as the file has them is not checked against it, so
  knobs saved elsewhere since are kept.
- `POST /machine` is the Save, the only route that writes the machine file.
  It takes the same edit and the `hash`. A role's edit patches it: what it
  gives changes, null takes a key away, the rest is kept. It refuses (409,
  `problems`, nothing written) a file changed since it was read (`stale`),
  a save while the agent is busy (`busy`), and (`machine`) an edit `machine
  check` would refuse, a role taken away that a rig of config/rigs/ still
  uses, a role rewired (its ports, `mono_to_stereo` or `kind`) so that a
  rig naming it would no longer compile and wire, said with the rig's name
  in the compiler's words, a role taken away or rewired while a rig file
  will not read, and, when a graph can be read, a kind its ports'
  direction contradicts. `POST /layout/check` says the same before Save.
  Both answer `warnings`, which refuse nothing: a kind not checked (no
  graph, or its ports not plugged in), and a rig naming a rewired role
  that does not come up on this machine as it is, for the same reasons
  after the edit (one the edit gives a new reason is refused, with that
  reason). The graph is read only for a role with a kind whose kind or
  ports change, and before the Save takes its lock, so a slow `pw-dump`
  holds no start, switch or pedal up; a stale `hash` is refused first.
  It keeps every comment and every key it does not edit. A running rig
  keeps its wiring until it is next started, reloaded or switched, each of
  which reads the machine file as saved.

A role may now carry `label` (what the screens show; at most 40
characters, one line, no tab or other control character) and `kind` (`instrument`, `mic` or `output`), and a
controller a `label`. `machine check` checks both; the compiler and the
patchbay never read them.

## Assigning a pedal

What a unit's pedal key and a channel's Pedal call (#192). `POST /rig/midi/assign` writes one
control of the device the running rig's map is for into that rig's file's
`midi:` (the shape is [MIDI](midi.md#the-device-model-191)'s):

```bash
curl -X POST localhost:8029/rig/midi/assign -d '{"control": "a", "bypass": "board/drive"}'   # A turns the drive on and off
curl -X POST localhost:8029/rig/midi/assign -d '{"control": "b", "mute": "vocal"}'           # B, the vocal channel
curl -X POST localhost:8029/rig/midi/assign -d '{"control": "pedal", "volume": "lead"}'      # the pedal rides lead's volume
curl -X POST localhost:8029/rig/midi/assign -d '{"control": "pedal", "parameter": "lead/hall/Mix"}'
curl -X POST localhost:8029/rig/midi/assign -d '{"control": "pedal", "blend": ["clean", "lead"]}'
curl -X POST localhost:8029/rig/midi/assign -d '{"control": "pedal", "blend": ["clean", "lead"], "fades": {"clean": [0, 60], "lead": [30, 100]}}'   # its cuffs (#222)
curl -X POST localhost:8029/rig/midi/assign -d '{"control": "a", "none": true}'              # A does nothing on this rig
curl -X POST localhost:8029/rig/midi/assign -d '{"control": "c", "none": true}'              # a stale line on C dropped (#266)
```

- **One control, one thing.** The control's own entry is changed in place,
  keeping its comment; a control not in the map yet is added at its end. A
  control that did something else is moved (the answer's `change.moved` says
  from what); a blend turned round, the same control on the same two
  channels with heel and toe the other way (the page's **Swap**, #222), is
  not a move but `change.swapped`. A blend may carry `fades`, its channels'
  cuffs ([MIDI](midi.md#where-each-channel-fades-the-cuffs-222)): written
  as given (both channels, in the blend's order, or no key when both are
  `[0, 100]`), a channel the request does not name keeping its own; kept as
  they were when a blend of the same two channels comes without them, and
  mirrored by a Swap, each channel's span to `[100 - to, 100 - from]`;
  dropped for any other target. `change.fades` and `change.fades_was` say
  them after and before, and the note says "fading clean 0-60%, lead
  30-100%" when they moved. Another control taken off the same blend loses
  its cuffs: its `change.replaced` entry carries them as `fades`, and the
  note says they were dropped. `fades` beside anything but a blend, or
  beside `"none": true`, is a `400`. A change of a blend's curve played live
  sets the pedal's sends again at its last value
  ([MIDI](midi.md#where-each-channel-fades-the-cuffs-222)). Another control with the same binding on the same target
  is taken off it (`change.replaced`): choosing A for an effect B switched
  means A instead of B. A blend's pair is the same target in either order
  (`rigedit.same_target`): the wah on `[vocal, board]` takes the pedal off
  `[board, vocal]`, since both drive the same two volumes. `none` takes the control's entry out; a map left with
  no controls and no `programs` is taken out whole, so the rig no longer
  waits for a pedal it does not use. The map's list is matched by `control`
  when the file is written, so a control taken out of the middle takes its
  own comment and leaves the others theirs.
- **Which device.** The map's own `controller`, which an assignment's
  `controller` must match (`409 controller`). With none, the one device in
  the machine file with a `type` is written in (`change.controller_set`);
  several is `409 which_controller` with their names in `controllers`, and
  the assignment again with `controller` writes it.
- **A switch with a job is refused** (#266): `409 job`, with the job in
  `job`, nothing written. A job beats a rig's map: "C is Next on every rig:
  its job is sonny-dewfall-XPS-9320.yaml's, and a job always wins over a rig's
  pedal map, so C cannot be assigned here. Give it another job, or none, in
  sonny-dewfall-XPS-9320.yaml to free it". The machine file is where a job is
  changed. `none` on one is never refused: it is how a rig file's line on it,
  which is not used, is dropped (the Pedals tab's **Drop**), written, live and undone as
  taking any control off is.
- **The compiler decides.** The edited file goes through
  `rig.compile_rig_draft` against the run's machine file, as a channel edit
  does, and nothing is written unless it passes: `409 rig_problem` with
  `compile_midi`'s and `check_rig`'s own words for a switch given a volume, a
  pedal given a bypass, a control the device does not have, a target the rig file does not have (a plugin added live
  and not saved is one), the master's volume, or two drivers of one volume.
  `400` for a body of the wrong shape: not exactly one binding or `none`, a
  target that is not text (a blend, two), a key nobody reads.
- **Live where only the agent's bindings change.** Sushi loads its
  `cc_mappings` with the config. An assignment whose compile leaves the
  running config's `midi` section as it is (a footswitch on a bypass or a
  mute, the pedal on a blend, its Swap: [the agent's own](midi.md#what-the-agent-does-with-a-pedal)),
  and every one of whose bindings names a processor the running rig has
  (its config's tracks and plugins, less those removed and plus those added
  through the agent since the last save or switch: `assignment_not_live`),
  is applied at once: the running config's `_midi_agent`, and the controller
  in its `_meta`, are replaced by the edited file's (written whole, through a
  scratch file and a rename), and the running listeners take the new plan in
  place (`_midi_swap`): nothing stops, so a press queued or a heel's
  silencing in flight goes on, and a switch's state is kept where its
  binding did not change. The answer is `how: "live"`.
- **Sushi's mappings tried live (#210).** One whose only difference is
  Sushi's `midi` section (the pedal on a volume or a parameter) is
  written, then applied with elkpy's `connect_cc_to_parameter` and
  `disconnect_cc` on one connection under the live lock (`Live.connect_cc`,
  `disconnect_cc`, `cc_connections`; `Agent._midi_cc_live`), and Sushi's own
  list read back: every mapping added there, every one removed gone, and
  exactly what the change leaves where a remove reached (Sushi's disconnect
  takes the processor's other mappings on that CC and channel too, which
  the agent connects again: [MIDI](midi.md), #425). Then
  the running config records the new `midi` section beside the bindings, and
  the answer is `how: "live"`. Not tried where `live_cc_plan` says it cannot
  be (a mapping on a MIDI input Sushi did not open at its start, or on a
  processor the running rig does not have), nor where the agent's Sushi
  connection lacks the calls. Refused, unconfirmed or not in the list read
  back: undone as far as Sushi lets it, and the restart below, with `why`
  `midi_live` saying what happened. **Shown on a real Sushi 1.3.0** (its
  dummy frontend, `tests/test_cc_siblings_sushi.py`): it honours the calls
  on a running rig, each changing what Sushi lists, and the live change is
  answered live ([MIDI](midi.md#assigning-from-the-page-192)). **Not yet
  heard**: a CC on the wire then moving the parameter, which needs the rig.
- Any other (a target in the file but not on the running rig,
  `not_running`; a volume pedal or blend whose mapping drives one send of
  a channel the running rig has two of, panned live or in the file it
  started from, `two_sends` (#141); anything `rigfile.diff` must restart
  for) changes what
  Sushi maps or names what it does not run: `how: "restart"`,
  `offer: "restart"` and `why`, `rigfile.diff`'s reasons as a channel edit
  gives them (`midi`, and `host` when the rig had no MIDI input before), and
  until that restart the pedals do what they did. The listener keeps
  planning from the running config, not the edited file
  ([MIDI](midi.md#assigning-from-the-page-192)). If the write outlasts the
  answer's deadline (`504`), the listener follows what it left once it is
  over (holding the lifecycle lock as `busy: "MIDI"`); a write that finds the
  run changed by then (a restart or a switch since: the state file's
  `started_at`, `config` or `rig` not as read under the lock) writes nothing
  and is not followed. The running config and the state file are written
  whole: to a scratch file of their own, flushed, and renamed over, keeping
  the file's permissions.
- **Nothing to change is not a write.** `none` for a control the map does
  not have, and an assignment the map already says, answer `how:
  "unchanged"` with nothing written (and never `which_controller`); `none`
  for a control no device the map could be for has is `409 no_control`.
  That restart reloads the file, so an assignment that needs it is refused
  while the rig holds unsaved changes (`409 unsaved`), as a channel edit is ([above](#new-rigs-and-channel-edits));
  one that plays at once loses nothing and is not, nor is one tried live
  (above): if it falls back, the restart it offers is itself refused until
  the work is saved or dropped. The page answers `unsaved` with **Save &
  assign** (#210): the save, then the same assignment, whose answer offers
  the restart.
- **Behind the file.** `GET /midi`'s `behind` is `map_behind` of the running
  config and a compile of the rig file as it is now (`midi`, `agent`, and
  `restart` when Sushi's half differs), which the desk's message line says
  waits for a restart (#210).
- **Only the running rig**, from `config/rigs/` (`409 no_rig` otherwise).
  Under the lifecycle lock (`busy: "rig file edit"`) and the live lock, as
  the channel edits are; behind [the one guard](#another-sites-page-and-dns-rebinding).
  Never committed: the answer gives what git says of the file. Not in
  `/live/log`; the one Undo puts the file back ([One Undo](#one-undo)), and
  the map with it as the assignment applied it: the agent's bindings and
  Sushi's mappings live where the assignment's were (`_undo_bindings`, by
  the same `_map_plan` and `_map_cc_live`), else a restart offered.
  `assignments` in the answer is the file's `midi:` after it.

**Linked.** A listener links its pedal to Sushi's MIDI input, by the ALSA
names (client `Sushi`), when Sushi maps something of it (the rig's map's
controller, with cc_mappings), at its start, when the pedal is plugged in and
when a Sushi starts; a link already there is left as it is, and one this
agent made that the plan no longer asks for is taken down, never one it did
not make. `/health`'s `agent.midi.feeds` say `linked_to_sushi` (from ALSA's
list), `link_wanted` and `link` (why), and each change is a line on stderr:
[MIDI](midi.md#linking-the-pedals-to-sushi-210). Without the agent no link is
kept; `up` with no agent (and `--direct`) links the rig's own pedal once, by
the same rule.

**Opened again.** A port whose read fails (the sequencer's input
overflowing, say) is closed and opened again after 1 s, 2 s, then every 5 s
(the rig review's B7). Meanwhile its feed in `agent.midi.feeds` is `failed`,
with `reopen_in` (the seconds to the next try; null once a try finds the
pedal unplugged and waits for it instead) and `read_failures` (the failures
and failed reopens so far, kept while the listener runs). Each fault is a
line on stderr and its reading again one more: a failure is said unless one
already said has not yet read again, so a port failing again soon after it
read again, before the listener's count starts over, is said again, and the
last line about a port is always what it is doing. Reading again is a read
that did not fail with the pedal plugged in, not the port opening: a port
that opens and fails its first read every time is one line, not two every
5 s.
The reopened port subscribes to the pedal again and asks for the same link to
Sushi. A link taken down by hand stays down while that Sushi runs, across a
reopen and a listener restarted by a re-plan, until the next `up`, restart
or switch (#233): [MIDI](midi.md).

**Heard.** `/health`'s `agent.midi.seen` is the last message from each
control of each device the listener reads, bound to anything or not:
`{controller: {control: {count, value, ago}}}`, `ago` in seconds on the
agent's clock. Which control a message is from is the machine file's word
(its CC or note and the controller's channel); a message no control sends is
not counted there (`last` still says it). Kept across re-plans and restarts
of the listener, while the agent runs. A dictionary lookup on the agent's
loop per message: nothing near the audio. It is what the Pedals tab's lights read,
and is a check that the board sends, not a learn.

**Not run on the rig**: no board has been plugged in. Tested against the
agent's real route, the real compiler and `write_rig` on copies of a rig file
in a temporary checkout, and the agent's real listener on a fake port
(`tool/tests/test_agent_midi_assign.py`).

**A switch with a job** (#224: C's Next, D's Mute all) does its job on every
rig: a job beats a rig's map (#266). Assigning one is refused (`409 job`,
above). A rig file that already has a line on one still compiles and plays,
without the line, and `up` warns of it; `GET /midi`'s `ignored` lists such
lines (`{control, job, line, said, warning}`), which the Pedals tab shows as "Old line"
with a Drop. What such a line names is never checked (a plugin or a channel
gone, the master's volume, a second driver): the map's targets are checked
where it is compiled against its controller, and these lines are left out
there, so they never stop a rig, a save, a channel's removal or load. #224's `jobs_lost` is gone: a job is never lost now.

## Mute all (#224)

The master out to the monitors muted, from the page or from a switch whose
job is `mute-all` (the FBV's D; [MIDI](midi.md#c-is-next-and-d-is-mute-all-224)):

```bash
curl -X POST localhost:8029/rig/mute -d '{"muted": true}'    # {"ok": true, "muted": true, "was": false, "kept": true}
curl -X POST localhost:8029/rig/mute -d '{"muted": false}'
curl localhost:8029/health | jq '.rig.muted, .agent.mute'    # true, and its last change: {muted, by: "page" | "d", at}
```

- **The master track's own mute**, set over gRPC with the read-check-set of
  any live change, on one connection under the live lock. Sushi applies a
  track's mute after its plugins, so on the master it is what the monitors
  get, and nothing upstream: each channel's stem plays on, and takes keep
  recording every channel (the take's `master.wav` is what reached the
  monitors, so it is silent while muted). A channel's own mute is its send
  bypassed (#210), another switch: releasing Mute all leaves it as it was.
  Measured on a running Sushi 1.3.0 with the rig's own compiled guitar_vocal
  (`tool/spikes/master_mute/`): the master to digital silence, both stems at
  their level, a vocal muted alone still muted once Mute all was released.
- **Kept in the state file** (`muted: true`, only while muted), written under
  the live lock so a live switch cannot write the file between the two, and
  in the agent's own record of the rig it holds (`Supervisor.keep_muted`),
  which a restart falls back to when the file is gone. `/health`'s
  `rig.muted` reads the file, and `status` prints `master MUTED`. A live
  switch never plans the master's mute (`rigfile.diff`), so it holds; a
  switch by restart and a restart (`rig.restart_arguments`) run `up --muted`,
  which loads the config with the master already muted
  (`rigfile.muted_master`): the new Sushi is silent from its first sample.
  Both wait for a live change in flight before they read the file (the
  live lock, taken and let go: `_switch_held`, and `_run_lifecycle` for
  every restart, `{"discard": true}` included), so a mute that lands as a
  switch starts is not lost to it. After an `up` or a restart of a run the
  file says is muted, the agent reads the master's mute back
  (`verify.mute_problem`): one that did not apply is set, and said in
  `/health` (`last_error`, kind `mute`) and on stderr. A `down` ends the run,
  and the mute with it: the next `up` is unmuted unless asked (`up --muted`,
  or `"muted": true` on `POST /rig/up`).
- **What the page shows is Sushi's word**: the master's `mute` as `GET /live`
  reads it, and the state file's `rig.muted` only where Sushi could not be
  read. A mute the file missed (its write failed, a call that timed out after
  Sushi took it, a `POST /live/parameter` on the master's `mute`) still shows
  as muted, Mute lit to release it, and the title says what the file says
  instead.
- **Not an Undo step**, and not logged: D, or the desk's **Mute** key, is the
  way back. Not held in Play either (Play and Edit are the page's own). `verify` compares the
  master's mute with the config, as any parameter, so a config started muted
  whose mute did not apply is found; given the state file's `muted`
  (`diff_state(..., muted=)`), with that instead. (`POST /live/parameter` on
  the master's `mute` still sets it as any parameter, logged and undoable,
  without the state file; the page never does that.)
- **Answers.** `kept: false` with `why` when Sushi took it and the state file
  could not be written (a restart would come back as the file says). `409
  not_running` with no rig up; `409 busy` while a lifecycle command (`up`,
  `down`, `restart`), a rig switch (a page's, C's, a Program Change's), or a
  rig file edit (a pedal assigned, a channel loaded or removed, a revert, a
  reload) holds the agent: a rig half up or half down, or one about to be
  replaced, is not one to set live, and its state file is about to be
  written by the change that holds it. Refused, not queued, as every live
  change is then: press again once it is done. A press of D then is refused
  and said in `/health`'s `agent.midi`, and the page's tap in the activity
  zone; `400` for a rig with no master track, or a body other than
  `{"muted": true|false}`; `502` or `504` as any change Sushi fails. Each
  change is pushed as `mute` (#139).

**Tuning while muted** (#58): Mute all is when to tune. The desk's Tuner
plate goes on reading the guitar while muted, the same size as unmuted; the
big tuner under a MUTED band went with the stage and the rack. The agent's
mute is this one, not a second, and the tuner reads the guitar before the
amp whether muted or not ([the guitar's tuner](#the-guitars-tuner-58)).

**Not run on the rig**: no monitor has been heard muted. The agent's side is
tested against the fake Sushi (`tool/tests/test_mute_all.py`), and the page's
in Chromium (`tool/tests/test_ui_mute_all.py`, `tool/tests/test_ui_tuner.py`).

## Live mode

Recording off for the night: a switch on the desk (Sonny, 24 Dec), **Live**
on the set-up screens' head (docs/guide/playing-live.md, "Live mode"), and
the agent's side of it here. The agent's own state, not a rig's, so it holds
through every switch, restart and `down`, and can be set with no rig up.

```bash
curl -X POST localhost:8029/live-mode -d '{"live": true}'    # {"ok": true, "live": true, "was": false, "since", "by": "page", "kept": true, "problem": null}
curl -X POST localhost:8029/live-mode -d '{"live": false}'
curl localhost:8029/live-mode                                # {live, since, by, kept, problem}
curl localhost:8029/health | jq '.agent.live'                # true
```

- **While it is on**, `POST /record/start` and `POST /record/keep` (a pedal's
  Keep that too) are refused `409 live`, and `GET /record` answers
  `unavailable` with code `live`, without asking the recorder; except
  where the run has no recorder at all (none started for it, or one that
  exited, as the state file and the supervisor say), which it answers
  `no_recorder`, as at any other time, so live mode does not hide it. The recorder keeps no buffer: the agent's
  arm carries `live`, which lets go a buffer armed before, its JACK client,
  ports and memory, whatever the machine file's `recorder: keep` says, and
  arms it again when live mode is turned off.
- **A take running when it is turned on is stopped and finished first**,
  as a switch or a restart finishes one, and the answer carries the stop's
  answer as `stopped` (its log entry says `by: "live mode"`). Chosen over
  refusing, because the switch is flipped on purpose at the end of a set,
  and a refusal on the desk that went unseen would leave the night
  recording. A take that cannot be confirmed stopped (the recorder not
  answering the stop) leaves live mode off: `502 take_running`, with why.
- **Nothing of the sound changes**: the agent makes no call to Sushi for it,
  writes no config and no state file of the rig's, and the recorder, a child
  of the rig, still runs, idle on its socket. `tool/tests/test_live_mode_null.py`
  reads Sushi 1.3.0 (dummy frontend) off, on and off again, straight and
  through `GET /live`, and finds it the same each time and as compiled.
- **Kept in the state directory**, `$XDG_STATE_HOME/sushi-rig/live-mode.json`
  (`~/.local/state/sushi-rig/` without it), not the runtime directory, which
  is cleared at logout: an agent that crashes, or a laptop that reboots,
  mid-gig comes back in live mode, never recording. A file that does not say
  on or off is taken as on, and said (`problem`); one that cannot be written
  is said too (`kept: false`), and live mode holds in the agent either way.
  An off that cannot be written takes the file away instead, since no file
  is off too. Where that fails as well (a read-only folder refuses even to
  remove a file that is not there), the agent reads the file: none, or one
  that says off, and the off holds, with nothing said. Only a file that says
  on, or cannot be read, or says neither, means the agent says the next
  agent starts in live mode again; the next agent, finding
  the file says on and its folder cannot be written, says so in `problem`
  and in the `409 live` refusals.
  Where live mode is on because its file could not be read or written, the
  `409 live` refusals and `GET /record`'s reason say that problem too.
- **One agent per rig.** Live mode is the agent's, held in its memory and
  read from the file only when it starts: a second agent on the same rig
  would not see the first's live mode, and would record.
- **A recorder older than the agent** answers an arm carrying `live` with
  `bad_request`, and its buffer, armed before, stays held. `/health`'s
  `agent.keep.buffer` then says `error` with the recorder's refusal, and
  live mode's `problem` says so and to restart the rig. A refusal with any
  other code is given in the recorder's own words, with no guess at its age.
- **With no take to start from here** (no rig, a v1 run), a recorder the
  state file still names is asked for its status when live mode is turned
  on, and a take it still holds (Sushi crashed mid-take, say) is stopped.
  One that does not answer at all is holding none, and live mode goes on;
  one that answers too late leaves it off, `502 take_running`.
- **Refused beside the retired panel**: a run an older `up` started with
  the Open Stage Control panel (`rig.started_with_panel`) has a record bar
  of its own, outside the agent, so turning live mode on is `409 panel`
  until the rig is restarted. Turning it off is never refused.
- **Not an Undo step**, and not refused while a lifecycle command runs: it
  changes nothing of the rig. `400` for a body other than
  `{"live": true|false}`. Each change is pushed as `live_mode` (#139).

**Not run on the rig**, and nothing here saves CPU yet: the recorder process
still runs (a Python waiting on its socket) and the keep buffer is the one
thing let go. Not starting the recorder at all in live mode would be a change
to what a rig's run starts, and is not made.

## Setlists (#224)

A setlist is `config/setlists/<name>.yaml`, the songs of a set in order, each a
rig of `config/rigs/` ([the setlist file](setlist-file.md)). The agent follows
one at a time, and while it does, C's Next steps through its songs instead of
the rigs. The desk's Setlists tab and its Song plate ([the web UI](web-ui.md))
call these routes, and the Song plate shows what `/health` says.

```bash
curl localhost:8029/setlists
# {"ok": true, "playing": {"name": "friday", "song": 2},
#  "setlists": [{"name": "friday", "file": "config/setlists/friday.yaml", "count": 12, "missing": 1, "problem": null}]}
curl localhost:8029/setlists/friday
# {"ok": true, "name": "friday", "file": "...", "count": 12, "playing": true, "song": 2,
#  "songs": [{"index": 0, "rig": "electric_board", "name": "Opener", "title": "Opener", "missing": false}, ...]}
curl localhost:8029/health | jq .rig.setlist
# {"name": "friday", "song": 2, "count": 12, "title": "Third", "rig": "guitar_vocal", "missing": false,
#  "on_song": true, "next": {"song": 3, "title": "Fourth", "rig": "electric-delay"},
#  "back": {"song": 1, "title": "Second", "rig": "clean"}, "problem": null}
```

**Reading.** `GET /setlists` lists the files by name, each with its song count,
how many of its songs are `missing` (a rig not in `config/rigs/`), and
`problem` for a file that will not read (its `count` null); `playing` is the
setlist the agent follows and its song, or null. `GET /setlists/<name>` is one
setlist's songs, each `{index, rig, name, title, missing}` (`name` null where
the file gives none, `title` what the Song plate shows), with `playing` and `song`
while it is the one followed; `409 invalid` with every problem (`problems`) for
a file that will not read, 404 for none of that name, `409 name` for a name
that is not plain.

**Numbering.** Every route, `/health` and the state file count songs from 0
(`"song": 0` is the first); what a person reads counts from 1 (`status`, the
band's "3 / 12", `agent.midi.last`'s "song 3 of friday").

**`/health`'s `rig.setlist`**, present only while a setlist plays on a rig that
is up, as `rig.muted` is only while muted: the setlist's `name`, the current
`song` (an index from 0: the band's "3 / 12" is `song + 1` and `count`), the
current song's `title`, `rig` and `missing`, `on_song` (whether the rig up is
the song's; a switch from the picker or a Program Change leaves the setlist
where it was, and an edit of the song's rig switches nothing), `next`, where C
goes (`{song, title, rig}`), or null with `next_why`; `back`, where
`POST /rig/setlist/back` with `round` goes (round from the first song to the
last), or null with `back_why`; and what the rig up is
as it plays: `kept_live_edits` (it holds live changes no save has written) and
`file_changed` (its file differs from what plays, `GET /rig/reload`'s
`changed`; null when not known). A playing setlist whose file went or will
not read is said in `problem`, with `count` null. The setlist's parse is kept
until the file changes (its inode, mtime or size), since every page polls
`/health`.

**Editing**, each one Undo step, each refused (`409 busy`) while a switch or a
lifecycle command runs, and each under the lifecycle lock (`busy: "setlist
edit"`), as a rig file edit is:

- `POST /setlists/new {"name"}`: an empty setlist. The name by the new rig's
  rule (`409 name`); one taken is `409 taken`, and a file another program
  writes there meanwhile is never replaced. Answers `{name, file, how:
  "created", count: 0, songs: []}`.
- `POST /setlists/<name>/songs {"songs": [{"rig", "name"?}, ...], "song"?}`:
  the whole list, in order, written over the file (a hand-written file's
  comments are not kept). A song naming a rig that is not there is taken, and
  answered `missing: true`; a list that is not one is `400` with every problem
  (`problems`). Answers `{name, file, count, how: "saved" | "unchanged",
  playing, song, songs}`; a list that changes nothing is `unchanged`, and no
  Undo step. `"base": {"songs": [...], "song"?}`, optional (#224's part 3
  review), is what the edit was made on: the songs as the sender read them,
  and the current song it believed (an index from 0, or null for none
  playing). When the file's songs are not `base.songs`, or `base.song` is
  given and this setlist's playing song now is not it, the save is refused,
  `409 changed`, and nothing is written: an Undo, another page's edit or a
  press of C came between the read and the edit, which would otherwise put
  back what was undone, lose the other edit, or put the state file on a song
  whose rig is not the one up. The page sends it with every edit, reads the
  setlist again on a 409 and says "Changed elsewhere"; it never sends the
  edit again by itself. Without `base`, nothing is checked, as before.
- `POST /setlists/<name>/rename {"name"}`: by a link that never moves over a
  file of the new name (`409 taken`). The playing setlist may be renamed: the
  state file follows. Answers `{name, was, file, how: "renamed", playing}`.
- `POST /setlists/<name>/delete`: the file out, a copy kept in
  `config/setlists/.deleted/` (git ignores it). Refused (`409 playing`) for the
  setlist the agent follows: leave it first, as the running rig is refused a
  delete. Answers `{name, file, how: "deleted", binned: {file}, note}`.

**Editing the playing setlist** is allowed. The agent holds no lock of the
page's: the page's Play decides what it lets a player change, as it does for a
rig file. When a save of its songs moves or removes the current song, the
current song follows its entry (`setlist.follow`): songs are matched first
by order, along a longest common subsequence of the two lists (so of [A, B,
A] less its first A, B and the second A are the ones kept, and B follows the
song removed; a single removal or insertion is followed exactly, though
within a run of songs alike which one went cannot be told), then by what they are (rig and name), the k-th of a kind left
before to the k-th left after, so a song moved is found where it went. The answer's `current` says how:

- `kept`: the same song, wherever it went;
- `edited`: the song at its place is new to the list, its title or its rig
  changed in place: it stays current, and nothing is switched. A song moved
  onto another rig plays on the rig up until the next song change (`on_song`
  false), and C goes on to the song after it as ever;
- `removed`: the song that followed it is current (the last song when none
  did), and the rig is not switched: the rig up stays the removed song's until
  the next song change, so `on_song` is false if the new current song is on
  another rig;
- `emptied`: no songs left, so the setlist stops playing, the rig left as it
  is;
- `asked`: `"song": N` in the body says which song is current, which the page
  can send after a drag it knows better than a match. For a setlist that is
  not playing, `song` is `409 not_playing`.

**The songs.** Each answers what `POST /rig/switch` answers (`how`, `rig`,
`previous`, `why` for a restart, `seconds`, `entry`, `state`, `dip`), with the
`setlist`, the `song` it went to, the `count`, the song's `title` and `was`,
the song it was on (null for a Play of another setlist):

- `POST /rig/setlist/play {"setlist", "song"?, "base"?}`: follow `setlist`
  from song `song`, switching to its rig; with no song, the first whose rig
  is there. `base`, optional, is `{"songs", "playing"?}`: the setlist's
  songs as the page showed them when the song was chosen, and the setlist
  it showed playing (a name, or null for none). Refused `409 changed`,
  with nothing switched, when the file's songs are not those now
  (`setlist.songs_changed`: an edit, an Undo or a hand edit came between),
  or another setlist plays than `playing`, or none
  (`setlist.playing_changed`: a Leave or a Play elsewhere). Which song
  plays is never asked: a press of C since changes nothing the song named.
  What is wrong inside `base` is 400, said. The desk's Go sends it, on the
  setlist playing or another. Without `base` (or without `playing`, which
  is then not checked), as before.
- `POST /rig/setlist/next`: what C does. The next song whose rig is there,
  round from the last song to the first; missing songs are skipped.
- `POST /rig/setlist/back {"round"?}`: the nearest earlier song whose rig is
  there, stopping at the first (`409 first`). With `"round": true` (#224's
  part 4, the old stage's Back; the desk's Back sends no body, and stops at
  the first) it goes round from the first song to the last, as
  C goes round the other way, missing songs skipped, and is `409 only` when no
  other song's rig is there. The page's: no pedal has it as a job (an older
  machine file's `previous-rig` does the same as no body while a setlist
  plays).
- `POST /rig/setlist/song {"song", "base"?}`: go to song `song`. `base`,
  optional (#224's part 4 review), is `{"setlist", "song", "songs"}`: what
  the jump was chosen from, the setlist believed playing, its current song
  (from 0) and its songs as read. Refused `409 changed`, with nothing
  switched, when no setlist plays now, another does, its current song is
  another, or its songs are not `base.songs` (`setlist.jump_changed`): a
  Leave, a Play, a press of C, an edit or a hand edit came between. The
  old stage's list sent it with every tap; the desk's Go sends `POST
  /rig/setlist/play` with a `base` of its own instead. Without `base`, as before (`409
  none` with none playing).
- `POST /rig/setlist/leave`: stop following the setlist, the rig left up: no
  switch. With no rig up, it drops the setlist kept through a stop (below),
  so the next start follows none. `{how: "left", was: {name, song}}` (the
  setlist that was playing, or else the one kept), or `{how: "none", was:
  null}` when there was neither, which is not refused.

How a song change is made:

- **A switch, by the switch's path.** Live where the two rigs allow it,
  otherwise a restart, with every refusal of a switch (`rig_problem`,
  `plugins_missing`, a restart that fails brings the previous rig back, at the
  song it was on). The switch is handed the song it goes to, so the state file
  names the next rig and its song in one write (live: with the next rig's
  config; by restart: `up --setlist NAME --song N`). Mute all holds through it
  as through any switch.
- **A song on the rig already up switches nothing.** The state file moves to
  the song, and that is all: the sound does not stop, live work on the rig is
  kept, nothing is logged (`how: "same rig"`). A switch into the same rig would
  have put every knob back to the file and ended the live Undo steps, for no
  change of sound. The answer says what the song then plays:
  `kept_live_edits` (the rig holds live changes no save has written, kept)
  and `file_changed` (the rig's file differs from what plays, as `GET
  /rig/reload` says; null when not known), as `/health`'s band does.
- **Refused, never queued**, while another switch, a song change, a setlist
  edit or a lifecycle command runs (`409 busy`, `busy: "song change"` while
  one runs), as every switch is. The state file is read once the lifecycle
  lock is held and after any live change in flight has landed (Mute all
  writes it under the live lock).
- **Not an Undo step, and not logged as an edit.** The switch a song change
  makes logs its `op: "rig"` entry as every switch does, `setlist` and `song`
  in its `args` (and `source: "midi"` with the `control` for C's), which ends
  the live Undo steps as any switch does.
- **A state file's setlist that is not one** (a hand edit, a name that is not
  plain) is dropped by the next switch, said on stderr and as
  `setlist_dropped` in its answer, before a take is finished or the pedals
  stopped: never a failed switch. A restart drops it the same way.
- **Refusals** (409, by `code`): `not_running` (start a rig first: Play does
  not start one), `none` (no setlist plays), `gone` (no such setlist, or its
  file went), `invalid` (its file will not read), `empty`, `all_missing`
  (every song's rig is gone, named), `missing` (a song asked for by number
  whose rig is gone: never another song in its place), `range`, `only` (Next
  with the current song the only one there), `first` (Back at the first).

**What else follows the setlist.** A switch from the picker, a Program Change
or a revert keeps following it at the song it was on: C then goes on to the
song after, and `/health` says `on_song: false` meanwhile. A restart, a switch
by restart and an agent restart keep it (the state file). A `down` the agent
runs keeps it too, beside the state file (`setlist-kept.json` in the runtime
dir, which `down` does not clear): `{rig, name, song, song_rig, at}`, the rig
that stopped, the setlist and song it was at, the rig that song named then
and when. The next `up` of that rig that asks for no setlist plays on in it
at that song, whoever sends it (the desk's Start, a phone, `sushi-rig up`
through the agent), and its answer says `resumed` (`{name, song, title,
said}`, `said` "plays on in setlist NAME, song N"). A rig that was off its
song (switched from the picker or by a Program Change) comes up as itself,
following the setlist at that song, off it (`on_song: false`). A start that
asks for none of it follows none and says why in `not_resumed`: the record
was kept for another rig (or one renamed since); the setlist is gone, will not
read, is shorter, or its song names another rig than it did; or the rig
stopped more than 12 h before (`setlist.KEPT_FOR_S`). An `up` asks for a
setlist with `up --setlist NAME --song N`, or `"setlist"` and `"song"` on
`POST /rig/up`, `song` from 0, and for none with `up --no-setlist` or
`"setlist": null` (a setlist that is not there is `409 gone`, a name that is
not plain or a `song` without a `setlist` `400`, with nothing started). The
record is dropped by any `up` that brings a rig up, by a `down` that stops a
rig playing no setlist, and by Leave; a start that is refused or fails keeps
it, and so do a `down` or a restart with no state file (`describe_rig`'s
verdict `absent`: a second device's Stop, a `sushi-rig down` to make sure, a
stale page's Restart), which stop nothing: `rig.down` answers 0, "No rig is
running.", and the restart `409`. A rig orphaned (its holder dead, Sushi
still sounding) or gone (a stale state file) is not `running`, but its state
file names its setlist, which its `down`, or a restart that fails and leaves
no rig up, keeps. A record
kept for more than 12 h, or with a time more than a minute ahead of the
machine's clock, is not played on in; a time that is not a number is taken
as none. A restart that fails and leaves no rig up keeps the setlist as a
`down` does. While no rig is up, `/health`'s `rig.kept_setlist` is `{rig, name, song,
title, refusal}`: `refusal` the words a start would say why it follows none
(`title` null then), else null. `sushi-rig up --direct` runs without the
agent, so it neither plays on in the record nor drops it; after a `--direct`
session (and its `down`), the desk's Start still prefers the rig of the
record left from before, unless the agent would refuse to play on in it.

**Undo.** An edit's Undo step is kind `setlist` (`act`: `setlist_new`,
`setlist_songs`, `setlist_rename`, `setlist_delete`; `setlist` names it): each
file's bytes before are put back whole, and a file the edit made is removed,
only while each is as the edit left it (otherwise `409 cant_undo`, the step
dropped, and the file left as it is). The playing setlist follows, with no rig
switched, and the answer's `current` (`{song, was}`) says where it is left:

- an edit of the playing setlist's songs keeps where it moved the current
  song (`was`, and the song it left current, or that it stopped it): still at
  the song the edit left, the Undo puts it back on `was`, so a removed song
  undone is current again; a setlist the edit emptied and stopped plays again
  at `was`, unless another setlist has been played since;
- a current song moved since by Next, Back or Go to follows its entry into
  the list put back, as an edit made while it was not playing does;
- a rename undone renames the playing setlist back, and a new setlist undone
  is no longer followed.

The desk's Play holds a setlist edit's Undo (`rig.js`'s `UNDO_LOCKED_ACTS`),
as it holds the edits themselves; Go and Leave are not held.

**A rig deleted** (`POST /rigs/<name>/delete`, below) names the setlists with a
song on it, `setlists` in its answer and a sentence in its `note`, and is not
refused for it: each keeps its song, missing from then on. The page says which
("Deleted clean · In friday", the rest in its title).

**Not run on the rig**: no song has been switched on the laptop or heard. The
agent's side is tested against the fake Sushi, the fake ports and a runner
that writes the state file as `up` does (`tool/tests/test_agent_setlists.py`),
the format and the stepping on their own (`tool/tests/test_setlist.py`).

## Deleting a rig file

What the Rigs tab's **Delete** calls (#129); the one Undo puts it back
([One Undo](#one-undo), #209). `POST
/rigs/<name>/delete` moves `config/rigs/<name>.yaml` to
`config/rigs/.deleted/<name>-<stamp>.yaml` (`rigbin.py`; the stamp is the UTC
second, `-2`, `-3` for a second delete in the same second). Everything that
lists the rigs globs `config/rigs/*.yaml` and nothing deeper, so the bin is
in none of them: `/rigs` and the picker, the Program Change numbers
(`program_order`), the sound references' list (`render.rigs_to_check`, so
`nulltest --all`), and the tests over every committed rig
(`rig_fixtures.committed`). The bin ignores itself (a `.gitignore` of `*`
written with it) and is in the repository's `.gitignore` too. **Nothing is
committed or staged**: a committed rig deleted shows in `git status` as
deleted, and `git checkout HEAD -- config/rigs/<name>.yaml` brings its
committed version back as well as Undo does. **Because the bin is ignored,
`git clean -x` (or `-X`) empties it**: a rig in the bin that was never
committed is then gone for good.

- **Nothing another program writes is replaced or removed.** The CLI's
  `save`, a `git checkout` and an editor write `config/rigs/` without any
  lock of the agent's, so neither route makes a placeholder or moves over a
  name: each move is a hard link, which fails atomically if the name is
  taken, then the unlink of the old name. A delete unlinks the rig file only
  if it is still the file it linked (device and inode): one replaced in
  between is left as it is and the delete refused (`409 changed`). A crash
  between the two leaves the file in both places, never in neither.
- **Refused for the running rig** (`409 running`): the rig `/health` names
  (`rig.rig`, the state file's rig), whose file a restart reloads and the next
  save writes. Switch away or stop it first. With no rig running, or a v1 run
  (which holds no rig file), any rig may go. Checked under the lifecycle lock
  (`busy: "rig file edit"`, as the rig files routes take it), so no start,
  switch, save-as or revert lands between the check and the move; while one
  runs the delete is `409 busy`. `GET /rigs` gives the same rig as `running`
  (`running_rig_listed`), which the page marks.
- **Plain names only** (`409 name`): a name with `/` or `\`, `..`, a leading
  dot or a control character, or longer than 200 bytes, is refused before
  anything is read, however it was spelt in the URL (`%2F`, `%2E%2E`); a bin
  entry is that name, the stamp and the suffix, and its rig part is held to
  the same rule. A plain name `/rigs` does not list is 404. The rule is not
  `/rigs/new`'s `validate_name`, which is for a name a new file is given: a
  delete names a file that exists, and a rig whose name that rule would
  refuse (`Guitar.Vocal.yaml` compiles) can still be deleted.
- **Symbolic links are never followed** (`409 link`): a rig file, the bin or
  a bin entry that is one, or that resolves outside `config/rigs/` (or the
  bin), is refused, and `GET /rigs/bin` lists a bin that is a link as empty,
  with `problem`.
- **Only this agent's page, or no browser at all** (`403 cross_site`): as
  every write is, by the guard in front of them all ([Another site's page, and DNS
  rebinding](#another-sites-page-and-dns-rebinding)).
- **The answer** has `binned` (`entry`, the bin file's name, and `file`),
  `undo` (the restore call that puts it back), `agent` (which bin this is,
  as `GET /rigs/bin` says), `committed: false`, `git` (whether HEAD has the
  file, whether the bytes binned are HEAD's, and the shell-quoted `git
  checkout` that brings HEAD's back; `null` with `git_note` when git cannot
  be read or does not answer within `GIT_TIMEOUT` (20 s, as a save's write), read outside the lock),
  `programs` when a number moves (`programs_deleted`: each later rig down
  one, `moved` as `{rig, from, to}` with the tables before and after),
  `setlists` (#224: each setlist with a song on the rig, which keeps it as
  missing; the delete is not refused for it, and `note` says so), and
  `note`. `{"dry_run": true}` gives the same answer, and the same refusals,
  with nothing moved and no lock taken (the page's confirm showed it until
  #209; the page asks no confirm now).

`POST /rigs/<name>/restore {"entry"?}` is what the one Undo does for a
delete: it moves the bin file
`entry` back to `config/rigs/<name>.yaml`, or with no entry the newest of
`name`'s in the bin. Refused (409): `taken` when anything is at that name
again (never replaced; the binned one stays), `gone` when the bin file is not
there (removed by hand, or put back already) or `name` has nothing in the
bin, `entry` for an entry that is not `name`'s, `name` for a name or entry
that is not plain, `link` as above. The answer has `from`, `programs` when
numbers move back, and `note`.

`GET /rigs/bin` is the bin, read only, newest first: each entry's `rig`,
`entry`, `file`, `deleted_at` and `back` (a rig of that name is in
`config/rigs/` again, so a restore would be `taken`), and `agent`, a hash of
this machine's name and the checkout's path, the same across the agent's
restarts. The page no longer reads it: until #209 it offered an Undo of each
delete for 15 s (#189), and before that kept the entries in its own storage,
`sushi-rig.binned`, which it now removes and never reads. The one Undo
reaches a delete while it is among its 50 steps and the agent has not
restarted; after that the file is moved back by hand: `config/rigs/.deleted/<name>-<stamp>.yaml` to
`config/rigs/<name>.yaml`, or `POST /rigs/<name>/restore` with its entry. A revert's saves (`.sushi-rig/saves/<name>/`) are
not touched by a delete, so a rig made later with the same name lists them.
Nothing of this is recorded as run on the rig machine.

## One Undo

What the page's one Undo button calls (#209). The agent keeps a history of
what can be put back (`history.py`), newest last, **50 steps deep**, in its
memory: every page of the agent shares it and a reload keeps it, **an agent
restart clears it** (as it clears the live log). `GET /undo` says what the
next step back is (`next`: `seq`, its number; `label`, a few words such
as "delete clean"; `kind`; `op` for a live one, `act` for another; `can`,
and `why` when it cannot be), with `depth` and `limit`. `POST /undo` takes
it back. Its body may be empty, or name the step the page showed (`seq`:
another page's step, or a change landing since, is **409 `changed`**, with
`next`, and nothing is undone; the live undo is told which log entry it is
for, and refuses `changed` too if a newer one landed between its picks),
`discard` and `restart` (below):

Its answer, as any write's that logged entries it does not carry already
(inline, as a live change's, or under `entry`), has `logged`: each entry
the request made, `{op, at, args}` as the log holds it (the middleware
`_say_logged`). The page knows its own changes by them, and says the rest
were made elsewhere (#245).

- **`live`**: a change made through `/live`, the amp or a pedal (a
  footswitch's bypass, and a channel's mute, its send bypassed: "mute
  vocal"), by its index in the live log, undone by the live undo (`POST /live/undo`'s own code, with its
  checks that the rig is still as the change left it). Changes to one control
  within two seconds of each other are **one step** (a drag sends dozens).
  A switch (`op: "rig"`) drops the live steps, which were another rig's;
  `POST /live/undo` itself still works, and what it undoes leaves the history.
- **`file`**: a write of a rig file: a channel added, an input changed, a
  channel moved, a pedal assigned, a Save over the running rig's own file, a revert, a
  channel loaded from another rig, a channel removed, a new rig; and a
  reload (#142), which writes nothing but is undone as a load is: the file
  as it played put back, and the rig switched into it. The bytes before the write are kept, and a digest of what it wrote;
  the undo puts the bytes back whole (`saves.restore`) only while the file is
  still as the write left it, and a new rig goes into the bin. Then it does
  again what the write did to the running rig: a revert's (and a channel
  load's) **switch** into the file put back (`_revert_switch`; live work not
  saved since is dropped only when the Undo says `discard`, below); a pedal's
  **bindings**, live where an assignment's would be, Sushi's mappings too
  where only they differ (#210, by the assignment's own `_map_cc_live`); an edit that waited for
  a **restart** needs none while the rig runs as it did when it was written,
  since the file is what plays again (`how: "file"`), and offers one
  (`how: "restart"`, `offer: "restart"`) if the rig restarted since. A
  Save's undo also withdraws its log entry (`withdrawn`), so what it wrote
  is unsaved again, and gives back the chain edits it had folded in. Another
  rig's file: `how: "next start"`.
  What a step does to the running rig is **decided at the Undo**, not at
  the write: a file that is the running rig's now, in a run other than the
  write's (restarted, or switched to since), plays what was written, so
  putting it back offers a restart whatever the write did then. A switch
  back (a revert's, a channel load's) is **held as a revert is**: with
  unsaved live work (one a press could not undo still plays) it is **409
  `unsaved`**, the step kept, until `"discard": true`; with
  `"restart": false`, one that would restart Sushi (`rigfile.diff` and the
  state's blockers, as the switch decides it, and the unsaved work a
  `discard` drops: a plugin it added, removed or moved, or a value whose
  before Sushi did not report, which `discard_plan` cannot put back live)
  is **409 `restarts`** with
  `why`, until `"restart": true`. After the switch the MIDI listener follows
  the rig, as after a revert. The page sends `restart: false` and asks
  "Drop changes?" or "Restart?" before sending again.
- **`bin`**: a delete, put back by the bin's restore.
- **`setlist`**: an edit of `config/setlists/` (#224): a setlist made, its
  songs saved, renamed or deleted, put back from its bytes before while the
  files are as it left them ([Setlists](#setlists-224)).
- **`presets`**: a preset saved into `config/presets/` (#370), put back
  from the file's bytes before (a file the save made is removed) while the
  file is still as the save left it ([Plugin presets](#plugin-presets-370)).
  A preset recalled is a `live` step ("preset Slapback on tape").
- **`none`**: a Save as, recorded so Undo does not step past it as if it had
  not happened, which it cannot take back (the new rig is the running one).

A step that cannot be put back (the file changed since, the bin entry gone
or its name taken, a value changed from outside the agent, a live change whose log
entries were trimmed past the live log's limit, "too old", a Save as) is
**409 `cant_undo`**, with `skipped` and `next`, and is dropped: the next
press goes on to the one before; a press never passes over a step to undo
an older one. A drag of which only some could be put back is "Partly
undone". `up`, `down` and `restart` end the live steps, as a switch does:
they were made to the run that was up. One that changed no run (an `up`
refused for a rig already running, a restart that failed before taking the
rig down) leaves them. `busy`, and what Sushi or a write answers (502, 503, 504), leave
it to be tried again. `nothing_to_undo` with none left. One undo at a time;
a file's takes the lifecycle lock (`busy: "undo"`) and, for the running
rig's file, the live lock. **For a new kind of action**, record it where it
happens: a rig file write with `_history_file(path, before, after, label,
run=run, apply=...)` after the write, anything else with a `kind` whose
reversing method is in `Agent._UNDOERS`. A channel load (`POST
/rig/channels/{channel}/load`, #208) records its write with
`apply="switch"`, label "load accustomed / board"; a channel's removal
(#190) likewise, label "remove channel vocal", `act: "remove_channel"`
(`apply="none"` for a channel that was not yet playing). Putting a removed
channel back is always a restart: the live operations make no tracks. Not run against a live Sushi or on the rig.

## Plugin presets (#370)

A preset is one plugin's control values under a name the player chooses
("Slapback", "Big wobble"), saved from the running rig and put back on it
live. This is the first slice: the agent's routes, no page, no factory
presets, no rename or delete (edit the file by hand for those).

**Where they live.** All presets of one plugin are one file,
`config/presets/<plugin>.yaml`, in the repo as the rigs are: the agent
writes it and never commits it. A new file is named after the plugin's
profile (`gxtape.yaml`); a plugin with no profile, after the last part of
its URI (`mono.yaml`). Where another plugin's file has that name already
(`darc#mono` and `fil4#mono` both end in `mono`), the new one is numbered:
`mono-2.yaml`, `mono-3.yaml`. A file there that will not read is never
stepped past or written over: it may be this plugin's own. The URI inside a
file is what counts, so a file renamed by hand still serves its plugin; two
files for one plugin use the first in name order, and every answer's
`problems` says so (the listing of every plugin's too), as it says a file
that will not read. A plugin's `name` is one line: a hand-edited name with
a newline in it is a problem said, not a file read.

```yaml
# Presets for GxTape: saved from the agent (POST /plugin-presets/save), or edit by hand (docs/reference/agent.md).
kind: presets
schema_version: 1
plugin:
  uri: http://guitarix.sourceforge.net/plugins/gxtape#tape
  name: GxTape
presets:
- name: Slapback
  saved: '2026-12-22'
  version: '43.0'
  parameters:
    BYPASS: 1.0
    Drive: 0.42
```

**What a preset holds.** Every control the running plugin lets Sushi set
(its automatable ones), not only those its profile shows, the plugin's own bypass switch among
them (guitarix's `BYPASS`), by name, normalised from 0 to 1 as Sushi holds
them, to six places; a value Sushi gives that is not a number is left out
and said in the save's `problems`. Not Sushi's processor bypass (`/live/bypass`), and no
properties (file paths). `version` is the plugin version the profile
names, when there is a profile; it is recorded, not compared. A name is 1
to 40 characters of one line, no space at either end, and one plugin's
names differ by more than case.

**`GET /plugin-presets?uri=<the plugin's URI>`** answers that plugin's `presets`
(each its `name`, `saved`, `version`, `parameters` and how many `controls`)
and its `file`, null while it has none. Without `uri`, `plugins`: every
file's. A read: no rig is needed. Not `/presets`: that was the retired
channel presets' listing (#208), and it stays a 404.

**`POST /plugin-presets/save {"processor", "name", "replace"?}`** reads the
running plugin's values and saves them as preset `name` in its file, made
if it is not there. It changes nothing on the rig. A name the plugin has
already (case aside) is **409 `taken`** until `"replace": true`, which
saves over it in its place. **One Undo step** (kind `presets`); a save
that would write the bytes already there (the same preset again, the same
day) writes nothing and is no step, and says `unchanged: true`. `409
nothing` for a plugin with no control Sushi can read; `409 unreadable` when
the plugin's file, or the file a new one would be, will not read: it is
never written over, and `problems` says why. `full` past 200 presets.

**`POST /live/preset {"processor", "preset"}`** puts a preset of the
running plugin's file on it, as `POST /live/parameters` sets several: all
or none of what it sets, each read back, **one log entry** (`op:
"parameters"`, with `preset` in its `args`) and **one Undo step**, labelled
"preset Slapback on tape". Two recalls are two steps however quickly they
come: a recall never merges with the change before it, as a knob's drag
does. The preset's name is matched case aside. It is
unsaved work like any knob, and a Save writes the values into the rig
file; the rig file does not record which preset it was. Two kinds of
control are **left as they are and named**, never a refusal of the whole
preset: one a pedal drives on the running rig (`why: "pedal"`: the pedal
keeps the control it drives), and one this plugin does not have (`why:
"absent"`: a preset saved from another version of it). Which controls the
pedals drive is read from Sushi's own list of its CC mappings, with the
running config's `cc_mappings` beside it; with a connection that cannot
read Sushi's list, from the running config alone, and where that will not
read, or the agent marked its mappings not confirmed (a live mapping that
failed), `problems` and `said` say that a control a pedal drives may be
set. Sushi's list (`live.read_live_cc`) is read from a real Sushi 1.3.0
by `tests/test_cc_siblings_sushi.py`. When Sushi refuses it (502), the recall goes on with the running
config's list and says so, the config's own doubts after it; a read that
times out (504) stops the recall, setting nothing. The answer has
`applied`, `skipped` (`{"parameter", "why"}`) and `said`, a sentence of
the skipped ones for the page to show. **409 `unknown`** for a name the
plugin has no preset of (`presets` lists those it has), **409 `nothing`**
when every control would be skipped (`skipped` says why). Its refusals
otherwise are `/live/parameters'`.

Both POSTs read which plugin the processor is from Sushi's session (as
`/live/plugins` does), so both need the rig up, and both refuse **400**
a processor that is not on the running rig, the rig's own (a send, a
return, the limiter, the tuner, a copy to stereo), or one Sushi names no
plugin for. Tested against a stand-in Sushi (`tests/test_presets.py`);
**not run against a real Sushi or on the rig**.

## A channel from another rig

Any channel of any rig in `config/rigs/` loaded onto a channel of the
running rig (#208, which replaced #127's channel presets): its chain, each
plugin's settings and bypass, and its `level`, read from that rig's file as
it stands. What a load does to a chain and to a MIDI map is
`channelcopy.py`'s; whether the result is a valid rig is, as always, the
compiler's (`rig.compile_rig_draft`). The page lists the channels from
`GET /rigs` and `GET /rigs/<rig>/channels`, as "start from" does.

- **`POST /rig/channels/<channel>/load {"from": {"rig", "channel"},
  "rig"?, "discard"?, "drop_midi"?, "with_amp"?}`**: the channel's chain and level replaced by
  the source's, each plugin named for the channel (`processor_name`:
  `lead_compressor` on `lead`, the source channel's prefix taken off and
  this one's put on, always, so two base names never become one name), its
  input, width and strip its own. **The source rig's MIDI map is not
  copied.** Like a revert: **the rig file is written** (in place, comments
  kept, the old chain and the comments inside it replaced whole,
  `write_rig(replace_chains=...)`, the comments directly above its `chain:`
  kept, with [the provenance line](rig-file.md#a-channel-copied-from-another-rig)
  above it), the file as it was is kept as a revert point once the write
  has happened, unless a save already keeps it (`kept_before`), and then
  **the running rig is switched to its file** by the live switch: live
  where `rigfile.diff` can do it, by restart where not, the answer saying
  `how` and `why`. Its `op: "rig"` entry carries `args.load` and is the
  baseline: nothing is unsaved after it and undo stops there. Refused, each
  before anything is written: `no_rig`, `v1`, `changed` (`rig`
  given, the rig the page drew, and another running by the time the lock
  is won: a Program Change between), `no_source` (no such
  rig in config/rigs/, which is looked up by name and never made a path; no
  such channel in it; a file that will not read), `no_channel`, `name`,
  `rig_problem` (the compiler's words, a name another channel has among
  them), `plugins_missing` (a plugin plugins/ lacks, #188's check),
  `unsaved` while the rig holds live work no save has written (unless
  `"discard": true`), and **`midi`**. A mapping of the running rig's
  `midi:` onto that channel's plugins **follows its plugin**, known by its
  URI: kept where the new chain has it under the same name, moved to its
  new name where it is the one plugin of that URI (`followed`; so two
  plugins that trade names keep their pedals), among several of one URI to
  the one of the same base name or else the one in the same place, and
  otherwise orphaned: the load is refused with each mapping and why, naming
  what the new chain holds there (`mappings`), or with `"drop_midi": true`
  they are taken out of the file and said (`dropped`). A knob's mapping is
  Sushi's `cc_mappings`, loaded only with the config, so one followed or
  dropped makes the load a restart; a pedal's bypass is the agent's, and
  stays live. The answer's `from` names the source file and what git says
  of it (read just before the lifecycle lock is taken, so as it was copied
  even from the running rig's own file; `null` if git does not answer
  within the save's timeout), `amp` says whether the amp is in front of the channel (and when a
  guitar channel heard through the amp in its own rig lands where none
  is), and `width` when the source is the other width. **With the amp**
  (`"with_amp": true`, #246): the source rig's `amp:`, model and parameters
  as its file has them (`channelcopy.rig_amp`), is written into a running
  rig whose file has none, above its channels, in the same write as the
  chain; the switch is then a restart that brings the amp, even for a run
  started with `--no-amp` (as `POST /amp/add`'s), the answer's `amp_copied`
  says `{"from", "model", "parameters"}` (null without), and the one Undo
  takes both back ("load accustomed / board with amp"). Refused, nothing
  written, as `no_amp` from a rig with no amp and `has_amp` onto a rig whose
  file has one. `GET /rigs/<rig>/channels` says `amp`, whether that file
  has an `amp:`, for the page to offer it. **Discarded work is
  put back** (`discard_plan`, shared with a revert with `discard`): the
  switch's diff sets only what the two configs differ in, so each parameter
  and bypass the dropped entries set is also set, to the file's value or,
  where the file states none, to the value it had before them; a discarded
  add, remove or move leaves chains the running config lacks, which the
  switch refuses as `drifted`, so that is a restart, and the answer's
  `discard` says which, with what was put back. A load whose switch fails is
  remembered in `/health` as the load (`command: ["load", ...]`), and its
  answer's `midi_note` says the pedals follow the rig as it runs (its
  compiled config), not the file. It refuses a request from another site's
  page (`403 cross_site`), as every write does ([Another site's page, and
  DNS rebinding](#another-sites-page-and-dns-rebinding)).
- **"Start from"** (`from: {"rig", "channel"}` in `POST /rigs/new` and
  `POST /rigs/<rig>/channels/add`, #125, above) copies a channel's chain
  as a load does, each plugin named for the new channel, so two copies of
  one channel in one rig compile.

**The amp is not part of a channel.** It is one Carla instance patched in
front of `guitar-in` (`amp.amp_patchbay`), so it is in front of every
channel on that input in a rig with an amp, and of nothing else; an amp per
channel is not built. **Not run against a live Sushi**: shown against
`test_agent.RigLive` loaded from the real compile, and the real live switch
(`tests/test_agent_channel_load.py`).

## Removing a channel

A channel taken out of the running rig (#190): its chain and its send with
it, and the controls of the rig's MIDI map that name it once that is said
yes to. Made as a load is made (above): the rig file written, then the
running rig switched to it. What goes and what names the channel is
`rigedit.py`'s (`without_channel`, `midi_naming`); whether what is left is a
rig, the compiler's.

- **`POST /rig/channels/<channel>/remove {"rig"?, "discard"?, "drop_midi"?,
  "restart"?}`**: **the rig file is written** in place, comments kept
  (`write_rig`), compiled first, and the file as it was kept as a revert
  point unless a save keeps it already (`kept_before`). Then **the running
  rig is switched to its file**: **live** where the channel is the rig's
  last (below, *Adding and removing a channel live*), a restart where it is
  not (`track`: the tracks after it would move). With `"restart": false` the
  removal is **409 `restarts`** with `why` (`track`, and any other
  reason), nothing written, until `"restart": true` (the page's
  "Restart?"); with no `restart` it restarts, as a load does where it must.
  The listener, and its links to Sushi (#210), follow the rig after
  (`_midi_sync`). Its `op: "rig"` entry carries `args.remove_channel` and is
  the baseline. 200 with `channel`, `removed` (`plugins`, `send`),
  `dropped`, `how`, `why`, `kept_before`, `library`. A switch that fails
  leaves the file written: 409 `not_switched` (or 504), `written: true`,
  with `midi_note`.
- **A channel not yet playing** (added to the file since the rig started:
  no track of the running config, while every channel track of it is still
  a channel of the file): the file alone is written, `how: "file"`. A
  channel renamed by hand while it plays is not that (the file no longer
  names a running track), and goes through the switch, asked. Nothing is switched, so no unsaved work is at stake (none is
  refused over or dropped), no `op: "rig"` is logged (the live steps stay
  Undo's) and no take is stopped; its Undo puts the file back and plays
  nothing (`apply: "none"`).
- **Refused**, each before anything is written: `no_rig`, `v1`,
  `changed` (`rig` given and another running), `no_channel`,
  **`last_channel`** (a rig needs one channel), `rig_problem`,
  `plugins_missing`, `unsaved` (unless `"discard": true`), `restarts`, and
  **`midi`**: a parameter or bypass of one of its plugins, its mute, its
  volume, or **a blend** of it and another (a blend needs two channels),
  each in `mappings` with why, until `"drop_midi": true` takes them out of
  the file (`dropped`). `busy` while a lifecycle command runs; `403
  cross_site` from another site's page.
- **One Undo** (#209): one step, `act: "remove_channel"`, the file's bytes
  put back and the rig switched into it: the channel added back live, where
  it can be (below), or a restart, asked about first with `"restart":
  false`.

## Adding and removing a channel live

A channel put into the running rig, or taken out, with no restart (#400,
ADR-0002, in review in #406): the channels
playing go on untouched, and the master is not dipped.

- **`POST /rig/channels/add {"channel", "rig"?, "discard"?, "restart"?}`**:
  `channel` is a rig file's channel entry, as the file would hold it
  (`name`, `input`, `width`, `chain`, `level`, `pan`, `group`, a synth's
  `device` and `midi_channels`, ...). **The rig file is written** with it
  last (`rigedit.with_channel`, `write_rig`, comments kept), compiled
  first, then **the running rig is switched to its file**: one
  `add_track` step, live. 200 with `channel`, `how` (`live`, or `restart`
  where a step failed and the switch restarted), `plan`, `why`,
  `written`, `kept_before`, `load`, `library`.
- **Refused**, each before anything is written: whatever the compiler
  refuses (`rig_problem`, in the compiler's words: a name the rig has, a
  fourth channel of a rig without recording groups, which has three stems'
  room, past Sushi's 8 inputs or its 32 tracks); **`channel_amp`** for a channel with an `amp:` of its own,
  until an amp per channel is built (#128 part 4); `no_rig`, `v1`,
  `changed`, `plugins_missing`, `unsaved` (unless `"discard": true`),
  `busy`, `403 cross_site`; **`over_budget`**, with `load`, when the rig's
  load is over what a live add may start from (#137's check, as for
  `POST /live/add`); and **`restarts`** with `why`, unless
  `"restart": true`, for an add that cannot be live:
  - a synth channel on an instrument no MIDI input is open for (`host`):
    Sushi opens its MIDI inputs as it starts, so the first synth channel
    on a new instrument is a restart; a second on the same one is live;
  - a guitar channel that brings the tuner with it (`track_added`): the
    tuner is the compiler's, never added live;
  - a channel on the amp's input while the amp runs (`channel_amp`): the
    amp's patchbay is not rewired live;
  - a channel on an input a running channel already plays from
    (`shared_input`): added live it would reach the mix one chunk behind
    the other, and the blend would sum as a comb filter (first notch near
    375 Hz at 48 kHz) until the next start;
  - a channel whose port is not in the graph (`not_in_graph`, its device
    unplugged), checked before anything is written; and a run whose state
    file names no machine file (`track_added`), whose links cannot be
    planned;
  - a plugin Sushi cannot load live, a program, or a property other than a
    send's destination on a plugin of it (`plugin_type`, `program`,
    `properties`).
- **One Undo**, `act: "add_channel"`: the file's bytes put back and the
  channel taken out live. Undo of a removal adds it back live; if the graph
  will not link its input, the Undo is refused as an add is (409
  `not_wired`): the file goes back to what plays, and the step stays.

**What Sushi is sent**, in order (`live.add_live_track`, ADR-0002's
order, which the probe found):

1. the track; its plugins, at the back; their values; each send pointed at
   its return (a grouped rig's group return, or the master's);
2. the sends bypassed, and `ramp.settle` of the block pw-top measured
   (the master dip's wait) for their ramp to run out on silence: a send's
   bypass ramp moves only while it has a destination, and only as Sushi
   processes audio, a block at a time;
3. its outputs (a stem, in a rig without groups; none in a grouped rig),
   then its inputs, then a synth's keyboard connections;
4. the sends un-bypassed, Sushi's 10 ms ramp: the channel comes in.

The graph's link into Sushi's inputs is made before that
(`livechannel.link_track`, `pw-link`, as the patchbay would link it at a
start). A link the graph refuses, before Sushi is asked for the track, is
**refused, not restarted into** (409 `not_wired`, `written: false`): the
file is put back (atomically), no Undo and no revert point are kept, any
link made is taken away, and the rig plays on untouched. A take that was
recording has been finished by then, as before any switch, and the refusal
says so (`take`). A restart then would stop the sound mid-song to
wire one channel. A step that fails later restarts into the file, as any
live switch does. An agent with no way to link the graph plans the add as
a restart (`track_added`), asked.

**A channel taken out live** (`live.remove_live_track`): its sends
bypassed, the same wait for the ramp, its keyboard connections, inputs and
outputs let go, then elkpy's `delete_track` alone, which takes the
processors off inside Sushi, read back as gone. Then its links into Sushi
(`livechannel.unlink_track`): every link into the track's own Sushi
inputs, read from its compiled `inputs`, so a device unplugged since does
not leave its links behind. `delete_track` after taking the processors
off one by one stuck Sushi 3 times in 300 in #190's probe
([README](../../tool/spikes/live_remove_track/README.md)); sent alone it
was clean 300 times in 300, and 600 more on JACK beside a playing channel
(below).

Sushi appends a track made live after the master, so a channel added live
reaches the master one 64-frame chunk (1.3 ms at 48 kHz) after the channels
that were there at the start. The rig file has it in its place, so the next
start builds the rig in the file's order and the chunk goes.

**Shown** on JACK against Sushi 1.3.0 (`tests/test_live_channels_sushi.py`,
in CI's image): the channel playing never leaves its input by a sample,
the added one comes in and goes out on the send's ramp with no step, one
chunk late, and nothing of it before or after; in a grouped rig, nothing
reaches the master but through its group. The agent's route is tested
against a stand-in Sushi and a stand-in graph
(`tests/test_agent_channel_add.py`). **Not shown**: any of it on the rig.
Whether `pw-link` makes and takes away the links there as it does here,
and whether qpwgraph, which `up` starts with the patchbay file and
`-a`, puts back a link taken away from a channel removed live, have not
been tried.

## Reloading the running rig's file

The running rig's own file played as it is now (#142), after an edit on the
rack or by hand. Made as a revert is made, with nothing written: the running
rig switched into its own file (`_revert_switch`, the live switch, #112).

- **`GET /rig/reload`**: whether the file differs from what plays
  (`changed`: `true`, `false`, or `null` with no rig of channels up or a
  running config that cannot be read), and what a reload would do: `how`,
  `live` or `restart` with `why`; or `problem` and `code` for a file that
  will not compile or whose plugins are not all there. Also `unsaved`, the
  count of live changes no save holds. Read only; the page asks every three
  seconds. **What plays is recorded, never guessed**: every config compiled
  from a rig file carries, in `_meta`, the SHA-256 of the exact bytes
  compiled and the bytes (`rig.stamp_source`: `source_sha256`,
  `source_text`), written with the config by whatever made the rig play it
  (`up`, a restart, every live switch: a revert, a load, a removal, Add amp,
  a reload, Undo's switches, a pedal's Program Change). The state file names
  that config, so an agent started later, the CLI and the pedals read the
  same record. A save over the file while it was what plays, and a pedal
  assigned live, record the bytes they wrote, in the same held section as
  the write and before git is asked anything; their Undo puts the record
  back with the file. A save over a file with an edit the rig does not play
  (a channel added, not yet reloaded) records nothing, since the edit is
  still not played. The GET compares the file's hash with the record and
  compiles only when they differ, to say what a reload would do, keeping
  that by what the compile and the decision read (the file, the running
  config, the state file, the amp's last wiring look, the machine file's
  contents, the plugins and amp models there are, the port table). It
  records nothing, and takes the amp's last wiring look, as `/health` does.
  Bytes that differ and compile to what plays (a comment changed by hand)
  are not a change. A config from before #142 records nothing: then the
  file is compared by what it compiles to.
- **`POST /rig/reload {"rig"?, "discard"?, "restart"?}`**: **live** where
  `rigfile.diff` can take the running rig there (a plugin's parameters, its
  bypass, a plugin added, removed or moved), **by restart** where it cannot
  (a channel added, removed or moved, an input on another role, the MIDI map
  Sushi loads, the amp's model). With `"restart": false` one that would
  restart is **409 `restarts`** with `why`, nothing changed, until
  `"restart": true`. A file that is what plays is a no-op that says so
  (`how: "unchanged"`, `note`), unless there is unsaved work and `"discard":
  true`, which plays the file over it. 200 with `file`, `changed`, `how`
  (`live`, `restart`, `unchanged`), `why`, `seconds`, `plan`, and `entry`
  (`op: "rig"`, `args.reload`), the new baseline. The listener follows the
  rig after (`_midi_sync`). 409 `not_switched` (or 504) when the rig could
  not be made to play it, with `midi_note`.
- **Refused**, each before anything changes: `no_rig`, `v1`, `panel`
  (restart it instead, which stops the retired panel and reloads the file),
  `changed` (`rig` given and another running), `rig_problem` and
  `plugins_missing` (the compiler's and the switch's words, after "not
  reloaded:"), `unsaved` (unless `"discard": true`), `restarts`; `busy`
  while a lifecycle command runs; `403 cross_site` from another site's page.
- **One Undo** (#209): one step, label "reload guitar_vocal", `act:
  "reload"`, `apply: "switch"`: the file put back as it played before the
  reload, and the rig switched into it (a restart, asked, where the reload
  was one). The page's edits of the file this run that waited for the
  reload are inside it, not steps of their own, so one press takes back an
  Add channel and the reload that played it. The bytes put back are the
  ones the running config records, so an agent started after a hand edit
  undoes it all the same. Folded are only the page's edits made since the file
  was last what plays: the walk back stops at the edit made over the
  recorded bytes, or at a step that left the file what plays. A save or a
  pedal assignment over an edit the rig did not play, met on the way, means
  putting back what played would lose what it wrote: then (and for a run
  that records nothing) the step is `none`, says why, and Revert… goes back
  to a save.

**Channel order is played by Sushi**, so a move is never live. The compiler
gives each channel its track in the file's order, its engine inputs from the
first free one on, and its own output bus by its place (`compile_rig`:
`next_input`, `engine_bus: 1 + index`), the patchbay wires each role to the
engine inputs that gives, and the recorder takes each channel's stem from its
bus. Moving a channel changes the track order (`track_order`, "which Sushi
takes only at load") and the inputs and outputs of every channel between the
two places (`track`), and `rigfile.diff` restarts for both; the sends and the
master are the same whatever the order (each send names `master_return`, and
the master is always the last track). Shown in
`tests/test_agent_reload.py` on a copy of `guitar_vocal`.

Not run against a live Sushi or on the rig: shown against the fakes of the
tests (`test_agent.RigLive`, the agent's real switch). That a reload said
live is heard with no gap is the live switch's claim (#112), not measured
here.

## Recording from the web UI

`up --rig` (what the page starts, and `--direct` too) starts **`sushi-rig
recorder`**: a child of the rig, in its process group, under `pw-jack` with the rig's
quantum, because the capture engine is a JACK client and the agent is not under
`pw-jack` and must not be. The agent asks it over a Unix socket beside the state
file (`recorder.sock`, mode 0600), so an agent started later, or one that never
held the rig, finds it too. A child rather than started at the first RECORD:
it is then supervised like Sushi (a crash is in `/health`, under
`agent.supervisor.crashed`, and is **not restarted**), it stops with the rig
(`down`'s SIGINT finishes a running take), and it opens no JACK client until a
take. `POST /record/start {"name"?}` names the take (with no name,
`<rig>-<date>-take-<nn>`, which `GET /record` offers while idle as
`default_name`: [Takes](takes.md#names)), sends the run's files from the state file
as it is now and the amp as the agent last sent it (the amp a save writes), and
the recorder plans the take then with `transport.record_session`: eight
columns for guitar_vocal, the plan's refusals, a
take whose config is the one Sushi loaded for the rig running now (a live
switch rewrites it) and whose rig.yaml is the rig file at RECORD.
`POST /record/stop` answers `take check`'s verdict. Each start and stop is in
`/live/log` (`op: "record"`), and undo passes over them. Refused, each with a
`code`: no rig, a v1 run (a
take records each channel's own output, which only a rig of channels has), a
take already running, none running, a run with no recorder or one whose
recorder crashed, and a run the recorder cannot plan a take for, with its
reason. **A stop, restart, rig switch or model change while recording finishes
the take first**, and its answer carries the take's; finished rather than
refused, because the command is yours and made on purpose, and a refused
Program Change would be a pedal doing nothing mid-set (an `up`, which refuses
a running rig, leaves the take alone). The amp a take names is the one playing
when it starts: a fader or model change asked for during a start waits for it.
`GET /takes` lists the takes folder: each take's length, stems, whether it is
complete, audio lost, and `take check`'s problems, a take checked again only
when a file in its folder changes. The page no longer asks for it (#189: the
page names the folder instead, and a stop's answer has the take's `folder`
and verdict); it stays for curl and scripts, and for the desk's
**Takes** tab, which reads it when opened.

**The room left and the meters (#139).** `GET /record`'s idle and
recording answers carry the recorder's `rate` and `bytes_per_second` (every
channel of every stem the take records, at its rate, in float32: four bytes a
sample), and `space`: `free_bytes` of the takes folder's filesystem (the
nearest folder that exists; a link to a drive not plugged in is `null`, with
the `problem`, as `doctor`'s disk check says it), that rate, and
`seconds_left`, the one over the other, rounded down. A recording answer also
carries the take's `error` (`null` while its writer writes) and `lost_frames`
so far: a disk that fills mid-take is said while the take runs, as its stop
will say it, not only in its folder afterwards, and once in the recorder's
log. Frames still waiting in the ring are not counted until the writer has
failed, when nothing will write them. A RECORD with less room than a minute
of what the take's stems write (`recorder_process.MIN_RECORD_S`) is refused,
409 `space`, with the seconds that would fit; room that cannot be read is not
refused. The room is read once, before the start: a disk filled by
something else after that is said by the take's `error` when it stops
writing. **Not run on the rig:** shown with a writer made to fail and the
free space stood in; no disk has been filled under a real take.
`GET /record/levels` is
the meters': each stem's peak per channel in dBFS since the last read (`null`
for exact silence; `peaks_dbfs: null` for every stem on the first read after
none), `idle` with no take. The recorder measures them in its writer thread,
on the blocks it writes to disk, never in the capture callback (`push` is as
it was), and only for 2 s after a read (`recorder.METER_LEASE_S`): with no page
asking it measures nothing, and a page reads them only while it shows a take
running. Nothing is added to the audio graph: no node, no link, no client.
Measured in a container (four Xeon cores at 2.1 GHz, no GPU), an eight-column
take of noise pushed at a 256 quantum's pace, 20 s each: the process serving
the agent and the recorder used 4.5% of a core with no page, 5.0% with a page
on the old rack and 5.1% on the old stage before this; after, 4.5 to 4.8% with no
page, 5.3 to 5.5% on the rack and 6.6 to 6.8% on the stage with the meters
reading ten times a second (measured before the desk; not measured on it). Chromium used 2.3 to 2.7% without the meters and
9.1 to 9.8% with them, of which about 4.5 points are the ten requests a second
themselves. In the writer, 21 us per 4096-frame chunk of eight columns
measuring, 0.2 us not (`column_peaks`), beside a write of about 130 us.
Not refused for a phone: a read changes nothing, and nothing is remembered
for `/health` (a page asks ten times a second): `409 no_recorder`, `504
recorder_timeout`.

**A take's files (#139).** `GET /takes/{take}/{file}` serves one file of one
take, read-only, for the Takes tab to play a stem in the
browser's own audio element (in ranges, as `FileResponse` serves them) or save
it (`?download=1`). The take must be a plain name directly in the takes
folder and the file a plain name directly in it (no slash, no `..`, nothing
starting with `.`, no `_archive`), and both are checked again once resolved,
so a link that leads out is refused too: anything else is `404`
(`take_file`). `.wav` is `audio/wav`, `.png` (a cover) `image/png`, the take's
text files plain text, any other file only a download; every answer is `nosniff` with a sandboxing CSP,
so nothing in a take runs as the agent's page. Its reads are refused to
another site's page (`403 cross_site`), as writes are. No rig is needed, and
the recorder is not asked.

**A take's cover (#228).** `POST /record/cover?take=NAME`, with a PNG as the
body, is how a page sends the cover of the take that has just stopped: a
frame of its visualiser ([the web UI](web-ui.md#a-takes-cover)). The agent
writes it as `cover.png` in the folder of **the take it last stopped** (by
request, or finished by a stop, restart, switch or model change), the
takes folder and that take's name: the folder is never one from the request,
and `take` is only compared with that name, so a cover sent for another take
is refused (`409 not_latest`). So is one whose `take_id`, where the page
sends one and the stop said one, is not that take's: another take of the
same name, started and stopped since. So is one before any take has stopped here or
after the next has started (`409 no_take`). That is asked again, by the
stop and not the name, under the record lock just before the write: a take
started, or started and stopped, under the same name while the body was
still arriving makes it `409 no_take`, and neither take gets that cover. The body is checked as a PNG
(its signature, header and end; at most 1024 px a side: `take.check_cover`)
and read no further than 2 MiB (`413 too_large`, by its `Content-Length`
before reading where it has one); `400 not_png` says what is wrong with it.
Written atomically and in a thread (`take.write_cover`), after the take is
finished and in the agent, never the recorder. **One cover a take**: the
first written stays and any later one is `409 cover_exists`, so with several
pages open the first to send wins. `409 no_folder` when the take's folder has
gone. `200` with `name`, `cover` (its address), `cover_v` and `said`. `GET
/record`'s idle answer carries `last_take`, `{name, cover, cover_v}`, the
take this agent last stopped and its cover's address once it has one (`null`
before any stop and while a take runs), and `GET /takes` says `cover: true`
and `cover_v` of each take that has one. `cover_v` says which cover it is
(the file's inode and modification time, `take.cover_version`), and the
address carries it (`/takes/{take}/cover.png?v=…`), so a retake's cover
under the same name is another address and a page shows it. The cover is served by `GET /takes/{take}/cover.png` as `image/png`,
with the `nosniff` and sandboxing CSP of every take file. No page open, or
the visualiser off: no cover, and nothing fails.

`POST /takes/open {}` (#189) opens the takes folder in this machine's file
manager: the Takes tab's **Open folder** on the laptop. **Only for a loopback
peer**, since the folder opens on this machine's desktop: anyone else is
`403 not_local`, with the path in the reason. `/health`'s `agent.takes` is
`{dir, can_open}`, the folder and whether this request's peer may ask, which
is what the page offers the button by. Behind the guard in front of every
write, as all of them are. The folder is always the agent's own takes
folder, never one from the request, whose body must be empty (`400`
otherwise). It runs `xdg-open`, or else `gio open`, on the folder with no
shell, in its own session, off the loop: `409 no_opener` when neither is
installed, `409 no_folder` before the first take makes the folder, `502
open_failed` with what the opener said when it exits non-zero, and `200`
with `said` otherwise (an opener still running after 5 s is left to run, and
reaped when it ends). Behind a reverse proxy on this machine every request
looks local, as `is_local` says of the amp's model by path, so a phone
through such a proxy would get the button and open the folder on the
laptop's screen; nothing else. **Not run on a desktop**: the tests run
stand-in openers, and whether a systemd user service's agent can reach the
desktop session (its `DISPLAY` or `WAYLAND_DISPLAY`) is not known.

The machine file names the guitar's port by its PipeWire alias
(`Audient iD14:capture_AUX0`, what the patchbay matches), and a JACK client
sees it as `Audient iD14 Multichannel:capture_AUX0`, so each port a take names
is resolved to the name JACK sees before the take is planned
(`transport.jack_port`), and the capture engine then finds it among the ports
its own JACK client lists, by name or by JACK alias; the machine file stays as
it is, since the patchbay needs the alias. **A take was captured on the rig on
2026-11-06** (electric-chorus-2, five columns, 24.6 s, `take check` ok; see
[Takes](takes.md#the-capture-engine)). A take of a two-channel rig, guitar and
vocal, has since been recorded from the page and its `master.wav` listened
back (at Sonny's word; MANIFEST, 2026-11-14), with no figures kept. Still not
run on the rig: a stereo dry tap, the engine's own match by JACK alias, which
is the second line when the first resolution cannot read the graph, and a
stop, switch or model change made while a take is recording.

### Keep that (#225)

`POST /record/keep {"name"?}` saves what the recorder has just heard as a take
of its own: the last `keep_seconds` (60 to 120, 90 by default) of the master
(`keep: mix`) or of every stem (`keep: stems`), as the machine file's
`recorder:` says ([the machine file](machine-file.md#the-recorder-225)). **Off
unless the machine file turns it on**: with `keep: off`, the default, the
agent sends the recorder nothing new and the recorder arms nothing, so no JACK
client is opened and no memory held.

- **The buffer.** While a rig of channels runs and its machine file says keep
  is on, the agent sends the recorder `arm` with the run's files every 2 s
  (`KEEP_ARM_S`) and at once after a lifecycle command, and once more when the
  file turns it off. The recorder plans the buffer as it plans a take
  (`plan_for_run`: the same ports, at its quantum) and captures through a JACK
  client of its own, `sushi-rig-keep`, into a history of `keep_seconds` plus
  5 s that nothing drains: the oldest frame is written over. It is kept while
  the rig file, the stems, the rate, the quantum and the setting stay the
  same, its config refreshed, and **starts again, empty, when any changes**: a
  rig switch empties it. A take started while it is armed for the same ports
  reads its client rather than opening a second, and that take's
  `capture.engine.client` says `sushi-rig-keep`.
- **A keep** is a take named as a start names one (no name is the next
  `<rig>-<date>-take-<nn>`), with the amp as the agent last sent it. The amp's
  lock is held only while the amp is read; the record lock for the whole keep,
  so a start or a stop through the agent waits for its write (120 s of eight
  columns took 0.3 s on a development machine; not timed on the rig). The
  recorder holds its own lock only while it checks the keep and makes its
  folder: its write runs beside an arm, a start or a stop, and a take of the
  keep's name is refused meanwhile. Its config is the one Sushi
  loaded, as last read at an arm; its rig.yaml the rig file now. It holds what
  was played up to the keep, written oldest first from the live buffer (no
  copy of it made first), and is finished and checked as a stop finishes a
  take: the answer is `take check`'s verdict, with `name`, `seconds`,
  `complete`, `problems`, `stems`, `mode`, `said`, `amp` and the log `entry`
  (`op: "record"`, `action: "keep"`, `by`). Its take.yaml says `kept:
  {seconds, mode}`, and its `recorded_at` is when the playing it holds began.
- **During a take** a keep is a take of its own and the running take carries
  on; it may not take the running take's name.
- **The witnesses are the window's.** Its `capture` counts xruns, quantum
  changes, blocks the engine skipped or could not push, engine errors and
  columns that went silent only where they fell inside the kept window, not
  over the evening the buffer ran (`keep.KeepBuffer.window_capture`); an
  engine counter is marked when it is read, every 0.1 s, so one just before
  the window's start may be counted in it. `slowest_callback_us` is the
  slowest since the buffer was armed. If playing overtakes the write (it has
  5 s in hand), the take is cut where it was and says so, `complete: false`.
  A take sharing the buffer's client is accounted over its own window:
  its errors and push errors (what its own push raised is counted for it,
  never in a keep's window), and the slowest callback since it started.
- **A take sharing the client is linked as any take is.** Before it reads the
  buffer's client, each of the plan's sources is matched by name, the rate and
  quantum checked, and each link read back and made again where it went (an
  interface replugged takes its links with it); a take whose links cannot be
  made is refused with why, as a take on its own client is. The buffer's own
  links are looked at on every arm too, a take reading it or not: a read of
  the links of each of its ports, and the sources matched and the links made
  again only where one went. One that cannot be made, or a look that failed
  as the graph changed under it, is said once, and in `keep.links` while it
  lasts; the arm goes on.
- **A buffer whose capture stopped** (the server shut its client down, or
  nothing has reached it for 2 s) is `stalled`: a keep is refused `stale` and
  saves nothing, since what it holds is old, and the next arm starts it again,
  empty. While a take reads it, the keep is refused all the same; once
  stopped, the take says "the capture engine failed: …" as a take on its own
  client does; and the buffer is started again by the first arm after.
- **The recorder stopping** (a `down`) finishes a running take, then waits
  for a keep still being written, 2.5 s at most (`KEEP_CLOSE_S`), and says
  one it left unfinished: inside the 3 s a `down` gives it before SIGTERM. A
  longer keep is cut off there, its take `complete: false`. A `down` through
  the agent waits for a keep the agent is making first, since the keep holds
  the record lock its take's finish takes (30 s at most, `KEEP_TIMEOUT`).
- **Refused**, each with a `code`: `busy`, `no_rig`, `v1`, `no_recorder`
  (409); `not_armed` (409: keep is off, or the buffer could not be armed, with
  why), `empty` (409: nothing held yet), `space` (409: less room than the keep
  plus a minute of the take's stems, and a minute more of a take recording
  meanwhile), `stale` (409: the buffer's capture had stopped); `name` (400,
  also a name a keep is being written under); `failed` (502);
  `recorder_timeout` (504, past 30 s, `KEEP_TIMEOUT`).
- **Where it is.** Every `GET /record` answer from the recorder carries
  `keep`: `state` (`off`, `filling`, `ready`, `stalled` or `error`), `mode`,
  `length_s`, and while armed `held_s` and `stems`; `reason` when off, stalled
  or in error, `note` for a change put off until a running take that reads the
  buffer stops, `links` while one of its links cannot be made again, and
  `saving`, the names of keeps being written. A take's own
  `doing` is never a keep's. `/health`'s `agent.keep` is `{buffer, last}`: what
  the last arm said, `null` when none was sent (always, with keep off) and once
  an arm has turned it off, and the last keep this agent made.
- **The arm.** Every 2 s, and at once when a rig comes up or changes. With
  keep off and the machine file unchanged since it said so, that is one stat
  of the file and nothing more. Turned off while a take reads the buffer, it
  is sent until the recorder answers `off`, which it does once the take
  stops. The recorder parses the machine file only when a stat of it
  changes, never at every arm: the arm reaches the process whose callback
  captures.
- **A pedal**: a switch whose machine-file `job` is `keep` does the same
  ([MIDI](midi.md#c-is-next-and-d-is-mute-all-224)), as a task of its own: a
  press of another switch meanwhile is not held up by the keep's write. No machine file gives a
  switch that job. The page's button is not built yet; it will call this
  route and read `GET /record`'s `keep`.

**Not run on the rig**: a buffer against a live PipeWire, its xruns over a long
session at quantum 128 with it on and off, the memory it leaves, a keep's write
time while playing, a keep passing `take check` there, a pedal press, and a
switch re-arming it. Run here with stand-in engines: everything else.

## The play log

The agent records what the rig did while it was played, by itself, with
nothing to start: whenever a rig is up and the agent runs (as a service, or
from a terminal), it appends JSON lines to
`$XDG_STATE_HOME/sushi-rig/playlogs/YYYY-MM-DD.jsonl` (`~/.local/state/...`
without it), one file per local day. Thirty days are kept and the files are
held under 50 MB together, the oldest day going first; today's is never
deleted, and should it alone reach the cap nothing more is written that day.
`sushi-rig playlog` reads it back ([Commands](commands.md#the-play-log)).
It is `playlog.py`; its docstring has the detail.

| Line | When | What |
|---|---|---|
| `sample` | every 10 s while a rig is up | the rig, its run and the setlist's song; from pw-top, when the sample has a run (below): quantum and rate as granted, DSP load, the rig's xruns since the last run (`xruns`, the nodes the Load plate's xruns count) and the audio device's apart (`device_xruns`); CPU% and RSS from `/proc` for Sushi, Carla, the recorder, PipeWire and the agent; from `/sys` only cheap files: the CPU governor and clock, and the CPU's own temperature (coretemp, k10temp or zenpower hwmon) if there is one; pages connected, a count and total handler time per route (by its path pattern; anything else is `other`), MIDI messages heard, whether a take records; and `cost`, the sample's own CPU time and which pw-top run it had |
| `sys` | at a run's start and end, at an xrun burst (at most once a minute), and every 5 min | what is read through ACPI or the embedded controller, which can stall a CPU: mains, the battery's percent and status, the ACPI thermal zones. At a run's start also each rig process's thread scheduling, read once: thread count, policies and the highest realtime priority (are Sushi's audio threads SCHED_FIFO?) |
| `latency` | at each start, switch, amp restart and graph change (a node or the quantum changed between samples), once a pw-top run has shown the granted quantum; with the requested one, saying why, if pw-top does not list the rig's nodes or has not run a minute after the run began | the chain from the guitar's capture port to the monitors' playback port, read from one `pw-dump` (read-only): each device's ALSA period, period count and headroom, the latency PipeWire states on each port, the quantum, each plugin's declared latency (an LV2 latency port, which Sushi shows as a parameter named `latency`), and the predicted round trip in frames and ms. `quantum_from` says whether the quantum and rate are pw-top's (the graph's grant) or, with no pw-top run of that rig to go on, the requested ones and why. **Labelled "reported, not measured"**: the interface's converters and USB are in no report, and only a loopback cable measures them |
| `event` | as it happens | starts, stops and restarts with their phases (prepare, qpwgraph, each child's spawn, Sushi's gRPC up, `qpwgraph_kept` for what is left of qpwgraph's watch, the links checked, the amp's knobs) and their time, and for a start or restart the quantum its run asked for (`quantum`) and how many qpwgraph starts it took (`qpwgraph_attempts`, #349: more than 1 when it died and was started again; none for a step refused before it starts anything; a failed restart that brought the rig back counts the bringing back's); switches with how they went; amp model restarts; a child's exit, at the next sample; a problem the page's Broken band would show, raised and cleared; an xrun burst (more than 3 of the rig's in a sample); a take started and stopped; the agent's start and stop |
| `meta` | at the top of each file and at each rig start | the versions of Python, elkpy, Sushi, PipeWire and the kernel, the machine file's SHA-256 (not its name, nor its contents), the checkout's commit, the log's settings |

**pw-top, and so PipeWire's profiler, is not run for the log alone more than
once a minute.** A page open on LOAD runs it every two seconds anyway; a
sample uses that run when there is a fresh one (`cost.pw_top: "shared"`). With
no page, the log runs it itself at most every 60 s (`"own"`), counted from the
last run it had, and the samples between have none (`"none"`; no load or
quantum in them). pw-top's ERR counts are cumulative, so the xruns since the
last run stay exact; the load is a snapshot a minute apart. A live switch is
the same run (the same supervisor and start), so its nodes' counts go on
rather than being counted again from zero. A page's run from before a run was
first seen (a restart while a page is open) is not used for it: the old
Sushi's cumulative counts would read as the new one's xruns.

**Private.** Machine files are named after the host, so no line holds one's
name. The home folder (written `~`), the host's names (`<host>`) and the
login's names (`<user>`: its user's, `USER` and `LOGNAME`, three letters or
more, not `root`), each in any case and as a whole token only, are taken out
of every value as it is queued,
failure reasons, `pw-dump`'s errors and what is written as its `repr`
included, from each file's first `meta`, and again from each file `--bundle`
packs. A host named as a process or node the log writes about (`sushi`,
`carla`, `pipewire`, a node pw-top lists) is left alone, so the log keeps its
own words. So is a login that is one of the log's words (`rig`, `why`, `max`:
each word of `playlog.py`'s strings, `playlog.log_words`), all digits, or
`user` or `host`, and a login is never taken out of a word it is joined to by
`_` (`rig_seen`). A key keeps its login-sized words, since keys are the log's
own, except in a map of names (`children`, `tracks`, `plugins_by_track`,
`nodes`, `procs`, `scheduling`, `http`). Scrubbing a line twice, as a bundle
does, leaves it as once.

**What it costs.** No process is left running and no client joins the audio
graph: a sample is reads of `/proc` for the rig's known processes (found once
at a run's start; Sushi is an AppImage, so its wrapper's descendants are
looked for then too) and of cpufreq and hwmon, and a pw-top run as above; a
latency line is one `pw-dump` and a read of Sushi's plugins over gRPC, on a
start or a change only. Nothing touches the audio thread, and everything that
blocks runs off the event loop. Measured in a container against a private
PipeWire 1.0.5 and Sushi 1.3.0, before the changes above made a sample
lighter: about 1.2 ms of CPU a sample (median of 12, worst 4 ms), an append of
about 0.15 ms, about 1 KB a sample (some 370 KB an hour). **A log that fails
never touches the rig or the agent**: every call the agent makes into it is
guarded, and a full or read-only disk, an unreadable `/sys`, a bug in it, is
said once on the agent's stderr and the log backs off (60 s, doubling to
15 min), saying how many lines it lost when it writes again.

**Sushi's own timings are not read.** Turning them on (`--timing-statistics`
or `SetTimingsEnabled`) raised Sushi's busy time per cycle from about 505 µs
to 595-765 µs in the container above (quantum 256, one Rubber Band plugin), so
the log leaves them off and does not ask for them.

**Only a rig the agent can see is sampled.** Through the agent (the page, a
pedal, or `sushi-rig up` while the agent runs, which asks it) a start is an
event with its phases, followed by the samples and a latency line. A rig
started without the agent (`up --direct`, or `up` with no agent running) is
started by the forked supervisor, which runs no log, and the CLI writes none
and says nothing of one: such a rig is not sampled. An agent that is running,
or is started later, finds it up at its next sample and records it from there
(`why: "rig_seen"`, with no start event or phases).

**Off, for emergencies.** `sushi-rig agent --no-play-log`, or
`SUSHI_RIG_PLAY_LOG=0` in the agent's environment (or `off`, `no`, `false`;
`systemctl --user edit sushi-rig-agent.service` for the service).
`--play-log-interval SECONDS` or `SUSHI_RIG_PLAY_LOG_INTERVAL` changes the
10 s; `SUSHI_RIG_PLAY_LOG_DIR` the folder. The agent says on start which it
is: `play log: every 10 s while a rig is up, in ...`, or `play log: off (...)`.

**Not yet run on the rig machine.** The iD14's latency params, the laptop's
`/sys` (the container has no cpufreq, hwmon, thermal or power-supply files),
the audio threads' scheduling, and the cost there, are the next play's to
show.
