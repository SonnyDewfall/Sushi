"""A rack unit's keys and ears on the desk (`#desk`, the UI plan of 2 Dec
2026, its pull request 6; #280's points 2 and 4, and the owner's two
changes of 2 Dec: the pedal key's icon a gear, and a plugin moved by
dragging its unit's ears in place of Move keys).

Three parts, as test_ui_desk_rack.py is laid out. First rig.js's decisions
(`R.deskUnitKeys`, and the drag's: where a drop lands, how the others make
room, the steps it sends, the chain it leaves, the frame's scroll) and the
Play rule's rows they ask, imported into a bare page. Then the rack in
Chromium at 1280x800 against a real agent over the stand-in rig
(`ui_fake`), with its pedals where a test needs them: where the keys and
ears sit, the pedal key the light's size, the freed room empty; a drag
sending what the old rack's Move sends, and one Undo taking it back; the
keyboard on an ear; a drag let go by Escape or dropped outside; a drop
below the last plugin; scrolling past eight; the focus following; Remove on
a plugin on and off, live again at once after Undo; the pedal's two states
and its popover, which is the old row's panel, and how the keyboard leaves
it; all held in Play and live in Edit; and a refusal marked on its key or
ear. Last, `assert_holds`, strict defaults, through Play, a plugin moved by
drag, a plugin removed and put back by Undo, the pedal's popover open, and
a pedal assigned.

Not here: the real rig, a pedal pressed on a real board, a touch screen
(the drag is pointer events, driven here by the mouse).
"""

from __future__ import annotations

import re

import pytest
import yaml

pytest.importorskip("aiohttp")

from layout_hold import assert_holds  # noqa: E402
from test_ui import Page, blank, browser, expect, rigjs, served  # noqa: E402,F401
from test_ui_desk import LONG_ARM_MS, desk_page, until  # noqa: E402
from test_ui_desk_rack import PROFILED, RACK, boxes, dial_names, held, rack_drawn, watched, who  # noqa: E402
from ui_fake import Served, harder_rig  # noqa: E402

# --------------------------------------------------------------------------- #
# rig.js: the decisions
# --------------------------------------------------------------------------- #

CHAIN = {"name": "board", "units": [{"name": "overdrive"}, {"name": "octave"}, {"name": "delay"}]}


def keys(page, index, track=CHAIN, **opts):
    return rigjs(page, "return R.deskUnitKeys(arg.track, arg.index, arg.opts);",
                 {"track": track, "index": index, "opts": opts})


def test_the_keys_and_ears_of_a_unit_in_edit(blank):
    k = keys(blank, 1, pedal={"shown": True, "on": []})
    assert k["ear"] == {"held": None, "up": True, "down": True, "label": "Move octave",
                        "title": "Drag to move, or ArrowUp and ArrowDown. Undo puts it back."}
    assert k["remove"] == {"held": None, "off": False, "busy": False, "label": "Remove octave",
                           "title": "Remove octave from board, on or off. Undo puts it back."}
    assert k["pedal"] == {"held": None, "off": False, "lit": False, "label": "Pedal for octave: none",
                          "title": "No pedal on octave. Press to assign one."}
    assert "up" not in k and "down" not in k, "the Move keys are gone"


def test_an_ears_title_says_why_at_a_chains_end(blank):
    first, last = keys(blank, 0)["ear"], keys(blank, 2)["ear"]
    assert not first["up"] and first["down"]
    assert first["title"] == "Drag to move, or ArrowUp and ArrowDown. Undo puts it back.\n" \
                             "overdrive is first in board: it cannot go up."
    assert last["up"] and not last["down"]
    assert last["title"].endswith("\ndelay is last in board: it cannot go down.")
    alone = keys(blank, 0, {"name": "vocal", "units": [{"name": "vocal_delay"}]})["ear"]
    assert not alone["up"] and not alone["down"]
    assert alone["title"].endswith("\nvocal_delay is alone in vocal: there is nowhere to move it.")


def test_remove_is_on_every_unit_and_says_what_it_does(blank):
    # On or off makes no difference to it (#280.4): it is not asked.
    k = keys(blank, 2)
    assert not k["remove"]["off"] and k["remove"]["label"] == "Remove delay"
    busy = keys(blank, 2, removing=True)["remove"]
    assert busy["busy"] and busy["title"] == "Removing delay…"
    rigs_own = keys(blank, 2, removable=False)["remove"]
    assert rigs_own["off"] and "cannot be removed" in rigs_own["title"]


def test_the_pedal_is_lit_while_a_control_is_on_it(blank):
    on = keys(blank, 0, pedal={"shown": True, "on": ["a", "pedal"]})["pedal"]
    assert on["lit"] and not on["off"]
    assert on["label"] == "Pedal for overdrive: A, pedal"
    assert on["title"] == "A, pedal on overdrive. Press to change it."
    # A rig with no board: in its place, unlit, saying why.
    none = keys(blank, 0, pedal={"shown": False, "on": []})["pedal"]
    assert none["off"] and not none["lit"] and none["title"] == "No pedal board on this rig."
    assert keys(blank, 0)["pedal"]["off"]


def test_in_play_the_ears_remove_and_the_pedal_are_held_by_the_one_rule(blank):
    k = keys(blank, 1, locked=True, pedal={"shown": True, "on": ["a"]})
    for which, why in (("ear", "moving a plugin"), ("remove", "removing a plugin"), ("pedal", "assigning a pedal")):
        assert k[which]["held"]["text"] == "Edit first", which
        assert k[which]["held"]["title"].startswith(f"Held in Play: {why}"), which
    assert k["ear"]["title"] == "Drag to move.\n" + k["ear"]["held"]["title"]
    assert k["remove"]["title"] == k["remove"]["held"]["title"]
    # The pedal still says what is on it, then why it is held; and it is
    # still lit, so assigned and not are told apart in Play too.
    assert k["pedal"]["title"].startswith("A on octave.\nHeld in Play: assigning a pedal")
    assert k["pedal"]["lit"]
    # The rule's rows for them, and the lock's: each is in both.
    rule = rigjs(blank, """return ['move', 'remove', 'pedal'].map((op) =>
        [R.playRule(op), R.playHeld(false, op), R.LOCK_OPS.includes(op), R.lockRefusal(true, op) !== null]);""")
    assert rule == [["held", None, True, True]] * 3


def test_where_a_drop_lands(blank):
    # From the third of three, 64 px a place: half a place or more is a place.
    got = rigjs(blank, """return [[2, 0], [2, -31], [2, -32], [2, -64], [2, -128], [2, -500], [0, 200], [0, 500],
        [1, 40], [2, null]].map(([from, dy]) => R.deskDropIndex(from, dy, 64, 3));""")
    assert got == [2, 2, 1, 1, 0, 0, 2, 2, 2, 2]
    # Below the last plugin, among blank plates: last (count is the plugins).
    assert rigjs(blank, "return R.deskDropIndex(0, 64 * 6, 64, 3);") == 2
    assert rigjs(blank, "return [R.deskDropIndex(0, 99, 64, 0), R.deskDropIndex(1, 99, 0, 3)];") == [0, 1]


def test_the_others_make_room_for_the_one_dragged(blank):
    # Dragged from 1 to 3: 2 and 3 go up a place; dragged from 3 to 1, 1 and
    # 2 go down one; the rest stay, and so do all when it is where it was.
    down = rigjs(blank, "return [0, 1, 2, 3, 4].map((i) => R.deskMakeRoom(i, 1, 3, 64));")
    up = rigjs(blank, "return [0, 1, 2, 3, 4].map((i) => R.deskMakeRoom(i, 3, 1, 64));")
    still = rigjs(blank, "return [0, 1, 2].map((i) => R.deskMakeRoom(i, 1, 1, 64));")
    assert down == [0, 0, -64, -64, 0]
    assert up == [0, 64, 64, 0, 0]
    assert still == [0, 0, 0]


def test_a_drop_sends_the_old_racks_steps_and_leaves_the_chain_it_asked_for(blank):
    got = rigjs(blank, """return [R.deskMoveSteps(2, 0), R.deskMoveSteps(0, 2), R.deskMoveSteps(1, 1), R.deskMoveSteps(null, 1),
        R.chainAfterDrop(['a', 'b', 'c'], 2, 0), R.chainAfterDrop(['a', 'b', 'c'], 0, 2), R.chainAfterDrop(['a', 'b', 'c'], 1, 1),
        R.chainAfterDrop(['a', 'b'], 5, 0)];""")
    assert got[:4] == [{"direction": "up", "count": 2}, {"direction": "down", "count": 2},
                       {"direction": None, "count": 0}, {"direction": None, "count": 0}]
    assert got[4:] == [["c", "a", "b"], ["b", "c", "a"], ["a", "b", "c"], ["a", "b"]]


def test_while_a_drop_sends_the_desks_undo_is_held_saying_why(blank):
    got = rigjs(blank, "return R.deskUndoMoving('delay');")
    assert got == {"label": "Undo", "disabled": True, "armed": False, "tell": None,
                   "title": "Moving delay\u2026\nUndo waits until the move is done."}


def test_near_the_frames_edges_a_drag_scrolls_it(blank):
    # A frame from 100 to 600: within 40 px of an edge, or past it, faster
    # the nearer, up to 12 px a frame; elsewhere, nothing.
    got = rigjs(blank, "return [350, 141, 140, 120, 100, 50, 459, 460, 580, 600, 700, null].map((y) => R.deskDragScroll(y, 100, 600));")
    assert got == [0, 0, 0, -6, -12, -12, 0, 0, 6, 12, 12, 0]


# --------------------------------------------------------------------------- #
# The keys and ears on the screen
# --------------------------------------------------------------------------- #

KEY = {"remove": ".desk-remove", "pedal": ".desk-pedal"}
PITCH = 64  # a unit and the gap under it


def key(p, unit, which):
    return p.locator(f'.desk-unit[data-unit="{unit}"] {KEY[which]}')


def ear(p, unit, side="left"):
    return p.locator(f'.desk-unit[data-unit="{unit}"] .desk-handle-{side}')


def drag(p, handle, dy, dx=0, release=True, steps=12):
    """Press `handle`'s middle, go `dy` down (up negative) and `dx` across,
    and let go where `release`."""
    b = handle.bounding_box()
    x, y = b["x"] + b["width"] / 2, b["y"] + b["height"] / 2
    p.mouse.move(x, y)
    p.mouse.down()
    p.mouse.move(x + dx, y + dy, steps=steps)
    if release:
        p.mouse.up()
    return x, y


def calls(p):
    """Every POST the page makes that changes the rig: its path and body."""
    sent = []
    p.on("request", lambda r: sent.append((r.url.split("/", 3)[3], r.post_data_json))
         if r.method == "POST" and ("/live/" in r.url or "/rig/midi/assign" in r.url or r.url.endswith("/undo")) else None)
    return sent


def plugins(s, track="board"):
    """The plugins on `track` as the stand-in holds them, without the
    compiler's send and return, which are not units."""
    return [n for n in s.rig.chains[track] if not n.endswith(("_send", "_return", "_limiter"))]


def chain_writes(s):
    """What Sushi was told to do to the chains: moves and removes (the old
    rack's page also sets the master's gain as it loads, which is not this)."""
    return [w for w in s.rig.writes() if w[0] in ("move", "remove")]


def midi_of(s):
    return yaml.safe_load((s.save.root / "config" / "rigs" / "electric_board.yaml").read_text()).get("midi")


def desk(browser, s, edit=True):
    page = desk_page(browser, s, unlocked=edit, unlock_ms=LONG_ARM_MS)
    rack_drawn(page.page, ["overdrive", "octave", "delay"])
    expect(dial_names(page.page, "overdrive")).to_have_text(PROFILED)
    return page


def rack(browser, s):
    page = Page(browser, s.url + "/#rack", width=1280, height=800)
    p = page.page
    p.evaluate("() => localStorage.setItem('sushi-rig.locked', 'off')")
    p.evaluate("() => localStorage.setItem('sushi-rig.visualiser', JSON.stringify({ on: false }))")
    p.reload()
    p.wait_for_selector("article.unit")
    return page


def css(locator, prop):
    return locator.evaluate(f"(e) => getComputedStyle(e).{prop}")


def hit(p, x, y):
    """What a press at (x, y) lands on: its class, and its unit's plugin."""
    return p.evaluate("""([x, y]) => { const e = document.elementFromPoint(x, y); const u = e && e.closest('.desk-unit');
        return [e ? e.getAttribute('class') : null, u ? u.dataset.unit || null : null]; }""", [x, y])


def undo_on_desk(p, label):
    button = p.locator(".desk-undo")
    expect(button).to_have_attribute("title", f"Undo {label}")
    button.click()
    expect(p.locator(".desk-msg-text")).to_have_text(f"Undone: {label}")


def test_the_keys_and_ears_sit_where_they_are_kept_the_pedal_the_lights_size(browser):
    with Served(harder_rig()) as s:
        page = desk_page(browser, s)
        p = page.page
        expect(p.locator(".desk-unit .desk-light")).to_have_count(9)
        rooms = boxes(p, ".desk-unit .desk-unit-keys")
        assert {(r["x"], r["width"]) for r in rooms} == {(rooms[0]["x"], 152)}
        lights = boxes(p, ".desk-unit .desk-light")
        # Remove and the pedal where they were beside the Move keys: 52 px and
        # 108 px into the room; the Move keys gone. Their room holds More now
        # (the panel's step), 44 px of it and the gap to Remove: nothing else
        # moved for it (test_ui_desk_panel.py has the key itself).
        assert p.locator(".desk-move, .desk-move-up, .desk-move-down").count() == 0
        for which, at in (("remove", 52), ("pedal", 108)):
            got = boxes(p, f".desk-unit {KEY[which]}")
            assert len(got) == 9, which
            assert {(g["x"], g["width"], g["height"]) for g in got} == {(rooms[0]["x"] + at, 44, 44)}, which
        more = boxes(p, ".desk-unit .desk-more")
        assert len(more) == 9 and {(m["x"], m["width"], m["height"]) for m in more} == {(rooms[0]["x"], 44, 44)}
        assert all(m["width"] >= 44 and m["height"] >= 44 for m in more), "More is at least a thumb, 44 px, each way"
        for room in rooms[:8]:
            assert "desk-more" in hit(p, room["x"] + 22, room["y"] + room["height"] / 2)[0].split()
            assert hit(p, room["x"] + 48, room["y"] + room["height"] / 2)[0] == "desk-unit-keys"
        # The pedal key: the light's diameter, its edge and its shape, beside it.
        pedals = boxes(p, ".desk-unit .desk-pedal")
        for pedal, light in zip(pedals, lights):
            assert (pedal["width"], pedal["height"]) == (light["width"], light["height"]) == (44, 44)
            assert light["x"] - (pedal["x"] + pedal["width"]) == pytest.approx(8, abs=0.5)
            assert pedal["y"] == light["y"]
        pedal, light = p.locator(".desk-unit .desk-pedal").first, p.locator(".desk-unit .desk-light").first
        for prop in ("borderTopWidth", "borderTopColor", "borderTopLeftRadius", "boxShadow", "backgroundColor"):
            assert css(pedal, prop) == css(light, prop), prop
        # Its icon a gear, a ring of teeth and a hub, in the 2 px stroke.
        gear = pedal.locator("svg.desk-gear")
        expect(gear.locator("path")).to_have_count(1)
        expect(gear.locator("circle")).to_have_count(1)
        assert gear.locator("path").get_attribute("d").count("L") == 31
        assert css(gear.locator("path"), "strokeWidth") == "2px" and css(gear.locator("circle"), "strokeWidth") == "2px"
        # The ears: 54 px tall, at both ends of every unit, the left one in
        # the tab order; a press lands on them in the gap beside them too.
        for side in ("left", "right"):
            got = boxes(p, f".desk-unit .desk-handle-{side}")
            assert len(got) == 9 and {(g["width"], g["height"]) for g in got} == {(20, 54)}, side
        left, right = ear(p, "overdrive").bounding_box(), ear(p, "overdrive", "right").bounding_box()
        mid = left["y"] + left["height"] / 2
        on = lambda x, side: hit(p, x, mid)[1] == "overdrive" and f"desk-handle-{side}" in hit(p, x, mid)[0].split()  # noqa: E731
        for dx in (1, 19, 20 + 11):
            assert on(left["x"] + dx, "left"), dx
        assert not on(left["x"] + 20 + 13, "left")
        for dx in (19, 0, -5):
            assert on(right["x"] + dx, "right"), dx
        assert not on(right["x"] - 8, "right")
        expect(ear(p, "overdrive")).to_have_attribute("tabindex", "0")
        assert ear(p, "overdrive", "right").get_attribute("tabindex") is None
        expect(ear(p, "overdrive")).to_have_attribute("title", re.compile("^Drag to move"))
        expect(ear(p, "overdrive", "right")).to_have_attribute("title", re.compile("^Drag to move"))
        # (In Play, as this page is, an ear is not grabbed; Edit's is below.)
        assert css(ear(p, "overdrive"), "cursor") == "default"
        # Labels are icons; the words are in each key's label and title.
        for k in p.locator(".desk-unit-key").all():
            assert k.inner_text().strip() == ""
            assert k.get_attribute("aria-label") and k.get_attribute("title")
        page.close()
    with Served() as s:
        page = desk(browser, s)
        p = page.page
        # A blank plate has no keys, and its ears are not handles.
        expect(p.locator(".desk-unit.desk-blank")).to_have_count(5)
        assert p.locator(".desk-unit.desk-blank .desk-unit-key, .desk-unit.desk-blank .desk-handle").count() == 0
        assert p.locator(".desk-unit.desk-blank [tabindex]").count() == 0
        expect(p.locator(".desk-unit .desk-unit-key")).to_have_count(6)
        expect(p.locator(".desk-unit .desk-handle")).to_have_count(6)
        page.close()


def test_a_drag_sends_what_the_old_racks_move_sends_and_one_undo_puts_it_back(browser):
    """The delay dragged two places up by its ear, against the old rack's
    Move pressed twice: the same POSTs and Sushi calls. The agent keeps the
    run as one step: one Undo puts the chain back."""
    got = {}
    for screen in ("rack", "desk"):
        with Served() as s:
            page = rack(browser, s) if screen == "rack" else desk(browser, s)
            p = page.page
            sent = calls(p)
            if screen == "rack":
                for after in (["overdrive", "delay", "octave"], ["delay", "overdrive", "octave"]):
                    p.get_by_role("button", name="Move delay up", exact=True).click()
                    until(lambda after=after: plugins(s) == after)
            else:
                drag(p, ear(p, "delay"), -2 * PITCH)
                until(lambda: plugins(s) == ["delay", "overdrive", "octave"])
                rack_drawn(p, ["delay", "overdrive", "octave"])
                expect(p.locator(".desk-unit.lifted")).to_have_count(0)
                assert p.locator(".desk-unit").evaluate_all("(us) => us.map((u) => u.style.transform)") == [""] * 8
                expect(ear(p, "delay")).to_be_focused()
                undo_on_desk(p, "move delay")
                until(lambda: plugins(s) == ["overdrive", "octave", "delay"])
                rack_drawn(p, ["overdrive", "octave", "delay"])
            got[screen] = ([c for c in sent if c[0] == "live/move"], [w for w in chain_writes(s)][:2])
            page.close()
    assert got["desk"] == got["rack"]
    assert got["desk"][0] == [("live/move", {"processor": "delay", "direction": "up"})] * 2
    assert got["desk"][1] == [("move", "delay", -1), ("move", "delay", -1)]


def slow_moves(p, ms):
    """Each POST /live/move the page sends goes `ms` late, as to an agent
    slow to answer each step."""
    p.evaluate("""(ms) => { const real = window.fetch;
        window.fetch = async (url, opts) => {
          if (String(url).endsWith("/live/move")) await new Promise((r) => setTimeout(r, ms));
          return real(url, opts); }; }""", ms)


def moves_sent(sent):
    return [c for c in sent if c[0] == "live/move"]


def test_while_a_drops_steps_go_undo_is_held(browser):
    """The second review of #300: Undo pressed between two steps of one
    drop took back the steps landed and, the agent keeping a run as one
    step, the next with them; the last then landed as a new step. While the
    steps go, the desk's Undo is held, its title the busy word, and a press
    sends nothing; once they have, one Undo takes the whole drop back."""
    with Served() as s:
        page = desk(browser, s)
        p = page.page
        sent = calls(p)
        slow_moves(p, 1200)  # under the agent's 2 s for one step (history.py MERGE_S)
        undo = p.locator(".desk-undo")
        drag(p, ear(p, "delay"), -2 * PITCH)
        until(lambda: plugins(s) == ["overdrive", "delay", "octave"])
        expect(undo).to_be_disabled()
        expect(undo).to_have_attribute("title", "Moving delay\u2026\nUndo waits until the move is done.")
        undo.click(force=True)
        until(lambda: plugins(s) == ["delay", "overdrive", "octave"])
        rack_drawn(p, ["delay", "overdrive", "octave"])
        assert [c for c in sent if c[0] == "undo"] == []
        assert moves_sent(sent) == [("live/move", {"processor": "delay", "direction": "up"})] * 2
        expect(undo).to_be_enabled()
        undo_on_desk(p, "move delay")
        until(lambda: plugins(s) == ["overdrive", "octave", "delay"])
        rack_drawn(p, ["overdrive", "octave", "delay"])
        page.close()


def test_a_drop_slower_than_the_steps_timer_holds_till_its_run_ends_and_marks_its_refusal(browser):
    """The second review of #300: the rack held a drop's places for 9 s
    whatever its run, so a slow run was redrawn half-way, and a refusal
    after the hold was let go was not marked on the ear. The hold lasts as
    long as the run does, each step given its time to answer: here two
    steps, each 5.5 s late, the second refused."""
    with Served() as s:
        page = desk(browser, s)
        p = page.page
        sent = calls(p)
        slow_moves(p, 5500)
        n = {"moves": 0}

        def second_refused(route):
            n["moves"] += 1
            if n["moves"] == 2:
                route.fulfill(status=409, json={"ok": False, "code": "refused", "reason": "move refused (test)"})
            else:
                route.continue_()
        p.route("**/live/move", second_refused)
        drag(p, ear(p, "delay"), -2 * PITCH)
        p.wait_for_timeout(10000)
        # Past the 9 s, the second step not yet sent: the unit still lifted
        # where it was dropped, the rack not drawn afresh.
        assert plugins(s) == ["overdrive", "delay", "octave"]
        assert len(moves_sent(sent)) == 1
        expect(p.locator(".desk-unit.lifted")).to_have_count(1)
        assert p.locator('.desk-unit[data-unit="delay"]').evaluate("(u) => u.style.transform") == f"translateY({-2 * PITCH}px)"
        # The second step refused: marked on both ears, and the rack drawn
        # as the chain is, the first step landed.
        for side in ("left", "right"):
            expect(ear(p, "delay", side)).to_have_class(re.compile(r"\bfailed\b"))
            expect(ear(p, "delay", side)).to_have_attribute("title", re.compile(r"\nRefused: move refused \(test\)$"))
        expect(p.locator(".desk-unit.lifted")).to_have_count(0)
        rack_drawn(p, ["overdrive", "delay", "octave"])
        assert n["moves"] == 2
        p.unroute_all(behavior="wait")
        page.close()


def test_a_drop_below_the_last_plugin_puts_it_last(browser):
    with Served() as s:
        page = desk(browser, s)
        p = page.page
        sent = calls(p)
        drag(p, ear(p, "overdrive"), 5 * PITCH)
        until(lambda: plugins(s) == ["octave", "delay", "overdrive"])
        rack_drawn(p, ["octave", "delay", "overdrive"])
        assert sent == [("live/move", {"processor": "overdrive", "direction": "down"})] * 2
        page.close()


def test_while_dragged_the_unit_lifts_and_the_others_make_room(browser):
    with Served() as s:
        page = desk(browser, s)
        p = page.page
        sent = calls(p)
        drag(p, ear(p, "overdrive", "right"), 2 * PITCH, release=False)
        unit = p.locator('.desk-unit[data-unit="overdrive"]')
        expect(unit).to_have_class(re.compile(r"\blifted\b"))
        p.wait_for_timeout(300)
        shifts = p.locator(".desk-unit").evaluate_all("(us) => us.map((u) => u.style.transform)")
        assert shifts[:3] == [f"translateY({2 * PITCH}px)", f"translateY(-{PITCH}px)", f"translateY(-{PITCH}px)"]
        assert shifts[3:] == [""] * 5
        p.mouse.up()
        until(lambda: plugins(s) == ["octave", "delay", "overdrive"])
        rack_drawn(p, ["octave", "delay", "overdrive"])
        assert [b for _, b in sent] == [{"processor": "overdrive", "direction": "down"}] * 2
        page.close()


def test_escape_or_a_drop_outside_the_rack_sends_nothing(browser):
    with Served() as s:
        page = desk(browser, s)
        p = page.page
        sent = calls(p)
        drag(p, ear(p, "delay"), -2 * PITCH, release=False)
        expect(p.locator('.desk-unit[data-unit="delay"]')).to_have_class(re.compile(r"\blifted\b"))
        p.keyboard.press("Escape")
        expect(p.locator(".desk-unit.lifted")).to_have_count(0)
        p.mouse.up()
        # Dropped over the mix, outside the rack's frame.
        frame = p.locator(".desk-rack-frame").bounding_box()
        x, _ = drag(p, ear(p, "delay"), -2 * PITCH, release=False)
        p.mouse.move(frame["x"] + frame["width"] + 60, frame["y"] + 40, steps=6)
        p.mouse.up()
        expect(p.locator(".desk-unit.lifted")).to_have_count(0)
        # A press with no drag moves nothing either.
        e = ear(p, "delay").bounding_box()
        p.mouse.click(e["x"] + e["width"] / 2, e["y"] + e["height"] / 2)
        p.wait_for_timeout(800)
        assert sent == [] and plugins(s) == ["overdrive", "octave", "delay"]
        assert p.locator(".desk-unit").evaluate_all("(us) => us.map((u) => u.style.transform)") == [""] * 8
        rack_drawn(p, ["overdrive", "octave", "delay"])
        page.close()


def test_the_keyboard_on_an_ear_moves_it_and_the_focus_follows(browser):
    """ArrowUp and ArrowDown on a focused ear: a place each, the focus going
    with the plugin, so the next press moves it again; at the top, a press
    sends nothing, and the ear's title says why."""
    with Served() as s:
        page = desk(browser, s)
        p = page.page
        sent = calls(p)
        ear(p, "delay").focus()
        p.keyboard.press("ArrowUp")
        until(lambda: plugins(s) == ["overdrive", "delay", "octave"])
        rack_drawn(p, ["overdrive", "delay", "octave"])
        expect(p.locator('.desk-unit[data-slot="1"][data-unit="delay"] .desk-handle-left')).to_be_focused()
        p.keyboard.press("ArrowUp")
        until(lambda: plugins(s) == ["delay", "overdrive", "octave"])
        rack_drawn(p, ["delay", "overdrive", "octave"])
        first = p.locator('.desk-unit[data-slot="0"][data-unit="delay"] .desk-handle-left')
        expect(first).to_be_focused()
        expect(first).to_have_attribute("title", re.compile(r"\ndelay is first in board: it cannot go up\.$"))
        p.keyboard.press("ArrowUp")
        p.wait_for_timeout(800)
        assert [b for _, b in sent] == [{"processor": "delay", "direction": "up"}] * 2
        assert plugins(s) == ["delay", "overdrive", "octave"]
        p.keyboard.press("ArrowDown")
        until(lambda: plugins(s) == ["overdrive", "delay", "octave"])
        expect(p.locator('.desk-unit[data-slot="1"][data-unit="delay"] .desk-handle-left')).to_be_focused()
        page.close()


def test_past_eight_a_drag_near_the_frames_foot_scrolls_it(browser):
    """Nine plugins: the first dragged down to the frame's foot and held
    there scrolls the frame; dropped there, it goes last, and one Undo puts
    it back."""
    with Served(harder_rig()) as s:
        page = desk_page(browser, s, unlocked=True, unlock_ms=LONG_ARM_MS)
        p = page.page
        expect(p.locator(".desk-unit .desk-light")).to_have_count(9)
        before = plugins(s)
        first = before[0]
        frame = p.locator(".desk-rack-frame")
        f = frame.bounding_box()
        assert frame.evaluate("(e) => e.scrollTop") == 0
        x, y = drag(p, ear(p, first), 0, release=False, steps=1)
        p.mouse.move(x, y + 20, steps=4)
        p.mouse.move(x, f["y"] + f["height"] - 6, steps=12)
        until(lambda: frame.evaluate("(e) => e.scrollTop") >= frame.evaluate("(e) => e.scrollHeight - e.clientHeight") - 1)
        assert frame.evaluate("(e) => e.scrollTop") > 0
        p.mouse.up()
        until(lambda: plugins(s) == before[1:] + [first])
        expect(p.locator(".desk-unit").nth(8)).to_have_attribute("data-unit", first)
        undo_on_desk(p, f"move {first}")
        until(lambda: plugins(s) == before)
        page.close()


def test_remove_sends_what_the_old_racks_remove_sends(browser):
    got = {}
    for screen in ("rack", "desk"):
        with Served() as s:
            page = rack(browser, s) if screen == "rack" else desk(browser, s)
            p = page.page
            sent = calls(p)
            if screen == "rack":
                unit = p.locator('.unit[data-unit="delay"]')
                unit.get_by_role("button", name="delay", exact=True).click()
                unit.get_by_role("button", name="Remove delay", exact=True).click()
            else:
                key(p, "delay", "remove").click()
            until(lambda: "delay" not in plugins(s))
            got[screen] = (list(sent), chain_writes(s))
            page.close()
    assert got["desk"] == got["rack"]
    assert got["desk"][0] == [("live/remove", {"processor": "delay"})]
    assert got["desk"][1] == [("remove", "delay")]


@pytest.mark.parametrize("name, bypassed", [("delay", False), ("octave", True)])
def test_remove_works_on_a_plugin_on_or_off_and_one_undo_puts_it_back(browser, served, name, bypassed):
    """#280.4: Remove is there whether the plugin is on or off, sends at one
    press, and the one Undo brings it back as it was, its Remove live again
    at once (the review of #300: it was dead for five seconds)."""
    s = served
    page = desk(browser, s)
    p = page.page
    assert s.rig.bypassed[name] is bypassed
    expect(p.locator(f'.desk-unit[data-unit="{name}"]')).to_have_attribute("data-on", str(not bypassed).lower())
    remove = key(p, name, "remove")
    expect(remove).to_be_visible()
    expect(remove).not_to_have_attribute("aria-disabled", "true")
    remove.click()
    until(lambda: name not in plugins(s))
    expect(p.locator(f'.desk-unit[data-unit="{name}"]')).to_have_count(0)
    rack_drawn(p, [n for n in ["overdrive", "octave", "delay"] if n != name])
    undo_on_desk(p, f"remove {name}")
    until(lambda: plugins(s) == ["overdrive", "octave", "delay"])
    rack_drawn(p, ["overdrive", "octave", "delay"])
    assert s.rig.bypassed[name] is bypassed
    expect(p.locator(f'.desk-unit[data-unit="{name}"]')).to_have_attribute("data-on", str(not bypassed).lower())
    # Live again at once, not after a wait: Playwright's click would wait
    # out an aria-disabled key, so it is looked at first, briefly.
    expect(key(p, name, "remove")).not_to_have_attribute("aria-disabled", "true", timeout=800)
    key(p, name, "remove").click()
    until(lambda: name not in plugins(s), timeout=1.5)
    page.close()


def test_removing_a_channels_last_plugin_leaves_blank_plates_and_undo_puts_it_back(browser):
    with Served() as s:
        page = desk(browser, s)
        p = page.page
        p.locator('.desk-tab[data-tab="vocal"]').click()
        rack_drawn(p, ["vocal_delay"])
        expect(ear(p, "vocal_delay")).to_have_attribute("title", re.compile("there is nowhere to move it"))
        key(p, "vocal_delay", "remove").click()
        until(lambda: plugins(s, "vocal") == [])
        expect(p.locator(".desk-unit.desk-blank")).to_have_count(8)
        # The channel's tab stays, open, with nothing on it.
        expect(p.locator('.desk-tab[data-tab="vocal"]')).to_have_attribute("aria-selected", "true")
        undo_on_desk(p, "remove vocal_delay")
        until(lambda: plugins(s, "vocal") == ["vocal_delay"])
        rack_drawn(p, ["vocal_delay"])
        page.close()


def pedal_lit_colour(p):
    """The colour of a lit light's LED, which a lit pedal key's gear shares."""
    return p.evaluate("""() => { const led = [...document.querySelectorAll('.desk-light.on .desk-light-led')][0];
        return getComputedStyle(led).backgroundColor; }""")


def test_the_pedal_key_opens_the_old_rows_panel_and_assigns_as_it_does(browser):
    """#280.2: unassigned, the gear is grey and unlit; assigned, lit in the
    light's colour, its control in the label and title. A press opens the old
    row's panel in a popover over the rack; a choice there sends what the old
    row's select sends, writes the same rig file, and the popover closes
    with the focus back on the key."""
    got = {}
    for screen in ("rack", "desk"):
        with Served(save=True, pedals=True) as s:
            page = rack(browser, s) if screen == "rack" else desk(browser, s)
            p = page.page
            sent = calls(p)
            if screen == "rack":
                p.locator('.pedal-badge[aria-label^="Pedal for overdrive:"]').click()
                panel = p.get_by_role("group", name="Pedal for overdrive")
                panel.get_by_label("overdrive on/off").select_option("a")
                until(lambda: midi_of(s) is not None)
                # The agent's answer, before the board is pressed: the file is
                # written before the bindings follow it.
                expect(p.locator(".activity .pedal-result")).to_contain_text("Assigned A: board/overdrive on/off")
            else:
                pedal = key(p, "overdrive", "pedal")
                expect(pedal).to_have_attribute("aria-label", "Pedal for overdrive: none")
                expect(pedal).to_have_attribute("title", "No pedal on overdrive. Press to assign one.")
                expect(pedal).not_to_have_class(re.compile(r"\blit\b"))
                expect(pedal).to_have_attribute("aria-expanded", "false")
                unlit = css(pedal, "color")
                assert unlit != pedal_lit_colour(p)
                # The page's own rows do not move for it: the unit's box.
                unit_box = p.locator('.desk-unit[data-unit="overdrive"]').bounding_box()
                pedal.click()
                pop = p.locator(".desk-pedal-pop")
                expect(pop).to_be_visible()
                expect(pedal).to_have_attribute("aria-expanded", "true")
                panel = pop.get_by_role("group", name="Pedal for overdrive")
                expect(panel).to_be_visible()
                assert p.locator(f"#{pedal.get_attribute('aria-controls')} .pedal-panel").count() == 1
                onoff = panel.get_by_label("overdrive on/off")
                expect(onoff).to_be_focused()
                expect(onoff.locator("option")).to_have_text(["none", "A", "B", "C · Next", "D · Mute all", "toe"])
                # Anchored at the key: its right edge, under the unit.
                b, k = pop.bounding_box(), pedal.bounding_box()
                assert b["x"] + b["width"] == pytest.approx(k["x"] + k["width"], abs=0.5)
                assert b["y"] == pytest.approx(unit_box["y"] + unit_box["height"] + 4, abs=0.5)
                assert p.locator('.desk-unit[data-unit="overdrive"]').bounding_box() == unit_box
                onoff.select_option("a")
                until(lambda: midi_of(s) is not None)
                expect(pop).to_be_hidden()
                expect(pedal).to_have_class(re.compile(r"\blit\b"))
                expect(pedal).to_have_attribute("aria-label", "Pedal for overdrive: A")
                expect(pedal).to_have_attribute("title", "A on overdrive. Press to change it.")
                expect(pedal).to_be_focused()
                assert css(pedal, "color") == pedal_lit_colour(p)
                expect(p.locator(".desk-msg-text")).to_have_text("Assigned A: board/overdrive on/off")
                expect(p.locator(".desk-msg")).to_have_attribute("title", re.compile(re.escape("It plays now.")))
            got[screen] = ([c for c in sent if c[0] == "rig/midi/assign"], midi_of(s))
            # It plays: the switch now turns the overdrive off.
            s.pedals.press("a")
            until(lambda: s.rig.bypassed["overdrive"] is True)
            page.close()
    assert got["desk"] == got["rack"]
    assert got["desk"][1] == {"controller": "fbv", "controls": [{"control": "a", "bypass": "board/overdrive"}]}
    assert len(got["desk"][0]) == 1


def test_the_popover_closes_by_its_key_escape_and_a_press_outside(browser):
    with Served(save=True, pedals=True) as s:
        page = desk(browser, s)
        p = page.page
        pedal, pop = key(p, "delay", "pedal"), p.locator(".desk-pedal-pop")
        pedal.click()
        expect(pop).to_be_visible()
        pedal.click()
        expect(pop).to_be_hidden()
        expect(pedal).to_have_attribute("aria-expanded", "false")
        pedal.click()
        expect(pop.get_by_label("delay on/off")).to_be_focused()
        p.keyboard.press("Escape")
        expect(pop).to_be_hidden()
        expect(pedal).to_be_focused()
        pedal.click()
        expect(pop).to_be_visible()
        # A press outside, on the Load plate's legend (the Rig plate's name
        # was the place pressed until it became a key: it opens the library,
        # pull request 10; then the Load plate's figure, until its well
        # became Help's opener, pull request 12's third part). Nothing opens.
        p.locator(".desk-load .desk-legend").click()
        expect(pop).to_be_hidden()
        expect(p.locator("#desk-panel")).to_be_hidden()
        # Another unit's key: that unit's panel, in one press.
        pedal.click()
        key(p, "overdrive", "pedal").click()
        expect(pop.get_by_role("group", name="Pedal for overdrive")).to_be_visible()
        expect(key(p, "delay", "pedal")).to_have_attribute("aria-expanded", "false")
        # Play closes it, as Play holds the key.
        p.locator(".desk-play").click()
        expect(pop).to_be_hidden()
        assert midi_of(s) is None
        page.close()


def test_the_keyboard_never_leaves_the_popover_open_behind_it(browser):
    """The review of #300: the popover is drawn after the rack's frame, and
    closed only by a press or Escape, so Tab took the focus out of it with
    the popover left open, and Shift+Tab from its first control landed on
    the last unit's keys. Shift+Tab from its first control goes back to its
    key, the popover still open; Tab from its last goes on to the unit's
    light, and closes it; the focus going anywhere else closes it too."""
    with Served(save=True, pedals=True) as s:
        page = desk(browser, s)
        p = page.page
        pedal, pop = key(p, "octave", "pedal"), p.locator(".desk-pedal-pop")
        pedal.click()
        first = pop.get_by_label("octave on/off")
        expect(first).to_be_focused()
        p.keyboard.press("Shift+Tab")
        expect(pedal).to_be_focused()
        expect(pop).to_be_visible()
        p.keyboard.press("Tab")
        expect(pop).to_be_hidden()
        expect(p.locator('.desk-unit[data-unit="octave"] .desk-light')).to_be_focused()
        # Tab through it: its last control, then on to the light, closed.
        pedal.click()
        expect(first).to_be_focused()
        p.keyboard.press("Tab")
        expect(pop.get_by_label("octave pedal sweeps")).to_be_focused()
        p.keyboard.press("Tab")
        expect(pop.get_by_label("octave wah sweeps")).to_be_focused()
        expect(pop).to_be_visible()
        p.keyboard.press("Tab")
        expect(p.locator('.desk-unit[data-unit="octave"] .desk-light')).to_be_focused()
        expect(pop).to_be_hidden()
        # The focus sent elsewhere (here, the board's tab): it closes.
        pedal.click()
        expect(first).to_be_focused()
        p.locator('.desk-tab[data-tab="board"]').focus()
        expect(pop).to_be_hidden()
        expect(pedal).to_have_attribute("aria-expanded", "false")
        assert midi_of(s) is None
        page.close()


def test_a_panel_opened_on_one_screen_does_not_open_on_the_next(browser):
    """The review of #300: which panel is open is shared by the desk and the
    rack, so one opened on the desk was open on the rack, and back."""
    with Served(save=True, pedals=True) as s:
        page = desk(browser, s)
        p = page.page
        key(p, "overdrive", "pedal").click()
        expect(p.locator(".desk-pedal-pop")).to_be_visible()
        p.evaluate("() => { location.hash = '#rack'; }")
        p.wait_for_selector(".pedal-badge")
        expect(p.locator(".pedal-panel")).to_have_count(0)
        p.evaluate("() => { location.hash = '#desk'; }")
        rack_drawn(p, ["overdrive", "octave", "delay"])
        expect(p.locator(".desk-pedal-pop")).to_be_hidden()
        expect(key(p, "overdrive", "pedal")).to_have_attribute("aria-expanded", "false")
        # And the rack's own, the other way.
        p.evaluate("() => { location.hash = '#rack'; }")
        p.locator('.pedal-badge[aria-label^="Pedal for overdrive:"]').click()
        expect(p.get_by_role("group", name="Pedal for overdrive")).to_be_visible()
        p.evaluate("() => { location.hash = '#desk'; }")
        rack_drawn(p, ["overdrive", "octave", "delay"])
        p.wait_for_timeout(1200)
        expect(p.locator(".desk-pedal-pop")).to_be_hidden()
        page.close()


def test_in_play_the_ears_remove_and_the_pedal_are_held_and_in_edit_they_work(browser):
    """In Play each stays where it is, unlit, aria-disabled and still
    pressable: a press, a drag or an arrow key sends nothing and the line
    says "Edit first", the why in its title; an ear is not grabbed. In Edit
    the same work."""
    with Served(save=True, pedals=True) as s:
        page = desk(browser, s, edit=False)
        p = page.page
        expect(p.locator(".desk-play")).to_have_class(re.compile(r"\blit\b"))
        sent = calls(p)
        whys = {"remove": "removing a plugin", "pedal": "assigning a pedal"}
        for which, why in whys.items():
            k = key(p, "octave", which)
            expect(k).to_have_class(re.compile(r"\bheld\b"))
            expect(k).to_have_attribute("aria-disabled", "true")
            expect(k).to_have_attribute("title", re.compile(f"Held in Play: {why} .*Edit to change it"))
            assert css(k, "opacity") == "0.45"
            k.click(force=True)
            expect(p.locator(".desk-msg-text")).to_have_text("Edit first")
            expect(p.locator(".desk-msg")).to_have_attribute("title", re.compile(f"Held in Play: {why}"))
        for side in ("left", "right"):
            e = ear(p, "octave", side)
            expect(e).to_have_class(re.compile(r"\bheld\b"))
            expect(e).to_have_attribute("aria-disabled", "true")
            expect(e).to_have_attribute("title", re.compile("^Drag to move.\nHeld in Play: moving a plugin"))
            assert css(e, "cursor") == "default"
        p.locator(".desk-msg-text").evaluate("(e) => { e.textContent = ''; }")
        drag(p, ear(p, "octave"), -PITCH, release=False)
        expect(p.locator(".desk-msg-text")).to_have_text("Edit first")
        assert p.locator(".desk-unit.lifted").count() == 0
        assert p.locator(".desk-unit").evaluate_all("(us) => us.map((u) => u.style.transform)") == [""] * 8
        p.mouse.up()
        ear(p, "delay").focus()
        p.keyboard.press("ArrowUp")
        expect(p.locator(".desk-msg-text")).to_have_text("Edit first")
        expect(p.locator(".desk-pedal-pop")).to_be_hidden()
        p.wait_for_timeout(800)
        assert sent == [] and plugins(s) == ["overdrive", "octave", "delay"] and midi_of(s) is None
        # Every unit's, held alike: two ears, More, Remove and the pedal each.
        expect(p.locator(".desk-unit .held")).to_have_count(15)
        expect(p.locator(".desk-unit .desk-more.held")).to_have_count(3)
        # Edit: the same, live.
        p.locator(".desk-edit").click()
        p.locator(".desk-edit").click()
        expect(p.locator(".desk-edit")).to_have_class(re.compile(r"\blit\b"))
        expect(p.locator(".desk-unit .held")).to_have_count(0)
        assert css(ear(p, "octave"), "cursor") == "grab"
        drag(p, ear(p, "octave"), -PITCH)
        until(lambda: plugins(s) == ["octave", "overdrive", "delay"])
        key(p, "octave", "pedal").click()
        expect(p.locator(".desk-pedal-pop").get_by_role("group", name="Pedal for octave")).to_be_visible()
        p.keyboard.press("Escape")
        key(p, "octave", "remove").click()
        until(lambda: "octave" not in plugins(s))
        assert [path for path, _ in sent] == ["live/move", "live/remove"]
        page.close()


def test_tab_from_the_popover_passes_a_light_that_cannot_take_the_focus(browser):
    """The second review of #300: where Sushi does not say whether a plugin
    is on, its light is disabled, and cannot take the focus; Tab from the
    popover's last control was sent there, so went nowhere, the popover left
    open. It goes on to the next that can, the next unit's ear, and the
    popover closes."""
    with Served(save=True, pedals=True) as s:
        s.rig.bypassed["octave"] = None
        page = desk(browser, s)
        p = page.page
        expect(p.locator('.desk-unit[data-unit="octave"] .desk-light')).to_be_disabled()
        pedal, pop = key(p, "octave", "pedal"), p.locator(".desk-pedal-pop")
        pedal.click()
        expect(pop.get_by_label("octave on/off")).to_be_focused()
        p.keyboard.press("Tab")
        expect(pop.get_by_label("octave pedal sweeps")).to_be_focused()
        p.keyboard.press("Tab")
        expect(pop.get_by_label("octave wah sweeps")).to_be_focused()
        p.keyboard.press("Tab")
        expect(ear(p, "delay")).to_be_focused()
        expect(pop).to_be_hidden()
        expect(pedal).to_have_attribute("aria-expanded", "false")
        assert midi_of(s) is None
        page.close()


def refuse(path, reason):
    def handler(route):
        if route.request.method == "POST":
            route.fulfill(status=409, json={"ok": False, "code": "refused", "reason": reason})
        else:
            route.continue_()
    return path, handler


def test_a_refused_key_or_ear_is_marked_failed_with_the_reason_until_one_goes_through(browser):
    """As a dial is: the key's or ear's edge marked `failed`, "Refused: " and
    the agent's reason in its title; the next press of it that goes through
    clears it."""
    with Served(save=True, pedals=True) as s:
        page = desk(browser, s)
        p = page.page
        # Remove, refused by Sushi.
        remove = key(p, "delay", "remove")
        s.rig.refuse["delay"] = "remove refused (test)"
        remove.click()
        expect(remove).to_have_class(re.compile(r"\bfailed\b"))
        expect(remove).to_have_attribute("title", re.compile(r"\nRefused: .*remove refused \(test\)"))
        assert "delay" in plugins(s)
        del s.rig.refuse["delay"]
        # A move, refused by the agent: by the keyboard, then by a drag.
        p.route(*refuse("**/live/move", "move refused (test)"))
        ear(p, "octave").focus()
        p.keyboard.press("ArrowUp")
        for side in ("left", "right"):
            expect(ear(p, "octave", side)).to_have_class(re.compile(r"\bfailed\b"))
            expect(ear(p, "octave", side)).to_have_attribute("title", re.compile(r"\nRefused: move refused \(test\)$"))
        expect(p.locator(".desk-msg-text")).to_have_text("Not moved: octave up")
        drag(p, ear(p, "delay"), -PITCH)
        expect(ear(p, "delay")).to_have_class(re.compile(r"\bfailed\b"))
        expect(p.locator(".desk-unit.lifted")).to_have_count(0)
        rack_drawn(p, ["overdrive", "octave", "delay"])
        p.unroute_all(behavior="wait")
        # The pedal, refused by the agent: its key marked, the popover open.
        pedal = key(p, "overdrive", "pedal")
        p.route(*refuse("**/rig/midi/assign", "assign refused (test)"))
        pedal.click()
        p.locator(".desk-pedal-pop").get_by_label("overdrive on/off").select_option("a")
        expect(pedal).to_have_class(re.compile(r"\bfailed\b"))
        expect(pedal).to_have_attribute("title", re.compile(r"\nRefused: Not assigned: assign refused \(test\)$"))
        expect(p.locator(".desk-msg-text")).to_have_text(re.compile("^Not assigned"))
        p.unroute_all(behavior="wait")
        # Each cleared by its next that goes through.
        p.locator(".desk-pedal-pop").get_by_label("overdrive on/off").select_option("b")
        until(lambda: midi_of(s) is not None)
        expect(pedal).not_to_have_class(re.compile(r"\bfailed\b"))
        expect(pedal).to_have_attribute("title", "B on overdrive. Press to change it.")
        ear(p, "octave").focus()
        p.keyboard.press("ArrowUp")
        until(lambda: plugins(s) == ["octave", "overdrive", "delay"])
        expect(ear(p, "octave")).not_to_have_class(re.compile(r"\bfailed\b"))
        drag(p, ear(p, "delay"), -PITCH)
        until(lambda: plugins(s) == ["octave", "delay", "overdrive"])
        expect(ear(p, "delay")).not_to_have_class(re.compile(r"\bfailed\b"))
        key(p, "delay", "remove").click()
        until(lambda: "delay" not in plugins(s))
        page.close()


# --------------------------------------------------------------------------- #
# Nothing moves
# --------------------------------------------------------------------------- #

def play_state():
    def enter(p):
        p.locator(".desk-play").click()
        expect(p.locator(".desk-play")).to_have_class(re.compile(r"\blit\b"))
        expect(p.locator(".desk-unit .desk-unit-key.held").first).to_be_visible()

    def leave(p):
        p.locator(".desk-edit").click()
        p.locator(".desk-edit").click()
        expect(p.locator(".desk-edit")).to_have_class(re.compile(r"\blit\b"))
        expect(p.locator(".desk-unit .held")).to_have_count(0)

    return {"Play": (enter, leave)}


def moved_by_drag(s, track, name, after):
    """`name` dragged up one place by its ear, measured once dropped, and
    put back by an arrow key on its ear."""
    before = plugins(s, track)

    def enter(p):
        drag(p, ear(p, name), -PITCH)
        until(lambda: plugins(s, track) == after)
        expect(p.locator(".desk-unit").nth(after.index(name))).to_have_attribute("data-unit", name)
        expect(p.locator(".desk-unit.lifted")).to_have_count(0)

    def leave(p):
        ear(p, name).focus()
        p.keyboard.press("ArrowDown")
        until(lambda: plugins(s, track) == before)
        expect(p.locator(".desk-unit").nth(before.index(name))).to_have_attribute("data-unit", name)

    return {"a plugin moved by drag": (enter, leave)}


def removed_and_undone(s, track, name):
    before = plugins(s, track)

    def enter(p):
        key(p, name, "remove").click()
        until(lambda: name not in plugins(s, track))
        expect(p.locator(f'.desk-unit[data-unit="{name}"]')).to_have_count(0)
        undo_on_desk(p, f"remove {name}")
        until(lambda: plugins(s, track) == before)
        expect(p.locator(".desk-unit").nth(before.index(name))).to_have_attribute("data-unit", name)

    return {"a plugin removed and undone": enter}


def popover_open(name):
    def enter(p):
        key(p, name, "pedal").click()
        expect(p.locator(".desk-pedal-pop").get_by_role("group", name=f"Pedal for {name}")).to_be_visible()

    def leave(p):
        p.keyboard.press("Escape")
        expect(p.locator(".desk-pedal-pop")).to_be_hidden()

    return {"the pedal's popover open": (enter, leave)}


def assigned(s, name):
    def choose(p, value):
        key(p, name, "pedal").click()
        p.locator(".desk-pedal-pop").get_by_label(f"{name} on/off").select_option(value)
        expect(p.locator(".desk-pedal-pop")).to_be_hidden()

    def enter(p):
        choose(p, "a")
        until(lambda: midi_of(s) is not None)
        expect(key(p, name, "pedal")).to_have_class(re.compile(r"\blit\b"))

    def leave(p):
        choose(p, "")
        until(lambda: midi_of(s) is None)
        expect(key(p, name, "pedal")).not_to_have_class(re.compile(r"\blit\b"))

    return {"a pedal assigned": (enter, leave)}


@pytest.mark.parametrize("rig", ["harder", "plain"])
def test_nothing_moves_as_the_keys_and_ears_are_used(browser, rig):
    """REAL-RIG.md section 3 with the keys and ears: every place, its light,
    name, ears, Remove and pedal, the first unit's dials and their ticks,
    the tabs, the count and the frame, where they were and the size they
    were, through Play, a plugin moved by drag (measured once dropped), one
    removed and put back by Undo, and (with the stand-in's pedals) the
    pedal's popover open and a pedal assigned. `assert_holds`, strict
    defaults. In every state measured, the same plugin in each place but
    where the state moved one."""
    harder = rig == "harder"
    with Served(harder_rig()) if harder else Served(save=True, pedals=True) as s:
        page = desk_page(browser, s, unlocked=True, unlock_ms=LONG_ARM_MS)
        p = page.page
        n = 9 if harder else 3
        expect(p.locator(".desk-unit .desk-light")).to_have_count(n)
        expect(dial_names(p, "overdrive")).to_have_text(PROFILED)
        rest = who(p)
        chain = plugins(s)
        # The plugin in the second place moved up, and the third removed
        # (the last on the plain rig, so the places after it are blank).
        second, third = chain[1], chain[2]
        swapped = [chain[1], chain[0], *chain[2:]]
        states = {**play_state(), **moved_by_drag(s, "board", second, swapped)}
        states.update(removed_and_undone(s, "board", third))
        if not harder:
            states.update({**popover_open(third), **assigned(s, third)})
        seen = []
        walked = {name: (state if isinstance(state, tuple) else (state, lambda page: None))
                  for name, state in states.items()}
        controls = {**RACK, **held(min(n, 8))}
        assert any(name.startswith("left ear") for name in controls) and "rack count" in controls
        hold = assert_holds(p, controls, watched(walked, p, seen))
        assert hold.never_seen == []
        seen.append((f"after {list(states)[-1]}", who(p)))
        at_move = list(rest)
        at_move[0], at_move[1] = rest[1], rest[0]
        for name, places in seen:
            assert places == (at_move if name == "a plugin moved by drag" else rest), name
        page.close()
