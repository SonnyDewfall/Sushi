"""The Help links on the page (#167), and the guide they open.

Two layers, as test_ui.py has them: rig.js's `helpLink` imported into a bare
page, each of its links then fetched from the agent and its heading looked
for; then every guide page at a phone's width in Chromium against a real
agent over `ui_fake.py`'s fake rig, serving the checkout's own docs/guide/.
The rack's and the stage's Help links went with those screens at the
switch (the UI plan's pull request 14); the desk's Help tab and its way
back are test_ui_desk_tabs.py's.

What stands in for what: the rig is `ui_fake.UiRig`; the phone is
Chromium at 390 by 844. Nothing here is a real phone or the rig.
"""

from __future__ import annotations

import pytest

pytest.importorskip("aiohttp")

from test_ui import Watched, blank, browser, expect, rigjs, served  # noqa: E402,F401

PHONE = {"width": 390, "height": 844}


def ids_of(page, url):
    """The ids on the page at `url`, fetched by the browser itself."""
    return page.evaluate("""async (url) => {
      const r = await fetch(url); const text = await r.text();
      const doc = new DOMParser().parseFromString(text, 'text/html');
      return {status: r.status, ids: [...doc.querySelectorAll('[id]')].map((e) => e.id)};
    }""", url)


# --------------------------------------------------------------------------- #
# The decisions, pure (rig.js), and each link against the served guide
# --------------------------------------------------------------------------- #

def test_each_help_link_names_a_page_and_heading_the_served_guide_has(blank, served):
    out = rigjs(blank, """
      const keys = Object.keys(R.HELP);
      return {keys, links: Object.fromEntries(keys.map((k) => [k, R.helpLink(k, 'stage')])),
        rack: R.helpLink('record', 'rack'), newrig: R.helpLink('newRig', 'newrig'), none: R.helpLink('record', 'other'),
        unknown: R.helpLink('nothing', 'stage')};""")
    assert out["links"]["guide"] == {"href": "/help/?from=stage", "label": "Help", "aria": "Help: the user guide"}
    assert out["links"]["stage"] == {"href": "/help/playing-live?from=stage", "label": "Help", "aria": "Help: playing live"}
    assert out["links"]["record"]["href"] == "/help/recording?from=stage"
    assert out["links"]["loadChannel"]["href"] == "/help/channel-from-another-rig?from=stage"
    assert out["links"]["setlists"] == {"href": "/help/setlists?from=stage", "label": "About setlists",
                                        "aria": "About setlists, in the user guide"}
    assert out["links"]["takes"] == {"href": "/help/recording?from=stage#find-your-takes", "label": "About takes",
                                     "aria": "About takes, in the user guide"}
    assert out["rack"]["href"] == "/help/recording?from=rack"
    assert out["newrig"]["href"] == "/help/building-a-rig?from=new-rig#make-a-new-rig"
    assert out["none"]["href"] == "/help/recording", "a screen the guide cannot go back to is not carried"
    assert out["unknown"] is None
    for key, link in out["links"].items():
        path, _, anchor = link["href"].partition("#")
        said = ids_of(blank, path)
        assert said["status"] == 200, (key, link)
        if anchor:
            assert anchor in said["ids"], f"{key}: {path} has no heading #{anchor}"


# --------------------------------------------------------------------------- #
# The screens
# --------------------------------------------------------------------------- #


def test_every_guide_page_fits_a_phones_width(browser, served):
    page = Watched(browser, served, "/help/?from=stage", **PHONE)
    p = page.page
    hrefs = p.locator("main.guide table a").evaluate_all("(els) => els.map((e) => e.getAttribute('href'))")
    assert len(hrefs) >= 10, hrefs
    for href in ["/help/?from=stage", *hrefs]:
        p.goto(served.url + href)
        expect(p.locator("main.guide h1")).to_be_visible()
        wide = p.evaluate("() => document.documentElement.scrollWidth")
        assert wide <= PHONE["width"], f"{href} scrolls sideways: {wide}px"
    assert page.errors == []
    page.close()


