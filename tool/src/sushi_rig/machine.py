"""The machine file: the one hand-authored place that names physical ports.

`machines/<hostname>.yaml` maps role names ("guitar-in") to the PipeWire ports
that play that role on this machine. Everything else — which track a role feeds,
the patchbay itself — is derived from it, so changing interface means editing
this file and nothing else (issue #54).

Like `RigSpec`, `validate()` returns every problem rather than raising on the
first. The file is edited by hand on a machine that may be mid-setup, and one fix
cycle per typo is a poor way to find five of them.

What is deliberately *not* checked here: whether a port exists. That needs a live
PipeWire graph and belongs with the effects (patchbay.py); this module is pure.
"""

from __future__ import annotations

import socket
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# Bumped when the shape of the file changes incompatibly. A reader that meets a
# version it does not know must not guess at the rest of the file: a v2 `roles`
# could mean something different, and a wrong guess here produces a patchbay
# that is silently wired to the wrong place.
SCHEMA_VERSION = 1

_KNOWN_KEYS = ("schema_version", "interface", "roles", "controllers", "recorder")
_ROLE_KEYS = ("ports", "mono_to_stereo", "label", "kind")
_CONTROLLER_KEYS = ("type", "port", "channel", "controls", "label")
# What a role is, for the set-up screens' pickers (#408): what it reads from
# (`instrument`, `mic`) or writes to (`output`). Optional; the compiler and
# the patchbay never read it. Absent, a role reads from its name (`-in`,
# `-out`) or from its ports' direction in the live graph.
ROLE_KINDS = ("instrument", "mic", "output")
# The longest label: one line on a row of the desk.
LABEL_MAX = 40
MIDI_MAX = 127

# The device model (#191). A controller with a `type` describes each of its
# controls: its kind, how a switch behaves, a pedal's travel, and a job the
# device itself does on every rig. One without (the MPD218's entry) is read as
# it always was: a control is what it sends, and a rig may bind it to anything
# that can take a note or a CC.
CONTROLLER_TYPES = ("pedal", "instrument")
# A MIDI instrument (#286): a guitar's MIDI pickup, which plays a rig's synth
# channels (`input: midi` in the rig file) and controls nothing. It has no
# `controls`; it has a `mode`: `poly`, every string on one MIDI `channel` (the
# Fishman TriplePlay's default, channel 0 here), or `mono`, each string on its
# own, `strings` giving string 1's (high E) to string 6's channel, 0 to 5 when
# left out. Its port is linked to a Sushi MIDI input of its own, never the
# pedal's, so nothing it sends (CC 7 from its volume knob, Program Changes
# from its buttons in Hardware Mode, #284) reaches a pedal's mappings.
INSTRUMENT = "instrument"
INSTRUMENT_MODES = ("poly", "mono")
STRINGS = 6
_INSTRUMENT_KEYS = ("type", "port", "mode", "channel", "strings", "label")
KINDS = ("switch", "expression")
# How a footswitch sends (#191), which decides what a press is. Momentary: 64
# or more when pressed and less when let go, a press being the rise. Single:
# one message a press, whatever its value. Latching: the value alternates on
# each press (FBV Control's Toggle). A momentary or single press toggles an
# effect or a channel; a latching switch is followed, on at 64 and above.
BEHAVIOURS = ("momentary", "single", "latching")
# A switch's job (#224), the device's own on every rig, whatever the rig's
# own map says (#266: a job always wins; a rig file's line on the switch is
# not compiled, with a warning, and only the machine file changes the job):
#
# - `next`: on to the next rig in config/rigs/ by file name, as Program
#   Change counts, and from the last round to the first (the playing
#   setlist's next song, once there are setlists);
# - `mute-all`: the master out to the monitors muted, or unmuted, a toggle;
#   the takes keep recording each channel;
# - `keep`: Keep that (#225): the last `keep_seconds` the recorder holds,
#   saved as a take, named and checked like any other; does nothing but say
#   so while the machine file's `recorder: keep` is off;
# - `previous-rig`: back one rig, stopping at the first. What A did before
#   #224, kept so that a machine file written then still loads and does what
#   it says; machines/example.yaml no longer gives it.
#
# `next-rig`, what B said before #224, is `next` by another name
# (`JOB_ALIASES`): read as `next` everywhere past the file.
JOBS = ("next", "mute-all", "keep", "previous-rig")
JOB_ALIASES = {"next-rig": "next"}
_MODEL_KEYS = ("kind", "behaviour", "range", "job")

# Keep that (#225): the recorder's rolling buffer of what was just played,
# set by the machine file's `recorder:` (`keep`, `keep_seconds`), since what
# it costs is this machine's memory. `off`, the default, holds nothing and
# opens no JACK client: the recorder costs nothing until a take, as before.
# `mix` holds the master alone, `stems` every stem a take records.
KEEP_MODES = ("off", "mix", "stems")
KEEP_SECONDS = 90
KEEP_SECONDS_RANGE = (60, 120)
_RECORDER_KEYS = ("keep", "keep_seconds")


def job_of(written: Any) -> Any:
    """A job as the rest of the tool reads it: `written`, with an alias
    (`JOB_ALIASES`) read as the job it names. Pure."""
    return JOB_ALIASES.get(written, written) if isinstance(written, str) else written


class MachineError(Exception):
    """The file could not be read as a machine file at all.

    Anything a person can fix by editing it comes back from `validate()` instead.
    This is only for a file with no structure to validate.
    """


def machine_path(root: Path, hostname: str | None = None) -> Path:
    """Where this machine's file lives. The hostname is what keeps two machines'
    files from clashing when both are committed to one repository."""
    return root / "machines" / f"{hostname or socket.gethostname()}.yaml"


@dataclass
class MachineSpec:
    # Everything below is held as read, not coerced. A hand-written file will
    # hold the wrong type sooner or later (`guitar-in: "Audient..."` instead of
    # a list), and coercing it would hide that: iterating a string yields
    # characters, each of which would become a "port".
    schema_version: Any = None
    interface: Any = None
    roles: Any = field(default_factory=dict)
    # MIDI controllers on this machine (#34): hardware varies by machine and
    # venue, so a rig names a control (`expression`, `switch_a`) and the
    # machine file says what that control sends.
    controllers: Any = field(default_factory=dict)
    # The recorder's settings (#225): `keep` and `keep_seconds`, Keep that's
    # buffer. None when the file has no `recorder:`, which is keep off.
    recorder: Any = None
    # Keys the schema does not define. Kept so validate() can name them — a
    # misspelt `role:` would otherwise load as a machine with no roles.
    unknown_keys: list[str] = field(default_factory=list)
    # PyYAML keeps the last of two equal keys and says nothing, so a role written
    # twice would silently lose the first. Found from the parse tree instead.
    duplicate_keys: list[tuple[str, Any, int]] = field(default_factory=list)
    # The file `load` read, so a message about the machine can name it. None
    # for a spec built in code.
    source: Path | None = None

    @classmethod
    def load(cls, path: Path) -> "MachineSpec":
        try:
            text = Path(path).read_text()
        except OSError as exc:
            raise MachineError(f"cannot read machine file {path}: {exc}") from exc
        return cls.from_text(text, Path(path))

    @classmethod
    def from_text(cls, text: str, path: Path | None = None) -> "MachineSpec":
        """A machine file's text as `load` reads it, for one not on the disk
        yet: an edit the set-up screen checks before it saves (#408). `path`
        names it in a message, and is its `source`."""
        import yaml

        path = "the machine file" if path is None else path
        try:
            tree = yaml.compose(text)
            raw = yaml.safe_load(text)
        except yaml.YAMLError as exc:
            raise MachineError(f"{path} is not valid YAML: {exc}") from exc
        if not isinstance(raw, dict):
            raise MachineError(
                f"{path}: expected a mapping with schema_version, interface and "
                f"roles, got {type(raw).__name__}"
            )

        return cls(
            schema_version=raw.get("schema_version"),
            interface=raw.get("interface"),
            roles=raw.get("roles", {}),
            controllers=raw.get("controllers", {}),
            recorder=raw.get("recorder"),
            unknown_keys=[str(k) for k in raw if k not in _KNOWN_KEYS],
            duplicate_keys=_duplicate_keys(tree),
            source=Path(path) if isinstance(path, Path) else None,
        )

    def labels(self) -> dict[str, str]:
        """role or controller -> what the set-up screens show for it: its
        `label`, or its key when it has none (#408)."""
        found: dict[str, str] = {}
        for section in (self.roles, self.controllers):
            for key, value in (section if isinstance(section, dict) else {}).items():
                label = value.get("label") if isinstance(value, dict) else None
                found[key] = label if isinstance(label, str) and label.strip() else key
        return found

    def role_kinds(self) -> dict[str, str | None]:
        """role -> its `kind` as written, None where it has none (#408)."""
        return {
            role: (value.get("kind") if isinstance(value, dict) else None)
            for role, value in (self.roles if isinstance(self.roles, dict) else {}).items()
        }

    def role_ports(self) -> dict[str, list[str]]:
        """role -> its ports, whichever form each was written in.

        For a file that has passed `validate()`; on one that has not, the result
        is whatever could be read.
        """
        found: dict[str, list[str]] = {}
        for role, value in (self.roles if isinstance(self.roles, dict) else {}).items():
            ports = value.get("ports") if isinstance(value, dict) else value
            found[role] = list(ports) if isinstance(ports, list) else []
        return found

    def mono_roles(self) -> set[str]:
        """Roles that declared `mono_to_stereo`.

        Declared and never inferred from a role having one port: the committed
        patchbay wires one-to-one on the live profile and duplicated on the dead
        one, so the port count says nothing about which was meant.
        """
        if not isinstance(self.roles, dict):
            return set()
        return {
            role for role, value in self.roles.items()
            if isinstance(value, dict) and value.get("mono_to_stereo") is True
        }

    def validate(self) -> list[str]:
        """Return every problem found, rather than raising on the first."""
        # Version first, and alone. If we do not recognise the version we do not
        # know what the rest of the file means, so reporting problems against it
        # would be noise at best and misleading at worst.
        if self.schema_version is None:
            return [
                "schema_version is missing — this file's shape can change, so it "
                f"must say which version it is (expected {SCHEMA_VERSION})"
            ]
        # `type(...) is int`, because YAML's `true` is a bool and bool is an int:
        # `schema_version: true` would otherwise read as version 1.
        if type(self.schema_version) is not int or self.schema_version != SCHEMA_VERSION:
            return [
                f"unknown schema_version {self.schema_version!r}: this tool reads "
                f"version {SCHEMA_VERSION}. Not guessing at the rest of the file"
            ]

        problems: list[str] = []

        for key in self.unknown_keys:
            problems.append(
                f"unknown key {key!r} (expected {', '.join(_KNOWN_KEYS)}) — "
                "a misspelt key is ignored by YAML and would leave the setting unset"
            )

        for where, key, line in self.duplicate_keys:
            what = f"role {key!r}" if where == "roles" else f"key {key!r}"
            problems.append(
                f"duplicate {what} (line {line}) — YAML keeps only the last, "
                "so the earlier definition would be silently dropped"
            )

        if self.interface is not None and (
            not isinstance(self.interface, str) or not self.interface.strip()
        ):
            problems.append(f"interface must be a non-empty string (got {self.interface!r})")

        if not isinstance(self.roles, dict):
            problems.append(
                f"roles must be a mapping of role name to port list (got "
                f"{type(self.roles).__name__})"
            )
            return problems
        if not self.roles:
            # Not an error in YAML terms, but a machine with no roles can never
            # feed anything, and a generated patchbay from it would be empty.
            problems.append("roles is empty — nothing here could feed or take anything")

        for role, value in self.roles.items():
            if not isinstance(role, str) or not role.strip():
                problems.append(f"role name {role!r} must be a non-empty string")
                continue
            ports, mono = value, False
            if isinstance(value, dict):
                # The long form, for a role that needs to say more than which
                # ports it has. Today that is one thing: that a single port is
                # meant to feed both halves of a stereo bus.
                for key in value:
                    if key not in _ROLE_KEYS:
                        problems.append(
                            f"role {role!r}: unknown key {key!r} "
                            f"(expected {', '.join(_ROLE_KEYS)})"
                        )
                problems += [f"role {role!r}: {p}" for p in _label_problems(value)]
                if "kind" in value and value["kind"] not in ROLE_KINDS:
                    problems.append(
                        f"role {role!r}: kind must be one of {', '.join(ROLE_KINDS)} "
                        f"(got {value['kind']!r})"
                    )
                ports = value.get("ports")
                mono = value.get("mono_to_stereo", False)
                if not isinstance(mono, bool):
                    problems.append(
                        f"role {role!r}: mono_to_stereo must be true or false "
                        f"(got {mono!r})"
                    )
                    mono = False
                if ports is None:
                    problems.append(f"role {role!r}: has no 'ports' key")
                    continue
            if not isinstance(ports, list):
                problems.append(
                    f"role {role!r}: must be a list of ports, or a mapping with "
                    f"'ports' (got {type(ports).__name__}) — write "
                    "[\"Device:port\"] even for one port"
                )
                continue
            if not ports:
                # Refused rather than treated as "this machine has no such
                # input". An empty role generates no links, which is silence with
                # nothing reporting it (quality principle 8).
                problems.append(f"role {role!r}: has no ports")
                continue
            if mono and len(ports) != 1:
                # It duplicates one port across a pair; with two there is nothing
                # to duplicate and nothing to say which one is meant.
                problems.append(
                    f"role {role!r}: mono_to_stereo needs exactly one port "
                    f"(got {len(ports)})"
                )
            seen: set[str] = set()
            for port in ports:
                problem = _port_problem(port)
                if problem:
                    problems.append(f"role {role!r}: {problem}")
                    continue
                if port in seen:
                    problems.append(f"role {role!r}: port {port!r} is listed twice")
                seen.add(port)
            # The same port in two *different* roles is allowed, and not an
            # oversight: the hand-made patchbay fed one capture port to both
            # Sushi and the tuner the rig then ran.

        problems += self._controller_problems()
        # A controller's label (#408), whatever its type: apart from
        # `_controller_problems`, which checks each type's own keys.
        for name, spec in (self.controllers if isinstance(self.controllers, dict) else {}).items():
            if isinstance(spec, dict):
                problems += [f"controller {name!r}: {p}" for p in _label_problems(spec)]
        problems += self.recorder_problems()
        return problems

    def recorder_problems(self) -> list[str]:
        """Every way `recorder:` could be wrong (#225), by name."""
        if self.recorder is None:
            return []
        if not isinstance(self.recorder, dict):
            return [f"recorder must be a mapping with keep and keep_seconds (got {self.recorder!r})"]
        problems = [f"recorder: unknown key {key!r} (expected {', '.join(_RECORDER_KEYS)})"
                    for key in self.recorder if key not in _RECORDER_KEYS]
        keep = self.recorder.get("keep", "off")
        if keep is not False and keep not in KEEP_MODES:
            problems.append(f"recorder: keep must be off, mix or stems (got {keep!r}): mix keeps the "
                            "master alone, stems every stem a take records")
        seconds = self.recorder.get("keep_seconds", KEEP_SECONDS)
        low, high = KEEP_SECONDS_RANGE
        if type(seconds) is not int or not low <= seconds <= high:
            problems.append(f"recorder: keep_seconds must be a whole number of seconds from {low} to "
                            f"{high} (got {seconds!r})")
        return problems

    def keep_setting(self) -> tuple[str, int]:
        """`(keep, keep_seconds)`: what Keep that holds on this machine
        (#225), `("off", KEEP_SECONDS)` when the file says nothing. YAML
        reads a bare `off` as false, which is off too. For a file that has
        passed `validate()`; one that has not is off, since a buffer of a
        size the file does not say cleanly is not one to guess at."""
        if self.recorder_problems() or not isinstance(self.recorder, dict):
            return "off", KEEP_SECONDS
        keep = self.recorder.get("keep", "off")
        return ("off" if keep is False else keep), self.recorder.get("keep_seconds", KEEP_SECONDS)


    def _controller_problems(self) -> list[str]:
        """Every way the `controllers` section could be wrong, by name."""
        problems: list[str] = []
        if not isinstance(self.controllers, dict):
            return [f"controllers must be a mapping of name to controller (got {self.controllers!r})"]
        for name, spec in self.controllers.items():
            where = f"controller {name!r}"
            if not isinstance(spec, dict):
                problems.append(f"{where}: must be a mapping with controls")
                continue
            if spec.get("type") == INSTRUMENT:
                problems += _instrument_problems(where, spec)
                continue
            for key in spec:
                if key not in _CONTROLLER_KEYS:
                    problems.append(f"{where}: unknown key {key!r} (expected {', '.join(_CONTROLLER_KEYS)})")
            channel = spec.get("channel", "all")
            if not (channel == "all" or (type(channel) is int and 0 <= channel <= 15)):
                problems.append(f"{where}: channel must be 0 to 15 as Sushi counts it, or all (got {channel!r})")
            if "port" in spec and not isinstance(spec["port"], str):
                problems.append(f"{where}: port must be the MIDI port's name as PipeWire lists it")
            controls = spec.get("controls")
            if not isinstance(controls, dict) or not controls:
                problems.append(f"{where}: controls must be a mapping of control name to what it sends")
                continue
            # Which control first sent each message. Two controls sending one
            # number would, once a rig bound both, fire two mappings from one
            # pedal with nothing to say so; a cc and a note of the same number
            # are different messages and are not a clash.
            typed = "type" in spec
            if typed and spec["type"] not in CONTROLLER_TYPES:
                problems.append(f"{where}: type must be one of {', '.join(CONTROLLER_TYPES)} (got {spec['type']!r})")
            claimed: dict[tuple[str, int], str] = {}
            jobs: dict[str, str] = {}
            for control, sends in controls.items():
                at = f"{where}: control {control!r}"
                said = [k for k in sends if k in ("cc", "note")] if isinstance(sends, dict) else []
                if not isinstance(sends, dict) or len(said) != 1:
                    problems.append(f"{at}: must be exactly one of cc: <0-127> or note: <0-127>")
                    continue
                unknown = [k for k in sends if k not in ("cc", "note", *_MODEL_KEYS)]
                if unknown:
                    problems.append(f"{at}: unknown key {unknown[0]!r} (expected cc or note, and "
                                    f"{', '.join(_MODEL_KEYS)} on a controller with a type)")
                    continue
                kind, number = said[0], sends[said[0]]
                if type(number) is not int or not 0 <= number <= MIDI_MAX:
                    problems.append(f"{at}: {kind} must be 0 to {MIDI_MAX} (got {number!r})")
                    continue
                if (kind, number) in claimed:
                    problems.append(
                        f"{where}: controls {claimed[(kind, number)]!r} and {control!r} "
                        f"both send {kind} {number}, so one pedal would fire both"
                    )
                else:
                    claimed[(kind, number)] = control
                model = [k for k in sends if k in _MODEL_KEYS]
                if not typed:
                    if model:
                        problems.append(f"{at}: {model[0]} describes a control of a controller with a type; "
                                        f"give {name!r} one (type: pedal) or leave it out")
                    continue
                problems += _control_model_problems(at, kind, sends)
                job = job_of(sends.get("job"))
                if job in JOBS:
                    if job in jobs:
                        problems.append(f"{where}: controls {jobs[job]!r} and {control!r} are both {job}")
                    jobs[job] = control
            if jobs and not isinstance(spec.get("port"), str):
                problems.append(
                    f"{where}: {', '.join(sorted(jobs.values()))} {'has a job' if len(jobs) == 1 else 'have jobs'} "
                    f"({', '.join(sorted(jobs))}), which the agent does by reading the controller itself, "
                    "so it needs the port: add its ALSA name (`aseqdump -l`)")
        return problems

    def is_instrument(self, name: str) -> bool:
        """Whether controller `name` is a MIDI instrument (#286), which plays
        a synth channel and controls nothing."""
        spec = (self.controllers or {}).get(name) if isinstance(self.controllers, dict) else None
        return isinstance(spec, dict) and spec.get("type") == INSTRUMENT

    def instruments(self) -> dict[str, dict[str, Any]]:
        """Every MIDI instrument (#286), by name: `{"port", "mode", "channels"}`,
        `channels` the MIDI channels it sends on, 0 to 15, or "all" (a poly
        instrument whose `channel` says so). Only valid after `validate()`
        returned nothing about controllers."""
        return {name: instrument_of(self.controllers[name])
                for name in sorted(self.controllers or {}) if self.is_instrument(name)}

    def instrument_for(self, name: str) -> dict[str, Any]:
        """`instruments()[name]`, or `MachineError` saying the file does not
        describe an instrument of that name."""
        if not self.is_instrument(name):
            file_name = self.source.name if self.source else "the machine file"
            found = ", ".join(self.instruments()) or "none"
            what = (f"which {file_name} describes as a controller, not an instrument (type: instrument)"
                    if name in (self.controllers or {}) else f"which {file_name} does not describe")
            raise MachineError(
                f"a channel plays from MIDI device {name!r}, {what}; its instruments: {found}")
        return instrument_of(self.controllers[name])

    def controller(self, name: str) -> dict[str, Any]:
        """What `name`'s controls send: `{"port", "channel", "controls":
        {control: ("cc"|"note", number)}}`, for the MIDI-map compiler.
        Only valid after `validate()` returned nothing about controllers."""
        spec = self.controllers[name]
        described: dict[str, Any] = {
            "port": spec.get("port"),
            "channel": spec.get("channel", "all"),
            "controls": {control: _sends(sends) for control, sends in spec["controls"].items()},
        }
        if "type" in spec:
            # Only for a controller with a type, so an untyped one's
            # description is exactly what it was before the device model.
            described["type"] = spec["type"]
            described["model"] = {control: control_model(sends) for control, sends in spec["controls"].items()}
        return described

    def steppers(self) -> dict[str, dict[str, Any]]:
        """Every controller with a control that has a job (`JOBS`: next,
        mute-all, keep, previous-rig), as `controller(name)` describes it, by name:
        what the agent listens to on every rig, whatever the rig's own map.
        Only valid after `validate()` returned nothing about controllers."""
        found = {}
        for name in sorted(self.controllers or {}):
            if self.is_instrument(name):
                continue  # an instrument has no controls, so no jobs (#286)
            described = self.controller(name)
            if any(m.get("job") for m in (described.get("model") or {}).values()):
                found[name] = described
        return found

    def devices(self) -> list[dict[str, Any]]:
        """Every controller and its controls, for a page that assigns them
        (#192): `{name, type, port, channel, controls: [{name, sends: {"cc"|
        "note": n}, kind, behaviour, range, job}]}`, a model's fields None
        where the controller has no type. What each control may take is the
        rig file's vocabulary, `rigfile.takes`."""
        out = []
        for name in sorted(self.controllers or {}):
            if self.is_instrument(name):
                continue  # nothing of it to assign (#286): it plays a synth channel
            described = self.controller(name)
            model = described.get("model") or {}
            controls = []
            for control, (kind, number) in described["controls"].items():
                m = model.get(control) or {}
                controls.append({
                    "name": control, "sends": {kind: number}, "kind": m.get("kind"),
                    "behaviour": m.get("behaviour"), "range": m.get("range"), "job": m.get("job"),
                })
            out.append({"name": name, "type": described.get("type"), "port": described["port"],
                        "channel": described["channel"], "controls": controls})
        return out

    def controller_for(self, name: str) -> dict[str, Any]:
        """`controller(name)` for a machine already loaded and validated, or
        `MachineError` saying the file does not describe it."""
        if name not in (self.controllers or {}):
            file_name = self.source.name if self.source else "the machine file"
            raise MachineError(
                f"the rig is written for controller {name!r}, which {file_name} "
                f"does not describe; its controllers: {', '.join(sorted(self.controllers or {})) or 'none'}"
            )
        if self.is_instrument(name):
            file_name = self.source.name if self.source else "the machine file"
            raise MachineError(
                f"the rig's midi: map is written for {name!r}, which {file_name} describes as an "
                "instrument (type: instrument): it plays a channel with input: midi and controls "
                "nothing, so a map cannot be written for it")
        return self.controller(name)


# A job in a word or two, as the page says it (rig.js's JOB_WORDS) and the
# compiler's warning for a rig file's line on a switch that has one (#266).
JOB_WORDS = {"next": "Next", "mute-all": "Mute all", "keep": "Keep that", "previous-rig": "Previous"}


def instrument_of(spec: dict[str, Any]) -> dict[str, Any]:
    """A valid instrument entry as the compiler and the agent read it (#286):
    `{"port", "mode", "channels"}`, `channels` the MIDI channels it sends on
    (a list), or "all"."""
    if spec.get("mode") == "mono":
        channels: Any = list(spec.get("strings", list(range(STRINGS))))
    else:
        channel = spec.get("channel", 0)
        channels = channel if channel == "all" else [channel]
    return {"port": spec.get("port"), "mode": spec.get("mode"), "channels": channels}


def _instrument_problems(where: str, spec: dict[str, Any]) -> list[str]:
    """Every way an instrument's entry (#286) could be wrong, by name."""
    problems = []
    for key in spec:
        if key not in _INSTRUMENT_KEYS:
            hint = " (an instrument plays a synth channel; it has no controls)" if key == "controls" else ""
            problems.append(f"{where}: unknown key {key!r} for an instrument "
                            f"(expected {', '.join(_INSTRUMENT_KEYS)}){hint}")
    port = spec.get("port")
    why = _port_problem(port) if port is not None else "the port is missing"
    if why:
        problems.append(f"{where}: {why}: an instrument needs its port, as `aseqdump -l` lists it "
                        "(<client>:<port>), since its notes reach Sushi through it")
    mode = spec.get("mode")
    if mode not in INSTRUMENT_MODES:
        problems.append(f"{where}: mode must be poly (every string on one MIDI channel) or mono "
                        f"(a MIDI channel per string) (got {mode!r})")
    elif mode == "poly":
        channel = spec.get("channel", 0)
        if not (channel == "all" or (type(channel) is int and 0 <= channel <= 15)):
            problems.append(f"{where}: channel must be 0 to 15 as Sushi counts it, or all (got {channel!r})")
        if "strings" in spec:
            problems.append(f"{where}: strings are a mono instrument's channel per string; a poly one "
                            "sends every string on its channel")
    else:
        if "channel" in spec:
            problems.append(f"{where}: a mono instrument sends each string on its own channel: give "
                            "strings, not channel")
        strings = spec.get("strings", list(range(STRINGS)))
        if not (isinstance(strings, list) and len(strings) == STRINGS
                and all(type(c) is int and 0 <= c <= 15 for c in strings) and len(set(strings)) == STRINGS):
            problems.append(f"{where}: strings must be {STRINGS} different MIDI channels, 0 to 15, string 1 "
                            f"(high E) first (got {strings!r})")
    return problems


def _sends(sends: dict[str, Any]) -> tuple[str, int]:
    kind = "cc" if "cc" in sends else "note"
    return kind, sends[kind]


def control_model(sends: dict[str, Any]) -> dict[str, Any]:
    """A typed control's model as the compiler and the agent read it:
    `{"kind", "behaviour", "range", "job"}`, each None where it does not
    apply; an expression pedal's range defaults to the full 0 to 127. The
    range is what the pedal sends; the compiler's mappings scale Sushi's 0 to
    127 regardless, and only its heel is used, by the agent, which silences
    a pedalled volume at or below it (#191)."""
    kind = sends.get("kind")
    return {
        "kind": kind,
        "behaviour": sends.get("behaviour") if kind == "switch" else None,
        "range": list(sends.get("range", [0, MIDI_MAX])) if kind == "expression" else None,
        # An alias read as the job it names (`job_of`): `next-rig` is `next`.
        "job": job_of(sends.get("job")) if kind == "switch" else None,
    }


def _control_model_problems(at: str, sends_kind: str, sends: dict[str, Any]) -> list[str]:
    """What is wrong with one typed control's kind, behaviour, range and job."""
    kind = sends.get("kind")
    if kind not in KINDS:
        return [f"{at}: kind must be {' or '.join(KINDS)} (got {kind!r})"]
    problems = []
    if kind == "switch":
        behaviour = sends.get("behaviour")
        if behaviour not in BEHAVIOURS:
            problems.append(f"{at}: a switch's behaviour must be {', '.join(BEHAVIOURS)} (got {behaviour!r}): "
                            "momentary and single toggle on each press, latching is followed")
        elif sends_kind == "note" and behaviour == "latching":
            problems.append(f"{at}: a note is a press, so a switch that sends one is momentary or single")
        if "range" in sends:
            problems.append(f"{at}: range is an expression pedal's travel; a switch has none")
        if "job" in sends and job_of(sends["job"]) not in JOBS:
            problems.append(f"{at}: job must be {', '.join(JOBS[:-1])} or {JOBS[-1]} "
                            f"({', '.join(f'{a} is {j}' for a, j in JOB_ALIASES.items())}) (got {sends['job']!r})")
    else:
        if sends_kind == "note":
            problems.append(f"{at}: an expression pedal sweeps, so it sends a cc, not a note")
        for key in ("behaviour", "job"):
            if key in sends:
                problems.append(f"{at}: {key} is a switch's; an expression pedal has none")
        if "range" in sends:
            value = sends["range"]
            if not (isinstance(value, list) and len(value) == 2
                    and all(type(v) is int and 0 <= v <= MIDI_MAX for v in value) and value[0] < value[1]):
                problems.append(f"{at}: range must be [heel, toe], what the pedal sends at either end, "
                                f"whole numbers from 0 to {MIDI_MAX}, "
                                f"heel below toe (got {value!r})")
    return problems


def controller_for(controller_name: str, machine_file: Path) -> dict[str, Any]:
    """The machine file's description of `controller_name`, for the MIDI-map
    compiler, or `MachineError` saying why not. For a caller with only a
    path. One that has loaded the machine already asks the spec
    (`MachineSpec.controller_for`); callers with a rig go through
    `rig_controller`."""
    try:
        machine = MachineSpec.load(machine_file)
    except MachineError as exc:
        raise MachineError(
            f"the rig's MIDI map needs {machine_file.name}, which could not be read: {exc}"
        ) from exc
    problems = machine.validate()
    if problems:
        raise MachineError(f"{machine_file.name}: " + "; ".join(problems))
    return machine.controller_for(controller_name)


def rig_controller(rig: Any, machine: "MachineSpec | Path | None" = None) -> dict[str, Any] | None:
    """The controller `rig`'s MIDI map names, as this machine describes it, or
    None for a rig with no map; `MachineError` when the machine cannot say.

    The one place `up`, `emit` and a switch resolve it,
    so they refuse in the same words and cannot drift apart on the default.
    `machine` is a machine already loaded and validated, which is used as it
    is; or the path of a machine file to read; or None for this host's.
    """
    if rig.midi is None:
        return None
    if isinstance(machine, MachineSpec):
        return machine.controller_for(rig.midi.controller)
    if machine is None:
        from .paths import checkout_root

        machine = machine_path(checkout_root())
    return controller_for(rig.midi.controller, machine)


def instrument_problems(rig: Any, machine: "MachineSpec") -> list[str]:
    """Why `rig`'s synth channels (#286) cannot play from `machine`'s
    instruments: a device it does not describe as one, and MIDI channels a
    channel hears that its instrument never sends on (a split by string on a
    pickup in poly mode, say, which would hear nothing). `machine` is loaded
    and validated. Empty for a rig with no synth channel."""
    problems = []
    for channel in getattr(rig, "channels", ()):
        if not getattr(channel, "is_midi", False) or channel.device is None:
            continue
        try:
            instrument = machine.instrument_for(channel.device)
        except MachineError as exc:
            problems.append(f"channel {channel.name!r}: {exc}")
            continue
        sent = instrument["channels"]
        if sent != "all" and channel.midi_channels:
            silent = [c for c in channel.midi_channels if c not in sent]
            if silent:
                problems.append(
                    f"channel {channel.name!r} hears MIDI channel(s) {', '.join(map(str, silent))}, on which "
                    f"{channel.device!r} ({instrument['mode']}) never sends: it sends on "
                    f"{', '.join(map(str, sent))}")
    return problems


def _port_problem(port: Any) -> str | None:
    """Why this is not a port name, or None.

    A port is written `<client>:<port>`, the form qpwgraph saves in its `port`
    attribute (e.g. `Audient iD14:capture_AUX0`). Only the shape is checked;
    whether it exists is a question for the live graph.
    """
    if not isinstance(port, str) or not port:
        return f"port {port!r} must be a non-empty string"
    if port != port.strip():
        # Would never match anything, and the cause is invisible in the file.
        return f"port {port!r} has leading or trailing whitespace"
    node, sep, name = port.partition(":")
    if not sep or not node or not name:
        return f"port {port!r} is not in <client>:<port> form"
    return None


def _duplicate_keys(tree: Any) -> list[tuple[str, Any, int]]:
    """(where, key, line) for every repeated key at the top level or in `roles`.

    Read off the composed tree because `safe_load` has already discarded the
    evidence by the time it returns a dict. Only these two mappings, as the only
    two where a repeat means anything.
    """
    import yaml


    def repeats(mapping: Any, where: str) -> list[tuple[str, Any, int]]:
        found = []
        seen: set[Any] = set()
        for key_node, _value in mapping.value:
            if not isinstance(key_node, yaml.ScalarNode):
                continue
            if key_node.value in seen:
                found.append((where, key_node.value, key_node.start_mark.line + 1))
            seen.add(key_node.value)
        return found

    if not isinstance(tree, yaml.MappingNode):
        return []
    found = repeats(tree, "top")
    for key_node, value_node in tree.value:
        if (
            isinstance(key_node, yaml.ScalarNode)
            and key_node.value == "roles"
            and isinstance(value_node, yaml.MappingNode)
        ):
            found += repeats(value_node, "roles")
    return found


def _label_problems(entry: dict[str, Any]) -> list[str]:
    """Why a role's or controller's `label` (#408) is not one, if it has one:
    one line of text, not blank, with no control character, at most
    `LABEL_MAX` characters."""
    import unicodedata

    if "label" not in entry:
        return []
    label = entry["label"]
    if not isinstance(label, str) or not label.strip():
        return [f"label must be some text (got {label!r})"]
    if "\n" in label or label != label.strip():
        return [f"label {label!r} must be one line, with no space at either end"]
    if any(unicodedata.category(ch) in ("Cc", "Cf") for ch in label):
        # A tab, a bell, a zero-width space (#418 review, L6): drawn as
        # nothing, or as something else, in a row of the screens.
        return [f"label {label!r} must be plain text, with no tab or other control character"]
    if len(label) > LABEL_MAX:
        return [f"label {label!r} is {len(label)} characters; at most {LABEL_MAX} fit a row"]
    return []
