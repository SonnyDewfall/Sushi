# Commands

Everything `sushi-rig` does from a terminal. `sushi-rig <command> --help` has
each command's options. With the agent running, most of what a player needs is
on the web UI instead ([user guides](../guide/README.md)).

| Command | What it does | More |
|---|---|---|
| `agent` | serve the rig, and the web UI, over HTTP on 127.0.0.1:8029 | [The agent](agent.md) |
| `agent --phone` | the same, on the network, printing the address a phone opens | [The agent](agent.md#from-a-phone) |
| `agent install-service` | write the agent's systemd user unit and enable it (`--phone` for the network) | [The agent](agent.md#as-a-service) |
| `up`, `down`, `restart`, `status`, `top` | start, stop and watch the rig | below |
| `doctor` | whether this machine will run the rig, and what to do if not | [Environment](environment.md#preflight) |
| `plugins assemble`, `plugins add`, `plugins check` | build `plugins/` from installed packages, add to it what the manifest gained, and prove it is self-contained | [Plugins](plugins.md) |
| `probe` | what an LV2 plugin, or a `.nam` amp model, declares about itself | [Plugins](plugins.md#choosing-a-plugin) |
| `profile` | component profiles: how one plugin is presented, checked against `probe` | the `plugin-profile` skill under `.claude/skills/` |
| `verify` | check a config loads, names things that exist, and applies what it says | below |
| `nulltest` | render a config offline and check its sound against its reference | [Tests and CI](testing.md) |
| `emit`, `convert` | compile a rig file to a Sushi config; write a v1 config (a retired one, `config/retired/v1/`) as a rig of channels | [The rig file](rig-file.md) |
| `machine check`, `patchbay check`, `patchbay generate` | the machine file and the patchbay made from it | [The machine file](machine-file.md) |
| `take check`, `take repair` | check a take's folder, or mend one cut off by a crash | [Takes](takes.md) |
| `probes` | where selftest would inject and listen for a rig | [Environment](environment.md#selftest-and-its-probes) |
| `save` | capture the running Sushi into a rig file of channels, without the agent | [The v1 workflow](v1-workflow.md#saving) |
| `push`, `capture` | build a rig.yaml in a running Sushi; read its parameter state (`panel` and `listen`, the Open Stage Control panel's, are retired, and so are the v1 configs) | [The v1 workflow](v1-workflow.md) |
| `playlog` | what the rig did the last time it was played, or on a given day; `--bundle` packs it to send | [below](#the-play-log) |
| `recorder` | the process a rig of channels starts so the web UI can record; not run by hand | [The agent](agent.md#recording-from-the-web-ui) |

## Running the rig

```bash
sushi-rig up electric-clean # a rig of channels, config/rigs/<name>.yaml: what the web UI starts
sushi-rig up                # the same, for config/rigs/electric_board.yaml
sushi-rig status            # what is running, and where its logs are
sushi-rig top               # live CPU load per component, and whether xruns are climbing
sushi-rig restart           # stop and bring the same rig straight back
sushi-rig down              # stop everything, and verify it stopped
```

`up` also takes `--no-amp`, and `--amp-model "Some Model.nam"` to
audition a different amp capture without editing the config. It starts no
tuner process: fmit, the external one it used to start, was removed (#262), and
`--no-tuner` is still taken, so a command written before runs, and changes
nothing. The tuner is in Sushi now, the compiler's (#58,
[the rig file](rig-file.md#the-guitars-tuner-58)): `--no-tuner` does not
take it out. It starts no
control panel: the web page, served by `sushi-rig agent`, is the rig's control
surface, and every run is what used to be called headless (`--headless` is
still taken, and changes nothing).

`up --muted` starts the rig with the master muted (Mute all, #224): nothing
reaches the monitors until it is unmuted, from D on the pedals or the desk's
**Mute** key, and takes still record every channel. `restart` and a rig
switch bring a muted rig back muted by themselves, from the state file.

`up --setlist NAME --song N` starts the rig following the setlist
`config/setlists/NAME.yaml` at song N (#224, [the setlist
file](setlist-file.md)): C on the pedals then steps on through its songs.
**`--song` counts from 0**, as the agent's routes do (`--song 0` is the first
song, and the default); `status` says the song counting from 1 (`at song 1`).
`NAME` is the file's name without `.yaml`, and must be there: a typo, a path or
`--song` without `--setlist` is refused before anything starts, with `--direct`
and through the agent alike. It is what the agent's restarts and switches by
restart pass on, as they pass `--muted`; to follow a setlist on a rig that is
already up, the agent's Play (`POST /rig/setlist/play`) does it with no
restart.

Through the agent, an `up NAME` that names no setlist plays on in the one
rig NAME was playing when a `down` through the agent stopped it, at the song
it was on, and says so on stderr (`sushi-rig: plays on in setlist NAME, song
N`), or says why it follows none (the setlist changed since, or the rig
stopped more than 12 h before). `up --no-setlist` starts following no setlist
and drops what was kept. With `--direct` there is no agent, so nothing is
played on in and nothing kept is dropped ([the agent](agent.md), "What else
follows the setlist").

`up --quantum N` asks PipeWire for a block of N samples at 48 kHz, one of 64,
128, 256 or 512, on Sushi, the amp and the recorder alike (any other is refused
before anything starts). Without it a start takes `QUANTUM` in
`tool/src/sushi_rig/rig.py`, **128** since 8 Dec 2026 (256 before): the
loopback measured the interface's round trip at 28 to 29.5 ms at 256, 20.4 ms
at 128 and 15.7 ms at 64, and an empty Sushi added nothing measurable. Lower is
less latency and more wakeups, so more xruns on a busy laptop. `restart
--quantum N` brings the rig back at another; a plain `restart` and a switch by
restart keep one asked for, and a start that asked for none comes back on what
`QUANTUM` says then. One asked for stays asked for, even when it is the
default: after `restart --quantum 128` the state file keeps
`quantum_requested: 128`, so every later restart and switch by restart comes
back at 128 even once `QUANTUM` says 256. To let a rig take `QUANTUM` again,
`down` and then `up` without `--quantum`. The state file, `status` and the agent's `GET /rig` say
the quantum the run asked for (`quantum`); the agent's play log says it at each
start and restart, and its samples say the one PipeWire granted. `doctor` checks Sushi's node
against the running rig's. Going back to 256 for every start is the one line
`QUANTUM = 256` in rig.py.

`up --no-visualiser-tap` means the rig's output is never offered to the web
page's visualiser (#195). `up` itself never starts the visualiser's tap: the
agent starts it on demand, a `pw-loopback` in the rig's group (the child
`vistap`) offering the rig's output to the browser as the input **Sushi rig
output**, when the page's visualiser is about to listen (`POST
/visualiser/tap`), holds it while the page renews its lease, and stops it by
its pid a few minutes after the last page let it go (at once on an xrun
trip), when the agent stops, or with the group on `down`. "The rig's output"
is Sushi's master: the master track's outputs, engine bus 0, after the master
chain, the master limiter (#137) and the master volume, which is what the
monitors are sent. Its two nodes are followers in Sushi's cycle while it runs,
and the cycle waits for them; even with a realtime thread it was "too slow",
a cycle not finished in time, from once in 20 s to five times in 15 s when
measured in a container, which is why it runs only while a visualiser
listens. One with no
realtime thread is refused. `restart` and a switch keep the choice, from the
state file's `visualiser_tap_requested`; through the agent it is
`"visualiser_tap": false` on `POST /rig/up`.

`up <name>` runs a rig of channels, `config/rigs/<name>.yaml` (#30): the
rig is compiled at start into the runtime directory, never into `config/`, and
its patchbay is generated from the rig and the machine file rather than loaded
from `Patchbay/rig.qpwgraph`. The committed patchbay describes the v1 layout,
and on `guitar_vocal` it would feed the guitar into input 1, the vocal channel
under v2, and wire the microphone to inputs the rig does not read, with the rig
looking healthy throughout; a v2 rig therefore always brings its own. It took
`--rig` while v1 configs, `config/<name>.json`, ran too; they are retired
(#218, `config/retired/v1/`), so a rig of channels is all `up` runs, and
`--rig` is still taken and changes nothing. The monitor path was heard to be the
same on 2026-11-01 (two rigs, amp included), and a two-channel rig
(`guitar_vocal`) was measured through a loopback on 2026-11-12, each input
reaching both sides equally
(`tool/spikes/live_rig/RESULTS-loopback-2026-11-12.md`). `restart` brings a v2
rig back as one, and `status` names the rig file. A state file an older `up`
wrote for a v1 config is brought back as the rig of channels of its name.
After any `up`, the supervisor checks that every link in the patchbay it loaded was actually made,
and warns naming the pairs that were not: a channel whose source never reached
it is silent while everything looks healthy, and that is said rather than
discovered.

qpwgraph is started first and watched for 1.5 s, since it can exit silently
just after starting (#14), but the rest of the rig is started meanwhile
(the rig review's C2): Sushi and the amp start, and Sushi's gRPC is waited
for, while that watch runs, and only what is left of it is waited for after.
A qpwgraph that died is started again, up to three attempts in all, as
before; a start given up meanwhile stops there, with no links waited for.
A retry is said (#349's run on the rig, where one was said nowhere and showed
only as a `qpwgraph_kept` phase about two watches long):

- each retry is a line in the agent's log as it is made, with the status the
  one before exited with ("qpwgraph exited (status 2) within 1.5 s of
  starting; starting it again, attempt 2 of 3");
- one that stayed up after a retry is a warning from `up`, with or without
  the agent ("qpwgraph stayed up on attempt 2 of 3: the first exited
  (status 2) within 1.5 s of starting (#14)"). One that never stayed up is
  the warning it was before;
- the play log's start event says how many starts it took
  (`qpwgraph_attempts`, [the agent](agent.md#the-play-log)).

A start that stops before qpwgraph is kept counts none, and so does a step
refused before it starts anything (an `up` while a rig runs), or a start
given up on (past its time) while qpwgraph was kept: never another start's
count. A restart that fails and brings the rig back counts the
bringing back's starts, the qpwgraph that now runs; the failed start's
retries are still each a line of the agent's log. Without the agent there is
no agent log, so the warning is what says it.
Its patchbay is activated, so the links of children up before it are
expected to be made when it loads: **not yet watched on the rig**. The waits after poll faster too: Sushi's gRPC every 0.05 s
(`procs.GRPC_POLL`, was 0.25), the patchbay's links every 0.1 s
(`qpwgraph.LINKS_POLL`, was 1.0; each look is a `pw-link -l` and a
`pw-dump`), Carla's OSC port every 0.05 s (`rig.CARLA_OSC_POLL`, was 0.2).
The deadlines are unchanged. **Not timed on the rig**: the start was 2.1 to
2.4 s there, and these are expected to take about 0.5 to 1.5 s off it (the
review's estimate, a hypothesis).

`up` starts everything and hands the prompt back — the rig is detached, so it
survives closing the terminal. Child output goes to log files rather than your
terminal; `status` prints the paths. It refuses to start a second rig on top of
a running one. With the agent running, `up`, `down`, `restart` and `status` go
through it, and say so in one line; see
[the agent](agent.md#the-cli-asks-the-agent-when-it-is-running).

**Recovery is the answer to failure, not self-healing**
([principle 9](../design/principles.md)). `restart` stops the rig and brings
back the same one — same config, same mode, and the same `--no-amp` /
`--no-visualiser-tap` choices, Mute all (`--muted`) and the playing setlist at its song (`--setlist`), read from the state file rather than from you, since
after a crash you may not remember them, and for a rig of channels the machine
file it was started against. Measured end to end at around five seconds.
Through the agent, a restart that would drop changes it saw and no save has
written is refused; `restart --discard` says to drop them. With Sushi gone it is
never refused: there is nothing left to keep.

`top` answers the question that predicts trouble: how close to the block deadline
each component is running. It is not total CPU — 100% means a node used its whole
time budget for one block and the rig will drop audio. Xruns are reported as a
change rather than a total, since the cumulative count never resets.

`down` signals the rig's **process group**: `sushi.bin` (Sushi re-execs itself
out of a randomly-named AppImage mount), Carla and the recorder are all group
members, so none of them need a pattern to match
and none get left behind. It sends SIGINT, then SIGTERM, then SIGKILL, each
given a few seconds, and goes on to the next at once when everything left in the
group ignores the one sent. A member that is stopped (SIGSTOP, a debugger)
acts on neither SIGINT nor SIGTERM until it is continued, so once one is seen,
half a second after a polite signal, the group is sent SIGCONT, and SIGKILL if
one is still stopped half a second later. A member in uninterruptible sleep
(disk I/O) is left to finish. Through the agent,
a `down` or `restart` while Sushi is not answering (a call to it has timed out
and not returned) gives SIGINT half a second, then SIGKILL. It then checks, and
tells you if anything survived.
Every process `up` starts, and the supervisor that holds them, honours SIGINT,
even when `up` itself was started with SIGINT ignored (a script's `&`, #236).

Running `./sushi -c <config>` by hand, outside these commands, needs `LV2_PATH`
set: see [Plugins](plugins.md#lv2_path).

## The change log: `changes`

```bash
sushi-rig changes                    # every entry in changes/, newest first
sushi-rig changes --since 2026-12-24 # only those on or after a day
sushi-rig changes --check            # what is wrong with the files, as the tests say it
```

The record of what was done, found and decided is a file per change under
`changes/` ([its README](../../changes/README.md) says how to add one); before
2026-12-24 it is `MANIFEST.md`, kept as it stood then, which `changes` ends by
pointing to. It reads the checkout it was installed from, and nothing else.

## The play log

```bash
sushi-rig playlog              # the last session the agent logged with a rig up
sushi-rig playlog 2026-12-05   # one day
sushi-rig playlog --bundle     # and a .tar.gz of its day files and the summary, to send
sushi-rig playlog --json       # the summary as data
```

The agent writes the play log by itself whenever a rig is up
([the agent](agent.md#the-play-log)). `playlog` summarises it: per song (or
rig) the time played, peak and p95 DSP load, xruns and the worst minute; the
start, switch and restart times with their phases; the latency chain and the
round trip it predicts, as reported, not measured; the range of temperatures
(the CPU's, and the ACPI zones'); and the log's own CPU time. A session ends
where the log has a gap of 15 minutes. `--bundle` prints the path it wrote
(under the play log's folder, in `bundles/`, or `-o FILE`), with the home
folder and the host's names taken out of every file in it; three hours of
samples like the container's came to about 1 MB, 50 KB compressed, measured
before samples were made smaller (an upper estimate: the rig's has more
nodes). `--dir` reads another folder.

## Checking a config: `verify`

`verify` answers the question that has caught this project out twice: a config
can load cleanly, name only things that exist, and still not do what it says.
Both times the cause was one key in `initial_state` silently overriding another,
and both times it looked like a save bug rather than a load bug.

```bash
sushi-rig verify config/rigs/electric-chorus-2.yaml  # a rig file: compiled as `up` compiles it, then checked
sushi-rig verify config/retired/v1/electric-clean.json  # any Sushi config .json, a retired v1 one included
sushi-rig verify --all                        # every rig of config/rigs/, about six seconds each
sushi-rig verify --quick                      # skip the check that starts Sushi
```

Sushi loads a compiled config, never the YAML, so a rig file from `config/rigs/`
is compiled first, for this machine and the way `up <name>` compiles it,
and that is what is checked; the compiled file's path is printed. `--all`
compiles each rig as `nulltest` renders it, with no MIDI map (which needs
this machine's file), so it checks the same on any machine; until the v1
configs were retired (#218) it checked `config/*.json`. A YAML file
from anywhere else, or a file that is not JSON, is refused with a sentence
saying what to pass, not a traceback. A compiled rig is also held to ending
with the master's limiter at the compiler's settings (#137,
`verify.limiter_problems`), and, where a channel plays from `guitar-in`, to
the guitar's tuner on its own track at the top of the inputs with no output,
on and with its MIDI out pinned off (#58, `verify.tuner_problems`); the deep
check then shows Sushi applied them.

The deep check loads the config into a throwaway Sushi — `--dummy`, so no audio
hardware, no JACK — and compares the running rig against the file, naming every
parameter, bypass and chain-order difference. It uses a free port and its own
process group, so it is safe to run while you are playing.

The two cheap checks run automatically after `emit`. The deep one stays
explicit: five seconds on every save would be felt while dialling in a tone.

## Checking a config loads

No guitar, no audio interface, no extra dependencies needed. Sushi loads a
compiled config, so compile the rig first: `verify` does, and prints the
compiled file's path.

```bash
sushi-rig verify config/rigs/electric-chorus-2.yaml   # prints the compiled config's path
./sushi --dump-plugins -c <that path>
```

This starts Sushi with the dummy frontend, prints every hosted plugin's
parameters as JSON, and exits. It is the authoritative source for parameter
names, and the cheapest way to know a config is loadable.
