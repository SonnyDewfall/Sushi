"""Screenshots of the web UI for the UI review of 30 Nov 2026, retaken by hand.

Not a test. The real page, served by a real agent over the fake rig of
tool/tests/ui_fake.py (as tool/tests/guide_shots.py does), driven with
Playwright's Chromium at 1280x800 (laptop) and 390x844 (phone), device scale
factor 1. Run from the repository root, with the agent and ui-test extras
installed (aiohttp, alsa-midi, playwright and its Chromium):

    PYTHONPATH=tool/src:tool/tests python review/ui-2026-11-30/take_shots.py [laptop|phone] [rack_shots|stage_shots|down_shots]

With no argument it takes every shot, into shots/ beside this file. A step
that fails is reported at the end and the others go on.

What the fake invents is in ui_fake.py's docstring. Added here: a fourth
plugin on board named board_x42_compo_cynamic_compressor_stereo (#280's long
name: MDA Delay's ports under the x42 compressor's URI), a tuner reading of
438 Hz, seven more rigs beside electric_board and a twelve-song setlist
friday-crown whose song 7 is a rig that does not exist (as
tool/tests/test_ui_song_band.py has them). The fake's recorder brings a
machine file with no FBV, so the record bar is taken on a server of its own,
and every pedal shot on one with the FBV and no recorder.
"""
import sys, time, traceback, copy
from pathlib import Path
from playwright.sync_api import sync_playwright
from sushi_rig import transport, agent_client
from ui_fake import Served, UiLifecycle, fixture_library, RIG_FILE, MDA_DELAY

class GraphAsWritten(dict):  # as tests/conftest.py: every port is its own name
    def get(self, port, default=None):
        return [port]
transport._live_jack_names = lambda: GraphAsWritten()

OUT = Path(__file__).resolve().parent / "shots"; OUT.mkdir(parents=True, exist_ok=True)
SIZES = {"laptop": (1280, 800), "phone": (390, 844)}
SETTLE = 1.6
LONG = "board_x42_compo_cynamic_compressor_stereo"
RIGS = ("clean", "electric-chorus", "electric-delay", "fuzz-lead", "slapback", "ambient-swell", "vocal-only")
SONGS = ("clean", "electric-chorus", "electric_board", "electric-delay", "fuzz-lead", "slapback", "gone-rig",
         "ambient-swell", "electric_board", "clean", "electric-delay", "vocal-only")
made, failed = [], []

def long_named(rig):
    """A fourth plugin on board with the long name of #280, MDA Delay's ports under an x42 URI."""
    with rig.lock:
        rig.chains["board"].insert(1, LONG)
        rig.info[LONG] = copy.deepcopy(rig.info["delay"])
        rig.bypassed[LONG] = False
        rig.classes[LONG] = {"uri": "http://gareus.org/oss/lv2/darc#stereo", "uid": None, "type": "lv2"}

def checkout(s):
    rigs = s.save.root / "config" / "rigs"
    for name in RIGS:
        (rigs / f"{name}.yaml").write_text(RIG_FILE)
    lists = s.save.root / "config" / "setlists"; lists.mkdir(parents=True, exist_ok=True)
    (lists / "friday-crown.yaml").write_text("kind: setlist\nschema_version: 1\nsongs:\n" + "".join(f"- rig: {r}\n" for r in SONGS))

def served(record=False):
    # The fake's recorder brings a machine file with no FBV, so a server has pedals or a recorder, not both.
    s = Served(save=True, record=True) if record else Served(save=True, pedals=True, library=fixture_library)
    long_named(s.rig); s.rig.tuner = 438.0; checkout(s)
    return s

def open_page(browser, s, where, size, locked=True, column=None):
    w, h = SIZES[size]
    ctx = browser.new_context(viewport={"width": w, "height": h}, device_scale_factor=1)
    p = ctx.new_page(); p.errors = []
    p.on("pageerror", lambda e: p.errors.append(str(e)))
    p.goto(s.url + "/" + where)
    p.evaluate(f"localStorage.setItem('sushi-rig.locked', '{'on' if locked else 'off'}')"
               + (f";localStorage.setItem('sushi-rig.column', '{column}')" if column else ""))
    p.reload(); time.sleep(SETTLE)
    return ctx, p

def shoot(p, name, full=False, **how):
    path = OUT / f"{name}.png"
    p.screenshot(path=str(path), full_page=full, **how)
    sw = p.evaluate("document.documentElement.scrollWidth")
    made.append((path.name, sw, list(p.errors)))

def step(label, fn):
    try:
        fn()
    except Exception:
        failed.append((label, traceback.format_exc(limit=3)[-900:]))

def rack_shots(browser, size):
    s = served()
    try:
        # Locked rack as it opens.
        ctx, p = open_page(browser, s, "#rack", size, locked=True)
        step("rack-locked", lambda: (shoot(p, f"{size}-rack-locked"), shoot(p, f"{size}-rack-locked-full", full=True)))
        if size == "laptop":
            step("header", lambda: shoot(p, f"{size}-header-tuner", clip={"x": 0, "y": 0, "width": 1280, "height": 120}))
        def expand_locked():
            p.locator(f"article.unit[data-unit=overdrive] button.name").first.click(timeout=3000); time.sleep(SETTLE)
            shoot(p, f"{size}-rack-locked-expanded")
        step("expand-locked", expand_locked)
        ctx.close()
        # Unlocked rack.
        ctx, p = open_page(browser, s, "#rack", size, locked=False)
        step("rack-unlocked", lambda: (shoot(p, f"{size}-rack-unlocked"), shoot(p, f"{size}-rack-unlocked-full", full=True)))
        def long_row():
            el = p.locator(f'article.unit[data-unit="{LONG}"]').first
            el.scroll_into_view_if_needed(); time.sleep(0.3)
            shoot(p, f"{size}-rack-long-name")
        step("long-name", long_row)
        def expanded():
            for unit in ("overdrive", LONG):
                # force: on the laptop the long name runs under the knobs, which take the click (#280.5)
                p.locator(f'article.unit[data-unit="{unit}"] button.name').first.click(timeout=3000, force=True)
            time.sleep(SETTLE)
            p.locator('article.unit[data-unit="overdrive"]').first.scroll_into_view_if_needed()
            shoot(p, f"{size}-rack-plugins-expanded"); shoot(p, f"{size}-rack-plugins-expanded-full", full=True)
            p.locator('article.unit[data-unit="overdrive"] button.name').first.click(); time.sleep(SETTLE)
            shoot(p, f"{size}-rack-plugin-collapsed")
        step("expanded", expanded)
        def octave_off_expanded():
            p.locator('article.unit[data-unit="octave"] button.name').first.click(timeout=3000); time.sleep(SETTLE)
            p.locator('article.unit[data-unit="octave"]').first.scroll_into_view_if_needed()
            shoot(p, f"{size}-rack-plugin-off-expanded")
        step("off-expanded", octave_off_expanded)
        def pedal_panel():
            badge = p.locator('.pedal-badge[aria-label^="Pedal for board:"]').first
            badge.scroll_into_view_if_needed(); badge.click(timeout=3000); time.sleep(SETTLE)
            shoot(p, f"{size}-rack-pedal-panel"); shoot(p, f"{size}-rack-pedal-panel-full", full=True)
            p.keyboard.press("Escape"); time.sleep(0.5)
        step("pedal-panel", pedal_panel)
        def plugin_pedal_panel():
            badge = p.locator('.pedal-badge[aria-label^="Pedal for delay:"]').first
            badge.scroll_into_view_if_needed(); badge.click(timeout=3000); time.sleep(SETTLE)
            p.locator('.pedal-panel').first.scroll_into_view_if_needed(); time.sleep(0.3)
            shoot(p, f"{size}-rack-pedal-panel-plugin")
            p.keyboard.press("Escape"); time.sleep(0.5)
        step("pedal-panel-plugin", plugin_pedal_panel)
        def master_tab():
            p.evaluate("window.scrollTo(0,0)")
            p.locator(".tabs button, .tabs [role=tab]").filter(has_text="Master").first.click(timeout=3000); time.sleep(SETTLE)
            shoot(p, f"{size}-rack-master"); shoot(p, f"{size}-rack-master-full", full=True)
            p.locator(".tabs button, .tabs [role=tab]").filter(has_text="vocal").first.click(timeout=3000); time.sleep(SETTLE)
            shoot(p, f"{size}-rack-vocal-tab")
            p.locator(".tabs button, .tabs [role=tab]").filter(has_text="board").first.click(timeout=3000); time.sleep(SETTLE)
        step("master", master_tab)
        def stop_confirm():
            b = p.get_by_role("button", name="Stop electric_board").first
            b.scroll_into_view_if_needed(); b.click(timeout=3000); time.sleep(0.6)
            shoot(p, f"{size}-rack-stop-confirm")
            p.evaluate("window.scrollTo(0,0)"); time.sleep(0.3)
            shoot(p, f"{size}-rack-stop-confirm-top")
            p.locator(".activity .confirm").get_by_role("button", name="No").click(); time.sleep(0.5)
        step("stop-confirm", stop_confirm)
        def save_notice():
            p.evaluate("window.scrollTo(0,0)")
            p.locator("button.save-main").first.click(timeout=3000); time.sleep(SETTLE)
            shoot(p, f"{size}-rack-activity-notice")
        step("save-notice", save_notice)
        def drawer_plugins():
            p.locator("button.add").filter(has_text="Add after delay").first.click(timeout=3000)
            p.wait_for_selector(".lib-entry", timeout=5000); time.sleep(SETTLE)
            shoot(p, f"{size}-library-plugins")
            tab = p.locator(".drawer-sheet").get_by_role("tab", name="Rigs")
            if tab.count() == 0:
                tab = p.locator(".drawer-sheet button").filter(has_text="Rigs")
            tab.first.click(timeout=3000); time.sleep(SETTLE)
            shoot(p, f"{size}-library-rigs")
            p.keyboard.press("Escape"); time.sleep(0.5)
        step("drawer", drawer_plugins)
        ctx.close()
        # Setlist panel (rig column on Setlists), unlocked.
        ctx, p = open_page(browser, s, "#rack", size, locked=False, column="setlists")
        def setlists():
            el = p.locator(".setlist-panel").first; el.scroll_into_view_if_needed(); time.sleep(0.4)
            shoot(p, f"{size}-setlist-panel"); shoot(p, f"{size}-setlist-panel-full", full=True)
            p.locator(".setlist-panel").get_by_role("button", name="Add rigs…").click(timeout=3000); time.sleep(SETTLE)
            shoot(p, f"{size}-setlist-add-rigs")
            p.keyboard.press("Escape"); time.sleep(0.4)
        step("setlists", setlists)
        ctx.close()
        ctx, p = open_page(browser, s, "#rack", size, locked=True, column="setlists")
        step("setlists-locked", lambda: (p.locator(".setlist-panel").first.scroll_into_view_if_needed(), shoot(p, f"{size}-setlist-panel-locked")))
        ctx.close()
        # Blend cuffs: a pedal blend of board and vocal.
        status, body = agent_client.ask(s.url, "POST", "/rig/midi/assign", {"control": "pedal", "blend": ["board", "vocal"]})
        ctx, p = open_page(browser, s, "#rack", size, locked=False)
        def cuffs():
            el = p.locator('.strip[data-channel="board"] .volume').first; el.scroll_into_view_if_needed(); time.sleep(0.3)
            shoot(p, f"{size}-rack-blend-cuffs")
            if size == "laptop":
                shoot(p, f"{size}-rack-blend-cuffs-strips", clip={"x": 0, "y": 120, "width": 260, "height": 680})
        step("cuffs", cuffs)
        def section_pedals():
            el = p.locator("section.pedals").first; el.scroll_into_view_if_needed(); time.sleep(0.3)
            shoot(p, f"{size}-rack-pedals-list")
        step("pedals-list", section_pedals)
        ctx.close()
        # New rig screen.
        ctx, p = open_page(browser, s, "#new-rig", size, locked=False)
        step("new-rig", lambda: shoot(p, f"{size}-new-rig"))
        ctx.close()
    finally:
        s.close()

def stage_shots(browser, size):
    s = served()
    try:
        ctx, p = open_page(browser, s, "#stage", size, locked=True)
        step("stage-locked", lambda: (shoot(p, f"{size}-stage-locked"), shoot(p, f"{size}-stage-locked-full", full=True)))
        ctx.close()
        ctx, p = open_page(browser, s, "#stage", size, locked=False)
        step("stage-unlocked", lambda: (shoot(p, f"{size}-stage-unlocked"), shoot(p, f"{size}-stage-unlocked-full", full=True)))
        ctx.close()
        r = served(record=True)
        ctx, p = open_page(browser, r, "#stage", size, locked=True)
        s, r = r, s
        def record():
            bar = p.locator(".record-bar").first; bar.scroll_into_view_if_needed(); time.sleep(0.3)
            p.wait_for_function("document.querySelector('input[name=take-name]') && document.querySelector('input[name=take-name]').value.includes('-take-')", timeout=6000)
            shoot(p, f"{size}-record-idle")
            p.click("button.record-act.rec"); p.wait_for_selector(".record-bar.recording", timeout=5000)
            s.recorder.clock.advance(47); time.sleep(SETTLE)
            shoot(p, f"{size}-record-recording")
            p.evaluate("window.scrollTo(0,0)"); time.sleep(0.3)
            shoot(p, f"{size}-stage-recording")
            p.click("button.record-act.stop"); time.sleep(SETTLE)
            p.locator(".record-bar").first.scroll_into_view_if_needed()
            shoot(p, f"{size}-record-stopped")
        step("record", record)
        ctx.close()
        s.close(); s = r
        # Setlist playing.
        s.save.keep_setlist(("friday-crown", 2))
        ctx, p = open_page(browser, s, "#stage", size, locked=True)
        step("song-band-locked", lambda: shoot(p, f"{size}-stage-setlist-locked"))
        ctx.close()
        ctx, p = open_page(browser, s, "#stage", size, locked=False)
        step("song-band-unlocked", lambda: shoot(p, f"{size}-stage-setlist-unlocked"))
        def song_list():
            p.locator(".stage-head .song-band button.song-here").first.click(timeout=3000); time.sleep(0.8)
            shoot(p, f"{size}-stage-song-list"); shoot(p, f"{size}-stage-song-list-full", full=True)
            p.keyboard.press("Escape"); time.sleep(0.4)
        step("song-list", song_list)
        def muted():
            p.locator(".stage-head .row button.mute-all").first.click(timeout=3000); time.sleep(SETTLE * 1.5)
            p.evaluate("window.scrollTo(0,0)")
            shoot(p, f"{size}-stage-muted"); shoot(p, f"{size}-stage-muted-full", full=True)
        step("muted", muted)
        ctx.close()
        ctx, p = open_page(browser, s, "#rack", size, locked=False)
        step("rack-muted-setlist", lambda: (shoot(p, f"{size}-rack-muted-setlist"), shoot(p, f"{size}-rack-muted-setlist-full", full=True)))
        ctx.close()
    finally:
        s.close()

def down_shots(browser, size):
    s = Served(lifecycle=UiLifecycle(up=None))
    try:
        ctx, p = open_page(browser, s, "#rack", size, locked=False)
        step("down-rack", lambda: (shoot(p, f"{size}-no-rig-rack"), shoot(p, f"{size}-no-rig-rack-full", full=True)))
        ctx.close()
        ctx, p = open_page(browser, s, "#stage", size, locked=False)
        step("down-stage", lambda: (shoot(p, f"{size}-no-rig-stage"), shoot(p, f"{size}-no-rig-stage-full", full=True)))
        ctx.close()
    finally:
        s.close()

with sync_playwright() as pw:
    browser = pw.chromium.launch()
    try:
        only = sys.argv[1:]  # e.g. laptop rack_shots
        for size in [x for x in SIZES if not only or x in only]:
            for fn in [f for f in (rack_shots, stage_shots, down_shots) if not only or f.__name__ in only or len(only) == 1]:
                step(f"{fn.__name__}/{size}", lambda: fn(browser, size))
    finally:
        browser.close()
for name, sw, errs in made:
    print(name, "scrollWidth", sw, "ERR" if errs else "", errs[:1] if errs else "")
for label, tb in failed:
    print("FAILED", label, tb)
