"""A blend's cuffs (#222): where each blended channel fades over the
pedal's travel, set on the channel's own volume fader on the rack. The
decisions in rig.js (`blendCuffs`, `cuffMoved`, `cuffKey`, `cuffPercent`,
`cuffCall`, `cuffSaid`, `blendNote`, `blendEven`, `pedalTravel`), then the
rack in Chromium against the real agent over `ui_fake` (`Served(save=True,
pedals=True)`), whose POST /rig/midi/assign writes the fake checkout's rig
file through the real compiler.

What stands in for what: as test_ui_pedal_blend.py. The fake rig plays two
channels, board and vocal, and the FBV's pedal is `range: [0, 127]`; a
pedal moved is `ui_fake`'s fake port. Nothing here is a board, a real Sushi,
a touch screen or a phone: a drag is Chromium's mouse, which sends the
pointer events a touch would.
"""

from __future__ import annotations

import re

import pytest

pytest.importorskip("aiohttp")

from test_ui import Page, blank, browser, expect, rigjs, served, until  # noqa: E402,F401
from test_ui_midi_assign import FBV, midi_of, open_panel, rack, unlock  # noqa: E402
from test_ui_pedal_blend import blend_row, board_of  # noqa: E402
from test_ui_undo import press_undo  # noqa: E402
from ui_fake import FBV_HEEL, Served  # noqa: E402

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
    assert out["range"] == [20, 127], "the board's own, as GET /midi says it"


def test_the_pedal_line_is_where_health_last_heard_it_on_its_own_travel(blank):
    out = rigjs(blank, """
      const b = R.pedalBoard(arg);
      return {
        mid: R.blendCuffs(b, 'board', {pedal: {count: 3, value: (20 + 127) / 2, until: 0}}).pedal,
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


# --------------------------------------------------------------------------- #
# The rack, against the agent
# --------------------------------------------------------------------------- #

@pytest.fixture
def blended():
    from sushi_rig import agent_client

    with Served(save=True, pedals=True) as s:
        status, body = agent_client.ask(s.url, "POST", "/rig/midi/assign",
                                        {"control": "pedal", "blend": ["board", "vocal"]})
        assert status == 200 and body["how"] == "live", body
        yield s


def fader(p, channel):
    return p.locator(f'.strip[data-channel="{channel}"] .volume')


def cuff(p, channel, which):
    return fader(p, channel).get_by_role("slider", name=f"{channel} fade {which}")


def drag(p, handle, to_pct, channel):
    """The cuff's middle to `to_pct` of the fader's track, by the mouse."""
    box = handle.bounding_box()
    track = fader(p, channel).locator(".vol-track input").bounding_box()
    p.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    p.mouse.down()
    p.mouse.move(track["x"] + track["width"] * to_pct / 100, box["y"] + box["height"] / 2, steps=6)
    p.mouse.up()


def test_a_blended_channels_fader_carries_its_cuffs_and_no_other_does(browser, blended):
    s = blended
    page = rack(browser, s)
    p = page.page
    for channel, way in (("board", "out"), ("vocal", "in")):
        expect(fader(p, channel)).to_have_class(re.compile(r"\bhas-cuffs\b"))
        expect(fader(p, channel)).to_have_attribute("title", re.compile(re.escape(
            f"Driven by pedal, a blend: drag the cuffs to set where {channel} fades {way} (0% to 100%")))
        expect(cuff(p, channel, "start")).to_have_attribute("aria-valuenow", "0")
        expect(cuff(p, channel, "end")).to_have_attribute("aria-valuenow", "100")
        expect(fader(p, channel).locator(".driven")).to_have_text("driven by pedal")
    expect(fader(p, "board").locator(".cuff.heel")).to_have_count(2)
    expect(fader(p, "vocal").locator(".cuff.heel")).to_have_count(0)
    # The percent is said on hover or focus, not as text on the strip.
    expect(cuff(p, "vocal", "start").locator(".cuff-pct")).to_be_hidden()
    cuff(p, "vocal", "start").hover()
    expect(cuff(p, "vocal", "start").locator(".cuff-pct")).to_have_text("0%")
    expect(cuff(p, "vocal", "start").locator(".cuff-pct")).to_be_visible()
    # Not on the stage.
    p.goto(s.url + "/#stage")
    p.wait_for_selector(".volume-stage")
    expect(p.get_by_role("slider", name=re.compile("fade (start|end)$"))).to_have_count(0)
    page.close()


def test_a_drag_is_one_change_live_and_one_undo_takes_it_back(browser, blended):
    s = blended
    page = rack(browser, s)
    p = page.page
    unlock(p)
    drag(p, cuff(p, "vocal", "start"), 40, "vocal")
    until(lambda: (midi_of(s)["controls"][0].get("fades") or {}).get("vocal", [None])[0] in (39, 40, 41))
    (line,) = midi_of(s)["controls"]
    at = line["fades"]["vocal"][0]
    assert line == {"control": "pedal", "blend": ["board", "vocal"], "fades": {"board": [0, 100], "vocal": [at, 100]}}
    # The rig file is written first, and the running rig's config follows
    # it: waited for, not read at once (CI, #301).
    until(lambda: "fades" in ((s.save.config.get("_midi_agent") or [{}])[0]))
    assert s.save.config["_midi_agent"][0]["fades"] == [[0, 100], [at, 100]], "the running rig plays it"
    expect(cuff(p, "vocal", "start")).to_have_attribute("aria-valuenow", str(at))
    expect(p.locator(".activity .pedal-result")).to_contain_text(f"Assigned pedal: vocal fades in {at}–100%")
    assert "restart" not in [c[0] for c in s.lifecycle.calls if c]
    press_undo(p, "pedal")
    until(lambda: midi_of(s)["controls"] == [{"control": "pedal", "blend": ["board", "vocal"]}])
    expect(cuff(p, "vocal", "start")).to_have_attribute("aria-valuenow", "0")
    page.close()


def test_the_arrow_keys_move_a_cuff_and_a_key_let_go_is_one_change(browser, blended):
    s = blended
    page = rack(browser, s)
    p = page.page
    unlock(p)
    end = cuff(p, "board", "end")
    p.bring_to_front()  # :focus needs the page's window focused, which another page left open may hold
    end.focus()
    for _ in range(3):
        p.keyboard.press("ArrowLeft")
    until(lambda: (midi_of(s)["controls"][0].get("fades") or {}).get("board") == [0, 97])
    expect(end).to_have_attribute("aria-valuenow", "97")
    expect(end.locator(".cuff-pct")).to_be_visible()
    expect(end).to_be_focused()
    p.keyboard.down("ArrowLeft")
    p.keyboard.down("ArrowLeft")
    p.keyboard.up("ArrowLeft")
    until(lambda: midi_of(s)["controls"][0]["fades"]["board"] == [0, 95])
    page.close()


def test_a_key_after_an_answer_that_came_while_the_agent_was_busy_moves_from_that_answer(browser, blended):
    # #275: an assignment holds the agent busy for its re-plan, and a poll
    # that lands then reads no /live, so the page draws no strip; an answer
    # that came in that window left the cuffs drawn a call behind, and the
    # next key moved from there (97 -> 98, onto the file's own value) and
    # sent nothing. Forced here: the page is told the agent is busy (its
    # /health, the agent itself is free and writes), from before the first
    # key until the end.
    s = blended
    page = rack(browser, s)
    p = page.page
    unlock(p)
    even = blend_row(open_panel(p, "board")).get_by_role("button", name="Even")  # its title says the file's fades
    end = cuff(p, "board", "end")

    def busy(route):
        answer = route.fetch()
        body = answer.json()
        body["agent"]["busy"] = "rig file edit"
        route.fulfill(response=answer, json=body)

    p.route("**/health", busy)
    expect(p.locator(".status-slot .status")).to_have_class(re.compile(r"\btone-busy\b"))
    p.bring_to_front()  # as above
    end.focus()
    p.keyboard.press("ArrowLeft")
    # Drawn from the answer: the panel is the page's, kept while busy, and
    # drawn after the GET /midi that follows the answer, as the flush ends.
    expect(even).to_have_attribute("title", re.compile(r"^Both play between 0% and 99%\."))
    assert midi_of(s)["controls"][0]["fades"]["board"] == [0, 99]
    expect(end).to_have_attribute("aria-valuenow", "99")
    expect(end).to_be_focused()
    p.keyboard.press("ArrowLeft")
    expect(even).to_have_attribute("title", re.compile(r"^Both play between 0% and 98%\."))
    assert midi_of(s)["controls"][0]["fades"]["board"] == [0, 98]
    expect(end).to_have_attribute("aria-valuenow", "98")
    # The page polls /health every second, so a poll may be inside `busy`
    # (between its fetch and its fulfill) at this moment. A plain unroute
    # hands that request on while the handler still holds it, and the
    # handler's fulfill then fails with "Route is already handled!" (one run
    # in three, when other test files ran first). Waiting for the handler to
    # finish removes the race; `busy` is the only route on this page.
    p.unroute_all(behavior="wait")
    page.close()


def test_even_puts_both_lanes_back_and_says_the_gap(browser, blended):
    from sushi_rig import agent_client

    s = blended
    status, _ = agent_client.ask(s.url, "POST", "/rig/midi/assign", {
        "control": "pedal", "blend": ["board", "vocal"], "fades": {"board": [0, 40], "vocal": [60, 100]}})
    assert status == 200
    page = rack(browser, s)
    p = page.page
    unlock(p)
    expect(cuff(p, "board", "end")).to_have_attribute("aria-valuenow", "40")
    even = blend_row(open_panel(p, "board")).get_by_role("button", name="Even")
    expect(even).to_have_attribute("title", re.compile(r"^A gap: neither plays between 40% and 60%\."))
    expect(even).to_be_enabled()
    even.click()
    until(lambda: midi_of(s)["controls"] == [{"control": "pedal", "blend": ["board", "vocal"]}])
    expect(cuff(p, "board", "end")).to_have_attribute("aria-valuenow", "100")
    even = blend_row(open_panel(p, "vocal")).get_by_role("button", name="Even")
    expect(even).to_be_disabled()
    expect(even).to_have_attribute("title", re.compile(r"^Both play between 0% and 100%\. Even already"))
    page.close()


def test_locked_the_cuffs_move_nothing(browser, blended):
    s = blended
    before = midi_of(s)
    page = rack(browser, s)
    p = page.page
    expect(p.locator("button.lock")).to_have_text("Locked")
    start = cuff(p, "vocal", "start")
    expect(start).to_have_attribute("aria-disabled", "true")
    expect(start).to_have_attribute("title", re.compile("^Locked"))
    drag(p, start, 50, "vocal")
    start.focus()
    p.keyboard.press("ArrowRight")
    expect(start).to_have_attribute("aria-valuenow", "0")
    assert midi_of(s) == before
    unlock(p)
    expect(start).to_have_attribute("aria-disabled", "false")
    page.close()


def test_the_pedal_moved_is_a_line_on_the_travel(browser, blended):
    s = blended
    page = rack(browser, s)
    p = page.page
    line = fader(p, "board").locator(".cuff-pedal")
    expect(line).to_be_hidden()
    s.pedals.sweep(127)
    expect(line).to_be_visible()
    expect(line).to_have_attribute("style", re.compile(r"left: 100%"))
    s.pedals.sweep(FBV_HEEL)
    expect(line).to_have_attribute("style", re.compile(r"left: 0%"))
    page.close()


def test_at_phone_width_the_cuffs_are_a_thumb_high_and_nothing_spills(browser, blended):
    s = blended
    page = rack(browser, s, width=390, height=844)
    p = page.page
    for channel in ("board", "vocal"):
        for which in ("start", "end"):
            box = cuff(p, channel, which).bounding_box()
            assert box["height"] >= 44 and box["width"] >= 24, box
    wide = p.evaluate("() => [...document.querySelectorAll('#app *')].filter((e) => e.getBoundingClientRect().right > innerWidth + 0.5).map((e) => e.className)")
    assert wide == [], wide
    assert p.evaluate("() => document.documentElement.scrollWidth <= innerWidth")
    page.close()


def test_stacked_cuffs_at_the_right_end_can_be_pulled_apart(browser, blended):
    """The review of PR #272: the end cuff, drawn on top, at 100 with the
    start at 99, could not move, so a press on the pair did nothing. The
    first move decides: leftwards, the start."""
    s = blended
    page = rack(browser, s)
    p = page.page
    unlock(p)
    drag(p, cuff(p, "vocal", "start"), 100, "vocal")
    until(lambda: (midi_of(s)["controls"][0].get("fades") or {}).get("vocal") == [99, 100])
    expect(cuff(p, "vocal", "start")).to_have_attribute("aria-valuenow", "99")
    drag(p, cuff(p, "vocal", "end"), 50, "vocal")  # pressed where the end cuff is on top
    until(lambda: (midi_of(s)["controls"][0].get("fades") or {}).get("vocal", [None])[0] in (49, 50, 51))
    assert midi_of(s)["controls"][0]["fades"]["vocal"][1] == 100, "the end stayed where it was"
    expect(cuff(p, "vocal", "end")).to_have_attribute("aria-valuenow", "100")
    page.close()
