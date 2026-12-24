"""The power profile while a rig is up (power.py; Sonny's crackle of 22 Dec):
reading power-profiles-daemon's answer through `busctl --json`, and what
to say when the laptop is not in performance. No daemon is asked: `read`
is handed a stand-in for `subprocess.run`, with the answers busctl 255
gives (its `--json=short` shape seen on a private bus here; the daemon's
property names and types from its D-Bus interface's documentation).
"""

from __future__ import annotations

import subprocess
from types import SimpleNamespace

from sushi_rig import power
from sushi_rig.power import Hold, Look

PROFILE = '{"type":"s","data":"power-saver"}'
HOLDS = ('{"type":"aa{sv}","data":[{"ApplicationId":{"type":"s","data":"sushi-rig"},'
         '"Profile":{"type":"s","data":"performance"},"Reason":{"type":"s","data":"a rig is up"}},'
         '{"ApplicationId":{"type":"s","data":"org.gnome.Software"},'
         '"Profile":{"type":"s","data":"power-saver"},"Reason":{"type":"s","data":"battery low"}}]}')
DEGRADED = '{"type":"s","data":"high-operating-temperature"}'
OURS = Hold("sushi-rig", "performance", "a rig is up")


def busctl(answers: dict[str, tuple[int, str]]):
    """A stand-in for `subprocess.run` that answers `busctl get-property`
    by property name, recording each call."""
    calls: list[list[str]] = []

    def run(command, **kwargs):
        calls.append(list(command))
        code, out = answers.get(command[-1], (1, ""))
        return SimpleNamespace(returncode=code, stdout=out, stderr="")

    run.calls = calls
    return run


def test_a_look_is_the_daemons_profile_its_holds_and_why_performance_is_degraded():
    found = power.look_from(PROFILE, HOLDS, DEGRADED)
    assert found == Look("power-saver", (OURS, Hold("org.gnome.Software", "power-saver", "battery low")),
                         "high-operating-temperature")
    assert found.ours() and found.others() == (Hold("org.gnome.Software", "power-saver", "battery low"),)
    assert power.look_from('{"type":"s","data":"balanced"}', '{"type":"aa{sv}","data":[]}', "") == Look("balanced")


def test_a_look_that_cannot_be_read_is_none_and_holds_that_cannot_be_are_none_held():
    assert power.look_from("", HOLDS) is None
    assert power.look_from('{"type":"i","data":3}', HOLDS) is None
    assert power.look_from("not json", HOLDS) is None
    assert power.look_from(PROFILE, "garbled") == Look("power-saver")
    assert not Look("performance", (Hold("sushi-rig", "power-saver", "x"),)).ours(), "ours holds performance"


def test_read_asks_busctl_for_the_three_properties_on_the_daemons_object():
    run = busctl({"ActiveProfile": (0, PROFILE), "ActiveProfileHolds": (0, HOLDS),
                  "PerformanceDegraded": (0, '{"type":"s","data":""}')})
    found = power.read(run)
    assert found.profile == "power-saver" and found.ours() and found.degraded == ""
    assert run.calls == [
        ["busctl", "--json=short", "get-property", "org.freedesktop.UPower.PowerProfiles",
         "/org/freedesktop/UPower/PowerProfiles", "org.freedesktop.UPower.PowerProfiles", name]
        for name in ("ActiveProfile", "ActiveProfileHolds", "PerformanceDegraded")]


def test_no_daemon_or_no_busctl_is_none_and_an_old_daemon_without_degraded_is_read():
    """No daemon: busctl exits 1 ("not provided by any .service files"),
    and nothing more is asked. No busctl: None too. A daemon from before
    `PerformanceDegraded` is read without it."""
    none = busctl({})
    assert power.read(none) is None and len(none.calls) == 1

    def missing(command, **kwargs):
        raise FileNotFoundError(2, "No such file or directory", "busctl")

    def slow(command, **kwargs):
        raise subprocess.TimeoutExpired(command, 5.0)

    assert power.read(missing) is None and power.read(slow) is None
    old = busctl({"ActiveProfile": (0, PROFILE), "ActiveProfileHolds": (0, HOLDS)})
    assert power.read(old) == Look("power-saver", power.look_from(PROFILE, HOLDS).holds)


def test_no_warning_in_performance_however_it_got_there():
    """Held by the rig, or set by hand: performance plays as well either way."""
    alive = {"pid": 7, "alive": True}
    assert power.warning(Look("performance", (OURS,)), child=alive) is None
    assert power.warning(Look("performance"), child=alive) is None
    assert power.warning(Look("performance"), child=None) is None


def test_each_way_the_hold_can_be_missing_is_said_with_the_command_that_fixes_it():
    """Refused (polkit, or no daemon when it started), dropped by a change by
    hand, never started, or outranked by a power-saver hold: each says the
    laptop's profile, who holds it, why the rig's hold is not doing its job
    and `powerprofilesctl set performance`, and that a profile set by hand
    outlasts the rig."""
    other = Hold("org.gnome.Software", "power-saver", "battery low")
    cases = {
        "dropped": (Look("balanced"), {"pid": 7, "alive": True}),
        "refused": (Look("power-saver"), {"pid": 7, "alive": False}),
        "not started": (Look("power-saver"), None),
        "outranked": (Look("power-saver", (OURS, other)), {"pid": 7, "alive": True}),
    }
    said = {name: power.warning(found, child=child) for name, (found, child) in cases.items()}
    for name, line in said.items():
        assert line is not None, name
        assert "`powerprofilesctl set performance`" in line, (name, line)
        assert "stays set after the rig is down" in line, (name, line)
        assert "the sound can crackle" in line, (name, line)
    assert said["dropped"].startswith("the laptop is in balanced, not performance (nothing holds it)")
    assert "was dropped" in said["dropped"] and "`sushi-rig restart` holds it again" in said["dropped"]
    assert "was refused or has gone" in said["refused"] and "polkit" in said["refused"]
    assert "did not start its hold" in said["not started"]
    assert "a hold on power-saver wins over it" in said["outranked"]
    assert 'org.gnome.Software (power-saver, "battery low")' in said["outranked"]
    assert "`powerprofilesctl set power-saver` puts it back" in said["refused"]


def test_no_daemon_is_said_too_with_what_to_do_instead():
    line = power.warning(None, child={"pid": 7, "alive": False})
    assert line.startswith("the power profile could not be read: no power-profiles daemon answered")
    assert "the sound can crackle" in line and "Performance in its settings" in line
