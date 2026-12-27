"""Skins (the UI plan's pull requests 16 and 17): a skin is a stylesheet
chosen per browser, after style.css. Rack, the default, is skins/rack.css:
the palette and the desk's paint (test_ui_tokens.py holds the palette to
it). Glass (skins/glass.css) is laid over Rack, for a laptop's width only,
over a photo of the sea bundled beside it (skins/sea/). The choice is
`sushi-rig.skin` in the browser's storage, read by skin.js before the body
is drawn, and made in Help.

First the files as text: the page links the skin after style.css and runs
skin.js before its modules. Then Chromium against a real agent over
`ui_fake.py`: the skin linked and drawn, by default, for a choice of Rack,
and for a choice the page does not know or storage that refuses, which are
Rack too. Then Glass: drawn where chosen, from the first paint, on a
laptop's width and never on a phone's or as narrow a window, the choice in
Help, and skin.js's list and width agreeing with rig.js's; and the set-up
screens (#408) in Glass, over test_ui_setup.py's agent and capture: painted
Glass's own, every word at its contrast as drawn, and their controls in the
focus ring's check. That moving the paint into the skin changed no pixel
was checked once, by screenshots and every element's computed style before
and after (MANIFEST.md; the set-up screens' paint, moved later, by their
computed styles: changes/), and is not something a test here holds; the desk's layout tests hold where everything
is, and those marked so (conftest.py, `desk_skin`) hold it in each skin.
"""

from __future__ import annotations

import pytest

pytest.importorskip("aiohttp")

from sushi_rig.ui import UI_DIR  # noqa: E402

import hashlib  # noqa: E402
import math  # noqa: E402
import re  # noqa: E402
import struct  # noqa: E402
import time  # noqa: E402
import zlib  # noqa: E402

from sushi_rig import agent_client  # noqa: E402
from test_ui import Page, blank, browser, call, expect, rigjs, served, ui_agent  # noqa: E402,F401
from test_ui_desk_panel import delay_root  # noqa: E402
from ui_fake import Served, UiRig  # noqa: E402

from test_ui_desk import desk_page  # noqa: E402
from test_ui_setup import SAID, SETUP, checked, pick, setup_served  # noqa: E402,F401
from test_ui_setup_layout import each_state  # noqa: E402
from test_ui_tokens import canonical, declared, sheet  # noqa: E402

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
                              ("/ui/skins/glass.css", ("text/css",), UI_DIR / "skins" / "glass.css"),
                              ("/ui/skins/sea/sea.jpg", ("image/jpeg",), UI_DIR / "skins" / "sea" / "sea.jpg"),
                              ("/ui/skin.js", ("application/javascript", "text/javascript"), UI_DIR / "skin.js")):
        status, kind, body = call(agent, "GET", path)
        assert status == 200 and kind in kinds, (path, kind)
        assert body == file.read_bytes(), path


def drawn(browser, served, stored=None, refuse=False, size=(1280, 800)):  # noqa: F811
    """The desk in a fresh browser `size` wide and high with `stored` as its
    choice (none if None), or its storage refusing every read where
    `refuse`; what skin.js said, the sheets loaded, the ground and a plate's
    face as drawn (Glass's are gradients, `*_image`), and whether the desk
    is stacked."""
    context = browser.new_context(viewport={"width": size[0], "height": size[1]})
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
      ground_image: getComputedStyle(document.documentElement).backgroundImage,
      plate_image: getComputedStyle(document.querySelector('.desk-plate')).backgroundImage,
      stacked: !!document.querySelector('.desk-screen.desk-stacked'),
    })""")
    context.close()
    return got, errors


@pytest.mark.parametrize("stored", [None, "rack"], ids=["none", "rack"])
def test_the_desk_is_drawn_in_the_rack_skin_by_default_and_when_chosen(browser, served, stored):  # noqa: F811
    got, errors = drawn(browser, served, stored)
    assert got["skin"] == "rack"
    assert got["sheets"] == [["/ui/style.css", True], ["/ui/skins/rack.css", True]]
    assert (got["ground"], got["plate"]) == (GROUND, PANEL)
    assert (got["ground_image"], got["plate_image"]) == ("none", "none")
    assert errors == []


@pytest.mark.parametrize("stored", ["sea", "Glass", "", "Rack", "../style"])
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


# --------------------------------------------------------------------------- #
# Glass (the plan's pull request 17)

RACK_SHEETS = [["/ui/style.css", True], ["/ui/skins/rack.css", True]]
GLASS_SHEETS = RACK_SHEETS + [["/ui/skins/glass.css", True]]
CLEAR = "rgba(0, 0, 0, 0)"


def glass_drawn(got):
    """Glass's paint: the sea, its photo under a wash, on the page, under a
    body left clear, and a plate's face glass, a gradient over its tint."""
    return "linear-gradient" in got["ground_image"] and "/ui/skins/sea/sea.jpg" in got["ground_image"] \
        and got["ground"] == CLEAR and "linear-gradient" in got["plate_image"]


@pytest.mark.parametrize("size", [(1280, 800), (1440, 900), (933, 800)], ids=["1280", "1440", "933"])
def test_glass_is_drawn_over_rack_where_chosen_on_a_laptops_width(browser, served, size):  # noqa: F811
    got, errors = drawn(browser, served, "glass", size=size)
    assert got["skin"] == "glass" and not got["stacked"]
    assert got["sheets"] == GLASS_SHEETS
    assert glass_drawn(got), got
    assert errors == []


@pytest.mark.parametrize("size", [(390, 844), (932, 430), (900, 800)], ids=["390", "932", "900"])
def test_a_phone_or_a_window_as_narrow_is_rack_though_glass_is_chosen(browser, served, size):  # noqa: F811
    """The owner: "a phone always gets Option 1, stacked". Glass's link is
    there, its media unmet: Rack's ground and plates, stacked."""
    got, errors = drawn(browser, served, "glass", size=size)
    assert got["skin"] == "glass" and got["stacked"]
    assert (got["ground"], got["plate"]) == (GROUND, PANEL)
    assert (got["ground_image"], got["plate_image"]) == ("none", "none")
    assert errors == []


def test_glass_and_the_stacked_desk_agree_on_the_width_as_a_window_narrows_and_widens(browser, served):  # noqa: F811
    context = browser.new_context(viewport={"width": 1280, "height": 800})
    page = context.new_page()
    page.add_init_script("try { localStorage.setItem('sushi-rig.skin', 'glass'); } catch (e) {}")
    page.goto(served.url + "/#desk")
    plate = page.locator(".desk-plate").first
    expect(page.locator(".desk-screen")).not_to_have_class(re.compile(r"desk-stacked"))
    expect(plate).to_have_css("background-image", re.compile(r"linear-gradient"))
    for width, stacked in ((932, True), (933, False), (900, True), (1280, False)):
        page.set_viewport_size({"width": width, "height": 800})
        screen = expect(page.locator(".desk-screen"))
        (screen.to_have_class if stacked else screen.not_to_have_class)(re.compile(r"desk-stacked"))
        if stacked:
            expect(plate).to_have_css("background-image", "none")
            expect(plate).to_have_css("background-color", PANEL)
        else:
            expect(plate).to_have_css("background-image", re.compile(r"linear-gradient"))
    context.close()


def first_paint(browser, served, size, held_ms=1500):  # noqa: F811
    """The desk chosen Glass, opened `size` wide with Glass's sheet held
    back `held_ms`: when the page first painted, and when the sheet came
    (ms from the page's start)."""
    context = browser.new_context(viewport={"width": size[0], "height": size[1]})
    page = context.new_page()
    page.add_init_script("""try { localStorage.setItem('sushi-rig.skin', 'glass'); } catch (e) {}
      window.__painted = null;
      new PerformanceObserver((list) => { for (const e of list.getEntries())
        if (e.name === 'first-contentful-paint') window.__painted = e.startTime; }).observe({ type: 'paint', buffered: true });""")

    def held(route):
        time.sleep(held_ms / 1000)
        route.continue_()
    page.route("**/ui/skins/glass.css", held)
    page.goto(served.url + "/#desk")
    expect(page.locator(".desk-plate").first).to_be_visible()
    page.wait_for_function("() => window.__painted !== null && performance.getEntriesByName(location.origin + "
                           "'/ui/skins/glass.css').length > 0")
    got = page.evaluate("""() => ({ painted: window.__painted,
      came: performance.getEntriesByName(location.origin + '/ui/skins/glass.css')[0].responseEnd })""")
    context.close()
    return got


def test_glass_is_the_pages_from_its_first_paint_and_a_phone_never_waits_for_it(browser, served):  # noqa: F811
    """skin.js's promise: a browser's choice is the page's from its first
    paint, never Rack first. Glass's sheet held back 1.5 s holds the first
    paint on a laptop until it comes; on a phone, whose link's media is
    unmet, nothing waits for it."""
    laptop = first_paint(browser, served, (1280, 800))
    assert laptop["painted"] >= laptop["came"] - 1, laptop
    phone = first_paint(browser, served, (390, 844))
    assert phone["painted"] < phone["came"] - 500, phone


def test_skin_js_lists_rig_js_s_skins_and_its_laptop_is_the_desk_unstacked(browser, served):  # noqa: F811
    context = browser.new_context(viewport={"width": 1280, "height": 800})
    page = context.new_page()
    page.goto(served.url + "/#desk")
    expect(page.locator(".desk-plate").first).to_be_visible()
    out = page.evaluate("""async () => { const R = await import('/ui/rig.js');
      return [window.sushiSkin.skins, R.DESK_SKINS.map(([skin]) => skin), window.sushiSkin.laptop, R.deskPhoneQuery()]; }""")
    context.close()
    assert out[0] == out[1] == ["rack", "glass"]
    assert out[2] == f"not all and {out[3]}"


def test_the_skin_offered_in_help_is_rack_and_glass_on_a_laptop_and_none_stacked(blank):  # noqa: F811
    out = rigjs(blank, """return [R.deskSkinChoice('rack', false), R.deskSkinChoice('glass', false),
      R.deskSkinChoice('sea', false), R.deskSkinChoice(null, false), R.deskSkinChoice('glass', true)];""")
    rack, glass, unknown, none, stacked = out
    assert [k["label"] for k in rack] == ["Rack", "Glass"] and [k["skin"] for k in rack] == ["rack", "glass"]
    assert [k["checked"] for k in rack] == [True, False]
    assert [k["checked"] for k in glass] == [False, True]
    assert unknown == none == rack
    assert stacked is None
    assert all(k["title"].endswith(" Kept in this browser.") and len(k["title"]) > 60 for k in rack)
    assert "laptop" in rack[1]["title"] and "phone" in rack[1]["title"]


def help_opened(page):
    page.locator(".desk-msg").click()
    page.locator('.desk-panel-tab[data-tab="help"]').click()
    expect(page.locator('.desk-lib-tab[data-tab="help"]')).to_be_visible()
    return page.locator("#desk-panel .desk-lib-skin")


def test_help_chooses_the_skin_on_a_laptop_and_the_choice_is_kept_in_this_browser(browser, served):  # noqa: F811
    context = browser.new_context(viewport={"width": 1280, "height": 800})
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(served.url + "/#desk")
    plate = page.locator(".desk-plate").first
    expect(plate).to_be_visible()
    section = help_opened(page)
    expect(section.locator("h3")).to_have_text("Skin")
    keys = section.locator(".desk-skin-key")
    expect(keys).to_have_text(["Rack", "Glass"])
    expect(keys.nth(0)).to_have_attribute("aria-checked", "true")
    expect(keys.nth(1)).to_have_attribute("aria-checked", "false")
    for i in range(2):
        keys.nth(i).scroll_into_view_if_needed()
        box = keys.nth(i).bounding_box()
        assert box["height"] >= 44 and box["width"] >= 44
        assert keys.nth(i).get_attribute("role") == "radio"
    keys.nth(1).click()
    expect(page.locator("html")).to_have_attribute("data-skin", "glass")
    expect(keys.nth(1)).to_have_attribute("aria-checked", "true")
    expect(keys.nth(0)).to_have_attribute("aria-checked", "false")
    expect(plate).to_have_css("background-image", re.compile(r"linear-gradient"))
    assert page.evaluate("() => localStorage.getItem('sushi-rig.skin')") == "glass"
    # Kept: the next load is Glass from the start, linked by skin.js.
    page.reload()
    expect(plate).to_have_css("background-image", re.compile(r"linear-gradient"))
    assert page.evaluate("() => [...document.querySelectorAll('link[rel=stylesheet]')].map((l) => l.id || l.href)")[-2:] \
        == ["skin", "skin-glass"]
    section = help_opened(page)
    expect(keys.nth(1)).to_have_attribute("aria-checked", "true")
    keys.nth(0).scroll_into_view_if_needed()
    keys.nth(0).click()
    expect(page.locator("html")).to_have_attribute("data-skin", "rack")
    expect(page.locator("#skin-glass")).to_have_count(0)
    expect(plate).to_have_css("background-image", "none")
    expect(plate).to_have_css("background-color", PANEL)
    assert page.evaluate("() => localStorage.getItem('sushi-rig.skin')") == "rack"
    assert errors == []
    context.close()


def test_help_offers_no_skin_on_the_stacked_desk(browser, served):  # noqa: F811
    context = browser.new_context(viewport={"width": 390, "height": 844})
    page = context.new_page()
    page.goto(served.url + "/#desk")
    expect(page.locator(".desk-screen.desk-stacked")).to_be_visible()
    section = help_opened(page)
    expect(page.locator('.desk-lib-tab[data-tab="help"] .desk-lib-visualiser')).to_be_attached()
    expect(section).to_be_hidden()
    # Widened past a phone, the same Help offers it.
    page.set_viewport_size({"width": 1280, "height": 800})
    expect(page.locator(".desk-screen")).not_to_have_class(re.compile(r"desk-stacked"))
    expect(section).to_be_visible()
    context.close()


SEA = UI_DIR / "skins" / "sea"


def test_the_sea_is_the_photo_its_source_names():
    """Bundled, so the rig needs no internet (served with the skins, above):
    sea.jpg is the file SOURCE.txt describes, by its checksum, credited and
    licensed there, and small enough for a laptop's page."""
    source = (SEA / "SOURCE.txt").read_text(encoding="utf-8")
    named = re.search(r"^\s+sea\.jpg .*?sha256 ([0-9a-f]{64})$", source, re.M | re.S)
    assert named and hashlib.sha256((SEA / "sea.jpg").read_bytes()).hexdigest() == named.group(1)
    assert sorted(p.name for p in SEA.iterdir()) == ["SOURCE.txt", "sea.jpg"]
    assert "Unsplash License" in source and "https://unsplash.com/license" in source and "Angelo Pantazis" in source
    assert (SEA / "sea.jpg").stat().st_size < 150_000


@pytest.mark.parametrize("stored, size, fetched", [("glass", (1280, 800), True), ("glass", (390, 844), False),
                                                   ("rack", (1280, 800), False), (None, (1280, 800), False)],
                         ids=["glass-laptop", "glass-phone", "rack", "none"])
def test_the_sea_is_asked_for_only_where_glass_is_drawn(browser, served, stored, size, fetched):  # noqa: F811
    context = browser.new_context(viewport={"width": size[0], "height": size[1]})
    page = context.new_page()
    asked = []
    page.on("request", lambda r: asked.append(r.url))
    if stored:
        page.add_init_script(f"try {{ localStorage.setItem('sushi-rig.skin', {stored!r}); }} catch (e) {{}}")
    page.goto(served.url + "/#desk")
    expect(page.locator(".desk-plate").first).to_be_visible()
    if fetched:
        page.wait_for_function("() => performance.getEntriesByName(location.origin + '/ui/skins/sea/sea.jpg').length > 0")
    else:
        page.wait_for_timeout(1000)
    assert any(url.endswith("/ui/skins/sea/sea.jpg") for url in asked) == fetched
    context.close()


# --------------------------------------------------------------------------- #
# Glass's polish (review of #374): its lamps' words, its focus ring, and
# (conftest.py's `desk_skin`) its sheet seen applied, not only asked for.

def glass_page(browser, served, stored="glass", size=(1280, 800)):  # noqa: F811
    """The desk in a fresh browser with `stored` as its choice, its lamps read."""
    context = browser.new_context(viewport={"width": size[0], "height": size[1]})
    page = context.new_page()
    page.add_init_script(f"try {{ localStorage.setItem('sushi-rig.skin', {stored!r}); }} catch (e) {{}}")
    page.goto(served.url + "/#desk")
    expect(page.locator('.desk-lamp[data-state="ok"]').first).to_be_visible()
    expect(page.locator('.desk-lamp[data-state="off"]').first).to_be_visible()
    return context, page


def lamp_words(page):
    """Each lamp's state and its label's colour, as drawn."""
    return page.evaluate("""() => [...document.querySelectorAll('.desk-lamp')].map((l) =>
      [l.dataset.state, getComputedStyle(l.querySelector('.desk-lamp-label')).color])""")


def rgb(hex_colour):
    r, g, b = (int(hex_colour[i:i + 2], 16) for i in (1, 3, 5))
    return f"rgb({r}, {g}, {b})"


def glass_names():
    css = (UI_DIR / "skins" / "glass.css").read_text(encoding="utf-8")
    return dict(re.findall(r"(--[\w-]+)\s*:\s*([^;]+);", css))


def rack_names():
    css = (UI_DIR / "skins" / "rack.css").read_text(encoding="utf-8")
    return dict(re.findall(r"(--[\w-]+)\s*:\s*([^;]+);", css))


@pytest.mark.parametrize("stored", ["glass", "rack"])
def test_a_lamp_that_is_off_says_its_name_dimmer_than_one_that_is_on(browser, served, stored):  # noqa: F811
    """Glass lit every lamp's label as brightly as an "ok" lamp's (review of
    #374): an off lamp's is the lens's softer words, as Rack's is muted,
    dimmer than an "ok" lamp's. (Its dim words, which it was until #505's
    review, read at 3.0:1 as drawn.)"""
    context, page = glass_page(browser, served, stored)
    words = lamp_words(page)
    on = {colour for state, colour in words if state == "ok"}
    off = {colour for state, colour in words if state == "off"}
    assert len(on) == 1 and len(off) == 1 and on != off, words
    if stored == "glass":
        names = glass_names()
        assert (on, off) == ({rgb(names["--lens-text"])}, {rgb(names["--lens-text-soft"])}), words
        assert luminance(names["--lens-text-soft"]) < luminance(names["--lens-text"])
    context.close()


def luminance(hex_colour):
    channels = [int(hex_colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    high, low = sorted((luminance(a), luminance(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def band_names():
    """Glass's ring's bands, from the control outward, as `--glass-ring`
    names them in the rule that draws it outside a control."""
    css = re.sub(r"/\*.*?\*/", "", (UI_DIR / "skins" / "glass.css").read_text(encoding="utf-8"), flags=re.S)
    outside = [v for v in re.findall(r"--glass-ring\s*:\s*([^;]+);", css) if "inset" not in v]
    assert len(outside) == 1, outside
    return re.findall(r"var\((--[\w-]+)\)", outside[0])


def test_glass_s_focus_ring_is_3_to_1_against_the_named_colours():
    """The accent's amber was lost in a sun-lit key's glow (review of #374),
    and orchid alone in a coral one's (1.49). Glass's ring is three bands,
    white, orchid and near-black: against each colour it lights a key or a
    lamp with (sun, lime, aqua, coral), its glass's gel and lens and the
    sea, one band or another is 3:1 or more; and each band is 3:1 or more
    against the band beside it, so the orchid between reads on any ground.
    `test_glass_s_focus_ring_reads_at_3_to_1_on_whatever_it_lies_on` measures
    it on the page as drawn."""
    names = glass_names() | rack_names()
    bands = [names[name].strip() for name in band_names()]
    assert len(bands) == 3, bands
    grounds = ("--sun", "--sun-low", "--lime", "--lime-low", "--aqua", "--aqua-low", "--coral", "--coral-soft",
               "--lens-solid", "--sea")
    solid = {name: names[name].strip() for name in grounds}
    assert all(re.fullmatch(r"#[0-9A-F]{6}", colour) for colour in solid.values()), solid
    assert {name: [round(contrast(band, colour), 2) for band in bands] for name, colour in solid.items()
            if max(contrast(band, colour) for band in bands) < 3} == {}
    assert [round(contrast(a, b), 2) for a, b in zip(bands, bands[1:]) if contrast(a, b) < 3] == []


# A focus ring is drawn in the accent by an outline (the shorthand, or its
# colour), a border's colour or a box shadow; Glass draws each in orchid,
# under the same selector, so it wins as the later sheet.
ACCENT_RING = {
    "outline-color": r"outline(?:-color)?\s*:[^;]*var\(--accent\)",
    "border-color": r"border(?:-color)?\s*:[^;]*var\(--accent\)",
    "box-shadow": r"box-shadow\s*:[^;]*var\(--accent\)",
}


def rings(css, colour):
    """Each (selector, property) of a focus rule of `css` that draws its ring
    in `colour` (`ACCENT_RING`'s properties, the colour swapped in)."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    found = set()
    for block, body in re.findall(r"([^{}]+)\{([^}]*)\}", css):
        for prop, pattern in ACCENT_RING.items():
            if re.search(pattern.replace("--accent", colour), body):
                found |= {(sel.strip(), prop) for sel in block.split(",") if ":focus" in sel}
    return found


@pytest.mark.parametrize("css, ring", [
    (".a:focus-visible { outline: 2px solid var(--accent); }", (".a:focus-visible", "outline-color")),
    (".a:focus-visible { outline-color: var(--accent); }", (".a:focus-visible", "outline-color")),
    (".a:focus { border-color: var(--accent); }", (".a:focus", "border-color")),
    (".a:focus-visible { box-shadow: 0 0 0 2px var(--accent); }", (".a:focus-visible", "box-shadow")),
])
def test_what_counts_as_a_ring_in_the_accent(css, ring):
    assert rings(css, "--accent") == {ring}


def banded(css):
    """Each selector of a focus rule of `css` that rings in Glass's bands:
    its outline made transparent and `--glass-ring` set."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    return {sel.strip() for block, body in re.findall(r"([^{}]+)\{([^}]*)\}", css)
            if re.search(r"outline-color\s*:\s*transparent", body) and re.search(r"--glass-ring\s*:", body)
            for sel in block.split(",") if ":focus" in sel}


def test_glass_rings_in_its_bands_wherever_style_css_rings_in_the_accent():
    """Where style.css rings a control in the accent by an outline, Glass
    rings it in its three bands (its outline transparent); where by a
    field's border, the border is orchid."""
    style = (UI_DIR / "style.css").read_text(encoding="utf-8")
    glass = (UI_DIR / "skins" / "glass.css").read_text(encoding="utf-8")
    accent = rings(style, "--accent")
    outlined = {sel for sel, prop in accent if prop != "border-color"}
    bordered = {(sel, prop) for sel, prop in accent if prop == "border-color"}
    assert outlined and bordered
    assert sorted(outlined - banded(glass)) == []
    assert sorted(bordered - rings(glass, "--orchid")) == []


def test_a_level_typed_in_is_bordered_in_glass_s_ring(browser, served):  # noqa: F811
    """A strip's level, a value field, shows its focus by its border, in
    orchid in Glass (style.css's own rule for it is the more specific), and
    in the accent in Rack."""
    rack = dict(re.findall(r"(--[\w-]+)\s*:\s*([^;]+);", (UI_DIR / "skins" / "rack.css").read_text(encoding="utf-8")))
    for stored, name, names in (("glass", "--orchid", glass_names()), ("rack", "--accent", rack)):
        context, page = glass_page(browser, served, stored)
        level = page.locator(".desk-strip-db.value-field").first
        expect(level).to_be_visible()
        level.focus()
        border = level.evaluate("(e) => [document.activeElement === e, getComputedStyle(e).borderTopColor]")
        assert border == [True, rgb(names[name].strip())], (stored, border)
        context.close()


@pytest.mark.usefixtures("desk_skin")
def test_a_test_in_each_skin_is_a_browser_test_though_it_never_names_the_browser(request, served):  # noqa: F811
    """`desk_skin` depends on `browser`, so its tests are browser tests by
    their fixtures as collected (`request.node.fixturenames`), not only by
    each naming `browser` too (review of #389)."""
    assert "browser" in request.node.fixturenames
    page = request.getfixturevalue("browser").new_page(viewport={"width": 1280, "height": 800})
    page.goto(served.url + "/#desk")
    expect(page.locator('.desk-lamp[data-state="ok"]').first).to_be_visible()
    page.close()


def ring_layers(names, inset=False):
    """The bands as getComputedStyle writes them, from the control outward
    (inset: from its edge inward, the near-black at the edge)."""
    colours = [rgb(names[name].strip()) for name in band_names()]
    if inset:
        return ", ".join(f"{c} 0px 0px 0px {2 * i}px inset" for i, c in enumerate(reversed(colours), 1))
    return ", ".join(f"{c} 0px 0px 0px {2 * i}px" for i, c in enumerate(colours, 1))


def settled(locator):
    """Waits until `locator`'s own transitions are over. A key's shadow eases
    into each state it takes (style.css, 40 ms: lit as the page comes up,
    focused), and one read on the way is neither state."""
    locator.page.wait_for_function("(e) => e.getAnimations().length === 0", arg=locator.element_handle())


def test_a_sun_lit_key_s_focus_ring_is_glass_s_own(browser, served):  # noqa: F811
    """Drawn: Play, lit in the sun, focused from the keyboard, rings in
    Glass's three bands over its own shadows, its outline transparent; in
    Rack, in an outline in the accent."""
    rack = dict(re.findall(r"(--[\w-]+)\s*:\s*([^;]+);", (UI_DIR / "skins" / "rack.css").read_text(encoding="utf-8")))
    for stored in ("glass", "rack"):
        context, page = glass_page(browser, served, stored)
        play = page.locator(".desk-play.lit")
        expect(play).to_have_count(1)
        settled(play)  # lit as the page came up: its shadow eases in
        own = play.evaluate("(e) => getComputedStyle(e).boxShadow")
        page.keyboard.press("Shift")
        play.focus()
        settled(play)  # and again into the ring
        ring = play.evaluate("(e) => [e.matches(':focus-visible'), getComputedStyle(e).outlineStyle, "
                             "getComputedStyle(e).outlineColor, getComputedStyle(e).boxShadow]")
        if stored == "glass":
            names = glass_names() | rack
            assert own.startswith("rgba(0, 0, 0, 0) 0px 0px 0px 0px, "), own
            assert ring == [True, "solid", "rgba(0, 0, 0, 0)",
                            ring_layers(names) + own.removeprefix("rgba(0, 0, 0, 0) 0px 0px 0px 0px")], ring
        else:
            assert ring == [True, "solid", rgb(rack["--accent"].strip()), own], ring
        context.close()


# The ring as drawn on the desk (Glass, a laptop's width), over a rig with
# units, as test_ui_desk*.py draw it: the visualiser off, the lock off, and
# the page's transitions off, so a shadow read is the one it settles on.

class ScaledPage(Page):
    """`Page`, at `scale` device pixels to a CSS pixel."""

    def __init__(self, browser, url, width, height, scale):  # noqa: F811
        self.page = browser.new_page(viewport={"width": width, "height": height}, device_scale_factor=scale)
        self.errors = []
        self.page.on("pageerror", lambda error: self.errors.append(str(error)))
        self.page.goto(url)


def glass_desk(browser, s, width=1280, height=800, scale=1, units=("overdrive", "octave", "delay"),  # noqa: F811
               skin="glass"):
    page = ScaledPage(browser, s.url + "/#desk", width, height, scale)
    p = page.page
    p.evaluate(f"""() => {{ localStorage.setItem('sushi-rig.skin', {skin!r});
      localStorage.setItem('sushi-rig.visualiser', JSON.stringify({{ on: false }}));
      localStorage.setItem('sushi-rig.locked', 'off'); }}""")
    p.reload()
    expect(p.locator(".desk-rig-word")).to_have_text(re.compile(r"^Up "))
    if units:
        expect(p.locator(".desk-unit .desk-unit-name")).to_have_text(list(units))
    assert ("sea.jpg" in p.evaluate("() => getComputedStyle(document.documentElement).backgroundImage")) == (skin == "glass")
    p.add_style_tag(content="*, *::before, *::after { transition: none !important; }")
    return page


def png_rows(data):
    """A screenshot's pixels, (r, g, b) by row: Chromium's PNG, 8 bits, RGB
    or RGBA, not interlaced."""
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    at, idat = 8, b""
    while at < len(data):
        size, kind = struct.unpack(">I4s", data[at:at + 8])
        body = data[at + 8:at + 8 + size]
        at += 12 + size
        if kind == b"IHDR":
            width, height, depth, colour, _, _, interlace = struct.unpack(">IIBBBBB", body)
            assert depth == 8 and colour in (2, 6) and interlace == 0, (depth, colour, interlace)
        elif kind == b"IDAT":
            idat += body
    step = 3 if colour == 2 else 4
    raw, stride, rows, prev, i = zlib.decompress(idat), width * step, [], bytearray(width * step), 0
    for _ in range(height):
        kind, line = raw[i], bytearray(raw[i + 1:i + 1 + stride])
        i += 1 + stride
        for x in range(stride):
            a = line[x - step] if x >= step else 0
            b, c = prev[x], (prev[x - step] if x >= step else 0)
            if kind == 1:
                line[x] = (line[x] + a) & 255
            elif kind == 2:
                line[x] = (line[x] + b) & 255
            elif kind == 3:
                line[x] = (line[x] + (a + b) // 2) & 255
            elif kind == 4:
                guess = a + b - c
                pa, pb, pc = abs(guess - a), abs(guess - b), abs(guess - c)
                line[x] = (line[x] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        rows.append([tuple(line[x:x + 3]) for x in range(0, stride, step)])
        prev = line
    return rows


def hex_of(pixel):
    return "#%02X%02X%02X" % tuple(pixel)


BAND_STYLE = """(e) => { const cs = getComputedStyle(e);
  const shadows = cs.boxShadow === 'none' ? [] : cs.boxShadow.split(/,(?![^(]*\\))/).map((s) => s.trim());
  return [cs.outlineStyle, cs.outlineWidth, cs.outlineOffset, cs.outlineColor, shadows,
          [cs.borderTopLeftRadius, cs.borderTopRightRadius, cs.borderBottomRightRadius, cs.borderBottomLeftRadius],
          parseFloat(cs.borderTopWidth)]; }"""


def drawn_bands(locator):
    """The ring's bands as the focused control draws them, each its colour
    and where it lies, in px from the control's edge, outward (inside it,
    negative): its outline where one shows, and each shadow that is only a
    spread (no offset, no blur), the part of it not under one before it (an
    inset one from inside the border)."""
    style, width, offset, colour, shadows, radii, border = locator.evaluate(BAND_STYLE)
    bands = []
    if style != "none" and width != "0px" and colour.startswith("rgb("):
        lo = float(offset[:-2])
        bands.append((colour, lo, lo + float(width[:-2])))
    reach = {False: 0.0, True: 0.0}
    for shadow in shadows:
        found = re.fullmatch(r"(rgb\([^)]*\)) 0px 0px 0px (\d+(?:\.\d+)?)px( inset)?", shadow)
        if not found:
            continue
        spread, inset = float(found.group(2)), bool(found.group(3))
        if spread > reach[inset]:
            lo, hi = (-spread - border, -reach[inset] - border) if inset else (reach[inset], spread)
            bands.append((found.group(1), lo, hi))
            reach[inset] = spread
    return [(hex_of(int(n) for n in re.findall(r"\d+", c)[:3]), lo, hi) for c, lo, hi in bands], radii


def from_edge(x, y, box, radii):
    """How far (x, y) is outside the box's rounded edge (inside, negative),
    and the point of the edge nearest it, along the edge's normal."""
    x0, y0, x1, y1 = box
    right, low = x > (x0 + x1) / 2, y > (y0 + y1) / 2
    r = radii[(2 if right else 3) if low else (1 if right else 0)]
    cx, cy = (x1 - r if right else x0 + r), (y1 - r if low else y0 + r)
    if r and (x - cx) * (1 if right else -1) > 0 and (y - cy) * (1 if low else -1) > 0:
        n = math.hypot(x - cx, y - cy)
        return n - r, (cx + r * (x - cx) / n, cy + r * (y - cy) / n)
    if x0 <= x <= x1 and y0 <= y <= y1:
        return min((x0 - x, (x0, y)), (x - x1, (x1, y)), (y0 - y, (x, y0)), (y - y1, (x, y1)), key=lambda g: -g[0])
    return max(x0 - x, x - x1, y0 - y, y - y1), (min(max(x, x0), x1), min(max(y, y0), y1))


def ring_on(p, locator, scale=2, pad=10, margin=0.3, own=48):
    """The ring of `locator`, focused from the keyboard, band by band, at
    `scale` pixels to a px. A band's own pixels are those where it lies, by
    its computed place (`margin` px clear of its edges, which blend), whose
    colour as drawn is still near its own (within `own` of each channel:
    a neighbour's soft shadow may lie over it; not a neighbour, a child or
    the edge of a frame that hides it). Each is measured, as drawn, against
    the pixel it covers in the unfocused shot, and placed at a point round
    the control: 2 px of its box's edge, nearest it along the edge's
    normal. A point's contrast is that of the band that stands out most
    there, each band by its worst pixel there. Returns the worst point's
    contrast; each band's worst pixel at that point, and where the point is
    (px from the box's corner); and how many points the ring should lie at
    and no band's own pixel does."""
    locator.scroll_into_view_if_needed()
    p.evaluate("() => document.activeElement && document.activeElement.blur()")
    rect = locator.bounding_box()
    left, top = math.floor(rect["x"]) - pad, math.floor(rect["y"]) - pad
    clip = {"x": left, "y": top, "width": math.ceil(rect["width"]) + 2 * pad + 1,
            "height": math.ceil(rect["height"]) + 2 * pad + 1}
    before = png_rows(p.screenshot(clip=clip))
    p.keyboard.press("Shift")
    locator.focus()
    assert locator.evaluate("(e) => e.matches(':focus-visible')")
    after = png_rows(p.screenshot(clip=clip))
    bands, radii = drawn_bands(locator)
    p.evaluate("() => document.activeElement && document.activeElement.blur()")
    assert bands, "no ring drawn"
    colours = [tuple(int(band[i:i + 2], 16) for i in (1, 3, 5)) for band, _, _ in bands]
    box = (rect["x"], rect["y"], rect["x"] + rect["width"], rect["y"] + rect["height"])
    side = min(rect["width"], rect["height"])
    radii = [min(float(r[:-1]) / 100 * side if r.endswith("%") else float(r.split("px")[0]), side / 2) for r in radii]
    x0, y0, x1, y1 = box
    points, ringed = {}, set()
    for j, (row_b, row_a) in enumerate(zip(before, after)):
        for i, (b, a) in enumerate(zip(row_b, row_a)):
            x, y = left + (i + 0.5) / scale, top + (j + 0.5) / scale
            d, (ex, ey) = from_edge(x, y, box, radii)
            band = next((k for k, (_, lo, hi) in enumerate(bands) if lo + margin <= d <= hi - margin), None)
            if band is None:
                continue
            at = (round(ex / 2), round(ey / 2))  # a point: 2 px of the edge
            ringed.add(at)
            if max(abs(u - v) for u, v in zip(a, colours[band])) > own:
                continue  # something drawn over the band here (a neighbour, a child), or it is cut off
            point = points.setdefault(at, {})
            point.setdefault(bands[band][0], []).append(contrast(hex_of(a), hex_of(b)))
    missing = len(ringed - points.keys())
    best = {at: max(min(got) for got in by_band.values()) for at, by_band in points.items()}
    worst = min(best, key=best.get)
    each = {band: round(min(got), 2) for band, got in points[worst].items()}
    return round(best[worst], 2), each, (2 * worst[0] - round(x0), 2 * worst[1] - round(y0)), missing


def test_glass_s_focus_ring_reads_at_3_to_1_on_whatever_it_lies_on(browser):  # noqa: F811
    """Measured on the desk as drawn, at twice the pixels (`ring_on`): at
    every point round a focused control, one band or another of its ring,
    as drawn, is 3:1 or more against what that band covers there, read
    before the focus (the glass, a lens, a key's face or drop, a lit key's
    glow), and no point the ring should lie at is hidden. A plain key, a
    lens, a dial and a key in the mix (ringed inside it), in Edit; Play lit
    in the sun, beside Edit 4 px away; Mute lit in coral; Start lit in lime.
    Not a control faded, held or disabled: its ring fades with it."""
    measured = {}
    with Served() as s:
        page = glass_desk(browser, s, scale=2)
        p = page.page
        for name, where in (("a plain key", ".desk-save"), ("a lens", ".desk-song-well"), ("a dial", ".desk-dial"),
                            ("a key in the mix", ".desk-mix .desk-key")):
            measured[name] = ring_on(p, p.locator(where).first)
        p.locator(".desk-play").click()
        expect(p.locator(".desk-play")).to_have_class(re.compile(r"\blit\b"))
        p.mouse.move(0, 0)
        measured["Play, lit"] = ring_on(p, p.locator(".desk-play.lit"))
        agent_client.ask(s.url, "POST", "/rig/mute", {"muted": True})
        expect(p.locator(".desk-mute.lit")).to_have_count(1)
        measured["Mute, lit in coral"] = ring_on(p, p.locator(".desk-mute.lit"))
        agent_client.ask(s.url, "POST", "/rig/mute", {"muted": False})
        agent_client.ask(s.url, "POST", "/rig/down", {})
        expect(p.locator(".desk-power")).to_have_class(re.compile(r"\bgo\b"))
        measured["Start, lit in lime"] = ring_on(p, p.locator(".desk-power.go"))
        page.close()
    assert {name: got for name, got in measured.items() if got[0] < 3 or got[3]} == {}, measured


# The checks of the selectors above hold the ring's rules; this holds what
# they draw, on every control the desk draws in the states below.
FOCUSABLE = re.sub(r"\s+", " ", """.knob .dial, .tab, .add, .pedal-badge, .desk-key, button.desk-well, .desk-tab,
    .desk-dial, .desk-unit-key, .desk-handle, .desk-panel .switch, .desk-panel .selector select, .desk-light,
    .desk-fader, .desk-amp-bar, .desk-panel-tab, .desk-lib-select, .desk-lib-field, .desk-hit, .desk-vis-pick,
    .desk-vis-idle""")

KEEPS = """async ([sel, ring, inset]) => {
  const layers = (v) => v === 'none' ? [] : v.split(/,(?![^(]*\\))/).map((s) => s.trim());
  const all = [...document.querySelectorAll('body *')];
  const snap = () => all.map((e) => { const r = e.getBoundingClientRect();
    return [getComputedStyle(e).boxShadow, r.x, r.y, r.width, r.height].join(' | '); });
  const name = (e) => e.tagName.toLowerCase() + '.' + [...e.classList].join('.');
  const bad = [], seen = [];
  for (const e of document.querySelectorAll(sel)) {
    if (!e.getClientRects().length || getComputedStyle(e).visibility === 'hidden') continue;
    if (document.activeElement) document.activeElement.blur();
    const before = snap(), own = getComputedStyle(e).boxShadow;
    e.focus({ preventScroll: true });
    if (document.activeElement !== e) continue;  // disabled, or not to be focused
    seen.push(name(e));
    if (!e.matches(':focus-visible')) { bad.push([name(e), 'not :focus-visible']); continue; }
    const after = snap(), cs = getComputedStyle(e), mine = layers(own);
    const want = parseFloat(cs.outlineOffset) < 0 ? inset : ring;
    if (mine[0] !== 'rgba(0, 0, 0, 0) 0px 0px 0px 0px') bad.push([name(e), 'no place for the ring, first', own]);
    else if (cs.boxShadow !== [want, ...mine.slice(1)].join(', ')) bad.push([name(e), cs.boxShadow, 'was', own]);
    if (cs.outlineColor !== 'rgba(0, 0, 0, 0)') bad.push([name(e), 'outline', cs.outlineColor]);
    const i = all.indexOf(e);
    before.forEach((b, j) => {
      const [, ...where] = b.split(' | '), [, ...now] = after[j].split(' | ');
      if (j === i ? where.join() !== now.join() : b !== after[j]) bad.push([name(e), 'and', name(all[j]), b, after[j]]);
    });
    e.blur();
  }
  return [bad, seen];
}"""


def test_a_focused_control_in_glass_is_the_ring_over_its_own_shadows_and_nothing_moves(browser, tmp_path,  # noqa: F811
                                                                                       setup_served):  # noqa: F811
    """Every control the desk draws that style.css rings in the accent,
    focused from the keyboard in Glass: its shadow is the ring's bands and
    then its own shadows as they were unfocused (a lit key's glow, a key's
    drop, a lens's shade), the bands inside it where style.css rings it
    inside; its outline transparent; and no element's shadow but its own,
    nor any element's box, changes. Over the desk as drawn, its panel at
    each tab, Mute lit and the rig down; and the set-up screens (#408; the
    skins review, #362, found them not looked at) in each of
    `setup_states`: a row, a free one and an open one, a device, Save with
    a change to save, the screens' selects and fields."""
    names = glass_names() | rack_names()
    ring, inset = ring_layers(names), ring_layers(names, inset=True)
    bad, seen, set_up = [], set(), set()

    def check(p, state):
        p.keyboard.press("Shift")
        got, kinds = p.evaluate(KEEPS, [FOCUSABLE, ring, inset])
        bad.extend([state, *b] for b in got)
        seen.update(kinds)
        return kinds

    with Served(root=delay_root(tmp_path)) as s:
        page = glass_desk(browser, s)
        p = page.page
        check(p, "the desk")
        p.locator(".desk-rig-well").click()
        tabs = p.locator(".desk-panel-tab")
        expect(tabs.first).to_be_visible()
        for i in range(tabs.count()):
            tab = tabs.nth(i)
            tab.click()
            expect(tab).to_have_attribute("aria-selected", "true")
            check(p, f"the panel at {tab.inner_text().strip()}")
        p.keyboard.press("Escape")
        expect(p.locator("#desk-panel")).to_be_hidden()
        for unit in ("overdrive", "octave", "delay"):
            p.locator(f'.desk-unit[data-unit="{unit}"] .desk-more').click()
            expect(p.locator(".desk-panel-name")).to_have_text(unit)
            check(p, f"the panel on {unit}")
            p.keyboard.press("Escape")
            expect(p.locator("#desk-panel")).to_be_hidden()
        p.locator(".desk-play").click()
        expect(p.locator(".desk-play")).to_have_class(re.compile(r"\blit\b"))
        check(p, "Play")
        page.close()
    with Served() as s:  # the checkout's own root, whose rig goes down
        page = glass_desk(browser, s)
        p = page.page
        agent_client.ask(s.url, "POST", "/rig/mute", {"muted": True})
        expect(p.locator(".desk-mute.lit")).to_have_count(1)
        check(p, "Mute lit")
        agent_client.ask(s.url, "POST", "/rig/mute", {"muted": False})
        agent_client.ask(s.url, "POST", "/rig/down", {})
        expect(p.locator(".desk-power")).to_have_class(re.compile(r"\bgo\b"))
        check(p, "the rig down")
        page.close()
    page = glass_setup(browser, setup_served)
    p = page.page
    for state in setup_states(p):
        set_up.update(check(p, f"set up, {state}"))
    page.close()
    assert bad == []
    assert set_up >= {"button.desk-well.setup-row", "button.desk-well.setup-row.free", "button.desk-well.setup-row.open",
                      "button.desk-well.setup-dev.open", "button.desk-key.setup-save", "button.desk-key.setup-view.lit",
                      "select.desk-lib-select", "input.desk-lib-field"}, " ".join(sorted(set_up))
    kinds = {".".join(kind.split(".")[:2]).rstrip(".") for kind in seen}
    assert kinds >= {"a.desk-key", "button.desk-key", "button.desk-well", "button.desk-tab", "span.desk-dial",
                     "button.desk-unit-key", "span.desk-ear", "div.desk-fader", "button.desk-panel-tab",
                     "button.desk-hit", "button.desk-light", "button.switch", "select", "select.desk-lib-select",
                     "input.desk-lib-field", "select.desk-vis-pick", "input.desk-vis-idle"}, " ".join(sorted(kinds))


# --------------------------------------------------------------------------- #
# The set-up screens (#408) in Glass, over test_ui_setup.py's agent and capture
# --------------------------------------------------------------------------- #

def glass_setup(browser, served, width=1280, height=800, scale=1):  # noqa: F811
    """The rig's set-up screen in Glass, its first check answered."""
    page = glass_desk(browser, served, width, height, scale, units=None)
    p = page.page
    p.locator('[data-opener="rig"]').click()
    p.locator('#desk-panel [data-key="r:setup"]').click()
    expect(p.locator(SETUP)).to_be_visible()
    expect(p.locator(f'{SETUP} .setup-fit[data-fit="tracks"] b')).to_have_text("4 / 32", timeout=10000)
    return page


def setup_states(p):
    """test_ui_setup_layout.py's states (both screens, a channel open, each
    device's ports), then the rig's screen with a change to save, and with
    a layout past Sushi's, refused: each named, once it is drawn."""
    yield from (state for state, _ in each_state(p))
    p.locator(f'{SETUP} [data-setup="view:io"]').click()
    p.locator(f'{SETUP} [data-setup="done"]').click()  # the board channel, left open
    p.locator(f'{SETUP} [data-track="vocal"]').click()
    pick(p, "ch-input:vocal", "guitar-in")
    checked(p)
    expect(p.locator(f'{SETUP} [data-setup="save"]')).to_be_enabled()
    yield "a change to save"
    p.locator(f'{SETUP} [data-setup="revert"]').click()
    checked(p)
    for _ in range(2):
        p.locator(f'{SETUP} [data-setup="add-channel"]').click()
        p.locator(f'{SETUP} [data-setup="done"]').click()
    checked(p)
    expect(p.locator(SAID)).to_have_attribute("data-setup-said", "refused")
    yield "a layout past Sushi's, refused"


# A key's paint as drawn: its ground's colour and image, its words', their
# shadow, its edge and its shadows.
KEY_PAINT = """(e) => { const s = getComputedStyle(e);
  return [s.backgroundColor, s.backgroundImage, s.color, s.textShadow, s.borderTopColor, s.boxShadow]; }"""


# Each surface on the set-up screens, its ground, the colour of each edge
# it draws, and of its words where it draws words of its own (a select's
# value, a field's, its own text).
PAINTED = """(sel) => {
  const out = [];
  for (const e of [document.querySelector(sel), ...document.querySelectorAll(sel + ' *')]) {
    if (!e.getClientRects().length || getComputedStyle(e).visibility === 'hidden') continue;
    const cs = getComputedStyle(e), name = e.tagName.toLowerCase() + '.' + [...e.classList].join('.');
    out.push([name, 'ground', cs.backgroundColor]);
    const words = e.matches('select, input') || [...e.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim());
    if (words) out.push([name, 'words', cs.color]);
    for (const side of ['Top', 'Right', 'Bottom', 'Left']) {
      if (parseFloat(cs['border' + side + 'Width']) > 0) out.push([name, 'edge', cs['border' + side + 'Color']]);
    }
  }
  return out;
}"""


def glass_colours():
    """Every colour Glass paints with, as a value: its own names' and those
    of Rack's its rules use (a near-black shade, white), and transparent."""
    css = re.sub(r"/\*.*?\*/", "", (UI_DIR / "skins" / "glass.css").read_text(encoding="utf-8"), flags=re.S)
    names = glass_names() | rack_names()
    used = set(glass_names()) | set(re.findall(r"var\(\s*(--[\w-]+)", css))
    return {canonical(names[n]) for n in used if n in names and canonical(names[n])} | {canonical("rgba(0, 0, 0, 0)")}


def test_the_set_up_screens_in_glass_are_painted_glass_s_own(browser, setup_served):  # noqa: F811
    """The skins review (#362): the set-up screens in Glass showed Rack's
    paint, set in style.css where Glass could not reach it or under a
    selector Glass did not repaint: Rack's near-black ground over the sea,
    the line under the head Rack's panel (and red, refused), a row's edge
    and a select's Rack's shade, Save with a change Rack's orange key. Every
    surface on them, in each state: its ground and each edge it draws one
    of the colours Glass paints with; an open row's and device's edge
    Glass's aqua, as what is open is, not the accent Rack opens them in;
    and Save with a change to write a lit key, Glass's sun gel, as the
    screen chosen is (#498's review: the colours' check counted Rack's
    accent, which Glass names too, and read a ground's colour only, so a
    Save left Rack's orange passed)."""
    page = glass_setup(browser, setup_served)
    p = page.page
    own, bad, seen = glass_colours(), [], set()
    aqua, sun = rgb(glass_names()["--aqua"]), rgb(glass_names()["--sun"])
    for state in setup_states(p):
        got, lit = p.evaluate(f"""(sels) => sels.map((sel) => document.querySelector(sel))
          .map((e) => e && !e.disabled ? ({KEY_PAINT})(e) : null)""", [f'{SETUP} [data-setup="save"]', f"{SETUP} .setup-view.lit"])
        if state == "a change to save" and not got:
            bad.append((state, "Save not to be pressed"))
        if got and (got != lit or sun not in got[1]):
                bad.append((state, "Save lit, not the lit key's sun gel", got, lit))
        for opened in p.locator(f"{SETUP} button.setup-row.open, {SETUP} button.setup-dev.open").all():
            edge = opened.evaluate("(e) => getComputedStyle(e).borderTopColor")
            if edge != aqua:
                bad.append((state, "open", edge))
        for name, part, colour in p.evaluate(PAINTED, SETUP):
            seen.add(name)
            if canonical(colour) not in own:
                bad.append((state, name, part, colour))
    assert bad == []
    for kind in ("setup-said", "setup-said.refused", "setup-row.open", "setup-dev.open", "setup-save"):
        assert any(re.search(rf"\.{re.escape(kind)}(\.|$)", name) for name in seen), kind
    page.close()


# Each word on the set-up screens a hand could read: what it is in (its
# element and theirs, out to its plate), its boxes, cut to what
# its scroll boxes and the window show, its colour and how faded it is, and
# the contrast it needs (WCAG's 3:1 for large text, 4.5:1 for the rest). A
# word greyed off is not held to it (WCAG's own exemption): on a control
# disabled or held, or in a list faded while no check says what it will be
# (`.setup-stale`: a change refused, or not yet checked). Nor is a plate's
# name (`.desk-legend`), the desk's own on every plate.
WORDS = r"""(sel) => {
  const out = [], root = document.querySelector(sel);
  const walk = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  for (let n = walk.nextNode(); n; n = walk.nextNode()) {
    const e = n.parentElement;
    if (!n.textContent.trim() || e.closest('[hidden], select, :disabled, [aria-disabled="true"], .setup-stale, .desk-legend')) {
      continue;
    }
    const cs = getComputedStyle(e);
    if (cs.visibility === 'hidden') continue;
    let view = [0, 0, innerWidth, innerHeight], opacity = 1;
    for (let a = e; a; a = a.parentElement) {
      const s = getComputedStyle(a);
      opacity *= parseFloat(s.opacity);
      if (a !== e && s.overflowY !== 'visible') {
        const r = a.getBoundingClientRect();
        view = [Math.max(view[0], r.left), Math.max(view[1], r.top), Math.min(view[2], r.right), Math.min(view[3], r.bottom)];
      }
    }
    const range = document.createRange();
    range.selectNodeContents(n);
    const boxes = [...range.getClientRects()].map((r) => [Math.max(r.left, view[0]), Math.max(r.top, view[1]),
      Math.min(r.right, view[2]), Math.min(r.bottom, view[3])]).filter(([l, t, r, b]) => r - l >= 1 && b - t >= 1);
    if (!boxes.length) continue;
    const size = parseFloat(cs.fontSize), bold = parseInt(cs.fontWeight, 10) >= 700;
    const what = [];
    for (let a = e; a && a !== root && !a.classList.contains('desk-plate'); a = a.parentElement) {
      what.push(a.tagName.toLowerCase() + '.' + [...a.classList].join('.'));
    }
    out.push({ text: n.textContent.trim().slice(0, 32), what: what.join(' < '),
               colour: cs.color.match(/[\d.]+/g).map(Number), opacity, boxes,
               need: size >= 24 || (size >= 18.66 && bold) ? 3 : 4.5 });
  }
  return out;
}"""

# The words taken away and nothing else: each glyph's shadow (a lens's glow)
# is still drawn, so what is under a word is what it is read against.
NO_WORDS = f"{SETUP}, {SETUP} * {{ color: transparent !important; -webkit-text-fill-color: transparent !important; }}"


def as_drawn(p, items, hide):
    """Each of `items` (its colour, how faded, its boxes), the lowest
    contrast it is drawn at: its colour, faded as it is, over each pixel of
    the ground under its glyphs (the pixels a screenshot with `hide` laid
    on differs at), as drawn. The boxes are CSS pixels and a screenshot is
    the device's, `devicePixelRatio` to one. An item none of whose pixels
    differ, hidden or covered, is not drawn: its `ratio` is None, never a
    contrast (`reads_low` says so)."""
    scale = p.evaluate("devicePixelRatio")
    drawn = png_rows(p.screenshot())
    style = p.add_style_tag(content=hide)
    ground = png_rows(p.screenshot())
    style.evaluate("(e) => e.remove()")
    size = p.evaluate("[innerWidth, innerHeight]")
    assert (len(drawn[0]), len(drawn)) == (round(size[0] * scale), round(size[1] * scale)), \
        f"a screenshot of {len(drawn[0])}x{len(drawn)} is not the window, {size[0]}x{size[1]}, at {scale}"
    out = []
    for item in items:
        r, g, b, *alpha = item["colour"]
        a = (alpha[0] if alpha else 1) * item["opacity"]
        worst = None
        for left, top, right, bottom in item["boxes"]:
            for y in range(max(0, math.floor(top * scale)), min(len(drawn), math.ceil(bottom * scale))):
                for x in range(max(0, math.floor(left * scale)), min(len(drawn[0]), math.ceil(right * scale))):
                    under = ground[y][x]
                    if sum(abs(i - j) for i, j in zip(drawn[y][x], under)) <= 8:
                        continue  # no glyph here
                    ink = tuple(round(c * a + u * (1 - a)) for c, u in zip((r, g, b), under))
                    ratio = contrast(hex_of(ink), hex_of(under))
                    if worst is None or ratio < worst[0]:
                        worst = (ratio, hex_of(ink), hex_of(under))
        out.append({**item, "ratio": worst and worst[0], "ink": worst and worst[1], "under": worst and worst[2]})
    return out


def reads_low(item):
    """What is wrong with how `item` (`as_drawn`'s) is drawn, or None: not
    drawn at all, hidden or covered, or under the contrast it needs."""
    if item["ratio"] is None:
        return "nothing drawn: hidden or covered"
    if item["ratio"] < item["need"]:
        return round(item["ratio"], 2)
    return None


def words_as_drawn(p):
    """Each word on the set-up screens, the lowest contrast it is drawn at."""
    return as_drawn(p, p.evaluate(WORDS, SETUP), NO_WORDS)


def test_every_word_on_the_set_up_screens_in_glass_reads_at_4_5_to_1_as_drawn(browser, setup_served):  # noqa: F811
    """The skins review (#362): a free input, an output no track uses and a
    paired port, Rack's grey in Glass, read at 1.5 to 2.6:1 as drawn, the
    lens's glow lighting what is under them, and a row's second line, a
    field's name and the screens' own words at 3.4 to 4.2:1, where a
    plate's glass is lit along its top. Every word on the screens (but
    those `WORDS` leaves), in each state, at its contrast or more (3:1 for
    large text, 4.5:1 for the rest) against each pixel of what is under its
    glyphs, as drawn: the lens, the glass, its light and the glow."""
    page = glass_setup(browser, setup_served)
    p = page.page
    low, seen = [], set()
    for state in setup_states(p):
        for word in words_as_drawn(p):
            seen.add(word["what"])
            if reads_low(word):
                low.append((state, word["text"], word["what"], reads_low(word), word["ink"], word["under"]))
    assert low == []
    for kind in ("setup-row.free", "setup-row.unused", "setup-port.paired", "setup-said", "setup-fit", "setup-why",
                 "setup-field", "setup-line"):
        assert any(re.search(rf"\.{re.escape(kind)}(\.| |$)", what) for what in seen), kind
    page.close()


@pytest.mark.usefixtures("desk_skin")
@pytest.mark.parametrize("size", [(1280, 800), (390, 844)], ids=["laptop", "phone"])
def test_save_held_in_play_is_a_held_key_never_lit(browser, setup_served, size):  # noqa: F811
    """#498's review: in Play, Save is held whether or not there is a change
    (a press says "Edit first"), and a held key is not disabled, so the
    rule lighting Save with a change to write (`:not(:disabled)`) lit it
    held: on a laptop Rack's accent at the fade and Glass's sun key faded,
    with nothing to write; on a phone the accent's dark ink on a held key's
    ground. Lit is a press that writes. Held, with nothing changed and with
    a change, in each skin: on a laptop painted as Close is beside it,
    faded; on a phone as the desk's held keys are (skins/rack.css: a card's
    ground and muted words), which also holds the skin's rules for the
    set-up screens before the phone's held keys, as style.css's were."""
    page = desk_page(browser, setup_served, width=size[0], height=size[1])
    p = page.page
    p.add_style_tag(content="*, *::before, *::after { transition: none !important; }")
    p.locator('[data-opener="rig"]').click()
    p.locator('#desk-panel [data-key="r:setup"]').click()
    expect(p.locator(f'{SETUP} .setup-fit[data-fit="tracks"] b')).to_have_text("4 / 32", timeout=10000)
    save, close = f'{SETUP} [data-setup="save"]', f'{SETUP} [data-setup="close"]'

    def paint(sel):  # the key drawn now: the screens are drawn again as answers come
        return p.evaluate(f"(sel) => ({KEY_PAINT})(document.querySelector(sel))", sel)

    names, bad = declared(sheet("skins/rack.css")), []
    for state in ("nothing changed", "a change to save"):
        if state == "a change to save":
            p.locator(f'{SETUP} [data-track="vocal"]').click()
            pick(p, "ch-input:vocal", "guitar-in")
            checked(p)
            expect(p.locator(f'{SETUP} [data-setup="revert"]')).to_be_enabled()
        expect(p.locator(save)).to_have_class(re.compile(r"\bheld\b"))
        expect(p.locator(save)).to_have_attribute("aria-disabled", "true")
        got = paint(save)
        if size[0] > 932:
            want = paint(close)
            if got != want:
                bad.append((state, "not Close's paint", got, want))
            if p.evaluate("(sel) => getComputedStyle(document.querySelector(sel)).opacity", save) != "0.45":
                bad.append((state, "not faded"))
        else:
            if got[0] != rgb(names["--card"].strip()):
                bad.append((state, "ground", got[0]))
            if got[2] != rgb(names["--muted"].strip()):
                bad.append((state, "words", got[2]))
    assert bad == [], "\n".join(map(str, bad))
    page.close()


# --------------------------------------------------------------------------- #
# The desk's fields in each skin: a select's value, a field's, its placeholder
# --------------------------------------------------------------------------- #

# Each field shown and not greyed off (disabled, held, or a dial's that is
# inert, read-only or missing, faded): what it is in, the words it shows
# (its value, or its placeholder where it is empty) and their colour, how
# faded, its box cut to what its scroll boxes and the window show, and the
# contrast it needs.
FIELDS = r"""() => {
  const out = [];
  const sel = 'select, textarea, input:not([type=checkbox]):not([type=radio]):not([type=range]):not([type=hidden])';
  for (const e of document.querySelectorAll(sel)) {
    const cs = getComputedStyle(e);
    if (!e.getClientRects().length || cs.visibility === 'hidden' || e.disabled
        || e.closest('[hidden], [aria-disabled="true"], .inert')) continue;
    const shown = e.tagName === 'SELECT' ? (e.selectedOptions[0] || {}).text : e.value || e.placeholder;
    if (!shown || !shown.trim()) continue;
    const colour = e.tagName === 'SELECT' || e.value ? cs.color : getComputedStyle(e, '::placeholder').color;
    let view = [0, 0, innerWidth, innerHeight], opacity = 1;
    for (let a = e; a; a = a.parentElement) {
      const s = getComputedStyle(a);
      opacity *= parseFloat(s.opacity);
      const r = a.getBoundingClientRect();
      if (a === e || s.overflowY !== 'visible') {
        view = [Math.max(view[0], r.left), Math.max(view[1], r.top), Math.min(view[2], r.right), Math.min(view[3], r.bottom)];
      }
    }
    if (view[2] - view[0] < 1 || view[3] - view[1] < 1) continue;
    const what = [];
    for (let a = e; a && what.length < 4; a = a.parentElement) what.push(a.tagName.toLowerCase() + '.' + [...a.classList].join('.'));
    const size = parseFloat(cs.fontSize), bold = parseInt(cs.fontWeight, 10) >= 700;
    out.push({ text: shown.trim().slice(0, 24), placeholder: !(e.tagName === 'SELECT' || e.value), what: what.join(' < '),
               colour: colour.match(/[\d.]+/g).map(Number), opacity, boxes: [view],
               need: size >= 24 || (size >= 18.66 && bold) ? 3 : 4.5 });
  }
  return out;
}"""

NO_FIELD_WORDS = """select, textarea, input { color: transparent !important; -webkit-text-fill-color: transparent !important; }
::placeholder { color: transparent !important; -webkit-text-fill-color: transparent !important; }"""


def desk_states(p):
    """The desk as drawn; its panel at each tab; a new rig's form; the panel
    on each unit; Help, with the visualiser's settings: each named, once
    it is drawn."""
    yield "the desk"
    p.locator(".desk-rig-well").click()
    tabs = p.locator(".desk-panel-tab")
    expect(tabs.first).to_be_visible()
    for i in range(tabs.count()):
        tab = tabs.nth(i)
        tab.click()
        expect(tab).to_have_attribute("aria-selected", "true")
        yield f"the panel at {tab.inner_text().strip()}"
    tabs.first.click()
    p.locator('#desk-panel [data-key="r:newrig"]').click()
    expect(p.locator("#desk-panel .desk-newrig")).to_be_visible()
    yield "a new rig's form"
    p.keyboard.press("Escape")
    expect(p.locator("#desk-panel")).to_be_hidden()
    for unit in ("overdrive", "octave", "delay"):
        p.locator(f'.desk-unit[data-unit="{unit}"] .desk-more').click()
        expect(p.locator(".desk-panel-name")).to_have_text(unit)
        yield f"the panel on {unit}"
        p.keyboard.press("Escape")
        expect(p.locator("#desk-panel")).to_be_hidden()
    p.locator(".desk-load-well").click()
    expect(p.locator("#desk-panel .desk-lib-visualiser")).to_be_visible()
    yield "Help"


# The fields #501's review found in Rack's words in Glass, or under 4.5:1,
# each as `FIELDS` names it: a pattern, and whether it shows its
# placeholder.
DESK_FIELDS = {
    "Master's dB": (r"^input\.value-field < .*volume-desk", False),
    "a strip's dB": (r"^input\.value-field\.desk-well\.desk-strip-db", False),
    "a dial's value": (r"^input\.value-field\.desk-dial-value", False),
    "a panel's select": (r"^select\. < .*selector", False),
    "a library select": (r"^select\.desk-lib-select", False),
    "a library field, empty": (r"^input\.desk-lib-field", True),
    "a new rig's field, empty": (r"^input\. < .*desk-newrig|^input\. < .*new-rig", True),
    "the visualiser's pick": (r"^select\.desk-vis-pick", False),
    "the visualiser's idle time": (r"^input\.desk-vis-idle", False),
}


# Words greyed on purpose, each by the state that greys it, and the least
# it reads at: held to being drawn, not to 4.5:1. A plugin switched off
# fades its name, its plugin's line and its dials (style.css,
# `.desk-unit[data-on="false"]`: "the light says it"), and a pinned unit
# (the amp, the limiter) its label and dials
# (`.desk-pinned[data-on="false"]`); a dial that is read-only or missing
# fades in the panel, and only there (style.css,
# `.desk-panel .desk-dial-pair.inert`); the tuner hearing nothing greys its
# note, cents and word (rack.css's `--tuner-none`: "greyed, never hidden",
# at 2.99:1 in Rack; rig.js's `deskTuner`), which in Glass read at 1.0:1,
# hidden.
FADED = {
    "a plugin switched off": ('.desk-unit[data-on="false"] :is(.desk-unit-name, .desk-unit-sub, .desk-dials)', None),
    "a pinned unit switched off": ('.desk-pinned[data-on="false"] :is(.desk-pinned-label, .desk-dials)', None),
    "a dial greyed as inert": (".desk-panel .desk-dial-pair.inert", None),
    "the tuner hearing nothing":
        ('.desk-tuner-well[data-tone="none"] :is(.desk-tuner-note, .desk-tuner-cents, .desk-tuner-word)', 2.5),
}
# The fades `desk_states` never draws: the rig `delay_root` serves shows no
# pinned unit (its amp's and limiter's are hidden).
FADED_UNDRAWN = {"a pinned unit switched off"}

# Each word on the desk as `WORDS` takes one, over the whole page (a plate's
# name too), but a word under something drawn over it (the panel), and
# which of `FADED` greys it, if one does.
DESK_WORDS = r"""(faded) => {
  const out = [];
  const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let n = walk.nextNode(); n; n = walk.nextNode()) {
    const e = n.parentElement;
    if (!n.textContent.trim() || e.closest('[hidden], select, textarea, :disabled, [aria-disabled="true"]')) continue;
    const cs = getComputedStyle(e);
    if (cs.visibility === 'hidden') continue;
    let view = [0, 0, innerWidth, innerHeight], opacity = 1;
    for (let a = e; a; a = a.parentElement) {
      const s = getComputedStyle(a);
      opacity *= parseFloat(s.opacity);
      if (a !== e && s.overflowY !== 'visible') {
        const r = a.getBoundingClientRect();
        view = [Math.max(view[0], r.left), Math.max(view[1], r.top), Math.min(view[2], r.right), Math.min(view[3], r.bottom)];
      }
    }
    const range = document.createRange();
    range.selectNodeContents(n);
    const boxes = [...range.getClientRects()].map((r) => [Math.max(r.left, view[0]), Math.max(r.top, view[1]),
      Math.min(r.right, view[2]), Math.min(r.bottom, view[3])]).filter(([l, t, r, b]) => r - l >= 1 && b - t >= 1);
    if (!boxes.length) continue;
    const [l, t, r, b] = boxes[0], hit = document.elementFromPoint((l + r) / 2, (t + b) / 2);
    if (!hit || !(hit === e || e.contains(hit) || hit.contains(e))) continue;
    const size = parseFloat(cs.fontSize), bold = parseInt(cs.fontWeight, 10) >= 700;
    const what = [];
    for (let a = e; a && what.length < 4; a = a.parentElement) what.push(a.tagName.toLowerCase() + '.' + [...a.classList].join('.'));
    out.push({ text: n.textContent.trim().slice(0, 32), what: what.join(' < '),
               faded: Object.keys(faded).find((name) => e.closest(faded[name])) || null,
               colour: cs.color.match(/[\d.]+/g).map(Number), opacity, boxes,
               need: size >= 24 || (size >= 18.66 && bold) ? 3 : 4.5 });
  }
  return out;
}"""

NO_DESK_WORDS = NO_FIELD_WORDS + """
body, body * { color: transparent !important; -webkit-text-fill-color: transparent !important; }"""

# The words #505's review measured under 4.5:1 in Glass, each as
# `DESK_WORDS` names it: the status's quiet words, the lamp's word when it
# is off, the refused tone's, a plate's name and a strip's.
DESK_WORD_KINDS = ["desk-xruns", "desk-rec-time", "desk-rig-measured", "desk-song-count", "desk-song-next",
                   "desk-lamp-label", "desk-rig-word", "desk-msg-clamp", "desk-msg-time", "desk-rec-state",
                   "desk-legend", "desk-strip-name", "desk-tuner-label"]


def each_desk_field(browser, s, skin, width=1280, height=800):
    """Each field `FIELDS` finds and each word `DESK_WORDS` finds, in each
    of `desk_states`, as drawn (one measure, every word and field taken
    away at once), and what was not seen: the names of `DESK_FIELDS` none
    matched, of `DESK_WORD_KINDS` and of `FADED`."""
    page = glass_desk(browser, s, width=width, height=height, skin=skin)
    p = page.page
    fields, words = [], []
    for state in desk_states(p):
        here = [("field", f) for f in p.evaluate(FIELDS)] + [("word", w) for w in p.evaluate(DESK_WORDS, {name: sel for name, (sel, _) in FADED.items()})]
        for (kind, _), item in zip(here, as_drawn(p, [item for _, item in here], NO_DESK_WORDS)):
            (fields if kind == "field" else words).append((state, item))
    page.close()
    unseen = [name for name, (pattern, empty) in DESK_FIELDS.items()
              if not any(re.search(pattern, f["what"]) and f["placeholder"] == empty for _, f in fields)]
    unseen += [kind for kind in DESK_WORD_KINDS
               if not any(re.search(rf"^\w+\.{kind}(\.| |$)", w["what"]) for _, w in words)]
    unseen += [name for name in FADED if name not in FADED_UNDRAWN and not any(w["faded"] == name for _, w in words)]
    return fields, words, unseen


# The windows a laptop's desk is drawn in: what is behind a lens, the sea in
# Glass, moves with the window's size.
WINDOWS = [(1280, 800), (1440, 900), (1920, 1080), (2560, 1440)]


@pytest.mark.parametrize("window", WINDOWS, ids=[f"{w}x{h}" for w, h in WINDOWS])
@pytest.mark.parametrize("skin", ["rack", "glass"])
def test_every_word_and_field_on_the_desk_reads_at_4_5_to_1_as_drawn(browser, tmp_path, skin, window):  # noqa: F811
    """#501's review: Master's dB in Glass, Rack's near-white over the
    plate's sandy lit top, read at 4.2:1; a placeholder, Chromium's grey,
    at 3.5:1 in Glass and 4.1:1 in Rack. #505's: Master's, in the lens's
    words over the sea through the plate, read 4.52:1 at 1280x800 only, the
    sea behind it moving with the window, 3.94:1 at 2560x1440; and in
    Glass the status's quiet words in Rack's grey (xruns, a take's time, a
    setlist's), a lamp's word off, the refused tone's words, a plate's name
    over its lit glass and a strip's, at 2.6 to 4.4:1. Every field and word
    on the desk, its panel at each tab, a new rig's form, each unit's panel
    and Help, in each skin and each window: a field's value, or its
    placeholder where it is empty, and each word, drawn, at 4.5:1 or more
    (3:1 for large text) against each pixel under its glyphs, as drawn. A
    word greyed on purpose (`FADED`) is held to being drawn, not hidden,
    and the tuner's hearing nothing, which in Glass was drawn about the
    colour of the lens under it, to 2.5:1."""
    with Served(root=delay_root(tmp_path)) as s:
        fields, words, unseen = each_desk_field(browser, s, skin, *window)
    assert unseen == [], "checked too little"
    low = [(state, f["what"].split(" < ")[0], f["text"], reads_low(f), f["ink"], f["under"])
           for state, f in fields + [(state, w) for state, w in words if not w["faded"]] if reads_low(f)]
    for state, w in words:
        least = w["faded"] and (FADED[w["faded"]][1] or 1)
        if least and (w["ratio"] is None or w["ratio"] < least):
            low.append((state, w["faded"], w["what"].split(" < ")[0], w["text"],
                        reads_low({**w, "need": least}), w["ink"], w["under"]))
    assert low == [], "\n".join(map(str, low))


# A field's paint: its words' colour, its edge's on each side, its ground.
FIELD_PAINT = """(e) => { const s = getComputedStyle(e); return { focused: document.activeElement === e, color: s.color,
  border: [s.borderTopColor, s.borderRightColor, s.borderBottomColor, s.borderLeftColor], ground: s.backgroundColor }; }"""

# The desk's value fields: a strip's level and Master's, and a dial's in the
# panel on overdrive.
VALUE_FIELDS = {"a strip's dB": ".desk-strip .desk-strip-db.value-field", "Master's": ".volume-desk .value-field",
                "a dial's in the panel": "#desk-panel .value-field.desk-dial-value"}


@pytest.mark.parametrize("skin", ["rack", "glass"])
def test_a_refused_level_on_the_desk_is_in_the_refused_tone(browser, tmp_path, skin):  # noqa: F811
    """#505's review: Glass's lens words on a strip's dB match style.css's
    own rule for it, one more class than `.value-field.bad`, so a refused
    level kept its tone only by Glass's rule for a refused strip, which no
    test held. And its edge: a field is refused only while it is typed
    into, and the focus's edge (the accent's on a strip in Rack, the
    orchid on any in Glass) drew over the refused one, so it was never
    seen. Something unreadable typed into a strip's dB and Master's and
    entered, in each skin: the field refused and still typed into, its
    words and its edge the refused tone."""
    refused = rgb(declared(sheet("skins/rack.css"))["--refused"].strip())
    with Served(root=delay_root(tmp_path)) as s:
        page = glass_desk(browser, s, skin=skin)
        p = page.page
        got = {}
        for name in ("a strip's dB", "Master's"):
            field = p.locator(VALUE_FIELDS[name]).first
            field.click()
            field.fill("abc")
            field.press("Enter")
            expect(field).to_have_class(re.compile(r"\bbad\b"))
            expect(field).to_have_attribute("aria-invalid", "true")
            paint = field.evaluate(FIELD_PAINT)
            got[name] = (paint["focused"], paint["color"], paint["border"])
            field.press("Escape")
        page.close()
    want = (True, refused, [refused] * 4)
    assert got == {"a strip's dB": want, "Master's": want}


@pytest.mark.parametrize("skin", ["rack", "glass"])
def test_a_value_field_typed_into_is_on_the_skin_s_ground(browser, tmp_path, skin):  # noqa: F811
    """#505's review: in Glass a strip's level typed into took Rack's ground
    (style.css's `.value-field:focus`), and Master's kept its lens. Each
    value field on the desk typed into, a strip's, Master's and a dial's in
    the panel, in each skin: on one ground, Rack's in Rack and a solid lens
    in Glass."""
    names = declared(sheet("skins/rack.css")) | declared(sheet("skins/glass.css"))
    ground = rgb(names["--ground" if skin == "rack" else "--lens-solid"].strip())
    with Served(root=delay_root(tmp_path)) as s:
        page = glass_desk(browser, s, skin=skin)
        p = page.page
        got = {}
        for name, sel in VALUE_FIELDS.items():
            if name == "a dial's in the panel":
                p.locator('.desk-unit[data-unit="overdrive"] .desk-more').click()
                expect(p.locator(".desk-panel-name")).to_have_text("overdrive")
            field = p.locator(sel).first
            field.click()
            expect(field).to_be_focused()
            got[name] = field.evaluate(FIELD_PAINT)["ground"]
            field.press("Escape")
        page.close()
    assert got == {name: ground for name in VALUE_FIELDS}


def test_the_desk_s_fields_in_glass_are_in_glass_s_words(browser, tmp_path):  # noqa: F811
    """#501's review: the panel's selects, a new rig's fields, the
    visualiser's settings in Help and the value fields (a dial's, a
    strip's dB, Master's) drew Rack's near-white over Glass's lenses, and
    every placeholder Chromium's grey. Over the same states, each field's
    words, a value or a placeholder, in one of Glass's colours."""
    own = glass_colours()
    with Served(root=delay_root(tmp_path)) as s:
        found, _, unseen = each_desk_field(browser, s, "glass")
    assert unseen == [], "checked too little"
    bad = sorted({(f["what"].split(" < ")[0], f["placeholder"], css_colour(f["colour"]))
                  for _, f in found if canonical(css_colour(f["colour"])) not in own})
    assert bad == [], "\n".join(map(str, bad))


def css_colour(channels):
    """A colour read as numbers (`FIELDS`), as getComputedStyle writes it."""
    if len(channels) == 3:
        return "rgb({}, {}, {})".format(*channels)
    return "rgba({}, {}, {}, {})".format(*channels)
