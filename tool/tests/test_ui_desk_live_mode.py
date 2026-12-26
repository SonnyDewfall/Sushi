"""Live mode's switch on the desk (Sonny, 24 Dec: "Live mode should be a
switch on the desk"), on the set-up screen's head, in the place kept for it.

Two parts, as the desk's other tests are laid out. First rig.js's decisions
(`R.liveModeView`, `R.liveModeOutcome`, the press's limit, the record key
and lamp in live mode), imported into a bare page and called. Then the page
in Chromium against a real agent over the fake (`ui_fake.Served`, with its
recorder): the agent's real GET /health, POST /live-mode and GET /record,
its live mode held in memory (the fake gives it no state file). Every wait
on the page is an `expect`, never a sleep: a route handler runs only while
Playwright is waited on (#473).

As Mute all, the switch it is most like, a press is no Undo step and is
not held by Play.

NOT shown here: the switch on the rig, a take really recording when it is
turned on (the agent's side of that is tests/test_agent_live_mode.py), and
a press that hangs for the whole 30 s: the limit and its words are
rig.js's, tested below; the page's "Not confirmed" is shown with an answer
dropped and with a 502 `not_held`.
"""

from __future__ import annotations

import json
import re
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
      const notHeld = {ok: false, status: 502, code: 'take_running', reason: 'live mode is still off: the take could not be stopped'};
      const late = {ok: false, status: 0, body: null, timedOut: true, reason: 'the agent did not answer (no answer in 30 s)'};
      const gone = {ok: false, status: 0, body: null, reason: 'the agent did not answer (Failed to fetch)'};
      const gateway = {ok: false, status: 504, reason: 'the agent timed out'};
      return [on, stopped, off, unkept, refused, notHeld].map((a, i) => R.liveModeOutcome(i !== 2, a))
        .concat([R.liveModeOutcome(true, late), R.liveModeOutcome(false, gone), R.liveModeOutcome(true, gateway),
                 R.liveModeOutcome(false, null)]);""")
    on, stopped, off, unkept, refused, not_held, late, gone, gateway, none = got
    assert on == {"ok": True, "title": "Live mode on",
                  "detail": "Takes are off until live mode is turned off. Nothing of the sound changed."}
    assert stopped["detail"].startswith("The take recording, electric_board-take-03, was stopped and finished first. ")
    assert off == {"ok": True, "title": "Live mode off", "detail": "Takes can be recorded again. Nothing of the sound changed."}
    assert unkept["ok"] is False and unkept["title"] == "Live mode on"
    assert unkept["detail"].endswith("the state file could not be written")
    # A refusal is "Not changed", the agent's 502 `take_running` too: it is certain live mode stayed off.
    assert refused == {"ok": False, "title": "Not changed: live mode on", "reason": "the retired panel records"}
    assert not_held == {"ok": False, "title": "Not changed: live mode on",
                        "reason": "live mode is still off: the take could not be stopped"}
    # Past the page's limit, no answer at all, or a 504: it may have landed.
    assert late == {"ok": False, "title": "Not confirmed: live mode on", "reason": (
        "the agent did not answer in 30 s, so live mode on may or may not have landed: the switch shows what the agent says next")}
    assert gone == {"ok": False, "title": "Not confirmed: live mode off", "reason": (
        "the agent did not answer (Failed to fetch): live mode off may or may not have landed: the switch shows what the "
        "agent says next")}
    assert gateway["title"] == "Not confirmed: live mode on"
    assert none == {"ok": False, "title": "Not changed: live mode off", "reason": "the agent did not answer"}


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


def test_in_live_mode_the_record_key_is_held_with_the_reason_and_the_lamp_says_it(blank):
    got = rigjs(blank, f"""const health = {HEALTH};
      const record = {{ok: true, status: 200, body: {{ok: true, state: 'unavailable', code: 'live',
        reason: 'live mode is on: recording is off until it is turned off (POST /live-mode {{"live": false}}), and nothing of the sound changes either way'}}}};
      const plain = R.deskRecord(health(true), record);
      const problem = R.deskRecord(health(true, {{problem: 'the state file could not be written'}}), record);
      const lamps = R.deskLamps(health(true), null, record);
      return {{word: plain.word, title: plain.title, key: plain.key, problemTitle: problem.key.title,
               lamp: lamps.find((l) => l.key === 'record')}};""")
    assert got["word"] == "Live mode"
    assert got["title"] == f"{WORDS}."
    assert got["key"]["op"] is None and got["key"]["label"] == "Record"
    assert got["key"]["held"] == {"text": "Live mode", "title": f"{WORDS}."}
    assert got["key"]["title"] == f"Record: {WORDS}."
    assert got["problemTitle"] == f"Record: {WORDS}. the state file could not be written"
    assert got["lamp"]["word"] == "live mode"
    assert got["lamp"]["title"] == f"Record: live mode.\nRecord: {WORDS}. Live, on the set-up screen, turns it off."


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
    # The line stands at the Record lamp's red word while it holds (red
    # whenever the recorder cannot record: the owner's decision of 2 Dec),
    # over the press's own "Live mode on".
    expect(line(p)).to_have_text("Record: live mode")
    expect(p.locator('.desk-lamp[data-lamp="record"]')).to_have_attribute(
        "title", f"Record: live mode.\nRecord: {WORDS}. Live, on the set-up screen, turns it off.")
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
    # The press's own words, under the lamp's on the line while it held, are in Messages.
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


@pytest.mark.parametrize("answer", ["dropped", "not_held", "gateway"])
def test_a_press_whose_answer_never_comes_is_said_not_confirmed_until_a_poll_reads_the_agent(browser, recorded, answer):
    """No answer (the connection dropped), a 504 or a 502 `not_held`: the
    press may have landed, so "Not confirmed", until a poll begun after it
    has /health answered and the switch shows what the agent says. /health
    is held meanwhile, so the line is read while no poll can end it."""
    s = recorded
    page, p = set_up(browser, s)
    expect(p.locator(SWITCH)).to_have_attribute("aria-pressed", "false")

    def answered(route):
        if answer == "dropped":
            route.abort()
        elif answer == "gateway":
            route.fulfill(status=504, content_type="application/json",
                          body='{"ok": false, "reason": "the agent timed out (test)"}')
        else:
            route.fulfill(status=502, content_type="application/json",
                          body='{"ok": false, "code": "not_held", "reason": "not held (test)"}')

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
