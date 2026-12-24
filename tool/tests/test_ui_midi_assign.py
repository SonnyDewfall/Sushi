"""Assigning pedal controls in the rack (#192): a badge beside an effect's
on/off and by a channel's name, each opening a panel of selects; the Pedals
section under the strips, saying what each control does on this rig, with
its "heard" light and the device's state.

Two layers, as test_ui.py has them: rig.js's decisions imported into a bare
page, then the rack driven in Chromium against a real agent over the fake of
`ui_fake.py` with pedals (`Served(save=True, pedals=True)`): the agent's real
POST /rig/midi/assign writes the fake checkout's rig file through the real
compiler, and the agent's real MIDI listener reads `ui_fake.UiPedals`' fake
port, into which a test sends what the FBV would.

What stands in for what: Sushi is `ui_fake.UiRig`, the board is bytes put on
a queue, and a restart is `UiLifecycle`'s (the running config compiled again
from the file). Nothing here is the rig machine, a phone or a pedal.
"""

from __future__ import annotations

import re

import pytest
import yaml

pytest.importorskip("aiohttp")

from test_ui import Page, blank, browser, expect, rigjs, served, until  # noqa: E402,F401
from ui_fake import Served  # noqa: E402

PHONE = {"width": 390, "height": 844}


@pytest.fixture
def pedals_served():
    with Served(save=True, pedals=True) as s:
        yield s


def rack(browser, s, **size):
    page = Page(browser, s.url + "/#rack", **size)
    page.page.wait_for_selector(".pedal-badge")
    return page


def unlock(p):
    lock = p.locator("button.lock")
    lock.click()
    lock.click()
    expect(lock).to_have_text("Lock off · editing")


def midi_of(s):
    return yaml.safe_load((s.save.root / "config" / "rigs" / "electric_board.yaml").read_text()).get("midi")


def badge(p, target):
    return p.locator(f'.pedal-badge[aria-label^="Pedal for {target}:"]')


def open_panel(p, target):
    badge(p, target).first.click()
    panel = p.get_by_role("group", name=f"Pedal for {target}")
    expect(panel).to_be_visible()
    return panel


def summary(p, control):
    return p.locator(f'section.pedals .pedal-row[data-control="{control}"] .does')


# --------------------------------------------------------------------------- #
# The decisions, pure (rig.js)
# --------------------------------------------------------------------------- #

# #224: A and B free, C Next and D Mute all, which take nothing (#266: a job
# always wins), as GET /midi says them, for the board as #204 captured it:
# A to D `single`, the pedal and the wah (CC 7 and 11, heel 20) and the toe
# switch, latching (#205).
FBV = {"name": "fbv", "type": "pedal", "port": "FBV", "channel": 0, "controls": [
    {"name": "a", "sends": {"cc": 20}, "kind": "switch", "behaviour": "single", "range": None, "job": None, "takes": ["bypass", "mute"]},
    {"name": "b", "sends": {"cc": 21}, "kind": "switch", "behaviour": "single", "range": None, "job": None, "takes": ["bypass", "mute"]},
    {"name": "c", "sends": {"cc": 22}, "kind": "switch", "behaviour": "single", "range": None, "job": "next", "takes": []},
    {"name": "d", "sends": {"cc": 23}, "kind": "switch", "behaviour": "single", "range": None, "job": "mute-all", "takes": []},
    {"name": "pedal", "sends": {"cc": 7}, "kind": "expression", "behaviour": None, "range": [20, 127], "job": None,
     "takes": ["volume", "parameter", "blend"]},
    {"name": "wah", "sends": {"cc": 11}, "kind": "expression", "behaviour": None, "range": [20, 127], "job": None,
     "takes": ["volume", "parameter", "blend"]},
    {"name": "toe", "sends": {"cc": 43}, "kind": "switch", "behaviour": "latching", "range": None, "job": None,
     "takes": ["bypass", "mute"]}]}
MIDI = {"ok": True, "status": 200, "body": {"ok": True, "controllers": [FBV], "rig": "electric_board",
        "assignments": {"controller": "fbv", "port": 0, "programs": None, "controls": [
            {"control": "a", "bypass": "board/overdrive"}, {"control": "pedal", "volume": "vocal"}]}, "ignored": [],
        "machine": "box.yaml"}}


def test_only_the_controls_that_can_take_a_target_are_offered_and_a_job_shown_disabled(blank):
    out = rigjs(blank, """
      const b = R.pedalBoard(arg);
      return {
        controller: b.controller,
        onoff: R.pedalOptions(b, 'bypass', 'board/delay').map((o) => [o.value, o.label, !!o.disabled]),
        mute: R.pedalOptions(b, 'mute', 'vocal').map((o) => o.value),
        volume: R.pedalOptions(b, 'volume', 'board').map((o) => [o.value, o.label]),
        on: [R.pedalOn(b, 'bypass', 'board/overdrive'), R.pedalOn(b, 'volume', 'vocal'), R.pedalOn(b, 'mute', 'vocal')],
      };""", MIDI)
    assert out["controller"] == "fbv"
    assert out["onoff"] == [["", "none", False], ["a", "A (now board/overdrive on/off)", False], ["b", "B", False],
                            ["c", "C · Next", True], ["d", "D · Mute all", True], ["toe", "toe", False]]
    assert out["mute"] == ["", "a", "b", "c", "d", "toe"], "every switch, C and D shown with their jobs, disabled (#266)"
    assert out["volume"] == [["", "none"], ["pedal", "pedal (now vocal volume)"], ["wah", "wah"]]
    assert out["on"] == ["a", "pedal", None]


def test_a_choice_that_moves_a_control_asks_first_naming_what_it_is_taken_from(blank):
    out = rigjs(blank, """
      const b = R.pedalBoard(arg);
      return {
        move: R.pedalChoice(b, 'mute', 'vocal', 'a'),
        fresh: R.pedalChoice(b, 'mute', 'vocal', 'b'),
        off: R.pedalChoice(b, 'bypass', 'board/overdrive', ''),
        same: R.pedalChoice(b, 'bypass', 'board/overdrive', 'a'),
        asked: R.pedalChoice(R.pedalBoard({ok: true, body: {controllers: [arg.body.controllers[0], {...arg.body.controllers[0], name: 'fbv2'}], assignments: null}}, 'fbv2'), 'mute', 'vocal', 'd', 'fbv2'),
      };""", MIDI)
    assert out["move"]["confirm"] == "A is on board/overdrive on/off. Move it to vocal on/off?"
    assert out["move"]["moveLabel"] == "Move A" and out["move"]["call"] == {"path": "/rig/midi/assign",
                                                                         "json": {"control": "a", "mute": "vocal"}}
    assert out["fresh"]["confirm"] is None and out["fresh"]["call"]["json"] == {"control": "b", "mute": "vocal"}
    assert out["off"]["call"]["json"] == {"control": "a", "none": True} and out["off"]["confirm"] is None
    assert out["same"] is None, "nothing changes, nothing is sent"
    assert out["asked"]["call"]["json"] == {"control": "d", "mute": "vocal", "controller": "fbv2"}


def test_the_lights_and_states(blank):
    out = rigjs(blank, """
      const health = (seen, state = 'listening', extra = {}) => ({ok: true, body: {agent: {midi: {
        state, feeds: [{controller: 'fbv', state, required: false, problem: extra.problem || null}], seen: {fbv: seen}}}}});
      const b = R.pedalBoard(arg);
      const h1 = health({a: {count: 2, value: 0, ago: 30}});
      const h2 = health({a: {count: 4, value: 0, ago: 0.2}, pedal: {count: 1, value: 90, ago: 0.1}});
      const first = R.pedalLights({}, h1, 'fbv', 1000);
      const second = R.pedalLights(first, h2, 'fbv', 2000);
      const third = R.pedalLights(second, h2, 'fbv', 4000);
      return {
        old: R.pedalSummary(b, first, 1000).find((r) => r.control === 'a').lit,
        rows: R.pedalSummary(b, second, 2000).map((r) => [r.name, r.does, r.lit, r.value]),
        later: R.pedalSummary(b, third, 4000).map((r) => r.lit),
        states: ['listening', 'absent', 'waiting', 'failed'].map((s) =>
          R.pedalDeviceState(health({}, s, {problem: 'it broke'}), 'fbv').text),
        waiting: R.pedalDeviceState(health({}, 'waiting', {}), 'fbv').title,
        down: R.pedalDeviceState({ok: true, body: {agent: {midi: {state: 'off', reason: 'no rig is running', feeds: []}}}}, 'fbv').text,
        locked: R.lockRefusal(true, 'pedal'), open: R.lockRefusal(false, 'pedal'),
      };""", MIDI)
    assert out["old"] is False, "a count first seen long after it was heard does not light"
    assert out["rows"] == [["A", "board/overdrive on/off", True, None], ["B", "nothing on this rig", False, None],
                           ["C", "Next", False, None], ["D", "Mute all", False, None],
                           ["pedal", "vocal volume", True, 90], ["wah", "nothing on this rig", False, None],
                           ["toe", "nothing on this rig", False, None]]
    assert out["later"] == [False] * 7, "a light goes out once nothing more is heard"
    assert out["states"] == ["listening", "not connected", "waiting", "it broke"]
    assert out["waiting"] == "Waiting: this rig needs it, and it is not plugged in"
    assert out["down"] == "not listened to: no rig is running"
    assert "assigning a pedal" in out["locked"] and out["open"] is None


def test_c_and_d_do_their_jobs_on_every_rig_and_a_files_line_on_one_is_not_used(blank):
    """#266: PEDALS says C "Next" and D "Mute all", each `fixed` (every rig),
    never "Taken". A rig file with a line on C (GET /midi's `ignored`): the
    line is not an assignment (no badge, no select says it), and the row
    has `stale`: "Old line", on a line of its own (so it is not read as
    Next not being used), the line in its title as the agent wrote it
    (`said`), and Drop: `none` on C."""
    line = {"control": "c", "bypass": "board/overdrive"}
    stale = {**MIDI, "body": {**MIDI["body"], "assignments": {**MIDI["body"]["assignments"], "controls": [
        line, {"control": "b", "mute": "vocal"}]},
        "ignored": [{"control": "c", "job": "next", "line": line, "said": "{control: c, bypass: board/overdrive}",
                     "warning": "electric_board: C is Next on every rig"}]}}
    out = rigjs(blank, """
      const row = (r) => [r.name, r.does, r.fixed, r.stale ? r.stale.text : null, r.assigned];
      const b = R.pedalBoard(arg[1]);
      const rows = R.pedalSummary(b, {}, 0);
      return {
        plain: R.pedalSummary(R.pedalBoard(arg[0]), {}, 0).map(row),
        stale: rows.map(row),
        titles: rows.map((r) => r.title),
        staleTitle: rows[2].stale.title, drop: rows[2].stale.drop,
        dropOthers: rows.filter((r) => r.stale).map((r) => r.control),
        keys: Object.keys(rows[2]).filter((k) => ['lost', 'warning', 'taken', 'default'].includes(k)),
        on: R.pedalOn(b, 'bypass', 'board/overdrive'), use: R.pedalUse(b, 'c'),
        option: R.pedalOptions(b, 'mute', 'board').map((o) => o.label),
        words: ['next', 'mute-all', 'previous-rig'].map(R.jobWord),
        titles_offered: R.pedalOptions(R.pedalBoard(arg[0]), 'mute', 'board').map((o) => o.title || null),
      };""", [MIDI, stale])
    # Two words in the option, the rest in its title (the UI's text rule).
    assert out["titles_offered"][:3] == [None, None, None]
    assert out["titles_offered"][3] == (
        "C is Next on every rig: its job is box.yaml's, and a job always wins over a rig's pedal map. "
        "Give it another job, or none, in box.yaml to assign it here.")
    assert out["titles_offered"][4].startswith("D is Mute all on every rig")
    assert out["plain"][2:4] == [["C", "Next", True, None, False], ["D", "Mute all", True, None, False]]
    assert out["plain"][1] == ["B", "nothing on this rig", False, None, False]
    assert out["stale"][2] == ["C", "Next", True, "Old line", False]
    assert out["stale"][1] == ["B", "vocal on/off", False, None, True], "B's line is used as ever"
    assert out["staleTitle"] == ("Not used: electric_board's file says {control: c, bypass: board/overdrive}, and C is "
                                   "Next on every rig. Drop takes the line out of the file (Undo puts it back).")
    assert out["drop"] == {"call": {"path": "/rig/midi/assign", "json": {"control": "c", "none": True}},
                           "what": "C's old line", "label": "Drop",
                           "title": "Drop {control: c, bypass: board/overdrive} from electric_board's file"}
    assert out["dropOthers"] == ["c"]
    assert out["keys"] == [], "no Taken, no struck-through job (#266)"
    assert "On every rig: its job is box.yaml's" in out["titles"][2]
    assert out["on"] is None and out["use"] is None, "the line is not an assignment"
    assert out["option"][3:] == ["C · Next", "D · Mute all", "toe"]
    assert out["words"] == ["Next", "Mute all", "Previous"]


def test_what_an_assignment_said(blank):
    out = rigjs(blank, """
      const ok = (body) => ({ok: true, status: 200, body: {ok: true, file: 'config/rigs/r.yaml', rig: 'r', ...body}});
      return {
        live: R.pedalOutcome('C: vocal on/off', ok({how: 'live', change: {control: 'c', moved: {said: 'bypass board/drive'},
          replaced: [{control: 'd', mute: 'vocal'}], controller_set: true, controller: 'fbv'}})),
        restart: R.pedalOutcome('pedal: vocal volume', ok({how: 'restart', why: [{code: 'midi', detail: 'the cc_mappings differ'}],
          change: {control: 'pedal', replaced: []}})),
        no: R.pedalOutcome('pedal: board/overdrive on/off', {ok: false, status: 409, code: 'rig_problem', reason: 'not a bypass', body: {}}),
      };""")
    assert out["live"]["text"] == ("Wrote config/rigs/r.yaml in place, keeping its comments. C came off bypass board/drive. "
                                   "D came off it. The rig's map is now written for fbv. It plays now.")
    assert out["live"]["offer"] is None
    assert "It plays when r restarts (the cc_mappings differ)" in out["restart"]["text"]
    assert out["restart"]["offer"] == {"op": "restart", "name": "r", "label": "Restart r to play it"}
    assert out["no"] == {"ok": False, "title": "Not assigned: pedal: board/overdrive on/off", "reason": "not a bypass",
                         "code": "rig_problem", "controllers": None}


# --------------------------------------------------------------------------- #
# The rack, against the agent
# --------------------------------------------------------------------------- #

def test_a_switch_is_assigned_to_an_effects_on_off_from_its_row_and_plays_now(browser, pedals_served):
    s = pedals_served
    page = rack(browser, s)
    p = page.page
    expect(summary(p, "a")).to_have_text("nothing on this rig")
    unlock(p)
    panel = open_panel(p, "overdrive")
    onoff = panel.get_by_label("overdrive on/off")
    expect(onoff.locator("option")).to_have_text(
        ["none", "A", "B", "C · Next", "D · Mute all", "toe"])
    onoff.select_option("a")
    expect(summary(p, "a")).to_have_text("board/overdrive on/off")
    expect(badge(p, "overdrive")).to_have_text("A")
    result = p.locator(".activity .pedal-result")
    expect(result).to_contain_text("Assigned A: board/overdrive on/off")
    expect(result).to_have_attribute("title", re.compile(re.escape("It plays now.")))
    assert midi_of(s) == {"controller": "fbv", "controls": [{"control": "a", "bypass": "board/overdrive"}]}
    s.pedals.press("a")
    until(lambda: s.rig.bypassed["overdrive"] is True)
    page.close()


def test_a_control_in_use_says_where_it_is_and_moves_at_once_saying_where_it_came_off(browser, pedals_served):
    """#209: no "Move A?" confirm: the one Undo takes a move back
    (test_ui_undo.py). The option still names where the control is now, and
    the result where it came off."""
    s = pedals_served
    page = rack(browser, s)
    p = page.page
    unlock(p)
    open_panel(p, "overdrive").get_by_label("overdrive on/off").select_option("a")
    expect(summary(p, "a")).to_have_text("board/overdrive on/off")
    panel = open_panel(p, "vocal")
    mute = panel.get_by_label("vocal on/off")
    expect(mute.locator("option")).to_have_text(
        ["none", "A (now board/overdrive on/off)", "B", "C · Next", "D · Mute all", "toe"])
    mute.select_option("a")
    expect(summary(p, "a")).to_have_text("vocal on/off")
    expect(p.locator(".pedal-panel .confirm")).to_have_count(0)
    expect(p.locator(".activity .pedal-result")).to_have_attribute(
        "title", re.compile(re.escape("A came off bypass board/overdrive.")))
    expect(badge(p, "overdrive")).to_have_text("")
    expect(badge(p, "vocal")).to_have_text("A")
    assert midi_of(s)["controls"] == [{"control": "a", "mute": "vocal"}]
    page.close()


def test_none_takes_a_control_off_and_the_map_goes_with_the_last(browser, pedals_served):
    s = pedals_served
    page = rack(browser, s)
    p = page.page
    unlock(p)
    open_panel(p, "overdrive").get_by_label("overdrive on/off").select_option("a")
    expect(summary(p, "a")).to_have_text("board/overdrive on/off")
    open_panel(p, "overdrive").get_by_label("overdrive on/off").select_option("")
    expect(summary(p, "a")).to_have_text("nothing on this rig")
    assert midi_of(s) is None
    page.close()


def test_locked_the_panel_shows_the_assignment_and_assigns_nothing(browser, pedals_served):
    s = pedals_served
    page = rack(browser, s)
    p = page.page
    expect(p.locator("button.lock")).to_have_text("Locked")
    panel = open_panel(p, "overdrive")
    onoff = panel.get_by_label("overdrive on/off")
    expect(onoff).to_be_disabled()
    expect(panel.locator(".lock-says")).to_have_text("Locked")
    expect(panel.locator(".lock-says")).to_have_attribute("title", re.compile("^Locked: assigning a pedal"))
    assert midi_of(s) is None
    unlock(p)
    expect(onoff).to_be_enabled()
    page.close()


def test_a_pedal_on_a_parameter_from_the_effects_row_offers_the_restart(browser, pedals_served):
    """A sweep is Sushi's own mapping, loaded with the config: written, and
    the restart offered, which brings it in."""
    s = pedals_served
    page = rack(browser, s)
    p = page.page
    unlock(p)
    panel = open_panel(p, "overdrive")
    sweep = panel.get_by_label("overdrive pedal sweeps")
    # The profile's controls, in its order: not the plugin's own BYPASS, which it hides.
    expect(sweep.locator("option")).to_have_text(["none", "Drive", "Tone", "Level"])
    sweep.select_option("Drive")
    result = p.locator(".activity .pedal-result")
    expect(result).to_contain_text("Assigned pedal: board/overdrive/Drive")
    expect(result).to_have_attribute("title", re.compile(re.escape("It plays when electric_board restarts")))
    assert midi_of(s)["controls"] == [{"control": "pedal", "parameter": "board/overdrive/Drive"}]
    expect(summary(p, "pedal")).to_have_text("board/overdrive/Drive")
    result.get_by_role("button", name="Restart").click()
    p.locator(".activity").get_by_role("group", name="Restart?").get_by_role("button", name="Yes").click()
    until(lambda: ["restart"] in s.lifecycle.calls)
    page.close()


def test_a_pedal_on_a_channels_volume_from_its_strip(browser, pedals_served):
    s = pedals_served
    page = rack(browser, s)
    p = page.page
    unlock(p)
    panel = open_panel(p, "vocal")
    volume = panel.get_by_label("vocal volume")
    expect(volume.locator("option")).to_have_text(["none", "pedal", "wah"])
    volume.select_option("pedal")
    expect(summary(p, "pedal")).to_have_text("vocal volume")
    assert midi_of(s)["controls"] == [{"control": "pedal", "volume": "vocal"}]
    # The file says the pedal drives it: the strip's volume says so too.
    expect(p.locator('.strip[data-channel="vocal"] .volume .driven')).to_have_text("driven by pedal")
    page.close()


def test_the_compilers_refusal_is_said_in_the_panel_and_nothing_is_written(browser, pedals_served):
    """The page offers what `takes` allows; what it cannot know is the
    compiler's to refuse, in its words. Here a plugin added live and not
    saved (an echo, put on the fake rig as an add from the library leaves
    it): the rig file's chain has no echo, so A cannot be bound to it."""
    s = pedals_served
    with s.rig.lock:
        s.rig.chains["board"].insert(3, "echo")
        s.rig.info["echo"] = dict(s.rig.info["delay"])
        s.rig.bypassed["echo"] = False
        s.rig.classes["echo"] = dict(s.rig.classes["delay"])
    path = s.save.root / "config" / "rigs" / "electric_board.yaml"
    before = path.read_text()
    page = rack(browser, s)
    p = page.page
    unlock(p)
    panel = open_panel(p, "echo")
    panel.get_by_label("echo on/off").select_option("a")
    refused = p.locator(".activity .pedal-refused")
    expect(refused).to_have_attribute("role", "alert")
    expect(refused.locator("strong")).to_have_text("Not assigned")
    expect(refused).to_have_attribute("title", re.compile(
        "^Not assigned: .*" + re.escape("bypass names 'echo', which is not in board's chain")))
    assert path.read_text() == before
    expect(summary(p, "a")).to_have_text("nothing on this rig")
    page.close()


def test_the_heard_light_and_the_pedals_value(browser, pedals_served):
    """B is on nothing: its light still comes on when it is pressed, and the
    pedal's row shows its last value. A check that the board sends, not a
    learn: nothing is assigned by it."""
    s = pedals_served
    page = rack(browser, s)
    p = page.page
    d = p.locator('section.pedals .pedal-row[data-control="b"]')
    expect(d).not_to_have_class("pedal-row lit")
    s.pedals.press("b")
    expect(d).to_have_class("pedal-row lit heard-once")
    s.pedals.sweep(90)
    expect(p.locator('section.pedals .pedal-row[data-control="pedal"] .value')).to_have_text("90")
    expect(d).to_have_class("pedal-row heard-once", timeout=6000)  # and out again
    assert midi_of(s) is None
    page.close()


def test_the_device_state_is_said_plainly(browser, pedals_served):
    s = pedals_served
    page = rack(browser, s)
    p = page.page
    device = p.locator("section.pedals .pedal-device")
    expect(device).to_have_text("fbv · listening")
    s.pedals.plugged = False
    expect(device).to_have_text("fbv · not connected")
    unlock(p)
    open_panel(p, "overdrive").get_by_label("overdrive on/off").select_option("a")
    expect(device).to_have_text("fbv · waiting")
    expect(device).to_have_attribute("title", "Waiting: this rig needs it, and it is not plugged in")
    s.pedals.plugged = True
    expect(device).to_have_text("fbv · listening")
    page.close()


def test_a_rig_with_no_device_shows_nothing_new(browser, served):
    page = Page(browser, served.url + "/#rack")
    p = page.page
    p.wait_for_selector(".unit")
    expect(p.locator("section.pedals")).to_be_hidden()
    expect(p.locator(".pedal-badge")).to_have_count(0)
    page.close()


@pytest.mark.parametrize("font", ["", "* { font-family: 'DejaVu Sans', 'Liberation Sans', sans-serif !important; letter-spacing: .08em; }"],
                         ids=["page fonts", "a wider fallback font"])
def test_at_phone_width_the_badges_and_panels_fit(browser, pedals_served, font):
    s = pedals_served
    page = rack(browser, s, **PHONE)
    p = page.page
    if font:
        p.add_style_tag(content=font)
    unlock(p)
    open_panel(p, "overdrive").get_by_label("overdrive on/off").select_option("a")
    expect(summary(p, "a")).to_have_text("board/overdrive on/off")
    open_panel(p, "overdrive")
    open_panel(p, "vocal")
    for b in p.locator(".pedal-badge").all():
        box = b.bounding_box()
        assert box["height"] >= 44 and box["width"] >= 44, box
    wide = p.evaluate("() => [...document.querySelectorAll('#app *')].filter((e) => e.getBoundingClientRect().right > innerWidth + 0.5).map((e) => e.className)")
    assert wide == [], wide
    assert p.evaluate("() => document.documentElement.scrollWidth <= innerWidth")
    page.close()


def test_the_badge_names_its_panel_and_has_the_focus_back_after_an_assignment(browser, pedals_served):
    s = pedals_served
    page = rack(browser, s)
    p = page.page
    unlock(p)
    button = badge(p, "overdrive")
    button.click()
    panel = p.get_by_role("group", name="Pedal for overdrive")
    expect(panel).to_be_visible()
    controls = button.get_attribute("aria-controls")
    assert controls and p.locator(f"#{controls}").locator(".pedal-panel").count() == 1
    onoff = panel.get_by_label("overdrive on/off")
    onoff.focus()
    onoff.select_option("a")
    expect(summary(p, "a")).to_have_text("board/overdrive on/off")
    expect(panel).to_have_count(0)
    expect(badge(p, "overdrive")).to_be_focused()
    page.close()


def test_a_light_is_said_in_words_too(browser, pedals_served):
    s = pedals_served
    page = rack(browser, s)
    p = page.page
    said = p.locator('section.pedals .pedal-row[data-control="b"] .heard-said')
    expect(said).to_have_text("not heard yet")
    s.pedals.press("b")
    expect(said).to_have_text("heard just now")
    expect(said).to_have_text("heard before", timeout=6000)
    page.close()


def test_the_panel_says_the_locks_own_words(browser, pedals_served):
    s = pedals_served
    page = rack(browser, s)
    p = page.page
    words = rigjs(p, "return R.lockRefusal(true, 'pedal');")
    assert "assigning a pedal" in words
    panel = open_panel(p, "overdrive")
    expect(panel.locator(".lock-says")).to_have_text("Locked")
    expect(panel.locator(".lock-says")).to_have_attribute("title", words)
    page.close()


def test_a_save_as_whose_file_waits_for_a_restart_says_so_and_offers_it(browser, monkeypatch):
    """The pedal assigned to a volume (for the restart), then Save as: the
    page says the rig plays as it was loaded until it restarts, and offers
    the restart, behind a confirm, as an edit of the file does."""
    from pathlib import Path

    import ui_fake
    from sushi_rig import agent_client
    from sushi_rig.rig import compile_named_rig

    def compile_(self, name, root, machine):
        self.compiled.append(name)
        return compile_named_rig(name, Path(root), Path(machine) if machine else None)

    monkeypatch.setattr(ui_fake.UiSave, "compile", compile_)
    with Served(save=True, pedals=True) as s:
        page = rack(browser, s)
        p = page.page
        status, answer = agent_client.ask(s.url, "POST", "/rig/midi/assign", {"control": "pedal", "volume": "board"})
        assert status == 200 and answer["how"] == "restart", answer
        p.get_by_role("button", name="Save as…").click()
        p.get_by_label("Name", exact=True).fill("foo")
        p.get_by_role("button", name="Save as foo").click()
        result = p.locator(".activity .save-result.ok")
        expect(result).to_contain_text("Saved as foo")
        expect(result).to_have_attribute("title", re.compile(re.escape("It plays as it was loaded until it restarts (")))
        result.get_by_role("button", name="Restart").click()
        p.locator(".activity").get_by_role("group", name="Restart?").get_by_role("button", name="Yes").click()
        until(lambda: ["restart"] in s.lifecycle.calls)
        page.close()


# --------------------------------------------------------------------------- #
# #210: the link on the PEDALS line, and the restart that plays the file's map
# --------------------------------------------------------------------------- #

def test_the_link_and_the_maps_restart_as_rig_js_says_them(blank):
    out = rigjs(blank, """
      const feed = (extra) => ({ok: true, body: {agent: {midi: {state: 'listening',
        feeds: [{controller: 'fbv', state: 'listening', required: true, ...extra}]}}}});
      const board = (behind) => R.pedalBoard({ok: true, body: {...arg.body, behind}});
      return {
        linked: R.pedalDeviceState(feed({linked_to_sushi: true, link: 'linked by the agent'}), 'fbv'),
        not: R.pedalDeviceState(feed({linked_to_sushi: false, link: 'not linked: no Sushi'}), 'fbv'),
        unneeded: R.pedalDeviceState(feed({linked_to_sushi: false, link_wanted: false, link: 'not linked to Sushi: steps only'}), 'fbv'),
        ranges: R.pedalBehind(board({midi: true, agent: true, ranges: true, unconfirmed: null, restart: true})),
        curve: R.pedalBehind(board({midi: true, agent: true, ranges: false, curve: true, unconfirmed: null, restart: true})),
        older: R.pedalDeviceState(feed({}), 'fbv').text,
        behind: R.pedalBehind(board({midi: true, agent: true, restart: true})),
        level: R.pedalBehind(board({midi: false, agent: false, restart: false})),
        unknown: R.pedalBehind(board(null)),
      };""", MIDI)
    assert out["linked"] == {"state": "listening", "text": "listening"}
    assert out["not"] == {"state": "listening", "text": "listening, not linked", "link": "not linked: no Sushi"}
    assert out["older"] == "listening", "an agent from before the link says nothing of it"
    assert out["unneeded"] == {"state": "listening", "text": "listening"}, "a board Sushi maps nothing of needs no link"
    # A few words and a one-word offer (#209), the rest in the title.
    assert out["ranges"]["text"] == "Ranges changed"
    assert out["ranges"]["title"] == "Pedal ranges changed: they apply when electric_board restarts."
    assert out["ranges"]["offer"] == {"op": "restart", "name": "electric_board", "label": "Restart"}
    # #267: a blend compiled before the agent served it plays Sushi's old line.
    assert out["curve"]["text"] == "New blend curve"
    assert out["curve"]["title"] == ("The blend plays its old straight-line fade until electric_board restarts, "
                                     "which brings the equal-power crossfade.")
    assert out["curve"]["offer"] == {"op": "restart", "name": "electric_board", "label": "Restart"}
    assert out["behind"]["offer"] == {"op": "restart", "name": "electric_board", "label": "Restart"}
    assert out["behind"]["text"] == "Not playing yet"
    assert out["behind"]["title"] == ("This file's pedal mappings are not playing yet: Sushi loads them when "
                                      "electric_board restarts.")
    assert out["level"] is None and out["unknown"] is None


def test_the_pedals_line_says_not_linked_while_sushis_input_is_not_there(browser):
    """A rig whose map has Sushi sweep the delay's mix: the board is to be
    linked, and the line says when it is not."""
    from ui_fake import RIG_FILE

    mapped = RIG_FILE + "midi:\n  controller: fbv\n  controls:\n  - {control: pedal, parameter: board/delay/FX Mix}\n"
    with Served(save=True, pedals=True, rig_file=mapped) as s:
        _not_linked_line(browser, s)


def _not_linked_line(browser, s):
    page = rack(browser, s)
    p = page.page
    device = p.locator("section.pedals .pedal-device")
    expect(device).to_have_text("fbv · listening")
    s.pedals.sushi = False
    expect(device).to_have_text("fbv · listening, not linked")
    expect(device).to_have_attribute("title", "not linked: no ALSA MIDI input called 'Sushi' is listed")
    s.pedals.sushi = True
    expect(device).to_have_text("fbv · listening")
    page.close()


def test_a_sweep_refused_for_unsaved_work_is_saved_then_assigned_and_the_restart_offered(browser, pedals_served):
    """The owner's run (#210): the pedal assigned to a volume while knobs were
    turned and not saved. The agent refuses it (the restart that plays it
    would drop them); the panel offers Save & assign, and once both are
    done the restart that plays it is offered, and has the focus."""
    s = pedals_served
    page = rack(browser, s)
    p = page.page
    unlock(p)
    from sushi_rig import agent_client

    assert agent_client.ask(s.url, "POST", "/live/parameter",
                            {"processor": "overdrive", "parameter": "Drive", "value": 0.4})[0] == 200
    panel = open_panel(p, "vocal")
    panel.get_by_label("vocal volume").select_option("pedal")
    refused = p.locator(".activity .pedal-refused")
    expect(refused.locator("strong")).to_have_text("Not assigned")
    expect(refused.locator(".what")).to_have_text("vocal")
    expect(refused).to_have_attribute("title", re.compile(re.escape("save first"), re.IGNORECASE))
    assert midi_of(s) is None, "nothing written yet"
    p.locator(".activity").get_by_role("button", name="Save & assign").click()
    offer = p.locator(".activity .pedal-result").get_by_role("button", name="Restart", exact=True)
    expect(offer).to_be_visible()
    expect(offer).to_be_focused()
    assert midi_of(s)["controls"] == [{"control": "pedal", "volume": "vocal"}]
    offer.click()
    p.locator(".activity").get_by_role("group", name="Restart?").get_by_role("button", name="Yes").click()
    until(lambda: ["restart"] in s.lifecycle.calls)
    page.close()


def test_save_then_assign_waits_for_its_own_save_and_is_off_while_one_runs(browser, pedals_served):
    """#210's review: with a save already under way, Save & assign used
    the last save's answer and assigned without saving. Now the button is
    off while any save runs, and an assignment follows only the save it
    made itself, once that save has answered ok."""
    s = pedals_served
    page = rack(browser, s)
    p = page.page
    unlock(p)
    from sushi_rig import agent_client

    assert agent_client.ask(s.url, "POST", "/live/parameter",
                            {"processor": "overdrive", "parameter": "Drive", "value": 0.4})[0] == 200
    panel = open_panel(p, "vocal")
    panel.get_by_label("vocal volume").select_option("pedal")
    then = p.locator(".activity").get_by_role("button", name="Save & assign")
    expect(then).to_be_enabled()
    held = []
    p.route("**/rig/save", lambda route: held.append(route))
    p.get_by_role("button", name="Save to electric_board").click()
    until(lambda: len(held) == 1)
    expect(then).to_be_disabled()
    held[0].continue_()
    p.unroute("**/rig/save")
    expect(p.locator(".activity .save-result.ok")).to_be_visible()
    expect(then).to_be_enabled()
    assert midi_of(s) is None, "a save the button did not make assigns nothing"
    then.click()
    offer = p.locator(".activity .pedal-result").get_by_role("button", name="Restart", exact=True)
    expect(offer).to_be_visible()
    assert midi_of(s)["controls"] == [{"control": "pedal", "volume": "vocal"}]
    page.close()


def test_save_then_assign_assigns_nothing_when_its_save_is_refused(browser, pedals_served):
    s = pedals_served
    page = rack(browser, s)
    p = page.page
    unlock(p)
    from sushi_rig import agent_client

    assert agent_client.ask(s.url, "POST", "/live/parameter",
                            {"processor": "overdrive", "parameter": "Drive", "value": 0.4})[0] == 200
    panel = open_panel(p, "vocal")
    panel.get_by_label("vocal volume").select_option("pedal")
    p.route("**/rig/save", lambda route: route.fulfill(
        status=409, content_type="application/json",
        body='{"ok": false, "code": "not_saved", "reason": "the fake refuses this save"}'))
    p.locator(".activity").get_by_role("button", name="Save & assign").click()
    refused = p.locator(".activity .save-result:not(.rigfile-result)")
    expect(refused).to_contain_text("the fake refuses this save")
    expect(refused).to_have_attribute("title", "the fake refuses this save")
    assert midi_of(s) is None, "nothing assigned after a save that did not happen"
    expect(p.locator(".activity .pedal-result .offer")).to_have_count(0)
    page.close()


def test_a_file_whose_map_waits_for_a_restart_offers_it_in_pedals(browser, pedals_served):
    """However the map got into the file (by hand here), GET /midi says the
    running rig's mappings are behind it, and Pedals offers the restart."""
    s = pedals_served
    path = s.save.root / "config" / "rigs" / "electric_board.yaml"
    path.write_text(path.read_text() + "midi:\n  controller: fbv\n  controls:\n  - {control: pedal, volume: vocal}\n")
    page = rack(browser, s)
    p = page.page
    behind = p.locator(".activity .pedal-behind")
    expect(behind.locator(".said")).to_have_text("Not playing yet")
    expect(behind).to_have_attribute("title", re.compile(re.escape(
        "not playing yet: Sushi loads them when electric_board restarts")))
    unlock(p)
    behind.get_by_role("button", name="Restart", exact=True).click()
    p.locator(".activity").get_by_role("group", name="Restart?").get_by_role("button", name="Yes").click()
    until(lambda: ["restart"] in s.lifecycle.calls)
    expect(behind).to_have_count(0)
    page.close()


# --------------------------------------------------------------------------- #
# The wah and the toe switch, the board as it is set up (#204, #205)
# --------------------------------------------------------------------------- #

def test_the_wah_sweeps_an_effects_parameter_from_its_row_and_offers_the_restart(browser, pedals_served):
    """The wah, the pedal in the toe's other mode (CC 11), sweeps a
    parameter as the pedal does, from its own select in the effect's panel."""
    s = pedals_served
    page = rack(browser, s)
    p = page.page
    unlock(p)
    panel = open_panel(p, "overdrive")
    expect(panel.get_by_label("overdrive pedal sweeps")).to_be_visible()
    sweep = panel.get_by_label("overdrive wah sweeps")
    expect(sweep.locator("option")).to_have_text(["none", "Drive", "Tone", "Level"])
    sweep.select_option("Tone")
    result = p.locator(".activity .pedal-result")
    expect(result).to_contain_text("Assigned wah: board/overdrive/Tone")
    expect(result).to_have_attribute("title", re.compile(re.escape("It plays when electric_board restarts")))
    assert midi_of(s)["controls"] == [{"control": "wah", "parameter": "board/overdrive/Tone"}]
    expect(summary(p, "wah")).to_have_text("board/overdrive/Tone")
    expect(summary(p, "pedal")).to_have_text("nothing on this rig")
    page.close()


def test_the_toe_on_an_effects_on_off_plays_now_and_each_press_of_it_flips_the_effect(browser, pedals_served):
    """The toe switch, latching, is offered beside A to D for an effect's
    on/off; assigned, it plays now: its first press sends 127, the effect
    on as it is, its second 0, the effect off, and its third 127 again."""
    s = pedals_served
    page = rack(browser, s)
    p = page.page
    unlock(p)
    panel = open_panel(p, "overdrive")
    onoff = panel.get_by_label("overdrive on/off")
    expect(onoff.locator("option")).to_have_text(["none", "A", "B", "C · Next", "D · Mute all", "toe"])
    onoff.select_option("toe")
    expect(summary(p, "toe")).to_have_text("board/overdrive on/off")
    expect(p.locator(".activity .pedal-result")).to_contain_text("Assigned toe: board/overdrive on/off")
    assert midi_of(s) == {"controller": "fbv", "controls": [{"control": "toe", "bypass": "board/overdrive"}]}
    toe = p.locator('section.pedals .pedal-row[data-control="toe"]')
    s.pedals.press("toe")
    expect(toe).to_have_class(re.compile(r"\bheard-once\b"))
    assert s.rig.bypassed["overdrive"] is False
    s.pedals.press("toe")
    until(lambda: s.rig.bypassed["overdrive"] is True)
    s.pedals.press("toe")
    until(lambda: s.rig.bypassed["overdrive"] is False)
    page.close()


def test_after_the_toe_the_pedals_sweep_is_heard_on_the_wahs_row(browser, pedals_served):
    """The rack's Pedals rows say what the board sent: in Vol the pedal's
    row has the sweep's value; after a press of the toe, the wah's does,
    and the pedal's keeps its last."""
    s = pedals_served
    page = rack(browser, s)
    p = page.page
    value = lambda control: p.locator(f'section.pedals .pedal-row[data-control="{control}"] .value')  # noqa: E731
    s.pedals.sweep(40)
    expect(value("pedal")).to_have_text("40")
    s.pedals.press("toe")
    s.pedals.sweep(90)
    expect(value("wah")).to_have_text("90")
    expect(value("pedal")).to_have_text("40")
    assert midi_of(s) is None, "heard, not assigned"
    page.close()
