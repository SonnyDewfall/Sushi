"""The desk's rack (`#desk`, the UI plan of 2 Dec 2026, its pull request 5;
#280's points 1, 5 and 6).

Three parts, as test_ui_desk.py is laid out. First rig.js's decisions for
it, imported into a bare page and called: which of a unit's controls are its
dials (`R.deskDials`: the profile's choice, else the rack row's first, never
the plugin's own BYPASS), the eight places (`R.deskRackSlots`), a dial's
pointer and a unit's light. Then the rack in Chromium at 1280x800 against a
real agent over the stand-in rig and the harder one (`ui_fake`): the light
at one x on every unit, the long name cut with all of it in its title, each
dial's value and name beside it and centred on it, BYPASS not drawn, eight
units with blank plates, nine scrolling inside a frame that does not grow,
the tabs, and the calls a dial and a light send, the old rack's own, in Play
and in Edit. Last, `assert_holds` with its strict defaults walks the rack
through a plugin off, a long name added, Edit's first press, Edit, the
engine down and the agent not answering, on both stand-ins, and finds
nothing moved. After it, HELDSLOT (`R.deskRackHold`, `R.processorOnRig`):
a dial held while a plugin is added, moved or removed elsewhere keeps the
rack as drawn until it is let go, its turns going to its own plugin, and
none to one removed, which is said once it is let go.

Not here: the real rig, a phone, and what the unit's keys (Move, Remove, the
pedal) do, which is test_ui_desk_keys.py's; the walk here watches them too.
"""

from __future__ import annotations

import re

import pytest

from layout_hold import assert_holds
from test_ui import Page, blank, browser, expect, rigjs, served  # noqa: F401
from test_ui_desk import LONG_ARM_MS, agent_silent, desk_page, engine_down, modes, plugin_off, until
from ui_fake import GXTS9, LONG_NAME, MDA_DELAY, X42_DARC, Served, UiRig, fixture_library, harder_rig

from sushi_rig import agent_client

# --------------------------------------------------------------------------- #
# rig.js: the decisions
# --------------------------------------------------------------------------- #

INFO = {"automatable": True, "value": 0.5, "min_domain_value": 0.0, "max_domain_value": 1.0}


def dials(page, params, profile=None, count=None):
    """The names of the dials `R.deskDials` chooses for a unit over `params`
    (parameter names, in Sushi's order, or {name: info}) and `profile`."""
    if isinstance(params, list):
        params = {n: INFO for n in params}
    return rigjs(page, """
      const unit = {name: 'x', panel: R.unitPanel(arg.params, arg.profile)};
      return (arg.count === null ? R.deskDials(unit) : R.deskDials(unit, arg.count)).map((c) => c.name);""",
                 {"params": params, "profile": profile, "count": count})


def profile(*entries):
    return {"groups": [{"id": "g", "label": "G"}],
            "parameters": [{"group": "g", "visibility": "primary", **e} for e in entries]}


def test_a_unit_has_up_to_three_dials_the_profiles_choice_first(blank):
    # A profile's phone priorities choose, most important first, in their
    # order and not the profile's own.
    chosen = profile({"name": "Level", "phone": 3}, {"name": "Drive", "phone": 1}, {"name": "Tone", "phone": 2},
                     {"name": "Mix", "phone": 4})
    assert dials(blank, ["Level", "Drive", "Tone", "Mix"], chosen) == ["Drive", "Tone", "Level"]
    # Fewer ranked than three: those, and no more (up to three).
    two = profile({"name": "Level"}, {"name": "Drive", "phone": 1}, {"name": "Tone", "phone": 2})
    assert dials(blank, ["Level", "Drive", "Tone"], two) == ["Drive", "Tone"]
    # A profile that ranks none: the rack row's order, its first three.
    plain = profile({"name": "Level"}, {"name": "Drive"}, {"name": "Tone"}, {"name": "Mix"})
    assert dials(blank, ["Level", "Drive", "Tone", "Mix"], plain) == ["Level", "Drive", "Tone"]
    # An advanced or hidden one is never a dial, ranked or not.
    hid = profile({"name": "Drive", "phone": 1}, {"name": "Tone", "phone": 2, "visibility": "advanced"},
                  {"name": "Level", "visibility": "hidden", "phone": 3})
    assert dials(blank, ["Drive", "Tone", "Level"], hid) == ["Drive"]
    # No profile: what the rack's row shows first, in Sushi's order, three.
    assert dials(blank, ["L Delay", "R Delay", "Feedback", "FX Mix", "Output"]) == ["L Delay", "R Delay", "Feedback"]
    assert dials(blank, ["a", "b"]) == ["a", "b"]
    assert dials(blank, ["a", "b", "c"], count=2) == ["a", "b"]
    assert dials(blank, {}) == []
    # The rack row's choice is the same list: the dials are its first three.
    same = rigjs(blank, """
      const unit = {name: 'x', panel: R.unitPanel(arg, null)};
      return [R.deskDials(unit).map((c) => c.name), R.primaryControls(unit.panel).slice(0, 3).map((c) => c.name)];""",
                 {n: INFO for n in ("q", "w", "e", "r")})
    assert same[0] == same[1]


def test_a_plugins_own_bypass_is_never_a_dial(blank):
    # REAL-RIG.md: GxCompressor's and GxChorus's BYPASS drawn as a dial beside
    # the row's own light. The unit's light does that job.
    assert dials(blank, ["BYPASS", "Level", "Tone", "Drive"]) == ["Level", "Tone", "Drive"]
    assert dials(blank, ["Ratio", "bypass", "Knee", "Enable", "Attack", "lv2_enabled"]) == ["Ratio", "Knee", "Attack"]
    # A word inside another is not a switch.
    assert dials(blank, ["Bypassed Gain", "enablement", "x"]) == ["Bypassed Gain", "enablement", "x"]
    # Ranked by a profile that left it primary, still not a dial.
    ranked = profile({"name": "BYPASS", "phone": 1}, {"name": "Drive", "phone": 2})
    assert dials(blank, ["BYPASS", "Drive"], ranked) == ["Drive"]


def test_what_cannot_be_turned_is_not_a_dial(blank):
    params = {"Meter": {**INFO, "automatable": False}, "Gain": INFO, "Tone": INFO}
    assert dials(blank, params) == ["Gain", "Tone"]
    # A control the profile names that the running plugin lacks.
    lacking = profile({"name": "Gone", "phone": 1}, {"name": "Here", "phone": 2})
    assert dials(blank, ["Here"], lacking) == ["Here"]


def test_eight_places_blank_plates_fill_them_and_past_eight_one_place_each(blank):
    got = rigjs(blank, """return [R.DESK_UNITS, R.DESK_DIALS, R.deskRackSlots(['a', 'b', 'c']), R.deskRackSlots([]),
        R.deskRackSlots(null), R.deskRackSlots([1, 2, 3, 4, 5, 6, 7, 8, 9]), R.deskRackSlots(['a'], 2)];""")
    assert got[0:2] == [8, 3]
    assert got[2] == ["a", "b", "c"] + [None] * 5
    assert got[3] == [None] * 8 and got[4] == [None] * 8
    assert got[5] == list(range(1, 10))
    assert got[6] == ["a", None]


def test_past_eight_the_rack_counts_the_plugins_out_of_sight(blank):
    got = rigjs(blank, """return [[], null, [1, 2, 3], [1, 2, 3, 4, 5, 6, 7, 8], [1, 2, 3, 4, 5, 6, 7, 8, 9],
        Array.from({length: 12}, (_, i) => i)].map((u) => R.deskRackCount(u)).concat([R.deskRackCount([1, 2, 3], 2)]);""")
    for empty in got[:4]:
        assert empty == {"label": "", "title": ""}
    assert got[4] == {"label": "+1 more", "title": "9 plugins on this chain, 8 in sight: the rack scrolls to show the rest."}
    assert got[5] == {"label": "+4 more", "title": "12 plugins on this chain, 8 in sight: the rack scrolls to show the rest."}
    assert got[6]["label"] == "+1 more"


def test_a_dials_pointer_sweeps_as_the_racks_arcs(blank):
    got = rigjs(blank, "return [0, 0.5, 1, -1, 2, null, 0.25].map((p) => R.deskDialAngle(p));")
    assert got == [-135, 0, 135, -135, 135, -135, -67.5]


def test_a_dials_ticks_mark_its_sweep_the_ends_and_middle_long(blank):
    got = rigjs(blank, "return [R.DESK_DIAL_TICKS, R.deskDialTicks(), R.deskDialAngle(0), R.deskDialAngle(1)];")
    count, ticks, zero, one = got
    assert count == 11 and len(ticks) == 11
    assert [t["at"] for t in ticks] == pytest.approx([i / 10 for i in range(11)])
    assert [t["long"] for t in ticks] == [i in (0, 5, 10) for i in range(11)]
    # At the pointer's own angles: the first where it points at 0, the last at 1.
    assert ticks[0]["angle"] == zero == -135 and ticks[10]["angle"] == one == 135 and ticks[5]["angle"] == 0
    assert [t["angle"] for t in ticks] == [-135 + 27 * i for i in range(11)]


def test_a_held_dial_keeps_the_rack_as_drawn_and_turns_go_to_its_plugin_by_name(blank):
    """HELDSLOT (the owner's A, 5 Dec 2026): while a dial is held the places
    stay as drawn, whatever changed elsewhere, and once it is let go the
    chain is drawn as it is; where the held plugin went meanwhile, the line
    says "Removed elsewhere". A turn goes to its plugin by its name, the
    agent's id for it, and to nothing once it has gone."""
    got = rigjs(blank, """
      const live = {tracks: {board: ['overdrive', 'octave', 'board_send'], vocal: ['vocal_delay']}};
      return {
        held: R.deskRackHold('delay', null, live), still: R.deskRackHold('delay', 'delay', live),
        kept: R.deskRackHold(null, 'octave', live), gone: R.deskRackHold(null, 'delay', live),
        idle: R.deskRackHold(null, null, live), unread: R.deskRackHold(null, 'delay', null),
        on: R.processorOnRig(live, 'octave'), other: R.processorOnRig(live, 'vocal_delay'),
        off: R.processorOnRig(live, 'delay'), notRead: R.processorOnRig(null, 'delay'),
      };
    """)
    assert got["held"] == {"hold": True, "was": "delay", "gone": None}
    assert got["still"] == {"hold": True, "was": "delay", "gone": None}
    assert got["kept"] == {"hold": False, "was": None, "gone": None}
    assert got["idle"] == {"hold": False, "was": None, "gone": None}
    assert got["gone"] == {"hold": False, "was": None, "gone": {
        "text": "Removed elsewhere",
        "title": "delay was removed elsewhere while its dial was held: nothing was sent to it after. "
                 "The rack shows the chain as it is now."}}
    assert got["unread"] == {"hold": False, "was": None, "gone": None}, "not read is not gone"
    assert (got["on"], got["other"], got["off"], got["notRead"]) == (True, True, False, True)


def test_a_units_light_is_lit_when_the_plugin_is_on(blank):
    got = rigjs(blank, "return [false, true, null, undefined].map((b) => R.deskLight('delay', b));")
    assert got[0] == {"on": True, "known": True, "label": "delay: on", "title": "delay is on. Press to switch it off."}
    assert got[1] == {"on": False, "known": True, "label": "delay: off", "title": "delay is off. Press to switch it on."}
    for unknown in got[2:]:
        assert unknown == {"on": False, "known": False, "label": "delay: not known",
                           "title": "Sushi did not say whether delay is on"}


def test_a_dial_and_a_light_are_live_in_play(blank):
    # Nothing new is held: the rule already lets both through.
    assert rigjs(blank, "return [R.playHeld(true, 'dial'), R.playHeld(true, 'bypass')];") == [None, None]


# --------------------------------------------------------------------------- #
# The rack on the screen
# --------------------------------------------------------------------------- #

def box(locator):
    return locator.bounding_box()


def boxes(p, selector):
    return p.evaluate("(s) => [...document.querySelectorAll(s)].map((e) => { const r = e.getBoundingClientRect(); "
                      "return {x: r.x, y: r.y, width: r.width, height: r.height}; })", selector)


def units(p):
    return p.evaluate("() => [...document.querySelectorAll('.desk-unit')].map((e) => e.dataset.unit || null)")


def rack_drawn(p, names):
    expect(p.locator(".desk-unit .desk-unit-name")).to_have_text(names)


def dial_names(p, unit):
    return p.locator(f'.desk-unit[data-unit="{unit}"] .desk-dial-name')


# The overdrive's dials as its profile chooses them (gxts9.yaml's phone
# priorities): what a test waits for before it aims at one.
PROFILED = ["Drive", "Level", "Tone"]


def test_the_rack_shows_the_open_chain_as_units_and_a_tab_per_channel_and_master(browser):
    with Served() as s:
        page = desk_page(browser, s)
        p = page.page
        rack_drawn(p, ["overdrive", "octave", "delay"])
        tabs = p.locator(".desk-tab")
        expect(tabs).to_have_text(["board", "vocal", "Master"])
        expect(p.locator('.desk-tab[data-tab="board"]')).to_have_attribute("aria-selected", "true")
        assert units(p) == ["overdrive", "octave", "delay"] + [None] * 5
        # The overdrive's profile chooses its dials; the delay has none, so
        # its first three; the octave is off: its light dark.
        expect(p.locator('.desk-unit[data-unit="overdrive"] .desk-dial-name')).to_have_text(["Drive", "Level", "Tone"])
        expect(p.locator('.desk-unit[data-unit="delay"] .desk-dial-name')).to_have_text(["L Delay", "R Delay", "Feedback"])
        expect(p.locator('.desk-unit[data-unit="overdrive"] .desk-dial-value')).to_have_text(["0.62", "−3.0", "480"])
        expect(p.locator('.desk-unit[data-unit="octave"] .desk-light')).to_have_attribute("aria-pressed", "false")
        expect(p.locator('.desk-unit[data-unit="octave"]')).to_have_attribute("data-on", "false")
        expect(p.locator('.desk-unit[data-unit="delay"] .desk-light')).to_have_attribute("aria-label", "delay: on")
        # The vocal's chain, then the master's: no plugins of its own, seven
        # blanks and its limiter pinned in the eighth place
        # (test_ui_desk_amp.py, the plan's pull request 12).
        p.locator('.desk-tab[data-tab="vocal"]').click()
        rack_drawn(p, ["vocal_delay"])
        expect(p.locator('.desk-tab[data-tab="vocal"]')).to_have_attribute("aria-selected", "true")
        p.locator('.desk-tab[data-tab="master"]').click()
        expect(p.locator(".desk-unit.desk-blank")).to_have_count(7)
        expect(p.locator(".desk-limiter-unit")).to_be_visible()
        assert units(p) == [None] * 7
        # A tablist's keys: the arrows go round.
        p.locator('.desk-tab[data-tab="master"]').press("ArrowRight")
        expect(p.locator('.desk-tab[data-tab="board"]')).to_have_attribute("aria-selected", "true")
        expect(p.locator('.desk-tab[data-tab="board"]')).to_be_focused()
        rack_drawn(p, ["overdrive", "octave", "delay"])
        page.close()


def test_the_light_is_at_the_far_right_at_one_place_on_every_unit(browser):
    """#280.1: whatever the name's length or the dials, the light lines up
    from unit to unit, at the unit's far right; on the harder rig, all nine."""
    with Served(harder_rig()) as s:
        page = desk_page(browser, s)
        p = page.page
        expect(p.locator(".desk-unit .desk-light")).to_have_count(9)
        lights = boxes(p, ".desk-unit .desk-light")
        rows = boxes(p, ".desk-unit")
        assert len(rows) == 9
        assert {(r["x"], r["width"], r["height"]) for r in rows} == {(rows[0]["x"], rows[0]["width"], 56)}
        assert {(l["x"], l["width"], l["height"]) for l in lights} == {(lights[0]["x"], 44, 44)}
        # The last thing on the unit but its ear: nothing between it and the edge.
        ears = boxes(p, ".desk-unit .desk-ear:last-child")
        for light, ear, row in zip(lights, ears, rows):
            assert ear["x"] + ear["width"] == pytest.approx(row["x"] + row["width"] - 1, abs=0.5)
            assert ear["x"] - (light["x"] + light["width"]) == pytest.approx(8, abs=0.5)
            # And centred on the unit's height.
            assert light["y"] + light["height"] / 2 == pytest.approx(row["y"] + row["height"] / 2, abs=0.5)
        # The long name's unit is the same as the others.
        long = box(p.locator(f'.desk-unit[data-unit="{LONG_NAME}"] .desk-light'))
        assert long["x"] == lights[0]["x"]
        page.close()
    # And on the plain rig, at the same x as on the harder one: a ninth plugin
    # narrows nothing (the frame's scrollbar has its room either way).
    with Served() as s:
        page = desk_page(browser, s)
        p = page.page
        expect(p.locator(".desk-unit .desk-light")).to_have_count(3)
        assert {l["x"] for l in boxes(p, ".desk-unit .desk-light")} == {lights[0]["x"]}
        assert {(r["x"], r["width"]) for r in boxes(p, ".desk-unit")} == {(rows[0]["x"], rows[0]["width"])}
        page.close()


def test_a_long_name_is_cut_and_its_title_holds_all_of_it(browser):
    """#280.5: board_x42_compo_cynamic_compressor_stereo does not run into the
    dials; it is cut with an ellipsis, and all of it is in its title."""
    with Served(harder_rig()) as s:
        page = desk_page(browser, s)
        p = page.page
        name = p.locator(f'.desk-unit[data-unit="{LONG_NAME}"] .desk-unit-name')
        expect(name).to_have_attribute("title", LONG_NAME)
        got = name.evaluate("""(e) => ({text: e.textContent, cut: e.scrollWidth > e.clientWidth,
            overflow: getComputedStyle(e).textOverflow, wrap: getComputedStyle(e).whiteSpace,
            right: e.getBoundingClientRect().right,
            dials: e.closest('.desk-unit').querySelector('.desk-dials').getBoundingClientRect().left})""")
        assert got["text"] == LONG_NAME and got["cut"] and got["overflow"] == "ellipsis" and got["wrap"] == "nowrap"
        assert got["right"] <= got["dials"], "the name runs into the dials"
        # Every name has the same width, long or short; a short one is not cut.
        assert {b["width"] for b in boxes(p, ".desk-unit-name")} == {132}
        assert p.locator('.desk-unit[data-unit="delay"] .desk-unit-name').evaluate(
            "(e) => e.scrollWidth <= e.clientWidth")
        expect(p.locator('.desk-unit[data-unit="delay"] .desk-unit-name')).to_have_attribute("title", "delay")
        page.close()


def test_each_dials_value_and_name_sit_beside_it_as_tall_as_it_and_centred(browser):
    """#280.6: a parameter's name and value beside the dial, as tall as it,
    centred on it; on every dial of the harder rig."""
    with Served(harder_rig()) as s:
        page = desk_page(browser, s)
        p = page.page
        expect(p.locator(".desk-dial")).to_have_count(27)
        got = p.evaluate("""() => [...document.querySelectorAll('.desk-dial-pair')].map((pair) => {
            const r = (s) => pair.querySelector(s).getBoundingClientRect();
            const d = r('.desk-dial'), t = r('.desk-dial-text'), v = r('.desk-dial-value'), n = r('.desk-dial-name');
            return {d: [d.left, d.right, d.top, d.height], t: [t.left, t.top, t.height], v: [v.left, v.top, v.bottom],
                    n: [n.left, n.top, n.bottom], value: pair.querySelector('.desk-dial-value').textContent,
                    name: pair.querySelector('.desk-dial-name').textContent};})""")
        assert len(got) == 27
        for g in got:
            (dl, dr, dt, dh), (tl, tt, th), (vl, vt, vb), (nl, nt, nb) = g["d"], g["t"], g["v"], g["n"]
            assert dh == 36 and th == dh, g
            assert tt + th / 2 == pytest.approx(dt + dh / 2, abs=0.5), g
            assert tl >= dr, g
            # The value over the name, both inside the text's box and the
            # pair, the two a centred block.
            assert vl == nl == tl and tt <= vt < vb <= nt < nb <= tt + th, g
            assert (vt - tt) == pytest.approx(tt + th - nb, abs=1), g
            assert g["value"] and g["name"], g
        page.close()


def test_each_dial_has_eleven_ticks_round_its_face_inside_its_box(browser):
    """The owner, 2 Dec 2026: marks round each dial, so a setting is read
    at a glance. Eleven, the 1st, 6th and 11th longer and lighter; the 1st
    and 11th where the pointer points at 0 and at 1; all inside the dial's
    box, which is the size it was, outside its face."""
    with Served() as s:
        page = desk_page(browser, s)
        p = page.page
        expect(dial_names(p, "overdrive")).to_have_text(PROFILED)
        got = p.evaluate("""() => [...document.querySelectorAll('.desk-dial')].map((dial) => {
            const box = dial.getBoundingClientRect(), face = dial.querySelector('.desk-dial-face').getBoundingClientRect();
            const cx = box.left + box.width / 2, cy = box.top + box.height / 2;
            const ticks = [...dial.querySelectorAll('.desk-tick')].map((t) => {
              const r = t.getBoundingClientRect(), len = t.getTotalLength(), a = t.getPointAtLength(0), b = t.getPointAtLength(len);
              return {long: t.classList.contains('desk-tick-long'), len, angle: Math.atan2(b.x - a.x, -(b.y - a.y)) * 180 / Math.PI,
                      colour: getComputedStyle(t).stroke, inside: r.left >= box.left - 0.5 && r.right <= box.right + 0.5
                        && r.top >= box.top - 0.5 && r.bottom <= box.bottom + 0.5,
                      out: Math.hypot((r.left + r.right) / 2 - cx, (r.top + r.bottom) / 2 - cy)};
            });
            return {box: [box.width, box.height], face: face.width, ticks};})""")
        assert len(got) == 9
        for dial in got:
            assert dial["box"] == [36, 36] and dial["face"] == 26
            ticks = dial["ticks"]
            assert len(ticks) == 11
            assert [t["long"] for t in ticks] == [i in (0, 5, 10) for i in range(11)]
            short = [t for t in ticks if not t["long"]]
            assert min(t["len"] for t in ticks if t["long"]) > max(t["len"] for t in short)
            assert len({t["colour"] for t in short}) == 1 and ticks[0]["colour"] not in {t["colour"] for t in short}
            assert all(t["inside"] for t in ticks)
            # Outside the face (its radius 13), each along the pointer's angle.
            assert all(t["out"] > 13 for t in ticks)
            assert [round(t["angle"]) for t in ticks] == [-135 + 27 * i for i in range(11)]
        # The pointer's angles at 0 and 1 are the first's and the last's.
        assert rigjs(p, "return [R.deskDialAngle(0), R.deskDialAngle(1)];") == [-135, 135]
        # A plugin off fades its ticks with its dials.
        octave = p.locator('.desk-unit[data-unit="octave"] .desk-dials')
        assert octave.evaluate("(e) => getComputedStyle(e).opacity") == "0.45"
        assert octave.locator(".desk-dial-ticks").count() == 3
        page.close()


def bypass_rig():
    """The stand-in with its overdrive under a URI no profile names, its
    BYPASS first: an unprofiled plugin with a bypass of its own, as the real
    rig's GxCompressor is (REAL-RIG.md)."""
    rig = UiRig()
    with rig.lock:
        rig.classes["overdrive"] = {**rig.classes["overdrive"], "uri": X42_DARC}
        info = rig.info["overdrive"]
        rig.info["overdrive"] = {"BYPASS": info["BYPASS"], **{k: v for k, v in info.items() if k != "BYPASS"}}
    return rig


def test_a_plugins_own_bypass_is_not_drawn(browser):
    with Served(bypass_rig()) as s:
        assert list(s.rig.info["overdrive"])[0] == "BYPASS"
        page = desk_page(browser, s)
        p = page.page
        unit = p.locator('.desk-unit[data-unit="overdrive"]')
        expect(unit.locator(".desk-dial-name")).to_have_text(["Level", "Tone", "Drive"])
        assert p.locator(".desk-rack").inner_text().count("BYPASS") == 0
        assert p.locator('.desk-dial[aria-label*="BYPASS" i]').count() == 0
        # The old rack still shows it, as it did: the desk's choice is its own.
        p.evaluate("() => { location.hash = '#rack'; }")
        expect(p.locator('.knob .dial[aria-label="overdrive BYPASS"]')).to_have_count(1)
        page.close()


def test_eight_units_show_and_blank_plates_fill_the_rest(browser):
    with Served() as s:
        page = desk_page(browser, s)
        p = page.page
        rack_drawn(p, ["overdrive", "octave", "delay"])
        expect(p.locator(".desk-unit")).to_have_count(8)
        expect(p.locator(".desk-unit.desk-blank")).to_have_count(5)
        # A blank plate is a unit's size, ears and all, with nothing to press.
        rows = boxes(p, ".desk-unit")
        assert {(r["x"], r["width"], r["height"]) for r in rows} == {(rows[0]["x"], rows[0]["width"], 56)}
        assert p.locator(".desk-unit.desk-blank button, .desk-unit.desk-blank [tabindex]").count() == 0
        expect(p.locator(".desk-unit.desk-blank .desk-screw")).to_have_count(20)
        # All eight inside the frame, nothing to scroll.
        frame = p.locator(".desk-rack-frame")
        f = box(frame)
        assert rows[-1]["y"] + rows[-1]["height"] <= f["y"] + f["height"]
        assert frame.evaluate("(e) => e.scrollHeight <= e.clientHeight")
        page.close()


def test_nine_plugins_scroll_inside_the_frame_and_the_frame_does_not_grow(browser):
    measured = {}
    for name, rig in (("plain", None), ("harder", harder_rig())):
        with Served(rig) as s:
            page = desk_page(browser, s)
            p = page.page
            expect(p.locator(".desk-unit .desk-light")).to_have_count(3 if rig is None else 9)
            measured[name] = {
                "plate": box(p.locator('.desk-plate[aria-label="Rack"]')), "frame": box(p.locator(".desk-rack-frame")),
                "mix": box(p.locator('.desk-plate[aria-label="Mix"]')),
                "page": p.evaluate("() => [document.documentElement.scrollWidth, document.documentElement.scrollHeight]"),
            }
            if rig is not None:
                frame = p.locator(".desk-rack-frame")
                assert frame.evaluate("(e) => e.scrollHeight > e.clientHeight")
                # Eight in sight, the ninth below them inside the frame.
                ninth = p.locator(".desk-unit").nth(8)
                expect(ninth).to_have_attribute("data-unit", "space")
                f = measured[name]["frame"]
                assert box(ninth)["y"] >= f["y"] + f["height"] - 1
                frame.evaluate("(e) => { e.scrollTop = e.scrollHeight; }")
                f2 = box(frame)
                assert f2 == f
                n = box(ninth)
                assert f["y"] <= n["y"] and n["y"] + n["height"] <= f["y"] + f["height"]
                assert box(p.locator('.desk-plate[aria-label="Rack"]')) == measured[name]["plate"]
                assert p.evaluate("() => [scrollX, scrollY]") == [0, 0]
                # The ninth's light works there.
                p.locator('.desk-unit[data-unit="space"] .desk-light').click()
                until(lambda: s.rig.bypassed["space"] is True)
            page.close()
    plain, harder = measured["plain"], measured["harder"]
    assert harder["plate"] == plain["plate"] and harder["frame"] == plain["frame"] and harder["mix"] == plain["mix"]
    assert plain["page"] == harder["page"] == [1280, 800]


def test_past_eight_the_tab_row_counts_the_plugins_out_of_sight(browser):
    """The owner, 2 Dec 2026: a chain of more than eight says so, at the tab
    row's right, in a place kept whether it says anything or not."""
    with Served(harder_rig(), library=fixture_library) as s:
        page = desk_page(browser, s)
        p = page.page
        expect(p.locator(".desk-unit .desk-light")).to_have_count(9)
        count = p.locator(".desk-rack-count")
        expect(count).to_have_text("+1 more")
        expect(count).to_have_attribute("title", "9 plugins on this chain, 8 in sight: the rack scrolls to show the rest.")
        at = box(count)
        head, tabs = box(p.locator(".desk-rack-head")), box(p.locator(".desk-rack-tabs"))
        # At the row's right, past the tabs.
        assert at["x"] + at["width"] == pytest.approx(head["x"] + head["width"], abs=0.5)
        assert tabs["x"] + tabs["width"] <= at["x"]
        # A tenth: "+2 more"; taken away again, and one more: "+1 more", then
        # none past eight, the place kept.
        status, answer = agent_client.ask(s.url, "POST", "/live/add",
                                          {"track": "board", "uri": MDA_DELAY, "name": ADDED, "after": "delay"})
        assert status == 200 and answer["ok"], answer
        expect(count).to_have_text("+2 more")
        expect(count).to_have_attribute("title", re.compile("^10 plugins on this chain"))
        assert box(count) == at
        for name, left in ((ADDED, "+1 more"), ("delay", "")):
            status, answer = agent_client.ask(s.url, "POST", "/live/remove", {"processor": name})
            assert status == 200 and answer["ok"], answer
            expect(count).to_have_text(left)
            assert box(count) == at
        expect(count).not_to_have_attribute("title", re.compile("."))
        # Another tab of eight or fewer: empty, in the same place.
        p.locator('.desk-tab[data-tab="vocal"]').click()
        rack_drawn(p, ["vocal_delay"])
        expect(count).to_have_text("")
        assert box(count) == at
        page.close()
    with Served() as s:
        page = desk_page(browser, s)
        p = page.page
        rack_drawn(p, ["overdrive", "octave", "delay"])
        expect(p.locator(".desk-rack-count")).to_have_text("")
        assert box(p.locator(".desk-rack-count")) == at
        page.close()


def posts(p):
    """The bodies of every POST to /live the page makes, in order."""
    sent = []
    p.on("request", lambda r: sent.append((r.url.split("/", 3)[3], r.post_data_json))
         if r.method == "POST" and "/live/" in r.url else None)
    return sent


def turn_and_switch(p, dial, light, s, before):
    dial.focus()
    dial.press("ArrowUp")
    until(lambda: len(s.rig.writes()) == before + 1)
    light.click()
    until(lambda: len(s.rig.writes()) == before + 2)


def test_a_dial_and_a_light_send_what_the_old_rack_sends(browser):
    """The same gesture on the old rack and on the desk, each over a fresh
    stand-in: the same calls, to the same routes, with the same values."""
    got = {}
    for screen in ("rack", "desk"):
        with Served() as s:
            if screen == "rack":
                page = Page(browser, s.url + "/#rack", width=1280, height=800)
                p = page.page
                p.wait_for_selector("article.unit")
                dial = p.locator('.knob .dial[aria-label="overdrive Drive"]')
                light = p.get_by_role("button", name="Bypass delay")
            else:
                page = desk_page(browser, s)
                p = page.page
                dial = p.locator('.desk-dial[aria-label="overdrive Drive"]')
                light = p.locator('.desk-unit[data-unit="delay"] .desk-light')
            if screen == "desk":
                expect(dial_names(p, "overdrive")).to_have_text(PROFILED)
            expect(dial).to_have_attribute("aria-valuetext", "0.62")
            sent = posts(p)
            turn_and_switch(p, dial, light, s, 0)
            until(lambda: len(sent) == 2)
            got[screen] = (list(sent), s.rig.writes())
            page.close()
    assert got["desk"] == got["rack"]
    assert [path for path, _ in got["desk"][0]] == ["live/parameter", "live/bypass"]
    assert got["desk"][0][1][1] == {"processor": "delay", "bypassed": True}
    assert got["desk"][1][0][:3] == ("set_parameter", "overdrive", "Drive")


@pytest.mark.parametrize("mode", ["Play", "Edit"])
def test_dials_and_lights_work_in_play_and_in_edit(browser, mode):
    """PLAN.md: dials, lights and Mute work in both. A dragged dial, a key on
    it, and the light, in each mode; nothing is held."""
    with Served() as s:
        page = desk_page(browser, s, unlocked=mode == "Edit")
        p = page.page
        expect(p.locator(f".desk-{mode.lower()}")).to_have_class(re.compile(r"\blit\b"))
        dial = p.locator('.desk-dial[aria-label="overdrive Drive"]')
        # The profile's dials, not plain ones a profile would reorder: the
        # Drive dial is the first, and stays the Drive dial.
        expect(dial_names(p, "overdrive")).to_have_text(PROFILED)
        expect(dial).to_have_attribute("aria-valuetext", "0.62")
        pointer = p.locator('.desk-unit[data-unit="overdrive"] .desk-dial-pointer').first
        before = pointer.evaluate("(e) => e.style.transform")
        d = box(dial)
        p.mouse.move(d["x"] + d["width"] / 2, d["y"] + d["height"] / 2)
        p.mouse.down()
        p.mouse.move(d["x"] + d["width"] / 2, d["y"] + d["height"] / 2 - 32, steps=4)
        p.mouse.up()
        until(lambda: s.rig.info["overdrive"]["Drive"]["value"] > 0.62 + 0.05)
        expect(dial).not_to_have_attribute("aria-valuetext", "0.62")
        assert pointer.evaluate("(e) => e.style.transform") != before
        writes = len(s.rig.writes())
        dial.press("ArrowDown")
        until(lambda: len(s.rig.writes()) > writes)
        p.locator('.desk-unit[data-unit="octave"] .desk-light').click()
        until(lambda: s.rig.bypassed["octave"] is False)
        expect(p.locator('.desk-unit[data-unit="octave"] .desk-light')).to_have_attribute("aria-pressed", "true")
        expect(p.locator('.desk-unit[data-unit="octave"]')).to_have_attribute("data-on", "true")
        expect(p.locator(".desk-msg-text")).not_to_have_text("Edit first")
        # No dial or light is held, in either mode; in Play the unit's keys
        # are, and nothing else (test_ui_desk_keys.py).
        assert p.locator(".desk-rack .desk-dial-pair.held, .desk-rack .desk-dial.held, .desk-rack .desk-light.held").count() == 0
        # (This stand-in has no pedal board: the pedal keys are off, not held.)
        # More, which opens the panel, is held in Play too (#280.3), and so
        # is the rack's Add, which opens the library on its plugins to add
        # one (pull request 10, test_ui_desk_library.py).
        keys = p.locator(".desk-rack .desk-remove, .desk-rack .desk-handle, .desk-rack .desk-more").count()
        assert keys == 12 and p.locator(".desk-rack .desk-pedal.end").count() == 3
        assert p.locator(".desk-rack .held").count() == (keys + 1 if mode == "Play" else 0)
        assert p.locator(".desk-rack .desk-rack-add.held").count() == (1 if mode == "Play" else 0)
        assert p.locator(".desk-rack .held:not(.desk-remove):not(.desk-handle):not(.desk-more):not(.desk-rack-add)").count() == 0
        page.close()


def test_a_light_switched_elsewhere_is_shown_and_the_unit_fades(browser):
    with Served() as s:
        page = desk_page(browser, s)
        p = page.page
        unit = p.locator('.desk-unit[data-unit="delay"]')
        expect(unit).to_have_attribute("data-on", "true")
        agent_client.ask(s.url, "POST", "/live/bypass", {"processor": "delay", "bypassed": True})
        expect(unit).to_have_attribute("data-on", "false")
        expect(unit.locator(".desk-light")).to_have_attribute("aria-label", "delay: off")
        assert unit.locator(".desk-unit-name").evaluate("(e) => getComputedStyle(e).opacity") == "0.45"
        assert unit.locator(".desk-light").evaluate("(e) => getComputedStyle(e).opacity") == "1"
        page.close()


def test_a_refused_dial_and_light_say_so_and_the_next_good_send_clears_it(browser):
    """A change Sushi refuses: the dial's pair, or the light, marked failed,
    the agent's reason in its title after "Refused: "; the next change that
    goes through clears both."""
    with Served() as s:
        page = desk_page(browser, s)
        p = page.page
        expect(dial_names(p, "overdrive")).to_have_text(PROFILED)
        pair = p.locator('.desk-unit[data-unit="overdrive"] .desk-dial-pair').first
        dial = pair.locator(".desk-dial")
        s.rig.refuse[("overdrive", "Drive")] = "drive refused (test)"
        dial.focus()
        dial.press("ArrowUp")
        expect(pair).to_have_class(re.compile(r"\bfailed\b"))
        expect(pair).to_have_attribute("title", re.compile(r"\nRefused: .*drive refused \(test\)"))
        del s.rig.refuse[("overdrive", "Drive")]
        writes = len(s.rig.writes())
        dial.press("ArrowUp")
        until(lambda: len(s.rig.writes()) > writes and s.rig.writes()[-1][:3] == ("set_parameter", "overdrive", "Drive"))
        expect(pair).not_to_have_class(re.compile(r"\bfailed\b"))
        expect(pair).not_to_have_attribute("title", re.compile("Refused"))

        light = p.locator('.desk-unit[data-unit="delay"] .desk-light')
        s.rig.refuse["delay"] = "bypass refused (test)"
        light.click()
        expect(light).to_have_class(re.compile(r"\bfailed\b"))
        expect(light).to_have_attribute("title", re.compile(r"\nRefused: .*bypass refused \(test\)"))
        assert s.rig.bypassed["delay"] is False
        del s.rig.refuse["delay"]
        expect(light).to_have_attribute("aria-pressed", "true")
        light.click()
        until(lambda: s.rig.bypassed["delay"] is True)
        expect(light).not_to_have_class(re.compile(r"\bfailed\b"))
        expect(light).to_have_attribute("title", "delay is off. Press to switch it on.")
        page.close()


def focused(p):
    """What has the focus: its aria-label, and the unit it is on (or None)."""
    return p.evaluate("""() => { const a = document.activeElement; const u = a && a.closest('.desk-unit');
        return [a.getAttribute('aria-label'), u ? u.dataset.unit || null : null]; }""")


def test_the_focus_follows_its_plugin_and_never_lands_on_another(browser):
    """A place is a position, and the plugin in it can change. The focus
    stays with its plugin: moved, it follows it to its new place; removed,
    it goes with it, and a key pressed then switches nothing."""
    with Served() as s:
        page = desk_page(browser, s)
        p = page.page
        rack_drawn(p, ["overdrive", "octave", "delay"])
        expect(dial_names(p, "overdrive")).to_have_text(PROFILED)
        # Moved: octave up past the overdrive, from elsewhere.
        p.locator('.desk-dial[aria-label="overdrive Drive"]').focus()
        status, answer = agent_client.ask(s.url, "POST", "/live/move", {"processor": "octave", "direction": "up"})
        assert status == 200, answer
        rack_drawn(p, ["octave", "overdrive", "delay"])
        expect(p.locator('.desk-unit[data-slot="1"] .desk-dial[aria-label="overdrive Drive"]')).to_be_focused()
        writes = len(s.rig.writes())
        p.keyboard.press("ArrowUp")
        until(lambda: len(s.rig.writes()) > writes)
        assert s.rig.writes()[-1][:3] == ("set_parameter", "overdrive", "Drive")
        # Removed: the overdrive's light had the focus; the octave, now in
        # its place, is not given it, and Space switches nothing.
        p.locator('.desk-unit[data-unit="overdrive"] .desk-light').focus()
        status, answer = agent_client.ask(s.url, "POST", "/live/remove", {"processor": "overdrive"})
        assert status == 200, answer
        rack_drawn(p, ["octave", "delay"])
        assert focused(p)[1] is None
        bypassed, writes = dict(s.rig.bypassed), len(s.rig.writes())
        p.keyboard.press("Space")
        p.keyboard.press("Enter")
        p.wait_for_timeout(800)
        assert s.rig.writes()[writes:] == [] and s.rig.bypassed == bypassed
        page.close()


def dials_over_time(p, unit, seconds):
    """The unit's dial names, each time they changed, for `seconds`."""
    seen = []
    end = p.evaluate("() => performance.now()") + seconds * 1000
    while p.evaluate("() => performance.now()") < end:
        names = p.evaluate("(u) => [...document.querySelectorAll(`.desk-unit[data-unit=\"${u}\"] .desk-dial-name`)]"
                           ".map((e) => e.textContent)", unit)
        if not seen or seen[-1] != names:
            seen.append(names)
        p.wait_for_timeout(40)
    return seen


def test_the_dials_wait_for_the_profiles_and_are_drawn_once(browser):
    """The profiles answering late: the rack holds the chain back as the
    rack's own does (`profilesDue`), so the overdrive's dials are drawn once,
    by its profile, never plain first and then reordered under a hand (the
    review of #299: a drag aimed at Drive turned Tone)."""
    with Served() as s:
        page = Page(browser, s.url + "/#desk", width=1280, height=800)
        p = page.page
        p.evaluate("() => localStorage.setItem('sushi-rig.visualiser', JSON.stringify({ on: false }))")

        def late(route):
            p.wait_for_timeout(1000)
            route.continue_()

        p.route("**/profiles", late)
        p.reload()
        seen = dials_over_time(p, "overdrive", 2.5)
        assert [names for names in seen if names] == [PROFILED], seen
        # Meanwhile, eight blank plates in their places.
        assert seen[0] == []
        expect(p.locator(".desk-unit")).to_have_count(8)
        p.unroute_all(behavior="wait")
        page.close()


def test_a_switch_to_another_rig_draws_its_chain_once_with_its_plugins(browser):
    """Another rig whose plugins are slow to read: the chain of the rig
    switched from goes (blank plates), a key pressed on its dial then
    reaches neither rig, and the new chain is drawn once, by its profiles,
    never with plain dials first."""
    with Served() as s:
        page = desk_page(browser, s)
        p = page.page
        expect(dial_names(p, "overdrive")).to_have_text(PROFILED)
        p.locator('.desk-dial[aria-label="overdrive Drive"]').focus()
        s.rig.plugins_delay = 1.5
        writes = len(s.rig.writes())
        read = ("() => [...document.querySelectorAll('.desk-unit[data-unit=\"overdrive\"] .desk-dial-name')]"
                ".map((e) => e.textContent)")
        # Read before the switch is asked, not after: the page may see it
        # (its poll) before the POST's answer is back here, and the chain
        # it switched from is gone by the first read after (CI, #301).
        seen = [p.evaluate(read)]
        status, answer = agent_client.ask(s.url, "POST", "/rig/switch", {"config_name": "accustomed"})
        assert status == 200, answer
        end = p.evaluate("() => performance.now()") + 4000
        pressed = False
        while p.evaluate("() => performance.now()") < end:
            names = p.evaluate(read)
            if not seen or seen[-1] != names:
                seen.append(names)
            if names == [] and not pressed:
                for _ in range(3):
                    p.keyboard.press("ArrowDown")
                pressed = True
            p.wait_for_timeout(40)
        s.rig.plugins_delay = 0.0
        assert pressed, seen
        assert seen[0] == PROFILED and [] in seen, seen
        assert [names for names in seen if names] in ([PROFILED, PROFILED], [PROFILED]), seen
        assert seen[-1] == PROFILED, seen
        assert s.rig.writes()[writes:] == [], "nothing sent, to the rig switched to or any other"
        expect(p.locator(".desk-rig-name")).to_have_text("accustomed")
        page.close()


# --------------------------------------------------------------------------- #
# Nothing moves
# --------------------------------------------------------------------------- #

# The rack's parts a player looks at or presses: the plate, its frame and
# tabs, the eight places, and on each place a plugin holds at rest its light
# and its name, and the first unit's three dials. Each selector matches one.
RACK = {
    "Rack plate": '.desk-plate[aria-label="Rack"]',
    "rack frame": ".desk-rack-frame",
    "rack tabs": ".desk-rack-tabs",
    "rack count": ".desk-rack-count",
    **{f"{t} tab": f'.desk-tab[data-tab="{t}"]' for t in ("board", "vocal", "master")},
    **{f"place {i}": f'.desk-unit[data-slot="{i}"]' for i in range(8)},
    **{f"first unit's dial {i}": f'.desk-unit[data-slot="0"] .desk-dial-pair:nth-child({i + 1}) .desk-dial'
       for i in range(3)},
    **{f"first unit's value {i}": f'.desk-unit[data-slot="0"] .desk-dial-pair:nth-child({i + 1}) .desk-dial-text'
       for i in range(3)},
}


KEYS = {"left ear": ".desk-handle-left", "right ear": ".desk-handle-right", "more": ".desk-more", "remove": ".desk-remove",
        "pedal": ".desk-pedal"}


def held(n):
    """The light, the name, the ears that move it, and its More, Remove and
    pedal keys, of each of the first `n` places, which a plugin holds at rest."""
    out = {}
    for i in range(n):
        out[f"light {i}"] = f'.desk-unit[data-slot="{i}"] .desk-light'
        out[f"name {i}"] = f'.desk-unit[data-slot="{i}"] .desk-unit-name'
        for key, selector in KEYS.items():
            out[f"{key} {i}"] = f'.desk-unit[data-slot="{i}"] {selector}'
    return out


ADDED = "board_x42_compo_cynamic_compressor_stereo_two"


def long_name_added(s):
    """A plugin of a long name added after the delay, and removed again."""
    def enter(p):
        status, answer = agent_client.ask(s.url, "POST", "/live/add",
                                          {"track": "board", "uri": MDA_DELAY, "name": ADDED, "after": "delay"})
        assert status == 200 and answer["ok"], answer
        expect(p.locator(f'.desk-unit[data-unit="{ADDED}"] .desk-unit-name')).to_have_attribute("title", ADDED)

    def leave(p):
        status, answer = agent_client.ask(s.url, "POST", "/live/remove", {"processor": ADDED})
        assert status == 200 and answer["ok"], answer
        expect(p.locator(f'.desk-unit[data-unit="{ADDED}"]')).to_have_count(0)

    return {"a long name added": (enter, leave)}


def light_off_here():
    """The first unit's light pressed on the desk, and pressed again."""
    def enter(p):
        light = p.locator('.desk-unit[data-slot="0"] .desk-light')
        light.click()
        expect(light).to_have_attribute("aria-pressed", "false")

    def leave(p):
        light = p.locator('.desk-unit[data-slot="0"] .desk-light')
        light.click()
        expect(light).to_have_attribute("aria-pressed", "true")

    return {"a light pressed": (enter, leave)}


def panel_states():
    """More pressed in Play (held: it says "Edit first" and opens nothing);
    and the panel opened by the first unit's More in Edit and closed by its
    Close, measured closed, then Play again. The panel open is walked in
    test_ui_desk_panel.py, on what it does not cover: here, the names and
    dials it lies over would be reported covered, as they are meant to be."""
    def held_press(p):
        button = p.locator('.desk-unit[data-slot="0"] .desk-more')
        b = button.bounding_box()
        p.mouse.click(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2)
        expect(p.locator(".desk-msg-text")).to_have_text("Edit first")
        expect(p.locator("#desk-panel")).to_be_hidden()

    def opened_and_closed(p):
        p.locator(".desk-edit").click()
        p.locator(".desk-edit").click()
        expect(p.locator(".desk-edit")).to_have_class(re.compile(r"\blit\b"))
        p.locator('.desk-unit[data-slot="0"] .desk-more').click()
        expect(p.locator("#desk-panel")).to_be_visible()
        p.locator(".desk-panel-close").click()
        expect(p.locator("#desk-panel")).to_be_hidden()
        expect(p.locator('.desk-unit[data-slot="0"] .desk-more')).to_be_focused()

    def play(p):
        p.locator(".desk-play").click()
        expect(p.locator(".desk-play")).to_have_class(re.compile(r"\blit\b"))

    def still_closed(p):
        expect(p.locator("#desk-panel")).to_be_hidden()

    return {"More pressed in Play": (held_press, still_closed), "the panel opened and closed": (opened_and_closed, play)}


def who(p):
    """Which plugin is in each of the eight places, and its dials' names:
    what `assert_holds`, which compares boxes, cannot see."""
    return p.evaluate("""() => [...document.querySelectorAll('.desk-unit')].slice(0, 8).map((u) =>
        [u.dataset.unit || null, [...u.querySelectorAll('.desk-dial-name')].map((e) => e.textContent)])""")


def watched(states, p, seen):
    """`states`, each `(enter, leave)`, wrapped so that what is in each place
    is read in every state the walk measures: before a state is entered (so
    at rest, or after the state before it was left) and before it is left."""
    out = {}
    names = list(states)
    for i, name in enumerate(names):
        enter, leave = states[name]
        before = "at rest" if i == 0 else f"after {names[i - 1]}"

        def wrapped_enter(page, enter=enter, before=before):
            seen.append((before, who(page)))
            enter(page)

        def wrapped_leave(page, leave=leave, name=name):
            seen.append((name, who(page)))
            leave(page)

        out[name] = (wrapped_enter, wrapped_leave)
    return out


@pytest.mark.parametrize("rig", ["harder", "plain"])
def test_nothing_moves_on_the_rack_in_any_state(browser, rig):
    """REAL-RIG.md section 3 on the rack: a plugin off (from elsewhere, and by
    its own light), a long name added, Edit's first press and Edit, More
    pressed in Play, the panel opened and closed, the engine down, the agent
    not answering; on the harder stand-in (nine plugins, one
    of the long name) and the plain one. `assert_holds`, strict defaults; and
    in every state measured, the same plugin in each place with the same
    dials, but where the state itself changes the chain (the plugin added
    takes its place after the delay, and the rest move down one)."""
    # The library is the fixtures' own, so the add names a plugin it knows.
    with Served(harder_rig() if rig == "harder" else None, library=fixture_library) as s:
        page = desk_page(browser, s, unlock_ms=LONG_ARM_MS)
        p = page.page
        n = 9 if rig == "harder" else 3
        expect(p.locator(".desk-unit .desk-light")).to_have_count(n)
        expect(dial_names(p, "overdrive")).to_have_text(PROFILED)
        rest = who(p)
        controls = {**RACK, **held(min(n, 8))}
        states = {**plugin_off(s), **light_off_here(), **long_name_added(s), **modes(), **panel_states(),
                  "the engine down": engine_down(s), **agent_silent()}
        seen = []
        hold = assert_holds(p, controls, watched(states, p, seen))
        assert hold.never_seen == [] and set(hold.seen) == {*states, *(f"after {name}" for name in states)}
        seen.append((f"after {list(states)[-1]}", who(p)))
        assert [name for name, _ in seen] == ["at rest", *[x for name in states for x in (name, f"after {name}")]]
        at = [name for name, _ in rest].index("delay") + 1
        added = (rest[:at] + [[ADDED, ["L Delay", "R Delay", "Feedback"]]] + rest[at:] + [[None, []]])[:8]
        for name, places in seen:
            assert places == (added if name == "a long name added" else rest), name
        page.close()


# --------------------------------------------------------------------------- #
# HELDSLOT: a dial held while the chain changes elsewhere
# --------------------------------------------------------------------------- #

def shown(p):
    """The plugins in the rack's places, in order, blank plates left out."""
    return p.evaluate("() => [...document.querySelectorAll('.desk-rack .desk-unit:not([data-unit=\"\"])')]"
                      ".map((e) => e.dataset.unit)")


def mark_places(p):
    """Each place's parts marked: a place drawn again loses its mark."""
    p.evaluate("() => document.querySelectorAll('.desk-rack .desk-unit').forEach((e) => "
               "{ for (const c of e.children) c.__kept = true; })")


def places_kept(p):
    return p.evaluate("() => [...document.querySelectorAll('.desk-rack .desk-unit')]"
                      ".every((e) => [...e.children].every((c) => c.__kept === true))")


def hold(p, label):
    """The dial `label` pressed and turned a little, and held."""
    b = box(p.locator(f'.desk-dial[aria-label="{label}"]'))
    x, y = b["x"] + b["width"] / 2, b["y"] + b["height"] / 2
    p.mouse.move(x, y)
    p.mouse.down()
    p.mouse.move(x, y - 16, steps=4)
    return x, y


ELSEWHERE = {
    "added ahead": (("/live/add", {"track": "board", "uri": GXTS9, "name": "grit", "after": "overdrive"}),
                    ["overdrive", "grit", "octave", "delay"]),
    "moved ahead": (("/live/move", {"processor": "delay", "direction": "up"}), ["overdrive", "delay", "octave"]),
    "removed ahead": (("/live/remove", {"processor": "octave"}), ["overdrive", "delay"]),
    "added behind": (("/live/add", {"track": "board", "uri": GXTS9, "name": "grit", "after": "delay"}),
                     ["overdrive", "octave", "delay", "grit"]),
}


@pytest.mark.parametrize("change", list(ELSEWHERE))
def test_a_held_dial_keeps_the_rack_as_drawn_until_let_go_and_then_draws_the_chain_as_it_is(browser, change):
    """The owner's A (5 Dec 2026): "nothing moves" first. Held, the rack is
    as it was drawn, every place untouched, nothing drawn twice and nothing
    dropped, and the held dial's turns go on going to its plugin (by name,
    never by place). Let go, the chain as it now is. On master a change
    that moved the held plugin's place drew one plugin twice and dropped
    another (delay, delay with octave missing)."""
    (path, body), after = ELSEWHERE[change]
    with Served(library=fixture_library) as s:
        page = desk_page(browser, s)
        p = page.page
        until(lambda: shown(p) == ["overdrive", "octave", "delay"])
        expect(dial_names(p, "overdrive")).to_have_text(PROFILED)
        mark_places(p)
        x, y = hold(p, "delay Feedback")
        until(lambda: s.rig.writes() and s.rig.writes()[-1][:3] == ("set_parameter", "delay", "Feedback"))
        status, answer = agent_client.ask(s.url, "POST", path, body)
        assert status == 200, answer
        p.wait_for_timeout(2500)  # two polls and more, the dial still held
        assert shown(p) == ["overdrive", "octave", "delay"], "as drawn: nothing twice, nothing dropped"
        assert places_kept(p), "no place drawn again under the hand"
        writes = len(s.rig.writes())
        p.mouse.move(x, y - 48, steps=4)
        until(lambda: len(s.rig.writes()) > writes)
        assert {w[1] for w in s.rig.writes()[writes:]} == {"delay"}, "turned after the change: still the delay"
        p.mouse.up()
        until(lambda: shown(p) == after)
        expect(p.locator('.desk-unit[data-unit="delay"] .desk-dial[aria-label="delay Feedback"]')).to_be_visible()
        page.close()


def test_a_held_dials_plugin_removed_elsewhere_is_sent_nothing_and_said_once_let_go(browser):
    """The plugin whose dial is held is removed elsewhere: its place stays
    as drawn while held, a turn sends nothing (on master each was sent, for
    the agent to refuse), and let go, the rack is the chain as it is and
    the line says "Removed elsewhere", the detail in its title."""
    with Served(library=fixture_library) as s:
        page = desk_page(browser, s)
        p = page.page
        until(lambda: shown(p) == ["overdrive", "octave", "delay"])
        expect(dial_names(p, "overdrive")).to_have_text(PROFILED)
        sent = posts(p)
        x, y = hold(p, "delay Feedback")
        until(lambda: s.rig.writes() and s.rig.writes()[-1][:2] == ("set_parameter", "delay"))
        p.wait_for_timeout(500)  # the turn's last send landed
        status, answer = agent_client.ask(s.url, "POST", "/live/remove", {"processor": "delay"})
        assert status == 200, answer
        p.wait_for_timeout(2500)  # two polls and more: the page has read the chain without it
        assert shown(p) == ["overdrive", "octave", "delay"], "as drawn while held"
        before = len(sent)
        p.mouse.move(x, y - 64, steps=6)
        p.wait_for_timeout(800)
        assert sent[before:] == [], "nothing sent to a plugin that has gone"
        p.mouse.up()
        until(lambda: shown(p) == ["overdrive", "octave"])
        expect(p.locator(".desk-msg-text")).to_have_text("Removed elsewhere")
        expect(p.locator(".desk-msg")).to_have_attribute("title", re.compile(r"delay was removed elsewhere while its dial was held"))
        page.close()
