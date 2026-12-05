"""Setting values in the web UI, the volumes and history (2026-11-06): knobs
that can be set (a long drag, fine with shift, the wheel, a value typed,
whole numbers that hold), the master's volume and each channel's, the rack
as a mixing desk, the one sign of unsaved work on Save, and "Revert to a
previous save".

Two layers, as test_ui.py has them: rig.js's decisions imported into a bare
page, then the screens driven in Chromium against a real agent over the
fake rig of `ui_fake.py` (which says what in it is observed and what
invented). Nothing here is a real Sushi; the agent's own routes for saves
and revert are test_agent_revert.py's, against real rig files.
"""

from __future__ import annotations

import re
import time

import pytest

pytest.importorskip("aiohttp")

from test_ui import Page, Watched, blank, browser, expect, post, rigjs, served, slider, unsaved_count, until  # noqa: E402,F401
from ui_fake import Served, UiLifecycle, describe_up  # noqa: E402

LEVEL = "{automatable: true, value: 0, min_domain_value: -20, max_domain_value: 4}"  # gxts9's Level, no unit


# --------------------------------------------------------------------------- #
# The decisions, pure (rig.js)
# --------------------------------------------------------------------------- #

def test_a_full_sweep_is_a_long_drag_and_shift_is_a_tenth(blank):
    out = rigjs(blank, """
      return [R.DRAG_PIXELS, R.dragPosition(0.5, -32), R.dragPosition(0.5, -32, true), R.dragPosition(0.5, 32),
              R.dragPosition(0, -R.DRAG_PIXELS), R.dragPosition(0.9, -100), R.dragPosition(0, 10)];""")
    assert out[0] >= 300, "a full sweep needs a long, deliberate drag"
    assert out[1] == pytest.approx(0.6) and out[2] == pytest.approx(0.51) and out[3] == pytest.approx(0.4)
    assert out[4] == 1 and out[5] == 1 and out[6] == 0, "clamped to the ends"


def test_whole_numbers_hold_a_drag_for_a_little_further_than_they_catch_it(blank):
    out = rigjs(blank, f"""
      const c = R.makeControl('Level', {LEVEL}, null);
      const at = (d, held = null) => {{ const s = R.sticky(c, R.fromDisplay(c, d), held); return [R.displayOf(c, s.v), s.held]; }};
      return [at(-3.1), at(-3.2), at(-2.75, -3), at(-2.6, -3), at(-3.14), at(-3.16)];""")
    assert out[0] == [pytest.approx(-3), -3], "within 0.15 of a whole number: on it"
    assert out[1] == [pytest.approx(-3.2), None], "outside the band: as dragged"
    assert out[2] == [pytest.approx(-3), -3], "held on past the band, to 0.35"
    assert out[3] == [pytest.approx(-2.6), None], "and let go after"
    assert out[4][1] == -3 and out[5][1] is None


def test_what_snaps_is_whole_display_units_and_a_normalised_parameter_its_hundredths(blank):
    out = rigjs(blank, """
      const mk = (min, max, e) => R.makeControl('x', {automatable: true, value: 0, min_domain_value: min, max_domain_value: max}, e);
      const drive = mk(0, 1, null), send = mk(-120, 24, {unit: 'dB'}), gain = mk(0.001, 10, {scale: 'db'});
      const pct = mk(0, 100, {unit: '%'}), cents = mk(-100, 100, {integer: true}), tog = mk(0, 1, {scale: 'toggle'});
      const s = (c, v) => R.formatValue(c, R.sticky(c, v).v);
      return {grids: [drive, send, gain, pct, cents, tog].map(R.snapGrid),
              drive: [s(drive, 0.6249), s(drive, 0.996), s(drive, 0.004)],
              send: s(send, R.fromDisplay(send, -6.12)), pct: s(pct, 0.4988),
              gain: s(gain, R.fromDisplay(gain, -6.1))};""")
    assert out["grids"] == [0.01, 1, 1, 1, None, None]
    assert out["drive"] == ["0.62", "1.00", "0.00"], "0.01 steps, and near 0 or 1 nothing special"
    assert out["send"] == "−6 dB" and out["pct"] == "50 %"
    assert out["gain"] == "−6.0 dB", "a dB scale snaps in dB"


def test_the_wheel_steps_by_a_round_one_percent_and_a_tenth_with_shift(blank):
    out = rigjs(blank, f"""
      const mk = (min, max, e) => R.makeControl('x', {{automatable: true, value: 0, min_domain_value: min, max_domain_value: max}}, e);
      const level = R.makeControl('Level', {LEVEL}, null), send = mk(-120, 24, {{unit: 'dB'}}), tone = mk(100, 1000, null);
      const cents = mk(-100, 100, {{integer: true}}), f = mk(20, 20000, {{scale: 'log'}});
      const show = (c, v) => R.formatValue(c, v);
      return {{steps: [level, send, tone, cents, f].map(R.niceStep),
        level: [show(level, R.stepped(level, R.fromDisplay(level, -3), 1)), show(level, R.stepped(level, R.fromDisplay(level, -3.13), 1)),
                show(level, R.stepped(level, R.fromDisplay(level, -3.13), -1)), show(level, R.stepped(level, R.fromDisplay(level, -3), 1, true))],
        send: show(send, R.stepped(send, R.fromDisplay(send, -6), 10)), cents: show(cents, R.stepped(cents, 0.5, 1, true)),
        log: R.positionOf(f, R.stepped(f, R.valueAt(f, 0.5), 1)), ends: show(level, R.stepped(level, 1, 3))}};""")
    assert out["steps"] == [0.2, 1, 5, None, None]
    assert out["level"] == ["−2.8", "−3.0", "−3.2", "−3.0"], "off the grid, the first step lands on it; fine is a tenth"
    assert out["send"] == "4 dB" and out["cents"] == "1", "an integer steps by one even fine"
    assert out["log"] == pytest.approx(0.51) and out["ends"] == "4.0"


def test_a_scroll_moves_every_notch_and_lands_on_the_whole_numbers_it_crosses(blank):
    """Stateless: each notch starts from the value as it is, so a slow
    scroll leaves a whole number (review, 2026-11-07: a 1-10 Ratio at 4.0 in
    0.05 steps snapped back to 4.0 on every notch)."""
    out = rigjs(blank, """
      const mk = (min, max, e) => R.makeControl('x', {automatable: true, value: 0, min_domain_value: min, max_domain_value: max}, e);
      const ratio = mk(1, 10, null), db = mk(-3, 3, {unit: 'dB'}), mix = mk(0, 1, {unit: 'dB'});
      const run = (c, d, n, fine = false) => { let v = R.fromDisplay(c, d), out = [];
        for (let i = 0; i < n; i++) { v = R.scrolled(c, v, 1, fine); out.push(R.displayOf(c, v)); } return out; };
      return {ratio: run(ratio, 4, 3), down: R.displayOf(ratio, R.scrolled(ratio, R.fromDisplay(ratio, 4), -1)),
              crosses: run(db, -1.07, 3), zero: run(mix, 0, 2), fine: run(db, -1.02, 3, true),
              steps: [R.niceStep(ratio), R.niceStep(db)]};""")
    assert out["steps"] == [0.05, 0.05]
    assert out["ratio"] == [pytest.approx(4.05), pytest.approx(4.1), pytest.approx(4.15)], "it leaves 4.0"
    assert out["down"] == pytest.approx(3.95)
    assert out["crosses"] == [pytest.approx(-1.05), pytest.approx(-1.0), pytest.approx(-0.95)], "lands on -1 as it passes"
    assert out["zero"] == [pytest.approx(0.01), pytest.approx(0.02)], "it leaves 0, the whole number it starts on"
    assert out["fine"] == [pytest.approx(-1.015), pytest.approx(-1.01), pytest.approx(-1.005)], "fine never snaps"


def test_the_wheel_is_the_controls_only_when_meant(blank):
    out = rigjs(blank, """
      const t = (o) => R.takesWheel({settable: true, focused: false, now: 10000, enteredAt: 9000, scrolledAt: 0, ...o});
      return [R.WHEEL_REST_MS, t({}), t({settable: false}), t({settable: false, focused: true}), t({focused: true, enteredAt: 9990}),
              t({enteredAt: 9900}), t({scrolledAt: 9800}), t({scrolledAt: 9600}), t({enteredAt: null})];""")
    assert out[0] == 300
    assert out[1:] == [True, False, False, True, False, False, True, False], \
        "rested and not scrolling: yes; not settable: never; focused: yes; just arrived or the page just scrolled: no"


def test_wheel_events_are_whole_notches_and_a_trackpads_add_up(blank):
    out = rigjs(blank, """
      let rest = 0, got = [];
      for (const dy of [-30, -30, -30, -30]) { const r = R.wheelNotches(rest, dy); rest = r.rest; got.push(r.notches); }
      return [R.wheelNotches(0, -100), R.wheelNotches(0, 100), R.wheelNotches(0, -53), R.wheelNotches(0, -3, 1),
              R.wheelNotches(0, -300), got];""")
    assert out[0]["notches"] == 1 and out[1]["notches"] == -1, "up the page is up"
    assert out[2]["notches"] == 1, "a coarse notch under 100 px is still one"
    assert out[3]["notches"] == 1, "three lines are a notch"
    assert out[4]["notches"] == 3
    assert out[5] == [0, 0, 0, 1], "a trackpad's small deltas add up to a notch"


@pytest.mark.parametrize("typed, shown", [
    ("-3", "−3.0"), ("−3.5", "−3.5"), (" -3,5 ", "−3.5"), ("+2", "2.0"), ("99", "4.0"), ("-inf", "−20.0"),
    ("3.33", "3.3"),
])
def test_a_typed_value_is_read_leniently_clamped_and_exact(blank, typed, shown):
    out = rigjs(blank, f"""
      const c = R.makeControl('Level', {LEVEL}, null);
      const r = R.parseTyped(c, arg);
      return [r.ok, r.ok ? R.formatValue(c, r.v) : r.why, r.ok ? R.displayOf(c, r.v) : null];""", typed)
    assert out[0] is True and out[1] == shown
    if typed == "3.33":
        assert out[2] == pytest.approx(3.33), "typed values are exact, not snapped"


def test_typed_values_take_their_unit_choices_and_refuse_what_is_not_one(blank):
    out = rigjs(blank, """
      const mk = (min, max, e) => R.makeControl('x', {automatable: true, value: 0, min_domain_value: min, max_domain_value: max}, e);
      const send = mk(-120, 24, {unit: 'dB'}), gain = mk(0.001, 10, {scale: 'db'}), hz = mk(20, 20000, {unit: 'Hz', scale: 'log'});
      const pick = mk(0, 3, {scale: 'enum', scale_points: [{value: 0, label: 'Smooth'}, {value: 1, label: 'Crisp'}]});
      const cents = mk(-100, 100, {integer: true});
      const f = (c, t) => { const r = R.parseTyped(c, t); return r.ok ? R.formatValue(c, r.v) : 'refused: ' + r.why; };
      return [f(send, '-6 dB'), f(send, '-6dB'), f(send, '-6 db'), f(gain, '0 dB'), f(gain, '-inf'), f(hz, '440 Hz'),
              f(pick, 'crisp'), f(cents, '12.6'), f(send, 'loud'), f(send, ''), f(send, '1e1')];""")
    assert out[:8] == ["−6 dB", "−6 dB", "−6 dB", "0.0 dB", "−60.0 dB", "440 Hz", "Crisp", "13"], \
        "-inf on a gain whose range stops at 0.001 is clamped there"
    assert out[8] == "refused: “loud” is not a value in dB" and out[9] == "refused: Type a value."
    assert out[10] == "10 dB"


def test_a_volume_runs_from_off_to_plus_six_and_typed_as_db(blank):
    out = rigjs(blank, """
      const c = R.masterControl({parameter_info: {master: {gain: {automatable: true, value: 0.5, min_domain_value: -120, max_domain_value: 24}}}});
      const p = (t) => { const r = R.parseVolume(t); return r.ok ? R.volumeText(r.db) : 'refused'; };
      return {range: [R.VOLUME_MIN_DB, R.VOLUME_MAX_DB, R.VOLUME_OFF_SLIDER],
        db: [R.volumeDb(c, R.volumeValueOf(c, -6)), R.volumeDb(c, 0) === -Infinity, R.volumeValueOf(c, -Infinity)],
        text: [R.volumeText(0), R.volumeText(-6), R.volumeText(-Infinity), R.volumeText(null)],
        typed: [p('-6'), p('−6 dB'), p('-inf'), p('mute'), p('-80'), p('12'), p('loud')],
        slider: [R.volumeSlider(-Infinity), R.volumeSlider(-80), R.volumeSlider(3), R.volumeOfSlider(-61), R.volumeOfSlider(-60.2)],
        steps: [R.volumeStepped(-Infinity, 1).db, R.volumeStepped(-60, -1).db, R.volumeStepped(-3, 1).db,
                R.volumeStepped(-3, 1, true).db, R.volumeStepped(6, 1).db],
        outside: [R.volumeStepped(10, 1).db, R.volumeStepped(10, -1).db, R.volumeStepped(-80, 1).db,
                  R.volumeStepped(-80, -1).db, R.volumeSlider(-80), R.volumeSlider(10)],
        sticky: [R.volumeSticky(-2.9).db, R.volumeSticky(-2.7, -3).db, R.volumeSticky(-2.6, -3).db]};""")
    assert out["range"] == [-60, 6, -61]
    assert out["db"][0] == pytest.approx(-6) and out["db"][1] is True and out["db"][2] == 0
    assert out["text"] == ["0.0 dB", "−6.0 dB", "−∞ dB", "—"]
    assert out["typed"] == ["−6.0 dB", "−6.0 dB", "−∞ dB", "−∞ dB", "−60.0 dB", "6.0 dB", "refused"]
    assert out["slider"] == [-61, -60, 3, float("-inf"), -60], "only -∞ sits on the -∞ notch"
    assert out["steps"] == [-60, float("-inf"), -2.5, pytest.approx(-2.95), 6], "below -60 is off"
    assert out["sticky"] == [-3, -3, -2.6]
    # Outside the fader's range a step never moves against its direction
    # (review, 2026-11-07): up from +10 stays, down steps toward the range;
    # up from -80 steps toward it, down is -∞; the fader shows each at its end.
    assert out["outside"] == [10, 9.5, -79.5, float("-inf"), -60, 6]


def test_a_channel_a_blend_drives_is_said_by_its_control(blank):
    out = rigjs(blank, """
      const a = {ok: true, body: {blended: {board: 'expression'}}};
      return [R.blendedBy(a, 'board'), R.blendedBy(a, 'vocal'), R.blendedBy(null, 'board'), R.blendedBy({ok: false}, 'board')];""")
    assert out == ["expression", None, None, None]


def test_the_revert_list_says_when_and_how_long_ago(blank):
    out = rigjs(blank, """
      const now = Date.parse('2026-11-06T12:00:00Z');
      const answer = {ok: true, body: {rig: 'electric_board', keep: 50, kept_in: '.sushi-rig/saves/electric_board', running: true,
        current: {kept_as: 's2', git: 'changed'}, git_note: null, problems: [],
        points: [{id: 's2', kind: 'save', at: '2026-11-06T11:55:00Z', how: 'updated'},
                 {id: 's1', kind: 'save', at: '2026-11-06T09:00:00Z', how: 'updated'},
                 {id: 'commit:' + 'a'.repeat(40), kind: 'commit', sha: 'a'.repeat(40), at: '2026-11-03T12:00:00Z', subject: 'Tune it'}]}};
      const rows = R.revertRows(answer, now, (iso) => iso.slice(11, 16));
      return {rows: rows.rows.map((r) => [r.title, r.sub, r.current]), notes: rows.notes,
        call: [R.revertCall('electric_board', 's1'), R.revertCall('electric_board', 's1', true)],
        ago: [R.agoText('2026-11-06T11:59:30Z', now), R.agoText('2026-11-06T10:00:00Z', now), R.agoText('x', now)]};""")
    assert out["rows"] == [["Saved 11:55", "5 min ago", True], ["Saved 09:00", "3 h ago", False],
                           ["Commit aaaaaaa", "Tune it · 3 days ago", False]]
    assert out["notes"] == ["The newest 50 saves of electric_board are kept, in .sushi-rig/saves/electric_board/, which git ignores."]
    # The confirm that named what a revert lost (`revertConfirm`) is gone (#209):
    # a revert is one tap, and the one Undo puts the file back.
    assert out["call"] == [{"path": "/rigs/electric_board/revert", "json": {"save": "s1"}},
                           {"path": "/rigs/electric_board/revert", "json": {"save": "s1", "discard": True}}]
    assert out["ago"] == ["just now", "2 h ago", None]


def test_a_reverts_answer_says_how_the_rig_was_made_to_play_it(blank):
    out = rigjs(blank, """
      const lib = {commit: 'b'.repeat(40), file: 'unchanged', others: false};
      const ok = (body) => R.revertOutcome('electric_board', {ok: true, body});
      const base = {file: 'config/rigs/electric_board.yaml', point: {what: 'as the save of 09:00 wrote it'}, library: lib};
      return [ok({...base, running: true, how: 'live', seconds: 0.4}), ok({...base, running: true, how: 'restart', seconds: 6.2,
        why: [{code: 'wiring', detail: 'board is wired to another role'}], discarded: true}), ok({...base, running: false}),
        R.revertOutcome('electric_board', {ok: false, reason: 'busy', code: 'unsaved', body: {}}),
        R.revertOutcome('electric_board', {ok: false, reason: 'no', code: 'not_switched', body: {written: true}})];""")
    assert out[0]["text"] == ("config/rigs/electric_board.yaml is as the save of 09:00 wrote it again, byte for byte. "
                              "The rig was switched to it live in 0.4 s: Sushi was not restarted.")
    assert "by restart in 6.2 s, because wiring: board is wired to another role. The unsaved changes were dropped." in out[1]["text"]
    assert "is not running: it plays as reverted when it is next started" in out[2]["text"]
    assert out[2]["commit"].startswith("Nothing to commit: the file is as commit bbbbbbb has it.")
    assert (out[3]["ok"], out[3]["code"], out[3]["title"]) == (False, "unsaved", "Not reverted: electric_board")
    assert out[4]["title"] == "Reverted the file, but electric_board is not playing it"


@pytest.mark.parametrize("rig, said", [
    ({"running": False}, "No rig is running: start a rig of channels from the picker to add a channel or change an input, or use New rig…"),
    ({"running": True, "config_name": "guitar_vocal", "rig": None},
     "guitar_vocal was started from a v1 config by an older sushi-rig, which has no rig file to edit: "
     "start it from the picker, or make a rig with New rig…"),
])
def test_the_inputs_say_why_they_cannot_be_edited(blank, rig, said):
    out = rigjs(blank, "return R.wiringView({ok: true, body: {rig: arg, agent: {}}}, null, null);", rig)
    assert out == {"blocked": said}


# --------------------------------------------------------------------------- #
# The rack and the stage, in Chromium
# --------------------------------------------------------------------------- #

def rack_page(browser, served, width=1280):
    page = Page(browser, served.url + "/#rack", width=width)
    page.page.wait_for_selector(".unit")
    page.page.wait_for_selector(".strip .volume")
    return page


def rest_on(p, box):
    """The pointer on a control's middle, resting: the wheel is the control's
    only once the pointer has rested on it (R.takesWheel)."""
    p.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    time.sleep(0.4)


def drive_value(served):
    return served.rig.info["overdrive"]["Drive"]["value"]


def boxes(p):
    """Every element's box on the rack, by a path of its own, and how many
    there are: what a value changing must leave as it was."""
    return p.evaluate("""() => {
      const path = (e) => { const parts = []; for (; e && e !== document.body; e = e.parentElement) {
        const i = e.parentElement ? [...e.parentElement.children].indexOf(e) : 0; parts.unshift(e.tagName + i); } return parts.join('/'); };
      const out = {};
      for (const e of document.querySelectorAll('#app *')) {
        if (e.closest('svg') && e.tagName !== 'svg') continue;
        const b = e.getBoundingClientRect();
        out[path(e)] = [Math.round(b.x), Math.round(b.y), Math.round(b.width), Math.round(b.height)];
      }
      return out; }""")


def test_the_page_and_its_files_are_revalidated_on_every_load(served):
    import urllib.request

    for path in ("/", "/ui/app.js", "/ui/rig.js", "/ui/style.css"):
        with urllib.request.urlopen(served.url + path) as response:
            assert response.headers["Cache-Control"] == "no-cache", path
            assert response.headers["ETag"], path
    # Only the UI's files are revalidated; the agent's answers are never kept (#139).
    with urllib.request.urlopen(served.url + "/health") as response:
        assert response.headers["Cache-Control"] == "no-store", "the API is not the UI's files"


# --------------------------------------------------------------------------- #
# The compiler's copies to stereo, and the mono badge
# --------------------------------------------------------------------------- #

MVERB = "http://distrho.sf.net/plugins/MVerb"  # 2 2 in plugin-ports.txt: stereo


def copies_rig(served):
    """The fake board with a stereo reverb first and the compiler's copy to
    stereo after the overdrive (gxts9, 1 1 in plugin-ports.txt), as `up
    --rig` builds a mono plugin's: invented, as the rest of the fake rig is."""
    from sushi_rig.stereo import COPY_UID

    rig = served.rig
    rig.chains["board"] = ["verb", "overdrive", "overdrive_to_stereo", "octave", "delay", "board_send"]
    for name, plugin in (("verb", {"uri": MVERB, "uid": None, "type": "lv2"}),
                         ("overdrive_to_stereo", {"uri": None, "uid": COPY_UID, "type": "internal"})):
        rig.info[name], rig.bypassed[name], rig.classes[name] = {}, False, plugin


def test_rig_js_knows_a_copy_by_its_uid_its_suffix_or_its_role_whatever_role_comes_with_it(blank):
    out = rigjs(blank, """return [
      R.roleOf('board', 'comp_to_stereo', {role: null}), R.roleOf('board', 'odd', {role: null, uid: R.COPY_UID}),
      R.roleOf('board', 'odd', {role: 'stereo'}), R.roleOf('board', 'comp', {role: null}),
      R.roleOf('board', 'board_send', null), R.roleOf('board', 'comp_to_stereo', null)];""")
    assert out == ["stereo", "stereo", "stereo", None, "send", "stereo"]


def test_the_mono_note_says_mono_and_warns_after_a_stereo_plugin(blank):
    out = rigjs(blank, """
      const u = (name, mono, width) => ({name, mono, width});
      const chain = [u('verb', false, 'stereo'), u('comp', true, 'mono'), u('drive', true, 'mono'), u('eq', false, null), u('late', true, 'mono')];
      return chain.map((_, i) => R.monoNote(chain, i));""")
    assert out[0] is None and out[3] is None
    assert out[1] == {"badge": "mono", "warn": True, "title": "after verb: this collapses its stereo width"}
    assert out[2] == {"badge": "mono", "warn": False,
                      "title": "mono: processes the left side and its output is copied to both"}, \
        "nothing stereo left to collapse once a mono plugin has"
    assert out[4]["warn"] is False


def test_live_plugins_says_each_plugins_width_from_the_ports_table(served):
    import json
    import urllib.request

    copies_rig(served)
    with urllib.request.urlopen(served.url + "/live/plugins") as response:
        processors = json.loads(response.read())["processors"]
    assert processors["verb"]["width"] == "stereo" and processors["overdrive"]["width"] == "mono"
    assert processors["delay"]["width"] == "stereo"  # mda Delay, 2 2
    assert processors["board_send"]["width"] is None, "not an LV2 plugin the table lists: not said"
    assert processors["overdrive_to_stereo"]["role"] == "stereo"


@pytest.mark.parametrize("screen", ["rack", "stage"])
def test_a_copy_given_a_null_role_is_nowhere_and_its_plugin_is_marked_mono(browser, served, screen):
    """/live/plugins is made to say the copy is a plain plugin (role null, no
    uid): it is still recognised by its reserved suffix, shown nowhere on
    either screen, and its plugin carries the badge, a warning here since a
    stereo reverb comes first."""
    import json

    copies_rig(served)
    page = Page(browser, served.url + f"/#{screen}", width=1280 if screen == "rack" else 390)
    p = page.page

    def null_role(route):
        response = route.fetch()
        body = response.json()
        body["processors"]["overdrive_to_stereo"].update(role=None, uid=None)
        route.fulfill(response=response, body=json.dumps(body))

    p.route("**/live/plugins", null_role)
    p.reload()
    p.wait_for_selector(".unit" if screen == "rack" else ".card")
    expect(p.locator(f'[data-unit="verb"]')).to_have_count(1)
    expect(p.get_by_text("overdrive_to_stereo")).to_have_count(0)
    expect(p.locator('[data-unit="overdrive_to_stereo"]')).to_have_count(0)
    assert "overdrive_to_stereo" not in p.locator("#app").inner_text()
    badge = p.locator('[data-unit="overdrive"] .mono-badge')
    expect(badge).to_have_text("mono")
    expect(badge).to_have_attribute("title", "after verb: this collapses its stereo width")
    expect(badge).to_have_class(re.compile(r"\bwarn\b"))
    expect(p.locator('[data-unit="verb"] .mono-badge')).to_have_count(0)
    page.close()


def test_a_mono_plugin_with_nothing_stereo_before_it_is_marked_mono_quietly(browser, served):
    copies_rig(served)
    served.rig.chains["board"].remove("verb")
    page = rack_page(browser, served)
    badge = page.page.locator('[data-unit="overdrive"] .mono-badge')
    expect(badge).to_have_attribute("title", "mono: processes the left side and its output is copied to both")
    expect(badge).not_to_have_class(re.compile(r"\bwarn\b"))
    page.close()


# --------------------------------------------------------------------------- #
# Review of the branch (2026-11-07)
# --------------------------------------------------------------------------- #


def test_a_copy_known_only_by_its_uid_is_no_chain_change(blank):
    out = rigjs(blank, """
      const log = {log: [{op: 'add', args: {track: 'board', name: 'odd'}, previous: ['comp', 'board_send'], at: '2026-11-07T10:00:00Z'}], first: 0};
      const live = {tracks: {board: ['comp', 'odd', 'board_send']}, processors: {}, parameter_info: {}};
      const plugins = {odd: {uid: R.COPY_UID, role: null}};
      return [R.unsavedChanges(log, live, null, null, plugins).items, R.unsavedChanges(log, live, null, null, null).items.map((i) => i.kind)];""")
    assert out[0] == [], "a copy by its uid is the compiler's: no change"
    assert out[1] == ["added"], "known by nothing, it is a plugin, as before"


# --------------------------------------------------------------------------- #
# Re-review (2026-11-07)
# --------------------------------------------------------------------------- #

def test_every_notch_and_key_moves_through_a_float32_read_back(blank):
    """Sushi holds values as float32: 7 reads back as 6.9999998. Each notch
    and each key press, fed back through Math.fround as a poll would, moves
    one step the way it was turned, twenty times up and twenty down, on a
    0-10 control at 7, 9 and 3 and a 0-24 dB Level at 7."""
    out = rigjs(blank, """
      const mk = (min, max, e) => R.makeControl('x', {automatable: true, value: 0, min_domain_value: min, max_domain_value: max}, e);
      const cases = [[mk(0, 10, null), 7], [mk(0, 10, null), 9], [mk(0, 10, null), 3], [mk(0, 24, {unit: 'dB'}), 7]];
      const report = [];
      for (const [c, start] of cases) for (const dir of [1, -1]) for (const f of [R.scrolled, R.stepped]) {
        let v = Math.fround(R.fromDisplay(c, start));
        const seen = [];
        for (let i = 0; i < 20; i++) {
          const before = R.displayOf(c, v);
          const atEnd = dir > 0 ? before >= c.max - 1e-4 : before <= c.min + 1e-4;
          const next = Math.fround(f(c, v, dir));
          const moved = dir * (R.displayOf(c, next) - before);
          seen.push(atEnd ? 'end' : moved > 1e-4 ? 'moved' : 'STUCK at ' + before);
          v = next;
        }
        report.push([start, c.max, dir, f.name, seen.filter((x) => x.startsWith('STUCK'))]);
      }
      return report;""")
    stuck = [r for r in out if r[4]]
    assert stuck == [], stuck
    assert len(out) == 16


def test_a_half_typed_volume_survives_a_master_chain_change(browser):
    from ui_fake import MDA_DELAY, fixture_library

    with Served(library=fixture_library) as served:
        page = rack_page(browser, served)
        p = page.page
        master = p.locator("nav.channels .strip-master")
        expect(master).to_contain_text("0 plugins")
        field = p.locator("nav.channels").get_by_role("textbox", name="vocal volume value")
        field.click()
        p.keyboard.type("-12")
        handle = field.element_handle()
        answer = post(served, "/live/add", {"track": "master", "uri": MDA_DELAY, "name": "bus_delay"})
        assert answer["ok"], answer
        expect(master).to_contain_text("1 plugin")  # drawn in place
        assert handle.evaluate("(e) => e.isConnected && document.activeElement === e"), "not rebuilt"
        expect(field).to_have_value("-12")
        p.keyboard.press("Enter")
        until(lambda: abs(served.rig.info["vocal_send"]["gain"]["value"] - 108 / 144) < 1e-6)
        page.close()


def test_a_half_typed_volume_is_given_back_when_the_strips_must_be_rebuilt(browser):
    """A channel more on the rig (here a track the fake gains, as a restart
    into an edited file brings one) is a strip more, a rebuild: the field
    being typed in gets its focus and its text back, still to commit."""
    with Served() as served:
        page = rack_page(browser, served)
        p = page.page
        field = p.locator("nav.channels").get_by_role("textbox", name="vocal volume value")
        field.click()
        p.keyboard.type("-9")
        before = field.element_handle()
        served.rig.add_track("keys")
        expect(p.locator('nav.channels .strip[data-channel="keys"]')).to_be_visible()
        assert before.evaluate("(e) => !e.isConnected"), "the strips were rebuilt"
        field = p.locator("nav.channels").get_by_role("textbox", name="vocal volume value")
        expect(field).to_have_value("-9")
        expect(field).to_be_focused()
        p.locator("body").click(position={"x": 5, "y": 5})  # leaving commits what was typed
        until(lambda: abs(served.rig.info["vocal_send"]["gain"]["value"] - 111 / 144) < 1e-6)
        page.close()


def test_a_removed_copy_known_only_by_its_uid_is_not_listed_as_removed(blank):
    """Removed, it has left /live/plugins; the remove's own record names it."""
    out = rigjs(blank, """
      const log = {log: [{op: 'remove', args: {processor: 'comp'}, at: '2026-11-07T10:00:00Z',
        previous: {track: 'board', chain: ['comp', 'odd', 'board_send'], copy: 'odd', uid: null}}], first: 0};
      const live = {tracks: {board: ['board_send']}, processors: {}, parameter_info: {}};
      return R.unsavedChanges(log, live, null, null, {}).items.map((i) => [i.kind, i.processor]);""")
    assert out == [["removed", "comp"]]
