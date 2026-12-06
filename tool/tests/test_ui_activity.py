"""The top of the page in three zones (#245): the rig's status, read only;
the activity, what happened and what waits for an answer, with Undo, pinned
at the top once the header has scrolled away; and the controls (the master,
the Lock, Stage and Help).

The activity model is rig.js's (`activityView`, `activitySeen`,
`activityRemember`, `activityBusy`), tested here pure, in a bare page as the
rest of rig.js is. Then the zones in Chromium, against the fake rig: where
each zone is, that the activity bar stays in view, that a question is
answered from it for the strip it was asked for, and the stage's.

Not tested here: a real phone, and Safari (sticky positioning is seen in
headless Chromium only).
"""

from __future__ import annotations

import re

import pytest

pytest.importorskip("aiohttp")
from playwright.sync_api import expect  # noqa: E402

from ui_fake import Served  # noqa: E402

from test_ui import Page, blank, browser, rigjs, served, until  # noqa: E402,F401


# --------------------------------------------------------------------------- #
# The activity model, pure (rig.js)
# --------------------------------------------------------------------------- #

def test_the_bar_shows_the_newest_question_and_the_last_results_and_counts_the_rest(blank):
    out = rigjs(blank, """
      const item = (id, n) => ({id, n, ok: true, title: id});
      const items = [item('a', 1), item('b', 4), item('c', 2), item('d', 3)];
      const asks = [{key: 'stop', n: 5, q: 'Stop?'}, {key: 'save-restart', n: 6, q: 'Restart?'}];
      const past = [{id: 'old', n: 0, title: 'old'}, {id: 'c', n: 2, title: 'c, standing again'}];
      const ids = (v) => ({ask: v.ask && v.ask.key, busy: v.busy, shown: v.shown.map((i) => i.id),
        asks: v.more.asks.map((a) => a.key), items: v.more.items.map((i) => i.id), past: v.more.past.map((p) => p.id), count: v.count});
      return {
        wide: ids(R.activityView(items, [], [], {wide: true})),
        wideAsking: ids(R.activityView(items, asks, past, {wide: true})),
        narrow: ids(R.activityView(items, [], [], {wide: false})),
        narrowAsking: ids(R.activityView(items, asks, [], {wide: false})),
        busy: ids(R.activityView(items, [], [], {wide: false, busy: 'Restarting electric_board…'})),
        idle: ids(R.activityView([], [], [], {wide: true})),
      };""")
    # A laptop: the last three results, newest first.
    assert out["wide"] == {"ask": None, "busy": None, "shown": ["b", "d", "c"], "asks": [], "items": ["a"], "past": [],
                           "count": 1}
    # The newest question only; an older one waits in "+n", answerable there.
    # The past (`history`) is in "+n" too, less what stands again.
    assert out["wideAsking"] == {"ask": "save-restart", "busy": None, "shown": ["b", "d"], "asks": ["stop"],
                                 "items": ["c", "a"], "past": ["old"], "count": 4}
    # A phone: the latest only, and beside a question or a busy line none.
    assert out["narrow"]["shown"] == ["b"] and out["narrow"]["count"] == 3
    assert out["narrowAsking"]["shown"] == [] and out["narrowAsking"]["count"] == 5
    assert out["busy"]["busy"] == "Restarting electric_board…" and out["busy"]["shown"] == []
    assert out["idle"] == {"ask": None, "busy": None, "shown": [], "asks": [], "items": [], "past": [], "count": 0}


def test_each_result_and_question_keeps_the_place_and_time_it_was_first_seen(blank):
    out = rigjs(blank, """
      const a = {id: 'a', ok: true, title: 'Saved electric_board'};
      const b = {id: 'b', ok: false, title: 'Not removed', said: 'busy', channel: 'vocal'};
      const one = R.activitySeen(null, [a], [{key: 'stop'}], 1000, 0);
      const two = R.activitySeen(one.seen, [a, b], [{key: 'stop'}], 2000, one.counter, one.times);
      const three = R.activitySeen(two.seen, [b], [], 3000, two.counter, two.times);
      // `a` back again (drawn on the rack only, and the rack shown again): its time is its own.
      const four = R.activitySeen(three.seen, [a, b], [{key: 'stop'}], 4000, three.counter, three.times);
      const t = (s, id) => { const x = s.seen.items.get(id); return [x.n, x.at]; };
      return {
        one: t(one, 'a'), twoA: t(two, 'a'), twoB: t(two, 'b'),
        stop: [one.seen.asks.get('stop'), two.seen.asks.get('stop')],
        gone: three.gone, againA: t(four, 'a'), againStop: four.seen.asks.get('stop'),
      };""")
    assert out["one"] == [1, 1000]
    assert out["twoA"] == [1, 1000] and out["twoB"] == [3, 2000], "the same result keeps its number and time"
    assert out["stop"][0] == out["stop"][1] == {"n": 2, "at": 1000}, "a question open keeps its own"
    # What went is kept by its words, for the "+n" list, never its buttons.
    assert out["gone"] == [{"id": "a", "ok": True, "title": "Saved electric_board", "said": None, "detail": None,
                            "channel": None, "elsewhere": False, "n": 1, "at": 1000}]
    assert out["againA"] == [1, 1000]
    assert out["againStop"] == {"n": 4, "at": 4000}, "a question asked again is a new question"


def test_the_past_is_one_entry_a_result_newest_first_and_bounded(blank):
    out = rigjs(blank, """
      const many = Array.from({length: 30}, (_, i) => ({id: 'r' + i, n: i, title: 't' + i}));
      const kept = R.activityRemember([], many);
      const again = R.activityRemember(kept, [{id: 'r29', n: 29, title: 'once'}]);
      return {count: kept.length, first: kept[0].id, last: kept[kept.length - 1].id, keep: R.ACTIVITY_KEEP,
              again: again.filter((h) => h.id === 'r29').length};""")
    assert out == {"count": 20, "first": "r29", "last": "r10", "keep": 20, "again": 1}


def test_what_is_running_is_said_in_a_word_or_two(blank):
    out = rigjs(blank, """
      return [R.activityBusy({pending: {op: 'switch', name: 'clean'}}),
              R.activityBusy({agentBusy: 'up'}),
              R.activityBusy({saving: true}),
              R.activityBusy({undoing: true, saving: true}),
              R.activityBusy({amp: 'amp/models/Edge.nam'}),
              R.activityBusy({removing: 'vocal'}),
              R.activityBusy({loading: 'board'}),
              R.activityBusy({})];""")
    assert out == ["Switching to clean…", "up is running", "Saving…", "Undoing…", "Loading Edge…",
                   "Removing vocal…", "Loading onto board…", None]


# --------------------------------------------------------------------------- #
# The zones, in Chromium
# --------------------------------------------------------------------------- #

def unlock(p):
    lock = p.locator("button.lock")
    lock.click()
    lock.click()
    expect(lock).to_have_text("Lock off · editing")


# --------------------------------------------------------------------------- #
# The past, and changes made elsewhere (#242's pushes)
# --------------------------------------------------------------------------- #

def test_a_change_the_page_did_not_make_is_found_in_the_log_by_its_signature(blank):
    out = rigjs(blank, """
      const e = (op, at, args) => ({op, at, args, previous: null});
      const log = (first, entries) => ({ok: true, first, log: entries});
      const mine = new Set([R.logSignature(e('add', '10:00:01', {name: 'slap', track: 'board'}))]);
      const start = R.elsewhereSeen(null, log(0, [e('rig', '09:00:00', {rig: 'a'})]), mine, 'agent-1');
      const next = R.elsewhereSeen(start.seen, log(0, [e('rig', '09:00:00', {rig: 'a'}),
        e('add', '10:00:01', {name: 'slap', track: 'board'}), e('parameter', '10:00:02', {processor: 'x'}),
        e('move', '10:00:03', {processor: 'delay', direction: 'up'}), e('rig', '10:00:04', {rig: 'clean'})]), mine, 'agent-1');
      const again = R.elsewhereSeen(next.seen, log(2, [e('parameter', '10:00:02', {processor: 'x'}),
        e('move', '10:00:03', {processor: 'delay', direction: 'up'}), e('rig', '10:00:04', {rig: 'clean'})]), mine, 'agent-1');
      const restarted = R.elsewhereSeen(next.seen, log(0, [e('save', '11:00:00', {rig: 'clean'})]), mine, 'agent-2');
      return {
        start: start.found, startSeen: start.seen,
        found: next.found.map((f) => [f.index, f.entry.op]), said: next.found.map((f) => R.elsewhereSaid(f.entry)),
        again: again.found, restarted: restarted.found, restartedSeen: restarted.seen,
        inline: R.answerEntry({ok: true, op: 'move', at: 't', args: {a: 1}, previous: [], chain: []}),
        nested: R.answerEntry({ok: true, how: 'live', entry: {op: 'rig', at: 't', args: {rig: 'b'}}}),
        none: R.answerEntry({ok: true, said: 'Opened'}),
        unread: R.elsewhereSeen(next.seen, null, mine, 'agent-1').seen,
      };""")
    assert out["start"] == [] and out["startSeen"] == {"agent": "agent-1", "next": 1}, "what is there at first is not news"
    # This page's add is known by its signature; a knob is never said.
    assert out["found"] == [[3, "move"], [4, "rig"]]
    assert out["said"] == [{"title": "Moved", "detail": "Moved delay up", "channel": None},
                           {"title": "Switched", "detail": "Switched to clean", "channel": None}]
    assert out["again"] == [], "each entry is judged once, the log's numbering kept"
    assert out["restarted"] == [] and out["restartedSeen"] == {"agent": "agent-2", "next": 1}, \
        "an agent started again: its log is where the page starts from"
    assert out["inline"] == {"op": "move", "at": "t", "args": {"a": 1}}
    assert out["nested"] == {"op": "rig", "at": "t", "args": {"rig": "b"}}
    assert out["none"] is None
    assert out["unread"] == {"agent": "agent-1", "next": 5}, "an unread log changes nothing"


# --------------------------------------------------------------------------- #
# PR #251's review
# --------------------------------------------------------------------------- #


def test_the_times_kept_let_go_of_what_is_unseen_first(blank):
    """Review finding 4: past 200 ids the oldest-set went first, whatever was
    still shown; a result seen all along must keep its time."""
    out = rigjs(blank, """
      const a = {id: 'standing', ok: true, title: 'standing'};
      let s = R.activitySeen(null, [a], [], 1000, 0);
      for (let i = 0; i < 250; i++) {
        s = R.activitySeen(s.seen, [a, {id: 'r' + i, ok: true, title: 'r'}], [], 2000 + i, s.counter, s.times);
      }
      const t = s.seen.items.get('standing');
      return {n: t.n, at: t.at, size: s.times.size, kept: s.times.has('standing')};""")
    assert out == {"n": 1, "at": 1000, "size": 200, "kept": True}


def test_an_unknown_agent_start_is_no_sign_of_another_agent(blank):
    """Review finding 5: a poll whose /health said no start reset the log's
    baseline, and changes made elsewhere across it were never said."""
    out = rigjs(blank, """
      const e = (op, at, args) => ({op, at, args, previous: null});
      const log = (entries) => ({ok: true, first: 0, log: entries});
      const one = [e('rig', 't0', {rig: 'a'})];
      const two = [...one, e('move', 't1', {processor: 'delay', direction: 'up'})];
      const s1 = R.elsewhereSeen(null, log(one), new Set(), 'agent-1');
      const unknown = R.elsewhereSeen(s1.seen, log(two), new Set(), null);
      const back = R.elsewhereSeen(s1.seen, log(two), new Set(), 'agent-1');
      return {unknown: unknown.found.map((f) => f.entry.op), seen: unknown.seen, back: back.found.length};""")
    assert out == {"unknown": ["move"], "seen": {"agent": "agent-1", "next": 2}, "back": 1}


