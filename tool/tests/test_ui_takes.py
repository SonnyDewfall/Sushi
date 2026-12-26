"""The takes on the page (#189): no list and no polling, one line naming the
takes folder, Open folder on the laptop itself, and a stop that names the
take, its folder and `take check`'s verdict.

Two layers, as test_ui.py has them: rig.js's decisions imported into a bare
page, then the rack and the stage driven in Chromium against a real agent
over the fake of `ui_fake.py` with a recorder (`Served(record=True)`), whose
takes are real folders in a temporary checkout.

What stands in for what. The fake agent is served on 127.0.0.1, so the page
is "on this machine"; "a phone" is `Served(peer=...)`, every request handed
to the agent as from a LAN address, which is all the agent can tell of one.
The file manager's opener is a stand-in: a small Python program that writes
down what it was given. Nothing here runs `xdg-open` or `gio open`, or opens
a folder on a desktop. The 15 s a notice that worked stays is passed on
Playwright's fake clock, paused once the page has loaded
(`test_ui_rigbin.pause_clock`), so it moves only as a test moves it.
"""

from __future__ import annotations

import json
import re
import sys

import pytest

pytest.importorskip("aiohttp")

from test_ui import (  # noqa: E402,F401
    FIRST, Watched, blank, browser, count_fetches, expect, no_sideways_scroll, record_served, rigjs, served,
    stage_page,
)
from test_ui_rigbin import pause_clock  # noqa: E402
from ui_fake import Served  # noqa: E402

PHONE = "192.168.1.23"


def opener_into(tmp_path, then="", exit_code=0):
    """A stand-in opener: writes its arguments to a file, runs `then`, exits."""
    seen = tmp_path / "opener-saw.json"
    script = (f"import json, sys\nopen({str(seen)!r}, 'w').write(json.dumps(sys.argv[1:]))\n"
              f"{then}\nsys.exit({exit_code})\n")
    return [sys.executable, "-c", script], seen


def rack(browser, served, width=1280, clock=False):
    page = Watched.__new__(Watched)
    page.asked, page.console, page.errors = [], [], []
    page.page = browser.new_page(viewport={"width": width, "height": 900})
    page.page.on("pageerror", lambda error: page.errors.append(str(error)))
    page.page.on("request", lambda r: page.asked.append(r.url[len(served.url):]))
    if clock:
        page.page.clock.install()
        count_fetches(page.page)
    page.page.goto(served.url + "/#rack")
    page.page.wait_for_selector("section.takes h2")
    if clock:
        pause_clock(page.page)
    return page


def takes_dir(served):
    return str(served.recorder.takes.resolve())


# --------------------------------------------------------------------------- #
# The decisions, pure (rig.js)
# --------------------------------------------------------------------------- #

def test_the_takes_line_names_the_folder_and_offers_open_only_on_this_machine(blank):
    out = rigjs(blank, """
      const health = (takes) => ({ok: true, body: {agent: {takes}, rig: {}}});
      const here = health({dir: '/home/p/sushi-rig-takes', can_open: true});
      return {
        here: R.takesFolder(here),
        opening: R.takesFolder(here, {pending: true}).button,
        phone: R.takesFolder(health({dir: '/home/p/sushi-rig-takes', can_open: false})),
        older: R.takesFolder(health(undefined)),
        down: R.takesFolder({ok: false, reason: 'x'}),
        opened: R.openFolderOutcome({ok: true, body: {said: 'xdg-open opened /home/p/sushi-rig-takes'}}),
        refused: R.openFolderOutcome({ok: false, status: 409, reason: 'nothing here opens a folder', code: 'no_opener'}),
        call: R.OPEN_FOLDER_CALL,
      };""")
    assert out["here"] == {"dir": "/home/p/sushi-rig-takes", "button": {"label": "Open folder", "disabled": False},
                           "result": None}
    assert out["opening"] == {"label": "Opening…", "disabled": True}
    assert out["phone"]["dir"] == "/home/p/sushi-rig-takes" and out["phone"]["button"] is None, "the path, no button"
    assert out["older"]["dir"] is None and out["older"]["button"] is None, "an agent that does not say offers nothing"
    assert out["down"]["button"] is None
    assert out["opened"] == {"ok": True, "title": "Opened the takes folder", "text": "xdg-open opened /home/p/sushi-rig-takes"}
    assert out["refused"] == {"ok": False, "title": "Not opened", "reason": "nothing here opens a folder", "code": "no_opener"}
    assert out["call"] == {"path": "/takes/open", "json": {}}


def test_a_stop_names_the_take_its_folder_and_a_broken_take_is_not_ok(blank):
    out = rigjs(blank, """
      return [
        R.recordOutcome("stop", {ok: true, body: {name: "riff", folder: "/t/riff", seconds: 64, stems: [{}, {}], problems: []}}),
        R.recordOutcome("stop", {ok: true, body: {name: "late", folder: "/t/late", seconds: 3, stems: [{}],
          problems: ["the recorder lost audio 1 time(s), 5.3 ms in all"]}}),
        R.recordOutcome("stop", {ok: false, status: 502, reason: "stop failed for cut: no engine", code: "failed",
          body: {name: "cut", folder: "/t/cut", seconds: null, stems: [], problems: []}}),
        R.recordOutcome("stop", {ok: true, body: {name: "lossy", folder: "/t/lossy", seconds: 125, stems: [{}], lost_ms: 5.3,
          problems: ["the recorder lost audio 1 time(s), 5.3 ms in all — the stems are still aligned"]}}),
        R.recordOutcome("stop", {ok: true, body: {name: "cut2", folder: "/t/cut2", seconds: 48, stems: [{}], lost_ms: 0,
          problems: ["this take was never finished — the rig stopped mid-take", "x"]}}),
        R.recordOutcome("stop", {ok: false, status: 502, reason: "unread stopped, but could not be read back: OSError: gone",
          code: "failed", body: {name: "unread", folder: "/t/unread", seconds: null, stems: [{}], summary_error: "OSError: gone",
          problems: ["the take stopped, but could not be read back to check it: OSError: gone; `sushi-rig take check /t/unread` says more"]}}),
        R.recordOutcome("stop", {ok: false, status: 502, reason: "stop failed for torn: engine died", code: "failed",
          body: {name: "torn", folder: "/t/torn", seconds: 2, stems: [{}], problems: ["this take was never finished"]}}),
      ];""")
    assert out[0] == {"ok": True, "title": "Recorded riff", "text": "1:04 · Whole · 2 stems · nothing lost",
                      "reason": None, "folder": "/t/riff"}
    assert out[1]["ok"] is False and out[1]["folder"] == "/t/late"
    assert out[1]["text"] == "0:03 · 1 problem: the recorder lost audio 1 time(s), 5.3 ms in all"
    assert out[2]["ok"] is False and out[2]["reason"] == "stop failed for cut: no engine", "a failed stop says why"
    assert out[2]["text"] is None, "a failed stop is never called whole, nor anything else take check did not find"
    assert out[3]["text"] == ("2:05 · 1 problem · 5.3 ms of audio lost: the recorder lost audio 1 time(s), 5.3 ms in "
                              "all — the stems are still aligned")
    assert out[4]["text"] == "0:48 · 2 problems: this take was never finished — the rig stopped mid-take"
    assert out[5]["text"].startswith("1 problem: the take stopped, but could not be read back to check it")
    assert out[5]["reason"] is None, "the read-back failure is said once, by the problem"
    assert (out[6]["text"], out[6]["reason"]) == ("0:02 · 1 problem: this take was never finished",
                                                  "stop failed for torn: engine died"), "both, when they differ"


# --------------------------------------------------------------------------- #
# The rack
# --------------------------------------------------------------------------- #


# --------------------------------------------------------------------------- #
# A take stopping
# --------------------------------------------------------------------------- #


