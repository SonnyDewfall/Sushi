"""Assigning pedal controls in the rack (#192): a badge beside an effect's
on/off and by a channel's name, each opening a panel of selects; the Pedals
section under the strips, saying what each control does on this rig, with
its "heard" light and the device's state.

rig.js's decisions imported into a bare page. The rack's tests in Chromium
went with the old screens at the switch (the UI plan's pull request 14):
their ports to the desk are in test_ui_desk_ported.py, and
tests/REPLACED-TESTS.md lists each. The helpers here stay for the tests
that import them.

What stands in for what: Sushi is `ui_fake.UiRig`, the board is bytes put on
a queue, and a restart is `UiLifecycle`'s (the running config compiled again
from the file). Nothing here is the rig machine, a phone or a pedal.
"""

from __future__ import annotations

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
# always wins), as GET /midi says them.
FBV = {"name": "fbv", "type": "pedal", "port": "FBV", "channel": 0, "controls": [
    {"name": "a", "sends": {"cc": 20}, "kind": "switch", "behaviour": "momentary", "range": None, "job": None, "takes": ["bypass", "mute"]},
    {"name": "b", "sends": {"cc": 21}, "kind": "switch", "behaviour": "momentary", "range": None, "job": None, "takes": ["bypass", "mute"]},
    {"name": "c", "sends": {"cc": 22}, "kind": "switch", "behaviour": "momentary", "range": None, "job": "next", "takes": []},
    {"name": "d", "sends": {"cc": 23}, "kind": "switch", "behaviour": "momentary", "range": None, "job": "mute-all", "takes": []},
    {"name": "pedal", "sends": {"cc": 7}, "kind": "expression", "behaviour": None, "range": [0, 127], "job": None,
     "takes": ["volume", "parameter", "blend"]}]}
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
                            ["c", "C · Next", True], ["d", "D · Mute all", True]]
    assert out["mute"] == ["", "a", "b", "c", "d"], "every switch, C and D shown with their jobs, disabled (#266)"
    assert out["volume"] == [["", "none"], ["pedal", "pedal (now vocal volume)"]]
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
                           ["pedal", "vocal volume", True, 90]]
    assert out["later"] == [False] * 5, "a light goes out once nothing more is heard"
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
    assert out["option"][3:] == ["C · Next", "D · Mute all"]
    assert out["words"] == ["Next", "Mute all", "Previous"]


def test_an_assignment_that_may_have_been_made_is_said_not_confirmed(blank):
    """#366's review: an assignment with no answer, a 504 or a 502
    `not_held` may have been written, so it is "Not confirmed", as a
    control's change is; a refusal is "Not assigned", as before."""
    out = rigjs(blank, """
      const a = (status, code) => ({ok: false, status, reason: 'r', body: {}, ...(code ? {code} : {})});
      return [a(0), a(504), a(502, 'not_held'), a(502), a(409, 'rig_problem')]
        .map((x) => R.pedalOutcome('A: board/overdrive on/off', x).title);""")
    assert out == ["Not confirmed: A: board/overdrive on/off"] * 3 + ["Not assigned: A: board/overdrive on/off"] * 2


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
