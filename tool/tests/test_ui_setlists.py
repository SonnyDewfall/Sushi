"""The setlist panel and the Library's Rigs tab (#224, part 3).

Two layers, as test_ui.py has them: rig.js's decisions imported into a bare
page, then the rack driven in Chromium against a real agent over the fake of
`ui_fake.py` with a checkout in a temporary folder (`Served(save=True)`): the
agent's real setlist routes, song routes, Undo and rig bin read and write
real files there (`config/setlists/`, `config/rigs/`), and its state file is
the fake's, in memory, which a song change writes as the real switch does
(`UiSave.keep_setlist`).

What stands in for what. The rigs beside the fake's own (`electric_board`,
the running rig) are `ui_fake.RIG_FILE` under other names: a setlist only
names them, so what is in them is nothing here but their channels' names. A
switch to another rig is `UiLifecycle.switch_held`'s, live. "A drag" is
Playwright's mouse (pointer events, as a mouse's are); "a phone" is a
viewport 390 px wide, where a tap is a click: no real touch screen, and no
touch drag, which the page does not offer from the Library (Add and Place
are the touch path). Nothing here is the rig machine, a pedal or a live
Sushi.
"""

from __future__ import annotations

import re
import time

import pytest
import yaml

pytest.importorskip("aiohttp")

from test_ui import Page, blank, browser, expect, rigjs  # noqa: E402,F401
from ui_fake import RIG_FILE, Served  # noqa: E402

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


@pytest.fixture
def served():
    with Served(save=True) as s:
        rigs = s.save.root / "config" / "rigs"
        for name in OTHER_RIGS:
            (rigs / f"{name}.yaml").write_text(RIG_FILE)
        lists = s.save.root / "config" / "setlists"
        lists.mkdir(parents=True)
        (lists / "friday.yaml").write_text(FRIDAY)
        yield s


def until(check, timeout=8.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if check():
            return
        time.sleep(0.05)
    assert check()


def songs_of(served, name="friday"):
    path = served.save.root / "config" / "setlists" / f"{name}.yaml"
    return [s["rig"] for s in yaml.safe_load(path.read_text())["songs"]] if path.exists() else None


def open_page(browser, served, locked=False, width=1280, height=900, side="setlists"):
    page = Page(browser, served.url + "/#rack", width=width, height=height)
    p = page.page
    p.evaluate(f"localStorage.setItem('sushi-rig.locked', '{'on' if locked else 'off'}');"
               f"localStorage.setItem('sushi-rig.column', '{side}')")
    p.reload()
    p.wait_for_selector(".unit")
    return page


def panel(p):
    return p.locator(".setlist-panel")


def rows(p):
    return panel(p).locator(".song-row")


def names(p):
    return panel(p).locator(".song-row .song-name")


def undo_button(p):
    return p.locator("button.undo")


def said(p):
    return p.locator(".activity .setlist-said")


def drag(p, source, to_x, to_y):
    """A mouse drag, pointer events as a mouse sends them: pressed on
    `source`'s middle, moved past the threshold, then on to (to_x, to_y) in
    steps, and released there."""
    expect(source).to_be_visible()
    box = source.bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    p.mouse.move(x, y)
    p.mouse.down()
    p.mouse.move(x + 8, y + 8, steps=2)
    p.mouse.move(to_x, to_y, steps=12)
    p.mouse.up()


def between(p, index):
    """A point just above the middle of row `index` (from 0): the gap before it."""
    box = rows(p).nth(index).bounding_box()
    return box["x"] + box["width"] / 2, box["y"] + 4


# --------------------------------------------------------------------------- #
# The decisions, pure (rig.js)
# --------------------------------------------------------------------------- #

def test_an_edit_is_the_whole_list_and_the_playing_song_follows_it(blank):
    out = rigjs(blank, """
      const s = ['a', 'b', 'c', 'd'].map((rig) => ({rig, name: null, title: rig}));
      const e = (edit, cur = null) => { const d = R.setlistEdit(s, edit, cur);
        return d && {rigs: d.songs.map((x) => x.rig), at: d.at, title: d.title, said: d.said, current: d.current}; };
      return {
        add: e({op: 'add', rig: 'x', at: 1}, 2), addEnd: e({op: 'add', rig: 'b', at: 99}), addAfter: e({op: 'add', rig: 'x', at: 3}, 2),
        rmBefore: e({op: 'remove', index: 0}, 2), rmCurrent: e({op: 'remove', index: 2}, 2), rmAfter: e({op: 'remove', index: 3}, 2),
        rmLast: e({op: 'remove', index: 3}, 3),
        rmOnly: R.setlistEdit([{rig: 'a'}], {op: 'remove', index: 0}, 0).current,
        up: e({op: 'move', from: 3, to: 2}, 2), down: e({op: 'move', from: 0, to: 1}),
        dragCurrent: e({op: 'move', from: 2, to: 0, how: 'drag'}, 2), dragPast: e({op: 'move', from: 0, to: 3, how: 'drag'}, 2),
        same: e({op: 'move', from: 1, to: 1}), bad: e({op: 'remove', index: 7}),
        call: R.setlistSongsCall('fri day', [{rig: 'a', name: 'Opener', title: 'Opener'}, {rig: 'b', name: null}], 1),
        callNone: R.setlistSongsCall('f', [], null),
        callBase: R.setlistSongsCall('f', [{rig: 'b'}], 0, {songs: [{rig: 'a', name: 'Opener'}, {rig: 'b', name: null}], current: 1}),
        callBaseIdle: R.setlistSongsCall('f', [{rig: 'b'}], null, {songs: [], current: null}).json.base,
        changed: R.setlistRefused('Not moved', {ok: false, status: 409, code: 'changed', reason: 'friday has changed since'}),
      };""")
    assert out["add"] == {"rigs": ["a", "x", "b", "c", "d"], "at": 1, "title": "Added", "said": "song 2", "current": 3}
    assert out["addEnd"]["rigs"] == ["a", "b", "c", "d", "b"] and out["addEnd"]["said"] == "song 5", "a rig may repeat"
    assert out["addEnd"]["current"] is None, "not playing: no song is sent"
    assert out["addAfter"]["current"] == 2
    assert out["rmBefore"]["current"] == 1 and out["rmAfter"]["current"] == 2
    # #224's part 3 review: the current song removed, the song that followed
    # it is current, at its place, sent as the agent's own rule has it.
    assert out["rmCurrent"]["current"] == 2 and out["rmCurrent"]["rigs"] == ["a", "b", "d"]
    assert out["rmLast"]["current"] == 2, "none followed: the last song"
    assert out["rmOnly"] is None, "no songs left: none is current"
    assert out["rmCurrent"]["title"] == "Removed" and out["rmCurrent"]["said"] == "song 3"
    assert out["up"] == {"rigs": ["a", "b", "d", "c"], "at": 2, "title": "Moved up", "said": "song 3", "current": 3}
    assert out["down"]["title"] == "Moved down" and out["down"]["rigs"] == ["b", "a", "c", "d"]
    assert out["dragCurrent"] == {"rigs": ["c", "a", "b", "d"], "at": 0, "title": "Moved", "said": "song 1", "current": 0}
    assert out["dragPast"]["rigs"] == ["b", "c", "d", "a"] and out["dragPast"]["current"] == 1
    assert out["same"] is None and out["bad"] is None
    assert out["call"] == {"path": "/setlists/fri%20day/songs",
                           "json": {"songs": [{"rig": "a", "name": "Opener"}, {"rig": "b"}], "song": 1}}
    assert out["callNone"] == {"path": "/setlists/f/songs", "json": {"songs": []}}
    # What the edit was made on, for the agent to refuse it if that changed.
    assert out["callBase"]["json"] == {"songs": [{"rig": "b"}], "song": 0,
                                       "base": {"songs": [{"rig": "a", "name": "Opener"}, {"rig": "b"}], "song": 1}}
    assert out["callBaseIdle"] == {"songs": [], "song": None}
    assert out["changed"] == {"ok": False, "title": "Changed elsewhere", "said": "Read again",
                              "detail": "Not moved: friday has changed since"}


def test_the_gap_place_and_the_rigs_shelf(blank):
    out = rigjs(blank, """
      const songs = [{rig: 'a', title: 'Opener'}, {rig: 'b', title: 'b'}, {rig: 'a', title: 'a'}];
      const rigs = {ok: true, body: {rigs: ['a', 'b', 'c']}};
      const byRig = {a: {ok: true, body: {channels: [{name: 'board', input: 'guitar-in', width: 'mono', plugins: ['drive', 'delay']},
                                                    {name: 'vocal', input: 'vocal-in', width: 'mono', plugins: []}]}},
                     b: {ok: false, reason: 'not YAML'}};
      return {
        gaps: [R.gapAt([10, 30, 50], 0), R.gapAt([10, 30, 50], 29), R.gapAt([10, 30, 50], 31), R.gapAt([10, 30, 50], 99), R.gapAt([], 5)],
        places: R.placeChoices(songs), empty: R.placeChoices([]),
        index: [R.placeIndex('end', 3), R.placeIndex('1', 3), R.placeIndex('9', 3), R.placeIndex(null, 2)],
        after: [R.placeAfterAdd('end', 1), R.placeAfterAdd('1', 1), R.placeAfterAdd('3', 3)],
        kept: [R.placeKept('2', 3), R.placeKept('3', 3), R.placeKept('end', 0)],
        shelf: R.rigShelf(rigs, byRig, songs, {rig: 'b', at: 1}),
        match: [R.rigMatch('electric-delay', 'DEL elec'), R.rigMatch('clean', 'del')],
      };""")
    assert out["gaps"] == [0, 1, 2, 3, 0]
    assert [c["label"] for c in out["places"]] == ["At the start", "After 1 · Opener", "After 2 · b", "At the end"]
    assert [c["value"] for c in out["places"]] == ["0", "1", "2", "end"]
    assert out["empty"] == [{"value": "end", "label": "At the end"}]
    assert out["index"] == [3, 1, 3, 2]
    assert out["after"] == ["end", "2", "4"], "the next Add follows the song just added"
    assert out["kept"] == ["2", "end", "end"]
    a, b, c = out["shelf"]
    assert (a["count"], a["note"], a["just"]) == ("2 channels", "in ×2", False)
    assert a["title"] == "board (guitar-in, mono): drive, delay\nvocal (vocal-in, mono): no plugins", "the detail is on hover"
    assert a["noteTitle"] == "In the setlist as songs 1, 3"
    assert (b["count"], b["note"], b["just"]) == ("Unreadable", "song 2", True)
    assert (c["count"], c["note"]) == ("", "")
    assert out["match"] == [True, False]


def test_play_leave_and_go_and_what_the_lock_holds(blank):
    out = rigjs(blank, """
      const rows = R.setlistRows([{rig: 'a', title: 'Opener', name: 'Opener', missing: false},
                                  {rig: 'gone', title: 'gone', name: null, missing: true},
                                  {rig: 'c', title: 'c', name: null, missing: false}], 2);
      const acts = (o) => R.setlistActs({name: 'friday', rows, running: true, ...o});
      return {
        rows,
        idle: acts({playing: null}), chosen: acts({playing: null, chosen: 2}), missing: acts({playing: null, chosen: 1}),
        down: acts({playing: null, running: false}), empty: R.setlistActs({name: 'f', rows: [], running: true, playing: null}),
        other: acts({playing: {name: 'saturday', song: 0}}),
        here: acts({playing: {name: 'friday', song: 2, rig: 'c'}, chosen: 0}),
        hereSame: acts({playing: {name: 'friday', song: 2, rig: 'c'}, chosen: 2}),
        busy: acts({playing: null, pending: true}).play.disabled,
        locked: R.lockRefusal(true, 'setlist'), unlocked: R.lockRefusal(false, 'setlist'),
        blocked: [R.setlistEditBlocked({locked: true}), R.setlistEditBlocked({})],
        names: [R.checkSetlistName(''), R.checkSetlistName('Friday'), R.checkSetlistName('friday', ['friday']),
                R.checkSetlistName('saturday-crown', ['friday'])],
        deleted: R.deletedOutcome('clean', {ok: true, body: {file: 'config/rigs/clean.yaml', binned: {file: 'x', entry: 'e'},
                                                             setlists: ['friday', 'saturday']}}),
        alone: R.deletedOutcome('clean', {ok: true, body: {file: 'f', binned: {file: 'x', entry: 'e'}, setlists: []}}).inSetlists,
      };""")
    assert [r["missing"] for r in out["rows"]] == [False, True, False]
    assert out["rows"][2]["current"] is True and "C skips this song" in out["rows"][1]["why"]
    assert out["idle"]["play"]["disabled"] is False and out["idle"]["play"]["song"] is None
    assert out["idle"]["play"]["title"].startswith("Play friday from song 1, Opener: switches to a")
    assert out["chosen"]["play"]["song"] == 2 and "from song 3, c" in out["chosen"]["play"]["title"]
    assert out["missing"]["play"]["disabled"] is True and "is missing" in out["missing"]["play"]["title"]
    assert out["down"]["play"]["disabled"] is True and "Start a rig first" in out["down"]["play"]["title"]
    assert out["empty"]["play"]["disabled"] is True
    assert "It leaves saturday." in out["other"]["play"]["title"]
    assert out["here"]["play"] is None and out["here"]["leave"]["label"] == "Leave"
    assert "C goes back to stepping through every rig" in out["here"]["leave"]["title"]
    assert out["here"]["go"]["song"] == 0 and out["here"]["go"]["label"] == "Go"
    assert out["hereSame"]["go"] is None, "no Go to the song already playing"
    assert out["busy"] is True
    assert out["locked"].startswith("Locked: editing a setlist") and out["unlocked"] is None
    assert out["blocked"][0] == out["locked"] and out["blocked"][1] is None
    assert out["names"][0].startswith("Name the setlist") and "lowercase" in out["names"][1]
    assert "already exists" in out["names"][2] and out["names"][3] is None
    assert out["deleted"]["setlists"] == ["friday", "saturday"]
    assert out["deleted"]["inSetlists"]["said"] == "In 2 setlists"
    assert "friday, saturday each keep their song on clean" in out["deleted"]["inSetlists"]["detail"]
    assert out["alone"] is None


# --------------------------------------------------------------------------- #
# The rack, in the browser
# --------------------------------------------------------------------------- #

def test_the_rig_column_switches_to_setlists_and_shows_the_songs(browser, served):
    page = open_page(browser, served, side="rigs")
    p = page.page
    switch = p.locator(".column-switch")
    expect(switch.get_by_role("button", name="Rigs", exact=True)).to_have_attribute("aria-pressed", "true")
    expect(p.locator(".rig-box")).to_be_visible()
    expect(panel(p)).to_be_hidden()
    switch.get_by_role("button", name="Setlists", exact=True).click()
    expect(panel(p)).to_be_visible()
    expect(p.locator(".rig-box")).to_be_hidden()
    expect(panel(p).locator("select.setlist-pick")).to_have_value("friday")
    expect(names(p)).to_have_text(["Opener", "clean", "electric-delay"])
    expect(rows(p).locator(".song-n")).to_have_text(["1", "2", "3"])
    expect(names(p).first).to_have_attribute("title", re.compile("^Song 1: electric_board"))
    # Kept in this browser, as the open tab is.
    p.reload()
    p.wait_for_selector(".unit")
    expect(panel(p)).to_be_visible()
    page.close()


def test_a_new_setlist_needs_just_a_name_and_undo_removes_it(browser, served):
    page = open_page(browser, served)
    p = page.page
    panel(p).get_by_role("button", name="New setlist…").click()
    name = panel(p).get_by_role("textbox", name="Name")
    expect(name).to_be_focused()
    create = panel(p).get_by_role("button", name="Create")
    name.fill("Bad Name")
    expect(create).to_be_disabled()
    expect(panel(p).locator(".setlist-hint")).to_have_class(re.compile("refused"))
    name.fill("friday")
    expect(create).to_be_disabled()
    name.fill("saturday-crown")
    expect(panel(p).locator(".setlist-hint")).to_have_text("config/setlists/saturday-crown.yaml · new")
    create.click()
    expect(said(p).locator("strong")).to_have_text("New setlist")
    expect(panel(p).locator("select.setlist-pick")).to_have_value("saturday-crown")
    assert songs_of(served, "saturday-crown") == []
    expect(panel(p).locator(".setlist-none")).to_have_text("No songs yet")
    expect(undo_button(p)).to_have_attribute("title", "Undo new setlist saturday-crown")
    undo_button(p).click()
    expect(p.locator(".activity .undo-said strong")).to_have_text("Undone: new setlist saturday-crown")
    until(lambda: songs_of(served, "saturday-crown") is None)
    expect(panel(p).locator("select.setlist-pick")).to_have_value("friday")
    page.close()


def test_a_rig_dragged_from_the_library_lands_in_the_gap_and_undo_takes_it_out(browser, served):
    page = open_page(browser, served, width=1440, height=900)
    p = page.page
    expect(names(p)).to_have_count(3)
    panel(p).get_by_role("button", name="Add rigs…").click()
    sheet = p.locator(".drawer-sheet")
    expect(sheet.get_by_role("tab", name="Rigs")).to_have_attribute("aria-selected", "true")
    expect(sheet.locator(".drawer-where")).to_have_text("Add to friday")
    expect(p.locator(".drawer")).to_have_class(re.compile("docked"))
    # Docked: the rig column stays in reach beside it.
    assert p.evaluate("() => !document.querySelector('.side').closest('[inert]')")
    fuzz = sheet.locator('.lib-rig[data-rig="fuzz-lead"]')
    expect(fuzz.locator(".lib-count")).to_have_text("2 channels")
    expect(fuzz.locator(".lib-rig-who")).to_have_attribute("title", re.compile(r"^board \(guitar-in, mono\): overdrive"))
    expect(sheet.locator('.lib-rig[data-rig="clean"] .lib-in')).to_have_text("in")
    # The gap opens between songs 1 and 2 while it moves, then it is dropped.
    box = fuzz.locator(".lib-rig-who").bounding_box()
    x, y = box["x"] + 20, box["y"] + box["height"] / 2
    p.mouse.move(x, y)
    p.mouse.down()
    p.mouse.move(x + 10, y, steps=2)
    tx, ty = between(p, 1)
    p.mouse.move(tx, ty, steps=12)
    expect(panel(p).locator(".song-gap")).to_have_text("2 fuzz-lead")
    p.mouse.up()
    until(lambda: songs_of(served) == ["electric_board", "fuzz-lead", "clean", "electric-delay"])
    expect(names(p)).to_have_text(["Opener", "fuzz-lead", "clean", "electric-delay"])
    expect(panel(p).locator(".song-gap")).to_have_count(0)
    expect(said(p).locator(".what")).to_have_text("fuzz-lead")
    expect(said(p).locator("strong")).to_have_text("Added")
    expect(said(p).locator(".said")).to_have_text("song 2")
    expect(sheet.locator('.lib-rig[data-rig="fuzz-lead"] .lib-in')).to_have_text("song 2")
    expect(undo_button(p)).to_have_attribute("title", "Undo songs of friday")
    undo_button(p).click()
    until(lambda: songs_of(served) == ["electric_board", "clean", "electric-delay"])
    expect(names(p)).to_have_text(["Opener", "clean", "electric-delay"])
    page.close()


def test_a_drag_let_go_away_from_the_setlist_adds_nothing(browser, served):
    page = open_page(browser, served, width=1440, height=900)
    p = page.page
    panel(p).get_by_role("button", name="Add rigs…").click()
    fuzz = p.locator('.lib-rig[data-rig="fuzz-lead"] .lib-rig-who')
    # Its channels read: the list is drawn as it will stay.
    expect(fuzz.locator(".lib-count")).to_have_text("2 channels")
    drag(p, fuzz, 200, 300)
    expect(panel(p).locator(".song-gap")).to_have_count(0)
    time.sleep(0.3)
    assert songs_of(served) == ["electric_board", "clean", "electric-delay"]
    expect(names(p)).to_have_count(3)
    page.close()


def test_songs_reorder_by_grip_and_by_arrows_and_go_by_cross_each_one_undo(browser, served):
    page = open_page(browser, served)
    p = page.page
    expect(names(p)).to_have_count(3)
    # The grip: song 3 dragged to the top.
    tx, ty = between(p, 0)
    drag(p, rows(p).nth(2).locator(".song-grip"), tx, ty)
    until(lambda: songs_of(served) == ["electric-delay", "electric_board", "clean"])
    expect(names(p)).to_have_text(["electric-delay", "Opener", "clean"])
    expect(said(p).locator("strong")).to_have_text("Moved")
    # ↓ twice on the same song: the focus follows it.
    down = panel(p).get_by_role("button", name="Move song 1 down")
    down.click()
    until(lambda: songs_of(served) == ["electric_board", "electric-delay", "clean"])
    expect(panel(p).get_by_role("button", name="Move song 2 down")).to_be_focused()
    expect(said(p).locator("strong")).to_have_text("Moved down")
    expect(said(p).locator(".said")).to_have_text("song 2")
    panel(p).get_by_role("button", name="Move song 3 up").click()
    until(lambda: songs_of(served) == ["electric_board", "clean", "electric-delay"])
    expect(panel(p).get_by_role("button", name="Move song 1 up")).to_be_disabled()
    # ×: song 2 out.
    panel(p).get_by_role("button", name="Remove song 2, clean").click()
    until(lambda: songs_of(served) == ["electric_board", "electric-delay"])
    expect(said(p).locator("strong")).to_have_text("Removed")
    # Each was one step: three Undos put back the two moves and the remove.
    for want in (["electric_board", "clean", "electric-delay"], ["electric_board", "electric-delay", "clean"],
                 ["electric-delay", "electric_board", "clean"]):
        expect(undo_button(p)).to_have_attribute("title", "Undo songs of friday")
        undo_button(p).click()
        until(lambda: songs_of(served) == want)
    expect(names(p)).to_have_text(["electric-delay", "Opener", "clean"])
    page.close()


def test_on_a_phone_a_rig_goes_in_by_add_at_the_place_chosen(browser, served):
    page = open_page(browser, served, width=390, height=844)
    p = page.page
    panel(p).get_by_role("button", name="Add rigs…").click()
    sheet = p.locator(".drawer-sheet")
    expect(p.locator(".drawer")).not_to_have_class(re.compile("docked"))
    expect(sheet.get_by_role("tab", name="Rigs")).to_have_attribute("aria-selected", "true")
    place = sheet.get_by_role("combobox", name="Place")
    expect(place.locator("option")).to_have_text(["At the start", "After 1 · Opener", "After 2 · clean", "At the end"])
    expect(place).to_have_value("end")
    place.select_option(label="After 1 · Opener")
    sheet.get_by_role("button", name="Add fuzz-lead").click()
    until(lambda: songs_of(served) == ["electric_board", "fuzz-lead", "clean", "electric-delay"])
    # The next Add follows the song just added.
    expect(place).to_have_value("2")
    expect(place.locator("option:checked")).to_have_text("After 2 · fuzz-lead")
    expect(sheet.locator('.lib-rig[data-rig="fuzz-lead"] .lib-in')).to_have_text("song 2")
    expect(said(p).locator("strong")).to_have_text("Added")
    expect(said(p).locator(".said")).to_have_text("song 2")
    # A song may repeat a rig.
    sheet.get_by_role("button", name="Add clean").click()
    until(lambda: songs_of(served) == ["electric_board", "fuzz-lead", "clean", "clean", "electric-delay"])
    expect(sheet.locator('.lib-rig[data-rig="clean"] .lib-in')).to_have_text("song 3")
    sheet.get_by_role("button", name="Close the library").click()
    expect(names(p)).to_have_text(["Opener", "fuzz-lead", "clean", "clean", "electric-delay"])
    page.close()


def test_play_from_the_song_chosen_then_leave_keeps_the_rig_and_neither_is_an_undo_step(browser, served):
    page = open_page(browser, served)
    p = page.page
    expect(names(p)).to_have_count(3)
    before = undo_button(p).get_attribute("title")
    names(p).nth(1).click()
    expect(names(p).nth(1)).to_have_attribute("aria-pressed", "true")
    play = panel(p).locator("button.setlist-play")
    expect(play).to_have_attribute("title", re.compile("^Play friday from song 2, clean: switches to clean"))
    play.click()
    until(lambda: served.save.state.get("setlist") == {"name": "friday", "song": 1})
    assert served.save.state["config_name"] == "clean"
    expect(rows(p).nth(1)).to_have_class(re.compile("current"))
    expect(rows(p).nth(1).locator(".song-tag")).to_have_text("now")
    expect(panel(p).locator(".setlist-tag")).to_have_text("playing")
    expect(said(p).locator("strong")).to_have_text("Playing")
    expect(said(p).locator(".said")).to_have_text("song 2")
    # Go to another song while it plays.
    names(p).nth(0).click()
    panel(p).locator("button.setlist-go").click()
    until(lambda: served.save.state.get("setlist") == {"name": "friday", "song": 0})
    assert served.save.state["config_name"] == "electric_board"
    expect(rows(p).nth(0)).to_have_class(re.compile("current"))
    # Leave: the rig that is up stays, and the setlist is no longer followed.
    leave = panel(p).locator("button.setlist-leave")
    expect(leave).to_have_attribute("title", re.compile("C goes back to stepping through every rig"))
    leave.click()
    until(lambda: "setlist" not in served.save.state)
    assert served.save.state["config_name"] == "electric_board"
    expect(said(p).locator("strong")).to_have_text("Left")
    expect(panel(p).locator("button.setlist-play")).to_be_visible()
    expect(rows(p).locator(".song-tag")).to_have_count(0)
    expect(undo_button(p)).to_have_attribute("title", before)
    page.close()


def test_the_playing_setlist_edited_unlocked_keeps_its_song_current(browser, served):
    served.save.keep_setlist(("friday", 1))
    page = open_page(browser, served)
    p = page.page
    expect(rows(p).nth(1)).to_have_class(re.compile("current"))
    panel(p).get_by_role("button", name="Move song 2 up").click()
    until(lambda: songs_of(served) == ["clean", "electric_board", "electric-delay"])
    until(lambda: served.save.state.get("setlist") == {"name": "friday", "song": 0})
    expect(rows(p).nth(0)).to_have_class(re.compile("current"))
    # Undone: the list and the current song are put back, with no switch.
    undo_button(p).click()
    until(lambda: songs_of(served) == ["electric_board", "clean", "electric-delay"])
    until(lambda: served.save.state.get("setlist") == {"name": "friday", "song": 1})
    expect(rows(p).nth(1)).to_have_class(re.compile("current"))
    # The playing setlist is not deleted: Leave it first.
    panel(p).get_by_role("button", name="More…").click()
    expect(panel(p).get_by_role("button", name="Delete friday")).to_be_disabled()
    page.close()


def test_locked_no_edit_is_offered_but_play_is(browser, served):
    page = open_page(browser, served, locked=True)
    p = page.page
    expect(names(p)).to_have_count(3)
    for button in (panel(p).get_by_role("button", name="Move song 2 up"), panel(p).get_by_role("button", name="Remove song 2, clean"),
                   panel(p).get_by_role("button", name="New setlist…")):
        expect(button).to_be_disabled()
        expect(button).to_have_attribute("title", re.compile("^Locked: editing a setlist"))
    expect(rows(p).first.locator(".song-grip")).to_have_class(re.compile("off"))
    # A grip pressed and moved while locked moves nothing.
    tx, ty = between(p, 0)
    drag(p, rows(p).nth(2).locator(".song-grip"), tx, ty)
    expect(panel(p).locator(".song-gap")).to_have_count(0)
    # The Library's rigs can be looked through, and not added.
    panel(p).get_by_role("button", name="Add rigs…").click()
    sheet = p.locator(".drawer-sheet")
    expect(sheet.get_by_role("button", name="Add fuzz-lead")).to_be_disabled()
    expect(sheet.locator(".drawer-why")).to_have_text(re.compile("^Locked"))
    sheet.get_by_role("button", name="Close the library").click()
    assert songs_of(served) == ["electric_board", "clean", "electric-delay"]
    # Play is not an edit: allowed locked, as the rack's picker switches.
    play = panel(p).locator("button.setlist-play")
    expect(play).to_be_enabled()
    play.click()
    until(lambda: served.save.state.get("setlist") == {"name": "friday", "song": 0})
    page.close()


def test_a_setlist_edits_undo_is_held_while_locked(browser, served):
    page = open_page(browser, served)
    p = page.page
    panel(p).get_by_role("button", name="Move song 3 up").click()
    until(lambda: songs_of(served) == ["electric_board", "electric-delay", "clean"])
    expect(undo_button(p)).to_be_enabled()
    lock = p.locator("button.lock")
    lock.click()
    expect(lock).to_have_text("Locked")
    expect(undo_button(p)).to_be_disabled()
    expect(undo_button(p)).to_have_attribute("title", "Locked: songs of friday")
    page.close()


def test_a_deleted_rig_is_missing_from_the_setlist_and_its_delete_names_the_setlists(browser, served):
    page = open_page(browser, served, side="rigs")
    p = page.page
    p.locator('.rig-row[data-rig="clean"]').get_by_role("button", name="Delete clean", exact=True).click()
    note = p.locator(".activity .rig-in-setlists")
    expect(note.locator("strong")).to_have_text("Deleted clean")
    expect(note.locator(".said")).to_have_text("In friday")
    expect(note).to_have_attribute("title", re.compile("^friday keeps its song on clean, shown as missing"))
    p.locator(".column-switch").get_by_role("button", name="Setlists", exact=True).click()
    expect(rows(p).nth(1)).to_have_class(re.compile("missing"))
    expect(rows(p).nth(1).locator(".song-tag")).to_have_text("missing")
    expect(panel(p).locator("select.setlist-pick option")).to_have_text(["friday · 1 missing"])
    # Not Play from a missing song.
    names(p).nth(1).click()
    expect(panel(p).locator("button.setlist-play")).to_be_disabled()
    expect(panel(p).locator("button.setlist-play")).to_have_attribute("title", re.compile("is missing"))
    # The rig back by Undo: the song is there again.
    undo_button(p).click()
    expect(rows(p).nth(1)).not_to_have_class(re.compile("missing"))
    page.close()


def test_a_setlist_is_deleted_from_more_and_undo_brings_it_back(browser, served):
    lists = served.save.root / "config" / "setlists"
    (lists / "saturday.yaml").write_text(FRIDAY)
    page = open_page(browser, served)
    p = page.page
    panel(p).locator("select.setlist-pick").select_option("saturday")
    expect(names(p)).to_have_count(3)
    panel(p).get_by_role("button", name="More…").click()
    panel(p).get_by_role("button", name="Delete saturday").click()
    until(lambda: not (lists / "saturday.yaml").exists())
    expect(said(p).locator("strong")).to_have_text("Deleted")
    expect(panel(p).locator("select.setlist-pick")).to_have_value("friday")
    expect(undo_button(p)).to_have_attribute("title", "Undo delete setlist saturday")
    undo_button(p).click()
    until(lambda: (lists / "saturday.yaml").exists())
    expect(panel(p).locator("select.setlist-pick option")).to_have_count(2)
    page.close()


def test_the_library_from_a_chain_has_its_plugins_and_a_rigs_tab_beside_them(browser, served):
    page = open_page(browser, served, side="rigs")
    p = page.page
    p.get_by_role("button", name="Add after overdrive…", exact=True).click()
    sheet = p.locator(".drawer-sheet")
    plugins, rigs = sheet.get_by_role("tab", name="Plugins"), sheet.get_by_role("tab", name="Rigs")
    expect(plugins).to_have_attribute("aria-selected", "true")
    expect(sheet.locator(".drawer-where")).to_have_text("Add after overdrive on board")
    expect(sheet.get_by_role("searchbox", name="Search the library")).to_be_visible()
    rigs.click()
    expect(rigs).to_have_attribute("aria-selected", "true")
    expect(rigs).to_be_focused()
    expect(sheet.locator(".lib-rig")).to_have_count(4)
    expect(sheet.locator(".rig-group h3")).to_have_text("RIGS · 4")
    # The setlist it adds to is shown beside it.
    expect(panel(p)).to_be_visible()
    expect(sheet.locator(".drawer-where")).to_have_text("Add to friday")
    search = sheet.get_by_role("searchbox", name="Search the rigs")
    search.fill("ELEC")
    expect(sheet.locator(".lib-rig:visible")).to_have_count(2)
    search.fill("nothing like it")
    expect(sheet.locator(".lib-nothing")).to_be_visible()
    plugins.click()
    expect(sheet.locator(".drawer-where")).to_have_text("Add after overdrive on board")
    p.keyboard.press("Escape")
    expect(sheet).to_be_hidden()
    expect(p.get_by_role("button", name="Add after overdrive…", exact=True)).to_be_focused()
    page.close()


# --------------------------------------------------------------------------- #
# #224's part 3 review
# --------------------------------------------------------------------------- #

class Hold:
    """Every GET of `glob` held unanswered until `release`d: the page's read
    of the setlists stays what it was, as between two polls. A held route is
    seen only while Playwright is called (`pump`), never in a bare sleep.
    `answered`: the agent is asked at once and its answer held back, so what
    comes when released is what it said then (a read in flight across a
    change); otherwise the request itself waits."""

    def __init__(self, p, glob, answered=False):
        self.p, self.held, self.on, self.answered = p, [], True, answered
        p.route(glob, self._route)

    def _route(self, route):
        if self.on and route.request.method == "GET":
            self.held.append((route, route.fetch() if self.answered else None))
        else:
            route.continue_()

    def pump(self, ms=50):
        self.p.wait_for_timeout(ms)

    def release(self, count=None):
        """The first `count` held answered now, or every one and no more held."""
        if count is None:
            self.on = False
        take = self.held[:count] if count is not None else list(self.held)
        del self.held[:len(take)]
        for route, answer in take:
            if answer is None:
                route.continue_()
            else:
                route.fulfill(response=answer)


ORIGINAL = ["electric_board", "clean", "electric-delay"]


def test_an_edit_right_after_an_undo_is_refused_not_made_on_the_list_undone(browser, served):
    page = open_page(browser, served)
    p = page.page
    expect(names(p)).to_have_count(3)
    panel(p).get_by_role("button", name="Move song 3 up").click()
    until(lambda: songs_of(served) == ["electric_board", "electric-delay", "clean"])
    expect(names(p)).to_have_text(["Opener", "electric-delay", "clean"])
    held = Hold(p, "**/setlists/friday")
    undo_button(p).click()
    until(lambda: songs_of(served) == ORIGINAL)
    expect(p.locator(".activity .undo-said strong")).to_have_text("Undone: songs of friday")
    # Not read again yet: the page still shows the move the Undo took back,
    # and an edit made on it would have put the move back.
    expect(names(p)).to_have_text(["Opener", "electric-delay", "clean"])
    panel(p).get_by_role("button", name="Remove song 1, Opener").click()
    expect(said(p).locator("strong")).to_have_text("Changed elsewhere")
    expect(said(p)).to_have_attribute("title", re.compile(r"^Not removed: config/setlists/friday\.yaml has changed since"))
    assert songs_of(served) == ORIGINAL
    held.release()
    expect(names(p)).to_have_text(["Opener", "clean", "electric-delay"])
    p.wait_for_timeout(500)
    assert songs_of(served) == ORIGINAL, "not sent again by itself"
    page.close()


def test_an_edit_made_before_c_moved_on_is_refused_and_the_song_stays_where_c_put_it(browser, served):
    served.save.keep_setlist(("friday", 0))
    page = open_page(browser, served)
    p = page.page
    expect(rows(p).nth(0)).to_have_class(re.compile("current"))
    held = Hold(p, "**/setlists/friday")
    # C, between two of the page's reads: song 3 is playing now.
    served.save.keep_setlist(("friday", 2))
    expect(rows(p).nth(0)).to_have_class(re.compile("current"))
    panel(p).get_by_role("button", name="Move song 2 up").click()
    expect(said(p).locator("strong")).to_have_text("Changed elsewhere")
    expect(said(p)).to_have_attribute("title", re.compile("song 3 is playing, not song 1"))
    assert served.save.state["setlist"] == {"name": "friday", "song": 2}
    assert songs_of(served) == ORIGINAL
    held.release()
    expect(rows(p).nth(2)).to_have_class(re.compile("current"))
    # Read again, the same edit goes through, and song 3 stays current.
    panel(p).get_by_role("button", name="Move song 2 up").click()
    until(lambda: songs_of(served) == ["clean", "electric_board", "electric-delay"])
    assert served.save.state["setlist"] == {"name": "friday", "song": 2}
    page.close()


def test_the_playing_song_removed_from_a_run_of_one_rig_makes_the_next_song_current(browser, served):
    (served.save.root / "config" / "setlists" / "encore.yaml").write_text(
        "kind: setlist\nschema_version: 1\nsongs:\n- rig: electric_board\n- rig: clean\n- rig: electric_board\n")
    served.save.keep_setlist(("encore", 0))
    page = open_page(browser, served)
    p = page.page
    expect(panel(p).locator("select.setlist-pick")).to_have_value("encore")
    expect(rows(p).nth(0)).to_have_class(re.compile("current"))
    panel(p).get_by_role("button", name="Remove song 1, electric_board").click()
    until(lambda: songs_of(served, "encore") == ["clean", "electric_board"])
    until(lambda: served.save.state.get("setlist") == {"name": "encore", "song": 0})
    expect(rows(p).nth(0)).to_have_class(re.compile("current"))
    expect(rows(p).nth(1)).not_to_have_class(re.compile("current"))
    page.close()


def test_a_read_from_before_a_delete_does_not_open_the_setlist_deleted(browser, served):
    lists = served.save.root / "config" / "setlists"
    (lists / "aaa.yaml").write_text(FRIDAY)
    page = open_page(browser, served)
    p = page.page
    expect(panel(p).locator("select.setlist-pick")).to_have_value("aaa")
    expect(names(p)).to_have_count(3)
    asked = []
    p.on("request", lambda r: asked.append(r.url) if r.url.endswith("/setlists/aaa") else None)
    held = Hold(p, "**/setlists", answered=True)
    for _ in range(100):  # the next poll's read of the list, in flight
        if held.held:
            break
        held.pump(100)
    assert held.held
    panel(p).get_by_role("button", name="More…").click()
    panel(p).get_by_role("button", name="Delete aaa").click()
    until(lambda: not (lists / "aaa.yaml").exists())
    expect(said(p).locator("strong")).to_have_text("Deleted")
    asked.clear()
    held.release(count=1)  # the read from before the delete answers now
    p.wait_for_timeout(800)
    assert asked == [], "the list read before the delete is dropped, and aaa not opened again"
    expect(panel(p).locator(".setlist-none.refused")).to_have_count(0)
    held.release()
    expect(panel(p).locator("select.setlist-pick")).to_have_value("friday")
    expect(panel(p).locator("select.setlist-pick option")).to_have_count(1)
    page.close()


def test_escape_in_the_new_setlist_name_closes_the_form_not_the_docked_library(browser, served):
    page = open_page(browser, served, width=1440, height=900)
    p = page.page
    panel(p).get_by_role("button", name="Add rigs…").click()
    sheet = p.locator(".drawer-sheet")
    expect(p.locator(".drawer")).to_have_class(re.compile("docked"))
    panel(p).get_by_role("button", name="New setlist…").click()
    name = panel(p).get_by_role("textbox", name="Name")
    expect(name).to_be_focused()
    p.keyboard.press("Escape")
    expect(name).to_have_count(0)
    expect(sheet).to_be_visible()
    expect(panel(p).get_by_role("button", name="New setlist…")).to_be_focused()
    p.keyboard.press("Escape")
    expect(sheet).to_be_hidden()
    page.close()


def test_the_added_tag_leaves_a_song_the_list_changed_under(browser, served):
    from test_ui import post

    page = open_page(browser, served)
    p = page.page
    panel(p).get_by_role("button", name="Add rigs…").click()
    p.locator(".drawer-sheet").get_by_role("button", name="Add fuzz-lead").click()
    until(lambda: songs_of(served) == ORIGINAL + ["fuzz-lead"])
    p.locator(".drawer-sheet").get_by_role("button", name="Close the library").click()
    expect(rows(p).nth(3).locator(".song-tag")).to_have_text("added")
    # Another page puts clean where fuzz-lead was.
    post(served, "/setlists/friday/songs", {"songs": [{"rig": r} for r in ORIGINAL + ["clean"]]})
    expect(names(p).nth(3)).to_have_text("clean")
    expect(rows(p).locator(".song-tag")).to_have_count(0)
    page.close()
