"""Three of the old page's behaviours the desk (`#desk`) lacked, each given a
desk home (the owner, 6 Dec 2026), each in its own commit, laid out as the
other desk tests are: rig.js's decision imported into a bare page and
called where there is one, then the desk in Chromium against a real agent
over the stand-ins (`ui_fake`), then the rule the desk is built to
(REAL-RIG.md section 3, "nothing moves"): `assert_holds`, strict.

- RIGBOX (#257): New rig, Save as… and Revert… one row at the top of the
  Rigs tab, above the rigs, in sight without scrolling with a dozen rigs on
  a laptop and on a phone, each opening its part under the row and working
  as it did. The old rig box's tests (test_ui_rig_box.py, its `twelve`) on
  the desk.
- AMPALONE: the amp's unit on its own while no chain of this run has been
  read (Sushi not answering from the first poll, or a new run's first
  polls), its levels still turned; in its tab once the chains come, never
  moved from under a hand. The old rack's
  test_a_failed_live_keeps_the_amp_card_where_it_is_and_a_drag_on_its_fader
  and test_the_amps_tab_waits_for_the_new_runs_own_tabs (test_ui_tabs.py),
  on the desk.
- PLACEGONE: Plugins' Add refused, saying so, where the place chosen (after
  a plugin) has gone from the chain, nothing in the open tab moving and
  nothing added, until another place is chosen; with none chosen, the
  chain's end as before. The old drawer's "delay is no longer on board"
  (test_ui_library.py), on the desk.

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
from test_ui_desk_left import posts, press_held, settled  # noqa: E402
from test_ui_desk_library import lib_page, lib_served, pumped_until  # noqa: E402
from test_ui_desk_phone import phone_page  # noqa: E402
from ui_fake import MDA_DELAY, Served, fixture_library  # noqa: E402

from sushi_rig import agent_client  # noqa: E402

LAPTOP = (1440, 900)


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
# RIGBOX: New rig, Save as… and Revert… one row above a dozen rigs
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
    the running rig's saves read."""
    p.locator('[data-opener="rig"]').click()
    expect(panel(p)).to_be_visible()
    expect(p.locator('.desk-panel-tab[data-tab="rigs"]')).to_have_attribute("aria-selected", "true")
    expect(p.locator("#desk-panel .desk-lib-rigs .desk-lib-item[data-rig]")).to_have_count(12)
    expect(p.locator('#desk-panel [data-key^="r:rev:"]').first).to_have_text("Revert", timeout=10000)


# The row of three, by what each is.
THREE = {
    "New rig": '#desk-panel [data-key="r:newrig"]',
    "Save as…": '#desk-panel [data-key="r:open:saveas"]',
    "Revert…": '#desk-panel [data-key="r:open:revert"]',
}
ROW = "#desk-panel .desk-rig-keys"
RIG_LIST = "#desk-panel .desk-lib-rigs > .desk-lib-list"
FIRST_SAVE = "#desk-panel .desk-lib-revert .desk-lib-list > :first-child .desk-lib-key"
ALL_SIZES = [(1440, 900), (1280, 800), (390, 844), (375, 667), (360, 640), (320, 568), (320, 480), (844, 390)]


def test_the_rigs_tabs_row_opens_one_part_at_a_time_and_says_which(blank):
    """RIGBOX's decision (the review of #319, S4: the old rig box's row):
    New rig, Save as… and Revert…, one part open under them at a time, a
    second press closing it; Save as… and Revert… live in Play, each
    saying what it opens and that it is open."""
    got = rigjs(blank, """
      const O = (open, press) => R.deskRigOpen(open, press);
      const save = {running: 'electric_board', blocked: null, note: null, saveAs: {disabled: false}};
      return {
        parts: R.DESK_RIG_PARTS,
        open: [O(null, 'saveas'), O('saveas', 'saveas'), O('saveas', 'revert'), O('new', 'saveas'), O('revert', 'new'),
               O('revert', 'nothing'), O('nothing', 'nothing')],
        shut: R.deskRigOpeners(null, {running: 'electric_board'}),
        saveAs: R.deskRigOpeners('saveas', {running: 'electric_board'}),
        noRig: R.deskRigOpeners('revert'),
        newRig: [R.deskRigFile(save, {}).newRig, R.deskRigFile(save, {newOpen: true}).newRig],
      };""")
    assert got["parts"] == ["new", "saveas", "revert"]
    assert got["open"] == ["saveas", None, "revert", "saveas", "new", "revert", None]
    shut, opened, no_rig = got["shut"], got["saveAs"], got["noRig"]
    assert (shut["saveAs"]["label"], shut["revert"]["label"]) == ("Save as…", "Revert…")
    assert (shut["saveAs"]["expanded"], shut["revert"]["expanded"]) == (False, False)
    assert shut["saveAs"]["title"] == "Save electric_board as a new rig: its name and Save as, under these keys."
    assert shut["revert"]["title"] == "electric_board's saves, each with its Revert, under these keys."
    assert (opened["saveAs"]["expanded"], opened["revert"]["expanded"]) == (True, False)
    assert opened["saveAs"]["title"].endswith("\nOpen: press to close.")
    assert no_rig["revert"]["expanded"] is True and no_rig["revert"]["title"].startswith("The rig's saves")
    for k in (shut["saveAs"], shut["revert"]):
        assert k["held"] is None and k["off"] is None, "looking is live, in Play too"
    assert [k["expanded"] for k in got["newRig"]] == [False, True]
    assert [k["label"] for k in got["newRig"]] == ["New rig", "Close form"]


def boxes(p, sels):
    return {name: p.locator(sel).bounding_box() for name, sel in sels.items()}


@pytest.mark.parametrize("size", ALL_SIZES, ids=[f"{w}x{h}" for w, h in ALL_SIZES])
def test_new_rig_save_as_and_revert_are_one_row_in_sight_above_a_dozen_rigs(browser, twelve, size):
    """The old rig box's two tests of where the keys are
    (test_on_a_laptop_the_five_are_in_view_without_scrolling_with_a_dozen_rigs,
    test_at_phone_width_the_box_keeps_a_thumbs_height_and_fits), on the
    desk, in the Rigs tab once it is open, at a laptop's sizes, a phone's
    upright and one on its side: New rig, Save as… and Revert… one row at
    the top of the tab, above the twelve, on the screen and in the panel's
    sight with nothing scrolled, each a thumb high and a third of the row,
    their words whole, and nothing past the window's side. The list has no
    scroll of its own: the panel scrolls to its last rig. On master the
    three were under the twelve, below the window."""
    width, height = size
    page = gaps_page(browser, twelve, size)
    p = page.page
    rigs_open(p)
    scroll = p.locator("#desk-panel .desk-panel-scroll")
    sight = scroll.evaluate("(e) => { const r = e.getBoundingClientRect(); return {top: r.top, bottom: r.bottom}; }")
    assert p.evaluate("() => scrollY") == 0
    assert scroll.evaluate("(e) => e.scrollTop") == 0
    expect(p.locator(f"{ROW} > .desk-lib-key")).to_have_text(["New rig", "Save as…", "Revert…"])
    got = boxes(p, THREE)
    row = p.locator(ROW).bounding_box()
    for name, b in got.items():
        assert b["x"] >= 0 and b["x"] + b["width"] <= width + 0.5, (name, b)
        assert b["y"] >= 0 and b["y"] + b["height"] <= height + 0.5, (name, b)
        assert b["y"] >= sight["top"] - 0.5 and b["y"] + b["height"] <= sight["bottom"] + 0.5, (name, b, sight)
        assert b["height"] >= 44 and b["width"] >= 44, (name, b)
    new, save_as, revert = got.values()
    assert new["y"] == save_as["y"] == revert["y"], "one row"
    assert new["x"] < save_as["x"] < revert["x"]
    assert max(b["width"] for b in got.values()) - min(b["width"] for b in got.values()) <= 1, "a third each"
    assert abs(new["x"] - row["x"]) <= 0.5 and abs(revert["x"] + revert["width"] - (row["x"] + row["width"])) <= 0.5
    rigs = p.locator(RIG_LIST)
    lb = rigs.bounding_box()
    assert abs(row["x"] - lb["x"]) <= 0.5 and abs(row["width"] - lb["width"]) <= 0.5, "the row is the list's width"
    assert row["y"] + row["height"] <= p.locator('#desk-panel [data-rig="acoustic_di"]').bounding_box()["y"], "above the rigs"
    assert p.eval_on_selector_all(f"{ROW} > .desk-lib-key", "(els) => els.every((e) => e.scrollWidth <= e.clientWidth)"), "words whole"
    # No scroll of the list's own: the panel scrolls to the last rig.
    assert rigs.evaluate("(e) => getComputedStyle(e).overflowY === 'visible' && e.scrollHeight <= e.clientHeight + 1")
    last = p.locator('#desk-panel [data-rig="vocal_only"] [data-key="r:go:vocal_only"]')
    last.scroll_into_view_if_needed()
    b = last.bounding_box()
    assert b["y"] >= sight["top"] - 0.5 and b["y"] + b["height"] <= sight["bottom"] + 0.5, b
    no_sideways(p)
    page.close()


def test_with_one_rig_the_row_and_the_rigs_keys_end_at_the_same_edge(browser):
    """The review of #319 (N1): with one rig, the row of three and the
    rig's own keys end at the section's right edge, together, as they do
    with a dozen; nothing ragged for a scrollbar's room."""
    with Served(save=True) as s:
        page = gaps_page(browser, s, LAPTOP)
        p = page.page
        p.locator('[data-opener="rig"]').click()
        expect(p.locator("#desk-panel .desk-lib-rigs .desk-lib-item[data-rig]")).to_have_count(1)
        right = lambda sel: (lambda b: b["x"] + b["width"])(p.locator(sel).bounding_box())  # noqa: E731
        edge = right(RIG_LIST)
        assert abs(right(THREE["Revert…"]) - edge) <= 0.5
        assert abs(right('#desk-panel [data-key="r:del:electric_board"]') - edge) <= 0.5
        page.close()


@pytest.mark.parametrize("size", [pytest.param(LAPTOP, id="1440x900"), pytest.param((320, 568), id="320x568")])
def test_with_a_dozen_rigs_new_rig_save_as_and_revert_each_work_as_they_did(browser, twelve, size):
    """The old box's three tests of what each does, on the desk with twelve
    rigs: each key opens its part under the row, nothing above the part
    moving, says it is open, and a second press closes it; one part at a
    time. New rig: its form. Revert…: the saves, Revert reverting the file
    to its commit at one press. Save as…: its name and key, Save as writing
    a new rig, which is then the one up, and is listed."""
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
    above = {**THREE, "rigs tab": '.desk-panel-tab[data-tab="rigs"]', "close": "#desk-panel .desk-panel-close"}
    before = boxes(p, above)
    row_bottom = p.locator(ROW).bounding_box()
    row_bottom = row_bottom["y"] + row_bottom["height"]
    form, save_part, revert_part = (p.locator(sel) for sel in (
        "#desk-panel .desk-newrig", "#desk-panel .desk-lib-saveas", "#desk-panel .desk-lib-revert"))
    for part in (form, save_part, revert_part):
        expect(part).to_be_hidden()

    def under_the_row(part):
        b = part.bounding_box()
        assert b["y"] >= row_bottom, b
        assert b["y"] + b["height"] <= p.locator('#desk-panel [data-rig="acoustic_di"]').bounding_box()["y"]
        assert boxes(p, above) == before, "nothing above it moved"

    # New rig: its form, opened under the row, and closed.
    new = key(p, "r:newrig")
    new.click()
    expect(form).to_be_visible()
    expect(new).to_have_text("Close form")
    expect(new).to_have_attribute("aria-expanded", "true")
    assert new.evaluate("(e) => e.scrollWidth <= e.clientWidth"), "Close form whole"
    under_the_row(form)
    new.click()
    expect(form).to_be_hidden()
    expect(new).to_have_attribute("aria-expanded", "false")
    # Revert…: the saves; Revert to the commit at one press.
    opener = key(p, "r:open:revert")
    opener.click()
    expect(revert_part).to_be_visible()
    expect(opener).to_have_attribute("aria-expanded", "true")
    expect(opener).to_have_class(re.compile(r"\bopen\b"))
    under_the_row(revert_part)
    commit = p.locator("#desk-panel .desk-lib-revert [data-point]", has_text="Commit").first.locator(".desk-lib-key")
    expect(commit).to_have_text("Revert")
    commit.click()
    until(lambda: path.read_bytes() != saved)
    expect(line(p)).to_have_text(re.compile(r"^Reverted electric_board"))
    # Save as…: one part at a time, the saves closed as it opens.
    opener = key(p, "r:open:saveas")
    opener.click()
    expect(save_part).to_be_visible()
    expect(revert_part).to_be_hidden()
    expect(key(p, "r:open:revert")).to_have_attribute("aria-expanded", "false")
    expect(opener).to_have_attribute("aria-expanded", "true")
    under_the_row(save_part)
    name = p.locator('#desk-panel input[name="desk-save-as"]')
    name.fill("board-two")
    key(p, "r:saveas").click()
    until(lambda: (rigs / "board-two.yaml").exists())
    pumped_until(p, lambda: ("rig/save", {"name": "board-two"}) in sent)
    expect(p.locator('#desk-panel [data-rig="board-two"]')).to_have_count(1)
    expect(p.locator(".desk-rig-name")).to_have_text("board-two")
    expect(name).to_have_value("")
    opener.click()
    expect(save_part).to_be_hidden()
    assert scroll.evaluate("(e) => e.scrollTop") == 0
    assert boxes(p, above) == before
    page.close()


@pytest.mark.parametrize("size", [pytest.param(LAPTOP, id="1440x900"), pytest.param((390, 844), id="390x844")])
@pytest.mark.usefixtures("desk_skin")
def test_nothing_moves_in_the_rigs_tab_with_a_dozen_rigs(browser, twelve, size):
    """`assert_holds`, strict; on a phone the window put back before each
    measurement. The tab's head and the row of three, where they were and
    the size they were, through each part opened and closed, Save as named,
    Play and Edit (on the laptop), and a new rig saved. Then Save as open,
    the row and the rows of rigs in sight through Save as named, Play and
    Edit, and a new rig saved (a row more, after the two walked)."""
    page = gaps_page(browser, twelve, size, edit=True)
    p = page.page
    rigs_open(p)
    field = p.locator('#desk-panel input[name="desk-save-as"]')

    def opened(id_, part):
        def enter(p):
            key(p, id_).click()
            expect(p.locator(part)).to_be_visible()

        def leave(p):
            key(p, id_).click()
            expect(p.locator(part)).to_be_hidden()
        return enter, leave

    def up(p):
        return p.locator(".desk-rig-name").inner_text()

    def named(p):
        field.fill("fresh")
        expect(key(p, "r:saveas")).to_have_attribute("aria-label", f"Save {up(p)} as fresh")

    def unnamed(p):
        field.fill("")
        expect(key(p, "r:saveas")).to_have_attribute("aria-label", f"Save {up(p)} as a new rig")

    def open_and_named(p):
        opened("r:open:saveas", "#desk-panel .desk-lib-saveas")[0](p)
        named(p)

    def unnamed_and_shut(p):
        unnamed(p)
        opened("r:open:saveas", "#desk-panel .desk-lib-saveas")[1](p)

    def saved_as(name):
        def go(p):
            field.fill(name)
            key(p, "r:saveas").click()
            expect(p.locator(f'#desk-panel [data-rig="{name}"]')).to_have_count(1)
            expect(p.locator(".desk-rig-name")).to_have_text(name)
        return go

    def open_saved_shut(p):
        opened("r:open:saveas", "#desk-panel .desk-lib-saveas")[0](p)
        saved_as("board-two")(p)
        opened("r:open:saveas", "#desk-panel .desk-lib-saveas")[1](p)

    def play(p):
        p.locator(".desk-play").click()
        expect(key(p, "r:del:acoustic_di")).to_have_class(re.compile(r"\bheld\b"))

    def edit(p):
        p.locator(".desk-edit").click()
        p.locator(".desk-edit").click()
        expect(key(p, "r:del:acoustic_di")).not_to_have_class(re.compile(r"\bheld\b"))

    how = {} if size == LAPTOP else {"restore_scroll": True}
    # (On a phone the panel is over the window and the page under it inert:
    # Play is not pressed there with it open.)
    play_edit = {"Play": (play, edit)} if size == LAPTOP else {}
    head = {**THREE, "rigs tab": '.desk-panel-tab[data-tab="rigs"]', "close": "#desk-panel .desk-panel-close",
            "heading": "#desk-panel .desk-lib-rigs h3"}
    got = assert_holds(p, head, {"New rig open": opened("r:newrig", "#desk-panel .desk-newrig"),
                                 "Revert… open": opened("r:open:revert", "#desk-panel .desk-lib-revert"),
                                 "Save as… open and named": (open_and_named, unnamed_and_shut), **play_edit,
                                 "saved as a new rig": open_saved_shut}, **how)
    assert got.never_seen == [], got.never_seen
    key(p, "r:open:saveas").click()
    expect(field).to_be_visible()
    rows = {**head, **{f"{w} {n}": f'#desk-panel [data-key="r:{k}:{n}"]' for n in ("acoustic_di", "ambient_pads")
                       for w, k in (("go", "go"), ("delete", "del"))}}
    got = assert_holds(p, rows, {"Save as named": (named, unnamed), **play_edit, "saved as a new rig": saved_as("board-three")},
                       **how)
    assert got.never_seen == [], got.never_seen
    page.close()


# --------------------------------------------------------------------------- #
# AMPALONE: the amp on its own while no chain of this run has been read
# --------------------------------------------------------------------------- #

def test_the_amp_is_alone_only_while_no_chain_of_this_run_is_read_and_sushi_did_not_answer(blank):
    got = rigjs(blank, """
      const A = (o) => R.deskAmpAlone(o);
      return {
        failed: A({has: true, failed: true}),
        noAmp: A({has: false, failed: true}),
        kept: A({has: true, kept: true, failed: true}),
        notAsked: A({has: true}),
        heldAfter: A({has: true, held: true, was: true}),
        heldFirst: A({has: true, held: true, was: false}),
        pressed: A({has: true, pressed: true, was: true}),
        pressedNotAlone: A({has: true, pressed: true, was: false}),
        none: A(),
        pins: R.deskRackPins(null, {alone: true}),
        pinsTab: R.deskRackPins({id: 'vocal'}, {ampOn: 'board', amp: true, alone: true}),
        pinsNone: R.deskRackPins(null),
      };""")
    assert got["failed"] is True, "Sushi asked and not answering, the rig with an amp: alone"
    assert got["noAmp"] is False and got["kept"] is False and got["notAsked"] is False and got["none"] is False
    # Once a chain is read: alone while it is held back for its first draw,
    # or while a hand is on the amp's dial, never first shown for either.
    assert got["heldAfter"] is True and got["heldFirst"] is False
    assert got["pressed"] is True and got["pressedNotAlone"] is False
    assert got["pins"] == {"amp": True, "limiter": False, "places": 7}, "the amp and seven blank places"
    assert got["pinsTab"] == {"amp": True, "limiter": False, "places": 7}
    assert got["pinsNone"] == {"amp": False, "limiter": False, "places": 8}



def test_the_amp_alone_stays_through_a_poll_unanswered_and_a_busy_spell_of_its_own_run(blank):
    """The review of the amp on its own (S2): once alone it is kept while
    nothing is known (/health failing) and while the agent is busy on the
    run it went alone on, as the chains are kept through both; another run,
    the rig down or without an amp, or a chain read, takes it away. Never
    first shown for either."""
    got = rigjs(blank, """
      const A = (o) => R.deskAmpAlone(o);
      return {
        unknown: A({known: false, was: true}),
        unknownFirst: A({known: false, was: false}),
        unknownKept: A({known: false, kept: true, was: true}),
        busy: A({has: true, busy: true, sameRun: true, was: true}),
        busyFirst: A({has: true, busy: true, sameRun: true, was: false}),
        busyOtherRun: A({has: true, busy: true, sameRun: false, was: true}),
        down: A({has: false, busy: true, sameRun: true, was: true}),
        read: A({has: true, kept: true, busy: true, sameRun: true, was: true}),
        answering: A({has: true, sameRun: true, was: true}),
      };""")
    assert got["unknown"] is True and got["busy"] is True, "kept through both"
    assert got["unknownFirst"] is False and got["busyFirst"] is False, "never first shown for either"
    assert got["busyOtherRun"] is False and got["down"] is False and got["read"] is False and got["unknownKept"] is False
    assert got["answering"] is False, "Sushi answering, not held back, no hand: in its tab"


MORE_OFF = "Sushi is not answering: the amp's panel opens once its chain is read. Its levels are on its unit."


def test_the_amps_more_is_off_while_it_is_alone_and_plays_reason_comes_first(blank):
    """The review of the amp on its own (S1): its panel is a run's, so More
    on the amp alone would close as it opened. Off there, its word More, a
    press saying "Not yet", why in its title; Play's hold first; once in
    its tab, as it was."""
    got = rigjs(blank, """return {
        alone: R.deskAmpMore({alone: true}),
        aloneOpen: R.deskAmpMore({alone: true, open: true}),
        aloneInPlay: R.deskAmpMore({alone: true, locked: true}),
        inTab: R.deskAmpMore({}),
      };""")
    alone = got["alone"]
    assert alone["label"] == "More" and alone["held"] is None and alone["open"] is False
    assert alone["off"] == {"text": "Not yet", "title": MORE_OFF}
    assert alone["title"] == "The amp's model and levels.\n" + MORE_OFF
    assert got["aloneOpen"]["open"] is False, "off, never shown open"
    assert got["aloneInPlay"]["held"]["text"] == "Edit first" and got["aloneInPlay"]["off"] is None
    assert got["inTab"]["off"] is None and got["inTab"]["held"] is None

def silent_live(p):
    """GET /live answered as a Sushi that does not answer (a 502 with the
    agent's reason), until the returned function is called. The route is
    matched by a function of this test's, so every request the page makes
    waits for Python to match it: a wait on what such a request does (a
    level reaching Carla) pumps Playwright (`pumped_until`), never sleeps,
    or a request made after the last Playwright call waits for ever."""
    on = {"fail": True}

    def live(route):
        if on["fail"]:
            route.fulfill(status=502, json={"ok": False, "reason": "Sushi did not answer (test)"})
        else:
            route.continue_()

    p.route(lambda url: url.endswith("/live"), live)
    return lambda: on.update(fail=False)


def silent_page(browser, s, size, edit=True):
    """`#desk` over `s` at `size` (a phone's browser where narrow), with
    /live failing from the first poll: the returned function lets it
    answer. Drawn: the Rig plate says the rig is up and Sushi silent."""
    width, height = size
    if width <= 932:
        p = browser.new_page(viewport={"width": width, "height": height}, is_mobile=True, has_touch=True)
    else:
        p = browser.new_page(viewport={"width": width, "height": height})
    page = Page.__new__(Page)
    page.page, page.errors = p, []
    p.on("pageerror", lambda error: page.errors.append(str(error)))
    recover = silent_live(p)
    p.add_init_script(f"window.SUSHI_TEST_UNLOCK_MS = {LONG_ARM_MS}; window.SUSHI_TEST_ARM_MS = {LONG_ARM_MS};")
    p.goto(s.url + "/#desk")
    p.evaluate("() => localStorage.setItem('sushi-rig.visualiser', JSON.stringify({ on: false }))")
    p.evaluate(f"() => localStorage.setItem('sushi-rig.locked', '{'off' if edit else 'on'}')")
    p.reload()
    expect(p.locator(".desk-rig-word")).to_have_text("No sound")
    return page, recover


def amp(p):
    return p.locator(".desk-amp-unit")


def frame_rows(p):
    """The rack frame's places in order: the pinned unit's name, a plugin's,
    or "-" for a blank place."""
    return p.evaluate("""() => [...document.querySelector('.desk-rack-frame').children].filter((e) => !e.hidden)
        .map((e) => e.dataset.pinned || e.dataset.unit || '-')""")


@pytest.mark.parametrize("size", [pytest.param((1280, 800), id="1280"), pytest.param((390, 844), id="390")])
def test_with_sushi_silent_from_the_first_the_amp_is_on_its_own_and_its_levels_turn(browser, size):
    """The old rack's test_a_failed_live_keeps_the_amp_card_where_it_is_and_a_drag_on_its_fader,
    its last part ("no chain read, no tabs, the card on its own"), on the
    desk: the amp's unit at the head of the frame, seven blank places beside
    it (on a phone, the frame a unit high, the amp's), no tabs, its level
    turned with the old fader's call to Carla. Sushi
    answering, the chains come and the amp is in its tab, the guitar's,
    open, in the same place: the same unit, not moved. On master the frame
    was eight blank places and no amp."""
    with Served(amp=True) as s:
        page, recover = silent_page(browser, s, size)
        p = page.page
        expect(amp(p).locator(".desk-pinned-name")).to_have_text("Clean Room")
        expect(amp(p).locator(".desk-dial-name")).to_have_text(["Input", "Output"])
        expect(p.locator(".desk-rack .desk-tab")).to_have_count(0)
        rows = frame_rows(p)
        # On a phone the frame is as tall as no rig loaded needs, a unit:
        # the amp's.
        assert rows == (["amp"] + ["-"] * 7 if size[0] > 932 else ["amp"]), rows
        dial = amp(p).get_by_role("slider", name="amp Output Lvl")
        dial.focus()
        p.keyboard.press("PageUp")
        pumped_until(p, lambda: s.amp.carla.values().get("Output Lvl", -3.0) > -3.0)
        before = amp(p).bounding_box()
        handle = dial.element_handle()
        recover()
        expect(p.locator(".desk-rack .desk-tab")).to_have_text(["board", "vocal", "Master"], timeout=5000)
        expect(p.locator('.desk-rack .desk-tab[data-tab="board"]')).to_have_attribute("aria-selected", "true")
        expect(p.locator('.desk-unit[data-unit="overdrive"]')).to_be_visible()
        assert frame_rows(p)[:4] == ["amp", "overdrive", "octave", "delay"]
        assert amp(p).bounding_box() == before, "the amp did not move"
        assert handle.evaluate("(e) => e.isConnected"), "the same dial"
        page.close()


def test_a_new_runs_first_polls_show_the_amp_on_its_own_then_in_its_own_tab(browser):
    """The old rack's test_the_amps_tab_waits_for_the_new_runs_own_tabs, on
    the desk: a restart with a channel more, whose first polls find Sushi
    not answering. The run before's tabs are not kept for it, and with none
    the amp is on its own; Sushi answering, it is placed with the new run's
    tabs, in the new channel's, which is not the one open."""
    from datetime import datetime, timezone

    from test_ui_tabs import roles_answer

    with Served(amp=True) as s:
        page = Page(browser, s.url + "/#desk", width=1280, height=800)
        p = page.page
        said = {"used_by": ["board"]}
        p.route("**/machine/roles", lambda route: route.fulfill(json=roles_answer(said["used_by"])))
        p.evaluate("() => localStorage.setItem('sushi-rig.visualiser', JSON.stringify({ on: false }))")
        p.reload()
        expect(amp(p).locator(".desk-pinned-name")).to_have_text("Clean Room")
        expect(p.locator('.desk-rack .desk-tab[data-tab="board"]')).to_have_attribute("aria-selected", "true")
        # The restart: a channel gtr2 on the guitar's input, Sushi not answering yet.
        recover = silent_live(p)
        s.rig.add_track("gtr2")
        said["used_by"] = ["gtr2"]
        s.lifecycle.started = datetime.now(timezone.utc).replace(microsecond=0)
        expect(p.locator(".desk-rack .desk-tab")).to_have_count(0, timeout=5000)  # the run before's are not this run's
        expect(amp(p)).to_be_visible()  # and with none, the amp on its own
        assert frame_rows(p) == ["amp"] + ["-"] * 7
        p.wait_for_timeout(2500)  # past the hold's bound: nothing decided against tabs that are not there
        expect(amp(p)).to_be_visible()
        recover()
        expect(p.locator(".desk-rack .desk-tab")).to_have_text(["board", "vocal", "gtr2", "Master"], timeout=5000)
        expect(amp(p)).to_be_hidden()
        p.locator('.desk-rack .desk-tab[data-tab="gtr2"]').click()
        expect(amp(p)).to_be_visible()
        assert frame_rows(p)[0] == "amp"
        page.close()


def test_a_hand_on_the_amps_dial_keeps_it_alone_until_let_go_as_the_chains_come(browser, tmp_path):
    """Nothing jumps under a press: the amp on its own, its Output dial
    held and dragged, and Sushi answering meanwhile, with the vocal's tab
    first (the amp's is the guitar's, not the one that opens). The amp
    stays where it is, the same dial, under the hand, and no tabs come,
    until it is let go: the drag reaches Carla; then the chains, the vocal's
    open and the amp in the guitar's."""
    from test_ui_desk_amp import vocal_first

    with vocal_first(tmp_path) as s:
        page, recover = silent_page(browser, s, (1280, 800))
        p = page.page
        expect(amp(p).locator(".desk-dial-name")).to_have_text(["Input", "Output"])
        expect(p.locator(".desk-rack .desk-tab")).to_have_count(0)
        dial = amp(p).get_by_role("slider", name="amp Output Lvl")
        handle = dial.element_handle()
        before = amp(p).bounding_box()
        b = dial.bounding_box()
        x, y = b["x"] + b["width"] / 2, b["y"] + b["height"] / 2
        p.mouse.move(x, y)
        p.mouse.down()
        p.mouse.move(x, y - 16, steps=4)
        recover()
        settled(p)
        p.wait_for_timeout(2500)  # polls answered meanwhile, past the hold's bound
        assert handle.evaluate("(e) => e.isConnected"), "the same dial, under the hand"
        assert amp(p).bounding_box() == before
        assert p.locator(".desk-rack .desk-tab").count() == 0, "the chains wait for the hand"
        assert frame_rows(p) == ["amp"] + ["-"] * 7
        p.mouse.move(x, y - 48, steps=4)
        p.mouse.up()
        pumped_until(p, lambda: s.amp.carla.values().get("Output Lvl", -3.0) > -3.0)
        expect(p.locator(".desk-rack .desk-tab")).to_have_text(["vocal", "guitar", "Master"], timeout=5000)
        expect(p.locator('.desk-rack .desk-tab[data-tab="vocal"]')).to_have_attribute("aria-selected", "true")
        expect(amp(p)).to_be_hidden()
        p.locator('.desk-rack .desk-tab[data-tab="guitar"]').click()
        expect(amp(p)).to_be_visible()
        page.close()



def test_the_amp_alone_never_hides_for_a_poll_unanswered_or_a_busy_spell(browser):
    """The review of the amp on its own (S2): the amp alone, /health then
    failing for two polls and the agent busy for three, Sushi still not
    answering after: the amp's unit is never hidden, the frame the same
    throughout, no tab comes. On the branch before this test, one 502
    hid the amp and showed it again, and so did a busy spell."""
    with Served(amp=True) as s:
        page, recover = silent_page(browser, s, (1280, 800))
        p = page.page
        expect(amp(p).locator(".desk-dial-name")).to_have_text(["Input", "Output"])
        box = amp(p).bounding_box()
        p.evaluate("""() => { window.__hidden = []; const el = document.querySelector('.desk-amp-unit');
          new MutationObserver(() => window.__hidden.push(el.hidden)).observe(el, {attributes: true, attributeFilter: ['hidden']});
          const frame = document.querySelector('.desk-rack-frame');
          window.__rows = () => [...frame.children].filter((e) => !e.hidden).map((e) => e.dataset.pinned || e.dataset.unit || '-'); }""")
        on = health_as(p)
        served_for(p, on, "fail", 2)
        assert p.evaluate("() => window.__rows()") == ["amp"] + ["-"] * 7
        served_for(p, on, "busy", 3)
        assert p.evaluate("() => window.__rows()") == ["amp"] + ["-"] * 7
        served_for(p, on, "ok", 2)
        settled(p)
        assert p.evaluate("() => window.__hidden") == [], "never hidden"
        assert amp(p).is_visible() and amp(p).bounding_box() == box
        assert p.locator(".desk-rack .desk-tab").count() == 0
        recover()
        expect(p.locator(".desk-rack .desk-tab")).to_have_text(["board", "vocal", "Master"], timeout=5000)
        assert amp(p).bounding_box() == box, "and in its tab, where it was"
        page.close()


def test_the_focus_on_the_amp_alone_goes_to_its_tab_when_the_chains_come_with_another_open(browser, tmp_path):
    """The review of the amp on its own (N2): the focus on the amp's Output
    dial, a level turned by the keyboard, and the chains coming with the
    vocal's tab open (the amp's is the guitar's): the amp goes with its
    tab, and the focus goes to that tab, not to the page. On the branch
    before this test it fell to <body>."""
    from test_ui_desk_amp import vocal_first

    with vocal_first(tmp_path) as s:
        page, recover = silent_page(browser, s, (1280, 800))
        p = page.page
        expect(amp(p).locator(".desk-dial-name")).to_have_text(["Input", "Output"])
        dial = amp(p).get_by_role("slider", name="amp Output Lvl")
        dial.focus()
        p.keyboard.press("PageUp")
        pumped_until(p, lambda: s.amp.carla.values().get("Output Lvl", -3.0) > -3.0)
        recover()
        expect(p.locator(".desk-rack .desk-tab")).to_have_text(["vocal", "guitar", "Master"], timeout=5000)
        expect(p.locator('.desk-rack .desk-tab[data-tab="vocal"]')).to_have_attribute("aria-selected", "true")
        expect(amp(p)).to_be_hidden()
        expect(p.locator('.desk-rack .desk-tab[data-tab="guitar"]')).to_be_focused()
        # And from there the keyboard reaches it: Enter opens the guitar's
        # tab, the amp in it.
        p.keyboard.press("Enter")
        expect(p.locator('.desk-rack .desk-tab[data-tab="guitar"]')).to_have_attribute("aria-selected", "true")
        expect(amp(p)).to_be_visible()
        page.close()


def test_the_amps_more_says_not_yet_while_it_is_alone_and_opens_its_panel_once_in_its_tab(browser):
    """The review of the amp on its own (S1): More on the amp alone is off,
    why in its title; a press says "Not yet" on the line and opens nothing,
    and the focus stays on it. Sushi answering, the amp in its tab: More is
    live and opens the amp's panel. On the branch before this test, More
    looked live and its press did nothing."""
    with Served(amp=True) as s:
        page, recover = silent_page(browser, s, (1280, 800))
        p = page.page
        expect(amp(p).locator(".desk-dial-name")).to_have_text(["Input", "Output"])
        more = amp(p).locator(".desk-amp-more")
        expect(more).to_have_text("More")
        expect(more).to_have_attribute("aria-disabled", "true")
        expect(more).to_have_attribute("title", "The amp's model and levels.\n" + MORE_OFF)
        box = more.bounding_box()
        p.evaluate("() => { document.querySelector('.desk-msg-text').textContent = ''; }")
        press_held(p, more)
        expect(line(p)).to_have_text("Not yet")
        expect(p.locator(".desk-msg")).to_have_attribute("title", re.compile(re.escape(MORE_OFF)))
        settled(p)
        expect(panel(p)).to_be_hidden()
        expect(more).to_be_focused()
        assert more.bounding_box() == box
        recover()
        expect(p.locator(".desk-rack .desk-tab")).to_have_text(["board", "vocal", "Master"], timeout=5000)
        expect(more).not_to_have_attribute("aria-disabled", "true")
        expect(more).to_have_attribute("title", "The amp's model, its levels and the model picker.")
        assert more.bounding_box() == box
        more.click()
        expect(panel(p)).to_be_visible()
        expect(p.locator("#desk-panel .desk-amp")).to_be_visible()
        expect(more).to_have_attribute("aria-expanded", "true")
        page.close()

AMP_ALONE = {
    "rack frame": ".desk-rack-frame",
    "amp unit": ".desk-amp-unit",
    "amp name": ".desk-amp-unit .desk-pinned-label",
    "amp More": ".desk-amp-unit .desk-amp-more",
    "amp light": ".desk-amp-unit .desk-light",
    **{f"amp dial {i}": f".desk-amp-unit .desk-dial-pair:nth-child({i + 1}) .desk-dial" for i in range(2)},
    **{f"place {i}": f'.desk-unit[data-slot="{i}"]' for i in range(7)},
}


@pytest.mark.usefixtures("desk_skin")
def test_nothing_moves_on_the_amp_alone_through_a_level_turned_and_the_chains_coming(browser):
    """`assert_holds`, strict: the amp alone and the seven places beside it,
    through a level turned and back, and Sushi answering (the chains come,
    the guitar's tab open): each where it was and the size it was."""
    with Served(amp=True) as s:
        page, recover = silent_page(browser, s, (1280, 800))
        p = page.page
        expect(amp(p).locator(".desk-dial-name")).to_have_text(["Input", "Output"])
        expect(p.locator(".desk-rack .desk-tab")).to_have_count(0)

        def turned(p):
            amp(p).get_by_role("slider", name="amp Output Lvl").focus()
            p.keyboard.press("PageUp")
            pumped_until(p, lambda: s.amp.carla.values().get("Output Lvl", -3.0) > -3.0)

        def back(p):
            amp(p).get_by_role("slider", name="amp Output Lvl").focus()
            p.keyboard.press("PageDown")
            pumped_until(p, lambda: abs(s.amp.carla.values()["Output Lvl"] - -3.0) < 1e-6)

        def chains(p):
            recover()
            expect(p.locator(".desk-rack .desk-tab")).to_have_text(["board", "vocal", "Master"], timeout=5000)
            expect(p.locator('.desk-unit[data-unit="delay"]')).to_be_visible()

        got = assert_holds(p, AMP_ALONE, {"a level turned": (turned, back), "the chains come": chains})
        assert got.never_seen == [], got.never_seen
        page.close()



def health_as(p):
    """GET /health answered as asked: `on["mode"]` "ok" (as it is), "busy"
    (the agent's answer with `agent.busy` "MIDI"), or "fail" (a 502, the
    agent not answering); `on["served"]` counts each mode's answers."""
    import json

    on = {"mode": "ok", "served": {"ok": 0, "busy": 0, "fail": 0}}

    def health(route):
        mode = on["mode"]
        on["served"][mode] += 1
        if mode == "fail":
            route.fulfill(status=502, body="bad gateway")
        elif mode == "busy":
            answer = route.fetch()
            body = answer.json()
            body.setdefault("agent", {})["busy"] = "MIDI"
            route.fulfill(response=answer, body=json.dumps(body))
        else:
            route.continue_()

    p.route(lambda url: url.endswith("/health"), health)
    return on


def served_for(p, on, mode, n):
    """`mode` held until /health has answered `n` polls in it."""
    on["mode"] = mode
    start = on["served"][mode]
    for _ in range(200):
        if on["served"][mode] - start >= n:
            return
        p.wait_for_timeout(50)
    raise AssertionError(f"/health answered {on['served'][mode] - start} polls {mode}, not {n}")


def watched(p, selector):
    """Every change to the aria value of what `selector` finds, recorded
    from now (`window.__changed`): a value written again as it was is none."""
    p.evaluate("""(sel) => { window.__changed = [];
      for (const el of document.querySelectorAll(sel)) new MutationObserver((seen) => {
        for (const m of seen) {
          const now = el.getAttribute(m.attributeName);
          if (now !== m.oldValue) window.__changed.push([el.getAttribute('aria-label'), m.attributeName, m.oldValue, now]);
        }
      }).observe(el, {attributes: true, attributeOldValue: true, attributeFilter: ['aria-valuetext', 'aria-valuenow']}); }""", selector)


def test_the_amps_levels_in_its_tab_stay_as_they_are_while_the_agent_is_busy_or_does_not_answer(browser):
    """The review of the amp on its own (B1): its levels are drawn without
    /live only while it is alone. In its own tab, the chains read, the
    agent busy (GET /amp not asked) for three polls and then not answering
    for two: each dial says what it said, never "not sent" at the bottom
    of its travel, and the amp stays where it is; then answering, the same.
    On the branch before this test, the busy polls dropped Output to its
    minimum."""
    with Served(amp=True) as s:
        page = gaps_page(browser, s, (1280, 800), edit=True)
        p = page.page
        dials = ".desk-amp-unit [role=slider]"
        output = amp(p).get_by_role("slider", name="amp Output Lvl")
        expect(output).to_have_attribute("aria-valuetext", re.compile(r"^.3\.0 dB$"))
        before = p.eval_on_selector_all(dials, "(els) => els.map((e) => [e.getAttribute('aria-label'), e.getAttribute('aria-valuetext'), e.getAttribute('aria-valuenow')])")
        box = amp(p).bounding_box()
        on = health_as(p)
        watched(p, dials)
        served_for(p, on, "busy", 3)
        assert amp(p).is_visible() and amp(p).bounding_box() == box
        served_for(p, on, "fail", 2)
        assert amp(p).is_visible() and amp(p).bounding_box() == box
        served_for(p, on, "ok", 2)
        settled(p)
        assert p.evaluate("() => window.__changed") == [], "no level moved"
        after = p.eval_on_selector_all(dials, "(els) => els.map((e) => [e.getAttribute('aria-label'), e.getAttribute('aria-valuetext'), e.getAttribute('aria-valuenow')])")
        assert after == before
        assert page.errors == []
        page.close()

# --------------------------------------------------------------------------- #
# PLACEGONE: Add refused where the place chosen has gone
# --------------------------------------------------------------------------- #

GONE = "delay is no longer on board: choose another place."


def test_a_place_chosen_that_has_gone_is_kept_and_refused_and_none_chosen_is_the_end(blank):
    got = rigjs(blank, """
      const board = {name: 'board', units: [{name: 'overdrive'}, {name: 'delay'}]};
      const master = {name: 'master', isMaster: true, units: [{name: 'lim'}]};
      const entry = {uri: 'urn:x', name: 'MDA Delay', bundle: 'mda.lv2'};
      const gone = R.deskAddPlaces(board, 'octave');
      return {
        gone, end: R.deskAddPlaces(board, null), start: R.deskAddPlaces(board, '\\u0000start').value,
        master: R.deskAddPlaces(master, 'eq').gone,
        chosen: [R.deskAddChosen({key: 'delay', chain: 'board', run: 'r1'}, 'board', 'r1'),
                 R.deskAddChosen({key: 'delay', chain: 'board', run: 'r1'}, 'vocal', 'r1'),
                 R.deskAddChosen({key: 'delay', chain: 'board', run: 'r1'}, 'board', 'r2'),
                 R.deskAddChosen(null, 'board', 'r1'), R.deskAddChosen('delay', 'board', 'r1')],
        key: R.deskPluginKey(entry, {chain: 'board', place: 'After octave', gone: gone.gone}),
        changed: R.deskPluginKey(entry, {gone: gone.gone, changed: 'The rig changed.'}).off.text,
        blocked: R.deskPluginKey(entry, {gone: gone.gone, blocked: 'No rig is up.'}).off.text,
      };""")
    g = got["gone"]
    assert g["value"] == "octave" and g["slot"] is None, "kept, and nothing to add at"
    assert g["gone"] == {"text": "Place gone", "title": "octave is no longer on board: choose another place."}
    # Its own choice, after the rest, that cannot be chosen again.
    assert [c["label"] for c in g["choices"]] == ["At the start", "After overdrive", "After delay", "After octave"]
    assert g["choices"][-1] == {"value": "octave", "label": "After octave", "gone": True}
    assert got["end"]["value"] == "delay" and got["end"]["gone"] is None, "none chosen: the end"
    assert got["start"] == "\u0000start"
    assert got["master"]["title"] == "eq is no longer on Master: choose another place."
    assert got["chosen"] == ["delay", None, None, None, None], "only on its chain, in its run"
    k = got["key"]
    assert k["off"] == {"text": "Place gone", "title": "octave is no longer on board: choose another place."}
    assert (k["label"], k["title"]) == ("Add", "Add MDA Delay to board after octave\noctave is no longer on board: choose another place.")
    assert got["changed"] == "Rig changed" and got["blocked"] == "Can't add", "said before it"


def plugins_open(browser, s, size=(1280, 800)):
    """The desk in Edit over `s`, its Plugins tab open on board."""
    page = gaps_page(browser, s, size, edit=True) if size != (1280, 800) else lib_page(browser, s, edit=True)
    p = page.page
    p.locator('[data-opener="add"]').click()
    expect(panel(p)).to_be_visible()
    expect(p.locator('.desk-panel-tab[data-tab="plugins"]')).to_have_attribute("aria-selected", "true")
    expect(p.locator("#desk-panel .desk-lib-target h3")).to_have_text("Add to board")
    expect(p.locator(f'#desk-panel .desk-lib-plugin[data-uri="{MDA_DELAY}"]')).to_have_count(1)
    return page


def place(p):
    return p.locator('#desk-panel select[name="desk-add-place"]')


def says(p):
    return p.locator("#desk-panel .desk-lib-target .desk-lib-says")


def plugin_add(p, uri=MDA_DELAY):
    return p.locator(f'#desk-panel .desk-lib-plugin[data-uri="{uri}"] .desk-lib-key')


def ask(s, path, body):
    status, answer = agent_client.ask(s.url, "POST", path, body)
    assert status == 200 and answer["ok"], answer


@pytest.mark.parametrize("size", [pytest.param((1280, 800), id="1280"), pytest.param((390, 844), id="390")])
def test_add_is_refused_where_its_chosen_place_has_gone_and_nothing_in_the_tab_moves(browser, size):
    """The old drawer's test_another_device_adding_and_removing_moves_nothing_in_the_open_drawer,
    on the desk. "After delay" chosen, the search typed and the tab
    scrolled: another device adds above the place and removes elsewhere on
    the chain, and nothing in the open tab moves or is rebuilt. It removes
    delay: the place is kept, said gone in the tab's line (nothing pushed
    to the message line by the draw), and Add is off, the sentence in its
    title; a press adds nothing and says "Place gone" on the message line
    and in Messages, once, however often the tab is drawn again. Another
    place chosen and Add adds there. On master the place went to the
    chain's end, said nothing, and Add added there."""
    s = lib_served(library=fixture_library)
    try:
        page = plugins_open(browser, s, size)
        p = page.page
        sent = posts(p, "/live/add")
        place(p).select_option(label="After delay")
        expect(place(p)).to_have_value("delay")
        search = p.locator('#desk-panel input[name="desk-library-search"]')
        search.fill("mda")
        expect(p.locator("#desk-panel .desk-lib-plugin:visible")).not_to_have_count(0)
        search.focus()
        scroll = p.locator("#desk-panel .desk-panel-scroll")
        scroll.evaluate("(e) => { e.scrollTop = 40; }")
        p.evaluate("() => document.querySelectorAll('#desk-panel .desk-lib-plugin').forEach((e) => { e.__kept = true; })")
        measured = """() => [...document.querySelectorAll(['#desk-panel select[name="desk-add-place"]',
            '#desk-panel input[name="desk-library-search"]', '#desk-panel .desk-lib-target .desk-lib-says',
            '#desk-panel .desk-lib-plugin:not([hidden]) .desk-lib-key'].join(', '))]
            .slice(0, 8).map((e) => { const r = e.getBoundingClientRect(); return [r.x, r.y, r.width, r.height]; })"""
        before = {"scroll": scroll.evaluate("(e) => e.scrollTop"), "boxes": p.evaluate(measured), "panel": panel(p).bounding_box()}
        handle = search.element_handle()
        # Above the place, and elsewhere on the chain, from another device.
        writes = len(s.rig.writes())
        ask(s, "/live/add", {"track": "board", "uri": MDA_DELAY, "name": "slap", "after": "overdrive"})
        ask(s, "/live/remove", {"processor": "octave"})
        expect(place(p).locator("option")).to_have_text(["At the start", "After overdrive", "After slap", "After delay"])
        settled(p)
        expect(place(p)).to_have_value("delay")
        expect(says(p)).to_have_text("")
        expect(plugin_add(p)).not_to_have_attribute("aria-disabled", "true")
        # The place itself, taken away from elsewhere.
        ask(s, "/live/remove", {"processor": "delay"})
        expect(says(p)).to_have_text("Place gone")
        expect(says(p)).to_have_attribute("title", GONE)
        expect(place(p)).to_have_value("delay")
        expect(place(p).locator("option:checked")).to_have_text("After delay")
        expect(place(p).locator("option:checked")).to_be_disabled()
        add = plugin_add(p)
        expect(add).to_have_attribute("aria-disabled", "true")
        expect(add).to_have_text("Add")
        expect(add).to_have_attribute("title", f"Add MDA Delay to board after delay\n{GONE}")
        settled(p)
        expect(line(p)).not_to_have_text("Place gone")  # the draw pushes nothing to the line
        # Nothing in the open tab moved or was rebuilt; the focus stayed.
        assert handle.evaluate("(e) => e.isConnected && document.activeElement === e"), "the search keeps the focus"
        expect(search).to_have_value("mda")
        assert p.evaluate("() => [...document.querySelectorAll('#desk-panel .desk-lib-plugin')].every((e) => e.__kept)")
        assert {"scroll": scroll.evaluate("(e) => e.scrollTop"), "boxes": p.evaluate(measured),
                "panel": panel(p).bounding_box()} == before
        # A press adds nothing, and says why: on the line, where it did not
        # say it before.
        press_held(p, add)
        expect(line(p)).to_have_text("Place gone")
        expect(p.locator(".desk-msg")).to_have_attribute("title", re.compile(re.escape(GONE)))
        settled(p)
        assert sent == [], "no add sent"
        assert [w[1] for w in s.rig.writes()[writes:] if w[0] == "add"] == ["slap"], "only the other device's"
        assert s.rig.chains["board"][:2] == ["overdrive", "slap"]
        # The tab drawn again, twice: another chain's tab and back on the
        # laptop (on a phone the page under the panel is inert), Setlists
        # and back on both. Said nothing more.
        for _ in range(2):
            if size[0] > 932:
                p.locator('.desk-rack .desk-tab[data-tab="vocal"]').click()
                expect(p.locator("#desk-panel .desk-lib-target h3")).to_have_text("Add to vocal")
                p.locator('.desk-rack .desk-tab[data-tab="board"]').click()
                expect(says(p)).to_have_text("Place gone")
            p.locator('.desk-panel-tab[data-tab="setlists"]').click()
            expect(panel(p)).to_have_attribute("aria-label", "Setlists")
            p.locator('.desk-panel-tab[data-tab="plugins"]').click()
            expect(says(p)).to_have_text("Place gone")
        settled(p)
        # Messages has the press's, once, the sentence whole.
        p.locator('.desk-panel-tab[data-tab="messages"]').click()
        rows = p.locator("#desk-panel .desk-msg-row[data-msg]")
        expect(rows.first).to_be_visible()
        row = rows.filter(has=p.locator("strong", has_text=re.compile(r"^Place gone$")))
        expect(row).to_have_count(1)
        expect(row.locator(".desk-msg-whole")).to_have_text(GONE)
        # Back to Plugins: still kept and refused; another place clears it.
        p.locator('.desk-panel-tab[data-tab="plugins"]').click()
        expect(says(p)).to_have_text("Place gone")
        place(p).select_option(label="After overdrive")
        expect(says(p)).to_have_text("")
        expect(place(p).locator("option")).to_have_text(["At the start", "After overdrive", "After slap"])
        expect(add).not_to_have_attribute("aria-disabled", "true")
        add.click()
        pumped_until(p, lambda: len(sent) == 1)
        assert sent[0][1]["uri"] == MDA_DELAY and sent[0][1]["after"] == "overdrive"
        page.close()
    finally:
        s.__exit__(None, None, None)


def test_with_no_place_chosen_add_stays_at_the_chains_end_as_its_plugins_go(browser):
    """None chosen: the end is the place, whatever is removed; nothing is
    refused or said."""
    s = lib_served(library=fixture_library)
    try:
        page = plugins_open(browser, s)
        p = page.page
        sent = posts(p, "/live/add")
        expect(place(p)).to_have_value("delay")
        ask(s, "/live/remove", {"processor": "delay"})
        expect(place(p).locator("option")).to_have_text(["At the start", "After overdrive", "After octave"])
        expect(place(p)).to_have_value("octave")
        expect(says(p)).to_have_text("")
        expect(plugin_add(p)).not_to_have_attribute("aria-disabled", "true")
        plugin_add(p).click()
        pumped_until(p, lambda: len(sent) == 1)
        assert sent[0][1]["after"] == "octave"
        expect(line(p)).to_have_text(re.compile(r"^Added "))
        page.close()
    finally:
        s.__exit__(None, None, None)


def test_a_place_chosen_on_one_chain_is_not_gone_from_another(browser):
    """"After overdrive" chosen on board, and vocal's tab opened: vocal has
    no overdrive, and its place is its own end, not "Place gone". Board's
    tab again: its place chosen."""
    s = lib_served(library=fixture_library)
    try:
        page = plugins_open(browser, s)
        p = page.page
        place(p).select_option(label="After overdrive")
        p.locator('.desk-rack .desk-tab[data-tab="vocal"]').click()
        expect(p.locator("#desk-panel .desk-lib-target h3")).to_have_text("Add to vocal")
        expect(says(p)).to_have_text("")
        expect(place(p).locator("option:checked")).not_to_have_text("After overdrive")
        expect(plugin_add(p)).not_to_have_attribute("aria-disabled", "true")
        p.locator('.desk-rack .desk-tab[data-tab="board"]').click()
        expect(p.locator("#desk-panel .desk-lib-target h3")).to_have_text("Add to board")
        expect(place(p)).to_have_value("overdrive")
        page.close()
    finally:
        s.__exit__(None, None, None)


@pytest.mark.usefixtures("desk_skin")
def test_nothing_moves_in_plugins_as_its_place_goes_and_comes_back(browser):
    """`assert_holds`, strict: the tab's place, search, line and the first
    plugins' Add, through the place chosen going (delay removed elsewhere)
    and coming back (a delay added after octave elsewhere), and another
    place chosen and the first again."""
    s = lib_served(library=fixture_library)
    try:
        page = plugins_open(browser, s)
        p = page.page
        place(p).select_option(label="After delay")
        expect(place(p)).to_have_value("delay")

        def gone(p):
            ask(s, "/live/remove", {"processor": "delay"})
            expect(says(p)).to_have_text("Place gone")

        def back(p):
            ask(s, "/live/add", {"track": "board", "uri": MDA_DELAY, "name": "delay", "after": "octave"})
            expect(says(p)).to_have_text("")
            expect(place(p)).to_have_value("delay")

        def other(p):
            place(p).select_option(label="After overdrive")
            expect(place(p)).to_have_value("overdrive")

        def first(p):
            place(p).select_option(label="After delay")
            expect(place(p)).to_have_value("delay")

        first_uri = p.locator("#desk-panel .desk-lib-plugin").first.get_attribute("data-uri")
        controls = {"panel": "#desk-panel", "place": '#desk-panel select[name="desk-add-place"]',
                    "search": '#desk-panel input[name="desk-library-search"]',
                    "line": "#desk-panel .desk-lib-target .desk-lib-says", "list": "#desk-panel .desk-lib-groups",
                    **{f"add {n}": f'#desk-panel .desk-lib-plugin[data-uri="{uri}"] .desk-lib-key'
                       for n, uri in (("first", first_uri), ("MDA Delay", MDA_DELAY))}}
        got = assert_holds(p, controls, {"the place gone": (gone, back), "another place chosen": (other, first)})
        assert got.never_seen == [], got.never_seen
        page.close()
    finally:
        s.__exit__(None, None, None)
