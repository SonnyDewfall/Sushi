"""Three of the old page's behaviours the desk (`#desk`) lacked, each given a
desk home (the owner, 6 Dec 2026), each in its own commit, laid out as the
other desk tests are: rig.js's decision imported into a bare page and
called where there is one, then the desk in Chromium against a real agent
over the stand-ins (`ui_fake`), then the rule the desk is built to
(REAL-RIG.md section 3, "nothing moves"): `assert_holds`, strict.

- RIGBOX (#257): New rig, Save as and Revert in sight without scrolling in
  the Rigs tab with a dozen rigs, on a laptop (1440x900) and on a phone
  (390x844, 320x568), each working as it did. The old rig box's tests
  (test_ui_rig_box.py, its `twelve`) on the desk.

Not here: the real rig, Carla and a real phone.
"""

from __future__ import annotations

import re
import shutil

import pytest

pytest.importorskip("aiohttp")

from layout_hold import assert_holds  # noqa: E402
from test_ui import Page, blank, browser, expect, rigjs, served  # noqa: E402,F401
from test_ui_desk import LONG_ARM_MS, until  # noqa: E402
from test_ui_desk_left import posts  # noqa: E402
from test_ui_desk_phone import phone_page  # noqa: E402
from ui_fake import Served  # noqa: E402

from sushi_rig import agent_client  # noqa: E402

LAPTOP = (1440, 900)
SIZES = [pytest.param(LAPTOP, id="1440x900"), pytest.param((390, 844), id="390x844"),
         pytest.param((320, 568), id="320x568")]


def gaps_page(browser, s, size, edit=False):
    """`#desk` over `s` at `size`, drawn: a laptop's page, or past the
    phone's width a phone's browser (`phone_page`, stacked). In Edit where
    asked, Edit's first press and an armed key held long."""
    width, height = size
    if width <= 932:
        return phone_page(browser, s, size, edit=edit)
    page = Page(browser, s.url + "/#desk", width=width, height=height)
    p = page.page
    p.add_init_script(f"window.SUSHI_TEST_UNLOCK_MS = {LONG_ARM_MS}; window.SUSHI_TEST_ARM_MS = {LONG_ARM_MS};")
    p.evaluate("() => localStorage.setItem('sushi-rig.visualiser', JSON.stringify({ on: false }))")
    p.evaluate(f"() => localStorage.setItem('sushi-rig.locked', '{'off' if edit else 'on'}')")
    p.reload()
    expect(p.locator(".desk-rig-word")).to_have_text(re.compile(r"^Up "))
    expect(p.locator(".desk-rack .desk-tab").first).to_have_text("board")
    return page


def panel(p):
    return p.locator("#desk-panel")


def key(p, id_):
    return p.locator(f'#desk-panel [data-key="{id_}"]')


def line(p):
    return p.locator(".desk-msg-text")


def no_sideways(p):
    assert p.evaluate("() => document.documentElement.scrollWidth <= innerWidth")


# --------------------------------------------------------------------------- #
# RIGBOX: New rig, Save as and Revert in sight with a dozen rigs
# --------------------------------------------------------------------------- #

# Eleven more rigs beside the stand-in's electric_board: twelve listed, as
# the old rig box's `twelve` has them (the owner's config/rigs/ has eleven).
MORE = ["acoustic_di", "ambient_pads", "bass_live", "clean_jazz", "crunch_rhythm", "dub_echo",
        "electric-delay", "lead_solo", "octave_fuzz", "shoegaze_wall", "vocal_only"]


@pytest.fixture
def twelve():
    """A rig up with a file to save, and twelve rigs in config/rigs/."""
    with Served(save=True) as served:
        rigs = served.save.root / "config" / "rigs"
        for name in MORE:
            shutil.copy(rigs / "electric_board.yaml", rigs / f"{name}.yaml")
        yield served


def rigs_open(p):
    """The Rigs tab opened from the Rig plate's well, its twelve rigs and
    the running rig's saves drawn."""
    p.locator('[data-opener="rig"]').click()
    expect(panel(p)).to_be_visible()
    expect(p.locator('.desk-panel-tab[data-tab="rigs"]')).to_have_attribute("aria-selected", "true")
    expect(p.locator("#desk-panel .desk-lib-rigs .desk-lib-item[data-rig]")).to_have_count(12)
    expect(p.locator('#desk-panel [data-key^="r:rev:"]').first).to_have_text("Revert", timeout=10000)


# The three, by what each is: New rig's key, Save as's field and key, and
# Revert's heading and the key of its newest save.
THREE = {
    "New rig": '#desk-panel [data-key="r:newrig"]',
    "Save as's name": '#desk-panel input[name="desk-save-as"]',
    "Save as": '#desk-panel [data-key="r:saveas"]',
    "Revert's heading": "#desk-panel .desk-lib-revert h3",
    "Revert": "#desk-panel .desk-lib-revert .desk-lib-list > :first-child .desk-lib-key",
}


@pytest.mark.parametrize("size", SIZES)
def test_new_rig_save_as_and_revert_are_in_sight_without_scrolling_with_a_dozen_rigs(browser, twelve, size):
    """The old rig box's two tests of where the keys are
    (test_on_a_laptop_the_five_are_in_view_without_scrolling_with_a_dozen_rigs,
    test_at_phone_width_the_box_keeps_a_thumbs_height_and_fits), on the
    desk, in the Rigs tab once it is open: New rig, Save as and Revert's
    newest save on the screen and in the panel's sight, nothing scrolled, a
    thumb high, and nothing past the window's side. The list of rigs takes
    what is left and scrolls in itself, a row of it at least in sight. On
    master the three were under the twelve, below the window."""
    width, height = size
    page = gaps_page(browser, twelve, size)
    p = page.page
    rigs_open(p)
    scroll = p.locator("#desk-panel .desk-panel-scroll")
    sight = scroll.evaluate("(e) => { const r = e.getBoundingClientRect(); return {top: r.top, bottom: r.bottom}; }")
    assert p.evaluate("() => scrollY") == 0
    assert scroll.evaluate("(e) => e.scrollTop") == 0
    for name, sel in THREE.items():
        b = p.locator(sel).bounding_box()
        assert b is not None, name
        assert b["x"] >= 0 and b["x"] + b["width"] <= width + 0.5, (name, b)
        assert b["y"] >= 0 and b["y"] + b["height"] <= height + 0.5, (name, b)
        assert b["y"] >= sight["top"] - 0.5 and b["y"] + b["height"] <= sight["bottom"] + 0.5, (name, b, sight)
        if name != "Revert's heading":
            assert b["height"] >= 44, (name, b)
    # The list scrolls in itself, a whole row of it in sight at least.
    rigs = p.locator("#desk-panel .desk-lib-rigs > .desk-lib-list")
    got = rigs.evaluate("""(e) => { const r = e.getBoundingClientRect();
        const rows = [...e.querySelectorAll('[data-rig]')].map((x) => x.getBoundingClientRect());
        return {scrolls: e.scrollHeight > e.clientHeight + 1, whole: rows.filter((x) => x.top >= r.top - 0.5 && x.bottom <= r.bottom + 0.5).length}; }""")
    assert got["scrolls"] and got["whole"] >= 1, got
    # The last of the twelve is reached in the list, the panel not scrolled for it.
    last = p.locator('#desk-panel [data-rig="vocal_only"] [data-key="r:go:vocal_only"]')
    last.scroll_into_view_if_needed()
    b = last.bounding_box()
    assert b["y"] >= sight["top"] - 0.5 and b["y"] + b["height"] <= sight["bottom"] + 0.5, b
    assert scroll.evaluate("(e) => e.scrollTop") == 0
    assert p.evaluate("() => scrollY") == 0
    for name, sel in THREE.items():
        b = p.locator(sel).bounding_box()
        assert b["y"] + b["height"] <= sight["bottom"] + 0.5, ("still in sight", name, b)
    no_sideways(p)
    page.close()


def test_with_few_rigs_the_list_is_whole_and_the_three_under_it_as_before(browser):
    """Fewer rigs than fill the room: the list does not scroll, and New rig,
    Save as and Revert are under it, in that order, as they were."""
    with Served(save=True) as s:
        page = gaps_page(browser, s, LAPTOP)
        p = page.page
        p.locator('[data-opener="rig"]').click()
        expect(p.locator("#desk-panel .desk-lib-rigs .desk-lib-item[data-rig]")).to_have_count(1)
        expect(p.locator('#desk-panel [data-key^="r:rev:"]').first).to_have_text("Revert", timeout=10000)
        rigs = p.locator("#desk-panel .desk-lib-rigs > .desk-lib-list")
        assert rigs.evaluate("(e) => e.scrollHeight <= e.clientHeight")
        ys = [p.locator(sel).bounding_box()["y"] for sel in (
            '#desk-panel [data-rig="electric_board"]', THREE["New rig"], THREE["Save as"], THREE["Revert"])]
        assert ys == sorted(ys), ys
        page.close()


@pytest.mark.parametrize("size", [pytest.param(LAPTOP, id="1440x900"), pytest.param((320, 568), id="320x568")])
def test_with_a_dozen_rigs_new_rig_save_as_and_revert_each_work_as_they_did(browser, twelve, size):
    """The old box's three tests of what each does, on the desk with twelve
    rigs: New rig opens its form under it, nothing above it moving, and
    closes it; Revert reverts the file to its commit at one press; Save as
    writes a new rig, which is then the one up, and is listed."""
    rigs = twelve.save.root / "config" / "rigs"
    path = rigs / "electric_board.yaml"
    # A save, so the file differs from its commit.
    status, answer = agent_client.ask(twelve.url, "POST", "/live/bypass", {"processor": "delay", "bypassed": True})
    assert status == 200 and answer["ok"], answer
    status, answer = agent_client.ask(twelve.url, "POST", "/rig/save", {})
    assert status == 200 and answer["ok"], answer
    saved = path.read_bytes()
    page = gaps_page(browser, twelve, size, edit=True)
    p = page.page
    sent = posts(p, "/r")
    rigs_open(p)
    scroll = p.locator("#desk-panel .desk-panel-scroll")
    # New rig: its form, opened under it.
    above = {"New rig": THREE["New rig"], "list": "#desk-panel .desk-lib-rigs > .desk-lib-list"}
    before = {name: p.locator(sel).bounding_box() for name, sel in above.items()}
    new = key(p, "r:newrig")
    new.click()
    expect(p.locator("#desk-panel .desk-newrig")).to_be_visible()
    expect(new).to_have_text("Close form")
    assert {name: p.locator(sel).bounding_box() for name, sel in above.items()} == before
    assert p.locator("#desk-panel .desk-newrig").bounding_box()["y"] > before["New rig"]["y"]
    new.click()
    expect(p.locator("#desk-panel .desk-newrig")).to_be_hidden()
    assert scroll.evaluate("(e) => e.scrollTop") == 0
    # Revert: to the commit, at one press.
    commit = p.locator("#desk-panel .desk-lib-revert [data-point]", has_text="Commit").first.locator(".desk-lib-key")
    expect(commit).to_have_text("Revert")
    commit.click()
    until(lambda: path.read_bytes() != saved)
    expect(line(p)).to_have_text(re.compile(r"^Reverted electric_board"))
    # Save as: a new rig of what plays, at once; listed, and the rig up.
    p.locator(THREE["Save as's name"]).fill("board-two")
    key(p, "r:saveas").click()
    until(lambda: (rigs / "board-two.yaml").exists())
    assert ("rig/save", {"name": "board-two"}) in sent
    expect(p.locator('#desk-panel [data-rig="board-two"]')).to_have_count(1)
    expect(p.locator(".desk-rig-name")).to_have_text("board-two")
    expect(p.locator(THREE["Save as's name"])).to_have_value("")
    page.close()


@pytest.mark.parametrize("size", [pytest.param(LAPTOP, id="1440x900"), pytest.param((390, 844), id="390x844")])
def test_nothing_moves_in_the_rigs_tab_with_a_dozen_rigs(browser, twelve, size):
    """The three, the list and the rows in sight, where they were and the
    size they were, through Save as named, Play and Edit (on the laptop),
    and a new rig
    saved (a row more in the list, Revert's list read again for it).
    `assert_holds`, strict; on a phone the window put back before each
    measurement."""
    page = gaps_page(browser, twelve, size, edit=True)
    p = page.page
    rigs_open(p)
    field = p.locator(THREE["Save as's name"])
    points = p.locator("#desk-panel .desk-lib-revert [data-point]")
    expect(points.first).to_be_visible()

    def named(p):
        field.fill("fresh")
        expect(key(p, "r:saveas")).to_have_attribute("aria-label", "Save electric_board as fresh")

    def unnamed(p):
        field.fill("")
        expect(key(p, "r:saveas")).to_have_attribute("aria-label", "Save electric_board as a new rig")

    def saved_as(p):
        field.fill("board-two")
        key(p, "r:saveas").click()
        expect(p.locator('#desk-panel [data-rig="board-two"]')).to_have_count(1)
        expect(p.locator(".desk-rig-name")).to_have_text("board-two")
        expect(points.first).to_contain_text("Saved", timeout=10000)

    def play(p):
        p.locator(".desk-play").click()
        expect(key(p, "r:del:acoustic_di")).to_have_class(re.compile(r"\bheld\b"))

    def edit(p):
        p.locator(".desk-edit").click()
        p.locator(".desk-edit").click()
        expect(key(p, "r:del:acoustic_di")).not_to_have_class(re.compile(r"\bheld\b"))

    controls = {**THREE, "rigs": "#desk-panel .desk-lib-rigs > .desk-lib-list",
                **{f"{w} {n}": f'#desk-panel [data-key="r:{k}:{n}"]' for n in ("acoustic_di", "ambient_pads")
                   for w, k in (("go", "go"), ("delete", "del"))}}
    how = {} if size == LAPTOP else {"restore_scroll": True}
    # (On a phone the panel is over the window and the page under it inert:
    # Play is not pressed there with it open.)
    play_edit = {"Play": (play, edit)} if size == LAPTOP else {}
    got = assert_holds(p, controls, {"Save as named": (named, unnamed), **play_edit, "saved as a new rig": saved_as}, **how)
    assert got.never_seen == [], got.never_seen
    page.close()
