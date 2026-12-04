"""Nothing moves (the UI review of 1 Dec 2026, REAL-RIG.md sections 2 and 3):
the helper that holds a page to it (`layout_hold.py`), and what it finds on
today's rack.

Two parts. First the helper itself, on small pages written here, where every
number is known: a page where nothing moves passes, and one where a control
moves, grows, or comes and goes is reported as that, by how much; and one
page for each way the review of PR #295 found a change passing unseen (a
control covered, faded or clipped away; the second of two elements sliding
into the first's place; a change after a delay; a page that never settles;
the window scrolling, and a scroll clamped by a shorter page; an edge that
moved by less than the tolerance in place and in size; a state named as the
report names its own lines). Each of those failed on the helper as it was.
Then the
rack as it is today, in Chromium at 1280x800 against a real agent over the
harder stand-in rig (`ui_fake.harder_rig`: nine plugins on the board, one of
them #280's long name, and a tuner), walked through the states the plan
names (locked and unlocked, muted, a problem, a question, a plugin off, a
rig switching, the engine down).

**These tests describe today's page, and today's page fails the rule.** Each
test on the rack asserts that the helper finds the movement REAL-RIG.md
measured on the real rig, in the form it takes on the stand-in: which
control, in which state, and which way (the question, which the review did
not measure, by what the stand-in shows). The stand-in's pixels are not the rig's (its fonts,
its tiles, its messages are its own), so no test here holds a number; the
numbers each walk found are in its docstring. When the new screen (`#desk`)
arrives in the pull requests after this one, the helper is pointed at it
with its own controls, and there it must find nothing: `assert_holds`, not
`walk`.

The rack's walks take the helper's strict defaults but one, by name: the
rack is taller than the window and a click scrolls it, so the window is put
back where it was at rest before each measurement (`RACK_WALK`,
`restore_scroll`), and its scroll is not compared. And the visualiser is
turned off in the browser's settings (`rack_at_rest` says why). Every
selector on the rack matches one element.

Not here: the stage screen, a phone's width, and the real rig. What a state
is on the stand-in is said with each state below.
"""

from __future__ import annotations

import asyncio
import re
from contextlib import contextmanager
from pathlib import Path

import pytest

from layout_hold import TOLERANCE, Box, assert_holds, walk
from test_ui import Page, browser, expect  # noqa: F401
from ui_fake import LONG_NAME, Served, harder_rig

from sushi_rig.live import LiveError
from sushi_rig.supervisor import exit_record


# --------------------------------------------------------------------------- #
# The helper, on pages written here
# --------------------------------------------------------------------------- #

# A header row whose buttons sit against its right edge, as the rack's do
# (Mute all, then the lock), and two buttons under it, in a page taller than
# the window, of a height that does not change when something in it moves. A
# third button is hidden at the start.
HAND = """<!doctype html><html><head><style>
  body { margin: 0; font: 14px sans-serif; }
  main { height: 3200px; }
  .row { display: flex; justify-content: flex-end; gap: 10px; padding: 10px; }
  button { width: 100px; height: 44px; margin: 0; padding: 0; border: 0; }
  .under button { display: block; margin: 8px 10px; }
  #lift { height: 40px; }
</style></head><body><main>
  <div id="lift" hidden></div>
  <div class="row"><button id="mute">Mute all</button><button id="lock">Locked</button></div>
  <div class="under"><button id="stop">Stop</button><button id="save">Save</button>
    <button id="late" style="visibility: hidden">Late</button></div>
</main></body></html>"""

HAND_CONTROLS = {"Mute all": "#mute", "Lock": "#lock", "Stop": "#stop", "Save": "#save"}


@pytest.fixture
def hand(browser):
    page = browser.new_page(viewport={"width": 1280, "height": 800})
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.set_content(HAND)
    yield page
    page.close()
    assert errors == []


def run(script):
    """A state: `script` run in the page."""
    return lambda page: page.evaluate(f"() => {{ {script} }}")


def test_a_page_where_nothing_moves_holds(hand):
    """A label changes, a colour changes: nothing moved, nothing came or
    went, and `assert_holds` passes with each state measured."""
    states = {
        "a label changes": run("document.querySelector('#stop').textContent = 'Stop?'"),
        "a colour changes": run("document.querySelector('#mute').style.background = 'red'"),
    }
    hold = assert_holds(hand, HAND_CONTROLS, states)
    assert hold.ok and hold.changes == [] and hold.never_seen == []
    assert hold.report() == "nothing moved"
    assert set(hold.seen) == set(states)
    assert hold.boxes["a colour changes"] == hold.baseline_boxes
    assert hold.baseline_boxes["Lock"] == Box(1170, 10, 100, 44)


def test_a_control_pushed_down_is_reported_moved_by_how_much(hand):
    """Something 40 px tall appears above everything: every control moved
    down 40, none changed size."""
    hold = walk(hand, HAND_CONTROLS, {"a band above": run("document.querySelector('#lift').hidden = false")})
    assert not hold.ok
    assert [c.control for c in hold.changes] == list(HAND_CONTROLS)
    for change in hold.changes:
        assert change.state == "a band above"
        assert change.moved and not change.resized and not change.appeared and not change.disappeared
        assert (change.dx, change.dy, change.dw, change.dh) == (0, 40, 0, 0)
    assert str(hold.of("Stop", "a band above")) == "Stop, a band above: moved dx=+0 dy=+40 ((10, 72) 100x44 to (10, 112) 100x44)"


def test_a_control_that_grows_is_reported_resized_and_its_neighbour_moved(hand):
    """The lock grows by 56 px, as it did on the rig when unlocked: it is
    reported resized (and moved, its left edge with it), and Mute all beside
    it moved 56 px left at the same size. Stop and Save, under, held."""
    hold = walk(hand, HAND_CONTROLS, {"unlocked": run("document.querySelector('#lock').style.width = '156px'")})
    lock, mute = hold.of("Lock", "unlocked"), hold.of("Mute all", "unlocked")
    assert lock.resized and (lock.dw, lock.dh) == (56, 0)
    assert lock.moved and (lock.dx, lock.dy) == (-56, 0)
    assert mute.moved and not mute.resized and (mute.dx, mute.dy) == (-56, 0)
    assert hold.of("Stop", "unlocked") is None and hold.of("Save", "unlocked") is None
    assert "Lock, unlocked: moved dx=-56 dy=+0, resized dw=+56 dh=+0" in hold.report()


def test_a_control_that_disappears_or_appears_is_a_change(hand):
    """Rule 1: nothing is added or taken away. Save hidden, Stop taken out of
    the page, Late shown: each is reported, and only those."""
    controls = {**HAND_CONTROLS, "Late": "#late"}
    hold = walk(hand, controls, {
        "Save hidden": (run("document.querySelector('#save').style.display = 'none'"),
                        run("document.querySelector('#save').style.display = ''")),
        "Late shown": (run("document.querySelector('#late').style.visibility = 'visible'"),
                       run("document.querySelector('#late').style.visibility = 'hidden'")),
        "Stop removed": run("document.querySelector('#stop').remove()"),
    })
    save = hold.of("Save", "Save hidden")
    assert save.disappeared and save.after.gone == "hidden" and save.before.box == Box(10, 124, 100, 44)
    assert (save.dx, save.dy, save.dw, save.dh) == (0, 0, 0, 0)
    late = hold.of("Late", "Late shown")
    assert late.appeared and late.before.gone == "hidden" and late.after.box == Box(10, 176, 100, 44)
    stop = hold.of("Stop", "Stop removed")
    assert stop.disappeared and stop.after.gone == "none" and stop.recounted
    # Stop gone, Save moved up into its place. Late, hidden again by then,
    # is not there in the baseline nor in that state: no change.
    assert hold.of("Save", "Stop removed").dy == -52
    assert [(c.control, c.state) for c in hold.changes] == [
        ("Save", "Save hidden"), ("Late", "Late shown"), ("Stop", "Stop removed"), ("Save", "Stop removed")]
    report = hold.report().splitlines()
    assert "Save, Save hidden: disappeared from (10, 124) 100x44 (not drawn (display, visibility or opacity))" in report
    assert "Late, Late shown: appeared at (10, 176) 100x44 (was not drawn (display, visibility or opacity))" in report
    assert ("Stop, Stop removed: disappeared from (10, 72) 100x44 (no element matches); "
            "its selector matches 0 elements, not 1") in report


def test_assert_holds_fails_with_every_change_one_a_line(hand):
    with pytest.raises(AssertionError) as failed:
        assert_holds(hand, HAND_CONTROLS, {
            "a band above": (run("document.querySelector('#lift').hidden = false"),
                             run("document.querySelector('#lift').hidden = true")),
            "unlocked": run("document.querySelector('#lock').style.width = '156px'"),
        })
    said = str(failed.value)
    assert said.startswith("Controls did not hold their place:\n")
    lines = said.splitlines()[1:]
    assert lines[0].startswith("Mute all, a band above: moved dx=+0 dy=+40")
    assert len([line for line in lines if ", a band above:" in line]) == 4
    assert "Lock, unlocked: moved dx=-56 dy=+0, resized dw=+56 dh=+0 ((1170, 10) 100x44 to (1114, 10) 156x44)" in lines
    assert "Mute all, unlocked: moved dx=-56 dy=+0 ((1060, 10) 100x44 to (1004, 10) 100x44)" in lines
    # The band went away again: nothing was reported after it.
    assert not any("after a band above" in line for line in lines)


def test_a_selector_that_matches_nothing_is_said_not_passed(hand):
    """A control found nowhere held nothing: its selector is wrong, and a
    list of them would pass any page."""
    hold = walk(hand, {**HAND_CONTROLS, "Typo": "#mutee"}, {"a label changes": run("document.querySelector('#stop').textContent = 'Stop?'")})
    assert hold.changes == [] and hold.never_seen == ["Typo"] and not hold.ok
    with pytest.raises(AssertionError, match=r"Typo: not found in the baseline nor in any state \(is its selector right\?\)"):
        assert_holds(hand, {"Typo": "#mutee"}, {})


def test_within_half_a_pixel_is_held_and_more_is_not(hand):
    """Within the tolerance (`TOLERANCE`, half a pixel) a control is held;
    past it it moved."""
    assert TOLERANCE == 0.5
    hold = walk(hand, HAND_CONTROLS, {
        "a quarter of a pixel": (run("document.querySelector('#stop').style.marginTop = '8.25px'"),
                                 run("document.querySelector('#stop').style.marginTop = ''")),
        "two pixels": run("document.querySelector('#stop').style.marginTop = '10px'"),
    })
    assert hold.in_state("a quarter of a pixel") == []
    assert {c.control: c.dy for c in hold.in_state("two pixels")} == {"Stop": 2, "Save": 2}


def test_a_state_that_does_not_leave_cleanly_is_reported_after_it(hand):
    """A state's `leave` that does not put the page back is reported as
    "after <state>", so the next state is not blamed for it."""
    hold = walk(hand, HAND_CONTROLS, {
        "a band above": (run("document.querySelector('#lift').hidden = false"),
                         run("document.querySelector('#lift').style.height = '10px'")),
        "a label changes": run("document.querySelector('#stop').textContent = 'Stop?'"),
    })
    assert {c.dy for c in hold.in_state("a band above")} == {40}
    assert {c.dy for c in hold.in_state("after a band above")} == {10}
    # Each state is measured against the baseline, so the next one carries
    # what was left behind; the "after" line is what says where it came from.
    assert {c.dy for c in hold.in_state("a label changes")} == {10}


# -- the review of PR #295: each way a change passed unseen, on a page of its
# own. Each test failed on the helper before the fix (the first commit of
# this file) and passes on it now.

UNDER_COVER = """<!doctype html><body style="margin: 0">
  <div id="clip" style="height: 100px; overflow: hidden"><div style="height: 40px"></div>
    <button id="clipped" style="width: 100px; height: 44px">B</button></div>
  <div style="height: 50px"><button id="faded" style="width: 100px; height: 44px">O</button></div>
  <div style="height: 50px"><button id="covered" style="width: 100px; height: 44px"><span>C</span></button></div>
  </body>"""


UNDER_COVER_CONTROLS = {"clipped": "#clipped", "faded": "#faded", "covered": "#covered"}
OVERLAY = run("const d = document.createElement('div'); d.style.cssText = "
              "'position: fixed; inset: 0; background: #000; z-index: 9'; document.body.append(d)")


def test_a_control_clipped_away_by_a_parent_is_gone_and_one_clipped_in_part_is_not(hand):
    """A parent that clips its overflow, shrinking until none of the control
    shows: it is gone. Clipped only in part, it is still there, and held."""
    hand.set_content(UNDER_COVER)
    hold = walk(hand, UNDER_COVER_CONTROLS, {
        "partly clipped": (run("document.querySelector('#clip').style.height = '60px'"),
                           run("document.querySelector('#clip').style.height = '100px'")),
        "clipped away": run("document.querySelector('#clip').style.height = '20px'"),
    })
    assert [str(c) for c in hold.in_state("partly clipped")] == [
        "faded, partly clipped: moved dx=+0 dy=-40 ((0, 100) 100x44 to (0, 60) 100x44)",
        "covered, partly clipped: moved dx=+0 dy=-40 ((0, 150) 100x44 to (0, 110) 100x44)"]
    assert str(hold.of("clipped", "clipped away")) == \
        "clipped, clipped away: disappeared from (0, 40) 100x44 (clipped away by a parent)"


def test_a_control_at_opacity_0_is_gone(hand):
    hand.set_content(UNDER_COVER)
    hold = walk(hand, UNDER_COVER_CONTROLS, {"opacity 0": run("document.querySelector('#faded').style.opacity = '0'")})
    assert [str(c) for c in hold.changes] == [
        "faded, opacity 0: disappeared from (0, 100) 100x44 (not drawn (display, visibility or opacity))"]


def test_a_control_covered_by_an_overlay_is_gone(hand):
    """An overlay over the whole window covers every control: the element
    drawn at each one's centre is the overlay. (The covered button's centre
    is its own <span>, inside it, and counts as it, at rest.)"""
    hand.set_content(UNDER_COVER)
    with pytest.raises(AssertionError) as failed:
        assert_holds(hand, UNDER_COVER_CONTROLS, {"an overlay": OVERLAY})
    assert str(failed.value).splitlines()[1:] == [
        f"{name}, an overlay: disappeared from {box} (covered by another element at its centre)"
        for name, box in (("clipped", "(0, 40) 100x44"), ("faded", "(0, 100) 100x44"), ("covered", "(0, 150) 100x44"))]


def test_a_control_a_pointer_passes_through_is_measured_when_named_and_its_move_inside_its_box_seen(hand):
    """A slider that takes no pointer, its box taking it instead (the desk's
    Master on a phone): at its centre the box is drawn, so it is "covered"
    everywhere and never seen. Named in `pass_through` it is measured but
    not hit-tested, and a move inside its unchanged box is a change."""
    html = """<!doctype html><body style="margin: 0">
      <div id="box" style="position: relative; width: 200px; height: 44px">
        <input id="slider" type="range" style="position: absolute; left: 0; width: 120px; margin: 0; pointer-events: none">
      </div><div style="height: 44px"></div></body>"""
    hand.set_content(html)
    controls = {"box": "#box", "slider": "#slider"}
    nudged = {"nudged": run("document.querySelector('#slider').style.left = '20px'")}
    hold = walk(hand, controls, nudged)
    assert hold.never_seen == ["slider"]
    with pytest.raises(ValueError, match=r"`pass_through` names controls that are not watched: \['knob'\]"):
        walk(hand, controls, nudged, pass_through=["knob"])
    hand.set_content(html)
    hold = walk(hand, controls, nudged, pass_through=["slider"])
    assert hold.never_seen == [] and hold.of("box", "nudged") is None
    assert str(hold.of("slider", "nudged")).startswith("slider, nudged: moved dx=+20 dy=+0")


def test_a_selector_that_matches_several_is_refused_unless_named_and_its_count_is_compared(hand):
    """The first of several elements stood in for the control: the first
    taken away, the second slid into its place and the control "held". A
    selector that matches more than one is refused; named in `several`, it
    is walked, and a change in how many it matches is a change."""
    hand.set_content("""<!doctype html><body style="margin: 0">
      <button class="item" id="first" style="display: block; width: 100px; height: 44px">A</button>
      <button class="item" style="display: block; width: 100px; height: 44px">B</button>
      <div style="height: 44px"></div></body>""")
    first_removed = {"first removed": run("document.querySelector('#first').remove()")}
    with pytest.raises(ValueError, match=r"each selector must match one control; these match more .*: first item \(2\)"):
        walk(hand, {"first item": ".item"}, first_removed)
    hold = walk(hand, {"first item": ".item"}, first_removed, several=["first item"])
    change = hold.of("first item", "first removed")
    assert change.recounted and not change.moved and not change.disappeared
    assert str(change) == "first item, first removed: its selector matches 1 element, not 2"


LATER = """<!doctype html><body style="margin: 0">
  <div><button id="eased" style="width: 100px; height: 44px; transition: margin-left 0.3s 0.2s">T</button></div>
  <div><button id="later" style="width: 100px; height: 44px">L</button></div></body>"""
LATER_CONTROLS = {"eased": "#eased", "later": "#later"}


def test_a_transition_still_in_its_delay_is_waited_for(hand):
    """A transition with a 0.2 s delay: measured where it ends, 200 px over."""
    hand.set_content(LATER)
    hold = walk(hand, LATER_CONTROLS, {"a delayed transition": run("document.querySelector('#eased').style.marginLeft = '200px'")})
    assert [(c.control, c.dx) for c in hold.changes] == [("eased", 200)]


@pytest.mark.parametrize("ms", [200, 900])
def test_a_move_made_after_the_state_is_entered_is_waited_for(hand, ms):
    """A move 200 ms after the state's function returns, and one 900 ms after
    (a poll later: the page redraws on its next poll, a second apart): the
    layout must hold still a little longer than a poll before it is taken."""
    hand.set_content(LATER)
    hold = walk(hand, LATER_CONTROLS, {
        "later": run(f"setTimeout(() => document.querySelector('#later').style.marginLeft = '50px', {ms})")})
    assert [(c.control, c.dx) for c in hold.changes] == [("later", 50)]


OSCILLATING = """<!doctype html><style>
  @keyframes sway { 0% { margin-left: 0; } 50% { margin-left: 300px; } 100% { margin-left: 0; } }
  .sway { animation: sway 1s steps(2) infinite; }
</style><body style="margin: 0"><button id="x" style="width: 100px; height: 44px">x</button></body>"""


def test_a_page_that_never_settles_fails_whether_at_rest_or_in_a_state(hand):
    """Past the timeout the walk does not take whatever it saw last: the
    baseline, or the state, is reported as not settled."""
    hand.set_content(OSCILLATING)
    hand.evaluate("() => document.querySelector('#x').classList.add('sway')")
    hold = walk(hand, {"x": "#x"}, {}, timeout=3)
    assert [str(c) for c in hold.changes] == [
        "not settled, at rest: the page was still changing when the walk gave up waiting"]
    with pytest.raises(AssertionError, match="not settled, at rest"):
        assert_holds(hand, {"x": "#x"}, {}, timeout=3)
    hand.set_content(OSCILLATING)
    hold = walk(hand, {"x": "#x"}, {"swaying": run("document.querySelector('#x').classList.add('sway')")}, timeout=3)
    assert hold.of("not settled", "swaying") is not None
    assert hold.of("not settled", "at rest") is None


TALL = """<!doctype html><body style="margin: 0">
  <div style="position: sticky; top: 0; height: 60px; background: #fff"><button id="undo" style="width: 68px; height: 44px">Undo</button></div>
  <div id="filler" style="height: 3000px"></div><button id="far" style="width: 44px; height: 44px">On</button>
  <div style="height: 1200px"></div></body>"""
TALL_CONTROLS = {"Undo": "#undo", "far switch": "#far"}


def test_a_state_that_scrolls_the_window_is_reported(hand):
    """The page scrolling itself (`scrollIntoView`) jumps the screen under
    the player: by default it is reported, and nothing is put back."""
    hand.set_content(TALL)
    hold = walk(hand, TALL_CONTROLS, {"jumped": run("document.querySelector('#far').scrollIntoView()")})
    window = hold.of("the window", "jumped")
    assert window is not None and str(window).startswith("the window, jumped: scrolled from (0, 0) to (0, ")
    hand.evaluate("() => window.scrollTo(0, 0)")
    with pytest.raises(AssertionError, match="the window, jumped: scrolled"):
        assert_holds(hand, TALL_CONTROLS, {"jumped": run("document.querySelector('#far').scrollIntoView()")})


SHORTER = {"page shorter": run("document.querySelector('#filler').style.height = '800px'")}


def test_a_scroll_clamped_by_a_shorter_page_is_not_blamed_on_a_control_stuck_to_the_window(hand):
    """Scrolled down at rest, a state that makes the page shorter clamps the
    scroll. The page's size and the window's scroll are reported; the sticky
    Undo, still at the top of the screen, held (it was reported moved 1196 px
    before); the far switch, which did move up the page, moved."""
    hand.set_content(TALL)
    hand.evaluate("() => window.scrollTo(0, 2500)")
    hold = walk(hand, TALL_CONTROLS, SHORTER)
    assert hold.of("Undo", "page shorter") is None, hold.report()
    assert hold.of("far switch", "page shorter").dy == -2200
    assert str(hold.of("the page", "page shorter")) == \
        "the page, page shorter: its scroll size changed from 1280x4304 to 1280x2104"
    assert str(hold.of("the window", "page shorter")) == "the window, page shorter: scrolled from (0, 2500) to (0, 1304)"


def test_a_clamped_scroll_with_restore_scroll_is_not_blamed_on_a_stuck_control_either(hand):
    """The same with the window put back (`restore_scroll`): it cannot go
    back past the end of the shorter page. The page's size is still
    reported; the window's scroll is not compared."""
    hand.set_content(TALL)
    hand.evaluate("() => window.scrollTo(0, 2500)")
    hold = walk(hand, TALL_CONTROLS, SHORTER, restore_scroll=True)
    assert [c.control for c in hold.changes] == ["the page", "far switch"], hold.report()


def test_restore_scroll_puts_the_window_back_for_a_page_a_click_scrolls(hand):
    """Opted out by name (`restore_scroll=True`), for a page taller than the
    window where a click scrolls to what it clicks: the window is put back
    where it was at rest before each measurement and its scroll is not
    compared, so the sticky Undo held, and a control that did move is still
    found to."""
    hand.set_content(TALL)
    hold = walk(hand, TALL_CONTROLS, {
        "clicked far down": run("window.scrollTo(0, 2700)"),
        "clicked far down, and it moved": run("window.scrollTo(0, 2700); document.querySelector('#far').style.marginLeft = '30px'"),
    }, restore_scroll=True)
    assert hold.in_state("clicked far down") == []
    assert [(c.control, c.dx, c.dy) for c in hold.in_state("clicked far down, and it moved")] == [("far switch", 30, 0)]


def test_an_edge_that_moves_is_a_change_though_neither_place_nor_size_did_by_enough(hand):
    """Left edge 0.375 px over, width 0.375 px more: neither past half a
    pixel, but the right edge moved 0.75 px."""
    hold = walk(hand, HAND_CONTROLS, {"nudged": run(
        "const s = document.querySelector('#stop').style; s.marginLeft = '10.375px'; s.width = '100.375px'")})
    stop = hold.of("Stop", "nudged")
    assert stop is not None and not stop.moved and not stop.resized
    assert str(stop) == "Stop, nudged: an edge moved: right +0.75 ((10, 72) 100x44 to (10, 72) 100x44)"


@pytest.mark.parametrize("name", ["after a band above", "at rest"])
def test_a_state_may_not_take_a_name_the_report_uses(hand, name):
    with pytest.raises(ValueError, match="a state may not be called"):
        walk(hand, HAND_CONTROLS, {name: run("")})


# --------------------------------------------------------------------------- #
# Today's rack, on the harder rig, at 1280x800
# --------------------------------------------------------------------------- #

# The controls watched on the rack, by name. The header's controls; then what
# is under the header: the Undo of the activity zone, the board's tab and
# volume, four plugins' switches down the board (two above the one switched
# off, that one, and one below it), the first plugin's name, the row switched
# off itself (rule 4: a row keeps its height), the rig box's Stop and Save,
# and the first rig in the list. Each selector matches one element (the
# helper refuses one that matches more).
RACK = {
    "Master volume": ".zone-controls input[type=range]",
    "Mute all": "button.mute-all",
    "Lock": "button.lock",
    "Stage": ".zone-controls a.go[href='#stage']",
    "Help": ".zone-controls a.go.help",
    "Undo": "button.undo",
    "board tab": ".tabs [role=tab][data-tab=board]",
    "board volume": ".strip[data-channel=board] input[type=range]",
    "overdrive switch": "article.unit[data-unit=overdrive] .bypass",
    "overdrive name": "article.unit[data-unit=overdrive] button.name",
    "long name switch": f"article.unit[data-unit={LONG_NAME}] .bypass",
    "delay switch": "article.unit[data-unit=delay] .bypass",
    "delay row": "article.unit[data-unit=delay]",
    "echo switch": "article.unit[data-unit=echo] .bypass",
    "Stop": ".rig-box-acts button[aria-label^='Stop']",
    "Save": "button.save-main",
    "first rig": ".rig-list-slot .rig-row[data-rig=accustomed] button.rig",
}
# The rack is taller than the window (2143 px at rest, here), and a click
# scrolls the page to what it clicks: the plugin switched off is below the
# fold. So these walks opt out of comparing the window's scroll, by name:
# the window is put back where it was at rest before each measurement. The
# page's scroll size is still compared.
RACK_WALK = {"restore_scroll": True}
HEADER = ("Master volume", "Mute all", "Lock", "Stage", "Help")
SWITCHES = ("overdrive switch", "long name switch", "delay switch", "echo switch")
# Under the header, and above the board's plugins or beside them.
UNDER = ("Undo", "board tab", "board volume", "Stop", "Save", "first rig")


@contextmanager
def rack_at_rest(browser):
    """The rack on the harder rig, locked, as it opens at 1280x800, drawn
    whole: nine rows, the rigs listed, the tuner reading and the load tiles
    in. The page's JavaScript errors fail the test (`Page.close`).

    With the visualiser (the screensaver, #176) turned off in this browser's
    settings, by name: it is not a state under test, and left on, ten seconds
    without a touch makes it try to start, and in this headless browser it
    then says at the foot of the page that it would draw WebGL in software,
    a line that makes the page 18 px taller in whichever state those ten
    seconds end (seen in the whole walk). Off, it says "Off." at the foot
    from the start."""
    with Served(harder_rig()) as s:
        page = Page(browser, s.url + "/#rack", width=1280, height=800)
        try:
            p = page.page
            p.evaluate("() => localStorage.setItem('sushi-rig.visualiser', JSON.stringify({ on: false }))")
            p.reload()
            expect(p.locator("footer.visualiser-settings")).to_contain_text("Off.")
            expect(p.locator("article.unit .bypass")).to_have_count(9)
            expect(p.locator(".rig-list-slot button").first).to_be_visible()
            expect(p.locator(".tuner-slot .tuner-name")).to_have_text("A")
            expect(p.locator(".tile-row .tile").first).to_be_visible()
            expect(p.locator("button.lock")).to_have_text("Locked")
            yield s, p
        finally:
            page.close()


def found(hold, state, names):
    """The changes to `names` in `state`, each one there."""
    changes = {name: hold.of(name, state) for name in names}
    missing = [name for name, change in changes.items() if change is None]
    assert not missing, f"{missing} held in {state!r}; what changed:\n{hold.report()}"
    return changes


def came_back(hold, state):
    """The state left the page as it found it (else the test's own leave is
    wrong, and what follows it means nothing)."""
    assert hold.in_state(f"after {state}") == [], hold.report()
    assert hold.never_seen == [], hold.report()


# -- the states, as the stand-in makes them ---------------------------------- #

def unlock(p):
    lock = p.locator("button.lock")
    lock.click()
    lock.click()
    expect(lock).to_have_text("Lock off · editing")


def lock(p):
    p.locator("button.lock").click()
    expect(p.locator("button.lock")).to_have_text("Locked")


UNLOCKED = {"unlocked": (unlock, lock)}


def test_unlocking_grows_the_lock_and_moves_mute_all_and_the_master_left(browser):
    """REAL-RIG.md: unlocked, the lock button grew from 100 to 156 px, and
    Mute all and the master slider moved 56 px left.

    Found on the stand-in (2 Dec 2026): the lock 100 to 152 px wide (dw +52,
    its left edge dx -52), Mute all and the master volume dx -52, dy 0, the
    same size. Nothing under the header moved. And `assert_holds` fails on
    it, naming Mute all."""
    with rack_at_rest(browser) as (s, p):
        with pytest.raises(AssertionError, match=r"(?m)^Mute all, unlocked: moved dx=-\d+ dy=\+0 "):
            assert_holds(p, RACK, UNLOCKED, **RACK_WALK)
        hold = walk(p, RACK, UNLOCKED, **RACK_WALK)
        came_back(hold, "unlocked")
        changed = found(hold, "unlocked", ("Lock", "Mute all", "Master volume"))
        lock_, mute, master = changed["Lock"], changed["Mute all"], changed["Master volume"]
        assert lock_.resized and lock_.dw > TOLERANCE and abs(lock_.dh) <= TOLERANCE
        for moved in (mute, master):
            assert moved.moved and moved.dx < -TOLERANCE and abs(moved.dy) <= TOLERANCE and not moved.resized
            # Left by as much as the lock grew: its right edge stays put.
            assert abs(moved.dx + lock_.dw) <= TOLERANCE


def mute(p):
    p.locator("button.mute-all").click()
    expect(p.locator(".muted-band")).to_be_visible()


def unmute(p):
    p.locator(".muted-band button.unmute").click()
    expect(p.locator(".muted-band")).to_have_count(0)


def test_muting_drops_the_header_and_drops_everything_under_it_further(browser):
    """REAL-RIG.md: muted, the header's controls dropped 82 px, and the tabs,
    channels and rig list 458 px. And Mute all becomes Unmute, and changes
    size (rule 2: a label may change, the button's width may not).

    Found on the stand-in (2 Dec 2026), the same as on the rig: the header's
    controls dy +82 (the MUTED band over the header), Mute all also 5 px
    wider as "Unmute" (and so dx -5, as is the master volume); the Undo dy
    +84; the board's tab, its volume, every plugin switch, Stop, Save and the
    first rig dy +458 (the tuner, big under the band while muted)."""
    with rack_at_rest(browser) as (s, p):
        hold = walk(p, RACK, {"muted": (mute, unmute)}, **RACK_WALK)
        came_back(hold, "muted")
        changed = found(hold, "muted", HEADER + UNDER + SWITCHES)
        for name in HEADER:
            assert changed[name].dy > TOLERANCE, changed[name]
        header_drop = changed["Lock"].dy
        for name in UNDER + SWITCHES:
            assert changed[name].dy >= header_drop - TOLERANCE, changed[name]
        for name in ("board tab", "board volume", "first rig") + SWITCHES:
            assert changed[name].dy > header_drop + TOLERANCE, changed[name]
        assert changed["Mute all"].resized and abs(changed["Mute all"].dh) <= TOLERANCE


def two_problems(s):
    def enter(p):
        s.agent.supervisor.problems.extend([
            {"kind": "stuck", "at": "2026-12-02T21:09:00+00:00", "message": "a problem the test wrote"},
            {"kind": "stuck", "at": "2026-12-02T21:10:00+00:00", "message": "another the test wrote"},
        ])
        expect(p.locator("header .problem.agent")).to_have_count(2)

    def leave(p):
        s.agent.supervisor.problems.clear()
        expect(p.locator("header .problem.agent")).to_have_count(0)

    return {"a problem": (enter, leave)}


def test_a_problem_in_the_header_drops_everything(browser):
    """REAL-RIG.md: a problem appeared in the header, and everything dropped
    13 to 26 px. On the rig that was two boxes ("No amp" and "The amp (Carla)
    exited"); here, two of the supervisor's problems, as the agent reports
    them (`supervisor.problems`, which test_ui_dismiss.py writes the same
    way), each a box in the status zone.

    Found on the stand-in (2 Dec 2026), the same as on the rig: the header's
    controls dy +13 and everything under it dy +26, as the status zone wraps
    to a second line. One box alone moved nothing at this width: the status
    zone has room for it here."""
    with rack_at_rest(browser) as (s, p):
        hold = walk(p, RACK, two_problems(s), **RACK_WALK)
        came_back(hold, "a problem")
        changed = found(hold, "a problem", HEADER + UNDER + SWITCHES)
        for name in HEADER:
            assert changed[name].dy > TOLERANCE and not changed[name].resized, changed[name]
        for name in UNDER + SWITCHES:
            assert changed[name].dy > changed["Lock"].dy + TOLERANCE, changed[name]


def ask_to_stop(p):
    p.locator(".rig-box-acts").get_by_role("button", name="Stop electric_board").click()
    expect(p.locator(".activity .confirm")).to_be_visible()


def answer_no(p):
    p.locator(".activity .confirm").get_by_role("button", name="No").click()
    expect(p.locator(".activity .confirm")).to_have_count(0)


def test_a_question_in_the_activity_zone_drops_everything_under_it(browser):
    """A question: Stop's "are you sure?", Yes and No in the activity zone
    under the header (DESIGN-REVIEW.md 4.2). Not measured on the rig.

    Found on the stand-in (2 Dec 2026): the header held; everything under
    the activity zone, the board's tab, volume and switches, Stop, Save and
    the first rig, dy +10, as the question is taller than the zone's line."""
    with rack_at_rest(browser) as (s, p):
        hold = walk(p, RACK, {"a question": (ask_to_stop, answer_no)}, **RACK_WALK)
        came_back(hold, "a question")
        changed = found(hold, "a question", ("board tab", "board volume", "Stop", "Save", "first rig") + SWITCHES)
        for change in changed.values():
            assert change.dy > TOLERANCE and abs(change.dx) <= TOLERANCE and not change.resized, change
        assert all(hold.of(name, "a question") is None for name in HEADER)


def switch(name, on):
    row = f"article.unit[data-unit={name}]"

    def press(p):
        p.locator(f"{row} .bypass").click()
        if on:
            expect(p.locator(row)).not_to_have_class(re.compile(r"\bminimised\b"))
        else:
            expect(p.locator(row)).to_have_class(re.compile(r"\bminimised\b"))

    return press


def test_switching_a_plugin_off_shrinks_its_row_and_moves_its_light_and_those_below(browser):
    """REAL-RIG.md: one plugin switched off, its row shrank from 183 to 46 px,
    its light moved 68 px, and everything below it moved 137 px.

    Here the delay, the fourth row on the board, whose row is 183 px tall on
    the stand-in too. Found (2 Dec 2026), the same as on the rig: the delay's
    row 183 to 46 px (dh -137); its switch, the light, dy -68 (and a
    fraction); the echo's switch, below, dy -137. The switches above it
    held."""
    with rack_at_rest(browser) as (s, p):
        hold = walk(p, RACK, {"a plugin off": (switch("delay", on=False), switch("delay", on=True))}, **RACK_WALK)
        came_back(hold, "a plugin off")
        changed = found(hold, "a plugin off", ("delay row", "delay switch", "echo switch"))
        row, light, below = changed["delay row"], changed["delay switch"], changed["echo switch"]
        assert row.resized and row.dh < -TOLERANCE and abs(row.dw) <= TOLERANCE and not row.moved
        assert light.moved and light.dy < -TOLERANCE and not light.resized
        assert below.moved and below.dy < light.dy - TOLERANCE
        # Everything below moved up by what the row lost.
        assert abs(below.dy - row.dh) <= TOLERANCE
        for name in ("overdrive switch", "long name switch"):
            assert hold.of(name, "a plugin off") is None


def on_loop(s, coroutine):
    return asyncio.run_coroutine_threadsafe(coroutine, s._loop).result(10)


def switching(s):
    """The agent mid-switch, held there: its lifecycle lock taken and `busy`
    "switch", as its switch route sets them (test_ui_mute_all.py holds a
    restart so). /health says busy, and /live is refused 409 meanwhile."""
    def enter(p):
        on_loop(s, s.agent._lock.acquire())
        s.agent.busy = "switch"
        expect(p.locator(".status-slot .status")).to_have_class(re.compile(r"\btone-busy\b"))

    def leave(p):
        async def release():
            s.agent.busy = None
            s.agent._lock.release()

        on_loop(s, release())
        expect(p.locator(".status-slot .status")).not_to_have_class(re.compile(r"\btone-busy\b"))
        expect(p.locator("article.unit .bypass")).to_have_count(9)

    return {"a rig switching": (enter, leave)}


def test_a_rig_switching_takes_the_plugins_away(browser):
    """REAL-RIG.md: while switching, the rig's name read "rig" and the status
    "switch is running", for about a second.

    Found on the stand-in (2 Dec 2026): the header held, and so did the rest
    of the page, but every plugin's row is taken off the page while the agent
    is busy (rule 1): each switch and name disappeared."""
    with rack_at_rest(browser) as (s, p):
        hold = walk(p, RACK, switching(s), **RACK_WALK)
        came_back(hold, "a rig switching")
        changed = found(hold, "a rig switching", SWITCHES + ("overdrive name", "delay row"))
        assert all(change.disappeared for change in changed.values())


# The words the rig's page showed when its engine was killed (REAL-RIG.md),
# as the reason the stand-in's Sushi gives.
GONE = ("Sushi is not reachable: SushiUnavailableError: ('failed to connect to all addresses; "
        "last error: UNKNOWN: ipv4:127.0.0.1:51051: Failed to connect to remote host: Connection refused')")


def engine_down(s):
    """The engine killed: the supervisor's record of Sushi's exit (as
    `exit_record` writes one, test_ui_dismiss.py's way for the recorder), and
    Sushi no longer answering (every connection refused, test_ui_dismiss.py's
    way), so GET /live fails."""
    def refuse(*_):
        raise LiveError(GONE)

    def enter(p):
        up = s.state["describe"]()
        s.agent.supervisor.crashed[:] = [exit_record(
            "sushi", 4243, -9, at="2026-12-02T21:08:22+00:00", phase="running", config_name=up["config_name"],
            log=Path("/run/user/1000/sushi-rig/logs/sushi.log"), pgid=up["pgid"], started_at=up["started_at"])]
        s.rig.connect = refuse
        expect(p.locator("section.broken .broken-word")).to_contain_text("Sushi unreachable")
        expect(p.locator("header .problem.agent")).to_have_count(2)

    def leave(p):
        s.agent.supervisor.crashed.clear()
        del s.rig.connect
        expect(p.locator("section.broken")).to_be_hidden()
        expect(p.locator("article.unit .bypass")).to_have_count(9)

    return {"the engine down": (enter, leave)}


def test_the_engine_down_drops_the_header_and_takes_the_plugins_and_volume_away(browser):
    """REAL-RIG.md: the engine died, and the header's controls dropped 51 px,
    the rest 102 px; the header grew to 165 px.

    Found on the stand-in (2 Dec 2026): two boxes in the status zone (Sushi
    exited, and GET /live's failure) wrap the header: its controls dy +13,
    the Undo, the board's tab, Stop, Save and the first rig dy +26. And the
    board's volume and every plugin's row are taken off the page (rule 1):
    disappeared. The Broken band comes up over the foot of the window; at
    this size no watched control that is still on the page has its centre
    under it, so none is reported covered."""
    with rack_at_rest(browser) as (s, p):
        hold = walk(p, RACK, engine_down(s), **RACK_WALK)
        came_back(hold, "the engine down")
        changed = found(hold, "the engine down", HEADER + UNDER + SWITCHES)
        for name in HEADER:
            assert changed[name].dy > TOLERANCE, changed[name]
        for name in ("Undo", "board tab", "Stop", "Save", "first rig"):
            assert changed[name].dy > changed["Lock"].dy + TOLERANCE, changed[name]
        for name in ("board volume",) + SWITCHES:
            assert changed[name].disappeared, changed[name]


def test_the_whole_walk_on_todays_rack_reports_every_state(browser):
    """The seven states in one walk, one after another on one page, as the
    helper will walk `#desk`: on today's rack something changes in every one
    of them, and the page comes back after each."""
    with rack_at_rest(browser) as (s, p):
        states = {**UNLOCKED, "muted": (mute, unmute), **two_problems(s), "a question": (ask_to_stop, answer_no),
                  "a plugin off": (switch("delay", on=False), switch("delay", on=True)), **switching(s),
                  **engine_down(s)}
        hold = walk(p, RACK, states, **RACK_WALK)
        assert hold.never_seen == []
        for state in states:
            assert hold.in_state(state), f"nothing changed in {state!r}"
            assert hold.in_state(f"after {state}") == [], hold.report()
