"""Old tests of the plugin library (#129), from test_ui_library.py, ported
to the desk at the switch (the UI plan of 2 Dec 2026, its pull request 14):
the Plugins tab where the drawer was, its place where the rack's add slots
were, a unit's round Remove key where its row's was, and the message line
where a refusal was said in place.

Not here: a dial held while another device adds a plugin ahead of it.
The desk leaves the held unit's place as it was until the dial is let go,
so the rack shows a name twice; the old test was dropped
(REPLACED-TESTS.md, HELDSLOT). Nor a library opened for one run adding
nothing to the next: the desk does that since #314, in its own tests
(RUNGUARD).

Each keeps the old test's name. tool/tests/REPLACED-TESTS.md lists each
beside the one it came from, with what did not come across.

Chromium against a real agent over the stand-in rig (`ui_fake`), with the
library read from the captured bundles in `fixtures/lv2`
(`ui_fake.fixture_library`).
"""

from __future__ import annotations

import copy
import re
import threading

import pytest

pytest.importorskip("aiohttp")

from test_ui import Page, browser, expect, post, until  # noqa: E402,F401
from test_ui_desk import pumped  # noqa: E402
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
    """The unit's mono mark is test_ui_desk_adds.py's, not this test's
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
    Once added, the unit's mono mark saying the same is test_ui_desk_adds.py's,
    not this test's (REPLACED-TESTS.md: ported (part), MONOMARK)."""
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


def said(p):
    """Every message the desk has said, newest first, read whole in the
    Messages list (opened from the line): each row's few words."""
    msg(p).click()
    expect(p.locator("#desk-panel")).to_have_attribute("aria-label", "Messages")
    return p.locator("#desk-panel .desk-msg-row strong").all_inner_texts()


def adds(p):
    """The bodies of every POST /live/add the page makes, as it makes them."""
    sent = []
    p.on("request", lambda r: sent.append(r.post_data_json) if r.method == "POST" and r.url.endswith("/live/add") else None)
    return sent


def test_another_device_adding_and_removing_moves_nothing_in_the_open_drawer(browser, lib):
    """The Plugins tab where the drawer was, with no place chosen: the
    chain's end, which follows the chain when its last plugin is taken
    away from elsewhere. A place chosen and taken away is refused
    (PLACEGONE): test_ui_desk_gaps.py's
    test_add_is_refused_where_its_chosen_place_has_gone_and_nothing_in_the_tab_moves."""
    page = library_page(browser, lib)
    p = page.page
    plugins(p)
    expect(place(p)).to_have_value("delay")
    search = p.locator('#desk-panel input[name="desk-library-search"]')
    search.click()
    p.keyboard.type("mda")
    scroller = p.locator("#desk-panel .desk-panel-scroll")
    scroller.evaluate("(e) => { e.scrollTop = 40; }")
    before = {
        "entries": p.evaluate("() => [...document.querySelectorAll('#desk-panel .desk-lib-plugin')].map((e) => { e.__kept = true; return e.dataset.uri; })"),
        "scroll": scroller.evaluate("(e) => e.scrollTop"),
        "box": p.locator("#desk-panel").bounding_box(),
    }
    assert before["scroll"] == 40, before
    handle = search.element_handle()
    # Above the place, and elsewhere on the chain, from another device.
    assert post(lib, "/live/add", {"track": "board", "uri": MDA_DELAY, "name": "slap", "after": "overdrive"})["ok"]
    assert post(lib, "/live/remove", {"processor": "octave"})["ok"]
    expect(shown(p)).to_have_text(["overdrive", "slap", "delay"])
    p.wait_for_timeout(300)  # a poll more, drawn
    assert handle.evaluate("(e) => e.isConnected && document.activeElement === e"), "the search keeps the focus"
    expect(search).to_have_value("mda")
    assert p.evaluate("() => [...document.querySelectorAll('#desk-panel .desk-lib-plugin')].every((e) => e.__kept)"), "no entry was rebuilt"
    assert scroller.evaluate("(e) => e.scrollTop") == before["scroll"]
    assert p.locator("#desk-panel").bounding_box() == before["box"]
    expect(p.locator("#desk-panel .desk-lib-target h3")).to_have_text("Add to board")
    expect(place(p)).to_have_value("delay")
    expect(add(p, MDA_DELAY)).to_have_attribute("title", "Add MDA Delay to board after delay")
    expect(add(p, MDA_DELAY)).not_to_have_attribute("aria-disabled", "true")
    # The place it was opened for, taken away from elsewhere: the end.
    assert post(lib, "/live/remove", {"processor": "delay"})["ok"]
    expect(place(p)).to_have_value("slap")
    expect(add(p, MDA_DELAY)).to_have_attribute("title", "Add MDA Delay to board after slap")
    assert handle.evaluate("(e) => e.isConnected"), "still the same search"
    page.close()


def test_an_add_a_move_and_a_remove_from_the_page_are_saved_with_the_files_comments(browser):
    import yaml

    with Served(save=True, library=fixture_library) as served:
        page = library_page(browser, served)
        p = page.page
        plugins(p)
        place(p).select_option(label="After delay")
        add(p, MDA_DELAY).click()
        until(lambda: served.rig.chains["board"] == ["overdrive", "octave", "delay", "mda_delay", "board_send"])
        close_panel(p)
        move(p, "mda_delay", "up")
        until(lambda: served.rig.chains["board"] == ["overdrive", "octave", "mda_delay", "delay", "board_send"])
        unit(p, "octave").locator(".desk-remove").click()  # one tap since #209: no confirm
        until(lambda: served.rig.chains["board"] == ["overdrive", "mda_delay", "delay", "board_send"])
        expect(shown(p)).to_have_text(["overdrive", "mda_delay", "delay"])
        p.locator(".desk-save").click()
        expect(line(p)).to_have_text("Saved electric_board")
        unsaved_count(p, 0)
        text = (served.save.root / "config" / "rigs" / "electric_board.yaml").read_text()
        chain = yaml.safe_load(text)["channels"][0]["chain"]
        assert [e["name"] for e in chain] == ["overdrive", "mda_delay", "delay"]
        assert chain[1] == {"name": "mda_delay", "uri": MDA_DELAY}, "at its defaults: its name and URI"
        assert "# the drive: a comment the save keeps" in text
        page.close()


def test_the_same_plugin_added_twice_at_once_from_one_page_is_named_twice(browser, lib):
    import threading

    page = library_page(browser, lib)
    p = page.page
    sent = adds(p)
    held = threading.Event()
    real_add = lib.rig.add
    lib.rig.add = lambda connection, addition: (held.wait(10), real_add(connection, addition))[1]
    plugins(p)
    place(p).select_option(label="After overdrive")
    add(p, MDA_DELAY).click()
    place(p).select_option(label="After octave")
    add(p, MDA_DELAY).click()
    expect(add(p, MDA_DELAY)).to_have_attribute("title", re.compile(r"Adding mda_delay_2…$"))
    held.set()
    until(lambda: lib.rig.chains["board"] == ["overdrive", "mda_delay", "octave", "mda_delay_2", "delay", "board_send"])
    assert sent == [{"track": "board", "uri": MDA_DELAY, "after": "overdrive"},
                    {"track": "board", "uri": MDA_DELAY, "name": "mda_delay_2", "after": "octave"}]
    expect(shown(p)).to_have_text(["overdrive", "mda_delay", "octave", "mda_delay_2", "delay"])
    words = said(p)
    assert not any(w.startswith("Not added") for w in words), words
    page.close()


def test_the_same_plugin_added_at_once_from_two_pages_is_named_again_not_refused(browser, lib):
    import threading

    pages = [library_page(browser, lib) for _ in range(2)]
    ps = [page.page for page in pages]
    sent = [adds(p) for p in ps]
    held = threading.Event()
    real_add = lib.rig.add
    lib.rig.add = lambda connection, addition: (held.wait(10), real_add(connection, addition))[1]
    for p in ps:
        plugins(p)
        place(p).select_option(label="After overdrive")
    for p in ps:
        add(p, MDA_DELAY).click()
    pumped(ps[0], lambda: len(sent[0]) + len(sent[1]) >= 2)  # one connection: either page pumps both
    held.set()
    until(lambda: {"mda_delay", "mda_delay_2"} <= set(lib.rig.chains["board"]))
    for p in ps:
        expect(shown(p)).to_have_count(5)
        words = said(p)
        assert not any(w.startswith("Not added") for w in words), words
    # Neither knew of the other: both sent no name, and the one refused
    # chose again from /live read again, once.
    bodies = sent[0] + sent[1]
    assert sorted(b.get("name", "") for b in bodies) == ["", "", "mda_delay_2"], bodies
    for page in pages:
        page.close()


HEALTH = re.compile(r"/health$")


def outage(p):
    """/health refused from here on, as an agent not answering is, until
    the route is taken away with `unroute_all(behavior="wait")` (as
    test_ui_library.py's `outage`); returns once the page has said so."""
    p.route(HEALTH, lambda route: route.fulfill(status=503, content_type="application/json", body="{}"))
    expect(p.locator(".desk-rig-word")).to_have_text("Not answering")


def held_add(served):
    import threading

    held = threading.Event()
    real_add = served.rig.add
    served.rig.add = lambda connection, addition: (held.wait(10), real_add(connection, addition))[1]
    return held


def test_an_add_in_flight_across_a_switch_is_said_as_the_rig_it_was_sent_to(browser, lib):
    """The agent's live switch does not wait for an add Sushi is still
    answering, so the page shows the next rig before the add's answer
    comes. The answer is said as electric_board's, not drawn as an add on
    the rig shown."""
    page = library_page(browser, lib)
    p = page.page
    held = held_add(lib)
    plugins(p)
    place(p).select_option(label="After overdrive")
    add(p, MDA_DELAY).click()
    expect(add(p, MDA_DELAY)).to_have_attribute("title", re.compile(r"Adding mda_delay…$"))
    assert post(lib, "/rig/switch", {"config_name": "accustomed"})["ok"]
    expect(p.locator(".desk-rig-name")).to_have_text("accustomed")
    expect(add(p, MDA_DELAY)).not_to_have_attribute("title", re.compile(r"Adding mda_delay…$"), timeout=6000)
    held.set()
    until(lambda: "mda_delay" in lib.rig.chains["board"])
    # Said in Messages (the line has the switch, newer), as electric_board's.
    expect(p.locator(".desk-msg")).to_have_attribute("title", re.compile("."))
    p.wait_for_timeout(500)
    words = said(p)
    assert any(re.match(r"^Added mda_delay to electric_board", w) for w in words), words
    assert not any(w.startswith("Not added") for w in words), words
    page.close()


def test_an_add_answered_while_health_does_not_answer_ends_on_its_own_rig(browser, lib):
    page = library_page(browser, lib)
    p = page.page
    held = held_add(lib)
    plugins(p)
    place(p).select_option(label="After overdrive")
    add(p, MDA_DELAY).click()
    expect(add(p, MDA_DELAY)).to_have_attribute("title", re.compile(r"Adding mda_delay…$"))
    outage(p)
    held.set()
    until(lambda: "mda_delay" in lib.rig.chains["board"])
    p.wait_for_timeout(500)  # the answer is in, the run still not known
    p.unroute_all(behavior="wait")  # see outage()
    expect(shown(p)).to_have_text(["overdrive", "mda_delay", "octave", "delay"])
    expect(add(p, MDA_DELAY)).to_have_text("Add")
    expect(add(p, MDA_DELAY)).not_to_have_attribute("title", re.compile(r"Adding"))
    expect(add(p, MDA_DELAY)).not_to_have_attribute("aria-disabled", "true")
    # Nothing said of it: it is drawn, on its own rig.
    words = said(p)
    assert not any("mda_delay" in w for w in words), words
    page.close()


def test_an_add_refused_while_health_does_not_answer_says_so_and_frees_its_name(browser, lib):
    page = library_page(browser, lib)
    p = page.page
    sent = adds(p)
    held = held_add(lib)
    lib.rig.refuse["mda_delay"] = "Sushi would not create it (test)"
    plugins(p)
    place(p).select_option(label="After overdrive")
    add(p, MDA_DELAY).click()
    outage(p)
    held.set()
    p.wait_for_timeout(800)
    p.unroute_all(behavior="wait")  # see outage()
    expect(msg(p)).to_have_attribute("title", re.compile(re.escape("Sushi would not create it (test)")))
    expect(line(p)).to_have_text(re.compile(r"^Not added: mda_delay"))
    expect(add(p, MDA_DELAY)).not_to_have_attribute("title", re.compile(r"Adding"))
    # Its name is free again: the next add of it sends none, and is mda_delay.
    del lib.rig.refuse["mda_delay"]
    place(p).select_option(label="After overdrive")
    add(p, MDA_DELAY).click()
    until(lambda: lib.rig.chains["board"][:2] == ["overdrive", "mda_delay"])
    assert sent == [{"track": "board", "uri": MDA_DELAY, "after": "overdrive"}] * 2
    page.close()


def test_a_remove_refused_while_health_does_not_answer_ends_and_can_be_tried_again(browser, lib):
    import threading

    page = library_page(browser, lib)
    p = page.page
    held = threading.Event()
    real_remove = lib.rig.remove
    lib.rig.remove = lambda connection, removal: (held.wait(10), real_remove(connection, removal))[1]
    lib.rig.refuse["delay"] = "Sushi would not delete it (test)"
    remove = unit(p, "delay").locator(".desk-remove")
    remove.click()  # one tap since #209: no confirm
    expect(remove).to_have_attribute("title", "Removing delay…")
    expect(remove).to_have_attribute("aria-disabled", "true")
    outage(p)
    held.set()
    p.wait_for_timeout(800)
    p.unroute_all(behavior="wait")  # see outage()
    expect(line(p)).to_have_text(re.compile(r"^Not removed: delay"))
    expect(msg(p)).to_have_attribute("title", re.compile(re.escape("Sushi would not delete it (test)")))
    expect(remove).not_to_have_attribute("title", "Removing delay…")
    expect(remove).not_to_have_attribute("aria-disabled", "true")
    del lib.rig.refuse["delay"]
    remove.click()
    until(lambda: lib.rig.chains["board"] == ["overdrive", "octave", "board_send"])
    expect(shown(p)).to_have_text(["overdrive", "octave"])
    page.close()


def test_a_drawer_opened_while_health_does_not_answer_says_why_and_takes_the_rig_that_comes_back(browser, lib):
    """The Plugins tab opened while /health does not answer says why it
    adds nothing; the rig that comes back is the one it adds to. The old
    drawer, opened to browse, said after where to add from and still added
    nothing; the desk's tab is always on the open chain, so it adds once
    the agent answers (REPLACED-TESTS.md: ported (part))."""
    page = library_page(browser, lib)
    p = page.page
    outage(p)
    p.locator('[data-opener="rig"]').click()
    tab(p, "plugins").click()
    says = p.locator("#desk-panel .desk-lib-target .desk-lib-says")
    expect(says).to_have_attribute("title", "The agent is not answering, so nothing can be added.")
    expect(p.locator('#desk-panel .desk-lib-key[data-key^="p:add:"]:not([aria-disabled="true"])')).to_have_count(0)
    p.unroute_all(behavior="wait")  # see outage()
    expect(says).not_to_have_attribute("title", "The agent is not answering, so nothing can be added.")
    place(p).select_option(label="At the start")
    add(p, MDA_DELAY).click()
    until(lambda: lib.rig.chains["board"][0] == "mda_delay")
    page.close()


def test_an_add_from_the_drawer_lands_in_its_place_and_no_other_row_is_rebuilt(browser, lib):
    """The review of #318: the add held at the agent until the test lets it
    go. Nothing is drawn before the agent confirms; then the plugin is in
    its place, the unit before it is the element it was, every part kept,
    and the new one is drawn as what it is (its name, its plugin known from
    the add, its three dials), with one unsaved change and Undo naming it.
    What did not come across (REPLACED-TESTS.md): the desk's units are
    places, positions in the chain (`deskUnitSlot`), so the units after the
    new one are drawn again one place down, not kept; and the Add key is
    not marked busy while the agent is asked."""
    page = library_page(browser, lib)
    p = page.page
    asked, held = threading.Event(), threading.Event()
    real_add = lib.rig.add

    def slow_add(connection, addition):
        asked.set()
        held.wait(10)
        return real_add(connection, addition)

    lib.rig.add = slow_add
    expect(shown(p)).to_have_text(["overdrive", "octave", "delay"])
    p.evaluate("""() => document.querySelectorAll('.desk-rack .desk-unit[data-unit]').forEach((e) => {
      e.__was = e.dataset.unit; for (const c of e.querySelectorAll('*')) c.__was = e.dataset.unit; })""")
    plugins(p)
    place(p).select_option(label="After overdrive")
    add(p, MDA_DELAY).click()
    until(asked.is_set)
    p.wait_for_timeout(200)
    expect(shown(p)).to_have_text(["overdrive", "octave", "delay"]), "nothing is drawn before the agent confirms"
    held.set()
    expect(shown(p)).to_have_text(["overdrive", "mda_delay", "octave", "delay"])
    assert lib.rig.chains["board"] == ["overdrive", "mda_delay", "octave", "delay", "board_send"]
    # The unit before it: the same place, every part of it the part it was.
    before = p.evaluate("""() => { const e = document.querySelector('.desk-rack .desk-unit[data-unit="overdrive"]');
      return [e.__was, [...e.querySelectorAll('*')].every((c) => c.__was === 'overdrive')]; }""")
    assert before == ["overdrive", True], before
    new = unit(p, "mda_delay")
    expect(new.locator(".desk-unit-name")).to_have_text("mda_delay")
    # Its plugin, before the mono mark (MONOMARK, test_ui_desk_adds.py).
    expect(new.locator(".desk-unit-sub")).to_have_text(re.compile(r"^MDA Delay"))
    expect(new.locator(".desk-dial")).to_have_count(3)
    expect(new.locator(".desk-dial").first).to_have_attribute("aria-label", re.compile(r"^mda_delay "))
    unsaved_count(p, 1)
    expect(p.locator(".desk-undo")).to_have_attribute("title", "Undo add mda_delay")
    page.close()
