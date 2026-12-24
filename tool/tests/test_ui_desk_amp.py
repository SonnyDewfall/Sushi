"""The desk's amp and the master's limiter (`#desk`, the UI plan of 2 Dec
2026, its pull request 12, the first of its three parts: the rack side; the
review's observation 29).

Three parts, as test_ui_desk_rack.py is laid out. First rig.js's decisions,
imported into a bare page and called: what a tab pins and how many places
the chain keeps beside it (`R.deskRackPins`), the amp's unit, its More and
its panel (`R.deskAmpUnit`, `R.deskAmpMore`, `R.deskAmpPanel`), what a rig
with no amp is offered and in which channel's panel (`R.deskAmpOffer`,
`R.deskAmpChannel`), the limiter's unit (`R.deskLimiter`), the panel kept on
the amp (`R.deskPanelKept`), and Play's rule for each, which is the old
lock's (`PLAY_RULE`, `LOCK_OPS`). Then the desk in Chromium at 1280x800
against a real agent over the stand-ins (`ui_fake`: `Served(amp=True)`, its
amp a FakeCarla and invented models; the plain one, whose master ends with
the compiler's limiter; a checkout with a rig file for Add amp): the amp
pinned at the head of the guitar's chain as a unit like the others, its
levels turned on its dials in Edit and in Play, its panel with the model
and levels, a model loaded after "Restart?", Play holding More and the
model, Amp on and Add amp in the guitar channel's panel, the Master tab with
the limiter's line at its foot, and every value or name cut with all of it
in its title. Last, `assert_holds` with its strict defaults walks the amp's
unit and the Master tab through Play and Edit, the panel, a model loaded, a
level turned, the amp down, a bypassed limiter, the engine down and the
agent not answering, and finds nothing moved.

Not here: the real rig, Carla, what a model change sounds like (the amp's
restart cuts its sound; nothing here hears it), and a touch screen.
"""

from __future__ import annotations

import re

import pytest

pytest.importorskip("aiohttp")

from layout_hold import assert_holds  # noqa: E402
from test_ui import MODELS, Page, amp_answer, blank, browser, expect, rig_file, rigjs, served  # noqa: E402,F401
from test_ui_desk import LONG_ARM_MS, agent_silent, engine_down, modes, until  # noqa: E402
from test_ui_desk_left import press_held, settled  # noqa: E402
from ui_fake import Served, UiLifecycle, fixture_library, harder_rig, nam, rig_of  # noqa: E402

# --------------------------------------------------------------------------- #
# rig.js: the decisions
# --------------------------------------------------------------------------- #

TABS = [{"id": "board", "label": "board"}, {"id": "vocal", "label": "vocal"},
        {"id": "master", "label": "Master", "master": True}]


def test_the_amp_and_the_limiter_each_take_one_of_the_eight_places(blank):
    out = rigjs(blank, """const [b, v, m] = arg;
      return [R.deskRackPins(b, {ampOn: 'board', amp: true}), R.deskRackPins(v, {ampOn: 'board', amp: true}),
              R.deskRackPins(m, {ampOn: 'board', amp: true}), R.deskRackPins(b, {ampOn: 'board', amp: false}),
              R.deskRackPins(b, {ampOn: null, amp: true}), R.deskRackPins(m, {ampOn: 'master', amp: true}),
              R.deskRackPins(null), R.DESK_UNITS,
              R.deskRackSlots(['a', 'b', 'c'], 7).length, R.deskRackCount([1, 2, 3, 4, 5, 6, 7, 8], 7),
              R.deskRackCount([1, 2, 3, 4, 5, 6, 7], 7)];""", TABS)
    assert out[0] == {"amp": True, "limiter": False, "places": 7}, "the amp's tab: the amp and seven"
    assert out[1] == {"amp": False, "limiter": False, "places": 8}
    assert out[2] == {"amp": False, "limiter": True, "places": 7}, "Master: seven and the limiter"
    assert out[3] == out[1], "a rig with no amp pins none"
    assert out[4] == out[1], "while the amp's tab is not decided, nothing is pinned"
    assert out[5] == out[2], "the amp is never pinned on Master"
    assert out[6]["places"] == out[7] == 8
    # Beside a pinned unit, seven places, and what is past them counted.
    assert out[8] == 7
    assert out[9] == {"label": "+1 more", "title": "8 plugins on this chain, 7 in sight: the rack scrolls to show the rest."}
    assert out[10]["label"] == ""


def test_the_amps_unit_is_its_model_its_levels_and_a_light_that_only_shows(blank):
    out = rigjs(blank, """const up = R.ampCard(arg.amp, arg.models);
      const down = R.ampCard({...arg.amp, body: {...arg.amp.body, carla: {pid: 4244, alive: false}}}, arg.models);
      const none = R.ampCard({ok: false, code: 'no_amp', reason: 'it was started with --no-amp', body: {amp_on: true, rig: 'board'}}, null);
      return [R.deskAmpUnit(up), R.deskAmpUnit(down), R.deskAmpUnit(none),
              R.deskAmpUnit({state: 'failed', why: 'Carla did not answer'}), R.deskAmpUnit({state: 'hidden'}), R.deskAmpUnit(null)];""",
                {"amp": amp_answer(), "models": MODELS})
    up, down, none, failed, hidden, nothing = out
    assert up["state"] == "up" and up["kind"] == "Amp" and up["name"] == "Clean Room"
    assert up["title"].startswith("Amp: Clean Room\namp/models/Clean Room.nam")
    assert [d["name"] for d in up["dials"]] == ["Input Lvl", "Output Lvl"], "the old card's faders, Quality not one"
    assert [d["short"] for d in up["dials"]] == ["Input", "Output"], "on the unit, the word before Lvl"
    assert up["light"] == {"on": True, "label": "Amp: playing",
                           "title": "Amp: playing Clean Room.\nIts light only shows: the amp is not switched off from here."}
    assert down["light"]["on"] is False and "Carla is not running" in down["light"]["title"]
    assert [d["name"] for d in down["dials"]] == ["Input Lvl", "Output Lvl"], "the levels stay where they are"
    assert all(d["disabled"] for d in down["dials"]), "and cannot be turned while Carla is down, as the old faders"
    assert none["name"] == "No amp" and none["dials"] == [] and none["light"]["on"] is False
    assert failed["name"] == "Not read" and "Carla did not answer" in failed["title"]
    assert hidden is None and nothing is None, "the unit keeps what it last showed"


def test_a_desk_dial_shows_its_number_alone_and_all_of_it_in_its_title(blank):
    out = rigjs(blank, """return [arg.map((t) => R.deskDialText(t)), R.deskDialText(null),
      ['Input Lvl', 'Output Level', 'Quality', ''].map((l) => R.deskAmpLevelName(l))];""",
                ["−3.0 dB", "480 Hz", "23 %", "−∞ dB", "0.62", "−3.0", "on", "not sent",
                 "Analog bucket-brigade delay", "12 ms"])
    texts, empty, names = out
    assert [t["short"] for t in texts] == ["−3.0", "480", "23", "−∞", "0.62", "−3.0", "on", "not sent",
                                          "Analog bucket-brigade delay", "12"]
    assert [t["full"] for t in texts][:4] == ["−3.0 dB", "480 Hz", "23 %", "−∞ dB"]
    assert empty == {"short": "", "full": ""}
    assert names == ["Input", "Output", "Quality", ""]


def test_play_follows_the_old_lock_dials_live_the_model_and_restarts_held(blank):
    out = rigjs(blank, """return {
        rows: ['dial', 'panel', 'amp_model', 'amp_on', 'add_amp'].map((a) => [a, R.playHeld(true, a), R.playHeld(false, a)]),
        ops: ['amp_model', 'amp_on', 'add_amp'].map((a) => [a, R.LOCK_OPS.includes(a), R.PLAY_RULE[a]]),
        more: [R.deskAmpMore({locked: true}), R.deskAmpMore({locked: false}), R.deskAmpMore({locked: false, open: true}),
               R.deskAmpMore({locked: true, open: true})]};""")
    rows = {a: (play, edit) for a, play, edit in out["rows"]}
    assert rows["dial"] == (None, None), "a level is live in Play, as the old fader was under the lock"
    for action in ("panel", "amp_model", "amp_on", "add_amp"):
        assert rows[action][0]["text"] == "Edit first" and rows[action][1] is None, action
    assert all(in_lock and rule["play"] == "held" for _, in_lock, rule in out["ops"]), out["ops"]
    held, edit, opened, held_open = out["more"]
    assert held["held"]["text"] == "Edit first" and held["title"].startswith("The amp's model and levels.\nHeld in Play")
    assert edit["held"] is None and edit["open"] is False and edit["label"] == "More"
    assert opened["open"] is True and "Press to close" in opened["title"]
    assert held_open["open"] is False, "held, it is never shown open"


def test_the_amps_panel_loads_a_model_on_its_second_press_and_holds_it_in_play(blank):
    out = rigjs(blank, """const card = R.ampCard(arg.amp, arg.models);
      const arm = {key: R.deskArmKey('model', R.DESK_AMP), what: 'restart'};
      const p = (o) => R.deskAmpPanel(card, o);
      return [p({}), p({choice: 'Edge.nam'}), p({choice: 'Edge.nam', arm}), p({choice: 'Edge.nam', locked: true, arm}),
              p({choice: 'Edge.nam', pending: 'Edge.nam', arm}), p({choice: 'Slow Tape.nam'}),
              R.deskAmpPanel(R.ampCard({...arg.amp, body: {...arg.amp.body, held: false}}, arg.models), {choice: 'Edge.nam'}),
              R.deskAmpPanel({state: 'none'}), arm.key,
              p({choice: 'Edge.nam', arm: {...arm, over: card.model.stored}}),
              p({choice: 'Edge.nam', arm: {...arm, over: 'amp/models/Edge.nam'}})];""", {"amp": amp_answer(), "models": MODELS})
    none_chosen, chosen, armed, held, busy, unusable, not_ours, no_amp, key, over_it, under_it = out
    assert none_chosen["model"]["text"] == "Clean Room" and none_chosen["model"]["title"].startswith("Amp: Clean Room")
    assert [f["name"] for f in none_chosen["faders"]] == ["Input Lvl", "Output Lvl"]
    assert none_chosen["shown"][0]["name"] == "Quality"
    assert [o["label"] for o in none_chosen["picker"]["options"]] == [
        "Clean Room (playing)", "Edge", "Slow Tape (cannot be played here)"]
    assert none_chosen["load"]["off"] == {"text": "Choose first", "title": "Choose a model to load first."}
    assert chosen["load"]["off"] is None and chosen["load"]["label"] == "Load" and chosen["picker"]["value"] == "Edge.nam"
    assert "Press twice: a first press asks" in chosen["load"]["title"]
    assert armed["load"]["armed"] is True and armed["load"]["label"] == "Restart?" and key == "model\u0000amp"
    assert armed["load"]["tell"] == "Press Load again to load Edge: the amp restarts"
    assert held["load"]["held"]["text"] == "Edit first" and held["load"]["armed"] is False
    assert held["picker"]["disabled"] is True
    assert busy["load"]["busy"] is True and busy["load"]["armed"] is False and busy["load"]["title"] == "Loading Edge…"
    assert unusable["picker"]["value"] == "" and unusable["load"]["off"]["text"] == "Choose first", "never an unusable one"
    assert not_ours["load"]["off"]["text"] == "Can't change" and not_ours["picker"]["disabled"] is True
    assert "did not start the running rig" in not_ours["load"]["off"]["title"]
    assert no_amp is None
    # Armed over the model playing then: a model loaded underneath lets it go.
    assert armed["load"]["playing"] == none_chosen["load"]["playing"] == "amp/models/Clean Room.nam"
    assert over_it["load"]["armed"] is True
    assert under_it["load"]["armed"] is False and under_it["load"]["label"] == "Load"


def test_a_rig_with_no_amp_is_offered_one_in_the_guitar_channels_panel(blank):
    out = rigjs(blank, """const no = (body) => ({ok: false, code: 'no_amp', reason: 'no amp', body});
      const models = {ok: true, body: {models: [{model: 'Room.nam', usable: true}, {model: 'Slow.nam', usable: false, why: 'trained at 44100 Hz'}]}};
      const on = R.ampCard(no({amp_on: true, rig: 'board'}), null);
      const add = R.ampCard(no({add_amp: true, amp_on: false, rig: 'board'}), models);
      const arm = (which, what) => ({key: R.deskArmKey(which, 'board'), what});
      return [R.deskAmpOffer(on, {channel: 'board'}), R.deskAmpOffer(on, {channel: 'board', arm: arm('ampon', 'restart')}),
              R.deskAmpOffer(on, {channel: 'board', arm: arm('ampon', 'discard')}), R.deskAmpOffer(on, {channel: 'board', locked: true}),
              R.deskAmpOffer(add, {channel: 'board'}), R.deskAmpOffer(add, {channel: 'board', choice: 'Room.nam'}),
              R.deskAmpOffer(add, {channel: 'board', choice: 'Room.nam', arm: arm('ampadd', 'restart')}),
              R.deskAmpOffer(add, {channel: 'board', choice: 'Slow.nam'}), R.deskAmpOffer(add, {channel: 'board', choice: 'Room.nam', busy: true}),
              R.deskAmpOffer(R.ampCard(arg.amp, null), {channel: 'board'}),
              R.deskAmpOffer(R.ampCard(no({amp_on: false, add_amp: false}), null), {channel: 'board'}),
              R.deskAmpChannel([{name: 'vocal', input: 'vocal-in'}, {name: 'lead', input: 'guitar-in'}]),
              R.deskAmpChannel([{name: 'vocal', input: 'vocal-in'}]), R.deskAmpChannel(null)];""", amp_answer())
    on, on_armed, on_discard, on_held, add, add_chosen, add_armed, add_unusable, add_busy, up, nothing = out[:11]
    assert on["which"] == "ampon" and on["rig"] == "board" and on["key"]["label"] == "Amp on" and on["options"] == []
    assert on["words"]["text"] == "No amp" and on["key"]["armKey"] == "ampon\u0000board"
    assert on_armed["key"]["label"] == "Restart?" and on_armed["key"]["tell"] == "board restarts with its amp: press Amp on again"
    assert on_discard["key"]["label"] == "Drop?" and "drop them and restart board" in on_discard["key"]["tell"]
    assert on_held["key"]["held"]["text"] == "Edit first" and on_held["key"]["armed"] is False
    assert add["which"] == "ampadd" and add["key"]["label"] == "Add amp" and add["key"]["off"]["text"] == "Choose first"
    assert [o["label"] for o in add["options"]] == ["Room", "Slow (cannot be played here)"]
    assert add_chosen["key"]["off"] is None and add_chosen["value"] == "Room.nam"
    assert add_armed["key"]["label"] == "Restart?" and add_armed["key"]["tell"] == "board gains Room and restarts: press Add amp again"
    assert add_unusable["value"] == "" and add_unusable["key"]["off"]["text"] == "Choose first"
    assert add_busy["key"]["busy"] is True and add_busy["key"]["armed"] is False
    assert up is None and nothing is None, "an amp up, or nothing to offer: no offer"
    assert out[11:] == ["lead", "vocal", None], "the guitar's channel, else the first"


def test_the_limiter_is_the_old_master_tabs_line_short_on_its_unit_and_whole_in_its_title(blank):
    out = rigjs(blank, """
      const live = {tracks: {board: ['comp', 'board_send'], master: ['master_return', 'room', 'master_limiter']},
                    processors: {}, parameter_info: {master_limiter: {Thresh: {automatable: true, value: 0.975,
                      min_domain_value: 0, max_domain_value: 1}}}};
      const plugins = {master_limiter: {role: 'limiter', uri: 'http://drobilla.net/plugins/mda/Limiter'},
                       master_return: {role: 'return'}, room: {role: null}, comp: {role: null}, board_send: {role: 'send'}};
      const model = R.rackModel(live, plugins, {});
      const master = model.tracks.find((t) => t.isMaster);
      const old = R.rackModel({tracks: {master: ['master_return']}, processors: {}, parameter_info: {}}, null, null).tracks[0];
      const by = {...master, limiter: {...master.limiter, bypassed: true}};
      return {units: master.units.map((u) => u.name), in: R.deskLimiter(master, live), line: R.limiterLine(master, live),
              bypassed: R.deskLimiter(by, live), byLine: R.limiterLine(by, live), none: R.deskLimiter(old, null),
              noneLine: R.limiterLine(old, null), board: R.deskLimiter(model.tracks[0], live),
              unread: R.deskLimiter(master, {...live, parameter_info: {}}),
              unreadLine: R.limiterLine(master, {...live, parameter_info: {}})};""")
    assert out["units"] == ["room"], "the master's own plugins are its units; the limiter is not one of them"
    assert out["in"] == {"name": "Limiter", "line": "−1.0 dBFS ceiling · not set from here", "title": out["line"]["text"],
                         "on": True, "warn": False, "label": "Limiter: in"}
    assert out["line"]["ceiling"] == "−1.0 dBFS"
    assert out["bypassed"]["line"] == "Bypassed · restart the rig" and out["bypassed"]["title"] == out["byLine"]["text"]
    assert out["bypassed"]["on"] is False and out["bypassed"]["warn"] is True
    assert out["none"]["line"] == "None · restart to put it in" and out["none"]["title"] == out["noneLine"]["text"]
    assert out["board"] is None
    # Its threshold not read: the ceiling is not stated as fact, and the
    # minus is the real one. The old line's words are the old page's, kept.
    assert out["unread"]["line"] == "Ceiling not read · not set from here"
    assert out["unread"]["on"] is True and out["unread"]["warn"] is False
    assert "not read from Sushi" in out["unread"]["title"] and "−1.0 dBFS" in out["unread"]["title"]
    assert "-" not in out["unread"]["line"] + out["unread"]["title"]
    assert out["unreadLine"]["read"] is False and out["line"]["read"] is True
    assert out["unreadLine"]["ceiling"] == "-1 dBFS", "the old page's line, unchanged"


def test_the_panel_stays_on_the_amp_while_its_tab_shows_it(blank):
    out = rigjs(blank, """const open = {kind: 'amp', name: R.DESK_AMP, tab: 'board', run: 'r'};
      const k = (now) => R.deskPanelKept(open, {run: 'r', tab: 'board', names: [], channels: [], amp: true, ...now});
      return [k({}), k({amp: false}), k({tab: 'vocal'}), k({locked: true}), k({run: 's'}), R.deskPanelKind(open),
              R.deskPanelShows(open, 'amp', R.DESK_AMP), R.deskPanelShows(open, 'plugin', R.DESK_AMP),
              R.deskPanelKept({...open, name: 'delay'}, {run: 'r', tab: 'board', names: ['delay'], amp: true})];""")
    assert out[0]["kind"] == "amp"
    assert out[1:5] == [None] * 4, "the amp gone, another tab, Play, another run: closed"
    assert out[5] == "amp" and out[6] is True and out[7] is False, "not a plugin's panel of the same name"
    assert out[8] is None, "an amp's panel never stands for a plugin's"


# --------------------------------------------------------------------------- #
# The desk in Chromium
# --------------------------------------------------------------------------- #


def amp_desk(browser, s, edit=True, arm_ms=LONG_ARM_MS):
    """`#desk` over `s` at 1280x800, in Edit where asked, Edit's first press
    and an armed key held long (no test races the page's four seconds),
    unless the test is of the arm's own time (`arm_ms` None)."""
    page = Page(browser, s.url + "/#desk", width=1280, height=800)
    p = page.page
    p.add_init_script(f"window.SUSHI_TEST_UNLOCK_MS = {LONG_ARM_MS};")
    if arm_ms is not None:
        p.add_init_script(f"window.SUSHI_TEST_ARM_MS = {int(arm_ms)};")
    p.evaluate("() => localStorage.setItem('sushi-rig.visualiser', JSON.stringify({ on: false }))")
    p.evaluate(f"() => localStorage.setItem('sushi-rig.locked', '{'off' if edit else 'on'}')")
    p.reload()
    expect(p.locator(".desk-rig-word")).to_have_text(re.compile(r"^Up "))
    expect(p.locator(".desk-rack .desk-tab").first).to_have_text("board")
    return page


def unit(p):
    return p.locator(".desk-amp-unit")


def limiter(p):
    return p.locator(".desk-limiter-unit")


def line(p):
    return p.locator(".desk-msg-text")


def amp_panel(p):
    return p.locator(".desk-amp")


def box(locator):
    b = locator.bounding_box()
    return {k: round(v, 1) for k, v in b.items()}


def boxes(p, selector):
    return [box(p.locator(selector).nth(i)) for i in range(p.locator(selector).count())]


def amp_drawn(p, name="Clean Room"):
    expect(unit(p)).to_be_visible()
    expect(unit(p).locator(".desk-pinned-name")).to_have_text(name)
    expect(unit(p).locator(".desk-dial-name")).to_have_text(["Input", "Output"])
    expect(unit(p).locator(".desk-dial-value")).to_have_text(["0.0", "−3.0"])


def opened(p):
    unit(p).locator(".desk-amp-more").click()
    expect(p.locator("#desk-panel")).to_be_visible()
    expect(p.locator(".desk-panel-name")).to_have_text("Amp · Clean Room")
    expect(amp_panel(p)).to_be_visible()
    expect(unit(p).locator(".desk-amp-more")).to_have_attribute("aria-expanded", "true")


def cut(locator):
    """Whether its text runs past its box, and how it is cut."""
    return locator.evaluate("""(e) => ({cut: e.scrollWidth > e.clientWidth, overflow: getComputedStyle(e).textOverflow,
        wrap: getComputedStyle(e).whiteSpace, text: e.textContent})""")


def test_the_amp_is_pinned_at_the_head_of_the_guitars_chain_as_a_unit_like_the_others(browser):
    with Served(amp=True) as s:
        page = amp_desk(browser, s)
        p = page.page
        amp_drawn(p)
        frame = p.locator(".desk-rack-frame > :not([hidden])")
        assert frame.evaluate_all("(es) => es.map((e) => e.dataset.pinned || e.dataset.unit || null)") == [
            "amp", "overdrive", "octave", "delay", None, None, None, None], "the amp first, then seven places"
        expect(unit(p)).to_have_attribute("aria-label", "Amp: Clean Room")
        expect(unit(p).locator(".desk-pinned-kind")).to_have_text("Amp")
        expect(unit(p).locator(".desk-pinned-label")).to_have_attribute(
            "title", "Amp: Clean Room\namp/models/Clean Room.nam\nIt calls itself Invented Twin Clean Room Mic")
        # The same box as every unit's, its light and More where theirs are,
        # its name as wide; and nothing that would move or remove it.
        rows = boxes(p, ".desk-unit:not(.desk-blank)")
        amp = box(unit(p))
        assert (amp["x"], amp["width"], amp["height"]) == (rows[0]["x"], rows[0]["width"], 56)
        light = box(unit(p).locator(".desk-light"))
        lights = boxes(p, ".desk-unit .desk-light")
        assert (light["x"], light["width"], light["height"]) == (lights[0]["x"], 44, 44)
        assert box(unit(p).locator(".desk-amp-more"))["x"] == boxes(p, ".desk-unit .desk-more")[0]["x"]
        assert box(unit(p).locator(".desk-pinned-label"))["width"] == 132
        assert unit(p).locator(".desk-handle, .desk-remove, .desk-pedal, [draggable]").count() == 0
        expect(unit(p).locator(".desk-light")).to_have_attribute("aria-label", "Amp: playing")
        expect(unit(p).locator(".desk-light")).to_have_class(re.compile(r"\bon\b"))
        assert unit(p).locator(".desk-light").evaluate("(e) => e.tagName") == "SPAN", "it only shows: not a key"
        # Each dial's value and name beside it, all of it in the pair's title.
        pairs = unit(p).locator(".desk-dial-pair")
        expect(pairs.nth(1)).to_have_attribute("title", re.compile(r"^Output Lvl: −3\.0 dB"))
        expect(pairs.nth(1).locator(".desk-dial")).to_have_attribute("aria-valuetext", "−3.0 dB")
        # Neither a value nor a name on it runs past its room (1280x800).
        cuts = unit(p).evaluate("""(u) => [...u.querySelectorAll('.desk-dial-value, .desk-dial-name')]
            .filter((e) => e.scrollWidth > e.clientWidth).map((e) => e.textContent)""")
        assert cuts == [], cuts
        # Its tab only: on the vocal's chain and Master, eight and seven places.
        p.locator('.desk-tab[data-tab="vocal"]').click()
        expect(unit(p)).to_be_hidden()
        expect(p.locator(".desk-unit")).to_have_count(8)
        p.locator('.desk-tab[data-tab="master"]').click()
        expect(limiter(p)).to_be_visible()
        expect(unit(p)).to_be_hidden()
        expect(p.locator(".desk-unit")).to_have_count(7)
        p.locator('.desk-tab[data-tab="board"]').click()
        amp_drawn(p)
        expect(p.locator(".desk-unit")).to_have_count(7)
        page.close()


def test_beside_the_amp_the_chain_has_seven_places_and_the_rest_scroll_and_are_counted(browser):
    with Served(harder_rig(), amp=True) as s:
        page = amp_desk(browser, s)
        p = page.page
        expect(p.locator(".desk-unit .desk-light")).to_have_count(9)
        expect(unit(p)).to_be_visible()
        expect(p.locator(".desk-rack-count")).to_have_text("+2 more")
        expect(p.locator(".desk-rack-count")).to_have_attribute(
            "title", "9 plugins on this chain, 7 in sight: the rack scrolls to show the rest.")
        frame = p.locator(".desk-rack-frame")
        # The frame does not grow: eight rows of 56 and their gaps, the amp first.
        assert frame.evaluate("(f) => f.clientHeight") == 8 * 56 + 7 * 8 + 2
        assert frame.evaluate("(f) => f.scrollHeight > f.clientHeight")
        assert box(unit(p))["y"] == box(frame)["y"]
        page.close()


def test_no_dials_value_or_name_on_a_unit_runs_past_its_room(browser):
    """A value with its unit ("23 %", a reverb's Mix; "−3.0 dB", the amp's
    levels) is shown as its number on the unit,
    all of it in the pair's title and the dial's `aria-valuetext`; the
    panel's typed field keeps the unit. On the harder stand-in (nine
    plugins) and the amp's."""
    with Served(harder_rig()) as s:
        page = amp_desk(browser, s)
        p = page.page
        expect(p.locator(".desk-unit .desk-light")).to_have_count(9)
        mix = p.locator('.desk-unit[data-unit="hall"] .desk-dial-pair').filter(has_text="Mix")
        expect(mix.locator(".desk-dial-value")).to_have_text("23")
        expect(mix).to_have_attribute("title", re.compile(r"^Mix: 23 %"))
        expect(mix.locator(".desk-dial")).to_have_attribute("aria-valuetext", "23 %")
        values = p.evaluate("""() => [...document.querySelectorAll('.desk-unit .desk-dial-value')]
            .filter((e) => e.scrollWidth > e.clientWidth).map((e) => e.textContent)""")
        assert values == [], values
        p.locator('.desk-unit[data-unit="hall"] .desk-more').click()
        field = p.get_by_role("textbox", name="hall Mix value")
        expect(field).to_have_value("23 %")
        page.close()


def test_the_amps_levels_turn_on_its_dials_with_the_old_faders_call_in_edit_and_in_play(browser):
    with Served(amp=True) as s:
        page = amp_desk(browser, s)
        p = page.page
        amp_drawn(p)
        dial = unit(p).get_by_role("slider", name="amp Output Lvl")
        sent = []
        p.on("request", lambda r: sent.append((r.url.split("/", 3)[3], r.post_data_json)) if r.method == "POST" else None)
        dial.focus()
        dial.evaluate("(e) => { e.dataset.marked = 'yes'; }")
        p.keyboard.press("ArrowUp")
        until(lambda: abs(s.amp.carla.values().get("Output Lvl", 0) - -2.8) < 1e-6)
        expect(unit(p).locator(".desk-dial-value").nth(1)).to_have_text("−2.8")
        # Drawn in place, never rebuilt while its levels are the same: the
        # same dial after the rack is drawn again (another tab and back).
        p.locator('.desk-tab[data-tab="vocal"]').click()
        expect(unit(p)).to_be_hidden()
        p.locator('.desk-tab[data-tab="board"]').click()
        expect(unit(p)).to_be_visible()
        expect(unit(p).locator('.desk-dial[data-marked="yes"]')).to_have_count(1)
        assert ("amp/parameter", {"name": "Output Lvl", "value": -2.8}) in sent
        # Play: the dial is live, as the old fader was under the lock.
        p.locator(".desk-play").click()
        expect(p.locator(".desk-play")).to_have_class(re.compile(r"\blit\b"))
        dial.focus()
        p.keyboard.press("ArrowDown")
        until(lambda: abs(s.amp.carla.values()["Output Lvl"] - -3.0) < 1e-6)
        expect(unit(p).locator(".desk-dial-value").nth(1)).to_have_text("−3.0")
        settled(p)
        assert [x for x in sent if x[0] != "amp/parameter"] == [], "nothing else is sent for a level"
        page.close()


def test_more_opens_the_amps_panel_its_model_notes_levels_and_quality(browser):
    with Served(amp=True) as s:
        page = amp_desk(browser, s)
        p = page.page
        amp_drawn(p)
        opened(p)
        a = amp_panel(p)
        # The model's name bar is the picker (the owner's, 3 Dec 2026): it
        # shows the model playing, titled as the name was, until another is
        # chosen; the playing one is named plainly and is choosable (choosing
        # it is choosing none); Load sits at the bar's end, in its row.
        picker = a.get_by_role("combobox", name="Amp model")
        expect(picker).to_have_class(re.compile(r"\bdesk-amp-bar\b"))
        expect(picker.locator("option:checked")).to_have_text("Clean Room")
        expect(picker).to_have_attribute("title", re.compile(r"^Amp: Clean Room\n"))
        expect(picker.locator("option")).to_have_text(["Clean Room", "Edge", "Slow Tape (cannot be played here)"])
        assert [o.is_disabled() for o in picker.locator("option").all()] == [False, False, True]
        expect(a.locator(".desk-amp-model")).to_have_count(0)
        expect(a.locator(".desk-amp-levels .desk-dial-name")).to_have_text(["Input Lvl", "Output Lvl"])
        expect(a.locator(".desk-amp-fixed")).to_have_text("1.00Quality")
        expect(a.locator(".desk-amp-fixed")).to_have_attribute("title", re.compile(r"^Quality: not on a fader"))
        load = a.locator(".desk-amp-load")
        row = a.locator(".desk-amp-bar-row")
        expect(row.locator(".desk-amp-bar")).to_have_count(1)
        expect(row.locator(".desk-amp-load")).to_have_count(1)
        bar_box, load_box = picker.bounding_box(), load.bounding_box()
        assert abs((bar_box["y"] + bar_box["height"] / 2) - (load_box["y"] + load_box["height"] / 2)) <= 0.5, "one row"
        assert load_box["x"] >= bar_box["x"] + bar_box["width"], "Load at the bar's end"
        # The levels under the bar's row, and no "Model" line of its own.
        assert a.locator(".desk-amp-levels").bounding_box()["y"] > bar_box["y"] + bar_box["height"]
        expect(a.locator(".desk-amp-row")).to_have_count(1)
        expect(load).to_have_text("Load")
        expect(load).to_have_attribute("aria-disabled", "true")
        expect(load).to_have_attribute("title", "Load a model.\nChoose a model to load first.")
        # A level typed in the panel: the old fader's call.
        field = a.get_by_role("textbox", name="amp Output Lvl value")
        field.fill("-6")
        field.press("Enter")
        until(lambda: abs(s.amp.carla.values().get("Output Lvl", 0) - -6.0) < 1e-6)
        expect(unit(p).locator(".desk-dial-value").nth(1)).to_have_text("−6.0")
        # Every key in the panel a thumb high.
        for k in [load, picker, p.locator(".desk-panel-close")]:
            assert k.bounding_box()["height"] >= 44
        # Close: back to the amp's More.
        p.locator(".desk-panel-close").click()
        expect(p.locator("#desk-panel")).to_be_hidden()
        expect(unit(p).locator(".desk-amp-more")).to_be_focused()
        page.close()


def test_a_model_loads_on_loads_second_press_with_the_old_pickers_call(browser):
    with Served(amp=True) as s:
        page = amp_desk(browser, s)
        p = page.page
        amp_drawn(p)
        opened(p)
        a = amp_panel(p)
        a.get_by_role("combobox", name="Amp model").select_option(label="Edge")
        load = a.locator(".desk-amp-load")
        expect(load).to_have_attribute("aria-label", "Load Edge")
        load.click()
        expect(load).to_have_text("Restart?")
        expect(load).to_have_class(re.compile(r"\barmed\b"))
        expect(line(p)).to_have_text("Press Load again to load Edge: the amp restarts")
        settled(p)
        assert s.amp.restarts == [], "nothing until the second press"
        load.click()
        until(lambda: s.amp.restarts)
        (restart,) = s.amp.restarts
        assert restart["model"] == "amp/models/Edge.nam"
        expect(line(p)).to_have_text("Amp: Edge")
        expect(unit(p).locator(".desk-pinned-name")).to_have_text("Edge")
        expect(p.locator(".desk-panel-name")).to_have_text("Amp · Edge")
        expect(load).to_have_text("Load")
        # Armed, and let go by Escape: nothing sent, the panel still open.
        a.get_by_role("combobox", name="Amp model").select_option(label="Clean Room")
        load.click()
        expect(load).to_have_text("Restart?")
        load.press("Escape")
        expect(load).to_have_text("Load")
        expect(p.locator("#desk-panel")).to_be_visible()
        settled(p)
        assert len(s.amp.restarts) == 1
        page.close()


def test_an_armed_load_is_let_go_by_the_focus_leaving_and_by_time(browser):
    with Served(amp=True) as s:
        page = amp_desk(browser, s, arm_ms=None)
        p = page.page
        amp_drawn(p)
        opened(p)
        a = amp_panel(p)
        a.get_by_role("combobox", name="Amp model").select_option(label="Edge")
        load = a.locator(".desk-amp-load")
        # The focus leaving it.
        load.click()
        expect(load).to_have_text("Restart?")
        p.keyboard.press("Shift+Tab")
        expect(load).to_have_text("Load")
        expect(load).not_to_have_class(re.compile(r"\barmed\b"))
        expect(line(p)).not_to_have_text(re.compile("Press Load again"))
        # Left alone: let go after CONFIRM_MS (8 s), as every desk key is.
        load.click()
        expect(load).to_have_text("Restart?")
        expect(load).to_have_text("Load", timeout=12000)
        expect(line(p)).not_to_have_text(re.compile("Press Load again"))
        # A press after it was let go asks again: it does not load.
        load.click()
        expect(load).to_have_text("Restart?")
        settled(p)
        assert s.amp.restarts == []
        page.close()


def test_a_model_loaded_underneath_an_armed_load_lets_it_go(browser):
    """Load armed for Edge, and Edge loaded from elsewhere (the old page's
    picker in another tab, say): the question was asked of another amp, so
    the key lets go, and a press asks again rather than restarting the amp
    a second time."""
    with Served(amp=True) as s:
        page = amp_desk(browser, s)
        p = page.page
        amp_drawn(p)
        opened(p)
        a = amp_panel(p)
        picker = a.get_by_role("combobox", name="Amp model")
        picker.select_option(label="Edge")
        edge = picker.input_value()
        load = a.locator(".desk-amp-load")
        load.click()
        expect(load).to_have_text("Restart?")
        expect(line(p)).to_have_text("Press Load again to load Edge: the amp restarts")
        answer = p.request.post(s.url + "/amp/model", data={"model": edge})
        assert answer.ok, answer.text()
        expect(unit(p).locator(".desk-pinned-name")).to_have_text("Edge")
        expect(load).to_have_text("Load")
        expect(load).not_to_have_class(re.compile(r"\barmed\b"))
        expect(line(p)).not_to_have_text(re.compile("Press Load again"))
        load.click()
        expect(load).to_have_text("Restart?")
        settled(p)
        assert len(s.amp.restarts) == 1, "only the one made elsewhere"
        page.close()


def test_play_holds_the_amps_more_and_closes_its_panel(browser):
    with Served(amp=True) as s:
        page = amp_desk(browser, s)
        p = page.page
        amp_drawn(p)
        opened(p)
        p.locator(".desk-play").click()
        expect(p.locator("#desk-panel")).to_be_hidden()
        more = unit(p).locator(".desk-amp-more")
        expect(more).to_have_attribute("aria-disabled", "true")
        expect(more).to_have_attribute("title", re.compile(r"Held in Play"))
        press_held(p, more)
        expect(line(p)).to_have_text("Edit first")
        expect(p.locator("#desk-panel")).to_be_hidden()
        settled(p)
        assert s.amp.restarts == []
        page.close()


SHADOWS = """(e) => getComputedStyle(e).boxShadow.split(/,(?![^(]*\\))/).map((s) => s.trim())"""


def test_a_light_that_only_shows_is_flat_and_set_in_not_a_raised_key(browser):
    """The amp's light and the limiter's take no press, so neither has a
    key's raised edge: every shadow on them is inset, and none is the
    plugin's light's."""
    with Served(amp=True) as s:
        page = amp_desk(browser, s)
        p = page.page
        amp_drawn(p)
        key = p.locator('.desk-unit[data-unit="overdrive"] .desk-light').evaluate(SHADOWS)
        assert any("inset" not in part for part in key), f"a plugin's light is a raised key: {key}"
        shown = unit(p).locator(".desk-light").evaluate(SHADOWS)
        assert shown and all(part.endswith("inset") for part in shown), shown
        p.locator('.desk-tab[data-tab="master"]').click()
        expect(limiter(p)).to_be_visible()
        held = limiter(p).locator(".desk-light").evaluate(SHADOWS)
        assert held and all(part.endswith("inset") for part in held), held
        page.close()


def test_the_master_tab_is_its_plugins_then_the_limiters_line_at_its_foot(browser):
    with Served(library=fixture_library) as s:
        page = amp_desk(browser, s)
        p = page.page
        p.locator('.desk-tab[data-tab="master"]').click()
        expect(limiter(p)).to_be_visible()
        frame = p.locator(".desk-rack-frame > :not([hidden])")
        assert frame.evaluate_all("(es) => es.map((e) => e.dataset.pinned || e.dataset.unit || null)") == [None] * 7 + [
            "limiter"], "seven places, then the limiter"
        expect(limiter(p).locator(".desk-pinned-line")).to_have_text("−1.0 dBFS ceiling · not set from here")
        # Its title the old Master tab's line, whole.
        expect(limiter(p).locator(".desk-pinned-line")).to_have_attribute(
            "title", re.compile(r"^Limiter: mda Limiter at −1\.0 dBFS.*not set from here"))
        expect(limiter(p)).to_have_attribute("aria-label", "Limiter: in")
        expect(limiter(p).locator(".desk-light")).to_have_class(re.compile(r"\bon\b"))
        expect(p.locator('.desk-unit[data-unit="master_limiter"]')).to_have_count(0)
        assert limiter(p).locator("button, [tabindex]").count() == 0, "nothing to set from here"
        rows = boxes(p, ".desk-unit")
        lim = box(limiter(p))
        assert (lim["x"], lim["width"], lim["height"]) == (rows[0]["x"], rows[0]["width"], 56)
        assert box(limiter(p).locator(".desk-light"))["x"] == box(p.locator(".desk-unit").first)["x"] + rows[0]["width"] - 1 - 20 - 8 - 44
        # A plugin added to the master: a unit in the first place, the
        # limiter still last, after it.
        from sushi_rig import agent_client
        from ui_fake import MDA_DELAY

        status, answer = agent_client.ask(s.url, "POST", "/live/add", {"track": "master", "uri": MDA_DELAY, "name": "room"})
        assert status == 200 and answer["ok"], answer
        expect(p.locator('.desk-unit[data-unit="room"]')).to_be_visible()
        assert frame.evaluate_all("(es) => es.map((e) => e.dataset.pinned || e.dataset.unit || null)") == [
            "room"] + [None] * 6 + ["limiter"]
        assert s.rig.chains["master"][-1] == "master_limiter", "added in front of the limiter, as the old tab adds"
        # Bypassed: said, and its light dark.
        s.rig.bypassed["master_limiter"] = True
        s.push()  # as a pedal's bypass is pushed (A3)
        expect(limiter(p).locator(".desk-pinned-line")).to_have_text("Bypassed · restart the rig")
        expect(limiter(p).locator(".desk-pinned-line")).to_have_class(re.compile(r"\bwarn\b"))
        expect(limiter(p).locator(".desk-light")).not_to_have_class(re.compile(r"\bon\b"))
        page.close()


def test_a_long_model_name_is_cut_with_all_of_it_in_its_title(browser):
    """The review's observation 29, on the amp: the name on the unit, the
    well in its panel and a value cut where they do not fit, never without
    all of it in a title."""
    long = "Invented Studio Twin Bright Channel Captured Loud"
    with Served(amp=True) as s:
        nam(s.amp.root / "amp" / "models" / f"{long}.nam", "Invented long capture")
        page = amp_desk(browser, s)
        p = page.page
        amp_drawn(p)
        opened(p)
        a = amp_panel(p)
        a.get_by_role("combobox", name="Amp model").select_option(label=long)
        load = a.locator(".desk-amp-load")
        load.click()
        expect(load).to_have_text("Restart?")
        load.click()
        until(lambda: s.amp.restarts)
        expect(unit(p).locator(".desk-pinned-name")).to_have_text(long)
        got = cut(unit(p).locator(".desk-pinned-name"))
        assert got["cut"] and got["overflow"] == "ellipsis" and got["wrap"] == "nowrap"
        expect(unit(p).locator(".desk-pinned-label")).to_have_attribute("title", re.compile(rf"^Amp: {long}\n"))
        p.locator(".desk-panel-close").click()
        # Every cut text on the amp's unit and the Master tab's has all of
        # itself in its own title or its pair's.
        for where in (".desk-amp-unit", ".desk-limiter-unit"):
            if where == ".desk-limiter-unit":
                p.locator('.desk-tab[data-tab="master"]').click()
                expect(limiter(p)).to_be_visible()
            texts = p.locator(where).evaluate("""(u) => [...u.querySelectorAll('span')].filter((e) => !e.children.length
                && e.textContent && e.scrollWidth > e.clientWidth).map((e) => [e.textContent,
                (e.closest('[title]') || {}).title || ''])""")
            for text, title in texts:
                assert text in title, (where, text, title)
        page.close()


def test_amp_on_is_in_the_guitar_channels_panel_and_restarts_with_the_amp_on_its_second_press(browser):
    with Served(amp=True) as s:
        s.amp.requested = False
        page = amp_desk(browser, s)
        p = page.page
        expect(p.locator(".desk-unit")).to_have_count(8)
        expect(unit(p)).to_be_hidden()
        p.locator('.desk-strip[data-channel="board"] .desk-strip-more').click()
        expect(p.locator(".desk-chan")).to_be_visible()
        offer = p.locator(".desk-amp-offer-section")
        expect(offer).to_be_visible()
        expect(offer.locator(".desk-amp-offer-says")).to_have_text("No amp")
        key = offer.locator(".desk-amp-offer")
        expect(key).to_have_text("Amp on")
        assert key.bounding_box()["height"] >= 44
        key.click()
        expect(key).to_have_text("Restart?")
        expect(line(p)).to_have_text("electric_board restarts with its amp: press Amp on again")
        settled(p)
        assert ["restart", "--amp"] not in s.lifecycle.calls, "nothing until the second press"
        key.click()
        until(lambda: ["restart", "--amp"] in s.lifecycle.calls)
        page.close()
        # The vocal channel's panel offers nothing (a page opened in Play,
        # then Edit). The key's hold in Play is the rig.js test's
        # (`test_play_follows_the_old_lock_dials_live_the_model_and_restarts_held`).
        s.amp.requested = False
        page = amp_desk(browser, s, edit=False)
        p = page.page
        p.locator(".desk-edit").click()
        p.locator(".desk-edit").click()
        p.locator('.desk-strip[data-channel="vocal"] .desk-strip-more').click()
        expect(p.locator(".desk-chan")).to_be_visible()
        expect(p.locator(".desk-amp-offer-section")).to_be_hidden()
        page.close()


def test_add_amp_is_in_the_guitar_channels_panel_and_writes_the_amp_on_its_second_press(browser):
    from sushi_rig.amp import DEFAULTS

    with Served(save=True) as s:
        models = s.save.root / "amp" / "models"
        models.mkdir(parents=True)
        nam(models / "Room.nam", "Invented Room")
        nam(models / "Slow Tape.nam", "Invented Slow Tape", rate=44100)
        s.lifecycle.how["electric_board"] = ("restart", [{"code": "amp", "detail": "the next rig has an amp"}])
        page = amp_desk(browser, s)
        p = page.page
        p.locator('.desk-strip[data-channel="board"] .desk-strip-more').click()
        offer = p.locator(".desk-amp-offer-section")
        expect(offer).to_be_visible()
        key = offer.locator(".desk-amp-offer")
        expect(key).to_have_text("Add amp")
        expect(key).to_have_attribute("aria-disabled", "true")
        picker = offer.get_by_role("combobox", name="Amp to add")
        expect(picker.locator("option")).to_have_text(["Choose…", "Room", "Slow Tape (cannot be played here)"])
        picker.select_option(label="Room")
        expect(key).not_to_have_attribute("aria-disabled", "true")
        key.click()
        expect(key).to_have_text("Restart?")
        settled(p)
        assert "amp" not in rig_file(s), "nothing until the second press"
        key.click()
        expect(line(p)).to_have_text("Amp: Room")
        assert rig_file(s)["amp"] == {"plugin": "nam", "model": "amp/models/Room.nam", "parameters": DEFAULTS}
        assert ["switch", "electric_board", {"amp_on": True}] in s.lifecycle.calls
        page.close()


def test_play_closes_the_channels_panel_with_amp_on_armed_and_sends_nothing(browser):
    """Amp on armed, then Play: the channel's panel closes and nothing is
    sent; the channel's More is held. That Amp on and Add amp are themselves
    held in Play (`amp_on`, `add_amp`) is the rig.js test's
    (`test_play_follows_the_old_lock_dials_live_the_model_and_restarts_held`):
    in Play no panel is open to show them."""
    with Served(amp=True) as s:
        s.amp.requested = False
        page = amp_desk(browser, s)
        p = page.page
        p.locator('.desk-strip[data-channel="board"] .desk-strip-more').click()
        key = p.locator(".desk-amp-offer")
        expect(key).to_have_text("Amp on")
        key.click()
        expect(key).to_have_text("Restart?")
        # Play closes the channel's panel; Edit again, it is open no more,
        # and the arm went with it.
        p.locator(".desk-play").click()
        expect(p.locator("#desk-panel")).to_be_hidden()
        settled(p)
        assert ["restart", "--amp"] not in s.lifecycle.calls
        expect(p.locator('.desk-strip[data-channel="board"] .desk-strip-more')).to_have_attribute("aria-disabled", "true")
        page.close()


# --------------------------------------------------------------------------- #
# Where the amp is pinned, and that it stays there
# --------------------------------------------------------------------------- #

# Every frame the page paints, the open tab and what stands in the rack's
# frame, in order ("amp", a plugin's name, "-" a blank place, "lim"), kept
# when it changes: what an `expect` between two polls cannot see.
FRAMES = """(() => { window.__frames = []; const tick = () => {
    const f = document.querySelector('.desk-rack-frame');
    if (f) {
      const rows = [...f.children].filter((e) => !e.hidden).map((e) => e.dataset.pinned || e.dataset.unit || '-').join(',');
      const tab = document.querySelector('.desk-tab[aria-selected="true"]');
      const key = (tab ? tab.dataset.tab : '?') + '|' + rows;
      const last = window.__frames[window.__frames.length - 1];
      if (last !== key) window.__frames.push(key);
    }
    requestAnimationFrame(tick); }; requestAnimationFrame(tick); })()"""


def frames(p):
    return p.evaluate("() => window.__frames")


VOCAL_FIRST = "vocal_guitar"


def vocal_first(tmp_path):
    """The frozen guitar_vocal with its channels the other way round, in a
    checkout of the frozen rigs: the vocal's tab first, the guitar's (its
    input guitar-in) second. Every other stand-in has the guitar first, where
    "the first channel" and "the guitar's" are one tab."""
    import yaml

    from rig_fixtures import frozen, frozen_checkout
    from sushi_rig.paths import checkout_root

    root = frozen_checkout(tmp_path / "checkout")
    profiles = root / "tool" / "examples" / "profiles"
    profiles.parent.mkdir(parents=True)
    profiles.symlink_to(checkout_root() / "tool" / "examples" / "profiles", target_is_directory=True)
    doc = yaml.safe_load(frozen("guitar_vocal").read_text())
    doc["name"] = VOCAL_FIRST
    doc["channels"] = list(reversed(doc["channels"]))
    path = root / "config" / "rigs" / f"{VOCAL_FIRST}.yaml"
    path.write_text(yaml.safe_dump(doc, sort_keys=False))
    return Served(rig_of(path), root=root, lifecycle=UiLifecycle(up=VOCAL_FIRST), amp=True)


def amp_seen_only_on(p, tab):
    """Every frame painted so far: the amp only ever on `tab`, and every
    other channel's tab eight places of its own."""
    seen = frames(p)
    assert seen, "nothing painted"
    for key in seen:
        open_, rows = key.split("|")
        names = rows.split(",")
        if "amp" in names:
            assert open_ == tab and names[0] == "amp" and len(names) == 8, seen
        elif open_ not in ("?", "master"):
            assert open_ != tab or names == ["-"] * 8, seen
            assert len(names) == 8, seen


def test_the_amp_is_pinned_on_the_guitars_tab_where_it_is_not_the_first(browser, tmp_path):
    with vocal_first(tmp_path) as s:
        page = Page(browser, s.url + "/#desk", width=1280, height=800)
        p = page.page
        p.add_init_script(FRAMES)
        p.evaluate("() => localStorage.setItem('sushi-rig.visualiser', JSON.stringify({ on: false }))")
        p.evaluate("() => localStorage.setItem('sushi-rig.locked', 'off')")
        p.reload()
        expect(p.locator(".desk-tab")).to_have_text(["vocal", "guitar", "Master"])
        expect(p.locator('.desk-tab[data-tab="vocal"]')).to_have_attribute("aria-selected", "true")
        expect(p.locator('.desk-unit[data-unit="vocal_dynamics"]')).to_be_visible()
        expect(unit(p)).to_be_hidden()
        expect(p.locator(".desk-unit")).to_have_count(8)
        p.locator('.desk-tab[data-tab="guitar"]').click()
        amp_drawn(p)
        expect(p.locator(".desk-unit")).to_have_count(7)
        amp_seen_only_on(p, "guitar")
        page.close()


def test_with_the_agent_busy_the_amp_waits_for_its_tab_and_is_never_on_the_first(browser, tmp_path):
    """GET /amp answers busy (the card hidden): the rig has an amp all the
    same (/health), and its tab is decided from the roles and the rig's
    file, not left to the first channel and moved when GET /amp answers."""
    with vocal_first(tmp_path) as s:
        page = Page(browser, s.url + "/#desk", width=1280, height=800)
        p = page.page
        busy = {"on": True}

        def amp_route(route):
            if busy["on"] and route.request.method == "GET":
                route.fulfill(status=409, content_type="application/json",
                              body='{"ok": false, "status": 409, "code": "busy", "reason": "the rig is changing"}')
            else:
                route.continue_()

        p.route(re.compile(r".*/amp$"), amp_route)
        p.add_init_script(FRAMES)
        p.evaluate("() => localStorage.setItem('sushi-rig.visualiser', JSON.stringify({ on: false }))")
        p.evaluate("() => localStorage.setItem('sushi-rig.locked', 'off')")
        p.reload()
        expect(p.locator('.desk-unit[data-unit="vocal_dynamics"]')).to_be_visible()
        expect(p.locator(".desk-unit")).to_have_count(8)
        expect(unit(p)).to_be_hidden()
        p.locator('.desk-tab[data-tab="guitar"]').click()
        expect(unit(p)).to_be_visible()
        expect(p.locator(".desk-unit")).to_have_count(7)
        # GET /amp answers again: the amp's words, in the same place.
        busy["on"] = False
        amp_drawn(p)
        p.locator('.desk-tab[data-tab="vocal"]').click()
        expect(unit(p)).to_be_hidden()
        expect(p.locator(".desk-unit")).to_have_count(8)
        amp_seen_only_on(p, "guitar")
        p.unroute_all(behavior="wait")
        page.close()


FULL = "board|amp,overdrive,octave,delay,-,-,-,-"
HELD = ",".join(["-"] * 8)


@pytest.mark.parametrize("how", ["restart", "switch"])
def test_a_restart_or_a_switch_never_shows_the_chain_without_its_amp(browser, how):
    """The rig restarted (as Amp on and a model's Restart restart it), or
    switched to another rig with an amp: a new run, whose plugins are read
    again and whose amp's tab is decided again. The chain is held meanwhile,
    as the old rack holds it ("Reading…"), blank plates for that while. In
    every frame painted, the chain as it was, amp first, or held: never the
    chain with the amp gone and the places moved up, nor the amp anywhere
    but in front of the guitar's chain."""
    with Served(amp=True) as s:
        page = amp_desk(browser, s)
        p = page.page
        amp_drawn(p)
        p.evaluate(FRAMES)
        until(lambda: frames(p) != [])
        from sushi_rig import agent_client

        if how == "restart":
            before = s.state["describe"]()["started_at"]
            status, answer = agent_client.ask(s.url, "POST", "/rig/restart", {})
            assert status == 200 and answer["ok"], answer
            assert s.state["describe"]()["started_at"] != before, "a new run"
            # The page on the new run: its uptime starts again.
            expect(p.locator(".desk-rig-word")).not_to_have_text(re.compile(r"^Up 12 min"))
        else:
            status, answer = agent_client.ask(s.url, "POST", "/rig/switch", {"config_name": "accustomed"})
            assert status == 200, answer
            expect(p.locator(".desk-rig-name")).to_have_text("accustomed")
        # Drawn again from the new run: every frame since kept.
        until(lambda: frames(p)[-1] == FULL)
        amp_drawn(p)
        for key in frames(p):
            assert key == FULL or key.endswith("|" + HELD), frames(p)
        assert frames(p)[-1] == FULL
        page.close()


# --------------------------------------------------------------------------- #
# Nothing moves
# --------------------------------------------------------------------------- #

# The amp's unit and its parts, the rack's frame, tabs and count, and the
# seven places beside it; the limiter and its parts on Master. Each selector
# matches one.
AMP = {
    "Rack plate": '.desk-plate[aria-label="Rack"]',
    "rack frame": ".desk-rack-frame",
    "rack tabs": ".desk-rack-tabs",
    "rack count": ".desk-rack-count",
    **{f"{t} tab": f'.desk-tab[data-tab="{t}"]' for t in ("board", "vocal", "master")},
    "amp unit": ".desk-amp-unit",
    "amp name": ".desk-amp-unit .desk-pinned-label",
    "amp More": ".desk-amp-unit .desk-amp-more",
    "amp light": ".desk-amp-unit .desk-light",
    **{f"amp dial {i}": f".desk-amp-unit .desk-dial-pair:nth-child({i + 1}) .desk-dial" for i in range(2)},
    **{f"amp value {i}": f".desk-amp-unit .desk-dial-pair:nth-child({i + 1}) .desk-dial-text" for i in range(2)},
    **{f"place {i}": f'.desk-unit[data-slot="{i}"]' for i in range(7)},
    **{f"light {i}": f'.desk-unit[data-slot="{i}"] .desk-light' for i in range(3)},
}

MASTER = {
    "Rack plate": '.desk-plate[aria-label="Rack"]',
    "rack frame": ".desk-rack-frame",
    "rack tabs": ".desk-rack-tabs",
    **{f"{t} tab": f'.desk-tab[data-tab="{t}"]' for t in ("board", "vocal", "master")},
    "limiter": ".desk-limiter-unit",
    "limiter name": ".desk-limiter-unit .desk-pinned-label",
    "limiter line": ".desk-limiter-unit .desk-pinned-line",
    "limiter light": ".desk-limiter-unit .desk-light",
    **{f"place {i}": f'.desk-unit[data-slot="{i}"]' for i in range(7)},
}


def level_turned(s):
    def enter(p):
        unit(p).get_by_role("slider", name="amp Output Lvl").focus()
        p.keyboard.press("PageUp")
        until(lambda: s.amp.carla.values().get("Output Lvl", -3.0) > -3.0)

    def leave(p):
        unit(p).get_by_role("slider", name="amp Output Lvl").focus()
        p.keyboard.press("PageDown")
        until(lambda: abs(s.amp.carla.values()["Output Lvl"] - -3.0) < 1e-6)
        expect(unit(p).locator(".desk-dial-value").nth(1)).to_have_text("−3.0")

    return {"a level turned": (enter, leave)}


def model_loaded(s):
    """Edge loaded from the panel, after "Restart?", and Clean Room again,
    each time the panel closed after: measured closed, as the rack's walk
    measures its plugins' panel (the panel open lies over the rack, as it is
    meant to; test_ui_desk_panel.py walks it open)."""
    def load(p, label):
        unit(p).locator(".desk-amp-more").click()
        expect(amp_panel(p)).to_be_visible()
        a = amp_panel(p)
        a.get_by_role("combobox", name="Amp model").select_option(label=label)
        a.locator(".desk-amp-load").click()
        expect(a.locator(".desk-amp-load")).to_have_text("Restart?")
        n = len(s.amp.restarts)
        a.locator(".desk-amp-load").click()
        until(lambda: len(s.amp.restarts) > n)
        expect(unit(p).locator(".desk-pinned-name")).to_have_text(label)
        p.locator(".desk-panel-close").click()
        expect(p.locator("#desk-panel")).to_be_hidden()

    def enter(p):
        load(p, "Edge")

    def leave(p):
        load(p, "Clean Room")

    return {"a model loaded": (enter, leave)}


def amp_down(s):
    """Carla gone: the amp's light dark, its levels where they are."""
    def enter(p):
        s.amp.alive = False
        expect(unit(p).locator(".desk-light")).to_have_attribute("aria-label", "Amp: not playing")

    def leave(p):
        s.amp.alive = True
        expect(unit(p).locator(".desk-light")).to_have_attribute("aria-label", "Amp: playing")

    return {"the amp down": (enter, leave)}


def more_held():
    def enter(p):
        p.locator(".desk-play").click()
        press_held(p, unit(p).locator(".desk-amp-more"))
        expect(line(p)).to_have_text("Edit first")

    def leave(p):
        p.locator(".desk-edit").click()
        p.locator(".desk-edit").click()
        expect(p.locator(".desk-edit")).to_have_class(re.compile(r"\blit\b"))

    return {"More pressed in Play": (enter, leave)}


@pytest.mark.usefixtures("desk_skin")
def test_nothing_moves_on_the_amps_unit_in_any_state(browser):
    with Served(amp=True) as s:
        page = amp_desk(browser, s, edit=True)
        p = page.page
        amp_drawn(p)
        expect(p.locator(".desk-unit .desk-light")).to_have_count(3)
        states = {**level_turned(s), **model_loaded(s), **amp_down(s), **more_held(),
                  "the engine down": engine_down(s), **agent_silent()}
        hold = assert_holds(p, AMP, states)
        assert hold.never_seen == []
        amp_drawn(p)
        page.close()


@pytest.mark.usefixtures("desk_skin")
def test_nothing_moves_on_the_master_tab_in_any_state(browser):
    with Served() as s:
        page = amp_desk(browser, s, edit=False)
        p = page.page
        p.locator('.desk-tab[data-tab="master"]').click()
        expect(limiter(p)).to_be_visible()

        def bypassed_enter(p):
            s.rig.bypassed["master_limiter"] = True
            s.push()  # as a pedal's bypass is pushed
            expect(limiter(p).locator(".desk-pinned-line")).to_have_text("Bypassed · restart the rig")

        def bypassed_leave(p):
            s.rig.bypassed["master_limiter"] = False
            s.push()
            expect(limiter(p).locator(".desk-pinned-line")).to_have_text("−1.0 dBFS ceiling · not set from here")

        states = {"the limiter bypassed": (bypassed_enter, bypassed_leave), **modes(),
                  "the engine down": engine_down(s), **agent_silent()}
        hold = assert_holds(p, MASTER, states)
        assert hold.never_seen == []
        page.close()
