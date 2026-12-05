"""The stage's song band while a setlist plays (#224, part 4).

Two layers, as test_ui.py has them: rig.js's decisions (`songBand`,
`bandSongs`, `nextControl`) imported into a bare page, then the stage driven
in Chromium against a real agent over `ui_fake.py` with a checkout in a
temporary folder (`Served(save=True)`), whose setlist routes, song routes and
/health band are the agent's own, reading real files there. With
`pedals=True` the machine file has the FBV, C's job Next and D's Mute all,
on a fake port the agent's real listener reads: a press of C here is that.

What stands in for what, as in test_ui_setlists.py: the rigs beside the
fake's own (`electric_board`, up) are `ui_fake.RIG_FILE` under other names,
and a switch to one is `UiLifecycle.switch_held`'s, live. "A phone" is a
viewport 390 px (and 320 px) wide, a tap is a click: no real touch screen,
no real FBV, no Sushi, and nothing here has run on the rig.
"""

from __future__ import annotations

import re

import pytest

pytest.importorskip("aiohttp")

from test_ui import Page, blank, browser, expect, rigjs  # noqa: E402,F401
from test_ui_setlists import until  # noqa: E402
from ui_fake import RIG_FILE, Served  # noqa: E402

RIGS = ("clean", "electric-chorus", "electric-delay", "fuzz-lead", "slapback", "ambient-swell", "vocal-only")
# Twelve songs, as the mock-ups: song 3 is the rig up, song 7's rig is gone.
SONGS = ("clean", "electric-chorus", "electric_board", "electric-delay", "fuzz-lead", "slapback", "gone-rig",
         "ambient-swell", "electric_board", "clean", "electric-delay", "vocal-only")
WIDTHS = [320, 390, 1280]  # the stage's header widths (test_ui_stage.py)


def checkout(s, songs=SONGS):
    rigs = s.save.root / "config" / "rigs"
    for name in RIGS:
        (rigs / f"{name}.yaml").write_text(RIG_FILE)
    lists = s.save.root / "config" / "setlists"
    lists.mkdir(parents=True, exist_ok=True)
    (lists / "friday-crown.yaml").write_text("kind: setlist\nschema_version: 1\nsongs:\n"
                                             + "".join(f"- rig: {r}\n" for r in songs))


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


def stage(browser, s, locked=True, width=1280, height=900):
    page = Page(browser, s.url + "/#stage", width=width, height=height)
    p = page.page
    p.evaluate(f"localStorage.setItem('sushi-rig.locked', '{'on' if locked else 'off'}')")
    p.reload()
    p.wait_for_selector(".stage-screen .card")
    return page


def band(p):
    return p.locator(".stage-head .song-band")


def playing(s):
    return s.save.state.get("setlist")


def undo_title(p):
    return p.locator("button.undo").get_attribute("title")


# --------------------------------------------------------------------------- #
# The decisions, pure (rig.js)
# --------------------------------------------------------------------------- #

def health(song, count=12, title="electric_board", rig="electric_board", nxt=(3, "electric-delay"), back=(1, "electric-chorus"),
           **more):
    setlist = {"name": "friday-crown", "song": song, "count": count, "title": title, "rig": rig, "missing": False,
               "on_song": True, "problem": None,
               "next": {"song": nxt[0], "title": nxt[1], "rig": nxt[1]} if nxt else None, "next_why": None if nxt else "no",
               "back": {"song": back[0], "title": back[1], "rig": back[1]} if back else None,
               "back_why": None if back else "only song"}
    setlist.update(more)
    return {"ok": True, "body": {"rig": {"running": True, "config_name": rig, "setlist": setlist}}}


def test_the_band_says_n_of_n_the_song_and_where_c_goes(blank):
    out = rigjs(blank, """
      const [h, wrap, skip, only, last, problem, named] = arg;
      const board = {ok: true, controls: [{name: 'c', kind: 'switch', takes: [], job: 'next'}, {name: 'd', kind: 'switch', takes: [], job: 'mute-all'}]};
      const control = R.nextControl(board);
      return {
        none: R.songBand({ok: true, body: {rig: {running: true, config_name: 'x'}}}),
        down: R.songBand({ok: true, body: {rig: {running: false, setlist: h.body.rig.setlist}}}),
        control, noDevice: R.nextControl({ok: true, controls: []}), unread: R.nextControl(null),
        locked: R.songBand(h, {control, locked: true}), unlocked: R.songBand(h, {control}), bare: R.songBand(h),
        wrap: R.songBand(wrap, {control}), skip: R.songBand(skip, {control}), only: R.songBand(only, {control}),
        last: R.songBand(last, {control}), busy: R.songBand(h, {control, pending: true}),
        problem: R.songBand(problem, {control}), named: R.songBand(named, {control}),
      };""", [health(2), health(11, title="vocal-only", rig="vocal-only", nxt=(0, "clean"), back=(10, "electric-delay")),
              health(5, title="slapback", rig="slapback", nxt=(7, "ambient-swell"), back=(4, "fuzz-lead")),
              health(0, count=2, title="clean", rig="clean", nxt=None, back=None),
              health(10, count=12, title="electric-delay", rig="electric-delay", nxt=(0, "clean"), back=(9, "clean")),
              health(1, count=None, title=None, rig=None, nxt=None, back=None, problem="config/setlists/x.yaml cannot be read"),
              health(0, count=3, title="Opener", rig="electric_board", nxt=(1, "clean"), back=(2, "lead"))])
    assert out["none"] is None and out["down"] is None, "no setlist playing (or no rig up): no band"
    assert (out["control"], out["noDevice"], out["unread"]) == ("C", None, None)
    v = out["locked"]
    assert (v["countText"], v["title"], v["canOpen"]) == ("3 / 12", "electric_board", False)
    assert (v["next"]["key"], v["next"]["label"], v["next"]["value"], v["next"]["round"]) == ("C", "Next", "electric-delay", False)
    assert v["next"]["title"] == "C goes on to song 4 of 12, electric-delay."
    assert v["hereTitle"] == "Song 3 of 12 of friday-crown: electric_board."
    u = out["unlocked"]
    assert u["canOpen"] is True and u["hereTitle"].endswith("Tap for the songs: go to any of them, or leave friday-crown.")
    assert u["back"] == {"label": "Back", "disabled": False, "song": 1, "title":
                         "Back to song 2 of 12, electric-chorus: switches to electric-chorus where it is not up. Not an Undo step."}
    assert u["leave"]["label"] == "Leave" and not u["leave"]["disabled"]
    assert u["leave"]["title"] == ("Leave friday-crown: electric_board stays up, and C goes back to stepping through "
                                   "every rig.")
    # With no device naming Next, the band says Next without a key.
    assert out["bare"]["next"]["key"] is None and out["bare"]["next"]["title"].startswith("Next goes on to song 4")
    # The last song: C goes round to song 1, as the agent said.
    w = out["wrap"]
    assert (w["countText"], w["next"]["value"], w["next"]["round"]) == ("12 / 12", "clean", True)
    assert w["next"]["title"] == "C goes round to song 1 of friday-crown, clean. This is the last song."
    # Song 7 is missing: C goes from 6 to 8, and says it skips one.
    k = out["skip"]
    assert k["next"]["value"] == "ambient-swell"
    assert k["next"]["title"] == "C goes on to song 8 of 12, ambient-swell. It skips 1 missing song."
    # Round past a missing last song.
    assert out["last"]["next"]["title"] == ("C goes round to song 1 of friday-crown, clean. This is the last song "
                                            "whose rig is there. It skips 1 missing song.")
    # No other song there: no next, and no Back.
    o = out["only"]
    assert o["next"]["value"] == "None" and o["next"]["song"] is None and o["next"]["title"] == "No next song: no"
    assert o["back"]["disabled"] is True and o["back"]["title"] == "No song to go back to: only song"
    # Back round from the first song.
    assert out["named"]["back"]["title"].startswith("Back to song 3 of 3, lead, round from the first song to the last")
    assert out["named"]["hereTitle"].startswith("Song 1 of 3 of friday-crown: Opener, on electric_board.")
    # While a song change runs, Back and Leave wait.
    assert out["busy"]["back"]["disabled"] and out["busy"]["leave"]["disabled"]
    assert out["busy"]["back"]["title"] == "Wait: a song change is under way."
    # A setlist that will not read: said, nothing to open or go back to, Leave still there.
    pr = out["problem"]
    assert (pr["countText"], pr["title"], pr["canOpen"], pr["back"]["disabled"], pr["leave"]["disabled"]) == (
        "—", "Unreadable", False, True, False)
    assert "cannot be read" in pr["hereTitle"]


def test_the_band_says_a_missing_song_and_a_rig_that_is_not_the_songs(blank):
    out = rigjs(blank, """
      const [missing, off] = arg;
      return {missing: R.songBand(missing), off: R.songBand(off)};""",
                [health(6, title="gone-rig", rig="gone-rig", missing=True),
                 health(2, rig="electric_board", on_song=False)])
    assert "Its rig, gone-rig, is not in config/rigs/" in out["missing"]["hereTitle"]
    assert out["missing"]["missing"] is True


def test_a_current_song_past_the_end_counts_as_the_last_and_back_is_not_round(blank):
    """The file shortened by hand under the song playing (#224's part 4
    review): the agent steps from it as from the last song, so the band says
    "3 / 3", not "6 / 3", and Back to song 3 or song 1 is a step back."""
    out = rigjs(blank, """
      const [past, far] = arg;
      return {past: R.songBand(past), far: R.songBand(far)};""",
                [health(5, count=3, title=None, rig=None, nxt=(0, "clean"), back=(2, "lead")),
                 health(5, count=3, title=None, rig=None, nxt=(0, "clean"), back=(0, "clean"))])
    p, f = out["past"], out["far"]
    assert p["countText"] == "3 / 3" and p["title"] == "—"
    assert p["hereTitle"].startswith("friday-crown has 3 songs, and the song playing was song 6: C counts it as the last.")
    assert p["back"]["title"].startswith("Back to song 3 of 3, lead: "), "a step back, not round"
    assert f["back"]["title"].startswith("Back to song 1 of 3, clean, skipping 2 missing songs: ")
    assert p["next"]["round"] is True and p["next"]["title"].startswith("Next goes round to song 1")


def test_a_jump_says_what_it_was_chosen_from(blank):
    call = rigjs(blank, """
      const view = R.songBand(arg);
      return R.jumpCall(view, 4, [{rig: 'clean', name: null, title: 'clean'}, {rig: 'lead', name: 'Solo', title: 'Solo'}]);""",
                 health(2))
    assert call == {"path": "/rig/setlist/song", "json": {"song": 4, "base": {
        "setlist": "friday-crown", "song": 2, "songs": [{"rig": "clean"}, {"rig": "lead", "name": "Solo"}]}}}


def test_the_band_list_plays_any_song_but_the_current_and_the_missing(blank):
    items = rigjs(blank, """
      const rows = R.setlistRows([{rig: 'clean', title: 'clean', missing: false},
                                  {rig: 'gone', title: 'gone', missing: true},
                                  {rig: 'lead', title: 'Solo', name: 'Solo', missing: false}], 0);
      return {free: R.bandSongs(rows, {name: 'gig'}), busy: R.bandSongs(rows, {name: 'gig', pending: true})};""")
    now, gone, solo = items["free"]
    assert (now["tag"], now["disabled"], now["why"]) == ("now", True, "The song playing")
    assert (gone["tag"], gone["disabled"]) == ("missing", True) and "C skips this song" in gone["why"]
    assert (solo["tag"], solo["disabled"], solo["n"]) == (None, False, 3)
    assert solo["why"] == "Go to song 3 of gig, Solo (on lead): switches to lead where it is not up. Not an Undo step."
    assert items["busy"][2]["disabled"] and items["busy"][2]["why"] == "Wait: a song change is under way."


# --------------------------------------------------------------------------- #
# The stage, in the browser
# --------------------------------------------------------------------------- #


def test_back_goes_to_the_song_before_and_round_from_the_first(browser, served):
    served.save.keep_setlist(("friday-crown", 1))
    page = stage(browser, served, locked=False)
    p = page.page
    before = undo_title(p)
    back = p.locator(".rig-row-stage button.song-back")
    expect(back).to_have_text("Back")
    expect(back).to_have_attribute("title", re.compile("^Back to song 1 of 12, clean: "))
    back.click()
    until(lambda: playing(served) == {"name": "friday-crown", "song": 0})
    assert served.save.state["config_name"] == "clean"
    expect(band(p).locator(".song-count")).to_have_text("1 / 12")
    expect(p.locator(".activity .setlist-said strong")).to_have_text("Back")
    # From song 1, round to the last, as C goes round the other way.
    expect(back).to_have_attribute("title", re.compile("^Back to song 12 of 12, vocal-only, round from the first song to the last"))
    back.click()
    until(lambda: playing(served) == {"name": "friday-crown", "song": 11})
    expect(band(p).locator(".song-count")).to_have_text("12 / 12")
    # And over the missing song 7, from 8.
    served.save.keep_setlist(("friday-crown", 7))
    expect(back).to_have_attribute("title", re.compile("^Back to song 6 of 12, slapback, skipping 1 missing song"))
    back.click()
    until(lambda: playing(served) == {"name": "friday-crown", "song": 5})
    assert undo_title(p) == before, "Back is not an Undo step"
    page.close()


def freeze_health(p):
    """/health answered with what it said when this is called, for as long
    as the route stays: the page goes on showing the band as it was while
    something changes under it, as it does between two polls."""
    frozen = {}

    def answer(route):
        if "body" not in frozen:
            r = route.fetch()
            frozen.update(body=r.text(), status=r.status)
        route.fulfill(status=frozen["status"], body=frozen["body"], content_type="application/json")

    pattern = re.compile(r"/health$")
    with p.expect_response(pattern):
        p.route(pattern, answer)
    return pattern


def write_songs(s, songs, name="friday-crown"):
    (s.save.root / "config" / "setlists" / f"{name}.yaml").write_text(
        "kind: setlist\nschema_version: 1\nsongs:\n" + "".join(f"- rig: {r}\n" for r in songs))


@pytest.mark.parametrize("elsewhere", ["left", "another played"])
def test_a_song_tapped_after_a_leave_or_a_play_elsewhere_is_refused_and_nothing_switches(browser, served, elsewhere):
    """The list showed friday-crown playing; before the page heard of it,
    friday-crown was left, or another setlist played. Sent as part 3's Go
    was, the tap would have started friday-crown again."""
    write_songs(served, ["clean", "fuzz-lead"], name="saturday")
    served.save.keep_setlist(("friday-crown", 2))
    page = stage(browser, served, locked=False)
    p = page.page
    band(p).locator("button.song-here").click()
    songs = p.locator(".song-list .song-go")
    expect(songs).to_have_count(12)
    pattern = freeze_health(p)
    served.save.keep_setlist(None if elsewhere == "left" else ("saturday", 1))
    before = dict(served.save.state)
    songs.nth(4).click()
    expect(p.locator(".activity .setlist-said strong")).to_have_text("Changed elsewhere")
    expect(p.locator(".activity .setlist-said")).to_have_attribute("title", re.compile("nothing was switched"))
    assert served.save.state == before, "nothing switched, the state file as it was"
    # The poll back: the band follows what is so. The page's only route,
    # taken away once its handler is done (see test_ui_blend_cuffs.py).
    p.unroute_all(behavior="wait")
    if elsewhere == "left":
        expect(band(p)).to_have_count(0)
    else:
        expect(band(p).locator(".song-count")).to_have_text("2 / 2")
    assert served.save.state == before
    page.close()


def test_a_song_tapped_after_a_hand_reorder_is_refused_then_the_list_is_read_again(browser, served):
    """A hand edit of the file changes nothing the band's key holds (the
    song, the count): the tap is what finds it, refused, and the list is
    read again; the second tap plays the song it now shows."""
    served.save.keep_setlist(("friday-crown", 2))
    page = stage(browser, served, locked=False)
    p = page.page
    band(p).locator("button.song-here").click()
    songs = p.locator(".song-list .song-go")
    expect(songs.nth(4).locator(".song-t")).to_have_text("fuzz-lead")
    order = list(SONGS)
    order[3], order[4] = order[4], order[3]
    write_songs(served, order)
    songs.nth(4).click()
    expect(p.locator(".activity .setlist-said strong")).to_have_text("Changed elsewhere")
    assert playing(served) == {"name": "friday-crown", "song": 2}
    assert served.save.state["config_name"] == "electric_board"
    # Still open, read again: song 5 is electric-delay now.
    expect(songs.locator(".song-t")).to_have_text(order)
    songs.nth(4).click()
    until(lambda: playing(served) == {"name": "friday-crown", "song": 4})
    assert served.save.state["config_name"] == "electric-delay"
    expect(p.locator(".song-list")).to_have_count(0)
    page.close()


def test_reopened_the_list_shows_nothing_to_tap_until_it_is_read_again(browser, served):
    served.save.keep_setlist(("friday-crown", 2))
    page = stage(browser, served, locked=False)
    p = page.page
    here = band(p).locator("button.song-here")
    here.click()
    songs = p.locator(".song-list .song-go")
    expect(songs).to_have_count(12)
    p.keyboard.press("Escape")
    expect(p.locator(".song-list")).to_have_count(0)
    order = list(SONGS)
    order[3], order[4] = order[4], order[3]
    write_songs(served, order)
    held = []
    pattern = re.compile(r"/setlists/friday-crown$")
    p.route(pattern, lambda route: held.append(route))
    here.click()
    # The answer from before is not shown, let alone tapped, while the read is out.
    expect(p.locator(".song-list .setlist-none")).to_have_text("Reading…")
    expect(songs).to_have_count(0)
    for _ in range(100):
        if held:
            break
        p.wait_for_timeout(50)
    assert held, "the list was read again on opening"
    expect(songs).to_have_count(0)
    held[0].continue_()
    p.unroute(pattern)
    expect(songs.locator(".song-t")).to_have_text(order)
    assert playing(served) == {"name": "friday-crown", "song": 2}
    page.close()


def test_back_and_leave_in_the_slim_row_keep_the_focus(browser, served):
    """The row is drawn again while the song change runs: the focus went to
    the page. It comes back to Back, and after Leave (Back and Leave gone)
    to Stop, the next button in the row."""
    served.save.keep_setlist(("friday-crown", 2))
    page = stage(browser, served, locked=False)
    p = page.page
    back = p.locator(".rig-row-stage button.song-back")
    back.click()
    until(lambda: playing(served) == {"name": "friday-crown", "song": 1})
    expect(band(p).locator(".song-count")).to_have_text("2 / 12")
    expect(back).to_be_enabled()
    expect(back).to_be_focused()
    # A key goes on from there: Enter is Back again.
    p.keyboard.press("Enter")
    until(lambda: playing(served) == {"name": "friday-crown", "song": 0})
    expect(back).to_be_focused()
    p.locator(".rig-row-stage button.song-leave").click()
    until(lambda: playing(served) is None)
    expect(band(p)).to_have_count(0)
    expect(p.get_by_role("button", name="Stop clean")).to_be_focused()
    page.close()


