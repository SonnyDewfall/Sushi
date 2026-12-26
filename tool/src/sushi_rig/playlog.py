"""The play log: what the rig did while it was played, kept on disk.

The owner asked for latency figures and more telemetry "the next time I
play", on a laptop nobody else reaches. So the agent records by itself while a
rig is up, and leaves files the owner can send back (`sushi-rig playlog
--bundle`). docs/reference/agent.md, "The play log", is the reader's account.

**Where.** `$XDG_STATE_HOME/sushi-rig/playlogs/YYYY-MM-DD.jsonl`
(`~/.local/state/...` without it), one file per local day; thirty days, held
under `MAX_BYTES` together, the oldest going first.

**What.** One JSON object a line, by `type`: `sample` every `SAMPLE_INTERVAL`
s while a rig is up; `latency` after a start or a graph change, once a pw-top
sample has given the graph's granted quantum; `sys`, the firmware's readings
(mains, battery, ACPI thermal zones), at a run's start and end, at an xrun
burst and every `SLOW_SYS_EVERY` s; `event`; and `meta`, versions.

**What it costs, and must not.** No process is left running and no client
joins the graph. pw-top (and with it PipeWire's profiler) is run by the log
itself at most every `PW_TOP_OWN_EVERY` s; a run a page made is used when
there is one. Per sample only cheap files are read (/proc for known pids,
cpufreq, the CPU's hwmon temperature); the ones that go through ACPI or the
embedded controller, which can stall a CPU where a realtime thread cannot
pre-empt it, are read on the slow schedule only. A failure of the log is said
once and backed off from; nothing it does is the rig's or the agent's problem.

**Private by construction.** No machine file's name (they are named after the
host), and the home folder (as `~`), the host's names (as `<host>`) and the
login's names (as `<user>`) are taken out of every value written and every
file bundled (`Scrubber`).
"""

from __future__ import annotations

import ast
import asyncio
import collections
import functools
import hashlib
import io
import json
import os
import platform
import re
import resource
import socket
import sys
import tarfile
import threading
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Sequence

SAMPLE_INTERVAL = 10.0
# The log's own pw-top run, at most this often. ERR counts are cumulative, so
# xruns since the last run stay exact; the load is a snapshot this far apart.
PW_TOP_OWN_EVERY = 60.0
# The firmware's readings (ACPI/EC): periodically at most this often, and at
# an xrun burst at most every SLOW_SYS_BURST_GAP.
SLOW_SYS_EVERY = 300.0
SLOW_SYS_BURST_GAP = 60.0
KEEP_DAYS = 30
MAX_BYTES = 50 * 1024 * 1024
STOP_WAIT = 10.0  # seconds `PlayLog.stop` waits for the log's writes before it gives them up
XRUN_BURST = 3  # more of the rig's xruns than this between two pw-top runs is a burst
BACKOFF_FIRST = 60.0
BACKOFF_MAX = 900.0
QUEUE_MAX = 2000
SESSION_GAP = 15 * 60.0
LATENCY_DEADLINE = 20.0

ENV_OFF = "SUSHI_RIG_PLAY_LOG"            # "0", "off", "no" or "false": no play log
ENV_INTERVAL = "SUSHI_RIG_PLAY_LOG_INTERVAL"
ENV_DIR = "SUSHI_RIG_PLAY_LOG_DIR"

FORMAT = 2
LABEL = "reported, not measured"
FILE_NAME = re.compile(r"^(\d{4}-\d{2}-\d{2})\.jsonl$")


def settings(env: Mapping[str, str], off: bool = False, interval: float | None = None) -> dict[str, Any]:
    """`{"enabled", "interval", "why"}` from `--no-play-log` (`off`),
    `--play-log-interval` and the environment. Pure."""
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


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def dumps(line: Mapping[str, Any]) -> str:
    """One compact line. Never raises: what JSON cannot hold is its repr."""
    return json.dumps(line, separators=(",", ":"), ensure_ascii=False, default=repr)


# --------------------------------------------------------------------------- #
# Privacy
# --------------------------------------------------------------------------- #

# Names a host may share with what the log writes about: the rig's processes
# and PipeWire's own nodes. A host named one of these is not taken out, or the
# log would lose its own words ("<host>.bin"); `Scrubber.keep` adds the nodes
# pw-top lists.
NOT_HOST_NAMES = frozenset({
    "sushi", "sushi.bin", "sushi-rig", "carla", "carla-rack", "nam", "neural amp modeler", "pipewire",
    "pipewire-pulse", "wireplumber", "qpwgraph", "recorder", "agent", "python", "python3",
    "dummy-driver", "freewheel-driver", "midi-bridge"})


def login_names() -> frozenset[str]:
    """This process's login names: its user's, and `USER` and `LOGNAME`. A
    desktop may name itself by one in what logind lists (GNOME's gsd-power
    did on the laptop, #349), and a login name may be its owner's."""
    names = {os.environ.get("USER"), os.environ.get("LOGNAME")}
    try:
        import pwd

        names.add(pwd.getpwuid(os.getuid()).pw_name)
    except (ImportError, KeyError):
        pass
    return frozenset(n for n in names if n)


# Login names that are nobody's own, or the placeholders themselves: a login
# `user` or `host` would take the word out of `<user>` and `<host>` again on a
# bundle's second pass. Never a host's name either.
NOT_USER_NAMES = frozenset({"root", "user", "host"})

# Maps whose keys are data (a process's, node's or track's names), not the
# log's own words: their keys are scrubbed as values are. Every other key is
# the log's (`rig`, `why`, `max`) and keeps its login-sized words (#381's
# review: a login `rig` wrote `<user>` for the key `rig`).
DATA_KEYED = frozenset({"children", "tracks", "plugins_by_track", "nodes", "procs", "scheduling", "http"})


@functools.cache
def log_words() -> frozenset[str]:
    """The words the log's keys and values are made of: each word of this
    module's string constants (not its docstrings), any case, so `rig`,
    `why`, `max`, `rig_seen`'s `seen`. A login that is one of them is not
    taken out (`Scrubber.add_users`): it would take the log's own words with
    it. Read from this module's source once; without it, the names of
    `NOT_HOST_NAMES` alone."""
    words = {w for name in NOT_HOST_NAMES for w in re.findall(r"[a-z0-9]+", name)}
    try:
        tree = ast.parse(Path(__file__).read_text(encoding="utf-8"))
    except (OSError, SyntaxError, ValueError):
        return frozenset(words)
    docs = {id(node.value) for node in ast.walk(tree)
            if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)}
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docs:
            words |= {w.casefold() for w in re.findall(r"[A-Za-z0-9]+", node.value)}
    return frozenset(words)


class Scrubber:
    """Takes the home folder (to `~`), the host's names (to `<host>`, any
    case) and the login's names (to `<user>`, any case) out of text. Machine
    files are named after the host, and a host's or login's name may be its
    owner's. A name is taken out only as a whole token (not inside a longer
    word; for a login, not joined to one by `_` either),
    never when it is a process's or node's name the log writes about
    (`NOT_HOST_NAMES`, `keep`), and never when it is shorter than four
    letters for a host or three for a login, so a name cannot mangle the
    log's own words. A login that is one of those words (`log_words`), all
    digits, or a placeholder (`NOT_USER_NAMES`) is not taken out at all. A
    key is the log's own word and loses only the home folder and the host,
    except in a map of names (`DATA_KEYED`). Scrubbing twice is scrubbing
    once."""

    def __init__(self, home: str | None = None, hosts: Iterable[str] = (), users: Iterable[str] = ()) -> None:
        self.home = str(home).rstrip("/") if home and str(home).rstrip("/") else None
        self._names: set[str] = set()
        self._users: set[str] = set()
        self._kept: set[str] = set(NOT_HOST_NAMES)
        self._host: re.Pattern | None = None
        self._user: re.Pattern | None = None
        self.add(*hosts)
        self.add_users(*users)

    @classmethod
    def here(cls) -> "Scrubber":
        names = {socket.gethostname(), os.uname().nodename}
        names |= {n.split(".")[0] for n in names}
        return cls(os.environ.get("HOME") or str(Path.home()), names, login_names())

    def add(self, *names: str | None) -> None:
        self._names |= {n for n in names
                        if isinstance(n, str) and len(n) >= 4 and n.casefold() not in NOT_USER_NAMES}
        self._compile()

    def add_users(self, *names: str | None) -> None:
        self._users |= {n for n in names
                        if isinstance(n, str) and len(n) >= 3 and not n.isdigit()
                        and n.casefold() not in NOT_USER_NAMES and n.casefold() not in log_words()}
        self._compile()

    def keep(self, *names: str | None) -> None:
        """Names never taken out: the nodes and processes the log writes of."""
        new = {n.casefold() for n in names if isinstance(n, str)} - self._kept
        if new:
            self._kept |= new
            self._compile()

    def _compile(self) -> None:
        self._host = self._pattern(self._names, "A-Za-z0-9")
        # A login's edges also take in `_`: `rig_seen` is one of the log's
        # words, and so is anything joined to one by `_`.
        self._user = self._pattern(self._users, "A-Za-z0-9_")

    def _pattern(self, names: set[str], inside: str) -> re.Pattern | None:
        ordered = sorted((n for n in names if n.casefold() not in self._kept), key=len, reverse=True)
        return (re.compile(f"(?<![{inside}])(?:" + "|".join(map(re.escape, ordered)) + f")(?![{inside}])", re.I)
                if ordered else None)

    def text(self, text: str, *, users: bool = True) -> str:
        if self.home:
            text = text.replace(self.home, "~")
        if self._host:  # first: a host named after its owner goes whole
            text = self._host.sub("<host>", text)
        return self._user.sub("<user>", text) if self._user and users else text

    def value(self, value: Any, *, names: bool = False) -> Any:
        """`value` scrubbed; `names` when it is a map of names (`DATA_KEYED`)."""
        if isinstance(value, str):
            return self.text(value)
        if isinstance(value, Mapping):
            return {self.text(str(k), users=names): self.value(v, names=str(k) in DATA_KEYED)
                    for k, v in value.items()}
        if isinstance(value, (list, tuple)):
            return [self.value(v) for v in value]
        if value is None or isinstance(value, (bool, int, float)):
            return value
        try:  # what JSON cannot hold is written as its repr (`dumps`): scrubbed as that
            return self.text(repr(value))
        except Exception:  # noqa: BLE001
            return "<unprintable>"


# --------------------------------------------------------------------------- #
# /proc: the rig's processes, resolved once at a run's start
# --------------------------------------------------------------------------- #

POLICIES = {0: "other", 1: "fifo", 2: "rr", 3: "batch", 5: "idle", 6: "deadline"}


def parse_proc_stat(text: str) -> dict[str, Any] | None:
    """The fields of `/proc/<pid>/stat` this log uses, counted from after the
    name's last `)` (a name may hold both). None for what is not one. Pure."""
    end, start = text.rfind(")"), text.find("(")
    if end < 0 or start < 0:
        return None
    rest = text[end + 2:].split()  # rest[n - 3] is field n
    try:
        return {"comm": text[start + 1:end], "state": rest[0], "ppid": int(rest[1]), "ticks": int(rest[11]) + int(rest[12]),
                "threads": int(rest[17]), "start": int(rest[19]), "rss_pages": int(rest[21]),
                **({"policy": int(rest[38]), "rt_priority": int(rest[37])} if len(rest) > 38 else {})}
    except (IndexError, ValueError):
        return None


def cpu_percent(before_ticks: int, after_ticks: int, seconds: float, ticks_per_second: int) -> float | None:
    """CPU time between two readings as a percentage of one core. Pure."""
    if seconds <= 0 or after_ticks < before_ticks:
        return None
    return round(100.0 * (after_ticks - before_ticks) / ticks_per_second / seconds, 2)


def scheduling_summary(threads: Sequence[tuple[int, int]]) -> dict[str, Any]:
    """`{"threads", "policies", "max_rt_priority"}` of `(policy, rt_priority)`
    pairs: whether the audio threads are SCHED_FIFO. Pure."""
    policies = collections.Counter(POLICIES.get(p, str(p)) for p, _ in threads)
    rt = [prio for policy, prio in threads if policy in (1, 2)]
    return {"threads": len(threads), "policies": dict(policies), "max_rt_priority": max(rt) if rt else None}


class ProcReader:
    """CPU% and RSS of the rig's processes. `resolve`, at a run's start only,
    looks over /proc once: each child with its descendants (Sushi's recorded
    pid is the AppImage's wrapper, and `sushi.bin` its child) and PipeWire by
    name. `read`, each sample, reads those pids and no others."""

    def __init__(self, root: Path = Path("/proc"), clock: Callable[[], float] = time.monotonic) -> None:
        self.root, self.clock = Path(root), clock
        self.hz = _sysconf("SC_CLK_TCK", 100)
        self.page = _sysconf("SC_PAGE_SIZE", 4096)
        self.known: dict[str, list[int]] = {}
        self._last: dict[str, tuple[tuple, int, float]] = {}

    def _stat(self, pid: int) -> dict[str, Any] | None:
        try:
            return parse_proc_stat((self.root / str(pid) / "stat").read_text())
        except (OSError, UnicodeDecodeError):
            return None

    def resolve(self, named: Mapping[str, Any]) -> dict[str, list[int]]:
        parents: dict[int, list[int]] = {}
        pipewire = None
        try:
            entries = os.listdir(self.root)
        except OSError:
            entries = []
        for entry in entries:
            stat = self._stat(int(entry)) if entry.isdigit() else None
            if stat is not None:
                parents.setdefault(stat["ppid"], []).append(int(entry))
                if stat["comm"] == "pipewire" and pipewire is None:
                    pipewire = int(entry)
        known: dict[str, list[int]] = {}
        for name, pid in named.items():
            if not isinstance(pid, int) or pid <= 0:
                continue
            found, todo = [pid], [pid]
            while todo:
                for kid in parents.get(todo.pop(), []):
                    if kid not in found:
                        found.append(kid)
                        todo.append(kid)
            known[name] = found
        if pipewire is not None:
            known["pipewire"] = [pipewire]
        self.known, self._last = known, {}
        return known

    def read(self, extra: Mapping[str, int] | None = None) -> dict[str, dict[str, Any]]:
        groups = {**self.known, **{k: [v] for k, v in (extra or {}).items() if isinstance(v, int) and v > 0}}
        out: dict[str, dict[str, Any]] = {}
        seen: dict[str, tuple[tuple, int, float]] = {}
        now = self.clock()
        for name, pids in groups.items():
            stats = [(pid, s) for pid in pids if (s := self._stat(pid)) is not None]
            if not stats:
                continue
            ticks = sum(s["ticks"] for _, s in stats)
            identity = tuple((pid, s["start"]) for pid, s in stats)
            before = self._last.get(name)
            cpu = cpu_percent(before[1], ticks, now - before[2], self.hz) if before and before[0] == identity else None
            seen[name] = (identity, ticks, now)
            out[name] = {"pid": pids[0], "cpu": cpu, "threads": sum(s["threads"] for _, s in stats),
                         "rss_mb": round(sum(s["rss_pages"] for _, s in stats) * self.page / 1048576, 1)}
        self._last = seen
        return out

    def scheduling(self, pids: Sequence[int]) -> dict[str, Any]:
        threads = []
        for pid in pids:
            try:
                tasks = list((self.root / str(pid) / "task").glob("*/stat"))
            except OSError:
                continue
            for task in tasks:
                try:
                    stat = parse_proc_stat(task.read_text())
                except (OSError, UnicodeDecodeError):
                    continue
                if stat is not None and "policy" in stat:
                    threads.append((stat["policy"], stat["rt_priority"]))
        return scheduling_summary(threads)


def _sysconf(name: str, default: int) -> int:
    try:
        return os.sysconf(name)
    except (ValueError, OSError, AttributeError):
        return default


# --------------------------------------------------------------------------- #
# /sys: cheap each sample; the firmware's on the slow schedule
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


def mhz_summary(khz: Iterable[int | None]) -> dict[str, float] | None:
    """`{"min", "mean", "max"}` in MHz from each CPU's kHz. Pure."""
    values = [v / 1000 for v in khz if isinstance(v, int) and v > 0]
    if not values:
        return None
    return {"min": round(min(values)), "mean": round(sum(values) / len(values)), "max": round(max(values))}


# The CPU's own sensor drivers (an MSR or an SMN read, no firmware).
CPU_HWMON = ("coretemp", "k10temp", "zenpower")


class SysReader:
    """Per sample, only what costs no firmware call: each CPU's governor and
    clock (cpufreq) and the CPU package's temperature from its hwmon driver.
    What exists is listed once, and again every ten minutes."""

    RELIST = 600.0

    def __init__(self, root: Path = Path("/sys"), clock: Callable[[], float] = time.monotonic) -> None:
        self.root, self.clock = Path(root), clock
        self._listed_at: float | None = None
        self._cpus: list[Path] = []
        self._sensor: Path | None = None

    def _list(self) -> None:
        if self._listed_at is not None and self.clock() - self._listed_at < self.RELIST:
            return
        cpu = self.root / "devices" / "system" / "cpu"
        self._cpus = sorted((p for p in _glob(cpu, "cpu[0-9]*") if p.name[3:].isdigit()), key=lambda p: int(p.name[3:]))
        self._sensor = None
        for hwmon in sorted(_glob(self.root / "class" / "hwmon", "hwmon*")):
            if _read(hwmon / "name") in CPU_HWMON:
                inputs = sorted(_glob(hwmon, "temp*_input"))
                labelled = [p for p in inputs if (_read(p.with_name(p.name.replace("_input", "_label"))) or "")
                            .startswith(("Package", "Tctl", "Tdie"))]
                self._sensor = (labelled or inputs or [None])[0]
                break
        self._listed_at = self.clock()

    def read(self) -> dict[str, Any]:
        self._list()
        out: dict[str, Any] = {}
        governors = collections.Counter(g for c in self._cpus if (g := _read(c / "cpufreq" / "scaling_governor")))
        if governors:
            out["governor"] = dict(governors)
        mhz = mhz_summary(_int(_read(c / "cpufreq" / "scaling_cur_freq")) for c in self._cpus)
        if mhz:
            out["mhz"] = mhz
        temp = _int(_read(self._sensor)) if self._sensor is not None else None
        if temp is not None:
            out["cpu_temp_c"] = round(temp / 1000, 1)
        return out


def _glob(path: Path, pattern: str) -> list[Path]:
    try:
        return list(path.glob(pattern))
    except OSError:
        return []


class SlowSys:
    """What goes through ACPI or the embedded controller, which can hold a CPU
    for milliseconds: mains, the battery's charge and state, the ACPI thermal
    zones. Read on `SlowSchedule` only, never each sample."""

    def __init__(self, root: Path = Path("/sys")) -> None:
        self.root = Path(root)

    def read(self) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for supply in sorted(_glob(self.root / "class" / "power_supply", "*")):
            kind = _read(supply / "type")
            if kind == "Mains" and (online := _read(supply / "online")) is not None:
                out["ac"] = out.get("ac", False) or online == "1"
            elif kind == "Battery" and "battery" not in out:
                battery = {k: v for k, v in (("percent", _int(_read(supply / "capacity"))),
                                             ("status", _read(supply / "status"))) if v is not None}
                if battery:
                    out["battery"] = battery
        temps: dict[str, float] = {}
        for zone in sorted(_glob(self.root / "class" / "thermal", "thermal_zone*")):
            kind, value = _read(zone / "type"), _int(_read(zone / "temp"))
            if kind and value is not None:
                name, n = kind, 1
                while name in temps:
                    name, n = f"{kind}.{n}", n + 1
                temps[name] = round(value / 1000, 1)
        if temps:
            out["acpi_temps_c"] = temps
        return out


class SlowSchedule:
    """When `SlowSys` may be read: always at a run's start and end, at an xrun
    burst no more than every `burst_gap` s, otherwise every `every` s. Pure
    but for its memory of the last reads."""

    def __init__(self, every: float = SLOW_SYS_EVERY, burst_gap: float = SLOW_SYS_BURST_GAP) -> None:
        self.every, self.burst_gap = every, burst_gap
        self._last: float | None = None
        self._last_burst: float | None = None

    def due(self, now: float, why: str) -> bool:
        if why in ("rig_start", "rig_stop"):
            return True
        if why == "xrun_burst":
            return self._last_burst is None or now - self._last_burst >= self.burst_gap
        return self._last is None or now - self._last >= self.every

    def done(self, now: float, why: str) -> None:
        self._last = now
        if why == "xrun_burst":
            self._last_burst = now


# --------------------------------------------------------------------------- #
# pw-top: load and xruns
# --------------------------------------------------------------------------- #

def xrun_deltas(before: Mapping[str, int] | None, now: Mapping[str, int]) -> dict[str, int] | None:
    """Xruns per node since the last pw-top run, from cumulative ERR counts.
    None with nothing to count from; a node new since counts whole, one whose
    count went down was made again. Pure."""
    if before is None:
        return None
    return {name: count if (was := before.get(name)) is None or count < was else count - was
            for name, count in now.items()}


def load_part(nodes: list[dict[str, Any]], children: Mapping[str, Any] | None) -> dict[str, Any]:
    """The rig's load and xrun counts from `top.parse_pw_top`'s nodes, as the
    page's LOAD and XRUNS tiles read them (`top.load_report`), and apart from
    them the device's: the driver Sushi runs under, whose count is the
    interface's since it was opened. Pure."""
    from .top import load_report

    report = load_report(nodes, dict(children) if children else None)
    driver = report["budget"]["driver"]
    device = next((n["xruns"] for n in nodes if n["name"] == driver and n.get("is_driver")), None) if driver else None
    return {
        "quantum": report["budget"]["quantum"], "rate": report["budget"]["rate"],
        "block_ms": report["budget"]["block_ms"], "driver": driver, "drivers": report["drivers"],
        "load": {"total": report["total_load"],
                 "nodes": {n["name"]: {"load": n["load"], "busy_ms": n["busy_ms"]} for n in report["nodes"]}},
        "missing": report["missing"],
        "counts": {n["name"]: n["xruns"] for n in report["nodes"]},
        "device": device,
    }


def graph_signature(nodes: list[dict[str, Any]]) -> tuple:
    """Every node pw-top lists with its driver, quantum and rate. Pure."""
    return tuple(sorted((n["name"], n.get("driver") or "", str(n.get("driver_quantum")), str(n.get("driver_rate")))
                        for n in nodes))


def percentile(values: Sequence[float], p: float) -> float | None:
    """Linear interpolation between closest ranks (numpy's default). Pure."""
    if not values:
        return None
    ordered = sorted(values)
    rank = (len(ordered) - 1) * p / 100.0
    low = int(rank)
    high = min(low + 1, len(ordered) - 1)
    return float(ordered[low] + (ordered[high] - ordered[low]) * (rank - low))


class RouteCounts:
    """Requests per route since the last `take`: a count and the handlers'
    total time. The agent names only its registered routes; anything else is
    "other", so the keys are bounded."""

    def __init__(self) -> None:
        self._counts: dict[str, list[float]] = {}

    def add(self, route: str, ms: float | None) -> None:
        entry = self._counts.setdefault(route, [0, 0.0])
        entry[0] += 1
        entry[1] += ms or 0.0

    def take(self) -> dict[str, dict[str, Any]]:
        counts, self._counts = self._counts, {}
        return {route: {"n": int(n), "ms": round(ms, 1)} for route, (n, ms) in sorted(counts.items())}


def exit_event(record: Mapping[str, Any]) -> dict[str, Any]:
    """A child's exit, from the supervisor's record, without its log's path."""
    keep = ("name", "pid", "returncode", "signal", "phase", "at", "means")
    return {"event": "child_exit", **{k: record.get(k) for k in keep if record.get(k) is not None}}


# --------------------------------------------------------------------------- #
# Phases of a start or a stop, from the supervisor's marks
# --------------------------------------------------------------------------- #

_PHASES = (("preparing", "prepare"), ("starting qpwgraph", "qpwgraph"), ("waiting for sushi", "sushi_up"),
           ("keeping qpwgraph", "qpwgraph_kept"),
           ("checking the patchbay", "links"), ("restoring the amp", "amp_knobs"),
           # A channel's own amp (#128): one phase for all, not one per name.
           ("restoring the knobs of channel", "channel_amp_knobs"),
           ("checking each channel amp", "channel_amps_checked"), ("stopping", "stop"))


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
    """`[{"phase", "s"}]`: each mark lasts until the next; "end" closes. Pure."""
    return [{"phase": phase_name(doing), "s": round(max(0.0, until - at), 3)}
            for (doing, at), (_, until) in zip(marks, marks[1:]) if doing != "end"]


# --------------------------------------------------------------------------- #
# The latency chain, from pw-dump (read-only)
# --------------------------------------------------------------------------- #

NODE, PORT, LINK, CORE, METADATA = ("PipeWire:Interface:Node", "PipeWire:Interface:Port", "PipeWire:Interface:Link",
                                    "PipeWire:Interface:Core", "PipeWire:Interface:Metadata")


def latency_frames(param: Mapping[str, Any] | None, quantum: int | None, rate: int | None) -> dict[str, Any] | None:
    """One `Latency` param (a multiple of the quantum, frames, and ns) in
    frames at `quantum` and `rate`; frames None where a part cannot be. Pure."""
    if not isinstance(param, Mapping):
        return None

    def total(q: float, r: float, ns: float) -> float | None:
        if (q and not quantum) or (ns and not rate):
            return None
        return round(q * (quantum or 0) + r + (ns * rate / 1e9 if ns else 0), 2)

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
    return next(((o.get("info") or {}).get("version") for o in objects if o.get("type") == CORE), None)


def _alsa(props: Mapping[str, Any]) -> dict[str, Any]:
    keys = {"api.alsa.period-size": "period_size", "api.alsa.period-num": "period_num",
            "api.alsa.headroom": "headroom", "api.alsa.disable-batch": "disable_batch",
            "node.max-latency": "max_latency", "latency.internal.rate": "internal_rate",
            "latency.internal.ns": "internal_ns"}
    return {name: props[key] for key, name in keys.items() if key in props}


def _number(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)) and value > 0:
        return int(value)
    if isinstance(value, str) and value.strip().isdigit() and int(value) > 0:
        return int(value)
    return None


def latency_chain(objects: Sequence[Mapping[str, Any]], *, sources: Sequence[str], sinks: Sequence[str],
                  quantum: int | None = None, rate: int | None = None,
                  plugins: Sequence[Mapping[str, Any]] = ()) -> dict[str, Any]:
    """The chain from the first of `sources` (port aliases, the guitar's
    first) to the first of `sinks` (the monitors) as PipeWire reports it in
    pw-dump's `objects`, and the round trip it predicts. Pure.

    `quantum` and `rate` are the granted ones when given (pw-top's); without
    them, Sushi's node's forced quantum and the graph's settings, the
    requested ones. `predicted` is PipeWire's capture plus playback latency,
    with 2 x Q + the ALSA headrooms as a cross-check, and per track the
    plugins' declared latency added (Sushi does not compensate). Neither holds
    the converters or USB."""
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
                if props(port).get("port.alias") == alias and props(port).get("port.direction") == direction:
                    return port
        return None

    def port_view(port: Mapping[str, Any]) -> dict[str, Any]:
        p = props(port)
        return {"port": p.get("port.alias") or p.get("port.name"),
                "capture": latency_frames(_latency_params(port, "Output"), quantum, rate),
                "playback": latency_frames(_latency_params(port, "Input"), quantum, rate)}

    def node_view(node_id: Any) -> dict[str, Any]:
        p = props(nodes.get(node_id))
        out: dict[str, Any] = {"node": p.get("node.name"), "id": node_id}
        if (alsa := _alsa(p)):
            out["alsa"] = alsa
        if p.get("node.force-quantum"):
            out["force_quantum"] = p.get("node.force-quantum")
        return out

    capture_port, playback_port = find(sources, "out"), find(sinks, "in")
    if capture_port is None:
        problems.append(f"no capture port with the alias {', '.join(map(repr, sources)) or '(none named)'}")
    if playback_port is None:
        problems.append(f"no playback port with the alias {', '.join(map(repr, sinks)) or '(none named)'}")

    path: list[dict[str, Any]] = []
    if capture_port is not None and playback_port is not None:
        start, goal = props(capture_port).get("node.id"), props(playback_port).get("node.id")
        parents: dict[Any, Any] = {start: None}
        queue = collections.deque([start])
        while queue and goal not in parents:
            at = queue.popleft()
            for link in links:
                if link.get("output-node-id") != at or (at == start and link.get("output-port-id") != capture_port.get("id")):
                    continue
                if (nxt := link.get("input-node-id")) not in parents:
                    parents[nxt] = at
                    queue.append(nxt)
        if goal in parents:
            chain, at = [], goal
            while at is not None:
                chain.append(at)
                at = parents[at]
            chain.reverse()
            first: dict[tuple, Mapping[str, Any]] = {}
            for link in links:  # the first link between two nodes names their ports
                first.setdefault((link.get("output-node-id"), link.get("input-node-id")), link)
            for i, node_id in enumerate(chain):
                hop = node_view(node_id)
                if i > 0 and (port := ports.get(first[(chain[i - 1], node_id)].get("input-port-id"))) is not None:
                    hop["in"] = port_view(port)
                if i < len(chain) - 1 and (port := ports.get(first[(node_id, chain[i + 1])].get("output-port-id"))) is not None:
                    hop["out"] = port_view(port)
                path.append(hop)
        else:
            problems.append("no chain of links from the capture port to the playback port")

    capture = {**node_view(props(capture_port).get("node.id")), **port_view(capture_port)} if capture_port else None
    playback = {**node_view(props(playback_port).get("node.id")), **port_view(playback_port)} if playback_port else None

    per_track: dict[str, float] = {}
    for p in plugins:
        if isinstance(p, Mapping) and isinstance(p.get("frames"), (int, float)) and p["frames"] > 0:
            per_track[str(p.get("track"))] = per_track.get(str(p.get("track")), 0) + float(p["frames"])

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
        predicted["frames"], predicted["ms"] = base, round(1000 * base / rate, 2)
        if per_track:
            predicted["voices"] = {track: {"frames": round(base + extra, 2), "ms": round(1000 * (base + extra) / rate, 2)}
                                   for track, extra in sorted(per_track.items())}
    return {"label": LABEL, "quantum": quantum, "rate": rate, "clock": clock, "capture": capture,
            "playback": playback, "path": path, "plugins": [dict(p) for p in plugins if isinstance(p, Mapping)],
            "plugins_by_track": {k: round(v, 2) for k, v in sorted(per_track.items())},
            "predicted": predicted, "problems": problems}


def role_ports(roles: Mapping[str, Any]) -> tuple[list[str], list[str]]:
    """`(sources, sinks)`: the machine file's input ports, the guitar's
    first, and its monitor outputs. Pure."""
    sources: list[str] = []
    sinks: list[str] = []
    for role in sorted(roles, key=lambda r: (r != "guitar-in", r)):
        ports = roles[role]
        ports = [p for p in (ports.get("ports", []) if isinstance(ports, Mapping) else ports) or [] if isinstance(p, str)]
        if role.endswith("-in"):
            sources += ports
        elif role == "monitor-out":
            sinks += ports
    return sources, sinks


def sushi_facts(controller: Any) -> dict[str, Any]:
    """Sushi's version and API version and each processor's declared latency
    (an LV2 latency port: a parameter named `latency` that cannot be
    automated), each only if it answers. Reads only."""
    out: dict[str, Any] = {}

    def ask(key: str, call: Callable[[], Any]) -> None:
        try:
            out[key] = call()
        except Exception as exc:  # noqa: BLE001 -- each part is optional
            out.setdefault("unread", []).append(f"{key}: {type(exc).__name__}")

    def plugins() -> list[dict[str, Any]]:
        rows = []
        for track in controller.audio_graph.get_all_tracks():
            for proc in controller.audio_graph.get_track_processors(track.id):
                for param in controller.parameters.get_processor_parameters(proc.id):
                    if "latency" in f"{getattr(param, 'name', '')} {getattr(param, 'label', '')}".lower() \
                            and not getattr(param, "automatable", True):
                        rows.append({"track": track.name, "processor": proc.name,
                                     "frames": float(controller.parameters.get_parameter_value_in_domain(proc.id, param.id)),
                                     "source": "sushi parameter 'latency' (an LV2 latency port)"})
        return rows

    ask("version", lambda: controller.system.get_sushi_version())
    ask("api", lambda: controller.system.get_sushi_api_version())
    ask("plugins", plugins)
    return out


# --------------------------------------------------------------------------- #
# Static facts for `meta`
# --------------------------------------------------------------------------- #

def file_hash(path: Path) -> str | None:
    try:
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    except OSError:
        return None


def git_commit(root: Path) -> str | None:
    """The checkout's commit from its files (no `git`), worktrees included."""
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
        common = (git / (git / "commondir").read_text().strip()).resolve() if (git / "commondir").is_file() else git
        for base in (git, common):
            if (base / ref).is_file():
                return (base / ref).read_text().strip()
        if (common / "packed-refs").is_file():
            for line in (common / "packed-refs").read_text().splitlines():
                if line.endswith(" " + ref):
                    return line.split()[0]
    except (OSError, IndexError):
        return None
    return None


def static_facts(root: Path | None) -> dict[str, Any]:
    """The versions that do not change while the agent runs. No user, host
    or path."""
    from importlib import metadata

    facts: dict[str, Any] = {"python": platform.python_version()}
    try:
        facts["elkpy"] = metadata.version("elkpy")
    except Exception:  # noqa: BLE001 -- not installed is a fact too
        facts["elkpy"] = None
    uname = os.uname()
    facts.update(kernel=uname.release, kernel_build=uname.version, machine_arch=uname.machine)
    if root is not None:
        facts["commit"] = git_commit(root)
    return facts


# --------------------------------------------------------------------------- #
# The day files: writing, retention, back-off
# --------------------------------------------------------------------------- #

def day_files(directory: Path) -> list[tuple[str, Path]]:
    """`[(day, path)]` of the log's files, oldest first; nothing else."""
    try:
        entries = list(Path(directory).iterdir())
    except OSError:
        return []
    return sorted((m.group(1), p) for p in entries if (m := FILE_NAME.match(p.name)) and p.is_file())


def to_prune(files: Sequence[tuple[str, int]], today: str, keep_days: int = KEEP_DAYS,
             max_bytes: int = MAX_BYTES) -> list[str]:
    """The days to delete: older than `keep_days` (today counted), then the
    oldest until the rest fit `max_bytes`. Never today. Pure."""
    try:
        cutoff = (date.fromisoformat(today) - timedelta(days=keep_days - 1)).isoformat()
    except ValueError:
        return []
    doomed = [day for day, _ in files if day < cutoff and day != today]
    total = sum(size for day, size in files if day not in doomed)
    for day, size in sorted((d, s) for d, s in files if d not in doomed):
        if total <= max_bytes:
            break
        if day != today:
            doomed.append(day)
            total -= size
    return sorted(doomed)


class Writer:
    """Appends lines to today's file, thread-safe; a new file begins with
    `meta()`, and retention runs then. A failure is said once, its lines
    dropped and counted, and nothing tried until the back-off has passed;
    the first write that works says what was lost (`log_resumed`)."""

    def __init__(self, directory: Path, *, meta: Callable[[], dict[str, Any]], say: Callable[[str], None],
                 clock: Callable[[], float] = time.monotonic, today: Callable[[], str] | None = None,
                 keep_days: int = KEEP_DAYS, max_bytes: int = MAX_BYTES,
                 clean: Callable[[str], str] = lambda text: text) -> None:
        self.directory, self.meta, self.say, self.clock, self.clean = Path(directory), meta, say, clock, clean
        self.today = today or (lambda: date.today().isoformat())
        self.keep_days, self.max_bytes = keep_days, max_bytes
        self._lock = threading.Lock()
        self._day: str | None = None
        self._total: int | None = None
        self.dropped = 0
        self.failing: str | None = None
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
            today = self.today()
            if self.clock() < self._resume_at or self.capped_day == today:
                self.dropped += len(lines)
                return False
            path = self.directory / f"{today}.jsonl"
            try:
                self.directory.mkdir(parents=True, exist_ok=True)
                head: list[str] = []
                if today != self._day or not path.exists():
                    self._prune(today)
                    if not path.exists() or path.stat().st_size == 0:
                        head.append(dumps(self.meta()))
                    self._day = today
                if self.failing is not None or self.dropped:
                    head.append(dumps({"type": "event", "t": _now_iso(), "event": "log_resumed",
                                       "dropped": self.dropped, "after": self.clean(self.failing or "")}))
                data = "".join(line + "\n" for line in (*head, *lines)).encode("utf-8")
                if self._total is not None and self._total + len(data) > self.max_bytes:
                    self._prune(today, room=len(data))
                    if self._total + len(data) > self.max_bytes:
                        self.capped_day = today
                        self.dropped += len(lines)
                        self.say(f"play log: today's file alone is at the cap of {self.max_bytes} bytes; "
                                 "nothing more is written today")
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
        cap; and bundles older than the days kept."""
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
        cutoff = time.time() - self.keep_days * 86400
        for old in _glob(self.directory / "bundles", "*.tar.gz"):
            try:
                if old.stat().st_mtime < cutoff:
                    old.unlink()
            except OSError:
                pass


# --------------------------------------------------------------------------- #
# The log itself, as the agent runs it
# --------------------------------------------------------------------------- #

def _of_this_loop(task: asyncio.Future | None) -> asyncio.Future | None:
    """`task` if it is still running in the running loop, else None: one
    done has nothing to wait for, and one of another loop (a second
    `asyncio.run` on the same log) cannot be awaited or cancelled here."""
    if task is None or task.done() or task.get_loop() is not asyncio.get_running_loop():
        return None
    return task


class PlayLog:
    """The agent's play log. Every method the agent calls notes something and
    never raises. What the agent knows is asked through `snapshot` (async,
    on the loop) and `latency_facts` (blocking, on a daemon thread with a
    deadline: pw-dump, the machine file, Sushi)."""

    def __init__(self, directory: Path, *, interval: float = SAMPLE_INTERVAL, root: Path | None = None,
                 snapshot: Callable[[], Any] | None = None,
                 latency_facts: Callable[[], dict[str, Any]] | None = None,
                 proc: ProcReader | None = None, sys_reader: SysReader | None = None,
                 slow_sys: SlowSys | None = None, say: Callable[[str], None] | None = None,
                 clock: Callable[[], float] = time.monotonic, today: Callable[[], str] | None = None,
                 keep_days: int = KEEP_DAYS, max_bytes: int = MAX_BYTES, xrun_burst: int = XRUN_BURST,
                 why_settings: str | None = None, scrub: Scrubber | None = None,
                 stop_wait: float = STOP_WAIT) -> None:
        self.directory, self.interval, self.root = Path(directory), interval, root
        self.stop_wait = stop_wait
        self.snapshot, self.latency_facts = snapshot, latency_facts
        self.proc = proc or ProcReader()
        self.sys = sys_reader or SysReader()
        self.slow_sys = slow_sys or SlowSys()
        self.slow = SlowSchedule()
        self.say = say or (lambda message: print(f"sushi-rig agent: {message}", file=sys.stderr, flush=True))
        self.clock, self.xrun_burst, self.why_settings = clock, xrun_burst, why_settings
        self.scrub = scrub or Scrubber.here()
        self.writer = Writer(self.directory, meta=lambda: self.scrub.value(self._meta("file")), say=self.say, clock=clock,
                             today=today, keep_days=keep_days, max_bytes=max_bytes, clean=self.scrub.text)
        self.routes = RouteCounts()
        self._pending: collections.deque[str] = collections.deque()
        self._lost = self._midi = 0
        self._taken_routes: dict[str, Any] = {}
        self._taken_midi = 0
        self.recording = False
        self._loop: asyncio.AbstractEventLoop | None = None
        self._task: asyncio.Task | None = None
        self._flush_task: asyncio.Task | None = None
        # The newest write of lines taken off the queue (`_write`): each waits
        # for the one before, and none is cancelled with what asked for it.
        self._writing: asyncio.Task | None = None
        self._unwritten = 0  # lines handed to a write that has not yet ended
        self._latency_task: asyncio.Task | None = None
        self._latency_wanted: str | None = None
        self._granted: tuple[int, int] | None = None  # pw-top's quantum and rate, this run
        self._load_error: str | None = None
        self._run_began_at = 0.0
        self._start_facts: Mapping[str, Any] | None = None  # read at a run's start, for its first latency line
        self._static: dict[str, Any] = {}
        self._sushi: dict[str, Any] = {}
        self._pipewire: str | None = None
        self._machine_sha: str | None = None
        self._run: tuple | None = None
        self._started_here = False
        self._counts: dict[str, int] | None = None
        self._device: tuple[str, int] | None = None
        self._signature: tuple | None = None
        self._crash_seen: set = set()
        self._crash_primed = False
        self._failing: str | None = None
        self._resume_at = 0.0
        self._backoff = BACKOFF_FIRST
        self._children_cpu: float | None = None
        self.samples = 0

    # ------------------------------------------------------------ the hooks

    def _queue(self, line: Mapping[str, Any]) -> None:
        self._pending.append(dumps(self.scrub.value(line)))
        while len(self._pending) > QUEUE_MAX:
            self._pending.popleft()
            self._lost += 1

    def event(self, name: str, **fields: Any) -> None:
        try:
            self._queue({"type": "event", "t": _now_iso(), "event": name, **fields})
            self._flush_soon()
        except Exception:  # noqa: BLE001 -- a hook never raises
            pass

    def request(self, route: str, ms: float | None) -> None:
        try:
            self.routes.add(route, ms)
        except Exception:  # noqa: BLE001
            pass

    def midi_heard(self) -> None:
        try:
            self._midi += 1
        except Exception:  # noqa: BLE001
            pass

    def logged(self, op: str, args: Mapping[str, Any]) -> None:
        """An entry of the agent's live log: a take's start and stop."""
        try:
            if op == "record" and args.get("action") in ("start", "stop"):
                self.recording = args.get("action") == "start"
                if self.recording:
                    self.event("take_start", stems=len(args.get("stems") or []))
                else:
                    self.event("take_stop", seconds=args.get("seconds"), problems=args.get("problems"),
                               by=args.get("by"), **({"ok": False} if args.get("ok") is False else {}))
        except Exception:  # noqa: BLE001
            pass

    def lifecycle(self, command: str, *, ok: bool, seconds: float, marks: Sequence[tuple[str, float]],
                  rig: str | None, reason: str | None = None, cause: str | None = None,
                  started: bool | None = None, quantum: int | None = None,
                  qpwgraph_attempts: int | None = None) -> None:
        """A start, stop or restart the agent ran, with its phases. `reason`'s
        last line is what became of it; `cause`, a restart's failed start in
        its own words, why (its first line that is not a warning). `started`
        is whether a run began, which a restart that failed and brought the
        rig back did too; by default, a start or restart that worked.
        `quantum` is the one the run that began asked PipeWire for
        (`rig.QUANTUM`, or `up --quantum`); the samples' pw-top fields say
        the one the graph granted. `qpwgraph_attempts` is how many qpwgraph
        starts it took (#349: more than 1 when it died and was started again,
        which `qpwgraph_kept`'s length alone only hints at)."""
        try:
            fields: dict[str, Any] = {"ok": ok, "seconds": round(seconds, 3), "phases": phases(marks)}
            if qpwgraph_attempts is not None:
                fields["qpwgraph_attempts"] = qpwgraph_attempts
            if rig:
                fields["rig"] = rig
            if quantum is not None:
                fields["quantum"] = quantum
            if not ok and reason and reason.strip():
                fields["reason"] = reason.strip().splitlines()[-1][:300]
            if not ok and cause:
                said = [line for line in cause.strip().splitlines() if line and not line.startswith("warning: ")]
                if said:
                    fields["cause"] = said[0][:300]
            self.event({"up": "start", "down": "stop"}.get(command, command), **fields)
            if started is None:
                started = ok
            if started and command in ("up", "restart"):
                self._started_here = True  # the next run seen is one this agent watched begin
        except Exception:  # noqa: BLE001
            pass

    def graph_changed(self, why: str) -> None:
        """Read the latency chain again, after the next pw-top sample."""
        try:
            if self._latency_wanted not in ("rig_start", "rig_seen"):
                self._latency_wanted = why
        except Exception:  # noqa: BLE001
            pass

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
            tasks = [t for t in (self._task, self._latency_task) if t is not None]
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            self.event("agent_stop")
        except Exception:  # noqa: BLE001 -- the agent's stop must not fail for the log
            pass
        # Bounded: a write whose thread never returns (a stuck disk) must not
        # hang the agent's shutdown. Given up, it is said what was left.
        try:
            await asyncio.wait_for(self._finish(), self.stop_wait)
        except TimeoutError:
            self.say(f"play log: stopped without its last writes, still not done after "
                     f"{self.stop_wait:g} s (is the disk stuck?); {self._unwritten} line(s) may "
                     f"not have been written. The rig and the agent are not affected")
        except Exception:  # noqa: BLE001
            pass

    async def _finish(self) -> None:
        """`stop`'s writing: its own flush, then nothing of the log's left
        running. The delayed flush the events asked for, `agent_stop`'s
        among them, has had its lines written by then and is cancelled; a
        write still under way is waited for, even one this flush had no
        lines to queue behind, through `asyncio.shield`, so a `stop` that
        gives up leaves it to finish rather than cancelling it."""
        try:
            await self._flush()  # after any write under way: `_write` keeps the order
        except Exception:  # noqa: BLE001 -- the agent's stop must not fail for the log
            pass
        flushing = _of_this_loop(self._flush_task)
        if flushing is not None:
            flushing.cancel()
        writing = _of_this_loop(self._writing)
        await asyncio.gather(*(t for t in (flushing, writing and asyncio.shield(writing)) if t is not None),
                             return_exceptions=True)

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
        elif self._flush_task is None or self._flush_task.done():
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
            await asyncio.shield(self._write(lines))

    def _write(self, lines: list[str]) -> asyncio.Task:
        """Write `lines`, taken off the queue, after the write before them.
        Its own task, awaited through `asyncio.shield`: cancelling a flush
        (the sampling task, at `stop`) cancelled its write too, and a write
        still waiting for a thread was dropped with its lines (#384's
        review). Chained rather than put back on the queue, since a write
        already under way may still land: put back, its lines would be
        written twice.

        Only a write still running in this loop is waited for: one already
        done has nothing to wait for (and a task of a loop since closed
        cannot be awaited at all, which is what a second `asyncio.run` on
        the same log met), and one left running in another loop will never
        finish in this one."""
        before = _of_this_loop(self._writing)

        async def write() -> None:
            try:
                if before is not None:
                    await asyncio.gather(before, return_exceptions=True)  # its failure was its flush's
                await asyncio.to_thread(self.writer.write, lines)
            finally:
                self._unwritten -= len(lines)

        self._unwritten += len(lines)

        self._writing = asyncio.ensure_future(write())
        return self._writing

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
        why = self.scrub.text(f"{type(exc).__name__}: {exc}")
        if self._failing is None:
            self.say(f"play log: a sample failed ({why}). The rig and the agent are not affected; "
                     f"sampling stops for {self._backoff:g} s")
        else:
            self._backoff = min(self._backoff * 2, BACKOFF_MAX)
        self._failing = why
        self._resume_at = self.clock() + self._backoff

    def _note_exits(self, snap: Mapping[str, Any]) -> None:
        """Children that exited since the last sample, from the supervisor:
        its crashes, and the sleep lock's exit (B6) and the power hold's,
        which it keeps apart from them (`sleep_lock_lost`,
        `power_hold_lost`), each a `child_exit` event."""
        lost = [snap.get("sleep_lock_lost"), snap.get("power_hold_lost")]
        crashed = [c for c in [*(snap.get("crashed") or []), *lost] if isinstance(c, Mapping)]
        keys = {(c.get("name"), c.get("pid"), c.get("at")) for c in crashed}
        if self._crash_primed:
            for record in crashed:
                if (record.get("name"), record.get("pid"), record.get("at")) not in self._crash_seen:
                    self._queue({"type": "event", "t": _now_iso(), **exit_event(record)})
        self._crash_seen, self._crash_primed = keys, True

    async def _tick(self) -> None:
        cpu0, wall0 = time.thread_time(), time.perf_counter()
        snap = await self.snapshot() if self.snapshot else {}
        self._note_exits(snap)
        rig = snap.get("described") or {}
        if not rig.get("running"):
            self.take_counters()  # what came while no rig was up is no sample's
            if self._run is not None:
                self._run = self._counts = self._signature = self._granted = None
                await self._slow_line("rig_stop")
            await self._flush()
            return
        # A run is its group and its start: a live switch changes the rig's
        # name and not the run, whose nodes' counts go on.
        run = (rig.get("started_at"), rig.get("pgid"))
        if run != self._run:
            started_here, self._started_here = self._started_here, False
            fresh = self._run is not None or self.samples > 0 or started_here
            self._run, self._signature, self._granted = run, None, None
            self._counts = {} if fresh else None  # an agent that finds a run up has nothing to count from
            self._latency_wanted = "rig_start" if fresh else "rig_seen"
            self._load_error, self._run_began_at = None, self.clock()
            began = await asyncio.to_thread(self._run_began, snap)
            self._queue(began)
            await self._run_meta(self._latency_wanted)
        self.take_counters()
        loop_cpu = time.thread_time() - cpu0
        line, extra = await asyncio.to_thread(self._compose, snap, loop_cpu, wall0)
        for e in extra:
            self._queue(e)
        self._queue(line)
        self.samples += 1
        if self._latency_wanted and (self._latency_task is None or self._latency_task.done()):
            no_grant = None if self._granted is not None else self._no_grant(line)
            if self._granted is not None or no_grant:
                why, self._latency_wanted = self._latency_wanted, None
                self._latency_task = asyncio.ensure_future(self._latency(why, no_grant))
        await self._flush()

    def _no_grant(self, line: Mapping[str, Any]) -> str | None:
        """Why a latency line is written with the requested quantum, or None
        to wait for a pw-top sample that shows the granted one."""
        if "load_error" in line:
            return f"no pw-top sample of this run ({line['load_error']})"
        if line.get("missing_nodes"):
            return f"pw-top did not list the rig's nodes ({', '.join(map(str, line['missing_nodes']))})"
        if self.clock() - self._run_began_at >= PW_TOP_OWN_EVERY:
            return f"no pw-top sample in the {PW_TOP_OWN_EVERY:g} s since the run began"
        return None

    async def _run_meta(self, why: str) -> None:
        """A run's `meta`, at its start whatever pw-top shows: Sushi's and
        PipeWire's versions and the machine file's hash, read now and kept
        for the run's first latency line, which needs no second read."""
        facts: Mapping[str, Any] = {}
        try:
            facts = await in_daemon(self.latency_facts, LATENCY_DEADLINE) if self.latency_facts else {}
            self._absorb(facts)
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001
            facts = {}
            self._sampling_failed(exc)
        self._start_facts = facts
        self._queue(self._meta(why))

    def _run_began(self, snap: Mapping[str, Any]) -> dict[str, Any]:
        """At a run's start, in a worker thread: the rig's processes, found
        once, their threads' scheduling (are the audio threads SCHED_FIFO?),
        and the firmware's readings."""
        children = snap.get("children") or {}
        named = {("carla" if name == "amp" else name): (c.get("pid") if isinstance(c, Mapping) else c)
                 for name, c in children.items() if name in ("sushi", "amp", "recorder")}
        known = self.proc.resolve(named)
        line = self._slow_reading("rig_start")
        line["scheduling"] = {name: self.proc.scheduling(pids) for name, pids in known.items()}
        return line

    def _slow_reading(self, why: str) -> dict[str, Any]:
        now = self.clock()
        self.slow.done(now, why)
        return {"type": "sys", "t": _now_iso(), "why": why, **self.slow_sys.read()}

    async def _slow_line(self, why: str) -> None:
        self._queue(await asyncio.to_thread(self._slow_reading, why))

    def _compose(self, snap: Mapping[str, Any], loop_cpu: float, wall0: float) -> tuple[dict[str, Any], list]:
        """One sample and the lines it implies, in a worker thread."""
        from .top import parse_pw_top

        cpu0 = time.thread_time()
        rig = snap.get("described") or {}
        now = _now_iso()
        line: dict[str, Any] = {"type": "sample", "t": now, "rig": rig.get("config_name"), "run": rig.get("started_at")}
        if snap.get("setlist"):
            line["setlist"] = snap["setlist"]
        extra: list[dict[str, Any]] = []
        burst = False
        if snap.get("pw_top"):
            nodes = parse_pw_top(snap["pw_top"])
            part = load_part(nodes, snap.get("children") or {})
            deltas = xrun_deltas(self._counts, part["counts"])
            self._counts = part["counts"]
            device = None
            if part["device"] is not None:
                if self._device is not None and self._device[0] == part["driver"]:
                    was = self._device[1]
                    device = part["device"] if part["device"] < was else part["device"] - was
                self._device = (part["driver"], part["device"])
            line.update({k: part[k] for k in ("quantum", "rate", "block_ms", "driver")})
            if len(part["drivers"]) > 1:
                line["drivers"] = part["drivers"]
            line["load"] = part["load"]
            if part["missing"]:
                line["missing_nodes"] = part["missing"]
            total = sum(deltas.values()) if deltas is not None else None
            line["xruns"] = {"total": total, "nodes": {k: v for k, v in (deltas or {}).items() if v}}
            line["device_xruns"] = device
            if total is not None and total > self.xrun_burst:
                burst = True
                extra.append({"type": "event", "t": now, "event": "xrun_burst", "xruns": total,
                              "nodes": line["xruns"]["nodes"], "device_xruns": device, "load": part["load"]["total"]})
            signature = graph_signature(nodes)
            if signature != self._signature:
                self.scrub.keep(*(n.get("name") for n in nodes))
            if self._signature is not None and signature != self._signature:
                self.graph_changed("graph_change")
            self._signature = signature
            if part["quantum"] and part["rate"]:
                self._granted = (part["quantum"], part["rate"])
        elif snap.get("pw_top_run") != "none":
            self._load_error = snap.get("load_error") or "no pw-top sample"
            line["load_error"] = self._load_error
        line["procs"] = self.proc.read({"agent": snap.get("agent_pid") or os.getpid()})
        if (facts := self.sys.read()):
            line["sys"] = facts
        clock = self.clock()
        for why in (("xrun_burst",) if burst else ()) + ("interval",):
            if self.slow.due(clock, why):
                extra.append(self._slow_reading(why))
                break
        line.update(pages=snap.get("pages"), http=self._taken_routes, midi=self._taken_midi, recording=self.recording)
        children_cpu = _children_cpu()
        spent = None if self._children_cpu is None else round((children_cpu - self._children_cpu) * 1000, 1)
        self._children_cpu = children_cpu
        line["cost"] = {"cpu_ms": round((loop_cpu + time.thread_time() - cpu0) * 1000, 3),
                        "wall_ms": round((time.perf_counter() - wall0) * 1000, 1),
                        "pw_top": snap.get("pw_top_run"), "children_cpu_ms": spent,
                        "last_write_ms": self.writer.write_ms}
        return line, extra

    async def _latency(self, why: str, no_grant: str | None = None) -> None:
        """One `latency` line."""
        try:
            if why in ("rig_start", "rig_seen") and self._start_facts is not None:
                facts, self._start_facts = self._start_facts, None
            else:
                facts = await in_daemon(self.latency_facts, LATENCY_DEADLINE) if self.latency_facts else {}
            line = self._latency_line(why, facts, self._granted, no_grant)
            self._queue(line)
            await self._flush()
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001
            self._sampling_failed(exc)

    def _absorb(self, facts: Mapping[str, Any]) -> None:
        """What the meta lines say, from a read of the latency facts."""
        if facts.get("sushi"):
            self._sushi = dict(facts["sushi"])
        if facts.get("machine_name"):
            self.scrub.add(facts["machine_name"], Path(facts["machine_name"]).stem)
        self._machine_sha = facts.get("machine_sha256") or self._machine_sha
        if isinstance(facts.get("pw_dump"), list):
            self._pipewire = pipewire_version(facts["pw_dump"]) or self._pipewire

    def _latency_line(self, why: str, facts: Mapping[str, Any], granted: tuple[int, int] | None,
                      no_grant: str | None = None) -> dict[str, Any]:
        self._absorb(facts)
        sushi = facts.get("sushi") or {}
        line: dict[str, Any] = {"type": "latency", "t": _now_iso(), "why": why, "label": LABEL, "rig": facts.get("rig")}
        line["quantum_from"] = ("pw-top: the quantum and rate the graph granted" if granted else
                                "requested (Sushi's forced quantum, the graph's settings): "
                                + (no_grant or f"no pw-top sample of this run ({self._load_error or 'none yet'})"))
        objects = facts.get("pw_dump")
        if isinstance(objects, list):
            sources, sinks = role_ports(facts.get("roles") or {})
            line.update(latency_chain(objects, sources=sources, sinks=sinks,
                                      quantum=granted[0] if granted else None, rate=granted[1] if granted else None,
                                      plugins=sushi.get("plugins") or ()))
        else:
            line["problems"] = [facts.get("pw_dump_error") or "pw-dump was not read"]
        if sushi.get("unread"):
            line["sushi_unread"] = sushi["unread"]
        return line

    def _meta(self, why: str) -> dict[str, Any]:
        return {"type": "meta", "t": _now_iso(), "why": why, "format": FORMAT, **self._static,
                "sushi": self._sushi.get("version"), "sushi_api": self._sushi.get("api"),
                "pipewire": self._pipewire, "machine_file_sha256": self._machine_sha,
                "settings": {"interval_s": self.interval, "pw_top_own_every_s": PW_TOP_OWN_EVERY,
                             "keep_days": self.writer.keep_days, "max_bytes": self.writer.max_bytes,
                             "xrun_burst": self.xrun_burst}}

    def take_counters(self) -> None:
        """Move the request and MIDI counts aside, on the loop, for `_compose`."""
        self._taken_routes = self.routes.take()
        self._taken_midi, self._midi = self._midi, 0


async def in_daemon(fn: Callable[[], Any], timeout: float) -> Any:
    """`fn()` on a daemon thread, awaited for at most `timeout` s. For what may
    hang on another process (elkpy's gRPC has no deadline): a pool's thread
    stuck in it would hold the agent's exit, a daemon thread holds nothing."""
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
    """Every line that is a JSON object, and how many were not."""
    lines, bad = [], 0
    for path in paths:
        try:
            text = Path(path).read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for raw in filter(str.strip, text.splitlines()):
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
    try:
        return datetime.fromisoformat(stamp.replace("Z", "+00:00")).timestamp() if isinstance(stamp, str) else None
    except ValueError:
        return None


def sessions(lines: Sequence[dict[str, Any]], gap: float = SESSION_GAP) -> list[list[dict[str, Any]]]:
    """The lines in time order, split where two are more than `gap` apart."""
    out: list[list[dict[str, Any]]] = []
    last = None
    for line in sorted((l for l in lines if epoch(l.get("t")) is not None), key=lambda l: epoch(l["t"])):
        at = epoch(line["t"])
        if last is None or at - last > gap:
            out.append([])
        out[-1].append(line)
        last = at
    return out


def last_session(lines: Sequence[dict[str, Any]], gap: float = SESSION_GAP) -> list[dict[str, Any]]:
    """The latest session with a sample in it, or the latest at all."""
    found = sessions(lines, gap)
    return next((s for s in reversed(found) if any(l.get("type") == "sample" for l in s)), found[-1] if found else [])


def _stats(values: Iterable[Any]) -> dict[str, Any] | None:
    values = [v for v in values if isinstance(v, (int, float)) and not isinstance(v, bool)]
    if not values:
        return None
    return {"n": len(values), "min": round(min(values), 3), "p50": round(percentile(values, 50), 3),
            "p95": round(percentile(values, 95), 3), "max": round(max(values), 3),
            "mean": round(sum(values) / len(values), 3)}


def _group_of(sample: Mapping[str, Any]) -> str:
    rig, song = sample.get("rig") or "?", sample.get("setlist")
    if isinstance(song, Mapping) and isinstance(song.get("song"), int):
        title = song.get("title")
        return f"{song.get('name')} #{song['song'] + 1}{' ' + str(title) if title else ''} ({rig})"
    return str(rig)


def summarise(lines: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """What `sushi-rig playlog` prints, as data. Pure."""
    samples = [l for l in lines if l.get("type") == "sample"]
    events = [l for l in lines if l.get("type") == "event"]
    latencies = [l for l in lines if l.get("type") == "latency"]
    interval = next(((m.get("settings") or {}).get("interval_s") for m in reversed(lines)
                     if m.get("type") == "meta" and (m.get("settings") or {}).get("interval_s")), SAMPLE_INTERVAL)
    times = [t for l in lines if (t := epoch(l.get("t"))) is not None]

    def load(s: Mapping[str, Any]) -> Any:
        return (s.get("load") or {}).get("total")

    def xruns(s: Mapping[str, Any]) -> Any:
        return (s.get("xruns") or {}).get("total")

    groups: dict[str, list[dict[str, Any]]] = {}
    for sample in samples:
        groups.setdefault(_group_of(sample), []).append(sample)
    played = []
    for name, rows in groups.items():
        minutes: dict[str, list] = {}
        for row in rows:
            minutes.setdefault(str(row.get("t"))[:16], []).append(row)
        worst = max(((sum(xruns(r) or 0 for r in rs), max((load(r) or 0) for r in rs), m) for m, rs in minutes.items()),
                    default=None)
        played.append({"what": name, "seconds": round(len(rows) * interval), "load": _stats(map(load, rows)),
                       "xruns": sum(xruns(r) or 0 for r in rows),
                       "worst_minute": {"minute": worst[2].replace("T", " ") + " UTC", "xruns": worst[0],
                                        "peak_load": worst[1]} if worst else None})

    def timed(kind: str) -> dict[str, Any]:
        rows = [e for e in events if e.get("event") == kind]
        by_phase: dict[str, list[float]] = {}
        for row in rows:
            for phase in row.get("phases") or []:
                by_phase.setdefault(phase.get("phase"), []).append(phase.get("s"))
        return {"n": len(rows), "failed": sum(1 for r in rows if r.get("ok") is False),
                "seconds": _stats(r.get("seconds") for r in rows),
                "phases": {k: _stats(v) for k, v in by_phase.items()}}

    temps: dict[str, list[float]] = {}
    for sample in samples:
        if isinstance(t := (sample.get("sys") or {}).get("cpu_temp_c"), (int, float)):
            temps.setdefault("cpu", []).append(t)
    for line in lines:
        if line.get("type") == "sys":
            for zone, value in (line.get("acpi_temps_c") or {}).items():
                temps.setdefault(zone, []).append(value)
    latency = None
    if latencies:
        last = latencies[-1]
        latency = {k: last.get(k) for k in ("t", "why", "rig", "quantum", "rate", "quantum_from", "predicted",
                                             "plugins_by_track", "problems")}
        for side in ("capture", "playback"):
            node = last.get(side) or {}
            latency[side] = {"node": node.get("node"), "alsa": node.get("alsa"),
                             "frames": (node.get(side) or {}).get("frames")}
    return {"from": min(times) if times else None, "to": max(times) if times else None, "interval_s": interval,
            "samples": len(samples), "played": sorted(played, key=lambda r: -r["seconds"]),
            "starts": timed("start"), "restarts": timed("restart"), "switches": timed("switch"),
            "latency": latency, "temps_c": {zone: _stats(v) for zone, v in sorted(temps.items())},
            "log_cpu_ms": _stats((s.get("cost") or {}).get("cpu_ms") for s in samples)}


def _pct(value: float | None) -> str:
    return "-" if value is None else f"{value * 100:.0f}%"


def _dur(seconds: float) -> str:
    seconds = int(round(seconds))
    return f"{seconds // 3600}h{seconds % 3600 // 60:02d}m" if seconds >= 3600 else f"{seconds // 60}m{seconds % 60:02d}s"


def format_summary(summary: Mapping[str, Any]) -> str:
    """`summarise`'s answer as text."""
    def clock(stamp: float | None) -> str:
        return "?" if stamp is None else datetime.fromtimestamp(stamp).strftime("%Y-%m-%d %H:%M")

    out = [f"Play log, {clock(summary.get('from'))} to {clock(summary.get('to'))} (local time), "
           f"{summary.get('samples', 0)} samples every {summary.get('interval_s'):g} s", "", "Played (per song or rig)"]
    if not summary.get("played"):
        out.append("  no samples: no rig was up while the agent logged")
    for row in summary.get("played") or []:
        load, worst = row.get("load") or {}, row.get("worst_minute") or {}
        out.append(f"  {row['what']}: {_dur(row['seconds'])}, load peak {_pct(load.get('max'))} "
                   f"p95 {_pct(load.get('p95'))}, xruns {row['xruns']}; worst minute {worst.get('minute', '-')} "
                   f"({worst.get('xruns', 0)} xruns, peak {_pct(worst.get('peak_load'))})")
    out += ["", "Start and switch times"]
    for key, word in (("starts", "start"), ("restarts", "restart"), ("switches", "switch")):
        row = summary.get(key) or {}
        if row.get("n"):
            secs = row.get("seconds") or {}
            out.append(f"  {word}: {row['n']}, median {secs.get('p50', '?')} s, worst {secs.get('max', '?')} s"
                       + (f", {row['failed']} failed" if row.get("failed") else ""))
            said = ", ".join(f"{k} {v['p50']} s" for k, v in (row.get("phases") or {}).items() if v)
            if said:
                out.append(f"    phases (median): {said}")
    if not any((summary.get(k) or {}).get("n") for k in ("starts", "restarts", "switches")):
        out.append("  none in this span")
    out += ["", f"Latency chain ({LABEL})"]
    latency = summary.get("latency")
    if not latency:
        out.append("  none recorded")
    else:
        q, rate, predicted = latency.get("quantum"), latency.get("rate"), latency.get("predicted") or {}
        out.append(f"  quantum {q} @ {rate} Hz, from {latency.get('quantum_from')}")
        for side in ("capture", "playback"):
            node = latency.get(side) or {}
            alsa = node.get("alsa") or {}
            out.append(f"  {side}: {node.get('node')}: {node.get('frames')} frames; ALSA period "
                       f"{alsa.get('period_size')} x {alsa.get('period_num')}, headroom {alsa.get('headroom')}")
        if predicted.get("frames") is not None:
            out.append(f"  round trip as reported: {predicted['frames']} frames = {predicted.get('ms')} ms"
                       + (f" ({predicted['from_settings']} = {predicted['from_settings_frames']})"
                          if predicted.get("from_settings") else ""))
        for track, value in (predicted.get("voices") or {}).items():
            out.append(f"  track {track} with its plugins: {value['frames']} frames = {value['ms']} ms")
        out += [f"  could not: {p}" for p in latency.get("problems") or []]
    out += ["", "Temperatures"]
    temps = summary.get("temps_c") or {}
    out += [f"  {zone}: {v['min']}-{v['max']} C" for zone, v in temps.items() if v] or ["  none read"]
    cost = summary.get("log_cpu_ms")
    out += ["", "The log's own cost",
            f"  mean {cost['mean']} ms CPU a sample, worst {cost['max']} ms" if cost else "  no samples"]
    return "\n".join(out) + "\n"


def choose(directory: Path, day: str | None = None) -> tuple[list[Path], list[dict[str, Any]], int]:
    """`(files, lines, unreadable)`: `day`'s, or the last session's (which may
    begin the day before)."""
    files = day_files(directory)
    if day is not None:
        chosen = [p for d, p in files if d == day]
        return (chosen, *read_lines(chosen))
    if not files:
        return [], [], 0
    lines, bad = read_lines([p for _, p in files[-2:]])
    session = last_session(lines)
    days = {str(datetime.fromtimestamp(t).date()) for l in session if (t := epoch(l.get("t"))) is not None}
    return [p for d, p in files if d in days] or [files[-1][1]], session, bad


def bundle(files: Sequence[Path], summary_text: str, summary: Mapping[str, Any], out: Path,
           scrub: Scrubber | None = None) -> Path:
    """One `.tar.gz` of `files` and the summary, each line scrubbed again (a
    file an older log wrote may name the machine file)."""
    scrub = scrub or Scrubber.here()
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    stem = out.name[:-len(".tar.gz")] if out.name.endswith(".tar.gz") else out.stem

    def clean(raw: str) -> str:
        try:
            value = json.loads(raw)
        except ValueError:
            return scrub.text(raw)
        if isinstance(value, dict):
            value.pop("machine_file", None)  # a name, in the first format
        return dumps(scrub.value(value))

    members = [(Path(p).name, "".join(clean(r) + "\n" for r in Path(p).read_text(errors="replace").splitlines() if r.strip()))
               for p in files]
    members += [("summary.txt", scrub.text(summary_text)),
                ("summary.json", json.dumps(scrub.value(summary), indent=1, default=repr))]
    with tarfile.open(out, "w:gz", compresslevel=9) as tar:
        for name, text in members:
            data = text.encode("utf-8")
            info = tarfile.TarInfo(f"{stem}/{name}")
            info.size, info.mtime = len(data), int(time.time())
            tar.addfile(info, io.BytesIO(data))
    return out


def main(day: str | None, *, make_bundle: bool = False, out: Path | None = None,
         directory: Path | None = None, as_json: bool = False, scrub: Scrubber | None = None) -> int:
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
        print(f"sushi-rig playlog: no play log {'for ' + day if day else 'at all'} in {directory}", file=sys.stderr)
        return 1
    summary = summarise(lines)
    text = format_summary(summary) + (f"\n{bad} line(s) could not be read.\n" if bad else "")
    print(json.dumps(summary, indent=1, default=repr) if as_json else text, end="\n" if as_json else "")
    if make_bundle:
        label = day or (datetime.fromtimestamp(summary["from"]).strftime("%Y-%m-%d-%H%M") if summary.get("from") else "log")
        target = Path(out) if out else directory / "bundles" / f"sushi-rig-playlog-{label}.tar.gz"
        bundle(files, text, summary, target, scrub)
        print(f"\nBundle: {target} ({target.stat().st_size / 1024:.0f} KB)")
    return 0
