"""Dismissing a problem (#261): the × on each problem box in the status zone
and on the Broken band at the foot, hidden in this browser until it happens
again.

Two layers, as test_ui.py has them: rig.js's decisions imported into a bare
page (`problemKey`, `readDismissed`, `dismiss`, `undismiss`,
`keepDismissed`, `brokenView` with dismissals), then the stage and the rack
in Chromium against a real agent over the fake rig of `ui_fake.py`, whose
supervisor's crash record and problems a test writes as the real one would.
What is kept is the browser's own localStorage; nothing is sent to the agent.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

pytest.importorskip("aiohttp")

from test_ui import Page, blank, browser, expect, rigjs, served  # noqa: E402,F401
from ui_fake import Served  # noqa: E402

from sushi_rig.supervisor import exit_record  # noqa: E402

RUN = {"running": True, "pgid": 4242, "started_at": "2026-11-29T20:00:00+00:00", "config_name": "lead",
       "log_dir": "/run/user/1000/sushi-rig/logs"}
KEY = "sushi-rig.dismissed"


def recorder(at="2026-11-29T21:08:22+00:00", pgid=4242, started_at="2026-11-29T20:00:00+00:00"):
    return exit_record("recorder", 8302, -9, at=at, phase="running", config_name="lead",
                       log=Path("/run/user/1000/sushi-rig/logs/recorder.log"), pgid=pgid, started_at=started_at)


def health(rig=RUN, **agent):
    return {"ok": True, "body": {"rig": rig, "agent": {"supervisor": {"crashed": [], "problems": []}, **agent}}}


# --------------------------------------------------------------------------- #
# The key and the clearing, pure
# --------------------------------------------------------------------------- #

def test_a_problems_key_is_its_title_reason_and_when(blank):
    out = rigjs(blank, """
      const k = R.problemKey;
      const crash = {title: 'The recorder exited', reason: 'killed', at: '2026-11-29T21:08:22+00:00'};
      return {
        same: k(crash) === k({...crash}),
        again: k(crash) === k({...crash, at: '2026-11-29T22:00:00+00:00'}),
        otherReason: k(crash) === k({...crash, reason: 'exited with status 1'}),
        otherTitle: k(crash) === k({...crash, title: 'The amp exited'}),
        // A box's kind and source are not its identity.
        kindless: k(crash) === k({...crash, kind: 'agent', from: 'agent'}),
        // No `at`: the reason is the identity.
        warning: k({title: 'No amp', reason: 'NO AMP', at: null}) === k({title: 'No amp', reason: 'NO AMP'}),
        warningChanged: k({title: 'No amp', reason: 'NO AMP'}) === k({title: 'No amp', reason: 'NO AMP and more'}),
      };""")
    assert out == {"same": True, "again": False, "otherReason": False, "otherTitle": False, "kindless": True,
                   "warning": True, "warningChanged": False}


def test_dismissed_keys_are_added_and_taken_away_and_only_strings_are_read_back(blank):
    out = rigjs(blank, """
      const a = {title: 'Pedals', reason: 'the MIDI listener failed'};
      const b = {title: 'Last error (up lead)', reason: 'boom', at: 't'};
      const one = R.dismiss({}, [R.problemKey(a)], 'agent');
      const two = R.dismiss(one, [R.problemKey(b)], 'agent');
      const back = R.undismiss(two, [R.problemKey(a)]);
      return {
        one: [R.isDismissed(one, a), R.isDismissed(one, b)],
        two: [R.isDismissed(two, a), R.isDismissed(two, b)],
        back: [R.isDismissed(back, a), R.isDismissed(back, b)],
        untouched: Object.keys(one).length,
        nothing: R.isDismissed(null, a),
        read: [R.readDismissed(null), R.readDismissed('not json'), R.readDismissed('[1, 2]'), R.readDismissed('7'),
               R.readDismissed(JSON.stringify({x: 'agent', y: 3, z: null})), R.readDismissed(JSON.stringify(two))],
        twoAsRead: JSON.stringify(R.readDismissed(JSON.stringify(two))) === JSON.stringify(two),
      };""")
    assert out["one"] == [True, False] and out["two"] == [True, True] and out["back"] == [False, True]
    assert out["untouched"] == 1, "dismiss returns a new record and leaves the one given alone"
    assert out["nothing"] is False
    assert out["read"][:5] == [{}, {}, {}, {}, {"x": "agent"}]
    assert out["twoAsRead"] is True


def test_what_is_kept_is_capped_the_oldest_going_first(blank):
    out = rigjs(blank, """
      let d = {};
      for (let i = 0; i < R.DISMISSED_MAX + 5; i++) d = R.dismiss(d, ['k' + i], 'agent');
      const many = {}; for (let i = 0; i < R.DISMISSED_MAX + 5; i++) many['k' + i] = 'agent';
      return [Object.keys(d).length, Object.keys(d)[0], 'k' + (R.DISMISSED_MAX + 4) in d,
              Object.keys(R.readDismissed(JSON.stringify(many))).length, R.DISMISSED_MAX];""")
    assert out == [out[4], "k5", True, out[4], out[4]]


def test_a_dismissal_is_forgotten_once_its_problem_has_cleared_and_its_source_was_read(blank):
    out = rigjs(blank, """
      const d = {gone: 'agent', here: 'agent', fileGone: 'file', pageGone: 'page'};
      return {
        // Read: what is not there any more is forgotten, what is, kept.
        allRead: R.keepDismissed(d, ['here'], ['agent', 'file', 'page']),
        // The reload and the profiles not read yet: their absence means nothing.
        agentOnly: R.keepDismissed(d, ['here'], ['agent']),
        // /health in, /live not yet: "Sushi unreachable" is kept.
        liveUnread: R.keepDismissed({gone: 'agent', sushi: 'live'}, [], ['agent', 'file', 'page']),
        // The agent busy or not answering: nothing is forgotten.
        none: R.keepDismissed(d, [], []),
        empty: R.keepDismissed({}, ['here'], ['agent']),
      };""")
    assert out["allRead"] == {"here": "agent"}
    assert out["agentOnly"] == {"here": "agent", "fileGone": "file", "pageGone": "page"}
    assert out["liveUnread"] == {"sushi": "live"}
    assert out["none"] == {"gone": "agent", "here": "agent", "fileGone": "file", "pageGone": "page"}
    assert out["empty"] == {}


def test_the_band_and_the_status_box_of_one_fault_share_its_key(blank):
    out = rigjs(blank, """
      const h = arg;
      const view = R.brokenView(h, {ok: true});
      const box = R.agentProblems(h).find((p) => p.title === 'The recorder exited');
      return [view.keys, R.problemKey(box)];""", health(supervisor={"crashed": [recorder()], "problems": []}))
    assert out[0] == [out[1]]


def test_the_warnings_and_a_failed_start_share_their_boxes_keys_too(blank):
    out = rigjs(blank, """
      const [up, down] = arg;
      const boxes = (h) => R.agentProblems(h).map(R.problemKey);
      return [R.brokenView(up, {ok: true}).keys.every((k) => boxes(up).includes(k)),
              R.brokenView(up, {ok: true}).keys.length,
              R.brokenView(down, null).keys.every((k) => boxes(down).includes(k)),
              R.brokenView(down, null).word];""", [
        health(warnings=["NO AMP in the signal path: the amp exited (test)"]),
        health(rig={"running": False}, last_error={"kind": "lifecycle", "command": ["up", "lead"],
                                                   "message": "no machine file (test)", "at": "2026-11-29T21:00:00+00:00"}),
    ])
    assert out == [True, 1, True, "Start failed"]


def test_a_dismissed_fault_leaves_the_band_but_never_the_broken_state(blank):
    out = rigjs(blank, """
      const [h] = arg;
      const all = R.brokenView(h, {ok: true});
      const recorderKey = all.keys[1];
      const ampKey = all.keys[0];
      const one = R.brokenView(h, {ok: true}, {[ampKey]: 'agent'});
      const both = R.brokenView(h, {ok: true}, {[ampKey]: 'agent', [recorderKey]: 'agent'});
      return {all: [all.word, all.more, all.shownKeys.length, all.hidden],
              one: [one.word, one.more, one.shownKeys, one.hidden, one.actions.map((a) => a.label), /Amp exited/.test(one.title)],
              both: [both.word, both.more, both.shownKeys, both.hidden, both.actions, both.keys.length, /Recorder exited/.test(both.title)],
              recorderKey};""", [health(supervisor={"crashed": [recorder(), exit_record(
        "amp", 8303, -11, at="2026-11-29T21:09:00+00:00", phase="running", config_name="lead", log=None,
        pgid=4242, started_at="2026-11-29T20:00:00+00:00")], "problems": []})])
    assert out["all"] == ["Amp exited", 1, 2, []]
    # The amp dismissed: the band says the recorder, and the amp is not in its title.
    assert out["one"] == ["Recorder exited", 0, [out["recorderKey"]], ["Amp exited"], ["Restart", "Stop"], False]
    # Both: no band, but a view still, so the header keeps its red.
    assert out["both"] == [None, 0, [], ["Amp exited", "Recorder exited"], [], 2, True]


def test_sushi_unreachable_is_keyed_steadily_and_read_from_live(blank):
    """GET /live's failure says gRPC's words, and the agent's outage record
    lets its words follow, so its reason may change from poll to poll: its
    key is the failure's status and the run, and its source is /live."""
    out = rigjs(blank, """
      const [h, other] = arg;
      const live = (status, reason) => ({ok: false, status, reason});
      const a = R.brokenView(h, live(502, 'Sushi stopped answering (call 1)'));
      const b = R.brokenView(h, live(502, 'Sushi stopped answering (call 2)'));
      const timedOut = R.brokenView(h, live(504, 'Sushi did not answer within 5s: read /live before trying again'));
      const nextRun = R.brokenView(other, live(502, 'Sushi stopped answering (call 1)'));
      return {same: a.keys[0] === b.keys[0], ofLive: a.from[a.keys[0]], byStatus: a.keys[0] === timedOut.keys[0],
              byRun: a.keys[0] === nextRun.keys[0], named: a.keys[0] === R.unreachableKey({status: 502}, h.body.rig),
              detail: [a.title.includes('(call 1)'), b.title.includes('(call 2)')],
              hidden: R.brokenView(h, live(502, 'Sushi stopped answering (call 9)'), {[a.keys[0]]: 'live'}).word};""",
        [health(), health(rig={**RUN, "started_at": "2026-11-29T22:00:00+00:00"})])
    assert out == {"same": True, "ofLive": "live", "byStatus": False, "byRun": False, "named": True,
                   "detail": [True, True], "hidden": None}


def test_a_failed_read_of_sushi_is_keyed_by_its_command_kind_and_run_not_its_words_or_time(blank):
    """GET /live's `last_error` (kind "live"), written again by the agent on
    every failed read with new words and a new `at`."""
    out = rigjs(blank, """
      const [rig, other] = arg;
      const failing = {ok: false, status: 502, reason: 'x'};
      const e = (message, at, extra = {}) => ({kind: 'live', command: ['GET', '/live'], message, at, ...extra});
      const key = (err, live = failing, r = rig) => R.problemKey(R.lastErrorProblem(err, r, live));
      const one = e('Sushi stopped answering (read 1)', '2026-11-29T21:00:01+00:00');
      const two = e('Sushi stopped answering (read 2)', '2026-11-29T21:00:02+00:00');
      const gone = e('the rig is up but Sushi is not reachable: SushiUnavailableError: x', 't');
      const late = e('Sushi did not answer within 5s: read /live before trying again', 't');
      return {
        steady: key(one) === key(two),
        unread: key(one, null) === key(two, null) && key(one, null) === key(one),
        answered: [key(one, {ok: true}) === key(two, {ok: true}), key(one, {ok: true}) === key(one)],
        byKind: [key(one) === key(gone), key(one) === key(late), key(gone) === key(late)],
        byRun: key(one) === key(one, failing, other),
        classes: [R.liveReadClass(one.message), R.liveReadClass(gone.message), R.liveReadClass(late.message), R.liveReadClass(null)],
        // A write's failure, and a lifecycle's, are keyed by their words and time.
        others: [R.lastErrorProblem(e('m', 't', {command: ['POST', '/live/set']}), rig, failing).id ?? null,
                 R.lastErrorProblem({kind: 'lifecycle', command: ['up', 'x'], message: 'm', at: 't'}, rig, failing).id ?? null,
                 R.lastErrorProblem({command: ['GET', '/live'], message: 'm', at: 't'}, rig, failing).id ?? null],
        // The band's "Sushi unreachable" is the same failure, keyed alike.
        band: [[502, one], [503, gone], [504, late]].map(([status, err]) =>
          R.unreachableKey({status}, rig) === key(err, {ok: false, status, reason: 'x'})),
      };""", [RUN, {**RUN, "started_at": "2026-11-29T22:00:00+00:00"}])
    assert out == {"steady": True, "unread": True, "answered": [False, False], "byKind": [False, False, False],
                   "byRun": False, "classes": ["failed", "unreachable", "timeout", "failed"],
                   "others": [None, None, None], "band": [True, True, True]}


def test_a_failed_reads_dismissal_is_carried_to_its_record_once_live_answers(blank):
    out = rigjs(blank, """
      const [h] = arg;
      const rig = h.body.rig;
      const err = h.body.agent.last_error;
      const steady = R.liveReadKey(err, rig);
      const own = R.problemKey(R.lastErrorProblem(err, rig, {ok: true}));
      const d = {[steady]: 'live'};
      const carried = R.carryLiveRead(d, h, {ok: true});
      return {
        carried: [carried[own], carried[steady]],
        stillFailing: R.carryLiveRead(d, h, {ok: false, status: 502}) === d,
        notDismissed: R.carryLiveRead({}, h, {ok: true}),
        unread: R.carryLiveRead(d, h, null) === d,
        // Then the steady key, not current with /live answering, is forgotten.
        kept: R.keepDismissed(carried, R.agentProblems(h, {ok: true}).map(R.problemKey), ['agent', 'live']),
        own,
      };""", [health(last_error={"kind": "live", "command": ["GET", "/live"], "message": "Sushi stopped answering (read 7)",
                                "at": "2026-11-29T21:00:07+00:00"})])
    assert out["carried"] == ["agent", "live"]
    assert out["stillFailing"] is True and out["unread"] is True and out["notDismissed"] == {}
    assert out["kept"] == {out["own"]: "agent"}


def test_each_band_fault_says_where_it_was_read_from(blank):
    out = rigjs(blank, """
      const [crashed, warned, down] = arg;
      const froms = (v) => v.keys.map((k) => v.from[k]);
      return [froms(R.brokenView(crashed, {ok: true})), froms(R.brokenView(warned, {ok: true})),
              froms(R.brokenView(down, null))];""",
        [health(supervisor={"crashed": [recorder()], "problems": []}),
         health(warnings=["NO AMP in the signal path: the amp exited (test)"]),
         health(rig={"running": False}, last_error={"kind": "lifecycle", "command": ["up", "lead"],
                                                    "message": "no machine file (test)", "at": "t"})])
    assert out == [["agent"], ["agent"], ["agent"]]


def test_a_rig_that_is_not_broken_is_none_whatever_is_dismissed(blank):
    out = rigjs(blank, "return R.brokenView(arg, {ok: true}, {anything: 'agent'});", health())
    assert out is None


# --------------------------------------------------------------------------- #
# In Chromium
# --------------------------------------------------------------------------- #

def page_at(browser, served, screen, width=None, height=None):
    size = {"width": width or (390 if screen == "stage" else 1440), "height": height or (844 if screen == "stage" else 900)}
    page = Page(browser, f"{served.url}/#{screen}", **size)
    page.page.wait_for_selector(".card" if screen == "stage" else ".unit")
    return page


def crash_the_recorder(served, at="2026-11-29T21:08:22+00:00"):
    up = served.state["describe"]()
    served.agent.supervisor.crashed[:] = [recorder(at=at, pgid=up["pgid"], started_at=up["started_at"])]


def stored(p):
    return json.loads(p.evaluate(f"() => localStorage.getItem('{KEY}') || '{{}}'"))


BROKEN = re.compile(r"\bis-broken\b")


def test_a_box_dismissed_on_the_rack_stays_hidden_over_a_reload_until_it_happens_again(browser):
    with Served() as served:
        page = page_at(browser, served, "rack")
        p = page.page
        crash_the_recorder(served)
        box = p.locator("header .problem.agent", has_text="The recorder exited")
        expect(box).to_have_count(1)
        band = p.locator("section.broken")
        expect(band.locator(".broken-word")).to_have_text("Recorder exited")
        # Locked, as the page starts: the × is not behind the lock.
        expect(p.locator("button.lock")).to_have_text("Locked")
        x = p.get_by_role("button", name="Dismiss The recorder exited")
        expect(x).to_have_attribute("title", "Hide this until it happens again")
        # The box's words are still its words alone: the × is drawn, not text.
        expect(box).to_have_text(re.compile(r"^The recorder exited\s*\S+"))
        assert "×" not in box.text_content()
        x.click()
        expect(box).to_have_count(0)
        # One problem, one dismissal: the band that says it goes too, but the
        # rig is still broken, and says so: the header's red, and a link.
        expect(band).to_be_hidden()
        expect(p.locator(".screen")).to_have_class(BROKEN)
        link = p.locator("header .problems-hidden")
        expect(link).to_have_text("Show 1 hidden")
        expect(link).to_have_attribute("title", re.compile(r"still broken.*The recorder exited"))
        assert served.lifecycle.calls == [], "hiding a message changes nothing on the rig"
        assert len(stored(p)) == 1
        # A reload keeps it hidden.
        p.reload()
        p.wait_for_selector(".unit")
        expect(p.locator("header .problems-hidden")).to_have_text("Show 1 hidden")
        expect(p.locator("header .problem.agent", has_text="The recorder exited")).to_have_count(0)
        expect(p.locator("section.broken")).to_be_hidden()
        expect(p.locator(".screen")).to_have_class(BROKEN)
        # The recorder exits again, a new `at`: it shows again, box and band, and
        # the old one, cleared, is forgotten.
        crash_the_recorder(served, at="2026-11-29T22:15:00+00:00")
        expect(p.locator("header .problem.agent", has_text="The recorder exited")).to_have_count(1)
        expect(p.locator("section.broken .broken-word")).to_have_text("Recorder exited")
        expect(p.locator("header .problems-hidden")).to_have_count(0)
        p.wait_for_function(f"() => (localStorage.getItem('{KEY}') || '{{}}') === '{{}}'")
        page.close()


def test_show_hidden_brings_the_band_and_its_fix_back(browser):
    with Served() as served:
        page = page_at(browser, served, "rack")
        p = page.page
        crash_the_recorder(served)
        p.get_by_role("button", name="Dismiss The recorder exited").click()
        p.locator("header .problems-hidden").click()
        expect(p.locator("section.broken .broken-word")).to_have_text("Recorder exited")
        expect(p.locator("section.broken").get_by_role("button", name="Restart")).to_be_visible()
        expect(p.locator("header .problem.agent", has_text="The recorder exited")).to_have_count(1)
        assert stored(p) == {}
        page.close()


def test_the_band_dismissed_on_a_phones_stage_locked_and_its_box_with_it(browser):
    with Served() as served:
        page = page_at(browser, served, "stage", width=390)
        p = page.page
        crash_the_recorder(served)
        band = p.locator("section.broken")
        expect(band.locator(".broken-word")).to_have_text("Recorder exited")
        expect(p.locator("button.lock")).to_have_text("Locked")
        x = band.get_by_role("button", name="Dismiss Recorder exited")
        expect(x).to_have_attribute("title", "Hide this until it happens again")
        # On a phone the × is beside the word, above Restart and Stop, and
        # big enough for a thumb.
        xb, word, restart = x.bounding_box(), band.locator(".broken-word").bounding_box(), \
            band.get_by_role("button", name="Restart").bounding_box()
        assert xb["y"] + xb["height"] <= restart["y"] and xb["x"] > word["x"], (xb, word, restart)
        assert xb["width"] >= 44 and xb["height"] >= 44
        x.click()
        expect(band).to_be_hidden()
        expect(p.locator("header .problem.agent", has_text="The recorder exited")).to_have_count(0)
        expect(p.locator(".screen")).to_have_class(BROKEN)
        expect(p.locator("header .problems-hidden")).to_have_text("Show 1 hidden")
        width = p.evaluate("() => [document.documentElement.scrollWidth, innerWidth]")
        assert width[0] <= width[1], width
        p.reload()
        p.wait_for_selector(".card")
        expect(p.locator("header .problems-hidden")).to_have_text("Show 1 hidden")
        expect(p.locator("section.broken")).to_be_hidden()
        page.close()


def test_a_box_on_the_stage_is_dismissed_with_its_own_x(browser):
    with Served() as served:
        page = page_at(browser, served, "stage", width=390)
        p = page.page
        served.agent.supervisor.problems.append({"kind": "stuck", "at": "2026-11-29T21:09:00+00:00",
                                                 "message": "the rig's group would not stop: pids 1, 2 are left"})
        box = p.locator("header .problem.agent", has_text="The rig's supervisor")
        expect(box).to_have_count(1)
        box.get_by_role("button", name="Dismiss The rig's supervisor").click()
        expect(box).to_have_count(0)
        # Not broken: nothing extra in the zone.
        expect(p.locator("header .problems")).to_be_empty()
        expect(p.locator(".screen")).not_to_have_class(BROKEN)
        page.close()


def test_a_standing_problem_stays_hidden_until_it_changes_and_is_forgotten_once_it_clears(browser):
    """A problem with no `at` (the supervisor's here, written without one):
    its reason is its identity."""
    with Served() as served:
        page = page_at(browser, served, "rack")
        p = page.page
        problems = served.agent.supervisor.problems
        problems.append({"kind": "stuck", "message": "the group holder of x (pid 9) exited"})
        box = p.locator("header .problem.agent", has_text="The rig's supervisor")
        box.get_by_role("button", name="Dismiss The rig's supervisor").click()
        expect(box).to_have_count(0)
        expect(p.locator("header .problems")).to_be_empty()
        assert len(stored(p)) == 1
        # The same words on every poll stay hidden.
        p.wait_for_timeout(2500)
        expect(box).to_have_count(0)
        # Different words: shown.
        problems[:] = [{"kind": "stuck", "message": "the group holder of x (pid 10) exited"}]
        expect(box).to_have_attribute("title", re.compile(re.escape("pid 10")))
        # Cleared: both dismissals forgotten, so the first words coming back show.
        problems[:] = []
        expect(box).to_have_count(0)
        p.wait_for_function(f"() => (localStorage.getItem('{KEY}') || '{{}}') === '{{}}'")
        problems[:] = [{"kind": "stuck", "message": "the group holder of x (pid 9) exited"}]
        expect(box).to_have_count(1)
        page.close()


def test_storage_that_refuses_still_hides_the_box_for_the_pages_life(browser):
    with Served() as served:
        page = Page(browser, "about:blank", width=1440, height=900)
        p = page.page
        p.add_init_script("Object.defineProperty(window, 'localStorage', {get() { throw new Error('denied (test)'); }});")
        p.goto(f"{served.url}/#rack")
        p.wait_for_selector(".unit")
        crash_the_recorder(served)
        x = p.get_by_role("button", name="Dismiss The recorder exited")
        x.click()
        expect(p.locator("header .problem.agent", has_text="The recorder exited")).to_have_count(0)
        expect(p.locator("section.broken")).to_be_hidden()
        expect(p.locator(".screen")).to_have_class(BROKEN)
        page.close()


def test_another_tabs_dismissal_is_seen(browser):
    with Served() as served:
        context = browser.new_context(viewport={"width": 1440, "height": 900})
        errors = []
        one, two = context.new_page(), context.new_page()
        for tab in (one, two):
            tab.on("pageerror", lambda e: errors.append(str(e)))
            tab.goto(f"{served.url}/#rack")
            tab.wait_for_selector(".unit")
        crash_the_recorder(served)
        for tab in (one, two):
            expect(tab.locator("header .problem.agent", has_text="The recorder exited")).to_have_count(1)
        one.get_by_role("button", name="Dismiss The recorder exited").click()
        expect(two.locator("header .problem.agent", has_text="The recorder exited")).to_have_count(0)
        expect(two.locator("section.broken")).to_be_hidden()
        context.close()
        assert errors == []


def test_sushi_unreachable_dismissed_stays_hidden_over_polls_and_a_reload_until_it_answers(browser):
    """Its reason changes on every read here (a count in it), as gRPC's words
    may on the rig; the dismissal holds for the outage, over a reload, and
    once Sushi answers it is forgotten, so the next outage is said."""
    from ui_fake import UiRig

    from sushi_rig.live import LiveError

    rig = UiRig()
    calls = []

    def refuse(*_):
        calls.append(1)
        raise LiveError(f"Sushi stopped answering (test, read {len(calls)})")

    with Served(rig) as served:
        page = page_at(browser, served, "rack")
        p = page.page
        rig.connect = refuse
        band = p.locator("section.broken")
        expect(band.locator(".broken-word")).to_have_text("Sushi unreachable")
        band.get_by_role("button", name="Dismiss Sushi unreachable").click()
        expect(band).to_be_hidden()
        assert list(stored(p).values()) == ["live"]
        seen = len(calls)
        p.wait_for_timeout(3500)
        assert len(calls) >= seen + 3, "the reads went on, each with words of its own"
        expect(band).to_be_hidden()
        expect(p.locator(".screen")).to_have_class(BROKEN)
        expect(p.locator("header .problems-hidden")).to_have_text("Show 1 hidden")
        # A reload: /health may be read before /live; the dismissal is kept.
        p.reload()
        p.wait_for_selector(".bar.zones")
        p.wait_for_timeout(3500)
        expect(p.locator("section.broken")).to_be_hidden()
        expect(p.locator("header .problems-hidden")).to_have_text("Show 1 hidden")
        assert list(stored(p).values()) == ["live"]
        # Sushi answers: the outage is over, and its dismissal forgotten. The
        # agent keeps the failed read's record (all but an outage's, until a
        # live change works), and the dismissal is carried to it, so what is
        # left is that record's own key, from /health.
        del rig.connect
        p.wait_for_selector(".unit")
        p.wait_for_function(f"() => !Object.values(JSON.parse(localStorage.getItem('{KEY}') || '{{}}')).includes('live')")
        assert list(stored(p).values()) == ["agent"]
        expect(p.locator(".screen")).not_to_have_class(BROKEN)
        # The next outage is said.
        rig.connect = refuse
        expect(p.locator("section.broken .broken-word")).to_have_text("Sushi unreachable")
        del rig.connect
        page.close()


def test_the_last_error_of_a_failed_read_stays_hidden_while_its_words_and_time_change(browser):
    """The agent writes GET /live's failure into `last_error` on every failed
    read, its message and `at` new each time: the box hidden stays hidden for
    the outage, and after it, and the next outage is said again."""
    from ui_fake import UiRig

    from sushi_rig.live import LiveError

    rig = UiRig()
    calls = []

    def refuse(*_):
        calls.append(1)
        raise LiveError(f"Sushi stopped answering (test, read {len(calls)})")

    def last_error(p):
        return p.evaluate("async () => (await (await fetch('/health')).json()).agent.last_error")

    with Served(rig) as served:
        page = page_at(browser, served, "rack")
        p = page.page
        rig.connect = refuse
        box = p.locator("header .problem.agent", has_text="Last error (GET /live)")
        expect(box).to_have_count(1)
        before = last_error(p)
        box.get_by_role("button", name="Dismiss Last error (GET /live)").click()
        expect(box).to_have_count(0)
        # One failure, one dismissal: the band that says it goes too.
        expect(p.locator("section.broken")).to_be_hidden()
        assert list(stored(p).values()) == ["live"]
        p.wait_for_timeout(3500)
        after = last_error(p)
        assert after["message"] != before["message"] and after["at"] != before["at"], (before, after)
        expect(box).to_have_count(0)
        expect(p.locator("section.broken")).to_be_hidden()
        p.reload()
        p.wait_for_selector(".bar.zones")
        p.wait_for_timeout(2500)
        expect(p.locator("header .problem.agent", has_text="Last error (GET /live)")).to_have_count(0)
        # Sushi answers: the agent keeps the record, and the box stays hidden.
        del rig.connect
        p.wait_for_selector(".unit")
        p.wait_for_function(f"() => !Object.values(JSON.parse(localStorage.getItem('{KEY}') || '{{}}')).includes('live')")
        assert last_error(p)["command"] == ["GET", "/live"]
        p.wait_for_timeout(2500)
        expect(box).to_have_count(0)
        # The next outage is said, box and band.
        rig.connect = refuse
        expect(box).to_have_count(1)
        expect(p.locator("section.broken .broken-word")).to_have_text("Sushi unreachable")
        del rig.connect
        page.close()
