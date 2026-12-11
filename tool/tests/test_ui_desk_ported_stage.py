"""Old tests of the stage screen (#182, #184) and of the rack's rig box
(#257), from test_ui_stage.py and test_ui_rig_box.py, ported to the desk at
the switch (the UI plan of 2 Dec 2026, its pull request 14): Play where the
stage's Lock was, the Rigs tab's rows where its Rig dropdown was, the
stacked desk where the phone's stage was, and the Rig plate's Stop and
Save where the rig box's were.

Each keeps the old test's name. tool/tests/REPLACED-TESTS.md lists each
beside the one it came from, with what did not come across.

Chromium against a real agent over the stand-in rig (`ui_fake`); not a
real phone, and not the rig.
"""

from __future__ import annotations

import re
import shutil
import time

import pytest

pytest.importorskip("aiohttp")

from test_ui import browser, expect, post  # noqa: E402,F401
from test_ui_desk import until  # noqa: E402
from test_ui_desk_library import key, lib_page, open_tab  # noqa: E402
from test_ui_desk_mix import mix_page, strip  # noqa: E402
from test_ui_desk_phone import phone_page  # noqa: E402
from ui_fake import Served  # noqa: E402


@pytest.fixture
def served():
    """As test_ui_stage.py's: the fake rig holding its values as Sushi
    does, 32-bit floats."""
    with Served() as served:
        served.rig.hold_as_float32()
        yield served


def gain_sets(served):
    return [c for c in served.rig.calls if c[0] == "set_parameter" and c[2] == "gain"]


def gains_settled(served, ceiling=5.0, quiet=0.5):
    """As test_ui_stage.py's `settled`: wait until the fake has had no new
    gain for `quiet` seconds (within `ceiling`), and say how many it had."""
    deadline = time.monotonic() + ceiling
    count, since = len(gain_sets(served)), time.monotonic()
    while time.monotonic() < deadline:
        time.sleep(0.05)
        now = len(gain_sets(served))
        if now != count:
            count, since = now, time.monotonic()
        elif time.monotonic() - since >= quiet:
            break
    return count


def line(p):
    return p.locator(".desk-msg-text")


def msg(p):
    return p.locator(".desk-msg")


def switch_from_the_rigs_row(p, name):
    open_tab(p, "rig", "rigs")
    go = key(p, f"r:go:{name}")
    go.click()
    expect(go).to_have_text("Switch?")
    go.click()


# --------------------------------------------------------------------------- #
# From test_ui_stage.py
# --------------------------------------------------------------------------- #

def test_the_lock_engaged_mid_drag_stops_the_fader_sending(browser, served):
    page = mix_page(browser, served)
    p = page.page
    cap = strip(p, "vocal").locator(".desk-fader-cap")
    box = cap.bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    p.mouse.move(x, y)
    p.mouse.down()
    p.mouse.move(x, y + 40, steps=4)
    until(lambda: len(gain_sets(served)) >= 1)
    play = p.locator(".desk-play")
    play.focus()
    p.keyboard.press("Enter")
    expect(play).to_have_class(re.compile(r"\blit\b"))
    count = gains_settled(served)
    p.mouse.move(x, y + 160, steps=8)
    p.mouse.up()
    time.sleep(0.6)
    assert len(gain_sets(served)) == count, "the drag sent nothing once in Play"
    page.close()


def test_a_switch_from_the_dropdown_refused_for_plugins_missing_says_which_and_the_fix(
        browser, served, tmp_path, monkeypatch):
    """#188: the agent refuses a switch to a rig whose plugins are not all
    in plugins/ (409 `plugins_missing`, `rig.plugins_refusal`'s words, one
    line as an HTTP reason must be). Switched from the Rigs tab's row, the
    line says it in the desk's few words, the whole refusal in its title
    and in Messages, and the rig stays where it was."""
    from rig_fixtures import declaring, fake_lv2_system
    from sushi_rig.rig import plugins_refusal

    detune = "http://guitarix.sourceforge.net/plugins/gx_detune_#_detune_"
    declaring(fake_lv2_system(tmp_path, monkeypatch), "gx_detune", detune)
    (tmp_path / "plugins").mkdir()
    refusal, _ = plugins_refusal({"tracks": [{"name": "board", "plugins": [{"name": "octave", "uri": detune}]}]},
                                 tmp_path, "electric-delay", amp=False, switch_from="electric_board")
    served.lifecycle.refuse_switch = (" ".join(refusal.split()), "plugins_missing")
    page = lib_page(browser, served, edit=True)
    p = page.page
    switch_from_the_rigs_row(p, "electric-delay")
    # The few words say what is wrong; the whole refusal is the title (#209).
    expect(line(p)).to_have_text("Plugins missing · add them", timeout=8000)
    expect(msg(p)).to_have_attribute("data-tone", "bad")
    expect(msg(p)).to_have_attribute("title", re.compile(r"^Plugins missing · add them\nNot switched: electric-delay\."))
    expect(msg(p)).to_have_attribute("title", re.compile(re.escape(f"{detune}: installed in ")))
    expect(msg(p)).to_have_attribute("title", re.compile(re.escape("Nothing was changed: electric_board plays on.")))
    expect(msg(p)).to_have_attribute("title", re.compile(re.escape("then switch to it again: sushi-rig plugins add")))
    expect(p.locator(".desk-rig-name")).to_have_text("electric_board")
    expect(key(p, "r:go:electric_board")).to_have_attribute("title", re.compile("is the rig up now"))
    # Read whole in Messages: the few words, then all of it.
    msg(p).click()
    row = p.locator("#desk-panel .desk-msg-row.standing", has_text="Plugins missing · add them")
    expect(row).to_have_count(1)
    expect(row.locator("strong")).to_have_text("Plugins missing · add them")
    expect(row.locator(".desk-msg-whole")).to_contain_text("Not switched: electric-delay.")
    expect(row.locator(".desk-msg-whole")).to_contain_text("Nothing was changed: electric_board plays on.")
    assert served.lifecycle.calls == [["switch", "electric-delay"]]
    page.close()


def test_while_a_switch_runs_the_dropdown_is_off_and_says_what_is_running(browser, served):
    served.lifecycle.delay = 1.5
    page = lib_page(browser, served, edit=True)
    p = page.page
    switch_from_the_rigs_row(p, "electric-delay")
    expect(line(p)).to_have_text("Switching to electric-delay…")
    expect(msg(p)).to_have_attribute("data-tone", "busy")
    for name in ("r:go:electric-delay", "r:go:accustomed"):
        expect(key(p, name)).to_have_attribute("aria-disabled", "true")
    expect(p.locator(".desk-power")).to_have_attribute("aria-disabled", "true")
    expect(line(p)).to_have_text("Switched to electric-delay", timeout=8000)
    expect(msg(p)).to_have_attribute("title", re.compile("^Switched to electric-delay\n.*live", re.S))
    expect(key(p, "r:go:accustomed")).not_to_have_attribute("aria-disabled", "true")
    expect(p.locator(".desk-power")).not_to_have_attribute("aria-disabled", "true")
    expect(msg(p)).not_to_have_attribute("data-tone", "busy")
    page.close()


FONTS = ("monospace", "serif", "'Courier New', monospace", "cursive")


@pytest.mark.parametrize("locked", [True, False])
def test_on_a_small_phone_the_header_is_no_taller_and_the_channels_are_on_the_first_screen(browser, served, locked):
    """320 by 568, an iPhone SE: before #182 the header was 240 px. On the
    stacked desk the old header is the band held at the top (the message
    line, Undo, Mute) and the Rig plate under it: each the same height in
    the page's fonts and in four others, wider and narrower, in Play and in
    Edit. The master is one row, and the rig's name is cut short with an
    ellipsis on one line, never broken. The channels are not on the first
    screen: the stacked desk puts the Song plate's Next there
    (REPLACED-TESTS.md: ported (part))."""
    page = phone_page(browser, served, (320, 568), edit=not locked)
    p = page.page
    if not locked:
        expect(p.locator(".desk-power")).to_have_text("Stop")
        expect(p.locator(".desk-power")).not_to_have_attribute("aria-disabled", "true")
    heights = "() => ['.desk-line', '.desk-rig'].map((s) => document.querySelector(s).getBoundingClientRect().height)"
    head = p.evaluate(heights)
    fonts = []
    for family in FONTS:
        style = p.add_style_tag(content=f".desk-screen, .desk-screen * {{ font-family: {family} !important; }}")
        fonts.append((family, p.evaluate(heights)))
        style.evaluate("(e) => e.remove()")
    assert all(h == head for _, h in fonts), (head, fonts)
    assert head[0] <= 64, head
    assert head[0] + head[1] <= 240, head
    # Nothing between the band and the Rig plate: the Rig plate first in the column.
    first = p.evaluate("() => [...document.querySelector('.desk-top').children].find((e) => getComputedStyle(e).display !== 'none').getAttribute('aria-label')")
    assert first == "Rig", first
    # The master is one row, a thumb high.
    master = p.locator('.desk-master input[type="range"]').bounding_box()["height"]
    assert master <= 48, master
    # The name is cut short with an ellipsis on one line, never broken.
    name = p.locator(".desk-rig-name")
    assert name.evaluate("(e) => getComputedStyle(e).whiteSpace") == "nowrap"
    assert name.evaluate("(e) => getComputedStyle(e).textOverflow") == "ellipsis"
    assert name.bounding_box()["height"] <= 48
    page.close()


# --------------------------------------------------------------------------- #
# From test_ui_rig_box.py
# --------------------------------------------------------------------------- #

MORE = ["acoustic_di", "ambient_pads", "bass_live", "clean_jazz", "crunch_rhythm", "dub_echo",
        "electric-delay", "lead_solo", "octave_fuzz", "shoegaze_wall", "vocal_only"]


@pytest.fixture
def twelve():
    """As test_ui_rig_box.py's: a rig up with a file to save, and twelve
    rigs in config/rigs/."""
    with Served(save=True) as served:
        rigs = served.save.root / "config" / "rigs"
        for name in MORE:
            shutil.copy(rigs / "electric_board.yaml", rigs / f"{name}.yaml")
        yield served


@pytest.mark.parametrize("size", [(1440, 900), (1280, 800)], ids=["1440x900", "1280x800"])
def test_on_a_laptop_the_five_are_in_view_without_scrolling_with_a_dozen_rigs(browser, twelve, size):
    """Stop and Save are the Rig plate's, in view whatever the panel shows;
    New rig, Save as… and Revert… are the Rigs tab's row above its list of
    rigs, in sight (RIGBOX, #257: test_ui_desk_gaps.py), but not in the top
    third (REPLACED-TESTS.md: ported (part))."""
    width, height = size
    page = lib_page(browser, twelve, edit=True)
    p = page.page
    p.set_viewport_size({"width": width, "height": height})
    post(twelve, "/live/bypass", {"processor": "octave", "bypassed": False})
    save = p.locator(".desk-save")
    expect(save).to_have_accessible_name("Save to electric_board, 1 unsaved change")
    open_tab(p, "rig", "rigs")
    expect(p.locator('#desk-panel [data-key^="r:go:"]')).to_have_count(12)
    stop = p.locator(".desk-power")
    expect(stop).to_have_accessible_name("Stop electric_board")
    # Neither the page nor the panel has been scrolled, and none needs to be.
    assert p.evaluate("() => scrollY") == 0
    assert p.locator("#desk-panel .desk-panel-scroll").evaluate("(c) => c.scrollTop") == 0
    for name, button in (("Stop", stop), ("Save", save)):
        b = button.bounding_box()
        assert b["y"] >= 0 and b["y"] + b["height"] <= height, (name, b)
        assert b["x"] >= 0 and b["x"] + b["width"] <= width, (name, b)
        assert b["height"] >= 30, (name, b)
        # Above the list of a dozen rigs, and in the top third.
        assert b["y"] < p.locator('#desk-panel [data-key^="r:go:"]').first.bounding_box()["y"]
        assert b["y"] + b["height"] < height / 3
    for name, k in (("New rig", "r:newrig"), ("Save as", "r:saveas")):
        expect(key(p, k)).to_have_text(name)
    expect(p.locator('#desk-panel [data-key^="r:rev:"]').first).to_have_text("Revert")
    page.close()
