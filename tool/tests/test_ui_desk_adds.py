"""The owner's small additions to the desk (`#desk`, 5 Dec 2026): what the
old rack and stage did and the desk lacked, each test of the old page's
that held it left as a gap in REPLACED-TESTS.md ("gap: being built").

One part a feature, each laid out as the other desk tests are: rig.js's
decision imported into a bare page and called, then the desk in Chromium
against a real agent over the stand-ins (`ui_fake`), then the rule the desk
is built to (REAL-RIG.md section 3, "nothing moves"): `assert_holds`, its
strict defaults, walking the feature's own states at the laptop's size
(1280x800) and a phone's (390x844, stacked, the window put back before each
measurement as the phone walks do).

- TABMARKS: an amp fault, or a refused change, marked on its chain's tab.
- NOTMEASURED: "Unmeasured" beside Up on the Rig plate, as the old glance
  said "sound not measured" after it.
- PHONEURL: the address to open on a phone, or "Localhost only", in the
  panel's Help, under the visualiser, last, so nothing in Help moves for it.
- TYPEDVOL: a strip's level is a field to type one into, as the old
  strip's was; what is half typed is not wiped when the strips redraw.
- MONOMARK: a mono plugin's unit marked "Mono" under its name, a warning
  after a stereo plugin, as the old row's badge.
- PLUGNAME: the plugin's own name from the library under the unit's name,
  written in place when the library answers late.
- STRIPTAB: a press on a channel's strip, off its fader, cuffs, level and
  More, opens its chain's tab; the open tab's strip is marked.
- SETLISTDRAG: in the Setlists tab, in Edit, the rig chosen carried by
  Add into a gap among the songs, as the old drawer's rig was dragged.

Not here: the real rig, Carla and a real phone.
"""

from __future__ import annotations

import re

import pytest

pytest.importorskip("aiohttp")

from layout_hold import assert_holds  # noqa: E402
from test_ui import Page, blank, browser, expect, rigjs, served  # noqa: E402,F401
from test_ui import recorder_crash  # noqa: E402
from test_ui_desk import LONG_ARM_MS, agent_silent, engine_down, lamp, modes, muted, recorder_ready, switching, until  # noqa: E402
from test_ui_desk_phone import phone_page  # noqa: E402
from ui_fake import MDA_DELAY, Served, fixture_library  # noqa: E402

from sushi_rig.reach import Interface  # noqa: E402

from sushi_rig import agent_client  # noqa: E402

LAPTOP = (1280, 800)
PHONE = (390, 844)
SIZES = [pytest.param(LAPTOP, id="1280"), pytest.param(PHONE, id="390")]
MARKED = re.compile(r"\bmarked\b")


def sized(browser, s, size, edit=False):
    """`#desk` over `s` at `size`: the laptop's page, or a phone's browser
    (`phone_page`, stacked), in Edit where asked, Edit's first press held
    long, its rack's first tab drawn."""
    if size == LAPTOP:
        page = Page(browser, s.url + "/#desk", width=size[0], height=size[1])
        p = page.page
        p.add_init_script(f"window.SUSHI_TEST_UNLOCK_MS = {LONG_ARM_MS}; window.SUSHI_TEST_ARM_MS = {LONG_ARM_MS};")
        p.evaluate("() => localStorage.setItem('sushi-rig.visualiser', JSON.stringify({ on: false }))")
        p.evaluate(f"() => localStorage.setItem('sushi-rig.locked', '{'off' if edit else 'on'}')")
        p.reload()
        expect(p.locator(".desk-rig-word")).to_have_text(re.compile(r"^Up "))
        expect(p.locator(".desk-rack .desk-tab").first).to_have_text("board")
        return page
    return phone_page(browser, s, size, edit=edit)


def hold(p, size, controls, states, pass_through=()):
    """`assert_holds`, strict, as the laptop's walks and the phone's have it;
    `pass_through` the parts a pointer passes through to what is under them."""
    how = {} if size == LAPTOP else {"restore_scroll": True}
    got = assert_holds(p, controls, states, pass_through=list(pass_through), **how)
    # A pair (do, undo) is seen done and after; a one-way change only done.
    after = {f"after {name}" for name, how in states.items() if isinstance(how, tuple)}
    assert got.never_seen == [] and set(got.seen) == {*states, *after}
    return got


def box(locator):
    b = locator.bounding_box()
    return {k: round(v, 1) for k, v in b.items()}


def tab(p, name):
    return p.locator(f'.desk-rack .desk-tab[data-tab="{name}"]')


def no_sideways(p):
    assert p.evaluate("() => document.documentElement.scrollWidth <= innerWidth")


# --------------------------------------------------------------------------- #
# TABMARKS: a fault marked on its chain's tab
# --------------------------------------------------------------------------- #

TABS = [{"id": "board", "label": "board"}, {"id": "vocal", "label": "vocal"},
        {"id": "master", "label": "Master", "master": True}]


def test_a_desk_tab_is_marked_with_what_the_old_tab_said_its_name_first_in_its_title(blank):
    got = rigjs(blank, """
      const m = {tracks: [{name: 'board', units: [{name: 'delay'}]}, {name: 'vocal', units: []},
                          {name: 'master', isMaster: true, units: []}]};
      const down = {state: 'up', down: true};
      return {
        none: R.deskTabMarks(arg, m, {}),
        amp: R.deskTabMarks(arg, m, {amp: down, ampOn: 'board'}),
        refused: R.deskTabMarks(arg, m, {failed: ['p\\u0000delay\\u0000Feedback']}),
        waiting: R.deskTabMarks(arg, m, {amp: down, ampOn: null}),
        old: R.tabMarks(arg, m, {amp: down, ampOn: 'board'}),
      };""", TABS)
    assert got["none"] == {"board": {"marked": False, "title": "board"}, "vocal": {"marked": False, "title": "vocal"},
                           "master": {"marked": False, "title": "Master"}}
    carla = "Carla is not running: restart the rig to bring the amp back."
    assert got["amp"]["board"] == {"marked": True, "title": f"board\n{carla}"}
    assert got["amp"]["vocal"]["marked"] is False and got["amp"]["master"]["marked"] is False
    # The old rack's words, as they are.
    assert got["old"]["board"] == carla
    assert got["refused"]["board"] == {"marked": True, "title": "board\nA change to delay was refused."}
    # While the amp's tab is not known yet, on every channel's tab, never Master's.
    assert [got["waiting"][t]["marked"] for t in ("board", "vocal", "master")] == [True, True, False]


def test_an_amp_that_stops_is_marked_on_its_tab_while_another_is_open(browser):
    """The old rack's test_an_amp_that_stops_is_said_on_its_tab_while_another_is_open, on the desk."""
    with Served(amp=True) as s:
        page = sized(browser, s, LAPTOP)
        p = page.page
        expect(p.locator(".desk-amp-unit")).to_be_visible()
        tab(p, "vocal").click()
        expect(p.locator(".desk-amp-unit")).to_be_hidden()
        expect(tab(p, "board")).not_to_have_class(MARKED)
        expect(tab(p, "board")).to_have_attribute("title", "board")
        mark = tab(p, "board").locator(".desk-tab-mark")
        expect(mark).to_be_hidden()
        tabs = [box(tab(p, t)) for t in ("board", "vocal", "master")]
        s.amp.alive = False
        expect(tab(p, "board")).to_have_class(MARKED)
        expect(mark).to_be_visible()
        expect(tab(p, "board")).to_have_attribute(
            "title", "board\nCarla is not running: restart the rig to bring the amp back.")
        expect(tab(p, "vocal")).not_to_have_class(MARKED)
        expect(tab(p, "master")).not_to_have_class(MARKED)
        # The tab's name is as it was, and no tab moved.
        expect(tab(p, "board")).to_have_text("board")
        assert [box(tab(p, t)) for t in ("board", "vocal", "master")] == tabs
        # The mark is inside its tab, at its top right.
        m, b = box(mark), box(tab(p, "board"))
        assert b["x"] < m["x"] and m["x"] + m["width"] <= b["x"] + b["width"] and b["y"] <= m["y"] < b["y"] + 12
        s.amp.alive = True
        expect(tab(p, "board")).not_to_have_class(MARKED)
        expect(tab(p, "board")).to_have_attribute("title", "board")
        page.close()


def test_an_amp_whose_models_cannot_be_listed_marks_its_tab(browser):
    with Served(amp=True) as s:
        page = Page(browser, s.url + "/#desk", width=1280, height=800)
        p = page.page
        p.route("**/amp/models", lambda route: route.fulfill(
            status=500, json={"ok": False, "reason": "amp/models is unreadable (test)"}))
        p.reload()
        expect(p.locator(".desk-amp-unit")).to_be_visible()
        tab(p, "vocal").click()
        expect(tab(p, "board")).to_have_class(MARKED)
        expect(tab(p, "board")).to_have_attribute(
            "title", "board\nThe amp's models could not be listed: amp/models is unreadable (test)")
        expect(tab(p, "vocal")).not_to_have_class(MARKED)
        p.unroute_all(behavior="wait")
        page.close()


@pytest.mark.parametrize("answer, unsure", [((502, "not_held"), True), (504, True), ("dropped", True),
                                            ((502, None), False), (409, False)])
def test_a_write_that_may_have_landed_is_said_not_confirmed_and_a_refusal_not_changed(browser, answer, unsure):
    """#358's review: the agent answers 502 `not_held` (#359) when Sushi does
    not confirm a set within about 0.5 s, and the value may land after; a
    504, or no answer at all (the connection dropped), is as uncertain. The
    line, the control's title and its tab's mark say "Not confirmed" and
    "may not have been applied" for those; a refusal (a 4xx, or a 502
    without the code: Sushi refused it) "Not changed", "Refused" and "was
    refused", as before. The agent's answer stood in for by a route."""
    import json

    with Served() as s:
        page = sized(browser, s, LAPTOP, edit=True)
        p = page.page
        recorder_ready(p)
        reason = "Sushi does not hold delay/Feedback at 0.6 (test)"
        status, code = answer if isinstance(answer, tuple) else (answer, "test")

        def answered(route):
            if route.request.method != "POST":
                route.fallback()
            elif answer == "dropped":
                route.abort()
            else:
                route.fulfill(status=status, content_type="application/json",
                              body=json.dumps({"ok": False, "code": code, "reason": reason}))

        p.route("**/live/parameter", answered)
        dial = p.locator('.desk-unit[data-unit="delay"] .desk-dial[aria-label="delay Feedback"]')
        dial.focus()
        p.keyboard.press("ArrowUp")
        said = "Not confirmed" if unsure else "Not changed"
        expect(p.locator(".desk-msg-text")).to_have_text(f"{said}: delay · Feedback")
        title = re.compile(r"\nNot confirmed: " if unsure else r"\nRefused: ")
        expect(p.locator('.desk-unit[data-unit="delay"] .failed').first).to_have_attribute("title", title)
        expect(tab(p, "board")).to_have_attribute(
            "title", "board\nA change to delay may not have been applied." if unsure else "board\nA change to delay was refused.")
        if answer != "dropped":
            expect(p.locator(".desk-msg")).to_have_attribute("title", re.compile(re.escape(reason)))
        p.unroute_all(behavior="wait")
        page.close()


@pytest.mark.parametrize("control", ["light", "fader"])
def test_a_light_or_fader_change_sushi_did_not_confirm_says_not_confirmed_in_its_title(browser, control):
    """#366's review: the bypass light and a strip's fader take the same
    decision as a dial: a change answered 502 `not_held` is "Not
    confirmed: " in the control's title, not "Refused: "."""
    import json

    from test_ui_desk_mix import fader

    with Served() as s:
        page = sized(browser, s, LAPTOP, edit=True)
        p = page.page
        recorder_ready(p)
        body = json.dumps({"ok": False, "code": "not_held", "reason": "Sushi did not confirm it (test)"})
        path = "**/live/bypass" if control == "light" else "**/live/parameter"
        p.route(path, lambda route: route.fulfill(status=502, content_type="application/json", body=body)
                if route.request.method == "POST" else route.fallback())
        if control == "light":
            el = p.locator('.desk-unit[data-unit="delay"] .desk-light')
            expect(el).to_have_attribute("aria-label", "delay: on")
            el.click()
        else:
            el = fader(p, "vocal")
            expect(el).not_to_have_attribute("aria-disabled", "true")
            el.focus()
            p.keyboard.press("ArrowUp")
        expect(p.locator(".desk-msg-text")).to_have_text(re.compile(r"^Not confirmed: "))
        expect(el).to_have_class(re.compile(r"\bfailed\b"))
        expect(el).to_have_attribute("title", re.compile(r"\nNot confirmed: Sushi did not confirm it \(test\)$"))
        p.unroute_all(behavior="wait")
        page.close()


def test_a_refused_change_marks_its_plugins_tab(browser):
    """The refusal marks its plugin's tab and is said on the line, its
    reason in the title, whatever tab is open; a recorder that exits, with
    that tab closed, lights the Record lamp (the old rack's
    `test_a_refusal_and_a_crash_are_seen_whatever_tab_is_open`); a change
    that goes through takes the mark off."""
    with Served() as s:
        page = sized(browser, s, LAPTOP, edit=True)
        p = page.page
        recorder_ready(p)
        s.rig.refuse[("delay", "Feedback")] = "refused (test)"
        dial = p.locator('.desk-unit[data-unit="delay"] .desk-dial[aria-label="delay Feedback"]')
        dial.focus()
        p.keyboard.press("ArrowUp")
        expect(tab(p, "board")).to_have_class(MARKED)
        expect(tab(p, "board")).to_have_attribute("title", "board\nA change to delay was refused.")
        tab(p, "vocal").click()
        expect(tab(p, "vocal")).to_have_attribute("aria-selected", "true")
        expect(tab(p, "board")).to_have_class(MARKED)
        expect(tab(p, "vocal")).not_to_have_class(MARKED)
        expect(p.locator(".desk-msg-text")).to_have_text("Not changed: delay · Feedback")
        expect(p.locator(".desk-msg")).to_have_attribute("title", re.compile(r"refused \(test\)"))
        up = s.state["describe"]()
        s.agent.supervisor.crashed.append(recorder_crash(pgid=up["pgid"], started_at=up["started_at"]))
        expect(lamp(p, "record")).to_have_attribute("data-state", "bad")
        expect(lamp(p, "record")).to_have_attribute("aria-label", re.compile(r"^Record: exited"))
        expect(tab(p, "vocal")).to_have_attribute("aria-selected", "true")
        del s.rig.refuse[("delay", "Feedback")]
        tab(p, "board").click()
        dial.focus()
        p.keyboard.press("ArrowUp")
        expect(tab(p, "board")).not_to_have_class(MARKED)
        page.close()


TAB_PARTS = {
    "rack head": ".desk-rack-head", "rack tabs": ".desk-rack-tabs", "Add": ".desk-rack-add",
    **{f"{t} tab": f'.desk-tab[data-tab="{t}"]' for t in ("board", "vocal", "master")},
    "board mark": '.desk-tab[data-tab="board"] .desk-tab-mark',
    "rack frame": ".desk-rack-frame",
    **{f"place {i}": f'.desk-unit[data-slot="{i}"]' for i in range(3)},
}


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.usefixtures("desk_skin")
def test_nothing_moves_as_a_tab_is_marked_and_cleared(browser, size):
    """The amp down with another tab open (the board's marked) and back, the
    amp's tab open while it is down, and Play and Edit. The mark is watched
    only where it shows: measured hidden at rest, it is "not there" by
    `assert_holds`' rule, so the tabs and the head around it are what is held."""
    with Served(amp=True) as s:
        page = sized(browser, s, size)
        p = page.page
        tab(p, "vocal").click()
        expect(tab(p, "vocal")).to_have_attribute("aria-selected", "true")

        def down(p):
            s.amp.alive = False
            expect(tab(p, "board")).to_have_class(MARKED)

        def up(p):
            s.amp.alive = True
            expect(tab(p, "board")).not_to_have_class(MARKED)

        def down_here(p):
            down(p)
            tab(p, "board").click()
            expect(tab(p, "board")).to_have_attribute("aria-selected", "true")

        def up_and_back(p):
            up(p)
            tab(p, "vocal").click()
            expect(tab(p, "vocal")).to_have_attribute("aria-selected", "true")

        parts = {k: v for k, v in TAB_PARTS.items() if k != "board mark" and not k.startswith("place")}
        hold(p, size, parts, {"the amp down, another tab open": (down, up), "the amp down, its tab open": (down_here, up_and_back),
                              **modes()})
        # And the mark itself, held while it shows.
        down(p)
        hold(p, size, {"board mark": TAB_PARTS["board mark"], **parts}, {**modes()}, pass_through=["board mark"])
        up(p)
        no_sideways(p)
        page.close()


# --------------------------------------------------------------------------- #
# NOTMEASURED: "Unmeasured" beside Up
# --------------------------------------------------------------------------- #

def test_beside_up_the_rig_plate_says_the_sound_is_not_measured_where_the_old_glance_did(blank):
    got = rigjs(blank, """
      const up = (more = {}, agent = {}) => ({ok: true, status: 200, body: {rig: {running: true, config_name: 'electric_board',
        uptime_seconds: 720, ...more}, agent}});
      const live = {ok: true, status: 200, body: {}};
      return {
        up: R.deskMeasured(up(), live), noLive: R.deskMeasured(up(), null),
        muted: R.deskMeasured(up({muted: true}), {ok: true, status: 200, body: {muted: true}}),
        silent: R.deskMeasured(up(), {ok: false, status: 0, reason: 'refused'}),
        busy: R.deskMeasured(up({}, {busy: 'switch'}), null),
        down: R.deskMeasured({ok: true, status: 200, body: {rig: {running: false}, agent: {}}}, null),
        gone: R.deskMeasured({ok: false, status: 0, reason: 'Failed to fetch'}, null), none: R.deskMeasured(null, null),
        old: R.rigStatus(up(), live).detail,
      };""")
    assert got["old"] == "Up 12 min · sound not measured", "the old glance's words, as they were"
    for k in ("up", "noLive", "muted"):
        assert got[k]["label"] == "Unmeasured", k
        assert got[k]["title"].startswith("Sound not measured. Nothing measures the rig's sound yet (#49)."), k
    # A word, as the desk's labels are; the detail in its title.
    assert len(got["up"]["label"].split()) == 1
    for k in ("silent", "busy", "down", "gone", "none"):
        assert got[k] == {"label": "", "title": ""}, k


def measured(p):
    return p.locator(".desk-rig-measured")


def cut(locator):
    return locator.evaluate("(e) => e.scrollWidth > e.clientWidth")


@pytest.mark.parametrize("size", SIZES)
def test_unmeasured_sits_beside_up_whole_and_goes_when_the_rig_is_down(browser, size):
    """The old stage's test_one_glance_says_which_rig_whether_it_is_up_and_what_is_not_measured, its last part, on the desk."""
    with Served() as s:
        page = sized(browser, s, size)
        p = page.page
        expect(p.locator(".desk-rig-name")).to_have_text("electric_board")
        expect(p.locator(".desk-rig-word")).to_have_text("Up 12 min")
        expect(measured(p)).to_have_text("Unmeasured")
        expect(measured(p)).to_have_attribute("title", re.compile(r"^Sound not measured\. Nothing measures the rig's sound yet"))
        expect(p.locator(".desk-rig-well")).to_have_attribute("title", re.compile(r"\nSound not measured\. Nothing measures"))
        # Beside Up, on its line, both whole, and inside the well.
        word, said, well = box(p.locator(".desk-rig-word")), box(measured(p)), box(p.locator(".desk-rig-well"))
        assert abs(word["y"] - said["y"]) < 1 and said["x"] >= word["x"] + word["width"]
        assert said["x"] + said["width"] <= well["x"] + well["width"]
        assert not cut(measured(p)) and not cut(p.locator(".desk-rig-word"))
        # Up to "Up 9 h 59 min" the word is whole beside it too; past that it is
        # cut, all of it in the well's title (the rig's own words, as before).
        assert p.locator(".desk-rig-word").evaluate(
            "(e) => { const was = e.textContent; e.textContent = 'Up 9 h 59 min'; const over = e.scrollWidth > e.clientWidth;"
            " e.textContent = was; return over; }") is False
        # The state's own colour stays the word's; the note is quiet.
        assert measured(p).evaluate("(e) => getComputedStyle(e).color") != p.locator(".desk-rig-word").evaluate(
            "(e) => getComputedStyle(e).color")
        agent_client.ask(s.url, "POST", "/rig/down", {})
        expect(p.locator(".desk-rig-word")).to_have_text("Off")
        expect(measured(p)).to_have_text("")
        assert box(measured(p)) == said, "its place kept"
        agent_client.ask(s.url, "POST", "/rig/up", {"config_name": "electric_board", "rig": True})
        expect(measured(p)).to_have_text("Unmeasured")
        no_sideways(p)
        page.close()


RIG_PARTS = {"Rig plate": ".desk-rig", "Start or Stop": ".desk-power", "Save": ".desk-save", "rig well": ".desk-rig-well",
             "rig name": ".desk-rig-name", "rig word": ".desk-rig-word", "Unmeasured": ".desk-rig-measured",
             "Status plate": ".desk-status", "line": ".desk-msg"}


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.usefixtures("desk_skin")
def test_nothing_moves_as_unmeasured_comes_and_goes(browser, size):
    """The rig down and up, muted, switching, the engine down (Unmeasured
    empty in each but muted), and Play and Edit. Unmeasured, measured empty,
    is "not there" by `assert_holds`' rule: it is watched in the walk of
    the states it shows in, and the line round it in all of them."""
    with Served() as s:
        page = sized(browser, s, size)
        p = page.page

        def down(p):
            agent_client.ask(s.url, "POST", "/rig/down", {})
            expect(p.locator(".desk-rig-word")).to_have_text("Off")
            expect(measured(p)).to_have_text("")

        def up(p):
            agent_client.ask(s.url, "POST", "/rig/up", {"config_name": "electric_board", "rig": True})
            expect(measured(p)).to_have_text("Unmeasured")

        line = {k: v for k, v in RIG_PARTS.items() if k != "Unmeasured"}
        hold(p, size, line, {"the rig down": (down, up), **switching(s), "the engine down": engine_down(s)})
        hold(p, size, RIG_PARTS, {**muted(), **modes()})
        page.close()


# --------------------------------------------------------------------------- #
# PHONEURL: the phone's address, in Help
# --------------------------------------------------------------------------- #

NICS = [Interface("wlp0s20f3", "192.168.1.150", "Wi-Fi"), Interface("enx00e04c680001", "192.168.1.147", "ethernet")]
WIFI, WIRED = "http://192.168.1.150:8029/", "http://192.168.1.147:8029/"


def test_the_phones_address_is_the_old_agent_lines_and_a_word_where_there_is_none(blank):
    got = rigjs(blank, """
      const urls = [{url: 'http://192.168.1.150:8029/', interface: 'wlp0s20f3', kind: 'Wi-Fi'}];
      return {
        old: R.deskPhone(null, 'localhost:8029'),
        local: R.deskPhone({host: '127.0.0.1', port: 8029, network: false, urls: []}, 'localhost:8029'),
        phone: R.deskPhone({host: '0.0.0.0', port: 8029, network: true, urls}, '192.168.1.150:8029'),
        none: R.deskPhone({host: '0.0.0.0', port: 8029, network: true, urls: []}, 'localhost:8029'),
      };""")
    assert got["local"]["word"] == "Localhost only" and got["local"]["urls"] == []
    assert "for this machine only: a phone cannot reach it" in got["local"]["title"]
    assert "sushi-rig agent --phone" in got["local"]["title"]
    assert got["phone"]["word"] is None
    assert got["phone"]["urls"] == [{"url": "http://192.168.1.150:8029/", "label": "Wi-Fi, wlp0s20f3"}]
    assert "On a phone on the same network, open" in got["phone"]["title"] and "No password" in got["phone"]["title"]
    assert got["none"]["word"] == "No network" and "no network address" in got["none"]["title"]
    assert got["old"]["word"] == "Not said" and "this page is on localhost:8029" in got["old"]["title"]
    for k in ("local", "none", "old"):
        assert 1 <= len(got[k]["word"].split()) <= 2, k


def help_open(p):
    p.locator(".desk-msg").click()
    p.locator('.desk-panel-tab[data-tab="help"]').click()
    expect(p.locator('.desk-lib-tab[data-tab="help"]')).to_be_visible()


def phone_row(p):
    return p.locator("#desk-panel .desk-phone-row")


@pytest.fixture
def on_the_network():
    with Served() as made:
        made.agent.listening = ("0.0.0.0", 8029)
        made.agent.listen_interfaces = lambda: (NICS, [])
        yield made


@pytest.mark.parametrize("size", SIZES)
def test_help_names_the_phones_address_when_the_agent_listens_on_the_network(browser, on_the_network, size):
    """The old rack's test_the_rack_shows_the_phones_url_when_the_agent_listens_on_the_network, on the desk."""
    page = sized(browser, on_the_network, size)
    p = page.page
    help_open(p)
    row = phone_row(p)
    row.scroll_into_view_if_needed()
    expect(p.locator('#desk-panel .desk-lib-phone h3')).to_have_text("Phone")
    links = row.get_by_role("link")
    expect(links).to_have_text([WIFI, WIRED])
    expect(row.get_by_role("link", name=WIFI)).to_have_attribute("href", WIFI)
    expect(row.get_by_role("link", name=WIFI)).to_have_attribute("title", re.compile(r"^Wi-Fi, wlp0s20f3: .*No password"))
    expect(row.get_by_role("link", name=WIRED)).to_have_attribute("title", re.compile(r"^ethernet, enx00e04c680001: "))
    expect(row).to_have_attribute("title", re.compile("On a phone on the same network.*No password"))
    # Each address whole, a key high; it is last in Help, under the visualiser.
    for i in range(2):
        link = links.nth(i)
        assert not link.evaluate("(e) => e.scrollWidth > e.clientWidth"), link.inner_text()
        assert box(link)["height"] >= 44
    help_tab = box(p.locator('.desk-lib-tab[data-tab="help"]'))
    assert box(row)["y"] + box(row)["height"] <= help_tab["y"] + help_tab["height"] + 0.5
    assert box(row)["y"] > box(p.locator("#desk-panel .desk-vis-row").last)["y"]
    no_sideways(p)
    page.close()


@pytest.mark.parametrize("size", SIZES)
def test_help_says_localhost_only_when_it_is(browser, served, size):
    """The old rack's test_the_rack_says_localhost_only_when_it_is, on the desk."""
    served.agent.listening = ("127.0.0.1", 8029)
    page = sized(browser, served, size)
    p = page.page
    help_open(p)
    row = phone_row(p)
    expect(row.locator(".desk-phone-word")).to_have_text("Localhost only")
    expect(row.get_by_role("link")).to_have_count(0)
    expect(row).to_have_attribute("title", re.compile("for this machine only: a phone cannot reach it"))
    page.close()


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.usefixtures("desk_skin")
def test_nothing_moves_in_help_with_the_phones_address_in_it(browser, on_the_network, size):
    """Help open over the network's agent: Play and Edit (on the laptop: on a
    phone the panel covers the page, Mode with it), and the agent not
    answering (the address kept, as it was last said)."""
    page = sized(browser, on_the_network, size)
    p = page.page
    help_open(p)
    phone_row(p).scroll_into_view_if_needed()
    controls = {"panel": "#desk-panel", "help tab": '#desk-panel [data-tab="help"].desk-panel-tab',
                "phone row": "#desk-panel .desk-phone-row",
                "Wi-Fi address": f'#desk-panel .desk-phone-link[href="{WIFI}"]',
                "wired address": f'#desk-panel .desk-phone-link[href="{WIRED}"]',
                "last guide page": "#desk-panel .desk-help-item:last-child .desk-help-link"}
    hold(p, size, controls, {**(modes() if size == LAPTOP else {}), **agent_silent()})
    expect(phone_row(p).get_by_role("link")).to_have_text([WIFI, WIRED])
    page.close()


# --------------------------------------------------------------------------- #
# TYPEDVOL: a level half typed is kept through a redraw
# --------------------------------------------------------------------------- #

def test_a_level_typed_into_a_strip_is_read_as_the_old_fields_and_held_in_play(blank):
    got = rigjs(blank, """
      const view = (o) => R.deskFader('vocal', {db: -6, ...o});
      return {
        good: R.deskVolumeTyped('-12', view({})), dB: R.deskVolumeTyped('−3.5 dB', view({})),
        off: R.deskVolumeTyped('-inf', view({})), over: R.deskVolumeTyped('+40', view({})),
        bad: R.deskVolumeTyped('loud', view({})),
        play: R.deskVolumeTyped('-12', view({locked: true})),
        none: R.deskVolumeTyped('-12', view({live: false})),
        pedal: R.deskVolumeTyped('-12', view({driven: 'pedal'})),
        max: R.VOLUME_MAX_DB,
      };""")
    assert got["good"] == {"ok": True, "db": -12} and got["dB"] == {"ok": True, "db": -3.5}
    assert got["off"] == {"ok": True, "db": float("-inf")}
    assert got["over"] == {"ok": True, "db": got["max"]}, "kept to the fader's top, as the old field keeps it"
    assert got["bad"] == {"ok": False, "why": "“loud” is not a level in dB"}
    assert got["play"]["ok"] is False and got["play"]["refused"]["text"] == "Edit first"
    assert got["none"]["ok"] is False and got["none"]["refused"]["text"] == "No rig"
    assert got["pedal"]["ok"] is False and got["pedal"]["refused"]["text"] == "Pedal sets it"


def level(p, name):
    return p.locator(f'.desk-strip[data-channel="{name}"] .desk-strip-db')


def gain(s, send="vocal_send"):
    return s.rig.info[send]["gain"]["value"]


def test_a_half_typed_level_survives_a_master_chain_change(browser):
    """The old rack's test_a_half_typed_volume_survives_a_master_chain_change, on the desk."""
    with Served(library=fixture_library) as s:
        page = sized(browser, s, LAPTOP, edit=True)
        p = page.page
        field = level(p, "vocal")
        expect(field).to_have_value("−6.0")
        expect(field).to_have_attribute("aria-label", "vocal volume value")
        field.click()
        p.keyboard.type("-12")
        handle = field.element_handle()
        status, answer = agent_client.ask(s.url, "POST", "/live/add", {"track": "master", "uri": MDA_DELAY, "name": "bus_delay"})
        assert status == 200 and answer["ok"], answer
        expect(p.locator(".desk-undo")).to_have_attribute("title", re.compile("bus_delay"))  # read and drawn
        assert handle.evaluate("(e) => e.isConnected && document.activeElement === e"), "not rebuilt"
        expect(field).to_have_value("-12")
        p.keyboard.press("Enter")
        until(lambda: abs(gain(s) - 108 / 144) < 1e-6)
        expect(field).to_have_value("−12.0")
        page.close()


def test_a_half_typed_level_is_kept_through_a_poll_a_channel_added_and_given_back_when_its_strip_is_rebuilt(browser):
    """The old rack's test_a_half_typed_volume_is_given_back_when_the_strips_must_be_rebuilt,
    on the desk. A channel more is a strip more, the others kept as they
    are; a strip is built again only when its send is another (as a restart
    into an edited file can make it): the field typed in gets its focus and
    its text back there, still to commit."""
    with Served() as s:
        page = sized(browser, s, LAPTOP, edit=True)
        p = page.page
        field = level(p, "vocal")
        field.click()
        p.keyboard.type("-9")
        handle = field.element_handle()
        p.wait_for_timeout(1500)  # a poll or more
        s.rig.add_track("keys")
        s.push()  # as the agent pushes the restart that brings it
        expect(p.locator('.desk-strip[data-channel="keys"]')).to_be_attached()
        assert handle.evaluate("(e) => e.isConnected && document.activeElement === e"), "kept, with the focus"
        expect(field).to_have_value("-9")
        # The send renamed under it: the strip is built again.
        with s.rig.lock:
            s.rig.chains["vocal"] = [x if x != "vocal_send" else "vocal_send2" for x in s.rig.chains["vocal"]]
            for table in (s.rig.info, s.rig.bypassed, s.rig.classes):
                table["vocal_send2"] = table.pop("vocal_send")
        s.push()
        until(lambda: handle.evaluate("(e) => !e.isConnected"))
        field = level(p, "vocal")
        expect(field).to_have_value("-9")
        expect(field).to_be_focused()
        p.locator("body").click(position={"x": 5, "y": 5})  # leaving commits what was typed
        until(lambda: abs(gain(s, "vocal_send2") - 111 / 144) < 1e-6)
        page.close()


def test_a_level_typed_in_play_is_held_said_on_the_line_and_sends_nothing(browser):
    with Served() as s:
        page = sized(browser, s, LAPTOP)
        p = page.page
        before = gain(s)
        field = level(p, "vocal")
        field.click()
        p.keyboard.type("-20")
        p.keyboard.press("Enter")
        expect(p.locator(".desk-msg-text")).to_have_text("Edit first")
        expect(field).to_have_class(re.compile(r"\bbad\b"))
        p.keyboard.press("Escape")
        expect(field).to_have_value("−6.0")
        p.wait_for_timeout(500)
        assert gain(s) == before
        page.close()


MIX_PARTS = {"Mix plate": ".desk-mix", "mix frame": ".desk-mix-frame",
             **{f"{c} {part}": f'.desk-strip[data-channel="{c}"] {sel}' for c in ("board", "vocal")
                for part, sel in (("name", ".desk-strip-name"), ("fader", ".desk-fader"), ("level", ".desk-strip-db"),
                                  ("More", ".desk-strip-more"))}}


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.usefixtures("desk_skin")
def test_nothing_moves_as_a_level_is_typed_into_a_strip(browser, size):
    """A level half typed into vocal's field (and let go with Escape), a
    level typed and entered (and put back), and one refused, on both sizes."""
    with Served() as s:
        page = sized(browser, s, size, edit=True)
        p = page.page

        def half(p):
            level(p, "vocal").click()
            p.keyboard.type("-1")
            expect(level(p, "vocal")).to_have_value("-1")

        def let_go(p):
            p.keyboard.press("Escape")
            expect(level(p, "vocal")).to_have_value("−6.0")

        def entered(p):
            level(p, "vocal").click()
            p.keyboard.type("-12")
            p.keyboard.press("Enter")
            expect(level(p, "vocal")).to_have_value("−12.0")
            p.keyboard.press("Escape")

        def put_back(p):
            level(p, "vocal").click()
            p.keyboard.type("-6")
            p.keyboard.press("Enter")
            expect(level(p, "vocal")).to_have_value("−6.0")
            p.keyboard.press("Escape")

        def refused(p):
            level(p, "vocal").click()
            p.keyboard.type("loud")
            p.keyboard.press("Enter")
            expect(level(p, "vocal")).to_have_class(re.compile(r"\bbad\b"))

        hold(p, size, MIX_PARTS, {"a level half typed": (half, let_go), "a level entered": (entered, put_back),
                                  "a level refused": (refused, let_go)})
        no_sideways(p)
        page.close()


# --------------------------------------------------------------------------- #
# MONOMARK: a mono mark on a mono unit
# --------------------------------------------------------------------------- #

def test_a_units_mono_mark_says_what_the_old_badge_said(blank):
    got = rigjs(blank, """
      const units = [{name: 'verb', mono: false, width: 'stereo'}, {name: 'overdrive', mono: true, width: 'mono'},
                     {name: 'delay', mono: false, width: 'stereo'}];
      return [R.deskMono(R.monoNote(units, 1)), R.deskMono(R.monoNote(units.slice(1), 0)), R.deskMono(R.monoNote(units, 2)),
              R.deskMono(null)];""")
    assert got[0] == {"shown": True, "label": "Mono", "warn": True, "title": "Mono, after verb: this collapses its stereo width"}
    assert got[1] == {"shown": True, "label": "Mono", "warn": False,
                      "title": "Mono: processes the left side and its output is copied to both"}
    assert got[2] == got[3] == {"shown": False, "label": "Mono", "warn": False, "title": ""}


def mono_rig(s, verb=True):
    """The stand-in board with the compiler's copy to stereo after the
    overdrive, and a stereo reverb first where asked: test_ui_knobs.py's
    `copies_rig`, the old screens' own."""
    from sushi_rig.stereo import COPY_UID

    rig = s.rig
    rig.chains["board"] = [*(["verb"] if verb else []), "overdrive", "overdrive_to_stereo", "octave", "delay", "board_send"]
    for name, plugin in (("verb", {"uri": MVERB, "uid": None, "type": "lv2"}),
                         ("overdrive_to_stereo", {"uri": None, "uid": COPY_UID, "type": "internal"})):
        rig.info[name], rig.bypassed[name], rig.classes[name] = {}, False, plugin


MVERB = "http://distrho.sf.net/plugins/MVerb"


def mono(p, name):
    return p.locator(f'.desk-unit[data-unit="{name}"] .desk-unit-mono')


@pytest.mark.parametrize("size", SIZES)
def test_a_copy_given_a_null_role_is_nowhere_and_its_plugin_is_marked_mono(browser, size):
    """The old screens' test of the same name, on the desk: /live/plugins made
    to say the copy is a plain plugin is still known by its suffix, drawn
    nowhere, and its plugin is marked, a warning since a stereo reverb comes first."""
    import json

    with Served() as s:
        mono_rig(s)
        page = sized(browser, s, size)
        p = page.page

        def null_role(route):
            response = route.fetch()
            body = response.json()
            body["processors"]["overdrive_to_stereo"].update(role=None, uid=None)
            route.fulfill(response=response, body=json.dumps(body))

        p.route("**/live/plugins", null_role)
        p.reload()
        expect(p.locator('.desk-unit[data-unit="verb"]')).to_have_count(1)
        expect(p.locator('.desk-unit[data-unit="overdrive_to_stereo"]')).to_have_count(0)
        assert "overdrive_to_stereo" not in p.locator(".desk-rack").inner_text()
        badge = mono(p, "overdrive")
        expect(badge).to_be_visible()
        expect(badge).to_have_text("Mono")
        expect(badge).to_have_attribute("title", "Mono, after verb: this collapses its stereo width")
        expect(badge).to_have_class(re.compile(r"\bmono-warn\b"))
        expect(mono(p, "verb")).to_be_hidden()
        expect(mono(p, "delay")).to_be_hidden()
        # Whole, inside its unit, beside the name's line, never over a dial.
        assert not badge.evaluate("(e) => e.scrollWidth > e.clientWidth")
        u, b, dials = p.evaluate("""() => ['', ' .desk-unit-mono', ' .desk-dials'].map((x) => {
            const r = document.querySelector('.desk-unit[data-unit="overdrive"]' + x).getBoundingClientRect();
            return {x: r.x, y: r.y, width: r.width, height: r.height}; })""")
        assert u["x"] <= b["x"] and b["x"] + b["width"] <= u["x"] + u["width"] and u["y"] <= b["y"]
        assert b["y"] + b["height"] <= u["y"] + u["height"]
        assert b["x"] + b["width"] <= dials["x"] or b["y"] + b["height"] <= dials["y"], "never over a dial"
        assert b["height"] <= 16
        no_sideways(p)
        p.unroute_all(behavior="wait")
        page.close()


def test_a_mono_plugin_with_nothing_stereo_before_it_is_marked_mono_quietly(browser):
    with Served() as s:
        mono_rig(s, verb=False)
        page = sized(browser, s, LAPTOP)
        p = page.page
        badge = mono(p, "overdrive")
        expect(badge).to_be_visible()
        expect(badge).to_have_attribute("title", "Mono: processes the left side and its output is copied to both")
        expect(badge).not_to_have_class(re.compile(r"\bmono-warn\b"))
        page.close()


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.usefixtures("desk_skin")
def test_nothing_moves_as_a_mono_mark_comes_and_goes(browser, size):
    """The stereo reverb moved from before the mono overdrive to after it
    (its mark from a warning to quiet) and back, the overdrive off, and
    Play and Edit; the mark, the name and the units held."""
    with Served() as s:
        mono_rig(s)
        page = sized(browser, s, size)
        p = page.page
        expect(mono(p, "overdrive")).to_have_class(re.compile(r"\bmono-warn\b"))

        def moved(where):
            def go(p):
                with s.rig.lock:
                    chain = [x for x in s.rig.chains["board"] if x != "verb"]
                    chain.insert(0 if where == "first" else chain.index("delay"), "verb")
                    s.rig.chains["board"] = chain
                s.push()  # as the agent pushes the restart that moves it
            return go

        def after(p):
            moved("after")(p)
            expect(mono(p, "overdrive")).not_to_have_class(re.compile(r"\bmono-warn\b"))

        def before(p):
            moved("first")(p)
            expect(mono(p, "overdrive")).to_have_class(re.compile(r"\bmono-warn\b"))

        def off(p):
            agent_client.ask(s.url, "POST", "/live/bypass", {"processor": "overdrive", "bypassed": True})
            expect(p.locator('.desk-unit[data-unit="overdrive"]')).to_have_attribute("data-on", "false")

        def on(p):
            agent_client.ask(s.url, "POST", "/live/bypass", {"processor": "overdrive", "bypassed": False})
            expect(p.locator('.desk-unit[data-unit="overdrive"]')).to_have_attribute("data-on", "true")

        slot = 1  # the overdrive's place, after the reverb, in each state measured but the reverb's move
        parts = {f"place {i}": f'.desk-unit[data-slot="{i}"]' for i in range(4)}
        mark = {"mono mark": f'.desk-unit[data-slot="{slot}"] .desk-unit-mono',
                "name": f'.desk-unit[data-slot="{slot}"] .desk-unit-name',
                "dials": f'.desk-unit[data-slot="{slot}"] .desk-dials'}
        hold(p, size, {**parts, **mark}, {"the overdrive off": (off, on), **modes()})
        # The reverb moved after it: every unit's mark place where it was.
        marks = {f"mark {i}": f'.desk-unit[data-slot="{i}"] .desk-unit-sub' for i in range(4)}
        hold(p, size, {**parts, **marks}, {"the reverb after it": (after, before)})
        page.close()


# --------------------------------------------------------------------------- #
# PLUGNAME: the plugin's own name under the unit's
# --------------------------------------------------------------------------- #

def test_a_units_plugin_name_is_the_librarys_else_the_profiles_else_the_uris(blank):
    got = rigjs(blank, """
      const uri = 'http://drobilla.net/plugins/mda/Delay';
      const names = {[uri]: 'MDA Delay'};
      return [R.deskPluginName({uri}, names), R.deskPluginName({uri, profile: {name: 'Delay (profile)'}}, null),
              R.deskPluginName({uri}, {}), R.deskPluginName({uri: null}, names), R.deskPluginName({uri, profile: {name: 'P'}}, names)];""")
    uri = "http://drobilla.net/plugins/mda/Delay"
    assert got[0] == {"text": "MDA Delay", "title": f"MDA Delay\n{uri}"}
    assert got[1]["text"] == "Delay (profile)"
    assert got[2]["text"] == "Delay"
    assert got[3] == {"text": "Not known", "title": "Sushi did not say which plugin this is."}
    assert got[4]["text"] == "MDA Delay", "the library's first"


def held(p, pattern):
    """Requests for `pattern` held unanswered until the returned function
    lets them go (and every later one through)."""
    waiting, on = [], {"hold": True}

    def keep(route):
        if on["hold"]:
            waiting.append(route)
        else:
            route.continue_()

    p.route(pattern, keep)

    def release():
        on["hold"] = False
        for route in waiting:
            route.continue_()

    return release


@pytest.mark.parametrize("size", SIZES)
def test_the_plugins_names_arriving_late_change_a_units_text_and_nothing_else(browser, size):
    """The old rack's test of the same name, on the desk: the library answers
    after the rack is drawn, and the delay's plugin name is written in place,
    its unit and dials not rebuilt, nothing moved."""
    with Served(library=fixture_library) as s:
        page = sized(browser, s, size)
        p = page.page
        release = held(p, "**/library")
        p.reload()
        unit = p.locator('.desk-unit[data-unit="delay"]')
        name = unit.locator(".desk-unit-plugin")
        expect(unit.locator(".desk-dial")).to_have_count(3)
        expect(name).not_to_have_text("")
        before = name.inner_text()
        dial = unit.locator(".desk-dial").first.element_handle()
        boxes = p.evaluate("""() => [...document.querySelectorAll('.desk-unit[data-slot] .desk-unit-label, .desk-unit[data-slot] .desk-dials')]
            .map((e) => { const r = e.getBoundingClientRect(); return [r.x, r.y + scrollY, r.width, r.height]; })""")
        release()
        expect(name).not_to_have_text(before, timeout=5000)
        expect(name).to_have_attribute("title", re.compile(r"\nhttp"))
        assert dial.evaluate("(e) => e.isConnected"), "the unit was not rebuilt for its text"
        assert p.evaluate("""() => [...document.querySelectorAll('.desk-unit[data-slot] .desk-unit-label, .desk-unit[data-slot] .desk-dials')]
            .map((e) => { const r = e.getBoundingClientRect(); return [r.x, r.y + scrollY, r.width, r.height]; })""") == boxes
        # Under the unit's name, inside its label, cut where long, never over the dials.
        got = name.evaluate("""(e) => { const n = e.closest('.desk-unit').querySelector('.desk-unit-name').getBoundingClientRect();
            const r = e.getBoundingClientRect(); const d = e.closest('.desk-unit').querySelector('.desk-dials').getBoundingClientRect();
            return {below: r.top >= n.bottom - 0.5, beside: Math.abs(r.top - n.top) < 8 && r.left >= n.right - 0.5,
                    clear: r.right <= d.left + 0.5 || r.bottom <= d.top + 0.5,
                    overflow: getComputedStyle(e).textOverflow}; }""")
        assert got["below"] or got["beside"], got
        assert got["clear"] and got["overflow"] == "ellipsis", got
        no_sideways(p)
        p.unroute_all(behavior="wait")
        page.close()


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.usefixtures("desk_skin")
def test_nothing_moves_as_the_plugins_names_come(browser, size):
    """The library held and let go (the names written in), a plugin off, and
    Play and Edit: the labels and the units where they were."""
    with Served(library=fixture_library) as s:
        page = sized(browser, s, size)
        p = page.page
        release = held(p, "**/library")
        p.reload()
        expect(p.locator('.desk-unit[data-unit="delay"] .desk-dial')).to_have_count(3)
        shown = p.locator('.desk-unit[data-unit="delay"] .desk-unit-plugin')
        before = shown.inner_text()

        def names_come(p):
            release()
            expect(shown).not_to_have_text(before, timeout=5000)

        def off(p):
            agent_client.ask(s.url, "POST", "/live/bypass", {"processor": "delay", "bypassed": True})
            expect(p.locator('.desk-unit[data-unit="delay"]')).to_have_attribute("data-on", "false")

        def on(p):
            agent_client.ask(s.url, "POST", "/live/bypass", {"processor": "delay", "bypassed": False})
            expect(p.locator('.desk-unit[data-unit="delay"]')).to_have_attribute("data-on", "true")

        parts = {f"{part} {i}": f'.desk-unit[data-slot="{i}"] {sel}' for i in range(3)
                 for part, sel in (("name", ".desk-unit-name"), ("plugin", ".desk-unit-plugin"), ("dials", ".desk-dials"))}
        hold(p, size, parts, {"the names come": names_come, "a plugin off": (off, on), **modes()})
        p.unroute_all(behavior="wait")
        page.close()


# --------------------------------------------------------------------------- #
# STRIPTAB: a strip opens its chain's tab, the open tab's strip marked
# --------------------------------------------------------------------------- #

def test_a_strip_opens_its_chains_tab_and_says_so_and_the_open_ones_is_current(blank):
    got = rigjs(blank, """
      return [R.deskStripTab('board', arg, 'board'), R.deskStripTab('vocal', arg, 'board'),
              R.deskStripTab('master', arg, 'board'), R.deskStripTab('gone', arg, 'board'), R.deskStripTab('board', null, null)];""",
                TABS)
    assert got[0] == {"tab": "board", "current": True, "title": "board\nIts chain is open in the rack."}
    assert got[1] == {"tab": "vocal", "current": False, "title": "vocal\nPress to open its chain in the rack."}
    assert got[2] == {"tab": None, "current": False, "title": "master"}, "the master is the Master plate, no strip"
    assert got[3] == {"tab": None, "current": False, "title": "gone"}
    assert got[4] == {"tab": None, "current": False, "title": "board"}


def strip(p, name):
    return p.locator(f'.desk-strip[data-channel="{name}"]')


def is_open(p, name):
    expect(tab(p, name)).to_have_attribute("aria-selected", "true")


@pytest.mark.parametrize("size", SIZES)
def test_a_strip_opens_its_tab_and_the_open_tabs_strip_is_marked(browser, size):
    """The old rack's test of the same name, on the desk: a press on the
    vocal's strip opens its chain; the open tab's strip is marked, one at a
    time, and a tab chosen marks its strip the same way. The fader is the
    volume and nothing else: pressed, dragged and let go over the strip, or
    moved by its keys, the tab stays; nor does a press on the level."""
    with Served() as s:
        page = sized(browser, s, size, edit=True)
        p = page.page
        marked = p.locator(".desk-strip.chain-open")
        expect(marked).to_have_count(1)
        expect(marked).to_have_attribute("data-channel", "board")
        expect(strip(p, "board")).to_have_attribute("aria-current", "true")
        expect(strip(p, "vocal").locator(".desk-strip-name")).to_have_attribute(
            "title", "vocal\nPress to open its chain in the rack.")
        strip(p, "vocal").locator(".desk-strip-name").click()
        is_open(p, "vocal")
        expect(p.locator('.desk-unit[data-unit="vocal_delay"]')).to_be_visible()
        expect(marked).to_have_count(1)
        expect(marked).to_have_attribute("data-channel", "vocal")
        assert strip(p, "board").get_attribute("aria-current") is None
        expect(strip(p, "vocal").locator(".desk-strip-name")).to_have_attribute(
            "title", "vocal\nIts chain is open in the rack.")
        # The board's fader moves the board's level, and leaves the vocal's chain open.
        board = strip(p, "board").locator(".desk-fader")
        was = gain(s, "board_send")
        board.focus()
        p.keyboard.press("ArrowDown")
        until(lambda: gain(s, "board_send") != was)
        board.click()
        p.wait_for_timeout(300)
        is_open(p, "vocal")
        cap = strip(p, "board").locator(".desk-fader-cap").bounding_box()
        name = strip(p, "board").locator(".desk-strip-name").bounding_box()
        was = gain(s, "board_send")
        p.mouse.move(cap["x"] + cap["width"] / 2, cap["y"] + cap["height"] / 2)
        p.mouse.down()
        p.mouse.move(cap["x"] + cap["width"] / 2, cap["y"] + 60, steps=5)
        p.mouse.move(name["x"] + name["width"] / 2, name["y"] + name["height"] / 2, steps=5)
        p.mouse.up()
        until(lambda: gain(s, "board_send") != was)
        p.wait_for_timeout(300)
        is_open(p, "vocal")
        expect(marked).to_have_attribute("data-channel", "vocal")
        strip(p, "board").locator(".desk-strip-db").click()
        expect(strip(p, "board").locator(".desk-strip-db")).to_be_focused()
        p.wait_for_timeout(300)
        is_open(p, "vocal")
        p.keyboard.press("Escape")
        # A press on the strip itself, off its name and its controls, opens it too.
        strip(p, "board").locator(".desk-strip-fader").click(position={"x": 2, "y": 10})
        is_open(p, "board")
        expect(marked).to_have_attribute("data-channel", "board")
        # The tabs mark the strips the same way; the master's tab marks none.
        tab(p, "vocal").click()
        expect(marked).to_have_attribute("data-channel", "vocal")
        tab(p, "master").click()
        expect(marked).to_have_count(0)
        no_sideways(p)
        page.close()


@pytest.mark.parametrize("size", SIZES)
def test_in_play_a_strip_still_opens_its_tab_and_its_held_fader_does_not(browser, size):
    """Play holds the fader ("Edit first"), not what is shown: a press on
    the fader says so and opens nothing; one on the strip's name opens its
    chain, as a tab does in Play."""
    with Served() as s:
        page = sized(browser, s, size)
        p = page.page
        expect(p.locator(".desk-play")).to_have_class(re.compile(r"\blit\b"))
        strip(p, "vocal").locator(".desk-fader").click(force=True)
        expect(p.locator(".desk-msg-text")).to_have_text(re.compile("Edit first"))
        p.wait_for_timeout(300)
        is_open(p, "board")
        strip(p, "vocal").locator(".desk-strip-name").click()
        is_open(p, "vocal")
        expect(p.locator(".desk-strip.chain-open")).to_have_attribute("data-channel", "vocal")
        page.close()


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.usefixtures("desk_skin")
def test_nothing_moves_as_a_strip_opens_its_chain(browser, size):
    """The vocal's chain opened by its strip and the board's again; the
    master's by its tab (no strip marked); Play and Edit: the strips, their
    names and faders, and the tabs where they were. From Play, where a strip
    opens its chain as well."""
    with Served() as s:
        page = sized(browser, s, size)
        p = page.page

        def by_strip(name):
            def go(p):
                strip(p, name).locator(".desk-strip-name").click()
                expect(p.locator(".desk-strip.chain-open")).to_have_attribute("data-channel", name)
            return go

        def master(p):
            tab(p, "master").click()
            expect(p.locator(".desk-strip.chain-open")).to_have_count(0)

        parts = {f"{part} {name}": f'.desk-strip[data-channel="{name}"] {sel}' for name in ("board", "vocal")
                 for part, sel in (("name", ".desk-strip-name"), ("fader", ".desk-fader"), ("level", ".desk-strip-db"),
                                   ("More", ".desk-strip-more"))}
        parts.update({f"tab {name}": f'.desk-rack .desk-tab[data-tab="{name}"]' for name in ("board", "vocal", "master")})
        hold(p, size, parts, {"the vocal's strip pressed": (by_strip("vocal"), by_strip("board")),
                              "the master's tab": (master, by_strip("board")), **modes()})
        page.close()


# --------------------------------------------------------------------------- #
# SETLISTDRAG: the rig chosen dragged by Add into a gap among the songs
# --------------------------------------------------------------------------- #

def test_the_gap_a_carried_rig_lands_in_is_the_nearest_between_two_songs(blank):
    got = rigjs(blank, """
      const gap = (y, n = 3) => R.deskSongGap(y, 100, 52, 44, n);
      return {at: [gap(50), gap(100), gap(121), gap(123), gap(148), gap(173), gap(175), gap(300), gap(500)],
              none: [R.deskSongGap(120, 100, 52, 44, 0), R.deskSongGap(null, 100, 52, 44, 3), R.deskSongGap(120, 100, 0, 44, 3)],
              says: R.deskSongGapSays(1, 'fuzz-lead', 'friday'), first: R.deskSongGapSays(0, 'clean', 'friday')};""")
    # Song k spans 100 + 52k to 144 + 52k, its middle 122 + 52k.
    assert got["at"] == [0, 0, 0, 1, 1, 1, 2, 3, 3]
    assert got["none"] == [0, 0, 0]
    assert got["says"] == {"label": "2 fuzz-lead", "title": "Let go to add fuzz-lead to friday as song 2. Undo takes it out."}
    assert got["first"]["label"] == "1 clean"


from test_ui_desk_library import checked_out, songs_of  # noqa: E402


def lib(p, id_):
    return p.locator(f'#desk-panel [data-key="{id_}"]')


def set_open(p, edit=True):
    """The Setlists tab open from the Song plate, friday's three songs shown,
    fuzz-lead chosen to add."""
    p.locator('[data-opener="song"]').click()
    expect(p.locator('.desk-panel-tab[data-tab="setlists"]')).to_have_attribute("aria-selected", "true")
    expect(p.locator("#desk-panel .desk-lib-song .desk-lib-name")).to_have_text(["Opener", "clean", "electric-delay"])
    p.locator('#desk-panel select[name="desk-song-rig"]').select_option("fuzz-lead")
    expect(lib(p, "s:add")).not_to_have_attribute("aria-disabled", "true") if edit else None


def songs(p):
    return p.locator("#desk-panel .desk-lib-song")


def gap_line(p):
    return p.locator("#desk-panel .desk-song-gap")


def between(p, n):
    """A point in the space above song `n` (0-based; `n` the count: below
    the last), a third across."""
    rows = songs(p)
    if n < rows.count():
        b = rows.nth(n).bounding_box()
        return b["x"] + b["width"] / 3, b["y"] - 3
    b = rows.nth(n - 1).bounding_box()
    return b["x"] + b["width"] / 3, b["y"] + b["height"] + 3


def carried(p, to, steps=12):
    """Add pressed, moved past the drag's start and on to `to`, held there."""
    b = lib(p, "s:add").bounding_box()
    x, y = b["x"] + b["width"] / 2, b["y"] + b["height"] / 2
    p.mouse.move(x, y)
    p.mouse.down()
    p.mouse.move(x, y - 10, steps=2)
    p.mouse.move(*to, steps=steps)


@pytest.mark.parametrize("size", SIZES)
def test_a_rig_carried_by_add_lands_in_the_gap_and_undo_takes_it_out(browser, size):
    """The old drawer's test_a_rig_dragged_from_the_library_lands_in_the_gap_
    and_undo_takes_it_out, on the desk: the gap between songs 1 and 2 says
    "2 fuzz-lead" while it is held there, and let go there the rig is song 2,
    one Undo step. Below the last song, it is the last."""
    with Served(save=True) as s:
        checked_out(s)
        page = sized(browser, s, size, edit=True)
        p = page.page
        set_open(p)
        expect(lib(p, "s:add")).to_have_attribute("title", re.compile(r"or drag it into a gap among the songs"))
        expect(gap_line(p)).to_be_hidden()
        carried(p, between(p, 1))
        expect(gap_line(p)).to_be_visible()
        expect(gap_line(p)).to_have_text("2 fuzz-lead")
        expect(lib(p, "s:add")).to_have_class(re.compile(r"\blifted\b"))
        # Drawn in the space between songs 1 and 2, over them.
        g, one, two = gap_line(p).bounding_box(), songs(p).nth(0).bounding_box(), songs(p).nth(1).bounding_box()
        middle = g["y"] + g["height"] / 2
        assert one["y"] + one["height"] <= middle + 0.5 and middle <= two["y"] + 0.5, (g, one, two)
        p.mouse.up()
        until(lambda: songs_of(s) == ["electric_board", "fuzz-lead", "clean", "electric-delay"])
        expect(songs(p).locator(".desk-lib-name")).to_have_text(["Opener", "fuzz-lead", "clean", "electric-delay"])
        expect(gap_line(p)).to_be_hidden()
        expect(lib(p, "s:add")).not_to_have_class(re.compile(r"\blifted\b"))
        expect(p.locator(".desk-undo")).to_have_attribute("title", "Undo songs of friday")
        p.locator(".desk-undo").click()
        until(lambda: songs_of(s) == ["electric_board", "clean", "electric-delay"])
        expect(songs(p).locator(".desk-lib-name")).to_have_text(["Opener", "clean", "electric-delay"])
        # Below the last song: the last.
        p.locator('#desk-panel select[name="desk-song-rig"]').select_option("fuzz-lead")
        carried(p, between(p, 3))
        expect(gap_line(p)).to_have_text("4 fuzz-lead")
        p.mouse.up()
        until(lambda: songs_of(s) == ["electric_board", "clean", "electric-delay", "fuzz-lead"])
        no_sideways(p)
        page.close()


@pytest.mark.parametrize("size", SIZES)
def test_a_carried_rig_let_go_away_from_the_songs_or_escaped_adds_nothing_and_a_press_is_add(browser, size):
    """The old drawer's test_a_drag_let_go_away_from_the_setlist_adds_nothing,
    on the desk; Escape lets it go too; and a press of Add unmoved is Add, at
    the place chosen (the end)."""
    with Served(save=True) as s:
        checked_out(s)
        page = sized(browser, s, size, edit=True)
        p = page.page
        set_open(p)
        carried(p, between(p, 1))
        expect(gap_line(p)).to_have_text("2 fuzz-lead")
        b = lib(p, "s:add").bounding_box()
        p.mouse.move(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2, steps=8)
        expect(gap_line(p)).to_be_hidden()
        p.mouse.up()
        carried(p, between(p, 1))
        expect(gap_line(p)).to_be_visible()
        p.keyboard.press("Escape")
        expect(gap_line(p)).to_be_hidden()
        p.mouse.up()
        p.wait_for_timeout(300)
        assert songs_of(s) == ["electric_board", "clean", "electric-delay"]
        expect(songs(p)).to_have_count(3)
        lib(p, "s:add").click()
        until(lambda: songs_of(s) == ["electric_board", "clean", "electric-delay", "fuzz-lead"])
        page.close()


@pytest.mark.parametrize("size", SIZES)
def test_in_play_add_carries_nothing(browser, size):
    """Play holds Add, and so its drag: carried to a gap, no gap is drawn,
    nothing is added; a press says "Edit first"."""
    with Served(save=True) as s:
        checked_out(s)
        page = sized(browser, s, size)
        p = page.page
        set_open(p, edit=False)
        carried(p, between(p, 1))
        p.wait_for_timeout(200)
        expect(gap_line(p)).to_be_hidden()
        p.mouse.up()
        p.wait_for_timeout(300)
        assert songs_of(s) == ["electric_board", "clean", "electric-delay"]
        lib(p, "s:add").click(force=True)
        expect(p.locator(".desk-msg-text")).to_have_text(re.compile("Edit first"))
        assert songs_of(s) == ["electric_board", "clean", "electric-delay"]
        page.close()


from test_ui_desk_phone import TOUCH, Finger  # noqa: E402


@pytest.mark.parametrize("size", TOUCH)
def test_on_a_phone_a_swipe_from_add_scrolls_and_a_hold_carries_the_rig(browser, size):
    """A finger on Add: a swipe scrolls the panel and adds nothing; held
    still a moment first, it carries the rig, and let go in a gap adds it
    there."""
    with Served(save=True) as s:
        checked_out(s)
        page = phone_page(browser, s, size, edit=True)
        p = page.page
        set_open(p)
        finger = Finger(p)
        add = lib(p, "s:add")
        add.evaluate("e => e.scrollIntoView({block: 'center'})")
        p.wait_for_timeout(200)
        frame = p.locator("#desk-panel .desk-panel-scroll")
        b = add.bounding_box()
        x, y = b["x"] + b["width"] / 2, b["y"] + b["height"] / 2
        top = frame.evaluate("e => e.scrollTop")
        finger.swipe(x, y, 0, 120)
        assert frame.evaluate("e => e.scrollTop") < top or top == 0
        p.wait_for_timeout(300)
        assert songs_of(s) == ["electric_board", "clean", "electric-delay"]
        add.evaluate("e => e.scrollIntoView({block: 'end'})")
        p.wait_for_timeout(200)
        b = add.bounding_box()
        x, y = b["x"] + b["width"] / 2, b["y"] + b["height"] / 2
        tx, ty = between(p, 1)
        finger.send("touchStart", x, y)
        p.wait_for_timeout(500)
        for i in range(1, 13):
            finger.send("touchMove", x + (tx - x) * i / 12, y + (ty - y) * i / 12)
        expect(gap_line(p)).to_have_text("2 fuzz-lead")
        finger.send("touchEnd")
        until(lambda: songs_of(s) == ["electric_board", "fuzz-lead", "clean", "electric-delay"])
        page.close()


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.usefixtures("desk_skin")
def test_nothing_moves_as_a_rig_is_carried_into_the_songs(browser, size):
    """The rig held over the gap between songs 1 and 2, and below the last,
    and let go away: the songs, their keys, Add's row and the tabs where
    they were, the gap drawn over them."""
    with Served(save=True) as s:
        checked_out(s)
        page = sized(browser, s, size, edit=True)
        p = page.page
        set_open(p)

        def over(n):
            def go(p):
                carried(p, between(p, n))
                expect(gap_line(p)).to_have_text(f"{n + 1} fuzz-lead")
            return go

        def away(p):
            b = lib(p, "s:add").bounding_box()
            p.mouse.move(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2, steps=6)
            p.mouse.up()
            expect(gap_line(p)).to_be_hidden()
            expect(lib(p, "s:add")).not_to_have_class(re.compile(r"\blifted\b"))

        parts = {f"{what} {i}": f'#desk-panel .desk-lib-song:nth-child({i + 1}) {sel}' for i in range(3)
                 for what, sel in (("name", ".desk-lib-name"), ("Go", ".desk-lib-go"), ("Remove", ".desk-lib-mid"))}
        parts.update({"setlist": '#desk-panel select[name="desk-setlist"]', "rig": '#desk-panel select[name="desk-song-rig"]',
                      "place": '#desk-panel select[name="desk-song-place"]', "Add": '#desk-panel [data-key="s:add"]',
                      "New": '#desk-panel [data-key="s:create"]', "Setlists tab": '.desk-panel-tab[data-tab="setlists"]'})
        hold(p, size, parts, {"held over the gap after song 1": (over(1), away), "held below the last song": (over(3), away)})
        assert songs_of(s) == ["electric_board", "clean", "electric-delay"]
        page.close()


from test_ui_desk_messages import VOLUME_MAP  # noqa: E402
from ui_fake import RIG_FILE  # noqa: E402


@pytest.mark.parametrize("size", SIZES)
def test_a_driven_fader_says_so_and_neither_it_its_level_nor_the_wheel_opens_its_tab(browser, size):
    """The vocal's volume on fbv's pedal, the board's chain open, in Edit: a
    press on the vocal's fader, a drag of its cap and a wheel over it each
    say "Pedal sets it" and leave the board's tab open; a press on its level
    and a level typed there say so too; nothing is sent. A press on its name
    then opens the vocal's chain."""
    with Served(save=True, pedals=True, rig_file=RIG_FILE + VOLUME_MAP) as s:
        page = sized(browser, s, size, edit=True)
        p = page.page
        line = p.locator(".desk-msg-text")
        vocal = strip(p, "vocal")
        f = vocal.locator(".desk-fader")
        expect(f).to_have_attribute("title", re.compile("Driven by fbv's pedal"))
        was = gain(s)
        f.evaluate("e => e.scrollIntoView({block: 'center'})")
        f.click(force=True)
        expect(line).to_have_text("Pedal sets it")
        is_open(p, "board")
        cap = vocal.locator(".desk-fader-cap").bounding_box()
        name = vocal.locator(".desk-strip-name").bounding_box()
        p.mouse.move(cap["x"] + cap["width"] / 2, cap["y"] + cap["height"] / 2)
        p.mouse.down()
        p.mouse.move(cap["x"] + cap["width"] / 2, cap["y"] + 60, steps=5)
        p.mouse.move(name["x"] + name["width"] / 2, name["y"] + name["height"] / 2, steps=5)
        p.mouse.up()
        p.wait_for_timeout(300)
        is_open(p, "board")
        b = f.bounding_box()
        p.mouse.move(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2)
        p.wait_for_timeout(500)
        # The wheel is the fader's (it says why it does not turn), not the page's.
        p.evaluate("() => { window.wheelTaken = null; addEventListener('wheel', (e) => { window.wheelTaken = e.defaultPrevented; }); }")
        p.mouse.wheel(0, -200)
        p.wait_for_function("() => window.wheelTaken !== null")
        assert p.evaluate("window.wheelTaken") is True
        expect(line).to_have_text("Pedal sets it")
        p.wait_for_timeout(300)
        is_open(p, "board")
        level = vocal.locator(".desk-strip-db")
        level.click()
        p.wait_for_timeout(300)
        is_open(p, "board")
        level.fill("-12")
        level.press("Enter")
        expect(line).to_have_text("Pedal sets it")
        is_open(p, "board")
        assert gain(s) == was, "nothing sent"
        vocal.locator(".desk-strip-name").click()
        is_open(p, "vocal")
        page.close()


@pytest.mark.parametrize("size", SIZES)
def test_a_wheel_over_a_held_fader_scrolls_the_page_and_opens_no_tab(browser, size):
    """In Play, a wheel over the vocal's held fader is the page's: it
    scrolls, nothing is said or sent, and the board's chain stays open."""
    with Served() as s:
        page = sized(browser, s, size)
        p = page.page
        # A page with room above the mix to scroll into, at either size.
        p.evaluate("() => { document.body.style.paddingBottom = '1200px'; }")
        f = strip(p, "vocal").locator(".desk-fader")
        f.evaluate("e => e.scrollIntoView({block: 'center'})")
        p.wait_for_timeout(300)
        b = f.bounding_box()
        p.mouse.move(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2)
        p.wait_for_timeout(500)
        said = p.locator(".desk-msg-text").text_content()
        y = p.evaluate("scrollY")
        was = gain(s)
        p.mouse.wheel(0, 200)
        p.wait_for_timeout(500)
        assert p.evaluate("scrollY") > y
        assert p.locator(".desk-msg-text").text_content() == said
        assert gain(s) == was
        is_open(p, "board")
        page.close()


# --------------------------------------------------------------------------- #
# The review of #316: should-fixes and nits, each failing on d7b699c
# --------------------------------------------------------------------------- #

from test_ui_desk_mix import gain_db  # noqa: E402
from test_ui_desk_rest import KEYS_FILE, assign  # noqa: E402


def blur(p):
    p.locator("body").click(position={"x": 5, "y": 5})


# 1. A finger's drag eats no later tap.

@pytest.mark.parametrize("size", TOUCH)
def test_on_a_phone_a_tap_on_add_after_a_finger_drags_a_rig_in_adds(browser, size):
    """A finger's drag sends no click after it, so what ate that click must
    not wait for the next: carried into the gap after song 1, then a tap on
    Add adds the rig again, at the place chosen (the end)."""
    with Served(save=True) as s:
        checked_out(s)
        page = phone_page(browser, s, size, edit=True)
        p = page.page
        set_open(p)
        finger = Finger(p)
        add = lib(p, "s:add")
        add.evaluate("e => e.scrollIntoView({block: 'end'})")
        p.wait_for_timeout(200)
        b = add.bounding_box()
        x, y = b["x"] + b["width"] / 2, b["y"] + b["height"] / 2
        tx, ty = between(p, 1)
        finger.send("touchStart", x, y)
        p.wait_for_timeout(500)
        for i in range(1, 13):
            finger.send("touchMove", x + (tx - x) * i / 12, y + (ty - y) * i / 12)
        finger.send("touchEnd")
        until(lambda: songs_of(s) == ["electric_board", "fuzz-lead", "clean", "electric-delay"])
        expect(songs(p)).to_have_count(4)
        add.evaluate("e => e.scrollIntoView({block: 'center'})")
        p.wait_for_timeout(300)
        b = add.bounding_box()
        finger.send("touchStart", b["x"] + b["width"] / 2, b["y"] + b["height"] / 2)
        p.wait_for_timeout(80)
        finger.send("touchEnd")
        until(lambda: songs_of(s) == ["electric_board", "fuzz-lead", "clean", "electric-delay", "fuzz-lead"])
        page.close()


# 2. The wheel takes the value from a half-typed field, as a press and a key do.

def test_a_half_typed_level_is_committed_before_a_press_a_key_or_the_wheel(blank):
    got = rigjs(blank, "return R.DESK_TYPED_ON_GESTURE;")
    assert got == {"press": "commit", "key": "commit", "wheel": "commit"}


def test_the_wheel_over_a_fader_moves_on_from_a_half_typed_level_and_no_blur_undoes_it(browser):
    """Typed -20 into the vocal's level, not entered; the wheel turned up
    over its fader: -20 is committed first and the wheel moves on from it,
    and leaving the field after sends nothing over the wheel. On d7b699c the
    wheel sent -5.5 from -6, and the blur then sent -20 over it."""
    with Served() as s:
        page = sized(browser, s, LAPTOP, edit=True)
        p = page.page
        field = level(p, "vocal")
        field.click()
        p.keyboard.type("-20")
        f = strip(p, "vocal").locator(".desk-fader")
        b = f.bounding_box()
        p.mouse.move(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2)
        p.wait_for_timeout(500)  # rested on it: the wheel is the fader's
        p.mouse.wheel(0, -100)
        until(lambda: -20 < gain_db(s, "vocal_send") < -15)
        turned = gain_db(s, "vocal_send")
        blur(p)
        p.wait_for_timeout(800)
        assert gain_db(s, "vocal_send") == pytest.approx(turned, abs=1e-4)
        expect(field).not_to_have_value("-20")
        page.close()


# 3. A half-typed level never crosses a change of rig.

def test_a_typed_level_is_kept_only_on_its_run_and_given_back_only_there_and_then(blank):
    got = rigjs(blank, """
      const g = {channel: 'vocal', run: 'a', until: 100};
      const at = (o) => R.deskGiveBack(g, {now: 50, run: 'a', idle: true, onField: false, has: true, ...o});
      return {kept: [R.deskTypedKept('a', 'a'), R.deskTypedKept('a', 'b'), R.deskTypedKept(null, 'a')],
              ms: R.DESK_GIVE_BACK_MS,
              give: [at({}), at({has: false}), at({now: 101}), at({run: 'b'}), at({idle: false}), at({idle: false, onField: true}),
                     R.deskGiveBack(null, {now: 0, run: 'a', idle: true, onField: false, has: true})]};""")
    assert got["kept"] == [True, False, False]
    assert got["ms"] == 5000
    assert got["give"] == ["give", "wait", "drop", "drop", "drop", "give", "drop"]


def test_a_level_half_typed_on_one_rig_is_dropped_by_a_switch_and_sends_nothing_to_the_next(browser):
    """Typed -30 into the vocal's level on electric_board, not entered; the
    rig switched to clean, whose vocal has the same send: the field shows
    clean's level again, and leaving it sends nothing. On
    d7b699c it kept -30 and the blur set clean's vocal to -30."""
    with Served(save=True) as s:
        checked_out(s)
        page = sized(browser, s, LAPTOP, edit=True)
        p = page.page
        field = level(p, "vocal")
        field.click()
        p.keyboard.type("-30")
        status, answer = agent_client.ask(s.url, "POST", "/rig/switch", {"config_name": "clean"})
        assert status == 200 and answer["ok"], answer
        expect(p.locator(".desk-rig-name")).to_have_text("clean")
        expect(field).to_have_value("−6.0")
        blur(p)
        p.wait_for_timeout(800)
        assert gain_db(s, "vocal_send") == pytest.approx(-6, abs=1e-4)
        page.close()


def test_a_level_waiting_to_be_given_back_is_dropped_by_a_switch(browser):
    """Typed -9 into the vocal's level; the vocal gone from a read (its
    strip out, the level held to give back); the rig switched to clean; the
    vocal back within the moment: its new strip is not given -9, and
    nothing is sent. On d7b699c it was given -9, focused, and the blur sent it."""
    with Served(save=True) as s:
        checked_out(s)
        page = sized(browser, s, LAPTOP, edit=True)
        p = page.page
        level(p, "vocal").click()
        p.keyboard.type("-9")
        s.rig.remove_track(None, "vocal")
        s.push()
        expect(strip(p, "vocal")).to_have_count(0)
        status, answer = agent_client.ask(s.url, "POST", "/rig/switch", {"config_name": "clean"})
        assert status == 200 and answer["ok"], answer
        expect(p.locator(".desk-rig-name")).to_have_text("clean")
        s.rig.add_track("vocal")
        s.push()
        expect(strip(p, "vocal")).to_have_count(1)
        was = gain_db(s, "vocal_send")
        p.wait_for_timeout(1200)  # renders enough for a give-back
        expect(level(p, "vocal")).not_to_have_value("-9")
        expect(level(p, "vocal")).not_to_be_focused()
        blur(p)
        p.wait_for_timeout(800)
        assert gain_db(s, "vocal_send") == pytest.approx(was, abs=1e-4)
        page.close()


# 4. The level a key high on the laptop.

@pytest.mark.parametrize("width,height", [(1280, 800), (1440, 900)], ids=["1280", "1440"])
def test_a_strips_level_is_a_key_high_on_the_laptop_and_the_mix_still_fits(browser, width, height):
    """The level is a control: 44 px high, as every key; the fader above it
    gives up the room, and the Mix plate, its frame and the page are as
    tall as they were, nothing past them."""
    with Served() as s:
        page = Page(browser, s.url + "/#desk", width=width, height=height)
        p = page.page
        expect(strip(p, "vocal").locator(".desk-fader")).to_be_visible()
        got = p.evaluate("""() => {
          const box = (e) => e.getBoundingClientRect();
          const plate = box(document.querySelector('.desk-mix')), frame = document.querySelector('.desk-mix-frame');
          return {levels: [...document.querySelectorAll('.desk-strip[data-channel] .desk-strip-db')].map((e) => [box(e).width, box(e).height]),
                  mores: [...document.querySelectorAll('.desk-strip-more')].map((e) => box(e).bottom <= plate.bottom),
                  frame: frame.scrollHeight - frame.clientHeight, page: document.documentElement.scrollHeight - innerHeight,
                  plate: [plate.top, plate.height]}; }""")
        assert got["levels"] and all(w >= 44 and h >= 44 - 0.5 for w, h in got["levels"]), got
        assert all(got["mores"]) and got["frame"] == 0 and got["page"] <= 0, got
        assert got["plate"] == [200, 584], "the plate as it was"
        page.close()


# 5. Escape, then a release over Add: nothing added.

@pytest.mark.parametrize("size", SIZES)
def test_a_carried_rig_escaped_and_let_go_over_add_adds_nothing(browser, size):
    with Served(save=True) as s:
        checked_out(s)
        page = sized(browser, s, size, edit=True)
        p = page.page
        set_open(p)
        carried(p, between(p, 1))
        expect(gap_line(p)).to_be_visible()
        p.keyboard.press("Escape")
        expect(gap_line(p)).to_be_hidden()
        b = lib(p, "s:add").bounding_box()
        p.mouse.move(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2, steps=6)
        p.mouse.up()
        p.wait_for_timeout(500)
        assert songs_of(s) == ["electric_board", "clean", "electric-delay"]
        expect(panel_open(p)).to_be_visible()
        # The next press is Add again.
        lib(p, "s:add").click()
        until(lambda: songs_of(s) == ["electric_board", "clean", "electric-delay", "fuzz-lead"])
        page.close()


def panel_open(p):
    return p.locator("#desk-panel")


# Nits.

def test_a_level_that_is_not_one_keeps_its_why_in_the_fields_title_through_redraws(browser):
    """Typed "loud" and entered: the field is marked, its title saying why,
    and the redraws after (a poll or two) leave that title, where on d7b699c
    the fader's title was written over it at the next draw."""
    with Served() as s:
        page = sized(browser, s, LAPTOP, edit=True)
        p = page.page
        field = level(p, "vocal")
        field.click()
        p.keyboard.type("loud")
        p.keyboard.press("Enter")
        expect(field).to_have_attribute("aria-invalid", "true")
        why = field.get_attribute("title")
        assert why and "not a level" in why, why
        p.wait_for_timeout(1500)  # a poll or more: the strip drawn again
        expect(field).to_have_attribute("title", why)
        p.keyboard.press("Escape")
        expect(field).to_have_attribute("title", re.compile(r"^vocal volume: "))
        page.close()


def test_a_mono_mark_is_an_image_named_by_its_title(browser):
    with Served() as s:
        mono_rig(s)
        page = sized(browser, s, LAPTOP)
        p = page.page
        unit = p.locator('.desk-unit[data-unit="overdrive"]')
        expect(unit.get_by_role("img", name="Mono, after verb: this collapses its stereo width")).to_have_count(1)
        expect(p.locator('.desk-unit[data-unit="delay"]').get_by_role("img")).to_have_count(0)
        page.close()


def test_a_marked_tabs_fault_is_its_accessible_description(browser):
    with Served() as s:
        page = sized(browser, s, LAPTOP, edit=True)
        p = page.page
        expect(tab(p, "board")).not_to_have_accessible_description(re.compile("refused"))
        s.rig.refuse[("delay", "Feedback")] = "refused (test)"
        dial = p.locator('.desk-unit[data-unit="delay"] .desk-dial[aria-label="delay Feedback"]')
        dial.focus()
        p.keyboard.press("ArrowUp")
        expect(tab(p, "board")).to_have_class(MARKED)
        expect(tab(p, "board")).to_have_accessible_description("A change to delay was refused.")
        expect(tab(p, "board")).to_have_accessible_name("board")
        expect(tab(p, "board")).to_have_text("board")
        del s.rig.refuse[("delay", "Feedback")]
        dial.focus()
        p.keyboard.press("ArrowUp")
        expect(tab(p, "board")).not_to_have_class(MARKED)
        expect(tab(p, "board")).not_to_have_accessible_description(re.compile("refused"))
        page.close()


@pytest.mark.parametrize("size", SIZES)
def test_a_press_on_a_strips_cuffs_or_more_opens_no_tab(browser, size):
    """Board blended into keys, the vocal's chain open, in Edit: a press on
    a board cuff, and on board's More (its panel opening), leave the
    vocal's tab open; a press on board's name opens board's."""
    with Served(save=True, pedals=True, rig_file=KEYS_FILE) as s:
        s.rig.add_track("keys")
        assign(s, {"control": "pedal", "blend": ["board", "keys"], "fades": {"board": [20, 80], "keys": [30, 100]}})
        page = sized(browser, s, size, edit=True)
        p = page.page
        strip(p, "vocal").locator(".desk-strip-name").click()
        is_open(p, "vocal")
        cuff = strip(p, "board").get_by_role("slider", name="board fade end")
        cuff.evaluate("e => e.scrollIntoView({block: 'center'})")
        cuff.click()
        p.wait_for_timeout(300)
        is_open(p, "vocal")
        strip(p, "board").locator(".desk-strip-more").click()
        expect(p.locator("#desk-panel")).to_be_visible()
        p.wait_for_timeout(300)
        is_open(p, "vocal")
        page.close()


def test_which_strip_parts_are_its_own_and_when_a_press_opens_its_tab(blank):
    got = rigjs(blank, """return {own: R.DESK_STRIP_OWN,
      opens: [R.deskStripPressOpens(false, false), R.deskStripPressOpens(true, false), R.deskStripPressOpens(false, true),
              R.deskStripPressOpens(null, false)]};""")
    assert got["own"] == [".desk-fader", ".desk-fader-cuffs", ".desk-strip-db", ".desk-strip-more"]
    assert got["opens"] == [True, False, False, False], "a click with no press seen (a key's) opens nothing"


def test_when_add_may_carry_its_rig_and_where_a_release_adds_it(blank):
    got = rigjs(blank, """
      const ok = {held: null, off: null, busy: null};
      const held = {text: 'Edit first', title: 'Held in Play'};
      const gate = (v, o = {open: {name: 'friday'}, rig: 'clean'}) => R.deskSongDragGate(v, o);
      const box = {left: 0, right: 100, top: 0, bottom: 200};
      return {gate: [gate(ok), gate({...ok, held}), gate({...ok, off: held}), gate({...ok, busy: 'Writing'}),
                     gate(ok, {open: null, rig: 'clean'}), gate(ok, {open: {name: 'friday'}, rig: ''}), gate(null)],
              over: [R.deskSongOver(50, 100, box, 52, 44), R.deskSongOver(50, 207, box, 52, 44), R.deskSongOver(50, 209, box, 52, 44),
                     R.deskSongOver(101, 100, box, 52, 44), R.deskSongOver(50, -1, box, 52, 44), R.deskSongOver(null, 1, box, 52, 44)]};""")
    assert got["gate"][0] == {"ok": True}
    assert got["gate"][1] == {"ok": False, "say": {"text": "Edit first", "title": "Held in Play"}}
    assert got["gate"][2]["say"]["text"] == "Edit first"
    assert got["gate"][3:] == [{"ok": False, "say": None}] * 4
    assert got["over"] == [True, True, False, False, False, False]


# --------------------------------------------------------------------------- #
# The re-review of #316
# --------------------------------------------------------------------------- #

# 1. One failed /health poll is no new run.

def test_a_run_is_heard_only_from_an_answer_and_a_poll_that_failed_keeps_the_last(blank):
    got = rigjs(blank, """
      const up = (name, at) => ({ok: true, body: {rig: {running: true, config_name: name, started_at: at}}});
      return [R.deskRunHeard(up('electric_board', 't1'), undefined), R.deskRunHeard(up('clean', 't2'), 'x'),
              R.deskRunHeard({ok: true, body: {rig: {running: false}}}, 'x'),
              R.deskRunHeard({ok: false, status: 0, reason: 'Failed to fetch'}, 'x'), R.deskRunHeard(null, 'x'),
              R.deskRunHeard({ok: false, status: 0}, undefined)];""")
    assert got == ['["electric_board","t1"]', '["clean","t2"]', "[null,null]", "x", "x", None]


def test_a_level_half_typed_survives_one_failed_poll_and_enter_sets_it(browser):
    """Typed -20 into the vocal's level, not entered; one GET /health
    aborted (the agent not heard once). The field keeps -20 and the focus,
    and Enter sets the vocal to -20. On e56ef79 the failed poll was a new
    run: the field showed −6.0 again and Enter set nothing."""
    with Served() as s:
        page = sized(browser, s, LAPTOP, edit=True)
        p = page.page
        field = level(p, "vocal")
        field.click()
        p.keyboard.type("-20")
        aborted = []

        def once(route):
            if aborted:
                route.fallback()
            else:
                aborted.append(route.request.url)
                route.abort()

        pattern = re.compile(r"/health$")
        p.route(pattern, once)
        for _ in range(200):  # the route's handler runs while Playwright waits
            if aborted:
                break
            p.wait_for_timeout(50)
        assert aborted, "a poll was aborted"
        # The failed poll drawn, then the next one answered.
        with p.expect_response(pattern):
            pass
        p.unroute_all(behavior="wait")
        p.wait_for_timeout(300)
        expect(field).to_be_focused()
        expect(field).to_have_value("-20")
        p.keyboard.press("Enter")
        until(lambda: gain_db(s, "vocal_send") == pytest.approx(-20, abs=1e-4))
        page.close()


# 2. After Escape, a key's press on Add is Add.

def test_only_a_pointers_click_is_eaten_and_enter_or_space_clears_what_would_be(blank):
    got = rigjs(blank, """return {eats: [R.deskSongDragEats(true, 1), R.deskSongDragEats(true, 0), R.deskSongDragEats(false, 1),
      R.deskSongDragEats(true, 2)], keys: R.DESK_SONG_DRAG_KEYS};""")
    assert got["eats"] == [True, False, False, True]
    assert got["keys"] == ["Enter", " "]


@pytest.mark.parametrize("size", SIZES)
def test_after_a_carried_rig_is_escaped_and_let_go_over_the_songs_one_enter_on_add_adds(browser, size):
    """Add carried over the songs, Escape, let go there (no click on Add
    after it), then Enter on Add: one Enter adds. On e56ef79 the click
    Escape set to be eaten never came, so it ate Enter's, and it took a
    second Enter."""
    with Served(save=True) as s:
        checked_out(s)
        page = sized(browser, s, size, edit=True)
        p = page.page
        set_open(p)
        to = between(p, 1)
        carried(p, to)
        expect(gap_line(p)).to_be_visible()
        p.keyboard.press("Escape")
        expect(gap_line(p)).to_be_hidden()
        p.mouse.move(to[0], to[1] + 4, steps=2)
        p.mouse.up()
        p.wait_for_timeout(300)
        assert songs_of(s) == ["electric_board", "clean", "electric-delay"]
        lib(p, "s:add").focus()
        p.keyboard.press("Enter")
        until(lambda: songs_of(s) == ["electric_board", "clean", "electric-delay", "fuzz-lead"])
        page.close()
