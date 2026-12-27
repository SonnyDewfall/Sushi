"""Old tests of C's Next and D's Mute all (#224, #266), from
test_ui_mute_all.py, ported to the desk at the switch (the UI plan of 2 Dec
2026, its pull request 14): the Pedals list in the panel, the unit's pedal
popover, and the Mute plate's key.

Chromium against a real agent over the fake of `ui_fake.py` with pedals
(`Served(save=True, pedals=True)`): the machine file's FBV gives C `job:
next` and D `job: mute-all`, and the agent's real `POST /rig/mute` sets the
fake rig's master mute and keeps it in the fake's state file. What a
monitor hears is not here. REPLACED-TESTS.md listed each test
beside the one it came from.
"""

from __future__ import annotations

import re

import pytest

pytest.importorskip("aiohttp")

from test_ui import browser, expect  # noqa: E402,F401
from test_ui_desk import LONG_ARM_MS, desk_page, until  # noqa: E402
from test_ui_desk_phone import assert_fits, phone_page  # noqa: E402
from test_ui_desk_ported import pedals_list, unit_pedal  # noqa: E402
from test_ui_midi_assign import midi_of  # noqa: E402
from test_ui_mute_all import STALE  # noqa: E402
from ui_fake import Served  # noqa: E402


@pytest.fixture
def pedals_served():
    with Served(save=True, pedals=True) as s:
        yield s


def master_mute(s):
    return s.rig.info["master"]["mute"]["value"]


def line(p):
    return p.locator(".desk-msg-text")


def mute(p):
    return p.locator(".desk-mute")


def row(p, control):
    return p.locator(f'#desk-panel .desk-pedal-row[data-control="{control}"]')


def drop(p, control):
    return p.locator(f'#desk-panel [data-key="p:drop:{control}"]')


def does(p, control):
    return row(p, control).locator(".desk-pedal-does")


def edit_desk(browser, s):
    return desk_page(browser, s, unlocked=True, unlock_ms=LONG_ARM_MS)


def test_a_drop_refused_while_the_agent_is_busy_says_so_and_writes_nothing(browser):
    """#266: Drop is a pedal edit under the lifecycle lock; while something
    holds it, the agent refuses (409 busy) and the message line says "Not
    dropped", the reason in its title. Once free, Drop works."""
    from test_agent_midi_assign import on_loop

    with Served(save=True, pedals=True, rig_file=STALE) as s:
        path = s.save.root / "config" / "rigs" / "electric_board.yaml"
        page = edit_desk(browser, s)
        p = page.page
        pedals_list(p)
        on_loop(s, s.agent._lock.acquire())
        s.agent.busy = "restart"
        try:
            drop(p, "c").click()
            # The line says what runs ("Restarting…") while the agent is
            # busy; the refusal is in Messages, its reason with it.
            p.locator(".desk-msg").click()
            refused = p.locator("#desk-panel .desk-msg-row.standing", has_text="Not dropped: C's old line")
            expect(refused).to_have_count(1)
            expect(refused).to_contain_text("busy: 'restart' is still running")
            assert path.read_text() == STALE
        finally:
            async def release():
                s.agent.busy = None
                s.agent._lock.release()

            on_loop(s, release())
        pedals_list(p)
        expect(drop(p, "c")).not_to_have_attribute("aria-disabled", "true")
        drop(p, "c").click()
        until(lambda: "control: c" not in path.read_text())
        page.close()


def test_c_and_d_are_shown_disabled_in_a_badges_select_with_the_reason(browser, pedals_served):
    """#266: the unit's pedal popover shows C and D with their jobs,
    disabled, the reason in each option's title; A and B are chosen as
    before."""
    s = pedals_served
    page = edit_desk(browser, s)
    p = page.page
    onoff = unit_pedal(p, "overdrive").get_by_label("overdrive on/off")
    expect(onoff.locator("option")).to_have_text(["none", "A", "B", "C · Next", "D · Mute all", "toe"])
    for control, word in (("c", "Next"), ("d", "Mute all")):
        option = onoff.locator(f'option[value="{control}"]')
        expect(option).to_be_disabled()
        expect(option).to_have_attribute("title", re.compile(
            f"^{control.upper()} is {word} on every rig: its job is [^ ]+\\.yaml's, and a job always wins"))
    expect(onoff.locator('option[value="a"]')).to_be_enabled()
    onoff.select_option("a")
    until(lambda: (midi_of(s) or {}).get("controls") == [{"control": "a", "bypass": "board/overdrive"}])
    pedals_list(p)
    expect(does(p, "a")).to_have_text("board/overdrive on/off")
    page.close()


def test_the_pages_mute_all_mutes_and_is_no_undo_step(browser, pedals_served):
    s = pedals_served
    page = desk_page(browser, s)
    p = page.page
    key = mute(p)
    expect(key).to_have_text("Mute")
    expect(key).to_have_accessible_name("Mute all")
    expect(key).to_have_attribute("aria-pressed", "false")
    key.click()
    until(lambda: master_mute(s) == 1.0)
    # The agent sets Sushi first and writes the state file after it, in
    # another thread: the file is waited for as Sushi is (CI, 4ed48bc).
    until(lambda: s.save.state.get("muted") is True)
    expect(key).to_have_accessible_name("Unmute")
    expect(key).to_have_attribute("aria-pressed", "true")
    # The page's, not a pedal's: no "by D".
    expect(line(p)).to_have_text("Muted")
    expect(key).not_to_have_attribute("title", re.compile(" by "))
    expect(p.locator(".desk-undo")).to_be_disabled()
    expect(p.locator(".desk-undo")).to_have_attribute("title", "Nothing to undo")
    key.click()
    until(lambda: master_mute(s) == 0.0)
    expect(key).to_have_accessible_name("Mute all")
    page.close()


def test_muted_holds_across_a_reload_of_the_page(browser, pedals_served):
    s = pedals_served
    s.pedals.press("d")
    until(lambda: master_mute(s) == 1.0)
    page = desk_page(browser, s)
    p = page.page
    expect(mute(p)).to_have_attribute("aria-pressed", "true")
    # The Rig plate says it (its tone is the missing recorder's red here).
    expect(p.locator(".desk-rig-well")).to_have_attribute("title", re.compile(r"^electric_board: Muted · Up"))
    expect(mute(p)).to_have_attribute("title", re.compile(r"^Muted by D: "))
    page.close()


def test_a_refused_mute_is_said_in_the_activity_zone(browser, pedals_served):
    s = pedals_served
    page = desk_page(browser, s)
    p = page.page
    p.route("**/rig/mute", lambda route: route.fulfill(
        status=409, content_type="application/json",
        body='{"ok": false, "code": "busy", "reason": "busy: \'restart\' is still running"}'))
    mute(p).click()
    expect(line(p)).to_have_text("Not muted")
    expect(p.locator(".desk-msg")).to_have_attribute("data-tone", "bad")
    expect(p.locator(".desk-msg")).to_have_attribute("title", re.compile("still running"))
    assert master_mute(s) == 0.0
    page.close()


def hold_health(p):
    """Every /health from now on held unanswered, once one is waiting:
    "Not confirmed" stays on the line only until a later poll reads the
    agent (`R.unconfirmedOver`), so a test reads it while none can. Returns
    what lets them go. Pumped by waiting, not `pumped_until`, whose round
    trip is a /health this would hold.

    The route stays while it lets them go, passing every /health on from
    then: an unroute of the last route turns interception off, and the
    browser answers a held request itself, so continuing it fails ("Route
    is already handled"; #482's review). A test's `unroute_all` takes it
    away at the end."""
    held = []
    holding = [True]
    p.route("**/health", lambda route: held.append(route) if holding[0] else route.continue_())
    for _ in range(50):
        if held:
            break
        p.wait_for_timeout(100)
    assert held

    def release():
        holding[0] = False
        for route in held:
            route.continue_()
    return release


@pytest.mark.parametrize("answer", ["not_held", "dropped"])
def test_a_mute_that_may_have_landed_is_said_not_confirmed(browser, pedals_served, answer):
    """#366's review: a 502 `not_held` (Sushi did not confirm the master's
    mute in time) or a connection dropped is "Not confirmed" on the line,
    not "Not muted": the master may go silent a moment later."""
    s = pedals_served
    page = desk_page(browser, s)
    p = page.page

    def answered(route):
        if answer == "dropped":
            route.abort()
        else:
            route.fulfill(status=502, content_type="application/json",
                          body='{"ok": false, "code": "not_held", "reason": "Sushi did not confirm the master (test)"}')

    expect(mute(p)).to_have_attribute("aria-pressed", "false")
    release = hold_health(p)
    p.route("**/rig/mute", answered)
    mute(p).click()
    expect(line(p)).to_have_text("Not confirmed")
    expect(p.locator(".desk-msg")).to_have_attribute("data-tone", "bad")
    expect(p.locator(".desk-msg")).to_have_attribute("title", re.compile("Mute all may or may not have landed"))
    release()
    p.unroute_all(behavior="wait")
    page.close()


def test_a_mute_not_confirmed_goes_from_the_line_once_the_next_poll_reads_the_agent(browser, pedals_served):
    """#345's review: "Not confirmed" said for Mute all stays only until a
    poll begun after the press has /health answered, since the key then
    shows what the agent says; Messages keeps it. /health is held while the
    press is answered, so the line is seen saying it; the poll held then
    (begun before the press failed) does not end it, the next one does."""
    s = pedals_served
    page = desk_page(browser, s)
    p = page.page
    expect(mute(p)).to_have_attribute("aria-pressed", "false")
    release = hold_health(p)
    p.route("**/rig/mute", lambda route: route.fulfill(
        status=502, content_type="application/json",
        body='{"ok": false, "code": "not_held", "reason": "Sushi did not confirm the master (test)"}'))
    mute(p).click()
    expect(line(p)).to_have_text("Not confirmed")
    p.wait_for_timeout(1500)  # nothing reads the agent meanwhile: still said
    expect(line(p)).to_have_text("Not confirmed")
    release()
    expect(line(p)).not_to_have_text("Not confirmed")
    rows = p.locator("#desk-panel .desk-msg-row[data-msg]")
    p.locator(".desk-msg").click()
    expect(rows.filter(has_text="Not confirmed")).to_have_count(1)
    p.unroute_all(behavior="wait")
    page.close()


def test_a_master_muted_beside_the_state_file_shows_muted_and_unmute_works(browser, pedals_served):
    """Sushi muted with the state file not saying so (its write failed, a
    call that timed out after Sushi took it, a /live/parameter change): the
    page shows it muted, from Sushi's own value, and Unmute puts both right."""
    s = pedals_served
    with s.rig.lock:
        s.rig.info["master"]["mute"]["value"] = 1.0
    assert "muted" not in s.save.state
    page = desk_page(browser, s)
    p = page.page
    key = mute(p)
    expect(key).to_have_attribute("aria-pressed", "true")
    expect(key).to_have_accessible_name("Unmute")
    expect(key).to_have_attribute("title", re.compile("The state file says unmuted"))
    key.click()
    until(lambda: master_mute(s) == 0.0)
    expect(key).to_have_attribute("aria-pressed", "false")
    expect(key).not_to_have_attribute("title", re.compile("The state file says"))
    page.close()


def test_old_line_and_its_drop_fit_a_phone(browser):
    """#266: the row with "Old line" and Drop fits at 390 px, and Drop is a
    44 px target."""
    with Served(save=True, pedals=True, rig_file=STALE) as s:
        page = phone_page(browser, s, (390, 844))
        p = page.page
        p.locator('.desk-lamp[data-lamp="pedals"]').click()
        expect(row(p, "c").locator(".desk-pedal-old")).to_have_text("Old line")
        box = drop(p, "c").bounding_box()
        assert box["height"] >= 44 and box["width"] >= 44, box
        assert_fits(p, "the Pedals list with C's old line")
        page.close()
