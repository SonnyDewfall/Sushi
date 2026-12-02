"""The desk (`#desk`): the new screen's frame, built beside the rack and the
stage (the UI plan of 2 Dec 2026, its pull request 3).

Three parts, as the other UI tests are laid out. First rig.js's decisions
for it (`R.desk*`), imported into a bare page and called: the Status plate's
six lamps from /health and /live, the Rig plate's name and word, the Load
plate, the Mode plate held in place, Undo's key, and the message line. Then
the screen in Chromium at 1280x800 against a real agent over the stand-in
rig (`ui_fake`): its plates and what they say, Master, Mute, Undo and its
second press, the message line cut and never grown, and the old screens
left as they were. Last, the rule the screen is built to (REAL-RIG.md
section 3, "nothing moves"): `assert_holds` with its strict defaults walks
the desk through every state the plan names, on the harder stand-in and the
plain one, and finds nothing.

Not here: the real rig, a phone (the desk is not laid out for one yet), and
the regions under the message line, which are empty frames until the pull
requests that fill them.
"""

from __future__ import annotations

import asyncio
import re
import time
from pathlib import Path

import pytest

from layout_hold import assert_holds
from test_ui import Page, blank, browser, expect, rigjs, served  # noqa: F401
from ui_fake import Served, harder_rig

from sushi_rig import agent_client
from sushi_rig.live import LiveError
from sushi_rig.supervisor import exit_record

UP = {"running": True, "config_name": "electric_board", "pgid": 4242, "started_at": "2026-12-02T20:00:00+00:00",
      "uptime_seconds": 720, "rig": "electric_board", "children": {}}


def health(rig=None, **agent):
    return {"ok": True, "status": 200, "body": {"rig": UP if rig is None else rig, "agent": agent}}


def crash(name, **more):
    return {"name": name, "label": name, "pid": 4300, "returncode": 1, "signal": None, "at": "2026-12-02T21:00:00+00:00",
            "phase": "running", "config_name": "electric_board", "log": None, "pgid": UP["pgid"],
            "started_at": UP["started_at"], **more}


def lamps(page, h, live=None):
    """{key: (state, word)} and the lamps in order, for `h`."""
    got = rigjs(page, "return R.deskLamps(arg.h, arg.live);", {"h": h, "live": live})
    return {lamp["key"]: (lamp["state"], lamp["word"]) for lamp in got}, got


LIVE_OK = {"ok": True, "status": 200, "body": {}}


# --------------------------------------------------------------------------- #
# rig.js: the decisions
# --------------------------------------------------------------------------- #

def test_the_six_lamps_are_always_the_same_six_in_the_same_order(blank):
    cases = [None, {"ok": False, "status": 0, "reason": "the agent did not answer (Failed to fetch)"},
             health(), health(rig={"running": False}), health(busy="switch"),
             health(supervisor={"problems": [{"kind": "stuck", "message": "x"}]})]
    for h in cases:
        _, got = lamps(blank, h, LIVE_OK)
        assert [(l["key"], l["label"]) for l in got] == [
            ("agent", "Agent"), ("engine", "Engine"), ("amp", "Amp"), ("links", "Links"), ("pedals", "Pedals"),
            ("record", "Record")]
        for lamp in got:
            # A label is a word; a word is one or two; the whole is the title.
            assert len(lamp["label"].split()) == 1 and 1 <= len(lamp["word"].split()) <= 2, lamp
            assert lamp["state"] in ("ok", "bad", "off") and lamp["title"].startswith(lamp["label"]), lamp


def test_green_when_the_rig_is_up_and_nothing_is_wrong(blank):
    by, _ = lamps(blank, health(midi={"state": "listening"}), LIVE_OK)
    assert by == {"agent": ("ok", "answering"), "engine": ("ok", "running"), "amp": ("off", "none"),
                  "links": ("ok", "made"), "pedals": ("ok", "heard"), "record": ("ok", "ready")}
    with_amp, _ = lamps(blank, health(rig={**UP, "amp_model": "amp/models/neve2.nam",
                                            "children": {"amp": {"pid": 9, "alive": True}}}), LIVE_OK)
    assert with_amp["amp"] == ("ok", "running")
    # Pedals not plugged in, or no pedals at all, are dark, not red.
    absent, _ = lamps(blank, health(midi={"state": "absent", "reason": "no pedal is connected: FBV"}), LIVE_OK)
    assert absent["pedals"] == ("off", "not connected")


def test_dark_when_off_and_the_agent_red_when_it_does_not_answer(blank):
    down, _ = lamps(blank, health(rig={"running": False, "verdict": "absent"}))
    assert down == {"agent": ("ok", "answering"), "engine": ("off", "off"), "amp": ("off", "off"),
                    "links": ("off", "off"), "pedals": ("off", "off"), "record": ("off", "off")}
    gone, got = lamps(blank, {"ok": False, "status": 0, "reason": "the agent did not answer (Failed to fetch)"})
    assert gone["agent"] == ("bad", "not answering") and "Failed to fetch" in got[0]["title"]
    assert all(gone[k] == ("off", "not known") for k in ("engine", "amp", "links", "pedals", "record"))
    asking, _ = lamps(blank, None)
    assert set(asking.values()) <= {("off", "asking"), ("off", "not known")}


def test_each_fault_lights_its_own_lamp_red_with_its_words_in_the_title(blank):
    rig_amp = {**UP, "amp_model": "amp/models/neve2.nam", "children": {"amp": {"pid": 9, "alive": True}}}
    cases = [
        (health(supervisor={"crashed": [crash("sushi")]}), "engine", "exited"),
        (health(supervisor={"crashed": [crash("group holder")]}), "engine", "exited"),
        (health(supervisor={"crashed": [crash("amp")]}), "amp", "exited"),
        (health(supervisor={"crashed": [crash("qpwgraph")]}), "links", "exited"),
        (health(supervisor={"crashed": [crash("recorder")]}), "record", "exited"),
        (health(supervisor={"crashed": [crash("vistap")]}), "agent", "exited"),
        (health(supervisor={"problems": [{"kind": "stuck", "message": "the holder of x exited"}]}), "agent", "a problem"),
        (health(last_error={"kind": "lifecycle", "command": ["up", "x"], "message": "Sushi exited during startup"}),
         "agent", "last error"),
        # A failed read of Sushi while /live is failing: the engine's.
        (health(last_error={"kind": "live", "command": ["GET", "/live"],
                            "message": "the rig is up but Sushi is not reachable: gone"}), "engine", "not answering",
         {"ok": False, "status": 503, "reason": "Sushi is not reachable"}),
        (health(last_error={"kind": "live", "command": ["POST", "/live/parameter"], "message": "refused"}),
         "agent", "last error"),
        (health(stuck_live_calls=2), "engine", "stuck"),
        (health(amp_wiring={"wired": False, "problems": ["NAM:Input is not linked"]}), "amp", "not wired"),
        (health(warnings=["2 link(s) in x.qpwgraph were not made"]), "links", "not made"),
        (health(midi={"state": "failed", "problem": "the port is gone"}), "pedals", "failed"),
        (health(rig={**UP, "children": {"recorder": {"pid": 7, "alive": False}}}), "record", "not running"),
        # REAL-RIG.md: the AMP tile said "Neve 2" while the amp had not
        # started. Here a model named and "No amp" warned: red, not running.
        (health(rig=rig_amp, warnings=["NO AMP: amp did not start: carla exited"]), "amp", "not started"),
    ]
    for h, key, word, *live in cases:
        by, got = lamps(blank, h, live[0] if live else LIVE_OK)
        assert by[key] == ("bad", word), (key, by)
        assert [k for k, (state, _) in by.items() if state == "bad"] == [key], by
        lamp = next(l for l in got if l["key"] == key)
        if live and live[0] and not live[0]["ok"]:
            # /live failing and the agent's record of it: one fault, both said.
            assert "Sushi did not answer" in lamp["title"] and "Last error (GET /live)" in lamp["title"]
        assert lamp["title"].startswith(f"{lamp['label']}: {word}.\n"), lamp["title"]
    # Sushi not answering /live, whatever the agent's record says.
    by, got = lamps(blank, health(), {"ok": False, "status": 503, "reason": "SushiUnavailableError: ('failed to connect')"})
    assert by["engine"] == ("bad", "not answering") and "SushiUnavailableError" in got[1]["title"]


def test_two_faults_on_one_lamp_are_counted_and_an_earlier_runs_crash_is_not_red(blank):
    two = health(supervisor={"problems": [{"kind": "a", "message": "one"}, {"kind": "b", "message": "two"}]})
    by, got = lamps(blank, two, LIVE_OK)
    assert by["agent"] == ("bad", "2 problems") and "one" in got[0]["title"] and "two" in got[0]["title"]
    earlier = health(supervisor={"crashed": [crash("recorder", pgid=7001)]})
    by, got = lamps(blank, earlier, LIVE_OK)
    assert by["record"] == ("ok", "ready") and by["agent"] == ("ok", "answering")
    assert "Over now:" in got[0]["title"] and "earlier run" in got[0]["title"]
    # A failed read the agent still keeps once Sushi answers again (found
    # making the owner's screenshots: the engine lamp stayed red through a
    # switch after the engine came back), or while busy and /live unread:
    # over, so not lit, and said in the Agent's title.
    stale = {"kind": "live", "command": ["GET", "/live"], "message": "the rig is up but Sushi is not reachable: gone"}
    for h, live in ((health(last_error=stale), LIVE_OK), (health(last_error=stale, busy="switch"), None)):
        by, got = lamps(blank, h, live)
        assert all(state != "bad" for state, _ in by.values()), by
        assert "Over now:\nPast: Last error (GET /live)" in got[0]["title"]
    # The retired tuner's record is passed over, as on the rack.
    by, _ = lamps(blank, health(supervisor={"crashed": [crash("fmit")]}), LIVE_OK)
    assert all(state != "bad" for state, _ in by.values())


def test_while_the_agent_is_busy_what_it_cannot_read_is_dark_and_a_crash_still_red(blank):
    by, got = lamps(blank, health(busy="switch"))
    assert by["engine"] == ("off", "switching") and by["agent"] == ("ok", "answering")
    assert "not read while the agent is switching" in got[1]["title"]
    by, _ = lamps(blank, health(busy="switch", supervisor={"crashed": [crash("amp")]}))
    assert by["amp"] == ("bad", "exited")


def test_the_rig_plate_never_reads_rig(blank):
    got = rigjs(blank, """
      const pending = {op: 'switch', name: 'electric-delay'};
      const named = (h, opts = {}) => R.deskRig(h, {ok: true, status: 200, body: {}}, opts);
      const noName = {...arg.h.body.rig, config_name: undefined};
      const busy = (rig) => ({ok: true, status: 200, body: {rig, agent: {busy: 'switch'}}});
      return {
        up: named(arg.h),
        mine: named(busy(arg.h.body.rig), {last: 'electric_board', pending}),
        nameless: named(busy(noName), {last: 'electric_board'}),
        unknown: named(busy(noName)),
        starting: named({ok: true, status: 200, body: {rig: {running: false}, agent: {busy: 'up'}}}, {last: 'clean'}),
        gone: named({ok: false, status: 0, reason: 'the agent did not answer'}, {last: 'electric_board'}),
        first: R.deskRig(null, null),
        down: named({ok: true, status: 200, body: {rig: {running: false, message: 'No rig is running.'}, agent: {}}}, {last: 'clean'}),
        problem: named({...arg.h, body: {...arg.h.body, agent: {supervisor: {problems: [{message: 'x'}]}}}}),
      };""", {"h": health()})
    assert (got["up"]["name"], got["up"]["word"], got["up"]["tone"]) == ("electric_board", "Up 12 min", "ok")
    # Switched from this page: the rig it goes to, and from where, in the title.
    assert (got["mine"]["name"], got["mine"]["word"], got["mine"]["tone"]) == ("electric-delay", "Switching", "busy")
    assert got["mine"]["title"] == "Switching from electric_board to electric-delay"
    # REAL-RIG.md: switching, /health named no rig, and the header read "rig".
    assert (got["nameless"]["name"], got["nameless"]["word"]) == ("electric_board", "Switching")
    assert got["unknown"]["name"] == "—"
    assert (got["starting"]["name"], got["starting"]["word"]) == ("clean", "Starting")
    assert (got["gone"]["name"], got["gone"]["word"], got["gone"]["tone"]) == ("electric_board", "Not answering", "bad")
    assert (got["first"]["name"], got["first"]["tone"]) == ("—", "off")
    assert (got["down"]["name"], got["down"]["word"], got["down"]["tone"]) == ("clean", "Off", "off")
    assert (got["problem"]["word"], got["problem"]["tone"]) == ("Up 12 min", "bad")
    assert all(view["name"] != "rig" for view in got.values())


def test_busy_is_said_in_a_word_never_in_the_agents_own(blank):
    got = rigjs(blank, "return ['up', 'down', 'restart', 'switch', 'amp_model', 'rig file edit', null].map(R.busyWord);")
    assert got == ["Starting", "Stopping", "Restarting", "Switching", "Amp loading", "Busy", None]


def test_the_load_plate_shows_the_racks_load_and_xruns_and_says_when_they_are_bad(blank):
    got = rigjs(blank, """
      const body = (total, warn = 0.7) => ({ok: true, status: 200, body: {nodes: [{name: 'sushi', load: total, xruns: 3}],
        missing: [], budget: {quantum: 1024, rate: 48000, block_ms: 21.333}, drivers: ['x'], total_load: total, warn_at: warn}});
      const step = R.xrunsStep(null, body(0.26).body);
      const rising = {seen: {last: {}, count: 4}, added: 2};
      return {
        fine: R.deskLoad(R.loadTiles(body(0.26), true, step)),
        near: R.deskLoad(R.loadTiles(body(0.8), true, step)),
        over: R.deskLoad(R.loadTiles(body(1.23), true, rising)),
        past: R.deskLoad(R.loadTiles(body(12.345), true, {seen: {last: {}, count: 123456}, added: 1})),
        edge: R.deskLoad(R.loadTiles(body(9.99), true, {seen: {last: {}, count: 9999}, added: 0})),
        down: R.deskLoad(R.loadTiles(null, false, null)),
        none: R.deskLoad(null),
      };""")
    assert (got["fine"]["load"], got["fine"]["xruns"], got["fine"]["loadTone"], got["fine"]["xrunsTone"]) == \
        ("26%", "0 xruns", "", "")
    assert got["fine"]["title"].startswith("Load 26% · of 21.3 ms · sushi 26%") and "\nXruns 0 · since opened" in got["fine"]["title"]
    assert got["near"]["loadTone"] == "bad"
    assert (got["over"]["load"], got["over"]["xruns"], got["over"]["loadTone"], got["over"]["xrunsTone"]) == \
        ("123%", "4 xruns", "bad", "bad")
    # The widest it shows: past them, a bound, and the count in the title.
    assert (got["edge"]["load"], got["edge"]["xruns"]) == ("999%", "9999 xruns")
    assert (got["past"]["load"], got["past"]["xruns"]) == (">999%", ">9999 xruns")
    assert "Load 1235%" in got["past"]["title"] and "Xruns 123456" in got["past"]["title"]
    assert (got["down"]["load"], got["down"]["xruns"], got["down"]["loadTone"]) == ("—", "— xruns", "off")
    assert got["none"] == got["down"]


def test_the_mode_plate_shows_the_lock_and_says_why_it_is_held(blank):
    got = rigjs(blank, "return [R.deskMode(true), R.deskMode(false)];")
    assert [(m["play"]["lit"], m["edit"]["lit"]) for m in got] == [(True, False), (False, True)]
    for m in got:
        for key in ("play", "edit"):
            assert m[key]["title"].startswith("Play and Edit come next. Until then this shows the lock")


def test_undo_asks_on_its_own_key_and_the_line_only_tells(blank):
    got = rigjs(blank, """
      const view = R.undoButton({ok: true, body: {next: {seq: 3, kind: 'live', label: 'bypass delay', op: 'bypass'}}});
      return {plain: R.deskUndo(view), nothing: R.deskUndo(R.undoButton({ok: true, body: {next: null}})),
              drop: R.deskUndo(view, 'drop'), restart: R.deskUndo(view, 'restart')};""")
    assert got["plain"] == {"label": "Undo", "disabled": False, "armed": False, "tell": None, "title": "Undo bypass delay"}
    assert (got["nothing"]["label"], got["nothing"]["disabled"], got["nothing"]["title"]) == ("Undo", True, "Nothing to undo")
    assert (got["drop"]["label"], got["drop"]["armed"], got["drop"]["tell"]) == ("Undo?", True, "Undo again drops the unsaved changes")
    assert got["restart"]["tell"] == "Undo again restarts the rig"
    # The line tells; it never puts a question to the player.
    assert not got["drop"]["tell"].endswith("?") and not got["restart"]["tell"].endswith("?")


def test_the_message_line_says_the_newest_thing_and_keeps_all_of_it_for_its_title(blank):
    got = rigjs(blank, """
      const items = [{id: 'a', ok: true, title: 'Unmuted', n: 1, at: 10},
                     {id: 'b', ok: false, title: 'Not changed: master · gain', said: 'the agent did not answer',
                      detail: 'the agent did not answer (Failed to fetch)', n: 3, at: 30},
                     {id: 'c', ok: true, title: 'Muted', tone: 'bad', n: 2, at: 20}];
      return {
        newest: R.deskMessage(items),
        muted: R.deskMessage(items.filter((i) => i.id !== 'b')),
        busy: R.deskMessage(items, {busy: 'Undoing…'}),
        ask: R.deskMessage(items, {busy: 'Undoing…', ask: {tell: 'Undo again restarts the rig', at: 40}}),
        rest: R.deskMessage([]),
      };""")
    assert got["newest"] == {"text": "Not changed: master · gain · the agent did not answer",
                             "title": "Not changed: master · gain · the agent did not answer\nthe agent did not answer (Failed to fetch)",
                             "tone": "bad", "at": 30}
    assert (got["muted"]["text"], got["muted"]["tone"]) == ("Muted", "bad")
    assert (got["busy"]["text"], got["busy"]["tone"]) == ("Undoing…", "busy")
    assert (got["ask"]["text"], got["ask"]["tone"], got["ask"]["at"]) == ("Undo again restarts the rig", "bad", 40)
    assert got["rest"] == {"text": "", "title": "", "tone": "rest", "at": None}


def test_each_red_lamp_is_said_once_on_the_line_under_its_own_id(blank):
    got = rigjs(blank, """
      const one = R.deskLamps(arg.one, {ok: true, body: {}});
      const two = R.deskLamps(arg.two, {ok: true, body: {}});
      return {one: R.deskLampItems(one), again: R.deskLampItems(R.deskLamps(arg.one, {ok: true, body: {}})),
              two: R.deskLampItems(two), none: R.deskLampItems(R.deskLamps(arg.fine, {ok: true, body: {}}))};""",
        {"one": health(supervisor={"problems": [{"kind": "a", "message": "one"}]}),
         "two": health(supervisor={"problems": [{"kind": "a", "message": "one"}, {"kind": "b", "message": "two"}]}),
         "fine": health()})
    assert [(i["title"], i["ok"]) for i in got["one"]] == [("Agent: a problem", False)]
    assert "The rig's supervisor: one" in got["one"][0]["detail"]
    assert got["again"][0]["id"] == got["one"][0]["id"], "the same fault keeps its id, so its place and time"
    assert [i["title"] for i in got["two"]] == ["Agent: 2 problems"] and got["two"][0]["id"] != got["one"][0]["id"]
    assert got["none"] == []


# --------------------------------------------------------------------------- #
# The screen
# --------------------------------------------------------------------------- #

PLATES = ["Rig", "Status", "Load", "Master", "Mute", "Mode"]
REGIONS = ["Tuner", "Song", "Record", "Rack", "Mix"]


def until(check, timeout=10.0):
    deadline = time.monotonic() + timeout
    while not check():
        assert time.monotonic() < deadline, "not within the time"
        time.sleep(0.05)


def desk_page(browser, s, width=1280, height=800):
    """`#desk` over `s`, drawn, with the visualiser off in this browser (as
    the rack's layout tests turn it off: it is not a state under test)."""
    page = Page(browser, s.url + "/#desk", width=width, height=height)
    p = page.page
    p.evaluate("() => localStorage.setItem('sushi-rig.visualiser', JSON.stringify({ on: false }))")
    p.reload()
    expect(p.locator(".desk-rig-word")).to_have_text(re.compile(r"^Up "))
    expect(p.locator(".desk-load-value")).to_have_text(re.compile(r"^\d+%$"))
    return page


def lamp(p, key):
    return p.locator(f'.desk-lamp[data-lamp="{key}"]')


def test_the_desk_is_its_own_screen_with_six_plates_and_three_empty_regions(browser):
    with Served(harder_rig()) as s:
        page = desk_page(browser, s)
        p = page.page
        top = p.locator(".desk-top > .desk-plate")
        expect(top).to_have_count(6)
        assert [top.nth(i).get_attribute("aria-label") for i in range(6)] == PLATES
        assert [top.nth(i).locator(".desk-legend").inner_text() for i in range(6)] == [w.upper() for w in PLATES]
        under = p.locator(".desk-body .desk-plate")
        assert [under.nth(i).get_attribute("aria-label") for i in range(5)] == REGIONS
        # The regions are frames and nothing else: a legend of one word.
        for i in range(5):
            assert under.nth(i).inner_text().strip().lower() == REGIONS[i].lower()
        # The mock-up's widths, and one screen: nothing scrolls.
        widths = p.evaluate("() => [...document.querySelectorAll('.desk-top > .desk-plate')].map((e) => e.getBoundingClientRect().width)")
        assert widths == [372, 270, 126, 180, 104, 136]
        assert p.evaluate("() => [document.documentElement.scrollWidth, document.documentElement.scrollHeight]") == [1280, 800]
        # The Rig plate: the rig's name and state, green; the lamps lit.
        expect(p.locator(".desk-rig-name")).to_have_text("electric_board")
        expect(p.locator(".desk-rig-word")).to_have_text("Up 12 min")
        expect(p.locator(".desk-rig-well")).to_have_attribute("data-tone", "ok")
        assert p.evaluate("() => getComputedStyle(document.querySelector('.desk-rig-word')).color") == "rgb(127, 178, 74)"
        states = {k: lamp(p, k).get_attribute("data-state") for k in ("agent", "engine", "amp", "links", "pedals", "record")}
        assert states == {"agent": "ok", "engine": "ok", "amp": "off", "links": "ok", "pedals": "off", "record": "ok"}
        # The lamps never show the agent's words, only their names.
        assert p.locator(".desk-lamps").inner_text().split() == ["Agent", "Engine", "Amp", "Links", "Pedals", "Record"]
        expect(lamp(p, "engine")).to_have_attribute("title", "Engine: Sushi is running and answers.")
        # Mode: the lock, locked as a page opens, is Play; held, and says why.
        expect(p.locator(".desk-play")).to_have_class(re.compile(r"\blit\b"))
        expect(p.locator(".desk-edit")).not_to_have_class(re.compile(r"\blit\b"))
        expect(p.locator(".desk-play")).to_have_attribute("aria-disabled", "true")
        expect(p.locator(".desk-play")).to_have_attribute("title", re.compile(r"^Play and Edit come next"))
        # The visualiser's settings line is the old screens', not the desk's.
        expect(p.locator("footer.visualiser-settings")).to_be_hidden()
        page.close()


def test_the_old_screens_are_as_they_were_beside_it(browser, served):
    page = Page(browser, served.url + "/#rack")
    p = page.page
    p.wait_for_selector("article.unit")
    expect(p.locator(".desk-screen")).to_have_count(0)
    p.evaluate("() => { location.hash = '#desk'; }")
    expect(p.locator(".desk-screen")).to_have_count(1)
    expect(p.locator("header.bar")).to_have_count(0)
    p.evaluate("() => { location.hash = '#rack'; }")
    expect(p.locator("header.bar .mute-all")).to_be_visible()
    expect(p.locator(".desk-screen")).to_have_count(0)
    expect(p.locator("footer.visualiser-settings")).to_be_visible()
    assert p.evaluate("() => document.documentElement.classList.contains('on-desk')") is False
    p.evaluate("() => { location.hash = '#stage'; }")
    expect(p.locator(".stage-screen")).to_have_count(1)
    page.close()


def test_load_is_never_crushed_and_reads_red_over_its_budget(browser):
    """REVIEW.md 19 and 20: the rack's LOAD and XRUNS tiles squeezed to "LO"
    and "XR". On the desk they have a plate of their own; at 1280 and wider,
    their widest values fit whole."""
    with Served(harder_rig()) as s:
        for width in (1280, 1920):
            page = desk_page(browser, s, width=width, height=900)
            p = page.page
            fits = "(e) => e.scrollWidth <= e.clientWidth && e.getBoundingClientRect().right <= e.parentElement.getBoundingClientRect().right"
            assert p.locator(".desk-load-value").evaluate(fits) and p.locator(".desk-xruns").evaluate(fits)
            assert p.locator(".desk-load").bounding_box()["width"] == 126

            samples = []

            def over(route):
                # The widest values the plate shows: 999% and 9999 xruns,
                # then past them. Each sample adds to the nodes' xruns.
                answer = route.fetch()
                body = answer.json()
                samples.append(1)
                body["total_load"] = 9.99 if len(samples) < 3 else 12.0
                for i, node in enumerate(body["nodes"]):
                    node["xruns"] = 0 if i or len(samples) == 1 else 9999 if len(samples) == 2 else 99999
                route.fulfill(response=answer, json=body)

            p.route("**/rig/load", over)
            expect(p.locator(".desk-load-value")).to_have_text("999%")
            expect(p.locator(".desk-load-value")).to_have_attribute("data-tone", "bad")
            expect(p.locator(".desk-xruns")).to_have_text("9999 xruns")
            assert p.locator(".desk-load-value").evaluate(fits) and p.locator(".desk-xruns").evaluate(fits)
            assert p.locator(".desk-load-well").get_attribute("title").startswith("Load 999% · over budget")
            expect(p.locator(".desk-load-value")).to_have_text(">999%")
            expect(p.locator(".desk-xruns")).to_have_text(">9999 xruns")
            assert p.locator(".desk-load-value").evaluate(fits) and p.locator(".desk-xruns").evaluate(fits)
            p.unroute_all(behavior="wait")
            page.close()


def test_master_sets_the_masters_level_as_the_racks_does(browser):
    with Served(save=True) as s:
        page = desk_page(browser, s)
        p = page.page
        master = p.locator(".desk-master").get_by_role("group", name="Master volume")
        field = master.get_by_role("textbox", name="Master volume value")
        expect(field).to_have_value("0.0 dB")
        field.click()
        p.keyboard.type("-9")
        p.keyboard.press("Enter")
        until(lambda: abs(s.rig.info["master"]["gain"]["value"] - 111 / 144) < 1e-6)
        expect(p.locator(".desk-undo")).to_have_attribute("title", "Undo master gain")
        expect(p.locator(".desk-undo")).to_be_enabled()
        slider = master.get_by_role("slider", name="Master volume")
        slider.focus()
        p.keyboard.press("ArrowUp")
        expect(field).to_have_value("−8.5 dB")
        until(lambda: abs(s.rig.info["master"]["gain"]["value"] - 111.5 / 144) < 1e-6)
        page.close()


def test_mute_mutes_the_master_and_lights_red_and_unmute_brings_it_back(browser):
    with Served(save=True) as s:
        page = desk_page(browser, s)
        p = page.page
        key = p.locator(".desk-mute")
        expect(key).to_have_text("Mute")
        expect(key).to_have_attribute("aria-pressed", "false")
        key.click()
        until(lambda: s.rig.info["master"]["mute"]["value"] == 1.0)
        expect(key).to_have_attribute("aria-pressed", "true")
        expect(key).to_have_class(re.compile(r"\blit\b"))
        expect(key).to_have_text("Mute")
        expect(key).to_have_attribute("aria-label", "Unmute")
        expect(p.locator(".desk-msg-text")).to_have_text("Muted")
        expect(p.locator(".desk-msg")).to_have_attribute("data-tone", "bad")
        expect(p.locator(".desk-master .volume")).to_have_class(re.compile(r"\bis-muted\b"))
        key.click()
        until(lambda: s.rig.info["master"]["mute"]["value"] == 0.0)
        expect(key).to_have_attribute("aria-pressed", "false")
        expect(p.locator(".desk-msg-text")).to_have_text("Unmuted")
        expect(p.locator(".desk-msg")).to_have_attribute("data-tone", "ok")
        # A pedal's mute (D), seen from the agent: the key follows.
        agent_client.ask(s.url, "POST", "/rig/mute", {"muted": True})
        expect(key).to_have_attribute("aria-pressed", "true")
        page.close()


def test_undo_takes_back_the_last_change_and_says_so_on_the_line(browser):
    with Served(save=True) as s:
        page = desk_page(browser, s)
        p = page.page
        undo = p.locator(".desk-undo")
        expect(undo).to_be_disabled()
        expect(undo).to_have_attribute("title", "Nothing to undo")
        agent_client.ask(s.url, "POST", "/live/bypass", {"processor": "delay", "bypassed": True})
        expect(undo).to_have_attribute("title", "Undo bypass delay")
        undo.click()
        until(lambda: s.rig.bypassed["delay"] is False)
        expect(p.locator(".desk-msg-text")).to_have_text(re.compile(r"bypass delay"))
        expect(p.locator(".desk-msg-time")).to_have_text(re.compile(r"\d"))
        expect(undo).to_be_disabled()
        page.close()


def test_where_undo_must_ask_its_key_asks_and_a_second_press_answers(browser):
    """The agent holds an Undo that would drop unsaved changes (`unsaved`):
    the rack asks "Drop changes?" in its activity zone; the desk's key turns
    to "Undo?" and the line says what a second press does. The second press
    sends what the rack's Yes sends; left alone, the key goes back."""
    with Served(save=True) as s:
        page = desk_page(browser, s)
        p = page.page
        undo = p.locator(".desk-undo")
        agent_client.ask(s.url, "POST", "/live/bypass", {"processor": "delay", "bypassed": True})
        expect(undo).to_be_enabled()
        sent = []

        def held(route):
            if route.request.method != "POST":
                route.continue_()
                return
            sent.append(route.request.post_data_json)
            if len(sent) == 1:
                route.fulfill(status=409, json={"ok": False, "code": "unsaved", "reason": "unsaved changes (test)"})
            else:
                route.continue_()

        p.route("**/undo", held)
        width = undo.bounding_box()["width"]
        undo.click()
        expect(undo).to_have_text("Undo?")
        expect(undo).to_have_class(re.compile(r"\barmed\b"))
        assert undo.bounding_box()["width"] == width
        expect(p.locator(".desk-msg-text")).to_have_text("Undo again drops the unsaved changes")
        undo.click()
        until(lambda: len(sent) == 2)
        assert sent[0] == {"restart": False, "seq": 1}
        assert sent[1] == {"restart": False, "seq": 1, "discard": True}
        until(lambda: s.rig.bypassed["delay"] is False)
        expect(undo).to_have_text("Undo")
        # Asked again and left alone: not done, and the key is Undo again.
        agent_client.ask(s.url, "POST", "/live/bypass", {"processor": "delay", "bypassed": True})
        expect(undo).to_be_enabled()
        sent.clear()
        undo.click()
        expect(undo).to_have_text("Undo?")
        expect(undo).to_have_text("Undo", timeout=12000)
        assert len(sent) == 1 and s.rig.bypassed["delay"] is True
        p.unroute_all(behavior="wait")
        page.close()


def test_the_line_cuts_what_is_long_keeps_all_of_it_in_its_title_and_never_grows(browser):
    with Served(save=True) as s:
        page = desk_page(browser, s)
        p = page.page
        line = p.locator(".desk-msg")
        before = line.bounding_box()
        long = "Undone: " + "a very long account of what was put back, " * 6 + "and the end"

        def said(route):
            if route.request.method != "POST":
                route.continue_()
                return
            route.fulfill(status=200, json={"ok": True, "said": long, "how": "live", "next": None})

        agent_client.ask(s.url, "POST", "/live/bypass", {"processor": "delay", "bypassed": True})
        expect(p.locator(".desk-undo")).to_be_enabled()
        p.route("**/undo", said)
        p.locator(".desk-undo").click()
        text = p.locator(".desk-msg-text")
        expect(text).to_have_text(long)
        assert text.evaluate("(e) => e.scrollWidth > e.clientWidth"), "cut on the line"
        assert text.evaluate("(e) => getComputedStyle(e).textOverflow") == "ellipsis"
        expect(line).to_have_attribute("title", long)
        assert line.bounding_box() == before
        p.unroute_all(behavior="wait")
        page.close()


def test_a_problem_lights_its_lamp_and_the_line_says_it_in_a_few_words(browser):
    """The status of REAL-RIG.md and REVIEW.md 22/24: no raw program error
    text on the plates; the detail is in the lamp's title, and the line says
    which lamp and what in a word or two."""
    with Served(harder_rig()) as s:
        page = desk_page(browser, s)
        p = page.page
        s.agent.supervisor.problems.append({"kind": "stuck", "at": "2026-12-02T21:09:00+00:00",
                                            "message": "a problem the test wrote"})
        expect(lamp(p, "agent")).to_have_attribute("data-state", "bad")
        expect(lamp(p, "agent")).to_have_attribute("title", re.compile(r"a problem the test wrote"))
        expect(p.locator(".desk-msg-text")).to_have_text("Agent: a problem")
        expect(p.locator(".desk-rig-well")).to_have_attribute("data-tone", "bad")
        s.agent.supervisor.problems.clear()
        expect(lamp(p, "agent")).to_have_attribute("data-state", "ok")
        expect(p.locator(".desk-rig-well")).to_have_attribute("data-tone", "ok")
        # The engine down, in the words the rig's header showed raw.
        down = engine_down(s)
        down[0](p)
        expect(p.locator(".desk-msg-text")).to_have_text(re.compile(r"^Engine: "))
        assert "SushiUnavailableError" not in p.locator(".desk-top").inner_text()
        assert "SushiUnavailableError" in lamp(p, "engine").get_attribute("title")
        down[1](p)
        page.close()


def test_switching_names_the_rig_it_was_never_rig(browser):
    """REAL-RIG.md: while switching, the rig's name read "rig". /health named
    no rig then; here the agent is held busy and /health's name taken out."""
    with Served(harder_rig()) as s:
        page = desk_page(browser, s)
        p = page.page

        def nameless(route):
            answer = route.fetch()
            body = answer.json()
            body["agent"]["busy"] = "switch"
            body["rig"].pop("config_name", None)
            route.fulfill(response=answer, json=body)

        p.route("**/health", nameless)
        expect(p.locator(".desk-rig-word")).to_have_text("Switching")
        expect(p.locator(".desk-rig-name")).to_have_text("electric_board")
        expect(p.locator(".desk-msg-text")).to_have_text("Switching…")
        p.unroute_all(behavior="wait")
        expect(p.locator(".desk-rig-word")).to_have_text(re.compile(r"^Up "))
        page.close()


# --------------------------------------------------------------------------- #
# Nothing moves
# --------------------------------------------------------------------------- #

# Every part of the desk a player looks at or presses, by name; each
# selector matches one element.
DESK = {
    **{f"{name} plate": f'.desk-plate[aria-label="{name}"]' for name in PLATES + REGIONS},
    "rig name": ".desk-rig-name",
    "rig word": ".desk-rig-word",
    **{f"{key} lamp": f'.desk-lamp[data-lamp="{key}"]' for key in ("agent", "engine", "amp", "links", "pedals", "record")},
    "load": ".desk-load-value",
    "xruns": ".desk-xruns",
    "master fader": '.desk-master input[type="range"]',
    "master value": ".desk-master .value-field",
    "Mute": ".desk-mute",
    "Play": ".desk-play",
    "Edit": ".desk-edit",
    "message line": ".desk-msg",
    "message time": ".desk-msg-time",
    "message": ".desk-msg-text",
    "Undo": ".desk-undo",
}


def on_loop(s, coroutine):
    return asyncio.run_coroutine_threadsafe(coroutine, s._loop).result(10)


def muted():
    def enter(p):
        p.locator(".desk-mute").click()
        expect(p.locator(".desk-mute")).to_have_attribute("aria-pressed", "true")

    def leave(p):
        p.locator(".desk-mute").click()
        expect(p.locator(".desk-mute")).to_have_attribute("aria-pressed", "false")

    return {"muted": (enter, leave)}


def problems(s, n):
    def enter(p):
        s.agent.supervisor.problems.extend({"kind": "stuck", "at": f"2026-12-02T21:1{i}:00+00:00",
                                            "message": f"problem {i} the test wrote"} for i in range(n))
        expect(lamp(p, "agent")).to_have_attribute("data-state", "bad")
        expect(p.locator(".desk-msg-text")).to_have_text("Agent: a problem" if n == 1 else f"Agent: {n} problems")

    def leave(p):
        s.agent.supervisor.problems.clear()
        expect(lamp(p, "agent")).to_have_attribute("data-state", "ok")

    return {"a problem" if n == 1 else f"{n} problems": (enter, leave)}


def plugin_off(s):
    def enter(p):
        agent_client.ask(s.url, "POST", "/live/bypass", {"processor": "delay", "bypassed": True})
        expect(p.locator(".desk-undo")).to_have_attribute("title", "Undo bypass delay")

    def leave(p):
        agent_client.ask(s.url, "POST", "/live/bypass", {"processor": "delay", "bypassed": False})
        until(lambda: s.rig.bypassed["delay"] is False)

    return {"a plugin off": (enter, leave)}


def question():
    """Undo held by the agent for an answer (`unsaved`, routed): its key
    asks. Left alone, it goes back by itself."""
    def held(route):
        if route.request.method == "POST":
            route.fulfill(status=409, json={"ok": False, "code": "unsaved", "reason": "unsaved changes (test)"})
        else:
            route.continue_()

    def enter(p):
        p.route("**/undo", held)
        p.locator(".desk-undo").click()
        expect(p.locator(".desk-undo")).to_have_text("Undo?")

    def leave(p):
        expect(p.locator(".desk-undo")).to_have_text("Undo", timeout=12000)
        p.unroute_all(behavior="wait")

    return {"a question": (enter, leave)}


def switching(s):
    """The agent mid-switch, held there, as test_ui_layout_hold.py holds it."""
    def enter(p):
        on_loop(s, s.agent._lock.acquire())
        s.agent.busy = "switch"
        expect(p.locator(".desk-rig-word")).to_have_text("Switching")

    def leave(p):
        async def release():
            s.agent.busy = None
            s.agent._lock.release()

        on_loop(s, release())
        expect(p.locator(".desk-rig-word")).to_have_text(re.compile(r"^Up "))

    return {"a rig switching": (enter, leave)}


GONE = ("Sushi is not reachable: SushiUnavailableError: ('failed to connect to all addresses; "
        "last error: UNKNOWN: ipv4:127.0.0.1:51051: Failed to connect to remote host: Connection refused')")


def engine_down(s):
    """Sushi's exit recorded and every connection to it refused, as
    test_ui_layout_hold.py has the engine down."""
    def refuse(*_):
        raise LiveError(GONE)

    def enter(p):
        up = s.state["describe"]()
        s.agent.supervisor.crashed[:] = [exit_record(
            "sushi", 4243, -9, at="2026-12-02T21:08:22+00:00", phase="running", config_name=up["config_name"],
            log=Path("/run/user/1000/sushi-rig/logs/sushi.log"), pgid=up["pgid"], started_at=up["started_at"])]
        s.rig.connect = refuse
        expect(lamp(p, "engine")).to_have_attribute("data-state", "bad")
        expect(lamp(p, "engine")).to_have_attribute("title", re.compile("SushiUnavailableError"))

    def leave(p):
        s.agent.supervisor.crashed.clear()
        del s.rig.connect
        expect(lamp(p, "engine")).to_have_attribute("data-state", "ok")

    return enter, leave


def agent_silent():
    """The agent not answering: every /health refused before it arrives."""
    def enter(p):
        p.route("**/health", lambda route: route.abort())
        expect(p.locator(".desk-rig-word")).to_have_text("Not answering")
        expect(lamp(p, "agent")).to_have_attribute("data-state", "bad")

    def leave(p):
        p.unroute_all(behavior="wait")
        expect(p.locator(".desk-rig-word")).to_have_text(re.compile(r"^Up "))

    return {"the agent not answering": (enter, leave)}


def unlocked():
    """The lock taken off on the rack, as it is set today, and the desk
    shown again: its Mode plate shows Edit."""
    def hop(p, then):
        p.evaluate("() => { location.hash = '#rack'; }")
        lock = p.locator("button.lock")
        expect(lock).to_be_visible()
        then(lock)
        p.evaluate("() => { location.hash = '#desk'; }")
        expect(p.locator(".desk-screen")).to_have_count(1)

    def enter(p):
        def off(lock):
            lock.click()
            lock.click()
            expect(lock).to_have_text("Lock off · editing")
        hop(p, off)
        expect(p.locator(".desk-edit")).to_have_class(re.compile(r"\blit\b"))

    def leave(p):
        def on(lock):
            lock.click()
            expect(lock).to_have_text("Locked")
        hop(p, on)
        expect(p.locator(".desk-play")).to_have_class(re.compile(r"\blit\b"))

    return {"unlocked": (enter, leave)}


@pytest.mark.parametrize("rig", ["harder", "plain"])
def test_nothing_moves_on_the_desk_in_any_state(browser, rig):
    """REAL-RIG.md section 3, held: every part of the desk, in every state
    the plan names, where it was at rest and the size it was, on the harder
    stand-in and the plain one. `assert_holds`, its strict defaults: the
    window's scroll and the page's size compared too."""
    with Served(harder_rig() if rig == "harder" else None) as s:
        page = desk_page(browser, s)
        p = page.page
        states = {**muted(), **problems(s, 1), **problems(s, 2), **plugin_off(s), **question(), **switching(s),
                  "the engine down": engine_down(s), **agent_silent(), **unlocked()}
        hold = assert_holds(p, DESK, states)
        assert hold.never_seen == [] and set(hold.seen) == {*states, *(f"after {name}" for name in states)}
        page.close()
