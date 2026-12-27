"""The recorder the agent owns (S7): recording from the web UI.

A take records through a JACK client (`capture.CaptureEngine`), which has to
run under `pw-jack` with the rig's `PIPEWIRE_QUANTUM`: the system libjack
finds no server on a PipeWire-only machine (capture.py). The Open Stage
Control panel's OSC listener was that process once; it is retired (#139,
#218). The agent is not under `pw-jack` and must not be: it serves HTTP, holds
the rig's group, and outlives the rig. So recording is a process of its own,
`sushi-rig recorder`, and the agent speaks to it.

## A child of the rig, started with it

The recorder is planned by `rig.plan_children` for a run of a rig of channels
(`up --rig`, which is what the page starts), and started into the rig's
process group with the rest. Chosen
over starting it at the first RECORD and keeping it, because:

- **It is supervised for nothing.** A held child that exits is a crash in
  /health (`agent.supervisor.crashed`) and on stderr, and is not restarted:
  principle 9, the same as Sushi or the amp, with no second path for one
  process started outside a lifecycle step. Started at the first RECORD, it
  would need its own start into the held group mid-run (as only the amp has,
  for a reason the recorder lacks) and its own story for a rig the agent does
  not hold.
- **It stops with the rig.** `down` signals the group, SIGINT first, and the
  recorder finishes a take on SIGINT (`serve`), so a rig stopped from the CLI,
  or by an agent killed mid-take, still leaves a finished take.
- **It costs nothing until a take.** It opens no JACK client until RECORD
  (`CaptureEngine.start`); between takes it is a Python waiting on a socket.

`up --direct` plans it too, since `plan_children` is the one planner, so a
rig of channels started from the CLI records from the page as well.

## A Unix socket in the runtime dir

`paths.recorder_socket()`, beside the state file, mode 0600, one JSON line in
and one out per connection (`ask`, `handle`). Not the child's stdin and
stdout: the rig outlives the agent, and a pipe would tie the recorder to the
agent that started it. A socket at a known path is found by the next agent,
and by one that never held the rig. Whoever can connect can start a take
that writes where the request says (`run.takes_dir`): the socket is the
user's own, in the user's runtime directory, as the state file is, so that is
nothing the user could not do anyway.

## What a request carries, and what is read when

The recorder holds no idea of which rig is running: a live switch (#93) and
a save-as (S4) change that while it runs. Each request names the run's files
(`Run`: the rig file, the compiled config Sushi loaded, the machine file,
the takes folder, the checkout) from the state file as the agent reads it,
and a take is planned at its RECORD by `transport.record_session`: the ports
`transport.rig_stems` gives, its refusals, a `TakeSession`. So a take carries the config as it is live
at RECORD, with the amp as the agent last sent it (`amp`, written by
`amp.write_amp` as SAVE writes it, #117) and the rig file as it is at RECORD
(#110). A status plans from the same files with `transport.plan_for_run` to
say whether a take could be made now, once per change of them (`_available`),
and builds nothing: no session and no engine, which only a start makes. That
JACK-Client loads is checked once, when the process starts (`main`,
`engine_problem`), and a status says so if it does not.

One take at a time; a start and a stop are serialised (`_lock`), and a status
never waits for them: it answers what is being done (`doing`). Each request
is served on a thread of its own, a daemon one that nothing keeps once it
ends (`_Server`), so a status is not held behind a stop draining the writer
and a recorder polled every second for hours keeps no record of each poll.

## Keep that (#225): `arm` and `keep`

With the machine file's `recorder: keep` on, the recorder also holds the last
`keep_seconds` of playing (`keep.KeepBuffer`, through a JACK client of its own),
and `keep` saves it as a take. The agent sends `arm` with the run every few
seconds while a rig runs and the machine file says keep is on (and once more
when it turns off): the buffer is planned from the run's files as a take is
(`plan_for_run`), kept while the rig file, the stems, the rate, the quantum and
the setting stay the same, and made afresh, empty, when any of them changes (a
switch to another rig is one). With `keep: off` nothing is armed: no client, no
ports, no memory. Every status says where the buffer is (`keep`: `off`,
`filling`, `ready` or `error`). While the agent's live mode is on, its `arm`
carries `live`, and nothing is armed whatever the machine file says: a
buffer armed before is let go, client, ports and memory.

A keep is a take of its own: it is refused while one of the same name runs,
and does not stop a running take. A take started while a buffer is armed for
its same plan reads the buffer's client (`keep.SharedEngine`) rather than
opening a second on the same ports. Refusals: `not_armed` (keep is off, or the
buffer could not be armed, with why), `name`, `empty` (nothing held yet),
`space` (less room than the keep plus `MIN_RECORD_S` of the stems it holds).

**NOT VERIFIED: no take has been captured through this path.** The process,
its socket and its sessions are tested with a stand-in engine; the engine
itself has never run against a live PipeWire (capture.py, transport.py).
"""

from __future__ import annotations

import json
import os
import signal
import socket
import socketserver
import sys
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

# One request is a line of JSON well under this; anything longer is refused
# rather than read without end.
REQUEST_LIMIT = 64 * 1024

# How long the agent waits for each answer. A status reads three small files.
# A start opens a JACK client, waits `capture.SETTLE_S` for the quantum on the
# first take, makes and reads back every link (`LINK_RETRY_S`); a stop drains
# the writer to disk. Guesses with room in them: nothing here has run against
# a live PipeWire, and how long a stop takes on the rig is for it to measure.
STATUS_TIMEOUT = 3.0

# How long a status's refusal stands before it is planned again with the
# files unchanged (`Core._available`): the graph changes without them.
REPLAN_S = 5.0
# How long the recorder's `close` waits for a keep still being written
# (#361's re-review): a keep of 120 s and 8 columns wrote in about 0.3 s on
# a dev machine; the rig's card is slower, by a factor not measured. Inside
# the 3 s a `down` gives the process before SIGTERM (`procs.SHUTDOWN_STEPS`),
# so a keep it gives up on is said before the process is killed; a keep
# still writing then is cut off, its take `complete: false`.
KEEP_CLOSE_S = 2.5
START_TIMEOUT = 20.0
STOP_TIMEOUT = 20.0
# A keep (#225) writes up to 120 s of every stem and syncs it, all at once:
# 0.3 s for eight columns on a development machine, not the rig. A guess
# with room in it, as the others are.
KEEP_TIMEOUT = 30.0
# How often the agent sends `arm` while a rig runs and its machine file
# turns keep on; a lifecycle change sends one at once.
KEEP_ARM_S = 2.0

# A Unix socket's path is at most this many bytes on Linux (sun_path, 108,
# less its terminating NUL); a longer one is refused with that said, not cut.
SOCKET_PATH_MAX = 107

OPS = ("status", "start", "stop", "levels", "arm", "keep")

# A stem's sample on disk: `transport.SUBTYPE`, float32 (`signals.WavWriter`).
SAMPLE_BYTES = 4

# The least room a take is started with, in seconds of the stems it records:
# a RECORD with less is refused (`RecorderCore.start`) rather than started to
# stop writing a few seconds in. A floor, not a forecast: a take started with
# a minute free still fills the disk a minute later, and says so
# (`RecorderCore.status`'s `error` and `lost_frames`).
MIN_RECORD_S = 60


def free_bytes(path: Path) -> int | None:
    """Free space where takes go (`doctor.free_bytes`: the nearest folder
    that exists), or None when it cannot be read."""
    from .doctor import free_bytes as measured

    return measured(path)[0]


class RecorderDown(Exception):
    """No recorder answers on the socket: none is running, or it is not
    listening. The message says which, in the socket's own words."""


class RecorderTimeout(Exception):
    """The recorder took longer than it was given to answer."""


class RequestError(ValueError):
    """A request the recorder will not act on, with why."""


# --------------------------------------------------------------------------- #
# The request, pure
# --------------------------------------------------------------------------- #

@dataclass(frozen=True)
class Run:
    """The files of the run a request is about: what `record_session` plans
    from. Every one an absolute path, or None where the run has none (a run
    of a v1 config has no rig file, and `record_session` says so)."""

    root: str | None
    rig: str | None
    config: str | None
    machine: str | None
    takes_dir: str | None

    def key(self) -> tuple:
        """These paths and what is at them now: a plan made from one key is
        good until a file changes or another run is named."""
        stamps = []
        for path in (self.rig, self.config, self.machine):
            try:
                stat = os.stat(path) if path else None
                stamps.append((stat.st_mtime_ns, stat.st_size) if stat else None)
            except OSError:
                stamps.append("missing")
        return (self.root, self.rig, self.config, self.machine, self.takes_dir, tuple(stamps))


def parse_run(raw: Any) -> Run:
    fields = ("root", "rig", "config", "machine", "takes_dir")
    if not isinstance(raw, dict) or not set(raw) <= set(fields):
        raise RequestError(f"run must be a mapping of {', '.join(fields)}, not {raw!r}")
    for name in fields:
        value = raw.get(name)
        if value is not None and not (isinstance(value, str) and value and os.path.isabs(value)):
            raise RequestError(f"run.{name} must be an absolute path or null, not {value!r}")
    return Run(**{name: raw.get(name) for name in fields})


def parse_amp(raw: Any) -> dict[str, Any] | None:
    """The amp a take's config carries: `{"model", "parameters"}`, `model`
    None for a run with no amp (the take carries none), or None for an amp
    whose model is not known (the config keeps the `_amp` it was compiled
    with, rather than a guess, and the agent's answer says so).

    Or, for a rig whose channels have amps of their own (#128 part 5),
    `{"channels": {channel: {"model", "parameters"}}}`: each named channel's
    amp as the agent last sent it, the others kept as compiled."""
    if raw is None:
        return None
    if isinstance(raw, dict) and set(raw) == {"channels"}:
        channels = raw["channels"]
        if not isinstance(channels, dict) or not all(isinstance(c, str) and c for c in channels):
            raise RequestError(f"amp.channels must map channel names to amps, not {channels!r}")
        out = {}
        for channel, amp in channels.items():
            parsed = parse_amp(amp) if isinstance(amp, dict) and "channels" not in amp else None
            if parsed is None or parsed["model"] is None:
                raise RequestError(f'amp.channels.{channel} must be {{"model", "parameters"}} with a model, '
                                   f"not {amp!r}")
            out[channel] = parsed
        return {"channels": out}
    if not isinstance(raw, dict) or not set(raw) <= {"model", "parameters"}:
        raise RequestError(f'amp must be null or {{"model", "parameters"}}, not {raw!r}')
    model, parameters = raw.get("model"), raw.get("parameters") or {}
    if model is not None and not (isinstance(model, str) and model):
        raise RequestError(f"amp.model must be a name or null, not {model!r}")
    if not isinstance(parameters, dict) or not all(
            isinstance(k, str) and isinstance(v, (int, float)) and not isinstance(v, bool)
            for k, v in parameters.items()):
        raise RequestError(f"amp.parameters must map names to numbers, not {parameters!r}")
    return {"model": model, "parameters": {k: float(v) for k, v in parameters.items()}}


def parse_request(line: bytes) -> dict[str, Any]:
    """One request line, checked: `op` and what that op takes, nothing else."""
    try:
        request = json.loads(line)
    except ValueError as exc:
        raise RequestError(f"the request is not JSON: {exc}") from exc
    if not isinstance(request, dict) or request.get("op") not in OPS:
        raise RequestError(f"a request is {{\"op\": one of {', '.join(OPS)}, ...}}, not {request!r}")
    allowed = {"status": {"op", "run"}, "start": {"op", "name", "run", "amp"}, "stop": {"op", "by"},
               "levels": {"op"}, "arm": {"op", "run", "live"}, "keep": {"op", "name", "run", "amp"}}[request["op"]]
    extra = set(request) - allowed
    if extra:
        raise RequestError(f"{request['op']} does not take {', '.join(sorted(extra))}")
    parsed: dict[str, Any] = {"op": request["op"]}
    if "run" in request:
        parsed["run"] = parse_run(request["run"])
    if request["op"] in ("start", "keep", "arm") and "run" not in parsed:
        raise RequestError(f"{request['op']} needs the run's files (run)")
    if request["op"] in ("start", "keep"):
        if not isinstance(request.get("name"), str):
            raise RequestError(f"{request['op']} needs a take name, not {request.get('name')!r}")
        parsed["name"] = request["name"]
        parsed["amp"] = parse_amp(request.get("amp"))
    if request["op"] == "arm" and "live" in request:
        if request["live"] is not True:
            raise RequestError(f"live is sent only as true, for the agent's live mode, not {request['live']!r}")
        parsed["live"] = True
    if request["op"] == "stop":
        by = request.get("by", "request")
        if not isinstance(by, str) or not by:
            raise RequestError(f"by is what stopped the take, a word, not {by!r}")
        parsed["by"] = by
    return parsed


def refusal(code: str, reason: str) -> dict[str, Any]:
    return {"ok": False, "code": code, "reason": reason}


def bytes_per_second(stems, sample_rate: int) -> int:
    """What a take of these stems writes a second: every channel of every
    stem, at the take's rate, in float32 (`SAMPLE_BYTES`). The WAV headers
    are a few dozen bytes a stem, once, and are left out."""
    return sum(int(channels) for _, channels in stems) * int(sample_rate) * SAMPLE_BYTES


def stems_shown(stems) -> list[dict[str, Any]]:
    """A plan's stems as an answer lists them: file, port, channel count."""
    return [{"file": stem.filename, "channel": stem.channel, "tap": stem.tap, "port": stem.port,
             "channels": channels} for stem, channels in stems]


# --------------------------------------------------------------------------- #
# The recorder: one take at a time
# --------------------------------------------------------------------------- #

@dataclass
class _Take:
    name: str
    session: Any
    takes_dir: Path
    started_at: str
    started: float
    stems: list[dict[str, Any]]
    said: str
    rate: int | None = None
    bytes_per_second: int | None = None
    trouble_said: bool = False  # the writer's failure, said once in the recorder's log
    # This start's own, as neither the name (a start may replace a take of
    # the same name) nor `started_at` (to the second) is: the page tells one
    # take's reads of its levels from the next's by it.
    take_id: str = field(default_factory=lambda: uuid.uuid4().hex)


class RecorderCore:
    """What the process does with a request (`handle`), apart from the socket,
    so the agent's tests can run it in their own process and the process's
    tests can stand its engine in.

    `engine(sample_rate, quantum)` makes the capture engine, as
    `transport.record_session` takes it: `capture.CaptureEngine` by default.
    One engine is kept per rate and quantum, so the graph's quantum is read on
    the first take only (`CaptureEngine`'s docstring). `session_for` is `record_session`; `clock` times a take
    (monotonic) and `now` says when it began."""

    def __init__(
        self, *, engine: Callable[[int, int], Any] | None = None,
        session_for: Callable[..., Any] | None = None,
        clock: Callable[[], float] = time.monotonic,
        now: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
        say: Callable[[str], None] | None = None,
        engine_problem: str | None = None,
        keep_engine: Callable[[int, int], Any] | None = None,
    ) -> None:
        from .transport import _capture_engine, record_session

        self._make_engine = engine or _capture_engine
        # What a keep buffer captures through: the capture engine under a
        # client name of its own (`keep.KEEP_CLIENT_NAME`). Made at each arm,
        # never before the machine file turns keep on.
        self._make_keep_engine = keep_engine or _keep_engine
        self._session_for = session_for or record_session
        self.clock = clock
        self.now = now
        self.say = say or (lambda message: print(f"sushi-rig recorder: {message}", file=sys.stderr, flush=True))
        self._engines: dict[tuple[int, int], Any] = {}
        self._engines_lock = threading.Lock()  # one engine per key, however asked
        # Why no capture engine can be made here (JACK-Client missing), found
        # once at the process's start: what a status says without making one.
        self.engine_problem = engine_problem
        self._lock = threading.Lock()  # one start or stop at a time
        self._kept = threading.Condition(self._lock)  # a keep's write ended: `close` waits on it
        self._take: _Take | None = None
        self.doing: str | None = None  # "starting" or "stopping", read by a status
        self._plan: tuple[tuple, dict[str, Any], float] | None = None  # (Run.key, what a status says, when)
        # Keep that: the buffer, what it was armed for (`_keep_identity`),
        # what the last arm said, and the files it was planned from, when.
        self._keep: Any = None
        self._keep_id: tuple | None = None
        self._keep_said: dict[str, Any] = keep_off()
        self._keep_planned: tuple[tuple, float] | None = None
        self._keep_waits = False  # a change put off until the take reading the buffer stops
        # The machine file's keep setting, by what a stat of it read: parsed
        # again only when it changes, not at every arm (#361's review: about
        # 6.6 ms of YAML holding the GIL beside the audio callback, every
        # `KEEP_ARM_S`). `(path, mtime_ns, size) -> (mode, seconds, problem)`.
        self._keep_read: tuple[tuple, tuple[str, int, str | None]] | None = None
        # The keeps being written, by name: a start of one of them is
        # refused while it is, since the keep's write runs outside `_lock`.
        self._keeping: set[str] = set()

    # ------------------------------------------------------------- requests

    def handle(self, request: dict[str, Any]) -> dict[str, Any]:
        """One parsed request's answer. Never raises: the process must
        survive whatever a take does, and say it."""
        try:
            if request["op"] == "status":
                return self.status(request.get("run"))
            if request["op"] == "start":
                return self.start(request["name"], request["run"], request.get("amp"))
            if request["op"] == "levels":
                return self.levels()
            if request["op"] == "arm":
                return self.arm(request["run"], live=request.get("live", False))
            if request["op"] == "keep":
                return self.keep(request["name"], request["run"], request.get("amp"))
            return self.stop(request.get("by", "request"))
        except Exception as exc:  # noqa: BLE001 -- said, the process lives on
            reason = " ".join(f"{type(exc).__name__}: {exc}".split())
            self.say(f"{request.get('op')} failed unexpectedly: {reason}")
            return refusal("failed", f"the recorder failed unexpectedly: {reason}")

    def status(self, run: Run | None = None) -> dict[str, Any]:
        """Recording (`name`, `started_at`, `take_id` (this start's own),
        `elapsed` in seconds, `stems`, and what has gone wrong so far:
        `error`, `lost_frames`), or
        idle with whether a take of `run` could be made now: `idle` with the
        stems it would record, or `unavailable` with why. `doing` while a
        start or stop is under way. Never waits for one."""
        take = self._take
        if take is not None:
            return {"ok": True, "state": "recording", "name": take.name, "started_at": take.started_at,
                    "take_id": take.take_id,
                    "elapsed": round(self.clock() - take.started, 3), "stems": take.stems,
                    "takes_dir": str(take.takes_dir), "said": take.said, "doing": self.doing,
                    "rate": take.rate, "bytes_per_second": take.bytes_per_second,
                    **self._trouble(take), "keep": self.keep_shown()}
        answer: dict[str, Any] = {"ok": True, "state": "idle", "doing": self.doing}
        if run is not None:
            answer.update(self._available(run))
        answer["keep"] = self.keep_shown()
        return answer

    def _trouble(self, take: _Take) -> dict[str, Any]:
        """A running take's `error` (the writer's, None while it writes) and
        `lost_frames` so far (`TakeSession.trouble`): a disk that fills mid-take
        is said while the take runs, not only in its folder once it is stopped.
        Both None when the session cannot say. The error is said once in the
        recorder's log as well."""
        read = getattr(take.session, "trouble", None)
        trouble = read() if read is not None else None
        if not trouble:
            return {"error": None, "lost_frames": None}
        error = trouble.get("error") or None
        if error and not take.trouble_said:
            take.trouble_said = True
            self.say(f"{take.name} stopped writing: {error}; the take keeps running and "
                     "loses what it captures until it is stopped")
        return {"error": error, "lost_frames": trouble.get("lost_frames")}

    def _available(self, run: Run) -> dict[str, Any]:
        """What a status says of `run`: the plan `record_session` would make,
        or its refusal in the same words, from `plan_for_run` alone. Reads
        the run's files and the live graph, once per change of the files;
        makes no session and no engine, so a status costs a stat of three
        files and changes nothing.

        The ports it shows are the ones that read of the graph resolved
        (`transport.jack_port`), so a device that comes back under another
        profile is named as it was until the files change. A take is not: its
        own plan reads the graph again at RECORD. A refusal is planned again
        after `REPLAN_S` even with the files unchanged: the resolver is strict
        (#217), so a port missing from the graph refuses the plan, and the
        graph changes without the files (Sushi registering after the recorder
        starts, a device plugged in)."""
        from .transport import NoEngine, PlanError, plan_for_run

        if self.engine_problem:
            return {"state": "unavailable", "reason": NoEngine(self.engine_problem).message}
        key = run.key()
        planned = self._plan
        stale = (planned is not None and planned[1].get("state") == "unavailable"
                 and self.clock() - planned[2] >= REPLAN_S)
        if planned is None or planned[0] != key or stale:
            try:
                plan = plan_for_run(
                    Path(run.rig) if run.rig else None, Path(run.config) if run.config else None,
                    machine_file=Path(run.machine) if run.machine else None,
                    takes_dir=Path(run.takes_dir) if run.takes_dir else None,
                    root=Path(run.root) if run.root else None)
                said = {"state": "idle", "stems": stems_shown(plan.stems), "takes_dir": str(plan.takes_dir),
                        "rate": plan.sample_rate, "bytes_per_second": bytes_per_second(plan.stems, plan.sample_rate)}
            except PlanError as exc:
                said = {"state": "unavailable",
                        "reason": NoEngine(f"no take can be planned for this run: {exc}").message}
            except Exception as exc:  # noqa: BLE001 -- as record_session says it
                said = {"state": "unavailable", "reason": NoEngine(
                    f"no take can be planned for this run: unexpected error: {exc}").message}
            planned = (key, said, self.clock())
            self._plan = planned  # one assignment: a status racing it sees one plan or the other
        return dict(planned[1])

    def _session(self, run: Run, amp: dict[str, Any] | None):
        """`record_session` for `run`, with the amp `amp` says (see
        `parse_amp`): planned now, from the files as they are now. At the
        quantum this run asked for, which `plan_children` set on this process
        as on Sushi (`rig.quantum_of`); `rig.QUANTUM` only for a recorder
        started without it. The engine refuses a take planned for another."""
        from .rig import quantum_of

        quantum = quantum_of(os.environ.get("PIPEWIRE_QUANTUM"))
        session = self._session_for(
            Path(run.rig) if run.rig else None, Path(run.config) if run.config else None,
            machine_file=Path(run.machine) if run.machine else None,
            takes_dir=Path(run.takes_dir) if run.takes_dir else None,
            root=Path(run.root) if run.root else None,
            amp_model=(amp or {}).get("model"), amp_parameters=dict((amp or {}).get("parameters") or {}),
            **({"channel_amps": amp["channels"]} if amp is not None and "channels" in amp else {}),
            engine=self._engine,
            **({"quantum": quantum} if quantum is not None else {}),
        )
        if amp is None and hasattr(session, "amend_config"):
            # The amp's model is not known: the config keeps the `_amp` it was
            # compiled with rather than losing it to `write_amp(None)`, which
            # would say no amp ran.
            session.amend_config = None
        return session

    def _engine(self, sample_rate: int, quantum: int):
        """The engine for this rate and quantum, made once. Only a start asks
        (under `_lock`), but the dict has its own lock so that stays true of
        whatever asks next."""
        key = (sample_rate, quantum)
        with self._engines_lock:
            if key not in self._engines:
                self._engines[key] = self._make_engine(sample_rate, quantum)
            return self._engines[key]

    def start(self, name: str, run: Run, amp: dict[str, Any] | None) -> dict[str, Any]:
        """Begin take `name` of `run`: planned now (`_session`), then
        `TakeSession.start`. Refused: `recording` (one is running), `name`
        (the name rule), `unavailable` (no take can be planned, with
        `NoEngine`'s reason); `failed` when it was tried and did not start,
        with `TakeSession`'s sentence, the take's own folder saying so."""
        from .take import check_name
        from .transport import NoEngine, TransportError

        with self._lock:
            if self._take is not None:
                return refusal("recording", f"already recording {self._take.name}: stop it first")
            problems = check_name(name)
            if problems:
                return refusal("name", problems[0])
            if name in self._keeping:
                return refusal("name", f"{name} is being kept from the buffer right now: give the take "
                                       "another name")
            session = self._session(run, amp)
            if isinstance(session, NoEngine):
                return refusal("unavailable", session.message)
            from .keep import SharedEngine

            if hasattr(session, "engine") and SharedEngine.fits(self._keep, session.plan):
                # A keep buffer already captures these very ports: the take
                # reads its client rather than opening a second.
                session.engine = SharedEngine(self._keep)
            takes_dir = Path(session.plan.takes_dir)
            short = self._short_of_space(session.plan)
            if short:
                return refusal("space", short)
            replacing = (takes_dir / name).exists()
            self.doing = "starting"
            try:
                said = session.start(name)
            except TransportError as exc:
                self.say(f"record failed: {exc}")
                return refusal("failed", f"record failed: {exc}")
            finally:
                self.doing = None
            plan = session.plan
            self._take = _Take(name, session, takes_dir, self.now().isoformat(timespec="seconds"),
                               self.clock(), stems_shown(plan.stems), said, rate=plan.sample_rate,
                               bytes_per_second=bytes_per_second(plan.stems, plan.sample_rate))
            self.say(said)
            return {**self.status(), "said": said, "replaced": replacing}

    def _short_of_space(self, plan) -> str:
        """Why a take of `plan` is not started for want of room ("" when it
        is): less free where its takes go (`free_bytes`) than `MIN_RECORD_S`
        of what its stems write. Room that cannot be read is not refused: the
        start then fails or not on its own, and says why. Read once, before
        the start: whatever else fills the disk between this and the take's
        writes is not caught here, and is said by the take's own `error`
        when it stops writing (`_trouble`). A take recorded over one of the
        same name moves that one to `_archive/` on the same disk, so its
        room stays used and is not counted as free."""
        rate = bytes_per_second(plan.stems, plan.sample_rate)
        free = free_bytes(Path(plan.takes_dir))
        if free is None or rate <= 0 or free >= MIN_RECORD_S * rate:
            return ""
        return (f"only {free // rate} s of takes fit in {plan.takes_dir} ({free} bytes free, "
                f"{rate} bytes a second): a take needs room for at least {MIN_RECORD_S} s; "
                "free some space there first")

    def levels(self) -> dict[str, Any]:
        """The running take's levels (`TakeSession.levels`): each stem's
        peak per channel in dBFS since the last read, measured in the
        writer thread only while asked (`recorder.Meter`), with the take's
        `name` and `take_id`, as `status` says them. Idle when no take
        runs; never waits for a start or stop. Refused (`no_levels`) by a
        session that measures none."""
        take = self._take
        if take is None:
            return {"ok": True, "state": "idle"}
        from .transport import TransportError

        read = getattr(take.session, "levels", None)
        if read is None:
            return refusal("no_levels", "this take's recorder measures no levels")
        try:
            levels = read()
        except TransportError:  # stopped between the look and the read
            return {"ok": True, "state": "idle"}
        return {"ok": True, "state": "recording", "name": take.name, "take_id": take.take_id,
                "elapsed": round(self.clock() - take.started, 3), **levels}

    def stop(self, by: str = "request") -> dict[str, Any]:
        """Finish the running take, and say how it came out: `seconds`, and
        `take check`'s `problems` (empty when whole), read back from the
        folder. Idle afterwards whatever happened: a session that raised on
        stop has stopped as far as it can. Refused
        (`not_recording`) when no take runs."""
        from .take import take_summary
        from .transport import TransportError

        with self._lock:
            take = self._take
            if take is None:
                return refusal("not_recording", "not recording")
            self._take = None
            self.doing = "stopping"
            error = None
            try:
                said = take.session.stop()
            except TransportError as exc:
                said, error = f"stop failed for {take.name}: {exc}", str(exc)
            except Exception as exc:  # noqa: BLE001 -- the take is over either way
                said = error = f"stop failed for {take.name}: unexpected error: {type(exc).__name__}: {exc}"
            finally:
                self.doing = None
            self.say(f"{said} (stopped by {by})")
            folder = take.takes_dir / take.name
            # The take has stopped whatever reading it back does: a summary
            # that fails is said beside the stop, never in place of it, so the
            # agent logs the stop and does not report a take still running.
            try:
                summary = take_summary(folder)
            except Exception as exc:  # noqa: BLE001 -- said in the answer
                reason = " ".join(f"{type(exc).__name__}: {exc}".split())
                self.say(f"{take.name} stopped, but could not be read back: {reason}")
                summary = {"folder": str(folder), "seconds": None, "complete": None,
                           "problems": [f"the take stopped, but could not be read back to check it: {reason}; "
                                        f"`sushi-rig take check {folder}` says more"],
                           "error": reason}
            answer = {
                "ok": error is None and "error" not in summary, "stopped": True, "state": "idle",
                "name": take.name, "folder": summary["folder"],
                "started_at": take.started_at, "take_id": take.take_id, "seconds": summary["seconds"],
                "complete": summary["complete"], "problems": summary["problems"],
                "stems": take.stems, "said": said, "by": by,
            }
            if error is not None:
                answer.update(code="failed", reason=said)
            elif "error" in summary:
                answer.update(code="failed", summary_error=summary["error"],
                              reason=f"{take.name} stopped, but could not be read back: {summary['error']}")
            return answer

    def close(self) -> dict[str, Any] | None:
        """At the process's end: finish a running take, so a `down` (SIGINT)
        ends a take rather than abandoning it, then close a keep buffer.
        None when no take was running."""
        finished = self.stop("the recorder stopping") if self._take is not None else None
        with self._lock:
            # A keep still writing is waited for, `KEEP_CLOSE_S` at most
            # (#361's re-review): the process ending under it left its take
            # unfinished, `complete: false`.
            if not self._kept.wait_for(lambda: not self._keeping, timeout=KEEP_CLOSE_S):
                self.say(f"stopping with {', '.join(sorted(self._keeping))} still being kept after "
                         f"{KEEP_CLOSE_S:g} s: left unfinished")
            self._disarm()
        return finished

    # ------------------------------------------------------------ Keep that

    def keep_shown(self) -> dict[str, Any]:
        """`keep` in every status: the last arm's answer, with what the
        buffer holds now while it is armed."""
        buffer = self._keep
        said = dict(self._keep_said)
        if buffer is not None:
            said.update(buffer.status())
        keeping = sorted(self._keeping)
        if keeping:
            said["saving"] = keeping  # a keep's write, apart from a take's `doing`
        return said

    def _keep_setting(self, run: Run) -> tuple[str, int, str | None, Path]:
        """`(mode, seconds, problem, machine file)` from the machine file the
        run names (this host's by default): parsed when a stat of it differs
        from the last one parsed, and otherwise as it was then."""
        from .machine import KEEP_SECONDS, MachineError, MachineSpec, machine_path
        from .paths import checkout_root

        path = Path(run.machine) if run.machine else machine_path(Path(run.root) if run.root else checkout_root())
        try:
            stat = os.stat(path)
            seen: tuple | None = (str(path), stat.st_mtime_ns, stat.st_size)
        except OSError:
            seen = None  # read, so the problem is MachineSpec's to say, and not kept
        if seen is not None and self._keep_read is not None and self._keep_read[0] == seen:
            return (*self._keep_read[1], path)
        try:
            spec = MachineSpec.load(path)
        except MachineError as exc:
            setting: tuple[str, int, str | None] = (
                "off", KEEP_SECONDS, f"the machine file says whether to keep, and {exc}")
        else:
            problems = spec.recorder_problems()
            if problems:
                setting = "off", KEEP_SECONDS, f"{path.name}: {'; '.join(problems)}"
            else:
                mode, seconds = spec.keep_setting()
                setting = mode, seconds, None
        if seen is not None:
            self._keep_read = (seen, setting)
        return (*setting, path)

    def _keep_identity(self, plan, mode: str, seconds: int) -> tuple:
        """What a buffer is armed for: one with the same of all of these
        holds audio a keep of the run may save; any change, a switch to
        another rig among them, starts it again, empty."""
        return (str(plan.rig_path), tuple(plan.stems), plan.sample_rate, plan.quantum, mode, seconds)

    def _disarm(self) -> None:
        buffer, self._keep, self._keep_id = self._keep, None, None
        if buffer is not None:
            buffer.stop()

    def _sharing(self) -> bool:
        """Whether the running take reads the keep buffer's client."""
        from .keep import SharedEngine

        take = self._take
        return take is not None and isinstance(getattr(take.session, "engine", None), SharedEngine)

    def arm(self, run: Run, live: bool = False) -> dict[str, Any]:
        """Arm, keep or disarm the buffer for `run`, as its machine file says
        now (`_arm`), and answer as a status does. `live`: the agent's live
        mode, recording off for the night, so nothing is kept whatever the
        machine file says, and a buffer armed before is let go."""
        with self._lock:
            self._arm(run, live)
        return {"ok": True, "keep": self.keep_shown()}

    def _arm(self, run: Run, live: bool = False) -> None:
        """Under `_lock`. Off: nothing armed. On: the buffer planned from the
        run's files (`plan_for_run`, at this process's quantum), once per
        change of them, or after `REPLAN_S` when it could not be armed; kept
        when the plan arms the same (`_keep_identity`), with its plan
        refreshed so a keep carries the config as it is now; made afresh,
        empty, otherwise. Left as it is while a take reads it, until the take
        stops."""
        from .capture import CaptureError
        from .keep import KeepBuffer
        from .rig import quantum_of
        from .transport import NoEngine, PlanError, plan_for_run

        mode, seconds, problem, machine = self._keep_setting(run)
        if live:
            problem = LIVE_MODE_OFF
        if self._keep is not None and not self._sharing():
            stalled = self._keep.stalled()
            if stalled:
                # Its client gone or no longer called (#361's review): what
                # it holds is old, so it is let go, and armed afresh below.
                self.say(f"the keep buffer stopped capturing ({stalled}), so it is armed again")
                self._disarm()
                self._keep_planned = None
        if problem is not None or mode == "off":
            if self._sharing():
                self._keep_said["note"] = "keep is turned off, from when the take reading it stops"
                return
            self._disarm()
            self._keep_planned = None
            self._keep_said = keep_off(seconds, problem)
            return
        if self.engine_problem:
            self._disarm()
            self._keep_said = keep_error(mode, seconds, NoEngine(self.engine_problem).message)
            return
        if self._keep is not None:
            # Its own links (#361's re-review), cheaply while they hold; while
            # a take reads it too, since that take's columns are the same.
            unlinked = self._keep.links_held()
            if unlinked != self._keep_said.get("links"):
                if unlinked:
                    self.say(f"the keep buffer's links could not be made again: {unlinked}")
                    self._keep_said["links"] = unlinked
                else:
                    self._keep_said.pop("links", None)
        try:
            stamp = os.stat(machine)
            key = (run.key(), str(machine), stamp.st_mtime_ns, stamp.st_size)
        except OSError:
            key = (run.key(), str(machine), None, None)
        planned = self._keep_planned
        if self._keep_waits and not self._sharing():
            planned, self._keep_waits = None, False  # the take it waited for has stopped
        if planned is not None and planned[0] == key:
            failed = self._keep is None
            if not failed or self.clock() - planned[1] < REPLAN_S:
                return
        self._keep_planned = (key, self.clock())
        quantum = quantum_of(os.environ.get("PIPEWIRE_QUANTUM"))
        try:
            plan = plan_for_run(
                Path(run.rig) if run.rig else None, Path(run.config) if run.config else None,
                machine_file=Path(run.machine) if run.machine else None,
                takes_dir=Path(run.takes_dir) if run.takes_dir else None,
                root=Path(run.root) if run.root else None,
                **({"quantum": quantum} if quantum is not None else {}))
        except PlanError as exc:
            if not self._sharing():
                self._disarm()
                self._keep_said = keep_error(mode, seconds, f"nothing can be kept for this run: {exc}")
            return
        identity = self._keep_identity(plan, mode, seconds)
        if self._keep is not None and identity == self._keep_id:
            self._keep.plan = plan
            self._keep_said.pop("note", None)
            return
        if self._sharing():
            self._keep_said["note"] = "the buffer starts again, for the rig now running, once the take stops"
            self._keep_waits = True
            return
        self._disarm()
        try:
            buffer = KeepBuffer(plan, mode, seconds, self._make_keep_engine(plan.sample_rate, plan.quantum),
                                clock=self.clock)
            buffer.start()
        except (CaptureError, ValueError) as exc:
            self._keep_said = keep_error(mode, seconds, f"the keep buffer could not capture: {exc}")
            self.say(self._keep_said["reason"])
            return
        except Exception as exc:  # noqa: BLE001 -- said, the recorder lives on
            reason = f"the keep buffer could not capture: unexpected error: {type(exc).__name__}: {exc}"
            self._keep_said = keep_error(mode, seconds, reason)
            self.say(reason)
            return
        self._keep, self._keep_id = buffer, identity
        self._keep_said = {"state": "filling", "mode": mode, "length_s": seconds}
        self.say(f"keeping the last {seconds} s ({mode}) of {Path(plan.rig_path).stem}")

    def keep(self, name: str, run: Run, amp: dict[str, Any] | None) -> dict[str, Any]:
        """Save what the buffer holds as take `name`: a take of its own,
        whether or not one is recording, finished and checked as a stop
        finishes a take, with `kept` in its take.yaml (`{"seconds", "mode"}`)
        and `recorded_at` when the playing it holds began. Its config is the
        one the buffer's plan carries (the live config when it was last
        armed) with the amp as the agent sent it (`parse_amp`, as a start's);
        its rig.yaml the rig file as it is now. Refused: `not_armed`, `name`
        (the name rule, the running take's name, or a keep of that name
        being written), `empty`, `space`, and `stale` when the buffer's
        capture has stopped (`KeepBuffer.stalled`), which arms it again.

        `_lock` is held while the keep is checked and its folder made, and
        let go for the write and the finish, which take as long as the
        seconds held; `saving` in the keep's status says it meanwhile."""
        import copy
        from datetime import timedelta

        from .take import TakeError, check_name, finish_take, library_state, start_take, take_summary
        from .transport import NOT_MEASURED, SUBTYPE

        with self._lock:
            stalled = self._keep.stalled() if self._keep is not None else None
            if stalled:
                # Refused rather than saved: what it holds is from before
                # its capture stopped (#361's review), a take reading it or
                # not (its re-review). `_arm` arms it again, empty, once no
                # take reads it.
                if self._sharing():
                    return refusal("stale", f"the keep buffer stopped capturing ({stalled}), so what it "
                                            "held is old and was not kept; the take reading it says so "
                                            "too, and it is armed again once that take stops")
                self._arm(run)
                return refusal("stale", f"the keep buffer stopped capturing ({stalled}), so what it "
                                        "held is old and was not kept; it is armed again, and fills "
                                        "from now")
            self._arm(run)
            buffer = self._keep
            if buffer is None:
                said = self._keep_said
                return refusal("not_armed", said.get("reason") or "keep is off: the machine file's "
                               "recorder: keep turns it on")
            problems = check_name(name)
            if problems:
                return refusal("name", problems[0])
            if self._take is not None and self._take.name == name:
                return refusal("name", f"{name} is the take being recorded: a keep is a take of its own, "
                                       "so give it another name")
            if name in self._keeping:
                return refusal("name", f"{name} is being kept already: give this keep another name")
            plan = buffer.plan
            start, end = buffer.window()
            if end - start < plan.quantum:
                return refusal("empty", "the keep buffer holds nothing yet: it fills from when the rig starts")
            rate = plan.sample_rate
            takes_dir = Path(plan.takes_dir)
            held_bytes = (end - start) * bytes_per_second(buffer.stems, rate) // rate
            floor = MIN_RECORD_S * bytes_per_second(plan.stems, rate)
            running = self._take
            if running is not None:
                # A take recording meanwhile keeps writing: room for it to
                # carry on for as long as a take is promised, as well.
                floor += MIN_RECORD_S * running.bytes_per_second
            free = free_bytes(takes_dir)
            if free is not None and free < held_bytes + floor:
                beside = (f"room for {running.name}, recording, to carry on {MIN_RECORD_S} s and for a take "
                          f"of at least {MIN_RECORD_S} s beside it" if running is not None else
                          f"room for a take of at least {MIN_RECORD_S} s beside it")
                return refusal("space", f"only {free} bytes are free in {takes_dir}: the keep needs {held_bytes}, "
                                        f"and {beside}; free some space there first")
            seconds = (end - start) / rate
            replacing = (takes_dir / name).exists()
            config = copy.deepcopy(plan.config)
            if amp is not None:
                from .amp import write_amp

                config = write_amp(config, amp.get("model"), dict(amp.get("parameters") or {}))
            try:
                rig_text = Path(plan.rig_path).read_text() if plan.rig_path is not None else plan.rig_text
                library = library_state(plan.library_root) if plan.library_root is not None else plan.library
                paths = start_take(
                    takes_dir, name, config, [stem for stem, _ in buffer.stems], sample_rate=rate,
                    subtype=SUBTYPE, quantum=plan.quantum, config_source=plan.config_source,
                    now=self.now() - timedelta(seconds=seconds), rig_text=rig_text, library=library,
                    kept={"seconds": round(seconds, 3), "mode": buffer.mode})
            except (TakeError, OSError) as exc:
                self.say(f"keep failed: {exc}")
                return refusal("failed", f"cannot keep {name}: {exc}")
            # The folder is made: the write runs outside the lock (#361's
            # review), so an arm, a start or a stop is not held up by it. A
            # take of this name is refused meanwhile (`_keeping`). The
            # history it reads stays as it is if the buffer is let go
            # meanwhile: a disarm stops its capture, not its memory.
            self._keeping.add(name)
        folder = takes_dir / name
        try:
            written, error = buffer.save(paths, start, end)
            finish_take(folder, {}, measured_by=NOT_MEASURED,
                        capture=buffer.window_capture(start, written, error))
            summary = take_summary(folder)
        except Exception as exc:  # noqa: BLE001 -- said in the answer, the recorder lives on
            reason = " ".join(f"{type(exc).__name__}: {exc}".split())
            self.say(f"kept {name}, but it could not be finished or read back: {reason}")
            return refusal("failed", f"kept {name}, but it could not be finished or read back: {reason}; "
                                     f"`sushi-rig take check {folder}` says more")
        finally:
            with self._lock:
                self._keeping.discard(name)
                self._kept.notify_all()  # `close`, waiting for it
        said = f"kept {name}: {summary['seconds']} s"
        if summary["problems"]:
            said += f" — {len(summary['problems'])} problem(s): {summary['problems'][0]}"
        self.say(said)
        running = self._take
        return {"ok": True, "kept": True, "name": name, "folder": summary["folder"],
                "seconds": summary["seconds"], "complete": summary["complete"],
                "problems": summary["problems"], "stems": stems_shown(buffer.stems),
                "mode": buffer.mode, "said": said, "replaced": replacing,
                "recording": running.name if running is not None else None}


# A status's `keep` reason while the agent's live mode is on.
LIVE_MODE_OFF = "off: live mode is on, so nothing is kept until it is turned off"


def keep_off(seconds: int | None = None, problem: str | None = None) -> dict[str, Any]:
    """A status's `keep` with nothing armed, and why."""
    from .machine import KEEP_SECONDS

    return {"state": "off", "mode": "off", "length_s": seconds or KEEP_SECONDS,
            "reason": problem or "off: the machine file's recorder: keep turns it on"}


def keep_error(mode: str, seconds: int, reason: str) -> dict[str, Any]:
    """A status's `keep` for a buffer the machine file asks for and that
    could not be armed, with why."""
    return {"state": "error", "mode": mode, "length_s": seconds, "reason": reason}


def _keep_engine(sample_rate: int, quantum: int):
    """The capture engine a keep buffer reads through, under its own client
    name (`keep.KEEP_CLIENT_NAME`)."""
    from .keep import KEEP_CLIENT_NAME
    from .transport import _capture_engine

    return _capture_engine(sample_rate, quantum, client_name=KEEP_CLIENT_NAME)


# --------------------------------------------------------------------------- #
# The process: the socket, and the signals that end it
# --------------------------------------------------------------------------- #

def _check_path(path: Path) -> None:
    if len(os.fsencode(str(path))) > SOCKET_PATH_MAX:
        raise OSError(f"the socket path {path} is longer than a Unix socket's {SOCKET_PATH_MAX} bytes")


def ask(path: Path, request: dict[str, Any], timeout: float) -> dict[str, Any]:
    """Send one request to the recorder at `path` and return its answer.
    `RecorderDown` when nothing answers there, `RecorderTimeout` past
    `timeout` (the request may still be acted on: a start that took longer
    than this may yet be recording, which the next status says)."""
    path = Path(path)
    try:
        _check_path(path)
    except OSError as exc:
        raise RecorderDown(str(exc)) from exc
    conn = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    conn.settimeout(timeout)
    try:
        try:
            conn.connect(str(path))
        except (FileNotFoundError, ConnectionRefusedError) as exc:
            # The only two that mean nobody is there: no file, or a file no
            # process listens on (what a recorder killed outright leaves).
            raise RecorderDown(f"no recorder is listening on {path} ({exc.strerror or exc})") from exc
        except (socket.timeout, BlockingIOError) as exc:
            # A recorder whose queue of connections is full (EAGAIN), or that
            # did not take this one in time: there, and busy, not gone.
            raise RecorderTimeout(
                f"the recorder on {path} did not take the connection within {timeout:g}s: it is busy") from exc
        except OSError as exc:
            raise RecorderDown(f"the recorder's socket {path} could not be reached: {exc}") from exc
        try:
            conn.sendall(json.dumps(request).encode() + b"\n")
            reply = b""
            while not reply.endswith(b"\n"):
                chunk = conn.recv(65536)
                if not chunk:
                    break
                reply += chunk
                if len(reply) > 16 * REQUEST_LIMIT:
                    raise RecorderDown("the recorder's answer was too long to be one")
        except socket.timeout as exc:
            raise RecorderTimeout(
                f"the recorder did not answer {request.get('op')} within {timeout:g}s") from exc
        except OSError as exc:
            raise RecorderDown(f"the recorder went away mid-request: {exc}") from exc
    finally:
        conn.close()
    try:
        answer = json.loads(reply)
    except ValueError as exc:
        raise RecorderDown(f"the recorder's answer is not JSON ({exc}): {reply[:200]!r}") from exc
    if not isinstance(answer, dict):
        raise RecorderDown(f"the recorder's answer is not a mapping: {answer!r}")
    return answer


class RecorderLink:
    """The agent's end of the channel: `ask` at a fixed socket. A test
    stands in an object with the same `ask(request, timeout)`."""

    def __init__(self, path: Path | None = None) -> None:
        from .paths import recorder_socket

        self.path = Path(path) if path is not None else recorder_socket()

    def ask(self, request: dict[str, Any], timeout: float) -> dict[str, Any]:
        return ask(self.path, request, timeout)

    def __repr__(self) -> str:
        return f"RecorderLink({str(self.path)!r})"


def _handler(core: RecorderCore):
    class Handler(socketserver.StreamRequestHandler):
        def handle(self) -> None:
            self.connection.settimeout(5.0)  # a client that connects and says nothing is let go
            try:
                line = self.rfile.readline(REQUEST_LIMIT + 1)
            except OSError:
                return
            if len(line) > REQUEST_LIMIT:
                answer = refusal("bad_request", f"a request is at most {REQUEST_LIMIT} bytes")
            else:
                try:
                    answer = core.handle(parse_request(line))
                except RequestError as exc:
                    answer = refusal("bad_request", str(exc))
            try:
                self.wfile.write(json.dumps(answer).encode() + b"\n")
            except OSError:
                pass  # the asker went; the take, if any, goes on
    return Handler


class _Server(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    # A status must not wait behind a stop draining the writer, so each
    # connection gets a thread; the core serialises start and stop itself.
    # Daemon threads, not joined on close: with `block_on_close` the server
    # keeps every non-daemon request thread in a list to join on close (3.11
    # and later trim it as they go, but a daemon one is never kept at all). A
    # stop in flight when the process ends is still finished, since
    # `RecorderCore.close` waits for the core's lock, which that stop holds.
    daemon_threads = True
    block_on_close = False


def bind(path: Path, core: RecorderCore) -> _Server:
    """The server for `core` on `path`, made 0600. A socket already there that answers
    is another recorder, which is refused rather than taken over; one that
    does not is a crash's leftover, and is replaced."""
    path = Path(path)
    _check_path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() or path.is_symlink():
        try:
            ask(path, {"op": "status"}, 1.0)
        except RecorderDown:
            path.unlink()
        except RecorderTimeout:
            raise OSError(f"something holds {path} and does not answer: not replacing it")
        else:
            raise OSError(f"another recorder is already listening on {path}")
    old = os.umask(0o077)  # the socket is never reachable by another user, even for an instant
    try:
        server = _Server(str(path), _handler(core))
    finally:
        os.umask(old)
    os.chmod(path, 0o600)
    return server


def serve(path: Path, core: RecorderCore, *, poll: float = 0.2) -> int:
    """Answer requests on `path` until SIGINT or SIGTERM, then finish a running
    take, remove the socket and return 0.

    The signal handlers only set a flag, and the loop looks at it between
    requests (`poll`), so a signal never lands in the middle of a start or a
    stop: `down` sends SIGINT and, three seconds later, SIGTERM
    (`procs.SHUTDOWN_STEPS`), and a take finishing then is not interrupted by
    the second signal, though one still finishing at SIGKILL is cut off and
    left saying it is unfinished (`take repair`, then `take check`). A
    group with a stopped member is sent SIGCONT half a second after SIGINT,
    then SIGKILL half a second later if one is still stopped (B5). When
    Sushi is not answering, the stop is `procs.HUNG_STEPS`, whose SIGINT step
    lasts exactly half a second: SIGKILL comes then, so a take still running
    is cut off, and a SIGCONT, if one goes out, goes with the SIGKILL, too
    late to act on."""
    stopping = threading.Event()

    def stop(signum, frame) -> None:
        stopping.set()

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)
    server = bind(path, core)
    server.timeout = poll
    mine = os.stat(path).st_ino
    core.say(f"listening on {path}")
    try:
        while not stopping.is_set():
            server.handle_request()
    finally:
        server.server_close()  # no new requests; one in flight runs on
        finished = core.close()  # waits for a start or stop in flight, then ends a take
        if finished is not None:
            core.say(f"finished {finished['name']} on the way out: {finished['said']}")
        try:
            if os.stat(path).st_ino == mine:
                os.unlink(path)
        except OSError:
            pass
        core.say("stopped")
    return 0


def main(path: Path | None = None) -> int:
    """`sushi-rig recorder`: the process `up` starts for a rig of channels,
    under `pw-jack`. Says at its start whether JACK-Client loads,
    so a machine without it is found in recorder.log before anyone presses
    RECORD (and GET /record says it too)."""
    from .capture import CaptureError, load_jack
    from .paths import recorder_socket

    path = Path(path) if path is not None else recorder_socket()
    core = RecorderCore()
    try:
        load_jack()
    except CaptureError as exc:
        core.engine_problem = str(exc)
        core.say(f"RECORD is off: {exc}")
    try:
        return serve(path, core)
    except OSError as exc:
        core.say(f"cannot listen: {exc}")
        return 1
