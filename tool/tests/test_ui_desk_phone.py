"""The desk on a phone (`#desk` stacked: the UI plan of 2 Dec 2026, its pull
request 13; the owner: "a phone always gets Option 1, stacked").

Three parts, as the other desk tests are laid out. First rig.js's decisions
for it (`R.desk*`), imported into a bare page and called: which widths are a
phone's, the rack's tabs and the panel's keys in rows, how many strips the
Mix plate shows, what is kept while no rig is loaded, and a cuff's grab a
thumb long. Then the screen in Chromium at four phone sizes (360, 390 and
430 px upright, 844 px sideways) against a real agent over the stand-in rig
(`ui_fake`): stacked in its order with the message line held at the top; no
sideways scrolling with rigs of one, four and six channels and long names;
every target a thumb (44 px) each way, on the screen and in everything that
opens over it; six channels' tabs in rows; the panel over the whole column;
and what Play holds read at the plan's contrast (the review's observation
36). Last, the rule the screen is built to (REAL-RIG.md section 3, "nothing
moves"): `assert_holds` walks the stacked desk through every state the plan
names at each phone size.

Not here: a real phone. Chromium's window stands in for one, so touch (a
finger's press and drag, and a vertical swipe inside the rack's frame), the
on-screen keyboard over a field, safe areas and notches, and pinch zoom are
not tried. The laptop's desk is held by the other desk tests, unchanged.
"""

from __future__ import annotations

import re

import pytest

pytest.importorskip("aiohttp")

from layout_hold import assert_holds  # noqa: E402
from test_ui import Page, blank, browser, expect, rigjs, served  # noqa: E402,F401
from test_ui_desk import (DESK, LONG_ARM_MS, agent_silent, engine_down, modes, muted, plugin_off,  # noqa: E402
                          problems, question, switching)
from test_ui_desk import held_in_play as play_held  # noqa: E402
from test_ui_desk_left import record_states, setlist_served, settled, song_states  # noqa: E402
from test_ui_desk_library import lib_served  # noqa: E402
from test_ui_desk_mix import LONG_CHANNEL  # noqa: E402
from test_ui_desk_rest import KEYS_FILE, assign  # noqa: E402
from ui_fake import LONG_NAME, Served, UiLifecycle, fixture_library, harder_rig  # noqa: E402

from sushi_rig import agent_client  # noqa: E402

# A phone upright, the narrowest in use and two common ones, and the
# largest held sideways: the widths the stacked desk is held at.
PHONES = [pytest.param((360, 780), id="360"), pytest.param((390, 844), id="390"),
          pytest.param((430, 932), id="430"), pytest.param((844, 390), id="844-sideways")]
LONG_RIG = "a_rig_with_a_very_long_name_on_a_phone"
# With board and vocal, six channels: the most the plan's rigs have.
FOUR_MORE = ("keys", LONG_CHANNEL, "drums", "bass")
STACKED = re.compile(r"\bdesk-stacked\b")


def phone_page(browser, s, size, edit=False):
    """`#desk` over `s` at `size`, drawn and stacked, with the visualiser off
    in this browser (as the desk's other tests have it), in Edit where
    asked, and Edit's first press and an armed key held long, so no test
    races the page's four seconds."""
    width, height = size
    page = Page(browser, s.url + "/#desk", width=width, height=height)
    p = page.page
    p.add_init_script(f"window.SUSHI_TEST_UNLOCK_MS = {LONG_ARM_MS}; window.SUSHI_TEST_ARM_MS = {LONG_ARM_MS};")
    p.evaluate("() => localStorage.setItem('sushi-rig.visualiser', JSON.stringify({ on: false }))")
    p.evaluate(f"() => localStorage.setItem('sushi-rig.locked', '{'off' if edit else 'on'}')")
    p.reload()
    expect(p.locator(".desk-screen")).to_have_class(STACKED)
    expect(p.locator(".desk-rig-word")).to_have_text(re.compile(r"^Up "))
    expect(p.locator(".desk-load-value")).to_have_text(re.compile(r"^\d+%$"))
    expect(p.locator(".desk-rack .desk-tab").first).to_have_text("board")
    return page


# What a finger presses, on the page or in anything open over it: every
# control a key, a field or a slider, and the parts the desk makes pressable
# itself (a unit's handle, a cuff, a fader).
TARGETS = ("button, a[href], input:not([type=hidden]), select, textarea, summary, [role=slider], [role=button], "
           "[role=tab], [role=switch], [role=checkbox], [tabindex], .desk-handle, .desk-cuff, .desk-fader")

# The page measured as a finger and an eye meet it: the document's scroll
# width against the window's; every target drawn that is under 44 px either
# way (half a pixel allowed for rounding); every part drawn that reaches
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
  for (const el of document.body.querySelectorAll(targets)) {
    if (!drawn(el)) continue;
    const r = el.getBoundingClientRect();
    if (r.width < 43.5 || r.height < 43.5) small.push([name(el), round(r.width), round(r.height)]);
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
    got = rigjs(blank, """
      return { max: R.DESK_PHONE_MAX, thumb: R.DESK_THUMB,
               phone: [320, 360, 390, 430, 844, 932].map(R.deskStacked),
               laptop: [933, 1024, 1280, 1920].map(R.deskStacked),
               none: [0, -1, null, undefined, NaN, '390'].map(R.deskStacked) };""")
    assert got == {"max": 932, "thumb": 44, "phone": [True] * 6, "laptop": [False] * 4, "none": [False] * 6}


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


# --------------------------------------------------------------------------- #
# The screen
# --------------------------------------------------------------------------- #

def plate(p, name):
    return p.locator(f'.desk-plate[aria-label="{name}"]')


@pytest.mark.parametrize("size", PHONES)
def test_a_phone_gets_the_desk_stacked_with_what_is_played_first(browser, size):
    """One column: Rig and Status across it, then Load and Master, Mute and
    Mode; then Song (its Next on the first screen), Tuner and Record; the
    rack; the mix. The message line and Undo held at the top of the screen
    wherever the page is scrolled. Sideways the column is no wider than
    600 px, in the middle."""
    width, height = size
    with Served(harder_rig()) as s:
        page = phone_page(browser, s, size)
        p = page.page
        top = {name: box(plate(p, name)) for name in ("Rig", "Status", "Load", "Master", "Mute", "Mode",
                                                       "Song", "Tuner", "Record", "Rack", "Mix")}
        rows = [["Rig"], ["Status"], ["Load", "Master"], ["Mute", "Mode"], ["Song"], ["Tuner"], ["Record"], ["Rack"],
                ["Mix"]]
        for row in rows:
            assert len({round(top[name]["y"]) for name in row}) == 1, row
        ys = [top[row[0]]["y"] for row in rows]
        assert ys == sorted(ys) and len(set(ys)) == len(ys), ys
        for a, b in zip(rows, rows[1:]):
            assert top[a[0]]["y"] + top[a[0]]["height"] <= top[b[0]]["y"] + 0.5, (a, b)
        assert top["Load"]["x"] < top["Master"]["x"] and top["Mute"]["x"] < top["Mode"]["x"]
        column = box(p.locator(".desk-screen"))
        assert column["width"] == min(width, 600), column
        assert abs(column["x"] - (width - column["width"]) / 2) <= 0.5, column
        for name in ("Rig", "Status", "Song", "Tuner", "Record", "Rack", "Mix"):
            assert abs(top[name]["width"] - (column["width"] - 16)) <= 0.5, (name, top[name])
        # Next on the first screen upright.
        if height > width:
            next_key = box(p.locator(".desk-next"))
            assert next_key["y"] + next_key["height"] <= height, next_key
        # The line and Undo where they are at the top, scrolled to the end too.
        line, undo = box(p.locator(".desk-msg")), box(p.locator(".desk-undo"))
        assert line["y"] >= 0 and undo["y"] + undo["height"] <= 64 + 0.5
        p.evaluate("() => window.scrollTo(0, document.scrollingElement.scrollHeight)")
        expect(p.locator(".desk-msg")).to_be_in_viewport()
        assert box(p.locator(".desk-msg")) == line and box(p.locator(".desk-undo")) == undo
        assert p.evaluate("() => scrollY") > 0
        page.close()


def test_a_window_wider_than_a_phone_gets_the_laptops_desk_and_slash_is_as_it_was(browser):
    """At 933 px and up the desk is the laptop's, 1280 px across, none of
    the phone's columns set; and `/` on a phone opens what it opened."""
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
        page = Page(browser, s.url + "/", width=390, height=844)
        expect(page.page.locator(".desk-screen")).to_have_count(0)
        page.close()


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
    upright), all inside the rack's head; the long channel's name cut with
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
            if width < 500:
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


# --------------------------------------------------------------------------- #
# Nothing moves
# --------------------------------------------------------------------------- #

# The desk's parts in the laptop's walk, and the phone's own: the Rig
# plate's keys, Next and Record, the rack's head, tabs, frame and places,
# and the Mix plate's frame, count and first two strips' faders and More.
PHONE = {
    **DESK,
    "Start or Stop": ".desk-power", "Save": ".desk-save",
    "Next": ".desk-next", "Record": ".desk-rec", "take state": ".desk-rec-state", "tuner well": ".desk-tuner-well",
    "rack head": ".desk-rack-head", "rack tabs": ".desk-rack-tabs", "Add": ".desk-rack-add", "rack count": ".desk-rack-count",
    "rack frame": ".desk-rack-frame",
    **{f"place {i}": f'.desk-unit[data-slot="{i}"]' for i in range(8)},
    "mix frame": ".desk-mix-frame", "mix count": ".desk-mix-count",
}
STRIPS = {f"{part} {i}": f".desk-mix-frame > .desk-strip:nth-child({i}) {sel}"
          for i in (1, 2) for part, sel in (("fader", ".desk-fader"), ("More", ".desk-strip-more"))}
FIRST_UNIT = {f"first unit's {part}": f'.desk-unit[data-slot="0"] {sel}'
              for part, sel in (("handle", ".desk-handle-left"), ("More", ".desk-more"), ("Remove", ".desk-remove"),
                                ("pedal", ".desk-pedal"), ("light", ".desk-light"), ("name", ".desk-unit-name"))}


@pytest.mark.parametrize("size", PHONES)
def test_nothing_moves_on_the_stacked_desk_in_any_state(browser, size):
    """REAL-RIG.md section 3 on a phone: the laptop walk's states (muted, a
    problem and two, a plugin off, a question, a rig switching, the engine
    down, the agent silent, Play and Edit, a press Play holds) over the
    harder stand-in, every part where it was and the size it was.
    `assert_holds`, strict but for one opt-out by name: the page is taller
    than the window, so a press scrolls it to what it presses, and the
    window is put back before each measurement (`restore_scroll`); the
    page's scroll size is compared all the same."""
    with Served(harder_rig()) as s:
        page = phone_page(browser, s, size)
        p = page.page
        states = {**muted(), **problems(s, 1), **problems(s, 2), **plugin_off(s), **question(), **switching(s),
                  "the engine down": engine_down(s), **agent_silent(), **modes(), **play_held(s)}
        controls = {**PHONE, **STRIPS, **FIRST_UNIT}
        hold = assert_holds(p, controls, states, restore_scroll=True)
        assert hold.never_seen == [] and set(hold.seen) == {*states, *(f"after {name}" for name in states)}
        page.close()


@pytest.mark.parametrize("size", PHONES)
def test_nothing_moves_through_the_rig_down_and_up_recording_a_song_a_message_and_an_arm(browser, size):
    """Six channels (seven tabs in rows): the rig taken down and brought back
    (its tabs' rows and the mix's columns kept while none is loaded),
    recording and no recorder, Next pressed and no setlist, a message
    arriving, Stop armed, and Play and Edit. `assert_holds`, the same
    opt-out as above."""
    s = setlist_served(record=True)
    try:
        s.save.keep_setlist(("friday-crown", 2))
        for name in FOUR_MORE:
            s.rig.add_track(name)
        page = phone_page(browser, s, size)
        p = page.page
        expect(p.locator(".desk-rack .desk-tab")).to_have_count(7)
        expect(p.locator(".desk-rec-state")).to_have_text(re.compile(r"^Ready · take 0\d$"))

        def down_and_up():
            def enter(p):
                agent_client.ask(s.url, "POST", "/rig/down", {})
                expect(p.locator(".desk-power")).to_have_class(re.compile(r"\bgo\b"))
                expect(p.locator(".desk-rack .desk-tab")).to_have_count(0)

            def leave(p):
                agent_client.ask(s.url, "POST", "/rig/up", {"config_name": "electric_board", "rig": True})
                expect(p.locator(".desk-power")).to_have_text("Stop")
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

        states = {**down_and_up(), **record_states(), **song_states(s), **problems(s, 1), **stop_armed(), **modes()}
        hold = assert_holds(p, PHONE, states, restore_scroll=True)
        assert hold.never_seen == [] and set(hold.seen) == {*states, *(f"after {name}" for name in states)}
        p.unroute_all(behavior="wait")
        page.close()
    finally:
        s.close()
