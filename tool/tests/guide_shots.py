"""The screenshots the user guides show (docs/guide/img/), taken afresh.

Not a test: run it by hand after the page changes, from `tool/`:

    PYTHONPATH=src:tests python tests/guide_shots.py            # every picture
    PYTHONPATH=src:tests python tests/guide_shots.py desk setlists   # only these

Each picture is the real page, the desk, served by a real agent over the
stand-in rig of `ui_fake.py` and driven with Playwright's Chromium (the
`ui-test` extra), at a laptop's size (1280x800) or a phone's (390x844), at
twice the screen's density so the text stays sharp. Nothing is drawn on or
edited afterwards. A picture is the whole window, or a clip of one part of
it, never a window of another size.

What the stand-in invents (the rig, its plugins, the amp's models, the port
names) is in `ui_fake.py`'s docstring. Added here, as `take_shots.py` of
the UI review of 30 Nov 2026 has them: three more rigs beside
electric_board, a setlist `friday` of four songs, a tuner reading of 438 Hz,
and every port of the live graph named as written (as `conftest.py` does),
so the recorder can plan a take. Where a stand-in has no recorder (the amp's,
the pedals') GET /record is answered as a recorder ready, as
`test_ui_desk.py`'s `recorder_ready` does, so a picture of something else
does not show a red Record lamp that the stand-in, not the page, caused.
The takes folder's path would be a temporary one, so no picture shows it.

Kept few on purpose: about one a guide, and only where a picture says what
the steps cannot. A guide's text names every control it uses, so a picture
that has aged is an inconvenience and not a wrong instruction.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

from sushi_rig import transport
from ui_fake import RIG_FILE, Served, UiLifecycle, fixture_library

OUT = Path(__file__).resolve().parents[2] / "docs" / "guide" / "img"
LAPTOP = {"width": 1280, "height": 800}
PHONE = {"width": 390, "height": 844}
# Long enough for the page's poll to have drawn what was done.
SETTLE = 1.6
RIGS = ("clean", "electric-delay", "fuzz-lead")
FRIDAY = ("kind: setlist\nschema_version: 1\nsongs:\n- rig: electric_board\n  name: Opener\n- rig: clean\n"
          "- rig: electric-delay\n- rig: fuzz-lead\n  name: Closer\n")


class GraphAsWritten(dict):
    """Every port of the live graph is its own name, as tests/conftest.py has it."""

    def get(self, port, default=None):
        return [port]


transport._live_jack_names = lambda: GraphAsWritten()


def checkout(served, setlist=True):
    """More rigs beside the stand-in's own, and `friday`, playing from song 1."""
    rigs = served.save.root / "config" / "rigs"
    for name in RIGS:
        (rigs / f"{name}.yaml").write_text(RIG_FILE)
    if setlist:
        lists = served.save.root / "config" / "setlists"
        lists.mkdir(parents=True, exist_ok=True)
        (lists / "friday.yaml").write_text(FRIDAY)
        served.save.keep_setlist(("friday", 0))


def desk(browser, served, size=LAPTOP, edit=False, ready=False):
    """The desk over `served`, drawn: in Play, or in Edit where `edit`. The
    visualiser is off in this browser, so it never covers a picture."""
    context = browser.new_context(viewport=size, device_scale_factor=2)
    page = context.new_page()
    page.errors = []
    page.on("pageerror", lambda e: page.errors.append(str(e)))
    if ready:
        page.route("**/record", lambda route: route.fulfill(json={"ok": True, "state": "idle", "stems": []})
                   if route.request.method == "GET" else route.continue_())
    page.goto(served.url + "/")
    page.evaluate("() => localStorage.setItem('sushi-rig.visualiser', JSON.stringify({ on: false }))")
    page.evaluate(f"() => localStorage.setItem('sushi-rig.locked', '{'off' if edit else 'on'}')")
    page.reload()
    page.wait_for_selector(".desk-load-value")
    time.sleep(SETTLE)
    return context, page


def opener(page, which):
    """What opens a tab of the panel: the Rig plate's name ("rig"), the Song
    plate ("song"), Add ("add"), the message line ("msg"), the Record plate
    ("takes"), the Pedals lamp ("pedals") or the Load plate ("load")."""
    page.locator(f'[data-opener="{which}"]').evaluate("(e) => e.click()")
    page.wait_for_selector("#desk-panel")
    time.sleep(SETTLE)


def key(page, name):
    return page.locator(f'[data-key="{name}"]')


def rack(page):
    """A clip of the rack's plate, where the panel opens."""
    box = page.locator(".desk-rack-frame").first.evaluate(
        "(e) => { const r = e.closest('.desk-plate').getBoundingClientRect(); return {x: r.x, y: r.y, width: r.width, height: r.height}; }")
    return {"x": box["x"], "y": box["y"], "width": box["width"], "height": box["height"]}


PICTURES = {}


def picture(fn):
    PICTURES[fn.__name__] = fn
    return fn


@picture
def desk_shots(browser, shoot):
    """The desk in Play, a rig up and a setlist playing, on a laptop and a phone."""
    with Served(save=True, record=True) as served:
        checkout(served)
        served.rig.tuner = 438.0
        context, page = desk(browser, served)
        page.wait_for_selector(".desk-rec-well:has-text('Ready')")
        time.sleep(SETTLE)
        shoot(page, "desk.png")
        context.close()
        context, page = desk(browser, served, PHONE)
        shoot(page, "desk-phone.png")
        context.close()

        # Recording: a take 47 seconds in. The stand-in's clock is the
        # recorder's, so the time is set, not waited for.
        context, page = desk(browser, served)
        page.wait_for_selector(".desk-rec-well:has-text('Ready')")
        page.locator(".desk-rec").click()
        page.wait_for_selector(".desk-rec-well:has-text('Recording')")
        served.recorder.clock.advance(47)
        time.sleep(SETTLE)
        shoot(page, "recording.png")
        page.locator(".desk-rec").click()
        page.wait_for_selector(".desk-rec-well:has-text('Ready')")
        context.close()


@picture
def setlists(browser, shoot):
    """The Setlists tab, friday playing, in Edit; and on a phone, in Play."""
    with Served(save=True) as served:
        checkout(served)
        served.rig.tuner = 438.0
        context, page = desk(browser, served, edit=True, ready=True)
        opener(page, "song")
        shoot(page, "setlists.png")
        context.close()
        context, page = desk(browser, served, PHONE, ready=True)
        opener(page, "song")
        shoot(page, "setlists-phone.png")
        context.close()


@picture
def start_a_rig(browser, shoot):
    """No rig up, nothing kept in this browser: Start opens the Rigs tab."""
    with Served(lifecycle=UiLifecycle(up=None)) as served:
        context, page = desk(browser, served)
        page.locator(".desk-power").click()
        page.wait_for_selector("#desk-panel .desk-lib-rigs")
        time.sleep(SETTLE)
        shoot(page, "start-a-rig.png")
        context.close()


@picture
def shaping(browser, shoot):
    """In Edit, the overdrive's More: all its controls in the panel; and the
    amp's own More, its model and levels."""
    with Served(amp=True) as served:
        served.rig.tuner = 438.0
        context, page = desk(browser, served, edit=True, ready=True)
        page.locator('button[aria-label="All of overdrive\'s controls"]').click()
        page.wait_for_selector("#desk-panel .desk-panel-body")
        time.sleep(SETTLE)
        shoot(page, "shaping-a-sound.png")
        page.keyboard.press("Escape")
        page.locator("button.desk-amp-more").click()
        page.wait_for_selector("#desk-panel .desk-amp-bar")
        time.sleep(SETTLE)
        shoot(page, "amp.png", clip=rack(page))
        context.close()


@picture
def add_a_plugin(browser, shoot):
    """In Edit, Add: the Plugins tab, adding after the delay."""
    with Served(save=True, library=fixture_library) as served:
        context, page = desk(browser, served, edit=True, ready=True)
        opener(page, "add")
        page.wait_for_selector("#desk-panel .desk-lib-item")
        time.sleep(SETTLE)
        shoot(page, "add-a-plugin.png", clip=rack(page))
        context.close()


@picture
def saving(browser, shoot):
    """Two saves and a change since, the Rigs tab's Revert… open. (No picture
    of New rig's form: in the panel its fields are drawn far taller than
    they should be, a fault of the page to mend before it is pictured.)"""
    with Served(save=True) as served:
        checkout(served, setlist=False)
        context, page = desk(browser, served, edit=True, ready=True)
        dial = page.locator('.desk-dial[aria-label="overdrive Drive"]')
        for steps in (3, -6):
            dial.focus()
            for _ in range(abs(steps)):
                page.keyboard.press("ArrowUp" if steps > 0 else "ArrowDown")
            time.sleep(SETTLE)
            page.locator(".desk-save").click()
            time.sleep(SETTLE)
        dial.focus()
        page.keyboard.press("ArrowUp")
        time.sleep(SETTLE)
        opener(page, "rig")
        key(page, "r:open:revert").click()
        page.wait_for_selector("#desk-panel .desk-lib-revert")
        time.sleep(SETTLE)
        shoot(page, "save-and-revert.png", clip=rack(page))
        context.close()


@picture
def channel(browser, shoot):
    """In Edit, the vocal strip's More: its input, order, reload, load, amp,
    remove and pedal."""
    with Served(save=True, pedals=True) as served:
        checkout(served, setlist=False)
        served.rig.tuner = 438.0
        context, page = desk(browser, served, edit=True, ready=True)
        page.locator('button[aria-label="vocal: input, order, load, remove"]').click()
        page.wait_for_selector("#desk-panel .desk-chan")
        time.sleep(SETTLE)
        shoot(page, "channel.png")
        context.close()


@picture
def pedals(browser, shoot):
    """In Edit, A assigned to turn the overdrive on and off, from the
    overdrive's pedal key; its popover open."""
    with Served(save=True, pedals=True) as served:
        context, page = desk(browser, served, edit=True, ready=True)
        page.locator('button[aria-label^="Pedal for overdrive"]').click()
        page.wait_for_selector(".desk-pedal-pop select")
        page.locator(".desk-pedal-pop select").first.select_option("A")
        page.wait_for_selector('button[aria-label^="Pedal for overdrive: A"]')
        time.sleep(SETTLE)
        if not page.locator(".desk-pedal-pop select").first.is_visible():
            page.locator('button[aria-label^="Pedal for overdrive"]').click()
            time.sleep(SETTLE)
        shoot(page, "pedals.png", clip=rack(page))
        context.close()


def main(only: list[str]) -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    unknown = [name for name in only if name not in PICTURES]
    if unknown:
        print(f"no such pictures: {', '.join(unknown)}; there are {', '.join(PICTURES)}", file=sys.stderr)
        return 2
    made, failed = [], []

    def shoot(page, name, **how):
        page.screenshot(path=str(OUT / name), **how)
        wide = page.evaluate("() => document.documentElement.scrollWidth")
        errors = getattr(page, "errors", [])
        made.append((name, wide, errors))

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            for name, fn in PICTURES.items():
                if only and name not in only:
                    continue
                try:
                    fn(browser, shoot)
                except Exception as e:  # one picture failing does not stop the rest
                    failed.append((name, repr(e)[:400]))
        finally:
            browser.close()
    for name, wide, errors in made:
        print(OUT / name, f"(page {wide}px wide)", f"ERRORS {errors}" if errors else "")
    for name, why in failed:
        print(f"FAILED {name}: {why}", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
