"""The capture engine: PipeWire's ports into the recorder, block by block.

Issues #53 and #81. `recorder.py` is the half that was built first and tested
without a soundcard: a ring, a writer thread, the stems. This is the half that
needs one. It registers a JACK client (PipeWire serves JACK clients through
`pw-jack`), gives it one input port per column of a take, links each to the port
the take names, copies every block into `Recorder.push`, and stops cleanly.

## Is a Python callback the real engine? On the evidence, yes

The question that decided whether this module is the engine or a stopgap before
a native helper was whether a Python process callback keeps up. The spike
(`tool/spikes/live_rig/capture_engine.py`) answered it on the rig machine
(i7-1260P, PipeWire 1.6.2, Firefox and a desktop app open) on 31 Oct 2026, with
a counter played into the same six columns a guitar-and-vocal take has, and the
recorder writing real files. Three runs, in `capture-*.json` beside the spike:

    run                 quantum  budget    callback p50 / p99 / p99.9 / max      xruns  lost
    256, idle, 600 s    256      5333 us   271 / 607 / 862 / 1344 us            0      0
    256, 16 busy procs  256      5333 us   124 / 212 / 293 / 851 us             0      0
    128, idle, 300 s    128      2667 us   304 / 709 / 889 / 1205 us            0      0

The p99.9 is 16%, 5% and 33% of the budget, and the callback was faster under
full load than idle, not slower. So the callback is Python, and the callback
does little: copy six columns, one `push`, one silence check. A first load run
once showed a single 5774 us block, over a 5333 us budget, with no xrun; it did
not recur and its report was not kept. That is the reason this module counts
xruns and reports its slowest callback, instead of trusting the three runs.

The 256 idle run also did not come out clean, and what it found is why the
silence check exists. Its read-back counted 257 "jumps" on three of six
columns: all consecutive, from sample 9965823 (207.6 s in), each of the three
holding exactly 256 samples of zero with the counter continuing correctly on
both sides. The other three columns, written from the same pushed block, were
perfect. Nothing was late and nothing was dropped: three of six input ports had
delivered one block of zeros. xruns, lost frames and errors were all 0. It
happened in one of two otherwise identical 600 s runs. Not explained. The
hypothesis (not confirmed) is a client entering or leaving the graph.

## The silent-block check

That is a take with a 5 ms hole and every counter green, which the recorder's
accounting cannot see because by its own lights nothing went wrong. So the
recorder now watches each column (`recorder.SilenceWatch`): a block of exact
zeros on a column that carried signal in the block before is counted, per
column, and `take.yaml` names the columns. A dropped link looks exactly like
this. The engine adds what only it can see: xruns, a block size that changed
mid-take, blocks it could not copy.

## What has and has not been run

Run on the rig machine: the spike, above, whose callback this one is derived
from. Run here, in the test suite: the plan from a take's columns, the
bookkeeping (`BlockPump`, driven by stand-in ports carrying a counter), the
silence check, the checks on what JACK reports, and that the names this module
calls exist in the installed JACK-Client.

Run on the rig, 2026-11-06, and what it settled. This module was written with
no PipeWire, JACK or soundcard anywhere, and its first live run was a take that
failed: `missing_sources` refused it over the dry tap. So `load_jack`,
registering the client under `pw-jack` and `get_ports` all work on the rig, and
the port names are now known rather than assumed. **Sushi's are what was
planned** -- `sushi:audio_output_0` to `_7`, exactly as `patchbay.sushi_ports`
names them. **The interface's are not.** The machine file names the guitar's
port by its alias, `Audient iD14:capture_AUX0`, which is what qpwgraph shows
and what the saved patchbay keys links by; to a JACK client the same socket is
`Audient iD14 Multichannel:capture_AUX0`, the node's description. `transport`
resolves every port through `patchbay.jack_port_names` before planning a take
(`transport.jack_port`), so what arrives here is a name this graph has.

**A take that captures audio: run on the rig, 2026-11-06 20:38.**
`take-20261106-203817`, electric-chorus-2, five columns (a stereo channel stem,
its mono dry tap, the stereo master), 1178368 frames -- 24.6 s at 48 kHz --
and `take check` passes. The accounting is clean on both witnesses: 0 lost
frames, no dropouts, no unrecorded episodes, `silent_blocks` watched and empty;
and from the engine, 4603 blocks at quantum 256 with 0 xruns, no quantum
change, nothing off-quantum, nothing skipped, no push errors. So the activate/
connect order works, the link read-back settles under pipewire-jack (94 gated
cycles before the pump opened), and the dry tap captured from
`Audient iD14 Multichannel:capture_AUX0` -- the resolved name, the thing the
run of two hours earlier died on.

**One number to watch: the slowest callback was 10174 us against a 5333 us
budget**, 1.9x over, with no xrun and nothing lost. That is the reason this
module reports `slowest_callback_us` at all: the spike's worst over three runs
was 1344 us, and a 600 s run of it once showed a single 5774 us block the same
way. Unexplained, as that one was. Not a dropout here, but it is the margin
that would become one under load, and a second data point now exists.

Still not verified: **eight columns.** This take ran five; guitar_vocal is
eight, and the spike's evidence for the callback is six. And a stereo *dry
tap* -- whether a device's `capture_AUX2`/`_3` are consecutive as
`numbered_ports` assumes -- is untested, since this take's dry tap was mono.

## Which port a column is linked from

The first RECORD on the rig (2026-11-02) answered one of those questions and
refused the take: `no port called 'Audient iD14:capture_AUX0' (for
board-dry.wav) is in the graph`, listing `Audient iD14
Multichannel:capture_AUX0` among the ports that were. The machine file names a
port by its PipeWire alias, which is what the patchbay matches on and must keep
matching on; a JACK client sees the same port as `<node description>:<port
name>`. The two spellings differ for an ALSA device and coincide for Sushi's
ports, so only the dry taps failed. One file cannot carry both, and two readers
that each took one of them is the bug.

So the plan names each port as a JACK client sees it: `transport.jack_port`
resolves each machine-file port, by its alias, to `<node.description>:<port.name>`,
read off the live `pw-dump` (`patchbay.jack_port_names`), which is the path
the take of 2026-11-06 20:38 recorded through. That is a take's one resolver
(#217): a port the live graph does not have, or has under two nodes, or a
graph that cannot be read, refuses the take when it is planned. `start` then
looks for each named port among the ports its own JACK client lists, by JACK
name only (`match_sources`), and refuses one that is not there, with every
port's name and aliases listed. It used to match the machine file's alias
among JACK's aliases too, as a second line for a plan made with no graph to
read; that resolver could disagree with the first, and pipewire-jack's alias
lists are still unseen on the rig (`pw-jack jack_lsp -A`, the MANIFEST's rig
check), so it is gone. `doctor`'s record check lists JACK's ports the same
way (`jack_ports`, under `pw-jack`) and matches with the same function, so it
fails exactly when this would refuse at that step. The
JACK port each column was linked from is in the take's account,
`capture.engine.sources`.

One client does everything, and its process callback is live from `activate`,
so the pump is gated (`BlockPump`) until every link has been read back: the
recorder is fed nothing before then, and the first take reads the graph's
quantum on the client it captures with.

Three things to know before that run. The process has to be started under
`pw-jack`, or JACK-Client finds a libjack that talks to no server; `up` starts
the recorder that way. The recorder constructs a `CaptureEngine` for a rig of
channels, with the ports `transport.rig_stems` plans from the rig and the machine
file, and says why it has none otherwise (`transport.record_session`). And the
JACK dependency is the `[capture]` extra; importing this module never
imports it.

## JACK is imported late on purpose

`import jack` opens libjack at import time and raises `OSError` if there is
none. A machine without it, which is every CI runner, would then be unable to
import this module and test the plan, the bookkeeping or the checks, which need
no JACK at all. So `load_jack` is the only place that imports it, it is called
from `CaptureEngine.start`, and its failure is an error naming the extra and
`pw-jack` rather than a traceback.
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Sequence

from ._numpy import require_numpy
from .recorder import column_labels
from .take import Stem

# The name the client has in the graph, and so in qpwgraph and pw-top.
CLIENT_NAME = "sushi-rig-capture"

# How long to wait after the first activation for the quantum to settle. The
# spike saw it go 256 -> 1024 -> 256 when the client started; half a second was
# enough on the rig, and is chosen, not derived.
SETTLE_S = 0.5

# After connecting, how often and how long to wait for the graph to show the
# links before refusing the capture. Under pipewire-jack the client's view of
# the registry may lag a connect(); whether it does is unverified (nobody has
# run this against one), so the read-back retries rather than assuming it is
# synchronous. Half a second in all, paid only when a link is not yet visible.
# Chosen, not measured.
LINK_ATTEMPTS = 10
LINK_RETRY_S = 0.05

# The most frames one process callback may deliver. The block buffer is
# allocated to this once, so no callback allocates. Chosen, not measured: far
# above any quantum the rig has run (128 to 1024 in the spike's reports) at a
# few hundred kilobytes for six columns. A block of more than this is not
# copied, and is counted and reported, never dropped without saying so.
MAX_BLOCK = 8192

# Everything this module calls on JACK-Client, so a test can check each name
# exists in the installed version. That proves the names, not the behaviour;
# behaviour needs a server.
JACK_CLIENT_ATTRIBUTES = (
    "inports", "get_ports", "get_all_connections", "connect", "activate",
    "deactivate", "close", "blocksize", "samplerate", "name",
    "set_process_callback", "set_xrun_callback", "set_blocksize_callback",
    "set_shutdown_callback",
)
JACK_MODULE_NAMES = ("Client", "JackError", "OwnPort", "Port")
JACK_OWN_PORT_ATTRIBUTES = ("name", "get_array")
JACK_PORT_ATTRIBUTES = ("name", "aliases")


class CaptureError(RuntimeError):
    """A capture that must not start, or could not. Carries every problem
    found, for the reason `take.TakeError` does: fixed in one pass, not one
    attempt per problem with a performance waiting."""

    def __init__(self, problems: Sequence[str]):
        self.problems = list(problems)
        super().__init__("; ".join(self.problems))


class CaptureUnavailable(CaptureError):
    """JACK-Client, or the libjack it needs, is not on this machine."""


# --------------------------------------------------------------------------- #
# Decisions
# --------------------------------------------------------------------------- #

@dataclass(frozen=True)
class Column:
    """One column of a pushed block: which stem it belongs to, which channel of
    it, and the port it is linked from."""

    index: int
    stem: str  # the stem's file name
    channel: int  # within the stem, from 0
    # The port as the take names it, `<client>:<port>`: the machine file's
    # alias for a dry tap, Sushi's port for a processed stem.
    source: str
    # What every message and take.yaml call the column: `recorder.column_labels`,
    # the bare file name for a mono stem and `file[channel]` otherwise.
    label: str
    # The JACK port `source` matched in the client's own listing
    # (`match_sources`), which is what is linked from. None until matched.
    jack: str | None = None

    @property
    def port(self) -> str:
        """The name of this engine's own input port for the column. Fixed by
        the column, so a port is the same one in every take."""
        return f"in_{self.index}"

    @property
    def linked_from(self) -> str:
        """The port this column is linked from: its JACK name once matched.
        Before that (a test of the bookkeeping alone), the take's own name."""
        return self.jack if self.jack is not None else self.source


_TRAILING_NUMBER = re.compile(r"^(.*?)(\d+)$")


def numbered_ports(port: str, width: int) -> list[str] | str:
    """The ports a stem of `width` channels is captured from, or why not.

    A take names one port per stem, and a stereo stem has two. The rule is that
    its channels are the consecutive numbered ports starting at the one named:
    `sushi:audio_output_0` is `_0` and `_1`. That is how Sushi numbers a stereo
    track's outputs (`patchbay.py` links them that way) and how a multichannel
    interface numbers its `capture_AUXn`. It is a convention, not something
    JACK promises, so a client that numbers otherwise would be linked wrongly
    and silently; the one case that can be caught is a port with no number to
    count from, which is refused here rather than guessed at. Digits keep their
    width (`_01` is followed by `_02`).

    Returns a string, the reason, when it cannot say, so the caller can gather
    every reason; a list otherwise.
    """
    if width < 1:
        return f"a stem of {width} channels captures nothing"
    if width == 1:
        return [port]
    match = _TRAILING_NUMBER.match(port)
    if match is None:
        return (
            f"{port!r} ends in no number, so the other {width - 1} channel(s) of "
            f"a {width}-channel stem cannot be told from it; name a port that "
            f"ends in one, like audio_output_0"
        )
    prefix, digits = match.groups()
    start = int(digits)
    return [f"{prefix}{start + k:0{len(digits)}d}" for k in range(width)]


def plan_columns(stems: Sequence[tuple[Stem, int]]) -> list[Column]:
    """The columns of a take's blocks, in order, with the port each is linked from.

    `stems` is `TakePlan.stems`: each stem with its channel count, in the order
    the recorder lays them out. Refuses, with every reason, a plan that would
    link two columns from one port: the take module refuses two stems from one
    port, but a stereo stem's second channel can land on another stem's port,
    and two columns from one port are one signal under two names.
    """
    problems: list[str] = []
    columns: list[Column] = []
    for stem, channels in stems:
        ports = numbered_ports(stem.port, channels)
        if isinstance(ports, str):
            problems.append(f"stem {stem.filename}: {ports}")
            continue
        labels = column_labels([(Path(stem.filename), channels)])
        for channel, source in enumerate(ports):
            columns.append(Column(len(columns), stem.filename, channel, source, labels[channel]))
    if not columns and not problems:
        problems.append("a capture needs at least one column")
    seen: dict[str, Column] = {}
    for column in columns:
        earlier = seen.setdefault(column.source, column)
        if earlier is not column:
            problems.append(
                f"{earlier.label} and {column.label} "
                f"would both be captured from {column.source}, so they are one signal "
                f"under two names"
            )
    if problems:
        raise CaptureError(problems)
    return columns


@dataclass(frozen=True)
class JackPort:
    """A port as a JACK client lists it: its name, and its aliases."""

    name: str
    aliases: tuple[str, ...] = ()

    def shown(self) -> str:
        return f"{self.name} (aliases: {', '.join(self.aliases)})" if self.aliases else f"{self.name} (no aliases)"


def match_sources(columns: Sequence[Column], ports: Sequence[JackPort]) -> tuple[list[Column], list[str]]:
    """Each column with the JACK port its source is, and every column whose
    source is no port JACK lists, said with every port listed.

    A source is matched by its JACK name alone. The plan has already named
    each port as a JACK client sees it (`transport.jack_port`, off the live
    graph), the one resolver of a take's ports (#217): this checks that the
    port it named is the one the engine's client lists, and links that. It
    used to match a machine-file alias among the ports' JACK aliases too, a
    second resolver the rig never showed working (pipewire-jack's alias list
    is still unseen, the MANIFEST's `jack_lsp -A` check), and one that could
    have found a port the plan did not. Every port is listed in a refusal,
    with its aliases, because what fixes it is reading which port is which,
    and a list cut at eight is how the rig's refusal hid it. Pure: the engine
    calls it on its client's listing at each start, `doctor` on a listing of
    its own.
    """
    from dataclasses import replace

    by_name = {p.name: p for p in ports}
    problems: list[str] = []
    matched: list[Column] = []
    for column in columns:
        found = by_name.get(column.source)
        if found is not None:
            matched.append(replace(column, jack=found.name))
            continue
        matched.append(column)
        problems.append(f"no JACK port is called {column.source!r} (for {column.label})")
    if problems:
        problems.append(
            "the output ports JACK lists are: " + "; ".join(p.shown() for p in ports)
            if ports else "JACK lists no output ports at all"
        )
    return matched, problems


def jack_ports(client) -> list[JackPort]:
    """The audio output ports `client` sees, with their aliases: what
    `match_sources` matches against, read the same way by the engine (on its
    capture client) and by `doctor` (`list_jack_ports`). The aliases are for
    a refusal to list; a port is matched by its name. An alias that cannot be
    read is treated as none."""
    found = []
    for port in client.get_ports(is_output=True, is_audio=True):
        try:
            aliases = tuple(str(a) for a in (port.aliases or ()))
        except Exception:  # noqa: BLE001 — a port without readable aliases is still a port
            aliases = ()
        found.append(JackPort(str(port.name), aliases))
    return found


def check_links(columns: Sequence[Column], actual: Sequence[Sequence[str]],
                client: str = CLIENT_NAME) -> list[str]:
    """After linking, is each input port fed by its source and nothing else?

    `actual[i]` is what column `i`'s port is connected to, read back from the
    graph. A link that did not take is a column of silence; an extra link into
    the port (a session manager's auto-connect) is summed into it, and the
    column holds a mix and says it is one signal. Both are refused.
    """
    problems = []
    for column, linked in zip(columns, actual):
        linked = list(linked)
        if linked != [column.linked_from]:
            got = ", ".join(linked) if linked else "nothing"
            problems.append(
                f"{client}:{column.port} should be fed by {column.linked_from} alone "
                f"(for {column.label}), but is fed by {got}"
            )
    if len(actual) != len(columns):
        problems.append(f"{len(columns)} columns but {len(actual)} ports read back")
    return problems


def settle_links(read: Callable[[], Sequence[Sequence[str]]], columns: Sequence[Column], *,
                 client: str = CLIENT_NAME, attempts: int = LINK_ATTEMPTS,
                 wait_s: float = LINK_RETRY_S,
                 sleep: Callable[[float], None] = time.sleep) -> list[str]:
    """`check_links` over a few reads, returning the last attempt's problems.

    A link made a moment ago may not be visible to this client yet, and
    refusing a good start for that would be the engine's fault. A link that is
    wrong stays wrong across every attempt, so the retry delays only the
    refusal, by at most `attempts * wait_s`. Nothing is waited when the first
    read is clean.
    """
    problems: list[str] = []
    for attempt in range(max(1, attempts)):
        problems = check_links(columns, read(), client)
        if not problems:
            return []
        if attempt + 1 < attempts:
            sleep(wait_s)
    return problems


def check_granted(sample_rate: int, quantum: int, granted_rate: int, granted_quantum: int) -> list[str]:
    """Is the graph running at the rate and block size the take was set up for?

    The recorder's ring is sized for the quantum, and `take.yaml` states the
    rate and quantum the plan said. If PipeWire grants something else, the
    take would be wrong about itself from its first line. The engine cannot
    change the plan once the take exists, so it refuses; the caller builds
    the plan for the quantum PipeWire is set to. PipeWire applies
    `PIPEWIRE_QUANTUM` to a node only when it starts, which is why the granted
    value is read after activation (`CaptureEngine._settle_and_read`).
    """
    problems = []
    if granted_rate != sample_rate:
        problems.append(f"the graph runs at {granted_rate} Hz, but the take was planned for {sample_rate} Hz")
    if granted_quantum != quantum:
        problems.append(
            f"the graph granted a quantum of {granted_quantum}, but the take was planned "
            f"for {quantum} (PIPEWIRE_QUANTUM reaches a client only once it starts, so "
            f"set it in the environment of this process)"
        )
    return problems


# --------------------------------------------------------------------------- #
# The audio thread's bookkeeping
# --------------------------------------------------------------------------- #

class BlockPump:
    """What happens each cycle, apart from JACK: the process callback's body.

    `ports` are anything with a `get_array()` returning that cycle's samples,
    which is what a JACK input port is; the test drives it with stand-ins that
    carry a counter, the spike's counter source moved out of product code.

    It exists as its own class so that the bookkeeping can be pinned by tests
    that never meet a soundcard, and so the callback JACK sees is one bound
    method. It follows the recorder's rule: allocate everything up front. The
    block buffer is `MAX_BLOCK` frames; a callback pushes a view of its first
    `frames` rows, so a block size that changes mid-take is still recorded,
    where the spike skipped it and left the take short with nothing saying so.

    **The gate.** The process callback is live from `activate`, but a pump made
    with `gated=True` copies and pushes nothing, and counts no xrun, block size
    change or off-size block, until `open_gate`. The engine opens it once every
    link is in place, so the first block pushed is the first with all columns
    linked (otherwise the take opens with silence, and columns linked on
    different cycles sit a quantum apart while the take declares no offset), and
    so the block size's start-up transient (seen on the rig going 256, 1024,
    256, and JACK calls the callback once on activation) is not reported as a
    change mid-take. Cycles that ran closed are counted as `gated_cycles`.

    Every cycle that ran open is accounted for. A block that cannot be copied is
    counted in frames. A push that raises is counted apart (see `__call__`).
    No exception leaves the callback: JACK removes a client whose callback
    raises, which would silently end the capture. The cycle that raised is
    counted and the next is tried as if nothing had happened, so a transient
    fault costs one block, not the take. Every exception is counted in `errors`;
    the message of the first is kept in `error`, since the later ones are
    usually the same fault and the first is the cause.
    """

    def __init__(self, ports: Sequence[Any], push: Callable[[Any], int], quantum: int,
                 *, max_frames: int = MAX_BLOCK, gated: bool = False,
                 clock: Callable[[], int] = time.perf_counter_ns):
        np = require_numpy()
        if not ports:
            raise ValueError("a pump needs at least one port")
        if quantum < 1 or max_frames < quantum:
            raise ValueError(f"quantum {quantum} must be between 1 and max_frames {max_frames}")
        self._ports = tuple(ports)
        self._push = push
        self._clock = clock
        self._block = np.zeros((max_frames, len(self._ports)), dtype=np.float32)
        self.quantum = quantum
        self.blocks = 0
        self.off_quantum_blocks = 0  # copied, but not `quantum` frames long
        self.skipped_blocks = 0
        self.skipped_frames = 0
        self.push_errors = 0  # `push` raised: the ring may or may not hold the block
        self.errors = 0  # every exception, copy or push; `error` is the first one's message
        self.gated_cycles = 0
        # The slowest since `mark_slowest` (the engine's): a take sharing a
        # keep buffer's capture is accounted its own window's, not the
        # slowest since the buffer was armed (#361's review).
        self.slowest_mark_ns = 0
        self._gated = gated
        self.xruns = 0
        self.quantum_changes = 0
        self.slowest_ns = 0
        self.error = ""

    def __call__(self, frames: int) -> None:
        """The process callback: copy this cycle's ports into one block and push it."""
        if self._gated:
            self.gated_cycles += 1
            return
        started = self._clock()
        copied = False
        try:
            if frames < 1 or frames > len(self._block):
                self.skipped_blocks += 1
                self.skipped_frames += max(frames, 0)
                return
            if frames != self.quantum:
                self.off_quantum_blocks += 1  # open cycles only: the gate returned above
            block = self._block
            for column, port in enumerate(self._ports):
                block[:frames, column] = port.get_array()
            copied = True
            self._push(block[:frames])
            self.blocks += 1
        except Exception as exc:  # noqa: BLE001 — held and reported, see the class docstring
            self.errors += 1
            self.error = self.error or f"{type(exc).__name__}: {exc}"
            if copied:
                # `Recorder.push` copies into the ring and then runs the silence
                # watch, so a raise from it can come after the ring kept the
                # block. Claiming the frames as skipped would tell the take they
                # are missing from stems that hold them, and the recorder's
                # count would disagree. They are not claimed; the error is.
                self.push_errors += 1
            else:
                self.skipped_blocks += 1
                self.skipped_frames += max(frames, 0)
        finally:
            elapsed = self._clock() - started
            if elapsed > self.slowest_ns:
                self.slowest_ns = elapsed
            if elapsed > self.slowest_mark_ns:
                self.slowest_mark_ns = elapsed

    def open_gate(self) -> None:
        """Start pushing, and start counting. See the class docstring."""
        self._gated = False

    def xrun(self, delay: float = 0.0) -> None:
        """JACK's xrun callback: a deadline was missed, so audio may be missing
        that nothing else counts. Not counted while the gate is closed."""
        if not self._gated:
            self.xruns += 1

    def blocksize(self, size: int) -> None:
        """JACK's block size callback. A change from the quantum the take was
        planned for means `take.yaml`'s quantum is no longer what it ran at. Not
        counted while the gate is closed: that is the start-up transient."""
        if not self._gated and size != self.quantum:
            self.quantum_changes += 1

    def account(self, sample_rate: int) -> dict[str, Any]:
        """What the engine saw, as `take.yaml` carries it under `capture.engine`.
        Always the same keys, so a take with no problems can be told from one
        with no engine."""
        return {
            "quantum": self.quantum,
            "blocks": self.blocks,
            "xruns": self.xruns,
            "quantum_changes": self.quantum_changes,
            "off_quantum_blocks": self.off_quantum_blocks,
            "skipped_blocks": self.skipped_blocks,
            "skipped_frames": self.skipped_frames,
            "push_errors": self.push_errors,
            "errors": self.errors,
            "gated_cycles": self.gated_cycles,
            "slowest_callback_us": round(self.slowest_ns / 1000.0, 1),
            "budget_us": round(1e6 * self.quantum / sample_rate, 1),
            "error": self.error,
        }


# --------------------------------------------------------------------------- #
# Effects
# --------------------------------------------------------------------------- #

def open_client(jack, name: str):
    """A client, or `CaptureError` saying there is no server to join."""
    try:
        return jack.Client(name, no_start_server=True)
    except jack.JackError as exc:
        raise CaptureError([
            f"no JACK or PipeWire server to connect to ({exc}); run under pw-jack"
        ]) from exc


def load_jack():
    """Import JACK-Client, or raise `CaptureUnavailable` saying how to get it.

    The only import of `jack` in the package; see the module docstring for why
    it is late. `OSError` is what a missing libjack raises, `ImportError` a
    missing package.
    """
    try:
        import jack
    except ImportError as exc:
        raise CaptureUnavailable([
            f"JACK-Client is not installed ({exc}): pip install -e \"tool[capture]\""
        ]) from exc
    except OSError as exc:
        raise CaptureUnavailable([
            f"JACK-Client could not find libjack ({exc}): install libjack-jackd2-0 "
            f"(or pipewire-jack), and run this under pw-jack"
        ]) from exc
    return jack


class CaptureEngine:
    """Reads a take's ports from the JACK graph and feeds the recorder.

    Implements `transport.Engine`. Built with the rate and quantum the take was
    planned for; `start` refuses if the graph is not running at them. One
    capture at a time; `stop` may be called twice, or after a failed `start`.

    The graph's rate and quantum are read once per engine, not once per take
    (`prepare`, or the first `start`): reading them costs a wait, on the thread
    that called `start`, which in the listener is the one OSC thread. A graph
    that changes quantum later is not noticed up front; it shows in the take's
    account as `quantum_changes` and `off_quantum_blocks` instead.

    `stop` returns the engine's account (`BlockPump.account`) for the take to
    keep, with `sources`, the JACK port each column was linked from. It
    deactivates the client, which guarantees no further callback, and only
    then reads the counters, so they are final.

    The take's ports are matched at every start against the ports the
    capture client lists, by JACK name (`match_sources`), since the graph can
    change between the plan and the start (an interface replugged, a profile
    switched).

    **Not run against a live PipeWire.** See the module docstring.
    """

    def __init__(self, sample_rate: int, quantum: int, *, client_name: str = CLIENT_NAME,
                 settle_s: float = SETTLE_S, link_retry_s: float = LINK_RETRY_S):
        if sample_rate <= 0 or quantum <= 0:
            raise ValueError(f"sample_rate and quantum must be positive, got {sample_rate} and {quantum}")
        self.sample_rate = sample_rate
        self.quantum = quantum
        self.client_name = client_name
        self.settle_s = settle_s
        self.link_retry_s = link_retry_s
        self._sources: dict[str, str] = {}
        self._granted: tuple[int, int] | None = None
        self._client = None
        self._pump: BlockPump | None = None
        self._ports: list[Any] = []
        self._shutdown = ""
        self._account: dict[str, Any] = {}

    def prepare(self) -> None:
        """Read the graph's rate and quantum now, so the first `start` does not.

        Call it where a pause is harmless, at the listener's start, not inside
        RECORD. Optional: `start` reads them itself on the client it is about
        to use if nobody has. Uses a throwaway client with a name of its own
        (`<name>-probe`), so a server slow to reap it cannot make the capture
        client's name `<name>-01`, and closed before returning.
        """
        jack = load_jack()
        client = self._open(jack, f"{self.client_name}-probe")
        try:
            client.activate()
            try:
                self._granted = self._settle_and_read(client)
            finally:
                client.deactivate()
        finally:
            try:
                client.close()
            except Exception:  # noqa: BLE001 — the answer is already in hand
                pass

    def start(self, stems: Sequence[tuple[Stem, int]], push: Callable[[Any], int]) -> None:
        """Register, activate, check, link, read the links back, open the gate.
        Any failure tears the client down and raises `CaptureError` with every
        problem it found at that step.

        One client does it all. The process callback runs from `activate`, so
        the pump is gated (see `BlockPump`) until the links have settled; that
        is what lets the first take read the quantum on the client it captures
        with, instead of opening a second one, and keeps the recorder fed
        nothing while links are made and read back.
        """
        if self._client is not None:
            raise CaptureError(["already capturing"])
        # First, before anything can fail: a start refused at the plan or at
        # JACK must not leave the last take's account for `stop` to return as
        # this one's.
        self._shutdown = ""
        self._account = {}
        self._sources = {}
        columns = plan_columns(stems)
        jack = load_jack()
        client = self._open(jack, self.client_name)
        self._client = client
        try:
            # Matched before anything is registered or linked, so a port the
            # client cannot find is one refusal naming it, not a half-linked
            # client.
            columns, problems = match_sources(columns, jack_ports(client))
            if problems:
                raise CaptureError(problems)
            self._sources = {column.label: column.linked_from for column in columns}
            ports = [client.inports.register(column.port) for column in columns]
            self._ports = ports
            pump = BlockPump(ports, push, self.quantum, gated=True)
            self._pump = pump
            client.set_process_callback(pump)
            client.set_xrun_callback(pump.xrun)
            client.set_blocksize_callback(pump.blocksize)
            client.set_shutdown_callback(self._on_shutdown)
            client.activate()
            if self._granted is None:
                self._granted = self._settle_and_read(client)
            problems = check_granted(self.sample_rate, self.quantum, *self._granted)
            if problems:
                # Read again next time: the answer may have been wrong for a
                # reason that has since been fixed (the environment, another
                # client).
                self._granted = None
                raise CaptureError(problems)
            for column, port in zip(columns, ports):
                client.connect(column.linked_from, port)
            problems = settle_links(
                lambda: [[p.name for p in client.get_all_connections(port)] for port in ports],
                columns, client=client.name, wait_s=self.link_retry_s,
            )
            if problems:
                raise CaptureError(problems)
            pump.open_gate()
        except BaseException:
            self._teardown()
            raise

    def stop(self) -> dict[str, Any] | None:
        """Stop calling `push`, and return the account of what was seen.

        None when there is no account to give: nothing was started, or the
        start failed before the pump existed. That is the protocol's "nothing
        to add", and keeps an empty `engine: {}` out of take.yaml. Safe to call
        twice: the second returns the same account. Raises nothing for a server
        that has already gone; that is in the account.
        """
        self._teardown()
        return dict(self._account) or None

    def counters(self) -> dict[str, Any] | None:
        """The account so far, read while the capture runs: what a keep
        buffer marks its history with (keep.py), and a take sharing its
        client is accounted from. Each number one read of a counter the
        callback moves, so it may be a block behind. While it runs, with
        `slowest_since_mark_us`, the slowest callback since `mark_slowest`,
        which no take.yaml carries. The last account once stopped; None
        before any start."""
        pump = self._pump
        if pump is None:
            return dict(self._account) or None
        account = pump.account(self.sample_rate)
        account["sources"] = dict(self._sources)
        account["slowest_since_mark_us"] = round(pump.slowest_mark_ns / 1000.0, 1)
        if self._shutdown and not account["error"]:
            account["error"] = self._shutdown
        return account

    def mark_slowest(self) -> None:
        """Start `slowest_since_mark_us` again, for a take sharing this
        capture: its own window's slowest callback."""
        pump = self._pump
        if pump is not None:
            pump.slowest_mark_ns = 0

    def shut_down(self) -> str:
        """Why the server shut this client down, or "" while it has not:
        a capture that will never be called again (keep.py's `stalled`)."""
        return self._shutdown

    def links_missing(self) -> list[str]:
        """The sources whose link to this running capture is gone, by the
        port each was linked to at the start (or the last `relink`), or []
        while each is in place or the capture is not running: one read of
        each port's links, and nothing matched or made, so it is cheap
        enough for the keep buffer's arm every 2 s (#361's re-review: a
        replug left the buffer's own columns at zeros)."""
        client, ports = self._client, list(self._ports)
        if client is None or self._shutdown or len(ports) != len(self._sources):
            return []
        return [source for source, port in zip(self._sources.values(), ports)
                if source not in [p.name for p in client.get_all_connections(port)]]

    def relink(self, stems: Sequence[tuple[Stem, int]]) -> None:
        """For a take that reads this running capture rather than opening
        its own (keep.py's `SharedEngine`): what `start` checks at every
        take, checked again against the graph as it is now, since it can
        have changed since this capture began (an interface replugged takes
        its links with it, and the columns record zeros). Each source matched
        by name (`match_sources`), the rate and quantum the client runs at
        (`check_granted`), each column's link made again where it is gone,
        and every link read back (`settle_links`). `CaptureError` with every
        problem when one cannot be, the capture left running as it is.
        Nothing is made, nor waited for, when every link is in place."""
        client, pump, ports = self._client, self._pump, list(self._ports)
        if client is None or pump is None:
            raise CaptureError(["the capture is not running"])
        if self._shutdown:
            raise CaptureError([self._shutdown])
        columns, problems = match_sources(plan_columns(stems), jack_ports(client))
        if problems:
            raise CaptureError(problems)
        if len(columns) != len(ports):
            raise CaptureError([f"the take records {len(columns)} columns and the capture has {len(ports)} ports"])
        problems = check_granted(self.sample_rate, self.quantum, client.samplerate, client.blocksize)
        if problems:
            raise CaptureError(problems)
        for column, port in zip(columns, ports):
            if column.linked_from in [p.name for p in client.get_all_connections(port)]:
                continue
            try:
                client.connect(column.linked_from, port)
            except Exception as exc:  # noqa: BLE001 -- said as a capture's problem, with JACK's words
                raise CaptureError([f"{column.linked_from} could not be linked to {client.name}:{column.port} "
                                    f"(for {column.label}) again: {exc}"]) from exc
        problems = settle_links(
            lambda: [[p.name for p in client.get_all_connections(port)] for port in ports],
            columns, client=client.name, wait_s=self.link_retry_s,
        )
        if problems:
            raise CaptureError(problems)
        self._sources = {column.label: column.linked_from for column in columns}

    def _open(self, jack, name: str):
        return open_client(jack, name)

    def _settle_and_read(self, client) -> tuple[int, int]:
        """The rate and block size the graph runs at, read the only way they
        can be: after the client is active. `client.blocksize` before
        activation is the server's default (1024 on the rig), and
        PIPEWIRE_QUANTUM reaches a node only once it starts. Read early, the
        spike sized its buffers for 1024 on a run at 256, skipped every real
        block, and recorded 20 s of silence with every counter at zero. The wait
        is the settling: the block size was seen to go 256, 1024, 256 as the
        client started, and there is no event to wait on that says it is done."""
        time.sleep(self.settle_s)
        return client.samplerate, client.blocksize

    def _on_shutdown(self, status, reason) -> None:
        # JACK calls this from its own thread when the server goes away.
        self._shutdown = f"the JACK/PipeWire server shut the client down: {reason}"

    def _teardown(self) -> None:
        client, pump = self._client, self._pump
        self._client = self._pump = None
        self._ports = []
        if client is not None:
            for close in (client.deactivate, client.close):
                try:
                    close()
                except Exception:  # noqa: BLE001 — a dead server must not stop the account
                    pass
        if pump is not None:
            self._account = pump.account(self.sample_rate)
            self._account["sources"] = dict(self._sources)
            if self._shutdown and not self._account["error"]:
                self._account["error"] = self._shutdown


# --------------------------------------------------------------------------- #
# JACK's ports, for a process that is not under pw-jack (doctor)
# --------------------------------------------------------------------------- #

# How long `list_jack_ports` waits for its child. Opening a client and listing
# is well under a second; the bound is for a server that never answers.
LIST_TIMEOUT_S = 10.0


class JackUnreachable(CaptureError):
    """JACK's ports could not be listed here: no `pw-jack`, no JACK-Client,
    no server, or a child that did not answer."""


def list_jack_ports(timeout: float = LIST_TIMEOUT_S) -> list[JackPort]:
    """The audio output ports a JACK client under `pw-jack` sees, with their
    aliases, or `JackUnreachable` saying why not.

    For `doctor`, which runs in the CLI or the agent, neither under `pw-jack`:
    a libjack loaded there talks to no PipeWire, so the listing runs in a child
    started the way `up` starts the recorder (`pw-jack <python> -m
    sushi_rig.capture`), which lists with `jack_ports`, as the engine does."""
    import json
    import shutil
    import subprocess
    import sys

    pw_jack = shutil.which("pw-jack")
    if pw_jack is None:
        raise JackUnreachable(["pw-jack is not installed, so no JACK client can be opened here"])
    try:
        done = subprocess.run([pw_jack, sys.executable, "-m", "sushi_rig.capture"],
                              capture_output=True, text=True, timeout=timeout, check=False)
    except subprocess.TimeoutExpired as exc:
        raise JackUnreachable([f"a JACK client under pw-jack did not answer within {timeout:g}s"]) from exc
    except OSError as exc:
        raise JackUnreachable([f"pw-jack could not be run: {exc}"]) from exc
    if done.returncode != 0:
        raise JackUnreachable([done.stderr.strip() or f"the JACK listing exited {done.returncode}"])
    try:
        listed = json.loads(done.stdout)
        return [JackPort(str(p["name"]), tuple(str(a) for a in p.get("aliases") or ())) for p in listed]
    except (ValueError, TypeError, KeyError) as exc:
        raise JackUnreachable([f"the JACK listing was not understood: {exc}"]) from exc


def _print_ports() -> int:
    """`python -m sushi_rig.capture`, under pw-jack: JACK's audio output ports
    and their aliases as JSON on stdout, for `list_jack_ports`; why not on
    stderr, exit 1."""
    import json
    import sys

    try:
        jack = load_jack()
        client = open_client(jack, f"{CLIENT_NAME}-list")
    except CaptureError as exc:
        print("; ".join(exc.problems), file=sys.stderr)
        return 1
    try:
        ports = jack_ports(client)
    finally:
        try:
            client.close()
        except Exception:  # noqa: BLE001 — the listing is already in hand
            pass
    print(json.dumps([{"name": p.name, "aliases": list(p.aliases)} for p in ports]))
    return 0


if __name__ == "__main__":
    raise SystemExit(_print_ports())
