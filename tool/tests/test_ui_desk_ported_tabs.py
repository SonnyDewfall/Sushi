"""Old tests of the rack's channel tabs (#140), from test_ui_tabs.py,
ported to the desk at the switch (the UI plan of 2 Dec 2026, its pull
request 14): the desk rack's row of chains where the rack's tabs were,
its units where the rows were, and the panel's dials where a row's knobs
were.

Each keeps the old test's name. tool/tests/REPLACED-TESTS.md lists each
beside the one it came from, with what did not come across.

Chromium against a real agent over the stand-in rig (`ui_fake`).
"""

from __future__ import annotations

import re

import pytest

pytest.importorskip("aiohttp")

from test_ui import Page, browser, expect, post, served, until  # noqa: E402,F401
from test_ui_desk_library import lib_page  # noqa: E402
from ui_fake import Served  # noqa: E402


def tab(p, name):
    return p.locator(f'.desk-rack .desk-tab[data-tab="{name}"]')


def is_selected(p, name):
    expect(tab(p, name)).to_have_attribute("aria-selected", "true")


def shown(p):
    """The names of the plugins drawn in the rack's open chain, in order."""
    return p.locator('.desk-rack .desk-unit:not([data-unit=""]) .desk-unit-name')


def desk(browser, served, edit=True):
    page = lib_page(browser, served, edit=edit)
    expect(shown(page.page)).to_have_text(["overdrive", "octave", "delay"])
    return page


def test_the_tabs_are_a_tablist_the_arrows_move_and_the_panel_is_named_by_its_tab(browser, served):
    """The desk's panel is named by its tab's name (aria-label), not by a
    reference to the tab's id, and the tabs do not point at it with
    aria-controls (REPLACED-TESTS.md: ported (part))."""
    page = desk(browser, served)
    p = page.page
    rack = p.locator(".desk-rack")
    expect(rack.get_by_role("tablist")).to_have_count(1)
    tabs = rack.get_by_role("tablist").get_by_role("tab")
    expect(tabs).to_have_count(3)
    assert tabs.evaluate_all("(els) => els.map((e) => e.tabIndex)") == [0, -1, -1], "one stop in the tab order: the open tab"
    expect(rack.get_by_role("tabpanel", name="board")).to_be_visible()
    tab(p, "board").focus()
    for key, opened, name in (("ArrowRight", "vocal", "vocal"), ("ArrowRight", "master", "Master"),
                              ("ArrowRight", "board", "board"), ("ArrowLeft", "master", "Master"),
                              ("Home", "board", "board"), ("End", "master", "Master"), ("ArrowLeft", "vocal", "vocal")):
        p.keyboard.press(key)
        is_selected(p, opened)
        expect(tab(p, opened)).to_be_focused()
        expect(rack.get_by_role("tabpanel", name=name)).to_be_visible()
    expect(shown(p)).to_have_text(["vocal_delay"])
    assert tabs.evaluate_all("(els) => els.map((e) => e.tabIndex)") == [-1, 0, -1]
    page.close()


def test_the_open_tab_is_remembered_in_this_browser_for_this_rig(browser):
    from test_ui import switch_to

    with Served(save=True) as served:
        page = desk(browser, served)
        p = page.page
        tab(p, "vocal").click()
        p.reload()
        is_selected(p, "vocal")
        expect(shown(p)).to_have_text(["vocal_delay"])
        # Per device: another browser has its own, and starts on the first channel.
        context = p.context.browser.new_context()
        other = context.new_page()
        other.goto(served.url + "/#desk")
        expect(other.locator(".desk-rack .desk-tab").first).to_have_text("board")
        is_selected(other, "board")
        context.close()
        # The rig changes (a switch to a rig with the same channels' names):
        # the first channel, not the tab the rig before was left on.
        switch_to(served, "second_board")
        expect(p.locator(".desk-rig-name")).to_have_text("second_board")
        is_selected(p, "board")
        expect(shown(p)).to_have_text(["overdrive", "octave", "delay"])
        p.reload()
        is_selected(p, "board")
        expect(shown(p)).to_have_text(["overdrive", "octave", "delay"])
        tab(p, "master").click()
        p.reload()
        expect(tab(p, "master")).to_be_visible()
        is_selected(p, "master")
        # A remembered channel the rig no longer has: the first channel.
        p.evaluate("() => localStorage.setItem('sushi-rig.tab', JSON.stringify({rig: 'second_board', tab: 'keys'}))")
        p.reload()
        expect(shown(p)).to_have_text(["overdrive", "octave", "delay"])
        is_selected(p, "board")
        page.close()


def test_a_channel_that_leaves_the_rig_leaves_its_tab_for_the_first(browser, served):
    served.rig.add_track("keys")
    page = lib_page(browser, served, edit=True)
    p = page.page
    expect(p.locator(".desk-rack").get_by_role("tab")).to_have_text(["board", "vocal", "keys", "Master"])
    tab(p, "keys").click()
    is_selected(p, "keys")
    with served.rig.lock:
        del served.rig.chains["keys"]
    expect(p.locator(".desk-rack").get_by_role("tab")).to_have_text(["board", "vocal", "Master"])
    is_selected(p, "board")
    expect(shown(p)).to_have_text(["overdrive", "octave", "delay"])
    page.close()


def test_the_tabs_stay_while_a_command_runs_as_the_strips_do(browser):
    """The old rack's empty word while the rig changes is not drawn on the
    desk; the Rig plate says it is starting (REPLACED-TESTS.md: ported
    (part))."""
    import threading
    import urllib.request

    with Served(save=True) as served:
        page = desk(browser, served)
        p = page.page
        tab(p, "vocal").click()
        handle = tab(p, "vocal").element_handle()
        served.lifecycle.delay = 2.0

        def busy():
            request = urllib.request.Request(served.url + "/rig/up", data=b'{"config_name": "electric_board", "rig": true}',
                                             headers={"Content-Type": "application/json"}, method="POST")
            try:
                urllib.request.urlopen(request, timeout=10).read()
            except Exception:  # noqa: BLE001 -- refused (a rig is up): only the busy time matters
                pass

        thread = threading.Thread(target=busy)
        thread.start()
        expect(p.locator(".desk-rig-word")).to_have_text("Starting", timeout=4000)
        expect(p.locator(".desk-rack").get_by_role("tab")).to_have_text(["board", "vocal", "Master"])
        assert handle.evaluate("(e) => e.isConnected && e.getAttribute('aria-selected') === 'true'"), "the same tab, still open"
        thread.join()
        served.lifecycle.delay = 0
        expect(shown(p)).to_have_text(["vocal_delay"])
        is_selected(p, "vocal")
        page.close()


def pedal(served, name, bypassed):
    """A bypass made at Sushi by something that is not a page: the next
    poll is the first any page hears of it (as test_ui_tabs.py's)."""
    with served.rig.lock:
        served.rig.bypassed[name] = bypassed


def unit(p, name):
    return p.locator(f'.desk-rack .desk-unit[data-unit="{name}"]')


def lit(p, name, on):
    """A unit's light: on where the plugin plays, off where it is bypassed
    (the old rack minimised a bypassed row; the desk's units keep their
    size)."""
    expect(unit(p, name).locator(".desk-light")).to_have_attribute("aria-pressed", "true" if on else "false")


def test_a_knob_drag_survives_a_tab_switch_elsewhere_a_pedal_and_its_neighbours_resizing(browser, served):
    """The desk's units keep their size when bypassed (nothing moves), so
    the old test's check that the dragged row moved on the page has no
    counterpart: the dial is checked to be where it was (REPLACED-TESTS.md:
    ported (part))."""
    here, there = desk(browser, served), desk(browser, served)
    p = here.page
    dial = unit(p, "delay").get_by_role("slider", name="delay Feedback")
    box = dial.bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    p.mouse.move(x, y)
    p.mouse.down()
    p.mouse.move(x, y - 32, steps=4)  # a tenth of the sweep
    expect(dial).to_have_attribute("aria-valuetext", "0.45")
    handle = dial.element_handle()
    tab(there.page, "vocal").click()   # another device changes its tab: its own
    pedal(served, "overdrive", True)   # a pedal bypasses the unit before it
    lit(p, "overdrive", False)
    pedal(served, "octave", False)     # and switches the one between on
    lit(p, "octave", True)
    is_selected(p, "board")
    assert dial.bounding_box() == box, "nothing moved on the page"
    assert handle.evaluate("(e) => e.isConnected && document.activeElement === e"), "the same dial, still held"
    p.mouse.move(x, y - 64, steps=4)   # the drag carries on from where it was
    expect(dial).to_have_attribute("aria-valuetext", "0.55")
    p.mouse.up()
    until(lambda: abs(served.rig.info["delay"]["Feedback"]["value"] - 0.55) < 1e-6)
    here.close()
    there.close()


def test_a_half_typed_value_survives_a_pedal_a_tab_switch_elsewhere_and_its_neighbours_resizing(browser, served):
    """The value field is the delay's panel's, over the rack."""
    here, there = desk(browser, served), desk(browser, served)
    p = here.page
    unit(p, "delay").locator(".desk-more").click()
    expect(p.locator(".desk-panel-name")).to_have_text("delay")
    field = p.locator("#desk-panel").get_by_role("textbox", name="delay Feedback value", exact=True)
    field.click()
    p.keyboard.type("0.9")
    handle = field.element_handle()
    writes = len(served.rig.writes())
    tab(there.page, "master").click()
    pedal(served, "overdrive", True)
    lit(p, "overdrive", False)
    pedal(served, "octave", False)
    lit(p, "octave", True)
    p.wait_for_timeout(1200)
    assert handle.evaluate("(e) => e.isConnected && document.activeElement === e"), "the same field, still typed in"
    expect(field).to_have_value("0.9")
    assert len(served.rig.writes()) == writes, "nothing was committed for the player"
    p.keyboard.press("Enter")
    until(lambda: abs(served.rig.info["delay"]["Feedback"]["value"] - 0.9) < 1e-6)
    here.close()
    there.close()



def test_a_fader_drag_and_the_save_as_name_survive_a_pedal_and_a_tab_switch(browser):
    with Served(save=True) as served:
        page = desk(browser, served)
        p = page.page
        # The name being typed for Save as, in the Rigs tab.
        p.locator('[data-opener="rig"]').click()
        name = p.locator('#desk-panel input[name="desk-save-as"]')
        name.click()
        p.keyboard.type("board-2")
        typed = name.element_handle()
        pedal(served, "delay", True)
        lit(p, "delay", False)
        assert typed.evaluate("(e) => e.isConnected && document.activeElement === e")
        expect(name).to_have_value("board-2")
        # A strip's fader, held down through a pedal's bypass and this
        # page's own keys changing the tab.
        fader = p.locator('.desk-strip[data-channel="vocal"]').get_by_role("slider", name="vocal volume")
        box = fader.bounding_box()
        x = box["x"] + box["width"] / 2
        p.mouse.move(x, box["y"] + box["height"] * 0.4)
        p.mouse.down()
        until(lambda: served.rig.info["vocal_send"]["gain"]["value"] != pytest.approx(114 / 144))
        first = served.rig.info["vocal_send"]["gain"]["value"]
        held = fader.element_handle()
        pedal(served, "delay", False)
        lit(p, "delay", True)
        pedal(served, "overdrive", True)
        lit(p, "overdrive", False)
        p.mouse.move(x, box["y"] + box["height"] * 0.7, steps=5)
        p.mouse.up()
        until(lambda: served.rig.info["vocal_send"]["gain"]["value"] < first - 0.01)
        assert held.evaluate("(e) => e.isConnected && document.activeElement === e"), "the same fader"
        # A tab chosen rebuilds no strip and not the master.
        master = p.locator(".desk-master").get_by_role("slider").first.element_handle()
        tab(p, "vocal").click()
        is_selected(p, "vocal")
        assert held.evaluate("(e) => e.isConnected") and master.evaluate("(e) => e.isConnected")
        expect(name).to_have_value("board-2")
        assert typed.evaluate("(e) => e.isConnected")
        page.close()


def unsaved_count(p, count):
    expect(p.locator(".desk-save")).to_have_accessible_name(
        "Save to electric_board" + (f", {count} unsaved change{'s' if count > 1 else ''}" if count else ""))


def ear(p, name):
    return unit(p, name).locator(".desk-handle-left")


def close_panel(p):
    p.locator(".desk-panel-close").click()
    expect(p.locator("#desk-panel")).to_be_hidden()


def test_the_updaters_stay_flat_as_tabs_are_chosen_and_rows_opened(browser, served):
    """A unit's More, opening its panel, where a row's name opened it."""
    page = desk(browser, served)
    p = page.page
    first = p.evaluate("() => window.sushiRigUpdaters()")
    assert first["rack"] > 0
    for _ in range(3):
        for name in ("vocal", "master", "board"):
            tab(p, name).click()
        for name in ("octave", "overdrive"):
            unit(p, name).locator(".desk-more").click()
            expect(p.locator(".desk-panel-name")).to_have_text(name)
            close_panel(p)
    p.wait_for_timeout(1200)  # a poll, to rebuild whatever it would
    assert p.evaluate("() => window.sushiRigUpdaters()") == first
    page.close()


def test_a_plugin_added_moved_or_removed_lands_in_its_own_tab(browser):
    """Moved by a unit's ear (ArrowUp, ArrowDown) where a row had Move up
    and Move down; at an end the ear moves nothing and its title says why."""
    from ui_fake import MDA_DELAY, fixture_library

    with Served(library=fixture_library) as served:
        page = desk(browser, served)
        p = page.page
        assert post(served, "/live/add", {"track": "master", "uri": MDA_DELAY, "name": "bus_delay"})["ok"]
        assert post(served, "/live/add", {"track": "vocal", "uri": MDA_DELAY, "name": "slap"})["ok"]
        unsaved_count(p, 2)  # counted with their tabs closed
        expect(shown(p)).to_have_text(["overdrive", "octave", "delay"])
        tab(p, "master").click()
        expect(shown(p)).to_have_text(["bus_delay"])
        tab(p, "vocal").click()
        expect(shown(p)).to_have_text(["vocal_delay", "slap"])
        # Moved from the page, on the tab that is open.
        expect(ear(p, "vocal_delay")).to_have_attribute("title", re.compile(r"\nvocal_delay is first in vocal: it cannot go up\.$"))
        ear(p, "slap").focus()
        p.keyboard.press("ArrowUp")
        until(lambda: served.rig.chains["vocal"] == ["slap", "vocal_delay", "vocal_send"])
        expect(shown(p)).to_have_text(["slap", "vocal_delay"])
        expect(ear(p, "slap")).to_have_attribute("title", re.compile(r"\nslap is first in vocal: it cannot go up\.$"))
        expect(ear(p, "vocal_delay")).to_have_attribute("title", re.compile(r"\nvocal_delay is last in vocal: it cannot go down\.$"))
        is_selected(p, "vocal")
        # Removed from elsewhere, on a tab that is closed and on the one open.
        assert post(served, "/live/remove", {"processor": "bus_delay"})["ok"]
        assert post(served, "/live/remove", {"processor": "vocal_delay"})["ok"]
        expect(shown(p)).to_have_text(["slap"])
        tab(p, "master").click()
        is_selected(p, "master")
        expect(shown(p)).to_have_count(0)
        tab(p, "board").click()
        expect(shown(p)).to_have_text(["overdrive", "octave", "delay"])
        page.close()


def test_undo_save_and_the_unsaved_count_are_as_they_were_whatever_tab_is_open(browser):
    from test_ui import drive_of, rig_file

    with Served(save=True) as served:
        page = desk(browser, served)
        p = page.page
        unit(p, "overdrive").locator(".desk-more").click()
        drive = p.locator("#desk-panel").get_by_role("slider", name="overdrive Drive")
        drive.focus()
        for _ in range(10):
            p.keyboard.press("ArrowDown")
        until(lambda: abs(served.rig.info["overdrive"]["Drive"]["value"] - 0.52) < 1e-9)
        unsaved_count(p, 1)
        close_panel(p)
        tab(p, "vocal").click()
        unsaved_count(p, 1)  # the board's change, with the board's tab closed
        unit(p, "vocal_delay").locator(".desk-light").click()
        until(lambda: served.rig.bypassed["vocal_delay"] is True)
        unsaved_count(p, 2)
        tab(p, "master").click()
        unsaved_count(p, 2)
        # Undo takes back the newest change, on a tab that is not open.
        undo = p.locator(".desk-undo")
        expect(undo).to_have_attribute("title", "Undo bypass vocal_delay")
        undo.click()
        until(lambda: served.rig.bypassed["vocal_delay"] is False)
        unsaved_count(p, 1)
        expect(undo).to_have_attribute("title", "Undo overdrive Drive")
        # Save writes the board's change from the Master tab.
        p.locator(".desk-save").click()
        expect(p.locator(".desk-msg-text")).to_have_text("Saved electric_board")
        unsaved_count(p, 0)
        assert drive_of(rig_file(served)) == pytest.approx(0.52)
        is_selected(p, "master")
        # Revert is offered as before.
        p.locator('[data-opener="rig"]').click()
        revert = p.locator('#desk-panel [data-key^="r:rev:"]').first
        expect(revert).to_have_text("Revert", timeout=10000)
        expect(revert).not_to_have_attribute("aria-disabled", "true")
        page.close()


def test_a_v1_run_has_a_tab_per_track_and_no_master(browser):
    """A v1 run has no strips on the desk, so its inputs' why, which the
    old rack said beside them, is not here; the Record lamp says the run is
    from a v1 config (REPLACED-TESTS.md: ported (part))."""
    from test_ui_desk import lamp
    from test_ui_tabs import one_track
    from ui_fake import UiLifecycle, describe_up

    lifecycle = UiLifecycle(up="guitar_vocal")
    describe = describe_up(lifecycle.started, "guitar_vocal")
    with Served(one_track("main", ["overdrive", "octave", "delay"]), lifecycle=lifecycle,
                describe=lambda: {**describe(), "rig": None}) as served:
        page = Page(browser, served.url + "/#desk", width=1280, height=800)
        p = page.page
        expect(shown(p)).to_have_text(["overdrive", "octave", "delay"])
        expect(p.locator(".desk-rack").get_by_role("tab")).to_have_text(["main"])
        is_selected(p, "main")
        lit(p, "octave", False)
        expect(lamp(p, "amp")).to_have_attribute("title", re.compile(r"^Amp: this rig has none"))
        expect(lamp(p, "record")).to_have_attribute("title", re.compile(r"guitar_vocal was started from a v1 config"))
        expect(p.locator(".desk-strip:not(.desk-strip-blank)")).to_have_count(0)
        page.close()


def test_a_rig_of_one_channel_still_has_its_tab_and_master(browser):
    """The strip of the tab open is not marked on the desk
    (REPLACED-TESTS.md: ported (part), STRIPTAB)."""
    from test_ui_tabs import one_track

    with Served(one_track("guitar", ["overdrive", "delay"], master=True)) as served:
        page = Page(browser, served.url + "/#desk", width=1280, height=800)
        p = page.page
        expect(shown(p)).to_have_text(["overdrive", "delay"])
        expect(p.locator(".desk-rack").get_by_role("tab")).to_have_text(["guitar", "Master"])
        is_selected(p, "guitar")
        tab(p, "master").click()
        is_selected(p, "master")
        expect(shown(p)).to_have_count(0)
        page.close()
