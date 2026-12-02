"""Nothing moves: a page walked through its states, each named control
measured in each, and every one that moved, changed size, came or went
reported (the UI review of 1 Dec 2026, REAL-RIG.md section 3: "I should be
able to look into the same place and see, or click the same thing every
time").

`walk` takes a Playwright page, the controls to watch (a name for each, and a
CSS selector; the first element it matches is the control) and the states to
walk through (a name for each, and a function that puts the page in that state
and waits for it). It measures every control as the page is, the baseline,
then in each state in turn, and returns a `Hold`: each control's box
everywhere, and a `Change` for each control that differs from the baseline in
a state by more than `tolerance` pixels in place or size, or is there in one
and not the other (rule 1: nothing is added to the page or taken away).
`assert_holds` does the same and fails with every change listed, one a line.

A state may instead be a pair, `(enter, leave)`: `leave` puts the page back
after the state is measured, and the page is measured once more, so that a
state that does not leave cleanly is reported (as the state "after <name>")
and not blamed on the states that follow it.

Boxes are in page coordinates (the viewport's, plus the scroll), and every
measurement is made with the window scrolled back to where it was for the
baseline (a click scrolls the page to what it clicks): so a scroll is not a
move, and a control that sticks to the window (the rack's activity zone, with
its Undo) is measured where it is drawn over the page at that scroll, not
wherever the last click left the page. They are measured all at once in one
call into the page, after the layout has stopped changing (`settle`): two
measurements in a row the same, an animation frame and 100 ms apart.

A control that is not there in the baseline nor in any state is a mistake in
the list (a selector that matches nothing), not a control that held: it is
reported (`Hold.never_seen`), and `assert_holds` fails on it.

test_ui_layout_hold.py walks today's rack with it, where it finds what the
review measured on the rig; the new screen is to be held with
`assert_holds`, and there it must find nothing.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Callable, Mapping, Union

# How far a control may drift and still be held: about a pixel, for the
# rounding of a fractional layout.
TOLERANCE = 1.0

Enter = Callable[[object], object]
State = Union[Enter, "tuple[Enter, Enter]"]

# Every control's box, measured in the page in one go: `null` for a control
# that is not there or not shown (no element, `display: none` or
# `visibility: hidden` on it or an ancestor, or a box of no size).
_MEASURE = """([controls, at]) => {
  if (at) window.scrollTo(at[0], at[1]);
  const out = {};
  for (const [name, selector] of controls) {
    const el = document.querySelector(selector);
    if (!el) { out[name] = null; continue; }
    const r = el.getBoundingClientRect();
    const shown = el.checkVisibility ? el.checkVisibility({ checkVisibilityCSS: true })
      : getComputedStyle(el).visibility !== "hidden";
    out[name] = shown && (r.width > 0 || r.height > 0)
      ? { x: r.x + scrollX, y: r.y + scrollY, width: r.width, height: r.height } : null;
  }
  return out;
}"""

_FRAME = "() => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)))"


@dataclass(frozen=True)
class Box:
    x: float
    y: float
    width: float
    height: float

    def __str__(self):
        return f"({self.x:.0f}, {self.y:.0f}) {self.width:.0f}x{self.height:.0f}"


@dataclass(frozen=True)
class Change:
    """One control, in one state, not where the baseline had it: `before`
    is its box in the baseline, `after` in the state, either None where it
    was not there. dx, dy, dw and dh are after less before, 0 when either is
    missing."""

    control: str
    state: str
    before: Box | None
    after: Box | None
    tolerance: float = TOLERANCE

    @property
    def dx(self) -> float:
        return self.after.x - self.before.x if self.before and self.after else 0.0

    @property
    def dy(self) -> float:
        return self.after.y - self.before.y if self.before and self.after else 0.0

    @property
    def dw(self) -> float:
        return self.after.width - self.before.width if self.before and self.after else 0.0

    @property
    def dh(self) -> float:
        return self.after.height - self.before.height if self.before and self.after else 0.0

    @property
    def appeared(self) -> bool:
        return self.before is None and self.after is not None

    @property
    def disappeared(self) -> bool:
        return self.before is not None and self.after is None

    @property
    def moved(self) -> bool:
        return abs(self.dx) > self.tolerance or abs(self.dy) > self.tolerance

    @property
    def resized(self) -> bool:
        return abs(self.dw) > self.tolerance or abs(self.dh) > self.tolerance

    def __str__(self):
        where = f"{self.control}, {self.state}:"
        if self.appeared:
            return f"{where} appeared at {self.after}"
        if self.disappeared:
            return f"{where} disappeared from {self.before}"
        said = []
        if self.moved:
            said.append(f"moved dx={self.dx:+.0f} dy={self.dy:+.0f}")
        if self.resized:
            said.append(f"resized dw={self.dw:+.0f} dh={self.dh:+.0f}")
        return f"{where} {', '.join(said)} ({self.before} to {self.after})"


@dataclass
class Hold:
    """What a walk found: `baseline` and `boxes[state]` are each control's
    box (None where it was not there), `changes` every change, in the order
    walked, `never_seen` the controls found nowhere."""

    baseline: dict
    boxes: dict = field(default_factory=dict)
    changes: list = field(default_factory=list)
    never_seen: list = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.changes and not self.never_seen

    def of(self, control: str, state: str) -> Change | None:
        """The change to `control` in `state`, or None if it held there."""
        return next((c for c in self.changes if c.control == control and c.state == state), None)

    def in_state(self, state: str) -> list:
        return [c for c in self.changes if c.state == state]

    def report(self) -> str:
        lines = [str(c) for c in self.changes]
        lines += [f"{name}: not found in the baseline nor in any state (is its selector right?)"
                  for name in self.never_seen]
        return "\n".join(lines) if lines else "nothing moved"


def measure(page, controls: Mapping[str, str], scroll: "tuple[float, float] | None" = None) -> dict:
    """Every control's box now, in one call into the page: {name: Box or
    None}. With `scroll`, the window is scrolled there first."""
    raw = page.evaluate(_MEASURE, [list(controls.items()), list(scroll) if scroll else None])
    return {name: None if raw[name] is None else Box(**raw[name]) for name in controls}


def settle(page, controls: Mapping[str, str], timeout: float = 5.0,
           scroll: "tuple[float, float] | None" = None) -> dict:
    """`measure`, once the layout holds still: two measurements an animation
    frame and 100 ms apart that agree. Past `timeout` the last is taken; a
    page that never stops moving is then reported by what it moved."""
    deadline = time.monotonic() + timeout
    if scroll:
        page.evaluate("([x, y]) => window.scrollTo(x, y)", list(scroll))
    page.evaluate(_FRAME)
    last = measure(page, controls, scroll)
    while True:
        page.wait_for_timeout(100)
        page.evaluate(_FRAME)
        now = measure(page, controls, scroll)
        if now == last or time.monotonic() > deadline:
            return now
        last = now


def differences(baseline: dict, boxes: dict, state: str, tolerance: float = TOLERANCE) -> list:
    """Each control in `boxes` not where `baseline` has it, as a `Change`."""
    out = []
    for name, before in baseline.items():
        after = boxes.get(name)
        if before is None and after is None:
            continue
        change = Change(name, state, before, after, tolerance)
        if change.appeared or change.disappeared or change.moved or change.resized:
            out.append(change)
    return out


def walk(page, controls: Mapping[str, str], states: Mapping[str, State], *,
         tolerance: float = TOLERANCE, timeout: float = 5.0) -> Hold:
    """Measure `controls` on `page` as it is, then in each of `states` in
    order (see the module's docstring), and say what changed."""
    if not controls:
        raise ValueError("no controls to watch")
    scroll = tuple(page.evaluate("() => [scrollX, scrollY]"))
    baseline = settle(page, controls, timeout, scroll)
    hold = Hold(baseline=baseline)
    for name, state in states.items():
        enter, leave = state if isinstance(state, tuple) else (state, None)
        enter(page)
        hold.boxes[name] = settle(page, controls, timeout, scroll)
        hold.changes += differences(baseline, hold.boxes[name], name, tolerance)
        if leave is not None:
            leave(page)
            back = f"after {name}"
            hold.boxes[back] = settle(page, controls, timeout, scroll)
            hold.changes += differences(baseline, hold.boxes[back], back, tolerance)
    hold.never_seen = [c for c in controls
                       if baseline[c] is None and all(boxes[c] is None for boxes in hold.boxes.values())]
    return hold


def assert_holds(page, controls: Mapping[str, str], states: Mapping[str, State], **how) -> Hold:
    """`walk`, failing with every change, one a line, if anything changed."""
    hold = walk(page, controls, states, **how)
    assert hold.ok, "Controls did not hold their place:\n" + hold.report()
    return hold
