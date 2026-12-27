"""A channel's own amp on the desk (#128 step 4, ADR-0003 "What the desk
needs"): an amp unit per amped channel, its model and levels, a model
change that says which channel's amp restarts, a strip's amp tag, and Add
amp and Remove amp in a channel's panel.

Two parts, as test_ui_desk_amp.py is laid out. First rig.js's decisions,
imported into a bare page and called: which channels have their own amps
and where their units are pinned (`R.deskChannelAmps`, `R.deskAmpWhose`,
`R.deskRackPins`), a channel's card, unit, More and panel in its own words
(`R.ampCard` with `channel`, `R.deskAmpUnit`, `R.deskAmpMore`,
`R.deskAmpPanel`, `R.ampModelOutcome`) and its calls, the strip's tag
(`R.deskStripAmp`), and the panel's Add amp and Remove amp in each amp form
(`R.deskChannelAmpKey`) with the set-up screen's save body it makes. Then
the desk in Chromium at 1280x800 against a real agent: for the units, over
`ui_fake.Served(channel_amps=...)`, the agent's real channel amp routes
(`GET /channels/<name>/amp`, `/parameter`, `/model`) over a FakeCarla per
OSC port, a compiled config's `_amps` as the compiler writes them, invented
models and a stand-in for the supervisor's `restart_channel_amp`; for Add
and Remove, over `Served(save=True)`, the agent's real `GET` and `POST
/rigs/{rig}/layout` writing a temporary checkout's rig file through the real
compiler, on the frozen laptop's machine file.

Not here: the real rig, Carla, what a model change sounds like (that the
other channels keep playing is the supervisor's restart of one Carla,
tests/test_amp_channels_run.py, not heard anywhere), two channel amps' CPU
(not measured: the desk says so and shows no figure), a channel amp's
faults marked on its tab, and a touch screen.
"""

from __future__ import annotations

import re

import pytest
import yaml

pytest.importorskip("aiohttp")

from test_ui import MODELS, amp_answer, blank, browser, expect, rigjs  # noqa: E402,F401
from test_ui_desk_amp import amp_desk, line, unit  # noqa: E402
from test_ui_desk_left import settled  # noqa: E402
from test_ui_desk import until  # noqa: E402
from ui_fake import RIG_FILE, Served, nam  # noqa: E402

from rig_fixtures import FROZEN_LAPTOP, FROZEN_SYNTH_MACHINE  # noqa: E402
from sushi_rig.amp import DEFAULTS, PARAMETER_INDEX  # noqa: E402
from sushi_rig.rigedit import has_amp  # noqa: E402
from sushi_rig.rigfile import empty_amp_problem, has_empty_amp  # noqa: E402

# --------------------------------------------------------------------------- #
# rig.js: the decisions
# --------------------------------------------------------------------------- #

TABS = [{"id": "board", "label": "board", "master": False}, {"id": "vocal", "label": "vocal", "master": False},
        {"id": "master", "label": "Master", "master": True}]


def health(children, running=True):
    return {"ok": True, "body": {"rig": {"running": running, "children": children}}}


def test_a_channels_own_amp_is_read_from_health_and_pinned_at_the_head_of_its_own_chain(blank):
    out = rigjs(blank, """const [b, v, m] = arg.tabs;
      const own = R.deskChannelAmps(arg.up);
      return {own, down: R.deskChannelAmps(arg.down), shared: R.deskChannelAmps(arg.shared), none: R.deskChannelAmps(null),
        pins: [R.deskRackPins(b, {own}), R.deskRackPins(v, {own}), R.deskRackPins(m, {own: ['master']}),
               R.deskRackPins(b, {ampOn: 'board', amp: true})],
        whose: [R.deskAmpWhose(b, own), R.deskAmpWhose(v, own), R.deskAmpWhose(m, ['master']), R.deskAmpWhose(null, own),
                R.deskAmpWhose(b)]};""",
                {"tabs": TABS, "up": health({"sushi": {}, "amp-board": {}, "amp-keys": {}}),
                 "down": health({"amp-board": {}}, running=False), "shared": health({"sushi": {}, "amp": {}})})
    assert out["own"] == ["board", "keys"], "each Carla of a channel's own, by its child's name"
    assert out["down"] == [] and out["none"] == [] and out["shared"] == [], "the shared amp's Carla is not a channel's"
    assert out["pins"][0] == {"amp": True, "limiter": False, "places": 7}, "its own amp, at the head of its chain"
    assert out["pins"][1] == {"amp": False, "limiter": False, "places": 8}, "a channel with none pins none"
    assert out["pins"][2] == {"amp": False, "limiter": True, "places": 7}, "never on Master"
    assert out["pins"][3] == out["pins"][0], "the shared amp pinned as it was"
    assert out["whose"] == ["board", None, None, None, None]


def channel_answer(channel="board", **over):
    answer = amp_answer(**over)
    answer["body"].update(channel=channel, role="guitar-in", engine=f"Carla-{channel}", osc_port=22760)
    return answer


def test_a_channels_card_is_its_own_its_model_the_one_playing_and_its_words_name_it(blank):
    models = {**MODELS, "body": {**MODELS["body"], "models": [
        {**m, "playing": m["model"] == "Edge.nam"} for m in MODELS["body"]["models"]]}}
    out = rigjs(blank, """const card = R.ampCard(arg.amp, arg.models, {channel: 'board'});
      return {card, unit: R.deskAmpUnit(card),
        down: R.ampCard(arg.down, arg.models, {channel: 'board'}),
        unheld: R.ampCard(arg.unheld, arg.models, {channel: 'board'}).picker.why,
        gone: R.ampCard({ok: false, code: 'no_channel_amp', reason: 'x'}, null, {channel: 'board'}),
        noamp: R.ampCard({ok: false, code: 'no_amp', reason: 'started with --no-amp', body: {add_amp: true, rig: 'r'}}, arg.models, {channel: 'board'}),
        failed: R.deskAmpUnit(R.ampCard({ok: false, status: 0, reason: 'the agent did not answer'}, null, {channel: 'board'})),
        shared: R.ampCard(arg.shared, arg.models),
        more: [R.deskAmpMore({channel: 'board'}), R.deskAmpMore({locked: true, channel: 'board'}), R.deskAmpMore({})]};""",
                {"amp": channel_answer(), "models": models, "down": channel_answer(carla={"pid": 1, "alive": False}),
                 "unheld": channel_answer(held=False), "shared": amp_answer()})
    card = out["card"]
    assert card["channel"] == "board" and card["state"] == "up"
    # amp/models' `playing` is the shared amp's (Edge here); board's own
    # amp plays the model its own answer names.
    assert [(o["model"], o["playing"], o["usable"], o["label"]) for o in card["picker"]["options"]] == [
        ("Clean Room.nam", True, False, "Clean Room (playing)"), ("Edge.nam", False, True, "Edge"),
        ("Slow Tape.nam", False, False, "Slow Tape (cannot be played here)")]
    assert card["picker"]["warning"] == ("Changing the model restarts board's amp alone: board's sound cuts out for a "
                                         "moment while it does. The other channels keep playing.")
    u = out["unit"]
    assert u["aria"] == "board's amp: Clean Room" and u["channel"] == "board"
    assert u["title"].startswith("board's amp: Clean Room\namp/models/Clean Room.nam")
    assert u["light"]["label"] == "board's amp: playing"
    assert out["down"]["picker"]["why"] == "board's Carla is not running, so board's amp cannot be changed: restart the rig."
    assert "cannot restart board's amp alone" in out["unheld"]
    assert out["gone"] == {"state": "hidden"}, "a restart onto a file without it: the unit keeps what it showed"
    assert out["noamp"]["state"] == "none" and out["noamp"]["addAmp"] is None, "a channel's card offers no Add amp"
    assert out["failed"]["name"] == "Not read" and out["failed"]["title"].startswith("board's amp could not be read")
    # The shared amp's card is as it was: amp/models' own `playing`.
    assert [o["playing"] for o in out["shared"]["picker"]["options"]] == [False, True, False]
    assert "channel" not in out["shared"]
    own, held, shared = out["more"]
    assert own["aria"] == "board's amp's model and levels" and held["title"].startswith("board's amp's model and levels.\nHeld in Play")
    assert shared["aria"] == "The amp's model and levels"


def test_a_channels_load_says_its_amp_alone_restarts_and_the_others_keep_playing(blank):
    out = rigjs(blank, """const card = R.ampCard(arg.amp, arg.models, {channel: 'board'});
      const first = R.deskAmpPanel(card, {choice: 'Edge.nam'});
      const arm = {key: first.load.armKey, what: 'restart', over: first.load.playing};
      const shared = R.deskAmpPanel(R.ampCard(arg.shared, arg.models), {choice: 'Edge.nam'});
      return {first, armed: R.deskAmpPanel(card, {choice: 'Edge.nam', arm}),
        other: R.deskAmpPanel(R.ampCard({...arg.amp, body: {...arg.amp.body, channel: 'keys'}}, arg.models, {channel: 'keys'}),
                              {choice: 'Edge.nam', arm}),
        sharedKey: shared.load.armKey,
        calls: [R.channelAmpParameterCall('board', 'Output Lvl', -2), R.channelAmpModelCall('my board', 'Edge.nam')],
        said: [R.ampModelOutcome('Edge.nam', arg.ok, 'board'),
               R.ampModelOutcome('Edge.nam', {ok: true, body: {changed: true}}, 'board'),
               R.ampModelOutcome('Edge.nam', {ok: false, reason: 'Carla did not start', body: {restored: false}}, 'board'),
               R.ampModelOutcome('Edge.nam', {ok: true, body: {changed: true}})]};""",
                {"amp": channel_answer(), "models": MODELS, "shared": amp_answer(),
                 "ok": {"ok": True, "body": {"changed": True, "message": "channel board's amp now plays Edge.nam. Its sound "
                                                                          "stopped for 0.4 s while its Carla restarted; the rest of the rig played on"}}})
    first, armed, other = out["first"], out["armed"], out["other"]
    assert first["load"]["armKey"] != out["sharedKey"], "board's Load is its own key, not the shared amp's"
    assert first["load"]["title"] == ("Load Edge: board's amp restarts on it, and board's sound cuts out meanwhile; the "
                                      "other channels keep playing. Press twice: a first press asks. Undo puts the model back.")
    assert first["model"]["title"].startswith("board's amp: Clean Room")
    assert armed["load"]["armed"] and armed["load"]["label"] == "Restart?"
    assert armed["load"]["tell"] == "Press Load again to load Edge: board's amp restarts, and the other channels keep playing"
    assert not other["load"]["armed"], "board's arm is not keys' Load"
    assert out["calls"] == [{"path": "/channels/board/amp/parameter", "json": {"name": "Output Lvl", "value": -2}},
                            {"path": "/channels/my%20board/amp/model", "json": {"model": "Edge.nam"}}]
    said, plain, failed, shared = out["said"]
    assert said["title"] == "board's amp: Edge" and said["text"].endswith("the rest of the rig played on")
    assert plain["text"] == "board's amp now plays Edge; the other channels played on."
    assert failed["title"] == "board's amp model not changed: Edge"
    assert failed["reason"] == "Carla did not start board's amp did not come back: restart the rig."
    assert shared["title"] == "Amp: Edge" and shared["text"] == "The amp now plays Edge."


FILED = [{"name": "board", "input": "guitar-in"}, {"name": "dry", "input": "guitar-in"},
         {"name": "vocal", "input": "vocal-in"}]


def test_a_strips_tag_says_whether_its_channel_plays_through_an_amp(blank):
    out = rigjs(blank, """const place = {role: 'guitar-in', dry: ['dry']};
      const own = (n) => R.deskStripAmp(n, {own: ['board']});
      const shared = (n, filed = arg) => R.deskStripAmp(n, {shared: true, place, filed});
      return {own: ['board', 'vocal'].map(own), shared: ['board', 'dry', 'vocal'].map((n) => shared(n)),
        reading: shared('board', null), none: R.deskStripAmp('board', {}), gone: shared('ghost')};""", FILED)
    (board, vocal), (behind, dry, off) = out["own"], out["shared"]
    assert (board["kind"], board["text"]) == ("own", "Amp") and "an amp of its own" in board["title"]
    assert (vocal["kind"], vocal["text"]) == ("none", "Dry") and vocal["title"] == "vocal has no amp: it plays dry."
    assert (behind["kind"], behind["title"]) == ("shared", "board plays through the shared amp, on guitar-in.")
    assert dry["kind"] == "none", "set to no amp on the shared amp's role: dry"
    assert off["kind"] == "none", "on another input: dry"
    assert out["reading"] is None, "the shared amp's channels are not known before the file is read"
    assert out["none"] is None, "a rig with no amp tags no strip"
    assert out["gone"]["kind"] == "none"


SHARED_RAW = {"name": "r", "amp": {"plugin": "nam", "model": "amp/models/x.nam"}, "channels": [
    {"name": "board", "input": "guitar-in", "chain": []},
    {"name": "dry", "input": "guitar-in", "chain": [], "amp": "none"},
    {"name": "vocal", "input": "vocal-in", "chain": []}], "master": {"output": "monitor-out"}}
OWN_RAW = {"name": "r", "channels": [
    {"name": "board", "input": "guitar-in", "chain": [], "amp": {"plugin": "nam", "model": "amp/models/Clean Room.nam",
                                                                "parameters": {"Output Lvl": 4.0}}},
    {"name": "vocal", "input": "vocal-in", "chain": []}], "master": {"output": "monitor-out"}}


def test_add_and_remove_amp_follow_the_rigs_amp_form_and_save_as_the_set_up_screen_does(blank):
    out = rigjs(blank, """const {shared, own, models} = arg;
      const k = (name, raw, more = {}) => R.deskChannelAmpKey(name, {raw, rig: 'r', models, ...more});
      const body = (name, raw, key) => R.setupLayoutBody(R.setupWithChannelAmp(raw, name, key.value, key.model), raw)
        .channels.find((c) => c.name === name);
      const s = {board: k('board', shared), dry: k('dry', shared), vocal: k('vocal', shared)};
      const o = {board: k('board', own), vocal: k('vocal', own), chosen: k('vocal', own, {choice: 'amp/models/Edge.nam'}),
        plays: k('board', own, {plays: 'none'})};
      return {s, o,
        bodies: [body('board', shared, s.board), body('dry', shared, s.dry), body('board', own, o.board),
                 body('vocal', own, o.chosen)],
        none: k('board', {channels: [{name: 'board', input: 'guitar-in'}]}), reading: k('board', null),
        ghost: k('ghost', own), held: k('board', own, {locked: true}).key.held, writing: k('board', own, {writing: true}).key,
        noModels: k('vocal', own, {models: null}).key.off};""",
                {"shared": SHARED_RAW, "own": OWN_RAW, "models": MODELS})
    s, o = out["s"], out["o"]
    # One shared amp: behind it, or set to no amp, on its input; another
    # input cannot be put behind it.
    assert (s["board"]["words"]["text"], s["board"]["key"]["label"], s["board"]["value"]) == ("Shared amp", "Remove amp", "none")
    assert (s["dry"]["words"]["text"], s["dry"]["key"]["label"], s["dry"]["value"]) == ("No amp", "Add amp", "shared")
    assert s["dry"]["key"]["off"] is None and not s["dry"]["picker"]
    assert s["vocal"]["key"]["off"]["text"] == "Not offered"
    assert "the shared amp serves one input" in s["vocal"]["key"]["off"]["title"]
    # An amp per channel: its own, or one of amp/models to give it.
    assert (o["board"]["words"]["text"], o["board"]["key"]["label"], o["board"]["value"]) == (
        "Own amp · Clean Room", "Remove amp", "none")
    assert (o["vocal"]["key"]["label"], o["vocal"]["picker"], o["vocal"]["key"]["off"]["text"]) == ("Add amp", True, "Choose first")
    assert [x["model"] for x in o["vocal"]["options"]] == [
        "amp/models/Clean Room.nam", "amp/models/Edge.nam", "amp/models/Slow Tape.nam"]
    assert [x["usable"] for x in o["vocal"]["options"]] == [True, True, False]
    assert o["chosen"]["key"]["off"] is None and o["chosen"]["model"] == "amp/models/Edge.nam"
    assert "CPU on the rig is not measured yet" in o["chosen"]["key"]["title"]
    assert o["plays"]["words"] == {"text": "Own amp · Clean Room · Reload", "title": (
        "board has an amp of its own in r's file: Clean Room.\nIt plays dry until Reload plays the file.")}
    # What Save sends: the set-up screen's body for that channel, its own
    # amp's knobs left to the file (#445's review, M2).
    assert out["bodies"] == [
        {"name": "board", "input": "guitar-in", "amp": "none", "group": None},
        {"name": "dry", "input": "guitar-in", "amp": None, "group": None},
        {"name": "board", "input": "guitar-in", "amp": None, "group": None},
        {"name": "vocal", "input": "vocal-in", "amp": {"model": "amp/models/Edge.nam"}, "group": None}]
    assert out["none"] is None, "a rig of no amp form keeps the old card's offer (Add amp writes the shared amp)"
    assert out["reading"] is None
    assert out["ghost"]["key"]["off"]["text"] == "Not in file"
    assert out["held"]["text"] == "Edit first" and "adding or removing a channel's amp" in out["held"]["title"]
    assert out["writing"]["busy"] is True
    assert out["noModels"]["text"] == "Reading"


HAS_AMP_RAWS = [
    {"amp": {}, "channels": [{"name": "board", "input": "guitar-in"}]},
    {"amp": None, "channels": [{"name": "board", "input": "guitar-in"}]},
    {"amp": {"plugin": "nam", "model": "amp/models/x.nam"}, "channels": [{"name": "board", "input": "guitar-in"}]},
    {"amp": {}, "channels": [{"name": "board", "input": "guitar-in", "amp": {"model": "amp/models/x.nam"}}]},
    {"channels": [{"name": "board", "input": "guitar-in", "amp": "none"}]},
    {"channels": [{"name": "board", "input": "guitar-in", "amp": None}]},
    {"amp": [1], "channels": [{"name": "board", "input": "guitar-in"}]},
]


def test_an_empty_or_blank_shared_amp_keeps_the_old_cards_add_amp_as_has_amp_reads_it(blank):
    """#478 (Sonny, 26 Dec): an empty or blank rig-level `amp:` reads as the
    shared amp's form, but `rigedit.has_amp` counts it as no amp, so the
    agent's Add amp writes a real shared amp in its place. The channel's
    panel leaves that offer to the old card (no Remove amp of an amp that
    is not there); `setupHasAmp` reads each file as `has_amp` does."""
    got = rigjs(blank, """return {has: arg.map((raw) => R.setupHasAmp(raw)),
      keys: arg.map((raw) => { const k = R.deskChannelAmpKey('board', {raw, rig: 'r'}); return k ? k.key.label : null; })};""",
                HAS_AMP_RAWS)
    assert got["has"] == [has_amp(raw) for raw in HAS_AMP_RAWS]
    assert got["has"] == [False, False, True, True, False, False, True]
    # The fourth: beside board's own amp, the empty `amp:` gives no form's
    # key (#473's fourth review, L1; the next test).
    assert got["keys"] == [None, None, "Remove amp", "Amp", None, None, None]


def test_beside_a_channels_own_amp_an_empty_or_blank_amp_offers_no_key_and_says_why(blank):
    """#473's fourth review, L1: with an empty or blank rig-level `amp:`
    (`rigfile.has_empty_amp`) and board's own amp, the file reads as the
    shared amp's form and as having an amp, so board's panel offered Remove
    amp from behind the shared amp: pressed, it wrote `amp: none` over
    board's own amp (blank), or met a 400 (empty). Neither form's key is
    offered now, but the compiler's reason; with no channel amp, the old
    card's Add amp stays the offer (null), as `has_amp` has it."""
    got = rigjs(blank, """const own = {model: 'amp/models/x.nam'};
      const raws = [{amp: {}, own: true}, {amp: null, own: true}, {amp: {}, own: false}, {amp: null, own: false}]
        .map(({amp, own: has}) => ({amp, channels: [{name: 'board', input: 'guitar-in', ...(has ? {amp: own} : {})},
                                                    {name: 'vocal', input: 'vocal-in'}]}));
      return {empty: raws.map((raw) => R.setupEmptyAmp(raw)),
              keys: raws.map((raw) => ['board', 'vocal'].map((n) => R.deskChannelAmpKey(n, {raw, rig: 'r'})))};""")
    assert got["empty"] == [True, True, True, True]
    assert got["empty"] == [has_empty_amp({"amp": amp}) for amp in ({}, None, {}, None)]
    for keys, shape in zip(got["keys"][:2], ("{}", "blank")):
        for k in keys:
            assert (k["which"], k["value"], k["model"], k["picker"]) == ("chanamp", None, None, False)
            assert k["words"]["text"] == "Empty amp: in file"
            assert (k["key"]["label"], k["key"]["off"]["text"]) == ("Amp", "Not offered")
            assert k["key"]["off"]["title"] == (
                f"r's file has an empty rig-level amp: ({shape}), which the compiler refuses: name a model for the "
                "shared amp, or leave amp: out. Set up's Amps, or the shared amp's model there, mends it.")
            assert "name a model for the shared amp, or leave amp: out" in empty_amp_problem({})
    assert got["keys"][2:] == [[None, None], [None, None]]
    others = [{"amp": {"model": "amp/models/x.nam"}}, {}, {"amp": []}, {"amp": [1]}, {"amp": "x"}]
    assert rigjs(blank, "return arg.map((raw) => R.setupEmptyAmp(raw));", others) == [
        has_empty_amp(raw) for raw in others] == [False] * 5


def test_a_synth_channel_is_offered_no_amp_in_either_form_as_the_compiler_refuses_one(blank):
    """#473's review, L1: a synth channel (`input: midi`, #286) has no audio
    in, and the compiler refuses an `amp:` on one ("an amp: only on an audio
    channel"). Add amp is shown off with that reason in both forms, with no
    model picker, even with a model chosen; Set up is not pointed to."""
    synth = {"name": "synth", "input": "midi", "chain": [{"name": "voice", "uri": "urn:x"}]}
    out = rigjs(blank, """const {shared, own, models, synth} = arg;
      const k = (raw) => R.deskChannelAmpKey('synth', {raw: {...raw, channels: [...raw.channels, synth]}, rig: 'r', models,
        choice: 'amp/models/Edge.nam'});
      return [k(shared), k(own)];""", {"shared": SHARED_RAW, "own": OWN_RAW, "models": MODELS, "synth": synth})
    for key, form in zip(out, ("shared", "own")):
        assert key["key"]["label"] == "Add amp", form
        assert key["key"]["off"] == {"text": "Not offered", "title": (
            "synth is a synth channel (input: midi), with no audio input for an amp: an amp goes only on an audio "
            "channel.")}, form
        assert "Set up" not in key["key"]["title"], form
        assert key["picker"] is False and key["options"] == [] and key["model"] is None, form
        assert key["words"] == {"text": "No amp", "title": "synth is a synth channel in r's file: it has no audio input "
                                                           "for an amp."}, form


def test_play_holds_a_channels_amp_added_or_removed(blank):
    out = rigjs(blank, "return [R.PLAY_RULE.channel_amp, R.playHeld(true, 'channel_amp'), R.playHeld(false, 'channel_amp')];")
    rule, held, edit = out
    assert rule == {"play": "held", "why": "adding or removing a channel's amp changes the rig's shape"}
    assert held["text"] == "Edit first" and edit is None


# --------------------------------------------------------------------------- #
# Chromium: a channel's own amp, over the agent's real routes
# --------------------------------------------------------------------------- #


def strip_amp(p, channel):
    return p.locator(f'.desk-strip[data-channel="{channel}"] .desk-strip-amp')


def test_each_amped_channels_tab_has_its_own_amp_unit_whose_levels_go_to_its_own_carla(browser):
    with Served(channel_amps=("board",)) as s:
        page = amp_desk(browser, s)
        p = page.page
        expect(unit(p)).to_be_visible()
        expect(unit(p)).to_have_attribute("aria-label", "board's amp: Clean Room")
        expect(unit(p)).to_have_attribute("data-channel", "board")
        expect(unit(p).locator(".desk-dial-value")).to_have_text(["0.0", "−3.0"])
        # The strips: board through its own amp, vocal dry.
        expect(strip_amp(p, "board")).to_have_text("Amp")
        expect(strip_amp(p, "board")).to_have_attribute("data-amp", "own")
        expect(strip_amp(p, "vocal")).to_have_text("Dry")
        expect(p.locator('.desk-strip[data-channel="board"]')).to_have_attribute("aria-label", "board channel, its own amp")
        sent = []
        p.on("request", lambda r: sent.append((r.url.split("/", 3)[3], r.post_data_json)) if r.method == "POST" else None)
        dial = unit(p).get_by_role("slider", name="board's amp Output Lvl")
        dial.focus()
        p.keyboard.press("ArrowUp")
        # board's Carla, on the first channel amp's port (22760), on its
        # own engine's path.
        until(lambda: 22760 in s.amp.channel_carlas and s.amp.channel_carlas[22760].sent)
        assert list(s.amp.channel_carlas) == [22760]
        address, (index, value) = s.amp.channel_carlas[22760].sent[-1]
        assert (address, index) == ("/Carla_board/0/set_parameter_value", PARAMETER_INDEX["Output Lvl"])
        assert abs(value - -2.8) < 1e-6
        expect(unit(p).locator(".desk-dial-value").nth(1)).to_have_text("−2.8")
        assert sent == [("channels/board/amp/parameter", {"name": "Output Lvl", "value": -2.8})]
        assert s.amp.carla.values() == {}, "nothing to the shared amp's Carla"
        # vocal has none: no unit on its chain.
        p.locator('.desk-tab[data-tab="vocal"]').click()
        expect(unit(p)).to_be_hidden()
        page.close()


def test_a_channels_model_change_says_its_amp_restarts_and_the_others_keep_playing(browser):
    with Served(channel_amps=("board", "vocal")) as s:
        page = amp_desk(browser, s)
        p = page.page
        p.locator('.desk-tab[data-tab="vocal"]').click()
        expect(unit(p)).to_have_attribute("aria-label", "vocal's amp: Clean Room")
        unit(p).locator(".desk-amp-more").click()
        expect(p.locator(".desk-panel-name")).to_have_text("vocal's amp · Clean Room")
        picker = p.locator(".desk-amp").get_by_role("combobox", name="vocal's amp model")
        expect(picker.locator("option:checked")).to_have_text("Clean Room")
        picker.select_option(label="Edge")
        load = p.locator(".desk-amp .desk-amp-load")
        expect(load).to_have_attribute("title", re.compile(r"vocal's amp restarts on it.*the other channels keep playing"))
        load.click()
        expect(load).to_have_text("Restart?")
        expect(line(p)).to_have_text("Press Load again to load Edge: vocal's amp restarts, and the other channels keep playing")
        settled(p)
        assert s.amp.channel_restarts == [] and s.amp.restarts == []
        load.click()
        until(lambda: s.amp.channel_restarts)
        (restart,) = s.amp.channel_restarts
        assert (restart["channel"], restart["model"]) == ("vocal", "amp/models/Edge.nam")
        assert s.amp.restarts == [], "the shared amp's restart is not called"
        expect(line(p)).to_have_text("vocal's amp: Edge")
        expect(unit(p)).to_have_attribute("aria-label", "vocal's amp: Edge")
        # board's own amp is as it was.
        p.locator(".desk-panel-close").click()
        p.locator('.desk-tab[data-tab="board"]').click()
        expect(unit(p)).to_have_attribute("aria-label", "board's amp: Clean Room")
        page.close()


# --------------------------------------------------------------------------- #
# Chromium: Add amp and Remove amp in a channel's panel, over a rig file
# --------------------------------------------------------------------------- #

OWN_AMP = "  amp:\n    model: amp/models/Clean Room.nam\n"
SHARED_AMP = "amp:\n  plugin: nam\n  model: amp/models/Clean Room.nam\n"


def file_served(rig_file, machine=FROZEN_LAPTOP):
    served = Served(save=True, rig_file=rig_file)
    served.__enter__()
    served.save.machine.write_text(machine.read_text())
    models = served.save.root / "amp" / "models"
    models.mkdir(parents=True)
    nam(models / "Clean Room.nam", "Invented Twin Clean Room Mic")
    nam(models / "Edge.nam", "Invented Edge Drive 2")
    return served


def saved(served):
    return {c["name"]: c for c in yaml.safe_load(
        (served.save.root / "config" / "rigs" / "electric_board.yaml").read_text())["channels"]}


def amp_section(p, channel):
    p.locator(f'.desk-strip[data-channel="{channel}"] .desk-strip-more').click()
    section = p.locator(".desk-amp-offer-section")
    expect(section).to_be_visible()
    return section


def test_with_an_amp_per_channel_add_amp_gives_a_channel_one_and_remove_amp_takes_it_out(browser):
    rig = RIG_FILE.replace("  width: mono\n  chain:\n  - name: overdrive", "  width: mono\n" + OWN_AMP
                           + "  chain:\n  - name: overdrive", 1)
    assert OWN_AMP in rig
    s = file_served(rig)
    try:
        page = amp_desk(browser, s)
        p = page.page
        section = amp_section(p, "vocal")
        expect(section.locator(".desk-amp-offer-says")).to_have_text("No amp")
        key = section.locator(".desk-amp-offer")
        expect(key).to_have_text("Add amp")
        expect(key).to_have_attribute("aria-disabled", "true")
        picker = section.get_by_role("combobox", name="vocal's amp to add")
        expect(picker.locator("option")).to_have_text(["Choose…", "Clean Room", "Edge"])
        picker.select_option(label="Edge")
        expect(key).not_to_have_attribute("aria-disabled", "true")
        expect(key).to_have_attribute("title", re.compile(r"CPU on the rig is not measured yet"))
        key.click()
        expect(line(p)).to_have_text("Changed vocal's amp")
        assert saved(s)["vocal"]["amp"] == {"model": "amp/models/Edge.nam"}
        assert saved(s)["board"]["amp"] == {"model": "amp/models/Clean Room.nam"}, "board's own amp as it was"
        expect(section.locator(".desk-amp-offer-says")).to_have_text(re.compile(r"^Own amp · Edge"))
        expect(key).to_have_text("Remove amp")
        # board's: taken out, board dry.
        p.locator(".desk-panel-close").click()
        section = amp_section(p, "board")
        key = section.locator(".desk-amp-offer")
        expect(key).to_have_text("Remove amp")
        key.click()
        expect(line(p)).to_have_text("Changed board's amp")
        assert "amp" not in saved(s)["board"]
        assert saved(s)["vocal"]["amp"] == {"model": "amp/models/Edge.nam"}
        expect(key).to_have_text("Add amp")
        page.close()
    finally:
        s.__exit__(None, None, None)


def test_with_one_shared_amp_remove_amp_sets_a_channel_to_no_amp_and_add_amp_puts_it_back(browser):
    rig = RIG_FILE.replace("channels:\n", SHARED_AMP + "channels:\n", 1)
    rig = rig.replace("master:\n", "- name: second\n  input: guitar-in\n  width: mono\n  chain: []\nmaster:\n", 1)
    s = file_served(rig)
    try:
        page = amp_desk(browser, s)
        p = page.page
        section = amp_section(p, "board")
        expect(section.locator(".desk-amp-offer-says")).to_have_text(re.compile(r"^Shared amp"))
        key = section.locator(".desk-amp-offer")
        expect(key).to_have_text("Remove amp")
        key.click()
        expect(line(p)).to_have_text("Changed board's amp")
        assert saved(s)["board"]["amp"] == "none"
        assert "amp" not in saved(s)["second"], "second still behind the shared amp"
        expect(key).to_have_text("Add amp")
        key.click()
        until(lambda: "amp" not in saved(s)["board"])
        expect(line(p)).to_have_text("Changed board's amp")
        expect(key).to_have_text("Remove amp")
        # vocal, on another input: not offered, and why.
        p.locator(".desk-panel-close").click()
        section = amp_section(p, "vocal")
        key = section.locator(".desk-amp-offer")
        expect(key).to_have_attribute("aria-disabled", "true")
        expect(key).to_have_attribute("title", re.compile(r"the shared amp serves one input"))
        page.close()
    finally:
        s.__exit__(None, None, None)


@pytest.mark.parametrize("empty", ["amp: {}\n", "amp:\n"], ids=["empty", "blank"])
def test_beside_board_own_amp_an_empty_or_blank_amp_offers_no_key_and_a_press_writes_nothing(browser, empty):
    """#473's fourth review, L1, the reviewer's case: board's own amp, and an
    empty or blank rig-level `amp:` written by hand. The panel said "Shared
    amp" and offered Remove amp, which wrote `amp: none` over board's own
    amp (blank) or met a 400 (empty). Now no key: the compiler's reason, and
    a press writes nothing."""
    rig = RIG_FILE.replace("  width: mono\n  chain:\n  - name: overdrive", "  width: mono\n" + OWN_AMP
                           + "  chain:\n  - name: overdrive", 1)
    assert OWN_AMP in rig
    s = file_served(rig)
    try:
        path = s.save.root / "config" / "rigs" / "electric_board.yaml"
        text = path.read_text()
        assert text.count("\nchannels:\n") == 1 and "\namp:" not in text
        path.write_text(text.replace("\nchannels:\n", "\n" + empty + "channels:\n"))  # after the rig is up
        before = path.read_bytes()
        page = amp_desk(browser, s)
        p = page.page
        section = amp_section(p, "board")
        says = section.locator(".desk-amp-offer-says")
        expect(says).to_have_text("Empty amp: in file")
        expect(says).to_have_attribute("title", re.compile(r"empty rig-level amp: .*which the compiler refuses: "
                                                           r"name a model for the shared amp, or leave amp: out"))
        key = section.locator(".desk-amp-offer")
        expect(key).to_have_text("Amp")
        expect(key).to_have_attribute("aria-disabled", "true")
        expect(key).to_have_attribute("title", re.compile(r"Set up's Amps, or the shared amp's model there, mends it"))
        key.click(force=True)  # aria-disabled: Playwright's click would wait for it
        expect(line(p)).to_contain_text("Not offered")
        settled(p)
        assert path.read_bytes() == before
        assert saved(s)["board"]["amp"] == {"model": "amp/models/Clean Room.nam"}
        page.close()
    finally:
        s.__exit__(None, None, None)


def test_a_file_changed_between_the_panel_and_the_press_is_refused_and_written_over_by_nothing(browser):
    """#473's review, L2: Add amp and Remove amp are drawn from the rig's
    file as read when the panel opened. Changed since (here by hand, as an
    edit elsewhere would), the press reads it again, sees board's amp is no
    longer what the key was drawn from, writes nothing and says so."""
    rig = RIG_FILE.replace("  width: mono\n  chain:\n  - name: overdrive", "  width: mono\n" + OWN_AMP
                           + "  chain:\n  - name: overdrive", 1)
    s = file_served(rig)
    try:
        page = amp_desk(browser, s)
        p = page.page
        section = amp_section(p, "board")
        key = section.locator(".desk-amp-offer")
        expect(key).to_have_text("Remove amp")
        path = s.save.root / "config" / "rigs" / "electric_board.yaml"
        by_hand = path.read_text().replace(OWN_AMP, "", 1)
        assert by_hand != path.read_text()
        path.write_text(by_hand)
        key.click()
        expect(line(p)).to_have_text("Not changed: board's amp")
        expect(p.locator(".desk-msg")).to_have_attribute("title", re.compile(
            re.escape("electric_board's file changed since it was read: look again, and press once more.")))
        settled(p)
        assert path.read_text() == by_hand, "nothing written over the edit"
        # Drawn again from the file as it is: board has no amp now.
        expect(key).to_have_text("Add amp")
        page.close()
    finally:
        s.__exit__(None, None, None)


def test_a_channels_panel_opening_reads_the_rig_file_once_and_its_channels_answer_late_redraws_nothing(browser):
    """The panel opening reads the rig's file for Add amp and Remove amp once.
    Its read of every rig's channels, answering after an edit by hand, does
    not read the file again: a second read redrew Remove amp as a disabled
    Add amp from the edit, unpressed, and the press above then waited on it
    for good (the flake of the test before this one, CI, 27 Dec 2026)."""
    rig = RIG_FILE.replace("  width: mono\n  chain:\n  - name: overdrive", "  width: mono\n" + OWN_AMP
                           + "  chain:\n  - name: overdrive", 1)
    s = file_served(rig)
    try:
        page = amp_desk(browser, s)
        p = page.page
        layouts, held, going = [], [], []
        p.on("request", lambda r: layouts.append(r.url) if r.url.endswith("/rigs/electric_board/layout") else None)
        p.route(re.compile(r".*/rigs/[^/]+/channels$"),
                lambda route: route.continue_() if going else held.append(route))
        section = amp_section(p, "board")
        key = section.locator(".desk-amp-offer")
        expect(key).to_have_text("Remove amp")
        ours = "/rigs/electric_board/channels"
        until(lambda: any(r.request.url.endswith(ours) for r in held))
        assert len(layouts) == 1
        path = s.save.root / "config" / "rigs" / "electric_board.yaml"
        path.write_text(path.read_text().replace(OWN_AMP, "", 1))
        with p.expect_request_finished(lambda r: r.url.endswith(ours)):
            going.append(True)
            for route in held:
                route.continue_()
        settled(p)
        settled(p)
        assert len(layouts) == 1, "the file read once, as the panel opened"
        expect(key).to_have_text("Remove amp")
        expect(key).not_to_have_attribute("aria-disabled", "true")
        page.close()
    finally:
        s.__exit__(None, None, None)


def test_undo_after_add_amp_and_after_remove_amp_puts_the_file_back(browser):
    """#473's review, L2: each is one rig file write, which Undo takes back;
    the panel follows the file as Undo leaves it."""
    rig = RIG_FILE.replace("  width: mono\n  chain:\n  - name: overdrive", "  width: mono\n" + OWN_AMP
                           + "  chain:\n  - name: overdrive", 1)
    s = file_served(rig)
    try:
        path = s.save.root / "config" / "rigs" / "electric_board.yaml"
        before = yaml.safe_load(path.read_text())
        page = amp_desk(browser, s)
        p = page.page
        undo = p.locator(".desk-undo")
        # Add amp on vocal, then Undo.
        section = amp_section(p, "vocal")
        key = section.locator(".desk-amp-offer")
        section.get_by_role("combobox", name="vocal's amp to add").select_option(label="Edge")
        key.click()
        expect(line(p)).to_have_text("Changed vocal's amp")
        assert saved(s)["vocal"]["amp"] == {"model": "amp/models/Edge.nam"}
        expect(undo).to_have_attribute("title", re.compile("Undo"))
        settled(p)
        undo.click()
        until(lambda: yaml.safe_load(path.read_text()) == before)
        expect(key).to_have_text("Add amp")
        expect(section.locator(".desk-amp-offer-says")).to_have_text("No amp")
        # Remove amp on board, then Undo.
        p.locator(".desk-panel-close").click()
        section = amp_section(p, "board")
        key = section.locator(".desk-amp-offer")
        expect(key).to_have_text("Remove amp")
        key.click()
        expect(line(p)).to_have_text("Changed board's amp")
        assert "amp" not in saved(s)["board"]
        settled(p)
        undo.click()
        until(lambda: yaml.safe_load(path.read_text()) == before)
        assert saved(s)["board"]["amp"] == {"model": "amp/models/Clean Room.nam"}
        expect(key).to_have_text("Remove amp")
        expect(section.locator(".desk-amp-offer-says")).to_have_text(re.compile(r"^Own amp · Clean Room"))
        page.close()
    finally:
        s.__exit__(None, None, None)


ANOTHER_WRITERS = {
    "a-channel-added": lambda raw: raw["channels"].append({"name": "keys", "input": "vocal-in", "width": "mono",
                                                           "chain": []}),
    "an-input-changed": lambda raw: raw["channels"][1].update(input="guitar-in"),
}


@pytest.mark.parametrize("change", list(ANOTHER_WRITERS))
def test_another_writers_layout_change_landing_mid_save_is_refused_and_their_file_kept(browser, change):
    """#473's review, L3: the press reads the file again and checks the
    channel's amp, but another writer can still land between that read and
    the save. The save sends the layout hash of the file as just read; the
    agent refuses (409 `stale`) where what the save overwrites has changed
    (a channel added, which the save would take away; an input changed,
    which it would put back), nothing is written, and the line says so.
    The other writer's change is made as the save leaves the page, before
    it reaches the agent."""
    from sushi_rig.rigfile import write_rig

    rig = RIG_FILE.replace("  width: mono\n  chain:\n  - name: overdrive", "  width: mono\n" + OWN_AMP
                           + "  chain:\n  - name: overdrive", 1)
    s = file_served(rig)
    try:
        page = amp_desk(browser, s)
        p = page.page
        path = s.save.root / "config" / "rigs" / "electric_board.yaml"
        sent, theirs = [], []

        def meanwhile(route):
            sent.append(route.request.post_data_json)
            raw = yaml.safe_load(path.read_text())
            ANOTHER_WRITERS[change](raw)
            write_rig(path, raw)
            theirs.append(path.read_bytes())
            route.continue_()

        p.route("**/rigs/electric_board/layout", lambda route: meanwhile(route) if route.request.method == "POST"
                else route.continue_())
        section = amp_section(p, "board")
        key = section.locator(".desk-amp-offer")
        expect(key).to_have_text("Remove amp")
        key.click()
        # The route's handler runs while Playwright is waited on: on the line first.
        expect(line(p)).to_have_text("Not changed: board's amp")
        assert len(sent) == 1 and isinstance(sent[0]["hash"], str) and sent[0]["hash"]
        expect(p.locator(".desk-msg")).to_have_attribute("title", re.compile(re.escape(
            "electric_board.yaml's channels, inputs, amps or groups changed since it was read: nothing was written")))
        assert path.read_bytes() == theirs[0], "the other writer's file is not written over"
        p.unroute_all(behavior="wait")
        page.close()
    finally:
        s.__exit__(None, None, None)


@pytest.mark.parametrize("empty", ["amp: {}\n", "amp:\n"], ids=["empty", "blank"])
def test_add_amp_on_an_empty_or_blank_shared_amp_is_offered_and_replaces_it(browser, empty):
    """#478: the agent's Add amp (`rigedit.has_amp`) takes an empty or blank
    `amp:` for no amp, and writes a real shared amp in its place. The
    channel's panel offers it, as for a rig of no amp, and its second press
    replaces the empty one."""
    with Served(save=True) as s:
        models = s.save.root / "amp" / "models"
        models.mkdir(parents=True)
        nam(models / "Room.nam", "Invented Room")
        s.lifecycle.how["electric_board"] = ("restart", [{"code": "amp", "detail": "the next rig has an amp"}])
        path = s.save.root / "config" / "rigs" / "electric_board.yaml"
        text = path.read_text()
        assert text.count("\nchannels:\n") == 1 and "\namp:" not in text
        path.write_text(text.replace("\nchannels:\n", "\n" + empty + "channels:\n"))  # after the rig is up
        page = amp_desk(browser, s)
        p = page.page
        p.locator('.desk-strip[data-channel="board"] .desk-strip-more').click()
        offer = p.locator(".desk-amp-offer-section")
        expect(offer).to_be_visible()
        key = offer.locator(".desk-amp-offer")
        expect(key).to_have_text("Add amp")  # the old card's: the channel's own key would say Remove amp
        expect(offer.locator(".desk-amp-offer-says")).to_have_text(re.compile(r"^No amp"))
        offer.get_by_role("combobox", name="Amp to add").select_option(label="Room")
        expect(key).not_to_have_attribute("aria-disabled", "true")
        key.click()
        expect(key).to_have_text("Restart?")
        key.click()
        expect(line(p)).to_have_text("Amp: Room")
        assert yaml.safe_load(path.read_text())["amp"] == {
            "plugin": "nam", "model": "amp/models/Room.nam", "parameters": DEFAULTS}
        page.close()


@pytest.mark.parametrize("form", ["shared", "own"])
def test_a_synth_channels_panel_offers_no_amp_in_either_form(browser, form):
    """#473's review, L1, in Chromium: vocal made a synth channel in the
    rig's file (`input: midi`), its panel's Amp section says it has no audio
    input and Add amp is off, "Not offered", with the compiler's reason, and
    no model picker; a press writes nothing. Only the file's channel is a
    synth's: the stand-in rig plays vocal as before."""
    rig = RIG_FILE
    if form == "shared":
        rig = rig.replace("channels:\n", SHARED_AMP + "channels:\n", 1)
    else:
        rig = rig.replace("  width: mono\n  chain:\n  - name: overdrive", "  width: mono\n" + OWN_AMP
                          + "  chain:\n  - name: overdrive", 1)
    vocal = rig[rig.index("- name: vocal\n"):rig.index("master:\n")]
    synth = rig.replace(vocal, "- name: vocal\n  input: midi\n  device: pickup\n  level: -6.0\n  chain:\n"
                               "  - name: vocal_synth\n    uri: http://drobilla.net/plugins/mda/JX10\n", 1)
    s = file_served(rig, FROZEN_SYNTH_MACHINE)  # its pickup, an instrument
    try:
        # The file made so after the rig came up: it plays vocal as before
        # until a reload, and the panel reads the file.
        path = s.save.root / "config" / "rigs" / "electric_board.yaml"
        path.write_text(synth)
        before = path.read_bytes()
        page = amp_desk(browser, s)
        p = page.page
        section = amp_section(p, "vocal")
        expect(section.locator(".desk-amp-offer-says")).to_have_text("No amp")
        expect(section.locator(".desk-amp-offer-says")).to_have_attribute(
            "title", "vocal is a synth channel in electric_board's file: it has no audio input for an amp.")
        key = section.locator(".desk-amp-offer")
        expect(key).to_have_text("Add amp")
        expect(key).to_have_attribute("aria-disabled", "true")
        expect(key).to_have_attribute("title", re.compile(re.escape(
            "vocal is a synth channel (input: midi), with no audio input for an amp: an amp goes only on an audio "
            "channel.")))
        expect(section.get_by_role("combobox")).to_have_count(0)
        key.click(force=True)  # aria-disabled: Playwright's click would wait for it
        settled(p)
        assert path.read_bytes() == before
        page.close()
    finally:
        s.__exit__(None, None, None)
