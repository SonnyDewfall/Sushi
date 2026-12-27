"""Read and write live Sushi state over gRPC, via elkpy.

elkpy is a heavy, environment-specific dependency (brief §3.1) — imported
lazily inside each function, with a clear message if it's missing, so the
rest of the package stays importable and testable without it.

Two elkpy facts worth restating because they contradict what a first guess
would assume (confirmed empirically against Sushi 1.3.0 / elkpy API 1.2.0,
see MANIFEST.md "Open questions"):

- `parameters.get_parameter_value()` returns the **normalised** 0.0-1.0 value.
  `get_parameter_value_in_domain()` returns the **real-world** value — despite
  elkpy's own docstring claiming the opposite for the latter. `capture` uses
  `get_parameter_value` throughout.
- Graph-editing calls return a `SushiCommandResponse` (an `asyncio.Event`
  subclass). In a synchronous program, do not call `.wait()` on it — that
  returns a coroutine and never actually blocks. Poll `.is_set()` instead.

`ParameterInfo.automatable` distinguishes settable parameters from read-only
ones (meters, "Latency OUT"). Confirmed empirically: baking a captured value
for a non-automatable parameter into `initial_state` makes Sushi refuse to
load the config at all ("Failed to load the initial processor states.", exit
7) — not silently ignore it. `capture` must skip these.
"""

from __future__ import annotations

import contextlib
import math
import threading

import sys
import time
from dataclasses import dataclass, field, replace
from typing import Any, Callable

from . import elkpy_seam, stereo
from .spec import PROBE_TRACK

DEFAULT_GRPC_ADDRESS = "localhost:51051"


class _Unnamed(str):
    """The default address, told apart from the same address named."""


# The default of the reads that may read Sushi's session again
# (`_session_without_osc`): it is `DEFAULT_GRPC_ADDRESS` wherever it is used,
# but a caller that passed its own controller and no address is known, by
# this, not to have said where its Sushi is (`_reread_at`).
UNNAMED_ADDRESS = _Unnamed(DEFAULT_GRPC_ADDRESS)


def _reread_at(address: str, controller: Any) -> str | None:
    """Where the session may be asked for again: the address the caller
    named, or the default when this call connected there itself. None for a
    controller of the caller's with no address named, which may be another
    Sushi's: then the session's first failure is raised as it was."""
    if controller is not None and isinstance(address, _Unnamed):
        return None
    return address


class LiveError(Exception):
    """A live call that Sushi did not carry out: it reported an error, or did
    not confirm in time. The change may or may not have been applied."""


class LiveUncertain(LiveError):
    """A change that may or may not have been applied: Sushi did not
    confirm it in time and reading it back could not tell (`_wait`), or it
    was sent twice and is still not held (`LiveNotHeld`). Unlike a refusal,
    it may yet land. The agent answers it 502 with `code: "not_held"`,
    which the page tells from a refusal by (#359's review); every caller
    that took a `LiveError` for a failure takes this one the same way."""


def may_have_landed(exc: BaseException) -> bool:
    """Whether a change that failed with `exc` may or may not have been
    applied: not confirmed or not held (`LiveUncertain`), or Sushi gone
    while it was sent (elkpy's `SushiUnavailableError`). Anything else is
    certain: a refusal. For a two-command edit's second command, whose
    "nothing changed" is only true of a certain failure (#367)."""
    if isinstance(exc, LiveUncertain):
        return True
    try:
        from elkpy.sushierrors import SushiUnavailableError
    except ImportError:
        return False
    return isinstance(exc, SushiUnavailableError)


def failure_words(exc: BaseException) -> str:
    """How a stereo pair's error quotes a failure: our own words as they are,
    anything else by its class too, as the agent's `_sushi` does. elkpy's
    `SushiUnavailableError` has no words of its own: its str is its
    arguments' tuple (#367's review)."""
    return str(exc) if isinstance(exc, LiveError) else f"{type(exc).__name__}: {exc}"


@dataclass(frozen=True)
class PairEnd:
    """One state a stereo pair's failed edit may have left the rig in.
    `said` names it; `alone` follows it when it is the only state possible;
    `fix` is what to do about it, when it is one of several."""
    said: str
    alone: str = ""
    fix: str = ""


AS_BEFORE = "as before"  # the one end a pair's failure is uncoded for


def pair_failure(
    done: str, exc: BaseException, undone: str, undoing: str, again: BaseException | None,
    end: Callable[[bool, bool], str], ends: dict[str, PairEnd],
) -> LiveError:
    """The error for a stereo pair's edit whose second command failed with
    `exc`, after an undo that worked (`again` None) or failed with `again`.

    Sushi is taken to carry out commands in the order they are sent (not
    seen on a real Sushi), so a second command that lands late lands before
    the undo. `end(second, undone)` is the state left for the second command
    landed or not and the undo landed or not. A command that worked landed,
    one refused did not, and one that failed in a way that may have landed
    (`may_have_landed`) may have done either. The error says every state
    possible, in `ends`' order; it is a plain
    `LiveError`, a refusal, only when the rig is certainly as it was
    (`AS_BEFORE`), and `LiveUncertain` (502 `not_held`) otherwise (#367's
    review)."""
    seconds = (False, True) if may_have_landed(exc) else (False,)
    undos = (True,) if again is None else (False, True) if may_have_landed(again) else (False,)
    possible = {end(second, undo) for second in seconds for undo in undos}
    names = [name for name in ends if name in possible]
    text = (f"{done}, so {undone}" if again is None
            else f"{done}, and {undoing} failed too ({failure_words(again)})")
    if len(names) == 1:
        text += f": {ends[names[0]].said}{ends[names[0]].alone}"
    else:
        text += ": either " + ", or ".join(ends[name].said for name in names) + ": read /live"
        text += "".join(f". If {ends[name].said}, {ends[name].fix}" for name in names if ends[name].fix)
    return (LiveError if names == [AS_BEFORE] else LiveUncertain)(text)


class LiveDoubled(LiveUncertain):
    """A channel's right send added live (#141) that may be on the rig
    beside a left send still carrying both sides: one that could not be
    taken off again after a step failed, or whose create Sushi did not
    confirm and a reading could not rule out. The channel may be heard
    twice on the right until the rig is restarted, so the agent keeps the
    master down rather than bring it back over that (#368's review)."""


class LiveNotHeld(LiveUncertain):
    """A change Sushi answered and still does not hold after it was sent
    twice and read back (`_not_held`): it may yet be applied."""


class ElkpyMissing(LiveError):
    """elkpy is not installed. Not Sushi's doing, and not a reason to exit the
    process from a library: the CLI turns it into an exit (`cli.main`), and a
    long-running caller (the agent, the recorder) reports it and carries on.
    """


# How long a strict `_wait` gives Sushi to confirm a command.
CONFIRM_TIMEOUT = 5.0


def _controller(address: str):
    try:
        from elkpy import sushicontroller as sc
    except ImportError:
        raise ElkpyMissing(
            "elkpy not found. Install the pinned one into the tool's venv, "
            'from the checkout: pip install -e "tool[live]" '
            "(see docs/reference/environment.md)"
        ) from None
    # Asked for by name: elkpy 1.3.0 subscribes to Sushi's notices of async
    # commands by default, 1.4.0 does not (the `live` extra pins the rig's
    # 1.3.0, but a venv can still hold 1.4.0, as the rig container's did
    # before the pin), and without the subscription no strict command is
    # ever confirmed by its notice (#241).
    controller = sc.SushiController(address, auto_update_async_command_responses=True)
    # Before any command is sent on it, so no response is registered yet.
    elkpy_seam.keep_responses(controller, Confirmations())
    _say_elkpy_fit(controller)
    return controller


_elkpy_fit: list[str] | None = None  # `elkpy_seam.fit` of the first connection, once made
_elkpy_fit_lock = threading.Lock()


def _say_elkpy_fit(controller: Any) -> None:
    """Once a process, on its first connection: whether the elkpy installed
    is one `elkpy_seam` fits, said on stderr when it is not. A seam that
    does less does it quietly (`close_controller` skips the close it cannot
    finish), and the descriptors of 2026-11-02 come back, once a connection
    (#403's review). Never raises."""
    global _elkpy_fit
    with _elkpy_fit_lock:
        if _elkpy_fit is not None:
            return
        try:
            _elkpy_fit = elkpy_seam.fit(controller)
        except Exception as exc:  # noqa: BLE001 -- said, never raised
            _elkpy_fit = [f"whether elkpy fits could not be told: {type(exc).__name__}: {exc}"]
        said = list(_elkpy_fit)
    if said:
        print("sushi-rig: elkpy is not the one the tool was read against, so a closed connection may not be "
              "tidied (file descriptors left behind each time): " + "; ".join(said), file=sys.stderr, flush=True)


def elkpy_fit() -> list[str] | None:
    """What `_say_elkpy_fit` found: None before this process's first
    connection, empty when the elkpy installed fits, else what does not."""
    with _elkpy_fit_lock:
        return None if _elkpy_fit is None else list(_elkpy_fit)


# --------------------------------------------------------------------------- #
# A command's confirmation (#241)
# --------------------------------------------------------------------------- #
#
# How elkpy 1.3.0 confirms an async command, read from its installed source
# (sushicontroller.py, notificationcontroller.py): the command's RPC returns
# ASYNC_RESPONSE with an id, and only then, on the caller's thread,
# `validate_command_response` registers a SushiCommandResponse under that id
# in `controller.command_responses`. Sushi's notice that the command was
# carried out comes on another stream, SubscribeToAsyncCommandUpdates, which
# elkpy's notification thread opens on a channel of its own when the
# connection is made, and matches by `command_responses.get(request_id)`. A
# notice is lost, and the command never confirmed, two ways:
#
# 1. It came before the response was registered: Sushi carried the command
#    out before its RPC's answer had been read on the caller's thread. elkpy
#    finds nothing under the id and drops it. At any time on any connection.
# 2. It came before the subscription was up: Sushi sends a notice to the
#    subscribers it has, and the thread's channel was still connecting. Only
#    on a new connection, so nearly always its first command. Nothing the
#    client does recovers that notice, and nothing elkpy exposes says when
#    the stream is up (waiting for the command channel to be ready does not:
#    it is already up, since elkpy's constructor made an RPC on it).
#
# `Confirmations` closes the first: a notice that comes first is kept, and
# confirms its command when the command is registered. The second is closed
# by reading the change back (`_wait`'s `applied`): a strict change that has
# no notice yet is looked for in Sushi itself, so a change that was made is
# confirmed by what Sushi holds, and one that is not there by the deadline is
# reported as not applied. Inferred from the source and from the probe's
# counts (tool/spikes/live_remove_track/): not yet run against a real Sushi.

# How many notices with no command registered a connection keeps. Every
# subscriber is sent every client's notices, so most of them are someone
# else's; the newest are kept, since a command's own notice comes within
# moments of its answer.
EARLY_NOTICES_KEPT = 256


class _EarlyNotice:
    """A notice that came before its command was registered: what elkpy's
    notification thread sets in place of a SushiCommandResponse (`error`,
    then `set()`), passed on to the response once it is registered."""

    def __init__(self, lock: threading.Lock):
        self._lock = lock
        self.error = False
        self.done = False
        self.response: Any = None

    def set(self) -> None:
        with self._lock:
            self.done = True
            response = self.response
        if response is not None:
            _confirm(response, self.error)


def _confirm(response: Any, error: bool) -> None:
    if error:
        response.error = True
    response.set()


class Confirmations(dict):
    """`SushiController.command_responses` that does not lose a notice which
    comes before its command is registered (see above). elkpy's own use of
    it is all there is: the caller's thread stores a response under its id,
    the notification thread `get`s an id, sets what it got, and `pop`s the
    id. Anything else is a plain dict's."""

    def __init__(self) -> None:
        super().__init__()
        self._lock = threading.Lock()
        self._early: dict[int, _EarlyNotice] = {}

    def get(self, key, default=None):
        with self._lock:
            if dict.__contains__(self, key):
                return dict.get(self, key)
            notice = self._early.get(key)
            if notice is None:
                notice = self._early[key] = _EarlyNotice(self._lock)
                while len(self._early) > EARLY_NOTICES_KEPT:
                    del self._early[next(iter(self._early))]
            return notice

    def pop(self, key, *default):
        with self._lock:
            # elkpy pops with no default after each notice it matched,
            # including one matched to a kept notice, which is not here.
            return dict.pop(self, key, *(default or (None,)))

    def __setitem__(self, key, response) -> None:
        with self._lock:
            notice = self._early.pop(key, None)
            if notice is None:
                dict.__setitem__(self, key, response)
                return
            if not notice.done:
                # The notification thread has it and is about to set it.
                notice.response = response
                return
        _confirm(response, notice.error)


def close_controller(controller) -> None:
    """Close an elkpy `SushiController` so it lets go of what it holds now,
    not whenever the garbage collector next runs. Every close here goes
    through this.

    elkpy 1.3.0's own `close()` only asks its NotificationController's event
    loop to stop: it never waits for that loop's thread or closes the loop, so
    the loop's file descriptors (its selector and self-pipe, and the gRPC
    channel its pending task holds) outlive the controller. The
    sub-controllers also refer back to the controller, a cycle that only the
    cyclic collector breaks. A process that connects once a second -- the
    agent, under the web UI's poll of /live -- ran out of file descriptors
    within minutes ("OSError: [Errno 24] Too many open files", on the rig
    machine, 2026-11-02). Measured here: about three descriptors left per
    connect-and-close with nothing listening, none with this.

    So: elkpy's close, then wait (briefly) for the notification thread, cancel
    and finish what is left on its loop, close the loop, and break the cycle.
    A thread that will not stop in time is left, and its loop with it, rather
    than closed from under it. What it needs of elkpy's private attributes is
    `elkpy_seam`'s, checked against the installed elkpy by
    `test_elkpy_seam.py` (#214).
    """
    import asyncio

    controller.close()
    found = elkpy_seam.notification_loop(controller)
    if found is None:
        return
    thread, loop = found
    thread.join(timeout=CLOSE_TIMEOUT)
    if thread.is_alive():
        return
    pending = [task for task in asyncio.all_tasks(loop) if not task.done()]
    for task in pending:
        task.cancel()
    if pending:
        loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
    _let_go_of_cancellations(pending)
    loop.run_until_complete(loop.shutdown_asyncgens())
    loop.close()
    elkpy_seam.disarm(controller)


def _let_go_of_cancellations(tasks) -> None:
    """Take each cancelled task's CancelledError off it, and drop it.

    On Python 3.12 (the rig container's, #403) a cancelled task keeps the
    CancelledError raised in it, whose traceback holds the frames it ran
    under, `close_controller`'s among them, and so the controller; grpc's
    call, in those frames, holds the task back: a cycle only the collector
    breaks. A cancelled task's `exception()` raises that error, and asyncio
    hands it over as it does; caught and let go here, the cycle is gone.
    3.13 does not keep the error (seen: the seam's test passes there
    without this)."""
    import asyncio

    for task in tasks:
        if task.cancelled():
            try:
                task.exception()
            except asyncio.CancelledError:
                pass


# How long `close_controller` waits for elkpy's notification thread to stop.
CLOSE_TIMEOUT = 2.0


def connect(address: str = DEFAULT_GRPC_ADDRESS):
    """A new controller, for a caller that shares one among several calls
    (the `controller=` parameters below) and closes it itself."""
    return _controller(address)


# How long a Sushi that is up has to answer one small question before it is
# called not answering (the rig review's B2c): a stopped or hung Sushi was
# shown as a rig up for `agent.LIVE_TIMEOUT`, 20 s, while the guitar was
# silent. One RPC on loopback takes about a millisecond; a Sushi busy enough
# to take 2 s over one is a Sushi not keeping up. A guess with room in it,
# not a measurement on the rig.
ANSWER_DEADLINE = 2.0


class SushiNotAnswering(LiveError):
    """Sushi's gRPC took the connection and gave no answer within
    `ANSWER_DEADLINE`: stopped, hung, or not keeping up."""


# The one call the probe makes, by its name on the wire: Sushi's
# `sushi_rpc.SystemController.GetSushiVersion`, as declared in the proto
# elkpy ships (`elkpy/rpc/sushi_rpc.proto`, the same in 1.3.0 and 1.4.0).
# Its request, `GenericVoidValue`, has no fields, so it is sent as no bytes;
# the answer is not read, only that one came.
GET_SUSHI_VERSION = "/sushi_rpc.SystemController/GetSushiVersion"


def answers(address: str = DEFAULT_GRPC_ADDRESS, deadline: float = ANSWER_DEADLINE) -> None:
    """Ask Sushi its version with a gRPC deadline, on a channel of its own,
    and raise `SushiNotAnswering` if no answer comes in time. Any other
    outcome returns: an answer, or a Sushi that is not there at all (the
    connect after says that in its own way, as before). Blocking, for no
    longer than `deadline`: unlike elkpy's calls, which take no deadline
    and leave a worker thread inside a call to a stopped Sushi until it
    answers, this one ends.

    The call is made with gRPC alone, by its name (`GET_SUSHI_VERSION`),
    not through elkpy's stubs: no elkpy call takes a deadline (its
    `SushiController` even makes a call of its own, with none, as it is
    made), and where elkpy keeps its stubs is not something it offers:
    1.3.0 compiles them from its proto (`grpc_gen`, `sushi_proto`), 1.4.0
    (what pip gives Python 3.12, the rig container's) ships them generated
    and has neither, which is what broke this probe there. elkpy is still
    required, as for every call to Sushi: without it this raises
    `ElkpyMissing`, as the connect after would."""
    try:
        import grpc
        import elkpy  # noqa: F401 -- required as by every other call; see above
    except ImportError:
        raise ElkpyMissing(
            "elkpy not found. Install it into the tool's venv: "
            "pip install elkpy (see docs/reference/environment.md)"
        ) from None
    channel = grpc.insecure_channel(address)
    try:
        ask = channel.unary_unary(
            GET_SUSHI_VERSION,
            request_serializer=lambda _: b"",
            response_deserializer=lambda raw: raw,
        )
        ask(None, timeout=deadline)
    except grpc.RpcError as exc:
        if exc.code() == grpc.StatusCode.DEADLINE_EXCEEDED:
            raise SushiNotAnswering(
                f"Sushi is not answering: it took the connection on {address} but gave no answer "
                f"within {deadline:g}s (stopped, hung, or not keeping up)"
            ) from None
    finally:
        channel.close()


def _safe(fn, *args):
    try:
        return fn(*args)
    except Exception:  # noqa: BLE001 - optional data, absence is fine
        return None


# The processors already warned about for having no parameters, by track and
# name, for the life of this process. See `_no_parameters`.
_SAID_NO_PARAMETERS: set[tuple[str, str]] = set()


def _no_parameters(track: str, processor: str) -> None:
    """Say, once, that a processor returned no parameters, unless it is one
    that has none by design.

    `capture` runs under the web UI's poll, about once a second, and the
    warning it gave every time for the master's return (`master_return`, a
    send/return pair has nothing to set) filled the agent's terminal on the
    rig on 2026-11-02 and buried the two lines that mattered, a crashed tuner
    and a refused take. The compiler's own send and return
    (`protected_processor`) are expected to have none and are not mentioned.
    Anything else is said once per processor per process: a plugin with no
    parameters is worth knowing about, not worth repeating. An internal
    processor the compiler did not put there cannot be told by name here
    (the capture reads no session), so it falls to the once-only rule."""
    if protected_processor(track, processor) is not None or (track, processor) in _SAID_NO_PARAMETERS:
        return
    _SAID_NO_PARAMETERS.add((track, processor))
    print(f"warning: {processor!r} on {track!r} returned no parameters "
          "(said once; it is not repeated while this process runs)", file=sys.stderr)


def capture(address: str = DEFAULT_GRPC_ADDRESS, controller: Any = None) -> dict[str, Any]:
    """Read the full normalised parameter state of a running Sushi.

    Returns a dict of processor name to {"parameters": {...}, "program": int?,
    "bypassed": bool?, "properties": {...}?} (the brief's §5.2 shape, plus
    properties). Tracks are included alongside plugins, since tracks carry
    parameters too (gain, pan).

    Also returns `"tracks"`: `{track_name: [processor names, in chain order]}`.
    Processor *values* alone are not enough to describe a session, because
    pedal order is itself a tonal decision — a compressor before a drive is a
    different sound from one after it. Without this, reordering the chain live
    and then saving would write the new values under the old order and lose the
    change silently.

    The order costs nothing to collect: `get_track_processors` already returns
    chain order, and this function already walks it. The key is additive, so
    state files written before it existed stay valid and simply don't reorder.
    """
    # `controller` lets a caller that also wants something else share one
    # connection (`read_rig`); it then stays the caller's to close.
    own = controller is None
    controller = controller or _controller(address)
    processors: dict[str, Any] = {}
    track_order: dict[str, list[str]] = {}
    try:
        for track in controller.audio_graph.get_all_tracks():
            if track.name == PROBE_TRACK:
                # Left by a selftest killed mid-probe (probes.py): no part of
                # any rig, so left out here, the one place every reader of a
                # capture goes through. Kept in, SAVE refused the capture as
                # "a different rig" and the save was lost under the wrong cause
                # (found by review, 2026-11-02). It is inaudible — its inputs
                # and outputs are ones the rig leaves free — so it is reported,
                # not a reason to refuse.
                print(
                    f"warning: {PROBE_TRACK!r} is still in Sushi, left by a selftest "
                    "that did not finish; it is no part of the rig and is left out "
                    "of this capture. `sushi-rig restart` removes it",
                    file=sys.stderr,
                )
                continue
            # The track itself is captured first, then its plugins in chain
            # order. `is_track` matters below: a track's bypass is not just its
            # own state.
            targets = [(track.id, track.name, True)]
            chain = list(controller.audio_graph.get_track_processors(track.id))
            track_order[track.name] = [proc.name for proc in chain]
            for proc in chain:
                targets.append((proc.id, proc.name, False))

            for proc_id, proc_name, is_track in targets:
                param_infos = controller.parameters.get_processor_parameters(proc_id)
                if not param_infos:
                    _no_parameters(track.name, proc_name)

                params: dict[str, float] = {}
                for param in param_infos:
                    # Non-automatable parameters are read-only (meters,
                    # "Latency OUT"). Sushi refuses to load a config whose
                    # initial_state tries to set one, so there's no point
                    # capturing it.
                    if not getattr(param, "automatable", True):
                        continue
                    params[param.name] = controller.parameters.get_parameter_value(
                        proc_id, param.id
                    )

                entry: dict[str, Any] = {"parameters": params}

                # Properties too: a send's destination_name is one, and it is
                # the compiled rig's most important setting. Without it here
                # `verify` could not see whether a send reached its return,
                # and a channel silent in the monitors passed as applied (the
                # audit's finding; #78 had claimed otherwise). Read with
                # `_safe` so a Sushi that cannot answer leaves the key absent,
                # which `verify.diff_state` reports as unchecked rather than
                # as a pass.
                #
                # Recorded for checking, not for writing back: which of a
                # plugin's properties can be set at load is not something the
                # listing says, and an IR loader's path read back as "" is the
                # kind of value Sushi refuses a config over. `save` strips them
                # before `emit`, and a compiled rig writes only its own.
                listing = (controller.parameters.get_track_properties if is_track
                           else controller.parameters.get_processor_properties)
                infos = _safe(listing, proc_id)
                if infos is None:
                    print(
                        f"warning: {proc_name!r}: properties could not be listed, so "
                        "verify will report them as unchecked",
                        file=sys.stderr,
                    )
                else:
                    # A property listed but unreadable is kept as None, so verify
                    # says "could not be read" rather than "not a property".
                    entry["properties"] = {
                        info.name: _safe(controller.parameters.get_property_value, proc_id, info.id)
                        for info in infos
                    }

                # A program is only recorded for a processor we captured no
                # parameters for. Sushi applies a program *over* the parameters
                # in the same initial_state entry, so recording both silently
                # destroys the captured values on the next load — a saved EQ
                # came back as the plugin's factory preset every time, because
                # the preset index was written alongside the very values it
                # overwrites.
                #
                # Isolated against a running Sushi: with the program key the
                # parameters are ignored entirely; remove only that key and they
                # all apply. Captured parameters are the actual observed state,
                # so they are the better record when there is a choice.
                #
                # Programs still matter where there is no choice — a preset
                # convolver exposes presets and no automatable parameters at
                # all, and then the program is the only handle on its state.
                if not params:
                    info_obj = _safe(
                        controller.audio_graph.get_processor_info, proc_id
                    )
                    if info_obj is not None and getattr(info_obj, "program_count", 0) > 0:
                        program = _safe(
                            controller.programs.get_processor_current_program, proc_id
                        )
                        if program is not None:
                            entry["program"] = program

                # Deliberately NOT captured for a track. Setting `bypassed` on
                # a track in initial_state cascades to every processor on it,
                # so a single `"bypassed": false` on the track silently undoes
                # the per-plugin bypass flags in the same file — which is
                # exactly what happened: a saved config recorded four bypassed
                # pedals correctly and loaded with all of them active.
                #
                # Isolated against a running Sushi. With a track entry carrying
                # `bypassed: false` the plugin's own flag is wiped, whether that
                # entry comes first or last; remove just that one key and the
                # plugin flags apply. Everything else in the file — every
                # parameter value, and the chain order — applied correctly
                # throughout, which is what made it look like bypass was simply
                # unsupported.
                #
                # Nothing needs a track's bypass state today, and writing it
                # destroys state we do need.
                if not is_track:
                    bypassed = _safe(
                        controller.audio_graph.get_processor_bypass_state, proc_id
                    )
                    if bypassed is not None:
                        entry["bypassed"] = bool(bypassed)

                processors[proc_name] = entry
    finally:
        if own:
            close_controller(controller)

    return {"processors": processors, "tracks": track_order}


def get_live_parameter_info(
    address: str = DEFAULT_GRPC_ADDRESS, controller: Any = None
) -> dict[str, dict[str, dict]]:
    """Per-processor, per-parameter {"automatable", "value", "min_domain_value",
    "max_domain_value"}.

    `value` is the current normalised value, i.e. whatever Sushi actually has
    loaded right now — the plugin's own default if nothing has changed it
    yet, or a baked-in `initial_state` value otherwise. It was written for the
    retired Open Stage Control panel, whose fader's starting value had to come
    from here, never from a guessed constant like 0.5, and is what `read_rig`
    gives the agent's GET /live. Proven necessary the hard way — many LSP gain
    parameters are linear amplitude multipliers with domains up to 1000
    (`Input gain`, `Output gain`, `Makeup gain`) or 63 (every graphic EQ band
    gain), where the real default sits near the *bottom* of the range. `0.5`
    normalised on `Input gain`'s `[0, 1000]` domain is real-world `500` —
    500x amplification, instant clipping — for a fader whose sane starting
    point is `~0.001` normalised (real-world `1.0`, unity gain).

    The domain bounds are for a second, related problem: even with a safe
    starting value, dragging a fader across a domain that wide is nearly
    unusable — the entire musically useful ±12dB range of a graphic EQ band
    (domain `[~0.016, ~63]`) occupies the bottom ~6% of the fader's linear
    travel. The page (rig.js) uses these bounds to decide which knobs turn
    on a log scale.
    """
    own = controller is None
    controller = controller or _controller(address)
    result: dict[str, dict[str, dict]] = {}
    try:
        for track in controller.audio_graph.get_all_tracks():
            targets = [(track.id, track.name)]
            for proc in controller.audio_graph.get_track_processors(track.id):
                targets.append((proc.id, proc.name))

            for proc_id, proc_name in targets:
                params: dict[str, dict] = {}
                for param in controller.parameters.get_processor_parameters(proc_id):
                    params[param.name] = {
                        "automatable": bool(getattr(param, "automatable", True)),
                        "value": controller.parameters.get_parameter_value(proc_id, param.id),
                        "min_domain_value": getattr(param, "min_domain_value", 0.0),
                        "max_domain_value": getattr(param, "max_domain_value", 1.0),
                    }
                result[proc_name] = params
    finally:
        if own:
            close_controller(controller)

    return result


@contextlib.contextmanager
def _connection(address: str, controller: Any = None):
    """A controller for one piece of work: the caller's if it passed one (then
    it stays theirs to close), otherwise a new one closed afterwards.

    The agent passes its own so that reading what a request names and setting it
    share one connection -- each construction builds a dozen sub-controllers,
    makes an RPC and starts a notification thread.
    """
    if controller is not None:
        yield controller
        return
    controller = _controller(address)
    try:
        yield controller
    finally:
        close_controller(controller)


def set_live_parameter(
    processor: str, parameter: str, value: float,
    address: str = DEFAULT_GRPC_ADDRESS, controller: Any = None,
) -> None:
    """Set one parameter of a running Sushi, by processor and parameter name,
    to a *normalised* (0.0-1.0) value, and return once Sushi holds it.

    Names, not ids, as everywhere here: the ids are looked up on the same
    connection that sets the value. An unknown name is Sushi's refusal
    (elkpy raises `SushiNotFoundError`) and is left to propagate, because a
    caller that wants it refused before this runs has `read_live_parameter`.
    Raises `LiveError` if Sushi reports an error or does not confirm.

    **Then the value is read back until Sushi holds it** (#270), as a
    pedal's sets are (`set_live_parameters`, `_until_held`): on a real Sushi
    1.3.0 its answer came before it held the value (#269's CI run), so a
    read straight after, the page's `/live`, a live switch's check or a
    Save, could find the value from before. The value it held before the set
    is read first: a read back that is the value asked, or one that is no
    longer the value from before (a parameter Sushi holds at a step or a
    clamp next to the one asked, `_holds_value`), is held. One still at the
    value from before within `HELD_TIMEOUT` is sent once more, and is
    `LiveError` if it is still not held after that.

    Unverified against a live Sushi when written: `get_processor_id` is used
    by `push` and `get_parameter_id` / `set_parameter_value` are read from
    elkpy 1.3.0's source, not run. The read-back is shown against stand-ins
    only (`tests/test_live_set.py`).
    """
    with _connection(address, controller) as c:
        proc_id = c.audio_graph.get_processor_id(processor)
        param_id = c.parameters.get_parameter_id(proc_id, parameter)
        value = float(value)
        margin = _unchanged_margin(c, proc_id, param_id)
        before = _value_now(c, proc_id, param_id)
        _wait(c.parameters.set_parameter_value(proc_id, param_id, value), strict=True,
              applied=lambda: _holds_value(c, proc_id, param_id, value, before, margin))
        _until_held(c, [(proc_id, param_id, value)], {(proc_id, param_id): (processor, parameter)},
                    before={(proc_id, param_id): before}, margins={(proc_id, param_id): margin},
                    timeout=HELD_TIMEOUT, poll=HELD_POLL)


# How long a page's set (`set_live_parameter`) is read back for Sushi to hold
# it, before it is sent once more, and again before giving up (#270); and how
# often it is read. The pedal's own are below.
HELD_TIMEOUT = 0.25
HELD_POLL = 0.002


# How often a pedal's sets look for Sushi's confirmation (#267). `_wait`'s
# own 20 ms is for a page's change, which waits on nothing after it; a
# pedal's next value waits on this one, so a sweep would be held to one set
# per 20 ms by the poll alone.
PEDAL_CONFIRM_POLL = 0.001
# Where `set_live_parameters` keeps the ids it looked up, on the connection.
PEDAL_IDS = "_sushi_rig_pedal_ids"
# How long `set_live_parameters` reads a set back for Sushi to hold it, before
# sending it once more, and again before giving up (#267's CI run).
PEDAL_HELD_TIMEOUT = 0.25


def set_live_parameters(
    changes: list[tuple[str, str, float]],
    address: str = DEFAULT_GRPC_ADDRESS, controller: Any = None,
) -> None:
    """Set several parameters of a running Sushi together, each
    `(processor, parameter, normalised value)`, in the order given (#267: a
    blend's two sends' gains, the heel channel's first). Every id is looked
    up first (once a connection), then every set is sent, then each is confirmed as
    `set_live_parameter` confirms one (strictly, read back when Sushi's
    notice is late), polled every `PEDAL_CONFIRM_POLL`: so the sets reach
    Sushi back to back, not a confirmation apart. `LiveError` as there, for
    the first that fails; the others were sent and may have been applied.

    **Then each value is read back until Sushi holds it** (#267's CI run, a
    real Sushi 1.3.0: read straight after this returned, the first send
    still had its old gain and the second its new one). Sushi's answer, and
    elkpy's confirmation where Sushi gives one, are not the value applied:
    `_wait` returns at once on an answer that is not an async response (no
    `is_set`), and reads back only when a notice is late, never when it has
    come. With the two reads made heel first, the toe's new value and the
    heel's old one say, most likely, that both sets landed between the
    reads, after this had returned (a set dropped is covered too). So a set is done when `get_parameter_value` gives it back
    (`_holds_value`), polled every `PEDAL_CONFIRM_POLL`; one not held
    within `PEDAL_HELD_TIMEOUT` is sent once more, and one still not held
    after that is `LiveError`, naming it, so the pedal's task says so and
    never takes a send left at its old gain for done.

    The ids are kept on the connection (`PEDAL_IDS`), so a pedal's task,
    which holds one connection for as long as the pedal moves, looks its
    sends up once: two RPCs a set where it was four. A connection is
    never kept past a switch or a restart (the task ends with the
    listener's generation), and a channel's send is the compiler's, never
    removed live (`protected_processor`), so its id holds for the
    connection's life. A right send is added live by a pan (#141,
    `add_live_right_send`), and taken off again only by that add's own
    cleanup, before it was ever set here; a pedal whose mapping in the file
    does not drive it is not served live on a rig that has one (the agent's
    `assignment_not_live`), so no pedal's task looks up one that goes away.

    Not run against a real Sushi: against tool/spikes/blend_curve/'s
    stand-in gRPC server only."""
    with _connection(address, controller) as c:
        known = getattr(c, PEDAL_IDS, None)
        if not isinstance(known, dict):
            known = {}
            try:
                setattr(c, PEDAL_IDS, known)
            except AttributeError:
                pass  # a controller that takes no attributes: looked up each time
        ids = []
        for processor, parameter, value in changes:
            key = (processor, parameter)
            if key not in known:
                proc_id = c.audio_graph.get_processor_id(processor)
                known[key] = (proc_id, c.parameters.get_parameter_id(proc_id, parameter))
            ids.append((*known[key], float(value)))
        sent = [(c.parameters.set_parameter_value(proc_id, param_id, value), proc_id, param_id, value)
                for proc_id, param_id, value in ids]
        for response, proc_id, param_id, value in sent:
            _wait(response, strict=True, interval=PEDAL_CONFIRM_POLL,
                  applied=lambda p=proc_id, q=param_id, v=value: _holds_value(c, p, q, v))
        names = {(proc_id, param_id): key for key, (proc_id, param_id) in known.items()}
        _until_held(c, ids, names, timeout=PEDAL_HELD_TIMEOUT, poll=PEDAL_CONFIRM_POLL)


def _value_now(c, proc_id: int, param_id: int) -> float | None:
    """The value a parameter holds, or None if it cannot be read."""
    try:
        return float(c.parameters.get_parameter_value(proc_id, param_id))
    except Exception:  # noqa: BLE001 -- a reading that fails says nothing
        return None


def _until_held(
    c, sets: list[tuple[int, int, float]], names: dict[tuple[int, int], tuple[str, str]],
    *, timeout: float, poll: float, before: dict[tuple[int, int], float | None] | None = None,
    margins: dict[tuple[int, int], float] | None = None,
) -> None:
    """Read each `(processor id, parameter id, value)` already sent back
    until Sushi holds it (`_holds_value`, with the value from `before` where
    the caller read one), every `poll`. Those not held within `timeout` are
    sent once more, in the order given, and read back again; any still not
    held then is `LiveError`, naming them by `names`. Shared by a page's set
    (#270) and a pedal's (#267): Sushi's answer to a set comes before it
    holds the value, so neither is done until a read shows it. `margins`
    is each parameter's `_unchanged_margin`, where the caller read one."""
    before = before or {}
    margins = margins or {}

    def holds(p: int, q: int, v: float) -> bool | None:
        return _holds_value(c, p, q, v, before.get((p, q)), margins.get((p, q), UNCHANGED))

    def resend(p: int, q: int, v: float) -> None:
        _wait(c.parameters.set_parameter_value(p, q, v), strict=True, interval=poll,
              applied=lambda: holds(p, q, v))

    pending = _not_held(sets, lambda s: holds(*s), resend=lambda s: resend(*s), timeout=timeout, poll=poll)
    if pending:
        said = ", ".join(f"{'/'.join(names.get((p, q), (str(p), str(q))))} at {v:g}" for p, q, v in pending)
        raise LiveNotHeld(f"Sushi does not hold {said}: set twice, and read back for {2 * timeout:g}s, "
                        f"so it may or may not be applied yet: read /live")


def _not_held(sets: list, holds: Callable[[Any], bool | None], *, resend: Callable[[Any], None],
              timeout: float, poll: float) -> list:
    """The sets already sent that Sushi still does not hold: each read back
    (`holds`, a reading that fails or cannot tell taken as not held) every
    `poll` until it is held; those not held within `timeout` sent once more
    (`resend`), in the order given, and read back again. Empty when every
    one is held. The read-back of a page's parameter set and a pedal's
    (`_until_held`) and of a bypass (`set_live_bypass`): Sushi 1.3.0's answer
    to a command can come before it holds the change."""
    pending = list(sets)
    for attempt in (1, 2):
        deadline = time.monotonic() + timeout
        while True:
            pending = [one for one in pending if not _read_back(lambda: holds(one))]
            if not pending or time.monotonic() > deadline:
                break
            time.sleep(poll)
        if not pending:
            return []
        if attempt == 1:
            for one in pending:  # in the order given, as the first time
                resend(one)
    return pending


def set_live_bypass(
    processor: str, bypassed: bool,
    address: str = DEFAULT_GRPC_ADDRESS, controller: Any = None,
) -> None:
    """Bypass or un-bypass one processor of a running Sushi, by name, and
    return once Sushi holds it.

    Not for a track: a track's bypass cascades to every processor on it (see
    `capture`), which is a different operation from switching one pedal.
    Raises `LiveError` if Sushi reports an error or does not confirm.

    **Then the state is read back until Sushi holds it**, as a parameter's
    set is (#270, `_not_held`): on a real Sushi 1.3.0 a channel's send, read
    the moment Sushi had answered its bypass, still had the state from
    before in 18 to 28 of 40 (the internal gain and passthrough plugins in
    none). A bypass is a state, on or off, so held is exactly the state
    asked. One not held within `HELD_TIMEOUT` is sent once more, and one
    still not held then is `LiveError`, naming it."""
    wanted = bool(bypassed)
    with _connection(address, controller) as c:
        proc_id = c.audio_graph.get_processor_id(processor)

        def holds(_=None) -> bool:
            return bool(c.audio_graph.get_processor_bypass_state(proc_id)) == wanted

        def send(_=None) -> None:
            _wait(c.audio_graph.set_processor_bypass_state(proc_id, wanted), strict=True,
                  interval=HELD_POLL, applied=holds)

        _wait(c.audio_graph.set_processor_bypass_state(proc_id, wanted), strict=True, applied=holds)
        if _not_held([proc_id], holds, resend=send, timeout=HELD_TIMEOUT, poll=HELD_POLL):
            state = "bypassed" if wanted else "not bypassed"
            raise LiveNotHeld(f"Sushi does not hold {processor} {state}: set twice, and read back for "
                            f"{2 * HELD_TIMEOUT:g}s, so it may or may not be applied yet: read /live")


# --------------------------------------------------------------------------- #
# A pedal's mapping, live (#210)
# --------------------------------------------------------------------------- #
#
# Read from elkpy 1.3.0's midicontroller.py and its sushi_rpc.proto. Shown on
# a real Sushi 1.3.0, on its dummy frontend (tests/test_cc_siblings_sushi.py):
# it honours ConnectCCToParameter and DisconnectCC on a running rig, and
# GetAllCCInputConnections lists what they leave. Read in its source, not
# run: a connection made so is the same route as a config's cc_mapping
# (both MidiDispatcher::connect_cc_to_parameter), so it drives the parameter
# as that would; no CC reaches a Sushi without MIDI in. The agent calls these only
# behind `Agent._midi_cc_live`, which reads the connections back and treats
# any failure as "plays after a restart", the answer it gave before.

# The proto's MidiChannel: DUMMY 0, MIDI_CH_1 1 .. MIDI_CH_16 16, OMNI 17. A
# cc_mapping's channel is the machine file's, from 0 (the pedal followed a
# mapping on channel 0 sending on the wire's channel 0, the laptop,
# 2026-11-23), or a string for any channel.
MIDI_CHANNEL_OMNI = 17


def midi_channel(channel: Any) -> int:
    """A cc_mapping's `channel` as the gRPC API's MidiChannel numbers it."""
    if isinstance(channel, int) and not isinstance(channel, bool) and 0 <= channel < 16:
        return channel + 1
    return MIDI_CHANNEL_OMNI


def _cc_ids(c, mapping: dict[str, Any]) -> tuple[int, int]:
    proc_id = c.audio_graph.get_processor_id(mapping["plugin_name"])
    return proc_id, c.parameters.get_parameter_id(proc_id, mapping["parameter_name"])


def connect_live_cc(mapping: dict[str, Any], address: str = DEFAULT_GRPC_ADDRESS, controller: Any = None) -> None:
    """Have the running Sushi map one CC as a config's `cc_mappings` entry
    (`rigfile.compile_midi`'s shape) would: elkpy's
    `MidiController.connect_cc_to_parameter`. Strict: `LiveError` if Sushi
    reports an error or does not confirm. Unverified: see above."""
    with _connection(address, controller) as c:
        proc_id, param_id = _cc_ids(c, mapping)
        _wait(c.midi_controller.connect_cc_to_parameter(
            proc_id, param_id, midi_channel(mapping.get("channel")), int(mapping.get("port", 0)),
            int(mapping["cc_number"]), float(mapping["min_range"]), float(mapping["max_range"]),
            mapping.get("mode") == "relative"), strict=True,
            applied=lambda: _holds_cc(c, proc_id, param_id, mapping))


def disconnect_live_cc(mapping: dict[str, Any], address: str = DEFAULT_GRPC_ADDRESS,
                       controller: Any = None) -> None:
    """Take one CC mapping off the running Sushi: elkpy's
    `MidiController.disconnect_cc`, with the mapping's own values. Strict, as
    `connect_live_cc`. Unverified: see above.

    Sushi 1.3.0 takes off with it every other mapping of the processor on
    that input, CC and channel, whatever the parameter (#425, shown by
    test_cc_siblings_sushi.py): the confirmation here is of this mapping
    alone, and `Agent._midi_cc_live` connects the others again."""
    with _connection(address, controller) as c:
        proc_id, param_id = _cc_ids(c, mapping)
        _wait(c.midi_controller.disconnect_cc(
            proc_id, param_id, midi_channel(mapping.get("channel")), int(mapping.get("port", 0)),
            int(mapping["cc_number"]), float(mapping["min_range"]), float(mapping["max_range"]),
            mapping.get("mode") == "relative"), strict=True,
            applied=lambda: _negate(_holds_cc(c, proc_id, param_id, mapping)))


def read_live_cc(address: str = DEFAULT_GRPC_ADDRESS, controller: Any = None) -> list[dict[str, Any]]:
    """Every CC mapping the running Sushi holds, as `{plugin_name,
    parameter_name, channel, port, cc_number, min_range, max_range, mode}` in
    the cc_mappings' own terms
    (the channel from 0, or "all"): what `Agent._midi_cc_live` checks a live
    mapping against. A processor or parameter it cannot name is said by its
    ids. Unverified: see above."""
    with _connection(address, controller) as c:
        names: dict[int, str] = {}
        for track in c.audio_graph.get_all_tracks():
            names[track.id] = track.name
            for processor in c.audio_graph.get_track_processors(track.id):
                names[processor.id] = processor.name
        out = []
        for connection in c.midi_controller.get_all_cc_input_connections() or []:
            parameters = {}
            try:
                parameters = {p.id: p.name for p in c.parameters.get_processor_parameters(connection.processor_id)}
            except Exception:  # noqa: BLE001 -- said by id instead
                pass
            channel = connection.channel
            out.append({
                "plugin_name": names.get(connection.processor_id, f"processor {connection.processor_id}"),
                "parameter_name": parameters.get(connection.parameter_id, f"parameter {connection.parameter_id}"),
                "channel": channel - 1 if 1 <= channel <= 16 else "all",
                "port": connection.port, "cc_number": connection.cc_number,
                # As Sushi lists them: whole numbers on 1.3.0, so 0.25 reads
                # 0 (`cc_range_reads_as`, which compares them).
                "min_range": float(connection.min_range), "max_range": float(connection.max_range),
                "mode": "relative" if connection.relative_mode else "absolute",
            })
        return out


def _walk_chains(controller) -> tuple[dict[str, list[str]], dict[str, int]]:
    """`({track: [processor names in chain order]}, {name: id})` for every
    track and processor: one call for the tracks and one per track, however many
    parameters anything has. What the targeted reads below start from."""
    chains: dict[str, list[str]] = {}
    ids: dict[str, int] = {}
    for track in controller.audio_graph.get_all_tracks():
        ids[track.name] = track.id
        procs = list(controller.audio_graph.get_track_processors(track.id))
        chains[track.name] = [proc.name for proc in procs]
        for proc in procs:
            ids[proc.name] = proc.id
    return chains, ids


def read_live_parameter(
    processor: str, parameter: str,
    address: str = DEFAULT_GRPC_ADDRESS, controller: Any = None,
) -> dict[str, Any]:
    """What a request to set one parameter needs to be decided, without walking
    the rig's parameters:

        {"chains": {track: [processors]},
         "ids": {processor: id},
         "parameters": {name: {"automatable": bool, "min": float, "max": float}} | None,
         "value": float | None}

    `parameters` is that one processor's (a track counts: it has gain and pan)
    and is None if the rig has no such processor; `value` is the named
    parameter's current normalised value, and is None unless it exists and is
    automatable. The cost is the tracks, the processor's parameter listing and
    one value, not every value of every processor as `get_live_parameter_info`.
    `ids` (the walk's) and each parameter's `min` and `max` (its range, which
    Sushi normalises over; left out where Sushi gives none) cost nothing more:
    they are what the agent holds a profile's limit with (#178, limits.py).
    """
    with _connection(address, controller) as c:
        chains, ids = _walk_chains(c)
        reading: dict[str, Any] = {"chains": chains, "ids": dict(ids), "parameters": None, "value": None}
        if processor in ids:
            infos = {
                info.name: info
                for info in c.parameters.get_processor_parameters(ids[processor])
            }

            def described(info: Any) -> dict[str, Any]:
                out: dict[str, Any] = {"automatable": bool(getattr(info, "automatable", True))}
                lo, hi = getattr(info, "min_domain_value", None), getattr(info, "max_domain_value", None)
                if all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in (lo, hi)):
                    out.update(min=float(lo), max=float(hi))
                return out

            reading["parameters"] = {name: described(info) for name, info in infos.items()}
            info = infos.get(parameter)
            if info is not None and reading["parameters"][parameter]["automatable"]:
                reading["value"] = c.parameters.get_parameter_value(ids[processor], info.id)
        return reading


def find_tuner(controller: Any) -> tuple[int, int] | None:
    """`(processor id, FREQ's parameter id)` of the guitar's tuner (#58) on
    the running rig, or None when it has none: the tuner's track, then the
    tuner on it, then its `FREQ`. A handful of calls, made once a second by
    the agent's reader (`tuner.TunerReader`), never per read."""
    from .rigfile import TUNER, TUNER_FREQ, TUNER_TRACK

    track = next((t for t in controller.audio_graph.get_all_tracks() if t.name == TUNER_TRACK), None)
    if track is None:
        return None
    proc = next((p for p in controller.audio_graph.get_track_processors(track.id) if p.name == TUNER), None)
    if proc is None:
        return None
    freq = next((p for p in controller.parameters.get_processor_parameters(proc.id) if p.name == TUNER_FREQ), None)
    return None if freq is None else (proc.id, freq.id)


def read_tuner(controller: Any, ids: tuple[int, int]) -> float:
    """The tuner's `FREQ` in hertz, 0 for no note: one call. An output port,
    which Sushi lists as a parameter that is not automatable and reads from
    the plugin's buffer; `get_parameter_value_in_domain` is the real-world
    value (this module's docstring)."""
    processor, parameter = ids
    return float(controller.parameters.get_parameter_value_in_domain(processor, parameter))


def read_live_bypass(
    processor: str, address: str = DEFAULT_GRPC_ADDRESS, controller: Any = None
) -> dict[str, Any]:
    """`{"chains": ..., "bypassed": bool | None}`: the chains, and the named
    processor's bypass state (None for a track, an unknown name, or a state
    Sushi would not give). One bypass read.
    """
    with _connection(address, controller) as c:
        chains, ids = _walk_chains(c)
        bypassed = None
        if processor in ids and processor not in chains:
            state = _safe(c.audio_graph.get_processor_bypass_state, ids[processor])
            bypassed = None if state is None else bool(state)
        return {"chains": chains, "bypassed": bypassed}


class _ReadOnce:
    """A controller's sub-controller whose reads named in `once` are asked
    of Sushi once each, by their arguments, and answered again from what
    came back: `read_rig`'s, for the length of one read. Everything else
    goes straight through."""

    def __init__(self, inner: Any, once: tuple[str, ...]) -> None:
        self._inner = inner
        self._once = once
        self._kept: dict[tuple, Any] = {}

    def __getattr__(self, name: str) -> Any:
        found = getattr(self._inner, name)
        if name not in self._once:
            return found

        def read(*args: Any) -> Any:
            key = (name, *args)
            if key not in self._kept:
                self._kept[key] = found(*args)
            return self._kept[key]

        return read


class _ReadingOnce:
    """The controller `read_rig` hands `capture` and `get_live_parameter_info`
    (the agent's GET /live, which every open page polls once a second): the
    tracks, each track's chain, each processor's parameter list and each
    parameter's value are asked of Sushi once for the two of them, not once
    each. Both walk the whole rig, so the second walk asked every question
    the first had just asked: about half of a /live's Sushi calls, and most
    of the agent's CPU under a page's poll (measured with a stand-in Sushi
    on gRPC, 24 Dec). A value both report is now the same reading, where
    before the two could differ by the length of a walk."""

    def __init__(self, inner: Any) -> None:
        self._inner = inner
        self.audio_graph = _ReadOnce(inner.audio_graph, ("get_all_tracks", "get_track_processors"))
        self.parameters = _ReadOnce(inner.parameters, ("get_processor_parameters", "get_parameter_value"))

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)


def read_rig(address: str = DEFAULT_GRPC_ADDRESS, controller: Any = None) -> dict[str, Any]:
    """`capture`'s answer plus `"parameter_info"`, on one connection, each
    of Sushi's answers asked for once (`_ReadingOnce`)."""
    with _connection(address, controller) as c:
        once = _ReadingOnce(c)
        state = capture(address, once)
        state["parameter_info"] = get_live_parameter_info(address, once)
        return state


@dataclass(frozen=True)
class Move:
    """What a request to move a processor found and did, as data, so no caller
    has to read a sentence to learn how it went.

    `outcome` is one of:
      "planned"   -- found, and not already at that end of its chain; the
                     command is worked out and nothing has been sent
      "moved"     -- Sushi confirmed the command
      "unchanged" -- already at that end of its chain; nothing was sent
      "absent"    -- on no track; nothing was sent
      "protected" -- it is, or it would swap with, a channel's send or the
                     master's return (`protected_processor`); nothing was sent
    `chain` is the chain it was on before the move, in order (None if absent);
    `chains` is every track's, for a refusal to name; `why` says what is
    protected, for a "protected" move.
    """

    outcome: str
    processor: str
    direction: int
    chain: list[str] | None
    chains: dict[str, list[str]]
    # The ids `move_processor_on_track` takes, from the same walk the plan was
    # made on: (processor, track, before, add_to_back). Only a "planned" or
    # "moved" move has them. `then` is the commands after it, in order, when
    # a plugin and its copy to stereo move as one (`stereo.units`): the copy
    # goes where its plugin went, or a neighbour's copy where its plugin did.
    command: tuple[int, int, int, bool] | None = field(default=None, repr=False, compare=False)
    why: str | None = field(default=None, compare=False)
    then: tuple[tuple[int, int, int, bool], ...] = field(default=(), repr=False, compare=False)
    # With `then`: the command that puts the plugin back in front of its copy
    # if the copy's own command fails, so the two are never left apart, and
    # the names, for saying what state the chain is in if that fails too.
    back: tuple[int, int, int, bool] | None = field(default=None, repr=False, compare=False)
    unit: tuple[str, ...] = field(default=(), repr=False, compare=False)

    @property
    def message(self) -> str:
        """The move, said in a sentence."""
        if self.outcome == "absent":
            return f"no processor named {self.processor!r} on any track"
        if self.outcome == "unchanged":
            edge = "first" if self.direction < 0 else "last"
            return f"{self.processor} is already {edge} in the chain"
        where = "earlier" if self.direction < 0 else "later"
        if self.outcome == "protected":
            return f"{self.processor} cannot move {where}: {self.why}"
        if self.outcome == "planned":
            return f"{self.processor} would move {where}"
        # Deliberately says only what happened.
        return f"moved {self.processor} {where}"


def decide_move(
    chains: dict[str, list[str]], ids: dict[str, int], processor: str, direction: int,
    uids: dict[str, str | None] | None = None,
) -> Move:
    """The decision half of a move, pure: given the tracks and ids a walk found
    (`_walk_chains`), is `processor` absent, already at that end, protected, or
    to be moved -- and if so by which command. Nothing here talks to Sushi.

    A move is a swap with a neighbour, so it is "protected" when either is a
    send or a return (`protected_processor`, by name and, with `uids`, by the
    uid Sushi reports): a pedal moved behind its channel's send is not heard,
    and the send or return moved is the compiled routing broken (found by
    review; it was allowed).

    The swap is of units (`stereo.units`): a mono plugin and the copy to
    stereo after it move as one, and a neighbour with a copy is stepped past
    whole, so no move separates a plugin from its copy or puts anything
    between them. A copy asked to move by itself is protected, like a send.
    Moving a unit of two is two of Sushi's commands, sent in order: for the
    moment between them the right channel can be silent, or a stereo
    plugin's image folded, for one block or so.
    """
    track = next((t for t, chain in chains.items() if processor in chain), None)
    if track is None:
        return Move("absent", processor, direction, None, chains)
    chain = chains[track]
    uids = uids or {}
    grouped = stereo.units(chain, uids)
    index = next(i for i, unit in enumerate(grouped) if processor in unit)
    if grouped[index][0] != processor:
        # A copy to stereo, asked to move by itself: it goes with its plugin.
        return Move("protected", processor, direction, chain, chains,
                    why=f"{protected_processor(track, processor, uids.get(processor))}, which moves "
                        f"with {stereo.source_of(processor)!r}: move that instead")
    other = index + (-1 if direction < 0 else 1)
    if not 0 <= other < len(grouped):
        return Move("unchanged", processor, direction, chain, chains)
    for name in (processor, grouped[other][0]):
        why = protected_processor(track, name, uids.get(name))
        # A copy heading a unit is a stray: one with no plugin before it,
        # left by a two-command edit that failed half way and could not be
        # undone. Moving it is part of the repair, so it is allowed.
        if why and not stereo.is_copy(name, uids.get(name)):
            return Move("protected", processor, direction, chain, chains,
                        why=f"{why}, which stays where the compiler put it")
    # Each of this unit, in order, in front of the neighbour's head (up), or
    # in front of what follows the neighbour, or at the back (down): one swap.
    if direction < 0:
        ahead_of = grouped[other][0]
    else:
        ahead_of = grouped[other + 1][0] if other + 1 < len(grouped) else None
    unit = grouped[index]
    commands = tuple(
        (ids[name], ids[track], ids[ahead_of] if ahead_of else 0, ahead_of is None)
        for name in unit
    )
    back = (ids[unit[0]], ids[track], ids[unit[1]], False) if len(unit) > 1 else None
    return Move("planned", processor, direction, chain, chains, commands[0], then=commands[1:],
                back=back, unit=tuple(unit))


def plan_live_move(
    processor: str, direction: int,
    address: str = UNNAMED_ADDRESS, controller: Any = None, uids: bool = False,
) -> Move:
    """Walk the tracks once and decide (`decide_move`); sends nothing. A "planned"
    move is handed to `send_live_move` as it is, so the command sent is the one
    decided on, not one worked out again from a second walk.

    With `uids`, Sushi's session is read too (`session_uids`), so a send or
    return is known by its uid and not only its name: the agent asks for that.
    Without it the name rule alone applies, as `move_live_processor` uses it.
    """
    with _connection(address, controller) as c:
        chains, ids = _walk_chains(c)
        known = session_uids(c, _reread_at(address, controller)) if uids else None
        return decide_move(chains, ids, processor, direction, known)


def send_live_move(
    move: Move, address: str = DEFAULT_GRPC_ADDRESS, controller: Any = None,
) -> Move:
    """Send a "planned" move and return it as "moved" once Sushi confirms.
    Raises `LiveError` if Sushi reports an error or does not confirm (the move
    may or may not have happened), and `ValueError` for a move that was not
    planned -- sending is not something to do by guess.

    The ids are those of the walk the plan was made on. If the chain was
    rearranged since (a gRPC client of its own can move processors, and is
    not behind the agent's lock) Sushi still gets a well-formed command about the
    same processor, and either applies it or refuses it; it is not re-planned.
    """
    if move.outcome != "planned" or move.command is None:
        raise ValueError(f"only a planned move can be sent, not {move.outcome!r}")
    def send(c, command) -> None:
        processor_id, track_id, before_id, add_to_back = command
        response = c.audio_graph.move_processor_on_track(
            processor_id, track_id, track_id, before_id, add_to_back,
        )
        # Strict: "moved" is said only of a move Sushi confirmed, by its
        # notice or by the chain read back.
        _wait(response, strict=True,
              applied=lambda: _moved(c, processor_id, track_id, before_id, add_to_back))

    with _connection(address, controller) as c:
        send(c, move.command)
        for command in move.then:
            try:
                send(c, command)
            except Exception as exc:  # noqa: BLE001 -- put the plugin back, then say so
                head, copy = move.unit[0], move.unit[-1]
                # `move.back` puts the plugin in front of its copy wherever
                # the copy is: a copy's move that lands late has the two
                # moved together. Every state possible is said (#367).
                what = (f"its copy to stereo {copy!r} was not confirmed ({failure_words(exc)})"
                        if may_have_landed(exc) else f"not its copy to stereo {copy!r} ({failure_words(exc)})")
                ends = {
                    AS_BEFORE: PairEnd("nothing moved"),
                    "apart": PairEnd(
                        "the two are apart",
                        f", so the right channel is silent after {head!r} and {copy!r} folds what comes "
                        f"before it. A copy with no plugin before it can be moved or removed: move or remove "
                        f"{copy!r}, or restart the rig",
                        f"move or remove {copy!r}, or restart the rig"),
                    "together": PairEnd(f"{head!r} and its copy moved together"),
                }
                def end(copy_moved: bool, head_back: bool) -> str:
                    return "together" if copy_moved else AS_BEFORE if head_back else "apart"
                def fail(again: BaseException | None) -> LiveError:
                    return pair_failure(
                        f"moved {head!r} but {what}", exc, f"{head!r} was put back in front of it",
                        f"putting {head!r} back in front of it", again, end, ends)
                try:
                    send(c, move.back)
                except Exception as again:  # noqa: BLE001
                    raise fail(again) from again
                raise fail(None) from exc
    return replace(move, outcome="moved")


def move_live_processor(
    processor: str, direction: int,
    address: str = UNNAMED_ADDRESS, controller: Any = None,
) -> Move:
    """Move `processor` one step earlier (direction < 0) or later through its
    track's chain, and say what happened as a `Move`: one walk of the tracks,
    one decision on what that walk found, at most one command. Raises
    `LiveError` if Sushi reports an error or does not confirm, in which case
    the move may or may not have happened.

    Pedal order is a tonal decision, so this exists to let it be tried by ear
    rather than by editing yaml and relaunching. `emit` persists whatever order
    results, via the `tracks` key `capture` records.
    """
    with _connection(address, controller) as c:
        move = plan_live_move(processor, direction, address, c)
        return send_live_move(move, address, c) if move.outcome == "planned" else move


def _wait(
    response: Any, timeout: float | None = None, interval: float = 0.02, strict: bool = False,
    applied: Callable[[], bool | None] | None = None,
) -> None:
    """Poll a SushiCommandResponse until Sushi confirms the command.

    Lenient by default, for `push`, which builds a whole rig and carries on past
    a slow answer with a warning. With `strict`, a command Sushi reports as
    failed, or does not confirm within `timeout` (`CONFIRM_TIMEOUT`), raises
    `LiveError` instead: the live setters and `move_live_processor` use it, because
    their callers report the change as made. One not confirmed that a reading
    could not show unapplied is `LiveUncertain`: it may or may not have been.

    `applied` reads the change back from Sushi: True if Sushi holds it, False
    if it does not, None if the reading cannot tell (or fails). It is what
    decides a command whose notice has not come (#241, "A command's
    confirmation" above): looked at `READBACK_AFTER` in and every
    `READBACK_EVERY` after, a change Sushi holds is confirmed then, and at the
    deadline one it does not hold is "not applied" rather than "may or may
    not". A notice that says the command failed is still a failure, whatever
    a reading says.

    Not `.wait()` -- see the module docstring. `is_set()` is a plain attribute
    read on `asyncio.Event`, safe to poll from a thread other than the one
    running elkpy's event loop.
    """
    is_set = getattr(response, "is_set", None)
    if is_set is None:
        return
    if timeout is None:
        timeout = CONFIRM_TIMEOUT
    start = time.monotonic()
    deadline, look = start + timeout, start + READBACK_AFTER
    while not is_set():
        now = time.monotonic()
        if now > deadline:
            seen = _read_back(applied)
            if seen and not is_set():
                return
            if is_set():
                break
            if strict:
                if seen is False:
                    raise LiveError(
                        f"Sushi did not confirm the command within {timeout:g}s, and reading it "
                        "back shows it was not applied"
                    )
                raise LiveUncertain(
                    f"Sushi did not confirm the command within {timeout:g}s, so it "
                    "may or may not have been applied"
                )
            print(
                f"warning: command not confirmed within {timeout}s, continuing anyway",
                file=sys.stderr,
            )
            return
        if applied is not None and now >= look:
            look = now + READBACK_EVERY
            if _read_back(applied) and not is_set():
                return  # Sushi holds the change; its notice was lost
            continue  # the reading took time: look at the notice again first
        time.sleep(interval)
    if getattr(response, "error", False):
        if strict:
            raise LiveError("Sushi reported an error completing the command")
        print("warning: Sushi reported an error completing the command", file=sys.stderr)


# When a strict `_wait` with nothing heard yet first reads the change back,
# and how often after. A notice normally comes within milliseconds; a lost one
# then costs this, not `CONFIRM_TIMEOUT`.
READBACK_AFTER = 0.25
READBACK_EVERY = 0.25


def _read_back(applied: Callable[[], bool | None] | None) -> bool | None:
    """`applied()`, with a reading that fails taken as one that cannot tell."""
    if applied is None:
        return None
    try:
        return applied()
    except Exception:  # noqa: BLE001 -- a reading that fails says nothing either way
        return None


# -- what each strict command reads back (`_wait`'s `applied`) ------------- #
# Each answers True (Sushi holds the change), False (it does not) or None (the
# reading cannot tell). Read with the same calls the reads in this module use.

def _negate(seen: bool | None) -> bool | None:
    return None if seen is None else not seen


# How far apart two readings of a parameter must be to be two values: well
# above float32's step in 0..1 (about 6e-8), far below any change a page or a
# pedal makes. A reading that is not a change is the same float every time.
UNCHANGED = 1e-6

# How many of float32's steps, at the far end of a parameter's domain, a
# normalised value may move on its way through Sushi (#359's review): Sushi
# holds a parameter as a float32 value in its domain, so a normalised value
# sent comes back as the domain value nearest it, normalised again. Within
# half a step each way, and a step more for the arithmetic either side.
ROUNDING_STEPS = 4


def _float32_step(x: float) -> float:
    """The gap between float32 values near `x`: 2**-23 of the power of two
    at or below |x|, and float32's smallest step of all (a subnormal's) at
    zero."""
    x = abs(float(x))
    if x == 0.0 or not math.isfinite(x):
        return math.ldexp(1.0, -149) if x == 0.0 else math.inf
    return math.ldexp(1.0, math.frexp(x)[1] - 24)


def _unchanged_margin(c, proc_id: int, param_id: int) -> float:
    """How far apart two normalised values of this parameter must be to be
    two values Sushi can hold: `UNCHANGED`, or more for a domain far from
    zero for its width (#359's review). A normalised value is held as the
    float32 domain value nearest it, whose step is that of the domain's far
    end, `max(|min|, |max|)`; normalised, the step is that over the width,
    and the margin `ROUNDING_STEPS` of them. On [990, 1000] the step is
    about 6e-6, so a value worked out outside Sushi that only becomes the
    value held after that round trip differs from it by more than
    `UNCHANGED`, and would be read as a change not yet held
    (`_holds_value`), the route's 502. On [0, 1], as on any domain whose far
    end is within twice its width of zero, the margin is under `UNCHANGED`,
    which stands.

    Read with `get_parameter_info` (one call); a domain that cannot be read,
    or is empty, is `UNCHANGED`."""
    try:
        info = c.parameters.get_parameter_info(proc_id, param_id)
        low, high = float(info.min_domain_value), float(info.max_domain_value)
    except Exception:  # noqa: BLE001 -- no domain known: the plain margin
        return UNCHANGED
    width = abs(high - low)  # a domain written high to low is as wide
    if not (math.isfinite(width) and width > 0):
        return UNCHANGED
    return max(UNCHANGED, ROUNDING_STEPS * _float32_step(max(abs(low), abs(high))) / width)


def _holds_value(c, proc_id: int, param_id: int, value: float, before: float | None = None,
                 margin: float = UNCHANGED) -> bool | None:
    """Whether a parameter reads back as set: True, or None when the reading
    cannot say (it is never False: Sushi may hold a stepped or clamped
    parameter at a value next to the one asked).

    With `before`, the value it held before the set (`set_live_parameter`
    reads it), a set to a value other than that (by more than `margin`:
    `UNCHANGED`, or the parameter's `_unchanged_margin` where the caller read
    it, since the value asked has not been through Sushi's float32 round
    trip) is held once a reading is no longer it, by more than `UNCHANGED`:
    both are Sushi's own readings, so a change is any difference, and a
    margin there would take a set Sushi holds just past it for one not yet
    held (#359's second review): at the value asked, or at a step
    or clamp next to it. Not by `verify.TOLERANCE`, which would take a
    change smaller than it (0.5 to 0.504) for held on the first read, before
    Sushi held it (#358's review). A set to the value it already held is
    held at once. Without `before` (the pedal's sets, which read nothing
    first, or a reading before that failed), a reading within
    `verify.TOLERANCE` of the value asked (the switch's own check's margin:
    float32 on the wire) is held, so a pedal's change smaller than that can
    be taken for held before it is."""
    from .verify import TOLERANCE

    now = float(c.parameters.get_parameter_value(proc_id, param_id))
    if before is not None:
        if abs(value - before) <= margin or abs(now - before) > UNCHANGED:
            return True
        return None
    if abs(now - value) <= TOLERANCE:
        return True
    return None


def _on_track(c, track_id: int, *, name: str | None = None, processor_id: int | None = None) -> bool:
    """Whether the track holds a processor of that name, or that id."""
    for proc in c.audio_graph.get_track_processors(track_id):
        if (name is not None and proc.name == name) or (processor_id is not None and proc.id == processor_id):
            return True
    return False


def _moved(c, processor_id: int, track_id: int, before_id: int, add_to_back: bool) -> bool:
    """Whether the processor stands where the move put it: last, or just in
    front of `before_id`. A planned move always changes where it stands."""
    order = [proc.id for proc in c.audio_graph.get_track_processors(track_id)]
    if processor_id not in order:
        return False
    at = order.index(processor_id)
    if add_to_back:
        return at == len(order) - 1
    return at + 1 < len(order) and order[at + 1] == before_id


def _holds_cc(c, proc_id: int, param_id: int, mapping: dict[str, Any]) -> bool:
    """Whether Sushi holds a CC connection with the mapping's own values on
    that parameter, each range end as Sushi reads it back
    (`cc_range_reads_as`)."""
    for held in c.midi_controller.get_cc_input_connections_for_processor(proc_id) or []:
        if (held.parameter_id == param_id
                and held.channel == midi_channel(mapping.get("channel"))
                and held.port == int(mapping.get("port", 0))
                and held.cc_number == int(mapping["cc_number"])
                and cc_range_reads_as(float(mapping["min_range"]), float(held.min_range))
                and cc_range_reads_as(float(mapping["max_range"]), float(held.max_range))
                and bool(held.relative_mode) == (mapping.get("mode") == "relative")):
            return True
    return False


# How far a CC range read back may be from the one sent: float32 holds a
# range to about 1e-7 of its size.
CC_READ_TOLERANCE = 1e-5


def cc_range_reads_as(sent: float, read: float) -> bool:
    """Whether a CC mapping's range end that Sushi lists (`read`) is the one
    sent (`sent`): within `CC_READ_TOLERANCE`, or the whole number Sushi
    1.3.0 reports for it. Pure.

    Sushi 1.3.0 plays a mapping's ranges as floats (midi_dispatcher.cpp:122)
    but lists them as whole numbers: `populate_cc_connection` copies each
    through `static_cast<int>` (src/engine/controller/midi_controller.cpp:59-60),
    into `control::MidiCCConnection`'s int fields, and 1.4.0 still does. So
    GetAllCCInputConnections and GetCCInputConnectionsForProcessor give 0.25
    as 0 and 1 as 1, and a mapping with a fractional end, a volume pedal's
    always, never read back as itself and was taken for "not there"
    (observed: the real Sushi 1.3.0 binary, a config's 0.25-0.75 mapping
    and a live one at 0.3-0.6, each listed as 0 and 0, 2026-12-08). A range
    read back confirms its whole part and no more: two mappings on one CC
    and parameter whose ends share whole parts cannot be told apart by it.
    SaveSession's `midi_state` carries the floats, but on the same binary its
    answer mostly failed to parse ("Exception deserializing response!": 30
    of 30 calls over 10 starts, one run's parsed), so it is no way round."""
    return abs(read - sent) <= CC_READ_TOLERANCE or read == math.trunc(sent)


_PLUGIN_TYPE_NAMES = {"internal": "INTERNAL", "vst2x": "VST2X", "vst3x": "VST3X", "lv2": "LV2"}


def push(rig, address: str = DEFAULT_GRPC_ADDRESS) -> None:
    """Build the rig's tracks and processors in a running Sushi.

    Uses `create_processor_on_track`'s real elkpy 1.2.0 keyword names
    (`processor_type`, `before_processor`) — the brief's own reference
    (`plugin_type`, `before_processor_id`) is for a different elkpy release.
    """
    from elkpy import sushi_info_types as info

    problems = rig.validate()
    if problems:
        sys.exit("rig spec invalid:\n  " + "\n  ".join(problems))

    controller = _controller(address)
    try:
        for track in rig.tracks:
            response = controller.audio_graph.create_track(track.name, track.channels)
            _wait(response)
            track_id = controller.audio_graph.get_processor_id(track.name)
            print(f"track {track.name!r} -> id {track_id}")

            for plugin in track.plugins:
                plugin_type = getattr(info.PluginType, _PLUGIN_TYPE_NAMES[plugin.type])
                response = controller.audio_graph.create_processor_on_track(
                    name=plugin.name,
                    uid=plugin.uid or "",
                    path=plugin.path or plugin.uri or "",
                    processor_type=plugin_type,
                    track_id=track_id,
                    before_processor=track_id,
                    add_to_back=True,
                )
                _wait(response)
                print(f"  + {plugin.name!r} ({plugin.uri or plugin.path})")
    finally:
        close_controller(controller)


# --------------------------------------------------------------------------- #
# Adding and removing a processor (#32), for the agent's /live/add and
# /live/remove. The decisions -- where it goes, what may be removed, whether the
# read-back confirms it -- are the agent's (`agent.check_add`, `check_remove`,
# `confirm_chain`), and pure; these only read and send.
#
# NOT RUN AGAINST A LIVE SUSHI. No Sushi was available when they were written
# (2026-11-02). The calls are read from elkpy 1.3.0's installed source:
#
#   AudioGraphController.create_processor_on_track(
#       self, name: str, uid: str, path: str,
#       processor_type: info_types.PluginType, track_id: int,
#       before_processor: int, add_to_back: bool) -> SushiCommandResponse
#   AudioGraphController.delete_processor_from_track(
#       self, processor: int, track: int) -> SushiCommandResponse
#   SessionController.get_session(self)   # the SaveSession RPC: a SessionState
#
# `push` already calls `create_processor_on_track` with these keyword names
# (written against elkpy 1.2.0, where they are the same). PluginType.LV2 is 4
# in `sushi_info_types`. What is unverified: that Sushi 1.3.0 places a new
# processor as `before_processor` says when `add_to_back` is false, that the
# chain read straight after the confirmation already shows the change, and that
# SaveSession's `PluginClass.path` holds an LV2 plugin's URI. That last is
# inferred: the create request's field is also `path`, which elkpy documents as
# "the path to the processor library (for vst2 or vst3 processors) or the URI
# of an installed lv2 plugin", and a saved session must be able to recreate
# what it saved. Sushi 1.3.0's own source was not read for it.
# --------------------------------------------------------------------------- #

def protected_processor(track: str, processor: str, uid: str | None = None) -> str | None:
    """What makes `processor` on `track` the compiler's, or None: one rule for
    the agent's add, remove and move, and `move_live_processor`.

    A channel's send is `<track>_send` (`rigfile.SEND_SUFFIX`) or any processor
    Sushi reports with the send's uid; the master's return is `master_return`
    on `master`, or the return's uid. The uid is the stronger of the two -- a
    send renamed by hand is still the send -- and the name serves where no uid
    was read. The master's limiter (#137) is `master_limiter` on `master`, by
    name alone: it is an LV2 plugin, whose uid is its URI, and a player may
    put the same plugin anywhere else. The guitar's tuner (#58) is
    `guitar_tuner` on `tuner`, the same way. Pure.
    """
    # Here, not at the top: rigfile imports save, which imports this module.
    from .rigfile import MASTER, RETURN, RETURN_UID

    if is_send(track, processor, uid):
        return f"{processor!r} is {track!r}'s send"
    if track == MASTER and processor == RETURN:
        return f"{processor!r} is the master's return"
    if uid == RETURN_UID:
        # The master's, or a recording group's (#400), on its group's track.
        return f"{processor!r} is a return" if processor != RETURN else f"{processor!r} is the master's return"
    if is_limiter(track, processor):
        return f"{processor!r} is the master's limiter"
    if stereo.is_copy(processor, uid):
        # The compiler's copy to stereo after a mono plugin (stereo.py): it
        # goes, moves and is removed with its plugin, never on its own.
        return f"{processor!r} is {stereo.source_of(processor)!r}'s copy to stereo"
    if is_tuner(track, processor):
        return f"{processor!r} is the guitar's tuner"
    return None


def is_tuner(track: str, processor: str) -> bool:
    """Whether `processor` on `track` is the guitar's tuner (#58), the
    compiler's, on its own track: by name, as the limiter is."""
    from .rigfile import TUNER, TUNER_TRACK

    return track == TUNER_TRACK and processor == TUNER


def is_send(track: str, processor: str, uid: str | None = None) -> bool:
    """Whether `processor` on `track` is one of the channel's sends: what an
    add goes in front of, and `protected_processor`'s send half, so the two
    cannot disagree about which processor is a send. A panned channel's right
    send (`<track>_send_r`, #141) is one too."""
    from .rigfile import RIGHT_SEND_SUFFIX, SEND_SUFFIX, SEND_UID

    return uid == SEND_UID or processor in (track + SEND_SUFFIX, track + RIGHT_SEND_SUFFIX)


def is_limiter(track: str, processor: str) -> bool:
    """Whether `processor` on `track` is the master's limiter (#137), which
    stays last on the master as a send stays last on its channel."""
    from .rigfile import LIMITER, MASTER

    return track == MASTER and processor == LIMITER


def is_tail(track: str, processor: str, uid: str | None = None) -> bool:
    """Whether `processor` is what ends its track's chain and stays there: a
    channel's send, or the master's limiter. What an add with no place goes
    in front of, and what nothing may be added after."""
    return is_send(track, processor, uid) or is_limiter(track, processor)


def read_live_chains(
    address: str = UNNAMED_ADDRESS, controller: Any = None, uids: bool = False,
) -> dict[str, Any]:
    """`{"chains": {track: [processor names]}, "ids": {name: id}}`, from one
    walk of the tracks (`_walk_chains`), and with `uids` `"uids": {name: uid}`
    from Sushi's session (`session_uids`): what an add is decided on, which
    needs to know the send; and, without it, the read-back that confirms an
    add or a remove."""
    with _connection(address, controller) as c:
        chains, ids = _walk_chains(c)
        reading: dict[str, Any] = {"chains": chains, "ids": ids}
        if uids:
            reading["uids"] = session_uids(c, _reread_at(address, controller))
        return reading


# Sushi 1.3.0 without its OSC frontend (`-d`, the dummy frontend, or
# `--no-osc`) answers SaveSession with an OSC state whose one bool,
# `enable_all_processor_outputs`, it never set: `SessionController::
# _save_osc_state` returns a `control::OscState` it did not initialise when
# there is no OSC frontend (src/engine/controller/session_controller.cpp,
# include/sushi/control_interface.h). Whatever byte was there is sent as the
# bool, and one of 0x80 or more is not a varint that ends: Python's protobuf
# refuses the whole reply ("Wire format was corrupt", gRPC INTERNAL
# "Exception deserializing response!"). Seen here on the test Sushi, one run
# in forty and then every run after a restart of the machine. The rig runs
# Sushi on JACK with OSC (`rig.py`), where the bool is set; this is for a
# Sushi run without it, as the tests and `verify` run one. Nothing here reads
# the OSC state, so the reply is decoded again without field 3.
SAVE_SESSION = "/sushi_rpc.SessionController/SaveSession"
SESSION_OSC_STATE = 3  # `SessionState.osc_state`, elkpy's sushi_rpc.proto
SESSION_READ_DEADLINE = 10.0


def _undecodable(exc: BaseException) -> bool:
    """Whether `exc` is gRPC's for a reply it could not decode."""
    code = getattr(exc, "code", None)
    details = getattr(exc, "details", None)
    if not callable(code) or not callable(details):
        return False
    try:
        import grpc
    except ImportError:
        return False
    try:
        return code() == grpc.StatusCode.INTERNAL and "deserializ" in str(details() or "")
    except Exception:  # noqa: BLE001 -- an error that will not say is not this one
        return False


def _varint(raw: bytes, at: int) -> tuple[int, int]:
    value = shift = 0
    while True:
        if at >= len(raw) or shift > 63:
            raise ValueError("a varint that does not end")
        byte = raw[at]
        at += 1
        value |= (byte & 0x7F) << shift
        shift += 7
        if byte < 0x80:
            return value, at


def without_field(raw: bytes, number: int) -> bytes:
    """`raw`, a serialised message, with every top-level field `number` taken
    out, whatever is inside it. ValueError if `raw` is not one."""
    return _split_field(raw, number)[0]


def _split_field(raw: bytes, number: int) -> tuple[bytes, list[bytes]]:
    """`(raw without field number, [each such field's own bytes])`: for a
    length-delimited field its contents, for any other its value as sent."""
    kept = bytearray()
    taken: list[bytes] = []
    at = 0
    while at < len(raw):
        start = at
        key, at = _varint(raw, at)
        wire = key & 7
        body = at
        if wire == 0:
            _, at = _varint(raw, at)
        elif wire == 1:
            at += 8
        elif wire == 2:
            size, body = _varint(raw, at)
            at = body + size
        elif wire == 5:
            at += 4
        else:
            raise ValueError(f"wire type {wire}")
        if at > len(raw):
            raise ValueError("a field past the end")
        if key >> 3 != number:
            kept += raw[start:at]
        else:
            taken.append(bytes(raw[body:at]))
    return bytes(kept), taken


# Each OSC state dropped is said once per process, on stderr, for each value
# it came with: a rig's Sushi sending one would show in the agent's log.
_OSC_SAID: set[bytes] = set()


def _session_without_osc(address: str, read: Callable[[str], bytes] | None = None) -> Any:
    """Sushi's session, asked for again and decoded without its OSC state
    (`SESSION_OSC_STATE`). `read(address)` gives the reply's bytes (a call by
    name, with a deadline, as `GET_SUSHI_VERSION` is); the message class is
    the one elkpy registered, so this works whichever elkpy is installed.
    A reply still not decodable without it is `LiveError`, in plain words.
    Each OSC state dropped is said on stderr, once a process for each value
    (`_OSC_SAID`)."""
    from google.protobuf import descriptor_pool, message_factory
    from google.protobuf.message import DecodeError

    raw = (read or _raw_session)(address)
    kind = message_factory.GetMessageClass(descriptor_pool.Default().FindMessageTypeByName("sushi_rpc.SessionState"))
    try:
        kept, taken = _split_field(raw, SESSION_OSC_STATE)
        session = kind.FromString(kept)
    except (ValueError, DecodeError) as exc:
        raise LiveError(
            "Sushi's session could not be read: its reply cannot be decoded, "
            f"even without its OSC state ({exc})"
        ) from exc
    for value in taken:
        if value not in _OSC_SAID:
            _OSC_SAID.add(value)
            shown = value.hex(" ") or "empty"
            print(f"sushi-rig: Sushi's session came with an OSC state that cannot be decoded ({shown}); "
                  "read without it (live.SESSION_OSC_STATE)", file=sys.stderr, flush=True)
    return session


def _raw_session(address: str) -> bytes:
    import grpc

    channel = grpc.insecure_channel(address)
    try:
        ask = channel.unary_unary(SAVE_SESSION, request_serializer=lambda _: b"", response_deserializer=lambda raw: raw)
        return ask(None, timeout=SESSION_READ_DEADLINE)
    finally:
        channel.close()


def session_uids(controller, address: str | None = None) -> dict[str, str | None]:
    """`{processor name: uid or None}` for everything Sushi's session lists
    (`_session_plugins`, `address` as there)."""
    return {name: plugin["uid"] for name, plugin in _session_plugins(controller, address).items()}


def _session_plugins(controller, address: str | None = None) -> dict[str, dict[str, Any]]:
    """`{processor name: {"track", "uri", "uid", "type"}}` from Sushi's session,
    for every processor on a chain: the one walk of it, for the add, the
    remove and the web UI.

    The session is the only place Sushi's gRPC API says which plugin a running
    processor is: `ProcessorInfo` has an id, a label and a name, and nothing
    that names the plugin (elkpy 1.3.0's `sushi_rpc.proto`, `ProcessorInfo`).
    `SessionState.tracks[].processors[]` is a `PluginClass` with `name`, `uid`,
    `path` and `type`; its `uid` is how a send or return is known whatever it
    is called. A save of the whole session is heavier than any other read
    here, and is paid by the agent's add, remove and move, which are a
    person's gestures, and by the web UI when the processors on the rig
    change, never by a fader's stream of parameter changes. If Sushi 1.3.0
    does not answer SaveSession (unverified), those fail loudly (502) rather
    than fall back to names alone.

    A session whose OSC state cannot be decoded is read again without it,
    from `address` (`_session_without_osc`): see `SESSION_OSC_STATE`.
    """
    from elkpy import sushi_info_types as info

    plugins: dict[str, dict[str, Any]] = {}
    try:
        session = controller.session.get_session()
    except Exception as exc:
        if address is None or not _undecodable(exc):
            raise
        session = _session_without_osc(address)
    for track in getattr(session, "tracks", None) or []:
        for plugin in getattr(track, "processors", None) or []:
            try:
                kind = info.PluginType(plugin.type.type).name.lower()
            except (AttributeError, ValueError):
                kind = None
            plugins[plugin.name] = {
                "track": getattr(track, "name", None), "uri": plugin.path or None,
                "uid": plugin.uid or None, "type": kind,
            }
    return plugins


def read_live_plugins(address: str = UNNAMED_ADDRESS, controller: Any = None) -> dict[str, dict[str, Any]]:
    """`_session_plugins` on a connection: which plugin each processor is, so
    the web UI (#31) can show it with its profile. The UI asks when the
    processors or the rig change, not on every poll. Not run against a live
    Sushi, as for the add and the remove."""
    with _connection(address, controller) as c:
        return _session_plugins(c, _reread_at(address, controller))


def read_live_removal(
    processor: str, address: str = UNNAMED_ADDRESS, controller: Any = None,
) -> dict[str, Any]:
    """`{"chains", "ids", "uids", "plugin"}`: a walk, and for a processor found
    on a chain Sushi's session (`_session_plugins`): every processor's uid and
    this one's plugin class (None if the session does not list it). The
    session is read only when there is something to remove, so a refused
    request does not pay for it."""
    with _connection(address, controller) as c:
        chains, ids = _walk_chains(c)
        on_a_chain = any(processor in chain for chain in chains.values())
        plugins = _session_plugins(c, _reread_at(address, controller)) if on_a_chain else {}
        return {
            "chains": chains, "ids": ids,
            "uids": {name: plugin["uid"] for name, plugin in plugins.items()},
            "plugin": plugins.get(processor),
        }


def read_live_values(
    processor: str, address: str = DEFAULT_GRPC_ADDRESS, controller: Any = None,
) -> dict[str, Any]:
    """`{"parameters": {name: normalised value}, "bypassed": bool | None}`:
    one processor's automatable parameters and its bypass, read the way
    `capture` reads them (read-only parameters left out, a bypass Sushi will
    not give None). What a remove records just before it removes, so an undo
    can put the plugin back as it was, and what an add reads just after it
    adds, the plugin's defaults, so a save writes only the values that differ
    from them (#32). Its id is asked of Sushi by name (`get_processor_id`, as
    `set_live_parameter` asks it); an unknown name is Sushi's refusal and
    propagates. A program is not read: a plugin whose state is a program alone
    comes back at its default one. Not run against a live Sushi."""
    with _connection(address, controller) as c:
        proc_id = c.audio_graph.get_processor_id(processor)
        parameters = {
            info.name: c.parameters.get_parameter_value(proc_id, info.id)
            for info in c.parameters.get_processor_parameters(proc_id)
            if getattr(info, "automatable", True)
        }
        state = _safe(c.audio_graph.get_processor_bypass_state, proc_id)
        return {"parameters": parameters, "bypassed": None if state is None else bool(state)}


def add_live_processor(
    name: str, uri: str, track_id: int, before_id: int, add_to_back: bool,
    address: str = DEFAULT_GRPC_ADDRESS, controller: Any = None,
) -> None:
    """Create LV2 plugin `uri` as processor `name` on the track with `track_id`,
    in front of the processor with `before_id`, or at the back. Strict: raises
    `LiveError` if Sushi reports an error or does not confirm, in which case it
    may or may not have been created. Sushi looks the URI up on its own
    `LV2_PATH` (`plugins/`); a URI it cannot find is its refusal.

    `before_processor` is 0 when `add_to_back` is set, as `send_live_move`
    sends it: Sushi reads the position from `add_to_back` first.
    """
    from elkpy import sushi_info_types as info

    with _connection(address, controller) as c:
        response = c.audio_graph.create_processor_on_track(
            name=name, uid="", path=uri, processor_type=info.PluginType.LV2,
            track_id=track_id, before_processor=before_id, add_to_back=add_to_back,
        )
        _wait(response, strict=True, applied=lambda: _on_track(c, track_id, name=name))


def add_live_copy(
    name: str, track_id: int, before_id: int, add_to_back: bool,
    address: str = DEFAULT_GRPC_ADDRESS, controller: Any = None,
) -> None:
    """Create the compiler's copy to stereo (`stereo.COPY_UID`, an internal
    plugin) as processor `name`, placed as `add_live_processor` places one.
    Strict, as it is. Not run against a live Sushi: the internal type and an
    empty path are what `push` sends for the sends and returns."""
    from elkpy import sushi_info_types as info

    with _connection(address, controller) as c:
        response = c.audio_graph.create_processor_on_track(
            name=name, uid=stereo.COPY_UID, path="", processor_type=info.PluginType.INTERNAL,
            track_id=track_id, before_processor=before_id, add_to_back=add_to_back,
        )
        _wait(response, strict=True, applied=lambda: _on_track(c, track_id, name=name))


def remove_live_processor_named(
    name: str, track_id: int, address: str = DEFAULT_GRPC_ADDRESS, controller: Any = None,
) -> None:
    """Delete processor `name` from the track with `track_id`, its id asked
    of Sushi first (`get_processor_id`, as `push` asks a track's): for undoing
    an add, whose new processor's id no reading holds yet. Strict."""
    with _connection(address, controller) as c:
        processor_id = c.audio_graph.get_processor_id(name)
        _wait(c.audio_graph.delete_processor_from_track(processor_id, track_id), strict=True,
              applied=lambda: _negate(_on_track(c, track_id, processor_id=processor_id)))


def add_live_right_send(
    track: str, left_gain: float, right_gain: float, bypassed: bool,
    address: str = DEFAULT_GRPC_ADDRESS, controller: Any = None,
) -> None:
    """A channel at the centre panned live (#141): its right send added and
    its one send made the left. In order, on one connection: `<track>_send_r`
    created at the back of `track` (after the send), as `compile_rig` writes
    it, one channel wide from channel 1 to the master's return's 1, at
    `right_gain`, bypassed when the channel is muted; then the left send made
    one channel wide at `left_gain`. Each set is read back until held
    (`set_live_parameter`, `set_live_bypass`), the destination by reading
    the property. The caller holds the master down around it (the agent's
    dip): between the add and the left's narrowing the right side is heard
    twice.

    The right send goes where the left send goes, read off it before
    anything is added: the master's return, or a recording group's (#400).
    A left send whose destination cannot be read, or is empty, is refused
    with the channel as it was, rather than guessed at: the master's return
    would send a grouped channel's right half past its group.

    On any failure after the add, the right send is deleted again and the
    left send's channel count put back to what it read, so the channel is
    one send carrying both sides as before, and the failure is raised. If
    that fails too, `LiveDoubled` says so, both reasons in it: the channel
    may be heard twice on the right. A create Sushi refuses, or that reads
    back as not applied, leaves the channel as it was; one not confirmed
    that a reading cannot rule out is looked for again: taken off if it is
    there, a plain failure if it is not (as `_wait` takes a reading of not
    applied), and `LiveDoubled` if that look cannot tell (#368's review): it
    may yet land.

    Observed against Sushi 1.3.0 in dummy mode (2026-12-11): the add, the
    routing parameters and the destination read back as set; the sound of it
    is in rigfile's offline renders of the compiled two sends, not of this."""
    from elkpy import sushi_info_types as info

    from .rigfile import RIGHT_SEND_SUFFIX, SEND_SUFFIX, SEND_UID, send_channel

    left, right = track + SEND_SUFFIX, track + RIGHT_SEND_SUFFIX
    with _connection(address, controller) as c:
        track_id = c.audio_graph.get_track_id(track)
        left_id = c.audio_graph.get_processor_id(left)
        # Where the left send goes: the master's return, or a recording
        # group's (#400), which the right side must reach too.
        left_prop = next((p.id for p in c.parameters.get_processor_properties(left_id)
                          if p.name == "destination_name"), None)
        destination = c.parameters.get_property_value(left_id, left_prop) if left_prop is not None else None
        if not isinstance(destination, str) or not destination:
            raise LiveError(
                f"panning {track}: Sushi gives {left} no destination to read ({destination!r}), so where its "
                f"right side should go is not known: {track} is as it was, centred")
        count_id = c.parameters.get_parameter_id(left_id, "channel_count")
        count_before = c.parameters.get_parameter_value(left_id, count_id)
        response = c.audio_graph.create_processor_on_track(
            name=right, uid=SEND_UID, path="", processor_type=info.PluginType.INTERNAL,
            track_id=track_id, before_processor=0, add_to_back=True)
        try:
            _wait(response, strict=True, applied=lambda: _on_track(c, track_id, name=right))
        except LiveUncertain as exc:
            # Not confirmed, and the reading could not tell: it may be on
            # the track now, or land later. Taken off if it is there.
            try:
                there = _on_track(c, track_id, name=right)
                if there:
                    remove_live_processor_named(right, track_id, address, c)
            except Exception as again:  # noqa: BLE001 -- both said
                there, exc = None, LiveDoubled(f"{exc}; and looking for it, or taking it off, failed "
                                               f"({type(again).__name__}: {again})")
            if there:
                raise LiveError(f"panning {track}: Sushi did not confirm adding {right} in time, and it was "
                                f"taken off again: {track} is as it was") from exc
            if there is False:
                # Read as not there: not applied, as `_wait` takes a reading
                # of False at its deadline (#368's delta review).
                raise LiveError(f"panning {track}: Sushi did not confirm adding {right} in time, and reading "
                                f"the track shows it was not added: {track} is as it was") from exc
            raise LiveDoubled(
                f"panning {track}: adding {right}: {exc}: it may yet go on beside {left}, which still "
                f"carries both sides, and {track} would be heard twice on the right, so restart the rig") from exc
        try:
            right_id = c.audio_graph.get_processor_id(right)
            if bypassed:
                set_live_bypass(right, True, address, c)
            for parameter, value in (("channel_count", send_channel(1)), ("start_channel", send_channel(1)),
                                     ("dest_channel", send_channel(1)), ("gain", right_gain)):
                set_live_parameter(right, parameter, value, address, c)
            prop = next(p.id for p in c.parameters.get_processor_properties(right_id)
                        if p.name == "destination_name")
            _wait(c.parameters.set_property_value(right_id, prop, destination), strict=True,
                  applied=lambda: c.parameters.get_property_value(right_id, prop) == destination)
            set_live_parameter(left, "channel_count", send_channel(1), address, c)
            set_live_parameter(left, "gain", left_gain, address, c)
        except Exception as exc:
            try:
                remove_live_processor_named(right, track_id, address, c)
                set_live_parameter(left, "channel_count", count_before, address, c)
            except Exception as again:  # noqa: BLE001 -- both said
                raise LiveDoubled(
                    f"panning {track}: {type(exc).__name__}: {exc}; and taking the right send off again "
                    f"failed too ({type(again).__name__}: {again}): {track} may be heard twice on the "
                    "right, so restart the rig") from exc
            raise


def _destination_of(c, processor_id: int) -> tuple[int, Any]:
    """A send's `destination_name` property: its id, and what Sushi holds."""
    prop = next((p.id for p in c.parameters.get_processor_properties(processor_id)
                 if p.name == "destination_name"), None)
    if prop is None:
        raise LiveError(f"processor {processor_id} has no destination_name: it is not a send")
    return prop, c.parameters.get_property_value(processor_id, prop)


def move_live_sends(
    sends: list[str], destination: str, address: str = DEFAULT_GRPC_ADDRESS, controller: Any = None,
) -> None:
    """A channel moved to another recording group live (#400): its sends,
    `sends` (one, or a panned channel's two), pointed at `destination`, a
    group's return or the master's, each read back as the property, on one
    connection, as they play. A send already there is left; a muted one is
    pointed and stays muted.

    The read-back shows that Sushi ran the change, not that the send moved:
    `SendPlugin::set_property_value` stores the name whatever
    `_change_return_destination` found, and a name no return has leaves the
    send where it was with only a warning in Sushi's log (#400's review).
    Nothing over gRPC says which return a send writes into. So the caller
    makes sure `destination` is a return first (the agent's `move_group`
    step reads Sushi's session for its uid).

    What Sushi 1.3.0 does with it, from its source (elk-audio/sushi at the
    1.3.0 tag): gRPC's `ParameterControlService::SetPropertyValue` calls
    `ParameterController::set_property_value`, which posts a
    `PropertyChangeEvent`, an `EngineEvent` run on the event dispatcher's
    worker thread (`Worker::_worker`), not the audio thread. Its `execute`
    calls `SendPlugin::set_property_value`, then `_change_return_destination`:
    the return is looked up by name under `SendReturnFactory`'s mutex, and
    `_set_destination` takes the send off the old return's `_senders` and
    onto the new one's (a vector neither the audio thread nor anything but
    a return's destructor reads) and sets `_destination`, a plain pointer,
    not atomic and not behind a lock or an RT event. The audio thread reads
    `_destination` in `SendPlugin::process_audio` and writes into that
    return with `send_audio` under the return's own `SpinLock`. So the
    change is a one-block hard switch: a block goes wholly to one return or
    the other (both stay alive, and a pointer store is one write on x86-64
    and AArch64), formally a data race in C++ but nothing the audio thread
    can trip on. Both returns are on tracks after every channel's, so either
    takes the block in the same chunk: the master, which hears every group,
    does not change at all, and each group's stem is cut (measured in
    test_live_group_move_sushi.py). So the agent makes no move while a take
    records (`take_running`), and this is the whole move.

    A panned channel's sides are pointed a call apart (a few ms), so for a
    block or two one side is in each group: the master hears no difference.

    On a failure after a send was pointed, the sends pointed are put back,
    so the channel is in its group as before, and the failure is raised. If
    that fails too, `LiveError` says both, and that the channel's sides may
    be in either group until the rig is restarted."""
    if isinstance(sends, (str, bytes)) or not sends:
        raise TypeError(f"sends is a list of a channel's sends, not {sends!r}")
    with _connection(address, controller) as c:
        ids = {send: c.audio_graph.get_processor_id(send) for send in sends}
        props: dict[str, int] = {}
        before: dict[str, Any] = {}
        for send, proc_id in ids.items():
            props[send], before[send] = _destination_of(c, proc_id)

        def point(send: str, where: Any) -> None:
            proc_id, prop = ids[send], props[send]
            _wait(c.parameters.set_property_value(proc_id, prop, where), strict=True,
                  applied=lambda: c.parameters.get_property_value(proc_id, prop) == where)

        pointed: list[str] = []
        try:
            for send in sends:
                if before[send] != destination:
                    pointed.append(send)
                    point(send, destination)
        except Exception as exc:
            try:
                for send in pointed:
                    point(send, before[send])
            except Exception as again:  # noqa: BLE001 -- both said
                raise LiveError(
                    f"moving {', '.join(sends)} to {destination}: {type(exc).__name__}: {exc}; and putting "
                    f"them back failed too ({type(again).__name__}: {again}): the channel's sides may be in "
                    "either group until the rig is restarted") from exc
            raise


def remove_live_processor(
    processor_id: int, track_id: int,
    address: str = DEFAULT_GRPC_ADDRESS, controller: Any = None,
) -> None:
    """Delete the processor with `processor_id` from the track with `track_id`.
    Strict, as `add_live_processor`."""
    with _connection(address, controller) as c:
        _wait(c.audio_graph.delete_processor_from_track(processor_id, track_id), strict=True,
              applied=lambda: _negate(_on_track(c, track_id, processor_id=processor_id)))


# --------------------------------------------------------------------------- #
# A channel put in or taken out whole (#400, #190): `add_track` and
# `remove_track` steps of a live switch (`rigfile.diff`'s `add_tracks` and
# `remove_tracks`). Run against Sushi 1.3.0 on JACK, a channel playing beside
# them: tests/test_live_channels_sushi.py, in CI's rig container.
# --------------------------------------------------------------------------- #

# How long a send's bypass ramp is let run before what it fades is touched:
# `ramp.settle(block)`, the master dip's wait, passed in by the caller as
# `settle_s` (the agent: the block pw-top measured), else `ramp.SETTLE`
# (a 1024 block at 48 kHz). Sushi's ramp is 10 ms (BypassManager), but it
# moves only as Sushi processes audio, a block at a time, so a wall-clock
# wait must cover a block as well: the fixed 30 ms this was left about
# 8 ms to spare at a 1024 quantum and none at 2048 (#428's review, L1).


def _ramp_wait(settle_s: float | None) -> float:
    from . import ramp

    if isinstance(settle_s, (int, float)) and not isinstance(settle_s, bool) and settle_s > 0:
        return float(settle_s)
    return ramp.SETTLE


def _pairs(entries: list[dict[str, Any]]) -> list[tuple[int, int]]:
    """A compiled track's `inputs` or `outputs` as `(track channel, engine
    channel)` pairs, the form elkpy's routing calls take: a bus entry is
    its two channels (Sushi's bus n is engine channels 2n and 2n+1, track
    bus m its channels 2m and 2m+1). Each pair once, in order."""
    pairs: list[tuple[int, int]] = []
    for entry in entries:
        if "engine_channel" in entry:
            found = [(int(entry["track_channel"]), int(entry["engine_channel"]))]
        else:
            found = [(2 * int(entry["track_bus"]) + i, 2 * int(entry["engine_bus"]) + i) for i in (0, 1)]
        pairs += [pair for pair in found if pair not in pairs]
    return pairs


def _routed(read: Callable[[int], Any], track_id: int, track_channel: int, engine_channel: int) -> bool:
    return any(a.track_channel == track_channel and a.engine_channel == engine_channel for a in read(track_id))


def _kbd_connected(c, track_id: int, channel: int, port: int) -> bool:
    return any(k.track == track_id and k.port == port and int(k.channel) == channel
               for k in c.midi_controller.get_all_kbd_input_connections())


def _track_ids(c) -> dict[str, int]:
    return {t.name: t.id for t in c.audio_graph.get_all_tracks()}


def add_live_track(spec: dict[str, Any], address: str = DEFAULT_GRPC_ADDRESS, controller: Any = None,
                   settle_s: float | None = None) -> None:
    """Build a channel's track in a running Sushi from `spec`, an
    `add_track` step's args (`rigfile._track_added`), without a sound from
    it until its sends ramp it in, and with the channels already playing
    left alone. In the order the probe found (ADR-0002, #421):

    1. CreateTrack, `channels` wide. Sushi appends it, after the master.
    2. Its plugins, at the back in chain order (LV2 by URI, internal by
       uid), its sends among them, last, as the compiler writes them.
    3. Every value `state` gives the track and its processors: parameters
       (a send's gain and channels), and each send's destination, the
       master's return or a recording group's (#400).
    4. Every send bypassed, and any plugin `state` has bypassed; then
       `settle_s` (`ramp.settle(block)`, `_ramp_wait`) for the bypass to
       run out.
    5. Its outputs (a stem, in a rig without recording groups), then its
       source: its engine inputs, or a synth channel's keyboard
       connections (#286), on the MIDI inputs the running rig opened.
    6. The sends the next rig has on un-bypassed: Sushi's 10 ms ramp in.
       A muted channel's (`mute: true` bypasses its sends) stay bypassed.

    What keeps the add unheard is the source coming last (5): until then
    the track has nothing to play, so nothing of it reaches the master
    however its sends stand. What has the sends silent by then is 3 before
    4 and the wait after: a send's bypass ramp moves only while it has a
    destination (send_plugin.cpp, `should_process() && _destination`), and
    only as Sushi processes audio. A send bypassed before it was pointed is
    left part-way, and passes its source once it has one: the probe's
    first runs on Sushi 1.3.0 (24 Dec) heard about 10 ms of it in the
    master, every plain channel. A wait shorter than the ramp's run in
    blocks would leave the same.

    Each command is strict and read back until Sushi holds it (`_wait`,
    `set_live_parameter`, `set_live_bypass`). If one fails after the track
    is made, the track is taken out again as `remove_live_track` takes one,
    and the failure raised; if that fails too, `LiveError` says both, and
    that the track may still be in Sushi. A failure is the caller's to
    answer: the agent's switch restarts into the next rig."""
    from elkpy import sushi_info_types as info

    from .rigfile import SEND_UID

    name = spec["track"]
    plugins = list(spec.get("plugins") or [])
    state = spec.get("state") or {}
    sends = [p["name"] for p in plugins if p.get("uid") == SEND_UID]
    with _connection(address, controller) as c:
        if name in _track_ids(c):
            raise LiveError(f"there is already a track {name!r}, so it was not added")
        _wait(c.audio_graph.create_track(name, int(spec.get("channels") or 2)), strict=True,
              applied=lambda: name in _track_ids(c))
        try:
            track_id = c.audio_graph.get_track_id(name)
            for plugin in plugins:
                if plugin.get("type") == "lv2":
                    add_live_processor(plugin["name"], plugin["uri"], track_id, 0, True, controller=c)
                else:
                    response = c.audio_graph.create_processor_on_track(
                        name=plugin["name"], uid=plugin.get("uid") or "", path=plugin.get("path") or "",
                        processor_type=info.PluginType.INTERNAL, track_id=track_id, before_processor=0,
                        add_to_back=True)
                    _wait(response, strict=True, applied=lambda n=plugin["name"]: _on_track(c, track_id, name=n))
            for processor in [name] + [p["name"] for p in plugins]:
                for parameter, value in ((state.get(processor) or {}).get("parameters") or {}).items():
                    set_live_parameter(processor, parameter, value, controller=c)
            for send in sends:
                destination = ((state.get(send) or {}).get("properties") or {}).get("destination_name")
                if destination is None:
                    raise LiveError(f"{send} has no destination in the next rig, so it was not added")
                send_id = c.audio_graph.get_processor_id(send)
                prop = next(p.id for p in c.parameters.get_processor_properties(send_id)
                            if p.name == "destination_name")
                _wait(c.parameters.set_property_value(send_id, prop, destination), strict=True,
                      applied=lambda i=send_id, p=prop, d=destination: c.parameters.get_property_value(i, p) == d)
            for send in sends:
                set_live_bypass(send, True, controller=c)
            for plugin in plugins:
                if plugin["name"] not in sends and (state.get(plugin["name"]) or {}).get("bypassed"):
                    set_live_bypass(plugin["name"], True, controller=c)
            time.sleep(_ramp_wait(settle_s))
            for track_channel, engine_channel in _pairs(spec.get("outputs") or []):
                _wait(c.audio_routing.connect_output_channel_from_track(track_id, track_channel, engine_channel),
                      strict=True, applied=lambda t=track_channel, e=engine_channel: _routed(
                          c.audio_routing.get_output_connections_for_track, track_id, t, e))
            for track_channel, engine_channel in _pairs(spec.get("inputs") or []):
                _wait(c.audio_routing.connect_input_channel_to_track(track_id, track_channel, engine_channel),
                      strict=True, applied=lambda t=track_channel, e=engine_channel: _routed(
                          c.audio_routing.get_input_connections_for_track, track_id, t, e))
            for kbd in spec.get("keyboard") or []:
                channel, port = midi_channel(kbd.get("channel")), int(kbd["port"])
                _wait(c.midi_controller.connect_kbd_input_to_track(track_id, channel, port,
                                                                   bool(kbd.get("raw_midi"))),
                      strict=True, applied=lambda ch=channel, po=port: _kbd_connected(c, track_id, ch, po))
            for send in sends:
                if not (state.get(send) or {}).get("bypassed"):
                    set_live_bypass(send, False, controller=c)
        except Exception as exc:
            try:
                remove_live_track(name, controller=c, settle_s=settle_s)
            except Exception as again:  # noqa: BLE001 -- both said
                raise LiveError(f"adding {name}: {failure_words(exc)}; and taking it out again failed "
                                f"({failure_words(again)}): Sushi may still hold {name}, restart the rig") from exc
            raise


def remove_live_track(track: str, address: str = DEFAULT_GRPC_ADDRESS, controller: Any = None,
                      settle_s: float | None = None) -> None:
    """Take channel track `track` out of a running Sushi (#190, #400) with
    nothing heard of it going and the channels still playing left alone:

    1. Its sends bypassed (`set_live_bypass`, read back): Sushi's 10 ms ramp
       out, the channel's own fade. A send bypassed already stays so.
    2. `settle_s` (`ramp.settle(block)`, `_ramp_wait`) for the ramp to run
       out: it moves only as Sushi processes audio, a block at a time.
    3. What feeds it and what it feeds let go, each read back: a synth
       channel's keyboard connections, its engine inputs, its outputs.
    4. `delete_track` alone, the track still holding its processors:
       Sushi's controller takes them off itself, in one event, before the
       track (`AudioGraphController::delete_track`). Read back as gone.

    Not each processor deleted first: that is what the earlier probe found
    stuck 3 times in 300, Sushi neither applying nor confirming the
    `delete_track` that followed on the emptied track and then ignoring
    SIGTERM; `delete_track` alone was clean 300 times in 300
    (tool/spikes/live_remove_track/README.md). On JACK, with the ramp and
    the disconnects before it: tests/test_live_channels_sushi.py. Strict:
    a command that fails raises, and the agent's switch then restarts."""
    with _connection(address, controller) as c:
        ids = _track_ids(c)
        if track not in ids:
            raise LiveError(f"there is no track {track!r} to remove (the tracks are {sorted(ids)})")
        track_id = ids[track]
        for proc in c.audio_graph.get_track_processors(track_id):
            if is_send(track, proc.name) and not c.audio_graph.get_processor_bypass_state(proc.id):
                set_live_bypass(proc.name, True, controller=c)
        time.sleep(_ramp_wait(settle_s))
        for kbd in [k for k in c.midi_controller.get_all_kbd_input_connections() if k.track == track_id]:
            channel, port = int(kbd.channel), int(kbd.port)
            _wait(c.midi_controller.disconnect_kbd_input(track_id, channel, port, bool(kbd.raw_midi)),
                  strict=True, applied=lambda ch=channel, po=port: _negate(_kbd_connected(c, track_id, ch, po)))
        for a in list(c.audio_routing.get_input_connections_for_track(track_id)):
            _wait(c.audio_routing.disconnect_input(track_id, a.track_channel, a.engine_channel), strict=True,
                  applied=lambda a=a: not _routed(c.audio_routing.get_input_connections_for_track, track_id,
                                                  a.track_channel, a.engine_channel))
        for a in list(c.audio_routing.get_output_connections_for_track(track_id)):
            _wait(c.audio_routing.disconnect_output(track_id, a.track_channel, a.engine_channel), strict=True,
                  applied=lambda a=a: not _routed(c.audio_routing.get_output_connections_for_track, track_id,
                                                  a.track_channel, a.engine_channel))
        _wait(c.audio_graph.delete_track(track_id), strict=True,
              applied=lambda: all(t.id != track_id for t in c.audio_graph.get_all_tracks()))


# --------------------------------------------------------------------------- #
# elkpy's prints, for a long-running caller (the agent, #111)
# --------------------------------------------------------------------------- #

# What elkpy 1.3.0 prints on every connection, read from its source: one
# `SushiController` prints three of these (grpc_gen.py, sushicontroller.py,
# notificationcontroller.py). The CLI connects once and the lines are noise;
# the agent connects once per request, so a page polling /live printed three
# a second and buried everything the agent had to say (found live on the rig
# laptop, 2026-11-02).
#
# "Could not find a running Sushi" is among them because it is not the
# failure itself: elkpy prints it and carries on, and the call after it is
# what fails (SushiUnavailableError), which the agent answers, remembers and
# says itself (`Agent._sushi`). elkpy 1.3.0 prints it for a version mismatch
# too, since its own `except Exception` turns SushiAPIMismatchError into
# SushiNotFoundError.
ELKPY_CHATTER = (
    "ELKPY: Compiled proto found!",
    "ELKPY: Compiled proto file!",
    "ELKPY: Asyncio context detected.",
    "ELKPY: Synchronous context detected.",
    "ELKPY: Sushi API match!",
    "ELKPY: Could not find a running Sushi",
)

# Printed once each, then not again: true of every connection while it is
# true at all, so said once it is said.
ELKPY_ONCE = ("ELKPY: API version mismatch!",)

# The elkpy modules that call print(); each gets `elkpy_print` as its `print`
# (`elkpy_seam.PRINTING`, which says why it is there).
ELKPY_PRINTING = elkpy_seam.PRINTING


def elkpy_line(text: str, said: set[str]) -> str | None:
    """What becomes of one line elkpy prints: None if it is dropped, else the
    line to write to stderr, marked as elkpy's. `said` holds the once-only
    lines already written, and is added to. Pure but for `said`."""
    if text.startswith(ELKPY_CHATTER):
        return None
    if text.startswith(ELKPY_ONCE):
        if text in said:
            return None
        said.add(text)
    return f"sushi-rig: elkpy said: {text}"


_elkpy_said: set[str] = set()
_elkpy_lock = threading.Lock()


def elkpy_print(*args: Any, sep: str = " ", end: str = "\n", file: Any = None, flush: bool = False) -> None:
    """`print` for elkpy's modules: its chatter dropped (`elkpy_line`), the
    rest to stderr, never stdout. A print with an explicit `file` is left as
    it was asked. Called from Sushi worker threads, hence the lock."""
    if file is not None:
        print(*args, sep=sep, end=end, file=file, flush=flush)
        return
    text = sep.join(str(a) for a in args)
    with _elkpy_lock:
        lines = [elkpy_line(line, _elkpy_said) for line in text.splitlines() or [""]]
    for line in lines:
        if line is not None:
            print(line, file=sys.stderr, flush=True)


_quieted: list[str] | None = None  # the modules `quiet_elkpy` patched, once it has run
# Not `_elkpy_lock`: importing an elkpy module can print through a module
# already patched, which takes that one, and it is not reentrant.
_quiet_lock = threading.Lock()


def quiet_elkpy() -> list[str]:
    """Give elkpy's printing modules `elkpy_print` as their `print`, for the
    life of the process, and say which were patched. Idempotent: the work is
    done once, and later calls answer what it found.

    Module by module, and never raising: a module elkpy does not have (a
    version that moved one), or one whose import fails some other way, is
    left printing as it did and named once on stderr, and the rest are still
    patched. Quiet output is not worth a rig the agent cannot serve, so this
    must never be what stops it. Called on the agent's first connection
    (`agent.connect_quietly`), not at its start, so an agent that never
    talks to Sushi never imports elkpy, gRPC and protobuf.

    A module-level name that shadows the builtin, not a redirect of
    sys.stdout: a redirect is the whole process's, so the agent's own lines
    printed by another thread meanwhile would be caught by it. This touches
    nothing but elkpy's own calls to `print` (principle 4: the one
    customisation of elkpy here, recorded with what it works around).
    """
    global _quieted
    with _quiet_lock:
        if _quieted is not None:
            return list(_quieted)
        patched, missed = [], []
        for name in ELKPY_PRINTING:
            try:
                elkpy_seam.set_print(name, elkpy_print)
            except Exception as exc:  # noqa: BLE001 -- said below, never raised
                missed.append(f"elkpy.{name} ({type(exc).__name__}: {exc})")
            else:
                patched.append(name)
        _quieted = patched
    if missed and patched:
        # With none patched, elkpy itself is missing or broken, and the
        # connection being made says so (ElkpyMissing), louder than this.
        print("sushi-rig: elkpy's own prints are not silenced for " + "; ".join(missed),
              file=sys.stderr, flush=True)
    return list(patched)
