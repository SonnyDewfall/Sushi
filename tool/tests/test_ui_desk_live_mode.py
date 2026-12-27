"""Live mode's switch on the desk (Sonny, 24 Dec: "Live mode should be a
switch on the desk"), on the set-up screen's head, in the place kept for it.

Two parts, as the desk's other tests are laid out. First rig.js's decisions
(`R.liveModeView`, `R.liveModeOutcome`, the press's limit, the record key
and lamp in live mode), imported into a bare page and called. Then the page
in Chromium against a real agent over the fake (`ui_fake.Served`, with its
recorder): the agent's real GET /health, POST /live-mode and GET /record,
its live mode held in memory (the fake gives it no state file). A wait on
the page is an `expect`, or, in `hold_health` (test_ui_desk_ported_mute_all's), Playwright's own
`wait_for_timeout` pumping until a /health is held; never a Python sleep,
since a route handler runs only while Playwright is waited on (#473).

As Mute all, the switch it is most like, a press is no Undo step and is
live in Play. A press's answer stays on its key until a poll begun after
it reads the agent (#482's review), Mute all's too, tested here beside it.

NOT shown here: the switch on the rig, a take really recording when it is
turned on (the agent's side of that is tests/test_agent_live_mode.py; the
page's words for a stop that went wrong are shown with the answer stood
in), and a press that hangs for the whole 30 s: the limit and its words are
rig.js's, tested below; the page's "Not confirmed" is shown with an answer
dropped and with a 504.
"""

from __future__ import annotations

import json
import re
import time
import urllib.request

import pytest

pytest.importorskip("aiohttp")

from test_ui import blank, browser, expect, rigjs  # noqa: E402,F401
from test_ui_desk import desk_page  # noqa: E402
from test_ui_desk_ported_mute_all import hold_health  # noqa: E402
from ui_fake import Served  # noqa: E402

from sushi_rig.recorder_process import STOP_TIMEOUT  # noqa: E402

SETUP = "#desk-setup"
SWITCH = f'{SETUP} [data-setup="live-mode"]'
WORDS = "Live mode is on: takes are off"


# --------------------------------------------------------------------------- #
# rig.js: the decisions
# --------------------------------------------------------------------------- #

HEALTH = """(live, extra = {}) => ({ok: true, status: 200, body: {rig: {running: true}, agent: {live,
  live_mode: {live, since: live ? '2026-12-26T23:41:00+00:00' : null, by: live ? 'page' : null, kept: true,
  problem: null, ...extra}}}})"""


def test_the_switch_is_the_agents_live_mode_as_health_says_it(blank):
    got = rigjs(blank, f"""const health = {HEALTH};
      const unheard = {{ok: false, status: 0, body: null, reason: 'the agent did not answer (no answer in 15 s)'}};
      const pick = (v) => ({{live: v.live, known: v.known, can: v.can, label: v.label, name: v.name, problem: v.problem}});
      return {{
        off: pick(R.liveModeView(health(false))), on: pick(R.liveModeView(health(true))),
        onTitle: R.liveModeView(health(true)).title, offTitle: R.liveModeView(health(false)).title,
        problem: R.liveModeView(health(true, {{problem: 'the state file could not be written'}})),
        unheard: R.liveModeView(unheard, {{health: health(true)}}), unknown: pick(R.liveModeView(unheard)),
        old: pick(R.liveModeView({{ok: true, status: 200, body: {{agent: {{}}}}}})),
      }};""")
    assert got["off"] == {"live": False, "known": True, "can": True, "label": "Off", "name": "Live mode", "problem": None}
    assert got["on"] == {"live": True, "known": True, "can": True, "label": "On", "name": "Live mode", "problem": None}
    assert got["onTitle"].startswith(f"{WORDS} (since ") and "Press to turn it off" in got["onTitle"]
    assert "Not an Undo step" in got["onTitle"] and "Not an Undo step" in got["offTitle"]
    assert got["offTitle"].startswith("Live mode: off, and takes can be recorded.")
    # What the agent has to say of it (its state file) is on the switch's title too.
    assert got["problem"]["problem"] == "the state file could not be written"
    assert got["problem"]["title"].endswith("\nthe state file could not be written")
    # The agent not answering: as it last said, and a press still sent, as Mute all's.
    assert got["unheard"]["live"] is True and got["unheard"]["can"] is True
    assert got["unheard"]["title"].endswith("The agent is not answering: this is as it last said, and a press is still sent.")
    # Never heard, or an agent that does not say: not known, and no press.
    assert got["unknown"]["known"] is False and got["unknown"]["can"] is False
    assert got["old"]["known"] is False and got["old"]["can"] is False


def test_a_press_is_said_in_the_desks_words(blank):
    got = rigjs(blank, """
      const on = {ok: true, status: 200, body: {ok: true, live: true, was: false, kept: true, problem: null}};
      const stopped = {ok: true, status: 200, body: {ok: true, live: true, was: false, problem: null,
        stopped: {ok: true, name: 'electric_board-take-03'}}};
      const off = {ok: true, status: 200, body: {ok: true, live: false, was: true, problem: null}};
      const unkept = {ok: true, status: 200, body: {ok: true, live: true, was: false, kept: false,
        problem: 'the state file could not be written'}};
      const refused = {ok: false, status: 409, code: 'panel', reason: 'the retired panel records'};
      const takeRunning = {ok: false, status: 502, code: 'take_running', reason: 'live mode is still off: the take could not be stopped'};
      const late = {ok: false, status: 0, body: null, timedOut: true, reason: 'the agent did not answer (no answer in 30 s)'};
      const gone = {ok: false, status: 0, body: null, reason: 'the agent did not answer (Failed to fetch)'};
      const gateway = {ok: false, status: 504, reason: 'the agent timed out'};
      return [on, stopped, off, unkept, refused, takeRunning].map((a, i) => R.liveModeOutcome(i !== 2, a))
        .concat([R.liveModeOutcome(true, late), R.liveModeOutcome(false, gone), R.liveModeOutcome(true, gateway),
                 R.liveModeOutcome(false, null)]);""")
    on, stopped, off, unkept, refused, take_running, late, gone, gateway, none = got
    assert on == {"ok": True, "title": "Live mode on",
                  "detail": "Takes are off until live mode is turned off. Nothing of the sound changed."}
    assert stopped["detail"].startswith("The take recording, electric_board-take-03, was stopped and finished first. ")
    assert off == {"ok": True, "title": "Live mode off", "detail": "Takes can be recorded again. Nothing of the sound changed."}
    assert unkept["ok"] is False and unkept["title"] == "Live mode on"
    assert unkept["detail"].endswith("the state file could not be written")
    # A refusal is "Not changed", the agent's 502 `take_running` too: it is certain live mode stayed off.
    assert refused == {"ok": False, "title": "Not changed: live mode on", "reason": "the retired panel records"}
    assert take_running == {"ok": False, "title": "Not changed: live mode on",
                        "reason": "live mode is still off: the take could not be stopped"}
    # Past the page's limit, no answer at all, or a 504: it may have landed.
    assert late == {"ok": False, "title": "Not confirmed: live mode on", "reason": (
        "the agent did not answer in 30 s, so live mode on may or may not have landed: the switch shows what the agent says next")}
    assert gone == {"ok": False, "title": "Not confirmed: live mode off", "reason": (
        "the agent did not answer (Failed to fetch): live mode off may or may not have landed: the switch shows what the "
        "agent says next")}
    assert gateway["title"] == "Not confirmed: live mode on"
    assert none == {"ok": False, "title": "Not changed: live mode off", "reason": "the agent did not answer"}


def test_a_stop_that_went_wrong_is_said_in_the_agents_words_and_not_good(blank):
    """#482's review, L2: live mode on over a take whose stop went wrong
    (`stopped` true, `ok` false: the agent turns live mode on all the
    same) was said "stopped and finished first"."""
    got = rigjs(blank, """
      const answer = (stopped) => ({ok: true, status: 200, body: {ok: true, live: true, was: false, problem: null, stopped}});
      return [R.liveModeOutcome(true, answer({ok: false, stopped: true, name: 'board-take-04',
                reason: 'the writer stopped: No space left on device.'})),
              R.liveModeOutcome(true, answer({ok: false, stopped: true, name: 'board-take-04'})),
              R.liveModeOutcome(true, answer({ok: true, stopped: true, name: 'board-take-04'}))];""")
    wrong, unsaid, fine = got
    assert wrong == {"ok": False, "title": "Live mode on", "detail": (
        "The take recording, board-take-04, was stopped, and its stop went wrong: the writer stopped: No space left "
        "on device. Takes are off until live mode is turned off. Nothing of the sound changed.")}
    assert unsaid["ok"] is False
    assert unsaid["detail"].startswith(
        "The take recording, board-take-04, was stopped, and its stop went wrong: the recorder did not say what went wrong. ")
    assert fine["ok"] is True and fine["detail"].startswith("The take recording, board-take-04, was stopped and finished first. ")


def test_a_press_answered_shows_on_its_key_until_the_agent_is_read_again(blank):
    """#482's review, L1: the answer, not the poll before it, until a poll
    begun after the answer; Mute all's the same way."""
    got = rigjs(blank, f"""const health = {HEALTH};
      const unheard = {{ok: false, status: 0, body: null, reason: 'x'}};
      const live = (v) => ({{ok: true, body: {{parameter_info: {{master: {{mute: {{automatable: true, value: v}}}}}}}}}});
      const up = {{ok: true, body: {{rig: {{running: true}}, agent: {{}}}}}};
      const pick = (v) => [v.live, v.label, v.can];
      const m = (v) => [v.muted, v.label, v.can];
      return {{
        asked: pick(R.liveModeView(health(false), null, true)), title: R.liveModeView(health(false), null, true).title,
        same: R.liveModeView(health(true), null, true).title === R.liveModeView(health(true)).title,
        none: pick(R.liveModeView(health(true), null, null)),
        unknown: pick(R.liveModeView(unheard, null, true)),
        problem: R.liveModeView(health(false, {{problem: 'p'}}), null, true).problem,
        mute: m(R.muteView(up, live(0), null, true)), muteTitle: R.muteView(up, live(0), null, true).title,
        unmute: m(R.muteView(up, live(1), null, false)), muteNone: m(R.muteView(up, live(1))),
        muteDown: m(R.muteView({{ok: true, body: {{rig: {{running: false}}, agent: {{}}}}}}, null, null, true)),
        play: [R.PLAY_RULE.live_mode, R.playHeld(true, 'live_mode'), R.playHeld(false, 'live_mode')],
      }};""")
    assert got["asked"] == [True, "On", True]
    assert got["title"].startswith(WORDS) and got["title"].endswith(
        "\nAs the agent answered this page: the next poll reads it again.")
    assert got["same"] is True, "an answer the poll already agrees with is the poll's, its time with it"
    assert got["none"] == [True, "On", True]
    assert got["unknown"] == [False, "Off", False], "never heard: not known, whatever was asked"
    assert got["problem"] == "p"
    assert got["mute"] == [True, "Unmute", True]
    assert got["muteTitle"].startswith("Muted: ") and got["muteTitle"].endswith("the next poll reads it again.")
    assert got["unmute"] == [False, "Mute all", True]
    assert got["muteNone"] == [True, "Unmute", True]
    assert got["muteDown"] == [False, "Mute all", False]
    # Live in Play, as Mute all.
    assert got["play"] == [{"play": "live"}, None, None]


def test_the_rig_plate_follows_a_mute_press_answered_as_the_key_does(blank):
    """#482's re-review, N2: `rigStatus` and the Rig plate (`deskRig`) read
    Sushi's mute alone, so the plate said unmuted beside a key showing the
    press's Muted until the next poll."""
    got = rigjs(blank, """
      const up = {ok: true, body: {rig: {running: true, config_name: 'board', uptime_seconds: 60}, agent: {}}};
      const live = (v) => ({ok: true, body: {parameter_info: {master: {mute: {automatable: true, value: v}}}}});
      const s = (v) => [v.tone, v.detail];
      const d = (v) => [v.tone, v.title];
      return {status: [s(R.rigStatus(up, live(0), true)), s(R.rigStatus(up, live(1), false)), s(R.rigStatus(up, live(1)))],
              plate: [d(R.deskRig(up, live(0), {held: true})), d(R.deskRig(up, live(1), {held: false})),
                      d(R.deskRig(up, live(1)))]};""")
    assert [t for t, _ in got["status"]] == ["muted", "up", "muted"]
    assert got["status"][0][1].startswith("Muted · Up") and got["status"][1][1].startswith("Up")
    assert [t for t, _ in got["plate"]] == ["muted", "ok", "muted"]
    assert got["plate"][0][1].startswith("board: Muted · Up") and not got["plate"][1][1].startswith("board: Muted")


def test_a_press_answered_while_the_agent_is_not_answering_says_both(blank):
    """#482's re-review, N3: the key showing a press's answer dropped the
    note that the agent is not answering; it keeps both."""
    got = rigjs(blank, f"""const health = {HEALTH};
      const unheard = {{ok: false, status: 0, body: null, reason: 'x'}};
      const live = (v) => ({{ok: true, body: {{parameter_info: {{master: {{mute: {{automatable: true, value: v}}}}}}}}}});
      const up = {{ok: true, body: {{rig: {{running: true}}, agent: {{}}}}}};
      return {{live: R.liveModeView(unheard, {{health: health(false)}}, true),
               liveHeard: R.liveModeView(health(false), null, true).title,
               mute: R.muteView(unheard, null, {{health: up, live: live(0)}}, true),
               muteHeard: R.muteView(up, live(0), null, true).title}};""")
    unheard = "The agent is not answering: this is as it last said, and a press is still sent."
    held = "As the agent answered this page: the next poll reads it again."
    assert got["live"]["live"] is True and got["live"]["can"] is True
    assert got["live"]["title"].endswith(f"\n{held} {unheard}")
    assert got["mute"]["muted"] is True and got["mute"]["can"] is True
    assert got["mute"]["title"].endswith(f"{held} {unheard}")
    # Heard, the note is not said.
    assert got["liveHeard"].endswith(f"\n{held}") and got["muteHeard"].endswith(held)


def test_a_press_waits_longer_than_the_recorder_takes_to_stop_a_take(blank):
    """Turning live mode on stops a take recording and waits for it (the
    recorder's STOP_TIMEOUT): a slow stop is said in the agent's words, and
    only a press past that is "Not confirmed"."""
    got = rigjs(blank, """return [R.requestTimeout('POST', '/live-mode'), R.LIVE_MODE_TIMEOUT_MS,
      R.requestTimeout('GET', '/live-mode'), R.liveModeCall(true), R.liveModeCall(false)];""")
    assert got[0] == got[1] == 30000
    assert got[0] > STOP_TIMEOUT * 1000
    assert got[2] == 30000  # a GET's, as any other
    assert got[3] == {"path": "/live-mode", "json": {"live": True}}
    assert got[4] == {"path": "/live-mode", "json": {"live": False}}


def test_in_live_mode_the_record_key_is_held_with_the_reason_and_the_lamp_is_dark(blank):
    """Sonny, 26 Dec 2026: the Record lamp is dark, not red, in live mode,
    which is chosen, not a fault; red for every other reason nothing can
    record (his rule of 2 Dec), and in live mode where the agent has a
    problem with it (its state file), which is one."""
    got = rigjs(blank, f"""const health = {HEALTH};
      const record = {{ok: true, status: 200, body: {{ok: true, state: 'unavailable', code: 'live',
        reason: 'live mode is on: recording is off until it is turned off (POST /live-mode {{"live": false}}), and nothing of the sound changes either way'}}}};
      const plain = R.deskRecord(health(true), record);
      const problem = R.deskRecord(health(true, {{problem: 'the state file could not be written'}}), record);
      const lamp = (h, r) => R.deskLamps(h, null, r).find((l) => l.key === 'record');
      const other = (code) => ({{ok: true, status: 200, body: {{ok: true, state: 'unavailable', code, reason: 'why'}}}});
      return {{word: plain.word, title: plain.title, key: plain.key, problemTitle: problem.key.title,
               tone: plain.tone, problemTone: problem.tone,
               lamp: lamp(health(true), record), problemLamp: lamp(health(true, {{problem: 'the state file could not be written'}}), record),
               others: ['no_recorder', 'recorder_timeout', 'v1', 'panel', 'something new'].map((c) => lamp(health(false), other(c)).state),
               noRig: lamp(health(false), other('no_rig')).state}};""")
    assert got["word"] == "Live mode"
    assert got["title"] == f"{WORDS}."
    assert got["key"]["op"] is None and got["key"]["label"] == "Record"
    assert got["key"]["held"] == {"text": "Live mode", "title": f"{WORDS}."}
    assert got["key"]["title"] == f"Record: {WORDS}."
    assert got["problemTitle"] == f"Record: {WORDS}. the state file could not be written"
    assert got["tone"] == "", "the well is calm in live mode"
    assert got["problemTone"] == "bad"
    assert got["lamp"]["state"] == "off" and got["lamp"]["word"] == "live mode"
    assert got["lamp"]["title"] == f"Record: {WORDS}. Live, on the set-up screen, turns it off."
    assert got["problemLamp"]["state"] == "bad" and got["problemLamp"]["word"] == "live mode"
    assert got["problemLamp"]["title"] == (
        f"Record: live mode.\nRecord: {WORDS}. the state file could not be written Live, on the set-up screen, turns it off.")
    # Every other reason nothing can record is red still, no rig dark.
    assert got["others"] == ["bad"] * 5
    assert got["noRig"] == "off"


# --------------------------------------------------------------------------- #
# The page
# --------------------------------------------------------------------------- #

@pytest.fixture
def recorded():
    with Served(save=True, record=True) as s:
        yield s


def post_live_mode(s, live):
    """What `curl -X POST .../live-mode` does: the agent's own route, not the page."""
    req = urllib.request.Request(s.url + "/live-mode", data=json.dumps({"live": live}).encode(), method="POST",
                                 headers={"content-type": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read())


def set_up(browser, s, unlocked=False):
    """The desk in Play (unless `unlocked`), Set up… pressed on the Rigs tab."""
    page = desk_page(browser, s, unlocked=unlocked)
    p = page.page
    p.locator('[data-opener="rig"]').click()
    p.locator('#desk-panel [data-key="r:setup"]').click()
    expect(p.locator(SETUP)).to_be_visible()
    return page, p


def line(p):
    return p.locator(".desk-msg-text")


def test_the_switch_turns_live_mode_on_and_off_in_play_and_is_no_undo_step(browser, recorded):
    s = recorded
    page, p = set_up(browser, s)
    switch = p.locator(SWITCH)
    expect(p.locator(".desk-rec-state")).to_have_text(re.compile(r"^Ready"))
    expect(switch).to_have_text("Off")
    expect(switch).to_have_accessible_name("Live mode")
    expect(switch).to_have_attribute("aria-pressed", "false")
    expect(switch).to_be_enabled()
    switch.click()
    expect(switch).to_have_attribute("aria-pressed", "true")
    expect(switch).to_have_text("On")
    expect(switch).to_have_attribute("title", re.compile(f"^{re.escape(WORDS)}"))
    assert s.agent.live_mode is True
    # The press's own words on the line, and the lamp dark (Sonny, 26 Dec).
    expect(line(p)).to_have_text("Live mode on")
    expect(p.locator('.desk-lamp[data-lamp="record"]')).to_have_attribute("data-state", "off")
    expect(p.locator('.desk-lamp[data-lamp="record"]')).to_have_attribute(
        "title", f"Record: {WORDS}. Live, on the set-up screen, turns it off.")
    # The record key held, with the reason.
    expect(p.locator(".desk-rec-state")).to_have_text("Live mode")
    expect(p.locator(".desk-rec")).to_have_attribute("aria-disabled", "true")
    expect(p.locator(".desk-rec")).to_have_attribute("title", re.compile(f"^Record: {re.escape(WORDS)}\\."))
    # Not an Undo step: the agent keeps none, and the page offers none.
    expect(p.locator(".desk-undo")).to_be_disabled()
    expect(p.locator(".desk-undo")).to_have_attribute("title", "Nothing to undo")
    switch.click()
    expect(switch).to_have_attribute("aria-pressed", "false")
    expect(line(p)).to_have_text("Live mode off")
    assert s.agent.live_mode is False
    expect(p.locator(".desk-rec-state")).to_have_text(re.compile(r"^Ready"))
    expect(p.locator(".desk-rec")).not_to_have_attribute("aria-disabled", "true")
    # The press's own words are in Messages too.
    p.locator(f'{SETUP} [data-setup="close"]').click()
    expect(p.locator(SETUP)).to_be_hidden()
    if p.locator("#desk-panel").is_visible():
        p.locator('.desk-panel-tab[data-tab="messages"]').click()
    else:
        p.locator(".desk-msg").click()
    expect(p.locator('.desk-panel-tab[data-tab="messages"]')).to_have_attribute("aria-selected", "true")
    rows = p.locator("#desk-panel .desk-msg-row[data-msg]")
    said = rows.locator(".desk-msg-words strong")
    expect(said.filter(has_text=re.compile(r"^Live mode on$"))).to_have_count(1)
    expect(rows.filter(has_text="Takes are off until live mode is turned off.")).to_have_count(1)
    expect(said.filter(has_text=re.compile(r"^Live mode off$"))).to_have_count(1)
    page.close()


def test_live_mode_set_before_the_page_opens_is_read_on_load(browser, recorded):
    s = recorded
    assert post_live_mode(s, True)["live"] is True
    page, p = set_up(browser, s)
    expect(p.locator(SWITCH)).to_have_attribute("aria-pressed", "true")
    expect(p.locator(SWITCH)).to_have_text("On")
    expect(p.locator(".desk-rec-state")).to_have_text("Live mode")
    page.close()


# The /health calls the page has made, counted in the page; and the count
# when the switch first showed `want`, by an observer of its redraws.
COUNT_HEALTH = """
  window.__health = 0;
  const fetched = window.fetch.bind(window);
  window.fetch = (what, ...rest) => {
    if (String(what) === '/health' || String(what).endsWith('/health')) window.__health += 1;
    return fetched(what, ...rest);
  };
"""

WATCH_SWITCH = """(want) => {
  window.__shownAt = null;
  const seen = () => {
    const key = document.querySelector('#desk-setup [data-setup="live-mode"]');
    if (window.__shownAt === null && key && key.getAttribute('aria-pressed') === want) window.__shownAt = window.__health;
  };
  new MutationObserver(seen).observe(document.body, {subtree: true, childList: true, attributes: true});
  return window.__health;
}"""


@pytest.mark.parametrize("live", [True, False], ids=["on", "off"])
def test_a_change_made_elsewhere_shows_within_one_poll(browser, recorded, live):
    """A curl, another page: the switch is /health's, read on every poll,
    so a change the page did not make shows by the first /health asked
    after it."""
    s = recorded
    if not live:
        post_live_mode(s, True)
    page = desk_page(browser, s)
    p = page.page
    p.add_init_script(COUNT_HEALTH)
    p.reload()
    p.locator('[data-opener="rig"]').click()
    p.locator('#desk-panel [data-key="r:setup"]').click()
    switch = p.locator(SWITCH)
    expect(switch).to_have_attribute("aria-pressed", str(not live).lower())
    before = p.evaluate(WATCH_SWITCH, str(live).lower())
    assert post_live_mode(s, live)["live"] is live
    expect(switch).to_have_attribute("aria-pressed", str(live).lower())
    shown = p.evaluate("() => window.__shownAt")
    # `before` counts a /health already asked when the change was made,
    # which may have read it before or after: one more at most.
    assert shown is not None and shown - before <= 1, (before, shown)
    expect(p.locator(".desk-rec-state")).to_have_text("Live mode" if live else re.compile(r"^Ready"))
    page.close()


def test_a_refused_press_is_said_not_changed(browser, recorded):
    s = recorded
    page, p = set_up(browser, s)
    expect(p.locator(SWITCH)).to_have_attribute("aria-pressed", "false")
    p.route("**/live-mode", lambda route: route.fulfill(
        status=409, content_type="application/json",
        body='{"ok": false, "code": "panel", "reason": "live mode is not turned on beside the retired panel (test)"}'))
    p.locator(SWITCH).click()
    expect(line(p)).to_have_text("Not changed: live mode on")
    expect(p.locator(".desk-msg")).to_have_attribute("data-tone", "bad")
    expect(p.locator(".desk-msg")).to_have_attribute("title", re.compile("retired panel"))
    expect(p.locator(SWITCH)).to_have_attribute("aria-pressed", "false")
    expect(p.locator(SWITCH)).to_be_enabled()
    assert s.agent.live_mode is False
    p.unroute_all(behavior="wait")
    page.close()


@pytest.mark.parametrize("answer", ["dropped", "gateway"])
def test_a_press_whose_answer_never_comes_is_said_not_confirmed_until_a_poll_reads_the_agent(browser, recorded, answer):
    """No answer (the connection dropped) or a 504: the press may have
    landed, so "Not confirmed", until a poll begun after it has /health
    answered and the switch shows what the agent says. /health is held
    meanwhile, so the line is read while no poll can end it. (POST
    /live-mode never answers a 502 `not_held`, which is Sushi's; the page
    says it "Not confirmed" as any write's, by `R.writeUncertain`, unit
    tested above with the 504.)"""
    s = recorded
    page, p = set_up(browser, s)
    expect(p.locator(SWITCH)).to_have_attribute("aria-pressed", "false")

    def answered(route):
        if answer == "dropped":
            route.abort()
        else:
            route.fulfill(status=504, content_type="application/json",
                          body='{"ok": false, "reason": "the agent timed out (test)"}')

    release = hold_health(p)
    p.route("**/live-mode", answered)
    p.locator(SWITCH).click()
    expect(line(p)).to_have_text("Not confirmed: live mode on")
    expect(p.locator(".desk-msg")).to_have_attribute("data-tone", "bad")
    expect(p.locator(".desk-msg")).to_have_attribute("title", re.compile("may or may not have landed"))
    release()
    # The agent was never asked: the next poll says off, and the line lets it go.
    expect(line(p)).not_to_have_text("Not confirmed: live mode on")
    expect(p.locator(SWITCH)).to_have_attribute("aria-pressed", "false")
    assert s.agent.live_mode is False
    p.unroute_all(behavior="wait")
    page.close()


def sent_bodies(p, path):
    """The JSON bodies of the page's POSTs to `path`, as they are sent."""
    bodies = []
    p.on("request", lambda r: bodies.append(json.loads(r.post_data)) if r.method == "POST" and r.url.endswith(path) else None)
    return bodies


def test_a_second_press_before_the_next_poll_turns_it_back(browser, recorded):
    """#482's review, L1: the key read only /health, so it read Off until
    the next poll and a second press sent `{"live": true}` again. /health is
    held from before the first press, so no poll reads the agent between
    the two: the key reads the answer, and the second press turns it off."""
    s = recorded
    page, p = set_up(browser, s)
    switch = p.locator(SWITCH)
    expect(switch).to_have_attribute("aria-pressed", "false")
    sent = sent_bodies(p, "/live-mode")
    release = hold_health(p)
    switch.click()
    expect(line(p)).to_have_text("Live mode on")
    expect(switch).to_have_attribute("aria-pressed", "true")
    expect(switch).to_have_text("On")
    expect(switch).to_be_enabled()
    assert s.agent.live_mode is True
    switch.click()
    expect(line(p)).to_have_text("Live mode off")
    expect(switch).to_have_attribute("aria-pressed", "false")
    assert sent == [{"live": True}, {"live": False}]
    assert s.agent.live_mode is False
    release()
    expect(p.locator(".desk-rec-state")).to_have_text(re.compile(r"^Ready"))
    expect(switch).to_have_attribute("aria-pressed", "false")
    p.unroute_all(behavior="wait")
    page.close()


def test_the_switch_is_disabled_while_a_press_waits_for_its_answer(browser, recorded):
    s = recorded
    page, p = set_up(browser, s)
    switch = p.locator(SWITCH)
    expect(switch).to_have_attribute("aria-pressed", "false")
    waiting = []
    p.route("**/live-mode", lambda route: waiting.append(route))
    switch.click()
    expect(switch).to_be_disabled()
    expect(switch).to_have_attribute("title", "Sending: live mode on…")
    expect(line(p)).to_have_text("Sending…")
    assert len(waiting) == 1
    switch.click(force=True)  # a disabled key: nothing more is sent
    expect(switch).to_be_disabled()
    assert len(waiting) == 1
    waiting[0].continue_()
    expect(switch).to_be_enabled()
    expect(switch).to_have_attribute("aria-pressed", "true")
    assert len(waiting) == 1 and s.agent.live_mode is True
    p.unroute_all(behavior="wait")
    page.close()


def test_a_stop_that_went_wrong_is_said_on_the_line_not_good(browser, recorded):
    """L2's page half: the answer stood in (no take records on the fake
    here), so the agent itself stays off and the next poll says so."""
    s = recorded
    page, p = set_up(browser, s)
    expect(p.locator(SWITCH)).to_have_attribute("aria-pressed", "false")
    release = hold_health(p)
    p.route("**/live-mode", lambda route: route.fulfill(status=200, content_type="application/json", body=json.dumps({
        "ok": True, "live": True, "was": False, "since": None, "by": "page", "kept": True, "problem": None,
        "stopped": {"ok": False, "stopped": True, "name": "board-take-04", "reason": "the writer stopped (test)"}})))
    p.locator(SWITCH).click()
    expect(line(p)).to_have_text("Live mode on")
    expect(p.locator(".desk-msg")).to_have_attribute("data-tone", "bad")
    expect(p.locator(".desk-msg")).to_have_attribute("title", re.compile(
        "board-take-04, was stopped, and its stop went wrong: the writer stopped \\(test\\)\\."))
    release()
    expect(p.locator(SWITCH)).to_have_attribute("aria-pressed", "false")
    p.unroute_all(behavior="wait")
    page.close()


def test_a_second_mute_press_before_the_next_poll_unmutes(browser, recorded):
    """Mute all's key had the same fault as live mode's (#482's review,
    L1), and the same fix."""
    s = recorded
    page = desk_page(browser, s)
    p = page.page
    key = p.locator(".desk-mute")
    well = p.locator(".desk-rig-well")
    expect(key).to_have_attribute("aria-pressed", "false")
    expect(well).to_have_attribute("data-tone", "ok")
    sent = sent_bodies(p, "/rig/mute")
    release = hold_health(p)
    key.click()
    expect(key).to_have_attribute("aria-pressed", "true")
    expect(key).to_have_accessible_name("Unmute")
    expect(key).to_be_enabled()
    # The Rig plate follows the answer as the key does (#482's re-review, N2).
    expect(well).to_have_attribute("data-tone", "muted")
    expect(well).to_have_attribute("title", re.compile(r"^electric_board: Muted · Up"))
    key.click()
    expect(key).to_have_attribute("aria-pressed", "false")
    expect(key).to_have_accessible_name("Mute all")
    expect(well).to_have_attribute("data-tone", "ok")
    expect(well).not_to_have_attribute("title", re.compile("Muted"))
    assert sent == [{"muted": True}, {"muted": False}]
    assert s.rig.info["master"]["mute"]["value"] == 0.0
    release()
    expect(key).to_have_attribute("aria-pressed", "false")
    p.unroute_all(behavior="wait")
    page.close()


def record_lamp(p):
    return p.locator('.desk-lamp[data-lamp="record"]')


def test_the_record_lamp_is_dark_in_live_mode_and_the_line_does_not_stand_at_it(browser, recorded):
    """Sonny, 26 Dec 2026: live mode is chosen, not a fault, so the lamp is
    dark and nothing stands on the line for it all night. Set with curl,
    so no press of the page's is said on the line either."""
    s = recorded
    page = desk_page(browser, s)
    p = page.page
    expect(record_lamp(p)).to_have_attribute("data-state", "ok")
    post_live_mode(s, True)
    expect(p.locator(".desk-rec-state")).to_have_text("Live mode")
    expect(record_lamp(p)).to_have_attribute("data-state", "off")
    expect(record_lamp(p)).to_have_attribute("aria-label", "Record: live mode")
    expect(p.locator(".desk-rec-state").locator("..")).to_have_attribute("data-tone", "")
    expect(p.locator(".desk-rec")).to_have_attribute("title", re.compile(f"^Record: {re.escape(WORDS)}\\."))
    expect(line(p)).not_to_have_text(re.compile("^Record"))
    expect(p.locator(".desk-msg")).not_to_have_attribute("data-tone", "bad")
    page.close()


def read_after_live_mode(p):
    """What the page is told of GET /record from the first poll that knew
    live mode was on, as a list it fills: the /record answer of a poll
    whose /health said `live` (a poll asks /record only once /health has
    answered). Read from the answers, since the page can look the same
    before and after."""
    seen, after = [], []

    def heard(response):
        path = response.url.split("?")[0]
        if response.request.method == "GET" and (path.endswith("/health") or path.endswith("/record")):
            seen.append(response)

    p.on("response", heard)

    def check():
        while seen:
            response = seen.pop(0)
            body = response.json()
            if response.url.split("?")[0].endswith("/health"):
                after.append(("health", (body.get("agent") or {}).get("live")))
            elif any(kind == "health" and live for kind, live in after):
                return body
        return None
    return check


def test_the_record_lamp_is_still_red_where_the_recorder_cannot_record(browser):
    """Every other reason nothing can record stays red (the rule of 2 Dec):
    here the fake's own run, which has no recorder, and live mode turned on
    beside it changes nothing of that (the agent answers no_recorder, not
    live, where it could not record anyway). Checked on what the page drew
    from a /record read after live mode was on: the lamp is red both before
    and after, and an `expect` alone passed on the page from before, so
    only a run that the next poll reached saw the agent answer `live`."""
    with Served(save=True) as s:
        page = desk_page(browser, s)
        p = page.page
        expect(record_lamp(p)).to_have_attribute("data-state", "bad")
        expect(record_lamp(p)).to_have_attribute("aria-label", "Record: no recorder")
        read = read_after_live_mode(p)
        post_live_mode(s, True)
        answered = []
        deadline = time.monotonic() + 15
        while not answered:
            assert time.monotonic() < deadline, "no GET /record after a /health in live mode"
            p.wait_for_timeout(50)  # Playwright delivers the page's answers while it waits
            body = read()
            if body is not None:
                answered.append(body)
        assert answered[0]["code"] == "no_recorder", answered[0]
        expect(p.locator(".desk-rec-state")).to_have_text("No recorder")
        expect(record_lamp(p)).to_have_attribute("data-state", "bad")
        expect(record_lamp(p)).to_have_attribute("aria-label", "Record: no recorder")
        page.close()


def test_the_record_lamp_is_still_red_for_a_recorder_not_answering(browser, recorded):
    """And with a recorder that was ready, one that stops answering."""
    s = recorded
    page = desk_page(browser, s)
    p = page.page
    expect(record_lamp(p)).to_have_attribute("data-state", "ok")
    p.route("**/record", lambda route: route.fulfill(json={"ok": True, "state": "unavailable", "code": "recorder_timeout",
                                                           "reason": "the recorder did not answer (test)"})
            if route.request.method == "GET" else route.continue_())
    expect(record_lamp(p)).to_have_attribute("data-state", "bad")
    expect(record_lamp(p)).to_have_attribute("aria-label", "Record: not answering")
    expect(line(p)).to_have_text("Record: not answering")
    p.unroute_all(behavior="wait")
    page.close()
