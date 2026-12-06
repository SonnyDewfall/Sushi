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
- AMPALONE: the amp's unit on its own while no chain of this run has been
  read (Sushi not answering from the first poll, or a new run's first
  polls), its levels still turned; in its tab once the chains come, never
  moved from under a hand. The old rack's
  test_a_failed_live_keeps_the_amp_card_where_it_is_and_a_drag_on_its_fader
  and test_the_amps_tab_waits_for_the_new_runs_own_tabs (test_ui_tabs.py),
  on the desk.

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
from test_ui_desk_left import posts, settled  # noqa: E402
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


def silent_live(p):
    """GET /live answered as a Sushi that does not answer (a 502 with the
    agent's reason), until the returned function is called."""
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
        until(lambda: s.amp.carla.values().get("Output Lvl", -3.0) > -3.0)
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
        until(lambda: s.amp.carla.values().get("Output Lvl", -3.0) > -3.0)
        expect(p.locator(".desk-rack .desk-tab")).to_have_text(["vocal", "guitar", "Master"], timeout=5000)
        expect(p.locator('.desk-rack .desk-tab[data-tab="vocal"]')).to_have_attribute("aria-selected", "true")
        expect(amp(p)).to_be_hidden()
        p.locator('.desk-rack .desk-tab[data-tab="guitar"]').click()
        expect(amp(p)).to_be_visible()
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
            until(lambda: s.amp.carla.values().get("Output Lvl", -3.0) > -3.0)

        def back(p):
            amp(p).get_by_role("slider", name="amp Output Lvl").focus()
            p.keyboard.press("PageDown")
            until(lambda: abs(s.amp.carla.values()["Output Lvl"] - -3.0) < 1e-6)

        def chains(p):
            recover()
            expect(p.locator(".desk-rack .desk-tab")).to_have_text(["board", "vocal", "Master"], timeout=5000)
            expect(p.locator('.desk-unit[data-unit="delay"]')).to_be_visible()

        got = assert_holds(p, AMP_ALONE, {"a level turned": (turned, back), "the chains come": chains})
        assert got.never_seen == [], got.never_seen
        page.close()
