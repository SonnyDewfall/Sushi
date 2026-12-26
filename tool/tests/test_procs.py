"""Process and port probes, against real processes and real sockets.

These are effects, so they are checked against the thing itself where a test
can make one cheaply: a child that has really exited, a group that really
existed, a socket that is really bound. `PermissionError` cannot be had
honestly (the tests may run as root), so that one branch is a stand-in.

Not covered here, because it needs a rig: that `SHUTDOWN_STEPS` empties a real
Sushi/Electron tree. That is verified by running `sushi-rig down` by hand.
"""

from __future__ import annotations

import os
import signal
import socket
import subprocess
import sys
import time

import pytest

from sushi_rig import procs

# How a child here that handles a signal waits for it. Not one long
# `time.sleep`: a signal that lands after the child's `ready` and before its
# sleep has begun is taken by CPython's C handler, but the Python handler
# runs only once the sleep has ended, 60 s later. The test then reads a
# child that acted on its signal as one that did not (SIGINT sent at once
# after `ready` was missed 11 times in 40 on 3.14, 0 in 100 on 3.13; sent
# 0.2 s after it, never). In short sleeps the handler runs within 50 ms.
HANDLED_WAIT = "while True: time.sleep(0.05)\n"


def _exited_child(**kwargs) -> int:
    """The pid of a process that has run and been reaped, so it does not exist."""
    child = subprocess.Popen([sys.executable, "-c", "pass"], **kwargs)
    child.wait()
    return child.pid


@pytest.fixture
def sleeper():
    """A live child leading a session and group of its own, so its pgid is its
    pid. Not this process: in a container pytest can itself be pid 1 with pgid
    1, which the probes rightly refuse, so ourselves is no fixture for "alive".
    Terminated by pid when the test is done, whatever happened in it."""
    child = subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(30)"],
        start_new_session=True,
    )
    yield child
    if child.poll() is None:
        os.kill(child.pid, signal.SIGKILL)
    child.wait()


def test_pid_alive_is_true_for_a_live_process_and_false_once_it_is_gone(sleeper):
    assert procs.pid_alive(sleeper.pid)
    os.kill(sleeper.pid, signal.SIGKILL)
    sleeper.wait()
    assert not procs.pid_alive(sleeper.pid)


def test_pid_1_is_never_alive_whatever_is_running_there():
    """Pid 1 exists on every machine, and a state file naming it must never
    read as a rig -- or `down` would go on to signal init. A rule, not an
    accident of the process table."""
    assert procs.pid_alive(1) is False
    assert procs.pgid_alive(1) is False


def test_pid_alive_is_false_for_ids_that_are_not_a_rigs_process(monkeypatch):
    """`kill(0, 0)` addresses our own group and succeeds, so 0 read as alive.
    The pids come from a file anyone could have edited."""
    monkeypatch.setattr(os, "kill", lambda *a: pytest.fail("probed a nonsense id"))
    for pid in (0, 1, -1, -5):
        assert procs.pid_alive(pid) is False


def test_pid_alive_counts_a_process_we_may_not_signal_as_alive(monkeypatch):
    """Owned by someone else is still *there*, which is the question."""
    def refuse(pid, sig):
        raise PermissionError

    monkeypatch.setattr(os, "kill", refuse)
    assert procs.pid_alive(1234)


def test_pgid_alive_is_true_for_a_live_group_and_false_once_it_is_gone(sleeper):
    assert os.getpgid(sleeper.pid) == sleeper.pid, "it leads a group of its own"
    assert procs.pgid_alive(sleeper.pid)
    os.kill(sleeper.pid, signal.SIGKILL)
    sleeper.wait()
    assert not procs.pgid_alive(sleeper.pid)


def test_pgid_alive_is_false_for_ids_that_are_not_a_rigs_group(monkeypatch):
    """`killpg(0, 0)` succeeds -- it is *our own* group -- so a state file
    holding 0 read as a live rig and `down` then signalled its own shell. -5
    raised OSError instead of answering. 1 is init's. None of them may even be
    asked about."""
    monkeypatch.setattr(os, "killpg", lambda *a: pytest.fail("probed a nonsense id"))
    for pgid in (0, 1, -1, -5):
        assert procs.pgid_alive(pgid) is False


def test_pgid_alive_counts_a_group_we_may_not_signal_as_alive(monkeypatch):
    def refuse(pgid, sig):
        raise PermissionError

    monkeypatch.setattr(os, "killpg", refuse)
    assert procs.pgid_alive(4321)


@pytest.fixture
def listener():
    """A socket really listening on a free port; closed when the test is done."""
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    sock.listen()
    yield sock
    sock.close()


def test_port_is_open_sees_a_real_listener_and_then_not(listener):
    port = listener.getsockname()[1]
    assert procs.port_is_open("127.0.0.1", port)
    listener.close()
    assert not procs.port_is_open("127.0.0.1", port)


def test_wait_for_grpc_returns_as_soon_as_the_port_answers(listener):
    started = time.monotonic()
    assert procs.wait_for_grpc("127.0.0.1", listener.getsockname()[1], timeout=5.0)
    assert time.monotonic() - started < 2.0


def test_wait_for_grpc_gives_up_on_a_dead_start_even_though_the_port_answers(listener):
    """The reason `still_starting` exists: a leftover Sushi already held the
    port, so a port-only check passed at once while the rig's own Sushi had
    exited. Here the port is genuinely open and the answer must still be no,
    straight away, rather than after the timeout."""
    started = time.monotonic()
    assert not procs.wait_for_grpc(
        "127.0.0.1", listener.getsockname()[1], timeout=5.0,
        still_starting=lambda: False,
    )
    assert time.monotonic() - started < 2.0


def test_wait_for_grpc_times_out_when_nothing_ever_listens():
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()  # a port that was free a moment ago, and now has no listener
    assert not procs.wait_for_grpc("127.0.0.1", port, timeout=0.4)


def test_wait_for_grpc_keeps_waiting_while_our_process_is_alive_and_the_port_is_not_up(listener):
    """still_starting True is not an answer: only the port can say yes."""
    port = listener.getsockname()[1]
    listener.close()
    assert not procs.wait_for_grpc(
        "127.0.0.1", port, timeout=0.4, still_starting=lambda: True,
    )


# --- stop_group: the one escalation loop -------------------------------------


class _Clock:
    def __init__(self):
        self.now = 0.0

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


def _spawn_group() -> subprocess.Popen:
    """A real process leading a real group of its own, that ignores SIGINT.

    It ignores SIGINT so the escalation has something to escalate past; SIGTERM
    still ends it.
    """
    return subprocess.Popen(
        [sys.executable, "-c",
         "import signal, time\n"
         "signal.signal(signal.SIGINT, signal.SIG_IGN)\n"
         "print('ready', flush=True)\n"
         "time.sleep(60)\n"],
        stdout=subprocess.PIPE, text=True, start_new_session=True,
    )


def test_stop_group_escalates_past_a_signal_that_is_ignored_and_reaps_via_poll():
    """Against a real process: SIGINT is ignored, so the group only goes at
    SIGTERM, and `poll` (the Popen's own) is what stops the zombie counting as
    a member for the rest of the escalation."""
    child = _spawn_group()
    try:
        assert child.stdout.readline().strip() == "ready"  # handler installed
        steps = ((signal.SIGINT, 0.3), (signal.SIGTERM, 3.0), (signal.SIGKILL, 2.0))
        assert procs.stop_group(child.pid, steps, poll=child.poll, interval=0.02)
        assert child.returncode == -signal.SIGTERM, "stopped at SIGTERM, not SIGKILL"
        assert not procs.pgid_alive(child.pid)
    finally:
        if child.poll() is None:
            os.kill(child.pid, signal.SIGKILL)
            child.wait()
        child.stdout.close()


def test_a_step_every_member_ignores_is_not_waited_out():
    """#236: the group's one member ignores SIGINT, so SIGTERM is sent at
    once rather than after SIGINT's whole grace."""
    child = _spawn_group()
    try:
        assert child.stdout.readline().strip() == "ready"  # handler installed
        steps = ((signal.SIGINT, 3.0), (signal.SIGTERM, 3.0), (signal.SIGKILL, 2.0))
        started = time.monotonic()
        assert procs.stop_group(child.pid, steps, poll=child.poll, interval=0.02)
        took = time.monotonic() - started
        assert child.returncode == -signal.SIGTERM
        assert took < 2.0, f"waited out SIGINT's 3 s: {took:.2f}s"
    finally:
        if child.poll() is None:
            os.kill(child.pid, signal.SIGKILL)
            child.wait()
        child.stdout.close()


def test_a_step_is_waited_out_while_a_member_still_acts_on_it():
    """One member ignores SIGINT, one takes half a second to finish on it:
    the second gets its time, and the stop moves on once only the first is
    left."""
    deaf = subprocess.Popen(  # `_spawn_group`'s, in a group of this session, for the second to join
        [sys.executable, "-c",
         "import signal, time\n"
         "signal.signal(signal.SIGINT, signal.SIG_IGN)\n"
         "print('ready', flush=True)\n"
         "time.sleep(60)\n"],
        stdout=subprocess.PIPE, text=True, process_group=0,
    )
    slow = subprocess.Popen(
        [sys.executable, "-c",
         "import signal, sys, time\n"
         "def finish(*_):\n"
         "    time.sleep(0.5)\n"
         "    sys.exit(7)\n"
         "signal.signal(signal.SIGINT, finish)\n"
         "print('ready', flush=True)\n"
         + HANDLED_WAIT],
        stdout=subprocess.PIPE, text=True, process_group=deaf.pid,
    )
    try:
        assert deaf.stdout.readline().strip() == "ready" and slow.stdout.readline().strip() == "ready"

        def reap():
            deaf.poll()
            slow.poll()

        steps = ((signal.SIGINT, 3.0), (signal.SIGTERM, 3.0), (signal.SIGKILL, 2.0))
        started = time.monotonic()
        assert procs.stop_group(deaf.pid, steps, poll=reap, interval=0.02)
        took = time.monotonic() - started
        assert slow.returncode == 7, "it finished on SIGINT, given its time"
        assert deaf.returncode == -signal.SIGTERM
        assert 0.5 <= took < 2.5, f"{took:.2f}s"
    finally:
        for proc in (slow, deaf):
            if proc.poll() is None:
                proc.kill()
                proc.wait()
            proc.stdout.close()


def test_what_a_process_ignores_is_read_from_proc():
    child = _spawn_group()
    try:
        assert child.stdout.readline().strip() == "ready"
        assert procs.ignores(child.pid, signal.SIGINT) is True
        assert procs.ignores(child.pid, signal.SIGTERM) is False
        assert procs.group_ignores(child.pid, signal.SIGINT) is True
        assert procs.group_ignores(child.pid, signal.SIGTERM) is False
        os.kill(child.pid, signal.SIGKILL)
        os.waitid(os.P_PID, child.pid, os.WEXITED | os.WNOWAIT)
        assert procs.ignores(child.pid, signal.SIGINT) is None, "a zombie ignores nothing"
        assert procs.group_ignores(child.pid, signal.SIGINT) is False, "nor does a group of zombies"
    finally:
        if child.poll() is None:
            child.kill()
        child.wait()
        child.stdout.close()
    assert procs.ignores(child.pid, signal.SIGINT) is None, "gone"


def test_stop_group_of_a_group_that_is_already_gone_is_success():
    assert procs.stop_group(_exited_child(start_new_session=True))


def test_stop_group_without_poll_cannot_see_past_a_zombie():
    """The reason `poll` exists, shown rather than asserted: our own exited
    child is a zombie, still a member of its group, and without reaping it the
    group never reads as gone."""
    child = subprocess.Popen([sys.executable, "-c", "pass"], start_new_session=True)
    try:
        # Wait for it to exit without reaping it (WNOWAIT leaves the zombie).
        os.waitid(os.P_PID, child.pid, os.WEXITED | os.WNOWAIT)
        assert procs.pgid_alive(child.pid), "a zombie still counts as a member"
        assert procs.stop_group(child.pid, ((signal.SIGINT, 0.3),)) is False
        assert procs.stop_group(child.pid, ((signal.SIGINT, 0.3),), poll=child.poll)
    finally:
        child.wait()


@pytest.mark.parametrize("pgid", [0, 1, -3])
def test_stop_group_refuses_ids_that_are_not_a_rigs_group(pgid, monkeypatch):
    monkeypatch.setattr(os, "killpg", lambda *a: pytest.fail("signalled a nonsense id"))
    with pytest.raises(ValueError, match="refusing"):
        procs.stop_group(pgid)


def test_stop_group_refuses_the_callers_own_group(monkeypatch):
    monkeypatch.setattr(os, "killpg", lambda *a: pytest.fail("signalled our own group"))
    with pytest.raises(ValueError, match="refusing"):
        procs.stop_group(os.getpgrp())


def test_stop_group_lets_permission_errors_through_for_the_caller_to_word(monkeypatch):
    def refuse(pgid, sig):
        raise PermissionError

    monkeypatch.setattr(os, "killpg", refuse)
    with pytest.raises(PermissionError):
        procs.stop_group(os.getpgrp() + 1000)


def test_a_group_with_a_stopped_member_is_continued_after_half_a_second_and_the_rest_still_get_sigint(tmp_path):
    """The rig review of 4 Dec (B5), observed: a Sushi frozen by SIGSTOP
    took 9.3 s to restart, sitting through 3 s of SIGINT and 3 s of SIGTERM
    it could not act on. A member stopped like that is seen in /proc, and
    `FROZEN_GRACE` after the polite signal the group is sent SIGCONT (B5's
    review), so the stopped one acts on the SIGINT pending for it, as Sushi
    would to let go of its ports; a member that acts on SIGINT has it first,
    and its clean exit."""
    clean = tmp_path / "clean"
    woke = tmp_path / "woke"
    polite = subprocess.Popen(
        [sys.executable, "-c",
         "import signal, sys, time\n"
         f"signal.signal(signal.SIGINT, lambda *_: (open({str(clean)!r}, 'w').write('yes'), sys.exit(0)))\n"
         "print('ready', flush=True)\n"
         + HANDLED_WAIT],
        stdout=subprocess.PIPE, text=True, process_group=0,
    )
    frozen = subprocess.Popen(
        [sys.executable, "-c",
         "import signal, sys, time\n"
         f"signal.signal(signal.SIGINT, lambda *_: (open({str(woke)!r}, 'w').write('yes'), sys.exit(0)))\n"
         "print('ready', flush=True)\n"
         + HANDLED_WAIT],
        stdout=subprocess.PIPE, text=True, process_group=polite.pid)
    try:
        assert polite.stdout.readline().strip() == "ready" and frozen.stdout.readline().strip() == "ready"
        os.kill(frozen.pid, signal.SIGSTOP)
        deadline = time.monotonic() + 5
        while procs.frozen_members(polite.pid) != [frozen.pid]:
            assert time.monotonic() < deadline, "never seen stopped"
            time.sleep(0.01)

        def reap():
            polite.poll()
            frozen.poll()

        started = time.monotonic()
        assert procs.stop_group(polite.pid, procs.SHUTDOWN_STEPS, poll=reap, interval=0.02)
        took = time.monotonic() - started
        assert frozen.returncode == 0 and woke.read_text() == "yes", "continued, it acted on its SIGINT"
        assert polite.returncode == 0 and clean.read_text() == "yes", "SIGINT first, for the one that acts on it"
        assert procs.FROZEN_GRACE <= took < 2.0, f"{took:.2f}s"
    finally:
        for proc in (frozen, polite):
            if proc.poll() is None:
                proc.kill()
                proc.wait()
            proc.stdout.close()


def _seen_as(monkeypatch, pid, state):
    """/proc read as it is, but for `pid`, which reads as `state`: a state
    that cannot be held on cue (D), or one that outlasts SIGCONT (t, traced)."""
    real = procs._states

    def states(pgid):
        return [(member, state if member == pid else seen) for member, seen in real(pgid)]

    monkeypatch.setattr(procs, "_states", states)


def _handles(signals_file, exit_after=None):
    """A process in its own group that notes each SIGINT or SIGTERM it gets in
    `signals_file`, and exits `exit_after` seconds after the first, or never."""
    return subprocess.Popen(
        [sys.executable, "-c",
         "import signal, sys, time\n"
         "def got(sig, _):\n"
         f"    open({str(signals_file)!r}, 'a').write(signal.Signals(sig).name + '\\n')\n"
         + (f"    time.sleep({exit_after}); sys.exit(0)\n" if exit_after is not None else "")
         + "signal.signal(signal.SIGINT, got)\n"
         "signal.signal(signal.SIGTERM, got)\n"
         "print('ready', flush=True)\n"
         + HANDLED_WAIT],
        stdout=subprocess.PIPE, text=True, process_group=0)


def test_a_member_still_stopped_after_sigcont_is_killed_half_a_second_later(tmp_path, monkeypatch):
    """One SIGCONT does not move (a traced Sushi, t): it acts on no signal but
    SIGKILL, which goes to the group FROZEN_GRACE after the SIGCONT."""
    signals_file = tmp_path / "signals"
    child = _handles(signals_file)
    try:
        assert child.stdout.readline().strip() == "ready"
        _seen_as(monkeypatch, child.pid, "t")
        started = time.monotonic()
        assert procs.stop_group(child.pid, procs.SHUTDOWN_STEPS, poll=child.poll, interval=0.02)
        took = time.monotonic() - started
        assert child.returncode == -signal.SIGKILL
        assert 2 * procs.FROZEN_GRACE <= took < 2.0, f"{took:.2f}s"
        assert signals_file.read_text().split() == ["SIGINT"], "no SIGTERM step waited out"
    finally:
        if child.poll() is None:
            child.kill()
            child.wait()
        child.stdout.close()


def test_a_hung_stop_kills_a_stopped_member_at_half_a_second(tmp_path, monkeypatch):
    """`HUNG_STEPS`' SIGINT step is FROZEN_GRACE long, so the half-second
    check for a stopped member falls at its end: SIGKILL comes at half a
    second, and a SIGCONT, when one goes out at all, goes with it, too late
    to act on, as recorder_process.serve's docstring says (#330's
    re-review)."""
    signals_file = tmp_path / "signals"
    child = _handles(signals_file)
    sent: list[str] = []
    killpg = procs.os.killpg

    def recording(pgid, sig):
        if sig:  # 0 asks whether the group is there
            sent.append(signal.Signals(sig).name)
        return killpg(pgid, sig)

    try:
        assert child.stdout.readline().strip() == "ready"
        _seen_as(monkeypatch, child.pid, "t")
        monkeypatch.setattr(procs.os, "killpg", recording)
        started = time.monotonic()
        assert procs.stop_group(child.pid, procs.HUNG_STEPS, poll=child.poll, interval=0.02)
        took = time.monotonic() - started
        monkeypatch.undo()
        assert child.returncode == -signal.SIGKILL
        assert procs.HUNG_STEPS[0] == (signal.SIGINT, procs.FROZEN_GRACE)
        # The check can land on the step's last tick (5 runs in 7 here sent
        # none): a SIGCONT then goes out with SIGKILL, too late to act on.
        assert sent in (["SIGINT", "SIGKILL"], ["SIGINT", "SIGCONT", "SIGKILL"]), sent
        # Under the SIGKILL step's own 2 s, with room for a loaded runner
        # (#334's review): a SIGKILL that waited out the escalation fails.
        assert procs.FROZEN_GRACE <= took < 3 * procs.FROZEN_GRACE, f"{took:.2f}s"
    finally:
        if child.poll() is None:
            child.kill()
            child.wait()
        child.stdout.close()


def test_a_member_in_uninterruptible_sleep_is_not_killed_early(tmp_path, monkeypatch):
    """B5's review: D counted as frozen, so a recorder finishing its take on
    SIGINT (fsyncs, the WAV read back), seen in D at any tick, sent the group
    to SIGKILL and cut the take off. A member read as D the whole time, that
    takes 1.5 s over its SIGINT, exits on it."""
    signals_file = tmp_path / "signals"
    child = _handles(signals_file, exit_after=1.5)
    try:
        assert child.stdout.readline().strip() == "ready"
        _seen_as(monkeypatch, child.pid, "D")
        assert procs.frozen_members(child.pid) == []
        assert procs.stop_group(child.pid, procs.SHUTDOWN_STEPS, poll=child.poll, interval=0.02)
        assert child.returncode == 0, "it finished on SIGINT"
        assert signals_file.read_text().split() == ["SIGINT"]
    finally:
        if child.poll() is None:
            child.kill()
            child.wait()
        child.stdout.close()


def test_a_group_with_no_frozen_member_has_none():
    child = _spawn_group()
    try:
        assert child.stdout.readline().strip() == "ready"
        assert procs.frozen_members(child.pid) == []
    finally:
        child.kill()
        child.wait()
        child.stdout.close()


def test_stop_group_gives_each_step_its_grace_before_the_next(monkeypatch):
    """With the clock stood in for: the second signal is not sent before the
    first one's whole wait has passed."""
    from types import SimpleNamespace

    clock = _Clock()
    monkeypatch.setattr(procs, "time", SimpleNamespace(
        monotonic=clock.monotonic, sleep=clock.sleep))
    sent = []
    monkeypatch.setattr(os, "killpg", lambda pgid, sig: sent.append((sig, clock.now)))
    monkeypatch.setattr(procs, "pgid_alive", lambda pgid: True)  # never dies
    pgid = os.getpgrp() + 1000
    assert procs.stop_group(pgid, ((signal.SIGINT, 3.0), (signal.SIGKILL, 2.0))) is False
    (_, first), (_, second) = sent
    assert second - first >= 3.0


def test_a_recorded_process_that_ignores_a_signal_is_sent_the_next_at_once(tmp_path):
    """`stop_recorded`, as `stop_group` (#236)."""
    from sushi_rig import vistap
    from sushi_rig.procs import stop_recorded

    link = tmp_path / "pw-loopback"
    link.symlink_to(sys.executable)
    proc = subprocess.Popen([str(link), "-c", "import signal, time\n"
                             "signal.signal(signal.SIGINT, signal.SIG_IGN)\n"
                             "print('ready', flush=True)\n"
                             "time.sleep(60)\n"], stdout=subprocess.PIPE, text=True)
    try:
        assert proc.stdout.readline().strip() == "ready"
        started = time.monotonic()
        assert stop_recorded(proc.pid, vistap.starttime(proc.pid), "pw-loopback",
                             ((signal.SIGINT, 3.0), (signal.SIGTERM, 3.0))) == []
        assert proc.wait(timeout=5) == -signal.SIGTERM
        assert time.monotonic() - started < 2.0
    finally:
        if proc.poll() is None:
            proc.kill()
        proc.wait()
        proc.stdout.close()


def test_a_recorded_process_is_stopped_through_a_pidfd_only_if_it_is_the_one_recorded(tmp_path):
    """`stop_recorded`: by pid, start time and name, checked after the pidfd
    is open, so the signals reach the process checked (PR #200)."""
    import signal as signals
    import subprocess
    import sys

    from sushi_rig import vistap
    from sushi_rig.procs import stop_recorded

    link = tmp_path / "pw-loopback"
    link.symlink_to(sys.executable)
    steps = ((signals.SIGTERM, 2.0), (signals.SIGKILL, 2.0))
    proc = subprocess.Popen([str(link), "-c", "import time; time.sleep(60)"])
    try:
        started = vistap.starttime(proc.pid)
        with pytest.raises(ValueError, match="not signalled"):
            stop_recorded(proc.pid, started, "other-name", steps)
        with pytest.raises(ValueError, match="not signalled"):
            stop_recorded(proc.pid, started + 1, "pw-loopback", steps)
        assert proc.poll() is None, "refused: nothing sent"
        assert stop_recorded(proc.pid, started, "pw-loopback", steps) == []
        assert proc.wait(timeout=5) == -signals.SIGTERM
        with pytest.raises(ValueError):
            stop_recorded(1, 0, "init", steps)
    finally:
        if proc.poll() is None:
            proc.kill()
        proc.wait()


def test_wait_for_grpc_asks_again_within_a_twentieth_of_a_second(monkeypatch):
    """Sushi loads a rig in 25 to 50 ms; a quarter-second poll was most of
    the wait (the rig review's C2)."""
    answers = iter([False, False, True])
    slept: list[float] = []
    monkeypatch.setattr(procs, "port_is_open", lambda host, port: next(answers))
    monkeypatch.setattr(procs.time, "sleep", slept.append)
    assert procs.wait_for_grpc("127.0.0.1", 1, timeout=5.0)
    assert len(slept) == 2 and max(slept) <= 0.05, slept
