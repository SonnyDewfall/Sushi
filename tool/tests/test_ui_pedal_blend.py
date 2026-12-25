"""A pedal blend between two channels, from a channel strip's pedal panel
(#222's first slice): the Blend row's choices and calls, decided in rig.js
(`pedalBlend`, `blendRow`, `blendChoice`, `blendSwap`, `volumeDriver`,
`blendOffered`, `pedalRefusedWords`), then the rack in Chromium against the
real agent over `ui_fake` (`Served(save=True, pedals=True)`), whose POST
/rig/midi/assign writes the fake checkout's rig file through the real
compiler.

What stands in for what: as test_ui_midi_assign.py. The fake rig has two
playing channels, board and vocal, and the FBV, the board's own entry
(#205), its two expression controls, the pedal and the wah. A rig of three or more playing channels (the
"choose" in With, a draft kept until both are picked) is shown here only in
rig.js, not in Chromium. Nothing here is a board, a real Sushi or a phone.
"""

from __future__ import annotations

import re

import pytest

pytest.importorskip("aiohttp")

from test_ui import Page, blank, browser, expect, rigjs, served, until  # noqa: E402,F401
from test_ui_midi_assign import FBV, badge, midi_of, open_panel, rack, summary, unlock  # noqa: E402
from test_ui_undo import press_undo  # noqa: E402
from ui_fake import Served  # noqa: E402

def board_of(controls, extra=(), one_pedal=False):
    """GET /midi's answer with these assignments, the FBV's controls and
    `extra`. `one_pedal`: the board without its wah, a board of one
    expression pedal, as the FBV was before FBV Control gave the toe's Wah
    its own CC. An extra the board already has is a mistake, and raises
    (#414's review: one silently dropped did nothing)."""
    board = [c for c in FBV["controls"] if not (one_pedal and c["name"] == "wah")]
    clash = {c["name"] for c in board} & {c["name"] for c in extra}
    if clash:
        raise ValueError(f"the board has {sorted(clash)} already")
    return {"ok": True, "status": 200, "body": {"ok": True, "controllers": [{**FBV, "controls": board + list(extra)}],
            "rig": "electric_board", "assignments": {"controller": "fbv", "port": 0, "programs": None, "controls": controls},
            "ignored": []}}


BLENDED = board_of([{"control": "pedal", "blend": ["board", "vocal"]}])
PLAYING = ["board", "vocal"]


# --------------------------------------------------------------------------- #
# The decisions, pure (rig.js)
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("one_pedal", [False, True], ids=["the-board", "one-pedal"])
def test_a_blend_is_seen_from_either_side_and_the_row_says_heel_and_toe(blank, one_pedal):
    out = rigjs(blank, """
      const b = R.pedalBoard(arg[0]);
      const row = (ch) => { const r = R.blendRow(b, ch, arg[1]); return {other: r.other, control: r.control, title: r.title,
        swap: r.swap, with: r.withOptions.map((o) => o.value), controls: r.controlOptions.map((o) => [o.value, o.label])}; };
      return {heel: R.pedalBlend(b, 'board'), toe: R.pedalBlend(b, 'vocal'), none: R.pedalBlend(b, 'master'),
        board: row('board'), vocal: row('vocal')};""",
        [board_of([{"control": "pedal", "blend": ["board", "vocal"]}], one_pedal=one_pedal), PLAYING])
    assert out["heel"] == {"control": "pedal", "target": ["board", "vocal"], "heel": "board", "toe": "vocal",
                           "other": "vocal", "heelHere": True}
    assert out["toe"]["other"] == "board" and out["toe"]["heelHere"] is False
    assert out["none"] is None
    for side, other in (("board", "vocal"), ("vocal", "board")):
        row = out[side]
        assert row["other"] == other and row["control"] == "pedal"
        assert row["with"] == [other], "no master, no \"choose\" once a blend is on"
        assert row["controls"] == [["", "none"], ["pedal", "pedal"]] + ([] if one_pedal else [["wah", "wah"]])
        assert row["title"] == ("pedal blends board and vocal: board alone at the heel, vocal alone at the toe. "
                                "Swap turns it round.")
        assert row["swap"] == {"label": "Swap", "title": "Swap heel and toe: vocal alone at the heel, board alone at the toe"}


def test_board_of_refuses_a_control_the_board_has_already():
    with pytest.raises(ValueError, match=r"\['wah'\]"):
        board_of([], [{"name": "wah", "sends": {"cc": 11}, "kind": "expression", "takes": ["blend"]}])
    assert [c["name"] for c in board_of([], one_pedal=True)["body"]["controllers"][0]["controls"]] == [
        "a", "b", "c", "d", "pedal", "toe"]


def test_the_row_is_offered_with_two_playing_channels_and_never_on_the_master(blank):
    out = rigjs(blank, """
      const b = R.pedalBoard(arg);
      const switches = R.pedalBoard({...arg, body: {...arg.body, controllers: [{...arg.body.controllers[0],
        controls: arg.body.controllers[0].controls.filter((c) => c.kind === 'switch')}]}});
      return [
        R.blendOffered(b, 'board', ['board', 'vocal']),
        R.blendOffered(b, 'board', ['board']),
        R.blendOffered(b, 'board', ['board', 'master']),
        R.blendOffered(b, 'master', ['board', 'vocal', 'master']),
        R.blendOffered(b, 'lead', ['board', 'vocal']),
        R.blendOffered(switches, 'board', ['board', 'vocal']),
      ];""", board_of([]))
    assert out == [True, False, False, False, False, False]


def test_a_new_blend_is_this_channel_at_the_heel_and_waits_for_both_picks(blank):
    out = rigjs(blank, """
      const b = R.pedalBoard(arg);
      const three = ['board', 'vocal', 'keys', 'master'];
      const r = R.blendRow(b, 'board', three);
      const drafted = R.blendRow(b, 'board', three, {other: 'keys', control: ''});
      const two = R.blendRow(b, 'board', ['board', 'vocal']);
      return {
        with: r.withOptions.map((o) => [o.value, o.label]), other: r.other, title: r.title, swap: r.swap,
        drafted: drafted.other, twoOther: two.other, twoWith: two.withOptions.map((o) => o.value),
        noOther: R.blendChoice(b, 'board', '', 'pedal'),
        noControl: R.blendChoice(b, 'board', 'keys', ''),
        master: R.blendChoice(b, 'board', 'master', 'pedal'),
        self: R.blendChoice(b, 'board', 'board', 'pedal'),
        both: R.blendChoice(b, 'board', 'keys', 'pedal'),
        asked: R.blendChoice(b, 'board', 'keys', 'pedal', 'fbv2').call.json,
        swapNone: R.blendSwap(b, 'board'),
      };""", board_of([]))
    assert out["with"] == [["", "choose"], ["vocal", "vocal"], ["keys", "keys"]], "never the master"
    assert out["other"] == "" and out["drafted"] == "keys"
    assert out["twoOther"] == "vocal" and out["twoWith"] == ["vocal"], "the only other channel is picked already"
    assert out["title"] == ("Blend board with another channel on one expression control: board alone at the heel, "
                            "the other alone at the toe.")
    assert out["swap"] is None
    assert out["noOther"] is None and out["noControl"] is None and out["master"] is None and out["self"] is None
    assert out["both"] == {"call": {"path": "/rig/midi/assign", "json": {"control": "pedal", "blend": ["board", "keys"]}},
                           "confirm": None, "what": "pedal: blend board → keys"}
    assert out["asked"] == {"control": "pedal", "blend": ["board", "keys"], "controller": "fbv2"}
    assert out["swapNone"] is None


def test_a_blend_on_keeps_each_channels_side_and_swap_and_none_are_one_call_each(blank):
    out = rigjs(blank, """
      const b = R.pedalBoard(arg);
      const three = ['board', 'vocal', 'keys'];
      return {
        same: R.blendChoice(b, 'vocal', 'board', 'pedal'),
        toeOther: R.blendChoice(b, 'vocal', 'keys', 'pedal').call.json,
        heelOther: R.blendChoice(b, 'board', 'keys', 'pedal').call.json,
        control: R.blendChoice(b, 'vocal', 'board', 'wah').call.json,
        off: R.blendChoice(b, 'vocal', 'board', ''),
        swapHeel: R.blendSwap(b, 'board'), swapToe: R.blendSwap(b, 'vocal').call.json,
      };""", board_of([{"control": "pedal", "blend": ["board", "vocal"]}]))
    assert out["same"] is None, "nothing changes, nothing is sent"
    assert out["toeOther"] == {"control": "pedal", "blend": ["keys", "vocal"]}, "vocal stays at the toe"
    assert out["heelOther"] == {"control": "pedal", "blend": ["board", "keys"]}, "board stays at the heel"
    assert out["control"] == {"control": "wah", "blend": ["board", "vocal"]}, "the same target: pedal comes off it"
    assert out["off"] == {"call": {"path": "/rig/midi/assign", "json": {"control": "pedal", "none": True}},
                          "confirm": None, "what": "pedal off blend board → vocal"}
    assert out["swapHeel"] == {"call": {"path": "/rig/midi/assign", "json": {"control": "pedal", "blend": ["vocal", "board"]}},
                               "confirm": None, "what": "pedal: blend vocal → board"}
    assert out["swapToe"] == {"control": "pedal", "blend": ["vocal", "board"]}, "the same from either strip"


def test_a_channel_with_a_volume_driver_is_marked_in_the_title_only(blank):
    """One driver per channel is the compiler's to refuse; the row says it
    ahead in the option's title, cheaply, and the label stays the name."""
    out = rigjs(blank, """
      const b = R.pedalBoard(arg);
      const r = R.blendRow(b, 'board', ['board', 'vocal', 'keys']);
      const fromVocal = R.blendRow(b, 'vocal', ['board', 'vocal', 'keys']);
      return {with: r.withOptions.map((o) => [o.value, o.label, o.title]), driver: R.volumeDriver(b, 'vocal'),
        except: R.volumeDriver(b, 'vocal', 'pedal'), vocalTitle: fromVocal.title,
        controls: r.controlOptions.map((o) => o.label)};""",
        board_of([{"control": "pedal", "volume": "vocal"}]))
    vocal = next(o for o in out["with"] if o[0] == "vocal")
    keys = next(o for o in out["with"] if o[0] == "keys")
    assert vocal[1] == "vocal"
    assert vocal[2].startswith("vocal (has Volume): pedal is on vocal volume.")
    assert keys[2] == "Blend board with keys"
    assert out["driver"] == {"control": "pedal", "binding": "volume", "target": "vocal"} and out["except"] is None
    assert "vocal (has Volume): pedal is on vocal volume." in out["vocalTitle"]
    assert out["controls"] == ["none", "pedal (now vocal volume)", "wah"]


def test_a_channel_in_another_blend_is_marked_already_driven_as_the_refusal_says(blank):
    out = rigjs(blank, """
      const b = R.pedalBoard(arg);
      return R.blendRow(b, 'board', ['board', 'vocal', 'keys']).withOptions.map((o) => [o.value, o.title]);""",
        board_of([{"control": "wah", "blend": ["vocal", "keys"]}]))
    titles = dict(out)
    assert titles["vocal"].startswith("vocal (already driven): wah is on blend vocal → keys.")
    assert titles["keys"].startswith("keys (already driven): wah is on blend vocal → keys.")


def test_a_blends_other_channel_not_playing_yet_is_shown_as_the_file_says(blank):
    """A blend on a channel in the file and not reloaded: the row shows it,
    marked "(not playing)" in its title, not a blank select."""
    out = rigjs(blank, """
      const b = R.pedalBoard(arg);
      const r = R.blendRow(b, 'board', ['board', 'vocal']);
      return {other: r.other, with: r.withOptions.map((o) => [o.value, o.label, o.title])};""",
        board_of([{"control": "pedal", "blend": ["board", "keys"]}]))
    assert out["other"] == "keys"
    assert [o[0] for o in out["with"]] == ["vocal", "keys"]
    assert out["with"][1][1] == "keys"
    assert out["with"][1][2] == "keys (not playing): the file blends it, and the rig plays it once reloaded."


def test_a_blend_given_a_new_channel_by_the_same_control_says_what_it_blends_now(blank):
    out = rigjs(blank, """
      const ok = (body) => ({ok: true, status: 200, body: {ok: true, file: 'config/rigs/r.yaml', rig: 'r', ...body}});
      return {
        blend: R.pedalOutcome('pedal: blend board → keys', ok({how: 'restart', why: [], change: {control: 'pedal',
          binding: 'blend', target: ['board', 'keys'], swapped: false, replaced: [],
          moved: {control: 'pedal', from: {blend: ['board', 'vocal']}, said: 'blend board, vocal'}}})).text,
        volume: R.pedalOutcome('pedal: blend board → keys', ok({how: 'restart', why: [], change: {control: 'pedal',
          binding: 'blend', target: ['board', 'keys'], swapped: false, replaced: [],
          moved: {control: 'pedal', from: {volume: 'vocal'}, said: 'volume vocal'}}})).text,
      };""")
    assert "pedal now blends board and keys, not board and vocal." in out["blend"]
    assert "came off" not in out["blend"]
    assert "pedal came off volume vocal." in out["volume"], "a move from anything else is said as before"


def test_pedals_summary_an_answer_and_a_refusal_say_a_blend_plainly(blank):
    out = rigjs(blank, """
      const ok = (body) => ({ok: true, status: 200, body: {ok: true, file: 'config/rigs/r.yaml', rig: 'r', ...body}});
      const row = R.pedalSummary(R.pedalBoard(arg), {}, 0).find((r) => r.control === 'pedal');
      return {
        does: row.does, title: row.title,
        swapped: R.pedalOutcome('pedal: blend vocal → board', ok({how: 'live', change: {control: 'pedal', binding: 'blend',
          target: ['vocal', 'board'], swapped: true, moved: null, replaced: []}})).text,
        words: R.pedalRefusedWords("Not assigned: nothing was written: r.yaml:\\n  midi: pedal and wah both drive vocal's volume, so the two would fight over it"),
        other: R.pedalRefusedWords('Not assigned: not a bypass'),
      };""", BLENDED)
    assert out["does"] == "blend board → vocal"
    assert out["title"] == "pedal: blend board → vocal: board alone at the heel, vocal alone at the toe."
    assert out["swapped"] == ("Wrote config/rigs/r.yaml in place, keeping its comments. Heel and toe swapped: "
                              "vocal alone at the heel, board alone at the toe. It plays now.")
    assert "came off" not in out["swapped"]
    assert out["words"] == "vocal already driven" and out["other"] is None


# --------------------------------------------------------------------------- #
# The rack, against the agent
# --------------------------------------------------------------------------- #

@pytest.fixture
def pedals_served():
    with Served(save=True, pedals=True) as s:
        yield s


def blend_row(panel):
    return panel.get_by_role("group", name=re.compile("^Blend for "))


def driven(p, channel):
    return p.locator(f'.strip[data-channel="{channel}"] .volume .driven')


def test_a_blend_assigned_from_one_strip_shows_on_both(browser, pedals_served):
    s = pedals_served
    page = rack(browser, s)
    p = page.page
    unlock(p)
    panel = open_panel(p, "board")
    row = blend_row(panel)
    expect(row).to_have_attribute("title", re.compile("^Blend board with another channel.*board alone at the heel"))
    expect(panel.get_by_label("board blend with", exact=True)).to_have_value("vocal")
    expect(panel.get_by_label("board blend", exact=True).locator("option")).to_have_text(["none", "pedal", "wah"])
    expect(row.get_by_role("button", name="Swap")).to_have_count(0)
    panel.get_by_label("board blend", exact=True).select_option("pedal")
    result = p.locator(".activity .pedal-result")
    expect(result).to_contain_text("Assigned pedal: blend board → vocal")
    assert midi_of(s) == {"controller": "fbv", "controls": [{"control": "pedal", "blend": ["board", "vocal"]}]}
    expect(badge(p, "board")).to_have_text("pedal")
    expect(badge(p, "vocal")).to_have_text("pedal")
    expect(summary(p, "pedal")).to_have_text("blend board → vocal")
    expect(driven(p, "board")).to_have_text("driven by pedal")
    expect(driven(p, "vocal")).to_have_text("driven by pedal")
    # From the other side: the row filled in, vocal at the toe.
    panel = open_panel(p, "vocal")
    expect(panel.get_by_label("vocal blend", exact=True)).to_have_value("pedal")
    expect(panel.get_by_label("vocal blend with", exact=True)).to_have_value("board")
    expect(blend_row(panel)).to_have_attribute("title", re.compile(
        re.escape("pedal blends board and vocal: board alone at the heel, vocal alone at the toe.")))
    expect(blend_row(panel).get_by_role("button", name="Swap")).to_be_visible()
    page.close()


def test_swap_turns_the_blend_round_and_none_takes_it_off(browser, pedals_served):
    s = pedals_served
    page = rack(browser, s)
    p = page.page
    unlock(p)
    open_panel(p, "board").get_by_label("board blend", exact=True).select_option("pedal")
    expect(summary(p, "pedal")).to_have_text("blend board → vocal")
    swap = blend_row(open_panel(p, "vocal")).get_by_role("button", name="Swap")
    expect(swap).to_have_attribute("title", "Swap heel and toe: vocal alone at the heel, board alone at the toe")
    swap.click()
    expect(summary(p, "pedal")).to_have_text("blend vocal → board")
    assert midi_of(s)["controls"] == [{"control": "pedal", "blend": ["vocal", "board"]}]
    result = p.locator(".activity .pedal-result")
    expect(result).to_contain_text("Assigned pedal: blend vocal → board")
    expect(result).to_have_attribute("title", re.compile(re.escape("Heel and toe swapped: vocal alone at the heel")))
    expect(badge(p, "board")).to_have_text("pedal")
    expect(badge(p, "vocal")).to_have_text("pedal")
    panel = open_panel(p, "board")
    expect(panel.get_by_label("board blend with", exact=True)).to_have_value("vocal")
    expect(blend_row(panel)).to_have_attribute("title", re.compile(re.escape("vocal alone at the heel, board alone at the toe")))
    panel.get_by_label("board blend", exact=True).select_option("")
    expect(summary(p, "pedal")).to_have_text("nothing on this rig")
    assert midi_of(s) is None
    expect(badge(p, "board")).to_have_text("")
    expect(badge(p, "vocal")).to_have_text("")
    expect(driven(p, "board")).to_have_text("")
    expect(driven(p, "vocal")).to_have_text("")
    page.close()


def test_locked_the_row_shows_the_blend_and_assigns_nothing(browser, pedals_served):
    from sushi_rig import agent_client

    s = pedals_served
    assert agent_client.ask(s.url, "POST", "/rig/midi/assign", {"control": "pedal", "blend": ["board", "vocal"]})[0] == 200
    before = midi_of(s)
    page = rack(browser, s)
    p = page.page
    expect(p.locator("button.lock")).to_have_text("Locked")
    expect(badge(p, "vocal")).to_have_text("pedal")
    panel = open_panel(p, "vocal")
    blend = panel.get_by_label("vocal blend", exact=True)
    expect(blend).to_have_value("pedal")
    expect(blend).to_be_disabled()
    expect(panel.get_by_label("vocal blend with", exact=True)).to_be_disabled()
    swap = blend_row(panel).get_by_role("button", name="Swap")
    expect(swap).to_be_disabled()
    expect(swap).to_have_attribute("title", re.compile("^Locked: assigning a pedal"))
    expect(panel.locator(".lock-says")).to_have_text("Locked")
    assert midi_of(s) == before
    unlock(p)
    expect(swap).to_be_enabled()
    page.close()


def test_a_second_driver_is_refused_by_the_agent_and_said_in_a_few_words(browser, pedals_served):
    """The pedal on vocal's volume, then a blend of board and vocal on wah:
    the compiler refuses two drivers of vocal's volume. The option said it
    ahead in its title; the refusal says it in a few words, the compiler's
    whole sentence on hover, and nothing is written."""
    from sushi_rig import agent_client

    s = pedals_served
    assert agent_client.ask(s.url, "POST", "/rig/midi/assign", {"control": "pedal", "volume": "vocal"})[0] == 200
    before = midi_of(s)
    page = rack(browser, s)
    p = page.page
    unlock(p)
    panel = open_panel(p, "board")
    other = panel.get_by_label("board blend with", exact=True)
    expect(other.locator('option[value="vocal"]')).to_have_attribute("title", re.compile(r"^vocal \(has Volume\)"))
    expect(other.locator('option[value="vocal"]')).to_have_text("vocal")
    panel.get_by_label("board blend", exact=True).select_option("wah")
    refused = p.locator(".activity .pedal-refused")
    expect(refused).to_have_attribute("role", "alert")
    expect(refused.locator("strong")).to_have_text("Not assigned")
    expect(refused.locator(".said")).to_have_text("vocal already driven")
    expect(refused).to_have_attribute("title", re.compile(re.escape("pedal and wah both drive vocal's volume")))
    assert midi_of(s) == before
    expect(summary(p, "wah")).to_have_text("nothing on this rig")
    page.close()


def test_a_blend_with_unsaved_work_plays_at_once_and_asks_for_no_save(browser, pedals_served):
    """#267: a blend is the agent's binding, not Sushi's mapping, so it
    plays at once as a footswitch's assignment does: with knobs turned and
    not saved there is no restart to lose them, so nothing is refused,
    nothing is saved first, and no restart is offered. (A blend was
    refused here, and Save & assign offered, while it was two of Sushi's
    mappings that waited for a restart.)"""
    from sushi_rig import agent_client

    s = pedals_served
    page = rack(browser, s)
    p = page.page
    unlock(p)
    assert agent_client.ask(s.url, "POST", "/live/parameter",
                            {"processor": "overdrive", "parameter": "Drive", "value": 0.4})[0] == 200
    open_panel(p, "vocal").get_by_label("vocal blend", exact=True).select_option("pedal")
    result = p.locator(".activity .pedal-result")
    expect(result).to_contain_text("Assigned pedal: blend vocal → board")
    expect(p.locator(".activity .pedal-refused")).to_have_count(0)
    expect(result.get_by_role("button", name="Restart", exact=True)).to_have_count(0)
    assert midi_of(s)["controls"] == [{"control": "pedal", "blend": ["vocal", "board"]}], "vocal at the heel"
    assert "restart" not in [c[0] for c in s.lifecycle.calls if c]
    assert s.save.config["_midi_agent"][0]["sends"] == ["vocal_send", "board_send"], "the running rig serves it"
    page.close()


def test_the_one_undo_takes_back_a_swap_then_the_blend(browser, pedals_served):
    s = pedals_served
    page = rack(browser, s)
    p = page.page
    unlock(p)
    open_panel(p, "board").get_by_label("board blend", exact=True).select_option("pedal")
    expect(summary(p, "pedal")).to_have_text("blend board → vocal")
    blend_row(open_panel(p, "board")).get_by_role("button", name="Swap").click()
    expect(summary(p, "pedal")).to_have_text("blend vocal → board")
    press_undo(p, "pedal")
    until(lambda: midi_of(s)["controls"] == [{"control": "pedal", "blend": ["board", "vocal"]}])
    expect(summary(p, "pedal")).to_have_text("blend board → vocal")
    press_undo(p, "pedal")
    until(lambda: midi_of(s) is None)
    expect(badge(p, "board")).to_have_text("")
    expect(badge(p, "vocal")).to_have_text("")
    page.close()


def test_at_phone_width_the_blend_row_fits(browser, pedals_served):
    s = pedals_served
    page = rack(browser, s, width=390, height=844)
    p = page.page
    unlock(p)
    open_panel(p, "board").get_by_label("board blend", exact=True).select_option("pedal")
    expect(summary(p, "pedal")).to_have_text("blend board → vocal")
    open_panel(p, "vocal")
    swap = blend_row(p.get_by_role("group", name="Pedal for vocal")).get_by_role("button", name="Swap")
    box = swap.bounding_box()
    assert box["height"] >= 44 and box["width"] >= 44, box
    wide = p.evaluate("() => [...document.querySelectorAll('#app *')].filter((e) => e.getBoundingClientRect().right > innerWidth + 0.5).map((e) => e.className)")
    assert wide == [], wide
    assert p.evaluate("() => document.documentElement.scrollWidth <= innerWidth")
    page.close()


def test_from_the_toe_strip_the_control_is_changed_and_taken_off(browser, pedals_served):
    """vocal is the toe: its row changes the control on the same pair, in
    the same order (the pedal comes off it), and none takes it off."""
    s = pedals_served
    page = rack(browser, s)
    p = page.page
    unlock(p)
    open_panel(p, "board").get_by_label("board blend", exact=True).select_option("pedal")
    expect(summary(p, "pedal")).to_have_text("blend board → vocal")
    panel = open_panel(p, "vocal")
    expect(panel.get_by_label("vocal blend", exact=True).locator("option")).to_have_text(["none", "pedal", "wah"])
    panel.get_by_label("vocal blend", exact=True).select_option("wah")
    expect(summary(p, "wah")).to_have_text("blend board → vocal")
    expect(summary(p, "pedal")).to_have_text("nothing on this rig")
    assert midi_of(s)["controls"] == [{"control": "wah", "blend": ["board", "vocal"]}], "vocal still at the toe"
    expect(p.locator(".activity .pedal-result")).to_have_attribute("title", re.compile(re.escape("pedal came off it.")))
    expect(badge(p, "board")).to_have_text("wah")
    expect(badge(p, "vocal")).to_have_text("wah")
    open_panel(p, "vocal").get_by_label("vocal blend", exact=True).select_option("")
    expect(summary(p, "wah")).to_have_text("nothing on this rig")
    assert midi_of(s) is None
    expect(badge(p, "board")).to_have_text("")
    expect(badge(p, "vocal")).to_have_text("")
    page.close()
