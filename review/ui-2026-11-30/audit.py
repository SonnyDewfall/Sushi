"""The checks behind the review's numbers: for each screen, what sticks out past
the viewport, text clipped in its box, targets under 44 px, and text under
WCAG's contrast (4.5:1, 3:1 for large text), measured in the page by audit.js.
Same fake and same set-up as take_shots.py. Run from the repository root:

    PYTHONPATH=tool/src:tool/tests python review/ui-2026-11-30/audit.py

Writes audit.json beside this file. Contrast is worked out from computed
colours, ancestors' backgrounds and opacity; it does not see images or
gradients, and it counts disabled controls (marked "(disabled)"), which WCAG
exempts.
"""
import json, sys, time
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.argv = sys.argv[:1]
exec(compile((HERE / "take_shots.py").read_text().split("with sync_playwright() as pw:")[0], "take_shots.py", "exec"))
JS = (HERE / "audit.js").read_text()
results = {}
def audit(p, name):
    results[name] = p.evaluate(JS)
with sync_playwright() as pw:
    browser = pw.chromium.launch()
    try:
        for size in SIZES:
            s = served()
            try:
                for where, lock, col, name in (("#rack", True, None, "rack-locked"), ("#rack", False, None, "rack-unlocked"),
                                               ("#rack", False, "setlists", "setlists"), ("#stage", True, None, "stage-locked"),
                                               ("#stage", False, None, "stage-unlocked")):
                    ctx, p = open_page(browser, s, where, size, locked=lock, column=col)
                    audit(p, f"{size}-{name}")
                    if name == "rack-unlocked":
                        p.locator('article.unit[data-unit="overdrive"] button.name').first.click(force=True); time.sleep(SETTLE)
                        audit(p, f"{size}-rack-expanded")
                        p.locator('.pedal-badge[aria-label^="Pedal for board:"]').first.click(); time.sleep(SETTLE)
                        audit(p, f"{size}-pedal-panel")
                        p.keyboard.press("Escape")
                        p.locator("button.add").filter(has_text="Add after delay").first.click(); p.wait_for_selector(".lib-entry"); time.sleep(SETTLE)
                        audit(p, f"{size}-library")
                    if name == "setlists":
                        p.locator(".setlist-panel").get_by_role("button", name="Add rigs…").click(); time.sleep(SETTLE)
                        audit(p, f"{size}-library-rigs")
                    ctx.close()
                s.save.keep_setlist(("friday-crown", 2))
                ctx, p = open_page(browser, s, "#stage", size, locked=False)
                p.locator(".stage-head .song-band button.song-here").first.click(); time.sleep(0.8)
                audit(p, f"{size}-stage-song-list"); p.keyboard.press("Escape")
                p.locator(".stage-head .row button.mute-all").first.click(); time.sleep(2.4)
                audit(p, f"{size}-stage-muted")
                ctx.close()
            finally:
                s.close()
            r = served(record=True)
            try:
                ctx, p = open_page(browser, r, "#stage", size, locked=False)
                p.wait_for_function("document.querySelector('input[name=take-name]') && document.querySelector('input[name=take-name]').value.includes('-take-')", timeout=6000)
                audit(p, f"{size}-stage-record-idle")
                p.click("button.record-act.rec"); p.wait_for_selector(".record-bar.recording"); time.sleep(SETTLE)
                audit(p, f"{size}-stage-recording"); p.click("button.record-act.stop"); time.sleep(SETTLE)
                ctx.close()
            finally:
                r.close()
            d = Served(lifecycle=UiLifecycle(up=None))
            try:
                for where in ("#rack", "#stage"):
                    ctx, p = open_page(browser, d, where, size, locked=False); audit(p, f"{size}-no-rig-{where[1:]}"); ctx.close()
            finally:
                d.close()
    finally:
        browser.close()
(HERE / "audit.json").write_text(json.dumps(results, indent=1))
print("wrote", HERE / "audit.json", len(results), "screens")
