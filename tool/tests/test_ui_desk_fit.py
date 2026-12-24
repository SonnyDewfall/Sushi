"""The laptop rack's tabs on one line whatever the rig's channels (`#desk`;
the owner, 5 Dec 2026): six channels and Master need 720 px at 96 px a tab,
and the row has 509. Where they do not fit, each is narrower, as wide as
shares the row out, its name cut with all of it in its title, never under a
thumb; where they fit, 96 px as before.

Three parts, as the other desk tests are laid out. First rig.js's decision
(`R.deskTabWidth`), imported into a bare page and called. Then the rack in
Chromium at 1280x800 against a real agent over the harder stand-in
(`ui_fake`) with one to six channels, and nine: one line, nothing scrolling
sideways, every tab at least a thumb across and its whole name in its
title; and a rig loading with fewer channels laying them out again. Last,
`assert_holds` with its strict defaults, six channels, through Play and
Edit, a message, and the rig down and up.

Not here: the phone, whose tabs wrap into rows (test_ui_desk_phone.py, which
holds them unchanged); the real rig.
"""

from __future__ import annotations

import re

import pytest

pytest.importorskip("aiohttp")

from layout_hold import assert_holds  # noqa: E402
from test_ui import blank, browser, expect, rigjs, served  # noqa: E402,F401
from test_ui_desk import DESK, LONG_ARM_MS, desk_page, modes, problems  # noqa: E402
from test_ui_desk_mix import LONG_CHANNEL  # noqa: E402
from test_ui_desk_phone import FOUR_MORE  # noqa: E402
from ui_fake import Served, harder_rig  # noqa: E402

from sushi_rig import agent_client  # noqa: E402

ROW = 509  # the laptop rack's tab row at 1280 px, measured
THUMB = 44

# --------------------------------------------------------------------------- #
# rig.js: the decision
# --------------------------------------------------------------------------- #


def widths(page, counts, width=ROW):
    return rigjs(page, "return arg.counts.map((n) => R.deskTabWidth(n, arg.width));",
                 {"counts": counts, "width": width})


def test_tabs_that_fit_keep_96_px_and_those_that_do_not_share_the_row(blank):
    assert rigjs(blank, "return R.DESK_TAB_WIDE;") == 96
    # Tabs are channels and Master: two to four fit at 96 px; five (four
    # channels) are 512 px, three over; six to nine share it out, whole px.
    assert widths(blank, [1, 2, 3, 4, 5, 6, 7, 8, 9]) == [96, 96, 96, 96, 95, 78, 65, 56, 49]
    for n, w in zip(range(1, 10), widths(blank, list(range(1, 10)))):
        assert n * w + (n - 1) * 8 <= ROW, (n, w)
        assert w >= THUMB, (n, w)
    # Wider rows never make a tab wider than 96.
    assert widths(blank, [2, 7], width=2000) == [96, 96]


def test_past_what_fits_at_a_thumb_each_tab_is_a_thumb(blank):
    # Ten tabs would be 43 px: each is 44, 512 px, and the row scrolls in itself.
    assert widths(blank, [10, 12, 30]) == [THUMB, THUMB, THUMB]


def test_no_tabs_or_no_width_is_the_full_width(blank):
    got = rigjs(blank, """return [R.deskTabWidth(0, 509), R.deskTabWidth(null, 509), R.deskTabWidth(1.5, 509),
        R.deskTabWidth(7, 0), R.deskTabWidth(7, null), R.deskTabWidth(7, NaN), R.deskTabWidth(7, -5)];""")
    assert got == [96] * 7


def test_it_is_the_count_and_the_width_alone_and_kept_while_no_rig_is_loaded(blank):
    got = rigjs(blank, """return [R.deskTabWidth(7, 509), R.deskTabWidth(7, 509),
        R.deskKeptGrid(0, 65, () => R.deskTabWidth(0, 509)), R.deskKeptGrid(3, 65, () => R.deskTabWidth(3, 509)),
        R.deskKeptGrid(0, null, () => R.deskTabWidth(0, 509))];""")
    assert got == [65, 65, 65, 96, 96]


# --------------------------------------------------------------------------- #
# The tabs on the screen
# --------------------------------------------------------------------------- #

def channels_served(n):
    """The harder stand-in with `n` channels: board, vocal, then FOUR_MORE
    (the long one fourth) and as many more as asked."""
    s = Served(harder_rig())
    s.__enter__()
    if n == 1:
        s.rig.remove_track(None, "vocal")
    more = list(FOUR_MORE) + [f"extra{i}" for i in range(1, 8)]
    for name in more[:max(0, n - 2)]:
        s.rig.add_track(name)
    return s


def tab_boxes(p):
    return p.locator(".desk-rack .desk-tab").evaluate_all(
        "(ts) => ts.map((t) => { const b = t.getBoundingClientRect(); return [b.x, b.y, b.width, b.height]; })")


def row_of(p):
    return p.locator(".desk-rack-tabs").evaluate("""(r) => ({client: r.clientWidth, scroll: r.scrollWidth,
        box: (({x, y, width, height}) => ({x, y, width, height}))(r.getBoundingClientRect()),
        set: r.style.getPropertyValue('--desk-tab-w'),
        page: [document.documentElement.scrollWidth, innerWidth, scrollX]})""")


def on_one_line_inside(p, count):
    """Every tab on one line, inside the row, at least a thumb across, its
    whole name in its title (Master's "Master"), and the row and the page
    not scrolling sideways; the width each is, from `R.deskTabWidth`."""
    tabs = p.locator(".desk-rack .desk-tab")
    expect(tabs).to_have_count(count)
    row = row_of(p)
    assert row["client"] == ROW
    want = rigjs(p, "return R.deskTabWidth(arg.n, arg.w);", {"n": count, "w": row["client"]})
    got = tab_boxes(p)
    assert {round(b[1], 1) for b in got} == {round(got[0][1], 1)}, "one line"
    for b in got:
        assert b[2] == want and b[2] >= THUMB, b
        assert row["box"]["x"] <= b[0] and b[0] + b[2] <= row["box"]["x"] + row["box"]["width"] + 0.5, (b, row)
    assert row["scroll"] <= row["client"], "the row scrolls sideways"
    assert row["page"][0] <= row["page"][1] and row["page"][2] == 0, "the page scrolls sideways"
    for el in tabs.all():
        name = el.get_attribute("data-tab")
        assert el.get_attribute("title") == ("Master" if name == "master" else name)
        assert el.evaluate("(e) => getComputedStyle(e).textOverflow") == "ellipsis"
        assert el.evaluate("(e) => getComputedStyle(e).whiteSpace") == "nowrap"
    return want, row


@pytest.mark.parametrize("channels", [1, 2, 3])
def test_with_up_to_three_channels_the_tabs_are_as_they_were(browser, channels):
    s = channels_served(channels)
    try:
        page = desk_page(browser, s)
        p = page.page
        want, row = on_one_line_inside(p, channels + 1)
        assert want == 96 and row["set"] == ""
        assert [b[2] for b in tab_boxes(p)] == [96] * (channels + 1)
        assert [round(b[0] - row["box"]["x"]) for b in tab_boxes(p)] == [104 * i for i in range(channels + 1)]
        page.close()
    finally:
        s.close()


@pytest.mark.parametrize("channels", [4, 5])
def test_four_and_five_channels_which_ran_past_the_row_now_fit_it(browser, channels):
    """Four channels' five tabs were 3 px past the row, Master's edge cut;
    five's six put Master out of sight. Now each fits."""
    s = channels_served(channels)
    try:
        page = desk_page(browser, s)
        p = page.page
        want, row = on_one_line_inside(p, channels + 1)
        assert want == {4: 95, 5: 78}[channels] and row["set"] == str(want)
        expect(p.locator('.desk-tab[data-tab="master"]')).to_be_in_viewport(ratio=1)
        page.close()
    finally:
        s.close()


def test_six_channels_fit_the_row_each_tab_a_thumb_or_more_its_name_in_its_title(browser):
    s = channels_served(6)
    try:
        page = desk_page(browser, s)
        p = page.page
        want, row = on_one_line_inside(p, 7)
        assert want == 65
        long_tab = p.locator(f'.desk-tab[data-tab="{LONG_CHANNEL}"]')
        expect(long_tab).to_have_attribute("title", LONG_CHANNEL)
        assert long_tab.evaluate("(e) => e.scrollWidth > e.clientWidth"), "the long name is cut"
        for el in p.locator(".desk-rack .desk-tab").all():
            expect(el).to_be_in_viewport(ratio=1)
        # Each still opens its channel, Master too.
        for name in ("bass", "master", "board"):
            p.locator(f'.desk-tab[data-tab="{name}"]').click()
            expect(p.locator(f'.desk-tab[data-tab="{name}"]')).to_have_attribute("aria-selected", "true")
        assert [b[2] for b in tab_boxes(p)] == [65] * 7
        page.close()
    finally:
        s.close()


def test_past_what_fits_at_a_thumb_the_row_scrolls_in_itself_and_nothing_else_moves(browser):
    """Nine channels and Master, ten tabs: 44 px each, 512 px in 509. The row
    scrolls inside itself, as it did; the page does not, and Add, the count
    and the frame are where six channels have them."""
    parts = (".desk-rack-add", ".desk-rack-count", ".desk-rack-tabs", ".desk-rack-frame", ".desk-rack-head")
    at = {}
    for n in (6, 9):
        s = channels_served(n)
        try:
            page = desk_page(browser, s)
            p = page.page
            expect(p.locator(".desk-rack .desk-tab")).to_have_count(n + 1)
            at[n] = [p.locator(sel).bounding_box() for sel in parts]
            if n == 9:
                row = row_of(p)
                assert [b[2] for b in tab_boxes(p)] == [THUMB] * 10
                assert {round(b[1], 1) for b in tab_boxes(p)} == {round(tab_boxes(p)[0][1], 1)}, "one line"
                assert row["scroll"] == 10 * THUMB + 9 * 8 and row["client"] == ROW
                assert row["page"][0] <= row["page"][1] and row["page"][2] == 0
                # The last tab, taken by the keyboard, is brought into sight.
                p.locator('.desk-tab[data-tab="board"]').focus()
                p.keyboard.press("End")
                expect(p.locator('.desk-tab[data-tab="master"]')).to_be_focused()
                expect(p.locator('.desk-tab[data-tab="master"]')).to_be_in_viewport(ratio=1)
            page.close()
        finally:
            s.close()
    assert at[9] == at[6]


def test_a_rig_loading_with_fewer_channels_lays_its_tabs_out_again(browser):
    s = channels_served(6)
    try:
        page = desk_page(browser, s)
        p = page.page
        assert on_one_line_inside(p, 7)[0] == 65
        agent_client.ask(s.url, "POST", "/rig/down", {})
        expect(p.locator(".desk-rack .desk-tab")).to_have_count(0)
        for name in FOUR_MORE:
            s.rig.remove_track(None, name)
        agent_client.ask(s.url, "POST", "/rig/up", {"config_name": "electric_board", "rig": True})
        want, row = on_one_line_inside(p, 3)
        assert want == 96 and row["set"] == ""
        page.close()
    finally:
        s.close()


# --------------------------------------------------------------------------- #
# Nothing moves
# --------------------------------------------------------------------------- #

SEVEN = ("board", "vocal", "keys", LONG_CHANNEL, "drums", "bass", "master")
RACK_HEAD = {"rack head": ".desk-rack-head", "rack tabs": ".desk-rack-tabs", "Add": ".desk-rack-add",
             "rack count": ".desk-rack-count", "rack frame": ".desk-rack-frame",
             **{f"place {i}": f'.desk-unit[data-slot="{i}"]' for i in range(3)}}
TABS = {f"{t} tab": f'.desk-tab[data-tab="{t}"]' for t in SEVEN}


def rig_down_and_up(s):
    def enter(p):
        agent_client.ask(s.url, "POST", "/rig/down", {})
        expect(p.locator(".desk-power")).to_have_class(re.compile(r"\bgo\b"))
        expect(p.locator(".desk-rack .desk-tab")).to_have_count(0)

    def leave(p):
        agent_client.ask(s.url, "POST", "/rig/up", {"config_name": "electric_board", "rig": True})
        expect(p.locator(".desk-power")).to_have_text("Stop")
        expect(p.locator(".desk-rack .desk-tab")).to_have_count(7)
    return {"the rig down": (enter, leave)}


@pytest.mark.usefixtures("desk_skin")
def test_nothing_moves_with_six_channels_through_play_and_edit_a_message_and_the_rig_down_and_up(browser):
    """Six channels, seven narrowed tabs. Play and Edit (Edit's first press,
    and both) and a message coming: every tab and the desk's parts where
    they were. The rig taken down and brought back: the tabs go with it, so
    that walk watches the row, Add, the count and the frame, and once it is
    back every tab is where it was and the size it was."""
    s = channels_served(6)
    try:
        page = desk_page(browser, s, unlock_ms=LONG_ARM_MS)
        p = page.page
        expect(p.locator(".desk-rack .desk-tab")).to_have_count(7)
        rest = tab_boxes(p)
        assert [b[2] for b in rest] == [65] * 7
        states = {**modes(), **problems(s, 1)}
        hold = assert_holds(p, {**DESK, **RACK_HEAD, **TABS}, states)
        assert hold.never_seen == [] and set(hold.seen) == {*states, *(f"after {name}" for name in states)}
        down = rig_down_and_up(s)
        hold = assert_holds(p, {**DESK, **RACK_HEAD}, down)
        assert hold.never_seen == [] and set(hold.seen) == {*down, *(f"after {name}" for name in down)}
        assert tab_boxes(p) == rest
        assert row_of(p)["set"] == "65"
        page.close()
    finally:
        s.close()
