"""Profile limits held by the agent and the compiler (#178).

A profile's `limit` (profile.py, "Limits") is the part of a parameter's range
the rig may use, in the parameter's own units. The page caps its knobs there;
this module is what holds everything else to it:

- **Refused**, as an out-of-range value is: a set through POST
  /live/parameter or /live/parameters, and through them an undo, a batch and
  a switch's step (agent.py, `_apply_parameter`, `_apply_parameters`). A
  request is a person's or a script's, made now, and can be made again
  inside the limit; a value quietly changed on the way would leave the page,
  the log and Undo saying one thing while the plugin did another.
- **Clamped, and said**: what was saved before the limit was (or by hand):
  a rig file's values and its pedals' ranges when it is compiled (`up`, a
  restart, a switch, `check`), and a preset when it is recalled. Refusing
  those would leave a rig that will not come up, or a preset that will not
  load, on stage, for a value that is only too loud: the limit is applied
  and each line says what it was and what it plays at.

Sushi takes and gives a parameter's value normalised, 0 to 1, linear over
the port's range (`real = min + v * (max - min)`; the page's `realOf`). The
range used to convert is Sushi's own (`min_domain_value`, `max_domain_value`)
where the agent has read it, else the profile's restated facts, which are
the plugin's own TTL (`probe`) and so the same numbers; a limit needs them
(`limit-needs-range`).

Loaded, not validated (validation needs probe, which needs lilv), as the
page's profiles are: `profile.limit_of` reads only what is two numbers, min
below max.
"""

from __future__ import annotations

import math
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .profile import limit_of

#: How far past a limit a value may be, as a fraction of the parameter's
#: range, and still be inside it: a normalised value is a float the page and
#: the YAML round, and a limit met exactly must not be refused for that.
TOLERANCE = 1e-6


def _number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _plain(x: float) -> str:
    return f"{x:.6g}"


@dataclass(frozen=True)
class Limit:
    """One parameter's limit: `low` to `high` in its own units, over its
    range `range_min` to `range_max` as the profile restates it (None where
    it does not), with what to call it in a sentence."""

    plugin: str
    parameter: str
    low: float
    high: float
    range_min: float | None
    range_max: float | None
    unit: str | None
    file: str | None

    def _range(self, lo: Any, hi: Any) -> tuple[float, float] | None:
        lo, hi = (lo, hi) if _number(lo) and _number(hi) else (self.range_min, self.range_max)
        return (float(lo), float(hi)) if _number(lo) and _number(hi) and hi > lo else None

    def bounds(self, lo: Any = None, hi: Any = None) -> tuple[float, float] | None:
        """The limit as normalised values over `lo` to `hi` (Sushi's range),
        else over the profile's; None where neither is known."""
        span = self._range(lo, hi)
        if span is None:
            return None
        a, b = span
        return (min(1.0, max(0.0, (self.low - a) / (b - a))), min(1.0, max(0.0, (self.high - a) / (b - a))))

    def real(self, value: float, lo: Any = None, hi: Any = None) -> float | None:
        span = self._range(lo, hi)
        return None if span is None else span[0] + value * (span[1] - span[0])

    def held(self, value: Any, lo: Any = None, hi: Any = None) -> float | None:
        """`value` (normalised) brought inside the limit, or None where it
        is inside already, or where no range is known to say."""
        bounds = self.bounds(lo, hi)
        if bounds is None or not _number(value):
            return None
        if bounds[0] - TOLERANCE <= value <= bounds[1] + TOLERANCE:
            return None
        return bounds[0] if value < bounds[0] else bounds[1]

    def held_to(self) -> str:
        unit = f" {self.unit}" if self.unit else ""
        where = f" ({self.file})" if self.file else ""
        return f"{self.plugin}'s {self.parameter} is held to {_plain(self.low)} to {_plain(self.high)}{unit} by its profile{where}"

    def said(self, real: float | None) -> str:
        unit = f" {self.unit}" if self.unit else ""
        return f"{self.held_to()}: {'a value' if real is None else _plain(real) + unit} is past it"

    def refusal(self, processor: str, value: float, lo: Any = None, hi: Any = None) -> str:
        return (f"{processor} {self.parameter}: {self.said(self.real(value, lo, hi))}, so it was not set "
                f"(normalised {_plain(value)}; at full scale it is dangerously loud)")

    def clamped(self, where: str, value: float, to: float, lo: Any = None, hi: Any = None) -> str:
        unit = f" {self.unit}" if self.unit else ""
        now = self.real(to, lo, hi)
        return (f"{where}: {self.said(self.real(value, lo, hi))}, so it plays at "
                f"{_plain(now) if now is not None else _plain(to)}{unit if now is not None else ' (normalised)'}")


def of_profile(profile: Any) -> dict[str, Limit]:
    """The limits of one loaded profile, by the name Sushi uses for each
    parameter. Pure."""
    if not isinstance(profile, dict):
        return {}
    plugin = profile.get("plugin") if isinstance(profile.get("plugin"), dict) else {}
    called = plugin.get("name") if isinstance(plugin.get("name"), str) else (plugin.get("uri") or "a plugin")
    file = profile.get("_file") if isinstance(profile.get("_file"), str) else None
    out: dict[str, Limit] = {}
    for entry in profile.get("parameters") or []:
        held = limit_of(entry)
        if held is None or not isinstance(entry.get("name"), str):
            continue
        facts = entry.get("facts") if isinstance(entry.get("facts"), dict) else {}
        lo, hi = facts.get("min"), facts.get("max")
        out[entry["name"]] = Limit(
            plugin=called, parameter=entry["name"], low=held[0], high=held[1],
            range_min=float(lo) if _number(lo) else None, range_max=float(hi) if _number(hi) else None,
            unit=facts.get("unit") if isinstance(facts.get("unit"), str) else None,
            file=Path(file).name if file else None)
    return out


def by_uri(profiles: dict[str, Any]) -> dict[str, dict[str, Limit]]:
    """`library.load_profiles`'s profiles as their limits, by plugin URI,
    only those with any. Pure."""
    out = {uri: of_profile(profile) for uri, profile in profiles.items()}
    return {uri: held for uri, held in out.items() if held}


def load(directory: Path, problems: list[str] | None = None) -> dict[str, dict[str, Limit]]:
    """Every limit of the profiles under `directory` (`library.PROFILES_DIR`
    of a checkout), in name order. Only a file whose text says `limit` is
    parsed: the rest have none, and parsing every profile took about half a
    second here, which the agent and every compile would pay. A file that
    will not read has none: the page's profiles say it
    (`library.load_profiles`'s problems), and so do two files for one plugin,
    where the page uses the first; here the first that limits it is used,
    since holding a value is the safe side of that mistake.

    A file that says `limit` and will not load is the one way a limit could
    be lost without a word (#409's review): each is a line in `problems`,
    when given, so the agent can say that its limits are not held."""
    from .profile import ProfileError, load_profile

    out: dict[str, dict[str, Limit]] = {}
    try:
        paths = sorted(directory.glob("*.yaml"))
    except OSError:
        return out
    for path in paths:
        try:
            if "limit" not in path.read_text(encoding="utf-8", errors="replace"):
                continue
        except OSError:
            continue  # unreadable: nothing in it can be known, a limit included (the page's profiles say it)
        try:
            loaded = load_profile(path)
        except (OSError, ProfileError) as exc:
            if problems is not None:
                why = " ".join(str(exc).split()) or type(exc).__name__
                problems.append(f"{path.name} mentions a limit but will not load ({why}), so no limit "
                                "in it is held")
            continue
        plugin = loaded.get("plugin") if isinstance(loaded.get("plugin"), dict) else {}
        uri = plugin.get("uri")
        held = of_profile({**loaded, "_file": path.name})
        if isinstance(uri, str) and uri and held and uri not in out:
            out[uri] = held
    return out


def _stamp(directory: Path) -> tuple[Any, ...]:
    try:
        with os.scandir(directory) as found:
            return tuple(sorted((e.name, e.stat().st_mtime_ns, e.stat().st_size)
                                for e in found if e.name.endswith(".yaml")))
    except OSError:
        return ()


class Table:
    """The limits under one directory, read again only when a file there is
    added, removed or changed: a listing and a stat a file, made at most
    once every `every` seconds (by `clock`), so a knob's stream of sets
    costs nothing here between them. `fresh()` says whether `get` would
    look at the folder now."""

    def __init__(self, directory: Path, every: float = 0.0, clock: Any = None) -> None:
        import time

        self.directory = directory
        self.every = every
        self.clock = clock or time.monotonic
        self._stamp: tuple[Any, ...] | None = None
        self._looked: float | None = None
        self._held: dict[str, dict[str, Limit]] = {}
        self._names: frozenset[str] = frozenset()
        # The files that say `limit` and would not load, at the last read (`load`).
        self.problems: list[str] = []

    def fresh(self) -> bool:
        return self._looked is not None and self.clock() - self._looked < self.every

    def get(self) -> dict[str, dict[str, Limit]]:
        if self.fresh():
            return self._held
        stamp = _stamp(self.directory)
        self._looked = self.clock()
        if stamp != self._stamp:
            problems: list[str] = []
            self._held = load(self.directory, problems) if stamp else {}
            self.problems = problems
            self._names = frozenset(name for held in self._held.values() for name in held)
            self._stamp = stamp
        return self._held

    def names(self) -> frozenset[str]:
        """Every parameter name some profile limits: a set of none of them
        needs no plugin looked up."""
        self.get()
        return self._names


def hold(processor: str, limits: dict[str, Limit], values: dict[str, Any],
         ranges: dict[str, tuple[Any, Any]] | None = None) -> tuple[dict[str, Any], list[str]]:
    """`values` (normalised, by parameter) of `processor` with each one a
    limit holds brought inside it, and a line for each so brought (`Limit.
    clamped`): for stored values, a rig file's or a preset's. `ranges` is
    each parameter's range as Sushi gives it, where known. Pure."""
    out, said = dict(values), []
    for name, value in values.items():
        limit = limits.get(name)
        if limit is None:
            continue
        lo, hi = (ranges or {}).get(name, (None, None))
        to = limit.held(value, lo, hi)
        if to is not None:
            out[name] = round(to, 6)
            said.append(limit.clamped(f"{processor} {name}", value, to, lo, hi))
    return out, said


_TABLES: dict[Path, Table] = {}


def cached(directory: Path) -> dict[str, dict[str, Limit]]:
    """`load(directory)`, read again only when a file there changes (`Table`):
    the compiler's, which compiles a rig for every start, switch and check."""
    table = _TABLES.get(directory)
    if table is None:
        table = _TABLES[directory] = Table(directory)
    return table.get()


def checkout() -> dict[str, dict[str, Limit]]:
    """The limits of this checkout's profiles (`library.PROFILES_DIR`)."""
    from .library import PROFILES_DIR
    from .paths import checkout_root

    return cached(checkout_root() / PROFILES_DIR)
