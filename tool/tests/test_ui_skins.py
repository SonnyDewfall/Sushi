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
import struct  # noqa: E402
import time  # noqa: E402
import zlib  # noqa: E402

from sushi_rig import agent_client  # noqa: E402
from test_ui import Page, blank, browser, call, expect, rigjs, served, ui_agent  # noqa: E402,F401
from test_ui_desk_panel import delay_root  # noqa: E402
from ui_fake import Served, UiRig  # noqa: E402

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


def test_a_sun_lit_key_s_focus_ring_is_glass_s_own(browser, served):  # noqa: F811
    """Drawn: Play, lit in the sun, focused from the keyboard, rings in
    Glass's three bands over its own shadows, its outline transparent; in
    Rack, in an outline in the accent."""
    rack = dict(re.findall(r"(--[\w-]+)\s*:\s*([^;]+);", (UI_DIR / "skins" / "rack.css").read_text(encoding="utf-8")))
    for stored in ("glass", "rack"):
        context, page = glass_page(browser, served, stored)
        play = page.locator(".desk-play.lit")
        expect(play).to_have_count(1)
        own = play.evaluate("(e) => getComputedStyle(e).boxShadow")
        page.keyboard.press("Shift")
        play.focus()
        page.wait_for_timeout(100)  # style.css's 40 ms on a key's shadow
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

def glass_desk(browser, s, width=1280, height=800):  # noqa: F811
    page = Page(browser, s.url + "/#desk", width=width, height=height)
    p = page.page
    p.evaluate("""() => { localStorage.setItem('sushi-rig.skin', 'glass');
      localStorage.setItem('sushi-rig.visualiser', JSON.stringify({ on: false }));
      localStorage.setItem('sushi-rig.locked', 'off'); }""")
    p.reload()
    expect(p.locator(".desk-rig-word")).to_have_text(re.compile(r"^Up "))
    expect(p.locator(".desk-unit .desk-unit-name")).to_have_text(["overdrive", "octave", "delay"])
    assert "sea.jpg" in p.evaluate("() => getComputedStyle(document.documentElement).backgroundImage")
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


def drawn_bands(locator):
    """The ring's bands as the focused control draws them: its outline's
    colour where one shows, and each shadow that is only a spread (no
    offset, no blur), a band of a ring."""
    style, width, colour, shadows = locator.evaluate("""(e) => { const cs = getComputedStyle(e);
      const shadows = cs.boxShadow === 'none' ? [] : cs.boxShadow.split(/,(?![^(]*\\))/).map((s) => s.trim());
      return [cs.outlineStyle, cs.outlineWidth, cs.outlineColor, shadows]; }""")
    bands = []
    if style != "none" and width != "0px" and colour.startswith("rgb("):
        bands.append(colour)
    for shadow in shadows:
        found = re.fullmatch(r"(rgb\([^)]*\)) 0px 0px 0px (\d+(?:\.\d+)?)px(?: inset)?", shadow)
        if found and float(found.group(2)) > 0:
            bands.append(found.group(1))
    return [hex_of(int(n) for n in re.findall(r"\d+", band)[:3]) for band in bands]


def ring_on(p, locator, pad=10):
    """What the ring of `locator`, focused from the keyboard, lies on: the
    page's pixels where focusing it changed them, read unfocused. Returns
    the worst, over those pixels, of the best band's contrast there, and
    each band's worst."""
    locator.scroll_into_view_if_needed()
    p.evaluate("() => document.activeElement && document.activeElement.blur()")
    box = locator.bounding_box()
    clip = {"x": box["x"] - pad, "y": box["y"] - pad,
            "width": box["width"] + 2 * pad, "height": box["height"] + 2 * pad}
    before = png_rows(p.screenshot(clip=clip))
    p.keyboard.press("Shift")
    locator.focus()
    assert locator.evaluate("(e) => e.matches(':focus-visible')")
    after = png_rows(p.screenshot(clip=clip))
    bands = drawn_bands(locator)
    p.evaluate("() => document.activeElement && document.activeElement.blur()")
    grounds = {hex_of(b) for row_b, row_a in zip(before, after) for b, a in zip(row_b, row_a)
               if max(abs(x - y) for x, y in zip(b, a)) > 24}
    assert bands and grounds, (bands, len(grounds))
    worst = min(max(contrast(band, ground) for band in bands) for ground in grounds)
    each = {band: round(min(contrast(band, ground) for ground in grounds), 2) for band in bands}
    return round(worst, 2), each


def test_glass_s_focus_ring_reads_at_3_to_1_on_whatever_it_lies_on(browser):  # noqa: F811
    """Measured on the desk as drawn: each pixel a focused control's ring
    covers, read before the focus, is what the ring lies on there (the
    glass, a lens, a key's face, a lit key's glow); against each, one band
    or another of the ring is 3:1 or more. Play lit in the sun, Start lit
    in lime and Mute lit in coral, in whose glows orchid alone was lost, a
    plain key, a lens, a dial, and a key in the mix, ringed inside it."""
    measured = {}
    with Served() as s:
        page = glass_desk(browser, s)
        p = page.page
        p.locator(".desk-play").click()
        expect(p.locator(".desk-play")).to_have_class(re.compile(r"\blit\b"))
        p.mouse.move(0, 0)
        for name, where in (("Play, lit", ".desk-play.lit"), ("a plain key", ".desk-save"),
                            ("a lens", ".desk-song-well"), ("a dial", ".desk-dial"),
                            ("a key in the mix", ".desk-mix .desk-key")):
            measured[name] = ring_on(p, p.locator(where).first)
        agent_client.ask(s.url, "POST", "/rig/mute", {"muted": True})
        expect(p.locator(".desk-mute.lit")).to_have_count(1)
        measured["Mute, lit in coral"] = ring_on(p, p.locator(".desk-mute.lit"))
        agent_client.ask(s.url, "POST", "/rig/mute", {"muted": False})
        agent_client.ask(s.url, "POST", "/rig/down", {})
        expect(p.locator(".desk-power")).to_have_class(re.compile(r"\bgo\b"))
        measured["Start, lit in lime"] = ring_on(p, p.locator(".desk-power.go"))
        page.close()
    assert {name: got for name, got in measured.items() if got[0] < 3} == {}, measured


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


def test_a_focused_control_in_glass_is_the_ring_over_its_own_shadows_and_nothing_moves(browser, tmp_path):  # noqa: F811
    """Every control the desk draws that style.css rings in the accent,
    focused from the keyboard in Glass: its shadow is the ring's bands and
    then its own shadows as they were unfocused (a lit key's glow, a key's
    drop, a lens's shade), the bands inside it where style.css rings it
    inside; its outline transparent; and no element's shadow but its own,
    nor any element's box, changes. Over the desk as drawn, its panel at
    each tab, Mute lit and the rig down."""
    names = glass_names() | rack_names()
    ring, inset = ring_layers(names), ring_layers(names, inset=True)
    bad, seen = [], set()

    def check(p, state):
        p.keyboard.press("Shift")
        got, kinds = p.evaluate(KEEPS, [FOCUSABLE, ring, inset])
        bad.extend([state, *b] for b in got)
        seen.update(kinds)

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
    assert bad == []
    kinds = {".".join(kind.split(".")[:2]).rstrip(".") for kind in seen}
    assert kinds >= {"a.desk-key", "button.desk-key", "button.desk-well", "button.desk-tab", "span.desk-dial",
                     "button.desk-unit-key", "span.desk-ear", "div.desk-fader", "button.desk-panel-tab",
                     "button.desk-hit", "button.desk-light", "button.switch", "select", "select.desk-lib-select",
                     "input.desk-lib-field", "select.desk-vis-pick", "input.desk-vis-idle"}, " ".join(sorted(kinds))
