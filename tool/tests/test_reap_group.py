"""Reaping a process group being stopped (#439's review of its `down` fix).

A zombie is a member of its group until its parent waits for it, so a stop
that leaves one ends in "survived SIGKILL". Two Lows:

- L1: a child the caller knows (a `subprocess.Popen` it holds) that exits
  between its own `poll` and the look at the rest of the group was reaped
  by the group wait, so its Popen read 0 and the exit's status was lost.
  `procs.reap_group` finds exited children with `waitid(WNOWAIT)` and
  leaves a known one to its Popen.
- L2: a stop with no `poll` (`rig.down` for a rig the agent does not hold,
  `rig._kill_group_of`, `verify`'s stop) left the orphans of a group's
  members alone, which are the caller's children where it is a reaper: pid 1,
  as pytest is in CI's container, or a subreaper. Each of those reaps the
  group there, keeping the status of the caller's own Popens in it;
  `stop_group` itself, given no `poll`, still waits for nothing (#452).

The reaper is this test process, made a subreaper with prctl(2) for the test
alone, as #439's down fix was reproduced; the orphan is a real one, a
grandchild whose parent has exited. Linux only, as the rig is.
"""

from __future__ import annotations

import ctypes
import io
import os
import select
import signal
import subprocess
import sys
import time

import pytest

from sushi_rig import procs, rig, verify
from sushi_rig.procs import is_reaper, pgid_alive, reap_group, stop_group
from sushi_rig.supervisor import exit_record, how_it_ended

PR_SET_CHILD_SUBREAPER = 36
QUICK = ((signal.SIGINT, 1.0), (signal.SIGKILL, 1.0))


def _set_subreaper(on: bool) -> None:
    libc = ctypes.CDLL(None, use_errno=True)
    assert libc.prctl(PR_SET_CHILD_SUBREAPER, int(on), 0, 0, 0) == 0, ctypes.get_errno()


@pytest.fixture
def subreaper():
    """This process a subreaper for the test, and not after it (unless it is
    pid 1, which is a reaper whatever the flag says)."""
    was = is_reaper()
    _set_subreaper(True)
    assert is_reaper()
    yield
    _set_subreaper(was and os.getpid() != 1)


def _state(pid: int) -> str | None:
    try:
        with open(f"/proc/{pid}/stat") as f:
            stat = f.read()
    except OSError:
        return None
    return stat[stat.rindex(")") + 2:].split()[0]


def _until(check, timeout=5.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if check():
            return True
        time.sleep(0.01)
    return check()


# A group leader that forks a child in its own group and, when told, exits:
# the child is then an orphan, adopted by this process where it is a reaper.
LEADER = """
import os, sys, time
pid = os.fork()
if pid == 0:
    time.sleep(60)
    os._exit(0)
print(pid, flush=True)
sys.stdin.readline()
os._exit(0)
"""


class Orphaning:
    """A leader (a Popen, its own group) and its forked child, which is
    orphaned once `orphan()` lets the leader exit."""

    def __init__(self):
        self.leader = subprocess.Popen([sys.executable, "-c", LEADER], stdin=subprocess.PIPE,
                                       stdout=subprocess.PIPE, text=True, start_new_session=True)
        self.pgid = self.leader.pid
        self.child = int(self.leader.stdout.readline())
        assert os.getpgid(self.child) == self.pgid

    def orphan(self, *, wait_leader: bool = True) -> None:
        self.leader.stdin.write("\n")
        self.leader.stdin.flush()
        if wait_leader:
            self.leader.wait(timeout=5)
        else:
            assert _until(lambda: _state(self.leader.pid) == "Z")
        # Adopted: this process is the orphan's parent now.
        assert _until(lambda: _ppid(self.child) == os.getpid()), _ppid(self.child)

    def clean(self) -> None:
        try:
            os.killpg(self.pgid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        for pid in (self.child,):
            try:
                os.waitpid(pid, 0)
            except ChildProcessError:
                pass
        if self.leader.poll() is None:
            self.leader.kill()
        self.leader.wait(timeout=5)
        self.leader.stdin.close()
        self.leader.stdout.close()


def _ppid(pid: int) -> int | None:
    try:
        with open(f"/proc/{pid}/stat") as f:
            stat = f.read()
    except OSError:
        return None
    return int(stat[stat.rindex(")") + 2:].split()[1])


@pytest.fixture
def orphaning(subreaper):
    made: list[Orphaning] = []

    def make() -> Orphaning:
        made.append(Orphaning())
        return made[-1]

    yield make
    for group in made:
        group.clean()


# --- L1: a known child keeps its exit status ------------------------------------

class ExitsAfterItsPoll(subprocess.Popen):
    """A child whose first `poll` finds it running and which is killed the
    moment after: the window between the known children's polls and the
    look at the rest of the group."""

    first = True

    def poll(self):
        if self.first:
            self.first = False
            os.kill(self.pid, signal.SIGKILL)
            assert _until(lambda: _state(self.pid) == "Z")
            return None
        return super().poll()


def test_a_known_child_that_exits_between_its_poll_and_the_group_wait_keeps_killed():
    proc = ExitsAfterItsPoll([sys.executable, "-c", "import time; time.sleep(60)"], start_new_session=True)
    try:
        reap_group(proc.pid, [proc])
        assert proc.returncode == -signal.SIGKILL, proc.returncode
        record = exit_record("carla", proc.pid, proc.returncode, at="now", phase="running",
                             config_name="t", log=None)
        assert record["signal"] == "SIGKILL"
        assert how_it_ended(record) == "was killed by SIGKILL"
        assert not pgid_alive(proc.pid)
    finally:
        if proc.returncode is None:
            proc.kill()
            proc.wait(timeout=5)


def test_a_child_the_caller_does_not_know_is_reaped_and_one_still_running_is_left(subreaper):
    """The rest of the group: an exited child no Popen holds is waited for;
    one running is left running."""
    stray = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], process_group=0)
    alive = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], process_group=stray.pid)
    try:
        os.kill(stray.pid, signal.SIGKILL)
        assert _until(lambda: _state(stray.pid) == "Z")
        reap_group(stray.pid, [alive])
        assert _state(stray.pid) is None, "the stray's zombie was waited for"
        assert alive.poll() is None
    finally:
        alive.kill()
        alive.wait(timeout=5)
        try:
            os.waitpid(stray.pid, 0)
        except ChildProcessError:
            pass


# --- L2: a stop with no poll, under a reaper ---------------------------------------

@pytest.fixture(params=["heard", "ignored"])
def stop_signals(request):
    """This process with SIGINT and SIGTERM heard, or ignored, as pytest is
    when a script starts it in the background (a non-interactive shell's
    `&` ignores SIGINT for the job): put back after the test. "Ignored"
    survives exec, so a child started without `stop_signals_preexec`, as
    the rig never starts one (#236), ignores SIGINT too."""
    heard = {signal.SIGINT: signal.default_int_handler, signal.SIGTERM: signal.SIG_DFL}
    before = {sig: signal.signal(sig, heard[sig] if request.param == "heard" else signal.SIG_IGN)
              for sig in procs.STOP_SIGNALS}
    try:
        yield request.param
    finally:
        for sig, handler in before.items():
            signal.signal(sig, handler)


def test_stop_group_with_no_poll_leaves_a_reapers_own_child_its_status(subreaper, monkeypatch, stop_signals):
    """#452's review, High: as a reaper, `stop_group` with no `poll` reaped
    the group itself, the caller's own Popen children with it, whose
    `wait` then read 0 where SIGINT had stopped them. It waits for nothing
    with no `poll`, reaper or not; the zombie is the caller's to wait for,
    as `test_stop_group_without_poll_cannot_see_past_a_zombie` says.

    Timed by the child, not by a grace (the flake of 26 Dec, under the
    gate's load): SIGINT is sent once the child says it is past its start,
    since one in the middle of Python's start ends it with 1, not -SIGINT;
    and the step lasts until `stop_group`'s own tick sees the child a
    zombie, which its look at the group is told is the group gone. With no
    `poll` nothing else ends it: so the child was a zombie at that tick,
    unreaped by it or the ticks before, however long its exit took. One
    that reaped it would see no zombie, and find the group gone for real.
    That ends the step early, so a second stop, on the zombie, runs a step
    out (#484's review): with the real look at the group, which a zombie
    keeps a group, every tick of it and its end leave the zombie as it is,
    and it ends with the group still there. A second SIGINT to a zombie
    does nothing to it.

    The child is started as the rig starts its own, with SIGINT put back to
    its default where this process ignores it (`stop_signals_preexec`,
    #236). The flake of 26 Dec's evening was a gate run as a script's
    background job, which ignores SIGINT: the child did too, and the stop
    rightly went no further than a step it ignored. Run both ways here."""
    child = subprocess.Popen([sys.executable, "-c", "import sys, time; print('started', flush=True); time.sleep(60)"],
                             start_new_session=True, stdout=subprocess.PIPE, text=True,
                             preexec_fn=procs.stop_signals_preexec())
    real = procs.pgid_alive
    monkeypatch.setattr(procs, "pgid_alive", lambda pgid: _state(child.pid) != "Z" and real(pgid))
    try:
        assert select.select([child.stdout], [], [], 30)[0] and child.stdout.readline() == "started\n"
        assert not procs.ignores(child.pid, signal.SIGINT), "the child hears SIGINT, as the rig's do"
        assert stop_group(child.pid, ((signal.SIGINT, 30.0),)), "its tick saw the child a zombie"
        assert _state(child.pid) == "Z", "not waited for behind its Popen"
        monkeypatch.setattr(procs, "pgid_alive", real)
        assert stop_group(child.pid, ((signal.SIGINT, 0.3),)) is False, "a step run out reaped it"
        assert _state(child.pid) == "Z", "reaped at a step's end"
    finally:
        if _state(child.pid) not in (None, "Z"):
            child.kill()
        returncode = child.wait(timeout=30)
        child.stdout.close()
    assert returncode == -signal.SIGINT, returncode


def test_rig_down_stops_a_group_whose_orphan_is_this_process_child(orphaning, runtime):
    """A rig the agent does not hold: the state file's group, its supervisor
    gone (`orphaned`), and a member that is this process's adopted child."""
    group = orphaning()
    group.orphan()
    state = {"supervisor_pid": group.pgid, "pgid": group.pgid, "config_name": "t"}
    out, err = io.StringIO(), io.StringIO()
    assert rig.down(force=True, out=out, err=err, state=state) == 0, out.getvalue() + err.getvalue()
    assert not pgid_alive(group.pgid)


def test_kill_group_of_stops_a_supervisor_group_whose_orphan_is_this_process_child(orphaning):
    """A failed start's teardown: the supervisor, our child, has exited and
    is a zombie, and its child is orphaned to us."""
    group = orphaning()
    group.orphan(wait_leader=False)
    assert rig._kill_group_of(group.leader.pid) is None
    assert not pgid_alive(group.pgid)


def test_verifys_stop_reaps_sushis_orphans_and_keeps_its_own_status(orphaning):
    group = orphaning()
    group.orphan(wait_leader=False)
    verify._stop(group.leader)
    assert not pgid_alive(group.pgid)
    assert group.leader.returncode == 0, "the leader's own exit, kept by its Popen"

