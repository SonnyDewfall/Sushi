"""Skins (the UI plan's pull request 16): a skin is a stylesheet chosen per
browser, after style.css. Rack, the default and for now the only one, is
skins/rack.css: the palette and the desk's paint (test_ui_tokens.py holds
the palette to it). The choice is `sushi-rig.skin` in the browser's storage,
read by skin.js before the body is drawn.

First the files as text: the page links the skin after style.css and runs
skin.js before its modules. Then Chromium against a real agent over
`ui_fake.py`: the skin linked and drawn, by default, for a choice of Rack,
and for a choice the page does not know or storage that refuses, which are
Rack too. That moving the paint into the skin changed no pixel was checked
once, by screenshots and every element's computed style before and after
(MANIFEST.md), and is not something a test here holds; the desk's layout
tests hold where everything is.
"""

from __future__ import annotations

import pytest

pytest.importorskip("aiohttp")

from sushi_rig.ui import UI_DIR  # noqa: E402

from test_ui import browser, call, expect, served, ui_agent  # noqa: E402,F401
from ui_fake import UiRig  # noqa: E402

GROUND = "rgb(15, 16, 18)"  # --ground, #0F1012
PANEL = "rgb(20, 21, 25)"  # --panel, #141519: a plate's face


def test_the_page_links_the_skin_after_style_css_and_chooses_before_its_scripts():
    page = (UI_DIR / "index.html").read_text(encoding="utf-8")
    style = page.index('<link rel="stylesheet" href="/ui/style.css">')
    skin = page.index('<link rel="stylesheet" id="skin" href="/ui/skins/rack.css">')
    choose = page.index('<script src="/ui/skin.js"></script>')
    first_module = page.index('<script type="module"')
    assert style < skin < choose < first_module < page.index("<body>")


def test_the_skin_and_its_choice_are_served():
    agent = ui_agent(live=UiRig())
    for path, kinds, file in (("/ui/skins/rack.css", ("text/css",), UI_DIR / "skins" / "rack.css"),
                              ("/ui/skin.js", ("application/javascript", "text/javascript"), UI_DIR / "skin.js")):
        status, kind, body = call(agent, "GET", path)
        assert status == 200 and kind in kinds, (path, kind)
        assert body == file.read_bytes(), path


def drawn(browser, served, stored=None, refuse=False):  # noqa: F811
    """The desk in a fresh browser with `stored` as its choice (none if
    None), or its storage refusing every read where `refuse`; what skin.js
    said, the sheets loaded, and the ground and a plate's face as drawn."""
    context = browser.new_context(viewport={"width": 1280, "height": 800})
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    if refuse:
        page.add_init_script("""Object.defineProperty(window, 'localStorage', {
          get() { throw new DOMException('The storage is refused (test).', 'SecurityError'); } });""")
    elif stored is not None:
        page.add_init_script(f"try {{ localStorage.setItem('sushi-rig.skin', {stored!r}); }} catch (e) {{}}")
    page.goto(served.url + "/#desk")
    expect(page.locator(".desk-plate").first).to_be_visible()
    got = page.evaluate("""() => ({
      skin: document.documentElement.dataset.skin,
      sheets: [...document.styleSheets].map((s) => [new URL(s.href).pathname, s.cssRules.length > 0]),
      ground: getComputedStyle(document.body).backgroundColor,
      plate: getComputedStyle(document.querySelector('.desk-plate')).backgroundColor,
    })""")
    context.close()
    return got, errors


@pytest.mark.parametrize("stored", [None, "rack"], ids=["none", "rack"])
def test_the_desk_is_drawn_in_the_rack_skin_by_default_and_when_chosen(browser, served, stored):  # noqa: F811
    got, errors = drawn(browser, served, stored)
    assert got["skin"] == "rack"
    assert got["sheets"] == [["/ui/style.css", True], ["/ui/skins/rack.css", True]]
    assert (got["ground"], got["plate"]) == (GROUND, PANEL)
    assert errors == []


@pytest.mark.parametrize("stored", ["glass", "", "Rack", "../style"])
def test_a_skin_the_page_does_not_know_is_rack(browser, served, stored):  # noqa: F811
    """A choice stored by a later page (a skin since removed), a typo, or
    anything else: Rack, linked and drawn, and nothing thrown."""
    got, errors = drawn(browser, served, stored)
    assert got["skin"] == "rack"
    assert got["sheets"] == [["/ui/style.css", True], ["/ui/skins/rack.css", True]]
    assert (got["ground"], got["plate"]) == (GROUND, PANEL)
    assert errors == []


def test_storage_that_refuses_is_rack_too(browser, served):  # noqa: F811
    """A private window's storage can throw on a read: the skin is Rack and
    the page draws (each of the page's reads of storage is wrapped)."""
    got, errors = drawn(browser, served, refuse=True)
    assert got["skin"] == "rack"
    assert got["sheets"] == [["/ui/style.css", True], ["/ui/skins/rack.css", True]]
    assert (got["ground"], got["plate"]) == (GROUND, PANEL)
    assert errors == []
