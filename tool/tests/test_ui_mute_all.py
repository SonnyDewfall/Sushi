"""C's Next and D's Mute all on the page (#224): PEDALS, and the muted stage and rack.

Chromium against a real agent over the fake of `ui_fake.py` with pedals
(`Served(save=True, pedals=True)`): the machine file's FBV gives C `job: next`
and D `job: mute-all`, the agent's real listener reads `ui_fake.UiPedals`'
fake port, and the agent's real `POST /rig/mute` sets the fake rig's master
mute and keeps it in the fake's state file. What a monitor hears is not here:
tool/spikes/master_mute/ measured that on a running Sushi.
"""

from __future__ import annotations

import re

import pytest

pytest.importorskip("aiohttp")

from test_ui import Page, browser, expect, served, until  # noqa: E402,F401
from test_ui_midi_assign import PHONE, rack, summary, unlock  # noqa: E402
from ui_fake import RIG_FILE, Served  # noqa: E402


@pytest.fixture
def pedals_served():
    with Served(save=True, pedals=True) as s:
        yield s


def master_mute(s):
    return s.rig.info["master"]["mute"]["value"]


def stage(browser, s, **size):
    page = Page(browser, s.url + "/#stage", **size)
    page.page.wait_for_selector(".stage-screen .card")
    return page


# --------------------------------------------------------------------------- #
# PEDALS
# --------------------------------------------------------------------------- #

def test_pedals_shows_c_next_and_d_mute_all_each_on_every_rig(browser, pedals_served):
    """#266: a job always wins, so C and D are marked "every rig", not as
    a default a rig's map could take."""
    s = pedals_served
    page = rack(browser, s)
    p = page.page
    for control, word in (("c", "Next"), ("d", "Mute all")):
        row = p.locator(f'section.pedals .pedal-row[data-control="{control}"]')
        expect(row.locator(".does")).to_have_text(f"{word}every rig")
        expect(row.locator(".tag.fixed")).to_have_text("every rig")
        expect(row.locator(".does")).to_have_attribute("title", re.compile(f"^{control.upper()}: {word}: .* On every rig"))
        expect(row.locator(".pedal-stale")).to_have_count(0)
        expect(row.locator(".pedal-drop")).to_have_count(0)
    expect(summary(p, "a")).to_have_text("nothing on this rig")
    expect(summary(p, "b")).to_have_text("nothing on this rig")
    expect(p.locator("section.pedals .job-warning")).to_have_count(0)
    page.close()


STALE = RIG_FILE + "midi:\n  controller: fbv\n  controls:\n  - {control: c, bypass: board/overdrive}   # an old line\n"


def stale_line(row):
    return row.locator(".pedal-stale")


def test_a_rig_whose_file_maps_c_says_old_line_and_drop_takes_the_line_out_with_undo(browser):
    """#266: the rig's line on C is not used, since C is Next on every rig.
    PEDALS says "Old line" on a line of its own under C's row, so it is not
    read as Next not being used (the line and why in its title, no
    "Taken"), and Drop takes the line out of the file: behind the lock, then
    one tap, and the one Undo puts it back."""
    with Served(save=True, pedals=True, rig_file=STALE) as s:
        path = s.save.root / "config" / "rigs" / "electric_board.yaml"
        page = rack(browser, s)
        p = page.page
        row = p.locator('section.pedals .pedal-row[data-control="c"]')
        expect(row.locator(".does")).to_have_text("Nextevery rig")
        expect(stale_line(row).locator(".stale-said")).to_have_text("Old line")
        expect(stale_line(row).locator(".stale-said")).to_have_attribute("title", re.compile(
            r"^Not used: electric_board's file says \{control: c, bypass: board/overdrive\}, and C is Next on every rig\."))
        # Under the row, not beside what C does.
        does, said = row.locator(".does").bounding_box(), stale_line(row).bounding_box()
        assert said["y"] >= does["y"] + does["height"] - 1, (does, said)
        expect(row.locator(".job-warning")).to_have_count(0)
        expect(row.locator(".lost")).to_have_count(0)
        # The drive's badge does not say C: the line is not an assignment.
        expect(p.locator('.pedal-badge[aria-label="Pedal for overdrive: none"]')).to_have_count(1)
        drop = row.get_by_role("button", name="Drop")
        expect(drop).to_be_disabled()  # locked, as every pedal edit is
        expect(drop).to_have_attribute("title", re.compile("assigning a pedal"))
        unlock(p)
        expect(drop).to_be_enabled()
        expect(drop).to_have_attribute("title", "Drop {control: c, bypass: board/overdrive} from electric_board's file")
        drop.click()
        until(lambda: "control: c" not in path.read_text())
        expect(stale_line(row)).to_have_count(0)
        expect(row.locator(".pedal-drop")).to_have_count(0)
        expect(row.locator(".does")).to_have_text("Nextevery rig")
        expect(p.locator(".activity .pedal-result strong").first).to_have_text("Dropped C's old line")
        assert "# an old line" not in path.read_text()
        undo = p.locator("button.undo")
        expect(undo).to_have_attribute("title", "Undo pedal c")
        undo.click()
        until(lambda: path.read_text() == STALE)
        expect(stale_line(row).locator(".stale-said")).to_have_text("Old line")
        page.close()


def test_a_drop_refused_while_the_agent_is_busy_says_so_and_writes_nothing(browser):
    """#266: Drop is a pedal edit under the lifecycle lock; while something
    holds it, the agent refuses (409 busy) and the activity zone says "Not
    dropped", the reason on hover. Once free, Drop works."""
    from test_agent_midi_assign import on_loop

    with Served(save=True, pedals=True, rig_file=STALE) as s:
        path = s.save.root / "config" / "rigs" / "electric_board.yaml"
        page = rack(browser, s)
        p = page.page
        unlock(p)
        row = p.locator('section.pedals .pedal-row[data-control="c"]')
        on_loop(s, s.agent._lock.acquire())
        s.agent.busy = "restart"
        try:
            row.get_by_role("button", name="Drop").click()
            result = p.locator(".activity .pedal-result")
            expect(result.locator("strong")).to_have_text("Not dropped: C's old line")
            expect(result).to_have_attribute("title", re.compile("busy: 'restart' is still running"))
            assert path.read_text() == STALE
        finally:
            async def release():
                s.agent.busy = None
                s.agent._lock.release()

            on_loop(s, release())
        row.get_by_role("button", name="Drop").click()
        until(lambda: "control: c" not in path.read_text())
        page.close()


def test_a_drop_refused_for_unsaved_work_offers_save_and_drop(browser):
    """#266: a Drop whose file needs a restart to play (here a pedal on the
    vocal's volume written after the rig came up) while knobs are turned and
    not saved is refused, as an assignment is; the activity zone offers
    Save & drop, which saves and then drops the line, the restart that plays
    the file offered after."""
    with Served(save=True, pedals=True, rig_file=STALE) as s:
        path = s.save.root / "config" / "rigs" / "electric_board.yaml"
        page = rack(browser, s)
        p = page.page
        unlock(p)
        path.write_text(STALE + "  - {control: pedal, volume: vocal}\n")
        from sushi_rig import agent_client

        assert agent_client.ask(s.url, "POST", "/live/parameter",
                                {"processor": "overdrive", "parameter": "Drive", "value": 0.4})[0] == 200
        row = p.locator('section.pedals .pedal-row[data-control="c"]')
        row.get_by_role("button", name="Drop").click()
        result = p.locator(".activity .pedal-result")
        expect(result.locator("strong")).to_have_text("Not dropped: C's old line")
        assert "control: c" in path.read_text(), "nothing written yet"
        p.locator(".activity").get_by_role("button", name="Save & drop").click()
        until(lambda: "control: c" not in path.read_text())
        assert "{control: pedal, volume: vocal}" in path.read_text()
        offer = p.locator(".activity .pedal-result").get_by_role("button", name="Restart", exact=True)
        expect(offer).to_be_visible()
        page.close()


def test_c_and_d_are_shown_disabled_in_a_badges_select_with_the_reason(browser, pedals_served):
    """#266: the panel's select shows C and D with their jobs, disabled, the
    reason in each option's title; A and B are chosen as before."""
    s = pedals_served
    page = rack(browser, s)
    p = page.page
    unlock(p)
    from test_ui_midi_assign import midi_of, open_panel

    onoff = open_panel(p, "overdrive").get_by_label("overdrive on/off")
    expect(onoff.locator("option")).to_have_text(
        ["none", "A", "B", "C · Next", "D · Mute all", "toe"])
    for control, word in (("c", "Next"), ("d", "Mute all")):
        option = onoff.locator(f'option[value="{control}"]')
        expect(option).to_be_disabled()
        expect(option).to_have_attribute("title", re.compile(
            f"^{control.upper()} is {word} on every rig: its job is [^ ]+\\.yaml's, and a job always wins"))
    expect(onoff.locator('option[value="a"]')).to_be_enabled()
    onoff.select_option("a")
    expect(summary(p, "a")).to_have_text("board/overdrive on/off")
    assert midi_of(s)["controls"] == [{"control": "a", "bypass": "board/overdrive"}]
    page.close()


# --------------------------------------------------------------------------- #
# Muted, on the stage
# --------------------------------------------------------------------------- #

def test_d_mutes_and_the_stage_says_so_everywhere_at_a_glance_and_unmute_works_locked(browser, pedals_served):
    s = pedals_served
    page = stage(browser, s)
    p = page.page
    expect(p.locator("button.lock")).to_have_text("Locked")
    band = p.locator(".stage-head .muted-band")
    expect(band).to_have_count(0)
    s.pedals.press("d")
    until(lambda: master_mute(s) == 1.0)
    expect(band).to_be_visible()
    expect(band.locator(".muted-word")).to_have_text("MUTED")
    expect(band.locator(".muted-by")).to_have_text("D")
    # The status's dot and its word, MASTER's word, the activity's word.
    expect(p.locator(".stage-head .status-slot .dot")).to_have_class(re.compile("tone-muted"))
    expect(p.locator(".stage-head .detail-line")).to_have_text(re.compile("^Muted · Up"))
    master = p.locator(".stage-head .volume-stage")
    expect(master).to_have_class(re.compile("is-muted"))
    expect(master.locator(".vol-muted")).to_have_text("Muted")
    said = p.locator(".activity .muted-said")
    expect(said.locator("strong")).to_have_text("Muted")
    expect(said.locator(".what")).to_have_text("D Mute all")
    expect(p.locator(".stage-screen")).to_have_class(re.compile("is-muted"))
    # One tap, still locked.
    band.get_by_role("button", name="Unmute").click()
    until(lambda: master_mute(s) == 0.0)
    expect(band).to_have_count(0)
    expect(p.locator("button.lock")).to_have_text("Locked")
    expect(p.locator(".activity .mute-said strong")).to_have_text("Unmuted")
    expect(master.locator(".vol-muted")).to_be_hidden()
    until(lambda: "muted" not in s.save.state)
    page.close()


def test_the_pages_mute_all_mutes_and_is_no_undo_step(browser, pedals_served):
    s = pedals_served
    page = stage(browser, s)
    p = page.page
    button = p.locator(".stage-head .row button.mute-all")
    expect(button).to_have_text("Mute all")
    expect(button).to_have_accessible_name("Mute all")
    expect(button).to_have_attribute("aria-pressed", "false")
    button.click()
    until(lambda: master_mute(s) == 1.0)
    # The agent sets Sushi first and writes the state file after it, in
    # another thread: the file is waited for as Sushi is (CI, 4ed48bc).
    until(lambda: s.save.state.get("muted") is True)
    expect(button).to_have_text("Unmute")
    expect(button).to_have_attribute("aria-pressed", "true")
    expect(p.locator(".stage-head .muted-band .muted-by")).to_have_count(0)  # the page's, not a pedal's
    expect(p.locator("button.undo")).to_be_disabled()
    button.click()
    until(lambda: master_mute(s) == 0.0)
    expect(button).to_have_text("Mute all")
    page.close()


def test_muted_holds_across_a_reload_of_the_page(browser, pedals_served):
    s = pedals_served
    s.pedals.press("d")
    until(lambda: master_mute(s) == 1.0)
    page = stage(browser, s)
    expect(page.page.locator(".stage-head .muted-band")).to_be_visible()
    page.close()


def test_the_muted_stage_fits_a_phone(browser, pedals_served):
    s = pedals_served
    s.pedals.press("d")
    until(lambda: master_mute(s) == 1.0)
    page = stage(browser, s, **PHONE)
    p = page.page
    band = p.locator(".stage-head .muted-band")
    expect(band).to_be_visible()
    box = band.get_by_role("button", name="Unmute").bounding_box()
    assert box["height"] >= 44 and box["width"] >= 44, box
    icon = p.locator(".stage-head .row button.mute-all").bounding_box()
    assert icon["height"] >= 44 and icon["width"] >= 44, icon
    assert box["y"] < 120, "the band is at the top, where a glance lands"
    assert p.evaluate("() => document.documentElement.scrollWidth <= innerWidth")
    page.close()


# --------------------------------------------------------------------------- #
# Muted, on the rack
# --------------------------------------------------------------------------- #

def test_the_rack_says_muted_in_its_status_master_activity_and_band(browser, pedals_served):
    s = pedals_served
    page = rack(browser, s)
    p = page.page
    button = p.locator(".zone-controls button.mute-all")
    expect(button).to_have_accessible_name("Mute all")
    button.click()  # locked, and it still mutes
    until(lambda: master_mute(s) == 1.0)
    band = p.locator(".rack-screen .muted-band")
    expect(band).to_be_visible()
    expect(p.locator(".zone-status .status")).to_have_class(re.compile("tone-muted"))
    expect(p.locator(".zone-status .status-text")).to_contain_text("Muted")
    expect(p.locator(".zone-controls .volume-rack .vol-muted")).to_have_text("Muted")
    expect(p.locator(".activity .muted-said strong")).to_have_text("Muted")
    band.get_by_role("button", name="Unmute").click()
    until(lambda: master_mute(s) == 0.0)
    expect(band).to_have_count(0)
    expect(p.locator(".zone-status .status")).to_have_class(re.compile("tone-up"))
    page.close()


def test_the_muted_rack_fits_a_phone(browser, pedals_served):
    s = pedals_served
    s.pedals.press("d")
    until(lambda: master_mute(s) == 1.0)
    page = rack(browser, s, **PHONE)
    p = page.page
    expect(p.locator(".rack-screen .muted-band")).to_be_visible()
    wide = p.evaluate("() => [...document.querySelectorAll('#app *')].filter((e) => e.getBoundingClientRect().right > innerWidth + 0.5).map((e) => e.className)")
    assert wide == [], wide
    page.close()


def test_a_refused_mute_is_said_in_the_activity_zone(browser, pedals_served):
    s = pedals_served
    page = stage(browser, s)
    p = page.page
    p.route("**/rig/mute", lambda route: route.fulfill(
        status=409, content_type="application/json",
        body='{"ok": false, "code": "busy", "reason": "busy: \'restart\' is still running"}'))
    p.locator(".stage-head button.mute-all").click()
    refused = p.locator(".activity .act-item.refused")
    expect(refused.locator("strong")).to_have_text("Not muted")
    expect(refused).to_have_attribute("title", re.compile("still running"))
    assert master_mute(s) == 0.0
    page.close()


# --------------------------------------------------------------------------- #
# PR #258's review: muted is Sushi's word, the state file's only as a fallback
# --------------------------------------------------------------------------- #

def test_muted_is_what_sushi_says_and_the_state_file_only_where_sushi_was_not_read(browser, pedals_served):
    from test_ui import rigjs

    page = Page(browser, pedals_served.url + "/profiles")
    out = rigjs(page.page, """
      const health = (muted) => ({ok: true, body: {rig: {running: true, config_name: 'r', uptime_seconds: 60,
        ...(muted ? {muted: true} : {})}, agent: {}}});
      const live = (v) => ({ok: true, body: {parameter_info: {master: {mute: {automatable: true, value: v}}}}});
      const view = (h, l) => { const v = R.muteView(h, l); return [v.muted, v.label, v.file]; };
      return {
        agree: view(health(true), live(1)),
        sushiOnly: view(health(false), live(1)),
        fileOnly: view(health(true), live(0)),
        unread: view(health(true), {ok: false, reason: 'no answer'}),
        none: view(health(false), null),
        tone: R.rigStatus(health(false), live(1)).tone,
        toneFile: R.rigStatus(health(true), live(0)).tone,
        title: R.muteView(health(false), live(1)).title,
      };""")
    assert out["agree"] == [True, "Unmute", None]
    assert out["sushiOnly"] == [True, "Unmute", "unmuted"], "silent, so Unmute is offered whatever the file says"
    assert out["fileOnly"] == [False, "Mute all", "muted"]
    assert out["unread"] == [True, "Unmute", None], "Sushi not read: the file's word"
    assert out["none"] == [False, "Mute all", None]
    assert (out["tone"], out["toneFile"]) == ("muted", "up")
    assert "The state file says unmuted, so a restart would come back unmuted" in out["title"]
    page.close()


def test_a_master_muted_beside_the_state_file_shows_muted_and_unmute_works(browser, pedals_served):
    """Sushi muted with the state file not saying so (its write failed, a
    call that timed out after Sushi took it, a /live/parameter change): the
    page shows it muted, from Sushi's own value, and Unmute puts both right."""
    s = pedals_served
    with s.rig.lock:
        s.rig.info["master"]["mute"]["value"] = 1.0
    assert "muted" not in s.save.state
    page = stage(browser, s)
    p = page.page
    band = p.locator(".stage-head .muted-band")
    expect(band).to_be_visible()
    expect(p.locator(".stage-head .row button.mute-all")).to_have_text("Unmute")
    expect(band).to_have_attribute("title", re.compile("The state file says unmuted"))
    band.get_by_role("button", name="Unmute").click()
    until(lambda: master_mute(s) == 0.0)
    expect(band).to_have_count(0)
    page.close()


def test_old_line_and_its_drop_fit_a_phone(browser):
    """#266: the row with "Old line" and Drop fits at 390 px, and Drop is a
    44 px target."""
    with Served(save=True, pedals=True, rig_file=STALE) as s:
        page = rack(browser, s, **PHONE)
        p = page.page
        row = p.locator('section.pedals .pedal-row[data-control="c"]')
        expect(stale_line(row).locator(".stale-said")).to_have_text("Old line")
        box = row.get_by_role("button", name="Drop").bounding_box()
        assert box["height"] >= 44 and box["width"] >= 44, box
        wide = p.evaluate("() => [...document.querySelectorAll('#app *')].filter((e) => e.getBoundingClientRect().right > innerWidth + 0.5).map((e) => e.className)")
        assert wide == [], wide
        assert p.evaluate("() => document.documentElement.scrollWidth <= innerWidth")
        page.close()
