"""The set-up screens' decisions (#408): iosetup.py, and the machine file's
`label` and `kind` (machine.py).

Against copies of the frozen machine file (`FROZEN_LAPTOP`, comments and
all), frozen rigs in a temporary checkout, the rig's pw-dump capture and the
real compiler: `check_layout`'s refusals are `rig.compile_rig_draft`'s own.
No machine file of machines/ is read or written.

NOT shown: any of it on the rig, against a live graph, or a save from the
page (there is no page yet).
"""

from __future__ import annotations

import copy
import re
import difflib
import shutil
from pathlib import Path

import pytest
import yaml
from rig_fixtures import FROZEN as RIGS
from rig_fixtures import FROZEN_LAPTOP, FROZEN_SYNTH_MACHINE, FROZEN_SYNTH_RIG

from sushi_rig import iosetup
from sushi_rig.machine import LABEL_MAX, MachineSpec
from sushi_rig.paths import checkout_root
from sushi_rig.rigfile import amp_form_of

FIXTURES = Path(__file__).parent / "fixtures"
CAPTURED = (FIXTURES / "pw-dump-rig.json").read_text()
LAPTOP = FROZEN_LAPTOP.read_text()


def edit(roles=None, controllers=None):
    return iosetup.edit_request({"roles": roles or {}, "controllers": controllers or {}})


def comments(text):
    return [line.strip() for line in text.splitlines() if line.strip().startswith("#")]


def changed_lines(before, after):
    return [line for line in difflib.unified_diff(before.splitlines(), after.splitlines(), lineterm="", n=0)
            if line[:1] in "+-" and not line.startswith(("+++", "---"))]


@pytest.fixture
def root(tmp_path):
    """A checkout's config/rigs/ with two frozen rigs: guitar_vocal uses
    guitar-in, vocal-in and monitor-out."""
    rigs = tmp_path / "config" / "rigs"
    rigs.mkdir(parents=True)
    for name in ("guitar_vocal", "accustomed"):
        shutil.copy(RIGS / f"{name}.yaml", rigs / f"{name}.yaml")
    return tmp_path


def rig(name):
    return yaml.safe_load((RIGS / f"{name}.yaml").read_text())


# --------------------------------------------------------------------------- #
# label and kind, as `machine check` checks them
# --------------------------------------------------------------------------- #

def with_role(**fields):
    data = yaml.safe_load(LAPTOP)
    data["roles"]["guitar-in"].update(fields)
    return MachineSpec.from_text(yaml.safe_dump(data, allow_unicode=True))


def test_a_label_and_a_kind_are_part_of_a_valid_machine_file():
    assert with_role(label="iD14 input 1", kind="instrument").validate() == []
    for kind in ("instrument", "mic", "output"):
        assert with_role(kind=kind).validate() == []


@pytest.mark.parametrize("kind", ["guitar", "", None, 3, "Instrument"])
def test_a_kind_is_one_of_three(kind):
    problems = with_role(kind=kind).validate()
    assert problems == [f"role 'guitar-in': kind must be one of instrument, mic, output (got {kind!r})"]


@pytest.mark.parametrize("label, why", [
    ("", "label must be some text"),
    ("   ", "label must be some text"),
    (7, "label must be some text"),
    (" padded", "must be one line, with no space at either end"),
    ("two\nlines", "must be one line"),
    ("in\t1", "no tab or other control character"),
    ("in\u200b1", "no tab or other control character"),
    ("x" * (LABEL_MAX + 1), f"at most {LABEL_MAX} fit a row"),
])
def test_a_label_is_one_short_line(label, why):
    problems = with_role(label=label).validate()
    assert len(problems) == 1 and problems[0].startswith("role 'guitar-in': label") and why in problems[0], problems


def test_a_controller_may_have_a_label_and_it_is_checked_as_a_roles_is():
    data = yaml.safe_load(LAPTOP)
    data["controllers"]["fbv"]["label"] = "FBV"
    assert MachineSpec.from_text(yaml.safe_dump(data)).validate() == []
    data["controllers"]["fbv"]["label"] = ""
    assert MachineSpec.from_text(yaml.safe_dump(data)).validate() == [
        "controller 'fbv': label must be some text (got '')"]


def test_an_instrument_may_have_a_label_too():
    # #286's pickup is a controller of type instrument, with keys of its own:
    # the Devices screen labels it as it does the pedal.
    data = yaml.safe_load(LAPTOP)
    data["controllers"]["pickup"] = {"type": "instrument", "port": "PICKUP-CLIENT:PICKUP-PORT", "mode": "poly",
                                     "label": "The pickup"}
    spec = MachineSpec.from_text(yaml.safe_dump(data))
    assert spec.validate() == []
    assert spec.labels()["pickup"] == "The pickup"
    data["controllers"]["pickup"]["label"] = " padded"
    assert MachineSpec.from_text(yaml.safe_dump(data)).validate() == [
        "controller 'pickup': label ' padded' must be one line, with no space at either end"]


def test_a_role_still_refuses_a_key_it_does_not_know():
    assert with_role(colour="red").validate() == [
        "role 'guitar-in': unknown key 'colour' (expected ports, mono_to_stereo, label, kind)"]


def test_labels_default_to_the_key_and_kinds_are_as_written():
    spec = with_role(label="iD14 input 1", kind="instrument")
    assert spec.labels()["guitar-in"] == "iD14 input 1"
    assert spec.labels()["monitor-out"] == "monitor-out"
    assert spec.labels()["fbv"] == "fbv"
    assert spec.role_kinds() == {"guitar-in": "instrument", "vocal-in": None, "monitor-out": None}


def test_a_machine_file_read_from_text_is_read_as_load_reads_it(tmp_path):
    copy_of = tmp_path / "m.yaml"
    copy_of.write_text(LAPTOP)
    loaded, from_text = MachineSpec.load(copy_of), MachineSpec.from_text(LAPTOP, copy_of)
    assert loaded == from_text
    assert MachineSpec.from_text(LAPTOP).source is None


# --------------------------------------------------------------------------- #
# An edit of the machine file
# --------------------------------------------------------------------------- #

def test_a_label_and_kind_added_change_only_their_own_lines_and_keep_every_comment():
    done = iosetup.machine_edit(LAPTOP, edit({"guitar-in": {
        "ports": ["Audient iD14:capture_AUX0"], "mono_to_stereo": True, "label": "iD14 input 1",
        "kind": "instrument"}}), None)
    assert done["problems"] == []
    assert changed_lines(LAPTOP, done["text"]) == ["+    label: iD14 input 1", "+    kind: instrument"]
    assert comments(done["text"]) == comments(LAPTOP)


def test_a_role_written_short_stays_short_until_it_says_more():
    ports = ["Audient iD14:playback_FL", "Audient iD14:playback_FR"]
    same = iosetup.machine_edit(LAPTOP, edit({"monitor-out": {"ports": ports}}), None)
    assert same["text"] == LAPTOP
    labelled = iosetup.machine_edit(LAPTOP, edit({"monitor-out": {"ports": ports, "label": "Monitors"}}), None)
    assert labelled["problems"] == []
    assert yaml.safe_load(labelled["text"])["roles"]["monitor-out"] == {"ports": ports, "label": "Monitors"}
    assert comments(labelled["text"]) == comments(LAPTOP)


def test_a_port_named_on_the_screen_is_a_new_role_and_nothing_else_changes():
    mic = {"ports": ["RØDE NT-USB Mini:capture_MONO"], "mono_to_stereo": True, "label": "RØDE mic", "kind": "mic"}
    done = iosetup.machine_edit(LAPTOP, edit({"usb-mic": mic}), None)
    assert done["problems"] == []
    after, before = yaml.safe_load(done["text"]), yaml.safe_load(LAPTOP)
    assert after["roles"].pop("usb-mic") == mic
    assert after == before
    assert all(line.startswith("+") for line in changed_lines(LAPTOP, done["text"]))


@pytest.mark.parametrize("key", ["USB mic", "usb_mic", "-mic", "mic-", "", "mic--in"])
def test_a_new_roles_name_is_one_a_rig_can_use(key):
    done = iosetup.machine_edit(LAPTOP, edit({key: {"ports": ["RØDE NT-USB Mini:capture_MONO"]}}), None)
    assert done["text"] is None
    assert done["problems"] == [f"{key!r} is not a name a rig can use: lowercase letters and digits, "
                                "words joined by -"]


def test_a_role_a_rig_uses_cannot_be_unnamed_and_one_no_rig_uses_can(root):
    refused = iosetup.machine_edit(LAPTOP, edit({"vocal-in": None}), root)
    assert refused["text"] is None
    assert refused["problems"] == ["vocal-in cannot go: guitar_vocal uses it. Change the rig first"]
    (root / "config" / "rigs" / "guitar_vocal.yaml").unlink()
    done = iosetup.machine_edit(LAPTOP, edit({"vocal-in": None}), root)
    assert done["problems"] == []
    assert "vocal-in" not in yaml.safe_load(done["text"])["roles"]
    # Its comment goes with it, and no other.
    assert set(comments(LAPTOP)) - set(comments(done["text"])) == {
        "# The vocal mic, on the second analogue input. Mic gain and phantom power are",
        "# the interface's business, not the rig's."}


def test_which_rigs_name_which_role_is_read_from_the_files_as_they_stand(root):
    rigs, unread = iosetup.rig_files(root)
    assert sorted(rigs) == ["accustomed", "guitar_vocal"] and unread == []
    assert iosetup.rigs_naming(rigs, ["guitar-in", "vocal-in", "monitor-out", "keys-in"]) == {
        "guitar-in": ["accustomed", "guitar_vocal"], "monitor-out": ["accustomed", "guitar_vocal"],
        "vocal-in": ["guitar_vocal"]}
    # Anywhere in the data: the shared amp's `input`, a key not known yet,
    # and a mapping's key (#418 review, L4).
    assert iosetup.rigs_naming({"r": {"amp": {"input": "keys-in"}}, "s": {"x": [{"y": "keys-in"}]},
                                "t": {"sends": {"keys-in": {"level": 0}}}, "u": {"keys-in-2": 1}},
                               ["keys-in"]) == {"keys-in": ["r", "s", "t"]}
    (root / "config" / "rigs" / "broken.yaml").write_text("channels: [\n")
    (root / "config" / "rigs" / "listed.yaml").write_text("- a list\n")
    assert iosetup.rig_files(root)[1] == ["broken", "listed"]


def test_a_rig_that_will_not_read_holds_back_a_role_taken_away_or_rewired_not_a_label(root):
    """#418 review, L3: what a broken rig names is not known, so a role it
    might name is not taken away or rewired under it."""
    (root / "config" / "rigs" / "broken.yaml").write_text("channels: [\n")
    why = "broken will not read, so which roles it names is not known: mend it before taking a role away or rewiring one"
    assert iosetup.machine_edit(LAPTOP, edit({"vocal-in": None}), root)["problems"] == [
        why, "vocal-in cannot go: guitar_vocal uses it. Change the rig first"]
    assert iosetup.machine_edit(LAPTOP, edit({"monitor-out": {"ports": ["Audient iD14:playback_FL"]}}),
                                root)["problems"][0] == why
    assert iosetup.machine_edit(LAPTOP, edit({"monitor-out": {"label": "Monitors"}}), root)["problems"] == []


@pytest.mark.parametrize("change, rigs", [
    # Made stereo, as the Devices screen's "Stereo, with the next port" writes it.
    ({"guitar-in": {"ports": ["Audient iD14:capture_AUX0", "Audient iD14:capture_AUX1"], "mono_to_stereo": None}},
     ["accustomed", "guitar_vocal"]),
    ({"monitor-out": {"ports": ["Audient iD14:playback_FL"]}}, ["accustomed", "guitar_vocal"]),
    ({"vocal-in": {"ports": ["Audient iD14:capture_AUX1", "Audient iD14:capture_AUX2"], "mono_to_stereo": None}},
     ["guitar_vocal"]),
])
def test_a_role_rewired_so_a_rig_naming_it_would_not_come_up_is_refused_naming_the_rig(root, change, rigs):
    """#418 review, H1: `machine check` passed these, and the rigs failed
    at their next start. Each rig naming the role is compiled and wired
    against the edited file, and refused in the compiler's words."""
    done = iosetup.machine_edit(LAPTOP, edit(change), root)
    assert done["text"] is None
    assert [p.split(" would not come up: ")[0] for p in done["problems"]] == rigs
    assert all("engine channel" in p or "pair" in p or "stereo" in p for p in done["problems"]), done["problems"]


def test_mono_to_stereo_taken_from_a_role_a_stereo_channel_is_on_is_refused(root):
    """`mono_to_stereo` is wiring as well as ports: a stereo channel on a
    one-port role stands on it."""
    # A rig that comes up as the machine file is: kind and schema_version
    # included (without them it never came up, and the test passed on that).
    (root / "config" / "rigs" / "wide.yaml").write_text(yaml.safe_dump({
        "kind": "rig", "schema_version": 1, "name": "wide", "channels": [{"name": "board", "input": "guitar-in", "width": "stereo", "chain": []}],
        "master": {"output": "monitor-out"}}))
    assert iosetup.machine_edit(LAPTOP, edit({"guitar-in": {"label": "In 1"}}), root)["problems"] == []
    done = iosetup.machine_edit(LAPTOP, edit({"guitar-in": {"mono_to_stereo": None}}), root)
    assert [p.split(" would not come up: ")[0] for p in done["problems"]] == ["wide"], done["problems"]
    assert done["warnings"] == []


def test_a_role_rewired_that_every_rig_naming_it_still_wires_with_is_saved(root):
    done = iosetup.machine_edit(LAPTOP, edit({"vocal-in": {"ports": ["Audient iD14:capture_AUX2"]}}), root)
    assert done["problems"] == []
    assert yaml.safe_load(done["text"])["roles"]["vocal-in"]["ports"] == ["Audient iD14:capture_AUX2"]


def test_a_label_or_a_new_role_compiles_no_rig(root, monkeypatch):
    """#418 review, M3: config/rigs/ is read only for a role taken away or rewired."""
    monkeypatch.setattr(iosetup, "rig_files", lambda root: pytest.fail("read the rigs for a label"))
    assert iosetup.machine_edit(LAPTOP, edit({"guitar-in": {"label": "In 1"}, "usb-mic": {
        "ports": ["RØDE NT-USB Mini:capture_MONO"]}}), root)["problems"] == []


def test_a_kind_the_graphs_ports_contradict_is_refused_and_none_without_a_graph():
    """#418 review, M1: `guitar-in kind: output` was saved."""
    directions = {"Audient iD14:capture_AUX0": "out", "Audient iD14:playback_FL": "in", "Audient iD14:playback_FR": "in"}
    graph = lambda: directions  # noqa: E731
    assert iosetup.machine_edit(LAPTOP, edit({"guitar-in": {"kind": "output"}}), None, graph=graph)[
        "problems"] == ["guitar-in cannot be an output: its ports are ones the rig reads from"]
    assert iosetup.machine_edit(LAPTOP, edit({"monitor-out": {"kind": "mic"}}), None, graph=graph)[
        "problems"] == ["monitor-out cannot be a mic: its ports are ones the rig writes to"]
    done = iosetup.machine_edit(LAPTOP, edit({"guitar-in": {"kind": "instrument"}}), None, graph=graph)
    assert done["problems"] == [] and done["warnings"] == []


def broken_on_vocal_in():
    """The laptop's file with vocal-in given two ports and no
    `mono_to_stereo`: guitar_vocal's mono vocal channel already cannot be
    wired on it (#432's review)."""
    data = yaml.safe_load(LAPTOP)
    data["roles"]["vocal-in"] = {"ports": ["Audient iD14:capture_AUX1", "Audient iD14:capture_AUX2"]}
    return yaml.safe_dump(data, sort_keys=False)


def test_a_rig_already_broken_on_one_role_is_refused_when_the_edit_breaks_another(root):
    """#432's review: with guitar_vocal already failing on vocal-in, an edit
    that broke it on guitar-in too was saved with only a warning, and once
    vocal-in was mended the rig still would not start. A failure that says
    more than the one before is the edit's: refused, naming what it adds."""
    broken = broken_on_vocal_in()
    # guitar-in made a stereo pair: guitar_vocal's guitar channel is mono.
    done = iosetup.machine_edit(broken, edit({"guitar-in": {
        "ports": ["Audient iD14:capture_AUX0", "Audient iD14:capture_AUX3"], "mono_to_stereo": None}}), root)
    assert done["text"] is None
    refused = [p for p in done["problems"] if p.startswith("guitar_vocal would not come up: ")]
    assert len(refused) == 1, done["problems"]
    assert "role 'guitar-in'" in refused[0] and "role 'vocal-in'" not in refused[0], refused[0]
    assert not any(w.startswith("guitar_vocal") for w in done["warnings"]), done["warnings"]


def test_a_rig_broken_the_same_way_before_and_after_is_a_warning_that_the_change_adds_nothing(root):
    broken = broken_on_vocal_in()
    done = iosetup.machine_edit(broken, edit({"vocal-in": {"ports": ["Audient iD14:capture_AUX1",
                                                                     "Audient iD14:capture_AUX3"]}}), root)
    assert done["problems"] == [] and done["text"] is not None
    said = [w for w in done["warnings"] if w.startswith("guitar_vocal")]
    assert len(said) == 1 and said[0].startswith(
        "guitar_vocal does not come up on this machine as it is, and this change adds no problem to it: "), said
    assert "role 'vocal-in' has 2 port(s)" in said[0]


def test_a_kind_not_checked_is_saved_with_a_warning_that_says_so():
    """#418 review, L2: offline, or with the role's ports unplugged, a kind
    change was a plain 200."""
    offline = iosetup.machine_edit(LAPTOP, edit({"guitar-in": {"kind": "output"}}), None, graph=lambda: None)
    assert offline["problems"] == [] and offline["warnings"] == [
        "guitar-in's kind was not checked: there is no graph to read"]
    unplugged = iosetup.machine_edit(LAPTOP, edit({"guitar-in": {"kind": "output"}}), None,
                                     graph=lambda: {"Audient iD14:playback_FL": "in"})
    assert unplugged["problems"] == [] and unplugged["warnings"] == [
        "guitar-in's kind was not checked: its ports are not plugged in"]


def test_the_graph_is_read_only_for_a_kind_or_its_ports_changed():
    """#418 review, L3: a pw-dump ran for any edit that gave `ports` or
    `kind`, changed or not. Now only for a role with a kind written whose
    kind or ports change."""
    asked = []

    def graph():
        asked.append(1)
        return {}

    kinded = iosetup.machine_edit(LAPTOP, edit({"guitar-in": {"kind": "instrument"}}), None, graph=graph)["text"]
    asked.clear()
    same = {"ports": ["Audient iD14:capture_AUX0"], "kind": "instrument", "label": "In 1"}
    for change in ({"guitar-in": same},                                         # ports and kind given, unchanged
                   {"vocal-in": {"ports": ["Audient iD14:capture_AUX2"]}},       # ports changed, no kind written
                   {"guitar-in": {"mono_to_stereo": None}}):                     # neither kind nor ports
        iosetup.machine_edit(kinded, edit(change), None, graph=graph)
    assert asked == []
    iosetup.machine_edit(kinded, edit({"guitar-in": {"ports": ["Audient iD14:capture_AUX2"]}}), None, graph=graph)
    iosetup.machine_edit(LAPTOP, edit({"usb-mic": {"ports": ["RØDE NT-USB Mini:capture_MONO"], "kind": "mic"}}),
                         None, graph=graph)
    assert len(asked) == 2


def test_a_rig_broken_before_the_edit_is_a_warning_not_a_refusal(root):
    """#418 review, L1: a rig that already fails to come up (a plugin
    missing, a device this machine lacks) blocked every rewire of a role it
    names. Only a rig the edit breaks is refused."""
    raw = rig("guitar_vocal")
    raw["channels"][0]["chain"].append({"name": "gone", "uri": "urn:invented:not-a-plugin"})
    (root / "config" / "rigs" / "guitar_vocal.yaml").write_text(yaml.safe_dump(raw))
    done = iosetup.machine_edit(LAPTOP, edit({"vocal-in": {"ports": ["Audient iD14:capture_AUX2"]}}), root)
    assert done["problems"] == [] and done["text"] is not None
    assert len(done["warnings"]) == 1 and done["warnings"][0].startswith(
        "guitar_vocal does not come up on this machine as it is, so this change could not be checked against it: ")
    # One the edit breaks is still refused beside it.
    stereo = {"monitor-out": {"ports": ["Audient iD14:playback_FL"]}}
    done = iosetup.machine_edit(LAPTOP, edit(stereo), root)
    assert [p.split(" would not come up: ")[0] for p in done["problems"]] == ["accustomed"]
    assert [w.split(" does not come up")[0] for w in done["warnings"]] == ["guitar_vocal"]


def test_a_role_edit_patches_what_it_names_and_keeps_the_rest():
    """#418 review, L4: an edit of the ports dropped the label and kind."""
    labelled = iosetup.machine_edit(LAPTOP, edit({"guitar-in": {"label": "In 1", "kind": "instrument"}}), None)
    moved = iosetup.machine_edit(labelled["text"], edit({"guitar-in": {"ports": ["Audient iD14:capture_AUX2"]}}), None)
    assert yaml.safe_load(moved["text"])["roles"]["guitar-in"] == {
        "ports": ["Audient iD14:capture_AUX2"], "mono_to_stereo": True, "label": "In 1", "kind": "instrument"}
    unlabelled = iosetup.machine_edit(moved["text"], edit({"guitar-in": {"label": None, "mono_to_stereo": None}}), None)
    assert yaml.safe_load(unlabelled["text"])["roles"]["guitar-in"] == {
        "ports": ["Audient iD14:capture_AUX2"], "kind": "instrument"}
    assert iosetup.machine_edit(LAPTOP, edit({"new-in": {"label": "New"}}), None)["problems"] == [
        "role 'new-in' is new: give its ports"]


def test_an_edit_machine_check_refuses_is_refused_in_its_words():
    done = iosetup.machine_edit(LAPTOP, edit({"guitar-in": {"ports": ["no colon"]}}), None, "laptop.yaml")
    assert done["text"] is None
    assert done["problems"] == ["laptop.yaml: role 'guitar-in': port 'no colon' is not in <client>:<port> form"]
    done = iosetup.machine_edit(LAPTOP, edit({"guitar-in": {"ports": ["A:b"], "kind": "drum"}}), None)
    assert done["problems"] == [
        "the machine file: role 'guitar-in': kind must be one of instrument, mic, output (got 'drum')"]


def test_a_controllers_port_and_label_change_and_nothing_else_of_it():
    done = iosetup.machine_edit(LAPTOP, edit(controllers={"fbv": {"port": "FBV Express Mk II:Port 2",
                                                                    "label": "FBV"}}), None)
    assert done["problems"] == []
    after, before = yaml.safe_load(done["text"]), yaml.safe_load(LAPTOP)
    assert after["controllers"]["fbv"] == {**before["controllers"]["fbv"], "port": "FBV Express Mk II:Port 2",
                                           "label": "FBV"}
    assert comments(done["text"]) == comments(LAPTOP)
    unlabelled = iosetup.machine_edit(done["text"], edit(controllers={"fbv": {"label": None}}), None)
    assert "label" not in yaml.safe_load(unlabelled["text"])["controllers"]["fbv"]


def test_a_controller_is_not_added_from_the_screen():
    done = iosetup.machine_edit(LAPTOP, edit(controllers={"pickup": {"port": "P:Q"}}), None)
    assert done["problems"] == ["there is no controller 'pickup': the screen names a controller's port, and "
                                "does not add one"]


@pytest.mark.parametrize("body, why", [
    ([], "the body must be a JSON object"),
    ({"interface": "x"}, "unknown key 'interface'"),
    ({"roles": []}, "must each be an object"),
    ({"roles": {"guitar-in": {}}}, "give what changes"),
    ({"roles": {"guitar-in": "x"}}, "give what changes"),
    ({"roles": {"guitar-in": {"ports": [], "colour": 1}}}, "unknown key 'colour'"),
    # #418 review, L1: ports a list of text, or a 400 (a dict was taken; None and an int were 500s).
    ({"roles": {"guitar-in": {"ports": {"a": "b"}}}}, "ports must be a list of port names"),
    ({"roles": {"guitar-in": {"ports": None}}}, "ports must be a list of port names"),
    ({"roles": {"guitar-in": {"ports": 3}}}, "ports must be a list of port names"),
    ({"roles": {"guitar-in": {"ports": []}}}, "ports must be a list of port names"),
    ({"roles": {"guitar-in": {"ports": ["A:b", 4]}}}, "ports must be a list of port names"),
    ({"roles": {"guitar-in": {"ports": ["A:b\tc"]}}}, "control character"),
    # #418 review, L6: a tab or other control character in a label.
    ({"roles": {"guitar-in": {"label": "In\t1"}}}, "tab or other control character"),
    ({"roles": {"guitar-in": {"label": "In\u200b1"}}}, "tab or other control character"),
    ({"roles": {"guitar-in": {"label": 3}}}, "label must be text or null"),
    ({"controllers": {"fbv": {"label": "F\x07BV"}}}, "tab or other control character"),
    ({"controllers": {"fbv": {"port": 7}}}, "port must be text or null"),
    ({"controllers": {"fbv": {"channel": 1}}}, "only its port and label, not 'channel'"),
    ({"controllers": {"fbv": {}}}, "its port or its label"),
])
def test_an_edit_of_the_wrong_shape_is_refused_before_anything_is_read(body, why):
    with pytest.raises(iosetup.EditRequestError, match=why):
        iosetup.edit_request(body)


def test_an_edit_that_changes_nothing_gives_the_file_back_as_it_was():
    data = yaml.safe_load(LAPTOP)
    done = iosetup.machine_edit(LAPTOP, edit({"guitar-in": data["roles"]["guitar-in"]}), None)
    assert done == {"text": LAPTOP, "data": data, "problems": [], "warnings": []}


# --------------------------------------------------------------------------- #
# The devices
# --------------------------------------------------------------------------- #

def test_each_port_says_which_role_names_it_and_which_way_it_goes():
    answer = iosetup.devices_answer(MachineSpec.from_text(LAPTOP), CAPTURED)
    id14 = next(d for d in answer["devices"] if d["name"] == "Audient iD14")
    ports = {p["alias"]: p for p in id14["ports"]}
    assert ports["Audient iD14:capture_AUX0"]["named"] == [{"role": "guitar-in", "label": "guitar-in"}]
    assert ports["Audient iD14:capture_AUX0"]["direction"] == "from"
    assert ports["Audient iD14:playback_FL"]["named"] == [{"role": "monitor-out", "label": "monitor-out"}]
    assert ports["Audient iD14:playback_FL"]["direction"] == "to"
    assert ports["Audient iD14:capture_AUX2"]["named"] == []


def test_roles_are_plugged_in_or_not_and_their_kind_is_read_from_the_graph():
    answer = iosetup.devices_answer(MachineSpec.from_text(LAPTOP), CAPTURED)
    assert {r: (v["present"], v["kind"], v["kind_written"]) for r, v in answer["roles"].items()} == {
        "guitar-in": (True, "instrument", False), "vocal-in": (True, "instrument", False),
        "monitor-out": (True, "output", False)}


def test_a_controller_not_plugged_in_is_a_warning():
    # The capture has neither pedal board plugged in.
    answer = iosetup.devices_answer(MachineSpec.from_text(LAPTOP), CAPTURED)
    assert {c: v["present"] for c, v in answer["controllers"].items()} == {"mpd218": False, "fbv": False}
    assert answer["warnings"] == [
        "mpd218 (mpd218): MPD218:MPD218 Port A is not plugged in",
        "fbv (fbv): FBV Express Mk II:FBV Express Mk II MIDI 1 is not plugged in"]


def test_a_role_whose_port_is_gone_or_whose_kind_is_the_wrong_way_is_a_warning():
    data = yaml.safe_load(LAPTOP)
    data["roles"]["guitar-in"] = {"ports": ["Scarlett 4i4:capture_AUX0"], "label": "Front 1"}
    data["roles"]["vocal-in"]["kind"] = "output"
    data["roles"]["monitor-out"] = {"ports": data["roles"]["monitor-out"], "kind": "mic"}
    answer = iosetup.devices_answer(MachineSpec.from_text(yaml.safe_dump(data, sort_keys=False)), CAPTURED)
    assert answer["roles"]["guitar-in"]["missing"] == ["Scarlett 4i4:capture_AUX0"]
    assert answer["warnings"][:3] == [
        "Front 1 (guitar-in): Scarlett 4i4:capture_AUX0 is not plugged in",
        "vocal-in (vocal-in) is an output, but its ports are ones the rig reads from",
        "monitor-out (monitor-out) is a mic, but its ports are ones the rig writes to"]


def test_without_a_graph_the_roles_are_still_given_and_nothing_is_said_to_be_missing():
    answer = iosetup.devices_answer(MachineSpec.from_text(LAPTOP), None, "pw-dump is not installed")
    assert answer["devices"] is None and answer["graph_error"] == "pw-dump is not installed"
    assert {v["present"] for v in answer["roles"].values()} == {None}
    assert {v["present"] for v in answer["controllers"].values()} == {None}
    assert answer["warnings"] == []
    # And the kind from the role's name.
    assert answer["roles"]["monitor-out"]["kind"] == "output"


# --------------------------------------------------------------------------- #
# A layout
# --------------------------------------------------------------------------- #

def test_a_rig_that_fits_shows_which_input_and_output_each_track_takes(tmp_path):
    laid = iosetup.check_layout(rig("guitar_vocal"), LAPTOP, checkout_root(), tmp_path)
    assert laid["ok"] and laid["refused"] == []
    layout = laid["layout"]
    assert [row["tracks"] for row in layout["inputs"]] == [["guitar"], ["vocal"], [], [], [], [], [], ["tuner"]]
    assert [row["tracks"] for row in layout["outputs"]] == [
        ["master"], ["master"], ["guitar"], ["guitar"], ["vocal"], ["vocal"], [], []]
    assert layout["counts"] == {"inputs": 3, "outputs": 6, "tracks": 4}
    assert layout["limits"] == {"inputs": 8, "outputs": 8, "tracks": 32}
    assert [(t["name"], t["source"]) for t in layout["tracks"]] == [
        ("guitar", "guitar-in"), ("vocal", "vocal-in"), ("tuner", "guitar-in"), ("master", None)]


def test_a_synth_channel_takes_a_track_and_its_stem_but_no_sushi_input(tmp_path):
    # #286: a channel played by the pickup is fed MIDI, not one of Sushi's 8 inputs.
    raw = yaml.safe_load(Path(FROZEN_SYNTH_RIG).read_text())
    laid = iosetup.check_layout(raw, Path(FROZEN_SYNTH_MACHINE).read_text(), checkout_root(), tmp_path)
    assert laid["ok"], laid["refused"]
    layout = laid["layout"]
    assert [row["tracks"] for row in layout["inputs"]] == [["guitar"], [], [], [], [], [], [], ["tuner"]]
    assert layout["counts"] == {"inputs": 2, "outputs": 8, "tracks": 5}
    assert [(t["name"], t["inputs"]) for t in layout["tracks"] if t["name"] in ("pad", "bass")] == [
        ("pad", []), ("bass", [])]


def test_a_rig_past_sushis_outputs_is_refused_in_the_compilers_words(tmp_path):
    raw = rig("guitar_vocal")
    raw["channels"] += [dict(copy.deepcopy(raw["channels"][1]), name=f"v{n}", chain=[]) for n in (2, 3)]
    laid = iosetup.check_layout(raw, LAPTOP, checkout_root(), tmp_path)
    assert not laid["ok"] and laid["layout"] is None
    assert laid["refused"] == [
        "guitar_vocal.yaml: 4 channels need 10 outputs — 2 for the master and 2 for each channel's stem — "
        "and Sushi has 8, so a rig has at most 3 channels"]


def test_a_rig_on_a_role_the_edited_machine_lacks_is_the_patchbays_refusal_and_naming_it_fixes_it(tmp_path):
    raw = rig("guitar_vocal")
    raw["channels"][1]["input"] = "usb-mic"
    laid = iosetup.check_layout(raw, LAPTOP, checkout_root(), tmp_path)
    assert not laid["ok"]
    assert any("role 'usb-mic' feeds a track but the machine file does not define it" in r for r in laid["refused"])
    named = iosetup.machine_edit(LAPTOP, edit({"usb-mic": {"ports": ["RØDE NT-USB Mini:capture_MONO"],
                                                           "mono_to_stereo": True}}), None)
    assert iosetup.check_layout(raw, named["text"], checkout_root(), tmp_path)["ok"]


def _grouped_synth_rig(channels: int) -> dict:
    """The synth fixture with three recording groups and synth channels
    (#286, no Sushi input each) to `channels`, so Sushi's 32 tracks are
    reached before its 8 inputs or outputs."""
    raw = yaml.safe_load(Path(FROZEN_SYNTH_RIG).read_text())
    raw["recording"] = {"groups": ["one", "two", "three"]}
    bass = raw["channels"][2]
    for n in range(1, channels - len(raw["channels"]) + 1):
        added = dict(copy.deepcopy(bass), name=f"synth{n}", group="two")
        for plugin in added["chain"]:
            plugin["name"] = f"{plugin['name']}_{n}"
        raw["channels"].append(added)
    return raw


def test_a_grouped_rig_past_sushis_tracks_is_refused_with_the_compilers_arithmetic(tmp_path):
    """#416's L1, the screen's half: the set-up screen and the compiler give
    one answer on Sushi's 32 tracks. 27 synth channels, the tuner, three
    groups and the master are 32 and fit; one more channel is the
    compiler's refusal, in its words and with its sum, and nothing else."""
    from sushi_rig import rigfile

    machine = Path(FROZEN_SYNTH_MACHINE).read_text()
    fits = iosetup.check_layout(_grouped_synth_rig(27), machine, checkout_root(), tmp_path)
    assert fits["ok"], fits["refused"]
    assert fits["layout"]["counts"]["tracks"] == iosetup.MAX_TRACKS == rigfile.MAX_TRACKS == 32
    assert sum(rigfile.track_count(rigfile.parse_rig(_grouped_synth_rig(27))).values()) == 32
    raw = _grouped_synth_rig(28)
    with pytest.raises(rigfile.RigFileError) as compiler:
        rigfile.parse_rig(copy.deepcopy(raw))
    laid = iosetup.check_layout(raw, machine, checkout_root(), tmp_path)
    assert not laid["ok"] and laid["layout"] is None
    assert laid["refused"] == [f"pad-and-bass.yaml: {compiler.value}"]
    assert laid["refused"] == [
        "pad-and-bass.yaml: the rig needs 33 tracks (28 channels + 1 for the tuner + 3 recording groups + "
        "1 master) and Sushi holds 32: with this tuner and these groups, a rig has at most 27 channels"]


# The target layout of #408 (24 Dec), as a fixture, on the frozen laptop
# machine with a USB mic named as the screen names one: the interface's
# input 1 through its own amp on in 0 and dry on in 1, its input 2 the same
# on in 2 and 3, the mic on in 4, the tuner on in 7, and three recording
# groups. Not anyone's rig file.
TARGET_AMP = {"plugin": "nam", "model": "amp/models/Neve 2.nam"}
TARGET_RIG = {
    "kind": "rig", "schema_version": 1, "name": "target",
    "recording": {"groups": ["a", "b", "c"]},
    "channels": [
        {"name": "in1_amp", "input": "guitar-in", "width": "mono", "amp": TARGET_AMP, "group": "a", "chain": []},
        {"name": "in1_dry", "input": "guitar-in", "width": "mono", "group": "a", "chain": []},
        {"name": "in2_amp", "input": "vocal-in", "width": "mono", "amp": TARGET_AMP, "group": "b", "chain": []},
        {"name": "in2_dry", "input": "vocal-in", "width": "mono", "group": "b", "chain": []},
        {"name": "mic", "input": "usb-mic", "width": "mono", "group": "c", "chain": []},
    ],
    "master": {"output": "monitor-out", "chain": []},
}


def _target_machine() -> str:
    named = iosetup.machine_edit(LAPTOP, edit({"usb-mic": {"ports": ["RØDE NT-USB Mini:capture_MONO"],
                                                           "mono_to_stereo": True}}), None)
    assert named["problems"] == [], named["problems"]
    roles = set(yaml.safe_load(named["text"])["roles"])
    used = {c["input"] for c in TARGET_RIG["channels"]} | {TARGET_RIG["master"]["output"]}
    assert used <= roles, f"the rig names roles the machine lacks: {sorted(used - roles)}"
    return named["text"]


def _ungrouped(raw: dict) -> dict:
    raw = copy.deepcopy(raw)
    raw.pop("recording")
    for channel in raw["channels"]:
        channel.pop("group")
    return raw


def test_the_target_layout_fits_with_its_recording_groups(tmp_path):
    """#408's target layout, five channels on three groups: it fits Sushi's
    8 outputs because a channel in a group has no stem of its own, so the
    outputs are the master's and the groups', two each."""
    laid = iosetup.check_layout(copy.deepcopy(TARGET_RIG), _target_machine(), checkout_root(), tmp_path)
    assert laid["ok"], laid["refused"]
    layout = laid["layout"]
    assert [row["tracks"] for row in layout["inputs"]] == [
        ["in1_amp"], ["in1_dry"], ["in2_amp"], ["in2_dry"], ["mic"], [], [], ["tuner"]]
    assert [row["tracks"] for row in layout["outputs"]] == [
        ["master"], ["master"], ["group_a"], ["group_a"], ["group_b"], ["group_b"], ["group_c"], ["group_c"]]
    assert layout["counts"] == {"inputs": 6, "outputs": 8, "tracks": 10}


def test_the_target_layout_without_its_groups_is_refused_in_the_compilers_words(tmp_path):
    """The same five channels with no groups need a stem each, 12 outputs:
    the compiler refuses them, and the screen gives its words as they are."""
    from sushi_rig import rigfile

    bare = _ungrouped(TARGET_RIG)
    with pytest.raises(rigfile.RigFileError) as compiler:
        rigfile.parse_rig(copy.deepcopy(bare))
    laid = iosetup.check_layout(bare, _target_machine(), checkout_root(), tmp_path)
    assert not laid["ok"] and laid["layout"] is None
    assert laid["refused"] == [f"target.yaml: {compiler.value}"]
    assert laid["refused"] == [
        "target.yaml: 5 channels need 12 outputs — 2 for the master and 2 for each channel's stem — "
        "and Sushi has 8, so a rig has at most 3 channels"]


def test_the_target_layout_with_a_fourth_recording_group_is_refused(tmp_path):
    """Three groups and the master are Sushi's 8 outputs: a fourth group,
    with a channel in it, is the compiler's refusal, word for word."""
    from sushi_rig import rigfile

    raw = copy.deepcopy(TARGET_RIG)
    raw["recording"]["groups"].append("d")
    raw["channels"][1]["group"] = "d"
    with pytest.raises(rigfile.RigFileError) as compiler:
        rigfile.parse_rig(copy.deepcopy(raw))
    laid = iosetup.check_layout(raw, _target_machine(), checkout_root(), tmp_path)
    assert not laid["ok"] and laid["layout"] is None
    assert laid["refused"] == [f"target.yaml: {compiler.value}"]
    assert laid["refused"] == [
        "target.yaml: recording: 4 groups, and Sushi has 8 outputs: 2 for the master and 2 for each group, "
        "so a rig has at most 3"]


def test_a_compiled_config_of_more_than_32_tracks_is_refused_by_the_backstop(monkeypatch, tmp_path):
    """The screen's own check on the compiler's limit: a compiled config with
    tracks the compiler's count left out (none today) is still refused."""
    from sushi_rig import rig as rig_module

    compiled = {"tracks": [{"name": f"t{n}", "inputs": [], "outputs": []} for n in range(33)]}
    monkeypatch.setattr(rig_module, "compile_rig_draft", lambda raw, root, machine_file: compiled)
    laid = iosetup.check_layout({}, LAPTOP, checkout_root(), tmp_path)
    assert laid["refused"] == ["the rig needs 33 tracks and Sushi has 32"] and not laid["ok"]
    compiled["tracks"].pop()
    assert iosetup.check_layout({}, LAPTOP, checkout_root(), tmp_path)["ok"]


def test_an_output_of_one_engine_channel_takes_that_one_output():
    layout = iosetup.layout_of({"tracks": [
        {"name": "a", "inputs": [{"engine_channel": 3, "track_channel": 0}],
         "outputs": [{"engine_channel": 5, "track_channel": 0}]},
        {"name": "b", "inputs": [], "outputs": [{"engine_bus": 3, "track_bus": 0}]}]})
    assert [r["tracks"] for r in layout["outputs"]] == [[], [], [], [], [], ["a"], ["b"], ["b"]]
    assert layout["counts"] == {"inputs": 1, "outputs": 3, "tracks": 2}


def test_each_track_says_its_kind_the_groups_by_the_compilers_own_test(tmp_path):
    """Lane 7's read of the screens: the tracks plate marks a group's track
    and the tuner's by `rigfile.is_group_track` and `is_tuner_track`."""
    raw = rig("guitar_vocal")
    raw["recording"] = {"groups": ["band", "quiet"]}
    raw["channels"][0]["group"] = "band"
    raw["channels"][1]["group"] = "band"
    laid = iosetup.check_layout(raw, LAPTOP, checkout_root(), tmp_path)
    assert laid["ok"], laid["refused"]
    kinds = {t["name"]: (t["kind"], t.get("group")) for t in laid["layout"]["tracks"]}
    channels = [c["name"] for c in raw["channels"]]
    assert {n: kinds[n] for n in channels} == {n: ("channel", None) for n in channels}
    assert kinds["tuner"] == ("tuner", None) and kinds["master"] == ("master", None)
    assert kinds["group_band"] == ("group", "band") and kinds["group_quiet"] == ("group", "quiet")
    # A channel a rig happens to call group_x is a channel.
    assert iosetup.layout_of({"tracks": [{"name": "group_x", "inputs": [{"engine_channel": 0}],
                                          "plugins": []}]})["tracks"][0]["kind"] == "channel"


# --------------------------------------------------------------------------- #
# The dropdowns' option lists
# --------------------------------------------------------------------------- #

def test_the_devices_answer_gives_the_dropdowns_their_options():
    data = yaml.safe_load(LAPTOP)
    data["roles"]["vocal-in"]["kind"] = "mic"
    data["roles"]["guitar-in"]["label"] = "iD14 input 1"
    options = iosetup.devices_answer(MachineSpec.from_text(yaml.safe_dump(data, sort_keys=False)), CAPTURED)["options"]
    assert options["inputs"] == [{"value": "guitar-in", "label": "iD14 input 1", "present": True},
                                 {"value": "vocal-in", "label": "vocal-in", "present": True}]
    assert options["outputs"] == [{"value": "monitor-out", "label": "monitor-out", "present": True}]
    assert options["kinds"] == {"from": ["instrument", "mic"], "to": ["output"]}
    assert [c["value"] for c in options["controllers"]] == ["mpd218", "fbv"]


def test_a_role_with_nothing_to_tell_its_way_by_is_offered_both_ways():
    data = yaml.safe_load(LAPTOP)
    data["roles"]["spare"] = ["Nowhere:at_all"]
    options = iosetup.devices_answer(MachineSpec.from_text(yaml.safe_dump(data)), None)["options"]
    assert "spare" in [o["value"] for o in options["inputs"]]
    assert "spare" in [o["value"] for o in options["outputs"]]


def test_a_rigs_options_are_its_groups_and_the_amps_its_form_allows():
    options = iosetup.rig_options(rig("accustomed"))  # one shared amp, today's rig-level `amp:`
    assert {k: options[k] for k in ("groups", "amp_forms", "amp_form", "amps", "amp_input")} == {
        "groups": [None], "amp_forms": ["shared", "channel"], "amp_form": "shared",
        "amps": ["none", "shared"], "amp_input": "guitar-in"}
    assert iosetup.rig_options(rig("guitar_vocal"))["amps"] == ["none"]
    raw = {"recording": {"groups": ["a", "b"]}, "channels": [{"name": "x", "amp": {"plugin": "nam"}}]}
    assert iosetup.rig_options(raw) == {"groups": ["a", "b", None], "amp_forms": ["shared", "channel"],
                                        "amp_form": "channel", "amps": ["none", "own"], "amp_input": None,
                                        "channel_amps": {"x": [{"value": "none", "disabled": False, "reason": None},
                                                               {"value": "own", "disabled": False, "reason": None}]}}
    assert iosetup.rig_options({"amp": {"plugin": "nam"}, "channels": []})["amps"] == ["none", "shared"]


def test_a_rigs_amp_form_is_the_one_the_agents_own_conversion_reads():
    """The screen's options read the form as `rigfile.amp_form_of` does, the
    agent's conversion between the forms (POST /rigs/{name}/amps): a
    channel's `amp: none` is no amp of its own, so that rig is offered
    neither the shared amp nor a channel's own; it is of no amp form. An
    empty `amp: {}` or a blank `amp:` is refused by the compiler (Sonny,
    26 Dec) and is read as the shared amp's, never as a rig with no amp:
    the conversion refuses it too (test_empty_amp.py)."""
    raw = {"channels": [{"name": "a", "input": "guitar-in", "amp": "none"}]}
    assert amp_form_of(raw) == "none"
    options = iosetup.rig_options(raw)
    assert (options["amp_form"], options["amps"], options["amp_input"]) == (None, ["none"], None), raw
    assert options["channel_amps"] == {"a": [{"value": "none", "disabled": False, "reason": None}]}, raw
    for amp in ({}, None):
        raw = {"amp": amp, "channels": [{"name": "a", "input": "guitar-in"}]}
        assert amp_form_of(raw) == "shared"
        assert iosetup.rig_options(raw) == {
            "amp_form": "shared", "amps": ["none", "shared"], "amp_forms": ["shared", "channel"],
            "amp_input": "guitar-in", "groups": [None],
            "channel_amps": {"a": [{"value": "none", "disabled": False, "reason": None},
                                   {"value": "shared", "disabled": False, "reason": None}]},
        }, raw


def test_the_shared_amp_is_offered_on_its_own_role_and_greyed_with_why_elsewhere():
    # Sonny, 24 Dec: a channel on iD14 input 2 can use the shared amp, once
    # the rig's `amp:` names that input (#128). One input only: a second is
    # amped with an amp per channel (Sonny, 24 Dec).
    raw = {"amp": {"plugin": "nam"}, "channels": [{"name": "one", "input": "guitar-in"},
                                                  {"name": "two", "input": "vocal-in"}]}
    shared = lambda o, ch: o["channel_amps"][ch][1]  # noqa: E731
    options = iosetup.rig_options(raw)
    assert options["amp_input"] == "guitar-in"
    assert shared(options, "one") == {"value": "shared", "disabled": False, "reason": None}
    assert shared(options, "two") == {"value": "shared", "disabled": True, "reason": "the shared amp is on guitar-in; use an amp per channel to amp a second input"}
    raw["amp"]["input"] = "vocal-in"
    options = iosetup.rig_options(raw)
    assert options["amp_input"] == "vocal-in"
    assert shared(options, "two")["disabled"] is False
    assert shared(options, "one") == {"value": "shared", "disabled": True, "reason": "the shared amp is on vocal-in; use an amp per channel to amp a second input"}


# --------------------------------------------------------------------------- #
# A rig's layout, as the set-up screen saves it
# --------------------------------------------------------------------------- #

LAID = {"name": "r", "description": "a rig", "amp": {"plugin": "nam", "model": "amp/models/a.nam", "input": "vocal-in",
                                                     "parameters": {"Input Lvl": 1.5}},
        "channels": [{"name": "one", "input": "vocal-in", "width": "mono", "chain": [{"name": "fx", "uri": "urn:fx"}],
                      "group": "g"},
                     {"name": "two", "input": "guitar-in", "width": "mono", "chain": [], "amp": "none", "level": -3.0},
                     {"name": "own", "input": "keys-in", "width": "mono", "chain": [],
                      "amp": {"plugin": "nam", "model": "amp/models/b.nam", "parameters": {"Output Lvl": -2.0}}}],
        "master": {"output": "monitor-out", "chain": []}, "recording": {"groups": ["g"], "takes": "here"}}


def _changed(change):
    raw = copy.deepcopy(LAID)
    change(raw)
    return raw


# What a layout save overwrites (`with_layout`): each refuses a save over it.
LAYOUT_CHANGES = {
    "a channel added": lambda r: r["channels"].append({"name": "new", "input": "vocal-in", "chain": []}),
    "a channel removed": lambda r: r["channels"].pop(1),
    "channels reordered": lambda r: r["channels"].reverse(),
    "a channel renamed": lambda r: r["channels"][0].update(name="uno"),
    "an input changed": lambda r: r["channels"][0].update(input="guitar-in"),
    "a channel's group set": lambda r: r["channels"][1].update(group="g"),
    "a channel's group taken off": lambda r: r["channels"][0].pop("group"),
    "a channel set to no amp": lambda r: r["channels"][0].update(amp="none"),
    "a channel's no amp taken off": lambda r: r["channels"][1].pop("amp"),
    "a channel's own amp model": lambda r: r["channels"][2]["amp"].update(model="amp/models/c.nam"),
    "a channel's own amp taken out": lambda r: r["channels"][2].pop("amp"),
    "a blank amp on a channel": lambda r: r["channels"][0].update(amp=None),
    "the shared amp's model": lambda r: r["amp"].update(model="amp/models/c.nam"),
    "the shared amp's input": lambda r: r["amp"].update(input="guitar-in"),
    "the shared amp taken out": lambda r: r.pop("amp"),
    "the master's output": lambda r: r["master"].update(output="phones-out"),
    "a recording group added": lambda r: r["recording"]["groups"].append("h"),
    "recording taken out": lambda r: r.pop("recording"),
}
# What a save keeps from the file: none refuses it (#445's review, M2).
KEPT_CHANGES = {
    "the shared amp's knobs": lambda r: r["amp"]["parameters"].update({"Input Lvl": 5.0}),
    "the shared amp's plugin": lambda r: r["amp"].update(plugin="other"),
    "a channel's own amp's knobs": lambda r: r["channels"][2]["amp"]["parameters"].update({"Output Lvl": 4.0}),
    "a channel's own amp's plugin": lambda r: r["channels"][2]["amp"].update(plugin="other"),
    "a chain": lambda r: r["channels"][0]["chain"].append({"name": "fx2", "uri": "urn:fx2"}),
    "a level": lambda r: r["channels"][1].update(level=-6.0),
    "a width": lambda r: r["channels"][0].update(width="stereo"),
    "the description": lambda r: r.update(description="edited"),
    "the master's chain": lambda r: r["master"]["chain"].append({"name": "lim", "uri": "urn:lim"}),
    "the recording's other keys": lambda r: r["recording"].update(takes="there"),
}


@pytest.mark.parametrize("what", list(LAYOUT_CHANGES))
def test_the_layout_hash_catches_each_part_a_layout_save_overwrites(what):
    assert iosetup.layout_hash(_changed(LAYOUT_CHANGES[what])) != iosetup.layout_hash(LAID)


@pytest.mark.parametrize("what", list(KEPT_CHANGES))
def test_the_layout_hash_ignores_what_a_layout_save_keeps(what):
    changed = _changed(KEPT_CHANGES[what])
    assert changed != LAID
    assert iosetup.layout_hash(changed) == iosetup.layout_hash(LAID)


@pytest.mark.parametrize("what", list(KEPT_CHANGES))
def test_what_the_hash_ignores_a_layout_save_does_not_overwrite(what):
    """The hash and `with_layout` read the same keys: a change the hash
    ignores is still in the file after a save of every layout key, the
    screen's whole body, so ignoring it overwrites nothing."""
    body = {"channels": [{"name": "one", "input": "vocal-in", "amp": None, "group": "g"},
                         {"name": "two", "input": "guitar-in", "amp": "none", "group": None},
                         {"name": "own", "input": "keys-in", "amp": {"model": "amp/models/b.nam"}, "group": None}],
            "amp": {"model": "amp/models/a.nam", "input": "vocal-in"}, "master_output": "monitor-out", "groups": ["g"]}
    layout = iosetup.layout_request({"layout": body})
    changed = _changed(KEPT_CHANGES[what])
    assert iosetup.with_layout(changed, layout) == _changed_after(iosetup.with_layout(LAID, layout), what)


def _changed_after(raw, what):
    out = copy.deepcopy(raw)
    KEPT_CHANGES[what](out)
    return out


AMP_REST_CHANGES = {k: v for k, v in KEPT_CHANGES.items() if "amp" in k}


@pytest.mark.parametrize("what", list(AMP_REST_CHANGES))
def test_the_amps_hash_catches_each_amps_plugin_and_knobs(what):
    """#473's re-review, M1: the knobs and plugins the layout hash ignores
    are what a conversion writes over, so the amps hash has them."""
    assert iosetup.amps_hash(_changed(AMP_REST_CHANGES[what])) != iosetup.amps_hash(LAID)


@pytest.mark.parametrize("what", [k for k in KEPT_CHANGES if k not in AMP_REST_CHANGES])
def test_the_amps_hash_ignores_what_is_no_amps(what):
    assert iosetup.amps_hash(_changed(KEPT_CHANGES[what])) == iosetup.amps_hash(LAID)


CONVERSION = {"channels": [{"name": "one", "amp": {"model": "amp/models/a.nam", "plugin": "nam",
                                                   "parameters": {"Input Lvl": 1.5}}},
                           {"name": "two", "amp": "none"},
                           {"name": "own", "amp": {"model": "amp/models/b.nam", "plugin": "nam",
                                                   "parameters": {"Output Lvl": -2.0}}}],
              "amp": None}


KNOBLESS = {"channels": [{"name": "one", "amp": {"model": "amp/models/a.nam", "plugin": "nam"}},
                         {"name": "two", "amp": "none"},
                         {"name": "own", "amp": {"model": "amp/models/b.nam"}}],
            "amp": None}

# Layout saves that change an amp's rest (plugin, knobs), and so are checked
# against the amps hash: a conversion with knobs or without, Remove amp, a
# model change.
REST_WRITES = {
    "a conversion giving knobs": CONVERSION,
    "a conversion giving none": KNOBLESS,
    "the shared amp removed": {"channels": [{"name": "one"}, {"name": "two", "amp": "none"}, {"name": "own"}],
                               "amp": None},
    "a model change": {"channels": [{"name": "one"}, {"name": "two", "amp": "none"}, {"name": "own"}],
                       "amp": {"model": "amp/models/c.nam", "input": "vocal-in"}},
}
PLAIN = {"channels": [{"name": "one", "group": None}, {"name": "two", "amp": "none"}, {"name": "own"}],
         "amp": {"model": "amp/models/a.nam", "input": "vocal-in"}}


@pytest.mark.parametrize("what", list(REST_WRITES))
def test_a_save_that_changes_an_amps_rest_is_seen_by_amps_parts(what):
    """#473's second re-review, M1b: the agent checks the amps hash when
    `amps_parts` before and after the write differ, whatever the body
    carries: a conversion from an amp with no knobs gives no `parameters`
    and still drops knobs saved since."""
    layout = iosetup.layout_request({"layout": REST_WRITES[what]})
    for raw in [LAID] + [_changed(change) for change in AMP_REST_CHANGES.values()]:
        assert iosetup.amps_parts(iosetup.with_layout(raw, layout)) != iosetup.amps_parts(raw)


@pytest.mark.parametrize("what", [None] + list(AMP_REST_CHANGES))
def test_a_plain_save_leaves_every_amps_rest_as_the_file_has_it(what):
    """#445's review, M2: a plain save keeps each amp's plugin and knobs,
    those saved since the read too, so it is not checked against them."""
    raw = _changed(AMP_REST_CHANGES[what]) if what else LAID
    layout = iosetup.layout_request({"layout": PLAIN})
    assert iosetup.amps_parts(iosetup.with_layout(raw, layout)) == iosetup.amps_parts(raw)


def test_a_reorder_leaves_every_amps_rest_as_the_file_has_it():
    """#473's third re-review, L1: the channel amps are keyed by name, so a
    reorder that keeps each amp is no change to `amps_parts`."""
    layout = iosetup.layout_request({"layout": {**PLAIN, "channels": list(reversed(PLAIN["channels"]))}})

    def two_own(raw):  # one and own, each with an amp of its own
        raw["channels"][0]["amp"] = {"plugin": "nam", "model": "amp/models/c.nam", "parameters": {"Quality": 1.0}}

    raws = [_changed(two_own)] + [_changed(lambda r, c=change: (two_own(r), c(r)))
                                  for change in AMP_REST_CHANGES.values()]
    for raw in raws:
        assert iosetup.amps_parts(iosetup.with_layout(raw, layout)) == iosetup.amps_parts(raw)


def test_a_plain_save_writing_a_shared_amps_plugin_in_is_no_change_to_its_amps():
    """#473's third re-review, L2: a shared amp is always written with its
    plugin, so a plain save over one naming none (a file written by hand,
    or by `with_amp_form` before it stated the plugin) writes `plugin: nam` in. That is the plugin it played with,
    so `amps_parts` reads it as no change: the save is not checked against
    the amps hash, and knobs saved since are kept."""
    raw = _changed(lambda r: r["amp"].pop("plugin"))
    out = iosetup.with_layout(raw, iosetup.layout_request({"layout": PLAIN}))
    assert out["amp"]["plugin"] == "nam"
    assert iosetup.amps_parts(out) == iosetup.amps_parts(raw)


def test_an_empty_and_a_blank_shared_amp_are_alike_to_the_amps_check():
    """#478 (Sonny, 26 Dec) has `amp: {}` and a blank `amp:` alike: refused,
    and no amp to `rigedit.has_amp`. `amps_parts` read `{}` as an amp of the
    default plugin, so mending it with a model was no change, and taking it
    away one, while a blank `amp:` was the reverse. Both read as no amp."""
    channels = [{"name": "one", "input": "guitar-in", "width": "mono", "chain": []}]
    empty, blank = {"amp": {}, "channels": channels}, {"amp": None, "channels": channels}
    assert iosetup.amps_parts(empty) == iosetup.amps_parts(blank) == {"amp": None, "channels": {}}
    mended = iosetup.layout_request({"layout": {"channels": [{"name": "one"}], "amp": {"model": "amp/models/a.nam"}}})
    gone = iosetup.layout_request({"layout": {"channels": [{"name": "one"}], "amp": None}})
    for raw in (empty, blank):
        assert iosetup.amps_parts(iosetup.with_layout(raw, mended)) != iosetup.amps_parts(raw)
        assert iosetup.amps_parts(iosetup.with_layout(raw, gone)) == iosetup.amps_parts(raw)
    # The layout hash still tells the three apart: what a save overwrites.
    hashes = {iosetup.layout_hash(empty), iosetup.layout_hash(blank), iosetup.layout_hash({"channels": channels})}
    assert len(hashes) == 3


def test_each_key_a_layout_sets_has_its_reader_in_the_hash():
    """The hash's readers are checked against `layout_request`'s key lists
    (`LAYOUT_KEYS`, the channel's): a key added to what a layout sets fails
    at import until the hash reads it too."""
    assert tuple(iosetup.layout_parts(LAID)) == iosetup.LAYOUT_KEYS
    assert tuple(iosetup.layout_parts(LAID)["channels"][0]) == iosetup._LAYOUT_CHANNEL_KEYS
    for key in iosetup.LAYOUT_KEYS:
        before = iosetup.layout_parts(LAID)[key]
        for change in LAYOUT_CHANGES.values():
            after = iosetup.layout_parts(_changed(change))
            if after[key] != before:
                break
        else:
            raise AssertionError(f"no change in LAYOUT_CHANGES moves {key}")


def test_a_layout_sets_only_what_the_screen_edits_of_each_channel():
    raw = rig("guitar_vocal")
    out = iosetup.with_layout(raw, {"channels": [
        {"name": "vocal", "input": "guitar-in", "group": "voices"},
        {"name": "guitar", "amp": {"model": "amp/models/a.nam"}}]})
    assert raw == rig("guitar_vocal")  # not changed in place
    guitar, vocal = rig("guitar_vocal")["channels"]
    assert [c["name"] for c in out["channels"]] == ["vocal", "guitar"]
    assert out["channels"][0] == {**vocal, "input": "guitar-in", "group": "voices"}
    assert out["channels"][1] == {**guitar, "amp": {"model": "amp/models/a.nam"}}
    assert {k: v for k, v in out.items() if k != "channels"} == {k: v for k, v in raw.items() if k != "channels"}


def test_a_channel_added_is_mono_and_empty_and_one_left_out_goes():
    out = iosetup.with_layout(rig("guitar_vocal"), {"channels": [{"name": "guitar"}, {"name": "mic",
                                                                                     "input": "vocal-in"}]})
    assert [c["name"] for c in out["channels"]] == ["guitar", "mic"]
    assert out["channels"][1] == {"name": "mic", "width": "mono", "chain": [], "input": "vocal-in"}


def test_a_channels_amp_and_group_set_to_none_go_and_no_amp_is_written_as_none():
    raw = rig("guitar_vocal")
    raw["channels"][0].update(amp={"model": "amp/models/a.nam", "parameters": {"Input Lvl": 1.0}}, group="g")
    out = iosetup.with_layout(raw, {"channels": [{"name": "guitar", "amp": None, "group": None},
                                                 {"name": "vocal", "amp": "none"}]})
    assert "amp" not in out["channels"][0] and "group" not in out["channels"][0]
    assert out["channels"][1]["amp"] == "none"
    kept = iosetup.with_layout(raw, {"channels": [{"name": "guitar", "amp": {"model": "amp/models/a.nam"}},
                                                  {"name": "vocal"}]})
    assert kept["channels"][0]["amp"]["parameters"] == {"Input Lvl": 1.0}  # its own model kept: so are its levels
    other = iosetup.with_layout(raw, {"channels": [{"name": "guitar", "amp": {"model": "amp/models/b.nam"}},
                                                   {"name": "vocal"}]})
    assert other["channels"][0]["amp"] == {"model": "amp/models/b.nam"}


def test_the_shared_amp_keeps_its_levels_for_its_model_and_writes_its_input_only_off_the_guitar():
    raw = rig("accustomed")
    model = raw["amp"]["model"]
    same = iosetup.with_layout(raw, {"amp": {"model": model, "input": "guitar-in"}})
    assert same["amp"] == raw["amp"]
    moved = iosetup.with_layout(raw, {"amp": {"model": model, "input": "vocal-in"}})
    assert moved["amp"] == {**raw["amp"], "input": "vocal-in"}
    other = iosetup.with_layout(raw, {"amp": {"model": "amp/models/b.nam"}})
    assert other["amp"] == {"plugin": "nam", "model": "amp/models/b.nam"}
    assert "amp" not in iosetup.with_layout(raw, {"amp": None})


def test_an_amp_that_gives_its_knobs_is_written_with_them():
    """A conversion between the amp forms (`rigfile.with_amp_form`) gives a
    channel the shared amp's knobs, which the file does not have on that
    channel yet: the save writes them, and the plugin, as given; an amp
    given no knobs is as before."""
    raw = rig("accustomed")
    shared = raw["amp"]
    assert shared.get("parameters"), shared
    name = raw["channels"][0]["name"]
    out = iosetup.with_layout(raw, {"amp": None, "channels": [{"name": name, "amp": copy.deepcopy(shared)}]})
    assert "amp" not in out and out["channels"][0]["amp"] == shared
    back = iosetup.with_layout(out, {"amp": {**shared, "input": "vocal-in"}, "channels": [{"name": name, "amp": None}]})
    assert back["amp"] == {**shared, "input": "vocal-in"} and "amp" not in back["channels"][0]
    knobs = {"model": shared["model"], "parameters": {"Output Lvl": 4.0}}
    # As given, the file's knobs not merged in; with the plugin, which a
    # shared amp is always written with (#473's third re-review, L2).
    assert iosetup.with_layout(raw, {"amp": knobs})["amp"] == {**knobs, "plugin": "nam"}
    out["channels"][0]["amp"] = {**shared, "parameters": {"Input Lvl": 1.0, "Quality": 0.0}}
    given = iosetup.with_layout(out, {"channels": [{"name": name, "amp": knobs}]})
    assert given["channels"][0]["amp"] == knobs  # a channel's too
    assert iosetup.layout_request({"layout": {"amp": {**shared, "input": "vocal-in"},
                                              "channels": [{"name": "a", "amp": shared}]}})


def test_an_amp_given_no_knobs_keeps_the_files_knobs_and_plugin():
    """#445's review, M2: `parameters: {}` dropped every knob and the
    plugin; a draft read before another save put back the knobs it had.
    An amp given by its model alone, or with no knobs, keeps the file's as
    they are now, while its model stays."""
    raw = rig("accustomed")
    raw["amp"]["parameters"] = {**raw["amp"]["parameters"], "Input Lvl": 5.0}  # saved since the screen read it
    model = raw["amp"]["model"]
    for given in ({"model": model}, {"model": model, "parameters": {}}, {"model": model, "plugin": "nam", "parameters": {}}):
        assert iosetup.with_layout(raw, {"amp": given})["amp"] == raw["amp"], given
    name = raw["channels"][0]["name"]
    raw["channels"][0]["amp"] = copy.deepcopy(raw.pop("amp"))
    for given in ({"model": model}, {"model": model, "parameters": {}}):
        out = iosetup.with_layout(raw, {"channels": [{"name": name, "amp": given}]})
        assert out["channels"][0]["amp"] == raw["channels"][0]["amp"], given


@pytest.mark.parametrize("parameters, said", [
    ({"Input Lvl": "loud"}, "Input Lvl must be a number (got 'loud')"),
    ({"Bogus": 1.0}, "unknown parameter 'Bogus'"),
    ({"Input Lvl": 1e9}, "Input Lvl must be from"),
    ({"Input Lvl": True}, "Input Lvl must be a number (got True)"),
])
def test_a_layout_whose_amp_has_a_knob_the_amp_cannot_take_is_refused(parameters, said):
    """#445's review, M1: the layout save wrote such a knob as given."""
    amp = {"model": "amp/models/a.nam", "parameters": parameters}
    for layout in ({"amp": amp}, {"channels": [{"name": "a", "amp": amp}]}):
        with pytest.raises(iosetup.EditRequestError, match=re.escape(said)):
            iosetup.layout_request({"layout": layout})
    assert iosetup.layout_request({"layout": {"amp": {"model": "amp/models/a.nam", "parameters": {"Input Lvl": 1.0}}}})


def test_the_master_and_the_recording_groups():
    out = iosetup.with_layout(rig("guitar_vocal"), {"master_output": "monitor-out", "groups": ["a", "b"]})
    assert out["master"]["output"] == "monitor-out" and out["recording"] == {"groups": ["a", "b"]}
    assert "recording" not in iosetup.with_layout(out, {"groups": None})


@pytest.mark.parametrize("body", [None, {}, {"layout": None}, {"layout": {}, "more": 1}, {"layout": {"chain": 1}},
                                  {"layout": {"channels": {}}}, {"layout": {"channels": [{"input": "x"}]}},
                                  {"layout": {"channels": [{"name": "a"}, {"name": "a"}]}},
                                  {"layout": {"channels": [{"name": "a", "width": "stereo"}]}},
                                  {"layout": {"amp": {"input": "x"}}}, {"layout": {"amp": {"model": "m", "x": 1}}},
                                  {"layout": {"master_output": 3}}, {"layout": {"groups": "a"}},
                                  {"layout": {"amp": {"model": "m", "parameters": [1]}}},
                                  {"layout": {"amp": {"model": "m", "plugin": 3}}},
                                  {"layout": {"channels": [{"name": "a", "amp": {"model": "m", "input": "x"}}]}},
                                  {"layout": {"channels": [{"name": "a", "amp": {"parameters": {}}}]}}])
def test_a_layout_request_of_the_wrong_shape_is_refused(body):
    with pytest.raises(iosetup.EditRequestError):
        iosetup.layout_request(body)
