"""A qpwgraph started again is said (#349's run on the rig).

qpwgraph that dies within its watch is started again, up to three attempts
in all (#14). On the rig, a start where it died and was started again said
so nowhere: not in `up`'s output, not in the agent's log; only the play
log's `qpwgraph_kept` phase, about two watches long, hinted at it. Now each
retry is a line in the agent's log (`start_children`'s `say`), the count is
handed on (`qpwgraph_attempts`, for the play log's start event), and one
kept after a retry is a warning, so `up` says it whichever way it ran.
Stand-ins for every process; nothing here starts qpwgraph.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from sushi_rig import qpwgraph, rig
from sushi_rig.qpwgraph import QPWGRAPH_ATTEMPTS, QPWGRAPH_SETTLE


class _Proc:
    def __init__(self, status=None):
        self.pid = 4321
        self.status = status

    def poll(self):
        return self.status

    def kill(self):
        self.status = -9

    def wait(self, timeout=None):
        return self.status


def _kept(monkeypatch, first, then):
    """`keep_qpwgraph` on a first qpwgraph that exited with `first` (None:
    up), each attempt after it exiting with the next of `then`; what
    `retried` heard, and what was kept."""
    left = list(then)
    monkeypatch.setattr(qpwgraph, "launch_qpwgraph",
                        lambda child, root, env, logs, process_group=None: _Proc(left.pop(0)))
    heard: list = []
    kept = qpwgraph.keep_qpwgraph(_Proc(first), {"command": ["qpwgraph"]}, None, {}, None,
                                  since=0.0, attempts=3, settle=0.0,
                                  retried=lambda attempt, status: heard.append((attempt, status)))
    return heard, kept


def test_keeping_one_that_stayed_up_hears_no_retry(monkeypatch):
    heard, kept = _kept(monkeypatch, None, [])
    assert heard == [] and kept is not None


def test_each_retry_is_heard_with_its_number_and_why_the_one_before_went(monkeypatch):
    heard, kept = _kept(monkeypatch, 2, [None])
    assert heard == [(2, 2)] and kept is not None
    heard, kept = _kept(monkeypatch, 2, [-6, 2])
    assert heard == [(2, 2), (3, -6)] and kept is None


def _start(tmp_path, statuses, *, kept=True):
    """`start_children` over qpwgraph and Sushi, its keep a stand-in that
    reports a retry for each of `statuses` and keeps one or not."""
    plan = [{"name": name, "command": [name], "optional": False} for name in ("qpwgraph", "sushi")]
    launch = SimpleNamespace(root=tmp_path, children=plan, amp_model=None, amp_values={})
    said: list[str] = []
    counted: list[int] = []

    def keep(proc, child, root, env, logs, *, since, retried):
        for attempt, status in enumerate(statuses, start=2):
            retried(attempt, status)
        return proc if kept else None

    procs, problems, failure = rig.start_children(
        launch, env={}, logs=tmp_path, spawn=lambda command, *, cwd, env, log: _Proc(),
        launch_qpwgraph=lambda child, root, env, logs: _Proc(), keep_qpwgraph=keep,
        sushi_ready=lambda alive: True, link_problems=lambda *a: [], replay_amp=lambda values: None,
        say=said.append, qpwgraph_attempts=counted.append,
    )
    assert failure is None
    return procs, problems, said, counted


def test_a_first_time_start_says_nothing_more_and_counts_one(tmp_path):
    procs, problems, said, counted = _start(tmp_path, [])
    assert "qpwgraph" in procs and problems == [] and said == [] and counted == [1]


def test_a_retry_is_a_line_each_and_a_warning_with_the_attempt_it_took(tmp_path):
    procs, problems, said, counted = _start(tmp_path, [2])
    assert said == [f"qpwgraph exited (status 2) within {QPWGRAPH_SETTLE:g} s of starting; "
                    f"starting it again, attempt 2 of {QPWGRAPH_ATTEMPTS}"]
    assert counted == [2] and "qpwgraph" in procs
    assert problems == [f"qpwgraph stayed up on attempt 2 of {QPWGRAPH_ATTEMPTS}: the first exited "
                        f"(status 2) within {QPWGRAPH_SETTLE:g} s of starting (#14)"]


def test_two_retries_are_two_lines_and_say_both_statuses(tmp_path):
    _, problems, said, counted = _start(tmp_path, [2, 2])
    assert [line.split("; ")[1] for line in said] == [
        f"starting it again, attempt 2 of {QPWGRAPH_ATTEMPTS}", f"starting it again, attempt 3 of {QPWGRAPH_ATTEMPTS}"]
    assert counted == [3]
    assert problems == [f"qpwgraph stayed up on attempt 3 of {QPWGRAPH_ATTEMPTS}: the first 2 exited "
                        f"(status 2, 2) within {QPWGRAPH_SETTLE:g} s of starting (#14)"]


def test_one_given_up_on_is_counted_and_said_as_before_not_as_kept(tmp_path):
    procs, problems, said, counted = _start(tmp_path, [2, 2], kept=False)
    assert "qpwgraph" not in procs and len(said) == 2 and counted == [3]
    assert problems == [rig.qpwgraph_problem(tmp_path)]


def test_a_start_that_fails_before_qpwgraph_is_kept_counts_nothing(tmp_path):
    plan = [{"name": name, "command": [name], "optional": False} for name in ("qpwgraph", "sushi")]
    launch = SimpleNamespace(root=tmp_path, children=plan, amp_model=None, amp_values={})
    counted: list[int] = []
    _, _, failure = rig.start_children(
        launch, env={}, logs=tmp_path, spawn=lambda command, *, cwd, env, log: _Proc(),
        launch_qpwgraph=lambda child, root, env, logs: _Proc(),
        keep_qpwgraph=lambda *a, **k: pytest.fail("not kept: Sushi never came up"),
        sushi_ready=lambda alive: False, link_problems=lambda *a: [], replay_amp=lambda values: None,
        qpwgraph_attempts=counted.append,
    )
    assert failure and counted == []


def test_a_start_abandoned_while_qpwgraph_is_kept_counts_nothing(tmp_path):
    """#349's review: an abandoned start's thread goes on, and its count came
    in when the keep returned, perhaps after the next step had cleared the
    count for its own start. Given up while kept, it counts nothing."""
    plan = [{"name": name, "command": [name], "optional": False} for name in ("qpwgraph", "sushi")]
    launch = SimpleNamespace(root=tmp_path, children=plan, amp_model=None, amp_values={})
    counted: list[int] = []
    gave_up: list[bool] = []

    def keep(proc, child, root, env, logs, *, since, retried):
        retried(2, 2)
        gave_up.append(True)  # the step's time ran out while this one was kept
        return proc

    _, _, failure = rig.start_children(
        launch, env={}, logs=tmp_path, spawn=lambda command, *, cwd, env, log: _Proc(),
        launch_qpwgraph=lambda child, root, env, logs: _Proc(), keep_qpwgraph=keep,
        sushi_ready=lambda alive: True, link_problems=lambda *a: [], replay_amp=lambda values: None,
        abandoned=lambda: bool(gave_up), qpwgraph_attempts=counted.append,
    )
    assert failure and "abandoned" in failure and gave_up and counted == []
