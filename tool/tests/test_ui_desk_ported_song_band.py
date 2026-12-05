"""Old tests of the song band (#304), from test_ui_song_band.py, ported to
the desk at the switch (the UI plan of 2 Dec 2026, its pull request 14):
the Song plate where the band was, the Setlists tab, opened from it, where
the band's list was, the tab's Leave where the band's was, and the Mute
key in the phone's band where the stage's MUTED band was.

Not here: a song pressed from a list that has changed since it was shown.
The desk's Go sends no record of what its list showed, so the three old
tests of that stay in test_ui_song_band.py, failing (REPLACED-TESTS.md,
SONGGUARD).

Each keeps the old test's name. tool/tests/REPLACED-TESTS.md lists each
beside the one it came from, with what did not come across.

Chromium against a real agent over the stand-in rig (`ui_fake`), with
twelve songs in friday-crown as test_ui_song_band.py has them.
"""

from __future__ import annotations

import re

import pytest

pytest.importorskip("aiohttp")

from test_ui import browser, expect  # noqa: E402,F401
from test_ui_desk import until  # noqa: E402
from test_ui_desk_library import key, lib_page, tab  # noqa: E402
from test_ui_desk_phone import phone_page  # noqa: E402
from test_ui_song_band import checkout  # noqa: E402
from ui_fake import Served  # noqa: E402


@pytest.fixture
def served():
    with Served(save=True) as s:
        checkout(s)
        yield s


@pytest.fixture
def pedals_served():
    with Served(save=True, pedals=True) as s:
        checkout(s)
        yield s


def playing(s):
    return s.save.state.get("setlist")


def line(p):
    return p.locator(".desk-msg-text")


def song_well(p):
    return p.locator('[data-opener="song"]')


def the_list(p):
    """The Setlists tab, opened from the Song plate, on the setlist playing."""
    song_well(p).click()
    expect(tab(p, "setlists")).to_have_attribute("aria-selected", "true")


@pytest.mark.parametrize("where", ["row", "list"])
def test_leave_keeps_the_rig_and_takes_the_band_away(browser, served, where):
    """Leave is the Setlists tab's, reached from the Song plate (the band's
    row) or from the library's tabs (the band's list)."""
    served.save.keep_setlist(("friday-crown", 2))
    page = lib_page(browser, served, edit=True)
    p = page.page
    undo = p.locator(".desk-undo")
    expect(undo).to_have_attribute("title", re.compile("."))
    before = undo.get_attribute("title")
    if where == "row":
        the_list(p)
    else:
        p.locator('[data-opener="rig"]').click()
        tab(p, "setlists").click()
        expect(p.locator('#desk-panel select[name="desk-setlist"]')).to_have_value("friday-crown")
    leave = key(p, "s:leave")
    expect(leave).to_have_text("Leave")
    expect(leave).to_have_attribute("title", re.compile("the rig up stays up, and C steps through every rig again"))
    leave.click()
    until(lambda: playing(served) is None)
    assert served.save.state["config_name"] == "electric_board"
    expect(p.locator(".desk-song-count")).to_have_text("No setlist")
    expect(line(p)).to_have_text("Left")
    expect(p.locator(".desk-power")).to_have_text("Stop")
    expect(p.locator(".desk-power")).to_have_accessible_name("Stop electric_board")
    assert undo.get_attribute("title") == before
    page.close()


@pytest.mark.parametrize("width", [320, 390])
def test_muted_by_d_with_the_tuner_unmute_is_whole_on_a_phone(browser, pedals_served, width):
    """Found with this part, setlist or not: D's disc, MUTED, Tuning and
    Unmute were wider than a phone's MUTED band, and Unmute went past the
    screen's edge (the page scrolled sideways to 429 px). On the stacked
    desk Unmute is the Mute key in the band held at the top."""
    s = pedals_served
    s.rig.tuner = 110.0
    page = phone_page(browser, s, (width, 844))
    p = page.page
    s.pedals.press("d")
    until(lambda: s.rig.info["master"]["mute"]["value"] == 1.0)
    band = p.locator(".desk-line")
    unmute = band.locator(".desk-mute")
    expect(unmute).to_have_accessible_name("Unmute")
    expect(unmute).to_have_attribute("title", re.compile(r"^Muted by D: "))
    expect(p.locator(".desk-tuner-word")).to_have_text("In tune")
    u, b = unmute.bounding_box(), band.bounding_box()
    assert u["x"] + u["width"] <= b["x"] + b["width"], (u, b)
    assert u["x"] + u["width"] <= width, (u, width)
    assert u["width"] >= 44 and u["height"] >= 44, u
    assert p.evaluate("() => document.documentElement.scrollWidth <= innerWidth")
    page.close()
