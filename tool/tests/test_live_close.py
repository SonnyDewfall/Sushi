"""`live.close_controller`: an elkpy connection lets go of its file
descriptors when it is closed, not when the garbage collector next runs.

Found on the rig machine on 2026-11-02: the agent, connecting once a second
under the web UI's poll of /live, died with "OSError: [Errno 24] Too many open
files". elkpy 1.3.0's own close() stops its notification loop without closing
it. The test against real elkpy runs where elkpy is installed (the container
job installs the `live` extra; the fast job does not) and needs no Sushi: with
nothing listening, the controller still builds its loop and thread.

`close_controller` reads elkpy's private attributes, checked against 1.3.0
only. If a later elkpy renames them, the fake-object tests below still pass,
and the real-elkpy test is the one that says so.
"""

from __future__ import annotations

import asyncio
import contextlib
import gc
import io
import os
import socket
import threading
import time

import pytest

from sushi_rig import live


def _open_fds() -> int:
    return len(os.listdir("/proc/self/fd"))


# gRPC closes a channel's pollers (an epoll and an eventfd each) on threads of
# its own, a few milliseconds after the channel is closed: counted straight
# after a batch, up to two pairs of them were still open, alone on a quiet
# machine as well as under the suite, and failed the test 2 times in 40
# (#170). They are gone within about 20 ms. A descriptor that leaks is never
# gone, so waiting for them hides nothing.
SETTLE = 0.25
SETTLE_TIMEOUT = 5.0


def _fewest_fds(window: float = SETTLE) -> int:
    """The fewest descriptors open over `window` seconds: the count without
    whatever gRPC is still closing."""
    end = time.monotonic() + window
    fewest = _open_fds()
    while time.monotonic() < end:
        time.sleep(0.01)
        fewest = min(fewest, _open_fds())
    return fewest


def _fds_once_at_most(limit: int, timeout: float = SETTLE_TIMEOUT) -> int:
    """The count as soon as it is `limit` or fewer, or after `timeout`."""
    end = time.monotonic() + timeout
    count = _open_fds()
    while count > limit and time.monotonic() < end:
        time.sleep(0.01)
        count = _open_fds()
    return count


def _unused_address() -> str:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return f"127.0.0.1:{s.getsockname()[1]}"


def test_a_real_elkpy_connection_closed_here_leaves_no_descriptors_behind():
    """Measured as a leak's shape, not a count: the descriptors open in the
    whole process move with whatever other threads are doing (a test before
    this one still closing its files once pushed a plain count past its
    limit), so the first batch of connections warms up whatever gRPC keeps
    for good, and then two equal batches are counted. A leak grows each batch
    by the same amount (about three a connection under elkpy's own close, 45
    a batch); a close that lets go grows the second by nothing. Each count is
    taken once gRPC has closed the pollers of the batch before it (#170)."""
    pytest.importorskip("elkpy")
    address = _unused_address()
    cycles = 15

    def batch() -> None:
        for _ in range(cycles):
            with contextlib.redirect_stdout(io.StringIO()):  # elkpy prints on connect
                controller = live.connect(address)
            live.close_controller(controller)
            del controller

    gc.collect()
    gc.disable()  # what the agent sees between collections: nothing frees a cycle
    try:
        batch()  # warm-up: gRPC's own shared machinery, made once
        first = _fewest_fds()
        batch()
        second = _fewest_fds()
        batch()
        third = _fds_once_at_most(second + 2)
    finally:
        gc.enable()
    assert third - second <= 2, (
        f"{third - second} descriptors left by the last {cycles} connections "
        f"({second - first} by the {cycles} before)")


class _FakeNotifications:
    """The shape of elkpy 1.3.0's NotificationController in a synchronous
    context: a loop run forever in a thread of its own, with a task on it."""

    def __init__(self):
        self._async = False
        self._parent = None
        self.loop = asyncio.new_event_loop()
        self.tasks = []
        self.notification_thread = threading.Thread(target=self.loop.run_forever, daemon=True)
        self.notification_thread.start()
        self.tasks.append(asyncio.run_coroutine_threadsafe(asyncio.sleep(3600), self.loop))

    def close(self):
        for task in self.tasks:
            task.cancel()
        if not self._async:
            self.loop.call_soon_threadsafe(self.loop.stop)


class _FakeSub:
    def __init__(self, parent):
        self._parent = parent
        self.stub = object()


class _FakeController:
    def __init__(self):
        self.notifications = _FakeNotifications()
        self.notifications._parent = self
        self.parameters = _FakeSub(self)
        self.closed = 0

    def close(self):
        self.closed += 1
        self.notifications.close()


def test_the_loop_is_stopped_and_closed_and_the_cycle_broken():
    controller = _FakeController()
    notifications = controller.notifications
    live.close_controller(controller)
    assert controller.closed == 1
    assert not notifications.notification_thread.is_alive()
    assert notifications.loop.is_closed()
    assert vars(controller.parameters) == {}, "the sub-controller no longer points back"
    notifications.close()  # elkpy's __del__ does this again: it must do nothing now


def test_a_thread_that_will_not_stop_is_left_with_its_loop(monkeypatch):
    controller = _FakeController()
    notifications = controller.notifications
    release = threading.Event()
    running = notifications.notification_thread
    stuck = threading.Thread(target=release.wait, daemon=True)
    stuck.start()
    notifications.notification_thread = stuck
    monkeypatch.setattr(live, "CLOSE_TIMEOUT", 0.05)
    try:
        live.close_controller(controller)
        assert not notifications.loop.is_closed(), "not closed from under a thread still in it"
    finally:
        release.set()
        loop = notifications.loop  # already asked to stop, by elkpy's close
        running.join(timeout=2)
        pending = [task for task in asyncio.all_tasks(loop) if not task.done()]
        for task in pending:
            task.cancel()
        # Only when there is something to wait for: `gather()` of nothing
        # asks for the current event loop, which this thread has none of
        # (RuntimeError on 3.12, ValueError on 3.13), and whether the
        # cancelled sleep is still pending here is a matter of timing.
        if pending:
            loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
        loop.close()


def test_a_controller_with_no_notification_thread_is_only_closed():
    class Plain:
        closed = False

        def close(self):
            self.closed = True

    plain = Plain()
    live.close_controller(plain)
    assert plain.closed
