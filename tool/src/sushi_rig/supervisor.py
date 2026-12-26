"""The agent's supervisor (#29): the agent starts the rig's children itself
and holds their process group, so a phone can press start.

`up` from the CLI forks a supervisor that leads the group and then waits
(`rig._supervise`). The agent cannot do that: it serves HTTP from an event
loop with worker threads, and a fork from a threaded process inherits whatever
locks another thread held at that instant. So the agent never forks Python.
It starts processes the way `subprocess` does, with a fork and an immediate
exec in C, which is safe from a threaded process, and it arranges the group
around them:

- **A holder leads the group.** The first process started is a tiny Python
  that does nothing but `pause()`, started with `process_group=0` so that it
  leads a new group whose id is its pid. Every child is then started with
  `process_group=<that id>`. The holder is what the state file records as
  `supervisor_pid`, and the group id is its pid, so `liveness`, `describe_rig`,
  `status` and `down` read the file exactly as they read one the forked
  supervisor wrote. The agent itself is not in the group: `down` signals the
  group, and the agent must survive its own `down`.
- **Why not the agent as leader, or a child as leader.** A group can only be
  joined from inside the same session, so the holder stays in the agent's
  session rather than calling `setsid`; and the agent cannot lead the group it
  signals. A child as leader would make `status` call the rig orphaned the
  moment that child died, which is a crash report, not an orphan.
- **The children are the agent's own.** Each is a direct child, so the agent
  can read its exit status: a child that exits while the rig is up, with no
  `down` asking it to, is noticed within `WATCH_INTERVAL` and reported in
  `/health` (`agent.supervisor.crashed`) and on stderr. Each child is judged
  on its own: the holder dying (a `kill` of the recorded supervisor pid, the
  OOM killer) is a problem of its own in `agent.supervisor.problems`, and
  says nothing about the children. Nothing is restarted. Principle 9: the
  agent heals nothing on its own, and the answer to a crash is `restart`,
  which the player asks for. One exception, said loudly: when the amp
  (Carla) exits, the guitar is linked straight into the Sushi inputs the
  amp fed (`_go_dry`, the rig review of 4 Dec, B1), so it plays dry rather
  than not at all, until the amp is restarted alone (`restart_amp`, POST
  /amp/restart) or the rig is.
- **`subprocess.Popen`, not asyncio's subprocesses.** asyncio's subprocess
  transport kills a child that is still running when the transport is closed
  or collected, and at the end of the event loop it is: observed on Python
  3.13 on 2026-11-02 (a `sleep` started with `create_subprocess_exec` was
  killed when `asyncio.run` returned; on 3.11 it survived). The rig must not
  die because the agent stopped. A `Popen` never kills its child, so the
  children are `Popen`s and a task on the loop polls them.
- **The rig outlives the agent.** When the agent stops, the holder and the
  children carry on, and the state file still describes them. The next agent
  does not hold that rig -- it was not started by this process, so its exit
  statuses are someone else's to read -- but `down` and `restart` still act on
  it through the state file (`rig.down`), as they do on a rig `up` started
  with no agent running. Crashes in such a rig show as `DEAD` children in
  `/rig`, from probing their pids, rather than in `crashed`.

**The amp alone can be restarted** (`restart_amp`, for the agent's POST
/amp/model): Carla is the one child whose state is chosen at start (its
model, by the project it loads) and that can be stopped and started again
inside the held group without taking the rest of the rig down. It is
stopped by its own pid, never the group (the group is the whole rig), then
started again by `rig.start_child` and given its knobs by `World.replay_amp`,
the path `start_children` takes, and its exit on the way is not a crash.
Nothing else is ever restarted this way.

**The visualiser's tap is started on demand** (`tap`, for POST
/visualiser/tap, #195): a `pw-loopback` into the held group, as the amp is
restarted, linked and checked for a realtime thread, held while the page
renews its lease and stopped by its pid when no page has for the linger
(`vistap.Leases`, from the watch), at once on a trip, and at the agent's
end. A child stopped on purpose is marked so (`Child.on_purpose`) before it
is signalled, and its exit is never a crash.

What runs is not decided here. `rig.prepare_launch` refuses, compiles and
plans (`plan_children` stays the one planner); `rig.start_children` starts
and checks the children, for both supervisors, here in a worker thread with
the group bound into its `spawn`; `rig.state_record` says what the state file
holds; `rig.down` stops a rig, the held one included. This module decides how
the children are grouped, watched and bounded in time, and its effects are
injectable (`World`) so the lifecycle is tested with fake children.
"""

from __future__ import annotations

import asyncio
import dataclasses
import functools
import io
import json
import os
import re
import signal
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Sequence

from . import amp_live
from .amp import AMP_NODE, CHANNEL_CHILD_PREFIX, CLIENT_PREFIX, is_amp_child
from . import rig as rig_module
from . import setlist as setlist_module
from . import vistap
from .paths import log_dir
from .procs import (
    SHUTDOWN_STEPS, group_members, pgid_alive, reap_group, stop_group, stop_recorded, stop_signals_preexec,
    threads_of,
)
from .qpwgraph import keep_qpwgraph, launch_qpwgraph
from .state import read_state, write_state

# How often the agent looks at its children. A crash is in /health within
# two of these (see `_watch`); the cost is a `waitpid(WNOHANG)` per child per tick.
WATCH_INTERVAL = 0.2

# The held rig's place in the audio graph (the rig review's B2d): looked at
# this often, with `pw-dump` given this long to answer, and said wrong once
# this many looks in a row found it so. A PipeWire restarted left Sushi, the
# amp, the recorder and qpwgraph alive with no ports in the graph, the rig
# silent for good and /health green; a PipeWire stopped for 12 s was 12 s of
# silence with /health green. Every 10 s, not every tick: a `pw-dump` of the
# rig's graph is a process and a full listing, on the machine running the
# audio. Two looks, so one slow answer under load is not an alarm. Guesses
# with room in them, not measured on the rig.
#
# It was every 5 s until 24 Dec; at the links' and the amp's pace, and with
# their `pw-dump` shared (`patchbay.SHARED`), the three looks take about 0.1
# dumps a second between them while a page is open, where they took about
# 0.4. A PipeWire stopped or stalled is said within about 20 to 30 s, where
# it was about 10 s (Sonny accepted that).
GRAPH_EVERY = 10.0
GRAPH_TIMEOUT = 2.0
GRAPH_MISSES = 2

# Every link of the loaded patchbay (the rig review's B2e), looked at as
# often as the amp's own (`amp_live.WIRING_EVERY`): a link dropped while
# qpwgraph is not running is never made again, and the channel it fed is
# silent with nothing saying so. qpwgraph alive remakes one in about 0.2 s
# (the review), well inside a look.
LINKS_EVERY = amp_live.WIRING_EVERY
# A look finding links missing that the last did not is looked at again this
# long after, and each is kept as missing only if that look finds it missing
# too (#347's review): qpwgraph remakes a dropped link in about 0.2 s (the review of 4
# Dec), and a device re-enumerating or changing profile is gone for a moment.
# Ten times the remake, and a drop is still said within about 12 s. A guess
# with room in it, not measured on the rig.
LINKS_SETTLE = 2.0
# How many looks in a row may come a settle after the last: links missing in
# turn, never one twice, would otherwise keep the looks at the settle's pace
# for ever. What still waits is looked at again at the usual pace.
LINKS_SETTLES = 3


class GraphUnseen(Exception):
    """A look at the audio graph that could not be made (no `pw-dump`, one
    that cannot be run, an answer that cannot be read): no finding either
    way, so it neither counts as a miss nor clears a problem (#344's
    review: as None, "Sushi is in the graph", it cleared the warning of a
    PipeWire that stalled and then died)."""


# What a player does about PipeWire: a rig restart is refused while it does
# not answer (`rig.restart_plugins_refusal` checks the rig, `check_rig`, which
# wires it against the live graph, `_wire`), and Sushi has to be started again
# once it is back, since a PipeWire restarted keeps no ports of it. A Restart,
# not a Stop and Start: only a restart guards unsaved work, and a Start
# reloads the rig file (#344's re-review). WirePlumber may not have the
# interface back the moment PipeWire is, so a start refused as cannot be
# wired is tried again.
_RESTART_PIPEWIRE = ("restart PipeWire (systemctl --user restart pipewire), then restart the rig; if the "
                     "start is refused as cannot be wired, wait a moment and try again")


def sushi_graph_problem(timeout: float = GRAPH_TIMEOUT,
                        read: Callable[[float], str] | None = None) -> str | None:
    """What is wrong with Sushi's place in the audio graph, or None when
    PipeWire answers and lists a node called `sushi`. A PipeWire that does
    not answer in time (stalled) or that `pw-dump` cannot reach (down) is a
    finding; a look that cannot be made raises `GraphUnseen`. `read` is
    what reads the graph (`read_pw_dump` when None; the shared dump,
    `_graph_now`). Blocking."""
    from .patchbay import PatchbayError, live_node_names, read_pw_dump

    try:
        dump = (read or read_pw_dump)(timeout)
    except PatchbayError as exc:
        said = "; ".join(exc.problems)
        if "did not answer" in said:
            return (f"the audio graph is not answering ({said}): PipeWire may be stalled, and the rig is "
                    f"silent while it is. If it goes on, {_RESTART_PIPEWIRE}")
        if said.startswith("pw-dump failed"):
            # It ran and could not reach PipeWire: "can't connect: Host is
            # down", exit 255 at once, with none running (the review).
            return f"PipeWire is not running ({said}): the rig is SILENT. Start it: {_RESTART_PIPEWIRE}"
        raise GraphUnseen(said) from None
    try:
        parsed = json.loads(dump)
    except ValueError as exc:
        raise GraphUnseen(f"pw-dump's answer is not JSON: {exc}") from None
    if not isinstance(parsed, list):
        raise GraphUnseen("pw-dump's answer is not a list of objects")
    try:
        names = live_node_names(dump)
    except PatchbayError:
        names = set()  # PipeWire answered with no nodes at all: no Sushi in it either
    if "sushi" in names:
        return None
    return ("Sushi is not in the audio graph, though it is running: PipeWire restarted or dropped it, and "
            "the rig is SILENT until it is started again: restart the rig (Save first if you've changed it)")


# The start's warning of the patchbay's links not made
# (`rig._unmade_link_problems`), and not of the amp's own ("N of the amp's
# link(s) in ..."), which are not among the links looked at here.
_LINKS_NOT_MADE = re.compile(r"\d+ link\(s\) in .* were not made")


def _links_now(patchbay: Path, running: set[str]) -> dict[str, Any]:
    """`World.links_look`'s default: `rig.patchbay_links_now`, through this
    module's name so that the tests' conftest can stand in for this
    machine's PipeWire in every supervisor at once. On the dump the looks
    share (`patchbay.SHARED`), at most a look's interval old."""
    from .patchbay import shared_pw_dump, shared_pw_links
    from .qpwgraph import PATCHBAY_TIMEOUT

    # Never one begun within a settle of its own last (#419's review, L2):
    # the look made again `LINKS_SETTLE` on must see the graph as it is then.
    # The `pw-link -l` likewise (`patchbay.SHARED_LINKS`).
    return rig_module.patchbay_links_now(
        patchbay, running, dump=lambda: shared_pw_dump("links", LINKS_EVERY, gap=LINKS_SETTLE),
        listing=lambda: shared_pw_links("links", LINKS_EVERY, PATCHBAY_TIMEOUT, gap=LINKS_SETTLE))


def _graph_now() -> str | None:
    """`World.graph_look`'s default: `sushi_graph_problem`, called through
    this module's name so that the tests' conftest can stand in for this
    machine's PipeWire in every supervisor at once. On the dump the looks
    share (`patchbay.SHARED`), with the look's own timeout: one another look
    waited longer for than that is not handed to it (#419's review, M1), so
    a PipeWire slow to answer is still a miss here."""
    from .patchbay import shared_pw_dump

    return sushi_graph_problem(read=lambda timeout: shared_pw_dump("graph", GRAPH_EVERY, timeout))

# The group holder: a Python that waits for a signal and dies of it. `-I -S`
# so it imports nothing from the environment or the site. SIGINT and SIGTERM
# are set to their defaults because a process started with either ignored
# (a background job of a non-interactive shell ignores SIGINT) passes that
# on, and a holder that outlived the polite signals would hold `down` for the
# whole escalation.
HOLDER: tuple[str, ...] = (
    sys.executable, "-I", "-S", "-c",
    "import signal; signal.signal(signal.SIGINT, signal.SIG_DFL); "
    "signal.signal(signal.SIGTERM, signal.SIG_DFL); signal.pause()",
)

# How long one lifecycle step (`up`, `down` or `restart`) may take before the
# agent stops waiting and answers 504. Each part of a start is bounded on its
# own (Sushi's gRPC 15 s, qpwgraph's attempts, the patchbay check 10 s, the
# amp 5 s), but what runs before them -- compiling the rig,
# reading the PipeWire graph, preparing the amp, clearing a stale qpwgraph --
# is not, and a hang there would hold the lifecycle lock, and with it every
# /rig/* request and every Program Change, until the agent restarted. The
# limit the CLI child process had before #29, restored around the step.
LIFECYCLE_TIMEOUT = 120.0


@dataclass(frozen=True)
class Outcome:
    """What a lifecycle command said: its exit status and both streams.

    `returncode` is None when the agent stopped waiting: the command was
    abandoned, not finished, and whatever it had started may still be running.
    """

    ok: bool
    returncode: int | None
    stdout: str
    stderr: str
    # A restart whose `up` failed: that failure, in its own words (`cause`),
    # and the `up` that brought the rig back as it was, when one did (`back`).
    cause: str | None = None
    back: "Outcome | None" = None

    @property
    def abandoned(self) -> bool:
        return self.returncode is None

    @property
    def reason(self) -> str:
        """Why it failed, in its own words where it gave any."""
        return self.stderr.strip() or f"exit status {self.returncode}"


def parse_lifecycle(args: Sequence[str]) -> tuple[str, dict[str, Any]]:
    """The command and keyword arguments for one lifecycle step, from the CLI
    arguments `agent.lifecycle_arguments` builds; `ValueError` for anything
    else. Pure, and the exact inverse of that function, so the steps the agent
    plans (a route, a Program Change switch, and whatever later routes call
    `_run_lifecycle`) run unchanged whether the CLI or this module runs them.
    """
    args = list(args)
    if not args:
        raise ValueError("no lifecycle command")
    command, rest = args[0], args[1:]
    if command == "up":
        if not rest or rest[0].startswith("-"):
            raise ValueError("'up' needs a config name first")
        options: dict[str, Any] = {
            "config_name": rest[0],
            "amp": True, "amp_model": None, "machine": None,
            "visualiser_tap": True,
        }
        flags = {
            "--no-amp": ("amp", False),
            "--no-visualiser-tap": ("visualiser_tap", False),
            # Mute all held through a restart or a switch (#224); said
            # only when muted, so an unmuted `up` reads as it always did.
            "--muted": ("muted", True),
        }
        i = 1
        while i < len(rest):
            if rest[i] in flags:
                key, value = flags[rest[i]]
                options[key] = value
                i += 1
            elif rest[i] in ("--amp-model", "--machine") and i + 1 < len(rest):
                options[rest[i][2:].replace("-", "_")] = rest[i + 1]
                i += 2
            elif rest[i] == "--setlist" and i + 1 < len(rest) and setlist_module.plain_name(rest[i + 1]):
                # The setlist the agent follows (#224), held through a
                # restart or a switch as Mute all is; said only while one plays.
                options["setlist"] = rest[i + 1]
                i += 2
            elif rest[i] == "--song" and i + 1 < len(rest) and rest[i + 1].isdigit():
                options["song"] = int(rest[i + 1])
                i += 2
            elif rest[i] == "--quantum" and i + 1 < len(rest) and _quantum_arg(rest[i + 1]) is not None:
                # `up --quantum N`, one of `rig.QUANTA`: said only when asked.
                options["quantum"] = _quantum_arg(rest[i + 1])
                i += 2
            else:
                raise ValueError(f"'up' does not take {rest[i]!r}")
        if "song" in options and "setlist" not in options:
            raise ValueError("'up' takes --song only with --setlist")
        return "up", options
    if command == "down" and rest in ([], ["--force"]):
        return "down", {"force": rest == ["--force"]}
    if command == "restart":
        options = {}
        if rest[:1] == ["--amp"]:
            options["amp"] = True
            rest = rest[1:]
        if len(rest) == 2 and rest[0] == "--quantum" and _quantum_arg(rest[1]) is not None:
            # `restart --quantum N`: the rig back at another quantum.
            options["quantum"] = _quantum_arg(rest[1])
            rest = []
        if not rest:
            return "restart", options
    raise ValueError(f"not a lifecycle command: {' '.join(args)!r}")


def _quantum_arg(text: str) -> int | None:
    """`--quantum`'s value as `lifecycle_arguments` writes it: one of
    `rig.QUANTA` in decimal digits, or None."""
    if not text.isdigit():
        return None
    value = int(text)
    return value if rig_module.quantum_refusal(value) is None else None


# What each of the rig's processes is to a player, and what its exit means for
# the sound, by the state file's child names. The one copy: an exit record
# carries both (`exit_record`), so the web UI shows them as given, and
# `doctor` says the same of an absent child (`child_label`).
CHILD_ROLES: dict[str, tuple[str, str]] = {
    "sushi": ("Sushi", "there is no sound: every channel runs in it"),
    "amp": ("the amp (Carla)", "the guitar through the amp is silent; the rest of the rig plays on"),
    "qpwgraph": ("the patchbay (qpwgraph)",
                 "the links it made may stay, but nothing keeps or remakes them: listen"),
    "recorder": ("the recorder",
                 "sound is unaffected, but Record cannot start a take, and a take it was "
                 "recording is cut off"),
    rig_module.SLEEP_LOCK: ("the sleep lock (systemd-inhibit)",
                            "the sound is unaffected, but nothing now stops this machine sleeping, or "
                            "suspending when its lid closes, while the rig is up: its log says why"),
    rig_module.POWER_HOLD: ("the power hold (powerprofilesctl)",
                            "the sound is unaffected for now, but nothing holds the performance power profile "
                            "while the rig is up, and a laptop in a power-saving mode can crackle: its log "
                            "says why; `powerprofilesctl set performance` sets it by hand"),
    "group holder": ("the rig's group holder",
                     "the children play on, but `status` reads the rig as orphaned"),
    vistap.CHILD: ("the visualiser tap (pw-loopback)",
                   "the visualiser tap stopped: the sound is unaffected, but the page's visualiser no "
                   "longer hears the rig's output, and listens to the guitar's input when it next opens one"),
}


def child_label(name: str) -> str:
    """What the rig's process `name` is, for a sentence: "the amp (Carla)"."""
    return CHILD_ROLES.get(name, (name, ""))[0]


def how_it_ended(record: dict[str, Any]) -> str:
    """"was killed by SIGTERM" or "exited with status 1", from an exit record."""
    return (f"was killed by {record['signal']}" if record.get("signal")
            else f"exited with status {record.get('returncode')}")


def exit_record(
    name: str, pid: int, returncode: int, *, at: str, phase: str,
    config_name: str, log: Path | None, pgid: int | None = None, started_at: str | None = None,
) -> dict[str, Any]:
    """One child's exit, as /health shows it. A negative status is the signal
    that killed it, named, since "-11" is not something a player can read.

    `label` and `means` are `CHILD_ROLES`'s, for a page to show as given.
    `pgid` and `started_at` are the run it belonged to, as the state file has
    them: a crash outlives its rig in `crashed`, and a reader matches these
    against the rig up now before it says the crash is that rig's (an earlier
    held rig's amp is not the running rig's)."""
    try:
        killed_by = signal.Signals(-returncode).name if returncode < 0 else None
    except ValueError:
        killed_by = None
    label, means = CHILD_ROLES.get(name, (name, ""))
    return {
        "name": name, "pid": pid, "returncode": returncode, "signal": killed_by,
        "at": at, "phase": phase, "config_name": config_name,
        "log": str(log) if log is not None else None,
        "label": label, "means": means or None, "pgid": pgid, "started_at": started_at,
    }


def same_run(record: dict[str, Any], state: dict[str, Any] | None) -> bool:
    """Whether an exit record belongs to the run `state` (the state file)
    describes: the same group and the same start. Pure; `doctor` and the
    agent's /health use it, so a crash of an earlier rig is not told as the
    running one's."""
    if not state or not isinstance(record, dict):
        return False
    return (record.get("pgid") is not None and record.get("pgid") == state.get("pgid")
            and record.get("started_at") == state.get("started_at"))


def crash_message(record: dict[str, Any]) -> str:
    """The stderr line for a crash: what died, how, where its log is, and that
    nothing was done about it, so a journal read later says the whole story."""
    how = how_it_ended(record)
    when = "while it was starting" if record["phase"] == "startup" else "while it was up"
    log = f"; its log is {record['log']}" if record["log"] else ""
    return (
        f"{record['name']} (pid {record['pid']}) {how} {when} in {record['config_name']}{log}. "
        "Not restarted: the agent heals nothing on its own (principle 9). "
        "POST /rig/restart brings the rig back."
    )


# --------------------------------------------------------------------------- #
# The effects, injectable
# --------------------------------------------------------------------------- #

def _spawn(
    command: Sequence[str], *, cwd: Path, env: dict[str, str], log: Path | None,
    process_group: int,
) -> subprocess.Popen:
    """Start one process into a process group, its output to `log`, with
    SIGINT and SIGTERM at their defaults whatever the agent was started with
    (`procs.stop_signals_preexec`, #236: in the running agent, which handles
    both, that is nothing at all between fork and exec)."""
    if log is None:
        return subprocess.Popen(
            list(command), cwd=cwd, env=env, stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            process_group=process_group, preexec_fn=stop_signals_preexec(),
        )
    with open(log, "wb") as sink:
        return subprocess.Popen(
            list(command), cwd=cwd, env=env, stdin=subprocess.DEVNULL,
            stdout=sink, stderr=sink, process_group=process_group, preexec_fn=stop_signals_preexec(),
        )


def child_pids(pid: int) -> list[int]:
    """Every process whose parent is `pid`, and theirs, from /proc: what a
    child started of its own, which signalling the child alone would leave.
    Empty where /proc cannot be read."""
    parents: dict[int, list[int]] = {}
    try:
        entries = os.listdir("/proc")
    except OSError:
        return []
    for entry in entries:
        if not entry.isdigit():
            continue
        try:
            with open(f"/proc/{entry}/stat") as stat:
                fields = stat.read().rsplit(")", 1)[1].split()
        except (OSError, IndexError):
            continue
        if len(fields) > 1 and fields[1].isdigit():
            parents.setdefault(int(fields[1]), []).append(int(entry))
    found, todo = [], [pid]
    while todo:
        for kid in parents.get(todo.pop(), []):
            if kid not in found:
                found.append(kid)
                todo.append(kid)
    return sorted(found)


def running(pid: int) -> bool:
    """Whether `pid` is a process that has not exited: alive, and not a
    zombie. A helper whose parent died before reaping it is reparented to
    whatever reaps orphans, and where nothing does (a process running as pid
    1 in a container, as CI runs the tests) it stays a zombie for good: dead,
    though `kill(pid, 0)` still finds it."""
    from .procs import pid_alive

    try:
        with open(f"/proc/{pid}/stat") as stat:
            return stat.read().rsplit(")", 1)[1].split()[0] != "Z"
    except (OSError, IndexError):
        return pid_alive(pid)


def _exited_before_its_links(child: Any) -> str:
    """A restarted Carla that exited before its links were looked at, in
    words: what `_amp_unwired` and `_channel_amp_unwired` answer for it."""
    code = child.proc.poll()
    return (f"it exited (status {code}) before its links could be looked at"
            + (f": see {child.log}" if getattr(child, "log", None) else ""))


def stop_child(proc: subprocess.Popen, steps: tuple) -> list[int]:
    """Stop one child of the rig, and what it started, by pid, through the
    shutdown escalation `steps`: the pids still alive afterwards, empty when
    every one has gone. Not `stop_group`: the group is the whole rig.

    What it started is found first, since once the child has gone they are
    no longer its children; each is signalled with it, so a helper Carla
    spawned is not left holding the amp's JACK client or its OSC port while
    the next Carla tries to take them."""
    kids = child_pids(proc.pid)
    for sig, wait in steps:
        for pid in [proc.pid, *kids]:
            try:
                os.kill(pid, sig)
            except (ProcessLookupError, PermissionError):
                pass
        deadline = time.monotonic() + wait
        while time.monotonic() < deadline:
            if proc.poll() is not None and not any(running(kid) for kid in kids):
                return []
            time.sleep(0.05)
    proc.poll()
    return [pid for pid in [proc.pid, *kids] if (pid != proc.pid or proc.returncode is None) and running(pid)]


@dataclass(frozen=True)
class AmpRestart:
    """How `Supervisor.restart_amp` went. `ok` is the new model playing,
    replayed, with `pid` its Carla. Otherwise `reason` says why, and
    `restored` whether the previous model was brought back (True), could not
    be (False), or was never taken away (None: refused before Carla was
    touched). `code` says which refusal or failure, for the agent's answer:
    `not_held`, `no_amp`, `project_unreadable`, `no_state`, `dry_stuck`
    (refused, `refused`); `would_not_stop`, `did_not_start`, `not_linked`
    (failed: Carla started, but its links were not made, so it was stopped
    again, `pid` None, and the guitar linked dry again; or, when it would
    not stop, `pid` the Carla still running and the guitar silent beside
    it, not linked dry; `restored` None
    there means the new model was recorded, True that the previous one came
    back, unlinked). `problems` are said either way: links the patchbay did
    not remake, a log to read."""

    ok: bool
    reason: str | None = None
    pid: int | None = None
    restored: bool | None = None
    problems: tuple[str, ...] = ()
    code: str | None = None

    @property
    def refused(self) -> bool:
        """Refused before Carla was touched: nothing about the amp changed."""
        return self.code in AMP_REFUSALS


# `AmpRestart.code`s that refuse before Carla is touched.
AMP_REFUSALS = ("not_held", "no_amp", "project_unreadable", "no_state", "dry_stuck")


def _stop_left_tap(pid: int, started: int | None, steps: tuple) -> list[int]:
    """A tap an earlier agent left, stopped by its record: through a pidfd,
    and only if the process there is that `pw-loopback`, started then."""
    return stop_recorded(pid, started, "pw-loopback", steps)


@dataclass(frozen=True)
class TapAnswer:
    """How a request for the visualiser's tap went (`Supervisor.tap`). `ok`
    with the `source` the browser lists and the lease's terms (`lease`,
    `renew`, seconds); otherwise `code` (`not_held`, `off`, `did_not_start`,
    `not_linked`, `not_realtime`) and `reason`, and the page falls back."""

    ok: bool
    code: str | None = None
    reason: str | None = None
    source: dict[str, str] | None = None
    lease: float | None = None
    renew: float | None = None


@dataclass(frozen=True)
class World:
    """What the supervisor reaches outside itself, so its tests can stand each
    in: planning a rig, checking a restart's plugins, starting a process,
    qpwgraph, Sushi's gRPC,
    the patchbay check, the amp's knobs and stopping a group. The defaults are
    the ones `up`'s forked supervisor uses."""

    prepare: Callable[..., "rig_module.Launch"] = rig_module.prepare_launch
    # Why a restart must not stop the rig (`rig.restart_plugins_refusal`).
    restart_refusal: Callable[..., "str | None"] = rig_module.restart_plugins_refusal
    spawn: Callable[..., subprocess.Popen] = _spawn
    # qpwgraph started, and then seen to stay up while the rest starts
    # (`rig.start_children`, the rig review's C2).
    launch_qpwgraph: Callable[..., "subprocess.Popen | None"] = launch_qpwgraph
    keep_qpwgraph: Callable[..., "subprocess.Popen | None"] = keep_qpwgraph
    sushi_ready: Callable[["Callable[[], bool] | None"], bool] = rig_module.sushi_ready
    link_problems: Callable[[list, Path, set, bool], list[str]] = rig_module.link_problems
    replay_amp: Callable[[dict[str, float]], None] = rig_module._replay_amp
    # A channel's own amp (#128): its knobs, sent to its own Carla, and the
    # check of each Carla's names and ports after the start (`amp_group`).
    # None: `rig.start_children`'s own.
    replay_channel_amp: "Callable[[dict[str, Any]], None] | None" = None
    channel_amp_problems: "Callable[[tuple, dict], list[str]] | None" = None
    link_tap: Callable[[Path], list[str]] = vistap.link
    tap_threads: Callable[[int], tuple] = threads_of
    clock: Callable[[], float] = time.monotonic
    tap_lease: float = vistap.LEASE
    tap_linger: float = vistap.LINGER
    tap_realtime_wait: float = vistap.REALTIME_WAIT
    # The tap's record, beside the state file (`vistap.write_record`).
    tap_record: Callable[[int, int], None] = vistap.write_record
    tap_read: Callable[[], "dict[str, Any] | None"] = vistap.read_record
    tap_unrecord: Callable[["int | None"], None] = vistap.clear_record
    # Stops a tap an earlier agent left, by its recorded pid, start time and
    # name, through a pidfd (`procs.stop_recorded`).
    tap_stop: Callable[..., list] = _stop_left_tap
    stop_group: Callable[..., bool] = stop_group
    # The guitar linked dry when the amp exits, and unlinked before Carla's
    # own links come back (`amp_live.link_dry`, `unlink_dry`).
    link_dry: Callable[[Path], dict] = amp_live.link_dry
    unlink_dry: Callable[[list], list] = amp_live.unlink_dry
    # The dry links looked at again this long after they were made, and
    # those gone said (`amp_live.dry_links_gone`; the review of #329).
    dry_gone: Callable[[list], list] = amp_live.dry_links_gone
    dry_recheck: float = 1.0
    # The new Carla's own links, waited for after an amp restart
    # (`amp_live.wait_amp_links`).
    amp_wired: Callable[[Path], "dict | None"] = amp_live.wait_amp_links
    # One look at them, no waiting, when no qpwgraph runs to make them
    # (`amp_live.read_links`; B5's review of the amp's dry links).
    amp_links_now: Callable[[Path], "dict | None"] = amp_live.read_links
    log_dir: Callable[[], Path] = log_dir
    holder: tuple[str, ...] = HOLDER
    shutdown_steps: tuple = SHUTDOWN_STEPS
    watch_interval: float = WATCH_INTERVAL
    # Sushi's place in the audio graph (B2d): `sushi_graph_problem`, looked
    # at every `graph_every` seconds while a held rig plays.
    graph_look: Callable[[], "str | None"] = lambda: _graph_now()  # noqa: E731 -- read at the call
    graph_every: float = GRAPH_EVERY
    # The loaded patchbay's links (B2e): `rig.patchbay_links_now`, looked at
    # every `links_every` seconds while a held rig plays.
    links_look: Callable[[Path, set], dict] = lambda patchbay, running: _links_now(patchbay, running)  # noqa: E731
    links_every: float = LINKS_EVERY
    links_settle: float = LINKS_SETTLE


# --------------------------------------------------------------------------- #
# What the agent holds
# --------------------------------------------------------------------------- #

def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass
class Child:
    name: str
    proc: subprocess.Popen
    log: Path | None
    exit: dict[str, Any] | None = None
    # Stopped by the agent on purpose (the visualiser's tap, its lease out):
    # its exit is the agent's doing, never a crash. Set before it is
    # signalled, so a sweep that sees it go cannot take it for one.
    on_purpose: bool = False


@dataclass
class Held:
    """A rig this agent started: its holder, its children, and where it is in
    its life. `stopping` is set by the agent, and only by the agent, before it
    signals the group, so the exits that follow are a `down`, not crashes.
    `stuck` is a start whose teardown left processes in the group."""

    launch: "rig_module.Launch"
    holder: subprocess.Popen
    logs: Path
    children: dict[str, Child] = field(default_factory=dict)
    ready: bool = False
    stopping: bool = False
    stuck: bool = False
    record: dict[str, Any] | None = None  # the state file, as written
    holder_exit: dict[str, Any] | None = None
    startup_exits: list[dict[str, Any]] = field(default_factory=list)  # the start's, not crashes
    task: "asyncio.Task | None" = None
    # Children being stopped on purpose, one at a time (`restart_amp`): their
    # exit is the restart's, not a crash, as `stopping` is for the whole rig.
    restarting: set = field(default_factory=set)
    # Who holds the visualiser's tap (#195), and when it is to stop.
    tap_leases: vistap.Leases = field(default_factory=vistap.Leases)
    # The guitar being linked dry after the amp exited (`Supervisor._go_dry`),
    # while it runs: an amp restart waits for it before unlinking.
    dry_task: "asyncio.Task | None" = None
    # The same for each channel's own amp (#128), by child name.
    channel_dry_tasks: dict = field(default_factory=dict)
    # Sushi's place in the audio graph (B2d): the look under way, when the
    # next is due, and how many looks in a row found it wrong.
    graph_task: "asyncio.Task | None" = None
    graph_next: float = 0.0
    graph_misses: int = 0
    # The patchbay's links (B2e): the look under way, when the next is due,
    # and the last look as /health says it (`Supervisor.describe`'s `links`).
    links_task: "asyncio.Task | None" = None
    links_next: float = 0.0
    links: dict[str, Any] | None = None
    # The children of the look that last changed `links`; the links one
    # look found missing, waiting for the next (`LINKS_SETTLE`); whether the
    # links `links` has missing were said; and whether the start warned of
    # links not made (#347's review).
    links_running: frozenset = frozenset()
    links_missing: list = field(default_factory=list)  # kept through a look that failed
    links_pending: list = field(default_factory=list)
    links_settles: int = 0
    links_said: bool = False
    start_link_warned: bool = False

    @property
    def pgid(self) -> int:
        return self.holder.pid

    def add(self, name: str, proc: subprocess.Popen, log: Path | None) -> None:
        # Called from the start's worker thread. Kept in the plan's order,
        # which the state file and /health show: qpwgraph is heard of after
        # the children started while it was watched (the rig review's C2).
        # A new dict, assigned whole, which the loop's snapshots
        # (`list(...)`) never see half-done.
        order = [entry["name"] for entry in self.launch.children]
        added = {**self.children, name: Child(name, proc, log)}
        self.children = {n: added[n] for n in sorted(added, key=lambda n: order.index(n) if n in order else len(order))}

    def provisional(self) -> dict[str, Any]:
        """A state record for what is running now: written as the state file
        once the start succeeds, and what `rig.down` is handed for a held
        rig whose file is gone or was never written."""
        return rig_module.state_record(
            self.launch, supervisor_pid=self.pgid, pgid=self.pgid,
            children={name: child.proc.pid for name, child in list(self.children.items())},
            log_dir=self.logs, started_at=datetime.now(timezone.utc).isoformat(),
        )


class Supervisor:
    """Starts, watches and stops the rig the agent holds; acts through the
    state file on a rig it does not hold. One lifecycle command at a time is
    the agent's lock to keep (`Agent._run_lifecycle`), not this class's; this
    class makes sure no command holds that lock for longer than `timeout`."""

    def __init__(
        self, world: World | None = None, say: Callable[[str], None] | None = None,
        timeout: float = LIFECYCLE_TIMEOUT,
    ) -> None:
        self.world = world or World()
        self.timeout = timeout
        self.held: Held | None = None
        # Exits of the held rig's children that no `down` caused, newest last.
        # Kept after the rig is stopped, so a crash is still readable after the
        # `down` that followed it; cleared when the agent next starts a rig.
        self.crashed: list[dict[str, Any]] = []
        # Called when a child of the held rig exits with no `down` asking:
        # the agent pushes it to the open pages (#139). Nothing by default.
        self.changed: Callable[[], None] = lambda: None
        # What is wrong beyond a child's exit: the holder lost, a start that
        # left processes behind. Cleared, like `crashed`, by the next start.
        self.problems: list[dict[str, Any]] = []
        # The sleep lock's exit (B6), not a crash: an exit record, or None
        # while it holds, before a start, and after a `down` that worked
        # (an old run's lock is no news after a stop). A lock logind refuses (polkit, or
        # no logind) is the likely case for an agent run as a user service,
        # and it costs no sound, so it is kept out of `crashed`, which the
        # page reads as a rig broken with a Restart that could not help (the
        # review of #339). Said on stderr, by `up` as a warning when it went
        # at the start (a warning the page shows only on the Start notice:
        # `boxedWarnings` boxes none of its words), and in /health's
        # `sleep_lock_lost`.
        self.sleep_lock_lost: dict[str, Any] | None = None
        # The power hold's exit (`rig.POWER_HOLD`), kept as the sleep lock's
        # is, for the same reasons: a hold refused (polkit, or no daemon)
        # costs no sound by itself. A hold the daemon drops on a change by
        # hand leaves its process running, so it is not here: /health's
        # `power` look says that one (`power.warning`).
        self.power_hold_lost: dict[str, Any] | None = None
        # The guitar linked dry after the held rig's amp exited (`_go_dry`):
        # when, the links made (by `pw-link -l`'s names) and what could not
        # be. None while the amp plays, or no rig is held.
        self.dry: dict[str, Any] | None = None
        # The same for each channel's own amp (#128), by channel: that
        # channel linked dry after its Carla exited, the others playing on.
        self.dry_channels: dict[str, dict[str, Any]] = {}
        self.doing: str | None = None  # what the step running now is doing, for a 504
        # When each part of the last lifecycle step began, `(what, clock)`,
        # ending with ("end", clock): timing marks for the play log
        # (`playlog.phases`), which change nothing the step does.
        self.marks: list[tuple[str, float]] = []
        # How many qpwgraph starts the last start took (#349: 1, or 2 or 3
        # when it died and was started again), for the play log's start
        # event; None for a start that never got as far as keeping one.
        self.qpwgraph_attempts: int | None = None
        # The visualiser's tap (#195): one start or stop of it at a time; the
        # last refusal and the last stop, for /health and doctor.
        self._tap_lock = asyncio.Lock()
        self._tap_task: "asyncio.Task | None" = None
        self.tap_refused: dict[str, Any] | None = None
        self.tap_stopped: dict[str, Any] | None = None
        self.tap_orphan: dict[str, Any] | None = None  # one an earlier agent left, stopped at start
        self._torn: str | None = None  # what a cancelled start's teardown said
        # A restart's failed `up`, once it is bringing the rig back: what a
        # step abandoned during that bringing back still says (a 504).
        self.first_failure: str | None = None
        # Whether Sushi is not answering now (the agent's calls to it have
        # timed out): a `down` then gives the polite signal half a second,
        # not six (`procs.HUNG_STEPS`, B5). The agent sets it; never by default.
        self.sushi_hung: Callable[[], bool] = lambda: False
        # Called on the loop as the sound stops, past every refusal that
        # leaves the rig playing (#230's review): a `down` about to begin its
        # escalation, a start about to start the rig's children, Carla about
        # to be stopped alone (its dry links first). The agent's
        # `busy_detail` goes silent then. Nothing by default.
        self.sound_stops: Callable[[], None] = lambda: None
        self._say = say or (lambda message: print(f"sushi-rig agent: {message}", file=sys.stderr, flush=True))

    # ------------------------------------------------------------- the runner

    async def run(self, args: Sequence[str]) -> Outcome:
        """One lifecycle step, given as the CLI arguments `_run_lifecycle`
        hands its runner. A refusal or a failure the player must fix is an
        unsuccessful `Outcome` with the reason, as the CLI's exit was; a bug
        is raised, so the agent answers 500 and remembers it.

        Bounded by `timeout`: past it the agent stops waiting, stops what the
        step had started, and answers an abandoned `Outcome` (504) saying what
        was still running. That part runs in a worker thread, which cannot be
        interrupted from Python; it is left to finish, and whatever it returns
        is dropped (a start told it is abandoned starts nothing more)."""
        from .amp import AmpError

        try:
            command, options = parse_lifecycle(args)
        except ValueError as exc:
            return Outcome(False, 2, "", str(exc))
        said = " ".join(args)
        self.doing = f"running '{said}'"
        self.marks = []
        # A step refused before it starts anything carries no qpwgraph count:
        # not the running start's (#349's review). `_start` counts its own.
        self.qpwgraph_attempts = None
        self.first_failure = None
        task = asyncio.ensure_future(self._dispatch(command, options))
        try:
            done, _ = await asyncio.wait({task}, timeout=self.timeout)
        except asyncio.CancelledError:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            raise
        finally:
            self._mark("end")
        if task in done:
            self.doing = None
            try:
                return task.result()
            except (rig_module.RigError, AmpError) as exc:
                return Outcome(False, 1, "", str(exc))
        doing = self.doing
        self._torn = None
        task.cancel()
        # The start's teardown runs in the cancelled task, and is bounded by
        # the shutdown escalation.
        await asyncio.gather(task, return_exceptions=True)
        self.doing = None
        torn = self._torn
        return Outcome(False, None, "", (
            f"'{said}' did not finish within {self.timeout:g}s, so the agent stopped waiting "
            f"for it. It was {doing}, which cannot be interrupted from here and is left to "
            "finish on its own; nothing it does now is kept. "
            + (torn or ("Nothing had been started." if command == "up" else ""))
            + (f" Before that, the restart's own start had failed, and the rig was being brought back as it "
               f"was: {self.first_failure}" if self.first_failure else "")
            + " Read /rig."
        ))

    def _mark(self, doing: str) -> None:
        """A timing mark (`marks`); from the start's worker thread too, where
        a list append is all it does."""
        self.marks.append((doing, self.world.clock()))

    async def _dispatch(self, command: str, options: dict[str, Any]) -> Outcome:
        if command == "up":
            return await self.up(**options)
        if command == "down":
            return await self.down(**options)
        return await self.restart(**options)

    # --------------------------------------------------------------------- up

    async def up(
        self, config_name: str, *,
        amp: bool = True, amp_model: str | None = None,
        machine: str | None = None, visualiser_tap: bool = True, muted: bool = False,
        setlist: str | None = None, song: int = 0, rig_bytes: bytes | None = None,
        quantum: int | None = None, channel_amp_models: dict[str, str] | None = None,
    ) -> Outcome:
        """Start a rig and hold it. Refused, compiled and planned by
        `rig.prepare_launch`, which refuses a second rig (the agent's own
        included, through the state file it wrote) before anything starts.
        `visualiser_tap` False is `--no-visualiser-tap`; `muted` is
        `--muted`, the master started muted (Mute all, #224); `setlist` and
        `song` are `--setlist --song`, the setlist the agent follows (#224).
        `rig_bytes`, never a CLI argument, is the rig as it was playing, for
        a restart whose `up` failed (`restart`)."""
        warnings: list[str] = []
        # Python 3.11 is the package's floor because of `process_group`: without
        # it a child cannot be put into the holder's group except by running
        # Python between fork and exec, which is the deadlock this module exists
        # to avoid.
        self.doing = "preparing the rig (rig.prepare_launch: compiling it, reading the graph, the amp, the plan)"
        self._mark(self.doing)
        try:
            launch = await asyncio.to_thread(
                self.world.prepare, config_name, amp=amp,
                amp_model=amp_model, warn=warnings.append,
                visualiser_tap=visualiser_tap, **({"machine": machine} if machine else {}),
                **({"muted": True} if muted else {}),
                **({"setlist": setlist, "song": song} if setlist else {}),
                **({"rig_bytes": rig_bytes} if rig_bytes is not None else {}),
                **({"quantum": quantum} if quantum is not None else {}),
                **({"channel_amp_models": channel_amp_models} if channel_amp_models else {}),
            )
        except Exception as exc:
            if not _plain(exc):
                raise
            # A refusal keeps the warnings said on the way to it.
            return Outcome(False, 1, "", _with_warnings(warnings, str(exc)))
        return await self._start(launch, warnings)

    async def _start(self, launch: "rig_module.Launch", warnings: list[str]) -> Outcome:
        world = self.world
        self.sound_stops()  # prepared, past `up`'s refusals: the children start now
        logs = world.log_dir()
        logs.mkdir(parents=True, exist_ok=True)
        env = _rig_env(launch)
        holder = world.spawn(world.holder, cwd=launch.root, env=env, log=None, process_group=0)
        held = Held(launch=launch, holder=holder, logs=logs,
                    tap_leases=vistap.Leases(world.tap_lease, world.tap_linger))
        self.held, self.crashed, self.problems, self.dry = held, [], [], None
        self.dry_channels = {}
        self.sleep_lock_lost = self.power_hold_lost = None
        self.tap_refused = self.tap_stopped = None
        self.qpwgraph_attempts = None
        held.task = asyncio.create_task(self._watch(held))
        abandoned = threading.Event()

        def step(doing: str) -> None:
            self.doing = doing
            self._mark(doing)

        def attempts(count: int) -> None:
            self.qpwgraph_attempts = count

        try:
            _, problems, failure = await asyncio.to_thread(
                rig_module.start_children, launch, env=env, logs=logs,
                spawn=functools.partial(world.spawn, process_group=held.pgid),
                launch_qpwgraph=functools.partial(world.launch_qpwgraph, process_group=held.pgid),
                keep_qpwgraph=functools.partial(world.keep_qpwgraph, process_group=held.pgid),
                sushi_ready=world.sushi_ready,
                link_problems=world.link_problems, replay_amp=world.replay_amp,
                replay_channel_amp=world.replay_channel_amp, channel_amp_problems=world.channel_amp_problems,
                on_start=held.add, step=step, abandoned=abandoned.is_set,
                say=self._say, qpwgraph_attempts=attempts,  # each retry in the agent's log (#349)
            )
            if failure is None:
                record = held.provisional()
                write_state(record)
                held.record = record
                # Exits not yet seen happened while it started: the start's,
                # warned of above, and now a rig's crashes like any other,
                # since there is a state file for `restart` to bring back.
                self._sweep(held)
                held.start_link_warned = any(_LINKS_NOT_MADE.match(p) for p in problems)
                held.ready = True
                for exited in held.startup_exits:
                    # Seen before the state file existed: stamped with the run now.
                    exited.update(pgid=held.pgid, started_at=record.get("started_at"))
                    if exited["name"] in rig_module.HOLDS:
                        self._lock_lost(exited)
                        continue
                    self.crashed.append(exited)
                    self._say(crash_message(exited))
                    if is_amp_child(exited["name"]):
                        self._dry_after(held, exited)
        except BaseException:
            # Whatever did start must not be left running, even on a bug or a
            # cancellation (the step's deadline); the exception is then the
            # caller's to report.
            abandoned.set()
            self._torn = await self._tear_down(held)
            raise
        if failure is not None:
            # A child that exited during a start that failed belongs to the
            # failure: there is no rig to restart, so it is said here and not
            # recorded as a crash.
            self._sweep(held)
            said = " ".join([failure, *problems]).lower()
            # The sleep lock's exit is no cause of a failed start (B6), nor
            # the power hold's: not listed beside the failure as if it were.
            also = [
                f"{e['name']} {_how(e)} while starting; see {e['log']}"
                for e in held.startup_exits if e["name"].lower() not in said and e["name"] not in rig_module.HOLDS
            ]
            torn = await self._tear_down(held)
            reason = failure + "".join(f"\n{line}" for line in also) + (f"\n{torn}" if torn else "")
            return Outcome(False, 1, "", _with_warnings(warnings + problems, reason))
        return Outcome(
            True, 0, rig_module.up_summary(launch.config_name, held.record or {}),
            "".join(f"warning: {w}\n" for w in warnings + problems),
        )

    # ------------------------------------------------------------------- down

    async def down(self, force: bool = False) -> Outcome:
        """Stop the rig, through `rig.down`, the CLI's own. For the rig this
        agent holds it is handed the state file when that names the held
        group, and the agent's own record of the group when the file is gone
        or was never written, so what the agent holds is stopped whatever the
        file says. Any other rig is stopped through the state file, as the CLI
        stops it: one started without the agent, or by an agent before this."""
        held = self.held
        state = None
        if held is not None and pgid_alive(held.pgid):
            recorded = read_state()
            state = recorded if recorded and recorded.get("pgid") == held.pgid else held.provisional()
            held.stopping = True
        self.doing = "stopping the rig (rig.down: the shutdown escalation)"
        self._mark(self.doing)
        self.sound_stops()
        out, err = io.StringIO(), io.StringIO()
        # In a thread: the escalation sleeps. Exited children are reaped by the
        # watch on the loop meanwhile, since a zombie still counts as a member
        # of its group and the escalation would otherwise run in full.
        code = None
        hung = self._hung()
        if hung:
            print("Sushi is not answering, so it is not waited for: SIGKILL after half a second.", file=out)
        try:
            # The children of the agent's own in the group are reaped as it
            # is polled (`_reap`): a zombie still counts as a member, so one the
            # watch does not know made the stop fail as "survived SIGKILL", and
            # the rig and its dry links stayed held (#439's CI). A rig the
            # agent does not hold (started --direct, or by an agent before
            # this) is stopped with no `poll`: `rig.down` then reaps the
            # group itself where the agent is a reaper (pid 1, a subreaper),
            # the only way an orphan in that group is the agent's (L2), and
            # the agent holds no Popen in it whose status that could take.
            code = await asyncio.to_thread(lambda: rig_module.down(
                force, out=out, err=err, state=state, **({"hung": True} if hung else {}),
                **({"poll": lambda: self._reap(held)} if held is not None else {})))
        finally:
            # A stop that failed, or was abandoned at LIFECYCLE_TIMEOUT (the
            # await is cancelled, so nothing after it runs), leaves the rig
            # watched again: left `stopping`, every later crash of a rig still
            # playing would pass as part of the stop and /health would say
            # nothing. A crash wrongly reported is the safer mistake.
            if held is not None and code != 0:
                held.stopping = False
        if held is not None and code == 0:
            await self._settle(held)
            # A graph problem was the rig's that is down now (#344's review).
            self.problems = [p for p in self.problems if p["kind"] not in ("stuck", "graph")]
            self.dry = None
            self.dry_channels = {}
            self.sleep_lock_lost = self.power_hold_lost = None
        return Outcome(code == 0, code, out.getvalue(), err.getvalue())

    def _hung(self) -> bool:
        """`sushi_hung`, and False if asking it fails: a stop is never refused
        for it."""
        try:
            return bool(self.sushi_hung())
        except Exception:  # noqa: BLE001 -- the polite stop, as before
            return False

    async def restart_amp(
        self, project: str, values: dict[str, float], *, model: str | None, override: str | None,
    ) -> AmpRestart:
        """Restart Carla alone, in the held group, on another model: the rest
        of the rig plays on, and the sound stops only for as long as Carla
        takes to stop and start (not measured: no Carla was to hand).

        1. Refused, with Carla untouched, unless this agent holds a rig that
           is up and planned an amp, its project can be read (to put back),
           and the state file names the held group: the run as it is now,
           a live switch's config included, is what the new model is
           recorded into, never the rig `up` first started.
        2. Carla is stopped by its pid and what it started (`stop_child`),
           its exit marked as the restart's. One that will not stop is a
           failure, and nothing is started over it.
        3. `project` (amp.carla_project's text) replaces the planned project
           file, and Carla is started from it by `rig.start_child`, into the
           group, as `start_children` starts it; `World.replay_amp` sends
           `values` once its OSC answers. Carla exiting, or its OSC never
           answering, is a failure.
        4. On a failure after Carla was stopped, the previous project is put
           back and Carla is started from it the same way, so the player
           gets the old amp back rather than none; `restored` says whether
           that worked.
        5. Then the patchbay's links are checked (`World.link_problems`,
           which waits for them): qpwgraph keeps its patch, so it should wire
           the new Carla's ports as they appear, and a link it did not remake
           is a guitar that is dry or silent, said in `problems`. The
           amp's own two links, which that check leaves to it (`_amp_links`),
           are waited for (`World.amp_wired`): a Carla that plays unlinked is not
           healed, the guitar is linked dry again, and the answer is not-ok,
           `not_linked` (the review of #329).
        6. On success the state file is rewritten (`rig.amp_restarted_state`)
           when it names the held group, and the held launch follows, so
           `restart` keeps the model and /health names the new pid.

        `model` None restarts the amp on the model it plays (POST
        /amp/restart, after it exited): only the pid is recorded. A Carla
        that has already exited is not signalled (its pid may be another
        process's by now). The dry links made when it exited (`_go_dry`)
        are removed before Carla is stopped or started, so they never sound
        under its own; one that cannot be removed refuses the restart
        (`dry_stuck`), with the guitar linked dry again. If no amp comes
        back, the guitar is linked dry again.

        The caller holds the agent's lifecycle lock; this bounds itself by the
        shutdown escalation and replay_amp's own wait, twice at most."""
        held = self.held
        if held is None or not held.ready or held.stopping:
            return AmpRestart(False, (
                "this agent does not hold a running rig, so it cannot restart its amp: a rig "
                "started with 'up --direct', or by an agent before this one, is restarted whole "
                "(POST /rig/restart)"), code="not_held")
        planned = next((c for c in held.launch.children if c.get("name") == "amp"), None)
        path = rig_module.amp_project_of(held.launch.children)
        child = held.children.get("amp")
        if planned is None or path is None or child is None:
            return AmpRestart(False, "the rig was started with no amp, so there is no Carla to restart",
                              code="no_amp")
        world = self.world
        try:
            previous, recorded = await asyncio.to_thread(lambda: (path.read_text(), read_state()))
        except OSError as exc:
            return AmpRestart(False, f"the amp's project {path} cannot be read ({exc}), so the model "
                                     "it plays could not be put back: not restarted",
                              code="project_unreadable")
        if not recorded or recorded.get("pgid") != held.pgid:
            return AmpRestart(False, (
                "the state file does not name the rig this agent holds (it is gone, or names group "
                f"{(recorded or {}).get('pgid')} and not {held.pgid}), so the new model could not be "
                "recorded for restart to keep: not restarted. POST /rig/restart writes it again"),
                code="no_state")
        env = _rig_env(held.launch)
        named = model or "its model"
        held.restarting.add("amp")
        try:
            self.sound_stops()  # the dry links go, then Carla: past every refusal that leaves it playing
            had_dry = bool((self.dry or {}).get("links"))
            unlinked = await self._undry(held)
            if unlinked:
                # Carla started next to a dry link plays the dry guitar under
                # the amped one (the review of #329): refused, and the guitar
                # linked dry again, whole, as it was.
                await self._go_dry(held, None)
                return AmpRestart(False, (
                    "the dry links could not all be removed (" + "; ".join(unlinked) + "), so no Carla was "
                    "started next to them: the dry guitar would sound under the amped one. The guitar is "
                    "linked dry again; POST /rig/restart restarts the rig"), code="dry_stuck")
            left = []
            if child.exit is None:
                self.doing = f"stopping the amp (Carla, pid {child.proc.pid})"
                left = await asyncio.to_thread(stop_child, child.proc, world.shutdown_steps)
            self._sweep(held)
            if left:
                if had_dry:
                    # The dry links went first: back as they were, or the
                    # guitar is silent beside a Carla that would not stop
                    # (B5's review).
                    await self._go_dry(held, None)
                return AmpRestart(False, (
                    f"Carla would not stop: pid(s) {', '.join(map(str, left))} are still running, so "
                    "no new Carla was started over it. The amp may be half there: POST /rig/restart"),
                    restored=False, code="would_not_stop")
            failure = await self._start_amp(held, planned, env, path, project, values)
            if failure is None:
                problems = await self._amp_links(held)
                unwired = await self._amp_unwired(held)
                if unwired is not None and self._gone(held, "amp"):
                    # Exited while its links were waited for (part 4's second
                    # review, L1): a start that failed, not a Carla left
                    # unlinked, and its model never recorded, so `restart`
                    # does not bring the model that crashed back.
                    failure = f"Carla exited once it had started on {named} ({'; '.join(unwired)})"
                else:
                    await self._record_amp(held, recorded, model=model, override=override)
                    if unwired is not None:
                        return await self._played_unlinked(held, unwired, problems, restored=None)
                    self._healed(held)
                    return AmpRestart(True, pid=held.children["amp"].proc.pid, problems=tuple(problems))
            self._say(f"the amp did not come up on {named}: {failure}; putting the previous model back")
            back = await self._start_amp(held, planned, env, path, previous, values)
            if back is None:
                problems = await self._amp_links(held)
                unwired = await self._amp_unwired(held)
                if unwired is not None and self._gone(held, "amp"):
                    back = "Carla exited once it had started on the previous model (" + "; ".join(unwired) + ")"
                else:
                    await self._record_amp(held, recorded, model=None, override=None)
                    if unwired is not None:
                        return await self._played_unlinked(held, unwired, problems, restored=True,
                                                           failure=failure)
                    self._healed(held)
                    return AmpRestart(False, failure, pid=held.children["amp"].proc.pid, restored=True,
                                      problems=tuple(problems), code="did_not_start")
            await self._go_dry(held, None)
            dry = bool((self.dry or {}).get("links"))
            said = (f"the amp did not come back on its previous model either: {back}. There is NO AMP "
                    "in the signal path, so the guitar is "
                    + ("playing dry, linked straight into Sushi" if dry else "SILENT (it could not be linked dry)")
                    + ": POST /amp/restart tries again, POST /rig/restart restarts the rig")
            self._say(said)
            self.problems.append({"kind": "no_amp", "at": _now(), "message": said})
            return AmpRestart(False, f"{failure}; and {said}", restored=False, code="did_not_start")
        finally:
            # Seen while still marked, so a Carla that this restart stopped,
            # or that failed to come up, is the restart's and not a crash.
            self._sweep(held)
            held.restarting.discard("amp")
            self.doing = None

    @staticmethod
    def _gone(held: Held, name: str) -> bool:
        """Whether the held child `name` (a Carla just started) has exited."""
        child = held.children.get(name)
        return child is not None and child.proc.poll() is not None

    async def _amp_unwired(self, held: Held) -> "list[str] | None":
        """What of the new Carla's own links is missing once qpwgraph has had
        its settle to make them (`World.amp_wired`): None when the guitar
        goes into NAM and NAM into Sushi, or when a look with qpwgraph
        running fails (`_amp_links` and the page's own look say so).
        `_amp_links` leaves the amp's links to this (and until #274
        `link_problems` never checked them), so without this an amp
        restarted unlinked was healed and said playing while the guitar was
        silent (the review of #329).

        With no qpwgraph running (it exits on its own, #14), nothing makes
        the links: one look with no wait (`World.amp_links_now`), and a look
        that fails, or a patchbay file that cannot be read, is taken as
        unlinked too, since nothing would have linked it (B5's review: Carla restarted with qpwgraph dead was healed, the
        dry links gone, the guitar silent).

        A Carla that has exited by then is a failure too (#128 part 4's
        review, L3): it was once read as "nothing to look at", and the
        restart answered ok with no amp playing."""
        amp = held.children.get("amp")
        running = {name for name, child in list(held.children.items())
                   if child.exit is None and child.proc.poll() is None}
        if amp is None:
            return None
        if "amp" not in running:
            # Gone before its links were looked at (#128 part 4's review, L3):
            # nothing plays through it, so it is no success.
            return [_exited_before_its_links(amp)]
        patchbay = rig_module._patchbay_in(held.launch.children, held.launch.root)
        if "qpwgraph" not in running:
            self.doing = "looking at the new Carla's links (no qpwgraph runs to make them)"
            try:
                said = await asyncio.to_thread(self.world.amp_links_now, patchbay)
            except Exception as exc:  # noqa: BLE001 -- said as the reason
                said = {"wired": None, "problems": [f"{type(exc).__name__}: {exc}"]}
            if said is not None and said.get("wired") is True:
                return None
            if said is None:
                # No patchbay file to read: nothing says the links are there,
                # and nothing runs to make them (#330's re-review).
                said = {"problems": ["the amp's patchbay file could not be read"]}
            return ["qpwgraph is not running, so nothing links Carla"
                    + (": " + "; ".join(said["problems"]) if said.get("problems") else "")]
        self.doing = "waiting for the patchbay to link the new Carla"
        try:
            said = await asyncio.to_thread(self.world.amp_wired, patchbay)
        except Exception:  # noqa: BLE001 -- cannot tell: not a reason to go dry
            return None
        if said is None or said.get("wired") is not False:
            return None
        return list(said.get("problems") or ["the amp's links were not made"])

    async def _played_unlinked(
        self, held: Held, unwired: list[str], problems: list[str], *, restored: "bool | None",
        failure: str | None = None,
    ) -> AmpRestart:
        """Carla came up, but the patchbay did not link it: that Carla is
        stopped again, useless unlinked, so nothing that links it later sums
        it with the dry guitar (B5's review); the guitar is linked dry again
        (`_go_dry`; not beside a Carla that would not stop, which leaves it
        silent until a rig restart), an earlier exit of the amp stays in `crashed`, and the
        restart answers not-ok (`not_linked`), with `restored` as given and
        `pid` None once that Carla has stopped, or its pid when it would not
        stop and still runs (#334's review). Called inside `restart_amp`, so
        the stop is the restart's and not a crash."""
        child = held.children["amp"]
        gone = child.proc.poll() is not None  # exited of itself: its pid is not signalled again
        left = []
        if not gone:
            self.doing = f"stopping the unlinked Carla (pid {child.proc.pid})"
            left = await asyncio.to_thread(stop_child, child.proc, self.world.shutdown_steps)
        if left:
            # A Carla that would not stop is not linked dry beside: anything
            # that links it later would double the guitar (#330's
            # re-review). Silent, said, and only a rig restart clears it.
            said = ("Carla started, but its links were not made (" + "; ".join(unwired) + "), and it would "
                    f"not stop: pid(s) {', '.join(map(str, left))} are still running, so the guitar was not "
                    "linked dry beside it and is SILENT. POST /rig/restart is needed")
        else:
            await self._go_dry(held, None)
            dry = bool((self.dry or {}).get("links"))
            said = ("Carla started, but its links were not made (" + "; ".join(unwired) + "), so "
                    + ("" if gone else "it was stopped again and ") + "the guitar "
                    + ("is linked dry again, straight into Sushi" if dry else "is SILENT (it could not be linked dry)")
                    + ": POST /amp/restart tries again, POST /rig/restart restarts the rig")
        self._say(said)
        self.problems.append({"kind": "no_amp", "at": _now(), "message": said})
        return AmpRestart(False, f"{failure}; and {said}" if failure else said,
                          pid=child.proc.pid if left else None,
                          restored=restored, problems=tuple(problems), code="not_linked")

    def _healed(self, held: Held, name: str = "amp") -> None:
        """An amp playing again after it exited: its exits in this run are
        no longer what the rig is, so they leave `crashed` (the journal
        keeps the line `crash_message` said), and the page stops saying the
        amp exited."""
        run = self._run_of(held)
        before = len(self.crashed)
        self.crashed = [r for r in self.crashed if not (
            r.get("name") == name and r.get("pgid") == run["pgid"] and r.get("started_at") == run["started_at"])]
        if len(self.crashed) != before:
            self._say("the amp is back: the guitar plays through it again" if name == "amp" else
                      f"channel {name[len(CHANNEL_CHILD_PREFIX):]}'s amp is back: it plays through it again")
            self.changed()

    async def _start_amp(
        self, held: Held, planned: dict[str, Any], env: dict[str, str], path: Path, project: str,
        values: dict[str, float],
    ) -> str | None:
        """Write `project`, start Carla from it into the held group and replay
        `values`: None once it plays, or what went wrong (with anything that
        did start stopped again, so a second try starts clean)."""
        world = self.world
        self.doing = "starting the amp (Carla) and restoring its knobs"

        def start() -> str | None:
            path.write_text(project)
            try:
                proc, log = rig_module.start_child(
                    planned, root=held.launch.root, env=env, logs=held.logs,
                    spawn=functools.partial(world.spawn, process_group=held.pgid))
            except OSError as exc:
                return f"Carla did not start: {exc}"
            held.add("amp", proc, log)
            try:
                world.replay_amp(dict(values))
                failed = None
            except Exception as exc:  # noqa: BLE001 -- said, and the old model is put back
                failed = f"its knobs could not be restored ({exc})"
            if proc.poll() is not None:
                # Not `startup_exit_problem`'s words, which say there is no
                # amp: the caller may yet bring the previous model back.
                failed = f"Carla exited as it started (status {proc.returncode}): see {log}"
            if failed is not None and proc.poll() is None:
                stop_child(proc, world.shutdown_steps)
            return failed

        return await asyncio.to_thread(start)

    async def _amp_links(self, held: Held, leave: str = "amp") -> list[str]:
        """The patchbay's links, checked as `start_children` checks them once
        the rig is up: only when qpwgraph is one of the children running.
        The amp's own links are left out, as if it were not running: they
        are `_amp_unwired`'s, which decides on them, and checked here too
        (since #274 the check takes `NAM` to the amp) a Carla left unlinked
        would wait out the settle twice and be said twice. `leave` is the
        amp child restarted: a channel's own (#128) is `amp-<channel>`."""
        running = {name for name, child in list(held.children.items())
                   if child.exit is None and child.proc.poll() is None and name != leave}
        if "qpwgraph" not in running:
            return []
        self.doing = "checking the patchbay's other links after the amp restarted"
        try:
            return await asyncio.to_thread(
                self.world.link_problems, held.launch.children, held.launch.root, running,
                held.launch.rig_source is not None)
        except Exception as exc:  # noqa: BLE001 -- a check that cannot run is said, not fatal
            return [f"could not check the patchbay's links after the amp restarted: {exc}"]

    async def _record_amp(
        self, held: Held, recorded: dict[str, Any], *, model: str | None, override: str | None,
    ) -> None:
        """The state file, and the held launch, after Carla was restarted: the
        new pid always, and the model when it changed (None: it was put back).

        Written over the run as it is now: the state file as it reads now if
        it still names the held group, else as it read when the restart began
        (`recorded`, checked then to name it). Never `held.provisional()`,
        which is the rig `up` started, with a fresh `started_at`: after a live
        switch that would bring the switched-from rig back on `restart`, and
        reseed the amp from its config. Off the loop: it reads and writes."""
        pid = held.children["amp"].proc.pid

        def write() -> dict[str, Any]:
            now = read_state()
            base = now if now and now.get("pgid") == held.pgid else recorded
            if model is None:
                updated = {**base, "children": {**(base.get("children") or {}), "amp": pid}}
            else:
                updated = rig_module.amp_restarted_state(base, model=model, override=override, pid=pid)
            write_state(updated)
            return updated

        held.record = await asyncio.to_thread(write)
        if model is not None:
            held.launch = dataclasses.replace(held.launch, amp_model=model, amp_model_requested=override)

    # ------------------------------------------- one channel's own amp (#128)

    async def restart_channel_amp(
        self, channel: str, values: dict[str, float], *, project: str | None = None,
        model: str | None = None, override: str | None = None,
    ) -> AmpRestart:
        """Restart one channel's own Carla alone (#128 part 4), on the model it
        plays, in the held group: the rest of the rig plays on, the other
        channels' amps included, and that channel's sound stops only while
        its Carla stops and starts (not measured on the rig).

        As `restart_amp`, for `amp-<channel>`:
        1. Refused, with that Carla untouched, unless this agent holds a rig
           that is up with that channel's amp planned, and the state file
           names the held group.
        2. The channel's dry links, made when its Carla exited
           (`_go_dry_channel`), are removed first, so the dry channel never
           sounds under the amped one; one that will not go refuses the
           restart (`dry_stuck`), the channel linked dry again.
        3. Its Carla is stopped by its pid (`stop_child`), if it still runs;
           one that will not stop is a failure, and nothing is started over
           it.
        4. It is started again by `rig.start_child` from its plan, the same
           command, project and environment (its engine name and OSC port)
           `up` gave it; `World.replay_channel_amp` sends `values`; the check
           of its names and ports (`World.channel_amp_problems`) is said in
           `problems`. Carla exiting, or its knobs not going, is a failure.
        5. Its own links are waited for (`World.amp_wired`, for its client):
           one that plays unlinked is stopped again (`not_linked`).
        6. On success the state file's children name the new pid.
        On any failure after its Carla was stopped, the channel is linked dry
        again.

        With `project` (amp.carla_project's text for the channel's plugin
        name), a model change of that channel's amp alone (#128 part 5): its
        planned project file is read first (to put back; unreadable refuses,
        `project_unreadable`) and replaced once its Carla has stopped. On
        success `model` (stored as `prepare` stores it) is recorded as what
        the channel runs, and `override` as what `restart` brings back (None:
        the rig file's own model, so none is kept), in the state file and in
        the held launch. A new Carla that does not start has the previous
        project put back and started the same way; `restored` says whether
        that worked. The caller holds the agent's lifecycle lock."""
        from .amp import amp_child

        held = self.held
        if held is None or not held.ready or held.stopping:
            return AmpRestart(False, (
                "this agent does not hold a running rig, so it cannot restart a channel's amp: a rig "
                "started with 'up --direct', or by an agent before this one, is restarted whole "
                "(POST /rig/restart)"), code="not_held")
        name = amp_child(channel)
        planned = next((c for c in held.launch.children if c.get("name") == name), None)
        amp = next((a for a in held.launch.channel_amps if a.get("child") == name), None)
        child = held.children.get(name)
        if planned is None or amp is None or child is None:
            return AmpRestart(False, f"channel {channel} has no amp of its own in the rig this agent holds, so "
                                     "there is no Carla to restart", code="no_amp")
        recorded = await asyncio.to_thread(read_state)
        if not recorded or recorded.get("pgid") != held.pgid:
            return AmpRestart(False, (
                "the state file does not name the rig this agent holds (it is gone, or names group "
                f"{(recorded or {}).get('pgid')} and not {held.pgid}), so the new Carla could not be "
                "recorded: not restarted. POST /rig/restart writes it again"), code="no_state")
        path = Path(str((planned.get("command") or [""])[-1])) if project is not None else None
        previous = None
        if path is not None:
            try:
                previous = await asyncio.to_thread(path.read_text)
            except OSError as exc:
                return AmpRestart(False, f"channel {channel}'s amp's project {path} cannot be read ({exc}), so "
                                         "the model it plays could not be put back: not restarted",
                                  code="project_unreadable")
        world = self.world
        env = _rig_env(held.launch)
        client = str(amp.get("client") or CLIENT_PREFIX + channel)
        record = {"name": name}
        held.restarting.add(name)
        try:
            self.sound_stops()
            had_dry = bool((self.dry_channels.get(channel) or {}).get("links"))
            unlinked = await self._undry_channel(held, channel)
            if unlinked:
                await self._go_dry_channel(held, record)
                return AmpRestart(False, (
                    "the channel's dry links could not all be removed (" + "; ".join(unlinked) + "), so no "
                    f"Carla was started next to them: the dry channel would sound under the amped one. "
                    f"Channel {channel} is linked dry again; POST /rig/restart restarts the rig"),
                    code="dry_stuck")
            left = []
            if child.exit is None:
                self.doing = f"stopping channel {channel}'s amp (Carla, pid {child.proc.pid})"
                left = await asyncio.to_thread(stop_child, child.proc, world.shutdown_steps)
            self._sweep(held)
            if left:
                if had_dry:
                    await self._go_dry_channel(held, record)
                return AmpRestart(False, (
                    f"channel {channel}'s Carla would not stop: pid(s) {', '.join(map(str, left))} are still "
                    "running, so no new Carla was started over it: POST /rig/restart"),
                    restored=False, code="would_not_stop")
            failure, problems = None, []
            if path is not None:
                try:
                    await asyncio.to_thread(path.write_text, project)
                except OSError as exc:
                    failure = f"its new project could not be written ({exc})"
            if failure is None:
                failure, problems = await self._start_channel_amp(held, planned, amp, env, values)
            unwired = None
            if failure is None:
                problems += await self._amp_links(held, leave=name)
                unwired = await self._channel_amp_unwired(held, name, client)
                if unwired is not None and self._gone(held, name):
                    # Exited while its links were waited for: a start that
                    # failed, its model never recorded (part 4's second
                    # review, L1), and the previous one put back.
                    failure = "its Carla exited once it had started (" + "; ".join(unwired) + ")"
            if failure is not None and path is not None and previous is not None:
                back = await self._channel_amp_put_back(held, planned, amp, env, values, path, previous,
                                                        recorded, client)
                if back is not None:
                    said = (f"channel {channel}'s amp's model was not changed ({failure}): its previous model "
                            "was brought back")
                    self._say(said)
                    return AmpRestart(False, said, pid=back, restored=True, problems=tuple(problems),
                                      code="did_not_start")
            if failure is None:
                await self._record_channel_amp(held, recorded, name,
                                               **({"model": model, "override": override}
                                                  if project is not None else {}))
                if unwired is None:
                    self._healed(held, name)
                    return AmpRestart(True, pid=held.children[name].proc.pid, problems=tuple(problems))
                failure = "its Carla started, but its links were not made (" + "; ".join(unwired) + ")"
                new = held.children[name]
                self.doing = f"stopping channel {channel}'s unlinked Carla (pid {new.proc.pid})"
                left = await asyncio.to_thread(stop_child, new.proc, world.shutdown_steps)
                if left:
                    said = (f"{failure}, and it would not stop: pid(s) {', '.join(map(str, left))} are still "
                            f"running, so channel {channel} was not linked dry beside it and is SILENT. "
                            "POST /rig/restart is needed")
                    self._say(said)
                    self.problems.append({"kind": "no_amp", "at": _now(), "message": said})
                    return AmpRestart(False, said, pid=new.proc.pid, restored=False, problems=tuple(problems),
                                      code="not_linked")
                code = "not_linked"
            else:
                code = "did_not_start"
            await self._go_dry_channel(held, record)
            said = f"channel {channel}'s amp did not come back ({failure}): {record.get('means') or 'no amp'}"
            self._say(said)
            self.problems.append({"kind": "no_amp", "at": _now(), "message": said})
            return AmpRestart(False, said, restored=False, problems=tuple(problems), code=code)
        finally:
            self._sweep(held)
            held.restarting.discard(name)
            self.doing = None

    async def _undry_channel(self, held: Held, channel: str) -> list[str]:
        """Remove `channel`'s dry links (`_go_dry_channel`'s), once its linking
        has finished, as `_undry` does the shared amp's. What could not be
        removed."""
        from .amp import amp_child

        task = held.channel_dry_tasks.get(amp_child(channel))
        if task is not None and not task.done():
            await asyncio.gather(task, return_exceptions=True)
        dry = self.dry_channels.pop(channel, None)
        if not dry or not dry.get("links"):
            return []
        self.doing = f"removing channel {channel}'s dry links before its amp's come back"
        try:
            return await asyncio.to_thread(self.world.unlink_dry, [tuple(link) for link in dry["links"]])
        except Exception as exc:  # noqa: BLE001 -- said by the caller
            return [f"removing the dry links failed: {type(exc).__name__}: {exc}"]

    async def _start_channel_amp(
        self, held: Held, planned: dict[str, Any], amp: dict[str, Any], env: dict[str, str],
        values: dict[str, float],
    ) -> tuple[str | None, list[str]]:
        """Start a channel's Carla from its plan into the held group, replay
        `values` and check its names and ports: `(None, problems)` once it
        plays, or `(what went wrong, problems)` with what did start stopped
        again."""
        world = self.world
        name = planned["name"]
        self.doing = f"starting channel {amp.get('channel')}'s amp (Carla) and restoring its knobs"

        def start() -> tuple[str | None, list[str]]:
            try:
                proc, log = rig_module.start_child(
                    planned, root=held.launch.root, env=env, logs=held.logs,
                    spawn=functools.partial(world.spawn, process_group=held.pgid))
            except OSError as exc:
                return f"Carla did not start: {exc}", []
            held.add(name, proc, log)
            sent = {**amp, "values": dict(values)}
            failed = None
            try:
                (world.replay_channel_amp or (lambda a: rig_module._replay_amp(
                    a.get("values") or {}, port=a["osc_port"], engine=a["engine"])))(sent)
            except Exception as exc:  # noqa: BLE001 -- said, and the channel goes dry
                failed = f"its knobs could not be restored ({exc})"
            problems: list[str] = []
            if failed is None:
                try:
                    from .amp_group import identity_problems

                    problems = list((world.channel_amp_problems or identity_problems)((sent,), {name: proc}))
                except Exception as exc:  # noqa: BLE001 -- a check, never the restart's end
                    problems = [f"could not check its Carla's names and ports: {type(exc).__name__}: {exc}"]
            if proc.poll() is not None:
                failed = f"Carla exited as it started (status {proc.returncode}): see {log}"
            if failed is not None and proc.poll() is None:
                stop_child(proc, world.shutdown_steps)
            return failed, problems

        return await asyncio.to_thread(start)

    async def _channel_amp_unwired(self, held: Held, name: str, client: str) -> "list[str] | None":
        """What of a channel Carla's own links is missing once qpwgraph has
        had its settle (`World.amp_wired` for `client`), as `_amp_unwired`
        for the shared amp: None when wired or when a look fails; with no
        qpwgraph running, one look and no wait, unlinked unless it says
        wired. A Carla that has exited by then is said as such, a failure:
        the channel is linked dry and the restart answers not-ok."""
        running = {n for n, child in list(held.children.items())
                   if child.exit is None and child.proc.poll() is None}
        if name not in running:
            # Gone before its links were looked at (#128 part 4's review, L3).
            return [_exited_before_its_links(held.children[name])] if name in held.children else None
        patchbay = rig_module._patchbay_in(held.launch.children, held.launch.root)
        if "qpwgraph" not in running:
            try:
                said = await asyncio.to_thread(functools.partial(self.world.amp_links_now, patchbay, client=client))
            except Exception as exc:  # noqa: BLE001 -- said as the reason
                said = {"wired": None, "problems": [f"{type(exc).__name__}: {exc}"]}
            if said is not None and said.get("wired") is True:
                return None
            return ["qpwgraph is not running, so nothing links its Carla"
                    + (": " + "; ".join(said["problems"]) if said and said.get("problems") else "")]
        self.doing = "waiting for the patchbay to link the channel's new Carla"
        try:
            said = await asyncio.to_thread(functools.partial(self.world.amp_wired, patchbay, client=client))
        except Exception:  # noqa: BLE001 -- cannot tell: not a reason to go dry
            return None
        if said is None or said.get("wired") is not False:
            return None
        return list(said.get("problems") or ["its links were not made"])

    async def _record_channel_amp(self, held: Held, recorded: dict[str, Any], name: str, *,
                                  model: str | None = None, override: str | None = None) -> None:
        """The state file after a channel's Carla was restarted: its new pid,
        over the run as it is now (`_record_amp`'s rule). With `model`, a
        model change (`rig.channel_amp_restarted_state`), which the held
        launch follows, so a restart keeps it."""
        pid = held.children[name].proc.pid
        channel = next((a.get("channel") for a in held.launch.channel_amps if a.get("child") == name), None)

        def write() -> dict[str, Any]:
            now = read_state()
            base = now if now and now.get("pgid") == held.pgid else recorded
            if model is not None and channel is not None:
                updated = rig_module.channel_amp_restarted_state(base, channel=channel, child=name, model=model,
                                                                 override=override, pid=pid)
            else:
                updated = {**base, "children": {**(base.get("children") or {}), name: pid}}
            write_state(updated)
            return updated

        held.record = await asyncio.to_thread(write)
        if model is not None and channel is not None:
            requested = dict(held.launch.channel_amp_models_requested or {})
            if override:
                requested[channel] = override
            else:
                requested.pop(channel, None)
            held.launch = dataclasses.replace(
                held.launch, channel_amp_models_requested=requested,
                channel_amps=tuple({**a, "model": model} if a.get("child") == name else a
                                   for a in held.launch.channel_amps))

    async def _channel_amp_put_back(
        self, held: Held, planned: dict[str, Any], amp: dict[str, Any], env: dict[str, str],
        values: dict[str, float], path: Path, previous: str, recorded: dict[str, Any], client: str,
    ) -> int | None:
        """After a model change's new Carla did not start: the previous
        project put back and started the same way, linked, and its pid
        recorded. Its pid once it plays linked, or None, with what started
        stopped again (the caller then links the channel dry)."""
        name = planned["name"]
        try:
            await asyncio.to_thread(path.write_text, previous)
        except OSError:
            return None
        failure, _ = await self._start_channel_amp(held, planned, amp, env, values)
        if failure is not None:
            return None
        await self._amp_links(held, leave=name)
        if await self._channel_amp_unwired(held, name, client) is not None:
            proc = held.children[name].proc
            if proc.poll() is None:  # one that exited of itself is not signalled again
                await asyncio.to_thread(stop_child, proc, self.world.shutdown_steps)
            self._sweep(held)
            return None
        await self._record_channel_amp(held, recorded, name)
        self._healed(held, name)
        return held.children[name].proc.pid

    def keep_muted(self, muted: bool) -> None:
        """Mute all (#224) in the agent's own record of the rig it holds, as
        in the state file: a restart reads the file first and falls back to
        this record when the file is gone, which then still says it."""
        held = self.held
        if held is None:
            return
        held.launch = dataclasses.replace(held.launch, muted=muted)
        if held.record is not None:
            record = {k: v for k, v in held.record.items() if k != "muted"}
            held.record = {**record, "muted": True} if muted else record

    def keep_setlist(self, held_setlist: tuple[str, int] | None) -> None:
        """The playing setlist and its song (#224) in the agent's own record of
        the rig it holds, as `keep_muted` keeps Mute all: a restart without a
        state file then still follows it. None: no setlist."""
        held = self.held
        if held is None:
            return
        name, song = held_setlist if held_setlist is not None else (None, 0)
        held.launch = dataclasses.replace(held.launch, setlist=name, song=song)
        if held.record is not None:
            record = {k: v for k, v in held.record.items() if k != "setlist"}
            held.record = {**record, "setlist": {"name": name, "song": song}} if name else record

    async def restart(self, amp: bool = False, quantum: int | None = None) -> Outcome:
        """`rig.restart`'s steps with the agent's own `down` and `up`, and its
        words. What to bring back is read from the state file first, as the
        CLI reads it -- a live switch (#93) rewrites the file to the rig it
        switched to -- and from the agent's record of a held rig whose file
        is gone. `amp` (`restart --amp`, #246) brings the amp back on a run
        started with --no-amp; `quantum` (`restart --quantum N`) brings it
        back at that quantum; the rest is as the run was asked for.

        Refused before `down` for a rig `up` would refuse
        (`World.restart_refusal`: compiled, wired, its amp's model found and
        its plugins checked), saying "plays on" only of a rig whose Sushi and
        amp are alive (`_not_sounding`). If `up` fails all the same, a rig
        whose group was running is brought back as it was
        (`rig.playing_bytes`, with the options it ran with), unless the
        failed start's group is stuck, after its logs are moved aside
        (`rig.keep_failed_logs`): the answer is still the failure, with what
        became of the rig after it, and the `up` that brought it back as
        `back`, whose warnings the agent keeps as any start's. The rig review
        of 4 Dec found a restart that left no rig at all."""
        held = self.held
        state = read_state() or (held.record if held is not None else None)
        if not state:
            return Outcome(False, 1, "", rig_module.NOTHING_TO_RESTART)
        config_name, options = rig_module.restart_arguments(state)
        previous = dict(options)
        if amp:
            options["amp"] = True
        if quantum is not None:
            options["quantum"] = quantum
        playing = rig_module.restart_is_playing(state)
        silent = self._not_sounding(state) if playing else []
        # Before `down`, so a rig `up` would refuse is never taken away for it.
        refusal = await asyncio.to_thread(self.world.restart_refusal, config_name, options,
                                          running=playing, silent=silent)
        if refusal:
            return Outcome(False, 1, "", refusal)
        # Read before `down`: the `up` after it writes over the config.
        back = await asyncio.to_thread(rig_module.playing_bytes, state) if playing else None
        said = rig_module.restart_heading(config_name) + "\n"
        stopped = await self.down()
        if not stopped.ok:
            return Outcome(False, stopped.returncode, said + stopped.stdout,
                           _joined(stopped.stderr, rig_module.NOT_RESTARTED))
        started = await self.up(config_name, **options)
        if started.ok or started.abandoned or back is None:
            return Outcome(started.ok, started.returncode, said + stopped.stdout + started.stdout,
                           stopped.stderr + started.stderr)
        if self.held is not None and self.held.stuck:
            # Its group is held, and said in /health, for `down` to stop: a
            # rig started now would replace it there (review of PR #324).
            return Outcome(False, started.returncode, said + stopped.stdout + started.stdout,
                           _joined(stopped.stderr + started.stderr, rig_module.not_brought_back_stuck(config_name, held=True)),
                           cause=started.reason)
        # The failed start's logs, kept from the children brought back.
        logs = self.world.log_dir()
        kept = await asyncio.to_thread(rig_module.keep_failed_logs, logs)
        failed = rig_module.logs_moved(stopped.stderr + started.stderr, logs, kept)
        cause = rig_module.logs_moved(started.reason, logs, kept)
        self.first_failure = cause
        again = await self.up(config_name, **previous, rig_bytes=back)
        if not again.ok:
            return Outcome(False, started.returncode, said + stopped.stdout + started.stdout + again.stdout,
                           _joined(failed, rig_module.not_brought_back(config_name, again.reason)), cause=cause)
        after = rig_module.brought_back(config_name, silent=self._not_sounding(), warnings=_warning_lines(again.stderr))
        return Outcome(False, started.returncode, said + stopped.stdout + started.stdout + again.stdout,
                       _joined(failed, after), cause=cause, back=again)

    def _not_sounding(self, state: dict[str, Any] | None = None) -> list[str]:
        """What of the rig is not alive though it needs it to sound
        (`rig.SOUNDING_CHILDREN`): of the rig this agent holds by what its
        watch knows, when `state` is that run's or is None; of any other by
        the pids `state` records (`rig.not_sounding`)."""
        held = self.held
        if held is None or (state is not None and state.get("pgid") != held.pgid):
            return rig_module.not_sounding(state or {})
        dry = self.dry is not None and self.dry.get("pgid") == held.pgid and self.dry.get("links") \
            and not self.dry.get("problems")
        def dry_channel(name: str) -> bool:
            said = self.dry_channels.get(name[len(CHANNEL_CHILD_PREFIX):]) or {}
            return bool(said.get("pgid") == held.pgid and said.get("links") and not said.get("problems"))

        sounding = [*rig_module.SOUNDING_CHILDREN,
                    *(n for n in held.children if n.startswith(CHANNEL_CHILD_PREFIX) and is_amp_child(n))]
        return [f"{name} (pid {child.proc.pid}) has exited; its log is {child.log}"
                for name in sounding
                if (child := held.children.get(name)) is not None
                and (child.exit is not None or child.proc.poll() is not None)
                # An amp gone with the guitar linked dry still sounds (B1):
                # `amp_dry` in /health says how; a channel's, `amp_dry_channels`.
                and not (name == "amp" and dry)
                and not (name.startswith(CHANNEL_CHILD_PREFIX) and dry_channel(name))]

    # -------------------------------------------------------------- watching

    def _sweep(self, held: Held) -> None:
        """Look at each process once. Each child is judged on its own: an exit
        while the agent is not stopping the rig is a crash once the rig is up,
        and the start's own before then. The holder's exit says nothing about
        the children and is a problem of its own."""
        for child in list(held.children.values()):
            if child.exit is not None or child.proc.poll() is None:
                continue
            if child.on_purpose:
                # Stopped, or refused, on purpose: never a crash. Its exit is
                # kept for the watch's count, named by the launch rather than
                # by reading the state file on the loop.
                child.exit = exit_record(
                    child.name, child.proc.pid, child.proc.returncode, at=_now(), phase="running",
                    config_name=held.launch.config_name, log=child.log, **self._run_of(held))
                continue
            child.exit = exit_record(
                child.name, child.proc.pid, child.proc.returncode, at=_now(),
                phase="running" if held.ready else "startup",
                config_name=self._running_name(held), log=child.log, **self._run_of(held),
            )
            if held.stopping or child.name in held.restarting:
                continue
            if held.ready and child.name in rig_module.HOLDS:
                self._lock_lost(child.exit)
            elif held.ready:
                self.crashed.append(child.exit)
                self._say(crash_message(child.exit))
                if is_amp_child(child.name):
                    self._dry_after(held, child.exit)
                self.changed()
            else:
                held.startup_exits.append(child.exit)
        if held.holder_exit is None and held.holder.poll() is not None:
            held.holder_exit = exit_record(
                "group holder", held.pgid, held.holder.returncode, at=_now(), phase="running",
                config_name=self._running_name(held), log=None, **self._run_of(held),
            )
            if not held.stopping:
                message = (
                    f"the group holder of {held.holder_exit['config_name']} (pid {held.pgid}) "
                    f"{_how(held.holder_exit)} at {held.holder_exit['at']}, though nothing asked it "
                    "to. The children are still watched, each on its own, but `sushi-rig status` "
                    "now reads the rig as orphaned and `up` refuses until `down` stops the group "
                    "(POST /rig/down, or sushi-rig down)"
                )
                self.problems.append({"kind": "holder_lost", "at": held.holder_exit["at"], "message": message})
                self._say(message)

    def _lock_lost(self, record: dict[str, Any]) -> None:
        """The sleep lock exited on its own (B6), or the power hold: kept as
        `sleep_lock_lost` or `power_hold_lost` and said once on stderr,
        never a crash (see `sleep_lock_lost`)."""
        if record["name"] == rig_module.POWER_HOLD:
            self.power_hold_lost = record
        else:
            self.sleep_lock_lost = record
        self.changed()
        self._say(f"{record['name']} (pid {record['pid']}) {how_it_ended(record)}: {record.get('means')}"
                  + (f"; its log is {record['log']}" if record.get("log") else "")
                  + ". The rig plays on; nothing was done about it.")

    def _run_of(self, held: Held) -> dict[str, Any]:
        """The held run's group and start, for an exit record (`same_run`),
        from the record the start wrote: a live switch and an amp restart
        rewrite the state file and keep its `started_at`, so the start's is
        the run's. None yet for a start's own exit, stamped once it is up.
        Not read from the file: this runs on the loop."""
        return {"pgid": held.pgid, "started_at": (held.record or {}).get("started_at")}

    def _running_name(self, held: Held) -> str:
        """The held rig's name as it is now: the state file's, which a live
        switch rewrites, when it names the held group."""
        recorded = read_state()
        if recorded and recorded.get("pgid") == held.pgid and recorded.get("config_name"):
            return str(recorded["config_name"])
        return held.launch.config_name

    # ------------------------------------------------------------ playing dry

    def _dry_after(self, held: Held, record: dict[str, Any] | None) -> None:
        """Start linking the guitar dry for the amp's exit `record` (None for
        an amp restart that left no amp), on the loop: `_go_dry`."""
        name = (record or {}).get("name")
        if isinstance(name, str) and name.startswith(CHANNEL_CHILD_PREFIX):
            # A channel's own amp (#128): that channel alone, the rest playing on.
            held.channel_dry_tasks[name] = asyncio.ensure_future(self._go_dry_channel(held, record))
            return
        held.dry_task = asyncio.ensure_future(self._go_dry(held, record))

    async def _dry_links(self, held: Held, client: str = AMP_NODE) -> tuple[list[list[str]], list[str]]:
        """Link straight into Sushi what the amp whose client is `client`
        stood in front of (`World.link_dry`), and look again a moment later:
        `(the links kept, the problems)`. `_go_dry`'s and `_go_dry_channel`'s."""
        patchbay = rig_module._patchbay_in(held.launch.children, held.launch.root)
        try:
            done = await asyncio.to_thread(
                *((self.world.link_dry, patchbay) if client == AMP_NODE else (self.world.link_dry, patchbay, client)))
        except Exception as exc:  # noqa: BLE001 -- said, never the watch's end
            done = {"links": [], "problems": [f"linking the guitar dry failed: {type(exc).__name__}: {exc}"]}
        links = [list(link) for link in done.get("links") or []]
        problems = list(done.get("problems") or [])
        if links and not (self.held is not held or held.stopping):
            # Looked at again a moment later (the review of #329): a qpwgraph
            # that is exclusive after all (its own config, not `-n`) takes a
            # link its file does not name away, and the guitar is silent
            # while this says dry.
            await asyncio.sleep(self.world.dry_recheck)
            try:
                gone = await asyncio.to_thread(self.world.dry_gone, [tuple(link) for link in links])
            except Exception as exc:  # noqa: BLE001 -- said, the links kept as made
                problems.append(f"the dry links could not be looked at again: {type(exc).__name__}: {exc}")
                gone = []
            if gone:
                gone = [tuple(link) for link in gone]
                links = [link for link in links if tuple(link) not in gone]
                problems.append("taken away again within a second, by qpwgraph or another patchbay: "
                                + ", ".join(f"{a} -> {b}" for a, b in gone))
        return links, problems

    async def _go_dry_channel(self, held: Held, record: dict[str, Any]) -> None:
        """A channel's own amp has gone (#128): link that channel straight
        into Sushi from its socket, as `_go_dry` does for the shared amp, and
        say it loudly, by channel. The other channels' amps play on: each is
        a Carla of its own. In /health as `amp_dry_channels`."""
        child = record["name"]
        channel = child[len(CHANNEL_CHILD_PREFIX):]
        planned = next((a for a in held.launch.channel_amps if a.get("child") == child), {})
        links, problems = await self._dry_links(held, str(planned.get("client") or CLIENT_PREFIX + channel))
        if self.held is not held or held.stopping:
            return
        self.dry_channels[channel] = {"at": _now(), "links": links, "problems": problems,
                                      "pgid": held.pgid, "started_at": (held.record or {}).get("started_at")}
        if links and not problems:
            means = (f"channel {channel} is playing DRY, linked straight into Sushi with no amp, until its amp is "
                     f"restarted alone (POST /channels/{channel}/amp/restart) or the rig is")
        elif links:
            means = (f"channel {channel} is playing DRY on part of its way into Sushi, with no amp: "
                     + "; ".join(problems))
        else:
            means = f"channel {channel} is SILENT: linking it dry failed (" + "; ".join(problems) + ")"
        record["means"] = means
        record["dry"] = bool(links)
        self._say(f"CHANNEL {channel}'S AMP IS GONE: {means}"
                  + (f" ({', '.join(f'{a} -> {b}' for a, b in links)})" if links else ""))
        self.changed()

    async def _go_dry(self, held: Held, record: dict[str, Any] | None) -> None:
        """The amp has gone: link the guitar straight into the Sushi inputs
        it fed (`World.link_dry`, from the patchbay qpwgraph loaded), so the
        guitar plays dry instead of not at all (the rig review of 4 Dec, B1:
        Carla killed, the guitar silent within 0.5 s; a link by hand brought
        it back and qpwgraph left it alone). Said loudly: on stderr, in
        /health (`amp_dry`), and in the exit record's `means`, which the page
        shows as given. The exception to principle 9 the module docstring
        states: a fallback that keeps the sound, never a quiet one."""
        links, problems = await self._dry_links(held)
        if self.held is not held or held.stopping:
            return  # the rig is going: its links go with Sushi
        self.dry = {"at": _now(), "links": links, "problems": problems,
                    "pgid": held.pgid, "started_at": (held.record or {}).get("started_at")}
        if links and not problems:
            means = ("the guitar is playing DRY, linked straight into Sushi with no amp, until the amp is "
                     "restarted alone (POST /amp/restart) or the rig is")
        elif links:
            means = ("the guitar is playing DRY on part of its way into Sushi, with no amp: "
                     + "; ".join(problems) + ". POST /amp/restart brings the amp back")
        else:
            means = ("the guitar through the amp is SILENT: linking it dry failed (" + "; ".join(problems)
                     + "). POST /amp/restart brings the amp back")
        if record is not None:
            record["means"] = means
            record["dry"] = bool(links)
        self._say(f"THE AMP IS GONE: {means}"
                  + (f" ({', '.join(f'{a} -> {b}' for a, b in links)})" if links else ""))
        self.changed()

    async def _undry(self, held: Held) -> list[str]:
        """Remove the dry links, once any linking still under way has
        finished, before Carla's own links come back: the dry guitar under
        the amped one is the doubling `amp.amp_patchbay` warns of. What
        could not be removed, said by the caller."""
        task = held.dry_task
        if task is not None and not task.done():
            await asyncio.gather(task, return_exceptions=True)
        dry, self.dry = self.dry, None
        if not dry or not dry.get("links"):
            return []
        self.doing = "removing the dry links before the amp's come back"
        try:
            return await asyncio.to_thread(self.world.unlink_dry, [tuple(link) for link in dry["links"]])
        except Exception as exc:  # noqa: BLE001 -- said by the caller
            return [f"removing the dry links failed: {type(exc).__name__}: {exc}"]

    async def _watch(self, held: Held) -> None:
        """Sweep the held rig until its group is gone."""
        interval = self.world.watch_interval
        while True:
            self._sweep(held)
            self._tap_tick(held)
            self._graph_tick(held)
            self._links_tick(held)
            if (held.holder_exit is not None
                    and all(child.exit is not None for child in list(held.children.values()))
                    and (held.ready or held.stopping)
                    and not pgid_alive(held.pgid)):
                if self.held is held:
                    self.held = None
                return
            await asyncio.sleep(interval)

    async def _settle(self, held: Held, timeout: float = 2.0) -> None:
        """Wait, briefly, for the watch to see a stopped group gone, and stop
        holding it if it is. A group that is still there stays held, so that
        `down` can be asked again and /health still names it."""
        task = held.task
        if task is not None and not task.done():
            try:
                await asyncio.wait_for(asyncio.shield(task), timeout)
            except asyncio.TimeoutError:
                pass
        if self.held is held and not pgid_alive(held.pgid):
            if task is not None and not task.done():
                task.cancel()
            self.held = None

    @staticmethod
    def _reap(held: Held) -> None:
        """Wait for every child of the agent's own in `held`'s group that has
        exited, for a stop of the group (`down`, `_tear_down`): a zombie still
        counts as a member of its group. The children it knows are polled
        first, so each one's exit status is its Popen's. Then any other: one a
        start abandoned mid-step had just started (qpwgraph, before
        `keep_qpwgraph` kept it or after it started it again), or one
        orphaned in the group, which is the agent's to wait for when the
        agent is a reaper (pid 1 in a container, or a subreaper): a Carla
        that crashed leaves its own children so. Run in the stop's thread."""
        reap_group(held.pgid, [held.holder, *(child.proc for child in list(held.children.values()))])

    async def _tear_down(self, held: Held) -> str:
        """Stop a start that failed: everything it started, at once. What to
        say about it: nothing when the group is gone; otherwise which pids are
        left, which is also kept in /health with the group still held."""
        held.stopping = True
        self.doing = f"stopping what the start had started (process group {held.pgid})"
        try:
            gone = await asyncio.to_thread(
                self.world.stop_group, held.pgid, self.world.shutdown_steps, poll=lambda: self._reap(held))
        except PermissionError:
            gone = False
        await self._settle(held)
        if gone or not pgid_alive(held.pgid):
            return "What it had started was stopped."
        held.stuck = True
        left = group_members(held.pgid) or [
            proc.pid for proc in [held.holder, *(c.proc for c in list(held.children.values()))]
            if proc.poll() is None]
        message = (
            f"The start's processes did NOT all stop: pid(s) {', '.join(map(str, left))} are still "
            f"in process group {held.pgid}, with no state file. POST /rig/down (or sushi-rig "
            f"down) tries again; look at them with: ps -o pid,stat,args -g {held.pgid}"
        )
        self.problems.append({"kind": "stuck", "at": _now(), "message": message, "pids": left})
        self._say(message)
        return message

    async def release(self, app: Any = None) -> None:
        """At the agent's end: stop watching, and leave the rig playing. The
        holder keeps the group and the state file describes it, so the next
        agent (or `sushi-rig down`) finds it there."""
        held = self.held
        if held is None:
            return
        # The visualiser's tap is the agent's, leased to its pages, which no
        # agent is left to renew: stopped by its pid. The rig plays on.
        async with self._tap_lock:
            if not held.stopping and self._tap_running(held):
                await self._stop_tap(held, "the agent stopped")
        if held.task is not None:
            held.task.cancel()
            await asyncio.gather(held.task, return_exceptions=True)
        if not held.stopping:
            self._say(
                f"leaving {self._running_name(held)} running in process group {held.pgid}: "
                "the rig outlives the agent, and 'sushi-rig down' or the next agent stops it"
            )

    # --------------------------------------------------- the visualiser's tap

    def _tap_running(self, held: Held) -> bool:
        child = held.children.get(vistap.CHILD)
        return child is not None and child.exit is None and child.proc.poll() is None

    def _tap_ok(self) -> TapAnswer:
        return TapAnswer(True, source={"node": vistap.SOURCE_NODE, "label": vistap.SOURCE_LABEL},
                         lease=self.world.tap_lease, renew=vistap.RENEW)

    def _tap_refuse(self, code: str, reason: str) -> TapAnswer:
        if code not in ("not_held", "off"):
            self.tap_refused = {"code": code, "reason": reason, "at": _now()}
            self._say(reason)
        return TapAnswer(False, code=code, reason=reason)

    async def tap(self, page: str) -> TapAnswer:
        """Start the visualiser's tap for `page`, or renew that page's lease
        on the one running (`vistap`, #195). Refused unless this agent holds
        a rig that is up and was not started with --no-visualiser-tap; a tap
        that cannot be linked to Sushi's master outputs, or got no realtime
        thread, is stopped by its pid and refused, saying why, so the page
        falls back. One start or stop at a time (`_tap_lock`)."""
        async with self._tap_lock:
            held = self.held
            if held is None or not held.ready or held.stopping:
                return TapAnswer(False, code="not_held", reason=(
                    "this agent holds no running rig, so there is no output to tap: the visualiser "
                    "listens to the guitar's input"))
            if not held.launch.visualiser_tap_requested:
                return TapAnswer(False, code="off", reason=(
                    "the rig was started with --no-visualiser-tap, so its output is never offered: the "
                    "visualiser listens to the guitar's input"))
            if not self._tap_running(held):
                refusal = await self._start_tap(held)
                if refusal is not None:
                    return refusal
            held.tap_leases.take(page, self.world.clock())
            return self._tap_ok()

    async def tap_release(self, page: str, *, at_once: bool = False) -> dict[str, Any]:
        """`page` gives its lease back. With `at_once` (the page's xrun
        safeguard tripped) and no other page holding one, the tap is stopped
        now, not after the linger: the safeguard removes the cause it can."""
        async with self._tap_lock:
            held = self.held
            if held is None:
                return {"running": False, "stopped": False}
            # Given back whether or not a tap runs now, so a lease left from a
            # tap that stopped by itself cannot hold up the next one.
            held.tap_leases.give_back(page, self.world.clock(), at_once=at_once)
            if not self._tap_running(held):
                return {"running": False, "stopped": False}
            if at_once and held.tap_leases.due(self.world.clock()):
                await self._stop_tap(held, "its page's xrun safeguard tripped, and no other page held it")
                return {"running": False, "stopped": True}
            return {"running": True, "stopped": False,
                    "stops_in": held.tap_leases.stops_in(self.world.clock())}

    async def _start_tap(self, held: Held) -> "TapAnswer | None":
        """Start, link and check the tap; None once it is up, else the
        refusal, with whatever started stopped by its pid.

        Leases left from a tap that stopped by itself are dropped first: they
        were on that one, and would hold this one up. Until it is accepted
        the child is marked `on_purpose`, so a sweep that sees it exit during
        the start does not call it a crash: the start says what happened, as
        the refusal. It is recorded (`vistap.write_record`) as soon as it is
        started, so an agent that dies without stopping it leaves its pid for
        the next one to stop (`tidy_orphan_tap`)."""
        world = self.world
        env = _rig_env(held.launch)
        held.tap_leases.clear()

        def start() -> tuple[subprocess.Popen, Path]:
            proc, log = rig_module.start_child(
                vistap.child(), root=held.launch.root, env=env, logs=held.logs,
                spawn=functools.partial(world.spawn, process_group=held.pgid))
            try:
                world.tap_record(proc.pid, held.pgid)
            except OSError as exc:
                self._say(f"the visualiser tap's record could not be written ({exc}): an agent that died "
                          "now would leave it running unseen")
            return proc, log

        try:
            proc, log = await asyncio.to_thread(start)
        except OSError as exc:
            return self._tap_refuse("did_not_start", (
                f"the visualiser tap (pw-loopback) did not start ({exc}): the visualiser listens to the "
                "guitar's input"))
        held.add(vistap.CHILD, proc, log)
        child = held.children[vistap.CHILD]
        child.on_purpose = True  # the start's until accepted: see above
        problems = await asyncio.to_thread(lambda: world.link_tap(self._running_config(held)))
        if proc.poll() is None and problems:
            await self._stop_tap(held, "its links could not be made")
            return self._tap_refuse("not_linked", " ".join(problems))
        threads = await asyncio.to_thread(self._tap_realtime, proc.pid) if proc.poll() is None else ()
        if proc.poll() is not None:
            await self._stop_tap(held, "it exited as it started")
            return self._tap_refuse("did_not_start", (
                f"the visualiser tap (pw-loopback, pid {proc.pid}) exited as it started (status "
                f"{proc.returncode}): see {log}. The sound is unaffected; the visualiser listens to the "
                "guitar's input"))
        refusal = vistap.realtime_refusal(threads, proc.pid)
        if refusal is not None:
            await self._stop_tap(held, "it got no realtime thread")
            return self._tap_refuse("not_realtime", refusal)
        child.on_purpose = False  # accepted: an exit from now on is a crash
        self.tap_refused = None
        return None

    def _tap_realtime(self, pid: int) -> tuple:
        """The tap's threads, looked at until one is realtime or
        `tap_realtime_wait` has passed: a real wait, on the monotonic clock,
        not the lease's (`World.clock`). Blocking."""
        deadline = time.monotonic() + self.world.tap_realtime_wait
        while True:
            threads = self.world.tap_threads(pid)
            if vistap.realtime(threads) or time.monotonic() >= deadline:
                return threads
            time.sleep(0.05)

    def _running_config(self, held: Held) -> Path:
        """The compiled config Sushi runs now: the state file's when it
        names the held group (a live switch rewrites it), else the launch's."""
        recorded = read_state()
        if recorded and recorded.get("pgid") == held.pgid and recorded.get("config"):
            return Path(recorded["config"])
        return held.launch.config

    async def _stop_tap(self, held: Held, why: str) -> list[int]:
        """Stop the tap by its pid (`stop_child`), marked on purpose before it
        is signalled so its exit is never a crash, and stop holding it. The
        caller holds `_tap_lock`. The pids left, empty when it went."""
        child = held.children.get(vistap.CHILD)
        if child is None:
            return []
        child.on_purpose = True
        world = self.world

        def stop() -> tuple[list[int], str]:
            # Off the loop, with what reads files: the stop's wait, the
            # record, and the rig's name for the exit record.
            left = [] if child.proc.poll() is not None else stop_child(child.proc, world.shutdown_steps)
            if not left:
                world.tap_unrecord(child.proc.pid)
            return left, self._running_name(held)

        left, name = await asyncio.to_thread(stop)
        if child.exit is None and child.proc.returncode is not None:
            child.exit = exit_record(child.name, child.proc.pid, child.proc.returncode, at=_now(),
                                     phase="running", config_name=name, log=child.log, **self._run_of(held))
        if held.children.get(vistap.CHILD) is child:
            del held.children[vistap.CHILD]
        held.tap_leases.clear()
        self.tap_stopped = {"at": _now(), "why": why, "pid": child.proc.pid}
        if left:
            message = (f"the visualiser tap (pid {child.proc.pid}) would not stop: pid(s) "
                       f"{', '.join(map(str, left))} are still running; the sound is unaffected")
            self.problems.append({"kind": "tap_stuck", "at": _now(), "message": message, "pids": left})
            self._say(message)
        return left

    def _graph_tick(self, held: Held) -> None:
        """From the watch: Sushi's place in the audio graph looked at, every
        `World.graph_every` seconds, off the watch, while the held rig plays
        and its Sushi runs (a Sushi that exited is its crash's to say)."""
        sushi = held.children.get("sushi")
        if held.stopping or not held.ready or sushi is None or sushi.exit is not None:
            return
        if held.graph_task is not None and not held.graph_task.done():
            return
        now = self.world.clock()
        if now < held.graph_next:
            return
        held.graph_next = now + self.world.graph_every
        held.graph_task = asyncio.ensure_future(self._graph_look(held))

    async def _graph_look(self, held: Held) -> None:
        """One look (B2d). Wrong `GRAPH_MISSES` times in a row is a
        supervisor problem, `kind: graph`, said and pushed; right again
        takes it away, said and pushed, since a PipeWire that was only
        stalled comes back by itself. A look that fails (`GraphUnseen`, or
        anything raised) is no finding: it neither counts nor clears. While
        a problem stands, a look that finds it wrong another way changes its
        words quietly, not said and pushed every look (#344's review)."""
        try:
            said = await asyncio.to_thread(self.world.graph_look)
        except Exception:  # noqa: BLE001 -- a look that cannot be made says nothing either way
            return
        if self.held is not held or held.stopping:
            return
        sushi = held.children.get("sushi")
        if sushi is None or sushi.exit is not None or sushi.proc.poll() is not None:
            # Sushi exited while it was looked at (begun before the watch saw
            # it go): its crash's to say, as `_graph_tick` has it, and no miss.
            return
        known = next((p for p in self.problems if p["kind"] == "graph"), None)
        if said is None:
            held.graph_misses = 0
            if known is not None:
                self.problems.remove(known)
                self._say("Sushi is in the audio graph again, and PipeWire answers")
                self.changed()
            return
        held.graph_misses += 1
        if held.graph_misses < GRAPH_MISSES:
            return
        if known is not None:
            known["message"] = said  # the page reads it on its next poll
            return
        self.problems.append({"kind": "graph", "at": _now(), "message": said})
        self._say(said)
        self.changed()

    def _links_tick(self, held: Held) -> None:
        """From the watch: every link of the loaded patchbay looked at, every
        `World.links_every` seconds, off the watch, while the held rig plays
        and no child of it is being restarted alone (its links are coming
        and going)."""
        if held.restarting:
            held.links_pending = []  # a drop seen before is not of the rig after
        if held.stopping or not held.ready or held.restarting:
            return
        if held.links_task is not None and not held.links_task.done():
            return
        now = self.world.clock()
        if now < held.links_next:
            return
        held.links_next = now + self.world.links_every
        held.links_task = asyncio.ensure_future(self._links_look(held))

    async def _links_look(self, held: Held) -> None:
        """One look at the patchbay's links (B2e), kept for /health as
        `links`: `linked`, the `missing` links by the patchbay's own port
        names (its aliases), the `patchbay` file's name and when (`at`). The
        children not running are left out as `up` leaves them out, and so is
        the amp, whose own links are `amp_wiring`'s to say (`_amp_links`,
        #274). A look that fails is no finding, and one whose children
        changed while it looked is of a rig that is not there any more.

        `missing` has the links missing from two looks in a row (#347's
        review): a link one look finds missing is looked at again
        `links_settle` seconds later and kept only if that look finds it
        missing too, so a link qpwgraph remakes at once, or a device gone for
        a moment, is not a drop, and one that comes and goes beside a link
        really gone does not hold that one back. Looks go back to their own
        pace once nothing waits to be seen again.

        Said and pushed: links newly missing ("not linked now"), unless they
        are the first found after a start that warned of links not made,
        which are kept without a word; "every link … is made again" only of
        links that were said missing, and only from a look over the children
        that found them missing, so a child that exits does not make its
        links "made again". The same again is kept quietly."""
        running = self._links_children(held)
        patchbay = rig_module._patchbay_in(held.launch.children, held.launch.root)
        try:
            looked = await asyncio.to_thread(self.world.links_look, patchbay, set(running))
        except Exception:  # noqa: BLE001 -- a look that cannot be made says nothing either way
            return
        if self.held is not held or held.stopping or not isinstance(looked, dict):
            return
        if not running <= self._links_children(held):
            return  # a child it looked for exited while it looked
        said = {"linked": looked.get("linked"), "missing": list(looked.get("missing") or []),
                "patchbay": patchbay.name, "at": _now()}
        if looked.get("problem"):
            said["problem"] = looked["problem"]
        before = held.links
        if said["linked"] is None:
            # No finding either way: kept for /health, and what waited is
            # looked at afresh.
            held.links_pending, held.links = [], said
            if before is not None and before["linked"] is not None:
                self.changed()
            return
        # What two looks found missing, kept through a look that could not be
        # made (#347's review: forgetting it there turned a standing drop green).
        kept = list(held.links_missing) if before is not None else []
        new = [pair for pair in said["missing"] if pair not in kept]
        sure = [pair for pair in new if pair in held.links_pending]
        held.links_pending = [pair for pair in new if pair not in sure]
        if not held.links_pending:
            held.links_settles = 0
        elif held.links_settles < LINKS_SETTLES:
            held.links_settles += 1
            held.links_next = min(held.links_next, self.world.clock() + self.world.links_settle)
        missing = [pair for pair in kept if pair in said["missing"]] + sure
        held.links_missing = missing
        if before is None and not missing and held.links_pending:
            return  # the first look's finding waits for the next
        held.links = {**said, "linked": not missing, "missing": missing}
        if before is not None and before["linked"] is not None and missing == kept:
            return  # the same again
        made_by, was_said = held.links_running, held.links_said
        held.links_running = running
        if before is None and not missing:
            return  # every link made at the first look: nothing new to push
        if sure:
            quiet = before is None and held.start_link_warned
            held.links_said = was_said or not quiet
            if not quiet:
                self._say(f"not linked now in {patchbay.name}: {rig_module._links_shown(missing)}. "
                          f"A channel fed by one is silent; {self._links_advice(held)}")
        elif not missing:
            if kept and was_said and made_by <= running:
                self._say(f"every link in {patchbay.name} is made again")
            held.links_said = False
        self.changed()

    @staticmethod
    def _links_children(held: Held) -> frozenset:
        """The children a look at the links is of: running, less the amp."""
        return frozenset(name for name, child in list(held.children.items())
                         if child.exit is None and child.proc.poll() is None and name != "amp")

    @staticmethod
    def _links_advice(held: Held) -> str:
        """What to do about links not made, by whether qpwgraph runs: it
        links a device that comes back by itself, and it makes nothing when
        it is gone."""
        qpwgraph = held.children.get("qpwgraph")
        if qpwgraph is not None and qpwgraph.exit is None and qpwgraph.proc.poll() is None:
            return ("qpwgraph is running and has not made them: a device missing from the graph (an "
                    "interface unplugged) is linked again when it is back; otherwise restart the rig "
                    "(Save first if you've changed it)")
        return "qpwgraph is not running to make them again: restart the rig (Save first if you've changed it)"

    def _tap_tick(self, held: Held) -> None:
        """From the watch: a tap no page has held a lease on for the linger is
        stopped, off the watch, by `_expire_tap`."""
        if held.stopping or not held.ready or not self._tap_running(held):
            return
        if self._tap_task is not None and not self._tap_task.done():
            return
        if held.tap_leases.due(self.world.clock()):
            self._tap_task = asyncio.ensure_future(self._expire_tap(held))

    async def _expire_tap(self, held: Held) -> None:
        async with self._tap_lock:
            if held.stopping or not self._tap_running(held) or not held.tap_leases.due(self.world.clock()):
                return
            await self._stop_tap(held, f"no page held its lease for {self.world.tap_linger:g}s")

    async def tidy_orphan_tap(self, app: Any = None) -> None:
        """At the agent's start: a tap an earlier agent left running (it died
        by SIGKILL or the OOM killer, so its leases and watch went with it,
        and `KillMode=process` kept the rig and the tap) is in Sushi's cycle
        with nobody to stop it. Found by the record its agent wrote, checked
        to be the same process (its start time), and stopped by its pid.
        Said, and kept for /health (`tap_orphan`). Never a group: the group
        is the rig."""
        world = self.world

        def tidy() -> dict[str, Any] | None:
            record = world.tap_read()
            if record is None:
                return None
            if not vistap.recorded_alive(record):
                world.tap_unrecord(None)
                return None
            if vistap.owner_alive(record):
                # Another agent's, still running (one on another port, a
                # dev run): its pages hold it, and it stops it. Left be.
                return None
            try:
                left = world.tap_stop(record["pid"], record.get("starttime"), world.shutdown_steps)
            except ValueError as exc:
                return {**record, "at": _now(), "stopped": False, "refused": str(exc)}
            if not left:
                world.tap_unrecord(record["pid"])
            return {**record, "at": _now(), "stopped": not left}

        found = await asyncio.to_thread(tidy)
        if found is not None:
            self.tap_orphan = found
            self._say(
                f"stopped the visualiser tap (pid {found['pid']}) an earlier agent left running in Sushi's "
                "cycle with no page holding it" if found["stopped"] else
                f"did not stop the visualiser tap an earlier agent recorded (pid {found['pid']}): "
                f"{found['refused']}" if found.get("refused") else
                f"the visualiser tap (pid {found['pid']}) an earlier agent left running would not stop: "
                f"kill {found['pid']}; the sound is unaffected")

    def tap_children(self) -> dict[str, Any]:
        """The tap as one of the rig's children, `{"vistap": {"pid", "alive"}}`
        while it runs, else `{}`: for GET /rig/load, whose children are the
        state file's and so never the agent's tap."""
        held = self.held
        if held is None or not self._tap_running(held):
            return {}
        return {vistap.CHILD: {"pid": held.children[vistap.CHILD].proc.pid, "alive": True}}

    def tap_report(self) -> dict[str, Any]:
        """The tap for /health and doctor: whether it is offered (None with
        no rig held), whether it runs and its pid, how many pages hold it,
        when it is due to stop, the last refusal and stop, and this agent's
        pid (whose realtime limit the tap inherits)."""
        held = self.held
        now = self.world.clock()
        running = held is not None and self._tap_running(held)
        return {
            "offered": None if held is None else bool(held.launch.visualiser_tap_requested),
            "running": running,
            "pid": held.children[vistap.CHILD].proc.pid if running else None,
            "pages": len(held.tap_leases.pages(now)) if running else 0,
            "stops_in": held.tap_leases.stops_in(now) if running else None,
            "refused": self.tap_refused, "stopped": self.tap_stopped, "agent_pid": os.getpid(),
            "orphan": self.tap_orphan,
        }

    # ---------------------------------------------------------------- health

    def describe(self, rig: dict[str, Any] | None = None) -> dict[str, Any]:
        """For /health: the rig this agent holds, if any, each process's state
        as the agent last saw it, the crashes, the problems, and what a step
        still running is doing. `rig` is `describe_rig`'s answer, to say when
        a running rig is not one this agent holds and so has no exits to
        report, only pids to probe."""
        held = self.held
        described: dict[str, Any] = {
            "holds": None, "crashed": list(self.crashed), "problems": list(self.problems), "note": None,
            "amp_dry": self.dry, "amp_dry_channels": dict(self.dry_channels),
            "sleep_lock_lost": self.sleep_lock_lost,
            "power_hold_lost": self.power_hold_lost,
        }
        if self.doing:
            described["doing"] = self.doing
        described["visualiser_tap"] = self.tap_report()
        # The last look at the patchbay's links (B2e), None before the first
        # and for a rig stopping or stuck (#347's review). Kept through an
        # amp restarted alone: its links are not among them, and no look is
        # taken while it restarts.
        described["links"] = (dict(held.links) if held is not None and held.links is not None
                              and not held.stopping and not held.stuck else None)
        if held is not None:
            holder = held.holder_exit
            described["holds"] = {
                "config_name": self._running_name(held),
                "pgid": held.pgid,
                "state": ("stuck" if held.stuck else "stopping" if held.stopping
                          else "up" if held.ready else "starting"),
                "holder": {"pid": held.pgid, "running": holder is None,
                           "returncode": holder["returncode"] if holder else None},
                "children": {
                    name: {"pid": child.proc.pid, "running": child.exit is None,
                           "returncode": child.exit["returncode"] if child.exit else None}
                    for name, child in list(held.children.items())
                },
            }
            if held.stuck:
                described["holds"]["left"] = group_members(held.pgid)
        elif rig and rig.get("running"):
            described["note"] = (
                f"{rig.get('config_name')} was not started by this agent (process group "
                f"{rig.get('pgid')}), so its children's exits cannot be read here; a dead one "
                "shows as alive: false under rig.children. down and restart still act on it"
            )
        return described


# --------------------------------------------------------------------------- #

def _rig_env(launch: "rig_module.Launch") -> dict[str, str]:
    """The environment the rig's children start from. As `_supervise` makes
    it, and for its reason: plugins/ alone on LV2_PATH, so a plugin the rig
    lacks fails loudly instead of resolving against a system copy. One
    function, so Carla restarted alone gets the environment `up` gave it."""
    env = dict(os.environ)
    env["LV2_PATH"] = str(rig_module.plugins_folder(launch.root))
    return env


def _how(record: dict[str, Any]) -> str:
    return how_it_ended(record)


def _plain(exc: BaseException) -> bool:
    """Whether an exception is a refusal the player must act on, said as a
    message, rather than a bug."""
    from .amp import AmpError

    return isinstance(exc, (rig_module.RigError, AmpError))


def _with_warnings(warnings: list[str], reason: str) -> str:
    """A failure's reason, after the warnings said on the way to it, as the
    CLI's stderr would have shown them."""
    return "".join(f"warning: {w}\n" for w in warnings) + reason


def _warning_lines(stderr: str) -> list[str]:
    """The `warning: ` lines of a start's stderr (`_with_warnings`, `_start`), bare."""
    return [line[len("warning: "):] for line in stderr.splitlines() if line.startswith("warning: ")]


def _joined(first: str, then: str) -> str:
    return f"{first.strip()}\n{then}" if first.strip() else then
