"""Plugin presets (#370, the first slice): one plugin's control values, saved
under a name the player chooses ("Slapback"), and put back live.

All presets of one plugin are one file, `config/presets/<plugin>.yaml`, in
the repo as the rigs are: the agent writes it and never commits it
([docs/reference/agent.md](../../../docs/reference/agent.md#plugin-presets-370)):

    # Presets for GxTape: saved from the agent (POST /plugin-presets/save), or edit by hand.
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

**What a preset holds.** Every control of the running plugin Sushi can
set (its automatable ones, what `live.read_live_values` reads), as Sushi
holds it and a rig file stores it: by the control's name, normalised from 0
to 1 (`rounded`; a value that is not a number is left out, and said). Not only the controls a profile shows, so a preset sounds the same on
every rig, and the plugin's own bypass switch (guitarix's `BYPASS`) with
them. No properties (file paths), and not Sushi's processor bypass: a
preset is the plugin's knobs. `version` is the profile's plugin version
when there is one, recorded, not compared: the agent cannot read the
installed version cheaply.

**Which file.** The plugin's URI inside a file is what counts, so a file
renamed by hand still serves its plugin (`find`). A new file is named after
the plugin's profile (its file, `gxtape.yaml`), else the last part of the
URI (`file_stem`), with `-2`, `-3`... after it where another plugin's file
has that name (`find`).

**Recall** (`recall_plan`) applies the controls the preset names that the
running plugin has and no pedal drives; the rest are left as they are and
named, never a refusal of the whole preset: a plugin of another version may
lack some, and a pedal keeps the control it drives.

Pure, all but the reads and writes of the files at the bottom, so the
parsing, the naming and the plan are tested with no agent. The agent
(`agent.py`'s presets block) does the locking, Sushi and the answers.
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

KIND = "presets"
SCHEMA_VERSION = 1
FOLDER = Path("config") / "presets"
_KEYS = ("kind", "schema_version", "plugin", "presets")
_PLUGIN_KEYS = ("uri", "name")
_PRESET_KEYS = ("name", "saved", "version", "parameters")
# A preset's name is a few ordinary words the player reads: one line, short.
MAX_NAME = 40
# More presets than one plugin needs: a list longer is a mistake (a paste
# gone wrong, a loop in a script), refused rather than read on every ask.
MAX_PRESETS = 200
# More controls than any plugin the rigs use has (Calf Multi Chorus, the
# largest profiled, has 16): a preset naming more is not one plugin's.
MAX_PARAMETERS = 256
# A file's stem: the rig-name rule (`save.NAME_PATTERN`), lowercase, digits, `-` and `_`.
# How far `find` numbers a new file whose name another plugin's has.
MAX_NUMBERED = 99
_STEM = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


def one_line(text: str) -> str:
    """`text` with each control character (a newline among them) a space,
    and trimmed: a plugin's name as a file's comment and `plugin.name` hold
    it."""
    return _CONTROL.sub(" ", text).strip()


def header(plugin_name: str) -> str:
    """What the agent writes at the top of a file: what it is, and where it
    is described, on one line whatever the name holds (`one_line`). A
    hand-written file's own comments are not kept by a save (the whole file
    is written), as a setlist's are not."""
    return (f"# Presets for {one_line(plugin_name)}: saved from the agent (POST /plugin-presets/save), "
            f"or edit by hand (docs/reference/agent.md).\n")


class PresetError(ValueError):
    """A presets file that cannot be used. Carries every problem, not the
    first, as `setlist.SetlistError` does."""

    def __init__(self, problems: list[str]):
        self.problems = problems
        super().__init__("\n".join(problems))


class PresetRefused(ValueError):
    """A save or a recall that must not happen (409), with its `code`:
    `name` (not a preset name), `taken` (a preset of that name, without
    `replace`), `unknown` (no preset of that name), `full` (`MAX_PRESETS`),
    `nothing` (no control of the preset can be set)."""

    def __init__(self, reason: str, code: str):
        super().__init__(reason)
        self.code = code


@dataclass(frozen=True)
class Preset:
    name: str
    parameters: Mapping[str, float]
    saved: str | None = None
    version: str | None = None

    def as_dict(self) -> dict[str, Any]:
        """As the file writes it: `version` and `saved` only when known."""
        out: dict[str, Any] = {"name": self.name}
        if self.saved is not None:
            out["saved"] = self.saved
        if self.version is not None:
            out["version"] = self.version
        out["parameters"] = {k: float(v) for k, v in self.parameters.items()}
        return out

    def listed(self) -> dict[str, Any]:
        """As `GET /plugin-presets` gives it: the file's, and how many controls."""
        return {**self.as_dict(), "controls": len(self.parameters)}


@dataclass(frozen=True)
class PresetFile:
    uri: str
    name: str
    presets: tuple[Preset, ...] = field(default=())

    def named(self, name: str) -> Preset | None:
        """The preset called `name`, case ignored, or None."""
        folded = name.casefold()
        return next((p for p in self.presets if p.name.casefold() == folded), None)


# --------------------------------------------------------------------------- #
# Names
# --------------------------------------------------------------------------- #

def name_problem(value: Any) -> str | None:
    """Why `value` is not a preset name, or None: 1 to `MAX_NAME`
    characters, no control characters, no space at either end."""
    if not isinstance(value, str) or not value:
        return f"a preset's name is some text, from 1 to {MAX_NAME} characters, not {value!r}"
    if len(value) > MAX_NAME:
        return f"a preset's name is at most {MAX_NAME} characters; {value[:MAX_NAME]!r}... has {len(value)}"
    if _CONTROL.search(value):
        return f"a preset's name is one line of text, with no control characters: {value!r}"
    if value != value.strip():
        return f"a preset's name has no space at either end: {value!r}"
    return None


def file_stem(uri: str, profile_file: str | None = None, plugin_name: str | None = None) -> str:
    """The stem of a new presets file: the plugin's profile file's
    (`gxtape.yaml` gives `gxtape`), else the name the profile gives
    (`plugin_name`: the agent passes the profile's only), else the URI's
    last part's, each made to follow the rig-name rule; `plugin` when none
    can. Two plugins may share one: `find` numbers the second."""
    candidates = []
    if profile_file:
        candidates.append(Path(profile_file).stem)
    if plugin_name:
        candidates.append(plugin_name)
    parts = [part for part in re.split(r"[/#:]", uri or "") if part]
    candidates.append(parts[-1] if parts else "")
    for candidate in candidates:
        stem = re.sub(r"[^a-z0-9_-]+", "-", candidate.lower()).strip("-_")[:64]
        if _STEM.match(stem):
            return stem
    return "plugin"


# --------------------------------------------------------------------------- #
# Reading and validating
# --------------------------------------------------------------------------- #

def _number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _parse_preset(raw: Any, where: str, problems: list[str]) -> Preset | None:
    if not isinstance(raw, dict):
        problems.append(f"{where}: a preset is a mapping (name, parameters), not {type(raw).__name__}")
        return None
    unknown = sorted(str(k) for k in raw if k not in _PRESET_KEYS)
    if unknown:
        problems.append(f"{where}: unknown key(s) {', '.join(unknown)}; a preset has {', '.join(_PRESET_KEYS)}")
    name = raw.get("name")
    why = name_problem(name)
    if why:
        problems.append(f"{where}: {why}")
    for key in ("saved", "version"):
        if raw.get(key) is not None and not isinstance(raw[key], str):
            problems.append(f"{where}: {key} is text (quote it), not {raw[key]!r}")
    parameters = raw.get("parameters")
    if not isinstance(parameters, dict) or not parameters:
        problems.append(f"{where}: parameters is a mapping of control names to values from 0 to 1")
        return None
    if len(parameters) > MAX_PARAMETERS:
        problems.append(f"{where}: {len(parameters)} parameters; at most {MAX_PARAMETERS}")
    for key, value in parameters.items():
        if not isinstance(key, str) or not key:
            problems.append(f"{where}: a control's name is text, not {key!r}")
        elif not _number(value) or not 0.0 <= value <= 1.0:
            problems.append(f"{where}: {key} is {value!r}; a value is a number from 0 to 1")
    if why:
        return None
    return Preset(name=name, parameters={str(k): float(v) for k, v in parameters.items() if _number(v)},
                  saved=raw.get("saved") if isinstance(raw.get("saved"), str) else None,
                  version=raw.get("version") if isinstance(raw.get("version"), str) else None)


def parse(raw: Any) -> PresetFile:
    """A presets file's loaded YAML as a `PresetFile`, or `PresetError` with
    every problem."""
    problems: list[str] = []
    if not isinstance(raw, dict):
        raise PresetError([f"a presets file is a mapping ({', '.join(_KEYS)}), not {type(raw).__name__}"])
    unknown = sorted(str(k) for k in raw if k not in _KEYS)
    if unknown:
        problems.append(f"unknown key(s) {', '.join(unknown)}; a presets file has {', '.join(_KEYS)}")
    if raw.get("kind") != KIND:
        problems.append(f"kind is {raw.get('kind')!r}; a presets file says kind: {KIND}")
    if raw.get("schema_version") != SCHEMA_VERSION:
        problems.append(f"schema_version is {raw.get('schema_version')!r}; this agent reads {SCHEMA_VERSION}")
    plugin = raw.get("plugin")
    uri = name = None
    if not isinstance(plugin, dict):
        problems.append("plugin is a mapping: uri, and name")
    else:
        extra = sorted(str(k) for k in plugin if k not in _PLUGIN_KEYS)
        if extra:
            problems.append(f"plugin: unknown key(s) {', '.join(extra)}; it has {', '.join(_PLUGIN_KEYS)}")
        uri, name = plugin.get("uri"), plugin.get("name")
        if not isinstance(uri, str) or not uri:
            problems.append("plugin.uri is the plugin's URI, which the file is for")
        if name is not None and not isinstance(name, str):
            problems.append(f"plugin.name is text, not {name!r}")
        elif isinstance(name, str) and _CONTROL.search(name):
            problems.append(f"plugin.name is one line of text, with no control characters: {name!r}")
    listed = raw.get("presets")
    presets: list[Preset] = []
    if listed is None:
        listed = []
    if not isinstance(listed, list):
        problems.append("presets is a list")
        listed = []
    if len(listed) > MAX_PRESETS:
        problems.append(f"{len(listed)} presets; at most {MAX_PRESETS} for one plugin")
    seen: dict[str, int] = {}
    for index, item in enumerate(listed):
        preset = _parse_preset(item, f"presets[{index}]", problems)
        if preset is None:
            continue
        folded = preset.name.casefold()
        if folded in seen:
            problems.append(f"presets[{index}]: {preset.name!r} is presets[{seen[folded]}]'s name too "
                            f"(case aside); each preset of a plugin has its own")
        seen.setdefault(folded, index)
        presets.append(preset)
    if problems:
        raise PresetError(problems)
    return PresetFile(uri=uri, name=name if isinstance(name, str) and name else uri, presets=tuple(presets))


def load_text(text: str) -> PresetFile:
    try:
        raw = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise PresetError([f"not YAML: {exc}"]) from exc
    return parse(raw)


def dump(presets: PresetFile) -> str:
    """The file as the agent writes it, `header` first."""
    body = yaml.safe_dump(
        {"kind": KIND, "schema_version": SCHEMA_VERSION,
         "plugin": {"uri": presets.uri, "name": presets.name},
         "presets": [p.as_dict() for p in presets.presets]},
        sort_keys=False, width=100, allow_unicode=True, default_flow_style=False)
    return header(presets.name) + body


# --------------------------------------------------------------------------- #
# A save and a recall, decided
# --------------------------------------------------------------------------- #

def with_saved(current: PresetFile | None, uri: str, plugin_name: str, preset: Preset, *,
               replace: bool = False) -> tuple[PresetFile, bool]:
    """`(the file with `preset` in it, whether it replaced one)`: a new name
    at the end, a name already there (case aside) in its place when
    `replace`, else `PresetRefused` `taken`. Refused `name` for a bad name,
    `full` past `MAX_PRESETS`. The plugin's name is the file's own where it
    has one."""
    why = name_problem(preset.name)
    if why:
        raise PresetRefused(why, "name")
    if current is None:
        current = PresetFile(uri=uri, name=one_line(plugin_name or "") or uri)
    existing = current.named(preset.name)
    if existing is not None and not replace:
        raise PresetRefused(
            f"{plugin_name or uri} has a preset called {existing.name!r} already: "
            f"send \"replace\": true to save over it, or choose another name", "taken")
    if existing is None and len(current.presets) >= MAX_PRESETS:
        raise PresetRefused(f"{plugin_name or uri} has {MAX_PRESETS} presets, the most one plugin keeps", "full")
    presets = tuple(preset if p is existing else p for p in current.presets)
    if existing is None:
        presets += (preset,)
    return PresetFile(uri=current.uri, name=current.name, presets=presets), existing is not None


def recall_plan(preset: Preset, running: Iterable[str], pedals: Iterable[str]) -> tuple[dict[str, float],
                                                                                       list[dict[str, str]]]:
    """`(values to set, skipped)` for a recall of `preset` onto a plugin whose
    settable controls are `running`, of which a pedal drives `pedals`: every
    control the preset names that the plugin has and no pedal drives, in
    the preset's order, and each one left, `{"parameter", "why"}` with why
    `pedal` (a pedal keeps the control it drives) or `absent` (this version
    of the plugin has no such control). Pure."""
    have, driven = set(running), set(pedals)
    apply: dict[str, float] = {}
    skipped: list[dict[str, str]] = []
    for name, value in preset.parameters.items():
        if name not in have:
            skipped.append({"parameter": name, "why": "absent"})
        elif name in driven:
            skipped.append({"parameter": name, "why": "pedal"})
        else:
            apply[name] = value
    return apply, skipped


def skipped_said(skipped: list[dict[str, str]], plugin: str) -> str | None:
    """The skipped controls in a sentence, or None."""
    pedal = [s["parameter"] for s in skipped if s["why"] == "pedal"]
    absent = [s["parameter"] for s in skipped if s["why"] == "absent"]
    said = []
    if pedal:
        said.append(f"{', '.join(pedal)} left to the pedal that drives {'it' if len(pedal) == 1 else 'them'}")
    if absent:
        said.append(f"{', '.join(absent)} not on this version of {plugin}, so left out")
    return "; ".join(said) or None


def pedal_parameters(config: Any, processor: str) -> set[str]:
    """The controls of `processor` a pedal drives on the running rig: its
    parameters in the compiled config's Sushi MIDI mappings (`midi.
    cc_mappings`, which the agent keeps as Sushi holds them, #210). Pure."""
    midi = config.get("midi") if isinstance(config, dict) else None
    mappings = midi.get("cc_mappings") if isinstance(midi, dict) else None
    return {str(m["parameter_name"]) for m in mappings if isinstance(m, dict)
            and m.get("plugin_name") == processor and isinstance(m.get("parameter_name"), str)} \
        if isinstance(mappings, list) else set()


def rounded(values: Mapping[str, Any]) -> tuple[dict[str, float], list[str]]:
    """`(a plugin's values as a preset stores them, what was left out)`: the
    numbers from 0 to 1, to six places, as a rig file's are close enough
    to; anything else (a value Sushi would not give: none, NaN, not a
    number) left out, and each said."""
    kept = {str(k): round(min(max(float(v), 0.0), 1.0), 6) for k, v in values.items() if _number(v)}
    dropped = [f"{k} is not in the preset: Sushi gave {v!r}, not a number" for k, v in values.items()
               if not _number(v)]
    return kept, dropped


# --------------------------------------------------------------------------- #
# The files
# --------------------------------------------------------------------------- #

def folder(root: Path) -> Path:
    return Path(root) / FOLDER


def files(root: Path) -> list[Path]:
    """Every presets file, in name order: the folder's own `*.yaml`."""
    where = folder(root)
    return sorted(p for p in where.glob("*.yaml") if p.is_file()) if where.is_dir() else []


def read(path: Path) -> tuple[bytes, PresetFile]:
    """A file's bytes and what they say, or `PresetError` (`OSError` as it is)."""
    data = path.read_bytes()
    try:
        text = data.decode()
    except UnicodeDecodeError as exc:
        raise PresetError([f"{path.name} is not UTF-8 text: {exc}"]) from exc
    return data, load_text(text)


def for_uri(root: Path, uri: str) -> tuple[tuple[Path, bytes, PresetFile] | None, list[str]]:
    """`((path, bytes, presets) or None, problems)`: the file that says it is
    for plugin `uri`, whatever it is called (the first, in name order, where
    two do: said in `problems`). A file that will not read is a problem
    said, not a file for `uri`."""
    problems: list[str] = []
    found: list[tuple[Path, bytes, PresetFile]] = []
    for path in files(root):
        try:
            data, presets = read(path)
        except (OSError, PresetError) as exc:
            problems.append(f"{path.name} cannot be read: {exc}".replace("\n", "; "))
            continue
        if presets.uri == uri:
            found.append((path, data, presets))
    if len(found) > 1:
        problems.append(f"{', '.join(p.name for p, _, _ in found)} are all for {uri}; using {found[0][0].name}")
    return (found[0] if found else None), problems


def find(root: Path, uri: str, stem: str) -> tuple[Path, bytes | None, PresetFile | None, list[str]]:
    """`(path, bytes, presets, problems)` for a save of plugin `uri`'s: its
    file (`for_uri`), else a new one (`None, None`): `<stem>.yaml`, or where
    another plugin's presets file has that name (two plugins with no
    profile and one last URI part, `darc#mono` and `fil4#mono`),
    `<stem>-2.yaml`, `-3`... to `MAX_NUMBERED`. Numbered rather than named
    from more of the URI because a number always settles it (two plugins'
    URIs may share their last two parts too), and the URI inside the file
    is what finds it, not its name. A file there that is not a presets
    file, or will not read, may be this plugin's own broken one:
    `PresetError`, never written over and never stepped past."""
    found, problems = for_uri(root, uri)
    if found is not None:
        return (*found, problems)
    for number in range(1, MAX_NUMBERED + 1):
        path = folder(root) / (f"{stem}.yaml" if number == 1 else f"{stem}-{number}.yaml")
        if not (path.exists() or path.is_symlink()):
            return path, None, None, problems
        try:
            _, other = read(path)
        except (OSError, PresetError) as exc:
            raise PresetError([f"{path.name} is there and is not a presets file for {uri}: it is not "
                               f"written over ({exc})".replace("\n", "; ")]) from exc
        if other.uri == uri:  # written since `for_uri` looked: not stepped past
            raise PresetError([f"{path.name} was written for {uri} while this save looked: save again"])
    raise PresetError([f"{stem}.yaml to {stem}-{MAX_NUMBERED}.yaml are all other plugins' presets"])


def write(path: Path, text: str) -> None:
    """`text` over `path`, whole or not at all (`state.write_atomically`)."""
    from .state import write_atomically

    path.parent.mkdir(parents=True, exist_ok=True)
    write_atomically(path, text)
