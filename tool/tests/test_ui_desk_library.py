"""The desk's library (`#desk`): Rigs, Setlists and Plugins, three tabs of
the panel over the rack (the UI plan of 2 Dec 2026, its pull request 10;
the review's observations 14, 38 to 42, 43 and 45).

Three parts, as the other desk tests are laid out. First rig.js's decisions
(`R.deskOpener`, `R.deskRigRows`, `R.deskRigFile`, `R.deskRevertKey`,
`R.deskSongKeys`, `R.deskGoCall`, `R.deskSetlistKeys`, `R.deskSetlistChoices`,
`R.deskSongChoices`, `R.deskAddPlaces`, `R.deskPluginKey`, `R.deskPluginsRun`), imported into a
bare page and called. Then the screen in Chromium at 1280x800 against a
real agent over the stand-in rig (`ui_fake`), on a fresh stand-in each:
what opens each tab, where the focus goes and the keyboard's order; what
Play holds, each held press refused and nothing sent; a song going at
its first press, on the rig up or another, and switching rig (Go never
asks: the owner, 3 Dec 2026); and the same
calls the old page's rig column, setlist side and Library make, Undo
taking back what it takes back there. Last, `assert_holds` with its strict
defaults through Play, an armed key and a setlist playing.

Not here: the real rig; New rig's form filled in (it is the New rig
screen's own, `newRigRegion`, tested there); Stop and Save, which are the
Rig plate's (`test_ui_desk_rig.py`).
"""

from __future__ import annotations

import re
import threading
import time
import weakref

import pytest

pytest.importorskip("aiohttp")

from layout_hold import assert_holds  # noqa: E402
from test_ui import TAKE_DAY, Page, blank, browser, expect, press, rigjs, served  # noqa: E402,F401
from test_ui_desk import LONG_ARM_MS, until  # noqa: E402
from test_ui_desk_left import posts, press_held, settled  # noqa: E402
from test_ui_desk_tabs import STALE, crash_the_recorder  # noqa: E402
from ui_fake import MDA_DELAY, RIG_FILE, Served, fixture_library  # noqa: E402

from sushi_rig import agent_client  # noqa: E402

OTHER_RIGS = ("clean", "electric-delay", "fuzz-lead")
FRIDAY = """\
kind: setlist
schema_version: 1
songs:
- rig: electric_board
  name: Opener
- rig: clean
- rig: electric-delay
"""

# FRIDAY's songs as a Go sends what its list showed (SONGGUARD).
FRIDAY_SONGS = [{"rig": "electric_board", "name": "Opener"}, {"rig": "clean"}, {"rig": "electric-delay"}]


def checked_out(s):
    rigs = s.save.root / "config" / "rigs"
    for name in OTHER_RIGS:
        (rigs / f"{name}.yaml").write_text(RIG_FILE)
    lists = s.save.root / "config" / "setlists"
    lists.mkdir(parents=True, exist_ok=True)
    (lists / "friday.yaml").write_text(FRIDAY)
    return s


def lib_served(**more):
    """A fresh stand-in with the rigs and the setlist above, to be entered."""
    s = Served(save=True, **more)
    s.__enter__()
    return checked_out(s)


def songs_of(s, name="friday"):
    """The rigs of a setlist's songs, None for no file, and "being written"
    for a file made but not yet written: a new setlist is created first and
    written after (`setlist.write_new`, exclusive, so not by a rename), and
    a test waiting on it can read it in between."""
    import yaml

    path = s.save.root / "config" / "setlists" / f"{name}.yaml"
    try:
        data = yaml.safe_load(path.read_text())
    except FileNotFoundError:
        return None
    return "being written" if data is None else [x["rig"] for x in data["songs"]]


def rig_path(s, name):
    return s.save.root / "config" / "rigs" / f"{name}.yaml"


def asked_once_free(s, path, body):
    """POST `path` to the agent, again while it says it is busy (409
    "busy", with nothing done): what the page last asked for (an Undo whose
    file is already back) can still hold the agent's lock. Any other
    answer is returned, to be checked."""
    got = []

    def free():
        got[:] = agent_client.ask(s.url, "POST", path, body)
        return not (got[0] == 409 and got[1].get("code") == "busy")

    until(free)
    return got


def pumped_until(p, check, timeout=10.0):
    """Wait for `check`, a condition on what a route handler or an event
    handler has seen: each round trip to the agent (`settled`) lets
    Playwright deliver what it holds, so the handlers run between checks."""
    deadline = time.monotonic() + timeout
    while not check():
        assert time.monotonic() < deadline, "not within the time"
        settled(p)


# Each lib_page's requests begun and not yet finished or failed, as
# Playwright saw them: `held_reads` waits out those already in flight when
# it routes.
IN_FLIGHT = weakref.WeakKeyDictionary()


def lib_page(browser, s, edit=False):
    """`#desk` over `s` at 1280x800, in Edit where asked, Edit's first press
    and an armed key held long (no test races the page's four seconds)."""
    page = Page(browser, s.url + "/#desk", width=1280, height=800)
    p = page.page
    in_flight = IN_FLIGHT[p] = set()
    p.on("request", lambda r: in_flight.add(r))
    p.on("requestfinished", lambda r: in_flight.discard(r))
    p.on("requestfailed", lambda r: in_flight.discard(r))
    p.add_init_script(f"window.SUSHI_TEST_UNLOCK_MS = {LONG_ARM_MS};")
    p.add_init_script(f"window.SUSHI_TEST_ARM_MS = {LONG_ARM_MS};")
    p.evaluate("() => localStorage.setItem('sushi-rig.visualiser', JSON.stringify({ on: false }))")
    p.evaluate(f"() => localStorage.setItem('sushi-rig.locked', '{'off' if edit else 'on'}')")
    p.reload()
    expect(p.locator(".desk-rig-word")).to_have_text(re.compile(r"^Up "))
    expect(p.locator(".desk-rack .desk-tab").first).to_have_text("board")
    return page


def panel(p):
    return p.locator("#desk-panel")


def tab(p, name):
    return p.locator(f'.desk-panel-tab[data-tab="{name}"]')


def key(p, id_):
    return p.locator(f'#desk-panel [data-key="{id_}"]')


def line(p):
    return p.locator(".desk-msg-text")


def open_tab(p, opener, name):
    p.locator(f'[data-opener="{opener}"]').click()
    expect(panel(p)).to_be_visible()
    expect(tab(p, name)).to_have_attribute("aria-selected", "true")


def to_edit(p):
    p.locator(".desk-edit").click()
    p.locator(".desk-edit").click()
    expect(p.locator(".desk-edit")).to_have_class(re.compile(r"\blit\b"))


def to_play(p):
    p.locator(".desk-play").click()
    expect(p.locator(".desk-play")).to_have_class(re.compile(r"\blit\b"))


# --------------------------------------------------------------------------- #
# rig.js: the decisions
# --------------------------------------------------------------------------- #

def test_the_openers_open_their_tabs_and_only_add_is_held_in_play(blank):
    got = rigjs(blank, """
      const lib = {kind: 'library', name: 'rigs', from: 'rig'};
      return {
        tabs: R.DESK_LIBRARY_TABS.map((t) => t.label),
        rule: [R.playRule('library'), R.playRule('song'), R.playRule('add'), R.playRule('switch'), R.playRule('start'),
               R.playRule('rig_file'), R.playRule('setlist'), R.playRule('revert'), R.playRule('leave')],
        rig: R.deskOpener('rig', {locked: true}), song: R.deskOpener('song', {locked: true}),
        add: R.deskOpener('add', {locked: true}), addEdit: R.deskOpener('add', {locked: false}),
        shown: R.deskOpener('rig', {open: lib}), other: R.deskOpener('song', {open: lib}),
        kept: [R.deskPanelKept(lib, {locked: true, run: 'x', tab: 'vocal'}), R.deskPanelKept({kind: 'library', name: 'nope'}, {}),
               R.deskPanelKind(lib)],
      };
    """)
    # The panel's tabs, in their order: the library's three, then the four
    # the plan's pull request 12 added (test_ui_desk_tabs.py). (This
    # asserted the three alone until then.)
    assert got["tabs"] == ["Rigs", "Setlists", "Plugins", "Takes", "Pedals", "Messages", "Help"]
    # Looking is live; a song is live, one press even where it switches rig
    # (the owner, 3 Dec 2026: this asserted "second" for a song that
    # switches until then, a rule now gone); what changes files or the
    # rig's shape is held. Start and Leave stay live, Switch and Revert
    # held, as the old page's lock has them.
    assert got["rule"] == ["live", "live", "held", "held", "live", "held", "held", "held", "live"]
    assert (got["rig"]["tab"], got["rig"]["held"], got["song"]["tab"], got["song"]["held"]) == ("rigs", None, "setlists", None)
    assert got["add"]["tab"] == "plugins" and got["add"]["held"]["text"] == "Edit first"
    assert got["add"]["title"] == ("Add a plugin to the open chain.\n"
                                   "Held in Play: adding a plugin changes the rig's shape. Edit to change it.")
    assert got["addEdit"]["held"] is None and got["addEdit"]["title"] == "Add a plugin to the open chain."
    assert got["shown"]["open"] is True and got["shown"]["title"].endswith("Open: press to close.")
    assert got["other"]["open"] is False
    # The library stays open in Play and across runs and rack tabs; a tab
    # not the library's is no panel.
    assert got["kept"] == [{"kind": "library", "name": "rigs", "from": "rig"}, None, "library"]


HEALTH_UP = {"ok": True, "status": 200, "body": {"rig": {"running": True, "config_name": "electric_board"}, "agent": {}}}
HEALTH_DOWN = {"ok": True, "status": 200, "body": {"rig": {"running": False}, "agent": {}}}
RIGS = {"ok": True, "status": 200, "body": {"rigs": ["clean", "electric_board"], "running": "electric_board"}}


def test_a_rigs_row_starts_or_switches_and_only_switch_asks(blank):
    got = rigjs(blank, """
      const rows = (h, o) => R.deskRigRows(h, arg.rigs, o).rows;
      const armKey = R.deskArmKey('switch', 'clean');
      return {
        edit: rows(arg.up, {}), play: rows(arg.up, {locked: true}),
        armed: rows(arg.up, {arm: {key: armKey, what: 'switch'}})[0].go,
        other: rows(arg.up, {arm: {key: R.deskArmKey('switch', 'electric_board'), what: 'switch'}})[0].go,
        down: rows(arg.down, {locked: true}), gone: R.deskRigRows(null, arg.rigs, {}).rows[0].go,
        deleting: rows(arg.up, {deleting: true})[0].del, armKey,
        none: R.deskRigRows(arg.up, {ok: true, body: {rigs: []}}, {}).none,
      };
    """, {"up": HEALTH_UP, "down": HEALTH_DOWN, "rigs": RIGS})
    clean, board = got["edit"]
    assert (clean["name"], clean["op"], clean["go"]["label"], clean["go"]["asks"], clean["go"]["armKey"]) == (
        "clean", "switch", "Switch", "switch", got["armKey"])
    assert clean["go"]["title"].startswith("Switch to clean: electric_board stops") and "Press twice" in clean["go"]["title"]
    # Delete acts at once: Undo puts the file back.
    assert clean["del"]["asks"] is None and clean["del"]["off"] is None
    assert clean["del"]["title"] == "Delete clean: config/rigs/clean.yaml goes to the bin, and Undo puts it back."
    # The rig up: its Switch off, its Delete too (the agent refuses it).
    assert board["up"] and board["word"] == "Up now" and board["go"]["off"]["text"] == "Up now"
    assert board["del"]["off"]["text"] == "Up now" and "running rig" in board["del"]["off"]["title"]
    # Play holds Switch and Delete, the reason in the title.
    pclean = got["play"][0]
    assert pclean["go"]["held"]["text"] == "Edit first" and pclean["del"]["held"]["text"] == "Edit first"
    assert pclean["go"]["title"] == ("Switch to clean\nHeld in Play: switching rig changes the whole rig; "
                                     "a song can still be picked. Edit to change it.")
    assert pclean["del"]["title"] == ("Delete clean\nHeld in Play: the rigs are made, saved as, renamed and deleted "
                                      "in Edit. Edit to change it.")
    # Armed: its own key says so, red, and the line's words; another's key is not armed.
    assert (got["armed"]["armed"], got["armed"]["label"]) == (True, "Switch?")
    assert got["armed"]["tell"] == "Press Switch again to switch to clean"
    assert got["armed"]["title"] == "Press Switch again to switch to clean.\nLeft alone, it is not done."
    assert (got["other"]["armed"], got["other"]["label"]) == (False, "Switch")
    # No rig up: Start, live in Play, asking nothing.
    dclean = got["down"][0]
    assert (dclean["op"], dclean["go"]["label"], dclean["go"]["held"], dclean["go"]["asks"]) == ("start", "Start", None, None)
    assert got["gone"]["off"]["text"] == "No agent"
    assert got["deleting"]["busy"] is True
    assert got["none"] == "No rigs in config/rigs/ yet: make one with New rig."


def test_save_as_new_rig_and_revert_act_at_once_and_revert_arms_on_the_agents_question(blank):
    got = rigjs(blank, """
      const save = {running: 'electric_board', blocked: null, note: null, saveAs: {disabled: false}};
      const f = (o) => R.deskRigFile(save, o);
      const row = {id: 'abc', title: 'Saved 20:00', sub: 'kept'};
      const rk = (o) => R.deskRevertKey(row, {rig: 'electric_board', ...o});
      const armKey = R.deskArmKey('revert', 'electric_board\\u0000abc');
      return {
        empty: f({}).saveAs.off, same: f({name: 'electric_board'}).saveAs.off, good: f({name: 'fresh'}).saveAs,
        play: f({name: 'fresh', locked: true}), newOpen: f({newOpen: true}).newRig.label,
        noRig: R.deskRigFile({running: null, blocked: 'No rig is up.', saveAs: {disabled: true}}, {name: 'x'}),
        asks: [R.deskRevertAsk({ok: false, code: 'unsaved'}), R.deskRevertAsk({ok: false, code: 'restarts'}),
               R.deskRevertAsk({ok: false, code: 'other'}), R.deskRevertAsk({ok: true}), R.deskRevertAsk(null)],
        rev: rk({}), revPlay: rk({locked: true}),
        drop: rk({arm: {key: armKey, what: 'discard'}}), restart: rk({arm: {key: armKey, what: 'restart'}}),
        pending: rk({pending: true}),
      };
    """)
    assert got["empty"]["text"] == "Name first"
    assert got["same"]["text"] == "Check name"
    good = got["good"]
    assert (good["label"], good["off"], good["held"], good["asks"]) == ("Save as", None, None, None)
    assert good["aria"] == "Save electric_board as fresh"
    assert got["play"]["saveAs"]["held"]["text"] == "Edit first" and got["play"]["newRig"]["held"]["text"] == "Edit first"
    assert got["newOpen"] == "Close form"
    assert got["noRig"]["saveAs"]["off"]["text"] == "No rig" and got["noRig"]["revertOff"]["text"] == "No rig"
    assert got["asks"] == ["discard", "restart", None, None, None]
    rev = got["rev"]
    assert (rev["label"], rev["asks"], rev["held"]) == ("Revert", None, None)
    assert rev["title"] == "Revert electric_board to Saved 20:00 (kept): its file as it was then. Undo puts it back."
    assert got["revPlay"]["held"]["text"] == "Edit first"
    assert (got["drop"]["label"], got["drop"]["armed"]) == ("Drop?", True)
    assert got["drop"]["tell"].startswith("Unsaved changes: press Revert again")
    assert (got["restart"]["label"], got["restart"]["armed"]) == ("Restart?", True)
    assert got["pending"]["busy"] is True


def test_a_songs_go_never_asks_in_play_or_in_edit_and_its_title_says_what_it_switches(blank):
    """The owner's (3 Dec 2026): Go on a song acts on its first press, in
    Play and in Edit, whether or not it switches rig; it has no arm, and its
    title says what happens. (It asked "Switch?" where it switched rig until
    then: this test asserted that arm, and was rewritten for the decision.)"""
    got = rigjs(blank, """
      const rows = R.setlistRows([{rig: 'electric_board', name: 'Opener'}, {rig: 'clean'}, {rig: 'gone', missing: true}]);
      const k = (i, o) => R.deskSongKeys(rows[i], {setlist: 'friday', count: 3, running: 'electric_board', ...o});
      return {
        here: [k(0, {locked: true}), k(0, {})], there: [k(1, {locked: true}), k(1, {})],
        // An arm shaped as the old one was: no arm for Go now.
        stray: k(1, {locked: true, arm: {key: R.deskArmKey('go', 'friday\\u00001\\u0000clean'), what: 'switch'}}).go,
        missing: k(2, {}), noRig: k(0, {running: null}).go,
        now: k(0, {playing: {name: 'friday', song: 0}}), elsewhere: k(0, {playing: {name: 'saturday', song: 0}}).go,
        busy: k(0, {pending: true}).go, editing: k(0, {editing: true}).down,
      };
    """)
    for view in got["here"]:
        go = view["go"]
        assert (go["label"], go["asks"], go["armKey"], go["held"], go["off"]) == ("Go", None, None, None, None)
        assert go["title"] == ("Play friday from song 1, Opener, on electric_board, the rig up now: nothing switches. "
                               "Not an Undo step.")
    for view in got["there"]:
        go = view["go"]
        assert (go["label"], go["asks"], go["armKey"], go["held"], go["off"]) == ("Go", None, None, None, None)
        assert go["title"] == "Play friday from song 2, clean, on clean: switches rig from electric_board. Not an Undo step."
    stray = got["stray"]
    assert (stray["label"], stray["armed"], stray["tell"]) == ("Go", False, None)
    # Edits: held in Play, never asking (Undo puts them back); the ends off.
    play, edit = got["here"]
    assert [play[x]["held"]["text"] for x in ("up", "down", "remove")] == ["Edit first"] * 3
    assert [edit[x]["held"] for x in ("up", "down", "remove")] == [None] * 3
    assert [edit[x]["asks"] for x in ("up", "down", "remove")] == [None] * 3
    assert edit["up"]["off"]["text"] == "First" and edit["down"]["off"] is None
    assert got["missing"]["down"]["off"]["text"] == "Last"
    assert got["missing"]["go"]["off"]["text"] == "Missing" and got["missing"]["tag"] == "Missing"
    assert got["noRig"]["off"]["text"] == "No rig"
    assert got["now"]["go"]["off"]["text"] == "Playing" and got["now"]["tag"] == "Now"
    assert got["elsewhere"]["off"] is None and got["elsewhere"]["title"].startswith("Play friday from song 1")
    assert got["busy"]["busy"] is True and got["editing"]["busy"] is True


def test_go_sends_what_its_list_showed(blank):
    """SONGGUARD: Go goes with what its list showed: Play, with the songs
    as read and the setlist its key was drawn with playing (null for
    none). The agent refuses it `changed` where the songs have changed, or
    another setlist plays, or none; never for the song playing, so Go after
    a press of C the page has not seen yet plays at once (the review of
    #314: it was the old band's jump on the setlist playing, which named
    the song playing, and took two presses then)."""
    got = rigjs(blank, """
      const songs = [{rig: 'electric_board', name: 'Opener', title: 'Opener'}, {rig: 'clean', title: 'clean'}];
      return {
        here: R.deskGoCall({setlist: 'friday', songs, playing: {name: 'friday', song: 0}}, 1),
        later: R.deskGoCall({setlist: 'friday', songs, playing: {name: 'friday', song: 1}}, 1),
        none: R.deskGoCall({setlist: 'friday', songs, playing: null}, 1),
        other: R.deskGoCall({setlist: 'friday', songs, playing: {name: 'saturday', song: 1}}, 0),
        reading: R.deskSongKeys(R.setlistRows(songs)[1], {setlist: 'friday', count: 2, running: 'electric_board',
                                                         reading: true}),
        said: R.DESK_SETLIST_READING,
      };
    """)
    shown = [{"rig": "electric_board", "name": "Opener"}, {"rig": "clean"}]
    play = lambda song, playing: {"path": "/rig/setlist/play",  # noqa: E731
                                  "json": {"setlist": "friday", "song": song, "base": {"songs": shown, "playing": playing}}}
    assert got["here"] == play(1, "friday")
    assert got["later"] == got["here"], "the song playing is never in it"
    assert got["none"] == play(1, None)
    assert got["other"] == play(0, "saturday")
    # Read again (a refusal `changed`, an open): its rows stay, held.
    keys = got["reading"]
    assert got["said"] == "Reading the setlist again: it may have changed since it was shown."
    for k in ("go", "up", "down", "remove"):
        assert keys[k]["off"] == {"text": "Reading…", "title": got["said"]}, k
    assert keys["go"]["label"] == "Go" and keys["go"]["title"].endswith(got["said"])


def test_a_setlists_own_keys_and_its_choices_in_words(blank):
    got = rigjs(blank, """
      const k = (o) => R.deskSetlistKeys(o);
      return {
        none: k({}), noRig: k({open: 'friday'}), ready: k({open: 'friday', rig: 'clean', name: 'saturday', taken: ['friday']}),
        play: k({open: 'friday', rig: 'clean', name: 'saturday', locked: true, playing: {name: 'friday', song: 0}}),
        taken: k({open: 'friday', name: 'friday', taken: ['friday']}).create.off,
        playing: k({open: 'friday', playing: {name: 'friday', song: 1}}).del.off,
        choices: R.deskSetlistChoices({ok: true, body: {setlists: [
          {name: 'friday', file: 'config/setlists/friday.yaml', count: 3, missing: 1},
          {name: 'saturday', file: 'config/setlists/saturday.yaml', count: 1}]}}, {name: 'saturday'}),
        songs: R.deskSongChoices({ok: true, body: {rigs: ['clean', 'fuzz-lead', 'slapback']}},
          [{rig: 'clean'}, {rig: 'fuzz-lead'}, {rig: 'clean'}]),
      };
    """)
    assert got["none"]["add"]["off"]["text"] == "No setlist" and got["none"]["del"]["off"]["text"] == "No setlist"
    assert got["none"]["leave"]["off"]["text"] == "Not playing" and got["none"]["create"]["off"]["text"] == "Name first"
    assert got["noRig"]["add"]["off"]["text"] == "Choose first"
    ready = got["ready"]
    assert [ready[x]["off"] for x in ("add", "create", "del")] == [None] * 3
    assert [ready[x]["asks"] for x in ("leave", "add", "create", "del")] == [None] * 4
    assert ready["add"]["aria"] == "Add clean to friday" and ready["create"]["aria"] == "Make the setlist saturday"
    assert ready["del"]["title"] == "Delete friday: config/setlists/friday.yaml goes to the bin, and Undo puts it back."
    play = got["play"]
    assert [play[x]["held"]["text"] for x in ("add", "create", "del")] == ["Edit first"] * 3
    # Leave is live in Play: the rig up stays up.
    assert play["leave"]["held"] is None and play["leave"]["off"] is None
    assert got["taken"]["text"] == "Check name"
    assert got["playing"]["text"] == "Playing"
    # The setlists by name alone, their state in the title (observation 40).
    assert [c["label"] for c in got["choices"]] == ["friday", "saturday"]
    assert got["choices"][0]["title"] == "config/setlists/friday.yaml: 3 songs. 1 missing."
    assert got["choices"][1]["title"] == "config/setlists/saturday.yaml: 1 song. Playing now."
    # A rig's songs in words (observation 42).
    assert [c["label"] for c in got["songs"]] == ["clean · songs 1, 3", "fuzz-lead · song 2", "slapback"]
    assert got["songs"][2]["title"] == "slapback is not in the setlist yet"


def test_a_plugins_place_and_its_add(blank):
    got = rigjs(blank, """
      const track = {name: 'board', units: [{name: 'overdrive'}, {name: 'delay'}]};
      const entry = {uri: 'urn:x', name: 'MDA Delay', bundle: 'mda.lv2'};
      return {
        end: R.deskAddPlaces(track, null), kept: R.deskAddPlaces(track, 'overdrive').value,
        gone: R.deskAddPlaces(track, 'octave').value, none: R.deskAddPlaces(null, null),
        key: R.deskPluginKey(entry, {chain: 'board', place: 'After delay'}),
        play: R.deskPluginKey(entry, {locked: true}).held,
        blocked: R.deskPluginKey(entry, {blocked: 'No rig is up.'}).off,
        cannot: R.deskPluginKey({...entry, addable: false, why_not: 'no ports'}, {}).off,
        adding: R.deskPluginKey(entry, {adding: 'mda_delay'}),
      };
    """)
    assert [c["label"] for c in got["end"]["choices"]] == ["At the start", "After overdrive", "After delay"]
    assert got["end"]["value"] == "delay" and got["end"]["slot"]["index"] == 2
    # A place chosen that has gone is kept, and refused (PLACEGONE,
    # test_ui_desk_gaps.py), no longer taken to the end.
    assert got["kept"] == "overdrive" and got["gone"] == "octave"
    assert got["none"] == {"choices": [], "value": None, "slot": None, "gone": None}
    k = got["key"]
    assert (k["label"], k["asks"], k["held"], k["aria"]) == ("Add", None, None, "Add MDA Delay")
    assert k["title"] == "Add MDA Delay to board after delay"
    assert got["play"]["text"] == "Edit first"
    assert got["blocked"] == {"text": "Can't add", "title": "No rig is up."}
    assert got["cannot"] == {"text": "Can't add", "title": "Cannot be added: no ports"}
    assert got["adding"]["busy"] is True and got["adding"]["title"].endswith("Adding mda_delay…")


def test_plugins_adds_to_the_run_it_was_opened_on(blank):
    """RUNGUARD: the Plugins tab adds to the run it was opened on. Opened
    while none was known, it takes the first seen. Another run since (a
    switch, a restart) and its adds are off, "Rig changed", until it is
    opened again; while none is known (no answer) nothing is said here."""
    got = rigjs(blank, """
      const entry = {uri: 'urn:x', name: 'MDA Delay', bundle: 'mda.lv2'};
      const a = '["electric_board",1]', b = '["clean",2]';
      const moved = R.deskPluginsRun(a, b, 'clean');
      const run = (at, switches) => JSON.stringify(['electric_board', 'electric_board.yaml', at, switches]);
      return {
        restarted: R.deskPluginsRun(run('t1', 0), run('t2', 0), 'electric_board'),
        back: R.deskPluginsRun(run('t1', 0), run('t1', 2), 'electric_board'),
        said: R.DESK_ADD_RIG_CHANGED,
        same: R.deskPluginsRun(a, a, 'electric_board'), moved, unknown: R.deskPluginsRun(null, a, 'electric_board'),
        silent: R.deskPluginsRun(a, null, null), none: R.deskPluginsRun(null, null, null),
        key: R.deskPluginKey(entry, {changed: moved.changed, blocked: 'No rig is up.'}),
      };
    """)
    assert got["same"] == {"run": '["electric_board",1]', "changed": None}
    assert got["unknown"] == {"run": '["electric_board",1]', "changed": None}, "opened unknown: the first run seen"
    assert got["silent"] == {"run": '["electric_board",1]', "changed": None}
    assert got["none"] == {"run": None, "changed": None}
    moved = got["moved"]
    assert moved["run"] == '["electric_board",1]', "kept: the run it was opened on"
    assert moved["changed"] == ("The rig changed since Plugins was opened (it is now clean): "
                                "close it and open it again to add to this one.")
    k = got["key"]
    assert k["off"] == {"text": "Rig changed", "title": moved["changed"]}, "said before any other reason"
    assert k["title"] == f"Add MDA Delay\n{moved['changed']}"
    # The same rig started again, nothing switched: it says it restarted
    # (the review of #314); switched away and back, it changed.
    assert got["restarted"]["changed"] == ("The rig restarted since Plugins was opened: "
                                           "close it and open it again to add to this run.")
    assert got["back"]["changed"].startswith("The rig changed since Plugins was opened (it is now electric_board)")
    # An add refused at the press, the key drawn before the rig changed: in the desk's words.
    assert got["said"] == {"text": "Rig changed", "title": "Open Plugins again"}


# --------------------------------------------------------------------------- #
# The screen: openers, focus and the keyboard's order
# --------------------------------------------------------------------------- #

def test_each_opener_opens_its_tab_with_the_focus_on_it_and_the_panel_after_it_in_tab_order(browser):
    s = lib_served()
    try:
        page = lib_page(browser, s)
        p = page.page
        rig_well, song_well, add = (p.locator(f'[data-opener="{x}"]') for x in ("rig", "song", "add"))
        expect(panel(p)).to_be_hidden()
        expect(rig_well).to_have_attribute("aria-expanded", "false")
        # In Play: the Rig plate's name, by the keyboard.
        rig_well.focus()
        p.keyboard.press("Enter")
        expect(panel(p)).to_be_visible()
        expect(panel(p)).to_have_attribute("aria-label", "Rigs")
        expect(tab(p, "rigs")).to_be_focused()
        expect(rig_well).to_have_attribute("aria-expanded", "true")
        expect(rig_well).to_have_class(re.compile(r"\bopen\b"))
        expect(key(p, "r:go:clean")).to_have_text("Switch")
        # The arrows move along the tabs, the focus with them.
        p.keyboard.press("ArrowRight")
        expect(tab(p, "setlists")).to_be_focused()
        expect(tab(p, "setlists")).to_have_attribute("aria-selected", "true")
        expect(tab(p, "rigs")).to_have_attribute("aria-selected", "false")
        expect(panel(p)).to_have_attribute("aria-label", "Setlists")
        expect(key(p, "s:go:1")).to_be_visible()
        expect(key(p, "r:go:clean")).to_be_hidden()
        # One tab stop for the tabs; the panel comes right after its opener.
        p.keyboard.press("Shift+Tab")
        expect(rig_well).to_be_focused()
        p.keyboard.press("Tab")
        expect(tab(p, "setlists")).to_be_focused()
        p.keyboard.press("Tab")
        expect(p.locator("#desk-panel .desk-panel-close")).to_be_focused()
        p.keyboard.press("Tab")
        expect(p.locator('#desk-panel select[name="desk-setlist"]')).to_be_focused()
        # Escape closes it, the focus back on its opener.
        p.keyboard.press("Escape")
        expect(panel(p)).to_be_hidden()
        expect(rig_well).to_be_focused()
        expect(rig_well).to_have_attribute("aria-expanded", "false")
        # The Song plate: Setlists; pressed again, it closes.
        song_well.click()
        expect(panel(p)).to_have_attribute("aria-label", "Setlists")
        expect(tab(p, "setlists")).to_be_focused()
        expect(song_well).to_have_attribute("title", re.compile(r"The setlists: pick one, play a song, edit its songs\.\nOpen: press to close\.$"))
        song_well.click()
        expect(panel(p)).to_be_hidden()
        # Add is held in Play: refused, nothing opened.
        expect(add).to_have_attribute("aria-disabled", "true")
        expect(add).to_have_attribute("title", re.compile(r"Held in Play: adding a plugin changes the rig's shape"))
        press_held(p, add)
        expect(line(p)).to_have_text("Edit first")
        expect(panel(p)).to_be_hidden()
        # In Edit it opens Plugins, the focus on that tab, the panel after it.
        to_edit(p)
        expect(add).not_to_have_attribute("aria-disabled", "true")
        add.click()
        expect(panel(p)).to_have_attribute("aria-label", "Plugins")
        expect(tab(p, "plugins")).to_be_focused()
        p.keyboard.press("Shift+Tab")
        expect(add).to_be_focused()
        # Another opener: its tab, in one press.
        rig_well.click()
        expect(panel(p)).to_have_attribute("aria-label", "Rigs")
        expect(add).to_have_attribute("aria-expanded", "false")
        expect(rig_well).to_have_attribute("aria-expanded", "true")
        # Play keeps the library open (looking changes nothing).
        to_play(p)
        expect(panel(p)).to_be_visible()
        expect(key(p, "r:del:clean")).to_have_attribute("aria-disabled", "true")
        page.close()
    finally:
        s.__exit__(None, None, None)


# --------------------------------------------------------------------------- #
# Play's holds
# --------------------------------------------------------------------------- #

HELD_RIGS = ["r:go:clean", "r:del:clean", "r:newrig", "r:saveas"]
HELD_SETLISTS = ["s:up:1", "s:down:1", "s:rm:1", "s:add", "s:create", "s:delete"]


def test_play_holds_what_changes_files_or_the_rig_each_press_refused_and_nothing_sent(browser):
    s = lib_served(library=fixture_library)
    try:
        page = lib_page(browser, s)
        p = page.page
        sent = posts(p, "/")
        open_tab(p, "rig", "rigs")
        # Save as… opens Save as's name and key under the Rigs tab's row
        # (RIGBOX, #257): looking, so live in Play.
        key(p, "r:open:saveas").click()
        p.locator('#desk-panel input[name="desk-save-as"]').fill("fresh")
        expect(key(p, "r:saveas")).to_have_attribute("aria-label", "Save electric_board as fresh")
        for id_ in HELD_RIGS:
            k = key(p, id_)
            expect(k).to_have_attribute("aria-disabled", "true")
            expect(k).to_have_class(re.compile(r"\bheld\b"))
            expect(k).to_have_attribute("title", re.compile(r"\nHeld in Play: .+ Edit to change it\.$"))
            p.evaluate("() => { document.querySelector('.desk-msg-text').textContent = ''; }")
            press_held(p, k)
            expect(line(p)).to_have_text("Edit first")
        # The running rig's row is held too: Play's reason comes before its own.
        expect(key(p, "r:go:electric_board")).to_have_class(re.compile(r"\bheld\b"))
        tab(p, "setlists").click()
        p.locator('#desk-panel select[name="desk-song-rig"]').select_option("fuzz-lead")
        p.locator('#desk-panel input[name="desk-setlist-name"]').fill("saturday")
        for id_ in HELD_SETLISTS:
            k = key(p, id_)
            expect(k).to_have_attribute("aria-disabled", "true")
            expect(k).to_have_attribute("title", re.compile(r"\nHeld in Play: .+ Edit to change it\.$"))
            p.evaluate("() => { document.querySelector('.desk-msg-text').textContent = ''; }")
            press_held(p, k)
            expect(line(p)).to_have_text("Edit first")
        # Go and Leave are not held.
        expect(key(p, "s:go:0")).not_to_have_attribute("aria-disabled", "true")
        expect(key(p, "s:leave")).not_to_have_class(re.compile(r"\bheld\b"))
        tab(p, "plugins").click()
        add = p.locator(f'#desk-panel .desk-lib-plugin[data-uri="{MDA_DELAY}"] .desk-lib-key')
        expect(add).to_have_attribute("aria-disabled", "true")
        expect(add).to_have_attribute("title", re.compile(r"\nHeld in Play: adding a plugin changes the rig's shape"))
        press_held(p, add)
        expect(line(p)).to_have_text("Edit first")
        settled(p)
        assert sent == []
        assert songs_of(s) == ["electric_board", "clean", "electric-delay"]
        assert not rig_path(s, "fresh").exists()
        assert [n for n, _ in s.lifecycle.calls] == []
        page.close()
    finally:
        s.__exit__(None, None, None)


# --------------------------------------------------------------------------- #
# A song picked: at once, on the rig up or another (the owner's, 3 Dec 2026)
# --------------------------------------------------------------------------- #

def test_a_song_goes_on_its_first_press_on_the_rig_up_and_on_another_in_play(browser):
    """Go never asks (the owner, 3 Dec 2026): one press plays the song, and
    where its rig is not the one up, the rig switches. This test asserted
    "Switch?" on the first press of a song on another rig until then."""
    s = lib_served()
    try:
        page = lib_page(browser, s)
        p = page.page
        sent = posts(p, "/rig/setlist/")
        open_tab(p, "song", "setlists")
        opener, second, third = key(p, "s:go:0"), key(p, "s:go:1"), key(p, "s:go:2")
        # Song 1 is on electric_board, the rig up: one press.
        opener.click()
        until(lambda: s.save.state.get("setlist") == {"name": "friday", "song": 0})
        # What the list showed goes with it (SONGGUARD): friday is not playing.
        assert sent == [("rig/setlist/play", {"setlist": "friday", "song": 0,
                                              "base": {"songs": FRIDAY_SONGS, "playing": None}})]
        assert s.save.state["config_name"] == "electric_board"
        expect(opener).to_have_text("Go")
        expect(opener).to_have_attribute("title", re.compile(r"Song 1 is playing now"))
        expect(p.locator('#desk-panel .desk-lib-song[data-index="0"] .desk-lib-tag')).to_have_text("Now")
        # Song 2 is on clean: its title says it switches, and one press plays it.
        expect(second).to_have_attribute("title", "Go to song 2, clean, on clean: switches rig from electric_board. "
                                         "Not an Undo step.")
        second.click()
        until(lambda: s.save.state.get("setlist") == {"name": "friday", "song": 1})
        # Friday playing: Play, with what it showed (never the song playing).
        assert sent[1:] == [("rig/setlist/play", {"setlist": "friday", "song": 1,
                                                  "base": {"songs": FRIDAY_SONGS, "playing": "friday"}})]
        until(lambda: s.save.state["config_name"] == "clean")
        expect(second).to_have_text("Go")
        expect(second).not_to_have_class(re.compile(r"\barmed\b"))
        expect(line(p)).not_to_have_text(re.compile(r"Press Go again"))
        # The Song plate's Next stays one press: song 3, on electric-delay.
        p.locator(".desk-next").click()
        until(lambda: s.save.state.get("setlist") == {"name": "friday", "song": 2})
        until(lambda: s.save.state["config_name"] == "electric-delay")
        expect(third).to_have_attribute("title", re.compile(r"Song 3 is playing now"))
        # Song 1 is one that switches now, said in its title; one press back.
        expect(opener).to_have_attribute("title", re.compile(r"on electric_board: switches rig from electric-delay"))
        opener.click()
        until(lambda: s.save.state.get("setlist") == {"name": "friday", "song": 0})
        assert sent[-1] == ("rig/setlist/play", {"setlist": "friday", "song": 0,
                                                 "base": {"songs": FRIDAY_SONGS, "playing": "friday"}})
        until(lambda: s.save.state["config_name"] == "electric_board")
        page.close()
    finally:
        s.__exit__(None, None, None)


def test_in_edit_a_song_that_switches_rig_goes_on_its_first_press_as_well(browser):
    """As in Play (the owner, 3 Dec 2026). This test asserted "Switch?" on
    the first press in Edit until then."""
    s = lib_served()
    try:
        page = lib_page(browser, s, edit=True)
        p = page.page
        sent = posts(p, "/rig/setlist/")
        open_tab(p, "song", "setlists")
        second = key(p, "s:go:1")
        second.click()
        until(lambda: s.save.state.get("setlist") == {"name": "friday", "song": 1})
        assert sent == [("rig/setlist/play", {"setlist": "friday", "song": 1,
                                              "base": {"songs": FRIDAY_SONGS, "playing": None}})]
        until(lambda: s.save.state["config_name"] == "clean")
        expect(second).to_have_text("Go")
        # Leave: live, at once; the rig up stays.
        key(p, "s:leave").click()
        until(lambda: "setlist" not in s.save.state)
        assert s.save.state["config_name"] == "clean"
        assert [x[0] for x in sent] == ["rig/setlist/play", "rig/setlist/leave"]
        page.close()
    finally:
        s.__exit__(None, None, None)


# --------------------------------------------------------------------------- #
# SONGGUARD: a song goes with what its list showed
# --------------------------------------------------------------------------- #

REORDERED = """\
kind: setlist
schema_version: 1
songs:
- rig: electric_board
  name: Opener
- rig: electric-delay
- rig: clean
"""


def held_reads(p, name="friday"):
    """GET /setlists/<name> held from here on, as the list stays between a
    change elsewhere and the page hearing of it. Returns the requests held
    and `let_go`, which answers them and every later one."""
    held, holding, routed = [], [True], set()
    pattern = re.compile(rf"/setlists/{name}$")

    def answer(route):
        routed.add(route.request)
        if holding:
            held.append(route)
        else:
            route.continue_()

    p.route(pattern, answer)
    # Until no read of it begun before the route is still in flight: the
    # agent answers one, with whatever it holds by then, and the page takes
    # it, since only its own press, an Undo or a reopen drops a read. In
    # `changed`, played elsewhere a moment after, that read named the song
    # playing and Go was sent on it. A round trip first, so each request
    # the page began before the route has reached `IN_FLIGHT`.
    in_flight = IN_FLIGHT[p]
    settled(p)
    pumped_until(p, lambda: not [r for r in in_flight if pattern.search(r.url) and r not in routed])

    def let_go():
        holding.clear()
        while held:
            held.pop(0).continue_()

    return held, let_go


def frozen_health(p):
    """/health answered with what it said when this is called, for as long
    as the route stays: the page goes on showing the setlist as it was
    playing while something changes under it, as it does between two polls."""
    frozen, polled = {}, []

    def answer(route):
        if "body" not in frozen:
            r = route.fetch()
            frozen.update(body=r.text(), status=r.status)
        if route.request.headers.get("x-sushi-rig-page"):
            polled.append(route.request.url)
        route.fulfill(status=frozen["status"], body=frozen["body"], content_type="application/json")

    p.route(re.compile(r"/health$"), answer)
    # Until the page's own poll has come through the route. One already in
    # flight when the route came is the agent's to answer, and a response
    # (not a routed one) was all this waited for: the first routed read then
    # came after what the test changed next, the page was told it at once,
    # and froze it (#3 of the flaky list, "Playing" for "Changed elsewhere").
    # The page reads /health one at a time, so its next is through here.
    pumped_until(p, lambda: polled)


def go_keys(p):
    return p.locator('#desk-panel [data-key^="s:go:"]')


READING = "Reading the setlist again: it may have changed since it was shown."


def songs_held(p, names):
    """The list as it was shown, `names`, each row where it was, every key
    of it held while it is read again (the review of #314: it was emptied,
    and the rows under the pointer went)."""
    expect(p.locator("#desk-panel .desk-lib-song .desk-lib-name")).to_have_text(names)
    # Up, Down and Remove say it too, where Play does not hold them already.
    edits = re.compile(re.escape(READING) + "|Held in Play")
    for k in ("go", "up", "down", "rm"):
        keys = p.locator(f'#desk-panel [data-key^="s:{k}:"]')
        expect(keys).to_have_count(len(names))
        for i in range(len(names)):
            expect(keys.nth(i)).to_have_attribute("aria-disabled", "true")
            expect(keys.nth(i)).to_have_attribute("title", re.compile(re.escape(READING)) if k == "go" else edits)


@pytest.mark.parametrize("playing", [True, False], ids=["playing", "not playing"])
def test_go_on_a_list_reordered_by_hand_is_refused_read_again_and_then_plays_what_it_shows(browser, playing):
    """A hand edit changes nothing the page watches: the press is what finds
    it. Refused as "Changed elsewhere", nothing switched; the list shows
    nothing to press until it is read again, and then one press plays the
    song it shows. On master Go sent only the setlist and the place, and
    played electric-delay from a key that said clean."""
    s = lib_served()
    try:
        if playing:
            status, answer = agent_client.ask(s.url, "POST", "/rig/setlist/play", {"setlist": "friday", "song": 0})
            assert status == 200, answer
        page = lib_page(browser, s)
        p = page.page
        open_tab(p, "song", "setlists")
        names = p.locator("#desk-panel .desk-lib-song .desk-lib-name")
        expect(names).to_have_text(["Opener", "clean", "electric-delay"])
        go = key(p, "s:go:1")
        expect(go).to_have_attribute("title", re.compile(r"song 2, clean, on clean"))
        held, let_go = held_reads(p)
        (s.save.root / "config" / "setlists" / "friday.yaml").write_text(REORDERED)
        before = dict(s.save.state)
        go.click()
        expect(line(p)).to_have_text(re.compile(r"^Changed elsewhere"))
        expect(p.locator(".desk-msg")).to_have_attribute("title", re.compile(r"nothing was switched"))
        assert s.save.state == before, "nothing switched"
        songs_held(p, ["Opener", "clean", "electric-delay"])
        pumped_until(p, lambda: held)
        songs_held(p, ["Opener", "clean", "electric-delay"])
        press_held(p, go)
        expect(line(p)).to_have_text("Reading…")
        assert s.save.state == before, "a held key sends nothing"
        let_go()
        expect(names).to_have_text(["Opener", "electric-delay", "clean"])
        assert s.save.state == before
        # Read again: one press plays the song the key now names.
        expect(key(p, "s:go:1")).to_have_attribute("title", re.compile(r"song 2, electric-delay, on electric-delay"))
        key(p, "s:go:1").click()
        until(lambda: s.save.state.get("setlist") == {"name": "friday", "song": 1})
        until(lambda: s.save.state["config_name"] == "electric-delay")
        p.unroute_all(behavior="wait")
        page.close()
    finally:
        s.__exit__(None, None, None)


@pytest.mark.parametrize("elsewhere", ["left", "another played"])
def test_go_after_a_leave_or_a_play_elsewhere_is_refused_and_nothing_switches(browser, elsewhere):
    """The list showed friday playing; before the page heard of it, friday
    was left, or saturday played, elsewhere. Go said "Go to song 2" and is
    refused, nothing switched; on master it started friday again."""
    s = lib_served()
    try:
        (s.save.root / "config" / "setlists" / "saturday.yaml").write_text(SATURDAY)
        status, answer = agent_client.ask(s.url, "POST", "/rig/setlist/play", {"setlist": "friday", "song": 0})
        assert status == 200, answer
        page = lib_page(browser, s)
        p = page.page
        open_tab(p, "song", "setlists")
        go = key(p, "s:go:1")
        expect(go).to_have_attribute("title", re.compile(r"^Go to song 2, clean"))
        frozen_health(p)
        held, let_go = held_reads(p)
        if elsewhere == "left":
            status, answer = agent_client.ask(s.url, "POST", "/rig/setlist/leave", {})
        else:
            status, answer = agent_client.ask(s.url, "POST", "/rig/setlist/play", {"setlist": "saturday", "song": 0})
        assert status == 200, answer
        before = dict(s.save.state)
        go.click()
        expect(line(p)).to_have_text(re.compile(r"^Changed elsewhere"))
        assert s.save.state == before, "nothing switched, the state file as it was"
        songs_held(p, ["Opener", "clean", "electric-delay"])
        let_go()
        p.unroute_all(behavior="wait")
        expect(p.locator(".desk-song-count")).to_have_text("No setlist" if elsewhere == "left" else "1 / 2 · saturday")
        expect(go).to_have_attribute("title", re.compile(r"^Play friday from song 2, clean"))
        assert s.save.state == before
        page.close()
    finally:
        s.__exit__(None, None, None)


def test_a_reopened_list_offers_nothing_to_press_until_it_is_read_again(browser):
    """Closed and opened again, the list is read again, and what it showed
    before is not offered meanwhile: on master the old songs were there to
    press until the read came back. They stay where they were, held (the
    review of #314: they were taken away until the read came back)."""
    s = lib_served()
    try:
        status, answer = agent_client.ask(s.url, "POST", "/rig/setlist/play", {"setlist": "friday", "song": 0})
        assert status == 200, answer
        page = lib_page(browser, s)
        p = page.page
        well = p.locator('[data-opener="song"]')
        open_tab(p, "song", "setlists")
        names = p.locator("#desk-panel .desk-lib-song .desk-lib-name")
        expect(names).to_have_text(["Opener", "clean", "electric-delay"])
        well.click()
        expect(panel(p)).to_be_hidden()
        (s.save.root / "config" / "setlists" / "friday.yaml").write_text(REORDERED)
        held, let_go = held_reads(p)
        well.click()
        expect(panel(p)).to_be_visible()
        songs_held(p, ["Opener", "clean", "electric-delay"])
        pumped_until(p, lambda: held)
        songs_held(p, ["Opener", "clean", "electric-delay"])
        let_go()
        expect(names).to_have_text(["Opener", "electric-delay", "clean"])
        expect(go_keys(p)).to_have_count(3)
        assert s.save.state.get("setlist") == {"name": "friday", "song": 0}
        p.unroute_all(behavior="wait")
        page.close()
    finally:
        s.__exit__(None, None, None)


def test_go_after_a_press_of_c_not_yet_seen_plays_the_song_it_names_at_once(browser):
    """The review of #314: friday playing at song 1, C pressed elsewhere (a
    pedal) and the page not yet hearing of it. Go on song 3 names a song of
    friday as shown, and plays it on its first press: the songs and the
    setlist playing are the guard, never the song playing. It was the old
    band's jump, which named song 1: refused `changed`, and played only on
    a second press."""
    s = lib_served()
    try:
        status, answer = agent_client.ask(s.url, "POST", "/rig/setlist/play", {"setlist": "friday", "song": 0})
        assert status == 200, answer
        page = lib_page(browser, s)
        p = page.page
        sent = posts(p, "/rig/setlist/")
        open_tab(p, "song", "setlists")
        third = key(p, "s:go:2")
        expect(third).to_have_attribute("title", re.compile(r"^Go to song 3, electric-delay"))
        frozen_health(p)
        held, let_go = held_reads(p)
        status, answer = agent_client.ask(s.url, "POST", "/rig/setlist/next", {})
        assert status == 200 and s.save.state["setlist"] == {"name": "friday", "song": 1}, answer
        expect(p.locator(".desk-song-count")).to_have_text("1 / 3 · friday"), "the page has not heard of it"
        third.click()
        until(lambda: s.save.state.get("setlist") == {"name": "friday", "song": 2})
        until(lambda: s.save.state["config_name"] == "electric-delay")
        assert sent == [("rig/setlist/play", {"setlist": "friday", "song": 2,
                                              "base": {"songs": FRIDAY_SONGS, "playing": "friday"}})]
        expect(line(p)).not_to_have_text(re.compile(r"^Changed elsewhere"))
        let_go()
        p.unroute_all(behavior="wait")
        expect(p.locator(".desk-song-count")).to_have_text("3 / 3 · friday")
        page.close()
    finally:
        s.__exit__(None, None, None)


def test_the_arrow_keys_passing_through_setlists_hold_nothing_and_an_open_does(browser):
    """The review of #314: an open of Setlists reads its list again, its
    rows held meanwhile; the arrow keys passing through it on the way to
    Plugins are no open of it, and leave the list as the poll keeps it
    (they emptied it, each time, until a read came back)."""
    s = lib_served()
    try:
        page = lib_page(browser, s)
        p = page.page
        open_tab(p, "song", "setlists")
        names = p.locator("#desk-panel .desk-lib-song .desk-lib-name")
        expect(names).to_have_text(["Opener", "clean", "electric-delay"])
        tab(p, "rigs").click()
        expect(key(p, "r:go:clean")).to_be_visible()
        held, let_go = held_reads(p)
        tab(p, "rigs").focus()
        p.keyboard.press("ArrowRight")
        expect(tab(p, "setlists")).to_be_focused()
        expect(names).to_have_text(["Opener", "clean", "electric-delay"])
        expect(key(p, "s:go:1")).not_to_have_attribute("aria-disabled", "true")
        expect(key(p, "s:go:1")).to_have_attribute("title", re.compile(r"song 2, clean, on clean"))
        p.keyboard.press("ArrowRight")
        expect(tab(p, "plugins")).to_be_focused()
        # A press on its tab is an open: read again, held until it is.
        tab(p, "setlists").click()
        songs_held(p, ["Opener", "clean", "electric-delay"])
        pumped_until(p, lambda: held)
        let_go()
        expect(key(p, "s:go:1")).not_to_have_attribute("aria-disabled", "true")
        p.unroute_all(behavior="wait")
        page.close()
    finally:
        s.__exit__(None, None, None)


# --------------------------------------------------------------------------- #
# The same calls as the old page, Undo where it is there
# --------------------------------------------------------------------------- #

def test_rigs_switch_on_a_second_press_and_delete_save_as_and_revert_act_at_once(browser):
    s = lib_served()
    try:
        page = lib_page(browser, s, edit=True)
        p = page.page
        sent = posts(p, "/rig")
        open_tab(p, "rig", "rigs")
        # Delete: at once, the file in the bin; Undo puts it back.
        key(p, "r:del:fuzz-lead").click()
        until(lambda: not rig_path(s, "fuzz-lead").exists())
        assert sent[-1] == ("rigs/fuzz-lead/delete", {})
        expect(line(p)).to_have_text("Deleted fuzz-lead")
        expect(p.locator('#desk-panel [data-rig="fuzz-lead"]')).to_have_count(0)
        expect(p.locator(".desk-undo")).to_have_attribute("title", re.compile(r"fuzz-lead"))
        p.locator(".desk-undo").click()
        until(lambda: rig_path(s, "fuzz-lead").exists())
        expect(key(p, "r:go:fuzz-lead")).to_have_text("Switch")
        # Save as: at once, a new rig of what plays, which is then the rig up.
        # (Its name and key under the row, opened by Save as…: RIGBOX, #257.)
        key(p, "r:open:saveas").click()
        field = p.locator('#desk-panel input[name="desk-save-as"]')
        field.fill("fresh")
        key(p, "r:saveas").click()
        until(lambda: rig_path(s, "fresh").exists())
        assert ("rig/save", {"name": "fresh"}) in sent
        expect(field).to_have_value("")
        expect(key(p, "r:go:fresh")).to_have_text(re.compile(r"Switch"))
        # Switch: the first press asks, the second switches.
        before = len(s.lifecycle.calls)
        go = key(p, "r:go:clean")
        go.click()
        expect(go).to_have_text("Switch?")
        expect(line(p)).to_have_text("Press Switch again to switch to clean")
        settled(p)
        assert len(s.lifecycle.calls) == before and not any(x[0] == "rig/switch" for x in sent)
        go.click()
        until(lambda: any(c[0] == "switch" for c in s.lifecycle.calls[before:]))
        assert ("rig/switch", {"config_name": "clean"}) in sent
        expect(key(p, "r:go:clean")).to_have_attribute("aria-disabled", "true")
        expect(p.locator(".desk-rig-name")).to_have_text("clean")
        # New rig: its form in the panel, closed again by its key.
        key(p, "r:newrig").click()
        expect(p.locator("#desk-panel .desk-newrig")).to_be_visible()
        expect(key(p, "r:newrig")).to_have_text("Close form")
        key(p, "r:newrig").click()
        expect(p.locator("#desk-panel .desk-newrig")).to_be_hidden()
        page.close()
    finally:
        s.__exit__(None, None, None)


def test_revert_acts_at_once_and_the_agents_question_over_unsaved_work_arms_its_key(browser):
    s = lib_served()
    try:
        page = lib_page(browser, s, edit=True)
        p = page.page
        sent = posts(p, "/revert")
        path = rig_path(s, "electric_board")
        status, answer = agent_client.ask(s.url, "POST", "/live/bypass", {"processor": "delay", "bypassed": True})
        assert status == 200 and answer["ok"], answer
        status, answer = agent_client.ask(s.url, "POST", "/rig/save", {})
        assert status == 200 and answer["ok"], answer
        saved = path.read_bytes()
        open_tab(p, "rig", "rigs")
        key(p, "r:open:revert").click()  # the saves, under the row (RIGBOX, #257)
        points = p.locator("#desk-panel [data-point]")
        expect(points.first).to_be_visible()
        commit = p.locator("#desk-panel [data-point]", has_text="Commit").first.locator(".desk-lib-key")
        expect(commit).to_have_text("Revert")
        commit.click()
        until(lambda: path.read_bytes() != saved)
        assert len(sent) == 1
        # Undo, once it holds the revert (pressed before, it held the save).
        expect(p.locator(".desk-undo")).to_have_attribute("title", "Undo revert electric_board")
        p.locator(".desk-undo").click()
        until(lambda: path.read_bytes() == saved)
        # Unsaved work: the agent asks, and the key asks it; a second press
        # drops it. (The Undo can still hold the agent once its file is back.)
        status, answer = asked_once_free(s, "/live/bypass", {"processor": "delay", "bypassed": False})
        assert status == 200 and answer["ok"], answer
        commit = p.locator("#desk-panel [data-point]", has_text="Commit").first.locator(".desk-lib-key")
        commit.click()
        expect(commit).to_have_text("Drop?")
        expect(commit).to_have_class(re.compile(r"\barmed\b"))
        assert path.read_bytes() == saved
        commit.click()
        until(lambda: path.read_bytes() != saved)
        assert sent[-1][1].get("discard") is True
        page.close()
    finally:
        s.__exit__(None, None, None)


def test_setlist_edits_new_and_delete_act_at_once_and_undo_takes_them_back(browser):
    s = lib_served()
    try:
        page = lib_page(browser, s, edit=True)
        p = page.page
        open_tab(p, "song", "setlists")
        # Down on song 1: the focus follows the song.
        key(p, "s:down:0").click()
        until(lambda: songs_of(s) == ["clean", "electric_board", "electric-delay"])
        expect(key(p, "s:down:1")).to_be_focused()
        expect(p.locator("#desk-panel .desk-lib-song .desk-lib-name")).to_have_text(["clean", "Opener", "electric-delay"])
        key(p, "s:up:2").click()
        until(lambda: songs_of(s) == ["clean", "electric-delay", "electric_board"])
        key(p, "s:rm:0").click()
        until(lambda: songs_of(s) == ["electric-delay", "electric_board"])
        # A song added: the rig chosen, at the end.
        rig = p.locator('#desk-panel select[name="desk-song-rig"]')
        expect(rig.locator('option[value="electric-delay"]')).to_have_text("electric-delay · song 1")
        rig.select_option("fuzz-lead")
        key(p, "s:add").click()
        until(lambda: songs_of(s) == ["electric-delay", "electric_board", "fuzz-lead"])
        # Each one Undo.
        for want in (["electric-delay", "electric_board"], ["clean", "electric-delay", "electric_board"],
                     ["clean", "electric_board", "electric-delay"], ["electric_board", "clean", "electric-delay"]):
            expect(p.locator(".desk-undo")).to_have_attribute("title", "Undo songs of friday")
            p.locator(".desk-undo").click()
            until(lambda: songs_of(s) == want)
            # The file is back before the agent lets go of the Undo; pressed
            # before the page has the answer, the next edit is refused busy.
            expect(p.locator(".desk-undo")).not_to_have_attribute("title", "Undoing…")
        # A new setlist, by its name; then deleted, and back by Undo.
        p.locator('#desk-panel input[name="desk-setlist-name"]').fill("saturday")
        key(p, "s:create").click()
        until(lambda: songs_of(s, "saturday") == [])
        pick = p.locator('#desk-panel select[name="desk-setlist"]')
        expect(pick).to_have_value("saturday")
        key(p, "s:delete").click()
        until(lambda: songs_of(s, "saturday") is None)
        # Undo holds the delete before it is pressed (it holds a step by its
        # number, and one press before the page has read the delete would
        # take back the step before: one run in twenty did, under load).
        expect(p.locator(".desk-undo")).to_have_attribute("title", "Undo delete setlist saturday")
        p.locator(".desk-undo").click()
        until(lambda: songs_of(s, "saturday") == [])
        page.close()
    finally:
        s.__exit__(None, None, None)


def test_create_pressed_straight_after_undo_waits_for_its_answer_and_is_never_refused(browser, monkeypatch):
    """#393: the agent puts an Undo's file back before it answers, and is
    busy until it does, so a setlist edit sent in that gap was refused
    ("Not created"). Here the agent is held, the Undo's file written, until
    the test lets it answer, and the page's /health is held as it was before
    the Undo (a page between two polls): meanwhile Create and the other
    setlist keys wait, saying why, and a press sends nothing and is never
    refused. Once the Undo has answered, the list it put back is read again
    before any key is live on it (the review of #410): held, Down says
    "Reading…" and sends nothing; read, one press of Down, then of Create,
    each goes."""
    from test_ui_desk_back import undo_held
    from test_ui_song_band import freeze_health

    s = lib_served()
    try:
        page = lib_page(browser, s, edit=True)
        p = page.page
        open_tab(p, "song", "setlists")
        key(p, "s:down:0").click()
        until(lambda: songs_of(s) == ["clean", "electric_board", "electric-delay"])
        p.locator('#desk-panel input[name="desk-setlist-name"]').fill("saturday")
        p.locator('#desk-panel select[name="desk-song-rig"]').select_option("fuzz-lead")
        create = key(p, "s:create")
        waiting = ("s:create", "s:add", "s:delete", "s:go:0", "s:down:0", "s:up:1", "s:rm:0")
        for k in waiting:
            expect(key(p, k)).not_to_have_attribute("aria-disabled", "true")
        expect(p.locator(".desk-undo")).to_have_attribute("title", "Undo songs of friday")
        sent = posts(p, "/setlists")
        songs_sent = posts(p, "/rig/setlist/")
        frozen = freeze_health(p)
        with undo_held(monkeypatch) as (written, release):
            p.locator(".desk-undo").click()
            assert written.wait(10), "the Undo never wrote the setlist back"
            assert songs_of(s) == ["electric_board", "clean", "electric-delay"]
            # The file is back and the agent is still busy with the Undo.
            status, answer = agent_client.ask(s.url, "POST", "/setlists/new", {"name": "probe"})
            assert status == 409 and answer.get("code") == "busy", (status, answer)
            wait = "Wait: the Undo is still under way."
            for k in waiting:
                expect(key(p, k)).to_have_attribute("aria-disabled", "true")
                expect(key(p, k)).to_have_attribute("title", re.compile(re.escape(wait)))
            create.click(force=True)
            key(p, "s:add").click(force=True)
            press(key(p, "s:go:0"))
            settled(p)
            assert sent == [] and songs_sent == [], (sent, songs_sent)
            expect(line(p)).not_to_have_text(re.compile("Not created"))
            # The setlist read again once the Undo answers, held.
            held, let_go = held_reads(p)
            release.set()
            expect(p.locator(".desk-undo")).not_to_have_attribute("title", "Undoing…")
        p.unroute(frozen)
        down = key(p, "s:down:0")
        expect(down).to_have_attribute("aria-disabled", "true")
        expect(down).to_have_attribute("title", re.compile(re.escape("Reading the setlist again: it may have changed since it was shown.")))
        press(down)
        expect(line(p)).to_have_text("Reading…")
        settled(p)
        assert sent == [], sent
        let_go()
        expect(down).not_to_have_attribute("aria-disabled", "true")
        expect(p.locator("#desk-panel .desk-lib-song .desk-lib-name")).to_have_text(["Opener", "clean", "electric-delay"])
        down.click()
        until(lambda: songs_of(s) == ["clean", "electric_board", "electric-delay"])
        settled(p)
        assert [x[0] for x in sent] == ["setlists/friday/songs"], sent
        expect(line(p)).not_to_have_text(re.compile("Changed elsewhere"))
        expect(create).not_to_have_attribute("aria-disabled", "true")
        create.click()
        until(lambda: songs_of(s, "saturday") == [])
        settled(p)
        assert [x[0] for x in sent] == ["setlists/friday/songs", "setlists/new"], sent
        expect(line(p)).not_to_have_text(re.compile("Not created"))
        page.close()
    finally:
        s.__exit__(None, None, None)


def test_a_setlist_key_waits_while_another_pages_undo_runs(browser, monkeypatch):
    """The review of #410: an Undo pressed on another page (tab A) holds the
    agent as this page's own does, and /health says so (`busy: "undo"`).
    Tab B's setlist keys wait for it, saying why, and a press sends
    nothing; once A's Undo has answered, B's Create goes."""
    from test_ui_desk_back import undo_held

    s = lib_served()
    try:
        a = lib_page(browser, s, edit=True)
        b = lib_page(browser, s, edit=True)
        pa, pb = a.page, b.page
        open_tab(pa, "song", "setlists")
        key(pa, "s:down:0").click()
        until(lambda: songs_of(s) == ["clean", "electric_board", "electric-delay"])
        open_tab(pb, "song", "setlists")
        pb.locator('#desk-panel input[name="desk-setlist-name"]').fill("saturday")
        create = key(pb, "s:create")
        expect(create).not_to_have_attribute("aria-disabled", "true")
        expect(pa.locator(".desk-undo")).to_have_attribute("title", "Undo songs of friday")
        sent = posts(pb, "/setlists")
        with undo_held(monkeypatch) as (written, release):
            pa.locator(".desk-undo").click()
            assert written.wait(10), "the Undo never wrote the setlist back"
            wait = "Wait: the Undo is still under way."
            for k in ("s:create", "s:delete", "s:down:0", "s:rm:0"):
                expect(key(pb, k)).to_have_attribute("aria-disabled", "true", timeout=10000)
                expect(key(pb, k)).to_have_attribute("title", re.compile(re.escape(wait)))
            create.click(force=True)
            settled(pb)
            assert sent == [], sent
            release.set()
            expect(pa.locator(".desk-undo")).not_to_have_attribute("title", "Undoing…")
        expect(create).not_to_have_attribute("aria-disabled", "true", timeout=10000)
        create.click()
        until(lambda: songs_of(s, "saturday") == [])
        settled(pb)
        assert [x[0] for x in sent] == ["setlists/new"], sent
        expect(line(pb)).not_to_have_text(re.compile("Not created"))
        a.close()
        b.close()
    finally:
        s.__exit__(None, None, None)


def test_a_plugin_added_from_the_library_at_the_place_chosen_and_undo_takes_it_out(browser):
    s = lib_served(library=fixture_library)
    try:
        page = lib_page(browser, s, edit=True)
        p = page.page
        sent = posts(p, "/live/add")
        open_tab(p, "add", "plugins")
        expect(p.locator("#desk-panel .desk-lib-target h3")).to_have_text("Add to board")
        place = p.locator('#desk-panel select[name="desk-add-place"]')
        expect(place.locator("option")).to_have_text(["At the start", "After overdrive", "After octave", "After delay"])
        expect(place).to_have_value("delay")
        place.select_option(label="After overdrive")
        add = p.locator(f'#desk-panel .desk-lib-plugin[data-uri="{MDA_DELAY}"] .desk-lib-key')
        expect(add).to_have_attribute("title", "Add MDA Delay to board after overdrive")
        add.click()
        until(lambda: len(sent) == 1)
        assert sent[0][1]["uri"] == MDA_DELAY and sent[0][1]["track"] == "board" and sent[0][1]["after"] == "overdrive"
        expect(line(p)).to_have_text(re.compile(r"^Added "))
        expect(p.locator(".desk-rack .desk-unit .desk-light")).to_have_count(4)
        # The search narrows the list in place.
        p.locator('#desk-panel input[name="desk-library-search"]').fill("thruzero")
        expect(p.locator("#desk-panel .desk-lib-plugin:visible .desk-lib-name")).to_have_text(["ThruZero"])
        expect(p.locator("#desk-panel .desk-lib-group:visible")).to_have_count(1)
        p.locator(".desk-undo").click()
        expect(p.locator(".desk-rack .desk-unit .desk-light")).to_have_count(3)
        page.close()
    finally:
        s.__exit__(None, None, None)


# --------------------------------------------------------------------------- #
# RUNGUARD: Plugins adds to the run it was opened on
# --------------------------------------------------------------------------- #

def plugin_add(p, uri=MDA_DELAY):
    return p.locator(f'#desk-panel .desk-lib-plugin[data-uri="{uri}"] .desk-lib-key')


def target_says(p):
    return p.locator("#desk-panel .desk-lib-target .desk-lib-says")


RESTARTED = "The rig restarted since Plugins was opened: close it and open it again to add to this run."


def changed_since(rig):
    return f"The rig changed since Plugins was opened (it is now {rig}): close it and open it again to add to this one."


def test_plugins_open_across_a_switch_adds_nothing_to_the_rig_switched_to(browser):
    """Opened on electric_board, the tab stays open through a switch to
    clean: it says the rig changed, its adds are off and a press sends
    nothing. Opened again, it adds to clean. On master it followed the rig
    up and added to clean at the place chosen before."""
    s = lib_served(library=fixture_library)
    try:
        page = lib_page(browser, s, edit=True)
        p = page.page
        sent = posts(p, "/live/add")
        open_tab(p, "add", "plugins")
        add = plugin_add(p)
        expect(add).to_have_attribute("title", "Add MDA Delay to board after delay")
        status, answer = agent_client.ask(s.url, "POST", "/rig/switch", {"config_name": "clean"})
        assert status == 200 and answer["ok"], answer
        expect(p.locator(".desk-rig-word")).to_have_text(re.compile(r"^Up "))
        expect(add).to_have_attribute("title", f"Add MDA Delay to board after delay\n{changed_since('clean')}")
        expect(add).to_have_attribute("aria-disabled", "true")
        expect(target_says(p)).to_have_text("Rig changed")
        expect(target_says(p)).to_have_attribute("title", changed_since("clean"))
        writes = len(s.rig.writes())
        press_held(p, add)
        expect(line(p)).to_have_text("Rig changed")
        settled(p)
        assert sent == [] and len(s.rig.writes()) == writes, "nothing added to clean"
        # Opened again, on clean: it adds there.
        p.locator('[data-opener="add"]').click()
        expect(panel(p)).to_be_hidden()
        open_tab(p, "add", "plugins")
        expect(add).to_have_attribute("title", "Add MDA Delay to board after delay")
        expect(target_says(p)).to_have_text("")
        add.click()
        until(lambda: len(sent) == 1)
        assert sent[0][1]["uri"] == MDA_DELAY and sent[0][1]["track"] == "board"
        expect(line(p)).to_have_text(re.compile(r"^Added "))
        page.close()
    finally:
        s.__exit__(None, None, None)


def test_plugins_open_through_a_restart_keeps_its_adds_off_for_the_new_run(browser):
    """Open while the rig restarts: off while it runs, and the rig that
    comes back is another run, so its adds stay off until it is opened
    again. On master the tab followed the new run up and added to it."""
    s = lib_served(library=fixture_library)
    try:
        page = lib_page(browser, s, edit=True)
        p = page.page
        sent = posts(p, "/live/add")
        open_tab(p, "add", "plugins")
        add = plugin_add(p)
        expect(add).not_to_have_attribute("aria-disabled", "true")
        s.lifecycle.delay = 2.0
        restart = threading.Thread(target=agent_client.ask, args=(s.url, "POST", "/rig/restart", {}))
        restart.start()
        try:
            expect(add).to_have_attribute("aria-disabled", "true")
        finally:
            restart.join(10)
        s.lifecycle.delay = 0.0
        expect(p.locator(".desk-rig-word")).to_have_text(re.compile(r"^Up "), timeout=8000)
        expect(target_says(p)).to_have_text("Rig changed")
        expect(target_says(p)).to_have_attribute("title", RESTARTED)
        expect(add).to_have_attribute("aria-disabled", "true")
        press_held(p, add)
        expect(line(p)).to_have_text("Rig changed")
        settled(p)
        assert sent == []
        p.locator('[data-opener="add"]').click()
        expect(panel(p)).to_be_hidden()
        open_tab(p, "add", "plugins")
        expect(add).not_to_have_attribute("aria-disabled", "true")
        add.click()
        until(lambda: len(sent) == 1)
        page.close()
    finally:
        s.__exit__(None, None, None)


def test_plugins_opened_with_no_rig_up_adds_to_the_first_run_that_comes_up(browser):
    """No rig, no run: a tab opened then takes the first run that comes up,
    and is not "Rig changed" for it."""
    s = lib_served(library=fixture_library)
    try:
        status, answer = agent_client.ask(s.url, "POST", "/rig/down", {})
        assert status == 200, answer
        page = Page(browser, s.url + "/#desk", width=1280, height=800)
        p = page.page
        p.evaluate("() => localStorage.setItem('sushi-rig.visualiser', JSON.stringify({ on: false }))")
        p.evaluate("() => localStorage.setItem('sushi-rig.locked', 'off')")
        p.reload()
        expect(p.locator(".desk-rig-word")).to_have_text("Off")
        sent = posts(p, "/live/add")
        open_tab(p, "add", "plugins")
        status, answer = agent_client.ask(s.url, "POST", "/rig/up", {"config_name": "electric_board"})
        assert status == 200, answer
        expect(p.locator(".desk-rig-word")).to_have_text(re.compile(r"^Up "))
        add = plugin_add(p)
        expect(add).to_have_attribute("title", "Add MDA Delay to board after delay")
        expect(target_says(p)).to_have_text("")
        add.click()
        until(lambda: len(sent) == 1)
        page.close()
    finally:
        s.__exit__(None, None, None)


PRESS_AS_THE_RIG_CHANGES = """(selector) => {
  // Each /health the page reads, kept as it comes: the poll's own answer is
  // known here before the page draws from it.
  const fetched = window.fetch;
  window.__pressed = null;
  window.fetch = async (...args) => {
    const r = await fetched(...args);
    if (String(args[0]).endsWith('/health')) window.__health = await r.clone().text();
    return r;
  };
  // The poll that first hears of clean: its event comes after it has the
  // new /health and before it draws. The key is pressed as it is drawn.
  document.addEventListener('sushi-rig:health', () => {
    let rig = {};
    try { rig = JSON.parse(window.__health || '{}').rig || {}; } catch (e) { return; }
    if (window.__pressed || rig.config_name !== 'clean' || !rig.running) return;
    const k = document.querySelector(selector);
    window.__pressed = {disabled: k.getAttribute('aria-disabled'), title: k.title};
    k.click();
  });
}"""


def test_an_add_pressed_as_the_rig_changes_is_refused_in_the_desks_words(browser):
    """The review of #314: the key drawn on electric_board, pressed in the
    moment between the poll hearing of a switch to clean and the tab drawn
    again. `addPlugin` refuses it, and nothing is added; it said so in the
    old drawer's words ("Not added: MDA Delay", "close this, and open it
    again from the chain"), and says it in the desk's now."""
    s = lib_served(library=fixture_library)
    try:
        page = lib_page(browser, s, edit=True)
        p = page.page
        sent = posts(p, "/live/add")
        open_tab(p, "add", "plugins")
        add = plugin_add(p)
        expect(add).to_have_attribute("title", "Add MDA Delay to board after delay")
        p.evaluate(PRESS_AS_THE_RIG_CHANGES, f'#desk-panel .desk-lib-plugin[data-uri="{MDA_DELAY}"] .desk-lib-key')
        writes = len(s.rig.writes())
        status, answer = agent_client.ask(s.url, "POST", "/rig/switch", {"config_name": "clean"})
        assert status == 200 and answer["ok"], answer
        p.wait_for_function("() => window.__pressed", timeout=10000)
        pressed = p.evaluate("() => window.__pressed")
        assert pressed == {"disabled": None, "title": "Add MDA Delay to board after delay"}, "pressed as drawn before"
        settled(p)
        assert sent == [] and len(s.rig.writes()) == writes, "nothing added to clean"
        # Said in the same draw as the switch, it is under "Switched" on the
        # line; Messages has both.
        tab(p, "messages").click()
        rows = p.locator("#desk-panel .desk-msg-row[data-msg]")
        refused = rows.filter(has=p.locator("strong", has_text=re.compile(r"^Rig changed$")))
        expect(refused).to_have_count(1)
        expect(refused.locator(".desk-msg-whole")).to_have_text("Open Plugins again")
        expect(rows.filter(has=p.locator("strong", has_text=re.compile(r"^Not added")))).to_have_count(0)
        page.close()
    finally:
        s.__exit__(None, None, None)


# --------------------------------------------------------------------------- #
# Nothing moves
# --------------------------------------------------------------------------- #

OPENERS = {"rig well": ".desk-rig-well", "song well": ".desk-song-well", "add": ".desk-rack-add", "rack count": ".desk-rack-count"}
PANEL = {"panel": "#desk-panel", "rigs tab": '.desk-panel-tab[data-tab="rigs"]',
         "setlists tab": '.desk-panel-tab[data-tab="setlists"]', "plugins tab": '.desk-panel-tab[data-tab="plugins"]',
         "close": "#desk-panel .desk-panel-close"}
RIG_KEYS = {f"{w} {n}": f'#desk-panel [data-key="r:{k}:{n}"]' for n in ("clean", "electric-delay", "electric_board")
            for w, k in (("go", "go"), ("delete", "del"))}
SONG_KEYS = {f"{w} {i}": f'#desk-panel [data-key="s:{k}:{i}"]' for i in (0, 1, 2)
             for w, k in (("go", "go"), ("up", "up"), ("down", "down"), ("remove", "rm"))}
SONG_PARTS = {f"name {i}": f'#desk-panel .desk-lib-song[data-index="{i}"] .desk-lib-name' for i in (0, 1, 2)}
SONG_PARTS.update({f"tag {i}": f'#desk-panel .desk-lib-song[data-index="{i}"] .desk-lib-tag' for i in (0, 1, 2)})


@pytest.mark.usefixtures("desk_skin")
def test_nothing_moves_through_play_an_armed_key_and_a_song_playing(browser):
    """REAL-RIG.md section 3 in the library: its tabs, openers and keys,
    where they were and the size they were, through Play, Switch armed and
    let go, Save as named; and in Setlists through Play, a song playing and
    a song played that switches rig, on its first press (Go never asks: the
    owner, 3 Dec 2026; this walk had "a song armed" until then), a Go
    refused "Changed elsewhere" and the list reopened, each read again with
    its rows held where they were (the review of #314), and the Add row.
    `assert_holds`, strict defaults."""
    s = lib_served()
    try:
        page = lib_page(browser, s, edit=True)
        p = page.page
        open_tab(p, "rig", "rigs")
        expect(key(p, "r:go:clean")).to_have_text("Switch")
        key(p, "r:open:saveas").click()  # Save as's name and key, under the row (RIGBOX, #257)
        expect(key(p, "r:saveas")).to_be_visible()

        def play(p):
            to_play(p)
            expect(key(p, "r:del:clean")).to_have_class(re.compile(r"\bheld\b"))

        def edit(p):
            to_edit(p)
            expect(key(p, "r:del:clean")).not_to_have_class(re.compile(r"\bheld\b"))

        def arm(p):
            key(p, "r:go:clean").click()
            expect(key(p, "r:go:clean")).to_have_text("Switch?")

        def let_go(p):
            p.keyboard.press("Escape")
            expect(key(p, "r:go:clean")).to_have_text("Switch")

        def named(p):
            p.locator('#desk-panel input[name="desk-save-as"]').fill("fresh")
            expect(key(p, "r:saveas")).to_have_attribute("aria-label", "Save electric_board as fresh")

        def unnamed(p):
            p.locator('#desk-panel input[name="desk-save-as"]').fill("")
            expect(key(p, "r:saveas")).to_have_attribute("aria-label", "Save electric_board as a new rig")

        rigs = {**OPENERS, **PANEL, **RIG_KEYS, "new rig": '#desk-panel [data-key="r:newrig"]',
                "save as": '#desk-panel [data-key="r:saveas"]', "name": '#desk-panel input[name="desk-save-as"]'}
        assert_holds(p, rigs, {"Play": (play, edit), "Switch armed": (arm, let_go), "Save as named": (named, unnamed)})

        tab(p, "setlists").click()
        expect(key(p, "s:go:1")).to_have_text("Go")

        def switched(p):
            key(p, "s:go:1").click()
            until(lambda: s.save.state.get("setlist") == {"name": "friday", "song": 1})
            until(lambda: s.save.state["config_name"] == "clean")
            expect(p.locator(".desk-rig-name")).to_have_text("clean")
            expect(p.locator(".desk-rig-word")).to_have_text(re.compile(r"^Up\b"))
            expect(p.locator('#desk-panel .desk-lib-song[data-index="1"] .desk-lib-tag')).to_have_text("Now")
            expect(key(p, "s:go:1")).to_have_text("Go")

        def switched_back(p):
            key(p, "s:go:0").click()
            until(lambda: s.save.state["config_name"] == "electric_board")
            expect(p.locator(".desk-rig-name")).to_have_text("electric_board")
            expect(p.locator(".desk-rig-word")).to_have_text(re.compile(r"^Up\b"))
            left(p)

        def playing(p):
            key(p, "s:go:0").click()
            until(lambda: s.save.state.get("setlist") == {"name": "friday", "song": 0})
            expect(p.locator('#desk-panel .desk-lib-song[data-index="0"] .desk-lib-tag')).to_have_text("Now")
            expect(key(p, "s:leave")).not_to_have_attribute("aria-disabled", "true")

        def left(p):
            key(p, "s:leave").click()
            until(lambda: "setlist" not in s.save.state)
            expect(p.locator('#desk-panel .desk-lib-song[data-index="0"] .desk-lib-tag')).to_have_text("")

        def songs_play(p):
            to_play(p)
            expect(key(p, "s:up:1")).to_have_class(re.compile(r"\bheld\b"))

        def songs_edit(p):
            to_edit(p)
            expect(key(p, "s:up:1")).not_to_have_class(re.compile(r"\bheld\b"))

        # Read again (the review of #314): its rows stay where they were,
        # held, after a refusal "Changed elsewhere" and on an open.
        reads = {}

        def changed(p):
            frozen_health(p)
            reads["held"], reads["let_go"] = held_reads(p)
            status, answer = agent_client.ask(s.url, "POST", "/rig/setlist/play", {"setlist": "friday", "song": 0})
            assert status == 200, answer
            key(p, "s:go:1").click()
            expect(line(p)).to_have_text(re.compile(r"^Changed elsewhere"))
            songs_held(p, ["Opener", "clean", "electric-delay"])

        def caught_up(p):
            reads["let_go"]()
            p.unroute_all(behavior="wait")
            expect(p.locator('#desk-panel .desk-lib-song[data-index="0"] .desk-lib-tag')).to_have_text("Now")
            status, answer = agent_client.ask(s.url, "POST", "/rig/setlist/leave", {})
            assert status == 200, answer
            expect(p.locator('#desk-panel .desk-lib-song[data-index="0"] .desk-lib-tag')).to_have_text("")
            expect(key(p, "s:go:1")).not_to_have_attribute("aria-disabled", "true")

        def reopened(p):
            reads["held"], reads["let_go"] = held_reads(p)
            well = p.locator('[data-opener="song"]')
            well.click()
            expect(panel(p)).to_be_hidden()
            well.click()
            expect(panel(p)).to_be_visible()
            pumped_until(p, lambda: reads["held"])
            songs_held(p, ["Opener", "clean", "electric-delay"])

        def read_again(p):
            reads["let_go"]()
            p.unroute_all(behavior="wait")
            expect(key(p, "s:go:1")).not_to_have_attribute("aria-disabled", "true")

        setlists = {**OPENERS, **PANEL, **SONG_KEYS, **SONG_PARTS, "setlist": '#desk-panel select[name="desk-setlist"]',
                    "leave": '#desk-panel [data-key="s:leave"]', "delete setlist": '#desk-panel [data-key="s:delete"]',
                    "add's rig": '#desk-panel select[name="desk-song-rig"]',
                    "add's place": '#desk-panel select[name="desk-song-place"]', "add": '#desk-panel [data-key="s:add"]'}
        assert_holds(p, setlists, {"Play": (songs_play, songs_edit), "Song playing": (playing, left),
                                   "Song switching rig": (switched, switched_back),
                                   "Changed elsewhere": (changed, caught_up), "Reopened": (reopened, read_again)})
        page.close()
    finally:
        s.__exit__(None, None, None)


# --------------------------------------------------------------------------- #
# The review of #304
# --------------------------------------------------------------------------- #

SATURDAY = """\
kind: setlist
schema_version: 1
songs:
- rig: electric_board
- rig: clean
"""


def test_closing_wins_over_play_and_go_on_another_setlist_never_asks(blank):
    """#304's 5 and 2b, the decisions: an opener on its tab shown closes it
    in Play too. Go on a song of a setlist other than the one playing never
    asks, on the rig up or another (the owner's, 3 Dec 2026): its title says
    which setlist is playing and that this one plays instead, and what it
    switches. (This test asserted "Switch?" on a song on another rig until
    then, and "Change?" before that.)"""
    got = rigjs(blank, """
      const shown = {kind: 'library', name: 'plugins', from: 'add'};
      const rows = R.setlistRows([{rig: 'electric_board', name: 'Opener'}, {rig: 'clean'}]);
      const k = (i, o) => R.deskSongKeys(rows[i], {setlist: 'friday', count: 2, running: 'electric_board',
        playing: {name: 'saturday', song: 0}, ...o}).go;
      return {
        addOpen: R.deskOpener('add', {locked: true, open: shown}),
        addOther: R.deskOpener('add', {locked: true, open: {...shown, name: 'rigs'}}),
        same: [k(0, {locked: true}), k(0, {})], both: [k(1, {locked: true}), k(1, {})],
        words: Object.keys(R.DESK_ARM_WORDS),
      };
    """)
    assert got["addOpen"]["held"] is None and got["addOpen"]["open"] is True
    assert got["addOpen"]["title"] == "Add a plugin to the open chain.\nOpen: press to close."
    assert got["addOther"]["held"]["text"] == "Edit first"
    for go in got["same"]:
        assert (go["label"], go["asks"], go["armKey"], go["held"], go["off"]) == ("Go", None, None, None, None)
        assert go["title"] == ("Play friday from song 1, Opener, on electric_board, the rig up now: nothing switches. "
                               "saturday is playing: this plays friday instead. Not an Undo step.")
    for go in got["both"]:
        assert (go["label"], go["asks"], go["armKey"], go["held"], go["off"]) == ("Go", None, None, None, None)
        assert go["title"] == ("Play friday from song 2, clean, on clean: switches rig from electric_board. "
                               "saturday is playing: this plays friday instead. Not an Undo step.")
    # The words a key arms with: Switch's stays; Go's "Change?" is gone.
    assert got["words"] == ["sure", "restart", "discard", "midi", "switch"]


def test_tab_from_the_librarys_end_leaves_the_rack_and_reaches_nothing_under_it(browser):
    """#304's 1: the library covers the rack's whole frame, so every unit,
    its More, Remove and pedal keys too, is out of the keyboard's way while
    it shows; Tab from its last control goes on past the rack, and Enter
    there removes nothing."""
    from test_ui_desk_keys import calls

    s = lib_served(library=fixture_library)
    try:
        page = lib_page(browser, s, edit=True)
        p = page.page
        sent = calls(p)
        expect(p.locator(".desk-unit .desk-light")).to_have_count(3)
        open_tab(p, "add", "plugins")
        units = p.locator(".desk-rack .desk-unit")
        assert units.count() == 8
        for i in range(8):
            expect(units.nth(i)).to_have_attribute("inert", "")
        last = p.locator("#desk-panel .desk-lib-plugin .desk-lib-key").last
        last.focus()
        p.keyboard.press("Tab")
        assert p.evaluate("() => !document.activeElement.closest('.desk-rack') && document.activeElement !== document.body")
        p.keyboard.press("Enter")
        settled(p)
        assert sent == []
        p.locator("#desk-panel .desk-panel-close").click()
        expect(panel(p)).to_be_hidden()
        for i in range(8):
            expect(units.nth(i)).not_to_have_attribute("inert", "")
        page.close()
    finally:
        s.__exit__(None, None, None)


def test_the_song_plate_opens_the_setlist_playing_and_go_on_another_plays_it_at_once(browser):
    """#304's 2: friday was looked at; saturday starts from another page (or
    a pedal). The Song plate opens on saturday. Friday picked by hand: its
    song 2, on clean, plays friday and switches rig at the first press (the
    owner's, 3 Dec 2026: Go never asks; this test asserted "Switch?" there
    until then)."""
    s = lib_served()
    try:
        (s.save.root / "config" / "setlists" / "saturday.yaml").write_text(SATURDAY)
        page = lib_page(browser, s)
        p = page.page
        sent = posts(p, "/rig/setlist/")
        song_well = p.locator('[data-opener="song"]')
        song_well.click()
        pick = p.locator('#desk-panel select[name="desk-setlist"]')
        expect(pick).to_have_value("friday")
        expect(key(p, "s:go:2")).to_be_visible()
        song_well.click()
        expect(panel(p)).to_be_hidden()
        status, answer = agent_client.ask(s.url, "POST", "/rig/setlist/play", {"setlist": "saturday", "song": 0})
        assert status == 200 and answer["ok"], answer
        expect(p.locator(".desk-song-count")).to_have_text("1 / 2 · saturday")
        song_well.click()
        expect(pick).to_have_value("saturday")
        expect(p.locator('#desk-panel .desk-lib-song[data-index="0"] .desk-lib-tag')).to_have_text("Now")
        # Friday picked by hand: each Go says saturday is playing.
        pick.select_option("friday")
        expect(key(p, "s:go:2")).to_be_visible()
        expect(key(p, "s:go:0")).to_have_attribute("title", re.compile(r"saturday is playing: this plays friday instead"))
        second = key(p, "s:go:1")
        expect(second).to_have_attribute("title", "Play friday from song 2, clean, on clean: switches rig from "
                                          "electric_board. saturday is playing: this plays friday instead. Not an Undo step.")
        # Its song 2, on clean: the first press plays friday, and the rig switches.
        second.click()
        until(lambda: s.save.state.get("setlist") == {"name": "friday", "song": 1})
        assert sent == [("rig/setlist/play", {"setlist": "friday", "song": 1,
                                              "base": {"songs": FRIDAY_SONGS, "playing": "saturday"}})]
        until(lambda: s.save.state["config_name"] == "clean")
        expect(second).to_have_text("Go")
        expect(p.locator(".desk-song-count")).to_have_text("2 / 3 · friday")
        page.close()
    finally:
        s.__exit__(None, None, None)


def test_a_revert_question_asked_while_another_tab_shows_is_said_and_kept(browser):
    """#304's 3: Revert pressed over unsaved work, the Setlists tab opened
    before the agent answers: the line says "Not reverted", the question in
    its title; back on Rigs the key asks it, and its press drops the work."""
    s = lib_served()
    try:
        page = lib_page(browser, s, edit=True)
        p = page.page
        path = rig_path(s, "electric_board")
        status, answer = agent_client.ask(s.url, "POST", "/live/bypass", {"processor": "delay", "bypassed": True})
        assert status == 200 and answer["ok"], answer
        status, answer = agent_client.ask(s.url, "POST", "/rig/save", {})
        assert status == 200 and answer["ok"], answer
        status, answer = agent_client.ask(s.url, "POST", "/live/bypass", {"processor": "delay", "bypassed": False})
        assert status == 200 and answer["ok"], answer
        saved = path.read_bytes()
        # The save made "from another page" said on the line first (the
        # bypasses are not), so nothing the setup did is left to say over
        # what the test asserts there.
        expect(line(p)).to_have_text("Saved")
        expect(p.locator(".desk-msg")).to_have_attribute("title", re.compile(r"Not from this page"))
        open_tab(p, "rig", "rigs")
        key(p, "r:open:revert").click()  # the saves, under the row (RIGBOX, #257)
        commit = p.locator("#desk-panel [data-point]", has_text="Commit").first.locator(".desk-lib-key")
        expect(commit).to_have_text("Revert")
        held = []
        p.route("**/revert", lambda route: held.append(route))
        commit.click()
        tab(p, "setlists").click()
        expect(panel(p)).to_have_attribute("aria-label", "Setlists")
        pumped_until(p, lambda: len(held) == 1)
        held[0].continue_()
        expect(line(p)).to_have_text("Not reverted")
        expect(p.locator(".desk-msg")).to_have_attribute("title", re.compile(r"Unsaved changes: press Revert again"))
        assert path.read_bytes() == saved
        p.unroute_all(behavior="wait")
        tab(p, "rigs").click()
        commit = p.locator("#desk-panel [data-point]", has_text="Commit").first.locator(".desk-lib-key")
        expect(commit).to_have_text("Drop?")
        commit.click()
        until(lambda: path.read_bytes() != saved)
        page.close()
    finally:
        s.__exit__(None, None, None)


def test_new_rig_followed_with_a_revert_question_kept_arms_its_key_with_no_draw_inside_another(browser):
    """The review of #318 (N3): a revert question kept for the Rigs tab
    (the panel closed before the agent answered), then `#new-rig` followed
    within the arming's time. The address opens the Rigs tab inside a draw,
    and its question arms the key: drawn once that draw ends, never by a
    draw begun inside it, and the key asks it."""
    s = lib_served()
    try:
        page = lib_page(browser, s, edit=True)
        p = page.page
        path = rig_path(s, "electric_board")
        status, answer = agent_client.ask(s.url, "POST", "/live/bypass", {"processor": "delay", "bypassed": True})
        assert status == 200 and answer["ok"], answer
        status, answer = agent_client.ask(s.url, "POST", "/rig/save", {})
        assert status == 200 and answer["ok"], answer
        status, answer = agent_client.ask(s.url, "POST", "/live/bypass", {"processor": "delay", "bypassed": False})
        assert status == 200 and answer["ok"], answer
        saved = path.read_bytes()
        expect(line(p)).to_have_text("Saved")
        open_tab(p, "rig", "rigs")
        key(p, "r:open:revert").click()  # the saves, under the row (RIGBOX, #257)
        commit = p.locator("#desk-panel [data-point]", has_text="Commit").first.locator(".desk-lib-key")
        expect(commit).to_have_text("Revert")
        held = []
        p.route("**/revert", lambda route: held.append(route))
        commit.click()
        p.locator(".desk-panel-close").click()
        expect(panel(p)).to_be_hidden()
        pumped_until(p, lambda: len(held) == 1)
        held[0].continue_()
        expect(line(p)).to_have_text("Not reverted")
        p.unroute_all(behavior="wait")
        assert p.evaluate("() => window.sushiRigNestedRenders()") == 0
        p.evaluate("() => { location.hash = '#new-rig'; }")
        expect(panel(p)).to_have_attribute("aria-label", "Rigs")
        commit = p.locator("#desk-panel [data-point]", has_text="Commit").first.locator(".desk-lib-key")
        expect(commit).to_have_text("Drop?")
        expect(p.locator("#desk-panel .desk-newrig")).to_be_visible()
        assert p.evaluate("() => window.sushiRigNestedRenders()") == 0, "a draw ran inside another"
        assert path.read_bytes() == saved
        page.close()
    finally:
        s.__exit__(None, None, None)


def test_an_opener_closing_the_library_gives_the_focus_back_to_itself(browser):
    """#304's 4: opened from the Rig plate, moved to Setlists by its tab,
    closed by the Song plate: the focus is on the Song plate."""
    s = lib_served()
    try:
        page = lib_page(browser, s)
        p = page.page
        p.locator('[data-opener="rig"]').click()
        tab(p, "setlists").click()
        song_well = p.locator('[data-opener="song"]')
        expect(song_well).to_have_attribute("aria-expanded", "true")
        song_well.click()
        expect(panel(p)).to_be_hidden()
        expect(song_well).to_be_focused()
        page.close()
    finally:
        s.__exit__(None, None, None)


def test_add_closes_its_plugins_in_play_and_is_held_again_once_closed(browser):
    """#304's 5: Plugins opened in Edit stays open as Play comes on, its Adds
    held; the rack's Add, on its tab, is not held and closes it; closed, it
    is held again."""
    s = lib_served(library=fixture_library)
    try:
        page = lib_page(browser, s, edit=True)
        p = page.page
        add = p.locator('[data-opener="add"]')
        open_tab(p, "add", "plugins")
        to_play(p)
        expect(panel(p)).to_have_attribute("aria-label", "Plugins")
        plugin = p.locator(f'#desk-panel .desk-lib-plugin[data-uri="{MDA_DELAY}"] .desk-lib-key')
        expect(plugin).to_have_class(re.compile(r"\bheld\b"))
        expect(add).to_have_attribute("aria-expanded", "true")
        expect(add).not_to_have_attribute("aria-disabled", "true")
        expect(add).to_have_attribute("title", re.compile(r"Open: press to close\.$"))
        add.click()
        expect(panel(p)).to_be_hidden()
        expect(add).to_be_focused()
        expect(add).to_have_attribute("aria-disabled", "true")
        expect(add).to_have_attribute("aria-expanded", "false")
        page.close()
    finally:
        s.__exit__(None, None, None)


def test_the_desks_revert_list_reads_the_running_rig_whatever_the_rack_left_open(browser):
    """#304's 6: a Revert list read for electric_board (the old rack's
    Revert… left open, until the switch; now the desk's own list, opened and
    closed), the rig switched to clean: the desk's Revert list is clean's,
    read, not "Reading…" for ever."""
    s = lib_served()
    try:
        page = lib_page(browser, s, edit=True)
        p = page.page
        open_tab(p, "rig", "rigs")
        expect(p.locator("#desk-panel .desk-lib-revert")).to_have_text(re.compile(r"Commit|No saves yet"), timeout=10000)
        p.locator(".desk-panel-close").click()
        expect(p.locator("#desk-panel")).to_be_hidden()
        status, answer = agent_client.ask(s.url, "POST", "/rig/switch", {"config_name": "clean"})
        assert status == 200 and answer["ok"], answer
        until(lambda: s.save.state["config_name"] == "clean")
        expect(p.locator(".desk-rig-name")).to_have_text("clean")
        open_tab(p, "rig", "rigs")
        expect(p.locator("#desk-panel .desk-lib-revert")).to_have_text(re.compile(r"Commit|No saves yet"), timeout=10000)
        page.close()
    finally:
        s.__exit__(None, None, None)


def test_a_row_and_the_focus_on_it_are_kept_as_its_words_and_the_song_playing_change(browser):
    """#304's 7 (7bce1e7): a row is rebuilt only when what is listed
    changes. A rig's channels read after the tab opened, and a song becoming
    the one playing, change its words in place: the same key, the focus
    still on it."""
    s = lib_served()
    try:
        page = lib_page(browser, s, edit=True)
        p = page.page
        held, released = [], []

        def hold(route):
            if released:
                route.continue_()
            else:
                held.append(route)

        p.route("**/rigs/*/channels", hold)
        p.reload()
        expect(p.locator(".desk-rig-word")).to_have_text(re.compile(r"^Up "))
        open_tab(p, "rig", "rigs")
        word = p.locator('#desk-panel [data-rig="clean"] .desk-lib-word')
        expect(key(p, "r:go:clean")).to_have_text("Switch")
        expect(word).to_have_text("")
        key(p, "r:go:clean").evaluate("(el) => { el.dataset.kept = 'yes'; el.focus(); }")
        pumped_until(p, lambda: any(r.request.url.endswith("/rigs/clean/channels") for r in held))
        released.append(True)
        for route in held:
            route.continue_()
        p.unroute_all(behavior="wait")
        expect(word).to_have_text("2 channels")
        expect(key(p, "r:go:clean")).to_have_attribute("data-kept", "yes")
        expect(key(p, "r:go:clean")).to_be_focused()
        # A song becoming the one playing, from another page.
        tab(p, "setlists").click()
        down = key(p, "s:down:1")
        down.evaluate("(el) => { el.dataset.kept = 'yes'; el.focus(); }")
        status, answer = agent_client.ask(s.url, "POST", "/rig/setlist/play", {"setlist": "friday", "song": 0})
        assert status == 200 and answer["ok"], answer
        expect(p.locator('#desk-panel .desk-lib-song[data-index="0"] .desk-lib-tag')).to_have_text("Now")
        expect(down).to_have_attribute("data-kept", "yes")
        expect(down).to_be_focused()
        page.close()
    finally:
        s.__exit__(None, None, None)


def test_an_undo_that_fails_after_its_file_is_back_reads_the_setlist_before_its_keys_are_live(browser):
    """The re-review of #410: an Undo whose answer is a failure that may
    have landed (504: the agent put the file back, then its answer did not
    come) left the setlist's keys live on the list from before it, where an
    edit is refused "Changed elsewhere". The setlist is read again first,
    as after an Undo done: held, Down says "Reading…" and sends nothing;
    read, the list is the one put back, and Down goes."""
    s = lib_served()
    try:
        page = lib_page(browser, s, edit=True)
        p = page.page
        open_tab(p, "song", "setlists")
        key(p, "s:down:0").click()
        until(lambda: songs_of(s) == ["clean", "electric_board", "electric-delay"])
        expect(p.locator(".desk-undo")).to_have_attribute("title", "Undo songs of friday")
        sent = posts(p, "/setlists")

        def lost(route):
            # The agent does the Undo; its answer never reaches the page.
            route.fetch()
            route.fulfill(status=504, json={"ok": False, "reason": "the agent timed out (test)"})

        p.route("**/undo", lambda route: lost(route) if route.request.method == "POST" else route.fallback())
        held, let_go = held_reads(p)
        p.locator(".desk-undo").click()
        until(lambda: songs_of(s) == ["electric_board", "clean", "electric-delay"])
        down = key(p, "s:down:0")
        expect(down).to_have_attribute("aria-disabled", "true")
        expect(down).to_have_attribute("title", re.compile(re.escape(
            "Reading the setlist again: it may have changed since it was shown.")))
        press(down)
        expect(line(p)).to_have_text("Reading…")
        settled(p)
        assert sent == [], sent
        let_go()
        expect(p.locator("#desk-panel .desk-lib-song .desk-lib-name")).to_have_text(["Opener", "clean", "electric-delay"])
        expect(down).not_to_have_attribute("aria-disabled", "true")
        down.click()
        until(lambda: songs_of(s) == ["clean", "electric_board", "electric-delay"])
        settled(p)
        assert [x[0] for x in sent] == ["setlists/friday/songs"], sent
        expect(line(p)).not_to_have_text(re.compile("Changed elsewhere"))
        page.close()
    finally:
        s.__exit__(None, None, None)


# --------------------------------------------------------------------------- #
# Every key's whole label (the review of #510)
# --------------------------------------------------------------------------- #

# Each key drawn under `root`: its data-key (else its aria-label, else its
# classes), its words, the width they need and the width they have, and its
# height.
DRAWN_KEYS = """(root) => [...document.querySelectorAll(root)]
  .filter((b) => b.getClientRects().length && getComputedStyle(b).visibility !== 'hidden')
  .map((b) => ({ key: b.dataset.key || b.getAttribute('aria-label') || b.className, words: b.textContent.trim(),
    needs: b.scrollWidth, has: b.clientWidth, tall: b.getBoundingClientRect().height }))"""
PANEL_KEYS = "#desk-panel button, #desk-panel a.desk-key"
ARMED = "button.armed"
SIZES = {"laptop": (1280, 800), "phone": (390, 844)}
# The other tabs, as each opens, and a key each of their items draws.
OTHER_TABS = {"setlists": '[data-key^="s:go:"]', "plugins": '[data-key^="p:add:"]', "takes": ".desk-stem-save",
              "pedals": '[data-key="p:drop:c"]', "messages": '[data-key^="m:clr:"], [data-key^="m:dis:"]',
              "help": ".desk-help-link"}


def cut_keys(p, state, root=PANEL_KEYS):
    """Each key whose words are cut ("Set up inputs …" for "Set up inputs
    and devices…"), or that is under a hand's least target (24 px, #503)."""
    keys = p.evaluate(DRAWN_KEYS, root)
    assert keys, f"{state}: no keys drawn"
    return [f"{state}: {k['key']} {k['words']!r} needs {k['needs']} px, has {k['has']}" for k in keys
            if k["needs"] > k["has"]] + [f"{state}: {k['key']} {k['words']!r} {k['tall']:.1f} px tall"
                                        for k in keys if k["tall"] < 24 - 0.01]


def armed_cut(p, press, state):
    """`press` pressed once, armed (its words "Sure?", "Switch?", "Drop?" or
    "Restart?"), what is cut then; then Escape, which lets an armed key go
    and leaves the panel as it was, so nothing it arms for is done."""
    press.click()
    expect(p.locator(ARMED)).to_have_count(1)
    cut = cut_keys(p, f"{state}, armed {p.locator(ARMED).inner_text()!r}", ARMED)
    shown = panel(p).is_visible()
    p.keyboard.press("Escape")
    expect(p.locator(ARMED)).to_have_count(0)
    assert panel(p).is_visible() == shown, f"{state}: Escape on the armed key {'closed' if shown else 'opened'} the panel"
    return cut


def label_served():
    """lib_served's rigs and setlist, and what the other tabs list: the
    plugin library (`fixture_library`), so Plugins has its Adds; the pedals
    with an old MIDI line (test_ui_desk_tabs.py's STALE), so Pedals has a
    Drop; and the takes folder, for a take whose stems each have a Save."""
    s = Served(save=True, record=True, pedals=True, library=fixture_library, rig_file=STALE)
    s.__enter__()
    checked_out(s)
    s.agent.take_clock = lambda: TAKE_DAY
    s.recorder.takes.mkdir(parents=True, exist_ok=True)
    return s


def label_page(browser, s, size):
    """`#desk` over `s` at `size`, in Edit."""
    width, height = SIZES[size]
    page = Page(browser, s.url + "/#desk", width=width, height=height)
    p = page.page
    p.evaluate("() => { localStorage.setItem('sushi-rig.visualiser', JSON.stringify({ on: false }));"
               " localStorage.setItem('sushi-rig.locked', 'off'); }")
    p.reload()
    expect(p.locator(".desk-rig-word")).to_have_text(re.compile(r"^Up "))
    return page


@pytest.mark.usefixtures("desk_skin")
@pytest.mark.parametrize("size", SIZES)
def test_every_key_on_the_rigs_tab_and_the_others_shows_its_whole_label(browser, size):
    """The Rigs tab's Set up key read "Set up inputs …": its 120 px
    (`.desk-lib-wide`) held 118 of the 199 its words need, and the guides and
    pickup day tell the user to press "Set up inputs and devices…". On a
    phone, Help's "Switching rigs" needed 111 px of its 108 (drawn whole
    only by spilling into the key's sides). Each key drawn shows all its
    words and none is under 24 px tall, at a laptop's size and a phone's, in
    Rack and Glass: on the Rigs tab, shut and with New rig, Save as… and
    Revert… each open; on each other tab, with an item of each to list (a
    setlist's songs, the plugins, a take's stems, a pedal's old line, a
    problem); in the More panels of a plugin and of each channel; and armed:
    a rig's Switch, a channel's Remove, a Revert over unsaved work, and the
    Rig plate's Stop. The amp's panel, and its Load armed ("Restart?"), are
    the next test's. Not measured: Setlists' own forms, `select`s, and the
    keys that arm only after a refusal (a channel's Load and With amp, whose
    first press loads, and Reload)."""
    s = label_served()
    try:
        page = label_page(browser, s, size)
        p = page.page
        assert agent_client.ask(s.url, "POST", "/record/start", {})[0] == 200
        expect(p.locator(".desk-rec-state")).to_have_text(re.compile(r"^Recording"))
        assert agent_client.ask(s.url, "POST", "/record/stop")[0] == 200
        crash_the_recorder(s)
        open_tab(p, "rig", "rigs")
        expect(key(p, "r:setup")).to_have_text("Set up inputs and devices…")
        expect(panel(p).locator(".desk-lib-item[data-rig]")).to_have_count(4)
        cut = cut_keys(p, "Rigs")
        for opener, part in (("r:newrig", "#desk-rig-new"), ("r:open:saveas", "#desk-rig-saveas"),
                             ("r:open:revert", "#desk-rig-revert")):
            key(p, opener).click()
            expect(panel(p).locator(part)).to_be_visible()
            cut += cut_keys(p, f"Rigs, {opener} open")
            key(p, opener).click()
            expect(panel(p).locator(part)).to_be_hidden()
        cut += armed_cut(p, key(p, "r:go:clean"), "Rigs")
        for name, item in OTHER_TABS.items():
            tab(p, name).click()
            expect(tab(p, name)).to_have_attribute("aria-selected", "true")
            expect(panel(p).locator(item).first).to_be_visible()
            cut += cut_keys(p, name)
        # The More panels: a plugin's, then each channel's.
        p.keyboard.press("Escape")
        expect(panel(p)).to_be_hidden()
        p.locator('button[aria-label="All of overdrive\'s controls"]').click()
        expect(panel(p).locator(".knobs").first).to_be_visible()
        cut += cut_keys(p, "overdrive's More")
        for channel in ("board", "vocal"):
            p.keyboard.press("Escape")
            expect(panel(p)).to_be_hidden()
            p.locator(f'button[aria-label="{channel}: input, order, load, remove"]').click()
            expect(panel(p).locator(".desk-chan")).to_be_visible()
            cut += cut_keys(p, f"{channel}'s More")
        cut += armed_cut(p, panel(p).locator('button[aria-label="Remove vocal"]'), "vocal's More")
        # Revert over unsaved work ("Drop?"), and the Rig plate's Stop.
        p.keyboard.press("Escape")
        expect(panel(p)).to_be_hidden()
        dial = p.locator('.desk-dial[aria-label="overdrive Drive"]')
        dial.focus()
        p.keyboard.press("ArrowUp")
        expect(p.locator(".desk-save")).to_have_class(re.compile(r"\blit\b"))
        open_tab(p, "rig", "rigs")
        key(p, "r:open:revert").click()
        cut += armed_cut(p, panel(p).locator('[data-key^="r:rev:"]').first, "Revert…")
        p.keyboard.press("Escape")
        cut += armed_cut(p, p.locator(".desk-power"), "the Rig plate")
        assert cut == []
        page.close()
    finally:
        s.__exit__(None, None, None)


@pytest.mark.usefixtures("desk_skin")
@pytest.mark.parametrize("size", SIZES)
def test_the_amps_more_panel_shows_each_keys_whole_label_and_its_load_armed(browser, size):
    """The amp's More panel (`Served(amp=True)`: the stand-in has an amp or a
    rig file, not both): each key shows all its words and is at least 24 px
    tall, and so is its Load armed ("Restart?") once another model is
    picked: at a laptop's size and a phone's, in Rack and Glass."""
    with Served(amp=True) as s:
        page = label_page(browser, s, size)
        p = page.page
        p.locator("button.desk-amp-more").click()
        expect(panel(p).locator(".desk-amp-bar")).to_be_visible()
        cut = cut_keys(p, "the amp's More")
        panel(p).locator('select[name="desk-amp-model"]').select_option("Edge.nam")
        cut += armed_cut(p, panel(p).locator('button[aria-label^="Load "]'), "the amp's More")
        assert cut == []
        page.close()
