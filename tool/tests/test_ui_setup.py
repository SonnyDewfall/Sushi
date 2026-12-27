"""The set-up screens on the desk (#408): a rig's inputs, tracks and
outputs, and this machine's devices (docs/design/io-setup.md).

Two parts, as the desk's other tests are laid out. First rig.js's decisions
(`R.setup*`), imported into a bare page and called. Then the page in
Chromium against a real agent (`ui_fake.Served(save=True)`): its real
set-up routes, its real rig files write, over a temporary checkout whose
machine file is a copy of the frozen laptop's (`FROZEN_LAPTOP`: the iD14's
real port names; it names no other device), with invented amp models
(`ui_fake.nam`), and the rig's pw-dump capture handed to
`patchbay.read_pw_dump` (nothing runs pw-dump). No test reads or writes
machines/ or config/rigs/ of the checkout.

Every choice on the two screens is a native select (Sonny, 24 Dec); free
text only for a port's label and a group's name, new or renamed.

The screens' layout as a hand meets it (where a click lands, rows that do
not run into each other, a focus ring not cut off) is
test_ui_setup_layout.py's; in the Glass skin, their paint, the contrast of
their words as drawn and their focus ring are test_ui_skins.py's. Both run
over this file's agent and capture (`setup_served`).

NOT shown: any of it on the rig, against a live graph, or with a MIDI
device plugged in (the capture has none: only the system's MIDI bridges).
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

pytest.importorskip("aiohttp")

from test_ui import blank, browser, expect, rigjs  # noqa: E402,F401
from test_ui_desk import desk_page, until  # noqa: E402
from test_ui_desk_left import settled  # noqa: E402
from ui_fake import RIG_FILE, Served, nam  # noqa: E402

from rig_fixtures import FROZEN_LAPTOP  # noqa: E402
from sushi_rig import patchbay  # noqa: E402
from sushi_rig.rigfile import amp_form_of  # noqa: E402

CAPTURED = (Path(__file__).parent / "fixtures" / "pw-dump-rig.json").read_text()
SETUP = "#desk-setup"
SAID = f"{SETUP} .setup-said"
TRACKS_GO = "the shared amp is on guitar-in; use an amp per channel to amp a second input"


# --------------------------------------------------------------------------- #
# rig.js: the decisions
# --------------------------------------------------------------------------- #

RAW = {"name": "r", "channels": [
    {"name": "a", "input": "guitar-in", "chain": []},
    {"name": "b", "input": "guitar-in", "chain": [], "amp": "none"},
    {"name": "c", "input": "vocal-in", "chain": []}],
    "amp": {"plugin": "nam", "model": "amp/models/x.nam", "parameters": {"Input Lvl": 1.0}},
    "master": {"output": "monitor-out"}}


def test_the_amp_form_is_read_from_the_file_and_its_switch_is_the_agents(blank):
    """The page reads the form; the conversion is the agent's (POST
    /rigs/{rig}/amps, `rigfile.with_amp_form`, tests/test_agent_amp_form.py),
    so the body is the draft as it is, in the agent's name for the form."""
    got = rigjs(blank, """
      const raw = arg;
      const own = {channels: [{name: 'a', input: 'guitar-in', amp: {model: 'amp/models/x.nam'}}]};
      return {forms: [R.setupAmpForm(raw), R.setupAmpForm(own), R.setupAmpForm({channels: []}),
                      R.setupAmpForm({channels: []}, 'channel'), R.setupAmpForm({channels: [{name: 'b', amp: 'none'}]})],
        bodies: [R.setupFormBody(raw, 'channel'), R.setupFormBody(raw, 'shared', 'amp/models/y.nam'), R.setupFormBody(raw, 'none')],
        untouched: raw};
    """, RAW)
    assert got["forms"] == ["shared", "channel", "none", "channel", "none"]
    assert got["bodies"] == [{"form": "per_channel", "rig": RAW},
                             {"form": "shared", "rig": RAW, "model": "amp/models/y.nam"},
                             {"form": "none", "rig": RAW}]
    assert got["untouched"] == RAW


def test_an_empty_or_blank_rig_level_amp_is_the_shared_amp_as_the_agent_reads_it(blank):
    """#478 (Sonny, 26 Dec): an empty or blank rig-level `amp:` is refused by
    the compiler, and `rigfile.amp_form_of` reads it as the shared amp's, so
    its refusal is the shared amp's; the screen reads it so too, and puts
    the channel on the shared amp's input behind it."""
    got = rigjs(blank, """const ch = () => [{name: 'a', input: 'guitar-in', chain: []}];
      const raws = [{amp: {}, channels: ch()}, {amp: null, channels: ch()}, {amp: {plugin: 'nam'}, channels: ch()}];
      return raws.map((raw) => [R.setupAmpForm(raw), R.setupChannelAmp(raw, raw.channels[0])]);""")
    assert got == [["shared", "shared"], ["shared", "shared"], ["shared", "shared"]]
    channel = [{"name": "a", "input": "guitar-in", "chain": []}]
    assert [amp_form_of({"amp": amp, "channels": channel}) for amp in ({}, None, {"plugin": "nam"})] == ["shared"] * 3


def test_a_blank_channel_amp_is_the_per_channel_form_as_the_agent_reads_it(blank):
    """#474's review: `amp_form_of` counts a channel with any `amp:` but
    "none" as the per-channel form, a blank one (YAML null) too, so the
    API offers "own"; the screen read only a mapping, and said no amp form."""
    got = rigjs(blank, """const c = (amp) => ({channels: [{name: 'a', input: 'guitar-in', chain: [], amp}]});
      return [R.setupAmpForm(c(null)), R.setupAmpForm(c('none')), R.setupAmpForm(c({model: 'amp/models/x.nam'})),
              R.setupAmpForm({channels: [{name: 'a', input: 'guitar-in'}]})];""")
    assert got == ["channel", "none", "channel", "none"]


def test_a_rig_level_amp_list_is_no_shared_amp_as_the_agent_reads_it(blank):
    """#474's review, a nit: `amp_form_of` takes only a mapping as the shared
    amp; `amp: [1]` is no amp form there, and here."""
    got = rigjs(blank, """const ch = [{name: 'a', input: 'guitar-in', chain: []}];
      return [R.setupAmpForm({amp: [1], channels: ch}), R.setupAmpForm({amp: [], channels: ch}),
              R.setupAmpForm({amp: 'x', channels: ch}), R.setupAmpForm({amp: {plugin: 'nam'}, channels: ch})];""")
    assert got == ["none", "none", "none", "shared"]
    channel = [{"name": "a", "input": "guitar-in", "chain": []}]
    assert [amp_form_of({"amp": amp, "channels": channel}) for amp in ([1], [], "x", {"plugin": "nam"})] == [
        "none", "none", "none", "shared"]


def test_a_channels_amp_shared_amp_and_layout_body(blank):
    got = rigjs(blank, """
      const raw = arg;
      return {
        now: raw.channels.map((c) => R.setupChannelAmp(raw, c)),
        dryA: R.setupWithChannelAmp(raw, 'a', 'none').channels[0].amp,
        dryC: 'amp' in R.setupWithChannelAmp(raw, 'c', 'none').channels[2],
        sharedB: 'amp' in R.setupWithChannelAmp(raw, 'b', 'shared').channels[1],
        moved: R.setupWithShared(raw, {input: 'vocal-in'}).amp,
        home: R.setupWithShared(R.setupWithShared(raw, {input: 'vocal-in'}), {input: 'guitar-in'}).amp,
        model: R.setupWithShared(raw, {model: 'amp/models/z.nam'}).amp,
        body: R.setupLayoutBody(R.setupWithGroup(R.setupWithChannelGroup(raw, 'a', 'g'), 'g')),
        added: R.setupWithChannelAdded(raw, 'vocal-in').channels[3],
      };
    """, RAW)
    assert got["now"] == ["shared", "none", "none"]
    assert got["dryA"] == "none" and got["dryC"] is False and got["sharedB"] is False
    assert got["moved"] == {**RAW["amp"], "input": "vocal-in"}
    assert got["home"] == RAW["amp"]
    assert got["model"] == {"plugin": "nam", "model": "amp/models/z.nam"}  # another model: its levels not carried
    assert got["body"] == {
        "channels": [{"name": "a", "input": "guitar-in", "amp": None, "group": "g"},
                     {"name": "b", "input": "guitar-in", "amp": "none", "group": None},
                     {"name": "c", "input": "vocal-in", "amp": None, "group": None}],
        # The shared amp's plugin and knobs too: the save writes them as given (a conversion's).
        "amp": {"model": "amp/models/x.nam", "plugin": "nam", "parameters": {"Input Lvl": 1.0}},
        "master_output": "monitor-out", "groups": ["g"]}
    assert got["added"] == {"name": "ch1", "input": "vocal-in", "width": "mono", "chain": []}


def test_the_layout_body_gives_knobs_only_for_an_amp_that_is_not_the_files(blank):
    """#445's review, M2: the file's own amp, unchanged, is sent as its
    model, so the save keeps the file's knobs as they are now; an amp a
    conversion made, not the file's at that place, is sent with its plugin
    and knobs; empty knobs are never sent."""
    got = rigjs(blank, """
      const raw = arg;
      const own = R.setupWithChannelAmp(raw, 'a', 'none');
      own.channels[0].amp = {plugin: 'nam', model: 'amp/models/x.nam', parameters: {'Input Lvl': 1.0}};
      delete own.amp;
      const empty = JSON.parse(JSON.stringify(raw));
      empty.amp = {model: 'amp/models/y.nam', parameters: {}};
      return {
        same: R.setupLayoutBody(raw, raw).amp,
        made: R.setupLayoutBody(own, raw).channels[0].amp,
        kept: R.setupLayoutBody(own, own).channels[0].amp,
        empty: R.setupLayoutBody(empty, raw).amp,
      };
    """, RAW)
    assert got["same"] == {"model": "amp/models/x.nam"}
    assert got["made"] == {"model": "amp/models/x.nam", "plugin": "nam", "parameters": {"Input Lvl": 1.0}}
    assert got["kept"] == {"model": "amp/models/x.nam"}
    assert got["empty"] == {"model": "amp/models/y.nam"}


def test_the_amp_dropdown_is_the_apis_and_a_greyed_option_says_why(blank):
    got = rigjs(blank, """
      const options = {channel_amps: {c: [{value: 'none', disabled: false, reason: null},
        {value: 'shared', disabled: true, reason: 'the shared amp is on guitar-in'}]}};
      return [R.setupAmpChoices(options, 'c', 'shared'), R.setupAmpChoices({channel_amps: {c: [{value: 'none'}]}}, 'c', 'channel'),
        R.setupAmpChoices(null, 'c', 'none')];
    """)
    assert got[0] == [{"value": "none", "label": "No amp", "disabled": False, "title": None},
                      {"value": "shared", "label": "The shared amp", "disabled": True,
                       "title": "the shared amp is on guitar-in"}]
    assert [c["value"] for c in got[1]] == ["none", "own"]  # an amp per channel picked, none given yet
    assert [c["value"] for c in got[2]] == ["none"]


def test_a_dropdowns_options_are_by_device_with_unnamed_ports_disabled(blank):
    devices = [{"name": "Audient iD14", "ports": [
        {"alias": "Audient iD14:capture_AUX0", "direction": "from", "media": "audio", "monitor": False},
        {"alias": "Audient iD14:capture_AUX1", "direction": "from", "media": "audio", "monitor": False},
        {"alias": "Audient iD14:capture_AUX2", "direction": "from", "media": "audio", "monitor": False},
        {"alias": "Audient iD14:playback_FL", "direction": "to", "media": "audio", "monitor": False}]}]
    got = rigjs(blank, """
      const roles = R.setupRoles(arg.roles, {roles: {'vocal-in': null}});
      return [R.setupRoleGroups(roles, arg.devices, 'from'), R.setupRoleGroups(roles, arg.devices, 'to'),
        R.setupRoleGroups(roles, null, 'from')];
    """, {"devices": devices, "roles": {
        "guitar-in": {"ports": ["Audient iD14:capture_AUX0"], "label": "iD14 input 1", "kind": "instrument"},
        "vocal-in": ["Audient iD14:capture_AUX1"], "away-in": ["Gone:capture_1"],
        "monitor-out": ["Audient iD14:playback_FL", "Audient iD14:playback_FR"]}})
    inputs, outputs, blind = got
    assert [g["label"] for g in inputs] == ["Audient iD14", "Not plugged in"]
    assert [(o["value"], o["label"], o["disabled"]) for o in inputs[0]["options"]] == [
        ("guitar-in", "iD14 input 1 · Instrument", False),
        ("", "capture_AUX1 · not named", True), ("", "capture_AUX2 · not named", True)]
    assert [o["value"] for o in inputs[1]["options"]] == ["away-in"]
    assert [(o["value"], o["label"]) for o in outputs[0]["options"]] == [("monitor-out", "monitor-out · stereo")]
    assert [g["label"] for g in blind] == ["This machine's names"]


def test_the_port_rows_and_a_new_names_key(blank):
    device = {"name": "Audient iD14", "ports": [
        {"alias": "A:capture_AUX0", "direction": "from", "media": "audio", "monitor": False},
        {"alias": "A:capture_AUX1", "direction": "from", "media": "audio", "monitor": False},
        {"alias": "A:capture_AUX2", "direction": "from", "media": "audio", "monitor": False},
        {"alias": "A:capture_AUX3", "direction": "from", "media": "audio", "monitor": False},
        {"alias": "A:midi", "direction": "from", "media": "midi", "monitor": False}]}
    got = rigjs(blank, """
      const roles = R.setupRoles({one: ['A:capture_AUX0'], two: ['A:capture_AUX2', 'A:capture_AUX3']}, null);
      const controllers = R.setupControllers({fbv: {type: 'pedal', port: 'A:midi', label: 'FBV'}}, null);
      return {rows: R.setupPortRows(arg, roles, controllers),
        keys: [R.setupRoleKey('Audient iD14', 'A:capture_AUX1', []), R.setupRoleKey('Audient iD14', 'A:capture_AUX1', ['audient-capture-aux1'])],
        edit: R.setupWithRole(R.setupWithRole(null, 'one', null), 'new', {ports: ['x'], mono_to_stereo: false, label: 'X', kind: 'mic'})};
    """, device)
    rows = {r["short"]: r for r in got["rows"]}
    assert (rows["capture_AUX0"]["role"], rows["capture_AUX0"]["pairable"]) == ("one", True)
    assert rows["capture_AUX1"]["role"] is None and rows["capture_AUX1"]["kinds"] == ["instrument", "mic"]
    assert rows["capture_AUX2"]["pair"] is True and rows["capture_AUX3"]["rightOf"] == "two"
    assert rows["midi"]["controller"] == "fbv" and rows["midi"]["controllers"] == [{"value": "fbv", "label": "FBV"}]
    assert got["keys"] == ["audient-capture-aux1", "audient-capture-aux1-2"]
    # Whole, nulls and all: the agent patches a role, so a key not sent would be kept.
    assert got["edit"] == {"roles": {"one": None, "new": {"ports": ["x"], "mono_to_stereo": None, "label": "X",
                                                          "kind": "mic"}}, "controllers": {}}


def test_what_save_will_do_is_said_before_it_is_pressed_and_play_holds_it(blank):
    got = rigjs(blank, """
      const W = (check, o) => R.setupSaveWords(check, {rig: 'r', ...o});
      return {
        none: W(null, {rigDirty: false, machineDirty: false}),
        down: W({}, {rigDirty: true, running: false}).words,
        restart: W({restart: [{code: 'inputs', detail: 'the inputs changed'}]}, {rigDirty: true, running: true}).words,
        live: W({restart: []}, {rigDirty: true, running: true}).words,
        machine: W({}, {machineDirty: true, running: true}).words,
        held: R.setupSaveKey({locked: true, dirty: true, check: {ok: true}}),
        refused: R.setupSaveKey({dirty: true, check: {ok: false, refused: ['too many']}}),
        ready: R.setupSaveKey({dirty: true, check: {ok: true}}),
        clean: R.setupSaveKey({check: {ok: true}}),
      };""")
    assert got["none"] is None
    assert got["down"] == "Save writes r's file; it plays as saved the next time it starts."
    assert got["restart"] == ("Save writes r's file; it plays as it was until it is reloaded, and the reload "
                              "restarts it (the inputs changed).")
    assert got["live"].endswith("live, with no gap.")
    assert got["machine"] == "The machine file's change is used from the rig's next start."
    assert got["held"]["held"]["title"].startswith("Held in Play")
    assert got["refused"]["disabled"] and got["refused"]["title"] == "Refused: too many"
    assert got["ready"]["disabled"] is False and got["clean"]["disabled"] is True


# --------------------------------------------------------------------------- #
# The page
# --------------------------------------------------------------------------- #

@pytest.fixture
def setup_served(monkeypatch):
    """The fake rig up from its rig file, on the frozen laptop's machine
    file, with two invented models and the rig's pw-dump capture."""
    monkeypatch.setattr(patchbay, "read_pw_dump", lambda timeout=None: CAPTURED)
    with Served(save=True) as served:
        served.save.machine.write_text(FROZEN_LAPTOP.read_text())
        models = served.save.root / "amp" / "models"
        models.mkdir(parents=True)
        nam(models / "Clean Room.nam", "Invented Twin Clean Room Mic")
        nam(models / "Edge.nam", "Invented Edge Drive 2")
        yield served


def rig_file(served):
    return served.save.root / "config" / "rigs" / "electric_board.yaml"


def opened(browser, served, unlocked=True):
    """The desk, Set up… pressed on the Rigs tab, the first check answered."""
    page = desk_page(browser, served, unlocked=unlocked)
    p = page.page
    p.locator('[data-opener="rig"]').click()
    p.locator('#desk-panel [data-key="r:setup"]').click()
    expect(p.locator(SETUP)).to_be_visible()
    expect(p.locator(f'{SETUP} .setup-fit[data-fit="tracks"] b')).to_have_text("4 / 32", timeout=10000)
    return page, p


def pick(p, which, value=None, label=None):
    sel = p.locator(f'{SETUP} select[data-setup="{which}"]')
    expect(sel).to_have_count(1)
    if label is not None:
        sel.select_option(label=label)
    else:
        # Offered first, within expect's few seconds: select_option would
        # wait its full 30 for an option that is not there.
        expect(sel.locator(f'option[value="{value}"]')).to_have_count(1)
        sel.select_option(value)


def checked(p):
    """The check answered for the last change: Save no longer saying it is checking."""
    expect(p.locator(f'{SETUP} [data-setup="save"]')).not_to_have_attribute("title", "Checking the change…")


def test_the_docstring_names_each_file_shown_over_this_ones_agent_and_capture():
    """The skins review (#362) found this file saying the screens were not
    shown in Glass, "on another branch", once they were: each test file
    that runs over `setup_served` is named above, so what is shown of the
    screens, and where, is said here."""
    here = Path(__file__)
    users = sorted(f.name for f in here.parent.glob("test_*.py")
                   if f != here and re.search(r"^from test_ui_setup import .*\bsetup_served\b", f.read_text(), re.M))
    assert users and [name for name in users if name not in __doc__] == []


def test_every_choice_on_both_screens_is_a_dropdown(browser, setup_served):
    """Sonny, 24 Dec: a native select wherever there is a choice. Free text
    only for a group's name (a new one, or a rename) and a port's label."""
    page, p = opened(browser, setup_served)
    pick(p, "amp-form", "shared")
    checked(p)
    p.locator(f'{SETUP} [data-track="board"]').click()
    for which in ("rig", "amp-form", "shared-input", "shared-model", "master", "recording",
                  "ch-input:board", "ch-amp:board", "ch-group:board"):
        expect(p.locator(f'{SETUP} select[data-setup="{which}"]')).to_have_count(1)
    # Free text on this screen (the devices' labels are on the other): a new group's name, only.
    texts = p.locator(f'{SETUP} .setup-head input[type="text"], {SETUP} .setup-io input[type="text"]')
    assert [texts.nth(i).get_attribute("data-setup") for i in range(texts.count())] == ["group-name"]
    p.locator(f'{SETUP} [data-setup="view:devices"]').click()
    port = p.locator(f'{SETUP} .setup-port[data-role="guitar-in"]')
    expect(port.locator("select")).to_have_count(1)  # kind; guitar-in is one port with none to pair
    expect(p.locator(f'{SETUP} select[data-setup="kind:Audient iD14:capture_AUX2"]')).to_have_count(1)
    labels = p.locator(f'{SETUP} .setup-devices input[type="text"]')
    assert all((labels.nth(i).get_attribute("data-setup") or "").startswith("label:") for i in range(labels.count()))
    page.close()


def test_a_channels_input_dropdown_is_checked_and_says_what_save_will_do(browser, setup_served):
    page, p = opened(browser, setup_served)
    before = rig_file(setup_served).read_bytes()
    p.locator(f'{SETUP} [data-track="vocal"]').click()
    options = p.locator(f'{SETUP} select[data-setup="ch-input:vocal"] option')
    texts = [options.nth(i).inner_text() for i in range(options.count())]
    assert "capture_AUX2 · not named" in texts  # an unnamed port: shown, disabled
    assert p.locator(f'{SETUP} select[data-setup="ch-input:vocal"] option:disabled').count() >= 1
    pick(p, "ch-input:vocal", "guitar-in")
    checked(p)
    expect(p.locator(f'{SETUP} [data-input="1"] .setup-cell').nth(1)).to_contain_text("guitar-in")
    # The rig is up: Save writes the file, and the reload is said before Save is pressed.
    expect(p.locator(SAID)).to_contain_text("Save writes electric_board's file; it plays as it was until it is reloaded")
    expect(p.locator(f'{SETUP} [data-setup="save"]')).to_be_enabled()
    assert rig_file(setup_served).read_bytes() == before  # a draft until Save
    page.close()


def test_the_shared_amp_is_greyed_off_its_input_and_moves_with_its_dropdown(browser, setup_served):
    """One input only (Sonny, 24 Dec): "The shared amp" is offered on its
    role, greyed elsewhere with the API's reason; its input dropdown moves it."""
    page, p = opened(browser, setup_served)
    pick(p, "amp-form", "shared")
    checked(p)
    p.locator(f'{SETUP} [data-track="vocal"]').click()
    shared = p.locator(f'{SETUP} select[data-setup="ch-amp:vocal"] option[value="shared"]')
    expect(shared).to_be_disabled()
    expect(shared).to_have_attribute("title", TRACKS_GO)
    expect(p.locator(f'{SETUP} [data-setup-why="amp"]')).to_have_text(f"The shared amp: {TRACKS_GO}.")
    pick(p, "shared-input", "vocal-in")
    checked(p)
    expect(p.locator(f'{SETUP} select[data-setup="ch-amp:vocal"] option[value="shared"]')).to_be_enabled()
    expect(p.locator(f'{SETUP} select[data-setup="ch-amp:vocal"]')).to_have_value("shared")
    p.locator(f'{SETUP} [data-setup="done"]').click()
    p.locator(f'{SETUP} [data-track="board"]').click()
    expect(p.locator(f'{SETUP} select[data-setup="ch-amp:board"] option[value="shared"]')).to_be_disabled()
    page.close()


def test_an_amp_per_channel_and_its_model_are_dropdowns(browser, setup_served):
    page, p = opened(browser, setup_served)
    pick(p, "amp-form", "channel")
    checked(p)
    p.locator(f'{SETUP} [data-track="board"]').click()
    pick(p, "ch-amp:board", "own")
    checked(p)
    expect(p.locator(f'{SETUP} select[data-setup="ch-model:board"]')).to_have_value("amp/models/Clean Room.nam")
    pick(p, "ch-model:board", "amp/models/Edge.nam")
    checked(p)
    expect(p.locator(f'{SETUP} [data-input="0"]')).to_contain_text("its own amp: Edge")
    expect(p.locator(f'{SETUP} [data-setup-cpu]')).to_have_text("1 NAM, a process each")
    page.close()


# An amp per channel from one shared amp, and back (#128): the agent's
# conversion. electric_board with a shared amp whose knobs are not the
# defaults; and with an amp on each of its two inputs, which one shared amp
# may not take (Sonny, 24 Dec).
KNOBS = {"Input Lvl": 1.5, "Output Lvl": 4.0, "Quality": 1.0}
SHARED_AMP = ("amp:\n  plugin: nam\n  model: amp/models/Clean Room.nam\n"
              "  parameters: {Input Lvl: 1.5, Output Lvl: 4.0, Quality: 1.0}\n")


def amp_served(monkeypatch, rig_file):
    monkeypatch.setattr(patchbay, "read_pw_dump", lambda timeout=None: CAPTURED)
    served = Served(save=True, rig_file=rig_file)
    served.__enter__()
    served.save.machine.write_text(FROZEN_LAPTOP.read_text())
    models = served.save.root / "amp" / "models"
    models.mkdir(parents=True)
    nam(models / "Clean Room.nam", "Invented Twin Clean Room Mic")
    nam(models / "Edge.nam", "Invented Edge Drive 2")
    return served


@pytest.fixture
def shared_served(monkeypatch):
    rig = RIG_FILE.replace("channels:\n", SHARED_AMP + "channels:\n", 1)
    assert SHARED_AMP in rig
    served = amp_served(monkeypatch, rig)
    yield served
    served.__exit__(None, None, None)


@pytest.fixture
def two_inputs_served(monkeypatch):
    own = "  amp:\n    model: amp/models/Clean Room.nam\n"
    rig = RIG_FILE.replace("  width: mono\n  chain:\n  - name: overdrive", "  width: mono\n" + own
                           + "  chain:\n  - name: overdrive", 1)
    rig = rig.replace("  level: -6.0\n", "  level: -6.0\n" + own, 1)
    assert rig.count(own) == 2
    served = amp_served(monkeypatch, rig)
    yield served
    served.__exit__(None, None, None)


@pytest.mark.parametrize("empty", ["amp: {}\n", "amp:\n"], ids=["empty", "blank"])
def test_an_empty_or_blank_shared_amp_is_said_refused_and_a_model_mends_it(browser, setup_served, empty):
    """#478 (Sonny, 26 Dec): the compiler refuses an empty or blank rig-level
    `amp:`. The screen reads it as the shared amp's, as the agent does, and
    says the compiler's refusal: no blank, and no error from a shared amp
    with no model to show. Choosing a model mends it."""
    path = rig_file(setup_served)
    text = path.read_text()
    assert text.count("\nchannels:\n") == 1 and "\namp:" not in text
    path.write_text(text.replace("\nchannels:\n", "\n" + empty + "channels:\n"))  # after the rig is up
    page = desk_page(browser, setup_served, unlocked=True)
    p = page.page
    p.locator('[data-opener="rig"]').click()
    p.locator('#desk-panel [data-key="r:setup"]').click()
    expect(p.locator(SETUP)).to_be_visible()
    fit = p.locator(f'{SETUP} .setup-fit[data-fit="tracks"] b')
    expect(fit).to_have_text("— / 32", timeout=10000)  # refused, so no layout to count (`opened` waits for 4)
    said = p.locator(SAID)
    expect(p.locator(f'{SETUP} select[data-setup="amp-form"]')).to_have_value("shared")
    expect(said).to_have_attribute("data-setup-said", "refused")
    expect(said).to_contain_text("Refused: ")
    expect(said).to_contain_text("the shared amp: amp: is empty")
    model = p.locator(f'{SETUP} select[data-setup="shared-model"]')
    expect(model).to_have_value("")
    expect(model.locator("option").first).to_have_text("No model: choose one")
    pick(p, "shared-model", "amp/models/Clean Room.nam")
    checked(p)
    expect(said).not_to_contain_text("amp: is empty")
    expect(said).to_have_attribute("data-setup-said", "ok")
    expect(fit).to_have_text("4 / 32")
    page.close()  # and no JavaScript error meanwhile


def test_to_an_amp_per_channel_the_channel_keeps_the_shared_amps_plugin_and_knobs(browser, shared_served):
    """Output Lvl 4.0 on the shared amp is 4.0 on board's own after the
    switch and the Save: not the model alone at the default 0, which the
    page's own conversion wrote (a level change on conversion)."""
    page, p = opened(browser, shared_served)
    expect(p.locator(f'{SETUP} select[data-setup="amp-form"]')).to_have_value("shared")
    pick(p, "amp-form", "channel")
    checked(p)
    expect(p.locator(f'{SETUP} select[data-setup="amp-form"]')).to_have_value("channel")
    expect(p.locator(f'{SETUP} [data-setup-amp-said="ok"]')).to_contain_text(
        "board: each now has the shared amp's model and settings as its own amp")
    expect(p.locator(f'{SETUP} [data-input="0"]')).to_contain_text("its own amp: Clean Room")
    p.locator(f'{SETUP} [data-setup="save"]').click()
    expect(p.locator(SAID)).to_contain_text("Saved electric_board.", timeout=10000)
    saved = yaml.safe_load(rig_file(shared_served).read_text())
    assert "amp" not in saved
    by = {c["name"]: c for c in saved["channels"]}
    assert by["board"]["amp"] == {"plugin": "nam", "model": "amp/models/Clean Room.nam", "parameters": KNOBS}
    assert "amp" not in by["vocal"]  # on vocal-in, never behind the shared amp: dry as it was
    page.close()


def test_a_conversion_saved_over_knobs_saved_since_is_refused_and_the_knobs_kept(browser, shared_served):
    """#473's re-review, M1, the reviewer's case: switched to an amp per
    channel and left as a draft; meanwhile the shared amp's Output Lvl
    saved at 6.0 elsewhere (the desk's Save, as its writer writes it); then
    Save. The conversion writes the knobs it read (4.0) whole over the
    file's, and the layout hash has no knobs: board's own amp got 4.0 and
    the shared amp with 6.0 went. Now refused on the amps hash, the file as
    the other writer left it; read again, the conversion carries 6.0."""
    page, p = opened(browser, shared_served)
    pick(p, "amp-form", "channel")
    checked(p)
    expect(p.locator(f'{SETUP} select[data-setup="amp-form"]')).to_have_value("channel")
    path = rig_file(shared_served)
    theirs = other_writer(path, lambda raw: raw["amp"]["parameters"].update({"Output Lvl": 6.0}))
    p.locator(f'{SETUP} [data-setup="save"]').click()
    said = p.locator(SAID)
    expect(said).to_have_attribute("data-setup-said", "refused")
    expect(said).to_contain_text(STALE_AMPS)
    assert path.read_bytes() == theirs
    p.locator(f'{SETUP} [data-setup="reread"]').click()
    expect(said).to_have_attribute("data-setup-said", "ok")
    pick(p, "amp-form", "channel")
    checked(p)
    p.locator(f'{SETUP} [data-setup="save"]').click()
    expect(said).to_contain_text("Saved electric_board.", timeout=10000)
    saved = yaml.safe_load(path.read_text())
    assert "amp" not in saved
    assert {c["name"]: c for c in saved["channels"]}["board"]["amp"]["parameters"] == {**KNOBS, "Output Lvl": 6.0}
    page.close()


STALE_AMPS = ("electric_board not saved: electric_board.yaml's amp plugins or knobs changed since it was read, "
              "and this save would change them: nothing was written")


def test_a_conversion_from_an_amp_with_no_knobs_over_knobs_saved_since_is_refused(browser, shared_served):
    """#473's second re-review, M1b, the reviewer's case: the shared amp has
    no knobs (as Add amp writes one); switched to an amp per channel and
    left as a draft; meanwhile its knobs saved elsewhere (Output Lvl 6.0);
    then Save. The body gives no `parameters`, so it was not checked: it
    said "Saved electric_board." and the 6.0 was gone. Now refused, the
    file as the other writer left it; read again, board's own amp gets 6.0."""
    path = rig_file(shared_served)
    other_writer(path, lambda raw: raw["amp"].pop("parameters"))
    page, p = opened(browser, shared_served)
    pick(p, "amp-form", "channel")
    checked(p)
    expect(p.locator(f'{SETUP} select[data-setup="amp-form"]')).to_have_value("channel")
    theirs = other_writer(path, lambda raw: raw["amp"].update(parameters={"Output Lvl": 6.0}))
    p.locator(f'{SETUP} [data-setup="save"]').click()
    said = p.locator(SAID)
    expect(said).to_have_attribute("data-setup-said", "refused")
    expect(said).to_contain_text(STALE_AMPS)
    expect(said).not_to_contain_text("Saved electric_board.")
    assert path.read_bytes() == theirs
    p.locator(f'{SETUP} [data-setup="reread"]').click()
    expect(said).to_have_attribute("data-setup-said", "ok")
    pick(p, "amp-form", "channel")
    checked(p)
    p.locator(f'{SETUP} [data-setup="save"]').click()
    expect(said).to_contain_text("Saved electric_board.", timeout=10000)
    saved = yaml.safe_load(path.read_text())
    assert "amp" not in saved
    assert {c["name"]: c for c in saved["channels"]}["board"]["amp"]["parameters"] == {"Output Lvl": 6.0}
    page.close()


def test_two_inputs_amps_made_one_shared_amp_is_refused_on_the_amps_line(browser, two_inputs_served):
    """Two channels on different inputs never share one amp (Sonny, 24
    Dec): the agent's refusal, said on the Amps line; the draft is as it
    was, the dropdown still on an amp per channel, nothing to save."""
    page, p = opened(browser, two_inputs_served)
    before = rig_file(two_inputs_served).read_bytes()
    expect(p.locator(f'{SETUP} select[data-setup="amp-form"]')).to_have_value("channel")
    pick(p, "amp-form", "shared")
    said = p.locator(f'{SETUP} [data-setup-amp-said="refused"]')
    expect(said).to_contain_text("Not converted:")
    expect(said).to_contain_text("two channels on different inputs may not use the same shared amp")
    expect(p.locator(f'{SETUP} select[data-setup="amp-form"]')).to_have_value("channel")
    expect(p.locator(f'{SETUP} [data-setup-cpu]')).to_have_text("2 NAMs, a process each: their CPU on the rig is not measured yet")
    expect(p.locator(f'{SETUP} [data-setup="save"]')).to_be_disabled()
    assert rig_file(two_inputs_served).read_bytes() == before
    page.close()


def test_a_save_after_another_keeps_the_knobs_saved_since_the_screen_read_the_file(browser, shared_served):
    """#445's review, M2: the screen sent every amp's knobs as its draft had
    them, so a save put back the knobs the file had when the screen opened
    over those saved since (Input Lvl 5.0 back to 1.5). The file's own amp,
    unchanged on the screen, is sent as its model: the file's knobs stay."""
    page, p = opened(browser, shared_served)
    path = rig_file(shared_served)
    path.write_text(path.read_text().replace("Input Lvl: 1.5", "Input Lvl: 5.0", 1))  # a save from elsewhere
    p.locator(f'{SETUP} [data-track="vocal"]').click()
    pick(p, "ch-input:vocal", "guitar-in")
    checked(p)
    p.locator(f'{SETUP} [data-setup="save"]').click()
    expect(p.locator(SAID)).to_contain_text("Saved electric_board.", timeout=10000)
    saved = yaml.safe_load(path.read_text())
    assert saved["amp"] == {"plugin": "nam", "model": "amp/models/Clean Room.nam",
                            "parameters": {**KNOBS, "Input Lvl": 5.0}}, saved["amp"]
    assert saved["channels"][1]["input"] == "guitar-in"
    page.close()


def test_the_amps_line_goes_with_the_next_edit(browser, shared_served):
    """#445's review, U9: what a conversion said is about the draft it
    made; another edit takes it away."""
    page, p = opened(browser, shared_served)
    pick(p, "amp-form", "channel")
    checked(p)
    said = p.locator(f'{SETUP} [data-setup-amp-said]')
    expect(said).to_have_count(1)
    p.locator(f'{SETUP} [data-track="vocal"]').click()
    pick(p, "ch-input:vocal", "guitar-in")
    checked(p)
    expect(said).to_have_count(0)
    page.close()


def test_a_conversion_answered_after_another_edit_does_not_undo_it(browser, shared_served):
    """#445's review, L3: the agent's answer to the Amps dropdown, come
    back after an edit made while it was asked, would put back the draft
    as it was before that edit. It is dropped, as a late check is."""
    page, p = opened(browser, shared_served)
    held = []
    p.route("**/rigs/*/amps", lambda route: held.append(route))
    pick(p, "amp-form", "channel")
    deadline = 50
    while not held and deadline:
        p.wait_for_timeout(100)
        deadline -= 1
    assert held, "the conversion was asked"
    p.locator(f'{SETUP} [data-track="vocal"]').click()
    pick(p, "ch-input:vocal", "guitar-in")
    checked(p)
    held[0].continue_()
    p.wait_for_timeout(500)  # the answer in, and dropped
    checked(p)
    expect(p.locator(f'{SETUP} select[data-setup="amp-form"]')).to_have_value("shared")
    expect(p.locator(f'{SETUP} [data-setup-amp-said]')).to_have_count(0)
    expect(p.locator(f'{SETUP} select[data-setup="ch-input:vocal"]')).to_have_value("guitar-in")
    page.close()


def test_of_two_conversions_asked_in_a_row_the_second_is_kept(browser, shared_served):
    """#445's review, J4: two picks of the Amps dropdown, the first not yet
    answered when the second is made, answered in order. The first's answer
    is not the newest asked for, and is dropped; kept, it would replace the
    draft the second was asked from, and the second's answer, the one meant,
    would then be dropped as stale."""
    page, p = opened(browser, shared_served)
    held = []
    p.route("**/rigs/*/amps", lambda route: held.append(route))
    pick(p, "amp-form", "channel")
    for _ in range(50):
        if held:
            break
        p.wait_for_timeout(100)
    pick(p, "amp-form", "none")
    for _ in range(50):
        if len(held) == 2:
            break
        p.wait_for_timeout(100)
    assert len(held) == 2, "both conversions were asked"
    held[0].continue_()
    p.wait_for_timeout(300)
    held[1].continue_()
    checked(p)
    expect(p.locator(f'{SETUP} select[data-setup="amp-form"]')).to_have_value("none")
    expect(p.locator(f'{SETUP} [data-setup-amp-said="ok"]')).to_contain_text("the shared amp is gone")
    page.close()


def test_a_recording_group_is_a_dropdown_once_the_rig_has_one(browser, setup_served):
    page, p = opened(browser, setup_served)
    p.locator(f'{SETUP} [data-track="board"]').click()
    expect(p.locator(f'{SETUP} select[data-setup="ch-group:board"]')).to_be_disabled()
    p.locator(f'{SETUP} [data-setup="group-name"]').fill("guitars")
    p.locator(f'{SETUP} [data-setup="add-group"]').click()
    checked(p)
    expect(p.locator(f'{SETUP} select[data-setup="ch-group:board"]')).to_be_enabled()
    pick(p, "ch-group:board", "guitars")
    checked(p)
    expect(p.locator(f'{SETUP} select[data-setup="ch-group:board"]')).to_have_value("guitars")
    page.close()


def test_a_layout_past_sushi_is_refused_in_the_compilers_words_and_cannot_be_saved(browser, setup_served):
    page, p = opened(browser, setup_served)
    before = rig_file(setup_served).read_bytes()
    for _ in range(2):
        p.locator(f'{SETUP} [data-setup="add-channel"]').click()
        p.locator(f'{SETUP} [data-setup="done"]').click()
    checked(p)
    said = p.locator(SAID)
    expect(said).to_have_attribute("data-setup-said", "refused")
    expect(said).to_contain_text(re.compile(r"Refused: electric_board\.yaml: 4 channels need 10 outputs.*Sushi has 8"))
    expect(p.locator(f'{SETUP} [data-setup="save"]')).to_be_disabled()
    p.locator(f'{SETUP} [data-setup="revert"]').click()
    checked(p)
    expect(said).to_have_attribute("data-setup-said", "ok")
    assert rig_file(setup_served).read_bytes() == before
    page.close()


def test_save_writes_the_rig_and_the_machine_file_keeping_their_comments(browser, setup_served):
    page, p = opened(browser, setup_served)
    machine = setup_served.save.machine
    p.locator(f'{SETUP} [data-track="vocal"]').click()
    pick(p, "ch-input:vocal", "guitar-in")
    checked(p)
    p.locator(f'{SETUP} [data-setup="view:devices"]').click()
    label = p.locator(f'{SETUP} [data-setup="label:Audient iD14:capture_AUX0"]')
    label.fill("iD14 input 1")
    label.press("Tab")
    checked(p)
    p.locator(f'{SETUP} [data-setup="save"]').click()
    expect(p.locator(SAID)).to_contain_text("Saved electric_board.", timeout=10000)
    data = yaml.safe_load(machine.read_text())
    assert data["roles"]["guitar-in"]["label"] == "iD14 input 1"
    assert machine.read_text().startswith(FROZEN_LAPTOP.read_text().splitlines()[0])  # its comments kept
    rig = rig_file(setup_served).read_text()
    assert yaml.safe_load(rig)["channels"][1]["input"] == "guitar-in"
    assert "# the drive: a comment the save keeps" in rig
    expect(p.locator(f'{SETUP} [data-setup="save"]')).to_be_disabled()  # read again: nothing left to save
    page.close()


def test_play_holds_save_and_says_why(browser, setup_served):
    page, p = opened(browser, setup_served, unlocked=False)
    before = rig_file(setup_served).read_bytes()
    p.locator(f'{SETUP} [data-track="vocal"]').click()
    pick(p, "ch-input:vocal", "guitar-in")
    checked(p)
    save = p.locator(f'{SETUP} [data-setup="save"]')
    expect(save).to_have_attribute("aria-disabled", "true")
    save.click(force=True)  # aria-disabled: Playwright's click would wait for it
    expect(p.locator(".desk-msg-text")).to_have_text("Edit first")
    assert rig_file(setup_served).read_bytes() == before
    page.close()


def test_a_save_of_a_machine_file_changed_since_it_was_read_is_refused(browser, setup_served):
    page, p = opened(browser, setup_served)
    machine = setup_served.save.machine
    p.locator(f'{SETUP} [data-setup="view:devices"]').click()
    pick(p, "kind:Audient iD14:capture_AUX2", "mic")
    checked(p)
    changed = machine.read_text() + "# changed by hand while the screen was open\n"
    machine.write_text(changed)
    p.locator(f'{SETUP} [data-setup="save"]').click()
    said = p.locator(SAID)
    expect(said).to_have_attribute("data-setup-said", "refused")
    expect(said).to_contain_text("changed since it was read: nothing was written")
    assert machine.read_text() == changed
    p.locator(f'{SETUP} [data-setup="reread"]').click()
    expect(said).to_have_attribute("data-setup-said", "ok")
    expect(p.locator(f'{SETUP} select[data-setup="kind:Audient iD14:capture_AUX2"]')).to_have_value("")
    page.close()


def other_writer(path, change):
    """Another writer's edit of the rig file (another page, by hand), as the
    rig files' writers write it: `change` of its data. Its bytes after."""
    from sushi_rig.rigfile import write_rig

    raw = yaml.safe_load(path.read_text())
    change(raw)
    write_rig(path, raw)
    return path.read_bytes()


ANOTHER_WRITERS = {
    "a-channel-added": lambda raw: raw["channels"].append({"name": "keys", "input": "vocal-in", "width": "mono",
                                                           "chain": []}),
    "an-input-changed": lambda raw: raw["channels"][0].update(input="vocal-in"),
}


@pytest.mark.parametrize("change", list(ANOTHER_WRITERS))
def test_a_save_over_another_writers_layout_change_is_refused_and_their_file_kept(browser, setup_served, change):
    """#473's review, L3: the screen posts a whole layout made on the file
    as it read it; another writer's change since to what the save
    overwrites (a channel added, which the save would take away; an input
    changed, which it would put back) was written over. The save sends the
    layout hash it read, and the agent refuses it, as it refuses a machine
    file changed since; the file is left as the other writer made it. Read
    again, the save is made on it. (A change to what the save keeps, amp
    knobs, refuses nothing: the M2 test above.)"""
    page, p = opened(browser, setup_served)
    p.locator(f'{SETUP} [data-track="vocal"]').click()
    pick(p, "ch-input:vocal", "guitar-in")
    checked(p)
    path = rig_file(setup_served)
    theirs = other_writer(path, ANOTHER_WRITERS[change])
    p.locator(f'{SETUP} [data-setup="save"]').click()
    said = p.locator(SAID)
    expect(said).to_have_attribute("data-setup-said", "refused")
    expect(said).to_contain_text("electric_board not saved: electric_board.yaml's channels, inputs, amps or groups "
                                 "changed since it was read: nothing was written")
    assert path.read_bytes() == theirs
    p.locator(f'{SETUP} [data-setup="reread"]').click()
    expect(said).to_have_attribute("data-setup-said", "ok")
    # Made again on the file as it is now (vocal still open), the save goes
    # through and keeps the other writer's change.
    pick(p, "ch-input:vocal", "guitar-in")
    checked(p)
    p.locator(f'{SETUP} [data-setup="save"]').click()
    expect(said).to_contain_text("Saved electric_board.", timeout=10000)
    saved = {c["name"]: c for c in yaml.safe_load(path.read_text())["channels"]}
    assert saved["vocal"]["input"] == "guitar-in"
    if change == "a-channel-added":
        assert saved["keys"]["input"] == "vocal-in"
    else:
        assert saved["board"]["input"] == "vocal-in"
    page.close()


def test_a_stale_rig_refused_after_the_machine_file_saved_stays_said_with_read_again(browser, setup_served):
    """#473's re-review, M2: a channel's input and a device's kind changed,
    another writer adds a channel, Save. The machine file is written and the
    rig refused `stale`, rightly; then the read for the machine file's new
    hash cleared what was said, and the screen said "Nothing changed…" with
    no Read again. The refusal, and its Read again, now stay."""
    page, p = opened(browser, setup_served)
    p.locator(f'{SETUP} [data-track="vocal"]').click()
    pick(p, "ch-input:vocal", "guitar-in")
    checked(p)
    p.locator(f'{SETUP} [data-setup="view:devices"]').click()
    pick(p, "kind:Audient iD14:capture_AUX2", "mic")
    checked(p)
    path = rig_file(setup_served)
    theirs = other_writer(path, ANOTHER_WRITERS["a-channel-added"])
    machine = setup_served.save.machine
    was = machine.read_text()
    p.locator(f'{SETUP} [data-setup="save"]').click()
    said = p.locator(SAID)
    until(lambda: machine.read_text() != was)  # the machine file written
    expect(said).to_contain_text("Saved ")
    settled(p)
    expect(said).to_have_attribute("data-setup-said", "refused")
    # #473's second re-review, N2: the screen has read the files again and
    # let go of the rig changes, so the line says they need making again.
    expect(said.locator("p").last).to_have_text(
        "electric_board not saved: its file changed elsewhere since this screen read it, so nothing was written "
        "to it. The machine file was saved, and both files have been read again as they are now: make your "
        "changes to electric_board again.")
    expect(said).not_to_contain_text("Read it again and make the change on that")
    expect(said).not_to_contain_text("Nothing changed")
    expect(p.locator(f'{SETUP} [data-setup="reread"]')).to_be_visible()
    assert path.read_bytes() == theirs
    p.locator(f'{SETUP} [data-setup="reread"]').click()
    expect(said).to_have_attribute("data-setup-said", "ok")
    page.close()


def test_a_failed_read_after_the_machine_file_saved_is_said_beside_the_rigs_refusal(browser, setup_served):
    """#473's second re-review, N1: after the machine file saved and the rig
    was refused, the read for the new hash failed ("could not be read"),
    and putting the refusal back hid that. Both are said now."""
    page, p = opened(browser, setup_served)
    p.locator(f'{SETUP} [data-track="vocal"]').click()
    pick(p, "ch-input:vocal", "guitar-in")
    checked(p)
    p.locator(f'{SETUP} [data-setup="view:devices"]').click()
    pick(p, "kind:Audient iD14:capture_AUX2", "mic")
    checked(p)
    other_writer(rig_file(setup_served), ANOTHER_WRITERS["a-channel-added"])

    def refuse_reads(route):
        if route.request.method == "GET":
            route.fulfill(status=500, json={"ok": False, "reason": "a read refused for the test"})
        else:
            route.continue_()

    p.route("**/rigs/electric_board/layout", refuse_reads)
    p.locator(f'{SETUP} [data-setup="save"]').click()
    said = p.locator(SAID)
    expect(said).to_contain_text("electric_board could not be read: a read refused for the test")
    expect(said).to_have_attribute("data-setup-said", "refused")
    expect(said).to_contain_text("electric_board not saved: electric_board.yaml's channels, inputs, amps or "
                                 "groups changed since it was read")
    page.close()


def test_a_name_a_rig_uses_cannot_be_taken_away(browser, setup_served):
    page, p = opened(browser, setup_served)
    p.locator(f'{SETUP} [data-setup="view:devices"]').click()
    pick(p, "kind:Audient iD14:capture_AUX1", "")
    checked(p)
    said = p.locator(SAID)
    expect(said).to_have_attribute("data-setup-said", "refused")
    expect(said).to_contain_text("vocal-in cannot go: electric_board uses it. Change the rig first")
    expect(p.locator(f'{SETUP} [data-setup="save"]')).to_be_disabled()
    page.close()


def test_a_new_name_is_offered_to_a_channel_once_named(browser, setup_served):
    """A port named on Devices (a kind picked) is a channel's input at once,
    in the draft, before anything is saved."""
    page, p = opened(browser, setup_served)
    p.locator(f'{SETUP} [data-setup="view:devices"]').click()
    pick(p, "kind:Audient iD14:capture_AUX2", "mic")
    checked(p)
    p.locator(f'{SETUP} [data-setup="view:io"]').click()
    p.locator(f'{SETUP} [data-track="vocal"]').click()
    pick(p, "ch-input:vocal", "audient-capture-aux2")
    checked(p)
    expect(p.locator(SAID)).to_have_attribute("data-setup-said", "ok")
    expect(p.locator(f'{SETUP} [data-input="1"]')).to_contain_text("Audient iD14 capture_AUX2")
    page.close()


def test_the_devices_are_read_on_open_and_on_refresh_never_polled(browser, setup_served):
    """GET /devices runs pw-dump: read when the screens open and when
    Refresh is pressed, not on a timer and not after a save (#418 review)."""
    page = desk_page(browser, setup_served, unlocked=True)
    p = page.page
    asked = []
    p.on("request", lambda r: asked.append(r.url) if r.url.endswith("/devices") else None)
    p.locator('[data-opener="rig"]').click()
    p.locator('#desk-panel [data-key="r:setup"]').click()
    expect(p.locator(f'{SETUP} .setup-fit[data-fit="tracks"] b')).to_have_text("4 / 32", timeout=10000)
    p.locator(f'{SETUP} [data-setup="view:devices"]').click()
    label = p.locator(f'{SETUP} [data-setup="label:Audient iD14:capture_AUX0"]')
    label.fill("In 1")
    label.press("Tab")
    checked(p)
    p.locator(f'{SETUP} [data-setup="save"]').click()
    expect(p.locator(SAID)).to_contain_text("Saved", timeout=10000)
    p.wait_for_timeout(2500)  # past the desk's own polls
    assert len(asked) == 1, asked
    with p.expect_response(lambda r: r.url.endswith("/devices"), timeout=5000):
        p.locator(f'{SETUP} [data-setup="refresh-devices"]').click()
    assert len(asked) == 2, asked
    page.close()


def test_a_pair_that_would_stop_a_rig_coming_up_is_refused_before_save(browser, setup_served):
    """#418 review, H1, from the screen: vocal-in made stereo with the next
    port is what the dropdown writes, and electric_board's mono vocal
    channel could not be wired on it. The check says so, naming the rig,
    and Save is off."""
    page, p = opened(browser, setup_served)
    before = setup_served.save.machine.read_bytes()
    p.locator(f'{SETUP} [data-setup="view:devices"]').click()
    pick(p, "pair:Audient iD14:capture_AUX1", "stereo")
    checked(p)
    said = p.locator(SAID)
    expect(said).to_have_attribute("data-setup-said", "refused")
    expect(said).to_contain_text("electric_board would not come up")
    expect(p.locator(f'{SETUP} [data-setup="save"]')).to_be_disabled()
    pick(p, "pair:Audient iD14:capture_AUX1", "mono")
    checked(p)
    expect(said).to_have_attribute("data-setup-said", "ok")
    assert setup_served.save.machine.read_bytes() == before
    page.close()


def test_only_what_changed_of_a_role_is_sent(blank):
    """The agent patches a role and reads the graph only for changed ports
    or kind: a label's edit sends the label alone, so it costs no pw-dump."""
    got = rigjs(blank, """
      const original = {g: {ports: ['A:1'], mono_to_stereo: true, kind: 'instrument'}, m: ['A:5', 'A:6']};
      const roles = R.setupRoles(original, null);
      let edit = R.setupWithRole(null, 'g', {...roles.g, label: 'In 1'});
      edit = R.setupWithRole(edit, 'm', {...roles.m});
      edit = R.setupWithRole(edit, 'n', {ports: ['A:2'], mono_to_stereo: false, label: null, kind: 'mic'});
      const paired = R.setupWithRole(null, 'g', {...roles.g, ports: ['A:1', 'A:2'], mono_to_stereo: false});
      return [R.setupMachineBody(edit, original), R.setupMachineBody(paired, original),
        R.setupMachineBody(R.setupWithRole(null, 'm', {...roles.m}), original)];
    """)
    assert got[0] == {"roles": {"g": {"label": "In 1"},
                                "n": {"ports": ["A:2"], "mono_to_stereo": None, "label": None, "kind": "mic"}}}
    assert got[1] == {"roles": {"g": {"ports": ["A:1", "A:2"], "mono_to_stereo": None}}}
    assert got[2] is None  # an edit that changes nothing is nothing to save


def test_a_label_edit_checks_and_saves_the_label_alone(browser, setup_served):
    page, p = opened(browser, setup_served)
    sent = []
    p.on("request", lambda r: sent.append((r.url, r.post_data_json)) if r.method == "POST" and (
        r.url.endswith("/layout/check") or r.url.endswith("/machine")) else None)
    p.locator(f'{SETUP} [data-setup="view:devices"]').click()
    label = p.locator(f'{SETUP} [data-setup="label:Audient iD14:capture_AUX0"]')
    label.fill("In 1")
    label.press("Tab")
    checked(p)
    p.locator(f'{SETUP} [data-setup="save"]').click()
    expect(p.locator(SAID)).to_contain_text("Saved", timeout=10000)
    bodies = [b for url, b in sent if url.endswith("/layout/check") and b.get("machine")]
    assert bodies and all(b["machine"] == {"roles": {"guitar-in": {"label": "In 1"}}} for b in bodies), bodies
    saves = [b for url, b in sent if url.endswith("/machine")]
    assert len(saves) == 1 and saves[0]["roles"] == {"guitar-in": {"label": "In 1"}}, saves
    page.close()


def test_a_kind_the_agent_could_not_check_is_said_and_saved(browser, setup_served, monkeypatch):
    """#418 review, L2: a kind changed with no graph to read is saved, and
    the line says it was not checked, before Save and after."""
    page, p = opened(browser, setup_served)
    p.locator(f'{SETUP} [data-setup="view:devices"]').click()
    expect(p.locator(f'{SETUP} select[data-setup="kind:Audient iD14:capture_AUX0"]')).to_have_count(1)
    # The devices were read on open; the graph goes away after.
    monkeypatch.setattr(patchbay, "read_pw_dump", lambda timeout=None: (_ for _ in ()).throw(
        patchbay.PatchbayError(["pw-dump: not found"])))
    pick(p, "kind:Audient iD14:capture_AUX0", "mic")
    checked(p)
    said = p.locator(SAID)
    expect(said).to_have_attribute("data-setup-said", "ok")
    expect(said).to_contain_text("guitar-in's kind was not checked: there is no graph to read.")
    p.locator(f'{SETUP} [data-setup="save"]').click()
    expect(said).to_contain_text("Saved", timeout=10000)
    expect(said).to_contain_text("guitar-in's kind was not checked: there is no graph to read.")
    assert yaml.safe_load(setup_served.save.machine.read_text())["roles"]["guitar-in"]["kind"] == "mic"
    page.close()


def test_groups_removed_renamed_and_recorded_as_master_alone(blank):
    """Lane 7's read of the screens, against the design: the last group
    gone is a stem per channel again (no `recording:`), not `groups: []`,
    which records the master alone and is offered by name; a rename and a
    removal carry every channel's `group:` with them in the same draft."""
    got = rigjs(blank, """
      const raw = {channels: [{name: 'a', group: 'band'}, {name: 'b', group: 'band'}, {name: 'c', group: 'vox'}],
                   recording: {groups: ['band', 'vox']}};
      const one = R.setupWithoutGroup(raw, 'band');
      const none = R.setupWithoutGroup(one, 'vox');
      const renamed = R.setupRenamedGroup(raw, 'band', ' guitars ').draft;
      return [one, none, R.setupLayoutBody(none).groups, renamed,
        R.setupRenamedGroup(raw, 'band', 'vox'), R.setupRenamedGroup(raw, 'band', '  '),
        R.setupWithRecording(raw, 'master'), R.setupLayoutBody(R.setupWithRecording(raw, 'master')).groups,
        R.setupWithRecording(raw, 'each'),
        [R.setupRecording(raw), R.setupRecording(none), R.setupRecording(R.setupWithRecording(raw, 'master'))],
        R.setupGroupRows(R.setupWithChannelGroup(raw, 'c', null), {tracks: [
          {name: 'group_band', kind: 'group', group: 'band', outputs: [2, 3]},
          {name: 'group_vox', kind: 'group', group: 'vox', outputs: [4, 5]}]}),
        raw];
    """)
    one, none, none_groups, renamed, clash, empty, master, master_groups, each, modes, rows, raw = got
    assert one == {"channels": [{"name": "a"}, {"name": "b"}, {"name": "c", "group": "vox"}],
                   "recording": {"groups": ["vox"]}}
    assert none == {"channels": [{"name": "a"}, {"name": "b"}, {"name": "c"}]} and none_groups is None
    assert renamed == {"channels": [{"name": "a", "group": "guitars"}, {"name": "b", "group": "guitars"},
                                    {"name": "c", "group": "vox"}], "recording": {"groups": ["guitars", "vox"]}}
    assert clash == {"refused": "There is a group called vox already."}
    assert empty == {"refused": "A group needs a name: Remove takes one away."}
    assert master == {"channels": [{"name": "a"}, {"name": "b"}, {"name": "c"}], "recording": {"groups": []}}
    assert master_groups == []
    assert each == none
    assert modes == ["groups", "each", "master"]
    assert rows == [{"group": "band", "channels": ["a", "b"], "empty": False, "outputs": [2, 3]},
                    {"group": "vox", "channels": [], "empty": True, "outputs": [4, 5]}]
    assert raw["recording"] == {"groups": ["band", "vox"]}, "pure: the draft given is not changed"


def add_group(p, name):
    p.locator(f'{SETUP} [data-setup="group-name"]').fill(name)
    p.locator(f'{SETUP} [data-setup="add-group"]').click()
    checked(p)


def test_a_group_renamed_and_removed_is_saved_with_its_channels_in_one_save(browser, setup_served):
    """A rename changes `groups` and every channel's `group:` in one save; a
    removal clears its channels' `group:`, or the compiler would refuse;
    the last one gone, the file has no `recording:` at all. Saving the
    running rig's groups restarts it at the reload, and Save says so, with
    why, before it is pressed."""
    page, p = opened(browser, setup_served)
    add_group(p, "guitars")
    add_group(p, "spare")
    p.locator(f'{SETUP} [data-track="board"]').click()
    pick(p, "ch-group:board", "guitars")
    checked(p)
    p.locator(f'{SETUP} [data-setup="done"]').click()
    # The empty group greyed on the tracks plate, worked out from the draft.
    expect(p.locator(f'{SETUP} .setup-group[data-group="spare"]')).to_have_class(re.compile(r"\bempty\b"))
    expect(p.locator(f'{SETUP} .setup-group[data-group="guitars"]')).not_to_have_class(re.compile(r"\bempty\b"))
    expect(p.locator(f'{SETUP} .setup-group[data-group="guitars"]')).to_contain_text("board")
    expect(p.locator(f'{SETUP} select[data-setup="recording"]')).to_have_value("groups")
    rename = p.locator(f'{SETUP} [data-setup="group:guitars"]')
    rename.fill("strings")
    rename.press("Tab")
    checked(p)
    p.locator(f'{SETUP} [data-setup="remove-group:spare"]').click()
    checked(p)
    said = p.locator(SAID)
    expect(said).to_have_attribute("data-setup-said", "ok")
    save = p.locator(f'{SETUP} [data-setup="save"]')
    # Said before Save is pressed: the restart, and why (a group's track added or taken away).
    expect(said).to_contain_text(re.compile(r"Save writes electric_board's file; .*the reload restarts it \(.+\)"))
    save.click()
    expect(said).to_contain_text("Saved electric_board. It plays as it was until it is reloaded, and the reload restarts it.",
                                 timeout=10000)
    data = yaml.safe_load(rig_file(setup_served).read_text())
    assert data["recording"] == {"groups": ["strings"]}
    assert [c.get("group") for c in data["channels"]] == ["strings", None]
    # The last one removed: a stem per channel again, no `recording:` left.
    p.locator(f'{SETUP} [data-setup="remove-group:strings"]').click()
    checked(p)
    expect(p.locator(f'{SETUP} select[data-setup="recording"]')).to_have_value("each")
    save.click()
    expect(said).to_contain_text("Saved", timeout=10000)
    data = yaml.safe_load(rig_file(setup_served).read_text())
    assert "recording" not in data and all("group" not in c for c in data["channels"])
    page.close()


def test_the_master_alone_is_offered_by_name_and_saved_as_no_groups(browser, setup_served):
    page, p = opened(browser, setup_served)
    pick(p, "recording", "master")
    checked(p)
    expect(p.locator(SAID)).to_have_attribute("data-setup-said", "ok")
    p.locator(f'{SETUP} [data-setup="save"]').click()
    expect(p.locator(SAID)).to_contain_text("Saved", timeout=10000)
    assert yaml.safe_load(rig_file(setup_served).read_text())["recording"] == {"groups": []}
    page.close()


def test_a_label_cleared_is_sent_as_null_and_taken_off_the_file(browser, setup_served):
    """#432's review: a label cleared and sent as "" is refused as blank;
    the screen sends null, which takes it away."""
    page, p = opened(browser, setup_served)
    sent = []
    p.on("request", lambda r: sent.append(r.post_data_json) if r.method == "POST" and r.url.endswith("/machine") else None)
    p.locator(f'{SETUP} [data-setup="view:devices"]').click()
    label = p.locator(f'{SETUP} [data-setup="label:Audient iD14:capture_AUX0"]')
    save = p.locator(f'{SETUP} [data-setup="save"]')
    label.fill("In 1")
    label.press("Tab")
    checked(p)
    save.click()
    expect(p.locator(SAID)).to_contain_text("Saved", timeout=10000)
    assert yaml.safe_load(setup_served.save.machine.read_text())["roles"]["guitar-in"]["label"] == "In 1"
    label = p.locator(f'{SETUP} [data-setup="label:Audient iD14:capture_AUX0"]')
    label.fill("   ")
    label.press("Tab")
    checked(p)
    expect(p.locator(SAID)).to_have_attribute("data-setup-said", "ok")
    save.click()
    expect(p.locator(SAID)).to_contain_text("Saved", timeout=10000)
    assert sent[-1]["roles"] == {"guitar-in": {"label": None}}, sent
    assert "label" not in yaml.safe_load(setup_served.save.machine.read_text())["roles"]["guitar-in"]
    page.close()
