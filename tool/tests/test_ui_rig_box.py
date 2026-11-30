"""The rig box (#257): Stop, New rig…, Save, Save as… and Revert… in one
small box at the top of the rack's RIGS, in view on a laptop without
scrolling, each doing what it did.

The owner's words: "At the moment, I have to scroll to save rigs and
things. I would like stop rig, new rig, save, save as and revert to all be
together at the top of the rigs section in a smaller box." Before it, Stop
and New rig… stood under the list of rigs, and Save, Save as… and Revert…
under a SAVE heading below them: with a dozen rigs, Save was at 1023 px on
a 900 px screen.

Chromium against the fake rig of `ui_fake.py`, with a dozen rigs listed
where the owner's config/rigs/ has eleven; not the rig, not a real laptop's
browser.
"""

from __future__ import annotations

import re
import shutil

import pytest

pytest.importorskip("aiohttp")

from test_ui import Page, browser, expect, post, rig_file, slider, unsaved_count, until  # noqa: E402,F401
from ui_fake import Served, UiLifecycle  # noqa: E402

# Eleven more rigs beside the fake's electric_board: twelve listed.
MORE = ["acoustic_di", "ambient_pads", "bass_live", "clean_jazz", "crunch_rhythm", "dub_echo",
        "electric-delay", "lead_solo", "octave_fuzz", "shoegaze_wall", "vocal_only"]
FIVE = ["Stop", "New rig…", "Save", "Save as…", "Revert…"]


@pytest.fixture
def twelve():
    """A rig up with a file to save, and twelve rigs in config/rigs/."""
    with Served(save=True) as served:
        rigs = served.save.root / "config" / "rigs"
        for name in MORE:
            shutil.copy(rigs / "electric_board.yaml", rigs / f"{name}.yaml")
        yield served


def rack(browser, served, width=1280, height=800):
    page = Page(browser, served.url + "/#rack", width=width, height=height)
    page.page.wait_for_selector(".rig-box .save-main")
    expect(page.page.locator(".rigs .rig")).to_have_count(12)
    return page


def box_buttons(p):
    """The five, by what each does, inside the box."""
    box = p.get_by_role("group", name="Rig actions")
    return box, [box.get_by_role("button", name="Stop electric_board"), box.get_by_role("link", name="New rig…"),
                 box.get_by_role("button", name=re.compile("^Save to electric_board")),
                 box.get_by_role("button", name="Save as…"), box.get_by_role("button", name="Revert…")]


def test_the_box_is_at_the_top_of_rigs_with_the_five_in_order_and_no_save_heading(browser, twelve):
    page = rack(browser, twelve)
    p = page.page
    rigs = p.get_by_role("region", name="Rigs")
    # The heading, then the box, then the list: the heading alone over the
    # box. Since #224's part 3 the heading is the "Rigs | Setlists" switch,
    # on Rigs, and the setlists' side after the list is hidden.
    order = rigs.evaluate("""(s) => [...s.children].map((e) => e.tagName === 'H2' ? 'h2:' + e.textContent
      : e.classList.contains('rig-box') ? 'box' : e.querySelector('.rig-list') ? 'list' : e.className)""")
    assert order == ["h2:RigsSetlists", "box", "list", "setlist-panel"], order
    expect(rigs.locator("h2 button", has_text="Rigs")).to_have_attribute("aria-pressed", "true")
    expect(rigs.locator(".setlist-panel")).to_be_hidden()
    box, five = box_buttons(p)
    for button in five:
        expect(button).to_be_visible()
    # The five in reading order, as words of one or two: Stop and New rig…
    # in the first row, Save, Save as… and Revert… in the second.
    shown = box.locator(".rig-act, .save-acts > .save-act")
    expect(shown).to_have_count(5)
    assert [t.strip() for t in shown.all_inner_texts()] == ["Stop", "New rig…", "Save", "Save as…", "Revert…"]
    boxes = [b.bounding_box() for b in five]
    first, second = boxes[:2], boxes[2:]
    assert all(abs(b["y"] - first[0]["y"]) < 1 for b in first) and all(abs(b["y"] - second[0]["y"]) < 1 for b in second)
    assert first[0]["y"] < second[0]["y"]
    assert first[0]["x"] < first[1]["x"] and second[0]["x"] < second[1]["x"] < second[2]["x"]
    # The whole label is each button's name and its title says the rest.
    expect(five[0]).to_have_attribute("title", "Stop electric_board: the sound stops.")
    expect(five[1]).to_have_attribute("title", "Make a new rig")
    expect(five[3]).to_have_attribute("title", "Save electric_board as a new rig")
    expect(five[4]).to_have_attribute("title", "Revert electric_board to a previous save")
    # No SAVE heading: the count of unsaved changes is on Save, in the box.
    expect(p.locator("h2", has_text=re.compile("^SAVE$"))).to_have_count(0)
    expect(p.locator(".changes")).to_have_count(0)
    post(twelve, "/live/bypass", {"processor": "octave", "bypassed": False})
    unsaved_count(p, 1)
    expect(box.locator(".save-main .save-dot")).to_have_text("1")
    expect(five[2]).to_have_accessible_name("Save to electric_board, 1 unsaved change")
    expect(five[2]).to_have_attribute("title", re.compile(r"^1 unsaved change made through the agent since"))
    page.close()


@pytest.mark.parametrize("size", [(1440, 900), (1280, 800)], ids=["1440x900", "1280x800"])
def test_on_a_laptop_the_five_are_in_view_without_scrolling_with_a_dozen_rigs(browser, twelve, size):
    width, height = size
    page = rack(browser, twelve, width, height)
    p = page.page
    post(twelve, "/live/bypass", {"processor": "octave", "bypassed": False})
    unsaved_count(p, 1)
    _, five = box_buttons(p)
    column = p.locator(".side.files")
    # Neither the page nor the column has been scrolled, and none needs to be.
    assert p.evaluate("() => scrollY") == 0
    assert column.evaluate("(c) => c.scrollTop") == 0
    for name, button in zip(FIVE, five):
        b = button.bounding_box()
        assert b["y"] >= 0 and b["y"] + b["height"] <= height, (name, b)
        assert b["x"] >= 0 and b["x"] + b["width"] <= width, (name, b)
        # Smaller than the 48 px they were, still a comfortable click.
        assert 30 <= b["height"] <= 40, (name, b)
    # And at the top of the column, not merely above the fold: the list
    # of a dozen rigs is under them.
    rows = p.locator(".rigs .rig")
    assert five[4].bounding_box()["y"] < rows.first.bounding_box()["y"]
    assert five[4].bounding_box()["y"] + five[4].bounding_box()["height"] < height / 3
    page.close()


@pytest.mark.parametrize("width", [320, 390])
def test_at_phone_width_the_box_keeps_a_thumbs_height_and_fits(browser, twelve, width):
    page = rack(browser, twelve, width, 844)
    p = page.page
    box, five = box_buttons(p)
    for name, button in zip(FIVE, five):
        b = button.bounding_box()
        assert b["height"] >= 44, (name, b)
    expect(p.locator(".rigs .rig").first).to_have_css("min-height", "48px")
    edge = box.bounding_box()
    assert edge["x"] >= 0 and edge["x"] + edge["width"] <= width + 0.5
    wide = p.evaluate("() => [...document.querySelectorAll('#app *')].filter((e) => e.getBoundingClientRect().right > innerWidth + 0.5).map((e) => e.className)")
    assert wide == [], wide
    assert p.evaluate("() => document.documentElement.scrollWidth") <= width
    page.close()


def test_locked_stop_still_asks_stop_and_stops(browser, twelve):
    page = rack(browser, twelve)
    p = page.page
    expect(p.locator("button.lock")).to_have_text("Locked")
    box, five = box_buttons(p)
    five[0].click()
    ask = p.get_by_role("region", name="Activity").get_by_role("group", name="Stop?")
    expect(ask.get_by_role("button")).to_have_text(["Yes", "No"])
    expect(five[0]).to_be_disabled()  # off while it is asked, as before
    ask.get_by_role("button", name="No").click()
    expect(five[0]).to_be_enabled()
    assert twelve.lifecycle.calls == []
    five[0].click()
    p.get_by_role("region", name="Activity").get_by_role("group", name="Stop?").get_by_role("button", name="Yes").click()
    until(lambda: twelve.lifecycle.calls == [["down"]])
    # With none up the box offers Start, the chosen rig in its name.
    start = box.get_by_role("button", name="Start electric_board")
    expect(start).to_have_text("Start")
    expect(start).to_be_enabled()
    # Save, Save as… and Revert… still there, off, with none to save.
    for name in ("Save", "Save as…", "Revert…"):
        expect(box.get_by_role("button", name=name, exact=True)).to_be_disabled()
    page.close()


def test_start_and_switch_are_in_the_box_as_one_word_each(browser):
    with Served(lifecycle=UiLifecycle(up=None)) as served:
        page = Page(browser, served.url + "/#rack")
        p = page.page
        box = p.get_by_role("group", name="Rig actions")
        start = box.get_by_role("button", name="Choose a rig to start")
        expect(start).to_have_text("Start")
        expect(start).to_be_disabled()
        p.locator(".rig", has_text="electric_board").click()
        start = box.get_by_role("button", name="Start electric_board")
        expect(start).to_have_attribute("title", "Start electric_board")
        start.click()
        until(lambda: served.lifecycle.calls == [["up", "electric_board"]])
        expect(box.get_by_role("button", name="Stop electric_board")).to_have_text("Stop")
        p.locator(".rig", has_text="electric-delay").click()
        switch = box.get_by_role("button", name="Switch to electric-delay")
        expect(switch).to_have_text("Switch")
        expect(box.locator(".rig-act")).to_have_text(["Switch", "Stop", "New rig…"])
        page.close()


def test_locked_new_rig_opens_the_new_rig_screen(browser, twelve):
    page = rack(browser, twelve)
    p = page.page
    expect(p.locator("button.lock")).to_have_text("Locked")
    _, five = box_buttons(p)
    expect(five[1]).to_have_attribute("href", "#new-rig")
    five[1].click()
    expect(p.locator("h1.rig-name")).to_have_text("New rig")
    expect(p.locator("form.new-rig-form")).to_be_visible()
    page.close()


def test_locked_save_writes_the_file_and_says_so_in_the_activity_bar(browser, twelve):
    page = rack(browser, twelve)
    p = page.page
    expect(p.locator("button.lock")).to_have_text("Locked")
    drive = slider(p, "overdrive Drive")
    drive.focus()
    for _ in range(10):
        p.keyboard.press("ArrowDown")
    unsaved_count(p, 1)
    _, five = box_buttons(p)
    five[2].click()
    expect(p.locator(".activity .save-result.ok")).to_contain_text("Saved electric_board")
    assert abs(rig_file(twelve)["channels"][0]["chain"][0]["parameters"]["Drive"] - 0.52) < 1e-6
    unsaved_count(p, 0)
    # The last save's time, in the box under the buttons.
    expect(p.get_by_role("group", name="Rig actions").locator(".last-save")).to_have_text(re.compile("^Saved "))
    page.close()


def test_locked_save_as_opens_its_form_in_the_box_and_writes_a_new_rig(browser, twelve):
    page = rack(browser, twelve)
    p = page.page
    expect(p.locator("button.lock")).to_have_text("Locked")
    box, five = box_buttons(p)
    five[3].click()
    expect(five[3]).to_have_attribute("aria-expanded", "true")
    name = box.get_by_label("Name", exact=True)
    name.fill("board-two")
    box.get_by_role("button", name="Save as board-two").click()
    expect(p.locator(".activity .save-result.ok")).to_contain_text("Saved as board-two")
    assert twelve.save.state["rig"] == "config/rigs/board-two.yaml"
    expect(p.locator(".rig", has_text="board-two")).to_contain_text("up")
    expect(box.get_by_label("Name", exact=True)).to_have_count(0)
    page.close()


def test_locked_revert_lists_its_points_in_the_box_and_one_tap_reverts(browser, twelve):
    page = rack(browser, twelve)
    p = page.page
    expect(p.locator("button.lock")).to_have_text("Locked")
    path = twelve.save.root / "config" / "rigs" / "electric_board.yaml"
    box, five = box_buttons(p)
    post(twelve, "/live/bypass", {"processor": "octave", "bypassed": False})
    unsaved_count(p, 1)
    five[2].click()  # a save, so the file differs from its commit
    expect(p.locator(".activity .save-result.ok")).to_contain_text("Saved electric_board")
    saved = path.read_bytes()
    five[4].click()
    expect(five[4]).to_have_attribute("aria-expanded", "true")
    panel = box.get_by_role("group", name="Revert electric_board to a previous save")
    point = panel.locator("button.revert-point", has_text="Commit").first
    expect(point).to_be_visible()
    point.click()
    expect(p.locator(".activity .save-result.ok")).to_contain_text("Reverted electric_board")
    until(lambda: path.read_bytes() != saved)
    page.close()
