"""A rig as channels you choose the number of, and a master they mix into.

Issue #30, the channel-and-master layer. Today a channel is spelt out by hand
as a Sushi track, its routing, and the engine bus it uses (`config/src/*.yaml`,
read by `spec.RigSpec`). Here a channel is what a player chooses: a name, the
input it plays from, whether that input is mono or stereo, and a chain. Every
engine bus and channel number is allocated here, so choosing three channels in
the UI never means editing a bus number.

    kind: rig
    schema_version: 1
    name: guitar_vocal
    channels:
      - name: guitar
        input: guitar-in        # a role in the machine file
        width: mono             # what the input is; the chain is always stereo
        chain:
          - {name: guitar_compressor, uri: http://...}
        level: -6.0             # optional, dB: the channel in the mix, its send's gain
        pan: -50                # optional, -100 (left) to 100 (right), percent: the mix only (#141)
        mute: true              # optional: the channel out of the mix, its level kept
    master:
      output: monitor-out       # a role in the machine file
      chain: []                 # the player's; the compiler's limiter follows it
      level: -3.0               # optional, dB: the master track's own gain, 0 at most

A rig compiles to a `RigSpec`, so everything downstream — `emit`, `verify`, the
patchbay, the null tests — keeps working on what it already understands. This
module adds no second path to Sushi.

## What a compiled rig looks like

- **Each channel is a stereo track with an output of its own**, its stem, so a
  processed guitar can be recorded apart from the vocal. Nothing is linked to a
  stem unless something is recording it.
- **Each channel sends to the master**, a track carrying a return and then the
  master chain, whose output is the only thing that reaches the monitors.
  Decided 2026-10-31: the monitor mix is made in Sushi.
- **The master track is always last.** Measured (test_send_return.py): a send
  ahead of its return on one thread costs nothing; a master track listed first
  makes every channel 64 samples late. So this is the compiler's job, not a
  thing a person has to know.
- **The master is on engine bus 0**, the stems after it. Bus 0 is the one bus
  Sushi's offline frontend has, so what you hear is what can be rendered.
- **The master ends with the limiter** (#137, option 2, chosen 2026-11-17):
  `master_limiter`, mda/Limiter at fixed settings (`LIMITER_SETTINGS`), last on
  the master's chain after the player's plugins, as the return is first. It is
  the compiler's as the sends are: never in a rig file, never saved into one,
  never moved, removed, bypassed or retuned through the agent. A soft safety
  net, not a ceiling: below -1 dBFS it passes the signal bit for bit, so no
  sound reference changes. A very loud input still gets out: in Sushi 1.3.0,
  +20 dBFS of noise came out at between -0.4 and +4.7 dBFS depending on how it
  arrived, +26 dBFS at about +12, and at +40 dBFS it can come out louder than it
  went in. Known and accepted (`tool/spikes/master_limiter/`,
  `tests/test_limiter_sushi.py`).
- **The master volume stops at 0 dB** (`MASTER_LEVEL_MAX`). Sushi applies a
  track's gain after its plugins, so the master's gain comes after the limiter
  and anything above unity would lift what the limiter let through. A file that
  says more still loads, and compiles at 0 dB; the next save writes 0.
- **A rig with a guitar channel has the guitar's tuner** (#58): GxTuner on
  a track of its own, `tuner`, whose input is the top of the frontend, fed
  by the patchbay from the guitar's port dry, before the amp, and with no
  output. Always on; the compiler's as the limiter is (`TUNER_TRACK`).
- **A mono input feeds both halves of its channel** from one engine channel.
  Today the patchbay duplicates the physical port into two engine channels to
  do the same; doing it inside Sushi spends one input instead of two.
- **A channel's pan and mute are its sends' (#141)**, never its strip's:
  Sushi applies a track's gain, pan and mute after its plugins, so after the
  send, where they would change the stem and not the mix. `pan:` (-100 hard
  left to 100 hard right, a whole percent) splits the send in two, `<channel>_send` carrying the
  left side and `<channel>_send_r` the right, each one channel wide, their
  gains the channel's level on Sushi's own pan law (`side_gains`). A channel
  at the centre keeps its one send, so a file without `pan:` compiles as
  before. On a stereo input it is a balance, not a pan: each side keeps its
  own half. `mute: true` bypasses the channel's sends, which keeps their
  gain, so the level comes back on unmute.
- **A mono plugin's output is put back on both halves.** Sushi runs a plugin
  with one output on channel 0 alone and clears channel 1 after it, so every
  guitar chain, which starts with a mono compressor, came out of the left
  monitor only (2026-11-02). After each such plugin the compiler inserts
  `<plugin>_to_stereo`, Sushi's own `mono_summing`: see `stereo.py`, and
  `plugin-ports.txt` for where the compiler reads which plugins are mono.

## The ceiling

Sushi 1.3.0's JACK frontend has 8 input and 8 output channels
(`MAX_FRONTEND_CHANNELS`). Inputs are one per mono channel and two per stereo,
and the guitar's tuner takes as many as the guitar channel (#58);
outputs are two for the master and two per channel. So three channels is the
most a rig can have, however its inputs are made up, and a rig over either
limit is refused with the arithmetic rather than left to Sushi's "Failed to
load tracks".

A rig with recording groups (#400) has no stem per channel, so its outputs
are two for the master and two per group, at most three groups, whatever its
channels. Its channels are held by the inputs, and by Sushi's 32 tracks
(`MAX_TRACKS`): a synth channel takes no input, so a rig of them would
otherwise be held by nothing, and Sushi 1.3.0 fails to load 33. A rig's
tracks are its channels, the tuner's where it has one, each group's and the
master's, and one that needs more is refused with that sum. See "Recording
groups".

## Recording groups

A rig may say how it records, `recording: {groups: [a, b, c]}`, and put each
channel in one group, `group: a`, or in none. Then no channel has an output of
its own. Each group is a track of the compiler's, `group_<name>`: its return,
which its channels' sends reach in place of the master's, then its send, at
unity, into the master's return; its own output is its stem, the first group
on out 2-3, the next on 4-5 and 6-7. A channel in no group sends to the
master's return as before and is heard only there. What a group records is
what the master hears of its channels, at their level, pan and mute.

The group tracks come after every channel and the tuner and before the
master: Sushi renders tracks in config order on one core, and a send to a
return whose track has already run lands one chunk (64 samples) late, so
any other place puts a group, or the whole mix, a chunk behind. A group no
channel is in keeps its track, so a rig's outputs are the same whichever
channels are in which group; it is silent, and a take does not record it.
A rig without `recording:` compiles exactly as before, a stem per channel.
The tuner (#58) is never in a group: it reaches no output.

A channel's name becomes its track's, its stem's file name in a take, and its
send's prefix, so it follows the rule takes and configs already use
(`save.NAME_PATTERN`). `master`, `master_return`, `master_limiter`, `tuner`,
`guitar_tuner`, `<channel>_send` and `<channel>_send_r` belong to the compiler, and in a rig with recording
groups so do `group_<name>`, `group_<name>_return` and `group_<name>_send`; a name that would collide with one is
refused by name. A group's name follows the same rule itself, and its
longest name, `group_<name>_return`, must still fit it: at most 51
characters.
"""

from __future__ import annotations

import copy
import decimal
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Collection

from . import stereo
from .amp import AMP_CHANNEL_NAME_MAX, ENGINE_PREFIX as AMP_ENGINE_PREFIX
from .emit import PARAMETER_DECIMALS
from .save import NAME_PATTERN

# The most characters `NAME_PATTERN` takes: a first and up to 63 more.
_NAME_MAX = 64
from .spec import PluginSpec, RigSpec, TrackSpec, looks_like_rig_file  # noqa: F401 (re-exported)

KIND = "rig"
SCHEMA_VERSION = 1

# Sushi 1.3.0, src/audio_frontends/jack_frontend.h. The same in each direction.
MAX_FRONTEND_CHANNELS = 8

WIDTHS = {"mono": 1, "stereo": 2}

MASTER = "master"
RETURN = "master_return"
SEND_SUFFIX = "_send"
# A panned channel's second send, its right side (#141): `<channel>_send_r`.
RIGHT_SEND_SUFFIX = "_send_r"
# Where the compiled config carries the MIDI bindings Sushi cannot hold (bypass,
# a note on a mute, Program Change rig switching), for the agent to serve.
AGENT_BINDINGS = "_midi_agent"
# The controller a rig's map was compiled for, kept in the compiled config's
# `_meta` (#192's review): what the listener plans from, so a rig file edited
# while it runs (a pedal assigned for the next restart) cannot change which
# pedal the running rig needs, or which port its bindings are read from.
MIDI_CONTROLLER = "midi_controller"
# The rig file's lines on a switch with a job (#266), kept in the compiled
# config's `_meta` as the warnings `up` says (`ignored_warnings`): a job
# always wins, so those lines are not compiled. Only where there are some.
MIDI_IGNORED = "midi_ignored"
# The rig file's values, and its pedals' ranges, a profile's limit holds
# (#178, limits.py), kept in `_meta` as warnings `up` says
# (`compile_warnings`): the rig plays at the limit, and says so. Only where
# there are some.
LIMITED = "limited"
# The MIDI instruments a rig's synth channels play from (#286), kept in the
# compiled config's `_meta` as `{device: Sushi's MIDI input}`: what the
# listener links each one's port to (`midi_listener.plan_for`), and says
# missing, as it does a pedal.
MIDI_INSTRUMENTS = "midi_instruments"
# Set in a running config by the agent (#210's review) when a live change to
# Sushi's CC mappings failed and Sushi's list could not be shown to be the
# config's again: why, as text. Never compiled; `diff` restarts on it.
MIDI_UNCONFIRMED = "_midi_unconfirmed"
# Where the compiled config records each track's machine roles, for `diff`.
WIRING = "_wiring"
# Where the compiled config carries the rig file's `visualiser:` (#229), for
# the page: Sushi ignores an underscored key, and a switch needs no restart
# for it (`diff`), since the agent reads it from the running config.
VISUALISER = "_visualiser"
SEND_UID = "sushi.testing.send"
RETURN_UID = "sushi.testing.return"
MASTER_BUS = 0

# The master's limiter (#137, option 2): last on the master, the compiler's.
# mda/Limiter, the manifest's one limiter: stereo (plugin-ports.txt), no
# latency, and transparent below its threshold, bit for bit (its gain is held
# at exactly 1.0 there and its output trim is exactly 1 at Output 0.5). Its
# own defaults are not transparent (Thresh 0.6 is about -16 dBFS, Output 0.6
# is +2 dB), so every setting is stated and the compiler's always win over a
# capture (`merged_state`). From mdaLimiter.cpp, hard knee: the threshold is
# 10^(2*Thresh - 2), so 0.975 is -1 dBFS; the trim 10^(2*Output - 1); the
# attack step 10^(-2*Attack), 0.15 its default. Rendered in Sushi 1.3.0
# (2026-11-17, tests/test_limiter_sushi.py): +12 dBFS of sweep or sine comes
# out at about -0.9 dBFS; +20 dBFS of noise at between -0.4 and +4.7 dBFS,
# depending on how it arrived (its overshoot is chaotic there); +26 dBFS at
# about +12; at +40 dBFS it can come out louder than it went in. It watches
# the sum of the two sides, so a signal in opposite phase passes; an infinity
# leaves its gain NaN, and the master silent, until the rig restarts. (The
# spike's lv2apply figures, +2.6 dBFS at +20 in, are not what Sushi gives.)
# A soft safety net, as chosen; x42's dpl is
# the upgrade if this is not enough (its look-ahead would change every
# reference's delay).
LIMITER = "master_limiter"
LIMITER_URI = "http://drobilla.net/plugins/mda/Limiter"
LIMITER_CEILING_DBFS = -1.0
LIMITER_SETTINGS: dict[str, Any] = {
    "bypassed": False,
    "parameters": {"Thresh": 0.975, "Output": 0.5, "Release": 0.5, "Attack": 0.15, "Knee": 0.0},
}

# The guitar's tuner (#58): GxTuner, the compiler's, on a track of its own
# (`TUNER_TRACK`) in every rig with a channel on the guitar's role. Never in a
# rig file, never saved into one, never bypassed, moved, removed or retuned
# through the agent, as the limiter is not; the page reads its `FREQ` output
# all the time (tuner.py, GET /tuner).
#
# Its own track, not first on the guitar channel's chain, because the amp is
# not in Sushi: `amp.amp_patchbay` puts Carla's NAM between the guitar's port
# and the guitar channel's Sushi input, so a plugin anywhere on that channel
# hears the amp. The tuner track's input is fed straight from the guitar's
# port by the patchbay generated from the rig (its `source` is the guitar's
# role), and `amp_patchbay` leaves that link alone (`dry_inputs`), as it
# always left fmit's tap: so the tuner hears the dry string, before the amp
# and every effect, with or without an amp. The track has no output: nothing
# of it reaches the mix, a stem or a take. Its input is the top of Sushi's
# frontend (`tuner_inputs`), so it never moves a channel's input, and the
# link into it is the same in every rig.
#
# GxTuner is mono (one in, one out). On a mono guitar channel its track is
# one channel wide; on a stereo one, two (left into GxTuner, which reads its
# first channel alone): the tuner takes as many inputs as the guitar does,
# paired as the guitar channel's are, so the patchbay wires it from the same
# ports with the same rule. `MIDI_ON` is pinned at 0: GxTuner writes MIDI
# notes from its atom port while it is 1, which nothing here wants, and
# Sushi copies each written event into 4 bytes (tool/spikes/tuner/README.md).
TUNER_TRACK = "tuner"
TUNER = "guitar_tuner"
TUNER_URI = "http://guitarix.sourceforge.net/plugins/gxtuner#tuner"
# The output parameter the page reads, in hertz, 0 when it hears no note.
TUNER_FREQ = "FREQ"
TUNER_SETTINGS: dict[str, Any] = {"bypassed": False, "parameters": {"MIDI_ON": 0.0}}

# The master volume's top (#137): unity. Sushi 1.3.0 applies a track's gain
# after its plugins (`Track::process_audio`: `_process_plugins`, then
# `_apply_pan_and_gain`), so the master's gain is after the limiter, and a
# master at +6 dB would put its ceiling at +5 dBFS.
MASTER_LEVEL_MAX = 0.0

# A pedal on a channel's volume (#191) sweeps from this far below the channel's
# level to the level, and the agent silences it at the heel. The send's gain is
# linear in dB from -120, so a sweep from -120 put half the travel at -60 dB
# and left only its last third audible; from 40 dB down, half is about -20 dB
# and three quarters about -10.
VOLUME_FLOOR_DB = 40.0

_KEYS = ("kind", "schema_version", "name", "description", "meta", "host", "amp",
         "channels", "master", "midi", "visualiser", "recording")
# What `meta` once held and the format no longer has. A rig's version number
# (`meta.version`, MAJOR with the chain and MINOR with the values) was a rule
# nothing enforced: every rig said 1.0 and no save ever changed it. Dropped
# (#143, 2026-11-26): a rig is named, and the setlist is what makes rigs
# usable. A file that still says one loads, and the key is ignored without a
# word: it was never read, so ignoring it changes nothing anyone relied on,
# and a note would be said at every compile of every rig made from such a
# file until its next save. It is kept out of the compiled `_meta`
# (`parse_rig`), and a save writes the file without it (`fold_state`).
# Not `schema_version`, which is the format's own and is checked.
RETIRED_META = ("version",)
_MIDI_KEYS = ("controller", "port", "programs", "controls")
_CONTROL_KEYS = ("control", "blend", "parameter", "mute", "bypass", "volume", "range", "fades")
_BINDINGS = ("blend", "parameter", "mute", "bypass", "volume")
# What a typed control (`machine.KINDS`, #191) may be bound to in a rig's map:
# a footswitch turns something on or off, an expression pedal sweeps. A
# control with a job (`machine.JOBS`: C's next, D's mute-all, #224) takes
# nothing: its job wins on every rig (#266), and a rig file's line on it is
# not compiled (`ignored_controls`). An untyped control takes what its
# message can: a cc anything, a note what a press can do.
TAKES = {"switch": ("bypass", "mute"), "expression": ("volume", "parameter", "blend")}
UNTYPED_TAKES = {"cc": _BINDINGS, "note": ("bypass", "mute")}
# Each binding's target, as the rig file writes it: for a page that assigns
# them (#192), and in the parser's refusals.
TARGET_SHAPES = {
    "blend": "a list of two channel names",
    "parameter": "channel/plugin/parameter (the parameter as Sushi names it, a slash and all)",
    "mute": "a channel name",
    "bypass": "channel/plugin",
    "volume": "a channel name, not the master",
}
_CHANNEL_KEYS = ("name", "input", "width", "strip", "chain", "level", "pan", "mute", "device", "midi_channels",
                 "group", "amp")
# A synth channel (#286): `input: midi` and the `device`, an instrument of
# the machine file (`machine.INSTRUMENT`), it plays from; optionally the MIDI
# channels it hears (`midi_channels`, 0 to 15 as the machine file counts
# them), which is how a pickup in mono mode is split by string. It has no
# audio input, so no `width` of its own: its chain is stereo, as every
# channel's is. Its chain starts with a synth, with only MIDI effects before
# it (`synth_problems`).
MIDI_INPUT = "midi"
# Sushi 1.3.0's internal MIDI effects and synths, by uid
# (src/plugins/transposer_plugin.cpp:29, arpeggiator_plugin.cpp:27,
# brickworks/simple_synth_plugin.cpp:33, sample_player_plugin.cpp:32). An LV2
# plugin's part is read off plugin-ports.txt: a synth has no audio input and
# an output, a MIDI effect neither.
INTERNAL_MIDI_EFFECTS = ("sushi.testing.transposer", "sushi.testing.arpeggiator")
INTERNAL_SYNTHS = ("sushi.brickworks.simple_synth", "sushi.testing.sampleplayer")
# How a rig records (#400): its recording groups, by name, in output order.
_RECORDING_KEYS = ("groups",)
# A rig's look on the laptop's visualiser (#229): `palette`, colours by name,
# and `looks`, its favourite looks by name, each a list. The names are the
# page's own (ui/static/rig.js: `EQ_COLOURS`, the octave colours its
# equaliser looks draw in, and `VISUALISER_LOOKS`), held to them by
# test_rigfile_visualiser.py, so a file can say nothing the page cannot draw.
_VISUALISER_KEYS = ("palette", "looks")
VISUALISER_COLOURS = ("deep red", "red", "orange", "yellow", "green", "cyan", "blue", "violet")
VISUALISER_LOOKS = ("Embers", "Tide", "Bloom", "Tunnel", "Shutter", "Smoke", "Mirror", "Storm", "Eclipse",
                    "Bars", "Curve", "Aurora", "Mono bars")
_MASTER_KEYS = ("output", "chain", "level")
_PLUGIN_KEYS = ("name", "uri", "path", "uid", "type")
# A component's settings, as `emit` writes them into `initial_state`.
_SETTING_KEYS = ("bypassed", "program", "parameters", "properties")


class RigFileError(ValueError):
    """A rig file that cannot be used. Carries every problem, not the first."""

    def __init__(self, problems: list[str]):
        self.problems = problems
        super().__init__("\n".join(problems))


@dataclass(frozen=True)
class Channel:
    name: str
    input: str
    width: str
    chain: tuple[PluginSpec, ...] = ()
    # The channel's level in the mix, in dB: what the monitors hear of it,
    # with the stem untouched. It is the send's gain (#18): a strip would act
    # after the send and change the stem, so the strip stays at unity and the
    # level lives here. 0 is unity; the send allows -120 to +24.
    level: float = 0.0
    # Its place left to right in the mix (#141), -1 to 1 as Sushi's pan law
    # takes it, 0 the centre; the file and the agent say it in percent
    # (`PAN_PERCENT`): the sends' (`side_gains`), so the stem is as played. A stereo input's is a
    # balance: each side keeps its own half.
    pan: float = 0.0
    # Out of the mix, its stem still recorded (#141, as #210's pedal mutes
    # it): its sends bypassed, their gain kept.
    mute: bool = False
    # A synth channel's (#286, `input: midi`): the machine file's instrument it
    # plays from, and the MIDI channels it hears, () for all of them.
    device: str | None = None
    midi_channels: tuple[int, ...] = ()
    # The recording group it is recorded in (#400), one of the rig's
    # `recording.groups`, or None: heard through the master only. Only in a
    # rig with `recording:`.
    group: str | None = None
    # Its own amp (#128, ADR-0003): `{plugin?, model, parameters?}` as
    # written, a NAM in a Carla of its own in front of this channel alone
    # (`amp.channel_amp`). None: the channel is dry, or hears the rig-level
    # amp when the rig has one and the channel is on the guitar's role. A rig
    # has channel amps or a rig-level amp, never both (`check_rig`).
    amp: dict[str, Any] | None = None
    # `amp: none` (Sonny, 24 Dec): no amp on this channel in either form.
    # Behind the shared amp, the channel takes its socket dry while the rest
    # stay behind the NAM (`amp.DRY_KEY`); with an amp per channel, or no amp
    # at all, it is what a channel without `amp:` already is.
    no_amp: bool = False

    @property
    def is_midi(self) -> bool:
        """A synth channel (#286): it plays from a MIDI instrument, not a role."""
        return self.input == MIDI_INPUT

    @property
    def inputs_used(self) -> int:
        """Sushi's audio inputs it takes: none for a synth channel."""
        return 0 if self.is_midi else WIDTHS[self.width]


@dataclass(frozen=True)
class Master:
    output: str
    chain: tuple[PluginSpec, ...] = ()
    # The master's level, in dB: the master track's own gain, the master
    # volume of the web UI (2026-11-06). Unlike a channel's strip, which
    # would change that channel's stem and not the mix, the master's acts
    # after the mix: on what the monitors hear and on a take's master.wav
    # (transport.py: "what reached the monitors"), never on a channel's
    # stem. On the -120 to +24 dB range a track's gain has, as a send's does
    # (`LEVEL_RANGE`; `UNITY_STRIP` relies on the same). 0 is unity, and
    # unity is written nowhere. As the file says it: a file written before
    # the cap (#137) may say more than `MASTER_LEVEL_MAX`, and still loads;
    # the compiler caps it (`master_level`), and a save writes the cap.
    level: float = 0.0


@dataclass(frozen=True)
class MidiControl:
    """One binding in a rig's MIDI map (#34): a named control on the machine's
    controller, and what it does. `binding` is one of `_BINDINGS`; `target` is
    the channel pair for a blend, `channel/plugin/parameter` for a parameter,
    a channel for mute, `channel/plugin` for bypass. `range` is the normalised
    span a sweep covers, (0, 1) unless the file narrows it. `fades` is a
    blend's cuffs (#222), `((channel, (from, to)), ...)` in the order the
    file writes them, each channel's span of the pedal's travel in whole
    percent; a channel not in it fades over the whole travel (`fade_of`)."""

    control: str
    binding: str
    target: Any
    range: tuple[float, float] = (0.0, 1.0)
    fades: tuple[tuple[str, tuple[int, int]], ...] = ()

    def fade_of(self, channel: str) -> tuple[int, int]:
        """A blended `channel`'s span of the travel, in percent: its cuffs,
        or the whole travel (`midi_listener.BLEND_FADE`) without them."""
        from .midi_listener import BLEND_FADE

        return dict(self.fades).get(channel, BLEND_FADE)


@dataclass(frozen=True)
class MidiMap:
    """The rig's MIDI map: which controller it is written for, Sushi's MIDI
    input it arrives on, whether Program Changes switch rigs (the agent's
    job, #93), and the controls."""

    controller: str
    controls: tuple[MidiControl, ...] = ()
    port: int = 0
    programs: str | None = None


@dataclass(frozen=True)
class Rig:
    name: str
    channels: tuple[Channel, ...]
    master: Master
    description: str = ""
    host: dict[str, Any] | None = None
    # Each processor's settings by name — a channel's strip under the channel's
    # own name, as Sushi keys a track's parameters — in `initial_state` form.
    settings: dict[str, dict[str, Any]] = field(default_factory=dict)
    # The amp as `amp.read_amp` reads it from a config's `_amp`; and whatever
    # provenance a config's `_meta` carried beyond its name and description.
    amp: dict[str, Any] | None = None
    meta: dict[str, Any] = field(default_factory=dict)
    midi: MidiMap | None = None
    # The file's `visualiser:` (#229) as written, `{"palette"?, "looks"?}`,
    # or None: the page's to draw, nothing of the sound's.
    visualiser: dict[str, Any] | None = None
    # How the rig records (#400): None, as every rig before it, is a stem per
    # channel; a `Recording` is recording groups and no stem per channel.
    recording: "Recording | None" = None


@dataclass(frozen=True)
class Recording:
    """A rig's recording groups (#400): their names, in output order, the
    first on out 2-3. See "Recording groups" in the module docstring."""

    groups: tuple[str, ...]


# --------------------------------------------------------------------------- #
# Reading
# --------------------------------------------------------------------------- #

def is_rig_file(raw: Any) -> bool:
    """Whether a parsed YAML document is one of these rather than a v1 rig.yaml."""
    return isinstance(raw, dict) and raw.get("kind") == KIND


def load_rig(path: Path) -> Rig:
    import yaml

    raw = yaml.safe_load(Path(path).read_text())
    return parse_rig(raw)


# The header a rig file written from nothing carries when it came from a v1 config.
_HEADER = (
    "# Converted from {source} by `sushi-rig convert`, and checked to compile\n"
    "# back to every plugin and setting it held. Edit this file, not that one.\n\n"
)


# The comment a load leaves above a channel's chain (#208): its first line
# starts so, and any more are its continuation ("#   ..."). Replaced by the
# next load, never stacked. A channel preset's line (#127, before #208) is
# recognised too, so a load replaces that as well.
PROVENANCE = "# Chain copied from "
_PROVENANCE_OLD = ("# From channel preset ",)
_PROVENANCE_MORE = "#   "


def _is_provenance(row: str) -> bool:
    row = row.lstrip()
    return row.startswith(PROVENANCE) or row.startswith(_PROVENANCE_OLD)


def provenance_line(rig: str, channel: str, file: str, when: str) -> str:
    """What the provenance comment says, for a channel whose chain and level
    were copied from channel `channel` of rig `rig` (in `file`) on `when`."""
    return f"{PROVENANCE[2:]}{rig} / {channel} ({file}), {when}. Editing that rig later changes nothing here."


def _comment_lines(said: str, column: int) -> list[str]:
    """`said` as comment lines at `column`, folded inside the 100 columns
    the rig files are written to (yamlmerge.FRESH_WIDTH), so a long name
    never widens the layout an update measures."""
    import textwrap

    room = max(40, 100 - column - len(_PROVENANCE_MORE))
    parts = textwrap.wrap(said, room, break_long_words=False, break_on_hyphens=False)
    return [" " * column + ("# " if i == 0 else _PROVENANCE_MORE) + part + "\n" for i, part in enumerate(parts)]


def _chain_key(text: str, channel: str) -> tuple[int, int, int] | None:
    """`(channel line, chain line, chain column)` of block-style channel
    `channel`'s `chain:` key in rig file `text` (0-based), or None."""
    from ruamel.yaml import YAML

    doc = YAML().load(text)
    entry = next((c for c in (doc.get("channels") or []) if isinstance(c, dict) and c.get("name") == channel), None)
    if entry is None or "chain" not in entry or entry.fa.flow_style():
        return None
    line, column = entry.lc.key("chain")
    return entry.lc.line, line, column


def comments_above_chain(text: str, channel: str) -> list[str]:
    """The comment lines directly above channel `channel`'s `chain:` key, as
    written (no blank line between), less a provenance comment, which
    `with_provenance` writes afresh: what a chain replaced whole keeps
    (`write_rig`'s `replace_chains`)."""
    found = _chain_key(text, channel)
    if found is None:
        return []
    start, line, _ = found
    rows = text.splitlines(keepends=True)
    above: list[str] = []
    i = line - 1
    while i > start and rows[i].lstrip().startswith("#"):
        above.insert(0, rows[i])
        i -= 1
    kept, skipping = [], False
    for row in above:
        if _is_provenance(row):
            skipping = True
            continue
        if skipping and row.lstrip().startswith(_PROVENANCE_MORE):
            continue
        skipping = False
        kept.append(row)
    return kept


def put_above_chain(text: str, channel: str, rows: list[str]) -> str:
    """`text` with comment `rows` (as written, each ending in a newline) put
    back directly above channel `channel`'s `chain:`, where a replace took
    them out, unless they are there already; `RigFileError` when the result
    would not read back the same or update the same, so a comment is never
    lost or moved without a word."""
    import yaml

    from . import yamlmerge

    if not rows:
        return text
    found = _chain_key(text, channel)
    if found is None:
        raise RigFileError([f"channel {channel!r}: the comments above its chain could not be kept"])
    _, line, _ = found
    lines = text.splitlines(keepends=True)
    if lines[max(0, line - len(rows)):line] == rows:
        return text
    candidate = "".join(lines[:line] + rows + lines[line:])
    data = yaml.safe_load(text)
    if yaml.safe_load(candidate) != data or yamlmerge.merged(candidate, data) != candidate:
        raise RigFileError([f"channel {channel!r}: the comments above its chain could not be kept in place"])
    return candidate


def with_provenance(text: str, lines: dict[str, str]) -> tuple[str, list[str]]:
    """`text` (a rig file) with a comment directly above each named channel's
    `chain:` key, `lines` being `{channel: what it says}`
    (`provenance_line`), and any earlier provenance comment of that
    channel's taken out, so a channel loaded twice says only where its chain
    now comes from. Comments only: the document reads back the same, which
    is checked, as is that the file can still be updated in place
    (`yamlmerge.merged` gives it back unchanged). `(text, problems)`: a
    channel that cannot carry the line (a flow-style channel, no chain key, a
    check that fails) is left as it was and said in `problems`, never
    written wrongly."""
    import yaml
    from ruamel.yaml import YAML

    from . import yamlmerge

    problems: list[str] = []
    for channel, said in lines.items():
        try:
            doc = YAML().load(text)
            entry = next((c for c in doc.get("channels") or [] if isinstance(c, dict) and c.get("name") == channel),
                         None)
            if entry is None or "chain" not in entry or entry.fa.flow_style():
                problems.append(f"{channel}: the provenance line was not written (its chain is not a key of a "
                                "block-style channel)")
                continue
            start = entry.lc.line
            line, column = entry.lc.key("chain")
            rows = text.splitlines(keepends=True)
            gone: set[int] = set()
            for i in range(start, line):
                if _is_provenance(rows[i]):
                    gone.add(i)
                    j = i + 1
                    while j < line and rows[j].lstrip().startswith(_PROVENANCE_MORE):
                        gone.add(j)
                        j += 1
            kept = [r for i, r in enumerate(rows) if i not in gone]
            line -= len(gone)
            candidate = "".join(kept[:line] + _comment_lines(said, column) + kept[line:])
            data = yaml.safe_load(text)
            if yaml.safe_load(candidate) != data or yamlmerge.merged(candidate, data) != candidate:
                raise ValueError("the file with it would not read back or update the same")
            text = candidate
        except Exception as exc:  # noqa: BLE001 -- said, and the line is left out, never written wrongly
            problems.append(f"{channel}: the provenance line was not written ({type(exc).__name__}: {exc})")
    return text, problems


def write_rig(path: Path, rig: dict, *, source: str | None = None, header: str | None = None,
              replace_chains: tuple[str, ...] = (), provenance: dict[str, str] | None = None) -> list[str]:
    """Write `rig` (the dict `parse_rig` reads) to `path`, keeping what a person wrote.

    A file already there is updated in place to hold `rig` — changed values set,
    new keys added, absent keys removed, chain entries matched by name — and
    written back with its comments, blank lines, key order and layout intact,
    so an unchanged rig is an unchanged file (yamlmerge.py has the rules, and
    what it will not do). A chain entry written in flow style
    (`- {name: x, uri: y}`, as guitar_vocal's are) stays so until it gains
    settings (`parameters`, say, on a save) or outgrows its line, and is
    then written in block style, one setting a line, so that each write
    leaves a file the next can update (#163). A file not there is written
    from nothing, in block style with keys in `rig`'s order, under the
    header saying where it came
    from if `source` is given, or under `header` (comment lines, as written)
    for a rig made some other way: the web UI's new rig says there what made
    it and where each channel's chain came from, so the file explains itself.

    Nothing is written, and `RigFileError` is raised, when `rig` is not one
    `parse_rig` accepts, when the file there is not YAML or not a mapping or
    holds a comment or a layout that cannot be kept, or when the text would not
    read back as `rig` (yamlmerge checks that). The file is replaced whole or
    not at all, with its permissions.

    `replace_chains` names channels whose chain `rig` replaces whole (a
    channel of another rig loaded onto it, #208): their old chain is taken out
    first, with the comments inside it (those written directly above its
    `chain:` key are the channel's, and are put back where they were:
    `comments_above_chain`), and the new one written as a new key, so its
    entries are laid out as new entries are (block style, one
    setting a line) rather than matched to the old ones by name or URI and
    folded into their layout. Every other line of the file is kept as an
    update keeps it.

    `provenance` is `{channel: comment}`: the line naming the rig's channel
    a channel's chain was copied from (#208, `with_provenance`), put above
    its `chain:`. What could not be put there is returned, as problems to
    say; the rig is written either way."""
    import os
    import shutil

    from . import yamlmerge

    path = Path(path)
    parse_rig(copy.deepcopy(rig))  # refuse what load_rig would refuse
    existing = path.read_text() if path.exists() else ""
    try:
        if existing.strip():
            above = {}
            if replace_chains:
                # The comments written directly above a chain's key are the
                # channel's, not the chain's, and are kept (review of #162).
                above = {name: comments_above_chain(existing, name) for name in replace_chains}
                first = copy.deepcopy(rig)
                for channel in first.get("channels") or []:
                    if isinstance(channel, dict) and channel.get("name") in replace_chains:
                        channel.pop("chain", None)
                existing = yamlmerge.merged(existing, first)
            text = yamlmerge.merged(existing, rig)
            for name, rows in above.items():
                text = put_above_chain(text, name, rows)
        else:
            text = yamlmerge.fresh(rig, _HEADER.format(source=source) if source else header or "")
    except yamlmerge.MergeError as exc:
        raise RigFileError([f"{path}: {exc}"]) from exc
    problems: list[str] = []
    if provenance:
        text, problems = with_provenance(text, provenance)
    path.parent.mkdir(parents=True, exist_ok=True)
    scratch = path.with_name(path.name + ".tmp")
    try:
        scratch.write_text(text)
        if path.exists():
            shutil.copymode(path, scratch)  # the file keeps its permissions
        os.replace(scratch, path)
    except BaseException:
        scratch.unlink(missing_ok=True)
        raise
    return problems


def load_any(path: Path) -> "Rig | RigSpec":
    """Either kind of rig file, decided in one place: a `Rig` for one of these,
    a `RigSpec` for a rig.yaml of tracks. Raises `RigFileError` (a ValueError)
    for a rig file with problems, and yaml's own error for a file that is not
    YAML at all."""
    import yaml

    raw = yaml.safe_load(Path(path).read_text()) or {}
    if looks_like_rig_file(raw):
        return parse_rig(raw)
    return RigSpec.from_dict(raw, path)


def spec_of(path: Path, *, routing_only: bool = False) -> RigSpec:
    """The tracks either kind of rig file runs as: compiled from channels and a
    master, or read as written. For the tools that read the spec rather than
    write a config -- the patchbay, SAVE's source check and the probes.
    Anything that writes a config goes through `emit_rig` instead, because the
    sends need state this does not carry.

    `routing_only` is for a caller that reads tracks, roles and names and
    never puts the chains in front of Sushi (the patchbay, SAVE's source
    check): it compiles without the copies to stereo, so it needs no
    `plugin-ports.txt` and refuses no plugin for missing from it. The probes
    build tracks Sushi loads from these chains, so they take the default."""
    rig = load_any(path)
    return compile_rig(rig, routing_only=routing_only)[0] if isinstance(rig, Rig) else rig


def _unknown(where: str, entry: dict, known: tuple[str, ...]) -> list[str]:
    # Refused rather than ignored: a misspelt `widht: stereo` silently giving a
    # mono channel is the kind of near miss that is heard, not read.
    return [
        f"{where}: unknown key {key!r} (expected one of {', '.join(known)})"
        for key in entry if key not in known
    ]


def _is_width(value: Any) -> bool:
    """Whether `value` names a width. Not `value in WIDTHS` alone: a list or a
    mapping in a rig file is unhashable, and the membership test would raise
    where every other bad value is reported by name."""
    return isinstance(value, str) and value in WIDTHS


def _settings(at: str, entry: dict, problems: list[str]) -> dict[str, Any]:
    """A component's settings, each checked for the shape `emit` writes."""
    found: dict[str, Any] = {}
    for key in _SETTING_KEYS:
        if key not in entry:
            continue
        value = entry[key]
        ok = {
            "bypassed": isinstance(value, bool),
            "program": type(value) is int,
            "parameters": isinstance(value, dict) and all(
                isinstance(k, str) and type(v) in (int, float) for k, v in value.items()
            ),
            "properties": isinstance(value, dict) and all(
                isinstance(k, str) and isinstance(v, str) for k, v in value.items()
            ),
        }[key]
        if ok:
            found[key] = value
        else:
            problems.append(f"{at}: {key} {value!r} is not a {_SETTING_SHAPES[key]}")
    return found


_SETTING_SHAPES = {
    "bypassed": "true or false",
    "program": "program number",
    "parameters": "mapping of parameter names to numbers",
    "properties": "mapping of property names to strings",
}


# A track's gain, pan and mute at unity, normalised as Sushi stores them: 0 dB
# on its -120..24 dB range, pan centred on -1..1, unmuted.
# The send's gain parameter, from Sushi 1.3.0's send_plugin.cpp: dB, -120 to
# +24, default 0, stored normalised. These two are its unit conversion.
LEVEL_RANGE = (-120.0, 24.0)


def level_to_gain(level_db: float) -> float:
    """A level in dB as the send's normalised `gain`: 0 dB is 120/144."""
    low, high = LEVEL_RANGE
    return (float(level_db) - low) / (high - low)


def gain_to_level(gain: float) -> float:
    """The send's normalised `gain` as a level in dB, to a thousandth, which
    is below anything audible and above a float32 capture's noise. Clamped
    to the send's range, as Sushi clamps what it is sent, so a capture that
    reads 1.05 is +24 dB and not a refusal at save; and never -0.0, which
    YAML would write as `-0.0`."""
    low, high = LEVEL_RANGE
    gain = min(1.0, max(0.0, float(gain)))
    return round(low + gain * (high - low), 3) + 0.0


# --------------------------------------------------------------------------- #
# A channel's pan (#141): two sends, one a side
# --------------------------------------------------------------------------- #
#
# A send has no pan (Sushi 1.3.0's send_plugin.cpp: gain, channel_count,
# start_channel, dest_channel), and a track's pan acts after its plugins, so
# after the send. A panned channel has two sends instead, each one channel
# wide: `<channel>_send` from channel 0 to the master's 0, `<channel>_send_r`
# from 1 to 1, each at its side's gain. Observed on Sushi 1.3.0 offline: L
# 0.5 and R 0.25 in, pan -0.5, came out 0.603135 and 0.125, Sushi's own law
# to the sample and with no delay; the channel's own output, its stem, was
# the same with one send or two.

PAN_RANGE = (-1.0, 1.0)
# What the owner writes and reads (2026-12-17): a pan in whole percent, -100
# hard left to 100 hard right, 0 the centre, in the rig file and from the
# agent; Sushi's -1 to 1 (`PAN_RANGE`) inside. A hundredth of Sushi's pan,
# the precision a save writes back, is one percent.
PAN_PERCENT = 100


def pan_percent_problem(value: Any) -> str | None:
    """Why `value` is not a pan as the file and the agent take it, a whole
    number from -100 (left) to 100 (right), or None. A fraction of 1 or less
    is what a pan was before it was a percentage (#141, before 2026-12-17),
    and is refused saying what to write rather than read as under 1 %.
    Pure."""
    low, high = -PAN_PERCENT, PAN_PERCENT
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return f"pan must be a whole number from {low} (left) to {high} (right), a percentage (got {value!r})"
    if not low <= value <= high:
        return f"pan {value:g} is outside {low} (left) to {high} (right), a percentage"
    if value != int(value):
        if abs(value) <= 1:
            return (f"pan {value:g} is a fraction, and a pan is a percentage now, -100 (left) to 100 "
                    f"(right): for this one write {_whole(value, PAN_PERCENT)}")
        return f"pan {value:g} must be a whole percentage: write {_whole(value)}"
    return None


def _whole(value: float, times: int = 1) -> int:
    """`value` times `times` to the nearest whole number, a half away from
    0 (2.5 is 3, -50.5 is -51), as written: Python's `round` takes a half to
    the even number, and a float's product can fall short of the half. Pure."""
    exact = decimal.Decimal(repr(float(value))) * times
    return int(exact.quantize(decimal.Decimal(1), rounding=decimal.ROUND_HALF_UP)) + 0


def pan_fraction(percent: Any) -> float:
    """A pan in percent (`pan_percent_problem` has passed it) as Sushi's pan
    law takes it, -1 to 1. Pure."""
    return int(percent) / PAN_PERCENT + 0.0


def pan_percent(pan: float) -> int:
    """Sushi's -1 to 1 as a whole percent, the way the file and the agent
    say a pan. Pure."""
    return int(round(float(pan) * PAN_PERCENT)) + 0


# Sushi 1.3.0's track.cpp, `calc_l_r_gain`: the pan law a track's own pan
# uses, so a pan here is the one Sushi would give. The centre is unity on
# both sides; hard over is +3 dB on that side (1.412537 is 10^(3/20)) and
# nothing on the other, which as a send's gain is the send's floor, -120 dB,
# not silence.
PAN_GAIN_3_DB = 1.412537
# The send's channel_count, start_channel and dest_channel: whole numbers 0
# to 16 (MAX_TRACK_CHANNELS), stored normalised (read back live: count 1 is
# 0.0625).
SEND_CHANNELS = 16
# The send's parameters that say which channels it carries: the compiler's,
# from the file's pan, never a capture's.
SEND_ROUTING = ("channel_count", "start_channel", "dest_channel")


def send_channel(n: int) -> float:
    """Channel `n` (or a count of `n`) as a send's normalised parameter."""
    return n / SEND_CHANNELS


def pan_sides(pan: float) -> tuple[float, float]:
    """The left and right gains, linear, that `pan` gives a channel at
    unity: Sushi's `calc_l_r_gain`. Pure."""
    pan = float(pan)
    if pan < 0.0:
        return 1.0 + pan - PAN_GAIN_3_DB * pan, 1.0 + pan
    return 1.0 - pan, 1.0 - pan + PAN_GAIN_3_DB * pan


def _db(linear: float) -> float:
    return 20.0 * math.log10(linear) if linear > 0.0 else -math.inf


def side_levels(level: float, pan: float) -> tuple[float, float]:
    """Each side's level in dB, a channel at `level` panned to `pan`: -inf
    for a side panned away. Pure."""
    left, right = pan_sides(pan)
    return float(level) + _db(left), float(level) + _db(right)


def side_gains(level: float, pan: float) -> tuple[float, float]:
    """The two sends' normalised gains for a channel at `level` dB panned to
    `pan`: the left send's, then the right's. A side below the send's floor,
    or panned away, is 0.0, the floor; one over the top is the top
    (`pan_problem` refuses a pan that needs it). Pure."""
    left, right = side_levels(level, pan)
    return db_to_gain(left), db_to_gain(right)


def db_to_gain(db: float) -> float:
    """A level in dB as the send's normalised gain, clamped to its range:
    at or below the floor (-inf included) 0.0, over the top 1.0. Pure."""
    low, high = LEVEL_RANGE
    return 0.0 if db <= low else min(1.0, (float(db) - low) / (high - low))


def pan_lift(pan: float) -> float:
    """How far above the channel's level, in dB, its louder side is at
    `pan`: 0 at the centre, +3.00 hard over. Pure."""
    return max(_db(side) for side in pan_sides(pan))


def pan_problem(level: float, pan: float) -> str | None:
    """Why `pan` cannot be had at `level`, None when it can. Pure.

    Over the top: its louder side would be over the send's top. At the
    bottom (#368's review): a pan short of hard over whose quieter side
    would be at the send's floor, -120 dB, where its gain is 0 and the two
    sends read back as panned away (`mix_of`), so the pan would be lost to
    the next level, undo and save: at pan 40, -120 dB read back as 100.
    The floor as the config holds it (#368's delta review): a side `emit`
    writes as gain 0 at its `PARAMETER_DECIMALS`, as -95.563 dB at pan -94
    did, a side 6e-5 dB over the floor, read back as -100."""
    low, top = LEVEL_RANGE
    if float(level) + pan_lift(pan) > top + 1e-9:
        return (f"panned {pan_percent(pan):g}, the louder side is {pan_lift(pan):.2f} dB above the level, so a "
                f"level of {level:g} dB would put it over the send's top of {top:g} dB: at that pan the level "
                f"is {top - pan_lift(pan):.2f} dB at most")
    drop = pan_drop(pan)
    if pan != 0.0 and drop is not None and _floored(level, pan):
        return (f"panned {pan_percent(pan):g}, the quieter side is {drop:.2f} dB below the level, so a level of "
                f"{level:g} dB would put it at the send's floor of {low:g} dB, where it reads as panned all the "
                f"way: at that pan the level is {_lowest_level(pan):.3f} dB at least")
    return None


def _floored(level: float, pan: float) -> bool:
    """Whether a side of a channel at `level` panned to `pan` is written to
    the config as gain 0, the send's floor (`emit`'s decimals). Pure."""
    return min(round(gain, PARAMETER_DECIMALS) for gain in side_gains(level, pan)) <= 0.0


def _lowest_level(pan: float) -> float:
    """The lowest level, to the thousandth a file holds, at which neither
    side at `pan` (short of hard over) is floored. Pure."""
    level = math.ceil((LEVEL_RANGE[0] + pan_drop(pan)) * 1000) / 1000
    while _floored(level, pan):
        level = round(level + 0.001, 3)
    return level


def pan_drop(pan: float) -> float | None:
    """How far below the channel's level, in dB, its quieter side is at
    `pan`: 0 at the centre (both sides at the floor read back as the
    centre, so that is no problem), None hard over, where that side is
    panned away and is meant to be at the floor. Pure."""
    quiet = min(pan_sides(pan))
    return None if quiet <= 0.0 else -_db(quiet) + 0.0


def mix_of(left_gain: float, right_gain: float) -> tuple[float, float]:
    """`(level, pan)` from a panned channel's two send gains, normalised:
    `side_gains` the other way about, the level to a thousandth of a dB and
    the pan to a hundredth, as SAVE writes them. A side at the floor is
    panned away, so hard over; both at it is the floor at the centre. Pure.

    A pan whose quieter side is below the floor, though not hard over, is
    read back as hard over: at a level that low the difference is not heard.
    """
    low, high = LEVEL_RANGE

    def db(gain: float) -> float:
        gain = min(1.0, max(0.0, float(gain)))
        return -math.inf if gain <= 0.0 else low + gain * (high - low)

    left, right = db(left_gain), db(right_gain)
    if left == right == -math.inf:
        return low + 0.0, 0.0
    lift = PAN_GAIN_3_DB - 1.0
    if left >= right:
        ratio = 0.0 if right == -math.inf else 10 ** ((left - right) / 20.0)
        pan = -1.0 if right == -math.inf else (1.0 - ratio) / (ratio + lift)
        level = left - _db(1.0 - lift * pan)
    else:
        ratio = 0.0 if left == -math.inf else 10 ** ((right - left) / 20.0)
        pan = 1.0 if left == -math.inf else (ratio - 1.0) / (ratio + lift)
        level = right - _db(1.0 + lift * pan)
    return round(max(low, min(high, level)), 3) + 0.0, round(max(-1.0, min(1.0, pan)), 2) + 0.0


def channel_sends(name: str, panned: bool) -> list[str]:
    """A channel's sends, the left's first: one, or two when it is panned."""
    return [name + SEND_SUFFIX] + ([name + RIGHT_SEND_SUFFIX] if panned else [])


# A strip at unity, as Sushi stores it: the gain is 0 dB on the same -120 to
# +24 range a send has, derived rather than written twice.
UNITY_STRIP = {"gain": level_to_gain(0.0), "pan": 0.5, "mute": 0.0}

# The master's pan, held at the centre (#137, PR #172's review): Sushi applies
# a track's pan with its gain, after its plugins, and its pan law lifts the side
# panned to by up to +3 dB (a +12 dBFS sine through the limiter came out at
# +2.0 dBFS on the left with the master's pan at 0.0, -1.0 at the centre). Every
# pan but the centre lifts one side above unity, so "a pan whose louder side is
# not above unity" and "the centre" are the same rule; the centre is the one
# stated. A rig file has no key for the master's pan, and the page no control.
MASTER_PAN = UNITY_STRIP["pan"]

# The master volume's top, normalised as the agent and Sushi hold the master
# track's gain (#137): 0 dB is 120/144.
MASTER_GAIN_MAX = level_to_gain(MASTER_LEVEL_MAX)
# How far over it a normalised value may be and still be the top: a float32's
# worth, what Sushi hands back of a value it was given (`ramp.SAME`).
MASTER_GAIN_SLACK = 1e-6


# Mute all (#224): the master track's own `mute`, which Sushi 1.3.0 applies
# after the track's plugins (`_strip_problems`), so after the master's return
# and limiter: on the master that is exactly what the monitors get, and
# nothing upstream of it. Each channel's stem is its own track's output,
# which the master's mute does not reach, so takes keep recording every
# channel; the take's `master.wav`, what reached the monitors, is silent
# while muted, as the monitors are. And it is a switch of its own, apart
# from a channel's mute (its send bypassed, #210), so a channel muted on its
# own stays muted after Unmute. A rig file has no say in it: the agent keeps
# it in the state file, `up --muted` starts with it (`muted_master`), and a
# live switch never touches it (`diff`).
MASTER_MUTE = "mute"


def muted_master(compiled: dict[str, Any]) -> dict[str, Any]:
    """`compiled` with the master track's mute on in its `initial_state`,
    for `up --muted` (#224): Sushi loads it with the config, so the master
    is silent from the first sample. A copy; `compiled` is not changed.
    Pure."""
    out = copy.deepcopy(compiled)
    state = out.setdefault("initial_state", [])
    entry = next((e for e in state if isinstance(e, dict) and e.get("processor") == MASTER), None)
    if entry is None:
        entry = {"processor": MASTER}
        state.append(entry)
    entry["parameters"] = {**(entry.get("parameters") or {}), MASTER_MUTE: 1.0}
    return out


def master_level(level: float) -> float:
    """The master's level as it is compiled and saved: `level`, but never
    above `MASTER_LEVEL_MAX`. Pure."""
    return min(float(level), MASTER_LEVEL_MAX)


def master_gain(gain: float) -> float:
    """A master gain, normalised, held to `MASTER_GAIN_MAX`. Pure."""
    return min(float(gain), MASTER_GAIN_MAX)


def master_gain_problem(value: Any) -> str | None:
    """Why `value`, a normalised gain for the master track, is refused: above
    the master volume's top, unity (#137); or None. The agent refuses it as it
    refuses any value outside a parameter's range (400), rather than clamping
    it: a fader asked for +3 dB that played 0 dB would say one thing and do
    another. Pure."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None  # the shape is the request's to refuse, not this
    if value > MASTER_GAIN_MAX + MASTER_GAIN_SLACK:
        return (f"the master volume stops at {MASTER_LEVEL_MAX:g} dB ({MASTER_GAIN_MAX:.6f} normalised), and "
                f"{value!r} is {gain_to_level(value):+g} dB: the master's gain comes after its limiter, so "
                "above unity it would lift what the limiter let through (#137)")
    return None


def master_pan_problem(value: Any) -> str | None:
    """Why `value`, a normalised pan for the master track, is refused: any pan
    but the centre (`MASTER_PAN`), which would lift one side of the mix past
    the limiter by up to 3 dB; or None. Refused as the top is (400). Pure."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None  # the shape is the request's to refuse, not this
    if abs(value - MASTER_PAN) > MASTER_GAIN_SLACK:
        return (f"the master's pan stays at the centre ({MASTER_PAN:g} normalised), and {value!r} is not it: "
                "Sushi pans after the master's limiter, and its pan law lifts the side panned to by up to "
                "3 dB, past what the limiter let through (#137)")
    return None


def limiter_problem(processor: str, parameter: str | None = None, value: Any = None,
                    bypassed: bool | None = None) -> str | None:
    """Why a change to the master's limiter is refused, or None: its settings
    are fixed (`LIMITER_SETTINGS`) and it is never bypassed. Setting one to
    the value it is fixed at, or bypass off, is allowed: that is the limiter
    put right (a live switch does it when Sushi had it otherwise), and
    changes nothing it should not. Pure; by name, which Sushi keeps unique
    across the rig."""
    if processor != LIMITER:
        return None
    if bypassed is not None:
        if bypassed:
            return (f"{LIMITER!r} is the master's limiter, the compiler's safety net: it is never bypassed "
                    "(#137)")
        return None
    fixed = LIMITER_SETTINGS["parameters"]
    if parameter not in fixed:
        return None  # a parameter it lacks: check_parameter's to say
    if isinstance(value, (int, float)) and not isinstance(value, bool) and abs(value - fixed[parameter]) <= 1e-6:
        return None
    return (f"{LIMITER!r} is the master's limiter, the compiler's safety net: its settings are fixed "
            f"({parameter} {fixed[parameter]:g}, a ceiling of {LIMITER_CEILING_DBFS:g} dBFS) and not set "
            "live (#137)")


def tuner_problem(processor: str, parameter: str | None = None, value: Any = None,
                  bypassed: bool | None = None) -> str | None:
    """Why a change to the guitar's tuner (#58) is refused, or None: its
    settings are the compiler's (`TUNER_SETTINGS`) and it is never bypassed,
    and its track, which reaches nothing, has nothing to set. Bypass off, or
    a setting it is pinned at set to that value, is allowed, as the
    limiter's is: that puts the tuner right. Any other parameter is refused:
    the tuner is always at its defaults but for the pins. Pure; by name."""
    if processor == TUNER_TRACK:
        return (f"{TUNER_TRACK!r} is the guitar's tuner's own track, the compiler's: it reaches no output, "
                "and nothing on it is set live (#58)")
    if processor != TUNER:
        return None
    if bypassed is not None:
        if bypassed:
            return f"{TUNER!r} is the guitar's tuner, the compiler's: it is always on, never bypassed (#58)"
        return None
    fixed = TUNER_SETTINGS["parameters"]
    if (parameter in fixed and isinstance(value, (int, float)) and not isinstance(value, bool)
            and abs(value - fixed[parameter]) <= 1e-6):
        return None
    return (f"{TUNER!r} is the guitar's tuner, the compiler's: its settings are fixed and not set "
            "live (#58)")


def tuner_channel(rig: "Rig") -> "Channel | None":
    """The channel the tuner listens to (#58): the first on the guitar's
    role, or None, and then the rig has no tuner. Two channels on the
    guitar's role (a blend) share its port, so one tuner hears both."""
    from .patchbay import GUITAR_ROLE

    return next((c for c in rig.channels if c.input == GUITAR_ROLE), None)


def tuner_inputs(width: str) -> list[dict[str, int]]:
    """The tuner track's inputs: the top of Sushi's frontend, as many as the
    guitar channel's `width` takes, paired as `_inputs` pairs a stereo
    channel's. The top, so no channel's input moves and the link into it is
    the same in every rig."""
    count = WIDTHS[width]
    first = MAX_FRONTEND_CHANNELS - count
    return [{"engine_channel": first + i, "track_channel": i} for i in range(count)]


def tuner_track(channel: "Channel") -> TrackSpec:
    """The tuner's track for the guitar `channel` (#58): see `TUNER_TRACK`."""
    return TrackSpec(
        name=TUNER_TRACK,
        channels=WIDTHS[channel.width],
        inputs=tuner_inputs(channel.width),
        outputs=[],
        plugins=[PluginSpec(name=TUNER, uri=TUNER_URI, type="lv2")],
        source=channel.input,
    )


# Recording groups (#400). Each group a rig names is a track of the
# compiler's, as the tuner's is: `group_<name>`, holding its return, which the
# group's channels send to, and then its send, at unity, into the master's
# return. Its own output is the group's stem, on out 2-3, 4-5 or 6-7.
GROUP_PREFIX = "group_"
# The master and three groups fill Sushi's outputs.
MAX_GROUPS = MAX_FRONTEND_CHANNELS // 2 - 1
# Sushi's engine holds 32 tracks (`MAX_TRACKS` in audio_engine.cpp, as 1.3.0
# has it): a config of 33 fails to load. A compiled rig's tracks are its
# channels, the tuner where it has one, each recording group's and the
# master's, and `check_rig` counts them, so whatever reads a layout (the
# set-up screens' check, #408) has the compiler's count and words.
MAX_TRACKS = 32


def group_track(group: str) -> str:
    """The track of recording group `group`."""
    return GROUP_PREFIX + group


def group_return(group: str) -> str:
    """The return on `group`'s track, where its channels send."""
    return group_track(group) + "_return"


def group_send(group: str) -> str:
    """`group`'s send into the master's return: `<track>_send`, the name a
    channel's send has, so `pin_monitor_path` keeps it last on its track."""
    return group_track(group) + SEND_SUFFIX


def group_bus(index: int) -> int:
    """The engine bus of a rig's `index`th group: out 2-3, 4-5, 6-7."""
    return MASTER_BUS + 1 + index


def group_names(rig: "Rig") -> set[str]:
    """Every name the compiler gives `rig`'s recording groups: tracks,
    returns and sends. Empty for a rig without `recording:`."""
    groups = rig.recording.groups if rig.recording is not None else ()
    return {name for g in groups for name in (group_track(g), group_return(g), group_send(g))}


def is_group_track(track: Any, groups: Collection[str] | None = None) -> bool:
    """Whether a compiled config's track (a dict) or a spec's is a recording
    group's (#400): a name of the compiler's, no inputs, and its plugins a
    return and then a send, each by Sushi's uid (`RETURN_UID`, `SEND_UID`)
    as well as by name, so a channel a rig without group x happened to call
    `group_x`, with a plugin of its own called `group_x_return`, is not
    taken for one (#416's re-review). `groups`, when given, are the names it
    may be. A running rig's chains, by name, are read with `is_group_chain`
    and the session's uids."""
    name = track.get("name") if isinstance(track, dict) else getattr(track, "name", None)
    if not isinstance(name, str) or not name.startswith(GROUP_PREFIX):
        return False
    group = name[len(GROUP_PREFIX):]
    if groups is not None and group not in groups:
        return False
    plugins = track.get("plugins") if isinstance(track, dict) else getattr(track, "plugins", None)
    inputs = track.get("inputs") if isinstance(track, dict) else getattr(track, "inputs", None)
    if inputs or not isinstance(plugins, (list, tuple)):
        return False

    def field(plugin: Any, key: str) -> Any:
        return plugin.get(key) if isinstance(plugin, dict) else getattr(plugin, key, None)

    return ([field(p, "name") for p in plugins] == [group_return(group), group_send(group)]
            and [field(p, "uid") for p in plugins] == [RETURN_UID, SEND_UID])


def group_shaped(track: Any, chain: Any) -> bool:
    """Whether a running rig's `track`, `chain` its processors by name in
    order, has a recording group's shape by name alone: `group_<x>`, then
    `group_<x>_return` and `group_<x>_send`. Not enough to say it is one (a
    channel may be called so: `is_group_chain`), but what decides whether
    the session's uids are worth reading."""
    if not isinstance(track, str) or not track.startswith(GROUP_PREFIX) or not isinstance(chain, (list, tuple)):
        return False
    group = track[len(GROUP_PREFIX):]
    return list(chain) == [group_return(group), group_send(group)]


def is_group_chain(track: str, chain: Any, uids: Any, *, ordered: bool = True) -> bool:
    """Whether a running rig's `track`, with `chain` its processors by name,
    is a recording group's track (#400): `group_shaped`, and its return and
    send are Sushi's own by `uids` (`{processor: uid}`, the session's, as
    `live.session_uids` reads it). Without the uids it cannot be told from a
    channel named so, and is not taken for one. Not `ordered`: the
    processors in any order, as a read that lists them by name gives them."""
    if not isinstance(chain, (list, tuple)) or not isinstance(uids, dict):
        return False
    group = track[len(GROUP_PREFIX):] if isinstance(track, str) and track.startswith(GROUP_PREFIX) else None
    if group is None:
        return False
    ret, send = group_return(group), group_send(group)
    shaped = (sorted(chain) == sorted([ret, send]) and len(chain) == 2) if not ordered else group_shaped(track, chain)
    return shaped and uids.get(ret) == RETURN_UID and uids.get(send) == SEND_UID


def group_tracks(chains: Any, uids: Any) -> set[str]:
    """The recording groups' tracks among a running rig's `chains`
    (`{track: [processor, ...]}`), by `is_group_chain`."""
    if not isinstance(chains, dict):
        return set()
    return {name for name, chain in chains.items() if is_group_chain(name, chain, uids)}


def without_groups(reading: dict[str, Any], uids: Any) -> dict[str, Any]:
    """A `/live` answer without the recording groups' tracks or their
    processors (#400): the compiler's, and no channel, so the rack and the
    mixer never draw one as a strip. As `tuner.without_tuner` leaves out the
    tuner's. `uids` the session's (`is_group_chain`). Pure."""
    tracks = reading.get("tracks")
    groups = group_tracks(tracks, uids)
    if not groups:
        return reading
    hidden = groups | {p for name in groups for p in tracks[name]}
    out = dict(reading)
    for key in ("processors", "parameter_info", "tracks", "mix"):
        value = out.get(key)
        if isinstance(value, dict):
            out[key] = {name: v for name, v in value.items() if name not in hidden}
    return out


def is_tuner_track(track: Any) -> bool:
    """Whether a compiled config's track (a dict) or a spec's is the tuner's."""
    name = track.get("name") if isinstance(track, dict) else getattr(track, "name", None)
    return name == TUNER_TRACK


def _strip_problems(where: str, strip: dict[str, Any]) -> list[str]:
    """A strip anywhere but unity changes the stem and not the monitors.

    Sushi 1.3.0 applies a track's gain, pan and mute after its plugins
    (src/engine/track.cpp, `Track::process_audio`), and the send that feeds
    the master is the last plugin, so it copies the signal before them. Until
    the mixer strip (#18) decides where a channel's level lives, a strip that
    would make the two disagree is refused rather than written.
    """
    off = [
        f"{key} {value}" for key, value in strip.items()
        if key in UNITY_STRIP and abs(value - UNITY_STRIP[key]) > 1e-5
    ]
    if not off:
        return []
    return [
        f"{where}: strip {', '.join(off)} is not unity, and a channel's strip acts after "
        "its send — it would change the stem and not what the monitors hear. Leave it "
        "at gain 0.833333, pan 0.5, mute 0; a channel's level in the mix is `level:` on the "
        "channel, in dB, which is the send's gain (#18)"
    ]


def _chain(where: str, raw: Any, problems: list[str],
           settings: dict[str, dict[str, Any]]) -> tuple[PluginSpec, ...]:
    if raw is None:
        return ()
    if not isinstance(raw, list):
        problems.append(f"{where}: chain must be a list of plugins (got {raw!r})")
        return ()
    plugins = []
    for index, entry in enumerate(raw):
        at = f"{where}: chain entry {index + 1}"
        if not isinstance(entry, dict):
            problems.append(f"{at} is {entry!r}, not a plugin")
            continue
        problems += _unknown(at, entry, _PLUGIN_KEYS + _SETTING_KEYS)
        if not isinstance(entry.get("name"), str):
            problems.append(f"{at} has no name")
            continue
        plugins.append(PluginSpec(**{k: v for k, v in entry.items() if k in _PLUGIN_KEYS}))
        found = _settings(f"{where}: {entry['name']}", entry, problems)
        if found:
            settings[entry["name"]] = found
    return tuple(plugins)


def _midi_channel(where: str, entry: dict[str, Any],
                  problems: list[str]) -> tuple[str | None, tuple[int, ...], str]:
    """A synth channel's (#286) `device`, `midi_channels` and width, read
    from its entry, every problem added to `problems`. Its width is stereo:
    it has no audio input for a width to describe, and a file that says
    `width: stereo` says nothing wrong."""
    device = entry.get("device")
    if not isinstance(device, str) or not device.strip():
        problems.append(f"{where}: a synth channel (input: midi) names the instrument it plays from, "
                        "device: <name>, an instrument of the machine file (type: instrument)")
        device = None
    raw = entry.get("midi_channels")
    channels: tuple[int, ...] = ()
    if raw is not None:
        if (not isinstance(raw, list) or not raw
                or not all(type(c) is int and 0 <= c <= 15 for c in raw) or len(set(raw)) != len(raw)):
            problems.append(f"{where}: midi_channels must be a list of different MIDI channels, 0 to 15 "
                            f"as the machine file counts them; leave it out to hear them all (got {raw!r})")
        else:
            channels = tuple(raw)
    width = entry.get("width", "stereo")
    if width != "stereo":
        problems.append(f"{where}: a synth channel has no audio input for a width to describe, and its "
                        f"chain is stereo: leave width out (got {width!r})")
        width = "stereo"
    return device, channels, width


def _parse_midi(raw: Any, problems: list[str]) -> MidiMap | None:
    """The `midi:` section: a controller named in the machine file, and the
    controls it binds. Shapes only; what the targets name is checked by
    `check_rig`, which knows the channels."""
    if not isinstance(raw, dict):
        problems.append(f"midi must be a mapping (got {raw!r})")
        return None
    problems += _unknown("midi", raw, _MIDI_KEYS)
    controller = raw.get("controller")
    if not isinstance(controller, str) or not controller:
        problems.append("midi: controller must name a controller in the machine file")
        controller = ""
    port = raw.get("port", 0)
    if type(port) is not int or port < 0:
        problems.append(f"midi: port must be Sushi's MIDI input number, 0 or more (got {port!r})")
        port = 0
    programs = raw.get("programs")
    if programs is not None and programs != "rigs":
        problems.append(f"midi: programs must be 'rigs' (a Program Change switches rigs) or absent (got {programs!r})")
    controls: list[MidiControl] = []
    entries = raw.get("controls", [])
    if not isinstance(entries, list):
        problems.append(f"midi: controls must be a list (got {entries!r})")
        entries = []
    shapes_said = TARGET_SHAPES
    for index, entry in enumerate(entries):
        at = f"midi: control {index + 1}"
        if not isinstance(entry, dict):
            problems.append(f"{at} is {entry!r}, not a mapping")
            continue
        problems += _unknown(at, entry, _CONTROL_KEYS)
        name = entry.get("control")
        if not isinstance(name, str) or not name:
            problems.append(f"{at}: control must name a control on the controller")
            continue
        bound = [key for key in _BINDINGS if key in entry]
        if len(bound) != 1:
            problems.append(f"{at} ({name}): exactly one of {', '.join(_BINDINGS)}")
            continue
        binding, target = bound[0], entry[bound[0]]
        span = (0.0, 1.0)
        if "range" in entry:
            value = entry["range"]
            numbers = isinstance(value, list) and len(value) == 2 and all(
                isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v <= 1 for v in value
            )
            if not numbers:
                problems.append(f"{at} ({name}): range must be two numbers from 0 to 1, normalised")
            elif binding != "parameter":
                problems.append(f"{at} ({name}): range applies to a parameter only")
            else:
                span = (float(value[0]), float(value[1]))
        fades = _fades(f"{at} ({name})", entry, binding, target, problems)
        shapes = {
            "blend": isinstance(target, list) and len(target) == 2 and all(isinstance(t, str) for t in target),
            # The parameter is everything after the plugin: Sushi's own names
            # may hold a slash (SWH lcrDelay's "Dry/Wet level", #210's review).
            "parameter": isinstance(target, str) and target.count("/") >= 2 and all(target.split("/", 2)),
            "mute": isinstance(target, str) and bool(target),
            "volume": isinstance(target, str) and bool(target),
            "bypass": isinstance(target, str) and target.count("/") == 1 and all(target.split("/")),
        }
        if not shapes[binding]:
            problems.append(f"{at} ({name}): {binding} must be {shapes_said[binding]}")
            continue
        controls.append(MidiControl(name, binding, tuple(target) if isinstance(target, list) else target, span,
                                    fades))
    return MidiMap(controller, tuple(controls), port, programs)


def _fades(at: str, entry: dict[str, Any], binding: str, target: Any,
           problems: list[str]) -> tuple[tuple[str, tuple[int, int]], ...]:
    """A blend's `fades:` (#222), `{channel: [from, to]}`: where each of
    its channels fades over the pedal's travel, in whole percent, 0 the
    pedal's heel and 100 its toe, `from` below `to`. Only on a blend, and
    only naming its two channels. `()` when there is none, or it is
    refused (with the problem said)."""
    if "fades" not in entry:
        return ()
    value = entry["fades"]
    if binding != "blend":
        problems.append(f"{at}: fades applies to a blend only")
        return ()
    if not (isinstance(target, list) and len(target) == 2):
        return ()  # the blend's own shape is refused, and its fades with it
    pair = list(target)
    if not isinstance(value, dict) or not value:
        problems.append(f"{at}: fades must be each blended channel's span of the pedal's travel, as "
                        f"{{channel: [from, to]}} in percent (got {value!r})")
        return ()
    out = []
    for channel, span in value.items():
        if channel not in pair:
            problems.append(f"{at}: fades names {channel!r}, which is not one of the blend's two channels "
                            f"({', '.join(map(str, pair))})")
            continue
        whole = (isinstance(span, list) and len(span) == 2
                 and all(type(v) is int and 0 <= v <= 100 for v in span))
        if not whole or span[0] >= span[1]:
            problems.append(f"{at}: {channel}'s fade must be [from, to], whole percents of the pedal's travel "
                            f"from 0 to 100, from below to (got {span!r})")
            continue
        out.append((channel, (span[0], span[1])))
    return tuple(out)


def _level(where: str, entry: dict, problems: list[str], what: str) -> float:
    """An entry's `level:` in dB, 0.0 when it has none: a channel's (its
    send's gain) and the master's (its track's gain) are read by this one
    rule, so the two cannot drift apart."""
    if "level" not in entry:
        return 0.0
    value = entry["level"]
    low, high = LEVEL_RANGE
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        problems.append(f"{where}: level must be a number in dB (got {value!r})")
    elif not low <= value <= high:
        problems.append(f"{where}: level {value} dB is outside {what} {low:g} to {high:g}")
    else:
        # To a thousandth, the precision SAVE writes back, so a file
        # holding more is not rewritten on a save that changed nothing.
        return round(float(value), 3) + 0.0
    return 0.0


def _pan(where: str, entry: dict, problems: list[str]) -> float:
    """A channel's `pan:` (#141) as Sushi's pan law takes it, -1 to 1, 0.0
    when it has none, from the file's whole percent (`pan_percent_problem`)."""
    if "pan" not in entry:
        return 0.0
    problem = pan_percent_problem(entry["pan"])
    if problem:
        problems.append(f"{where}: {problem}")
        return 0.0
    return pan_fraction(entry["pan"])


def _parse_recording(raw: Any, problems: list[str]) -> Recording | None:
    """The file's `recording:` (#400): `{groups: [<name>, ...]}`, at most
    `MAX_GROUPS` names in output order. None, with the problem said, when it
    cannot be read. No groups at all is a rig recorded as its master alone."""
    if not isinstance(raw, dict):
        problems.append(f"recording must be a mapping, recording: {{groups: [a, b, c]}} (got {raw!r})")
        return None
    problems += _unknown("recording", raw, _RECORDING_KEYS)
    groups = raw.get("groups")
    if not isinstance(groups, list):
        problems.append(f"recording: groups must be a list of names (got {groups!r})")
        return None
    names: list[str] = []
    for group in groups:
        if not isinstance(group, str) or not NAME_PATTERN.fullmatch(group):
            problems.append(
                f"recording: group {group!r} must be a name that matches {NAME_PATTERN.pattern}: "
                f"it names its track ({group_track('<name>')}) and its stem's file name in a take"
            )
        elif not NAME_PATTERN.fullmatch(group_return(group)):
            # The longest name made from it: the track, the send and the stem
            # are shorter, so this one holding the pattern holds them all.
            longest = group_return(group)
            problems.append(
                f"recording: group {group!r} is too long: its return is {longest!r}, "
                f"{len(longest)} characters, and a name has at most {_NAME_MAX}, so a group's name "
                f"has at most {_NAME_MAX - len(group_return(''))}"
            )
        elif group in names:
            problems.append(f"recording: group {group!r} appears twice")
        else:
            names.append(group)
    if len(groups) > MAX_GROUPS:
        problems.append(
            f"recording: {len(groups)} groups, and Sushi has {MAX_FRONTEND_CHANNELS} outputs: 2 for the "
            f"master and 2 for each group, so a rig has at most {MAX_GROUPS}"
        )
    return Recording(tuple(names))


def _parse_visualiser(raw: Any, problems: list[str]) -> dict[str, Any] | None:
    """A rig file's `visualiser:` (#229), `{"palette"?, "looks"?}` as
    written, each a list of names the page draws (`VISUALISER_COLOURS`,
    `VISUALISER_LOOKS`) with none twice; or None, each problem added to
    `problems`. A mapping that names neither says nothing, and is refused
    as `strip: {}` is."""
    if not isinstance(raw, dict):
        problems.append(f"visualiser must be a mapping of palette and looks (got {raw!r})")
        return None
    found = _unknown("visualiser", raw, _VISUALISER_KEYS)
    if not found and not set(raw) & set(_VISUALISER_KEYS):
        found.append("visualiser must name a palette, looks, or both")
    for key, known, what in (("palette", VISUALISER_COLOURS, "colours"), ("looks", VISUALISER_LOOKS, "looks")):
        if key not in raw:
            continue
        names = raw[key]
        if not isinstance(names, list) or not names:
            found.append(f"visualiser: {key} must be a list of the visualiser's {what}, at least one "
                         f"(one of {', '.join(known)}; got {names!r})")
            continue
        for name in names:
            if name not in known:
                found.append(f"visualiser: {key}: {name!r} is not one of the visualiser's {what} "
                             f"({', '.join(known)})")
        twice = sorted({n for n in names if isinstance(n, str) and names.count(n) > 1})
        if twice:
            found.append(f"visualiser: {key} names {', '.join(map(repr, twice))} more than once")
    problems += found
    return None if found else {key: list(raw[key]) for key in _VISUALISER_KEYS if key in raw}


def parse_rig(raw: Any) -> Rig:
    """A `Rig` from a parsed YAML document, or `RigFileError` naming every problem."""
    if not isinstance(raw, dict):
        raise RigFileError([f"a rig file is a mapping, not {type(raw).__name__}"])
    problems = _unknown("rig", raw, _KEYS)
    if raw.get("kind") != KIND:
        problems.append(f"kind must be {KIND!r} (got {raw.get('kind')!r})")
    if raw.get("schema_version") != SCHEMA_VERSION:
        # Refused, never guessed at, for machine.py's reason: a field that means
        # something different in another version is a rig routed wrongly.
        problems.append(
            f"schema_version {raw.get('schema_version')!r} is not one this tool reads "
            f"(it reads {SCHEMA_VERSION})"
        )
    name = raw.get("name")
    if not isinstance(name, str) or not NAME_PATTERN.fullmatch(name):
        problems.append(f"name {name!r} must match {NAME_PATTERN.pattern}")
    host = raw.get("host")
    if host is not None and not isinstance(host, dict):
        problems.append(f"host must be a mapping (got {host!r})")
    for key in ("meta", "amp"):
        if raw.get(key) is not None and not isinstance(raw[key], dict):
            problems.append(f"{key} must be a mapping (got {raw[key]!r})")
    if has_empty_amp(raw):
        problems.append(empty_amp_problem(raw["amp"]))
    if isinstance(raw.get("amp"), dict) and "input" in raw["amp"]:
        # The role the shared amp sits on (#128, Sonny, 24 Dec); left out,
        # the guitar's. One role: NAM has one input.
        role = raw["amp"]["input"]
        if not isinstance(role, str) or not role:
            problems.append(f"amp: input must name the one role the shared amp sits on, as a "
                            f"channel's input does (got {role!r})")
        elif role == MIDI_INPUT:
            problems.append("amp: input must be an audio role: a NAM takes audio, and midi is "
                            "the synth channels' (#286)")
    if isinstance(raw.get("amp"), dict) and raw["amp"]:
        # The shared amp's plugin, model and knobs, checked as a channel's
        # own amp is (#445's review, M1): a knob that is not a number, not
        # one of NAM's, or out of its range was compiled and sent to Carla.
        from .amp import SHARED_INPUT_KEY, amp_problems

        problems += amp_problems("the shared amp", {k: v for k, v in raw["amp"].items() if k != SHARED_INPUT_KEY})
    for key in ("name", "description"):
        if isinstance(raw.get("meta"), dict) and key in raw["meta"]:
            problems.append(f"meta: {key!r} is the rig's own {key}, set at the top of the file")

    settings: dict[str, dict[str, Any]] = {}
    channels = []
    entries = raw.get("channels")
    if not isinstance(entries, list) or not entries:
        problems.append("channels must be a list of at least one channel")
        entries = []
    for index, entry in enumerate(entries):
        where = f"channel {index + 1}"
        if not isinstance(entry, dict):
            problems.append(f"{where} is {entry!r}, not a channel")
            continue
        if isinstance(entry.get("name"), str):
            where = f"channel {entry['name']!r}"
        problems += _unknown(where, entry, _CHANNEL_KEYS)
        if not isinstance(entry.get("name"), str):
            problems.append(f"{where} has no name")
        if not isinstance(entry.get("input"), str) or not entry["input"].strip():
            problems.append(f"{where}: input must name a role in the machine file, or be midi")
        is_midi = entry.get("input") == MIDI_INPUT
        if is_midi:
            device, midi_channels, width = _midi_channel(where, entry, problems)
        else:
            device, midi_channels, width = None, (), entry.get("width")
            for key in ("device", "midi_channels"):
                if key in entry:
                    problems.append(f"{where}: {key} is a synth channel's (input: midi); this one plays "
                                    f"from {entry.get('input')!r}")
            if not _is_width(width):
                problems.append(
                    f"{where}: width must be one of {', '.join(WIDTHS)} (got {width!r})"
                )
        chain = _chain(where, entry.get("chain"), problems, settings)
        if is_midi and not entry.get("chain"):
            problems.append(f"{where}: a synth channel's chain starts with its synth, and it has none")
        level = _level(where, entry, problems, "the send's")
        pan = _pan(where, entry, problems)
        if pan != 0.0 and pan_problem(level, pan):
            problems.append(f"{where}: {pan_problem(level, pan)}")
        mute = entry.get("mute", False)
        if not isinstance(mute, bool):
            problems.append(f"{where}: mute must be true or false (got {mute!r})")
            mute = False
        group = entry.get("group")
        if "group" in entry and not isinstance(group, str):
            problems.append(f"{where}: group must name one of the rig's recording groups (got {group!r})")
            group = None
        channel_amp, no_amp = None, False
        if "amp" in entry and is_midi:
            # A NAM takes audio, and a synth channel (#286) has none in.
            problems.append(f"{where}: an amp: only on an audio channel; this is a synth channel "
                            "(input: midi), with no audio input for an amp")
        elif "amp" in entry:
            from .amp import NO_AMP

            said = channel_amp_problems(where, entry["amp"])
            problems += said
            no_amp = entry["amp"] == NO_AMP
            channel_amp = None if said or no_amp else copy.deepcopy(entry["amp"])
        if "strip" in entry and isinstance(entry.get("name"), str):
            # The track's own gain, pan and mute, normalised as Sushi stores them.
            strip = _settings(f"{where}: strip", {"parameters": entry["strip"]}, problems)
            if strip and not strip["parameters"]:
                # `strip: {}` would compile to an initial_state entry holding only
                # the track's name, which nothing has ever sent to Sushi.
                problems.append(f"{where}: strip must name gain, pan or mute")
            elif strip and set(strip["parameters"]) - set(UNITY_STRIP):
                # Beside a valid key, an unknown one would compile to a track
                # parameter Sushi was never told about.
                problems.append(
                    f"{where}: strip may only name gain, pan or mute, not "
                    f"{', '.join(sorted(set(strip['parameters']) - set(UNITY_STRIP)))}"
                )
            elif strip:
                problems += _strip_problems(where, strip["parameters"])
                settings[entry["name"]] = strip
        if isinstance(entry.get("name"), str) and _is_width(width):
            channels.append(Channel(entry["name"], str(entry.get("input")), width, chain, level,
                                    pan, mute, device, midi_channels, group=group,
                                    amp=channel_amp, no_amp=no_amp))

    midi = _parse_midi(raw.get("midi"), problems) if "midi" in raw else None
    visualiser = _parse_visualiser(raw.get("visualiser"), problems) if "visualiser" in raw else None
    recording = _parse_recording(raw.get("recording"), problems) if "recording" in raw else None
    for channel in channels:
        if channel.group is None:
            continue
        if recording is None:
            problems.append(f"channel {channel.name!r}: group {channel.group!r} needs the rig's "
                            "recording: groups to name it")
        elif channel.group not in recording.groups:
            problems.append(f"channel {channel.name!r}: group {channel.group!r} is not one of the rig's "
                            f"recording groups ({', '.join(recording.groups) or 'none'})")

    description = raw.get("description")
    if description is not None and not isinstance(description, str):
        problems.append(f"description must be text (got {description!r})")

    master_raw = raw.get("master")
    master = None
    if not isinstance(master_raw, dict):
        problems.append("master must say where the mix goes: master: {output: <role>}")
    else:
        problems += _unknown("master", master_raw, _MASTER_KEYS)
        if not isinstance(master_raw.get("output"), str) or not master_raw["output"].strip():
            problems.append("master: output must name a role in the machine file")
        master = Master(str(master_raw.get("output")),
                        _chain("master", master_raw.get("chain"), problems, settings),
                        _level("master", master_raw, problems, "the master track's gain's"))

    if problems:
        raise RigFileError(problems)
    meta = {k: v for k, v in (raw.get("meta") or {}).items() if k not in RETIRED_META}
    rig = Rig(str(name), tuple(channels), master, description or "", host,
              settings, raw.get("amp"), meta, midi, visualiser, recording)
    problems = check_rig(rig)
    if problems:
        raise RigFileError(problems)
    return rig


# --------------------------------------------------------------------------- #
# Decisions
# --------------------------------------------------------------------------- #

def track_count(rig: Rig) -> dict[str, int]:
    """The tracks `compile_rig` makes of `rig`, by kind: its channels, the
    tuner (1 where a channel is on the guitar's role, else 0), the recording
    groups and the master. Pure."""
    return {
        "channels": len(rig.channels),
        "tuner": 1 if tuner_channel(rig) is not None else 0,
        "groups": len(rig.recording.groups) if rig.recording is not None else 0,
        "master": 1,
    }


def amp_per_channel(raw: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """A rig file's one shared amp made an amp on each channel that heard it
    (#128, ADR-0003): `(the new file's mapping, what to tell the user)`.

    The shared amp (the rig's `amp:`) stands in front of every channel on its
    role (its `input:`, the guitar's when it names none), so each of those
    channels gets its own `amp:`, a copy of the shared one: the same model
    and every knob at the value it had, except a channel with `amp: none`,
    which stays as it is, dry. Nothing else moves. Each copy is a NAM of its
    own, so two channels on the role become two amps, twice the CPU of one,
    and the notes say so. Pure: `raw` is untouched. `RigFileError` when there
    is nothing to convert: no shared amp, a channel that already has one of
    its own, or no channel on the role to give it to."""
    from .amp import NO_AMP, SHARED_INPUT_KEY, shared_role

    rig = copy.deepcopy(raw)
    shared = rig.get("amp")
    channels = [c for c in rig.get("channels") or [] if isinstance(c, dict)]
    problems: list[str] = []
    if not isinstance(shared, dict) or not shared:
        problems.append("the rig has no shared amp (no amp: of its own) to give its channels")
    own = [c for c in channels if "amp" in c and c["amp"] != NO_AMP]
    if own:
        problems.append("a channel already has an amp: of its own ("
                        + ", ".join(str(c.get("name")) for c in own) + ")")
    if isinstance(shared, dict) and shared:
        # Refused up front rather than written into each channel's amp:,
        # which the compiler would then refuse (#128's review, M4).
        from .amp import amp_problems

        problems += amp_problems("the shared amp", {k: v for k, v in shared.items() if k != SHARED_INPUT_KEY})
    role = shared_role(shared)
    # A channel with `amp: none` took the socket dry, and keeps it: it gets no copy.
    hearing = [c for c in channels if c.get("input") == role and c.get("amp") != NO_AMP]
    if not hearing and not problems:
        problems.append(f"no channel is on {role!r}, so the shared amp is heard by none: "
                        "there is no channel to give it to")
    if problems:
        raise RigFileError(problems)
    # The role is the channel's own `input:` now, so the copy goes without it.
    each = {k: v for k, v in shared.items() if k != SHARED_INPUT_KEY}
    for channel in hearing:
        channel["amp"] = copy.deepcopy(each)
    del rig["amp"]
    names = ", ".join(str(c.get("name")) for c in hearing)
    notes = [f"{names}: each now has the shared amp's model and settings as its own amp"]
    if len(hearing) > 1:
        notes.append(f"{len(hearing)} amps where there was one: each is a NAM of its own, so about "
                     f"{len(hearing)} times the amp's CPU")
    return rig, notes


def shared_amp(raw: dict[str, Any], keep: str | None = None, *,
               state_input: bool = False) -> tuple[dict[str, Any], list[str]]:
    """A rig file's channel amps made one shared amp again (#128, ADR-0003):
    `(the new file's mapping, what to tell the user)`. The way back from
    `amp_per_channel`, and only where the shared form says the same thing.

    The shared amp sits on one role and stands in front of every channel on
    it: the amped channels' role, written as its `input:` when it is not the
    guitar's. So this is refused, with the reason, when amped channels are
    on two roles: two channels on different inputs may not use the same
    shared amp (Sonny's decision, 24 Dec). A dry channel on that role is written `amp: none`, so it stays
    dry behind the shared amp, and the notes say so. The shared amp takes
    the first amped channel's model and settings, or those of `keep`, the
    amped channel the caller names. Where the amped channels' models differ
    it is refused unless `keep` names one: a model is the sound, not a
    setting to drop in silence (#128's review, M5). Where only their knobs
    differ, the others' are not kept, and the notes say which, for the
    screen to show before it writes. `state_input` writes `input:` on the
    guitar's role too, as a file that stated it had (#128's review, L2):
    the channel amps hold no record of it, so the caller that converted
    from it says. Pure: `raw` is untouched."""
    from .amp import NO_AMP, SHARED_INPUT_KEY
    from .patchbay import GUITAR_ROLE

    rig = copy.deepcopy(raw)
    channels = [c for c in rig.get("channels") or [] if isinstance(c, dict)]
    amped = [c for c in channels if "amp" in c and c["amp"] != NO_AMP]
    problems = []
    if rig.get("amp"):
        problems.append("the rig already has a shared amp (an amp: of its own)")
    if not amped:
        problems.append("no channel has an amp: of its own to share")
    roles = list(dict.fromkeys(c.get("input") for c in amped))
    if len(roles) > 1:
        problems.append(
            "the amped channels are on " + " and ".join(repr(r) for r in roles) + ", and the shared "
            f"amp would be on {roles[0]!r}: two channels on different inputs may not use the same "
            "shared amp (Sonny, 24 Dec). Keep an amp per channel for a second amped input")
    names = [str(c.get("name")) for c in amped]
    if keep is not None and keep not in names:
        problems.append(f"keep: {keep!r} is not an amped channel (they are {', '.join(names) or 'none'})")
    models = list(dict.fromkeys(c["amp"].get("model") if isinstance(c["amp"], dict) else None for c in amped))
    if len(models) > 1 and keep is None:
        problems.append(
            "the amped channels play different models ("
            + "; ".join(f"{c.get('name')}: {c['amp'].get('model') if isinstance(c['amp'], dict) else None}"
                        for c in amped)
            + "), and a shared amp has one: name the channel whose amp to keep (keep), and the "
            "others' models are not kept")
    if problems:
        raise RigFileError(problems)
    role = roles[0]
    first = next(c for c in amped if keep is None or str(c.get("name")) == keep)
    rig["amp"] = copy.deepcopy(first["amp"])
    if role != GUITAR_ROLE or state_input:
        rig["amp"][SHARED_INPUT_KEY] = role
    differing = [str(c.get("name")) for c in amped if c is not first and c["amp"] != first["amp"]]
    lost = [f"{c.get('name')}'s ({c['amp'].get('model')})" for c in amped
            if c is not first and isinstance(c["amp"], dict) and c["amp"].get("model") != first["amp"].get("model")]
    dry = [c for c in channels if c.get("input") == role and "amp" not in c]
    for channel in amped:
        del channel["amp"]
    for channel in dry:
        channel["amp"] = NO_AMP
    notes = [f"the shared amp has {first.get('name')}'s model and settings"]
    if role != GUITAR_ROLE:
        notes.append(f"it sits on {role!r}, the amped channels' input")
    if dry:
        notes.append(f"{', '.join(str(c.get('name')) for c in dry)}: amp: none, so it stays dry "
                     "behind the shared amp")
    if differing:
        notes.append(f"{', '.join(differing)}'s own amp settings differed and are not kept")
    if lost:
        notes.append(f"the model{'s' if len(lost) > 1 else ''} {', '.join(lost)} {'are' if len(lost) > 1 else 'is'} "
                     f"not kept: the shared amp plays {first.get('name')}'s, as asked")
    return rig, notes


AMP_FORMS = ("none", "shared", "per_channel")


def _stating_plugin(amp: dict[str, Any]) -> dict[str, Any]:
    """Amp section `amp` with its plugin written: `amp.DEFAULT_PLUGIN`, which
    the compiler takes for an amp that names none, where it names none. A
    rig file the set-up screen writes says what it plays, so that nothing
    reading it later has to know the default."""
    from .amp import DEFAULT_PLUGIN

    return amp if "plugin" in amp else {"plugin": DEFAULT_PLUGIN, **amp}


def has_empty_amp(raw: Any) -> bool:
    """Whether a rig file's document has a rig-level `amp:` with nothing in
    it, `amp: {}` or a blank `amp:`, which `parse_rig` refuses (Sonny,
    26 Dec): a rig with no amp leaves `amp:` out. Pure."""
    return isinstance(raw, dict) and "amp" in raw and raw["amp"] in (None, {})


def empty_amp_problem(amp: Any) -> str:
    """Why an empty or blank rig-level `amp:` is refused, and what to write
    (`has_empty_amp`), said as the shared amp's other refusals are."""
    return (f"the shared amp: amp: is empty (got {amp!r}): name a model for the shared amp, "
            "or leave amp: out for a rig with no amp; Add amp gives it one")


def channel_amp_problems(where: str, amp: Any) -> list[str]:
    """What is wrong with a channel's `amp:`, said the same by the compiler
    and the amp-form conversion (`with_amp_form`). An `amp:` with nothing in
    it, `{}` or blank (Sonny, 26 Dec), is said as the rig-level one is: what
    to write instead. Anything else is `amp.amp_problems`'."""
    from .amp import NO_AMP, amp_problems

    if amp in (None, {}):
        return [f"{where}: amp: is empty (got {amp!r}): give it a model for the channel's own "
                f"amp, or {NO_AMP} for no amp on this channel"]
    return amp_problems(where, amp)


def amp_form_of(raw: dict[str, Any]) -> str:
    """A rig file's amp form (ADR-0003, one per rig): "shared" for a
    rig-level `amp:`, "per_channel" when a channel has an amp of its own,
    else "none". `amp: none` on a channel is not an amp. An empty or blank
    `amp:` is the shared amp's, as `parse_rig` refuses it (`has_empty_amp`):
    a rig with no amp leaves `amp:` out, so the file is never read as one."""
    from .amp import NO_AMP

    if (isinstance(raw.get("amp"), dict) and raw["amp"]) or has_empty_amp(raw):
        return "shared"
    if any(isinstance(c, dict) and "amp" in c and c["amp"] != NO_AMP for c in raw.get("channels") or []):
        return "per_channel"
    return "none"


def with_amp_form(raw: dict[str, Any], form: str, *, model: str | None = None,
                  keep: str | None = None) -> tuple[dict[str, Any], list[str]]:
    """A rig file switched to amp form `form`, one of `AMP_FORMS`: `(the new
    file's mapping, what to tell the user)`, or `RigFileError` with why. The
    set-up screen's conversion (the agent's `POST /rigs/{name}/amps`), so
    that it converts as the CLI's and the tests' `amp_per_channel` and
    `shared_amp` do, and is refused where they refuse.

    - "per_channel" from a shared amp is `amp_per_channel`: each channel
      behind it gets a copy, plugin, model and every knob. From no amp, the
      file as it is: the user gives each channel its amp.
    - "shared" from amps per channel is `shared_amp` (`keep`, the channel
      whose amp to keep): refused for amps on two inputs (Sonny, 24 Dec)
      and for different models with no `keep`. From no amp, a shared amp
      of `model` on the guitar's input, refused without one.

    Every amp a conversion makes, shared or a channel's, says its `plugin:`:
    the one it had, or `amp.DEFAULT_PLUGIN` where it had none, which is what
    the compiler plays for it anyway. A shared amp of a model alone left
    `plugins` unable to say what the rig needs (`plugins.config_uris`).
    - "none": every amp goes, the rig's and each channel's, `amp: none`
      too, since there is nothing left to be dry behind: so also on a rig
      already of no amp whose channels say `amp: none`.

    An amp that is not one (a channel's `amp:` a list, a knob out of its
    range) is refused, not converted, for any form but "none", which takes
    it away. Otherwise the form the file already has is the file as it is.
    Pure: `raw` is untouched."""
    from .amp import DEFAULT_PLUGIN, NO_AMP, SHARED_INPUT_KEY, amp_problems

    if form not in AMP_FORMS:
        raise RigFileError([f"the amp form must be one of {', '.join(AMP_FORMS)} (got {form!r})"])
    was = amp_form_of(raw)
    if form == "none":
        rig = copy.deepcopy(raw)
        rig.pop("amp", None)
        lost, emptied = [], []
        for channel in rig.get("channels") or []:
            if isinstance(channel, dict) and "amp" in channel:
                if channel["amp"] in (None, {}):
                    # Refused by the compiler, so it never played: not "now dry".
                    emptied.append(str(channel.get("name")))
                elif channel["amp"] != NO_AMP:
                    lost.append(str(channel.get("name")))
                del channel["amp"]
        notes = (["the empty amp: is gone: the rig has no amp"] if has_empty_amp(raw)
                 else ["the shared amp is gone: every channel is dry"] if was == "shared"
                 else [f"{', '.join(lost)}: no amp of {'its' if len(lost) == 1 else 'their'} own now, dry"]
                 if lost else [])
        if emptied:
            notes.append(f"{', '.join(emptied)}: the empty amp: is gone: no amp of "
                         f"{'its' if len(emptied) == 1 else 'their'} own")
        return rig, notes
    problems = []
    if has_empty_amp(raw):
        problems.append(empty_amp_problem(raw["amp"]))
    if isinstance(raw.get("amp"), dict) and raw["amp"]:
        problems += amp_problems("the shared amp", {k: v for k, v in raw["amp"].items() if k != SHARED_INPUT_KEY})
    for channel in raw.get("channels") or []:
        if isinstance(channel, dict) and "amp" in channel:
            problems += channel_amp_problems(f"channel {channel.get('name')!r}", channel["amp"])
    if problems:
        # Before a conversion, which would carry the bad amp along or meet
        # it as a TypeError (#445's review, L1: a channel's amp a list).
        raise RigFileError(problems)
    if form == was:
        return copy.deepcopy(raw), []
    if form == "per_channel":
        if was == "none":
            return copy.deepcopy(raw), []
        rig, notes = amp_per_channel(raw)
        # Each a copy of the shared amp: the only amps of their own there are.
        for channel in rig.get("channels") or []:
            if isinstance(channel, dict) and isinstance(channel.get("amp"), dict):
                channel["amp"] = _stating_plugin(channel["amp"])
        return rig, notes
    if was == "per_channel":
        rig, notes = shared_amp(raw, keep)
        rig["amp"] = _stating_plugin(rig["amp"])
        return rig, notes
    if not isinstance(model, str) or not model:
        raise RigFileError(["the rig has no amp to share: give the shared amp's model"])
    problems = amp_problems("the shared amp", {"model": model})
    if problems:
        raise RigFileError(problems)
    rig = copy.deepcopy(raw)
    rig["amp"] = {"plugin": DEFAULT_PLUGIN, "model": model}
    return rig, ["a shared amp of that model, on the guitar's input, in front of every channel on it"]


def check_rig(rig: Rig) -> list[str]:
    """Names and the channel ceiling. Every problem, with the arithmetic."""
    problems = []
    counts = track_count(rig)
    if sum(counts.values()) > MAX_TRACKS:
        room = MAX_TRACKS - counts["tuner"] - counts["groups"] - counts["master"]
        problems.append(
            f"the rig needs {sum(counts.values())} tracks ({counts['channels']} channels + "
            f"{counts['tuner']} for the tuner + {counts['groups']} recording groups + 1 master) "
            f"and Sushi holds {MAX_TRACKS}: with this tuner and these groups, a rig has at most {room} channels"
        )
    if isinstance(rig.host, dict) and rig.host.get("midi_inputs") is not None:
        # `compile_rig` raises it to hold the MIDI map's port. Here rather
        # than in `parse_rig`, so a Rig built any other way meets the same
        # named problem and not a TypeError from `max`. `null` is absent, as
        # the compiler has always read it. `bool` is an `int`, and `true` is
        # not a count of ports.
        count = rig.host["midi_inputs"]
        if type(count) is not int or count < 0:
            problems.append(f"host.midi_inputs must be a whole number, 0 or more (got {count!r})")
    seen: set[str] = set()
    reserved = ({MASTER, RETURN, LIMITER, TUNER_TRACK, TUNER} | {c.name + SEND_SUFFIX for c in rig.channels}
                | {c.name + RIGHT_SEND_SUFFIX for c in rig.channels} | group_names(rig))
    for channel in rig.channels:
        if not _is_width(channel.width):
            problems.append(
                f"channel {channel.name!r}: width must be one of {', '.join(WIDTHS)} "
                f"(got {channel.width!r})"
            )
        if not NAME_PATTERN.fullmatch(channel.name):
            problems.append(
                f"channel {channel.name!r}: a name must match {NAME_PATTERN.pattern} — it "
                "is the track's name and the stem's file name in a take"
            )
        if channel.name in reserved:
            problems.append(
                f"channel {channel.name!r}: a name the compiler gives the master track, "
                "its return or limiter, the guitar's tuner, a channel's send or a recording "
                "group's track, return or send; rename it"
            )
        if channel.name in seen:
            problems.append(f"channel {channel.name!r} appears twice")
        seen.add(channel.name)
        problems += [p for p in [stereo.reserved_problem("channel", channel.name)] if p]
        if channel.amp is not None and channel.width != "mono":
            # NAM is mono (#128's review, L6): one input, one output.
            problems.append(
                f"channel {channel.name!r}: an amp: of its own only on a mono channel: a NAM has "
                f"one input and one output, and this channel is {channel.width}. Make it width: "
                "mono, or take its amp: out"
            )
        if channel.amp is not None and len(channel.name) > AMP_CHANNEL_NAME_MAX:
            problems.append(
                f"channel {channel.name!r}: a channel with its own amp has a name of at most "
                f"{AMP_CHANNEL_NAME_MAX} characters: its amp's Carla is named after it "
                f"({AMP_ENGINE_PREFIX}<channel>), and JACK holds no longer name"
            )

    from .amp import SHARED_INPUT_KEY, shared_role

    role = shared_role(rig.amp)
    behind = [c for c in rig.channels if c.input == role]
    if rig.amp and SHARED_INPUT_KEY in rig.amp and not behind:
        # A typo here once amped input 1 instead, in silence (#128's review,
        # H1): an explicit role must be one a channel plays from.
        played = sorted({c.input for c in rig.channels if not c.is_midi})
        problems.append(
            f"the shared amp (the rig's amp:) has input: {role!r}, and no channel plays from "
            f"{role!r}: it would be in front of nothing. The channels play from "
            + ", ".join(repr(r) for r in played) + "; name one of those, or leave input: out "
            "for the guitar's"
        )
    if rig.amp and behind and all(c.no_amp for c in behind):
        problems.append(
            "the shared amp (the rig's amp:) is heard by no channel: every channel on "
            f"{role!r} ({', '.join(c.name for c in behind)}) has amp: none. Take the "
            "rig's amp: out, or the amp: none from a channel that should hear it"
        )
    if rig.amp and any(c.amp is not None for c in rig.channels):
        problems.append(
            "the rig has an amp: of its own and a channel with one ("
            + ", ".join(c.name for c in rig.channels if c.amp is not None)
            + "): a rig's amp is either the one shared amp, the rig's amp:, in front of every "
            "channel on its input (its input:, the guitar's when it names none), or each "
            "channel's own amp:, never both. Move the "
            "rig's amp: into the channels that should hear it (amp_per_channel does), or take "
            "the channels' amp: out"
        )

    for owner, chain in [(f"channel {c.name!r}", c.chain) for c in rig.channels] + [
        ("master", rig.master.chain)
    ]:
        for plugin in chain:
            if plugin.name in reserved:
                problems.append(
                    f"{owner}: plugin {plugin.name!r} has a name the compiler gives its "
                    "own send, return, limiter, master track, the guitar's tuner or a "
                    "recording group; rename it"
                )
            problems += [f"{owner}: {p}" for p in [stereo.reserved_problem("plugin", plugin.name)] if p]

    if any(not _is_width(c.width) for c in rig.channels):
        return problems
    # Unreachable while every stem is stereo — three channels use at most six
    # inputs — and kept for when a mono source can have a mono stem. Reached
    # by a rig with recording groups (#400), whose channels have no stems.
    # The guitar's tuner (#58) takes as many more as the guitar channel does.
    guitar = tuner_channel(rig)
    tuner = guitar.inputs_used if guitar is not None else 0
    inputs = sum(c.inputs_used for c in rig.channels) + tuner
    if inputs > MAX_FRONTEND_CHANNELS:
        problems.append(
            f"the channels need {inputs} inputs ("
            + " + ".join([f"{c.name} {c.inputs_used}" for c in rig.channels]
                         + ([f"the guitar's tuner {tuner}"] if tuner else []))
            + f") and Sushi has {MAX_FRONTEND_CHANNELS}"
        )
    if rig.recording is not None:
        # Recording groups (#400): the channels have no stems of their own, so
        # the outputs are the master's and the groups', whatever the channels.
        # More groups than fit are refused where they are read
        # (`_parse_recording`); this holds a Rig built any other way to it.
        groups = len(rig.recording.groups)
        if 2 * (1 + groups) > MAX_FRONTEND_CHANNELS:
            problems.append(
                f"{groups} recording groups need {2 * (1 + groups)} outputs — 2 for the master and 2 "
                f"for each group — and Sushi has {MAX_FRONTEND_CHANNELS}, so a rig has at most {MAX_GROUPS}"
            )
        return problems
    outputs = 2 * (1 + len(rig.channels))
    if outputs > MAX_FRONTEND_CHANNELS:
        problems.append(
            f"{len(rig.channels)} channels need {outputs} outputs — 2 for the master "
            f"and 2 for each channel's stem — and Sushi has {MAX_FRONTEND_CHANNELS}, "
            f"so a rig has at most {MAX_FRONTEND_CHANNELS // 2 - 1} channels"
        )
    # The MIDI map's targets and drivers are not checked here but in
    # `compile_midi`, against the controller (#266): only there is it known
    # which lines a switch's job wins over, and a line that is not used must
    # never stop a rig from loading, playing or offering its Drop.
    return problems


def _inputs(first: int, width: str) -> list[dict[str, int]]:
    if width == "mono":
        # One engine channel into both halves: what the patchbay's
        # mono_to_stereo does today with two engine channels.
        return [
            {"engine_channel": first, "track_channel": 0},
            {"engine_channel": first, "track_channel": 1},
        ]
    return [
        {"engine_channel": first, "track_channel": 0},
        {"engine_channel": first + 1, "track_channel": 1},
    ]


def map_problems(rig: Rig, ignore: Any = frozenset()) -> list[str]:
    """Every MIDI binding names something the rig has, once, and no channel's
    volume has two drivers: for the map's lines but those on a control in
    `ignore` (#266: the switches with a job, `job_controls`, whose lines are
    not used). Checked by `compile_midi`, where the controller is known, and
    not when a rig file is read, so a stale line on C can never stop a rig
    from loading. Pure."""
    problems: list[str] = []
    if rig.midi is None:
        return problems
    channels = {c.name for c in rig.channels}
    chains = {c.name: {p.name for p in c.chain} for c in rig.channels}
    chains[MASTER] = {p.name for p in rig.master.chain}
    seen: set[str] = set()
    used = [control for control in rig.midi.controls if control.control not in ignore]
    for control in used:
        at = f"midi: {control.control}"
        if control.control in seen:
            problems.append(f"{at} is bound twice")
        seen.add(control.control)
        if control.binding == "blend":
            a, b = control.target
            for name in (a, b):
                if name not in channels:
                    problems.append(f"{at}: blend names channel {name!r}, which the rig does not have")
            if a == b:
                problems.append(f"{at}: a blend needs two different channels")
        elif control.binding == "mute":
            if control.target not in channels:
                problems.append(f"{at}: mute names channel {control.target!r}, which the rig does not have")
        elif control.binding == "volume":
            if control.target == MASTER:
                # #172: the master ends in the limiter, and its own gain comes
                # after it and stops at 0 dB; a pedal riding it would be a
                # second master volume beside the page's capped one.
                problems.append(f"{at}: a pedal cannot drive the master's volume: the master's level is "
                                "capped at 0 dB after its limiter (#172), and is set on the page; give the "
                                "pedal a channel's volume instead")
            elif control.target not in channels:
                problems.append(f"{at}: volume names channel {control.target!r}, which the rig does not have")
        else:
            channel, plugin = control.target.split("/")[:2]
            if channel not in chains:
                problems.append(f"{at}: {control.binding} names channel {channel!r}, which the rig does not have")
            elif plugin not in chains[channel]:
                problems.append(f"{at}: {control.binding} names {plugin!r}, which is not in {channel}'s chain")
    driven: dict[str, str] = {}
    for control in used:
        for name in _sends_driven(control):
            if name in driven and driven[name] != control.control:
                problems.append(f"midi: {driven[name]} and {control.control} both drive {name}'s volume, "
                                "so the two would fight over it")
            driven.setdefault(name, control.control)
    return problems


def _sends_driven(control: MidiControl) -> tuple[str, ...]:
    """The channels whose send gain (their volume) `control` drives."""
    if control.binding == "blend":
        return tuple(control.target)
    if control.binding == "volume":
        return (control.target,)
    return ()


def takes(kind: str, model: dict[str, Any] | None) -> tuple[str, ...]:
    """What a control may be bound to in a rig's map: by its model's kind
    (`TAKES`) for a typed control, nothing for one with a job (#266: the
    job wins on every rig, and only the machine file changes it), and by
    what it sends (`UNTYPED_TAKES`) for an untyped one."""
    if model:
        return () if model.get("job") else TAKES[model["kind"]]
    return UNTYPED_TAKES[kind]


def job_controls(controller: dict[str, Any] | None) -> frozenset[str]:
    """The controls of `controller` (`MachineSpec.controller`'s description)
    that have a job (#224), which a rig's map does not take (#266). Pure."""
    return frozenset(name for name, model in ((controller or {}).get("model") or {}).items()
                     if isinstance(model, dict) and model.get("job"))


def map_jobs(rig: Any, machine_file: Path | None) -> frozenset[str]:
    """`job_controls` of the controller `rig`'s map is written for (a `Rig`
    or the dict a rig file reads as), as `machine_file` describes it: for a
    caller that holds a rig file and the run's machine file but no compile
    (a save, a channel's removal or load, the page's driven volumes). Empty
    where there is no map, or the machine file will not read or does not
    describe the controller: a compile says those, and nothing here refuses."""
    from .machine import MachineError, MachineSpec

    midi = rig.midi if isinstance(rig, Rig) else (rig.get("midi") if isinstance(rig, dict) else None)
    name = midi.controller if isinstance(midi, MidiMap) else (midi.get("controller") if isinstance(midi, dict) else None)
    if not isinstance(name, str) or machine_file is None:
        return frozenset()
    try:
        machine = MachineSpec.load(Path(machine_file))
        if machine.validate() or name not in (machine.controllers or {}) or machine.is_instrument(name):
            return frozenset()
        return job_controls(machine.controller(name))
    except (MachineError, OSError, ValueError, KeyError, TypeError):
        return frozenset()


def pedal_name(control: str) -> str:
    """A control as the page names it: a letter upper-cased ("C"), any other
    name as it is ("pedal"), as rig.js's `pedalName`."""
    return control.upper() if len(control) == 1 else control


def flow(value: Any) -> str:
    """`value` as YAML's flow style writes it, for a line in a sentence:
    `{control: c, bypass: lead/drive}`."""
    if isinstance(value, dict):
        return "{" + ", ".join(f"{k}: {flow(v)}" for k, v in value.items()) + "}"
    if isinstance(value, list):
        return "[" + ", ".join(flow(v) for v in value) + "]"
    return str(value)


def control_line(control: MidiControl) -> dict[str, Any]:
    """One control of a rig's map as the rig file writes it:
    `{"control", <binding>: <target>}`, with its `range` when narrowed and
    a blend's `fades` when it has them."""
    target = list(control.target) if isinstance(control.target, tuple) else control.target
    return {"control": control.control, control.binding: target,
            **({"range": list(control.range)} if control.range != (0.0, 1.0) else {}),
            **({"fades": {name: list(span) for name, span in control.fades}} if control.fades else {})}


def ignored_controls(rig: Rig, controller: dict[str, Any] | None) -> list[dict[str, Any]]:
    """The lines of `rig`'s map on a switch of `controller` that has a job
    (#266): `[{"control", "job", "line", "said", "warning"}]`, in the file's
    order, `line` as the file writes it (`control_line`) and `said` the same
    in YAML's flow style, as the page shows it. A job always wins: the
    switch does it on every rig, so `compile_midi` leaves these lines out
    and the listener never binds them. The rig still compiles and plays.
    `controller` is `MachineSpec.controller`'s description; None (no map,
    or no controller to read it against) is no lines. Pure."""
    if rig.midi is None or not controller:
        return []
    from .machine import JOB_WORDS

    model = controller.get("model") or {}
    found = []
    for control in rig.midi.controls:
        job = (model.get(control.control) or {}).get("job")
        if not job:
            continue
        name = pedal_name(control.control)
        line = control_line(control)
        found.append({"control": control.control, "job": job, "line": line, "said": flow(line), "warning": (
            f"{rig.name}: {name} is {JOB_WORDS.get(job, job)} on every rig (its job in the machine file), so "
            f"this rig's `{flow(line)}` is not used: drop the line from the rig file's midi:, or give {name} "
            "another job, or none, in the machine file")})
    return found


def ignored_warnings(config: Any, key: str = MIDI_IGNORED) -> list[str]:
    """The warnings a compiled config carries for its rig file's lines on a
    switch with a job (#266, `MIDI_IGNORED`), for `up` to say. Pure."""
    meta = config.get("_meta") if isinstance(config, dict) else None
    said = meta.get(key) if isinstance(meta, dict) else None
    return [w for w in said if isinstance(w, str)] if isinstance(said, list) else []


def compile_warnings(config: Any) -> list[str]:
    """Every warning a compiled config carries for `up` to say: its map's
    lines a switch's job wins over (#266), then its values a profile's limit
    holds (#178, `LIMITED`). Pure."""
    return ignored_warnings(config) + ignored_warnings(config, LIMITED)


def compile_midi(
    rig: Rig, controller: dict[str, Any], limits: dict[str, Any] | None = None,
    limited: list[str] | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Sushi's `midi` section for the rig's map on `controller`, and the
    bindings Sushi cannot hold, which are the agent's.

    `controller` is `MachineSpec.controller(name)`: the port, the channel
    and each control's (`cc`|`note`, number). What goes to Sushi, verified
    against 1.3.0's `json_configurator.cpp` and `midi_dispatcher.cpp` on
    2026-11-01, is `cc_mappings` only: a CC drives a parameter as
    `min_range + (max_range - min_range) * value / 127`, in the parameter's
    normalised domain, in the engine with no Python in the path: a straight
    line, so a curve is the agent's (a blend, #267). The channel
    is written as the machine file gives it, as Sushi counts it, or "all"
    (any string is omni to Sushi). Sushi counts them from 0, as ALSA does: a
    mapping on channel 0 followed the FBV on the wire's channel 0 (the
    laptop, 2026-11-23, #210).

    - **parameter**: one mapping, the control's range.
    - **mute** (#210): the agent's, whatever the control. A channel is muted
      by bypassing its send (`<channel>_send`), so the master's return, which
      is what the monitors hear, gets nothing of it, and a volume pedal on
      the same channel (the send's `gain`) is left where it is. The track's
      own `mute` parameter, which this used to map, acts after the track's
      plugins and so after the send (`_strip_problems`): it silenced only the
      channel's stem, and on the laptop (2026-11-23) a mute toggled by a
      footswitch was not heard at all. Sushi has no CC-to-bypass, so a
      latching switch's mute, and an untyped CC's (a knob), go to the agent
      too, following the value: muted at 64 and above.
    - **blend** (#267): the agent's, as an equal-power crossfade. Each CC
      sets both channels' sends' `gain`: the heel channel (the first) at its
      level + 20*log10(cos(x*pi/2)) and the toe channel (the second) at its
      level + 20*log10(sin(x*pi/2)), x running from 0 at the heel to 1 at
      the toe, so both are about 3 dB down at the middle and each is silent
      (the send's minimum gain) at its far end. A channel's `level` is its
      loudest, so the blend respects the mix. Sushi's mapping is a straight
      line in the send's normalised domain, which is linear in dB from -120:
      the two mappings this used to write put the fading channel 60 dB down
      at the pedal's middle. The binding carries what the listener needs:
      the pair as written, their sends, their levels as normalised gain,
      and the curve with its heel and toe ends: the pedal's `range` where
      the controller is typed, as for a volume's heel (a value past an end
      is that end), else `midi_listener.BLEND_HEEL` and `BLEND_TOE`, 0 and
      127 (`BLEND_CURVE` and those are the one place the curve is set), and
      each channel's cuffs (#222): its span of the travel in percent, the
      heel channel full before its span and silent after it, the toe
      channel silent before its own and full after it, as `fades`, the
      heel channel's first, only where either is not the whole travel.
      Nothing is written for Sushi. A panned channel's (#141) is blended a
      side at a time: `right_sends` and `right_levels` beside `sends` and
      `levels`, which are then its left side's.
    - **bypass**: Sushi has no CC-to-bypass connection, so nothing is
      written whether the control is a note or a CC; the binding is returned
      for the agent to serve over gRPC (a CC as a switch: on at 64 and above).
    - **programs**: a Program Change reaches a plugin's program in Sushi,
      not a rig, so rig switching is the agent's too (#93).
    - **volume** (#191): one mapping on the channel's send, parameter
      `gain`, from `VOLUME_FLOOR_DB` below the channel's own level at 0 to
      that level at 127, never above it, so half the travel is about 20 dB
      down rather than 60 (the send's gain is linear in dB over -120 to +24).
      Silence at the heel is the agent's: a `snap` binding, with the heel
      from the pedal's `range` (0 without one) and the mapping's two ends, so
      the agent can silence the send at or below the heel and put Sushi's value
      back above it. Sushi scales 0 to 127 whatever the `range` says: a pedal
      whose toe stops short of 127 stops short of the level, never above it.
      The level is the rig file's, as compiled: a level moved live is not the
      pedal's top until the rig is saved and brought up again. A panned
      channel (#141) has a mapping on each of its two sends, each side's
      from `VOLUME_FLOOR_DB` below that side's level to it, so the pan holds
      at every position, and a side panned away has none; the snap carries
      the right send's ends as `right`.

    A controller with a type (#191) describes each control (`model`): a
    switch takes a bypass or a mute, an expression pedal a volume, a
    parameter or a blend (`TAKES`). A switch with a job (#224: C's next, D's
    mute-all) does its job on every rig (#266): the rig's own line on it is
    left out, not refused, so an older rig file still plays
    (`ignored_controls`, which `compile_rig` keeps as `up`'s warnings). A
    momentary or single switch toggles on each press, which Sushi's mappings cannot do (they follow the
    value): its bypass or mute is marked with its behaviour (`switch`), as a
    latching one's is, which follows the value.

    A note cannot sweep, so a control that sends a note may only bypass, or
    mute as a switch through the agent. `RigFileError` for a control the
    controller does not have, or a note bound to a sweep.

    `limits` is the profiles' limits by plugin URI (#178, limits.py): a
    parameter's mapping whose range goes past its plugin's limit is held to
    it, since Sushi moves the parameter with no agent in the path, and a
    line saying so is added to `limited`.
    """
    sends = controller["controls"]
    model = controller.get("model") or {}
    channel = controller.get("channel", "all")
    port = rig.midi.port
    levels = {c.name: c.level for c in rig.channels}
    pans = {c.name: c.pan for c in rig.channels}
    mappings: list[dict[str, Any]] = []
    agent: list[dict[str, Any]] = []
    jobs = job_controls(controller)
    uris = {p.name: p.uri for c in rig.channels for p in c.chain} | {p.name: p.uri for p in rig.master.chain}
    # The map's targets and drivers, for the lines that are used (#266): a
    # line on a switch with a job is left out, whatever it names.
    problems: list[str] = map_problems(rig, jobs)
    if problems:
        raise RigFileError(problems)

    def mapping(plugin: str, parameter: str, low: float, high: float, number: int) -> dict[str, Any]:
        return {
            "port": port, "channel": channel, "cc_number": number,
            "plugin_name": plugin, "parameter_name": parameter,
            "min_range": round(low, 6), "max_range": round(high, 6), "mode": "absolute",
        }

    for control in rig.midi.controls:
        if control.control not in sends:
            problems.append(
                f"midi: {control.control!r} is not a control of controller {rig.midi.controller!r}; "
                f"it has: {', '.join(sorted(sends))}"
            )
            continue
        if control.control in jobs:
            continue  # the switch's job wins (#266): said by `ignored_controls`
        kind, number = sends[control.control]
        typed = model.get(control.control)
        allowed = takes(kind, typed)
        if typed and control.binding not in allowed:
            what = "a switch" if typed["kind"] == "switch" else "an expression pedal"
            problems.append(
                f"midi: {control.control!r} is {what}, which can take {' or '.join(allowed)}, "
                f"not a {control.binding}")
            continue
        behaviour = typed.get("behaviour") if typed else None
        if control.binding == "bypass":
            agent.append({"control": control.control, kind: number, "channel": channel,
                          "bypass": control.target,
                          **({"switch": behaviour} if behaviour and kind == "cc" else {})})
            continue
        if control.binding == "mute":
            # The send bypassed, by the agent (#210): Sushi maps no CC to a
            # bypass. A note, and a momentary or single switch, toggle it; a
            # latching switch and an untyped CC follow the value.
            agent.append({"control": control.control, kind: number, "channel": channel,
                          "mute": control.target,
                          **({"switch": behaviour} if behaviour and kind == "cc" else {})})
            continue
        if kind == "note":
            problems.append(f"midi: {control.control!r} sends a note, which cannot sweep a {control.binding}")
            continue
        if control.binding == "parameter":
            _, plugin, parameter = control.target.split("/", 2)
            low, high = control.range
            held = (limits or {}).get(uris.get(plugin) or "", {}).get(parameter)
            if held is not None:
                to = [held.held(end) for end in (low, high)]
                if any(t is not None for t in to):
                    was = (low, high)
                    low, high = (t if t is not None else end for t, end in zip(to, (low, high)))
                    if limited is not None:
                        limited.append(
                            f"midi: {control.control} sweeps {plugin} {parameter} over {was[0]:.6g} to "
                            f"{was[1]:.6g} (normalised); {held.held_to()}, so it sweeps "
                            f"{low:.6g} to {high:.6g}")
            mappings.append(mapping(plugin, parameter, low, high, number))
        elif control.binding == "volume":
            heel = (typed.get("range") or [0])[0] if typed else 0
            pan = pans[control.target]
            if pan == 0.0:
                level = levels[control.target]
                low, high = max(0.0, level_to_gain(level - VOLUME_FLOOR_DB)), level_to_gain(level)
                mappings.append(mapping(control.target + SEND_SUFFIX, "gain", low, high, number))
                agent.append({"control": control.control, "cc": number, "channel": channel,
                              "snap": control.target, "heel": heel,
                              "low": round(low, 6), "high": round(high, 6)})
                continue
            # Panned (#141): a mapping a side, each from VOLUME_FLOOR_DB
            # below that side's level to it, so the pedal keeps the pan at
            # every position; a side panned away is silent and left alone.
            # The snap silences both and puts both back.
            ends = []
            for send, side in zip(channel_sends(control.target, True), side_levels(levels[control.target], pan)):
                low, high = db_to_gain(side - VOLUME_FLOOR_DB), db_to_gain(side)
                if high > 0.0:
                    mappings.append(mapping(send, "gain", low, high, number))
                ends.append((round(low, 6), round(high, 6)))
            agent.append({"control": control.control, "cc": number, "channel": channel,
                          "snap": control.target, "heel": heel,
                          "low": ends[0][0], "high": ends[0][1],
                          "right": {"low": ends[1][0], "high": ends[1][1]}})
        else:
            from .midi_listener import BLEND_CURVE, BLEND_FADES, BLEND_HEEL, BLEND_TOE

            first, second = control.target
            # The pedal's travel, as for a volume's heel (#267's review): an
            # FBV whose heel rests at 8 to 13 with `range: [20, 127]` has the
            # toe channel silent there, not 12 to 20 dB down.
            heel, toe = (typed.get("range") or [BLEND_HEEL, BLEND_TOE]) if typed else (BLEND_HEEL, BLEND_TOE)
            # Each channel's cuffs (#222), the heel channel's first, as
            # `sends` and `levels` are: written only where they are not the
            # whole travel, so a blend without them compiles as before.
            fades = (control.fade_of(first), control.fade_of(second))
            # A panned channel (#141) is blended a side at a time, each
            # side's send from its own level (`side_gains`): `levels` holds
            # its left side's, `right_sends` and `right_levels` its right
            # send and side, null for a channel at the centre. Written only
            # where either channel is panned, so a blend of two at the centre
            # compiles as before.
            sides = [side_gains(levels[name], pans[name]) if pans[name] else None for name in (first, second)]
            agent.append({"control": control.control, "cc": number, "channel": channel,
                          "blend": [first, second], "sends": [first + SEND_SUFFIX, second + SEND_SUFFIX],
                          "levels": [round(side[0] if side else level_to_gain(levels[name]), 6)
                                     for name, side in zip((first, second), sides)],
                          "curve": BLEND_CURVE, "heel": heel, "toe": toe,
                          **({"fades": [list(f) for f in fades]} if fades != BLEND_FADES else {}),
                          **({"right_sends": [name + RIGHT_SEND_SUFFIX if side else None
                                              for name, side in zip((first, second), sides)],
                              "right_levels": [round(side[1], 6) if side else None for side in sides]}
                             if any(sides) else {})})
    if rig.midi.programs:
        agent.append({"programs": rig.midi.programs, "port": port, "channel": channel})
    if problems:
        raise RigFileError(problems)
    section = {"cc_mappings": mappings} if mappings else {}
    return section, agent


def instrument_ports(rig: Rig) -> dict[str, int]:
    """Sushi's MIDI input for each instrument the rig's synth channels play
    from (#286), by device, in the order the channels first name them. Each
    has one of its own, after the pedal's (the map's `port`, 0 without a map,
    where a pedal assigned live would go), so a CC or Program Change the
    instrument sends can never reach a pedal's mapping: Sushi 1.3.0 looks a
    CC up by the input it came in on (`MidiDispatcher::send_midi`,
    src/engine/midi_dispatcher.cpp:628, `_cc_routes.find(port)`). Pure: from
    the rig alone, so the listener links the port the config was compiled
    with."""
    first = (rig.midi.port if rig.midi is not None else 0) + 1
    ports: dict[str, int] = {}
    for channel in rig.channels:
        if channel.is_midi and channel.device is not None and channel.device not in ports:
            ports[channel.device] = first + len(ports)
    return ports


def track_connections(rig: Rig, ports: dict[str, int] | None = None) -> list[dict[str, Any]]:
    """Sushi's `midi.track_connections` for the rig's synth channels (#286):
    each one's instrument's input to its track, once for each MIDI channel it
    hears, or once on "all".

    `raw_midi: false`, so Sushi hands each track what its keyboard events
    carry and no more (src/engine/midi_dispatcher.cpp:594-771,
    `send_midi`): notes, pitch bend, channel and polyphonic aftertouch, and
    the mod wheel (CC 1), each keeping the channel it came in on
    (`make_note_on_event` and its fellows, lines 35-87), which the LV2
    wrapper writes into the MIDI it gives the synth
    (src/library/lv2/lv2_wrapper.cpp:832-893). Every other CC (the pickup's
    CC 7) and every Program Change (its buttons in Hardware Mode) reach no
    track, so they cannot change a synth's sound behind the rig's back; a
    raw connection would pass them on."""
    ports = instrument_ports(rig) if ports is None else ports
    out = []
    for channel in rig.channels:
        if not channel.is_midi or channel.device not in ports:
            continue
        for heard in channel.midi_channels or ("all",):
            out.append({"port": ports[channel.device], "channel": heard, "track": channel.name,
                        "raw_midi": False})
    return out


def _plugin_part(plugin: PluginSpec, ports: dict[str, Any]) -> str | None:
    """"synth", "midi-effect" or None (anything else, or an LV2 plugin the
    table does not list), for a synth channel's chain (#286)."""
    if (plugin.type or "lv2") != "lv2":
        return ("synth" if plugin.uid in INTERNAL_SYNTHS
                else "midi-effect" if plugin.uid in INTERNAL_MIDI_EFFECTS else None)
    found = ports.get(plugin.uri)
    if found is None:
        return None
    if found.inputs == 0 and found.outputs > 0:
        return "synth"
    if found.inputs == 0 and found.outputs == 0:
        return "midi-effect"
    return None


def synth_problems(where: str, chain: tuple[PluginSpec, ...], ports: dict[str, Any]) -> tuple[list[str], int]:
    """Why a synth channel's (#286) chain does not start with a synth, with
    only MIDI effects before it, and how many MIDI effects lead it. A plugin
    the table does not list is `_stereo_chain`'s to refuse, and said there.
    A synth channel has no audio input, so anything else before its synth
    would play silence, and a MIDI effect anywhere but straight before it is
    lost: Sushi hands a plugin's MIDI to the next plugin alone (#166's spike,
    tool/spikes/synth_research/README.md)."""
    for index, plugin in enumerate(chain):
        part = _plugin_part(plugin, ports)
        if part == "midi-effect":
            continue
        if part == "synth":
            return [], index
        if (plugin.type or "lv2") == "lv2" and plugin.uri not in ports:
            return [], index
        return [f"{where}: a synth channel's chain starts with its synth, with only MIDI effects before "
                f"it, and {plugin.name!r} ({plugin.uri or plugin.uid}) is neither: a synth has no audio "
                "input and an output in plugin-ports.txt, a MIDI effect neither"], index
    return [f"{where}: a synth channel's chain starts with its synth, and it has only MIDI effects"], len(chain)


def _stereo_chain(where: str, chain: tuple[PluginSpec, ...], ports: dict[str, Any],
                  problems: list[str], midi_effects: int = 0) -> list[PluginSpec]:
    """`chain` with the compiler's copy to stereo after every LV2 plugin that
    has one output (`stereo.py`), and a problem for every LV2 plugin whose
    ports the table does not give. A plugin of another type (an internal one
    named by `uid`) is left as written: Sushi's internal plugins take a
    track's channels as they come. The first `midi_effects` of a synth
    channel's chain (#286) are MIDI effects in front of its synth, where no
    audio output is lost: their silence is all the track has before it."""
    from .amp import PLUGIN_URIS as AMP_URIS

    out: list[PluginSpec] = []
    for index, plugin in enumerate(chain):
        out.append(plugin)
        if (plugin.type or "lv2") != "lv2":
            continue
        if index < midi_effects:
            continue
        problem = stereo.plugin_problem(plugin.name, plugin.uri, ports, frozenset(AMP_URIS.values()))
        if problem:
            problems.append(f"{where}: {problem}")
        elif stereo.needs_copy(plugin.uri, ports):
            out.append(PluginSpec(name=stereo.copy_name(plugin.name), uid=stereo.COPY_UID, type="internal"))
    return out


def compile_rig(
    rig: Rig, controller: dict[str, Any] | None = None, ports: dict[str, Any] | None = None,
    *, routing_only: bool = False, limits: dict[str, Any] | None = None,
) -> tuple[RigSpec, dict[str, Any]]:
    """The `RigSpec` that runs `rig`, and the state its sends need.

    The state is what `emit` takes as captured state: each send's
    `destination_name`, without which a send goes nowhere and the channel is
    silent in the monitors while its stem looks healthy. It is
    `{"processors": {...}}`, and `"agent"` beside it, when the MIDI map has
    bindings only the agent can serve (a bypass, a Program Change): a list
    of them, for `emit_compiled` to write into the config; and `"ignored"`,
    the warnings for the map's lines on a switch with a job (#266,
    `ignored_controls`), which `emit_compiled` keeps in `_meta`.

    `controller` is the machine's description of the controller the rig's
    MIDI map names (`MachineSpec.controller`); the map's targets are checked
    against the rig there (`map_problems`, #266). Without one the MIDI map is
    left out, its targets unchecked, which is right for reading the rig's routing and wrong for
    running it: `emit_rig` refuses that, since a rig quietly running without
    its pedals is the silent failure principle 8 forbids.

    `ports` is each plugin's audio ports by URI (`stereo.load_ports`), the
    committed `plugin-ports.txt` unless given: a plugin with one output gets
    its copy to stereo after it, and one the table does not list is refused
    by name. That is for every caller whose chains Sushi will load (`emit`,
    `up --rig`, the renders, the probes). `routing_only` is for a caller that
    reads only tracks and roles and never loads the chains (the patchbay,
    SAVE's source check, `spec_of(routing_only=True)`): the chains are
    compiled as written, without the copies, and need no table.

    `limits` is the profiles' limits by plugin URI (#178, `limits.by_uri`),
    the checkout's profiles' unless given (`limits.checkout`), and none for
    `routing_only`, which sets nothing. A value of the file's, or a pedal's
    range, past its plugin's limit is held to it, and said in `"limited"`
    beside the state, which `emit_compiled` keeps in `_meta` (`LIMITED`):
    the rig comes up at the limit, saying so, rather than not at all.
    """
    problems = check_rig(rig)
    if problems:
        raise RigFileError(problems)
    if routing_only:
        ports = None
    elif ports is None:
        from .paths import checkout_root

        try:
            ports = stereo.load_ports(checkout_root())
        except stereo.PortsError as exc:
            raise RigFileError(exc.problems) from exc
    problems = []
    if routing_only:
        chains = {c.name: list(c.chain) for c in rig.channels}
        master_chain = list(rig.master.chain)
    else:
        chains = {}
        for c in rig.channels:
            leading = 0
            if c.is_midi:
                found, leading = synth_problems(f"channel {c.name!r}", c.chain, ports)
                problems += found
            chains[c.name] = _stereo_chain(f"channel {c.name!r}", c.chain, ports, problems, leading)
        master_chain = _stereo_chain("master", rig.master.chain, ports, problems)
    if problems:
        raise RigFileError(problems)
    # Without a controller the spec is still right for routing (the patchbay,
    # the probes, SAVE's source check), only without its MIDI map. Writing a
    # config is where a missing controller is refused: `emit_rig`.
    midi_section: dict[str, Any] = {}
    agent_bindings: list[dict[str, Any]] = []
    ignored: list[dict[str, Any]] = []
    host = dict(rig.host or {"samplerate": 48000})
    limited: list[str] = []
    if routing_only:
        limits = {}
    elif limits is None:
        from .limits import checkout

        limits = checkout()
    if rig.midi is not None and controller is not None:
        midi_section, agent_bindings = compile_midi(rig, controller, limits, limited)
        ignored = ignored_controls(rig, controller)
        # Sushi opens `midi_inputs` ports and refuses a mapping on one it did
        # not open, so the host asks for enough to hold the map's port.
        # `check_rig` has already refused a value that is not a count.
        host["midi_inputs"] = max(host.get("midi_inputs") or 0, rig.midi.port + 1)
    # The synth channels' instruments (#286), each on a Sushi MIDI input of
    # its own after the pedal's, connected to each channel that plays from it.
    instruments = instrument_ports(rig)
    if instruments:
        midi_section = {**midi_section, "track_connections": track_connections(rig, instruments)}
        host["midi_inputs"] = max(host.get("midi_inputs") or 0, max(instruments.values()) + 1)
    tracks = []
    processors: dict[str, Any] = copy.deepcopy(rig.settings)
    if limits:
        from .limits import hold

        uris = {p.name: p.uri for c in rig.channels for p in c.chain} | {p.name: p.uri for p in rig.master.chain}
        for name, settings in processors.items():
            held = limits.get(uris.get(name) or "")
            if held and isinstance(settings.get("parameters"), dict):
                settings["parameters"], said = hold(name, held, settings["parameters"])
                limited += [f"the rig file sets {line}" for line in said]
    # Each send's channel, by the compiler's own names (#141's review): a
    # name's suffix cannot say it, since a plugin or a channel may itself
    # end in `_send_r`.
    owners: dict[str, str] = {}
    next_input = 0
    for index, channel in enumerate(rig.channels):
        send = channel.name + SEND_SUFFIX
        sends = channel_sends(channel.name, channel.pan != 0.0)
        owners.update({name: channel.name for name in sends})
        # Recording groups (#400): no channel has a stem of its own, and one in
        # a group sends to its group's return instead of the master's.
        grouped = rig.recording is not None
        destination = group_return(channel.group) if channel.group is not None else RETURN
        tracks.append(TrackSpec(
            name=channel.name,
            channels=2,
            # A synth channel (#286) has no audio input: its notes come by
            # its track's MIDI connections, and no role wires it.
            inputs=[] if channel.is_midi else _inputs(next_input, channel.width),
            outputs=[] if grouped else [{"engine_bus": MASTER_BUS + 1 + index, "track_bus": 0}],
            plugins=chains[channel.name] + [PluginSpec(name=s, uid=SEND_UID, type="internal") for s in sends],
            source=None if channel.is_midi else channel.input,
        ))
        processors[send] = {"properties": {"destination_name": destination}}
        if channel.pan != 0.0:
            # Panned (#141): one send a side, each one channel wide, at its
            # side's gain. Every parameter stated, since the send's own
            # defaults are both channels at unity.
            left, right = side_gains(channel.level, channel.pan)
            processors[send]["parameters"] = {"gain": left, "channel_count": send_channel(1)}
            processors[sends[1]] = {
                "properties": {"destination_name": destination},
                "parameters": {"gain": right, "channel_count": send_channel(1),
                               "start_channel": send_channel(1), "dest_channel": send_channel(1)},
            }
        elif channel.level != 0.0:
            # Unity is the send's default, so a channel at 0 dB writes nothing
            # and every existing rig compiles exactly as before.
            processors[send]["parameters"] = {"gain": level_to_gain(channel.level)}  # emit rounds
        if channel.mute:
            # Out of the mix (#141): the sends bypassed, their gain kept, as a
            # pedal's mute does it (#210). Nothing is written unmuted.
            for name in sends:
                processors[name]["bypassed"] = True
        next_input += channel.inputs_used
    guitar = tuner_channel(rig)
    if guitar is not None:
        # The guitar's tuner (#58), on its own track hearing the guitar's
        # port dry, before the master, which is always last. For routing as
        # well as for Sushi: the patchbay wires its input from the guitar's
        # role. Its settings are the compiler's, as the limiter's are.
        tracks.append(tuner_track(guitar))
        processors[TUNER] = copy.deepcopy(TUNER_SETTINGS)
    for index, group in enumerate(rig.recording.groups if rig.recording is not None else ()):
        # Each recording group (#400): after every channel, so each channel's
        # send reaches its return in the same chunk, and before the master, so
        # its own send does; a group placed before its channels or after the
        # master is a chunk (64 samples) late (tests/test_groups_spike.py on
        # the spike's branch, tool/spikes/groups/). An empty group keeps its
        # track, so the outputs are the same whichever channels are in it.
        tracks.append(TrackSpec(
            name=group_track(group),
            channels=2,
            inputs=[],
            outputs=[{"engine_bus": group_bus(index), "track_bus": 0}],
            plugins=[PluginSpec(name=group_return(group), uid=RETURN_UID, type="internal"),
                     PluginSpec(name=group_send(group), uid=SEND_UID, type="internal")],
        ))
        processors[group_send(group)] = {"properties": {"destination_name": RETURN}}
    level = master_level(rig.master.level)
    if level != 0.0:
        # The master's level is its track's own gain, set as a channel's
        # strip would be (keyed by the track's name); unity writes nothing,
        # so every rig without a master level compiles exactly as before.
        # Never above unity (#137): a file that says more plays at 0 dB.
        processors[MASTER] = {"parameters": {"gain": level_to_gain(level)}}  # emit rounds
    # The limiter, last on the master (#137), whatever the file's chain: it
    # is stereo, so it needs no copy. Its settings are all stated, since its
    # own defaults are not transparent.
    processors[LIMITER] = copy.deepcopy(LIMITER_SETTINGS)
    # Last, always: see the module docstring.
    tracks.append(TrackSpec(
        name=MASTER,
        channels=2,
        inputs=[],
        outputs=[{"engine_bus": MASTER_BUS, "track_bus": 0}],
        plugins=[PluginSpec(name=RETURN, uid=RETURN_UID, type="internal")] + master_chain
                + [limiter_plugin()],
        sink=rig.master.output,
    ))
    spec = RigSpec(
        host=host,
        tracks=tracks,
        meta={"name": rig.name, **({"description": rig.description} if rig.description else {}),
              **rig.meta},
        midi=midi_section,
    )
    problems = spec.validate()
    if problems:
        raise RigFileError(problems)
    fixed: dict[str, Any] = {"processors": processors, "sends": owners}
    if agent_bindings:
        # Their own key, not a pseudo-processor in the map above: that map is
        # read as processors by everything that touches it. `emit_compiled`
        # writes them into the config for the agent.
        fixed["agent"] = agent_bindings
    if ignored:
        # `emit_compiled` keeps the warnings in `_meta`, and leaves the lines
        # out of the channels a pedal drives (#266).
        fixed["ignored"] = ignored
    if limited:
        fixed["limited"] = limited  # #178: `emit_compiled` keeps them in `_meta`
    if instruments:
        # `emit_compiled` keeps them in `_meta` for the listener (#286).
        fixed["instruments"] = instruments
    return spec, fixed


def limiter_plugin() -> PluginSpec:
    """The master's limiter as a chain entry (#137): see `LIMITER`."""
    return PluginSpec(name=LIMITER, uri=LIMITER_URI, type="lv2")


def blended_channels(rig: Rig, ignore: Any = frozenset()) -> frozenset[str]:
    """The channels a pedal drives the volume of: a blend's two, and a
    `volume` binding's one (#191). The pedal moves their sends' gain, so a
    gain read off such a send is the pedal's position and not the channel's
    level: neither `fold_state` nor `merged_state` may take it as one.
    (Found by review, 2026-11-02: saved, the next blend is silent at every
    position; emitted, the rig comes up with a channel silent until the pedal
    first moves.) A line on a control in `ignore`, a switch with a job
    (#266, `map_jobs`), drives nothing: it is not used."""
    return frozenset(
        name for control in (rig.midi.controls if rig.midi else ()) if control.control not in ignore
        for name in _sends_driven(control)
    )


def blend_controls(rig: Rig, ignore: Any = frozenset()) -> dict[str, str]:
    """Which control of the MIDI map drives each blended channel's send
    gain, by channel (`blended_channels` names the same channels, `ignore`
    the same lines left out): for the web UI's channel volume, which says
    "driven by <control>" there and does not fight the pedal. Pure."""
    return {
        name: control.control for control in (rig.midi.controls if rig.midi else ())
        if control.control not in ignore for name in _sends_driven(control)
    }


def merged_state(
    fixed: dict[str, Any], captured: dict[str, Any] | None,
    blended: frozenset[str] | set[str] = frozenset(),
) -> dict[str, Any]:
    """Captured state over the compiler's, except where the compiler's must hold.

    Captured properties are not merged at all. `live.capture` records them so
    `verify` can check a rig, but which of a plugin's properties may be set at
    load is not known from the listing, and a value read back as "" would be
    baked into the config. The compiler's own properties, each send's
    destination, always win: a destination other than the master is a send
    to nothing, and the channel is silent in the monitors while its stem
    looks healthy. The compiler's `agent` bindings are not state and are not
    merged; `emit_compiled` takes them from `fixed` itself.

    `blended` names the channels a blend drives (`blended_channels`). The
    captured `gain` of their sends is not merged: it is the pedal's position,
    and the compiler's value, from the channel's `level`, holds.

    A send's routing (`SEND_ROUTING`: which channels it carries, #141) is
    the compiler's too, as its destination is: the file's pan decides it,
    and a capture of a channel panned live, one send become two, would
    otherwise leave the file's one send carrying the left side alone. A
    captured gain of a channel's sends is kept only where the capture has
    the shape the file compiles to, one send or two: across the two, a gain
    is a side's in one and the whole channel's in the other. A captured
    right send the file does not compile is dropped.
    """
    captured = captured or {}
    merged = {key: value for key, value in captured.items() if key != "processors"}
    took = captured.get("processors") or {}
    sends = {name for name, values in fixed["processors"].items()
             if "destination_name" in (values.get("properties") or {})}
    # Each send's channel as the compiler named them, never read off a
    # name's suffix: a plugin `drive_send_r`, or a channel `x_send_r`, is no
    # send's (#141's review). A right send added live is the one name a
    # channel's right send would have.
    owners = fixed.get("sends") or {}
    rights = {channel + RIGHT_SEND_SUFFIX: channel for channel in set(owners.values())}
    # The channels whose capture has another shape than the file's (#141).
    reshaped = {channel for channel in set(owners.values())
                if (channel + RIGHT_SEND_SUFFIX in sends) != (channel + RIGHT_SEND_SUFFIX in took)}
    # The file's settings first, a capture over them: a capture is newer, the
    # same relation a capture has to a v1 rig.yaml's.
    processors = copy.deepcopy(fixed["processors"])
    for name, values in (captured.get("processors") or {}).items():
        if not isinstance(values, dict) or stereo.is_copy(name):
            # A copy to stereo is the compiler's, with nothing to set: a
            # captured bypass of one is never written into the config.
            continue
        if name in rights and name not in sends:
            continue  # a right send added live (#141): the file's pan decides
        entry = processors.setdefault(name, {})
        channel = owners.get(name)
        if name in sends and channel is not None and (channel in blended or channel in reshaped):
            if isinstance(values.get("parameters"), dict):
                kept = {k: v for k, v in values["parameters"].items() if k != "gain"}
                values = {k: v for k, v in values.items() if k != "parameters"}
                if kept:
                    values["parameters"] = kept
        if values.get("program") is not None and not values.get("parameters"):
            # A captured program replaces the file's parameters, which are the
            # previous program's: `emit` drops a program written beside
            # parameters, so keeping them would reload the old sound.
            entry.pop("parameters", None)
        for key, value in values.items():
            if key == "properties":
                continue
            if key == "parameters" and isinstance(value, dict):
                entry[key] = {**(entry.get(key) or {}), **value}
            elif value is not None:
                entry[key] = value
    for name in sends:
        values = fixed["processors"][name]
        processors[name]["properties"] = {
            **(processors[name].get("properties") or {}),
            "destination_name": values["properties"]["destination_name"],
        }
        # Its routing as the file compiles it (#141): the compiler's values,
        # and a key it does not write left to the send's default.
        routing = {k: v for k, v in (processors[name].get("parameters") or {}).items() if k not in SEND_ROUTING}
        routing.update({k: v for k, v in (values.get("parameters") or {}).items() if k in SEND_ROUTING})
        if routing:
            processors[name]["parameters"] = routing
        else:
            processors[name].pop("parameters", None)
    if LIMITER in fixed["processors"]:
        # The limiter's settings are the compiler's (#137), as a send's
        # destination is: a capture that read it bypassed or retuned (set
        # beside the agent, through Sushi itself) is not baked in.
        processors[LIMITER] = copy.deepcopy(fixed["processors"][LIMITER])
    # So are the tuner's (#58), and its track has nothing of the player's: a
    # capture's strip of it is not written in, and a tuner captured from a
    # rig that has none now (its guitar channel gone) goes with it.
    processors.pop(TUNER_TRACK, None)
    processors.pop(TUNER, None)
    if TUNER in fixed["processors"]:
        processors[TUNER] = copy.deepcopy(fixed["processors"][TUNER])
    gain = ((processors.get(MASTER) or {}).get("parameters") or {}).get("gain")
    if isinstance(gain, (int, float)) and not isinstance(gain, bool) and gain > MASTER_GAIN_MAX:
        # Nor a master volume over the top, captured from a rig that let one
        # be set: held to it, as a file's level is (#137).
        processors[MASTER]["parameters"]["gain"] = MASTER_GAIN_MAX
    pan = ((processors.get(MASTER) or {}).get("parameters") or {}).get("pan")
    if isinstance(pan, (int, float)) and not isinstance(pan, bool) and master_pan_problem(pan):
        # Nor a master pan off the centre, which lifts a side past the
        # limiter (#137): back to the centre, as a restart would have it.
        processors[MASTER]["parameters"]["pan"] = MASTER_PAN
    merged["processors"] = processors
    return merged


def _rounded(value: Any) -> Any:
    """A captured number as the file should hold it: six decimals, as `emit`
    writes them, and an integer kept whole."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return value
    if isinstance(value, int):
        return value
    rounded = round(value, 6)
    return int(rounded) if rounded == int(rounded) and value == int(value) else rounded


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _folded(written: Any, captured: Any) -> Any:
    """The value a save writes for a parameter the file holds as `written`
    and the capture read as `captured`.

    Rounded as `emit` rounds (`_rounded`), and then, where the file had a
    number: the file's own value when the two are the same number, so `1.0`
    stays `1.0` and is not rewritten as `1`; and a float when the file had a
    float. `_rounded` writes a whole number as an int, and in YAML `1` is an
    int where `1.0` was a float, so the first save of a rig rewrote every
    whole-number float, sixteen lines for one knob on the rig (#117,
    2026-11-02): equal values, a different file, and the player's change lost
    among them in `git diff`. A value the file did not have is written as
    `_rounded` gives it."""
    value = _rounded(captured)
    if _is_number(written) and _is_number(value):
        if value == written:
            return written
        if isinstance(written, float) and isinstance(value, int):
            return float(value)
    return value


def added_entry(name: str, uri: Any, values: Any, defaults: dict[str, Any] | None) -> dict[str, Any]:
    """The rig-file entry for a plugin added live (#32), as the rig files
    write a plugin: its `name` and `uri`, `bypassed: true` only if it is, and
    `parameters` only for the values that differ from the plugin's
    `defaults` (what the agent read just after adding it), rounded as `emit`
    rounds. With no defaults known every captured value is written: which of
    them are defaults is the plugin's to know, and writing a default is
    harmless where leaving out a changed value is not. A captured program is
    written where the capture has one (a plugin with no automatable
    parameters), as `merged_state` keeps one."""
    values = values if isinstance(values, dict) else {}
    entry: dict[str, Any] = {"name": name, "uri": uri}
    if values.get("bypassed"):
        entry["bypassed"] = True
    if values.get("program") is not None:
        entry["program"] = values["program"]
    captured = values.get("parameters") if isinstance(values.get("parameters"), dict) else {}
    known = defaults if isinstance(defaults, dict) else None
    differ = {k: _rounded(v) for k, v in captured.items() if known is None or _differs(v, known, k)}
    if differ:
        entry["parameters"] = differ
    return entry


def _differs(value: Any, defaults: dict[str, Any], name: str) -> bool:
    """Whether a captured value is not the plugin's default, as the file
    would hold both (`_rounded`): two reads of one float32 are the same, and
    six decimals is what a rig file can tell apart."""
    return name not in defaults or _rounded(value) != _rounded(defaults[name])


def fold_state(
    raw: dict[str, Any], captured: dict[str, Any] | None, edits: dict[str, Any] | None = None,
    ignore: Any = frozenset(), *, unsure_mute: Collection[str] = (), notes: list[str] | None = None,
) -> dict[str, Any]:
    """The rig file's document with a live capture folded into it: what SAVE
    writes for a rig of channels (#30's last slice).

    `raw` is the document `parse_rig` reads, as `write_rig` wants it, so the
    file keeps its comments. Per chain, the captured order of the track's
    processors becomes the chain's order (a plugin the capture does not
    mention keeps its place after those it does, as `emit` appends it), and
    each plugin's captured `bypassed`, `program` and `parameters` are set on
    its entry; a captured program with no parameters drops the entry's
    parameters, which were the previous program's, the same rule as
    `merged_state`. Properties are never folded, for `merged_state`'s reason.

    Not folded, on purpose: a channel's strip, held at unity (`UNITY_STRIP`)
    because a strip moved live changes the stem and not the mix, and the
    sends' destinations and the return, which are the compiler's. A send's
    gain is folded, as the channel's `level` in dB (#18): that is where a
    channel's level in the mix lives. So is the master track's gain, as the
    master's `level` (the web UI's master volume): it acts after the mix,
    on no channel's stem.

    Which plugins a chain holds (#32). `edits` is `agent.live_edits`: the
    plugins the agent added (`added`, with the track, URI and defaults) and
    removed (`removed`, with the track) since the rig came up. It is how a
    plugin added live is told from a capture of a different rig: a processor
    the capture names that the file does not have is written only when the
    log says it was added to the track the capture has it on, and a plugin of
    the file a captured chain lacks is dropped only when the log says it was
    removed from that track. The log explains a capture; it never changes
    one: what is written is what the capture holds. A plugin added live gets
    an entry at its captured place (`added_entry`), with no comments; a
    removed one's entry goes, with the comments written above, inside and
    beside it (yamlmerge's rule for an entry that moves, `_Update.remove`).
    A name the log says was removed and added again is the file's own entry
    when the URI is the file's (an undone remove), and a new entry in its
    place when it is not.

    A capture naming a processor that is neither the file's nor explained by
    `edits` is refused, as `emit` refuses it: a capture of a different rig.
    So is a chain lacking one of the file's plugins with no remove of it in
    `edits`. Without `edits` (the CLI's `sushi-rig save`: no log), any
    plugin added or removed live is refused that way.

    A `meta.version` (`RETIRED_META`, #143) is left out of what is written,
    so a save, in place or as a new name, writes the file without it.

    A channel's level, pan and mute (#141) are taken from its sends only
    where the capture can say them: two sends routed as a pan compiles them
    (`_two_sends_routed`), sends that agree on their bypass, and not a
    channel in `unsure_mute` (the agent could not check its mute after the
    start). Elsewhere the file's stay, and `notes`, when given, gets a line
    saying which and why. Sends whose gains are the file's, to float32's
    precision, keep the file's level and pan as written (`_same_gains`).
    """
    rig = parse_rig(copy.deepcopy(raw))  # refuse what load_rig would refuse
    captured = captured or {}
    processors = captured.get("processors") or {}
    orders = captured.get("tracks") or {}
    edits = edits or {}
    added = edits.get("added") or {}
    removed = edits.get("removed") or {}
    files = {p.name: (ch.name, p) for ch in rig.channels for p in ch.chain}
    files |= {p.name: (MASTER, p) for p in rig.master.chain}
    known = set(files) | {ch.name for ch in rig.channels} | {MASTER}
    # The guitar's tuner and its track (#58) are the compiler's too.
    # So are a rig's recording groups (#400): their tracks, returns and sends.
    internal = ({ch.name + SEND_SUFFIX for ch in rig.channels} | {ch.name + RIGHT_SEND_SUFFIX for ch in rig.channels}
                | {RETURN, LIMITER, TUNER_TRACK, TUNER} | group_names(rig))
    named = set(processors) | {n for order in orders.values() for n in (order or [])}

    def captured_on(name: str) -> str | None:
        return next((t for t, order in orders.items() if isinstance(order, list) and name in order), None)

    def was_added(name: str) -> bool:
        said = added.get(name)
        return isinstance(said, dict) and bool(said.get("uri")) and captured_on(name) == said.get("track")

    # Added live, as the log says: a name the file lacks; or one the file has,
    # where the log added it again on another track (removed from one channel
    # and added to the next: by name alone it would be the file's entry, which
    # its own track drops as removed, and it would vanish from the save,
    # review of #32), or with another plugin under it. What the file holds is
    # keyed on (track, name), not the name alone.
    new = {n for n in named - known if was_added(n)}
    new |= {n for n in set(files) & named
            if was_added(n) and (files[n][0], files[n][1].uri) != (captured_on(n), added[n]["uri"])}
    # The copies to stereo after the mono plugins (`stereo.py`): the
    # compiler's, never the file's, and known by their plugin's name.
    internal |= {n for n in named if stereo.is_copy(n) and stereo.source_of(n) in known | new}
    unknown = sorted(named - known - internal - new)
    if unknown:
        # Checked first: a capture of another rig (a switch that raced the
        # save) is the larger fault, and must not be told as a chain edit.
        why = ("that is a capture of a different rig: the agent's log does not say it was added live"
               if edits else
               "that is a capture of a different rig, or a plugin added live, which only the agent's save "
               "(POST /rig/save, the web UI's Save) can write, from its log of what it added; this save "
               "has no log, and without one it writes values, bypass and order, never which plugins a "
               "chain holds")
        raise RigFileError([
            f"the capture names {', '.join(unknown)}, which {rig.name} does not have: {why}, so nothing "
            "was saved"
        ])
    # A plugin of the file that a chain the capture names does not hold was
    # removed live (#32's POST /live/remove). Folding used to keep it in its
    # place, so the saved file still had it with nothing said; it is dropped
    # only where the log says so, and refused otherwise. A track the capture
    # does not name says nothing, and the compiler's own processors
    # (`internal`) are not the file's to list. Found by review, 2026-11-02.
    lacking, gone = [], set()
    for track, entries in [(ch.name, ch.chain) for ch in rig.channels] + [(MASTER, rig.master.chain)]:
        order = orders.get(track)
        if isinstance(order, list):
            for p in entries:
                if p.name in order:
                    continue
                if removed.get(p.name) == track:
                    gone.add(p.name)
                else:
                    lacking.append(f"{p.name} (on {track})")
    if lacking:
        how = ("and the agent's log does not say it was removed" if edits else
               "and this save has no log of what was removed live (only the agent's save, POST /rig/save "
               "or the web UI's Save, has one)")
        raise RigFileError([
            f"the running rig lacks {', '.join(lacking)}, which {rig.name} has, {how}: a save writes which "
            "plugins a chain holds only from that log, so nothing was saved. Undo the remove, or edit the "
            "rig file and restart the rig"
        ])

    def fold_chain(entries: list[dict[str, Any]], track: str) -> list[dict[str, Any]]:
        by_name = {e["name"]: e for e in entries if e["name"] not in gone}
        for name in new:
            if captured_on(name) == track:
                by_name[name] = added_entry(name, added[name]["uri"], processors.get(name),
                                            added[name].get("defaults"))
        order = [n for n in (orders.get(track) or []) if n in by_name]
        rest = [e["name"] for e in entries if e["name"] in by_name and e["name"] not in order]
        folded = [by_name[n] for n in order + rest]
        for entry in folded:
            if entry["name"] in new:
                continue  # written from the capture already, by `added_entry`
            values = processors.get(entry["name"]) or {}
            if not isinstance(values, dict):
                continue
            if values.get("program") is not None and not values.get("parameters"):
                entry.pop("parameters", None)
            if values.get("program") is not None:
                entry["program"] = values["program"]
            # `bypassed: false` is the default, so it is written only where the
            # file said true: a save must not touch every entry of a chain
            # nothing changed in, or the file's history stops showing what
            # the player changed.
            if values.get("bypassed") is not None:
                if values["bypassed"]:
                    entry["bypassed"] = True
                elif entry.get("bypassed"):
                    entry["bypassed"] = False
            if isinstance(values.get("parameters"), dict) and values["parameters"]:
                # Rounded as `emit` rounds, because a capture carries float32
                # noise (0.35 reads back as 0.3500000238418579) that would
                # rewrite every parameter line on every save and show a value
                # that did not change as changed.
                written = entry.get("parameters") or {}
                captured_values = values["parameters"]
                defaults = _defaults_of(entry)
                if defaults is not None:
                    # A plugin added live and saved since: still only what the
                    # file states or what differs from its defaults, so the
                    # next save does not write every default the first left out.
                    captured_values = {k: v for k, v in captured_values.items()
                                       if k in written or _differs(v, defaults, k)}
                merged = {**written, **{k: _folded(written.get(k), v) for k, v in captured_values.items()}}
                if merged or "parameters" in entry:
                    entry["parameters"] = merged
        return folded

    def _defaults_of(entry: dict[str, Any]) -> dict[str, Any] | None:
        """The defaults the agent read for this entry's plugin when it added
        it, if the log has them and it is the same plugin (its URI)."""
        said = added.get(entry["name"])
        if isinstance(said, dict) and said.get("uri") == entry.get("uri") and isinstance(said.get("defaults"), dict):
            return said["defaults"]
        return None

    def said(note: str) -> None:
        if notes is not None:
            notes.append(note)

    # A line on a switch with a job (`ignore`, #266) drives no volume.
    blended = blended_channels(rig, ignore)
    out = copy.deepcopy(raw)
    # A key the format dropped (`RETIRED_META`) is not written back, and a
    # `meta` that held nothing else goes with it.
    meta = out.get("meta")
    if isinstance(meta, dict) and any(key in meta for key in RETIRED_META):
        for key in RETIRED_META:
            meta.pop(key, None)
        if not meta:
            del out["meta"]
    for channel in out.get("channels") or []:
        if not isinstance(channel, dict):
            continue
        if channel.get("chain") or any(captured_on(n) == channel.get("name") for n in new):
            channel["chain"] = fold_chain(channel.get("chain") or [], channel["name"])
        name = str(channel.get("name"))
        send = processors.get(name + SEND_SUFFIX) or {}
        right = processors.get(name + RIGHT_SEND_SUFFIX)
        sides = [send] + ([right] if isinstance(right, dict) else [])
        # Muted (#141): the sends bypassed, live by the web UI or a pedal
        # (#210). Written as `bypassed` is: `true` where it is, and `false`
        # only over a file's `true`, so an unmuted channel's file is untouched.
        # Only where the capture can say: every send of the channel read, and
        # all alike. Sends that disagree (a mute half done), or a channel the
        # agent could not mute after the start (`unsure_mute`), keep the
        # file's mute, said in `notes`, rather than a reading of half a mute.
        held = {side.get("bypassed") if isinstance(side, dict) else None for side in sides}
        reading = True if held == {True} else False if held == {False} else None
        if held == {True, False}:
            said(f"channel {name!r}: its mute is kept as the file says, since its two sends disagree "
                 "(one bypassed, one not)")
        elif reading is not None and reading != (channel.get("mute") is True) and name in unsure_mute:
            said(f"channel {name!r}: its mute is kept as the file says, since the agent could not "
                 "check or bypass its sends after the start")
        elif reading is True:
            channel["mute"] = True
        elif reading is False and channel.get("mute"):
            channel["mute"] = False
        # The send's gain moved live is the channel's level (#18). Written
        # when it differs from what the file says, as a level in dB. Not for
        # a channel a blend drives: there the gain is the pedal's position,
        # and saving it as the level would make the next blend silent at
        # every position (found by review, 2026-11-02). Nor its pan, which a
        # pedal's gains say nothing of either.
        if channel.get("name") in blended:
            continue
        gain = (send.get("parameters") or {}).get("gain") if isinstance(send, dict) else None
        if not _is_number(gain):
            continue
        # The file's level and pan as it compiles them (`_pan`), and the
        # gains that gives its sends.
        file_level, file_pan = channel.get("level", 0.0), pan_fraction(channel.get("pan", 0))
        if isinstance(right, dict):
            # Two sends (#141): the level and the pan, read back from the
            # sides' gains (`mix_of`). A pan brought back to the centre live
            # keeps both sends until the rig reloads, and is saved as no pan.
            right_gain = (right.get("parameters") or {}).get("gain")
            if not _is_number(right_gain):
                continue
            routed = _two_sends_routed(send, right)
            if routed is not None:
                # Not the two sends a pan compiles to (a live add half done
                # leaves the right one at Sushi's defaults): their gains are
                # not a channel's sides, so the file's level and pan stay.
                said(f"channel {name!r}: its level and pan are kept as the file says, since its two sends "
                     f"are not routed one channel a side ({routed})")
                continue
            if _same_gains((gain, right_gain), side_gains(file_level, file_pan)):
                continue  # moved nothing: the file stays as written (#141's review)
            level, pan = mix_of(gain, right_gain)
        elif file_pan != 0.0:
            # A file panned, its capture with one send: not a reading of the
            # mix this can take apart, so the file's level and pan stay.
            continue
        else:
            if _same_gains((gain,), (level_to_gain(file_level),)):
                continue
            level, pan = gain_to_level(gain), 0.0
        if level != file_level:
            channel["level"] = level
        if pan != file_pan:
            if pan == 0.0:
                del channel["pan"]
            else:
                channel["pan"] = pan_percent(pan)
    master = out.get("master")
    if isinstance(master, dict) and (master.get("chain") or any(captured_on(n) == MASTER for n in new)):
        master["chain"] = fold_chain(master.get("chain") or [], MASTER)
    if isinstance(master, dict):
        # The master track's gain, moved live (the web UI's master volume),
        # is the master's `level` in dB, folded as a send's gain is a
        # channel's: written when it differs from what the file says, so a
        # rig whose master was never moved keeps a file with no level. Its
        # pan and mute stay unfolded, as a channel's strip does: nothing
        # here moves them, and a file has no key for them.
        strip = processors.get(MASTER) or {}
        gain = (strip.get("parameters") or {}).get("gain") if isinstance(strip, dict) else None
        if isinstance(gain, (int, float)) and not isinstance(gain, bool):
            # Never above the master volume's top (#137): a gain read over it
            # (set beside the agent) is saved as the top, which is what the
            # file would compile to anyway.
            level = master_level(gain_to_level(gain))
            if level != master.get("level", 0.0):
                master["level"] = level
    return out


# A gain read back from Sushi is float32 (0.35 reads 0.3500000238418579), so
# a send's gain is the file's when it is within float32's step of it: an
# eighth of a millionth on gains of at most 1.
GAIN_READ_TOLERANCE = 1.2e-7


def _same_gains(read: tuple[Any, ...], compiled: tuple[float, ...]) -> bool:
    """Whether the sends' captured gains are what the file compiles to, as
    `emit` writes them (six decimals) and to float32's precision: a save
    that moved nothing then keeps the file's level and pan as written, where
    `mix_of` would read a very quiet side as another pan (-118 dB at 0.5
    came back as -119.371 hard right), or round a level finer than its
    thousandth of a dB. Pure."""
    return all(abs(float(r) - round(float(c), 6)) <= GAIN_READ_TOLERANCE for r, c in zip(read, compiled))


def _two_sends_routed(left: dict[str, Any], right: dict[str, Any]) -> str | None:
    """None when a captured left and right send are routed as a panned
    channel compiles them (one channel wide each, 0 to 0 and 1 to 1);
    otherwise what is not, in a few words. A routing the capture does not
    hold is not that routing. Pure."""
    wanted = ((left, {"channel_count": send_channel(1), "start_channel": 0.0, "dest_channel": 0.0}, "left"),
              (right, {"channel_count": send_channel(1), "start_channel": send_channel(1),
                       "dest_channel": send_channel(1)}, "right"))
    for side, routing, which in wanted:
        held = side.get("parameters") or {}
        for key, value in routing.items():
            got = held.get(key)
            if not _is_number(got) or abs(float(got) - value) > GAIN_READ_TOLERANCE:
                shown = "not read" if not _is_number(got) else f"{round(float(got) * SEND_CHANNELS, 2):g}"
                return f"the {which} send's {key} is {shown}, not {round(value * SEND_CHANNELS):g}"
    return None


def pin_monitor_path(config: dict[str, Any]) -> dict[str, Any]:
    """Each send last in its chain, and the return first in the master and
    the limiter last (#137).

    A gRPC client can move any processor and a capture saves the order it finds,
    and `emit` appends a plugin the capture does not mention at the end of its
    chain. Any of those can leave a send part way up a chain, which feeds the
    monitors from the middle of it: the player hears the guitar without its
    delay while the stem has it. Neither position is a tone decision anyone
    made, so the order around them is kept and they are not. Done on the
    emitted config, after every reordering, so nothing can come after it.
    """
    for track in config["tracks"]:
        # Each copy to stereo straight after its plugin (`stereo.pin_copies`),
        # for the same reason: a capture's order or emit's appending can put
        # it anywhere, and anywhere else is a silent right channel.
        plugins = track["plugins"] = stereo.pin_copies(track["plugins"])
        if track["name"] == MASTER:
            track["plugins"] = (
                [p for p in plugins if p["name"] == RETURN]
                + [p for p in plugins if p["name"] not in (RETURN, LIMITER)]
                + [p for p in plugins if p["name"] == LIMITER]
            )
        else:
            # A panned channel's two (#141), the left's first.
            sends = channel_sends(track["name"], True)
            track["plugins"] = (
                [p for p in plugins if p["name"] not in sends]
                + [p for s in sends for p in plugins if p["name"] == s]
            )
    return config


def emit_rig(
    rig: Rig, captured: dict[str, Any] | None = None,
    controller: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """The Sushi config for `rig`, with any captured state folded in, and
    its MIDI map compiled for `controller`. A rig with a MIDI map and no
    controller is refused: its controls cannot be resolved to anything Sushi
    can hear, and a config written without its pedals would run silently
    without them."""
    if rig.midi is not None and controller is None:
        raise RigFileError([
            f"the rig's MIDI map is written for controller {rig.midi.controller!r}, and no "
            "controller was given: the machine file says what its controls send"
        ])
    spec, fixed = compile_rig(rig, controller)
    return emit_compiled(rig, spec, fixed, captured)


def emit_compiled(
    rig: Rig, spec: RigSpec, fixed: dict[str, Any], captured: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """`emit_rig`'s second half, for a caller that already compiled the rig
    (`prepare_rig` compiles once for the patchbay and the config)."""
    from .emit import emit

    jobs = frozenset(i["control"] for i in fixed.get("ignored") or ())
    state = merged_state(fixed, captured, blended_channels(rig, jobs))
    problems = [
        problem for channel in rig.channels
        for problem in _strip_problems(
            f"channel {channel.name!r}",
            (state["processors"].get(channel.name) or {}).get("parameters") or {},
        )
    ]
    if problems:
        # A capture can carry a strip moved live, which the file never had.
        raise RigFileError(problems)
    bindings = fixed.get("agent")
    config = pin_monitor_path(emit(spec, state))
    if rig.amp:
        config["_amp"] = copy.deepcopy(rig.amp)
        # A channel on the shared amp's input with `amp: none` (Sonny,
        # 24 Dec) takes it dry. Absent when none does, so every rig without
        # one compiles as it always has.
        from .amp import DRY_KEY, shared_role

        dry = [c.name for c in rig.channels if c.no_amp and c.input == shared_role(rig.amp)]
        if dry:
            config[DRY_KEY] = dry
    amped = [c for c in rig.channels if c.amp is not None]
    if amped:
        # Each channel's own amp (#128), in channel order: its place in the
        # list is its OSC port's (`amp.channel_osc_port`). Absent with none,
        # so a rig without channel amps compiles as it always has.
        from .amp import AMPS_KEY, channel_amp

        config[AMPS_KEY] = [channel_amp(c.name, i, c.amp) for i, c in enumerate(amped)]
    if rig.visualiser:
        config[VISUALISER] = copy.deepcopy(rig.visualiser)
    if bindings:
        # What the agent serves: Sushi ignores an underscored key, as it does
        # `_amp` and `_meta`, and `up` leaves nothing of the map unrecorded.
        config[AGENT_BINDINGS] = bindings
    if rig.midi is not None:
        # Only with a map: a config with none, nothing of it for Sushi or the
        # agent, is a rig that needs no pedal (`midi_listener.plan_for`).
        meta = config.get("_meta") if isinstance(config.get("_meta"), dict) else {}
        config["_meta"] = {**meta, MIDI_CONTROLLER: rig.midi.controller,
                           **({MIDI_IGNORED: [i["warning"] for i in fixed["ignored"]]}
                              if fixed.get("ignored") else {})}
    if fixed.get("limited"):
        # Only where a limit held something (#178), so every rig inside its
        # limits compiles exactly as before.
        meta = config.get("_meta") if isinstance(config.get("_meta"), dict) else {}
        config["_meta"] = {**meta, LIMITED: list(fixed["limited"])}
    if fixed.get("instruments"):
        # Which of Sushi's MIDI inputs each synth channel's instrument is on
        # (#286), for the listener to link it and say it missing.
        meta = config.get("_meta") if isinstance(config.get("_meta"), dict) else {}
        config["_meta"] = {**meta, MIDI_INSTRUMENTS: dict(fixed["instruments"])}
    # Which machine roles each track is wired to (#93). Sushi never sees them
    # (`TrackSpec.to_sushi` leaves them out) and only the patchbay does, so
    # without this a live switch between two rigs that differ only in a
    # channel's input could not tell, and would keep playing the old input
    # through the next rig's chain. Underscored, so Sushi ignores it as it
    # ignores `_amp`.
    config[WIRING] = {track.name: {"source": track.source, "sink": track.sink} for track in spec.tracks}
    return config


def heard(config: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    """What the monitors hear, as configs Sushi's offline frontend can render.

    The offline frontend has one stereo bus, so the stems — each channel's own
    output — are left out, and only the master on bus 0 is rendered. That loses
    nothing about the sound: the send is the channel exactly, sample for sample
    (test_send_return.py). One config for a one-channel rig, named after it; one
    per channel otherwise, named `<rig>.<channel>`. Each is `render._alone`'s
    cut of that channel — the names and the cut `render.channels_of` gives a v1
    config — with the master put back. The names are the rig's own references,
    `config/sound/<name>.yaml` (`render.rig_channels`, `nulltest --all`); it
    used to be checked against its v1 config's, until the compiler's copies to
    stereo (stereo.py, 2026-11-02) made the two sound different, and the v1
    config's are `<name>.v1-mono.yaml` now.
    """
    from .render import _alone

    name = (config.get("_meta") or {}).get("name", "rig")
    master = next(t for t in config["tracks"] if t["name"] == MASTER)
    # The guitar's tuner (#58) reaches no output, so it is no part of what
    # the monitors hear, and is not rendered.
    # A recording group (#400) is heard as the channels in it: each channel's
    # view keeps the group its sends reach, ahead of the master, with no stem.
    groups = {t["name"]: t for t in config["tracks"] if is_group_track(t)}
    channels = [t for t in config["tracks"]
                if t["name"] != MASTER and not is_tuner_track(t) and t["name"] not in groups]
    destinations = {e["processor"]: (e.get("properties") or {}).get("destination_name")
                    for e in config.get("initial_state", []) if isinstance(e, dict)}
    views = []
    for track in channels:
        view = _alone(config, track)
        view["tracks"][0]["outputs"] = []
        reached = {destinations.get(p["name"]) for p in track["plugins"]}
        for group in groups.values():
            if group["plugins"][0]["name"] in reached:
                view["tracks"].append({**copy.deepcopy(group), "outputs": []})
        view["tracks"].append(copy.deepcopy(master))
        kept = {t["name"] for t in view["tracks"]} | {
            p["name"] for t in view["tracks"] for p in t["plugins"]
        }
        view["initial_state"] = [
            e for e in config.get("initial_state", []) if e["processor"] in kept
        ]
        views.append((name if len(channels) == 1 else f"{name}.{track['name']}", view))
    return views


# =========================================================================== #
# Switching rigs live (#93): the difference between two compiled rigs
# =========================================================================== #
#
# A switch between songs by restarting Sushi costs about five seconds of
# silence. `diff` says how to get from the running rig to the next one through
# the agent's live operations instead (`/live/remove`, `/live/add`,
# `/live/move`, `/live/parameter`, `/live/bypass`), or why that cannot be done
# and a restart is needed. It decides; the agent applies, verifies, and
# restarts when told to or when anything goes wrong.
#
# The contract is that a live switch leaves the rig as `up` of the next rig
# would: the same processors in the same order, each with the next rig's
# settings. What the live operations cannot reach is a restart, named, never
# an approximation.
#
# NOT RUN AGAINST A LIVE SUSHI, and not heard (2026-11-02). What the plan
# relies on about Sushi 1.3.0 that has not been observed, each a guess:
#
# - A processor whose `initial_state` entry says nothing of `bypassed` loads
#   un-bypassed. (`emit` has always written none for such a one.)
# - A processor added live starts at the plugin's defaults, the same values
#   a config load gives it, so a replaced processor is the restarted one;
#   and so the values the agent reads straight after a live add are the
#   defaults a save compares with (`added_entry`, #32), and it starts
#   un-bypassed.
# - A processor deleted live frees its name at once, for an add straight
#   after under the same name (a replacement).
# - A cc_mapping is bound to the processor when the config loads, so one
#   removed and added again is no longer driven by its pedal (`midi_target`).
# - cc_mappings cannot be set live by anything this tool has run. elkpy
#   1.3.0 has `MidiController.connect_cc_to_parameter` and `disconnect_cc`
#   (the ConnectCCToParameter RPC), which look like a live way; they are
#   unverified, so a difference in cc_mappings is a restart until they are.
# - A track's strip is at `UNITY_STRIP` when the config sets none (a send's
#   gain at 0 dB is read from send_plugin.cpp; the strip is not).
#
# The live calls the agent makes for each step carry their own unverified
# list in live.py (placing an add, the session read, the read-back).
#
# The amp is the one part of a rig outside Sushi (amp.py). Its parameters
# are set live, over Carla's OSC, by the call `POST /amp/parameter` makes
# (`amp` steps); its model is loaded only when Carla starts, and Carla is
# started, and the patchbay wired through it, only with the rig, so a model
# or an amp present in one rig and not the other stays a restart. What a
# parameter is at in Carla cannot be read back: an `amp` step is compared
# with what the agent last sent, never with what Carla holds.

# Below float32's resolution on 0..1 (about 6e-8) and the six decimals a rig
# file holds, so a value read back from Sushi that only carries float32 noise
# is not sent again, and any value a rig file can state differently is.
SET_TOLERANCE = 5e-7

# Why a switch needs a restart, by code: what the answer and the log carry.
RESTART_REASONS = {
    "unreadable": "a config is not a compiled rig this tool can compare",
    "host": "the host config (sample rate, MIDI inputs) is read only when Sushi starts",
    # elkpy's connect_cc_to_parameter may make this live; unverified, see above.
    "midi": "Sushi's midi section (cc_mappings) is loaded only with the config",
    "midi_unconfirmed": "a live change to Sushi's CC mappings failed, and what Sushi holds now is not known",
    "config_section": "a section of the config the live operations do not reach differs",
    "amp": "the amp's model differs, or one rig has an amp and the other not: Carla loads a model "
           "only when it starts, and is started, with the patchbay wired through it, only with the rig",
    "wiring": "a channel's input or the master's output is another role, which only the patchbay wires",
    "wiring_unknown": "a config does not say which roles its tracks are wired to (compiled before #93)",
    "track_added": "a track would be added that is not a channel being added live (`add_tracks`): the "
                   "live operations make no other track",
    "track_removed": "a track would be removed: the live operations remove no tracks",
    "track_order": "the tracks are in another order, which Sushi takes only at load",
    "track": "a track's channels, inputs or outputs differ, which Sushi takes only at load",
    "protected": "a send, the master's return or its limiter would have to be added, removed or replaced "
                 "(a rig running from before the limiter, #137, gets it on a restart)",
    "plugin_type": "a plugin to add is not LV2, the only kind the live add makes",
    "program": "a program would have to be set, and no live operation sets one",
    "properties": "a property would have to be set, and no live operation sets it (a channel's send "
                  "pointed at another recording group's return, or the master's, is a `move_group`)",
    "parameter_default": "a parameter the next rig leaves at its default, whose default is not known",
    "midi_target": "a processor a cc_mapping drives would be replaced, and the mapping is bound at load",
    "drifted": "the running rig is no longer what its config says, so a plan made from it would be wrong",
    "stereo": "a plugin has a copy to stereo in one rig and not the other (plugin-ports.txt changed between them)",
    "stereo_missing": "the running rig was compiled before the copies to stereo existed, so a restart adds them",
    "channel_amp": "a channel added live on the amp's input would have to be wired through the amp, which only "
                   "a start wires (#128 part 4)",
    "shared_input": "a channel added live would play from an input a running channel plays from: a track made "
                    "live reaches the mix one chunk (64 samples) late, so the two would sum as a comb filter "
                    "until the next start, which builds them together",
}

# The settings of the compiler's own processors that the next rig may leave
# unstated, and what Sushi has them at then: a track's strip at unity, and a
# send's gain at 0 dB (send_plugin.cpp's default, as `compile_rig` relies on).
_KNOWN_DEFAULTS = {"track": UNITY_STRIP, SEND_UID: {"gain": level_to_gain(0.0)}, RETURN_UID: {}}


@dataclass(frozen=True)
class SwitchStep:
    """One live operation, in the words of the route that makes it: `args` is
    that route's body (an add's `before` is the processor it goes in front of,
    None for the back of the chain, which is Sushi's own way of placing one)."""

    op: str
    args: dict[str, Any]

    def as_dict(self) -> dict[str, Any]:
        return {"op": self.op, **self.args}


@dataclass(frozen=True)
class SwitchPlan:
    """The steps that take the running rig to the next one, in order (see
    `diff` for why that order)."""

    steps: tuple[SwitchStep, ...]

    def counts(self) -> dict[str, int]:
        found: dict[str, int] = {}
        for step in self.steps:
            found[step.op] = found.get(step.op, 0) + 1
        return found


@dataclass(frozen=True)
class RestartReason:
    code: str  # a key of RESTART_REASONS
    detail: str

    def as_dict(self) -> dict[str, str]:
        return {"code": self.code, "detail": self.detail}


@dataclass(frozen=True)
class NeedsRestart:
    """Every reason the switch cannot be made live, not the first: a player
    told "the amp differs" and then, after fixing that, "and a track" has been
    told one at a time what could have been said at once."""

    reasons: tuple[RestartReason, ...]

    @property
    def codes(self) -> list[str]:
        return [reason.code for reason in self.reasons]


def _identity(plugin: dict[str, Any]) -> tuple[Any, ...]:
    """Which plugin a processor is: the same name over another plugin is a
    different processor, and is replaced rather than retuned."""
    return (plugin.get("type"), plugin.get("uri"), plugin.get("uid"), plugin.get("path"))


def _close(a: Any, b: Any) -> bool:
    numbers = all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in (a, b))
    return numbers and abs(a - b) <= SET_TOLERANCE


def _amp_plan(
    amp_r: Any, amp_n: Any, sent: dict[str, Any] | None, *, off: bool = False, root: Path | None = None,
) -> tuple[list[SwitchStep], list[RestartReason]]:
    """The `amp` steps that set the next rig's amp parameters, or the reasons
    the amp needs a restart. Pure, but for reading where a model is (`root`).

    `off` is a run with no amp at all (`up --no-amp`): nothing about either
    `_amp` matters then, since no Carla is running and a restart into the
    next rig would start none (`restart_arguments` keeps the choice), so it
    is neither a step nor a reason.

    The model is compared as a file, with `amp_live.same_model` from `root`
    when one is given: one `.nam` written as a relative and an absolute path
    is the same model. Without a root, as written.

    `sent` is what the agent last sent Carla for each parameter (None where
    it has sent nothing), from the live reading; without one, the running
    rig's `_amp` stands for it, as its config stands for Sushi's values. Each
    stated parameter of the next rig is sent where it differs from that; one
    the next rig leaves unstated, which the running rig did set, is a restart:
    the plugin's own default is known only to the plugin, as with a Sushi
    parameter left at its default (`parameter_default`). Values are clamped as
    `amp.clamp` clamps what is sent, so a value outside the range is a step to
    its end, and one that is not a number is a restart rather than a guess.
    """
    from .amp import PARAMETER_INDEX, AmpError, clamp

    if off or (amp_r is None and amp_n is None):
        return [], []
    if amp_r is None or amp_n is None:
        which = "the next rig has an amp and the running one has none" if amp_r is None \
            else "the running rig has an amp and the next has none"
        return [], [RestartReason("amp", which)]
    if not isinstance(amp_r, dict) or not isinstance(amp_n, dict):
        return [], [RestartReason("amp", "an _amp section is not a mapping")]
    shape_r = {k: v for k, v in amp_r.items() if k != "parameters"}
    shape_n = {k: v for k, v in amp_n.items() if k != "parameters"}
    if root is not None and "model" in shape_r and "model" in shape_n:
        from .amp_live import same_model

        if same_model(shape_r["model"], shape_n["model"], root):
            shape_n["model"] = shape_r["model"]
    if shape_r != shape_n:
        keys = sorted(k for k in set(shape_r) | set(shape_n) if shape_r.get(k) != shape_n.get(k))
        said = ", ".join(f"{k} {shape_r.get(k)!r} becomes {shape_n.get(k)!r}" for k in keys)
        return [], [RestartReason("amp", f"the amp's {said}")]
    will = amp_n.get("parameters") or {}
    was = amp_r.get("parameters") or {}
    if not isinstance(will, dict) or not isinstance(was, dict):
        return [], [RestartReason("amp", "an _amp section's parameters are not a mapping")]

    reasons: list[RestartReason] = []
    targets: dict[str, float] = {}
    for name, value in will.items():
        if name not in PARAMETER_INDEX:
            reasons.append(RestartReason("amp", f"the next rig sets amp parameter {name!r}, which the amp does not have"))
            continue
        try:
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise AmpError(f"{name} is {value!r}")
            targets[name] = clamp(name, value)
        except AmpError as exc:
            reasons.append(RestartReason("amp", f"the next rig's amp {exc}, not a value to send"))
    if sent is None:
        current: dict[str, Any] = {}
        for name, value in was.items():
            try:
                current[name] = clamp(name, value) if name in PARAMETER_INDEX else None
            except (AmpError, TypeError, ValueError):
                current[name] = None
    else:
        current = dict(sent)
    steps: list[SwitchStep] = []
    for name in PARAMETER_INDEX:  # Carla's order, so a plan reads the same each time
        now = current.get(name)
        if name not in will:
            if now is not None:
                reasons.append(RestartReason(
                    "amp", f"the next rig leaves amp parameter {name} unstated, and its default is known "
                           "only to the plugin"))
            continue
        if name in targets and not _close(now, targets[name]):
            steps.append(SwitchStep("amp", {"name": name, "value": targets[name]}))
    return ([], reasons) if reasons else (steps, [])


def _channel_amps_plan(
    running: dict[str, Any], next_config: dict[str, Any], sent: dict[str, Any] | None, *,
    off: bool = False, root: Path | None = None,
) -> tuple[list[SwitchStep], list[RestartReason]]:
    """The `channel_amp` steps that set each channel amp's parameters for the
    next rig, or the reasons it needs a restart (#128 part 4). Pure, but for
    reading where a model is (`root`), as `_amp_plan`.

    Which channels have an amp of their own, and which take the shared amp's
    socket dry (`_amp_dry`), are the patchbay's and the rig's set of Carla
    processes, both made at the start: any change to either is a restart,
    each said. A channel amp in both rigs is `_amp_plan`'s, with the
    channel's own Carla: a parameter is a step, anything else about it (its
    model, its engine, port or client) a restart. `sent` is what the agent
    last sent each (`{channel: {"parameters": ...}}`), from the live
    reading; without it, the running config stands for it. `off` is a run
    with no amp at all, where nothing about any amp matters."""
    from .amp import AMPS_KEY, DRY_KEY

    if off:
        return [], []
    reasons: list[RestartReason] = []
    if (running.get(DRY_KEY) or []) != (next_config.get(DRY_KEY) or []):
        reasons.append(RestartReason("amp", (
            f"the channels that take the shared amp's socket dry are {running.get(DRY_KEY) or []} and "
            f"{next_config.get(DRY_KEY) or []} in the next rig, and which links go through a NAM is the "
            "patchbay's, loaded with the rig")))

    def entries(config: dict[str, Any]) -> dict[str, Any] | None:
        found = config.get(AMPS_KEY)
        if found is None:
            return {}
        if not isinstance(found, list):
            return None
        return {e.get("channel"): e for e in found if isinstance(e, dict)}

    was, will = entries(running), entries(next_config)
    if was is None or will is None:
        return [], reasons + [RestartReason("amp", "an _amps section is not a list")]
    for channel in [c for c in will if c not in was]:
        reasons.append(RestartReason("amp", f"channel {channel} has an amp of its own in the next rig, "
                                            "a Carla that is started with the rig"))
    for channel in [c for c in was if c not in will]:
        reasons.append(RestartReason("amp", f"channel {channel} has no amp of its own in the next rig, and its "
                                            "Carla and links are the rig's, made at the start"))
    steps: list[SwitchStep] = []
    for channel in [c for c in will if c in was]:
        live_sent = (sent or {}).get(channel) if sent is not None else None
        own_steps, own_reasons = _amp_plan(
            was[channel], will[channel],
            live_sent.get("parameters") if isinstance(live_sent, dict) else None, root=root)
        reasons.extend(RestartReason(r.code, f"channel {channel}'s own amp: {r.detail}") for r in own_reasons)
        steps.extend(SwitchStep("channel_amp", {"channel": channel, **step.args}) for step in own_steps)
    return ([], reasons) if reasons else (steps, [])


def _cc_targets(midi: Any) -> set[str]:
    """Every processor Sushi's midi section names, cc_mappings above all:
    a mapping is bound to the processor when the config loads (a guess about
    Sushi 1.3.0; its source was not read for it), so one that is removed and
    added again live would no longer be driven by its pedal."""
    names: set[str] = set()
    for entries in (midi or {}).values() if isinstance(midi, dict) else ():
        for entry in entries if isinstance(entries, list) else ():
            if isinstance(entry, dict):
                for key in ("plugin_name", "processor"):
                    if isinstance(entry.get(key), str):
                        names.add(entry[key])
    return names


def _returns(tracks: dict[str, Any]) -> set[str]:
    """Every return in a compiled rig, by name: the master's and each
    recording group's (#400), the only processors a send may point at."""
    return {p.get("name") for t in tracks.values() for p in t.get("plugins") or []
            if isinstance(p, dict) and p.get("uid") == RETURN_UID}


def _group_move(track: str, name: str, plugin: dict[str, Any], was: dict[str, Any], will: dict[str, Any],
                returns: set[str], chain: list[dict[str, Any]]) -> str | None:
    """The return a channel's send moves to, where its only change of
    property is that (`move_group`), or None. A channel's send is one of
    `channel_sends(track)`, by Sushi's uid, on the channel's own track,
    which holds no return (`chain`, the track's processors in both rigs): a
    group's track and the master's each hold one. The return it leaves and
    the one it goes to are both in the running rig and the next (`returns`).
    A group's own send, a send to anything that is not a return, or any
    other property is not a move: that stays a restart."""
    if plugin.get("uid") != SEND_UID or name not in channel_sends(track, True):
        return None
    if any(p.get("uid") == RETURN_UID for p in chain):
        return None
    before, after = was.get("properties") or {}, will.get("properties") or {}
    if set(before) != {"destination_name"} or set(after) != {"destination_name"}:
        return None
    source, target = before["destination_name"], after["destination_name"]
    if source == target or source not in returns or target not in returns:
        return None
    return target


def diff(
    running: dict[str, Any], next_config: dict[str, Any], live: dict[str, Any] | None = None,
    *, root: Path | None = None, amp_off: bool = False, remove_tracks: Collection[str] = (),
    add_tracks: Collection[str] = (),
) -> SwitchPlan | NeedsRestart:
    """How to turn the running rig into the next one live, or why not. Pure.

    `running` and `next_config` are compiled configs (`emit_compiled`'s). With
    `live`, a reading of the running rig as `live.capture` gives it, the plan
    is made against what the rig holds rather than what its config said: its
    chains must still be the config's (or the plan would move and place by
    positions that are not there: `drifted`), and a parameter or bypass is
    compared with the value Sushi reports, so a knob turned during the last
    song is put where the next rig says rather than left, which verification
    would then refuse. Its `amp`, `{"parameters": {name: value or None}}`, is
    what the agent last sent Carla, which is all that can be known of the amp
    (amp.py); without it, the running rig's `_amp` stands for that.
    `amp_off` is a run with no amp (`--no-amp`), where neither rig's `_amp`
    matters. `root` is where a relative model path is read from, so a model is
    compared as the file it names (`_amp_plan`).

    `remove_tracks` names channel tracks the caller means to take out (a
    channel removed from the running rig, #190): one the next rig lacks is a
    `remove_track` step, its processors (its send among them) going with it,
    rather than the `track_removed` restart every other missing track is.
    Never the master. Every other rule still holds of the tracks that stay:
    a channel removed in front of another moves that one's engine input
    (`track`), which is a restart. A rig switch passes none, so no switch
    between two rigs removes a track live. A collection of names, never one
    name as a bare `str` (`TypeError`), whose letters would each be a name.

    `add_tracks` names channel tracks the caller means to put in (a channel
    added to the running rig, #400): one the next rig has and the running
    rig lacks is an `add_track` step (`_track_added`), the track built whole
    in one step, its chain, its sends, their destination and every value
    the next rig states for them, rather than the `track_added` restart
    every other new track is. Never the master, a recording group's track
    or the tuner's. The rest must stay as it is, as with `remove_tracks`:
    another track that moves (a channel's engine input or stem) is `track`,
    a MIDI section that differs by more than the added and removed tracks'
    own `track_connections` is `midi`, and Sushi's host config (the MIDI
    inputs it opens) is read only at the start, so a synth channel on an
    instrument the running rig has no input for is `host`. A channel on
    the amp's input while the amp runs is `channel_amp`: the amp's
    patchbay wires it at the start. One on an input a running channel plays
    from (its role, or an engine input) is `shared_input`: the blend would
    sum a chunk apart, a comb filter, until the next start (#428's review,
    M2). Sushi appends a track made live after
    the master, so until the next start such a channel reaches its return
    one chunk (64 samples) later than the others (ADR-0002); the next start
    builds it in the file's order.

    A processor survives the switch when the next rig has one of the same
    name, on the same track, of the same plugin. Its parameters and bypass are
    set where they differ. It is replaced (removed, then added fresh) where
    the next rig leaves at the plugin's default something the running rig set
    -- a parameter, a program, a property -- because a plugin's defaults are
    known only to the plugin and a fresh one is the only way to them. Every
    other processor is removed or added.

    The order of the steps, and why it is safe:

    1. **Bypass on**, for processors that stay and are off in the next rig: a
       pedal the next rig does not use goes quiet before anything around it
       changes, so it is never heard part-way between two settings.
    1a. **Group moves** (`move_group`, #400): a channel whose sends point
       at another recording group's return, or at the master's, in the next
       rig, its sends moved together, one step a channel, each send pointed
       as it plays (`live.move_live_sends`, which says why that is safe on
       Sushi 1.3.0): the master does not change, and each group's stem is
       cut, so the agent refuses a switch with one while a take records
       (`take_running`). Here, after the bypasses that go on; not
       structural, so not in the master's dip (`ramp.STRUCTURAL`). Adding,
       removing or renaming a group adds or removes a track, and is a
       restart (`track_added`, `track_removed`).
    1b. **Tracks removed** (`remove_tracks`), each whole, before anything
       else changes shape. Each ramps its own sends out first
       (`live.remove_live_track`), so no dip of the master goes round it.
    2. **Removes.** Sushi's processor names are one namespace, tracks
       included, so a replaced processor, or one moving to another track, can
       be created only once the old one is gone; and every move after this is
       through a shorter chain.
    3. **Moves**, survivors only: each chain's survivors are put in the next
       rig's order by single steps, each a swap of two neighbours that are
       out of order, so the count is the fewest possible (the inversions). A
       send is last and the master's return first in every compiled chain, so
       neither is ever one of an out-of-order pair, and `decide_move` would
       refuse to swap either anyway.
    4. **Adds**, each chain from its end backwards, each in front of the
       processor that follows it in the next rig: that one is a survivor, now
       in order, or was added just before, so it is there; and on a channel
       the send is always last, so nothing is ever added behind it. No
       added processor needs a move.
    5. **Each add is followed at once by bypassing what it added**, so a
       fresh processor is not heard at the plugin's defaults while its
       parameters are set; it comes in at step 7 if the next rig has it on.
       Explicit either way, so nothing depends on whether Sushi creates a
       processor bypassed or not.
    6. **Parameters**, after the adds, since a parameter can be set only on a
       processor that exists; every stated one for an added processor (fresh
       ones are at the plugin's defaults), the ones that differ otherwise.
       Then **the amp's parameters** (`amp` steps, `_amp_plan`), the ones that
       differ from what was last sent Carla, in Carla's parameter order.
    6a. **Tracks added** (`add_tracks`), each whole, after the chains of
       the tracks that stay are the next rig's and before their parameters:
       a track comes in by its own sends' ramp (`live.add_live_track`), so,
       like a removal, it is never inside the master's dip.
    7. **Bypass off** last: a pedal comes in only once its parameters are the
       next rig's.

    What a restart is needed for is `RESTART_REASONS`; every reason found is
    returned, not the first.

    Not covered, and said rather than guessed at: a plugin's parameter
    neither rig's file states keeps whatever the running rig has (a restart
    would give the plugin's default, which only the plugin knows), which
    only matters for one turned live -- the strips and the sends, whose
    defaults are known, are put back to them; and a processor neither file
    states a bypass for is taken to load un-bypassed, which is what `emit`
    assumes in writing none (a guess about Sushi: see the list above this
    section).
    """
    for named, value in (("remove_tracks", remove_tracks), ("add_tracks", add_tracks)):
        if isinstance(value, (str, bytes)):
            raise TypeError(f"{named} is a collection of track names, not one name: {value!r}")
    remove_tracks = frozenset(remove_tracks)
    add_tracks = frozenset(add_tracks)
    reasons: list[RestartReason] = []

    def need(code: str, detail: str) -> None:
        reasons.append(RestartReason(code, detail))

    tracks_r, tracks_n = running.get("tracks"), next_config.get("tracks")
    if not isinstance(tracks_r, list) or not isinstance(tracks_n, list):
        return NeedsRestart((RestartReason("unreadable", "a config has no list of tracks"),))

    # -- what Sushi takes only at load, and what the agent cannot reach -------
    handled = {"tracks", "initial_state", "host_config", "midi", "_amp", WIRING,
               "_meta", AGENT_BINDINGS, MIDI_UNCONFIRMED, VISUALISER, "_amps", "_amp_dry"}
    if running.get("host_config") != next_config.get("host_config"):
        need("host", f"host config {running.get('host_config')} is {next_config.get('host_config')} in the next rig")
    # A track taken out or put in whole takes its own keyboard connections
    # with it (#286's `track_connections`), which its step makes or Sushi's
    # delete_track lets go: the rest of the section must be the same.
    own = frozenset(n for n in remove_tracks | add_tracks if n != MASTER)
    if _midi_without(running.get("midi"), own) != _midi_without(next_config.get("midi"), own):
        need("midi", "the cc_mappings (Sushi's midi section) differ, and Sushi loads them only with the config")
    if running.get(MIDI_UNCONFIRMED):
        need("midi_unconfirmed", f"the running rig's CC mappings are not known: {running[MIDI_UNCONFIRMED]}")
    for key in sorted((set(running) | set(next_config)) - handled):
        # `_meta` is provenance and `_midi_agent` is the agent's own listener,
        # which follows the next rig on its own, and `_visualiser` the page's
        # (#229), read from the running config; anything else unknown is
        # refused rather than assumed harmless.
        if running.get(key) != next_config.get(key):
            need("config_section", f"{key!r} differs")
    amp_steps, amp_reasons = _amp_plan(
        running.get("_amp") or None, next_config.get("_amp") or None,
        ((live or {}).get("amp") or {}).get("parameters") if live is not None and "amp" in live else None,
        off=amp_off, root=root)
    reasons.extend(amp_reasons)
    channel_amp_steps, channel_amp_reasons = _channel_amps_plan(
        running, next_config, (live or {}).get("channel_amps") if live is not None else None,
        off=amp_off, root=root)
    amp_steps = amp_steps + channel_amp_steps
    reasons.extend(channel_amp_reasons)
    wiring_r, wiring_n = running.get(WIRING), next_config.get(WIRING)
    if not isinstance(wiring_r, dict) or not isinstance(wiring_n, dict):
        which = "the running rig's" if not isinstance(wiring_r, dict) else "the next rig's"
        need("wiring_unknown", f"{which} config does not say which roles its tracks are wired to")
    elif wiring_r != wiring_n:
        changed = sorted(n for n in set(wiring_r) & set(wiring_n) if wiring_r[n] != wiring_n[n])
        if changed:
            need("wiring", f"{', '.join(changed)} {'is' if len(changed) == 1 else 'are'} wired to other roles")

    # -- tracks ----------------------------------------------------------------
    by_track_r = {t.get("name"): t for t in tracks_r if isinstance(t, dict)}
    by_track_n = {t.get("name"): t for t in tracks_n if isinstance(t, dict)}
    order_r = [t.get("name") for t in tracks_r if isinstance(t, dict)]
    order_n = [t.get("name") for t in tracks_n if isinstance(t, dict)]
    wiring_of = wiring_n if isinstance(wiring_n, dict) else {}
    tracks_added = [name for name in order_n if name not in by_track_r and name in add_tracks
                    and _addable_track(by_track_n[name])]
    for name in order_n:
        if name not in by_track_r and name not in tracks_added:
            need("track_added", f"track {name!r}")
    wired_r = wiring_r if isinstance(wiring_r, dict) else {}
    for name in tracks_added:
        source = (wiring_of.get(name) or {}).get("source") if isinstance(wiring_of.get(name), dict) else None
        if _amp_runs(running, next_config, amp_off) and source == _amp_role(next_config):
            need("channel_amp", f"channel {name!r} is on {source}, which the amp is wired in front of")
        # A blend (two channels on one input) made live: the new one a chunk
        # behind the one playing, summed into a notch near 375 Hz at 48 kHz
        # (#428's review, M2). A restart builds the two in step.
        inputs = _engine_inputs(by_track_n[name])
        for other in order_r:
            # The tuner's track reads its input and plays nothing into the mix.
            if other in (name, MASTER, TUNER_TRACK) or other not in by_track_n:
                continue
            theirs = (wired_r.get(other) or {}).get("source") if isinstance(wired_r.get(other), dict) else None
            if (source and theirs == source) or inputs & _engine_inputs(by_track_r[other]):
                on = f"{source}" if source and theirs == source else "the same Sushi input"
                need("shared_input", f"channel {name!r} plays from {on}, as {other!r} does: added live it "
                                     f"would reach the mix 64 samples after {other!r}, and the two would sum "
                                     "as a comb filter (its first notch near 375 Hz at 48 kHz) until the "
                                     "next start; a restart builds them together")
                break
    gone = [name for name in order_r if name not in by_track_n and name in remove_tracks and name != MASTER]
    for name in order_r:
        if name not in by_track_n and name not in gone:
            need("track_removed", f"track {name!r}")
    common = [n for n in order_n if n in by_track_r]
    if [n for n in order_r if n in by_track_n] != common:
        need("track_order", f"{[n for n in order_r if n in by_track_n]} becomes {common}")
    for name in common:
        shape_r = {k: v for k, v in by_track_r[name].items() if k != "plugins"}
        shape_n = {k: v for k, v in by_track_n[name].items() if k != "plugins"}
        if shape_r != shape_n:
            keys = sorted(k for k in set(shape_r) | set(shape_n) if shape_r.get(k) != shape_n.get(k))
            need("track", f"track {name!r}: {', '.join(keys)} differ")

    # -- the live reading, if there is one, must be the running config --------
    if live is not None:
        chains_live = live.get("tracks") or {}
        chains_cfg = {n: [p.get("name") for p in t.get("plugins") or []] for n, t in by_track_r.items()}
        if chains_live != chains_cfg:
            off = sorted(n for n in set(chains_live) | set(chains_cfg)
                         if chains_live.get(n) != chains_cfg.get(n))
            need("drifted", "the chains of " + ", ".join(
                f"{n!r} are {chains_live.get(n)}, the config says {chains_cfg.get(n)}" for n in off))

    if reasons and any(r.code in ("track_added", "track_removed", "track_order", "drifted") for r in reasons):
        # The processors below are compared track by track; with the tracks
        # themselves different, what that would find is noise.
        return NeedsRestart(tuple(reasons))

    # -- processors --------------------------------------------------------------
    from .live import protected_processor

    # The copies to stereo (`stereo.py`) are planned with their plugins, not
    # as processors: each chain is compared without them, an add says which
    # copy goes in with its plugin, and the agent's remove and move take a
    # plugin's copy with it. So the plan below never names a copy.
    def chains(tracks: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
        return {n: stereo.strip_copies([p for p in (t.get("plugins") or []) if isinstance(p, dict)])
                for n, t in tracks.items()}

    def copied(tracks: dict[str, Any]) -> set[str]:
        return {stereo.source_of(p["name"]) for t in tracks.values() for p in (t.get("plugins") or [])
                if isinstance(p, dict) and stereo.is_copy(str(p.get("name", "")), p.get("uid"))}

    # A track taken out whole (`remove_tracks`) takes its processors with it:
    # none of them is compared, removed or kept on its own. One put in whole
    # (`add_tracks`) brings its own, set by its step (`_track_added`).
    staying_r = {n: t for n, t in by_track_r.items() if n not in gone}
    staying_n = {n: t for n, t in by_track_n.items() if n not in tracks_added}
    gone_processors = {p.get("name") for n in gone for p in by_track_r[n].get("plugins") or [] if isinstance(p, dict)}
    chains_r, chains_n = chains(staying_r), chains(staying_n)
    copied_r, copied_n = copied(staying_r), copied(staying_n)
    where_r = {p["name"]: (track, p) for track, ps in chains_r.items() for p in ps}
    where_n = {p["name"]: (track, p) for track, ps in chains_n.items() for p in ps}
    state_r = {e.get("processor"): e for e in running.get("initial_state") or [] if isinstance(e, dict)}
    state_n = {e.get("processor"): e for e in next_config.get("initial_state") or [] if isinstance(e, dict)}
    live_procs = (live or {}).get("processors") or {}
    # The returns a channel's send may move between: in both rigs, since a
    # group's track added or removed is a restart already.
    returns = _returns(staying_r) & _returns(by_track_n)
    moving: dict[str, str] = {}  # send -> the return it goes to

    survivors = {
        name for name, (track, plugin) in where_n.items()
        if name in where_r and where_r[name][0] == track and _identity(where_r[name][1]) == _identity(plugin)
    }

    def defaults(name: str) -> dict[str, float] | None:
        """What the compiler's own processors and the tracks are at when the
        next rig states nothing; None for a plugin's, which are unknown."""
        if name in by_track_n:
            return _KNOWN_DEFAULTS["track"]
        uid = where_n[name][1].get("uid") if name in where_n else None
        return _KNOWN_DEFAULTS.get(uid)

    # A survivor whose next state is not reachable by setting values is
    # replaced; one that cannot be (the compiler's own) is a restart.
    for name in sorted(survivors):
        track, plugin = where_n[name]
        was, will = state_r.get(name) or {}, state_n.get(name) or {}
        protected = protected_processor(track, name, plugin.get("uid"))
        if was.get("properties") != will.get("properties"):
            target = _group_move(track, name, plugin, was, will, returns,
                                 chains_r[track] + chains_n[track])
            if target is not None:
                moving[name] = target
            elif will.get("properties") or protected:
                need("properties", f"{name!r}: {was.get('properties')} becomes {will.get('properties')}")
                continue
        if will.get("program") is not None and will.get("program") != was.get("program"):
            need("program", f"{name!r}: program {will.get('program')}")
            continue
        dropped = sorted(set(was.get("parameters") or {}) - set(will.get("parameters") or {}))
        known = defaults(name)
        unknown = [p for p in dropped if known is None or p not in known]
        reset_program = was.get("program") is not None and will.get("program") is None
        reset_properties = bool(was.get("properties")) and not will.get("properties")
        if unknown or reset_program or reset_properties:
            if protected or plugin.get("type") != "lv2":
                # Named by what is actually left at a default: parameters, the
                # program, the properties (found by review: a properties reset
                # was said as "its program").
                left = ([f"parameter {', '.join(unknown)}"] if unknown else []) + \
                    (["its program"] if reset_program else []) + \
                    ([f"its properties ({', '.join(sorted(was['properties']))})"] if reset_properties else [])
                need("parameter_default", f"{name!r} leaves {' and '.join(left)} at a default that is "
                                          "not known, and it cannot be added fresh")
                continue
            survivors.discard(name)  # replaced: removed, and added fresh below

    # Checked on the survivors left once the replacements are dropped: a
    # replaced plugin is removed with its copy and added with its own.
    if copied_n and not copied_r:
        # The running rig has no copies at all: compiled before 2026-11-02,
        # when the compiler began making them, so its mono plugins play the
        # left channel only. Not a table that changed: a restart compiles them.
        need("stereo_missing", "the running rig was compiled without copies to stereo, so its mono "
                               f"plugins ({', '.join(sorted(copied_n & survivors)) or 'all of them'}) play "
                               "the left channel only; a restart puts the copies in")
    else:
        for name in sorted(survivors):
            if (name in copied_r) != (name in copied_n):
                # The same plugin, so the same ports: only a changed
                # plugin-ports.txt between the two compiles does this.
                need("stereo", f"{name!r} has a copy to stereo in one rig and not the other")
    removed = [name for name in where_r if name not in survivors]
    added = [name for name in where_n if name not in survivors]
    for name in added:
        track, plugin = where_n[name]
        if protected_processor(track, name, plugin.get("uid")):
            need("protected", f"{name!r} on {track!r} would have to be added")
        elif plugin.get("type") != "lv2":
            need("plugin_type", f"{name!r} is {plugin.get('type')}")
        will = state_n.get(name) or {}
        if will.get("program") is not None:
            need("program", f"{name!r}, added, would need program {will['program']}")
        if will.get("properties"):
            need("properties", f"{name!r}, added, would need {sorted(will['properties'])}")
    for name in removed:
        track, plugin = where_r[name]
        if protected_processor(track, name, plugin.get("uid")):
            need("protected", f"{name!r} on {track!r} would have to be removed")
    for name in sorted(_cc_targets(running.get("midi")) & set(removed)):
        need("midi_target", f"{name!r} is driven by a cc_mapping and would be replaced")
    for name in sorted(_cc_targets(running.get("midi")) & gone_processors):
        need("midi_target", f"{name!r} is driven by a cc_mapping and its track would be removed")
    tracks_in: list[SwitchStep] = []
    for name in tracks_added:
        step, why = _track_added(by_track_n[name], state_n, next_config.get("midi"), wiring_of.get(name))
        reasons.extend(why)
        if step is not None:
            tracks_in.append(step)
    if reasons:
        return NeedsRestart(tuple(reasons))

    # -- the steps, in the order the docstring gives ----------------------------
    bypass_on: list[SwitchStep] = []
    bypass_off: list[SwitchStep] = []
    parameters: list[SwitchStep] = []
    for name in where_n:
        if name not in survivors:
            continue
        was, will = state_r.get(name) or {}, state_n.get(name) or {}
        now = live_procs.get(name) or {}
        current = now.get("bypassed") if live is not None else was.get("bypassed", False)
        want = will.get("bypassed", False)
        if current is None or bool(current) != want:
            (bypass_on if want else bypass_off).append(SwitchStep("bypass", {"processor": name, "bypassed": want}))

    def set_values(name: str, fresh: bool) -> None:
        was = (state_r.get(name) or {}).get("parameters") or {}
        will = (state_n.get(name) or {}).get("parameters") or {}
        now = (live_procs.get(name) or {}).get("parameters") or {}
        known = defaults(name) or {}
        targets = dict(will)
        if not fresh:
            # The compiler's own processors and the strips go to their known
            # default wherever the next rig states nothing: a send's gain a
            # blend pedal moved, read live, comes back to unity as a restart
            # would bring it. (A plugin's parameter the running rig set and
            # the next leaves unstated cannot reach here: it was replaced.)
            for parameter, default in known.items():
                targets.setdefault(parameter, default)
        for parameter, value in targets.items():
            if not fresh:
                current = now.get(parameter) if live is not None else was.get(parameter, known.get(parameter))
                if _close(current, value):
                    continue
            parameters.append(SwitchStep("parameter", {"processor": name, "parameter": parameter, "value": value}))

    for track in staying_n:  # the strips, which are the tracks' own parameters
        set_values(track, fresh=False)
    # The master's mute is Mute all's (#224), never a rig's: no step sets
    # it, so a muted rig stays muted through a switch, and a rig started
    # muted (`muted_master`) plays as its file does.
    parameters = [p for p in parameters
                  if not (p.args["processor"] == MASTER and p.args["parameter"] == MASTER_MUTE)]
    for name in where_n:
        set_values(name, fresh=name not in survivors)

    group_moves: list[SwitchStep] = []
    for track in staying_n:  # a channel's sends together, in its chain's order (an added track has none to move)
        sends = [p["name"] for p in chains_n[track] if p["name"] in moving]
        for target in dict.fromkeys(moving[name] for name in sends):
            group_moves.append(SwitchStep("move_group", {
                "track": track, "sends": [name for name in sends if moving[name] == target],
                "destination": target}))
    tracks_out = [SwitchStep("remove_track", {"track": name}) for name in gone]
    removes = [SwitchStep("remove", {"processor": name}) for name in removed]
    moves: list[SwitchStep] = []
    adds: list[SwitchStep] = []  # each add, and the bypass that follows it
    comes_in: list[SwitchStep] = []  # what was added and the next rig has on
    for track in staying_n:
        current = [p["name"] for p in chains_r[track] if p["name"] in survivors]
        target = [p["name"] for p in chains_n[track] if p["name"] in survivors]
        for index, name in enumerate(target):
            at = current.index(name)
            while at > index:  # each step swaps one out-of-order pair
                moves.append(SwitchStep("move", {"processor": name, "direction": "up"}))
                current[at - 1], current[at] = current[at], current[at - 1]
                at -= 1
        chain = [p["name"] for p in chains_n[track]]
        for index in range(len(chain) - 1, -1, -1):
            name = chain[index]
            if name in survivors:
                continue
            before = chain[index + 1] if index + 1 < len(chain) else None
            add = {"track": track, "name": name, "uri": where_n[name][1].get("uri"), "before": before}
            if name in copied_n:
                add["copy"] = stereo.copy_name(name)  # added with it, in the same operation
            adds.append(SwitchStep("add", add))
            adds.append(SwitchStep("bypass", {"processor": name, "bypassed": True}))
            if not (state_n.get(name) or {}).get("bypassed", False):
                comes_in.append(SwitchStep("bypass", {"processor": name, "bypassed": False}))
    return SwitchPlan(tuple(bypass_on + group_moves + tracks_out + removes + moves + adds + tracks_in + parameters
                            + amp_steps + comes_in + bypass_off))


def _midi_without(midi: Any, tracks: Collection[str]) -> Any:
    """Sushi's midi section without the `track_connections` of `tracks`, for
    `diff` to compare what stays: an empty list is no list, so a rig that
    loses its last synth channel compares as one that never had one. Pure."""
    if not isinstance(midi, dict):
        return midi or {}
    out = dict(midi)
    connections = out.get("track_connections")
    if isinstance(connections, list):
        kept = [c for c in connections if not (isinstance(c, dict) and c.get("track") in tracks)]
        if kept:
            out["track_connections"] = kept
        else:
            out.pop("track_connections")
    return out


def _engine_inputs(track: dict[str, Any]) -> frozenset[int]:
    """The engine channels compiled track `track` reads (a bus entry is its
    two), for whether two tracks read one input."""
    out: set[int] = set()
    for entry in track.get("inputs") or []:
        if not isinstance(entry, dict):
            continue
        if isinstance(entry.get("engine_channel"), int):
            out.add(entry["engine_channel"])
        elif isinstance(entry.get("engine_bus"), int):
            out.update((2 * entry["engine_bus"], 2 * entry["engine_bus"] + 1))
    return frozenset(out)


def _addable_track(track: dict[str, Any]) -> bool:
    """Whether a compiled track may be put in live as a channel: not the
    master, the tuner's track or a recording group's, which are the
    compiler's and come and go with the rig."""
    name = track.get("name")
    return name not in (MASTER, TUNER_TRACK) and not is_group_track(track)


def _amp_role(config: dict[str, Any]) -> str:
    """The role compiled config `config`'s shared amp sits on
    (`amp.shared_role`: its `input:`, the guitar's when it names none), so
    a shared amp on another input is followed (#428's review, L2)."""
    from .amp import shared_role

    return shared_role(config.get("_amp"))


def _amp_runs(running: dict[str, Any], next_config: dict[str, Any], amp_off: bool) -> bool:
    """Whether the amp is wired in front of the guitar's role through the
    switch: a model in both rigs' `_amp` and a run with the amp on."""
    def model(config: dict[str, Any]) -> Any:
        amp = config.get("_amp")
        return amp.get("model") if isinstance(amp, dict) else None

    return not amp_off and bool(model(running)) and bool(model(next_config))


# The one property `_track_added` sets on a processor it makes: where a send
# goes, the master's return or a recording group's (#400).
ADDED_PROPERTIES = {SEND_UID: frozenset({"destination_name"})}


def _track_added(
    track: dict[str, Any], state: dict[str, dict[str, Any]], midi: Any, wiring: Any,
) -> tuple[SwitchStep | None, list[RestartReason]]:
    """The `add_track` step that builds compiled track `track` in a running
    Sushi, or why it cannot be built live. Pure.

    The step's args are everything `live.add_live_track` needs, read off
    the next config and nothing else: the track's `channels`, its engine
    `inputs` and `outputs` as the config writes them, its `plugins` in chain
    order (each its name, type and uri or uid), `state`, the next rig's
    initial state for the track and each of its processors (parameters,
    bypass, and a send's destination), `keyboard`, its `track_connections`
    (a synth channel's, #286), and `source`, the machine role its inputs are
    wired to (`_wiring`), for the patchbay.

    Refused, each as the processor adds of `diff` refuse: a plugin that is
    neither LV2 nor internal (`plugin_type`), a program (`program`), and a
    property other than a send's destination (`properties`): none is set
    live."""
    name = track["name"]
    reasons: list[RestartReason] = []
    plugins: list[dict[str, Any]] = []
    for plugin in track.get("plugins") or []:
        if not isinstance(plugin, dict):
            continue
        kind = plugin.get("type")
        if kind not in ("lv2", "internal"):
            reasons.append(RestartReason("plugin_type", f"{plugin.get('name')!r} on {name!r} is {kind}"))
            continue
        plugins.append({k: plugin[k] for k in ("name", "type", "uri", "uid", "path") if plugin.get(k)})
    states: dict[str, dict[str, Any]] = {}
    for processor in [name] + [p["name"] for p in plugins]:
        entry = state.get(processor) or {}
        uid = next((p.get("uid") for p in plugins if p["name"] == processor), None)
        if entry.get("program") is not None:
            reasons.append(RestartReason("program", f"{processor!r}, added, would need program {entry['program']}"))
        extra = sorted(set(entry.get("properties") or {}) - ADDED_PROPERTIES.get(uid, frozenset()))
        if extra:
            reasons.append(RestartReason("properties", f"{processor!r}, added, would need {extra}"))
        kept = {k: copy.deepcopy(entry[k]) for k in ("parameters", "bypassed", "properties") if k in entry}
        if kept:
            states[processor] = kept
    keyboard = [
        {k: c.get(k) for k in ("port", "channel", "raw_midi")}
        for c in ((midi or {}).get("track_connections") or [] if isinstance(midi, dict) else [])
        if isinstance(c, dict) and c.get("track") == name
    ]
    if reasons:
        return None, reasons
    return SwitchStep("add_track", {
        "track": name, "channels": track.get("channels"), "inputs": copy.deepcopy(track.get("inputs") or []),
        "outputs": copy.deepcopy(track.get("outputs") or []), "plugins": plugins, "state": states,
        "keyboard": keyboard, "source": wiring.get("source") if isinstance(wiring, dict) else None,
    }), []


def apply_to_chains(chains: dict[str, list[str]], plan: SwitchPlan) -> dict[str, list[str]]:
    """The chains as `plan`'s structural steps leave them, worked out without
    Sushi, so a plan can be shown to reach the next rig's chains. (The agent
    does not use it: each edit it makes is confirmed from its own read-back.)
    A move is a swap with the neighbour, as `live.decide_move` makes it, and
    a plugin's copy to stereo goes with it: moved, removed and added with it."""
    out = {track: list(chain) for track, chain in chains.items()}
    for step in plan.steps:
        args = step.args
        if step.op == "remove_track":
            out.pop(args["track"], None)
        elif step.op == "add_track":
            out[args["track"]] = [p["name"] for p in args["plugins"]]
        elif step.op == "remove":
            # The processor's unit, as `agent.check_remove` takes it: with its
            # copy to stereo only when that directly follows it.
            for track, chain in out.items():
                unit = next((u for u in stereo.units(chain) if u[0] == args["processor"]), None)
                if unit is not None:
                    out[track] = [name for name in chain if name not in unit]
        elif step.op == "move":
            track = next((t for t, c in out.items() if args["processor"] in c), None)
            moved = None if track is None else stereo.step_units(
                out[track], args["processor"], -1 if args["direction"] == "up" else 1)
            if moved is None:
                # Not stored: a None chain made the next step's TypeError the
                # report (found by review).
                raise ValueError(f"{step.as_dict()} cannot be applied: {args['processor']!r} is not the head "
                                 f"of a unit on any chain, or is already at that end ({out.get(track)})")
            out[track] = moved
        elif step.op == "add":
            chain = out[args["track"]]
            names = [args["name"]] + ([args["copy"]] if args.get("copy") else [])
            at = len(chain) if args["before"] is None else chain.index(args["before"])
            chain[at:at] = names
    return out


# How far a value read back may be from what the plan set and still count as
# set: `verify.TOLERANCE` itself, the margin `diff_state` gives the config's
# own values, so the two checks after a switch agree on what "applied" means.
from .verify import TOLERANCE as APPLIED_TOLERANCE  # noqa: E402


def unapplied(plan: SwitchPlan, reading: dict[str, Any]) -> list[str]:
    """Every value `plan` set that `reading` (a `live.capture`, after the
    switch) does not hold, as one line each. Pure.

    `verify.diff_state` checks what the next config states, and a plan sets
    more than that: the strips and sends it puts back to their defaults, and
    the un-bypass of a processor the next rig leaves unstated. A set Sushi
    acknowledged and did not apply would pass `diff_state` there and be
    reported as a live switch that worked (found by review). So the switch is
    checked against the plan's own targets too: each parameter's last value,
    each processor's last bypass, since an added processor is bypassed
    and then brought in, and where each send a `move_group` moved points
    (which `diff_state` checks too, from the next config). That is the name
    Sushi holds, which it stores whether or not a return of that name was
    found (`live.move_live_sends`): it shows the change ran, not that the
    send moved, which the agent checks before it points (the return's uid
    in Sushi's session). Not the `amp` steps: Carla cannot be read back, so
    a step it took is one it answered for (see `agent._amp_send`), and that
    is all a switch can check of it."""
    want_values: dict[tuple[str, str], float] = {}
    want_bypass: dict[str, bool] = {}
    want_destination: dict[str, str] = {}
    for step in plan.steps:
        args = step.args
        if step.op == "parameter":
            want_values[(args["processor"], args["parameter"])] = args["value"]
        elif step.op == "bypass":
            want_bypass[args["processor"]] = bool(args["bypassed"])
        elif step.op == "move_group":
            want_destination.update({send: args["destination"] for send in args["sends"]})
    processors = reading.get("processors") or {}
    problems = []
    for send, destination in want_destination.items():
        got = ((processors.get(send) or {}).get("properties") or {}).get("destination_name")
        if got != destination:
            problems.append(f"{send}: was pointed at {destination} and reads back {got!r}")
    for (processor, parameter), value in want_values.items():
        got = ((processors.get(processor) or {}).get("parameters") or {}).get(parameter)
        if not (isinstance(got, (int, float)) and not isinstance(got, bool)
                and abs(got - value) <= APPLIED_TOLERANCE):
            problems.append(f"{processor}: {parameter} was set to {value:.4f} and reads back {got!r}")
    for processor, bypassed in want_bypass.items():
        got = (processors.get(processor) or {}).get("bypassed")
        if got is None or bool(got) != bypassed:
            problems.append(f"{processor}: bypass was set to {bypassed} and reads back {got!r}")
    return problems
