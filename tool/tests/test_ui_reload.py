"""The running rig's file reloaded, and a channel moved, on the page (#142):
"File changed" in the status zone when the file differs from what plays,
Reload in the activity zone (from it, and from a rack edit's answer) saying
"Live" or "Restart?" first, and a strip's move up and down.

Two layers, as test_ui_channel_remove.py has them: rig.js's decisions
imported into a bare page, then the rack driven in Chromium against a real
agent over the fake of `ui_fake.py`, with a checkout in a temporary folder
whose rig file a test edits by hand, or the agent's real routes write.

What stands in for what. Whether the file differs from what plays, and
whether its reload is live or a restart, is the agent's real `rigfile.diff`
of the fake's running config (the real compile of the file as it was) and
the file now. The switch the reload makes is `UiLifecycle.switch_held`,
which says "live" unless a test says restart, and then the fake takes the
file's chains and compile (`UiSave.switched`). Nothing here is Sushi, the
rig machine or a phone.
"""

from __future__ import annotations

import re

import pytest
import yaml

pytest.importorskip("aiohttp")

from test_ui import Watched, blank, browser, expect, rigjs, served  # noqa: E402,F401
from ui_fake import Served  # noqa: E402


@pytest.fixture
def files_served():
    with Served(save=True) as served:
        yield served


def rack(browser, served):
    page = Watched(browser, served, "/#rack")
    page.page.wait_for_selector(".unit")
    return page


def unlock(p):
    lock = p.locator("button.lock")
    lock.click()
    lock.click()
    expect(lock).to_have_text("Lock off · editing")


def path_of(served):
    return served.save.root / "config" / "rigs" / "electric_board.yaml"


def channels(served):
    return [c["name"] for c in yaml.safe_load(path_of(served).read_text())["channels"]]


def bar(p):
    return p.locator(".activity")


def reloads(served):
    return [c for c in served.lifecycle.calls if c[:1] == ["switch"]]


def hand_edit_delay(served, mix):
    """The board's delay given a parameter by hand, as a person would."""
    text = path_of(served).read_text()
    marker = "  - name: delay\n"
    at = text.index(marker) + len(marker)
    line_end = text.index("\n", at) + 1  # its uri line
    path_of(served).write_text(text[:line_end] + f"    parameters: {{mix: {mix}}}\n" + text[line_end:])


# --------------------------------------------------------------------------- #
# The decisions, pure (rig.js)
# --------------------------------------------------------------------------- #

def test_the_calls_the_words_and_the_lock(blank):
    out = rigjs(blank, """
      const filed = [{name: 'board'}, {name: 'vocal'}, {name: 'keys'}];
      return {
        calls: [R.reloadCall({}, 'electric_board'), R.reloadCall({discard: true, restart: true, label: 'x'})],
        move: R.moveChannelCall('my rig', 'my vocal', 'up'),
        can: [R.canMoveChannel(filed, 'board', 'up'), R.canMoveChannel(filed, 'board', 'down'),
              R.canMoveChannel(filed, 'keys', 'down'), R.canMoveChannel(filed, 'vocal', 'up'),
              R.canMoveChannel(filed, 'drums', 'up'), R.canMoveChannel(null, 'board', 'down')],
        words: [R.reloadWord('live'), R.reloadWord('restart'), R.reloadWord(null)],
        undo: ['reload', 'move_channel'].map((act) => R.undoButton({ok: true, body: {next: {seq: 3, kind: 'file', act,
          label: `${act} x`, can: true}}}, {locked: true})),
        busy: R.activityBusy({reloading: true}),
      };""")
    assert out["calls"][0] == {"path": "/rig/reload", "json": {"restart": False, "rig": "electric_board"}}
    assert out["calls"][1] == {"path": "/rig/reload", "json": {"restart": True, "discard": True}}
    assert out["move"] == {"path": "/rigs/my%20rig/channels/my%20vocal/move", "json": {"direction": "up"}}
    assert out["can"] == [False, True, False, True, False, False]
    assert out["words"] == ["Live", "Restart?", "Restart?"]
    assert [u["disabled"] for u in out["undo"]] == [True, True], "the lock holds a reload's and a move's Undo"
    assert out["busy"] == "Reloading…"


def test_what_file_changed_says(blank):
    out = rigjs(blank, """
      const look = (body) => ({ok: true, status: 200, body: {ok: true, rig: 'r', file: 'config/rigs/r.yaml', ...body}});
      return {
        same: R.fileChanged(look({changed: false})),
        unknown: R.fileChanged(look({changed: null})),
        down: R.fileChanged({ok: false, status: 0, body: null}),
        live: R.fileChanged(look({changed: true, how: 'live', why: [], unsaved: 0})),
        restart: R.fileChanged(look({changed: true, how: 'restart', why: [{code: 'track_added', detail: "track 'keys'"}],
          unsaved: 2})),
        broken: R.fileChanged(look({changed: true, how: null, problem: 'not reloaded: no role x-in', code: 'rig_problem'})),
      };""")
    assert out["same"] is None and out["unknown"] is None and out["down"] is None
    assert (out["live"]["title"], out["live"]["word"], out["live"]["how"]) == ("File changed", "Live", "live")
    assert out["live"]["detail"] == "config/rigs/r.yaml differs from what r plays: Reload plays it live."
    assert out["restart"]["word"] == "Restart?"
    assert out["restart"]["detail"] == ("config/rigs/r.yaml differs from what r plays: Reload restarts it "
                                        "(track 'keys'). 2 unsaved changes: a reload drops them.")
    assert out["broken"]["word"] == "Won't load" and out["broken"]["problem"]


CUT = "the keep buffer's group stems have a cut at the move"


@pytest.mark.parametrize("call, shown, hover", [
    ("R.revertOutcome('r', {ok: true, body: {file: 'config/rigs/r.yaml', running: true, how: 'live', notes: [CUT]}})",
     "title", "text"),
    ("R.loadOutcome('vocal', {rig: 'other', channel: 'keys'}, {ok: true, body: {file: 'config/rigs/r.yaml', "
     "how: 'live', why: [], notes: [CUT]}})", "title", "notes"),
    ("R.undoOutcome({ok: true, body: {said: 'Undone: reload r', how: 'switched', rig: 'r', notes: [CUT]}})",
     "text", "title"),
])
def test_a_revert_a_load_or_an_undo_that_moves_a_channel_says_the_cut_where_it_shows(blank, call, shown, hover):
    """Each of them switches through `_revert_switch`, whose answer carries a
    group move's `notes` (#400): said in the words that show, as a reload
    says it, and in the hover (#462's review). A restart has no cut."""
    restart = call.replace("how: 'live'", "how: 'restart'").replace("how: 'switched'", "how: 'restart'")
    said = rigjs(blank, f"""
      const CUT = {CUT!r};
      return {{moved: {call}, restarted: {restart}}};""")
    out = said["moved"]
    assert out[shown].endswith(f" · Note: {CUT}"), out
    held = out[hover] if isinstance(out[hover], list) else [out[hover]]
    assert any(f"Note: {CUT}." in h for h in held), out
    assert "Note:" not in said["restarted"][shown], said["restarted"]


def test_what_a_reload_says_and_the_second_tap_each_refusal_offers(blank):
    out = rigjs(blank, """
      const ok = (body) => ({ok: true, status: 200, body: {ok: true, file: 'config/rigs/r.yaml', ...body}});
      const no = (code, reason, body = {}) => ({ok: false, status: 409, code, reason, body: {ok: false, code, reason, ...body}});
      return {
        live: R.reloadOutcome(ok({how: 'live', why: []})),
        cut: R.reloadOutcome(ok({how: 'live', why: [], notes: ["the keep buffer's group stems have a cut at the move"]})),
        restart: R.reloadOutcome(ok({how: 'restart', why: [{code: 'track_added', detail: "track 'keys'"}],
          discard: {note: '1 unsaved change dropped: the rig restarted from its file, which drops them'}})),
        same: R.reloadOutcome(ok({how: 'unchanged', note: 'config/rigs/r.yaml is what r plays: nothing to reload'})),
        unsaved: R.reloadOutcome(no('unsaved', 'r is running with 1 change made through the agent and not saved')),
        restarts: R.reloadOutcome(no('restarts', 'nothing was changed: reloading r restarts Sushi: track_added',
          {why: [{code: 'track_added', detail: "track 'keys'"}]}), {discard: true}),
        broken: R.reloadOutcome(no('rig_problem', 'not reloaded: r.yaml cannot be wired')),
        unswitched: R.reloadOutcome(no('not_switched', "r's file was read again, but the rig was not switched to it",
          {written: true, midi_note: 'the pedals follow the rig as it runs'})),
      };""")
    assert (out["live"]["title"], out["live"]["said"]) == ("Reloaded", "Live")
    assert out["live"]["text"] == "Played config/rigs/r.yaml live, with no restart."
    assert out["live"]["notes"] == []
    # A reload that moved a channel while the keep buffer holds every stem:
    # said where it shows, not only in the hover (#448's review).
    assert out["cut"]["said"] == "Live · Note: the keep buffer's group stems have a cut at the move"
    assert out["cut"]["notes"] == ["Note: the keep buffer's group stems have a cut at the move."]
    assert (out["restart"]["said"], out["restart"]["text"]) == ("Restarted", "Restarted to play config/rigs/r.yaml (track 'keys').")
    assert out["restart"]["notes"] == ["1 unsaved change dropped: the rig restarted from its file, which drops them."]
    assert out["same"]["title"] == "Unchanged" and out["same"]["offer"] is None
    assert out["unsaved"]["title"] == "Not reloaded"
    assert out["unsaved"]["offer"] == {"label": "Reload anyway", "discard": True}
    assert out["restarts"]["ask"] == "restart"
    assert out["restarts"]["offer"] == {"discard": True, "restart": True}, "what was said yes to is kept"
    assert out["restarts"]["why"] == [{"code": "track_added", "detail": "track 'keys'"}]
    assert out["broken"]["title"] == "Not reloaded" and out["broken"]["offer"] is None
    assert out["broken"]["said"] == "r.yaml cannot be wired"
    assert out["unswitched"]["title"] == "Not switched"
    assert out["unswitched"]["notes"] == ["the pedals follow the rig as it runs."]


def test_a_rack_edit_offers_a_reload_saying_live_or_restart(blank):
    out = rigjs(blank, """
      const ok = (body) => ({ok: true, status: 200, body: {ok: true, rig: 'r', file: 'config/rigs/r.yaml', running: true,
        offer: 'reload', ...body}});
      return {
        live: R.rigFileOutcome('input', "vocal's input", ok({how_reload: 'live', why: []})),
        restart: R.rigFileOutcome('move', 'vocal up', ok({how_reload: 'restart',
          why: [{code: 'track_order', detail: "['board', 'vocal'] becomes ['vocal', 'board']"}]})),
        other: R.rigFileOutcome('move', 'vocal up', ok({running: false, offer: null})),
        refused: R.rigFileOutcome('move', 'board up', {ok: false, status: 409, code: 'edge', reason: 'nothing was written: board is already r\\'s first channel', body: {}}),
      };""")
    assert out["live"]["offer"] == {"op": "reload", "name": "r", "label": "Reload", "how": "live", "why": []}
    assert out["live"]["text"] == ("Wrote config/rigs/r.yaml in place, keeping its comments. r keeps playing as it was "
                                   "until it is reloaded: Reload plays it live.")
    assert out["restart"]["title"] == "Moved vocal up" and out["restart"]["offer"]["how"] == "restart"
    assert out["restart"]["text"].endswith("Reload restarts it (['board', 'vocal'] becomes ['vocal', 'board']).")
    assert out["other"]["offer"] is None and "next started or switched to" in out["other"]["text"]
    assert out["refused"]["title"] == "Not moved: board up"


# --------------------------------------------------------------------------- #
# The rack, against the agent
# --------------------------------------------------------------------------- #


