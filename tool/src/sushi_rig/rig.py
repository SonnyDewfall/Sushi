"""Start and stop the whole rig: `sushi-rig up`, `down`, `status`.

This replaces three shell scripts (`start-rig.sh`, `start-rig-and-panel.sh`,
`stop-rig.sh`). Every lifecycle failure this project has hit came from using
bash as a process supervisor, and they are all the same bug wearing different
hats — shutdown that identifies processes by *pattern* rather than by *identity*:

- `pkill -f "sushi-rig listen"` matches the command line of the shell that runs
  it, so a shutdown could kill its own caller and silently do nothing else.
- `killall sushi` never matched the running process at all. Sushi is an AppImage
  that re-execs `sushi.bin` from a randomly-named mount, so `killall` only ever
  saw the wrapper.
- `stop-rig.sh` had no pattern for open-stage-control, so it was simply left
  running — along with its Electron helpers — after a "clean" shutdown.

The fix is structural rather than a better set of patterns: every child is put
in one process group, and shutdown signals that group by the id recorded when it
was created. A process is then reachable regardless of what it renames itself
to, what it re-execs into, or whether anyone remembered to add a pattern for it.

The supervisor is deliberately unambitious. It starts children, owns the group,
and waits. It does not restart them, interpret a child dying, or try to keep the
rig healthy — a half-clever supervisor is harder to reason about than none, and
this one exists to make shutdown reliable, not to make the rig self-healing.

There are two of them since #29. When the agent is running, the CLI asks it,
and the agent starts the children itself and holds their group
(`supervisor.py`); it notices a child that dies, and says so, but restarts
nothing either. When no agent is running, `up` forks `_supervise` as it always
has. Both start what `prepare_launch` plans and write what `state_record` says,
so `status`, `down` and `restart` cannot tell which started a rig.
"""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Sequence

from .paths import checkout_root, log_dir, recorder_socket, runtime_dir, state_path
from .procs import (
    HUNG_STEPS, SHUTDOWN_STEPS, is_reaper, pgid_alive, pid_alive, port_is_open, reap_group, stop_group,
    stop_signals_preexec, wait_for_grpc,
)
from .qpwgraph import QPWGRAPH_ATTEMPTS, QPWGRAPH_SETTLE, keep_qpwgraph, launch_qpwgraph, patchbay_argument
from .state import RETIRED_CHILDREN, clear_state, is_real_id, liveness, read_state, write_state

DEFAULT_CONFIG_NAME = "electric_board"
GRPC_HOST = "127.0.0.1"
GRPC_PORT = 51051

# Shutdown escalation. SIGINT first because that is what lets Sushi unhook its
# JACK ports cleanly rather than leaving them held; the later signals exist for
# anything that ignores the polite one.
# How long to wait for Sushi's gRPC to start accepting connections.
GRPC_TIMEOUT = 15.0

# How often `_replay_amp` asks whether Carla's OSC port is up: a local
# connect, cheap, and the knobs are sent that much sooner (the rig review's
# C2).
CARLA_OSC_POLL = 0.05

# The buffer size the rig asks PipeWire for, in samples at the graph rate.
#
# This used to be left to whatever the desktop happened to be doing, and on a
# fresh machine that turned out to be 2048 — 42.7 ms per block, measured as
# 42.69 ms of delay through Sushi and audible as the "high latency" this was
# first reported as. Worse, it was *sticky*: a JACK client sets
# `node.lock-quantum`, so Sushi pins whatever the graph was at when it started
# and holds it there for its whole life, however the graph later changes.
#
# So the rig states it rather than inheriting it, for the same reason it states
# `LV2_PATH`: a number this audible should come from the repository and not
# from the machine. 256 measured 5.35 ms through Sushi with the chain at 2%
# of its budget and no xruns, and was the default until 8 Dec 2026.
#
# 128 is the default since: the owner's loopback measured the iD14 alone, rig
# down, at 28-29.5 ms round trip at 256, 20.4 ms at 128 and 15.7 ms at 64, and
# an empty Sushi added nothing measurable at 256 or 128. So 128 takes about
# 9 ms off what the player hears, for twice the wakeups. `up --quantum N`
# (one of QUANTA) asks for another on one start, and a restart or a switch
# keeps it.
#
# Going back to 256 for every start is this one line: QUANTUM = 256.
QUANTUM = 128

# The quanta a start may ask for (`up --quantum`), at RATE: 1.3, 2.7, 5.3 and
# 10.7 ms a block. Smaller starves a laptop; larger is the latency 128 removes.
QUANTA = (64, 128, 256, 512)

# The graph rate the rig asks PipeWire for, beside the quantum in every
# `PIPEWIRE_QUANTUM` it sets. Every config here declares 48000; a take is
# planned only for a config at this rate (`transport.plan_for_run`), since the
# capture engine refuses a graph running at another.
RATE = 48000


def quantum_refusal(quantum: Any) -> str | None:
    """Why `quantum` is not one a start may ask for (`QUANTA`), or None."""
    if isinstance(quantum, bool) or not isinstance(quantum, int) or quantum not in QUANTA:
        return (f"a quantum of {quantum!r} is not one the rig runs at: one of "
                + ", ".join(map(str, QUANTA)) + f" samples at {RATE} Hz")
    return None


def quantum_of(value: str | None) -> int | None:
    """The quantum in a `PIPEWIRE_QUANTUM` value (`"128/48000"`), as
    `plan_children` sets it on each child, or None for anything else. What
    the recorder plans a take for: its own environment says the quantum the
    run asked for, whatever `QUANTUM` says now."""
    if not value:
        return None
    head, _, rate = value.partition("/")
    if not head.isdigit() or (rate and rate != str(RATE)):
        return None
    quantum = int(head)
    return quantum if quantum in QUANTA else None


def child_environment(
    base: dict[str, str], child: dict[str, Any]
) -> dict[str, str]:
    """The environment one child is started with.

    Scoped per child rather than set on the supervisor, because the patchbay
    has no business being dragged to the audio path's buffer size.

    `env_set` is **assigned, not defaulted**: stating these values in the
    repository is the entire point, so an inherited one must not win. While
    this merged with `setdefault`, a `PIPEWIRE_QUANTUM` already in the
    environment put the rig back on the desktop's buffer size, and an
    inherited `PIPEWIRE_PROPS` once replaced a child's own outright — each
    quietly undoing the fix it sits beside, which is why the precedence is now
    pinned by a test instead of trusted.
    """
    env = dict(base)
    for key in child.get("env_unset", ()):
        env.pop(key, None)
    for key, value in child.get("env_set", {}).items():
        env[key] = value
    return env


class RigError(Exception):
    """Something the user needs to fix, reported without a traceback."""


def plugins_folder(root: Path) -> Path:
    """The rig's plugins: the one folder on its `LV2_PATH`
    (docs/reference/plugins.md), checked before a start (`check_plugins`)
    and handed to every child (`_supervise`, `supervisor._rig_env`)."""
    return root / "plugins"


def plugins_refusal(
    config: dict[str, Any], root: Path, name: str, *, amp: bool, amp_model: str | None = None,
    switch_from: str | None = None, folder: Path | None = None,
    words: tuple[str, str, str] | None = None,
) -> tuple[str | None, list[str]]:
    """`(why rig `name` must not start, the warnings to give if it does)` for
    the compiled `config`, the refusal None when there is nothing to refuse:
    whether every plugin Sushi would load is in `folder`,
    `plugins_folder(root)` unless given, as Sushi needs it
    (`plugins.preflight`). Shared by `up`, the agent's start (both through
    `prepare_launch`), `restart` before it stops anything, and the agent's
    rig switch, revert and channel load, so all of them refuse in the same
    words. `switch_from`, the rig playing, words it as a switch; `words`,
    `(heading, nothing, again)`, as anything else.

    Never raises for what it reads: a config section it cannot make sense of
    (an `_amp` with no plugin) is the compile's or the amp's to refuse."""
    from .plugins import preflight, preflight_refusal, preflight_warnings

    folder = folder if folder is not None else plugins_folder(root)
    pre = preflight(config, folder, amp=amp, amp_model=amp_model)
    if words is None and switch_from is not None:
        words = (f"Not switched to {name}", f"Nothing was changed: {switch_from} plays on.",
                 "switch to it again")
    refusal = None
    if pre.missing or pre.broken:
        heading, nothing, again = words or (f"{name} was not started", "Nothing was started.",
                                            "start the rig again")
        refusal = preflight_refusal(name, pre, folder, root, heading=heading, nothing=nothing, again=again)
    return refusal, preflight_warnings(pre, folder)


def check_plugins(
    config_path: Path, root: Path, name: str, *, amp: bool, warn: Callable[[str], None],
    amp_model: str | None = None,
) -> None:
    """`plugins_refusal` for the config file `up` would start: `RigError`
    for a refusal, `warn` for each warning."""
    try:
        config = json.loads(config_path.read_text())
    except (OSError, ValueError) as exc:
        raise RigError(f"{name} was not started: its config {config_path} cannot be read: {exc}") from exc
    refusal, warnings = plugins_refusal(config if isinstance(config, dict) else {}, root, name, amp=amp,
                                        amp_model=amp_model)
    if refusal:
        raise RigError(refusal)
    for warning in warnings:
        warn(warning)


def restart_plugins_refusal(
    config_name: str, options: dict[str, Any], root: Path | None = None, *, running: bool = True,
    silent: Sequence[str] = (),
) -> str | None:
    """Why the rig `restart` would bring back (`restart_arguments`) must not
    be stopped for it, or None, decided before `down`: whether it compiles
    and can be wired on the run's machine file against the live graph
    (`check_rig`), then `plugins_refusal` on its config. A restart that
    `up` would then refuse left no rig at all (review of PR #198, for a
    plugin; the rig review of 4 Dec, for a broken machine file and for the
    interface unplugged); refused here, the running one is left as it is.
    An amp whose model file is gone is not refused: `up` starts the rig
    without it, the guitar dry, and says so (`amp.prepare`, B1), which a
    rig whose Sushi crashed is better off with than a refusal. `running` is whether
    the rig to be stopped has its group up (`restart_is_playing`), and
    `silent` what of it is not sounding (`not_sounding`): only a rig whose
    group is up and whose Sushi and amp are alive "plays on" (review of PR
    #198, and of PR #324).

    Until 4 Dec a rig that would not compile or wire was let through here,
    for `up` to "refuse in its own words", which it did once `down` had
    taken the rig away. Its words are kept: they follow the heading."""
    root = root if root is not None else checkout_root()
    heading = f"{config_name} was not restarted"
    nothing = nothing_stopped(config_name, running, silent)
    machine = options.get("machine")
    try:
        config = check_rig(config_name, root, Path(machine) if machine else None)
    except RigError as exc:
        return f"{heading}: {exc}\n{nothing} Put that right, then restart it again."
    if not isinstance(config, dict):
        return None
    refusal, _ = plugins_refusal(config, root, config_name, amp=False,
                                 words=(heading, nothing, "restart it again"))
    return refusal


def nothing_stopped(config_name: str, running: bool, silent: Sequence[str] = ()) -> str:
    """What a restart refused before `down` says of the rig left as it was:
    that it plays on only when it does (its group up, nothing in `silent`)."""
    if not running:
        return "Nothing was stopped."
    if silent:
        return f"Nothing was stopped, but {config_name} is NOT playing: {'; '.join(silent)}."
    return f"Nothing was stopped: {config_name} plays on."


# The children without which a running rig makes no sound: Sushi, and the
# amp when it runs one (the guitar goes through it).
SOUNDING_CHILDREN = ("sushi", "amp")


def not_sounding(state: dict[str, Any], alive: Callable[[int], bool] | None = None) -> list[str]:
    """What of the run `state` describes is not alive though the rig needs
    it to sound (`SOUNDING_CHILDREN`, by the pids the state file records),
    one line each; [] when they all are. The holder outlives a crash of
    Sushi or Carla, so a group that runs is not a rig that plays (review of
    PR #324)."""
    alive = alive or pid_alive
    children = state.get("children")
    if not isinstance(children, dict):
        return []
    from .amp import is_amp_child

    # A channel's own amp (#128, `amp-<channel>`) sounds as the shared one does.
    sounding = [*SOUNDING_CHILDREN, *(n for n in children if is_amp_child(n) and n not in SOUNDING_CHILDREN)]
    return [f"{name} (pid {children[name]}) is not running"
            for name in sounding
            if name in children and is_real_id(children[name]) and not alive(children[name])]


def playing_bytes(state: dict[str, Any]) -> bytes | None:
    """The bytes of the rig file the run `state` describes is playing, as
    its compiled config records them (`stamp_source`), or None when it
    records none or cannot be read. Read before a restart's `down`, since
    the `up` after it writes over that config: what a restart whose `up`
    failed brings back (`up(rig_bytes=...)`), the rig as it was playing
    rather than its file as it is now."""
    path = state.get("config")
    if not isinstance(path, str) or not path:
        return None
    try:
        config = json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return None
    return playing_source(config)[1]


def restart_is_playing(state: dict[str, Any]) -> bool:
    """Whether the rig a restart would stop, as `state` records it, has its
    group running now (`liveness`), as against gone: the rig a restart whose
    `up` failed brings back. Its holder outlives a crash of Sushi or Carla,
    so this is not that it sounds (`not_sounding`): a rig whose Sushi
    crashed is brought back too, which can only bring its sound back."""
    return liveness(state, pid_alive, pgid_alive) == "running"


def keep_failed_logs(logs: Path) -> Path:
    """Move the children's logs a failed start left in `logs` to
    `logs/failed-restart/`, emptied of an earlier one's first, before a
    restart brings the rig back, whose children write over `logs/<name>.log`
    (review of PR #324: the failure named a sushi.log that then held the
    healthy run's). Where they went."""
    kept = logs / "failed-restart"
    if kept.is_dir():
        for old in kept.iterdir():
            if old.is_file():
                old.unlink()
    kept.mkdir(parents=True, exist_ok=True)
    for log in logs.glob("*.log"):
        if log.is_file():
            log.replace(kept / log.name)
    return kept


def logs_moved(said: str, logs: Path, kept: Path) -> str:
    """`said` with each path into `logs` pointing into `kept`
    (`keep_failed_logs`)."""
    return said.replace(f"{logs}/", f"{kept}/")


# --- paths ------------------------------------------------------------------


def prepare_rig(
    name: str,
    root: Path,
    runtime: Path,
    *,
    machine_file: Path | None = None,
    dump: str | None = None,
    muted: bool = False,
    rig_bytes: bytes | None = None,
) -> dict[str, Any]:
    """Everything a run of a v2 rig needs, written out: the compiled config and
    the patchbay generated for it (#30's last slice).

    A rig of channels is compiled by `emit_rig` to the config Sushi loads,
    under the runtime directory, never into `config/`: the rig file is the
    source and the compiled form is a run's artefact, like the amp's Carla
    project. The patchbay comes from the rig and the machine file, through the
    same `patchbay_for` as `patchbay generate`, because the committed
    `rig.qpwgraph` describes the v1 layout: on guitar_vocal it would feed the
    guitar into input 1, the vocal channel under v2, and wire the microphone
    to inputs the rig does not read. Read off the files on 2026-11-01, not
    heard, and exactly the kind of healthy-looking silence this project has
    paid for before.

    `dump` is the live graph's pw-dump text; None reads it. `machine_file`
    defaults to this machine's. `muted` (`up --muted`, #224) starts the
    master muted, Mute all held through a restart or a switch by restart:
    the compiled config sets the master track's own mute
    (`rigfile.muted_master`), so not a sample reaches the monitors before
    the agent could have muted it. Raises `RigError` with the reason, since
    a rig whose channels cannot be wired must not come up half-wired.

    `rig_bytes` compiles those bytes in place of the rig file's: a restart
    whose `up` failed bringing back the rig that was playing
    (`playing_bytes`), whatever the file says now.
    """
    from .rigfile import compile_warnings, muted_master

    path, machine_file, machine, spec, compiled = _compile_named_rig(name, root, machine_file, rig_bytes)
    if muted:
        compiled = muted_master(compiled)
    xml, warnings = _wire(path, machine, spec, dump)

    # Unconditional, as it was before the compile was shared: the provenance
    # is the rig file's, whatever `_meta` turned out to be.
    source = f"config/rigs/{name}.yaml"
    config = write_compiled(name, compiled, runtime)
    patchbay = config.parent / f"{name}.qpwgraph"
    patchbay.write_text(xml)
    return {
        "config": config,
        "patchbay": patchbay,
        "source": source,
        # The map's lines a switch's job wins over (#266) first: the compile's.
        # and the values a profile's limit holds (#178).
        "warnings": compile_warnings(compiled) + list(warnings),
        # What the config and patchbay were compiled against, for the state
        # file: a restart, a switch and a take must compile against the same one.
        "machine": machine_file,
    }


def check_rig(name: str, root: Path, machine_file: Path | None = None, *, dump: str | None = None) -> dict[str, Any]:
    """The config `up` would run for rig `name`, compiled and wired as
    `prepare_rig` does, against `dump` (None reads the live graph), with
    nothing written; or `RigError`, in `prepare_rig`'s words. What a
    restart asks before it stops anything (`restart_plugins_refusal`)."""
    path, _, machine, spec, compiled = _compile_named_rig(name, root, machine_file)
    _wire(path, machine, spec, dump)
    return compiled


def _wire(path: Path, machine: Any, spec: Any, dump: str | None) -> tuple[str, list[str]]:
    """`(patchbay, warnings)` for rig file `path`'s `spec` on `machine`,
    against `dump` (None reads the live graph), or `RigError`."""
    from .patchbay import PatchbayError, patchbay_for, read_pw_dump

    if dump is None:
        try:
            dump = read_pw_dump()
        except PatchbayError as exc:
            raise RigError("cannot read the PipeWire graph to wire the rig: " + "; ".join(exc.problems)) from exc
    try:
        return patchbay_for(spec, machine, dump, rig_name=path.name)
    except PatchbayError as exc:
        raise RigError(f"{path.name} cannot be wired on this machine:\n  " + "\n  ".join(exc.problems)) from exc


def _compile_named_rig(
    name: str, root: Path, machine_file: Path | None = None, data: bytes | None = None,
) -> tuple[Path, Path, Any, Any, dict[str, Any]]:
    """`(rig file, machine file, machine, spec, compiled config)` for rig
    `name` of config/rigs, or `RigError` with the reason: everything
    `prepare_rig` needs before the live graph, and all a live switch (#93)
    needs, which compares the compiled config with the running one and wires
    nothing. One function, so the two cannot compile a rig differently.

    Every failure is a `RigError`, not only the ones foreseen below: a YAML
    syntax error, a file that cannot be read, anything the compiler raises.
    A switch refuses on a `RigError` with the running rig left playing, and
    anything else escaped it as a bare 500 with nothing in /health (found by
    review); `midi_listener.rig_problem`, which this replaced, caught them
    all too.

    `data`, when given, is compiled as the file's bytes, and the file is
    not read (`prepare_rig`'s `rig_bytes`)."""
    path = root / "config" / "rigs" / f"{name}.yaml"
    try:
        return _compile_named_rig_unguarded(name, root, path, machine_file, data)
    except RigError:
        raise
    except Exception as exc:  # noqa: BLE001 -- said, with its type, as a refusal
        raise RigError(f"{path.name}: {type(exc).__name__}: {exc}") from exc


def _compile_named_rig_unguarded(
    name: str, root: Path, path: Path, machine_file: Path | None, data: bytes | None = None,
) -> tuple[Path, Path, Any, Any, dict[str, Any]]:
    import yaml

    from .rigfile import RigFileError, parse_rig

    if data is None:
        if not path.is_file():
            raise RigError(f"no such rig: {path}")
        # Read once: the bytes compiled are the bytes recorded (`stamp_source`).
        data = path.read_bytes()
    try:
        loaded = parse_rig(yaml.safe_load(data.decode("utf-8")))
    except RigFileError as exc:
        raise RigError(f"{path.name}:\n  " + "\n  ".join(exc.problems)) from exc
    machine_file, machine, spec, compiled = _compile_loaded(loaded, path.name, root, machine_file)
    # The provenance `emit` writes, so a take and a save know which file this
    # run came from.
    meta = compiled.setdefault("_meta", {})
    if isinstance(meta, dict):
        meta["source"] = f"config/rigs/{name}.yaml"
    stamp_source(compiled, data)
    return path, machine_file, machine, spec, compiled


# What a run plays, as the bytes of its rig file (#142): every config
# compiled from a rig file carries the SHA-256 of the exact bytes compiled,
# and those bytes, in `_meta`, which Sushi ignores. They are written with
# the config, in the same write, by whatever makes the rig play it (`up`, a
# restart, a live switch of any kind), and the state file names that
# config, so the agent across its restarts, the CLI and a pedal's switch all
# read the same answer. A save that makes the file what plays stamps its
# bytes the same way (the agent's `_stamp_playing`). The agent compares a
# file's hash with it ("File changed"); a reload's Undo puts the bytes back.
SOURCE_SHA = "source_sha256"
SOURCE_TEXT = "source_text"


def source_digest(data: bytes) -> str:
    """The SHA-256 a config records of the rig file bytes it was compiled from."""
    import hashlib

    return hashlib.sha256(data).hexdigest()


def stamp_source(config: dict[str, Any], data: bytes | None) -> dict[str, Any]:
    """`config` saying it plays rig file bytes `data` (None: no file does,
    so neither is recorded). In place, and returned."""
    meta = config.get("_meta")
    if not isinstance(meta, dict):
        meta = config["_meta"] = {}
    meta.pop(SOURCE_SHA, None)
    meta.pop(SOURCE_TEXT, None)
    if data is not None:
        meta[SOURCE_SHA] = source_digest(data)
        meta[SOURCE_TEXT] = data.decode("utf-8")
    return config


def playing_source(config: Any) -> tuple[str | None, bytes | None]:
    """`(sha256, bytes)` of the rig file a running config says it plays,
    each None when not recorded (a config compiled before #142, or one no
    file is, as a save-as that waits for a restart). The bytes only when
    they hash to the recorded SHA."""
    meta = config.get("_meta") if isinstance(config, dict) else None
    sha = meta.get(SOURCE_SHA) if isinstance(meta, dict) else None
    if not isinstance(sha, str):
        return None, None
    text = meta.get(SOURCE_TEXT)
    data = text.encode("utf-8") if isinstance(text, str) else None
    return sha, data if data is not None and source_digest(data) == sha else None


def _compile_loaded(
    loaded: Any, label: str, root: Path, machine_file: Path | None,
) -> tuple[Path, Any, Any, dict[str, Any]]:
    """`(machine file, machine, spec, compiled config)` for a rig already
    parsed, or `RigError`: the half of `_compile_named_rig` after the file is
    read, shared with `compile_rig_draft` so a rig not yet written is compiled
    exactly as `up --rig` will compile it once it is. `label` names it in a
    refusal."""
    from .machine import MachineError, MachineSpec, instrument_problems, machine_path, rig_controller
    from .rigfile import RigFileError, compile_rig, emit_compiled

    machine_file = machine_file or machine_path(root)
    try:
        machine = MachineSpec.load(machine_file)
    except MachineError as exc:
        raise RigError(
            f"a rig of channels needs the machine file to wire its inputs, and "
            f"{machine_file.name} could not be read: {exc}"
        ) from exc
    problems = machine.validate()
    if problems:
        raise RigError(f"{machine_file.name}: " + "; ".join(problems))

    # The MIDI map (#34) names a controller the machine file describes.
    try:
        controller = rig_controller(loaded, machine)
    except MachineError as exc:
        raise RigError(f"{label}: {exc}") from exc
    # Each synth channel (#286) an instrument the machine file describes.
    problems = instrument_problems(loaded, machine)
    if problems:
        raise RigError(f"{label}:\n  " + "\n  ".join(problems))
    # Compiled once, with the map: the same spec wires the patchbay and
    # becomes the config. The kind that Sushi loads, so with the copies to
    # stereo (stereo.py), and refused for a plugin plugin-ports.txt lacks.
    try:
        spec, fixed = compile_rig(loaded, controller)
        compiled = emit_compiled(loaded, spec, fixed)
    except RigFileError as exc:
        raise RigError(f"{label}:\n  " + "\n  ".join(exc.problems)) from exc
    return Path(machine_file), machine, spec, compiled


def compile_rig_draft(raw: Any, root: Path, machine_file: Path | None = None) -> dict[str, Any]:
    """The config a rig file holding `raw` would run as, or `RigError` with
    every reason it would not come up: for the web UI's new rig and channel
    edits, which must refuse before they write (agent.py's rig files block).

    The same steps as `up --rig` takes on a file, in the same words, and
    nothing of its own: parsed as `load_rig` parses (names, the channel
    ceiling, widths), compiled against the machine file as
    `_compile_named_rig` compiles (the copies to stereo, the MIDI map), and
    wired as `prepare_rig` wires, through `patchbay_for`. The wiring is what
    knows the roles: a channel on a role the machine file lacks, a stereo
    channel on a one-port role without `mono_to_stereo`, a mono one on a
    two-port role, and a master whose role is not a pair are all the
    patchbay's refusals, not the compiler's, so compiling alone would accept
    a rig `up` then refuses. Wired offline (`dump=None`): whether each port
    is in the live graph is a question for the start, not for the file.

    Every failure is a `RigError`, as `_compile_named_rig` makes it, so a
    caller has one thing to catch."""
    import copy

    from .patchbay import PatchbayError, patchbay_for
    from .rigfile import RigFileError, parse_rig

    label = f"{raw.get('name')}.yaml" if isinstance(raw, dict) and isinstance(raw.get("name"), str) else "the rig"
    try:
        try:
            loaded = parse_rig(copy.deepcopy(raw))
        except RigFileError as exc:
            raise RigError(f"{label}:\n  " + "\n  ".join(exc.problems)) from exc
        machine_file, machine, spec, compiled = _compile_loaded(loaded, label, root, machine_file)
        try:
            patchbay_for(spec, machine, None, rig_name=label)
        except PatchbayError as exc:
            raise RigError(f"{label} cannot be wired on this machine:\n  " + "\n  ".join(exc.problems)) from exc
    except RigError:
        raise
    except Exception as exc:  # noqa: BLE001 -- said, with its type, as a refusal
        raise RigError(f"{label}: {type(exc).__name__}: {exc}") from exc
    meta = compiled.setdefault("_meta", {})
    if isinstance(meta, dict) and isinstance(raw.get("name"), str):
        meta["source"] = f"config/rigs/{raw['name']}.yaml"
    return compiled


def compile_named_rig(name: str, root: Path, machine_file: Path | None = None) -> dict[str, Any]:
    """The config `up --rig name` would run, compiled and not written, or
    `RigError`: what a live switch (#93) diffs against the running one."""
    return _compile_named_rig(name, root, machine_file)[-1]


def write_compiled(name: str, compiled: dict[str, Any], runtime: Path) -> Path:
    """Write a compiled rig where a run's config lives, and return the path.

    Their own directory: the runtime root holds the state file (rig.json),
    the amp's project and its patchbay, so a rig called `rig` would otherwise
    share a name with the state file."""
    out = runtime / "rigs"
    out.mkdir(parents=True, exist_ok=True)
    config = out / f"{name}.json"
    from .state import write_atomically

    # Whole or not at all: a running rig's config is rewritten while it plays
    # (a pedal assigned live, #192), and the agent and the recorder read it.
    write_atomically(config, json.dumps(compiled, indent=2) + "\n")
    return config


# The sleep lock (rig review of 4 Dec, B6): a laptop that sleeps, or
# suspends when its lid closes, stops the sound, and nothing held it awake
# while a rig was up. The child's name in the state file, and who logind
# says holds the lock (`doctor.check_lid` tells it from a desktop's).
SLEEP_LOCK = "sleep-lock"
SLEEP_LOCK_WHO = "sushi-rig"

# The power hold (Sonny's crackle of 22 Dec): power-profiles-daemon holds
# the performance profile for as long as the rig is up, and puts back what
# was set before when it goes (power.py says why and how). The child's name
# in the state file.
POWER_HOLD = "power-hold"
# The rig's children whose exit costs no sound and is no crash: kept apart
# by the supervisor (`Supervisor.sleep_lock_lost`, `power_hold_lost`).
HOLDS = (SLEEP_LOCK, POWER_HOLD)


def plan_children(
    root: Path,
    config: Path,
    *,
    amp_project: Path | None = None,
    channel_amps: "list[dict[str, Any]] | tuple" = (),
    patchbay: Path | None = None,
    recorder_socket: Path | None = None,
    quantum: int | None = None,
    sleep_lock: bool = False,
    power_hold: bool = False,
) -> list[dict[str, Any]]:
    """The children to start, in order, as data.

    `quantum` is the block size the run asks PipeWire for (`QUANTUM` when
    None), the same on every child in the audio path, the recorder, Sushi
    and the amp: two JACK clients each locking another is a fight nobody
    wins. Nothing else in the chain has a block size of its own to keep in
    step: the limiter and the tuner run inside Sushi, which takes the JACK
    period (`-j`) and hands its plugins 64-sample chunks whatever it is, and
    NAM in Carla is given Carla's JACK period as its block.

    Never the visualiser's tap (`vistap`): the agent starts that on demand,
    while the page's visualiser listens, and `up` from the command line
    never does.

    `recorder_socket`, for a run of a rig of channels, plans the recorder
    (`sushi-rig recorder`, recorder_process.py), answering on that socket:
    what records a take from the web UI.

    Pure so what is planned can be asserted without launching anything.
    Each entry is `{name, command, optional}` — `optional` marks a
    child whose failure should be reported but not abort startup, which is the
    patchbay: it is not in the audio path.

    `sleep_lock` plans the sleep lock first (`SLEEP_LOCK`): logind's block
    on sleep, idle and the lid switch, for as long as the rig is up.
    `power_hold` plans the power hold next (`POWER_HOLD`): the performance
    power profile, held for as long as the rig is up.

    No tuner: the external one this started first was removed (#262), and a
    tuner in the rig is to replace it (#58, not built yet).
    """
    children: list[dict[str, Any]] = []
    asked = {"PIPEWIRE_QUANTUM": f"{QUANTUM if quantum is None else quantum}/{RATE}"}

    if sleep_lock:
        # First, so the laptop is kept awake before there is a sound to
        # lose. `systemd-inhibit` holds the lock for as long as the command
        # it runs, which never ends by itself; both are in the rig's group,
        # so `down` releases it with the rest. Optional: a lock logind
        # refuses (polkit, or no logind at all) leaves a rig that plays and
        # a warning from `up`. Its exit is never a crash: the supervisor
        # keeps it apart (`Supervisor.sleep_lock_lost`).
        children.append({
            "name": SLEEP_LOCK,
            # `--no-ask-password`: a lock polkit would grant only after a
            # password is refused at once, never left waiting on a prompt
            # nobody sees.
            "command": ["systemd-inhibit", "--no-ask-password", "--what=sleep:idle:handle-lid-switch",
                        f"--who={SLEEP_LOCK_WHO}", "--why=a rig is up", "--mode=block",
                        "sleep", "infinity"],
            "optional": True,
        })

    if power_hold:
        # Before the sound too, so the CPU is at speed when it starts.
        # `powerprofilesctl launch` holds the profile while the command it
        # runs runs, which never ends by itself; the daemon lets the hold go
        # when its holder quits however it quits, so `down`, or a rig that
        # dies, puts back the profile that was set before. Optional, and
        # never a crash, as the sleep lock: a hold refused (polkit, or no
        # daemon) leaves a rig that plays and a warning
        # (`Supervisor.power_hold_lost`, `power.warning`).
        from .power import HOLD_APP, HOLD_REASON, PERFORMANCE

        children.append({
            "name": POWER_HOLD,
            "command": ["powerprofilesctl", "launch", "--profile", PERFORMANCE, "--reason", HOLD_REASON,
                        "--appid", HOLD_APP, "--", "sleep", "infinity"],
            "optional": True,
        })

    children.append({
        "name": "qpwgraph",
        # `-n` (--nonexclusive): qpwgraph leaves alone a link its file does
        # not name, whatever the user's qpwgraph.conf says (`Exclusive=`,
        # which `-a` alone takes as given). The guitar linked dry when Carla
        # exits (`amp_live.link_dry`) is such a link, and an exclusive
        # patchbay would take it away again (the review of #329). In
        # qpwgraph's parser in v0.9.9 and v1.0.5 alike (src/qpwgraph.cpp,
        # read at both tags); it is applied after the config is read
        # (`apply_args`), and qpwgraph can store it back in that config when
        # it saves its state (its window hidden or closed, in v1.0.5).
        "command": ["qpwgraph", "-a", str(patchbay or root / "Patchbay" / "rig.qpwgraph"), "-n", "-m"],
        "optional": True,
        # qpwgraph is a Qt app that registers with the desktop session manager
        # over ICE. The supervisor runs in its own session (see `_supervise`),
        # and from there that registration makes Qt quit immediately and
        # silently — no error, no output, an empty log, exactly like the stale
        # socket does. Isolated by A/B: identical command and environment, the
        # only difference being a new session, dies; with SESSION_MANAGER
        # removed from that same new session, it lives.
        #
        # Nothing here wants to be session-managed anyway. These are background
        # services, not desktop applications that should be asked to save state
        # and quit at logout.
        "env_unset": ["SESSION_MANAGER"],
    })

    if recorder_socket is not None:
        # Records takes for the agent (the web UI's record bar). Under
        # pw-jack, for the reason Sushi and the amp are: the capture engine is
        # a JACK client, and the system libjack finds no server on a
        # PipeWire-only machine (see capture.py). With the quantum Sushi runs
        # at, which a take is planned for: the capture engine refuses a graph
        # that grants another (`capture.check_granted`), and PipeWire applies
        # this to a client only when it starts. Optional, as the patchbay is: a
        # rig that cannot record still plays, and GET /record says why it
        # cannot. It takes nothing about the run: each request names the
        # run's files, since a live switch or a save-as changes them while it
        # runs.
        children.append({
            "name": "recorder",
            "command": [
                "pw-jack", str(root / "tool" / ".venv" / "bin" / "sushi-rig"), "recorder",
                "--socket", str(recorder_socket),
            ],
            "optional": True,
            "env_set": dict(asked),
        })

    children.append({
        "name": "sushi",
        "command": ["pw-jack", "./sushi", "-j", "-c", str(config)],
        "optional": False,
        "env_set": dict(asked),
    })

    if amp_project is not None:
        # The neural amp, in Carla, because Sushi cannot set its model — see
        # amp.py. Optional in the same sense the recorder is: the rig is perfectly
        # playable without it, and a missing Carla should say so rather than
        # stop the rig coming up.
        children.append({
            "name": "amp",
            # `pw-jack`, for the same reason Sushi has it. Carla links against
            # the system libjack, which on a PipeWire-only machine finds no
            # server and exits during startup — "jack server is not running or
            # cannot be started", in the amp log, nowhere else. PipeWire's own
            # libjack lives in a directory the loader does not search, so only
            # the shim puts it in front. It worked before this was noticed
            # because the previous machine had a jackd to fall back on, which
            # made the rig quietly non-portable in exactly the way `LV2_PATH`
            # is kept narrow to prevent.
            "command": ["pw-jack", "carla", "-n", str(amp_project)],
            "optional": True,
            # The same quantum as Sushi. Two JACK clients each locking a
            # different one is a fight nobody wins.
            "env_set": dict(asked),
        })

    for amp in channel_amps:
        # A channel's own amp (#128, ADR-0003): a Carla each, so restarting
        # one leaves the others playing (measured: none silent while another
        # restarted). Each by its own engine name, and its own OSC port over
        # both protocols, given in the environment Carla reads them from
        # (CarlaEngineOsc.cpp): without them a second Carla takes the
        # first's port + 1 and its plugin becomes `Carla.01/NAM`, saying
        # nothing. Its plugin's name is in its project (`amp.carla_project`).
        children.append({
            "name": amp["child"],
            "command": ["pw-jack", "carla", "-n", str(amp["project"])],
            "optional": True,
            "env_set": {
                **asked,
                "CARLA_CLIENT_NAME": amp["engine"],
                "CARLA_OSC_TCP_PORT": str(amp["osc_port"]),
                "CARLA_OSC_UDP_PORT": str(amp["osc_port"]),
            },
        })

    return children


def format_uptime(seconds: float) -> str:
    seconds = int(max(0, seconds))
    if seconds < 60:
        return f"{seconds}s"
    if seconds < 3600:
        return f"{seconds // 60}m {seconds % 60}s"
    return f"{seconds // 3600}h {(seconds % 3600) // 60}m"


# --- what both supervisors decide -------------------------------------------
#
# A rig is started by one of two supervisors: the one `up` forks (`_supervise`,
# when no agent is running) and the agent's (`supervisor.py`, #29). Everything
# they must agree on -- what the state file says, what a startup problem is
# called -- is decided here, once, so the two cannot
# drift into rigs that `status` and `restart` read differently.


def state_record(
    launch: "Launch",
    *,
    supervisor_pid: int,
    pgid: int,
    children: dict[str, int],
    log_dir: Path,
    started_at: str,
) -> dict[str, Any]:
    """The state file for a rig that is up: what `status`, `down` and
    `restart` read. Pure.

    `launch` says what was asked for and what was planned; the rest is what
    starting it produced. `supervisor_pid` is whatever leads the group and
    lives as long as the rig: the forked supervisor itself, or the agent's
    group holder. `liveness` requires the two ids to be equal, which both
    supervisors make true by construction.
    """
    return {
        "supervisor_pid": supervisor_pid,
        "pgid": pgid,
        "config_name": launch.config_name,
        "config": str(launch.config),
        "started_at": started_at,
        "children": dict(children),
        "log_dir": str(log_dir),
        "amp_model": launch.amp_model,
        # What was asked for, which `children` cannot say once an optional
        # child has failed to start. `restart` reads these. No
        # `tuner_requested` since the tuner was removed (#262): one an older
        # `up` wrote is ignored.
        "amp_requested": launch.amp_requested,
        # Whether the visualiser's tap may be offered (`--no-visualiser-tap`
        # says never). The agent starts it on demand (`vistap`), so it is
        # never among `children`; `restart` and a switch keep the choice.
        "visualiser_tap_requested": launch.visualiser_tap_requested,
        # The override as the caller gave it, None when there was none. Not
        # `amp_model`, which is what *ran* and so includes the config's own
        # choice: restoring that would pin today's model for good, and a
        # later edit to the config would be ignored by every restart.
        "amp_model_requested": launch.amp_model_requested,
        # The rig file the run was compiled from, `config/rigs/<name>.yaml`.
        # A state file an older `up` wrote for a v1 config has none.
        "rig": launch.rig_source,
        # The machine file that run was compiled against. A restart, a
        # switch and a take recompile the rig and must
        # read the same file, not whatever this host's default is.
        "machine": _machine_record(launch.machine_file),
        # Mute all (#224): the master muted from the start (`up --muted`),
        # which the agent then keeps here as it mutes and unmutes, so a
        # restart or a switch brings it back as it was. Only while muted.
        **({"muted": True} if launch.muted else {}),
        # The playing setlist and its current song (#224, setlist.py): the
        # agent rewrites it as the songs change, and a restart or a switch
        # by restart passes it on (`up --setlist --song`). Only while one plays.
        **({"setlist": {"name": launch.setlist, "song": launch.song}} if launch.setlist else {}),
        # The quantum the run asked for (`plan_children`), which `doctor`
        # checks Sushi's node against, and `up --quantum N` when it was asked
        # for, which a restart and a switch keep. Not the one granted: the
        # play log's pw-top samples say that.
        "quantum": QUANTUM if launch.quantum is None else launch.quantum,
        **({"quantum_requested": launch.quantum_requested} if launch.quantum_requested is not None else {}),
        # Each channel's own amp (#128 part 5): the model each runs, which a
        # model change of one channel's amp rewrites (`channel_amp_restarted_state`),
        # and the models chosen for some of them over the rig file's, which
        # `restart` brings back as `amp_model_requested` is for the shared
        # amp. Only for a rig whose channels have amps of their own.
        **({"channel_amp_models": {a["channel"]: a.get("model") for a in launch.channel_amps}}
           if launch.channel_amps else {}),
        **({"channel_amp_models_requested": dict(launch.channel_amp_models_requested)}
           if launch.channel_amp_models_requested else {}),
    }


def qpwgraph_problem(root: Path) -> str:
    """What to say when qpwgraph would not stay up."""
    return (
        f"qpwgraph would not stay running after "
        f"{QPWGRAPH_ATTEMPTS} attempts — the patchbay is not "
        "connected, so you likely won't hear anything even "
        "though Sushi is running. Start it by hand: "
        f"qpwgraph -a {root / 'Patchbay' / 'rig.qpwgraph'}"
    )


def qpwgraph_retry_line(attempt: int, status: int | None) -> str:
    """The agent's log line for one more qpwgraph start (#14). Pure."""
    return (f"qpwgraph exited (status {status}) within {QPWGRAPH_SETTLE:g} s of starting; "
            f"starting it again, attempt {attempt} of {QPWGRAPH_ATTEMPTS}")


def qpwgraph_kept_problem(statuses: list[int | None]) -> str:
    """What `up` warns of when qpwgraph stayed up only after a retry: the
    attempt it took and why the ones before went (#14). Pure."""
    attempt = len(statuses) + 1
    which = "the first" if attempt == 2 else f"the first {attempt - 1}"
    went = ", ".join(str(s) for s in statuses)
    return (f"qpwgraph stayed up on attempt {attempt} of {QPWGRAPH_ATTEMPTS}: {which} exited "
            f"(status {went}) within {QPWGRAPH_SETTLE:g} s of starting (#14)")


def startup_exit_problem(name: str, returncode: int | None, logs: Path) -> str:
    """What to say about a child that started and then exited before the rig
    was up. The amp gets more, because its absence is a sound, not a silence."""
    problem = (
        f"{name} exited during startup (status {returncode}) — "
        f"see {logs / f'{name}.log'}"
    )
    if name.startswith("amp-"):
        # A channel's own amp (#128): that channel alone is silent.
        problem += (
            f"; the rig is up but channel {name[len('amp-'):]} has NO AMP in its signal path: "
            "patched through it, the channel is silent unless it is linked dry"
        )
        return problem
    if name == "amp":
        # Not "running dry": the guitar is patched through the amp, so it is
        # silent unless something links it dry, which only a rig the agent
        # holds does, and says in its own words (`Supervisor._go_dry`; the
        # review of #329).
        problem += (
            "; the rig is up but there is NO AMP in the signal path: the "
            "guitar, patched through it, is silent unless it is linked dry "
            "(a rig the agent started is, and /health's amp_dry says so) "
            "or the amp is restarted"
        )
    return problem + power_hold_note(name)


def power_hold_note(name: str, *, started: bool = True) -> str:
    """What the power hold's absence means, said with the start's words
    for it: "" for any other child. `started`: whether `powerprofilesctl`
    ran at all. Pure."""
    if name != POWER_HOLD:
        return ""
    from .power import GUIDE, SET_BY_HAND

    why = ("power-profiles-daemon refused the hold (polkit allows it only to an active local session) "
           "or is not running: the log says which" if started
           else "`powerprofilesctl` is not installed: it comes with power-profiles-daemon")
    return (f"; the performance power profile is not held, so a laptop in a power-saving mode can "
            f"crackle ({why}). Run `{SET_BY_HAND}` while playing; see {GUIDE}")


def up_summary(config_name: str, state: dict[str, Any]) -> str:
    """What `up` prints once the rig is up, from the state file it wrote."""
    lines = [f"Rig up: {config_name}"]
    for name, child_pid in (state.get("children") or {}).items():
        lines.append(f"  {name:10} pid {child_pid}")
    lines += ["", f"Logs: {state.get('log_dir')}", "Stop with: sushi-rig down"]
    return "\n".join(lines) + "\n"


def sushi_ready(alive: Callable[[], bool] | None) -> bool:
    """Whether Sushi's gRPC answered within `GRPC_TIMEOUT`, giving up early
    once `alive` says our Sushi has exited."""
    return wait_for_grpc(GRPC_HOST, GRPC_PORT, GRPC_TIMEOUT, alive)


def link_problems(plan: list[dict[str, Any]], root: Path, running: set[str], rig_run: bool) -> list[str]:
    """What to say about the loaded patchbay's links (`_unmade_link_problems`)."""
    return _unmade_link_problems(_patchbay_in(plan, root), running, rig_run=rig_run)


def spawn_child(command: list[str], *, cwd: Path, env: dict[str, str], log: Path | None) -> subprocess.Popen:
    """Start one child, its output to `log` (or nowhere), its stdin closed,
    SIGINT and SIGTERM at their defaults (`procs.stop_signals_preexec`, #236:
    after `_honour_stop_signals`, nothing is needed between fork and exec).
    The forked supervisor's spawn; the agent's adds the group it holds."""
    if log is None:
        return subprocess.Popen(command, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                preexec_fn=stop_signals_preexec())
    with open(log, "wb") as sink:
        return subprocess.Popen(command, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                                stdout=sink, stderr=sink, preexec_fn=stop_signals_preexec())


def start_child(
    child: dict[str, Any], *, root: Path, env: dict[str, str], logs: Path,
    spawn: Callable[..., subprocess.Popen],
) -> tuple[subprocess.Popen, Path]:
    """Start one planned child (not qpwgraph, which has its own retries):
    its process and its log, `logs/<name>.log`. `OSError` if it cannot be
    started. The one way a planned child is started, by `start_children` and
    by the agent's Carla-only restart (`Supervisor.restart_amp`), so the amp
    comes back with exactly the command and environment `up` gave it."""
    log = logs / f"{child['name']}.log"
    return spawn(child["command"], cwd=root, env=child_environment(env, child), log=log), log


def amp_project_of(children: list[dict[str, Any]]) -> Path | None:
    """The Carla project the planned amp child loads (the last argument of
    `carla -n <project>`, as `plan_children` builds it), or None for a plan
    with no amp. Pure."""
    for child in children:
        if child.get("name") == "amp":
            command = list(child.get("command") or [])
            return Path(command[-1]) if len(command) > 1 else None
    return None


def amp_restarted_state(
    state: dict[str, Any], *, model: str, override: str, pid: int,
) -> dict[str, Any]:
    """The state file after the amp alone was restarted on another model (the
    agent's POST /amp/model): the new Carla's pid, the model that runs
    (`amp_model`, prepare's form), and the override as `restart` brings it
    back (`amp_model_requested`, a name in amp/models or an absolute path,
    as `--amp-model` takes it). Everything else as it was. Pure.

    Recorded as an override because that is what it is: the rig's own config
    still names its own model, and `restart` (`restart_arguments`) would load
    that one again without it, silently undoing a change the player made."""
    children = dict(state.get("children") or {})
    children["amp"] = pid
    return {**state, "children": children, "amp_model": model, "amp_model_requested": override}


def channel_amp_restarted_state(
    state: dict[str, Any], *, channel: str, child: str, model: str, override: str | None, pid: int,
) -> dict[str, Any]:
    """The state file after one channel's own amp was restarted on another
    model (#128 part 5, the agent's POST /channels/<name>/amp/model): its
    Carla's new pid, the model it runs (`channel_amp_models`, prepare's
    form), and the override `restart` brings back
    (`channel_amp_models_requested`; `override` None is the rig file's own
    model, so none is kept for that channel). Everything else as it was. Pure.

    An override, as `amp_restarted_state` records the shared amp's: the rig
    file still names the channel's own model, and `restart` would load it
    again without one."""
    children = {**(state.get("children") or {}), child: pid}
    models = {**(state.get("channel_amp_models") or {}), channel: model}
    requested = dict(state.get("channel_amp_models_requested") or {})
    if override:
        requested[channel] = override
    else:
        requested.pop(channel, None)
    updated = {**state, "children": children, "channel_amp_models": models}
    if requested:
        updated["channel_amp_models_requested"] = requested
    else:
        updated.pop("channel_amp_models_requested", None)
    return updated


def start_children(
    launch: "Launch",
    *,
    env: dict[str, str],
    logs: Path,
    spawn: Callable[..., subprocess.Popen],
    launch_qpwgraph: Callable[..., "subprocess.Popen | None"],
    keep_qpwgraph: Callable[..., "subprocess.Popen | None"],
    sushi_ready: Callable[["Callable[[], bool] | None"], bool],
    link_problems: Callable[[list, Path, set, bool], list[str]],
    replay_amp: Callable[[dict[str, float]], None],
    on_start: Callable[[str, subprocess.Popen, Path], None] = lambda name, proc, log: None,
    replay_channel_amp: "Callable[[dict[str, Any]], None] | None" = None,
    channel_amp_problems: "Callable[[tuple, dict[str, subprocess.Popen]], list[str]] | None" = None,
    step: Callable[[str], None] = lambda doing: None,
    abandoned: Callable[[], bool] = lambda: False,
    say: Callable[[str], None] = lambda line: None,
    qpwgraph_attempts: Callable[[int], None] = lambda attempts: None,
) -> tuple[dict[str, subprocess.Popen], list[str], str | None]:
    """Start the planned children, in order, with every check a start makes:
    `(the children started, the problems to warn of, the failure that stopped
    the start or None)`. Blocking.

    The one start routine (#29): the forked supervisor runs it in its own
    process, and the agent runs it in a worker thread with `spawn`,
    `launch_qpwgraph` and `keep_qpwgraph` bound to the group it holds. What a start checks, and in
    what order, therefore cannot drift between the two, as it had begun to.

    qpwgraph is started first and believed later (the rig review's C2):
    `launch_qpwgraph` starts one and returns at once, the rest of the rig is
    started and Sushi's gRPC waited for meanwhile, and then `keep_qpwgraph`
    waits out what is left of its settle and starts it again if it died. Its
    1.5 s watch for #14 overlaps the rest of the start instead of coming
    before it. Its patchbay is activated, so the links of children that came
    up first are made when it does (from qpwgraph's `-a`; not yet watched on
    the rig). It is handed on once kept; a start that fails or is abandoned
    before then hands it on as it is, to be stopped with the rest.

    A qpwgraph started again is said as it is (`say`, a line in the agent's
    log), and how many attempts it took is handed on once known
    (`qpwgraph_attempts`, for the play log's start event); one kept after a
    retry is a warning too, so `up` says it whichever way it ran.

    `on_start` hears each child as it starts (qpwgraph once kept), so the
    agent watches it from the first moment; `step` hears what is being done, for the agent to say what
    was still running if it gives up waiting; `abandoned` is asked after each
    process starts, and once it says yes nothing more is started, and what was
    started last is stopped (the agent has torn the rest down by then).
    """
    root = launch.root
    procs: dict[str, subprocess.Popen] = {}
    problems: list[str] = []
    # A qpwgraph started and not yet kept: (its plan entry, the process, when).
    unkept: tuple[dict[str, Any], subprocess.Popen, float] | None = None

    def started(name: str, proc: subprocess.Popen, log: Path) -> bool:
        if abandoned():
            proc.kill()
            proc.wait()
            return False
        procs[name] = proc
        on_start(name, proc, log)
        return True

    def given_up(failure: str) -> tuple[dict[str, subprocess.Popen], list[str], str]:
        # A qpwgraph not kept yet is handed on as it is, to be stopped with
        # the rest (or killed here, the start being abandoned). One that has
        # exited already is handed on too, as it was before it was watched
        # meanwhile: its exit is said with the failure, as part of what went
        # wrong in that start (`test_a_child_that_exits_during_a_failed_start_
        # is_the_failures_not_a_crash`).
        if unkept is not None:
            started("qpwgraph", unkept[1], logs / "qpwgraph.log")
        return procs, problems, failure

    for child in launch.children:
        if abandoned():
            return given_up("abandoned")
        name = child["name"]
        if name == "qpwgraph":
            step("starting qpwgraph, clearing any it finds first")
            proc = launch_qpwgraph(child, root, env, logs)
            if proc is None:
                problems.append(qpwgraph_problem(root))
                continue
            unkept = (child, proc, time.monotonic())
            continue
        step(f"starting {name}")
        try:
            proc, log = start_child(child, root=root, env=env, logs=logs, spawn=spawn)
        except OSError as exc:
            if child["optional"]:
                problems.append(f"{name} did not start ({exc}){power_hold_note(name, started=False)}")
                continue
            return given_up(f"{name} did not start: {exc}")
        if not started(name, proc, log):
            return given_up("abandoned")

    sushi_proc = procs.get("sushi")
    alive = (lambda: sushi_proc.poll() is None) if sushi_proc else None
    step(f"waiting for Sushi's gRPC on {GRPC_HOST}:{GRPC_PORT}")
    if not sushi_ready(alive):
        why = (
            "Sushi exited during startup"
            if sushi_proc and sushi_proc.poll() is not None
            else f"Sushi's gRPC never came up on {GRPC_HOST}:{GRPC_PORT}"
        )
        return given_up(f"{why} — see {logs / 'sushi.log'}")
    if abandoned():
        return given_up("abandoned")
    if unkept is not None:
        child, proc, since = unkept
        unkept = None
        step("keeping qpwgraph: seeing it stay up, and starting it again if it died")
        statuses: list["int | None"] = []

        def retried(attempt: int, status: "int | None") -> None:
            statuses.append(status)
            say(qpwgraph_retry_line(attempt, status))

        kept = keep_qpwgraph(proc, child, root, env, logs, since=since, retried=retried)
        if not abandoned():  # else the next step may have begun, and the count is its own
            qpwgraph_attempts(1 + len(statuses))
        if kept is None:
            problems.append(qpwgraph_problem(root))
        else:
            if statuses:
                problems.append(qpwgraph_kept_problem(statuses))
            started("qpwgraph", kept, logs / "qpwgraph.log")  # killed, if given up meanwhile
        # In the plan's place, as before: the forked supervisor's state file
        # lists it first (the agent's orders its own, `Held.add`).
        order = [entry["name"] for entry in launch.children]
        for name in sorted(procs, key=lambda n: order.index(n) if n in order else len(order)):
            procs[name] = procs.pop(name)
    if abandoned():
        # Given up while qpwgraph was kept (its retries take up to 3 s): no
        # links to wait for in a rig torn down.
        return given_up("abandoned")

    # A child that starts and *then* exits was, until this check, silent.
    # Popen succeeding only means the binary existed; Carla dying a second
    # later for want of a JACK server left `up` printing READY and a rig
    # with no amp in it, which is precisely the "processing silence while
    # looking perfectly healthy" failure principle 8 exists to forbid. The
    # amp's own symptom was worse than absence: the only warning came from
    # the parameter replay timing out, which reads as "your knobs are at
    # their defaults" rather than "you have no amp".
    for name, proc in procs.items():
        if proc.poll() is not None:
            problems.append(startup_exit_problem(name, proc.returncode, logs))

    # Every link the loaded patchbay asked for: a channel whose source never
    # reaches it is a rig that comes up healthy and silent, which is how the
    # committed patchbay would have treated a v2 guitar_vocal (read off the
    # files, 2026-11-01). Non-fatal like its neighbours, and guarded: a `pw-dump` or `pw-link` that cannot run
    # must not cost a rig that is playing.
    running = {name for name, proc in procs.items() if proc.poll() is None}
    if "qpwgraph" in running:
        step("checking the patchbay's links were made")
        problems += link_problems(launch.children, root, running, True)

    if launch.amp_model and "amp" in running:
        # Carla starts with the model but with the plugin's own default
        # knob positions; the saved values have to be sent once it is
        # listening. Never fatal — a rig with an amp at its defaults is
        # much better than no rig.
        step("restoring the amp's knobs")
        try:
            replay_amp(launch.amp_values or {})
        except Exception as exc:  # noqa: BLE001 - see above
            problems.append(f"amp parameters not restored: {exc}")

    # Each channel's own amp (#128): its knobs, sent to its own Carla, then
    # the check that each Carla is the one asked for. Carla says nothing when
    # a name or a port it was given is taken (ADR-0003), so a second Carla
    # can come up as `Carla.01/NAM-...` on the next port, and a knob sent to
    # the port asked for then reaches whatever holds it. Never fatal, as the
    # shared amp's are not: the rest of the rig plays.
    amps = [amp for amp in getattr(launch, "channel_amps", ()) if amp.get("child") in running]
    if amps:
        replay = replay_channel_amp or (lambda amp: _replay_amp(
            amp.get("values") or {}, port=amp["osc_port"], engine=amp["engine"]))
        for amp in amps:
            step(f"restoring the knobs of channel {amp.get('channel')}'s amp")
            try:
                replay(amp)
            except Exception as exc:  # noqa: BLE001 - see above
                problems.append(f"channel {amp.get('channel')}'s amp parameters not restored: {exc}")
        step("checking each channel amp's Carla has the names and ports it was given")
        try:
            from .amp_group import identity_problems

            problems += (channel_amp_problems or identity_problems)(
                tuple(amps), {amp["child"]: procs[amp["child"]] for amp in amps})
        except Exception as exc:  # noqa: BLE001 - a check, never the rig's end
            problems.append(f"could not check the channel amps' names and ports: {type(exc).__name__}: {exc}")
    return procs, problems, None


# --- process helpers --------------------------------------------------------


def _honour_stop_signals() -> None:
    """For the forked supervisor, the group's leader: honour `down`'s polite
    signals as one started from a terminal does, whatever `up` was started
    with (#236). SIGINT is Python's own handler again, so it is a
    KeyboardInterrupt and then `_fork_supervisor`'s `os._exit`; SIGTERM its
    default. Only an inherited "ignored" is changed. Its children have theirs
    reset by `spawn_child`."""
    if signal.getsignal(signal.SIGINT) == signal.SIG_IGN:
        signal.signal(signal.SIGINT, signal.default_int_handler)
    if signal.getsignal(signal.SIGTERM) == signal.SIG_IGN:
        signal.signal(signal.SIGTERM, signal.SIG_DFL)


def _supervise(launch: "Launch", *, ready_w: int) -> None:
    """The supervisor process: own the group, start the children, then wait.

    The supervisor when no agent is running; the agent's own is
    `supervisor.Supervisor`. Both start the children with `start_children`.
    Runs only in the forked child. `os.setsid()` makes it session and process
    group leader, and every child spawned from here inherits that group — so
    `down` can reach the whole tree with one `killpg`, including Sushi's
    re-exec'd `sushi.bin`.

    It stays alive purely to *own the group id*. If it exited and left the
    children orphaned, the recorded pgid would be a dead pid that Linux is free
    to reuse, and a later `down` could signal an unrelated process group.

    `ready_w` is a pipe back to the parent: the parent blocks on it so `up` only
    prints its summary once the rig is actually up, and reports a startup
    failure as a failure rather than returning a cheerful prompt.
    """
    os.setsid()
    _honour_stop_signals()
    root = launch.root
    logs = log_dir()
    logs.mkdir(parents=True, exist_ok=True)

    # Let go of the parent's stdin, stdout and stderr. A fork inherits them, so
    # without this the supervisor holds the write end of `up`'s stdout for as
    # long as the rig runs — and anything reading that output waits forever for
    # an EOF that never comes. Caught by piping `sushi-rig up` into grep, which
    # hung despite `up` itself having finished; it also means a terminal can be
    # closed without the supervisor still holding its tty.
    #
    # The ready pipe is deliberately untouched: it is how the parent learns the
    # rig is up, and it is closed explicitly once that has been said.
    devnull = os.open(os.devnull, os.O_RDWR)
    for stream in (0, 1, 2):
        os.dup2(devnull, stream)
    if devnull > 2:
        os.close(devnull)

    env = dict(os.environ)
    # The sole entry, deliberately: no /usr/lib/lv2 fallback. plugins/ holds
    # exactly the bundles this rig uses, so a missing or renamed plugin fails
    # loudly instead of silently resolving against a system copy and hiding a
    # portability break.
    env["LV2_PATH"] = str(plugins_folder(root))

    def report(message: str) -> None:
        os.write(ready_w, (message + "\n").encode())

    try:
        # The module's names, looked up now, so a test that stands one in
        # (the real-fork tests do) has it reach the routine.
        procs, problems, failure = start_children(
            launch, env=env, logs=logs, spawn=spawn_child, launch_qpwgraph=launch_qpwgraph,
            keep_qpwgraph=keep_qpwgraph,
            sushi_ready=sushi_ready, link_problems=link_problems, replay_amp=_replay_amp,
        )
        if failure is not None:
            report(f"FAIL {failure}")
            return
        write_state(state_record(
            launch, supervisor_pid=os.getpid(), pgid=os.getpgrp(),
            children={name: proc.pid for name, proc in procs.items()}, log_dir=logs,
            started_at=datetime.now(timezone.utc).isoformat(),
        ))
        for problem in problems:
            report(f"WARN {problem}")
        report("READY")
    except Exception as exc:  # noqa: BLE001 - the parent must hear about it
        report(f"FAIL {exc}")
        return

    os.close(ready_w)
    # Nothing to do but exist. The group id is the product.
    while True:
        try:
            os.wait()
        except ChildProcessError:
            signal.pause()
        except InterruptedError:
            continue


def _machine_record(machine_file: Path | None) -> str | None:
    """The machine file as the state file holds it. Absolute: the agent and
    the recorder read it from their own working directories, and a path
    relative to where `up` was run would fail there."""
    return str(machine_file.resolve()) if machine_file else None


def _patchbay_in(children_plan: list[dict[str, Any]], root: Path) -> Path:
    """The patchbay file qpwgraph was planned with: its positional argument
    (`qpwgraph.patchbay_argument`; `-a` is a flag, `--activated`), or the
    committed file when the plan names none (a stubbed plan in a test, or a
    qpwgraph started some other way). Pure, and tolerant of a command that
    is not qpwgraph's real one, because the supervisor's blanket `except`
    turns any surprise here into a FAIL that tears down a playing rig."""
    for child in children_plan:
        if child.get("name") != "qpwgraph":
            continue
        named = patchbay_argument([str(a) for a in (child.get("command") or [])])
        if named is not None:
            return Path(named)
    return root / "Patchbay" / "rig.qpwgraph"


def _wanted_links(patchbay: Path, running: set[str]) -> list:
    """The links of `patchbay` to look for with the children `running` up:
    all of them but those to or from a rig node of a child not running
    (`patchbay.child_of_node`) and those of a child the rig no longer
    starts (`patchbay.without_retired`). See `_unmade_link_problems`.
    Raises what reading and parsing the file raise."""
    from .patchbay import child_of_node, parse_patchbay, without_retired

    def wanted_link(link) -> bool:
        for node in (link.out_node, link.in_node):
            child = child_of_node(node)
            if child and child not in running:
                return False
        return True

    return [link for link in without_retired(parse_patchbay(patchbay.read_text())) if wanted_link(link)]


def patchbay_links_now(patchbay: Path, running: set[str],
                       dump: Callable[[], str] | None = None,
                       listing: Callable[[], Any] | None = None) -> dict[str, Any]:
    """One look at the loaded patchbay's links, with no waiting (the rig
    review's B2e): `{"linked": True, "missing": []}`, `{"linked": False,
    "missing": [[out, in], ...]}` naming each link the graph lacks once, by
    the patchbay's own names for its ports (the aliases saved in the file,
    which are not always the names `pw-link -l` prints), or
    `{"linked": None, "missing": [], "problem": why}` when it could not be
    looked at. The links wanted are `up`'s (`_wanted_links`); what the
    supervisor asks every `LINKS_EVERY` seconds while a rig plays, since a
    link dropped while qpwgraph is not running is never made again and the
    channel it fed is silent. Never raises. Blocking: a `pw-link -l` and a
    `pw-dump` (`dump`, `read_pw_dump` when None; the supervisor's look
    passes the shared one, `patchbay.SHARED`), and the `pw-link -l` likewise
    (`listing`, `patchbay.SHARED_LINKS`)."""
    from .patchbay import PatchbayError, live_port_names, read_pw_dump
    from .qpwgraph import wait_for_links

    try:
        wanted = _wanted_links(patchbay, running)
        found = wait_for_links(wanted, lambda: live_port_names((dump or read_pw_dump)()), settle=0,
                               listing=listing)
    except (OSError, ValueError, subprocess.TimeoutExpired, PatchbayError) as exc:
        return {"linked": None, "missing": [],
                "problem": f"could not look at {patchbay.name}'s links: {' '.join(str(exc).split())}"}
    missing: list[list[str]] = []
    for out_port, in_port in found:
        if [out_port, in_port] not in missing:  # one port saved under each profile of a device
            missing.append([out_port, in_port])
    return {"linked": not missing, "missing": missing}


def _unmade_link_problems(
    patchbay: Path, running: set[str], *, rig_run: bool = False
) -> list[str]:
    """What to say about links the loaded patchbay asked for and the graph
    lacks: one problem naming them all, or one saying the check could not be
    made. Never raises: this runs inside the supervisor's try, where an
    exception would report FAIL and tear down a playing rig.

    `running` is the rig's own children that are up, by their child names
    ("sushi", "amp", "recorder"). A link is left out when one of its ends is
    a rig node (`patchbay.rig_node_names`: "sushi", "NAM", "Carla", the
    tap's) of a child that is not in `running`, the node taken to its child
    by `patchbay.child_of_node` ("NAM" and "Carla" are the amp's): a link to Sushi
    is left out while Sushi is not running, and one to the amp while the
    amp is not. Until #274 the node's own name was looked for in `running`,
    so a link to `NAM` was left out always and the amp's links were never
    waited for or said here. A link to or from a
    child the rig no longer starts (`patchbay.without_retired`) is left out
    too: a patchbay saved when it started the tuner still wires fmit, and
    that link is nothing to wait for or to say. The advice names the
    file qpwgraph loaded; a rig run adds the machine file, which is where its
    patchbay's ports come from (`rig_run`, which every run is since the v1
    configs were retired, #218; False is the committed patchbay's advice).
    """
    from .patchbay import PatchbayError, child_of_node, live_port_names, read_pw_dump
    from .qpwgraph import wait_for_links

    try:
        wanted = _wanted_links(patchbay, running)
        missing = wait_for_links(wanted, lambda: live_port_names(read_pw_dump()))
    except (OSError, ValueError, subprocess.TimeoutExpired, PatchbayError) as exc:
        return [
            f"could not check whether {patchbay.name}'s links were made ({exc}) — "
            "if a channel is silent, look at the patchbay in qpwgraph"
        ]
    # Each link once: a port saved under each profile of a device is one link
    # (#344's review). The amp's apart from the rest: a NAM that registers
    # after the settle is found wired by the agent's look at the amp's links,
    # which takes its own warning back (`agent.amp_unwired_warning`) and
    # leaves the others standing.
    from .amp import is_amp_child

    amp_links = {(link.out_port, link.in_port) for link in wanted
                 if is_amp_child(child_of_node(link.out_node)) or is_amp_child(child_of_node(link.in_node))}
    unique = list(dict.fromkeys(missing))
    others = [pair for pair in unique if pair not in amp_links]
    amps = [pair for pair in unique if pair in amp_links]
    advice = (
        "check the device is present and the machine file names its ports"
        if rig_run else
        f"check the device is present, then wire it in qpwgraph and save {patchbay}"
    )
    problems = []
    if others:
        problems.append(
            f"{len(others)} link(s) in {patchbay.name} were not made: {_links_shown(others)}. "
            f"A channel whose input is among them is silent while everything looks "
            f"healthy; {advice}")
    if amps:
        problems.append(
            f"{len(amps)} of the amp's link(s) in {patchbay.name} were not made: {_links_shown(amps)}. "
            "The guitar goes in dry, or not at all, while the amp looks healthy; if the amp's "
            f"wiring is not found made in a moment, {advice}")
    return problems


def _links_shown(pairs: list[tuple[str, str]]) -> str:
    """Up to six links as `out -> in`, and how many more."""
    shown = ", ".join(f"{a} -> {b}" for a, b in pairs[:6])
    return shown + (f" and {len(pairs) - 6} more" if len(pairs) > 6 else "")


def _replay_amp(values: dict[str, float], timeout: float = 5.0, *, port: int | None = None,
                engine: str = "Carla") -> None:
    """Send the saved knob positions to a freshly started Carla.

    Carla starts with the model loaded but with the plugin's own default knob
    positions, so the saved values have to be sent once it is listening.

    The wait is a TCP connect. Carla serves OSC over *both* TCP and UDP on the
    same port, and our sends are UDP — where a send to a closed port succeeds
    silently and tells you nothing. The TCP side gives a readiness signal the
    UDP side cannot.

    `port` and `engine` are a channel amp's (#128); left out, the shared
    amp's, `amp.CARLA_OSC_PORT` and `Carla`.
    """
    from pythonosc.udp_client import SimpleUDPClient

    from .amp import CARLA_OSC_PORT as SHARED_PORT, parameter_message

    CARLA_OSC_PORT = SHARED_PORT if port is None else port
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if port_is_open("127.0.0.1", CARLA_OSC_PORT):
            break
        time.sleep(CARLA_OSC_POLL)
    else:
        raise RuntimeError("Carla's OSC server never came up")

    client = SimpleUDPClient("127.0.0.1", CARLA_OSC_PORT)
    refused = []
    for name, value in values.items():
        try:
            address, payload = parameter_message(name, value, engine)
        except Exception:  # noqa: BLE001 - one bad value must not stop the rest
            refused.append(name)
            continue
        client.send_message(address, payload)
    if refused:
        # After the valid ones are sent, so the amp is as close to its saved
        # sound as it can be; and loud, so a NaN in a config is not a knob
        # quietly left at Carla's default.
        raise RuntimeError("not sent, as not valid: " + ", ".join(refused))


def _fork_supervisor(supervise: Callable[[int], None]) -> tuple[int, int]:
    """Fork the supervisor; return its pid and the read end of the ready pipe.

    Kept apart from `up` so that the fork and the pipe are the one place a test
    has to stand in for, and everything `up` *decides* -- refuse, clear, report
    -- can be pinned without forking anything.

    The child runs `supervise(write_end)` and then leaves with `os._exit`,
    never by returning: returning would unwind into the caller's stack and run
    the parent's cleanup and `atexit` handlers a second time, in a process that
    is meant to be a detached daemon.
    """
    ready_r, ready_w = os.pipe()
    pid = os.fork()
    if pid == 0:
        os.close(ready_r)
        try:
            supervise(ready_w)
        finally:
            os._exit(0)
    os.close(ready_w)
    return pid, ready_r


@dataclass(frozen=True)
class Launch:
    """A rig ready to start: the children planned and everything the state
    file will record, decided before anything is started. What `up` hands
    its forked supervisor, and what the agent's supervisor starts itself."""

    root: Path
    config_name: str
    config: Path
    children: list[dict[str, Any]]
    amp_model: str | None
    amp_values: dict[str, float]
    amp_requested: bool
    amp_model_requested: str | None
    rig_source: str
    machine_file: Path
    # Whether the agent may offer the visualiser's tap (`vistap`). False
    # unless said, so a Launch built by hand offers none.
    visualiser_tap_requested: bool = False
    # Whether the master starts muted (`up --muted`, Mute all, #224).
    muted: bool = False
    # The setlist the agent follows and its current song (`up --setlist NAME
    # --song N`, #224): None for none. Nothing of the sound: carried so a
    # restart or a switch by restart keeps following it.
    setlist: str | None = None
    song: int = 0
    # Each channel's own amp (#128): `amp._prepare_channel_amps`' entries,
    # as `_launch_amp` keeps them, each run by its child `amp-<channel>`.
    # Empty for a rig with the shared amp or none.
    channel_amps: tuple = ()
    # The quantum the run asks PipeWire for (`plan_children`), and whether
    # it was asked for (`up --quantum N`) rather than `QUANTUM`'s: only an
    # asked one is kept by a restart, so the line in `QUANTUM` decides every
    # start that did not ask. None plans `QUANTUM`.
    quantum: int | None = None
    quantum_requested: int | None = None
    # A model chosen for a channel's own amp over its rig file's (#128 part
    # 5): `{channel: override}`, the override as `--amp-model` takes one (a
    # name in amp/models, or an absolute path). Set by a model change of one
    # channel's amp (`Supervisor.restart_channel_amp`), and passed on by
    # `restart` (`restart_arguments`), so a restart keeps it.
    channel_amp_models_requested: Any = field(default_factory=dict)


def prepare_launch(
    config_name: str = DEFAULT_CONFIG_NAME,
    *,
    amp: bool = True,
    amp_model: str | None = None,
    warn: Callable[[str], None] | None = None,
    machine: str | None = None,
    visualiser_tap: bool = True,
    muted: bool = False,
    setlist: str | None = None,
    song: int = 0,
    rig_bytes: bytes | None = None,
    quantum: int | None = None,
    channel_amp_models: dict[str, str] | None = None,
) -> Launch:
    """Everything `up` does before it starts a process: refuse a second rig,
    compile a rig of channels, prepare the amp, plan the children.

    Shared by both supervisors (#29), so a rig the agent starts is refused,
    compiled and planned exactly as one `up` forks for: `plan_children`
    stays the one planner. Raises `RigError` (or `AmpError`) for what the
    player must fix. `warn` hears each warning as it is found, in order;
    `up` prints them, the agent returns them, and both still have the ones
    said before a refusal. `rig_bytes` is `prepare_rig`'s: the rig as it was
    playing, for a restart whose `up` failed. `quantum` is `up --quantum N`,
    one of `QUANTA`; None is `QUANTUM`.
    """
    if quantum is not None and quantum_refusal(quantum):
        raise RigError(f"{quantum_refusal(quantum)}. Nothing was started.")
    if warn is None:
        def warn(message: str) -> None:
            print(f"warning: {message}", file=sys.stderr)

    root = checkout_root()
    existing = read_state()
    verdict = liveness(existing, pid_alive, pgid_alive)
    if verdict == "running":
        raise RigError(
            f"a rig is already running: {describe_rig(existing)['message']}.\n"
            "Run 'sushi-rig down' first — starting a second rig on top of a "
            "running one is what takes the live session down."
        )
    if verdict == "orphaned":
        raise RigError(
            f"a previous rig's supervisor ({existing.get('supervisor_pid')}) is "
            f"gone but its process group still has members: what a crash left "
            "behind. Starting over would put a second rig on top of them.\n"
            "Run 'sushi-rig down' to stop them, then start again."
        )
    if verdict == "invalid":
        raise RigError(
            f"{state_path()} does not describe a rig this tool started (its "
            "ids are missing, nonsensical, or the group is not the "
            "supervisor's own), so it will not be trusted either way.\n"
            "Inspect it; if it is garbage, delete it, or run "
            "'sushi-rig down --force' if its pgid really is a rig's."
        )
    if verdict == "gone":
        # Named a supervisor and group that no longer exist: a crash, or a
        # reboot on a system without XDG_RUNTIME_DIR. Not a reason to refuse
        # forever.
        clear_state()

    # The state file only knows about rigs this supervisor started. A Sushi
    # left over from a crashed supervisor — or one started by hand — is
    # invisible to it, and starting on top of that is exactly the collision the
    # guard above exists to prevent. The port is the evidence that survives
    # whoever started it.
    #
    # Caught by this happening during testing: a leftover Sushi already held
    # 51051, the new rig's own Sushi exited on the clash, and the readiness
    # check passed against the *other* instance.
    if port_is_open(GRPC_HOST, GRPC_PORT):
        raise RigError(
            f"something is already listening on {GRPC_HOST}:{GRPC_PORT} — "
            "a Sushi is running that this supervisor did not start.\n"
            "Find it with:  ps -eo pid,pgid,args | grep sushi.bin\n"
            "and stop its process group, or run 'sushi-rig down' if a state "
            "file exists."
        )

    if setlist is not None:
        from .setlist import plain_name

        # Never followed: a name that is not one would be refused by every
        # switch's `up` after it (#224). The CLI and the agent check that the
        # file is there for an `up` asked for; a restart carries what was.
        if not plain_name(setlist):
            raise RigError(f"--setlist {setlist!r} is not a setlist's name: a file name of config/setlists/, "
                           "without .yaml, with no '/', no '..' and no leading dot")

    # After the running-rig and port guards, so a refusal compiles nothing.
    # Every run is a rig of channels, `config/rigs/<name>.yaml`, since the v1
    # configs were retired (#218).
    prepared_rig = prepare_rig(config_name, root, runtime_dir(),
                               machine_file=Path(machine) if machine else None, muted=muted,
                               **({"rig_bytes": rig_bytes} if rig_bytes is not None else {}))
    config = prepared_rig["config"]
    rig_patchbay = prepared_rig["patchbay"]
    rig_source = prepared_rig["source"]
    rig_machine = prepared_rig["machine"]
    for warning in prepared_rig["warnings"]:
        warn(warning)

    # Before anything is started, and before the amp is prepared: a chain
    # whose plugins are not all in plugins/ is one Sushi cannot build.
    check_plugins(config, root, config_name, amp=amp, warn=warn, amp_model=amp_model)

    # The amp is described in the config's `_amp` section, which Sushi ignores.
    # The Carla project is generated from it rather than kept as a file, because
    # the model changes with the config — that is the whole point of carrying it
    # in there. A config with no `_amp`, or `--no-amp`, simply starts no amp.
    prepared = {}
    if amp:
        from .amp import prepare as prepare_amp

        prepared = prepare_amp(config, root, runtime_dir(), amp_model, base=rig_patchbay,
                               machine_file=rig_machine,
                               **({"channel_models": channel_amp_models} if channel_amp_models else {}))
        # An amp asked for and left unwired (`amp.unwired_amp`): said with the
        # start's other warnings, so `up` prints it and the agent returns it.
        for warning in prepared.get("warnings") or []:
            warn(warning)
    amp_project = prepared.get("project")
    channel_amps = tuple(prepared.get("amps") or ())
    amp_patch = prepared.get("patchbay") or rig_patchbay
    amp_values = prepared.get("values", {})
    amp_model_stored = prepared.get("model")

    children_plan = plan_children(
        root, config, amp_project=amp_project, channel_amps=channel_amps, patchbay=amp_patch,
        recorder_socket=recorder_socket(), quantum=QUANTUM if quantum is None else quantum,
        sleep_lock=True, power_hold=True,
    )

    return Launch(
        root=root, config_name=config_name, config=config, children=children_plan,
        amp_model=amp_model_stored, amp_values=amp_values,
        amp_requested=amp, amp_model_requested=amp_model,
        rig_source=rig_source, machine_file=rig_machine, visualiser_tap_requested=visualiser_tap,
        muted=muted, setlist=setlist, song=song if setlist else 0,
        quantum=QUANTUM if quantum is None else quantum, quantum_requested=quantum,
        channel_amps=tuple(_launch_amp(a) for a in channel_amps),
        # Only those a channel amp of this run plays: one whose channel has
        # no amp of its own now is dropped, as `prepare` warned.
        channel_amp_models_requested={c: m for c, m in (channel_amp_models or {}).items()
                                      if any(a.get("channel") == c for a in channel_amps)},
    )


def _is_amp_child(name: Any) -> bool:
    from .amp import is_amp_child

    return is_amp_child(name)


def _launch_amp(prepared: dict[str, Any]) -> dict[str, Any]:
    """A channel amp as a Launch keeps it (#128): what the start needs to
    restore its knobs and check it is the Carla it asked for. Pure."""
    keep = ("channel", "child", "engine", "client", "osc_port", "model", "values")
    return {key: prepared[key] for key in keep if key in prepared}


def up(
    config_name: str = DEFAULT_CONFIG_NAME,
    *,
    amp: bool = True,
    amp_model: str | None = None,
    machine: str | None = None,
    visualiser_tap: bool = True,
    muted: bool = False,
    setlist: str | None = None,
    song: int = 0,
    rig_bytes: bytes | None = None,
    warn: Callable[[str], None] | None = None,
    quantum: int | None = None,
    channel_amp_models: dict[str, str] | None = None,
) -> int:
    """Start the rig and return to the prompt.

    Forks a supervisor (see `_supervise`) and blocks on a pipe until it says the
    rig is actually up, so a failed start is reported as a failure rather than a
    cheerful prompt over a dead rig. This is the path taken when no agent is
    running; with one, the CLI asks the agent instead (#29), and the agent
    starts the same `Launch` itself (`supervisor.py`).

    `config_name` names a rig of channels, `config/rigs/<name>.yaml`,
    compiled at start with its own patchbay (`prepare_rig`). It was `--rig`'s
    and opt-in while v1 configs, `config/<name>.json`, ran too; they are
    retired (#218), and a rig of channels is what `up` runs.

    `machine` is the machine file a rig of channels is compiled and wired
    against, this host's (`machine_path`) unless given: `restart` and a
    switch pass the one the run was started against, from the state file.

    `visualiser_tap` False is `--no-visualiser-tap`: the agent never offers
    this rig's output to the page (`vistap`). `up` itself starts no tap
    either way; the agent starts one while the visualiser listens.

    `muted` is `--muted` (#224): the master starts muted, as Mute all left
    it; `restart` and a switch by restart pass it from the state file.
    `setlist` and `song` are `--setlist NAME --song N` (#224): the setlist
    the agent follows, recorded in the state file, which `restart` and a
    switch by restart pass on as they pass Mute all.

    `rig_bytes` compiles the rig from those bytes, not its file: `restart`
    bringing back the rig that was playing when its `up` failed. `warn`, if
    given, also hears each warning printed, as `restart` does for the rig it
    brings back. A start whose group does not stop when it fails raises
    `StuckStart`, saying how to stop that group. The forked supervisor
    writes the state file only once its children are up (`_supervise`), so
    a start that fails leaves none, and the advice is `ps` and `kill` by the
    group (the review of #329 corrected this: it said a state file was
    kept); a state file that does name the group (a failure after it was
    written) is kept, and `down` is the advice.
    """
    def said(message: str) -> None:
        print(f"warning: {message}", file=sys.stderr)
        if warn is not None:
            warn(message)

    launch = prepare_launch(
        config_name, amp=amp, amp_model=amp_model, warn=said,
        machine=machine, visualiser_tap=visualiser_tap, muted=muted,
        **({"quantum": quantum} if quantum is not None else {}),
        **({"setlist": setlist, "song": song} if setlist else {}),
        **({"rig_bytes": rig_bytes} if rig_bytes is not None else {}),
        **({"channel_amp_models": channel_amp_models} if channel_amp_models else {}),
    )
    pid, ready_r = _fork_supervisor(lambda ready_w: _supervise(launch, ready_w=ready_w))
    outcome = ""
    with os.fdopen(ready_r) as pipe:
        for line in pipe:
            line = line.strip()
            if line.startswith("WARN "):
                said(line[5:])
            elif line.startswith("FAIL "):
                outcome = line[5:]
                break
            elif line == "READY":
                outcome = "READY"
                break

    if outcome != "READY":
        # The supervisor gives up on its own; make sure nothing it did manage to
        # start is left behind.
        left = _kill_group_of(pid)
        if left is None:
            clear_state()
            raise RigError(outcome or "the rig failed to start")
        # Its group did not stop, and nothing is started beside it (review of
        # PR #324). Which advice depends on the state file: `_supervise`
        # writes it only once the children are up, so after a FAIL there is
        # normally none, and `down` cannot see the group (review of #329).
        recorded = read_state()
        if not (recorded and recorded.get("pgid") == left):
            clear_state()
        raise StuckStart(
            f"{outcome or 'the rig failed to start'}\n"
            f"What it had started did NOT all stop: process group {left} still has members"
            + (", and the state file names it: sushi-rig down tries again" if recorded and recorded.get("pgid") == left
               else f", and no state file names it, so sushi-rig down cannot stop it. Look at them with: "
                    f"ps -o pid,stat,args -g {left}; stop them with: kill -KILL -- -{left}"))

    state = read_state() or {}
    print(up_summary(config_name, state), end="")
    _link_pedals_once(state)
    return 0


def _link_pedals_once(state: dict[str, Any]) -> None:
    """With no agent, link the rig's own pedal to Sushi's MIDI input once
    (#210, `midi_listener.link_once`), so that what Sushi maps (sweeps,
    volumes) is heard. A blend is the agent's (#267), as a mute and a
    bypass are, and plays only with the agent. This is `up` with no agent
    to ask, or `--direct`: through the agent, its listener links the
    pedals itself and keeps them linked across a hot-plug. Said, never a
    failure."""
    if not state.get("rig") or not state.get("config"):
        return
    from . import midi_listener
    from .paths import checkout_root

    described = {"running": True, "config_name": state.get("config_name"), "config": state["config"],
                 "rig": state["rig"], **({"machine": state["machine"]} if state.get("machine") else {})}
    for line in midi_listener.link_once(described, checkout_root()):
        print(f"  pedals     {line}")


class StuckStart(RigError):
    """A start that failed and whose group did not stop when told to: a
    restart brings nothing back beside it (`restart`)."""


def _kill_group_of(pid: int) -> int | None:
    """Best-effort teardown of a supervisor's group, used on a failed start.
    The group if it is still there afterwards, None if it is gone (or was
    never ours to stop).

    `pid` is our own child, and is reaped as the group is polled. A supervisor
    that has already given up (it reports FAIL and exits) is a zombie until
    someone waits for it, and a zombie still counts as a member of its group, so
    without that the escalation ran its whole eight seconds against a process
    that was already dead -- the error message arrived that much late.
    """
    def reap() -> None:
        try:
            os.waitpid(pid, os.WNOHANG)
        except ChildProcessError:
            pass
        if reaper:
            # Under pid 1 or a subreaper, the supervisor's orphans in its
            # group are ours as well, and zombies until waited for (L2).
            reap_group(pgid)

    reaper = is_reaper()
    try:
        pgid = os.getpgid(pid)
    except ProcessLookupError:
        return None
    if pgid == os.getpgrp():
        # The supervisor died before its `setsid`, so it is still in *our*
        # group, and signalling that would kill the command reporting the
        # failure. Nothing was started yet if it never got that far.
        return None
    try:
        gone = stop_group(pgid, poll=reap)
    except PermissionError:
        # Already a failure path: whether the group is left is what is said.
        gone = False
    return None if gone or not pgid_alive(pgid) else pgid


def down(
    force: bool = False, *, out: Any = None, err: Any = None,
    state: dict[str, Any] | None = None, hung: bool = False,
    poll: Callable[[], object] | None = None,
) -> int:
    """Stop the rig, then verify it is actually stopped.

    Signals the recorded process group, never a command-line pattern. That is
    the whole point: `sushi.bin`, Carla and the recorder are all reachable as
    group members regardless of what they are called, which is precisely what the old `pkill`/`killall` shutdown missed.

    The state file is trusted as identity, so it is checked before anything is
    signalled (see `liveness`). `force` skips the polite signals, and on a file
    that fails that check it is also the user's say-so to signal the recorded
    group anyway.

    `out` and `err` are where it speaks, the process's own streams unless
    given: the agent runs this in a worker thread (#29), and swapping
    `sys.stdout` there would capture every other thread's output too.

    `hung` is the agent's word that Sushi is not answering (its calls to it
    have timed out): the polite signal gets half a second, then SIGKILL
    (`HUNG_STEPS`, the rig review of 4 Dec, B5). `stop_group` does much the
    same by itself for a member it sees stopped: SIGCONT first, then SIGKILL
    if it stays stopped (`procs.frozen_members`).

    `state` is the rig to stop when the caller knows it better than the file:
    the agent's record of a rig it holds, whose state file is gone or was
    never written (a start that failed and left processes). The state file is
    cleared only when it names the group that was stopped, so stopping one
    rig never erases the record of another.

    `poll` is `stop_group`'s, called on every tick: for a caller some of
    whose children are in the group, which are zombies, and members of it,
    until it waits for them (the agent's, `Supervisor._reap`). With none,
    the caller holds no Popen in the group, and where this process is a
    reaper (pid 1, or a subreaper), whose orphans in it are its children,
    the group is reaped (`reap_group`), with no status of the caller's own
    to lose (#439's review, L2; #452's).
    """
    out = out or sys.stdout
    err = err or sys.stderr
    state = state if state is not None else read_state()
    verdict = liveness(state, pid_alive, pgid_alive)
    if verdict == "absent":
        print("No rig is running.", file=out)
        return 0
    if verdict == "gone":
        print("No rig is running (clearing a stale state file).", file=out)
        _clear_state_of(state.get("pgid"))
        return 0

    pgid = state.get("pgid")
    if verdict == "invalid":
        reason = (
            f"{state_path()} does not describe a rig this tool started "
            f"(supervisor_pid {state.get('supervisor_pid')!r}, pgid {pgid!r})"
        )
        if not force:
            print(
                f"{reason}, so nothing was signalled and the file is kept. "
                "If it is garbage, delete it; if its pgid really is a rig's, "
                "'sushi-rig down --force' will signal that group on your say-so.",
                file=err,
            )
            return 1
        if not is_real_id(pgid) or pgid == os.getpgrp():
            print(
                f"{reason}, and its pgid cannot be signalled even with --force "
                "(it is not a real group id, or it is this command's own). "
                "Delete the file.",
                file=err,
            )
            return 1
        print(f"{reason}; signalling group {pgid} anyway because --force was given.",
              file=err)
    elif verdict == "orphaned":
        print(
            f"Supervisor {state.get('supervisor_pid')} is gone but its process "
            f"group {pgid} still has members: this rig's leftovers after a "
            "crash. Stopping them.",
            file=out,
        )

    steps = (((signal.SIGKILL, 2.0),) if (force or verdict == "invalid")
             else HUNG_STEPS if hung else SHUTDOWN_STEPS)
    print(f"Stopping {state.get('config_name')}...", file=out)
    if poll is None and is_reaper():
        poll = lambda: reap_group(pgid)  # noqa: E731
    try:
        gone = stop_group(pgid, steps, poll=poll)
    except PermissionError:
        # Alive, but not ours to signal: a state file from another user. A
        # message, not a traceback, and the file is kept as evidence.
        print(
            f"Not permitted to signal process group {pgid}, so it was left "
            "alone. It is not owned by this user; the state file is likely "
            "stale or belongs to someone else's rig.",
            file=err,
        )
        return 1
    if not gone:
        print(
            f"Process group {pgid} survived SIGKILL. Something is stuck in an "
            "uninterruptible state — check with: ps -eo pid,pgid,args | "
            f"awk '$2 == {pgid}'",
            file=err,
        )
        return 1

    _clear_state_of(pgid)
    # The visualiser's tap, if one ran, went with the group: its record too.
    from .vistap import clear_record_of_group

    clear_record_of_group(pgid)
    print("Rig offline.", file=out)
    return 0


def _clear_state_of(pgid: Any) -> None:
    """Remove the state file if it describes group `pgid`, and only then."""
    recorded = read_state()
    if recorded is not None and recorded.get("pgid") == pgid:
        clear_state()


# The children an older `up` started beside a run with the Open Stage Control
# panel, before it was retired (#139): the SAVE listener and the panel itself.
# Nothing starts either now; `started_with_panel` is how a run still holding
# them is known.
PANEL_CHILDREN = ("listen", "open-stage-control")


def started_with_panel(state: dict[str, Any]) -> bool:
    """Whether a state file describes a run an older `up` started with the
    retired Open Stage Control panel (#139): it says `"mode": "panel"`, or
    records one of `PANEL_CHILDREN`. A pull does not stop such a run, so its
    listener and panel keep running the old code in the rig's group until
    the rig is stopped, and the listener's SAVE writes the rig's file and its
    faders write to Carla where the agent cannot see. So the agent writes
    nothing for it and switches it only by restart, which stops them and
    starts the rig without (agent `panel_run_refusal`). A state file this
    `up` writes says neither. Pure."""
    children = state.get("children") or {}
    return state.get("mode") == "panel" or any(name in children for name in PANEL_CHILDREN)


def restart_arguments(state: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """What `up` should be called with to bring back the rig `state` describes.

    The record of what to restore is what was *asked for*, not what survived.
    The amp is optional, so one that failed to start is absent
    from `children` -- and reading the children would make that failure silently
    permanent: the first restart would drop the amp for good, with nothing said,
    the exact "looks healthy, has no amp" state principle 8 forbids. So
    `_supervise` records the request, and a rig started with --no-amp still
    comes back without one because it never asked for one.

    The amp's model is restored from `amp_model_requested`: the `--amp-model`
    the caller gave, or None. Not from `amp_model`, which is what ran and so
    includes the config's own choice -- restoring that would pin today's model
    for good and make every restart ignore a later edit to the config. A state
    file from before it was recorded restores no override.

    A state file written before the request was recorded falls back to reading
    the children, which is the best that file can say. Pure, so "restart brings
    back the same rig" is a test rather than a claim.

    A state file an older `up` wrote may say `tuner_requested` and list
    `fmit` among its children: the tuner was removed (#262), so both are
    ignored, and the rig comes back without one either way.
    """
    children = state.get("children") or {}
    amp = state.get("amp_requested")
    tap = state.get("visualiser_tap_requested")
    machine = state.get("machine")
    return state.get("config_name", DEFAULT_CONFIG_NAME), {
        "amp": amp if isinstance(amp, bool) else any(_is_amp_child(name) for name in children),
        # Not read from `children`, as the amp falls back to: a state file
        # from before the tap was recorded is from before there was a tap,
        # so it never declined one, and gets `up`'s default, on.
        "visualiser_tap": tap if isinstance(tap, bool) else True,
        "amp_model": state.get("amp_model_requested") or None,
        # The machine file the run was compiled and wired against, so the
        # restart is the same rig on the same roles. Before 2026-11-06 it was
        # dropped and `up` read this host's file, which a draft checked
        # against the run's (the web UI's rig files) need not match. A state
        # file an older `up` wrote for a v1 config has none: that restart
        # runs the rig of channels of its name, on this host's file.
        "machine": machine if isinstance(machine, str) and machine else None,
        # Mute all (#224): a muted master comes back muted, from its first
        # sample, so a restart never comes back loud. Only when muted, so a
        # restart of an unmuted rig asks for what it always asked for.
        **({"muted": True} if state.get("muted") is True else {}),
        # The playing setlist (#224): a restart keeps following it, at the
        # song it was on. Only while one plays.
        **_setlist_option(state),
        # `up --quantum N`, kept as the amp's override is: only one asked
        # for, so a start that took `QUANTUM` comes back on what `QUANTUM`
        # says then, and that one line goes on deciding.
        **({"quantum": state["quantum_requested"]}
           if quantum_refusal(state.get("quantum_requested")) is None else {}),
        # The models chosen for channels' own amps over the rig file's (#128
        # part 5), kept as the shared amp's override is. Only when there are.
        **({"channel_amp_models": dict(requested)}
           if (requested := _channel_models_requested(state)) else {}),
    }


def _channel_models_requested(state: dict[str, Any]) -> dict[str, str]:
    """`channel_amp_models_requested` as the state file has it, less what is
    not a channel name and a model. Pure."""
    found = state.get("channel_amp_models_requested")
    if not isinstance(found, dict):
        return {}
    return {c: m for c, m in found.items() if isinstance(c, str) and c and isinstance(m, str) and m}


def _setlist_option(state: dict[str, Any]) -> dict[str, Any]:
    from .setlist import playing

    held = playing(state)
    return {"setlist": held[0], "song": held[1]} if held else {}


def restart(amp: bool = False, quantum: int | None = None) -> int:
    """Stop the rig and bring the same one straight back.

    `amp` (`restart --amp`, #246) brings the amp back on a rig started with
    --no-amp, which a plain restart keeps off. `quantum` (`restart --quantum
    N`) brings it back at that quantum, kept by the restarts after it; a
    plain restart keeps one asked for before, or takes `QUANTUM`.

    Recovery is the whole answer to a failure here — the rig is allowed to die
    as long as it returns with what it had — so it should be one command, not
    two plus remembering which config was running. Measured at roughly five
    seconds end to end.

    Takes its arguments from the state file rather than from the caller, which
    is the point: after a crash you may well not remember the config or
    whether the amp was running.

    Refused before `down` for a rig `up` would refuse
    (`restart_plugins_refusal`); and if `up` still fails after `down`, the
    rig whose group was running is brought back as it was (`playing_bytes`,
    with the options it ran with), unless the failed start's group did not
    stop (`StuckStart`), after the failed start's logs are moved aside
    (`keep_failed_logs`), and the failure said with what became of it
    (`brought_back`). The rig review of 4 Dec found a restart that left no
    rig at all.
    """
    from .amp import AmpError

    if quantum is not None and quantum_refusal(quantum):
        raise RigError(f"{quantum_refusal(quantum)}. Nothing was stopped.")
    state = read_state()
    if not state:
        raise RigError(NOTHING_TO_RESTART)

    config_name, options = restart_arguments(state)
    previous = dict(options)
    if amp:
        options["amp"] = True
    if quantum is not None:
        options["quantum"] = quantum
    playing = restart_is_playing(state)
    refusal = restart_plugins_refusal(config_name, options, running=playing,
                                      silent=not_sounding(state) if playing else ())
    if refusal:
        raise RigError(refusal)
    back = playing_bytes(state) if playing else None

    print(restart_heading(config_name))
    outcome = down()
    if outcome != 0:
        raise RigError(NOT_RESTARTED)
    try:
        return up(config_name, **options)
    except StuckStart as exc:
        if back is None:
            raise
        raise RigError(f"{exc}\n{not_brought_back_stuck(config_name)}") from exc
    except (RigError, AmpError) as exc:
        if back is None:
            raise
        logs = log_dir()
        failed = logs_moved(str(exc), logs, keep_failed_logs(logs))
        warnings: list[str] = []
        try:
            up(config_name, **previous, rig_bytes=back, warn=warnings.append)
        except (RigError, AmpError) as again:
            raise RigError(f"{failed}\n{not_brought_back(config_name, again)}") from exc
        silent = not_sounding(read_state() or {})
        raise RigError(f"{failed}\n{brought_back(config_name, silent=silent, warnings=warnings)}") from exc


# `restart`'s words, shared with the agent's (#29), which takes the same steps
# with its own `down` and `up` and must say the same things about them.
NOTHING_TO_RESTART = (
    "no rig is running, so there is nothing to restart.\n"
    "Start one with: sushi-rig up <config>"
)
NOT_RESTARTED = "could not stop the running rig, so it was not restarted"


def brought_back(config_name: str, *, silent: Sequence[str] = (), warnings: Sequence[str] = ()) -> str:
    """What a restart says when its `up` failed and the rig that was playing
    came back as it was: that it plays on only when nothing says otherwise.
    `silent` is what of it is not sounding (`not_sounding`), `warnings`
    what its start warned of, each said after (review of PR #324: an amp
    that died as the rig came back was not said)."""
    came = f"The restart did not take, so {config_name} was brought back as it was before the restart"
    if silent:
        said = f"{came}, but it is NOT playing: {'; '.join(silent)}."
    elif warnings:
        said = f"{came}. Its start warned of what follows, so it may not sound as it did:"
    else:
        return f"{came}: it plays on."
    return said + "".join(f"\n  {w}" for w in warnings)


def not_brought_back(config_name: str, why: Any) -> str:
    return f"Bringing {config_name} back as it was playing failed too: {why}"


def not_brought_back_stuck(config_name: str, *, held: bool = False) -> str:
    """Why a restart whose `up` failed did not bring the rig back: what that
    start had started did not all stop (said before this), and a rig
    started beside it would lose track of it (review of PR #324). How to
    stop it differs (review of #329): the agent still holds that group
    (`held`), so its `down` tries again; the CLI's `up` said above how, by
    `down` only when a state file names the group, else by `kill`."""
    how = ("POST /rig/down, which stops the group the agent still holds" if held
           else "as said above")
    return (f"{config_name} was not brought back, because what the failed start had started did not all "
            f"stop (above): stop that first ({how}), then start {config_name}.")


def restart_heading(config_name: str) -> str:
    return f"Restarting {config_name}..."


def describe_rig(
    state: dict[str, Any] | None = None,
    alive: Callable[[int], bool] | None = None,
    group_alive: Callable[[int], bool] | None = None,
    now: datetime | None = None,
    tap_record: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """What is running, if anything, as data: the one answer `status` prints
    and the agent serves (#29).

    `verdict` is `liveness`'s word (absent, gone, invalid, orphaned, running)
    and `message` says it the way `status` always has. The rest is filled only
    for a running rig. A child's `alive` is None when the recorded pid is not
    one, which is reported rather than raised because this is what you read
    when things are odd. Pure over its arguments so the shape is a test, not a
    claim; `status` and the agent both call it with the real state and probes.

    A child the rig no longer starts (`state.RETIRED_CHILDREN`: the tuner,
    fmit, #262) is left out of `children` even when the state file lists it,
    alive or dead, so nothing that reads this (`status`, /rig, /health, the
    page, `doctor`, `top` through the agent) shows a tuner as broken,
    missing or running. It is still in the recorded process group, so
    `down` stops it with the rest.
    """
    # The module's own probes, looked up now rather than bound at import, so
    # standing them in for a test works the same way it does for `status`.
    alive = alive or pid_alive
    group_alive = group_alive or pgid_alive
    if state is None:
        state = read_state()
    verdict = liveness(state, alive, group_alive)
    described: dict[str, Any] = {"verdict": verdict, "running": verdict == "running"}
    if verdict == "absent":
        described["message"] = "No rig is running."
        return described
    if verdict == "gone":
        described["message"] = (
            "No rig is running (the state file is stale; 'sushi-rig down' clears it)."
        )
        return described
    if verdict == "invalid":
        described["message"] = (
            f"{state_path()} does not describe a rig this tool started, so "
            "its contents are not reported. 'sushi-rig down' says more."
        )
        return described
    if verdict == "orphaned":
        described["message"] = (
            f"The supervisor ({state.get('supervisor_pid')}) is gone but its "
            f"process group {state.get('pgid')} still has members: what a "
            "crash left behind. 'sushi-rig down' stops them."
        )
        return described

    try:
        started = datetime.fromisoformat(state["started_at"])
        uptime = ((now or datetime.now(timezone.utc)) - started).total_seconds()
    except (KeyError, TypeError, ValueError):
        uptime = None
    children = state.get("children")
    described.update({
        "config_name": state.get("config_name"),
        "config": state.get("config"),
        "pgid": state["pgid"],
        "started_at": state.get("started_at"),
        "uptime_seconds": uptime,
        "children": {
            str(name): {
                "pid": pid,
                "alive": alive(pid) if is_real_id(pid) else None,
            }
            for name, pid in (children.items() if isinstance(children, dict) else ())
            if str(name) not in RETIRED_CHILDREN
        },
        "amp_model": state.get("amp_model") or None,
        "rig": state.get("rig") if isinstance(state.get("rig"), str) else None,
        "log_dir": state.get("log_dir"),
        # A run an older `up` started with the retired panel, which the agent
        # writes nothing for until it is restarted (`started_with_panel`).
        "panel": started_with_panel(state),
    })
    if isinstance(state.get("machine"), str):
        # Which machine file a rig run was compiled against; a v1 run has none.
        described["machine"] = state["machine"]
    if state.get("muted") is True:
        # Mute all (#224): the master out to the monitors is muted, and the
        # takes still record every channel.
        described["muted"] = True
    if quantum_refusal(state.get("quantum")) is None:
        # The quantum the run asked PipeWire for; a state file from before it
        # was recorded asked for 256 (the default until 8 Dec 2026), which
        # this does not guess.
        described["quantum"] = state["quantum"]
    from .setlist import playing, record

    held = playing(state)
    if held is not None:
        # The setlist the agent follows (#224): its name and the current
        # song's index; /health adds what its file says of it.
        described["setlist"] = record(*held)
    # The visualiser's tap (#195), by the record beside the state file
    # (`vistap.write_record`), when it is of this rig's group: the agent's
    # while it runs one, or one an agent that died left running.
    from . import vistap

    record = tap_record if tap_record is not None else vistap.read_record()
    if isinstance(record, dict) and record.get("pgid") == state.get("pgid") and is_real_id(record.get("pid")):
        described["visualiser_tap"] = {"pid": record["pid"], "alive": vistap.recorded_alive(record),
                                       "owner_alive": vistap.owner_alive(record)}
    age = format_uptime(uptime) if uptime is not None else "unknown"
    described["message"] = f"{described['config_name']}, up {age}"
    return described


def status_lines(described: dict[str, Any]) -> list[str]:
    """What `status` prints for a `describe_rig` answer, line by line. Pure,
    so the CLI prints the same thing whether it read the state file itself or
    asked the agent (#29). A retired child (`state.RETIRED_CHILDREN`) is not
    printed even when the answer lists one, as an agent from before #262
    could."""
    lines = [described["message"]]
    if not described["running"]:
        return lines
    lines.append(f"  config     {described['config']}")
    if described.get("rig"):
        lines.append(f"  rig        {described['rig']}")
    if described.get("machine"):
        lines.append(f"  machine    {described['machine']}")
    lines.append(f"  group      {described['pgid']}")
    if described.get("quantum"):
        lines.append(f"  quantum    {described['quantum']} samples at {RATE} Hz (asked of PipeWire)")
    for name, child in described["children"].items():
        if isinstance(name, str) and name in RETIRED_CHILDREN:
            continue
        if child["alive"] is None:
            # Read from a file, so not trusted to be a pid at all; said, not
            # raised, because `status` is what you run when things are odd.
            lines.append(f"  {name:10} pid {child['pid']!r} (INVALID)")
            continue
        lines.append(f"  {name:10} pid {child['pid']} {'' if child['alive'] else '(DEAD)'}")
    tap = described.get("visualiser_tap")
    if isinstance(tap, dict):
        # The agent's, while a page's visualiser listens; one with no agent
        # running is left over, still in Sushi's cycle.
        lines.append(f"  vistap     pid {tap.get('pid')} {'' if tap.get('alive') else '(DEAD)'}".rstrip()
                     + ("  (the visualiser's tap on the rig's output)" if tap.get("alive") else ""))
    if described.get("amp_model"):
        lines.append(f"  amp model  {described['amp_model']}")
    if described.get("muted"):
        lines.append("  master     MUTED (Mute all): the monitors hear nothing; takes still record")
    held = described.get("setlist")
    if isinstance(held, dict):
        song = held.get("song")
        at = f", at song {song + 1}" if isinstance(song, int) else ""
        lines.append(f"  setlist    {held.get('name')}{at}: C steps through its songs")
    lines.append(f"  logs       {described['log_dir']}")
    return lines


def status() -> int:
    """What is running, if anything."""
    for line in status_lines(describe_rig()):
        print(line)
    return 0
