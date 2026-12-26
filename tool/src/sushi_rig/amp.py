"""The neural amp, which runs outside Sushi — and the config that describes it.

Sushi cannot host this part of the rig. NAM sets its model through a
`patch:writable` / `atom:Path` file parameter, and Sushi's LV2 wrapper does not
bridge those — verified directly against a running Sushi, where an internal
plugin reported its `file` property and an LV2 plugin with the identical kind of
parameter reported none at all. Elk confirm it (forum, January 2025), and NAM's
own documentation says the same: setting the model "requires that your LV2 host
supports atom:Path parameters".

So the amp runs in Carla instead, as its own JACK client, and this module is
everything the rest of the tool needs to know about that arrangement.

Two things are worth stating plainly, because they are the cost of it:

The model is selected by *which Carla project is loaded*, not by any live call.
Changing model means rewriting the project and restarting Carla.

Parameter values here are what we last **sent**, not what Carla currently holds.
Carla's OSC is write-only from where we sit — it has a feedback channel for
registered clients, but that is a much larger thing to implement. On the Sushi
side `capture` asks the rig what it is actually doing; here we can only report
what we asked for. The two agree as long as one thing at a time touches Carla
— the agent (amp_live.py), now the Open Stage Control panel and its listener
are retired — but they are not the same guarantee and should not be
described as if they were.

What runs the amp, and who changes it while it runs:

- `prepare` writes a run's project and its patchbay; `up` starts Carla on it
  and replays the knobs (`rig._replay_amp`).
- The agent changes it while it runs (amp_live.py: GET /amp, POST
  /amp/parameter), and it changes the model by restarting Carla alone on a
  rewritten project (`supervisor.Supervisor.restart_amp`), with
  `carla_project` here.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Any, Collection
from xml.sax.saxutils import escape

NAM_URI = "http://github.com/mikeoliphant/neural-amp-modeler-lv2"
MODEL_PROPERTY = NAM_URI + "#model"

# Carla's own OSC server. The address scheme is
# `/Carla/<plugin>/set_parameter_value <index> <value>`, and plugins are
# numbered from 0 — established by asking: id 1 came back "invalid plugin id",
# id 0 was accepted silently.
CARLA_OSC_PORT = 22752
CARLA_PLUGIN_ID = 0

# Carla numbers parameters over a plugin's *control ports only*, in port order.
# NAM's LV2 port indices are 4, 5 and 6 (0-3 being audio and atom ports), so
# these are deliberately not the same numbers.
PARAMETER_INDEX = {"Input Lvl": 0, "Output Lvl": 1, "Quality": 2}

PARAMETER_RANGE = {
    "Input Lvl": (-20.0, 20.0),
    "Output Lvl": (-20.0, 20.0),
    "Quality": (0.0, 1.0),
}

PARAMETER_UNIT = {"Input Lvl": "dB", "Output Lvl": "dB", "Quality": ""}

DEFAULTS: dict[str, float] = {"Input Lvl": 0.0, "Output Lvl": 0.0, "Quality": 1.0}

# Quality is deliberately absent: it selects between a lite and a full inference
# path (above 0.5 is full), so it trades CPU against accuracy rather than
# shaping tone. It is still saved and restored, just not put on a fader next to
# controls that do change the sound: the page's amp card (amp_live.amp_view's
# `panel`) draws a fader for these two only.
PANEL_PARAMETERS = ("Input Lvl", "Output Lvl")

CONFIG_KEY = "_amp"

# --- an amp per channel (#128, docs/adr/0003-amp-per-channel.md) -------------
#
# A channel may carry an `amp:` of its own, and then plays through a NAM in a
# Carla of its own. The rig-level `amp:` above (`_amp`) is unchanged: one
# NAM, named `NAM`, in a Carla named `Carla`, on CARLA_OSC_PORT, in front of
# every channel on the guitar's role. A rig has one form or the other.
#
# Each channel amp's Carla is told its names and ports, because Carla picks
# others without a word when they clash (measured, tool/spikes/amp_hosting):
# a second Carla's plugin became `Carla.01/NAM`, and its OSC moved one port
# up from the one it asked for. So each engine is `Carla-<channel>`, its
# plugin `NAM-<channel>` (the JACK client and ports `NAM-<channel>:Input`
# and `:Output`), and its OSC port CHANNEL_OSC_PORT + CHANNEL_OSC_STEP times
# its place among the rig's amped channels. Carla tries at most four ports
# past the one asked for (CarlaEngineOsc.cpp:94, :127), so a step of ten
# never lets one amp slide onto another's port.
AMPS_KEY = "_amps"
# A channel's `amp: none` (Sonny, 24 Dec): no amp on this channel, in either
# form. Behind the one shared amp, the channel takes the guitar's socket dry
# while the rest stay behind the NAM; the compiled config lists those
# channels under DRY_KEY, absent when there are none, and the amp patchbay
# leaves their links straight from the socket (`dry_inputs_of`).
NO_AMP = "none"
# The role the one shared amp sits on: the rig-level `amp:`'s `input:`
# (Sonny, 24 Dec), left out for the guitar's role as every rig had it, so
# that each of those compiles as it did. Every channel on that role hears the
# shared amp unless it says `amp: none`.
SHARED_INPUT_KEY = "input"
DRY_KEY = "_amp_dry"
CHANNEL_OSC_PORT = 22760
CHANNEL_OSC_STEP = 10
ENGINE_PREFIX = "Carla-"
CLIENT_PREFIX = "NAM-"
# JACK's client names hold 63 characters (jack_client_name_size() is 64 with
# its NUL, the usual build), and Carla truncates a longer engine name, which
# would then not be the name asked for. `Carla-` is the longer prefix.
JACK_CLIENT_NAME_MAX = 63
AMP_CHANNEL_NAME_MAX = JACK_CLIENT_NAME_MAX - len(ENGINE_PREFIX)
# What a channel's `amp:` may say: today's `amp:` keys.
AMP_KEYS = ("plugin", "model", "parameters")

# The amp's LV2 URI by the short name a config records it under.
#
# `_amp` names the plugin as `"plugin": "nam"` and carries no URI, because
# nothing on the Sushi side ever needed one — Sushi does not host the amp. But
# Carla resolves it through the *same* `LV2_PATH` the supervisor sets for every
# child, so the amp is as much a part of the rig's LV2 tree as anything in
# `tracks`, and `plugins check` has to be able to see it. Exported as a mapping
# rather than a bare constant so an unrecognised name is something the caller
# can notice rather than silently treat as "no amp".
PLUGIN_URIS: dict[str, str] = {"nam": NAM_URI}

# The plugin an amp that names none plays: the compiler's reading of an
# `amp:` with no `plugin:` (`amp_problems`, `channel_amp`), and so also what
# `plugins.config_uris` requires for an `_amp` that names none, and what the
# set-up screen's conversions write (`rigfile.with_amp_form`). One constant,
# so the three cannot come to disagree.
DEFAULT_PLUGIN = "nam"


def plugin_of(raw: dict[str, Any]) -> Any:
    """The plugin amp section `raw` plays: its `plugin`, or `DEFAULT_PLUGIN`
    where it names none. Whatever it names, even a name `PLUGIN_URIS` lacks,
    for the caller to refuse."""
    return raw.get("plugin", DEFAULT_PLUGIN)


class AmpError(Exception):
    """Something about the amp the user needs to fix."""


def carla_project(model_path: Path | str, name: str = "NAM") -> str:
    """A Carla project loading NAM with `model_path` already selected.

    The model lives in a `CustomData` entry typed `atom:Path`, which is how
    Carla persists an LV2 plugin's patch state. Generated rather than kept as a
    file, because the whole point is that the model changes per config.

    The path is written absolute: Carla resolves it at load time with no
    reference to where the project file sits.

    `name` is the plugin's, which is its JACK client's name with Carla's
    process mode of one client per plugin: `NAM` for the shared amp (`AMP_NODE`),
    `NAM-<channel>` for a channel's own (#128, `client_name`). Two Carlas whose
    plugins share a name each register a client called it, and JACK renames
    the second `Carla.01/NAM` without a word (measured, ADR-0003).
    """
    return (
        "<?xml version='1.0' encoding='UTF-8'?>\n"
        "<!DOCTYPE CARLA-PROJECT>\n"
        "<CARLA-PROJECT VERSION='2.0'>\n"
        " <Plugin>\n"
        "  <Info>\n"
        "   <Type>LV2</Type>\n"
        f"   <Name>{escape(name)}</Name>\n"
        f"   <URI>{NAM_URI}</URI>\n"
        "  </Info>\n"
        "  <Data>\n"
        "   <Active>Yes</Active>\n"
        "   <CustomData>\n"
        "    <Type>http://lv2plug.in/ns/ext/atom#Path</Type>\n"
        f"    <Key>{MODEL_PROPERTY}</Key>\n"
        f"    <Value>{escape(str(model_path))}</Value>\n"
        "   </CustomData>\n"
        "  </Data>\n"
        " </Plugin>\n"
        "</CARLA-PROJECT>\n"
    )


def engine_name(channel: str) -> str:
    """The Carla engine (JACK client) a channel's amp runs in: `Carla-<channel>`."""
    return ENGINE_PREFIX + channel


def client_name(channel: str) -> str:
    """The NAM plugin of a channel's amp, which Carla makes a JACK client of
    its own: `NAM-<channel>`, its ports `NAM-<channel>:Input` and `:Output`."""
    return CLIENT_PREFIX + channel


def osc_prefix(engine: str) -> str:
    """The start of every OSC path the Carla engine `engine` answers.

    Carla takes a message only when its path begins with the engine's name,
    each character but a letter, a digit or `_` made `_`
    (`CarlaEngineOscHandlers.cpp:86-94`, `CarlaString::toBasic`): `Carla`
    answers `/Carla/...`, `Carla-pad` answers `/Carla_pad/...`, and nothing
    else reaches either."""
    return "/" + "".join(c if (c.isascii() and c.isalnum()) or c == "_" else "_" for c in engine)


def channel_osc_port(index: int) -> int:
    """The OSC port of the `index`th amped channel (0 the first, in the
    rig's channel order)."""
    return CHANNEL_OSC_PORT + CHANNEL_OSC_STEP * index


def shared_role(amp: Any) -> str:
    """The role the shared amp (a rig's `amp:`, a config's `_amp`) sits on:
    its `input:`, or the guitar's role when it says none."""
    from .patchbay import GUITAR_ROLE

    role = amp.get(SHARED_INPUT_KEY) if isinstance(amp, dict) else None
    return role if isinstance(role, str) and role else GUITAR_ROLE


def amp_problems(where: str, raw: Any) -> list[str]:
    """What is wrong with a channel's `amp:` as written, each problem named.

    The same shape as a rig-level `amp:`, which `write_amp` writes: `plugin`
    (only `nam`; left out, `nam`), `model` (a path, required) and
    `parameters` (any of `DEFAULTS`' names, each a number inside its range;
    the rest take their defaults). Whether the model is there is the run's
    to say (`resolve_model`), as it is for a rig-level amp: a file naming a
    model this machine lacks still compiles."""
    if raw == NO_AMP:
        return []
    if not isinstance(raw, dict):
        return [f"{where}: amp must be a mapping with a model, or {NO_AMP} for no amp on this "
                f"channel (got {raw!r})"]
    problems = [f"{where}: amp: unknown key {key!r} (expected one of {', '.join(AMP_KEYS)})"
                for key in raw if key not in AMP_KEYS]
    plugin = plugin_of(raw)
    if plugin not in PLUGIN_URIS:
        problems.append(f"{where}: amp: plugin must be one of {', '.join(PLUGIN_URIS)} (got {plugin!r})")
    model = raw.get("model")
    if not isinstance(model, str) or not model.strip():
        problems.append(f"{where}: amp: model must name a .nam file (got {model!r})")
    parameters = raw.get("parameters", {})
    if not isinstance(parameters, dict):
        problems.append(f"{where}: amp: parameters must be a mapping (got {parameters!r})")
        return problems
    for name, value in parameters.items():
        if name not in DEFAULTS:
            problems.append(f"{where}: amp: unknown parameter {name!r} (expected one of {', '.join(DEFAULTS)})")
        elif isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            problems.append(f"{where}: amp: {name} must be a number (got {value!r})")
        else:
            low, high = PARAMETER_RANGE[name]
            if not low <= value <= high:
                problems.append(f"{where}: amp: {name} must be from {low:g} to {high:g} (got {value!r})")
    return problems


def channel_amp(channel: str, index: int, raw: dict[str, Any]) -> dict[str, Any]:
    """One entry of a compiled config's `_amps`: the channel's amp as its
    file says it (every parameter stated, as `write_amp` states them), and
    the names and port its Carla is started with. `raw` passed
    `amp_problems`."""
    parameters = raw.get("parameters") or {}
    return {
        "channel": channel,
        "plugin": plugin_of(raw),
        "model": raw["model"],
        "parameters": {name: round(float(parameters.get(name, DEFAULTS[name])), 4) for name in DEFAULTS},
        "engine": engine_name(channel),
        "client": client_name(channel),
        "osc_port": channel_osc_port(index),
    }


def read_amps(config: dict[str, Any]) -> list[dict[str, Any]]:
    """Every amp a compiled config runs, in one shape, whichever form it is in.

    A rig-level amp (`_amp`) is the list's only member, with today's names:
    engine `Carla`, client `NAM`, CARLA_OSC_PORT, and `channel` None, since
    it stands in front of every channel on the guitar's role. Channel amps
    (`_amps`) are as compiled. A config holding both is not one the compiler
    makes; it is read as its channel amps alone, so no Carla is planned on a
    port another holds. Pure."""
    found = config.get(AMPS_KEY) if isinstance(config, dict) else None
    if isinstance(found, list) and found:
        return [dict(entry) for entry in found if isinstance(entry, dict)]
    legacy = read_amp(config) if isinstance(config, dict) else None
    if not legacy:
        return []
    return [{**legacy, "channel": None, "engine": "Carla", "client": AMP_NODE, "osc_port": CARLA_OSC_PORT}]


def read_amp(config: dict[str, Any]) -> dict[str, Any] | None:
    """The `_amp` section of a Sushi config, if it has one.

    Sushi ignores unknown top-level keys — checked by loading a config carrying
    this one, which it accepted without comment — so the amp can travel in the
    same file as the rig it belongs to rather than in a sidecar. That is the
    whole point: one file, one save, one thing to copy.
    """
    amp = config.get(CONFIG_KEY)
    return amp if isinstance(amp, dict) else None


def write_amp(
    config: dict[str, Any], model: str | None, parameters: dict[str, float]
) -> dict[str, Any]:
    """Put the amp into a config, or take it out when there is no amp: no
    amp in either form (#128's review, L3), and no channel kept dry behind
    an amp that is gone."""
    if model is None:
        for key in (CONFIG_KEY, AMPS_KEY, DRY_KEY):
            config.pop(key, None)
        return config
    was = config.get(CONFIG_KEY)
    config[CONFIG_KEY] = {
        "plugin": DEFAULT_PLUGIN,
        "model": model,
        "parameters": {
            name: round(float(parameters.get(name, DEFAULTS[name])), 4)
            for name in DEFAULTS
        },
    }
    # Where the shared amp sits (#128) is the rig's, not the listener's: kept.
    if isinstance(was, dict) and SHARED_INPUT_KEY in was:
        config[CONFIG_KEY][SHARED_INPUT_KEY] = was[SHARED_INPUT_KEY]
    return config


def write_channel_amps(config: dict[str, Any], channels: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Put each channel's own amp as it played into a config's `_amps`
    (#128 part 5): `channels` is `{channel: {"model", "parameters"}}`, the
    model and the values last sent, one never sent written as the plugin's
    default, as `write_amp` does for the shared amp. An entry whose channel
    is not named is left as compiled; a channel with no entry gains none."""
    for entry in config.get(AMPS_KEY) or []:
        given = channels.get(entry.get("channel")) if isinstance(entry, dict) else None
        if not isinstance(given, dict):
            continue
        if given.get("model"):
            entry["model"] = given["model"]
        values = given.get("parameters") or {}
        entry["parameters"] = {name: round(float(values.get(name, DEFAULTS[name])), 4) for name in DEFAULTS}
    return config


def relative_model(model_path: Path, root: Path) -> str:
    """A model path stored relative to the checkout where it can be.

    An absolute path bakes in one machine's home directory, which is the
    portability problem issue #6 exists for. Paths outside the checkout are kept
    absolute rather than turned into a chain of `..` that would break anyway.
    """
    try:
        return str(Path(model_path).resolve().relative_to(Path(root).resolve()))
    except ValueError:
        return str(model_path)


def model_library(root: Path) -> Path:
    """Where the rig keeps its `.nam` models. One place, so that if the library
    moves, nothing goes on checking an empty folder and calling it fine."""
    return Path(root) / "amp" / "models"


def resolve_model(model: str, root: Path) -> Path:
    """Turn a stored model path back into something Carla can open.

    Raises rather than returning a missing path: a Carla started with a model
    that is not there comes up looking perfectly healthy and processes silence,
    which is the single most confusing failure this rig can produce.
    """
    path = Path(model)
    if not path.is_absolute():
        path = Path(root) / path
    if not path.is_file():
        # Listing what is actually there turns "that file is missing" into
        # "here is the name you meant" — models are renamed and replaced far
        # more often than configs are edited.
        library = model_library(root)
        available = sorted(p.name for p in library.glob("*.nam")) if library.is_dir() else []
        found = (
            "\n\nModels in amp/models/:\n  " + "\n  ".join(available)
            if available else "\n\nThere are no models in amp/models/ at all."
        )
        raise AmpError(
            f"amp model not found: {path}"
            f"{found}\n\n"
            "Point the config's _amp.model at one of these, or start without "
            "the amp:\n  sushi-rig up <config> --no-amp"
        )
    return path


def clamp(name: str, value: float) -> float:
    """Keep a parameter inside what the plugin declares.

    Carla does its own clamping, but doing it here means the value we remember
    for saving is the value that actually took effect.
    """
    value = float(value)
    if not math.isfinite(value):
        # Refused rather than clamped: `min(high, nan)` is `high`, so a NaN on
        # the wire used to send the amp its loudest setting, and infinity the
        # same, with nothing said. Neither is a position the player chose.
        raise AmpError(f"{name} got {value}, which is not a number the amp can be set to")
    low, high = PARAMETER_RANGE.get(name, (float("-inf"), float("inf")))
    return max(low, min(high, value))


def parameter_message(name: str, value: float, engine: str = "Carla") -> tuple[str, list[Any]]:
    """The Carla OSC message that sets `name`, ready to send.

    Pure, so the index mapping and the argument shape are pinned by a test
    rather than discovered by ear against a running amp.

    `engine` is the Carla's engine name: Carla answers only a path that
    starts with it (`osc_prefix`), so a channel's own amp (#128) is
    `Carla-<channel>` and the shared amp `Carla`, today's path.
    """
    if name not in PARAMETER_INDEX:
        raise AmpError(f"unknown amp parameter {name!r}")
    return (
        f"{osc_prefix(engine)}/{CARLA_PLUGIN_ID}/set_parameter_value",
        [PARAMETER_INDEX[name], clamp(name, value)],
    )


def model_path(described: dict[str, Any] | None, override_model: str | None = None) -> str | None:
    """The model `prepare` plays for a config's amp section `described`
    (`read_amp`) and `--amp-model` `override_model`, as a path to
    `resolve_model`, or None for no amp."""
    if not described or not described.get("model"):
        return None
    if override_model:
        # A bare filename means amp/models/, which is where they live.
        return override_model if "/" in override_model else f"amp/models/{override_model}"
    return str(described["model"])


def amp_from_config_file(config_path: Path) -> dict[str, Any] | None:
    try:
        return read_amp(json.loads(Path(config_path).read_text()))
    except (OSError, ValueError):
        return None


# The JACK client and ports Carla gives the amp. "NAM" is the <Name> in the
# generated project, and Carla names its ports after it.
AMP_NODE = "NAM"
AMP_INPUT = "NAM:Input"
AMP_OUTPUT = "NAM:Output"
# The rig's child that runs the shared amp, and the prefix of each channel
# amp's (#128): `amp-<channel>`, one Carla each, in the rig's process group.
AMP_CHILD = "amp"
CHANNEL_CHILD_PREFIX = "amp-"


def amp_child(channel: str | None) -> str:
    """The rig child that runs `channel`'s own amp, or the shared one (None)."""
    return AMP_CHILD if channel is None else CHANNEL_CHILD_PREFIX + channel


def is_amp_child(name: Any) -> bool:
    """Whether a rig child's name is an amp's: the shared amp or a channel's."""
    return isinstance(name, str) and (name == AMP_CHILD or (
        name.startswith(CHANNEL_CHILD_PREFIX) and len(name) > len(CHANNEL_CHILD_PREFIX)))


def amp_ports(client: str = AMP_NODE) -> tuple[str, str]:
    """`(input, output)`: the JACK ports of the amp whose client is `client`."""
    return f"{client}:Input", f"{client}:Output"


def amp_child_of_node(node: str) -> str | None:
    """The channel amp's child (`amp-<channel>`) that a node of a channel's
    own amp belongs to: its plugin's client `NAM-<channel>` or its engine's
    `Carla-<channel>`. None for anything else, the shared amp's included."""
    for prefix in (CLIENT_PREFIX, ENGINE_PREFIX):
        if isinstance(node, str) and node.startswith(prefix) and len(node) > len(prefix):
            return CHANNEL_CHILD_PREFIX + node[len(prefix):]
    return None

_PATCHBAY_ITEM = (
    '  <item node-type="pipewire" port-type="pipewire-audio">\n'
    '   <output node="{out_node}" port="{out_port}"/>\n'
    '   <input node="{in_node}" port="{in_port}"/>\n'
    '  </item>\n'
)


def amp_patchbay(
    base_xml: str, guitar_port: str | None = None, sushi_node: str = "sushi",
    dry_inputs: Collection[str] = (),
) -> str:
    """The base patchbay, rewired to put the amp in front of the guitar.

    `guitar_port` is the physical port the machine file gives the guitar role.
    Whatever feeds it into Sushi is redirected through the amp; the amp feeds the
    inputs that port used to feed, and everything else is left exactly as it was
    — Sushi's outputs, any other tap off the same port, and every other source.

    `dry_inputs` are Sushi inputs the guitar's port keeps feeding directly:
    the guitar's tuner's (#58, `rigfile.TUNER_TRACK`, read off the compiled
    config by `dry_inputs_of`), which must hear the string before the amp, as
    fmit's tap once did. Its link is left exactly as the base has it.

    **Why a role and not a port index.** This used to take whatever fed
    `sushi:audio_input_0` to be the guitar, which was true only while the rig
    had one channel. With a microphone on a second channel, "input 0" is a
    position, and positions move: put the vocal track on bus 0 and the guitar
    on bus 1 and the amp would be reprofiling the singer. Issue #18's whole
    point is that the amp and the recorder both key off the same declared
    channel.

    With no `guitar_port` the old positional rule still applies, because a rig
    with no machine file must keep working. `prepare` says so out loud when it
    falls back.

    Deliberately *not* "redirect everything that feeds Sushi". Sushi's inputs
    2 and 3 carry the vocal channel, and NAM is mono — so that rule summed two
    physical inputs into one amp, and would now be amping the singer alongside
    the guitar. Caught by generating it and reading the result, back when those
    inputs were spare.

    Every link leaving the guitar's *port* is redirected, whatever node name it
    is saved under. An ALSA device's port appears once per profile
    (`Audient iD14 Multichannel:capture_AUX0` and
    `Audient iD14 Pro:capture_AUX0` are the same socket), and matching on one
    node left the other profile's link feeding Sushi dry — the dry-under-amped
    failure this design exists to prevent. Only one profile is ever live, so
    feeding the amp from each is what the saved file already did.

    Derived from the saved patchbay rather than kept as a second file, so it
    cannot drift out of step with it. The saved file stays the one thing to edit
    when routing changes.

    Two files are needed rather than one because qpwgraph *maintains* its saved
    patch: it reconnects anything missing, so a single file holding both the
    direct and the through-the-amp routes would keep both live and you would
    hear the dry guitar under the amped one. Confirmed the hard way — qpwgraph
    repeatedly undid a by-hand rewiring during testing.
    """
    import re

    item_re = re.compile(
        r'[ \t]*<item[^>]*>\s*'
        r'<output node="([^"]*)" port="([^"]*)"/>\s*'
        r'<input node="([^"]*)" port="([^"]*)"/>\s*'
        r'</item>\s*',
        re.S,
    )

    into_sushi = f"{sushi_node}:audio_input_"
    first_input = f"{sushi_node}:audio_input_0"

    port = guitar_port
    if port is None:
        # The positional fallback: whatever feeds Sushi's first input.
        for match in item_re.finditer(base_xml):
            _out_node, out_port, _in_node, in_port = match.groups()
            if in_port == first_input:
                port = out_port
                break
    if port is None:
        # Nothing feeds Sushi's first input, so there is nothing to put an amp
        # in front of. Better an unchanged patchbay than a guessed one. The
        # amp is then linked to nothing, and `prepare` says so
        # (`unwired_amp`), as it does when a declared port feeds no Sushi
        # input below: its warning is one of `up`'s.
        return base_xml

    dry = set(dry_inputs)

    def amped(out_port: str, in_port: str) -> bool:
        return out_port == port and in_port.startswith(into_sushi) and in_port not in dry

    # Every node the port is saved under, in file order and without duplicates.
    nodes: list[str] = []
    for match in item_re.finditer(base_xml):
        out_node, out_port, _in_node, in_port = match.groups()
        if amped(out_port, in_port) and out_node not in nodes:
            nodes.append(out_node)
    if not nodes:
        return base_xml

    def redirect(match: re.Match) -> str:
        _out_node, out_port, in_node, in_port = match.groups()
        # Any other link leaving the same port (the guitar's tuner's, #58, or
        # an old patchbay's fmit tap) is deliberately not rewired: it wants
        # the dry string, and NAM's output is mono anyway. Only what reaches
        # the guitar's channels in Sushi is redirected.
        if amped(out_port, in_port):
            return _PATCHBAY_ITEM.format(
                out_node=AMP_NODE, out_port=AMP_OUTPUT,
                in_node=in_node, in_port=in_port,
            )
        return match.group(0)

    rewired = item_re.sub(redirect, base_xml)
    feed = "".join(
        _PATCHBAY_ITEM.format(
            out_node=node, out_port=port, in_node=AMP_NODE, in_port=AMP_INPUT,
        )
        for node in nodes
    )
    return rewired.replace("</items>", feed + "</items>", 1)


def dry_inputs_of(config: dict[str, Any], sushi_node: str = "sushi") -> list[str]:
    """The Sushi inputs of a compiled config that hear the guitar dry, not
    through the amp: the guitar's tuner's (#58), none in a rig without one,
    and those of each channel with `amp: none` behind the shared amp
    (`DRY_KEY`, Sonny's, 24 Dec). Pure; an unreadable config has none."""
    from .rigfile import is_tuner_track

    if not isinstance(config, dict):
        return []
    tracks = config.get("tracks")
    named = config.get(DRY_KEY)
    named = set(named) if isinstance(named, list) and all(isinstance(n, str) for n in named) else set()
    return [
        f"{sushi_node}:audio_input_{entry['engine_channel']}"
        for track in (tracks if isinstance(tracks, list) else [])
        if isinstance(track, dict) and (is_tuner_track(track) or track.get("name") in named)
        for entry in track.get("inputs") or []
        if isinstance(entry, dict) and type(entry.get("engine_channel")) is int
    ]


def dry_ports(patchbay_xml: str, client: str = AMP_NODE) -> tuple[list[str], list[str]]:
    """`(guitar ports, Sushi inputs)` of an amp patchbay (`amp_patchbay`'s):
    the ports that feed `NAM:Input` (the guitar's, once per profile it is
    saved under) and the inputs `NAM:Output` feeds. Linking the one to the
    other is the guitar played dry, as the base patchbay played it: what
    the supervisor does when Carla exits (the rig review of 4 Dec, B1).
    Pure; each list in file order, without repeats."""
    from .patchbay import parse_patchbay

    into, out_of = amp_ports(client)
    guitars: list[str] = []
    inputs: list[str] = []
    for link in parse_patchbay(patchbay_xml):
        if link.in_port == into and link.out_port not in guitars:
            guitars.append(link.out_port)
        if link.out_port == out_of and link.in_port not in inputs:
            inputs.append(link.in_port)
    return guitars, inputs


def unwired_amp(patchbay_xml: str, client: str = AMP_NODE) -> list[str]:
    """Which of the amp's two sides a patchbay leaves unlinked: `[]` when it
    is wired, else `into NAM:Input`, `out of NAM:Output` or both.

    `amp_patchbay` hands the base back unchanged when it finds nothing to
    rewire, and a patchbay with no link to or from the amp is a Carla that
    runs the model while the guitar goes in dry, or nowhere: the rig looks
    healthy and has no amp in it. That was silent until 2026-11-12, when a
    run against `machines/loopback-test.yaml` came up that way. The check of
    the loaded patchbay's links (`rig.link_problems`) cannot see it, since it
    only looks for links the file asks for."""
    import re

    ports = re.findall(
        r'<output node="[^"]*" port="([^"]*)"/>\s*<input node="[^"]*" port="([^"]*)"/>',
        patchbay_xml,
    )
    into, out_of = amp_ports(client)
    missing = []
    if not any(in_port == into for _out, in_port in ports):
        missing.append(f"into {into}")
    if not any(out_port == out_of for out_port, _in in ports):
        missing.append(f"out of {out_of}")
    return missing


def channel_inputs_of(config: dict[str, Any], channel: str, sushi_node: str = "sushi") -> list[str]:
    """The Sushi inputs of a compiled config's track `channel`, in order and
    without repeats (a mono channel names its one input for both halves of
    its bus). Pure; [] for a track the config lacks."""
    tracks = config.get("tracks") if isinstance(config, dict) else None
    ports: list[str] = []
    for track in tracks if isinstance(tracks, list) else []:
        if isinstance(track, dict) and track.get("name") == channel:
            for entry in track.get("inputs") or []:
                if isinstance(entry, dict) and type(entry.get("engine_channel")) is int:
                    port = f"{sushi_node}:audio_input_{entry['engine_channel']}"
                    if port not in ports:
                        ports.append(port)
    return ports


def channel_amps_patchbay(base_xml: str, amps: list[tuple]) -> str:
    """The base patchbay with each channel's own amp (#128) in front of that
    channel alone: `amps` is `(client, the channel's Sushi inputs)` for each,
    or `(client, inputs, port)` where the machine file gives the channel's
    role its one port: then only that port's links go through the amp, so
    no second source is summed into a NAM.

    Every link into one of the channel's inputs comes from the amp's output
    instead, and whatever fed it (the socket, once per profile it is saved
    under) feeds the amp's input. Every other link is left as the base has
    it: another channel on the same socket, dry or behind an amp of its own,
    and the tuner, which hears the string before any amp. So one socket can
    feed a NAM and Sushi at once, and two NAMs, one channel each.

    Keyed on the channel's own inputs, not on a role's port as
    `amp_patchbay` is: the compiled config says which inputs are the
    channel's, and the machine file's ports are already the base's. An amp
    whose channel no link feeds is left unwired, which `prepare` says
    (`unwired_amp`). Pure."""
    import re

    item_re = re.compile(
        r'[ \t]*<item[^>]*>\s*'
        r'<output node="([^"]*)" port="([^"]*)"/>\s*'
        r'<input node="([^"]*)" port="([^"]*)"/>\s*'
        r'</item>\s*',
        re.S,
    )
    owner = {port: amp[0] for amp in amps for port in amp[1]}
    source = {amp[0]: (amp[2] if len(amp) > 2 else None) for amp in amps}
    feeds: dict[str, list[tuple[str, str]]] = {amp[0]: [] for amp in amps}

    def redirect(match: re.Match) -> str:
        out_node, out_port, in_node, in_port = match.groups()
        client = owner.get(in_port)
        if client is None or source[client] not in (None, out_port):
            return match.group(0)
        if (out_node, out_port) not in feeds[client]:
            feeds[client].append((out_node, out_port))
        return _PATCHBAY_ITEM.format(out_node=client, out_port=amp_ports(client)[1],
                                     in_node=in_node, in_port=in_port)

    rewired = item_re.sub(redirect, base_xml)
    feed = "".join(
        _PATCHBAY_ITEM.format(out_node=node, out_port=port, in_node=client, in_port=amp_ports(client)[0])
        for client in feeds for node, port in feeds[client]
    )
    return rewired.replace("</items>", feed + "</items>", 1)


def _dropped_channel_models(channel_models: dict[str, str] | None, channels: set[str]) -> list[str]:
    """What `prepare` says of the models chosen for channel amps
    (`channel_models`) whose channel has no amp of its own among
    `channels`: each dropped, the rig file's own form playing. Pure."""
    return [f"the model {model!r} chosen for channel {channel}'s own amp is not used: channel {channel} "
            "has no amp of its own in this rig any longer"
            for channel, model in sorted((channel_models or {}).items()) if channel not in channels]


def _prepare_channel_amps(
    config: dict[str, Any], root: Path, runtime: Path, base: Path, machine_file: Path | None = None,
    *, channel_models: dict[str, str] | None = None,
) -> dict[str, Any]:
    """`prepare` for a rig whose channels have amps of their own (#128): a
    Carla project for each (`amp-<channel>.carxp`, its plugin named
    `NAM-<channel>`), and one amp patchbay wiring each in front of its own
    channel (`channel_amps_patchbay`). `{"amps": [...], "patchbay",
    "warnings"}`, each amp `read_amps`' entry with its `child`, `model`,
    `values` and `project`.

    A channel whose model is not there gets no amp and plays dry, said
    loudly, as the shared amp's does: the others start. So does one whose
    role the machine file (`machine_file`, the run's) gives other than one
    port, since NAM has one input (#417's review, L6, `role_port`); with no
    machine file to read, the amp is wired from whatever feeds its channel's
    inputs, as the base patchbay has them. With none left,
    `{"warnings"}` alone, and the base patchbay plays every channel dry."""
    entries = read_amps(config)
    warnings: list[str] = _dropped_channel_models(channel_models, {str(e.get("channel")) for e in entries})
    amps: list[dict[str, Any]] = []
    for entry in entries:
        channel = entry.get("channel")
        chosen = (channel_models or {}).get(channel)
        if chosen:
            # The override as `--amp-model` takes one; what runs is stored
            # as `prepare` stores the shared amp's (`amp_live.stored_model`).
            entry = {**entry, "model": chosen if "/" in chosen else f"amp/models/{chosen}"}
        try:
            resolved = resolve_model(entry["model"], root)
        except AmpError as exc:
            warnings.append(
                f"NO AMP on channel {channel}: it plays DRY (straight into Sushi), because "
                f"{str(exc).splitlines()[0]}. Put the model back, or point the channel's amp at "
                "another, then restart the rig")
            continue
        # The channel's role, as the compiled config's `_wiring` says it.
        wiring = (config.get("_wiring") or {}).get(channel) if isinstance(config.get("_wiring"), dict) else None
        role = wiring.get("source") if isinstance(wiring, dict) else None
        port, why = role_port(root, machine_file, role) if role else (None, None)
        if port is None and why and NOT_ONE_PORT in why:
            warnings.append(
                f"NO AMP on channel {channel}: it plays DRY (straight into Sushi), because {why}. Put the "
                "channel on a role of one port, or take its amp: out")
            continue
        runtime.mkdir(parents=True, exist_ok=True)
        project = runtime / f"{amp_child(channel)}.carxp"
        project.write_text(carla_project(resolved, entry["client"]))
        amps.append({**entry, "child": amp_child(channel), "values": dict(entry.get("parameters") or {}),
                     "project": project, "port": port})
    if not amps:
        return {"warnings": warnings}
    patchbay = None
    if base.is_file():
        patchbay = runtime / "rig-amp.qpwgraph"
        wired = channel_amps_patchbay(
            base.read_text(), [(a["client"], channel_inputs_of(config, a["channel"]), a["port"]) for a in amps])
        patchbay.write_text(wired)
        for a in amps:
            missing = unwired_amp(wired, a["client"])
            if missing:
                warnings.append(
                    f"THE AMP OF CHANNEL {a['channel']} IS NOT WIRED: {patchbay.name} has no link "
                    + " and none ".join(missing) + f", because nothing feeds the channel's Sushi inputs "
                    f"in {base.name}. Its Carla will run with the channel going in dry or not at all; "
                    "check that the machine file names the channel's port")
    else:
        warnings.append(
            f"THE CHANNEL AMPS ARE NOT WIRED: there is no patchbay at {base} to wire them into, so "
            "nothing links a channel to its amp")
    return {"amps": amps, "patchbay": patchbay, "warnings": warnings}


# --- reading a .nam model ---------------------------------------------------

# The rig runs at this rate, and NAM does no resampling: a model trained at a
# different rate plays at the wrong pitch and speed with nothing to warn you.
RIG_SAMPLE_RATE = 48000

# NAM A2. Not one model but a container holding several, and the plugin's
# `Quality` control picks which one runs — below 0.5 the first, above it the
# last. An A1 model names its architecture directly ("WaveNet", "LSTM") and has
# a single set of weights, so `Quality` does nothing at all for it.
SLIMMABLE = "SlimmableContainer"


def describe_model(path: Path | str) -> dict[str, Any]:
    """What a `.nam` file declares about itself.

    A `.nam` is plain JSON, and it carries everything worth knowing before
    loading it: the architecture, the sample rate it was trained at, what was
    modelled, and — for A2 — the separate quality tiers inside it.
    """
    path = Path(path)
    try:
        model = json.loads(path.read_text())
    except OSError as exc:
        raise AmpError(f"cannot read {path}: {exc}") from exc
    except ValueError as exc:
        raise AmpError(
            f"{path.name} is not valid JSON, so it is not a .nam model: {exc}"
        ) from exc

    if not isinstance(model, dict) or "architecture" not in model:
        raise AmpError(f"{path.name} has no 'architecture' — not a NAM model file")

    meta = model.get("metadata") or {}
    architecture = model["architecture"]
    tiers = []
    if architecture == SLIMMABLE:
        for index, submodel in enumerate(model.get("config", {}).get("submodels", [])):
            inner = submodel.get("model", {})
            layers = inner.get("config", {}).get("layers", []) or []
            tiers.append({
                "index": index,
                "architecture": inner.get("architecture", "?"),
                "channels": [layer.get("channels") for layer in layers],
                "weights": len(inner.get("weights") or []),
            })
    else:
        layers = model.get("config", {}).get("layers", []) or []
        tiers.append({
            "index": 0,
            "architecture": architecture,
            "channels": [layer.get("channels") for layer in layers],
            "weights": len(model.get("weights") or []),
        })

    try:
        rate = int(float(model.get("sample_rate", 0))) or None
    except (TypeError, ValueError):
        rate = None

    return {
        "name": meta.get("name") or path.stem,
        # What the file calls itself, or None: `name` falls back to the file.
        "declared": meta.get("name") if isinstance(meta.get("name"), str) else None,
        "path": str(path),
        "architecture": architecture,
        "slimmable": architecture == SLIMMABLE,
        "sample_rate": rate,
        "gear_make": meta.get("gear_make"),
        "gear_type": meta.get("gear_type"),
        "modeled_by": meta.get("modeled_by"),
        "trainer": meta.get("trainer"),
        "tiers": tiers,
    }


def quality_hint(tier_count: int, index: int) -> str:
    """Which `Quality` setting selects a tier."""
    if tier_count < 2:
        return "Quality has no effect — this model has a single path"
    if index == 0:
        return "Quality < 0.5"
    if index == tier_count - 1:
        return "Quality > 0.5"
    return "intermediate"


def summarise_model(described: dict[str, Any], rig_rate: int = RIG_SAMPLE_RATE) -> str:
    """`describe_model` as something to read."""
    lines = [f"{described['name']}  ({described['path']})"]
    gear = " / ".join(x for x in (described["gear_make"], described["gear_type"]) if x)
    if gear:
        lines.append(f"  gear      {gear}")
    by = " / ".join(x for x in (described["modeled_by"], described["trainer"]) if x)
    if by:
        lines.append(f"  by        {by}")
    lines.append(
        f"  format    {described['architecture']}"
        + ("  (NAM A2 — Quality selects a tier)" if described["slimmable"] else "")
    )

    rate = described["sample_rate"]
    if rate is None:
        lines.append("  rate      not declared")
    elif rate != rig_rate:
        lines.append(
            f"  rate      {rate} Hz  ** MISMATCH: the rig runs at {rig_rate} Hz **\n"
            "            NAM does no resampling, so this will play at the wrong "
            "pitch and speed."
        )
    else:
        lines.append(f"  rate      {rate} Hz  (matches the rig)")

    tiers = described["tiers"]
    lines.append(f"  {len(tiers)} path(s):")
    for tier in tiers:
        channels = ",".join(str(c) for c in tier["channels"] if c is not None) or "?"
        lines.append(
            f"    [{tier['index']}] {tier['architecture']:8} "
            f"channels={channels:6} {tier['weights']:>8,} weights"
            f"   {quality_hint(len(tiers), tier['index'])}"
        )
    if len(tiers) > 1:
        heaviest = max(t["weights"] for t in tiers)
        lightest = min(t["weights"] for t in tiers)
        if lightest:
            lines.append(
                f"\n  The full path has {heaviest / lightest:.1f}x the parameters of "
                "the lite one.\n  Compare `channels` against other models to judge "
                "relative cost; measure with `sushi-rig top`."
            )
    return "\n".join(lines)


# What `role_port` says of a role of other than one port.
NOT_ONE_PORT = "and NAM has one input"


def role_port(root: Path, machine_file: Path | None = None, role: str | None = None) -> tuple[str | None, str | None]:
    """`(port, None)`: the one physical port the machine file gives `role`
    (the guitar's when None), which an amp is wired from; or `(None, why)`.

    One port or none: NAM has one input, so a role of two ports (a stereo
    pair) or none is no place for an amp, and is refused rather than one of
    its ports guessed at (#128's review, H1 and L6). `machine_file` is the
    run's, the one the base patchbay was generated from; None means this
    host's. Prints nothing: the caller says what it does instead."""
    from .machine import MachineError, MachineSpec, machine_path
    from .patchbay import GUITAR_ROLE

    role = role or GUITAR_ROLE
    path = Path(machine_file) if machine_file else machine_path(Path(root))
    if not path.is_file():
        return None, f"there is no machine file at {path.name} to say which port {role!r} is"
    try:
        machine = MachineSpec.load(path)
    except MachineError as exc:
        return None, str(exc)
    problems = machine.validate()
    if problems:
        # The same refusal `machine check` and `patchbay generate` make. Without
        # it `up --amp-model` was the one path that wired NAM from a machine file
        # every other command rejects.
        return None, f"{path.name} has {len(problems)} problem(s), the first being: {problems[0]}"
    ports = machine.role_ports().get(role) or []
    if len(ports) != 1:
        return None, f"{path.name} gives {role!r} {len(ports)} ports, {NOT_ONE_PORT}"
    return ports[0], None


def guitar_port(root: Path, machine_file: Path | None = None, role: str | None = None) -> str | None:
    """The physical port the machine file gives the guitar, if it says.

    `machine_file` is the one the run was compiled and wired against
    (`up --rig --machine`); None means this host's. It has to be the run's:
    the base patchbay was generated from that file, so the guitar's port in
    any other file feeds nothing in it and `amp_patchbay` then returns the
    base unchanged, the amp running with no link to or from it. Found on
    2026-11-12 with `machines/loopback-test.yaml`, where this read the host's
    file regardless and `rig-amp.qpwgraph` came out without NAM in it.

    None when there is no machine file, or it names no guitar
    role — and then `amp_patchbay` falls back to its old positional rule. That
    fallback is said out loud rather than taken quietly: it is right for a
    single-channel rig and wrong the moment a second channel moves the guitar
    off input 0, and a silently misrouted amp sounds like a broken amp.

    The fallback is the guitar's alone. A shared amp on another role
    (`shared_role`) is never wired by position: `prepare` leaves it unwired
    and says so (#128's review, H1), as `role_port` says why.
    """
    port, why = role_port(root, machine_file, role)
    if port is None:
        if why.startswith("there is no machine file"):
            print(f"warning: no machine file at {why.split(' at ', 1)[1].split(' to say')[0]}, so the amp is "
                  "wired to whatever feeds Sushi's first input rather than to the guitar role", file=sys.stderr)
        else:
            print(f"warning: {why}; wiring the amp by input position instead", file=sys.stderr)
    return port


def prepare(
    config: Path, root: Path, runtime: Path, override_model: str | None = None,
    base: Path | None = None, machine_file: Path | None = None,
    channel_models: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Everything a run needs for the amp, written out and ready.

    `channel_models` is `{channel: override}`, a model chosen for a
    channel's own amp over its rig file's (#128 part 5), as `override_model`
    is for the shared amp: what `restart` brings back after a model change
    of one channel's amp. One for a channel with no amp of its own is
    dropped and said.

    Lives here rather than in the supervisor because all of it is knowledge about
    Carla and about how the amp is wired — the supervisor's job is starting
    processes, not knowing what a `.carxp` contains.

    Returns `{}` when the config describes no amp and none was asked for, which
    is the supervisor's signal to start none.

    Both files are generated per run rather than kept on disk. The Carla project
    has to be, since the model changes with the config; the patchbay has to be so
    it cannot drift from the saved one it is derived from.

    `warnings` is what the caller must say: an amp that was asked for and that
    the patchbay does not wire. Returned, not printed, so it goes out with the
    start's other warnings (`rig.prepare_launch`'s `warn`): `up` prints them,
    and the agent sends them back with the start's answer.
    """
    try:
        compiled = json.loads(Path(config).read_text())
    except (OSError, ValueError):
        compiled = {}
    if isinstance(compiled, dict) and compiled.get(AMPS_KEY):
        # Each channel's own amp (#128): a Carla each, in the rig's group.
        if override_model:
            raise AmpError(
                "--amp-model sets the one shared amp, and this rig gives its channels amps of their "
                "own (" + ", ".join(str(a.get("channel")) for a in read_amps(compiled)) + "): change "
                "a channel's model in its rig file instead")
        base = Path(base) if base is not None else Path(root) / "Patchbay" / "rig.qpwgraph"
        return _prepare_channel_amps(compiled, Path(root), Path(runtime), base, machine_file,
                                     channel_models=channel_models)
    dropped = _dropped_channel_models(channel_models, set())
    if dropped:
        out = prepare(config, root, runtime, override_model, base=base, machine_file=machine_file)
        return {**out, "warnings": [*dropped, *(out.get("warnings") or [])]}
    described = amp_from_config_file(config)
    if override_model and not described:
        # --amp-model against a config with no amp section still gets an amp:
        # auditioning a model on a rig that has never had one is reasonable.
        described = {"model": override_model, "parameters": {}}
    model = model_path(described, override_model)
    if model is None:
        return {}

    try:
        resolved = resolve_model(model, root)
    except AmpError as exc:
        # The rig without the amp, on the base patchbay, which feeds the
        # guitar straight into Sushi: playing dry, and said loudly. Until
        # the rig review of 4 Dec (B1) this refused the whole rig, so a model
        # renamed or deleted was no sound at all. `amp_requested` stays as
        # asked, so the next restart tries the model again.
        return {"warnings": [
            f"NO AMP: the rig started without it, and the guitar plays DRY (straight into Sushi), because "
            f"{str(exc).splitlines()[0]}. Put the model back, or point the rig's amp at another, then "
            "restart the rig"]}
    runtime.mkdir(parents=True, exist_ok=True)
    project = runtime / "amp.carxp"
    project.write_text(carla_project(resolved))

    # qpwgraph maintains whatever patch it loaded, so the amp needs its own file
    # rather than extra connections layered onto the saved one — otherwise the
    # direct guitar-to-Sushi route stays live too and the dry signal sits under
    # the amped one.
    # `base` is the patchbay the amp is wired into: the committed one for a v1
    # config, the one generated from the rig for a v2 rig (#30), which the
    # committed file would wire wrongly past one channel.
    patchbay = None
    warnings: list[str] = []
    base = Path(base) if base is not None else Path(root) / "Patchbay" / "rig.qpwgraph"
    if base.is_file():
        from .patchbay import GUITAR_ROLE

        patchbay = runtime / "rig-amp.qpwgraph"
        role = shared_role(described)
        # `machine_file` is the run's, the one `base` was generated from.
        if role == GUITAR_ROLE:
            _, why = role_port(Path(root), machine_file)
            if why and why.endswith(f" 0 ports, {NOT_ONE_PORT}"):
                # A machine with no guitar port (#128 part 4's review, L1a):
                # Sushi's first input is then another role's, a vocal's on
                # a vocal-only rig, and NAM by position would amp it. Left
                # unwired and said, as a shared amp on another role is.
                port, refused = None, why
            else:
                port, refused = guitar_port(Path(root), machine_file), None
            if port is None and refused is None and why and NOT_ONE_PORT in why:
                # The positional fallback, said with the start's warnings
                # too, not on stderr alone (#417's re-review), where the
                # machine file gives the guitar more than one port. NAM has
                # one input, so only what feeds Sushi's first input goes
                # through it (L1b): the role's other port stays dry.
                warnings.append(
                    f"THE AMP IS WIRED BY POSITION: {why}, so the amp is in front of whatever feeds "
                    f"Sushi's first input, not the guitar's port, and the second port stays dry: a stereo "
                    f"channel on {GUITAR_ROLE} plays its second half without the amp. Give {GUITAR_ROLE} "
                    "one port in the machine file")
        else:
            # Never by position (#128's review, H1): Sushi's first input is
            # the guitar's, and an amp meant for another role guessed onto
            # it amps the wrong channel and leaves its own dry.
            port, refused = role_port(Path(root), machine_file, role)
        # The guitar's tuner hears the string dry (#58): its link is not the amp's.
        try:
            dry = dry_inputs_of(json.loads(Path(config).read_text()))
        except (OSError, ValueError):
            dry = []
        wired = base.read_text() if refused else amp_patchbay(base.read_text(), port, dry_inputs=dry)
        patchbay.write_text(wired)
        missing = unwired_amp(wired)
        if missing:
            whose = "the guitar's port" if role == GUITAR_ROLE else f"the port of {role!r}"
            if refused and role == GUITAR_ROLE:
                why = (f"{refused}: with no port for {GUITAR_ROLE}, Sushi's first input is another role's, "
                       "and the amp is not put in front of it by position")
            elif refused:
                why = f"the shared amp sits on {role!r} and {refused}"
            elif port is not None:
                why = f"{whose}, {port}, feeds no Sushi input in {base.name}"
            else:
                why = f"nothing feeds Sushi's first input in {base.name}"
            warnings.append(
                f"THE AMP IS NOT WIRED: {patchbay.name} has no link "
                + " and none ".join(missing)
                + f", because {why}. Carla will run {model} with the guitar going "
                "in dry or not at all, while everything looks healthy; check that "
                "the machine file names the port the guitar is on and the patchbay "
                "routes it into Sushi"
            )
    else:
        warnings.append(
            f"THE AMP IS NOT WIRED: there is no patchbay at {base} to wire it "
            f"into, so nothing links the guitar to it. Carla will run {model} "
            "with the guitar going in dry or not at all"
        )

    return {
        "model": model,
        "values": dict(described.get("parameters") or {}),
        "project": project,
        "patchbay": patchbay,
        "warnings": warnings,
    }
