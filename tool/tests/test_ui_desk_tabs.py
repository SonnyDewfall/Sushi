"""The panel's Takes, Pedals, Messages and Help (`#desk`): what the old page
does and the desk could not, each a tab of the panel over the rack (the UI
plan of 2 Dec 2026, its pull request 12, the second of its three parts;
the review's observation 26).

Three parts, as the other desk tests are laid out. First rig.js's decisions
(`R.DESK_LIBRARY_TABS`, `R.DESK_OPENERS`, `R.deskOpener` for the three new
openers, `R.playRule`, `R.deskTakes`, `R.deskDropKey`, `R.deskPedalsNone`,
`R.deskMessageRows`, `R.deskProblemRows`, `R.deskHelpLinks`) imported into a
bare page and called, and the guide's Back for `from=desk`. Then the screen
in Chromium at 1280x800 against a real agent over the stand-in rig
(`ui_fake`), a fresh stand-in each: the openers (the message line, the
Record plate's well, the Status plate's Pedals lamp) and the tab row of
seven; a long message read whole, and kept once it has left the line; a
problem dismissed and shown again by the old x's rule, the old rack
hiding it too; Open folder and the takes, played and saved, on this
machine and from a phone; the pedals list, its lights and its Drop held in
Play; the guide's pages and the way back. Last, `assert_holds` with its
strict defaults: the parts that open the tabs, and the Status plate,
through each tab opening; and the tabs and their keys through Play, a
problem dismissed and a message coming.

Not here: the real rig and real FBV pedals (the stand-in's MIDI is
`ui_fake`'s `pedals`); a take of a real recorder (the stand-in's writes
real WAV folders); the guide's pages themselves (test_ui_help.py).
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest

pytest.importorskip("aiohttp")

from layout_hold import assert_holds  # noqa: E402
from test_ui import FIRST, TAKE_DAY, Page, blank, browser, expect, rigjs, served  # noqa: E402,F401
from test_ui_desk import LONG_ARM_MS, lamp, until  # noqa: E402
from test_ui_desk_left import posts, press_held, settled  # noqa: E402
from ui_fake import RIG_FILE, Served  # noqa: E402

from sushi_rig import guide  # noqa: E402
from sushi_rig.supervisor import exit_record  # noqa: E402

KEY = "sushi-rig.dismissed"
PHONE = "192.168.1.23"
STALE = RIG_FILE + "midi:\n  controller: fbv\n  controls:\n  - {control: c, bypass: board/overdrive}   # an old line\n"
HELD = re.compile(r"\bheld\b")
OPEN = re.compile(r"\bopen\b")


# --------------------------------------------------------------------------- #
# rig.js: the decisions
# --------------------------------------------------------------------------- #

def test_the_panels_seven_tabs_and_the_three_new_openers(blank):
    got = rigjs(blank, """
      const open = (name, from) => ({kind: 'library', name, from});
      return {
        tabs: R.DESK_LIBRARY_TABS.map((t) => [t.id, t.label, !!t.title]),
        openers: R.DESK_OPENERS,
        play: ['msg', 'takes', 'pedals'].map((f) => R.deskOpener(f, {locked: true})),
        edit: ['msg', 'takes', 'pedals'].map((f) => R.deskOpener(f, {locked: false})),
        shown: R.deskOpener('msg', {open: open('messages', 'msg')}),
        other: R.deskOpener('takes', {open: open('messages', 'msg')}),
        rules: [R.playRule('takes'), R.playRule('dismiss'), R.playRule('pedal'), R.playRule('library')],
        kept: R.deskPanelKept(open('pedals', 'pedals'), {locked: true, run: 'x', tab: 'vocal'}),
      };
    """)
    assert got["tabs"] == [["rigs", "Rigs", True], ["setlists", "Setlists", True], ["plugins", "Plugins", True],
                           ["takes", "Takes", True], ["pedals", "Pedals", True], ["messages", "Messages", True],
                           ["help", "Help", True]]
    # Each label a word or two, sentence case.
    for _, label, _ in got["tabs"]:
        assert 1 <= len(label.split()) <= 2 and label[0].isupper() and label[1:] == label[1:].lower(), label
    # Help's opener is the Load plate (the plan's pull request 12, its third
    # part: the visualiser's settings are in Help); every other as it was.
    assert got["openers"] == {"rig": "rigs", "song": "setlists", "add": "plugins", "msg": "messages",
                              "takes": "takes", "pedals": "pedals", "load": "help"}
    # Looking is live in Play: none of the three is held, in Play or in Edit.
    assert [(v["tab"], v["held"], v["open"]) for v in got["play"]] == [
        ("messages", None, False), ("takes", None, False), ("pedals", None, False)]
    assert [v["title"] for v in got["play"]] == [v["title"] for v in got["edit"]] == [
        "Earlier messages: each whole, and the rig's problems to dismiss.",
        "Takes: the takes folder, and each take's stems to play or save.",
        "The pedals list: each control and what it does on this rig."]
    assert [v["aria"] for v in got["play"]] == ["Earlier messages", "Takes", "The pedals list"]
    assert got["shown"]["open"] is True and got["shown"]["title"].endswith("Open: press to close.")
    assert got["other"]["open"] is False
    # The takes are live, as the old page's takes folder and player are (no
    # lock on them); dismissing is live, as the old x is; a pedal edit is
    # held, as the old lock holds it.
    assert got["rules"] == ["live", "live", "held", "live"]
    assert got["kept"] == {"kind": "library", "name": "pedals", "from": "pedals"}


def health_takes(dir_="/home/elk/takes", can_open=True):
    return {"ok": True, "status": 200, "body": {"rig": {"running": True}, "agent": {"takes": {"dir": dir_, "can_open": can_open}}}}


TAKES = {"ok": True, "status": 200, "body": {"takes": [
    {"name": "riff", "folder": "/home/elk/takes/riff", "seconds": 12, "complete": True, "stems": ["board.wav", "master.wav"]},
    {"name": "now", "folder": "/home/elk/takes/now", "seconds": 3, "complete": False, "stems": []},
    {"name": "notes.txt", "take": False},
]}}


def test_the_takes_tab_says_its_folder_and_open_folder_only_works_on_this_machine(blank):
    got = rigjs(blank, """
      const [here, phone, none, takes] = arg;
      const v = (h, open, player, how) => R.deskTakes(h, open, player, how);
      return {
        here: v(here, {}, {}, {locked: true}),
        opening: v(here, {pending: true}, {}, {}).open,
        phone: v(phone, {}, {}, {}).open,
        none: v(none, {}, {}, {}),
        reading: v(here, {}, {pending: true}, {}),
        failed: v(here, {}, {failed: {title: 'Takes not read', reason: 'the disk is gone (test)'}}, {}),
        read: v(here, {}, {answer: takes, chosen: 'riff'}, {recording: 'now', locked: true}),
        empty: v(here, {}, {answer: {ok: true, status: 200, body: {takes: []}}}, {}),
        again: v(here, {}, {answer: takes, chosen: 'riff', pending: true}, {}).read,
      };
    """, [health_takes(), health_takes(can_open=False), {"ok": True, "status": 200, "body": {"agent": {}}}, TAKES])
    here = got["here"]
    assert (here["dir"], here["dirTitle"]) == ("/home/elk/takes", "Takes go in /home/elk/takes")
    # Live in Play, as the old Open folder is; nothing read yet.
    assert (here["open"]["label"], here["open"]["held"], here["open"]["off"], here["open"]["busy"]) == ("Open folder", None, None, False)
    assert here["open"]["title"] == "Open /home/elk/takes in this machine's file manager"
    assert (here["read"]["label"], here["read"]["held"]) == ("Read again", None)
    assert (here["takes"], here["chosen"], here["said"]) == ([], None, "No takes")
    # Read and none there: two words, the rest in the title.
    assert (got["empty"]["said"], got["empty"]["saidTitle"]) == ("No takes", "No take has been recorded in /home/elk/takes yet.")
    assert got["opening"]["busy"] is True and got["opening"]["title"].endswith("\nOpening…")
    # A phone: the key stays in its place, off, and says why.
    assert got["phone"]["off"]["text"] == "Not here"
    assert got["phone"]["title"].endswith("works on the rig's own machine only: this page is not on it. The path is above.")
    assert (got["none"]["dir"], got["none"]["open"]["off"]["text"]) == ("—", "No folder")
    assert got["reading"]["said"] == "Reading…" and got["reading"]["read"]["busy"] is True
    assert (got["failed"]["said"], got["failed"]["saidTitle"]) == ("Not read", "the disk is gone (test)")
    read = got["read"]
    # The old player's takes: no folder that is not a take; the take
    # recording said so.
    assert [t["text"] for t in read["takes"]] == ["riff · 0:12", "now · 0:03 · recording"]
    assert read["chosen"]["name"] == "riff" and read["said"] is None
    assert read["chosen"]["stems"] == [
        {"file": "board.wav", "label": "board", "src": "/takes/riff/board.wav", "save": "/takes/riff/board.wav?download=1"},
        {"file": "master.wav", "label": "master", "src": "/takes/riff/master.wav", "save": "/takes/riff/master.wav?download=1"}]
    assert read["read"]["held"] is None and got["again"]["busy"] is True


def test_drop_is_held_in_play_as_every_pedal_edit_and_the_list_says_why_it_is_empty(blank):
    got = rigjs(blank, """
      const stale = {text: 'Old line', title: 't', drop: {call: {}, what: "C's old line", label: 'Drop', title: 'Drop it'}};
      return {
        play: R.deskDropKey(stale, {locked: true}),
        edit: R.deskDropKey(stale, {locked: false}),
        busy: R.deskDropKey(stale, {locked: false, pending: true}),
        none: [R.deskPedalsNone({ok: false, problem: null}, null),
               R.deskPedalsNone({ok: false, problem: 'GET /midi: 500 (test)'}, {ok: false}),
               R.deskPedalsNone({ok: true, problem: null}, {ok: true})],
      };
    """)
    play = got["play"]
    assert (play["label"], play["held"]["text"], play["aria"]) == ("Drop", "Edit first", "Drop C's old line")
    assert play["title"].startswith("Drop it\nHeld in Play: ") and play["title"].endswith("Edit to change it.")
    assert (got["edit"]["held"], got["edit"]["title"]) == (None, "Drop it")
    assert got["busy"]["busy"] is True and got["busy"]["title"] == "Drop it\nWriting the rig's file…"
    assert [n["text"] for n in got["none"]] == ["Reading…", "Not read", "No pedals"]
    assert got["none"][1]["title"] == "GET /midi: 500 (test)"


def test_messages_are_listed_newest_first_each_whole_and_once(blank):
    got = rigjs(blank, """
      const items = [
        {id: 'a', n: 3, at: 3000, ok: false, title: 'Not opened', said: 'neither xdg-open', detail: 'neither xdg-open nor gio open is installed', dismiss: () => {}},
        {id: 'b', n: 5, at: 5000, ok: true, title: 'Recorded riff', said: 'Recorded riff.'},
        {id: 'c', n: 4, at: 4000, tone: 'busy', title: 'Starting'},
        {id: 'd', n: 2, at: 2000, ok: false, title: 'Record: old run', detail: 'Record: old run.\\nRecord: started from a v1 config.'},
      ];
      const history = [
        {id: 'a', n: 3, at: 3000, ok: false, title: 'Not opened', said: 'old words'},
        {id: 'z', n: 1, at: 1000, ok: false, title: 'Not dropped', detail: 'busy (test)', elsewhere: true},
      ];
      return R.deskMessageRows(items, history);
    """)
    assert [r["id"] for r in got] == ["b", "c", "a", "d", "z"]
    b, c, a, d, z = got
    # A line that only says the title again, with its full stop, is not said twice.
    assert (b["title"], b["text"], b["tone"], b["standing"], b["clear"]) == ("Recorded riff", "", "ok", True, None)
    assert c["tone"] == "busy"
    # The whole of it, every line of it, no hover needed.
    # The few words a longer line begins with are not said again before it.
    assert (a["text"], a["tone"], a["standing"]) == ("neither xdg-open nor gio open is installed", "bad", True)
    # A line of the detail that is the title again is not said twice.
    assert (d["text"], d["clear"]) == ("Record: started from a v1 config.", None)
    assert a["clear"]["label"] == "Dismiss" and a["clear"]["held"] is None and a["clear"]["aria"] == "Dismiss Not opened"
    # The past: no Dismiss, and where it came from.
    assert (z["standing"], z["clear"], z["elsewhere"], z["text"]) == (False, None, True, "busy (test)")


def test_a_problem_dismissed_is_hidden_and_show_hidden_is_off_while_none_is(blank):
    got = rigjs(blank, """
      const crash = {title: 'The recorder exited', reason: 'killed', at: 't1', from: 'agent'};
      const amp = {title: 'No amp', reason: 'NO AMP', from: 'agent'};
      const none = R.deskProblemRows([crash, amp], {});
      const one = R.deskProblemRows([crash, amp], R.dismiss({}, [R.problemKey(crash)], 'agent'));
      const again = R.deskProblemRows([{...crash, at: 't2'}, amp], R.dismiss({}, [R.problemKey(crash)], 'agent'));
      return {none, one, again, key: R.problemKey(crash)};
    """)
    none, one, again = got["none"], got["one"], got["again"]
    assert [r["title"] for r in none["rows"]] == ["The recorder exited", "No amp"]
    assert none["rows"][0]["text"] == "killed" and none["rows"][0]["from"] == "agent"
    d = none["rows"][0]["dismiss"]
    assert (d["label"], d["held"], d["title"], d["aria"]) == ("Dismiss", None, "Hide this until it happens again",
                                                              "Dismiss The recorder exited")
    assert (none["count"], none["word"], none["show"]["off"]["text"]) == (0, "", "None hidden")
    assert [r["title"] for r in one["rows"]] == ["No amp"]
    assert (one["hidden"], one["word"], one["show"]["off"], one["show"]["held"]) == ([got["key"]], "1 hidden", None, None)
    assert one["show"]["title"] == "1 hidden: The recorder exited. Show them again."
    # It happens again (a new time): shown again.
    assert [r["title"] for r in again["rows"]] == ["The recorder exited", "No amp"] and again["count"] == 0


def test_the_guides_pages_from_the_desk_come_back_to_it(blank):
    got = rigjs(blank, "return [R.deskHelpLinks(), Object.keys(R.HELP)];")
    links, known = got
    assert [l["label"] for l in links] == ["User guide", "Playing live", "Pedals", "Recording", "Takes", "Saving",
                                           "Rigs", "Switching rigs", "New rig", "Load channel", "The amp", "Setlists"]
    # The setlists' guide, last: its own page, from the desk.
    assert links[-1] == {"which": "setlists", "label": "Setlists", "href": "/help/setlists?from=desk",
                         "title": "About setlists, in the user guide. Its Back comes here."}
    for link in links:
        assert link["which"] in known
        assert re.match(r"^/help/[^?]*\?from=desk(#[\w-]+)?$", link["href"]), link
        assert 1 <= len(link["label"].split()) <= 2, link
        assert link["title"].endswith(". Its Back comes here."), link
    assert guide.back_from("desk") == "desk" and guide.back_href("desk") == "/#desk"


# --------------------------------------------------------------------------- #
# In Chromium
# --------------------------------------------------------------------------- #

def tabs_page(browser, s, edit=False, width=1280, height=800):
    """`#desk` over `s` at 1280x800, in Edit where asked (Edit's first press
    held long), the visualiser off."""
    page = Page(browser, s.url + "/#desk", width=width, height=height)
    p = page.page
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


def hit(p, from_):
    return p.locator(f'.desk-hit[data-opener="{from_}"]')


# What the pointer presses to open each tab: the part itself.
PARTS = {"msg": ".desk-msg", "takes": ".desk-rec-well", "pedals": '.desk-lamp[data-lamp="pedals"]'}
TABS = {"msg": "messages", "takes": "takes", "pedals": "pedals"}


def to_edit(p):
    p.locator(".desk-edit").click()
    p.locator(".desk-edit").click()
    expect(p.locator(".desk-edit")).to_have_class(re.compile(r"\blit\b"))


def to_play(p):
    p.locator(".desk-play").click()
    expect(p.locator(".desk-play")).to_have_class(re.compile(r"\blit\b"))


def crash_the_recorder(s, at="2026-12-03T21:08:22+00:00"):
    up = s.state["describe"]()
    s.agent.supervisor.crashed[:] = [exit_record(
        "recorder", 8302, -9, at=at, phase="running", config_name=up["config_name"],
        log=Path("/run/user/1000/sushi-rig/logs/recorder.log"), pgid=up["pgid"], started_at=up["started_at"])]


def stored(p):
    return json.loads(p.evaluate(f"() => localStorage.getItem('{KEY}') || '{{}}'"))


def opener_into(tmp_path):
    """A stand-in file manager: writes down what it was given (as
    test_ui_takes.py's); nothing here opens a folder on a desktop."""
    seen = tmp_path / "opener-saw.json"
    script = f"import json, sys\nopen({str(seen)!r}, 'w').write(json.dumps(sys.argv[1:]))\n"
    return [sys.executable, "-c", script], seen


def test_each_part_opens_its_tab_by_pointer_and_keyboard_and_escape_gives_the_focus_back(browser):
    with Served(save=True, pedals=True) as s:
        page = tabs_page(browser, s)
        p = page.page
        expect(panel(p)).to_be_hidden()
        for from_, name in TABS.items():
            part, k = p.locator(PARTS[from_]), hit(p, from_)
            expect(k).to_have_attribute("aria-expanded", "false")
            expect(k).to_have_attribute("aria-controls", "desk-panel")
            # In Play: the part itself, pressed where it shows what it shows.
            part.click()
            expect(panel(p)).to_be_visible()
            expect(tab(p, name)).to_have_attribute("aria-selected", "true")
            expect(tab(p, name)).to_be_focused()
            expect(k).to_have_attribute("aria-expanded", "true")
            expect(part).to_have_class(OPEN)
            # Pressed again, it closes: closing wins, in Play too.
            part.click()
            expect(panel(p)).to_be_hidden()
            expect(k).to_have_attribute("aria-expanded", "false")
            expect(part).not_to_have_class(OPEN)
            # By the keyboard: its key, then Escape gives the focus back to it.
            k.focus()
            p.keyboard.press("Enter")
            expect(tab(p, name)).to_have_attribute("aria-selected", "true")
            expect(tab(p, name)).to_be_focused()
            p.keyboard.press("Shift+Tab")
            expect(k).to_be_focused()
            p.keyboard.press("Tab")
            expect(tab(p, name)).to_be_focused()
            p.keyboard.press("Escape")
            expect(panel(p)).to_be_hidden()
            expect(k).to_be_focused()
        # The part's own title first, then what it opens; the line keeps its
        # own title, its role and its words.
        expect(hit(p, "pedals")).to_have_attribute("title", re.compile(
            r"\nThe pedals list: each control and what it does on this rig\.$"))
        assert hit(p, "pedals").get_attribute("title").startswith(lamp(p, "pedals").get_attribute("title"))
        # The lamp's key a thumb high and as wide as the lamp, from its top
        # into the plate's margin, over no other lamp and inside its plate.
        key_box, lamp_box = hit(p, "pedals").bounding_box(), lamp(p, "pedals").bounding_box()
        assert key_box["height"] >= 44 and key_box["width"] >= 44, key_box
        # (inside the lamp's border, a pixel each side)
        assert (key_box["x"], key_box["y"], key_box["width"]) == (lamp_box["x"] + 1, lamp_box["y"] + 1, lamp_box["width"] - 2)
        plate = p.locator('.desk-plate[aria-label="Status"]').bounding_box()
        assert key_box["y"] + key_box["height"] <= plate["y"] + plate["height"], (key_box, plate)
        for other in ("agent", "engine", "amp", "links", "record"):
            o = lamp(p, other).bounding_box()
            apart = (o["x"] >= key_box["x"] + key_box["width"] or o["x"] + o["width"] <= key_box["x"]
                     or o["y"] >= key_box["y"] + key_box["height"] or o["y"] + o["height"] <= key_box["y"])
            assert apart, (other, o, key_box)
        # The live region is the line's words alone: its key, whose title
        # and aria-expanded change, is outside it.
        expect(p.locator(".desk-msg .desk-msg-said")).to_have_attribute("role", "status")
        expect(p.locator(".desk-msg-said")).to_contain_text(line(p).text_content())
        assert hit(p, "msg").evaluate("(e) => e.closest('[role=status]') === null")
        assert hit(p, "msg").evaluate("(e) => !e.parentElement.closest('[aria-live]')")
        assert hit(p, "msg").get_attribute("aria-label") == "Messages"
        # Help: the tab row's last, by the arrows from Messages.
        p.locator(PARTS["msg"]).click()
        p.keyboard.press("ArrowRight")
        expect(tab(p, "help")).to_be_focused()
        expect(tab(p, "help")).to_have_attribute("aria-selected", "true")
        expect(panel(p)).to_have_attribute("aria-label", "Help")
        p.keyboard.press("ArrowRight")
        expect(tab(p, "rigs")).to_be_focused()
        p.keyboard.press("ArrowLeft")
        expect(tab(p, "help")).to_be_focused()
        # Another opener: its tab in one press.
        p.locator(PARTS["takes"]).click()
        expect(tab(p, "takes")).to_have_attribute("aria-selected", "true")
        expect(hit(p, "msg")).to_have_attribute("aria-expanded", "false")
        # Edit keeps it open, and so does Play again.
        to_edit(p)
        expect(panel(p)).to_have_attribute("aria-label", "Takes")
        to_play(p)
        expect(panel(p)).to_have_attribute("aria-label", "Takes")
        page.close()


def test_the_seven_tabs_fit_the_panels_head_whole_each_a_thumb_and_none_cut(browser):
    with Served(save=True) as s:
        page = tabs_page(browser, s)
        p = page.page
        p.locator(PARTS["msg"]).click()
        expect(panel(p)).to_be_visible()
        got = p.evaluate("""() => {
          const head = document.querySelector('.desk-panel-head').getBoundingClientRect();
          const close = document.querySelector('#desk-panel .desk-panel-close').getBoundingClientRect();
          const tabs = [...document.querySelectorAll('.desk-panel-tab')].map((t) => {
            const r = t.getBoundingClientRect();
            return {text: t.textContent, x: r.x, right: r.right, y: r.y, w: r.width, h: r.height,
                    cut: t.scrollWidth > t.clientWidth, title: t.title};
          });
          return {head: [head.x, head.right, head.y], close: [close.x, close.y, close.width, close.height], tabs};
        }""")
        tabs = got["tabs"]
        assert [t["text"] for t in tabs] == ["Rigs", "Setlists", "Plugins", "Takes", "Pedals", "Messages", "Help"]
        for t in tabs:
            assert t["w"] >= 44 and t["h"] >= 44, t
            assert not t["cut"], t
            assert t["title"], t
            assert got["head"][0] <= t["x"] and t["right"] <= got["close"][0], t
            assert t["y"] == tabs[0]["y"], "one row"
        assert all(b["x"] >= a["right"] for a, b in zip(tabs, tabs[1:])), "none over another"
        assert got["close"][2] >= 44 and got["close"][3] >= 44
        # Close too in the head, nothing pushed past the panel's edge.
        assert got["close"][0] + got["close"][2] <= got["head"][1], got
        assert p.evaluate("() => [document.documentElement.scrollWidth, document.documentElement.scrollHeight]") == [1280, 800]
        page.close()


def test_a_long_message_is_read_whole_in_messages_and_kept_once_it_leaves_the_line(browser):
    """The review's observation 26: the line cuts what is long; Messages
    has all of it, no hover needed, and keeps it once dismissed from the
    line. Here Open folder with no opener installed: the agent's refusal,
    long."""
    with Served(record=True) as s:
        s.recorder.takes.mkdir(parents=True, exist_ok=True)
        s.agent.folder_opener = lambda: None
        page = tabs_page(browser, s)
        p = page.page
        p.locator(PARTS["takes"]).click()
        expect(key(p, "t:open")).to_have_text("Open folder")
        key(p, "t:open").click()
        expect(line(p)).to_have_text(re.compile(r"^Not opened"))
        # The line says it in a few words; the rest only in its title,
        # which a phone cannot hover.
        reason = "neither xdg-open nor gio open is installed"
        expect(p.locator(".desk-msg")).to_have_attribute("title", re.compile(re.escape(reason)))
        assert reason not in line(p).text_content()
        p.locator(PARTS["msg"]).click()
        expect(tab(p, "messages")).to_have_attribute("aria-selected", "true")
        row = p.locator("#desk-panel .desk-msg-row[data-msg]", has_text="Not opened")
        expect(row).to_have_count(1)
        expect(row.locator(".desk-msg-at")).to_have_text(re.compile(r"\d\d:\d\d"))
        whole = row.locator(".desk-msg-whole")
        expect(whole).to_contain_text(reason)
        expect(whole).to_contain_text(f"The takes are in {s.recorder.takes.resolve()}")
        # Whole: nothing of it cut, nothing hidden, on screen.
        assert whole.evaluate("(e) => e.scrollWidth <= e.clientWidth && e.scrollHeight <= e.clientHeight")
        assert row.evaluate("(e) => getComputedStyle(e.querySelector('.desk-msg-whole')).textOverflow") != "ellipsis"
        # Its Dismiss takes it off the line (the old x's own), live in Play;
        # the row stays, with the earlier ones, and no Dismiss.
        dismiss = row.locator("[data-key^='m:clr:']")
        expect(dismiss).to_have_text("Dismiss")
        expect(dismiss).not_to_have_class(HELD)
        dismiss.click()
        expect(line(p)).not_to_have_text(re.compile(r"^Not opened"))
        expect(row).to_have_count(1)
        expect(row).not_to_have_class(re.compile(r"\bstanding\b"))
        expect(row.locator("[data-key]")).to_have_count(0)
        expect(row.locator(".desk-msg-whole")).to_contain_text(reason)
        # Over polls, still there.
        settled(p)
        settled(p)
        expect(row).to_have_count(1)
        page.close()


def test_a_problem_dismissed_in_messages_is_hidden_on_the_old_rack_too_until_it_happens_again(browser):
    with Served() as s:
        page = tabs_page(browser, s)
        p = page.page
        sent = posts(p, "/")
        crash_the_recorder(s)
        expect(lamp(p, "record")).to_have_attribute("data-state", "bad")
        p.locator(PARTS["msg"]).click()
        problems = p.locator("#desk-panel .desk-msg-row[data-problem]")
        row = problems.filter(has_text="The recorder exited")
        expect(row).to_have_count(1)
        expect(key(p, "m:show")).to_have_attribute("aria-disabled", "true")
        expect(key(p, "m:show")).to_have_attribute("title", re.compile(r"\nNo problem is hidden in this browser\.$"))
        dismiss = row.locator("[data-key^='m:dis:']")
        expect(dismiss).to_have_attribute("title", "Hide this until it happens again")
        expect(dismiss).to_have_attribute("aria-label", "Dismiss The recorder exited")
        # In Play, as the old x is not behind the lock.
        expect(p.locator(".desk-play")).to_have_class(re.compile(r"\blit\b"))
        dismiss.click()
        expect(row).to_have_count(0)
        expect(p.locator("#desk-panel .desk-msg-none").first).to_have_text("All hidden")
        expect(p.locator("#desk-panel .desk-lib-tab[data-tab='messages'] .desk-lib-word")).to_have_text("1 hidden")
        expect(key(p, "m:show")).not_to_have_attribute("aria-disabled", "true")
        expect(key(p, "m:show")).to_have_attribute("title", re.compile(r"^1 hidden: The recorder exited\. Show them again\.$"))
        assert len(stored(p)) == 1
        # The lamp still says it: a dismissal hides what is said, never that it is so.
        expect(lamp(p, "record")).to_have_attribute("data-state", "bad")
        settled(p)
        assert sent == [] and s.lifecycle.calls == [], "hiding a message changes nothing on the rig"
        # Kept in this browser: the page loaded again hides it too.
        p.reload()
        expect(p.locator(".desk-rig-word")).to_have_text(re.compile(r"^Up "))
        p.locator(PARTS["msg"]).click()
        expect(row).to_have_count(0)
        expect(p.locator("#desk-panel .desk-lib-tab[data-tab='messages'] .desk-lib-word")).to_have_text("1 hidden")
        # Show hidden brings it back, in this browser.
        key(p, "m:show").click()
        expect(row).to_have_count(1)
        expect(key(p, "m:show")).to_have_attribute("aria-disabled", "true")
        p.wait_for_function(f"() => (localStorage.getItem('{KEY}') || '{{}}') === '{{}}'")
        # Dismissed again, then it happens again: shown again.
        row.locator("[data-key^='m:dis:']").click()
        expect(row).to_have_count(0)
        crash_the_recorder(s, at="2026-12-03T22:15:00+00:00")
        expect(row).to_have_count(1)
        expect(key(p, "m:show")).to_have_attribute("aria-disabled", "true")
        page.close()


def test_open_folder_and_the_takes_played_and_saved_from_the_takes_tab_in_play(browser, tmp_path):
    with Served(record=True) as s:
        s.agent.take_clock = lambda: TAKE_DAY
        s.recorder.takes.mkdir(parents=True, exist_ok=True)
        opener, seen = opener_into(tmp_path)
        s.agent.folder_opener = lambda: opener
        page = tabs_page(browser, s)
        p = page.page
        asked = []
        p.on("request", lambda r: asked.append((r.method, r.url[len(s.url):])))
        # Nothing asks for the takes until the tab opens (test_ui_takes.py's
        # rule for the rack and the stage).
        expect(p.locator(".desk-rec-state")).to_have_text(re.compile(r"^Ready"))
        settled(p)
        assert ("GET", "/takes") not in asked
        p.locator(PARTS["takes"]).click()
        expect(p.locator("#desk-panel .desk-takes-dir")).to_have_text(str(s.recorder.takes.resolve()))
        expect(p.locator("#desk-panel .desk-takes-well")).to_have_attribute("title", f"Takes go in {s.recorder.takes.resolve()}")
        expect(p.locator("#desk-panel .desk-lib-tab[data-tab='takes'] p.desk-lib-says")).to_have_text("No takes")
        assert ("GET", "/takes") in asked
        # Open folder, live in Play.
        sent = posts(p, "/takes/open")
        key(p, "t:open").click()
        expect(line(p)).to_have_text("Opened the takes folder")
        until(lambda: seen.exists())
        assert json.loads(seen.read_text()) == [str(s.recorder.takes.resolve())]
        assert sent == [("takes/open", {})]
        # A take recorded with the tab open: read again when it stops.
        p.locator(".desk-rec").click()
        expect(p.locator(".desk-rec")).to_have_text("Stop")
        p.locator(".desk-rec").click()
        expect(line(p)).to_have_text(f"Recorded {FIRST}")
        select = p.locator('#desk-panel select[name="desk-take"]')
        expect(select).to_have_value(FIRST)
        stems = p.locator("#desk-panel .desk-stem")
        expect(stems).not_to_have_count(0)
        take = s.recorder.takes / FIRST
        first = stems.first
        file = first.get_attribute("data-file")
        expect(first.locator("audio")).to_have_attribute("src", f"/takes/{FIRST}/{file}")
        save = first.locator(".desk-stem-save")
        expect(save).to_have_attribute("href", f"/takes/{FIRST}/{file}?download=1")
        assert save.bounding_box()["height"] >= 44
        with p.expect_download() as download:
            save.click()
        assert download.value.suggested_filename == file
        assert Path(download.value.path()).read_bytes() == (take / file).read_bytes()
        # Read again: the same GET.
        before = asked.count(("GET", "/takes"))
        key(p, "t:read").click()
        pumped = lambda: asked.count(("GET", "/takes")) > before  # noqa: E731
        until_pumped(p, pumped)
        page.close()


def until_pumped(p, check):
    for _ in range(200):
        if check():
            return
        settled(p)
    raise AssertionError("not within the time")


def test_from_a_phone_open_folder_stays_in_its_place_off_and_says_why(browser, tmp_path):
    with Served(record=True, peer=PHONE) as s:
        s.recorder.takes.mkdir(parents=True, exist_ok=True)
        opener, seen = opener_into(tmp_path)
        s.agent.folder_opener = lambda: opener
        page = tabs_page(browser, s)
        p = page.page
        sent = posts(p, "/")
        p.locator(PARTS["takes"]).click()
        expect(p.locator("#desk-panel .desk-takes-dir")).to_have_text(str(s.recorder.takes.resolve()))
        k = key(p, "t:open")
        expect(k).to_have_text("Open folder")
        expect(k).to_have_attribute("aria-disabled", "true")
        expect(k).to_have_attribute("title", re.compile(r"works on the rig's own machine only"))
        press_held(p, k)
        expect(line(p)).to_have_text("Not here")
        settled(p)
        assert sent == [] and not seen.exists()
        page.close()


def test_the_pedals_list_lights_what_is_heard_and_drop_is_held_in_play_then_works_with_undo(browser):
    with Served(save=True, pedals=True, rig_file=STALE) as s:
        path = s.save.root / "config" / "rigs" / "electric_board.yaml"
        page = tabs_page(browser, s)
        p = page.page
        sent = posts(p, "/")
        p.locator(PARTS["pedals"]).click()
        rows = p.locator("#desk-panel .desk-pedal-row")
        expect(rows.locator(".desk-pedal-name")).to_have_text(["A", "B", "C", "D", "pedal"])
        row = lambda c: p.locator(f'#desk-panel .desk-pedal-row[data-control="{c}"]')  # noqa: E731
        expect(row("c").locator(".desk-pedal-does")).to_have_text("Next")
        expect(row("c").locator(".desk-pedal-tag")).to_have_text("Every rig")
        expect(row("d").locator(".desk-pedal-does")).to_have_text("Mute all")
        expect(row("a").locator(".desk-pedal-does")).to_have_text("nothing on this rig")
        expect(p.locator("#desk-panel .desk-lib-tab[data-tab='pedals'] p.desk-lib-says")).to_have_text(re.compile(r"^fbv · "))
        # Heard: its light, in place.
        expect(row("b")).not_to_have_class(re.compile(r"\blit\b"))
        s.pedals.press("b")
        expect(row("b")).to_have_class(re.compile(r"\blit\b"))
        expect(row("b").locator(".desk-pedal-said")).to_have_text("heard just now")
        # C's old line: said under its row, its Drop held in Play.
        expect(row("c").locator(".desk-pedal-old")).to_have_text("Old line")
        expect(row("c").locator(".desk-pedal-old")).to_have_attribute("title", re.compile(
            r"^Not used: electric_board's file says \{control: c, bypass: board/overdrive\}, and C is Next on every rig\."))
        drop = key(p, "p:drop:c")
        expect(drop).to_have_class(HELD)
        expect(drop).to_have_attribute("aria-disabled", "true")
        expect(drop).to_have_attribute("aria-label", "Drop C's old line")
        expect(drop).to_have_attribute("title", re.compile(r"\nHeld in Play: .+ Edit to change it\.$"))
        press_held(p, drop)
        expect(line(p)).to_have_text("Edit first")
        settled(p)
        assert sent == [] and path.read_text() == STALE
        # In Edit: the old page's call, and Undo puts it back.
        to_edit(p)
        expect(drop).not_to_have_class(HELD)
        expect(drop).to_have_attribute("title", "Drop {control: c, bypass: board/overdrive} from electric_board's file")
        drop.click()
        until(lambda: "control: c" not in path.read_text())
        expect(line(p)).to_have_text("Dropped C's old line")
        expect(row("c").locator(".desk-pedal-old")).to_have_count(0)
        expect(drop).to_have_count(0)
        assert [x[0] for x in sent] == ["rig/midi/assign"]
        p.locator(".desk-undo").click()
        until(lambda: path.read_text() == STALE)
        expect(row("c").locator(".desk-pedal-old")).to_have_text("Old line")
        page.close()


def test_the_pedals_list_says_none_where_the_machine_has_no_pedals(browser):
    with Served(save=True) as s:
        page = tabs_page(browser, s)
        p = page.page
        p.locator(PARTS["pedals"]).click()
        expect(p.locator("#desk-panel .desk-lib-tab[data-tab='pedals'] p.desk-lib-says")).to_have_text("No pedals")
        expect(p.locator("#desk-panel .desk-pedal-row")).to_have_count(0)
        page.close()


def test_help_opens_the_guide_and_its_back_comes_back_to_the_desk(browser):
    with Served(save=True) as s:
        page = tabs_page(browser, s)
        p = page.page
        p.locator(PARTS["msg"]).click()
        tab(p, "help").click()
        links = p.locator("#desk-panel .desk-help-link")
        expect(links).to_have_count(12)
        for href in links.evaluate_all("(ls) => ls.map((l) => l.getAttribute('href'))"):
            assert "from=desk" in href
            status = p.evaluate("(u) => fetch(u).then((r) => r.status)", href)
            assert status == 200, href
        for i in range(12):
            b = links.nth(i).bounding_box()
            assert b["height"] >= 44 and b["width"] >= 44
        p.locator('#desk-panel [data-help="pedals"]').click()
        p.wait_for_url(re.compile(r"/help/[^?]+\?from=desk"))
        back = p.locator(".guide-bar").get_by_role("link", name="← Back to the rig")
        expect(back).to_have_attribute("href", "/#desk")
        back.click()
        expect(p.locator(".desk-rig-word")).to_have_text(re.compile(r"^Up "))
        assert p.url.endswith("/#desk")
        # Setlists, the last key: the setlists' guide, and Back to the desk.
        p.locator(PARTS["msg"]).click()
        tab(p, "help").click()
        setlists = p.locator('#desk-panel [data-help="setlists"]')
        expect(setlists).to_have_text("Setlists")
        setlists.click()
        p.wait_for_url(re.compile(r"/help/setlists\?from=desk$"))
        expect(p.locator("main.guide h1")).to_have_text("Setlists")
        p.locator(".guide-bar").get_by_role("link", name="← Back to the rig").click()
        expect(p.locator(".desk-rig-word")).to_have_text(re.compile(r"^Up "))
        page.close()


# --------------------------------------------------------------------------- #
# Nothing moves
# --------------------------------------------------------------------------- #

PARTS_HELD = {
    "message line": ".desk-msg", "line text": ".desk-msg-text", "line time": ".desk-msg-time", "undo": ".desk-undo",
    "record plate": ".desk-record", "record key": ".desk-rec", "record well": ".desk-rec-well",
    "take state": ".desk-rec-state", "take time": ".desk-rec-time",
    "status plate": '.desk-plate[aria-label="Status"]', "pedals lamp": '.desk-lamp[data-lamp="pedals"]',
    "record lamp": '.desk-lamp[data-lamp="record"]', "agent lamp": '.desk-lamp[data-lamp="agent"]',
    # The line's and the well's keys lie under the pointer (it presses the
    # part itself), so the walk sees the part there, not them: the parts
    # are watched. The lamp's takes the pointer, a thumb high.
    "pedals key": '.desk-hit[data-opener="pedals"]',
}
PANEL_HELD = {"panel": "#desk-panel", "close": "#desk-panel .desk-panel-close",
              **{f"{t} tab": f'.desk-panel-tab[data-tab="{t}"]'
                 for t in ("rigs", "setlists", "plugins", "takes", "pedals", "messages", "help")}}


@pytest.mark.usefixtures("desk_skin")
def test_the_parts_that_open_the_tabs_and_the_status_plate_hold_as_each_tab_opens(browser):
    """The message line, the Record plate and the Status plate where they
    were and the size they were, as their openers are pressed and the
    panel opens and closes, each tab in turn. `assert_holds`, strict."""
    with Served(save=True, pedals=True) as s:
        page = tabs_page(browser, s)
        p = page.page

        def opened(from_):
            def enter(p):
                p.locator(PARTS[from_]).click()
                expect(tab(p, TABS[from_])).to_have_attribute("aria-selected", "true")

            def leave(p):
                p.keyboard.press("Escape")
                expect(panel(p)).to_be_hidden()
            return enter, leave

        def help_shown(p):
            p.locator(PARTS["msg"]).click()
            tab(p, "help").click()
            expect(panel(p)).to_have_attribute("aria-label", "Help")

        def help_closed(p):
            p.locator("#desk-panel .desk-panel-close").click()
            expect(panel(p)).to_be_hidden()

        def by_keys(p):
            hit(p, "takes").focus()
            p.keyboard.press("Enter")
            expect(tab(p, "takes")).to_be_focused()

        def keys_back(p):
            p.keyboard.press("Escape")
            expect(hit(p, "takes")).to_be_focused()

        assert_holds(p, PARTS_HELD, {"Messages open": opened("msg"), "Takes open": opened("takes"),
                                     "Pedals open": opened("pedals"), "Help shown": (help_shown, help_closed),
                                     "Takes by the keyboard": (by_keys, keys_back)})
        page.close()


@pytest.mark.usefixtures("desk_skin")
def test_the_tabs_and_their_keys_hold_through_play_a_problem_dismissed_and_a_message(browser):
    with Served(save=True, pedals=True, rig_file=STALE) as s:
        page = tabs_page(browser, s, edit=True)
        p = page.page
        crash_the_recorder(s)
        p.locator(PARTS["msg"]).click()
        row = p.locator("#desk-panel .desk-msg-row[data-problem]", has_text="The recorder exited")
        expect(row).to_have_count(1)

        def play(p):
            to_play(p)

        def edit(p):
            to_edit(p)

        def dismissed(p):
            row.locator("[data-key^='m:dis:']").click()
            expect(row).to_have_count(0)

        def shown(p):
            key(p, "m:show").click()
            expect(row).to_have_count(1)

        def each_tab(name):
            def enter(p):
                tab(p, name).click()
                expect(panel(p)).to_have_attribute("aria-label", name.capitalize())

            def leave(p):
                tab(p, "messages").click()
                expect(panel(p)).to_have_attribute("aria-label", "Messages")
            return enter, leave

        messages = p.locator("#desk-panel .desk-msg-row[data-msg]")

        def muted(p):
            p.locator(".desk-mute").click()
            expect(line(p)).to_have_text("Muted")
            expect(messages.first.locator("strong")).to_have_text("Muted")

        def unmuted(p):
            p.locator(".desk-mute").click()
            expect(line(p)).to_have_text("Unmuted")
            expect(messages.first.locator("strong")).to_have_text("Unmuted")

        controls = {**PANEL_HELD, **PARTS_HELD, "show hidden": '#desk-panel [data-key="m:show"]'}
        assert_holds(p, {k: v for k, v in controls.items() if k != "show hidden"},
                     {"Play": (play, edit), "Problem dismissed": (dismissed, shown), "A message": (muted, unmuted),
                      **{f"{t} shown": each_tab(t) for t in ("takes", "pedals", "help", "rigs")}})
        # The keys of Messages and Pedals, through Play, a dismissal and a
        # message coming.
        assert_holds(p, {"show hidden": controls["show hidden"], "messages tab": PANEL_HELD["messages tab"]},
                     {"Play": (play, edit), "Problem dismissed": (dismissed, shown), "A message": (muted, unmuted)})
        tab(p, "pedals").click()
        drop = key(p, "p:drop:c")
        expect(drop).to_be_visible()

        def pressed(p):
            s.pedals.press("b")
            expect(p.locator('#desk-panel .desk-pedal-row[data-control="b"]')).to_have_class(re.compile(r"\blit\b"))

        def unlit(p):
            expect(p.locator('#desk-panel .desk-pedal-row[data-control="b"]')).not_to_have_class(
                re.compile(r"\blit\b"), timeout=10000)

        assert_holds(p, {"drop": '#desk-panel [data-key="p:drop:c"]',
                         "row c": '#desk-panel .desk-pedal-row[data-control="c"]',
                         "row b": '#desk-panel .desk-pedal-row[data-control="b"]', "pedals tab": PANEL_HELD["pedals tab"]},
                     {"Play": (play, edit), "B heard": (pressed, unlit)})
        page.close()


# --------------------------------------------------------------------------- #
# The review of #307
# --------------------------------------------------------------------------- #

def stuck(n):
    return {"ok": True, "status": 200, "body": {
        "rig": {"running": True, "config_name": "electric_board", "pgid": 4242, "started_at": "2026-12-03T20:00:00+00:00"},
        "agent": {"stuck_live_calls": n}}}


def test_a_lamp_whose_words_change_each_poll_is_one_message_and_never_pushes_real_ones_out(blank):
    """Sushi hung: the stuck count rises poll by poll, and so does the
    Engine lamp's title. Polled 30 times the way `renderDesk` polls
    (`activitySeen`, then the past kept by `activityRemember`), the
    Messages tab still has the real message said before it, and the lamp's
    fault once, with its latest words."""
    got = rigjs(blank, """
      let seen = null, times = new Map(), counter = 0, history = [], items = [];
      const real = {id: 'r:open', ok: false, title: 'Not opened', detail: 'nothing here opens a folder'};
      const ids = new Set();
      for (let i = 0; i < 30; i++) {
        const lamps = R.deskLamps(arg[i], {ok: true, status: 200, body: {}}, null);
        items = [...(i === 0 ? [real] : []), ...R.deskLampItems(lamps)];
        for (const it of items) ids.add(it.id);
        const t = R.activitySeen(seen, items, [], 1000 * i, counter, times);
        seen = t.seen; times = t.times; counter = t.counter;
        if (t.gone.length) history = R.activityRemember(history, t.gone);
      }
      const shown = items.map((it) => ({...it, ...seen.items.get(it.id)}));
      return {rows: R.deskMessageRows(shown, history).map((r) => [r.id, r.title, r.text, r.standing]), ids: ids.size};
    """, [stuck(n) for n in range(1, 31)])
    rows = got["rows"]
    assert got["ids"] == 2, "one id for the stuck engine all the while, and the real message's"
    assert [r[0] for r in rows] == [rows[0][0], "r:open"]
    engine, real = rows
    assert engine[1] == "Engine: stuck" and engine[3] is True
    assert "30 call(s) to Sushi never returned" in engine[2], "its words drawn in place, the latest"
    assert real[1:] == ["Not opened", "nothing here opens a folder", False]


def test_dismissing_takes_not_read_takes_it_off_the_line_only_and_the_tab_still_says_not_read(browser):
    with Served(record=True) as s:
        page = tabs_page(browser, s)
        p = page.page
        p.route("**/takes", lambda route: route.fulfill(status=500, json={"ok": False, "reason": "the disk is gone (test)"})
                if route.request.method == "GET" else route.continue_())
        p.locator(PARTS["takes"]).click()
        says = p.locator("#desk-panel .desk-lib-tab[data-tab='takes'] p.desk-lib-says")
        expect(says).to_have_text("Not read")
        expect(line(p)).to_have_text(re.compile(r"^Takes not read"))
        p.locator(PARTS["msg"]).click()
        row = p.locator("#desk-panel .desk-msg-row[data-msg]", has_text="Takes not read")
        row.locator("[data-key^='m:clr:']").click()
        expect(line(p)).not_to_have_text(re.compile(r"^Takes not read"))
        expect(row).to_have_count(1)
        expect(row.locator("[data-key]")).to_have_count(0)
        # Over polls, it is not said again.
        settled(p)
        settled(p)
        expect(line(p)).not_to_have_text(re.compile(r"^Takes not read"))
        # The tab still says it, with why: and a new failure is said.
        p.locator(PARTS["takes"]).click()
        expect(says).to_have_text("Not read")
        expect(says).to_have_attribute("title", "the disk is gone (test)")
        expect(line(p)).to_have_text(re.compile(r"^Takes not read"))
        page.close()


def playing_served():
    from test_ui_broken_meters import Playing

    s = Served(record=True)
    s.__enter__()
    s.recorder.engine = Playing
    s.agent.take_clock = lambda: TAKE_DAY
    return s


def play_first_stem(p):
    """The first stem of the take shown, played muted and looped (it is a
    second long), until it is seen playing; kept as `window.stem`."""
    audio = p.locator("#desk-panel .desk-stem audio").first
    audio.evaluate("(a) => { window.stem = a; a.muted = true; a.loop = true; a.play(); }")
    p.wait_for_function("() => window.stem && !window.stem.paused && window.stem.currentTime > 0")


def test_a_stem_playing_stops_when_its_tab_stops_showing(browser):
    """The old player stopped on close; the Takes tab does too: closed by
    Escape, by Close, by the Record well again, and left for another tab."""
    s = playing_served()
    try:
        page = tabs_page(browser, s)
        p = page.page
        p.locator(PARTS["takes"]).click()
        p.locator(".desk-rec").click()
        expect(p.locator(".desk-rec")).to_have_text("Stop")
        # A take long enough to play: its stems' files grow as it records.
        take = s.recorder.takes / FIRST
        until(lambda: take.is_dir() and any(f.stat().st_size > 100_000 for f in take.glob("*.wav")))
        p.locator(".desk-rec").click()
        expect(p.locator('#desk-panel select[name="desk-take"]')).to_have_value(FIRST)
        paused = "() => window.stem.paused"
        for how in ("Escape", "Close", "Record well", "Messages"):
            play_first_stem(p)
            if how == "Escape":
                p.keyboard.press("Escape")
            elif how == "Close":
                p.locator("#desk-panel .desk-panel-close").click()
            elif how == "Record well":
                p.locator(PARTS["takes"]).click()
            else:
                tab(p, "messages").click()
            assert p.evaluate(paused), how
            if how == "Messages":
                tab(p, "takes").click()
            else:
                p.locator(PARTS["takes"]).click()
            expect(p.locator('#desk-panel select[name="desk-take"]')).to_have_value(FIRST)
        page.close()
    finally:
        s.__exit__(None, None, None)


def test_a_take_stopped_while_the_list_is_being_read_is_in_the_list_without_read_again(browser):
    """Takes opened, its GET /takes out (held here, answered as it was
    then, with no take), and a take stopped meanwhile: once that read is in,
    the list is read once more, and has the take."""
    with Served(record=True) as s:
        s.agent.take_clock = lambda: TAKE_DAY
        page = tabs_page(browser, s)
        p = page.page
        held, reads = [], []

        def hold_first(route):
            if route.request.method != "GET":
                route.continue_()
                return
            reads.append(route.request.url)
            if len(reads) == 1:
                held.append((route, route.fetch()))
            else:
                route.continue_()

        p.route("**/takes", hold_first)
        p.locator(PARTS["takes"]).click()
        until_pumped(p, lambda: held)
        expect(p.locator("#desk-panel .desk-lib-tab[data-tab='takes'] p.desk-lib-says")).to_have_text("Reading…")
        p.locator(".desk-rec").click()
        expect(p.locator(".desk-rec")).to_have_text("Stop")
        p.locator(".desk-rec").click()
        expect(line(p)).to_have_text(f"Recorded {FIRST}")
        assert len(reads) == 1, "never two reads at once"
        route, answer = held[0]
        assert FIRST not in answer.text(), "the held answer is from before the take"
        route.fulfill(response=answer)
        expect(p.locator('#desk-panel select[name="desk-take"]')).to_have_value(FIRST)
        assert len(reads) == 2
        page.close()


def test_a_double_click_or_a_drag_on_the_line_leaves_the_panel_as_it_was(browser):
    with Served(save=True) as s:
        page = tabs_page(browser, s)
        p = page.page
        text = line(p)
        expect(text).not_to_have_text("")
        # Closed: a double click on its words leaves it closed.
        text.dblclick()
        expect(panel(p)).to_be_hidden()
        # Open on Rigs: a double click leaves it on Rigs.
        p.locator('[data-opener="rig"]').click()
        expect(panel(p)).to_have_attribute("aria-label", "Rigs")
        text.dblclick()
        expect(panel(p)).to_have_attribute("aria-label", "Rigs")
        expect(panel(p)).to_be_visible()
        # A drag along the line, open or closed, is not a press.
        b = p.locator(".desk-msg").bounding_box()
        for _ in range(2):
            before = panel(p).is_visible()
            p.mouse.move(b["x"] + 40, b["y"] + b["height"] / 2)
            p.mouse.down()
            p.mouse.move(b["x"] + 400, b["y"] + b["height"] / 2, steps=5)
            p.mouse.up()
            settled(p)
            assert panel(p).is_visible() == before
            if before:
                p.keyboard.press("Escape")
                expect(panel(p)).to_be_hidden()
        # A press still is.
        p.locator(PARTS["msg"]).click()
        expect(panel(p)).to_have_attribute("aria-label", "Messages")
        page.close()
