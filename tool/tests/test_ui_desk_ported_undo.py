"""Old tests of the one Undo (#209), from test_ui_undo.py, ported to the
desk at the switch (the UI plan of 2 Dec 2026, its pull request 14).

Each keeps its old name and makes its change through the desk where the
desk has the control, then takes it back with the desk's Undo and reads
what was put back where it lives (Sushi's value, the rig file's bytes,
config/rigs/), not the page's words alone. tool/tests/REPLACED-TESTS.md
lists each one beside the test it came from.

Chromium against a real agent over the stand-in rig (`ui_fake`). NOT shown:
any of it against a live Sushi.
"""

from __future__ import annotations

import re

import pytest

pytest.importorskip("aiohttp")

from test_ui import Page, browser, expect  # noqa: E402,F401
from test_ui_desk import LONG_ARM_MS, desk_page, until  # noqa: E402
from test_ui_desk_library import key as lib_key  # noqa: E402
from test_ui_desk_library import open_tab  # noqa: E402
from test_ui_desk_mix import line  # noqa: E402
from test_ui_desk_ported import channel_pedal, closed_panel, does, gear, pedals_list, unit_pedal  # noqa: E402
from test_ui_desk_rig import save_key  # noqa: E402
from ui_fake import RIG_FILE, Served  # noqa: E402

from sushi_rig import agent_client  # noqa: E402


@pytest.fixture
def served():
    """As test_ui_undo.py's: a second rig, clean, beside electric_board."""
    with Served(save=True, pedals=True) as s:
        (s.save.root / "config" / "rigs" / "clean.yaml").write_text(RIG_FILE)
        yield s


def rig_file(served, name="electric_board"):
    return served.save.root / "config" / "rigs" / f"{name}.yaml"


def edit_desk(browser, served):
    """The desk over `served` in Edit, an armed key held long."""
    page = desk_page(browser, served, unlocked=True, unlock_ms=LONG_ARM_MS)
    page.page.add_init_script(f"window.SUSHI_TEST_ARM_MS = {LONG_ARM_MS};")
    page.page.reload()
    expect(page.page.locator(".desk-rig-word")).to_have_text(re.compile(r"^Up "))
    return page


def undo_key(p):
    return p.locator(".desk-undo")


def press_undo(p, label):
    """As the old press_undo: the key names the step, and once pressed the
    line says it was undone."""
    expect(undo_key(p)).to_have_attribute("title", f"Undo {label}")
    undo_key(p).click()
    expect(line(p)).to_have_text(f"Undone: {label}")


def delete_clean(p, served):
    open_tab(p, "rig", "rigs")
    lib_key(p, "r:del:clean").click()
    until(lambda: not rig_file(served, "clean").exists())


def test_the_button_undoes_a_save_over_the_file(browser, served):
    page = edit_desk(browser, served)
    p = page.page
    path = rig_file(served)
    original = path.read_bytes()
    status, body = agent_client.ask(served.url, "POST", "/live/parameter",
                                    {"processor": "delay", "parameter": "Feedback", "value": 0.9})
    assert status == 200, body
    until(lambda: abs(served.rig.info["delay"]["Feedback"]["value"] - 0.9) < 1e-6)
    expect(save_key(p)).to_have_class(re.compile(r"\blit\b"))
    save_key(p).click()
    until(lambda: path.read_bytes() != original)
    press_undo(p, "save electric_board")
    until(lambda: path.read_bytes() == original)
    # The knob is next: the save is taken back, the knob is not.
    expect(undo_key(p)).to_have_attribute("title", "Undo delay Feedback")
    page.close()


def test_the_history_survives_a_reload(browser, served):
    page = edit_desk(browser, served)
    p = page.page
    delete_clean(p, served)
    p.reload()
    expect(p.locator(".desk-rig-word")).to_have_text(re.compile(r"^Up "))
    press_undo(p, "delete clean")
    until(rig_file(served, "clean").exists)
    page.close()


def test_what_cannot_be_undone_says_so_in_the_title_and_the_next_press_goes_on(browser, served):
    page = edit_desk(browser, served)
    p = page.page
    delete_clean(p, served)
    rig_file(served, "clean").write_text("# made since\n")  # a file of that name is there again
    expect(undo_key(p)).to_have_attribute("title", "Can't undo: a rig called clean is there again")
    undo_key(p).click()
    # Which step, on the page: a phone shows no title (#235's review). The
    # desk's line says it; its title says why.
    expect(line(p)).to_have_text("Can't undo: delete clean")
    expect(p.locator(".desk-msg")).to_have_attribute("title", re.compile("a rig called clean is there again"))
    expect(undo_key(p)).to_have_attribute("title", "Nothing to undo")
    assert rig_file(served, "clean").read_text() == "# made since\n"
    page.close()


def test_a_pedal_moved_off_what_it_did_asks_nothing_and_undo_puts_it_back(browser, served):
    import yaml

    def midi():
        return yaml.safe_load(rig_file(served).read_text()).get("midi")

    page = edit_desk(browser, served)
    p = page.page
    expect(gear(p, "overdrive")).to_be_visible()
    unit_pedal(p, "overdrive").get_by_label("overdrive on/off").select_option("a")
    until(lambda: (midi() or {}).get("controls") == [{"control": "a", "bypass": "board/overdrive"}])
    pedals_list(p)
    expect(does(p, "a")).to_have_text("board/overdrive on/off")
    closed_panel(p)
    channel_pedal(p, "vocal").get_by_label("vocal on/off").select_option("a")
    # Moved at once: no "Move A" or "Keep it" to answer.
    until(lambda: midi()["controls"] == [{"control": "a", "mute": "vocal"}])
    expect(p.locator(".confirm")).to_have_count(0)
    closed_panel(p)
    pedals_list(p)
    expect(does(p, "a")).to_have_text("vocal on/off")
    closed_panel(p)
    press_undo(p, "pedal a")
    until(lambda: midi()["controls"] == [{"control": "a", "bypass": "board/overdrive"}])
    pedals_list(p)
    expect(does(p, "a")).to_have_text("board/overdrive on/off")
    page.close()


def test_a_revert_point_that_would_restart_sushi_asks_restart_first(browser, served):
    """A revert is one press, unless it would restart Sushi, which cuts the
    sound: then its key asks "Restart?", and only its second press writes
    the file."""
    path = rig_file(served)
    page = edit_desk(browser, served)
    p = page.page
    status, body = agent_client.ask(served.url, "POST", "/rigs/electric_board/channels/add",
                                    {"name": "keys", "input": "keys-in", "width": "mono"})
    assert status == 200, body
    status, body = agent_client.ask(served.url, "POST", "/rig/restart", {})
    assert status == 200, body
    with_keys = path.read_bytes()
    open_tab(p, "rig", "rigs")
    lib_key(p, "r:open:revert").click()  # the saves, under the row (RIGBOX, #257)
    commit = p.locator("#desk-panel [data-point]", has_text="Commit").first.locator(".desk-lib-key")
    commit.click()
    expect(commit).to_have_text("Restart?")
    expect(commit).to_have_class(re.compile(r"\barmed\b"))
    assert path.read_bytes() == with_keys, "nothing written while it is asked"
    commit.click()
    until(lambda: path.read_bytes() != with_keys)
    expect(p.locator("#desk-panel [data-point]", has_text="Commit").first.locator(".desk-lib-key")).not_to_have_text("Restart?")
    page.close()
