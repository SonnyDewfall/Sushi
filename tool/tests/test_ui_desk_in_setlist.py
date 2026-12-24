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
agent keeps the setlist a rig was playing when it stopped, and a later
start of that rig that asks for none plays on in it at that song, whoever
sends it (test_agent_setlist_kept.py). The page sends the rig's name alone,
as a phone does, says on Start where it will play on (`R.deskStartResume`,
from /health's `rig.kept_setlist`) and, after it, that it did
(`R.lifecycleOutcome`); Leave, on the Setlists tab, is live for the setlist
kept while the rig is down, and drops it.

The first. While a setlist plays the Song plate's well is lit and its
legend says "Setlist" (`R.deskSong`'s `playing` and `legend`), and its
title says how to leave: the well opens the Setlists tab, whose Leave is
live in Play. Only words and lights change: nothing moves.

First rig.js's decisions, imported into a bare page; then the page in
Chromium against a real agent over the stand-in rig (`ui_fake`, whose `up`
now follows only the setlist it is asked for, as `up` does), with the
agent's real MIDI listener on a stand-in FBV for C. The stand-in's `down`
clears the state file's setlist, as `rig.down` clears the file.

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
from test_ui_desk_library import lib_page, open_tab  # noqa: E402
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

def kept_health(rig, name, song, title=None, refusal=None):
    """No rig up, and the setlist the agent kept for `rig` when it stopped;
    `refusal`, why a Start will not play on in it."""
    return {"ok": True, "body": {"rig": {"running": False, "kept_setlist": {"rig": rig, "name": name, "song": song,
                                                                              "title": title, "refusal": refusal}}}}


REFUSAL = "song 3 of test is fuzz-lead now, not clean"


def test_start_says_where_the_agent_will_play_on_and_sends_no_setlist(blank):
    """The agent keeps the setlist and plays on in it (test_agent_setlist_kept.py):
    the page only says so, from /health, and its Start names no setlist."""
    got = rigjs(blank, """
      const r = R.deskStartResume;
      const key = (h) => R.deskPowerKey(h, {last: 'clean', rigs: arg.rigs});
      const rows = R.deskRigRows(arg.kept, arg.rigs).rows;
      return {
        resume: r(arg.kept, 'clean'), other: r(arg.kept, 'slapback'), none: r(arg.down, 'clean'),
        silent: r(arg.silent, 'clean'), asking: r(null, 'clean'), running: r(arg.running, 'clean'),
        bad: [{rig: 'clean', name: 7, song: 0}, {rig: 'clean', name: 'test', song: 1.5}, 'test']
          .map((k) => r({ok: true, body: {rig: {running: false, kept_setlist: k}}}, 'clean')),
        call: R.lifecycleCall('start', 'clean'),
        key: key(arg.kept), keyNone: key(arg.down), refused: r(arg.refused, 'clean'), keyRefused: key(arg.refused),
        rowClean: rows.find((x) => x.name === 'clean').go.title, rowOther: rows.find((x) => x.name === 'slapback').go.title,
        stored: R.DESK_LAST_SETLIST_KEY === undefined && R.deskSetlistKept === undefined,
      };""", {"kept": kept_health("clean", "test", 2, "clean"), "down": health(), "silent": health(ok=False),
             "refused": kept_health("clean", "test", 2, None, REFUSAL),
             "running": {"ok": True, "body": {"rig": {"running": True, "config_name": "clean",
                                                      "kept_setlist": {"rig": "clean", "name": "test", "song": 2}}}},
             "rigs": {"ok": True, "body": {"rigs": ["clean", "slapback"]}}})
    assert got["resume"] == {"setlist": "test", "song": 2, "title": "clean", "refusal": None}
    for name in ("other", "none", "silent", "asking", "running"):
        assert got[name] is None, name
    assert got["bad"] == [None] * 3
    # The start names the rig alone, as a phone's or the CLI's does.
    assert got["call"] == {"path": "/rig/up", "json": {"config_name": "clean", "rig": True}}
    k = got["key"]
    assert (k["op"], k["name"], k["label"], k["tone"]) == ("start", "clean", "Start", "go"), "the word stays Start"
    assert k["resume"] == {"setlist": "test", "song": 2, "title": "clean", "refusal": None}
    assert k["title"] == ("Start clean, the last rig up, which stopped in the setlist test. It plays on in the setlist "
                          "test, at song 3, where it was when the rig stopped: Leave, on the Setlists tab, starts it "
                          "following none. For another, press the rig's name.")
    assert got["keyNone"]["resume"] is None
    # One the agent will not play on in (the record's review): Start says
    # so and why, and promises nothing.
    assert got["refused"] == {"setlist": "test", "song": 2, "title": None, "refusal": REFUSAL}
    assert got["keyRefused"]["title"] == (
        "Start clean, the last rig up in this browser. It won't play on in the setlist test, where it was at song 3 "
        f"when it stopped: {REFUSAL}. It starts following none. For another, press the rig's name.")
    assert "plays on" not in got["keyRefused"]["title"]
    assert got["keyNone"]["title"] == "Start clean, the last rig up in this browser. For another, press the rig's name."
    assert got["rowClean"].startswith("Start clean. It plays on in the setlist test, at song 3,")
    assert got["rowOther"] == "Start slapback."
    assert got["stored"], "no copy of the setlist is kept in the browser"


def test_start_is_the_rig_the_setlist_was_kept_for_whatever_this_browser_last_had(blank):
    """The review of #318: a phone whose own last rig was another showed
    nothing of the setlist kept, and its Start started its own rig, which
    dropped the record without a word. While a setlist is kept, Start (and
    the Song plate) is the rig it was kept for, where config/rigs/ lists it."""
    got = rigjs(blank, """
      const listed = {ok: true, body: {rigs: ['clean', 'slapback']}};
      return {
        start: R.deskStartRig(arg.kept, 'slapback', listed), unread: R.deskStartRig(arg.kept, 'slapback', null),
        gone: R.deskStartRig(arg.kept, 'slapback', {ok: true, body: {rigs: ['slapback']}}),
        none: R.deskStartRig(arg.down, 'slapback', listed), junk: R.deskStartRig(arg.junk, 'slapback', listed),
        refused: R.deskStartRig(arg.refused, 'slapback', listed), refusedNoOwn: R.deskStartRig(arg.refused, null, listed),
        key: R.deskPowerKey(arg.kept, {last: 'slapback', rigs: listed}),
        own: R.deskPowerKey(arg.down, {last: 'slapback', rigs: listed}),
      };""", {"kept": kept_health("clean", "test", 2, "clean"), "down": health(),
             "junk": kept_health("../x", "test", 2, "clean"),
             "refused": kept_health("clean", "test", 2, None, REFUSAL)})
    assert got["start"] == {"name": "clean", "kept": True} and got["unread"] == {"name": "clean", "kept": True}
    for name in ("gone", "none", "junk", "refused"):
        assert got[name] == {"name": "slapback", "kept": False}, name
    # A record that will not be played on in (the re-review of #318): no
    # reason to prefer its rig over this browser's own; with none, its rig.
    assert got["refusedNoOwn"] == {"name": "clean", "kept": True}
    k = got["key"]
    assert (k["op"], k["name"]) == ("start", "clean") and k["resume"]["setlist"] == "test"
    assert k["title"].startswith("Start clean, the last rig up, which stopped in the setlist test. It plays on")
    assert (got["own"]["name"], got["own"]["title"]) == (
        "slapback", "Start slapback, the last rig up in this browser. For another, press the rig's name.")


def test_the_start_says_it_played_on_or_why_not(blank):
    got = rigjs(blank, """
      const o = (body) => R.lifecycleOutcome('start', 'chorus-wide', {ok: true, body});
      return {resumed: o({resumed: {name: 'test', song: 2, title: 'chorus-wide', said: 'plays on in setlist test, song 3'}}),
              not: o({not_resumed: 'chorus-wide started following no setlist: it was playing test at song 3 when it '
                     + 'stopped, and song 3 of test is fuzz-lead now, not chorus-wide'}),
              stop: o({not_resumed: 'x started following no setlist: the setlist test cannot be read: bad.'}),
              plain: o({})};""")
    assert got["resumed"] == {"ok": True, "title": "Plays on in setlist test, song 3",
                              "text": "Started chorus-wide: it plays on in the setlist test, song 3 (chorus-wide), "
                                      "where it was when the rig stopped."}
    assert got["not"] == {"ok": True, "title": "Started chorus-wide · no setlist",
                          "text": "Started chorus-wide. chorus-wide started following no setlist: it was playing test "
                                  "at song 3 when it stopped, and song 3 of test is fuzz-lead now, not chorus-wide."}
    assert got["plain"] == {"ok": True, "title": "Started chorus-wide", "text": "Started chorus-wide."}
    # A reason that ends with a full stop is not given a second (the record's review).
    assert got["stop"]["text"] == "Started chorus-wide. x started following no setlist: the setlist test cannot be read: bad."


def test_leave_is_live_for_the_setlist_kept_while_no_rig_is_up(blank):
    got = rigjs(blank, """
      const k = (o) => R.deskSetlistKeys({open: 'test', ...o}).leave;
      return {kept: k({kept: {rig: 'chorus-wide', name: 'test', song: 2}}), none: k({}),
              refused: k({kept: {rig: 'chorus-wide', name: 'test', song: 2, refusal: 'it stopped 13 h ago.'}}),
              left: [R.setlistLeftSays({name: 'test', song: 2}, arg.up), R.setlistLeftSays({name: 'test', song: 2}, arg.down),
                     R.setlistLeftSays(null, arg.down)],
              playing: k({playing: {name: 'test', song: 2}, kept: {rig: 'x', name: 'other', song: 0}})};""",
                 {"up": health("chorus-wide"), "down": health()})
    assert got["kept"]["label"] == "Leave" and not got["kept"]["off"]
    assert got["kept"]["title"] == ("Leave test: chorus-wide was playing it at song 3 when it stopped, and its next "
                                    "Start follows no setlist.")
    assert got["none"]["off"]["text"] == "Not playing"
    assert got["playing"]["title"].startswith("Leave test: the rig up stays up")
    assert got["refused"]["title"] == ("Leave test: chorus-wide was playing it at song 3 when it stopped, and its next "
                                       "Start follows no setlist. It won't play on in it anyway: it stopped 13 h ago.")
    # What Leave said after: with the rig down, no rig "stays up" (the record's review).
    assert got["left"] == [
        "test is no longer followed: chorus-wide stays up, and C steps through every rig again.",
        "test is no longer kept: the next Start follows no setlist.",
        "No setlist was playing."]


def test_a_setlist_playing_lights_the_well_and_names_itself_on_the_legend(blank):
    got = rigjs(blank, """
      const s = (h, o) => R.deskSong(h, o);
      return {
        playing: s(arg.band, {control: 'C'}), pending: s(arg.band, {pending: true}),
        unread: s(arg.unread, {}), up: s(arg.up, {}), down: s(arg.down, {}), silent: s(null, {}),
        kept: s(arg.kept, {start: 'clean'}), keptOther: s(arg.kept, {start: 'slapback'}), keptNone: s(arg.kept, {}),
        refused: s(arg.refused, {start: 'clean'}),
        legends: R.DESK_SONG_LEGENDS,
      };""", {"band": band_health(2),
             "unread": band_health(1, count=None, title=None, rig=None, nxt=None, back=None, problem="x cannot be read"),
             "up": health("electric_board"), "down": health(), "kept": kept_health("clean", "test", 2, "clean"),
             "refused": kept_health("clean", "test", 2, None, REFUSAL)})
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
    # With no rig up and a setlist kept for the rig Start starts (the
    # record's review): said, unlit, since nothing plays yet.
    v = got["kept"]
    assert (v["playing"], v["legend"], v["leave"], v["count"]) == (False, "Song", "", "Setlist test · song 3 at Start")
    assert v["title"] == ("No rig is up. Start plays on in the setlist test at song 3 (clean), where clean was when "
                          "it stopped.")
    assert v["key"]["held"]["text"] == "Rig down"
    for name in ("keptOther", "keptNone"):
        assert got[name]["count"] == "No setlist", name
    v = got["refused"]
    assert v["count"] == "No setlist" and v["title"] == (
        f"No rig is up: start one, then play a setlist. Start won't play on in the setlist test: {REFUSAL}.")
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
    expect(p.locator(".desk-song-count")).to_have_text("Setlist test · song 3 at Start")
    expect(power).to_have_attribute("title", re.compile(r"It plays on in the setlist test, at song 3,"))
    power.click()
    expect(p.locator(".desk-rig-word")).to_have_text(re.compile(r"^Up "))
    # The rig's name alone, as a phone sends it: the agent plays on.
    assert ups == [{"config_name": "chorus-wide", "rig": True}]
    expect(p.locator(".desk-song-count")).to_have_text("3 / 4 · test")
    expect(p.locator(".desk-msg-text")).to_have_text("Plays on in setlist test, song 3")
    assert s.save.kept is None
    # C goes on through the setlist's songs, round from the last to the
    # first, and never to chorus or clean-delay, which are not among them.
    for want in ("fuzz-lead", "electric_board", "clean", "chorus-wide"):
        press_c(p, s, want)
        assert s.save.state["config_name"] in SONGS
    assert s.save.state["setlist"] == {"name": "test", "song": 2}
    assert file_songs(s) == SONGS, "the setlist's file is never written by a song change or a start"
    page.close()


def test_a_start_after_a_leave_follows_no_setlist(browser, pedals_served):
    """Left on purpose, the setlist is not played on in by the next Start:
    left while the rig was up, or, with the rig stopped, by Leave on the
    Setlists tab, which is live for the setlist the agent kept."""
    s = pedals_served
    page = lib_page(browser, s)
    p = page.page
    power = p.locator(".desk-power")

    def stop():
        power.click()
        expect(power).to_have_text("Sure?")
        power.click()
        expect(power).to_have_text("Start")

    s.save.keep_setlist(("test", 0))
    expect(p.locator(".desk-song-count")).to_have_text("1 / 4 · test")
    s.save.keep_setlist(None)  # a Leave, from another page
    expect(p.locator(".desk-song-count")).to_have_text("No setlist")
    stop()
    expect(power).not_to_have_attribute("title", re.compile(r"setlist"))
    assert s.save.kept is None
    power.click()
    expect(p.locator(".desk-rig-word")).to_have_text(re.compile(r"^Up "))
    expect(p.locator(".desk-song-count")).to_have_text("No setlist")
    # Stopped while playing it, then Leave with the rig down.
    s.save.keep_setlist(("test", 0))
    expect(p.locator(".desk-song-count")).to_have_text("1 / 4 · test")
    polled_afresh(p)
    stop()
    assert {k: s.save.kept[k] for k in ("rig", "name", "song")} == {"rig": "electric_board", "name": "test", "song": 0}
    expect(p.locator(".desk-song-count")).to_have_text("Setlist test · song 1 at Start")
    expect(power).to_have_attribute("title", re.compile(r"It plays on in the setlist test, at song 1,"))
    open_tab(p, "song", "setlists")
    leave = p.locator('#desk-panel [data-key="s:leave"]')
    expect(leave).to_have_attribute("title", re.compile(r"^Leave test: electric_board was playing it at song 1"))
    leave.click()
    until(lambda: s.save.kept is None)
    expect(power).not_to_have_attribute("title", re.compile(r"setlist"))
    expect(p.locator(".desk-song-count")).to_have_text("No setlist")
    power.click()
    expect(p.locator(".desk-rig-word")).to_have_text(re.compile(r"^Up "))
    expect(p.locator(".desk-song-count")).to_have_text("No setlist")
    page.close()


def test_a_phone_whose_last_rig_was_another_starts_the_rig_the_setlist_was_kept_for(browser, pedals_served):
    """The review of #318, from a second device: the setlist was kept for
    chorus-wide, stopped from elsewhere; this browser's own last rig is
    clean. The plate names chorus-wide, the Song plate says where Start
    plays on, and Start starts chorus-wide, playing on."""
    from test_ui_desk_rig import down_page

    s = pedals_served
    s.save.keep_setlist(("test", 0))
    for _ in range(2):
        assert agent_client.ask(s.url, "POST", "/rig/setlist/next", {})[0] == 200
    assert agent_client.ask(s.url, "POST", "/rig/down", {})[0] == 200
    assert s.save.kept["rig"] == "chorus-wide"
    page = down_page(browser, s, last="clean")
    p = page.page
    ups = []
    p.on("request", lambda r: ups.append(r.post_data_json) if r.method == "POST" and r.url.endswith("/rig/up") else None)
    power = p.locator(".desk-power")
    expect(p.locator(".desk-rig-name")).to_have_text("chorus-wide")
    expect(p.locator(".desk-song-count")).to_have_text("Setlist test · song 3 at Start")
    expect(power).to_have_attribute("title", re.compile(r"^Start chorus-wide, the last rig up, which stopped in the setlist test\."))
    power.click()
    expect(p.locator(".desk-rig-word")).to_have_text(re.compile(r"^Up "))
    assert ups == [{"config_name": "chorus-wide", "rig": True}]
    expect(p.locator(".desk-song-count")).to_have_text("3 / 4 · test")
    assert s.save.kept is None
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
