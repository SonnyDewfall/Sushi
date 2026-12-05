"""The Library drawer (#130): adding a plugin to a chain, taking one out and
moving one, from the rack, through the agent's live routes.

Two layers, as test_ui.py has them: rig.js's decisions imported into a bare
page, then the rack driven in Chromium against a real agent over the fake rig
of `ui_fake.py` (which says what in it is observed and what invented), with
the library the agent builds from the repository's manifest and port table
over the captured bundles in `fixtures/lv2` (`ui_fake.fixture_library`).

What stands in for what. "Another device" is a request made from outside any
page (`post`), which is all a page can see of one. An add "in flight" is the
fake's add held on an event until the test lets it go. Nothing here is a real
Sushi, a phone or a touch screen: a tap is a click, and "a phone" is a
viewport 390 px wide.
"""

from __future__ import annotations

import copy
import re
import threading

import pytest

pytest.importorskip("aiohttp")

from test_ui import Page, blank, browser, expect, post, rigjs, served, slider, unsaved_count, until  # noqa: E402,F401
from test_ui_tabs import settled, shown, tab, unit  # noqa: E402
from ui_fake import GXTS9, MDA_DELAY, Served, UiRig, fixture_library  # noqa: E402

from sushi_rig.paths import checkout_root  # noqa: E402
from sushi_rig.plugins import read_manifest  # noqa: E402

# Every URI in the manifest, which the fake's library lists.
LISTED = len(read_manifest((checkout_root() / "plugin-manifest.txt").read_text()))

MVERB = "http://distrho.sf.net/plugins/MVerb"
DARC_MONO = "http://gareus.org/oss/lv2/darc#mono"
CHORUS = "http://guitarix.sourceforge.net/plugins/gx_chorus_stereo#_chorus_stereo"
NAM = "http://github.com/mikeoliphant/neural-amp-modeler-lv2"


def library_page(browser, served, width=1280, height=900):
    page = Page(browser, served.url + "/#rack", width=width, height=height)
    page.page.wait_for_selector(".unit")
    settled(page.page)
    return page


def unlock(p):
    lock = p.locator("button.lock")
    lock.click()
    lock.click()
    expect(lock).to_have_text("Lock off · editing")


def slot(p, label):
    return p.get_by_role("button", name=label, exact=True)


def drawer(p):
    return p.locator(".drawer-sheet")


def entry(p, uri):
    return p.locator(f'.lib-entry[data-uri="{uri}"]')


def adds(p):
    """The bodies of every POST /live/add the page makes, as it makes them."""
    sent = []
    p.on("request", lambda r: sent.append(r.post_data_json) if r.method == "POST" and r.url.endswith("/live/add") else None)
    return sent


def mark_rows(p):
    """Mark every row now on the page: a row rebuilt or put back loses it."""
    p.evaluate("() => document.querySelectorAll('.unit').forEach((e) => { e.dataset.seen = e.dataset.unit; e.__kept = true; })")


def rows_kept(p):
    return p.evaluate("() => [...document.querySelectorAll('.unit')].filter((e) => e.__kept).map((e) => e.dataset.unit)")


# --------------------------------------------------------------------------- #
# The decisions, pure (rig.js)
# --------------------------------------------------------------------------- #

LIBRARY = """
  const L = {kinds: [{id: 'drive', label: 'Drive'}, {id: 'mod', label: 'Mod'}, {id: 'delay', label: 'Delay'},
                     {id: 'reverb', label: 'Reverb'}, {id: 'dynamics', label: 'Dynamics'}, {id: 'eq', label: 'EQ'}],
    plugins: [
      {uri: 'u:ts', name: 'GxTubeScreamer', bundle: 'gxts9.lv2', kind: 'drive', audio: {in: 1, out: 1}, addable: true},
      {uri: 'u:dly', name: 'MDA Delay', bundle: 'mda.lv2', kind: 'delay', audio: {in: 2, out: 2}, addable: true},
      {uri: 'u:dub', name: 'MDA DubDelay', bundle: 'mda.lv2', kind: 'delay', audio: {in: 2, out: 2}, addable: true},
      {uri: 'u:oct', name: 'Rubber Band Mono Pitch Shifter', bundle: 'rubberband.lv2', kind: null, audio: {in: 1, out: 1}, addable: true},
      {uri: 'u:amp', name: 'neural-amp-modeler-lv2', bundle: null, kind: null, audio: null, addable: false, why_not: 'the amp runs in Carla'},
      {uri: 'u:odd', name: 'Odd', bundle: 'odd.lv2', kind: 'not-a-kind', audio: {in: 2, out: 2}, addable: true},
      {uri: 'u:comp', name: 'a compressor', bundle: 'darc.lv2', kind: 'dynamics', audio: {in: 2, out: 2}, addable: true},
    ]};
"""

MODEL = """
  const model = (tracks, plugins = null) => R.rackModel({tracks, processors: {}, parameter_info: {}}, plugins, null);
  const P = (uri, width) => ({uri, uid: null, type: 'lv2', role: null, width});
"""


def test_the_drawer_groups_by_the_plugins_own_kind_in_its_order_then_other(blank):
    out = rigjs(blank, LIBRARY + """
      return R.libraryGroups(L).map((g) => [g.label, g.entries.map((e) => e.name)]);""")
    assert out == [
        ["Drive", ["GxTubeScreamer"]],
        ["Delay", ["MDA Delay", "MDA DubDelay"]],
        ["Dynamics", ["a compressor"]],
        ["Other", ["neural-amp-modeler-lv2", "Odd", "Rubber Band Mono Pitch Shifter"]],
    ], "the library's order of kinds, empty ones left out, by name within each; no kind or one not known is Other"


def test_the_search_wants_every_word_in_the_name_the_bundle_or_the_kind(blank):
    out = rigjs(blank, LIBRARY + """
      const groups = R.libraryGroups(L);
      const find = (q) => groups.flatMap((g) => g.entries.filter((e) => R.libraryMatch(e, g.label, q)).map((e) => e.name));
      return [find(''), find('delay'), find('DUB'), find('mda delay'), find('dynamics'), find('darc'), find('other pitch'),
              find('delay  reverb'), find('  ')];""")
    everything = ["GxTubeScreamer", "MDA Delay", "MDA DubDelay", "a compressor", "neural-amp-modeler-lv2", "Odd",
                  "Rubber Band Mono Pitch Shifter"]
    assert out == [everything, ["MDA Delay", "MDA DubDelay"], ["MDA DubDelay"], ["MDA Delay", "MDA DubDelay"],
                   ["a compressor"], ["a compressor"], ["Rubber Band Mono Pitch Shifter"], [], everything]


def test_an_entry_shows_its_bundle_its_mono_badge_and_why_it_cannot_be_added(blank):
    out = rigjs(blank, LIBRARY + "return [L.plugins[0], L.plugins[1], L.plugins[4]].map(R.libraryEntry);")
    assert [(e["name"], e["bundle"], e["mono"], e["width"], e["addable"], e["why"]) for e in out] == [
        ("GxTubeScreamer", "gxts9.lv2", True, "mono", True, None),
        ("MDA Delay", "mda.lv2", False, "stereo", True, None),
        ("neural-amp-modeler-lv2", "not in plugins/", False, None, False, "the amp runs in Carla"),
    ]
    assert rigjs(blank, "return R.MONO_TITLE;") == "mono: processes the left side and its output is copied to both"


def test_each_place_sends_after_the_unit_above_it_and_the_start_sends_first(blank):
    out = rigjs(blank, MODEL + LIBRARY + """
      const m = model({board: ['od', 'od_to_stereo', 'dly', 'board_send'], master: ['master_return', 'lim']});
      const [board, master] = m.tracks;
      const calls = (t) => R.addSlots(t).map((s) => [s.label, s.index, R.addCall(t.name, s, L.plugins[1], null).json]);
      return {board: calls(board), master: calls(master), empty: R.addSlots(model({aux: ['aux_send']}).tracks[0]).map((s) => s.label),
              named: R.addCall('board', R.addSlots(board)[1], L.plugins[1], 'mda_delay_2').json, none: R.addSlots(null)};""")
    assert out["board"] == [
        ["Add at the start…", 0, {"track": "board", "uri": "u:dly", "first": True}],
        ["Add after od…", 1, {"track": "board", "uri": "u:dly", "after": "od"}],
        ["Add after dly…", 2, {"track": "board", "uri": "u:dly", "after": "dly"}],
    ], "after the plugin shown, never its copy or the send"
    assert out["master"] == [
        ["Add at the start…", 0, {"track": "master", "uri": "u:dly", "first": True}],
        ["Add after lim…", 1, {"track": "master", "uri": "u:dly", "after": "lim"}],
    ], "the return is not a place to add after: the agent keeps it first"
    assert out["empty"] == ["Add at the start…"]
    assert out["named"] == {"track": "board", "uri": "u:dly", "name": "mda_delay_2", "after": "od"}
    assert out["none"] == []


def test_a_name_is_the_agents_own_when_free_and_numbered_when_not(blank):
    out = rigjs(blank, LIBRARY + """
      const live = (tracks) => ({tracks});
      const [ts, dly] = [L.plugins[0], L.plugins[1]];
      return [
        R.addName(dly, live({board: ['od', 'board_send']})),
        R.addName(dly, live({board: ['mda_delay', 'board_send'], vocal: ['mda_delay_2', 'vocal_send']})),
        R.addName(ts, live({board: ['gxtubescreamer_to_stereo', 'board_send']})),
        R.addName({...dly, name: 'board'}, live({board: ['board_send']})),
        R.addName({...dly, name: '!!!'}, live({board: ['board_send']})),
        R.addName({...dly, name: 'x'.repeat(80)}, live({board: ['x'.repeat(64), 'board_send']})),
        R.addName({...dly, name: 'Fold to stereo'}, live({})),
        R.deriveName('L/C/R Delay'), R.deriveName('  --Ünïcode--  '), R.deriveName('a'.repeat(63) + ' b'),
      ];""")
    assert out[0] == {"name": None, "shown": "mda_delay"}, "free: the agent names it, as it would"
    assert out[1] == {"name": "mda_delay_3", "shown": "mda_delay_3"}, "free across the whole rig, not the track alone"
    assert out[2] == {"name": "gxtubescreamer_2", "shown": "gxtubescreamer_2"}, "a mono plugin's copy needs its name free too"
    assert out[3] == {"name": "board_2", "shown": "board_2"}, "a track's name is taken"
    assert out[4] == {"name": "plugin", "shown": "plugin"}, "nothing to derive: a name the agent will take"
    assert out[5] == {"name": "x" * 62 + "_2", "shown": "x" * 62 + "_2"}, "never past 64 characters"
    assert out[6] == {"name": "fold", "shown": "fold"}, "the compiler's suffix is not the player's to use: sent, since the agent would refuse it"
    # agent.derive_name's own cases (test_agent_edits.py), the same here.
    assert out[7:] == ["l_c_r_delay", "n_code", "a" * 63]


def test_the_name_rule_never_gives_a_name_the_agent_refuses(blank):
    out = rigjs(blank, LIBRARY + """
      const re = new RegExp(R.NAME_PATTERN);
      const live = {tracks: {board: ['to_stereo', 'board_send']}};
      return ['To Stereo', 'x_to_stereo', '', '_', '9 Lives', 'a'.repeat(70)].map((n) => R.addName({...L.plugins[0], name: n}, live))
        .map((a) => [a.shown, re.test(a.shown) && !a.shown.endsWith('_to_stereo')]);""")
    assert all(ok for _, ok in out), out


def test_the_collapse_is_said_before_a_mono_plugin_goes_after_a_stereo_one(blank):
    out = rigjs(blank, MODEL + LIBRARY + """
      const plugins = {verb: P('u:v', 'stereo'), od: P('u:o', 'mono'), od_to_stereo: {role: 'stereo'}, eq: P('u:e', 'stereo')};
      const t = model({board: ['verb', 'od', 'od_to_stereo', 'eq', 'board_send']}, plugins).tracks[0];
      const [start, afterVerb, afterOd, afterEq] = R.addSlots(t);
      const [ts, dly] = [L.plugins[0], L.plugins[1]];
      const w = (slot, e, track = t) => R.addWarning(track, slot, e, 'new');
      const lone = model({board: ['od', 'od_to_stereo', 'eq', 'board_send']}, plugins).tracks[0];
      return [w(afterVerb, ts), w(afterEq, ts), w(afterOd, ts), w(start, ts), w(afterVerb, dly),
              w(R.addSlots(lone)[0], dly, lone), w(afterOd, dly), w(afterVerb, L.plugins[4]), w(start, dly)];""")
    assert out[0] == {"warn": True, "text": "after verb: this collapses its stereo width"}, "the rack's own words"
    assert out[1] == {"warn": True, "text": "after eq: this collapses its stereo width"}
    assert out[2] is None, "after a mono plugin, nothing stereo is left to collapse"
    assert out[3] is None, "first, nothing comes before it"
    assert out[4] is None, "a stereo plugin after a stereo one"
    assert out[5] == {"warn": True, "text": "od comes after it and collapses its stereo width"}, \
        "a stereo plugin put in front of a mono one has its width collapsed there"
    assert out[6] is None, "the od already follows verb's width: nothing new is collapsed"
    assert out[7] is None, "width not known (not in the ports table): not guessed"
    assert out[8] is None, "in front of verb, which the od already follows: nothing new collapsed"


def test_adding_is_off_with_the_reason_and_browsing_never_is(blank):
    out = rigjs(blank, MODEL + """
      const up = {ok: true, body: {rig: {running: true}, agent: {}}};
      const t = model({board: ['od', 'board_send']}).tracks[0];
      const [start, afterOd] = R.addSlots(t);
      const gone = {...afterOd, after: 'dly'};
      return [
        R.addBlocked({health: up, track: t, slot: afterOd, locked: false}),
        R.addBlocked({health: up, track: t, slot: start, locked: true}),
        R.addBlocked({health: {ok: true, body: {rig: {running: false}, agent: {}}}, track: null, slot: null, locked: false}),
        R.addBlocked({health: {ok: true, body: {rig: {running: true}, agent: {busy: 'switch'}}}, track: t, slot: start, locked: false}),
        R.addBlocked({health: {ok: false}, track: t, slot: start, locked: false}),
        R.addBlocked({health: up, track: null, slot: start, locked: false}),
        R.addBlocked({health: up, track: t, slot: gone, locked: false}),
      ];""")
    assert out[0] is None
    assert out[1].startswith("Locked: adding a plugin changes the rig's structure")
    assert out[2] == "No rig is running, so nothing can be added: start one under RIGS."
    assert out[3] == "switch is running: adding waits until it is done."
    assert "not answering" in out[4]
    assert "not on the rig now" in out[5]
    assert out[6] == "dly is no longer on board: close this and choose another place."


def test_only_a_players_plugin_is_offered_a_remove(blank):
    out = rigjs(blank, MODEL + """
      const m = model({board: ['od', 'od_to_stereo', 'board_send'], master: ['master_return', 'lim']});
      const all = m.tracks.flatMap((t) => [...t.units, t.send, t.ret].filter(Boolean));
      return [all.map((u) => [u.name, R.removable(u)]), R.removeCall('od')];""")
    assert out[0] == [["od", True], ["board_send", False], ["lim", True], ["master_return", False]]
    assert out[1] == {"path": "/live/remove", "json": {"processor": "od"}}


# --------------------------------------------------------------------------- #
# The drawer, in the browser
# --------------------------------------------------------------------------- #

@pytest.fixture
def lib():
    with Served(library=fixture_library) as served:
        yield served


def test_the_open_drawer_turns_its_adds_off_while_the_rig_restarts_and_stays_off_for_the_new_run(browser, lib):
    """While a command runs the agent's routes are busy: the drawer, open
    already, says so and lists everything, off. The rig that comes back is
    another run, and the drawer was opened for the one before: it says so,
    and adds nothing until it is opened again (review of #130). The entry
    that had the focus when it was turned off gave it to the search, and
    Escape still closes the drawer."""
    page = library_page(browser, lib)
    p = page.page
    unlock(p)
    slot(p, "Add after overdrive…").click()
    entry(p, MDA_DELAY).focus()
    lib.lifecycle.delay = 2.0
    restart = threading.Thread(target=post, args=(lib, "/rig/restart", {}))
    restart.start()
    try:
        expect(drawer(p).locator(".drawer-why")).to_have_attribute("title", "restart is running: adding waits until it is done.")
        expect(p.locator(".lib-entry:enabled")).to_have_count(0)
        expect(p.get_by_role("searchbox", name="Search the library")).to_be_focused()
    finally:
        restart.join(10)
    expect(drawer(p).locator(".drawer-why")).to_have_attribute(
        "title",
        "The rig changed since the library was opened (it is now electric_board): close this, and open it again from the chain.",
        timeout=8000)
    expect(p.locator(".lib-entry:enabled")).to_have_count(0)
    p.keyboard.press("Escape")
    expect(drawer(p)).to_be_hidden()
    expect(slot(p, "Add after overdrive…")).to_be_focused()
    slot(p, "Add after overdrive…").click()
    expect(entry(p, MDA_DELAY)).to_be_enabled()
    expect(drawer(p).locator(".drawer-why")).to_be_hidden()
    page.close()


def test_another_device_adding_and_removing_moves_nothing_in_the_open_drawer(browser, lib):
    page = library_page(browser, lib)
    p = page.page
    unlock(p)
    slot(p, "Add after delay…").click()
    search = p.get_by_role("searchbox", name="Search the library")
    p.keyboard.type("mda")
    list_el = p.locator(".drawer-list")
    list_el.evaluate("(e) => { e.scrollTop = 40; }")
    before = {
        "entries": p.evaluate("() => [...document.querySelectorAll('.lib-entry')].map((e) => { e.__kept = true; return e.dataset.uri; })"),
        "scroll": list_el.evaluate("(e) => e.scrollTop"),
        "box": drawer(p).bounding_box(),
    }
    handle = search.element_handle()
    # Above the place, and elsewhere on the chain, from another device.
    assert post(lib, "/live/add", {"track": "board", "uri": MDA_DELAY, "name": "slap", "after": "overdrive"})["ok"]
    assert post(lib, "/live/remove", {"processor": "octave"})["ok"]
    until(lambda: p.evaluate("() => [...document.querySelectorAll('.unit button.name')].map((e) => e.textContent).join(',')")
          == "overdrive,slap,delay")
    p.wait_for_timeout(300)  # a poll more, drawn
    assert handle.evaluate("(e) => e.isConnected && document.activeElement === e"), "the search keeps the focus"
    expect(search).to_have_value("mda")
    assert p.evaluate("() => [...document.querySelectorAll('.lib-entry')].every((e) => e.__kept)"), "no entry was rebuilt"
    assert list_el.evaluate("(e) => e.scrollTop") == before["scroll"]
    assert drawer(p).bounding_box() == before["box"]
    expect(drawer(p).locator(".drawer-where")).to_have_text("Add after delay on board")
    expect(entry(p, MDA_DELAY)).to_be_enabled()
    # The place it was opened for, taken away from elsewhere: said, and nothing can be added there.
    assert post(lib, "/live/remove", {"processor": "delay"})["ok"]
    expect(drawer(p).locator(".drawer-why")).to_have_attribute("title", "delay is no longer on board: close this and choose another place.")
    expect(p.locator(".lib-entry:enabled")).to_have_count(0)
    assert handle.evaluate("(e) => e.isConnected"), "still the same search"
    page.close()


def test_another_devices_add_and_remove_keep_a_drag_under_way_and_rebuild_no_row(browser, lib):
    page = library_page(browser, lib)
    p = page.page
    mark_rows(p)
    dial = slider(p, "delay Feedback")
    box = dial.locator("svg").bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    p.mouse.move(x, y)
    p.mouse.down()
    p.mouse.move(x, y - 32, steps=4)
    handle = dial.element_handle()
    assert post(lib, "/live/add", {"track": "board", "uri": GXTS9, "name": "grit", "first": True})["ok"]
    expect(shown(p)).to_have_text(["grit", "overdrive", "octave", "delay"])
    assert post(lib, "/live/remove", {"processor": "octave"})["ok"]
    expect(shown(p)).to_have_text(["grit", "overdrive", "delay"])
    assert handle.evaluate("(e) => e.isConnected && document.activeElement === e"), "the same dial, still held"
    p.mouse.move(x, y - 64, steps=4)
    p.mouse.up()
    expect(slider(p, "delay Feedback")).to_have_attribute("aria-valuetext", "0.55")
    until(lambda: abs(lib.rig.info["delay"]["Feedback"]["value"] - 0.55) < 1e-6)
    assert rows_kept(p) == ["overdrive", "delay"]
    page.close()


def test_an_add_a_move_and_a_remove_from_the_page_are_saved_with_the_files_comments(browser):
    with Served(save=True, library=fixture_library) as served:
        page = library_page(browser, served)
        p = page.page
        unlock(p)
        slot(p, "Add after delay…").click()
        entry(p, MDA_DELAY).click()
        until(lambda: served.rig.chains["board"] == ["overdrive", "octave", "delay", "mda_delay", "board_send"])
        p.get_by_role("button", name="Move mda_delay up", exact=True).click()
        until(lambda: served.rig.chains["board"] == ["overdrive", "octave", "mda_delay", "delay", "board_send"])
        unit(p, "octave").get_by_role("button", name="octave", exact=True).click()
        unit(p, "octave").get_by_role("button", name="Remove octave", exact=True).click()  # one tap since #209: no confirm
        until(lambda: served.rig.chains["board"] == ["overdrive", "mda_delay", "delay", "board_send"])
        expect(shown(p)).to_have_text(["overdrive", "mda_delay", "delay"])
        p.get_by_role("button", name="Save to electric_board").click()
        expect(p.locator(".activity .save-result.ok")).to_contain_text("Saved electric_board")
        unsaved_count(p, 0)
        import yaml

        text = (served.save.root / "config" / "rigs" / "electric_board.yaml").read_text()
        chain = yaml.safe_load(text)["channels"][0]["chain"]
        assert [e["name"] for e in chain] == ["overdrive", "mda_delay", "delay"]
        assert chain[1] == {"name": "mda_delay", "uri": MDA_DELAY}, "at its defaults: its name and URI"
        assert "# the drive: a comment the save keeps" in text
        page.close()


# --------------------------------------------------------------------------- #
# Found by review (PR #149)
# --------------------------------------------------------------------------- #

def test_a_name_counts_what_is_in_flight_and_a_clash_says_what_the_player_can_do(blank):
    out = rigjs(blank, LIBRARY + """
      const dly = L.plugins[1];
      const live = {tracks: {board: ['od', 'board_send']}};
      return [R.addName(dly, live, ['mda_delay']), R.addName(dly, live, ['mda_delay', 'mda_delay_2']),
              R.addOutcome('mda_delay_2', {ok: false, code: 'name_taken', reason: "'mda_delay_2' is already on the rig: give another name"}),
              R.addOutcome('x', {ok: false, code: null, reason: 'MVerb is not in plugin-ports.txt'})];""")
    assert out[0] == {"name": "mda_delay_2", "shown": "mda_delay_2"}
    assert out[1] == {"name": "mda_delay_3", "shown": "mda_delay_3"}
    assert "give" not in out[2]["reason"] and "Try again" in out[2]["reason"], "nothing the page cannot act on"
    assert out[3]["reason"] == "Not added: MVerb is not in plugin-ports.txt"


def test_the_same_plugin_added_twice_at_once_from_one_page_is_named_twice(browser, lib):
    page = library_page(browser, lib)
    p = page.page
    unlock(p)
    sent = adds(p)
    held = threading.Event()
    real_add = lib.rig.add
    lib.rig.add = lambda connection, addition: (held.wait(10), real_add(connection, addition))[1]
    slot(p, "Add after overdrive…").click()
    entry(p, MDA_DELAY).click()
    slot(p, "Add after octave…").click()
    entry(p, MDA_DELAY).click()
    expect(slot(p, "Adding mda_delay_2…")).to_be_visible()
    held.set()
    until(lambda: lib.rig.chains["board"] == ["overdrive", "mda_delay", "octave", "mda_delay_2", "delay", "board_send"])
    assert sent == [{"track": "board", "uri": MDA_DELAY, "after": "overdrive"},
                    {"track": "board", "uri": MDA_DELAY, "name": "mda_delay_2", "after": "octave"}]
    expect(shown(p)).to_have_text(["overdrive", "mda_delay", "octave", "mda_delay_2", "delay"])
    expect(p.locator(".activity .add-said:visible")).to_have_count(0)
    page.close()


def test_the_same_plugin_added_at_once_from_two_pages_is_named_again_not_refused(browser, lib):
    pages = [library_page(browser, lib) for _ in range(2)]
    ps = [page.page for page in pages]
    sent = [adds(p) for p in ps]
    held = threading.Event()
    real_add = lib.rig.add
    lib.rig.add = lambda connection, addition: (held.wait(10), real_add(connection, addition))[1]
    for p in ps:
        unlock(p)
        slot(p, "Add after overdrive…").click()
    for p in ps:
        entry(p, MDA_DELAY).click()
    until(lambda: len(sent[0]) + len(sent[1]) >= 2)
    held.set()
    until(lambda: {"mda_delay", "mda_delay_2"} <= set(lib.rig.chains["board"]))
    for p in ps:
        expect(p.locator("#t-board .unit button.name")).to_have_count(5)
        expect(p.locator(".activity .add-said:visible")).to_have_count(0)
    # Neither knew of the other: both sent no name, and the one refused
    # chose again from /live read again, once.
    bodies = sent[0] + sent[1]
    assert sorted(b.get("name", "") for b in bodies) == ["", "", "mda_delay_2"], bodies
    for page in pages:
        page.close()


def test_a_drawer_open_across_a_switch_adds_nothing_to_the_rig_switched_to(browser, lib):
    page = library_page(browser, lib)
    p = page.page
    unlock(p)
    slot(p, "Add after overdrive…").click()
    expect(entry(p, MDA_DELAY)).to_be_enabled()
    assert post(lib, "/rig/switch", {"config_name": "accustomed"})["ok"]
    expect(drawer(p).locator(".drawer-why")).to_have_attribute(
        "title", "The rig changed since the library was opened (it is now accustomed): close this, and open it again from the chain.")
    expect(p.locator(".lib-entry:enabled")).to_have_count(0)
    assert lib.rig.writes() == []
    p.get_by_role("button", name="Close the library").click()
    slot(p, "Add after overdrive…").click()
    expect(entry(p, MDA_DELAY)).to_be_enabled()
    page.close()


def test_an_add_in_flight_across_a_switch_is_said_as_the_rig_it_was_sent_to(browser, lib):
    """The agent's live switch does not wait for an add Sushi is still
    answering (seen here: the fake's switch is done while the add is held),
    so the page shows the next rig before the add's answer comes. The answer
    is said as electric_board's, not drawn as an add on the rig shown."""
    page = library_page(browser, lib)
    p = page.page
    unlock(p)
    held = threading.Event()
    real_add = lib.rig.add
    lib.rig.add = lambda connection, addition: (held.wait(10), real_add(connection, addition))[1]
    slot(p, "Add after overdrive…").click()
    entry(p, MDA_DELAY).click()
    expect(slot(p, "Adding mda_delay…")).to_be_visible()
    assert post(lib, "/rig/switch", {"config_name": "accustomed"})["ok"]
    expect(p.locator(".rig-name")).to_have_text("accustomed")
    expect(slot(p, "Add after overdrive…")).to_have_attribute("aria-busy", "false", timeout=6000)
    held.set()
    expect(p.locator(".activity .notice strong")).to_have_text(re.compile(r"^Added mda_delay to electric_board"))
    expect(p.locator(".activity .add-said:visible")).to_have_count(0)
    page.close()


def test_the_fakes_ids_only_ever_go_up_as_sushis_do():
    rig = UiRig()
    first = rig._ids()
    with rig.lock:
        rig.chains["board"].remove("delay")
        rig._id_of.pop("delay")
    rig.chains["board"].insert(0, "delay")
    again = rig._ids()
    assert again["delay"] > max(first.values()), "a processor added again gets an id never given before"
    assert {k: v for k, v in again.items() if k != "delay"} == {k: v for k, v in first.items() if k != "delay"}


# --------------------------------------------------------------------------- #
# Found by re-review (PR #149): no answer is not another rig
# --------------------------------------------------------------------------- #

HEALTH = re.compile(r"/health$")


def outage(p):
    """/health refused from here on, as an agent not answering is, until
    the route is taken away; returns once the page has said so. It is the
    page's only route, and it is taken away with `unroute_all(behavior="wait")`:
    a plain unroute while a poll is inside the handler hands that request on,
    and the handler's fulfil then fails with "Route is already handled!"."""
    p.route(HEALTH, lambda route: route.fulfill(status=503, content_type="application/json", body="{}"))
    expect(p.locator(".rig-name")).to_have_text("Agent not answering")


def held_add(served):
    held = threading.Event()
    real_add = served.rig.add
    served.rig.add = lambda connection, addition: (held.wait(10), real_add(connection, addition))[1]
    return held


def test_an_add_answered_while_health_does_not_answer_ends_on_its_own_rig(browser, lib):
    page = library_page(browser, lib)
    p = page.page
    unlock(p)
    held = held_add(lib)
    slot(p, "Add after overdrive…").click()
    entry(p, MDA_DELAY).click()
    expect(slot(p, "Adding mda_delay…")).to_be_visible()
    outage(p)
    held.set()
    until(lambda: "mda_delay" in lib.rig.chains["board"])
    p.wait_for_timeout(500)  # the answer is in, the run still not known
    p.unroute_all(behavior="wait")  # see outage()
    expect(shown(p)).to_have_text(["overdrive", "mda_delay", "octave", "delay"])
    expect(slot(p, "Add after overdrive…")).to_have_attribute("aria-busy", "false")
    expect(slot(p, "Add after overdrive…")).to_have_attribute("aria-disabled", "false")
    expect(p.locator(".activity .notice")).to_have_count(0)
    expect(p.locator(".activity .problem.refused")).to_have_count(0)
    page.close()


def test_an_add_refused_while_health_does_not_answer_says_so_and_frees_its_name(browser, lib):
    page = library_page(browser, lib)
    p = page.page
    unlock(p)
    sent = adds(p)
    held = held_add(lib)
    lib.rig.refuse["mda_delay"] = "Sushi would not create it (test)"
    slot(p, "Add after overdrive…").click()
    entry(p, MDA_DELAY).click()
    outage(p)
    held.set()
    p.wait_for_timeout(800)
    p.unroute_all(behavior="wait")  # see outage()
    # Its place was not on the page when the answer was placed (the chain is
    # not drawn while /health does not answer): said in the activity zone.
    refused = p.locator(".activity .problem.refused")
    expect(refused).to_contain_text("Not added: mda_delay")
    expect(refused).to_have_attribute("title", re.compile(re.escape("Sushi would not create it (test)")))
    expect(slot(p, "Add after overdrive…")).to_have_attribute("aria-busy", "false")
    expect(p.locator(".activity .notice")).to_have_count(0)
    # Its name is free again: the next add of it sends none, and is mda_delay.
    del lib.rig.refuse["mda_delay"]
    slot(p, "Add after overdrive…").click()
    entry(p, MDA_DELAY).click()
    until(lambda: lib.rig.chains["board"][:2] == ["overdrive", "mda_delay"])
    assert sent == [{"track": "board", "uri": MDA_DELAY, "after": "overdrive"}] * 2
    page.close()


def test_a_remove_refused_while_health_does_not_answer_ends_and_can_be_tried_again(browser, lib):
    page = library_page(browser, lib)
    p = page.page
    unlock(p)
    held = threading.Event()
    real_remove = lib.rig.remove
    lib.rig.remove = lambda connection, removal: (held.wait(10), real_remove(connection, removal))[1]
    lib.rig.refuse["delay"] = "Sushi would not delete it (test)"
    unit(p, "delay").get_by_role("button", name="delay", exact=True).click()
    unit(p, "delay").get_by_role("button", name="Remove delay", exact=True).click()  # one tap since #209: no confirm
    expect(unit(p, "delay").get_by_role("button", name="Remove delay", exact=True)).to_have_text("Removing…")
    outage(p)
    held.set()
    p.wait_for_timeout(800)
    p.unroute_all(behavior="wait")  # see outage()
    # Its row was not on the page when the answer was placed (the chain is
    # not drawn while /health does not answer): said in the activity zone.
    expect(p.locator(".activity .problem.refused")).to_contain_text("Not removed: delay")
    expect(p.locator(".activity .problem.refused")).to_have_attribute("title", re.compile(re.escape("Sushi would not delete it (test)")))
    expect(p.locator(".activity .notice")).to_have_count(0)
    ask = unit(p, "delay").get_by_role("button", name="Remove delay", exact=True)
    expect(ask).to_have_attribute("aria-disabled", "false")
    del lib.rig.refuse["delay"]
    ask.click()
    until(lambda: lib.rig.chains["board"] == ["overdrive", "octave", "board_send"])
    expect(shown(p)).to_have_text(["overdrive", "octave"])
    page.close()


def test_a_drawer_opened_while_health_does_not_answer_says_why_and_takes_the_rig_that_comes_back(browser, lib):
    """The only drawer that can be opened then is "Browse the library…" (the
    chain, and its places, are not drawn while /health does not answer): it
    adds nothing, saying why, before and after, and the rig that comes back is
    the one it is for."""
    page = library_page(browser, lib)
    p = page.page
    unlock(p)
    outage(p)
    p.get_by_role("button", name="Browse the library…").click()
    expect(drawer(p).locator(".drawer-why")).to_have_attribute("title", "The agent is not answering, so nothing can be added.")
    expect(p.locator(".lib-entry:enabled")).to_have_count(0)
    p.unroute_all(behavior="wait")  # see outage()
    expect(drawer(p).locator(".drawer-why")).to_have_attribute("title", "To add a plugin, use an “Add after…” in a chain.")
    expect(p.locator(".lib-entry:enabled")).to_have_count(0)
    p.keyboard.press("Escape")
    expect(slot(p, "Add at the start…")).to_be_focused()
    slot(p, "Add at the start…").click()
    entry(p, MDA_DELAY).click()
    until(lambda: lib.rig.chains["board"][0] == "mda_delay")
    page.close()
