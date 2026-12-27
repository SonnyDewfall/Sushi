"""The desk's mix (`#desk`, the UI plan of 2 Dec 2026, its pull request 9;
the review's observations 15, 16, 18 and 50): the Mix plate, a strip per
channel of the running rig, two in sight, each its name, a vertical fader,
its level in a well and More; and the panel More opens over the rack with
the channel's input, order, load and remove.

Three parts, as test_ui_desk_panel.py is laid out. First rig.js's decisions
(`R.deskFader`, `R.deskFaderAt`, `R.deskFaderDb`, `R.volumeKey`,
`R.deskMix*`, `R.deskChannelMore`, `R.deskChannelKeys`, `R.deskArmPress`,
`R.deskPanelKept` with a channel), imported into a bare page. Then the plate
and the panel in Chromium at 1280x800 against a real agent over the
stand-in rig (`ui_fake`), with a checkout whose rig file the agent's real
routes write where a test needs one: one, two, three and six channels; the
fader's keys sending what the old strip's fader sends, POST for POST; a
drag sent as it goes and one Undo step; Play holding the faders and More,
saying "Edit first", with Mute and Master still live; the panel for a
channel opened, closed by Close, Escape, Play and its channel going, the
focus going in and coming back, and told apart from a plugin's; Change
input, Left, Load and Remove making the old strip's calls; Remove asking on
its own key, armed, confirmed, let go by time, Escape and the focus
leaving, and armed again by a refusal a second press answers; and the
focus kept through redraws. Last, `assert_holds`, strict defaults, over the
plate through a fader moved, a value from -60 to +6, Play and Edit, the
panel, Remove armed, a long channel name, and one, three and six channels.

Not here: the real rig, a pedal on a real board, a touch screen, and the
blend's cuffs on a fader (the plan's pull request 12; their place is kept).
A plugin and a channel of the same name cannot be made on the stand-in
(Sushi's processors and tracks share one namespace, and so does the fake),
so the panel's key telling them apart is shown in rig.js, and in Chromium
as a channel's panel and a plugin's each leaving the other's More closed.
"""

from __future__ import annotations

import re
import time

import pytest
import yaml

pytest.importorskip("aiohttp")

from layout_hold import assert_holds  # noqa: E402
from old_rack_values import RECORDED, plain  # noqa: E402
from test_ui import Page, blank, browser, expect, rigjs, served  # noqa: E402,F401
from test_ui_channel_load import SPARE  # noqa: E402
from test_ui_desk import DESK, LONG_ARM_MS, until  # noqa: E402
from test_ui_desk_keys import calls, drag  # noqa: E402
from test_ui_desk_left import press_held, settled  # noqa: E402
from test_ui_reload import hand_edit_delay  # noqa: E402
from ui_fake import RIG_FILE, Served  # noqa: E402

from sushi_rig import agent_client  # noqa: E402
from sushi_rig.rigfile import gain_to_level, level_to_gain  # noqa: E402

SPARE = RIG_FILE.replace("name: electric_board", "name: spare").replace("- name: board", "- name: lead")
LONG_CHANNEL = "a_vocal_channel_with_a_very_long_name"
# The vocal's mute on b, and the board's delay on a, which a removal of
# the vocal keeps (the old test_ui_channel_remove.py's map).
MAPPED = RIG_FILE + "midi:\n  controller: fbv\n  controls:\n  - {control: b, mute: vocal}\n  - {control: a, bypass: board/delay}\n"

# --------------------------------------------------------------------------- #
# rig.js: the decisions
# --------------------------------------------------------------------------- #


def test_the_faders_scale_is_the_old_strips(blank):
    """The old strip's slider runs -61 (the -inf notch) to +6 in steps of
    0.1, sticky at whole dB; the desk's fader is the same scale over its
    travel, and its keys are the old fader's (`R.volumeKey`, which that
    fader now uses too)."""
    out = rigjs(blank, """
      const at = [-Infinity, -60, -6, 0, 6, 9, null].map((db) => R.deskFaderAt(db));
      const back = [0, 1, R.deskFaderAt(-6), R.deskFaderAt(-6.3), R.deskFaderAt(-12.04)].map((p) => R.deskFaderDb(p));
      const sticky = R.deskFaderDb(R.deskFaderAt(-5.8), 6, -6);
      const keys = ['ArrowUp', 'ArrowRight', 'ArrowDown', 'ArrowLeft', 'PageUp', 'PageDown', 'Home', 'End', 'a']
        .map((k) => R.volumeKey(k, -6));
      return {at, back: back.map((b) => [String(b.db), b.held]), sticky, keys: keys.map((k) => k && [String(k.db), !!k.unchanged]),
        fine: R.volumeKey('ArrowUp', -6, {shift: true}).db, overTop: R.volumeKey('End', 8), upOverTop: R.volumeKey('ArrowUp', 8),
        fromOff: R.volumeKey('ArrowUp', -Infinity).db,
        text: [0, -6, 3.25, -0.04, -Infinity, null, -60].map((db) => R.deskDbText(db))};""")
    assert out["at"][0] == 0 and out["at"][4] == 1 and out["at"][5] == 1 and out["at"][6] == 0
    assert out["at"][1] == pytest.approx(1 / 67) and out["at"][2] == pytest.approx(55 / 67)
    assert out["back"] == [["-Infinity", None], ["6", 6], ["-6", -6], ["-6.3", None], ["-12", -12]]
    assert out["sticky"] == {"db": -6, "held": -6}, "a drag held at a whole dB stays there, as the old slider's"
    assert out["keys"] == [["-5.5", False], ["-5.5", False], ["-6.5", False], ["-6.5", False], ["-1", False],
                           ["-11", False], ["-Infinity", False], ["6", False], None]
    assert out["fine"] == pytest.approx(-5.95)
    assert out["overTop"]["unchanged"] is True and out["upOverTop"]["unchanged"] is True, "never down to the top by a key"
    assert out["fromOff"] == -60
    assert out["text"] == ["+0.0", "−6.0", "+3.3", "+0.0", "−∞", "—", "−60.0"]


def test_a_fader_is_held_in_play_and_off_where_it_cannot_be_set(blank):
    out = rigjs(blank, """return {
        edit: R.deskFader('vocal', {db: -6}), play: R.deskFader('vocal', {db: -6, locked: true}),
        none: R.deskFader('vocal', {live: false}), driven: R.deskFader('vocal', {db: -6, driven: 'b'}),
        over: R.deskFader('vocal', {db: 9}),
        rules: ['channel_volume', 'channel_panel', 'input', 'move_channel', 'load_channel', 'remove_channel']
          .map((a) => R.playRule(a)),
        mute: R.playHeld(true, 'mute'), master: R.playHeld(true, 'master')};""")
    assert out["edit"]["held"] is None and out["edit"]["off"] is None
    assert out["edit"]["text"] == "−6.0" and out["edit"]["valuetext"] == "−6.0 dB" and out["edit"]["aria"] == "vocal volume"
    assert out["edit"]["title"].startswith("vocal volume: −6.0 dB\n-∞, then -60 to +6 dB: drag, scroll, or the arrow keys")
    assert out["play"]["held"]["text"] == "Edit first"
    assert out["play"]["title"] == "vocal volume: −6.0 dB\n" + out["play"]["held"]["title"]
    assert out["none"]["off"] == {"text": "No rig", "title": "No rig is up to set it on."} and out["none"]["text"] == "—"
    assert out["driven"]["off"]["text"] == "Pedal sets it" and out["driven"]["off"]["title"].startswith("Driven by b, a MIDI blend")
    assert out["over"]["at"] == 1 and "over the 6.0 dB it now stops at" in out["over"]["title"]
    assert out["rules"] == ["held"] * 6
    # Mute and the master are not held: the one rule's own rows.
    assert out["mute"] is None and out["master"] is None


def test_strips_fill_two_places_and_count_the_rest(blank):
    out = rigjs(blank, """
      const model = {tracks: [{name: 'board', send: {name: 'board_send'}}, {name: 'vocal', send: {name: 'vocal_send'}},
        {name: 'keys', send: {name: 'keys_send'}}, {name: 'master', isMaster: true, send: null}]};
      const three = R.deskMixChannels(model);
      return {three, none: R.deskMixChannels(null), slots: [R.deskMixSlots([]), R.deskMixSlots(three.slice(0, 1)),
        R.deskMixSlots(three)].map((s) => s.map((c) => c && c.name)),
        count: [0, 1, 2, 3, 6].map((n) => R.deskMixCount(Array.from({length: n}, (_, i) => ({name: String(i)}))))};""")
    assert out["three"] == [{"name": "board", "send": "board_send"}, {"name": "vocal", "send": "vocal_send"},
                            {"name": "keys", "send": "keys_send"}]
    assert out["none"] == []
    assert out["slots"] == [[None, None], ["board", None], ["board", "vocal", "keys"]]
    assert [c["label"] for c in out["count"]] == ["", "", "", "+1 more", "+4 more"]
    assert out["count"][4]["title"] == "6 channels, 2 in sight: the mix scrolls sideways to show the rest."


def test_a_channels_more_and_the_panel_kept_by_its_kind_and_name(blank):
    out = rigjs(blank, """
      const now = (o) => ({locked: false, run: 'r1', tab: 'board', names: ['overdrive', 'vocal'], channels: ['board', 'vocal'], ...o});
      const channel = {kind: 'channel', name: 'vocal', run: 'r1'};
      const plugin = {kind: 'plugin', name: 'vocal', tab: 'board', run: 'r1'};
      return {
        more: [R.deskChannelMore('vocal'), R.deskChannelMore('vocal', {open: true}), R.deskChannelMore('vocal', {locked: true, open: true})],
        kept: R.deskPanelKept(channel, now({})), otherTab: R.deskPanelKept(channel, now({tab: 'vocal'})),
        gone: R.deskPanelKept(channel, now({channels: ['board']})), play: R.deskPanelKept(channel, now({locked: true})),
        rig: R.deskPanelKept(channel, now({run: 'r2'})), unread: R.deskPanelKept(channel, now({run: null})),
        pluginGone: R.deskPanelKept(plugin, now({names: ['overdrive']})),
        pluginTab: R.deskPanelKept(plugin, now({tab: 'vocal'})),
        pluginStays: R.deskPanelKept(plugin, now({channels: []})),
        oldShape: R.deskPanelKept({name: 'overdrive', tab: 'board', run: 'r1'}, now({})),
        unknown: R.deskPanelKept({kind: 'rig', name: 'vocal', run: 'r1'}, now({})),
        shows: [R.deskPanelShows(channel, 'channel', 'vocal'), R.deskPanelShows(channel, 'plugin', 'vocal'),
          R.deskPanelShows(plugin, 'plugin', 'vocal'), R.deskPanelShows(plugin, 'channel', 'vocal'),
          R.deskPanelShows({name: 'vocal'}, 'plugin', 'vocal'), R.deskPanelShows(null, 'plugin', 'vocal')],
      };""")
    edit, opened, play = out["more"]
    assert edit == {"label": "More", "held": None, "open": False, "aria": "vocal: input, order, load, remove",
                    "title": "Input, order, load, remove"}
    assert opened["open"] is True and opened["title"] == "Input, order, load, remove\nOpen: press to close."
    assert play["held"]["text"] == "Edit first" and play["open"] is False
    assert play["title"] == "Input, order, load, remove\n" + play["held"]["title"]
    # A channel's is kept whatever the rack's tab, until Play, another run or its channel going.
    assert out["kept"] == out["otherTab"] == out["unread"] == {"kind": "channel", "name": "vocal", "run": "r1"}
    for gone in ("gone", "play", "rig", "pluginGone", "pluginTab", "unknown"):
        assert out[gone] is None, gone
    # A plugin named as a channel is kept by the plugins, not the channels;
    # step 7's key, with no kind, is a plugin's as it was.
    assert out["pluginStays"]["kind"] == "plugin"
    assert out["oldShape"] == {"name": "overdrive", "tab": "board", "run": "r1"}
    assert out["shows"] == [True, False, True, False, True, False]


def test_the_channels_keys_say_what_they_do_and_remove_asks_on_its_own_key(blank):
    out = rigjs(blank, """
      const filed = [{name: 'board', input: 'guitar-in', width: 'mono', plugins: ['a']},
                     {name: 'vocal', input: 'vocal-in', width: 'mono', plugins: ['vocal_delay']}];
      const keys = (o) => R.deskChannelKeys('vocal', {rig: 'r', filed, ...o});
      const arm = (which, what) => ({key: R.deskArmKey(which, 'vocal'), what});
      const widths = [{width: 'mono', ok: true}, {width: 'stereo', ok: true}];
      return {
        press: [R.deskArmPress(null, 'a'), R.deskArmPress({key: 'a'}, 'a'), R.deskArmPress({key: 'b'}, 'a')],
        rest: keys({}),
        armed: keys({arm: arm('remove', 'sure')}).remove,
        otherChannel: keys({arm: {key: R.deskArmKey('remove', 'board'), what: 'sure'}}).remove,
        restart: keys({arm: arm('remove', 'restart')}).remove,
        midi: keys({arm: arm('remove', 'midi'), removeResult: {ok: false, channel: 'vocal', midi: 'b', offer: {dropMidi: true}}}).remove,
        discard: keys({arm: arm('remove', 'discard')}).remove,
        play: keys({locked: true}),
        last: R.deskChannelKeys('board', {rig: 'r', filed: filed.slice(0, 1)}).remove,
        reading: keys({filed: null}).remove, blocked: keys({blocked: 'No rig file.'}).remove, norig: keys({rig: null}).remove,
        change: keys({draft: {input: 'keys-in', width: 'stereo'}, widths}),
        loadNow: keys({choice: {rig: 'spare', channel: 'lead'}, arm: arm('load', 'sure')}).load,
        loadAsk: keys({choice: {rig: 'spare', channel: 'lead'}, arm: arm('load', 'discard'),
          loadResult: {ok: false, channel: 'vocal', offer: {discard: true}}}).load,
        amp: keys({choice: {rig: 'spare', channel: 'lead'}, withAmp: true, arm: arm('amp', 'restart')}).amp,
        busy: keys({removing: 'vocal'}).remove,
        asks: [R.deskAskOf({ok: false, ask: 'restart', offer: {restart: true}}), R.deskAskOf({ok: false, offer: {dropMidi: true}}),
          R.deskAskOf({ok: false, offer: {discard: true}}), R.deskAskOf({ok: false, offer: null}), R.deskAskOf({ok: true}), R.deskAskOf(null)],
      };""")
    assert out["press"] == ["arm", "act", "arm"]
    rest = out["rest"]
    assert [rest[k]["label"] for k in ("apply", "left", "right", "load", "amp", "remove")] == \
        ["Apply", "Left", "Right", "Load", "With amp", "Remove"], "one or two words a key, sentence case"
    assert rest["apply"]["off"]["text"] == "No change" and rest["right"]["off"]["text"] == "Last"
    assert rest["left"]["off"] is None and rest["load"]["off"]["text"] == "Choose first"
    assert rest["remove"]["armed"] is False and rest["remove"]["off"] is None
    assert rest["remove"]["title"] == "vocal, its chain (vocal_delay) and its send (vocal_send) go. Press twice: a first press asks."
    assert rest["goes"]["words"] == "vocal · 1 plugin" and rest["change"] == {}
    assert out["armed"]["label"] == "Sure?" and out["armed"]["armed"] is True
    assert out["armed"]["tell"] == "Press Remove again to remove vocal and its chain"
    assert out["armed"]["title"] == "Press Remove again to remove vocal and its chain.\nLeft alone, it is not done."
    assert out["otherChannel"]["armed"] is False, "armed by its channel, not its key alone"
    assert (out["restart"]["label"], out["restart"]["tell"]) == ("Restart?", "Removing vocal restarts the rig: press Remove again")
    assert (out["midi"]["label"], out["midi"]["tell"]) == ("Drop?", "MIDI b names vocal: press Remove again to drop it and remove")
    assert out["discard"]["label"] == "Drop?" and out["discard"]["tell"].startswith("Unsaved changes: press Remove again")
    for which in ("apply", "left", "right", "load", "amp", "remove"):
        assert out["play"][which]["held"]["text"] == "Edit first", which
    assert out["last"]["off"]["text"] == "Last channel"
    assert out["reading"]["off"]["text"] == "Reading" and out["blocked"]["off"] == {"text": "No file", "title": "No rig file."}
    assert out["norig"]["off"]["text"] == "No rig"
    assert out["change"]["change"] == {"input": "keys-in", "width": "stereo"} and out["change"]["apply"]["off"] is None
    # Load acts on its first press (Undo takes a load back); only a refusal's offer arms it.
    assert out["loadNow"]["armed"] is False and out["loadNow"]["label"] == "Load"
    assert out["loadAsk"]["armed"] is True and out["loadAsk"]["label"] == "Drop?"
    assert out["amp"]["armed"] is True and out["amp"]["label"] == "Restart?"
    assert out["amp"]["tell"] == "r gains spare's amp and restarts: press With amp again to load"
    assert out["busy"]["busy"] is True and out["busy"]["armed"] is False
    assert out["asks"] == ["restart", "midi", "discard", None, None, None]


def test_a_drag_sends_where_the_shown_tenth_changes_never_a_float_again(blank):
    """Review of #303: the level now is worked back from Sushi's gain, and
    most tenths of a dB do not come back exactly, so `===` sent the same
    level again as a pointer moved across at one height. A drag sends only
    where the well's tenth changes, as the old slider's `input` fires."""
    out = rigjs(blank, """
      const tenths = [];
      for (let i = -610; i <= 60; i++) tenths.push(i / 10);
      const back = (db) => R.volumeDb(R.gainControl(null, 'vocal_send'), R.volumeValueOf(R.gainControl(null, 'vocal_send'), db));
      return {
        inexact: tenths.filter((db) => back(db) !== db).length,
        again: tenths.filter((db) => R.deskFaderMoved(db, back(db))).map(String),
        moved: [R.deskFaderMoved(-12.3, -12.2), R.deskFaderMoved(-12.3, -12.29999999999), R.deskFaderMoved(-Infinity, -Infinity),
          R.deskFaderMoved(-60, -Infinity), R.deskFaderMoved(-6, null)],
      };""")
    assert out["inexact"] > 0, "the case the review found: tenths that do not come back exactly"
    assert out["again"] == [], "no tenth is sent again from its own gain"
    assert out["moved"] == [True, False, False, True, True]


def test_the_panels_keys_wait_for_a_rig_starting_stopping_or_restarting(blank):
    """Review of #303: the old strip's Load… and Remove wait while this page
    starts, stops, switches or restarts a rig (`state.pending`); the panel's
    Load, With amp and Remove do too, saying why. Apply, Left and Right do
    not, as the old strip's do not."""
    out = rigjs(blank, """
      const filed = [{name: 'board', input: 'guitar-in', width: 'mono', plugins: ['a']},
                     {name: 'vocal', input: 'vocal-in', width: 'mono', plugins: ['vocal_delay']}];
      const keys = (o) => R.deskChannelKeys('vocal', {rig: 'r', filed, choice: {rig: 'spare', channel: 'lead'}, withAmp: true,
        draft: {input: 'keys-in', width: 'mono'}, ...o});
      const pick = (k) => Object.fromEntries(['apply', 'left', 'load', 'amp', 'remove'].map((w) => [w, [k[w].busy, k[w].title]]));
      return {restart: pick(keys({lifecycle: {op: 'restart', name: 'r'}})), switching: pick(keys({lifecycle: {op: 'switch', name: 'spare'}})),
        idle: pick(keys({lifecycle: null})),
        armed: keys({lifecycle: {op: 'restart', name: 'r'}, arm: {key: R.deskArmKey('remove', 'vocal'), what: 'sure'}}).remove};""")
    for which in ("load", "amp", "remove"):
        assert out["restart"][which] == [True, "Restarting r…"], which
        assert out["switching"][which] == [True, "Switching to spare…"], which
        assert out["idle"][which][0] is False, which
    for which in ("apply", "left"):
        assert out["restart"][which][0] is False, which
    assert out["armed"]["armed"] is False and out["armed"]["label"] == "Remove", "busy, it is not armed"


def test_an_arm_is_let_go_when_its_key_can_no_longer_act(blank):
    """Review of #303: an armed Remove that turns "Last channel", held or
    busy lets go, so the line stops asking for a press that does nothing.
    Another channel's arm is not this panel's to let go."""
    out = rigjs(blank, """
      const two = [{name: 'board', input: 'g', width: 'mono', plugins: []}, {name: 'vocal', input: 'v', width: 'mono', plugins: []}];
      const arm = {key: R.deskArmKey('remove', 'vocal'), what: 'sure'};
      const kept = (o) => R.deskArmKept(arm, R.deskChannelKeys('vocal', {rig: 'r', filed: two, arm, ...o}), 'vocal');
      return {
        armed: kept({}), last: kept({filed: two.slice(1)}), play: kept({locked: true}), busy: kept({removing: 'vocal'}),
        restarting: kept({lifecycle: {op: 'restart', name: 'r'}}), reading: kept({filed: null}),
        other: R.deskArmKept({key: R.deskArmKey('remove', 'board'), what: 'sure'}, R.deskChannelKeys('vocal', {rig: 'r', filed: two}), 'vocal'),
        none: R.deskArmKept(null, {}, 'vocal'),
      };""")
    assert out["armed"] == {"key": "remove\u0000vocal", "what": "sure"}
    for why in ("last", "play", "busy", "restarting", "reading"):
        assert out[why] is None, why
    assert out["other"]["key"] == "remove\u0000board" and out["none"] is None


def test_the_input_draft_follows_the_file_when_it_changes_under_it(blank):
    """Review of #303: the draft was taken once a panel's opening, so after
    Apply and Undo the picker still held the undone input and Apply would
    put it back. A draft follows the file's input wherever that changes, and
    is kept, mid-way, while it does not."""
    out = rigjs(blank, """
      const vocal = {input: 'vocal-in', width: 'mono'}, keys = {input: 'keys-in', width: 'mono'};
      const first = R.deskInputDraft(null, vocal);
      const chosen = {draft: {input: 'keys-in', width: 'mono'}, base: first.base};
      const applied = R.deskInputDraft(chosen, keys);
      const undone = R.deskInputDraft({...applied, draft: {...applied.draft}}, vocal);
      const reading = R.deskInputDraft(chosen, null);
      return {first, kept: R.deskInputDraft(chosen, vocal).draft === chosen.draft, applied: applied.draft, undone: undone.draft,
        reading: reading.draft === chosen.draft, none: R.deskInputDraft(null, null)};""")
    assert out["first"] == {"draft": {"input": "vocal-in", "width": "mono"}, "base": {"input": "vocal-in", "width": "mono"}}
    assert out["kept"] is True, "a choice part made is kept while the file is as it was"
    assert out["applied"] == {"input": "keys-in", "width": "mono"}
    assert out["undone"] == {"input": "vocal-in", "width": "mono"}, "an Undo under it: the file's again"
    assert out["reading"] is True and out["none"] == {"draft": None, "base": None}


# --------------------------------------------------------------------------- #
# In Chromium
# --------------------------------------------------------------------------- #


def mix_page(browser, s, edit=True, arm_ms=LONG_ARM_MS, channels=("board", "vocal")):
    """`#desk` over `s` at 1280x800, its strips drawn, in Edit where asked,
    with Edit's first press and a channel key's arm held long unless the
    test is of the arm's own time (`arm_ms` None)."""
    page = Page(browser, s.url + "/#desk", width=1280, height=800)
    p = page.page
    p.add_init_script(f"window.SUSHI_TEST_UNLOCK_MS = {LONG_ARM_MS};")
    if arm_ms is not None:
        p.add_init_script(f"window.SUSHI_TEST_ARM_MS = {int(arm_ms)};")
    p.evaluate("() => localStorage.setItem('sushi-rig.visualiser', JSON.stringify({ on: false }))")
    if edit:
        p.evaluate("() => localStorage.setItem('sushi-rig.locked', 'off')")
    p.reload()
    expect(p.locator(".desk-rig-word")).to_have_text(re.compile(r"^Up "))
    expect(p.locator(".desk-strip:not(.desk-strip-blank)")).to_have_count(len(channels))
    expect(p.locator(".desk-strip:not(.desk-strip-blank)").first).to_have_attribute("data-channel", channels[0])
    expect(well(p, channels[0])).not_to_have_value("—")
    return page


def strip(p, name):
    return p.locator(f'.desk-strip[data-channel="{name}"]')


def fader(p, name):
    return strip(p, name).locator(".desk-fader")


def well(p, name):
    return strip(p, name).locator(".desk-strip-db")


def more(p, name):
    return strip(p, name).locator(".desk-strip-more")


def panel(p):
    return p.locator("#desk-panel")


def chan_key(p, which):
    return p.locator(f".desk-chan-{which}")


def line(p):
    return p.locator(".desk-msg-text")


def opened(p, name):
    more(p, name).click()
    expect(panel(p)).to_be_visible()
    expect(p.locator(".desk-panel-name")).to_have_text(name)
    expect(p.locator(".desk-chan")).to_be_visible()
    expect(more(p, name)).to_have_attribute("aria-expanded", "true")


def closed(p):
    expect(panel(p)).to_be_hidden()
    expect(p.locator('.desk-strip-more[aria-expanded="true"]')).to_have_count(0)


def edit(p):
    p.locator(".desk-edit").click()
    p.locator(".desk-edit").click()
    expect(p.locator(".desk-edit")).to_have_class(re.compile(r"\blit\b"))


def gain_db(s, send):
    with s.rig.lock:
        return gain_to_level(s.rig.info[send]["gain"]["value"])


def gain_posts(sent, send):
    return [body for path, body in sent if path == "live/parameter" and body.get("processor") == send]


def rig_file(s):
    return yaml.safe_load((s.save.root / "config" / "rigs" / "electric_board.yaml").read_text())


def tracks(s, *names):
    """Channels added to the stand-in, each a track with its send, as a
    restart brings up a channel the file gained, and pushed as the agent
    pushes its restart."""
    for name in names:
        s.rig.add_track(name)
    s.push()


def untrack(s, name):
    """A channel taken from the stand-in, as a restart without it would,
    and pushed."""
    s.rig.remove_track(None, name)
    s.push()


def reorder(s, *names):
    """The stand-in's tracks put in another order, `names` first, as a rig
    file's order played after a restart puts them, and pushed."""
    with s.rig.lock:
        items = list(s.rig.chains.items())
        first = dict(items)
        s.rig.chains = dict([(n, first[n]) for n in names] + [(n, c) for n, c in items if n not in names])
    s.push()


def in_sight(p, name):
    frame = p.locator(".desk-mix-frame").bounding_box()
    box = strip(p, name).bounding_box()
    return box["x"] >= frame["x"] - 0.5 and box["x"] + box["width"] <= frame["x"] + frame["width"] + 0.5


def boxes(p, selector):
    return p.evaluate(f"""() => [...document.querySelectorAll({selector!r})].map((e) => {{
        const r = e.getBoundingClientRect(); return [r.x, r.y, r.width, r.height]; }})""")


@pytest.mark.parametrize("n", [1, 2, 3, 6])
def test_a_strip_per_channel_two_in_sight_and_the_rest_scrolled_to(browser, n):
    """The design's two strips: one channel leaves a blank strip in the
    second place; three or six scroll sideways inside the plate, its size,
    the strips' sizes and the plate never changing, a "+N more" in the head."""
    with Served() as s:
        names = ["board", "vocal", "keys", "pair", "bass", "drums"][:n]
        if n == 1:
            s.rig.remove_track(None, "vocal")
        tracks(s, *names[2:])
        page = mix_page(browser, s, channels=names)
        p = page.page
        real = p.locator(".desk-strip:not(.desk-strip-blank)")
        assert [real.nth(i).get_attribute("data-channel") for i in range(n)] == names
        expect(p.locator(".desk-strip-blank")).to_have_count(1 if n == 1 else 0)
        expect(p.locator(".desk-mix-count")).to_have_text("" if n <= 2 else f"+{n - 2} more")
        plate = p.locator('.desk-plate[aria-label="Mix"]').bounding_box()
        assert (plate["width"], plate["height"]) == (144, 584)
        # Its legend where every plate's is, the count beside it not moving it.
        legend = p.locator('.desk-plate[aria-label="Mix"] .desk-legend').bounding_box()
        tuner = p.locator('.desk-plate[aria-label="Tuner"]').bounding_box()
        tuner_legend = p.locator('.desk-plate[aria-label="Tuner"] .desk-legend').bounding_box()
        assert legend["y"] - plate["y"] == tuner_legend["y"] - tuner["y"]
        frame = p.locator(".desk-mix-frame").bounding_box()
        every = boxes(p, ".desk-mix-frame > .desk-strip")
        assert len(every) == max(2, n)
        assert {(w, h) for _, _, w, h in every} == {(55, every[0][3])}, "every strip one size, blank or not"
        assert every[0][0] == frame["x"] and every[1][0] == frame["x"] + 63, "two in sight, 8 px apart"
        # Every strip's parts in the same places, its own name whatever its length.
        parts = [boxes(p, f".desk-mix-frame > .desk-strip {sel}") for sel in
                 (".desk-strip-name", ".desk-fader", ".desk-strip-db", ".desk-strip-more")]
        for one in parts:
            assert {(round(y, 1), w, h) for _, y, w, h in one} == {(round(one[0][1], 1), one[0][2], one[0][3])}
        # Keys a thumb high (observation 15); the fader's track 6 px; its cap 24.
        assert {h for *_, h in parts[3]} == {44}
        assert p.locator(".desk-fader-track").first.bounding_box()["width"] == 6
        assert p.locator(".desk-fader-cap").first.bounding_box()["height"] == 24
        if n > 2:
            # The wheel over the strips scrolls them, a strip a notch, the plate as it was.
            last = strip(p, names[-1])
            box = p.locator(".desk-strip-name").first.bounding_box()
            p.mouse.move(box["x"] + 10, box["y"] + 5)
            for _ in range(n):
                p.mouse.wheel(0, 120)
            until(lambda: abs(last.bounding_box()["x"] + 55 - (frame["x"] + frame["width"])) < 1)
            assert p.locator('.desk-plate[aria-label="Mix"]').bounding_box() == plate
            # And the keyboard reaches a strip out of sight, which comes into it.
            more(p, names[0]).focus()
            assert p.evaluate("() => document.querySelector('.desk-mix-frame').scrollLeft") == 0
            more(p, names[-1]).focus()
            until(lambda: p.evaluate("() => document.querySelector('.desk-mix-frame').scrollLeft") > 0)
        assert p.evaluate("() => [document.documentElement.scrollWidth, document.documentElement.scrollHeight]") == [1280, 800]
        page.close()


KEYS = ["ArrowUp", "ArrowRight", "PageDown", "Shift+ArrowDown", "ArrowLeft", "PageUp", "End", "End", "Home", "ArrowUp"]


def keys_sent(browser):
    """The gain POSTs for the vocal's volume as `KEYS` are pressed on the
    desk's fader; each press waited for, so one does not coalesce with the
    next."""
    with Served() as s:
        page = mix_page(browser, s)
        p = page.page
        target = fader(p, "vocal")
        sent = calls(p)
        done = []
        p.on("requestfinished", lambda r: done.append(r) if r.method == "POST" and "/live/parameter" in r.url else None)
        target.focus()
        for k in KEYS:
            p.keyboard.press(k)
            settled(p)
            # Every gain POST answered (one the page made as it loaded may
            # be answered here too, though asked before `calls` listened).
            # Playwright hands its events over only inside a call into the
            # page, so each look makes one (`settled`).
            until(lambda: settled(p) or len(done) >= len([1 for path, _ in sent if path == "live/parameter"]))
        settled(p)
        out = gain_posts(sent, "vocal_send")
        page.close()
        return out, gain_db(s, "vocal_send")


def test_the_faders_keys_send_what_the_old_strips_fader_sends(browser):
    """POST for POST, the same body: the same control, the same scale, the
    same steps, sent through the same sender (the old strip's, as recorded
    before the switch: `old_rack_values`)."""
    old, old_end = RECORDED["test_the_faders_keys_send_what_the_old_strips_fader_sends"]
    new, new_end = keys_sent(browser)
    assert plain(new) == old
    assert len(new) >= 8 and new_end == old_end
    assert {b["processor"] for b in new} == {"vocal_send"} and {b["parameter"] for b in new} == {"gain"}
    assert new[0]["value"] == pytest.approx(level_to_gain(-5.5))
    assert gain_to_level(new[-1]["value"]) == pytest.approx(-60), "up from -inf is -60"


def test_a_drag_sends_as_it_goes_and_is_one_undo_step(browser):
    """The old fader sends as it is dragged, the newest value winning, one
    in flight (`R.Sender`); the agent's history merges a parameter's changes
    into one step (`history.DRAGGED`, within `MERGE_S`). So one Undo puts the
    level back as it was before the drag."""
    with Served(save=True) as s:
        page = mix_page(browser, s)
        p = page.page
        sent = calls(p)
        seq = (agent_client.ask(s.url, "GET", "/undo")[1].get("next") or {}).get("seq") or 0
        cap = strip(p, "vocal").locator(".desk-fader-cap")
        b = cap.bounding_box()
        # Taken by the cap, it follows by the distance moved: no jump as it is taken.
        drag(p, cap, 150, steps=15)
        settled(p)
        until(lambda: gain_db(s, "vocal_send") < -20)
        posts = gain_posts(sent, "vocal_send")
        assert len(posts) >= 3, posts
        levels = [gain_to_level(x["value"]) for x in posts]
        assert levels == sorted(levels, reverse=True) and levels[0] < -6, "sent as it went, falling"
        expect(well(p, "vocal")).to_have_value(re.compile(r"^−\d+\.\d$"))
        moved = cap.bounding_box()
        assert moved["y"] == pytest.approx(b["y"] + 150, abs=2), "the cap followed by the distance moved"
        until(lambda: (agent_client.ask(s.url, "GET", "/undo")[1].get("next") or {}).get("seq") == seq + 1)
        p.locator(".desk-undo").click()
        until(lambda: gain_db(s, "vocal_send") == pytest.approx(-6, abs=1e-4))
        expect(well(p, "vocal")).to_have_value("−6.0")
        assert (agent_client.ask(s.url, "GET", "/undo")[1].get("next") or {}).get("seq", 0) < seq + 1, "one step, all of it"
        # Pressed off the cap, the cap jumps to the pointer: the bottom is -inf.
        f = fader(p, "board").bounding_box()
        p.mouse.click(f["x"] + f["width"] / 2, f["y"] + f["height"] - 3)
        until(lambda: s.rig.info["board_send"]["gain"]["value"] == 0)
        expect(well(p, "board")).to_have_value("−∞")
        # The wheel, on the focused fader: half a dB a notch, as the old fader's.
        fader(p, "vocal").focus()
        fb = fader(p, "vocal").bounding_box()
        p.mouse.move(fb["x"] + 20, fb["y"] + 20)
        p.mouse.wheel(0, -100)
        until(lambda: gain_db(s, "vocal_send") == pytest.approx(-5.5, abs=1e-4))
        page.close()


def test_a_drag_across_at_one_height_sends_nothing_again(browser):
    """Review of #303: held at a level such as -12.3, whose gain does not
    give the same float back, and moved across at that height, the fader
    sent the same level again at each move. Pressed on its track at -12.3
    (the cap jumps there), -13.4 and -58.4 and moved across five times,
    each fader sends its level once: a drag sends only where the well's
    tenth changes."""
    with Served() as s:
        page = mix_page(browser, s)
        p = page.page
        sent = calls(p)
        for name, db in (("vocal", -12.3), ("board", -13.4), ("vocal", -58.4)):
            f = fader(p, name).bounding_box()
            x = f["x"] + f["width"] / 2
            y = f["y"] + 12 + (1 - (db + 61) / 67) * (f["height"] - 24)
            before = len(gain_posts(sent, f"{name}_send"))
            p.mouse.move(x, y)
            p.mouse.down()
            settled(p)
            for dx in (-5, 4, -3, 5, -2):
                p.mouse.move(x + dx, y)
                settled(p)
            p.mouse.up()
            settled(p)
            expect(well(p, name)).to_have_value(f"−{-db:.1f}")
            levels = [round(gain_to_level(x["value"]), 6) for x in gain_posts(sent, f"{name}_send")[before:]]
            assert levels == [db], f"{name} at {db}: sent {levels}"
        page.close()


def test_play_holds_the_faders_and_more_says_edit_first_and_mute_and_master_stay_live(browser):
    with Served() as s:
        page = mix_page(browser, s, edit=False)
        p = page.page
        sent = calls(p)
        expect(fader(p, "vocal")).to_have_attribute("aria-disabled", "true")
        expect(fader(p, "vocal")).to_have_class(re.compile(r"\bheld\b"))
        assert float(p.evaluate("() => getComputedStyle(document.querySelector('.desk-fader.held')).opacity")) == 0.45
        expect(fader(p, "vocal")).to_have_attribute("title", re.compile(r"^vocal volume: −6\.0 dB\nHeld in Play: "))
        expect(more(p, "vocal")).to_have_class(re.compile(r"\bheld\b"))
        expect(more(p, "vocal")).to_have_attribute("title", re.compile(r"^Input, order, load, remove\nHeld in Play: "))
        # A key on the fader: said, and nothing sent.
        fader(p, "vocal").focus()
        p.keyboard.press("ArrowUp")
        expect(line(p)).to_have_text("Edit first")
        expect(fader(p, "vocal")).to_be_focused()
        # A drag: nothing sent, the cap where it was.
        cap = strip(p, "vocal").locator(".desk-fader-cap")
        at = cap.bounding_box()
        drag(p, cap, -120)
        assert cap.bounding_box() == at
        # A tap on the lane above the cap, and the wheel resting on the
        # fader, each way: nothing sent, the cap where it was (as the locked
        # stage's volumes took no tap and no wheel; a level typed in Play is
        # test_ui_desk_adds.py's).
        lane = fader(p, "vocal").bounding_box()
        p.mouse.click(lane["x"] + lane["width"] / 2, lane["y"] + 6)
        assert cap.bounding_box() == at
        p.mouse.move(lane["x"] + lane["width"] / 2, lane["y"] + lane["height"] / 2)
        p.mouse.wheel(0, -300)
        p.mouse.wheel(0, 300)
        settled(p)
        assert cap.bounding_box() == at
        assert gain_posts(sent, "vocal_send") == []
        # More: said, the panel shut.
        press_held(p, more(p, "vocal"))
        closed(p)
        settled(p)
        assert gain_posts(sent, "vocal_send") == []
        assert gain_db(s, "vocal_send") == pytest.approx(-6, abs=1e-4)
        expect(well(p, "vocal")).to_have_value("−6.0")
        # Mute and the master are not held.
        p.locator(".desk-mute").click()
        expect(p.locator(".desk-mute")).to_have_attribute("aria-pressed", "true")
        p.locator(".desk-mute").click()
        expect(p.locator(".desk-mute")).to_have_attribute("aria-pressed", "false")
        p.locator('.desk-master input[type="range"]').focus()
        p.keyboard.press("ArrowLeft")
        until(lambda: settled(p) or gain_posts(sent, "master") != [])
        # Edit, and the same key sends.
        edit(p)
        expect(fader(p, "vocal")).not_to_have_attribute("aria-disabled", "true")
        fader(p, "vocal").focus()
        p.keyboard.press("ArrowUp")
        until(lambda: gain_db(s, "vocal_send") == pytest.approx(-5.5, abs=1e-4))
        page.close()


def tab_seen(p, n, back=False):
    seen = []
    for _ in range(n):
        p.keyboard.press("Shift+Tab" if back else "Tab")
        seen.append(p.evaluate("""() => { const a = document.activeElement; const s = a.closest('.desk-strip');
            return [a.getAttribute('aria-label') || a.textContent.trim(), !!a.closest('#desk-panel'), s ? s.dataset.channel : null]; }"""))
    return seen


def test_a_channels_more_opens_the_panel_the_focus_goes_in_and_comes_back(browser):
    """As a plugin's: the focus on Close; Shift+Tab from it to More; Tab
    from More into the panel and from its last control on to the next
    strip; Escape, Close and More again close it, the focus back on More;
    Play closes it."""
    with Served(save=True) as s:
        page = mix_page(browser, s)
        p = page.page
        button = more(p, "board")
        button.focus()
        p.keyboard.press("Enter")
        expect(panel(p)).to_be_visible()
        expect(p.locator(".desk-panel-name")).to_have_text("board")
        expect(panel(p)).to_have_attribute("aria-label", "board: input, order, load, remove")
        expect(p.locator(".desk-panel-close")).to_be_focused()
        expect(button).to_have_attribute("aria-expanded", "true")
        expect(strip(p, "board")).to_have_class(re.compile(r"\bopen\b"))
        expect(p.locator(".desk-chan-now")).to_have_text("guitar-in · mono")
        # The plugin's body and light are not shown for a channel.
        expect(p.locator(".desk-panel-body")).to_be_hidden()
        expect(p.locator(".desk-panel-light .desk-light")).to_have_count(0)
        assert tab_seen(p, 1, back=True) == [["board: input, order, load, remove", False, "board"]]
        inside = p.evaluate("""() => [...document.querySelectorAll('#desk-panel button, #desk-panel select, #desk-panel input')]
            .filter((e) => !e.disabled && e.tabIndex >= 0 && !e.closest('[hidden]') && e.getClientRects().length).length""")
        seen = tab_seen(p, inside + 1)
        assert all(x[1] for x in seen[:inside]), seen
        assert seen[0][0] == "Close"
        assert seen[inside] == ["vocal volume", False, "vocal"], seen
        # Escape from inside: closed, the focus on More.
        chan_key(p, "remove").focus()
        p.keyboard.press("Escape")
        closed(p)
        expect(button).to_be_focused()
        opened(p, "board")
        p.locator(".desk-panel-close").click()
        closed(p)
        expect(button).to_be_focused()
        opened(p, "board")
        button.click()
        closed(p)
        expect(button).to_be_focused()
        # Another strip's More switches it to that channel.
        opened(p, "board")
        opened(p, "vocal")
        expect(button).to_have_attribute("aria-expanded", "false")
        expect(p.locator(".desk-chan-now")).to_have_text("vocal-in · mono")
        # Play closes it, and holds More.
        p.locator(".desk-play").click()
        closed(p)
        expect(more(p, "vocal")).to_have_class(re.compile(r"\bheld\b"))
        page.close()


def test_a_channels_panel_and_a_plugins_are_told_apart(browser):
    """Each leaves the other's More closed; a channel's stays open as the
    rack's tab changes, where a plugin's closes."""
    with Served(save=True) as s:
        page = mix_page(browser, s)
        p = page.page
        unit_more = p.locator('.desk-unit[data-unit="delay"] .desk-more')
        unit_more.click()
        expect(p.locator(".desk-panel-name")).to_have_text("delay")
        expect(p.locator(".desk-panel-body")).to_be_visible()
        expect(p.locator(".desk-chan")).to_be_hidden()
        expect(p.locator('.desk-strip-more[aria-expanded="true"]')).to_have_count(0)
        opened(p, "board")
        expect(unit_more).to_have_attribute("aria-expanded", "false")
        expect(p.locator(".desk-panel-body")).to_be_hidden()
        p.locator('.desk-tab[data-tab="vocal"]').click()
        expect(p.locator('.desk-tab[data-tab="vocal"]')).to_have_attribute("aria-selected", "true")
        expect(p.locator(".desk-panel-name")).to_have_text("board")
        expect(panel(p)).to_be_visible()
        # The panel over the rack's frame as a plugin's is, wherever the rack's tab.
        frame = p.locator(".desk-rack-frame").bounding_box()
        box = panel(p).bounding_box()
        assert box["x"] == pytest.approx(frame["x"], abs=1) and box["y"] == pytest.approx(frame["y"], abs=1)
        page.close()


def removed_elsewhere(s, p):
    status, answer = agent_client.ask(s.url, "POST", "/rig/channels/vocal/remove", {"restart": False, "rig": "electric_board"})
    assert status == 200 and answer.get("ok", True), answer
    expect(strip(p, "vocal")).to_have_count(0)


def another_rig(s, p):
    status, answer = agent_client.ask(s.url, "POST", "/rig/switch", {"config_name": "spare"})
    assert status == 200, answer
    expect(p.locator(".desk-rig-name")).to_have_text("spare")


@pytest.mark.parametrize("cause", [removed_elsewhere, another_rig], ids=lambda f: f.__name__)
def test_a_channels_panel_closes_when_its_channel_goes_or_the_rig_or_screen_changes(browser, cause):
    """As a plugin's panel closes when its plugin goes, the rig switches or
    the screen changes; vocal is in both rigs, so the rig's switch is what
    closes it, not the name. An armed Remove is let go with it."""
    with Served(save=True) as s:
        (s.save.root / "config" / "rigs" / "spare.yaml").write_text(SPARE)
        page = mix_page(browser, s)
        p = page.page
        opened(p, "vocal")
        chan_key(p, "remove").click()
        expect(chan_key(p, "remove")).to_have_text("Sure?")
        cause(s, p)
        closed(p)
        expect(line(p)).not_to_have_text(re.compile("Press Remove again"))
        expect(p.locator(".desk-strip-more").first).to_be_visible()
        page.close()


def test_change_input_and_left_make_the_old_strips_calls(browser):
    with Served(save=True) as s:
        page = mix_page(browser, s)
        p = page.page
        sent = []
        p.on("request", lambda r: sent.append((r.url.split("/", 3)[3], r.post_data_json))
             if r.method == "POST" and "/rigs/" in r.url else None)
        opened(p, "vocal")
        expect(chan_key(p, "apply")).to_have_attribute("aria-disabled", "true")
        chan_key(p, "apply").click(force=True)
        expect(line(p)).to_have_text("No change")
        width = p.get_by_label("vocal width")
        expect(width.locator("option[value=stereo]")).to_have_attribute("disabled", "")
        p.get_by_label("vocal input").select_option("keys-in")
        width.select_option("stereo")
        expect(chan_key(p, "apply")).not_to_have_attribute("aria-disabled", "true")
        chan_key(p, "apply").click()
        expect(line(p)).to_have_text(re.compile("^Changed vocal's input"))
        expect(p.locator(".desk-chan-now")).to_have_text("keys-in · stereo")
        assert sent == [("rigs/electric_board/channels/vocal/input", {"input": "keys-in", "width": "stereo"})]
        assert rig_file(s)["channels"][1]["input"] == "keys-in"
        chan_key(p, "left").click()
        expect(line(p)).to_have_text("Moved vocal up")
        assert sent[1] == ("rigs/electric_board/channels/vocal/move", {"direction": "up"})
        assert [c["name"] for c in rig_file(s)["channels"]] == ["vocal", "board"]
        # First in the file now: Left is off, and says so on the line.
        expect(chan_key(p, "left")).to_have_attribute("aria-disabled", "true")
        chan_key(p, "left").click(force=True)
        expect(line(p)).to_have_text("First")
        settled(p)
        assert len(sent) == 2
        page.close()


def test_the_input_picker_follows_the_file_when_an_undo_puts_it_back(browser):
    """Review of #303: after Apply and Undo the file's line said vocal-in
    again while the picker still held keys-in, and Apply was live to redo
    what was undone. The picker follows the file; a choice part made is
    kept while the file is as it was."""
    with Served(save=True) as s:
        page = mix_page(browser, s)
        p = page.page
        opened(p, "vocal")
        picker = p.get_by_label("vocal input")
        picker.select_option("keys-in")
        settled(p)
        expect(picker).to_have_value("keys-in")
        expect(chan_key(p, "apply")).not_to_have_attribute("aria-disabled", "true")
        chan_key(p, "apply").click()
        expect(p.locator(".desk-chan-now")).to_have_text("keys-in · mono")
        expect(chan_key(p, "apply")).to_have_attribute("aria-disabled", "true")
        expect(p.locator(".desk-undo")).to_have_attribute("title", re.compile("input"))
        p.locator(".desk-undo").click()
        until(lambda: settled(p) or rig_file(s)["channels"][1]["input"] == "vocal-in")
        expect(p.locator(".desk-chan-now")).to_have_text("vocal-in · mono")
        expect(picker).to_have_value("vocal-in")
        expect(chan_key(p, "apply")).to_have_attribute("aria-disabled", "true")
        page.close()


def test_load_makes_the_old_strips_call(browser):
    with Served(save=True) as s:
        (s.save.root / "config" / "rigs" / "spare.yaml").write_text(SPARE)
        page = mix_page(browser, s)
        p = page.page
        sent = []
        p.on("request", lambda r: sent.append((r.url.split("/", 3)[3], r.post_data_json))
             if r.method == "POST" and "/load" in r.url else None)
        opened(p, "vocal")
        p.get_by_label("Channel to load onto vocal").select_option(label="spare / lead")
        chan_key(p, "load").click()
        expect(line(p)).to_have_text("Loaded spare / lead onto vocal")
        assert sent == [("rig/channels/vocal/load", {"from": {"rig": "spare", "channel": "lead"}, "rig": "electric_board"})]
        assert len(rig_file(s)["channels"][1]["chain"]) == 3, "lead's chain, three plugins"
        assert [c["name"] for c in rig_file(s)["channels"]] == ["board", "vocal"]
        page.close()


def test_remove_asks_on_its_own_key_and_a_second_press_removes(browser):
    """The one rule: Undo cannot put a channel back without a restart, so
    Remove asks, on its own key, red, its word "Sure?", the line telling;
    nothing is sent until the second press, which is the old strip's call.
    The panel closes as its channel goes, the focus on the first strip's More."""
    with Served(save=True) as s:
        page = mix_page(browser, s)
        p = page.page
        sent = []
        p.on("request", lambda r: sent.append(r.post_data_json) if r.method == "POST" and "/remove" in r.url else None)
        opened(p, "vocal")
        remove = chan_key(p, "remove")
        expect(p.locator(".desk-chan-goes")).to_have_text("vocal · 1 plugin")
        size = remove.bounding_box()
        remove.click()
        expect(remove).to_have_text("Sure?")
        expect(remove).to_have_class(re.compile(r"\barmed\b"))
        expect(remove).to_have_attribute("aria-label", "Sure? Remove vocal")
        expect(line(p)).to_have_text("Press Remove again to remove vocal and its chain")
        expect(p.locator(".desk-msg")).to_have_attribute("data-tone", "bad")
        assert p.evaluate("() => getComputedStyle(document.querySelector('.desk-chan-remove')).backgroundColor") == "rgb(224, 81, 75)"
        assert remove.bounding_box() == size, "armed, the key is the same size in the same place"
        settled(p)
        assert sent == []
        remove.click()
        until(lambda: settled(p) or sent == [{"restart": False, "rig": "electric_board"}])
        expect(line(p)).to_have_text("Removed vocal")
        expect(strip(p, "vocal")).to_have_count(0)
        expect(p.locator(".desk-strip-blank")).to_have_count(1)
        closed(p)
        expect(more(p, "board")).to_be_focused()
        assert [c["name"] for c in rig_file(s)["channels"]] == ["board"]
        # Undo puts it back (#209), asking for the restart on its own key.
        expect(p.locator(".desk-undo")).to_have_attribute("title", "Undo remove channel vocal")
        page.close()


def test_a_channels_failed_load_remove_or_reload_says_not_confirmed_where_it_may_have_been_done(blank):
    """#371's review: a channel's load, removal or reload with no answer, a
    504 or a 502 `not_held` may have been made, so what it said is "Not
    confirmed: " and what (as its key's title says it, `R.failedLine`); a
    refusal keeps its own words, "Not switched" included."""
    out = rigjs(blank, """
      const a = (status, code, body = {}) => ({ok: false, status, reason: 'r', ...(code ? {code} : {}), body});
      const from = {rig: 'spare', channel: 'lead'};
      return [a(0), a(504, null, {written: true}), a(502, 'not_held'), a(502), a(409, 'unsaved'),
              a(409, 'not_switched', {written: true, code: 'not_switched'})].map((x) =>
        [R.loadOutcome('vocal', from, x).title, R.removeOutcome('vocal', x).title,
         R.reloadOutcome(x, {}, 'electric_board').title, R.reloadOutcome(x).title]);""")
    sure = ["Not confirmed: load spare / lead onto vocal", "Not confirmed: remove vocal",
            "Not confirmed: reload electric_board", "Not confirmed: reload"]
    assert out == [sure] * 3 + [
        ["Not loaded: spare / lead onto vocal", "Not removed", "Not reloaded", "Not reloaded"],
        ["Not loaded: spare / lead onto vocal", "Not removed", "Not reloaded", "Not reloaded"],
        ["Not loaded: spare / lead onto vocal", "Not switched", "Not switched", "Not switched"]]


def unanswered(p, path):
    """POSTs to `path` dropped, as a connection lost with no answer."""
    p.route(path, lambda route: route.abort() if route.request.method == "POST" else route.continue_())


def said_unconfirmed(p, key, said):
    """`key` marked failed, "Not confirmed: " in its title, and the line and
    its title saying `said`, the same decision (#371's review)."""
    expect(key).to_have_class(re.compile(r"\bfailed\b"))
    expect(key).to_have_attribute("title", re.compile(r"\nNot confirmed: the agent did not answer"))
    assert "Refused" not in key.get_attribute("title")
    expect(line(p)).to_have_text(said)
    expect(p.locator(".desk-msg")).to_have_attribute("title", re.compile(
        rf"^{re.escape(said)}\n.*the agent did not answer"))


def test_a_channel_remove_with_no_answer_says_not_confirmed_in_its_keys_title(browser):
    """#366's re-review: the panel's Remove with its connection dropped may
    have removed the channel, so its title says "Not confirmed: ", not
    "Refused: ", as a unit's keys do (`R.failedLine`); and (#371's review)
    the line says it too, "Not confirmed: remove vocal", not "Not removed"."""
    with Served(save=True) as s:
        page = mix_page(browser, s)
        p = page.page
        opened(p, "vocal")
        remove = chan_key(p, "remove")
        unanswered(p, "**/remove")
        remove.click()
        expect(remove).to_have_text("Sure?")
        remove.click()
        said_unconfirmed(p, remove, "Not confirmed: remove vocal")
        p.unroute_all(behavior="wait")
        page.close()


def test_a_channel_load_with_no_answer_says_not_confirmed_on_its_key_and_the_line(browser):
    """#371's review: the panel's Load with its connection dropped may have
    loaded the channel: "Not confirmed: " in the Load key's title, and the
    line says "Not confirmed: load spare / lead onto vocal", not "Not
    loaded"."""
    with Served(save=True) as s:
        (s.save.root / "config" / "rigs" / "spare.yaml").write_text(SPARE)
        page = mix_page(browser, s)
        p = page.page
        opened(p, "vocal")
        unanswered(p, "**/rig/channels/*/load")
        p.get_by_label("Channel to load onto vocal").select_option(label="spare / lead")
        load = chan_key(p, "load")
        load.click()
        said_unconfirmed(p, load, "Not confirmed: load spare / lead onto vocal")
        p.unroute_all(behavior="wait")
        page.close()


def test_a_channel_reload_with_no_answer_says_not_confirmed_on_its_key_and_the_line(browser):
    """#371's review: the panel's Reload with its connection dropped may have
    played the file: "Not confirmed: " in the Reload key's title, and the
    line says "Not confirmed: reload electric_board", not "Not reloaded"."""
    with Served(save=True) as s:
        page = mix_page(browser, s)
        p = page.page
        opened(p, "vocal")
        hand_edit_delay(s, 0.3)
        reload = chan_key(p, "reload")
        expect(p.locator(".desk-chan-reload-well")).to_have_text("Live", timeout=12000)
        unanswered(p, "**/rig/reload")
        reload.click()
        said_unconfirmed(p, reload, "Not confirmed: reload electric_board")
        p.unroute_all(behavior="wait")
        page.close()


def test_a_removed_channels_panel_gives_the_focus_to_the_first_strip_shown_in_sight(browser):
    """Review of #303: the focus went to the oldest strip, not the first on
    the screen, and stayed out of sight. keys added and moved first, so
    board's strip is the oldest; vocal's panel open, the focus in it and the
    plate scrolled to its end, and vocal goes: the focus on keys' More,
    keys brought into sight."""
    with Served() as s:
        tracks(s, "keys", "pair")
        page = mix_page(browser, s, channels=("board", "vocal", "keys", "pair"))
        p = page.page
        reorder(s, "keys")
        expect(p.locator(".desk-mix-frame > .desk-strip").first).to_have_attribute("data-channel", "keys")
        opened(p, "vocal")
        expect(p.locator(".desk-panel-close")).to_be_focused()
        p.locator(".desk-mix-frame").evaluate("(f) => { f.scrollLeft = f.scrollWidth; }")
        assert not in_sight(p, "keys")
        untrack(s, "vocal")
        expect(strip(p, "vocal")).to_have_count(0)
        closed(p)
        expect(p.locator(".desk-mix-frame > .desk-strip").first).to_have_attribute("data-channel", "keys")
        expect(more(p, "keys")).to_be_focused()
        assert in_sight(p, "keys")
        page.close()


def test_an_armed_remove_that_can_no_longer_act_lets_go_and_the_line_stops_asking(browser):
    """Review of #303: Remove armed on a file read before the other channel
    went elsewhere; the panel's own read of the file lands after the first
    press and makes this the last channel. The key read Remove but the line
    kept asking for its second press. It lets go, and a press says why."""
    with Served(save=True) as s:
        page = mix_page(browser, s)
        p = page.page
        sent = []
        p.on("request", lambda r: sent.append(r.url) if r.method == "POST" and "/remove" in r.url else None)
        opened(p, "board")
        expect(p.locator(".desk-chan-goes")).to_have_text(re.compile("^board"))
        p.locator(".desk-panel-close").click()
        closed(p)
        status, answer = agent_client.ask(s.url, "POST", "/rig/channels/vocal/remove", {"restart": False, "rig": "electric_board"})
        assert status == 200, answer
        expect(strip(p, "vocal")).to_have_count(0)
        held = []
        p.route("**/rigs/electric_board/channels", lambda route: held.append(route))
        opened(p, "board")
        until(lambda: settled(p) or held)
        remove = chan_key(p, "remove")
        remove.click()
        expect(remove).to_have_text("Sure?")
        expect(line(p)).to_have_text("Press Remove again to remove board and its chain")
        for route in held:
            route.continue_()
        p.unroute_all(behavior="wait")
        expect(remove).to_have_text("Remove")
        expect(remove).to_have_attribute("aria-disabled", "true")
        expect(remove).not_to_have_class(re.compile(r"\barmed\b"))
        expect(line(p)).not_to_have_text(re.compile("Press Remove again"))
        remove.click(force=True)
        expect(line(p)).to_have_text("Last channel")
        settled(p)
        assert sent == []
        page.close()


def test_remove_is_let_go_after_a_while_on_escape_and_when_the_focus_leaves(browser):
    with Served(save=True) as s:
        page = mix_page(browser, s, arm_ms=None)
        p = page.page
        sent = []
        p.on("request", lambda r: sent.append(r.post_data_json) if r.method == "POST" and "/remove" in r.url else None)
        opened(p, "vocal")
        remove = chan_key(p, "remove")
        # Escape: let go, the panel still open; a second Escape closes it.
        remove.click()
        expect(remove).to_have_text("Sure?")
        p.keyboard.press("Escape")
        expect(remove).to_have_text("Remove")
        expect(remove).not_to_have_class(re.compile(r"\barmed\b"))
        expect(panel(p)).to_be_visible()
        expect(line(p)).not_to_have_text(re.compile("Press Remove again"))
        # The focus leaving it.
        remove.click()
        expect(remove).to_have_text("Sure?")
        p.keyboard.press("Shift+Tab")
        expect(remove).to_have_text("Remove")
        # Left alone: let go after CONFIRM_MS (8 s), as the desk's Undo is.
        remove.click()
        expect(remove).to_have_text("Sure?")
        expect(remove).to_have_text("Remove", timeout=12000)
        expect(line(p)).not_to_have_text(re.compile("Press Remove again"))
        # A press after it was let go asks again: it does not remove.
        remove.click()
        expect(remove).to_have_text("Sure?")
        settled(p)
        assert sent == []
        p.keyboard.press("Escape")
        p.keyboard.press("Escape")
        closed(p)
        page.close()


def test_a_removal_the_agent_asks_about_arms_the_key_again_with_its_question(browser):
    """A removal that would restart, and one refused for unsaved changes:
    the key armed again, "Restart?" or "Drop?", the line saying why; the
    next press sends the old strip's second call."""
    with Served(save=True) as s:
        s.lifecycle.how["electric_board"] = ("restart", [{"code": "track", "detail": "track 'vocal': inputs differ"}])
        page = mix_page(browser, s)
        p = page.page
        sent = []
        p.on("request", lambda r: sent.append(r.post_data_json) if r.method == "POST" and "/remove" in r.url else None)
        opened(p, "board")
        remove = chan_key(p, "remove")
        remove.click()
        remove.click()
        expect(remove).to_have_text("Restart?")
        expect(line(p)).to_have_text("Removing board restarts the rig: press Remove again")
        assert sent == [{"restart": False, "rig": "electric_board"}]
        assert [c["name"] for c in rig_file(s)["channels"]] == ["board", "vocal"], "nothing written before the yes"
        remove.click()
        until(lambda: settled(p) or len(sent) == 2)
        assert sent[1] == {"restart": True, "rig": "electric_board"}
        expect(line(p)).to_have_text("Removed board")
        assert [c["name"] for c in rig_file(s)["channels"]] == ["vocal"]
        page.close()
    with Served(save=True) as s:
        page = mix_page(browser, s)
        p = page.page
        sent = []
        p.on("request", lambda r: sent.append(r.post_data_json) if r.method == "POST" and "/remove" in r.url else None)
        agent_client.ask(s.url, "POST", "/live/parameter", {"processor": "board_send", "parameter": "gain", "value": 0.7})
        opened(p, "vocal")
        remove = chan_key(p, "remove")
        remove.click()
        remove.click()
        expect(remove).to_have_text("Drop?")
        expect(line(p)).to_have_text("Unsaved changes: press Remove again to drop them and remove vocal")
        remove.click()
        until(lambda: settled(p) or len(sent) == 2)
        assert sent[1] == {"restart": False, "rig": "electric_board", "discard": True}
        expect(line(p)).to_have_text("Removed vocal")
        page.close()


def test_midi_on_the_channel_is_named_and_dropped_on_the_armed_press(browser):
    with Served(save=True, pedals=True, rig_file=MAPPED) as s:
        page = mix_page(browser, s)
        p = page.page
        opened(p, "vocal")
        expect(p.locator(".desk-chan-goes")).to_have_text("vocal · 1 plugin · 1 MIDI")
        expect(p.locator(".desk-chan-goes")).to_have_attribute("title", re.compile(r", and MIDI b \(mute vocal\) go\.$"))
        remove = chan_key(p, "remove")
        remove.click()
        remove.click()
        expect(remove).to_have_text("Drop?")
        expect(line(p)).to_have_text("MIDI b names vocal: press Remove again to drop it and remove")
        remove.click()
        expect(line(p)).to_have_text("Removed vocal")
        # The vocal's control dropped; the board's kept.
        assert [c["name"] for c in rig_file(s)["channels"]] == ["board"]
        assert rig_file(s)["midi"]["controls"] == [{"control": "a", "bypass": "board/delay"}]
        # Its pedal section, the old strip's (`pedalPanelIn`): its labels in sentence case.
        opened(p, "board")
        labels = p.locator(".desk-panel-pedal .pedal-pick .label")
        expect(labels.first).to_be_visible()
        assert p.evaluate("""() => [...document.querySelectorAll('.desk-panel-pedal .pedal-pick .label')]
            .map((e) => getComputedStyle(e, '::first-letter').textTransform)""") == ["uppercase"] * labels.count()
        page.close()


def test_the_focus_stays_on_its_strip_through_redraws(browser):
    """Kept by name: a channel coming, its strip moved before another's (put
    in again: review of #303), and one going before it, leave the focus
    where it was."""
    with Served() as s:
        page = mix_page(browser, s)
        p = page.page
        fader(p, "vocal").focus()
        tracks(s, "keys")
        expect(strip(p, "keys")).to_have_count(1)
        expect(fader(p, "vocal")).to_be_focused()
        # vocal before board: its strip is the one taken out and put in again.
        reorder(s, "vocal")
        expect(p.locator(".desk-mix-frame > .desk-strip").first).to_have_attribute("data-channel", "vocal")
        expect(fader(p, "vocal")).to_be_focused()
        settled(p)
        expect(fader(p, "vocal")).to_be_focused()
        reorder(s, "board", "vocal")
        expect(p.locator(".desk-mix-frame > .desk-strip").first).to_have_attribute("data-channel", "board")
        expect(fader(p, "vocal")).to_be_focused()
        more(p, "vocal").focus()
        untrack(s, "board")
        expect(strip(p, "board")).to_have_count(0)
        expect(p.locator(".desk-mix-frame > .desk-strip").first).to_have_attribute("data-channel", "vocal")
        expect(more(p, "vocal")).to_be_focused()
        settled(p)
        expect(more(p, "vocal")).to_be_focused()
        page.close()


# --------------------------------------------------------------------------- #
# Nothing moves
# --------------------------------------------------------------------------- #

MIX = {
    "mix count": ".desk-mix-count",
    "mix frame": ".desk-mix-frame",
    **{f"{part} {i}": f".desk-mix-frame > .desk-strip:nth-child({i}) {sel}"
       for i in (1, 2) for part, sel in (("name", ".desk-strip-name"), ("fader", ".desk-fader"),
                                         ("well", ".desk-strip-db"), ("More", ".desk-strip-more"))},
    **{f"strip {i}": f".desk-mix-frame > .desk-strip:nth-child({i})" for i in (1, 2)},
}
# The rack is under the panel while it is open: test_ui_desk_panel.py holds it.
OUTSIDE = {name: sel for name, sel in DESK.items() if name != "Rack plate"}


@pytest.mark.usefixtures("desk_skin")
def test_nothing_on_the_mix_moves(browser):
    """REAL-RIG.md section 3 over the Mix plate: `assert_holds`, strict
    defaults, its strips' parts by place, through a fader moved, a level
    from -60 to +6, Play and Edit, a channel's panel open, Remove armed, a
    long-named channel, and one, three and six channels."""
    with Served(save=True) as s:
        page = mix_page(browser, s)
        p = page.page

        def level(db):
            def go(p):
                agent_client.ask(s.url, "POST", "/live/parameter",
                                 {"processor": "vocal_send", "parameter": "gain", "value": level_to_gain(db)})
                expect(well(p, "vocal")).to_have_value(re.sub("-", "−", f"{db:+.1f}"))
            return go

        def nudge(p):
            fader(p, "vocal").focus()
            p.keyboard.press("PageUp")
            expect(well(p, "vocal")).to_have_value("−1.0")

        def play(p):
            p.locator(".desk-play").click()
            expect(fader(p, "vocal")).to_have_class(re.compile(r"\bheld\b"))

        def panel_open(p):
            opened(p, "vocal")

        def panel_shut(p):
            p.locator(".desk-panel-close").click()
            closed(p)

        def armed(p):
            opened(p, "vocal")
            chan_key(p, "remove").click()
            expect(chan_key(p, "remove")).to_have_text("Sure?")

        def disarmed(p):
            chan_key(p, "remove").focus()
            p.keyboard.press("Escape")
            expect(chan_key(p, "remove")).to_have_text("Remove")
            panel_shut(p)

        def channels(*names, gone=()):
            def go(p):
                for name in gone:
                    untrack(s, name)
                tracks(s, *names)
                for name in names:
                    expect(strip(p, name)).to_have_count(1)
                for name in gone:
                    expect(strip(p, name)).to_have_count(0)
            return go

        def back_to_two(*names):
            def go(p):
                for name in names:
                    untrack(s, name)
                    expect(strip(p, name)).to_have_count(0)
            return go

        states = {
            "a fader moved": (nudge, level(-6)),
            "a level of -60": level(-60),
            "a level of +6": (level(6), level(-6)),
            "Play": (play, edit),
            "a channel's panel open": (panel_open, panel_shut),
            "Remove armed": (armed, disarmed),
            "a long-named third channel": (channels(LONG_CHANNEL), back_to_two(LONG_CHANNEL)),
            "six channels": (channels("keys", "pair", "bass", "drums"), back_to_two("keys", "pair", "bass", "drums")),
        }
        hold = assert_holds(p, {**OUTSIDE, **MIX}, states)
        assert hold.never_seen == []
        # A long name is cut in its strip, all of it in its title.
        tracks(s, LONG_CHANNEL)
        name = strip(p, LONG_CHANNEL).locator(".desk-strip-name")
        # Its first line: what a press on the strip does is the next (STRIPTAB).
        expect(name).to_have_attribute("title", re.compile(rf"^{re.escape(LONG_CHANNEL)}(\n|$)"))
        assert p.evaluate(f"() => {{ const e = document.querySelector('.desk-strip[data-channel=\"{LONG_CHANNEL}\"] .desk-strip-name');"
                          " return e.scrollWidth > e.clientWidth; }")
        page.close()


@pytest.mark.usefixtures("desk_skin")
def test_one_channel_leaves_a_blank_strip_in_the_second_place_and_nothing_moves(browser):
    """One channel, then two and back: the second place a blank strip, then
    the channel's, every part in the same box."""
    with Served() as s:
        s.rig.remove_track(None, "vocal")
        page = mix_page(browser, s, channels=("board",))
        p = page.page
        expect(p.locator(".desk-strip-blank")).to_have_count(1)
        assert p.locator(".desk-strip-blank").get_attribute("aria-hidden") == "true"

        def two(p):
            tracks(s, "vocal")
            expect(strip(p, "vocal")).to_have_count(1)
            expect(p.locator(".desk-strip-blank")).to_have_count(0)

        def one(p):
            untrack(s, "vocal")
            expect(p.locator(".desk-strip-blank")).to_have_count(1)

        hold = assert_holds(p, {**OUTSIDE, **MIX}, {"a second channel": (two, one)})
        assert hold.never_seen == []
        page.close()


def pumped(p, check, timeout=10.0):
    """Wait for `check` on what a route or event handler has seen, the page's
    own wait between checks so Playwright delivers them."""
    deadline = time.monotonic() + timeout
    while not check():
        assert time.monotonic() < deadline, "not within the time"
        p.wait_for_timeout(50)


def test_a_faders_last_move_is_sent_though_a_health_failed_while_the_first_was_in_flight(browser):
    """Review of #345: the Sender's rig was the rig /health said, which a
    /health not answered made no rig, so a move queued behind one in
    flight was dropped when that one's answer came, unsaid. The rig is the
    one last heard: the queued move is sent."""
    with Served() as s:
        page = mix_page(browser, s)
        p = page.page
        held, sent = [], []
        p.on("request", lambda r: sent.append(r.post_data_json) if r.method == "POST" and r.url.endswith("/live/parameter") else None)
        p.route("**/live/parameter", lambda route: held.append(route))
        fader(p, "vocal").focus()
        p.keyboard.press("PageUp")
        pumped(p, lambda: len(held) == 1)
        p.keyboard.press("PageUp")  # queued behind the first
        p.route("**/health", lambda route: route.abort())
        expect(p.locator(".desk-rig-word")).to_have_text("Not answering")
        p.unroute("**/live/parameter")
        held[0].continue_()
        pumped(p, lambda: len(sent) == 2)
        assert sent[1]["value"] != sent[0]["value"], sent
        pumped(p, lambda: abs(s.rig.info["vocal_send"]["gain"]["value"] - sent[1]["value"]) < 1e-6)
        p.unroute("**/health")
        expect(p.locator(".desk-rig-word")).to_have_text(re.compile(r"^Up "), timeout=9000)
        page.close()


# Each shown amp tag whose words run past its own box, its strip's, or a
# box that clips it (the mix frame scrolls sideways, so it cuts), said
# "<channel>: <how>". The words' own extent, from a range over them.
TAG_CUT = """() => {
  const out = [], seen = {};
  for (const tag of document.querySelectorAll('.desk-strip-amp')) {
    if (tag.hidden || !tag.getBoundingClientRect().width) continue;
    const strip = tag.closest('.desk-strip'), name = strip.dataset.channel;
    seen[name] = tag.textContent;
    const range = document.createRange();
    range.selectNodeContents(tag);
    const words = range.getBoundingClientRect();
    const past = (box, what) => {
      if (words.left < box.left - 0.5 || words.right > box.right + 0.5) {
        out.push(`${name}: "${tag.textContent}" at ${words.left.toFixed(1)}-${words.right.toFixed(1)}, past ${what} at ${box.left.toFixed(1)}-${box.right.toFixed(1)}`);
      }
    };
    if (tag.scrollWidth > tag.clientWidth) out.push(`${name}: "${tag.textContent}" cut in its own box`);
    past(strip.getBoundingClientRect(), 'its strip');
    for (let a = tag.parentElement; a; a = a.parentElement) {
      if (getComputedStyle(a).overflowX !== 'visible') past(a.getBoundingClientRect(), a.className);
    }
  }
  return {cut: out, seen};
}"""


@pytest.mark.usefixtures("desk_skin")
@pytest.mark.parametrize("size", [pytest.param((1280, 800), id="laptop"), pytest.param((390, 844), id="phone")])
def test_every_strips_amp_tag_shows_its_words_whole(browser, size):
    """The last strip's tag was cut at the mix frame's edge at 1280, and the
    first's ran over the gap into the next strip: on the laptop, where a
    strip is 55 px, each tag has a line of its own under the name; on a
    phone it is beside the fader, where there is room. Each tag's words lie
    in its own box, its strip's and the frame's, at both sizes, in each
    skin."""
    with Served(channel_amps=("board",)) as s:
        page = Page(browser, s.url + "/#desk", width=size[0], height=size[1])
        p = page.page
        p.evaluate("() => localStorage.setItem('sushi-rig.visualiser', JSON.stringify({ on: false }))")
        p.reload()
        expect(p.locator('.desk-strip[data-channel="vocal"] .desk-strip-amp')).to_have_text("Dry")
        expect(p.locator('.desk-strip[data-channel="board"] .desk-strip-amp')).to_have_text("Amp")
        got = p.evaluate(TAG_CUT)
        assert got["seen"] == {"board": "Amp", "vocal": "Dry"}, got
        assert got["cut"] == []
        page.close()


def test_on_the_laptop_the_amp_tag_is_under_the_name_and_the_fader_a_line_lower(browser):
    """Where the tag's line is: centred under the strip's name, the fader's
    top 20 px down the fader row (the line, 12 px, and a gap), whether or
    not the strip has a tag, so nothing moves as one comes or goes; the
    name, the level and More where they were."""
    with Served(channel_amps=("board",)) as s:
        page = Page(browser, s.url + "/#desk", width=1280, height=800)
        p = page.page
        p.evaluate("() => localStorage.setItem('sushi-rig.visualiser', JSON.stringify({ on: false }))")
        p.reload()
        expect(p.locator('.desk-strip[data-channel="vocal"] .desk-strip-amp')).to_have_text("Dry")
        boxes = p.evaluate("""() => [...document.querySelectorAll('.desk-strip:not(.desk-strip-blank)')].map((s) => {
          const b = (sel) => { const r = (sel ? s.querySelector(sel) : s).getBoundingClientRect(); return [r.left, r.top, r.width, r.height]; };
          const tag = s.querySelector('.desk-strip-amp'), range = document.createRange();
          range.selectNodeContents(tag);
          const w = range.getBoundingClientRect();
          return {strip: b(null), name: b('.desk-strip-name'), row: b('.desk-strip-fader'), fader: b('.desk-fader'),
                  tag: b('.desk-strip-amp'), words: [w.left, w.right], db: b('.desk-strip-db'), more: b('.desk-strip-more')}; })""")
        # Within half a pixel, so a fractional zoom's rounding is not a move.
        def at(a, b):
            return abs(a - b) <= 0.5

        for b in boxes:
            left, top, width, _ = b["strip"]
            assert at(b["tag"][1], b["row"][1]) and at(b["tag"][3], 12), b
            assert abs((b["words"][0] + b["words"][1]) / 2 - (left + width / 2)) <= 1, b
            assert at(b["fader"][1], b["row"][1] + 20) and at(b["fader"][3], b["row"][3] - 20), b
            assert at(b["name"][1] + b["name"][3] + 8, b["row"][1]), b
        assert at(boxes[0]["fader"][1], boxes[1]["fader"][1]), "the same line on every strip"
        page.close()
