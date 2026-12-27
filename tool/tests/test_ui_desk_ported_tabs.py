"""Old tests of the rack's channel tabs (#140), from test_ui_tabs.py,
ported to the desk at the switch (the UI plan of 2 Dec 2026, its pull
request 14): the desk rack's row of chains where the rack's tabs were,
its units where the rows were, and the panel's dials where a row's knobs
were.

Not here: a dial held while another device adds or moves a plugin
ahead of it (three old tests). The desk leaves the held unit's place as
it was until the dial is let go, so the rack shows a name twice; those
were dropped (REPLACED-TESTS.md: HELDSLOT). A strip opening its tab, the
plugin's own name under a unit's and a tab's marks came to the desk in
#316, and their tests are test_ui_desk_adds.py's (STRIPTAB, PLUGNAME,
TABMARKS).

Each keeps the old test's name. REPLACED-TESTS.md listed each
beside the one it came from, with what did not come across.

Chromium against a real agent over the stand-in rig (`ui_fake`).
"""

from __future__ import annotations

import re
import time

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
    served.push()  # as the agent pushes the restart that takes it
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
    """A bypass made at Sushi by something that is not a page, a pedal:
    the agent pushes it, and the page's read after the push is the first
    any page hears of it (as test_ui_tabs.py's)."""
    with served.rig.lock:
        served.rig.bypassed[name] = bypassed
    served.push()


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
        # Save as's name and key, under the Rigs tab's row (RIGBOX, #257).
        p.locator('#desk-panel [data-key="r:open:saveas"]').click()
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
    """The desk has no master strip (Master is its own plate), so with
    Master open no strip is marked: the old "Master's strip marked open"
    has no counterpart (REPLACED-TESTS.md: ported (part), STRIPTAB)."""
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


def test_a_failed_live_keeps_the_amp_card_where_it_is_and_a_drag_on_its_fader(browser):
    """Finding 1: with Sushi not answering, the amp is Carla's and still
    works; one failed poll must not take its unit away from under a dial.
    With no chain ever read, no tabs; the amp's unit on its own there
    (AMPALONE) is test_ui_desk_gaps.py's
    test_with_sushi_silent_from_the_first_the_amp_is_on_its_own_and_its_levels_turn."""
    from test_ui_desk import lamp
    from test_ui_desk_amp import amp_desk, amp_drawn
    from test_ui_desk_amp import unit as amp_unit
    from test_ui_tabs import failing_live

    with Served(amp=True) as served:
        page = amp_desk(browser, served)
        p = page.page
        amp_drawn(p)
        dial = amp_unit(p).get_by_role("slider", name="amp Output Lvl")
        handle = dial.element_handle()
        box = dial.bounding_box()
        x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
        p.mouse.move(x, y)
        p.mouse.down()
        p.mouse.move(x, y - 10, steps=2)
        until(lambda: "Output Lvl" in served.amp.carla.values())
        pressed = served.amp.carla.values()["Output Lvl"]
        recover = failing_live(p)
        expect(lamp(p, "engine")).to_have_attribute("title", re.compile("The rig is up, but Sushi did not answer"), timeout=4000)
        p.wait_for_timeout(1200)  # another poll, failing too
        expect(amp_unit(p)).to_be_visible()
        assert dial.bounding_box() == box, "the unit did not move"
        assert handle.evaluate("(e) => e.isConnected")
        expect(p.locator(".desk-rack").get_by_role("tab")).to_have_text(["board", "vocal", "Master"])  # kept while the rig is up
        p.mouse.move(x, y - 60, steps=5)
        p.mouse.up()
        until(lambda: served.amp.carla.values()["Output Lvl"] > pressed + 1)
        recover()
        expect(lamp(p, "engine")).to_have_attribute("data-state", "ok", timeout=4000)
        expect(shown(p).first).to_be_visible(timeout=4000)
        page.close()
        # Failing from the first: no chain read, no tabs.
        page = Page.__new__(Page)
        page.page = browser.new_page(viewport={"width": 1280, "height": 800})
        page.errors = []
        page.page.on("pageerror", lambda error: page.errors.append(str(error)))
        failing_live(page.page)
        page.page.goto(served.url + "/#desk")
        expect(lamp(page.page, "engine")).to_have_attribute("title", re.compile("Sushi did not answer"), timeout=4000)
        expect(page.page.locator(".desk-rack").get_by_role("tab")).to_have_count(0)
        page.close()


@pytest.mark.parametrize("late", [0.6, 3.0], ids=["answered in time", "answered past the wait"])
def test_nothing_moves_when_what_places_the_amp_arrives_late(browser, late):
    """Finding 3: the chain is not drawn and then pushed aside by the amp.
    Held until the answers that place the amp arrive or a bounded wait ends
    (then the first channel, and it stays there for the run)."""
    from test_ui_desk_amp import unit as amp_unit
    from test_ui_tabs import hold

    with Served(amp=True) as served:
        page = Page.__new__(Page)
        page.page = browser.new_page(viewport={"width": 1280, "height": 800})
        page.errors = []
        p = page.page
        p.on("pageerror", lambda error: page.errors.append(str(error)))
        release = hold(p, "**/machine/roles", "**/rigs/*/channels")
        p.goto(served.url + "/#desk")
        expect(p.locator(".desk-rig-word")).to_have_text(re.compile(r"^Up "))
        seen = []
        place = """() => { const u = document.querySelector('.desk-rack .desk-unit[data-unit="overdrive"]');
          const a = document.querySelector('.desk-amp-unit'); const at = (e) => { const b = e.getBoundingClientRect(); return [Math.round(b.x), Math.round(b.y)]; };
          return [u ? at(u) : null, a && a.offsetParent ? at(a) : null]; }"""
        deadline = time.monotonic() + late
        while time.monotonic() < deadline:
            seen.append(p.evaluate(place))
            time.sleep(0.1)
        release()
        expect(amp_unit(p)).to_be_visible(timeout=4000)
        expect(unit(p, "overdrive")).to_be_visible()
        expect(p.locator(".desk-rack").get_by_role("tab")).to_have_text(["board", "vocal", "Master"])
        final = p.evaluate(place)
        time.sleep(1.5)  # the answers in, a poll or so
        assert p.evaluate(place) == final
        # Before: nothing drawn yet, or (past the wait) drawn where it ends up.
        assert all(s in ([None, None], final) for s in seen), seen
        if late > 2.5:
            assert final in seen, "past the wait the chain was drawn, with the amp, in the first channel"
        else:
            assert final not in seen, "in time, nothing was drawn before the answers"
        page.close()


def test_the_amps_tab_waits_for_the_new_runs_own_tabs(browser):
    """A restart with a channel more, whose first polls find Sushi not
    answering: the run before's tabs are not kept for it, so the amp is not
    placed against them; it is placed with the new run's own, in the new
    channel. The amp's unit on its own while there are no tabs (AMPALONE)
    is test_ui_desk_gaps.py's
    test_a_new_runs_first_polls_show_the_amp_on_its_own_then_in_its_own_tab."""
    from datetime import datetime, timezone

    from test_ui_desk_amp import unit as amp_unit
    from test_ui_tabs import failing_live, roles_answer

    with Served(amp=True) as served:
        page = Page.__new__(Page)
        page.page = browser.new_page(viewport={"width": 1280, "height": 800})
        page.errors = []
        p = page.page
        p.on("pageerror", lambda error: page.errors.append(str(error)))
        said = {"used_by": ["board"]}
        p.route("**/machine/roles", lambda route: route.fulfill(json=roles_answer(said["used_by"])))
        p.goto(served.url + "/#desk")
        expect(amp_unit(p)).to_be_visible()
        is_selected(p, "board")
        # The restart: a channel gtr2 on the guitar's input, Sushi not answering yet.
        recover = failing_live(p)
        served.rig.add_track("gtr2")
        said["used_by"] = ["gtr2"]
        served.lifecycle.started = datetime.now(timezone.utc).replace(microsecond=0)
        expect(p.locator(".desk-rack").get_by_role("tab")).to_have_count(0, timeout=5000)  # the run before's tabs are not this run's
        time.sleep(2.5)  # past the hold's bound: nothing was decided against tabs that are not there
        recover()
        expect(p.locator(".desk-rack").get_by_role("tab")).to_have_text(["board", "vocal", "gtr2", "Master"], timeout=5000)
        expect(amp_unit(p)).to_be_hidden()
        tab(p, "gtr2").click()
        expect(amp_unit(p)).to_be_visible()
        page.close()


def held_drag_across(p, served, between):
    """A drag on the delay unit's Feedback, with `between()` done in the
    middle and a poll or two after it: the dial must stay, the chain must
    never be held back, and the drag land (as test_ui_tabs.py's)."""
    dial = unit(p, "delay").get_by_role("slider", name="delay Feedback")
    box = dial.bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    handle = dial.element_handle()
    calls = sum(1 for c in served.rig.calls if c[0] == "plugins")
    p.mouse.move(x, y)
    p.mouse.down()
    p.mouse.move(x, y - 32, steps=4)
    between()
    held = []
    for _ in range(25):  # 2.5 s: two polls and a load reading, watched for the hold
        held.append(shown(p).count())
        time.sleep(0.1)
    assert held == [3] * 25, "the chain was never held back"
    assert handle.evaluate("(e) => e.isConnected && !!e.dataset.dragging"), "the dial, still held"
    p.mouse.move(x, y - 64, steps=4)
    p.mouse.up()
    until(lambda: abs(served.rig.info["delay"]["Feedback"]["value"] - 0.55) < 1e-6)
    assert sum(1 for c in served.rig.calls if c[0] == "plugins") == calls, "the plugins were not read again"


def after_a_live_switch(browser, served):
    """The desk, after a live switch has put an `op: "rig"` entry in the log."""
    assert post(served, "/rig/switch", {"config_name": "accustomed"})["ok"]
    page = lib_page(browser, served, edit=True)
    expect(page.page.locator(".desk-rig-name")).to_have_text("accustomed")
    expect(shown(page.page)).to_have_text(["overdrive", "octave", "delay"])
    return page


def test_a_log_trimmed_past_the_rig_switch_is_no_switch(browser, served):
    """The log keeps its last 500 entries, so knob turns trim the rig
    switch's entry away: that is not another rig."""
    page = after_a_live_switch(browser, served)
    p = page.page
    trim = {"on": False}

    def log(route):
        if not trim["on"]:
            route.continue_()
            return
        body = route.fetch().json()
        last = max(i for i, e in enumerate(body["log"]) if e["op"] == "rig")
        route.fulfill(json={**body, "first": (body.get("first") or 0) + last + 1, "log": body["log"][last + 1:]})

    p.route("**/live/log", log)
    held_drag_across(p, served, lambda: trim.update(on=True))
    p.unroute_all(behavior="ignoreErrors")
    page.close()


def test_one_unread_log_is_no_switch(browser, served):
    page = after_a_live_switch(browser, served)
    p = page.page
    fail = {"left": 0}

    def log(route):
        if fail["left"]:
            fail["left"] -= 1
            route.fulfill(status=500, json={"ok": False, "reason": "the log could not be read (test)"})
        else:
            route.continue_()

    p.route("**/live/log", log)
    held_drag_across(p, served, lambda: fail.update(left=1))
    p.unroute_all(behavior="ignoreErrors")
    page.close()


ROW_CONTROLS = [
    ("overdrive", "the dial", lambda p: unit(p, "overdrive").get_by_role("slider").first),
    ("overdrive", "a value field", None),
    ("overdrive", "the switch", lambda p: unit(p, "overdrive").locator(".desk-light")),
    ("overdrive", "a move button", lambda p: unit(p, "overdrive").locator(".desk-handle-left")),
    ("overdrive", "the name", lambda p: unit(p, "overdrive").locator(".desk-more")),
    ("slim", "the switch", lambda p: unit(p, "overdrive").locator(".desk-light")),
    ("slim", "the name", lambda p: unit(p, "overdrive").locator(".desk-more")),
]


@pytest.mark.parametrize("row, what, find", ROW_CONTROLS, ids=[f"{r} row, {w}" for r, w, _ in ROW_CONTROLS])
def test_a_row_rebuilt_gives_the_focus_back_to_the_same_control(browser, served, row, what, find):
    """Each kind of control a unit has, on one that is on and one bypassed
    (the old slim row): its profile arrives after it has the focus, the
    unit is drawn again, and the focus is on the same control of the new
    one, found by what it is. A unit's name is its More, a row's move
    button its ear; its value fields are the panel's, over the rack, drawn
    with the profile already in (REPLACED-TESTS.md: ported (part) for the
    value field: the field is checked to keep the focus as the profile
    comes)."""
    page = Page.__new__(Page)
    page.page = browser.new_page(viewport={"width": 1280, "height": 800})
    page.errors = []
    p = page.page
    p.on("pageerror", lambda error: page.errors.append(str(error)))
    p.add_init_script("localStorage.setItem('sushi-rig.locked', 'off');")
    held = []
    p.route("**/profiles", lambda route: held.append(route))
    p.goto(served.url + "/#desk")
    expect(unit(p, "overdrive")).to_be_visible()
    from test_ui_desk_rack import PROFILED, dial_names

    expect(dial_names(p, "overdrive")).not_to_have_text(PROFILED)
    if row == "slim":
        pedal(served, "overdrive", True)
        lit(p, "overdrive", False)
    if find is None:
        unit(p, "overdrive").locator(".desk-more").click()
        control = p.locator("#desk-panel").get_by_role("textbox", name="overdrive Drive value", exact=True)
    else:
        control = find(p)
    control.focus()
    before = control.element_handle()
    key = before.evaluate("(e) => e.dataset.focus || e.getAttribute('aria-label')")
    for route in held:
        route.continue_()
    if find is None:
        p.wait_for_timeout(1500)  # the profile in, a poll or so
        assert p.evaluate("() => document.activeElement.dataset.focus || document.activeElement.getAttribute('aria-label')") == key
        assert p.evaluate("() => document.activeElement.getAttribute('aria-label')") == "overdrive Drive value"
        assert p.evaluate("() => document.activeElement.closest('#desk-panel') !== null")
    else:
        expect(dial_names(p, "overdrive")).to_have_text(PROFILED)
        assert before.evaluate("(e) => !e.isConnected"), "the unit was drawn again"
        assert p.evaluate("() => document.activeElement.dataset.focus || document.activeElement.getAttribute('aria-label')") == key
        assert p.evaluate("() => document.activeElement.closest('.desk-unit').dataset.unit") == "overdrive"
    page.close()


def test_a_switch_after_the_agent_restarted_is_read_as_another_rig(browser, served):
    """Through the page: /health names another agent start, and its log has a
    switch as its first entry, numbered below what the page had seen. The
    page reads the plugins again, as for any other rig."""
    for i in range(41):  # a log of 41 entries seen first: the new agent's entry 0 is below them
        assert post(served, "/live/parameter", {"processor": "delay", "parameter": "Feedback", "value": 0.3 + i / 1000})["ok"]
    page = desk(browser, served)
    p = page.page
    restarted = {"on": False}

    def health(route):
        body = route.fetch().json()
        if restarted["on"]:
            body["agent"]["started_at"] = "2099-01-01T00:00:00+00:00"
        route.fulfill(json=body)

    def log(route):
        if not restarted["on"]:
            route.continue_()
            return
        route.fulfill(json={"ok": True, "first": 0, "log": [{"op": "rig", "args": {"rig": "electric_board", "how": "live"},
                                                             "previous": "electric_board", "at": "2099-01-01T00:00:01+00:00"}]})

    p.route("**/health", health)
    p.route("**/live/log", log)
    # Waited for with the page's own clock: a route that fetches is served
    # only while this thread is in a Playwright call, which time.sleep is not.
    p.wait_for_timeout(1200)
    calls = sum(1 for c in served.rig.calls if c[0] == "plugins")
    restarted["on"] = True
    for _ in range(50):
        if sum(1 for c in served.rig.calls if c[0] == "plugins") > calls:
            break
        p.wait_for_timeout(100)
    assert sum(1 for c in served.rig.calls if c[0] == "plugins") > calls, "the plugins were read again"
    expect(shown(p)).to_have_text(["overdrive", "octave", "delay"])
    p.unroute_all(behavior="ignoreErrors")
    page.close()


def test_a_profile_arriving_under_a_drag_waits_for_the_drag_to_end(browser, served):
    """Profiles later than the first draw's wait draw a unit again with its
    profile's dials; one with a dial being dragged is left as it is until
    the drag ends, so the drag lands, and then the unit takes its profile."""
    from test_ui_desk_rack import PROFILED, dial_names
    from test_ui_tabs import hold

    page = Page.__new__(Page)
    page.page = browser.new_page(viewport={"width": 1280, "height": 800})
    page.errors = []
    p = page.page
    p.on("pageerror", lambda error: page.errors.append(str(error)))
    release = hold(p, "**/profiles")
    p.goto(served.url + "/#desk")
    expect(unit(p, "overdrive")).to_be_visible(timeout=5000)  # past the wait, plain
    expect(dial_names(p, "overdrive")).not_to_have_text(PROFILED)
    # Drawn before they are read: "not PROFILED" holds of none at all too, and
    # names read as none would be compared with the drawn ones after.
    expect(dial_names(p, "overdrive")).not_to_have_count(0)
    plain = dial_names(p, "overdrive").all_inner_texts()
    dial = unit(p, "overdrive").get_by_role("slider", name="overdrive Drive")
    box = dial.bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    handle = dial.element_handle()
    p.mouse.move(x, y)
    p.mouse.down()
    p.mouse.move(x, y - 32, steps=4)
    release()
    p.wait_for_timeout(1500)  # the profiles in, a poll
    assert handle.evaluate("(e) => e.isConnected && !!e.dataset.dragging"), "the dragged unit was left as it was"
    expect(dial_names(p, "overdrive")).to_have_text(plain)
    p.mouse.move(x, y - 64, steps=4)
    p.mouse.up()
    until(lambda: abs(served.rig.info["overdrive"]["Drive"]["value"] - 0.82) < 1e-6)
    expect(dial_names(p, "overdrive")).to_have_text(PROFILED)
    expect(unit(p, "overdrive").get_by_role("slider", name="overdrive Drive")).to_have_attribute("aria-valuetext", "0.82")
    page.close()


def all_page(browser, served):
    """The desk with the GxTS9 profile as shipped but for its Level, hidden
    (as test_ui_tabs.py's `all_page`), in Play; the overdrive's panel open."""
    import json

    from test_ui_desk import LONG_ARM_MS

    page = browser.new_page(viewport={"width": 1280, "height": 800})
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))

    def hide_level(route):
        answer = route.fetch()
        body = answer.json()
        for profile in body["profiles"].values():
            for entry in profile["parameters"]:
                if entry["name"] == "Level" and entry.get("symbol") == "fslider0_":
                    entry["visibility"] = "hidden"
        route.fulfill(response=answer, body=json.dumps(body))

    page.add_init_script(f"window.SUSHI_TEST_UNLOCK_MS = {LONG_ARM_MS};")
    page.add_init_script("localStorage.setItem('sushi-rig.locked', 'on');")
    page.route("**/profiles", hide_level)
    page.goto(served.url + "/#desk")
    from test_ui_desk_rack import PROFILED, dial_names

    # Drawn first, by the profile served (Level hidden), so the check below
    # reads the drawn dials and cannot hold before the chain is drawn.
    expect(dial_names(page, "overdrive")).to_have_text(["Drive", "Tone"])
    expect(dial_names(page, "overdrive")).not_to_have_text(PROFILED)  # Level hidden: not the shipped dials
    return page, errors


def test_a_cards_all_shows_what_its_profile_hides_and_hides_it_again(browser, served):
    """#139: the overdrive's profile hides its Level here. The panel's All
    shows it, drawn plainly under "Hidden by the profile", and takes it away
    again. Not in Play: a plugin's panel opens only in Edit on the desk, so
    the old card's All pressed locked has no counterpart (REPLACED-TESTS.md:
    ported (part)). Its BYPASS, which the profile hides too, is the
    plugin's own bypass and is never shown: Sushi's is the one to use."""
    p, errors = all_page(browser, served)
    try:
        # The panel opens in Edit: More is held in Play.
        p.locator(".desk-edit").click()
        p.locator(".desk-edit").click()
        expect(p.locator(".desk-edit")).to_have_class(re.compile(r"\blit\b"))
        unit(p, "overdrive").locator(".desk-more").click()
        card = p.locator("#desk-panel")
        expect(p.locator(".desk-panel-name")).to_have_text("overdrive")
        toggle = card.get_by_role("button", name="All", exact=True)
        expect(toggle).to_have_attribute("aria-pressed", "false")
        expect(card.get_by_text("Hidden by the profile")).to_have_count(0)
        expect(card.get_by_role("slider", name="overdrive Level")).to_have_count(0)
        toggle.click()
        toggle = card.get_by_role("button", name="All", exact=True)
        expect(toggle).to_have_attribute("aria-pressed", "true")
        expect(card.get_by_text("Hidden by the profile")).to_be_visible()
        expect(card.get_by_role("slider", name="overdrive Level")).to_be_visible()
        expect(card.get_by_role("button", name="overdrive BYPASS")).to_have_count(0)
        toggle = card.get_by_role("button", name="All", exact=True)
        toggle.click()
        expect(card.get_by_role("button", name="All", exact=True)).to_have_attribute("aria-pressed", "false")
        expect(card.get_by_role("slider", name="overdrive Level")).to_have_count(0)
        p.locator(".desk-panel-close").click()
        unit(p, "octave").locator(".desk-more").click()
        expect(p.locator(".desk-panel-name")).to_have_text("octave")
        expect(card.get_by_role("button", name="All", exact=True)).to_have_count(0)
    finally:
        p.close()
    assert errors == []


def test_as_shipped_the_overdrive_has_no_all_since_its_profile_hides_only_its_own_bypass(browser, served):
    page = desk(browser, served)
    p = page.page
    unit(p, "overdrive").locator(".desk-more").click()
    card = p.locator("#desk-panel")
    expect(p.locator(".desk-panel-name")).to_have_text("overdrive")
    expect(card.get_by_text("Drive", exact=True).first).to_be_visible()
    expect(card.locator(".row-act.all")).to_have_count(0)
    expect(card.get_by_role("button", name="overdrive BYPASS")).to_have_count(0)
    page.close()
