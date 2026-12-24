"""The desk's panel (`#desk`, the UI plan of 2 Dec 2026, its pull request 7;
#280's point 3): a unit's More key opens one panel over the rack with all of
its plugin's controls, on or off, and its pedal.

Three parts, as test_ui_desk_rack.py is laid out. First rig.js's decisions
(`R.deskMoreKey`, `R.deskPanelKept`) and the Play rule's row for the panel,
imported into a bare page. Then the panel in Chromium at 1280x800 against a
real agent over the stand-in rig and the harder one (`ui_fake`): every
control the old rack's open row shows, in its groups and order, profiled and
unprofiled, the profile's hidden ones behind the desk's own All; the same
POSTs and Sushi calls as the old row's for a dial, a typed value, a switch, a
selector and the light; a bypassed plugin's panel; More held in Play and
Play closing the panel; the focus going in, coming back and never trapped;
the panel following its plugin when it moves and closing when it goes, the
tab or the rig changes or the screen does; a refusal marked; the pedal's
settings, as the gear's popover has them; and the body scrolling inside a
panel that does not grow. Last, `assert_holds`, strict defaults: what is
outside the panel through it opening, switching, closing for Play and
opening on a bypassed plugin; and the panel's own head while it is used.

Not here: the real rig, a pedal pressed on a real board, a touch screen, and
the panel's later tabs (rigs, setlists, plugins, pedals, takes, help), which
are a slot only.
"""

from __future__ import annotations

import re

import pytest
import yaml

pytest.importorskip("aiohttp")

from layout_hold import assert_holds  # noqa: E402
from test_ui import Page, blank, browser, expect, profiles_root, rigjs, served  # noqa: E402,F401
from test_ui_desk import DESK, LONG_ARM_MS, desk_page, until  # noqa: E402
from test_ui_desk_keys import PITCH, calls, drag, key, midi_of, plugins, rack  # noqa: E402
from test_ui_desk_rack import PROFILED, boxes, dial_names, rack_drawn, who  # noqa: E402
from ui_fake import LONG_NAME, Served, harder_rig  # noqa: E402

from sushi_rig import agent_client  # noqa: E402

# --------------------------------------------------------------------------- #
# rig.js: the decisions
# --------------------------------------------------------------------------- #


def test_more_says_what_it_opens_and_is_held_in_play_by_the_one_rule(blank):
    k = rigjs(blank, """return [R.deskMoreKey('delay'), R.deskMoreKey('delay', {open: true}),
        R.deskMoreKey('delay', {locked: true}), R.deskMoreKey('delay', {locked: true, open: true})];""")
    edit, opened, play, play_open = k
    assert edit == {"label": "More", "held": None, "open": False, "aria": "All of delay's controls",
                    "title": "All of delay's controls and its pedal, on or off."}
    assert opened["open"] is True and opened["held"] is None
    assert opened["title"] == "delay's controls are open. Press to close them."
    for held in (play, play_open):
        assert held["label"] == "More" and held["open"] is False
        assert held["held"]["text"] == "Edit first"
        assert held["held"]["title"].startswith("Held in Play: ")
        assert held["title"] == "All of delay's controls.\n" + held["held"]["title"]
    # The rule's row: held in Play. The old screens' lock does not refuse it
    # (the old rack's row opens locked), so the lock's list is not changed.
    rule = rigjs(blank, "return [R.playRule('panel'), R.playHeld(false, 'panel'), R.LOCK_OPS.includes('panel')];")
    assert rule == ["held", None, False]


def test_the_panel_is_kept_by_its_plugins_name_not_its_place(blank):
    kept = rigjs(blank, """
      const open = {name: 'delay', tab: 'board', run: 'r1'};
      const now = (o) => ({locked: false, run: 'r1', tab: 'board', names: ['overdrive', 'octave', 'delay'], ...o});
      return {
        same: R.deskPanelKept(open, now({})),
        moved: R.deskPanelKept(open, now({names: ['delay', 'overdrive', 'octave']})),
        removed: R.deskPanelKept(open, now({names: ['overdrive', 'octave']})),
        tab: R.deskPanelKept(open, now({tab: 'vocal'})),
        rig: R.deskPanelKept(open, now({run: 'r2'})),
        unread: R.deskPanelKept(open, now({run: null})),
        play: R.deskPanelKept(open, now({locked: true})),
        none: R.deskPanelKept(null, now({})),
        nameless: R.deskPanelKept({tab: 'board'}, now({})),
      };""")
    assert kept["same"] == kept["moved"] == {"name": "delay", "tab": "board", "run": "r1"}
    # A run not read (a command running) keeps it, as the chain is kept.
    assert kept["unread"] == kept["same"]
    for gone in ("removed", "tab", "rig", "play", "none", "nameless"):
        assert kept[gone] is None, gone


# --------------------------------------------------------------------------- #
# In Chromium
# --------------------------------------------------------------------------- #

CHAIN = ["overdrive", "octave", "delay"]


def desk(browser, s, edit=True, names=CHAIN):
    """`#desk` over `s`, drawn with its profiles, in Edit where asked; Edit's
    first press held long, for a test that goes back to Edit itself."""
    page = desk_page(browser, s, unlocked=edit, unlock_ms=LONG_ARM_MS)
    rack_drawn(page.page, names)
    expect(dial_names(page.page, "overdrive")).to_have_text(PROFILED)
    return page


def more(p, name):
    return p.locator(f'.desk-unit[data-unit="{name}"] .desk-more')


def panel(p):
    return p.locator("#desk-panel")


def opened(p, name):
    """More on `name` pressed, and the panel open on it."""
    more(p, name).click()
    expect(panel(p)).to_be_visible()
    expect(p.locator(".desk-panel-name")).to_have_text(name)
    expect(more(p, name)).to_have_attribute("aria-expanded", "true")


def closed(p):
    expect(panel(p)).to_be_hidden()
    expect(p.locator(".desk-more.open")).to_have_count(0)
    expect(p.locator('.desk-more[aria-expanded="true"]')).to_have_count(0)


def edit(p):
    p.locator(".desk-edit").click()
    p.locator(".desk-edit").click()
    expect(p.locator(".desk-edit")).to_have_class(re.compile(r"\blit\b"))


def focused(p):
    """What has the focus: its aria-label (or text), and whether it is in the
    panel, in a unit (which), or neither."""
    return p.evaluate("""() => { const a = document.activeElement; const u = a && a.closest('.desk-unit');
        return [a.getAttribute('aria-label') || a.textContent.trim(), !!a.closest('#desk-panel'),
                u ? u.dataset.unit || null : null]; }""")


# Every control the open row draws, in order, with the headings over them:
# what a player can turn, press or choose, and what it is called.
PARTS = """(root) => [...root.querySelectorAll(
    '[role=slider], button.switch, select, .value-field, h3, button.row-act.all, .missing')].map((e) =>
    [e.tagName.toLowerCase(), e.getAttribute('role') || (e.classList.contains('value-field') ? 'value-field' : e.getAttribute('class')),
     e.getAttribute('aria-label') || e.textContent.trim()])"""


def rack_row(p, name):
    """The old rack's row for `name`, opened as a player opens it: its name
    pressed until all its controls show (one press for a bypassed row)."""
    row = p.locator(f'article.unit[data-unit="{name}"]')
    detail = row.locator(".detail")
    for _ in range(3):
        if detail.count():
            break
        name_key = row.locator("button.name")
        was = name_key.get_attribute("aria-expanded")
        # By the keyboard: a long name's button sits under its neighbours.
        name_key.focus()
        name_key.press("Enter")
        until(lambda: detail.count() or name_key.get_attribute("aria-expanded") != was)
    expect(detail).to_be_visible()
    return detail


def old_page(browser, s):
    page = rack(browser, s)
    page.page.wait_for_selector('article.unit[data-unit="overdrive"] .knob')
    return page


def parts(locator, first):
    """`locator`'s controls, once the first of them is `first` (the profiles
    read, so the groups drawn)."""
    until(lambda: (locator.evaluate(PARTS) or [[None, None, None]])[0][2] == first)
    return locator.evaluate(PARTS)


# name, what the open row shows first (a group's heading, or the first dial)
SHOWN = {
    "plain": [("overdrive", "Drive and tone"), ("octave", "octave latency"), ("delay", "delay L Delay")],
    "harder": [("hall", "Mix"), (LONG_NAME, f"{LONG_NAME} L Delay"), ("space", "Mix")],
}


@pytest.mark.parametrize("rig", ["plain", "harder"])
def test_every_control_the_old_racks_open_row_shows_is_in_the_panel(browser, rig):
    """Profiled (grouped and labelled by the profile, its advanced ones under
    "More") and unprofiled (every port, plainly), on and off: the same
    controls, headings and value fields, in the same order, as the old row.
    A profile that hides some has the old row's All, which shows the same
    ones, and is the desk's own: pressed on the desk, the old row's is not."""
    got = {}
    for screen in ("rack", "desk"):
        with Served(harder_rig() if rig == "harder" else None) as s:
            names = [n for n in plugins(s)]
            page = old_page(browser, s) if screen == "rack" else desk(browser, s, names=names)
            p = page.page
            for name, first in SHOWN[rig]:
                if screen == "rack":
                    where = rack_row(p, name)
                else:
                    opened(p, name)
                    where = p.locator(".desk-panel-body .detail")
                got[(screen, name)] = parts(where, first)
                all_key = where.locator("button.row-act.all")
                if all_key.count():
                    all_key.click()
                    expect(all_key).to_have_attribute("aria-pressed", "true")
                    got[(screen, name, "All")] = parts(where, first)
                    all_key.click()
                    expect(all_key).to_have_attribute("aria-pressed", "false")
            if screen == "desk":
                # The desk's All, pressed on hall, leaves the old row's alone.
                if rig == "harder":
                    opened(p, "hall")
                    p.locator(".desk-panel-body button.row-act.all").click()
                    p.evaluate("() => { location.hash = '#rack'; }")
                    row = rack_row(p, "hall")
                    expect(row.locator("button.row-act.all")).to_have_attribute("aria-pressed", "false")
            page.close()
    for name, _ in SHOWN[rig]:
        assert got[("desk", name)] == got[("rack", name)], name
        assert got[("desk", name)], name
        assert (("desk", name, "All") in got) == (("rack", name, "All") in got), name
        if ("rack", name, "All") in got:
            assert got[("desk", name, "All")] == got[("rack", name, "All")], name
    if rig == "plain":
        # Profiled: the profile's groups; unprofiled: every port, no group.
        assert [x[2] for x in got[("desk", "overdrive")] if x[0] == "h3"] == ["Drive and tone", "Output"]
        assert [x[2] for x in got[("desk", "delay")] if x[1] == "slider"] == [
            f"delay {n}" for n in ("L Delay", "R Delay", "Feedback", "Fb Tone", "FX Mix", "Output")]
    else:
        assert ("desk", "hall", "All") in got
        assert [x[2] for x in got[("desk", "hall")] if x[0] == "h3"] == ["Mix", "Space", "More"]
        assert len([x for x in got[("desk", LONG_NAME)] if x[1] == "slider"]) == 6


# A profile for MDA Delay with a switch and a selector, which none of the
# shipped ones over the stand-in's plugins has.
DELAY_PROFILE = """schema_version: 1
plugin: {uri: 'http://drobilla.net/plugins/mda/Delay', name: Delay}
groups:
  - {id: time, label: Time, provenance: draft}
  - {id: colour, label: Colour, provenance: draft}
parameters:
  - name: L Delay
    group: {value: time, provenance: draft}
    visibility: {value: primary, provenance: draft}
  - name: R Delay
    group: {value: time, provenance: draft}
    visibility: {value: primary, provenance: draft}
  - name: Feedback
    group: {value: time, provenance: draft}
    visibility: {value: primary, provenance: draft}
  - name: Fb Tone
    facts:
      scale_points: [{value: 0.0, label: Dark}, {value: 0.5, label: Even}, {value: 1.0, label: Bright}]
    group: {value: colour, provenance: draft}
    visibility: {value: primary, provenance: draft}
    scale: {value: enum, provenance: draft}
    control: {value: selector, provenance: draft}
  - name: FX Mix
    facts: {toggled: true}
    group: {value: colour, provenance: draft}
    visibility: {value: primary, provenance: draft}
    scale: {value: toggle, provenance: draft}
    control: {value: toggle, provenance: draft}
  - name: Output
    visibility: {value: advanced, provenance: draft}
"""


def delay_root(tmp_path):
    return profiles_root(tmp_path, ("mda-delay.yaml", DELAY_PROFILE))


def gestures(p, where, light, s):
    """A dial's arrow key, a value typed, the switch, a choice and the light,
    each waited for at Sushi."""
    n = len(s.rig.writes())

    def step(do):
        nonlocal n
        do()
        until(lambda: len(s.rig.writes()) == n + 1)
        n += 1

    dial = where.locator('[role=slider][aria-label="delay L Delay"]')
    step(lambda: (dial.focus(), dial.press("ArrowUp")))
    field = where.locator('.value-field[aria-label="delay R Delay value"]')
    step(lambda: (field.click(), field.fill("0.25"), field.press("Enter")))
    step(lambda: where.locator('button.switch[aria-label="delay FX Mix"]').click())
    step(lambda: where.locator('select[aria-label="delay Fb Tone"]').select_option(label="Bright"))
    step(lambda: light.click())


def test_each_control_in_the_panel_sends_what_the_old_racks_sends(browser, tmp_path):
    """The same gestures on the old row and in the panel, each over a fresh
    stand-in: the same POSTs, to the same routes with the same bodies, and
    the same calls at Sushi."""
    root = delay_root(tmp_path)
    got = {}
    for screen in ("rack", "desk"):
        with Served(root=root) as s:
            if screen == "rack":
                page = old_page(browser, s)
                p = page.page
                where = rack_row(p, "delay")
                expect(where.locator("h3").first).to_have_text("Time")
                light = p.get_by_role("button", name="Bypass delay")
            else:
                page = desk(browser, s)
                p = page.page
                opened(p, "delay")
                where = p.locator(".desk-panel-body")
                expect(where.locator("h3").first).to_have_text("Time")
                light = p.locator(".desk-panel-light .desk-light")
                expect(light).to_have_attribute("aria-pressed", "true")
            assert parts(where, "Time")
            sent = calls(p)
            gestures(p, where, light, s)
            until(lambda: len([c for c in sent if c[0].startswith("live/")]) == 5)
            got[screen] = ([c for c in sent if c[0].startswith("live/")], s.rig.writes()[-5:])
            if screen == "desk":
                expect(panel(p)).to_be_visible()
                # The rack's own light shows what the panel's did.
                expect(p.locator('.desk-unit[data-unit="delay"] .desk-light')).to_have_attribute("aria-pressed", "false")
            page.close()
    assert got["desk"] == got["rack"]
    assert [path for path, _ in got["desk"][0]] == ["live/parameter"] * 4 + ["live/bypass"]
    assert got["desk"][0][-1][1] == {"processor": "delay", "bypassed": True}
    assert [w[:3] for w in got["desk"][1][:4]] == [("set_parameter", "delay", n) for n in
                                                   ("L Delay", "R Delay", "FX Mix", "Fb Tone")]


def test_the_panel_opens_for_a_plugin_that_is_off_and_its_light_turns_it_on(browser):
    """The octave is bypassed at rest: More opens all its controls, the
    panel's light unlit; the light turns it on, as the rack's does, and the
    panel stays."""
    with Served() as s:
        page = desk(browser, s)
        p = page.page
        assert s.rig.bypassed["octave"] is True
        expect(p.locator('.desk-unit[data-unit="octave"]')).to_have_attribute("data-on", "false")
        opened(p, "octave")
        light = p.locator(".desk-panel-light .desk-light")
        expect(light).to_have_attribute("aria-pressed", "false")
        expect(light).to_have_attribute("aria-label", "octave: off")
        expect(p.locator(".desk-panel-body [role=slider]")).to_have_count(7)
        expect(p.locator('.desk-panel-body [role=slider][aria-label="octave Cents"]')).to_be_visible()
        light.click()
        until(lambda: s.rig.bypassed["octave"] is False)
        expect(light).to_have_attribute("aria-pressed", "true")
        expect(p.locator('.desk-unit[data-unit="octave"] .desk-light')).to_have_attribute("aria-pressed", "true")
        expect(panel(p)).to_be_visible()
        page.close()


def test_in_play_more_is_held_in_place_and_play_closes_the_panel(browser):
    """PLAN.md's Play rule: More stays where it is, unlit and aria-disabled,
    still pressable, and a press says "Edit first" and opens nothing; Play
    pressed with the panel open closes it, the focus back on More. The
    rack's dials and lights stay live."""
    with Served() as s:
        page = desk(browser, s, edit=False)
        p = page.page
        button = more(p, "delay")
        at = button.bounding_box()
        expect(button).to_have_class(re.compile(r"\bheld\b"))
        expect(button).to_have_attribute("aria-disabled", "true")
        expect(button).to_have_attribute("title", re.compile(r"^All of delay's controls\.\nHeld in Play: "))
        # Held, not disabled: it still takes a press and the focus.
        assert button.evaluate("(e) => e.disabled") is False
        # Pressed where it is (the pointer, as a player does: Playwright's
        # click waits for a key that is not aria-disabled).
        p.mouse.click(at["x"] + at["width"] / 2, at["y"] + at["height"] / 2)
        expect(p.locator(".desk-msg-text")).to_have_text("Edit first")
        p.wait_for_timeout(300)
        closed(p)
        # And from the keyboard: it takes the focus, and says the same.
        p.locator(".desk-msg-text").evaluate("(e) => { e.textContent = ''; }")
        button.focus()
        p.keyboard.press("Enter")
        expect(p.locator(".desk-msg-text")).to_have_text("Edit first")
        closed(p)
        # Edit: it opens. Play: it closes, and More is held again, in place.
        edit(p)
        expect(button).not_to_have_class(re.compile(r"\bheld\b"))
        expect(button).not_to_have_attribute("aria-disabled", "true")
        opened(p, "delay")
        expect(p.locator(".desk-panel-close")).to_be_focused()
        p.locator(".desk-play").click()
        closed(p)
        expect(button).to_have_class(re.compile(r"\bheld\b"))
        assert button.bounding_box() == at
        # Dials and lights live in Play, the dials no longer under a panel.
        dial = p.locator('.desk-dial[aria-label="overdrive Drive"]')
        writes = len(s.rig.writes())
        dial.focus()
        dial.press("ArrowUp")
        until(lambda: len(s.rig.writes()) == writes + 1)
        p.locator('.desk-unit[data-unit="delay"] .desk-light').click()
        until(lambda: s.rig.bypassed["delay"] is True)
        expect(p.locator(".desk-msg-text")).not_to_have_text("Edit first")
        page.close()


def tab_through(p, count, back=False):
    """Tab (or Shift+Tab) `count` times; what had the focus after each."""
    seen = []
    for _ in range(count):
        p.keyboard.press("Shift+Tab" if back else "Tab")
        seen.append(focused(p))
    return seen


def test_the_focus_goes_in_comes_back_and_is_never_trapped(browser):
    """Open by the keyboard: the focus on Close. Shift+Tab from the panel's
    first control is More again; Tab from More is the panel's first; Tab
    from its last goes on to the unit's Remove, past the read-only dial
    (no dead end), and never onto what the panel covers. Escape, Close and
    More again each close it, the focus back on More."""
    with Served() as s:
        page = desk(browser, s)
        p = page.page
        button = more(p, "octave")
        button.focus()
        p.keyboard.press("Enter")
        expect(panel(p)).to_be_visible()
        expect(p.locator(".desk-panel-close")).to_be_focused()
        # Back: Close, then the light, then More.
        assert tab_through(p, 2, back=True) == [["octave: off", True, None], ["All of octave's controls", False, "octave"]]
        # Forward: from More into the panel, through it, and out to Remove.
        inside = p.evaluate("""() => [...document.querySelectorAll('#desk-panel button, #desk-panel [tabindex],'
            + ' #desk-panel input, #desk-panel select')].filter((e) => !e.disabled && e.tabIndex >= 0
            && !e.closest('[hidden]') && e.getClientRects().length).length""")
        seen = tab_through(p, inside + 1)
        assert all(x[1] for x in seen[:inside]), seen
        assert seen[0] == ["octave: off", True, None]
        assert seen[inside] == ["Remove octave", False, "octave"], seen
        assert "octave latency" not in [x[0] for x in seen], "the read-only dial takes no focus"
        # Tab round the whole page: never a covered dial or left ear.
        covered = []
        for _ in range(60):
            p.keyboard.press("Tab")
            covered.append(p.evaluate("() => !!document.activeElement.closest('.desk-dials, .desk-handle-left')"))
        assert not any(covered)
        # Escape from inside: closed, the focus on More.
        p.locator('#desk-panel [role=slider][aria-label="octave Cents"]').focus()
        p.keyboard.press("Escape")
        closed(p)
        expect(button).to_be_focused()
        # Close.
        opened(p, "octave")
        p.locator(".desk-panel-close").click()
        closed(p)
        expect(button).to_be_focused()
        # More again, and Escape with the focus on More.
        opened(p, "octave")
        button.click()
        closed(p)
        expect(button).to_be_focused()
        opened(p, "octave")
        button.focus()
        p.keyboard.press("Escape")
        closed(p)
        expect(button).to_be_focused()
        # Another unit's More switches the panel to its plugin.
        opened(p, "octave")
        opened(p, "delay")
        expect(more(p, "octave")).to_have_attribute("aria-expanded", "false")
        expect(p.locator('.desk-panel-body [role=slider][aria-label="delay L Delay"]')).to_be_visible()
        expect(p.locator(".desk-panel-close")).to_be_focused()
        page.close()


def where_focus(p):
    """Where the focus is: in the panel, in the rack (which unit), in
    another plate, or nowhere (the page's body)."""
    return p.evaluate("""() => { const a = document.activeElement;
        if (!a || a === document.body) return ['body', null, null];
        const u = a.closest('.desk-unit');
        const where = a.closest('#desk-panel') ? 'panel' : a.closest('.desk-rack') ? 'rack'
          : a.closest('.desk-plate') ? 'plate' : 'page';
        return [where, u ? u.dataset.unit || null : null, a.getAttribute('aria-label') || a.textContent.trim()]; }""")


def test_tab_leaves_the_rack_past_the_panel_and_shift_tab_comes_back_by_the_units(browser):
    """The review of #301: the panel came after the frame in the page, so
    Tab from the rack's last key went back into the panel, round and round,
    and Shift+Tab from after the rack went into the panel before the units
    after the open one. Tab from Close goes through the panel once, the
    keys after More, the units below, and out of the rack, on round the
    page to the plates before it; Shift+Tab from outside comes back by the
    last unit's keys, then the panel, then More."""
    with Served() as s:
        page = desk(browser, s)
        p = page.page
        opened(p, "octave")
        expect(p.locator(".desk-panel-close")).to_be_focused()
        seen = []
        for _ in range(40):
            p.keyboard.press("Tab")
            seen.append(where_focus(p))
            if seen[-1][0] == "plate":
                break
        places = [w for w, _, _ in seen]
        assert "plate" in places, seen
        out = places.index("plate")
        # Out of the rack once: the panel, then octave's and delay's keys,
        # never the panel again, nor the covered dials or left ears.
        rack = seen[:out]
        first_unit = next(i for i, (w, _, _) in enumerate(rack) if w == "rack")
        assert all(w == "panel" for w, _, _ in rack[:first_unit]), rack
        assert "panel" not in [w for w, _, _ in rack[first_unit:]], rack
        assert rack[first_unit] == ["rack", "octave", "Remove octave"], rack
        assert [u for w, u, _ in rack[first_unit:] if w == "rack"][-1] == "delay", rack
        # Back from after the rack (a press on the Mix plate's legend, which
        # is no control, puts the keyboard's place there, before the mix's
        # strips): delay's keys, octave's after More, then the panel, last
        # control first, then More.
        p.locator('.desk-plate[aria-label="Mix"] .desk-legend').click()
        back = []
        for _ in range(40):
            p.keyboard.press("Shift+Tab")
            back.append(where_focus(p))
            if back[-1][2] == "All of octave's controls":
                break
        assert back[0][:2] == ["rack", "delay"], back
        in_panel = [i for i, (w, _, _) in enumerate(back) if w == "panel"]
        assert in_panel, back
        assert all(back[i][0] == "rack" for i in range(in_panel[0])), back
        assert "octave" in [u for w, u, _ in back[:in_panel[0]]], back
        assert back[in_panel[0]][2] == "octave Wet-Dry Mix value", back
        assert back[-1] == ["rack", "octave", "All of octave's controls"], back
        page.close()


def test_escape_during_a_drag_lets_the_drag_go_and_leaves_the_panel_open(browser):
    """The review of #301: with the panel open, Escape in a drag closed the
    panel and left the drag on, and letting go moved the plugin. Escape is
    the drag's: nothing is sent, the chain is as it was, the panel stays;
    a second Escape closes it."""
    with Served() as s:
        page = desk(browser, s)
        p = page.page
        sent = calls(p)
        opened(p, "delay")
        drag(p, p.locator('.desk-unit[data-unit="delay"] .desk-handle-right'), -PITCH, release=False)
        expect(p.locator('.desk-unit[data-unit="delay"]')).to_have_class(re.compile(r"\blifted\b"))
        p.keyboard.press("Escape")
        expect(p.locator(".desk-unit.lifted")).to_have_count(0)
        expect(panel(p)).to_be_visible()
        p.mouse.up()
        p.wait_for_timeout(1200)
        assert plugins(s) == CHAIN
        assert [c for c in sent if c[0] == "live/move"] == []
        expect(panel(p)).to_be_visible()
        expect(p.locator(".desk-panel-name")).to_have_text("delay")
        p.keyboard.press("Escape")
        closed(p)
        page.close()


def test_escape_on_another_units_more_leaves_the_focus_there(browser):
    """Escape closes the panel wherever the focus is, and takes the focus
    back to More only from the panel or from the open plugin's own More."""
    with Served() as s:
        page = desk(browser, s)
        p = page.page
        opened(p, "delay")
        more(p, "overdrive").focus()
        p.keyboard.press("Escape")
        closed(p)
        expect(more(p, "overdrive")).to_be_focused()
        page.close()


def test_the_focus_in_a_panel_whose_plugin_goes_lands_on_the_racks_tab(browser):
    """Its plugin removed elsewhere with the focus in the panel: the focus
    goes to the rack's open tab, not to the page's body."""
    with Served() as s:
        page = desk(browser, s)
        p = page.page
        opened(p, "delay")
        p.locator('#desk-panel [role=slider][aria-label="delay L Delay"]').focus()
        remove_elsewhere(s, p)
        closed(p)
        expect(p.locator('.desk-tab[data-tab="board"]')).to_be_focused()
        page.close()


def test_more_says_play_at_once_while_a_unit_is_held_by_the_pointer(browser):
    """While a unit is dragged the places are not redrawn; each More still
    is: Play pressed meanwhile holds every More and unlights the open one
    at once, not when the drag ends."""
    with Served() as s:
        page = desk(browser, s)
        p = page.page
        opened(p, "delay")
        drag(p, p.locator('.desk-unit[data-unit="overdrive"] .desk-handle-right'), 20, release=False)
        expect(p.locator('.desk-unit[data-unit="overdrive"]')).to_have_class(re.compile(r"\blifted\b"))
        p.locator(".desk-play").evaluate("(e) => e.click()")
        expect(panel(p)).to_be_hidden(timeout=1500)
        expect(p.locator(".desk-more.open")).to_have_count(0, timeout=1500)
        expect(p.locator(".desk-unit .desk-more.held")).to_have_count(3, timeout=1500)
        p.keyboard.press("Escape")
        p.mouse.up()
        expect(p.locator(".desk-unit.lifted")).to_have_count(0)
        assert plugins(s) == CHAIN
        page.close()


def geometry(p):
    """The panel's box, and the More key's of the plugin it shows."""
    name = p.locator(".desk-panel-name").text_content()
    return panel(p).bounding_box(), more(p, name).bounding_box()


def test_the_panel_follows_its_plugin_when_it_moves(browser):
    """Keyed by the plugin's name, not its place: the delay moved up from
    elsewhere, then down by its right ear, the panel still shows the delay,
    over the same frame, and the delay's More is the one lit."""
    with Served() as s:
        page = desk(browser, s)
        p = page.page
        opened(p, "delay")
        box, _ = geometry(p)
        status, answer = agent_client.ask(s.url, "POST", "/live/move", {"processor": "delay", "direction": "up"})
        assert status == 200 and answer["ok"], answer
        expect(p.locator('.desk-unit[data-slot="1"]')).to_have_attribute("data-unit", "delay")
        expect(panel(p)).to_be_visible()
        expect(p.locator(".desk-panel-name")).to_have_text("delay")
        expect(more(p, "delay")).to_have_attribute("aria-expanded", "true")
        expect(p.locator('.desk-more[aria-expanded="true"]')).to_have_count(1)
        expect(p.locator('.desk-panel-body [role=slider][aria-label="delay L Delay"]')).to_be_visible()
        assert geometry(p)[0] == box
        # Dragged by its right ear, which the panel leaves uncovered.
        drag(p, p.locator('.desk-unit[data-unit="delay"] .desk-handle-right'), PITCH)
        until(lambda: plugins(s) == CHAIN)
        expect(p.locator(".desk-unit.lifted")).to_have_count(0)
        expect(p.locator('.desk-unit[data-slot="2"]')).to_have_attribute("data-unit", "delay")
        expect(p.locator(".desk-panel-name")).to_have_text("delay")
        expect(more(p, "delay")).to_have_attribute("aria-expanded", "true")
        assert geometry(p)[0] == box
        page.close()


def remove_elsewhere(s, p):
    status, answer = agent_client.ask(s.url, "POST", "/live/remove", {"processor": "delay"})
    assert status == 200 and answer["ok"], answer


def remove_here(s, p):
    key(p, "delay", "remove").click()
    until(lambda: "delay" not in plugins(s))


def another_tab(s, p):
    p.locator('.desk-tab[data-tab="vocal"]').click()
    expect(p.locator('.desk-unit[data-unit="vocal_delay"]')).to_be_visible()
    closed(p)
    p.locator('.desk-tab[data-tab="board"]').click()
    rack_drawn(p, CHAIN)


def another_rig(s, p):
    status, answer = agent_client.ask(s.url, "POST", "/rig/switch", {"config_name": "accustomed"})
    assert status == 200, answer
    expect(p.locator(".desk-rig-name")).to_have_text("accustomed")


def another_screen(s, p):
    p.evaluate("() => { location.hash = '#rack'; }")
    p.wait_for_selector('article.unit[data-unit="delay"]')
    # Not the old rack's row: the panel's state is its own.
    expect(p.locator('article.unit[data-unit="delay"] .detail')).to_have_count(0)
    p.evaluate("() => { location.hash = '#desk'; }")
    rack_drawn(p, CHAIN)


@pytest.mark.parametrize("cause", [remove_elsewhere, remove_here, another_tab, another_rig, another_screen],
                         ids=lambda f: f.__name__)
def test_the_panel_closes_when_its_plugin_goes_or_the_view_changes(browser, cause):
    with Served() as s:
        page = desk(browser, s)
        p = page.page
        opened(p, "delay")
        cause(s, p)
        closed(p)
        p.wait_for_timeout(1200)  # a poll later, still closed
        closed(p)
        if "delay" in [u for u, _ in who(p)]:
            # And it opens again where asked.
            opened(p, "delay")
        page.close()


def test_the_old_racks_open_row_does_not_open_the_panel(browser):
    with Served() as s:
        page = old_page(browser, s)
        p = page.page
        rack_row(p, "delay")
        p.evaluate("() => { location.hash = '#desk'; }")
        rack_drawn(p, CHAIN)
        p.wait_for_timeout(1200)
        closed(p)
        page.close()


def test_a_refused_send_is_marked_as_on_the_racks_dials(browser, tmp_path):
    """A dial, a switch and a selector Sushi refuses: marked failed, the
    reason after "Refused: " in its title; the next good send clears it."""
    with Served(root=delay_root(tmp_path)) as s:
        page = desk(browser, s)
        p = page.page
        opened(p, "delay")
        body = p.locator(".desk-panel-body")
        expect(body.locator("h3").first).to_have_text("Time")
        pair = body.locator('.desk-dial-pair:has([aria-label="delay L Delay"])')
        s.rig.refuse[("delay", "L Delay")] = "time refused (test)"
        body.locator('[aria-label="delay L Delay"]').focus()
        p.keyboard.press("ArrowUp")
        expect(pair).to_have_class(re.compile(r"\bfailed\b"))
        expect(pair).to_have_attribute("title", re.compile(r"\nRefused: .*time refused \(test\)"))
        switch = body.locator('button.switch[aria-label="delay FX Mix"]')
        s.rig.refuse[("delay", "FX Mix")] = "mix refused (test)"
        switch.click()
        expect(switch).to_have_class(re.compile(r"\bfailed\b"))
        expect(switch).to_have_attribute("title", re.compile(r"\nRefused: .*mix refused \(test\)"))
        choice = body.locator('select[aria-label="delay Fb Tone"]')
        s.rig.refuse[("delay", "Fb Tone")] = "tone refused (test)"
        choice.select_option(label="Bright")
        holder = body.locator('[data-control]:has(select[aria-label="delay Fb Tone"])')
        expect(holder).to_have_class(re.compile(r"\bfailed\b"))
        expect(holder).to_have_attribute("title", re.compile(r"\nRefused: .*tone refused \(test\)"))
        s.rig.refuse.clear()
        writes = len(s.rig.writes())
        body.locator('[aria-label="delay L Delay"]').focus()
        p.keyboard.press("ArrowUp")
        switch.click()
        until(lambda: len(s.rig.writes()) == writes + 2)
        expect(pair).not_to_have_class(re.compile(r"\bfailed\b"))
        expect(switch).not_to_have_class(re.compile(r"\bfailed\b"))
        expect(switch).not_to_have_attribute("title", re.compile("Refused"))
        page.close()


def test_the_pedal_settings_are_in_the_panel_and_assign_as_the_old_row_does(browser):
    """`pedalPanelIn`, the old row's panel, in the panel's Pedal section: a
    choice there sends what the old row's sends and writes the same rig
    file; the panel stays open, the focus on the choice; the gear's popover
    is as it was."""
    got = {}
    for screen in ("rack", "desk"):
        with Served(save=True, pedals=True) as s:
            page = rack(browser, s) if screen == "rack" else desk(browser, s)
            p = page.page
            sent = calls(p)
            if screen == "rack":
                p.locator('.pedal-badge[aria-label^="Pedal for overdrive:"]').click()
                p.get_by_role("group", name="Pedal for overdrive").get_by_label("overdrive on/off").select_option("a")
                until(lambda: midi_of(s) is not None)
                expect(p.locator(".activity .pedal-result")).to_contain_text("Assigned A: board/overdrive on/off")
            else:
                opened(p, "overdrive")
                section = p.locator(".desk-panel-pedal")
                expect(section).to_be_visible()
                expect(section.locator("h3")).to_have_text("Pedal")
                group = panel(p).get_by_role("group", name="Pedal for overdrive")
                onoff = group.get_by_label("overdrive on/off")
                expect(onoff.locator("option")).to_have_text(["none", "A", "B", "C · Next", "D · Mute all", "toe"])
                onoff.focus()
                onoff.select_option("a")
                until(lambda: midi_of(s) is not None)
                expect(p.locator(".desk-msg-text")).to_have_text("Assigned A: board/overdrive on/off")
                expect(panel(p)).to_be_visible()
                expect(p.locator(".desk-pedal-pop")).to_be_hidden()
                expect(panel(p).get_by_label("overdrive on/off")).to_be_focused()
                expect(key(p, "overdrive", "pedal")).to_have_class(re.compile(r"\blit\b"))
                # The gear's popover is still the gear's.
                key(p, "overdrive", "pedal").click()
                expect(p.locator(".desk-pedal-pop").get_by_role("group", name="Pedal for overdrive")).to_be_visible()
                p.keyboard.press("Escape")
                expect(p.locator(".desk-pedal-pop")).to_be_hidden()
                # Escape is the popover's: the panel stays.
                expect(panel(p)).to_be_visible()
            got[screen] = ([c for c in sent if c[0] == "rig/midi/assign"], midi_of(s))
            page.close()
    assert got["desk"] == got["rack"]
    assert got["desk"][1] == {"controller": "fbv", "controls": [{"control": "a", "bypass": "board/overdrive"}]}


def test_the_body_scrolls_inside_a_panel_that_does_not_grow(browser):
    """More than the panel holds: its body scrolls, and the panel, the frame
    and the units keep their boxes."""
    with Served() as s:
        page = desk(browser, s)
        p = page.page
        frame = p.locator(".desk-rack-frame")
        units = boxes(p, ".desk-unit")
        at_frame = frame.bounding_box()
        opened(p, "delay")
        box = panel(p).bounding_box()
        # The panel lies over the frame, its full height, up to the Mores.
        assert box["y"] == pytest.approx(at_frame["y"], abs=1.5)
        assert box["height"] == pytest.approx(at_frame["height"], abs=3)
        assert box["x"] == pytest.approx(at_frame["x"], abs=1.5)
        assert box["x"] + box["width"] == pytest.approx(more(p, "delay").bounding_box()["x"] - 8, abs=0.5)
        scroll = p.locator(".desk-panel-scroll")
        assert scroll.evaluate("(e) => e.scrollHeight <= e.clientHeight")
        p.evaluate("""() => { const tall = document.createElement('div'); tall.className = 'test-tall';
            tall.style.height = '2000px'; document.querySelector('.desk-panel-body').append(tall); }""")
        assert scroll.evaluate("(e) => e.scrollHeight > e.clientHeight")
        assert scroll.evaluate("(e) => getComputedStyle(e).overflowY") == "auto"
        scroll.evaluate("(e) => { e.scrollTop = 600; }")
        assert scroll.evaluate("(e) => e.scrollTop") == 600
        assert panel(p).bounding_box() == box
        assert frame.bounding_box() == at_frame
        assert boxes(p, ".desk-unit") == units
        assert p.evaluate("() => [scrollX, scrollY]") == [0, 0]
        page.close()


# --------------------------------------------------------------------------- #
# Nothing moves
# --------------------------------------------------------------------------- #

# What the panel never covers: the desk's other plates and parts (not the
# Rack plate itself, whose middle it lies over), the rack's tabs and count,
# and on each place its light, More, Remove, pedal and right ear.
OUTSIDE = {
    **{name: selector for name, selector in DESK.items() if name != "Rack plate"},
    "rack tabs": ".desk-rack-tabs",
    "rack count": ".desk-rack-count",
    **{f"{t} tab": f'.desk-tab[data-tab="{t}"]' for t in ("board", "vocal", "master")},
}


def keys_of(n):
    out = {}
    for i in range(n):
        for k, selector in (("light", ".desk-light"), ("more", ".desk-more"), ("remove", ".desk-remove"),
                            ("pedal", ".desk-pedal"), ("right ear", ".desk-handle-right")):
            out[f"{k} {i}"] = f'.desk-unit[data-slot="{i}"] {selector}'
    return out


def open_state(label, name, also=None):
    def enter(p):
        opened(p, name)
        if also:
            also(p)

    def leave(p):
        p.locator(".desk-panel-close").click()
        closed(p)

    return {label: (enter, leave)}


def play_closes(name):
    def enter(p):
        opened(p, name)
        p.locator(".desk-play").click()
        closed(p)

    def leave(p):
        edit(p)

    return {"the panel closed by Play": (enter, leave)}


@pytest.mark.parametrize("rig", ["harder", "plain"])
def test_nothing_outside_the_panel_moves_as_it_opens_switches_and_closes(browser, rig):
    """REAL-RIG.md section 3 round the panel: `assert_holds`, strict
    defaults, on what the panel never covers, through the panel open on the
    first place, on the last, switched from one to another, on a plugin
    that is off, and closed by Play. What it covers (the frame, the places,
    names and dials) is compared box by box with the panel open and after."""
    with Served(harder_rig() if rig == "harder" else None) as s:
        names = plugins(s)
        n = min(len(names), 8)
        page = desk(browser, s, names=names)
        p = page.page
        rest = who(p)
        frame = p.locator(".desk-rack-frame").bounding_box()
        places = boxes(p, ".desk-unit")
        plate = p.locator('.desk-plate[aria-label="Rack"]').bounding_box()
        states = {
            **open_state("the panel open on the first", names[0]),
            **open_state("the panel open on the last", names[n - 1]),
            **open_state("the panel switched", names[0], also=lambda p: opened(p, names[1])),
            **open_state("the panel open on a plugin off", "octave"),
            **play_closes(names[0]),
        }
        covered = []

        def measured(state):
            enter, leave = state

            def wrapped(page):
                enter(page)
                covered.append((p.locator(".desk-rack-frame").bounding_box(), boxes(p, ".desk-unit"),
                                p.locator('.desk-plate[aria-label="Rack"]').bounding_box(), who(p)))
            return wrapped, leave

        hold = assert_holds(p, {**OUTSIDE, **keys_of(n)}, {k: measured(v) for k, v in states.items()})
        assert hold.never_seen == []
        assert len(covered) == len(states)
        for got in covered + [(p.locator(".desk-rack-frame").bounding_box(), boxes(p, ".desk-unit"),
                               p.locator('.desk-plate[aria-label="Rack"]').bounding_box(), who(p))]:
            assert got == (frame, places, plate, rest)
        page.close()


def test_the_panels_head_and_whats_outside_hold_while_it_is_used(browser):
    """With the panel open on the harder stand-in's hall: its box, name,
    light and Close, and everything outside it, hold through another
    plugin's panel, its light pressed, All pressed, and the hall moved."""
    with Served(harder_rig()) as s:
        names = plugins(s)
        page = desk(browser, s, names=names)
        p = page.page
        opened(p, "hall")
        at = names.index("hall")
        head = {"panel": "#desk-panel", "panel name": ".desk-panel-name", "panel light": ".desk-panel-light .desk-light",
                "Close": ".desk-panel-close", "panel scroll": ".desk-panel-scroll"}

        def another(p):
            opened(p, names[0])

        def back(p):
            opened(p, "hall")

        def light(p):
            p.locator(".desk-panel-light .desk-light").click()
            until(lambda: s.rig.bypassed["hall"] is True)

        def light_back(p):
            p.locator(".desk-panel-light .desk-light").click()
            until(lambda: s.rig.bypassed["hall"] is False)

        def all_on(p):
            p.locator(".desk-panel-body button.row-act.all").click()
            expect(p.locator(".desk-panel-body h3").last).to_have_text("Hidden by the profile")

        def all_off(p):
            p.locator(".desk-panel-body button.row-act.all").click()
            expect(p.locator(".desk-panel-body h3").last).not_to_have_text("Hidden by the profile")

        def moved(p):
            drag(p, p.locator('.desk-unit[data-unit="hall"] .desk-handle-right'), -PITCH)
            until(lambda: plugins(s).index("hall") == at - 1)
            expect(p.locator(f'.desk-unit[data-slot="{at - 1}"]')).to_have_attribute("data-unit", "hall")
            expect(p.locator(".desk-unit.lifted")).to_have_count(0)

        def moved_back(p):
            drag(p, p.locator('.desk-unit[data-unit="hall"] .desk-handle-right'), PITCH)
            until(lambda: plugins(s) == names)
            expect(p.locator(".desk-unit.lifted")).to_have_count(0)

        states = {"another plugin's panel": (another, back), "its light pressed": (light, light_back),
                  "All pressed": (all_on, all_off), "its plugin moved": (moved, moved_back)}
        hold = assert_holds(p, {**OUTSIDE, **keys_of(8), **head}, states)
        assert hold.never_seen == []
        expect(p.locator(".desk-panel-name")).to_have_text("hall")
        page.close()
