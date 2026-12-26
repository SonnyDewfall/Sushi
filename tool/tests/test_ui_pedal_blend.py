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


