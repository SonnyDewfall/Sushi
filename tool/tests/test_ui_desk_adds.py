"""The owner's small additions to the desk (`#desk`, 5 Dec 2026): what the
old rack and stage did and the desk lacked, each test of the old page's
that held it left as a gap in tests/REPLACED-TESTS.md ("gap: being built").

One part a feature, each laid out as the other desk tests are: rig.js's
decision imported into a bare page and called, then the desk in Chromium
against a real agent over the stand-ins (`ui_fake`), then the rule the desk
is built to (REAL-RIG.md section 3, "nothing moves"): `assert_holds`, its
strict defaults, walking the feature's own states at the laptop's size
(1280x800) and a phone's (390x844, stacked, the window put back before each
measurement as the phone walks do).

- TABMARKS: an amp fault, or a refused change, marked on its chain's tab.

Not here: the real rig, Carla and a real phone.
"""

from __future__ import annotations

import re

import pytest

pytest.importorskip("aiohttp")

from layout_hold import assert_holds  # noqa: E402
from test_ui import Page, blank, browser, expect, rigjs, served  # noqa: E402,F401
from test_ui_desk import LONG_ARM_MS, modes  # noqa: E402
from test_ui_desk_phone import phone_page  # noqa: E402
from ui_fake import Served  # noqa: E402

LAPTOP = (1280, 800)
PHONE = (390, 844)
SIZES = [pytest.param(LAPTOP, id="1280"), pytest.param(PHONE, id="390")]
MARKED = re.compile(r"\bmarked\b")


def sized(browser, s, size, edit=False):
    """`#desk` over `s` at `size`: the laptop's page, or a phone's browser
    (`phone_page`, stacked), in Edit where asked, Edit's first press held
    long, its rack's first tab drawn."""
    if size == LAPTOP:
        page = Page(browser, s.url + "/#desk", width=size[0], height=size[1])
        p = page.page
        p.add_init_script(f"window.SUSHI_TEST_UNLOCK_MS = {LONG_ARM_MS}; window.SUSHI_TEST_ARM_MS = {LONG_ARM_MS};")
        p.evaluate("() => localStorage.setItem('sushi-rig.visualiser', JSON.stringify({ on: false }))")
        p.evaluate(f"() => localStorage.setItem('sushi-rig.locked', '{'off' if edit else 'on'}')")
        p.reload()
        expect(p.locator(".desk-rig-word")).to_have_text(re.compile(r"^Up "))
        expect(p.locator(".desk-rack .desk-tab").first).to_have_text("board")
        return page
    return phone_page(browser, s, size, edit=edit)


def hold(p, size, controls, states, pass_through=()):
    """`assert_holds`, strict, as the laptop's walks and the phone's have it;
    `pass_through` the parts a pointer passes through to what is under them."""
    how = {} if size == LAPTOP else {"restore_scroll": True}
    got = assert_holds(p, controls, states, pass_through=list(pass_through), **how)
    assert got.never_seen == [] and set(got.seen) == {*states, *(f"after {name}" for name in states)}
    return got


def box(locator):
    b = locator.bounding_box()
    return {k: round(v, 1) for k, v in b.items()}


def tab(p, name):
    return p.locator(f'.desk-rack .desk-tab[data-tab="{name}"]')


def no_sideways(p):
    assert p.evaluate("() => document.documentElement.scrollWidth <= innerWidth")


# --------------------------------------------------------------------------- #
# TABMARKS: a fault marked on its chain's tab
# --------------------------------------------------------------------------- #

TABS = [{"id": "board", "label": "board"}, {"id": "vocal", "label": "vocal"},
        {"id": "master", "label": "Master", "master": True}]


def test_a_desk_tab_is_marked_with_what_the_old_tab_said_its_name_first_in_its_title(blank):
    got = rigjs(blank, """
      const m = {tracks: [{name: 'board', units: [{name: 'delay'}]}, {name: 'vocal', units: []},
                          {name: 'master', isMaster: true, units: []}]};
      const down = {state: 'up', down: true};
      return {
        none: R.deskTabMarks(arg, m, {}),
        amp: R.deskTabMarks(arg, m, {amp: down, ampOn: 'board'}),
        refused: R.deskTabMarks(arg, m, {failed: ['p\\u0000delay\\u0000Feedback']}),
        waiting: R.deskTabMarks(arg, m, {amp: down, ampOn: null}),
        old: R.tabMarks(arg, m, {amp: down, ampOn: 'board'}),
      };""", TABS)
    assert got["none"] == {"board": {"marked": False, "title": "board"}, "vocal": {"marked": False, "title": "vocal"},
                           "master": {"marked": False, "title": "Master"}}
    carla = "Carla is not running: restart the rig to bring the amp back."
    assert got["amp"]["board"] == {"marked": True, "title": f"board\n{carla}"}
    assert got["amp"]["vocal"]["marked"] is False and got["amp"]["master"]["marked"] is False
    # The old rack's words, as they are.
    assert got["old"]["board"] == carla
    assert got["refused"]["board"] == {"marked": True, "title": "board\nA change to delay was refused."}
    # While the amp's tab is not known yet, on every channel's tab, never Master's.
    assert [got["waiting"][t]["marked"] for t in ("board", "vocal", "master")] == [True, True, False]


def test_an_amp_that_stops_is_marked_on_its_tab_while_another_is_open(browser):
    """The old rack's test_an_amp_that_stops_is_said_on_its_tab_while_another_is_open, on the desk."""
    with Served(amp=True) as s:
        page = sized(browser, s, LAPTOP)
        p = page.page
        expect(p.locator(".desk-amp-unit")).to_be_visible()
        tab(p, "vocal").click()
        expect(p.locator(".desk-amp-unit")).to_be_hidden()
        expect(tab(p, "board")).not_to_have_class(MARKED)
        expect(tab(p, "board")).to_have_attribute("title", "board")
        mark = tab(p, "board").locator(".desk-tab-mark")
        expect(mark).to_be_hidden()
        tabs = [box(tab(p, t)) for t in ("board", "vocal", "master")]
        s.amp.alive = False
        expect(tab(p, "board")).to_have_class(MARKED)
        expect(mark).to_be_visible()
        expect(tab(p, "board")).to_have_attribute(
            "title", "board\nCarla is not running: restart the rig to bring the amp back.")
        expect(tab(p, "vocal")).not_to_have_class(MARKED)
        expect(tab(p, "master")).not_to_have_class(MARKED)
        # The tab's name is as it was, and no tab moved.
        expect(tab(p, "board")).to_have_text("board")
        assert [box(tab(p, t)) for t in ("board", "vocal", "master")] == tabs
        # The mark is inside its tab, at its top right.
        m, b = box(mark), box(tab(p, "board"))
        assert b["x"] < m["x"] and m["x"] + m["width"] <= b["x"] + b["width"] and b["y"] <= m["y"] < b["y"] + 12
        s.amp.alive = True
        expect(tab(p, "board")).not_to_have_class(MARKED)
        expect(tab(p, "board")).to_have_attribute("title", "board")
        page.close()


def test_an_amp_whose_models_cannot_be_listed_marks_its_tab(browser):
    with Served(amp=True) as s:
        page = Page(browser, s.url + "/#desk", width=1280, height=800)
        p = page.page
        p.route("**/amp/models", lambda route: route.fulfill(
            status=500, json={"ok": False, "reason": "amp/models is unreadable (test)"}))
        p.reload()
        expect(p.locator(".desk-amp-unit")).to_be_visible()
        tab(p, "vocal").click()
        expect(tab(p, "board")).to_have_class(MARKED)
        expect(tab(p, "board")).to_have_attribute(
            "title", "board\nThe amp's models could not be listed: amp/models is unreadable (test)")
        expect(tab(p, "vocal")).not_to_have_class(MARKED)
        p.unroute_all(behavior="wait")
        page.close()


def test_a_refused_change_marks_its_plugins_tab(browser):
    with Served() as s:
        page = sized(browser, s, LAPTOP, edit=True)
        p = page.page
        s.rig.refuse[("delay", "Feedback")] = "refused (test)"
        dial = p.locator('.desk-unit[data-unit="delay"] .desk-dial[aria-label="delay Feedback"]')
        dial.focus()
        p.keyboard.press("ArrowUp")
        expect(tab(p, "board")).to_have_class(MARKED)
        expect(tab(p, "board")).to_have_attribute("title", "board\nA change to delay was refused.")
        tab(p, "vocal").click()
        expect(tab(p, "board")).to_have_class(MARKED)
        del s.rig.refuse[("delay", "Feedback")]
        tab(p, "board").click()
        dial.focus()
        p.keyboard.press("ArrowUp")
        expect(tab(p, "board")).not_to_have_class(MARKED)
        page.close()


TAB_PARTS = {
    "rack head": ".desk-rack-head", "rack tabs": ".desk-rack-tabs", "Add": ".desk-rack-add",
    **{f"{t} tab": f'.desk-tab[data-tab="{t}"]' for t in ("board", "vocal", "master")},
    "board mark": '.desk-tab[data-tab="board"] .desk-tab-mark',
    "rack frame": ".desk-rack-frame",
    **{f"place {i}": f'.desk-unit[data-slot="{i}"]' for i in range(3)},
}


@pytest.mark.parametrize("size", SIZES)
def test_nothing_moves_as_a_tab_is_marked_and_cleared(browser, size):
    """The amp down with another tab open (the board's marked) and back, the
    amp's tab open while it is down, and Play and Edit. The mark is watched
    only where it shows: measured hidden at rest, it is "not there" by
    `assert_holds`' rule, so the tabs and the head around it are what is held."""
    with Served(amp=True) as s:
        page = sized(browser, s, size)
        p = page.page
        tab(p, "vocal").click()
        expect(tab(p, "vocal")).to_have_attribute("aria-selected", "true")

        def down(p):
            s.amp.alive = False
            expect(tab(p, "board")).to_have_class(MARKED)

        def up(p):
            s.amp.alive = True
            expect(tab(p, "board")).not_to_have_class(MARKED)

        def down_here(p):
            down(p)
            tab(p, "board").click()
            expect(tab(p, "board")).to_have_attribute("aria-selected", "true")

        def up_and_back(p):
            up(p)
            tab(p, "vocal").click()
            expect(tab(p, "vocal")).to_have_attribute("aria-selected", "true")

        parts = {k: v for k, v in TAB_PARTS.items() if k != "board mark" and not k.startswith("place")}
        hold(p, size, parts, {"the amp down, another tab open": (down, up), "the amp down, its tab open": (down_here, up_and_back),
                              **modes()})
        # And the mark itself, held while it shows.
        down(p)
        hold(p, size, {"board mark": TAB_PARTS["board mark"], **parts}, {**modes()}, pass_through=["board mark"])
        up(p)
        no_sideways(p)
        page.close()
