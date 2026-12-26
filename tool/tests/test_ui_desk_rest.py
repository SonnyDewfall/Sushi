"""The rest of the desk (`#desk`, the UI plan of 2 Dec 2026, its pull request
12, part 3 of 3): the blend's cuffs on the mix faders; the visualiser's
settings in the panel's Help (the review's observation 27); Reload in a
channel's panel; the amp's model chosen in its own name bar (the owner's, 3
Dec 2026); and the Load plate opening Help.

Two parts, as the other desk files are laid out. First rig.js's decisions
(`R.deskCuffs`, `R.deskCuffPercent`, `R.deskCuffPick`, `R.deskReloadKey`,
`R.deskAmpBar`, `R.deskVisualiser`, the rule's rows and the openers),
imported into a bare page. Then the desk in Chromium at 1280x800 against a
real agent over the stand-in rig (`ui_fake`), whose POST /rig/midi/assign
and POST /rig/reload are the agent's real routes writing a checkout in a
temporary folder: cuffs dragged and keyed, one call and one Undo step each,
the old page's call body for body, held in Play; a strip in no blend with
its lane empty (a third channel, keys, takes the blend: `three_blended`);
Reload live at once, asking "Restart?" or "Drop?" on its key first, armed
again where the agent asks after all, let go by Escape, the focus leaving,
another arm, a change of screen, Play and the file changing under it; the
visualiser's settings changed from Help and seen on the old page's foot line
and the other way round; the amp's bar. Last, `assert_holds`, strict
defaults, over each: the cuffs coming, dragged and in Play; Reload's well
and key through a file changed, armed and played; the settings through each
change and Play; the amp's bar through a model chosen and Load armed.

What stands in for what: as test_ui_blend_cuffs.py and test_ui_reload.py.
The pedal is the FBV's, `range: [0, 127]`, a fake port; a drag is
Chromium's mouse, which sends the pointer events a touch would. Nothing
here is a real board, a real MIDI blend pedal, a real Sushi, the rig
machine's browser or its microphone permission: the visualiser's own
drawing is test_ui_visualiser.py's.
"""

from __future__ import annotations

import asyncio
import re

import pytest

pytest.importorskip("aiohttp")

from aiohttp import web  # noqa: E402

import ui_fake  # noqa: E402

from layout_hold import assert_holds  # noqa: E402
from test_ui import Page, blank, browser, expect, rigjs, served  # noqa: E402,F401
from test_ui_blend_cuffs import CUFFED  # noqa: E402
from test_ui_desk import DESK, LONG_ARM_MS, until  # noqa: E402
from test_ui_desk_amp import MODELS, amp_answer, amp_desk, amp_drawn, amp_panel  # noqa: E402
from test_ui_desk_amp import opened as amp_opened  # noqa: E402
from test_ui_desk_left import press_held, settled  # noqa: E402
from test_ui_desk_library import pumped_until  # noqa: E402
from test_ui_desk_mix import chan_key, closed, edit, mix_page, more, opened, panel, strip  # noqa: E402
from test_ui_midi_assign import midi_of  # noqa: E402
from test_ui_reload import hand_edit_delay, path_of, reloads  # noqa: E402
from ui_fake import RIG_FILE, Served  # noqa: E402

from sushi_rig import agent_client  # noqa: E402

KEYS_FILE = RIG_FILE.replace("master:\n", "- name: keys\n  input: keys-in\n  width: mono\n  chain: []\nmaster:\n")
KEYS_CHANNEL = "- name: keys\n  input: keys-in\n  width: mono\n  chain: []\nmaster:\n"
OUTSIDE = {name: sel for name, sel in DESK.items() if name != "Rack plate"}


def sentence(label):
    """A label of a word or two, in sentence case."""
    return 1 <= len(label.split()) <= 2 and label[0].isupper() and label[1:] == label[1:].lower()


# --------------------------------------------------------------------------- #
# rig.js: the decisions
# --------------------------------------------------------------------------- #

def test_the_desks_cuffs_are_the_old_cuffs_upright_and_held_in_play(blank):
    out = rigjs(blank, """
      const b = R.pedalBoard(arg);
      const board = R.blendCuffs(b, 'board'), vocal = R.blendCuffs(b, 'vocal');
      return {
        edit: R.deskCuffs(board), toe: R.deskCuffs(vocal), play: R.deskCuffs(board, {locked: true}),
        dragged: R.deskCuffs(board, {fade: [10, 45]}), none: R.deskCuffs(null), dark: R.deskCuffs(board, {live: false}),
        said: [R.cuffSaid(board, 0), R.cuffSaid(board, 1)], rule: [R.playRule('blend'), R.playRule('visualiser'), R.playRule('reload')],
        lock: R.lockRefusal(true, 'pedal'),
      };""", CUFFED)
    e = out["edit"]
    assert e["held"] is None and e["heel"] is True and e["span"] == [0, 60]
    assert [(h["which"], h["at"], h["label"], h["text"], h["title"]) for h in e["handles"]] == [
        (0, 0, "board fade start", "0%", out["said"][0]["title"]), (1, 60, "board fade end", "60%", out["said"][1]["title"])]
    assert e["title"] == ("Driven by pedal, a blend: drag the cuffs to set where board fades out "
                          "(0% to 60% of the pedal's travel, heel at the foot).")
    assert out["toe"]["heel"] is False and out["toe"]["span"] == [30, 100]
    assert out["dragged"]["span"] == [10, 45] and [h["text"] for h in out["dragged"]["handles"]] == ["10%", "45%"]
    p = out["play"]
    assert p["held"] == {"text": "Edit first", "title": "Held in Play: a pedal's blend is set in Edit. Edit to change it."}
    assert p["handles"][1]["title"] == ("Where board's fade out ends: 60% of the pedal's travel.\n"
                                        "Held in Play: a pedal's blend is set in Edit. Edit to change it.")
    assert p["title"].endswith("\nHeld in Play: a pedal's blend is set in Edit. Edit to change it.")
    assert out["none"] is None and out["dark"] is None
    # The rule's rows: as the old lock (it refuses a pedal's assignment, cuffs among them).
    assert out["rule"] == ["held", "live", "held"]
    assert out["lock"].startswith("Locked: assigning a pedal")


def test_an_upright_lane_reads_from_its_foot_and_picks_as_the_old_one_does(blank):
    out = rigjs(blank, """
      const rect = {top: 100, bottom: 500, height: 400};
      return {
        at: [R.deskCuffPercent(500, rect), R.deskCuffPercent(100, rect), R.deskCuffPercent(300, rect),
             R.deskCuffPercent(520, rect), R.deskCuffPercent(10, {top: 0, bottom: 0, height: 0}), R.deskCuffPercent(1, null)],
        pick: [R.deskCuffPick([0, 60], 1, 0, 400), R.deskCuffPick([99, 100], 1, 0, 400), R.deskCuffPick([99, 100], 1, 5, 400),
               R.deskCuffPick([99, 100], 0, -5, 400), R.deskCuffPick([40, 45], 0, 0, 400), R.deskCuffPick([40, 47], 0, 0, 400)],
      };""")
    assert out["at"] == [0, 100, 50, -5, None, None], "the foot is 0, the top 100, not clamped (cuffMoved clamps)"
    # Downwards (dy > 0) is the start's way, upwards the end's; 7% of 400 px is 28, the old grab width.
    assert out["pick"] == [1, None, 0, 1, None, 0]


def test_reload_in_a_channels_panel_says_what_it_would_do_and_asks_first_where_it_restarts_or_drops(blank):
    def look(**body):
        return {"ok": True, "body": {"rig": "electric_board", "file": "config/rigs/electric_board.yaml", "unsaved": 0,
                                     "changed": True, "how": "live", "why": [], "problem": None, **body}}

    out = rigjs(blank, """
      const [live, unsaved, restart, broken, same, other] = arg;
      const k = (o) => R.deskReloadKey('vocal', {rig: 'electric_board', ...o});
      const key = R.deskArmKey('reload', 'vocal');
      return {
        none: R.deskReloadKey('vocal', {}), reading: k({look: other}), broken: k({look: broken}), same: k({look: same}),
        live: k({look: live}), unsaved: k({look: unsaved}), restart: k({look: restart}),
        armed: k({look: restart, arm: {key, what: 'restart', over: 'restart:0'}}),
        dropArmed: k({look: unsaved, arm: {key, what: 'discard', over: 'live:2'}}),
        overOther: k({look: restart, arm: {key, what: 'discard', over: 'live:2'}}),
        asked: k({look: live, arm: {key, what: 'restart'}}),
        another: k({look: restart, arm: {key: R.deskArmKey('reload', 'board'), what: 'restart'}}),
        play: k({look: restart, locked: true, arm: {key, what: 'restart', over: 'restart:0'}}),
        busy: k({look: live, busy: 'Restarting'}), pending: k({look: live, pending: true}), key,
      };""", [look(), look(unsaved=2), look(how="restart", why=[{"code": "track_added", "detail": "track 'keys'"}]),
            look(problem="channel keys: no such input"), look(changed=False, how=None),
            {"ok": True, "body": {"rig": "spare", "changed": True, "how": "live"}}])
    assert out["key"] == "reload\u0000vocal"
    assert out["none"]["off"] == {"text": "No rig", "title": "No rig is up."} and out["none"]["well"]["text"] == "No rig"
    assert out["reading"]["off"]["text"] == "Reading", "a look for another rig is not this one's"
    assert out["broken"]["off"]["text"] == "Won't load" and "no such input" in out["broken"]["off"]["title"]
    assert out["same"]["off"] == {"text": "No change", "title":
                                  "config/rigs/electric_board.yaml is what electric_board plays: nothing to reload."}
    live = out["live"]
    assert (live["label"], live["off"], live["needs"], live["over"], live["armed"]) == ("Reload", None, None, "live:0", False)
    assert live["well"] == {"text": "Live", "title": "config/rigs/electric_board.yaml differs from what electric_board "
                                                     "plays: Reload plays it live."}
    assert live["title"].startswith("Reload electric_board: play its file as it is now. Live, with no restart.")
    assert out["unsaved"]["needs"] == "discard" and "2 unsaved changes on electric_board go" in out["unsaved"]["title"]
    r = out["restart"]
    assert r["needs"] == "restart" and r["well"]["text"] == "Restarts" and "Press twice: a first press asks." in r["title"]
    a = out["armed"]
    assert (a["armed"], a["label"]) == (True, "Restart?")
    assert a["tell"] == "Reloading electric_board restarts it (track 'keys'): press Reload again"
    assert a["aria"] == "Reload electric_board: play its file as it is now"
    d = out["dropArmed"]
    assert (d["armed"], d["label"]) == (True, "Drop?")
    assert d["tell"] == "2 unsaved changes on electric_board go: press Reload again to drop them and reload"
    assert out["overOther"]["armed"] is False and out["overOther"]["label"] == "Reload", "the file changed under the arm"
    assert out["asked"]["armed"] is True and out["asked"]["label"] == "Restart?", "the agent's own question has no `over`"
    assert out["another"]["armed"] is False, "another channel's Reload"
    p = out["play"]
    assert p["held"]["text"] == "Edit first" and p["off"] is None and p["armed"] is False and p["label"] == "Reload"
    assert p["title"].endswith("Held in Play: a reload plays the rig's file as it is, which can change its shape. Edit to change it.")
    assert out["busy"]["busy"] is True and out["busy"]["title"].endswith("Restarting: wait for it to finish.")
    assert out["pending"]["busy"] is True and out["pending"]["title"].endswith("Reloading electric_board…")
    for v in out.values():
        if isinstance(v, dict):
            assert sentence(v["label"].rstrip("?")) and sentence(v["well"]["text"].replace("'", "")), v


def test_an_answer_that_asks_after_its_panel_has_gone_is_said_as_not_reloaded_with_nothing_kept_to_ask(blank):
    out = rigjs(blank, """
      const ask = {rig: 'electric_board', offer: {restart: true}, why: [{code: 'track_added', detail: "track 'keys'"}]};
      return {why: R.deskReloadUnasked(ask, 'vocal'), bare: R.deskReloadUnasked({rig: 'electric_board', offer: {}}, 'vocal')};
    """)
    w = out["why"]
    assert (w["ok"], w["title"], w["rig"], w["channel"], w["offer"], w["ask"], w["notes"]) == (
        False, "Not reloaded", "electric_board", "vocal", None, None, [])
    assert w["reason"] == ("electric_board was not reloaded: it restarts (track 'keys'), and its panel closed before it "
                           "could ask. Press Reload again to be asked.")
    assert out["bare"]["reason"].startswith("electric_board was not reloaded: it restarts, and its panel closed")


def test_the_amps_bar_offers_the_pickers_models_and_shows_the_one_playing(blank):
    out = rigjs(blank, """const card = R.ampCard(arg.amp, arg.models);
      const p = (o) => R.deskAmpPanel(card, o);
      const unlisted = R.ampCard({...arg.amp, body: {...arg.amp.body, model: {...arg.amp.body.model, stored: 'amp/models/Gone.nam'}}},
        {...arg.models, body: {models: arg.models.body.models.map((m) => ({...m, playing: false}))}});
      return [R.deskAmpBar(p({}), card), R.deskAmpBar(p({choice: 'Edge.nam'}), card),
              R.deskAmpBar(p({choice: 'Edge.nam', locked: true}), card), R.deskAmpBar(R.deskAmpPanel(unlisted, {}), unlisted),
              R.deskAmpBar(null, card), R.deskAmpBar(R.deskAmpPanel({state: 'none'}), {state: 'none'})];""",
                {"amp": amp_answer(), "models": MODELS})
    idle, chosen, held, unlisted, none, no_amp = out
    assert [(o["label"], o["usable"]) for o in idle["options"]] == [
        ("Clean Room", True), ("Edge", True), ("Slow Tape (cannot be played here)", False)]
    assert idle["value"] == idle["playing"] == "Clean Room.nam" and idle["chosen"] is False and idle["text"] == "Clean Room"
    assert idle["title"].startswith("Amp: Clean Room\n") and idle["title"].endswith("\nChoose another model here, then Load.")
    assert chosen["value"] == "Edge.nam" and chosen["playing"] == "Clean Room.nam" and chosen["chosen"] is True
    assert chosen["text"] == "Edge" and chosen["title"].startswith("Chosen: Edge, not loaded yet. Playing: Clean Room.\n")
    assert held["disabled"] is True and "Held in Play" in held["title"]
    assert unlisted["options"][0]["label"] == "Gone" and unlisted["value"] == "amp/models/Gone.nam", "what plays is still said"
    assert none is None and no_amp is None


def test_the_visualisers_settings_are_a_word_or_two_each_with_the_detail_in_the_title(blank):
    out = rigjs(blank, """
      const kept = R.visualiserSettings(JSON.stringify({on: false, idle: 30, input: {deviceId: 'x1', label: 'iD14'}, channel: 1,
        look: 'random-eq'}));
      return {
        none: R.deskVisualiser(null),
        kept: R.deskVisualiser({settings: kept, devices: [{deviceId: 'd2', label: 'Desk mic'}, {deviceId: 'd3', label: ''}],
          note: {text: 'Off: the rig is down', title: 'Off: the rig is down, so there is nothing to hear.'}, phase: 'off'}),
        looks: R.lookChoices().length, opener: R.deskOpener('load', {locked: true}),
        open: R.deskOpener('load', {open: {kind: 'library', name: 'help', from: 'load'}}),
        openers: R.DESK_OPENERS.load, tabs: R.DESK_LIBRARY_TABS.length,
      };""")
    n = out["none"]
    assert n["ready"] is False and n["on"]["checked"] is True and n["idle"]["value"] == "10"
    assert n["input"]["options"] == [["", "Automatic"]] and n["channel"]["disabled"] is True
    assert n["channel"]["options"] == [["", "Both"], ["0", "Left"], ["1", "Right"]]
    assert [n[k]["label"] for k in ("on", "idle", "input", "channel", "look", "show")] == [
        "Visualiser", "Idle time", "Input", "Channel", "Look", "Show now"]
    for k in ("on", "idle", "input", "channel", "look", "show"):
        assert sentence(n[k]["label"]) and len(n[k]["title"]) > 20, k
    assert n["idle"]["min"] == 3 and n["idle"]["max"] == 600 and n["idle"]["title"].endswith("3 to 600.")
    assert len(n["look"]["options"]) == out["looks"] and n["look"]["options"][:3] == [
        ["random", "Random"], ["random-mono", "Random, monochrome"], ["random-eq", "Random, equalisers"]]
    k = out["kept"]
    assert k["ready"] is True and k["on"]["checked"] is False and k["idle"]["value"] == "30"
    assert k["input"]["options"] == [["", "Automatic"], ["d2", "Desk mic"], ["x1", "iD14"]], "an unnamed input is not offered"
    assert k["input"]["value"] == "x1" and k["channel"]["value"] == "1" and k["channel"]["disabled"] is False
    assert k["look"]["value"] == "random-eq"
    assert k["note"] == {"text": "Off: the rig is down", "title": "Off: the rig is down, so there is nothing to hear."}
    # The Load plate opens Help, live in Play (looking changes nothing); Help is still the seventh tab.
    assert out["openers"] == "help" and out["tabs"] == 7
    assert out["opener"]["tab"] == "help" and out["opener"]["held"] is None
    assert out["opener"]["title"] == "Help: the user guide, and the visualiser's settings."
    assert out["open"]["open"] is True and out["open"]["title"].endswith("Open: press to close.")


# --------------------------------------------------------------------------- #
# The cuffs, in Chromium
# --------------------------------------------------------------------------- #

def assign(s, body):
    status, answer = agent_client.ask(s.url, "POST", "/rig/midi/assign", body)
    assert status == 200 and answer["how"] == "live", answer
    return answer


@pytest.fixture
def three_blended():
    """Three channels, board, vocal and keys, the pedal blending board into
    keys with board's fade [0, 60]: vocal, second in sight, is in no blend."""
    with Served(save=True, pedals=True, rig_file=KEYS_FILE) as s:
        s.rig.add_track("keys")
        assign(s, {"control": "pedal", "blend": ["board", "keys"], "fades": {"board": [0, 60], "keys": [30, 100]}})
        yield s


def cuff(p, channel, which):
    return strip(p, channel).get_by_role("slider", name=f"{channel} fade {which}")


def lane(p, channel):
    return strip(p, channel).locator(".desk-fader-cuffs")


def cuff_drag(p, handle, channel, to_pct, steps=6):
    """The cuff's middle to `to_pct` of the lane, by the mouse."""
    b, l = handle.bounding_box(), lane(p, channel).bounding_box()
    x, y = b["x"] + b["width"] / 2, b["y"] + b["height"] / 2
    p.mouse.move(x, y)
    p.mouse.down()
    p.mouse.move(x, l["y"] + l["height"] * (1 - to_pct / 100), steps=steps)
    p.mouse.up()


def assigns(p):
    sent = []
    p.on("request", lambda r: sent.append(r.post_data_json)
         if r.method == "POST" and r.url.endswith("/rig/midi/assign") else None)
    return sent


def fades(s, channel):
    controls = (midi_of(s) or {}).get("controls") or [{}]
    return (controls[0].get("fades") or {}).get(channel)


def test_a_blended_strip_carries_its_cuffs_and_a_strip_in_no_blend_keeps_its_lane_empty(browser, three_blended):
    s = three_blended
    page = mix_page(browser, s, channels=("board", "vocal", "keys"))
    p = page.page
    expect(cuff(p, "board", "start")).to_have_attribute("aria-valuenow", "0")
    expect(cuff(p, "board", "end")).to_have_attribute("aria-valuenow", "60")
    expect(cuff(p, "board", "end")).to_have_attribute("aria-valuetext", "60%")
    expect(cuff(p, "board", "end")).to_have_attribute("title", "Where board's fade out ends: 60% of the pedal's travel. "
                                                               "Drag, or the arrow keys.")
    expect(lane(p, "board")).to_have_attribute("title", re.compile(r"^Driven by pedal, a blend: .*heel at the foot\)\.$"))
    expect(lane(p, "board")).to_have_attribute("role", "group")
    expect(lane(p, "board")).not_to_have_attribute("aria-hidden", "true")
    expect(strip(p, "board").locator(".desk-cuff.heel")).to_have_count(2)
    expect(strip(p, "keys").locator(".desk-cuff.heel")).to_have_count(0)
    expect(cuff(p, "keys", "start")).to_have_attribute("aria-valuenow", "30")
    # vocal: in no blend, its lane empty, hidden from a reader, and its room kept.
    expect(strip(p, "vocal").get_by_role("slider", name=re.compile("fade"))).to_have_count(0)
    expect(lane(p, "vocal")).to_have_attribute("aria-hidden", "true")
    expect(lane(p, "vocal")).not_to_have_class(re.compile(r"\bcuffed\b"))
    assert lane(p, "vocal").bounding_box()["height"] == lane(p, "board").bounding_box()["height"]
    # Each cuff a thumb across, the old cuff's 28 along its travel; over the
    # fader's edge, never the strip's: inside its strip, and its centre its own.
    for which in ("start", "end"):
        c, st = cuff(p, "board", which).bounding_box(), strip(p, "board").bounding_box()
        assert (c["width"], c["height"]) == (44, 28)
        assert c["x"] >= st["x"] and c["x"] + c["width"] <= st["x"] + st["width"]
        assert p.evaluate("([x, y]) => document.elementFromPoint(x, y).closest('.desk-cuff') !== null",
                          [c["x"] + c["width"] / 2, c["y"] + c["height"] / 2])
    # The percent is said on hover or focus, not drawn on the strip.
    pct = cuff(p, "board", "end").locator(".desk-cuff-pct")
    expect(pct).to_be_hidden()
    cuff(p, "board", "end").hover()
    expect(pct).to_be_visible()
    expect(pct).to_have_text("60%")
    page.close()


def test_a_drag_is_one_call_the_old_pages_and_one_undo_takes_it_back(browser, three_blended):
    s = three_blended
    page = mix_page(browser, s, channels=("board", "vocal", "keys"))
    p = page.page
    sent = assigns(p)
    cuff_drag(p, cuff(p, "board", "end"), "board", 40)
    until(lambda: fades(s, "board") != [0, 60])
    at = fades(s, "board")[1]
    assert at in (39, 40, 41), at
    assert midi_of(s)["controls"] == [{"control": "pedal", "blend": ["board", "keys"],
                                       "fades": {"board": [0, at], "keys": [30, 100]}}]
    # One call, the old cuff's (R.cuffCall), body for body.
    old = rigjs(p, "return R.cuffCall(R.pedalBoard(arg[0]), 'board', arg[1]).call.json;",
                [{"ok": True, "body": {"ok": True, "controllers": [], "rig": "electric_board", "ignored": [],
                                       "assignments": {"controller": "fbv", "port": 0, "programs": None, "controls": [
                                           {"control": "pedal", "blend": ["board", "keys"],
                                            "fades": {"board": [0, 60], "keys": [30, 100]}}]}}}, [0, at]])
    assert sent == [old]
    expect(cuff(p, "board", "end")).to_have_attribute("aria-valuenow", str(at))
    expect(p.locator(".desk-msg-text")).to_have_text(f"Assigned pedal: board fades out 0–{at}%")
    assert "restart" not in [c[0] for c in s.lifecycle.calls if c]
    p.locator(".desk-undo").click()
    until(lambda: fades(s, "board") == [0, 60])
    expect(cuff(p, "board", "end")).to_have_attribute("aria-valuenow", "60")
    assert len(sent) == 1
    page.close()


def test_undo_pressed_before_the_page_reads_its_own_change_waits_and_takes_that_back(browser, three_blended):
    """The flake of 5 Dec 2026 in the test above: the line said "Assigned
    pedal: ..." with Undo beside it still standing for the step before (the
    fixture's assignment, also "pedal"), as a GET /undo read before the drag
    landed had it. Pressed then, it sent that step's number and was refused
    `changed` ("Changed: press again"): the drag not undone. A slow agent
    opens that window; the page's reads of /undo are held here so it stays
    open. The key is drawn as it was; pressed, it sends nothing until a read
    sent after the drag answers, then sends the drag's step."""
    s = three_blended
    page = mix_page(browser, s, channels=("board", "vocal", "keys"))
    p = page.page
    undo = p.locator(".desk-undo")
    expect(undo).to_be_enabled()
    expect(undo).to_have_attribute("title", "Undo pedal")
    held, sent, holding = [], [], [True]
    p.route("**/undo", lambda route: held.append(route) if holding and route.request.method == "GET"
            else route.fallback())
    p.on("request", lambda r: sent.append(r.post_data_json)
         if r.method == "POST" and r.url.endswith("/undo") else None)
    cuff_drag(p, cuff(p, "board", "end"), "board", 40)
    until(lambda: fades(s, "board") != [0, 60])
    at = fades(s, "board")[1]
    expect(p.locator(".desk-msg-text")).to_have_text(f"Assigned pedal: board fades out 0–{at}%")
    newest = agent_client.ask(s.url, "GET", "/undo")[1]["next"]["seq"]
    expect(undo).to_be_enabled()  # drawn as it was: nothing flickers
    undo.click()
    expect(undo).to_have_attribute("title", "Undoing…")
    p.wait_for_timeout(1500)  # a poll or two, the reads held
    assert sent == [], "nothing sent while the step is not known"
    assert fades(s, "board") == [0, at]
    holding.clear()
    for route in held:
        route.fallback()
    pumped_until(p, lambda: fades(s, "board") == [0, 60])  # POST /undo passes the route too
    assert sent == [{"restart": False, "seq": newest}]
    expect(p.locator(".desk-msg-text")).to_have_text("Undone: pedal")
    p.unroute_all(behavior="wait")
    page.close()


@pytest.fixture
def slow_undo_blended(monkeypatch):
    """`three_blended` over an agent that answers GET /undo 100 ms late, as
    one under load did in CI: a press straight after a change lands while
    the page's read of the step it made is still on its way."""
    real_app = ui_fake.Agent.app

    def app(self, *args, **kwargs):
        made = real_app(self, *args, **kwargs)

        @web.middleware
        async def late(request, handler):
            if request.method == "GET" and request.path == "/undo":
                await asyncio.sleep(0.1)
            return await handler(request)

        made.middlewares.insert(0, late)
        return made

    monkeypatch.setattr(ui_fake.Agent, "app", app)
    with Served(save=True, pedals=True, rig_file=KEYS_FILE) as s:
        s.rig.add_track("keys")
        assign(s, {"control": "pedal", "blend": ["board", "keys"], "fades": {"board": [0, 60], "keys": [30, 100]}})
        yield s


def test_undo_pressed_at_once_after_a_drag_is_refused_nothing(browser, slow_undo_blended):
    """The same press, nothing held, over an agent slow to answer GET /undo:
    straight after the drag's answer. Every POST /undo it makes is answered
    200, and the line never says "Changed: press again"."""
    s = slow_undo_blended
    page = mix_page(browser, s, channels=("board", "vocal", "keys"))
    p = page.page
    undo = p.locator(".desk-undo")
    expect(undo).to_be_enabled()
    p.evaluate("""() => {
      window.__said = [];
      const line = document.querySelector('.desk-msg-text');
      new MutationObserver(() => window.__said.push(line.textContent))
        .observe(line, { childList: true, characterData: true, subtree: true });
    }""")
    answers = []
    p.on("response", lambda r: answers.append(r.status)
         if r.request.method == "POST" and r.url.endswith("/undo") else None)
    cuff_drag(p, cuff(p, "board", "end"), "board", 40)
    expect(p.locator(".desk-msg-text")).to_have_text(re.compile(r"^Assigned pedal: board fades out 0–"))
    undo.click()
    until(lambda: fades(s, "board") == [0, 60])
    expect(p.locator(".desk-msg-text")).to_have_text("Undone: pedal")
    assert answers == [200]
    assert "Changed: press again" not in p.evaluate("() => window.__said")
    page.close()


def held_undo_reads(p):
    """Route GET /undo: held while `holding` is not empty, in `held`, to be
    let go (`route.fallback()`) or answered by the test; POST /undo passes."""
    held, holding = [], [True]
    p.route("**/undo", lambda route: held.append(route) if holding and route.request.method == "GET"
            else route.fallback())
    return held, holding


def undo_posts(p):
    sent = []
    p.on("request", lambda r: sent.append(r.post_data_json)
         if r.method == "POST" and r.url.endswith("/undo") else None)
    return sent


def test_a_stale_press_never_undoes_another_devices_change_it_never_showed(browser, three_blended):
    """The review of PR #312: a press made before the page read its own drag
    back sent whatever GET /undo then called newest, so another device's
    change landing meanwhile was undone, its title never on the key. The
    newest is sent only where it is this page's own (`next.mine`) or was on
    the key when pressed; otherwise the key shows it and a second press
    undoes it, as a `changed` refusal does."""
    s = three_blended
    page = mix_page(browser, s, channels=("board", "vocal", "keys"))
    p = page.page
    undo = p.locator(".desk-undo")
    expect(undo).to_have_attribute("title", "Undo pedal")
    held, holding = held_undo_reads(p)
    sent = undo_posts(p)
    cuff_drag(p, cuff(p, "board", "end"), "board", 40)
    until(lambda: fades(s, "board") != [0, 60])
    at = fades(s, "board")[1]
    expect(p.locator(".desk-msg-text")).to_have_text(f"Assigned pedal: board fades out 0–{at}%")
    assert agent_client.ask(s.url, "POST", "/live/bypass", {"processor": "delay", "bypassed": True})[0] == 200
    other = agent_client.ask(s.url, "GET", "/undo")[1]["next"]
    assert other["label"] == "bypass delay" and "mine" not in other
    undo.click()
    expect(undo).to_have_attribute("title", "Undoing…")
    holding.clear()
    for route in held:
        route.fallback()
    expect(undo).to_have_attribute("title", "Undo bypass delay")
    expect(p.locator(".desk-msg-text")).to_have_text("Changed: press again")
    settled(p)
    assert sent == [], "nothing sent for a step the key never showed"
    assert s.rig.bypassed["delay"] is True and fades(s, "board") == [0, at]
    undo.click()
    pumped_until(p, lambda: s.rig.bypassed["delay"] is False)
    assert sent == [{"restart": False, "seq": other["seq"]}]
    assert fades(s, "board") == [0, at], "the drag stays"
    p.unroute_all(behavior="wait")
    page.close()


def test_a_press_while_the_pages_write_is_in_flight_waits_for_it(browser, three_blended):
    """The review of PR #312: while the drag's own write was on its way the
    step shown was not yet stale, so a press sent the step before it (the
    fixture's assignment) and undid that. A press while any write of the
    page's is in flight waits for it to land, reads /undo, and takes the
    drag back."""
    s = three_blended
    page = mix_page(browser, s, channels=("board", "vocal", "keys"))
    p = page.page
    undo = p.locator(".desk-undo")
    expect(undo).to_have_attribute("title", "Undo pedal")
    writes = []
    p.route("**/rig/midi/assign", lambda route: writes.append(route))
    sent = undo_posts(p)
    cuff_drag(p, cuff(p, "board", "end"), "board", 40)
    pumped_until(p, lambda: len(writes) == 1)
    expect(undo).to_be_enabled()
    undo.click()
    p.wait_for_timeout(1000)  # a poll, the write held
    assert sent == [], "nothing sent while the page's write is in flight"
    assert fades(s, "board") == [0, 60]
    writes[0].fallback()
    pumped_until(p, lambda: len(sent) == 1)
    assert sent[0]["seq"] == 2, sent  # the drag's step, the fixture's being 1
    until(lambda: agent_client.ask(s.url, "GET", "/undo")[1]["depth"] == 1)
    expect(p.locator(".desk-msg-text")).to_have_text("Undone: pedal")
    assert midi_of(s)["controls"] == [{"control": "pedal", "blend": ["board", "keys"],
                                       "fades": {"board": [0, 60], "keys": [30, 100]}}], "the fixture's stays"
    p.unroute_all(behavior="wait")
    page.close()


def test_a_press_waits_for_a_write_in_flight_three_seconds_then_says_busy(browser, three_blended):
    """The re-review of PR #312: a press held for a write of the page's in
    flight waited as long as that write did, two minutes for a switch's. It
    waits about three seconds, then says "Busy: press again", the key is as
    it was, and nothing is sent."""
    s = three_blended
    page = mix_page(browser, s, channels=("board", "vocal", "keys"))
    p = page.page
    undo = p.locator(".desk-undo")
    expect(undo).to_have_attribute("title", "Undo pedal")
    writes = []
    p.route("**/rig/midi/assign", lambda route: writes.append(route))
    sent = undo_posts(p)
    cuff_drag(p, cuff(p, "board", "end"), "board", 40)
    pumped_until(p, lambda: len(writes) == 1)
    undo.click()
    expect(undo).to_have_attribute("title", "Undoing…")
    expect(p.locator(".desk-msg-text")).to_have_text("Busy: press again", timeout=6000)
    expect(undo).to_have_attribute("title", "Undo pedal")
    expect(undo).to_be_enabled()
    assert sent == [] and fades(s, "board") == [0, 60]
    writes[0].fallback()
    pumped_until(p, lambda: fades(s, "board") != [0, 60])
    settled(p)
    assert sent == []
    p.unroute_all(behavior="wait")
    page.close()


def test_a_stale_press_whose_read_fails_says_so_sends_nothing_and_the_key_comes_back(browser, three_blended):
    """A press held for GET /undo, answered 503: the line says what the page
    says of a 503 ("Sushi not answering"), nothing is sent, and the key is
    as it was again at the next read that works."""
    s = three_blended
    page = mix_page(browser, s, channels=("board", "vocal", "keys"))
    p = page.page
    undo = p.locator(".desk-undo")
    expect(undo).to_have_attribute("title", "Undo pedal")
    held, holding = held_undo_reads(p)
    sent = undo_posts(p)
    cuff_drag(p, cuff(p, "board", "end"), "board", 40)
    until(lambda: fades(s, "board") != [0, 60])
    at = fades(s, "board")[1]
    undo.click()
    expect(undo).to_have_attribute("title", "Undoing…")
    # Every read fails until the line has said so: the poll reads GET /undo
    # each second, and one let through before the held reads are answered
    # is a fresh answer the press rightly goes on with (seen under load as
    # "Undone: pedal"). Registered last, this route is asked first.
    failed = {"ok": False, "status": 503, "reason": "sushi did not answer (test)"}

    def failing(route):
        if route.request.method == "GET":
            route.fulfill(status=503, json=failed)
        else:
            route.fallback()

    p.route("**/undo", failing)
    holding.clear()
    for route in held:
        route.fulfill(status=503, json=failed)
    expect(p.locator(".desk-msg-text")).to_have_text("Sushi not answering")
    p.unroute("**/undo", failing)
    expect(undo).to_be_enabled()
    expect(undo).to_have_attribute("title", "Undo pedal")
    settled(p)
    assert sent == [] and fades(s, "board") == [0, at]
    p.unroute_all(behavior="wait")
    page.close()


def test_a_press_whose_own_read_fails_says_so_at_once_with_the_poll_stalled(browser, three_blended):
    """The review of PR #460: a press held for a fresh GET /undo, answered
    503, says so at once ("Sushi not answering"), not "Busy" three seconds
    later. /health is held, so the poll, whose failing read settles the
    answer too, stalls: only a read through `readUndo` can, the press's own
    or `undoReadLater`'s, 150 ms after the write."""
    s = three_blended
    page = mix_page(browser, s, channels=("board", "vocal", "keys"))
    p = page.page
    undo = p.locator(".desk-undo")
    expect(undo).to_have_attribute("title", "Undo pedal")
    polls = []
    p.route("**/health", lambda route: polls.append(route))
    # Not `pumped_until`: its round trip is a GET /health, held here too.
    for _ in range(200):
        if polls:
            break
        p.wait_for_timeout(50)
    assert polls, "the poll asked /health within 10 s"  # and waits on it from here
    held, holding = held_undo_reads(p)
    sent = undo_posts(p)
    cuff_drag(p, cuff(p, "board", "end"), "board", 40)
    until(lambda: fades(s, "board") != [0, 60])
    at = fades(s, "board")[1]
    # The drag's answer has reached the page, not only the agent: pressed
    # while it is on its way, the press waits for it, and an answer later
    # than UNDO_WAIT_MS rightly says "Busy: press again".
    expect(p.locator(".desk-msg-text")).to_have_text(re.compile(r"^Assigned pedal: board fades out 0–"))
    undo.click()
    expect(undo).to_have_attribute("title", "Undoing…")
    failed = {"ok": False, "status": 503, "reason": "sushi did not answer (test)"}

    def failing(route):
        if route.request.method == "GET":
            route.fulfill(status=503, json=failed)
        else:
            route.fallback()

    p.route("**/undo", failing)
    holding.clear()
    for route in held:
        route.fulfill(status=503, json=failed)
    # At once: under UNDO_WAIT_MS (3 s), after which a press not settled
    # says "Busy: press again" instead.
    expect(p.locator(".desk-msg-text")).to_have_text("Sushi not answering", timeout=2500)
    assert len(polls) == 1, "the poll stayed stalled: the press's own read said it"
    assert sent == [] and fades(s, "board") == [0, at]
    p.unroute("**/undo", failing)
    p.unroute("**/health")
    for route in polls:
        route.fallback()
    p.unroute_all(behavior="wait")
    page.close()


def test_the_arrow_keys_move_a_cuff_and_a_key_let_go_is_one_change(browser, three_blended):
    s = three_blended
    page = mix_page(browser, s, channels=("board", "vocal", "keys"))
    p = page.page
    sent = assigns(p)
    end = cuff(p, "board", "end")
    p.bring_to_front()
    end.focus()
    p.keyboard.press("ArrowDown")
    until(lambda: fades(s, "board") == [0, 59])
    expect(end).to_have_attribute("aria-valuenow", "59")
    expect(end.locator(".desk-cuff-pct")).to_be_visible()
    expect(end).to_be_focused()
    # A key held down is one change, sent when it comes up.
    p.keyboard.down("ArrowUp")
    p.keyboard.down("ArrowUp")
    p.keyboard.down("ArrowUp")
    expect(end).to_have_attribute("aria-valuenow", "62")
    p.keyboard.up("ArrowUp")
    until(lambda: fades(s, "board") == [0, 62])
    p.keyboard.press("PageDown")
    until(lambda: fades(s, "board") == [0, 52])
    # Never onto the other cuff, and End is as far as it goes.
    p.keyboard.press("Home")
    until(lambda: fades(s, "board") == [0, 1])
    cuff(p, "board", "start").focus()
    p.keyboard.press("End")
    expect(cuff(p, "board", "start")).to_have_attribute("aria-valuenow", "0")
    settled(p)
    assert [b["fades"]["board"] for b in sent] == [[0, 59], [0, 62], [0, 52], [0, 1]]
    page.close()


def test_shift_tapped_while_an_arrow_is_held_sends_nothing_and_the_arrow_let_go_sends_once(browser, three_blended):
    s = three_blended
    page = mix_page(browser, s, channels=("board", "vocal", "keys"))
    p = page.page
    sent = assigns(p)
    end = cuff(p, "board", "end")
    p.bring_to_front()
    end.focus()
    p.keyboard.down("ArrowUp")
    p.keyboard.down("ArrowUp")
    expect(end).to_have_attribute("aria-valuenow", "62")
    # Shift tapped mid-hold: a key that moves nothing, let go, sends nothing.
    p.keyboard.down("Shift")
    p.keyboard.up("Shift")
    settled(p)
    assert sent == []
    p.keyboard.down("ArrowUp")
    expect(end).to_have_attribute("aria-valuenow", "63")
    p.keyboard.up("ArrowUp")
    until(lambda: fades(s, "board") == [0, 63])
    settled(p)
    assert [b["fades"]["board"] for b in sent] == [[0, 63]], "one change, sent once the arrow came up"
    page.close()


def test_a_press_on_stacked_cuffs_drags_the_one_the_move_goes_towards(browser, three_blended):
    s = three_blended
    assign(s, {"control": "pedal", "blend": ["board", "keys"], "fades": {"board": [40, 42], "keys": [30, 100]}})
    page = mix_page(browser, s, channels=("board", "vocal", "keys"))
    p = page.page
    expect(cuff(p, "board", "end")).to_have_attribute("aria-valuenow", "42")
    # The end, drawn on top, pressed and pulled down: the start goes.
    cuff_drag(p, cuff(p, "board", "end"), "board", 20)
    until(lambda: fades(s, "board") != [40, 42])
    start, end = fades(s, "board")
    assert start in (19, 20, 21) and end == 42
    page.close()


def test_play_holds_the_cuffs_in_place_and_says_edit_first(browser, three_blended):
    s = three_blended
    page = mix_page(browser, s, channels=("board", "vocal", "keys"))
    p = page.page
    sent = assigns(p)
    end = cuff(p, "board", "end")
    before = end.bounding_box()
    p.locator(".desk-play").click()
    expect(end).to_have_attribute("aria-disabled", "true")
    expect(end).to_have_class(re.compile(r"\bheld\b"))
    expect(end).to_have_attribute("title", re.compile(r"\nHeld in Play: a pedal's blend is set in Edit\. Edit to change it\.$"))
    assert end.bounding_box() == before
    press_held(p, end)
    expect(p.locator(".desk-msg-text")).to_have_text("Edit first")
    expect(p.locator(".desk-msg")).to_have_attribute("title", re.compile("a pedal's blend is set in Edit"))
    end.focus()
    p.keyboard.press("ArrowDown")
    # A drag in Play moves nothing either.
    cuff_drag(p, end, "board", 30)
    settled(p)
    assert sent == [] and fades(s, "board") == [0, 60]
    expect(end).to_have_attribute("aria-valuenow", "60")
    # Edit again: live.
    edit(p)
    expect(end).not_to_have_attribute("aria-disabled", "true")
    end.focus()
    p.keyboard.press("ArrowDown")
    until(lambda: fades(s, "board") == [0, 59])
    page.close()


def blend_made(p, on):
    """The blend made (`on`) or taken off from board's panel, its pedal's
    Blend row (the old strip's), and the panel closed again."""
    opened(p, "board")
    panel(p).get_by_label("board blend", exact=True).select_option("pedal" if on else "")
    if on:
        expect(cuff(p, "board", "end")).to_be_visible()
    else:
        expect(strip(p, "board").get_by_role("slider", name=re.compile("fade"))).to_have_count(0)
    p.locator(".desk-panel-close").click()
    closed(p)


def test_a_blend_made_while_the_desk_is_open_brings_cuffs_and_taken_off_takes_them(browser):
    """The real order: the desk open first, the blend made after, in a
    channel's panel, and taken off again."""
    with Served(save=True, pedals=True) as s:
        page = mix_page(browser, s)
        p = page.page
        expect(lane(p, "board")).to_have_attribute("aria-hidden", "true")
        expect(strip(p, "board").get_by_role("slider", name=re.compile("fade"))).to_have_count(0)
        blend_made(p, True)
        assert midi_of(s)["controls"] == [{"control": "pedal", "blend": ["board", "vocal"]}]
        expect(cuff(p, "board", "end")).to_have_attribute("aria-valuenow", "100")
        expect(cuff(p, "vocal", "start")).to_have_attribute("aria-valuenow", "0")
        expect(lane(p, "vocal")).to_have_class(re.compile(r"\bcuffed\b"))
        blend_made(p, False)
        expect(strip(p, "vocal").get_by_role("slider", name=re.compile("fade"))).to_have_count(0)
        expect(lane(p, "vocal")).to_have_attribute("aria-hidden", "true")
        page.close()


LANES = {f"lane {i}": f".desk-mix-frame > .desk-strip:nth-child({i}) .desk-fader-cuffs" for i in (1, 2)}
MIX = {
    "mix count": ".desk-mix-count",
    "mix frame": ".desk-mix-frame",
    **{f"{part} {i}": f".desk-mix-frame > .desk-strip:nth-child({i}) {sel}"
       for i in (1, 2) for part, sel in (("name", ".desk-strip-name"), ("fader", ".desk-fader"),
                                         ("well", ".desk-strip-db"), ("More", ".desk-strip-more"))},
    **LANES,
}


def test_nothing_moves_as_cuffs_come_and_go(browser):
    with Served(save=True, pedals=True) as s:
        page = mix_page(browser, s)
        p = page.page
        hold = assert_holds(p, {**OUTSIDE, **MIX}, {"a blend made": (lambda p: blend_made(p, True),
                                                                     lambda p: blend_made(p, False))})
        assert hold.never_seen == []
        page.close()


def test_nothing_moves_as_a_cuff_is_dragged_and_play_and_edit_come(browser, three_blended):
    s = three_blended
    page = mix_page(browser, s, channels=("board", "vocal", "keys"))
    p = page.page
    start = {"cuff start": '.desk-strip[data-channel="board"] .desk-cuff-start'}
    end = {"cuff end": '.desk-strip[data-channel="board"] .desk-cuff-end'}

    def dragged(p):
        cuff_drag(p, cuff(p, "board", "end"), "board", 35)
        until(lambda: fades(s, "board") != [0, 60])

    def back(p):
        cuff(p, "board", "end").focus()
        n = fades(s, "board")[1]
        p.keyboard.press("PageUp")
        p.keyboard.press("PageUp")
        until(lambda: fades(s, "board")[1] == n + 20)
        target = 60 - (n + 20)
        for _ in range(abs(target)):
            p.keyboard.press("ArrowUp" if target > 0 else "ArrowDown")
        until(lambda: fades(s, "board") == [0, 60])
        p.locator(".desk-mix-count").click()  # the focus off the cuff, its percent away

    def play(p):
        p.locator(".desk-play").click()
        expect(cuff(p, "board", "end")).to_have_attribute("aria-disabled", "true")

    def shown(p):
        cuff(p, "board", "end").hover()
        expect(cuff(p, "board", "end").locator(".desk-cuff-pct")).to_be_visible()

    def unhovered(p):
        p.mouse.move(1, 1)
        expect(cuff(p, "board", "end").locator(".desk-cuff-pct")).to_be_hidden()

    hold = assert_holds(p, {**OUTSIDE, **MIX, **start}, {"a cuff dragged": (dragged, back)})
    assert hold.never_seen == []
    hold = assert_holds(p, {**OUTSIDE, **MIX, **start, **end}, {"Play": (play, edit), "a percent shown": (shown, unhovered)})
    assert hold.never_seen == []
    page.close()


# --------------------------------------------------------------------------- #
# Reload, in Chromium
# --------------------------------------------------------------------------- #

def reload_posts(p):
    sent = []
    p.on("request", lambda r: sent.append(r.post_data_json)
         if r.method == "POST" and r.url.endswith("/rig/reload") else None)
    return sent


def rkey(p):
    return chan_key(p, "reload")


def rwell(p):
    return p.locator(".desk-chan-reload-well")


def line(p):
    return p.locator(".desk-msg-text")


def add_keys_channel(s):
    s.lifecycle.how["electric_board"] = ("restart", [{"code": "track_added", "detail": "track 'keys'"}])
    path_of(s).write_text(path_of(s).read_text().replace("master:\n", KEYS_CHANNEL))


SLOW = 12000  # GET /rig/reload is read every 3 s


def test_reload_in_the_panel_plays_a_live_change_at_once_with_the_old_call(browser):
    with Served(save=True) as s:
        page = mix_page(browser, s)
        p = page.page
        sent = reload_posts(p)
        opened(p, "vocal")
        expect(rwell(p)).to_have_text("No change")
        expect(rkey(p)).to_have_text("Reload")
        expect(rkey(p)).to_have_attribute("aria-disabled", "true")
        expect(rkey(p)).to_have_attribute("aria-label", "Reload electric_board: play its file as it is now")
        press_held(p, rkey(p))
        expect(line(p)).to_have_text("No change")
        hand_edit_delay(s, 0.3)
        expect(rwell(p)).to_have_text("Live", timeout=SLOW)
        expect(rwell(p)).to_have_attribute("title", "config/rigs/electric_board.yaml differs from what electric_board "
                                                    "plays: Reload plays it live.")
        expect(rkey(p)).not_to_have_attribute("aria-disabled", "true")
        rkey(p).click()
        expect(line(p)).to_have_text("Reloaded")
        expect(p.locator(".desk-msg")).to_have_attribute("title", re.compile(
            re.escape("Played config/rigs/electric_board.yaml live, with no restart.")))
        assert sent == [{"restart": False, "rig": "electric_board"}], "the old call, asked to say first if it would restart"
        assert reloads(s) == [["switch", "electric_board"]]
        expect(rwell(p)).to_have_text("No change", timeout=SLOW)
        assert "mix: 0.3" in path_of(s).read_text(), "nothing written"
        # One Undo step, as the old Reload's.
        expect(p.locator(".desk-undo")).to_have_attribute("title", re.compile("reload"))
        page.close()


def test_a_reload_that_restarts_asks_on_its_key_and_the_second_press_restarts(browser):
    with Served(save=True) as s:
        page = mix_page(browser, s)
        p = page.page
        sent = reload_posts(p)
        opened(p, "vocal")
        add_keys_channel(s)
        expect(rwell(p)).to_have_text("Restarts", timeout=SLOW)
        rkey(p).click()
        expect(rkey(p)).to_have_text("Restart?")
        expect(rkey(p)).to_have_class(re.compile(r"\barmed\b"))
        expect(rkey(p)).to_have_attribute("aria-label", "Restart? Reload electric_board: play its file as it is now")
        expect(line(p)).to_have_text("Reloading electric_board restarts it (track 'keys'): press Reload again")
        settled(p)
        assert sent == [] and reloads(s) == []
        rkey(p).click()
        expect(line(p)).to_have_text(re.compile(r"^Reloaded"))
        assert sent == [{"restart": True, "rig": "electric_board"}]
        expect(p.locator(".desk-strip[data-channel='keys']")).to_have_count(1)
        expect(rkey(p)).to_have_text("Reload")
        page.close()


def test_an_armed_reload_is_let_go_by_escape_the_focus_another_arm_a_screen_change_play_and_the_file(browser):
    with Served(save=True) as s:
        page = mix_page(browser, s)
        p = page.page
        sent = reload_posts(p)
        opened(p, "vocal")
        add_keys_channel(s)
        expect(rwell(p)).to_have_text("Restarts", timeout=SLOW)

        def arm():
            rkey(p).click()
            expect(rkey(p)).to_have_text("Restart?")

        arm()
        rkey(p).press("Escape")
        expect(rkey(p)).to_have_text("Reload")
        expect(panel(p)).to_be_visible()
        arm()
        chan_key(p, "right").focus()  # the focus leaving it
        expect(rkey(p)).to_have_text("Reload")
        arm()
        chan_key(p, "remove").click()  # another arm
        expect(chan_key(p, "remove")).to_have_text("Sure?")
        expect(rkey(p)).to_have_text("Reload")
        chan_key(p, "remove").press("Escape")
        arm()
        p.evaluate("() => { location.hash = '#rack'; }")
        expect(p.locator("html")).not_to_have_class(re.compile(r"\bon-desk\b"))
        expect(p.locator(".reload-ask")).to_have_count(0)
        p.evaluate("() => { location.hash = '#desk'; }")
        expect(p.locator("html")).to_have_class(re.compile(r"\bon-desk\b"))
        if not panel(p).is_visible():
            opened(p, "vocal")
        expect(rkey(p)).to_have_text("Reload")
        expect(line(p)).not_to_have_text(re.compile("press Reload again"))
        arm()
        p.locator(".desk-play").click()  # Play closes the panel and lets it go
        closed(p)
        expect(line(p)).not_to_have_text(re.compile("press Reload again"))
        edit(p)
        opened(p, "vocal")
        arm()
        # The file put back under it: nothing to reload, and the arm goes.
        s.lifecycle.how.pop("electric_board")
        path_of(s).write_text(RIG_FILE)
        expect(rwell(p)).to_have_text("No change", timeout=SLOW)
        expect(rkey(p)).to_have_text("Reload")
        settled(p)
        assert sent == [] and reloads(s) == []
        page.close()


def test_an_armed_reload_left_alone_is_let_go_after_eight_seconds(browser):
    with Served(save=True) as s:
        page = mix_page(browser, s, arm_ms=None)
        p = page.page
        opened(p, "vocal")
        add_keys_channel(s)
        expect(rwell(p)).to_have_text("Restarts", timeout=SLOW)
        rkey(p).click()
        expect(rkey(p)).to_have_text("Restart?")
        expect(rkey(p)).to_have_text("Reload", timeout=12000)
        expect(line(p)).not_to_have_text(re.compile("press Reload again"))
        assert reloads(s) == []
        page.close()


def test_unsaved_work_is_asked_for_first_and_a_reload_the_agent_asks_about_arms_the_key_again(browser):
    with Served(save=True) as s:
        page = mix_page(browser, s)
        p = page.page
        sent = reload_posts(p)
        opened(p, "vocal")
        hand_edit_delay(s, 0.3)
        status = p.evaluate("""async () => (await fetch('/live/parameter', {method: 'POST', headers: {'content-type':
          'application/json'}, body: JSON.stringify({processor: 'board_send', parameter: 'gain', value: 0.7})})).status""")
        assert status == 200
        expect(rkey(p)).to_have_attribute("title", re.compile("1 unsaved change on electric_board go"), timeout=SLOW)
        rkey(p).click()
        expect(rkey(p)).to_have_text("Drop?")
        expect(line(p)).to_have_text("1 unsaved change on electric_board go: press Reload again to drop it and reload")
        settled(p)
        assert sent == []
        rkey(p).click()
        expect(line(p)).to_have_text(re.compile(r"^Reloaded"))
        assert sent == [{"restart": False, "rig": "electric_board", "discard": True}]
        # The agent says it would restart after all (the page read the file
        # as live): the key arms again with its question, and the rack asks nothing.
        expect(rwell(p)).to_have_text("No change", timeout=SLOW)
        add_keys_channel(s)

        def live_look(route):
            answer = route.fetch()
            body = answer.json()
            if route.request.method == "GET" and body.get("changed"):
                body.update(how="live", why=[])
            route.fulfill(response=answer, json=body)

        p.route("**/rig/reload", live_look)
        expect(rwell(p)).to_have_text("Live", timeout=SLOW)
        rkey(p).click()
        expect(rkey(p)).to_have_text("Restart?")
        expect(line(p)).to_have_text(re.compile(r"^Reloading electric_board restarts it.*: press Reload again$"))
        assert sent[-1] == {"restart": False, "rig": "electric_board"} and len(reloads(s)) == 1
        p.evaluate("() => { location.hash = '#rack'; }")
        expect(p.locator(".zone-status")).to_be_visible()
        expect(p.locator(".reload-ask")).to_have_count(0)
        p.evaluate("() => { location.hash = '#desk'; }")
        p.unroute_all(behavior="wait")
        page.close()


def test_an_agents_restart_question_answered_after_the_panel_closed_is_not_kept_to_be_asked_unseen(browser):
    """Reload pressed, the panel closed while the POST is out, and the agent
    then asks "Restart?": the question goes with its panel. The desk's line
    says nothing was reloaded; nothing is pending; the rack shows no stale
    question, and its own Reload offer (an edit's, made on this page) is back."""
    with Served(save=True) as s:
        page = mix_page(browser, s)
        p = page.page
        sent = reload_posts(p)
        opened(p, "vocal")
        # An edit made here, whose answer the rack offers Reload for.
        chan_key(p, "left").click()
        until(lambda: path_of(s).read_text().index("name: vocal") < path_of(s).read_text().index("name: board"))
        # Then the file changed so that it restarts, but read as live: the
        # first press goes at once, and the agent asks after all.
        add_keys_channel(s)
        held = []

        def look_live_hold_post(route):
            if route.request.method == "POST":
                held.append(route)
                return
            answer = route.fetch()
            body = answer.json()
            if body.get("changed"):
                body.update(how="live", why=[])
            route.fulfill(response=answer, json=body)

        p.route("**/rig/reload", look_live_hold_post)
        expect(rwell(p)).to_have_text("Live", timeout=SLOW)
        rkey(p).click()
        pumped_until(p, lambda: held)
        p.locator("#desk-panel .desk-panel-close").click()
        closed(p)
        held[0].continue_()
        expect(line(p)).to_have_text("Not reloaded")
        expect(p.locator(".desk-msg")).to_have_attribute("title", re.compile(
            r"^Not reloaded\nelectric_board was not reloaded: it restarts \(track 'keys'.*\), and its panel closed before it "
            r"could ask\. Press Reload again to be asked\.$"))
        assert sent == [{"restart": False, "rig": "electric_board"}] and reloads(s) == []
        # Nothing pending: the key, opened again, is the plain Reload, and
        # nothing is armed anywhere.
        opened(p, "vocal")
        expect(rkey(p)).to_have_text("Reload")
        expect(rkey(p)).not_to_have_attribute("aria-disabled", "true")
        expect(rkey(p)).not_to_have_class(re.compile(r"\barmed\b"))
        p.keyboard.press("Escape")
        closed(p)
        # The rack: no question left over, and the edit's Reload offered again.
        p.evaluate("() => { location.hash = '#rack'; }")
        expect(p.locator(".zone-status")).to_be_visible()
        expect(p.locator(".reload-ask")).to_have_count(0)
        expect(p.locator(".reload-offer")).to_be_visible()
        expect(p.locator(".reload-result")).to_contain_text("Not reloaded")
        settled(p)
        assert len(sent) == 1 and reloads(s) == []
        p.evaluate("() => { location.hash = '#desk'; }")
        p.unroute_all(behavior="wait")
        page.close()


def test_play_closes_reloads_panel_and_its_more_is_held_so_nothing_is_sent(browser):
    """What Play does to Reload in the browser: the channel's panel that
    holds it closes, the strip's More that opens it is held, and nothing is
    sent. The key's own hold in Play (the "reload" row, as the old lock
    refuses it) is never on screen, since its panel never shows in Play:
    that is `R.deskReloadKey`'s, held by the unit test above."""
    with Served(save=True) as s:
        page = mix_page(browser, s)
        p = page.page
        sent = reload_posts(p)
        opened(p, "vocal")
        hand_edit_delay(s, 0.3)
        expect(rwell(p)).to_have_text("Live", timeout=SLOW)
        p.locator(".desk-play").click()
        closed(p)
        # The panel holding it opens in Edit only: its More is held.
        press_held(p, more(p, "vocal"))
        expect(line(p)).to_have_text("Edit first")
        settled(p)
        assert sent == []
        page.close()


CHAN = {
    "panel": "#desk-panel", "close": "#desk-panel .desk-panel-close", "panel name": ".desk-panel-name",
    **{f"{k} key": f".desk-chan-{k}" for k in ("apply", "left", "right", "reload", "load", "amp", "remove")},
    "input now": ".desk-chan-now", "reload well": ".desk-chan-reload-well", "goes": ".desk-chan-goes",
}


def test_nothing_moves_in_the_channels_panel_as_the_file_changes_reload_arms_and_plays(browser):
    with Served(save=True) as s:
        page = mix_page(browser, s)
        p = page.page
        opened(p, "vocal")

        def changed(p):
            hand_edit_delay(s, 0.3)
            expect(rwell(p)).to_have_text("Live", timeout=SLOW)

        def put_back(p):
            path_of(s).write_text(RIG_FILE)
            expect(rwell(p)).to_have_text("No change", timeout=SLOW)

        def armed(p):
            add_keys_channel(s)
            expect(rwell(p)).to_have_text("Restarts", timeout=SLOW)
            rkey(p).click()
            expect(rkey(p)).to_have_text("Restart?")

        def disarmed(p):
            rkey(p).press("Escape")
            expect(rkey(p)).to_have_text("Reload")
            s.lifecycle.how.pop("electric_board")
            put_back(p)

        def played(p):
            hand_edit_delay(s, 0.4)
            expect(rwell(p)).to_have_text("Live", timeout=SLOW)
            rkey(p).click()
            expect(line(p)).to_have_text("Reloaded")
            expect(rwell(p)).to_have_text("No change", timeout=SLOW)

        hold = assert_holds(p, {**OUTSIDE, **CHAN}, {"the file changed": (changed, put_back), "Reload armed": (armed, disarmed),
                                                     "a reload played": played})
        assert hold.never_seen == []
        for k in ("reload", "remove", "load"):
            assert chan_key(p, k).bounding_box()["height"] >= 44
        page.close()


# --------------------------------------------------------------------------- #
# The visualiser's settings, in Chromium
# --------------------------------------------------------------------------- #

def vis_desk(browser, s, edit_=True):
    page = mix_page(browser, s, edit=edit_)
    p = page.page
    p.locator(".desk-load-well").click()
    expect(panel(p)).to_have_attribute("aria-label", "Help")
    expect(p.locator(".desk-hit[data-opener='load']")).to_have_attribute("aria-expanded", "true")
    expect(vis(p)).to_be_visible()
    expect(switch(p)).to_have_attribute("aria-checked", "false")
    return page


def vis(p):
    return p.locator("#desk-panel .desk-lib-visualiser")


def switch(p):
    return vis(p).get_by_role("switch", name="Visualiser")


def vstate(p):
    return p.evaluate("() => window.sushiRigVisualiser()")


def stored(p):
    return p.evaluate("() => JSON.parse(localStorage.getItem('sushi-rig.visualiser'))")


def test_the_load_plate_opens_help_where_the_visualisers_settings_are_each_a_word_or_two(browser):
    with Served() as s:
        page = vis_desk(browser, s)
        p = page.page
        v = vis(p)
        expect(v.locator("h3")).to_have_text("Visualiser")
        # Its words: each a word or two in sentence case; the detail in titles.
        labels = [switch(p).inner_text()] + v.locator(".label").all_inner_texts() + [v.locator(".desk-vis-show").inner_text()]
        assert labels == ["Visualiser", "Idle time", "Input", "Channel", "Look", "Show now"]
        assert all(sentence(x) for x in labels)
        for el in [switch(p), v.locator(".desk-vis-show"), *[v.locator(".desk-vis-field").nth(i) for i in range(4)]]:
            assert len(el.get_attribute("title") or "") > 20
        # Every control a thumb high.
        for el in [switch(p), v.locator(".desk-vis-show"), v.locator("[name=desk-vis-idle]"), v.locator("[name=desk-vis-input]"),
                   v.locator("[name=desk-vis-channel]"), v.locator("[name=desk-vis-look]")]:
            assert el.bounding_box()["height"] >= 44
        expect(v.locator("[name=desk-vis-channel]")).to_be_disabled()
        expect(v.locator("[name=desk-vis-idle]")).to_have_value("10")
        # The plate's well keeps its words; its key's title says what it opens.
        expect(p.locator(".desk-load-value")).to_have_text(re.compile(r"^\d+%$"))
        expect(p.locator(".desk-hit[data-opener='load']")).to_have_attribute(
            "title", re.compile(r"\nHelp: the user guide, and the visualiser's settings\.\nOpen: press to close\.$"))
        # The plate again closes it; the keyboard's key opens it.
        p.locator(".desk-load-well").click()
        expect(panel(p)).to_be_hidden()
        p.locator(".desk-hit[data-opener='load']").focus()
        p.keyboard.press("Enter")
        expect(panel(p)).to_have_attribute("aria-label", "Help")
        page.close()


def test_a_setting_changed_on_the_desk_is_the_old_pages_and_the_other_way_round(browser):
    with Served() as s:
        page = vis_desk(browser, s)
        p = page.page
        v = vis(p)
        switch(p).click()
        expect(switch(p)).to_have_attribute("aria-checked", "true")
        assert stored(p)["on"] is True and vstate(p)["on"] is True
        idle = v.locator("[name=desk-vis-idle]")
        idle.fill("30")
        idle.press("Enter")
        until(lambda: stored(p)["idle"] == 30)
        idle.fill("2")  # under the least: the least, as the line keeps it
        idle.press("Enter")
        expect(idle).to_have_value("3")
        until(lambda: stored(p)["idle"] == 3)
        idle.fill("")  # no number: the setting stays, and is shown again
        idle.press("Enter")
        expect(idle).to_have_value("3")
        idle.fill("30")
        idle.press("Enter")
        until(lambda: stored(p)["idle"] == 30)
        v.locator("[name=desk-vis-look]").select_option("random-eq")
        until(lambda: stored(p)["look"] == "random-eq")
        assert vstate(p)["look"] == "random-eq" and vstate(p)["idle"] == 30
        # The old page's foot line shows the same, in this page and after a reload.
        p.evaluate("() => { location.hash = '#rack'; }")
        expect(p.locator("#visualiser-on")).to_be_checked()
        expect(p.locator("#visualiser-idle")).to_have_value("30")
        expect(p.locator("#visualiser-look")).to_have_value("random-eq")
        # And a change there shows on the desk.
        p.locator("#visualiser-on").uncheck()
        p.locator("#visualiser-look").select_option("random-mono")
        p.evaluate("() => { location.hash = '#desk'; }")
        if not vis(p).is_visible():
            p.locator(".desk-load-well").click()
        expect(switch(p)).to_have_attribute("aria-checked", "false")
        expect(vis(p).locator("[name=desk-vis-look]")).to_have_value("random-mono")
        p.reload()
        expect(p.locator(".desk-rig-word")).to_have_text(re.compile(r"^Up "))
        p.locator(".desk-load-well").click()
        expect(vis(p).locator("[name=desk-vis-look]")).to_have_value("random-mono")
        expect(vis(p).locator("[name=desk-vis-idle]")).to_have_value("30")
        page.close()


# Holds screensaver.js's word (its "sushi-rig:visualiser") from the desk
# until the desk first asks for it, so Help opens before its first answer:
# the answer then comes inside the render that drew Help.
UNANSWERED = """
window.sushiRigVisHeld = 0;
let holding = true;
document.addEventListener('sushi-rig:visualiser-set', () => { holding = false; }, true);
document.addEventListener('sushi-rig:visualiser', (event) => {
  if (holding) { window.sushiRigVisHeld += 1; event.stopImmediatePropagation(); }
}, true);
"""


def test_help_opened_before_the_visualisers_first_answer_draws_it_after_the_render_not_inside_it(browser):
    with Served() as s:
        page = mix_page(browser, s)
        p = page.page
        p.add_init_script(UNANSWERED)
        p.evaluate("() => localStorage.setItem('sushi-rig.visualiser', JSON.stringify({ on: false, idle: 42 }))")
        p.reload()
        expect(p.locator(".desk-strip:not(.desk-strip-blank)")).to_have_count(2)
        until(lambda: p.evaluate("() => window.sushiRigVisHeld") > 0)
        assert p.evaluate("() => window.sushiRigNestedRenders()") == 0
        p.locator(".desk-load-well").click()
        expect(vis(p)).to_be_visible()
        # The answer drawn: the setting kept, not the default.
        expect(vis(p).locator("[name=desk-vis-idle]")).to_have_value("42")
        assert p.evaluate("() => window.sushiRigNestedRenders()") == 0, "a render ran inside another"
        page.close()


def test_show_now_asks_the_visualiser_to_start_and_its_note_says_why_not(browser):
    with Served() as s:
        page = vis_desk(browser, s, edit_=False)  # live in Play
        p = page.page
        before = vstate(p)["attempts"]
        vis(p).locator(".desk-vis-show").click()
        until(lambda: vstate(p)["attempts"] > before and vstate(p)["phase"] == "off")
        note = vis(p).locator(".desk-vis-note")
        expect(note).not_to_have_text("—")
        expect(note).to_have_attribute("title", re.compile(r"^Off"))
        assert note.inner_text() == p.locator(".visualiser-note").text_content()
        # In Play, the settings change too: they are this browser's, not the rig's.
        switch(p).click()
        expect(switch(p)).to_have_attribute("aria-checked", "true")
        assert stored(p)["on"] is True
        page.close()


def test_choosing_an_input_asks_the_browser_for_its_names_as_the_old_line_does(browser):
    with Served() as s:
        page = vis_desk(browser, s)
        p = page.page
        p.evaluate("""() => { window.enumerated = 0; const real = navigator.mediaDevices.enumerateDevices.bind(navigator.mediaDevices);
          navigator.mediaDevices.enumerateDevices = async () => { window.enumerated++;
            return [{kind: 'audioinput', deviceId: 'mic1', label: 'Desk mic'}, {kind: 'audioinput', deviceId: 'blank', label: ''}]; }; }""")
        pick = vis(p).locator("[name=desk-vis-input]")
        pick.focus()
        until(lambda: p.evaluate("() => window.enumerated") >= 1)
        expect(pick.locator("option")).to_have_text(["Automatic", "Desk mic"])
        pick.select_option("mic1")
        until(lambda: (stored(p)["input"] or {}).get("deviceId") == "mic1")
        assert stored(p)["input"] == {"deviceId": "mic1", "label": "Desk mic"}
        channel = vis(p).locator("[name=desk-vis-channel]")
        expect(channel).to_be_enabled()
        channel.select_option("1")
        until(lambda: stored(p)["channel"] == 1)
        pick.select_option("")
        until(lambda: stored(p)["input"] is None and stored(p)["channel"] is None)
        expect(channel).to_be_disabled()
        page.close()


VIS = {
    "panel": "#desk-panel", "close": "#desk-panel .desk-panel-close", "help tab": '.desk-panel-tab[data-tab="help"]',
    "guide first": "#desk-panel .desk-help-item:first-child .desk-help-link",
    "guide last": "#desk-panel .desk-help-item:last-child .desk-help-link",
    "switch": "#desk-panel .desk-vis-on", "idle": "#desk-panel .desk-vis-idle", "show": "#desk-panel .desk-vis-show",
    "input": "#desk-panel .desk-vis-pick[name=desk-vis-input]", "channel": "#desk-panel .desk-vis-pick[name=desk-vis-channel]",
    "look": "#desk-panel .desk-vis-pick[name=desk-vis-look]", "note": "#desk-panel .desk-vis-note",
    "load plate": '.desk-plate[aria-label="Load"]', "load well": ".desk-load-well",
}


def test_nothing_moves_in_help_as_each_setting_changes_and_play_comes(browser):
    with Served() as s:
        page = vis_desk(browser, s)
        p = page.page
        v = vis(p)

        def on(p):
            switch(p).click()
            expect(switch(p)).to_have_attribute("aria-checked", "true")

        def off(p):
            switch(p).click()
            expect(switch(p)).to_have_attribute("aria-checked", "false")

        def look(value):
            def go(p):
                v.locator("[name=desk-vis-look]").select_option(value)
                until(lambda: stored(p)["look"] == value)
            return go

        def idle(n):
            def go(p):
                v.locator("[name=desk-vis-idle]").fill(str(n))
                v.locator("[name=desk-vis-idle]").press("Enter")
                until(lambda: stored(p)["idle"] == n)
                p.locator(".desk-mix-count").click()
            return go

        def shown_now(p):
            n = vstate(p)["attempts"]
            v.locator(".desk-vis-show").click()
            until(lambda: vstate(p)["attempts"] > n)
            expect(v.locator(".desk-vis-note")).not_to_have_text("—")

        def play(p):
            p.locator(".desk-play").click()
            expect(p.locator(".desk-play")).to_have_class(re.compile(r"\blit\b"))

        hold = assert_holds(p, {**OUTSIDE, **VIS}, {
            "on": (on, off), "a look by name": (look(v.locator("[name=desk-vis-look] option").nth(5).get_attribute("value")),
                                                look("random")),
            "idle of 600": (idle(600), idle(10)), "Show now": shown_now, "Play": (play, edit)})
        assert hold.never_seen == []
        page.close()


# --------------------------------------------------------------------------- #
# The amp's bar, in Chromium
# --------------------------------------------------------------------------- #

def test_the_amps_bar_holds_the_model_and_load_asks_restart_at_its_end(browser):
    with Served(amp=True) as s:
        page = amp_desk(browser, s)
        p = page.page
        amp_drawn(p)
        amp_opened(p)
        a = amp_panel(p)
        bar = a.get_by_role("combobox", name="Amp model")
        load = a.locator(".desk-amp-load")
        expect(bar.locator("option:checked")).to_have_text("Clean Room")
        expect(bar).not_to_have_class(re.compile(r"\bchosen\b"))
        bar.select_option(label="Edge")
        expect(bar).to_have_class(re.compile(r"\bchosen\b"))
        expect(bar).to_have_attribute("title", re.compile(r"^Chosen: Edge, not loaded yet\. Playing: Clean Room\.\n"))
        load.click()
        expect(load).to_have_text("Restart?")
        # Choosing the one playing again is choosing none: the arm goes, Load has nothing.
        bar.select_option(label="Clean Room")
        expect(load).to_have_text("Load")
        expect(load).to_have_attribute("aria-disabled", "true")
        expect(bar).not_to_have_class(re.compile(r"\bchosen\b"))
        settled(p)
        assert s.amp.restarts == []
        bar.select_option(label="Edge")
        load.click()
        load.click()
        until(lambda: s.amp.restarts)
        expect(bar.locator("option:checked")).to_have_text("Edge")
        expect(bar.locator("option")).to_have_text(["Clean Room", "Edge", "Slow Tape (cannot be played here)"])
        page.close()


def test_the_model_notes_show_a_chevron_that_turns_as_they_open_and_the_notes_show(browser):
    with Served(amp=True) as s:
        page = amp_desk(browser, s)
        p = page.page
        amp_drawn(p)
        amp_opened(p)
        about = amp_panel(p).locator(".desk-amp-about")
        summary = about.locator("summary")
        expect(summary).to_have_text("Model notes")

        def marker():
            return summary.evaluate("""(el) => { const m = getComputedStyle(el, '::before');
              return {content: m.content, display: m.display, width: m.width, height: m.height,
                      border: m.borderRightWidth, transform: m.transform}; }""")

        shut = marker()
        assert shut["content"] == '""' and shut["display"] != "none", shut
        assert (shut["width"], shut["height"], shut["border"]) == ("7px", "7px", "2px"), shut
        expect(about.locator("pre")).to_be_hidden()
        box = summary.bounding_box()
        summary.click()
        expect(about).to_have_attribute("open", "")
        expect(about.locator("pre")).to_be_visible()
        expect(about.locator("pre")).not_to_have_text("")
        shown = marker()
        assert shown["transform"] != shut["transform"], "the chevron turns as they open"
        assert {k: shown[k] for k in ("content", "width", "height")} == {k: shut[k] for k in ("content", "width", "height")}
        assert summary.bounding_box() == box, "the summary keeps its place and size"
        summary.click()
        expect(about.locator("pre")).to_be_hidden()
        assert marker()["transform"] == shut["transform"]
        page.close()


AMP_PANEL = {
    "panel": "#desk-panel", "close": "#desk-panel .desk-panel-close", "panel name": ".desk-panel-name",
    "bar": ".desk-amp .desk-amp-bar", "load": ".desk-amp .desk-amp-load",
    **{f"level {i}": f".desk-amp-levels .desk-dial-pair:nth-child({i + 1}) .desk-dial" for i in range(2)},
    "quality": ".desk-amp-fixed", "notes": ".desk-amp .desk-amp-about summary",
}


def test_nothing_moves_in_the_amps_panel_as_a_model_is_chosen_and_load_arms(browser):
    with Served(amp=True) as s:
        page = amp_desk(browser, s)
        p = page.page
        amp_drawn(p)
        amp_opened(p)
        a = amp_panel(p)
        bar = a.get_by_role("combobox", name="Amp model")
        load = a.locator(".desk-amp-load")

        def chosen(p):
            bar.select_option(label="Edge")
            expect(bar).to_have_class(re.compile(r"\bchosen\b"))

        def none(p):
            bar.select_option(label="Clean Room")
            expect(bar).not_to_have_class(re.compile(r"\bchosen\b"))

        def armed(p):
            chosen(p)
            load.click()
            expect(load).to_have_text("Restart?")

        def let_go(p):
            load.press("Escape")
            expect(load).to_have_text("Load")
            none(p)

        long = "A model whose file name is far longer than the bar it is shown in"

        def long_named(p):
            (s.amp.root / "amp" / "models" / f"{long}.nam").write_bytes(
                (s.amp.root / "amp" / "models" / "Edge.nam").read_bytes())
            p.locator(".desk-panel-close").click()
            amp_opened(p)
            bar.select_option(label=long)
            expect(bar).to_have_class(re.compile(r"\bchosen\b"))

        def busy(route):
            answer = route.fetch()
            body = answer.json()
            body["agent"]["busy"] = "restart"
            route.fulfill(response=answer, json=body)

        def agent_busy(p):
            # While the agent is busy the amp is not read: the bar says the
            # unit's words and cannot be chosen from, Load is put away, and
            # neither moves.
            p.route("**/health", busy)
            expect(bar).to_be_disabled()
            expect(load).to_be_hidden()

        def agent_free(p):
            p.unroute_all(behavior="wait")
            expect(bar).to_be_enabled()
            expect(load).to_be_visible()

        hold = assert_holds(p, {**OUTSIDE, **AMP_PANEL}, {"a model chosen": (chosen, none), "Load armed": (armed, let_go),
                                                          "a long name chosen": (long_named, none)})
        assert hold.never_seen == []
        # The agent busy: Load is put away in its own room and the bar keeps
        # its box. (The levels are emptied meanwhile, as before this change:
        # not held here.)
        was = load.bounding_box()
        bar_only = {k: v for k, v in AMP_PANEL.items() if k in ("panel", "close", "panel name", "bar")}
        hold = assert_holds(p, {**OUTSIDE, **bar_only}, {"the agent busy": (agent_busy, agent_free)})
        assert hold.never_seen == []
        agent_busy(p)
        assert load.bounding_box() == was
        agent_free(p)
        assert bar.bounding_box()["height"] >= 44 and load.bounding_box()["height"] >= 44
        page.close()
