"""The amp as the agent holds it while a rig plays: what was last sent to
Carla, and the decisions about changing it (GET /amp, POST /amp/parameter,
POST /amp/model). Pure, but for `Carla`, the one effect, which is injectable.

## What the agent knows of the amp, and what it cannot

Carla's OSC is write-only from here (amp.py's docstring), so the agent's amp
is **what it last sent**, never what Carla holds, and every answer says so
(`known: "sent"`). It is seeded, for each run of the rig, from what `up`
replays: the running config's `_amp` parameters (`seed`), and the model the
state file says ran. A parameter the config does not state was never sent,
and is said as unknown (`value: null`) rather than as a default: the plugin's
own default is the plugin's to know. A seed is a claim about `up`'s replay,
which can fail ("amp parameters not restored", in `up`'s warnings); each
value says where it came from (`source`: "replayed" or "sent"), so a page can
tell a value the agent sent from one it assumes `up` did.

## The agent is the amp's one writer

The Open Stage Control panel's faders once reached Carla through its
listener, and the agent refused to write while the panel ran (409 `panel`),
since two writers that cannot see each other would each hold a record the
other made wrong. The panel and its listener are retired (#139, #218), so the
agent is the only thing that writes to Carla while a rig runs, and GET /amp's
values are what it last sent (`known: "sent"`).

But for one run: a rig an older `up` started with the panel, before the pull
that retired it (`rig.started_with_panel`). Its listener and panel run on in
the rig's group, the old code, until the rig is stopped; so for it GET /amp
says `known: "panel"`, and every write is refused, 409 `panel`, saying to
restart the rig, which stops them.

## How the agent knows Carla answered

OSC is UDP here, and a UDP send to a port nobody holds succeeds silently. So
the agent opens a TCP connection to Carla's OSC port, which Carla also serves
over TCP (`rig._replay_amp` waits on the same thing): no connection is "Carla
is not answering", 502, and nothing is recorded. That says a Carla is
listening; it does not say the value took. Nothing can, from here, short of
Carla's feedback channel for registered clients, which is a much larger thing
(amp.py).

Not on every send, though, which at fader rates would be a TCP connection to
Carla's liblo server per fader step (`needs_probe`): on the first send to a
Carla run (its pid, from the state file), after any failure, and otherwise
at most every `PROBE_EVERY` seconds. Each send also checks Carla's process is
alive (`amp_problem`, from the pid), so a Carla that died is caught at once;
what a quiet interval can miss is a Carla alive whose OSC stopped answering,
for at most `PROBE_EVERY`. The sends of one run share one UDP client
(`Carla.at`), dropped when the run changes or a send fails. None of this has
been run against a Carla.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from .rig import started_with_panel
from .amp import (
    CARLA_OSC_PORT, PANEL_PARAMETERS, PARAMETER_INDEX, PARAMETER_RANGE, PARAMETER_UNIT,
    RIG_SAMPLE_RATE, AmpError, clamp, describe_model, model_library, parameter_message, read_amp,
    resolve_model, summarise_model,
)

# What GET /amp says of where its values come from.
KNOWN_SENT = "sent"    # what the agent last sent Carla: not what Carla holds
KNOWN_PANEL = "panel"  # a run an older `up` started with the retired panel, whose listener writes to Carla

# Where a value came from.
REPLAYED = "replayed"  # the config's `_amp`, which `up` replays when Carla starts
SENT = "sent"          # sent by this agent since

KNOWN_NOTE = {
    KNOWN_SENT: "what this agent last sent Carla, not what Carla holds: Carla cannot be asked",
    KNOWN_PANEL: "the rig was started with the retired Open Stage Control panel, whose listener still writes "
                 "to Carla, so these are only what the rig started with: restart the rig to set the amp here",
}

# The ops an amp change is logged as. `amp` is a parameter, `amp_model` the
# model; `channel_amp` a parameter of a channel's own amp (#128 part 4), its
# `args` naming the channel. Its own op, so what reads `amp` entries as the
# shared amp's (the page's unsaved list, a save) does not take it for one.
CHANNEL_OP = "channel_amp"
# A channel amp's model change (#128 part 5), args `{channel, model}`.
CHANNEL_MODEL_OP = "channel_amp_model"
OPS = ("amp", "amp_model", CHANNEL_OP, CHANNEL_MODEL_OP)

# How long a TCP probe of Carla's OSC port is taken to hold for the sends
# after it: long enough that a fader's stream of sends costs one probe, short
# enough that a Carla whose OSC went quiet is noticed within a gesture.
# A choice, not a measurement.
PROBE_EVERY = 2.0


def needs_probe(last: tuple | None, run: Any, now: float, every: float = PROBE_EVERY) -> bool:
    """Whether to ask Carla's OSC port before this send. `last` is `(run,
    when)` of the last probe that answered, None after a failure or before
    the first. A new Carla run (its pid) is always asked. Pure."""
    return last is None or last[0] != run or now - last[1] >= every


class AmpRefused(Exception):
    """A request about the amp the agent will not act on: `status` is the
    HTTP answer and `code` the word a client tells refusals apart by."""

    def __init__(self, reason: str, status: int = 409, code: str | None = None):
        super().__init__(reason)
        self.status = status
        self.code = code


def run_of(state: dict[str, Any] | None) -> tuple:
    """Which run of the rig an amp state belongs to: the group, the start
    and the config. A restart is a new start and a live switch a new config,
    and each replays a config's `_amp`, so either is a new seed; a model
    change (POST /amp/model) is neither, and keeps the values sent."""
    state = state or {}
    return (state.get("pgid"), state.get("started_at"), state.get("config"))


@dataclass
class AmpState:
    """What the agent last sent Carla in one run of the rig. `values` holds a
    parameter only once it is known to have been sent (by `up`'s replay, as
    far as the agent can tell, or by the agent), and `sources` says which."""

    run: tuple
    model: str | None
    values: dict[str, float] = field(default_factory=dict)
    sources: dict[str, str] = field(default_factory=dict)

    def sent(self) -> dict[str, float | None]:
        """Every parameter, None where nothing was sent: what `rigfile.diff`
        compares the next rig's `_amp` with."""
        return {name: self.values.get(name) for name in PARAMETER_INDEX}


def seed(state: dict[str, Any] | None, config: dict[str, Any] | None) -> AmpState:
    """The amp as `up` left it: the model the state file says ran, and the
    config's `_amp` parameters as `rig._replay_amp` sends them (each through
    `parameter_message`, so clamped; one it refuses, it does not send, and it
    is not here). Pure."""
    state = state or {}
    model = state.get("amp_model") or None
    described = read_amp(config or {}) or {}
    values: dict[str, float] = {}
    for name, value in (described.get("parameters") or {}).items() if isinstance(described.get("parameters"), dict) else ():
        try:
            if isinstance(value, bool):
                raise AmpError(f"{name} is not a number")
            _, payload = parameter_message(name, value)
        except (AmpError, TypeError, ValueError):
            continue
        values[name] = payload[1]
    return AmpState(run_of(state), model, values, {name: REPLAYED for name in values})


def amp_problem(state: dict[str, Any] | None, described: dict[str, Any], *, writing: bool,
                config: dict[str, Any] | None = None) -> AmpRefused | None:
    """Why the running rig's amp cannot be read (or with `writing`, changed)
    now, or None. Pure over the state file and `describe_rig`'s answer, and
    the running rig's compiled `config` when the caller has read it.

    - no rig up: 409 `no_rig`;
    - no amp child: 409 `no_amp` (started with --no-amp, a config with no
      `_amp`, a model whose file was missing at the start, which started
      the rig dry (`amp.prepare`, B1; told from the config's `_amp` or the
      override in the state), or a Carla that did not start, which `up`
      warned of);
    - writing to a run an older `up` started with the retired panel: 409
      `panel` (`rig.started_with_panel`; the module docstring says why);
    - writing to an amp child that is dead: 502 `carla_down`, since Carla is
      the one that would have to answer. A read still answers, saying so
      (GET /amp's `carla`).
    """
    if not described.get("running"):
        return AmpRefused(
            f"no rig is running, so there is no amp ({described.get('message') or 'nothing is up'})", 409, "no_rig")
    state = state or {}
    children = described.get("children") or {}
    if "amp" not in children:
        if state.get("amp_requested") is False:
            why = "it was started with --no-amp"
        elif not state.get("amp_model"):
            asked = state.get("amp_model_requested") or (read_amp(config or {}) or {}).get("model")
            why = (f"its model ({asked}) could not be found when it started, so it started without Carla and "
                   "the guitar plays dry (the start's NO AMP warning said why): put the model back, or point "
                   "the rig's amp at another, then restart the rig (POST /rig/restart)"
                   if asked else "its config has no _amp")
        else:
            why = "Carla did not start with it (see the warnings of the up that started it, and amp.log)"
        return AmpRefused(f"the running rig has no amp: {why}", 409, "no_amp")
    if writing and started_with_panel(state):
        return AmpRefused(
            "the rig was started with the retired Open Stage Control panel by an older sushi-rig, and its "
            "listener still writes to the amp, so two writers that cannot see each other would each be "
            "wrong about what the amp is at: restart the rig, which stops the panel, then set it", 409, "panel")
    if writing and children["amp"].get("alive") is not True:
        return AmpRefused(
            f"Carla (pid {children['amp'].get('pid')}) is not running, so the amp cannot be set: "
            "POST /amp/restart starts Carla alone again, the rest of the rig playing on (for a rig this "
            "agent started); POST /rig/restart restarts the whole rig", 502, "carla_down")
    return None


def parameter_request(body: Any) -> tuple[str, float, float]:
    """`(name, asked, sent)` from a POST /amp/parameter body, or `AmpRefused`
    (400). `sent` is `asked` clamped to the parameter's range, which is what
    goes to Carla and is remembered; a client sees both. Not a number, NaN,
    infinity or a bool is refused, not clamped: `amp.clamp` says why."""
    if not isinstance(body, dict):
        raise AmpRefused("the request body must be a JSON object: {\"name\", \"value\"}", 400)
    name = body.get("name")
    if not isinstance(name, str) or name not in PARAMETER_INDEX:
        raise AmpRefused(f"'name' must be one of the amp's parameters {list(PARAMETER_INDEX)}, not {name!r}", 400)
    if "value" not in body:
        raise AmpRefused(f"'value' is required: a number, {_range_said(name)}", 400)
    value = body["value"]
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise AmpRefused(f"'value' must be a number, {_range_said(name)}, not {value!r}", 400)
    return name, float(value), clamp(name, value)


def _range_said(name: str) -> str:
    low, high = PARAMETER_RANGE[name]
    unit = PARAMETER_UNIT.get(name) or ""
    return f"{low:g} to {high:g}{(' ' + unit) if unit else ''}"


def clamped_said(name: str, asked: float, sent: float) -> str | None:
    """What to say of a value that was clamped, or None if it was not."""
    if asked == sent:
        return None
    return f"{name} {asked:g} is outside {_range_said(name)}, so {sent:g} was sent"


# --------------------------------------------------------------------------- #
# Models
# --------------------------------------------------------------------------- #

def rate_problem(described: dict[str, Any], rate: int = RIG_SAMPLE_RATE) -> str | None:
    """Why a model must not be played, as `doctor` faults it (`check_models`):
    trained at another rate than the rig runs at. A model that declares no
    rate is not refused, as doctor does not fault it: it is warned of
    (`rate_warning`)."""
    declared = described.get("sample_rate")
    if declared is not None and declared != rate:
        return (f"{described.get('name')} was trained at {declared} Hz and the rig runs at {rate} Hz: NAM "
                "does no resampling, so it would play at the wrong pitch and speed")
    return None


def rate_warning(described: dict[str, Any]) -> str | None:
    if described.get("sample_rate") is None:
        return f"{described.get('name')} declares no sample rate, so a mismatch cannot be ruled out"
    return None


@dataclass
class ModelShelf:
    """The models' descriptions, read once per file version: a `.nam` is
    JSON holding every weight, megabytes for an A2 model, and the page asks
    for the list whenever its picker is drawn. Keyed by path, size and
    modification time, so a model replaced under the same name is read again."""

    describe: Callable[[Path], dict[str, Any]] = describe_model
    cache: dict = field(default_factory=dict)

    def read(self, path: Path) -> dict[str, Any]:
        """`describe_model`'s answer, or `{"error": reason}`."""
        try:
            stat = path.stat()
            key = (str(path), stat.st_size, stat.st_mtime_ns)
        except OSError as exc:
            return {"error": f"cannot read {path}: {exc}"}
        if key not in self.cache:
            try:
                self.cache[key] = self.describe(path)
            except AmpError as exc:
                self.cache[key] = {"error": str(exc)}
            except Exception as exc:  # noqa: BLE001 -- one bad model costs one entry, as in doctor
                self.cache[key] = {"error": f"{path.name} could not be read: {type(exc).__name__}: {exc}"}
        return self.cache[key]


def declared_name(described: dict[str, Any], path: Path) -> str | None:
    """The name a `.nam` gives itself in its metadata, when it gives one that
    is not its file's: shown as a description, never as the model's name.

    A model is named by its file everywhere (`name`): the file is what the rig
    and POST /amp/model name, and what the desk shows. On the rig on
    2026-11-02 the old stage said "Neve 2" and the old rack "Rupert Tape 1
    Silk RED Tape rupert Tape 1" of the same model, the second read from
    inside the file, and a player glancing between the screens could not
    tell they were one. A model's metadata says what was modelled, which is worth reading
    beside the name, not instead of it."""
    declared = described.get("declared")
    return declared if isinstance(declared, str) and declared and declared != path.stem else None


def library(root: Path, shelf: ModelShelf, current: str | None = None) -> list[dict[str, Any]]:
    """Every model in amp/models, for the picker: by file name (what POST
    /amp/model takes, and `name`, the stem, what the screens show), what it
    declares (`declared`, `declared_name`), whether it can be played
    (`usable`, and `why` not), and whether it is the one playing. Sorted by
    name."""
    folder = model_library(root)
    playing = None
    if current:
        try:
            playing = resolve_model(current, root).resolve()
        except AmpError:
            playing = None
    entries = []
    for path in sorted(folder.glob("*.nam")) if folder.is_dir() else []:
        described = shelf.read(path)
        entry: dict[str, Any] = {"model": path.name, "playing": playing is not None and path.resolve() == playing,
                                 "name": path.stem}
        if "error" in described:
            entry.update(usable=False, why=described["error"], sample_rate=None, declared=None)
        else:
            refused = rate_problem(described)
            entry.update(
                declared=declared_name(described, path),
                sample_rate=described["sample_rate"], usable=refused is None,
                why=refused, warning=rate_warning(described), architecture=described["architecture"],
                tiers=len(described["tiers"]), gear=" / ".join(
                    x for x in (described.get("gear_make"), described.get("gear_type")) if x) or None,
            )
        entries.append(entry)
    return entries


def model_request(
    body: Any, *, local: bool, root: Path, name_pattern: re.Pattern,
) -> tuple[str, Path]:
    """`(override, path)` for a POST /amp/model body, or `AmpRefused` (400).

    The same rule as `up`'s amp_model (the agent's `MODEL_NAME`, passed in as
    `name_pattern`): from anywhere but this machine a model is the name of a
    file in amp/models, never a path, so a client on the LAN cannot have the
    agent read whatever file it likes and hand it to Carla; from this machine
    an absolute path is taken too, as the CLI's --amp-model always has.
    `override` is how the state file records it, so `restart` brings it back:
    the name for one in amp/models (which `prepare` looks up there), the path
    otherwise."""
    if not isinstance(body, dict) or "model" not in body:
        raise AmpRefused("'model' is required: the name of a file in amp/models", 400)
    model = body["model"]
    if not isinstance(model, str) or not model:
        raise AmpRefused(f"'model' must be the name of a file in amp/models, not {model!r}", 400)
    if "/" in model:
        if not local:
            raise AmpRefused(f"invalid amp model {model!r}: the name of a file in amp/models, not a path "
                             "(a path is taken only from this machine)", 400)
        if not model.startswith("/") or any(c in model for c in "\n\r\0"):
            raise AmpRefused(f"invalid amp model path {model!r}: an absolute path, on one line", 400)
        path = Path(model)
        if not path.is_file():
            raise AmpRefused(f"no amp model at {model}", 400)
        return model, path
    if not name_pattern.fullmatch(model) or ".." in model:
        raise AmpRefused(f"invalid amp model {model!r}: the name of a file in amp/models", 400)
    folder = model_library(root)
    path = folder / model
    if not path.is_file():
        there = sorted(p.name for p in folder.glob("*.nam")) if folder.is_dir() else []
        raise AmpRefused(f"there is no {model!r} in amp/models: it has {there}", 400)
    return model, path


def stored_model(override: str) -> str:
    """The model as `amp.prepare` stores what ran (`amp_model`): a bare name
    is amp/models/<name>, a path is itself."""
    return override if "/" in override else f"amp/models/{override}"


def override_of(stored: str, root: Path) -> str:
    """`stored_model` backwards, for putting a model back (an undo): a model
    in amp/models by its name, anything else by its absolute path, since
    `--amp-model` takes no path relative to the checkout."""
    path = Path(stored)
    if not path.is_absolute() and path.parent == Path("amp/models"):
        return path.name
    return str(path if path.is_absolute() else Path(root) / path)


def same_model(a: str | None, b: str | None, root: Path) -> bool:
    """Whether two stored models are one file, however each was written."""
    if not a or not b:
        return False
    try:
        return resolve_model(a, root).resolve() == resolve_model(b, root).resolve()
    except AmpError:
        return a == b


# --------------------------------------------------------------------------- #
# GET /amp
# --------------------------------------------------------------------------- #

def model_view(model: str | None, root: Path, shelf: ModelShelf) -> dict[str, Any] | None:
    """The model a GET /amp names: as stored, its path, its name (the file's
    stem, `declared_name` for why), the name it gives itself (`declared`) and
    what it declares (`summarise_model`'s text as `description`), or why it
    cannot be read (`problem`)."""
    if not model:
        return None
    view: dict[str, Any] = {"stored": model, "name": Path(model).stem, "path": None, "description": None,
                            "declared": None}
    try:
        path = resolve_model(model, root)
    except AmpError as exc:
        return {**view, "problem": str(exc).split("\n", 1)[0]}
    described = shelf.read(path)
    view["path"] = str(path)
    if "error" in described:
        return {**view, "problem": described["error"]}
    return {
        **view, "declared": declared_name(described, path), "description": summarise_model(described),
        "sample_rate": described["sample_rate"], "tiers": len(described["tiers"]),
        "problem": rate_problem(described), "warning": rate_warning(described),
    }


def parameters_view(amp: AmpState) -> list[dict[str, Any]]:
    """Each parameter in Carla's order: its value (None where nothing was
    sent), range, unit, whether the page's amp card puts it on a fader
    (`panel`, not Quality: amp.PANEL_PARAMETERS says why), and where the value came from."""
    out = []
    for name in PARAMETER_INDEX:
        low, high = PARAMETER_RANGE[name]
        out.append({
            "name": name, "value": amp.values.get(name), "min": low, "max": high,
            "unit": PARAMETER_UNIT.get(name) or None, "panel": name in PANEL_PARAMETERS,
            "source": amp.sources.get(name),
        })
    return out


def amp_view(amp: AmpState, state: dict[str, Any], model: dict[str, Any] | None) -> dict[str, Any]:
    """GET /amp's answer for a rig with an amp; `model` is `model_view`'s,
    which the agent keeps per run and model rather than reading the file's
    status and summary again on every page's poll. Pure."""
    known = KNOWN_PANEL if started_with_panel(state) else KNOWN_SENT
    return {
        "ok": True, "known": known, "known_note": KNOWN_NOTE[known],
        "model": model,
        "parameters": parameters_view(amp),
        "override": state.get("amp_model_requested") or None,
    }


def role_view(config: Any) -> dict[str, Any]:
    """`{"role", "dry"}` of GET /amp: the role the shared amp sits on
    (`amp.shared_role`, the guitar's when the config names none) and the
    channels on it that take it dry (`amp.DRY_KEY`, `amp: none`), from the
    running config; the guitar's and none when it cannot be read. Pure."""
    from .amp import DRY_KEY, read_amp, shared_role

    config = config if isinstance(config, dict) else {}
    dry = config.get(DRY_KEY)
    return {"role": shared_role(read_amp(config)),
            "dry": [n for n in dry if isinstance(n, str)] if isinstance(dry, list) else []}


# --------------------------------------------------------------------------- #
# A channel's own amp (#128 part 4, ADR-0003)
# --------------------------------------------------------------------------- #
#
# Each is a Carla of its own (`amp-<channel>`), with its engine name and OSC
# port in the running config's `_amps` entry. The agent holds what it last
# sent each, as it does the shared amp's, seeded per run from that entry's
# parameters (what `up` replays into it). Its model is the entry's: the
# state file records only the shared amp's, and a channel's model is changed
# in its rig file (ADR-0003, Consequences).


def channel_entry(config: Any, channel: str) -> dict[str, Any] | None:
    """`channel`'s entry in a compiled config's `_amps`, or None. Pure."""
    from .amp import AMPS_KEY

    found = config.get(AMPS_KEY) if isinstance(config, dict) else None
    for entry in found if isinstance(found, list) else ():
        if isinstance(entry, dict) and entry.get("channel") == channel:
            return entry
    return None


def channel_amps_of(config: Any) -> list[str]:
    """The channels of a compiled config that have amps of their own, in its
    order. Pure."""
    from .amp import AMPS_KEY

    found = config.get(AMPS_KEY) if isinstance(config, dict) else None
    return [e["channel"] for e in found if isinstance(e, dict) and isinstance(e.get("channel"), str)] \
        if isinstance(found, list) else []


def seed_channel(state: dict[str, Any] | None, entry: dict[str, Any]) -> AmpState:
    """A channel amp as `up` left it: the entry's model, and its parameters
    as `rig._replay_amp` sends them (clamped; one it would refuse is not
    here), as `seed` is for the shared amp. Pure."""
    values: dict[str, float] = {}
    parameters = entry.get("parameters")
    for name, value in parameters.items() if isinstance(parameters, dict) else ():
        try:
            if isinstance(value, bool):
                raise AmpError(f"{name} is not a number")
            _, payload = parameter_message(name, value)
        except (AmpError, TypeError, ValueError):
            continue
        values[name] = payload[1]
    model = entry.get("model") if isinstance(entry.get("model"), str) else None
    # What the state file says it runs (#128 part 5): a model changed on that
    # channel's amp alone, or chosen over the rig file's and kept by `restart`.
    ran = (state or {}).get("channel_amp_models")
    if isinstance(ran, dict) and isinstance(ran.get(entry.get("channel")), str) and ran[entry.get("channel")]:
        model = ran[entry["channel"]]
    return AmpState(run_of(state), model, values, {name: REPLAYED for name in values})


def channel_amp_problem(state: dict[str, Any] | None, described: dict[str, Any], config: Any, channel: str,
                        *, writing: bool) -> AmpRefused | None:
    """Why `channel`'s own amp cannot be read (or with `writing`, changed)
    now, or None. Pure over the state file, `describe_rig`'s answer and the
    running rig's compiled `config`.

    - no rig up: 409 `no_rig`;
    - the running config cannot be read: 409 `no_config`;
    - the channel has no amp of its own: 404 `no_channel_amp`, saying
      whether it is behind the shared amp (GET /amp), set to no amp, or not
      a channel of the rig;
    - its Carla is not a child of the run (started with --no-amp, or its
      model was missing at the start, which left the channel dry): 409
      `no_amp`;
    - writing to a Carla that is dead: 502 `carla_down`.
    """
    from .amp import DRY_KEY, amp_child

    if not described.get("running"):
        return AmpRefused(
            f"no rig is running, so there is no amp ({described.get('message') or 'nothing is up'})", 409, "no_rig")
    if not isinstance(config, dict):
        return AmpRefused("the running rig's compiled config cannot be read, so its channels' amps are not "
                          "known", 409, "no_config")
    entry = channel_entry(config, channel)
    if entry is None:
        tracks = {t.get("name") for t in config.get("tracks") or [] if isinstance(t, dict)}
        if channel in (config.get(DRY_KEY) or []):
            why = "it is set to no amp (amp: none), so it plays dry"
        elif channel not in tracks:
            why = "it is not a channel of the running rig"
        elif read_amp(config):
            why = "it is behind the rig's shared amp, which is GET /amp"
        else:
            why = "the rig has no amp on it"
        return AmpRefused(f"channel {channel} has no amp of its own: {why}", 404, "no_channel_amp")
    child = amp_child(channel)
    children = described.get("children") or {}
    if child not in children:
        if (state or {}).get("amp_requested") is False:
            why = "the rig was started with --no-amp"
        else:
            why = (f"its model ({entry.get('model')}) could not be found when the rig started, or its Carla "
                   "did not start, so the channel plays dry (the start's warnings said why): put the model "
                   "back, then restart the rig (POST /rig/restart)")
        return AmpRefused(f"channel {channel}'s amp is not running: {why}", 409, "no_amp")
    if writing and children[child].get("alive") is not True:
        return AmpRefused(
            f"channel {channel}'s Carla (pid {children[child].get('pid')}) is not running, so its amp cannot "
            "be set: POST /channels/<name>/amp/restart starts it alone again, the rest of the rig playing on "
            "(for a rig this agent started); POST /rig/restart restarts the whole rig", 502, "carla_down")
    return None


def channel_amp_view(channel: str, amp: AmpState, entry: dict[str, Any], model: dict[str, Any] | None,
                     role: str | None) -> dict[str, Any]:
    """GET /channels/<name>/amp's answer: as GET /amp's (`amp_view`), with
    the channel, the role it plays from and its Carla's engine and port.
    Pure."""
    return {
        "ok": True, "channel": channel, "known": KNOWN_SENT, "known_note": KNOWN_NOTE[KNOWN_SENT],
        "model": model, "parameters": parameters_view(amp), "override": None,
        "role": role, "engine": entry.get("engine"), "osc_port": entry.get("osc_port"),
    }


# --------------------------------------------------------------------------- #
# Undo
# --------------------------------------------------------------------------- #

# A parameter is "the same" within this when undo checks it is still what
# the change left. Both are numbers the agent itself sent and remembered,
# clamped the same way, so this only absorbs float noise.
TOLERANCE = 1e-9


def undo_check(entry: dict[str, Any], amp: AmpState, root: Path) -> None:
    """`AmpRefused` (409 `stale`) unless the amp is still as `entry` left it,
    by what the agent last sent: a later change, a rig switch's step or a
    restart's replay is caught. `previous` None is a value
    never sent: there is nothing to put back."""
    args = entry["args"]
    if entry["op"] in ("amp", CHANNEL_OP):
        whose = f"channel {args['channel']}'s amp's" if entry["op"] == CHANNEL_OP else "the amp's"
        if entry.get("previous") is None:
            raise AmpRefused(
                f"cannot undo {whose} {args['name']}: nothing had been sent for it before, so what it "
                "was is not known (the plugin's own default)", 409, "stale")
        now = amp.values.get(args["name"])
        if now is None or abs(now - args["value"]) > TOLERANCE:
            raise AmpRefused(
                f"cannot undo {whose} {args['name']}: it is no longer as the change left it (it was "
                f"last sent {now!r}, the change sent {args['value']!r})", 409, "stale")
        return
    whose = f"channel {args['channel']}'s amp" if entry["op"] == CHANNEL_MODEL_OP else "the amp"
    if not same_model(amp.model, args["model"], root):
        raise AmpRefused(
            f"cannot undo the model change: {whose} plays {amp.model!r} now, not {args['model']!r}",
            409, "stale")
    if not entry.get("previous"):
        raise AmpRefused("cannot undo the model change: the model before it is not known", 409, "stale")


# --------------------------------------------------------------------------- #
# Whether the amp is wired (#246)
# --------------------------------------------------------------------------- #

# How long one look at the amp's links is taken to hold. GET /amp and
# /health are polled every second by every page, and a look is a `pw-dump`
# and a `pw-link -l`; a link qpwgraph drops is said within this. A choice,
# not a measurement.
WIRING_EVERY = 10.0
# How old a `pw-dump` the amp's look takes from the supervisor's looks may be
# (`patchbay.SHARED`): half its pace. A "wired" a switch goes on is kept for
# `WIRING_EVERY`, so it is now of the graph at most about 15 s before, where
# a look of its own made it 10 and a dump up to `WIRING_EVERY` old made it 20.
AMP_SHARED_AGE = WIRING_EVERY / 2

# The patchbay `amp.prepare` writes for a run with an amp, in the runtime
# directory, and the one qpwgraph loads for it.
AMP_PATCHBAY = "rig-amp.qpwgraph"


def unmade_amp_links(patchbay_xml: str, names: dict[str, list[str]], listing: str,
                     client: str | None = None) -> list[str]:
    """What of the amp's wiring the live graph lacks, or `[]` when the guitar
    goes into NAM and NAM goes on into Sushi. Pure.

    `patchbay_xml` is the run's amp patchbay (`amp.amp_patchbay`'s), `names`
    the alias -> live-name map (`patchbay.live_port_names`) and `listing`
    `pw-link -l`'s output, as `rig.link_problems` reads them at start. Only
    the links into `NAM:Input` and out of `NAM:Output` are looked at: Carla
    can be running, the model loaded and the rig healthy by every other
    measure while one of them is missing and the guitar goes in dry (#246).
    A patchbay that asks for neither is said as that (`amp.unwired_amp`).
    `client` is a channel's own amp's (#128, `NAM-<channel>`), whose ports
    are looked at instead; None, the shared amp's."""
    from .amp import AMP_NODE, amp_ports, unwired_amp
    from .patchbay import parse_patchbay
    from .qpwgraph import unmade_links

    amp_input, amp_output = amp_ports(client or AMP_NODE)
    problems = [f"{AMP_PATCHBAY} has no link {side}" for side in unwired_amp(patchbay_xml, client or AMP_NODE)]
    wanted = [link for link in parse_patchbay(patchbay_xml)
              if link.in_port == amp_input or link.out_port == amp_output]
    missing: list[tuple[str, str]] = []
    for pair in unmade_links(wanted, names, listing):
        if pair not in missing:  # one port saved under each profile of a device: one link
            missing.append(pair)
    if missing:
        problems.append("not linked: " + ", ".join(f"{a} -> {b}" for a, b in missing))
    return problems


def wiring_said(problems: list[str] | None, *, checked: bool = True, why: str | None = None) -> dict[str, Any]:
    """`{"wired", "problems"}` for GET /amp and /health: `wired` False with
    what is missing, True, or None when it could not be looked at (`why`).
    Pure."""
    if not checked:
        return {"wired": None, "problems": [why] if why else []}
    return {"wired": not problems, "problems": list(problems or [])}


def read_links(patchbay: Path, client: str | None = None, dump: Any = None,
               listing: Any = None) -> dict[str, Any] | None:
    """The amp's wiring as the live graph has it now: `wiring_said`'s answer,
    or None when the run has no amp patchbay to read (a run with no amp, or
    a checkout where there was none to wire it into, which `up` warned of).
    One look, no waiting: qpwgraph has made what it will by the time a rig
    is up (`up` waits for it). `client` is a channel's own amp's
    (`NAM-<channel>`, #128), None the shared amp's. `dump` reads the graph
    (`read_pw_dump` when None; the agent's looks pass the shared one,
    `patchbay.SHARED`), and `listing` runs `pw-link -l`
    (`patchbay.SHARED_LINKS` for the agent's). Blocking."""
    import subprocess

    from .patchbay import PatchbayError, live_port_names, read_pw_dump
    from .qpwgraph import PATCHBAY_TIMEOUT

    try:
        xml = patchbay.read_text()
    except OSError:
        return None
    try:
        names = live_port_names((dump or read_pw_dump)())
        result = listing() if listing is not None else subprocess.run(
            ["pw-link", "-l"], capture_output=True, text=True, check=False, timeout=PATCHBAY_TIMEOUT)
        if result.returncode != 0:
            raise OSError(f"pw-link -l exited {result.returncode}: {result.stderr.strip() or 'no output'}")
        return wiring_said(unmade_amp_links(xml, names, result.stdout, client))
    except (OSError, ValueError, subprocess.TimeoutExpired, PatchbayError) as exc:
        return wiring_said(None, checked=False, why=f"the amp's links could not be looked at: {exc}")


def link_dry(patchbay: Path, client: str | None = None) -> dict[str, Any]:
    """Link the guitar straight into the Sushi inputs the amp fed
    (`amp.dry_ports` of the run's amp patchbay), with `pw-link`: what the
    supervisor does when Carla exits, so the guitar plays dry rather than
    not at all (the rig review of 4 Dec, B1). `{"links": [(source, sink),
    ...], "problems": [...]}`, each link by the names `pw-link -l` lists;
    a link that is already there counts as made. qpwgraph leaves a link
    its file does not name alone (seen in that review, with `-a ... -m`),
    and NAM's ports are gone, so nothing it does undoes these. Blocking."""
    import subprocess

    from .amp import dry_ports
    from .patchbay import live_port_names, read_pw_dump
    from .qpwgraph import PATCHBAY_TIMEOUT

    # `client`: a channel's own amp (#128), `NAM-<channel>`; None, the shared amp.
    guitars, inputs = dry_ports(patchbay.read_text(), *([client] if client else []))
    if not guitars or not inputs:
        return {"links": [], "problems": [
            f"{patchbay.name} links nothing {'into the amp' if not guitars else 'out of the amp'}, so there is "
            "no guitar port and Sushi input to link dry"]}
    names = live_port_names(read_pw_dump())
    sources = [name for port in guitars for name in (names.get(port) or [])]
    if not sources:
        return {"links": [], "problems": [f"the guitar's port ({', '.join(guitars)}) is not in the graph"]}
    made: list[tuple[str, str]] = []
    problems: list[str] = []
    for sink in inputs:
        why = f"{sink} is not in the graph"
        for target in names.get(sink) or []:
            for source in sources:
                try:
                    result = subprocess.run(["pw-link", source, target], capture_output=True, text=True,
                                            check=False, timeout=PATCHBAY_TIMEOUT)
                except (OSError, subprocess.TimeoutExpired) as exc:
                    # Per call, as `unlink_dry`: the links already made are
                    # kept and said, so they can be taken away again.
                    why = f"pw-link {source} {target}: {exc}"
                    continue
                if result.returncode == 0 or "exists" in result.stderr.lower():
                    made.append((source, target))
                    break
                why = f"pw-link {source} {target}: {result.stderr.strip() or f'exit {result.returncode}'}"
            else:
                continue
            break
        else:
            problems.append(f"not linked dry: {why}")
    return {"links": made, "problems": problems}


def dry_links_gone(links: list) -> list[tuple[str, str]]:
    """Of the links `link_dry` made, those `pw-link -l` no longer lists: one
    look, taken a moment after they were made (`World.dry_recheck`), since
    something in the graph (qpwgraph in exclusive mode, say) could take them
    away again. Raises `OSError` or `TimeoutExpired` when it cannot look.
    Blocking."""
    import subprocess

    from .qpwgraph import PATCHBAY_TIMEOUT, GraphUnreadable, listed_links

    result = subprocess.run(["pw-link", "-l"], capture_output=True, text=True, check=False,
                            timeout=PATCHBAY_TIMEOUT)
    if result.returncode != 0:
        raise GraphUnreadable(f"pw-link -l exited {result.returncode}: {result.stderr.strip() or 'no output'}")
    listed = listed_links(result.stdout)
    return [(source, sink) for source, sink in links if (source, sink) not in listed]


def wait_amp_links(patchbay: Path, settle: float | None = None, every: float = 0.5,
                   client: str | None = None) -> dict[str, Any] | None:
    """The amp's wiring once a new Carla has had `settle` seconds (the
    patchbay's settle, `qpwgraph.PATCHBAY_SETTLE`) for qpwgraph to link it:
    `read_links`'s answer, the moment it says wired, or could not look, or
    the last look when the time is up. What `Supervisor.restart_amp` decides
    on: an amp that plays unlinked leaves the guitar silent (the review of
    #329). Blocking."""
    import time

    from .qpwgraph import PATCHBAY_SETTLE

    deadline = time.monotonic() + (PATCHBAY_SETTLE if settle is None else settle)
    while True:
        said = read_links(patchbay, client)
        if said is None or said.get("wired") is not False or time.monotonic() >= deadline:
            return said
        time.sleep(every)


def unlink_dry(links: list) -> list[str]:
    """Remove the links `link_dry` made, before Carla's own come back, so the
    dry guitar never sounds under the amped one (`amp.amp_patchbay`'s
    docstring). What could not be removed, `[]` when all went; one already
    gone is gone. Blocking."""
    import subprocess

    from .qpwgraph import PATCHBAY_TIMEOUT

    left = []
    for source, sink in links:
        try:
            result = subprocess.run(["pw-link", "-d", source, sink], capture_output=True, text=True,
                                    check=False, timeout=PATCHBAY_TIMEOUT)
        except (OSError, subprocess.TimeoutExpired) as exc:
            left.append(f"{source} -> {sink}: {exc}")
            continue
        said = result.stderr.lower()
        if result.returncode != 0 and not ("no such" in said or "not found" in said or "not exist" in said):
            left.append(f"{source} -> {sink}: {result.stderr.strip() or f'exit {result.returncode}'}")
    return left


# --------------------------------------------------------------------------- #
# Carla, the one effect
# --------------------------------------------------------------------------- #

@dataclass(frozen=True)
class Carla:
    """Carla's OSC, as the agent reaches it: `answering` (a TCP connection to
    its OSC port, see the module docstring), `send` (one UDP message,
    `parameter_message`'s) and `forget` (drop the UDP client, for the next
    Carla run or after a failure). They block; the agent runs them off its
    loop.

    And `links`, whether the amp is wired (#246): `read_links` of the run's
    amp patchbay, for the real Carla. None, the default, is "cannot tell",
    which is what a stand-in that says nothing answers."""

    answering: Callable[[], bool]
    send: Callable[[str, list], None]
    forget: Callable[[], None] = lambda: None
    links: Callable[[], "dict[str, Any] | None"] = lambda: None

    @classmethod
    def at(cls, host: str = "127.0.0.1", port: int = CARLA_OSC_PORT) -> "Carla":
        from .procs import port_is_open

        held: dict[str, Any] = {}  # the one UDP client, until forgotten

        def send(address: str, payload: list) -> None:
            if "client" not in held:
                try:
                    from pythonosc.udp_client import SimpleUDPClient
                except ImportError as exc:
                    raise AmpError("python-osc is not installed, so the agent cannot reach Carla: "
                                   "pip install -e 'tool[agent]' (python-osc is in the agent extra)") from exc
                held["client"] = SimpleUDPClient(host, port)
            held["client"].send_message(address, payload)

        def forget() -> None:
            client = held.pop("client", None)
            if client is not None:
                try:
                    client._sock.close()
                except (AttributeError, OSError):
                    pass

        def links() -> dict[str, Any] | None:
            from .patchbay import shared_pw_dump, shared_pw_links
            from .paths import runtime_dir
            from .qpwgraph import PATCHBAY_TIMEOUT

            # The agent's look, every `WIRING_EVERY` while a page polls: on
            # the dump the supervisor's looks share (`patchbay.SHARED`), at
            # most `AMP_SHARED_AGE` old (#419's review, L1), and the `pw-link
            # -l` the links' looks share (`patchbay.SHARED_LINKS`) likewise.
            return read_links(runtime_dir() / AMP_PATCHBAY,
                              dump=lambda: shared_pw_dump("amp", AMP_SHARED_AGE),
                              listing=lambda: shared_pw_links("amp", AMP_SHARED_AGE, PATCHBAY_TIMEOUT))

        return cls(answering=lambda: port_is_open(host, port), send=send, forget=forget, links=links)
