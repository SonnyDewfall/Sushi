"""Processes, process groups and port readiness.

The rig is a set of external processes, and this is everything needed to ask
whether one is alive, whether a port is answering, and how to stop a whole group
without resorting to pattern-matching a command line.

That last point is the reason this module exists. Every lifecycle failure the
project has had came from identifying processes by *pattern* rather than by
*identity*: `killall sushi` never matched the AppImage's re-exec'd `sushi.bin`,
and `pkill -f "sushi-rig listen"` matched the command line of the shell invoking
it. Signalling a recorded process group is immune to both.
"""

from __future__ import annotations

import os
import signal
import socket
import time
from pathlib import Path
from typing import Any, Callable, Iterable


# Shutdown escalation. SIGINT first because that is what lets Sushi unhook its
# JACK ports cleanly rather than leaving them held; the later signals exist for
# anything that ignores the polite one.
SHUTDOWN_STEPS: tuple[tuple[signal.Signals, float], ...] = (
    (signal.SIGINT, 3.0),
    (signal.SIGTERM, 3.0),
    (signal.SIGKILL, 2.0),
)

# The signals a stop sends that a process can ignore. SIGKILL cannot be.
STOP_SIGNALS: tuple[signal.Signals, ...] = (signal.SIGINT, signal.SIGTERM)

# A rig whose Sushi is not answering (the agent's calls to it have timed out):
# the rest of the group still gets SIGINT, and its moment to let go of its
# ports, and Sushi, which will not act on it, SIGKILL half a second later
# instead of six (the rig review of 4 Dec, B5: a frozen Sushi took 9.3 s to
# restart). PipeWire frees a killed client's ports; the restarts the review
# saw after a SIGKILL came up clean.
HUNG_STEPS: tuple[tuple[signal.Signals, float], ...] = (
    (signal.SIGINT, 0.5),
    (signal.SIGKILL, 2.0),
)

# How long a polite signal is given before a group with a stopped member
# (`frozen_members`) is sent SIGCONT, so it can act on the signal pending for
# it; and how long after that one still stopped is given before the group is
# sent the last step's, SIGKILL (B5, and its review).
FROZEN_GRACE = 0.5


def default_stop_signals() -> None:
    """Put SIGINT and SIGTERM back to their defaults, in a child between fork
    and exec: the `preexec_fn` `stop_signals_preexec` gives (#236)."""
    for sig in STOP_SIGNALS:
        signal.signal(sig, signal.SIG_DFL)


def stop_signals_preexec() -> Callable[[], None] | None:
    """The `preexec_fn` for a child the rig starts and stops: one that puts
    SIGINT and SIGTERM back to their defaults if this process ignores
    either, else None (#236).

    "Ignored" survives exec, and a process started with SIGINT ignored -- an
    `up` or `verify` run from a script or as a background job of a
    non-interactive shell, or pytest started that way -- passed it to every
    child. Each then sat through the SIGINT step of a stop (3 s of
    `SHUTDOWN_STEPS`, 2.5 s of a verification's) and died of the next signal,
    its clean exit on SIGINT never run. A handled signal is reset to its
    default by exec, so only "ignored" needs this; Popen's `restore_signals`
    restores SIGPIPE, SIGXFZ and SIGXFSZ, not these.

    None wherever neither is ignored, so nothing runs between fork and exec
    there: the running agent is such a place, since aiohttp handles both
    (`run_app`'s `handle_signals`), and a fork from its threads is meant to
    run no Python (docs/reference/agent.md, "How the group is held"). Where
    one is ignored, the function calls `signal.signal` and nothing else.
    `signal.getsignal` reads the disposition from any thread.
    """
    if any(signal.getsignal(sig) == signal.SIG_IGN for sig in STOP_SIGNALS):
        return default_stop_signals
    return None


def ignores(pid: int, sig: signal.Signals) -> bool | None:
    """Whether a process ignores `sig` (/proc/<pid>/status `SigIgn`); None
    for one that is a zombie, gone or unreadable, which ignores nothing."""
    try:
        with open(f"/proc/{pid}/status") as status:
            fields = dict(line.split(":", 1) for line in status if ":" in line)
        if fields.get("State", "").strip().startswith("Z"):
            return None
        return bool(int(fields["SigIgn"].strip(), 16) & (1 << (int(sig) - 1)))
    except (OSError, KeyError, ValueError):
        return None


def _states(pgid: int) -> list[tuple[int, str]]:
    """`(pid, state)` of every process in group `pgid`, from one read of each
    /proc/<pid>/stat, which holds both: a pid reused between two reads
    cannot be judged by another process's state. Empty where /proc cannot
    be read."""
    members = []
    try:
        entries = os.listdir("/proc")
    except OSError:
        return []
    for entry in entries:
        if not entry.isdigit():
            continue
        try:
            with open(f"/proc/{entry}/stat") as stat:
                # "pid (comm) state ppid pgrp ...": comm may hold spaces and
                # parentheses, so split after the last ')'.
                fields = stat.read().rsplit(")", 1)[1].split()
        except (OSError, IndexError):
            continue
        if len(fields) > 2 and fields[2] == str(pgid):
            members.append((int(entry), fields[0]))
    return sorted(members)


def group_members(pgid: int) -> list[int]:
    """Every process in group `pgid`, from /proc: what is left when a group
    would not stop, said by pid. Empty where /proc cannot be read."""
    return [pid for pid, _ in _states(pgid)]


def frozen_members(pgid: int) -> list[int]:
    """The members of group `pgid` that are stopped: state T (by SIGSTOP or a
    terminal) or t (by a debugger), from /proc. A stopped process holds
    SIGINT and SIGTERM pending until it is continued. Not D, uninterruptible
    sleep (B5's review): a recorder finishing its take on SIGINT, or Sushi
    paging from the disk, is seen in D for a moment and acts on its signal
    once it leaves it, and SIGKILL reaches a process in D no sooner. Empty
    where /proc cannot be read."""
    return [pid for pid, state in _states(pgid) if state in ("T", "t")]


def group_ignores(pgid: int, sig: signal.Signals) -> bool:
    """Whether every member of the group that could act on a signal ignores
    `sig`, and there is one: then waiting after sending it is waiting for
    nothing. Zombies are left out (they go when reaped, whatever is sent),
    and a group of zombies alone is not said to ignore anything."""
    seen = [ignores(pid, sig) for pid in group_members(pgid)]
    live = [said for said in seen if said is not None]
    return bool(live) and all(live)

def pid_alive(pid: int) -> bool:
    """Whether a pid exists, without caring whether we may signal it.

    Ids of 1 or below are never a rig's process and are answered False without
    asking: `kill(0, 0)` addresses the caller's own group and succeeds, and the
    pids come from a state file anyone could have edited (see `pgid_alive`).
    """
    if pid <= 1:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        # Exists, owned by someone else. Still alive for our purposes.
        return True
    return True


def pgid_alive(pgid: int) -> bool:
    """Whether a process group has any member left.

    Ids of 1 or below are never a rig's group, and are answered False without
    asking. `killpg(0, 0)` signals the *caller's own* group and so always
    succeeds -- a state file holding 0 would read as a live rig and then `down`
    would signal the shell that ran it -- and a negative id is not a group at
    all but an OSError nobody expects here. Pgid 1 is init's.
    """
    if pgid <= 1:
        return False
    try:
        os.killpg(pgid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


# prctl(2)'s PR_GET_CHILD_SUBREAPER: whether this process adopts the orphans
# of its descendants, as pid 1 does.
_PR_GET_CHILD_SUBREAPER = 37


def is_reaper() -> bool:
    """Whether an orphan of this process's descendants becomes its child:
    pid 1 (as pytest is in CI's container) or a subreaper
    (`PR_SET_CHILD_SUBREAPER`). Such a process has children it never
    started in the groups it stops, and each is a zombie, and a member of
    its group, until it waits for it. Read afresh each time: the flag can
    be set at any time."""
    if os.getpid() == 1:
        return True
    try:
        import ctypes

        libc = ctypes.CDLL(None, use_errno=True)
        flag = ctypes.c_int(0)
        if libc.prctl(_PR_GET_CHILD_SUBREAPER, ctypes.byref(flag), 0, 0, 0) != 0:
            return False
        return flag.value != 0
    except (OSError, AttributeError):
        return False


def reap_group(pgid: int, known: Iterable[Any] = ()) -> None:
    """Wait for every child of this process's own in group `pgid` that has
    exited, so its zombie no longer keeps the group a group. `known` are the
    `subprocess.Popen`s the caller holds: each is waited for by its own
    `poll`, so its exit status is kept, whenever it exits, before or during
    this call; only the rest are reaped here. Exited children are found
    with `waitid(P_PGID, ..., WNOWAIT)`, which leaves each to be waited for:
    a known child that exits between its `poll` and the look at the group is
    found there and polled then, never reaped from under its Popen (which
    would then read 0, the status lost: #439's review, L1)."""
    by_pid = {proc.pid: proc for proc in known}
    for proc in by_pid.values():
        proc.poll()
    seen: set[int] = set()
    while True:
        try:
            info = os.waitid(os.P_PGID, pgid, os.WEXITED | os.WNOHANG | os.WNOWAIT)
        except ChildProcessError:
            return
        if info is None or info.si_pid == 0:
            return
        pid = info.si_pid
        if pid in seen:
            return  # a known child its Popen did not wait for now (its lock held): the next tick's
        seen.add(pid)
        if pid in by_pid:
            by_pid[pid].poll()
            continue
        try:
            os.waitpid(pid, os.WNOHANG)
        except ChildProcessError:
            pass


def stop_group(
    pgid: int,
    steps: tuple[tuple[signal.Signals, float], ...] = SHUTDOWN_STEPS,
    *,
    poll: Callable[[], object] | None = None,
    interval: float = 0.1,
) -> bool:
    """Signal a process group through `steps` until it is gone; whether it is.

    Each step sends its signal and then gives the group that long to disappear,
    so SIGINT really gets its chance to let Sushi release its JACK ports before
    anything harsher is sent. Stops at the first signal after which the group is
    gone. One implementation because there were three copies of this loop and
    they had drifted apart.

    `poll`, if given, is called on every tick before the group is checked. It is
    for a caller whose own child leads the group: a child that has exited is a
    zombie until waited for, and a zombie still counts as a group member, so
    without reaping it the whole escalation runs against a dead process. Pass
    `process.poll` or a `waitpid(..., WNOHANG)`; `reap_group` with the
    caller's Popens waits for its other children in the group too.

    With no `poll` nothing is waited for, reaper or not: a caller that is
    a reaper (`is_reaper`) and wants the group's orphans reaped passes
    `reap_group` with its own Popens in the group as `known`, so that their
    exit status is theirs to read (`rig.down` does, for a group it holds no
    Popen in). A default that reaped the group without them took that
    status from the caller's own children (#452's review).

    A step whose signal every member left ignores (`group_ignores`, read
    from /proc on each tick) is not waited out: the next is sent at once. A
    child the rig starts has SIGINT at its default (`default_stop_signals`),
    so this is for a process that ignores it itself, or one started before
    that (#236).

    A group with a stopped member (`frozen_members`: T or t) at any tick
    from `FROZEN_GRACE` after a polite signal is sent SIGCONT, once, so a
    Sushi frozen by SIGSTOP acts on the SIGINT pending for it and lets go of
    its ports as it would have; one still stopped `FROZEN_GRACE` after that
    (traced, or stopped again) sends the group straight to the last step,
    SIGKILL. Waiting the polite steps out took a frozen Sushi 9.3 s to
    restart (the rig review of 4 Dec, B5). A member in uninterruptible
    sleep (D) is waited for like any other (B5's review).

    A group that vanishes between steps (ProcessLookupError) is gone, not an
    error. `PermissionError` propagates: whether a group that is not ours is a
    message (`down`) or something to shrug off (a failed-start cleanup) is the
    caller's decision. A group id that is not a real one, or is the caller's own
    group, is refused with ValueError rather than signalled; `killpg(0, ...)` is
    the shell that ran us.
    """
    if pgid <= 1 or pgid == os.getpgrp():
        raise ValueError(f"refusing to signal process group {pgid}")
    last = len(steps) - 1
    frozen = False
    continued: float | None = None  # when SIGCONT was sent, once
    for index, (sig, wait) in enumerate(steps):
        if frozen and index < last:
            continue  # straight to the last step: a frozen member acts on no other
        try:
            os.killpg(pgid, sig)
        except ProcessLookupError:
            return True
        sent = time.monotonic()
        deadline = sent + wait
        while time.monotonic() < deadline:
            if poll is not None:
                poll()
            if not pgid_alive(pgid):
                return True
            if sig in STOP_SIGNALS and group_ignores(pgid, sig):
                break  # nothing left in it will act on this one (#236)
            if (sig in STOP_SIGNALS and index < last and time.monotonic() - sent >= FROZEN_GRACE
                    and frozen_members(pgid)):
                if continued is None:
                    # B5's review: continued, a stopped member acts on the
                    # signal pending for it, and exits as it would have.
                    try:
                        os.killpg(pgid, signal.SIGCONT)
                    except ProcessLookupError:
                        return True
                    continued = time.monotonic()
                elif time.monotonic() - continued >= FROZEN_GRACE:
                    frozen = True
                    break  # B5: still stopped, so it will act on nothing but SIGKILL
            time.sleep(interval)
        if poll is not None:
            poll()
        if not pgid_alive(pgid):
            return True
    return not pgid_alive(pgid)


def port_is_open(host: str, port: int, timeout: float = 0.5) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


# How often `wait_for_grpc` asks. Sushi loads a rig in 25 to 50 ms (its
# own log, the rig review of 4 Dec), so a quarter-second poll was most of
# the wait; a connect to a local port is cheap (the rig review's C2).
GRPC_POLL = 0.05


def wait_for_grpc(
    host: str,
    port: int,
    timeout: float,
    still_starting: Callable[[], bool] | None = None,
) -> bool:
    """Block until Sushi's gRPC accepts a connection, or give up.

    Everything after Sushi's start reads the *live* rig (the amp's replay,
    the patchbay check), so asking before Sushi is listening fails in a way
    that looks like a tool bug rather than a timing problem.

    `still_starting` reports whether *our* Sushi is alive. Without it this waits
    for a port rather than for a process, and a port is not proof of anything:
    caught in testing, where a Sushi left over from an earlier start already
    held 51051, so the check passed instantly and the rig was declared up while
    its own Sushi had already exited. It also turns "the config is broken" from
    a full timeout into an immediate, accurate failure.
    """
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if still_starting is not None and not still_starting():
            return False
        if port_is_open(host, port):
            return True
        time.sleep(GRPC_POLL)
    return False


def threads_of(pid: int) -> tuple[tuple[str, int, int], ...]:
    """One process's threads as `(name, policy, rt_priority)`: fields 2, 41
    and 40 of each /proc/<pid>/task/<tid>/stat. Empty when there are none to
    read (the process has gone)."""
    threads = []
    for stat in sorted(Path(f"/proc/{pid}/task").glob("*/stat"), key=lambda p: (len(p.parent.name), p.parent.name)):
        try:
            text = stat.read_text()
        except OSError:
            continue
        name = text[text.find("(") + 1:text.rfind(")")]
        fields = text[text.rfind(")") + 2:].split()
        # After the name, field 3 is first: policy is field 41, rt_priority 40.
        if len(fields) > 38:
            threads.append((name, int(fields[38]), int(fields[37])))
    return tuple(threads)


def stop_recorded(pid: int, started: int | None, comm: str,
                  steps: tuple[tuple[signal.Signals, float], ...] = SHUTDOWN_STEPS) -> list[int]:
    """Stop a process this one did not start, named by a record: pid `pid`,
    started at `started` (clock ticks since boot, `/proc/<pid>/stat` field
    22), whose name (`comm`) is `comm`. `[pid]` if it is still there
    afterwards, else `[]`; `ValueError` when the process at `pid` is not that
    one, and then nothing is signalled.

    A pidfd is opened first and every signal goes through it: once it is
    open the pid cannot come to name another process, so the identity read
    after it holds for the signals that follow (review of PR #200: by pid
    alone, a pid reused between the check and the kill would be another
    process's death)."""
    import select

    if pid <= 1:
        raise ValueError(f"refusing to signal pid {pid}")
    try:
        fd = os.pidfd_open(pid)
    except ProcessLookupError:
        return []
    try:
        try:
            text = Path(f"/proc/{pid}/stat").read_text()
            name = text[text.find("(") + 1:text.rfind(")")]
            fields = text[text.rfind(")") + 2:].split()
            state, now_started = fields[0], int(fields[19])
        except (OSError, IndexError, ValueError):
            return []
        if state == "Z":
            return []
        if now_started != started or name != comm:
            raise ValueError(f"pid {pid} is {name!r}, started at {now_started}, not the {comm!r} started at "
                             f"{started} that was recorded: not signalled")
        poller = select.poll()
        poller.register(fd, select.POLLIN)
        for sig, wait in steps:
            try:
                signal.pidfd_send_signal(fd, sig)
            except ProcessLookupError:
                return []
            if sig in STOP_SIGNALS and ignores(pid, sig):
                wait = 0  # it ignores this one: on to the next (#236)
            if poller.poll(int(wait * 1000)):
                return []  # readable: it has exited
        return [pid]
    finally:
        os.close(fd)
