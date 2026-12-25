# Environment

What the rig machine needs, how to set it up, and the checks that say whether
it will run the rig.

Verified on the rig machine (`sonny-dewfall-XPS-9320`):

| | Status |
|---|---|
| Sushi 1.3.0 | ✅ built with `vst3, lv2, jack, rpc control, ableton link` |
| LV2 plugins discoverable | ✅ every URI in `plugin-manifest.txt` but six, from the bundles in `plugins/`; `sushi-rig plugins check` is the test. Not installed there yet: Rubber Band 4.0's Live shifter (#164) and string-machine chorus (#177), which are built, not packaged ([Plugins](plugins.md#rubber-band-40-built-for-the-octave)), and the packaged Calf Envelope Filter, abGate, GxBigMuffPi and GxZita_rev1-Stereo (#177, [Plugins](plugins.md#string-machine-chorus-built-for-the-string-machine)) |
| PipeWire / JACK, qpwgraph | ✅ |
| `lilv` Python bindings (system) | ✅ `python3-lilv` + `liblilv-dev` |
| `elkpy` (in `tool/.venv`) | ✅ imports cleanly on Python 3.14 |
| `python-osc` (in `tool/.venv`) | ✅ for the amp's control (Carla's OSC): the agent's, and `up`'s replay of the amp's knobs; in the `live` and `agent` extras |

Sushi's LV2 support is **Linux-only** — it is excluded from the macOS and Windows
builds. Authoring has to happen here.

## Setting up from scratch

```bash
sudo apt install python3-pip python3-venv python3-lilv lv2-dev lilv-utils liblilv-dev
cd tool && python3 -m venv --system-site-packages .venv
source .venv/bin/activate
pip install -e ".[dev,live,agent,capture]"   # the tests, Sushi's gRPC, the agent and web UI, recording
pip install -e ".[audio]"   # optional: numpy, for the audio test signals and analysis (#40)

# put `sushi-rig` on PATH, so `up`/`down` work from any directory
mkdir -p ~/.local/bin
ln -sf "$PWD/.venv/bin/sushi-rig" ~/.local/bin/sushi-rig
```

That last step links only the `sushi-rig` entry point, not the venv's `python`
and `pip`. Debian and Ubuntu's stock `~/.profile` already adds `~/.local/bin` to
`PATH` when the directory exists — but it is read at **login**, so an existing
terminal will not see it until you log out and back in. For this shell only:

```bash
export PATH="$HOME/.local/bin:$PATH"
```

The command resolves the rig from its own install location, not your working
directory, so it does the same thing from anywhere.

The extras, from `tool/pyproject.toml` (the package needs Python 3.11 or later):

| Extra | Brings | For |
|---|---|---|
| `live` | elkpy, python-osc | talking to a running Sushi, and to Carla |
| `agent` | aiohttp, python-osc | `sushi-rig agent` and the web UI |
| `capture` | JACK-Client, numpy | recording takes; needs `libjack-jackd2-0` and `pw-jack` on the machine too |
| `midi` | alsa-midi | the agent's pedals; needs libasound (`libasound2t64`) |
| `audio` | numpy | offline test signals and analysis |
| `dev` | pytest | the tests |
| `ui-test` | playwright | the web UI's browser tests ([Tests and CI](testing.md)) |

After a pull that adds a dependency, run the `pip install -e` line again.

Untracked but required at run time: Sushi 1.3.0 itself, as `./sushi` at the
repository root (the AppImage, or a symlink to it), and `plugins/`
([Plugins and portability](plugins.md)), which needs Rubber Band 4.0 built
into it for the octave ([the commands](plugins.md#rubber-band-40-built-for-the-octave)). The amp needs Carla and the neural amp
modeler's LV2 plugin, and the patchbay needs qpwgraph (apt's 0.9.9, or 1.0.5
built here: [below](#qpwgraph-105-built-here-321)). The rig no longer
starts a tuner process (#262): fmit, the one it ran, is not needed. Its
replacement is GxTuner inside Sushi (#58), from guitarix-lv2, which the rig
already installs, assembled into `plugins/` with the rest of the manifest.
The Audient iD14 needs its volume fix once per machine:
[The audio interface](../guide/audio-interface.md).

Two snags this hit in practice. **`lv2-dev` alone is not enough** —
`python3-lilv`'s ctypes binding looks for the unversioned `liblilv-0.so`, which
is shipped by `liblilv-dev`, not `lv2-dev`; without it, `import lilv` fails with
`OSError: liblilv-0.so: cannot open shared object file`. And a venv will not see
the system `python3-lilv` at all unless created with `--system-site-packages`.

## qpwgraph 1.0.5, built here (#321)

Ubuntu 26.04 packages qpwgraph 0.9.9-1. Upstream's 1.0.5 starts again after
a qpwgraph was killed, where 0.9.9 exits 2 on the next start, which is the
first cause of #14. [`scripts/install-qpwgraph.sh`](../../scripts/install-qpwgraph.sh)
builds it beside apt's. Not yet run on the rig.

```bash
scripts/install-qpwgraph.sh            # build 1.0.5 and switch the rig to it
scripts/install-qpwgraph.sh --revert   # back to apt's 0.9.9
```

Run it as yourself; it uses sudo where it must. apt's qpwgraph must be
installed (`sudo apt install qpwgraph`), since that is what `--revert` goes
back to; the script refuses without it.

**It stops rather than upgrade anything.** Each `-dev` package it needs
wants its library at the very same version (`libpipewire-0.3-dev` wants
`libpipewire-0.3-0t64` at its own version, `libasound2-dev` wants
`libasound2t64`, Qt's likewise), so if the archive has moved on since the
machine was last upgraded, installing them would upgrade PipeWire, ALSA or
Qt as well. The script asks apt first (`apt-get -s`), and if any installed
package would be upgraded it lists them with their versions and installs
nothing. Then upgrade the system on its own (`sudo apt upgrade`), check the
rig, and run the script again; or pass `--allow-upgrades` to take the
upgrades with the build packages. `--yes` only stops apt asking; it never
allows an upgrade. A removal is always refused.

Otherwise it prints the packages apt will install, and apt asks before
installing them. It builds the pinned commit in a temporary folder (20 s of
compiling in a test container), installs it in `/opt/qpwgraph-1.0.5`, and
links `/usr/local/bin/qpwgraph` to it. The rig starts `qpwgraph` by name,
so PATH decides which one runs; `/usr/local/bin` is expected to come before
`/usr/bin`, as it does in Ubuntu's default PATH, and the script checks
rather than assumes. It ends by saying which qpwgraph this shell's PATH
finds and its version, and which one the agent's PATH finds: the running
agent's own (read from its process), or with no agent running, the systemd
user manager's. If the agent's finds another, it says so; restart the agent
from a shell or service whose PATH finds `/usr/local/bin/qpwgraph`.
Otherwise stop the rig and start it again: its next start runs 1.0.5, and
the agent need not be restarted.

`--revert` removes the link and `/opt/qpwgraph-1.0.5` (and anything a run
stopped mid-way left beside it), and only what carries the script's own
`BUILT-FROM` file, so PATH finds apt's `/usr/bin/qpwgraph` again. The build
packages stay installed. Neither the install nor the revert touches apt's
qpwgraph, WirePlumber, the PipeWire configuration, the machine files or the
interface's routing; the only packages they change are the build packages,
and with `--allow-upgrades` what those need upgraded.

`qpwgraph --version` says which one a shell finds (it prints to stderr; over
SSH, with no display, put `QT_QPA_PLATFORM=offscreen` in front of it). A
shell that ran qpwgraph before the switch may remember the old path: run
`hash -r` or open a new terminal.

The committed patchbays say `version="0.9.9"`, and 1.0.5 reads them as they
are: it never reads that attribute. It writes a patchbay only when told to
save one, with its own version in it. The rig's own safeguards (clearing
the socket, dropping `SESSION_MANAGER`, three attempts) stay as they are
until 1.0.5 has run on the rig. What was found in a container, and what
only the rig can show: MANIFEST.md, "qpwgraph 1.0.5".

## Preflight

```bash
sushi-rig doctor          # the audio environment: will this machine run the rig
sushi-rig plugins check   # every plugin the rig needs resolves from plugins/ alone
```

`doctor` exits non-zero on any failure and **every failure says what to do**,
not just what is wrong. It replaces five commands a human had to run and then
interpret, and it covers what those did not: the audio environment, which is
where every fault in the 2026-10-26 new-machine session actually was — a dead
amp, a webcam clocking the graph at a 2048 quantum, a tuner dragging that webcam
into the rig's clock domain.

**`clock-driver`** follows Sushi's `node.driver-id` to the device that
clocks the rig and wants the one the machine file's `guitar-in` is on (#382).
Another device the file names, such as a USB microphone on a role of its
own, has its own clock: a rig it clocks is resampled to it and inherits its
xruns, so that is a fault naming both devices, as a device the file does not
name at all (the webcam) is. A machine file with no `guitar-in` accepts any
device it names, and the line says so. The guitar's device is told by
PipeWire's `device.id`, read off the nodes whose names equal a name the
file gives it, so a microphone called "USB Audio Device" is not taken for an
interface called "USB Audio", and the interface's playback node, if it is the
one chosen, counts as the guitar's clock; where no node has the exact name,
or the clocking node has no `device.id`, it goes by name: exactly the
guitar's device's name, then exactly another named device's (a fault), and
only then a name starting with the guitar's client and a space. Tested against the 2026-10-26 capture with its fields
moved, not yet with a USB microphone on the rig.

Three states, and the third is the point: a check that *could not run* is
reported as `unchecked`, never as a pass. Most of these questions need PipeWire
and a running rig, so on a bare machine `doctor` tells you what it could not
look at rather than going quiet.

With a rig of channels up, `record-ports` plans a take of it exactly as the
recorder does, from the files the state file names, lists JACK's ports in a
client under `pw-jack` (doctor itself is not under it) and matches them the
way the capture engine does, so doctor fails when RECORD would be refused at
that step and says which stem and port; the line names the JACK port each
machine-file port was found as. Where no JACK client can be opened it says
"needs JACK", unchecked, never green. A node of the rig's own that is absent with the rig
up is said as what it is: the agent's crash record when an agent is running
(the command asks it), else the state file's pid, else a child the rig was
started without; not "the rig is down".

It also checks there is room to record — at least an hour of a take of the
largest rig in `config/`, two stems per channel — and that every `.nam` model
the rig can play, in `amp/models` or wherever a config's `_amp` points, was
trained at the rig's 48 kHz, since a model at the wrong rate changes the tone
without saying so.

**`power-profile`** reads power-profiles-daemon's answer over D-Bus: the
profile in force, what holds it, and whether performance runs degraded.
Power-saver with a rig up is a fault: it is where the crackle of 22 Dec 2026
was found. Any other profile but performance with a rig up is ok, with the
remedy. With no rig up it is ok whatever the profile, since a rig holds
performance while it is up
([Playing out](../guide/playing-out.md#the-power-profile)). No daemon to ask
is unchecked. Ubuntu 26.04 ships power-profiles-daemon 0.30 (with
`powerprofilesctl`); tuned-ppd provides the same D-Bus interface, but
whether it ships a `powerprofilesctl` is not known here.

**`id14-volume`** (#136) looks at the two settings that keep the iD14's
right side as loud as its left ([The audio interface](../guide/audio-interface.md)),
when the machine file's monitor output is on an iD14 and one is attached:
the card's `Speaker Playback Volume` must read 127 (0 dB) on all four values
(`amixer -c iD14 cget`: the card by its id, which a replug cannot move to
another card as it can a number, found from the iD14's nodes in `pw-dump`
that answer to the monitor output's name; with two such, neither is read), and
PipeWire must do the iD14's volume in software, `api.alsa.soft-mixer` on its
device in `pw-dump`. If the graph does not say, the rule
`51-id14-soft-volume.conf` in WirePlumber's folders counts. Either missing is
a fault that says the right side will be quiet or silent, with the commands
that fix it, to run with the rig down and in the guide's order, the rule
first; doctor never changes them itself (`alsactl store` needs root).
No iD14 in the machine file, or none attached, is unchecked. `/health`
carries the fault as a warning (`agent.id14`), looked at once a minute at most,
on the `pw-dump` the agent's and the supervisor's looks share while a rig plays
(`patchbay.SHARED`), and on one of its own when none does. **Not yet run on the laptop**:
the `amixer` and `pw-dump` it reads are tested against output written to
amixer's and pw-dump's shapes, not captured.

What it does not cover yet: whether Carla really starts a JACK client under
`pw-jack` (that needs launching it), `clock.allowed-rates` (that needs
`pw-metadata`), and a loopback cable. The
quantum it reports is the one Sushi *asked the graph for*; the delay that
actually results is a measurement, and belongs with `selftest` (issue #49).

## Selftest and its probes

`selftest` itself is half built. What a capture means is decided and tested;
where to capture is too, and can be read before anything is linked:

```bash
sushi-rig probes config/rigs/guitar_vocal.yaml        # every port each probe links
sushi-rig probes config/rigs/guitar_vocal.yaml --amp  # as run with an amp model
```

Every half of every track's output is its own probe, so a chain that comes out
of one side only fails on the silent side; with `--amp`, the amp is probed on
its own and through Sushi, both required to add harmonics. What the plan cannot check it lists —
today that includes whether guitar and vocal leak into each other, since both
come out of bus 0. Linking the ports and capturing needs the rig machine.

**A probe never shares an input with the instrument** (#81). It is played
through `selftest_probe`, a copy of the chain under test on a Sushi input and
output the rig leaves free — for `config/rigs/guitar_vocal.yaml`, input 2 and
outputs 6/7; for `electric_board`, input 1 and outputs 4/5 — so the guitar
keeps playing through its own track, the player hears nothing, and the guitar's
noise is not in the measurement. Injecting beside the instrument, as the plan
used to, measured wrong on the rig: Sushi reads only the first 64 frames of
each quantum of an input with two links. The listing's `track` line says what
the copy carries. What the copy cannot see — a fault only the running instance
has, and the send and return into the master — is listed under NOT CHECKED. The
amp cannot be copied, so its probes still go into the amp the guitar plays
into, and say so (`beside guitar-in`): run those with the guitar quiet. A rig
of three channels fills Sushi's eight outputs and leaves no room for the copy;
its chains are listed as not probed rather than probed beside the instrument.
A probe track left behind by a selftest that was killed is inaudible; SAVE
leaves it out with a warning, and `sushi-rig restart` removes it.

## `plugins check`

**If a URI is absent from `lv2ls`, Sushi cannot load it** regardless of what is
on disk. That is the single most common failure in this project, and
`plugins check` is the version of it that fails loudly — it resolves every URI
the rig needs with `LV2_PATH` set to `plugins/` alone.
