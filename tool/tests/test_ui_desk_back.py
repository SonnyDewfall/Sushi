"""The Song plate's Back (the owner, 6 Dec 2026, layout (a)): Next's
height shared, Next on top and Back under it, a thumb high, the well and
the keys' column where they were.

Back goes back one song in the setlist playing, one press in Play or Edit
as Next and pedal C, by the agent's back route with no body (`POST
/rig/setlist/back`, unused by the page since the step 14 switch), which
stops at the first song rather than going round as the old stage's Back
did (test_ui_song_band.py's `test_back_goes_to_the_song_before_and_round_from_the_first`
and `test_back_and_leave_in_the_slim_row_keep_the_focus`, the two old
tests, removed: REPLACED-TESTS.md, BACK). Next's guards: held with no setlist, an unreadable one or the
agent busy; busy while its own change runs. At the first song, or with no
setlist, it is held in place, aria-disabled, why in its title, a press
saying it on the message line and sending nothing.

First rig.js's decision (`R.deskBack`), imported into a bare page; then
the plate in Chromium against a real agent over the stand-in rig, at
1280x800 and on a phone (390x844, stacked). The nothing-moves walks with
Back's states are test_ui_desk_left.py's and test_ui_desk_phone.py's
(`song_states`).

Not here: the real rig, a real FBV, a phone's own browser.
"""

from __future__ import annotations

import re
import threading
from contextlib import contextmanager

import pytest

pytest.importorskip("aiohttp")

from test_ui import blank, browser, expect, rigjs, served  # noqa: E402,F401
from test_ui_desk_left import box, left_page, playing, posts, press_held, setlist_served, settled  # noqa: E402
from test_ui_desk_phone import STACKED, phone_page  # noqa: E402
from test_ui_song_band import freeze_health  # noqa: E402
from test_ui_song_band import health as band_health  # noqa: E402

from test_ui_desk import until  # noqa: E402

from sushi_rig import agent_client  # noqa: E402

SIZES = [pytest.param((1280, 800), id="1280"), pytest.param((390, 844), id="390")]


# --------------------------------------------------------------------------- #
# rig.js: the decision
# --------------------------------------------------------------------------- #

def back(page, h, **opts):
    return rigjs(page, "return R.deskBack(arg.h, arg.opts);", {"h": h, "opts": opts})


def test_back_is_a_song_back_by_the_agents_route_with_no_body_live_in_play(blank):
    v = back(blank, band_health(2))
    assert (v["label"], v["held"], v["busy"]) == ("Back", None, False)
    assert v["title"] == ("Back a song.\nBack to song 2 of 12, electric-chorus: switches to electric-chorus"
                          " where it is not up. Not an Undo step.")
    # Play or Edit: the same, one press, as Next.
    assert back(blank, band_health(2), locked=True) == v
    got = rigjs(blank, """return {call: R.DESK_BACK_CALL, words: R.DESK_BACK_WORDS, rule: R.playRule('back'),
        held: R.playHeld(true, 'back'), song: R.deskSong(arg, {control: 'C'}).back, alone: R.deskBack(arg)};""",
                band_health(2))
    assert got["call"] == ["/rig/setlist/back", {}], "no round: it stops at the first song"
    assert (got["words"], got["rule"], got["held"]) == ("Back", "live", None)
    assert got["song"] == got["alone"], "the Song plate's back is deskBack's"
    # Over a missing song: said, as the stage's Back said it.
    skip = back(blank, band_health(7, title="ambient-swell", rig="ambient-swell", back=(5, "slapback")))
    assert skip["held"] is None and "Back to song 6 of 12, slapback, skipping 1 missing song" in skip["title"]
    # From past the end of a file shortened by hand, one back is the last
    # song, not round.
    past = back(blank, band_health(12, back=(11, "vocal-only")))
    assert past["held"] is None and past["title"].startswith("Back a song.\nBack to song 12 of 12, vocal-only:")


def test_back_is_off_at_the_first_song_and_held_where_next_is(blank):
    # The first song: the agent's band goes round, the desk's Back does not.
    first = back(blank, band_health(0, title="clean", rig="clean", back=(11, "vocal-only")))
    assert first["held"] == {"text": "First song", "title":
                             "clean is the first song of friday-crown: Back stops here, and does not go round."}
    assert first["title"] == "Back a song.\n" + first["held"]["title"]
    # The first whose rig is there: every song before it missing.
    after = back(blank, band_health(2, back=(11, "vocal-only")))
    assert after["held"] == {"text": "First song", "title": "electric_board is the first song of friday-crown"
                             " whose rig is there: Back stops here, and does not go round."}
    # Every song before it missing, and its own rig missing too: not "the
    # first whose rig is there", which it is not.
    gone = back(blank, band_health(2, missing=True, on_song=False, back=(11, "vocal-only")))
    assert gone["held"] == {"text": "First song", "title": "No song before electric_board in friday-crown"
                            " has its rig there: Back stops here, and does not go round."}
    assert "whose rig is there" not in gone["title"]
    # At song 1 its own rig missing changes nothing: it is the first song.
    lone = back(blank, band_health(0, title="clean", rig="clean", missing=True, on_song=False, back=(11, "vocal-only")))
    assert lone["held"]["title"] == "clean is the first song of friday-crown: Back stops here, and does not go round."
    # No other song at all.
    alone = back(blank, band_health(0, count=2, title="clean", rig="clean", nxt=None, back=None))
    assert alone["held"] == {"text": "No song before", "title": "No song to go back to: only song"}
    # No setlist, no rig, no agent: as Next.
    up = {"ok": True, "body": {"rig": {"running": True, "config_name": "electric_board"}}}
    down = {"ok": True, "body": {"rig": {"running": False}}}
    gone = {"ok": False, "status": 0, "reason": "Failed to fetch"}
    for h, why in ((up, "No setlist is playing"), (down, "No rig is up"), (gone, "The agent is not answering"),
                   (None, "The agent")):
        v = back(blank, h, locked=True)
        assert v["held"]["text"] == "No setlist" and v["held"]["title"].startswith(why), h
        assert v["title"].startswith("Back a song.\n" + why), h
    bad = back(blank, band_health(1, count=None, title=None, rig=None, nxt=None, back=None, problem="x cannot be read"))
    assert bad["held"]["text"] == "Unreadable"
    # Another page's switch, or pedal C's: held, waiting, as Next.
    h = band_health(2)
    h["body"]["agent"] = {"busy": "switch"}
    assert back(blank, h)["held"] == {"text": "Waiting", "title": "switch is running: Back waits for it."}
    # This page's own song change under way: busy, not held.
    busy = back(blank, band_health(2), pending=True)
    assert busy["held"] is None and busy["busy"] is True and "a song change is under way" in busy["title"]


# --------------------------------------------------------------------------- #
# The plate, in Chromium
# --------------------------------------------------------------------------- #

def song_page(browser, s, size, unlocked=False):
    if size == (1280, 800):
        return left_page(browser, s, unlocked=unlocked)
    page = phone_page(browser, s, size, edit=unlocked)
    expect(page.page.locator(".desk-song-count")).not_to_have_text("")
    return page


@pytest.mark.parametrize("size", SIZES)
def test_back_is_under_next_a_thumb_high_and_the_plate_is_as_it_was(browser, size):
    """Layout (a): Next 84x48 on top, Back 84x44
    under it, together the height Next had; the well, the plate and the
    column's other plates where they were. On a phone the Song plate is the
    first of the column, under Mode, and Back is on the first screen."""
    width, height = size
    s = setlist_served()
    try:
        s.save.keep_setlist(("friday-crown", 2))
        page = song_page(browser, s, size)
        p = page.page
        next_key, back_key = box(p.locator(".desk-next")), box(p.locator(".desk-back"))
        well, plate = box(p.locator(".desk-song-well")), box(p.locator(".desk-song"))
        assert (back_key["width"], back_key["height"]) == (84, 44), back_key
        assert (next_key["width"], next_key["height"]) == (84, 48), next_key
        assert next_key["x"] == back_key["x"] and next_key["y"] + next_key["height"] < back_key["y"]
        # The two in the height Next had, top and foot with the well's.
        assert next_key["y"] == well["y"] and back_key["y"] + back_key["height"] == well["y"] + well["height"]
        assert well["height"] == 96 and back_key["x"] - (well["x"] + well["width"]) == 8
        assert plate["height"] == 150
        assert back_key["x"] + back_key["width"] <= plate["x"] + plate["width"] - 12
        expect(p.locator(".desk-back")).to_have_text("Back")
        expect(p.locator(".desk-next")).to_have_text("Next")
        for key in (".desk-next", ".desk-back"):
            assert p.locator(key).evaluate("(e) => e.scrollWidth <= e.clientWidth && e.scrollHeight <= e.clientHeight"), key
        if size == (1280, 800):
            assert box(p.locator(".desk-left > .desk-plate").nth(1)) == {"x": 16, "y": 442, "width": 320, "height": 150}
            assert p.evaluate("() => [document.documentElement.scrollWidth, document.documentElement.scrollHeight]") == [1280, 800]
        else:
            expect(p.locator(".desk-screen")).to_have_class(STACKED)
            mode, tuner = box(p.locator(".desk-mode")), box(p.locator(".desk-tuner"))
            assert mode["y"] + mode["height"] <= plate["y"] < tuner["y"], "Song stacks under Mode, over Tuner"
            assert back_key["y"] + back_key["height"] <= height, "Back on the first screen upright"
            assert p.evaluate("[innerWidth, document.scrollingElement.scrollWidth]") == [width, width]
        page.close()
    finally:
        s.close()


@pytest.mark.parametrize("size", SIZES)
def test_back_makes_the_agents_back_call_and_lands_on_the_song_before(browser, size):
    """From song 3, one press: `POST /rig/setlist/back` with no body, song
    2 playing on its rig, said on the line; not an Undo step. From song 8,
    over the missing song 7 to song 6, as the old stage's Back."""
    s = setlist_served()
    try:
        s.save.keep_setlist(("friday-crown", 2))
        page = song_page(browser, s, size)
        p = page.page
        key = p.locator(".desk-back")
        expect(key).to_have_attribute("title", re.compile(r"^Back a song\.\nBack to song 2 of 12, electric-chorus: "))
        expect(key).not_to_have_attribute("aria-disabled", "true")
        undo = p.locator(".desk-undo").get_attribute("title")
        sent = posts(p, "/rig/")
        key.click()
        until(lambda: playing(s) == {"name": "friday-crown", "song": 1})
        assert s.save.state["config_name"] == "electric-chorus"
        assert sent == [("rig/setlist/back", {})], "one press, the agent's route, no round"
        expect(p.locator(".desk-song-count")).to_have_text("2 / 12 · friday-crown")
        expect(p.locator(".desk-song-now")).to_have_text("electric-chorus")
        expect(p.locator(".desk-msg-text")).to_have_text("Song 2 · electric-chorus")
        expect(p.locator(".desk-msg")).to_have_attribute("title", re.compile(r"A song change is not an Undo step"))
        expect(p.locator(".desk-undo")).to_have_attribute("title", undo)
        # Over the missing song 7.
        s.save.keep_setlist(("friday-crown", 7))
        expect(key).to_have_attribute("title", re.compile(r"^Back a song\.\nBack to song 6 of 12, slapback, skipping 1 missing song"))
        key.click()
        until(lambda: playing(s) == {"name": "friday-crown", "song": 5})
        assert s.save.state["config_name"] == "slapback"
        assert sent == [("rig/setlist/back", {})] * 2
        page.close()
    finally:
        s.close()


@pytest.mark.parametrize("mode", ["Play", "Edit"])
def test_back_works_in_play_and_in_edit_with_one_press(browser, mode):
    s = setlist_served()
    try:
        s.save.keep_setlist(("friday-crown", 2))
        page = left_page(browser, s, unlocked=mode == "Edit")
        p = page.page
        expect(p.locator(f".desk-{mode.lower()}")).to_have_class(re.compile(r"\blit\b"))
        key = p.locator(".desk-back")
        expect(key).not_to_have_class(re.compile(r"\bheld\b"))
        sent = posts(p, "/rig/setlist/")
        key.click()
        until(lambda: playing(s) == {"name": "friday-crown", "song": 1})
        assert sent == [("rig/setlist/back", {})], "one press, never a second"
        expect(p.locator(".desk-msg-text")).not_to_have_text("Edit first")
        page.close()
    finally:
        s.close()


@pytest.mark.parametrize("which,call,lands", [
    pytest.param(".desk-back", "rig/setlist/back", 1, id="Back"),
    pytest.param(".desk-next", "rig/setlist/next", 3, id="Next"),
])
def test_two_quick_presses_on_a_slow_switch_send_one_call(browser, which, call, lands):
    """A double press while the switch is slow (the stand-in's held four
    seconds): the first press sends the call, and the second, finding its
    own change under way (`busy`), sends nothing, so the setlist moves one
    song, not two. /health is frozen as it was, so the page never hears
    the agent is busy and holds the key "Waiting": only the press's own
    guard stands between the two presses."""
    s = setlist_served()
    try:
        s.save.keep_setlist(("friday-crown", 2))
        page = left_page(browser, s)
        p = page.page
        key = p.locator(which)
        expect(key).not_to_have_attribute("aria-disabled", "true")
        freeze_health(p)
        s.lifecycle.delay = 4.0
        sent = posts(p, "/rig/")
        b = key.bounding_box()
        p.mouse.dblclick(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2)
        settled(p)
        assert sent == [(call, {})], "two presses, one call"
        until(lambda: playing(s) == {"name": "friday-crown", "song": lands})
        s.lifecycle.delay = 0.0
        p.unroute_all(behavior="wait")
        expect(p.locator(".desk-song-count")).to_have_text(f"{lands + 1} / 12 · friday-crown")
        settled(p)
        assert sent == [(call, {})] and playing(s) == {"name": "friday-crown", "song": lands}, "one song, not two"
        page.close()
    finally:
        s.close()


@pytest.mark.parametrize("size", SIZES)
def test_at_the_first_song_and_with_no_setlist_back_is_held_with_why_and_sends_nothing(browser, size):
    """At song 1 the old stage's Back went round to the last; the desk's
    stops (the owner's: off at the first song). Held in place, why in its
    title; a press says it on the line and sends nothing. Then no setlist:
    the same, "No setlist". Next is live at the first song."""
    s = setlist_served()
    try:
        s.save.keep_setlist(("friday-crown", 0))
        page = song_page(browser, s, size)
        p = page.page
        key = p.locator(".desk-back")
        expect(p.locator(".desk-song-count")).to_have_text("1 / 12 · friday-crown")
        expect(key).to_have_attribute("aria-disabled", "true")
        expect(key).to_have_class(re.compile(r"\bheld\b"))
        expect(key).to_have_text("Back")
        expect(key).to_have_attribute(
            "title", "Back a song.\nclean is the first song of friday-crown: Back stops here, and does not go round.")
        expect(p.locator(".desk-next")).not_to_have_attribute("aria-disabled", "true")
        before = box(key)
        sent = posts(p, "/rig/")
        press_held(p, key)
        expect(p.locator(".desk-msg-text")).to_have_text("First song")
        expect(p.locator(".desk-msg")).to_have_attribute("title", re.compile(r"Back stops here"))
        settled(p)
        assert sent == [] and playing(s) == {"name": "friday-crown", "song": 0}
        s.save.keep_setlist(None)
        expect(p.locator(".desk-song-count")).to_have_text("No setlist")
        expect(key).to_have_attribute("aria-disabled", "true")
        expect(key).to_have_attribute("title", re.compile(r"^Back a song\.\nNo setlist is playing: play one"))
        press_held(p, key)
        expect(p.locator(".desk-msg-text")).to_have_text("No setlist")
        settled(p)
        assert sent == [] and playing(s) is None
        assert box(key) == before
        page.close()
    finally:
        s.close()


def test_back_is_held_while_the_agent_is_busy_and_says_so(browser):
    """Pedal C mid-switch: Back is held, "Waiting", why in its title, a
    press sending nothing; after it, live again, one press back."""
    s = setlist_served(pedals=True)
    try:
        s.save.keep_setlist(("friday-crown", 2))
        page = left_page(browser, s)
        p = page.page
        key = p.locator(".desk-back")
        expect(key).not_to_have_attribute("aria-disabled", "true")
        s.lifecycle.delay = 4.0
        sent = posts(p, "/rig/")
        s.pedals.press("c")
        expect(key).to_have_attribute("aria-disabled", "true")
        expect(key).to_have_attribute("title", re.compile(r"^Back a song\.\n[a-z ]+ is running: Back waits for it\.$"))
        press_held(p, key)
        settled(p)
        assert sent == []
        until(lambda: playing(s) == {"name": "friday-crown", "song": 3})
        s.lifecycle.delay = 0.0
        expect(key).not_to_have_attribute("aria-disabled", "true", timeout=10000)
        key.click()
        until(lambda: playing(s) == {"name": "friday-crown", "song": 2})
        assert sent == [("rig/setlist/back", {})]
        page.close()
    finally:
        s.close()


def test_back_pressed_on_a_song_changed_elsewhere_is_refused_by_the_agent_and_nothing_switches(browser):
    """The page shows song 2 (Back live); before it hears, the setlist is
    put back to song 1 elsewhere. Back, sent as Next is (no base: Next has
    none), is refused by the agent (409 `first`): "Not back" on the line,
    nothing switched, and the poll after holds the key."""
    s = setlist_served()
    try:
        s.save.keep_setlist(("friday-crown", 1))
        page = left_page(browser, s)
        p = page.page
        key = p.locator(".desk-back")
        expect(key).not_to_have_attribute("aria-disabled", "true")
        freeze_health(p)
        s.save.keep_setlist(("friday-crown", 0))
        state = dict(s.save.state)
        key.click()
        expect(p.locator(".desk-msg-text")).to_have_text("Not back")
        expect(p.locator(".desk-msg")).to_have_attribute("title", re.compile(r"clean is the first song of friday-crown"))
        assert s.save.state == state, "nothing switched"
        p.unroute_all(behavior="wait")
        expect(key).to_have_attribute("aria-disabled", "true")
        expect(p.locator(".desk-song-count")).to_have_text("1 / 12 · friday-crown")
        page.close()
    finally:
        s.close()


def test_the_focus_stays_on_back_while_it_redraws(browser):
    """As the old stage's Back kept it (the second old test): Enter, then
    Enter again, without leaving the key; at the first song it stays on the
    key, held."""
    s = setlist_served()
    try:
        s.save.keep_setlist(("friday-crown", 2))
        page = left_page(browser, s)
        p = page.page
        key = p.locator(".desk-back")
        key.focus()
        p.keyboard.press("Enter")
        until(lambda: playing(s) == {"name": "friday-crown", "song": 1})
        expect(p.locator(".desk-song-count")).to_have_text("2 / 12 · friday-crown")
        expect(key).to_be_focused()
        expect(key).not_to_have_attribute("aria-disabled", "true")
        p.keyboard.press("Enter")
        until(lambda: playing(s) == {"name": "friday-crown", "song": 0})
        expect(p.locator(".desk-song-count")).to_have_text("1 / 12 · friday-crown")
        expect(key).to_have_attribute("aria-disabled", "true")
        expect(key).to_be_focused()
        page.close()
    finally:
        s.close()


# --------------------------------------------------------------------------- #
# This page's Undo in flight (#393)
# --------------------------------------------------------------------------- #

def undoable_setlist_step(s, name="probe", rig="slapback"):
    """A setlist made and given a song through the agent, so the newest Undo
    step writes a setlist file back (`setlist.write`): Undo's own steps that
    hold the agent, as a rig file's do."""
    for path, body in (("/setlists/new", {"name": name}), (f"/setlists/{name}/songs", {"songs": [{"rig": rig}]})):
        status, answer = agent_client.ask(s.url, "POST", path, body)
        assert status == 200 and answer["ok"], (path, status, answer)


@contextmanager
def undo_held(monkeypatch):
    """From here, a setlist file the agent writes stays held in it, under its
    lock, until `release` is set: an Undo slow to answer once its file is
    back, as on the rig. Yields `(written, release)`."""
    from sushi_rig import setlist as setlist_module

    written, release = threading.Event(), threading.Event()
    write = setlist_module.write

    def held_write(*args, **kwargs):
        out = write(*args, **kwargs)
        written.set()
        release.wait(20)
        return out

    monkeypatch.setattr(setlist_module, "write", held_write)
    try:
        yield written, release
    finally:
        release.set()
        monkeypatch.setattr(setlist_module, "write", write)


def test_next_and_back_wait_while_this_pages_undo_runs_and_send_nothing(browser, monkeypatch):
    """#393: the agent is busy with an Undo until it answers, and refuses a
    song change sent meanwhile. While this page's Undo is in flight, Next
    and Back wait as they do for another page's command: held, why in their
    titles, a press sending nothing; once it has answered, one press of
    Next goes on a song. /health is held as it was before the Undo (the
    page between two polls), so the keys wait on the Undo in flight, not
    on a poll that happens to see the agent busy."""
    s = setlist_served()
    try:
        s.save.keep_setlist(("friday-crown", 2))
        undoable_setlist_step(s)
        page = left_page(browser, s, unlocked=True)
        p = page.page
        keys = {"Next": p.locator(".desk-next"), "Back": p.locator(".desk-back")}
        for k in keys.values():
            expect(k).not_to_have_attribute("aria-disabled", "true")
        undo = p.locator(".desk-undo")
        expect(undo).to_have_attribute("title", "Undo songs of probe")
        sent = posts(p, "/rig/")
        frozen = freeze_health(p)
        with undo_held(monkeypatch) as (written, release):
            undo.click()
            assert written.wait(10), "the Undo never wrote the setlist back"
            status, answer = agent_client.ask(s.url, "POST", "/rig/setlist/next", {})
            assert status == 409 and answer.get("code") == "busy", (status, answer)
            for word, k in keys.items():
                expect(k).to_have_attribute("aria-disabled", "true")
                expect(k).to_have_attribute("title", re.compile(rf"undo is running: {word} waits for it\.$"))
                press_held(p, k)
            settled(p)
            assert sent == [], sent
            assert playing(s) == {"name": "friday-crown", "song": 2}
            release.set()
            expect(undo).not_to_have_attribute("title", "Undoing…")
            for k in keys.values():
                expect(k).not_to_have_attribute("aria-disabled", "true")
        p.unroute(frozen)
        keys["Next"].click()
        until(lambda: playing(s) == {"name": "friday-crown", "song": 3})
        assert sent == [("rig/setlist/next", {})], sent
        page.close()
    finally:
        s.close()
