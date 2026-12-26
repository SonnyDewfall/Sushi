"""The set-up screens' decisions (#408): this machine's devices, an edit of
the machine file, and whether a layout of a rig on a machine fits Sushi.

`docs/design/io-setup.md` is the design. agent.py's set-up block is the
routes; everything they decide is here, and pure but for `rig_files`,
`machine_edit` and `check_layout`, which read config/rigs/ and compile.

- **Devices** (`devices_answer`): one pw-dump snapshot's devices and their
  physical ports (`devices.from_pw_dump`), each port with the roles and
  controllers of the machine file that name it, and a warning for each
  role or controller whose port is not in the graph. Unplugged is a
  warning, never a refusal: a rig file may name a device that is at home.
- **An edit of the machine file** (`edit_request`, `edited`,
  `machine_edit`): the screen changes roles (their ports, `mono_to_stereo`,
  `label`, `kind`; a role added or taken away) and a controller's `port`
  and `label`, nothing else. A role's edit patches it: a key not given is
  kept, a key given None is taken away. The edit is applied to the file as
  it is, checked as `machine check` checks a file, and refused when it
  takes away a role a rig of config/rigs/ still uses, or rewires one (its
  ports, `mono_to_stereo` or `kind`) so that a rig naming it, which came
  up before, would no longer compile and wire (`rigs_broken`, the
  compiler's words), or while a rig that will not read might name it.
  With a graph, a kind its ports' direction contradicts is refused too
  (`kind_problems`), the graph read only for a kind or its ports changed
  (`kind_roles`). What was not checked is a warning. It is written
  through `yamlmerge.merged`, so every comment and every key the screen
  does not know stays as it was. Nothing here writes: the route writes,
  and only on the user's Save.
- **A layout** (`check_layout`): a rig file and a machine file, compiled
  and wired exactly as `up --rig` would (`rig.compile_rig_draft`), so the
  screen and the compiler cannot disagree on what fits. Its refusals are
  the compiler's words. From the compiled config it reads which of Sushi's
  8 inputs and 8 outputs each track uses, and how many tracks there are.
  Sushi's 32 tracks are the compiler's to count (`rigfile.MAX_TRACKS`,
  `rigfile.track_count`, #416): a rig past them is refused in its words,
  with its sum of channels, tuner, recording groups and master, as `up`
  would refuse it. The one check of its own is a backstop on the same
  limit, over the tracks the compiled config has, for any the compiler's
  count leaves out. Amps per channel (#128) and recording groups (#400)
  are the compiler's; here they are only what the compiled config shows.
- **A rig's layout as the screen edits it** (`layout_request`,
  `with_layout`): the channels (their order, input, amp and group), the
  shared amp, the master's output and the recording groups, applied to the
  rig file's data so every key the screen does not edit is kept; the rig
  files' own write saves it (agent.py, `POST /rigs/{name}/layout`).
"""

from __future__ import annotations

import copy
import hashlib
import re
from pathlib import Path
from typing import Any, Callable

from . import devices as devices_module
from .amp import DEFAULT_PLUGIN, plugin_of
from .machine import ROLE_KINDS, MachineError, MachineSpec
# Sushi's engine holds `MAX_TRACKS` (32), the compiler's own (`check_layout`).
from .rigfile import (GROUP_PREFIX, MASTER, MAX_FRONTEND_CHANNELS, MAX_TRACKS, amp_form_of, has_empty_amp, is_group_track,
                      is_tuner_track)

# A role the screen adds: what a rig file can name and a person can type.
# Lowercase words and digits joined by "-", as every role written so far.
ROLE_KEY = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_ROLE_EDIT_KEYS = ("ports", "mono_to_stereo", "label", "kind")
_CONTROLLER_EDIT_KEYS = ("port", "label")


class EditRequestError(ValueError):
    """A body of the wrong shape: the route's 400."""


def _control_free(text: str) -> bool:
    """No tab, newline or other control character (Unicode's Cc and Cf)."""
    import unicodedata

    return not any(unicodedata.category(ch) in ("Cc", "Cf") for ch in text)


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
    "own". A channel opts out of the shared amp with `amp: none` (#128).

    The shared amp sits on one role: `amp_input`, the rig-level `amp:`'s
    `input:` (#128), guitar-in without one. `channel_amps` gives each
    channel its choices, by name: "The shared amp" is offered to a channel
    on that role and disabled, with the reason, for any other: the shared
    amp serves one input only (Sonny, 24 Dec), and the compiler refuses two
    inputs through it, a refusal `check_layout` passes on as it stands."""
    # Any shape at all (L2 of #418's review): what the compiler refuses is
    # its to say, in `refused`; the options are only what reads as options.
    raw = rig_raw if isinstance(rig_raw, dict) else {}
    recording = raw.get("recording")
    groups = recording.get("groups") if isinstance(recording, dict) else None
    groups = groups if isinstance(groups, list) else []
    channels = raw.get("channels")
    channels = [c for c in channels if isinstance(c, dict)] if isinstance(channels, list) else []
    # The form as the agent's own conversion reads it (`rigfile.amp_form_of`):
    # a channel's `amp: none` is no amp of its own, and an empty or blank
    # `amp:` is the shared amp's, which the compiler refuses (Sonny, 26 Dec)
    # and `check_layout` says so: never read as a rig with no amp. Read over
    # the channels as checked above: a file of any shape is answered.
    shape = {"channels": channels, **({"amp": raw["amp"]} if "amp" in raw else {})}
    form = {"shared": "shared", "per_channel": "channel"}.get(amp_form_of(shape))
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
        "groups": [*(g for g in groups if isinstance(g, str)), None],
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
    a patch of `{"ports": [...], "mono_to_stereo"?, "label"?, "kind"?}`:
    what it names changes, what it leaves out is kept, and a key given None
    is taken away (not `ports`: a role has ports, so None takes the whole
    role away instead). A role the file does not have needs its ports. A
    controller's names only what changes; a `label` of None takes the label
    away. `ports` is a list of strings, a `label` or a controller's `port`
    one line of text with no control character."""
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
        if not isinstance(entry, dict) or not entry:
            raise EditRequestError(f"role {key!r}: give what changes (its ports, mono_to_stereo, label, "
                                   "kind), or null to take it away")
        extra = [k for k in entry if k not in _ROLE_EDIT_KEYS]
        if extra:
            raise EditRequestError(f"role {key!r}: unknown key {extra[0]!r} (the screen edits "
                                   f"{', '.join(_ROLE_EDIT_KEYS)})")
        if "ports" in entry:
            ports = entry["ports"]
            if not isinstance(ports, list) or not ports or not all(isinstance(p, str) and p for p in ports):
                raise EditRequestError(f"role {key!r}: ports must be a list of port names, as text "
                                       "(to take the role away, give null for the role)")
            if not all(_control_free(p) for p in ports):
                raise EditRequestError(f"role {key!r}: a port name has a control character in it")
        _text_field(f"role {key!r}", entry, "label")
    for key, entry in controllers.items():
        if not isinstance(entry, dict) or not entry:
            raise EditRequestError(f"controller {key!r}: give what changes, its port or its label")
        extra = [k for k in entry if k not in _CONTROLLER_EDIT_KEYS]
        if extra:
            raise EditRequestError(f"controller {key!r}: the screen edits only its port and label, "
                                   f"not {extra[0]!r}")
        _text_field(f"controller {key!r}", entry, "label")
        _text_field(f"controller {key!r}", entry, "port")
    return {"roles": roles, "controllers": controllers}


def _text_field(what: str, entry: dict[str, Any], key: str) -> None:
    """A `label` or `port` given: None (taken away) or text with no control
    character (#418 review, L6: a tab got into a label). Blank, too long or
    spaced is `machine check`'s to say, in its words."""
    value = entry.get(key)
    if value is None:
        return
    if not isinstance(value, str):
        raise EditRequestError(f"{what}: {key} must be text or null")
    if not _control_free(value):
        raise EditRequestError(f"{what}: {key} {value!r} has a tab or other control character in it")


def _patched(entry: dict[str, Any], had: Any) -> dict[str, Any]:
    """A role's edit applied to the role as the file has it (`had`: its
    short form, its long form, or None for a new one): each key given
    replaces, None takes it away, a key not given is kept (#418 review, L4:
    a whole-role edit dropped the label and kind it did not repeat)."""
    whole: dict[str, Any] = ({"ports": had} if isinstance(had, list) else dict(had) if isinstance(had, dict) else {})
    for key, value in entry.items():
        if value is None:
            whole.pop(key, None)
        else:
            whole[key] = value
    return whole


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
        whole = _patched(entry, roles.get(key))
        if not isinstance(whole.get("ports"), list):
            problems.append(f"role {key!r} is new: give its ports")
            continue
        roles[key] = _role_written(whole, roles.get(key))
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


def _wiring(entry: Any) -> Any:
    """What of a role a rig's wiring reads: its ports, `mono_to_stereo`
    and `kind`. Its label is words for the screens, and wires nothing."""
    if isinstance(entry, list):
        return (tuple(entry), False, None)
    if isinstance(entry, dict):
        ports = entry.get("ports")
        return (tuple(ports) if isinstance(ports, list) else ports, entry.get("mono_to_stereo", False) is True,
                entry.get("kind"))
    return entry


def roles_touched(before: Any, after: Any) -> tuple[list[str], list[str]]:
    """`(gone, rewired)`: the roles of `before` that `after` takes away,
    and those whose wiring (`_wiring`) it changes. A role added touches no
    rig: none can name it yet."""
    before = before if isinstance(before, dict) else {}
    after = after if isinstance(after, dict) else {}
    gone = [k for k in before if k not in after]
    rewired = [k for k in before if k in after and _wiring(before[k]) != _wiring(after[k])]
    return gone, rewired


def rig_files(root: Path) -> tuple[dict[str, Any], list[str]]:
    """`(name -> data, names that will not read)` for config/rigs/*.yaml
    as the files stand. Read only when an edit takes a role away or
    rewires one (#418 review, M3: every check read all of them)."""
    import yaml

    rigs: dict[str, Any] = {}
    unread: list[str] = []
    folder = Path(root) / "config" / "rigs"
    for path in sorted(folder.glob("*.yaml")) if folder.is_dir() else []:
        try:
            raw = yaml.safe_load(path.read_text())
        except (OSError, UnicodeDecodeError, yaml.YAMLError):
            unread.append(path.stem)
            continue
        if not isinstance(raw, dict):
            unread.append(path.stem)
            continue
        rigs[path.stem] = raw
    return rigs, unread


def _strings(value: Any) -> set[str]:
    """Every string in `value`: its values, and its mappings' keys (a role
    can be named as a key, `{guitar-in: ...}`, as well as a value)."""
    if isinstance(value, str):
        return {value}
    if isinstance(value, dict):
        keys = {k for k in value if isinstance(k, str)}
        return keys.union(*(_strings(v) for v in value.values())) if value else set()
    if isinstance(value, list):
        return set().union(*(_strings(v) for v in value)) if value else set()
    return set()


def rigs_naming(rigs: dict[str, Any], roles: list[str]) -> dict[str, list[str]]:
    """role -> the rigs (of `rig_files`) that name it, for each of `roles`
    a rig names. Anywhere in its data, as a value or a mapping's key: a
    channel's `input`, the master's `output`, the shared amp's `input`, and
    whatever names a role next, so a key added to rig files is not a way
    round the check."""
    out: dict[str, list[str]] = {}
    for name, raw in rigs.items():
        named = _strings(raw)
        for role in roles:
            if role in named:
                out.setdefault(role, []).append(name)
    return out


def rigs_broken(rigs: dict[str, Any], names: list[str], machine_text: str, root: Path,
                scratch: Path, before_text: str | None = None) -> tuple[list[str], list[str]]:
    """`(broken, already)`: each of the rigs `names` compiled and wired
    against a machine file holding `machine_text` (`rig.compile_rig_draft`,
    as `up` would). `broken`, one line for each the edit stops coming up,
    naming it, in the compiler's words (#418 review, H1: a role made stereo
    saved, and two rigs could no longer start). A rig that fails after is
    compiled against `before_text` too, the file as it is: if it fails
    there for the same reasons (a plugin missing from plugin-ports.txt, a
    device this machine lacks), the edit did not break it, and it is in
    `already`, a warning, not a refusal (#418 review, L1). A failure after
    that says anything the one before did not is the edit's, refused with
    what it adds (#432's review). Without `before_text`, every failure is
    the edit's. The texts are written to `scratch`, never
    machines/."""
    from .rig import RigError, compile_rig_draft

    def fails(raw: dict[str, Any], machine_file: Path) -> list[str] | None:
        """The compiler's words, a line each (the first names the rig), or
        None when the rig compiles and wires."""
        try:
            compile_rig_draft(raw, root, machine_file)
        except RigError as exc:
            return [" ".join(line.split()) for line in str(exc).splitlines() if line.strip()] or [str(exc)]
        return None

    after_file = Path(scratch) / "machine-edited.yaml"
    after_file.write_text(machine_text)
    before_file = None
    broken: list[str] = []
    already: list[str] = []
    for name in names:
        raw = rigs[name]
        if not isinstance(raw.get("name"), str):
            raw = {**raw, "name": name}
        after = fails(raw, after_file)
        if after is None:
            continue
        if before_text is not None:
            if before_file is None:
                before_file = Path(scratch) / "machine-as-is.yaml"
                before_file.write_text(before_text)
            before = fails(raw, before_file)
            # Already broken only for the same reasons: a failure after
            # the edit that says something the one before did not is the
            # edit's, refused, naming what it adds (#432's review: a rig
            # already failing on vocal-in let guitar-in be broken too).
            new = [line for line in after[1:] if before is None or line not in before[1:]]
            if before is not None and after == before and not _wired(after):
                # The compile stopped before the wiring (a plugin missing):
                # what the edit does to the rig was never reached.
                already.append(f"{name} does not come up on this machine as it is, so this change could not "
                               f"be checked against it: {' '.join(after)}")
                continue
            if before is not None and after[0] == before[0] and not new:
                already.append(f"{name} does not come up on this machine as it is, and this change adds no "
                               f"problem to it: {' '.join(after)}")
                continue
            if before is not None and new:
                broken.append(f"{name} would not come up: {after[0]} " + " ".join(new))
                continue
        broken.append(f"{name} would not come up: {' '.join(after)}")
    return broken, already


def _wired(lines: list[str]) -> bool:
    """Whether a compile's refusal (`rigs_broken`'s lines) is the wiring's,
    which is reached only once the rig has compiled."""
    return bool(lines) and "cannot be wired on this machine" in lines[0]


def graph_wanted(text: str, edit: dict[str, dict[str, Any]]) -> bool:
    """Whether `machine_edit` of the file `text` with `edit` would read the
    graph (`kind_roles`), asked before the Save's lock so a slow pw-dump
    holds nothing up (#432's review). False for a file or an edit that will
    not read: `machine_edit` refuses it without the graph."""
    import yaml

    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError:
        return False
    if not isinstance(data, dict):
        return False
    after, problems = edited(data, edit)
    return not problems and bool(kind_roles(data.get("roles"), after.get("roles")))


def kind_roles(before: Any, after: Any) -> list[str]:
    """The roles of `after` with a `kind` written whose kind or ports the
    edit changes (or that it adds): the only ones whose kind the graph is
    read to check (#418 review, L3: a pw-dump ran for any edit giving
    `ports` or `kind`, changed or not)."""
    before = before if isinstance(before, dict) else {}
    after = after if isinstance(after, dict) else {}

    def wiring(entry: Any) -> Any:
        whole = _wiring(entry)
        return None if whole is None else (whole[0], whole[2])

    return [k for k, v in after.items()
            if isinstance(v, dict) and v.get("kind") in ROLE_KINDS and wiring(before.get(k)) != wiring(v)]


def kind_problems(roles: Any, keys: list[str],
                  directions: dict[str, str] | None) -> tuple[list[str], list[str]]:
    """`(problems, warnings)` for each role of `keys` with a `kind`
    written: whether its ports, as the graph has them (`directions`: alias
    -> "out" for a port that sends, a capture, and "in" for one that takes,
    a playback), go the way the kind says (#418 review, M1: an output kind
    on a capture was saved). Without a graph, or with none of a role's
    ports plugged in, nothing is refused, and a warning says the kind was
    not checked (#418 review, L2)."""
    if not isinstance(roles, dict) or not keys:
        return [], []
    if directions is None:
        return [], [f"{key}'s kind was not checked: there is no graph to read" for key in keys]
    problems, warnings = [], []
    for key in keys:
        entry = roles.get(key)
        if not isinstance(entry, dict) or entry.get("kind") not in ROLE_KINDS:
            continue
        ports = entry.get("ports") if isinstance(entry.get("ports"), list) else []
        seen = {directions[p] for p in ports if p in directions}
        if not seen:
            warnings.append(f"{key}'s kind was not checked: its ports are not plugged in")
        elif entry["kind"] == "output" and "out" in seen:
            problems.append(f"{key} cannot be an output: its ports are ones the rig reads from")
        elif entry["kind"] in ("instrument", "mic") and "in" in seen:
            problems.append(f"{key} cannot be {'a mic' if entry['kind'] == 'mic' else 'an instrument'}: "
                            "its ports are ones the rig writes to")
    return problems, warnings


def machine_edit(text: str, edit: dict[str, dict[str, Any]], root: Path | None,
                 name: str = "the machine file", scratch: Path | None = None,
                 graph: Callable[[], "dict[str, str] | None"] | None = None) -> dict[str, Any]:
    """An edit of the machine file whose text is `text`, checked:
    `{"text", "data", "problems", "warnings"}`, `text` the file as it would
    be written (None when there are problems), `problems` every reason it
    would not: the edit's own; `machine check`'s on the result; a kind the
    graph contradicts (`kind_problems`; `graph()` gives the graph's port
    directions, or None without one, and is called only when a role with a
    kind has its kind or ports changed, `kind_roles`); and against the rigs
    of `root`'s config/rigs/ (None: no rigs), read only when the edit takes
    a role away or rewires one: a role taken away that a rig names, a rig
    the edit would stop coming up (`rigs_broken`, compiled in `scratch`),
    and a rig that will not read, whose roles are not known. `warnings`:
    a kind not checked, and a rig naming a rewired role that does not come
    up with or without the edit."""
    import tempfile

    import yaml

    from . import yamlmerge

    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        return {"text": None, "data": None, "problems": [f"{name} is not valid YAML: {exc}"], "warnings": []}
    if not isinstance(data, dict):
        return {"text": None, "data": None, "problems": [f"{name} is not a mapping"], "warnings": []}
    after, problems = edited(data, edit)
    gone, rewired = roles_touched(data.get("roles"), after.get("roles"))
    warnings: list[str] = []
    rigs: dict[str, Any] = {}
    naming: dict[str, list[str]] = {}
    if root is not None and (gone or rewired):
        rigs, unread = rig_files(root)
        naming = rigs_naming(rigs, gone + rewired)
        for rig in unread:
            problems.append(f"{rig} will not read, so which roles it names is not known: mend it before "
                            "taking a role away or rewiring one")
        for key in gone:
            using = naming.get(key)
            if using:
                problems.append(f"{key} cannot go: {', '.join(using)} {'uses' if len(using) == 1 else 'use'} it. "
                                "Change the rig first")
    kinds = kind_roles(data.get("roles"), after.get("roles"))
    if kinds:
        refused, unchecked = kind_problems(after.get("roles"), kinds, graph() if graph is not None else None)
        problems += refused
        warnings += unchecked
    if problems:
        return {"text": None, "data": after, "problems": problems, "warnings": warnings}
    try:
        new_text = yamlmerge.merged(text, after) if after != data else text
    except Exception as exc:  # noqa: BLE001 -- yamlmerge refuses rather than drop a comment
        return {"text": None, "data": after, "warnings": warnings,
                "problems": [f"{name} could not be written without losing what it says: {exc}"]}
    try:
        spec = MachineSpec.from_text(new_text)
    except MachineError as exc:
        return {"text": None, "data": after, "problems": [str(exc)], "warnings": warnings}
    problems = spec.validate()
    if problems:
        return {"text": None, "data": after, "problems": [f"{name}: {p}" for p in problems], "warnings": warnings}
    if yaml.safe_load(new_text) != after:
        return {"text": None, "data": after, "problems": [f"{name}: the write would not read back as the edit"],
                "warnings": warnings}
    affected = sorted({rig for key in rewired for rig in naming.get(key, [])})
    if affected:
        if scratch is None:
            with tempfile.TemporaryDirectory(prefix="sushi-rig-machine-") as folder:
                broken, already = rigs_broken(rigs, affected, new_text, root, Path(folder), text)
        else:
            broken, already = rigs_broken(rigs, affected, new_text, root, scratch, text)
        warnings += already
        if broken:
            return {"text": None, "data": after, "problems": broken, "warnings": warnings}
    return {"text": new_text, "data": after, "problems": [], "warnings": warnings}


# --------------------------------------------------------------------------- #
# A layout
# --------------------------------------------------------------------------- #

def layout_of(compiled: dict[str, Any]) -> dict[str, Any]:
    """Which track uses each of Sushi's inputs and outputs, and the tracks,
    from a compiled config: `{"inputs": [8 rows], "outputs": [8 rows],
    "tracks": [...], "counts"}`. A row is `{"n", "tracks"}`: every track on
    it (an input feeds more than one when the tuner shares the guitar's),
    an empty list when it is free. An output of `engine_bus` b is the pair
    2b and 2b+1; one of `engine_channel` is that one. Each track says its
    `kind`: "channel", "tuner" (`rigfile.is_tuner_track`), "group" with its
    `group` (`rigfile.is_group_track`: a recording group's, the compiler's
    and no channel), or "master"."""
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
        entry = {"name": name, "inputs": used_in, "outputs": sorted(used_out), "source": source,
                 "kind": "channel"}
        if is_tuner_track(track):
            entry["kind"] = "tuner"
        elif is_group_track(track):
            entry["kind"], entry["group"] = "group", name[len(GROUP_PREFIX):]
        elif name == MASTER and not track.get("inputs"):
            entry["kind"] = "master"
        listed.append(entry)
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
    compiler's and the patchbay's reasons (`rig.compile_rig_draft`), Sushi's
    32 tracks among them, and the backstop's, a compiled config with more
    tracks than that whatever the compiler counted; `layout`, `layout_of`
    the compiled config, None when it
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

_ABSENT = "<absent>"  # a key the file does not have, told from one it has as null


def _amp_named(shared: bool) -> tuple[str, ...]:
    """The keys of an amp a layout names itself: its model, and the shared
    amp's input. Every other key, its plugin and knobs among them, is the
    amp's rest (`_amp_rest`)."""
    return ("model", "input") if shared else ("model",)


def _amp_rest(amp: dict[str, Any], *, shared: bool) -> dict[str, Any]:
    """An amp's plugin, knobs and every key a layout does not name
    (`_amp_named`): what `with_layout` keeps of the file's amp while its
    model stays, and what it writes over when the layout gives knobs
    (`_gives_knobs`); `amps_parts` reads the same, so the two cannot drift."""
    return {k: v for k, v in amp.items() if k not in _amp_named(shared)}


def _channel_amp_plugin(raw: dict[str, Any], model: Any) -> Any:
    """The plugin a channel's own amp of `model` in rig file `raw` plays
    (`amp.plugin_of`), if a channel has one: what a shared amp kept from
    that channel's amp carries."""
    for c in raw.get("channels") if isinstance(raw.get("channels"), list) else []:
        amp = c.get("amp") if isinstance(c, dict) else None
        if isinstance(amp, dict) and amp.get("model") == model:
            return plugin_of(amp)
    return None


def _gives_knobs(amp: Any) -> bool:
    """Whether a layout's amp gives knobs (`parameters`, not empty): then
    `with_layout` writes it whole, plugin and knobs, over the file's."""
    return isinstance(amp, dict) and bool(amp.get("parameters"))


def _amp_part(amp: Any, *, shared: bool) -> Any:
    """What `with_layout` overwrites of an amp, a channel's or the rig's: its
    model, and the shared amp's input. Not its plugin, which is kept, nor
    its knobs (`parameters`), which a save keeps from the file unless the
    screen gives its own (#445's review, M2): a change to either refuses no
    save. Not a mapping: the value itself ("none", or whatever the file
    says), which the save replaces whole."""
    if not isinstance(amp, dict):
        return amp
    return {k: amp.get(k) for k in _amp_named(shared)}


def _channel_part(entry: Any) -> Any:
    """A channel's layout part, one reader per key of `_LAYOUT_CHANNEL_KEYS`
    (`_CHANNEL_PARTS`). An entry that is not a mapping is replaced whole by
    a save, so it is its own part."""
    if not isinstance(entry, dict):
        return ["not a channel", entry]
    return {key: read(entry) for key, read in _CHANNEL_PARTS.items()}


# How each key a layout sets (`layout_request`'s lists, `with_layout`'s
# writes) is read off a rig file, for `layout_hash`: one reader per key,
# checked against the lists below so the two cannot drift apart.
_CHANNEL_PARTS = {
    "name": lambda c: c.get("name", _ABSENT),
    "input": lambda c: c.get("input", _ABSENT),
    "amp": lambda c: _amp_part(c["amp"], shared=False) if "amp" in c else _ABSENT,
    "group": lambda c: c.get("group", _ABSENT),
}
_LAYOUT_PARTS = {
    # The list itself: which channels, in what order, each its own part.
    "channels": lambda raw: ([_channel_part(c) for c in raw["channels"]] if isinstance(raw.get("channels"), list)
                             else raw.get("channels", _ABSENT)),
    "amp": lambda raw: _amp_part(raw["amp"], shared=True) if "amp" in raw else _ABSENT,
    "master_output": lambda raw: (raw["master"].get("output", _ABSENT) if isinstance(raw.get("master"), dict)
                                  else raw.get("master", _ABSENT)),
    # `groups: null` takes `recording:` away whole, so a file's `recording`
    # that is not a mapping is its part; else its groups.
    "groups": lambda raw: (raw["recording"].get("groups", _ABSENT) if isinstance(raw.get("recording"), dict)
                           else raw.get("recording", _ABSENT)),
}
if tuple(_LAYOUT_PARTS) != LAYOUT_KEYS or tuple(_CHANNEL_PARTS) != _LAYOUT_CHANNEL_KEYS:
    raise AssertionError("each key a layout sets needs its reader in _LAYOUT_PARTS or _CHANNEL_PARTS")


def layout_parts(raw: dict[str, Any]) -> dict[str, Any]:
    """What a layout save (`with_layout`) overwrites of rig file `raw`, read
    by `LAYOUT_KEYS` and `_LAYOUT_CHANNEL_KEYS`: the channels, their names
    and order, each one's input, amp (its model, or "none", or none) and
    group, the shared amp's model and input, the master's output and the
    recording groups. Nothing the save keeps from the file: amp knobs and
    plugins, chains, levels, comments (#473's review, L3)."""
    return {key: read(raw) for key, read in _LAYOUT_PARTS.items()}


def layout_hash(raw: dict[str, Any]) -> str:
    """`layout_parts`'s hash: what `GET /rigs/{name}/layout` answers and a
    save sends back, so the save is refused (409 `stale`) when another
    writer changed what it would overwrite since the file was read, and
    never for what it keeps."""
    import json

    return text_hash(json.dumps(layout_parts(raw), sort_keys=True, default=repr))


def amps_parts(raw: dict[str, Any]) -> dict[str, Any]:
    """The rest of every amp of rig file `raw` (`_amp_rest`: plugin, knobs),
    the shared amp's and each channel's, keyed by the channel's name, so a
    reorder that keeps every amp is no change here (#473's third
    re-review, L1). A
    layout save that leaves them as they were (a plain save, which keeps
    each amp's plugin and knobs) is not checked against `amps_hash`; one
    that changes them (an Amps conversion, Remove amp, a model change) is,
    since it writes over or drops what may have been saved since the read
    (#473's re-reviews, M1 and M1b). An amp naming no plugin is read as
    the default's, as the compiler reads it, so a save writing that plugin
    in (`with_layout`'s shared amp, L2) changes nothing here. An empty
    rig-level `amp: {}` is read as a blank one, as #478 has them alike:
    no amp to lose (`rigedit.has_amp`), not one of the default plugin."""
    amp = raw.get("amp")
    channels = raw.get("channels") if isinstance(raw.get("channels"), list) else []

    def rest(amp: dict[str, Any], *, shared: bool) -> dict[str, Any]:
        return {**_amp_rest(amp, shared=shared), "plugin": plugin_of(amp)}

    return {"amp": rest(amp, shared=True) if isinstance(amp, dict) and not has_empty_amp(raw) else None,
            "channels": {str(c.get("name")): rest(c["amp"], shared=False) for c in channels
                         if isinstance(c, dict) and isinstance(c.get("amp"), dict)}}


def amps_hash(raw: dict[str, Any]) -> str:
    """`amps_parts`'s hash: what `GET /rigs/{name}/layout` answers beside
    `layout_hash` and every layout save sends back, so a save that would
    change any amp's plugin or knobs is refused (409 `stale`) when they
    changed since the read, and a plain save never is for them."""
    import json

    return text_hash(json.dumps(amps_parts(raw), sort_keys=True, default=repr))


def layout_request(body: Any) -> dict[str, Any]:
    """A `POST /rigs/{name}/layout` body, `{"layout": {...}}`, checked for
    shape only (what it may say is the compiler's): `channels`, a list of
    `{name, input?, amp?, group?}`, each name once, a channel's `amp` its
    own `{model, plugin?, parameters?}`, "none" or None; `amp`, the
    rig-level amp's `{model, input?, plugin?, parameters?}` or None for
    none; `master_output`, a role;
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
            own = c.get("amp")
            if isinstance(own, dict) and not _amp_shape(own, ()):
                raise EditRequestError(f"channel {c['name']!r}: amp must be {{model, plugin?, parameters?}}, "
                                       "\"none\" or null")
            if isinstance(own, dict):
                _refuse_amp(f"channel {c['name']!r}", own)
    amp = layout.get("amp")
    if amp is not None and not (isinstance(amp, dict) and _amp_shape(amp, ("input",))):
        raise EditRequestError("amp must be {model, input?, plugin?, parameters?}, or null for no shared amp")
    if amp is not None:
        _refuse_amp("the shared amp", {k: v for k, v in amp.items() if k != "input"})
    if "master_output" in layout and not isinstance(layout["master_output"], str):
        raise EditRequestError("master_output must name a role")
    groups = layout.get("groups")
    if groups is not None and not (isinstance(groups, list) and all(isinstance(g, str) for g in groups)):
        raise EditRequestError("groups must be a list of names, or null for a rig recorded as its master")
    return layout


def _amp_shape(amp: dict[str, Any], more: tuple[str, ...]) -> bool:
    """An amp as a layout gives it: a model, and only `plugin` (a string),
    `parameters` (a mapping) and `more` beside it. What the values may be is
    the compiler's to say (`amp.amp_problems`)."""
    return (isinstance(amp.get("model"), str) and set(amp) <= {"model", "plugin", "parameters", *more}
            and isinstance(amp.get("plugin", ""), str) and isinstance(amp.get("parameters", {}), dict))


def _refuse_amp(where: str, amp: dict[str, Any]) -> None:
    """An amp a layout gives, refused (`EditRequestError`) as the compiler
    refuses it (`amp.amp_problems`): a knob that is not a number, not one of
    NAM's or out of its range is never written (#445's review, M1)."""
    from .amp import amp_problems

    problems = amp_problems(where, amp)
    if problems:
        raise EditRequestError("; ".join(problems))


def with_layout(raw: dict[str, Any], layout: dict[str, Any]) -> dict[str, Any]:
    """`raw`, a rig file's data, with `layout` (`layout_request`'s) applied,
    as a new mapping; `raw` is not changed. A channel keeps every key of its
    own the layout does not set: its chain, strip, level, pan, width, and an
    own amp's parameters when its model stays. One the layout names that the
    file lacks is added, mono with an empty chain; one it leaves out goes.
    In a channel, `amp` and `group` set to None take the key away. The
    rig-level amp keeps its plugin and parameters when given a model;
    `input` left out (or guitar-in) is not written, as every rig had it.
    An amp, a channel's or the rig's, that gives knobs (`parameters`, not
    empty) is written as given, plugin and knobs: the knobs a conversion
    between the amp forms carried over (`rigfile.with_amp_form`), which the
    file does not have where they go.
    The screen gives knobs only for such an amp, one that is not the file's
    as it read it, so a draft read before another save does not put back
    knobs saved since (#445's review, M2). `parameters: {}` gives none: the
    file's knobs and plugin are kept while its model stays."""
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
                elif _gives_knobs(amp):
                    entry["amp"] = copy.deepcopy(amp)
                elif isinstance(amp, dict):
                    was = entry.get("amp") if isinstance(entry.get("amp"), dict) else {}
                    kept = _amp_rest(was, shared=False) if was.get("model") == amp.get("model") \
                        else {k: v for k, v in was.items() if k == "plugin"}
                    entry["amp"] = {**kept, **{k: v for k, v in amp.items() if k != "parameters"}}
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
            if _gives_knobs(amp):
                kept = {k: copy.deepcopy(v) for k, v in amp.items() if k != "input"}
            elif was.get("model") == amp["model"]:
                kept = dict(_amp_rest(was, shared=True))
            else:
                kept = {k: v for k, v in was.items() if k == "plugin"}
            kept.pop("input", None)
            kept["model"] = amp["model"]
            # Always with its plugin (#473's third re-review, L2): `plugins
            # assemble` reads it from the file. The layout's own (a channel's
            # amp the conversion keeps sends it), else a channel's amp of the
            # file on that model, else the compiler's default.
            kept.setdefault("plugin", amp.get("plugin") or _channel_amp_plugin(raw, amp["model"])
                            or DEFAULT_PLUGIN)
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
