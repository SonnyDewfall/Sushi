"""The desk (`#desk`): the new screen's frame, built beside the rack and the
stage (the UI plan of 2 Dec 2026, its pull request 3).

Three parts, as the other UI tests are laid out. First rig.js's decisions
for it (`R.desk*`), imported into a bare page and called: the Status plate's
six lamps from /health and /live, the Rig plate's name and word, the Load
plate, the Mode plate (Play and Edit, pull request 4) and the one rule for
what Play holds (`R.PLAY_RULE`), Undo's key, and the message line. Then
the screen in Chromium at 1280x800 against a real agent over the stand-in
rig (`ui_fake`): its plates and what they say, Master, Mute, Undo and its
second press, the message line cut and never grown, and the old screens
left as they were. Last, the rule the screen is built to (REAL-RIG.md
section 3, "nothing moves"): `assert_holds` with its strict defaults walks
the desk through every state the plan names, on the harder stand-in and the
plain one, and finds nothing.

Not here: the real rig, a phone (the desk is not laid out for one yet), and
the regions under the message line, which are empty frames until the pull
requests that fill them.
"""

from __future__ import annotations

import asyncio
import re
import sys
import time
from pathlib import Path

import pytest

import ui_wait
from layout_hold import assert_holds
from test_ui import Page, blank, browser, count_fetches, expect, pause_ahead, rigjs, run_clock, served  # noqa: F401
from ui_fake import Served, harder_rig

from sushi_rig import agent_client
from sushi_rig.live import LiveError
from sushi_rig.supervisor import exit_record

UP = {"running": True, "config_name": "electric_board", "pgid": 4242, "started_at": "2026-12-02T20:00:00+00:00",
      "uptime_seconds": 720, "rig": "electric_board", "children": {}}


def health(rig=None, **agent):
    return {"ok": True, "status": 200, "body": {"rig": UP if rig is None else rig, "agent": agent}}


def crash(name, **more):
    return {"name": name, "label": name, "pid": 4300, "returncode": 1, "signal": None, "at": "2026-12-02T21:00:00+00:00",
            "phase": "running", "config_name": "electric_board", "log": None, "pgid": UP["pgid"],
            "started_at": UP["started_at"], **more}


# GET /record's answers (agent.py `record_route`): a recorder ready, and
# each `unavailable` with its code.
READY = {"ok": True, "status": 200, "body": {"state": "idle", "stems": []}}


def unavailable(code=None, reason="why (test)"):
    return {"ok": True, "status": 200, "body": {"state": "unavailable", "reason": reason, **({"code": code} if code else {})}}


def lamps(page, h, live=None, record=READY):
    """{key: (state, word)} and the lamps in order, for `h`."""
    got = rigjs(page, "return R.deskLamps(arg.h, arg.live, arg.record);", {"h": h, "live": live, "record": record})
    return {lamp["key"]: (lamp["state"], lamp["word"]) for lamp in got}, got


def past(page, h, live=None, record=READY):
    return rigjs(page, "return R.deskPast(arg.h, arg.live, arg.record);", {"h": h, "live": live, "record": record})


LIVE_OK = {"ok": True, "status": 200, "body": {}}
RIG_AMP = {**UP, "amp_model": "amp/models/neve2.nam", "children": {"amp": {"pid": 9, "alive": True}}}


# --------------------------------------------------------------------------- #
# rig.js: the decisions
# --------------------------------------------------------------------------- #

def test_the_six_lamps_are_always_the_same_six_in_the_same_order(blank):
    cases = [None, {"ok": False, "status": 0, "reason": "the agent did not answer (Failed to fetch)"},
             health(), health(rig={"running": False}), health(busy="switch"),
             health(supervisor={"problems": [{"kind": "stuck", "message": "x"}]})]
    for h in cases:
        _, got = lamps(blank, h, LIVE_OK)
        assert [(l["key"], l["label"]) for l in got] == [
            ("agent", "Agent"), ("engine", "Engine"), ("amp", "Amp"), ("links", "Links"), ("pedals", "Pedals"),
            ("record", "Record")]
        for lamp in got:
            # A label is a word; a word is one or two; the whole is the title.
            assert len(lamp["label"].split()) == 1 and 1 <= len(lamp["word"].split()) <= 2, lamp
            assert lamp["state"] in ("ok", "bad", "off") and lamp["title"].startswith(lamp["label"]), lamp


LOGS = Path("/run/user/1000/sushi-rig/logs")


def refused_lock() -> dict:
    """/health for a rig up whose sleep lock (B6) logind refused, as the
    agent's own pieces make it: the lock's exit as the supervisor keeps it
    (`Supervisor._lock_lost`, `describe`), and the start's warning, the
    lock's "exited during startup", as the agent reads it off `up`'s
    stderr (`agent.up_warnings`). test_supervisor.py's refused-lock test is
    the start that makes these."""
    from sushi_rig.agent import up_warnings
    from sushi_rig.rig import SLEEP_LOCK, startup_exit_problem
    from sushi_rig.supervisor import Supervisor

    rig = {**UP, "log_dir": str(LOGS), "children": {SLEEP_LOCK: {"pid": 4301, "alive": False},
                                                    "sushi": {"pid": 4302, "alive": True}}}
    supervisor = Supervisor(say=lambda m: None)
    supervisor._lock_lost(exit_record(SLEEP_LOCK, 4301, 1, at="2026-12-02T20:00:01+00:00", phase="startup",
                                      config_name="electric_board", log=LOGS / "sleep-lock.log",
                                      pgid=UP["pgid"], started_at=UP["started_at"]))
    said = f"warning: {startup_exit_problem(SLEEP_LOCK, 1, LOGS)}\n"
    return health(rig, supervisor=supervisor.describe(rig), warnings=up_warnings(said), midi={"state": "listening"})


def test_a_sleep_lock_logind_refused_lights_no_lamp_and_leaves_the_rig_plate_up(blank):
    """The review of #339: a lock logind refused (polkit, or no logind) is
    the likely case for an agent run as a user service, and it costs no
    sound, yet the Agent lamp went red, the Rig plate `bad` and the message
    line said the rig had failed, with Stop, then Start, which could not
    help. It lights nothing, the plate is up, and the line says nothing of
    it after the Start notice (below)."""
    at_start = refused_lock()
    assert at_start["body"]["agent"]["supervisor"]["sleep_lock_lost"]["name"] == "sleep-lock"
    assert at_start["body"]["agent"]["warnings"]
    # A lock lost after the start (killed, logind restarted): no warning.
    later = {**at_start, "body": {**at_start["body"], "agent": {**at_start["body"]["agent"], "warnings": []}}}
    for h in (at_start, later):
        by, _ = lamps(blank, h, LIVE_OK)
        assert by == {"agent": ("ok", "answering"), "engine": ("ok", "running"), "amp": ("off", "none"),
                      "links": ("ok", "made"), "pedals": ("ok", "heard"), "record": ("ok", "ready")}
        rig = rigjs(blank, "return R.deskRig(arg.h, {ok: true, status: 200, body: {}}, {record: arg.r});",
                    {"h": h, "r": READY})
        assert (rig["word"], rig["tone"]) == ("Up 12 min", "ok"), rig
        assert past(blank, h, LIVE_OK) == []


def test_a_sleep_lock_logind_refused_is_not_the_rig_broken(blank):
    """The review of #339: `brokenView` said "Sleep-lock exited" with Restart
    and Stop for a refused lock. It is no fault of the rig's, at the start
    or after it."""
    at_start = refused_lock()
    later = {**at_start, "body": {**at_start["body"], "agent": {**at_start["body"]["agent"], "warnings": []}}}
    assert rigjs(blank, "return [R.brokenView(arg[0], {ok: true}), R.brokenView(arg[1], {ok: true})];",
                 [at_start, later]) == [None, None]


def test_a_sleep_lock_logind_refused_is_said_on_the_start_notice(blank):
    """Where the page says it: `up`'s warning, on the notice a Start from
    the page leaves, which is a success's (`ok`), in a word on its title
    and in full in its text."""
    warnings = refused_lock()["body"]["agent"]["warnings"]
    said = rigjs(blank, "return R.lifecycleOutcome('start', 'electric_board', arg);",
                 {"ok": True, "status": 200, "body": {"warnings": warnings}})
    assert said["ok"] is True and said["title"] == "Started electric_board · 1 warning", said
    assert "sleep-lock exited during startup (status 1)" in said["text"]


def test_green_when_the_rig_is_up_and_nothing_is_wrong(blank):
    by, _ = lamps(blank, health(midi={"state": "listening"}), LIVE_OK)
    assert by == {"agent": ("ok", "answering"), "engine": ("ok", "running"), "amp": ("off", "none"),
                  "links": ("ok", "made"), "pedals": ("ok", "heard"), "record": ("ok", "ready")}
    with_amp, _ = lamps(blank, health(rig=RIG_AMP, amp_wiring={"wired": True, "problems": []}), LIVE_OK)
    assert with_amp["amp"] == ("ok", "running") and with_amp["links"] == ("ok", "made")
    # With an amp, links not looked at (no look yet, or no way to tell) are
    # dark, not green: nothing has seen them made.
    for wiring in (None, {"wired": None, "problems": []}):
        unseen, _ = lamps(blank, health(rig=RIG_AMP, amp_wiring=wiring), LIVE_OK)
        assert unseen["links"] == ("off", "not looked at"), wiring
    # A take running is the recorder working: green.
    taking, _ = lamps(blank, health(), LIVE_OK, {"ok": True, "status": 200, "body": {"state": "recording"}})
    assert taking["record"] == ("ok", "recording")
    # Pedals not plugged in, or no pedals at all, are dark, not red.
    absent, _ = lamps(blank, health(midi={"state": "absent", "reason": "no pedal is connected: FBV"}), LIVE_OK)
    assert absent["pedals"] == ("off", "not connected")


def test_dark_when_off_and_the_agent_red_when_it_does_not_answer(blank):
    down, _ = lamps(blank, health(rig={"running": False, "verdict": "absent"}))
    assert down == {"agent": ("ok", "answering"), "engine": ("off", "off"), "amp": ("off", "off"),
                    "links": ("off", "off"), "pedals": ("off", "off"), "record": ("off", "off")}
    gone, got = lamps(blank, {"ok": False, "status": 0, "reason": "the agent did not answer (Failed to fetch)"})
    assert gone["agent"] == ("bad", "not answering") and "Failed to fetch" in got[0]["title"]
    assert all(gone[k] == ("off", "not known") for k in ("engine", "amp", "links", "pedals", "record"))
    asking, _ = lamps(blank, None)
    assert set(asking.values()) <= {("off", "asking"), ("off", "not known")}


def test_each_fault_lights_its_own_lamp_red_with_its_words_in_the_title(blank):
    rig_amp = RIG_AMP
    cases = [
        (health(supervisor={"crashed": [crash("sushi")]}), "engine", "exited"),
        (health(supervisor={"crashed": [crash("amp")]}), "amp", "exited"),
        (health(supervisor={"crashed": [crash("qpwgraph")]}), "links", "exited"),
        (health(supervisor={"crashed": [crash("recorder")]}), "record", "exited"),
        (health(supervisor={"problems": [{"kind": "stuck", "message": "the holder of x exited"}]}), "agent", "a problem"),
        (health(last_error={"kind": "lifecycle", "command": ["up", "x"], "message": "Sushi exited during startup"}),
         "agent", "last error"),
        # A failed read of Sushi while /live is failing: the engine's.
        (health(last_error={"kind": "live", "command": ["GET", "/live"],
                            "message": "the rig is up but Sushi is not reachable: gone"}), "engine", "not answering",
         {"ok": False, "status": 503, "reason": "Sushi is not reachable"}),
        # A call to Sushi or the recorder that failed, which the agent
        # clears when a live change works: the engine's, or the recorder's.
        (health(last_error={"kind": "live", "command": ["POST", "/live/parameter"], "message": "refused"}),
         "engine", "last error"),
        (health(last_error={"kind": "live", "command": ["POST", "/record/start"], "message": "refused"}),
         "record", "last error"),
        # The master left down after an edit, until it is put right: its
        # record and /health's `master_down`, one fault.
        (health(last_error={"kind": "master", "command": ["POST", "/live/move"], "message": "could not be put back"}),
         "engine", "master down"),
        (health(master_down={"at": "t", "message": "could not be put back", "level": -6},
                last_error={"kind": "master", "command": ["POST", "/live/move"], "message": "could not be put back"}),
         "engine", "master down"),
        # GET /record: the recorder gone, or not answering, or no take can
        # be planned; and a refusal of the question itself.
        (health(), "record", "no recorder", LIVE_OK, unavailable("no_recorder")),
        (health(), "record", "not answering", LIVE_OK, unavailable("recorder_timeout")),
        (health(), "record", "can't record", LIVE_OK, unavailable(None, "no take can be planned")),
        (health(), "record", "not answering", LIVE_OK, {"ok": False, "status": 502, "reason": "502 Bad Gateway"}),
        (health(stuck_live_calls=2), "engine", "stuck"),
        (health(amp_wiring={"wired": False, "problems": ["NAM:Input is not linked"]}), "amp", "not wired"),
        (health(warnings=["2 link(s) in x.qpwgraph were not made"]), "links", "not made"),
        (health(midi={"state": "failed", "problem": "the port is gone"}), "pedals", "failed"),
        (health(rig={**UP, "children": {"recorder": {"pid": 7, "alive": False}}}), "record", "not running"),
        # REAL-RIG.md: the AMP tile said "Neve 2" while the amp had not
        # started. Here a model named and "No amp" warned: red, not running.
        (health(rig=rig_amp, warnings=["NO AMP: amp did not start: carla exited"]), "amp", "not started"),
    ]
    for h, key, word, *more in cases:
        live = more[:1]
        by, got = lamps(blank, h, live[0] if live else LIVE_OK, more[1] if len(more) > 1 else READY)
        assert by[key] == ("bad", word), (key, by)
        assert [k for k, (state, _) in by.items() if state == "bad"] == [key], by
        lamp = next(l for l in got if l["key"] == key)
        if live and live[0] and not live[0]["ok"]:
            # /live failing and the agent's record of it: one fault, both said.
            assert "Sushi did not answer" in lamp["title"] and "Last error (GET /live)" in lamp["title"]
        assert lamp["title"].startswith(f"{lamp['label']}: {word}.\n"), lamp["title"]
    # Sushi not answering /live, whatever the agent's record says.
    by, got = lamps(blank, health(), {"ok": False, "status": 503, "reason": "SushiUnavailableError: ('failed to connect')"})
    assert by["engine"] == ("bad", "not answering") and "SushiUnavailableError" in got[1]["title"]


def test_two_faults_on_one_lamp_are_counted_and_an_earlier_runs_crash_is_not_red(blank):
    two = health(supervisor={"problems": [{"kind": "a", "message": "one"}, {"kind": "b", "message": "two"}]})
    by, got = lamps(blank, two, LIVE_OK)
    assert by["agent"] == ("bad", "2 problems") and "one" in got[0]["title"] and "two" in got[0]["title"]
    earlier = health(supervisor={"crashed": [crash("recorder", pgid=7001)]})
    by, got = lamps(blank, earlier, LIVE_OK)
    assert by["record"] == ("ok", "ready") and by["agent"] == ("ok", "answering")
    assert "Also:" in got[0]["title"] and "earlier run" in got[0]["title"]
    assert past(blank, earlier, LIVE_OK) == []
    # A failed read the agent still keeps once Sushi answers again (found
    # making the owner's screenshots: the engine lamp stayed red through a
    # switch after the engine came back), or while busy and /live unread:
    # over, so not lit, and said in the Agent's title.
    stale = {"kind": "live", "command": ["GET", "/live"], "message": "the rig is up but Sushi is not reachable: gone"}
    for h, live in ((health(last_error=stale), LIVE_OK), (health(last_error=stale, busy="switch"), None)):
        by, got = lamps(blank, h, live)
        assert all(state != "bad" for state, _ in by.values()), by
        assert "Also:\nPast: Last error (GET /live)" in got[0]["title"]
    assert past(blank, health(last_error=stale), LIVE_OK) == [], "an outage over was said while it held"
    # The retired tuner's record is passed over, as on the rack.
    by, _ = lamps(blank, health(supervisor={"crashed": [crash("fmit")]}), LIVE_OK)
    assert all(state != "bad" for state, _ in by.values())


def test_a_quiet_childs_exit_is_in_its_lamps_title_and_once_on_the_line_and_lights_nothing(blank):
    """The visualiser tap (the sound is unaffected) and the group holder (the
    children play on) exiting lit Agent and Engine red in the first version
    of this, and the line said "Agent: exited": wrong, and the test that
    held it so was wrong with it (PR #297's review). Neither is red now."""
    for child, key, word in (("vistap", "agent", "Visualiser tap exited"), ("group holder", "engine", "Group holder exited")):
        h = health(supervisor={"crashed": [crash(child)]})
        by, got = lamps(blank, h, LIVE_OK)
        assert all(state != "bad" for state, _ in by.values()), (child, by)
        lamp = next(l for l in got if l["key"] == key)
        assert f"Also:\n{child.capitalize()} exited: " in lamp["title"], lamp["title"]
        said = past(blank, h, LIVE_OK)
        assert [(i["title"], i["ok"]) for i in said] == [(word, False)] and said[0]["id"] == past(blank, h, LIVE_OK)[0]["id"]


def test_a_last_error_the_agent_never_clears_is_past_and_said_once(blank):
    """`mute`, `request` (an error the agent did not expect, the library's)
    and a kind not known here: the agent keeps them until another error
    replaces them, so they are never a standing red lamp, and so never turn
    the Rig plate red for good. They are in the Agent's title as past, and
    on the line once (`deskPast`; the page shows each for NOTICE_MS)."""
    for e in ({"kind": "mute", "command": ["mute"], "message": "the master could not be checked"},
              {"kind": "request", "command": ["GET", "/library"], "message": "ValueError: no"},
              {"kind": "request", "command": ["library"], "message": "the manifest is unreadable"},
              {"kind": "something new", "command": None, "message": "x"}):
        h = health(last_error={**e, "at": "2026-12-02T21:00:00+00:00"})
        by, got = lamps(blank, h, LIVE_OK)
        assert all(state != "bad" for state, _ in by.values()), (e, by)
        assert "Also:\nPast: Last error" in got[0]["title"] and e["message"] in got[0]["title"]
        said = past(blank, h, LIVE_OK)
        assert [i["title"] for i in said] == ["Agent: an error"] and e["message"] in said[0]["detail"]
        rig = rigjs(blank, "return R.deskRig(arg, {ok: true, status: 200, body: {}}, {record: arg.r});", {**h, "r": READY})
        assert rig["tone"] == "ok", rig


def test_the_record_lamp_reads_get_record(blank):
    """Green only when GET /record says a take can be recorded; red whenever
    the recorder cannot record with a rig up (the owner's decision of 2 Dec:
    an old run, v1 or the retired panel's, as much as a recorder gone or not
    answering, or one that cannot plan a take); dark with no rig to record
    from, and before it is read."""
    got = {name: lamps(blank, health(), LIVE_OK, record)[0]["record"] for name, record in {
        "ready": READY, "not read": None, "v1": unavailable("v1"), "panel": unavailable("panel"),
        "no rig": unavailable("no_rig"), "gone": unavailable("no_recorder"), "slow": unavailable("recorder_timeout"),
        "no plan": unavailable(None),
    }.items()}
    assert got == {"ready": ("ok", "ready"), "not read": ("off", "not read"), "v1": ("bad", "old run"),
                   "panel": ("bad", "old run"), "no rig": ("off", "off"), "gone": ("bad", "no recorder"),
                   "slow": ("bad", "not answering"), "no plan": ("bad", "can't record")}


def test_while_the_agent_is_busy_what_it_cannot_read_is_dark_and_a_crash_still_red(blank):
    by, got = lamps(blank, health(busy="switch"))
    assert by["engine"] == ("off", "switching") and by["agent"] == ("ok", "answering")
    assert "not read while the agent is switching" in got[1]["title"]
    by, _ = lamps(blank, health(busy="switch", supervisor={"crashed": [crash("amp")]}))
    assert by["amp"] == ("bad", "exited")


def test_the_rig_plate_never_reads_rig(blank):
    got = rigjs(blank, """
      const pending = {op: 'switch', name: 'electric-delay'};
      const named = (h, opts = {}) => R.deskRig(h, {ok: true, status: 200, body: {}}, opts);
      const noName = {...arg.h.body.rig, config_name: undefined};
      const busy = (rig) => ({ok: true, status: 200, body: {rig, agent: {busy: 'switch'}}});
      return {
        up: named(arg.h),
        mine: named(busy(arg.h.body.rig), {last: 'electric_board', pending}),
        nameless: named(busy(noName), {last: 'electric_board'}),
        unknown: named(busy(noName)),
        starting: named({ok: true, status: 200, body: {rig: {running: false}, agent: {busy: 'up'}}}, {last: 'clean'}),
        gone: named({ok: false, status: 0, reason: 'the agent did not answer'}, {last: 'electric_board'}),
        first: R.deskRig(null, null),
        down: named({ok: true, status: 200, body: {rig: {running: false, message: 'No rig is running.'}, agent: {}}}, {last: 'clean'}),
        problem: named({...arg.h, body: {...arg.h.body, agent: {supervisor: {problems: [{message: 'x'}]}}}}),
        noSound: R.deskRig(arg.h, {ok: false, status: 503, reason: "SushiUnavailableError: ('failed')"}),
        muted: named({...arg.h, body: {...arg.h.body, rig: {...arg.h.body.rig, muted: true}}}),
        mutedBad: named({...arg.h, body: {rig: {...arg.h.body.rig, muted: true}, agent: {supervisor: {problems: [{message: 'x'}]}}}}),
      };""", {"h": health()})
    assert (got["up"]["name"], got["up"]["word"], got["up"]["tone"]) == ("electric_board", "Up 12 min", "ok")
    # Switched from this page: the rig it goes to, and from where, in the title.
    assert (got["mine"]["name"], got["mine"]["word"], got["mine"]["tone"]) == ("electric-delay", "Switching", "busy")
    assert got["mine"]["title"] == "Switching from electric_board to electric-delay"
    # REAL-RIG.md: switching, /health named no rig, and the header read "rig".
    assert (got["nameless"]["name"], got["nameless"]["word"]) == ("electric_board", "Switching")
    assert got["unknown"]["name"] == "—"
    assert (got["starting"]["name"], got["starting"]["word"]) == ("clean", "Starting")
    assert (got["gone"]["name"], got["gone"]["word"], got["gone"]["tone"]) == ("electric_board", "Not answering", "bad")
    assert (got["first"]["name"], got["first"]["tone"]) == ("—", "off")
    assert (got["down"]["name"], got["down"]["word"], got["down"]["tone"]) == ("clean", "Off", "off")
    assert (got["problem"]["word"], got["problem"]["tone"]) == ("Up 12 min", "bad")
    # Up, but Sushi does not answer: not its uptime, as if all were well.
    assert (got["noSound"]["word"], got["noSound"]["tone"]) == ("No sound", "bad")
    assert "Up, but Sushi did not answer" in got["noSound"]["title"] and "Sushi" not in got["noSound"]["word"]
    # Muted: never the green of a healthy rig; a fault is still the louder.
    assert (got["muted"]["word"], got["muted"]["tone"]) == ("Up 12 min", "muted")
    assert got["mutedBad"]["tone"] == "bad"
    assert all(view["name"] != "rig" for view in got.values())


def test_busy_is_said_in_a_word_never_in_the_agents_own(blank):
    got = rigjs(blank, "return ['up', 'down', 'restart', 'switch', 'amp_model', 'rig file edit', null].map(R.busyWord);")
    assert got == ["Starting", "Stopping", "Restarting", "Switching", "Amp loading", "Busy", None]


def test_the_load_plate_shows_the_racks_load_and_xruns_and_says_when_they_are_bad(blank):
    got = rigjs(blank, """
      const body = (total, warn = 0.7) => ({ok: true, status: 200, body: {nodes: [{name: 'sushi', load: total, xruns: 3}],
        missing: [], budget: {quantum: 1024, rate: 48000, block_ms: 21.333}, drivers: ['x'], total_load: total, warn_at: warn}});
      const step = R.xrunsStep(null, body(0.26).body);
      const rising = {seen: {last: {}, count: 4}, added: 2};
      return {
        fine: R.deskLoad(R.loadTiles(body(0.26), true, step)),
        near: R.deskLoad(R.loadTiles(body(0.8), true, step)),
        over: R.deskLoad(R.loadTiles(body(1.23), true, rising)),
        past: R.deskLoad(R.loadTiles(body(12.345), true, {seen: {last: {}, count: 123456}, added: 1})),
        edge: R.deskLoad(R.loadTiles(body(9.99), true, {seen: {last: {}, count: 9999}, added: 0})),
        down: R.deskLoad(R.loadTiles(null, false, null)),
        none: R.deskLoad(null),
      };""")
    assert (got["fine"]["load"], got["fine"]["xruns"], got["fine"]["loadTone"], got["fine"]["xrunsTone"]) == \
        ("26%", "0 xruns", "", "")
    assert got["fine"]["title"].startswith("Load 26% · of 21.3 ms · sushi 26%") and "\nXruns 0 · since opened" in got["fine"]["title"]
    assert got["near"]["loadTone"] == "bad"
    assert (got["over"]["load"], got["over"]["xruns"], got["over"]["loadTone"], got["over"]["xrunsTone"]) == \
        ("123%", "4 xruns", "bad", "bad")
    # The widest it shows: past them, a bound, and the count in the title.
    assert (got["edge"]["load"], got["edge"]["xruns"]) == ("999%", "9999 xruns")
    assert (got["past"]["load"], got["past"]["xruns"]) == (">999%", ">9999 xruns")
    assert "Load 1235%" in got["past"]["title"] and "Xruns 123456" in got["past"]["title"]
    assert (got["down"]["load"], got["down"]["xruns"], got["down"]["loadTone"]) == ("—", "— xruns", "off")
    assert got["none"] == got["down"]


def test_the_mode_plate_is_play_and_edit_the_lock_on_and_off(blank):
    """Pull request 4: the plate that #297 held in place, showing the lock,
    now works. Locked is Play, unlocked is Edit; Edit's first press arms it
    ("Edit?"), and the line tells what a second press does."""
    got = rigjs(blank, "return {play: R.deskMode(true), armed: R.deskMode(true, true), edit: R.deskMode(false), "
                       "editArmed: R.deskMode(false, true)};")
    lights = {k: (m["play"]["lit"], m["edit"]["lit"], m["edit"]["armed"]) for k, m in got.items()}
    assert lights == {"play": (True, False, False), "armed": (True, False, True), "edit": (False, True, False),
                      "editArmed": (False, True, False)}
    assert [(m["play"]["label"], m["edit"]["label"]) for m in got.values()] == [
        ("Play", "Edit"), ("Play", "Edit?"), ("Play", "Edit"), ("Play", "Edit")]
    assert [m["tell"] for m in got.values()] == [None, "Press Edit again to edit", None, None]
    for m in got.values():
        for key in ("play", "edit"):
            assert 1 <= len(m[key]["label"].split()) <= 2 and m[key]["title"], m
        assert m["play"]["armed"] is False
    assert got["play"]["play"]["title"].startswith("Play: dials, a plugin's light, Mute, the master and Undo work")
    assert got["play"]["edit"]["title"].startswith("Edit: two presses")
    assert got["edit"]["play"]["title"].startswith("Back to Play: one press")
    # A sentence after the full stop starts with a capital (B8).
    assert got["edit"]["play"]["title"].startswith(
        "Back to Play: one press. Dials, a plugin's light, Mute, the master and Undo work")
    assert not got["armed"]["tell"].endswith("?"), "the line tells; the key asks"


def test_edit_takes_two_presses_of_its_key_and_play_one_and_the_racks_lock_is_as_it_was(blank):
    got = rigjs(blank, """
      const out = {};
      for (const key of ['lock', 'play', 'edit'])
        for (const [locked, armed] of [[true, false], [true, true], [false, false]])
          out[`${key} ${locked ? (armed ? 'armed' : 'play') : 'edit'}`] = R.modePress(locked, armed, key);
      out.other = R.modePress(true, false, 'stage');
      return out;""")
    assert got == {
        # The rack's one button, as it always was: on, a tap arms and a
        # second unlocks; off, a tap locks.
        "lock play": "arm", "lock armed": "unlock", "lock edit": "lock",
        # Play: one press from Edit; between Edit's two presses, it lets go.
        "play play": None, "play armed": "disarm", "play edit": "lock",
        # Edit: two presses of the same key.
        "edit play": "arm", "edit armed": "unlock", "edit edit": None,
        "other": None}


# What the plan holds in Play, and lets through (section 2 and REAL-RIG.md
# section 6, questions 2 and 5): the owner's.
HELD_IN_PLAY = ["add", "remove", "move", "pedal", "amp_model", "channel_volume", "panel"]
LIVE_IN_BOTH = ["dial", "bypass", "mute", "master", "undo"]


def test_one_rule_for_what_play_holds(blank):
    got = rigjs(blank, """
      const rows = Object.entries(R.PLAY_RULE).map(([a, r]) => [a, r.play, r.why || null]);
      const rule = (a, o) => R.playRule(a, o);
      return {rows, has: [...arg.held, ...arg.live, 'song'].filter((a) => !Object.hasOwn(R.PLAY_RULE, a)),
        held: arg.held.map((a) => rule(a)), live: arg.live.map((a) => rule(a)),
        song: rule('song'), unknown: rule('rename everything'),
        proto: rule('toString'),
        heldWords: R.playHeld(true, 'add'), heldEdit: R.playHeld(false, 'add'), liveWords: R.playHeld(true, 'dial'),
        songWords: R.playHeld(true, 'song'), unknownWords: R.playHeld(true, 'nothing known')};""",
        {"held": HELD_IN_PLAY, "live": LIVE_IN_BOTH})
    # Each a row of its own: an action missing from the table is held too,
    # so "held" alone would not show the row was there.
    assert got["has"] == [], "not in PLAY_RULE"
    assert got["held"] == ["held"] * len(HELD_IN_PLAY)
    assert got["live"] == ["live"] * len(LIVE_IN_BOTH)
    # Picking a song: live, one press even where it switches rig (the owner,
    # 3 Dec 2026; until then a second press there, "second", a rule now
    # gone with nothing else using it).
    assert got["song"] == "live"
    # Not in the table: held, the side to err on; a name the table's object
    # has of its own, too.
    assert got["unknown"] == "held" and got["proto"] == "held"
    for action, play, why in got["rows"]:
        assert play in ("live", "held"), action
        assert (why is not None) == (play == "held"), action
    # A held press says so in two words; why is in its title.
    assert got["heldWords"] == {"text": "Edit first",
                                "title": "Held in Play: adding a plugin changes the rig's shape. Edit to change it."}
    assert len(got["heldWords"]["text"].split()) <= 2
    assert got["heldEdit"] is None and got["liveWords"] is None and got["songWords"] is None
    assert got["unknownWords"]["title"] == "Held in Play: it changes the rig. Edit to change it."


# Every op the old screens' lock refused (rig.js's `LOCK_OPS`, removed with
# the old page), frozen here, each with what the desk's rule calls it: the
# stage's volume is a channel's, its rig picker is a switch. Play holds
# every one (the test below); the desk tests that say an action was or was
# not the old lock's read it here.
OLD_LOCK_OPS = {"move": "move", "add": "add", "remove": "remove", "load_channel": "load_channel",
                "remove_channel": "remove_channel", "move_channel": "move_channel", "amp_model": "amp_model",
                "amp_on": "amp_on", "add_amp": "add_amp", "pedal": "pedal", "reload": "reload", "setlist": "setlist",
                "stage_volume": "channel_volume", "stage_switch": "switch"}


def test_play_holds_everything_the_lock_refused_and_what_the_rack_let_through(blank):
    """Play is the lock on, with one rule where the lock had two
    (DESIGN-REVIEW.md 4.1): whatever the old lock refused, on either screen
    (`OLD_LOCK_OPS`), Play holds, each by a row of its own; what it let
    through on the rack and Play holds is listed."""
    assert len(OLD_LOCK_OPS) == 14
    got = rigjs(blank, """return Object.entries(arg).map(([op, action]) =>
        [op, Object.hasOwn(R.PLAY_RULE, action), R.playRule(action), R.playHeld(true, action), R.playHeld(false, action)]);""",
                OLD_LOCK_OPS)
    for op, row, rule, play, edit in got:
        assert row, f"{op}: no row for {OLD_LOCK_OPS[op]} in PLAY_RULE"
        assert rule == "held", op
        assert play and play["title"].startswith("Held in Play: "), op
        assert edit is None, op
    # What the lock let through, sound, is not among them, and is live.
    assert not {"parameter", "bypass", "dial"} & set(OLD_LOCK_OPS)
    assert rigjs(blank, "return [R.playRule('dial'), R.playRule('bypass')];") == ["live", "live"]
    # The rack's volumes, its rig picker and a plugin's other controls on the
    # stage were not behind the lock; in Play they are held. A song is not.
    assert not {"volume", "switch", "panel", "song", "input", "revert"} & set(OLD_LOCK_OPS)
    held = rigjs(blank, "return ['channel_volume', 'switch', 'panel', 'input', 'revert', 'song'].map((a) => R.playRule(a));")
    assert held == ["held"] * 5 + ["live"]


# Undo steps (GET /undo's `next`), as the agent writes them: a live step by
# its `op`, a file's by its `act`.
UNDO_STEPS = [
    ({"kind": "live", "op": "parameter", "label": "overdrive · drive"}, None),
    ({"kind": "live", "op": "bypass", "label": "bypass delay"}, None),
    ({"kind": "live", "op": "amp", "label": "amp · gain"}, None),
    ({"kind": "live", "op": "move", "label": "move delay"}, "moving a plugin"),
    ({"kind": "live", "op": "add", "label": "add delay"}, "adding a plugin"),
    ({"kind": "live", "op": "remove", "label": "remove delay"}, "removing a plugin"),
    ({"kind": "live", "op": "amp_model", "label": "amp model"}, "changing the amp's model"),
    ({"kind": "file", "act": "pedal", "label": "pedal B"}, "assigning a pedal"),
    ({"kind": "file", "act": "load", "label": "load vocal"}, "loading a channel"),
    ({"kind": "file", "act": "revert", "label": "revert x"}, "a revert"),
    ({"kind": "file", "act": "remove_channel", "label": "remove vocal"}, "removing a channel"),
    ({"kind": "file", "act": "add_amp", "label": "add amp"}, "adding an amp"),
    ({"kind": "file", "act": "reload", "label": "reload x"}, "a reload"),
    ({"kind": "file", "act": "move_channel", "label": "move vocal"}, "moving a channel"),
    ({"kind": "setlist", "act": "setlist_songs", "label": "songs of gig"}, "editing a setlist"),
    ({"kind": "file", "act": "channel", "label": "add channel"}, "adding a channel"),
    ({"kind": "file", "act": "input", "label": "input of vocal"}, "changing a channel's input"),
    ({"kind": "file", "act": "save", "label": "save x"}, None),
    ({"kind": "none", "act": "save_as", "label": "save as y"}, "the rigs are made"),
    ({"kind": "file", "act": "new_rig", "label": "new rig y"}, "the rigs are made"),
    ({"kind": "bin", "act": "delete", "label": "delete y"}, "the rigs are made"),
    ({"kind": "file", "label": "an older step"}, "it changes the rig"),
]


def test_undo_works_in_play_and_the_step_it_would_take_back_is_held_as_what_it_takes_back(blank):
    got = rigjs(blank, """return arg.steps.map(([next]) => {
        const answer = {ok: true, body: {next: {seq: 4, ...next}}};
        return {play: R.deskUndoHeld(answer, true), edit: R.deskUndoHeld(answer, false),
                lock: R.undoButton(answer, {locked: true}).disabled};});""", {"steps": UNDO_STEPS})
    for (step, why), g in zip(UNDO_STEPS, got):
        assert g["edit"] is None, step
        if why is None:
            assert g["play"] is None, step
            continue
        held = g["play"]
        assert held["text"] == "Edit first", step
        assert held["title"].startswith(f"{step['label']}: held in Play, since {why}"), held
        assert "Locked" not in held["title"], "the desk's words, not the lock's"
        assert held["title"].endswith("Edit to undo it."), held
    # Play holds every step the lock held on the rack, and more.
    for (step, why), g in zip(UNDO_STEPS, got):
        if g["lock"]:
            assert g["play"] is not None, step
    nothing = rigjs(blank, "return [R.deskUndoHeld({ok: true, body: {next: null}}, true), R.deskUndoHeld(null, true), "
                           "R.deskUndoHeld({ok: false, status: 0}, true)];")
    assert nothing == [None, None, None]


def test_undo_asks_on_its_own_key_and_the_line_only_tells(blank):
    got = rigjs(blank, """
      const view = R.undoButton({ok: true, body: {next: {seq: 3, kind: 'live', label: 'bypass delay', op: 'bypass'}}});
      return {plain: R.deskUndo(view), nothing: R.deskUndo(R.undoButton({ok: true, body: {next: null}})),
              drop: R.deskUndo(view, 'drop'), restart: R.deskUndo(view, 'restart')};""")
    assert got["plain"] == {"label": "Undo", "disabled": False, "armed": False, "tell": None, "title": "Undo bypass delay"}
    assert (got["nothing"]["label"], got["nothing"]["disabled"], got["nothing"]["title"]) == ("Undo", True, "Nothing to undo")
    assert (got["drop"]["label"], got["drop"]["armed"], got["drop"]["tell"]) == ("Undo?", True, "Undo again drops the unsaved changes")
    assert got["restart"]["tell"] == "Undo again restarts the rig"
    # The line tells; it never puts a question to the player.
    assert not got["drop"]["tell"].endswith("?") and not got["restart"]["tell"].endswith("?")


def test_a_held_undo_stands_only_for_its_step_and_while_undo_can_be_pressed(blank):
    got = rigjs(blank, """
      const answer = (seq) => ({ok: true, body: {next: seq === null ? null : {seq, kind: 'live', label: 'bypass delay', op: 'bypass'}}});
      const view = (a, locked = false) => R.undoButton(a, {locked});
      const ask = {what: 'drop', seq: 3};
      const move = {ok: true, body: {next: {seq: 3, kind: 'live', label: 'move delay', op: 'move'}}};
      return {same: R.deskAskStands(ask, answer(3), view(answer(3))),
              moved: R.deskAskStands(ask, answer(4), view(answer(4))),
              none: R.deskAskStands(ask, answer(null), view(answer(null))),
              locked: R.deskAskStands(ask, move, view(move, true)),
              unlocked: R.deskAskStands(ask, move, view(move, false)),
              noAsk: R.deskAskStands(null, answer(3), view(answer(3)))};""")
    assert got == {"same": True, "moved": False, "none": False, "locked": False, "unlocked": True, "noAsk": False}


def test_undos_words_on_the_line_are_the_pages_own(blank):
    got = rigjs(blank, """return [
      R.deskUndoWords(R.undoOutcome({ok: true, body: {said: 'Undone: bypass delay', how: 'live'}})),
      R.deskUndoWords(R.undoOutcome({ok: false, status: 500, reason: '500 Internal Server Error'})),
      R.deskUndoWords(R.undoOutcome({ok: false, status: 409, code: 'changed', reason: 'the newest step is another'}))];""")
    assert (got[0]["title"], got[0]["ok"]) == ("Undone: bypass delay", True)
    assert (got[1]["title"], got[1]["ok"]) == ("Not undone", False) and "500 Internal Server Error" in got[1]["detail"]
    assert got[2]["title"] == "Changed: press again" and got[2]["detail"] == "the newest step is another"


def test_the_message_line_says_the_newest_thing_and_keeps_all_of_it_for_its_title(blank):
    got = rigjs(blank, """
      const items = [{id: 'a', ok: true, title: 'Unmuted', n: 1, at: 10},
                     {id: 'b', ok: false, title: 'Not changed: master · gain', said: 'the agent did not answer',
                      detail: 'the agent did not answer (Failed to fetch)', n: 3, at: 30},
                     {id: 'c', ok: true, title: 'Muted', tone: 'bad', n: 2, at: 20}];
      return {
        newest: R.deskMessage(items),
        muted: R.deskMessage(items.filter((i) => i.id !== 'b')),
        busy: R.deskMessage(items, {busy: 'Undoing…'}),
        ask: R.deskMessage(items, {busy: 'Undoing…', ask: {tell: 'Undo again restarts the rig', at: 40}}),
        rest: R.deskMessage([]),
      };""")
    # The page's own words on the line; the agent's only in the title.
    assert got["newest"] == {"text": "Not changed: master · gain",
                             "title": "Not changed: master · gain\nthe agent did not answer\nthe agent did not answer (Failed to fetch)",
                             "tone": "bad", "at": 30}
    assert (got["muted"]["text"], got["muted"]["tone"]) == ("Muted", "bad")
    assert (got["busy"]["text"], got["busy"]["tone"]) == ("Undoing…", "busy")
    assert (got["ask"]["text"], got["ask"]["tone"], got["ask"]["at"]) == ("Undo again restarts the rig", "bad", 40)
    assert got["rest"] == {"text": "", "title": "", "tone": "rest", "at": None}


def test_each_red_lamp_is_said_once_on_the_line_under_its_own_id(blank):
    got = rigjs(blank, """
      const one = R.deskLamps(arg.one, {ok: true, body: {}});
      const two = R.deskLamps(arg.two, {ok: true, body: {}});
      return {one: R.deskLampItems(one), again: R.deskLampItems(R.deskLamps(arg.one, {ok: true, body: {}})),
              two: R.deskLampItems(two), none: R.deskLampItems(R.deskLamps(arg.fine, {ok: true, body: {}}))};""",
        {"one": health(supervisor={"problems": [{"kind": "a", "message": "one"}]}),
         "two": health(supervisor={"problems": [{"kind": "a", "message": "one"}, {"kind": "b", "message": "two"}]}),
         "fine": health()})
    assert [(i["title"], i["ok"]) for i in got["one"]] == [("Agent: a problem", False)]
    assert "The rig's supervisor: one" in got["one"][0]["detail"]
    assert got["again"][0]["id"] == got["one"][0]["id"], "the same fault keeps its id, so its place and time"
    assert [i["title"] for i in got["two"]] == ["Agent: 2 problems"] and got["two"][0]["id"] != got["one"][0]["id"]
    assert got["none"] == []


# --------------------------------------------------------------------------- #
# The screen
# --------------------------------------------------------------------------- #

PLATES = ["Rig", "Status", "Load", "Master", "Mute", "Mode"]
REGIONS = ["Tuner", "Song", "Record", "Rack", "Mix"]


def until(check, timeout=10.0):
    """Wait for `check`, on the agent's state or on what a Playwright handler
    fills (a `page.on("request")` list, a route's): each pause waits in a
    page still open, so Playwright delivers what it holds, and sends no
    request (`ui_wait.moment`)."""
    deadline = time.monotonic() + timeout
    while not check():
        assert time.monotonic() < deadline, "not within the time"
        ui_wait.moment(0.05)


# Edit's first press held this long (ms) where a test asks: longer than any
# test takes between its two presses, or the walk's settle, so none races
# the page's four seconds. The tests of the four seconds themselves leave it.
LONG_ARM_MS = 120000


def desk_page(browser, s, width=1280, height=800, unlocked=False, unlock_ms=None, clock=False):
    """`#desk` over `s`, drawn, with the visualiser off in this browser (as
    the rack's layout tests turn it off: it is not a state under test), and
    the lock off where `unlocked`. `unlock_ms` lengthens how long a first
    press of Edit (or the lock) stays armed (app.js, UNLOCK_MS's hook).
    `clock`: Playwright's fake clock, paused once the desk is drawn, so the
    page's time moves only as the test moves it (`run_clock`)."""
    page = Page(browser, s.url + "/#desk", width=width, height=height)
    p = page.page
    if unlock_ms is not None:
        p.add_init_script(f"window.SUSHI_TEST_UNLOCK_MS = {int(unlock_ms)};")
    p.evaluate("() => localStorage.setItem('sushi-rig.visualiser', JSON.stringify({ on: false }))")
    if unlocked:
        p.evaluate("() => localStorage.setItem('sushi-rig.locked', 'off')")
    if clock:
        p.clock.install()
        count_fetches(p)
    p.reload()
    expect(p.locator(".desk-rig-word")).to_have_text(re.compile(r"^Up "))
    expect(p.locator(".desk-load-value")).to_have_text(re.compile(r"^\d+%$"))
    if clock:
        pause_ahead(p, 1000)
    return page


def lamp(p, key):
    return p.locator(f'.desk-lamp[data-lamp="{key}"]')


def recorder_ready(p):
    """GET /record answered as a recorder ready to record, until the test
    unroutes it. The stand-ins' runs are old ones to the recorder (v1), and
    since the owner's decision of 2 Dec the Record lamp is red for a run the
    recorder cannot record, so the Rig plate is too: a test of another lamp,
    or of the plate's green, wants nothing else red."""
    p.route("**/record", lambda route: route.fulfill(json={"ok": True, "state": "idle", "stems": []})
            if route.request.method == "GET" else route.continue_())
    expect(lamp(p, "record")).to_have_attribute("data-state", "ok")


def test_the_desk_is_its_own_screen_with_six_plates_and_three_empty_regions(browser):
    with Served(harder_rig()) as s:
        page = desk_page(browser, s)
        p = page.page
        top = p.locator(".desk-top > .desk-plate")
        expect(top).to_have_count(6)
        assert [top.nth(i).get_attribute("aria-label") for i in range(6)] == PLATES
        assert [top.nth(i).locator(".desk-legend").inner_text() for i in range(6)] == [w.upper() for w in PLATES]
        under = p.locator(".desk-body .desk-plate")
        assert [under.nth(i).get_attribute("aria-label") for i in range(5)] == REGIONS
        # Every region is filled. The rack (pull request 5,
        # test_ui_desk_rack.py): its legend first, then its tabs. Those are
        # held, as the chain is, until /profiles first answers
        # (`profilesDue`), which `desk_page` does not wait for: read once
        # they are there. The mix (pull request 9, test_ui_desk_mix.py): its
        # legend first, then its strips, drawn from the same chain, so held
        # with it. Tuner, Song and Record (pull request 8,
        # test_ui_desk_left.py): each its legend first.
        expect(p.locator(".desk-rack .desk-tab").first).to_have_text("board")
        expect(p.locator(".desk-mix .desk-strip-name").first).to_have_text("board")
        for i in range(5):
            text = under.nth(i).inner_text().strip().lower()
            if REGIONS[i] == "Rack":
                assert text.split("\n")[:2] == ["rack", "board"]
            elif REGIONS[i] == "Mix":
                assert text.split("\n")[:2] == ["mix", "board"]
            else:
                assert REGIONS[i] in ("Tuner", "Song", "Record"), REGIONS[i]
                assert text.split("\n")[0] == REGIONS[i].lower()
        # The mock-up's widths, and one screen: nothing scrolls. Status,
        # Load and Master as the owner chose on 8 Dec 2026 for the Load
        # plate's Visualiser key (they were 270, 126 and 180).
        widths = p.evaluate("() => [...document.querySelectorAll('.desk-top > .desk-plate')].map((e) => e.getBoundingClientRect().width)")
        assert widths == [372, 234, 216, 126, 104, 136]
        assert p.evaluate("() => [document.documentElement.scrollWidth, document.documentElement.scrollHeight]") == [1280, 800]
        # The stand-in's run is an old one to the recorder (GET /record: v1):
        # the Record lamp is red, as the owner decided on 2 Dec, and so the
        # Rig plate; with a recorder ready, everything is green.
        expect(lamp(p, "record")).to_have_attribute("data-state", "bad")
        expect(lamp(p, "record")).to_have_attribute("aria-label", "Record: old run")
        expect(p.locator(".desk-rig-well")).to_have_attribute("data-tone", "bad")
        recorder_ready(p)
        # The Rig plate: the rig's name and state, green; the lamps lit.
        expect(p.locator(".desk-rig-name")).to_have_text("electric_board")
        expect(p.locator(".desk-rig-word")).to_have_text("Up 12 min")
        expect(p.locator(".desk-rig-well")).to_have_attribute("data-tone", "ok")
        assert p.evaluate("() => getComputedStyle(document.querySelector('.desk-rig-word')).color") == "rgb(127, 178, 74)"
        states = {k: lamp(p, k).get_attribute("data-state") for k in ("agent", "engine", "amp", "links", "pedals", "record")}
        assert states == {"agent": "ok", "engine": "ok", "amp": "off", "links": "ok", "pedals": "off", "record": "ok"}
        expect(lamp(p, "record")).to_have_attribute("aria-label", "Record: ready")
        # The lamps never show the agent's words, only their names.
        assert p.locator(".desk-lamps").inner_text().split() == ["Agent", "Engine", "Amp", "Links", "Pedals", "Record"]
        expect(lamp(p, "engine")).to_have_attribute("title", "Engine: Sushi is running and answers.")
        # Mode: the lock, locked as a page opens, is Play; both keys work.
        expect(p.locator(".desk-play")).to_have_class(re.compile(r"\blit\b"))
        expect(p.locator(".desk-edit")).not_to_have_class(re.compile(r"\blit\b"))
        expect(p.locator(".desk-play")).to_have_attribute("aria-pressed", "true")
        expect(p.locator(".desk-play")).to_have_attribute("title", re.compile(r"^Play: "))
        expect(p.locator(".desk-edit")).to_be_enabled()
        # The visualiser's settings line is the old screens', not the desk's.
        expect(p.locator("footer.visualiser-settings")).to_be_hidden()
        p.unroute_all(behavior="wait")
        page.close()


def test_load_is_never_crushed_and_reads_red_over_its_budget(browser):
    """REVIEW.md 19 and 20: the rack's LOAD and XRUNS tiles squeezed to "LO"
    and "XR". On the desk they have a plate of their own; at 1280 and wider,
    their widest values fit whole."""
    with Served(harder_rig()) as s:
        for width in (1280, 1920):
            page = desk_page(browser, s, width=width, height=900)
            p = page.page
            fits = "(e) => e.scrollWidth <= e.clientWidth && e.getBoundingClientRect().right <= e.parentElement.getBoundingClientRect().right"
            assert p.locator(".desk-load-value").evaluate(fits) and p.locator(".desk-xruns").evaluate(fits)
            assert p.locator(".desk-load").bounding_box()["width"] == 216
            assert p.locator(".desk-load-well").bounding_box()["width"] == 100

            samples = []

            def over(route):
                # The widest values the plate shows: 999% and 9999 xruns,
                # then past them. Each sample adds to the nodes' xruns.
                answer = route.fetch()
                body = answer.json()
                samples.append(1)
                body["total_load"] = 9.99 if len(samples) < 3 else 12.0
                for i, node in enumerate(body["nodes"]):
                    node["xruns"] = 0 if i or len(samples) == 1 else 9999 if len(samples) == 2 else 99999
                route.fulfill(response=answer, json=body)

            p.route("**/rig/load", over)
            expect(p.locator(".desk-load-value")).to_have_text("999%")
            expect(p.locator(".desk-load-value")).to_have_attribute("data-tone", "bad")
            expect(p.locator(".desk-xruns")).to_have_text("9999 xruns")
            assert p.locator(".desk-load-value").evaluate(fits) and p.locator(".desk-xruns").evaluate(fits)
            assert p.locator(".desk-load-well").get_attribute("title").startswith("Load 999% · over budget")
            expect(p.locator(".desk-load-value")).to_have_text(">999%")
            expect(p.locator(".desk-xruns")).to_have_text(">9999 xruns")
            assert p.locator(".desk-load-value").evaluate(fits) and p.locator(".desk-xruns").evaluate(fits)
            p.unroute_all(behavior="wait")
            page.close()


def test_master_sets_the_masters_level_as_the_racks_does(browser):
    with Served(save=True) as s:
        page = desk_page(browser, s)
        p = page.page
        master = p.locator(".desk-master").get_by_role("group", name="Master volume")
        field = master.get_by_role("textbox", name="Master volume value")
        expect(field).to_have_value("0.0 dB")
        field.click()
        p.keyboard.type("-9")
        p.keyboard.press("Enter")
        until(lambda: abs(s.rig.info["master"]["gain"]["value"] - 111 / 144) < 1e-6)
        expect(p.locator(".desk-undo")).to_have_attribute("title", "Undo master gain")
        expect(p.locator(".desk-undo")).to_be_enabled()
        slider = master.get_by_role("slider", name="Master volume")
        slider.focus()
        p.keyboard.press("ArrowUp")
        expect(field).to_have_value("−8.5 dB")
        until(lambda: abs(s.rig.info["master"]["gain"]["value"] - 111.5 / 144) < 1e-6)
        page.close()


def test_mute_mutes_the_master_and_lights_red_and_unmute_brings_it_back(browser):
    with Served(save=True) as s:
        page = desk_page(browser, s)
        p = page.page
        # A recorder ready (this stand-in has none, which is red, and louder
        # than muted on the Rig plate): so the plate is green until muted.
        p.route("**/record", lambda route: route.fulfill(json={"ok": True, "state": "idle", "stems": []})
                if route.request.method == "GET" else route.continue_())
        expect(p.locator(".desk-rig-well")).to_have_attribute("data-tone", "ok")
        key = p.locator(".desk-mute")
        expect(key).to_have_text("Mute")
        expect(key).to_have_attribute("aria-pressed", "false")
        key.click()
        until(lambda: s.rig.info["master"]["mute"]["value"] == 1.0)
        expect(key).to_have_attribute("aria-pressed", "true")
        expect(key).to_have_class(re.compile(r"\blit\b"))
        expect(key).to_have_text("Mute")
        expect(key).to_have_attribute("aria-label", "Unmute")
        expect(p.locator(".desk-msg-text")).to_have_text("Muted")
        expect(p.locator(".desk-msg")).to_have_attribute("data-tone", "bad")
        # The Rig plate: never the green of a healthy rig while silent.
        expect(p.locator(".desk-rig-well")).to_have_attribute("data-tone", "muted")
        assert p.evaluate("() => getComputedStyle(document.querySelector('.desk-rig-word')).color") == "rgb(224, 81, 75)"
        expect(p.locator(".desk-master .volume")).to_have_class(re.compile(r"\bis-muted\b"))
        # The desk's key reads Mute, so the fader says Mute all, not Unmute (#328's review).
        expect(p.locator(".desk-master .volume")).to_have_attribute(
            "title", "Muted: Mute all holds the master silent. Its level comes back when Mute all is released.")
        key.click()
        until(lambda: s.rig.info["master"]["mute"]["value"] == 0.0)
        expect(key).to_have_attribute("aria-pressed", "false")
        expect(p.locator(".desk-rig-well")).not_to_have_attribute("data-tone", "muted")
        expect(p.locator(".desk-msg-text")).to_have_text("Unmuted")
        expect(p.locator(".desk-msg")).to_have_attribute("data-tone", "ok")
        # A pedal's mute (D), seen from the agent: the key follows.
        agent_client.ask(s.url, "POST", "/rig/mute", {"muted": True})
        expect(key).to_have_attribute("aria-pressed", "true")
        p.unroute_all(behavior="wait")
        page.close()


def test_undo_takes_back_the_last_change_and_says_so_on_the_line(browser):
    with Served(save=True) as s:
        page = desk_page(browser, s)
        p = page.page
        undo = p.locator(".desk-undo")
        expect(undo).to_be_disabled()
        expect(undo).to_have_attribute("title", "Nothing to undo")
        agent_client.ask(s.url, "POST", "/live/bypass", {"processor": "delay", "bypassed": True})
        expect(undo).to_have_attribute("title", "Undo bypass delay")
        undo.click()
        until(lambda: s.rig.bypassed["delay"] is False)
        expect(p.locator(".desk-msg-text")).to_have_text(re.compile(r"bypass delay"))
        expect(p.locator(".desk-msg-time")).to_have_text(re.compile(r"\d"))
        expect(undo).to_be_disabled()
        page.close()


def dial_box(p, label, timeout=10.0):
    """The dial's box as the page draws it now, waited for until it has one:
    `bounding_box()` does not wait, and a dial redrawn just then (the rack
    after a change) had none, even just after it was seen visible."""
    from playwright.sync_api import TimeoutError as PlaywrightTimeout

    try:
        return p.wait_for_function("""(label) => {
          const e = document.querySelector(`.desk-dial[aria-label="${label}"]`);
          const r = e && e.getBoundingClientRect();
          return r && r.width > 0 && r.height > 0 ? { x: r.x, y: r.y, width: r.width, height: r.height } : null;
        }""", arg=label, timeout=timeout * 1000).json_value()
    except PlaywrightTimeout:
        raise AssertionError(f"the dial {label!r} was not drawn within {timeout} s") from None


UNDO_READ_MS = 150


def undo_read_too_soon(log):
    """The page's reads of GET /undo in `log` made while its writes had not
    paused. `log` is the page's own fetches, `[what, ms, ...]` in its clock:
    "sent" and "landed" for its writes, a landing with its HTTP status
    third; "read", with whose third ("own", `readUndo`, once the writes
    pause, or "poll"). Too soon is a write of the page's in flight, or less
    than UNDO_READ_MS since the last one landed (a millisecond less, for the
    clock's coarsening), refused or not: a write sent stops the pause and
    each landing begins it again (`request`, `undoReadLater`).
    A poll reads unless that pause runs, and it runs only while the answer
    is stale: an answered write made it so, and a read since, the page's or
    a poll's, begun after that write landed, settled it. With none answered
    since the last read a refused write leaves nothing to wait for, and a
    poll's read 38 ms after its answer (the drag having paused 199 ms, read
    once) was the page doing as it should, as is a read when the drag the
    test makes pauses past UNDO_READ_MS on a slow thread (40 ms between
    moves by its clock, up to 430 by the page's under load)."""
    too_soon = []
    for i, (what, at, *rest) in enumerate(log):
        if what != "read":
            continue
        before = log[:i]
        sent = sum(1 for w, *_ in before if w == "sent")
        landings = [(t, r) for w, t, *r in before if w == "landed"]
        if rest[:1] == ["poll"]:
            last_read = max((t for w, t, *_ in before if w == "read"), default=float("-inf"))
            answered = [t for t, r in landings if t > last_read and (not r or 200 <= r[0] < 300)]
            if sent == len(landings) and not answered:
                continue  # nothing stale: no pause to wait out
        landed = [t for t, _ in landings]
        if sent > len(landed) or (landed and at - landed[-1] < UNDO_READ_MS - 1):
            too_soon.append((round(at), rest[:1], sent - len(landed), round(at - landed[-1]) if landed else None))
    return too_soon


def test_a_dial_dragged_neither_flickers_undo_nor_reads_it_until_it_rests(browser):
    """Each write of the page's makes the step Undo shows stale, but the key
    is drawn as it was, lit throughout a dial's drag, and GET /undo is read
    once the writes pause, not once a write: no chatter to the agent while
    playing. The page's own fetches are logged in its clock."""
    with Served(save=True) as s:
        page = desk_page(browser, s)
        p = page.page
        undo = p.locator(".desk-undo")
        agent_client.ask(s.url, "POST", "/live/bypass", {"processor": "delay", "bypassed": True})
        expect(undo).to_have_attribute("title", "Undo bypass delay")
        expect(undo).to_be_enabled()
        p.evaluate("""() => {
          window.__log = []; window.__flips = 0;
          const key = document.querySelector('.desk-undo');
          new MutationObserver((records) => { window.__flips += records.length; })
            .observe(key, { attributes: true, attributeFilter: ['disabled'] });
          const real = window.fetch;
          window.fetch = async (path, opts = {}) => {
            const method = opts.method || 'GET';
            // Whose read: the page's own once its writes pause (`readUndo`), or
            // a poll's, which reads it each time for a step made elsewhere.
            if (method === 'GET' && path === '/undo') window.__log.push(['read', performance.now(),
              String(new Error().stack).includes('at readUndo ') ? 'own' : 'poll']);
            const write = method === 'POST' && path === '/live/parameter';
            if (write) window.__log.push(['sent', performance.now()]);
            const r = await real(path, opts);
            if (write) window.__log.push(['landed', performance.now(), r.status]);
            return r;
          };
        }""")
        b = dial_box(p, "overdrive Drive")
        x, y = b["x"] + b["width"] / 2, b["y"] + b["height"] / 2
        p.mouse.move(x, y)
        p.mouse.down()
        for i in range(1, 25):
            p.mouse.move(x, y - 4 * i)
            p.wait_for_timeout(40)
        p.mouse.up()
        p.wait_for_timeout(1500)  # rested: the one read, and the polls'
        log = p.evaluate("() => window.__log")
        landed = [entry[1] for entry in log if entry[0] == "landed"]
        assert len(landed) >= 18, landed
        assert undo_read_too_soon(log) == [], f"no read while the dial moves: {log}"
        # Rested, the page reads Undo once of its own. Its polls read it too,
        # one each (two in the second, most often, and a third where a push
        # of the drag's last writes polls again: "<= 3" was those).
        own = [entry[1] for entry in log if entry[0] == "read" and entry[1] > landed[-1] and entry[2] == "own"]
        assert len(own) == 1, f"the one read once the dial rests: {log}"
        assert p.evaluate("() => window.__flips") == 0, "the key never went off"
        expect(undo).to_be_enabled()
        expect(undo).not_to_have_attribute("title", "Undo bypass delay")  # the dial's step, once read
        page.close()


def test_a_write_slower_than_the_pause_mid_drag_is_waited_for_before_undo_is_read(browser):
    """The pause before GET /undo is read (UNDO_READ_MS, 150 ms) was timed
    from the last write that landed, so a write slower than it, sent as
    the one before landed, had the page read Undo mid-drag. Now nothing is
    read while a write of this page's is in flight, and the pause runs from
    the last one landing with none outstanding. One write of a dial's drag
    is held 600 ms before it goes."""
    with Served(save=True) as s:
        page = desk_page(browser, s)
        p = page.page
        undo = p.locator(".desk-undo")
        agent_client.ask(s.url, "POST", "/live/bypass", {"processor": "delay", "bypassed": True})
        expect(undo).to_have_attribute("title", "Undo bypass delay")
        p.evaluate("""() => {
          window.__log = []; let n = 0;
          const real = window.fetch;
          window.fetch = async (path, opts = {}) => {
            const method = opts.method || 'GET';
            if (method === 'GET' && path === '/undo') window.__log.push(['read', performance.now()]);
            if (method !== 'POST' || path !== '/live/parameter') return real(path, opts);
            n += 1;
            window.__log.push(['sent', performance.now(), n]);
            if (n === 4) await new Promise((done) => setTimeout(done, 600));
            const r = await real(path, opts);
            window.__log.push(['landed', performance.now(), r.status, n]);
            return r;
          };
        }""")
        b = dial_box(p, "overdrive Drive")
        x, y = b["x"] + b["width"] / 2, b["y"] + b["height"] / 2
        p.mouse.move(x, y)
        p.mouse.down()
        for i in range(1, 25):
            p.mouse.move(x, y - 4 * i)
            p.wait_for_timeout(40)
        p.mouse.up()
        p.wait_for_timeout(1500)  # rested: the one read, and a poll's
        log = p.evaluate("() => window.__log")
        sent = [entry for entry in log if entry[0] == "sent"]
        landed = [entry[1] for entry in log if entry[0] == "landed"]
        reads = [entry[1] for entry in log if entry[0] == "read"]
        held_sent = next(t for what, t, n in sent if n == 4)
        held_landed = next(entry[1] for entry in log if entry[0] == "landed" and entry[3] == 4)
        assert held_landed - held_sent >= 600, (held_sent, held_landed)
        assert len(landed) >= 6, landed
        assert [t for t in reads if held_sent < t < held_landed] == [], f"no read while the held write is in flight: {log}"
        assert undo_read_too_soon(log) == [], f"no read while a write is in flight: {log}"
        after = [t for t in reads if t > landed[-1]]
        assert after and after[0] - landed[-1] >= UNDO_READ_MS - 1, f"read {after[:1]} ms, the last write landing at {landed[-1]}"
        expect(undo).not_to_have_attribute("title", "Undo bypass delay")  # the dial's step, once read
        page.close()


def test_a_write_in_flight_holds_undo_back_only_three_seconds(blank):
    """The review of #357: Undo is not read while a write of this page's is
    in flight, as the answer would be stale, but only for UNDO_WAIT_MS (3 s)
    from when it was sent: one that hangs no longer holds it for good."""
    out = rigjs(blank, """
      const h = (starts, now) => R.writesHoldUndo(starts, now, 3000);
      return [h([], 5000), h([4000], 5000), h([2001], 5000), h([2000], 5000), h([1000, 4500], 5000), h(null, 5000)];""")
    assert out == [False, True, True, False, True, False]


def test_a_write_that_hangs_holds_the_undo_key_stale_three_seconds_not_for_good(browser):
    """The review of #357 on the desk, and of #436 here: one of this page's
    writes held unanswered (a POST stuck on a dead phone connection, a long
    switch) kept Undo from being read for as long as it hung, so a change
    another device made meanwhile never reached the key. Now the write holds
    the read back for UNDO_WAIT_MS (3 s) from when it was sent: the key
    names the other device's change after that and a poll, the write still
    held."""
    with Served(save=True) as s:
        page = desk_page(browser, s)
        p = page.page
        undo = p.locator(".desk-undo")
        expect(undo).to_have_attribute("title", "Nothing to undo")
        held = []
        p.route("**/live/bypass", lambda route: held.append(route) if route.request.method == "POST" else route.fallback())
        p.locator('.desk-unit[data-unit="delay"] .desk-light').click()
        waited(p, lambda: len(held) == 1)
        sent = time.monotonic()
        assert agent_client.ask(s.url, "POST", "/live/bypass", {"processor": "overdrive", "bypassed": True})[0] == 200
        p.wait_for_timeout(2000)
        assert undo.get_attribute("title") == "Nothing to undo", "held back while the write is young"
        expect(undo).to_have_attribute("title", "Undo bypass overdrive", timeout=4000)
        took = time.monotonic() - sent
        assert len(held) == 1 and 2.9 <= took <= 5.5, took
        print(f"the key named the other device's change {took:.2f} s after the write was sent, still held")
        p.unroute("**/live/bypass")
        let_go(held)
        page.close()


def test_a_write_landing_beside_one_hung_past_three_seconds_has_undo_read_after_the_pause(browser):
    """The review of #444: with a write of this page's hung past UNDO_WAIT_MS
    (3 s), another that lands still has GET /undo read by the page once the
    writes pause (UNDO_READ_MS after it), as with nothing in flight: the
    hung one holds nothing back now (`undoHeld`), so the pause is begun
    (`undoReadLater`), not left to the next poll."""
    with Served(save=True) as s:
        page = desk_page(browser, s)
        p = page.page
        undo = p.locator(".desk-undo")
        expect(undo).to_have_attribute("title", "Nothing to undo")
        held = []

        def first_held(route):
            if route.request.method == "POST" and not held:
                held.append(route)
            else:
                route.fallback()

        p.route("**/live/bypass", first_held)
        p.evaluate("""() => {
          window.__log = [];
          const real = window.fetch;
          window.fetch = async (path, opts = {}) => {
            const method = opts.method || 'GET';
            if (method === 'GET' && path === '/undo') window.__log.push(['read', performance.now(),
              String(new Error().stack).includes('at readUndo ') ? 'own' : 'poll']);
            const write = method === 'POST' && path === '/live/bypass';
            if (write) window.__log.push(['sent', performance.now()]);
            const r = await real(path, opts);
            if (write) window.__log.push(['landed', performance.now(), r.status]);
            return r;
          };
        }""")
        p.locator('.desk-unit[data-unit="delay"] .desk-light').click()
        waited(p, lambda: len(held) == 1)
        # Past UNDO_WAIT_MS by the page's clock since the hung one was sent.
        waited(p, lambda: p.evaluate("() => performance.now() - window.__log.find((e) => e[0] === 'sent')[1]") > 3100,
               timeout=10.0)
        p.locator('.desk-unit[data-unit="overdrive"] .desk-light').click()
        until(lambda: s.rig.bypassed["overdrive"] is True)

        def landed():
            return [entry for entry in p.evaluate("() => window.__log") if entry[0] == "landed"]

        waited(p, lambda: len(landed()) == 1)
        landing = landed()[0][1]
        waited(p, lambda: any(e[0] == "read" and e[2] == "own" and e[1] > landing
                              for e in p.evaluate("() => window.__log")))
        log = p.evaluate("() => window.__log")
        own = [e[1] for e in log if e[0] == "read" and e[2] == "own" and e[1] > landing]
        assert landed()[0][2] == 200 and len(held) == 1, log
        assert own[0] - landing >= UNDO_READ_MS - 1, f"read once the writes pause: {log}"
        expect(undo).to_have_attribute("title", "Undo bypass overdrive")
        p.unroute("**/live/bypass")
        let_go(held)
        page.close()


def test_a_write_that_hangs_as_the_clock_steps_back_still_holds_undo_three_seconds_only(browser):
    """The re-review of #357: a write's age was by the wall clock, so a clock
    stepped back (a laptop's time set right) left a hung write younger than
    3 s for as long as the step, and the Undo key stale. It is by
    `performance.now()`, which never steps back. The page's clock installed,
    the wall clock stepped back an hour with the write held."""
    with Served(save=True) as s:
        page = desk_page(browser, s)
        p = page.page
        p.clock.install()
        p.reload()
        undo = p.locator(".desk-undo")
        expect(undo).to_have_attribute("title", "Nothing to undo")
        held = []
        p.route("**/live/bypass", lambda route: held.append(route) if route.request.method == "POST" else route.fallback())
        p.locator('.desk-unit[data-unit="delay"] .desk-light').click()
        waited(p, lambda: len(held) == 1)
        now = p.evaluate("() => Date.now()")
        p.clock.set_system_time((now - 3_600_000) / 1000)  # Playwright's Python clock takes seconds
        sent = time.monotonic()
        assert agent_client.ask(s.url, "POST", "/live/bypass", {"processor": "overdrive", "bypassed": True})[0] == 200
        expect(undo).to_have_attribute("title", "Undo bypass overdrive", timeout=6000)
        assert len(held) == 1 and time.monotonic() - sent <= 5.5
        p.unroute("**/live/bypass")
        let_go(held)
        page.close()


def test_undo_pressed_before_the_page_reads_finds_nothing_left_and_says_so(browser):
    """A press while the step is stale waits for GET /undo; where that says
    there is nothing left (another page undid it all meanwhile) the line says
    so and nothing is sent."""
    with Served(save=True) as s:
        page = desk_page(browser, s)
        p = page.page
        undo = p.locator(".desk-undo")
        agent_client.ask(s.url, "POST", "/live/bypass", {"processor": "overdrive", "bypassed": True})
        expect(undo).to_have_attribute("title", "Undo bypass overdrive")
        held, sent, holding = [], [], [True]
        p.route("**/undo", lambda route: held.append(route) if holding and route.request.method == "GET"
                else route.fallback())
        p.on("request", lambda r: sent.append(r.post_data_json)
             if r.method == "POST" and r.url.endswith("/undo") else None)
        p.locator('.desk-unit[data-unit="delay"] .desk-light').click()
        until(lambda: s.rig.bypassed["delay"] is True)
        for _ in range(2):  # elsewhere: the light, then the overdrive
            assert agent_client.ask(s.url, "POST", "/undo", {"restart": False})[0] == 200
        assert s.rig.bypassed["delay"] is False and s.rig.bypassed["overdrive"] is False
        expect(undo).to_be_enabled()
        undo.click()
        expect(undo).to_have_attribute("title", "Undoing…")
        holding.clear()
        for route in held:
            route.fallback()
        expect(p.locator(".desk-msg-text")).to_have_text("Nothing to undo")
        expect(undo).to_have_attribute("title", "Nothing to undo")
        assert sent == []
        p.unroute_all(behavior="wait")
        page.close()


def test_where_undo_must_ask_its_key_asks_and_a_second_press_answers(browser):
    """The agent holds an Undo that would drop unsaved changes (`unsaved`):
    the rack asks "Drop changes?" in its activity zone; the desk's key turns
    to "Undo?" and the line says what a second press does. The second press
    sends what the rack's Yes sends; left alone, the key goes back."""
    with Served(save=True) as s:
        page = desk_page(browser, s)
        p = page.page
        undo = p.locator(".desk-undo")
        agent_client.ask(s.url, "POST", "/live/bypass", {"processor": "delay", "bypassed": True})
        expect(undo).to_be_enabled()
        sent = []

        def held(route):
            if route.request.method != "POST":
                route.continue_()
                return
            sent.append(route.request.post_data_json)
            if len(sent) == 1:
                route.fulfill(status=409, json={"ok": False, "code": "unsaved", "reason": "unsaved changes (test)"})
            else:
                route.continue_()

        p.route("**/undo", held)
        width = undo.bounding_box()["width"]
        undo.click()
        expect(undo).to_have_text("Undo?")
        expect(undo).to_have_class(re.compile(r"\barmed\b"))
        assert undo.bounding_box()["width"] == width
        expect(p.locator(".desk-msg-text")).to_have_text("Undo again drops the unsaved changes")
        undo.click()
        # `held` runs only while Playwright is pumped: the click can return
        # before the second POST reaches it, and `until` only sleeps.
        # Imported here: test_ui_desk_library imports this module.
        from test_ui_desk_library import pumped_until
        pumped_until(p, lambda: len(sent) == 2)
        assert sent[0] == {"restart": False, "seq": 1}
        assert sent[1] == {"restart": False, "seq": 1, "discard": True}
        until(lambda: s.rig.bypassed["delay"] is False)
        expect(undo).to_have_text("Undo")
        # Asked again and left alone: not done, and the key is Undo again.
        agent_client.ask(s.url, "POST", "/live/bypass", {"processor": "delay", "bypassed": True})
        expect(undo).to_be_enabled()
        sent.clear()
        undo.click()
        expect(undo).to_have_text("Undo?")
        expect(undo).to_have_text("Undo", timeout=12000)
        assert len(sent) == 1 and s.rig.bypassed["delay"] is True
        p.unroute_all(behavior="wait")
        page.close()


def hold_undo(p, sent):
    """Route POST /undo: the first held by the agent for unsaved changes
    (409 `unsaved`), the rest on to the agent; what each sent, in `sent`."""
    def held(route):
        if route.request.method != "POST":
            route.fallback()  # to a route set before this one, or the agent
            return
        sent.append(route.request.post_data_json)
        if len(sent) == 1:
            route.fulfill(status=409, json={"ok": False, "code": "unsaved", "reason": "unsaved changes (test)"})
        else:
            route.continue_()

    p.route("**/undo", held)


def test_a_held_undo_answers_for_the_step_it_held_never_a_newer_one(browser):
    """PR #297's review: the second press sent the newest step's number, so
    a change made between the two presses could be undone in its place. It
    sends the step held; the agent, which has moved on, refuses `changed`.
    The page's own read of the next step is held still here, so the key is
    not let go first (`deskAskStands`, the test after this one)."""
    with Served(save=True) as s:
        page = desk_page(browser, s)
        p = page.page
        undo = p.locator(".desk-undo")
        agent_client.ask(s.url, "POST", "/live/bypass", {"processor": "delay", "bypassed": True})
        expect(undo).to_have_attribute("title", "Undo bypass delay")
        sent, frozen = [], agent_client.ask(s.url, "GET", "/undo")[1]
        assert frozen["next"]["seq"] == 1
        p.route("**/undo", lambda route: route.fulfill(json=frozen) if route.request.method == "GET" else route.fallback())
        hold_undo(p, sent)
        undo.click()
        expect(undo).to_have_text("Undo?")
        agent_client.ask(s.url, "POST", "/live/bypass", {"processor": "overdrive", "bypassed": True})
        p.wait_for_timeout(1500)  # a poll or two, with the next step held still
        expect(undo).to_have_text("Undo?")
        undo.click()
        # `sent` is filled by `hold_undo`'s handler, which runs only while
        # Playwright is pumped, as in the test above.
        from test_ui_desk_library import pumped_until
        pumped_until(p, lambda: len(sent) == 2)
        assert sent[1] == {"restart": False, "seq": 1, "discard": True}
        expect(p.locator(".desk-msg-text")).to_have_text("Changed: press again")
        assert s.rig.bypassed["overdrive"] is True and s.rig.bypassed["delay"] is True, "nothing undone"
        p.unroute_all(behavior="wait")
        page.close()


def test_a_held_undo_is_let_go_when_the_next_step_changes(browser):
    with Served(save=True) as s:
        page = desk_page(browser, s)
        p = page.page
        undo = p.locator(".desk-undo")
        agent_client.ask(s.url, "POST", "/live/bypass", {"processor": "delay", "bypassed": True})
        expect(undo).to_have_attribute("title", "Undo bypass delay")
        sent = []
        hold_undo(p, sent)
        undo.click()
        expect(undo).to_have_text("Undo?")
        armed = time.monotonic()
        agent_client.ask(s.url, "POST", "/live/bypass", {"processor": "overdrive", "bypassed": True})
        expect(undo).to_have_text("Undo")
        assert time.monotonic() - armed < 6, "let go for the change, not by its 8 s timer"
        expect(undo).to_have_attribute("title", "Undo bypass overdrive")
        assert len(sent) == 1
        p.unroute_all(behavior="wait")
        page.close()


def test_a_held_undo_is_let_go_when_undo_cannot_be_pressed(browser):
    """Held for a move (a structural step), unlocked; then Play pressed:
    Undo cannot be pressed for that step now, so the held press is let go,
    the step's number unchanged."""
    with Served(save=True) as s:
        page = desk_page(browser, s, unlocked=True)
        p = page.page
        undo = p.locator(".desk-undo")
        expect(p.locator(".desk-edit")).to_have_class(re.compile(r"\blit\b"))
        agent_client.ask(s.url, "POST", "/live/move", {"processor": "delay", "direction": "up"})
        expect(undo).to_have_attribute("title", re.compile(r"^Undo move"))
        expect(undo).to_be_enabled()
        sent = []
        hold_undo(p, sent)
        undo.click()
        expect(undo).to_have_text("Undo?")
        seq = agent_client.ask(s.url, "GET", "/undo")[1]["next"]["seq"]
        p.locator(".desk-play").click()
        expect(p.locator(".desk-play")).to_have_class(re.compile(r"\blit\b"))
        expect(undo).to_have_text("Undo", timeout=3000)
        expect(undo).to_be_disabled()
        expect(undo).to_have_attribute("title", re.compile(r"^move .*: held in Play, since moving a plugin"))
        assert agent_client.ask(s.url, "GET", "/undo")[1]["next"]["seq"] == seq and len(sent) == 1
        p.unroute_all(behavior="wait")
        page.close()


def test_mute_held_faded_by_an_undo_still_says_what_its_press_answered(browser):
    """#410's review, Low: while an Undo is under way Mute all's key is
    faded, and the press's answer it was showing (Muted, until a poll after
    it reads the agent) was dropped with it, so the key read "Mute all" on a
    muted rig. /health is held here, so the answer is all the page has of
    the mute; then Undo is pressed, and stays under way (its POST, if sent,
    held too). Faded, the key still says Unmute."""
    with Served(save=True) as s:
        page = desk_page(browser, s)
        p = page.page
        key, undo = p.locator(".desk-mute"), p.locator(".desk-undo")
        agent_client.ask(s.url, "POST", "/live/bypass", {"processor": "delay", "bypassed": True})
        expect(undo).to_have_attribute("title", "Undo bypass delay")
        expect(key).to_have_attribute("aria-label", "Mute all")
        polls, undos, holding = [], [], [True]
        p.route("**/health", lambda route: polls.append(route) if holding else route.fallback())
        p.route("**/undo", lambda route: undos.append(route) if holding and route.request.method == "POST"
                else route.fallback())
        key.click()
        expect(key).to_have_attribute("aria-pressed", "true")
        expect(key).to_have_attribute("aria-label", "Unmute")
        assert agent_client.ask(s.url, "GET", "/health")[1]["rig"]["muted"] is True, "the agent muted"
        undo.click()
        expect(undo).to_have_attribute("title", "Undoing…")
        expect(key).to_be_disabled()
        p.wait_for_timeout(500)  # a render or two with the Undo under way
        expect(key).to_be_disabled()
        expect(key).to_have_attribute("aria-label", "Unmute")
        expect(key).to_have_attribute("aria-pressed", "true")
        holding.clear()
        for route in polls + undos:
            route.fallback()
        # Let go (Playwright carries the held requests on only while it is
        # waited on): the Undo lands, the key comes back, still Unmute.
        expect(undo).to_have_attribute("title", "Nothing to undo")
        assert s.rig.bypassed["delay"] is False
        expect(key).to_be_enabled()
        expect(key).to_have_attribute("aria-label", "Unmute")
        p.unroute_all(behavior="wait")
        page.close()


LIT = re.compile(r"\blit\b")
ARMED = re.compile(r"\barmed\b")
HELD = re.compile(r"\bheld\b")


def stored_lock(p):
    return p.evaluate("() => localStorage.getItem('sushi-rig.locked')")


def test_edit_takes_two_presses_play_one_and_the_mode_is_kept_in_this_browser(browser):
    """The presses, with a first press held long (`LONG_ARM_MS`), so no
    pair of them races the page's four seconds; the next test has those."""
    with Served() as s:
        page = desk_page(browser, s, unlock_ms=LONG_ARM_MS)
        p = page.page
        play, edit, line = p.locator(".desk-play"), p.locator(".desk-edit"), p.locator(".desk-msg")
        boxes = [play.bounding_box(), edit.bounding_box()]
        expect(play).to_have_class(LIT)
        # The first press arms Edit: still Play, the key asks, the line tells.
        edit.click()
        expect(edit).to_have_text("Edit?")
        expect(edit).to_have_class(ARMED)
        expect(play).to_have_class(LIT)
        expect(edit).not_to_have_class(LIT)
        expect(p.locator(".desk-msg-text")).to_have_text("Press Edit again to edit")
        expect(line).to_have_attribute("data-tone", "ask")
        expect(p.locator(".desk-msg-time")).to_have_text(re.compile(r"\d"))
        assert stored_lock(p) != "off"
        assert [play.bounding_box(), edit.bounding_box()] == boxes
        # The second: Edit, kept in this browser under the lock's key.
        edit.click()
        expect(edit).to_have_class(LIT)
        expect(edit).to_have_text("Edit")
        expect(edit).to_have_attribute("aria-pressed", "true")
        expect(play).not_to_have_class(LIT)
        expect(play).to_have_attribute("title", re.compile(r"^Back to Play: one press"))
        expect(line).not_to_have_attribute("data-tone", "ask")
        assert stored_lock(p) == "off"
        assert [play.bounding_box(), edit.bounding_box()] == boxes
        edit.click()
        expect(edit).to_have_class(LIT)
        p.reload()
        expect(p.locator(".desk-rig-word")).to_have_text(re.compile(r"^Up "))
        expect(edit).to_have_class(LIT)
        # One press back to Play.
        play.click()
        expect(play).to_have_class(LIT)
        expect(edit).not_to_have_class(LIT)
        assert stored_lock(p) == "on"
        # Play between Edit's two presses lets go of the first: the next
        # press of Edit is a first again.
        edit.click()
        expect(edit).to_have_text("Edit?")
        play.click()
        expect(edit).to_have_text("Edit")
        expect(edit).not_to_have_class(ARMED)
        expect(line).not_to_have_attribute("data-tone", "ask")
        edit.click()
        expect(edit).to_have_text("Edit?")
        edit.click()
        expect(edit).to_have_class(LIT)
        assert stored_lock(p) == "off"
        assert [play.bounding_box(), edit.bounding_box()] == boxes
        page.close()


def test_a_first_press_of_edit_left_alone_is_let_go_after_four_seconds(browser):
    """The page's own four seconds, not lengthened: armed, and let go by
    the time, still in Play, the line no longer telling."""
    with Served() as s:
        page = desk_page(browser, s)
        p = page.page
        play, edit, line = p.locator(".desk-play"), p.locator(".desk-edit"), p.locator(".desk-msg")
        assert p.evaluate("() => window.SUSHI_TEST_UNLOCK_MS") is None
        armed = time.monotonic()
        edit.click()
        expect(edit).to_have_text("Edit?")
        expect(line).to_have_attribute("data-tone", "ask")
        expect(edit).to_have_text("Edit", timeout=8000)
        assert time.monotonic() - armed >= 3.9, "let go by the four seconds"
        expect(edit).not_to_have_class(ARMED)
        expect(play).to_have_class(LIT)
        expect(line).not_to_have_attribute("data-tone", "ask")
        assert stored_lock(p) != "off"
        page.close()


def test_a_press_play_holds_stays_in_place_unlit_and_the_line_says_so(browser):
    """The desk's one control Play holds so far: Undo, when the step it
    would take back is one Play holds (a plugin moved). Its key stays, unlit,
    its title saying why; a press sends nothing and the line says "Edit
    first", the why in its title. In Edit the same key undoes it."""
    with Served(save=True) as s:
        page = desk_page(browser, s)
        p = page.page
        undo, line = p.locator(".desk-undo"), p.locator(".desk-msg")
        box = undo.bounding_box()
        before = list(s.rig.chains["board"])
        agent_client.ask(s.url, "POST", "/live/move", {"processor": "delay", "direction": "up"})
        why = r": held in Play, since moving a plugin changes the rig's shape\. Edit to undo it\.$"
        expect(undo).to_have_attribute("title", re.compile(r"^move .*" + why))
        expect(undo).to_have_class(HELD)
        expect(undo).to_have_attribute("aria-disabled", "true")
        expect(undo).to_be_disabled()
        assert undo.evaluate("(e) => e.disabled") is False, "pressable, so it can say why"
        assert undo.evaluate("(e) => Number(getComputedStyle(e).opacity)") < 1
        expect(undo).to_have_text("Undo")
        seq = agent_client.ask(s.url, "GET", "/undo")[1]["next"]["seq"]
        sent = []
        p.on("request", lambda r: sent.append(r.url) if r.method == "POST" and r.url.endswith("/undo") else None)
        undo.click(force=True)
        expect(p.locator(".desk-msg-text")).to_have_text("Edit first")
        expect(line).to_have_attribute("data-tone", "bad")
        expect(line).to_have_attribute("title", re.compile(r"^Edit first\nmove .*" + why))
        p.wait_for_timeout(1500)
        assert sent == [] and agent_client.ask(s.url, "GET", "/undo")[1]["next"]["seq"] == seq
        assert s.rig.chains["board"] != before, "not undone"
        assert undo.bounding_box() == box and line.bounding_box()["height"] == 48
        # Edit: the same key, in the same place, lit up; the refusal goes.
        p.locator(".desk-edit").click()
        p.locator(".desk-edit").click()
        expect(undo).to_have_attribute("title", re.compile(r"^Undo move"))
        expect(undo).not_to_have_class(HELD)
        expect(undo).to_be_enabled()
        expect(p.locator(".desk-msg-text")).not_to_have_text("Edit first")
        assert undo.bounding_box() == box
        undo.click()
        until(lambda: s.rig.chains["board"] == before)
        page.close()


def test_the_line_cuts_what_is_long_keeps_all_of_it_in_its_title_and_never_grows(browser):
    with Served(save=True) as s:
        page = desk_page(browser, s)
        p = page.page
        line = p.locator(".desk-msg")
        before = line.bounding_box()
        long = "Undone: " + "a very long account of what was put back, " * 6 + "and the end"

        def said(route):
            if route.request.method != "POST":
                route.continue_()
                return
            route.fulfill(status=200, json={"ok": True, "said": long, "how": "live", "next": None})

        agent_client.ask(s.url, "POST", "/live/bypass", {"processor": "delay", "bypassed": True})
        expect(p.locator(".desk-undo")).to_be_enabled()
        p.route("**/undo", said)
        p.locator(".desk-undo").click()
        text = p.locator(".desk-msg-text")
        expect(text).to_have_text(long)
        assert text.evaluate("(e) => e.scrollWidth > e.clientWidth"), "cut on the line"
        assert text.evaluate("(e) => getComputedStyle(e).textOverflow") == "ellipsis"
        expect(line).to_have_attribute("title", long)
        assert line.bounding_box() == before
        p.unroute_all(behavior="wait")
        page.close()


def test_a_problem_lights_its_lamp_and_the_line_says_it_in_a_few_words(browser):
    """The status of REAL-RIG.md and REVIEW.md 22/24: no raw program error
    text on the plates; the detail is in the lamp's title, and the line says
    which lamp and what in a word or two."""
    with Served(harder_rig()) as s:
        page = desk_page(browser, s)
        p = page.page
        recorder_ready(p)
        s.agent.supervisor.problems.append({"kind": "stuck", "at": "2026-12-02T21:09:00+00:00",
                                            "message": "a problem the test wrote"})
        expect(lamp(p, "agent")).to_have_attribute("data-state", "bad")
        expect(lamp(p, "agent")).to_have_attribute("title", re.compile(r"a problem the test wrote"))
        expect(p.locator(".desk-msg-text")).to_have_text("Agent: a problem")
        expect(p.locator(".desk-rig-well")).to_have_attribute("data-tone", "bad")
        s.agent.supervisor.problems.clear()
        expect(lamp(p, "agent")).to_have_attribute("data-state", "ok")
        expect(p.locator(".desk-rig-well")).to_have_attribute("data-tone", "ok")
        # The engine down, in the words the rig's header showed raw: Sushi's
        # exit, the reads failing after it one failure with it, and what to press.
        down = engine_down(s)
        down[0](p)
        expect(p.locator(".desk-msg-text")).to_have_text("Sushi exited · Stop, then Start")
        # Up, but no Sushi: the Rig plate says so, not its uptime.
        expect(p.locator(".desk-rig-word")).to_have_text("No sound")
        assert "SushiUnavailableError" not in p.locator(".desk-screen").inner_text()
        assert "SushiUnavailableError" in lamp(p, "engine").get_attribute("title")
        down[1](p)
        p.unroute_all(behavior="wait")
        page.close()


def test_no_raw_error_text_anywhere_on_the_desk(browser):
    """PR #297's review: the line showed a refusal's title and the agent's
    reason cut short, which can be "500 Internal Server Error". Now the
    page's own words on the screen, the reason only in a title."""
    with Served(save=True) as s:
        page = desk_page(browser, s)
        p = page.page
        screen = p.locator(".desk-screen")
        p.route("**/rig/mute", lambda route: route.fulfill(status=500, body="Internal Server Error",
                                                          content_type="text/plain"))
        p.locator(".desk-mute").click()
        expect(p.locator(".desk-msg-text")).to_have_text("Not muted")
        expect(p.locator(".desk-msg")).to_have_attribute("title", re.compile("500 Internal Server Error"))
        text = screen.inner_text()
        assert "500" not in text and "Internal" not in text, text
        agent_client.ask(s.url, "POST", "/live/bypass", {"processor": "delay", "bypassed": True})
        expect(p.locator(".desk-undo")).to_be_enabled()
        p.route("**/undo", lambda route: route.fulfill(status=500, body="Internal Server Error", content_type="text/plain")
                if route.request.method == "POST" else route.continue_())
        p.locator(".desk-undo").click()
        expect(p.locator(".desk-msg-text")).to_have_text("Not undone")
        text = screen.inner_text()
        assert "500" not in text and "Internal" not in text, text
        p.unroute_all(behavior="wait")
        page.close()


def test_the_record_lamp_follows_get_record(browser):
    """No recorder for this run (the stand-in with a rig file has none):
    red, and said on the line. A recorder ready: green."""
    with Served(save=True) as s:
        page = desk_page(browser, s)
        p = page.page
        expect(lamp(p, "record")).to_have_attribute("data-state", "bad")
        expect(lamp(p, "record")).to_have_attribute("aria-label", "Record: no recorder")
        expect(lamp(p, "record")).to_have_attribute("title", re.compile(r"this run has no recorder"))
        expect(p.locator(".desk-msg-text")).to_have_text("Record: no recorder")
        p.route("**/record", lambda route: route.fulfill(json={"ok": True, "state": "idle", "stems": []})
                if route.request.method == "GET" else route.continue_())
        expect(lamp(p, "record")).to_have_attribute("data-state", "ok")
        expect(p.locator(".desk-rig-well")).to_have_attribute("data-tone", "ok")
        p.unroute_all(behavior="wait")
        page.close()


def test_a_last_error_the_agent_keeps_is_said_once_and_lights_nothing(browser):
    """An error of a kind the agent never clears (here `request`, an error it
    did not expect): on the line for NOTICE_MS (15 s), then gone; the Agent
    lamp and the Rig plate stay as they were."""
    with Served(harder_rig()) as s:
        page = desk_page(browser, s)
        p = page.page
        recorder_ready(p)
        s.agent.last_error = {"kind": "request", "command": ["GET", "/library"], "at": "2026-12-02T21:00:00+00:00",
                              "message": "ValueError: the test's"}
        expect(p.locator(".desk-msg-text")).to_have_text("Agent: an error")
        expect(p.locator(".desk-msg")).to_have_attribute("title", re.compile("ValueError: the test's"))
        expect(lamp(p, "agent")).to_have_attribute("data-state", "ok")
        expect(lamp(p, "agent")).to_have_attribute("title", re.compile(r"Also:\nPast: Last error \(GET /library\)"))
        expect(p.locator(".desk-rig-well")).to_have_attribute("data-tone", "ok")
        expect(p.locator(".desk-msg-text")).to_have_text("", timeout=20000)
        expect(lamp(p, "agent")).to_have_attribute("data-state", "ok")
        p.unroute_all(behavior="wait")
        page.close()


def test_switching_names_the_rig_it_was_never_rig(browser):
    """REAL-RIG.md: while switching, the rig's name read "rig". /health named
    no rig then; here the agent is held busy and /health's name taken out."""
    with Served(harder_rig()) as s:
        page = desk_page(browser, s)
        p = page.page

        def nameless(route):
            answer = route.fetch()
            body = answer.json()
            body["agent"]["busy"] = "switch"
            body["rig"].pop("config_name", None)
            route.fulfill(response=answer, json=body)

        p.route("**/health", nameless)
        expect(p.locator(".desk-rig-word")).to_have_text("Switching")
        expect(p.locator(".desk-rig-name")).to_have_text("electric_board")
        expect(p.locator(".desk-msg-text")).to_have_text("Switching…")
        p.unroute_all(behavior="wait")
        expect(p.locator(".desk-rig-word")).to_have_text(re.compile(r"^Up "))
        page.close()


# --------------------------------------------------------------------------- #
# Nothing moves
# --------------------------------------------------------------------------- #

# Every part of the desk a player looks at or presses, by name; each
# selector matches one element.
DESK = {
    **{f"{name} plate": f'.desk-plate[aria-label="{name}"]' for name in PLATES + REGIONS},
    "rig name": ".desk-rig-name",
    "rig word": ".desk-rig-word",
    **{f"{key} lamp": f'.desk-lamp[data-lamp="{key}"]' for key in ("agent", "engine", "amp", "links", "pedals", "record")},
    "load": ".desk-load-value",
    "xruns": ".desk-xruns",
    "master fader": '.desk-master input[type="range"]',
    "master value": ".desk-master .value-field",
    "Mute": ".desk-mute",
    "Play": ".desk-play",
    "Edit": ".desk-edit",
    "message line": ".desk-msg",
    "message time": ".desk-msg-time",
    "message": ".desk-msg-text",
    "Undo": ".desk-undo",
}


def on_loop(s, coroutine):
    return asyncio.run_coroutine_threadsafe(coroutine, s._loop).result(10)


def muted():
    def enter(p):
        p.locator(".desk-mute").click()
        expect(p.locator(".desk-mute")).to_have_attribute("aria-pressed", "true")

    def leave(p):
        p.locator(".desk-mute").click()
        expect(p.locator(".desk-mute")).to_have_attribute("aria-pressed", "false")

    return {"muted": (enter, leave)}


def problems(s, n):
    def enter(p):
        s.agent.supervisor.problems.extend({"kind": "stuck", "at": f"2026-12-02T21:1{i}:00+00:00",
                                            "message": f"problem {i} the test wrote"} for i in range(n))
        expect(lamp(p, "agent")).to_have_attribute("data-state", "bad")
        expect(p.locator(".desk-msg-text")).to_have_text("Agent: a problem" if n == 1 else f"Agent: {n} problems")

    def leave(p):
        s.agent.supervisor.problems.clear()
        expect(lamp(p, "agent")).to_have_attribute("data-state", "ok")

    return {"a problem" if n == 1 else f"{n} problems": (enter, leave)}


def plugin_off(s):
    def enter(p):
        agent_client.ask(s.url, "POST", "/live/bypass", {"processor": "delay", "bypassed": True})
        expect(p.locator(".desk-undo")).to_have_attribute("title", "Undo bypass delay")

    def leave(p):
        agent_client.ask(s.url, "POST", "/live/bypass", {"processor": "delay", "bypassed": False})
        until(lambda: s.rig.bypassed["delay"] is False)

    return {"a plugin off": (enter, leave)}


def question():
    """Undo held by the agent for an answer (`unsaved`, routed): its key
    asks. Left alone, it goes back by itself."""
    def held(route):
        if route.request.method == "POST":
            route.fulfill(status=409, json={"ok": False, "code": "unsaved", "reason": "unsaved changes (test)"})
        else:
            route.continue_()

    def enter(p):
        p.route("**/undo", held)
        p.locator(".desk-undo").click()
        expect(p.locator(".desk-undo")).to_have_text("Undo?")

    def leave(p):
        expect(p.locator(".desk-undo")).to_have_text("Undo", timeout=12000)
        p.unroute_all(behavior="wait")

    return {"a question": (enter, leave)}


def switching(s):
    """The agent mid-switch, held there, as test_ui_layout_hold.py holds it."""
    def enter(p):
        on_loop(s, s.agent._lock.acquire())
        s.agent.busy = "switch"
        expect(p.locator(".desk-rig-word")).to_have_text("Switching")

    def leave(p):
        async def release():
            s.agent.busy = None
            s.agent._lock.release()

        on_loop(s, release())
        expect(p.locator(".desk-rig-word")).to_have_text(re.compile(r"^Up "))

    return {"a rig switching": (enter, leave)}


GONE = ("Sushi is not reachable: SushiUnavailableError: ('failed to connect to all addresses; "
        "last error: UNKNOWN: ipv4:127.0.0.1:51051: Failed to connect to remote host: Connection refused')")


def engine_down(s):
    """Sushi's exit recorded and every connection to it refused, as
    test_ui_layout_hold.py has the engine down."""
    def refuse(*_):
        raise LiveError(GONE)

    def enter(p):
        up = s.state["describe"]()
        s.agent.supervisor.crashed[:] = [exit_record(
            "sushi", 4243, -9, at="2026-12-02T21:08:22+00:00", phase="running", config_name=up["config_name"],
            log=Path("/run/user/1000/sushi-rig/logs/sushi.log"), pgid=up["pgid"], started_at=up["started_at"])]
        s.rig.connect = refuse
        s.push("supervisor")  # as the supervisor pushes the crash it records
        expect(lamp(p, "engine")).to_have_attribute("data-state", "bad")
        expect(lamp(p, "engine")).to_have_attribute("title", re.compile("SushiUnavailableError"))

    def leave(p):
        s.agent.supervisor.crashed.clear()
        del s.rig.connect
        s.push()  # as the restart that brings it back is pushed
        expect(lamp(p, "engine")).to_have_attribute("data-state", "ok")

    return enter, leave


def amp_exited(s):
    """The amp (Carla) of the run up exited, as the supervisor records a
    crash (`exit_record`): the line says so, and what to press."""
    def enter(p):
        up = s.state["describe"]()
        s.agent.supervisor.crashed[:] = [exit_record(
            "amp", 4244, -11, at="2026-12-02T21:08:22+00:00", phase="running", config_name=up["config_name"],
            log=Path("/run/user/1000/sushi-rig/logs/amp.log"), pgid=up["pgid"], started_at=up["started_at"])]
        expect(lamp(p, "amp")).to_have_attribute("data-state", "bad")
        expect(p.locator(".desk-msg-text")).to_have_text("Amp exited · Stop, then Start")

    def leave(p):
        s.agent.supervisor.crashed.clear()
        expect(lamp(p, "amp")).not_to_have_attribute("data-state", "bad")

    return {"the amp exited": (enter, leave)}


def sushi_silent(s):
    """Sushi not answering while the rig is up (every connection refused),
    with no crash recorded: the line says so, and what to press."""
    def refuse(*_):
        raise LiveError(GONE)

    def enter(p):
        s.rig.connect = refuse
        # Nothing pushes Sushi gone quiet: the next read of /live, within 5 s
        # and its poll's second with the push stream open (A3), hears it.
        expect(lamp(p, "engine")).to_have_attribute("data-state", "bad", timeout=7000)
        expect(p.locator(".desk-msg-text")).to_have_text("Sushi unreachable · Stop, then Start")

    def leave(p):
        del s.rig.connect
        expect(lamp(p, "engine")).to_have_attribute("data-state", "ok")

    return {"Sushi not answering": (enter, leave)}


def start_refused(s):
    """The rig stopped, then the desk's Start refused (`up` failing as the
    stand-in's lifecycle fails it), then Start pressed again once it starts."""
    def enter(p):
        agent_client.ask(s.url, "POST", "/rig/down", {})
        expect(p.locator(".desk-power")).to_have_text("Start")
        s.lifecycle.refuse_up = "no machine file for this host (test)"
        p.locator(".desk-power").click()
        expect(p.locator(".desk-msg-text")).to_have_text("Not started · no machine file for this host")
        expect(p.locator(".desk-msg")).to_have_attribute("title", re.compile(re.escape("Press Start to try again.")))

    def leave(p):
        s.lifecycle.refuse_up = None
        p.locator(".desk-power").click()
        expect(p.locator(".desk-rig-word")).to_have_text(re.compile(r"^Up "))
        expect(p.locator(".desk-msg-text")).not_to_have_text(re.compile("^Not started"))

    return {"a start refused": (enter, leave)}


def agent_silent():
    """The agent not answering: every /health refused before it arrives."""
    def enter(p):
        p.route("**/health", lambda route: route.abort())
        expect(p.locator(".desk-rig-word")).to_have_text("Not answering")
        expect(lamp(p, "agent")).to_have_attribute("data-state", "bad")

    def leave(p):
        p.unroute_all(behavior="wait")
        expect(p.locator(".desk-rig-word")).to_have_text(re.compile(r"^Up "))

    return {"the agent not answering": (enter, leave)}


def modes():
    """Play to Edit on the desk's own Mode plate: its first press (let go by
    a press of Play), and both presses (back to Play in one). For a page
    whose first press is held long (`LONG_ARM_MS`), so that the first press
    is still armed when it is measured, which `let_go` checks."""
    def first(p):
        p.locator(".desk-edit").click()
        expect(p.locator(".desk-edit")).to_have_text("Edit?")

    def let_go(p):
        # Measured armed: the walk's settle is over, and the key still asks.
        expect(p.locator(".desk-edit")).to_have_class(re.compile(r"\barmed\b"), timeout=100)
        expect(p.locator(".desk-edit")).to_have_text("Edit?", timeout=100)
        p.locator(".desk-play").click()
        expect(p.locator(".desk-edit")).to_have_text("Edit")
        expect(p.locator(".desk-play")).to_have_class(re.compile(r"\blit\b"))

    def edit(p):
        first(p)
        p.locator(".desk-edit").click()
        expect(p.locator(".desk-edit")).to_have_class(re.compile(r"\blit\b"))

    def play(p):
        p.locator(".desk-play").click()
        expect(p.locator(".desk-play")).to_have_class(re.compile(r"\blit\b"))

    return {"Edit, first press": (first, let_go), "Edit": (edit, play)}


def held_in_play(s):
    """A press Play holds: a plugin moved, and Undo pressed in Play."""
    before = []

    def enter(p):
        before[:] = s.rig.chains["board"]
        agent_client.ask(s.url, "POST", "/live/move", {"processor": "delay", "direction": "up"})
        expect(p.locator(".desk-undo")).to_have_class(re.compile(r"\bheld\b"))
        p.locator(".desk-undo").click(force=True)
        expect(p.locator(".desk-msg-text")).to_have_text("Edit first")

    def leave(p):
        agent_client.ask(s.url, "POST", "/live/move", {"processor": "delay", "direction": "down"})
        until(lambda: s.rig.chains["board"] == before)

    return {"a press held in Play": (enter, leave)}


@pytest.mark.parametrize("rig", ["harder", "plain"])
@pytest.mark.usefixtures("desk_skin")
def test_nothing_moves_on_the_desk_in_any_state(browser, rig):
    """REAL-RIG.md section 3, held: every part of the desk, in every state
    the plan names, where it was at rest and the size it was, on the harder
    stand-in and the plain one. `assert_holds`, its strict defaults: the
    window's scroll and the page's size compared too."""
    with Served(harder_rig() if rig == "harder" else None) as s:
        page = desk_page(browser, s, unlock_ms=LONG_ARM_MS)
        p = page.page
        states = {**muted(), **problems(s, 1), **problems(s, 2), **plugin_off(s), **question(), **switching(s),
                  "the engine down": engine_down(s), **amp_exited(s), **sushi_silent(s), **start_refused(s),
                  **agent_silent(), **modes(), **held_in_play(s)}
        assert len(DESK) == 30
        hold = assert_holds(p, DESK, states)
        assert hold.never_seen == [] and set(hold.seen) == {*states, *(f"after {name}" for name in states)}
        page.close()


# --------------------------------------------------------------------------- #
# The agent not answering (the rig review of 4 Dec 2026, B2a and B2b)
# --------------------------------------------------------------------------- #

def test_a_get_waits_fifteen_seconds_for_health_forty_five_for_live_thirty_for_the_rest_and_a_write_as_long_as_it_takes(blank):
    """Review of #345: 4 s for /health took a busy rig for a gone one (its
    `describe` is synchronous and can take seconds); /live can take the
    agent's 20 s to reach Sushi and 20 s more for its snapshot."""
    out = rigjs(blank, """return [R.requestTimeout('GET', '/health'), R.requestTimeout('GET', '/live'),
      R.requestTimeout('GET', '/live/plugins'), R.requestTimeout('GET', '/live/log'),
      R.requestTimeout('GET', '/record'), R.requestTimeout('POST', '/live/bypass'), R.requestTimeout('POST', '/rig/switch'),
      R.HEALTH_SLOW_MS, R.requestTimeout('POST', '/rig/mute')];""")
    # Mute all's press 15 s (the re-review of #345): a hung one held the key faded, unsaid.
    assert out == [15000, 45000, 45000, 30000, 30000, None, None, 4000, 15000]
    assert out[1] > 40000, "longer than the agent's own limits on reaching Sushi and its snapshot, so a slow Sushi is said in its words"


def test_an_undo_press_waits_past_the_longest_the_agent_holds_one_and_no_longer(blank):
    """#393's review: the keys that wait for this page's Undo (`undoBusyHealth`)
    would wait with a hung POST /undo for ever. It is given up past the
    longest an Undo holds the agent, a restart's (`LIFECYCLE_TIMEOUT`), past
    which the agent answers 504 itself."""
    from sushi_rig.supervisor import LIFECYCLE_TIMEOUT

    out = rigjs(blank, "return [R.requestTimeout('POST', '/undo'), R.requestTimeout('GET', '/undo')];")
    assert out == [150000, 30000]
    assert out[0] > LIFECYCLE_TIMEOUT * 1000


def test_the_agent_last_heard_is_said_while_it_is_not_answering_and_only_then(blank):
    out = rigjs(blank, """
      const down = {ok: false, status: 0, body: null, reason: 'the agent did not answer (no answer in 15 s)'};
      const up = {ok: true, status: 200, body: {agent: {}, rig: {running: false}}};
      const at = 1000000;
      const heard = R.deskHeard(down, at, at + 5400);
      return {
        answering: R.deskHeard(up, at, at + 9000), asking: R.deskHeard(null, null, at),
        never: R.deskHeard(down, null, at), heard,
        minutes: R.deskHeard(down, at, at + 125000).label, hours: R.deskHeard(down, at, at + 7300000).label,
        lamp: R.deskLamps(down, null, null, heard).find((l) => l.key === 'agent'),
        plain: R.deskLamps(down).find((l) => l.key === 'agent'),
        // A poll still running: nothing to say for 4 s, then slow, counting.
        prompt: R.deskHeard(up, at, at + 9000, at + 5400), slow: R.deskHeard(up, at, at + 9000, at + 2600),
        slower: R.deskHeard(up, at, at + 80000, at + 5000).label,
        // Given up, it is when the agent was last heard, whatever is asked since.
        downAsked: R.deskHeard(down, at, at + 5400, at + 5000),
      };""")
    assert out["answering"] is None and out["asking"] is None
    assert out["never"] == {"label": "Never", "title": "The agent has not answered since this page opened."}
    assert out["heard"] == {"label": "5 s ago", "title": "Last heard from the agent 5 s ago."}
    assert out["minutes"] == "2 min ago" and out["hours"] == "2 h ago"
    # The lamp's word, and so the line's, stays as it was: the time is in its title.
    assert out["lamp"]["word"] == out["plain"]["word"] == "not answering" and out["lamp"]["state"] == "bad"
    assert out["lamp"]["title"] == out["plain"]["title"] + " Last heard from the agent 5 s ago."
    assert out["prompt"] is None
    assert out["slow"] == {"label": "Slow · 6 s", "slow": True, "title": (
        "No full answer from the rig for 6 s. The desk shows what it said last and keeps its keys.")}
    assert out["slower"] == "Slow · 1 min"
    assert out["downAsked"] == out["heard"]


def test_mute_all_keeps_to_what_the_agent_last_said_while_it_is_not_heard(blank):
    """Review of #345: a /health not answered took Mute all to faded and
    unlit ("No rig is up to mute") on a muted rig. Not heard is not an
    answer: an answer that refuses (a status) is."""
    out = rigjs(blank, """
      const up = {ok: true, status: 200, body: {agent: {}, rig: {running: true, muted: true, config_name: 'electric_board'}}};
      const unheard = {ok: false, status: 0, body: null, reason: 'the agent did not answer (no answer in 15 s)'};
      const refused = {ok: false, status: 500, body: null, reason: 'no'};
      const kept = {health: up, live: null};
      return {
        unheard: R.agentUnheard(unheard), refused: R.agentUnheard(refused), answered: R.agentUnheard(up), none: R.agentUnheard(null),
        mute: R.muteView(unheard, null, kept), plain: R.muteView(up, null),
        refusedMute: R.muteView(refused, null, kept), noKept: R.muteView(unheard, null, null),
      };""")
    assert (out["unheard"], out["refused"], out["answered"], out["none"]) == (True, False, False, False)
    assert out["mute"]["muted"] is True and out["mute"]["can"] is True
    assert out["mute"]["title"] == out["plain"]["title"] + " The agent is not answering: this is as it last said, and a press is still sent."
    # An answer that refused is the agent's word, said as it was.
    assert out["refusedMute"]["can"] is False and out["refusedMute"]["muted"] is False
    assert out["noKept"]["can"] is False


def test_a_mute_press_past_its_limit_is_said_not_confirmed_as_it_may_have_landed(blank):
    """The re-review of #345: a hung POST /rig/mute held the key faded with
    no words, and landed whenever the agent got to it. Past 15 s the press
    is said not confirmed: it may or may not have landed."""
    out = rigjs(blank, """
      const late = {ok: false, status: 0, body: null, timedOut: true, reason: 'the agent did not answer (no answer in 15 s)'};
      const gone = {ok: false, status: 0, body: null, reason: 'the agent did not answer (Failed to fetch)'};
      return [R.muteOutcome(true, late), R.muteOutcome(false, late), R.muteOutcome(true, gone)];""")
    assert out[0] == {"ok": False, "title": "Not confirmed", "reason": (
        "the agent did not answer in 15 s, so Mute all may or may not have landed: the key shows what the agent says next")}
    assert out[1]["title"] == "Not confirmed" and "so the unmute may or may not have landed" in out[1]["reason"]
    # No answer at all before the limit (#366's review): the page cannot tell
    # a connection refused from one dropped once the press was sent, so it
    # may have landed, as any write's (`writeUncertain`). This said "Not
    # muted" until #366's review.
    assert out[2] == {"ok": False, "title": "Not confirmed", "reason": (
        "the agent did not answer (Failed to fetch): Mute all may or may not have landed: the key shows what the agent "
        "says next")}


def test_a_not_confirmed_press_is_over_once_a_poll_begun_after_it_reads_the_agent(blank):
    """#345's review: Mute all's "Not confirmed" stays on the line only
    until a poll begun after the press (past the one it was made at) has
    /health answered: the key then shows what the agent says. A poll
    already on its way, or one whose /health did not answer, does not end
    it; a refusal with no `settleAfter` is not ended this way."""
    out = rigjs(blank, """
      const up = {ok: true, status: 200, body: {}};
      const down = {ok: false, status: 0, reason: 'x'};
      const f = {title: 'Not confirmed', settleAfter: 7};
      return [R.unconfirmedOver(f, up, 8), R.unconfirmedOver(f, up, 7), R.unconfirmedOver(f, down, 9),
              R.unconfirmedOver(f, null, 9), R.unconfirmedOver({title: 'Not muted', settleAfter: null}, up, 9),
              R.unconfirmedOver({title: 'Not muted'}, up, 9), R.unconfirmedOver(f, up, undefined)];""")
    assert out == [True, False, False, False, False, False, False]


def test_a_mute_sushi_did_not_confirm_is_said_not_confirmed_and_a_refusal_not_muted(blank):
    """#366's review: Mute all goes to Sushi as a set of the master, so the
    agent answers 502 `not_held` where Sushi did not confirm it in time, and
    the master may go silent a moment later; a 504 and a dropped connection
    are as uncertain. Each is "Not confirmed"; a 502 with no code, a 409 and
    a 500 are refusals, "Not muted" or "Not unmuted"."""
    out = rigjs(blank, """
      const a = (status, code = null) => ({ok: false, status, body: null, reason: `r${status}${code ? ' ' + code : ''}`,
        ...(code ? {code} : {})});
      return [[true, a(502, 'not_held')], [false, a(502, 'not_held')], [true, a(504)], [true, a(0)],
              [true, a(502)], [false, a(409, 'busy')], [true, a(500)]].map(([m, x]) => R.muteOutcome(m, x));""")
    assert [o["title"] for o in out] == ["Not confirmed", "Not confirmed", "Not confirmed", "Not confirmed",
                                         "Not muted", "Not unmuted", "Not muted"]
    assert out[0]["reason"] == "r502 not_held: Mute all may or may not have landed: the key shows what the agent says next"
    assert out[1]["reason"].startswith("r502 not_held: the unmute may or may not have landed")
    assert [o["reason"] for o in out[4:]] == ["r502", "r409 busy", "r500"]


def hang_health(p):
    """Every /health from now on left unanswered, as a hung agent leaves it
    (the page's own limit ends each). Returns what answers them again: the
    ones held are let go, and the rest reach the agent."""
    held = []
    p.route("**/health", lambda route: held.append(route))

    def answer():
        p.unroute("**/health")
        for route in held:
            try:
                route.abort()
            except Exception:  # noqa: BLE001 - the page gave it up already
                pass
    return answer


def muted_at_the_agent(s):
    """Mute all pressed at the agent (its real POST /rig/mute), as another
    page or a pedal presses it."""
    status, answer = agent_client.ask(s.url, "POST", "/rig/mute", {"muted": True})
    assert status == 200 and answer["ok"], answer


def recording_take(p):
    """GET /record answered as a take 12 s in, until the test unroutes it."""
    p.route("**/record", lambda route: route.fulfill(json={
        "ok": True, "state": "recording", "name": "2026-12-09-01", "stems": [], "elapsed": 12})
        if route.request.method == "GET" else route.continue_())


DESK_NOW = """() => {
  const q = (s) => document.querySelector(s);
  return {word: q('.desk-rig-word').textContent, measured: q('.desk-rig-measured').textContent,
    muteOff: q('.desk-mute').disabled, muted: q('.desk-mute').getAttribute('aria-pressed'),
    muteLit: q('.desk-mute').classList.contains('lit'),
    lamps: [...document.querySelectorAll('.desk-lamp')].map((l) => l.dataset.state).join(' '),
    clock: q('.desk-rec-time').textContent, rec: q('.desk-rec').textContent,
    recOff: q('.desk-rec').getAttribute('aria-disabled')};
}"""


@pytest.mark.parametrize("size", [(1280, 800), (390, 844)], ids=["laptop", "phone"])
def test_a_hung_agent_is_slow_then_not_answering_with_when_it_was_last_heard_and_mute_all_kept(browser, size):
    """B2a: the page froze on "Up" while the agent hung (its fetch had no
    limit). /health unanswered: from 4 s the Rig plate says Slow, counting,
    the desk as it was; at 15 s Not answering, and beside it when the agent
    was last heard, counting; the Agent lamp is red; Start and Save are
    faded; Mute all, muted, stays lit and can be pressed (review of #345:
    never faded or unlit on a timeout alone). Answered again, Up again."""
    with Served(save=True) as s:
        if size[0] > 932:
            page = desk_page(browser, s)
        else:
            from test_ui_desk_phone import phone_page
            page = phone_page(browser, s, size)
        p = page.page
        expect(p.locator(".desk-rig-word")).to_have_text(re.compile(r"^Up "))
        expect(p.locator(".desk-rig-measured")).to_have_text("Unmeasured")
        muted_at_the_agent(s)
        mute = p.locator(".desk-mute")
        expect(mute).to_have_attribute("aria-pressed", "true")
        hung_at = time.monotonic()
        answer = hang_health(p)
        said = p.locator(".desk-rig-measured")
        expect(said).to_have_text(re.compile(r"^Slow · \d+ s$"), timeout=9000)
        assert 3.5 <= time.monotonic() - hung_at < 7, "from 4 s of a /health waiting"
        expect(p.locator(".desk-rig-word")).to_have_text(re.compile(r"^Up "))
        expect(p.locator(".desk-rig-word")).to_have_text("Not answering", timeout=20000)
        assert 14 <= time.monotonic() - hung_at < 19, "at the 15 s limit, within a poll"
        expect(said).to_have_text(re.compile(r"^\d+ s ago$"))
        first = int(said.inner_text().split()[0])
        assert 14 <= first <= 18, first
        until(lambda: int(said.inner_text().split()[0]) >= first + 2, timeout=4)  # counting
        expect(lamp(p, "agent")).to_have_attribute("data-state", "bad")
        expect(lamp(p, "agent")).to_have_attribute("title", re.compile(r"no answer in 15 s\)\. Last heard from the agent \d+ s ago\.$"))
        expect(p.locator(".desk-rig-well")).to_have_attribute("title", re.compile(r"Last heard from the agent \d+ s ago\."))
        expect(p.locator(".desk-power")).to_have_attribute("aria-disabled", "true")
        expect(p.locator(".desk-save")).to_have_attribute("aria-disabled", "true")
        # Mute all: as the agent last said, and pressable.
        expect(mute).to_be_enabled()
        expect(mute).to_have_attribute("aria-pressed", "true")
        expect(mute).to_have_class(re.compile(r"\blit\b"))
        expect(mute).to_have_attribute("title", re.compile(r"The agent is not answering: this is as it last said"))
        answer()
        expect(p.locator(".desk-rig-word")).to_have_text(re.compile(r"^Up "), timeout=9000)
        expect(said).not_to_have_text(re.compile(r"ago$|^Slow"))
        expect(mute).to_have_attribute("aria-pressed", "true")
        page.close()


def slowed(s):
    """/health answered slowly from when `slow["s"]` is set: the agent's own
    `describe` taking that long for /health, as the rig's can (its first
    wiring look waits on pw-dump and pw-link; a setlist adds its files).
    Only /health's: the other routes that read the state file are left as
    they are, so the test is of a slow /health and not of every read. 0
    again answers at once."""
    up = s.state["describe"]
    slow = {"s": 0}

    def for_health():
        frame = sys._getframe(1)
        while frame:
            if frame.f_code.co_name == "health" and frame.f_code.co_filename.endswith("agent.py"):
                return True
            frame = frame.f_back
        return False

    def describe():
        if slow["s"] and for_health():
            time.sleep(slow["s"])
        return up()
    s.state["describe"] = describe
    return slow


def test_an_agent_slow_to_answer_keeps_the_desk_as_it_last_said_and_says_it_is_slow(browser):
    """Review of #345: with /health taking 5 s the page went Not answering
    and stayed there (each was given up at 4 s, so none was heard): Mute
    all faded and unlit on a muted rig, the lamps dark, the record clock
    0:00 and Stop faded, the visualiser closed. Over 20 s of 5 s answers,
    a muted rig recording: Slow is said, and nothing else changes."""
    with Served(save=True) as s:
        slow = slowed(s)
        page = desk_page(browser, s)
        p = page.page
        recording_take(p)
        muted_at_the_agent(s)
        mute = p.locator(".desk-mute")
        expect(mute).to_have_attribute("aria-pressed", "true")
        expect(p.locator(".desk-rec")).to_have_text("Stop")
        expect(p.locator(".desk-rec-time")).not_to_have_text(re.compile(r"^(0:00)?$"))
        was = p.evaluate(DESK_NOW)
        p.evaluate("""() => { window.running = [];
          document.addEventListener('sushi-rig:health', (e) => window.running.push(e.detail.running)); }""")
        slow["s"] = 5
        seen = []
        end = time.monotonic() + 20
        while time.monotonic() < end:
            seen.append(p.evaluate(DESK_NOW))
            p.wait_for_timeout(250)
        slow["s"] = 0
        for name in ("muteOff", "muted", "muteLit", "lamps", "rec", "recOff", "word"):
            assert {n[name] for n in seen} == {was[name]}, (name, {n[name] for n in seen})
        assert any(re.fullmatch(r"Slow · \d+ s", n["measured"]) for n in seen), {n["measured"] for n in seen}
        assert not any(n["clock"] in ("", "0:00") for n in seen), {n["clock"] for n in seen}
        # The visualiser is told the rig runs, every poll (it closes on one that says not).
        running = p.evaluate("() => window.running")
        assert running and all(running), running
        expect(p.locator(".desk-rig-measured")).not_to_have_text(re.compile(r"^Slow"), timeout=9000)
        p.unroute_all(behavior="wait")
        page.close()


def waited(p, check, timeout=5.0):
    """Wait for `check` on what a route or event handler has seen, the
    page's own wait between checks so Playwright delivers them."""
    deadline = time.monotonic() + timeout
    while not check():
        assert time.monotonic() < deadline, "not within the time"
        p.wait_for_timeout(20)


def clock_until(p, check, held, step=100, limit=10_000):
    """Run the page's paused clock on `step` at a time (`run_clock`, with
    `held` held) until `check`, a condition on what a handler has seen,
    holds: what it waits for began within the last `step` of the page's
    time. Not past `limit` ms."""
    ran = 0
    while not check():
        assert ran < limit, f"not within {limit} ms of the page's time"
        run_clock(p, step, held=held)
        ran += step


def measured(p):
    return p.locator(".desk-rig-measured").inner_text()


def let_go(routes):
    for route in routes:
        try:
            route.abort()
        except Exception:  # noqa: BLE001 - the page gave it up already
            pass


@pytest.mark.parametrize("refused", [False, True], ids=["answered", "every_other_refused"])
def test_writes_a_tenth_of_a_second_apart_are_one_burst_with_none_in_flight_between(browser, refused):
    """The review of #436: a dial moved every 100 ms, each write answered
    long before the next is sent, is one burst: no read of GET /undo within
    UNDO_READ_MS of any write's answer, refused or not, and the one read
    once it rests. A write sent stops the pause (`request`): a refused one
    makes nothing stale, so without that the pause begun by the write before
    it ran on and read Undo 50 ms after the refused one's answer."""
    with Served(save=True) as s:
        page = desk_page(browser, s)
        p = page.page
        undo = p.locator(".desk-undo")
        agent_client.ask(s.url, "POST", "/live/bypass", {"processor": "delay", "bypassed": True})
        expect(undo).to_have_attribute("title", "Undo bypass delay")
        if refused:
            count = [0]

            def every_other(route):
                count[0] += 1
                if count[0] % 2 == 0:
                    route.fulfill(status=409, json={"ok": False, "code": "refused", "reason": "refused (test)"})
                else:
                    route.fallback()

            p.route("**/live/parameter", every_other)
        p.evaluate("""() => {
          window.__log = [];
          const real = window.fetch;
          window.fetch = async (path, opts = {}) => {
            const method = opts.method || 'GET';
            if (method === 'GET' && path === '/undo') window.__log.push(['read', performance.now(),
              String(new Error().stack).includes('at readUndo ') ? 'own' : 'poll']);
            const write = method === 'POST' && path === '/live/parameter';
            if (write) window.__log.push(['sent', performance.now()]);
            const r = await real(path, opts);
            if (write) window.__log.push(['landed', performance.now(), r.status]);
            return r;
          };
        }""")
        b = dial_box(p, "overdrive Drive")
        x, y = b["x"] + b["width"] / 2, b["y"] + b["height"] / 2
        p.mouse.move(x, y)
        p.mouse.down()
        for i in range(1, 13):
            p.mouse.move(x, y - 8 * i)
            p.wait_for_timeout(100)
        p.mouse.up()
        p.wait_for_timeout(1500)
        log = p.evaluate("() => window.__log")
        landed = [entry[1] for entry in log if entry[0] == "landed"]
        sent = [entry[1] for entry in log if entry[0] == "sent"]
        assert len(landed) >= 8, log
        # None in flight between them: each answered before the next went.
        assert all(a < b for a, b in zip(landed, sent[1:])), log
        assert undo_read_too_soon(log) == [], f"no read within UNDO_READ_MS of a write's answer: {log}"
        # The one read once the last write that changed anything landed: a
        # refused one after it makes nothing stale, and on a slow thread the
        # drag can pause long enough for that read to come before it.
        answered = [entry[1] for entry in log if entry[0] == "landed" and 200 <= entry[2] < 300]
        own = [entry[1] for entry in log if entry[0] == "read" and entry[1] > answered[-1] and entry[2] == "own"]
        assert len(own) == 1, f"the one read once the dial rests: {log}"
        page.close()


def test_a_polls_slow_health_is_said_slow_though_a_pushs_own_health_was_answered_meanwhile(browser):
    """The re-review of #345: a push's own read of /health (a pedal's
    "midi", `readLights`) answered while the poll's still waited, and the
    one slot both kept was cleared by it: Up and Unmeasured for 15 s, no
    Slow, then Not answering. Slow is the poll's."""
    with Served(save=True) as s:
        page = desk_page(browser, s, clock=True)
        p = page.page
        held, hold = [], ("/health",)
        p.route("**/health", lambda route: held.append(route))
        clock_until(p, lambda: len(held) == 1, hold)
        held[0].continue_()  # a poll's: it ends, and the next is a second away
        waited(p, lambda: p.evaluate("() => window.__fetching.size") == 0)
        s.agent.events.publish("midi")  # its own /health, then the next poll's
        clock_until(p, lambda: len(held) == 2, hold)
        clock_until(p, lambda: len(held) == 3, hold)  # the poll's, asked within the last 0.1 s
        held[1].continue_()  # the push's, answered; the poll's still waits
        run_clock(p, 3800, held=hold)
        assert not measured(p).startswith("Slow"), "not before 4 s of the poll"
        run_clock(p, 3000, held=hold)
        assert re.fullmatch(r"Slow · \d+ s", measured(p)), "from 4 s of the poll, within 7"
        expect(p.locator(".desk-rig-word")).to_have_text(re.compile(r"^Up "))
        p.unroute("**/health")
        let_go(held[2:])
        page.close()


def test_a_poll_held_on_live_is_said_slow_from_four_seconds(browser):
    """The re-review of #345: a poll held on GET /live (the agent stuck on
    a read of Sushi) said nothing for its 45 s: Up, unchanged. Slow is
    the poll's, every question of it."""
    with Served(save=True) as s:
        page = desk_page(browser, s, clock=True)
        p = page.page
        held, hold = [], ("/live",)
        p.route("**/live", lambda route: held.append(route) if route.request.method == "GET" else route.continue_())
        s.push()  # a push reads /live at once; else within 5 s, the stream open (A3)
        clock_until(p, lambda: len(held) == 1, hold)  # asked within the last 0.1 s
        run_clock(p, 3800, held=hold)
        assert not measured(p).startswith("Slow"), "not before 4 s of the poll"
        run_clock(p, 3000, held=hold)
        assert re.fullmatch(r"Slow · \d+ s", measured(p)), "from 4 s of the poll, within 7"
        assert int(measured(p).split()[-2]) >= 6, "counting"
        expect(p.locator(".desk-rig-word")).to_have_text(re.compile(r"^Up "))
        p.unroute("**/live")
        let_go(held)
        clock_until(p, lambda: not measured(p).startswith("Slow"), (), step=1000)
        page.close()


def test_a_mute_press_the_agent_does_not_answer_says_sending_then_not_confirmed(browser):
    """The re-review of #345: a POST /rig/mute left unanswered held Mute all
    faded with no words, for as long as it lasted. Now the line says
    Sending while it waits, and at 15 s Not confirmed, that it may or may
    not have landed; the key is pressable again."""
    with Served(save=True) as s:
        page = desk_page(browser, s, clock=True)
        p = page.page
        mute = p.locator(".desk-mute")
        expect(mute).to_have_attribute("aria-pressed", "false")
        held, hold = [], ("/rig/mute",)
        p.route("**/rig/mute", lambda route: held.append(route))
        mute.click()
        waited(p, lambda: len(held) == 1)
        assert held[0].request.post_data_json == {"muted": True}
        line = p.locator(".desk-msg-text")
        expect(line).to_have_text("Sending…")
        expect(mute).to_be_disabled()
        # "Not confirmed" stays on the line only until a poll begun after it
        # reads the agent (#345's nit, `R.unconfirmedOver`): from a little
        # before the limit every /health is held, so the line is read while
        # none can, and held for less than a poll's own 15 s.
        run_clock(p, 12_000, held=hold)
        polls = []
        p.route("**/health", lambda route: polls.append(route))
        hold_polls = (*hold, "/health")
        run_clock(p, 2_000, held=hold_polls)
        assert line.inner_text() == "Sending…", "not before its 15 s limit"
        run_clock(p, 1_500, held=hold_polls)
        expect(line).to_have_text("Not confirmed")
        assert len(polls) >= 1, "a poll was held across the limit"
        expect(p.locator(".desk-msg")).to_have_attribute("title", re.compile(r"Mute all may or may not have landed"))
        expect(mute).to_be_enabled()
        p.unroute("**/health")
        for route in polls:
            route.continue_()
        clock_until(p, lambda: line.inner_text() != "Not confirmed", hold, step=1000)  # the next poll reads it
        p.unroute("**/rig/mute")
        let_go(held)
        page.close()


@pytest.mark.parametrize("size", [(1280, 800), (390, 844)], ids=["laptop", "phone"])
def test_a_child_of_the_run_that_is_gone_with_no_crash_record_is_shown_on_the_laptop_and_the_phone(browser, size):
    """B2b: after the agent restarts and adopts the rig, a child that died is
    in the state file (`alive: false`) but in no crash record; the old
    screens showed it only on the desk. The desk is every screen now, laid
    out for a laptop or stacked for a phone: both say it."""
    with Served() as s:
        up = s.state["describe"]

        def adopted():
            rig = up()
            return {**rig, "children": {"sushi": {"pid": 4243, "alive": True}, "recorder": {"pid": 4245, "alive": False}}}
        s.state["describe"] = adopted
        if size[0] > 932:
            page = desk_page(browser, s)
        else:
            from test_ui_desk_phone import phone_page
            page = phone_page(browser, s, size)
        p = page.page
        # The recorder's own answer is a recorder ready (`recorder_ready`), so
        # what is red is the child gone, and that alone.
        p.route("**/record", lambda route: route.fulfill(json={"ok": True, "state": "idle", "stems": []})
                if route.request.method == "GET" else route.continue_())
        expect(lamp(p, "record")).to_have_attribute("data-state", "bad")
        expect(lamp(p, "record")).to_have_attribute("title", re.compile(r"Recorder is not running \(its process 4245 is gone\)"))
        expect(p.locator(".desk-msg-text")).to_contain_text("Recorder not running")
        expect(p.locator(".desk-rig-well")).to_have_attribute("data-tone", "bad")
        p.unroute_all(behavior="wait")
        page.close()
