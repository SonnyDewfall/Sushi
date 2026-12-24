"""Doctor's `id14-volume` check (#136): the iD14's volume fix in place.

What is captured and what is not. The iD14's nodes, its card number among
them, are from the real `pw-dump` (`fixtures/pw-dump-rig.json`). The
`amixer` output and the iD14's PipeWire device are WRITTEN, not captured
(`fixtures/id14/README.md` says from what, and how to capture the real
ones): only amixer's `: values=` line is evidenced, by the 12 Nov spike that
parsed real output with it. The live read, `id14_now` on the laptop, has
not been run.
"""

from __future__ import annotations

import copy
import json
import os
import stat
from pathlib import Path

import pytest
from rig_fixtures import FROZEN_EXAMPLE, FROZEN_LAPTOP

from sushi_rig import doctor, patchbay
from sushi_rig.doctor import FAULT, OK, UNCHECKED
from sushi_rig.machine import MachineSpec

FIXTURES = Path(__file__).parent / "fixtures"
CAPTURED = (FIXTURES / "pw-dump-rig.json").read_text()
WRITTEN = FIXTURES / "id14"
AT_0DB = (WRITTEN / "amixer-cget-0db.txt").read_text()
AT_83 = (WRITTEN / "amixer-cget-83.txt").read_text()
DEVICE = json.loads((WRITTEN / "pw-dump-id14-device.json").read_text())
NODES = patchbay.nodes_by_id(CAPTURED)
RULE = "/home/someone/.config/wireplumber/wireplumber.conf.d/51-id14-soft-volume.conf"
# The real look at the machine, which conftest stands in for in every test
# (`_no_test_reads_the_machines_id14`): the two tests of them put them back.
REAL_AMIXER = doctor._id14_amixer
REAL_RULE_FILE = doctor._id14_rule_file
# The laptop's machine file names the iD14 so for its monitor output.
MONITOR = {"Audient iD14"}


def _device(**props):
    """The written device, its props changed."""
    device = json.loads(json.dumps(DEVICE))
    device[0]["info"]["props"].update(props)
    for key in [k for k, v in device[0]["info"]["props"].items() if v is None]:
        del device[0]["info"]["props"][key]
    return device


def _with(device) -> str:
    return json.dumps(json.loads(CAPTURED) + device)


def test_the_controls_values_are_read_from_amixers_values_line():
    assert doctor.id14_volume_values(AT_0DB) == [127, 127, 127, 127]
    assert doctor.id14_volume_values(AT_83) == [83, 83, 83, 83]
    # `; type=...,values=4,...` is the control's count, not its values.
    assert doctor.id14_volume_values("  ; type=INTEGER,access=rw---R--,values=4,min=0,max=127,step=0\n") is None
    assert doctor.id14_volume_values("") is None


def test_the_card_is_named_by_its_id_the_one_the_captures_id14_nodes_are_on():
    """Captured: both of the iD14's nodes say `alsa.card: 1` and
    `alsa.id: iD14`; no other node is the iD14's. The card is given to
    amixer by its id, which stays the iD14's, not by 1, which a replug or a
    reboot can hand to another card: "Speaker Playback Volume" is a laptop
    speaker's control too (#405's review)."""
    assert doctor.id14_cards(NODES, MONITOR) == ["iD14"] == doctor.id14_cards(NODES)
    assert doctor.id14_card(NODES, MONITOR) == "iD14"
    assert {i for i, props in NODES.items() if doctor.is_id14(props)} == {71, 231}
    without = {i: p for i, p in NODES.items() if not doctor.is_id14(p)}
    assert doctor.id14_card(without, MONITOR) is None
    assert doctor.id14_cards(NODES, {"Some Other Card"}) == [], "not on the monitor output: not its iD14"


def _second_id14(nick: str) -> dict[int, dict]:
    """The capture with a second iD14 beside the first, as ALSA would id it."""
    nodes = copy.deepcopy(NODES)
    nodes[900] = dict(nodes[231], **{"alsa.id": "iD14_1", "alsa.card": 2, "node.nick": nick,
                                    "node.description": f"{nick} Multichannel", "api.alsa.card.name": nick})
    return nodes


def test_of_two_id14s_the_card_is_the_one_the_monitor_output_is_on_and_two_alike_are_not_guessed():
    """Invented: what a second iD14's nodes would be called (a card id of
    `iD14_1` is ALSA's way; its names here are made up). Matched as the
    rig's clock is (`_answers_to`): a name, or one that starts with it and a
    space, so "Audient iD14 (2)" answers to "Audient iD14" too."""
    other = _second_id14("Second iD14")
    assert doctor.is_id14(other[900])
    assert doctor.id14_cards(other, MONITOR) == ["iD14"]
    assert doctor.id14_cards(other, {"Second iD14"}) == ["iD14_1"]
    for alike in (_second_id14("Audient iD14"), _second_id14("Audient iD14 (2)")):
        assert doctor.id14_cards(alike, MONITOR) == ["iD14", "iD14_1"]
        assert doctor.id14_card(alike, MONITOR) is None


def test_a_node_with_no_card_id_is_given_by_its_number_integer_or_string():
    node = {k: v for k, v in NODES[231].items() if k != "alsa.id"}
    assert doctor._card_of(node) == "1"
    by_string = {k: v for k, v in node.items() if k != "alsa.card"} | {"api.alsa.pcm.card": "3"}
    assert doctor._card_of(by_string) == "3"
    assert doctor._card_of({"api.alsa.pcm.card": "x"}) is None
    check = doctor.check_id14_volume(True, "1", [83] * 4, True, RULE)
    assert "amixer -c 1 cset" in check.remedy and "a replug can change it" in check.remedy


def test_the_captures_nodes_do_not_say_whether_the_volume_is_in_software():
    """Captured, and why the device is read: neither of the iD14's nodes in
    the real dump carries `api.alsa.soft-mixer`, so the graph's word on the
    rule has to come from the device, whose shape here is written."""
    assert doctor.id14_soft_mixer(NODES, {}) is None
    devices = patchbay.devices_by_id(_with(DEVICE))
    assert doctor.id14_soft_mixer(NODES, devices) is True
    assert doctor.id14_soft_mixer(NODES, patchbay.devices_by_id(_with(_device(**{"api.alsa.soft-mixer": False})))) is False
    assert doctor.id14_soft_mixer(NODES, patchbay.devices_by_id(_with(_device(**{"api.alsa.soft-mixer": None})))) is None
    # A string, as a rule written `= "true"` would give.
    assert doctor.id14_soft_mixer(NODES, patchbay.devices_by_id(_with(_device(**{"api.alsa.soft-mixer": "true"})))) is True


def test_the_monitor_output_is_on_an_id14_in_the_laptops_machine_file():
    assert doctor.monitor_on_id14(MachineSpec.load(FROZEN_LAPTOP))
    assert doctor.monitor_on_id14(MachineSpec.load(FROZEN_EXAMPLE))
    assert not doctor.monitor_on_id14(None)


def test_with_the_fix_in_place_the_check_passes_and_says_both_halves():
    check = doctor.check_id14_volume(True, "iD14", [127] * 4, True, RULE)
    assert (check.name, check.state, check.remedy) == ("id14-volume", OK, "")
    assert "0 dB (127,127,127,127)" in check.message and "in software" in check.message
    # The rule on disk counts when the graph does not say.
    assert doctor.check_id14_volume(True, "iD14", [127] * 4, None, RULE).state == OK


def test_with_the_control_low_it_says_the_right_side_is_quiet_and_gives_both_commands():
    check = doctor.check_id14_volume(True, "iD14", doctor.id14_volume_values(AT_83), True, RULE)
    assert check.state == FAULT
    assert check.message.startswith("the iD14's right side will be quiet or silent: the control reads 83,83,83,83")
    assert check.remedy.startswith("With the rig down")
    assert "`amixer -c iD14 cset name='Speaker Playback Volume' 127,127,127,127`" in check.remedy
    assert "-c 1 " not in check.remedy
    assert "`sudo alsactl store`" in check.remedy and "docs/guide/audio-interface.md" in check.remedy


def test_with_the_rule_missing_it_says_the_right_side_is_quiet_and_how_to_install_it():
    source = "/home/someone/sushi/tool/spikes/live_rig/51-id14-soft-volume.conf"
    check = doctor.check_id14_volume(True, "iD14", [127] * 4, None, None, rule_source=source)
    assert check.state == FAULT and check.message.startswith("the iD14's right side will be quiet or silent: ")
    assert "no 51-id14-soft-volume.conf was found" in check.message
    assert check.remedy.startswith("With the rig down (both take its links away): ")
    assert f"cp {source} ~/.config/wireplumber/wireplumber.conf.d/" in check.remedy
    assert "systemctl --user restart wireplumber" in check.remedy
    # Installed but not in effect: a restart, not a copy.
    stale = doctor.check_id14_volume(True, "iD14", [127] * 4, False, RULE)
    assert stale.state == FAULT and "though the rule is at" in stale.message
    assert "`systemctl --user restart wireplumber`, then replug the iD14" in stale.remedy


def test_both_missing_are_one_fault_naming_both_the_rule_first_as_the_guide_has_them():
    """The guide's order (audio-interface.md, steps 1 to 4): the rule, so
    PipeWire stops writing the control, then the control and its store."""
    check = doctor.check_id14_volume(True, "iD14", [83] * 4, None, None)
    assert check.state == FAULT
    assert check.message.index("not set") < check.message.index("83,83,83,83")
    remedy = check.remedy
    assert remedy.index("restart wireplumber") < remedy.index("amixer -c iD14 cset") < remedy.index("alsactl store")
    assert "; then `amixer" in remedy
    guide = (Path(__file__).parents[2] / "docs" / "guide" / "audio-interface.md").read_text()
    assert guide.index("wireplumber.conf.d") < guide.index("alsactl store")


def test_with_no_id14_it_is_unchecked_not_a_fault():
    attached = doctor.check_id14_volume(True, None, None, None, None)
    assert (attached.state, attached.remedy) == (UNCHECKED, "plug it in and run doctor again")
    assert "no iD14 is attached" in attached.message
    other = doctor.check_id14_volume(False, None, None, None, None)
    assert other.state == UNCHECKED and "not on an iD14" in other.message


def test_a_control_that_cannot_be_read_is_unchecked_unless_the_rule_is_missing_too():
    unread = doctor.check_id14_volume(True, "iD14", None, True, RULE, why="amixer is not installed (apt: alsa-utils)")
    assert unread.state == UNCHECKED and "amixer is not installed" in unread.message
    assert "amixer -c iD14 cget" in unread.remedy
    assert doctor.check_id14_volume(True, "iD14", None, None, None, why="x").state == FAULT


def test_the_health_line_is_the_fault_and_its_fix_and_nothing_else():
    fault = doctor.check_id14_volume(True, "iD14", [83] * 4, True, RULE)
    line = doctor.id14_warning(fault)
    assert line.startswith(doctor.ID14_HEARD) and "Fix: With the rig down" in line and "`amixer -c iD14 cset" in line
    assert doctor.id14_warning(doctor.check_id14_volume(True, "iD14", [127] * 4, True, RULE)) is None
    assert doctor.id14_warning(doctor.check_id14_volume(True, None, None, None, None)) is None


@pytest.mark.parametrize("amixer, device, rule, state", [
    (AT_0DB, DEVICE, RULE, OK),
    (AT_83, DEVICE, RULE, FAULT),
    (AT_0DB, _device(**{"api.alsa.soft-mixer": None}), None, FAULT),
], ids=["fixed", "control-low", "rule-missing"])
def test_id14_now_reads_the_graph_amixer_and_the_rule(monkeypatch, amixer, device, rule, state):
    asked = []
    monkeypatch.setattr(doctor, "_id14_amixer", lambda card: asked.append(card) or (amixer, ""))
    monkeypatch.setattr(doctor, "_id14_rule_file", lambda: rule)
    check = doctor.id14_now(MachineSpec.load(FROZEN_LAPTOP), _with(device), root=Path("/checkout"))
    assert (check.name, check.state) == ("id14-volume", state)
    assert asked == ["iD14"], "the card the capture's nodes are on, by its id"
    if rule is None:
        assert "cp /checkout/tool/spikes/live_rig/51-id14-soft-volume.conf " in check.remedy


def test_id14_now_with_two_id14s_alike_on_the_monitor_output_reads_neither(monkeypatch):
    monkeypatch.setattr(doctor, "_id14_amixer", lambda card: pytest.fail("amixer was asked"))
    alike = _second_id14("Audient iD14")
    dump = json.dumps([o for o in json.loads(CAPTURED)] + [
        {"id": 900, "type": "PipeWire:Interface:Node", "info": {"props": alike[900]}}])
    check = doctor.id14_now(MachineSpec.load(FROZEN_LAPTOP), dump)
    assert check.state == UNCHECKED and "more than one iD14" in check.message and "iD14, iD14_1" in check.message


def test_the_graph_is_read_once_a_look(monkeypatch):
    calls = []
    real = patchbay._objects
    monkeypatch.setattr(patchbay, "_objects", lambda dump: calls.append(1) or real(dump))
    doctor.id14_now(MachineSpec.load(FROZEN_LAPTOP), _with(DEVICE))
    assert calls == [1]
    assert patchbay.nodes_and_devices(_with(DEVICE)) == (patchbay.nodes_by_id(_with(DEVICE)),
                                                       patchbay.devices_by_id(_with(DEVICE)))


def test_id14_now_with_no_id14_in_the_graph_asks_amixer_nothing(monkeypatch):
    monkeypatch.setattr(doctor, "_id14_amixer", lambda card: pytest.fail("amixer was asked"))
    monkeypatch.setattr(doctor, "_id14_rule_file", lambda: None)
    gone = json.dumps([o for o in json.loads(CAPTURED) if not doctor.is_id14((o.get("info") or {}).get("props") or {})])
    check = doctor.id14_now(MachineSpec.load(FROZEN_LAPTOP), gone)
    assert check.state == UNCHECKED and "no iD14 is attached" in check.message
    assert doctor.id14_now(None, CAPTURED).state == UNCHECKED


def test_id14_now_reads_the_graph_itself_when_doctor_could_not(monkeypatch):
    def broken():
        raise patchbay.PatchbayError(["pw-dump is not installed"])

    monkeypatch.setattr(patchbay, "read_pw_dump", broken)
    check = doctor.id14_now(MachineSpec.load(FROZEN_LAPTOP), None)
    assert check.state == UNCHECKED and "pw-dump is not installed" in check.message


def test_amixer_missing_is_said_as_such(monkeypatch):
    def missing(*a, **k):
        raise FileNotFoundError("amixer")

    monkeypatch.setattr(doctor, "_id14_amixer", REAL_AMIXER)
    monkeypatch.setattr(doctor.subprocess, "run", missing)
    assert doctor._id14_amixer("iD14") == (None, "amixer is not installed (apt: alsa-utils)")


def test_the_rule_is_looked_for_in_wireplumbers_folders(monkeypatch, tmp_path):
    folder = tmp_path / "conf.d"
    monkeypatch.setattr(doctor, "_id14_rule_file", REAL_RULE_FILE)
    monkeypatch.setattr(doctor, "ID14_RULE_DIRS", (str(tmp_path / "nothing"), str(folder)))
    assert doctor._id14_rule_file() is None
    folder.mkdir()
    (folder / doctor.ID14_RULE).write_text("monitor.alsa.rules = []\n")
    assert doctor._id14_rule_file() == str(folder / doctor.ID14_RULE)


def test_the_commands_given_are_the_rules_own():
    """The remedy's commands are the ones the rule's header and the guide
    give, so a fix written in one place is not a different fix in another."""
    header = (Path(__file__).parents[1] / "spikes" / "live_rig" / doctor.ID14_RULE).read_text()
    assert "amixer -c <card> cset name='Speaker Playback Volume' 127,127,127,127" in header
    assert "sudo alsactl store" in header
    assert "systemctl --user restart wireplumber" in header
    assert 'device.name = "~alsa_card.usb-Audient_Audient_iD14*"' in header
    assert doctor.is_id14({"device.name": "alsa_card.usb-Audient_Audient_iD14-00"})


def test_no_test_runs_the_machines_amixer_or_reads_its_wireplumber_folders(tmp_path, monkeypatch):
    """conftest's stand-ins hold for a whole doctor run on an iD14 machine:
    an `amixer` first on the PATH that records being run is never run, and
    the user's folders are not looked in (#405's review)."""
    from rig_fixtures import FROZEN_MACHINE

    bin_dir, ran = tmp_path / "bin", tmp_path / "amixer-ran"
    bin_dir.mkdir()
    fake = bin_dir / "amixer"
    fake.write_text(f"#!/bin/sh\necho \"$@\" >> {ran}\nexit 1\n")
    fake.chmod(fake.stat().st_mode | stat.S_IXUSR)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}")
    looked = []
    monkeypatch.setattr(doctor, "ID14_RULE_DIRS", ())
    real_is_file = Path.is_file
    monkeypatch.setattr(Path, "is_file", lambda self: looked.append(str(self)) or real_is_file(self))
    unread = doctor.id14_now(MachineSpec.load(FROZEN_LAPTOP), _with(DEVICE))
    doctor.run(Path(__file__).parents[2], machine_file=FROZEN_MACHINE)
    assert not ran.exists(), f"amixer was run: {ran.read_text()}"
    assert unread.state == UNCHECKED and "amixer is not run under the tests" in unread.message
    assert not [p for p in looked if "wireplumber" in p]
    # The fake does run, were it asked: what makes its silence a finding.
    assert REAL_AMIXER("iD14")[0] is None and ran.exists()
