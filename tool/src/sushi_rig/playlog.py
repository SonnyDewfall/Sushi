"""The play log: what the rig did while it was played, kept on disk.

The owner asked for latency measurements and more detailed telemetry "the next
time I play", on a laptop nobody else can reach. So the agent records by itself
while a rig is up, and leaves a file the owner can send back
(`sushi-rig playlog --bundle`).

**Where.** `$XDG_STATE_HOME/sushi-rig/playlogs/` (`~/.local/state/...` without
it), one JSON-lines file per local day, `YYYY-MM-DD.jsonl`. Not the runtime dir
or the log dir: both are tmpfs and go at logout. Thirty days are kept, and the
files are held under `MAX_BYTES` together, the oldest going first.

**What.** Each line is one JSON object with a `type`:

- `meta`: once at the top of each file and at each rig start. Versions (Python,
  elkpy, Sushi, PipeWire, the kernel), the machine file's name and a hash of it
  (never its contents), the checkout's commit, the log's settings. No user or
  host names, no paths under the home folder.
- `sample`: every `SAMPLE_INTERVAL` seconds while a rig is up. The rig, the
  setlist's song, quantum and rate, DSP load and xruns since the last sample
  (from the pw-top run the pages share, never a second one), Sushi's own
  timings when someone has turned them on, CPU and memory of the rig's
  processes, PipeWire and the agent, the CPU's governor, frequencies,
  temperatures and power, the pages connected and the HTTP requests since the
  last sample, MIDI heard, whether a take records, and the sample's own cost.
- `latency`: at each rig start and whenever the graph changes. The latency
  chain as PipeWire and the plugins report it, and the round trip that
  predicts. **Reported, not measured**: the interface's converters and USB are
  in no report, and only a loopback cable measures them.
- `event`: starts, stops, switches and restarts with their phases, a child's
  exit, a problem the page's Broken band would show raised or cleared, an xrun
  burst, a take started or stopped, the agent starting and stopping.

**What it costs.** No process is left running and no client joins the audio
graph: the samples are reads of `/proc` and `/sys`, the shared `pw-top` run the
page's LOAD tile already makes, and, at a start or a graph change only, one
`pw-dump` and one read of Sushi's plugins. Nothing touches the audio thread.
Everything that blocks runs in a worker thread; a line is a small append. Each
sample carries what it cost (`cost`).

**What it must never do** is touch the rig. A disk that is full or read-only, a
`/sys` that cannot be read, a bug here: each is said once on stderr, the log
backs off (`BACKOFF_FIRST`, doubling to `BACKOFF_MAX`), and the agent and the
rig go on as if there were no log. The hooks the agent calls never raise.

**Sushi's own timings** (`--timing-statistics`, or `SetTimingsEnabled` over
gRPC, which works at run time) are off on the rig and this does not turn them
on: they time every processor on the audio thread, and in a container that
cost Sushi measurably more DSP time (docs/reference/agent.md, "The play log").
The log reads whether they are on at each rig start and records them only if
someone has turned them on.
"""

from __future__ import annotations

import asyncio
import collections
import hashlib
import io
import json
import os
import platform
import re
import resource
import sys
import tarfile
import threading
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Sequence

# --------------------------------------------------------------------------- #
# Settings
# --------------------------------------------------------------------------- #

SAMPLE_INTERVAL = 10.0
KEEP_DAYS = 30
MAX_BYTES = 50 * 1024 * 1024
# More xruns than this in one sample is a burst, and an event of its own.
XRUN_BURST = 3
# A failure to write, or to sample, is said once; then nothing is tried for
# this long, doubling each time it fails again, up to BACKOFF_MAX.
BACKOFF_FIRST = 60.0
BACKOFF_MAX = 900.0
# Lines waiting to be written; past this the oldest are dropped (and counted).
QUEUE_MAX = 2000
# Durations kept per route per sample, for its p50 and p95; past this a
# request is counted and not timed.
HTTP_KEPT = 4000
# How often the process tree under the rig's children is looked at again.
PROC_RESCAN = 300.0
# Two lines further apart than this are two sessions (`sessions`).
SESSION_GAP = 15 * 60.0
# How long a read of Sushi (and pw-dump, the machine file) may take before
# the log stops waiting for it.
SUSHI_DEADLINE = 3.0
LATENCY_DEADLINE = 20.0

ENV_OFF = "SUSHI_RIG_PLAY_LOG"            # "0", "off", "no" or "false": no play log
ENV_INTERVAL = "SUSHI_RIG_PLAY_LOG_INTERVAL"  # seconds between samples
ENV_DIR = "SUSHI_RIG_PLAY_LOG_DIR"        # where the day files go, instead of the state dir

FORMAT = 1
LABEL = "reported, not measured"
FILE_NAME = re.compile(r"^(\d{4}-\d{2}-\d{2})\.jsonl$")


def settings(env: Mapping[str, str], off: bool = False, interval: float | None = None) -> dict[str, Any]:
    """`{"enabled", "interval", "why"}` from the agent's `--no-play-log` (`off`),
    `--play-log-interval` (`interval`) and the environment. Pure. The flag
    wins over the environment; an interval that is not a positive number is
    the default, said in `why`."""
    why = None
    if off:
        return {"enabled": False, "interval": SAMPLE_INTERVAL, "why": "--no-play-log"}
    said = (env.get(ENV_OFF) or "").strip().lower()
    if said in ("0", "off", "no", "false"):
        return {"enabled": False, "interval": SAMPLE_INTERVAL, "why": f"{ENV_OFF}={env.get(ENV_OFF)}"}
    if interval is None and env.get(ENV_INTERVAL):
        try:
            interval = float(env[ENV_INTERVAL])
        except ValueError:
            why = f"{ENV_INTERVAL}={env[ENV_INTERVAL]!r} is not a number of seconds"
            interval = None
    if interval is not None and not (interval >= 1.0):
        why = f"an interval of {interval!r} s is below 1 s"
        interval = None
    return {"enabled": True, "interval": interval or SAMPLE_INTERVAL, "why": why}


def default_dir(env: Mapping[str, str] | None = None) -> Path:
    env = os.environ if env is None else env
    if env.get(ENV_DIR):
        return Path(env[ENV_DIR])
    from .paths import playlog_dir

    return playlog_dir()


def _now_iso(wall: Callable[[], datetime] | None = None) -> str:
    moment = wall() if wall else datetime.now(timezone.utc)
    return moment.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def dumps(line: dict[str, Any]) -> str:
    """One line, compact. Never raises: a value JSON cannot hold is its repr."""
    return json.dumps(line, separators=(",", ":"), ensure_ascii=False, default=repr)


# --------------------------------------------------------------------------- #
# /proc
# --------------------------------------------------------------------------- #

def parse_proc_stat(text: str) -> dict[str, Any] | None:
    """`/proc/<pid>/stat`'s fields this log uses, or None for text that is not
    one. The name (field 2) may hold spaces and parentheses, so the fields are
    counted from after its last `)`. Pure."""
    end = text.rfind(")")
    start = text.find("(")
    if end < 0 or start < 0:
        return None
    rest = text[end + 2:].split()
    # rest[0] is field 3 (state); field n is rest[n - 3].
    try:
        return {
            "comm": text[start + 1:end],
            "state": rest[0],
            "ppid": int(rest[1]),
            "ticks": int(rest[11]) + int(rest[12]),  # utime + stime
            "threads": int(rest[17]),
            "start": int(rest[19]),
            "rss_pages": int(rest[21]),
        }
    except (IndexError, ValueError):
        return None


def cpu_percent(before_ticks: int, after_ticks: int, seconds: float, ticks_per_second: int) -> float | None:
    """CPU time used between two readings as a percentage of one CPU (over 100
    for a process busy on several). None for no time between them. Pure."""
    if seconds <= 0 or after_ticks < before_ticks:
        return None
    return round(100.0 * (after_ticks - before_ticks) / ticks_per_second / seconds, 2)


class ProcReader:
    """CPU% and RSS of named processes, from `/proc/<pid>/stat`. Keeps the last
    reading of each pid, so a CPU% is over the time since the last sample.
    PipeWire is found by name (`comm` "pipewire") with one look over /proc,
    kept until that pid goes. A child's own children are counted with it,
    looked for again every `PROC_RESCAN` seconds and whenever the children
    change, not every sample."""

    def __init__(self, root: Path = Path("/proc"), clock: Callable[[], float] = time.monotonic) -> None:
        self.root = Path(root)
        self.clock = clock
        try:
            self.hz = os.sysconf("SC_CLK_TCK")
        except (ValueError, OSError, AttributeError):
            self.hz = 100
        try:
            self.page = os.sysconf("SC_PAGE_SIZE")
        except (ValueError, OSError, AttributeError):
            self.page = 4096
        self._last: dict[int, tuple[int, int, float]] = {}  # pid -> (start, ticks, clock)
        self._pipewire: int | None = None
        self._tree: dict[int, list[int]] = {}
        self._tree_at: float | None = None
        self._tree_of: frozenset = frozenset()

    def _stat(self, pid: int) -> dict[str, Any] | None:
        try:
            return parse_proc_stat((self.root / str(pid) / "stat").read_text())
        except (OSError, UnicodeDecodeError):
            return None

    def _scan(self) -> list[tuple[int, dict[str, Any]]]:
        found = []
        try:
            entries = os.listdir(self.root)
        except OSError:
            return found
        for entry in entries:
            if entry.isdigit():
                stat = self._stat(int(entry))
                if stat is not None:
                    found.append((int(entry), stat))
        return found

    def _refresh(self, pids: Iterable[int], force: bool) -> None:
        wanted = frozenset(pids)
        now = self.clock()
        if not force and self._tree_at is not None and wanted == self._tree_of and now - self._tree_at < PROC_RESCAN:
            return
        scanned = self._scan()
        parents: dict[int, list[int]] = {}
        for pid, stat in scanned:
            parents.setdefault(stat["ppid"], []).append(pid)
            if stat["comm"] == "pipewire" and self._pipewire is None:
                self._pipewire = pid
        tree = {}
        for pid in wanted:
            found, todo = [], [pid]
            while todo:
                for kid in parents.get(todo.pop(), []):
                    if kid not in found:
                        found.append(kid)
                        todo.append(kid)
            tree[pid] = found
        self._tree, self._tree_at, self._tree_of = tree, now, wanted

    def read(self, named: Mapping[str, int]) -> dict[str, dict[str, Any]]:
        """`{name: {"pid", "cpu", "rss_mb", "threads"}}` for each named pid
        that can be read, plus `pipewire`. `cpu` is None on a pid's first
        reading."""
        named = {k: v for k, v in named.items() if isinstance(v, int) and v > 0}
        pipewire_gone = self._pipewire is not None and self._stat(self._pipewire) is None
        if pipewire_gone:
            self._pipewire = None
        self._refresh(named.values(), force=self._pipewire is None)
        if self._pipewire is not None:
            named = {**named, "pipewire": self._pipewire}
        out: dict[str, dict[str, Any]] = {}
        now = self.clock()
        seen: dict[int, tuple[int, int, float]] = {}
        for name, pid in named.items():
            stat = self._stat(pid)
            if stat is None:
                continue
            ticks, rss, threads = stat["ticks"], stat["rss_pages"], stat["threads"]
            for kid in self._tree.get(pid, []):
                kid_stat = self._stat(kid)
                if kid_stat is not None:
                    ticks += kid_stat["ticks"]
                    rss += kid_stat["rss_pages"]
                    threads += kid_stat["threads"]
            before = self._last.get(pid)
            cpu = None
            if before is not None and before[0] == stat["start"]:
                cpu = cpu_percent(before[1], ticks, now - before[2], self.hz)
            seen[pid] = (stat["start"], ticks, now)
            out[name] = {"pid": pid, "cpu": cpu, "rss_mb": round(rss * self.page / 1048576, 1), "threads": threads}
        self._last = seen
        return out


# --------------------------------------------------------------------------- #
# /sys
# --------------------------------------------------------------------------- #

def _read(path: Path) -> str | None:
    try:
        return path.read_text().strip()
    except (OSError, UnicodeDecodeError):
        return None


def _int(text: str | None) -> int | None:
    try:
        return int(text) if text is not None else None
    except ValueError:
        return None


def counted(values: Iterable[str | None]) -> dict[str, int]:
    """How many of each value, the unreadable left out. Pure."""
    return dict(collections.Counter(v for v in values if v))


def mhz_summary(khz: Iterable[int | None]) -> dict[str, float] | None:
    """`{"min", "mean", "max"}` in MHz of each CPU's frequency in kHz. Pure."""
    values = [v / 1000 for v in khz if isinstance(v, int) and v > 0]
    if not values:
        return None
    return {"min": round(min(values)), "mean": round(sum(values) / len(values)), "max": round(max(values))}


def temperatures(zones: Iterable[tuple[str | None, str | None]]) -> dict[str, float]:
    """`{type: °C}` from thermal zones' `(type, temp)` (millidegrees). A type
    seen twice is numbered (`acpitz`, `acpitz.1`). Unreadable zones are left
    out. Pure."""
    out: dict[str, float] = {}
    for kind, temp in zones:
        value = _int(temp)
        if not kind or value is None:
            continue
        name, n = kind, 1
        while name in out:
            name = f"{kind}.{n}"
            n += 1
        out[name] = round(value / 1000, 1)
    return out


def power(supplies: Iterable[dict[str, str | None]]) -> dict[str, Any]:
    """`{"ac": bool, "battery": {"percent", "status", "watts"}}` from each
    power supply's `type`, `online`, `capacity`, `status` and `power_now`
    (µW). Only what was read. Pure."""
    out: dict[str, Any] = {}
    for supply in supplies:
        kind = supply.get("type")
        if kind == "Mains" and supply.get("online") is not None:
            out["ac"] = out.get("ac", False) or supply.get("online") == "1"
        elif kind == "Battery":
            battery: dict[str, Any] = {}
            if _int(supply.get("capacity")) is not None:
                battery["percent"] = _int(supply.get("capacity"))
            if supply.get("status"):
                battery["status"] = supply["status"]
            if _int(supply.get("power_now")) is not None:
                battery["watts"] = round(_int(supply.get("power_now")) / 1e6, 2)
            if battery and "battery" not in out:
                out["battery"] = battery
    return out


class SysReader:
    """The CPU's governor or EPP, frequencies and throttling, the
    temperatures and the power, from `/sys`. Each only if it can be read: a
    value that cannot is left out, never an error. What exists is listed once
    (CPUs, thermal zones, power supplies) and looked for again every ten
    minutes."""

    RELIST = 600.0

    def __init__(self, root: Path = Path("/sys"), clock: Callable[[], float] = time.monotonic) -> None:
        self.root = Path(root)
        self.clock = clock
        self._listed_at: float | None = None
        self._cpus: list[Path] = []
        self._zones: list[Path] = []
        self._supplies: list[Path] = []

    def _list(self) -> None:
        now = self.clock()
        if self._listed_at is not None and now - self._listed_at < self.RELIST:
            return
        cpu = self.root / "devices" / "system" / "cpu"
        try:
            self._cpus = sorted((p for p in cpu.glob("cpu[0-9]*") if p.name[3:].isdigit()),
                                key=lambda p: int(p.name[3:]))
        except OSError:
            self._cpus = []
        try:
            self._zones = sorted((self.root / "class" / "thermal").glob("thermal_zone*"))
        except OSError:
            self._zones = []
        try:
            self._supplies = sorted((self.root / "class" / "power_supply").glob("*"))
        except OSError:
            self._supplies = []
        self._listed_at = now

    def read(self) -> dict[str, Any]:
        self._list()
        out: dict[str, Any] = {}
        governors = counted(_read(c / "cpufreq" / "scaling_governor") for c in self._cpus)
        if governors:
            out["governor"] = governors
        epp = counted(_read(c / "cpufreq" / "energy_performance_preference") for c in self._cpus)
        if epp:
            out["epp"] = epp
        mhz = mhz_summary(_int(_read(c / "cpufreq" / "scaling_cur_freq")) for c in self._cpus)
        if mhz:
            out["mhz"] = mhz
        profile = _read(self.root / "firmware" / "acpi" / "platform_profile")
        if profile:
            out["platform_profile"] = profile
        no_turbo = _int(_read(self.root / "devices" / "system" / "cpu" / "intel_pstate" / "no_turbo"))
        if no_turbo is not None:
            out["no_turbo"] = bool(no_turbo)
        if self._cpus:
            package = _int(_read(self._cpus[0] / "thermal_throttle" / "package_throttle_count"))
            cores = [_int(_read(c / "thermal_throttle" / "core_throttle_count")) for c in self._cpus]
            throttle = {}
            if package is not None:
                throttle["package"] = package
            if any(c is not None for c in cores):
                throttle["cores"] = sum(c for c in cores if c is not None)
            if throttle:
                out["throttle_counts"] = throttle
        temps = temperatures((_read(z / "type"), _read(z / "temp")) for z in self._zones)
        if temps:
            out["temps_c"] = temps
        supplies = power({k: _read(s / k) for k in ("type", "online", "capacity", "status", "power_now")}
                         for s in self._supplies)
        if supplies:
            out["power"] = supplies
        return out


# --------------------------------------------------------------------------- #
# pw-top: load and xruns
# --------------------------------------------------------------------------- #

def xrun_deltas(before: Mapping[str, int] | None, now: Mapping[str, int]) -> dict[str, int] | None:
    """Xruns per node since the last sample, from pw-top's cumulative ERR
    counts. None with no sample before to count from (the first after the
    agent starts, whose rig may have been up for hours). A node not seen
    before is counted whole (it appeared since: a restart, the visualiser's
    tap); one whose count went down was made again, and its count is new.
    Pure."""
    if before is None:
        return None
    out = {}
    for name, count in now.items():
        was = before.get(name)
        out[name] = count if was is None or count < was else count - was
    return out


def load_part(nodes: list[dict[str, Any]], children: Mapping[str, Any] | None) -> dict[str, Any]:
    """The rig's load from `top.parse_pw_top`'s nodes: `top.load_report`'s
    figures, plus the driver Sushi runs under, whose xruns are the device's.
    `counts` is each node's cumulative ERR, for `xrun_deltas`. Pure."""
    from .top import load_report

    report = load_report(nodes, dict(children) if children else None)
    counts = {n["name"]: n["xruns"] for n in report["nodes"]}
    driver = (report.get("budget") or {}).get("driver")
    if driver:
        for node in nodes:
            if node["name"] == driver and node.get("is_driver"):
                counts[driver] = node["xruns"]
                break
    return {
        "quantum": report["budget"]["quantum"], "rate": report["budget"]["rate"],
        "block_ms": report["budget"]["block_ms"], "driver": driver,
        "drivers": report["drivers"],
        "load": {"total": report["total_load"],
                 "nodes": {n["name"]: {"load": n["load"], "busy_ms": n["busy_ms"]} for n in report["nodes"]}},
        "missing": report["missing"],
        "counts": counts,
    }


def graph_signature(nodes: list[dict[str, Any]]) -> tuple:
    """What a change of the graph is judged by between samples: every node
    pw-top lists, with its driver, and the driver's quantum and rate. Pure."""
    return tuple(sorted((n["name"], n.get("driver") or "", str(n.get("driver_quantum")), str(n.get("driver_rate")))
                        for n in nodes))


# --------------------------------------------------------------------------- #
# HTTP: requests since the last sample
# --------------------------------------------------------------------------- #

def percentile(values: Sequence[float], p: float) -> float | None:
    """The `p`th percentile (0 to 100) by linear interpolation between the
    closest ranks, as numpy's default does. None for no values. Pure."""
    if not values:
        return None
    ordered = sorted(values)
    if len(ordered) == 1:
        return float(ordered[0])
    rank = (len(ordered) - 1) * p / 100.0
    low = int(rank)
    high = min(low + 1, len(ordered) - 1)
    return float(ordered[low] + (ordered[high] - ordered[low]) * (rank - low))


class Requests:
    """Counts and durations of the agent's HTTP requests per route, since the
    last `take`. Called on the loop only."""

    def __init__(self) -> None:
        self._counts: dict[str, int] = {}
        self._times: dict[str, list[float]] = {}

    def add(self, route: str, ms: float | None) -> None:
        self._counts[route] = self._counts.get(route, 0) + 1
        if ms is not None:
            kept = self._times.setdefault(route, [])
            if len(kept) < HTTP_KEPT:
                kept.append(ms)

    def take(self) -> dict[str, dict[str, Any]]:
        counts, times = self._counts, self._times
        self._counts, self._times = {}, {}
        return request_stats(counts, times)


def request_stats(counts: Mapping[str, int], times: Mapping[str, Sequence[float]]) -> dict[str, dict[str, Any]]:
    """`{route: {"n", "p50_ms", "p95_ms", "max_ms"}}`. Pure."""
    out = {}
    for route, n in sorted(counts.items()):
        kept = times.get(route) or []
        entry: dict[str, Any] = {"n": n}
        if kept:
            entry.update(p50_ms=round(percentile(kept, 50), 2), p95_ms=round(percentile(kept, 95), 2),
                         max_ms=round(max(kept), 2))
        out[route] = entry
    return out


# --------------------------------------------------------------------------- #
# What the Broken band would show (rig.js `brokenView`), from the agent's side
# --------------------------------------------------------------------------- #

# The same tests as rig.js's NO_AMP, UNWIRED and UNLINKED.
_NO_AMP = re.compile(r"NO AMP|^amp did not start|^amp exited|amp model not found|^amp parameters not restored", re.I)
_UNWIRED = re.compile(r"AMP IS NOT WIRED|NAM:(Input|Output)")
_UNLINKED = re.compile(r"link\(s\) in .* were not made")
_CHILD_WORD = {"sushi": "Sushi", "amp": "Amp", "qpwgraph": "Patchbay", "recorder": "Recorder",
               "group holder": "Group holder", "vistap": "Visualiser tap"}


def _same_run(record: Mapping[str, Any], rig: Mapping[str, Any]) -> bool:
    return bool(rig.get("running") and record.get("pgid") is not None
                and record.get("pgid") == rig.get("pgid") and record.get("started_at") == rig.get("started_at"))


def faults(rig: Mapping[str, Any], *, crashed: Sequence[Mapping[str, Any]] = (),
           last_error: Mapping[str, Any] | None = None, unreachable: Mapping[str, Any] | None = None,
           warnings: Sequence[str] = (), wiring: Mapping[str, Any] | None = None) -> dict[str, str]:
    """`{key: word}`: what the page's Broken band would call broken, by the
    rules of `brokenView` in rig.js, read from the agent's own state rather
    than the page's (Sushi unreachable is the agent's record of an outage,
    not a page's failed read). Pure."""
    out: dict[str, str] = {}
    running = bool(rig.get("running"))
    if running and unreachable:
        out["sushi_unreachable"] = "Sushi unreachable"
    from .state import RETIRED_CHILDREN

    for record in crashed:
        if not isinstance(record, Mapping) or record.get("name") in RETIRED_CHILDREN or not _same_run(record, rig):
            continue
        name = str(record.get("name") or "?")
        out[f"exited:{name}:{record.get('pid')}"] = f"{_CHILD_WORD.get(name, name.capitalize())} exited"
    command = list((last_error or {}).get("command") or []) if (last_error or {}).get("kind") == "lifecycle" else []
    if command[:1] and command[0] in ("up", "restart") and not running:
        word = "Restart failed" if command[0] == "restart" else "Start failed"
        out[f"{command[0]}_failed:{(last_error or {}).get('at')}"] = word
    if running:
        if wiring and wiring.get("wired") is False:
            out["amp_not_wired"] = "Amp not wired"
        boxed = [w for w in warnings if isinstance(w, str) and (_NO_AMP.search(w) or _UNWIRED.search(w)
                                                                or _UNLINKED.search(w))]
        if boxed:
            word = ("No amp" if any(_NO_AMP.search(w) for w in boxed) else
                    "Amp not wired" if any(_UNWIRED.search(w) for w in boxed) else "Links not made")
            if not (word == "Amp not wired" and "amp_not_wired" in out):
                out[f"warning:{word}"] = word
    return out


def fault_changes(before: Mapping[str, str], now: Mapping[str, str]) -> list[dict[str, Any]]:
    """Events for the faults raised and cleared between two looks. Pure."""
    changes = [{"event": "problem", "state": "raised", "key": k, "word": w} for k, w in now.items() if k not in before]
    changes += [{"event": "problem", "state": "cleared", "key": k, "word": w} for k, w in before.items() if k not in now]
    return changes


def exit_event(record: Mapping[str, Any]) -> dict[str, Any]:
    """A child's exit as an event: the supervisor's record without its log's
    path. Pure."""
    keep = ("name", "pid", "returncode", "signal", "phase", "config_name", "at", "means")
    return {"event": "child_exit", **{k: record.get(k) for k in keep if record.get(k) is not None}}


# --------------------------------------------------------------------------- #
# Phases of a start or a stop, from the supervisor's marks
# --------------------------------------------------------------------------- #

_PHASES = (
    ("preparing", "prepare"),
    ("starting qpwgraph", "qpwgraph"),
    ("starting sushi", "spawn_sushi"),
    ("starting amp", "spawn_amp"),
    ("starting recorder", "spawn_recorder"),
    ("waiting for sushi", "sushi_up"),
    ("checking the patchbay", "links"),
    ("restoring the amp", "amp_knobs"),
    ("stopping", "stop"),
)


def phase_name(doing: str) -> str:
    """A short name for what the supervisor said it was doing. Pure."""
    said = doing.lower()
    for start, name in _PHASES:
        if said.startswith(start):
            return name
    if said.startswith("starting "):
        return "spawn_" + said.split()[1].strip(",")
    return said.split(" (")[0][:40]


def phases(marks: Sequence[tuple[str, float]]) -> list[dict[str, Any]]:
    """`[{"phase", "s"}]` from the supervisor's marks `(what it began, when)`:
    each phase lasts until the next mark. A mark `"end"` closes the last.
    Pure."""
    out = []
    for (doing, at), (_, until) in zip(marks, marks[1:]):
        if doing == "end":
            continue
        out.append({"phase": phase_name(doing), "s": round(max(0.0, until - at), 3)})
    return out


# --------------------------------------------------------------------------- #
# The latency chain, from pw-dump (read-only)
# --------------------------------------------------------------------------- #

NODE, PORT, LINK, CORE, METADATA = ("PipeWire:Interface:Node", "PipeWire:Interface:Port", "PipeWire:Interface:Link",
                                    "PipeWire:Interface:Core", "PipeWire:Interface:Metadata")


def latency_frames(param: Mapping[str, Any] | None, quantum: int | None, rate: int | None) -> dict[str, Any] | None:
    """One `Latency` param (`minQuantum`, `minRate`, `minNs` and the max
    ones) in frames at `quantum` and `rate`. PipeWire states latency in three
    parts: a multiple of the quantum, a number of frames, and nanoseconds.
    `{"frames", "max_frames"?, "quantum", "rate", "ns"}`; frames is None when
    the quantum part cannot be put in frames. Pure."""
    if not isinstance(param, Mapping):
        return None

    def total(q: float, r: float, ns: float) -> float | None:
        if q and not quantum:
            return None
        frames = q * (quantum or 0) + r
        if ns:
            if not rate:
                return None
            frames += ns * rate / 1e9
        return round(frames, 2)

    q, r, ns = (float(param.get(k) or 0) for k in ("minQuantum", "minRate", "minNs"))
    qx, rx, nsx = (float(param.get(k) or 0) for k in ("maxQuantum", "maxRate", "maxNs"))
    out: dict[str, Any] = {"frames": total(q, r, ns), "quantum": q, "rate": r, "ns": ns}
    if (qx, rx, nsx) != (q, r, ns):
        out["max_frames"] = total(qx, rx, nsx)
    return out


def _latency_params(obj: Mapping[str, Any], direction: str) -> Mapping[str, Any] | None:
    for param in ((obj.get("info") or {}).get("params") or {}).get("Latency") or []:
        if isinstance(param, Mapping) and param.get("direction") == direction:
            return param
    return None


def _settings(objects: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    for obj in objects:
        if obj.get("type") == METADATA and (obj.get("props") or {}).get("metadata.name") == "settings":
            return {m.get("key"): m.get("value") for m in obj.get("metadata") or []
                    if isinstance(m, Mapping) and str(m.get("key", "")).startswith("clock.")}
    return {}


def pipewire_version(objects: Sequence[Mapping[str, Any]]) -> str | None:
    for obj in objects:
        if obj.get("type") == CORE:
            return (obj.get("info") or {}).get("version")
    return None


def _alsa(props: Mapping[str, Any]) -> dict[str, Any]:
    keys = {"api.alsa.period-size": "period_size", "api.alsa.period-num": "period_num",
            "api.alsa.headroom": "headroom", "api.alsa.disable-batch": "disable_batch",
            "api.alsa.use-chmap": "use_chmap", "node.max-latency": "max_latency",
            "latency.internal.rate": "internal_rate", "latency.internal.ns": "internal_ns"}
    return {name: props[key] for key, name in keys.items() if key in props}


def latency_chain(objects: Sequence[Mapping[str, Any]], *, sources: Sequence[str], sinks: Sequence[str],
                  quantum: int | None = None, rate: int | None = None,
                  plugins: Sequence[Mapping[str, Any]] = ()) -> dict[str, Any]:
    """The latency chain from the first of `sources` (machine-file port
    aliases, the guitar's input first) to the first of `sinks` (the
    monitors), as PipeWire reports it in `objects` (pw-dump's output), and
    the round trip that predicts. Pure.

    - `capture` and `playback`: the device nodes, their ALSA period, period
      count and headroom, and the latency PipeWire states on the port itself
      (the capture port's `Output` latency, the playback port's `Input`), in
      frames at the graph's quantum.
    - `path`: each node a link passes through on the way, with the latency
      PipeWire states on its ports.
    - `plugins`: what each plugin declares (Sushi's `latency` parameter of
      an LV2 latency port), per track; a track's total is added to the round
      trip of that track's sound (`voices`), since Sushi does not compensate.
    - `predicted`: PipeWire's capture plus playback latency, and the same
      worked out from the quantum and the headrooms (2 x Q + headrooms) as a
      cross-check. Neither holds the converters or USB.

    `quantum` and `rate` are what pw-top measured, when given; otherwise the
    Sushi node's forced quantum and the graph's settings."""
    nodes = {o.get("id"): o for o in objects if o.get("type") == NODE}
    ports = {o.get("id"): o for o in objects if o.get("type") == PORT}
    links = [(o.get("info") or {}) for o in objects if o.get("type") == LINK]
    clock = _settings(objects)
    problems: list[str] = []

    def props(obj: Mapping[str, Any] | None) -> Mapping[str, Any]:
        return ((obj or {}).get("info") or {}).get("props") or {}

    if quantum is None:
        for node in nodes.values():
            if props(node).get("node.name") == "sushi" and props(node).get("node.force-quantum"):
                quantum = int(props(node)["node.force-quantum"])
        quantum = quantum or _number(clock.get("clock.force-quantum")) or _number(clock.get("clock.quantum"))
    if rate is None:
        rate = _number(clock.get("clock.force-rate")) or _number(clock.get("clock.rate"))

    def find(aliases: Sequence[str], direction: str) -> Mapping[str, Any] | None:
        for alias in aliases:
            for port in ports.values():
                p = props(port)
                if p.get("port.alias") == alias and p.get("port.direction") == direction:
                    return port
        return None

    def port_view(port: Mapping[str, Any]) -> dict[str, Any]:
        p = props(port)
        return {"port": p.get("port.alias") or p.get("port.name"),
                "capture": latency_frames(_latency_params(port, "Output"), quantum, rate),
                "playback": latency_frames(_latency_params(port, "Input"), quantum, rate)}

    def node_view(node_id: Any) -> dict[str, Any]:
        node = nodes.get(node_id)
        p = props(node)
        out: dict[str, Any] = {"node": p.get("node.name"), "id": node_id}
        alsa = _alsa(p)
        if alsa:
            out["alsa"] = alsa
        if p.get("node.force-quantum"):
            out["force_quantum"] = p.get("node.force-quantum")
        process = ((node or {}).get("info") or {}).get("params", {}).get("ProcessLatency") or []
        if process and isinstance(process[0], Mapping) and any(process[0].get(k) for k in ("quantum", "rate", "ns")):
            out["process_latency"] = dict(process[0])
        return out

    capture_port, playback_port = find(sources, "out"), find(sinks, "in")
    if capture_port is None:
        problems.append(f"no capture port with the alias {', '.join(map(repr, sources)) or '(none named)'}")
    if playback_port is None:
        problems.append(f"no playback port with the alias {', '.join(map(repr, sinks)) or '(none named)'}")

    path: list[dict[str, Any]] = []
    if capture_port is not None and playback_port is not None:
        start, goal = props(capture_port).get("node.id"), props(playback_port).get("node.id")
        start_port = capture_port.get("id")
        # Breadth first over the links: from the capture port itself, then
        # from any output of each node reached (a node is taken to feed every
        # output from every input, which is what a rig's nodes do).
        parents: dict[Any, Any] = {start: None}
        queue = collections.deque([start])
        while queue:
            at = queue.popleft()
            if at == goal:
                break
            for link in links:
                if link.get("output-node-id") != at:
                    continue
                if at == start and link.get("output-port-id") != start_port:
                    continue
                nxt = link.get("input-node-id")
                if nxt not in parents:
                    parents[nxt] = at
                    queue.append(nxt)
        if goal in parents:
            chain, at = [], goal
            while at is not None:
                chain.append(at)
                at = parents[at]
            chain.reverse()
            # The first link between two nodes names their ports (the
            # guitar's channel, as the machine file lists it first).
            in_ports: dict[tuple, Any] = {}
            out_ports: dict[tuple, Any] = {}
            for link in links:
                pair = (link.get("output-node-id"), link.get("input-node-id"))
                in_ports.setdefault(pair, link.get("input-port-id"))
                out_ports.setdefault(pair, link.get("output-port-id"))
            for i, node_id in enumerate(chain):
                hop = node_view(node_id)
                if 0 < i:
                    port = ports.get(in_ports.get((chain[i - 1], node_id)))
                    if port is not None:
                        hop["in"] = port_view(port)
                if i < len(chain) - 1:
                    port = ports.get(out_ports.get((node_id, chain[i + 1])))
                    if port is not None:
                        hop["out"] = port_view(port)
                path.append(hop)
        else:
            problems.append("no chain of links from the capture port to the playback port")

    capture = playback = None
    if capture_port is not None:
        capture = {**node_view(props(capture_port).get("node.id")), **port_view(capture_port)}
    if playback_port is not None:
        playback = {**node_view(props(playback_port).get("node.id")), **port_view(playback_port)}

    plugin_rows = [dict(p) for p in plugins if isinstance(p, Mapping)]
    per_track: dict[str, float] = {}
    for p in plugin_rows:
        frames = p.get("frames")
        if isinstance(frames, (int, float)) and frames > 0:
            per_track[str(p.get("track"))] = per_track.get(str(p.get("track")), 0) + float(frames)

    predicted: dict[str, Any] = {"label": LABEL, "excludes": "the interface's converters and USB, which "
                                 "only a loopback cable measures"}
    cap = ((capture or {}).get("capture") or {}).get("frames")
    play = ((playback or {}).get("playback") or {}).get("frames")
    if isinstance(cap, (int, float)) and isinstance(play, (int, float)):
        predicted["pipewire_frames"] = round(cap + play, 2)
    head_c = ((capture or {}).get("alsa") or {}).get("headroom")
    head_p = ((playback or {}).get("alsa") or {}).get("headroom")
    if quantum and isinstance(head_c, int) and isinstance(head_p, int):
        predicted["from_settings_frames"] = 2 * quantum + head_c + head_p
        predicted["from_settings"] = f"2 x {quantum} (Q) + {head_c} + {head_p} (ALSA headroom, in and out)"
    base = predicted.get("pipewire_frames", predicted.get("from_settings_frames"))
    if isinstance(base, (int, float)) and rate:
        predicted["frames"] = base
        predicted["ms"] = round(1000 * base / rate, 2)
        if per_track:
            predicted["voices"] = {track: {"frames": round(base + extra, 2), "ms": round(1000 * (base + extra) / rate, 2)}
                                   for track, extra in sorted(per_track.items())}
    return {
        "label": LABEL, "quantum": quantum, "rate": rate,
        "clock": clock, "capture": capture, "playback": playback, "path": path,
        "plugins": plugin_rows, "plugins_by_track": {k: round(v, 2) for k, v in sorted(per_track.items())},
        "predicted": predicted, "problems": problems,
    }


def _number(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)) and value > 0:
        return int(value)
    if isinstance(value, str) and value.strip().isdigit() and int(value) > 0:
        return int(value)
    return None


def role_ports(roles: Mapping[str, Any]) -> tuple[list[str], list[str]]:
    """`(sources, sinks)`: the machine file's input ports, the guitar's first,
    and its monitor outputs. Pure."""
    sources: list[str] = []
    sinks: list[str] = []
    ordered = sorted(roles, key=lambda r: (r != "guitar-in", r))
    for role in ordered:
        ports = roles[role]
        ports = ports.get("ports", []) if isinstance(ports, Mapping) else ports
        ports = [p for p in ports or [] if isinstance(p, str)]
        if role.endswith("-in"):
            sources += ports
        elif role == "monitor-out":
            sinks += ports
    return sources, sinks


def sushi_facts(controller: Any) -> dict[str, Any]:
    """What Sushi says of itself over gRPC, each part only if it answers:
    its version and API version, whether its timing statistics are on, and
    every processor's declared latency (an LV2 latency port, which Sushi
    shows as a parameter named `latency` that cannot be automated). Reads
    only."""
    out: dict[str, Any] = {}

    def ask(key: str, call: Callable[[], Any]) -> None:
        try:
            out[key] = call()
        except Exception as exc:  # noqa: BLE001 -- each part is optional
            out.setdefault("unread", []).append(f"{key}: {type(exc).__name__}")

    ask("version", lambda: controller.system.get_sushi_version())
    ask("api", lambda: controller.system.get_sushi_api_version())
    ask("timings_enabled", lambda: bool(controller.timings.get_timings_enabled()))

    def plugins() -> list[dict[str, Any]]:
        rows = []
        for track in controller.audio_graph.get_all_tracks():
            for proc in controller.audio_graph.get_track_processors(track.id):
                for param in controller.parameters.get_processor_parameters(proc.id):
                    name = f"{getattr(param, 'name', '')} {getattr(param, 'label', '')}".lower()
                    if "latency" in name and not getattr(param, "automatable", True):
                        value = controller.parameters.get_parameter_value_in_domain(proc.id, param.id)
                        rows.append({"track": track.name, "processor": proc.name, "frames": float(value),
                                     "source": "sushi parameter 'latency' (an LV2 latency port)"})
        return rows

    ask("plugins", plugins)
    return out


def sushi_timings(controller: Any) -> dict[str, Any]:
    """Sushi's timing statistics, engine and per track, when they are on.
    Sushi gives each as a fraction of the time it has to process one chunk
    (consistent with pw-top's B/Q in a container run; elkpy's docstrings say
    ms), and elkpy 1.3.0's track tuple is (average, max, min), whatever its
    docstring says, so the engine's fields are read by name and a track's
    named here."""
    main, threads = controller.timings.get_engine_timings()
    out: dict[str, Any] = {"unit": "fraction of a chunk's time",
                           "engine": {"avg": main.average, "min": main.min, "max": main.max}}
    if threads:
        out["threads"] = [{"avg": t.average, "min": t.min, "max": t.max} for t in threads]
    tracks = {}
    for track in controller.audio_graph.get_all_tracks():
        avg, high, low = controller.timings.get_track_timings(track.id)
        tracks[track.name] = {"avg": avg, "min": low, "max": high}
    out["tracks"] = tracks
    return out


def rt_threads(threads: Sequence[tuple[str, int, int]]) -> dict[str, Any]:
    """`{"threads", "rt", "max_priority"}` of one process's threads as
    `procs.threads_of` gives them (policy 1 FIFO, 2 RR). Pure."""
    rt = [prio for _, policy, prio in threads if policy in (1, 2)]
    return {"threads": len(threads), "rt": len(rt), "max_priority": max(rt) if rt else None}


# --------------------------------------------------------------------------- #
# Static facts for `meta`
# --------------------------------------------------------------------------- #

def file_hash(path: Path) -> str | None:
    try:
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    except OSError:
        return None


def git_commit(root: Path) -> str | None:
    """The checkout's commit, read from its files (no `git` run): `.git` as a
    folder or, in a worktree, as a file naming one."""
    try:
        git = Path(root) / ".git"
        if git.is_file():
            pointer = git.read_text().strip()
            if not pointer.startswith("gitdir:"):
                return None
            git = (Path(root) / pointer.split(":", 1)[1].strip()).resolve()
        head = (git / "HEAD").read_text().strip()
        if not head.startswith("ref:"):
            return head
        ref = head.split(":", 1)[1].strip()
        common = git
        if (git / "commondir").is_file():
            common = (git / (git / "commondir").read_text().strip()).resolve()
        for base in (git, common):
            if (base / ref).is_file():
                return (base / ref).read_text().strip()
        packed = common / "packed-refs"
        if packed.is_file():
            for line in packed.read_text().splitlines():
                if line.endswith(" " + ref):
                    return line.split()[0]
    except (OSError, IndexError):
        return None
    return None


def static_facts(root: Path | None) -> dict[str, Any]:
    """The versions that do not change while the agent runs. No user, host or
    path."""
    from importlib import metadata

    facts: dict[str, Any] = {"python": platform.python_version()}
    try:
        facts["elkpy"] = metadata.version("elkpy")
    except Exception:  # noqa: BLE001 -- not installed is a fact too
        facts["elkpy"] = None
    uname = os.uname()
    facts["kernel"] = uname.release
    facts["kernel_build"] = uname.version
    facts["machine_arch"] = uname.machine
    if root is not None:
        facts["commit"] = git_commit(root)
    return facts


# --------------------------------------------------------------------------- #
# The day files: writing, retention, back-off
# --------------------------------------------------------------------------- #

def day_files(directory: Path) -> list[tuple[str, Path]]:
    """`[(day, path)]` of the play log's files in `directory`, oldest first.
    Anything else there is not the log's and is never touched."""
    try:
        entries = list(Path(directory).iterdir())
    except OSError:
        return []
    found = [(m.group(1), p) for p in entries if (m := FILE_NAME.match(p.name)) and p.is_file()]
    return sorted(found)


def to_prune(files: Sequence[tuple[str, int]], today: str, keep_days: int = KEEP_DAYS,
             max_bytes: int = MAX_BYTES) -> list[str]:
    """Which days to delete: those older than `keep_days` (today counted),
    then the oldest of the rest until the total is under `max_bytes`. Today's
    file is never chosen. `files` is `[(day, size)]`. Pure."""
    try:
        cutoff = (date.fromisoformat(today) - timedelta(days=keep_days - 1)).isoformat()
    except ValueError:
        return []
    doomed = [day for day, _ in files if day < cutoff and day != today]
    kept = sorted((day, size) for day, size in files if day not in doomed)
    total = sum(size for _, size in kept)
    for day, size in kept:
        if total <= max_bytes:
            break
        if day == today:
            continue
        doomed.append(day)
        total -= size
    return sorted(doomed)


class Writer:
    """Appends lines to today's file, thread-safe. The first line of a new
    file is a `meta` line (`meta`). Retention runs when a new file is begun.
    A failure is said once (`say`), its lines dropped and counted, and
    nothing is tried again until the back-off has passed; the first write
    that works then says what was lost (`log_resumed`)."""

    def __init__(self, directory: Path, *, meta: Callable[[], dict[str, Any]],
                 say: Callable[[str], None], clock: Callable[[], float] = time.monotonic,
                 today: Callable[[], str] | None = None, keep_days: int = KEEP_DAYS,
                 max_bytes: int = MAX_BYTES) -> None:
        self.directory = Path(directory)
        self.meta = meta
        self.say = say
        self.clock = clock
        self.today = today or (lambda: date.today().isoformat())
        self.keep_days = keep_days
        self.max_bytes = max_bytes
        self._lock = threading.Lock()
        self._day: str | None = None
        self._total: int | None = None
        self.dropped = 0
        self.failing: str | None = None  # what the last failure was, while failing
        self._resume_at = 0.0
        self._backoff = BACKOFF_FIRST
        self.write_ms: float | None = None
        self.capped_day: str | None = None

    def _fail(self, why: str) -> None:
        if self.failing is None:
            self.say(f"play log: {why}. The rig and the agent are not affected; the log tries again in "
                     f"{self._backoff:g} s and says nothing more until it can write")
        else:
            self._backoff = min(self._backoff * 2, BACKOFF_MAX)
        self.failing = why
        self._resume_at = self.clock() + self._backoff

    def write(self, lines: Sequence[str]) -> bool:
        if not lines:
            return True
        with self._lock:
            started = time.perf_counter()
            if self.clock() < self._resume_at:
                self.dropped += len(lines)
                return False
            today = self.today()
            if self.capped_day == today:
                self.dropped += len(lines)
                return False
            path = self.directory / f"{today}.jsonl"
            try:
                self.directory.mkdir(parents=True, exist_ok=True)
                head: list[str] = []
                fresh = today != self._day or not path.exists()
                if fresh:
                    self._prune(today)
                    if not path.exists() or path.stat().st_size == 0:
                        head.append(dumps(self.meta()))
                    self._day = today
                if self.failing is not None or self.dropped:
                    head.append(dumps({"type": "event", "t": _now_iso(), "event": "log_resumed",
                                       "dropped": self.dropped, "after": self.failing}))
                text = "".join(line + "\n" for line in (*head, *lines))
                data = text.encode("utf-8")
                if self._total is not None and self._total + len(data) > self.max_bytes:
                    self._prune(today, room=len(data))
                    if self._total + len(data) > self.max_bytes:
                        self.capped_day = today
                        self.dropped += len(lines)
                        self.say(f"play log: {self.directory} holds {self._total} bytes, the cap of "
                                 f"{self.max_bytes}, with today's file alone; nothing more is written today")
                        return False
                with open(path, "ab") as handle:
                    handle.write(data)
                self._total = (self._total or 0) + len(data)
            except OSError as exc:
                self.dropped += len(lines)
                self._fail(f"cannot write {path.name} in {self.directory}: {exc.strerror or exc}")
                return False
            except Exception as exc:  # noqa: BLE001 -- a bug here must not reach the agent
                self.dropped += len(lines)
                self._fail(f"writing failed: {type(exc).__name__}: {exc}")
                return False
            if self.failing is not None:
                self.say(f"play log: writing again, after {self.dropped} line(s) were lost")
            self.failing, self.dropped, self._backoff = None, 0, BACKOFF_FIRST
            self.write_ms = round((time.perf_counter() - started) * 1000, 3)
            return True

    def _prune(self, today: str, room: int = 0) -> None:
        """Delete the days `to_prune` names, leaving `room` bytes under the
        cap for what is about to be written."""
        files = []
        for day, path in day_files(self.directory):
            try:
                files.append((day, path.stat().st_size, path))
            except OSError:
                continue
        doomed = set(to_prune([(d, s) for d, s, _ in files], today, self.keep_days, max(0, self.max_bytes - room)))
        total = 0
        for day, size, path in files:
            if day in doomed:
                try:
                    path.unlink()
                    continue
                except OSError:
                    pass
            total += size
        self._total = total
        bundles = self.directory / "bundles"
        if bundles.is_dir():
            cutoff = time.time() - self.keep_days * 86400
            for old in bundles.glob("*.tar.gz"):
                try:
                    if old.stat().st_mtime < cutoff:
                        old.unlink()
                except OSError:
                    pass


# --------------------------------------------------------------------------- #
# The log itself, as the agent runs it
# --------------------------------------------------------------------------- #

class PlayLog:
    """The agent's play log. The agent calls the hooks (`event`, `request`,
    `midi_heard`, `logged`, `poke`), each of which only notes something on
    the loop and never raises; `start` and `stop` are the app's. What the
    agent knows is asked through `snapshot` (an async callable, on the loop),
    `latency_facts` (blocking, run in a worker thread: pw-dump, the machine
    file, Sushi) and `timings` (blocking: Sushi's timing statistics, asked
    only while Sushi says they are on)."""

    def __init__(self, directory: Path, *, interval: float = SAMPLE_INTERVAL, root: Path | None = None,
                 snapshot: Callable[[], Any] | None = None,
                 latency_facts: Callable[[], dict[str, Any]] | None = None,
                 timings: Callable[[], dict[str, Any]] | None = None,
                 proc: ProcReader | None = None, sys_reader: SysReader | None = None,
                 say: Callable[[str], None] | None = None, clock: Callable[[], float] = time.monotonic,
                 today: Callable[[], str] | None = None, keep_days: int = KEEP_DAYS,
                 max_bytes: int = MAX_BYTES, xrun_burst: int = XRUN_BURST, why_settings: str | None = None) -> None:
        self.directory = Path(directory)
        self.interval = interval
        self.root = root
        self.snapshot = snapshot
        self.latency_facts = latency_facts
        self.timings = timings
        self.proc = proc or ProcReader()
        self.sys = sys_reader or SysReader()
        self.say = say or (lambda message: print(f"sushi-rig agent: {message}", file=sys.stderr, flush=True))
        self.clock = clock
        self.xrun_burst = xrun_burst
        self.why_settings = why_settings
        self.writer = Writer(self.directory, meta=lambda: self._meta("file"), say=self.say, clock=clock,
                             today=today, keep_days=keep_days, max_bytes=max_bytes)
        self.requests = Requests()
        self._pending: collections.deque[str] = collections.deque()
        self._lost = 0
        self._midi = 0
        self.recording = False
        self._task: asyncio.Task | None = None
        self._flush_task: asyncio.Task | None = None
        self._latency_task: asyncio.Task | None = None
        self._latency_again: str | None = None
        self._static: dict[str, Any] | None = None
        self._sushi: dict[str, Any] = {}
        self._pipewire: str | None = None
        self._machine: dict[str, Any] | None = None
        self._run: tuple | None = None
        self._counts: dict[str, int] | None = None
        self._signature: tuple | None = None
        self._first_of_run = False
        self._started_here = False
        self._faults: dict[str, str] = {}
        self._crash_seen: set = set()
        self._crash_primed = False
        self._failing: str | None = None
        self._resume_at = 0.0
        self._backoff = BACKOFF_FIRST
        self._children_cpu: float | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self.samples = 0

    # ------------------------------------------------------------ the hooks

    def _queue(self, line: dict[str, Any]) -> None:
        try:
            self._pending.append(dumps(line))
            while len(self._pending) > QUEUE_MAX:
                self._pending.popleft()
                self._lost += 1
        except Exception:  # noqa: BLE001 -- a hook never raises
            pass

    def event(self, name: str, **fields: Any) -> None:
        """Note an event now; written within a second or so."""
        try:
            self._queue({"type": "event", "t": _now_iso(), "event": name, **fields})
            self._flush_soon()
        except Exception:  # noqa: BLE001 -- a hook never raises
            pass

    def request(self, route: str, ms: float | None) -> None:
        try:
            self.requests.add(route, ms)
        except Exception:  # noqa: BLE001
            pass

    def midi_heard(self) -> None:
        self._midi += 1

    def logged(self, op: str, args: Mapping[str, Any]) -> None:
        """An entry of the agent's live log (`Agent._record`): a take's start
        and stop, an amp model change. A switch is said by `event` with its
        time instead."""
        try:
            if op == "record" and args.get("action") == "start":
                self.recording = True
                self.event("take_start", stems=len(args.get("stems") or []))
            elif op == "record" and args.get("action") == "stop":
                self.recording = False
                self.event("take_stop", seconds=args.get("seconds"), problems=args.get("problems"),
                           by=args.get("by"), **({"ok": False} if args.get("ok") is False else {}))
        except Exception:  # noqa: BLE001
            pass

    def poke(self) -> None:
        """Something the Broken band shows may have changed (a child exited):
        look now rather than at the next sample."""
        try:
            if self._loop is not None and self._task is not None:
                self._loop.call_soon_threadsafe(lambda: asyncio.ensure_future(self._look_now()))
        except Exception:  # noqa: BLE001
            pass

    def lifecycle(self, command: str, *, ok: bool, seconds: float, marks: Sequence[tuple[str, float]],
                  rig: str | None, reason: str | None = None) -> None:
        """A start, stop or restart the agent ran, with its phases."""
        name = {"up": "start", "down": "stop"}.get(command, command)
        fields: dict[str, Any] = {"ok": ok, "seconds": round(seconds, 3), "phases": phases(marks)}
        if rig:
            fields["rig"] = rig
        if not ok and reason:
            fields["reason"] = reason.strip().splitlines()[-1][:300] if reason.strip() else None
        self.event(name, **fields)
        if ok and command in ("up", "restart"):
            self._started_here = True  # the next run seen is one this agent watched begin
            self.graph_changed("rig_start")

    def graph_changed(self, why: str) -> None:
        """Read the latency chain again soon (a start, a switch, a graph change)."""
        try:
            if self._loop is None:
                return
            if self._latency_task is not None and not self._latency_task.done():
                self._latency_again = why
                return
            self._latency_task = asyncio.ensure_future(self._latency(why))
        except Exception:  # noqa: BLE001
            pass

    # ------------------------------------------------------------ app hooks

    async def start(self, app: Any = None) -> None:
        try:
            self._loop = asyncio.get_running_loop()
            self._static = await asyncio.to_thread(static_facts, self.root)
            self.event("agent_start", interval_s=self.interval, **({"note": self.why_settings} if self.why_settings else {}))
            self._task = asyncio.ensure_future(self._run_loop())
        except Exception as exc:  # noqa: BLE001
            self._sampling_failed(exc)

    async def stop(self, app: Any = None) -> None:
        try:
            for task in (self._task, self._latency_task):
                if task is not None and not task.done():
                    task.cancel()
            await asyncio.gather(*(t for t in (self._task, self._latency_task) if t is not None),
                                 return_exceptions=True)
            self.event("agent_stop")
            await self._flush()
        except Exception:  # noqa: BLE001 -- the agent's stop must not fail for the log
            pass

    # ---------------------------------------------------------- the samples

    def _flush_soon(self) -> None:
        if self._loop is None:
            return
        try:
            running = asyncio.get_running_loop()
        except RuntimeError:
            running = None
        if running is not self._loop:
            self._loop.call_soon_threadsafe(self._flush_soon)
            return
        if self._flush_task is None or self._flush_task.done():
            self._flush_task = asyncio.ensure_future(self._flush(delay=0.5))

    async def _flush(self, delay: float = 0.0) -> None:
        if delay:
            await asyncio.sleep(delay)
        lines = list(self._pending)
        self._pending.clear()
        if self._lost:
            lines.insert(0, dumps({"type": "event", "t": _now_iso(), "event": "lines_lost", "count": self._lost}))
            self._lost = 0
        if lines:
            await asyncio.to_thread(self.writer.write, lines)

    async def _run_loop(self) -> None:
        while True:
            await asyncio.sleep(self.interval)
            if self.clock() < self._resume_at:
                continue
            try:
                await self._tick()
                if self._failing is not None:
                    self.say("play log: sampling again")
                self._failing, self._backoff = None, BACKOFF_FIRST
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001 -- never the agent's problem
                self._sampling_failed(exc)

    def _sampling_failed(self, exc: BaseException) -> None:
        why = f"{type(exc).__name__}: {exc}"
        if self._failing is None:
            self.say(f"play log: a sample failed ({why}). The rig and the agent are not affected; "
                     f"sampling stops for {self._backoff:g} s")
        else:
            self._backoff = min(self._backoff * 2, BACKOFF_MAX)
        self._failing = why
        self._resume_at = self.clock() + self._backoff

    async def _look_now(self) -> None:
        try:
            snap = await self.snapshot() if self.snapshot else {}
            self._note_changes(snap)
            await self._flush()
        except Exception as exc:  # noqa: BLE001
            self._sampling_failed(exc)

    def _note_changes(self, snap: Mapping[str, Any]) -> None:
        """Child exits and Broken-band faults since the last look."""
        crashed = snap.get("crashed") or []
        keys = {(c.get("name"), c.get("pid"), c.get("at")) for c in crashed if isinstance(c, Mapping)}
        if self._crash_primed:
            for record in crashed:
                if isinstance(record, Mapping) and (record.get("name"), record.get("pid"), record.get("at")) not in self._crash_seen:
                    self._queue({"type": "event", "t": _now_iso(), **exit_event(record)})
        self._crash_seen, self._crash_primed = keys, True
        if snap.get("busy"):
            return  # the page shows no Broken band while a command runs
        now = snap.get("faults")
        if isinstance(now, dict):
            for change in fault_changes(self._faults, now):
                self._queue({"type": "event", "t": _now_iso(), **change})
            self._faults = dict(now)

    async def _tick(self) -> None:
        cpu0 = time.thread_time()
        wall0 = time.perf_counter()
        snap = await self.snapshot() if self.snapshot else {}
        self._note_changes(snap)
        rig = snap.get("described") or {}
        if not rig.get("running"):
            self.take_counters()  # what came while no rig was up is not a sample's
            if self._run is not None:
                self._run, self._counts, self._signature = None, None, None
            await self._flush()
            return
        run = (rig.get("config_name"), rig.get("started_at"), rig.get("pgid"))
        if run != self._run:
            started_here, self._started_here = self._started_here, False
            fresh = self._run is not None or self.samples > 0 or started_here
            self._run = run
            # The first sample of a run an agent finds up has nothing to count
            # xruns from; a run started while this agent watched counts from 0.
            self._counts = {} if fresh else None
            self._signature = None
            self._first_of_run = True
            if not started_here:  # a start through the agent asked for its latency line already
                self.graph_changed("rig_seen" if not fresh else "rig_start")
        self.take_counters()
        loop_cpu = time.thread_time() - cpu0
        if self._sushi.get("timings_enabled") and self.timings is not None:
            # Only when someone has turned Sushi's statistics on; on a thread of
            # its own with a deadline, so a Sushi that does not answer holds up
            # nothing (not even the agent's exit: the thread is a daemon).
            try:
                snap = {**snap, "timings": await in_daemon(self.timings, SUSHI_DEADLINE)}
            except Exception as exc:  # noqa: BLE001
                snap = {**snap, "timings": {"error": f"{type(exc).__name__}: {exc}"}}
        line, extra = await asyncio.to_thread(self._compose, snap, loop_cpu, wall0)
        for e in extra:
            self._queue(e)
        self._queue(line)
        self.samples += 1
        await self._flush()

    def _compose(self, snap: Mapping[str, Any], loop_cpu: float, wall0: float) -> tuple[dict[str, Any], list]:
        """One sample and the events it implies, in a worker thread."""
        from .top import parse_pw_top

        cpu0 = time.thread_time()
        rig = snap.get("described") or {}
        now = _now_iso()
        line: dict[str, Any] = {"type": "sample", "t": now, "rig": rig.get("config_name"), "run": rig.get("started_at")}
        if snap.get("setlist"):
            line["setlist"] = snap["setlist"]
        events: list[dict[str, Any]] = []
        children = snap.get("children") or {}
        if snap.get("pw_top"):
            nodes = parse_pw_top(snap["pw_top"])
            part = load_part(nodes, children)
            counts = part.pop("counts")
            before = self._counts
            if before is not None and self._first_of_run:
                # The device's node outlives the run (its ERR is the device's
                # since it was opened): with no count for it from before this
                # run, it counts from now, not from when the device opened.
                before = {**before, **{d: counts[d] for d in part["drivers"] if d in counts and d not in before}}
            self._first_of_run = False
            deltas = xrun_deltas(before, counts)
            self._counts = counts
            line.update({k: part[k] for k in ("quantum", "rate", "block_ms", "driver")})
            if len(part["drivers"]) > 1:
                line["drivers"] = part["drivers"]
            line["load"] = part["load"]
            if part["missing"]:
                line["missing_nodes"] = part["missing"]
            total = sum(deltas.values()) if deltas is not None else None
            line["xruns"] = {"total": total, "nodes": {k: v for k, v in (deltas or {}).items() if v}}
            if total is not None and total > self.xrun_burst:
                events.append({"type": "event", "t": now, "event": "xrun_burst", "xruns": total,
                               "nodes": {k: v for k, v in deltas.items() if v}, "load": part["load"]["total"]})
            signature = graph_signature(nodes)
            if self._signature is not None and signature != self._signature:
                self._loop.call_soon_threadsafe(self.graph_changed, "graph_change")
            self._signature = signature
        else:
            line["load_error"] = snap.get("load_error") or "no pw-top sample"
        if snap.get("timings") is not None:
            line["timings"] = snap["timings"]
        named = {name: (c.get("pid") if isinstance(c, Mapping) else c) for name, c in children.items()}
        named = {("carla" if name == "amp" else name): pid for name, pid in named.items()
                 if name in ("sushi", "amp", "recorder")}
        named["agent"] = snap.get("agent_pid") or os.getpid()
        try:
            line["procs"] = self.proc.read(named)
        except Exception as exc:  # noqa: BLE001 -- /proc unreadable: said in the line
            line["procs_error"] = f"{type(exc).__name__}: {exc}"
        try:
            facts = self.sys.read()
            if facts:
                line["sys"] = facts
        except Exception as exc:  # noqa: BLE001
            line["sys_error"] = f"{type(exc).__name__}: {exc}"
        line["pages"] = snap.get("pages")
        line["http"] = self._taken_requests
        line["midi"] = self._taken_midi
        line["recording"] = self.recording
        children_cpu = _children_cpu()
        spent = None if self._children_cpu is None else round((children_cpu - self._children_cpu) * 1000, 1)
        self._children_cpu = children_cpu
        line["cost"] = {
            "cpu_ms": round((loop_cpu + time.thread_time() - cpu0) * 1000, 3),
            "wall_ms": round((time.perf_counter() - wall0) * 1000, 1),
            "pw_top": snap.get("pw_top_run"),
            "children_cpu_ms": spent,
            "last_write_ms": self.writer.write_ms,
        }
        return line, events

    async def _latency(self, why: str) -> None:
        """One `latency` line (and a `meta` line at a rig's start)."""
        while True:
            try:
                facts = await in_daemon(self.latency_facts, LATENCY_DEADLINE) if self.latency_facts else {}
                line = self._latency_line(why, facts)
                if why in ("rig_start", "rig_seen"):
                    self._queue(self._meta(why))
                self._queue(line)
                await self._flush()
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001
                self._sampling_failed(exc)
            if self._latency_again is None:
                return
            why, self._latency_again = self._latency_again, None

    def _latency_line(self, why: str, facts: Mapping[str, Any]) -> dict[str, Any]:
        sushi = facts.get("sushi") or {}
        if sushi:
            self._sushi = dict(sushi)
        if facts.get("machine"):
            self._machine = facts["machine"]
        line: dict[str, Any] = {"type": "latency", "t": _now_iso(), "why": why, "label": LABEL,
                                "rig": facts.get("rig")}
        objects = facts.get("pw_dump")
        if isinstance(objects, list):
            self._pipewire = pipewire_version(objects) or self._pipewire
            sources, sinks = role_ports(facts.get("roles") or {})
            line.update(latency_chain(objects, sources=sources, sinks=sinks, quantum=facts.get("quantum"),
                                      rate=facts.get("rate"), plugins=sushi.get("plugins") or ()))
        else:
            line["problems"] = [facts.get("pw_dump_error") or "pw-dump was not read"]
            if sushi.get("plugins"):
                line["plugins"] = sushi["plugins"]
        line["sushi_timings"] = {"enabled": sushi.get("timings_enabled"),
                                 "note": "not turned on by the log: they cost audio time"}
        if facts.get("realtime"):
            line["realtime"] = facts["realtime"]
        for key in ("unread",):
            if sushi.get(key):
                line["sushi_unread"] = sushi[key]
        return line

    def _meta(self, why: str) -> dict[str, Any]:
        static = self._static or {}
        return {
            "type": "meta", "t": _now_iso(), "why": why, "format": FORMAT,
            **static,
            "sushi": self._sushi.get("version"), "sushi_api": self._sushi.get("api"),
            "pipewire": self._pipewire,
            "machine_file": self._machine,
            "settings": {"interval_s": self.interval, "keep_days": self.writer.keep_days,
                         "max_bytes": self.writer.max_bytes, "xrun_burst": self.xrun_burst},
        }

    # what `_compose` reads from the loop's counters, taken on the loop first
    _taken_requests: dict[str, Any] = {}
    _taken_midi: int = 0

    def take_counters(self) -> None:
        """Move the request and MIDI counts since the last sample aside, on
        the loop, for `_compose` to write."""
        self._taken_requests = self.requests.take()
        self._taken_midi, self._midi = self._midi, 0


def note_direct(command: str, *, ok: bool, seconds: float, rig: str | None, direct: bool,
                env: Mapping[str, str] | None = None, directory: Path | None = None,
                say: Callable[[str], None] | None = None, root: Path | None = None) -> bool:
    """A start, stop or restart the CLI ran itself (`--direct`, or with no
    agent running), which no agent saw: one `event` line, `via` saying which
    path.
    The forked supervisor runs no log (it is the rig's group leader, and
    nothing is added to it), so a rig started this way is sampled only by an
    agent: one running already finds it up at its next sample (`rig_seen`),
    and one started later does the same. Silent unless it cannot write (the
    CLI says one line on stderr per command, which path it took). Never
    raises; True if written."""
    env = os.environ if env is None else env
    say = say or (lambda message: print(f"sushi-rig: {message}", file=sys.stderr, flush=True))
    try:
        if not settings(env)["enabled"]:
            return False
        directory = Path(directory) if directory is not None else default_dir(env)
        name = {"up": "start", "down": "stop"}.get(command, command)
        line = {"type": "event", "t": _now_iso(), "event": name, "ok": ok, "seconds": round(seconds, 3),
                "phases": [], "via": "cli --direct" if direct else "cli, no agent running"}
        if rig:
            line["rig"] = rig

        def meta() -> dict[str, Any]:
            return {"type": "meta", "t": _now_iso(), "why": "file", "format": FORMAT, **static_facts(root)}

        return Writer(directory, meta=meta, say=say).write([dumps(line)])
    except Exception:  # noqa: BLE001 -- the rig's start is never the log's to fail
        return False


async def in_daemon(fn: Callable[[], Any], timeout: float) -> Any:
    """`fn()` on a daemon thread of its own, awaited for at most `timeout`
    seconds (`asyncio.TimeoutError` past it). For what may hang on another
    process (Sushi's gRPC has no deadline in elkpy): a pool's thread stuck in
    it would hold the agent's exit, a daemon thread holds nothing."""
    loop = asyncio.get_running_loop()
    future: asyncio.Future = loop.create_future()

    def hand(settle: Callable[[], Any]) -> None:
        try:
            loop.call_soon_threadsafe(lambda: future.done() or settle())
        except RuntimeError:  # the loop has closed: nobody is waiting
            pass

    def run() -> None:
        try:
            result = fn()
        except BaseException as exc:  # noqa: BLE001 -- handed to the awaiting task
            hand(lambda: future.set_exception(exc))
            return
        hand(lambda: future.set_result(result))

    threading.Thread(target=run, name="playlog", daemon=True).start()
    return await asyncio.wait_for(future, timeout)


def _children_cpu() -> float:
    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    return usage.ru_utime + usage.ru_stime


# --------------------------------------------------------------------------- #
# Reading it back: `sushi-rig playlog`
# --------------------------------------------------------------------------- #

def read_lines(paths: Iterable[Path]) -> tuple[list[dict[str, Any]], int]:
    """Every line of `paths` that is a JSON object, and how many were not (a
    line cut short by a full disk, say). In file order."""
    lines, bad = [], 0
    for path in paths:
        try:
            text = Path(path).read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for raw in text.splitlines():
            if not raw.strip():
                continue
            try:
                value = json.loads(raw)
            except ValueError:
                bad += 1
                continue
            if isinstance(value, dict):
                lines.append(value)
            else:
                bad += 1
    return lines, bad


def epoch(stamp: Any) -> float | None:
    """A line's `t` as seconds since the epoch. Pure."""
    if not isinstance(stamp, str):
        return None
    try:
        return datetime.fromisoformat(stamp.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def sessions(lines: Sequence[dict[str, Any]], gap: float = SESSION_GAP) -> list[list[dict[str, Any]]]:
    """The lines split where two in a row are more than `gap` seconds apart,
    in time order. Pure."""
    timed = sorted((l for l in lines if epoch(l.get("t")) is not None), key=lambda l: epoch(l["t"]))
    out: list[list[dict[str, Any]]] = []
    last = None
    for line in timed:
        at = epoch(line["t"])
        if last is None or at - last > gap:
            out.append([])
        out[-1].append(line)
        last = at
    return out


def last_session(lines: Sequence[dict[str, Any]], gap: float = SESSION_GAP) -> list[dict[str, Any]]:
    """The latest session with a sample in it, or the latest at all. Pure."""
    found = sessions(lines, gap)
    for session in reversed(found):
        if any(l.get("type") == "sample" for l in session):
            return session
    return found[-1] if found else []


def _stats(values: Sequence[float]) -> dict[str, Any] | None:
    values = [v for v in values if isinstance(v, (int, float)) and not isinstance(v, bool)]
    if not values:
        return None
    return {"n": len(values), "mean": round(sum(values) / len(values), 3), "p50": round(percentile(values, 50), 3),
            "p95": round(percentile(values, 95), 3), "max": round(max(values), 3), "min": round(min(values), 3)}


def _group_of(sample: Mapping[str, Any]) -> str:
    rig = sample.get("rig") or "?"
    song = sample.get("setlist")
    if isinstance(song, Mapping) and song.get("song") is not None:
        title = song.get("title")
        return f"{song.get('name')} #{int(song['song']) + 1}{' ' + str(title) if title else ''} ({rig})"
    return str(rig)


def summarise(lines: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """What `sushi-rig playlog` prints, as data, from one session's (or one
    day's) lines. Pure."""
    samples = [l for l in lines if l.get("type") == "sample"]
    events = [l for l in lines if l.get("type") == "event"]
    latencies = [l for l in lines if l.get("type") == "latency"]
    metas = [l for l in lines if l.get("type") == "meta"]
    times = [epoch(l.get("t")) for l in lines if epoch(l.get("t")) is not None]
    interval = None
    for meta in reversed(metas):
        interval = ((meta.get("settings") or {}).get("interval_s")) or interval
        if interval:
            break
    if not interval:
        stamps = sorted(epoch(s.get("t")) for s in samples if epoch(s.get("t")) is not None)
        gaps = [b - a for a, b in zip(stamps, stamps[1:]) if b > a]
        interval = percentile(gaps, 50) if gaps else SAMPLE_INTERVAL

    def load_total(sample: Mapping[str, Any]) -> float | None:
        return ((sample.get("load") or {}).get("total"))

    def xruns(sample: Mapping[str, Any]) -> int | None:
        return ((sample.get("xruns") or {}).get("total"))

    groups: dict[str, list[dict[str, Any]]] = {}
    for sample in samples:
        groups.setdefault(_group_of(sample), []).append(sample)
    played = []
    for name, rows in groups.items():
        minutes: dict[str, list] = {}
        for row in rows:
            minutes.setdefault(str(row.get("t"))[:16], []).append(row)
        worst = None
        for minute, rs in minutes.items():
            score = (sum(xruns(r) or 0 for r in rs), max((load_total(r) or 0) for r in rs))
            if worst is None or score > worst[1]:
                worst = (minute, score)
        loads = [load_total(r) for r in rows]
        played.append({
            "what": name, "samples": len(rows), "seconds": round(len(rows) * interval),
            "load": _stats(loads), "xruns": sum(xruns(r) or 0 for r in rows),
            "xruns_unknown": sum(1 for r in rows if xruns(r) is None),
            "worst_minute": {"minute": worst[0].replace("T", " ") + " UTC", "xruns": worst[1][0],
                             "peak_load": worst[1][1]} if worst else None,
        })

    def timed(kind: str) -> dict[str, Any]:
        rows = [e for e in events if e.get("event") == kind]
        by_phase: dict[str, list[float]] = {}
        for row in rows:
            for phase in row.get("phases") or []:
                by_phase.setdefault(phase.get("phase"), []).append(phase.get("s"))
        return {"n": len(rows), "failed": sum(1 for r in rows if r.get("ok") is False),
                "seconds": _stats([r.get("seconds") for r in rows]),
                "phases": {k: _stats(v) for k, v in by_phase.items()},
                "how": dict(collections.Counter(r.get("how") for r in rows if r.get("how")))}

    sys_rows = [s.get("sys") or {} for s in samples]
    temps: dict[str, list[float]] = {}
    for row in sys_rows:
        for zone, value in (row.get("temps_c") or {}).items():
            temps.setdefault(zone, []).append(value)
    governors = collections.Counter()
    epps = collections.Counter()
    for row in sys_rows:
        governors.update(row.get("governor") or {})
        epps.update(row.get("epp") or {})
    ac = [((row.get("power") or {}).get("ac")) for row in sys_rows if "ac" in (row.get("power") or {})]
    battery = [(((row.get("power") or {}).get("battery") or {}).get("percent")) for row in sys_rows]
    throttles = [row.get("throttle_counts") for row in sys_rows if row.get("throttle_counts")]
    throttled = None
    if len(throttles) >= 2:
        throttled = {k: throttles[-1].get(k, 0) - throttles[0].get(k, 0) for k in throttles[-1]}

    def procs(name: str, key: str) -> dict[str, Any] | None:
        return _stats([((s.get("procs") or {}).get(name) or {}).get(key) for s in samples])

    routes: dict[str, dict[str, Any]] = {}
    for sample in samples:
        for route, row in (sample.get("http") or {}).items():
            entry = routes.setdefault(route, {"n": 0, "p95s": [], "p50s": []})
            entry["n"] += row.get("n") or 0
            if row.get("p95_ms") is not None:
                entry["p95s"].append(row["p95_ms"])
                entry["p50s"].append(row["p50_ms"])
    span = len(samples) * interval
    http = {route: {"n": e["n"], "per_s": round(e["n"] / span, 2) if span else None,
                    "p50_ms_median": round(percentile(e["p50s"], 50), 2) if e["p50s"] else None,
                    "p95_ms_worst": round(max(e["p95s"]), 2) if e["p95s"] else None}
            for route, e in sorted(routes.items(), key=lambda kv: -kv[1]["n"])}
    pw_top_runs = collections.Counter(((s.get("cost") or {}).get("pw_top")) for s in samples)

    latency = None
    if latencies:
        last = latencies[-1]
        latency = {k: last.get(k) for k in ("t", "why", "label", "rig", "quantum", "rate", "predicted", "plugins",
                                             "plugins_by_track", "problems", "sushi_timings", "realtime")}
        for side in ("capture", "playback"):
            node = last.get(side) or {}
            latency[side] = {"node": node.get("node"), "alsa": node.get("alsa"),
                             "frames": ((node.get(side) or {}).get("frames"))}
        latency["count"] = len(latencies)
    meta = metas[-1] if metas else {}
    return {
        "from": min(times) if times else None, "to": max(times) if times else None,
        "interval_s": interval, "samples": len(samples),
        "versions": {k: meta.get(k) for k in ("python", "elkpy", "sushi", "pipewire", "kernel", "commit")},
        "machine_file": meta.get("machine_file"),
        "played": sorted(played, key=lambda r: -r["seconds"]),
        "load": _stats([load_total(s) for s in samples]),
        "xruns": sum(xruns(s) or 0 for s in samples),
        "xrun_bursts": sum(1 for e in events if e.get("event") == "xrun_burst"),
        "starts": timed("start"), "restarts": timed("restart"), "stops": timed("stop"), "switches": timed("switch"),
        "latency": latency,
        "temps_c": {zone: _stats(values) for zone, values in sorted(temps.items())},
        "governor": dict(governors), "epp": dict(epps),
        "platform_profile": sorted({row["platform_profile"] for row in sys_rows if row.get("platform_profile")}),
        "mhz": _stats([((row.get("mhz") or {}).get("mean")) for row in sys_rows]),
        "on_ac": round(sum(1 for a in ac if a) / len(ac), 3) if ac else None,
        "battery_min": min((b for b in battery if isinstance(b, int)), default=None),
        "throttled": throttled,
        "polling": {
            "pages": _stats([s.get("pages") for s in samples]),
            "http": http,
            "agent_cpu": procs("agent", "cpu"), "sushi_cpu": procs("sushi", "cpu"),
            "carla_cpu": procs("carla", "cpu"), "pipewire_cpu": procs("pipewire", "cpu"),
            "pw_top_runs": {str(k): v for k, v in pw_top_runs.items()},
            "log_cpu_ms": _stats([((s.get("cost") or {}).get("cpu_ms")) for s in samples]),
            "children_cpu_ms": _stats([((s.get("cost") or {}).get("children_cpu_ms")) for s in samples]),
        },
        "takes": {"n": sum(1 for e in events if e.get("event") == "take_start"),
                  "seconds": round(sum(e.get("seconds") or 0 for e in events if e.get("event") == "take_stop"), 1)},
        "problems": [{k: e.get(k) for k in ("t", "state", "word")} for e in events if e.get("event") == "problem"],
        "child_exits": [{k: e.get(k) for k in ("t", "name", "returncode", "signal", "phase")}
                        for e in events if e.get("event") == "child_exit"],
        "log_trouble": [{k: e.get(k) for k in ("t", "event", "dropped", "count", "after")} for e in events
                        if e.get("event") in ("log_resumed", "lines_lost")],
    }


def _clock(stamp: float | None) -> str:
    if stamp is None:
        return "?"
    return datetime.fromtimestamp(stamp).strftime("%Y-%m-%d %H:%M")


def _dur(seconds: float | None) -> str:
    if seconds is None:
        return "?"
    seconds = int(round(seconds))
    return f"{seconds // 3600}h{seconds % 3600 // 60:02d}m" if seconds >= 3600 else f"{seconds // 60}m{seconds % 60:02d}s"


def _pct(value: float | None) -> str:
    return "—" if value is None else f"{value * 100:.0f}%"


def format_summary(summary: Mapping[str, Any]) -> str:
    """`summarise`'s answer as the text `sushi-rig playlog` prints."""
    out: list[str] = []
    add = out.append
    add(f"Play log, {_clock(summary.get('from'))} to {_clock(summary.get('to'))} (local time), "
        f"{summary.get('samples', 0)} samples every {summary.get('interval_s'):g} s")
    versions = summary.get("versions") or {}
    said = ", ".join(f"{k} {v}" for k, v in versions.items() if v and k != "commit")
    if said:
        add(f"  {said}" + (f", commit {str(versions['commit'])[:10]}" if versions.get("commit") else ""))
    machine = summary.get("machine_file")
    if isinstance(machine, Mapping):
        add(f"  machine file {machine.get('name')} (sha256 {str(machine.get('sha256'))[:12]})")
    add("")
    add("Played (per song or rig)")
    if not summary.get("played"):
        add("  no samples: no rig was up while the agent logged")
    for row in summary.get("played") or []:
        load = row.get("load") or {}
        worst = row.get("worst_minute") or {}
        unknown = f" (+{row['xruns_unknown']} sample(s) not counted)" if row.get("xruns_unknown") else ""
        add(f"  {row['what']}: {_dur(row['seconds'])}, load peak {_pct(load.get('max'))} p95 {_pct(load.get('p95'))}, "
            f"xruns {row['xruns']}{unknown}; worst minute {worst.get('minute', '—')} "
            f"({worst.get('xruns', 0)} xruns, peak {_pct(worst.get('peak_load'))})")
    load = summary.get("load") or {}
    add(f"  all: load peak {_pct(load.get('max'))}, p95 {_pct(load.get('p95'))}; xruns {summary.get('xruns', 0)}, "
        f"{summary.get('xrun_bursts', 0)} burst(s)")
    add("")
    add("Start and switch times")
    for key, word in (("starts", "start"), ("restarts", "restart"), ("switches", "switch"), ("stops", "stop")):
        row = summary.get(key) or {}
        if not row.get("n"):
            continue
        secs = row.get("seconds") or {}
        how = ", ".join(f"{k} {v}" for k, v in (row.get("how") or {}).items())
        add(f"  {word}: {row['n']}{f' ({how})' if how else ''}, median {secs.get('p50', '?')} s, "
            f"worst {secs.get('max', '?')} s" + (f", {row['failed']} failed" if row.get("failed") else ""))
        phases_said = ", ".join(f"{k} {v['p50']} s" for k, v in (row.get("phases") or {}).items() if v)
        if phases_said:
            add(f"    phases (median): {phases_said}")
    if not any((summary.get(k) or {}).get("n") for k in ("starts", "restarts", "switches", "stops")):
        add("  none in this span")
    add("")
    latency = summary.get("latency")
    add(f"Latency chain ({LABEL})")
    if not latency:
        add("  none recorded")
    else:
        q, rate = latency.get("quantum"), latency.get("rate")
        add(f"  quantum {q} @ {rate} Hz" + (f" = {1000 * q / rate:.2f} ms per block" if q and rate else ""))
        for side in ("capture", "playback"):
            node = latency.get(side) or {}
            alsa = node.get("alsa") or {}
            add(f"  {side}: {node.get('node')}: PipeWire says {node.get('frames')} frames; ALSA period "
                f"{alsa.get('period_size')} x {alsa.get('period_num')}, headroom {alsa.get('headroom')}")
        predicted = latency.get("predicted") or {}
        if predicted.get("frames") is not None:
            add(f"  round trip as reported: {predicted['frames']} frames = {predicted.get('ms')} ms"
                + (f"; from the settings {predicted.get('from_settings')} = {predicted.get('from_settings_frames')}"
                   if predicted.get("from_settings") else ""))
            add(f"    excludes {predicted.get('excludes')}")
        for track, value in (predicted.get("voices") or {}).items():
            add(f"  track {track} with its plugins' declared latency: {value['frames']} frames = {value['ms']} ms")
        for plugin in latency.get("plugins") or []:
            add(f"  plugin {plugin.get('track')}/{plugin.get('processor')} declares {plugin.get('frames')} frames")
        timings = latency.get("sushi_timings") or {}
        add(f"  Sushi's timing statistics: {'on' if timings.get('enabled') else 'off' if timings.get('enabled') is False else 'not read'}")
        for problem in latency.get("problems") or []:
            add(f"  could not: {problem}")
    add("")
    add("Machine")
    temps = summary.get("temps_c") or {}
    if temps:
        add("  temperatures: " + ", ".join(f"{z} {v['min']}-{v['max']} °C" for z, v in temps.items() if v))
    if summary.get("governor"):
        add("  governor: " + ", ".join(f"{k} ({v} CPU-samples)" for k, v in summary["governor"].items()))
    if summary.get("epp"):
        add("  EPP: " + ", ".join(f"{k} ({v})" for k, v in summary["epp"].items()))
    if summary.get("platform_profile"):
        add("  platform profile: " + ", ".join(summary["platform_profile"]))
    mhz = summary.get("mhz")
    if mhz:
        add(f"  mean CPU clock {mhz['min']:.0f}-{mhz['max']:.0f} MHz (median {mhz['p50']:.0f})")
    if summary.get("on_ac") is not None:
        add(f"  on mains {summary['on_ac'] * 100:.0f}% of samples"
            + (f"; battery down to {summary['battery_min']}%" if summary.get("battery_min") is not None else ""))
    if summary.get("throttled"):
        add("  thermal throttling during the span: " + ", ".join(f"{k} +{v}" for k, v in summary["throttled"].items()))
    if not (temps or summary.get("governor") or mhz):
        add("  nothing could be read from /sys")
    add("")
    polling = summary.get("polling") or {}
    add("Polling cost")
    pages = polling.get("pages") or {}
    add(f"  pages open: up to {pages.get('max', 0)}")
    for route, row in list((polling.get("http") or {}).items())[:8]:
        add(f"  {route}: {row['n']} ({row['per_s']}/s), median {row['p50_ms_median']} ms, worst p95 {row['p95_ms_worst']} ms")
    for name in ("agent", "sushi", "carla", "pipewire"):
        cpu = polling.get(f"{name}_cpu")
        if cpu:
            add(f"  {name} CPU: mean {cpu['mean']:.1f}%, worst {cpu['max']:.1f}% of one core")
    runs = polling.get("pw_top_runs") or {}
    if runs:
        add("  pw-top samples: " + ", ".join(f"{k} {v}" for k, v in runs.items()))
    log_cost = polling.get("log_cpu_ms")
    if log_cost:
        add(f"  this log's own work: mean {log_cost['mean']} ms CPU a sample, worst {log_cost['max']} ms")
    add("")
    add("Events")
    takes = summary.get("takes") or {}
    add(f"  takes: {takes.get('n', 0)}, {takes.get('seconds', 0)} s recorded")
    for row in summary.get("child_exits") or []:
        add(f"  {row.get('t')}: {row.get('name')} exited ({row.get('signal') or row.get('returncode')}, {row.get('phase')})")
    for row in summary.get("problems") or []:
        add(f"  {row.get('t')}: {row.get('state')}: {row.get('word')}")
    for row in summary.get("log_trouble") or []:
        add(f"  {row.get('t')}: the log lost lines ({row.get('dropped') or row.get('count')}): {row.get('after') or ''}")
    return "\n".join(out) + "\n"


def choose(directory: Path, day: str | None = None) -> tuple[list[Path], list[dict[str, Any]], int]:
    """`(files, lines, unreadable)`: `day`'s file (`YYYY-MM-DD`) and its
    lines, or, with no day, the last session's, which may begin the day
    before."""
    files = day_files(directory)
    if day is not None:
        chosen = [p for d, p in files if d == day]
        lines, bad = read_lines(chosen)
        return chosen, lines, bad
    if not files:
        return [], [], 0
    chosen = [p for _, p in files[-2:]]
    lines, bad = read_lines(chosen)
    session = last_session(lines)
    days = {str(datetime.fromtimestamp(epoch(l["t"])).date()) for l in session if epoch(l.get("t")) is not None}
    used = [p for d, p in files if d in days] or chosen[-1:]
    return used, session, bad


def bundle(files: Sequence[Path], summary_text: str, summary: Mapping[str, Any], out: Path) -> Path:
    """One `.tar.gz` of `files` and the summary (text and JSON), at `out`."""
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    stem = out.name[:-len(".tar.gz")] if out.name.endswith(".tar.gz") else out.stem
    with tarfile.open(out, "w:gz", compresslevel=9) as tar:
        for path in files:
            tar.add(str(path), arcname=f"{stem}/{Path(path).name}")
        for name, text in (("summary.txt", summary_text), ("summary.json", json.dumps(summary, indent=1, default=repr))):
            data = text.encode("utf-8")
            info = tarfile.TarInfo(f"{stem}/{name}")
            info.size = len(data)
            info.mtime = int(time.time())
            tar.addfile(info, io.BytesIO(data))
    return out


def main(day: str | None, *, make_bundle: bool = False, out: Path | None = None,
         directory: Path | None = None, as_json: bool = False) -> int:
    """`sushi-rig playlog [DAY] [--bundle [-o OUT]] [--json]`."""
    directory = Path(directory) if directory else default_dir()
    if day is not None:
        try:
            date.fromisoformat(day)
        except ValueError:
            print(f"sushi-rig playlog: {day!r} is not a day: give it as YYYY-MM-DD", file=sys.stderr)
            return 2
    files, lines, bad = choose(directory, day)
    if not files:
        where = f"for {day}" if day else "at all"
        print(f"sushi-rig playlog: no play log {where} in {directory}", file=sys.stderr)
        return 1
    summary = summarise(lines)
    if bad:
        summary["unreadable_lines"] = bad
    text = format_summary(summary) + (f"\n{bad} line(s) could not be read.\n" if bad else "")
    print(json.dumps(summary, indent=1, default=repr) if as_json else text, end="" if not as_json else "\n")
    if make_bundle:
        label = day or (datetime.fromtimestamp(summary["from"]).strftime("%Y-%m-%d-%H%M") if summary.get("from") else "log")
        target = Path(out) if out else directory / "bundles" / f"sushi-rig-playlog-{label}.tar.gz"
        bundle(files, text, summary, target)
        size = target.stat().st_size
        print(f"\nBundle: {target} ({size / 1024:.0f} KB)")
    return 0
