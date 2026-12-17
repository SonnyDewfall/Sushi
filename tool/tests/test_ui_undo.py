"""The one Undo (#209), in Chromium against the real agent over the fake.

`Served(save=True, pedals=True)`: `UiRig` for Sushi, `UiSave`'s checkout for
the rig files, the bin and the saves, its machine file with the FBV. Each
test makes a change through the page and takes it back with the one Undo
button, then reads what was put back where it lives (Sushi's value, the
rig file's bytes, config/rigs/), not the page's words alone.

Also the confirms (#209): no confirm stands over what Undo takes back
(Delete, Remove, a revert, a pedal's assignment), and those still asked
(Stop, a restart, the amp's model) are one or two words with Yes and No.

NOT shown: any of it against a live Sushi.
"""

from __future__ import annotations

import re
import time

import pytest

pytest.importorskip("aiohttp")

from test_ui import Page, blank, browser, expect, rigjs  # noqa: E402,F401
from test_ui_tabs import unit  # noqa: E402
import ui_wait  # noqa: E402
from ui_fake import RIG_FILE, Served  # noqa: E402

from sushi_rig import agent_client  # noqa: E402


@pytest.fixture
def served():
    with Served(save=True, pedals=True) as s:
        (s.save.root / "config" / "rigs" / "clean.yaml").write_text(RIG_FILE)
        yield s


def until(check, timeout=8.0):
    """Each pause lets Playwright deliver what it holds (`ui_wait.moment`)."""
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if check():
            return
        ui_wait.moment(0.05)
    assert check()


def open_page(browser, served, screen="#rack", locked=False, width=1280, height=900):
    page = Page(browser, served.url + "/" + screen, width=width, height=height)
    p = page.page
    p.evaluate(f"localStorage.setItem('sushi-rig.locked', '{'on' if locked else 'off'}')")
    p.reload()
    p.wait_for_selector(".card" if screen == "#stage" else ".unit")
    return page


def bar(p):
    """The activity zone (#245): what Undo said, and what it and the rest ask."""
    return p.locator(".activity")


def undo_button(p):
    return p.locator("button.undo")


def press_undo(p, label):
    button = undo_button(p)
    expect(button).to_have_attribute("title", f"Undo {label}")
    button.click()
    expect(bar(p).locator(".undo-said strong")).to_have_text(f"Undone: {label}")


def rig_file(served, name="electric_board"):
    return served.save.root / "config" / "rigs" / f"{name}.yaml"


def held_reads(p):
    """GET /undo held while `holding` is not empty (in `held`); the POSTs
    to /undo sent, in `sent`."""
    held, holding, sent = [], [True], []
    p.route("**/undo", lambda route: held.append(route) if holding and route.request.method == "GET"
            else route.fallback())
    p.on("request", lambda r: sent.append(r.post_data_json)
         if r.method == "POST" and r.url.endswith("/undo") else None)
    return held, holding, sent


def let_go(p, held, holding):
    holding.clear()
    for route in held:
        route.fallback()


def pumped(p, check, timeout=8.0):
    """`until`, letting Playwright run the route handlers between checks."""
    end = time.monotonic() + timeout
    while not check():
        assert time.monotonic() < end, "not within the time"
        p.wait_for_timeout(50)


def test_a_refusal_is_cut_to_what_is_wrong_in_a_few_words(blank):
    cut = rigjs(blank, """
      return [
        R.shortSaid("a rig called hall already exists (config/rigs/hall.yaml)"),
        R.shortSaid("nothing was written: duplicate name 'overdrive' in track guitar; rename one"),
        R.shortSaid("Sushi would not set Feedback (test)"),
        R.shortSaid("the rig is using 86% of its 21.333 ms block, over the 80% a live add may start from"),
        R.shortSaid("nothing was written"),
        R.shortSaid(""),
        R.shortSaid(null),
        // The heading it is shown under, when the words begin with it, is passed over.
        R.shortSaid("Not switched to x: 1 plugin it loads is missing. Nothing was changed", 40, "Not switched to x"),
        R.shortSaid("error: x was not started: 1 plugin missing"),
        R.shortSaid("Not switched to x", 40, "Not switched to x"),
      ];""")
    assert cut == ["a rig called hall already exists", "duplicate name 'overdrive' in track…",
                   "Sushi would not set Feedback", "the rig is using 86% of its 21.333 ms…",
                   "nothing was written", "", "", "1 plugin it loads is missing", "x was not started",
                   "Not switched to x"]


# ------------------------------------------------------------- PR #235's review

def test_the_button_holds_a_switch_back_locked_and_says_which_step_and_why(blank):
    out = rigjs(blank, """
      const next = (extra) => ({ok: true, body: {next: {seq: 7, kind: 'file', label: 'x', can: true, ...extra}}});
      return {
        load: R.undoButton(next({act: 'load', label: 'load crunch'}), {locked: true}),
        revert: R.undoButton(next({act: 'revert', label: 'revert board'}), {locked: true}),
        save: R.undoButton(next({act: 'save', label: 'save board'}), {locked: true}),
        setlists: ['setlist_new', 'setlist_songs', 'setlist_rename', 'setlist_delete'].map((act) =>
          [R.undoButton(next({kind: 'setlist', act, label: act}), {locked: true}),
           R.undoButton(next({kind: 'setlist', act, label: act}), {locked: false})]),
        call: R.undoCall({seq: 7}), again: R.undoCall({seq: 7}, {discard: true, restart: true}), none: R.undoCall(null),
        cant: R.undoOutcome({ok: false, status: 409, code: 'cant_undo', reason: "can't undo bypass delay: moved",
                             body: {skipped: {label: 'bypass delay'}}}),
        sushi: R.undoOutcome({ok: false, status: 502, reason: 'Sushi did not answer in 2 s'}),
        late: R.undoOutcome({ok: false, status: 504, reason: 'timed out'}),
        gone: R.undoOutcome({ok: false, status: 0, reason: 'the agent did not answer (x)'}),
        held: R.undoOutcome({ok: false, status: 409, code: 'unsaved', reason: 'board is running with 1 change'}),
        panel: R.undoOutcome({ok: false, status: 409, code: 'panel', reason: 'board was started with the panel'}),
        restarts: R.undoOutcome({ok: false, status: 409, code: 'restarts', reason: 'switching board back restarts'}),
        changed: R.undoOutcome({ok: false, status: 409, code: 'changed', reason: 'the step shown is no longer'}),
        other: R.undoOutcome({ok: false, status: 400, reason: 'the body of an undo is {}'}),
      };""")
    assert out["load"] == {"disabled": True, "title": "Locked: load crunch", "cant": False}
    assert out["revert"] == {"disabled": True, "title": "Locked: revert board", "cant": False}
    assert out["save"]["disabled"] is False, "a save is not behind the lock, nor its Undo"
    # #224: a setlist's edits are behind the lock, and so is their Undo.
    for (locked, unlocked), act in zip(out["setlists"], ["setlist_new", "setlist_songs", "setlist_rename",
                                                          "setlist_delete"]):
        assert locked == {"disabled": True, "title": f"Locked: {act}", "cant": False}
        assert unlocked == {"disabled": False, "title": f"Undo {act}", "cant": False}
    assert out["call"] == {"path": "/undo", "json": {"restart": False, "seq": 7}}
    assert out["again"] == {"path": "/undo", "json": {"restart": True, "seq": 7, "discard": True}}
    assert out["none"] == {"path": "/undo", "json": {"restart": False}}
    assert out["cant"]["text"] == "Can't undo: bypass delay" and "moved" in out["cant"]["title"]
    assert out["sushi"]["text"] == "Sushi not answering" and out["sushi"]["title"] == "Sushi did not answer in 2 s"
    assert out["late"]["text"] == "Timed out" and out["gone"]["text"] == "Agent not answering"
    assert (out["held"]["ask"], out["held"]["text"]) == ("drop", "Drop changes?")
    assert (out["panel"]["ask"], out["panel"]["text"]) == ("drop", "Drop changes?"), \
        "a run started with the retired panel is switched back with discard, which restarts it without"
    assert (out["restarts"]["ask"], out["restarts"]["text"]) == ("restart", "Restart?")
    assert out["changed"]["text"] == "Changed: press again" and out["changed"]["ask"] is None
    assert out["other"]["text"] == "Not undone: the body of an undo is {}"


