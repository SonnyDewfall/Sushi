"""Old tests of the plugin library (#129), from test_ui_library.py, ported
to the desk at the switch (the UI plan of 2 Dec 2026, its pull request 14):
the Plugins tab where the drawer was, its place where the rack's add slots
were, a unit's round Remove key where its row's was, and the message line
where a refusal was said in place.

Each keeps the old test's name. tool/tests/REPLACED-TESTS.md lists each
beside the one it came from, with what did not come across.

Chromium against a real agent over the stand-in rig (`ui_fake`), with the
library read from the captured bundles in `fixtures/lv2`
(`ui_fake.fixture_library`).
"""

from __future__ import annotations

import copy
import re

import pytest

pytest.importorskip("aiohttp")

from test_ui import Page, browser, expect, until  # noqa: E402,F401
from test_ui_desk_library import key, lib_page, open_tab, tab  # noqa: E402
from test_ui_desk_ported_knobs import knob  # noqa: E402
from test_ui_tabs import settled  # noqa: E402
from ui_fake import GXTS9, MDA_DELAY, Served, fixture_library  # noqa: E402

MVERB = "http://distrho.sf.net/plugins/MVerb"
DARC_MONO = "http://gareus.org/oss/lv2/darc#mono"
NAM = "http://github.com/mikeoliphant/neural-amp-modeler-lv2"


@pytest.fixture
def lib():
    with Served(library=fixture_library) as served:
        yield served


def library_page(browser, served, edit=True):
    page = lib_page(browser, served, edit=edit)
    settled(page.page)
    return page


def plugins(p):
    """The Plugins tab, opened from the rack's Add, on the open chain."""
    open_tab(p, "add", "plugins")


def entry(p, uri):
    return p.locator(f'#desk-panel .desk-lib-plugin[data-uri="{uri}"]')


def add(p, uri):
    return entry(p, uri).locator(".desk-lib-key")


def place(p):
    return p.locator('#desk-panel select[name="desk-add-place"]')


def shown(p):
    """The names of the plugins drawn in the rack's open chain, in order."""
    return p.locator('.desk-rack .desk-unit:not([data-unit=""]) .desk-unit-name')


def rack_tab(p, name):
    return p.locator(f'.desk-rack .desk-tab[data-tab="{name}"]')


def unit(p, name):
    return p.locator(f'.desk-rack .desk-unit[data-unit="{name}"]')


def close_panel(p):
    """The panel lies over the rack: closed, to reach a unit's keys."""
    p.locator(".desk-panel-close").click()
    expect(p.locator("#desk-panel")).to_be_hidden()


def unsaved_count(p, count):
    expect(p.locator(".desk-save")).to_have_accessible_name(
        "Save to electric_board" + (f", {count} unsaved change{'s' if count > 1 else ''}" if count else ""))


def line(p):
    return p.locator(".desk-msg-text")


def msg(p):
    return p.locator(".desk-msg")


def test_a_mono_plugin_comes_with_its_hidden_copy_and_its_remove_takes_both(browser, lib):
    """The rack's "mono" badge on the unit is not drawn on the desk
    (REPLACED-TESTS.md: ported (part), MONOMARK)."""
    page = library_page(browser, lib)
    p = page.page
    rack_tab(p, "vocal").click()
    plugins(p)
    expect(p.locator("#desk-panel .desk-lib-target h3")).to_have_text("Add to vocal")
    place(p).select_option(label="At the start")
    add(p, GXTS9).click()
    until(lambda: lib.rig.chains["vocal"] == ["gxtubescreamer", "gxtubescreamer_to_stereo", "vocal_delay", "vocal_send"])
    expect(shown(p)).to_have_text(["gxtubescreamer", "vocal_delay"]), "its copy is not shown"
    # No place to add after the copy: what follows it goes past it.
    expect(place(p).locator("option")).to_have_text(["At the start", "After gxtubescreamer", "After vocal_delay"])
    unsaved_count(p, 1)
    close_panel(p)
    # One tap since #209 (it asked first until then): the one Undo puts it back.
    unit(p, "gxtubescreamer").locator(".desk-remove").click()
    until(lambda: lib.rig.chains["vocal"] == ["vocal_delay", "vocal_send"])
    expect(shown(p)).to_have_text(["vocal_delay"])
    unsaved_count(p, 0)  # added and taken out again is no change
    page.close()


def test_the_collapse_warning_is_shown_before_a_mono_plugin_follows_a_stereo_one(browser, lib):
    """The desk's word for it is "Narrows", the whole warning its title.
    Once added, the rack's badge saying the same is not drawn on the desk
    (REPLACED-TESTS.md: ported (part), MONOMARK)."""
    page = library_page(browser, lib)
    p = page.page
    plugins(p)
    word = lambda uri: entry(p, uri).locator(".desk-lib-word")  # noqa: E731
    # The delay is stereo (plugin-ports.txt: 2 out): a mono plugin after it collapses its width.
    place(p).select_option(label="After delay")
    expect(word(GXTS9)).to_have_text("Narrows")
    expect(word(GXTS9)).to_have_attribute("title", "after delay: this collapses its stereo width")
    expect(word(GXTS9)).to_have_class(re.compile(r"\bwarn\b"))
    expect(word(DARC_MONO)).to_have_attribute("title", "after delay: this collapses its stereo width")
    expect(word(MDA_DELAY)).to_have_text("")
    expect(word(MVERB)).to_have_text("")
    # At the start nothing comes before it: no warning, only its width.
    place(p).select_option(label="At the start")
    expect(word(GXTS9)).not_to_have_text("Narrows")
    expect(word(GXTS9)).not_to_have_class(re.compile(r"\bwarn\b"))
    expect(word(GXTS9)).not_to_have_attribute("title", re.compile("collapses"))
    place(p).select_option(label="After delay")
    add(p, GXTS9).click()
    until(lambda: lib.rig.chains["board"][3:5] == ["gxtubescreamer", "gxtubescreamer_to_stereo"])
    expect(shown(p)).to_have_text(["overdrive", "octave", "delay", "gxtubescreamer"])
    page.close()


def test_with_no_rig_running_the_library_can_be_browsed_and_nothing_added(browser):
    """The old drawer's heading, "Look through what can be added.", is not
    the desk's (REPLACED-TESTS.md: ported (part)); why nothing can be added
    is the tab's note, whole in its title."""
    with Served(library=fixture_library, describe=lambda: {"verdict": "absent", "running": False,
                                                           "message": "No rig is running."}) as served:
        page = Page(browser, served.url + "/#desk")
        p = page.page
        expect(p.locator(".desk-rig-word")).to_have_text("Off")
        open_tab(p, "rig", "rigs")
        tab(p, "plugins").click()
        expect(tab(p, "plugins")).to_have_attribute("aria-selected", "true")
        # The old drawer's "Look through what can be added." has no
        # counterpart: the tab lists what can be, with no chain to add to.
        says = p.locator("#desk-panel .desk-lib-target .desk-lib-says")
        expect(says).to_have_attribute("title", "No rig is running, so nothing can be added: start one under RIGS.")
        expect(place(p)).to_be_disabled()
        expect(entry(p, MDA_DELAY)).to_be_visible()
        expect(p.locator('#desk-panel .desk-lib-key[data-key^="p:add:"]:not([aria-disabled="true"])')).to_have_count(0)
        assert served.rig.writes() == []
        page.close()


def test_a_plugin_the_agent_refuses_says_its_reason_in_place_and_sushi_is_not_touched(browser):
    """Said on the line, whole in its title and in Messages, where it is
    dismissed. The old place's "Add" and "board" beside the words, and its
    role of alert, have no counterpart on the line (REPLACED-TESTS.md:
    ported (part))."""
    def library():
        built = copy.deepcopy(fixture_library())
        for e in built["plugins"]:
            if e["uri"] == MVERB:
                e["audio"] = None  # as if plugin-ports.txt did not list it
        return built

    with Served(library=library) as served:
        page = library_page(browser, served)
        p = page.page
        plugins(p)
        place(p).select_option(label="After delay")
        # The amp is listed, off, with the library's reason; nothing to send.
        expect(add(p, NAM)).to_have_attribute("aria-disabled", "true")
        expect(add(p, NAM)).to_have_attribute("title", re.compile("\nCannot be added: the amp runs in Carla"))
        add(p, MVERB).click()
        expect(line(p)).to_have_text("Not added: mverb")
        expect(msg(p)).to_have_attribute("data-tone", "bad")
        expect(msg(p)).to_have_attribute("title", re.compile("^" + re.escape("Not added: mverb\nMVerb")))
        expect(msg(p)).to_have_attribute("title", re.compile(re.escape("is not in plugin-ports.txt")))
        assert served.rig.writes() == [] and not any(c[0] == "walk" for c in served.rig.calls), \
            "refused from the manifest, before Sushi is asked anything"
        expect(shown(p)).to_have_text(["overdrive", "octave", "delay"])
        msg(p).click()
        row = p.locator("#desk-panel .desk-msg-row.standing", has_text="Not added: mverb")
        expect(row).to_have_count(1)
        row.get_by_role("button", name=re.compile("^Dismiss")).click()
        expect(row).to_have_count(0)
        expect(line(p)).not_to_have_text("Not added: mverb")
        page.close()


def test_an_add_over_the_cpu_budget_is_refused_in_place_with_the_load_measured(browser, lib):
    """#137: the agent reads the load the Load plate shows before an add,
    and refuses one over 80 % of the block with the figure. The desk says
    it on the line, and nothing reaches Sushi. The old place's "Add" and
    "board", and its role of alert, have no counterpart on the line
    (REPLACED-TESTS.md: ported (part))."""
    lib.pw_top_output = lib.pw_top_output.replace("0.23    2", "0.83    2")  # NAM's B/Q: the rig at 86 %
    page = library_page(browser, lib)
    p = page.page
    plugins(p)
    place(p).select_option(label="After overdrive")
    add(p, MDA_DELAY).click()
    expect(line(p)).to_have_text(re.compile(r"^Not added"))
    expect(msg(p)).to_have_attribute("data-tone", "bad")
    expect(msg(p)).to_have_attribute("title", re.compile(re.escape(
        "the rig is using 86% of its 21.333 ms block, over the 80% a live add may start from")))
    expect(msg(p)).to_have_attribute("title", re.compile(re.escape("bypass or remove a plugin to make room")))
    assert not any(c[0] in ("add", "walk") for c in lib.rig.calls), "refused before Sushi is asked anything"
    expect(shown(p)).to_have_text(["overdrive", "octave", "delay"])
    # The key is free again, not left adding.
    expect(add(p, MDA_DELAY)).to_have_text("Add")
    expect(add(p, MDA_DELAY)).not_to_have_attribute("aria-busy", "true")
    unsaved_count(p, 0)
    page.close()


def test_undo_takes_an_add_out_with_its_copy_and_puts_a_remove_back_with_its_settings(browser, lib):
    page = library_page(browser, lib)
    p = page.page
    undo = p.locator(".desk-undo")
    # An add, undone: the plugin and its copy go.
    plugins(p)
    place(p).select_option(label="After overdrive")
    add(p, DARC_MONO).click()
    name = "x42_comp_dynamic_compressor_mono"
    until(lambda: lib.rig.chains["board"][1:3] == [name, name + "_to_stereo"])
    expect(undo).to_have_attribute("title", f"Undo add {name}")
    undo.click()
    until(lambda: lib.rig.chains["board"] == ["overdrive", "octave", "delay", "board_send"])
    expect(shown(p)).to_have_text(["overdrive", "octave", "delay"])
    unsaved_count(p, 0)
    # A remove, undone: back where it was, with the value it had, not its default.
    close_panel(p)
    unit(p, "delay").locator(".desk-more").click()
    expect(p.locator(".desk-panel-name")).to_have_text("delay")
    feedback = knob(p, "delay Feedback")
    feedback.focus()
    for _ in range(5):
        p.keyboard.press("ArrowUp")
    until(lambda: abs(lib.rig.info["delay"]["Feedback"]["value"] - 0.40) < 1e-6)
    close_panel(p)
    unit(p, "delay").locator(".desk-remove").click()  # one tap since #209: no confirm
    until(lambda: lib.rig.chains["board"] == ["overdrive", "octave", "board_send"])
    expect(shown(p)).to_have_text(["overdrive", "octave"])
    expect(undo).to_have_attribute("title", "Undo remove delay")
    undo.click()
    until(lambda: lib.rig.chains["board"] == ["overdrive", "octave", "delay", "board_send"])
    expect(shown(p)).to_have_text(["overdrive", "octave", "delay"])
    unit(p, "delay").locator(".desk-more").click()
    expect(knob(p, "delay Feedback")).to_have_attribute("aria-valuetext", "0.40")
    assert abs(lib.rig.info["delay"]["Feedback"]["value"] - 0.40) < 1e-6
    unsaved_count(p, 1)  # the Feedback turned, back with it
    page.close()


def ear(p, name):
    """A unit's left ear: its handle, which ArrowUp and ArrowDown move."""
    return unit(p, name).locator(".desk-handle-left")


def move(p, name, direction):
    ear(p, name).focus()
    p.keyboard.press("ArrowUp" if direction == "up" else "ArrowDown")


def test_moves_work_on_every_unit_shown_and_never_part_a_mono_plugin_from_its_copy(browser, lib):
    """The old rows' Move up and Move down are the desk unit's ear, moved
    by ArrowUp and ArrowDown (or dragged); at a chain's end it moves
    nothing, and its title says why."""
    page = library_page(browser, lib)
    p = page.page
    plugins(p)
    place(p).select_option(label="After overdrive")
    add(p, GXTS9).click()
    pair = ["gxtubescreamer", "gxtubescreamer_to_stereo"]
    until(lambda: lib.rig.chains["board"] == ["overdrive", *pair, "octave", "delay", "board_send"])
    close_panel(p)
    expect(shown(p)).to_have_text(["overdrive", "gxtubescreamer", "octave", "delay"])

    def board():
        return lib.rig.chains["board"]

    # The mono plugin down past the (bypassed) octave, then the delay: its copy with it each time.
    move(p, "gxtubescreamer", "down")
    until(lambda: board() == ["overdrive", "octave", *pair, "delay", "board_send"])
    move(p, "gxtubescreamer", "down")
    until(lambda: board() == ["overdrive", "octave", "delay", *pair, "board_send"])
    expect(shown(p)).to_have_text(["overdrive", "octave", "delay", "gxtubescreamer"])
    # At the end: not offered, and nothing moves.
    expect(ear(p, "gxtubescreamer")).to_have_attribute("title", re.compile(r"\ngxtubescreamer is last in board: it cannot go down\.$"))
    move(p, "gxtubescreamer", "down")
    p.wait_for_timeout(600)
    assert board() == ["overdrive", "octave", "delay", *pair, "board_send"]
    # Past it from the other side: the delay down past the pair, as one.
    move(p, "delay", "down")
    until(lambda: board() == ["overdrive", "octave", *pair, "delay", "board_send"])
    # The octave moves too; and the first unit up is not offered.
    move(p, "octave", "down")
    until(lambda: board() == ["overdrive", *pair, "octave", "delay", "board_send"])
    expect(ear(p, "overdrive")).to_have_attribute("title", re.compile(r"\noverdrive is first in board: it cannot go up\.$"))
    move(p, "overdrive", "up")
    p.wait_for_timeout(600)
    assert board() == ["overdrive", *pair, "octave", "delay", "board_send"]
    move(p, "overdrive", "down")
    until(lambda: board() == [*pair, "overdrive", "octave", "delay", "board_send"])
    expect(shown(p)).to_have_text(["gxtubescreamer", "overdrive", "octave", "delay"])
    # On Master too, where the return stays first.
    rack_tab(p, "master").click()
    plugins(p)
    place(p).select_option(label="At the start")
    add(p, MDA_DELAY).click()
    until(lambda: "mda_delay" in lib.rig.chains["master"])
    place(p).select_option(label="After mda_delay")
    add(p, MVERB).click()
    until(lambda: lib.rig.chains["master"] == ["master_return", "mda_delay", "mverb", "master_limiter"])
    close_panel(p)
    expect(ear(p, "mda_delay")).to_have_attribute("title", re.compile(r"\nmda_delay is first in master: it cannot go up\.$"))
    move(p, "mda_delay", "up")
    p.wait_for_timeout(600)
    assert lib.rig.chains["master"] == ["master_return", "mda_delay", "mverb", "master_limiter"]
    move(p, "mverb", "up")
    until(lambda: lib.rig.chains["master"] == ["master_return", "mverb", "mda_delay", "master_limiter"])
    for chain in lib.rig.chains.values():
        for i, name in enumerate(chain):
            if name.endswith("_to_stereo"):
                assert chain[i - 1] == name[: -len("_to_stereo")], chain
    page.close()
