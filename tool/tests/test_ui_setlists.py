"""The setlist panel and the Library's Rigs tab (#224, part 3): rig.js's
decisions imported into a bare page, as test_ui.py has them.

The page's half, the rack driven in Chromium, went with the old screens:
its tests are test_ui_desk_ported_setlists.py's, and the drag of a rig into
a gap is test_ui_desk_adds.py's (REPLACED-TESTS.md, SETLISTDRAG).
`FRIDAY`, `OTHER_RIGS`, `Hold` and `until` stay here for the files that
import them. The bare page is served from a checkout in a temporary
folder (`Served(save=True)`), where the rigs beside the fake's own
(`electric_board`, the running rig) are `ui_fake.RIG_FILE` under other
names: a setlist only names them.
"""

from __future__ import annotations

import time

import pytest

pytest.importorskip("aiohttp")

from test_ui import blank, browser, rigjs  # noqa: E402,F401
import ui_wait  # noqa: E402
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
    """Each pause lets Playwright deliver what it holds (`ui_wait.moment`)."""
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if check():
            return
        ui_wait.moment(0.05)
    assert check()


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
    # Play holds an edit, in the desk's words, not the old lock's.
    assert out["blocked"][0] == "Held in Play: editing a setlist changes what C steps through. Edit to change it."
    assert out["blocked"][1] is None
    assert out["names"][0].startswith("Name the setlist") and "lowercase" in out["names"][1]
    assert "already exists" in out["names"][2] and out["names"][3] is None
    assert out["deleted"]["setlists"] == ["friday", "saturday"]
    assert out["deleted"]["inSetlists"]["said"] == "In 2 setlists"
    assert "friday, saturday each keep their song on clean" in out["deleted"]["inSetlists"]["detail"]
    assert out["alone"] is None


# --------------------------------------------------------------------------- #
# The rack, in the browser
# --------------------------------------------------------------------------- #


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


