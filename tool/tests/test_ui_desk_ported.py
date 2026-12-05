"""Old pages' tests ported to the desk at the switch (the UI plan of 2 Dec
2026, its pull request 14), where nothing on the desk held what they held.

Each keeps the old test's name where its words still fit, and says which
it came from; tool/tests/REPLACED-TESTS.md lists every test the switch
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

from test_ui import browser, expect, served  # noqa: E402,F401
from test_ui_desk import LONG_ARM_MS, desk_page, until  # noqa: E402
from test_ui_desk_library import key as lib_key  # noqa: E402
from test_ui_desk_library import lib_page, open_tab  # noqa: E402
from test_ui_desk_mix import line, mix_page, opened, panel, strip  # noqa: E402
from test_ui_desk_phone import assert_fits, phone_page  # noqa: E402
from test_ui_desk_rest import cuff  # noqa: E402
from test_ui_midi_assign import midi_of  # noqa: E402
from ui_fake import Served  # noqa: E402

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
    s.pedals.sweep(0)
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
    expect(onoff.locator("option")).to_have_text(["none", "A", "B", "C · Next", "D · Mute all"])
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
        ["none", "A (now board/overdrive on/off)", "B", "C · Next", "D · Mute all"])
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
    pressed the activity zone's)."""
    s = pedals_served
    page = pedal_desk(browser, s)
    p = page.page
    sweep = unit_pedal(p, "overdrive").get_by_label("overdrive pedal sweeps")
    # The profile's controls, in its order: not the plugin's own BYPASS, which it hides.
    expect(sweep.locator("option")).to_have_text(["none", "Drive", "Tone", "Level"])
    sweep.select_option("Drive")
    expect(line(p)).to_have_text("Assigned pedal: board/overdrive/Drive")
    expect(p.locator(".desk-msg")).to_have_attribute("title", re.compile(re.escape("It plays when electric_board restarts")))
    assert midi_of(s)["controls"] == [{"control": "pedal", "parameter": "board/overdrive/Drive"}]
    pedals_list(p)
    expect(does(p, "pedal")).to_have_text("board/overdrive/Drive")
    page.close()


def test_a_pedal_on_a_channels_volume_from_its_panel(browser, pedals_served):
    """From test_ui_midi_assign.py's from-its-strip test."""
    s = pedals_served
    page = pedal_desk(browser, s)
    p = page.page
    volume = channel_pedal(p, "vocal").get_by_label("vocal volume")
    expect(volume.locator("option")).to_have_text(["none", "pedal"])
    volume.select_option("pedal")
    until(lambda: (midi_of(s) or {}).get("controls") == [{"control": "pedal", "volume": "vocal"}])
    closed_panel(p)
    pedals_list(p)
    expect(does(p, "pedal")).to_have_text("vocal volume")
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
    p.locator('#desk-panel input[name="desk-save-as"]').fill(name)
    lib_key(p, "r:saveas").click()


def test_a_save_as_whose_file_waits_for_a_restart_says_so(browser, monkeypatch):
    """From test_ui_midi_assign.py's says-so-and-offers-it test: the pedal
    on a volume (for the restart), then Save as from the library: the line's
    title says the rig plays as it was loaded until it restarts. The desk
    offers no Restart on its line (the old test pressed the activity
    zone's)."""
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
        status, answer = agent_client.ask(s.url, "POST", "/rig/midi/assign", {"control": "pedal", "volume": "board"})
        assert status == 200 and answer["how"] == "restart", answer
        save_as(p, "foo")
        expect(line(p)).to_have_text("Saved as foo")
        expect(p.locator(".desk-msg")).to_have_attribute("title", re.compile(re.escape("It plays as it was loaded until it restarts (")))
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
    not on the desk (REPLACED-TESTS.md)."""
    s = pedals_served
    page = pedal_desk(browser, s)
    p = page.page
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
    expect(p.locator(".desk-msg")).to_have_attribute("title", re.compile(re.escape("It plays when electric_board restarts")))
    page.close()
