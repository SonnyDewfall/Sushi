"""The guitar's tuner (#58): what it reads, and the agent's reading of it.

GxTuner sits on a track of its own that hears the guitar's port dry, before
the amp and every effect (`rigfile.TUNER_TRACK` says how and why), and it is
always on: never bypassed. Its `FREQ` output port is the frequency it
detects, in hertz, and 0 when it hears no note. Sushi lists an output port
as a parameter that is not automatable, and `get_parameter_value_in_domain`
reads it straight from the plugin's buffer
(tool/spikes/tuner/README.md, measured in CI's image: a sine read back to
within 0.003 cents; the plugin itself updates about 11 times a second).

## What the page is told

`note_of` turns hertz into the nearest equal-tempered note against A4 at
440 Hz, fixed (decided with the owner, 29 Nov), and how many cents the
reading is off it: from -50 up to, not including, +50, so a reading exactly
between two notes is the upper one, 50 cents flat. No note for 0, or for
anything that is not a positive finite number. The page shows the note, its
octave, the cents as a signed whole number and a needle; that drawing is
rig.js's (`tunerView`).

## How it is read

`TunerReader` holds one connection to Sushi and reads `FREQ` on it about ten
times a second (`TUNER_PERIOD_S`), never a connection a read: a fresh one
costs a dozen sub-controllers, an RPC and a thread (`agent.Live`), and was
measured at 3.4 to 4.3 ms a read against 0.8 on a held one. It reads only
while asked, on a lease, as the record meters measure (#254,
`recorder.METER_LEASE_S`): each ask (GET /tuner) arms it for
`TUNER_LEASE_S`, and once no page asks it closes its connection and stops,
so with no page asking it costs nothing. Every page shares the one reading.

Its calls run on a thread of its own, not in the agent's pool of Sushi
calls, so a stuck read never takes a worker from a fader, and a fader never
holds up the tuner. A call Sushi does not answer within `TUNER_CALL_TIMEOUT`
cannot be stopped (`agent.LIVE_TIMEOUT` says why); the reader says so, makes
no further call until it returns, and then starts again on a new connection.

The processor's ids are looked up once a connection and then every
`TUNER_FIND_S`, found or not, and after any failure on a new connection.
The reader holds no connection at all while the rig is started, stopped,
restarted or switched, since Sushi is going or coming and an id from before
a restart may name another processor in the next Sushi; anything else the
agent does under its lock (a save, a rig file edit, an amp change) leaves it
reading. Nothing here is remembered for /health: a page asks ten times a
second, and a reading that cannot be had is said in the answer (`state`,
`reason`), greyed on the page, and never an error.

Not run against the rig: a real string (harmonics, a pluck's decay, the low
E's weak fundamental), PipeWire's JACK and the interface. A sine through the
agent's path, in CI's container, is `tests/test_tuner_sushi.py`.
"""

from __future__ import annotations

import asyncio
import concurrent.futures
import math
import time
from typing import Any, Awaitable, Callable

# A4, fixed (#58): the owner chose not to offer another reference.
A4_HZ = 440.0
A4_MIDI = 69
NOTE_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")
# The page shows a note in tune, green, within this many cents either way,
# as the cents it shows them (rounded): the owner's ±3 (rig.js `tunerView`).
IN_TUNE_CENTS = 3

# How often the reader reads: about the plugin's own rate (11.2 to 11.3
# updates a second, measured), past which a read buys nothing.
TUNER_PERIOD_S = 0.1
# How long one ask keeps the reader reading: `recorder.METER_LEASE_S`'s
# reasoning. A page asks ten times a second while it shows the tuner, so two
# seconds outlasts a few missed asks, and no more is spent for a page gone.
TUNER_LEASE_S = 2.0
# A reading older than this is not shown as the string's: Sushi is slow, or
# the reader stopped. Five reads missed.
TUNER_STALE_S = 0.5
# How long one call to Sushi may take before the reader stops waiting. A read
# takes about a millisecond on a held connection (p99 1.4 ms at 10 a second);
# a connect, a dozen RPCs. A guess with room in it.
TUNER_CALL_TIMEOUT = 2.0
# How often the processor's ids are looked up again on a held connection,
# whether they were found or not.
TUNER_FIND_S = 1.0
# How long to wait after a failure before connecting again: a Sushi that is
# not there is not asked ten times a second.
TUNER_RETRY_S = 1.0


def note_of(hz: Any, a4: float = A4_HZ) -> dict[str, Any] | None:
    """The nearest equal-tempered note to `hz` against `a4`, as
    `{"note", "octave", "cents", "midi"}` (scientific pitch: A4 is "A", 4;
    `cents` from -50 up to, not including, +50, to 0.01), or None when `hz`
    is no note: 0 (GxTuner's word for nothing heard), negative, not a
    number, infinite, or a bool. Pure."""
    if isinstance(hz, bool) or not isinstance(hz, (int, float)) or not math.isfinite(hz) or hz <= 0:
        return None
    midi = A4_MIDI + 12.0 * math.log2(hz / a4)
    nearest = math.floor(midi + 0.5)
    cents = round((midi - nearest) * 100.0, 2)
    if cents >= 50.0:  # rounding to 0.01 can reach the next note's -50
        nearest, cents = nearest + 1, round(cents - 100.0, 2)
    return {
        "note": NOTE_NAMES[nearest % 12],
        "octave": nearest // 12 - 1,
        "cents": cents + 0.0,  # never -0.0
        "midi": nearest,
    }


def shown_cents(cents: float) -> int:
    """`cents` as the page shows it: the nearest whole cent, a half rounded
    away from zero, so -3.5 and +3.5 both show 4. Decided on the size alone,
    as rig.js's `tunerView` decides it: Python's `round` (half to even) and
    JavaScript's `Math.round` (half up) disagree at -3.5. Pure."""
    whole = math.floor(abs(cents) + 0.5)
    return -whole if cents < 0 else whole


def in_tune(cents: float) -> bool:
    """Whether a note `cents` off is shown in tune: within `IN_TUNE_CENTS`
    as it is shown (`shown_cents`), the same either side. Pure; what
    rig.js's `tunerView` decides."""
    return abs(shown_cents(cents)) <= IN_TUNE_CENTS


def without_tuner(reading: dict[str, Any]) -> dict[str, Any]:
    """A `/live` answer without the guitar's tuner or its track (#58): the
    compiler's, and no channel, so the rack never draws it as one. Pure."""
    from .rigfile import TUNER, TUNER_TRACK

    hidden = {TUNER, TUNER_TRACK}
    out = dict(reading)
    for key in ("processors", "parameter_info", "tracks"):
        value = out.get(key)
        if isinstance(value, dict):
            out[key] = {name: v for name, v in value.items() if name not in hidden}
    return out


Blocking = Callable[..., Any]


class TunerReader:
    """The tuner's reading, kept while asked (see the module docstring).

    Everything that touches Sushi is a blocking callable, run on the
    reader's own thread: `connect()` a connection, `disconnect(c)` closes
    it, `find(c)` the tuner's ids on it or None when the rig has no tuner,
    `read(c, ids)` the hertz. `rig_up()` is whether a rig is up (the state
    file; called only when not connected), `busy()` whether the rig is
    being started, stopped or switched (not any command under the agent's
    lock). `clock` and `sleep` are injectable for the tests.
    """

    def __init__(
        self, *, connect: Blocking, disconnect: Blocking, find: Blocking, read: Blocking,
        rig_up: Callable[[], bool], busy: Callable[[], bool],
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        lease_s: float = TUNER_LEASE_S, period_s: float = TUNER_PERIOD_S,
        call_timeout: float = TUNER_CALL_TIMEOUT, find_s: float = TUNER_FIND_S,
        retry_s: float = TUNER_RETRY_S, stale_s: float = TUNER_STALE_S,
    ) -> None:
        self._connect, self._disconnect, self._find, self._read = connect, disconnect, find, read
        self._rig_up, self._busy = rig_up, busy
        self.clock, self.sleep = clock, sleep
        self.lease_s, self.period_s, self.call_timeout = lease_s, period_s, call_timeout
        self.find_s, self.retry_s, self.stale_s = find_s, retry_s, stale_s
        self._executor = concurrent.futures.ThreadPoolExecutor(1, thread_name_prefix="sushi-rig-tuner")
        self._until = float("-inf")
        self._task: asyncio.Task | None = None
        self._conn: Any = None
        self._ids: Any = None
        self._found_at = float("-inf")
        self._retry_at = float("-inf")
        self._stuck: concurrent.futures.Future | None = None
        self._stuck_since = 0.0
        self._closed = False
        # What the page is told, until the next reading: `state` and the rest.
        self._said: dict[str, Any] = {"state": "starting", "reason": "the tuner is starting to read"}
        self._read_at: float | None = None
        self.reads = 0  # reads made, for the tests and for anyone curious

    # ----------------------------------------------------------------- asking

    def ask(self) -> dict[str, Any]:
        """Arm the reader for `lease_s` more, starting it if it is not
        reading, and what it has: GET /tuner's answer."""
        if self._closed:
            return self._answer({"state": "unavailable", "reason": "the agent is stopping"})
        self._until = self.clock() + self.lease_s
        if self._task is None or self._task.done():
            self._said = {"state": "starting", "reason": "the tuner is starting to read"}
            self._read_at = None
            self._task = asyncio.ensure_future(self._run())
            self._task.add_done_callback(lambda t: t.cancelled() or t.exception())
        return self._answer(dict(self._said))

    @property
    def reading(self) -> bool:
        """Whether the reader is reading now (its lease has not run out)."""
        return self._task is not None and not self._task.done()

    def _answer(self, said: dict[str, Any]) -> dict[str, Any]:
        if said.get("state") in ("note", "quiet") and self._read_at is not None:
            age = self.clock() - self._read_at
            said["age_s"] = round(age, 3)
            if age > self.stale_s:
                said = {"state": "stale", "age_s": round(age, 3),
                        "reason": f"the tuner's last reading is {age:.1f}s old: Sushi is slow to answer"}
        said.setdefault("hz", None)
        return {"ok": True, "a4_hz": A4_HZ, "period_s": self.period_s, "lease_s": self.lease_s, **said}

    # ---------------------------------------------------------------- reading

    async def _run(self) -> None:
        try:
            while not self._closed and self.clock() < self._until:
                began = self.clock()
                await self._tick()
                await self.sleep(max(0.0, self.period_s - (self.clock() - began)))
        finally:
            await self._drop()

    async def _tick(self) -> None:
        if self._stuck is not None:
            if not self._stuck.done():
                self._said = {"state": "unreachable", "reason": (
                    f"Sushi has not answered the tuner for {self.clock() - self._stuck_since:.0f}s, "
                    "so it is not asked again until it does")}
                return
            # It came back: whatever connection it was on is not trusted.
            self._stuck = None
            await self._drop()
        if self._busy():
            # Sushi is going or coming: an id from before a restart may name
            # another processor after it, so nothing is held across one.
            await self._drop()
            self._said = {"state": "busy", "reason": "the rig is starting, stopping or switching"}
            return
        try:
            if self._conn is None:
                if self.clock() < self._retry_at:
                    return
                if not self._rig_up():
                    self._retry_at = self.clock() + self.retry_s
                    self._said = {"state": "no_rig", "reason": "no rig is up"}
                    return
                self._conn = await self._call(self._connect)
                self._ids, self._found_at = None, float("-inf")
            # Looked for once a connection, and then once every `find_s`,
            # whether it was found or not: a rig with no tuner is asked no
            # more often than one with (the page keeps the lease while it
            # asks once a second about a rig with none).
            if self.clock() - self._found_at >= self.find_s:
                self._ids = await self._call(self._find, self._conn)
                self._found_at = self.clock()
            if self._ids is None:
                self._said = {"state": "no_tuner", "reason": (
                    "the running rig has no tuner: it has no channel on the guitar's input, "
                    "or it was started before the tuner existed (restart it)")}
                return
            hz = await self._call(self._read, self._conn, self._ids)
        except _Stuck:
            return
        except Exception as exc:  # noqa: BLE001 -- said in the answer, then a new connection
            await self._drop()
            self._retry_at = self.clock() + self.retry_s
            self._said = {"state": "unreachable",
                          "reason": " ".join(f"the tuner could not be read: {type(exc).__name__}: {exc}".split())[:300]}
            return
        self.reads += 1
        self._read_at = self.clock()
        note = note_of(hz)
        hz = float(hz) if isinstance(hz, (int, float)) and not isinstance(hz, bool) and math.isfinite(hz) else None
        if note is None:
            self._said = {"state": "quiet", "hz": hz, "reason": "no note: the tuner hears nothing it can name"}
        else:
            self._said = {"state": "note", "hz": round(hz, 3), **note}

    async def _call(self, fn: Blocking, *args: Any) -> Any:
        future = self._executor.submit(fn, *args)
        try:
            return await asyncio.wait_for(asyncio.wrap_future(future), self.call_timeout)
        except asyncio.CancelledError:
            # The reader is stopping (`close`) with this call in flight. A
            # connect's connection, when it comes, is nobody's: closed then,
            # however late. Any other call's connection is `_conn`, which
            # `_drop` closes.
            if fn is self._connect:
                future.add_done_callback(
                    lambda f: self._close_later(None if f.cancelled() or f.exception() else f.result()))
            raise
        except asyncio.TimeoutError:
            if future.done() and not future.cancelled():
                return future.result()
            # Cannot be stopped: wait for it, call nothing meanwhile, and
            # forget the connection it was using once it is back.
            self._stuck, self._stuck_since = future, self.clock()
            if fn is self._connect:  # the connection it returns late is nobody's
                future.add_done_callback(
                    lambda f: self._close_later(None if f.cancelled() or f.exception() else f.result()))
            else:
                held, self._conn = self._conn, None
                future.add_done_callback(lambda _f: self._close_later(held))
            self._ids, self._found_at = None, float("-inf")
            self._said = {"state": "unreachable",
                          "reason": f"Sushi did not answer the tuner within {self.call_timeout:g}s"}
            raise _Stuck() from None

    def _close_later(self, conn: Any) -> None:
        """Close a connection a stuck or cancelled call was using, once it is
        back: in the reader's thread, which is free again then; or, once the
        reader has shut its thread down, here, in whatever thread the call
        came back on. Never left open."""
        if conn is None:
            return
        try:
            self._executor.submit(self._quietly_disconnect, conn)
        except RuntimeError:  # the executor has shut down with the agent
            self._quietly_disconnect(conn)

    def _quietly_disconnect(self, conn: Any) -> None:
        try:
            self._disconnect(conn)
        except Exception:  # noqa: BLE001 -- a close that fails changes no reading
            pass

    async def _drop(self) -> None:
        """Close the held connection, if there is one, and forget its ids.
        The close is queued on the reader's thread, behind any call still in
        it, and runs however long that takes: waited for here only up to
        `call_timeout`, and never cancelled (`close` shuts the thread down
        without cancelling what is queued)."""
        conn, self._conn, self._ids, self._found_at = self._conn, None, None, float("-inf")
        if conn is None:
            return
        try:
            closing = self._executor.submit(self._quietly_disconnect, conn)
        except RuntimeError:  # the thread is gone: close it here
            self._quietly_disconnect(conn)
            return
        try:
            # Shielded: a wait that times out or is cancelled must not cancel
            # the close itself, still queued behind a stuck call.
            await asyncio.wait_for(asyncio.shield(asyncio.wrap_future(closing)), self.call_timeout)
        except asyncio.TimeoutError:
            pass

    async def close(self) -> None:
        """Stop reading and let go of the connection: the agent is stopping."""
        self._closed = True
        task = self._task
        if task is not None and not task.done():
            task.cancel()
            try:
                await task
            except BaseException:  # noqa: BLE001 -- cancelled, or what it raised: it is over
                pass
        await self._drop()
        # Not `cancel_futures`: a close queued behind a call Sushi has not
        # answered must still run when that call comes back.
        self._executor.shutdown(wait=False)


class _Stuck(Exception):
    """A call to Sushi the reader gave up waiting for (`TunerReader._call`)."""
