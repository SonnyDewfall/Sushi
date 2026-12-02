"""A rack unit's keys on the desk (`#desk`, the UI plan of 2 Dec 2026, its
pull request 6; #280's points 2 and 4): Move up and down, Remove and the
pedal, in the room PR 5 kept for them between the dials and the light.

Three parts, as test_ui_desk_rack.py is laid out. First rig.js's decision
for them (`R.deskUnitKeys`) and the Play rule's rows they ask, imported into
a bare page. Then the keys in Chromium at 1280x800 against a real agent over
the stand-in rig (`ui_fake`), with its pedals where a test needs them: where
they sit and their sizes, the pedal key the light's size; each key sending
what the old rack's own control sends (the same POST bodies and Sushi calls,
the same rig file written); Remove on a plugin on and off, one Undo each;
Move's ends; the focus following a move; the pedal's two states and its
popover, which is the old row's panel; all three held in Play and live in
Edit; and a refusal marked on its key. Last, `assert_holds`, strict
defaults, through Play and Edit, a plugin moved, a plugin removed and put
back by Undo, the pedal's popover open, and a pedal assigned.

Not here: the real rig, a pedal pressed on a real board, a touch screen.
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
# rig.js: the decision
# --------------------------------------------------------------------------- #

CHAIN = {"name": "board", "units": [{"name": "overdrive"}, {"name": "octave"}, {"name": "delay"}]}


def keys(page, index, track=CHAIN, **opts):
    return rigjs(page, "return R.deskUnitKeys(arg.track, arg.index, arg.opts);",
                 {"track": track, "index": index, "opts": opts})


def test_the_keys_of_a_unit_in_edit(blank):
    k = keys(blank, 1, pedal={"shown": True, "on": []})
    assert k["up"] == {"held": None, "off": False, "label": "Move octave up",
                       "title": "Move octave up one place in board. Undo puts it back."}
    assert k["down"] == {"held": None, "off": False, "label": "Move octave down",
                         "title": "Move octave down one place in board. Undo puts it back."}
    assert k["remove"] == {"held": None, "off": False, "busy": False, "label": "Remove octave",
                           "title": "Remove octave from board, on or off. Undo puts it back."}
    assert k["pedal"] == {"held": None, "off": False, "lit": False, "label": "Pedal for octave: none",
                          "title": "No pedal on octave. Press to assign one."}


def test_moves_ends_are_off_with_the_reason(blank):
    first, last = keys(blank, 0), keys(blank, 2)
    assert first["up"]["off"] and not first["down"]["off"]
    assert first["up"]["title"] == "overdrive is first in board: it cannot go up."
    assert last["down"]["off"] and not last["up"]["off"]
    assert last["down"]["title"] == "delay is last in board: it cannot go down."
    # One plugin alone: neither way.
    alone = keys(blank, 0, {"name": "vocal", "units": [{"name": "vocal_delay"}]})
    assert alone["up"]["off"] and alone["down"]["off"]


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


def test_in_play_all_three_are_held_by_the_one_rule(blank):
    k = keys(blank, 1, locked=True, pedal={"shown": True, "on": ["a"]})
    for which, why in (("up", "moving a plugin"), ("down", "moving a plugin"), ("remove", "removing a plugin"),
                       ("pedal", "assigning a pedal")):
        assert k[which]["held"]["text"] == "Edit first", which
        assert k[which]["held"]["title"].startswith(f"Held in Play: {why}"), which
    for which in ("up", "down", "remove"):
        assert k[which]["title"] == k[which]["held"]["title"]
    # The pedal still says what is on it, then why it is held; and it is
    # still lit, so assigned and not are told apart in Play too.
    assert k["pedal"]["title"].startswith("A on octave.\nHeld in Play: assigning a pedal")
    assert k["pedal"]["lit"]
    # The rule's rows for them, and the lock's: each is in both.
    rule = rigjs(blank, """return ['move', 'remove', 'pedal'].map((op) =>
        [R.playRule(op), R.playHeld(false, op), R.LOCK_OPS.includes(op), R.lockRefusal(true, op) !== null]);""")
    assert rule == [["held", None, True, True]] * 3


# --------------------------------------------------------------------------- #
# The keys on the screen
# --------------------------------------------------------------------------- #

def key(p, unit, which):
    selector = {"up": ".desk-move-up", "down": ".desk-move-down", "remove": ".desk-remove", "pedal": ".desk-pedal"}[which]
    return p.locator(f'.desk-unit[data-unit="{unit}"] {selector}')


def slot_key(p, slot, which):
    selector = {"up": ".desk-move-up", "down": ".desk-move-down", "remove": ".desk-remove", "pedal": ".desk-pedal"}[which]
    return p.locator(f'.desk-unit[data-slot="{slot}"] {selector}')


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


def test_the_keys_sit_in_the_room_kept_for_them_the_pedal_the_lights_size(browser):
    with Served(harder_rig()) as s:
        page = desk_page(browser, s)
        p = page.page
        expect(p.locator(".desk-unit .desk-light")).to_have_count(9)
        rooms = boxes(p, ".desk-unit .desk-unit-keys")
        assert {(r["x"], r["width"]) for r in rooms} == {(rooms[0]["x"], 152)}
        lights = boxes(p, ".desk-unit .desk-light")
        for which, size in (("up", (44, 24)), ("down", (44, 24)), ("remove", (44, 44)), ("pedal", (44, 44))):
            selector = {"up": ".desk-move-up", "down": ".desk-move-down", "remove": ".desk-remove", "pedal": ".desk-pedal"}[which]
            got = boxes(p, f".desk-unit {selector}")
            assert len(got) == 9, which
            # The same place and size on every unit, inside the room kept.
            assert {(g["x"], g["width"], g["height"]) for g in got} == {(got[0]["x"], *size)}, which
            for g, room in zip(got, rooms):
                assert room["x"] <= g["x"] and g["x"] + g["width"] <= room["x"] + room["width"], which
                assert room["y"] <= g["y"] and g["y"] + g["height"] <= room["y"] + room["height"], which
        # The pedal key: the light's diameter, its edge and its shape, beside it.
        pedals = boxes(p, ".desk-unit .desk-pedal")
        for pedal, light in zip(pedals, lights):
            assert (pedal["width"], pedal["height"]) == (light["width"], light["height"]) == (44, 44)
            assert light["x"] - (pedal["x"] + pedal["width"]) == pytest.approx(8, abs=0.5)
            assert pedal["y"] == light["y"]
        pedal, light = p.locator(".desk-unit .desk-pedal").first, p.locator(".desk-unit .desk-light").first
        for prop in ("borderTopWidth", "borderTopColor", "borderTopLeftRadius", "boxShadow", "backgroundColor"):
            assert css(pedal, prop) == css(light, prop), prop
        assert css(pedal.locator("path"), "strokeWidth") == "2px"
        # Labels are icons; the words are in each key's label and title.
        for k in p.locator(".desk-unit-key").all():
            assert k.inner_text().strip() == ""
            assert k.get_attribute("aria-label") and k.get_attribute("title")
        page.close()
    with Served() as s:
        page = desk(browser, s)
        p = page.page
        # A blank plate has no keys.
        expect(p.locator(".desk-unit.desk-blank")).to_have_count(5)
        assert p.locator(".desk-unit.desk-blank .desk-unit-key").count() == 0
        expect(p.locator(".desk-unit .desk-unit-key")).to_have_count(12)
        page.close()


def test_move_sends_what_the_old_racks_steps_send(browser):
    got = {}
    for screen in ("rack", "desk"):
        with Served() as s:
            page = rack(browser, s) if screen == "rack" else desk(browser, s)
            p = page.page
            sent = calls(p)
            # Plugins that are on: the old rack minimises a row that is off,
            # its steps with it.
            for name, direction, after in (("delay", "up", ["overdrive", "delay", "octave"]),
                                           ("overdrive", "down", ["delay", "overdrive", "octave"])):
                if screen == "rack":
                    p.get_by_role("button", name=f"Move {name} {direction}", exact=True).click()
                else:
                    key(p, name, direction).click()
                until(lambda after=after: plugins(s) == after)
                if screen == "desk":
                    rack_drawn(p, after)
            got[screen] = (list(sent), chain_writes(s))
            page.close()
    assert got["desk"] == got["rack"]
    assert got["desk"][0] == [("live/move", {"processor": "delay", "direction": "up"}),
                              ("live/move", {"processor": "overdrive", "direction": "down"})]
    assert got["desk"][1] == [("move", "delay", -1), ("move", "overdrive", 1)]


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


def undo_on_desk(p, label):
    button = p.locator(".desk-undo")
    expect(button).to_have_attribute("title", f"Undo {label}")
    button.click()
    expect(p.locator(".desk-msg-text")).to_have_text(f"Undone: {label}")


@pytest.mark.parametrize("name, bypassed", [("delay", False), ("octave", True)])
def test_remove_works_on_a_plugin_on_or_off_and_one_undo_puts_it_back(browser, served, name, bypassed):
    """#280.4: Remove is there whether the plugin is on or off, sends at one
    press, and the one Undo brings it back as it was."""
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
    # And it can be removed again at once: nothing of the first is held.
    key(p, name, "remove").click()
    until(lambda: name not in plugins(s))
    page.close()


def test_removing_a_channels_last_plugin_leaves_blank_plates_and_undo_puts_it_back(browser):
    with Served() as s:
        page = desk(browser, s)
        p = page.page
        p.locator('.desk-tab[data-tab="vocal"]').click()
        rack_drawn(p, ["vocal_delay"])
        key(p, "vocal_delay", "remove").click()
        until(lambda: plugins(s, "vocal") == [])
        expect(p.locator(".desk-unit.desk-blank")).to_have_count(8)
        # The channel's tab stays, open, with nothing on it.
        expect(p.locator('.desk-tab[data-tab="vocal"]')).to_have_attribute("aria-selected", "true")
        undo_on_desk(p, "remove vocal_delay")
        until(lambda: plugins(s, "vocal") == ["vocal_delay"])
        rack_drawn(p, ["vocal_delay"])
        page.close()


def test_moves_ends_are_off_in_place_and_send_nothing(browser):
    with Served() as s:
        page = desk(browser, s)
        p = page.page
        sent = calls(p)
        for name, which, title in (("overdrive", "up", "overdrive is first in board: it cannot go up."),
                                   ("delay", "down", "delay is last in board: it cannot go down.")):
            k = key(p, name, which)
            expect(k).to_have_attribute("aria-disabled", "true")
            expect(k).to_have_class(re.compile(r"\bend\b"))
            expect(k).to_have_attribute("title", title)
            assert css(k, "opacity") == "0.45"
            k.click(force=True)
        for name, which in (("overdrive", "down"), ("octave", "up"), ("octave", "down"), ("delay", "up")):
            expect(key(p, name, which)).not_to_have_attribute("aria-disabled", "true")
            assert css(key(p, name, which), "opacity") == "1"
        p.wait_for_timeout(800)
        assert sent == [] and plugins(s) == ["overdrive", "octave", "delay"]
        # The same size at the end as off it.
        sizes = {(b["width"], b["height"]) for b in boxes(p, ".desk-unit .desk-move-up, .desk-unit .desk-move-down")}
        assert sizes == {(44, 24)}
        page.close()


def test_the_focus_follows_the_plugin_it_moved(browser):
    """Moved by its own key, from the keyboard: the focus goes with the
    plugin to its new place, on the same key, so the next press moves it
    again; at the top that key is off and a press sends nothing."""
    with Served() as s:
        page = desk(browser, s)
        p = page.page
        sent = calls(p)
        key(p, "delay", "up").focus()
        p.keyboard.press("Enter")
        until(lambda: plugins(s) == ["overdrive", "delay", "octave"])
        rack_drawn(p, ["overdrive", "delay", "octave"])
        expect(p.locator('.desk-unit[data-slot="1"][data-unit="delay"] .desk-move-up')).to_be_focused()
        p.keyboard.press("Enter")
        until(lambda: plugins(s) == ["delay", "overdrive", "octave"])
        rack_drawn(p, ["delay", "overdrive", "octave"])
        first = p.locator('.desk-unit[data-slot="0"][data-unit="delay"] .desk-move-up')
        expect(first).to_be_focused()
        expect(first).to_have_attribute("aria-disabled", "true")
        p.keyboard.press("Enter")
        p.wait_for_timeout(800)
        assert [path for path, _ in sent] == ["live/move", "live/move"]
        assert plugins(s) == ["delay", "overdrive", "octave"]
        # Down, from the top: it follows that way too.
        p.keyboard.press("Tab")
        expect(p.locator('.desk-unit[data-slot="0"] .desk-move-down')).to_be_focused()
        p.keyboard.press("Enter")
        until(lambda: plugins(s) == ["overdrive", "delay", "octave"])
        expect(p.locator('.desk-unit[data-slot="1"][data-unit="delay"] .desk-move-down')).to_be_focused()
        page.close()


def pedal_lit_colour(p):
    """The colour of a lit light's LED, which a lit pedal's treadle shares."""
    return p.evaluate("""() => { const led = [...document.querySelectorAll('.desk-light.on .desk-light-led')][0];
        return getComputedStyle(led).backgroundColor; }""")


def test_the_pedal_key_opens_the_old_rows_panel_and_assigns_as_it_does(browser):
    """#280.2: unassigned, the treadle is grey and unlit; assigned, lit in the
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
                expect(onoff.locator("option")).to_have_text(["none", "A", "B", "C · Next", "D · Mute all"])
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
        p.locator(".desk-rig-name").click()
        expect(pop).to_be_hidden()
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


def test_all_three_are_held_in_play_and_live_in_edit(browser):
    """In Play each key stays where it is, unlit, aria-disabled and still
    pressable: a press sends nothing and the line says "Edit first", the why
    in the key's title. In Edit, the same keys work."""
    with Served(save=True, pedals=True) as s:
        page = desk(browser, s, edit=False)
        p = page.page
        expect(p.locator(".desk-play")).to_have_class(re.compile(r"\blit\b"))
        sent = calls(p)
        whys = {"up": "moving a plugin", "down": "moving a plugin", "remove": "removing a plugin",
                "pedal": "assigning a pedal"}
        for which, why in whys.items():
            k = key(p, "octave", which)
            expect(k).to_have_class(re.compile(r"\bheld\b"))
            expect(k).to_have_attribute("aria-disabled", "true")
            expect(k).to_have_attribute("title", re.compile(f"Held in Play: {why} .*Edit to change it"))
            assert css(k, "opacity") == "0.45"
            k.click(force=True)
            expect(p.locator(".desk-msg-text")).to_have_text("Edit first")
            expect(p.locator(".desk-msg")).to_have_attribute("title", re.compile(f"Held in Play: {why}"))
        expect(p.locator(".desk-pedal-pop")).to_be_hidden()
        p.wait_for_timeout(800)
        assert sent == [] and plugins(s) == ["overdrive", "octave", "delay"] and midi_of(s) is None
        # Every unit's keys, held alike.
        expect(p.locator(".desk-unit .desk-unit-key.held")).to_have_count(12)
        # Edit: the same keys, live.
        p.locator(".desk-edit").click()
        p.locator(".desk-edit").click()
        expect(p.locator(".desk-edit")).to_have_class(re.compile(r"\blit\b"))
        expect(p.locator(".desk-unit .desk-unit-key.held")).to_have_count(0)
        key(p, "octave", "up").click()
        until(lambda: plugins(s) == ["octave", "overdrive", "delay"])
        key(p, "octave", "pedal").click()
        expect(p.locator(".desk-pedal-pop").get_by_role("group", name="Pedal for octave")).to_be_visible()
        p.keyboard.press("Escape")
        key(p, "octave", "remove").click()
        until(lambda: "octave" not in plugins(s))
        assert [path for path, _ in sent] == ["live/move", "live/remove"]
        page.close()


def refuse(path, reason):
    def handler(route):
        if route.request.method == "POST":
            route.fulfill(status=409, json={"ok": False, "code": "refused", "reason": reason})
        else:
            route.continue_()
    return path, handler


def test_a_refused_key_is_marked_failed_with_the_reason_until_a_press_goes_through(browser):
    """As a dial is: the key's edge marked `failed`, "Refused: " and the
    agent's reason in its title, the line saying it in a few words; the next
    press of that key that goes through clears it."""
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
        # Move, refused by the agent.
        up = key(p, "octave", "up")
        p.route(*refuse("**/live/move", "move refused (test)"))
        up.click()
        expect(up).to_have_class(re.compile(r"\bfailed\b"))
        expect(up).to_have_attribute("title", re.compile(r"\nRefused: move refused \(test\)$"))
        expect(p.locator(".desk-msg-text")).to_have_text("Not moved: octave up")
        expect(key(p, "octave", "down")).not_to_have_class(re.compile(r"\bfailed\b"))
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
        # Each cleared by its next press that goes through.
        p.locator(".desk-pedal-pop").get_by_label("overdrive on/off").select_option("b")
        until(lambda: midi_of(s) is not None)
        expect(pedal).not_to_have_class(re.compile(r"\bfailed\b"))
        expect(pedal).to_have_attribute("title", "B on overdrive. Press to change it.")
        up.click()
        until(lambda: plugins(s) == ["octave", "overdrive", "delay"])
        expect(key(p, "octave", "up")).not_to_have_class(re.compile(r"\bfailed\b"))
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
        expect(p.locator(".desk-unit .desk-unit-key.held")).to_have_count(0)

    return {"Play": (enter, leave)}


def moved(s, track, name, after):
    """`name` moved up one place by its own key, and back down by its own."""
    before = plugins(s, track)

    def enter(p):
        key(p, name, "up").click()
        until(lambda: plugins(s, track) == after)
        expect(p.locator(".desk-unit").nth(after.index(name))).to_have_attribute("data-unit", name)

    def leave(p):
        key(p, name, "down").click()
        until(lambda: plugins(s, track) == before)
        expect(p.locator(".desk-unit").nth(before.index(name))).to_have_attribute("data-unit", name)

    return {"a plugin moved": (enter, leave)}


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
def test_nothing_moves_as_the_keys_are_pressed(browser, rig):
    """REAL-RIG.md section 3 with the keys: every place, its light, name and
    four keys, the first unit's dials, the tabs and the frame, where they
    were and the size they were, through Play and Edit, a plugin moved, one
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
        states = {**play_state(), **moved(s, "board", second, swapped)}
        states.update(removed_and_undone(s, "board", third))
        if not harder:
            states.update({**popover_open(third), **assigned(s, third)})
        seen = []
        walked = {name: (state if isinstance(state, tuple) else (state, lambda page: None))
                  for name, state in states.items()}
        hold = assert_holds(p, {**RACK, **held(min(n, 8))}, watched(walked, p, seen))
        assert hold.never_seen == []
        seen.append((f"after {list(states)[-1]}", who(p)))
        at_move = [r for r in rest]
        at_move[0], at_move[1] = rest[1], rest[0]
        for name, places in seen:
            assert places == (at_move if name == "a plugin moved" else rest), name
        page.close()
