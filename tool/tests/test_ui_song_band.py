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

@pytest.mark.parametrize("width", [390, 1280])
def test_with_no_setlist_playing_there_is_no_band_and_the_stage_is_as_before(browser, served, width):
    page = stage(browser, served, locked=False, width=width)
    p = page.page
    expect(p.get_by_role("button", name="Stop electric_board")).to_be_visible()
    expect(band(p)).to_have_count(0)
    expect(p.locator(".stage-head .song-band-slot")).to_be_hidden()
    expect(p.locator(".rig-row-stage .song-acts")).to_have_count(0)
    assert p.evaluate("() => !document.querySelector('.stage-screen').classList.contains('has-song')")
    # Played and left from elsewhere: the band comes, then goes, by itself.
    served.save.keep_setlist(("friday-crown", 0))
    expect(band(p).locator(".song-count")).to_have_text("1 / 12")
    served.save.keep_setlist(None)
    expect(band(p)).to_have_count(0)
    page.close()


def test_locked_the_band_says_n_of_n_the_song_and_c_next_and_c_moves_it(browser, pedals_served):
    s = pedals_served
    s.save.keep_setlist(("friday-crown", 2))
    page = stage(browser, s)
    p = page.page
    b = band(p)
    expect(b.locator(".song-count")).to_have_text("3 / 12")
    expect(b.locator(".song-title")).to_have_text("electric_board")
    expect(b.locator(".song-key")).to_have_text("C")
    expect(b.locator(".song-next-k")).to_have_text("Next")
    expect(b.locator(".song-next-v")).to_have_text("electric-delay")
    expect(b.locator(".song-next")).to_have_attribute("title", "C goes on to song 4 of 12, electric-delay.")
    expect(b.locator(".song-here")).to_have_attribute("title", "Song 3 of 12 of friday-crown: electric_board.")
    # Locked: nothing in it is a button, and no Back or Leave anywhere.
    expect(b.locator("button")).to_have_count(0)
    expect(p.locator(".song-back, .song-leave, .song-list")).to_have_count(0)
    b.locator(".song-here").click()
    expect(p.locator(".song-list")).to_have_count(0)
    # C on the board: the next song, which the band follows.
    s.pedals.press("c")
    until(lambda: playing(s) == {"name": "friday-crown", "song": 3})
    expect(b.locator(".song-count")).to_have_text("4 / 12")
    expect(b.locator(".song-title")).to_have_text("electric-delay")
    expect(b.locator(".song-next-v")).to_have_text("fuzz-lead")
    page.close()


def test_c_skips_a_missing_song_and_goes_round_from_the_last(browser, pedals_served):
    s = pedals_served
    s.save.keep_setlist(("friday-crown", 5))
    page = stage(browser, s)
    p = page.page
    b = band(p)
    expect(b.locator(".song-count")).to_have_text("6 / 12")
    expect(b.locator(".song-next-v")).to_have_text("ambient-swell")
    expect(b.locator(".song-next")).to_have_attribute("title", re.compile(r"song 8 of 12, ambient-swell\. It skips 1 missing song\.$"))
    s.pedals.press("c")
    until(lambda: playing(s) == {"name": "friday-crown", "song": 7})
    expect(b.locator(".song-count")).to_have_text("8 / 12")
    # The last song: C goes round to song 1.
    s.save.keep_setlist(("friday-crown", 11))
    expect(b.locator(".song-count")).to_have_text("12 / 12")
    expect(b.locator(".song-next-v")).to_have_text("clean")
    expect(b.locator(".song-next")).to_have_attribute(
        "title", "C goes round to song 1 of friday-crown, clean. This is the last song.")
    s.pedals.press("c")
    until(lambda: playing(s) == {"name": "friday-crown", "song": 0})
    expect(b.locator(".song-count")).to_have_text("1 / 12")
    page.close()


def test_unlocked_the_songs_open_and_any_is_played_from_them(browser, served):
    served.save.keep_setlist(("friday-crown", 2))
    page = stage(browser, served, locked=False)
    p = page.page
    before = undo_title(p)
    here = band(p).get_by_role("button", name="3 / 12 electric_board")
    expect(here).to_have_attribute("aria-expanded", "false")
    here.click()
    expect(here).to_have_attribute("aria-expanded", "true")
    songs = p.locator(".song-list .song-go")
    expect(songs).to_have_count(12)
    expect(songs.locator(".song-t")).to_have_text(list(SONGS))
    expect(songs.nth(2)).to_have_class(re.compile("current"))
    expect(songs.nth(2).locator(".song-tag")).to_have_text("now")
    expect(songs.nth(2)).to_be_disabled()
    expect(songs.nth(6).locator(".song-tag")).to_have_text("missing")
    expect(songs.nth(6)).to_be_disabled()
    expect(p.locator(".song-list").get_by_role("button", name="Leave friday-crown")).to_be_visible()
    # Escape closes it, the focus back on the song; a tap outside does too.
    p.keyboard.press("Escape")
    expect(p.locator(".song-list")).to_have_count(0)
    expect(here).to_be_focused()
    here.click()
    expect(songs).to_have_count(12)
    # The list is over the page (the tiles are under it): a tap beside the
    # stage's column, on the page's ground.
    p.mouse.click(60, 400)
    expect(p.locator(".song-list")).to_have_count(0)
    # Song 5: the play route, as the rack's Go; the list closes.
    here.click()
    expect(songs.nth(4)).to_have_attribute("title", re.compile("^Go to song 5 of friday-crown, fuzz-lead"))
    songs.nth(4).click()
    until(lambda: playing(served) == {"name": "friday-crown", "song": 4})
    assert served.save.state["config_name"] == "fuzz-lead"
    expect(p.locator(".song-list")).to_have_count(0)
    expect(band(p).locator(".song-count")).to_have_text("5 / 12")
    expect(band(p).locator(".song-next-v")).to_have_text("slapback")
    expect(p.locator(".activity .setlist-said strong")).to_have_text("Playing")
    expect(p.locator(".activity .setlist-said .said")).to_have_text("song 5")
    # Read again for the song now playing.
    band(p).locator("button.song-here").click()
    expect(songs.nth(4)).to_have_class(re.compile("current"))
    assert undo_title(p) == before, "a song change is not an Undo step"
    page.close()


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


@pytest.mark.parametrize("where", ["row", "list"])
def test_leave_keeps_the_rig_and_takes_the_band_away(browser, served, where):
    served.save.keep_setlist(("friday-crown", 2))
    page = stage(browser, served, locked=False)
    p = page.page
    before = undo_title(p)
    if where == "row":
        leave = p.locator(".rig-row-stage button.song-leave")
        expect(leave).to_have_text("Leave")
    else:
        band(p).locator("button.song-here").click()
        leave = p.locator(".song-list").get_by_role("button", name="Leave friday-crown")
    expect(leave).to_have_attribute("title", re.compile("C goes back to stepping through every rig"))
    leave.click()
    until(lambda: playing(served) is None)
    assert served.save.state["config_name"] == "electric_board"
    expect(band(p)).to_have_count(0)
    expect(p.locator(".rig-row-stage .song-acts")).to_have_count(0)
    expect(p.locator(".activity .setlist-said strong")).to_have_text("Left")
    expect(p.get_by_role("button", name="Stop electric_board")).to_be_visible()
    assert undo_title(p) == before
    page.close()


def test_locking_closes_the_songs_and_takes_back_and_leave_away(browser, served):
    served.save.keep_setlist(("friday-crown", 2))
    page = stage(browser, served, locked=False)
    p = page.page
    band(p).locator("button.song-here").click()
    expect(p.locator(".song-list")).to_be_visible()
    expect(p.locator(".rig-row-stage .song-back")).to_be_visible()
    p.locator("button.lock").click()
    expect(p.locator("button.lock")).to_have_text("Locked")
    expect(p.locator(".song-list")).to_have_count(0)
    expect(band(p).locator("button")).to_have_count(0)
    expect(p.locator(".song-back, .song-leave")).to_have_count(0)
    expect(band(p).locator(".song-count")).to_have_text("3 / 12")
    page.close()


@pytest.mark.parametrize("width", WIDTHS)
@pytest.mark.parametrize("locked", [True, False])
def test_the_band_fits_the_stage_at_each_width_one_line_and_every_target_takes_a_thumb(browser, pedals_served, width, locked):
    s = pedals_served
    s.save.keep_setlist(("friday-crown", 2))
    page = stage(browser, s, locked=locked, width=width, height=844)
    p = page.page
    b = band(p)
    expect(b.locator(".song-key")).to_have_text("C")
    if not locked:
        expect(p.locator(".rig-row-stage .song-back")).to_be_visible()
    assert p.evaluate("() => document.documentElement.scrollWidth <= innerWidth"), f"sideways scroll at {width}"
    sizes = p.evaluate("""() => [...document.querySelectorAll(
        '.stage-head button, .stage-head a, .stage-head select, .stage-head input')]
      .filter((e) => e.getClientRects().length)
      .map((e) => [e.getAttribute('aria-label') || e.textContent.trim(), e.getBoundingClientRect().width, e.getBoundingClientRect().height])""")
    small = [x for x in sizes if x[1] < 44 or x[2] < 44]
    assert small == [], small
    box = b.bounding_box()
    assert box["height"] <= 56, box  # one band, the mock-ups' card
    head = p.locator(".stage-head").bounding_box()
    assert box["x"] >= head["x"] and box["x"] + box["width"] <= head["x"] + head["width"] + 0.5
    # Its words one line each, cut short, never broken.
    for part in (".song-title", ".song-next-v"):
        assert b.locator(part).evaluate("(e) => getComputedStyle(e).whiteSpace") == "nowrap"
    # Under the first row, over the status line, as the mock-ups have it.
    order = p.evaluate("() => [...document.querySelector('.stage-head').children].map((e) => e.className.split(' ')[0])")
    assert order.index("song-band-slot") == order.index("row") + 1
    next_box = b.locator(".song-next").bounding_box()
    count_box = b.locator(".song-count").bounding_box()
    if width <= 640:
        # A phone (5a): C's Next first, the count at the right.
        assert next_box["x"] < count_box["x"], (next_box, count_box)
        assert count_box["x"] + count_box["width"] > box["x"] + box["width"] * 0.6
    else:
        # A laptop (3a): the count and the song, then C's Next at the right.
        assert count_box["x"] < next_box["x"], (next_box, count_box)
    page.close()


@pytest.mark.parametrize("width, height", [(390, 844), (1280, 900)])
def test_muted_the_song_band_sits_between_the_muted_band_and_the_big_tuner_and_neither_hides_the_other(
        browser, pedals_served, width, height):
    s = pedals_served
    s.rig.tuner = 110.0
    s.save.keep_setlist(("friday-crown", 2))
    page = stage(browser, s, width=width, height=height)
    p = page.page
    s.pedals.press("d")
    until(lambda: s.rig.info["master"]["mute"]["value"] == 1.0)
    muted = p.locator(".stage-head .muted-band")
    expect(muted).to_be_visible()
    expect(muted.locator(".muted-tuning")).to_have_text("Tuning")
    tuner = p.locator(".stage-screen .tuner-band")
    expect(tuner.locator(".tuner-verdict")).to_have_text("In tune")
    b = band(p)
    expect(b.locator(".song-count")).to_have_text("3 / 12")
    expect(b.locator(".song-next-v")).to_have_text("electric-delay")
    expect(b.locator(".song-key")).to_have_text("C")
    boxes = {name: loc.bounding_box() for name, loc in
             (("muted", muted), ("song", b), ("tuner", tuner), ("unmute", muted.get_by_role("button", name="Unmute")))}
    # In that order down the page, none over another, all on the first screen.
    assert boxes["muted"]["y"] + boxes["muted"]["height"] <= boxes["song"]["y"], boxes
    assert boxes["song"]["y"] + boxes["song"]["height"] <= boxes["tuner"]["y"], boxes
    assert boxes["song"]["height"] <= 46, "slimmer while muted"
    nav = p.locator(".stage-nav").bounding_box()
    assert boxes["tuner"]["y"] + boxes["tuner"]["height"] <= nav["y"], (boxes, nav)
    for name in ("muted", "song", "unmute"):
        x, y = boxes[name]["x"] + boxes[name]["width"] / 2, boxes[name]["y"] + boxes[name]["height"] / 2
        sel = {"muted": ".muted-band", "song": ".song-band", "unmute": ".unmute"}[name]
        assert p.evaluate(f"() => !!document.elementFromPoint({x}, {y}).closest('{sel}')"), name
    assert p.evaluate("() => document.documentElement.scrollWidth <= innerWidth")
    # C still moves the song while muted, and the mute holds across it.
    s.pedals.press("c")
    until(lambda: playing(s) == {"name": "friday-crown", "song": 3})
    expect(b.locator(".song-count")).to_have_text("4 / 12")
    expect(muted).to_be_visible()
    assert s.rig.info["master"]["mute"]["value"] == 1.0
    # Unmute, locked: the band stays, its full size again.
    muted.get_by_role("button", name="Unmute").click()
    until(lambda: s.rig.info["master"]["mute"]["value"] == 0.0)
    expect(muted).to_have_count(0)
    expect(b.locator(".song-next-k")).to_be_visible()
    page.close()


@pytest.mark.parametrize("width", [320, 390])
def test_muted_by_d_with_the_tuner_unmute_is_whole_on_a_phone(browser, pedals_served, width):
    """Found with this part, setlist or not: D's disc, MUTED, Tuning and
    Unmute were wider than a phone's MUTED band, and Unmute went past the
    screen's edge (the page scrolled sideways to 429 px)."""
    s = pedals_served
    s.rig.tuner = 110.0
    page = stage(browser, s, width=width, height=844)
    p = page.page
    s.pedals.press("d")
    until(lambda: s.rig.info["master"]["mute"]["value"] == 1.0)
    muted = p.locator(".stage-head .muted-band")
    expect(muted.locator(".muted-by")).to_have_text("D")
    expect(p.locator(".stage-screen .tuner-band .tuner-verdict")).to_have_text("In tune")
    unmute = muted.get_by_role("button", name="Unmute").bounding_box()
    band_box = muted.bounding_box()
    assert unmute["x"] + unmute["width"] <= band_box["x"] + band_box["width"], (unmute, band_box)
    assert unmute["width"] >= 44 and unmute["height"] >= 44, unmute
    assert p.evaluate("() => document.documentElement.scrollWidth <= innerWidth")
    if width > 360:
        expect(muted.locator(".muted-tuning")).to_have_text("Tuning")
    page.close()
