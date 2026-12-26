"""Does this config actually do what it says?

Three questions, cheapest first:

1. **Does it load?** `sushi --dump-plugins` over it. Catches a missing plugin, a
   bad URI, a malformed file.
2. **Do the names exist?** Every parameter in `initial_state` is one its
   processor actually has.
3. **Does it apply?** Start Sushi, read back what the rig is doing, and compare
   it to what the file claims.

The third is the one that earns this module. Twice a config has loaded
perfectly, named only things that exist, and quietly not done what it said — a
track's `bypassed` cascading over every plugin on it, and a `program` index
applied over the `parameters` written beside it. Both presented as "saving is
broken" and were load-time bugs. Both were invisible because everything *else*
in the file applied correctly.

Checks 1 and 2 would have caught neither. Comparing the running rig against the
file catches both, and named the exact parameters in seconds.

None of this needs audio hardware. Sushi's `--dummy` frontend runs with no
audio device at all, still serves gRPC, and still applies `initial_state` —
which is what makes this runnable over every config in the repo, on any machine.
"""

from __future__ import annotations

import json
import os
import signal
import socket
import subprocess
import sys
import time
from dataclasses import dataclass
from difflib import get_close_matches
from pathlib import Path
from typing import Any

from .dump import collect_parameter_names, dump_plugins
from .paths import checkout_root
from .procs import is_reaper, port_is_open, reap_group, stop_group, stop_signals_preexec

def sushi_env(root: Path, base: dict[str, str] | None = None) -> dict[str, str]:
    """The environment every Sushi this module starts runs in.

    LV2_PATH is plugins/ alone, as the rig runs. A wider path would hide exactly
    the portability break the rig cares about; an inherited one makes the result
    depend on whoever's shell ran the check. Both of verify's launches -- the
    plugin dump and the headless rig -- take it from here, because the dump once
    inherited the caller's LV2_PATH while the rig set its own: fine on a machine
    whose shell exports it, "Failed to load tracks" on a clean one.
    """
    env = dict(os.environ if base is None else base)
    env["LV2_PATH"] = str(root / "plugins")
    return env


# Values are rounded to 6dp on write and Sushi quantises, so an exact comparison
# would report differences that are not differences.
TOLERANCE = 0.005

# How long to wait for the headless instance to answer, and to die afterwards.
START_TIMEOUT = 15.0
STOP_TIMEOUT = 5.0


@dataclass(frozen=True)
class Problem:
    """One difference between a config and reality."""

    processor: str
    detail: str

    def __str__(self) -> str:
        return f"{self.processor}: {self.detail}"


# --- the pure part ----------------------------------------------------------


# Mute all's switch (#224): the master track's own mute, which the agent
# keeps in the state file (`muted`) apart from any rig (rigfile.MASTER_MUTE;
# rigfile imports this module, so it is named here).
MUTE_ALL = ("master", "mute")


def mute_problem(muted: bool, value: Any) -> Problem | None:
    """Mute all as the state file has it (`muted`) against the master's mute
    Sushi reports (`value`, normalised; None where it could not be read), or
    None where they agree: a `up --muted` whose mute did not apply, or a mute
    set beside the agent, is said rather than ignored."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return Problem(MUTE_ALL[0], f"Mute all: the state file says {'muted' if muted else 'unmuted'}, and the "
                       "master's mute could not be read to check it")
    if (value >= 0.5) == muted:
        return None
    return Problem(MUTE_ALL[0], f"Mute all: the state file says {'muted' if muted else 'unmuted'}, but Sushi's "
                   f"master is {'muted' if value >= 0.5 else 'not muted'}")


def diff_state(config: dict[str, Any], live: dict[str, Any], muted: bool | None = None) -> list[Problem]:
    """Every way the running rig differs from the config that describes it.

    `live` is exactly what `live.capture()` returns, so this is pure dictionary
    comparison — which is the point. The decision is testable without Sushi,
    and both bugs that prompted this module are unit tests.

    Reports every difference rather than the first, following `RigSpec.validate`:
    at rig scale you want the whole list, not one fix cycle per problem.

    `muted` (Mute all, #224), when given, is the state file's word on the
    master's mute, which is then compared with that (`mute_problem`) and not
    with the config's: a running rig muted or unmuted since it started.
    Without it the master's mute is the config's, compared like any other
    parameter, so a config started muted (`up --muted`) whose mute did not
    apply is found.
    """
    problems: list[Problem] = []
    tracks = {t.get("name") for t in config.get("tracks", [])}
    processors = live.get("processors") or {}

    for entry in config.get("initial_state", []):
        name = entry.get("processor")
        actual = processors.get(name)
        if actual is None:
            problems.append(Problem(name, "in the config, but not in the running rig"))
            continue

        for param, expected in (entry.get("parameters") or {}).items():
            if muted is not None and (name, param) == MUTE_ALL:
                continue
            got = (actual.get("parameters") or {}).get(param)
            if got is None:
                problems.append(Problem(name, f"{param} is not a parameter of this processor"))
            elif abs(got - expected) > TOLERANCE:
                problems.append(Problem(
                    name, f"{param} did not apply — config {expected:.4f}, rig {got:.4f}"
                ))

        # A property that did not apply is as wrong as a parameter, and one
        # kind matters more than any parameter: a send's destination_name,
        # without which a channel is silent in the monitors while its stem
        # looks healthy. A rig that could not be asked is said to be
        # unchecked, never passed over.
        wanted = entry.get("properties") or {}
        if wanted and "properties" not in actual:
            problems.append(Problem(
                name, f"properties ({', '.join(sorted(wanted))}) could not be read from "
                "the running rig, so whether they applied is unchecked"
            ))
        else:
            have = actual.get("properties") or {}
            for prop, expected in wanted.items():
                if prop not in have:
                    problems.append(Problem(name, f"{prop} is not a property of this processor"))
                    continue
                got = have[prop]
                if got is None:
                    problems.append(Problem(
                        name, f"{prop} is a property of this processor but its value could "
                        "not be read, so whether it applied is unchecked"
                    ))
                elif str(got) != str(expected):
                    problems.append(Problem(
                        name, f"{prop} did not apply — config {expected!r}, rig {got!r}"
                    ))

        # Tracks report no bypass state at all, so comparing one produces a
        # difference that is not a difference. Found by running this: a track
        # entry saying `false` came back as `None`.
        if name not in tracks and entry.get("bypassed") is not None:
            if actual.get("bypassed") != entry["bypassed"]:
                problems.append(Problem(
                    name,
                    f"bypass did not apply — config {entry['bypassed']}, "
                    f"rig {actual.get('bypassed')}",
                ))

    if muted is not None:
        master = processors.get(MUTE_ALL[0])
        said = mute_problem(muted, ((master or {}).get("parameters") or {}).get(MUTE_ALL[1]))
        if said is not None:
            problems.append(said)

    for track in config.get("tracks", []):
        expected_chain = [p.get("name") for p in track.get("plugins", [])]
        actual_chain = (live.get("tracks") or {}).get(track.get("name"))
        if actual_chain is None:
            problems.append(Problem(track.get("name"), "track is missing from the running rig"))
        elif actual_chain != expected_chain:
            problems.append(Problem(
                track.get("name"),
                f"chain order differs — config {expected_chain}, rig {actual_chain}",
            ))

    return problems


# The properties Sushi's internal plugins accept, from Sushi 1.3.0's source
# (src/plugins/send_plugin.cpp registers `destination_name`; return_plugin.cpp
# registers no property): a send has its destination's name, a return has
# none. Tied to that version: a Sushi that adds one is refused here until the
# table says so, which is the honest failure, since `--quick` runs no Sushi. `--dump-plugins` lists parameters only, never properties, so for an
# LV2 plugin nothing here can say whether a property name is right; the deep
# verify asks the running rig (`diff_state`). For the internal plugins the
# compiler writes, the answer is known in advance, and a mistyped
# `destination_name` is otherwise Sushi's bare exit 7 at load.
SEND_UID = "sushi.testing.send"
RETURN_UID = "sushi.testing.return"
INTERNAL_PROPERTIES: dict[str, frozenset[str]] = {
    SEND_UID: frozenset({"destination_name"}),
    RETURN_UID: frozenset(),
}


def _unknown(kind: str, name: str, available: set[str] | frozenset[str]) -> str:
    """One wording for a parameter or property the processor does not have:
    the near miss when there is one, the list otherwise."""
    near = get_close_matches(name, sorted(available), n=1, cutoff=0.6)
    if near:
        hint = f" — did you mean {near[0]!r}?"
    elif available:
        hint = f" — it has: {', '.join(sorted(available))}"
    else:
        hint = " — it has none"
    return f"no {kind} named {name!r}{hint}"


def limiter_problems(config: dict[str, Any]) -> list[Problem]:
    """A compiled rig of channels whose master does not end with the
    compiler's limiter at its fixed settings (#137), or none. A config is a
    compiled rig when its master track carries the compiler's return; a v1
    config has no master, and is held to nothing here. Pure: that Sushi then
    applies the settings is `diff_state`'s, from the running rig."""
    from .rigfile import LIMITER, LIMITER_SETTINGS, LIMITER_URI, MASTER

    master = next((t for t in config.get("tracks") or []
                   if isinstance(t, dict) and t.get("name") == MASTER), None)
    plugins = [p for p in (master or {}).get("plugins") or [] if isinstance(p, dict)]
    if not any(p.get("uid") == RETURN_UID for p in plugins):
        return []
    last = plugins[-1]
    if last.get("name") != LIMITER or last.get("uri") != LIMITER_URI:
        return [Problem(MASTER, f"does not end with the limiter ({LIMITER}, {LIMITER_URI}): it ends with "
                                f"{last.get('name')!r}. Every compiled rig has one; recompile it")]
    state = next((e for e in config.get("initial_state") or []
                  if isinstance(e, dict) and e.get("processor") == LIMITER), {})
    want = {"processor": LIMITER, **LIMITER_SETTINGS}
    if state != want:
        return [Problem(LIMITER, f"its settings are {state!r}, not the compiler's fixed {LIMITER_SETTINGS!r}")]
    return []


def tuner_problems(config: dict[str, Any]) -> list[Problem]:
    """A compiled rig of channels with a channel on the guitar's role whose
    tuner (#58) is not the compiler's: its own track, at the top of the
    frontend's inputs and with no output, carrying GxTuner alone at its
    fixed settings; or a tuner in a rig with no guitar channel. None for a
    v1 config (no `_wiring`, which says each track's role). Pure: that Sushi
    applies the settings is `diff_state`'s, from the running rig."""
    from .patchbay import GUITAR_ROLE
    from .rigfile import (
        MAX_FRONTEND_CHANNELS, TUNER, TUNER_SETTINGS, TUNER_TRACK, TUNER_URI, WIRING,
    )

    wiring = config.get(WIRING)
    if not isinstance(wiring, dict):
        return []
    guitar = [name for name, roles in wiring.items()
              if name != TUNER_TRACK and isinstance(roles, dict) and roles.get("source") == GUITAR_ROLE]
    track = next((t for t in config.get("tracks") or []
                  if isinstance(t, dict) and t.get("name") == TUNER_TRACK), None)
    if not guitar:
        return [] if track is None else [Problem(TUNER_TRACK, "the rig has no channel on the guitar's role, so it "
                                                              "has no tuner to have; recompile it")]
    if track is None:
        return [Problem(TUNER_TRACK, f"{', '.join(guitar)} {'plays' if len(guitar) == 1 else 'play'} from "
                                     f"{GUITAR_ROLE!r} and the rig has no tuner track: every compiled rig with a "
                                     "guitar channel has one (#58); recompile it")]
    problems = []
    plugins = [p for p in track.get("plugins") or [] if isinstance(p, dict)]
    if [(p.get("name"), p.get("uri")) for p in plugins] != [(TUNER, TUNER_URI)]:
        problems.append(Problem(TUNER_TRACK, f"carries {[p.get('name') for p in plugins]!r}, not the tuner alone "
                                             f"({TUNER}, {TUNER_URI})"))
    if track.get("outputs"):
        problems.append(Problem(TUNER_TRACK, f"has outputs {track['outputs']!r}: the tuner reaches nothing"))
    channels = [e.get("engine_channel") for e in track.get("inputs") or [] if isinstance(e, dict)]
    width = track.get("channels")
    top = list(range(MAX_FRONTEND_CHANNELS - len(channels), MAX_FRONTEND_CHANNELS))
    if not channels or channels != top or width != len(channels):
        problems.append(Problem(TUNER_TRACK, f"listens on engine channels {channels!r} ({width} wide), not the top "
                                             f"of the frontend: no channel's input may be its"))
    if (wiring.get(TUNER_TRACK) or {}).get("source") != GUITAR_ROLE:
        problems.append(Problem(TUNER_TRACK, f"is not wired to {GUITAR_ROLE!r}, so it would hear nothing"))
    state = next((e for e in config.get("initial_state") or []
                  if isinstance(e, dict) and e.get("processor") == TUNER), {})
    if state != {"processor": TUNER, **TUNER_SETTINGS}:
        problems.append(Problem(TUNER, f"its settings are {state!r}, not the compiler's fixed {TUNER_SETTINGS!r}"))
    return problems


def check_names(config: dict[str, Any], dump: Any) -> list[Problem]:
    """Every parameter named in `initial_state` exists on its processor, and
    every property named on an internal plugin is one it has.

    Reuses `collect_parameter_names`, which already indexes exactly this from
    Sushi's own introspection — the authoritative answer, since Sushi assigns
    parameter names from TTL metadata rather than using the port symbol.

    Suggests a near miss on failure, because the usual mistake is a case
    difference or a symbol-versus-name mix-up rather than an invented name.
    """
    problems: list[Problem] = []
    known = collect_parameter_names(dump)
    tracks = {t.get("name") for t in config.get("tracks", [])}
    plugins = [
        plugin
        for track in config.get("tracks", [])
        for plugin in (track.get("plugins") or [])
        if isinstance(plugin, dict)
    ]
    internal_uids = {
        p.get("name"): p.get("uid") for p in plugins if p.get("uid") in INTERNAL_PROPERTIES
    }
    returns = {p.get("name") for p in plugins if p.get("uid") == RETURN_UID}

    for entry in config.get("initial_state", []):
        name = entry.get("processor")
        # Tracks carry parameters (gain, pan, mute) but are not in the plugin
        # dump, so there is nothing to check them against.
        if name in tracks:
            continue
        available = known.get(name)
        if available is None:
            problems.append(Problem(name, "no such processor in this config"))
            continue
        # The brief's list-of-objects shape is a real past mistake (emit.py
        # says so); it is a problem to report, not a TypeError to crash on.
        shapes = {key: entry.get(key) for key in ("parameters", "properties")}
        for key, value in shapes.items():
            if value is not None and not isinstance(value, dict):
                problems.append(Problem(name, f"{key} must be a mapping, not {type(value).__name__}"))
        parameters = shapes["parameters"] if isinstance(shapes["parameters"], dict) else {}
        properties = shapes["properties"] if isinstance(shapes["properties"], dict) else {}

        for param in parameters:
            if param not in available:
                problems.append(Problem(name, _unknown("parameter", param, available)))
        if name in internal_uids:
            accepted = INTERNAL_PROPERTIES[internal_uids[name]]
            for prop, value in properties.items():
                if prop not in accepted:
                    problems.append(Problem(name, _unknown("property", prop, accepted)))
                elif prop == "destination_name" and value not in returns:
                    # The worst case the deep check cannot see either: the rig
                    # echoes back whatever string was set, and the channel is
                    # silent in the monitors while its stem looks healthy.
                    problems.append(Problem(
                        name, _unknown("return", str(value), returns).replace(
                            "no return named", "destination_name names no return:"
                        ),
                    ))
    return problems


# --- running a config to see what it does -----------------------------------


def free_port() -> int:
    """A port nothing is using, asked of the OS rather than guessed.

    Never the rig's own defaults. A verify run must not collide with a rig
    someone is playing through — during development a hard-coded port meant a
    test silently queried the *running* rig instead of its own instance, and
    reported on the wrong thing entirely.
    """
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def capture_headless(config: Path, sushi_bin: str, root: Path) -> dict[str, Any]:
    """Load `config` in a throwaway Sushi and read back what it is doing.

    `--dummy` is what makes this possible anywhere: no audio device, no JACK, no
    PipeWire, and `initial_state` still applied.

    The instance gets its own process group and is killed in a `finally`. A
    verify that leaves a Sushi behind holds a port and could poison a later
    `sushi-rig up`.

    A `finally` does not run on SIGKILL, so that was tested rather than assumed:
    killing a `verify --all` at three different points always left the child
    dead within a few seconds. The likely reason is this function holding
    Sushi's stdout — when the parent dies the read end closes and Sushi's next
    write fails — but that is an observation about Sushi's behaviour rather than
    a guarantee this code makes.
    """
    from .live import capture

    grpc_port = free_port()
    env = sushi_env(root)

    process = subprocess.Popen(
        [sushi_bin, "-d", "-c", str(config),
         f"--grpc-address=127.0.0.1:{grpc_port}",
         f"--osc-rcv-port={free_port()}"],
        cwd=root, env=env, stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, start_new_session=True,
        preexec_fn=stop_signals_preexec(),  # so its SIGINT is heard (#236)
    )
    try:
        deadline = time.monotonic() + START_TIMEOUT
        while time.monotonic() < deadline:
            if process.poll() is not None:
                raise VerifyError(
                    f"Sushi exited before it could be read:\n{process.stdout.read().strip()}"
                )
            if port_is_open("127.0.0.1", grpc_port):
                break
            time.sleep(0.2)
        else:
            raise VerifyError(f"Sushi never answered on port {grpc_port}")

        return capture(f"127.0.0.1:{grpc_port}")
    finally:
        _stop(process)


def _stop(process: subprocess.Popen) -> None:
    try:
        pgid = os.getpgid(process.pid)
    except ProcessLookupError:
        return
    try:
        # `process.poll` reaps it: it is our own child, and a zombie would
        # otherwise count as a live member of its group. Under pid 1 or a
        # subreaper, Sushi's own orphans in the group are ours too, and are
        # reaped with it, its status kept by its Popen (L2).
        poll = (lambda: reap_group(pgid, (process,))) if is_reaper() else process.poll
        stop_group(
            pgid,
            ((signal.SIGINT, STOP_TIMEOUT / 2), (signal.SIGKILL, STOP_TIMEOUT / 2)),
            poll=poll, interval=0.05,
        )
    except PermissionError:
        pass


class VerifyError(Exception):
    """Verification could not be carried out — distinct from it failing."""


# --- the checks, run together ------------------------------------------------


def _without_state(config: Path) -> Path:
    """The config with `initial_state` removed, written somewhere temporary.

    See `verify` for why. The file is left in place — it lives in the system
    temporary directory and is a few kilobytes.
    """
    import tempfile

    parsed = json.loads(Path(config).read_text())
    parsed.pop("initial_state", None)
    handle = tempfile.NamedTemporaryFile(
        "w", suffix=".json", prefix=f"verify-{Path(config).stem}-", delete=False
    )
    with handle:
        json.dump(parsed, handle)
    return Path(handle.name)


# What a rig file of `config/rigs/` is called: `rig.compile_named_rig` loads
# `<name>.yaml` and nothing else, as `up --rig <name>` does.
RIG_SUFFIX = ".yaml"
YAML_SUFFIXES = (".yaml", ".yml")


def compiled_rig(path: Path, root: Path) -> Path:
    """A rig file of `config/rigs/`, compiled as `sushi-rig up --rig` compiles
    it for this machine (`rig.compile_named_rig`, the one compile `up` and a
    live switch share) and written to a temporary file, or `VerifyError`.

    `verify` checks what Sushi loads, which for a rig of channels is the
    compiled config, never the YAML. Given a rig file it threw a bare
    JSONDecodeError on the rig (2026-11-02); compiling it is chosen over
    refusing because the compiled form is a run's artefact under the runtime
    directory, which nobody should have to find to check a rig. Only
    `config/rigs/` is compiled, because that is where `up --rig <name>` finds
    a rig: a rig file elsewhere is refused with what to pass instead."""
    import tempfile

    from .rig import RigError, compile_named_rig

    rigs = (Path(root) / "config" / "rigs").resolve()
    if path.suffix != RIG_SUFFIX:
        raise VerifyError(
            f"{path} ends in {path.suffix}, and `up --rig` runs only a rig file called "
            f"config/rigs/<name>{RIG_SUFFIX}, so there is no rig of that name to compile: "
            f"rename it to {path.stem}{RIG_SUFFIX}, or pass a config .json"
        )
    if path.resolve().parent != rigs:
        raise VerifyError(
            f"{path} is YAML, and verify checks a compiled Sushi config: pass a rig of "
            f"channels from config/rigs/ (config/rigs/<name>.yaml, which it compiles the way "
            f"`sushi-rig up --rig <name>` does) or a config .json"
        )
    try:
        compiled = compile_named_rig(path.stem, Path(root))
    except RigError as exc:
        raise VerifyError(f"{path.name} could not be compiled for this machine: {exc}") from exc
    handle = tempfile.NamedTemporaryFile(
        "w", suffix=".json", prefix=f"verify-{path.stem}-compiled-", delete=False
    )
    with handle:
        json.dump(compiled, handle)
    print(f"{path.name}: checking the config `up --rig {path.stem}` compiles from it, "
          f"written to {handle.name}", file=sys.stderr)
    return Path(handle.name)


def verify(config: Path, sushi_bin: str = "sushi", quick: bool = False) -> list[Problem]:
    """Run the checks over one config and return everything wrong with it.

    `config` is a Sushi config (.json), or a rig file of `config/rigs/`, which
    is compiled first (`compiled_rig`). A file that is neither is a
    `VerifyError` saying what to pass, not a traceback."""
    root = checkout_root()
    config = Path(config)
    if not config.is_file():
        raise VerifyError(f"no such config: {config}")
    if config.suffix.lower() in YAML_SUFFIXES:
        config = compiled_rig(config, root)

    try:
        parsed = json.loads(config.read_text())
    except (UnicodeDecodeError, ValueError) as exc:
        raise VerifyError(
            f"{config} is not a Sushi config: it is not JSON ({exc}). Pass a config .json, "
            f"or a rig file from config/rigs/, which is compiled first"
        ) from exc
    if not isinstance(parsed, dict):
        raise VerifyError(f"{config} is JSON but not a Sushi config: it is not an object")

    # The plugin dump is taken from the config with `initial_state` removed.
    #
    # Sushi validates parameter names as it loads them and refuses the whole
    # config if one is wrong — exit 7, "Failed to load the initial processor
    # states", with no indication of which parameter or which processor. So
    # dumping the config as written tells us only that *something* is wrong,
    # and that is precisely the failure this check exists to explain.
    #
    # Stripped of its state the config always loads, the dump lists every
    # parameter each processor really has, and the offending name can be named
    # along with a near miss.
    dump = dump_plugins(_without_state(config), sushi_bin, env=sushi_env(root))

    problems = limiter_problems(parsed) + tuner_problems(parsed) + check_names(parsed, dump)
    # A config that names something wrong will not load: Sushi exits 7 and
    # names nothing. Running it anyway would raise out of `capture_headless`
    # and lose the names just found, which is the whole answer.
    if quick or problems:
        return problems

    return problems + diff_state(parsed, capture_headless(config, sushi_bin, root))


def configs_to_check(root: Path) -> list[Path]:
    """Every rig worth verifying: the rigs of channels, `config/rigs/*.yaml`,
    each read as `config_to_check` compiles it. What `verify --all`,
    `plugins` and `doctor` take.

    It was `config/*.json`, the v1 configs, until they were retired (#218).
    `config/retired/` is kept for recovery only and deliberately references
    plugins the rig no longer has, so checking it would report failures that
    are the whole point of retiring it.
    """
    return sorted((root / "config" / "rigs").glob("*.yaml"))


def config_to_check(path: Path) -> dict[str, Any]:
    """The config the rig file at `path` compiles to, as Sushi loads it (the
    copies to stereo, the limiter) but with no MIDI map, which needs a
    machine file's controller: what `nulltest` renders a rig as
    (`render.rig_channels`), so `verify --all` and the plugin checks read a
    rig the same way on any machine, the CI container's included. Raises
    `rigfile.RigFileError` for a rig that does not compile."""
    from .rigfile import compile_rig, emit_compiled, load_rig

    rig = load_rig(Path(path))
    return emit_compiled(rig, *compile_rig(rig))
