"""A take's cover (#228) in the page: when a take stops, a page that has the
visualiser drawing, or drew it during the take, sends one frame of it to the
agent (POST /record/cover), and the Record plate and the Takes tab show the
cover of the take that has just stopped.

Three layers, as test_ui_visualiser.py has them: rig.js's decisions in a bare
page; the visualiser's frame itself (butterchurn's WebGL canvas read straight
after a render); then pages in Chromium against a real agent over
`ui_fake.py`'s rig with its recorder (`Served(record=True)`), whose takes are
real folders. What stands in for what is test_ui_visualiser.py's: Chromium's
fake capture device and a chord of its own for the guitar, SwiftShader for a
GPU (renamed so the visualiser does not refuse it), a mouse for a hand. A
take is started and stopped over HTTP, as another device would, except where
the page's own Stop is the point. Nothing here is the rig, a real GPU, a real
PipeWire, or anybody's eyes on what the cover shows.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
import struct
import time
import urllib.error
import urllib.request
import zlib

import pytest

pytest.importorskip("aiohttp")

from sushi_rig import agent_client  # noqa: E402
from sushi_rig.take import cover_version  # noqa: E402

from layout_hold import assert_holds  # noqa: E402
from test_take_cover import png  # noqa: E402
from test_ui import FIRST, blank, browser, expect, record_served, rigjs  # noqa: E402,F401
from test_ui_desk_ported_takes import DeskPage  # noqa: E402
from test_ui_skins import contrast, glass_names, luminance, rack_names  # noqa: E402
from test_ui_visualiser import CHORD, VPage, media_browser, opened, served  # noqa: E402,F401
from test_ui_visualiser import _set_busy, drawing_unheard, held_up, on_loop  # noqa: E402

COVER = "cover.png"


# --------------------------------------------------------------------------- #
# rig.js: the decisions
# --------------------------------------------------------------------------- #

def answer(body, ok=True):
    return {"ok": ok, "status": 200 if ok else 0, "body": body}


def test_a_take_has_ended_when_an_answer_says_it_is_running_no_longer(blank):
    got = rigjs(blank, """
      const was = { name: "riff", elapsed: 2.5, at: 10000 };
      const ended = (a) => R.takeEnded(was, a);
      const answer = (state, code) => ({ ok: true, status: 200, body: { state, code, reason: "x" } });
      const run = (startedAt) => R.takeEnded({ ...was, started_at: startedAt }, arg.idle).run;
      return {
        idle: ended(arg.idle), other: ended(arg.other), same: ended(arg.same), off: ended(arg.off),
        silent: ["no_recorder", "recorder_timeout"].map((code) => ended(answer("unavailable", code))),
        oldRun: ended(answer("unavailable", "v1")),
        failed: ended(arg.failed), none: ended(null), never: R.takeEnded(null, arg.idle),
        began: R.takeBegan(was), noTime: R.takeBegan({ name: "riff", at: 5 }),
        runs: [run("2026-12-19T21:58:00+00:00"), run("2026-12-19T21:59:00+00:00"), run(7)],
      };""", {"idle": answer({"state": "idle"}), "other": answer({"state": "recording", "name": "next"}),
              "same": answer({"state": "recording", "name": "riff"}),
              "off": answer({"state": "unavailable", "code": "no_rig"}),
              "failed": {"ok": False, "status": 0, "body": None, "reason": "the agent did not answer"}})
    assert got["idle"] == {"name": "riff", "since": 7500, "run": None} == got["other"] == got["off"]
    # Which take of that name it was, so a retake is a take of its own.
    assert got["runs"] == ["2026-12-19T21:58:00+00:00", "2026-12-19T21:59:00+00:00", None]
    assert got["same"] is None, "still running"
    assert got["silent"] == [None, None], "the recorder not answering says nothing of the take"
    assert got["oldRun"] == got["idle"], "a run the agent does not record has no take running"
    assert got["failed"] is None and got["none"] is None, "an answer that failed says nothing of the take"
    assert got["never"] is None
    assert got["began"] == 7500 and got["noTime"] is None


def test_a_take_replaced_under_its_own_name_has_ended_by_its_take_id(blank):
    """Another take of the same name recording is take 1 ended, told apart
    by `take_id` (or `started_at`) where both sides say it (`R.otherTake`);
    a field missing on either side is no difference."""
    got = rigjs(blank, """
      const was = { name: "riff", elapsed: 2.5, at: 10000, started_at: "2026-12-19T21:58:00+00:00", take_id: "a1" };
      const rec = (body) => ({ ok: true, status: 200, body: { state: "recording", ...body } });
      const same = { name: "riff", started_at: was.started_at };
      return {
        replaced: R.takeEnded(was, rec({ ...same, take_id: "b2" })),
        running: R.takeEnded(was, rec({ ...same, take_id: "a1" })),
        noId: R.takeEnded(was, rec(same)),
        laterNoId: R.takeEnded(was, rec({ name: "riff", started_at: "2026-12-19T21:59:00+00:00" })),
        wasNoId: R.takeEnded({ ...was, take_id: undefined }, rec({ ...same, take_id: "b2" })),
        nameless: R.takeEnded(was, rec({})),
        runs: [(R.takeEnded(was, rec({ ...same, take_id: "b2" })) || {}).run,
               R.takeEnded({ ...was, take_id: "" }, { ok: true, status: 200, body: { state: "idle" } }).run],
        fields: R.TAKE_FIELDS,
      };""")
    assert got["replaced"] == {"name": "riff", "since": 7500, "run": "a1"}, "replaced under its own name"
    assert got["running"] is None and got["noId"] is None and got["wasNoId"] is None, "no field differs"
    assert got["laterNoId"]["run"] == "a1", "a later start, by `started_at`, where no take_id is said"
    assert got["nameless"] is None, "a field missing on one side is no difference"
    assert got["runs"] == ["a1", "2026-12-19T21:58:00+00:00"], "which take: its take_id, or when it began"
    assert got["fields"] == ["name", "started_at", "take_id"]


def test_the_record_plate_shows_the_last_takes_cover_only_while_idle(blank):
    got = rigjs(blank, """
      const health = { ok: true, body: { rig: { running: true }, agent: {} } };
      const plate = (body) => R.deskRecord(health, { ok: true, status: 200, body }).cover;
      return {
        covered: plate({ state: "idle", stems: [], last_take: { name: "riff", cover: "/takes/riff/cover.png" } }),
        versioned: plate({ state: "idle", stems: [],
          last_take: { name: "riff", cover: "/takes/riff/cover.png?v=1f-2a", cover_v: "1f-2a" } }).src,
        url: [R.coverUrl("riff idea", "1f-2a"), R.coverUrl("riff", null), R.coverUrl("riff", "")],
        none: plate({ state: "idle", stems: [], last_take: { name: "riff", cover: null } }),
        first: plate({ state: "idle", stems: [], last_take: null }),
        older: plate({ state: "idle", stems: [] }),
        recording: plate({ state: "recording", name: "next", stems: [], last_take: { name: "riff", cover: "/x" } }),
        call: R.coverCall("riff idea/x"),
        side: R.COVER_SIDE,
      };""")
    assert got["covered"] == {"src": "/takes/riff/cover.png", "name": "riff",
                              "title": "riff: a frame of the visualiser as the take stopped"}
    # Which cover it is, in its address: a retake's cover is another one.
    assert got["versioned"] == "/takes/riff/cover.png?v=1f-2a"
    assert got["url"] == ["/takes/riff%20idea/cover.png?v=1f-2a", "/takes/riff/cover.png", "/takes/riff/cover.png"]
    assert got["none"] is None and got["first"] is None and got["older"] is None and got["recording"] is None
    assert got["call"] == "/record/cover?take=riff%20idea%2Fx"
    assert got["side"] == 512


def test_the_takes_list_offers_a_takes_cover_where_it_has_one(blank):
    got = rigjs(blank, """return R.takeChoices(arg).map((t) => [t.name, t.cover]);""",
                answer({"takes": [{"name": "a", "stems": [], "cover": True, "cover_v": "1f-2a"},
                                  {"name": "b", "stems": [], "cover": False, "cover_v": None},
                                  {"name": "c", "stems": []}, {"name": "d", "stems": [], "cover": True}]}))
    assert got == [["a", "/takes/a/cover.png?v=1f-2a"], ["b", None], ["c", None], ["d", "/takes/d/cover.png"]]


# --------------------------------------------------------------------------- #
# The frame
# --------------------------------------------------------------------------- #

# A frame for a cover, as app.js asks screensaver.js for one, with its
# size and the spread of its pixels' luminance (0 for a blank frame).
FRAME = """(since) => { let frame = null;
  document.dispatchEvent(new CustomEvent('sushi-rig:cover', { detail: { since, reply: (c) => { frame = c; } } }));
  if (!frame) return null;
  const d = frame.getContext('2d').getImageData(0, 0, frame.width, frame.height).data; let s = 0, s2 = 0; const n = d.length / 4;
  for (let i = 0; i < d.length; i += 4) { const y = 0.2126 * d[i] + 0.7152 * d[i + 1] + 0.0722 * d[i + 2]; s += y; s2 += y * y; }
  const mean = s / n; return { width: frame.width, height: frame.height, mean, sd: Math.sqrt(Math.max(0, s2 / n - mean * mean)) }; }"""


@pytest.mark.parametrize("look", ["Embers", "Tide", "Bars"])
def test_the_frame_given_is_what_the_visualiser_draws_not_a_blank(opened, look):
    """butterchurn's canvas is WebGL without preserveDrawingBuffer: read at
    any moment but straight after a render, it is blank. The frame is 512
    square and has a picture in it: light, and not all one shade."""
    v = opened(settings={"look": look}, init=[CHORD])
    v.shown()
    v.page.wait_for_timeout(1500)
    frames = []
    for _ in range(5):
        frames.append(v.page.evaluate(FRAME, 0))
        if frames[-1] and frames[-1]["mean"] >= 0.5 and frames[-1]["sd"] >= 4:
            break
        v.page.wait_for_timeout(300)
    frame = frames[-1]
    assert frame is not None and (frame["width"], frame["height"]) == (512, 512)
    assert frame["mean"] >= 0.5 and frame["sd"] >= 4, frames
    assert v.state()["phase"] == "shown" and v.state()["session"]["drawing"], "taking it disturbed nothing"


def test_no_frame_from_a_visualiser_that_is_off_or_never_shown(opened):
    v = opened(settings={"on": False})
    assert v.page.evaluate(FRAME, 0) is None
    w = opened()
    assert w.state()["phase"] == "off" and w.page.evaluate(FRAME, 0) is None


def test_the_frame_kept_as_it_went_is_given_only_for_a_take_begun_before_it(opened):
    """Put away (a press), it keeps the frame it last drew, and gives it for
    a take that was running then, never for one begun after."""
    v = opened(settings={"look": "Embers"}, init=[CHORD])
    v.shown()
    v.page.wait_for_timeout(800)
    v.page.mouse.move(300, 300)
    v.page.mouse.move(320, 310)
    state = v.off()
    kept = state["kept"]
    assert kept and kept["side"] == 512
    frame = v.page.evaluate(FRAME, kept["at"] - 1000)
    assert frame and frame["sd"] >= 4, frame
    assert v.page.evaluate(FRAME, kept["at"] + 1) is None


def test_the_frame_kept_as_the_tab_is_hidden_is_given_for_the_take_running(opened):
    """The tab hidden (another tab chosen, the laptop's lid): the visualiser
    stops drawing, and keeps the frame it last drew as it does, for a take
    that was running then. Hidden as Chromium says it, by `document.hidden`
    and the event; headless Chromium hides no tab of its own."""
    v = opened(settings={"look": "Embers"}, init=[CHORD])
    v.shown()
    v.page.wait_for_timeout(800)
    began = v.page.evaluate("() => Date.now()") - 500
    assert v.state()["kept"] is None
    v.page.evaluate("""() => { Object.defineProperty(document, 'hidden', { configurable: true, get: () => true });
      Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => 'hidden' });
      document.dispatchEvent(new Event('visibilitychange')); }""")
    state = v.state()
    assert not state["session"]["drawing"], "hidden, it draws no more"
    assert state["kept"] and state["kept"]["side"] == 512
    frame = v.page.evaluate(FRAME, began)
    assert frame and (frame["width"], frame["height"]) == (512, 512) and frame["sd"] >= 4, frame
    assert v.page.evaluate(FRAME, state["kept"]["at"] + 1) is None, "not for a take begun after"


# --------------------------------------------------------------------------- #
# The page and the agent
# --------------------------------------------------------------------------- #

def take_and_stop(s, *pages):
    """A take started and stopped by another device (HTTP, no page input),
    stopped once each of `pages` has seen it running: a page knows a take
    has stopped from having seen it run (R.takeEnded)."""
    status, body = agent_client.ask(s.url, "POST", "/record/start", {})
    assert status == 200, body
    for p in pages:
        expect(p.locator(".desk-rec-state")).to_have_text(re.compile(r"^Recording"))
    status, body = agent_client.ask(s.url, "POST", "/record/stop")
    assert status == 200, body
    return body["name"]


def cover_of(s, name, timeout=20.0):
    path = s.recorder.takes / name / COVER
    deadline = time.monotonic() + timeout
    while not path.exists():
        assert time.monotonic() < deadline, f"no {path}"
        time.sleep(0.05)
    return path.read_bytes()


def address(s, name):
    """The cover's address as the agent gives it: which cover it is in it."""
    version = cover_version(s.recorder.takes / name)
    assert version, f"{name} has no cover"
    return f"/takes/{name}/{COVER}?v={version}"


def size_of(png):
    assert png.startswith(b"\x89PNG\r\n\x1a\n") and png[12:16] == b"IHDR"
    return struct.unpack(">II", png[16:24])


def plate_cover(p):
    """The Record well's cover, as the page set it: the picture's address
    (from its `--cover`), and whether the well shows it and the picture
    loads, decoded, at its size: `{src, shown, width}`, src None for none."""
    return p.evaluate("""async () => { const w = document.querySelector('.desk-rec-well');
      const m = /url\\("([^"]+)"\\)/.exec(w.style.getPropertyValue('--cover'));
      const shown = w.dataset.cover === 'true' && getComputedStyle(w).backgroundImage.includes(m ? m[1] : '\\u0000');
      if (!m) return { src: null, shown, width: null };
      const img = new Image(); img.src = m[1]; await img.decode(); return { src: m[1], shown, width: img.naturalWidth }; }""")


def cover_posts(v):
    return [u for u in v.requested if "/record/cover" in u]


@pytest.fixture
def vrec(media_browser, record_served):
    """Pages with the visualiser, over the agent with a recorder. The
    recorder times its takes by the real clock here, not the stand-in's
    still one: a page dates a take's start from its `elapsed`, which
    otherwise reads 0 at every poll, as if each poll began it again."""
    record_served.recorder.core.clock = time.monotonic
    pages = []

    def make(**kwargs):
        page = VPage(media_browser, record_served, **kwargs)
        pages.append(page)
        return page
    yield make
    for page in pages:
        page.close()


def test_a_take_stopped_elsewhere_while_the_visualiser_draws_gets_a_frame_of_it(vrec, record_served, browser):
    v = vrec(settings={"look": "Embers"}, init=[CHORD])
    v.shown()
    p = v.page
    expect(p.locator(".desk-rec-state")).to_have_text(re.compile(r"^Ready"))
    expect(p.locator(".desk-rec-well")).to_have_attribute("data-cover", "false")
    name = take_and_stop(record_served, p)
    assert name == FIRST
    png = cover_of(record_served, name)
    assert size_of(png) == (512, 512)
    v.until("() => sushiRigVisualiser().covers === 1")
    assert v.state()["phase"] == "shown", "the visualiser drew on"
    # The Record plate shows it, from GET /record's last_take.
    expect(p.locator(".desk-rec-well")).to_have_attribute("data-cover", "true")
    assert plate_cover(p) == {"src": address(record_served, name), "shown": True, "width": 512}
    expect(p.locator(".desk-rec-well")).to_have_attribute(
        "title", re.compile(re.escape(f"\n{name}: a frame of the visualiser as the take stopped") + "$"))
    assert len(cover_posts(v)) == 1
    # Another page, with no visualiser, shows the same cover, on the plate
    # and in Takes.
    other = DeskPage(browser, record_served)
    q = other.page
    expect(q.locator(".desk-rec-well")).to_have_attribute("data-cover", "true")
    assert plate_cover(q)["src"] == address(record_served, name)
    q.locator(".desk-rec-well").click()
    expect(q.locator("#desk-panel .desk-take-cover-img")).to_have_attribute("src", address(record_served, name))
    expect(q.locator("#desk-panel .desk-take-cover")).to_be_visible()
    q.wait_for_function("() => document.querySelector('#desk-panel .desk-take-cover-img').naturalWidth === 512")
    assert not [u for u in other.asked if "/record/cover" in u], "a page with no visualiser sends none"
    other.close()


def test_the_pages_own_stop_after_coming_back_from_the_visualiser_sends_its_last_frame(vrec, record_served):
    """The usual way a take ends on the laptop: the visualiser is up while
    the take runs, the player touches the page (which puts it away, the
    touch reaching nothing), then presses Stop. The frame it showed as it
    went is the cover."""
    v = vrec(settings={"look": "Tide"}, init=[CHORD])
    v.shown()
    p = v.page
    assert agent_client.ask(record_served.url, "POST", "/record/start", {})[0] == 200
    expect(p.locator(".desk-rec-state")).to_have_text(re.compile(r"^Recording"))
    p.wait_for_timeout(500)
    p.mouse.move(200, 200)
    p.mouse.move(220, 210)
    v.off()
    p.locator(".desk-rec").click()
    expect(p.locator(".desk-rec-state")).to_have_text(re.compile(r"^Ready"))
    assert size_of(cover_of(record_served, FIRST)) == (512, 512)
    v.until("() => sushiRigVisualiser().covers === 1")
    expect(p.locator(".desk-rec-well")).to_have_attribute("data-cover", "true")
    assert plate_cover(p)["src"] == address(record_served, FIRST)


def test_a_retake_under_the_same_name_on_a_page_left_open_gets_its_own_cover(vrec, record_served):
    """The same name twice, the page open throughout with the visualiser
    drawing: the first take, archived by the second's start, keeps its
    cover, and the second gets one of its own, which the plate then shows,
    at another address than the first's (which a browser may hold)."""
    minutes = iter(range(1000))
    record_served.recorder.core.now = lambda: datetime(2026, 12, 19, 21, next(minutes) % 60, tzinfo=timezone.utc)
    v = vrec(settings={"look": "Embers"}, init=[CHORD])
    v.shown()
    p = v.page
    seen = []
    for n in (1, 2):
        status, body = agent_client.ask(record_served.url, "POST", "/record/start", {"name": "riff"})
        assert status == 200, body
        expect(p.locator(".desk-rec-state")).to_have_text(re.compile(r"^Recording"))
        assert agent_client.ask(record_served.url, "POST", "/record/stop")[0] == 200
        v.until(f"() => sushiRigVisualiser().covers === {n}")
        cover_of(record_served, "riff")
        expect(p.locator(".desk-rec-well")).to_have_attribute("data-cover", "true")
        src = address(record_served, "riff")
        p.wait_for_function("(src) => document.querySelector('.desk-rec-well').dataset.coverSrc === src", arg=src)
        assert plate_cover(p) == {"src": src, "shown": True, "width": 512}
        seen.append(src)
    assert len(cover_posts(v)) == 2, "one a take, the retake asked too"
    assert seen[0] != seen[1], "the retake's cover is at another address"
    covers = sorted(record_served.recorder.takes.rglob(COVER))
    assert len(covers) == 2 and covers[0].relative_to(record_served.recorder.takes).parts[:2] == ("_archive", "riff")
    assert covers[1] == record_served.recorder.takes / "riff" / COVER, covers
    assert size_of(covers[0].read_bytes()) == size_of(covers[1].read_bytes()) == (512, 512)


def test_the_takes_tab_open_shows_the_cover_once_it_is_written(vrec, record_served):
    """Takes open beneath the visualiser, a take run and stopped elsewhere:
    GET /takes is not polled, so the list is read again once this page's
    cover is written, and shows it."""
    v = vrec(settings={"look": "Embers", "idle": 600}, init=[CHORD])
    p = v.page
    p.locator(".desk-rec-well").click()
    expect(p.locator("#desk-panel .desk-take-cover")).to_be_hidden()
    p.evaluate("() => document.dispatchEvent(new CustomEvent('sushi-rig:visualiser-set', { detail: { show: true } }))")
    v.shown()
    name = take_and_stop(record_served, p)
    cover_of(record_served, name)
    v.until("() => sushiRigVisualiser().covers === 1")
    expect(p.locator("#desk-panel .desk-take-cover-img")).to_have_attribute("src", address(record_served, name))
    expect(p.locator("#desk-panel .desk-take-cover")).to_be_visible()
    assert v.state()["phase"] == "shown", "nothing put the visualiser away"


def test_a_poll_the_recorder_missed_mid_take_is_not_a_stop_and_the_take_gets_its_cover(vrec, record_served):
    """The recorder does not answer one poll while the take runs (GET
    /record: unavailable, `no_recorder`): that is not the take stopping, so
    nothing is sent then; the take's real stop is, and its cover is kept."""
    v = vrec(settings={"look": "Embers"}, init=[CHORD])
    v.shown()
    p = v.page
    assert agent_client.ask(record_served.url, "POST", "/record/start", {})[0] == 200
    expect(p.locator(".desk-rec-state")).to_have_text(re.compile(r"^Recording"))
    record_served.recorder.link.down = "the recorder missed a poll"
    expect(p.locator(".desk-rec-state")).to_have_text(re.compile(r"^No recorder"))
    p.wait_for_timeout(300)
    assert cover_posts(v) == [] and v.state()["covers"] == 0, "nothing sent for a missed poll"
    record_served.recorder.link.down = None
    expect(p.locator(".desk-rec-state")).to_have_text(re.compile(r"^Recording"))
    assert agent_client.ask(record_served.url, "POST", "/record/stop")[0] == 200
    assert size_of(cover_of(record_served, FIRST)) == (512, 512)
    v.until("() => sushiRigVisualiser().covers === 1")
    assert len(cover_posts(v)) == 1, "one cover, sent at the real stop"


@pytest.mark.parametrize("named", ["another", "the same"])
def test_a_take_switched_between_polls_asks_no_cover_then_and_the_next_has_its_own(vrec, record_served, named):
    """Another page stops take 1 and starts take 2, under another name or
    take 1's own, in the same second, between two of this page's polls of
    GET /record: the page never sees no take running. Take 1 has ended all
    the same (by its name, or its `take_id`), but no cover is asked for it
    then: the agent has no take to give one while take 2 runs, and one
    asked then and let in by take 2's stop would be put on take 2's folder
    (#508's review). Take 2, whose `started_at` is take 1's, is asked its
    own cover at its stop, naming its `take_id`, and has it."""
    second_name = "riff" if named == "the same" else "riff-2"
    record_served.recorder.core.now = lambda: datetime(2026, 12, 19, 21, 58, tzinfo=timezone.utc)
    v = vrec(settings={"look": "Embers"}, init=[CHORD])
    v.shown()
    p = v.page
    polls, phase = [], {"hold": False}

    def record(route):
        if phase["hold"] and route.request.method == "GET":
            polls.append(route)
        else:
            route.continue_()

    p.route("**/record", record)
    assert agent_client.ask(record_served.url, "POST", "/record/start", {"name": "riff"})[0] == 200
    expect(p.locator(".desk-rec-state")).to_have_text(re.compile(r"^Recording"))
    p.wait_for_timeout(300)
    phase["hold"] = True
    for _ in range(200):  # the page's clock, so the held poll is seen as it comes
        if polls:
            break
        p.wait_for_timeout(50)
    assert polls, "the page's next poll of GET /record, held: none is out"
    assert agent_client.ask(record_served.url, "POST", "/record/stop")[0] == 200
    status, body = agent_client.ask(record_served.url, "POST", "/record/start", {"name": second_name})
    assert status == 200 and body["replaced"] is (named == "the same"), body
    second = body["take_id"]
    phase["hold"] = False
    with p.expect_response(lambda r: r.url.endswith("/record") and r.request.method == "GET"):
        for route in polls:
            route.continue_()
    # The polls answered by the agent itself again, not this thread, which
    # waits below without serving the page's routes.
    p.unroute("**/record")
    p.wait_for_timeout(1500)  # a cover would have been asked by now: a frame is taken at once
    assert cover_posts(v) == [], "no cover asked at the switch"
    assert v.state()["covers"] == 0
    expect(p.locator(".desk-rec-state")).to_have_text(re.compile(r"^Recording"))
    assert agent_client.ask(record_served.url, "POST", "/record/stop")[0] == 200
    assert size_of(cover_of(record_served, second_name)) == (512, 512)
    v.until("() => sushiRigVisualiser().covers === 1")
    assert cover_posts(v) == [f"{record_served.url}/record/cover?take={second_name}&take_id={second}"], cover_posts(v)
    covers = sorted(record_served.recorder.takes.rglob(COVER))
    assert covers == [record_served.recorder.takes / second_name / COVER], "take 2's alone"


def test_a_retake_under_the_same_name_in_the_same_second_gets_its_own_cover(vrec, record_served):
    """As the retake test, but both takes begin in the same second, so they
    share `started_at`: the page asks a take's cover once a take by its
    `take_id`, so the retake is asked its own too."""
    record_served.recorder.core.now = lambda: datetime(2026, 12, 19, 21, 58, tzinfo=timezone.utc)
    v = vrec(settings={"look": "Embers"}, init=[CHORD])
    v.shown()
    p = v.page
    for n in (1, 2):
        status, body = agent_client.ask(record_served.url, "POST", "/record/start", {"name": "riff"})
        assert status == 200, body
        expect(p.locator(".desk-rec-state")).to_have_text(re.compile(r"^Recording"))
        assert agent_client.ask(record_served.url, "POST", "/record/stop")[0] == 200
        expect(p.locator(".desk-rec-state")).to_have_text(re.compile(r"^Ready"))
        v.until(f"() => sushiRigVisualiser().covers === {n}")
        assert size_of(cover_of(record_served, "riff")) == (512, 512)
        for _ in range(100):  # the page's clock: this thread hears of its requests only while it waits on it
            if len(cover_posts(v)) >= n:
                break
            p.wait_for_timeout(50)
        assert cover_posts(v)[n - 1].endswith(f"take_id={body['take_id']}"), cover_posts(v)
    assert len(cover_posts(v)) == 2, ("one a take, the retake asked too", cover_posts(v))
    covers = sorted(record_served.recorder.takes.rglob(COVER))
    assert len(covers) == 2 and covers[0].relative_to(record_served.recorder.takes).parts[:2] == ("_archive", "riff")


def test_with_two_pages_drawing_the_first_cover_is_kept_and_the_other_refused(vrec, record_served):
    pages = [vrec(settings={"look": look}, init=[CHORD]) for look in ("Embers", "Bars")]
    answers = []
    for v in pages:
        v.shown()
        v.page.on("response", lambda r: answers.append(r.status) if "/record/cover" in r.url else None)
    take_and_stop(record_served, *(v.page for v in pages))
    kept = cover_of(record_served, FIRST)
    for v in pages:
        v.until("() => sushiRigVisualiser().covers === 1")
    deadline = time.monotonic() + 20
    while len(answers) < 2:
        assert time.monotonic() < deadline, answers
        pages[0].page.wait_for_timeout(50)
    assert sorted(answers) == [200, 409], "one written, the other refused: the first stays"
    assert (record_served.recorder.takes / FIRST / COVER).read_bytes() == kept
    for v in pages:
        expect(v.page.locator(".desk-rec-well")).to_have_attribute("data-cover", "true")
        assert plate_cover(v.page)["src"] == address(record_served, FIRST)


def test_with_the_visualiser_off_there_is_no_cover_and_nothing_fails(vrec, record_served):
    v = vrec(settings={"on": False})
    p = v.page
    name = take_and_stop(record_served, p)
    expect(p.locator(".desk-rec-state")).to_have_text("Ready · take 02")
    p.wait_for_timeout(1500)  # a poll or two after the stop
    assert cover_posts(v) == [] and v.state()["covers"] == 0
    assert not (record_served.recorder.takes / name / COVER).exists()
    expect(p.locator(".desk-rec-well")).to_have_attribute("data-cover", "false")
    assert plate_cover(p) == {"src": None, "shown": False, "width": None}
    status, now = agent_client.ask(record_served.url, "GET", "/record")
    assert now["last_take"] == {"name": name, "cover": None, "cover_v": None}


def test_a_visualiser_switched_off_during_the_take_gives_no_cover(vrec, record_served):
    """Shown while the take ran, then switched off (Help's switch, by its
    event): off is off, and the frame it kept as it went is not sent."""
    v = vrec(settings={"look": "Embers"}, init=[CHORD])
    v.shown()
    p = v.page
    assert agent_client.ask(record_served.url, "POST", "/record/start", {})[0] == 200
    expect(p.locator(".desk-rec-state")).to_have_text(re.compile(r"^Recording"))
    p.wait_for_timeout(300)
    p.evaluate("() => document.dispatchEvent(new CustomEvent('sushi-rig:visualiser-set', { detail: { update: { on: false } } }))")
    assert v.off()["kept"], "it kept its frame as it went"
    assert agent_client.ask(record_served.url, "POST", "/record/stop")[0] == 200
    expect(p.locator(".desk-rec-state")).to_have_text(re.compile(r"^Ready"))
    p.wait_for_timeout(1500)
    assert cover_posts(v) == [] and v.state()["covers"] == 0
    assert not (record_served.recorder.takes / FIRST / COVER).exists()


def test_a_visualiser_put_away_before_the_take_began_gives_no_cover(vrec, record_served):
    """Shown, then put away, and the take run and stopped after: its last
    frame is from before the take, so there is no cover. Nothing is drawn
    afresh for one."""
    v = vrec(settings={"look": "Embers", "idle": 600}, init=[CHORD])
    p = v.page
    p.evaluate("() => document.dispatchEvent(new CustomEvent('sushi-rig:visualiser-set', { detail: { show: true } }))")
    v.shown()
    p.mouse.move(200, 200)
    p.mouse.move(220, 210)
    assert v.off()["kept"]
    p.wait_for_timeout(50)
    assert agent_client.ask(record_served.url, "POST", "/record/start", {})[0] == 200
    expect(p.locator(".desk-rec-state")).to_have_text(re.compile(r"^Recording"))
    assert agent_client.ask(record_served.url, "POST", "/record/stop")[0] == 200
    expect(p.locator(".desk-rec-state")).to_have_text(re.compile(r"^Ready"))
    p.wait_for_timeout(1500)
    assert cover_posts(v) == [] and v.state()["covers"] == 0
    assert not (record_served.recorder.takes / FIRST / COVER).exists()


def a_take_a_restart_finishes(s, p):
    """A take running, then a rig brought up that finishes it, as the agent
    does: the command begun (the page reads no GET /record while one runs,
    so it does not see the stop), the take stopped, the rig down. Returns
    the take's name and what puts the rig back up; the page sees the take
    stopped only then."""
    assert agent_client.ask(s.url, "POST", "/record/start", {})[0] == 200
    expect(p.locator(".desk-rec-state")).to_have_text(re.compile(r"^Recording"))
    p.wait_for_timeout(300)
    on_loop(s, _set_busy(s.agent, "restart"))
    p.wait_for_timeout(1500)  # a poll that began before the command has answered
    status, body = agent_client.ask(s.url, "POST", "/record/stop")
    assert status == 200, body
    return body["name"], held_up(s)


def test_a_take_a_restart_finished_gets_no_cover_from_the_restarts_own_showing(vrec, record_served):
    """Not shown during the take: the showing for the rig being brought up
    draws on silence, after the take stopped, and gives no frame, drawing
    or kept as it goes, when the page sees the take stopped once the rig is
    back (#383's review)."""
    v = vrec(width=1280, height=800, settings={"look": "Embers", "idle": 600}, init=[CHORD])
    p = v.page
    name, end = a_take_a_restart_finishes(record_served, p)
    drawing_unheard(v)
    p.wait_for_timeout(1000)
    assert v.state()["covers"] == 0 and v.state()["kept"] is None
    end()
    expect(p.locator(".desk-rec-state")).to_have_text(re.compile(r"^Ready"))
    p.wait_for_timeout(1500)  # a poll or two after it saw the stop
    state = v.state()
    assert state["covers"] == 0 and state["kept"] is None, state["kept"]
    assert cover_posts(v) == []
    assert not (record_served.recorder.takes / name / COVER).exists()


def test_a_take_a_restart_finished_while_the_visualiser_heard_it_gets_the_frame_from_before_the_restart(
        vrec, record_served):
    """Shown and listening during the take: as the restart begins it keeps
    the frame it drew hearing the take, then draws on silence. That frame
    is the cover, not one of the silence after (#383's review)."""
    v = vrec(width=1280, height=800, settings={"look": "Embers"}, init=[CHORD])
    first = v.shown()
    assert first["cause"] == "idle" and first["session"]["listening"]
    p = v.page
    name, end = a_take_a_restart_finishes(record_served, p)
    v.until("() => { const v = sushiRigVisualiser(); return v.restarting && v.phase === 'shown' && !v.session.listening; }")
    kept = v.state()["kept"]
    assert kept and kept["side"] == 512, "kept as the restart began, still hearing"
    frames = v.state()["session"]["frames"]
    v.until(f"() => sushiRigVisualiser().session.drawing && sushiRigVisualiser().session.frames > {frames + 2}")
    end()
    v.off()
    png = cover_of(record_served, name)
    assert size_of(png) == (512, 512)
    v.until("() => sushiRigVisualiser().covers === 1")
    assert v.state()["kept"] == kept, "no frame of the silence kept after it"
    assert len(cover_posts(v)) == 1

def test_the_cover_box_holds_its_place_with_a_cover_and_without(browser, record_served):
    """Nothing on the Record plate moves, comes or goes as a cover comes and
    goes: the cover is the well's ground, not a part of its own. And the
    clock of a take of an hour still fits beside the meters."""
    page = DeskPage(browser, record_served)
    p = page.page
    name = take_and_stop(record_served, p)
    expect(p.locator(".desk-rec-state")).to_have_text("Ready · take 02")
    def covered(q):
        status, body = post_cover(record_served, name, png(512, 512))
        assert status == 200, body
        expect(q.locator(".desk-rec-well")).to_have_attribute("data-cover", "true")
        assert plate_cover(q)["shown"]

    def next_take(q):
        assert agent_client.ask(record_served.url, "POST", "/record/start", {})[0] == 200
        expect(q.locator(".desk-rec-state")).to_have_text(re.compile(r"^Recording"))
        expect(q.locator(".desk-rec-well")).to_have_attribute("data-cover", "false")

    def stopped(q):
        assert agent_client.ask(record_served.url, "POST", "/record/stop")[0] == 200
        expect(q.locator(".desk-rec-state")).to_have_text("Ready · take 03")

    controls = {"record plate": ".desk-record", "Record": ".desk-rec", "take well": ".desk-rec-well",
                "take state": ".desk-rec-state", "time": ".desk-rec-time",
                "meters": ".desk-rec-meters", "stems and space": ".desk-rec-foot"}
    assert_holds(p, controls, {"a cover": (covered, next_take), "recording": (lambda q: None, stopped)})
    for clock in ("59:59", "1:02:03"):
        assert p.evaluate("""(t) => { const e = document.querySelector('.desk-rec-time'); e.textContent = t;
          return e.scrollWidth <= e.clientWidth; }""", clock), clock
    page.close()


def post_cover(s, name, data):
    """POST /record/cover as curl would: the PNG as the body."""
    request = urllib.request.Request(f"{s.url}/record/cover?take={name}", data=data, method="POST",
                                     headers={"Content-Type": "image/png"})
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read())


def white_png(width=512, height=512):
    """A whole PNG, RGB, `width` by `height`, all white: the brightest
    cover a take can have."""
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    rows = b"".join(b"\x00" + b"\xff\xff\xff" * width for _ in range(height))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


def rgba_of(value):
    """(r, g, b, a) of a colour as a browser computes it, or as a sheet
    writes it with rgb()/rgba() or a hex."""
    value = value.strip()
    if value.startswith("#"):
        return tuple(int(value[i:i + 2], 16) for i in (1, 3, 5)) + (1.0,)
    parts = [float(x) for x in re.findall(r"[\d.]+", value)]
    return tuple(parts[:3]) + ((parts[3],) if len(parts) > 3 else (1.0,))


def over(top, under):
    """`top` laid over the opaque `under`, as a hex: what the eye sees."""
    a = top[3]
    return "#" + "".join(f"{round(a * t + (1 - a) * u):02X}" for t, u in zip(top[:3], under[:3]))


def layer(value, index):
    """The value of a background's layer `index` in a computed list, which
    repeats when it has fewer values than there are layers."""
    values, depth, start = [], 0, 0
    for at, ch in enumerate(value):
        depth += {"(": 1, ")": -1}.get(ch, 0)
        if ch == "," and depth == 0:
            values.append(value[start:at].strip())
            start = at + 1
    values.append(value[start:].strip())
    return values[index % len(values)]


@pytest.mark.usefixtures("desk_skin")
def test_the_record_wells_words_read_over_a_white_cover_in_each_skin(request, browser, record_served):  # noqa: F811
    """Reviews of #383's merge: over a bright cover the state line, the clock
    and the foot, in --muted, were under 3:1 against the shaded ground, and
    Glass's glow lightened the ground round each letter to under 4:1. Over
    an all-white cover, the brightest there is, the shade composited over it
    and each line's colour are 4.5:1 or more apart, in each skin, the foot in
    each of its tones (none, a warning, a refusal); and no shadow drawn round
    them is lighter than that ground. The shade is the skin's own (Rack's
    ground, Glass's lens), and the cover is filled as style.css says in
    both, which Glass's shorthand repeats."""
    skin = request.getfixturevalue("desk_skin")
    page = DeskPage(browser, record_served)
    p = page.page
    name = take_and_stop(record_served, p)
    status, body = post_cover(record_served, name, white_png())
    assert status == 200, body
    well = p.locator(".desk-rec-well")
    expect(well).to_have_attribute("data-cover", "true")
    expect(p.locator(".desk-rec-state")).to_have_text(re.compile(r"^Ready · "))
    # The foot's tone is the page's to set from the space left; each is set
    # here in turn and read at once, the page's own put back.
    got = p.evaluate("""() => { const w = document.querySelector('.desk-rec-well'), c = getComputedStyle(w);
      const look = s => { const e = getComputedStyle(w.querySelector(s)); return [e.color, e.textShadow]; };
      const foot = w.querySelector('.desk-rec-foot'), was = foot.getAttribute('data-tone');
      const lines = { state: look('.desk-rec-state'), time: look('.desk-rec-time') };
      for (const tone of ['', 'warn', 'over']) { foot.setAttribute('data-tone', tone); lines['foot ' + (tone || 'plain')] = look('.desk-rec-foot'); }
      if (was === null) foot.removeAttribute('data-tone'); else foot.setAttribute('data-tone', was);
      return { image: c.backgroundImage, size: c.backgroundSize, position: c.backgroundPosition, lines }; }""")
    shade_value = re.match(r"linear-gradient\((rgba?\([^)]*\))", got["image"])
    assert shade_value, got["image"]
    shade = rgba_of(shade_value.group(1))
    own = rack_names()["--cover-shade"] if skin == "rack" else glass_names()["--lens-cover"]
    assert shade[:3] == rgba_of(own)[:3] and abs(shade[3] - rgba_of(own)[3]) < 1e-3, (skin, shade, own)
    assert address(record_served, name) in layer(got["image"], 1)
    assert (layer(got["size"], 1), layer(got["position"], 1)) == ("cover", "50% 50%"), got
    ground = over(shade, (255, 255, 255))
    said = {line: round(contrast(over(rgba_of(colour), rgba_of(ground)), ground), 2)
            for line, (colour, _) in got["lines"].items()}
    under = {line: (got["lines"][line][0], ratio) for line, ratio in said.items() if ratio < 4.5}
    assert not under, (skin, ground, under)
    lighter = {line: shadow for line, (_, shadow) in got["lines"].items() if shadow != "none"
               for each in re.findall(r"rgba?\([^)]*\)", shadow)
               if luminance(over(rgba_of(each), rgba_of(ground))) > luminance(ground)}
    assert not lighter, (skin, ground, lighter)
    # And each line is the colour it is given: the words the skin's own
    # light, the foot's warning and refusal their own tones, the three tones
    # all apart (a rule that lightens one, written too wide, would take the
    # others: a low-space warning in a refusal's colour, readable still).
    light = rgba_of(rack_names()["--text"] if skin == "rack" else glass_names()["--lens-text"])[:3]
    want = {"state": light, "time": light, "foot plain": light,
            "foot warn": rgba_of(rack_names()["--accent-soft"])[:3],
            "foot over": rgba_of(rack_names()["--refused-light"])[:3]}
    seen = {line: rgba_of(got["lines"][line][0])[:3] for line in want}
    wrong = {line: (seen[line], want[line]) for line in want if seen[line] != want[line]}
    assert not wrong, (skin, wrong)
    feet = [seen[f"foot {tone}"] for tone in ("plain", "warn", "over")]
    assert len(set(feet)) == 3, (skin, feet)
    assert page.errors == []
    page.page.close()
