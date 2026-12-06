"""Old tests of setting values (2026-11-06), from test_ui_knobs.py, ported
to the desk at the switch (the UI plan of 2 Dec 2026, its pull request 14):
the knob, its value field and the wheel in a plugin's panel (opened by its
unit's More, the old rack's knob() as it was), the amp's level in its panel
and on its dial, what the mix says with no rig or a v1 run, and the wheel
over a fader a blend drives.

Each keeps the old test's name and asserts what it asserted, against the
panel where the old rack's open row was. tool/tests/REPLACED-TESTS.md lists
each beside the one it came from.

Chromium against a real agent over the stand-in rig (`ui_fake`); not a
real Sushi.
"""

from __future__ import annotations

import re
import time

import pytest

pytest.importorskip("aiohttp")

from test_ui import Page, browser, expect, post, served, slider  # noqa: E402,F401
from test_ui_desk import LONG_ARM_MS, desk_page, recorder_ready, until  # noqa: E402
from test_ui_desk_mix import line  # noqa: E402
from test_ui_desk_rack import PROFILED, dial_names, rack_drawn  # noqa: E402
from ui_fake import Served, UiLifecycle, describe_up  # noqa: E402


def rest_on(p, box):
    """As test_ui_knobs.py's: the pointer on a control's middle, resting:
    the wheel is the control's only once the pointer has rested on it
    (R.takesWheel)."""
    p.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    time.sleep(0.4)


def drive_value(served):
    return served.rig.info["overdrive"]["Drive"]["value"]


def panel(p):
    return p.locator("#desk-panel")


def knob_page(browser, served, name="overdrive"):
    """`#desk` over `served` in Edit, the rack drawn, and `name`'s panel
    open from its unit's More: its knobs are the old rack's."""
    page = desk_page(browser, served, unlocked=True, unlock_ms=LONG_ARM_MS)
    p = page.page
    rack_drawn(p, ["overdrive", "octave", "delay"])
    expect(dial_names(p, "overdrive")).to_have_text(PROFILED)
    p.locator(f'.desk-unit[data-unit="{name}"] .desk-more').click()
    expect(p.locator(".desk-panel-name")).to_have_text(name)
    return page


def knob(p, name):
    return slider(panel(p), name)


def field(p, name):
    return panel(p).get_by_role("textbox", name=f"{name} value")


def away(p):
    """A press on nothing that is a key: the Rig plate's legend."""
    p.locator(".desk-legend").first.click()


def test_a_drag_of_n_pixels_moves_by_n_over_the_sweep_and_shift_by_a_tenth(browser, served):
    page = knob_page(browser, served)
    p = page.page
    box = knob(p, "overdrive Drive").locator("svg").bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    p.mouse.move(x, y)
    p.mouse.down()
    p.mouse.move(x, y - 32, steps=4)  # 32 of 320 px: a tenth of the travel
    p.mouse.up()
    expect(knob(p, "overdrive Drive")).to_have_attribute("aria-valuetext", "0.72")
    until(lambda: abs(drive_value(served) - 0.72) < 1e-6)
    # Leaving the knob mid-drag does not drop it: the pointer is captured.
    p.mouse.move(x, y)
    p.mouse.down()
    p.mouse.move(x + 300, y + 64, steps=8)
    p.mouse.up()
    until(lambda: abs(drive_value(served) - 0.52) < 1e-6)
    # Shift: a tenth of the speed, 64 px is 0.02, and no snapping.
    p.mouse.move(x, y)
    p.keyboard.down("Shift")
    p.mouse.down()
    p.mouse.move(x, y - 64, steps=8)
    p.mouse.up()
    p.keyboard.up("Shift")
    expect(knob(p, "overdrive Drive")).to_have_attribute("aria-valuetext", "0.54")
    page.close()


def test_a_drag_holds_a_whole_number_for_a_little_further(browser, served):
    """Level (-20 to +4) at -3.0: 320 px is 24 units, so 4 px up is +0.3,
    still held on -3; 11 px up is +0.825, let go."""
    page = knob_page(browser, served)
    p = page.page
    level = knob(p, "overdrive Level")
    box = level.locator("svg").bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    p.mouse.move(x, y)
    p.mouse.down()
    p.mouse.move(x, y - 1)  # +0.075: caught
    p.mouse.move(x, y - 4, steps=2)  # +0.3: held
    expect(level).to_have_attribute("aria-valuetext", "−3.0")
    p.mouse.move(x, y - 11, steps=4)  # +0.825: let go
    expect(level).to_have_attribute("aria-valuetext", "−2.2")
    p.mouse.move(x, y - 26, steps=4)  # +1.95: within 0.15 of -1, caught there
    expect(level).to_have_attribute("aria-valuetext", "−1.0")
    p.mouse.up()
    page.close()


def test_the_wheel_steps_a_knob_a_notch_at_a_time_and_only_scrolls_it(browser, served):
    page = knob_page(browser, served)
    p = page.page
    level = knob(p, "overdrive Level")
    box = level.locator("svg").bounding_box()
    rest_on(p, box)
    scrolls = "() => [document.scrollingElement.scrollTop, document.querySelector('#desk-panel .desk-panel-scroll').scrollTop]"
    scroll = p.evaluate(scrolls)
    p.mouse.wheel(0, -100)
    expect(level).to_have_attribute("aria-valuetext", "−2.8")
    p.mouse.wheel(0, -100)
    p.mouse.wheel(0, -100)
    expect(level).to_have_attribute("aria-valuetext", "−2.4")
    p.keyboard.down("Shift")
    p.mouse.wheel(0, 100)
    p.keyboard.up("Shift")
    expect(level).to_have_attribute("aria-valuetext", "−2.4")  # -2.42: shown to a tenth
    assert p.evaluate(scrolls) == scroll, "neither the page nor the panel scrolled"
    until(lambda: abs(served.rig.info["overdrive"]["Level"]["value"] - (-2.42 + 20) / 24) < 1e-6)
    page.close()


def test_the_keys_step_and_go_to_the_ends(browser, served):
    page = knob_page(browser, served)
    p = page.page
    level = knob(p, "overdrive Level")
    level.focus()
    p.keyboard.press("PageUp")
    expect(level).to_have_attribute("aria-valuetext", "−1.0")
    p.keyboard.press("End")
    expect(level).to_have_attribute("aria-valuetext", "4.0")
    p.keyboard.press("Home")
    expect(level).to_have_attribute("aria-valuetext", "−20.0")
    page.close()


def test_a_value_is_typed_with_enter_escape_puts_it_back_and_nonsense_is_refused_in_place(browser, served):
    page = knob_page(browser, served)
    p = page.page
    box = field(p, "overdrive Level")
    box.click()
    assert p.evaluate("() => [document.activeElement.selectionStart, document.activeElement.selectionEnd]") == [0, 4], \
        "a click selects what is there"
    p.keyboard.type("-7.25 dB")
    p.keyboard.press("Enter")
    until(lambda: abs(served.rig.info["overdrive"]["Level"]["value"] - (-7.25 + 20) / 24) < 1e-6)
    expect(box).to_have_value("−7.3")  # sent exact, not snapped; shown to a tenth, as the knob shows it
    expect(knob(p, "overdrive Level")).to_have_attribute("aria-valuetext", "−7.3")
    writes = len(served.rig.writes())
    box.fill("loud")
    p.keyboard.press("Enter")
    expect(box).to_have_class(re.compile(r"\bbad\b"))
    expect(box).to_have_attribute("aria-invalid", "true")
    expect(box).to_have_attribute("title", "“loud” is not a value")
    expect(box).to_have_value("loud")
    time.sleep(0.3)
    assert len(served.rig.writes()) == writes, "nothing was sent"
    p.keyboard.press("Escape")
    expect(box).to_have_value("−7.3")
    expect(box).not_to_have_class(re.compile(r"\bbad\b"))
    expect(panel(p)).to_be_visible()  # the field's Escape, not the panel's
    # Clamped to the range; blur commits.
    box.fill("99")
    away(p)
    until(lambda: served.rig.info["overdrive"]["Level"]["value"] == 1)
    expect(box).to_have_value("4.0")
    page.close()


def test_a_focused_field_is_not_overwritten_by_a_poll(browser, served):
    page = knob_page(browser, served)
    p = page.page
    box = field(p, "overdrive Level")
    box.click()
    p.keyboard.type("-5")
    post(served, "/live/parameter", {"processor": "overdrive", "parameter": "Level", "value": 0.5})
    time.sleep(2.2)  # two polls
    expect(box).to_have_value("-5")
    p.keyboard.press("Escape")
    expect(box).to_have_value("−8.0")
    page.close()


def test_the_amp_fader_takes_a_typed_value_and_the_wheel(browser):
    """The amp's level: typed in its panel, and the wheel on its dial."""
    with Served(amp=True) as served:
        page = desk_page(browser, served, unlocked=True, unlock_ms=LONG_ARM_MS)
        p = page.page
        amp = p.locator(".desk-amp-unit")
        expect(amp.locator(".desk-dial-value")).to_have_text(["0.0", "−3.0"])
        amp.locator(".desk-amp-more").click()
        box = panel(p).get_by_role("textbox", name="amp Output Lvl value")
        expect(box).to_have_value("−3.0 dB")
        box.click()
        p.keyboard.type("-6.5")
        p.keyboard.press("Enter")
        until(lambda: abs(served.amp.carla.values().get("Output Lvl", 0) - -6.5) < 1e-6)
        # The panel lies over the rack: closed, the amp's dial is under the pointer.
        p.locator(".desk-panel-close").click()
        expect(panel(p)).to_be_hidden()
        fader = amp.get_by_role("slider", name="amp Output Lvl")
        rest_on(p, fader.bounding_box())
        p.mouse.wheel(0, -100)
        # Off the 0.2 dB grid, the first notch lands on it.
        until(lambda: served.amp.carla.values().get("Output Lvl", 0) == -6.4)
        expect(fader).to_have_attribute("aria-valuetext", re.compile(r"^−6\.4"))
        page.close()


def test_the_inputs_say_why_with_no_rig_and_new_rig_is_there(browser):
    """No rig up: no strip, so no channel's input to change, and New rig in
    the Rigs tab; the master off, its title saying why. The old INPUTS
    heading's "No rig is running" has no place on the desk's mix
    (REPLACED-TESTS.md: ported (part))."""
    with Served(lifecycle=UiLifecycle(up=None)) as served:
        page = Page(browser, served.url + "/#desk", width=1280, height=800)
        p = page.page
        p.add_init_script(f"window.SUSHI_TEST_UNLOCK_MS = {LONG_ARM_MS};")
        p.evaluate("() => localStorage.setItem('sushi-rig.visualiser', JSON.stringify({ on: false }))")
        p.evaluate("() => localStorage.setItem('sushi-rig.locked', 'off')")
        p.reload()
        expect(p.locator(".desk-rig-word")).to_have_text(re.compile(r"^Off"))
        expect(p.locator(".desk-strip:not(.desk-strip-blank)")).to_have_count(0)
        expect(p.locator(".desk-strip-more.desk-key")).to_have_count(0)  # blank sockets, no More
        p.locator('[data-opener="rig"]').click()
        expect(panel(p).locator('[data-key="r:newrig"]')).to_be_visible()
        master = p.locator(".desk-master")
        expect(master.locator(".volume-desk")).to_have_attribute("title", "No rig is up.")
        expect(master.get_by_role("slider")).to_be_disabled()
        expect(master.get_by_role("textbox")).to_have_value("—")
        page.close()


def test_the_inputs_say_why_for_a_v1_run_and_new_rig_is_there(browser):
    """A v1 run has no rig file: a channel's panel says why where its input
    is changed, and New rig is in the Rigs tab."""
    lifecycle = UiLifecycle(up="guitar_vocal")
    describe = describe_up(lifecycle.started, "guitar_vocal")

    def v1():
        return {**describe(), "rig": None}

    with Served(lifecycle=lifecycle, describe=v1) as served:
        page = desk_page(browser, served, unlocked=True, unlock_ms=LONG_ARM_MS)
        p = page.page
        p.locator('.desk-strip[data-channel="board"] .desk-strip-more').click()
        expect(p.locator(".desk-panel-name")).to_have_text("board")
        expect(panel(p).locator(".desk-chan-now")).to_have_attribute(
            "title", "guitar_vocal was started from a v1 config by an older sushi-rig, which has no rig file to edit: "
            "start it from the picker, or make a rig with New rig…")
        p.locator('[data-opener="rig"]').click()
        expect(panel(p).locator('[data-key="r:newrig"]')).to_be_visible()
        page.close()


def test_a_field_left_untouched_never_sends_its_stale_text(browser, served):
    """Focused, the field is not written by a poll; left without typing, it
    shows the value as it is now and sends nothing (it sent its old text,
    undoing the change made meanwhile)."""
    page = knob_page(browser, served)
    p = page.page
    box = field(p, "overdrive Level")
    box.click()
    post(served, "/live/parameter", {"processor": "overdrive", "parameter": "Level", "value": 0.5})  # -8.0, from elsewhere
    time.sleep(1.2)
    expect(box).to_have_value("−3.0")  # not overwritten while it has the focus
    writes = len(served.rig.writes())
    away(p)
    expect(box).to_have_value("−8.0")
    time.sleep(0.4)
    assert len(served.rig.writes()) == writes and served.rig.info["overdrive"]["Level"]["value"] == 0.5
    # Enter with nothing typed is the same: the value now, nothing sent.
    box.click()
    post(served, "/live/parameter", {"processor": "overdrive", "parameter": "Level", "value": 0.25})  # -14.0
    time.sleep(1.2)
    p.keyboard.press("Enter")
    expect(box).to_have_value("−14.0")
    time.sleep(0.4)
    assert served.rig.info["overdrive"]["Level"]["value"] == 0.25
    # The wheel on the dial while the field has the focus: the scroll stands.
    box.click()
    rest_on(p, knob(p, "overdrive Level").locator("svg").bounding_box())
    p.mouse.wheel(0, -100)
    expect(box).to_have_value("−13.8")
    away(p)
    time.sleep(0.4)
    assert served.rig.info["overdrive"]["Level"]["value"] == pytest.approx((-13.8 + 20) / 24)
    page.close()


def test_a_scroll_down_the_rack_passes_over_knobs_and_a_rested_one_turns(browser):
    """The panel's body scrolls inside it (test_ui_desk_panel.py); a wheel
    that scrolls it over a knob passes over, and one rested on turns it."""
    with Served() as served:
        page = knob_page(browser, served)
        p = page.page
        scroller = panel(p).locator(".desk-panel-scroll")
        # More than the panel holds (as test_ui_desk_panel.py makes it): its
        # body scrolls, as the old rack's page did.
        p.evaluate("""() => { const tall = document.createElement('div'); tall.className = 'test-tall';
            tall.style.height = '2000px'; document.querySelector('.desk-panel-body').append(tall); }""")
        p.evaluate("""() => { window.prevented = []; window.addEventListener('wheel',
          (e) => window.prevented.push(e.defaultPrevented), {passive: true}); }""")
        assert scroller.evaluate("(e) => e.scrollHeight > e.clientHeight"), "the body scrolls at this height"
        dial = knob(p, "overdrive Drive").locator("svg").bounding_box()
        # Start scrolling just above the knob, so it passes under the pointer.
        p.mouse.move(dial["x"] + dial["width"] / 2, dial["y"] - 30)
        time.sleep(0.4)
        before = scroller.evaluate("(e) => e.scrollTop")
        for _ in range(4):
            p.mouse.wheel(0, 40)
            time.sleep(0.05)
        time.sleep(0.3)
        assert scroller.evaluate("(e) => e.scrollTop") > before, "the panel scrolled"
        assert p.evaluate("() => window.prevented") == [False] * 4, "no wheel was taken from the page"
        assert served.rig.writes() == [], "and nothing on the rig was turned"
        # Deliberate: the pointer rests on a dial in view, then scrolls it.
        knob(p, "overdrive Drive").scroll_into_view_if_needed()
        rest_on(p, knob(p, "overdrive Drive").locator("svg").bounding_box())
        p.mouse.wheel(0, -100)
        expect(knob(p, "overdrive Drive")).to_have_attribute("aria-valuetext", "0.63")
        assert p.evaluate("() => window.prevented.at(-1)") is True
        page.close()


def test_a_wheel_over_a_knobs_label_or_text_is_the_pages(browser, served):
    page = knob_page(browser, served)
    p = page.page
    p.evaluate("""() => { window.prevented = []; window.addEventListener('wheel',
      (e) => window.prevented.push(e.defaultPrevented), {passive: true}); }""")
    for part in (".desk-dial-name", ".value-field"):
        rest_on(p, panel(p).locator(f'.desk-dial-pair[data-control$="Drive"] {part}').bounding_box())
        p.mouse.wheel(0, -100)
    time.sleep(0.3)
    assert p.evaluate("() => window.prevented") == [False, False]
    assert served.rig.writes() == []
    page.close()


def test_a_blended_faders_wheel_is_the_pages(browser):
    """The old rack's rule, the wheel over a fader a blend drives is the
    page's, holds on the desk for a wheel not meant for it (the pointer just
    arrived on it). Since #315 a wheel meant for it, the pointer rested on
    it, is taken to say "Pedal sets it", and nothing is sent
    (test_ui_desk_messages.py's rule; REPLACED-TESTS.md: ported (part)).
    The recorder is made ready, as there, so the stand-in's old run is not
    what the line says."""
    with Served(save=True) as served:
        path = served.save.root / "config" / "rigs" / "electric_board.yaml"
        path.write_text(path.read_text() + "midi:\n  controller: pedalboard\n  controls:\n"
                        "  - control: expression\n    blend: [board, vocal]\n")
        page = desk_page(browser, served, unlocked=True, unlock_ms=LONG_ARM_MS)
        p = page.page
        recorder_ready(p)
        fader = p.locator('.desk-strip[data-channel="board"] .desk-fader')
        expect(fader).to_have_attribute("title", re.compile("Driven by expression"))
        p.evaluate("""() => { window.prevented = []; window.addEventListener('wheel',
          (e) => window.prevented.push(e.defaultPrevented), {passive: true}); }""")
        gain = lambda: served.rig.info["board_send"]["gain"]["value"]  # noqa: E731
        before = gain()
        box = fader.locator(".desk-fader-cap").bounding_box()  # not a cuff (#222)
        p.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        p.mouse.wheel(0, -100)  # at once: not meant
        time.sleep(0.3)
        assert p.evaluate("() => window.prevented") == [False], "not meant: the page's"
        assert line(p).inner_text() != "Pedal sets it"
        rest_on(p, box)
        p.mouse.wheel(0, -100)
        expect(line(p)).to_have_text("Pedal sets it")
        assert p.evaluate("() => window.prevented") == [False, True], "meant: taken, to say so"
        time.sleep(0.3)
        assert gain() == before, "nothing sent"
        p.unroute_all(behavior="wait")
        page.close()
