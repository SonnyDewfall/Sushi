"""The desk's left column (`#desk`, the UI plan of 2 Dec 2026, its pull
request 8): Tuner, Song and Record; the review's observations 31, 33, 34
and 35; and the owner's decision of 2 Dec that the Status plate's Record
lamp is red whenever the recorder cannot record.

Three parts, as test_ui_desk.py is laid out. First rig.js's decisions,
imported into a bare page: the Tuner plate from GET /tuner's answer
(`R.deskTuner`, over the stage's `tunerView`), the Song plate from
/health's setlist (`R.deskSong`, over the stage's `songBand`) with Next
live in Play as pedal C is, the Record plate from GET /record (`R.deskRecord`,
over the stage's `recordBar`), and the Record lamp. Then the column in
Chromium at 1280x800 against a real agent over the stand-in rig
(`ui_fake`), with a checkout, a setlist, the stand-in pedal board and a
recorder where a test needs them: the tuner following the guitar; Next
making the call pedal C makes (`POST /rig/setlist/next`, the agent's
`_song_change` "next"), with the same switch and the same song after it;
Record and Stop sending what the stage's record bar sends; neither an Undo
step; all of them in Play and in Edit; held in place with the reason in
the title where there is no setlist or no recorder, a press saying it on
the message line and sending nothing; the meters; and the focus kept on a
key while it redraws. Last, `assert_holds` with its strict defaults walks
the column through the tuner's values, a song changed by Next and by Back,
Back held at the first song, no setlist, recording on and off, no recorder, and Play and Edit, and finds nothing
moved but the needle.

Not here: the real rig, a real FBV, a real string, PipeWire, a touch
screen. The stand-in's switch is `UiLifecycle.switch_held`'s, live.
"""

from __future__ import annotations

import re

import pytest

pytest.importorskip("aiohttp")

from layout_hold import assert_holds  # noqa: E402
from test_ui import TAKE_DAY, Page, blank, browser, expect, rigjs, served  # noqa: E402,F401
from test_ui_desk import LONG_ARM_MS, desk_page, lamp, modes, until  # noqa: E402
from test_ui_song_band import SONGS, checkout  # noqa: E402
from test_ui_song_band import health as band_health  # noqa: E402
from ui_fake import Playing, Served  # noqa: E402

from sushi_rig.tuner import NOTE_NAMES  # noqa: E402

A2 = 110.0
DS3 = 440.0 * 2 ** (-18 / 12)  # D#3, the widest of the notes in the serif
FIRST = "electric_board-2026-11-12-take-01"
SECOND = "electric_board-2026-11-12-take-02"
RED = "rgb(224, 81, 75)"
IN_TUNE = "rgb(127, 178, 74)"


def cents(hz, c):
    return hz * 2 ** (c / 1200)


# --------------------------------------------------------------------------- #
# rig.js: the decisions
# --------------------------------------------------------------------------- #

def tuner(page, answer):
    return rigjs(page, "return R.deskTuner(arg);", answer)


def note(n, o, c, hz=110.0):
    return {"ok": True, "status": 200, "body": {"state": "note", "note": n, "octave": o, "cents": c, "hz": hz}}


def test_the_tuner_plate_reads_the_tuners_answer_and_always_shows(blank):
    flat = tuner(blank, note("A", 2, -14.2))
    assert {k: flat[k] for k in ("note", "octave", "cents", "word", "tone", "has")} == {
        "note": "A", "octave": "2", "cents": "−14¢", "word": "Flat", "tone": "off", "has": True}
    assert flat["needle"] == pytest.approx(35.8)
    assert flat["title"].startswith("Tuner: A2, 110.0 Hz, −14 cents")
    sharp = tuner(blank, note("C#", 3, 60))
    assert (sharp["word"], sharp["needle"], sharp["cents"]) == ("Sharp", 100, "+60¢"), "past the scale: at its end"
    tuned = tuner(blank, note("E", 2, 2.4))
    assert (tuned["word"], tuned["tone"], tuned["cents"]) == ("In tune", "in", "+2¢")
    # Nothing heard, nothing read yet, or a tuner that cannot be read: "—",
    # greyed, the needle at the centre; the plate is the same size.
    for answer in ({"ok": True, "status": 200, "body": {"state": "quiet"}}, None,
                   {"ok": True, "status": 200, "body": {"state": "unreachable", "reason": "x"}}):
        t = tuner(blank, answer)
        assert (t["note"], t["octave"], t["cents"], t["word"], t["tone"], t["needle"], t["has"]) == (
            "—", "", "—", "No note", "none", 50, False), answer
    # A rig with no tuner: said so, in the same places.
    none = tuner(blank, {"ok": True, "status": 200, "body": {"state": "no_tuner", "reason": "the running rig has no tuner"}})
    assert (none["note"], none["word"], none["tone"], none["needle"]) == ("—", "No tuner", "none", 50)
    assert "The running rig has no tuner." in none["title"]


def song(page, h, **opts):
    return rigjs(page, "return R.deskSong(arg.h, arg.opts);", {"h": h, "opts": opts})


def test_the_song_plate_is_the_band_laid_out_one_way_and_next_is_cs(blank):
    v = song(blank, band_health(2), control="C")
    assert (v["count"], v["now"], v["next"]) == ("3 / 12 · friday-crown", "electric_board", "Next · electric-delay")
    assert v["key"]["label"] == "Next" and v["key"]["held"] is None and v["key"]["busy"] is False
    assert v["key"]["title"].split("\n")[0] == "Next song. Pedal C does the same."
    assert "C goes on to song 4 of 12, electric-delay. Not an Undo step." in v["key"]["title"]
    assert v["title"] == "Song 3 of 12 of friday-crown: electric_board.", "nothing here opens the list"
    # Play or Edit: the same, one press (pedal C never asks twice).
    assert song(blank, band_health(2), control="C", locked=True) == v
    # No pedal board: no pedal named.
    assert song(blank, band_health(2))["key"]["title"].split("\n")[0] == "Next song."
    # A song change under way from this page: busy, not held.
    busy = song(blank, band_health(2), pending=True)["key"]
    assert busy["held"] is None and busy["busy"] is True and "a song change is under way" in busy["title"]


def test_with_no_setlist_the_song_plate_says_so_and_next_is_held_with_why(blank):
    up = {"ok": True, "body": {"rig": {"running": True, "config_name": "electric_board"}}}
    down = {"ok": True, "body": {"rig": {"running": False}}}
    gone = {"ok": False, "status": 0, "reason": "Failed to fetch"}
    for h, why in ((up, "No setlist is playing"), (down, "No rig is up"), (gone, "The agent is not answering"), (None, "The agent")):
        v = song(blank, h, control="C", locked=True)
        assert (v["count"], v["now"], v["next"]) == ("No setlist", "—", "Next · —"), h
        assert v["key"]["held"]["text"] == "No setlist" and v["key"]["held"]["title"].startswith(why), h
        assert v["key"]["title"].startswith("Next song. Pedal C does the same.\n" + why), h
    # No next song (every other song's rig gone), and a setlist unreadable.
    alone = song(blank, band_health(0, count=2, title="clean", rig="clean", nxt=None, back=None))
    assert alone["next"] == "Next · None" and alone["key"]["held"]["text"] == "No next song"
    bad = song(blank, band_health(1, count=None, title=None, rig=None, nxt=None, back=None, problem="x cannot be read"))
    assert (bad["now"], bad["key"]["held"]["text"]) == ("Unreadable", "Unreadable")


def test_next_and_record_are_live_in_play(blank):
    """The owner's: Next and Record are performance controls. Next makes
    pedal C's call, which never asks a second press, so it has none either;
    nor does picking a song now, even one that switches rig (the owner,
    3 Dec 2026; this asserted "second" for it until then)."""
    got = rigjs(blank, """return [R.playRule('next'), R.playHeld(true, 'next'),
        R.playRule('record'), R.playHeld(true, 'record'), R.playRule('song'), R.playHeld(true, 'song')];""")
    assert got == ["live", None, "live", None, "live", None]


def record(page, h, answer, **opts):
    return rigjs(page, "return R.deskRecord(arg.h, arg.a, arg.opts);", {"h": h, "a": answer, "opts": opts})


UP = {"ok": True, "status": 200, "body": {"rig": {"running": True, "config_name": "electric_board"}, "agent": {}}}
STEMS = [{"file": f} for f in ("board.wav", "board-dry.wav", "vocal.wav", "vocal-dry.wav", "master.wav")]
SPACE = {"free_bytes": 400e9, "bytes_per_second": 2_400_000, "seconds_left": 41 * 3600 + 10, "dir": "/takes"}


def rec(body):
    return {"ok": True, "status": 200, "body": body}


def test_the_record_plate_says_its_state_once_and_its_key_is_record_or_stop(blank):
    idle = record(blank, UP, rec({"state": "idle", "stems": STEMS, "default_name": FIRST, "space": SPACE}))
    assert (idle["state"], idle["word"], idle["tone"], idle["recording"]) == ("idle", "Ready · take 01", "", False)
    assert idle["foot"] == "5 stems · 41 h left" and idle["footTone"] == ""
    assert idle["key"] == {"label": "Record", "op": "start", "lit": False, "held": None, "busy": False,
                           "title": f"Record a take, {FIRST}."}
    running = record(blank, UP, rec({"state": "recording", "name": SECOND, "stems": STEMS, "space": SPACE}))
    assert (running["word"], running["tone"], running["recording"]) == ("Recording · take 02", "rec", True)
    # The take's Stop: in the sans, its detail in its title, never the rig's.
    assert running["key"] == {"label": "Stop", "op": "stop", "lit": True, "held": None, "busy": False,
                              "title": f"Stop the take, {SECOND}. Nothing is lost."}
    named = record(blank, UP, rec({"state": "recording", "name": "riff-idea", "stems": STEMS}))
    assert named["word"] == "Recording · riff-idea" and named["foot"] == "5 stems"
    starting = record(blank, UP, rec({"state": "idle", "stems": STEMS, "default_name": FIRST}), pending="start")
    # The key keeps its one word, which fits its 84 px; the well says the rest.
    assert (starting["word"], starting["key"]["label"], starting["key"]["busy"]) == ("Starting…", "Record", True)
    assert starting["key"]["title"] == "Starting the take…"
    stopping = record(blank, UP, rec({"state": "recording", "name": FIRST, "stems": STEMS, "doing": "stopping"}))
    assert (stopping["word"], stopping["key"]["label"], stopping["key"]["busy"]) == ("Stopping…", "Stop", True)
    assert stopping["key"]["title"] == f"Stopping the take, {FIRST}…"
    # In Play, the same.
    assert record(blank, UP, rec({"state": "idle", "stems": STEMS, "default_name": FIRST, "space": SPACE}), locked=True) == idle


def test_where_nothing_can_be_recorded_the_well_says_it_once_and_the_key_is_held_with_why(blank):
    """The review's observation 35: "Recording is off" and "this run has no
    recorder" said the same thing twice. One short state in the well; the
    reason in the titles; Record held in its place with that reason."""
    def unavailable(code, reason="why (test)"):
        return rec({"state": "unavailable", "reason": reason, **({"code": code} if code else {})})
    cases = {
        "no recorder": (UP, unavailable("no_recorder", "this run has no recorder: it was started before"), "No recorder", "bad"),
        "slow": (UP, unavailable("recorder_timeout"), "Not answering", "bad"),
        "v1": (UP, unavailable("v1"), "Old run", "bad"),
        "no plan": (UP, unavailable(None), "Can't record", "bad"),
        "refused": (UP, {"ok": False, "status": 502, "reason": "bad gateway"}, "Not answering", "bad"),
        "not read": (UP, None, "Asking", ""),
        "no rig": ({"ok": True, "body": {"rig": {"running": False}, "agent": {}}}, None, "No rig", ""),
        "busy": ({"ok": True, "body": {"rig": {"running": True}, "agent": {"busy": "switch"}}}, None, "Waiting", ""),
        "agent gone": ({"ok": False, "status": 0, "reason": "x"}, None, "Off", ""),
    }
    for name, (h, answer, word, tone) in cases.items():
        v = record(blank, h, answer)
        assert (v["word"], v["tone"], v["foot"], v["recording"]) == (word, tone, "", False), name
        k = v["key"]
        assert (k["label"], k["op"], k["lit"]) == ("Record", None, False), name
        assert k["held"] == {"text": word, "title": v["title"]}, name
        assert k["title"] == f"Record: {v['title']}", name
        assert len(word.split()) <= 2, name
    # The reason is the agent's, whole, once in the well's title and once in the key's.
    gone = record(blank, *cases["no recorder"][:2])
    assert gone["title"] == "this run has no recorder: it was started before"
    assert gone["key"]["title"] == "Record: this run has no recorder: it was started before"


def test_a_takes_short_name(blank):
    got = rigjs(blank, "return [R.takeShort(arg[0]), R.takeShort(arg[1]), R.takeShort(''), R.takeShort(null)];",
                [SECOND, "riff-idea"])
    assert got == ["take 02", "riff-idea", None, None]


def test_after_a_stop_the_recorder_is_ready_until_get_record_says_more(blank):
    """A stop the agent accepted leaves the bar ready, its stems, space and
    names as last read, the take stopped among the names: never "Asking"
    (unknown) until the next GET /record."""
    was = rec({"state": "recording", "name": FIRST, "elapsed": 12.5, "started_at": "x", "stems": STEMS,
               "space": SPACE, "names": ["older"], "said": f"recording {FIRST}"})
    stopped = {"ok": True, "status": 200, "body": {"ok": True, "name": FIRST, "folder": "/takes/x", "seconds": 12.5}}
    after = rigjs(blank, "return R.recordStopped(arg[0], arg[1]);", [was, stopped])
    assert after == rec({"state": "idle", "stems": STEMS, "space": SPACE, "names": ["older", FIRST]})
    v = record(blank, UP, after)
    assert (v["word"], v["key"]["label"], v["key"]["op"], v["key"]["held"], v["key"]["busy"]) == (
        "Ready", "Record", "start", None, False)
    assert v["foot"] == "5 stems · 41 h left"
    # Refused: what was read stands.
    refused = {"ok": False, "status": 409, "reason": "not recording", "body": {"ok": False}}
    assert rigjs(blank, "return R.recordStopped(arg[0], arg[1]);", [was, refused]) == was
    # Nothing read before: ready all the same.
    assert rigjs(blank, "return R.recordStopped(null, arg);", stopped)["body"] == {"state": "idle", "names": [FIRST]}


def test_next_waits_while_the_agent_is_busy(blank):
    h = band_health(2)
    h["body"]["agent"] = {"busy": "switch"}
    v = song(blank, h, control="C")
    assert (v["count"], v["now"], v["next"]) == ("3 / 12 · friday-crown", "electric_board", "Next · electric-delay")
    assert v["key"]["held"] == {"text": "Waiting", "title": "switch is running: Next waits for it."}
    assert v["key"]["busy"] is False
    # This page's own song change under way: busy, not held.
    assert song(blank, h, pending=True)["key"]["busy"] is True


def test_the_record_lamp_is_red_whenever_the_recorder_cannot_record(blank):
    """The owner's decision of 2 Dec: red when the recorder cannot record,
    an old run's (v1, the retired panel's) included, which was dark; dark
    only with no rig to record, and before GET /record is read."""
    h = {"ok": True, "status": 200, "body": {"rig": {"running": True, "config_name": "electric_board", "children": {}},
                                             "agent": {}}}
    out = rigjs(blank, """return arg.answers.map((a) => R.deskLamps(arg.h, {ok: true, status: 200, body: {}}, a)
        .find((l) => l.key === 'record')).map((l) => [l.state, l.word]);""",
                {"h": h, "answers": [rec({"state": "unavailable", "code": c, "reason": "r"}) for c in
                                     ("v1", "panel", "no_recorder", "recorder_timeout", "no_rig")]
                 + [rec({"state": "unavailable", "reason": "r"}), rec({"state": "idle"}), None]})
    assert out == [["bad", "old run"], ["bad", "old run"], ["bad", "no recorder"], ["bad", "not answering"],
                   ["off", "off"], ["bad", "can't record"], ["ok", "ready"], ["off", "not read"]]


NO_ROOM = "OSError: [Errno 28] No space left on device"


def test_a_take_that_stopped_writing_or_is_losing_audio_says_so_red_and_lights_the_record_lamp(blank):
    """#344's page half: GET /record's recording answer carries the take's
    `error` (null while its writer writes) and `lost_frames` so far. A take
    that stopped writing says so in the well, red, where "Recording" was,
    and that it loses what it captures until it is stopped; frames lost
    while it still writes, with how long that is. The key stays Stop, and
    the Record lamp is red."""
    def running(**trouble):
        return rec({"state": "recording", "name": SECOND, "stems": STEMS, "space": SPACE, "rate": 48000, **trouble})

    full = record(blank, UP, running(error=NO_ROOM, lost_frames=96000))
    assert (full["word"], full["tone"], full["recording"]) == ("Not writing · take 02", "bad", True)
    assert full["title"].endswith(f"\n{SECOND} stopped writing: {NO_ROOM}. 96000 frames (2 s) lost so far. It is "
                                  "still running and loses what it captures until it is stopped: press Stop."), full
    assert (full["key"]["label"], full["key"]["op"], full["key"]["lit"]) == ("Stop", "stop", True)
    behind = record(blank, UP, running(error=None, lost_frames=480))
    assert (behind["word"], behind["tone"]) == ("Audio lost · take 02", "bad")
    assert f"{SECOND} is losing audio: 480 frames (10 ms) lost so far." in behind["title"]
    for fine in ({"error": None, "lost_frames": 0}, {"error": None, "lost_frames": None}, {}):
        ok = record(blank, UP, running(**fine))
        assert (ok["word"], ok["tone"]) == ("Recording · take 02", "rec"), fine
    lamp = rigjs(blank, """return arg.answers.map((a) => R.deskLamps(arg.h, {ok: true, status: 200, body: {}}, a)
        .find((l) => l.key === 'record')).map((l) => [l.state, l.word]);""",
                 {"h": UP, "answers": [running(error=NO_ROOM, lost_frames=96000), running(error=None, lost_frames=480),
                                       running(error=None, lost_frames=0)]})
    assert lamp == [["bad", "not writing"], ["bad", "audio lost"], ["ok", "recording"]]


SHORT = ("only 42 s of takes fit in /takes (100800000 bytes free, 2400000 bytes a second): a take needs room for at "
         "least 60 s; free some space there first")


def test_a_record_refused_for_want_of_room_says_disk_full_and_the_seconds_that_fit(blank):
    """#344's page half: a RECORD with under a minute of room is refused,
    409 `space`, with the seconds that would fit in the agent's words. The
    line (a result's title alone) says the cause; the seconds that fit are
    its text, the whole sentence the detail."""
    out = rigjs(blank, """return [
        R.recordOutcome('start', {ok: false, status: 409, code: 'space', reason: arg, body: {}}),
        R.recordOutcome('start', {ok: false, status: 409, code: 'space', reason: 'room is short', body: {}}),
        R.recordOutcome('start', {ok: false, status: 409, code: 'recording', reason: 'already recording x', body: {}})];""",
                SHORT)
    assert out == [{"ok": False, "title": "Disk full · not recording", "text": "Only 42 s of takes fit", "reason": SHORT,
                    "code": "space"},
                   {"ok": False, "title": "Disk full · not recording", "text": None, "reason": "room is short", "code": "space"},
                   {"ok": False, "title": "Not recording", "reason": "already recording x", "code": "recording"}]


# --------------------------------------------------------------------------- #
# The column, in Chromium
# --------------------------------------------------------------------------- #

def left_page(browser, s, unlocked=False):
    """`#desk` over `s`, its left column drawn: the Song plate's count and
    the Record plate's state read from the agent, not their blanks."""
    page = desk_page(browser, s, unlocked=unlocked, unlock_ms=LONG_ARM_MS)
    p = page.page
    expect(p.locator(".desk-song-count")).not_to_have_text("")
    expect(p.locator(".desk-rec-state")).not_to_have_text(re.compile(r"^(|Asking)$"))
    return page


def box(locator):
    b = locator.bounding_box()
    return {k: round(v, 1) for k, v in b.items()}


def setlist_served(**more):
    s = Served(save=True, **more)
    s.__enter__()
    checkout(s)
    if s.recorder:
        s.agent.take_clock = lambda: TAKE_DAY
    return s


def posts(p, part):
    """Every POST whose path holds `part`, as (path, body), in order."""
    sent = []
    p.on("request", lambda r: sent.append((r.url.split("/", 3)[3], r.post_data_json))
         if r.method == "POST" and part in r.url else None)
    return sent


def playing(s):
    return s.save.state.get("setlist")


def settled(p):
    """A round trip from the page to the agent: a request the page sent
    before it has been seen (its `request` event) by the time it returns."""
    assert p.evaluate("() => fetch('/health', {cache: 'no-store'}).then((r) => r.ok)")


def press_held(p, locator):
    """A press on a key held `aria-disabled`, as a finger's: Playwright's
    click waits out aria-disabled, so the mouse is pressed at its centre."""
    b = locator.bounding_box()
    p.mouse.click(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2)


def test_the_column_is_three_plates_in_the_mock_ups_places(browser):
    s = setlist_served(record=True)
    try:
        s.save.keep_setlist(("friday-crown", 2))
        page = left_page(browser, s)
        p = page.page
        plates = p.locator(".desk-left > .desk-plate")
        assert [plates.nth(i).get_attribute("aria-label") for i in range(3)] == ["Tuner", "Song", "Record"]
        assert [box(plates.nth(i)) for i in range(3)] == [
            {"x": 16, "y": 200, "width": 320, "height": 230}, {"x": 16, "y": 442, "width": 320, "height": 150},
            {"x": 16, "y": 604, "width": 320, "height": 180}], "16 px from the page's left and foot, 12 between"
        # Next over Back, sharing what was Next's 96 px (the owner's layout
        # (a), 6 Dec 2026; Next was 84x96 alone until then).
        assert (box(p.locator(".desk-next"))["width"], box(p.locator(".desk-next"))["height"]) == (84, 48)
        assert (box(p.locator(".desk-back"))["width"], box(p.locator(".desk-back"))["height"]) == (84, 44)
        assert (box(p.locator(".desk-rec"))["width"], box(p.locator(".desk-rec"))["height"]) == (84, 116)
        expect(p.locator(".desk-song-count")).to_have_text("3 / 12 · friday-crown")
        expect(p.locator(".desk-song-now")).to_have_text("electric_board")
        expect(p.locator(".desk-song-next")).to_have_text("Next · electric-delay")
        expect(p.locator(".desk-next")).to_have_text("Next")
        expect(p.locator(".desk-next")).to_have_attribute("title", re.compile(r"^Next song\.\nNext goes on to song 4 of 12"))
        expect(p.locator(".desk-rec")).to_have_text("Record")
        expect(p.locator(".desk-rec-state")).to_have_text("Ready · take 01")
        expect(p.locator(".desk-rec-time")).to_have_text("0:00")
        expect(p.locator(".desk-rec-foot")).to_have_text(re.compile(r"^5 stems · \d+ (h|min) left$"))
        expect(p.locator(".desk-rec-meters .desk-meter")).to_have_count(5)
        # Serif for names only (DESIGN-REVIEW.md): the song and the tuner's
        # note; Next, Record and Stop in the sans (observation 34).
        font = "(e) => getComputedStyle(e).fontFamily.split(',')[0].replace(/\"/g, '')"
        assert p.locator(".desk-song-now").evaluate(font) == "Newsreader"
        assert p.locator(".desk-tuner-note").evaluate(font) == "Newsreader"
        for key in (".desk-next", ".desk-rec"):
            assert p.locator(key).evaluate(font) == "Instrument Sans", key
        # Figures that change are tabular, in fixed boxes.
        for part in (".desk-tuner-cents", ".desk-rec-time", ".desk-song-count", ".desk-rec-foot"):
            assert p.locator(part).evaluate("(e) => getComputedStyle(e).fontVariantNumeric") == "tabular-nums", part
        # No rig Stop here (observation 33): one key, Record, and the well's
        # opener of the panel's Takes laid over it (the plan's pull request
        # 12; this asserted one button until then), which is no Stop.
        buttons = p.locator(".desk-record button")
        assert buttons.count() == 2
        assert buttons.nth(0).evaluate("(e) => e.classList.contains('desk-rec')")
        assert buttons.nth(1).get_attribute("data-opener") == "takes"
        assert buttons.nth(1).get_attribute("aria-label") == "Takes"
        assert [b.strip() for b in buttons.all_inner_texts()] == ["Record", ""]
        assert p.evaluate("() => [document.documentElement.scrollWidth, document.documentElement.scrollHeight]") == [1280, 800]
        page.close()
    finally:
        s.close()


def test_the_tuner_follows_the_guitar(browser):
    with Served() as s:
        s.rig.tuner = cents(A2, -14)
        page = left_page(browser, s)
        p = page.page
        well = p.locator(".desk-tuner-well")
        expect(p.locator(".desk-tuner-note")).to_have_text("A")
        expect(p.locator(".desk-tuner-octave")).to_have_text("2")
        expect(p.locator(".desk-tuner-cents")).to_have_text("−14¢")
        expect(p.locator(".desk-tuner-word")).to_have_text("Flat")
        expect(well).to_have_attribute("data-tone", "off")
        expect(p.locator(".desk-tuner-needle")).to_have_attribute("style", re.compile(r"left: 36%"))
        s.rig.tuner = cents(A2, 2)
        expect(p.locator(".desk-tuner-word")).to_have_text("In tune")
        expect(well).to_have_attribute("data-tone", "in")
        assert p.locator(".desk-tuner-cents").evaluate("(e) => getComputedStyle(e).color") == IN_TUNE
        s.rig.tuner = cents(A2, 30)
        expect(p.locator(".desk-tuner-word")).to_have_text("Sharp")
        expect(p.locator(".desk-tuner-cents")).to_have_text("+30¢")
        # Nothing heard: greyed, the needle at the centre, the plate the same.
        s.rig.tuner = 0.0
        expect(p.locator(".desk-tuner-word")).to_have_text("No note")
        expect(p.locator(".desk-tuner-note")).to_have_text("—")
        expect(well).to_have_attribute("data-tone", "none")
        expect(p.locator(".desk-tuner-needle")).to_have_attribute("style", re.compile(r"left: 50%"))
        # A rig with no tuner: said so, where the word is.
        s.rig.tuner = None
        expect(p.locator(".desk-tuner-word")).to_have_text("No tuner")
        page.close()


def clipped(locator):
    """Whether its words are wider than its box (cut, or ellipsed)."""
    return locator.evaluate("(e) => e.scrollWidth > e.clientWidth")


def test_every_note_fits_its_box_a_sharp_included(browser):
    """The agent names a sharp with "#" (tuner.py's NOTE_NAMES); the widest,
    D#, fits the note's box whole, beside the octave and clear of the cents."""
    with Served() as s:
        s.rig.tuner = cents(DS3, -20)
        page = left_page(browser, s)
        p = page.page
        note = p.locator(".desk-tuner-note")
        expect(note).to_have_text("D#")
        expect(p.locator(".desk-tuner-octave")).to_have_text("3")
        p.wait_for_function("() => document.fonts.status === 'loaded'")
        assert not clipped(note)
        # Every name the agent sends, in the box's own font, narrower than it.
        widths = note.evaluate("""(e, names) => {
          const cs = getComputedStyle(e), c = document.createElement('canvas').getContext('2d');
          c.font = `${cs.fontWeight} ${cs.fontSize} ${cs.fontFamily}`;
          return [e.clientWidth, names.map((n) => c.measureText(n).width)]; }""", list(NOTE_NAMES))
        assert "#" in "".join(NOTE_NAMES) and max(widths[1]) <= widths[0], widths
        n, o, c = (box(p.locator(x)) for x in (".desk-tuner-note", ".desk-tuner-octave", ".desk-tuner-cents"))
        well = box(p.locator(".desk-tuner-well"))
        assert n["x"] + n["width"] <= o["x"] and o["x"] + o["width"] <= c["x"] <= c["x"] + c["width"] <= well["x"] + well["width"]
        assert not clipped(p.locator(".desk-tuner-cents"))
        page.close()


def test_no_key_in_the_column_is_cut_in_any_state(browser):
    """Next, Record and Stop say their one word whole: idle, with a take
    starting and stopping (each answer held back), recording, and held."""
    s = setlist_served(record=True)
    try:
        s.save.keep_setlist(("friday-crown", 2))
        page = left_page(browser, s)
        p = page.page
        keys = [p.locator(".desk-next"), p.locator(".desk-back"), p.locator(".desk-rec")]
        assert not any(clipped(k) for k in keys)
        waiting = []
        p.route("**/record/start", lambda route: waiting.append(route))
        p.route("**/record/stop", lambda route: waiting.append(route))
        p.locator(".desk-rec").click()
        expect(p.locator(".desk-rec-state")).to_have_text("Starting…")
        expect(p.locator(".desk-rec")).to_have_attribute("aria-disabled", "true")
        expect(p.locator(".desk-rec")).to_have_attribute("title", "Starting the take…")
        assert not clipped(p.locator(".desk-rec")), p.locator(".desk-rec").inner_text()
        waiting.pop().continue_()
        expect(p.locator(".desk-rec")).to_have_text("Stop")
        assert not clipped(p.locator(".desk-rec"))
        p.locator(".desk-rec").click()
        expect(p.locator(".desk-rec-state")).to_have_text("Stopping…")
        assert not clipped(p.locator(".desk-rec")), p.locator(".desk-rec").inner_text()
        waiting.pop().continue_()
        expect(p.locator(".desk-rec-state")).to_have_text(re.compile(r"^Ready"))
        s.save.keep_setlist(None)
        expect(p.locator(".desk-next")).to_have_attribute("aria-disabled", "true")
        assert not any(clipped(k) for k in keys)
        p.unroute_all(behavior="wait")
        page.close()
    finally:
        s.close()


def test_next_is_held_while_the_agent_is_busy_and_says_so(browser):
    """Pedal C mid-switch (the stand-in's switch held four seconds): Next
    is held in place, "Waiting" and why in its title, the line saying the
    agent is busy; a press sends nothing, where it used to post and be
    refused (409, "Not played"). After it, Next is live again."""
    s = setlist_served(pedals=True)
    try:
        s.save.keep_setlist(("friday-crown", 2))
        page = left_page(browser, s)
        p = page.page
        next_key = p.locator(".desk-next")
        expect(next_key).not_to_have_attribute("aria-disabled", "true")
        s.lifecycle.delay = 4.0
        sent = posts(p, "/rig/")
        s.pedals.press("c")
        expect(next_key).to_have_attribute("aria-disabled", "true")
        expect(next_key).to_have_class(re.compile(r"\bheld\b"))
        expect(next_key).to_have_attribute(
            "title", re.compile(r"^Next song\. Pedal C does the same\.\n[a-z ]+ is running: Next waits for it\.$"))
        # The line says the agent is busy, over anything a press would say.
        expect(p.locator(".desk-msg-text")).to_have_text("Busy…")
        press_held(p, next_key)
        settled(p)
        expect(p.locator(".desk-msg-text")).to_have_text("Busy…")
        assert sent == []
        until(lambda: playing(s) == {"name": "friday-crown", "song": 3})
        s.lifecycle.delay = 0.0
        expect(next_key).not_to_have_attribute("aria-disabled", "true", timeout=10000)
        expect(p.locator(".desk-song-count")).to_have_text("4 / 12 · friday-crown")
        next_key.click()
        until(lambda: playing(s) == {"name": "friday-crown", "song": 4})
        assert sent == [("rig/setlist/next", {})]
        page.close()
    finally:
        s.close()


def test_next_makes_the_call_pedal_c_makes_and_lands_where_c_does(browser):
    """The same step from song 3, once by the desk's Next and once by C on
    the stand-in board, each over a fresh stand-in: the same song after it,
    the same switch, and the desk's call is C's route, with no body."""
    got = {}
    for how in ("desk", "pedal"):
        s = setlist_served(pedals=True)
        try:
            s.save.keep_setlist(("friday-crown", 2))
            page = left_page(browser, s)
            p = page.page
            expect(p.locator(".desk-song-count")).to_have_text("3 / 12 · friday-crown")
            # The pedal board read: Next is named as C's (the stand-in's
            # FBV, whose C has the job "next" in its machine file).
            expect(p.locator(".desk-next")).to_have_attribute(
                "title", re.compile(r"^Next song\. Pedal C does the same\.\nC goes on to song 4 of 12, electric-delay\."))
            undo = p.locator(".desk-undo").get_attribute("title")
            sent = posts(p, "/rig/")
            calls = len(s.lifecycle.calls)
            if how == "desk":
                p.locator(".desk-next").click()
            else:
                s.pedals.press("c")
            until(lambda: playing(s) == {"name": "friday-crown", "song": 3})
            expect(p.locator(".desk-song-count")).to_have_text("4 / 12 · friday-crown")
            expect(p.locator(".desk-song-now")).to_have_text("electric-delay")
            expect(p.locator(".desk-song-next")).to_have_text("Next · fuzz-lead")
            got[how] = (s.lifecycle.calls[calls:], s.save.state["config_name"], playing(s))
            if how == "desk":
                assert sent == [("rig/setlist/next", {})]
                # Said on the line, in the page's words, as the stage says a song change.
                expect(p.locator(".desk-msg-text")).to_have_text("Song 4 · electric-delay")
                expect(p.locator(".desk-msg")).to_have_attribute("title", re.compile(r"A song change is not an Undo step"))
            else:
                assert sent == []
            # A song change is not an Undo step: Undo is as it was.
            expect(p.locator(".desk-undo")).to_have_attribute("title", undo)
            page.close()
        finally:
            s.close()
    assert got["desk"] == got["pedal"]
    assert got["desk"][0] == [["switch", "electric-delay"]]


@pytest.mark.parametrize("mode", ["Play", "Edit"])
def test_next_works_in_play_and_in_edit_with_one_press(browser, mode):
    s = setlist_served()
    try:
        s.save.keep_setlist(("friday-crown", 2))
        page = left_page(browser, s, unlocked=mode == "Edit")
        p = page.page
        expect(p.locator(f".desk-{mode.lower()}")).to_have_class(re.compile(r"\blit\b"))
        next_key = p.locator(".desk-next")
        expect(next_key).not_to_have_attribute("aria-disabled", "true")
        expect(next_key).not_to_have_class(re.compile(r"\bheld\b"))
        sent = posts(p, "/rig/setlist/")
        next_key.click()
        until(lambda: playing(s) == {"name": "friday-crown", "song": 3})
        assert sent == [("rig/setlist/next", {})], "one press, never a second"
        expect(p.locator(".desk-msg-text")).not_to_have_text("Edit first")
        # Round from the last song, as C goes round.
        s.save.keep_setlist(("friday-crown", 11))
        expect(p.locator(".desk-song-count")).to_have_text("12 / 12 · friday-crown")
        expect(p.locator(".desk-song-next")).to_have_text("Next · clean")
        next_key.click()
        until(lambda: playing(s) == {"name": "friday-crown", "song": 0})
        page.close()
    finally:
        s.close()


def test_with_no_setlist_the_plate_keeps_its_size_and_next_is_held_with_why(browser):
    """Observation 31: the band was laid out a different way at each width.
    The plate is one way, and with no setlist it keeps its size, says so,
    and holds Next: a press says why on the line and sends nothing."""
    s = setlist_served()
    try:
        page = left_page(browser, s)
        p = page.page
        next_key = p.locator(".desk-next")
        expect(p.locator(".desk-song-count")).to_have_text("No setlist")
        expect(p.locator(".desk-song-well")).to_have_attribute("data-playing", "false")
        expect(p.locator(".desk-song-now")).to_have_text("—")
        expect(p.locator(".desk-song-next")).to_have_text("Next · —")
        expect(next_key).to_have_attribute("aria-disabled", "true")
        expect(next_key).to_have_class(re.compile(r"\bheld\b"))
        expect(next_key).to_have_attribute("title", re.compile(r"No setlist is playing: play one"))
        parts = [".desk-song", ".desk-song-well", ".desk-song-count", ".desk-song-now", ".desk-song-next", ".desk-next"]
        before = [box(p.locator(x)) for x in parts]
        sent = posts(p, "/rig/")
        press_held(p, next_key)
        expect(p.locator(".desk-msg-text")).to_have_text("No setlist")
        expect(p.locator(".desk-msg")).to_have_attribute("title", re.compile(r"No setlist is playing"))
        next_key.focus()
        p.keyboard.press("Enter")
        p.keyboard.press("Space")
        expect(next_key).to_be_focused()
        # A setlist played from elsewhere: the plate fills, nothing moved.
        s.save.keep_setlist(("friday-crown", 2))
        expect(p.locator(".desk-song-count")).to_have_text("3 / 12 · friday-crown")
        expect(next_key).not_to_have_attribute("aria-disabled", "true")
        expect(next_key).to_be_focused()
        assert [box(p.locator(x)) for x in parts] == before
        assert sent == [] and playing(s) == {"name": "friday-crown", "song": 2}
        page.close()
    finally:
        s.close()


def test_record_and_stop_send_what_the_stages_record_bar_sends(browser):
    """The same take as on the stage (its name untouched), over a stand-in
    with a recorder: the same POSTs as the stage's record bar sent (they
    are written out below, as the stage's half of this test found them
    before the switch), the take written; and it is not an Undo step."""
    s = setlist_served(record=True)
    try:
        page = left_page(browser, s)
        p = page.page
        expect(p.locator(".desk-rec-state")).to_have_text("Ready · take 01")
        start = stop = p.locator(".desk-rec")
        undo = p.locator(".desk-undo")
        before = undo.get_attribute("title")
        sent = posts(p, "/record/")
        with p.expect_request(lambda r: r.method == "POST" and r.url.endswith("/record/start")):
            start.click()
        expect(stop).to_have_text("Stop")
        expect(p.locator(".desk-rec-state")).to_have_text("Recording · take 01")
        expect(stop).to_be_enabled()
        with p.expect_request(lambda r: r.method == "POST" and r.url.endswith("/record/stop")):
            stop.click()
        until(lambda: (s.recorder.takes / FIRST / "take.yaml").is_file())
        expect(p.locator(".desk-msg-text")).to_have_text(f"Recorded {FIRST}")
        expect(p.locator(".desk-rec-state")).to_have_text("Ready · take 02")
        assert undo.get_attribute("title") == before, "a take is not an Undo step"
        page.close()
    finally:
        s.close()
    assert sent == [("record/start", {}), ("record/stop", {})]


@pytest.mark.parametrize("mode", ["Play", "Edit"])
def test_record_and_stop_work_in_play_and_in_edit(browser, mode):
    """The owner's: Record and Stop the take are performance controls, and
    the stage recorded locked: neither is held in Play."""
    s = setlist_served(record=True)
    try:
        page = left_page(browser, s, unlocked=mode == "Edit")
        p = page.page
        expect(p.locator(f".desk-{mode.lower()}")).to_have_class(re.compile(r"\blit\b"))
        key = p.locator(".desk-rec")
        expect(key).not_to_have_class(re.compile(r"\bheld\b"))
        key.click()
        expect(key).to_have_text("Stop")
        key.click()
        expect(p.locator(".desk-msg-text")).to_have_text(f"Recorded {FIRST}")
        expect(key).to_have_text("Record")
        expect(key).not_to_have_class(re.compile(r"\bheld\b"))
        expect(key).not_to_have_attribute("aria-disabled", "true")
        until(lambda: (s.recorder.takes / FIRST / "take.yaml").is_file())
        expect(p.locator(".desk-msg-text")).not_to_have_text("Edit first")
        page.close()
    finally:
        s.close()


def test_after_stop_record_is_ready_at_once_and_a_quick_press_records(browser):
    """Bug 2 of the review: a stop the agent accepted turned the bar to
    "Asking", Record held, until GET /record answered again, so a quick
    press said "Asking" and recorded nothing. With GET /record held back
    after the stop, the key is never held nor the well "Asking", and Record
    pressed at once starts the next take."""
    s = setlist_served(record=True)
    try:
        page = left_page(browser, s)
        p = page.page
        key = p.locator(".desk-rec")
        late = []
        hold = {"on": False}

        def gets(route):
            if route.request.method == "GET" and hold["on"]:
                late.append(route)
            else:
                route.continue_()

        p.route("**/record", gets)
        key.click()
        expect(key).to_have_text("Stop")
        p.evaluate("""() => {
          window.seen = [];
          const k = document.querySelector('.desk-rec'), w = document.querySelector('.desk-rec-state');
          const look = () => { if (k.classList.contains('held') || w.textContent === 'Asking')
            window.seen.push([k.className, w.textContent]); };
          new MutationObserver(look).observe(document.querySelector('.desk-record'),
            { subtree: true, attributes: true, childList: true, characterData: true });
        }""")
        hold["on"] = True
        with p.expect_response(lambda r: r.request.method == "POST" and r.url.endswith("/record/stop")):
            key.click()
        expect(p.locator(".desk-msg-text")).to_have_text(f"Recorded {FIRST}")
        expect(key).to_have_text("Record")
        expect(p.locator(".desk-rec-state")).to_have_text("Ready")
        with p.expect_request(lambda r: r.method == "POST" and r.url.endswith("/record/start")):
            press_held(p, key)
        expect(key).to_have_text("Stop")
        expect(p.locator(".desk-rec-state")).to_have_text("Recording · take 02")
        assert p.evaluate("() => window.seen") == []
        hold["on"] = False
        while late:
            late.pop().continue_()
        expect(p.locator(".desk-rec-state")).to_have_text("Recording · take 02")
        key.click()
        until(lambda: (s.recorder.takes / SECOND / "take.yaml").is_file())
        p.unroute_all(behavior="wait")
        page.close()
    finally:
        s.close()


def test_recording_lights_the_key_red_and_the_well_says_it_once(browser):
    s = setlist_served(record=True)
    try:
        page = left_page(browser, s)
        p = page.page
        key = p.locator(".desk-rec")
        # No aria-pressed: the word changes, which says it ("Stop, pressed" would not).
        assert key.get_attribute("aria-pressed") is None
        expect(key).to_have_attribute("title", f"Record a take, {FIRST}.")
        key.click()
        expect(key).to_have_text("Stop")
        assert key.get_attribute("aria-pressed") is None
        expect(key).to_have_class(re.compile(r"\blit\b"))
        expect(key).to_have_attribute("title", f"Stop the take, {FIRST}. Nothing is lost.")
        assert key.evaluate("(e) => getComputedStyle(e).backgroundColor") == RED
        expect(p.locator(".desk-rec-well")).to_have_attribute("data-tone", "rec")
        assert p.locator(".desk-rec-state").evaluate("(e) => getComputedStyle(e).color") == RED
        # Said once: the well, not a line besides it.
        expect(p.locator(".desk-rec-state")).to_have_text("Recording · take 01")
        assert p.locator(".desk-record").inner_text().count("Recording") == 1
        expect(lamp(p, "record")).to_have_attribute("aria-label", "Record: recording")
        key.click()
        expect(key).to_have_text("Record")
        expect(key).not_to_have_class(re.compile(r"\blit\b"))
        page.close()
    finally:
        s.close()


def test_a_take_that_stopped_writing_says_so_red_in_the_well_and_on_the_record_lamp(browser):
    """#344's page half, in Chromium: a real take, its GET /record answer
    given the `error` and `lost_frames` a filled disk gives it (this fake's
    recorder has neither): the well says "Not writing", red, the key stays
    Stop, and the Record lamp is red; once the answer is clean again, the
    take is "Recording" as before."""
    s = setlist_served(record=True)
    try:
        page = left_page(browser, s)
        p = page.page
        key = p.locator(".desk-rec")
        key.click()
        expect(p.locator(".desk-rec-state")).to_have_text("Recording · take 01")

        def full(route):
            if route.request.method != "GET":
                route.continue_()
                return
            answer = route.fetch()
            route.fulfill(response=answer, json={**answer.json(), "error": NO_ROOM, "lost_frames": 96000, "rate": 48000})

        p.route("**/record", full)
        expect(p.locator(".desk-rec-state")).to_have_text("Not writing · take 01")
        expect(p.locator(".desk-rec-well")).to_have_attribute("data-tone", "bad")
        assert f"stopped writing: {NO_ROOM}. 96000 frames (2 s) lost so far." in p.locator(".desk-rec-well").get_attribute("title")
        expect(key).to_have_text("Stop")
        expect(lamp(p, "record")).to_have_attribute("data-state", "bad")
        expect(lamp(p, "record")).to_have_attribute("aria-label", "Record: not writing")
        p.unroute_all(behavior="wait")
        expect(p.locator(".desk-rec-state")).to_have_text("Recording · take 01")
        expect(lamp(p, "record")).to_have_attribute("aria-label", "Record: recording")
        key.click()
        expect(key).to_have_text("Record")
        assert page.errors == []
        page.close()
    finally:
        s.close()


def test_a_record_refused_for_want_of_room_says_disk_full_on_the_line(browser):
    """#344's page half, in Chromium: POST /record/start answered 409
    `space` (the recorder's refusal, stood in: this fake never runs short):
    the line says the disk is full and nothing was recorded; the seconds
    that fit and the agent's whole sentence are in its title."""
    s = setlist_served(record=True)
    try:
        page = left_page(browser, s)
        p = page.page
        p.route("**/record/start", lambda route: route.fulfill(status=409, json={"ok": False, "code": "space", "reason": SHORT}))
        p.locator(".desk-rec").click()
        expect(p.locator(".desk-msg-text")).to_have_text("Disk full · not recording")
        title = p.locator(".desk-msg").get_attribute("title")
        assert "Only 42 s of takes fit" in title and SHORT in title, title
        expect(p.locator(".desk-rec-state")).to_have_text("Ready · take 01")
        assert page.errors == []
        p.unroute_all(behavior="wait")
        page.close()
    finally:
        s.close()


def test_the_meters_stand_in_the_well_one_a_stem_red_at_a_clip(browser):
    before = list(Playing.levels)
    s = setlist_served(record=True)
    try:
        s.recorder.engine = Playing
        Playing.levels = [-12.0, -12.0, -0.05, -30.0, -30.0, None, -6.0]
        page = left_page(browser, s)
        p = page.page
        meters = p.locator(".desk-rec-meters .desk-meter")
        at = box(p.locator(".desk-rec-meters"))
        expect(meters).to_have_count(5)
        expect(p.locator(".desk-rec-meters")).to_have_class(re.compile(r"\bidle\b"))
        p.locator(".desk-rec").click()
        expect(p.locator(".desk-rec-meters")).not_to_have_class(re.compile(r"\bidle\b"))
        expect(meters.nth(1)).to_have_class(re.compile(r"\bclip\b"))
        expect(meters.nth(0)).not_to_have_class(re.compile(r"\bclip\b"))
        expect(meters.nth(0)).to_have_attribute("title", re.compile(r"^board\.wav: peak −12\.0 dBFS"))
        fill = meters.nth(0).locator(".desk-meter-fill")
        expect(fill).to_have_attribute("style", re.compile(r"scaleY\(0\.8\)"))
        assert meters.nth(1).locator(".desk-meter-fill").evaluate("(e) => getComputedStyle(e).backgroundColor") == RED
        # Read on, ten a second, as the stage's are; the box never changes size.
        for _ in range(3):
            with p.expect_request(lambda r: r.url.endswith("/record/levels")):
                pass
            assert box(p.locator(".desk-rec-meters")) == at
        p.locator(".desk-rec").click()
        expect(p.locator(".desk-rec-meters")).to_have_class(re.compile(r"\bidle\b"))
        page.close()
    finally:
        Playing.levels = before
        s.close()


def test_with_no_recorder_record_is_held_with_why_and_the_record_lamp_is_red(browser):
    """No recorder for this run (the stand-in with a checkout and no
    recorder): the well says it in two words, Record is held in its place
    with the reason in its title, a press says it on the line and sends
    nothing, and the Status plate's Record lamp is red (the owner's)."""
    s = setlist_served()
    try:
        page = left_page(browser, s)
        p = page.page
        key = p.locator(".desk-rec")
        expect(p.locator(".desk-rec-state")).to_have_text("No recorder")
        expect(p.locator(".desk-rec-foot")).to_have_text("")
        expect(key).to_have_text("Record")
        expect(key).to_have_attribute("aria-disabled", "true")
        expect(key).to_have_class(re.compile(r"\bheld\b"))
        expect(key).to_have_attribute("title", re.compile(r"^Record: this run has no recorder"))
        # Said once: "this run has no recorder" is in the titles, not the column.
        assert "recorder" not in p.locator(".desk-left").inner_text().replace("No recorder", "")
        expect(lamp(p, "record")).to_have_attribute("data-state", "bad")
        assert lamp(p, "record").locator(".desk-led").evaluate("(e) => getComputedStyle(e).backgroundColor") == RED
        sent = posts(p, "/record/")
        key.focus()
        p.keyboard.press("Enter")
        expect(p.locator(".desk-msg-text")).to_have_text("No recorder")
        expect(p.locator(".desk-msg")).to_have_attribute("title", re.compile(r"this run has no recorder"))
        expect(key).to_be_focused()
        press_held(p, key)
        expect(p.locator(".desk-msg-text")).to_have_text("No recorder")
        settled(p)
        assert sent == []
        page.close()
    finally:
        s.close()


def test_an_old_run_lights_the_record_lamp_red_and_the_well_says_so(browser):
    """The plain stand-in's run is an old one to the recorder (v1): it was
    dark, and is red by the owner's decision."""
    with Served() as s:
        page = left_page(browser, s)
        p = page.page
        expect(lamp(p, "record")).to_have_attribute("data-state", "bad")
        expect(lamp(p, "record")).to_have_attribute("aria-label", "Record: old run")
        expect(p.locator(".desk-rec-state")).to_have_text("Old run")
        expect(p.locator(".desk-rec")).to_have_attribute("aria-disabled", "true")
        page.close()


def test_the_focus_stays_on_a_key_while_it_redraws(browser):
    """Each key is built once and drawn in place, and is never `disabled`
    while its press runs (a disabled button drops the focus): the keyboard
    can press Record, then Stop, and Next twice, without leaving the key."""
    s = setlist_served(record=True)
    try:
        s.save.keep_setlist(("friday-crown", 2))
        page = left_page(browser, s)
        p = page.page
        key = p.locator(".desk-rec")
        key.focus()
        p.keyboard.press("Enter")
        expect(key).to_have_text("Stop")
        expect(key).to_be_focused()
        p.keyboard.press("Enter")
        expect(key).to_have_text("Record")
        expect(key).to_be_focused()
        next_key = p.locator(".desk-next")
        next_key.focus()
        p.keyboard.press("Enter")
        until(lambda: playing(s) == {"name": "friday-crown", "song": 3})
        expect(p.locator(".desk-song-count")).to_have_text("4 / 12 · friday-crown")
        expect(next_key).to_be_focused()
        expect(next_key).not_to_have_attribute("aria-disabled", "true")
        p.keyboard.press("Enter")
        until(lambda: playing(s) == {"name": "friday-crown", "song": 4})
        expect(p.locator(".desk-song-count")).to_have_text("5 / 12 · friday-crown")
        expect(next_key).to_be_focused()
        assert p.evaluate("() => document.activeElement.classList.contains('desk-next')")
        page.close()
    finally:
        s.close()


# --------------------------------------------------------------------------- #
# Nothing moves
# --------------------------------------------------------------------------- #

LEFT = {
    "tuner plate": ".desk-tuner", "tuner well": ".desk-tuner-well", "note": ".desk-tuner-note",
    "octave": ".desk-tuner-octave", "cents": ".desk-tuner-cents", "tuner word": ".desk-tuner-word",
    "scale": ".desk-tuner-scale", "in-tune box": ".desk-tuner-zone",
    "−50": ".desk-tuner-label-low", "0": ".desk-tuner-label-mid", "+50": ".desk-tuner-label-high",
    "song plate": ".desk-song", "song well": ".desk-song-well", "count": ".desk-song-count", "song": ".desk-song-now",
    "next song": ".desk-song-next", "Next": ".desk-next", "Back": ".desk-back",
    "record plate": ".desk-record", "Record": ".desk-rec", "take well": ".desk-rec-well", "take state": ".desk-rec-state",
    "time": ".desk-rec-time", "meters": ".desk-rec-meters", "stems and space": ".desk-rec-foot",
    "rack": ".desk-rack", "line": ".desk-msg", "Undo": ".desk-undo", "Record lamp": '.desk-lamp[data-lamp="record"]',
}


def tuner_states(s):
    """The tuner's values: in tune, flat, sharp past the scale, nothing heard,
    no tuner; each left with the reading it started at."""
    def at(hz, word, note=None):
        def enter(p):
            s.rig.tuner = hz
            expect(p.locator(".desk-tuner-word")).to_have_text(word)
            if note:
                expect(p.locator(".desk-tuner-note")).to_have_text(note)

        return enter

    back = at(cents(A2, -14), "Flat", "A")
    return {"in tune": (at(cents(A2, 1), "In tune"), back), "sharp past the scale": (at(cents(A2, 49), "Sharp"), back),
            "the widest note, D#": (at(cents(DS3, -20), "Flat", "D#"), back),
            "nothing heard": (at(0.0, "No note"), back), "no tuner": (at(None, "No tuner"), back)}


def song_states(s):
    def next_pressed(p):
        p.locator(".desk-next").click()
        expect(p.locator(".desk-song-count")).to_have_text("4 / 12 · friday-crown")

    def back(p):
        s.save.keep_setlist(("friday-crown", 2))
        expect(p.locator(".desk-song-count")).to_have_text("3 / 12 · friday-crown")

    def none(p):
        s.save.keep_setlist(None)
        expect(p.locator(".desk-song-count")).to_have_text("No setlist")

    # Back (the owner, 6 Dec 2026): pressed, and held at the first song.
    def back_pressed(p):
        p.locator(".desk-back").click()
        expect(p.locator(".desk-song-count")).to_have_text("2 / 12 · friday-crown")

    def first(p):
        s.save.keep_setlist(("friday-crown", 0))
        expect(p.locator(".desk-song-count")).to_have_text("1 / 12 · friday-crown")
        expect(p.locator(".desk-back")).to_have_attribute("aria-disabled", "true")

    return {"a song changed by Next": (next_pressed, back), "no setlist": (none, back),
            "a song changed by Back": (back_pressed, back), "Back held at the first song": (first, back)}


def record_states():
    def on(p):
        p.locator(".desk-rec").click()
        expect(p.locator(".desk-rec-state")).to_have_text("Recording · take 01")

    def off(p):
        p.locator(".desk-rec").click()
        expect(p.locator(".desk-rec-state")).to_have_text("Ready · take 02")

    def none(p):
        p.route("**/record", lambda route: route.fulfill(json={
            "ok": True, "state": "unavailable", "code": "no_recorder",
            "reason": "this run has no recorder: it was started before recording from the web UI existed"})
            if route.request.method == "GET" else route.continue_())
        expect(p.locator(".desk-rec-state")).to_have_text("No recorder")
        expect(lamp(p, "record")).to_have_attribute("data-state", "bad")

    def back(p):
        p.unroute_all(behavior="wait")
        expect(p.locator(".desk-rec-state")).to_have_text(re.compile(r"^Ready · take 0\d$"))

    return {"recording": (on, off), "no recorder": (none, back)}


@pytest.mark.usefixtures("desk_skin")
def test_nothing_moves_in_the_left_column_in_any_state(browser):
    """REAL-RIG.md section 3 on the left column: the tuner's values, a song
    changed by Next and by Back, Back held at the first song, no setlist,
    recording on and off, no recorder, and Play
    and Edit; `assert_holds`, strict defaults. The needle is the one part
    that moves, and is not watched."""
    s = setlist_served(record=True)
    try:
        s.save.keep_setlist(("friday-crown", 2))
        s.rig.tuner = cents(A2, -14)
        page = left_page(browser, s)
        p = page.page
        expect(p.locator(".desk-tuner-word")).to_have_text("Flat")
        expect(p.locator(".desk-rec-meters .desk-meter")).to_have_count(5)
        states = {**tuner_states(s), **record_states(), **song_states(s), **modes()}
        hold = assert_holds(p, LEFT, states)
        assert hold.never_seen == [] and set(hold.seen) == {*states, *(f"after {name}" for name in states)}
        p.unroute_all(behavior="wait")
        page.close()
    finally:
        s.close()
