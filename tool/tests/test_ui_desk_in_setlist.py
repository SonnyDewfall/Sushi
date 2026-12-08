"""Being in a setlist on the desk (the owner's evening of 8 Dec 2026):
"it was hard to tell that I was in a setlist", and, after a restart, "it
added new ones in that I hadn't put in the setlist".

The second, as the owner's play log of that evening records it: the
setlist moved on by C to its third song, chorus-wide; five pedal
assignments on it (`/rig/midi/assign`); then a stop of chorus-wide and a
start of it six seconds later, the start counted as `POST /rig/up` and no
`/rig/restart`, after which the samples follow no setlist; then C went to
chorus (a live switch) and clean-delay (a restart), the rigs after
chorus-wide.yaml in config/rigs/, neither in the setlist. The desk has no
Restart, so a restart is a Stop and a Start there (an assignment that
waits for one says "Not playing yet"), and Start sent `POST /rig/up` with
the rig's name alone. `rig.down` clears the state file and `up` writes it
afresh, so the run came up following no setlist, and C, whose job is Next,
stepped through every rig in config/rigs/ instead of the setlist's songs.
The setlist's file was never written: only the record of which setlist
plays was lost. The agent's own restart and every switch keep it. Now the
page keeps the setlist the rig up was playing (`R.deskSetlistKept`, in
this browser as the last rig is), and a Start of that rig plays on in it
at the song it was on (`R.deskStartResume`, `up --setlist --song`).

The first. While a setlist plays the Song plate's well is lit and its
legend says "Setlist" (`R.deskSong`'s `playing` and `legend`), and its
title says how to leave: the well opens the Setlists tab, whose Leave is
live in Play. Only words and lights change: nothing moves.

First rig.js's decisions, imported into a bare page; then the page in
Chromium against a real agent over the stand-in rig (`ui_fake`, whose `up`
now follows only the setlist it is asked for, as `up` does), with the
agent's real MIDI listener on a stand-in FBV for C.

Not here: the real rig's `rig.down` and `up` (the stand-in's lifecycle is
invented), a real FBV, a real phone.
"""

from __future__ import annotations

import re

import pytest
import yaml

pytest.importorskip("aiohttp")

from sushi_rig import agent_client  # noqa: E402
from test_ui import blank, browser, expect, rigjs, served  # noqa: E402,F401
from test_ui_desk import until  # noqa: E402
from test_ui_desk_library import lib_page  # noqa: E402
from test_ui_desk_back import song_page  # noqa: E402
from test_ui_desk_left import box, setlist_served, settled  # noqa: E402
from test_ui_song_band import health as band_health  # noqa: E402
from ui_fake import RIG_FILE, Served  # noqa: E402

# The owner's evening, as the play log has it, in this suite's rig names: a
# setlist of four whose third song is chorus-wide, out of more rigs than
# that. In config/rigs/ the file after chorus-wide.yaml is chorus.yaml ("-"
# sorts before "."), then clean-delay.yaml: the two rigs C went to that
# evening, neither in the setlist.
RIGS = ("clean", "chorus-wide", "chorus", "clean-delay", "fuzz-lead", "slapback")
SONGS = ["electric_board", "clean", "chorus-wide", "fuzz-lead"]
TEST = "kind: setlist\nschema_version: 1\nsongs:\n" + "".join(f"- rig: {r}\n" for r in SONGS)


def health(rig=None, setlist=None, ok=True):
    if not ok:
        return {"ok": False, "status": 0, "reason": "the agent did not answer"}
    body = {"running": rig is not None, **({"config_name": rig} if rig else {})}
    if setlist:
        body["setlist"] = {"name": setlist[0], "song": setlist[1], "count": 4}
    return {"ok": True, "body": {"rig": body}}


# --------------------------------------------------------------------------- #
# rig.js: the decisions
# --------------------------------------------------------------------------- #

def test_the_setlist_playing_is_kept_through_a_stop_and_dropped_by_a_leave(blank):
    got = rigjs(blank, """
      const k = R.deskSetlistKept;
      const kept = {rig: 'clean', setlist: 'test', song: 1};
      return {
        playing: k(null, arg.playing),
        stopped: k(kept, arg.down), silent: k(kept, arg.silent), asking: k(kept, null),
        left: k(kept, arg.left), other: k(kept, arg.other),
        // As localStorage gives it back, and what may not be kept.
        stored: k(JSON.stringify(kept), arg.down), torn: k('{"rig":', arg.down),
        bad: [{rig: '../x', setlist: 'test', song: 0}, {rig: 'clean', setlist: 'a/b', song: 0},
              {rig: 'clean', setlist: 'test', song: -1}, {rig: 'clean', setlist: 'test', song: 1.5}, 7, null]
          .map((v) => R.deskSetlistKeptRead(v)),
        key: R.DESK_LAST_SETLIST_KEY,
      };""", {"playing": health("clean", ("test", 1)), "down": health(), "silent": health(ok=False),
             "left": health("clean"), "other": health("slapback")})
    assert got["playing"] == {"rig": "clean", "setlist": "test", "song": 1}
    # The rig stopped, or the agent not heard: what was kept stays.
    for name in ("stopped", "silent", "asking", "stored"):
        assert got[name] == {"rig": "clean", "setlist": "test", "song": 1}, name
    # A rig up following no setlist (Leave, or another rig started): none.
    assert got["left"] is None and got["other"] is None
    assert got["torn"] is None and got["bad"] == [None] * 6
    assert got["key"] == "sushi-rig.last-setlist"


def test_start_of_the_rig_it_was_playing_on_plays_on_in_the_setlist(blank):
    got = rigjs(blank, """
      const kept = {rig: 'clean', setlist: 'test', song: 2};
      const resume = R.deskStartResume(kept, 'clean');
      const key = (o) => R.deskPowerKey(arg.down, {last: 'clean', rigs: arg.rigs, ...o});
      const rows = R.deskRigRows(arg.down, arg.rigs, {setlist: kept}).rows;
      return {
        resume, other: R.deskStartResume(kept, 'slapback'), none: R.deskStartResume(null, 'clean'),
        call: R.lifecycleCall('start', 'clean', {resume}), plain: R.lifecycleCall('start', 'clean'),
        key: key({setlist: kept}), keyNone: key({}), keyOther: key({setlist: {...kept, rig: 'slapback'}}),
        rowClean: rows.find((r) => r.name === 'clean').go.title, rowOther: rows.find((r) => r.name === 'slapback').go.title,
      };""", {"down": health(), "rigs": {"ok": True, "body": {"rigs": ["clean", "slapback"]}}})
    assert got["resume"] == {"setlist": "test", "song": 2}
    assert got["other"] is None and got["none"] is None
    # `up --setlist test --song 2`, as the agent's restart would have asked.
    assert got["call"] == {"path": "/rig/up", "json": {"config_name": "clean", "rig": True, "setlist": "test", "song": 2}}
    assert got["plain"] == {"path": "/rig/up", "json": {"config_name": "clean", "rig": True}}
    k = got["key"]
    assert (k["op"], k["name"], k["label"], k["tone"]) == ("start", "clean", "Start", "go"), "the word stays Start"
    assert k["resume"] == {"setlist": "test", "song": 2}
    assert k["title"] == ("Start clean, the last rig up in this browser. It plays on in the setlist test, at song 3, "
                          "where it was when the rig stopped: Leave, on the Setlists tab, stops following it. "
                          "For another, press the rig's name.")
    assert got["keyNone"]["resume"] is None and got["keyOther"]["resume"] is None
    assert got["keyNone"]["title"] == "Start clean, the last rig up in this browser. For another, press the rig's name."
    assert got["rowClean"].startswith("Start clean. It plays on in the setlist test, at song 3,")
    assert got["rowOther"] == "Start slapback."


def test_a_setlist_playing_lights_the_well_and_names_itself_on_the_legend(blank):
    got = rigjs(blank, """
      const s = (h, o) => R.deskSong(h, o);
      return {
        playing: s(arg.band, {control: 'C'}), pending: s(arg.band, {pending: true}),
        unread: s(arg.unread, {}), up: s(arg.up, {}), down: s(arg.down, {}), silent: s(null, {}),
        legends: R.DESK_SONG_LEGENDS,
      };""", {"band": band_health(2),
             "unread": band_health(1, count=None, title=None, rig=None, nxt=None, back=None, problem="x cannot be read"),
             "up": health("electric_board"), "down": health()})
    leave = ("Playing the setlist friday-crown. To leave it, press here, then Leave: electric_board stays up, and C "
             "goes back to stepping through every rig.")
    for name in ("playing", "pending"):
        v = got[name]
        assert (v["playing"], v["legend"], v["leave"]) == (True, "Setlist", leave), name
    # A setlist that cannot be read is still the one playing, and Leave still leaves it.
    v = got["unread"]
    assert (v["playing"], v["legend"], v["leave"]) == (True, "Setlist", leave.replace("electric_board", "the rig up"))
    for name in ("up", "down", "silent"):
        v = got[name]
        assert (v["playing"], v["legend"], v["leave"], v["count"]) == (False, "Song", "", "No setlist"), name
    assert got["legends"] == {"playing": "Setlist", "none": "Song"}
    # The words that were there stay: only the light and the legend are new.
    assert got["playing"]["count"] == "3 / 12 · friday-crown"


# --------------------------------------------------------------------------- #
# The page: the owner's path
# --------------------------------------------------------------------------- #

@pytest.fixture
def pedals_served():
    with Served(save=True, pedals=True) as s:
        rigs = s.save.root / "config" / "rigs"
        for name in RIGS:
            (rigs / f"{name}.yaml").write_text(RIG_FILE)
        (s.save.root / "config" / "setlists").mkdir(parents=True)
        (s.save.root / "config" / "setlists" / "test.yaml").write_text(TEST)
        yield s


def file_songs(s):
    return [x["rig"] for x in yaml.safe_load((s.save.root / "config" / "setlists" / "test.yaml").read_text())["songs"]]


def press_c(p, s, want):
    """Pedal C, as the FBV sends it, and the song it lands on. Pressed once
    the agent is free and its listener bound again after the last change
    (a press before that is dropped or waits, which is not what is tested)."""
    expect(p.locator(".desk-next")).not_to_have_attribute("aria-disabled", "true")
    until(lambda: agent_client.ask(s.url, "GET", "/health")[1]["agent"]["midi"]["state"] == "listening")
    s.pedals.press("c")
    until(lambda: s.save.state.get("config_name") == want)
    settled(p)


def polled_afresh(p):
    """The page's /health asked, and answered, after this: a press made on
    what an older poll said (the agent busy with what was just asked of it)
    is dropped by the desk, which is not what is tested here."""
    for _ in range(2):
        with p.expect_response(lambda r: r.url.endswith("/health"), timeout=10000):
            pass


def test_a_stop_and_a_start_play_on_in_the_setlist_and_c_keeps_to_its_songs(browser, pedals_served):
    """The evening's sequence, from its play log: the setlist moved on by C
    to its third song, chorus-wide; pedals assigned on it; Stop, then
    Start of chorus-wide. Start used to send `POST /rig/up` with the name
    alone, the run came up following no setlist, and C went to chorus and
    then clean-delay. Now Start plays on in the setlist at its third song,
    and C keeps to its songs."""
    s = pedals_served
    page = lib_page(browser, s)
    p = page.page
    ups = []
    p.on("request", lambda r: ups.append(r.post_data_json) if r.method == "POST" and r.url.endswith("/rig/up") else None)
    # Playing the setlist, moved on by C to song 3.
    s.save.keep_setlist(("test", 0))
    expect(p.locator(".desk-song-count")).to_have_text("1 / 4 · test")
    press_c(p, s, "clean")
    press_c(p, s, "chorus-wide")
    assert s.save.state["setlist"] == {"name": "test", "song": 2}
    expect(p.locator(".desk-song-count")).to_have_text("3 / 4 · test")
    # An edit of the song's rig: a pedal assigned, as the log has five.
    status, _ = agent_client.ask(s.url, "POST", "/rig/midi/assign", {"control": "a", "bypass": "board/overdrive"})
    assert status == 200
    polled_afresh(p)
    # The desk's restart: Stop, Sure?, then Start.
    power = p.locator(".desk-power")
    power.click()
    expect(power).to_have_text("Sure?")
    power.click()
    expect(power).to_have_text("Start")
    expect(p.locator(".desk-song-count")).to_have_text("No setlist")
    expect(power).to_have_attribute("title", re.compile(r"It plays on in the setlist test, at song 3,"))
    power.click()
    expect(p.locator(".desk-rig-word")).to_have_text(re.compile(r"^Up "))
    assert ups == [{"config_name": "chorus-wide", "rig": True, "setlist": "test", "song": 2}]
    expect(p.locator(".desk-song-count")).to_have_text("3 / 4 · test")
    # C goes on through the setlist's songs, round from the last to the
    # first, and never to chorus or clean-delay, which are not among them.
    for want in ("fuzz-lead", "electric_board", "clean", "chorus-wide"):
        press_c(p, s, want)
        assert s.save.state["config_name"] in SONGS
    assert s.save.state["setlist"] == {"name": "test", "song": 2}
    assert file_songs(s) == SONGS, "the setlist's file is never written by a song change or a start"
    page.close()


def test_a_start_after_a_leave_follows_no_setlist(browser, pedals_served):
    """Left on purpose, the setlist is not played on in by the next Start."""
    s = pedals_served
    page = lib_page(browser, s)
    p = page.page
    ups = []
    p.on("request", lambda r: ups.append(r.post_data_json) if r.method == "POST" and r.url.endswith("/rig/up") else None)
    s.save.keep_setlist(("test", 0))
    expect(p.locator(".desk-song-count")).to_have_text("1 / 4 · test")
    s.save.keep_setlist(None)  # a Leave, from another page
    expect(p.locator(".desk-song-count")).to_have_text("No setlist")
    power = p.locator(".desk-power")
    power.click()
    power.click()
    expect(power).to_have_text("Start")
    expect(power).not_to_have_attribute("title", re.compile(r"setlist"))
    power.click()
    expect(p.locator(".desk-rig-word")).to_have_text(re.compile(r"^Up "))
    assert ups == [{"config_name": "electric_board", "rig": True}]
    expect(p.locator(".desk-song-count")).to_have_text("No setlist")
    page.close()


ACCENT = "rgb(245, 165, 36)"
SIZES = [pytest.param((1280, 800), id="1280"), pytest.param((390, 844), id="390")]
PLATE = [".desk-song", ".desk-song .desk-legend", ".desk-song-well", ".desk-song-count", ".desk-song-now",
         ".desk-song-next", ".desk-next", ".desk-back"]


def held_boxes(p):
    """Every part of the Song plate where it is; the legend by its place
    and height alone, since its word is what changes."""
    out = []
    for sel in PLATE:
        b = box(p.locator(sel))
        out.append((sel, b["x"], b["y"], b["height"]) if "legend" in sel else (sel, b))
    return out


@pytest.mark.parametrize("size", SIZES)
def test_the_song_plate_says_setlist_while_one_plays_and_leave_is_a_press_away(browser, size):
    """Laptop and phone: the well lit amber and the legend "Setlist" while
    friday-crown plays, "Song" and unlit with none, nothing of the plate
    moved between the two; and from the plate, in Play, the well opens the
    setlist playing, whose Leave leaves it."""
    s = setlist_served()
    try:
        s.save.keep_setlist(("friday-crown", 2))
        page = song_page(browser, s, size)
        p = page.page
        well, legend = p.locator(".desk-song-well"), p.locator(".desk-song .desk-legend")
        expect(p.locator(".desk-song-count")).to_have_text("3 / 12 · friday-crown")
        expect(legend).to_have_text("Setlist")
        expect(well).to_have_attribute("data-playing", "true")
        expect(well).to_have_attribute("title", re.compile(r"Playing the setlist friday-crown\. To leave it, press here, then Leave"))
        assert well.evaluate("(el) => getComputedStyle(el).borderTopColor") == ACCENT
        assert p.locator(".desk-song-count").evaluate("(el) => getComputedStyle(el).color") == ACCENT
        playing_boxes = held_boxes(p)
        s.save.keep_setlist(None)
        expect(p.locator(".desk-song-count")).to_have_text("No setlist")
        expect(legend).to_have_text("Song")
        expect(well).to_have_attribute("data-playing", "false")
        assert well.evaluate("(el) => getComputedStyle(el).borderTopColor") != ACCENT
        assert held_boxes(p) == playing_boxes, "only words and lights change"
        # Leave from the plate: the well, then Leave, in Play.
        s.save.keep_setlist(("friday-crown", 2))
        expect(legend).to_have_text("Setlist")
        expect(p.locator(".desk-play")).to_have_attribute("aria-pressed", "true")
        well.click()
        leave = p.locator('#desk-panel [data-key="s:leave"]')
        expect(leave).to_have_text("Leave")
        expect(leave).not_to_have_attribute("aria-disabled", "true")
        leave.click()
        until(lambda: s.save.state.get("setlist") is None)
        expect(legend).to_have_text("Song")
        expect(well).to_have_attribute("data-playing", "false")
        page.close()
    finally:
        s.close()
