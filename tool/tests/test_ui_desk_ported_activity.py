"""Old tests of the top of the page (#245), from test_ui_activity.py, ported
to the desk at the switch (the UI plan of 2 Dec 2026, its pull request 14):
the message line where the activity zone was, Messages where its "+n" was,
the Status plate where the status zone was, and the Rig plate where the
rig's name and state were.

A change made elsewhere is said on the line in the desk's few words, its
whole in the line's title, and marked "Elsewhere" in Messages, where the
old zone marked it "elsewhere" on the line. REPLACED-TESTS.md
listed each test beside the one it came from.

Chromium against a real agent over the stand-in rig (`ui_fake`). Not here:
a real phone, and Safari.
"""

from __future__ import annotations

import re

import pytest

pytest.importorskip("aiohttp")

from test_ui import Page, browser, expect, post, served  # noqa: E402,F401
from test_ui_desk import LONG_ARM_MS, desk_page, until  # noqa: E402
from test_ui_desk_keys import ear, key, plugins, refuse  # noqa: E402
from test_ui_desk_library import key as lib_key  # noqa: E402
from test_ui_desk_library import open_tab  # noqa: E402
from test_ui_desk_phone import phone_page  # noqa: E402
from ui_fake import Served  # noqa: E402


def line(p):
    return p.locator(".desk-msg-text")


def msg(p):
    return p.locator(".desk-msg")


def messages(p):
    """The Messages list, opened from the message line."""
    msg(p).click()
    expect(p.locator("#desk-panel")).to_have_attribute("aria-label", "Messages")


def rows(p):
    return p.locator("#desk-panel .desk-msg-row")


def edit_desk(browser, s, width=1280, height=900):
    page = desk_page(browser, s, unlocked=True, unlock_ms=LONG_ARM_MS)
    if (width, height) != (1280, 800):
        page.page.set_viewport_size({"width": width, "height": height})
    expect(page.page.locator('.desk-unit[data-unit="delay"]')).to_be_visible()
    return page


def test_the_activity_stays_in_view_once_the_header_has_scrolled_away(browser, served):
    """On a phone the desk is a column taller than the window: the message
    line is held at the top while the plates above scroll away, so a
    refusal said on it stays in view."""
    page = phone_page(browser, served, (390, 844), edit=True)
    p = page.page
    p.route(*refuse("**/live/move", "move refused (test)"))
    ear(p, "octave").focus()
    p.keyboard.press("ArrowUp")
    expect(line(p)).to_have_text("Not moved: octave up")
    p.evaluate("() => scrollTo(0, document.documentElement.scrollHeight)")
    p.wait_for_function("() => scrollY > 200")
    box = p.locator(".desk-line").bounding_box()
    assert abs(box["y"]) <= 1, box
    assert p.locator(".desk-rig").bounding_box()["y"] < -50, "the Rig plate has gone"
    expect(line(p)).to_be_in_viewport()
    expect(line(p)).to_have_text("Not moved: octave up")
    page.close()


def test_a_change_from_another_page_is_said_as_made_elsewhere_and_ones_own_are_not(browser, served):
    mine = edit_desk(browser, served)
    other = edit_desk(browser, served)
    p, q = mine.page, other.page
    open_tab(p, "rig", "rigs")
    go = lib_key(p, "r:go:electric-delay")
    go.click()
    expect(go).to_have_text("Switch?")
    go.click()
    expect(line(p)).to_have_text("Switched to electric-delay")
    expect(line(q)).to_have_text("Switched")
    expect(msg(q)).to_have_attribute("title", re.compile(r"^Switched\nSwitched to electric-delay, at \d\d:\d\d.*\. Not from this page"))
    messages(q)
    said = rows(q).first
    expect(said.locator("strong")).to_have_text("Switched")
    expect(said.locator(".desk-msg-from")).to_have_text("Elsewhere")
    # The page that made it says it as its own, never as elsewhere.
    q.wait_for_timeout(1500)
    messages(p)
    expect(rows(p).first.locator("strong")).to_have_text("Switched to electric-delay")
    expect(p.locator("#desk-panel .desk-msg-from")).to_have_count(0)
    # A knob turned elsewhere is no news: only what changes the rig's shape.
    post(served, "/live/parameter", {"processor": "delay", "parameter": "Feedback", "value": 0.5})
    post(served, "/live/move", {"processor": "delay", "direction": "up"})
    expect(line(p)).to_have_text("Moved")
    expect(msg(p)).to_have_attribute("title", re.compile(r"^Moved\nMoved delay up"))
    expect(rows(p).filter(has=p.locator(".desk-msg-from")).locator("strong")).to_have_text(["Moved"])
    expect(rows(q).filter(has=q.locator(".desk-msg-from")).locator("strong")).to_have_text(["Moved", "Switched"])
    mine.close()
    other.close()


def test_the_pages_own_undo_is_never_said_as_made_elsewhere(browser):
    """Review finding 1: POST /undo's answer carried no log entry, so the
    page's own Undo of a live step (an `undo` entry) and of a load (the
    switch back logs a `rig` entry) was said as "elsewhere"."""
    from test_ui_channel_load import SPARE
    from test_ui_desk_ported_mix import load

    with Served(save=True) as served:
        (served.save.root / "config" / "rigs" / "spare.yaml").write_text(SPARE)
        page = edit_desk(browser, served)
        p = page.page
        load(p, "vocal", "spare / lead")
        expect(line(p)).to_have_text("Loaded spare / lead onto vocal")
        undo = p.locator(".desk-undo")
        expect(undo).to_have_attribute("title", "Undo load spare / lead")
        undo.click()
        expect(line(p)).to_have_text("Undone: load spare / lead")
        expect(p.locator('.desk-unit[data-unit="delay"]')).to_be_visible()
        key(p, "delay", "remove").click()
        until(lambda: "delay" not in plugins(served))
        expect(undo).to_have_attribute("title", "Undo remove delay")
        undo.click()
        until(lambda: "delay" in plugins(served))
        expect(line(p)).to_have_text("Undone: remove delay")
        p.wait_for_timeout(2500)  # two polls and more, each judging the log
        messages(p)
        expect(rows(p).first.locator("strong")).to_have_text("Undone: remove delay")
        expect(p.locator("#desk-panel .desk-msg-from")).to_have_count(0)
        page.close()


def test_a_write_whose_answer_never_came_is_not_said_as_made_elsewhere(browser, served):
    """Review finding 6: a write the agent made whose answer the page never
    had (the network dropped it) left the page not knowing its own entry.
    For a few seconds after such a write, nothing new is said as elsewhere.
    The move did land, and the page cannot know it: "Not confirmed", not
    "Not moved" (#366's rule, which the desk's Move keeps)."""
    page = edit_desk(browser, served)
    p = page.page

    def made_then_lost(route):
        route.fetch()  # the agent moves it
        route.abort()  # and the page never hears

    p.route("**/live/move", made_then_lost)
    ear(p, "delay").focus()
    p.keyboard.press("ArrowUp")
    # The route's handler runs only while Playwright is waited on (the sync
    # API dispatches its events then); `until`'s sleep never dispatches it,
    # so a move sent after the press had returned never reached the agent
    # (CI, 26 Dec). The line's "Not confirmed" is said only after the
    # handler's fetch, so once it is, the agent has moved it.
    expect(line(p)).to_have_text("Not confirmed: move delay up")
    assert served.rig.chains["board"].index("delay") == 1, "the agent moved it"
    p.wait_for_timeout(2500)
    expect(line(p)).to_have_text("Not confirmed: move delay up")
    messages(p)
    expect(p.locator("#desk-panel .desk-msg-from")).to_have_count(0)
    expect(rows(p).first).to_have_class(re.compile(r"\bbad\b"))
    expect(rows(p).first.locator("strong")).to_have_text("Not confirmed: move delay up")
    page.close()


def test_the_status_is_no_control_on_a_laptop(browser, served):
    """Review finding 10: the status was a button that did nothing on a
    laptop. The desk's Status plate is lamps, none of them a control; its
    one key is the Pedals lamp's, which opens the Pedals list. On a phone
    the plate is the same, and what a tap on the old status opened (the
    rig's problems) is in Messages, a tap on the message line."""
    page = desk_page(browser, served)
    p = page.page
    plate = p.locator(".desk-status")
    for width, height in ((1280, 800), (390, 844)):
        p.set_viewport_size({"width": width, "height": height})
        lamps = plate.locator(".desk-lamp")
        expect(lamps).to_have_count(6)
        for i in range(6):
            expect(lamps.nth(i)).to_have_attribute("role", "listitem")
            expect(lamps.nth(i)).not_to_have_attribute("tabindex", "0")
        expect(plate.get_by_role("button")).to_have_count(1)
        expect(plate.get_by_role("button")).to_have_accessible_name("Pedals list")
        expect(plate.get_by_role("button", name=re.compile("Up "))).to_have_count(0)
        expect(p.locator("[role=button]", has=p.locator(".desk-rig-word"))).to_have_count(0)
    hit = msg(p).locator(".desk-hit")
    expect(hit).to_have_attribute("aria-expanded", "false")
    hit.press("Enter")
    expect(hit).to_have_attribute("aria-expanded", "true")
    expect(p.locator("#desk-panel")).to_have_attribute("aria-label", "Messages")
    page.close()


@pytest.mark.parametrize("width", [1280, 1440])
def test_on_a_laptop_the_rigs_name_and_state_are_never_cut(browser, width):
    """Review finding 11: at 1280 and 1440 the name was cut ("electric_…")
    and the tiles clipped. On the desk the Rig plate's state and the Load
    plate's figure are each whole in its plate, and the Load well's second
    words go to its title. A name too long for the Rig plate's fixed well
    is cut there and whole in its title (REPLACED-TESTS.md: ported (part))."""
    with Served() as served:
        served.state["describe"] = (lambda d: (lambda: {**d(), "config_name": "electric_board_with_a_longer_name"}))(
            served.state["describe"])
        page = desk_page(browser, served)
        p = page.page
        p.set_viewport_size({"width": width, "height": 900})
        expect(p.locator(".desk-rig-name")).to_have_text("electric_board_with_a_longer_name")
        cut = p.evaluate("""() => [...document.querySelectorAll('.desk-rig-name, .desk-rig-word, .desk-load-value')]
          .map((e) => [e.className, e.scrollWidth > e.clientWidth + 1, e.getBoundingClientRect().right
            <= e.closest('.desk-plate').getBoundingClientRect().right + 1])""")
        # The plate is fixed (nothing moves): a name longer than its well is
        # cut there with an ellipsis, and said whole in the well's title.
        # The state beside it, and the load, are never cut.
        assert [c[0] for c in cut] == ["desk-rig-name", "desk-rig-word", "desk-load-value"], cut
        assert all(inside for _, _, inside in cut), cut
        assert [c for _, c, _ in cut] == [True, False, False], cut
        assert p.locator(".desk-rig-name").evaluate("(e) => getComputedStyle(e).textOverflow") == "ellipsis"
        expect(p.locator(".desk-rig-well")).to_have_attribute("title", re.compile(r"^electric_board_with_a_longer_name: Up "))
        expect(p.locator(".desk-load-well")).to_have_attribute("title", re.compile(r"^Load \d+% · of 21\.3 ms · "))
        assert p.evaluate("() => document.documentElement.scrollWidth <= innerWidth")
        page.close()
