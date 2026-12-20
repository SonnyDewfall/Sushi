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
Help, and skin.js's list and width agreeing with rig.js's. That moving the
paint into the skin changed no pixel was checked once, by screenshots and
every element's computed style before and after (MANIFEST.md), and is not
something a test here holds; the desk's layout tests hold where everything
is, and those marked so (conftest.py, `desk_skin`) hold it in each skin.
"""

from __future__ import annotations

import pytest

pytest.importorskip("aiohttp")

from sushi_rig.ui import UI_DIR  # noqa: E402

import hashlib  # noqa: E402
import re  # noqa: E402
import time  # noqa: E402

from test_ui import blank, browser, call, expect, rigjs, served, ui_agent  # noqa: E402,F401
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


@pytest.mark.parametrize("stored", ["glass", "rack"])
def test_a_lamp_that_is_off_says_its_name_dimmer_than_one_that_is_on(browser, served, stored):  # noqa: F811
    """Glass lit every lamp's label as brightly as an "ok" lamp's (review of
    #374): an off lamp's is the lens's dimmer words, as Rack's is muted."""
    context, page = glass_page(browser, served, stored)
    words = lamp_words(page)
    on = {colour for state, colour in words if state == "ok"}
    off = {colour for state, colour in words if state == "off"}
    assert len(on) == 1 and len(off) == 1 and on != off, words
    if stored == "glass":
        names = glass_names()
        assert (on, off) == ({rgb(names["--lens-text"])}, {rgb(names["--lens-text-dim"])}), words
    context.close()


def luminance(hex_colour):
    channels = [int(hex_colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    high, low = sorted((luminance(a), luminance(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def test_glass_s_focus_ring_is_3_to_1_against_the_named_colours():
    """The accent's amber was lost in a sun-lit key's glow (review of #374).
    Glass's ring is 3:1 or more against the named colours: the sun, lime and
    aqua it lights keys with, and the sea. Not coral (1.49), and not the page
    as drawn: a ring 2 px off a key lies in its glow or on the glass, a blend
    of the two, against which it was about 1.05 to 1.6 for most rings drawn
    outside a key (the song well's 2.23; rings drawn inside a key about 3.1
    to 3.3; review of #389). There it is told by its hue, which no gel has."""
    names = glass_names()
    ring = names["--orchid"].strip()
    assert {name: round(contrast(ring, names[name].strip()), 2) for name in ("--sun", "--lime", "--aqua", "--sea")
            if contrast(ring, names[name].strip()) < 3} == {}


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


def test_glass_rings_in_orchid_wherever_style_css_rings_in_the_accent():
    style = (UI_DIR / "style.css").read_text(encoding="utf-8")
    glass = (UI_DIR / "skins" / "glass.css").read_text(encoding="utf-8")
    accent = rings(style, "--accent")
    assert accent and sorted(accent - rings(glass, "--orchid")) == []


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


def test_a_sun_lit_key_s_focus_ring_is_glass_s_own(browser, served):  # noqa: F811
    """Drawn: Play, lit in the sun, focused from the keyboard, rings in
    orchid in Glass, and in the accent in Rack."""
    rack = dict(re.findall(r"(--[\w-]+)\s*:\s*([^;]+);", (UI_DIR / "skins" / "rack.css").read_text(encoding="utf-8")))
    for stored, name, names in (("glass", "--orchid", glass_names()), ("rack", "--accent", rack)):
        context, page = glass_page(browser, served, stored)
        play = page.locator(".desk-play.lit")
        expect(play).to_have_count(1)
        play.focus()
        ring = play.evaluate("(e) => [e.matches(':focus-visible'), getComputedStyle(e).outlineStyle, "
                             "getComputedStyle(e).outlineColor]")
        assert ring == [True, "solid", rgb(names[name].strip())], (stored, ring)
        context.close()
