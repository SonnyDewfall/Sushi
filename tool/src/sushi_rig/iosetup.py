"""The set-up screens' decisions (#408): this machine's devices, an edit of
the machine file, and whether a layout of a rig on a machine fits Sushi.

`docs/design/io-setup.md` is the design. agent.py's set-up block is the
routes; everything they decide is here, and pure but for `rigs_using` and
`check_layout`, which read config/rigs/ and compile.

- **Devices** (`devices_answer`): one pw-dump snapshot's devices and their
  physical ports (`devices.from_pw_dump`), each port with the roles and
  controllers of the machine file that name it, and a warning for each
  role or controller whose port is not in the graph. Unplugged is a
  warning, never a refusal: a rig file may name a device that is at home.
- **An edit of the machine file** (`edit_request`, `edited`,
  `machine_edit`): the screen changes roles (their ports, `mono_to_stereo`,
  `label`, `kind`; a role added or taken away) and a controller's `port`
  and `label`, nothing else. The edit is applied to the file as it is,
  checked as `machine check` checks a file, refused when it takes away a
  role a rig of config/rigs/ still uses, and written through
  `yamlmerge.merged`, so every comment and every key the screen does not
  know stays as it was. Nothing here writes: the route writes, and only on
  the user's Save.
- **A layout** (`check_layout`): a rig file and a machine file, compiled
  and wired exactly as `up --rig` would (`rig.compile_rig_draft`), so the
  screen and the compiler cannot disagree on what fits. Its refusals are
  the compiler's words. From the compiled config it reads which of Sushi's
  8 inputs and 8 outputs each track uses, and how many tracks there are.
  The one check of its own is the 32 tracks: Sushi's engine holds 32
  (`MAX_TRACKS`), and the compiler does not count them because no rig it
  accepts today comes near. Amps per channel (#128) and recording groups
  (#400) are the compiler's when they land; here they are only what the
  compiled config shows.
"""

from __future__ import annotations

import copy
import hashlib
import re
from pathlib import Path
from typing import Any

from . import devices as devices_module
from .machine import ROLE_KINDS, MachineError, MachineSpec
from .rigfile import MAX_FRONTEND_CHANNELS

# Sushi's engine: `MAX_TRACKS` in audio_engine.cpp (32, as 1.3.0 has it).
MAX_TRACKS = 32
# A role the screen adds: what a rig file can name and a person can type.
# Lowercase words and digits joined by "-", as every role written so far.
ROLE_KEY = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_ROLE_EDIT_KEYS = ("ports", "mono_to_stereo", "label", "kind")
_CONTROLLER_EDIT_KEYS = ("port", "label")


class EditRequestError(ValueError):
    """A body of the wrong shape: the route's 400."""


def text_hash(text: str) -> str:
    """What the screen sends back with a save, so a file changed since it
    was read (by hand, or by another page) is refused, not overwritten."""
    return hashlib.sha256(text.encode()).hexdigest()


# --------------------------------------------------------------------------- #
# The devices
# --------------------------------------------------------------------------- #

def _role_kind(role: str, written: Any, ports: list[str], directions: dict[str, str]) -> str | None:
    """A role's kind: as written, or from its ports' direction in the graph
    (a capture reads as an instrument, a playback as an output), or from its
    name; None when nothing says."""
    if written in ROLE_KINDS:
        return written
    seen = {directions[p] for p in ports if p in directions}
    if seen == {"out"}:
        return "instrument"
    if seen == {"in"}:
        return "output"
    if role.endswith("-in"):
        return "instrument"
    if role.endswith("-out"):
        return "output"
    return None


def devices_answer(machine: MachineSpec, dump: str | None, graph_error: str | None = None) -> dict[str, Any]:
    """`GET /devices`'s answer: `devices` (None when there is no snapshot,
    with `graph_error` saying why), `roles` and `controllers` as the machine
    file has them, each with `present` (None without a snapshot), and
    `warnings`, one line each.

    A port is `{alias, direction, media, monitor, named}`: `direction` from
    the rig's side, "from" for a port it reads (a capture, a MIDI device's
    sending port) and "to" for one it writes; `named`, the roles and
    controllers that name it."""
    found = None if dump is None else devices_module.from_pw_dump(dump, include_monitors=True)
    labels = machine.labels()
    kinds = machine.role_kinds()
    role_ports = machine.role_ports()
    controllers = machine.controllers if isinstance(machine.controllers, dict) else {}
    directions = {p.alias: p.direction for d in (found or []) for p in d.ports}

    named: dict[str, list[dict[str, str]]] = {}
    for role, ports in role_ports.items():
        for port in ports:
            named.setdefault(port, []).append({"role": role, "label": labels.get(role, role)})
    for name, spec in controllers.items():
        port = spec.get("port") if isinstance(spec, dict) else None
        if isinstance(port, str):
            named.setdefault(port, []).append({"controller": name, "label": labels.get(name, name)})

    warnings: list[str] = []
    roles = {}
    for role, ports in role_ports.items():
        value = machine.roles[role]
        missing = None if found is None else [p for p in ports if p not in directions]
        kind = _role_kind(role, kinds.get(role), ports, directions)
        roles[role] = {
            "label": labels.get(role, role), "kind": kind, "kind_written": kinds.get(role) is not None,
            "ports": ports, "mono_to_stereo": isinstance(value, dict) and value.get("mono_to_stereo") is True,
            "present": None if missing is None else not missing, "missing": missing,
        }
        if missing:
            warnings.append(f"{labels.get(role, role)} ({role}): {', '.join(missing)} "
                            f"{'is' if len(missing) == 1 else 'are'} not plugged in")
        seen = {directions[p] for p in ports if p in directions}
        if kinds.get(role) == "output" and "out" in seen:
            warnings.append(f"{labels.get(role, role)} ({role}) is an output, but its ports are ones the rig "
                            "reads from")
        elif kinds.get(role) in ("instrument", "mic") and "in" in seen:
            warnings.append(f"{labels.get(role, role)} ({role}) is {'a mic' if kinds[role] == 'mic' else 'an instrument'}, "
                            "but its ports are ones the rig writes to")
    controllers_out = {}
    for name, spec in controllers.items():
        port = spec.get("port") if isinstance(spec, dict) else None
        present = None if found is None or not isinstance(port, str) else port in directions
        controllers_out[name] = {"label": labels.get(name, name), "port": port,
                                 "type": spec.get("type") if isinstance(spec, dict) else None, "present": present}
        if present is False:
            warnings.append(f"{labels.get(name, name)} ({name}): {port} is not plugged in")

    devices = None
    if found is not None:
        devices = [{
            "name": d.name, "api": d.api, "bus": d.bus,
            "ports": [{"alias": p.alias, "direction": "from" if p.is_source else "to", "media": p.media,
                       "monitor": p.monitor, "named": named.get(p.alias, [])} for p in d.ports],
        } for d in found]
    return {"devices": devices, "graph_error": graph_error, "roles": roles, "controllers": controllers_out,
            "warnings": warnings, "options": machine_options(roles, controllers_out)}


# What a port can be named as, by which way it goes: the Devices screen's
# dropdown for a port the rig reads from, and for one it writes to.
PORT_KINDS = {"from": ["instrument", "mic"], "to": ["output"]}


def machine_options(roles: dict[str, Any], controllers: dict[str, Any]) -> dict[str, Any]:
    """The option lists the set-up screens' dropdowns need from the machine
    file (Sonny, 24 Dec: dropdowns wherever possible): `inputs`, the roles a
    channel can come from; `outputs`, those the master can go to; `kinds`,
    what a port can be named as (`PORT_KINDS`); `controllers`. Each option
    is `{"value", "label", "present"}`, `value` what the files hold. A role
    with no kind and nothing to tell it by is offered in both lists. The amp
    models are `GET /amp/models`'s."""
    def option(key: str, entry: dict[str, Any]) -> dict[str, Any]:
        return {"value": key, "label": entry["label"], "present": entry["present"]}

    return {
        "inputs": [option(k, v) for k, v in roles.items() if v["kind"] in ("instrument", "mic", None)],
        "outputs": [option(k, v) for k, v in roles.items() if v["kind"] in ("output", None)],
        "kinds": PORT_KINDS,
        "controllers": [option(k, v) for k, v in controllers.items()],
    }


# The role the shared amp sits on when the rig's `amp:` names none (#128).
SHARED_AMP_INPUT = "guitar-in"


def rig_options(rig_raw: Any) -> dict[str, Any]:
    """The option lists a rig's dropdowns need: `groups`, its recording
    groups and None (#400: `recording.groups`, none without `recording:`);
    `amp_forms`, the rig-level choice (ADR-0003); `amp_form`, the one it
    uses ("shared" for a rig-level `amp:`, "channel" for a channel's, None
    for neither); `amps`, what a channel may choose in that form: "none"
    always (Sonny, 24 Dec: any channel can have no amp), with "shared" or
    "own". How a channel opts out of the shared amp is #128's to name.

    The shared amp sits on one role: `amp_input`, the rig-level `amp:`'s
    `input:` (#128), guitar-in without one. `channel_amps` gives each
    channel its choices, by name: "The shared amp" is offered to a channel
    on that role and disabled, with the reason, for any other: the shared
    amp serves one input only (Sonny, 24 Dec), and the compiler refuses two
    inputs through it, a refusal `check_layout` passes on as it stands."""
    raw = rig_raw if isinstance(rig_raw, dict) else {}
    recording = raw.get("recording")
    groups = recording.get("groups") if isinstance(recording, dict) else None
    channels = [c for c in raw.get("channels") or [] if isinstance(c, dict)]
    form = "shared" if raw.get("amp") is not None else "channel" if any(c.get("amp") for c in channels) else None
    amp = raw.get("amp")
    on = amp.get("input") if isinstance(amp, dict) and isinstance(amp.get("input"), str) else SHARED_AMP_INPUT

    def choices(channel: dict[str, Any]) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = [{"value": "none", "disabled": False, "reason": None}]
        if form == "shared":
            off = channel.get("input") != on
            out.append({"value": "shared", "disabled": off, "reason": f"the shared amp is on {on}; use an amp per channel to amp a second input" if off else None})
        elif form == "channel":
            out.append({"value": "own", "disabled": False, "reason": None})
        return out

    return {
        "amp_input": on if form == "shared" else None,
        "channel_amps": {c["name"]: choices(c) for c in channels if isinstance(c.get("name"), str)},
        "groups": [*(g for g in groups or [] if isinstance(g, str)), None],
        "amp_forms": ["shared", "channel"],
        "amp_form": form,
        "amps": ["none", *({"shared": ["shared"], "channel": ["own"]}.get(form or "", []))],
    }


# --------------------------------------------------------------------------- #
# An edit of the machine file
# --------------------------------------------------------------------------- #

def edit_request(body: Any) -> dict[str, dict[str, Any]]:
    """`{"roles": {key: entry | None}, "controllers": {key: {"port"?,
    "label"?}}}`, both optional, or `EditRequestError`. A role's entry is
    `{"ports": [...], "mono_to_stereo"?, "label"?, "kind"?}`, the whole role
    as it is to be; None takes the role away. A controller's names only what
    changes; a `label` of None takes the label away."""
    if not isinstance(body, dict):
        raise EditRequestError("the body must be a JSON object")
    unknown = [k for k in body if k not in ("roles", "controllers", "hash")]
    if unknown:
        raise EditRequestError(f"unknown key {unknown[0]!r}: an edit has roles and controllers")
    roles = {} if body.get("roles") is None else body["roles"]
    controllers = {} if body.get("controllers") is None else body["controllers"]
    if not isinstance(roles, dict) or not isinstance(controllers, dict):
        raise EditRequestError("roles and controllers must each be an object, keyed by name")
    for key, entry in roles.items():
        if entry is None:
            continue
        if not isinstance(entry, dict) or "ports" not in entry:
            raise EditRequestError(f"role {key!r}: give the role as it is to be, with its ports, or null")
        extra = [k for k in entry if k not in _ROLE_EDIT_KEYS]
        if extra:
            raise EditRequestError(f"role {key!r}: unknown key {extra[0]!r} (the screen edits "
                                   f"{', '.join(_ROLE_EDIT_KEYS)})")
    for key, entry in controllers.items():
        if not isinstance(entry, dict) or not entry:
            raise EditRequestError(f"controller {key!r}: give what changes, its port or its label")
        extra = [k for k in entry if k not in _CONTROLLER_EDIT_KEYS]
        if extra:
            raise EditRequestError(f"controller {key!r}: the screen edits only its port and label, "
                                   f"not {extra[0]!r}")
    return {"roles": roles, "controllers": controllers}


def _role_written(entry: dict[str, Any], had: Any) -> Any:
    """A role as the file will hold it: the short form (a list of ports)
    where it says nothing more and was written short, else the long form,
    with only the keys that say something."""
    out: dict[str, Any] = {"ports": list(entry["ports"])}
    if entry.get("mono_to_stereo") is True:
        out["mono_to_stereo"] = True
    elif entry.get("mono_to_stereo") not in (None, False):
        out["mono_to_stereo"] = entry["mono_to_stereo"]  # validate() says what is wrong with it
    for key in ("label", "kind"):
        if entry.get(key) is not None:
            out[key] = entry[key]
    if list(out) == ["ports"] and not isinstance(had, dict):
        return out["ports"]
    # Keys in the order the file had them, then new ones.
    if isinstance(had, dict):
        order = [k for k in had if k in out] + [k for k in out if k not in had]
        out = {k: out[k] for k in order}
    return out


def edited(data: dict[str, Any], edit: dict[str, dict[str, Any]]) -> tuple[dict[str, Any], list[str]]:
    """`(the machine file's data with `edit` applied, problems)`: the
    problems are an edit that cannot be applied (a controller the file does
    not have, a new role's key past the naming rule). Whether the result is
    a valid machine file is `MachineSpec.validate`'s."""
    out = copy.deepcopy(data)
    problems: list[str] = []
    roles = out.get("roles")
    if not isinstance(roles, dict):
        roles = {}
        if edit["roles"]:
            out["roles"] = roles
    for key, entry in edit["roles"].items():
        if entry is None:
            if key not in roles:
                problems.append(f"there is no role {key!r} to take away")
            roles.pop(key, None)
            continue
        if key not in roles and not (isinstance(key, str) and ROLE_KEY.match(key)):
            problems.append(f"{key!r} is not a name a rig can use: lowercase letters and digits, "
                            "words joined by -")
            continue
        roles[key] = _role_written(entry, roles.get(key))
    controllers = out.get("controllers")
    for key, entry in edit["controllers"].items():
        spec = controllers.get(key) if isinstance(controllers, dict) else None
        if not isinstance(spec, dict):
            problems.append(f"there is no controller {key!r}: the screen names a controller's port, "
                            "and does not add one")
            continue
        for field in _CONTROLLER_EDIT_KEYS:
            if field not in entry:
                continue
            if entry[field] is None:
                spec.pop(field, None)
            else:
                spec[field] = entry[field]
    return out, problems


def rigs_using(root: Path) -> dict[str, list[str]]:
    """role -> the rigs of config/rigs/ whose file names it (a channel's
    `input`, the master's `output`), read as the files stand. A file that
    will not read is passed over: what it names is not known, and the rigs
    route says so for it."""
    import yaml

    using: dict[str, list[str]] = {}
    folder = Path(root) / "config" / "rigs"
    for path in sorted(folder.glob("*.yaml")) if folder.is_dir() else []:
        try:
            raw = yaml.safe_load(path.read_text())
        except Exception:  # noqa: BLE001 -- see the docstring
            continue
        if not isinstance(raw, dict):
            continue
        named = [c.get("input") for c in raw.get("channels") or [] if isinstance(c, dict)]
        master = raw.get("master")
        named.append(master.get("output") if isinstance(master, dict) else None)
        for role in named:
            if isinstance(role, str) and path.stem not in using.setdefault(role, []):
                using[role].append(path.stem)
    return using


def machine_edit(text: str, edit: dict[str, dict[str, Any]], using: dict[str, list[str]],
                 name: str = "the machine file") -> dict[str, Any]:
    """An edit of the machine file whose text is `text`, checked:
    `{"text", "data", "problems"}`, `text` the file as it would be written
    (None when there are problems), `problems` every reason it would not:
    the edit's own, `machine check`'s on the result, and a role taken away
    that a rig uses (`using`, from `rigs_using`)."""
    import yaml

    from . import yamlmerge

    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        return {"text": None, "data": None, "problems": [f"{name} is not valid YAML: {exc}"]}
    if not isinstance(data, dict):
        return {"text": None, "data": None, "problems": [f"{name} is not a mapping"]}
    after, problems = edited(data, edit)
    for key, entry in edit["roles"].items():
        if entry is None and using.get(key):
            rigs = using[key]
            problems.append(f"{key} cannot go: {', '.join(rigs)} {'uses' if len(rigs) == 1 else 'use'} it. "
                            "Change the rig first")
    if problems:
        return {"text": None, "data": after, "problems": problems}
    try:
        new_text = yamlmerge.merged(text, after) if after != data else text
    except Exception as exc:  # noqa: BLE001 -- yamlmerge refuses rather than drop a comment
        return {"text": None, "data": after,
                "problems": [f"{name} could not be written without losing what it says: {exc}"]}
    try:
        spec = MachineSpec.from_text(new_text)
    except MachineError as exc:
        return {"text": None, "data": after, "problems": [str(exc)]}
    problems = spec.validate()
    if problems:
        return {"text": None, "data": after, "problems": [f"{name}: {p}" for p in problems]}
    if yaml.safe_load(new_text) != after:
        return {"text": None, "data": after, "problems": [f"{name}: the write would not read back as the edit"]}
    return {"text": new_text, "data": after, "problems": []}


# --------------------------------------------------------------------------- #
# A layout
# --------------------------------------------------------------------------- #

def layout_of(compiled: dict[str, Any]) -> dict[str, Any]:
    """Which track uses each of Sushi's inputs and outputs, and the tracks,
    from a compiled config: `{"inputs": [8 rows], "outputs": [8 rows],
    "tracks": [...], "counts"}`. A row is `{"n", "tracks"}`: every track on
    it (an input feeds more than one when the tuner shares the guitar's),
    an empty list when it is free. An output of `engine_bus` b is the pair
    2b and 2b+1; one of `engine_channel` is that one."""
    tracks = [t for t in compiled.get("tracks") or [] if isinstance(t, dict)]
    ins: dict[int, list[str]] = {}
    outs: dict[int, list[str]] = {}
    listed = []
    for track in tracks:
        name = track.get("name")
        used_in = sorted({i["engine_channel"] for i in track.get("inputs") or [] if "engine_channel" in i})
        used_out: set[int] = set()
        for o in track.get("outputs") or []:
            if "engine_bus" in o:
                used_out |= {2 * o["engine_bus"], 2 * o["engine_bus"] + 1}
            elif "engine_channel" in o:
                used_out.add(o["engine_channel"])
        for n in used_in:
            ins.setdefault(n, []).append(name)
        for n in sorted(used_out):
            outs.setdefault(n, []).append(name)
        source = ((compiled.get("_wiring") or {}).get(name) or {}).get("source")
        listed.append({"name": name, "inputs": used_in, "outputs": sorted(used_out), "source": source})
    width = max([MAX_FRONTEND_CHANNELS, *[n + 1 for n in ins], *[n + 1 for n in outs]])
    return {
        "inputs": [{"n": n, "tracks": ins.get(n, [])} for n in range(width)],
        "outputs": [{"n": n, "tracks": outs.get(n, [])} for n in range(width)],
        "tracks": listed,
        "counts": {"inputs": len(ins), "outputs": len(outs), "tracks": len(tracks)},
        "limits": {"inputs": MAX_FRONTEND_CHANNELS, "outputs": MAX_FRONTEND_CHANNELS, "tracks": MAX_TRACKS},
    }


def check_layout(rig_raw: Any, machine_text: str, root: Path, scratch: Path) -> dict[str, Any]:
    """Whether a rig file holding `rig_raw` fits Sushi on a machine whose
    file is `machine_text`: `{"ok", "refused", "layout"}`. `refused`, the
    compiler's and the patchbay's reasons (`rig.compile_rig_draft`), and the
    track count's; `layout`, `layout_of` the compiled config, None when it
    did not compile. The machine text is written to `scratch` for the
    compile to read: a folder of the caller's, never machines/."""
    from .rig import RigError, compile_rig_draft

    machine_file = Path(scratch) / "machine.yaml"
    machine_file.write_text(machine_text)
    try:
        compiled = compile_rig_draft(rig_raw, root, machine_file)
    except RigError as exc:
        lines = [line.strip() for line in str(exc).splitlines() if line.strip()]
        # The first line names the rig and ends with a colon when the reasons follow.
        if len(lines) > 1 and lines[0].endswith(":"):
            lines = [f"{lines[0][:-1]}: {line}" for line in lines[1:]]
        return {"ok": False, "refused": lines, "layout": None, "compiled": None}
    layout = layout_of(compiled)
    refused = []
    if layout["counts"]["tracks"] > MAX_TRACKS:
        refused.append(f"the rig needs {layout['counts']['tracks']} tracks and Sushi has {MAX_TRACKS}")
    return {"ok": not refused, "refused": refused, "layout": layout, "compiled": compiled}


# --------------------------------------------------------------------------- #
# A rig's layout, as the set-up screen saves it
# --------------------------------------------------------------------------- #

# What the Inputs, tracks and outputs screen edits of a rig file, and nothing
# else: each channel's `input`, `amp` and `group`, the channels' order, a
# channel added or removed; the rig-level `amp:` (one shared amp, ADR-0003);
# the master's `output`; and `recording.groups` (#400). Every other key of
# the file is kept as written, comments included (`rigfile.write_rig`).
LAYOUT_KEYS = ("channels", "amp", "master_output", "groups")
_LAYOUT_CHANNEL_KEYS = ("name", "input", "amp", "group")


def layout_request(body: Any) -> dict[str, Any]:
    """A `POST /rigs/{name}/layout` body, `{"layout": {...}}`, checked for
    shape only (what it may say is the compiler's): `channels`, a list of
    `{name, input?, amp?, group?}`, each name once; `amp`, the rig-level
    amp's `{model, input?}` or None for none; `master_output`, a role;
    `groups`, a list of names or None for a rig with no `recording:`. Keys
    left out are left as the file has them. `EditRequestError` otherwise."""
    if not isinstance(body, dict) or set(body) != {"layout"} or not isinstance(body["layout"], dict):
        raise EditRequestError('give {"layout": {"channels"?, "amp"?, "master_output"?, "groups"?}}')
    layout = body["layout"]
    unknown = sorted(set(layout) - set(LAYOUT_KEYS))
    if unknown:
        raise EditRequestError(f"a layout has {', '.join(LAYOUT_KEYS)}, not {', '.join(unknown)}")
    if "channels" in layout:
        channels = layout["channels"]
        if not isinstance(channels, list) or not all(isinstance(c, dict) for c in channels):
            raise EditRequestError("channels must be a list of {name, input?, amp?, group?}")
        names = [c.get("name") for c in channels]
        if not all(isinstance(n, str) and n for n in names):
            raise EditRequestError("each channel needs its name")
        if len(set(names)) != len(names):
            raise EditRequestError("a channel is named twice")
        for c in channels:
            extra = sorted(set(c) - set(_LAYOUT_CHANNEL_KEYS))
            if extra:
                raise EditRequestError(f"channel {c['name']!r}: the screen sets {', '.join(_LAYOUT_CHANNEL_KEYS)}, "
                                       f"not {', '.join(extra)}")
    amp = layout.get("amp")
    if amp is not None and not (isinstance(amp, dict) and isinstance(amp.get("model"), str)
                                and set(amp) <= {"model", "input"}):
        raise EditRequestError("amp must be {model, input?}, or null for no shared amp")
    if "master_output" in layout and not isinstance(layout["master_output"], str):
        raise EditRequestError("master_output must name a role")
    groups = layout.get("groups")
    if groups is not None and not (isinstance(groups, list) and all(isinstance(g, str) for g in groups)):
        raise EditRequestError("groups must be a list of names, or null for a rig recorded as its master")
    return layout


def with_layout(raw: dict[str, Any], layout: dict[str, Any]) -> dict[str, Any]:
    """`raw`, a rig file's data, with `layout` (`layout_request`'s) applied,
    as a new mapping; `raw` is not changed. A channel keeps every key of its
    own the layout does not set: its chain, strip, level, pan, width, and an
    own amp's parameters when its model stays. One the layout names that the
    file lacks is added, mono with an empty chain; one it leaves out goes.
    In a channel, `amp` and `group` set to None take the key away. The
    rig-level amp keeps its plugin and parameters when given a model;
    `input` left out (or guitar-in) is not written, as every rig had it."""
    out = copy.deepcopy(raw)
    if "channels" in layout:
        before = {c.get("name"): c for c in out.get("channels") or [] if isinstance(c, dict)}
        channels = []
        for asked in layout["channels"]:
            entry = before.get(asked["name"])
            entry = copy.deepcopy(entry) if entry is not None else {"name": asked["name"], "width": "mono", "chain": []}
            if "input" in asked:
                entry["input"] = asked["input"]
            if "amp" in asked:
                amp = asked["amp"]
                if amp is None:
                    entry.pop("amp", None)
                elif amp == "none":
                    entry["amp"] = "none"
                elif isinstance(amp, dict):
                    was = entry.get("amp") if isinstance(entry.get("amp"), dict) else {}
                    kept = {k: v for k, v in was.items() if k != "model"} if was.get("model") == amp.get("model") \
                        else {k: v for k, v in was.items() if k == "plugin"}
                    entry["amp"] = {**kept, **amp}
            if "group" in asked:
                if asked["group"] is None:
                    entry.pop("group", None)
                else:
                    entry["group"] = asked["group"]
            channels.append(entry)
        out["channels"] = channels
    if "amp" in layout:
        amp = layout["amp"]
        if amp is None:
            out.pop("amp", None)
        else:
            was = out.get("amp") if isinstance(out.get("amp"), dict) else {}
            kept = dict(was) if was.get("model") == amp["model"] else {k: v for k, v in was.items() if k == "plugin"}
            kept.pop("input", None)
            kept["model"] = amp["model"]
            if amp.get("input") not in (None, SHARED_AMP_INPUT):
                kept["input"] = amp["input"]
            out["amp"] = kept
    if "master_output" in layout:
        master = out.get("master") if isinstance(out.get("master"), dict) else {}
        out["master"] = {**master, "output": layout["master_output"]}
    if "groups" in layout:
        groups = layout["groups"]
        if groups is None:
            out.pop("recording", None)
        else:
            recording = out.get("recording") if isinstance(out.get("recording"), dict) else {}
            out["recording"] = {**recording, "groups": list(groups)}
    return out
