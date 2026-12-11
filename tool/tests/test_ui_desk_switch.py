"""The switch (the UI plan of 2 Dec 2026, its pull request 14): the desk is
the page, and the old screens are gone.

Two parts, as the desk's other tests are laid out. First rig.js's rule for
the old screens' addresses (`R.deskAddress`), imported into a bare page and
called. Then the page in Chromium against a real agent over the stand-in
rig (`ui_fake`): `/` opens the desk at every width, the laptop's above
`DESK_PHONE_MAX` and stacked at it and below, where up to 640 px opened the
stage; the old addresses (`#stage`, `#rack`, `#new-rig`) open it too and are
put back to `/`, `#new-rig` with New rig's form on the Rigs tab (in Edit;
only the tab in Play); an old address reached from the desk does the same
and closes nothing it does not mean to; and nothing of the old screens is
drawn at any of them.

Not here: a real phone, or a phone that installed the page before this,
whose home-screen icon opens `/#stage` until its browser reads the new
manifest (`test_ui_install.py` holds what the agent serves for it: the
manifest's start, no service worker, nothing kept).
"""

from __future__ import annotations

import re

import pytest

pytest.importorskip("aiohttp")

from test_ui import Page, blank, browser, expect, rigjs, served  # noqa: E402,F401
from test_ui_desk import LONG_ARM_MS  # noqa: E402
from test_ui_desk_phone import STACKED, PhonePage  # noqa: E402
from ui_fake import Served  # noqa: E402

# What the old screens drew, by their frames' classes: none is on the page.
OLD_FRAMES = ".rack-screen, .stage-screen, .new-rig-screen"


# --------------------------------------------------------------------------- #
# rig.js: the rule
# --------------------------------------------------------------------------- #

def test_an_old_screens_address_is_the_desk_keeping_what_it_meant(blank):
    got = rigjs(blank, """return ['#stage', '#rack', '#new-rig', '#desk', '', '#elsewhere', null, undefined, 7]
      .map((h) => R.deskAddress(h));""")
    assert got[:3] == [{"open": None}, {"open": None}, {"open": "newrig"}]
    # Not an old screen's: left as it is.
    assert got[3:] == [None] * 6
    assert rigjs(blank, "return R.OLD_ADDRESSES;") == {"#stage": None, "#rack": None, "#new-rig": "newrig"}


# --------------------------------------------------------------------------- #
# The page
# --------------------------------------------------------------------------- #

def drawn(p, stacked):
    expect(p.locator(".desk-rig-word")).to_have_text(re.compile(r"^Up "))
    if stacked:
        expect(p.locator(".desk-screen")).to_have_class(STACKED)
    else:
        expect(p.locator(".desk-screen")).not_to_have_class(STACKED)
    expect(p.locator(OLD_FRAMES)).to_have_count(0)
    assert p.evaluate("document.documentElement.classList.contains('on-desk')")


@pytest.mark.parametrize("size, stacked", [((1280, 800), False), ((933, 800), False), ((932, 800), True),
                                           ((640, 900), True), ((390, 844), True), ((360, 780), True)])
def test_the_page_is_the_desk_at_every_width(browser, served, size, stacked):  # noqa: F811
    """`/`: the laptop's desk above 932 px, the phone's stacked at 932 and
    below, where up to 640 px opened the stage and wider the rack. A phone's
    browser (mobile, touch) at the phone's sizes, as an installed phone
    opens it."""
    width, height = size
    page = (PhonePage(browser, served.url + "/", width, height) if width <= 640
            else Page(browser, served.url + "/", width=width, height=height))
    p = page.page
    drawn(p, stacked)
    assert p.evaluate("location.hash") == ""
    page.close()


@pytest.mark.parametrize("address", ["#stage", "#rack", "#desk"])
@pytest.mark.parametrize("size", [(1280, 800), (390, 844)])
def test_an_old_address_opens_the_desk_and_is_put_back_to_the_pages_own(browser, served, address, size):  # noqa: F811
    """`/#stage` (an installed phone's start until now) and `/#rack` open the
    desk, the address put back to `/` so a reload or Back does not act on
    it again; `#desk` is the desk's own and stays. The panel is not opened:
    neither meant one."""
    width, height = size
    page = (PhonePage(browser, served.url + "/" + address, width, height) if width < 640
            else Page(browser, served.url + "/" + address, width=width, height=height))
    p = page.page
    drawn(p, width <= 932)
    assert p.evaluate("location.hash") == ("#desk" if address == "#desk" else "")
    assert p.evaluate("location.pathname") == "/"
    expect(p.locator("#desk-panel")).to_be_hidden()
    page.close()


def rigs_tab(p):
    return p.locator('.desk-panel-tab[data-tab="rigs"]')


def desk_at(browser, s, address, edit):
    page = Page(browser, s.url + "/#desk", width=1280, height=800)
    p = page.page
    p.add_init_script(f"window.SUSHI_TEST_UNLOCK_MS = {LONG_ARM_MS};")
    p.evaluate("() => localStorage.setItem('sushi-rig.visualiser', JSON.stringify({ on: false }))")
    p.evaluate(f"() => localStorage.setItem('sushi-rig.locked', '{'off' if edit else 'on'}')")
    # Loaded afresh at the address, not reached from the desk by its hash.
    p.goto("about:blank")
    p.goto(s.url + "/" + address)
    expect(p.locator(".desk-rig-word")).to_have_text(re.compile(r"^Up "))
    return page


@pytest.mark.parametrize("edit", [True, False], ids=["edit", "play"])
def test_the_new_rig_address_opens_the_rigs_tab_with_new_rigs_form_in_edit(browser, served, edit):  # noqa: F811
    """`#new-rig`, the New rig screen, and the guide's way back to it: the
    desk's Rigs tab, with New rig's form open in Edit, as its key opens it;
    in Play, which holds making a rig, the tab and not the form. The address
    is put back to `/`, and a reload opens the desk as it is."""
    page = desk_at(browser, served, "#new-rig", edit)
    p = page.page
    expect(p.locator("#desk-panel")).to_be_visible()
    expect(rigs_tab(p)).to_have_attribute("aria-selected", "true")
    newrig = p.locator("#desk-panel .desk-newrig")
    key = p.locator('#desk-panel [data-key="r:newrig"]')
    if edit:
        expect(newrig).to_be_visible()
        expect(key).to_have_text("Close form")
        expect(p.locator('#desk-panel input[name="new-rig-name"]')).to_be_visible()
    else:
        expect(newrig).to_be_hidden()
        expect(key).to_have_attribute("aria-disabled", "true")
    assert p.evaluate("location.hash") == ""
    p.reload()
    expect(p.locator(".desk-rig-word")).to_have_text(re.compile(r"^Up "))
    expect(p.locator("#desk-panel")).to_be_hidden()
    expect(p.locator(OLD_FRAMES)).to_have_count(0)
    page.close()


def test_an_old_address_reached_from_the_desk_keeps_it_as_it_is(browser, served):  # noqa: F811
    """A link to `#stage` or `#rack` followed on the desk (the guide's way
    back, an old bookmark): the desk stays, its panel and mode as they were,
    the address put back. `#new-rig` opens the Rigs tab and New rig's form."""
    page = desk_at(browser, served, "#desk", edit=True)
    p = page.page
    expect(p.locator(".desk-edit")).to_have_class(re.compile(r"\blit\b"))
    p.locator(".desk-unit .desk-more").first.click()
    expect(p.locator("#desk-panel")).to_be_visible()
    name = p.locator(".desk-panel-name").inner_text()
    for address in ("#stage", "#rack"):
        p.evaluate(f"() => {{ location.hash = '{address}'; }}")
        p.wait_for_function("() => location.hash === ''")
        expect(p.locator(".desk-panel-name")).to_have_text(name)
        expect(p.locator(".desk-edit")).to_have_class(re.compile(r"\blit\b"))
        expect(p.locator(OLD_FRAMES)).to_have_count(0)
    p.evaluate("() => { location.hash = '#new-rig'; }")
    p.wait_for_function("() => location.hash === ''")
    expect(rigs_tab(p)).to_have_attribute("aria-selected", "true")
    expect(p.locator("#desk-panel .desk-newrig")).to_be_visible()
    page.close()


def test_an_old_address_followed_from_the_desk_leaves_no_second_entry_for_back(browser, served):  # noqa: F811
    """The review of #318 (N4): `#rack`, `#stage` or `#new-rig` reached on
    the desk at `/` (a link followed, or typed) does what it means and is
    put back to `/` with no second `/` entry after the first, so one Back
    press leaves the page, as it would have before the link."""
    for address in ("#rack", "#stage", "#new-rig"):
        page = desk_at(browser, served, "", edit=True)
        p = page.page
        assert p.evaluate("() => location.hash") == ""
        p.evaluate(f"() => {{ location.hash = '{address}'; }}")
        p.wait_for_function("() => location.hash === ''")
        if address == "#new-rig":
            expect(rigs_tab(p)).to_have_attribute("aria-selected", "true")
            expect(p.locator("#desk-panel .desk-newrig")).to_be_visible()
        expect(p.locator(OLD_FRAMES)).to_have_count(0)
        p.go_back()
        p.wait_for_function("() => location.href === 'about:blank'")
        page.close()


def test_the_installed_start_opens_the_desk_on_a_phone(browser):
    """The manifest's start (`/`), on a phone's browser at 390x844, with the
    rig up: the stacked desk, every plate drawn, nothing of the stage."""
    with Served() as s:
        page = PhonePage(browser, s.url + "/", 390, 844)
        p = page.page
        drawn(p, True)
        for plate in ("Rig", "Status", "Load", "Master", "Mode", "Tuner", "Song", "Record", "Rack", "Mix"):
            expect(p.locator(f'.desk-plate[aria-label="{plate}"]')).to_have_count(1)
        page.close()
