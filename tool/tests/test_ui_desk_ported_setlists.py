"""Old tests of the setlists (#224), from test_ui_setlists.py, ported to the
desk at the switch (the UI plan of 2 Dec 2026, its pull request 14): the
library's Setlists tab, its songs each with Go, Up, Down and Remove, a rig
added by its Add at the place chosen, Leave, Delete and a new setlist by
name; what each says on the message line, whole in Messages.

Each keeps the old test's name and asserts what it asserted.
REPLACED-TESTS.md listed each beside the one it came from, with
what did not come across.

Chromium against a real agent over the stand-in rig (`ui_fake`), with
friday's three songs as test_ui_setlists.py has them.
"""

from __future__ import annotations

import re

import pytest
import yaml

pytest.importorskip("aiohttp")

from test_ui import browser, expect, post  # noqa: E402,F401
from test_ui_desk import until  # noqa: E402
from test_ui_desk_library import key, lib_page, open_tab, panel, tab  # noqa: E402
from test_ui_desk_phone import phone_page  # noqa: E402
from test_ui_setlists import FRIDAY, OTHER_RIGS, Hold  # noqa: E402
from test_ui_desk_left import posts, settled  # noqa: E402
from ui_fake import RIG_FILE, Served  # noqa: E402

ORIGINAL = ["electric_board", "clean", "electric-delay"]
READING = "Reading the setlist again: it may have changed since it was shown."


@pytest.fixture
def served():
    with Served(save=True) as s:
        rigs = s.save.root / "config" / "rigs"
        for name in OTHER_RIGS:
            (rigs / f"{name}.yaml").write_text(RIG_FILE)
        lists = s.save.root / "config" / "setlists"
        lists.mkdir(parents=True)
        (lists / "friday.yaml").write_text(FRIDAY)
        yield s


def songs_of(served, name="friday"):
    path = served.save.root / "config" / "setlists" / f"{name}.yaml"
    return [s["rig"] for s in yaml.safe_load(path.read_text())["songs"]] if path.exists() else None


def open_page(browser, served, edit=True):
    """The desk in Edit, its Setlists tab open."""
    page = lib_page(browser, served, edit=edit)
    open_tab(page.page, "rig", "rigs")
    tab(page.page, "setlists").click()
    expect(tab(page.page, "setlists")).to_have_attribute("aria-selected", "true")
    return page


def rows(p):
    return p.locator("#desk-panel .desk-lib-song")


def names(p):
    return rows(p).locator(".desk-lib-name")


def line(p):
    return p.locator(".desk-msg-text")


def msg(p):
    return p.locator(".desk-msg")


def undo(p):
    return p.locator(".desk-undo")


def pick(p):
    return p.locator('#desk-panel select[name="desk-setlist"]')


def newest(p):
    """The newest row in Messages: the line's words, then the whole."""
    msg(p).click()
    expect(panel(p)).to_have_attribute("aria-label", "Messages")
    return p.locator("#desk-panel .desk-msg-row").first


CURRENT = re.compile(r"\bcurrent\b")


def test_songs_reorder_by_grip_and_by_arrows_and_go_by_cross_each_one_undo(browser, served):
    """The grip is not on the desk (SETLISTDRAG): song 3 goes to the top by
    Up twice, where the old test dragged it there."""
    page = open_page(browser, served)
    p = page.page
    expect(names(p)).to_have_count(3)
    key(p, "s:up:2").click()
    until(lambda: songs_of(served) == ["electric_board", "electric-delay", "clean"])
    key(p, "s:up:1").click()
    until(lambda: songs_of(served) == ["electric-delay", "electric_board", "clean"])
    expect(names(p)).to_have_text(["electric-delay", "Opener", "clean"])
    expect(line(p)).to_have_text(re.compile(r"^Moved"))
    # Down twice on the same song: the focus follows it.
    key(p, "s:down:0").click()
    until(lambda: songs_of(served) == ["electric_board", "electric-delay", "clean"])
    expect(key(p, "s:down:1")).to_be_focused()
    expect(line(p)).to_have_text("Moved down")
    expect(msg(p)).to_have_attribute("title", re.compile(r"^Moved down\nsong 2"))
    key(p, "s:up:2").click()
    until(lambda: songs_of(served) == ["electric_board", "clean", "electric-delay"])
    expect(key(p, "s:up:0")).to_have_attribute("aria-disabled", "true")
    # Remove: song 2 out.
    expect(key(p, "s:rm:1")).to_have_attribute("aria-label", "Remove song 2, clean, from friday")
    key(p, "s:rm:1").click()
    until(lambda: songs_of(served) == ["electric_board", "electric-delay"])
    expect(line(p)).to_have_text("Removed")
    # Each was one step: Undo puts back the remove and each move.
    for want in (["electric_board", "clean", "electric-delay"], ["electric_board", "electric-delay", "clean"],
                 ["electric-delay", "electric_board", "clean"]):
        expect(undo(p)).to_have_attribute("title", "Undo songs of friday")
        undo(p).click()
        until(lambda: songs_of(served) == want)
    tab(p, "setlists").click()
    expect(names(p)).to_have_text(["electric-delay", "Opener", "clean"])
    page.close()


def test_on_a_phone_a_rig_goes_in_by_add_at_the_place_chosen(browser, served):
    page = phone_page(browser, served, (390, 844), edit=True)
    p = page.page
    p.locator('[data-opener="song"]').click()
    expect(tab(p, "setlists")).to_have_attribute("aria-selected", "true")
    place = p.locator('#desk-panel select[name="desk-song-place"]')
    expect(place.locator("option")).to_have_text(["At the start", "After 1 · Opener", "After 2 · clean", "At the end"])
    expect(place).to_have_value("end")
    place.select_option(label="After 1 · Opener")
    rig = p.locator('#desk-panel select[name="desk-song-rig"]')
    rig.select_option("fuzz-lead")
    key(p, "s:add").click()
    until(lambda: songs_of(served) == ["electric_board", "fuzz-lead", "clean", "electric-delay"])
    # The next Add follows the song just added.
    expect(place).to_have_value("2")
    expect(place.locator("option:checked")).to_have_text("After 2 · fuzz-lead")
    expect(rig.locator('option[value="fuzz-lead"]')).to_have_text("fuzz-lead · song 2")
    expect(line(p)).to_have_text("Added")
    expect(msg(p)).to_have_attribute("title", re.compile(r"^Added\nsong 2"))
    # A song may repeat a rig.
    rig.select_option("clean")
    key(p, "s:add").click()
    until(lambda: songs_of(served) == ["electric_board", "fuzz-lead", "clean", "clean", "electric-delay"])
    expect(rig.locator('option[value="clean"]')).to_have_text("clean · songs 3, 4")
    expect(names(p)).to_have_text(["Opener", "fuzz-lead", "clean", "clean", "electric-delay"])
    page.close()


def test_play_from_the_song_chosen_then_leave_keeps_the_rig_and_neither_is_an_undo_step(browser, served):
    page = open_page(browser, served)
    p = page.page
    expect(names(p)).to_have_count(3)
    before = undo(p).get_attribute("title")
    go = key(p, "s:go:1")
    expect(go).to_have_attribute("title", re.compile(r"^Play friday from song 2, clean, on clean: switches rig"))
    go.click()
    until(lambda: served.save.state.get("setlist") == {"name": "friday", "song": 1})
    until(lambda: served.save.state["config_name"] == "clean")
    expect(rows(p).nth(1)).to_have_class(CURRENT)
    expect(rows(p).nth(1).locator(".desk-lib-tag")).to_have_text("Now")
    expect(line(p)).to_have_text("Playing")
    expect(msg(p)).to_have_attribute("title", re.compile(r"^Playing\nsong 2"))
    # Go to another song while it plays.
    key(p, "s:go:0").click()
    until(lambda: served.save.state.get("setlist") == {"name": "friday", "song": 0})
    until(lambda: served.save.state["config_name"] == "electric_board")
    expect(rows(p).nth(0)).to_have_class(CURRENT)
    # Leave: the rig that is up stays, and the setlist is no longer followed.
    leave = key(p, "s:leave")
    expect(leave).to_have_attribute("title", re.compile("the rig up stays up, and C steps through every rig again"))
    leave.click()
    until(lambda: "setlist" not in served.save.state)
    assert served.save.state["config_name"] == "electric_board"
    expect(line(p)).to_have_text("Left")
    expect(key(p, "s:go:1")).to_have_attribute("title", re.compile(r"^Play friday from song 2"))
    expect(rows(p).locator(".desk-lib-tag", has_text="Now")).to_have_count(0)
    expect(undo(p)).to_have_attribute("title", before)
    page.close()


def test_the_playing_setlist_edited_unlocked_keeps_its_song_current(browser, served):
    served.save.keep_setlist(("friday", 1))
    page = open_page(browser, served)
    p = page.page
    expect(rows(p).nth(1)).to_have_class(CURRENT)
    key(p, "s:up:1").click()
    until(lambda: songs_of(served) == ["clean", "electric_board", "electric-delay"])
    until(lambda: served.save.state.get("setlist") == {"name": "friday", "song": 0})
    expect(rows(p).nth(0)).to_have_class(CURRENT)
    # Undone: the list and the current song are put back, with no switch.
    undo(p).click()
    until(lambda: songs_of(served) == ["electric_board", "clean", "electric-delay"])
    until(lambda: served.save.state.get("setlist") == {"name": "friday", "song": 1})
    expect(rows(p).nth(1)).to_have_class(CURRENT)
    # The playing setlist is not deleted: Leave it first.
    expect(key(p, "s:delete")).to_have_attribute("aria-disabled", "true")
    page.close()


def test_a_deleted_rig_is_missing_from_the_setlist_and_its_delete_names_the_setlists(browser, served):
    page = lib_page(browser, served, edit=True)
    p = page.page
    open_tab(p, "rig", "rigs")
    key(p, "r:del:clean").click()
    until(lambda: not (served.save.root / "config" / "rigs" / "clean.yaml").exists())
    expect(line(p)).to_have_text("Deleted clean")
    note = newest(p).page.locator("#desk-panel .desk-msg-row", has_text="In friday")
    expect(note).to_have_count(1)
    expect(note.locator("strong")).to_have_text("Deleted clean")
    expect(note).to_contain_text("friday keeps its song on clean, shown as missing")
    open_tab(p, "rig", "rigs")
    tab(p, "setlists").click()
    expect(rows(p).nth(1)).to_have_class(re.compile(r"\bmissing\b"))
    expect(rows(p).nth(1).locator(".desk-lib-tag")).to_have_text("Missing")
    # The pick names the setlist; what it is missing is in the option's title.
    expect(pick(p).locator("option")).to_have_text(["friday"])
    expect(pick(p).locator("option")).to_have_attribute("title", re.compile(r" 1 missing\.$"))
    # Not Play from a missing song.
    expect(key(p, "s:go:1")).to_have_attribute("aria-disabled", "true")
    # Why is said on the row's tag; Go's own title does not say it
    # (REPLACED-TESTS.md: ported (part)).
    expect(rows(p).nth(1).locator(".desk-lib-tag")).to_have_attribute("title", re.compile(r"^clean is not in config/rigs/ .*Play cannot start on it"))
    # The rig back by Undo: the song is there again.
    undo(p).click()
    expect(rows(p).nth(1)).not_to_have_class(re.compile(r"\bmissing\b"))
    page.close()


def test_an_edit_right_after_an_undo_waits_for_the_list_undone_to_be_read(browser, served):
    """Until #410's review an edit made here, on the list the Undo took
    back, was sent and refused "Changed elsewhere". Now, as the Undo
    answers, the setlist is read again (as when the tab opens) and its keys
    say "Reading…" until it lands: a press sends nothing. Read, the list is
    the one put back, and one Remove goes through."""
    page = open_page(browser, served)
    p = page.page
    expect(names(p)).to_have_count(3)
    key(p, "s:up:2").click()
    until(lambda: songs_of(served) == ["electric_board", "electric-delay", "clean"])
    expect(names(p)).to_have_text(["Opener", "electric-delay", "clean"])
    held = Hold(p, "**/setlists/friday")
    undo(p).click()
    until(lambda: songs_of(served) == ORIGINAL)
    expect(line(p)).to_have_text("Undone: songs of friday")
    # Not read again yet: the page still shows the move the Undo took back,
    # and its keys wait for the read rather than edit that list.
    expect(names(p)).to_have_text(["Opener", "electric-delay", "clean"])
    remove = key(p, "s:rm:0")
    expect(remove).to_have_attribute("aria-disabled", "true")
    expect(remove).to_have_attribute("title", re.compile(re.escape(READING)))
    sent = posts(p, "/setlists")
    remove.click(force=True)
    expect(line(p)).to_have_text("Reading…")
    settled(p)
    assert sent == [], sent
    assert songs_of(served) == ORIGINAL
    held.release()
    expect(names(p)).to_have_text(["Opener", "clean", "electric-delay"])
    expect(remove).not_to_have_attribute("aria-disabled", "true")
    p.wait_for_timeout(500)
    assert songs_of(served) == ORIGINAL, "not sent by itself once read"
    expect(remove).to_have_attribute("aria-label", "Remove song 1, Opener, from friday")
    remove.click()
    until(lambda: songs_of(served) == ["clean", "electric-delay"])
    settled(p)
    assert [x[0] for x in sent] == ["setlists/friday/songs"], sent
    expect(line(p)).not_to_have_text(re.compile("Changed elsewhere"))
    page.close()


def test_an_edit_made_before_c_moved_on_is_refused_and_the_song_stays_where_c_put_it(browser, served):
    served.save.keep_setlist(("friday", 0))
    page = open_page(browser, served)
    p = page.page
    expect(rows(p).nth(0)).to_have_class(CURRENT)
    held = Hold(p, "**/setlists/friday")
    # C, between two of the page's reads: song 3 is playing now.
    served.save.keep_setlist(("friday", 2))
    expect(rows(p).nth(0)).to_have_class(CURRENT)
    key(p, "s:up:1").click()
    expect(line(p)).to_have_text("Changed elsewhere")
    expect(msg(p)).to_have_attribute("title", re.compile("song 3 is playing, not song 1"))
    assert served.save.state["setlist"] == {"name": "friday", "song": 2}
    assert songs_of(served) == ORIGINAL
    held.release()
    expect(rows(p).nth(2)).to_have_class(CURRENT)
    # Read again, the same edit goes through, and song 3 stays current.
    key(p, "s:up:1").click()
    until(lambda: songs_of(served) == ["clean", "electric_board", "electric-delay"])
    assert served.save.state["setlist"] == {"name": "friday", "song": 2}
    page.close()


def test_the_playing_song_removed_from_a_run_of_one_rig_makes_the_next_song_current(browser, served):
    (served.save.root / "config" / "setlists" / "encore.yaml").write_text(
        "kind: setlist\nschema_version: 1\nsongs:\n- rig: electric_board\n- rig: clean\n- rig: electric_board\n")
    served.save.keep_setlist(("encore", 0))
    page = open_page(browser, served)
    p = page.page
    expect(pick(p)).to_have_value("encore")
    expect(rows(p).nth(0)).to_have_class(CURRENT)
    expect(key(p, "s:rm:0")).to_have_attribute("aria-label", "Remove song 1, electric_board, from encore")
    key(p, "s:rm:0").click()
    until(lambda: songs_of(served, "encore") == ["clean", "electric_board"])
    until(lambda: served.save.state.get("setlist") == {"name": "encore", "song": 0})
    expect(rows(p).nth(0)).to_have_class(CURRENT)
    expect(rows(p).nth(1)).not_to_have_class(CURRENT)
    page.close()


def test_a_read_from_before_a_delete_does_not_open_the_setlist_deleted(browser, served):
    lists = served.save.root / "config" / "setlists"
    (lists / "aaa.yaml").write_text(FRIDAY)
    page = open_page(browser, served)
    p = page.page
    expect(pick(p)).to_have_value("aaa")
    expect(names(p)).to_have_count(3)
    asked = []
    p.on("request", lambda r: asked.append(r.url) if r.url.endswith("/setlists/aaa") else None)
    held = Hold(p, "**/setlists", answered=True)
    for _ in range(100):  # the next poll's read of the list, in flight
        if held.held:
            break
        held.pump(100)
    assert held.held
    key(p, "s:delete").click()
    until(lambda: not (lists / "aaa.yaml").exists())
    expect(line(p)).to_have_text(re.compile(r"^Deleted"))
    asked.clear()
    held.release(count=1)  # the read from before the delete answers now
    p.wait_for_timeout(800)
    assert asked == [], "the list read before the delete is dropped, and aaa not opened again"
    expect(p.locator("#desk-panel .desk-lib-says", has_text="Unreadable")).to_have_count(0)
    held.release()
    expect(pick(p)).to_have_value("friday")
    expect(pick(p).locator("option")).to_have_count(1)
    page.close()


def test_escape_in_the_new_setlist_name_closes_the_form_not_the_docked_library(browser, served):
    """The desk's new setlist is a name field and its key, always in the
    tab, with no form to close: Escape in the field closes the panel, and
    the focus goes back to what opened it. The old first Escape, the form's
    alone, has no counterpart (REPLACED-TESTS.md: ported (part))."""
    page = lib_page(browser, served, edit=True)
    p = page.page
    p.locator('[data-opener="song"]').click()
    expect(tab(p, "setlists")).to_have_attribute("aria-selected", "true")
    name = p.locator('#desk-panel input[name="desk-setlist-name"]')
    name.click()
    expect(name).to_be_focused()
    p.keyboard.press("Escape")
    expect(panel(p)).to_be_hidden()
    expect(p.locator('[data-opener="song"]').first).to_be_focused()
    page.close()


def test_the_added_tag_leaves_a_song_the_list_changed_under(browser, served):
    """The desk tags no song as added (REPLACED-TESTS.md: ported (part)):
    the song added is shown in its place, and another page's change to it
    is shown there, with no tag."""
    page = open_page(browser, served)
    p = page.page
    p.locator('#desk-panel select[name="desk-song-rig"]').select_option("fuzz-lead")
    key(p, "s:add").click()
    until(lambda: songs_of(served) == ORIGINAL + ["fuzz-lead"])
    expect(names(p)).to_have_text(["Opener", "clean", "electric-delay", "fuzz-lead"])
    # Another page puts clean where fuzz-lead was.
    post(served, "/setlists/friday/songs", {"songs": [{"rig": r} for r in ORIGINAL + ["clean"]]})
    expect(names(p).nth(3)).to_have_text("clean")
    expect(rows(p).locator(".desk-lib-tag", has_text=re.compile("added", re.I))).to_have_count(0)
    page.close()
