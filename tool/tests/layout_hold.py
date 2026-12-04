"""Nothing moves: a page walked through its states, each named control
measured in each, and every one that moved, changed size, came or went
reported (the UI review of 1 Dec 2026, REAL-RIG.md section 3: "I should be
able to look into the same place and see, or click the same thing every
time").

`walk` takes a Playwright page, the controls to watch (a name for each, and a
CSS selector that matches that one control) and the states to walk through (a
name for each, and a function that puts the page in that state and waits for
it). It measures every control as the page is, the baseline ("at rest"), then
in each state in turn, and returns a `Hold`: what was seen of each control
everywhere, and a change for everything that differs from the baseline.
`assert_holds` does the same and fails with every change listed, one a line.
It is the guard for the new screen, so where there is a choice the default
is the strict one; a caller that needs less says so by name.

What counts as a change, in a state against the baseline:

- **A control that moved or changed size**: any of its four edges more than
  `tolerance` (half a pixel) from where it was. The report gives dx, dy, dw
  and dh.
- **A control that came or went** (rule 1: nothing is added to the page or
  taken away). A control is not there when no element matches its selector,
  when it is not drawn (`display: none`, `visibility: hidden`, `opacity: 0`,
  on it or an ancestor), when it has no size, when an ancestor that clips
  its overflow leaves none of it showing, or when its centre is in the window
  and the element drawn there is neither it nor inside it (something covers
  it: a band, a dialog, an overlay). The report says which.
- **A selector that matches a different number of elements.** A selector
  must match one element: one that matches more at rest is refused (a
  `ValueError`), since the first of several stands in for the control and
  another can slide into its place unseen. A caller that means a group
  names it in `several`; its count is still compared.
- **The window scrolled, or the page's scroll size changed** ("the window"
  and "the page" in the report). A state that scrolls the screen moves
  everything under the player. `restore_scroll=True` opts out of the first
  for a page taller than the window, where a click scrolls the page to what
  it clicks: the window is put back where it was at rest before each
  measurement, and its position is not compared. The page's scroll size is
  compared either way. Where the window cannot be put back (the page got
  shorter, so the scroll is clamped), a control fixed or stuck to the window
  is compared where it is on the screen, not on the page, so the clamp is
  not blamed on it.
- **A state the page would not settle in.** Before each measurement every
  finite animation and transition must have ended (those still in their
  delay too), and then the layout must hold still for `still` seconds, a
  little longer than the page's poll (POLL_MS, a second), so that what a
  poll redraws is seen. Past `timeout`, the state, or the baseline, is
  reported as not settled.

A state may instead be a pair, `(enter, leave)`: `leave` puts the page back
after the state is measured, and the page is measured once more, so that a
state that does not leave cleanly is reported (as the state "after <name>")
and not blamed on the states that follow it. So a state's own name may not
start with "after ", nor be "at rest".

Boxes are in page coordinates (the viewport's, plus the scroll), measured all
at once in one call into the page.

A control a pointer passes through by design (`pointer-events: none`, its
box taking the pointer for it) would always be "covered" at its centre: a
caller names it in `pass_through`, and it is measured as any other but not
hit-tested.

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
from typing import Callable, Iterable, Mapping, Union

# How far an edge may drift and still be held: half a pixel, for the
# rounding of a fractional layout.
TOLERANCE = 0.5
# How long the layout must hold still before it is measured: a little more
# than the page's poll (app.js, POLL_MS = 1000).
STILL = 1.2
# How long a state may take to settle before it is reported as not settling.
TIMEOUT = 10.0
# The baseline's name in a report.
AT_REST = "at rest"
AFTER = "after "

Enter = Callable[[object], object]
State = Union[Enter, "tuple[Enter, Enter]"]

# Why a control is not there, in the report's words.
GONE = {
    "none": "no element matches",
    "hidden": "not drawn (display, visibility or opacity)",
    "empty": "of no size",
    "clipped": "clipped away by a parent",
    "covered": "covered by another element at its centre",
}

# Every control, measured in the page in one go: how many elements its
# selector matches, the first one's box in page coordinates, whether it or an
# ancestor is fixed or sticky (`anchored`), and why it is not there (null if
# it is). And the window's scroll and the page's scroll size.
_MEASURE = """([controls, at, through]) => {
  if (at) window.scrollTo(at[0], at[1]);
  const root = document.documentElement;
  const vw = root.clientWidth, vh = root.clientHeight;
  // The part of `r` left showing by the ancestors that clip it. A fixed
  // element is clipped by none but a transformed one; an absolute one only
  // by those from its containing block up.
  const visible = (el, r) => {
    const box = { l: r.left, t: r.top, r: r.right, b: r.bottom };
    let pos = getComputedStyle(el).position;
    for (let a = el.parentElement; a && a !== document.body && a !== root; a = a.parentElement) {
      const s = getComputedStyle(a);
      const contains = s.position !== "static" || s.transform !== "none";
      if (pos === "fixed" && s.transform === "none") continue;
      if (pos === "absolute" && !contains) continue;
      if (s.overflowX !== "visible" || s.overflowY !== "visible") {
        const ar = a.getBoundingClientRect();
        const left = ar.left + a.clientLeft, top = ar.top + a.clientTop;
        if (s.overflowX !== "visible") { box.l = Math.max(box.l, left); box.r = Math.min(box.r, left + a.clientWidth); }
        if (s.overflowY !== "visible") { box.t = Math.max(box.t, top); box.b = Math.min(box.b, top + a.clientHeight); }
      }
      pos = s.position;
    }
    return box;
  };
  const anchored = (el) => {
    for (let a = el; a && a !== root; a = a.parentElement) {
      const p = getComputedStyle(a).position;
      if (p === "fixed" || p === "sticky") return true;
    }
    return false;
  };
  const out = {};
  for (const [name, selector] of controls) {
    const all = document.querySelectorAll(selector);
    const seen = { count: all.length, box: null, anchored: false, gone: null };
    out[name] = seen;
    const el = all[0];
    if (!el) { seen.gone = "none"; continue; }
    const r = el.getBoundingClientRect();
    seen.anchored = anchored(el);
    seen.box = { x: r.x + scrollX, y: r.y + scrollY, width: r.width, height: r.height };
    if (!el.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true })) { seen.gone = "hidden"; continue; }
    if (r.width <= 0 && r.height <= 0) { seen.gone = "empty"; continue; }
    const v = visible(el, r);
    if (v.r - v.l <= 0 || v.b - v.t <= 0) { seen.gone = "clipped"; continue; }
    const cx = (v.l + v.r) / 2, cy = (v.t + v.b) / 2;
    if (cx >= 0 && cy >= 0 && cx < vw && cy < vh && !through.includes(name)) {
      const hit = document.elementFromPoint(cx, cy);
      if (!hit || (hit !== el && !el.contains(hit))) seen.gone = "covered";
    }
  }
  return { controls: out, scroll: [scrollX, scrollY], size: [root.scrollWidth, root.scrollHeight] };
}"""

_FRAME = "() => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)))"
# The animations and transitions that will end, still to run (one in its
# delay is running): an endless one is held to the layout's stillness instead.
_ANIMATING = """() => document.getAnimations().filter((a) => (a.playState === "running" || a.pending)
  && a.effect && Number.isFinite(a.effect.getComputedTiming().endTime)).length"""


@dataclass(frozen=True)
class Box:
    x: float
    y: float
    width: float
    height: float

    def __str__(self):
        return f"({self.x:.0f}, {self.y:.0f}) {self.width:.0f}x{self.height:.0f}"


@dataclass(frozen=True)
class Seen:
    """One control in one measurement: how many elements its selector
    matched, the first one's box (where it is, whether or not it is there:
    None only with no element), whether it is fixed or sticky, why it is not
    there (a key of `GONE`, or None when it is), and the window's scroll."""

    count: int
    box: Box | None
    anchored: bool = False
    gone: str | None = None
    scroll: tuple = (0.0, 0.0)

    @property
    def there(self) -> bool:
        return self.gone is None


@dataclass(frozen=True)
class Measured:
    """The whole page in one measurement: each control's `Seen`, the
    window's scroll, the page's scroll size, and whether it settled."""

    controls: dict
    scroll: tuple
    size: tuple
    settled: bool = True

    def same(self, other: "Measured") -> bool:
        return other is not None and (self.controls, self.scroll, self.size) == (other.controls, other.scroll, other.size)


def _axis(page_delta: float, scroll_delta: float, anchored: bool) -> float:
    """A control's move along one axis: on the page; or, for one fixed or
    stuck to the window, on the page or on the screen, whichever is less, so
    that a scroll the page could not take back is not blamed on it."""
    if not anchored or scroll_delta == 0:
        return page_delta
    screen = page_delta - scroll_delta
    return page_delta if abs(page_delta) <= abs(screen) else screen


@dataclass(frozen=True)
class Change:
    """One control, in one state, not as the baseline had it: `before` and
    `after` are what was seen of it (`Seen`). dx and dy are where it moved,
    dw and dh how it changed size, 0 where it is not there in one of them."""

    control: str
    state: str
    before: Seen
    after: Seen
    tolerance: float = TOLERANCE

    def _both(self) -> bool:
        return self.before.there and self.after.there

    @property
    def dx(self) -> float:
        if not self._both():
            return 0.0
        b, a = self.before, self.after
        return _axis(a.box.x - b.box.x, a.scroll[0] - b.scroll[0], b.anchored and a.anchored)

    @property
    def dy(self) -> float:
        if not self._both():
            return 0.0
        b, a = self.before, self.after
        return _axis(a.box.y - b.box.y, a.scroll[1] - b.scroll[1], b.anchored and a.anchored)

    @property
    def dw(self) -> float:
        return self.after.box.width - self.before.box.width if self._both() else 0.0

    @property
    def dh(self) -> float:
        return self.after.box.height - self.before.box.height if self._both() else 0.0

    @property
    def edges(self) -> dict:
        """How far each edge went: left, top, right, bottom."""
        return {"left": self.dx, "top": self.dy, "right": self.dx + self.dw, "bottom": self.dy + self.dh}

    @property
    def appeared(self) -> bool:
        return not self.before.there and self.after.there

    @property
    def disappeared(self) -> bool:
        return self.before.there and not self.after.there

    @property
    def moved(self) -> bool:
        return abs(self.dx) > self.tolerance or abs(self.dy) > self.tolerance

    @property
    def resized(self) -> bool:
        return abs(self.dw) > self.tolerance or abs(self.dh) > self.tolerance

    @property
    def edge_moved(self) -> bool:
        return any(abs(d) > self.tolerance for d in self.edges.values())

    @property
    def recounted(self) -> bool:
        return self.before.count != self.after.count

    @property
    def why(self) -> str | None:
        """Why it is not there, in words, where it went or came."""
        gone = self.after.gone if self.disappeared else self.before.gone if self.appeared else None
        return GONE.get(gone) if gone else None

    @property
    def any(self) -> bool:
        return self.appeared or self.disappeared or self.edge_moved or self.recounted

    def __str__(self):
        where = f"{self.control}, {self.state}:"
        if self.appeared:
            said = f"appeared at {self.after.box} (was {self.why})"
        elif self.disappeared:
            said = f"disappeared from {self.before.box} ({self.why})"
        else:
            parts = []
            if self.moved:
                parts.append(f"moved dx={self.dx:+.0f} dy={self.dy:+.0f}")
            if self.resized:
                parts.append(f"resized dw={self.dw:+.0f} dh={self.dh:+.0f}")
            if self.edge_moved and not parts:
                parts.append("an edge moved: " + ", ".join(
                    f"{edge} {d:+.2f}" for edge, d in self.edges.items() if abs(d) > self.tolerance))
            if self.edge_moved:
                parts[-1] += f" ({self.before.box} to {self.after.box})"
            said = ", ".join(parts)
        if self.recounted:
            matched = f"its selector matches {self.after.count} element{'s' * (self.after.count != 1)}, not {self.before.count}"
            said = f"{said}; {matched}" if said else matched
        return f"{where} {said}"


@dataclass(frozen=True)
class PageChange:
    """Something of the page as a whole, in one state: the window scrolled
    ("the window"), the page's scroll size changed ("the page"), or it did
    not settle ("not settled")."""

    control: str
    state: str
    said: str

    def __str__(self):
        return f"{self.control}, {self.state}: {self.said}"


@dataclass
class Hold:
    """What a walk found: `baseline` and `seen[state]` are each
    measurement (`Measured`), `changes` every change, in the order walked,
    `never_seen` the controls found nowhere."""

    baseline: Measured
    seen: dict = field(default_factory=dict)
    changes: list = field(default_factory=list)
    never_seen: list = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.changes and not self.never_seen

    @property
    def boxes(self) -> dict:
        """Each state's boxes, {state: {control: Box or None}}, None where it
        is not there."""
        return {state: _boxes(m) for state, m in self.seen.items()}

    @property
    def baseline_boxes(self) -> dict:
        return _boxes(self.baseline)

    def of(self, control: str, state: str):
        """The change to `control` in `state`, or None if it held there."""
        return next((c for c in self.changes if c.control == control and c.state == state), None)

    def in_state(self, state: str) -> list:
        return [c for c in self.changes if c.state == state]

    def report(self) -> str:
        lines = [str(c) for c in self.changes]
        lines += [f"{name}: not found in the baseline nor in any state (is its selector right?)"
                  for name in self.never_seen]
        return "\n".join(lines) if lines else "nothing moved"


def _boxes(measured: Measured) -> dict:
    return {name: seen.box if seen.there else None for name, seen in measured.controls.items()}


def measure(page, controls: Mapping[str, str], scroll: "tuple[float, float] | None" = None,
            pass_through: Iterable[str] = ()) -> Measured:
    """Every control now, in one call into the page. With `scroll`, the
    window is scrolled there first; those named in `pass_through` are not
    hit-tested."""
    raw = page.evaluate(_MEASURE, [list(controls.items()), list(scroll) if scroll else None, list(pass_through)])
    at = tuple(raw["scroll"])
    out = {}
    for name in controls:
        seen = raw["controls"][name]
        out[name] = Seen(count=seen["count"], box=Box(**seen["box"]) if seen["box"] else None,
                         anchored=seen["anchored"], gone=seen["gone"], scroll=at)
    return Measured(controls=out, scroll=at, size=tuple(raw["size"]))


def settle(page, controls: Mapping[str, str], *, still: float = STILL, timeout: float = TIMEOUT,
           scroll: "tuple[float, float] | None" = None, pass_through: Iterable[str] = ()) -> Measured:
    """`measure`, once the page has settled: no finite animation or
    transition left to run, then the same measurement for `still` seconds.
    Past `timeout`, the last measurement, marked `settled=False`."""
    deadline = time.monotonic() + timeout
    last, since = None, None
    while True:
        now = time.monotonic()
        if page.evaluate(_ANIMATING):
            last = None
        else:
            page.evaluate(_FRAME)
            measured = measure(page, controls, scroll, pass_through)
            now = time.monotonic()
            if measured.same(last):
                if now - since >= still:
                    return measured
            else:
                last, since = measured, now
        if now > deadline:
            return Measured(**{**(last or measure(page, controls, scroll, pass_through)).__dict__, "settled": False})
        page.wait_for_timeout(100)


def differences(baseline: Measured, measured: Measured, state: str, *, tolerance: float = TOLERANCE,
                restore_scroll: bool = False) -> list:
    """Everything in `measured` not as `baseline` has it, in `state`."""
    out = []
    if not measured.settled:
        out.append(PageChange("not settled", state, "the page was still changing when the walk gave up waiting"))
    if not restore_scroll and _far(baseline.scroll, measured.scroll, tolerance):
        out.append(PageChange("the window", state, f"scrolled from {_pair(baseline.scroll)} to {_pair(measured.scroll)}"))
    if _far(baseline.size, measured.size, tolerance):
        out.append(PageChange("the page", state, f"its scroll size changed from {_size(baseline.size)} to {_size(measured.size)}"))
    for name, before in baseline.controls.items():
        change = Change(name, state, before, measured.controls[name], tolerance)
        if change.any:
            out.append(change)
    return out


def _far(a, b, tolerance) -> bool:
    return any(abs(x - y) > tolerance for x, y in zip(a, b))


def _pair(p) -> str:
    return f"({p[0]:.0f}, {p[1]:.0f})"


def _size(s) -> str:
    return f"{s[0]:.0f}x{s[1]:.0f}"


def walk(page, controls: Mapping[str, str], states: Mapping[str, State], *, tolerance: float = TOLERANCE,
         still: float = STILL, timeout: float = TIMEOUT, several: Iterable[str] = (),
         restore_scroll: bool = False, pass_through: Iterable[str] = ()) -> Hold:
    """Measure `controls` on `page` as it is, then in each of `states` in
    order (see the module's docstring), and say what changed. `several`
    names the controls whose selector may match more than one element;
    `restore_scroll` puts the window back where it was at rest before each
    measurement, and leaves its scroll out of the comparison; `pass_through`
    names the controls a pointer passes through by design, not hit-tested."""
    if not controls:
        raise ValueError("no controls to watch")
    several = set(several)
    unknown = several - set(controls)
    if unknown:
        raise ValueError(f"`several` names controls that are not watched: {sorted(unknown)}")
    pass_through = list(pass_through)
    unknown = set(pass_through) - set(controls)
    if unknown:
        raise ValueError(f"`pass_through` names controls that are not watched: {sorted(unknown)}")
    for name in states:
        if name == AT_REST or name.startswith(AFTER):
            raise ValueError(f"a state may not be called {name!r}: the report uses {AT_REST!r} and {AFTER!r}<state>")
    scroll = tuple(page.evaluate("() => [scrollX, scrollY]")) if restore_scroll else None
    how = dict(still=still, timeout=timeout, scroll=scroll, pass_through=pass_through)
    baseline = settle(page, controls, **how)
    many = {name: seen.count for name, seen in baseline.controls.items() if seen.count > 1 and name not in several}
    if many:
        raise ValueError("each selector must match one control; these match more (name them in `several` if "
                         "that is meant): " + ", ".join(f"{name} ({count})" for name, count in many.items()))
    hold = Hold(baseline=baseline)
    if not baseline.settled:
        hold.changes.append(PageChange("not settled", AT_REST, "the page was still changing when the walk gave up waiting"))
    compare = dict(tolerance=tolerance, restore_scroll=restore_scroll)
    for name, state in states.items():
        enter, leave = state if isinstance(state, tuple) else (state, None)
        enter(page)
        hold.seen[name] = settle(page, controls, **how)
        hold.changes += differences(baseline, hold.seen[name], name, **compare)
        if leave is not None:
            leave(page)
            back = AFTER + name
            hold.seen[back] = settle(page, controls, **how)
            hold.changes += differences(baseline, hold.seen[back], back, **compare)
    hold.never_seen = [c for c in controls
                       if not baseline.controls[c].there and not any(m.controls[c].there for m in hold.seen.values())]
    return hold


def assert_holds(page, controls: Mapping[str, str], states: Mapping[str, State], **how) -> Hold:
    """`walk`, failing with every change, one a line, if anything changed."""
    hold = walk(page, controls, states, **how)
    assert hold.ok, "Controls did not hold their place:\n" + hold.report()
    return hold
