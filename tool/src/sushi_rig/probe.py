"""Read LV2 plugin metadata from the installed bundles, via lilv.

This answers the questions you need settled *before* committing a plugin to a
rig — which is the whole friction issue #15 exists to remove. Today you
hand-author a yaml block, emit, and only then discover whether the plugin
loads, what its parameters are really called, or whether it can be configured
from a config file at all.

Everything here is derived, never guessed. lilv reads the plugin's own TTL,
so the values are the plugin author's declarations rather than our inference.

`lilv` is a system package (`python3-lilv`), not a pip dependency — the venv
only sees it when created with `--system-site-packages`. Imported lazily with
a clear message if missing, matching how `live.py` handles elkpy.

## Why `config_drivable` is the field that matters

A plugin whose state lives entirely in control ports can be fully described by
a Sushi config. A plugin that keeps state *outside* them — a file path, a
loaded model, a sample — reaches it through the LV2 `patch:`/`state:`
extensions, which **Sushi does not support**. Such a plugin loads happily and
then silently ignores the part you cared about.

Three signals, all read from the plugin's own TTL, and all three must be clear:

- **atom ports** — the usual transport for `patch:` messages; one the plugin
  declares `lv2:connectionOptional` does not count, since it runs with
  nothing there (`is_config_drivable`, #177), and nor does an output, which
  carries what the plugin says (MIDI it writes, notes to its own GUI) and
  never state set into it (GxTuner's MIDI out, #58), and nor does an input
  that carries MIDI events and nothing else (`atom:supports midi:MidiEvent`
  alone): where a synth hears notes and performance messages, which Sushi
  sends it from the track's MIDI connections, and no `patch:` or `state:`
  message (mda JX10 and DX10, #285)
- **`patch:writable`** — properties the plugin expects to be *set*, which for a
  model loader is the model path
- **`state:interface`** in `lv2:extensionData` — the plugin implements LV2 state
  save/restore, i.e. it has state that control ports alone cannot capture

Checking atom ports alone is not enough, and the counter-example is exactly the
case you'd most want caught: `zeroconvolv`, an impulse-response convolver,
declares **no** atom ports and **no** `patch:writable`, yet is obviously not
config-drivable — it reports zero control parameters because its entire
behaviour comes from an IR file. Only `state:interface` gives it away. Judging
it by atom ports would have marked an IR loader as fully configurable.

## Why the flags matter more than they look

`logarithmic` is the one worth calling out. The retired Open Stage Control
panel (`panel.py`, #139) decided fader scaling with a domain heuristic
(`LOG_SCALE_DOMAIN_THRESHOLD`), and the page still does for a plugin with no
profile (rig.js `makeControl`), because Sushi normalises every port
linearly and drops the hint. But the hint exists in the TTL, and lilv can read
it. That makes it available to replace a guess with the plugin author's actual
declaration.

Note the deliberate scope limit: this module **reads and reports**. It does not
write a catalogue file and it does not curate which parameters are worth
showing. Those are judgment calls, and mixing them into generated data is what
makes generated data impossible to regenerate safely.
"""

from __future__ import annotations

import sys
from typing import Any

# LV2 URIs that aren't exposed as lilv namespace shortcuts.
_ATOM_PORT = "http://lv2plug.in/ns/ext/atom#AtomPort"
_CONNECTION_OPTIONAL = "http://lv2plug.in/ns/lv2core#connectionOptional"
_ATOM_SUPPORTS = "http://lv2plug.in/ns/ext/atom#supports"
_MIDI_EVENT = "http://lv2plug.in/ns/ext/midi#MidiEvent"
_PORT_PROPS = "http://lv2plug.in/ns/ext/port-props#"
_LOGARITHMIC = _PORT_PROPS + "logarithmic"
_PATCH_WRITABLE = "http://lv2plug.in/ns/ext/patch#writable"
_STATE_INTERFACE = "http://lv2plug.in/ns/ext/state#interface"
_LV2_MINOR = "http://lv2plug.in/ns/lv2core#minorVersion"
_LV2_MICRO = "http://lv2plug.in/ns/lv2core#microVersion"
_UNITS_NS = "http://lv2plug.in/ns/extensions/units#"


def _each(collection):
    """The items of a lilv collection (or of nothing, for None), walked with
    `next()` on what `iter(collection)` returns.

    lilv's `Collection.__iter__` returns an `Iter` that defines `__next__` and
    no `__iter__`. A `for` statement tolerates that, but on Python 3.13 a
    comprehension, `list()` or `sorted()` over it raises "'Iter' object is not
    iterable" (found running test_probe on 3.13 with python3-lilv 0.24.22). So
    every walk of a lilv collection goes through here, and nothing here needs
    the iterator to be iterable itself.
    """
    if collection is None:
        return
    iterator = iter(collection)
    while True:
        try:
            item = next(iterator)
        except StopIteration:
            return
        yield item


def _world():
    try:
        import lilv
    except ImportError:
        sys.exit(
            "lilv not found. It's a system package, not a pip one:\n"
            "  sudo apt install python3-lilv liblilv-dev\n"
            "and the venv must be created with --system-site-packages to see it."
        )
    world = lilv.World()
    world.load_all()
    return world


def _node_float(node) -> float | None:
    # lilv's Node.__float__ refuses integer literals, so a range or default
    # declared as `lv2:minimum -24` used to come back None rather than -24.0.
    # On a stock Ubuntu LV2 install that was 996 of 2212 control input ports,
    # DISTRHO's 3-band EQ among them (declared -24..24 dB, reported as None).
    # The literal's own text is the value, so fall back to parsing it.
    if node is None:
        return None
    try:
        return float(node)
    except (TypeError, ValueError):
        pass
    try:
        return float(str(node))
    except (TypeError, ValueError):
        return None


def _unit_symbol(world, port) -> str | None:
    """The `units:symbol` of the unit a port declares, or None if it declares
    no unit or the symbol doesn't resolve.

    The one lookup shared by describe() and parameter_units(), so the two can't
    disagree. The unit node is used as-is: a unit may be declared inline as a
    blank node (MaBitcrush's `bits`), and going through its string form and
    new_uri() raises on those. parameter_units() then crashed on plugins its
    docstring promises it tolerates. If a port names several units, the last
    that resolves wins, as it always has.
    """
    symbol_pred = world.new_uri(_UNITS_NS + "symbol")
    symbol = None
    for node in _each(port.get_value(world.new_uri(_UNITS_NS + "unit"))):
        resolved = world.get(node, symbol_pred, None)
        if resolved is not None:
            symbol = str(resolved)
    return symbol


def _port_scale_points(port) -> list[dict[str, Any]]:
    """The port's scale points (its named detents), as read from lilv."""
    return scale_points_from(
        [
            (str(point.get_value()), str(point.get_label()))
            for point in _each(port.get_scale_points())
            if point.get_value() is not None and point.get_label() is not None
        ]
    )


def version_from_literals(minor: list[str], micro: list[str]) -> str | None:
    """`"<minor>.<micro>"` from the lexical values of lv2:minorVersion and
    lv2:microVersion, or None unless each is declared exactly once as an integer.

    Pure, so the rule is testable without an LV2 install. None of the installed
    plugins declares two values. If one did, neither would be the plugin's
    version, and picking one would be a guess.
    """
    if len(minor) != 1 or len(micro) != 1:
        return None
    try:
        return f"{int(minor[0])}.{int(micro[0])}"
    except ValueError:
        return None


def scale_points_from(pairs: list[tuple[str, str]]) -> list[dict[str, Any]]:
    """`{"value", "label"}` dicts from (value, label) lexical pairs, sorted by value.

    Values go through float() on their lexical form, not lilv's Node.__float__:
    lilv refuses integer literals there ("node 0 is not a float"), and
    rubberband's crispness points are integers. A point whose value isn't
    numeric is left out rather than aborting a whole scan, the same tolerance
    describe() gives a missing plugin class.
    """
    points = []
    for raw_value, label in pairs:
        try:
            value = float(raw_value)
        except ValueError:
            continue
        points.append({"value": value, "label": label})
    return sorted(points, key=lambda p: p["value"])


def _describe_port(world, plugin, port) -> dict[str, Any]:
    lv2 = world.ns.lv2
    default, minimum, maximum = port.get_range()
    described = {
        "symbol": str(port.get_symbol()),
        "name": str(port.get_name()),
        "min": _node_float(minimum),
        "max": _node_float(maximum),
        "default": _node_float(default),
        "toggled": port.has_property(world.new_uri(str(lv2.toggled))),
        "integer": port.has_property(world.new_uri(str(lv2.integer))),
        "enumeration": port.has_property(world.new_uri(str(lv2.enumeration))),
        "logarithmic": port.has_property(world.new_uri(_LOGARITHMIC)),
    }
    # The profile validator checks restated facts against probe. Without units
    # and option labels it cannot verify them, so a profile that says "dB" or
    # names a detent would go unchecked. Absent means the plugin declares
    # nothing, so the key is omitted rather than set to null.
    unit = _unit_symbol(world, port)
    if unit is not None:
        described["unit"] = unit
    points = _port_scale_points(port)
    if points:
        described["scale_points"] = points
    return described


def is_config_drivable(
    atom_ports: int, patch_writables: list[str], state_interface: bool,
    optional_atom_ports: int = 0, output_atom_ports: int = 0, midi_atom_inputs: int = 0,
) -> bool:
    """Whether a Sushi JSON config can fully describe this plugin's state.

    Pure and separate from lilv so the rule itself is testable without an LV2
    install, and so the reasoning stays in one place rather than inline in a
    200-line extraction function. See the module docstring for why all three
    signals are needed — checking atom ports alone passes an IR convolver.

    An atom port the plugin declares `lv2:connectionOptional` does not count
    (`optional_atom_ports` of the `atom_ports`): the plugin runs with nothing
    connected there, so whatever it carries cannot be state it needs, and a
    plugin that takes state by `patch:` still declares a `patch:writable` or
    `state:interface`, either of which still makes it not drivable. Calf's
    Envelope Filter is the case (#177): its two atom ports, MIDI and Calf's
    own messages, are both optional, and Sushi sets every control it has.

    Nor does an atom output that is not optional (`output_atom_ports`, of the
    `atom_ports` and not among the optional ones): a plugin writes to it and
    never reads state from it, and one that takes state still declares a
    `patch:writable` or `state:interface`. GxTuner is the case (#58): its one
    atom port is the MIDI it writes while its `MIDI_ON` is 1. x42's tuner
    (tuna) is still not drivable: it has an atom input as well.

    Nor does an atom input that carries MIDI events and nothing else
    (`midi_atom_inputs`, of the `atom_ports` and neither optional nor an
    output): it declares `atom:supports midi:MidiEvent` and no other type, so
    it is where a synth hears notes and performance messages (bend,
    aftertouch, CCs, Program Change), which Sushi sends it from the track's
    MIDI connections, and it takes no `patch:` or `state:` message. That is
    not to say MIDI cannot change its sound: a Program Change may load one
    of its own presets, and a CC may move a setting, inside the plugin and
    out of sight of its control ports and the page. What a rig sends it is
    the compiler's to keep to notes and performance messages that leave its
    settings alone (#286). A synth
    that keeps state as well still declares a `patch:writable` or
    `state:interface`, either of which still makes it not drivable: Calf
    Monosynth declares `state:interface`. mda JX10 and DX10 are the case
    (#285): each has one atom input, `event_in`, MIDI alone, and every sound
    it makes is set by its control ports. An input that supports anything
    beside MIDI (`atom:Property`, `patch:Message`, time:Position), or that
    declares nothing it supports (x42's tuner), still counts.
    """
    required_atom_ports = atom_ports - optional_atom_ports - output_atom_ports - midi_atom_inputs
    return required_atom_ports == 0 and not patch_writables and not state_interface


def carries_only_midi(supported: list[str]) -> bool:
    """Whether an atom port that declares `atom:supports` for each of
    `supported` (event type URIs) carries MIDI events and nothing else. A
    port that declares none carries what the plugin likes, so it is not."""
    return set(supported) == {_MIDI_EVENT}


def describe(plugin, world) -> dict[str, Any]:
    """Everything deterministically knowable about one plugin."""
    lv2 = world.ns.lv2
    atom_port = world.new_uri(_ATOM_PORT)

    parameters: list[dict[str, Any]] = []
    audio_in = audio_out = atom_ports = optional_atom_ports = output_atom_ports = midi_atom_inputs = 0
    supports = world.new_uri(_ATOM_SUPPORTS)

    for i in range(plugin.get_num_ports()):
        port = plugin.get_port_by_index(i)
        is_input = port.is_a(lv2.InputPort)
        if port.is_a(lv2.ControlPort) and is_input:
            parameters.append(_describe_port(world, plugin, port))
        elif port.is_a(lv2.AudioPort):
            if is_input:
                audio_in += 1
            else:
                audio_out += 1
        if port.is_a(atom_port):
            atom_ports += 1
            if port.has_property(world.new_uri(_CONNECTION_OPTIONAL)):
                optional_atom_ports += 1
            elif not is_input:
                output_atom_ports += 1
            elif carries_only_midi([str(n) for n in _each(port.get_value(supports))]):
                midi_atom_inputs += 1

    try:
        plugin_class = str(plugin.get_class().get_label())
    except Exception:
        # A plugin may declare no class, or one lilv can't label. That's a
        # gap in its metadata, not an error worth aborting a whole scan for.
        plugin_class = None

    patch_writables = [str(n) for n in _each(plugin.get_value(world.new_uri(_PATCH_WRITABLE)))]
    extension_data = [
        str(n) for n in _each(plugin.get_value(world.new_uri(str(lv2.extensionData))))
    ]
    state_interface = _STATE_INTERFACE in extension_data

    described = {
        "uri": str(plugin.get_uri()),
        "name": str(plugin.get_name()),
        "class": plugin_class,
        "bundle": str(plugin.get_bundle_uri()).replace("file://", "").rstrip("/"),
        "audio_in": audio_in,
        "audio_out": audio_out,
        "atom_ports": atom_ports,
        "optional_atom_ports": optional_atom_ports,
        "output_atom_ports": output_atom_ports,
        "midi_atom_inputs": midi_atom_inputs,
        "patch_writables": patch_writables,
        "state_interface": state_interface,
        "config_drivable": is_config_drivable(
            atom_ports, patch_writables, state_interface, optional_atom_ports, output_atom_ports,
            midi_atom_inputs,
        ),
        "parameters": parameters,
    }
    # Same purpose as the per-port units and scale points: the profile validator
    # checks a restated version against this. Absent stays absent, never guessed.
    version = version_from_literals(
        [str(n) for n in _each(plugin.get_value(world.new_uri(_LV2_MINOR)))],
        [str(n) for n in _each(plugin.get_value(world.new_uri(_LV2_MICRO)))],
    )
    if version is not None:
        described["version"] = version
    return described


def probe(uri: str | None = None) -> list[dict[str, Any]]:
    """Describe one plugin by URI, or every installed plugin when uri is None."""
    world = _world()
    plugins = world.get_all_plugins()

    if uri is not None:
        plugin = plugins.get_by_uri(world.new_uri(uri))
        if plugin is None:
            sys.exit(
                f"no LV2 plugin with URI {uri!r} is installed.\n"
                "Check LV2_PATH — the rig sets it to plugins/ alone, so a plugin "
                "that exists system-wide is deliberately invisible here."
            )
        return [describe(plugin, world)]

    return sorted(
        (describe(p, world) for p in _each(plugins)),
        key=lambda d: d["uri"],
    )


def summarise(described: list[dict[str, Any]]) -> str:
    """One line per plugin — the form that's actually readable when scanning
    a whole install for candidates."""
    lines = []
    for d in described:
        flag = "" if d["config_drivable"] else "  STATE"
        lines.append(
            f"{len(d['parameters']):4d}p "
            f"{d['audio_in']}in/{d['audio_out']}out{flag:6s}  "
            f"{(d['class'] or '-')[:22]:24s} {d['name'][:28]:30s} {d['uri']}"
        )
    return "\n".join(lines)


def parameter_units(uri: str) -> dict[str, str]:
    """Unit symbols ("dB", "Hz", "ms") for a plugin's ports, keyed by parameter name.

    Sushi's gRPC ParameterInfo has a `unit` field, but its LV2 wrapper leaves it
    empty — checked against a running rig on a plugin whose ports all declare
    `units:unit`. The units are only in the plugin's own turtle, so reading them
    means going to lilv, as `probe` already does.

    Returns `{}` rather than raising if lilv is missing or the plugin isn't
    installed: units are a labelling nicety, and a control with bare numbers
    is far better than no control at all.
    """
    try:
        import lilv  # noqa: F401 - presence check; _world does the import
    except ImportError:
        return {}

    world = _world()
    matches = [p for p in _each(world.get_all_plugins()) if str(p.get_uri()) == uri]
    if not matches:
        return {}
    plugin = matches[0]

    units = {}
    for index in range(plugin.get_num_ports()):
        port = plugin.get_port_by_index(index)
        symbol = _unit_symbol(world, port)
        if symbol is not None:
            units[str(port.get_name())] = symbol
    return units
