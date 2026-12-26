"""Old pages' tests ported to the desk at the switch (the UI plan of 2 Dec
2026, its pull request 14), where nothing on the desk held what they held.

Each keeps the old test's name where its words still fit, and says which
it came from; REPLACED-TESTS.md listed every test the switch
removed, replaced or ported. Ported tests that fitted their own file (the
tuner's, the push's, the install's) were ported in place; these are here
because their files are imported by the desk's own tests, which would make
an import of the desk's helpers there circular.

Chromium against a real agent over the stand-in rig (`ui_fake`), as the
desk's other tests: not the real rig, its pedal board or a phone.
"""

from __future__ import annotations

import re

import pytest

pytest.importorskip("aiohttp")

from test_ui import Page, browser, count_fetches, expect, files_served, rig_file, served  # noqa: E402,F401
from test_ui_desk_amp import amp_desk, amp_drawn  # noqa: E402
from test_ui_desk_amp import opened as amp_opened  # noqa: E402
from test_ui_desk_amp import unit as amp_unit  # noqa: E402
from test_ui_desk import LONG_ARM_MS, desk_page, recorder_ready, until  # noqa: E402
from test_ui_desk_library import key as lib_key  # noqa: E402
from test_ui_desk_library import lib_page, open_tab  # noqa: E402
from test_ui_desk_messages import messages  # noqa: E402
from test_ui_desk_mix import chan_key, line, mix_page, opened, panel, strip  # noqa: E402
from test_ui_desk_rig import save_key  # noqa: E402
from test_ui_desk_panel import opened as panel_opened  # noqa: E402
from test_ui_desk_phone import assert_fits, phone_page  # noqa: E402
from test_ui_desk_switch import desk_at  # noqa: E402
from test_ui_desk_rest import cuff  # noqa: E402
from test_ui_midi_assign import midi_of  # noqa: E402
from ui_fake import FBV_HEEL, Served  # noqa: E402

from sushi_rig import agent_client  # noqa: E402


# --------------------------------------------------------------------------- #
# A blend's cuffs (#222), from test_ui_blend_cuffs.py
# --------------------------------------------------------------------------- #

@pytest.fixture
def blended():
    """The pedal blending board into vocal, no fades yet: as
    test_ui_blend_cuffs.py's own `blended`."""
    with Served(save=True, pedals=True) as s:
        status, body = agent_client.ask(s.url, "POST", "/rig/midi/assign",
                                        {"control": "pedal", "blend": ["board", "vocal"]})
        assert status == 200 and body["how"] == "live", body
        yield s


def test_a_key_after_an_answer_that_came_while_the_agent_was_busy_moves_from_that_answer(browser, blended):
    """From test_ui_blend_cuffs.py (#275): a poll that lands while the agent
    is busy reads no /live, and an answer that came in that window left the
    cuffs drawn a call behind, so the next key moved from there and sent
    nothing. Forced: /health says busy from before the first key to the
    end. On the desk's upright lane the end's way down is ArrowDown."""
    s = blended
    page = mix_page(browser, s)
    p = page.page
    end = cuff(p, "board", "end")
    expect(end).to_have_attribute("aria-valuenow", "100")
    busied = []

    def busy(route):
        answer = route.fetch()
        body = answer.json()
        body["agent"]["busy"] = "rig file edit"
        busied.append(1)
        route.fulfill(response=answer, json=body)

    p.route("**/health", busy)
    while len(busied) < 2:  # the page has read busy, a second's poll and another
        p.wait_for_timeout(100)
    p.bring_to_front()
    end.focus()
    p.keyboard.press("ArrowDown")
    until(lambda: (midi_of(s)["controls"][0].get("fades") or {}).get("board") == [0, 99])
    expect(end).to_have_attribute("aria-valuenow", "99")
    expect(end).to_be_focused()
    p.keyboard.press("ArrowDown")
    until(lambda: midi_of(s)["controls"][0]["fades"]["board"] == [0, 98])
    expect(end).to_have_attribute("aria-valuenow", "98")
    # As the old test says: a poll may be inside `busy` now; waiting for
    # the handler to finish keeps its fulfill from racing the unroute.
    p.unroute_all(behavior="wait")
    page.close()


def test_even_puts_both_lanes_back_and_says_the_gap(browser, blended):
    """From test_ui_blend_cuffs.py: Even, in the blend's row of the
    channel's pedal settings (the old strip's panel, in the desk's channel
    panel), says the gap, puts both channels' fades back to the whole
    travel, and is off where they are even already."""
    s = blended
    status, _ = agent_client.ask(s.url, "POST", "/rig/midi/assign", {
        "control": "pedal", "blend": ["board", "vocal"], "fades": {"board": [0, 40], "vocal": [60, 100]}})
    assert status == 200
    page = mix_page(browser, s)
    p = page.page
    expect(cuff(p, "board", "end")).to_have_attribute("aria-valuenow", "40")
    opened(p, "board")
    even = panel(p).get_by_role("button", name="Even")
    expect(even).to_have_attribute("title", re.compile(r"^A gap: neither plays between 40% and 60%\."))
    expect(even).to_be_enabled()
    even.click()
    until(lambda: midi_of(s)["controls"] == [{"control": "pedal", "blend": ["board", "vocal"]}])
    expect(cuff(p, "board", "end")).to_have_attribute("aria-valuenow", "100")
    p.locator(".desk-panel-close").click()
    opened(p, "vocal")
    even = panel(p).get_by_role("button", name="Even")
    expect(even).to_be_disabled()
    expect(even).to_have_attribute("title", re.compile(r"^Both play between 0% and 100%\. Even already"))
    page.close()


def test_the_pedal_moved_is_a_line_on_the_travel(browser, blended):
    """From test_ui_blend_cuffs.py: where the pedal is, a line on the
    blended channel's lane, hidden until the pedal is heard; on the desk's
    upright lane, from its foot (0%) to its top (100%)."""
    s = blended
    page = mix_page(browser, s)
    p = page.page
    line = strip(p, "board").locator(".desk-cuff-pedal")
    expect(line).to_be_hidden()
    s.pedals.sweep(127)
    expect(line).to_be_visible()
    expect(line).to_have_attribute("style", re.compile(r"bottom: 100%"))
    s.pedals.sweep(FBV_HEEL)  # the board's heel, its least (#414's review)
    expect(line).to_have_attribute("style", re.compile(r"bottom: 0%"))
    page.close()


# --------------------------------------------------------------------------- #
# Assigning pedal controls (#192), from test_ui_midi_assign.py
# --------------------------------------------------------------------------- #
# The old rack's badge is the desk's pedal key on a unit, its panel the same
# panel (`pedalPanelIn`) in the key's popover, or in a channel's panel's
# Pedal section; the old Pedals section is the desk's Pedals list (the
# Pedals lamp); the activity zone's line is the desk's message line, its
# words on the line and the rest in the line's title. The desk draws no
# offer on its line: where the old test pressed the Restart or Save &
# assign it offered, the port holds what the desk says and stops there
# (REPLACED-TESTS.md says so of each).

@pytest.fixture
def pedals_served():
    with Served(save=True, pedals=True) as s:
        yield s


def pedal_desk(browser, s, edit=True):
    page = desk_page(browser, s, unlocked=edit, unlock_ms=LONG_ARM_MS)
    expect(gear(page.page, "overdrive")).to_be_visible()
    return page


def gear(p, unit):
    return p.locator(f'.desk-unit[data-unit="{unit}"] .desk-pedal')


def unit_pedal(p, unit):
    """The unit's pedal key pressed: its popover's group."""
    gear(p, unit).click()
    group = p.locator(".desk-pedal-pop").get_by_role("group", name=f"Pedal for {unit}")
    expect(group).to_be_visible()
    return group


def channel_pedal(p, channel):
    """A channel's panel opened: its Pedal section's group."""
    opened(p, channel)
    group = panel(p).get_by_role("group", name=f"Pedal for {channel}")
    expect(group).to_be_visible()
    return group


def pedals_list(p):
    """The Pedals list (the old Pedals section), opened from its lamp."""
    p.locator('.desk-lamp[data-lamp="pedals"]').click()
    expect(p.locator("#desk-panel .desk-lib-tab[data-tab='pedals']")).to_be_visible()


def does(p, control):
    return p.locator(f'#desk-panel .desk-pedal-row[data-control="{control}"] .desk-pedal-does')


def closed_panel(p):
    p.locator(".desk-panel-close").click()
    expect(panel(p)).to_be_hidden()


def device_said(p):
    return p.locator("#desk-panel .desk-lib-tab[data-tab='pedals'] p.desk-lib-says")


def test_a_switch_is_assigned_to_an_effects_on_off_from_its_key_and_plays_now(browser, pedals_served):
    """From test_ui_midi_assign.py's from-its-row test: the Pedals list
    says A is on nothing, the unit's key assigns it, the list and the key
    say where it is, the line says it plays now, and it does."""
    s = pedals_served
    page = pedal_desk(browser, s)
    p = page.page
    pedals_list(p)
    expect(does(p, "a")).to_have_text("nothing on this rig")
    closed_panel(p)
    onoff = unit_pedal(p, "overdrive").get_by_label("overdrive on/off")
    expect(onoff.locator("option")).to_have_text(["none", "A", "B", "C · Next", "D · Mute all", "toe"])
    onoff.select_option("a")
    expect(gear(p, "overdrive")).to_have_attribute("aria-label", "Pedal for overdrive: A")
    expect(line(p)).to_have_text("Assigned A: board/overdrive on/off")
    expect(p.locator(".desk-msg")).to_have_attribute("title", re.compile(re.escape("It plays now.")))
    pedals_list(p)
    expect(does(p, "a")).to_have_text("board/overdrive on/off")
    assert midi_of(s) == {"controller": "fbv", "controls": [{"control": "a", "bypass": "board/overdrive"}]}
    s.pedals.press("a")
    until(lambda: s.rig.bypassed["overdrive"] is True)
    page.close()


def test_a_control_in_use_says_where_it_is_and_moves_at_once_saying_where_it_came_off(browser, pedals_served):
    """From test_ui_midi_assign.py (#209): no confirm, the option names
    where the control is now, the line's title where it came off."""
    s = pedals_served
    page = pedal_desk(browser, s)
    p = page.page
    unit_pedal(p, "overdrive").get_by_label("overdrive on/off").select_option("a")
    until(lambda: midi_of(s) is not None)
    mute = channel_pedal(p, "vocal").get_by_label("vocal on/off")
    expect(mute.locator("option")).to_have_text(
        ["none", "A (now board/overdrive on/off)", "B", "C · Next", "D · Mute all", "toe"])
    mute.select_option("a")
    until(lambda: midi_of(s)["controls"] == [{"control": "a", "mute": "vocal"}])
    expect(p.locator(".pedal-panel .confirm")).to_have_count(0)
    expect(p.locator(".desk-msg")).to_have_attribute("title", re.compile(re.escape("A came off bypass board/overdrive.")))
    expect(gear(p, "overdrive")).to_have_attribute("aria-label", "Pedal for overdrive: none")
    closed_panel(p)
    pedals_list(p)
    expect(does(p, "a")).to_have_text("vocal on/off")
    page.close()


def test_none_takes_a_control_off_and_the_map_goes_with_the_last(browser, pedals_served):
    """From test_ui_midi_assign.py."""
    s = pedals_served
    page = pedal_desk(browser, s)
    p = page.page
    unit_pedal(p, "overdrive").get_by_label("overdrive on/off").select_option("a")
    until(lambda: midi_of(s) is not None)
    expect(p.locator(".desk-pedal-pop")).to_be_hidden()
    unit_pedal(p, "overdrive").get_by_label("overdrive on/off").select_option("")
    until(lambda: midi_of(s) is None)
    expect(p.locator(".desk-pedal-pop")).to_be_hidden()
    pedals_list(p)
    expect(does(p, "a")).to_have_text("nothing on this rig")
    page.close()


def test_a_pedal_on_a_parameter_from_the_effects_key_says_it_plays_on_a_restart(browser, pedals_served):
    """From test_ui_midi_assign.py's offers-the-restart test: a sweep is
    Sushi's own mapping, written and playing once the rig restarts. The
    line says so; the desk offers no Restart on it (the old test then
    pressed the activity zone's). Since #315 the line holds "Not playing
    yet" while the file's map waits, and the assignment's own words are in
    Messages beside it (test_ui_desk_messages.py's rule); the recorder is
    made ready, as there, so the stand-in's old run is not what the line
    says."""
    s = pedals_served
    page = pedal_desk(browser, s)
    p = page.page
    recorder_ready(p)
    sweep = unit_pedal(p, "overdrive").get_by_label("overdrive pedal sweeps")
    # The profile's controls, in its order: not the plugin's own BYPASS, which it hides.
    expect(sweep.locator("option")).to_have_text(["none", "Drive", "Tone", "Level"])
    sweep.select_option("Drive")
    until(lambda: midi_of(s) is not None)
    assert midi_of(s)["controls"] == [{"control": "pedal", "parameter": "board/overdrive/Drive"}]
    expect(line(p)).to_have_text("Not playing yet")
    expect(p.locator(".desk-msg")).to_have_attribute("title", re.compile(re.escape("Sushi loads them when electric_board restarts")))
    said = messages(p).filter(has_text="Assigned pedal: board/overdrive/Drive")
    expect(said).to_have_count(1)
    expect(said).to_contain_text("It plays when electric_board restarts")
    p.keyboard.press("Escape")
    pedals_list(p)
    expect(does(p, "pedal")).to_have_text("board/overdrive/Drive")
    p.unroute_all(behavior="wait")
    page.close()


def test_a_pedal_on_a_channels_volume_from_its_panel(browser, pedals_served):
    """From test_ui_midi_assign.py's from-its-strip test."""
    s = pedals_served
    page = pedal_desk(browser, s)
    p = page.page
    volume = channel_pedal(p, "vocal").get_by_label("vocal volume")
    expect(volume.locator("option")).to_have_text(["none", "pedal", "wah"])
    volume.select_option("pedal")
    until(lambda: (midi_of(s) or {}).get("controls") == [{"control": "pedal", "volume": "vocal"}])
    closed_panel(p)
    pedals_list(p)
    expect(does(p, "pedal")).to_have_text("vocal volume")
    page.close()


def test_the_wah_sweeps_an_effects_parameter_from_its_key_and_says_it_plays_on_a_restart(browser, pedals_served):
    """From test_ui_midi_assign.py's wah test (#205), which came to master
    after the switch: the wah, the pedal in the toe's other mode (CC 11),
    sweeps a parameter as the pedal does, from its own select in the unit's
    pedal popover. As the pedal's port above, the line holds "Not playing
    yet" and the assignment's words are in Messages; the desk offers no
    Restart."""
    s = pedals_served
    page = pedal_desk(browser, s)
    p = page.page
    recorder_ready(p)
    group = unit_pedal(p, "overdrive")
    expect(group.get_by_label("overdrive pedal sweeps")).to_be_visible()
    sweep = group.get_by_label("overdrive wah sweeps")
    expect(sweep.locator("option")).to_have_text(["none", "Drive", "Tone", "Level"])
    sweep.select_option("Tone")
    until(lambda: midi_of(s) is not None)
    assert midi_of(s)["controls"] == [{"control": "wah", "parameter": "board/overdrive/Tone"}]
    expect(line(p)).to_have_text("Not playing yet")
    said = messages(p).filter(has_text="Assigned wah: board/overdrive/Tone")
    expect(said).to_have_count(1)
    expect(said).to_contain_text("It plays when electric_board restarts")
    p.keyboard.press("Escape")
    pedals_list(p)
    expect(does(p, "wah")).to_have_text("board/overdrive/Tone")
    expect(does(p, "pedal")).to_have_text("nothing on this rig")
    p.unroute_all(behavior="wait")
    page.close()


def test_the_toe_on_an_effects_on_off_plays_now_and_each_press_of_it_flips_the_effect(browser, pedals_served):
    """From test_ui_midi_assign.py's toe test (#205, #414's review): the toe
    switch, latching, is offered beside A to D for an effect's on/off;
    assigned, it plays now. The effect is off (bypassed) first, so each
    press changes it: on, off, on again."""
    s = pedals_served
    page = pedal_desk(browser, s)
    p = page.page
    onoff = unit_pedal(p, "overdrive").get_by_label("overdrive on/off")
    expect(onoff.locator("option")).to_have_text(["none", "A", "B", "C · Next", "D · Mute all", "toe"])
    onoff.select_option("toe")
    expect(line(p)).to_have_text("Assigned toe: board/overdrive on/off")
    expect(gear(p, "overdrive")).to_have_attribute("aria-label", "Pedal for overdrive: toe")
    assert midi_of(s) == {"controller": "fbv", "controls": [{"control": "toe", "bypass": "board/overdrive"}]}
    p.keyboard.press("Escape")
    pedals_list(p)
    expect(does(p, "toe")).to_have_text("board/overdrive on/off")
    toe = p.locator('#desk-panel .desk-pedal-row[data-control="toe"]')
    calls = lambda: [c[2] for c in s.rig.calls if c[:2] == ("set_bypass", "overdrive")]  # noqa: E731
    with s.rig.lock:
        s.rig.bypassed["overdrive"] = True  # off, as a press of the unit's light leaves it
    assert calls() == []
    s.pedals.press("toe")
    expect(toe).to_have_class(re.compile(r"\bheard-once\b"))
    until(lambda: calls() == [False] and s.rig.bypassed["overdrive"] is False)
    s.pedals.press("toe")
    until(lambda: calls() == [False, True] and s.rig.bypassed["overdrive"] is True)
    s.pedals.press("toe")
    until(lambda: calls() == [False, True, False] and s.rig.bypassed["overdrive"] is False)
    page.close()


def test_after_the_toe_the_pedals_sweep_is_heard_on_the_wahs_row(browser, pedals_served):
    """From test_ui_midi_assign.py (#205): the Pedals list's rows say what
    the board sent. The pedal's row has the sweep's value; after a press of
    the toe, the wah's does, and the pedal's keeps its last."""
    s = pedals_served
    page = pedal_desk(browser, s, edit=False)
    p = page.page
    pedals_list(p)
    value = lambda control: p.locator(f'#desk-panel .desk-pedal-row[data-control="{control}"] .desk-pedal-value')  # noqa: E731
    s.pedals.sweep(40)
    expect(value("pedal")).to_have_text("40")
    s.pedals.press("toe")
    s.pedals.sweep(90)
    expect(value("wah")).to_have_text("90")
    expect(value("pedal")).to_have_text("40")
    assert midi_of(s) is None, "heard, not assigned"
    page.close()


def test_the_compilers_refusal_is_said_on_the_line_and_nothing_is_written(browser, pedals_served):
    """From test_ui_midi_assign.py's said-in-the-panel test: a plugin added
    live and not saved (echo) cannot take A; the compiler's words in the
    line's title, the file as it was."""
    s = pedals_served
    with s.rig.lock:
        s.rig.chains["board"].insert(3, "echo")
        s.rig.info["echo"] = dict(s.rig.info["delay"])
        s.rig.bypassed["echo"] = False
        s.rig.classes["echo"] = dict(s.rig.classes["delay"])
    path = s.save.root / "config" / "rigs" / "electric_board.yaml"
    before = path.read_text()
    page = pedal_desk(browser, s)
    p = page.page
    unit_pedal(p, "echo").get_by_label("echo on/off").select_option("a")
    expect(line(p)).to_have_text(re.compile(r"^Not assigned"))
    # The title as the old one, over its lines: the line's own words first.
    expect(p.locator(".desk-msg")).to_have_attribute("title", re.compile(
        "^Not assigned: .*" + re.escape("bypass names 'echo', which is not in board's chain"), re.S))
    assert path.read_text() == before
    p.keyboard.press("Escape")
    pedals_list(p)
    expect(does(p, "a")).to_have_text("nothing on this rig")
    page.close()


def test_the_heard_light_the_pedals_value_and_the_light_in_words(browser, pedals_served):
    """From test_ui_midi_assign.py's heard-light and light-in-words tests:
    B is on nothing, and its light still comes on when it is pressed, in
    words too, and goes out again; the pedal's row shows its last value.
    Nothing is assigned by it."""
    s = pedals_served
    page = pedal_desk(browser, s, edit=False)
    p = page.page
    pedals_list(p)
    b = p.locator('#desk-panel .desk-pedal-row[data-control="b"]')
    said = b.locator(".desk-pedal-said")
    expect(b).not_to_have_class(re.compile(r"\blit\b"))
    expect(said).to_have_text("not heard yet")
    s.pedals.press("b")
    expect(b).to_have_class(re.compile(r"\blit\b.*\bheard-once\b|\bheard-once\b.*\blit\b"))
    expect(said).to_have_text("heard just now")
    s.pedals.sweep(90)
    expect(p.locator('#desk-panel .desk-pedal-row[data-control="pedal"] .desk-pedal-value')).to_have_text("90")
    expect(b).not_to_have_class(re.compile(r"\blit\b"), timeout=6000)  # and out again
    expect(b).to_have_class(re.compile(r"\bheard-once\b"))
    expect(said).to_have_text("heard before")
    assert midi_of(s) is None
    page.close()


def test_the_device_state_is_said_plainly(browser, pedals_served):
    """From test_ui_midi_assign.py: on the Pedals list's line."""
    s = pedals_served
    page = pedal_desk(browser, s)
    p = page.page
    pedals_list(p)
    expect(device_said(p)).to_have_text("fbv · listening")
    s.pedals.plugged = False
    expect(device_said(p)).to_have_text("fbv · not connected")
    closed_panel(p)
    unit_pedal(p, "overdrive").get_by_label("overdrive on/off").select_option("a")
    until(lambda: midi_of(s) is not None)
    pedals_list(p)
    expect(device_said(p)).to_have_text("fbv · waiting")
    expect(device_said(p)).to_have_attribute("title", "Waiting: this rig needs it, and it is not plugged in")
    s.pedals.plugged = True
    expect(device_said(p)).to_have_text("fbv · listening")
    page.close()


def test_a_rig_with_no_device_offers_no_pedal(browser):
    """From test_ui_midi_assign.py's shows-nothing-new test. The old rack
    drew no badge; the desk keeps every unit's keys where they are (#280),
    so each pedal key is there, off, and says there is no board, and a
    press opens nothing (the Pedals list's "No pedals" is
    test_ui_desk_tabs.py's)."""
    with Served(save=True) as s:
        page = desk_page(browser, s, unlocked=True)
        p = page.page
        g = gear(p, "overdrive")
        expect(g).to_have_attribute("aria-disabled", "true")
        expect(g).to_have_attribute("title", "No pedal board on this rig.")
        expect(g).not_to_have_class(re.compile(r"\blit\b"))
        g.dispatch_event("click")  # aria-disabled: Playwright's click would wait for it
        p.wait_for_timeout(300)
        expect(p.locator(".desk-pedal-pop")).to_be_hidden()
        expect(p.locator(".pedal-panel")).to_have_count(0)
        page.close()


@pytest.mark.parametrize("font", ["", "* { font-family: 'DejaVu Sans', 'Liberation Sans', sans-serif !important; letter-spacing: .08em; }"],
                         ids=["page fonts", "a wider fallback font"])
def test_at_phone_width_the_pedal_keys_and_panels_fit(browser, pedals_served, font):
    """From test_ui_midi_assign.py's badges-and-panels-fit test, on the
    stacked desk at 390 x 844: the pedal key's popover and a channel's
    Pedal section, after an assignment, each fit (`assert_fits`: no
    sideways scroll, nothing past the sides, no target under a thumb)."""
    s = pedals_served
    page = phone_page(browser, s, (390, 844), edit=True)
    p = page.page
    if font:
        p.add_style_tag(content=font)
    unit_pedal(p, "overdrive").get_by_label("overdrive on/off").select_option("a")
    until(lambda: midi_of(s) is not None)
    expect(gear(p, "overdrive")).to_have_attribute("aria-label", "Pedal for overdrive: A")
    unit_pedal(p, "overdrive")
    p.wait_for_timeout(300)
    assert_fits(p, "the pedal key's popover")
    p.keyboard.press("Escape")
    expect(p.locator(".desk-pedal-pop")).to_be_hidden()
    p.locator('.desk-strip[data-channel="vocal"] .desk-strip-more').click()
    expect(panel(p).get_by_role("group", name="Pedal for vocal")).to_be_attached()
    p.wait_for_timeout(300)
    assert_fits(p, "a channel's panel with its Pedal section")
    page.close()


def save_as(p, name):
    """Save as, from the library's Rigs tab, as test_ui_desk_library.py does it."""
    open_tab(p, "rig", "rigs")
    lib_key(p, "r:open:saveas").click()  # Save as's name and key, under the row (RIGBOX, #257)
    p.locator('#desk-panel input[name="desk-save-as"]').fill(name)
    lib_key(p, "r:saveas").click()


def test_a_save_as_whose_file_waits_for_a_restart_says_so(browser, monkeypatch):
    """From test_ui_midi_assign.py's says-so-and-offers-it test: the pedal
    on a volume (for the restart), then Save as from the library: the line's
    title says the rig plays as it was loaded until it restarts. The desk
    offers no Restart on its line (the old test pressed the activity
    zone's). Since #315 the line holds "Not playing yet" while the file's
    map waits, and the save's own words are in Messages beside it; the
    recorder is made ready, as test_ui_desk_messages.py's are, so the
    stand-in's old run is not what the line says."""
    from pathlib import Path

    import ui_fake
    from sushi_rig.rig import compile_named_rig

    def compile_(self, name, root, machine):
        self.compiled.append(name)
        return compile_named_rig(name, Path(root), Path(machine) if machine else None)

    monkeypatch.setattr(ui_fake.UiSave, "compile", compile_)
    with Served(save=True, pedals=True) as s:
        page = lib_page(browser, s, edit=True)
        p = page.page
        recorder_ready(p)
        status, answer = agent_client.ask(s.url, "POST", "/rig/midi/assign", {"control": "pedal", "volume": "board"})
        assert status == 200 and answer["how"] == "restart", answer
        save_as(p, "foo")
        expect(line(p)).to_have_text("Not playing yet")
        expect(p.locator(".desk-msg")).to_have_attribute("title", re.compile(re.escape("Sushi loads them when foo restarts")))
        closed_panel(p)
        said = messages(p).filter(has_text="Saved as foo")
        expect(said).to_have_count(1)
        expect(said).to_contain_text("It plays as it was loaded until it restarts (")
        p.unroute_all(behavior="wait")
        page.close()


def test_the_pedals_line_says_not_linked_while_sushis_input_is_not_there(browser):
    """From test_ui_midi_assign.py: a rig whose map has Sushi sweep the
    delay's mix; the Pedals list's line says when the board is not linked."""
    from ui_fake import RIG_FILE

    mapped = RIG_FILE + "midi:\n  controller: fbv\n  controls:\n  - {control: pedal, parameter: board/delay/FX Mix}\n"
    with Served(save=True, pedals=True, rig_file=mapped) as s:
        page = pedal_desk(browser, s, edit=False)
        p = page.page
        pedals_list(p)
        expect(device_said(p)).to_have_text("fbv · listening")
        s.pedals.sushi = False
        expect(device_said(p)).to_have_text("fbv · listening, not linked")
        expect(device_said(p)).to_have_attribute("title", "not linked: no ALSA MIDI input called 'Sushi' is listed")
        s.pedals.sushi = True
        expect(device_said(p)).to_have_text("fbv · listening")
        page.close()


def test_a_sweep_refused_for_unsaved_work_says_save_first_and_writes_nothing(browser, pedals_served):
    """From test_ui_midi_assign.py's saved-then-assigned test (#210): the
    pedal on a volume while a dial is unsaved is refused, "save first" in
    the line's title, nothing written. On the desk the owner saves (the
    Save key) and assigns again; the old activity zone's Save & assign is
    not on the desk (REPLACED-TESTS.md). Since #315 the line then holds
    "Not playing yet" while the file's map waits, and the assignment's own
    words are in Messages beside it; the recorder is made ready, as
    test_ui_desk_messages.py's are, so the stand-in's old run is not what
    the line says."""
    s = pedals_served
    page = pedal_desk(browser, s)
    p = page.page
    recorder_ready(p)
    assert agent_client.ask(s.url, "POST", "/live/parameter",
                            {"processor": "overdrive", "parameter": "Drive", "value": 0.4})[0] == 200
    channel_pedal(p, "vocal").get_by_label("vocal volume").select_option("pedal")
    expect(line(p)).to_have_text(re.compile(r"^Not assigned"))
    expect(p.locator(".desk-msg")).to_have_attribute("title", re.compile(re.escape("save first"), re.IGNORECASE))
    assert midi_of(s) is None, "nothing written"
    closed_panel(p)
    p.get_by_role("button", name=re.compile(r"^Save to electric_board")).click()
    expect(line(p)).to_have_text("Saved electric_board")
    channel_pedal(p, "vocal").get_by_label("vocal volume").select_option("pedal")
    until(lambda: (midi_of(s) or {}).get("controls") == [{"control": "pedal", "volume": "vocal"}])
    expect(line(p)).to_have_text("Not playing yet")
    expect(p.locator(".desk-msg")).to_have_attribute("title", re.compile(re.escape("Sushi loads them when electric_board restarts")))
    closed_panel(p)
    said = messages(p).filter(has_text="Assigned pedal: vocal volume")
    expect(said).to_have_count(1)
    expect(said).to_contain_text("It plays when electric_board restarts")
    p.unroute_all(behavior="wait")
    page.close()


# --------------------------------------------------------------------------- #
# New rig, from test_ui.py: the same form, in the desk's Rigs tab
# --------------------------------------------------------------------------- #

def new_rig_desk(browser, served):
    """The desk opened at `#new-rig` in Edit: the Rigs tab with New rig's
    form open (test_ui_desk_switch), filled from the agent's roles."""
    page = desk_at(browser, served, "#new-rig", True)
    p = page.page
    expect(p.locator("#desk-panel .desk-newrig")).to_be_visible()
    expect(p.get_by_label("Channel 1 input")).to_have_value("guitar-in")
    return page


def test_a_new_rig_is_made_from_the_desks_form_and_offered_to_switch_to(browser, files_served):
    page = new_rig_desk(browser, files_served)
    p = page.page
    # The input picker shows each role's port, and no output role.
    options = p.get_by_label("Channel 1 input").locator("option")
    expect(options).to_have_text(["Choose an input…", "guitar-in · iface:capture_AUX0", "vocal-in · iface:capture_AUX1",
                                  "keys-in · iface:capture_AUX2", "pair-in · iface:capture_AUX4 + iface:capture_AUX5"])
    expect(p.get_by_label("Channel 1 name")).to_have_value("guitar")
    p.get_by_label("Rig name").fill("two-guitars")
    expect(p.locator('[data-check="new-rig-name"]')).to_have_text("")  # a good name says nothing (#209)
    p.get_by_role("button", name="Add channel").click()
    expect(p.get_by_label("Channel 2 input")).to_have_value("vocal-in")
    # Two channels on one input: allowed, the agent's answer.
    p.get_by_label("Channel 2 input").select_option("guitar-in")
    p.get_by_label("Channel 2 name").fill("dirty")
    expect(p.locator("span.sub", has_text="of at most")).to_have_text("2 of at most 3")
    p.get_by_role("button", name="Create two-guitars").click()
    result = p.locator(".rigfile-result.ok")
    expect(result).to_contain_text("Made two-guitars")
    expect(result).to_have_attribute("title", re.compile(re.escape("Wrote config/rigs/two-guitars.yaml, a new rig with 2 channels.")))
    expect(result).to_have_attribute("title", re.compile(re.escape(
        f"Not committed: a new file git does not track yet, on commit {files_served.save.commit[:7]}. "
        "sushi-rig does not commit: that is yours to do.")))
    doc = rig_file(files_served, "two-guitars")
    assert [(c["name"], c["input"], c["width"]) for c in doc["channels"]] == [
        ("guitar", "guitar-in", "mono"), ("dirty", "guitar-in", "mono")]
    assert doc["master"] == {"output": "monitor-out", "chain": []}
    # The form is fresh again. The desk's result offers no switch: the new
    # rig is in the Rigs list, whose Switch asks and then switches.
    expect(p.get_by_label("Rig name")).to_have_value("")
    expect(result.get_by_role("button", name="Switch to two-guitars")).to_have_count(0)
    go = lib_key(p, "r:go:two-guitars")
    go.click()
    expect(go).to_have_text("Switch?")
    go.click()
    expect(p.locator(".desk-msg")).to_have_attribute("title", re.compile(re.escape("Switched to two-guitars live")))
    assert ["switch", "two-guitars"] in files_served.lifecycle.calls
    expect(p.locator(".desk-rig-word")).to_have_text(re.compile(r"^Up "))
    page.close()


def test_stereo_is_offered_only_where_the_role_allows_it_on_the_desks_form(browser, files_served):
    page = new_rig_desk(browser, files_served)
    p = page.page
    width = p.get_by_label("Channel 1 width")
    expect(width.locator("option[value=stereo]")).to_have_attribute("disabled", "")
    # The desk's form is the quiet one: the reason is the picker's title.
    expect(width).to_have_attribute("title", re.compile(re.escape(
        "stereo is not offered: role 'guitar-in' has 1 port(s) but this track routes it to 2 engine channel(s)")))
    expect(width).to_have_attribute("title", re.compile(re.escape("mono_to_stereo: true")))
    p.get_by_label("Channel 1 input").select_option("keys-in")
    expect(width.locator("option[value=stereo]")).not_to_have_attribute("disabled", "")
    width.select_option("stereo")
    # A pair gives stereo only, and the width follows the agent's answer.
    p.get_by_label("Channel 1 input").select_option("pair-in")
    expect(width).to_have_value("stereo")
    expect(width.locator("option[value=mono]")).to_have_attribute("disabled", "")
    page.close()


def test_add_channel_on_the_desks_form_refuses_past_the_ceiling_with_the_compilers_reason(browser, files_served):
    page = new_rig_desk(browser, files_served)
    p = page.page
    add = p.get_by_role("button", name="Add channel")
    add.click()
    add.click()
    expect(p.locator(".channel-draft")).to_have_count(3)
    add.click()
    expect(p.locator(".channel-draft")).to_have_count(3)
    expect(p.locator(".add-refused")).to_have_text("No more channels")
    expect(p.locator(".add-refused")).to_have_attribute("title",
        "No more channels: 4 channels need 10 outputs — 2 for the master and 2 for each channel's stem — "
        "and Sushi has 8, so a rig has at most 3 channels.")
    p.get_by_role("button", name="Remove channel 3").click()
    expect(p.locator(".add-refused")).to_have_count(0)
    page.close()


def new_rig_rows(p):
    """Each field of the open New rig form: its word's box, its control's
    box and the word drawn."""
    return p.evaluate("""() => [...document.querySelectorAll(
        '#desk-panel .desk-newrig .text-field, #desk-panel .desk-newrig .selector')].map((f) => {
      const word = f.querySelector(':scope > span').getBoundingClientRect();
      const control = f.querySelector('input, select').getBoundingClientRect();
      return { said: f.querySelector(':scope > span').textContent, name: f.querySelector('input, select').getAttribute('aria-label'),
        word: [word.left, word.top, word.right, word.bottom], control: [control.left, control.top, control.right, control.bottom] };
    })""")


@pytest.mark.parametrize("size", [(1280, 800), (390, 844)], ids=["laptop", "phone"])
def test_the_desks_new_rig_form_draws_each_field_a_thumb_high_on_a_row_beside_its_word(browser, files_served, size):
    """The New rig screen's form, in the panel: its name fields and pickers
    were drawn 142 and 177 px tall, the old screen's share of a wrapping
    row taken as a height in the panel's column. Each is the desk's thumb,
    44 px, its word to its left on the same row, a word or two, and they
    hold there as channels are added and its fields are typed in."""
    if size[0] > 932:
        page = new_rig_desk(browser, files_served)
        p = page.page
    else:
        page = phone_page(browser, files_served, size, edit=True)
        p = page.page
        p.locator('[data-opener="rig"]').click()
        p.locator('#desk-panel [data-key="r:newrig"]').click()
        expect(p.get_by_label("Channel 1 input")).to_have_value("guitar-in")
    p.get_by_role("button", name="Add channel").click()
    expect(p.locator(".channel-draft")).to_have_count(2)
    p.get_by_label("Rig name").fill("two-guitars")
    p.get_by_label("Channel 2 name").fill("dirty")
    rows = new_rig_rows(p)
    assert [r["name"] for r in rows] == ["Rig name"] + [f"Channel {i} {part}" for i in (1, 2)
                                                         for part in ("name", "input", "width", "starts from")]
    assert [r["said"] for r in rows] == ["Rig name"] + ["Name", "Input", "Width", "Start from"] * 2
    assert [r["control"][3] - r["control"][1] for r in rows] == [44] * 9, rows
    for r in rows:
        left, top, right, bottom = r["control"]
        assert r["word"][2] <= left, r  # the word to the control's left
        assert top <= r["word"][1] and r["word"][3] <= bottom, r  # on its row
        assert right <= size[0], r
    if size[0] <= 932:
        assert_fits(p, "the New rig form")
    page.close()


def test_the_agents_refusals_of_a_new_rig_are_shown_in_place_on_the_desk(browser, files_served):
    rigs = files_served.save.root / "config" / "rigs"
    page = new_rig_desk(browser, files_served)
    p = page.page
    # A name the page cannot know is taken: made behind its back.
    p.get_by_label("Rig name").fill("hall")
    (rigs / "hall.yaml").write_text("# made elsewhere\n")
    p.get_by_role("button", name="Create hall").click()
    refused = p.locator(".rigfile-result.refused")
    expect(refused).to_contain_text("Not made: hall")
    expect(refused).to_have_attribute("title", re.compile(re.escape("a rig called hall already exists (config/rigs/hall.yaml)")))
    assert (rigs / "hall.yaml").read_text() == "# made elsewhere\n"
    # A channel started from a chain whose names, made for it, would be past
    # the naming rule: the agent's refusal, in its words.
    p.get_by_label("Rig name").fill("copies")
    p.get_by_role("button", name="Add channel").click()
    p.get_by_label("Channel 1 name").fill("a" * 60)
    p.get_by_label("Channel 1 starts from").select_option(label="electric_board / board")
    p.get_by_role("button", name="Create copies").click()
    expect(refused).to_contain_text("Not made: copies")
    expect(refused).to_have_attribute("title", re.compile(re.escape(
        f"'{'a' * 60}_overdrive' would be the name of overdrive there")))
    assert not (rigs / "copies.yaml").exists()
    # A role gone from the machine file since the page read it: said with
    # the lines to add, which the agent never writes itself.
    machine = files_served.save.machine
    before = machine.read_text().replace('  keys-in: {ports: ["iface:capture_AUX2"], mono_to_stereo: true}\n', "")
    machine.write_text(before)
    p.get_by_label("Channel 2 starts from").select_option("")
    p.get_by_label("Channel 1 starts from").select_option("")
    p.get_by_label("Channel 2 input").select_option("keys-in")
    p.get_by_role("button", name="Create copies").click()
    expect(refused).to_have_attribute("title", re.compile(re.escape(
        "role 'keys-in' feeds a track but the machine file does not define it")))
    expect(refused.locator(".machine-hint")).to_contain_text("has no role keys-in. sushi-rig does not edit the machine file")
    assert machine.read_text() == before
    page.close()


def test_a_new_rig_that_moves_program_numbers_says_so_with_the_table_on_the_desk(browser, files_served):
    """A rig sorting before electric_board moves it from program 0 to 1."""
    page = new_rig_desk(browser, files_served)
    p = page.page
    p.get_by_label("Rig name").fill("aa-board")
    p.get_by_role("button", name="Create aa-board").click()
    moved = p.locator(".rigfile-result.ok")
    expect(moved).to_have_attribute("title", re.compile(re.escape(
        "Program Change numbers follow config/rigs by file name, so aa-board (program 0) "
        "moves 1 rig up one: program 0, which was electric_board, is now aa-board.")))
    expect(moved).to_have_attribute("title", re.compile(re.escape("electric_board: program 0 → 1")))
    page.close()


def test_an_input_change_with_unsaved_work_is_refused_on_the_line_until_saved(browser, files_served):
    s = files_served
    page = mix_page(browser, s)
    p = page.page
    agent_client.ask(s.url, "POST", "/live/parameter", {"processor": "overdrive", "parameter": "Drive", "value": 0.25})
    save = save_key(p)
    expect(save).to_have_attribute("aria-label", "Save to electric_board, 1 unsaved change")
    opened(p, "board")
    p.get_by_label("board input").select_option("keys-in")
    chan_key(p, "apply").click()
    expect(line(p)).to_have_text(re.compile("^Not changed: board's input"))
    expect(p.locator(".desk-msg")).to_have_attribute("title", re.compile(
        "electric_board is running with 1 change made through the agent and not saved"))
    expect(p.locator(".desk-msg")).to_have_attribute("title", re.compile("Save first"))
    assert rig_file(s)["channels"][0]["input"] == "guitar-in"
    # Saved, the same change goes through.
    save.click()
    expect(line(p)).to_have_text("Saved electric_board")
    chan_key(p, "apply").click()
    expect(line(p)).to_have_text(re.compile("^Changed board's input"))
    assert rig_file(s)["channels"][0]["input"] == "keys-in"
    page.close()


def test_an_input_changes_answer_is_said_even_when_a_poll_lands_while_it_is_written(browser, files_served, monkeypatch):
    """A poll that saw the run change replaced the edit state while a write
    was in flight, and the write's answer went to an object nothing drew.
    The write is held a moment here, and the run changes meanwhile."""
    import time
    from datetime import timedelta

    import sushi_rig.rigfile as rigfile
    real, started = rigfile.write_rig, []

    def slow(*args, **kwargs):
        started.append(time.monotonic())
        time.sleep(2.5)
        return real(*args, **kwargs)
    monkeypatch.setattr(rigfile, "write_rig", slow)
    page = mix_page(browser, files_served)
    p = page.page
    opened(p, "vocal")
    p.get_by_label("vocal input").select_option("keys-in")
    chan_key(p, "apply").click()
    until(lambda: started)
    # The run starts again elsewhere while the file is written: a new start time.
    files_served.lifecycle.started = files_served.lifecycle.started + timedelta(minutes=1)
    expect(line(p)).to_have_text(re.compile("^Changed vocal's input"), timeout=8000)
    # The run changed, so the channel's panel has closed (test_ui_desk_mix);
    # the file holds the change the line says.
    assert rig_file(files_served)["channels"][1]["input"] == "keys-in"
    page.close()


# --------------------------------------------------------------------------- #
# The amp, from test_ui.py: its unit and panel on the desk
# --------------------------------------------------------------------------- #

def test_an_amp_change_carla_does_not_answer_is_said_on_the_line_and_its_dial(browser):
    with Served(amp=True) as s:
        page = amp_desk(browser, s)
        p = page.page
        amp_drawn(p)
        s.amp.carla.answering = False
        amp_unit(p).get_by_role("slider", name="amp Input Lvl").focus()
        p.keyboard.press("ArrowRight")
        expect(p.locator(".desk-msg")).to_have_attribute("title", re.compile("Carla is not answering"))
        expect(amp_unit(p).locator(".failed")).to_have_count(1)
        expect(amp_unit(p).locator(".failed")).to_have_attribute("title", re.compile("Carla is not answering"))
        assert s.amp.carla.sent == []
        page.close()


def test_a_model_load_that_failed_says_so_and_that_the_old_one_is_back(browser):
    from sushi_rig.supervisor import AmpRestart
    with Served(amp=True) as s:
        s.amp.restart_result = AmpRestart(False, "Carla exited as it started (status 1)", pid=7, restored=True)
        page = amp_desk(browser, s)
        p = page.page
        amp_drawn(p)
        amp_opened(p)
        a = p.locator(".desk-amp")
        a.get_by_role("combobox", name="Amp model").select_option(label="Edge")
        load = a.locator(".desk-amp-load")
        load.click()
        expect(load).to_have_text("Restart?")
        load.click()
        until(lambda: s.amp.restarts)
        # Said on the line and kept in Messages, which the line opens: the
        # agent's own last error can be newer on the line by the time it is read.
        p.locator(".desk-msg").click()
        said = p.locator("#desk-panel .desk-msg-row", has_text="Amp model not changed: Edge")
        expect(said).to_have_count(1)
        expect(said).to_contain_text("Carla exited as it started (status 1); the previous model was brought back")
        expect(amp_unit(p).locator(".desk-pinned-name")).to_have_text("Clean Room")
        page.close()


def test_a_model_copied_in_while_the_desk_is_open_shows_in_the_amps_picker(browser):
    from test_ui import advance
    from ui_fake import nam
    with Served(amp=True) as s:
        page = Page.__new__(Page)
        page.page = browser.new_page(viewport={"width": 1280, "height": 800})
        page.errors = []
        asked = []
        p = page.page
        p.on("request", lambda r: asked.append(r.url) if r.url.endswith("/amp/models") else None)
        p.clock.install()
        count_fetches(p)  # a jump of the clock lets them come back (`advance`)
        p.goto(s.url + "/#desk")
        p.evaluate("() => localStorage.setItem('sushi-rig.locked', 'off')")
        p.reload()
        amp_drawn(p)
        amp_opened(p)
        picker = p.locator(".desk-amp").get_by_role("combobox", name="Amp model")
        expect(picker.locator("option[value$='Edge.nam']")).to_have_count(1)
        before = len(asked)
        nam(s.amp.root / "amp" / "models" / "Fresh.nam", "Fresh")
        advance(p, 10)
        assert len(asked) == before, "not asked on every poll"
        advance(p, 22)
        expect(picker.locator("option[value$='Fresh.nam']")).to_have_count(1)
        assert len(asked) == before + 1
        page.close()


# --------------------------------------------------------------------------- #
# Profiles, from test_ui.py: on the desk's units, its panel and Agent lamp
# --------------------------------------------------------------------------- #

def desk_lamp(p, key):
    return p.locator(f'.desk-lamp[data-lamp="{key}"]')


@pytest.mark.parametrize("how", ["config_name", "started_at", "rig switch in the log"])
def test_a_rig_with_the_same_names_and_another_plugin_gets_that_plugins_profile_on_the_desk(browser, served, how):
    from datetime import datetime, timezone

    from test_ui import GXTS9, gxts9_info
    page = desk_page(browser, served)
    p = page.page
    delay = p.locator('.desk-unit[data-unit="delay"]')
    overdrive = p.locator('.desk-unit[data-unit="overdrive"] .desk-dial-name')
    # The profile's three primary dials, its choice first, on the overdrive
    # before anything changes. Named, not read off the page once: a read
    # taken while the desk holds a new run's chain back (blank plates until
    # its plugins are read, `deskKeep`) is [], which a blank delay matches
    # too, and CI caught one landing there.
    profiled = ["Drive", "Level", "Tone"]
    # This wait is for GET /profiles, not a redraw: `desk_page` does not wait
    # for it, and the rack is drawn unprofiled (Level, Tone, Drive) once the
    # hold for it ends (HOLD_MS). The agent reads every profile per request,
    # and under a heavily loaded runner that answer took 4 to 10 s (asked
    # 1 to 2.5 s after the page opened), past the default 5 s.
    expect(overdrive).to_have_text(profiled, timeout=30000)
    expect(delay.locator(".desk-dial-name")).not_to_contain_text(["Drive"])
    with served.rig.lock:  # the agent reads the rig from its worker threads
        served.rig.classes["delay"] = {"uri": GXTS9, "uid": None, "type": "lv2"}
        served.rig.info["delay"] = gxts9_info()
    before = served.state["describe"]
    if how == "config_name":
        served.state["describe"] = lambda: {**before(), "config_name": "electric_board_2", "rig": "electric_board_2"}
    elif how == "started_at":
        served.state["describe"] = lambda: {**before(), "started_at": datetime.now(timezone.utc).isoformat()}
    else:  # a live swap (#93) writes a rig entry and need not restart
        served._loop.call_soon_threadsafe(served.agent._record, "rig", {"rig": "electric_board", "program": 3}, "electric_board")
    # The same three on the delay, as on the overdrive, which keeps them.
    expect(delay.locator(".desk-dial-name")).to_have_text(profiled)
    expect(overdrive).to_have_text(profiled)
    expect(delay.get_by_role("slider")).to_have_count(3)
    expect(delay.get_by_role("slider", name="delay Drive", exact=True)).to_have_attribute("aria-valuetext", "0.50")
    page.close()


def test_profile_problems_are_said_once_on_the_desk_and_not_fetched_for_again(browser, tmp_path):
    from test_ui import BAD_PROFILE, advance, profiles_root
    with Served(root=profiles_root(tmp_path, ("bad.yaml", BAD_PROFILE))) as served:
        page = Page.__new__(Page)
        page.page = browser.new_page(viewport={"width": 1280, "height": 800})
        page.errors = []
        asked = []
        p = page.page
        p.on("request", lambda r: asked.append(r.url) if r.url.endswith("/profiles") else None)
        p.clock.install()
        count_fetches(p)  # a jump of the clock lets them come back (`advance`)
        p.goto(served.url + "/#desk")
        # Said in Messages, which the line opens, as the old header's box said it.
        p.locator(".desk-msg").click()
        said = p.locator("#desk-panel .desk-msg-row[data-problem]", has_text="Profile")
        expect(said).to_contain_text("bad.yaml")
        expect(said).to_contain_text("Drive's group is not a name")
        advance(p, 15)
        assert len(asked) == 1, "a loader problem is not a failed fetch"
        expect(p.locator('.desk-unit[data-unit="overdrive"] .desk-dial-name')).to_have_text(["Drive", "Level", "Tone"])  # by its profile
        page.close()


def test_profiles_and_names_that_fail_to_arrive_are_asked_for_again_and_hold_the_desk_up_for_nothing(browser, served):
    from test_ui import advance
    page = Page.__new__(Page)
    page.page = browser.new_page(viewport={"width": 1280, "height": 800})
    page.errors = []
    p = page.page
    calls = {"profiles": 0, "library": 0}
    held = []

    def profiles(route):
        calls["profiles"] += 1
        if calls["profiles"] == 1:
            route.fulfill(status=500, json={"ok": False, "reason": "profiles folder unreadable (test)"})
        else:
            route.continue_()

    def library(route):
        calls["library"] += 1
        if calls["library"] == 1:
            held.append(route)  # the first library build has not finished
        else:
            route.continue_()
    p.route("**/profiles", profiles)
    p.route("**/library", library)
    p.clock.install()
    count_fetches(p)  # a jump of the clock lets them come back (`advance`)
    p.goto(served.url + "/#desk")
    # The rig shows while the library is still being built (the open tab's chain).
    expect(p.locator(".desk-unit:not(.desk-blank)")).to_have_count(3)
    p.locator(".desk-msg").click()
    said = p.locator("#desk-panel .desk-msg-row[data-problem]", has_text="Profiles could not be read")
    expect(said).to_have_count(1)
    expect(said).to_contain_text("profiles folder unreadable (test)")
    held[0].abort()
    advance(p, 12)
    assert calls == {"profiles": 2, "library": 2}
    expect(p.locator('.desk-unit[data-unit="overdrive"] .desk-dial-name')).to_have_text(["Drive", "Level", "Tone"])  # by its profile
    expect(said).to_have_count(0)
    page.close()


def test_a_toggle_control_on_a_linear_scale_says_whether_it_is_on_in_the_desks_panel(browser, tmp_path):
    from test_ui import TOGGLE_PROFILE, profiles_root
    with Served(root=profiles_root(tmp_path, ("delay.yaml", TOGGLE_PROFILE))) as served:
        page = desk_page(browser, served, unlocked=True)
        p = page.page
        panel_opened(p, "delay")
        switch = p.locator("#desk-panel").get_by_role("button", name="delay FX Mix", exact=True)
        expect(switch).to_have_attribute("aria-pressed", "false")  # 0.30
        with served.rig.lock:
            served.rig.info["delay"]["FX Mix"]["value"] = 0.7
        served.push()  # as a pedal moving it is pushed
        expect(switch).to_have_attribute("aria-pressed", "true")
        switch.click()
        until(lambda: served.rig.info["delay"]["FX Mix"]["value"] == 0.0)
        expect(switch).to_have_attribute("aria-pressed", "false")
        page.close()
