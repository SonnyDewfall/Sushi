"""Keep that (#225): the last minute or so of playing, saved as a take.

A take has to be started before the playing it records. Keep that is for the
other case: something good was just played with nothing recording. While the
machine file's `recorder: keep` is on, the recorder holds the last
`keep_seconds` of what a take would record (`KeepBuffer`), and a keep writes
that out as a take of its own, named, finished and checked like any other,
with `kept` in its take.yaml.

## Off unless the machine file turns it on

What a buffer costs is this machine's: its memory (the history below, all of
it, from the moment it is armed) and a JACK client of its own whose callback
copies the columns of a take every cycle. So it is the machine file that turns
it on (`machine.MachineSpec.keep_setting`), and with `keep: off`, the default,
nothing here runs: no buffer, no client, no ports, and the recorder costs
nothing until a take, as before.

`mix` keeps the master alone; `stems` every stem a take records. The engine
captures every column of the plan either way, so a take started while a
buffer is armed reads the same client (`SharedEngine`) rather than opening a
second one on the same ports; only the history differs.

## The history is the live ring, written oldest-first

The process callback writes each block's kept columns straight into a
circular history of `keep_seconds + KEEP_MARGIN_S` (`KeepBuffer._push`), and
never waits: nothing drains it, the oldest frame is simply written over. A
keep writes the window, oldest first, from the live history, half a second at
a time (`save`), with no copy of the whole window made first: the copy would
be another 23 to 184 MB at the moment the player wants the machine to carry
on playing. Writing oldest first is what makes this safe: the window's oldest
frame is `KEEP_MARGIN_S` from being written over when the keep begins, and the
writer gains on the overwrite front as long as it writes faster than real
time. After each chunk it checks that the front has not reached the chunk it
just wrote (`_overtaken`); if it has, the take is cut there and says so
(`capture.error`), rather than holding audio from two moments as one.

## Witnesses for the window, not the evening

A take's capture says what went wrong while it ran: xruns, blocks the engine
could not copy, a block size that changed, columns that went silent
(take.py's `_check_capture_witnesses`). A buffer runs all evening, and an xrun
an hour ago says nothing about the minute kept. So each witness is marked
where in the history it happened, and a keep counts only the marks in its
window (`window_capture`):

- **Silent blocks** are marked by the callback itself, at the block's frame,
  per kept column (as `recorder.SilenceWatch` watches a take's).
- **The engine's counters** (xruns, quantum changes, off-quantum blocks,
  skipped blocks and frames, push errors, errors) are read every `POLL_S`
  (`poll`), and a change is marked at the history's end as it was then: within
  `POLL_S` after the event, never before it. A change marked just after a
  window's start is counted in that window, so the error is to say too much.

A mark older than the history is dropped with the frames it described.

## What has and has not been run

Run here, with a stand-in engine pushing blocks: the history, the window, the
marks, the oldest-first write and its overwrite check, the shared engine.
**Not run on the rig**: a buffer under `pw-jack` against a live PipeWire,
whether a second client's callback costs xruns at quantum 128 over an
evening, the free memory it leaves, and how long a keep takes to write while
playing. Those are the owner's checks.
"""

from __future__ import annotations

import threading
import time
from collections import deque
from pathlib import Path
from typing import Any, Callable, Sequence

from ._numpy import require_numpy
from .capture import MAX_BLOCK, CaptureError
from .recorder import column_labels
from .take import PROCESSED, Stem

# The JACK client a buffer captures through, apart from a take's own
# (`capture.CLIENT_NAME`), so qpwgraph and pw-top tell them apart.
KEEP_CLIENT_NAME = "sushi-rig-keep"

# How much more than `keep_seconds` the history holds: a keep's oldest frame
# is this far from being written over when the keep begins, which is how far
# the writer may lag real time before the take is cut. Chosen, not measured:
# 120 s of eight columns took 0.3 s to write and sync on a development
# machine, not the rig.
KEEP_MARGIN_S = 5.0

# How often the engine's counters are read for the marks. An event is marked
# up to this long after it happened.
POLL_S = 0.1

# How long a running buffer may go without a frame before it counts as
# stalled (`KeepBuffer.stalled`): its client shut down by the server, or no
# longer called. A running graph calls it every quantum, a few ms.
STALL_S = 2.0

# How much a keep writes at a time, and so how often it checks the overwrite
# front.
CHUNK_S = 0.5

# Silence marks kept, oldest written over first. A column marks at most one
# block in two, so this is minutes of a chattering gate on every column; a
# window whose marks were written over says so (`silent_blocks_incomplete`).
MAX_SILENT_MARKS = 65536

# The engine's counters a window counts (`capture.BlockPump.account`).
COUNTERS = ("xruns", "quantum_changes", "off_quantum_blocks", "skipped_blocks", "skipped_frames",
            "push_errors", "errors")


def kept_columns(stems: Sequence[tuple[Stem, int]], mode: str) -> tuple[list[tuple[Stem, int]], int, int]:
    """`(stems, first, end)`: the stems a buffer of `mode` keeps, and the
    columns of a take's block they are, `[first, end)`. `stems` keeps all;
    `mix` the master, which `transport.rig_stems` lays out last. Raises
    `CaptureError` for a plan with no master to keep."""
    from .rigfile import MASTER

    stems = list(stems)
    if mode == "stems":
        return stems, 0, sum(n for _, n in stems)
    if mode != "mix":
        raise ValueError(f"keep is mix or stems, not {mode!r}")
    if not stems or stems[-1][0].channel != MASTER or stems[-1][0].tap != PROCESSED:
        raise CaptureError(["the take's plan has no master stem last, so there is no mix to keep"])
    total = sum(n for _, n in stems)
    return [stems[-1]], total - stems[-1][1], total


class KeepBuffer:
    """The last `seconds` of a plan's kept columns, held while it is armed.

    `engine` captures (`capture.CaptureEngine`, made with `KEEP_CLIENT_NAME`;
    a test stands one in that pushes when told). Its `counters()` is the
    running account, read for the marks; an engine without one has no
    counters to mark, and a keep then says nothing of them.

    `start` opens the engine on every stem of `plan`; `stop` closes it. One
    writer of the history, the callback (`_push`), and readers that only read
    `_end` and the slots behind it.
    """

    def __init__(self, plan: Any, mode: str, seconds: int, engine: Any, *,
                 margin_s: float = KEEP_MARGIN_S, poll_s: float | None = POLL_S,
                 max_silent_marks: int = MAX_SILENT_MARKS, in_flight: int = MAX_BLOCK,
                 stall_s: float = STALL_S, clock: Callable[[], float] = time.monotonic):
        np = require_numpy()
        self.plan = plan
        self.mode = mode
        self.seconds = int(seconds)
        self.engine = engine
        self.stems, self._first, self._last_column = kept_columns(plan.stems, mode)
        self.rate = int(plan.sample_rate)
        self.width = self._last_column - self._first
        self._columns = sum(n for _, n in plan.stems)
        self.length = self.seconds * self.rate  # the most a keep holds, in frames
        self.capacity = self.length + int(round(margin_s * self.rate))
        # The most the callback may be writing past `_end` at any instant:
        # one block, which the engine never makes longer than `MAX_BLOCK`.
        self._in_flight = in_flight
        # Zeros from calloc: the pages are the operating system's until the
        # callback writes them, so memory rises as the history fills.
        self._history = np.zeros((self.capacity, self.width), dtype=np.float32)
        self._end = 0  # frames ever written; moved after the frames it covers
        self.labels = column_labels([(Path(stem.filename), n) for stem, n in self.stems])
        # The silence watch, allocated up front as `recorder.SilenceWatch`'s.
        self._live = np.zeros(self.width, dtype=bool)
        self._previous = np.zeros(self.width, dtype=bool)
        self._hit = np.zeros(self.width, dtype=bool)
        self._silent_at = np.zeros(max_silent_marks, dtype=np.int64)
        self._silent_column = np.zeros(max_silent_marks, dtype=np.int32)
        self._silent = 0  # marks ever made
        # The engine's counters, marked (`poll`): (end, {counter: rise}, error).
        self._marks: deque = deque()
        self._marks_lock = threading.Lock()
        self._poll_lock = threading.Lock()
        self._counted: dict[str, Any] | None = None
        self._poll_s = poll_s
        self._stopping = threading.Event()
        self._thread: threading.Thread | None = None
        # A take reading this buffer's engine (`SharedEngine`): what the
        # callback hands each whole block to after the history, and whether
        # it is in the middle of doing so.
        self._tee: Callable[[Any], Any] | None = None
        self._busy = False
        # What the take's own push raised, since it attached: its errors,
        # not the buffer's, so kept apart from the engine's counters, which
        # a keep's window reads (#361's review).
        self.tee_errors = 0
        self.tee_error = ""
        self.started = False
        # When `_end` last moved, as `poll` saw it (`stalled`).
        self._clock = clock
        self._stall_s = stall_s
        self._advanced_end = 0
        self._advanced_at = clock()

    # ----------------------------------------------------------------- life

    def start(self) -> None:
        """Open the engine on every stem of the plan; `CaptureError` (or the
        engine's own error) when it cannot, with nothing left running."""
        self.engine.start(self.plan.stems, self._push)
        self.started = True
        self._advanced_end, self._advanced_at = self._end, self._clock()
        self._counted = self.counters()
        if self._poll_s:
            self._thread = threading.Thread(target=self._watch, name="keep-marks", daemon=True)
            self._thread.start()

    def stop(self) -> None:
        """Close the engine and stop marking. Safe twice."""
        self._stopping.set()
        if self._thread is not None:
            self._thread.join()
            self._thread = None
        if self.started:
            self.started = False
            try:
                self.engine.stop()
            except Exception:  # noqa: BLE001 -- the buffer is gone either way
                pass

    def _watch(self) -> None:
        while not self._stopping.wait(self._poll_s):
            try:
                self.poll()
            except Exception:  # noqa: BLE001 -- the next poll tries again
                pass

    # ------------------------------------------------------- the callback

    def _push(self, block) -> int:
        """What the engine calls each cycle: the kept columns into the
        history, the silence watch, then the whole block to a take reading
        this engine, if one is. Allocates nothing but the views it slices."""
        np = require_numpy()
        if block.ndim != 2 or block.shape[1] != self._columns:
            raise ValueError(f"a block shaped {block.shape} pushed into a buffer of {self._columns} columns")
        frames = len(block)
        if frames:
            kept = block[:, self._first:self._last_column]
            start = self._end % self.capacity
            first = min(frames, self.capacity - start)
            self._history[start:start + first] = kept[:first]
            if frames > first:
                self._history[:frames - first] = kept[first:]
            np.any(kept, axis=0, out=self._live)
            np.greater(self._previous, self._live, out=self._hit)
            if self._hit.any():
                for column in np.flatnonzero(self._hit):
                    slot = self._silent % len(self._silent_at)
                    self._silent_at[slot] = self._end
                    self._silent_column[slot] = column
                    self._silent += 1
            np.copyto(self._previous, self._live)
            self._end += frames  # published last
        self._busy = True  # before the tee is read: see `detach`
        try:
            tee = self._tee
            if tee is not None:
                try:
                    return tee(block)
                except Exception as exc:  # noqa: BLE001 -- the take's, counted for it (`SharedEngine.stop`)
                    self.tee_errors += 1
                    if not self.tee_error:
                        self.tee_error = f"{type(exc).__name__}: {exc}"
        finally:
            self._busy = False
        return frames

    def attach(self, push: Callable[[Any], Any]) -> None:
        if self._tee is not None:
            raise CaptureError(["a take is already reading the keep buffer's capture"])
        self.tee_errors, self.tee_error = 0, ""
        self._tee = push

    def detach(self, wait_s: float = 0.05) -> None:
        """Stop handing blocks to the take. The tee is cleared before the
        busy flag is read, and the callback sets the flag before it reads the
        tee, so once this returns no call into the take is under way or to
        come (up to `wait_s` for one already in it)."""
        self._tee = None
        deadline = time.monotonic() + wait_s
        while self._busy and time.monotonic() < deadline:
            time.sleep(0.001)

    # ------------------------------------------------------------- reading

    @property
    def end(self) -> int:
        return self._end

    def held(self) -> int:
        """Frames a keep now would hold."""
        return min(self._end, self.length)

    def counters(self) -> dict[str, Any] | None:
        read = getattr(self.engine, "counters", None)
        counted = read() if read is not None else None
        return counted if isinstance(counted, dict) else None

    def poll(self) -> None:
        """Mark any rise in the engine's counters at the history's end now,
        and drop marks the history no longer holds."""
        with self._poll_lock:
            now = self.counters()
            end = self._end
            if end != self._advanced_end:
                self._advanced_end, self._advanced_at = end, self._clock()
            if now is None:
                return
            before = self._counted or {}
            rises = {name: int(now.get(name) or 0) - int(before.get(name) or 0) for name in COUNTERS}
            rises = {name: rise for name, rise in rises.items() if rise > 0}
            with self._marks_lock:
                if rises:
                    self._marks.append((end, rises, str(now.get("error") or "")))
                while self._marks and self._marks[0][0] < end - self.capacity:
                    self._marks.popleft()
            self._counted = now

    def window(self) -> tuple[int, int]:
        """`(start, end)` in frames of what a keep now holds, after marking
        the counters as they are now."""
        self.poll()
        end = self._end
        return end - min(end, self.length), end

    def stalled(self) -> str | None:
        """Why the running capture has stopped feeding the history, or
        None while it feeds it: the server shut its client down (the
        engine's `shut_down`, where it has one), or no frame has come for
        `stall_s` (#361's review: a keep saved audio from before its client
        died, and said nothing). A buffer not started is not stalled."""
        if not self.started:
            return None
        gone = getattr(self.engine, "shut_down", None)
        said = gone() if gone is not None else ""
        if said:
            return said
        self.poll()
        quiet = self._clock() - self._advanced_at
        if quiet > self._stall_s:
            return f"nothing has reached it for {quiet:.1f} s"
        return None

    def links_held(self) -> str | None:
        """The buffer's own links checked against the graph (#361's
        re-review: after an interface replug its columns recorded zeros, and
        a keep of them passed `take check` once the silence's mark left the
        window): cheaply (`links_missing`), and made again (`relink`) only
        when one is gone. None while every link is held or was made again;
        why not otherwise, the capture left running. The look itself can
        fail as the graph changes under it (a port gone between listing a
        link and naming it: JACK's "not available"), and that is a why too,
        never an arm that fails. An engine without the two (a stand-in) is
        not checked."""
        missing = getattr(self.engine, "links_missing", None)
        relink = getattr(self.engine, "relink", None)
        if not self.started or missing is None or relink is None:
            return None
        try:
            if not missing():
                return None
            relink(self.plan.stems)
        except Exception as exc:  # noqa: BLE001 -- said by the arm, which goes on
            return " ".join(str(exc).split()) or type(exc).__name__
        return None

    def status(self) -> dict[str, Any]:
        held = self.held()
        stalled = self.stalled()
        answer = {"state": "stalled" if stalled else "ready" if held >= self.length else "filling",
                  "mode": self.mode, "length_s": self.seconds, "held_s": round(held / self.rate, 1),
                  "stems": [stem.filename for stem, _ in self.stems]}
        if stalled:
            answer["reason"] = (f"the keep buffer stopped capturing: {stalled}; it is started again by the "
                                "next arm once no take reads it")
        return answer

    # ------------------------------------------------------------- writing

    def _overtaken(self, frame: int) -> bool:
        """Whether `frame`'s slot may have been written over: the callback
        has published up to `_end` and may be writing one block past it."""
        return self._end + self._in_flight > frame + self.capacity

    def save(self, paths: dict[str, Path], start: int, end: int) -> tuple[int, str]:
        """Write frames `[start, end)` into the kept stems at `paths` (stem
        file name -> path, as `take.start_take` returns), oldest first,
        `CHUNK_S` at a time, from the live history. `(frames written, error)`,
        the error "" when every frame was written. Every stem ends the same
        length, cut back to the shortest if a write failed part way."""
        from .signals import WavWriter

        chunk = max(1, int(self.rate * CHUNK_S))
        writers: list[WavWriter] = []
        error = ""
        try:
            for stem, channels in self.stems:
                writers.append(WavWriter(paths[stem.filename], channels, self.rate))
            at = start
            while at < end:
                if self._overtaken(at):
                    error = self._overtaken_said(at - start, end - start)
                    break
                upto = min(end, at + chunk)
                begin = at % self.capacity
                finish = begin + (upto - at)
                views = ([self._history[begin:finish]] if finish <= self.capacity else
                         [self._history[begin:], self._history[:finish - self.capacity]])
                for view in views:
                    column = 0
                    for writer in writers:
                        writer.write(view[:, column:column + writer.channels])
                        column += writer.channels
                if self._overtaken(at):
                    # Written over while it was being copied: these frames may
                    # be two moments at once, so they are not kept.
                    error = self._overtaken_said(at - start, end - start)
                    for writer in writers:
                        writer.truncate(min(writer.frames, at - start))
                    break
                at = upto
        except Exception as exc:  # noqa: BLE001 -- the take says it, as a take's writer does
            error = error or f"{type(exc).__name__}: {exc}"
        finally:
            written = min((writer.frames for writer in writers), default=0)
            for writer in writers:
                try:
                    if writer.frames > written:
                        writer.truncate(written)
                except OSError as exc:
                    error = error or f"{type(exc).__name__}: {exc}"
                try:
                    writer.close()
                except OSError as exc:
                    error = error or f"{type(exc).__name__}: {exc}"
        return written, error

    def _overtaken_said(self, done: int, wanted: int) -> str:
        return (f"the keep buffer wrote over what was being kept {done / self.rate:.1f} s of "
                f"{wanted / self.rate:.1f} s in: the write fell {KEEP_MARGIN_S:g} s behind playing, "
                "so the take holds what was written before then")

    def window_capture(self, start: int, written: int, error: str) -> dict[str, Any]:
        """The take's `capture`, as `recorder.Recording.summary` and the
        engine's account give a take's, for the window `[start, start +
        written)` alone: the silence marks and the counters' marks in it,
        nothing from before or after. Nothing is lost from the history
        itself (it never waits, so it never drops), so `lost_frames` is 0;
        frames the engine could not copy are its `skipped_frames`."""
        end = start + written
        silent: dict[str, dict[str, Any]] = {}
        incomplete = False
        total = self._silent
        size = len(self._silent_at)
        oldest = max(0, total - size)
        if total > size and int(self._silent_at[oldest % size]) > start:
            incomplete = True  # marks in the window were written over
        for index in range(oldest, total):
            at = int(self._silent_at[index % size])
            if not start <= at < end:
                continue
            label = self.labels[int(self._silent_column[index % size])]
            entry = silent.setdefault(label, {"count": 0, "first_at_seconds": round((at - start) / self.rate, 3)})
            entry["count"] += 1
        rises = dict.fromkeys(COUNTERS, 0)
        engine_error = ""
        with self._marks_lock:
            marks = list(self._marks)
        for at, rose, said in marks:
            if start < at <= end:
                for name, rise in rose.items():
                    rises[name] += rise
                if rose.get("errors") and not engine_error:
                    engine_error = said
        account = self.counters() or {}
        capture: dict[str, Any] = {
            "frames": written, "lost_frames": 0, "dropouts": [], "unrecorded_episodes": 0,
            "error": error, "silent_blocks": silent,
            "engine": {
                "client": KEEP_CLIENT_NAME,
                "quantum": int(self.plan.quantum),
                "blocks": None,  # not counted for a window
                **rises,
                "gated_cycles": 0,
                # The slowest since the buffer was armed: not kept per block.
                "slowest_callback_us": account.get("slowest_callback_us"),
                "budget_us": round(1e6 * self.plan.quantum / self.rate, 1),
                "error": engine_error,
                "sources": dict(account.get("sources") or {}),
            },
        }
        if incomplete:
            capture["silent_blocks_incomplete"] = True
        return capture


class SharedEngine:
    """A take reading a keep buffer's capture instead of opening its own
    (`transport.Engine`): the same client, the same ports, every block of
    the plan handed to the take's recorder after the history has it. Only for
    a take whose plan has the buffer's stems, rate and quantum
    (`KeepBuffer` is made for one plan, and its client linked for it).

    `stop` returns the engine's account over the take alone: the counters'
    rise since `start`, with the client's own `sources`."""

    def __init__(self, buffer: KeepBuffer):
        self.buffer = buffer
        self._from: dict[str, Any] | None = None
        self._attached = False
        self._marked = False

    @staticmethod
    def fits(buffer: KeepBuffer | None, plan: Any) -> bool:
        return (buffer is not None and buffer.started and tuple(plan.stems) == tuple(buffer.plan.stems)
                and plan.sample_rate == buffer.plan.sample_rate and plan.quantum == buffer.plan.quantum)

    def start(self, stems: Sequence[tuple[Stem, int]], push: Callable[[Any], Any]) -> None:
        """What `CaptureEngine.start` checks at every take, checked on the
        buffer's running client (`relink`, where its engine has one): each
        link read back against the plan and made again where it is gone
        (#361's review: after a replug, every take sharing the client
        recorded zeros on the columns whose links went, and `take check`
        passed). Then the take's push attached after the history's."""
        if tuple(stems) != tuple(self.buffer.plan.stems):
            raise CaptureError(["the take records other stems than the keep buffer captures"])
        engine = self.buffer.engine
        relink = getattr(engine, "relink", None)
        if relink is not None:
            relink(stems)
        mark = getattr(engine, "mark_slowest", None)
        self._marked = mark is not None
        if mark is not None:
            mark()
        self._from = self.buffer.counters() or {}
        self.buffer.attach(push)
        self._attached = True

    def stop(self) -> dict[str, Any] | None:
        """The take's account, over its own window: the engine's counters'
        rise since `start`, with what the take's own push raised (the
        buffer's `tee_errors`, which the engine does not count) as push
        errors; `error`, the first of the window's; and the slowest callback
        since `start` where the engine marks one, else since the buffer was
        armed, as the engine's `slowest_callback_us` is."""
        if not self._attached:
            return None
        self._attached = False
        self.buffer.detach()
        now = self.buffer.counters()
        if now is None:
            return None
        before = self._from or {}
        account = dict(now)
        for name in (*COUNTERS, "blocks"):
            account[name] = int(now.get(name) or 0) - int(before.get(name) or 0)
        engine_errors = account["errors"]
        tee = self.buffer.tee_errors
        account["errors"] += tee
        account["push_errors"] += tee
        if engine_errors:
            error = str(now.get("error") or "")
            if int(before.get("errors") or 0) and error:
                # The engine keeps its first message only, which is from
                # before this take: said as such, with the count that is.
                error = (f"{engine_errors} error(s) in the take; the capture's first since the keep "
                         f"buffer was armed was: {error}")
            account["error"] = error
        else:
            account["error"] = self.buffer.tee_error if tee else ""
        gone = getattr(self.buffer.engine, "shut_down", None)
        said = gone() if gone is not None else ""
        if said and not account["error"]:
            # The server shut the client down while the take read it (#361's
            # re-review): said as a take's own engine says it, not a take
            # whose columns stopped with no problem.
            account["error"] = said
        since_mark = account.pop("slowest_since_mark_us", None)
        if self._marked and since_mark is not None:
            account["slowest_callback_us"] = since_mark
        account["gated_cycles"] = 0
        account["client"] = KEEP_CLIENT_NAME
        return account
