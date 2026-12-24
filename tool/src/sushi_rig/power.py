"""The laptop's power profile while a rig is up.

Sonny's rig crackled all through a set on 22 Dec 2026. A capture on the
laptop found it in power-saver: the ACPI platform profile "quiet", its CPU
near 1.3 GHz. PipeWire counted about two errors a second on the
interface's input, and the monitors lost 149 whole periods in 117 s. The
DSP was not short of time (Sushi's busy share of a quantum had a median of
0.10, NAM's 0.24). Those are wake-ups and scheduling missed at a low clock.
Before this, the rig left the profile alone, and #334's steps said to run
`powerprofilesctl set performance` by hand.

So while a rig is up it holds the performance profile, through
power-profiles-daemon's profile hold. The hold is a child of the rig's
group (`rig.POWER_HOLD`, planned beside the sleep lock), so `down` lets it
go with the rest. Its D-Bus interface, org.freedesktop.UPower.PowerProfiles,
says a hold lasts "until either the caller quits, "ReleaseProfile" is
called, or the "ActiveProfile" is changed by the user", and that the
profile in place before comes back when it goes. So it is held until
`down`, or until the rig's whole group goes (killed whole, or the machine
restarting), as the sleep lock is. A crash of Sushi or Carla leaves the
group up, and the hold with it, until `down`; stopping the agent's service
leaves the rig and its hold running (`KillMode=process`).
https://freedesktop-team.pages.debian.net/power-profiles-daemon/gdbus-org.freedesktop.UPower.PowerProfiles.html
Read from power-profiles-daemon 0.30's source, not run on the rig:
`powerprofilesctl launch` prints an error and exits 1 without running its
command when HoldProfile is refused; on SIGTERM it forwards the signal,
releases the hold and exits; and the daemon releases a hold when its
holder's bus name goes.

The hold can be missing. There may be no daemon. Polkit may refuse it:
the daemon's `hold-profile` action allows only an active local session. Or
a change made by hand drops it while the rig is up. Any of these leaves a
rig that plays, and says so once: `up`, or the hold's exit, for the first
two; /health's `warning` while the holder runs on for the last, or while
a power-saver hold outranks the rig's.

What this module reads is the daemon's own answer, by `busctl --json`:
the active profile, the holds on it, and whether performance runs
degraded. The parsers are pure. `read` is the one impure function, with
`run` there for the tests to stand in for.
"""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from typing import Any, Callable

BUS = "org.freedesktop.UPower.PowerProfiles"
OBJECT = "/org/freedesktop/UPower/PowerProfiles"
INTERFACE = BUS

PERFORMANCE = "performance"
POWER_SAVER = "power-saver"
# What the rig's hold says of itself, as `powerprofilesctl list-holds` and
# the daemon's `ActiveProfileHolds` show it.
HOLD_APP = "sushi-rig"
HOLD_REASON = "a rig is up"
# The command that sets the profile by hand. A profile set this way is a
# change by hand, so it drops any hold, the rig's too, and it stays set
# after the rig is down.
SET_BY_HAND = "powerprofilesctl set performance"
GUIDE = "docs/guide/playing-out.md, \"The power profile\""


@dataclass(frozen=True)
class Hold:
    """One hold on a profile, as the daemon lists it."""

    app: str
    profile: str
    reason: str


@dataclass(frozen=True)
class Look:
    """The daemon's answer: the profile in force, the holds on it, and why
    performance runs degraded ("" when it does not)."""

    profile: str
    holds: tuple[Hold, ...] = ()
    degraded: str = ""

    def ours(self) -> bool:
        """Whether the rig's own hold on performance is among the holds."""
        return any(h.app == HOLD_APP and h.profile == PERFORMANCE for h in self.holds)

    def others(self) -> tuple[Hold, ...]:
        return tuple(h for h in self.holds if h.app != HOLD_APP)


def _data(text: str, kind: str) -> Any:
    """The `data` of `busctl --json=short get-property`'s answer, which
    prints `{"type": "s", "data": "performance"}`, when its type is `kind`.
    None for anything else. Pure."""
    try:
        said = json.loads(text)
    except ValueError:
        return None
    if not isinstance(said, dict) or said.get("type") != kind:
        return None
    return said.get("data")


def _value(variant: Any) -> str:
    """A variant's string, from `{"type": "s", "data": "x"}`. Pure."""
    if isinstance(variant, dict) and isinstance(variant.get("data"), str):
        return variant["data"]
    return ""


def holds_from(text: str) -> tuple[Hold, ...] | None:
    """`ActiveProfileHolds` (`aa{sv}`, each with "ApplicationId", "Profile"
    and "Reason"), or None when the answer is not that. Pure."""
    data = _data(text, "aa{sv}")
    if not isinstance(data, list):
        return None
    return tuple(Hold(_value(d.get("ApplicationId")), _value(d.get("Profile")), _value(d.get("Reason")))
                 for d in data if isinstance(d, dict))


def look_from(profile: str, holds: str, degraded: str = "") -> Look | None:
    """A look from the three properties' `busctl --json=short` answers, or
    None when the profile cannot be read. Holds that cannot be read are
    none; an old daemon has no `PerformanceDegraded`. Pure."""
    active = _data(profile, "s")
    if not isinstance(active, str) or not active:
        return None
    why = _data(degraded, "s") if degraded else ""
    return Look(active, holds_from(holds) or (), why if isinstance(why, str) else "")


def look() -> Look | None:
    """The daemon's answer now (`read`), what /health and doctor call: the
    tests stand in for it whole. Blocks."""
    return read(subprocess.run)


def read(run: Callable[..., Any]) -> Look | None:
    """The daemon's answer, by `run` (`subprocess.run`), or None when no
    daemon answers (none installed, or `busctl` missing). Up to three
    `busctl` calls, each allowed 5 s, as doctor allows logind's. Blocks."""
    said = []
    for name in ("ActiveProfile", "ActiveProfileHolds", "PerformanceDegraded"):
        try:
            result = run(["busctl", "--json=short", "get-property", BUS, OBJECT, INTERFACE, name],
                         capture_output=True, text=True, check=False, timeout=5.0)
        except (OSError, subprocess.SubprocessError):
            return None
        if result.returncode != 0:
            if name == "ActiveProfile":
                return None
            said.append("")
            continue
        said.append(result.stdout)
    return look_from(*said)


def holders(found: Look) -> str:
    """Who holds which profile, for a sentence: "sushi-rig (performance, "a
    rig is up")", or "nothing holds it". Pure."""
    if not found.holds:
        return "nothing holds it"
    return "held by " + ", ".join(f"{h.app or 'an unnamed program'} ({h.profile}, \"{h.reason}\")"
                                  for h in found.holds)


def advice(found: Look | None, *, child: dict[str, Any] | None) -> tuple[str, str] | None:
    """`(what, remedy)` while a rig is up and the laptop is not in
    performance; None when it is. `found` is a look (None: no daemon
    answered). `child` is the rig's `power-hold` child as `describe_rig`
    gives it (`{pid, alive}`), None when it has none. Pure.

    Only a profile other than performance is advised on. One set to
    performance by hand plays as well as one the rig holds."""
    if found is not None and found.profile == PERFORMANCE:
        return None
    if found is None:
        return (f"the power profile could not be read: no power-profiles daemon answered on the system bus "
                f"({BUS}), so the rig holds no performance profile",
                f"if the laptop is in a power-saving mode, set its power mode to Performance in its "
                f"settings while playing; see {GUIDE}")
    what = f"the laptop is in {found.profile}, not performance ({holders(found)})"
    if found.ours():
        cause = ("the rig holds performance, but a hold on power-saver wins over it: let that go, or run "
                 f"`{SET_BY_HAND}`")
    elif child and child.get("alive"):
        cause = ("the rig's hold on performance was dropped, as the daemon does when the profile is changed "
                 f"by hand: `sushi-rig restart` holds it again, or `{SET_BY_HAND}` sets it")
    elif child is None:
        cause = f"the rig did not start its hold on performance: run `{SET_BY_HAND}`"
    else:
        cause = ("the rig's hold on performance was refused or has gone (polkit allows it only to an active "
                 f"local session; its log says why): run `{SET_BY_HAND}`")
    return what, (f"{cause}. A profile set by hand stays set after the rig is down "
                  f"(`powerprofilesctl set {found.profile}` puts it back); see {GUIDE}")


def warning(found: Look | None, *, child: dict[str, Any] | None) -> str | None:
    """`advice` as one line, for /health's warnings and `status`; None when
    there is nothing to say. Pure."""
    said = advice(found, child=child)
    return None if said is None else f"{said[0]}: the sound can crackle. {said[1][0].upper()}{said[1][1:]}"
