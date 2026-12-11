"""The desk on a phone (`#desk` stacked: the UI plan of 2 Dec 2026, its pull
request 13; the owner: "a phone always gets Option 1, stacked").

Three parts, as the other desk tests are laid out. First rig.js's decisions
for it (`R.desk*`), imported into a bare page and called: which widths are a
phone's, the rack's tabs and the panel's keys in rows, how many strips the
Mix plate shows, what is kept while no rig is loaded, how tall the rack is,
what a finger's gesture is, and which of two close cuffs a press takes. Then
the screen in Chromium emulating a phone (its browser's mobile layout and
touch) at four sizes (360, 390 and 430 px upright, 844 px sideways) against
a real agent over the stand-in rig (`ui_fake`): stacked in its order with
the message line, Undo and Mute held at the top; no sideways scrolling with
rigs of one, four and six channels and long names; every target a thumb
(44 px) each way and that much of it showing, on the screen and in
everything that opens over it; six channels' tabs in rows; the rack as tall
as the rig; the panel over the window, holding the page still; what Play
holds read at the plan's contrast (the review's observation 36); and touch,
by real touch events (CDP `Input.dispatchTouchEvent`): a swipe over a dial,
a fader, a handle or Master scrolls and changes nothing, and the gesture
meant for each still works. Last, the rule the screen is built to
(REAL-RIG.md section 3, "nothing moves"): `assert_holds` walks the stacked
desk through every state the plan names at each phone size.

Not here: a real phone. Chromium's emulation stands in for one, so a real
finger's slop and momentum, the on-screen keyboard over a field, safe areas
and notches, and pinch zoom are not tried. The laptop's desk is held by the
other desk tests, unchanged.
"""

from __future__ import annotations

import re
import time

import pytest

pytest.importorskip("aiohttp")

from layout_hold import assert_holds  # noqa: E402
from test_ui import Page, blank, browser, expect, rigjs, served  # noqa: E402,F401
from test_ui_desk import (DESK, LONG_ARM_MS, agent_silent, amp_exited, engine_down, modes, muted,  # noqa: E402
                          plugin_off, problems, question, start_refused, sushi_silent, switching)
from test_ui_desk import held_in_play as play_held  # noqa: E402
from test_ui_desk import until  # noqa: E402
from test_ui_desk_keys import plugins  # noqa: E402
from test_ui_desk_left import posts, record_states, setlist_served, settled, song_states  # noqa: E402
from test_ui_desk_library import lib_served  # noqa: E402
from test_ui_desk_mix import LONG_CHANNEL, fader, strip, well  # noqa: E402
from test_ui_song_band import checkout  # noqa: E402
from test_ui_desk_rest import KEYS_FILE, assign, fades  # noqa: E402
from ui_fake import LONG_NAME, MDA_DELAY, Served, UiLifecycle, fixture_library, harder_rig  # noqa: E402

from sushi_rig import agent_client  # noqa: E402

# A phone upright, the narrowest in use (320, as the old stage's tests held)
# and three common ones, and the largest held sideways: the widths the
# stacked desk is held at.
PHONES = [pytest.param((320, 568), id="320"), pytest.param((360, 780), id="360"), pytest.param((390, 844), id="390"),
          pytest.param((430, 932), id="430"), pytest.param((844, 390), id="844-sideways")]
LONG_RIG = "a_rig_with_a_very_long_name_on_a_phone"
# With board and vocal, six channels: the most the plan's rigs have.
FOUR_MORE = ("keys", LONG_CHANNEL, "drums", "bass")
STACKED = re.compile(r"\bdesk-stacked\b")


class PhonePage(Page):
    """A page in a phone's browser, as Chromium emulates one: its mobile
    layout (the viewport tag obeyed, the layout widened to fit what
    overflows, as a phone's is) and touch. Its JavaScript errors fail the
    test, as `Page`'s do."""

    def __init__(self, browser, url, width, height):
        self.page = browser.new_page(viewport={"width": width, "height": height}, is_mobile=True, has_touch=True)
        self.errors = []
        self.page.on("pageerror", lambda error: self.errors.append(str(error)))
        self.page.goto(url)


def phone_page(browser, s, size, edit=False):
    """`#desk` over `s` at `size` in a phone's browser, drawn and stacked,
    with the visualiser off in this browser (as the desk's other tests have
    it), in Edit where asked, and Edit's first press and an armed key held
    long, so no test races the page's four seconds."""
    width, height = size
    page = PhonePage(browser, s.url + "/#desk", width, height)
    p = page.page
    p.add_init_script(f"window.SUSHI_TEST_UNLOCK_MS = {LONG_ARM_MS}; window.SUSHI_TEST_ARM_MS = {LONG_ARM_MS};")
    p.evaluate("() => localStorage.setItem('sushi-rig.visualiser', JSON.stringify({ on: false }))")
    p.evaluate(f"() => localStorage.setItem('sushi-rig.locked', '{'off' if edit else 'on'}')")
    p.reload()
    expect(p.locator(".desk-screen")).to_have_class(STACKED)
    expect(p.locator(".desk-rig-word")).to_have_text(re.compile(r"^Up "))
    expect(p.locator(".desk-load-value")).to_have_text(re.compile(r"^\d+%$"))
    expect(p.locator(".desk-rack .desk-tab").first).to_have_text("board")
    assert p.evaluate("innerWidth") == width
    return page


class Finger:
    """Real touch on `p`, through the browser's own input (CDP
    `Input.dispatchTouchEvent`): the browser decides whether a move scrolls,
    as a phone's does, and the page sees the pointer and touch events it
    would. Points are in the window's CSS pixels."""

    def __init__(self, p):
        self.p = p
        self.cdp = p.context.new_cdp_session(p)

    def send(self, kind, x=None, y=None):
        self.cdp.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": [] if x is None else [{"x": x, "y": y}]})

    def swipe(self, x, y, dx, dy, hold=0, steps=12):
        """Down at (x, y), held `hold` ms, moved by (dx, dy) in `steps`, up."""
        self.send("touchStart", x, y)
        if hold:
            self.p.wait_for_timeout(hold)
        for i in range(1, steps + 1):
            self.send("touchMove", x + dx * i / steps, y + dy * i / steps)
        self.send("touchEnd")
        self.p.wait_for_timeout(300)

    def on(self, locator, dx, dy, hold=0, at=(0.5, 0.5)):
        """A swipe from a point of `locator` (`at`, a fraction of its box
        across and down), brought into the middle of the window first."""
        locator.evaluate("e => e.scrollIntoView({block: 'center', inline: 'center'})")
        self.p.wait_for_timeout(200)
        b = locator.bounding_box()
        self.swipe(b["x"] + b["width"] * at[0], b["y"] + b["height"] * at[1], dx, dy, hold=hold)


# What a finger presses, on the page or in anything open over it: every
# control a key, a field or a slider, and the parts the desk makes pressable
# itself (a unit's handle, a cuff, a fader).
TARGETS = ("button, a[href], input:not([type=hidden]), select, textarea, summary, [role=slider], [role=button], "
           "[role=tab], [role=switch], [role=checkbox], [tabindex], .desk-handle, .desk-cuff, .desk-fader")

# The page measured as a finger and an eye meet it: the document's scroll
# width against the window's; every target drawn that shows less than 44 px
# either way (half a pixel allowed for rounding), its box cut by every frame
# that clips it, but for a frame that scrolls on that axis and has the room
# to show all of it (scrolled to, it shows); every part drawn that reaches
# past either side of the window, where any frame that clips it (a frame
# that scrolls on its own axis) still shows it; and every text cut by its
# box with no `title` on it or around it to hold the rest.
SCAN = """(targets) => {
  const W = innerWidth;
  const drawn = (el) => {
    const r = el.getBoundingClientRect();
    if (!(r.width > 0 && r.height > 0)) return false;
    for (let e = el; e; e = e.parentElement) {
      const cs = getComputedStyle(e);
      if (cs.display === 'none' || cs.visibility === 'hidden' || cs.opacity === '0') return false;
    }
    return true;
  };
  const name = (el) => {
    const cls = typeof el.className === 'string' && el.className.trim() ? '.' + el.className.trim().split(/\\s+/).join('.') : '';
    const words = (el.getAttribute('aria-label') || el.textContent || '').trim().replace(/\\s+/g, ' ').slice(0, 30);
    return el.tagName.toLowerCase() + cls + (words ? ` "${words}"` : '');
  };
  const round = (v) => Math.round(v * 10) / 10;
  const small = [], past = [], cut = [];
  const scrolls = (o) => o === 'auto' || o === 'scroll';
  const showing = (el) => {
    const r = el.getBoundingClientRect();
    let l = r.left, t = r.top, rt = r.right, b = r.bottom;
    for (let e = el; e.parentElement && e.parentElement !== document.body; e = e.parentElement) {
      if (getComputedStyle(e).position === 'fixed') break;  // no frame further out clips it
      const a = e.parentElement, cs = getComputedStyle(a), c = a.getBoundingClientRect();
      // Along an axis a frame scrolls and has the room, the part showing as
      // it would be scrolled to: moved inside the frame, its size kept.
      const along = (lo, hi, from, to, overflow, room) => {
        if (overflow === 'visible') return [lo, hi];
        if (scrolls(overflow) && hi - lo <= room + 0.5) {
          const by = lo < from ? from - lo : hi > to ? to - hi : 0;
          return [lo + by, hi + by];
        }
        return [Math.max(lo, from), Math.min(hi, to)];
      };
      [l, rt] = along(l, rt, c.left, c.right, cs.overflowX, a.clientWidth);
      [t, b] = along(t, b, c.top, c.bottom, cs.overflowY, a.clientHeight);
    }
    return [Math.max(0, rt - l), Math.max(0, b - t)];
  };
  for (const el of document.body.querySelectorAll(targets)) {
    if (!drawn(el)) continue;
    const [w, h] = showing(el);
    if (w < 43.5 || h < 43.5) small.push([name(el), round(w), round(h)]);
  }
  for (const el of document.body.querySelectorAll('*')) {
    if (!drawn(el)) continue;
    const r = el.getBoundingClientRect();
    let left = r.left, right = r.right;
    for (let a = el.parentElement; a && a !== document.body; a = a.parentElement) {
      if (getComputedStyle(a).overflowX === 'visible') continue;
      const c = a.getBoundingClientRect();
      left = Math.max(left, c.left); right = Math.min(right, c.right);
    }
    if (right > left && (left < -0.5 || right > W + 0.5)) past.push([name(el), round(left), round(right)]);
    const text = [...el.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim());
    if (text && el.scrollWidth > el.clientWidth + 1 && getComputedStyle(el).overflowX !== 'visible' && !el.closest('[title]')) {
      cut.push(name(el));
    }
  }
  return { width: W, scrolled: document.scrollingElement.scrollWidth, small, past, cut };
}"""


def scan(p):
    return p.evaluate(SCAN, TARGETS)


def assert_fits(p, where):
    """No sideways scroll, no target under a thumb, nothing past the window's
    sides and no text cut without its title, in `p` as it is (`where` names
    it in the failure)."""
    got = scan(p)
    assert got["scrolled"] <= got["width"], (where, got)
    assert got["small"] == [], (where, got["small"])
    assert got["past"] == [], (where, got["past"])
    assert got["cut"] == [], (where, got["cut"])


def box(locator):
    return locator.bounding_box()


# --------------------------------------------------------------------------- #
# rig.js: the decisions
# --------------------------------------------------------------------------- #

def test_a_phone_is_any_window_up_to_932_px_wide_either_way_up(blank):
    """The breakpoint is in one place, the media query app.js reads (from
    DESK_PHONE_MAX), and it is the query that is held here: matched in a
    window at each width."""
    got = rigjs(blank, """
      return { max: R.DESK_PHONE_MAX, thumb: R.DESK_THUMB, query: R.deskPhoneQuery(), other: typeof R.deskStacked };""")
    assert got == {"max": 932, "thumb": 44, "query": "(max-width: 932px)", "other": "undefined"}
    for width, phone in [(320, True), (360, True), (390, True), (430, True), (844, True), (932, True),
                         (933, False), (1024, False), (1280, False), (1920, False)]:
        blank.set_viewport_size({"width": width, "height": 800})
        assert rigjs(blank, "return matchMedia(R.deskPhoneQuery()).matches;") is phone, width


def test_tabs_wrap_into_even_rows_decided_by_their_count_and_the_rows_width(blank):
    got = rigjs(blank, """
      const g = (n, w) => R.deskTabGrid(n, w);
      return {
        three: g(3, 328), seven: g(7, 328), eight: g(8, 328), sevenWide: g(7, 600), five: g(5, 150),
        none: g(0, 328), unknown: g(4, null), least: [R.DESK_TAB_MIN, R.DESK_GAP],
      };""")
    assert got["least"] == [72, 8]
    assert got["three"] == {"cols": 3, "rows": 1}
    # Seven (six channels and Master) in rows of four and three, not six and
    # one; the panel's seven tabs and Close in two rows of four.
    assert got["seven"] == {"cols": 4, "rows": 2}
    assert got["eight"] == {"cols": 4, "rows": 2}
    assert got["sevenWide"] == {"cols": 7, "rows": 1}
    assert got["five"] == {"cols": 1, "rows": 5}
    assert got["none"] == {"cols": 1, "rows": 1}
    assert got["unknown"] == {"cols": 1, "rows": 4}


def test_tabs_in_three_rows_are_shared_out_evenly_the_longer_rows_first(blank):
    # A 320 px phone's rack (278 px) holds three tabs a row: seven in three
    # rows of three, two and two, not three, three and one; where the grid
    # fills its rows evenly anyway, the rows begin where it begins them.
    got = rigjs(blank, """
      const at = (n, w) => R.deskTabRowStarts(n, R.deskTabGrid(n, w));
      return { grid: R.deskTabGrid(7, 278), seven: at(7, 278), six: at(6, 278), sevenWide: at(7, 328),
               eight: at(8, 328), one: R.deskTabRowStarts(1, {cols: 4, rows: 2}), none: R.deskTabRowStarts(0, null) };""")
    assert got["grid"] == {"cols": 3, "rows": 3}
    assert got["seven"] == [0, 3, 5]
    assert got["six"] == [0, 3]
    assert got["sevenWide"] == [0, 4]
    assert got["eight"] == [0, 4]
    assert got["one"] == [0]
    assert got["none"] == []


def test_the_mix_shows_every_channel_that_fits_and_never_fewer_than_the_laptops_two(blank):
    got = rigjs(blank, """
      const m = (n, w) => R.deskMixColumns(n, w);
      return { least: R.DESK_STRIP_MIN, strips: R.DESK_STRIPS,
               shown: [m(0, 328), m(1, 328), m(2, 328), m(4, 328), m(6, 328), m(9, 328), m(9, 560), m(6, 100), m(6, null)],
               slots: R.deskMixSlots([{name: 'a'}], m(1, 328)).map((c) => c && c.name),
               count: [6, 9].map((n) => R.deskMixCount(Array.from({length: n}, (_, i) => ({name: `c${i}`})), m(n, 328)).label) };""")
    assert got["least"] == 46 and got["strips"] == 2
    assert got["shown"] == [2, 2, 2, 4, 6, 6, 9, 2, 2]
    # One channel leaves a blank strip beside it, as on the laptop.
    assert got["slots"] == ["a", None]
    # Six in sight say nothing more; nine, the three past them.
    assert got["count"] == ["", "+3 more"]


def test_on_a_phone_too_narrow_for_six_strips_across_they_wrap_into_even_rows(blank):
    # A 320 px phone's Mix frame is 278 px: five strips across at the
    # narrowest. Six wrap into two rows of three, every one in sight; nine
    # into two of five; five or fewer, and any count where a row holds six
    # (360 px and up), are one row as before, past what fits scrolling.
    got = rigjs(blank, """
      const g = (n, w) => R.deskMixGrid(n, w);
      return { row: R.DESK_MIX_ROW, narrow: [g(1, 278), g(5, 278), g(6, 278), g(7, 278), g(9, 278), g(0, 278)],
               wide: [g(6, 318), g(9, 328), g(2, 318)], unknown: g(6, null),
               count: R.deskMixCount(Array.from({length: 6}, (_, i) => ({name: `c${i}`})), 6).label };""")
    assert got["row"] == 6
    assert got["narrow"] == [{"cols": 2, "rows": 1}, {"cols": 5, "rows": 1}, {"cols": 3, "rows": 2},
                             {"cols": 4, "rows": 2}, {"cols": 5, "rows": 2}, {"cols": 2, "rows": 1}]
    assert got["wide"] == [{"cols": 6, "rows": 1}, {"cols": 6, "rows": 1}, {"cols": 2, "rows": 1}]
    assert got["unknown"] == {"cols": 2, "rows": 1}
    # Six in two rows of three are all in sight: nothing more to say.
    assert got["count"] == ""


def test_what_a_rig_laid_out_is_kept_while_none_is_loaded(blank):
    got = rigjs(blank, """
      const last = {cols: 4, rows: 2};
      const fresh = () => ({cols: 3, rows: 1});
      return [R.deskKeptGrid(0, last, fresh), R.deskKeptGrid(3, last, fresh), R.deskKeptGrid(0, null, fresh),
              R.deskKeptGrid(undefined, 6, () => 2), R.deskKeptGrid(4, 6, () => 4)];""")
    assert got == [{"cols": 4, "rows": 2}, {"cols": 3, "rows": 1}, {"cols": 3, "rows": 1}, 6, 4]


def test_a_cuff_a_thumb_long_is_picked_by_the_first_move_when_two_overlap(blank):
    # [50, 60] on a lane 300 px tall: 30 px apart. Past the old cuff's 28 px,
    # so a press takes the cuff pressed; under a phone's 44 the two overlap
    # and the first move decides, the start downwards and the end upwards.
    got = rigjs(blank, """
      const f = [50, 60];
      return [R.deskCuffPick(f, 1, 0, 300), R.deskCuffPick(f, 1, 0, 300, R.DESK_THUMB),
              R.deskCuffPick(f, 1, 6, 300, R.DESK_THUMB), R.deskCuffPick(f, 0, -6, 300, R.DESK_THUMB),
              R.deskCuffPick([10, 90], 0, 0, 300, R.DESK_THUMB), R.cuffPick(f, 0, 0, 300)];""")
    assert got == [1, None, 0, 1, 0, 0]


def test_the_phones_rack_is_as_tall_as_the_rig_loaded_needs_and_kept_till_another_loads(blank):
    got = rigjs(blank, """
      const u = R.deskRackUnits;
      return { most: R.DESK_UNITS,
               decided: [u([3, 0, 1]), u([9, 2]), u([0, 0]), u([]), u([2, 8]), u(null), u([2.5, -1, 4])],
               kept: [u([5], 3, false), u([5], 3, true), u([5], null, false), u([], 6, false)] };""")
    assert got["most"] == 8
    # The busiest tab's count, pinned units in it; at least one, at most eight.
    assert got["decided"] == [3, 8, 1, 1, 8, 1, 4]
    # Kept but where a rig loads; with nothing kept, decided.
    assert got["kept"] == [3, 5, 5, 6]


def test_a_finger_scrolls_unless_it_clearly_means_the_control(blank):
    got = rigjs(blank, """
      const a = R.deskTouchAcross, h = R.deskTouchHold;
      return { slop: R.DESK_TOUCH_SLOP, hold: R.DESK_TOUCH_HOLD_MS, query: R.deskPhoneQuery(),
               across: [a(0, 0), a(5, 5), a(8, 0), a(-9, 3), a(3, 8), a(0, -20), a(8, 8), a(9, 8), a(null, 12)],
               held: [h(0, 0, 0), h(3, 4, 100), h(3, 4, 250), h(6, 6, 300), h(0, -8, 10), h(1, 1, 249)] };""")
    assert got["slop"] == 8 and got["hold"] == 250 and got["query"] == "(max-width: 932px)"
    # Across a dial turns it; up or down, or as much up as across, scrolls.
    assert got["across"] == [None, None, "turn", "turn", "scroll", "scroll", "scroll", "turn", "scroll"]
    # Off a lane's grip: moved first, the page's; held still, the lane's.
    assert got["held"] == [None, None, "grab", "scroll", "scroll", None]


def test_a_press_between_two_close_cuffs_takes_the_one_on_its_side_of_their_midpoint(blank):
    # [40, 60] on a lane 142 px tall (the phone's): 28 px apart, under a
    # thumb, so they overlap. A press above 50 % takes the end, below it the
    # start, so a pair can be narrowed as well as widened; on 50 % exactly
    # the first move decides. Apart, the cuff pressed.
    got = rigjs(blank, """
      const f = [40, 60], at = (pct, pressed = 1) => R.deskCuffPickAt(f, pressed, pct, 142, R.DESK_THUMB);
      return [at(58), at(55, 0), at(42), at(45, 1), at(50), at(null),
              R.deskCuffPickAt([10, 90], 0, 85, 142, R.DESK_THUMB), R.deskCuffPickAt(f, 0, 58, 142)];""")
    assert got == [1, 1, 0, 0, None, None, 0, 0]


# The scan itself: a target cut by a frame that clips it is too small, and
# one a scrolling frame can show, scrolled to, is not.
def test_the_fit_scan_counts_only_what_shows_of_a_target(blank):
    blank.set_content("""<div style="width:300px;height:20px;overflow:hidden"><button id=cut style="width:60px;height:60px">A</button></div>
      <div style="width:300px;height:100px;overflow:auto"><div style="height:400px"></div><button style="width:60px;height:60px">B</button></div>
      <div style="width:300px;height:100px;overflow:hidden"><div style="position:fixed;top:300px"><button style="width:60px;height:60px">C</button></div></div>""")
    got = scan(blank)
    assert [name for name, _w, _h in got["small"]] == ['button "A"'], got["small"]
    assert got["small"][0][1:] == [60, 20]


# --------------------------------------------------------------------------- #
# The screen
# --------------------------------------------------------------------------- #

def plate(p, name):
    return p.locator(f'.desk-plate[aria-label="{name}"]')


@pytest.mark.parametrize("size", PHONES)
def test_a_phone_gets_the_desk_stacked_with_what_is_played_first(browser, size):
    """One column: Rig and Status across it, then Load and Master, and Mode
    across it; then Song (its Next on the first screen), Tuner and Record;
    the rack; the mix. The message line, Undo and Mute held at the top of
    the screen wherever the page is scrolled: one Mute, its plate not drawn.
    Sideways the column is no wider than 600 px, in the middle."""
    width, height = size
    with Served(harder_rig()) as s:
        page = phone_page(browser, s, size)
        p = page.page
        top = {name: box(plate(p, name)) for name in ("Rig", "Status", "Load", "Master", "Mode",
                                                       "Song", "Tuner", "Record", "Rack", "Mix")}
        expect(plate(p, "Mute")).to_be_hidden()
        expect(p.locator(".desk-mute")).to_have_count(1)
        rows = [["Rig"], ["Status"], ["Load", "Master"], ["Mode"], ["Song"], ["Tuner"], ["Record"], ["Rack"], ["Mix"]]
        for row in rows:
            assert len({round(top[name]["y"]) for name in row}) == 1, row
        ys = [top[row[0]]["y"] for row in rows]
        assert ys == sorted(ys) and len(set(ys)) == len(ys), ys
        for a, b in zip(rows, rows[1:]):
            assert top[a[0]]["y"] + top[a[0]]["height"] <= top[b[0]]["y"] + 0.5, (a, b)
        assert top["Load"]["x"] < top["Master"]["x"]
        column = box(p.locator(".desk-screen"))
        assert column["width"] == min(width, 600), column
        assert abs(column["x"] - (width - column["width"]) / 2) <= 0.5, column
        for name in ("Rig", "Status", "Mode", "Song", "Tuner", "Record", "Rack", "Mix"):
            assert abs(top[name]["width"] - (column["width"] - 16)) <= 0.5, (name, top[name])
        # Next on the first screen upright.
        if height > width:
            next_key = box(p.locator(".desk-next"))
            assert next_key["y"] + next_key["height"] <= height, next_key
        # The line, Undo and Mute where they are at the top, in that order,
        # each a thumb high; scrolled to the end too. Some of the line is
        # left for what it says at 360 px.
        line, undo, mute = box(p.locator(".desk-msg")), box(p.locator(".desk-undo")), box(p.locator(".desk-mute"))
        assert line["y"] >= 0 and max(undo["y"] + undo["height"], mute["y"] + mute["height"]) <= 64 + 0.5
        assert line["x"] + line["width"] <= undo["x"] and undo["x"] + undo["width"] <= mute["x"]
        assert mute["x"] + mute["width"] <= width and min(undo["height"], mute["height"], mute["width"]) >= 44
        assert line["width"] >= 160, line
        p.evaluate("() => window.scrollTo(0, document.scrollingElement.scrollHeight)")
        expect(p.locator(".desk-msg")).to_be_in_viewport()
        assert box(p.locator(".desk-msg")) == line and box(p.locator(".desk-undo")) == undo
        assert box(p.locator(".desk-mute")) == mute
        assert p.evaluate("() => scrollY") > 0
        page.close()


def test_a_window_wider_than_a_phone_gets_the_laptops_desk_and_slash_on_a_phone_opens_it_stacked(browser):
    """At 933 px and up the desk is the laptop's, 1280 px across, none of
    the phone's columns set; and `/` on a phone opens the desk (step 14),
    stacked, the address left at `/`, drawn as `/#desk` draws it. Read once
    the desk has drawn (the rig's word), so nothing here holds by being
    counted before the first draw: the line this replaces, from before the
    switch, said `/` drew no desk, and held only by that race."""
    with Served(harder_rig()) as s:
        for width in (933, 1280):
            page = Page(browser, s.url + "/#desk", width=width, height=800)
            p = page.page
            expect(p.locator(".desk-rig-word")).to_have_text(re.compile(r"^Up "))
            expect(p.locator(".desk-rack .desk-tab").first).to_have_text("board")
            expect(p.locator(".desk-screen")).not_to_have_class(STACKED)
            assert box(p.locator(".desk-screen"))["width"] == 1280
            for sel in (".desk-rack-tabs", ".desk-mix-frame"):
                assert p.locator(sel).evaluate("e => e.style.getPropertyValue('--desk-cols')") == ""
            p.locator('[data-opener="rig"]').click()
            expect(p.locator("#desk-panel")).to_be_visible()
            assert p.locator("#desk-panel").evaluate("e => e.style.getPropertyValue('--desk-cols')") == ""
            assert p.locator(".desk-top").evaluate("e => e.inert") is False
            page.close()
        drawn = {}
        for address in ("/", "/#desk"):
            page = Page(browser, s.url + address, width=390, height=844)
            p = page.page
            expect(p.locator(".desk-rig-word")).to_have_text(re.compile(r"^Up "))
            expect(p.locator(".desk-screen")).to_have_count(1)
            expect(p.locator(".desk-screen")).to_have_class(STACKED)
            expect(p.locator(".desk-rack .desk-tab").first).to_have_text("board")
            if address == "/":
                assert p.evaluate("() => location.pathname + location.search + location.hash") == "/"
            drawn[address] = p.evaluate("""() => [...document.querySelectorAll(
                '.desk-rig-name, .desk-rack .desk-tab, .desk-mix .desk-strip-name, .desk-lamps .desk-lamp-label')]
                .map((e) => e.textContent)""")
            page.close()
        assert drawn["/"] == drawn["/#desk"] and "board" in drawn["/"], drawn


@pytest.mark.parametrize("channels", [1, 4, 6])
@pytest.mark.parametrize("size", PHONES)
def test_nothing_scrolls_sideways_with_one_four_or_six_channels_and_long_names(browser, size, channels):
    """The document no wider than the window, nothing past its sides, every
    target a thumb, and every name cut with its title: a rig's name too
    long for its plate, the stand-in's long plugin name, and a channel's,
    with one, four and six channels."""
    with Served(harder_rig(), lifecycle=UiLifecycle(up=LONG_RIG)) as s:
        if channels == 1:
            s.rig.remove_track(None, "vocal")
        for name in FOUR_MORE[:max(0, channels - 2)]:
            s.rig.add_track(name)
        page = phone_page(browser, s, size)
        p = page.page
        expect(p.locator(".desk-strip:not(.desk-strip-blank)")).to_have_count(channels)
        expect(p.locator(".desk-rack .desk-tab")).to_have_count(channels + 1)
        name = p.locator(".desk-rig-name")
        expect(name).to_have_text(LONG_RIG)
        expect(p.locator(".desk-rig-well")).to_have_attribute("title", re.compile(re.escape(LONG_RIG)))
        assert name.evaluate("e => e.scrollWidth > e.clientWidth")
        long_unit = p.locator(f'.desk-unit[data-unit="{LONG_NAME}"] .desk-unit-name')
        expect(long_unit).to_have_attribute("title", LONG_NAME)
        if channels == 6:
            expect(p.locator(f'.desk-tab[data-tab="{LONG_CHANNEL}"]')).to_have_attribute("title", LONG_CHANNEL)
            expect(p.locator(f'.desk-strip[data-channel="{LONG_CHANNEL}"] .desk-strip-name')).to_have_attribute(
                "title", re.compile(re.escape(LONG_CHANNEL)))
        settled(p)
        assert_fits(p, f"{channels} channels")
        # Every channel in sight on the Mix plate: none past its frame.
        frame = p.locator(".desk-mix-frame")
        assert frame.evaluate("e => e.scrollWidth <= e.clientWidth"), "the mix scrolls"
        # In Edit as in Play.
        p.locator(".desk-edit").click()
        p.locator(".desk-edit").click()
        expect(p.locator(".desk-edit")).to_have_class(re.compile(r"\blit\b"))
        assert_fits(p, f"{channels} channels, Edit")
        page.close()


@pytest.mark.parametrize("size", PHONES)
def test_six_channels_tabs_wrap_into_rows_of_thumbs_and_turning_the_phone_lays_them_out_again(browser, size):
    """Six channels and Master: seven tabs, each a thumb tall and at least
    72 px across, in as many even rows as the rack's width needs (two
    upright, three at 320 px), all inside the rack's head; the long channel's name cut with
    its title. Turned, the same page lays them out for its new width."""
    with Served(harder_rig()) as s:
        for name in FOUR_MORE:
            s.rig.add_track(name)
        page = phone_page(browser, s, size)
        p = page.page

        def laid_out(width):
            tabs = p.locator(".desk-rack .desk-tab")
            expect(tabs).to_have_count(7)
            row = p.locator(".desk-rack-tabs")
            want = rigjs(p, "return R.deskTabGrid(7, arg);", row.evaluate("e => e.clientWidth"))
            boxes = [box(tabs.nth(i)) for i in range(7)]
            head = box(p.locator(".desk-rack-head"))
            tops = sorted({round(b["y"]) for b in boxes})
            assert len(tops) == want["rows"], (tops, want)
            for b in boxes:
                assert b["height"] >= 44 and b["width"] >= 72, b
                assert head["x"] <= b["x"] and b["x"] + b["width"] <= head["x"] + head["width"] + 0.5, (b, head)
            per_row = [sum(1 for b in boxes if round(b["y"]) == t) for t in tops]
            assert max(per_row) - min(per_row) <= 1, per_row
            if width < 340:
                # 320 px: three a row at 72 px, in rows of three, two and two.
                assert want == {"cols": 3, "rows": 3}
                assert per_row == [3, 2, 2], per_row
            elif width < 500:
                assert want == {"cols": 4, "rows": 2}
            assert_fits(p, f"seven tabs at {width}")

        laid_out(size[0])
        expect(p.locator(f'.desk-tab[data-tab="{LONG_CHANNEL}"]')).to_have_attribute("title", LONG_CHANNEL)
        p.set_viewport_size({"width": size[1], "height": size[0]})
        expect(p.locator(".desk-screen")).to_have_class(STACKED)
        settled(p)
        p.wait_for_timeout(300)
        laid_out(size[1])
        page.close()


LIBRARY_TABS = ["rigs", "setlists", "plugins", "takes", "pedals", "messages", "help"]


@pytest.mark.parametrize("size", PHONES)
def test_the_panel_opens_over_the_whole_column_its_tabs_in_rows_and_every_target_a_thumb(browser, size):
    """The panel, opened, over the column under the message line, its seven
    tabs and Close in rows of thumbs that overlap nothing; what it covers
    out of the keyboard's way until it closes; and in each tab, at its
    start and scrolled to its end, and in a plugin's and a channel's panel,
    nothing past the window and no target under a thumb."""
    width, height = size
    s = lib_served(library=fixture_library, record=True, pedals=True)
    try:
        page = phone_page(browser, s, size, edit=True)
        p = page.page
        panel = p.locator("#desk-panel")
        p.locator('[data-opener="rig"]').click()
        expect(panel).to_be_visible()
        line = box(p.locator(".desk-line"))
        at = box(panel)
        column = min(width, 600)
        assert at["y"] >= line["y"] + line["height"] - 0.5, (at, line)
        assert at["x"] >= 8 - 0.5 and at["x"] + at["width"] <= width - 8 + 0.5, at
        assert at["width"] >= column - 16 - 0.5, at
        assert at["y"] + at["height"] <= height - 8 + 0.5, at
        keys = [p.locator(f'.desk-panel-tab[data-tab="{t}"]') for t in LIBRARY_TABS] + [p.locator(".desk-panel-close")]
        boxes = [box(k) for k in keys]
        for i, b in enumerate(boxes):
            assert b["width"] >= 44 and b["height"] >= 44, (i, b)
            assert at["x"] <= b["x"] and b["x"] + b["width"] <= at["x"] + at["width"] + 0.5, (i, b)
            for j, o in enumerate(boxes[:i]):
                apart = (b["x"] >= o["x"] + o["width"] or o["x"] >= b["x"] + b["width"]
                         or b["y"] >= o["y"] + o["height"] or o["y"] >= b["y"] + b["height"])
                assert apart, (LIBRARY_TABS[j] if j < 7 else "Close", i, o, b)
        for sel in (".desk-top", ".desk-left", ".desk-rack-head", ".desk-rack-frame", ".desk-mix"):
            assert p.locator(sel).evaluate("e => e.closest('[inert]') !== null"), sel
        assert p.locator(".desk-line").evaluate("e => e.closest('[inert]') === null")
        for tab in LIBRARY_TABS:
            if not panel.is_visible():
                p.locator('[data-opener="rig"]').click()
            p.locator(f'.desk-panel-tab[data-tab="{tab}"]').click()
            expect(p.locator(f'.desk-panel-tab[data-tab="{tab}"]')).to_have_attribute("aria-selected", "true")
            settled(p)
            p.wait_for_timeout(500)
            assert_fits(p, tab)
            p.locator("#desk-panel .desk-panel-scroll").evaluate("e => e.scrollTop = e.scrollHeight")
            p.wait_for_timeout(200)
            assert_fits(p, f"{tab}, its end")
        p.locator(".desk-panel-close").click()
        expect(panel).to_be_hidden()
        for sel in (".desk-top", ".desk-left", ".desk-rack-head", ".desk-rack-frame", ".desk-mix"):
            assert p.locator(sel).evaluate("e => e.closest('[inert]') === null"), sel
        p.locator(".desk-unit .desk-more").first.click()
        expect(panel).to_be_visible()
        settled(p)
        p.wait_for_timeout(300)
        assert_fits(p, "a plugin's panel")
        p.locator(".desk-panel-close").click()
        expect(panel).to_be_hidden()
        p.locator(".desk-strip-more").first.click()
        expect(panel).to_be_visible()
        settled(p)
        p.wait_for_timeout(300)
        assert_fits(p, "a channel's panel")
        p.locator("#desk-panel .desk-panel-scroll").evaluate("e => e.scrollTop = e.scrollHeight")
        p.wait_for_timeout(200)
        assert_fits(p, "a channel's panel, its end")
        p.locator(".desk-panel-close").click()
        expect(panel).to_be_hidden()
        page.close()
    finally:
        s.__exit__(None, None, None)


@pytest.mark.parametrize("size", PHONES)
def test_the_amp_its_panel_the_cuffs_and_the_pedals_popover_are_thumbs_too(browser, size):
    """The pinned amp and its panel; a blend's cuffs on the faders, a thumb
    along the lane as well as across it; and the pedal's popover."""
    with Served(harder_rig(), amp=True) as s:
        page = phone_page(browser, s, size, edit=True)
        p = page.page
        expect(p.locator(".desk-amp-more")).to_be_visible()
        settled(p)
        assert_fits(p, "the amp")
        p.locator(".desk-amp-more").click()
        expect(p.locator("#desk-panel")).to_be_visible()
        settled(p)
        p.wait_for_timeout(300)
        assert_fits(p, "the amp's panel")
        page.close()
    with Served(save=True, pedals=True, rig_file=KEYS_FILE) as s:
        s.rig.add_track("keys")
        assign(s, {"control": "pedal", "blend": ["board", "keys"], "fades": {"board": [0, 60], "keys": [30, 100]}})
        page = phone_page(browser, s, size, edit=True)
        p = page.page
        cuffs = p.locator(".desk-cuff:not([hidden])")
        expect(cuffs).to_have_count(4)
        for i in range(4):
            b = box(cuffs.nth(i))
            assert b["width"] >= 44 and b["height"] >= 44, b
        assert_fits(p, "the cuffs")
        p.locator('.desk-unit[data-unit="delay"] .desk-pedal').click()
        expect(p.locator(".desk-pedal-pop").get_by_role("group", name="Pedal for delay")).to_be_visible()
        assert_fits(p, "the pedal's popover")
        p.keyboard.press("Escape")
        expect(p.locator(".desk-pedal-pop")).to_be_hidden()
        page.close()


# The text of everything Play holds, and of a key held with only an icon,
# its colour, each against the ground it is drawn on with every opacity
# over it: the ratio, and what it needs (WCAG 2: 4.5:1 for text, 3:1 for
# large text and for an icon), as the review's audit.js measures it.
CONTRAST = """() => {
  const parse = (c) => { const m = c.match(/rgba?\\(([^)]+)\\)/); if (!m) return null;
    const v = m[1].split(/[ ,/]+/).filter(Boolean).map(Number); return [v[0], v[1], v[2], v.length > 3 ? v[3] : 1]; };
  const lum = ([r, g, b]) => { const f = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b); };
  const blend = (top, bot) => { const a = top[3]; return [0, 1, 2].map((i) => top[i] * a + bot[i] * (1 - a)).concat(1); };
  const opacity = (el) => { let o = 1; for (let a = el; a; a = a.parentElement) o *= parseFloat(getComputedStyle(a).opacity); return o; };
  const ground = (el) => {
    const stack = [];
    for (let e = el; e && e !== document.documentElement; e = e.parentElement) {
      const c = parse(getComputedStyle(e).backgroundColor); if (c && c[3] > 0) stack.push(e);
    }
    let bg = parse(getComputedStyle(document.body).backgroundColor);
    for (let i = stack.length - 1; i >= 0; i--) {
      const c = parse(getComputedStyle(stack[i]).backgroundColor);
      bg = blend([c[0], c[1], c[2], c[3] * opacity(stack[i])], bg);
    }
    return bg;
  };
  const ratio = (el) => {
    const c = parse(getComputedStyle(el).color); const bg = ground(el);
    const fg = blend([c[0], c[1], c[2], c[3] * opacity(el)], bg);
    const a = lum(fg), b = lum(bg); return Math.round(((Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05)) * 100) / 100;
  };
  const drawn = (el) => { const r = el.getBoundingClientRect(); if (!(r.width > 0 && r.height > 0)) return false;
    for (let e = el; e; e = e.parentElement) { const cs = getComputedStyle(e); if (cs.display === 'none' || cs.visibility === 'hidden') return false; }
    return true; };
  const out = [];
  for (const key of document.querySelectorAll('.desk-screen .held')) {
    if (!drawn(key)) continue;
    const texts = [key, ...key.querySelectorAll('*')].filter((el) => drawn(el)
      && [...el.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim()));
    if (!texts.length && key.querySelector('svg')) {
      out.push({ what: key.className + ' (icon)', ratio: ratio(key), need: 3 });
      continue;
    }
    for (const el of texts) {
      const cs = getComputedStyle(el); const size = parseFloat(cs.fontSize); const bold = parseInt(cs.fontWeight, 10) >= 700;
      out.push({ what: key.className + ' "' + el.textContent.trim().slice(0, 20) + '"', ratio: ratio(el),
                 need: size >= 24 || (size >= 18.66 && bold) ? 3 : 4.5 });
    }
  }
  return out;
}"""


@pytest.mark.parametrize("size", PHONES)
def test_what_play_holds_is_unlit_but_read_at_the_plans_contrast(browser, size):
    """The review's observation 36 (the locked stage's steps greyed to
    2.89:1), not again: in Play every key it holds, a step to undo among
    them, reads at 4.5:1 (3:1 for an icon), in place and a thumb."""
    with Served(harder_rig()) as s:
        page = phone_page(browser, s, size)
        p = page.page
        agent_client.ask(s.url, "POST", "/live/move", {"processor": "delay", "direction": "up"})
        expect(p.locator(".desk-undo")).to_have_class(re.compile(r"\bheld\b"))
        expect(p.locator(".desk-unit .desk-more.held").first).to_be_visible()
        got = p.evaluate(CONTRAST)
        whats = " ".join(r["what"] for r in got)
        for part in ("desk-undo", "desk-more", "desk-remove", "desk-rack-add"):
            assert part in whats, (part, whats)
        low = [r for r in got if r["ratio"] < r["need"]]
        assert low == [], low
        assert_fits(p, "Play")
        agent_client.ask(s.url, "POST", "/live/move", {"processor": "delay", "direction": "down"})
        page.close()


@pytest.mark.parametrize("size", PHONES)
def test_the_rack_is_as_tall_as_the_rig_loaded_needs_and_the_mix_follows_it(browser, size):
    """The stand-in's busiest tab has three plugins: three places, the
    frame three units tall, no blank plate before the mix. Nine (the harder
    stand-in): eight, the ninth scrolled to inside the frame."""
    with Served() as s:
        page = phone_page(browser, s, size)
        p = page.page
        frame = p.locator(".desk-rack-frame")
        expect(frame.locator("> .desk-unit")).to_have_count(3)
        expect(frame.locator("> .desk-unit.desk-blank")).to_have_count(0)
        assert frame.evaluate("e => e.clientHeight") == 3 * 128 + 2 * 8
        rack, mix = box(plate(p, "Rack")), box(plate(p, "Mix"))
        assert abs(mix["y"] - (rack["y"] + rack["height"] + 8)) <= 0.5, (rack, mix)
        assert_fits(p, "three units")
        page.close()
    if size[0] != 390:
        return
    with Served(harder_rig()) as s:
        page = phone_page(browser, s, size)
        p = page.page
        frame = p.locator(".desk-rack-frame")
        expect(frame.locator("> .desk-unit")).to_have_count(9)
        assert frame.evaluate("e => e.clientHeight") == 8 * 128 + 7 * 8
        assert frame.evaluate("e => e.scrollHeight > e.clientHeight")
        expect(p.locator(".desk-rack-count")).to_have_text("+1 more")
        page.close()


def pumped(p, check, timeout=10.0):
    """`until`, the page's events taken meanwhile (what `posts` hears)."""
    deadline = time.monotonic() + timeout
    while not check():
        assert time.monotonic() < deadline, "not within the time"
        p.wait_for_timeout(50)


TOUCH = [pytest.param((360, 780), id="360"), pytest.param((844, 390), id="844-sideways")]


def scrolled(p):
    return p.evaluate("() => scrollY + [...document.querySelectorAll('.desk-rack-frame, .desk-mix-frame')]"
                      ".reduce((n, e) => n + e.scrollTop, 0)")


def swiped(p, finger, locator, dx, dy, hold=0, at=(0.5, 0.5)):
    """`finger` swiped over `locator`, as `Finger.on`: how far the page and
    its frames scrolled meanwhile."""
    locator.evaluate("e => e.scrollIntoView({block: 'center', inline: 'center'})")
    p.wait_for_timeout(200)
    before = scrolled(p)
    b = locator.bounding_box()
    finger.swipe(b["x"] + b["width"] * at[0], b["y"] + b["height"] * at[1], dx, dy, hold=hold)
    return scrolled(p) - before


@pytest.mark.parametrize("size", TOUCH)
def test_a_swipe_that_reaches_the_rack_frames_end_goes_on_to_scroll_the_page(browser, size):
    """Nine units in eight places: the frame scrolls inside itself. A swipe
    over it scrolls it to its end; the next, the frame at its end, scrolls
    the page, each way. A frame that kept a swipe's end to itself held the
    page still under the whole rack, 1080 px of it, taller than the screen."""
    with Served(harder_rig()) as s:
        page = phone_page(browser, s, size)
        p = page.page
        finger = Finger(p)
        frame = p.locator(".desk-rack-frame")
        room = frame.evaluate("e => e.scrollHeight - e.clientHeight")
        assert room > 0
        # Its top just under the band, the page with room each way.
        p.evaluate("""() => { const f = document.querySelector('.desk-rack-frame');
          const band = document.querySelector('.desk-line').getBoundingClientRect().bottom;
          scrollBy(0, f.getBoundingClientRect().top - band - 60); }""")
        p.wait_for_timeout(200)
        x = size[0] / 2
        y = min(frame.bounding_box()["y"] + 200, size[1] - 20)
        for dy, end in ((-(room + 120), room), (room + 120, 0)):
            finger.swipe(x, y, 0, dy)
            assert frame.evaluate("e => e.scrollTop") == end
            before = p.evaluate("scrollY")
            finger.swipe(x, y, 0, dy // abs(dy) * 100)
            moved = p.evaluate("scrollY") - before
            assert (moved > 40) if dy < 0 else (moved < -40), (dy, moved)
            assert frame.evaluate("e => e.scrollTop") == end
            p.evaluate(f"() => scrollBy(0, {-moved})")
            p.wait_for_timeout(200)
        page.close()


@pytest.mark.parametrize("size", TOUCH)
def test_a_swipe_over_a_dial_or_master_scrolls_the_page_and_turns_nothing_and_a_finger_across_turns_it(browser, size):
    """The review's blocker: a thumb swiping up through the rack in Play,
    landing on Drive, changed it mid-song. Now a swipe up or down over a
    dial (a little sideways drift too) scrolls the page and sends nothing;
    a finger going across turns it, right for up, and holds the page still.
    Master likewise: the browser's own range jumped to where a finger
    landed, so a swipe through it set the master; now only a finger going
    across moves it."""
    with Served() as s:
        page = phone_page(browser, s, size)
        p = page.page
        sent = posts(p, "/live/parameter")
        finger = Finger(p)
        dial = p.locator('.desk-unit[data-slot="0"] .desk-dial-pair:nth-child(1) .desk-dial')
        was = dial.get_attribute("aria-valuenow")
        assert swiped(p, finger, dial, 0, -150) > 40
        assert swiped(p, finger, dial, 6, 150) < -40
        p.wait_for_timeout(300)
        expect(dial).to_have_attribute("aria-valuenow", was)
        assert sent == []
        assert swiped(p, finger, dial, 80, 0) == 0
        pumped(p, lambda: sent)
        assert int(dial.get_attribute("aria-valuenow")) > int(was)
        up = dial.get_attribute("aria-valuenow")
        assert swiped(p, finger, dial, -80, 4) == 0
        expect(dial).not_to_have_attribute("aria-valuenow", up)
        assert int(dial.get_attribute("aria-valuenow")) < int(up)
        master = p.locator(".desk-master input[type=range]")
        level = master.input_value()
        sent.clear()
        assert swiped(p, finger, master, 0, -120, at=(0.3, 0.5)) != 0
        assert swiped(p, finger, master, 5, -120, at=(0.7, 0.5)) != 0
        p.wait_for_timeout(300)
        assert master.input_value() == level and sent == []
        assert swiped(p, finger, master, -60, 0) == 0
        pumped(p, lambda: sent)
        assert float(master.input_value()) < float(level)
        page.close()


@pytest.mark.parametrize("size", TOUCH)
def test_a_swipe_over_a_fader_scrolls_and_its_cap_or_a_hold_takes_it(browser, size):
    """A swipe that starts on a mix fader away from its cap scrolls the page
    and sends nothing; in Play it says nothing either. Held there a moment,
    the fader is the finger's, the cap moving with it from where it was;
    from the cap it is the finger's at once."""
    with Served() as s:
        page = phone_page(browser, s, size, edit=True)
        p = page.page
        sent = posts(p, "/live/parameter")
        finger = Finger(p)
        lane, level = fader(p, "board"), well(p, "board")
        expect(level).not_to_have_value("—")
        was = level.input_value()
        # The mix is the page's foot: a finger drawn down scrolls it back up.
        assert swiped(p, finger, lane, 0, 150, at=(0.5, 0.92)) < -40
        assert swiped(p, finger, lane, 3, 150, at=(0.5, 0.92)) < -40
        p.wait_for_timeout(300)
        assert sent == [] and level.input_value() == was
        assert swiped(p, finger, lane, 0, -40, hold=400, at=(0.5, 0.92)) == 0
        pumped(p, lambda: sent)
        expect(level).not_to_have_value(was)
        sent.clear()
        now = level.input_value()
        assert swiped(p, finger, lane.locator(".desk-fader-cap"), 0, 30) == 0
        pumped(p, lambda: sent)
        expect(level).not_to_have_value(now)
        p.locator(".desk-play").click()
        expect(p.locator(".desk-play")).to_have_class(re.compile(r"\blit\b"))
        sent.clear()
        said = p.locator(".desk-msg-text").text_content()
        assert swiped(p, finger, lane, 0, 150, at=(0.5, 0.92)) < -40
        p.wait_for_timeout(300)
        assert sent == [] and p.locator(".desk-msg-text").text_content() == said
        page.close()


@pytest.mark.parametrize("size", TOUCH)
def test_a_swipe_over_a_units_handle_scrolls_and_a_hold_picks_the_unit_up(browser, size):
    """A swipe that starts on a unit's handle scrolls and moves nothing; held
    a moment first, the unit is picked up and dropped a place down."""
    with Served(harder_rig()) as s:
        page = phone_page(browser, s, size, edit=True)
        p = page.page
        finger = Finger(p)
        chain = plugins(s)
        handle = p.locator('.desk-unit[data-slot="0"] .desk-handle-left')
        assert swiped(p, finger, handle, 0, -150) > 40
        p.wait_for_timeout(300)
        assert plugins(s) == chain
        expect(p.locator(".desk-unit.lifted")).to_have_count(0)
        assert swiped(p, finger, handle, 0, 170, hold=400) == 0
        until(lambda: plugins(s) == [chain[1], chain[0], *chain[2:]])
        page.close()


@pytest.mark.parametrize("size", TOUCH)
def test_a_swipe_that_starts_on_a_cuff_scrolls_and_a_hold_takes_it(browser, size):
    """A cuff in Edit is a thumb square on the mix's lane: a swipe through
    the mix that starts on one scrolls the page and moves no fade. Held
    still a moment first, it is the finger's, as the fader's lane is."""
    with Served(save=True, pedals=True, rig_file=KEYS_FILE) as s:
        s.rig.add_track("keys")
        assign(s, {"control": "pedal", "blend": ["board", "keys"], "fades": {"board": [20, 80], "keys": [30, 100]}})
        page = phone_page(browser, s, size, edit=True)
        p = page.page
        finger = Finger(p)
        end = strip(p, "board").get_by_role("slider", name="board fade end")
        expect(end).to_be_visible()
        # The mix is the page's foot: a finger drawn down scrolls it back up.
        assert swiped(p, finger, end, 0, 150) < -40
        assert swiped(p, finger, end, 4, 150) < -40
        p.wait_for_timeout(500)
        assert fades(s, "board") == [20, 80]
        expect(end).not_to_have_class(re.compile(r"\bdragging\b"))
        assert swiped(p, finger, end, 0, 20, hold=400) == 0
        until(lambda: fades(s, "board") != [20, 80])
        after = fades(s, "board")
        assert after[0] == 20 and after[1] < 80, after
        page.close()


@pytest.mark.parametrize("size", [pytest.param((390, 844), id="390"), pytest.param((844, 390), id="844-sideways")])
def test_two_close_cuffs_can_be_brought_closer_by_a_finger(browser, size):
    """Cuffs at 40 and 60 % on the phone's lane are closer than a thumb and
    overlap. The end pressed above their midpoint, held, and drawn down
    takes the end down; the start pressed below it, held, and drawn up takes
    the start up: the pair narrowed, not widened, from either side."""
    with Served(save=True, pedals=True, rig_file=KEYS_FILE) as s:
        s.rig.add_track("keys")
        assign(s, {"control": "pedal", "blend": ["board", "keys"], "fades": {"board": [40, 60], "keys": [30, 100]}})
        page = phone_page(browser, s, size, edit=True)
        p = page.page
        finger = Finger(p)
        lane = strip(p, "board").locator(".desk-fader-cuffs")
        assert lane.evaluate("e => e.getBoundingClientRect().height") * 0.2 < 44
        end = strip(p, "board").get_by_role("slider", name="board fade end")
        start = strip(p, "board").get_by_role("slider", name="board fade start")
        expect(end).to_be_visible()
        step = round(lane.evaluate("e => e.getBoundingClientRect().height") * 0.05)
        swiped(p, finger, end, 0, step, hold=400)
        until(lambda: fades(s, "board") != [40, 60])
        after = fades(s, "board")
        assert after[0] == 40 and 50 < after[1] < 60, after
        swiped(p, finger, start, 0, -step, hold=400)
        until(lambda: fades(s, "board")[0] != 40)
        now = fades(s, "board")
        assert 40 < now[0] < now[1] == after[1], now
        page.close()


@pytest.mark.parametrize("size", [pytest.param((360, 780), id="360"), pytest.param((844, 390), id="844-sideways")])
def test_mute_is_in_the_band_and_works_with_the_panel_open(browser, size):
    """Mute, a safety control, is in the band beside Undo on a phone: in
    sight and pressable with the panel open over everything else, a thumb
    each way, muting and unmuting."""
    with Served() as s:
        page = phone_page(browser, s, size)
        p = page.page
        p.locator('[data-opener="rig"]').click()
        expect(p.locator("#desk-panel")).to_be_visible()
        mute, band = p.locator(".desk-mute"), box(p.locator(".desk-line"))
        expect(mute).to_be_in_viewport()
        b = box(mute)
        assert b["width"] >= 44 and b["height"] >= 44
        assert band["x"] <= b["x"] and b["x"] + b["width"] <= band["x"] + band["width"] + 0.5
        assert band["y"] <= b["y"] and b["y"] + b["height"] <= band["y"] + band["height"] + 0.5
        assert mute.evaluate("e => e.closest('[inert]') === null")
        mute.click()
        expect(mute).to_have_attribute("aria-pressed", "true")
        expect(p.locator("#desk-panel")).to_be_visible()
        mute.click()
        expect(mute).to_have_attribute("aria-pressed", "false")
        page.close()


def lines_of(locator):
    return locator.evaluate("e => { const r = document.createRange(); r.selectNodeContents(e); "
                            "return new Set([...r.getClientRects()].map((x) => Math.round(x.top))).size; }")


@pytest.mark.parametrize("size", [pytest.param((360, 780), id="360"), pytest.param((430, 932), id="430"),
                                  pytest.param((844, 390), id="844-sideways")])
def test_the_panel_spans_the_window_its_keys_one_row_sideways_and_a_rigs_keys_beside_its_name(browser, size):
    """Sideways the panel spans the window and its seven tabs and Close are
    one row, each a thumb; at 360 two even rows of four, no label wrapped.
    A rig's row has Switch and Delete beside its name where they fit (430,
    sideways); at 360 the name has its own line and its word and both keys
    go together under it."""
    width, height = size
    s = lib_served(library=fixture_library)
    try:
        page = phone_page(browser, s, size, edit=True)
        p = page.page
        p.locator('[data-opener="rig"]').click()
        panel = p.locator("#desk-panel")
        expect(panel).to_be_visible()
        at = box(panel)
        assert abs(at["x"] - 8) <= 0.5 and abs(at["width"] - (width - 16)) <= 0.5, at
        keys = [p.locator(f'.desk-panel-tab[data-tab="{t}"]') for t in LIBRARY_TABS] + [p.locator(".desk-panel-close")]
        boxes = [box(k) for k in keys]
        rows = sorted({round(b["y"]) for b in boxes})
        assert len(rows) == (1 if width > 800 else 2), rows
        for k, b in zip(keys, boxes):
            assert b["width"] >= 44 and b["height"] >= 44, b
            assert lines_of(k) == 1, k
        if len(rows) == 2:
            assert [sum(1 for b in boxes if round(b["y"]) == r) for r in rows] == [4, 4]
        expect(p.locator(".desk-lib-item[data-rig]").first).to_be_visible()
        for row in p.locator(".desk-lib-item[data-rig]").all()[:3]:
            name, word = box(row.locator(".desk-lib-name")), box(row.locator(".desk-lib-word"))
            go, gone = (box(k) for k in row.locator(".desk-lib-key").all()[:2])
            mid = lambda b: b["y"] + b["height"] / 2  # noqa: E731
            assert abs(mid(go) - mid(gone)) <= 0.5 and abs(mid(word) - mid(go)) <= 0.5
            if width >= 430:
                assert abs(mid(name) - mid(go)) <= 12, (name, go)
            else:
                assert name["y"] + name["height"] <= word["y"] + 0.5, (name, word)
        assert_fits(p, "the rigs")
        page.close()
    finally:
        s.__exit__(None, None, None)


def test_the_panel_holds_the_page_still_and_closing_brings_its_opener_into_sight(browser):
    """Open, the panel keeps a wheel or a swipe over it from scrolling the
    page under it, and its own scroll stops at its ends; closed, the key
    that opened it is in sight below the band, the page scrolled to it if
    it had gone."""
    s = lib_served(library=fixture_library)
    try:
        page = phone_page(browser, s, (390, 844), edit=True)
        p = page.page
        finger = Finger(p)
        add = p.locator(".desk-rack-add")
        add.evaluate("e => e.scrollIntoView({block: 'center'})")
        p.wait_for_timeout(200)
        y = p.evaluate("scrollY")
        add.click()
        head = p.locator("#desk-panel .desk-panel-head")
        expect(head).to_be_visible()
        assert p.evaluate("document.documentElement.classList.contains('desk-still')")
        assert p.locator("#desk-panel .desk-panel-scroll").evaluate("e => getComputedStyle(e).overscrollBehaviorY") == "contain"
        b = box(head)
        p.mouse.move(b["x"] + 20, b["y"] + 20)
        p.mouse.wheel(0, 400)
        p.wait_for_timeout(300)
        finger.swipe(b["x"] + 20, b["y"] + b["height"] - 4, 0, -200)
        content = box(p.locator("#desk-panel .desk-panel-scroll"))
        finger.swipe(content["x"] + 20, content["y"] + content["height"] - 20, 0, -400)
        finger.swipe(content["x"] + 20, content["y"] + content["height"] - 20, 0, -400)
        assert p.evaluate("scrollY") == y
        p.evaluate("() => window.scrollTo(0, 0)")
        expect(add).not_to_be_in_viewport()
        p.locator(".desk-panel-close").click()
        expect(p.locator("#desk-panel")).to_be_hidden()
        assert not p.evaluate("document.documentElement.classList.contains('desk-still')")
        expect(add).to_be_in_viewport()
        band = box(p.locator(".desk-line"))
        assert box(add)["y"] >= band["y"] + band["height"]
        page.close()
    finally:
        s.__exit__(None, None, None)


def still(p):
    return p.evaluate("document.documentElement.classList.contains('desk-still')")


def test_the_page_is_let_go_however_the_panel_closes(browser):
    """The page held still under the panel is let go whenever the panel
    closes, not only by Close: a plugin's panel open, the rig switched (a
    new run, which closes it); open again, Play (which closes it too). Each
    time the root's lock is gone and a finger scrolls the page again. On a
    phone Mode is under the panel and inert, so Play is pressed here by the
    key's own click(), standing in for any way Play comes."""
    with Served() as s:
        page = phone_page(browser, s, (390, 844), edit=True)
        p = page.page
        finger = Finger(p)
        unit = p.locator('.desk-unit[data-slot="0"]')
        name = unit.get_attribute("data-unit")
        panel = p.locator("#desk-panel")

        def open_it():
            unit.locator(".desk-more").click()
            expect(panel).to_be_visible()
            expect(p.locator(".desk-panel-name")).to_have_text(name)
            assert still(p)
            y = p.evaluate("scrollY")
            finger.swipe(195, 300, 0, -150)
            assert p.evaluate("scrollY") == y

        def let_go():
            expect(panel).to_be_hidden()
            assert not still(p)
            p.evaluate("() => window.scrollTo(0, 0)")
            p.wait_for_timeout(200)
            finger.swipe(195, 500, 0, -150)
            assert p.evaluate("scrollY") > 40

        open_it()
        agent_client.ask(s.url, "POST", "/rig/down", {})
        agent_client.ask(s.url, "POST", "/rig/up", {"config_name": "electric_board", "rig": True})
        let_go()
        expect(unit.locator(".desk-more")).to_be_visible()
        open_it()
        p.locator(".desk-play").evaluate("e => e.click()")
        expect(p.locator(".desk-play")).to_have_class(re.compile(r"\blit\b"))
        let_go()
        page.close()


@pytest.mark.parametrize("width", [390, 844])
def test_a_phones_browser_lays_the_desk_out_at_the_screens_width_from_the_first(browser, width):
    """A phone's browser widens its layout to fit what overflows it: the
    laptop's desk, drawn once at 1280 px, made `innerWidth` 1280 and kept the
    desk the laptop's. Loaded fresh, the desk is stacked and the window the
    screen's width."""
    with Served() as s:
        page = PhonePage(browser, s.url + "/#desk", width, 390 if width > 800 else 844)
        p = page.page
        expect(p.locator(".desk-rig-word")).to_have_text(re.compile(r"^Up "))
        p.wait_for_timeout(1500)
        expect(p.locator(".desk-screen")).to_have_class(STACKED)
        assert p.evaluate("[innerWidth, document.scrollingElement.scrollWidth]") == [width, width]
        page.close()


# --------------------------------------------------------------------------- #
# Nothing moves
# --------------------------------------------------------------------------- #

# The desk's parts in the laptop's walk (but the Mute plate, not drawn on a
# phone, its Mute in the band), and the phone's own: the band, the Rig
# plate's keys, Next and Record, the rack's head, tabs, frame and its `n`
# places, and the Mix plate's frame, count and first two strips' faders and
# More.
def phone_controls(n):
    """The laptop walk's parts as a phone has them: no Mute plate (Mute is in
    the band), no clock on the line (its words have the room; Messages has
    the time), and Master's fader the box a finger presses, as the range in
    it takes no pointer there (`deskRangeAcross`), and the range itself,
    measured but not hit-tested (`PASS_THROUGH`), so it cannot move inside
    an unchanged box unseen."""
    return {
        **{name: sel for name, sel in DESK.items() if name not in ("Mute plate", "message time")},
        "master fader": ".desk-master .volume-desk",
        "master slider": '.desk-master input[type="range"]',
        "band": ".desk-line",
        "Start or Stop": ".desk-power", "Save": ".desk-save",
        "Next": ".desk-next", "Back": ".desk-back", "Record": ".desk-rec", "take state": ".desk-rec-state", "tuner well": ".desk-tuner-well",
        "rack head": ".desk-rack-head", "rack tabs": ".desk-rack-tabs", "Add": ".desk-rack-add", "rack count": ".desk-rack-count",
        "rack frame": ".desk-rack-frame",
        **{f"place {i}": f'.desk-unit[data-slot="{i}"]' for i in range(n)},
        "mix frame": ".desk-mix-frame", "mix count": ".desk-mix-count",
    }


# The phone's parts a finger passes through to the box around them.
PASS_THROUGH = ["master slider"]

STRIPS = {f"{part} {i}": f".desk-mix-frame > .desk-strip:nth-child({i}) {sel}"
          for i in (1, 2) for part, sel in (("fader", ".desk-fader"), ("More", ".desk-strip-more"))}
# Each of six strips' places, a channel's or a blank's.
SIX_STRIPS = {f"strip {i}": f".desk-mix-frame > .desk-strip:nth-child({i})" for i in range(1, 7)}
FIRST_UNIT = {f"first unit's {part}": f'.desk-unit[data-slot="0"] {sel}'
              for part, sel in (("handle", ".desk-handle-left"), ("More", ".desk-more"), ("Remove", ".desk-remove"),
                                ("pedal", ".desk-pedal"), ("light", ".desk-light"), ("name", ".desk-unit-name"))}


def back_states(s):
    """Back's states of `song_states` (pressed from song 3, and held at the
    first song), each from a setlist played at song 3 and back to none
    after: the walk's other states are walked with no setlist, as before."""
    def played(enter):
        def go(p):
            s.save.keep_setlist(("friday-crown", 2))
            expect(p.locator(".desk-song-count")).to_have_text("3 / 12 · friday-crown")
            enter(p)
        return go

    def none(p):
        s.save.keep_setlist(None)
        expect(p.locator(".desk-song-count")).to_have_text("No setlist")

    return {name: (played(enter), none) for name, (enter, _) in song_states(s).items() if "Back" in name}


@pytest.mark.parametrize("size", PHONES)
def test_nothing_moves_on_the_stacked_desk_in_any_state(browser, size):
    """REAL-RIG.md section 3 on a phone: the laptop walk's states (muted, a
    problem and two, a plugin off, a question, a rig switching, the engine
    down, the amp exited, Sushi not answering, the agent silent, Play and
    Edit, a press Play holds; a start refused is walked with the rig down,
    below), and Back's (a song changed by Back, Back held at the first
    song: a setlist played for each and left after, so the rest are walked
    with none, as before) over the
    harder stand-in, every part where it was and the size it was.
    `assert_holds`, strict but for one opt-out by name: the page is taller
    than the window, so a press scrolls it to what it presses, and the
    window is put back before each measurement (`restore_scroll`); the
    page's scroll size is compared all the same."""
    # A checkout to play a setlist from (`save`): a song's switch leaves
    # the stand-in's chains as they are, so the harder rig stays loaded.
    with Served(harder_rig(), save=True) as s:
        checkout(s)
        page = phone_page(browser, s, size)
        p = page.page
        states = {**muted(), **problems(s, 1), **problems(s, 2), **plugin_off(s), **question(), **switching(s),
                  "the engine down": engine_down(s), **amp_exited(s), **sushi_silent(s),
                  **agent_silent(), **modes(), **play_held(s), **back_states(s)}
        controls = {**phone_controls(8), **STRIPS, **FIRST_UNIT}
        hold = assert_holds(p, controls, states, restore_scroll=True, pass_through=PASS_THROUGH)
        assert hold.never_seen == [] and set(hold.seen) == {*states, *(f"after {name}" for name in states)}
        page.close()


@pytest.mark.parametrize("size", PHONES)
def test_nothing_moves_through_the_rig_down_and_up_recording_a_song_a_message_and_an_arm(browser, size):
    """Six channels (seven tabs in rows, six strips) and three plugins: the
    rig taken down and brought back (its tabs' rows, the mix's six strips
    and the rack's three units' height kept while none is loaded), a plugin
    added in Edit past that height (it scrolls in the frame; the mix stays),
    recording and no recorder, Next and Back pressed, Back held at the
    first song and no setlist, a message
    arriving, Stop armed, a start refused and Start pressed again once it
    starts, and Play and Edit. `assert_holds`, the same
    opt-out as above."""
    s = setlist_served(record=True, library=fixture_library)
    try:
        s.save.keep_setlist(("friday-crown", 2))
        for name in FOUR_MORE:
            s.rig.add_track(name)
        page = phone_page(browser, s, size)
        p = page.page
        expect(p.locator(".desk-rack .desk-tab")).to_have_count(7)
        expect(p.locator(".desk-rec-state")).to_have_text(re.compile(r"^Ready · take 0\d$"))
        expect(p.locator(".desk-mix-frame > .desk-strip:not(.desk-strip-blank)")).to_have_count(6)
        expect(p.locator(".desk-rack-frame > .desk-unit")).to_have_count(3)

        def added_in_edit():
            def enter(p):
                p.locator(".desk-edit").click()
                p.locator(".desk-edit").click()
                expect(p.locator(".desk-edit")).to_have_class(re.compile(r"\blit\b"))
                status, answer = agent_client.ask(s.url, "POST", "/live/add",
                                                  {"track": "board", "uri": MDA_DELAY, "name": "echo", "after": "delay"})
                assert status == 200 and answer["ok"], answer
                expect(p.locator(".desk-rack-frame > .desk-unit")).to_have_count(4)
                frame = p.locator(".desk-rack-frame")
                assert frame.evaluate("e => e.scrollHeight > e.clientHeight")

            def leave(p):
                status, answer = agent_client.ask(s.url, "POST", "/live/remove", {"processor": "echo"})
                assert status == 200 and answer["ok"], answer
                expect(p.locator(".desk-rack-frame > .desk-unit")).to_have_count(3)
                p.locator(".desk-play").click()
                expect(p.locator(".desk-play")).to_have_class(re.compile(r"\blit\b"))
            return {"a plugin added in Edit": (enter, leave)}

        def down_and_up():
            def enter(p):
                agent_client.ask(s.url, "POST", "/rig/down", {})
                expect(p.locator(".desk-power")).to_have_class(re.compile(r"\bgo\b"))
                expect(p.locator(".desk-rack .desk-tab")).to_have_count(0)

            def leave(p):
                # Up as the walk found it: `up` follows only the setlist it
                # is asked for (none without), as the desk's Start now asks.
                agent_client.ask(s.url, "POST", "/rig/up", {"config_name": "electric_board", "rig": True,
                                                           "setlist": "friday-crown", "song": 2})
                expect(p.locator(".desk-power")).to_have_text("Stop")
                expect(p.locator(".desk-song-count")).to_have_text("3 / 12 · friday-crown")
                expect(p.locator(".desk-rack .desk-tab")).to_have_count(7)
            return {"the rig down": (enter, leave)}

        def stop_armed():
            def enter(p):
                p.locator(".desk-power").click()
                expect(p.locator(".desk-power")).to_have_text("Sure?")

            def leave(p):
                expect(p.locator(".desk-power")).to_have_text("Sure?", timeout=100)
                p.keyboard.press("Escape")
                expect(p.locator(".desk-power")).to_have_text("Stop")
            return {"Stop armed": (enter, leave)}

        # A start refused is the rig down too, so it is walked here, where
        # the rack's units are not watched (they go with the rig).
        states = {**down_and_up(), **start_refused(s), **added_in_edit(), **record_states(), **song_states(s),
                  **problems(s, 1), **stop_armed(), **modes()}
        hold = assert_holds(p, {**phone_controls(3), **SIX_STRIPS}, states, restore_scroll=True,
                            pass_through=PASS_THROUGH)
        assert hold.never_seen == [] and set(hold.seen) == {*states, *(f"after {name}" for name in states)}
        p.unroute_all(behavior="wait")
        page.close()
    finally:
        s.close()
