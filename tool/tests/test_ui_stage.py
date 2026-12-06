"""The stage's controls for a phone (#182): the lock holds every volume,
each volume has −0.5 dB and +0.5 dB buttons, and the rig is chosen from a
dropdown.

Two layers, as test_ui.py has them: rig.js's decisions imported into a bare
page (`volumeNudged`, `rigSelect`, `rigSelected`, `lockRefusal`), then the
stage driven in Chromium against a real agent over the fake rig of
`ui_fake.py`, at a phone's widths (320 and 390) and a laptop's (1280, at
#stage). The phone is Chromium with a mouse: no touch screen and no real
phone is involved, so a thumb's press is a pointer's here.

The stage is gone (step 14), and its browser tests went with the step
buttons, which the owner left off the desk (STEPS, 5 Dec 2026:
tests/REPLACED-TESTS.md). The decisions stay, with rig.js.
"""

from __future__ import annotations

import pytest

pytest.importorskip("aiohttp")

from test_ui import blank, browser, rigjs, served  # noqa: E402,F401


INF = float("-inf")


# --------------------------------------------------------------------------- #
# The decisions, pure (rig.js)
# --------------------------------------------------------------------------- #

def test_a_step_is_exactly_half_a_db_and_keeps_each_volumes_top(blank):
    out = rigjs(blank, """
      const n = (db, d, ...rest) => { const r = R.volumeNudged(db, d, ...rest); return [r.db, !!r.unchanged]; };
      const M = R.MASTER_VOLUME_MAX_DB;
      return {
        step: R.VOLUME_STEP_DB, hold: R.VOLUME_HOLD_MS, repeat: R.VOLUME_REPEAT_MS, max: R.VOLUME_REPEAT_MAX,
        channel: [n(-6, 1), n(-6, -1), n(-6.3, 1), n(-6.4, 1), n(5.8, 1), n(6, 1), n(10, 1), n(10, -1)],
        ends: [n(-60, -1), n(-Infinity, 1), n(-Infinity, -1), n(-80, 1), n(-80, -1), n(null, 1)],
        master: [n(-0.5, 1, M, true), n(-0.2, 1, M, true), n(0, 1, M, true), n(0, -1, M, true),
                 n(6, 1, M, true), n(6, -1, M, true), n(0.3, -1, M, true)],
        // The wheel's notch, for comparison: held to whole dB near one.
        wheel: R.volumeStepped(-6.4, 1).db,
        // What Sushi's 32-bit floats read back as (review of PR #184): 0 dB
        // is -0.0000029, +6 is 6.0000004, -6.3 is -6.2999954.
        f32: [n(-2.86102294921875e-06, 1, M, true), n(-2.86102294921875e-06, -1, M, true),
              n(6.000000476837158, 1), n(-6.299995422363281, 1)],
        tenTaps: (() => { let db = -6.3; for (let i = 0; i < 10; i++) db = R.volumeNudged(db + 3e-6, 1).db; return db; })(),
      };""")
    assert out["step"] == 0.5 and out["hold"] == 400 and out["repeat"] == 100 and out["max"] == 12
    assert out["channel"] == [[-5.5, False], [-6.5, False], [-5.8, False], [-5.9, False],
                              [6, False], [6, True], [10, True], [9.5, False]]
    assert out["wheel"] == -6, "a wheel notch snaps to whole dB; a button never does"
    # At the top as Sushi reads it back, + sends nothing; steps start from
    # the level to 0.1 dB, so they land on the grid and never drift.
    assert out["f32"] == [[0, True], [-0.5, False], [6, True], [-5.8, False]]
    assert out["tenTaps"] == -1.3, "ten taps from -6.3, each read back a little off, land on -1.3 exactly"
    assert out["ends"] == [[INF, False], [-60, False], [INF, True], [-79.5, False], [INF, False], [None, True]]
    # The master's 0 dB cap (#137): + stops at it, and over it (a rig from
    # before the cap) + does nothing and - goes straight to 0, as the fader does.
    assert out["master"] == [[0, False], [0, False], [0, True], [-0.5, False],
                             [6, True], [0, False], [0, False]]


def test_the_lock_holds_the_stages_volumes_and_its_switch_and_nothing_else_new(blank):
    out = rigjs(blank, """
      return {vol: R.lockRefusal(true, 'stage_volume'), sw: R.lockRefusal(true, 'stage_switch'),
        open: [R.lockRefusal(false, 'stage_volume'), R.lockRefusal(false, 'stage_switch')],
        knob: R.lockRefusal(true, 'parameter'), bypass: R.lockRefusal(true, 'bypass'), record: R.lockRefusal(true, 'record')};""")
    assert out["vol"].startswith("Locked: the stage's volumes do not move while locked")
    assert out["sw"] == "Locked: switching rigs is off while locked. Unlock to switch."
    assert out["open"] == [None, None]
    assert out["knob"] is None and out["bypass"] is None and out["record"] is None


def test_the_dropdown_shows_the_running_rig_and_choosing_another_switches(blank):
    out = rigjs(blank, """
      const up = (name, busy = null) => ({ok: true, body: {rig: {running: true, config_name: name}, agent: {busy}}});
      const down = {ok: true, body: {rig: {running: false}, agent: {busy: null}}};
      const rigs = {ok: true, body: {rigs: ['clean', 'board', 'hall']}};
      const sel = (health, chosen = null, locked = false, pending = null) =>
        R.rigSelect(R.rigPicker(health, rigs, chosen, pending), health, locked, R.rigStatus(health, null).title);
      const running = sel(up('board'), 'board');
      const chosenElsewhere = sel(up('board'), 'hall');
      const locked = sel(up('board'), 'board', true);
      const busy = sel(up('board', 'switch'), 'board');
      const mine = sel(up('board'), 'board', false, {op: 'switch', name: 'hall'});
      const none = sel(down);
      const picked = sel(down, 'clean');
      const outside = sel(up('v1-board'));
      const gone = sel(null);
      return {running, chosenElsewhere, locked, busy, mine, none, picked, outside, gone,
        switch: R.rigSelected(running, 'hall'), same: R.rigSelected(running, 'board'),
        offSwitch: R.rigSelected(locked, 'hall'), start: R.rigSelected(none, 'clean'),
        fromOutside: R.rigSelected(outside, 'clean'), empty: R.rigSelected(none, '')};""")
    r = out["running"]
    assert r["value"] == "board" and r["prompt"] is None and r["disabled"] is False and r["why"] is None
    assert r["title"] == "board", "the whole name, for when it is cut short"
    assert r["options"] == [{"value": "clean", "label": "clean"}, {"value": "board", "label": "board"},
                            {"value": "hall", "label": "hall"}]
    assert [a["op"] for a in r["actions"]] == ["stop"], "choosing is the switch; Stop stays"
    assert out["chosenElsewhere"]["value"] == "board", "the running rig is shown, whatever the rack chose"
    assert out["locked"]["disabled"] is True and out["locked"]["why"].startswith("Locked: switching rigs")
    assert out["locked"]["title"] == "board. Locked: switching rigs is off while locked. Unlock to switch."
    assert out["busy"]["disabled"] is True and out["busy"]["why"] == "switch is running: wait for it to finish."
    assert out["mine"]["disabled"] is True and out["mine"]["why"].startswith("Switching to hall…")
    assert out["none"]["value"] == "" and out["none"]["prompt"] == "Rig down", "it stands in the screen's title"
    assert [(a["op"], a["disabled"]) for a in out["none"]["actions"]] == [("start", True)]
    assert out["picked"]["value"] == "clean" and out["picked"]["prompt"] is None
    assert [(a["label"], a["disabled"]) for a in out["picked"]["actions"]] == [("Start clean", False)]
    assert out["outside"]["value"] == "" and out["outside"]["prompt"] == "v1-board (not in config/rigs/)"
    assert out["gone"]["disabled"] is True and "not answering" in out["gone"]["why"]
    assert out["gone"]["prompt"] == "Agent not answering"
    assert out["switch"] == {"op": "switch", "name": "hall"}
    assert out["same"] is None and out["offSwitch"] is None and out["empty"] is None
    assert out["start"] == {"op": "choose", "name": "clean"}
    assert out["fromOutside"] == {"op": "switch", "name": "clean"}
