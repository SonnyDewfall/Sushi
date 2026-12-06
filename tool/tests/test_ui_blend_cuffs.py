"""A blend's cuffs (#222): where each blended channel fades over the
pedal's travel, set on the channel's own volume fader on the rack. The
decisions in rig.js (`blendCuffs`, `cuffMoved`, `cuffKey`, `cuffPercent`,
`cuffCall`, `cuffSaid`, `blendNote`, `blendEven`, `pedalTravel`). The cuffs
on the desk's faders, against the agent, are test_ui_desk_rest.py's and
test_ui_desk_ported.py's.

Nothing here is a board, a real Sushi, a touch screen or a phone.
"""

from __future__ import annotations

import pytest

pytest.importorskip("aiohttp")

from test_ui import blank, browser, rigjs, served  # noqa: E402,F401
from test_ui_pedal_blend import board_of  # noqa: E402

CUFFED = board_of([{"control": "pedal", "blend": ["board", "vocal"],
                    "fades": {"board": [0, 60], "vocal": [30, 100]}}])
EVEN = board_of([{"control": "pedal", "blend": ["board", "vocal"]}])


# --------------------------------------------------------------------------- #
# The decisions, pure (rig.js)
# --------------------------------------------------------------------------- #

def test_each_strip_has_its_own_channels_cuffs_and_a_blend_without_fades_is_even(blank):
    out = rigjs(blank, """
      const cuffed = R.pedalBoard(arg[0]), even = R.pedalBoard(arg[1]);
      const pick = (c) => c && {channel: c.channel, fade: c.fade, fades: c.fades, even: c.even, way: c.way,
        heelHere: c.heelHere, pedal: c.pedal, title: c.title};
      return {board: pick(R.blendCuffs(cuffed, 'board')), vocal: pick(R.blendCuffs(cuffed, 'vocal')),
        even: pick(R.blendCuffs(even, 'vocal')), none: R.blendCuffs(even, 'master'),
        assignment: cuffed.assignments[0], range: cuffed.controls.find((c) => c.name === 'pedal').range};""",
                [CUFFED, EVEN])
    assert out["board"] == {"channel": "board", "fade": [0, 60], "fades": {"board": [0, 60], "vocal": [30, 100]},
                            "even": False, "way": "out", "heelHere": True, "pedal": None,
                            "title": "Driven by pedal, a blend: drag the cuffs to set where board fades out "
                                     "(0% to 60% of the pedal's travel, heel at the left)."}
    assert out["vocal"]["fade"] == [30, 100] and out["vocal"]["way"] == "in" and out["vocal"]["heelHere"] is False
    assert out["even"]["fade"] == [0, 100] and out["even"]["even"] is True
    assert out["none"] is None
    assert out["assignment"]["fades"] == {"board": [0, 60], "vocal": [30, 100]}
    assert out["range"] == [0, 127]


def test_the_pedal_line_is_where_health_last_heard_it_on_its_own_travel(blank):
    out = rigjs(blank, """
      const b = R.pedalBoard(arg);
      return {
        mid: R.blendCuffs(b, 'board', {pedal: {count: 3, value: 127 / 2, until: 0}}).pedal,
        unheard: R.blendCuffs(b, 'board', {}).pedal,
        typed: [R.pedalTravel(20, [20, 127]), R.pedalTravel(8, [20, 127]), R.pedalTravel(127, [20, 127]),
                R.pedalTravel(73.5, [20, 127])],
        none: R.pedalTravel(null, [20, 127]), untyped: R.pedalTravel(127, null),
      };""", EVEN)
    assert out["mid"] == pytest.approx(50.0)
    assert out["unheard"] is None and out["none"] is None
    assert out["typed"] == [0, 0, 100, pytest.approx(50.0)], "below the heel is the heel, as the listener has it"
    assert out["untyped"] == 100


def test_a_cuff_moves_in_whole_percent_and_never_onto_the_other(blank):
    out = rigjs(blank, """
      return {
        moved: [R.cuffMoved([0, 60], 0, 20.4), R.cuffMoved([0, 60], 0, 75), R.cuffMoved([0, 60], 1, -5),
                R.cuffMoved([0, 60], 1, 130), R.cuffMoved([10, 60], 0, -3), R.cuffMoved([0, 60], 1, null)],
        keys: [R.cuffKey([30, 60], 0, 'ArrowRight'), R.cuffKey([30, 60], 0, 'ArrowLeft'), R.cuffKey([30, 60], 1, 'ArrowUp'),
               R.cuffKey([30, 60], 1, 'ArrowDown'), R.cuffKey([30, 60], 1, 'PageUp'), R.cuffKey([30, 60], 0, 'PageDown'),
               R.cuffKey([30, 60], 0, 'Home'), R.cuffKey([30, 60], 0, 'End'), R.cuffKey([30, 60], 1, 'End'),
               R.cuffKey([30, 31], 0, 'ArrowRight'), R.cuffKey([30, 60], 0, 'a')],
        at: [R.cuffPercent(150, {left: 100, width: 200}), R.cuffPercent(50, {left: 100, width: 200}),
             R.cuffPercent(10, {left: 0, width: 0})],
      };""")
    assert out["moved"] == [[20, 60], [59, 60], [0, 1], [0, 100], [0, 60], [0, 60]]
    assert out["keys"] == [[31, 60], [29, 60], [30, 61], [30, 59], [30, 70], [20, 60], [0, 60], [59, 60], [30, 100],
                           [30, 31], None]
    assert out["at"] == [25, -25, None]


def test_a_cuff_set_is_one_call_with_both_channels_fades_and_nothing_when_unchanged(blank):
    out = rigjs(blank, """
      const b = R.pedalBoard(arg[0]), even = R.pedalBoard(arg[1]);
      return {
        toe: R.cuffCall(b, 'vocal', [40, 100]),
        heel: R.cuffCall(b, 'board', [0, 70], 'fbv2').call.json,
        same: R.cuffCall(b, 'board', [0, 60]),
        bad: R.cuffCall(b, 'board', [60, 0]),
        fromEven: R.cuffCall(even, 'board', [0, 50]).call.json,
        none: R.cuffCall(even, 'master', [0, 50]),
        said: [R.cuffSaid(R.blendCuffs(b, 'vocal'), 0), R.cuffSaid(R.blendCuffs(b, 'board'), 1, [0, 55])],
      };""", [CUFFED, EVEN])
    assert out["toe"] == {"call": {"path": "/rig/midi/assign", "json": {
        "control": "pedal", "blend": ["board", "vocal"], "fades": {"board": [0, 60], "vocal": [40, 100]}}},
        "confirm": None, "what": "pedal: vocal fades in 40–100%"}
    assert out["heel"] == {"control": "pedal", "blend": ["board", "vocal"], "controller": "fbv2",
                           "fades": {"board": [0, 70], "vocal": [30, 100]}}
    assert out["same"] is None and out["bad"] is None and out["none"] is None
    assert out["fromEven"]["fades"] == {"board": [0, 50], "vocal": [0, 100]}
    assert out["said"] == [
        {"label": "vocal fade start", "text": "30%",
         "title": "Where vocal's fade in starts: 30% of the pedal's travel. Drag, or the arrow keys."},
        {"label": "board fade end", "text": "55%",
         "title": "Where board's fade out ends: 55% of the pedal's travel. Drag, or the arrow keys."}]


def test_even_says_where_the_lanes_meet_and_is_off_when_they_are_even(blank):
    out = rigjs(blank, """
      const b = R.pedalBoard(arg[0]), even = R.pedalBoard(arg[1]);
      const gap = R.pedalBoard({...arg[0], body: {...arg[0].body, assignments: {...arg[0].body.assignments, controls: [
        {control: 'pedal', blend: ['board', 'vocal'], fades: {board: [0, 40], vocal: [60, 100]}}]}}});
      return {
        notes: [R.blendNote({a: [0, 60], b: [30, 100]}, 'a', 'b'), R.blendNote({a: [0, 40], b: [60, 100]}, 'a', 'b'),
                R.blendNote({a: [0, 50], b: [50, 100]}, 'a', 'b'), R.blendNote({a: [0, 100], b: [0, 100]}, 'a', 'b')],
        cuffed: R.blendEven(b, 'vocal'), even: R.blendEven(even, 'board'), gap: R.blendEven(gap, 'board').title,
        none: R.blendEven(even, 'master'),
      };""", [CUFFED, EVEN])
    assert out["notes"] == ["Both play between 30% and 60%.", "A gap: neither plays between 40% and 60%.",
                            "No overlap: a hands over to b at 50%.", "Both play between 0% and 100%."]
    cuffed = out["cuffed"]
    assert cuffed["label"] == "Even" and cuffed["disabled"] is False
    assert cuffed["choice"] == {"call": {"path": "/rig/midi/assign", "json": {
        "control": "pedal", "blend": ["board", "vocal"], "fades": {"board": [0, 100], "vocal": [0, 100]}}},
        "confirm": None, "what": "pedal: board and vocal fade evenly"}
    assert cuffed["title"].startswith("Both play between 30% and 60%. Even: each fades over the whole travel again.")
    assert out["even"]["disabled"] is True and out["even"]["choice"] is None
    assert out["even"]["title"].startswith("Both play between 0% and 100%. Even already")
    assert out["gap"].startswith("A gap: neither plays between 40% and 60%.")
    assert out["none"] is None


def test_a_press_on_stacked_cuffs_drags_the_one_the_move_goes_towards(blank):
    out = rigjs(blank, """
      return [R.cuffPick([0, 60], 1, 0, 200), R.cuffPick([99, 100], 1, 0, 200), R.cuffPick([99, 100], 1, -3, 200),
              R.cuffPick([99, 100], 0, 4, 200), R.cuffPick([0, 1], 0, 5, 200), R.cuffPick([40, 50], 0, 0, 200),
              R.cuffPick([40, 60], 0, 0, 200), R.CUFF_GRAB_PX];""")
    assert out == [1, None, 0, 1, 1, None, 0, 28]


def test_another_control_taking_a_cuffed_blend_says_its_cuffs_were_dropped(blank):
    out = rigjs(blank, """
      return R.pedalOutcome('wah: blend board → vocal', {ok: true, body: {how: 'live', file: 'f.yaml', rig: 'r',
        change: {control: 'wah', binding: 'blend', target: ['board', 'vocal'],
          replaced: [{control: 'pedal', blend: ['board', 'vocal'], fades: {board: [0, 60], vocal: [30, 100]}}]}}}).text;""")
    assert "pedal came off it, and its cuffs were dropped." in out
