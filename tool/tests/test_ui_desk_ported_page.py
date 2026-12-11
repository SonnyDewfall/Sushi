"""Old tests of the rack's Save and the stage's record bar, from test_ui.py,
ported to the desk at the switch (the UI plan of 2 Dec 2026, its pull
request 14): the Rig plate's Save where the rig box's was, the Rigs tab's
Save as where its form was, the desk's Undo where the rack's was, and
Record on the desk's left column where the stage's record bar was. What
each said under its buttons, the desk says on its message line, whole in
the line's title.

Each keeps the old test's name. tool/tests/REPLACED-TESTS.md lists each
beside the one it came from, with what did not come across.

Chromium against a real agent over the stand-in rig (`ui_fake`).
"""

from __future__ import annotations

import re

import pytest

pytest.importorskip("aiohttp")

from test_ui import (FIRST, Page, Watched, amp_served, browser, drive_of, edits_served, expect, post,  # noqa: E402,F401
                     record_served, rig_file, served, until)
from test_ui_desk import LONG_ARM_MS, desk_page, lamp  # noqa: E402
from test_ui_desk_library import key, lib_page, open_tab  # noqa: E402
from test_ui_desk_ported_knobs import knob, knob_page  # noqa: E402
from test_ui_desk_ported_takes import DeskPage, rec  # noqa: E402
from ui_fake import Served, UiRig  # noqa: E402


@pytest.fixture
def save_served():
    with Served(save=True) as served:
        yield served


def save(p):
    return p.locator(".desk-save")


def line(p):
    return p.locator(".desk-msg-text")


def msg(p):
    return p.locator(".desk-msg")


def unsaved_count(p, count):
    """The count on the desk's Save is its accessible name's, as the old
    page's dot was: none said at none."""
    expect(save(p)).to_have_accessible_name(
        "Save to electric_board" + (f", {count} unsaved change{'s' if count > 1 else ''}" if count else ""))


def turn_drive_down(p, steps=10):
    drive = knob(p, "overdrive Drive")
    drive.focus()
    for _ in range(steps):
        p.keyboard.press("ArrowDown")
    return drive


# --------------------------------------------------------------------------- #
# Save
# --------------------------------------------------------------------------- #

def test_save_writes_the_running_rigs_file_in_place_and_says_it_is_not_committed(browser, save_served):
    """The old rack's "Saved <time>" beside Save, titled with the file and
    "not committed when saved", has no place on the desk: Save's own title
    says when its count was last at none (REPLACED-TESTS.md: ported (part))."""
    page = knob_page(browser, save_served)
    p = page.page
    # Offered with nothing seen: the agent does not see every change.
    expect(save(p)).to_be_enabled()
    unsaved_count(p, 0)
    expect(save(p)).to_have_attribute("title", re.compile(r"\nNo unsaved changes seen since"))
    turn_drive_down(p)
    unsaved_count(p, 1)  # ten steps of one knob are one change: netted, as rig.js's unsavedChanges nets them
    expect(save(p)).to_have_attribute("title", re.compile(r"\n1 unsaved change made through the agent since"))
    save(p).click()
    expect(line(p)).to_have_text("Saved electric_board")
    expect(msg(p)).to_have_attribute("data-tone", re.compile("^(ok|good)$"))
    # A few words since #209; what was written and what git says, on hover.
    expect(msg(p)).to_have_attribute("title", re.compile(re.escape(
        "Wrote config/rigs/electric_board.yaml in place, keeping its comments.")))
    expect(msg(p)).to_have_attribute("title", re.compile(re.escape(
        f"Not committed: changed on top of commit {save_served.save.commit[:7]}. "
        "sushi-rig does not commit: that is yours to do.")))
    assert abs(drive_of(rig_file(save_served)) - 0.52) < 1e-6
    text = (save_served.save.root / "config" / "rigs" / "electric_board.yaml").read_text()
    assert "# the drive: a comment the save keeps" in text
    # The save is the baseline: nothing seen since it.
    unsaved_count(p, 0)
    expect(save(p)).to_have_attribute("title", re.compile(r"\nNo unsaved changes seen since"))
    expect(save(p)).to_have_attribute("title", re.compile(r"It is not committed: that is yours to do\.$"))
    page.close()


def test_after_a_save_a_change_is_unsaved_again_and_so_is_an_undo(browser, save_served):
    page = knob_page(browser, save_served)
    p = page.page
    turn_drive_down(p, 1)  # one step, one entry: 0.62 to 0.61
    until(lambda: abs(save_served.rig.info["overdrive"]["Drive"]["value"] - 0.61) < 1e-9)
    save(p).click()
    expect(line(p)).to_have_text("Saved electric_board")
    unsaved_count(p, 0)
    # A change after the save: the unit's light, which bypasses it (the
    # panel, which lies over the rack, closed first).
    p.locator(".desk-panel-close").click()
    p.locator('.desk-unit[data-unit="overdrive"] .desk-light').click()
    until(lambda: save_served.rig.bypassed["overdrive"] is True)
    unsaved_count(p, 1)
    # Undo it, then undo again. Until #209 the second went past the save to
    # the knob, and the save stood; the one Undo takes the save back first
    # (the file as it was, the knob unsaved again), then the knob.
    undo = p.locator(".desk-undo")
    expect(undo).to_have_attribute("title", "Undo bypass overdrive")
    undo.click()
    unsaved_count(p, 0)
    expect(undo).to_have_attribute("title", "Undo save electric_board")
    undo.click()
    # The file read once per look: two reads could straddle the write.
    until(lambda: (lambda drive: drive is None or abs(drive - 0.61) > 1e-6)(drive_of(rig_file(save_served))))
    unsaved_count(p, 1)
    expect(undo).to_have_attribute("title", "Undo overdrive Drive")
    undo.click()
    until(lambda: abs(save_served.rig.info["overdrive"]["Drive"]["value"] - 0.62) < 1e-9)
    unsaved_count(p, 0)
    page.close()


def test_a_name_the_rule_refuses_is_said_before_sending_and_a_taken_one_by_the_agent(browser, save_served):
    hall = save_served.save.root / "config" / "rigs" / "hall.yaml"
    hall.write_text("# another rig\n")
    page = knob_page(browser, save_served)
    p = page.page
    open_tab(p, "rig", "rigs")
    key(p, "r:open:saveas").click()  # Save as's name and key, under the row (RIGBOX, #257)
    name = p.locator('#desk-panel input[name="desk-save-as"]')
    name.fill("Board Two")
    save_as = key(p, "r:saveas")
    expect(save_as).to_have_attribute("aria-disabled", "true")
    expect(save_as).to_have_attribute("title", re.compile(re.escape("lowercase letters, digits, '-' and '_'")))
    name.fill("hall")
    expect(save_as).not_to_have_attribute("aria-disabled", "true")
    save_as.click()
    expect(line(p)).to_have_text("Not saved as hall")
    expect(msg(p)).to_have_attribute("data-tone", "bad")
    expect(msg(p)).to_have_attribute("title", re.compile(re.escape("a rig called hall already exists (config/rigs/hall.yaml)")))
    assert hall.read_text() == "# another rig\n"
    assert save_served.save.state["rig"] == "config/rigs/electric_board.yaml"
    expect(name).to_have_value("hall"), "the field keeps it, to choose another"
    page.close()


def test_a_refusal_from_the_agent_is_shown_with_its_reason(browser, save_served):
    """What the page cannot know ahead: a chain changed live (a plugin
    removed), which the agent refuses with why."""
    save_served.rig.chains["board"].remove("delay")
    page = desk_page(browser, save_served, unlocked=True, unlock_ms=LONG_ARM_MS)
    p = page.page
    save(p).click()
    expect(line(p)).to_have_text("Not saved")
    expect(msg(p)).to_have_attribute("data-tone", "bad")
    expect(msg(p)).to_have_attribute("title", re.compile(re.escape("the running rig lacks delay (on board), which electric_board has")))
    assert drive_of(rig_file(save_served)) is None
    page.close()


# --------------------------------------------------------------------------- #
# Record
# --------------------------------------------------------------------------- #

def test_the_elapsed_time_ticks_and_follows_the_recorders_clock(browser, record_served):
    page = DeskPage(browser, record_served, clock=True)
    p = page.page
    clock = record_served.recorder.clock
    rec(p).click()
    expect(rec(p)).to_have_text("Stop")
    elapsed = p.locator(".desk-rec-time")
    expect(elapsed).to_have_text("0:00")
    for _ in range(5):  # the recorder's clock and the page's, a second at a time
        clock.advance(1)
        p.clock.run_for(1000)
        p.wait_for_timeout(120)
    expect(elapsed).to_have_text("0:05")
    # The recorder's clock is the truth: a poll brings the page to it.
    clock.advance(60)
    p.clock.run_for(1000)
    p.wait_for_timeout(150)
    expect(elapsed).to_have_text("1:05")
    # With no answer coming (the recorder slow, the network gone), the page
    # counts on from the last one by its own clock.
    held = []
    p.route("**/record", lambda route: held.append(route))
    for _ in range(3):
        p.clock.run_for(1000)
        p.wait_for_timeout(50)
    expect(elapsed).to_have_text("1:08")
    assert held, "the polls were held"
    p.unroute_all(behavior="ignoreErrors")
    page.close()


def test_a_page_opened_mid_take_shows_it_running(browser, record_served):
    first = DeskPage(browser, record_served)
    rec(first.page).click()
    expect(first.page.locator(".desk-rec-state")).to_have_text(re.compile(r"^Recording"))
    second = DeskPage.__new__(DeskPage)
    second.asked, second.errors = [], []
    second.page = browser.new_page(viewport={"width": 1280, "height": 800})
    second.page.on("pageerror", lambda error: second.errors.append(str(error)))
    second.page.goto(record_served.url + "/#desk")
    expect(second.page.locator(".desk-rec-state")).to_have_text(re.compile(r"^Recording"))
    expect(second.page.locator(".desk-rec-well")).to_have_attribute("title", re.compile(re.escape(FIRST)))
    # The second page's key is the take's Stop, not a second Record.
    expect(rec(second.page)).to_have_text("Stop")
    rec(second.page).click()
    expect(first.page.locator(".desk-rec-state")).to_have_text(re.compile(r"^Ready"), timeout=5000)
    expect(rec(first.page)).to_have_text("Record")
    first.close()
    second.close()


def test_a_take_the_agent_refuses_shows_its_reason(browser, record_served):
    from ui_fake import Pushing

    page = DeskPage(browser, record_served)
    p = page.page
    Pushing.refuse = RuntimeError("no such port (test)")
    rec(p).click()
    # The line says the recorder's lamp, the newest; the refusal is the
    # Messages list's, whole.
    expect(msg(p)).to_have_attribute("data-tone", "bad")
    expect(msg(p)).to_have_attribute("title", re.compile(re.escape("the capture engine did not start: no such port (test)")))
    expect(rec(p)).to_have_text("Record")
    msg(p).click()
    row = p.locator("#desk-panel .desk-msg-row.standing", has_text="Not recording")
    expect(row).to_have_count(1)
    expect(row.locator("strong")).to_have_text("Not recording")
    expect(row.locator(".desk-msg-whole")).to_contain_text("the capture engine did not start: no such port (test)")
    expect(p.locator(".desk-rec-state")).to_have_text(re.compile(r"^Ready"))
    page.close()


# --------------------------------------------------------------------------- #
# The rig's state, and a switch
# --------------------------------------------------------------------------- #

def test_a_down_rig_is_a_state_and_the_page_does_not_ask_it_for_anything(browser):
    """The old rack's "Rig down" and its LOAD tile's "rig down" are the Rig
    plate's Off and its name's dash, and the Load plate's dash; its problems
    are the lamps, none of them red."""
    from ui_fake import UiLifecycle

    with Served(lifecycle=UiLifecycle(up=None)) as served:
        page = Watched(browser, served, "/#desk")
        p = page.page
        expect(p.locator(".desk-rig-word")).to_have_text("Off")
        expect(p.locator(".desk-rig-name")).to_have_text("—")
        expect(lamp(p, "engine")).to_have_attribute("data-state", "off")
        expect(lamp(p, "engine")).to_have_attribute("title", re.compile(r"^Engine: off\. No rig is up\."))
        p.wait_for_timeout(3500)  # three polls and more
        assert page.asked.count("/health") >= 3
        assert "/live" not in page.asked and "/rig/load" not in page.asked
        assert page.console == [], "a rig that is down is not an error"
        expect(p.locator('.desk-lamp[data-state="bad"]')).to_have_count(0)
        expect(p.locator(".desk-load-value")).to_have_text("—")
        page.close()


def test_a_live_that_fails_while_the_rig_is_up_is_still_the_error_it_is(browser):
    """The old rack's status line is the Engine lamp's title, its tone the
    lamp's red, and the agent's problem the lamp's last error."""
    rig = UiRig()

    def refuse(*_):
        raise __import__("sushi_rig.live", fromlist=["LiveError"]).LiveError("Sushi stopped answering (test)")

    rig.connect = refuse
    with Served(rig) as served:
        page = Watched(browser, served, "/#desk")
        p = page.page
        engine = lamp(p, "engine")
        expect(engine).to_have_attribute("title", re.compile(
            re.escape("The rig is up, but Sushi did not answer: Sushi stopped answering (test)")))
        expect(engine).to_have_attribute("data-state", "bad")
        expect(engine).to_have_attribute("title", re.compile(re.escape("Last error (GET /live): Sushi stopped answering (test)")))
        expect(p.locator(".desk-rig-word")).to_have_text("No sound")
        assert "/live" in page.asked
        assert any("502" in line for line in page.console), page.console
        page.close()


def test_a_switch_made_by_restart_says_why(browser, served):
    served.lifecycle.how["accustomed"] = ("restart", [{"code": "amp", "detail": "the amp's settings differ (test)"}])
    page = lib_page(browser, served, edit=True)
    p = page.page
    open_tab(p, "rig", "rigs")
    go = key(p, "r:go:accustomed")
    go.click()
    expect(go).to_have_text("Switch?")
    go.click()
    expect(line(p)).to_have_text("Switched to accustomed", timeout=8000)
    expect(msg(p)).to_have_attribute("title", re.compile(
        r"\nSwitched to accustomed by restart in 6\.2 s, because amp: the amp's settings differ \(test\)\."))
    expect(p.locator(".desk-rig-name")).to_have_text("accustomed")
    page.close()


def test_the_racks_empty_message_follows_the_rig_through_a_start_that_fails(browser):
    """The desk's rack draws no message when it is empty, so what it said
    through the start is not here (REPLACED-TESTS.md: ported (part)). What
    is: the start said while it runs, the refusal said after, and the rack
    still empty with the rig off."""
    from test_ui_desk_rig import down_page
    from ui_fake import UiLifecycle

    world = UiLifecycle(up=None)
    world.delay = 1.5
    world.refuse_up = "no machine file for this host (test)"
    with Served(lifecycle=world) as served:
        page = down_page(browser, served, last="electric-delay", unlocked=True)
        p = page.page
        expect(p.locator(".desk-unit:not([data-unit=\"\"])")).to_have_count(0)
        p.locator(".desk-power").click()
        expect(line(p)).to_have_text("Starting electric-delay…")
        expect(msg(p)).to_have_attribute("data-tone", "busy")
        expect(msg(p)).to_have_attribute("title", re.compile(r"\nNot started: electric-delay\."), timeout=8000)
        expect(msg(p)).to_have_attribute("data-tone", "bad")
        expect(p.locator(".desk-rig-word")).to_have_text("Off")
        expect(p.locator(".desk-unit:not([data-unit=\"\"])")).to_have_count(0)
        page.close()


# --------------------------------------------------------------------------- #
# Plugins added from elsewhere, and saved
# --------------------------------------------------------------------------- #

def test_a_mono_plugin_added_is_one_card_and_one_change_and_its_copy_is_not_shown(browser, edits_served):
    served = edits_served
    page = desk_page(browser, served)
    p = page.page
    post(served, "/live/add", {"track": "vocal", "uri": "http://guitarix.sourceforge.net/plugins/gxts9#ts9sim",
                               "name": "grit"})
    assert served.rig.chains["vocal"] == ["vocal_delay", "grit", "grit_to_stereo", "vocal_send"]
    # Counted while its tab is closed, and there when the tab is opened.
    expect(p.locator('.desk-tab[data-tab="board"]')).to_have_attribute("aria-selected", "true")
    unsaved_count(p, 1)
    p.locator('.desk-tab[data-tab="vocal"]').click()
    expect(p.locator('.desk-rack .desk-unit:not([data-unit=""]) .desk-unit-name')).to_have_text(["vocal_delay", "grit"])
    p.locator(".desk-edit").click()  # #209: Play holds the undo of an add
    p.locator(".desk-edit").click()
    expect(p.locator(".desk-edit")).to_have_class(re.compile(r"\blit\b"))
    p.locator(".desk-undo").click()
    until(lambda: served.rig.chains["vocal"] == ["vocal_delay", "vocal_send"])
    unsaved_count(p, 0)
    page.close()


def test_a_save_after_an_add_and_a_remove_writes_them_and_nothing_is_unsaved(browser):
    from ui_fake import fixture_library

    with Served(save=True, library=fixture_library) as served:
        page = desk_page(browser, served, unlocked=True, unlock_ms=LONG_ARM_MS)
        p = page.page
        post(served, "/live/add", {"track": "board", "uri": "http://drobilla.net/plugins/mda/Delay", "name": "slap"})
        post(served, "/live/remove", {"processor": "octave"})
        unsaved_count(p, 2)
        save(p).click()
        expect(line(p)).to_have_text("Saved electric_board")
        unsaved_count(p, 0)
        chain = rig_file(served)["channels"][0]["chain"]
        assert [e["name"] for e in chain] == ["overdrive", "delay", "slap"]
        assert chain[2] == {"name": "slap", "uri": "http://drobilla.net/plugins/mda/Delay"}, \
            "at its defaults: its name and URI"
        text = (served.save.root / "config" / "rigs" / "electric_board.yaml").read_text()
        assert "# the drive: a comment the save keeps" in text
        page.close()


def test_a_load_update_leaves_the_lock_button_and_its_focus_alone(browser, served):
    """The Load plate changes with every sample; Edit, the old Lock, is the
    same key, still focused, after it has."""
    page = desk_page(browser, served)
    p = page.page
    load = p.locator(".desk-load-value")
    expect(load).to_have_text("26%")
    edit = p.locator(".desk-edit")
    edit.focus()
    handle = edit.element_handle()
    served.pw_top_output = served.pw_top_output.replace("0.23    2", "0.53    2")  # NAM's B/Q
    expect(load).to_have_text("56%", timeout=8000)
    assert handle.evaluate("(e) => e.isConnected && document.activeElement === e"), \
        "the same Edit key, still focused"
    page.close()


# --------------------------------------------------------------------------- #
# The amp
# --------------------------------------------------------------------------- #

def test_the_model_list_arriving_rebuilds_no_fader_under_the_hand(browser, amp_served):
    """GET /amp/models answers a poll after the unit is drawn; the dial
    pressed before it came is the same dial after, and the drag goes on.
    The picker is the amp panel's, which lies over the rack: it is read
    before the press and after the drag, with the panel open."""
    from test_ui_desk_amp import amp_desk, amp_panel, unit

    held = []
    page = Page.__new__(Page)
    page.page = browser.new_page(viewport={"width": 1280, "height": 800})
    page.errors = []
    p = page.page
    p.on("pageerror", lambda error: page.errors.append(str(error)))
    p.route("**/amp/models", lambda route: held.append(route))
    p.add_init_script(f"window.SUSHI_TEST_UNLOCK_MS = {LONG_ARM_MS}; window.SUSHI_TEST_ARM_MS = {LONG_ARM_MS};")
    p.goto(amp_served.url + "/#desk")
    p.evaluate("() => { localStorage.setItem('sushi-rig.visualiser', JSON.stringify({ on: false }));"
               " localStorage.setItem('sushi-rig.locked', 'off'); }")
    held.clear()
    p.reload()
    expect(unit(p).locator(".desk-dial-name")).to_have_text(["Input", "Output"])
    # The list is still out: the panel's picker has only the model playing.
    unit(p).locator(".desk-amp-more").click()
    expect(amp_panel(p).locator("option")).to_have_count(1)
    p.locator(".desk-panel-close").click()
    expect(amp_panel(p)).to_be_hidden()
    fader = unit(p).get_by_role("slider", name="amp Output Lvl")
    handle = fader.element_handle()
    box = fader.bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    p.mouse.move(x, y)
    p.mouse.down()
    p.mouse.move(x, y - 10, steps=2)
    until(lambda: "Output Lvl" in amp_served.amp.carla.values())
    pressed = amp_served.amp.carla.values()["Output Lvl"]
    before = p.evaluate("() => window.sushiRigUpdaters()")
    assert len(held) == 1, "the list was asked for, and is held back"
    held[0].continue_()
    p.wait_for_function("() => performance.getEntriesByType('resource').some((r) => r.name.endsWith('/amp/models') && r.responseEnd > 0)")
    assert handle.evaluate("(e) => e.isConnected && document.activeElement === e"), "the dial under the hand is the same one"
    p.mouse.move(x, y - 60, steps=5)
    p.mouse.up()
    until(lambda: amp_served.amp.carla.values()["Output Lvl"] > pressed + 1)
    assert p.evaluate("() => window.sushiRigUpdaters()") == before, "the list added no dial's updater again"
    unit(p).locator(".desk-amp-more").click()
    expect(amp_panel(p).locator("option")).to_have_count(3)
    p.unroute_all(behavior="ignoreErrors")
    page.close()


def test_the_updaters_stay_flat_as_the_amp_region_is_rebuilt(browser, amp_served):
    """Picking a model, letting the armed Load go, a model list arriving:
    each redraws the amp's panel alone, and none adds its dials' updaters
    again."""
    from test_ui_desk_amp import amp_desk, amp_panel, amp_drawn, opened

    page = amp_desk(browser, amp_served)
    p = page.page
    amp_drawn(p)
    opened(p)
    picker = amp_panel(p).get_by_role("combobox", name="Amp model")
    expect(picker).to_be_enabled()
    expect(amp_panel(p).locator("option")).to_have_count(3)
    first = p.evaluate("() => window.sushiRigUpdaters()")
    assert first["rack"] > 0, first
    load = amp_panel(p).locator(".desk-amp-load")
    for _ in range(5):
        picker.select_option("Edge.nam")
        load.click()
        expect(load).to_have_text("Restart?")
        picker.select_option("Clean Room.nam")
        expect(load).to_have_text("Load")
    p.wait_for_timeout(1200)  # a poll or so, to rebuild whatever it would
    assert p.evaluate("() => window.sushiRigUpdaters()") == first
    expect(amp_panel(p).get_by_role("slider", name="amp Output Lvl")).to_have_attribute("aria-valuetext", "−3.0 dB")
    page.close()
