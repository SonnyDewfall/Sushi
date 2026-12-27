"""The screenshots the user guides show (docs/guide/img/), taken afresh.

Not a test: run it by hand after the page changes, from `tool/`:

    PYTHONPATH=src:tests python tests/guide_shots.py                  # every picture
    PYTHONPATH=src:tests python tests/guide_shots.py desk_shots setlists   # only these

A picture is named by the function that takes it (desk_shots, setlists,
start_a_rig, new_rig, shaping, add_a_plugin, saving, channel, pedals); a name
it does not know is refused with the list.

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
the pedals', the checkouts' without one) GET /record is answered as a
recorder ready, as `test_ui_desk.py`'s `recorder_ready` does, so a picture
of something else does not show a red Record lamp that the stand-in, not the
page, caused; the answer is the real recorder's for the stand-in's rig
(`READY`), so the Record plate reads as it does in desk.png. The takes
folder's path would be a temporary one, so no picture shows it.

Nothing in a picture depends on when or where it is taken: the free space
the takes folder reports is fixed (`doctor.free_bytes`, 50 GB: "9 h left"),
the saves in save-and-revert.png are made at fixed times and its commit with
fixed dates (so the same hash), and that page's time zone is fixed and its
clock set to a fixed time and left to run (`desk`'s `now`). Each picture waits for what it shows, not for a time, but for
`STILL`, which lets the keys' 40 ms travel and a panel's opening finish.

Kept few on purpose: about one a guide, and only where a picture says what
the steps cannot. A guide's text names every control it uses, so a picture
that has aged is an inconvenience and not a wrong instruction.
"""

from __future__ import annotations

import re
import sys
import time
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

import os
from datetime import datetime, timezone

from sushi_rig import doctor, saves, transport
from ui_fake import RIG_FILE, Served, UiLifecycle, fixture_library

OUT = Path(__file__).resolve().parents[2] / "docs" / "guide" / "img"
LAPTOP = {"width": 1280, "height": 800}
PHONE = {"width": 390, "height": 844}
# What a condition waited for cannot show: a key's travel, a panel opening.
STILL = 0.4
RIGS = ("clean", "electric-delay", "fuzz-lead")
FRIDAY = ("kind: setlist\nschema_version: 1\nsongs:\n- rig: electric_board\n  name: Opener\n- rig: clean\n"
          "- rig: electric-delay\n- rig: fuzz-lead\n  name: Closer\n")


class GraphAsWritten(dict):
    """Every port of the live graph is its own name, as tests/conftest.py has it."""

    def get(self, port, default=None):
        return [port]


transport._live_jack_names = lambda: GraphAsWritten()
# The takes folder's free space, whatever the disk the pictures are taken on.
doctor.free_bytes = lambda path: (50_000_000_000, "")

# GET /record, answered for a stand-in with no recorder: the real recorder's
# idle answer for the stand-in's rig (taken from `Served(record=True)`), with
# the takes folder's path left out of every picture anyway.
READY = {"ok": True, "state": "idle", "doing": None, "rate": 48000, "bytes_per_second": 1536000, "names": [],
         "stems": [{"file": "board.wav", "channel": "board", "tap": "processed", "channels": 2},
                   {"file": "board-dry.wav", "channel": "board", "tap": "dry", "channels": 1},
                   {"file": "vocal.wav", "channel": "vocal", "tap": "processed", "channels": 2},
                   {"file": "vocal-dry.wav", "channel": "vocal", "tap": "dry", "channels": 1},
                   {"file": "master.wav", "channel": "master", "tap": "processed", "channels": 2}],
         "takes_dir": "/takes", "default_name": "electric_board-2026-12-05-take-01",
         "space": {"free_bytes": 50_000_000_000, "bytes_per_second": 1536000, "seconds_left": 32552,
                   "dir": "/takes", "problem": None}}

# save-and-revert.png: its two saves, its commit and the page's clock.
SAVED_AT = (datetime(2026, 12, 5, 20, 14, tzinfo=timezone.utc), datetime(2026, 12, 5, 20, 31, tzinfo=timezone.utc))
COMMITTED = "2026-12-01T18:00:00+00:00"
NOW = "2026-12-05T21:00:00Z"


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


# The rig's laptop draws WebGL on its GPU; headless Chromium draws it in
# software (SwiftShader), which the page reads as it loads and fades the
# Load plate's key for. Renamed, as test_ui_visualiser.py's GPU does, so the
# key reads as it does on the laptop.
GPU = """(() => { const real = WebGL2RenderingContext.prototype.getParameter;
  WebGL2RenderingContext.prototype.getParameter = function (p) {
    return p === 0x9246 ? 'Test GPU (renamed by the guide pictures)' : real.call(this, p); }; })();"""


def desk(browser, served, size=LAPTOP, edit=False, ready=False, up=True, tuner=False, now=None):
    """The desk over `served`, drawn: in Play, or in Edit where `edit`. The
    visualiser is on, as it is on a laptop, but kept to its longest idle
    time (600 s), so it never covers a picture and the Load plate's key
    reads as it would, ready with a rig up and faded with none. Waits
    until what every picture shows is drawn: the rig (`up`: up, else off),
    its load, the Record plate ready, and the tuner's note (`tuner`). `now`:
    the page's clock set there, in UTC, and left running. A clock held still
    (`set_fixed_time`) stops the page reading GET /live again after a change,
    so a dial turned is never counted as unsaved and Save never lights. A
    time ago is rounded to the minute (`agoText`'s `Math.round`), so "46 min
    ago" holds for 30 s after `now`, and a picture takes a few."""
    context = browser.new_context(viewport=size, device_scale_factor=2, timezone_id="UTC" if now else None)
    if now:
        context.clock.set_system_time(now)
    context.add_init_script(GPU)
    page = context.new_page()
    page.errors = []
    page.on("pageerror", lambda e: page.errors.append(str(e)))
    if ready:
        page.route("**/record", lambda route: route.fulfill(json=READY)
                   if route.request.method == "GET" else route.continue_())
    page.goto(served.url + "/")
    page.evaluate("() => localStorage.setItem('sushi-rig.visualiser', JSON.stringify({ on: true, idle: 600 }))")
    page.evaluate(f"() => localStorage.setItem('sushi-rig.locked', '{'off' if edit else 'on'}')")
    page.reload()
    if up:
        expect(page.locator(".desk-rig-word")).to_have_text(re.compile(r"^Up "))
        expect(page.locator(".desk-load-value")).to_have_text(re.compile(r"^\d+%$"))
        expect(page.locator(".desk-rec-state")).to_have_text(re.compile(r"^Ready · take 01$"))
        expect(page.locator(".desk-rec-foot")).to_have_text(re.compile(r"^5 stems · 9 h left$"))
    else:
        expect(page.locator(".desk-power")).to_have_text("Start")
    if size == LAPTOP:
        expect(page.locator(".desk-vis-key")).to_have_attribute("aria-disabled", "false" if up else "true")
    if tuner:
        expect(page.locator(".desk-tuner-note")).to_have_text("A")
    time.sleep(STILL)
    return context, page


def opener(page, which):
    """What opens a tab of the panel: the Rig plate's name ("rig"), the Song
    plate ("song"), Add ("add"), the message line ("msg"), the Record plate
    ("takes"), the Pedals lamp ("pedals") or the Load plate ("load")."""
    page.locator(f'[data-opener="{which}"]').evaluate("(e) => e.click()")
    expect(page.locator("#desk-panel")).to_be_visible()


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
        context, page = desk(browser, served, tuner=True)
        expect(page.locator(".desk-song-count")).to_contain_text("friday")
        shoot(page, "desk.png")
        context.close()
        context, page = desk(browser, served, PHONE, tuner=True)
        expect(page.locator(".desk-song-count")).to_contain_text("friday")
        shoot(page, "desk-phone.png")
        context.close()

        # Recording: a take 47 seconds in. The stand-in's clock is the
        # recorder's, so the time is set, not waited for.
        context, page = desk(browser, served, tuner=True)
        page.locator(".desk-rec").click()
        expect(page.locator(".desk-rec-state")).to_have_text(re.compile(r"^Recording"))
        served.recorder.clock.advance(47)
        expect(page.locator(".desk-rec-time")).to_have_text(re.compile(r"0:47"))
        time.sleep(STILL)
        shoot(page, "recording.png")
        page.locator(".desk-rec").click()
        expect(page.locator(".desk-rec-state")).to_have_text(re.compile(r"^Ready"))
        context.close()


@picture
def setlists(browser, shoot):
    """The Setlists tab, friday playing, in Edit; and on a phone, in Play."""
    with Served(save=True) as served:
        checkout(served)
        served.rig.tuner = 438.0
        for size, name, edit in ((LAPTOP, "setlists.png", True), (PHONE, "setlists-phone.png", False)):
            context, page = desk(browser, served, size, edit=edit, ready=True, tuner=True)
            opener(page, "song")
            expect(page.locator('#desk-panel [data-key^="s:go:"]')).to_have_count(4)
            time.sleep(STILL)
            shoot(page, name)
            context.close()


@picture
def start_a_rig(browser, shoot):
    """No rig up, nothing kept in this browser: Start opens the Rigs tab."""
    with Served(lifecycle=UiLifecycle(up=None)) as served:
        context, page = desk(browser, served, up=False)
        page.locator(".desk-power").click()
        expect(page.locator("#desk-panel .desk-lib-rigs")).to_be_visible()
        expect(page.locator('#desk-panel [data-key^="r:go:"]').first).to_be_visible()
        time.sleep(STILL)
        shoot(page, "start-a-rig.png")
        context.close()


@picture
def new_rig(browser, shoot):
    """In Edit, the Rigs tab's New rig: its form, a name typed and Channel 1
    filled from the machine file's first input, from Rig name to Create."""
    with Served(save=True) as served:
        checkout(served, setlist=False)
        context, page = desk(browser, served, edit=True, ready=True)
        opener(page, "rig")
        key(page, "r:newrig").click()
        form = page.locator("#desk-panel .desk-newrig")
        expect(form).to_be_visible()
        expect(page.get_by_label("Channel 1 input")).to_have_value("guitar-in")
        page.get_by_label("Rig name").fill("two-guitars")
        expect(page.locator('[data-check="new-rig-name"]')).to_have_text("")
        expect(page.get_by_role("button", name="Create two-guitars")).to_be_visible()
        page.get_by_label("Rig name").blur()
        form.locator(".save-acts").evaluate("(e) => e.scrollIntoView({ block: 'end' })")
        # The panel at 1280x800 is 8 px short of holding the row of Close
        # form, Save as… and Revert… and Create whole at once, so the row,
        # half under the tabs at the form's end, is left out: the picture
        # starts below it, at Rig name, and ends below Create.
        whole = """(e) => { const s = e.closest('.desk-panel-scroll').getBoundingClientRect(), r = e.getBoundingClientRect();
          return r.top >= s.top && r.bottom <= s.bottom; }"""
        assert page.get_by_role("button", name="Create two-guitars").evaluate(whole), "Create is whole"
        # The Rigs tab's keys are two rows now: New rig's, and Set up
        # inputs and devices… under it. The picture starts below both.
        plate, row = rack(page), key(page, "r:setup").bounding_box()
        top = row["y"] + row["height"] + 4
        time.sleep(STILL)
        shoot(page, "new-rig.png", clip={**plate, "y": top, "height": plate["y"] + plate["height"] - top})
        context.close()


@picture
def shaping(browser, shoot):
    """In Edit, the overdrive's More: all its controls in the panel; and the
    amp's own More, its model and levels."""
    with Served(amp=True) as served:
        served.rig.tuner = 438.0
        context, page = desk(browser, served, edit=True, ready=True, tuner=True)
        page.locator('button[aria-label="All of overdrive\'s controls"]').click()
        expect(page.locator("#desk-panel .knobs").first).to_be_visible()
        time.sleep(STILL)
        shoot(page, "shaping-a-sound.png")
        page.keyboard.press("Escape")
        expect(page.locator("#desk-panel")).to_be_hidden()
        page.locator("button.desk-amp-more").click()
        expect(page.locator("#desk-panel .desk-amp-bar")).to_be_visible()
        time.sleep(STILL)
        shoot(page, "amp.png", clip=rack(page))
        context.close()


@picture
def add_a_plugin(browser, shoot):
    """In Edit, Add: the Plugins tab, adding after the delay."""
    with Served(save=True, library=fixture_library) as served:
        context, page = desk(browser, served, edit=True, ready=True)
        opener(page, "add")
        expect(page.locator("#desk-panel .desk-lib-item").first).to_be_visible()
        time.sleep(STILL)
        shoot(page, "add-a-plugin.png", clip=rack(page))
        context.close()


@picture
def saving(browser, shoot):
    """Two saves and a change since, the Rigs tab's Revert… open: the saves
    made at `SAVED_AT`, the commit at `COMMITTED`, the page's clock at
    `NOW`."""
    times = iter(SAVED_AT)
    keep = saves.keep
    saves.keep = lambda root, rig, data, said, now=None, **kw: keep(root, rig, data, said, now=now or next(times, None), **kw)
    dates = {k: os.environ.get(k) for k in ("GIT_AUTHOR_DATE", "GIT_COMMITTER_DATE")}
    os.environ.update({k: COMMITTED for k in dates})
    try:
        with Served(save=True) as served:
            for k, v in dates.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
            checkout(served, setlist=False)
            context, page = desk(browser, served, edit=True, ready=True, now=NOW)
            dial = page.locator('.desk-dial[aria-label="overdrive Drive"]')
            for n, steps in enumerate((3, -6), start=1):
                dial.focus()
                for _ in range(abs(steps)):
                    page.keyboard.press("ArrowUp" if steps > 0 else "ArrowDown")
                expect(page.locator(".desk-save")).to_have_class(re.compile(r"\blit\b"))
                page.locator(".desk-save").click()
                expect(page.locator(".desk-save")).not_to_have_class(re.compile(r"\blit\b"))
            dial.focus()
            page.keyboard.press("ArrowUp")
            expect(page.locator(".desk-save")).to_have_class(re.compile(r"\blit\b"))
            opener(page, "rig")
            key(page, "r:open:revert").click()
            expect(page.locator("#desk-panel .desk-lib-revert")).to_be_visible()
            expect(page.locator('#desk-panel [data-key^="r:rev:"]')).to_have_count(3)
            time.sleep(STILL)
            shoot(page, "save-and-revert.png", clip=rack(page))
            context.close()
    finally:
        saves.keep = keep
        for k, v in dates.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


@picture
def channel(browser, shoot):
    """In Edit, the vocal strip's More: its input, order, reload, load, amp,
    remove and pedal."""
    with Served(save=True, pedals=True) as served:
        checkout(served, setlist=False)
        served.rig.tuner = 438.0
        context, page = desk(browser, served, edit=True, ready=True, tuner=True)
        page.locator('button[aria-label="vocal: input, order, load, remove"]').click()
        expect(page.locator("#desk-panel .desk-chan")).to_be_visible()
        expect(page.locator("#desk-panel .desk-chan-reload-well")).to_have_text("No change")
        time.sleep(STILL)
        shoot(page, "channel.png")
        context.close()


@picture
def pedals(browser, shoot):
    """In Edit, A assigned to turn the overdrive on and off, from the
    overdrive's pedal key; its popover open. The assignment's write draws
    the rack again, which can close the popover: it is opened again, by its
    key, until it shows A."""
    with Served(save=True, pedals=True) as served:
        context, page = desk(browser, served, edit=True, ready=True)
        pedal = page.locator('button[aria-label^="Pedal for overdrive"]')
        pop = page.locator(".desk-pedal-pop select").first
        pedal.click()
        expect(pop).to_be_visible()
        pop.select_option(label="A")
        expect(page.locator('button[aria-label^="Pedal for overdrive: A"]')).to_be_visible()
        shows_a = "(e) => e.selectedOptions.length > 0 && e.selectedOptions[0].textContent.trim() === 'A'"
        for _ in range(3):
            if pop.is_visible() and pop.evaluate(shows_a):
                break
            if not pop.is_visible():
                pedal.click()
            page.wait_for_timeout(300)
        expect(pop).to_be_visible()
        assert pop.evaluate(shows_a), "the popover shows A"
        time.sleep(STILL)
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
