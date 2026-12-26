"""The desk's messages box (`#desk`): three things the old page said in
bands, badges and offers of its own, said on the desk's one message line
and in its Messages tab instead (the owner, 5 Dec 2026: "Can we put all
the above into the existing messages box please?"), with no key inside a
message: each says in words what to do, and the player presses the desk's
own key.

- **The rig has failed** (the old Broken band, `R.brokenView`): a child of
  the run up that exited (the amp, Carla, among them), Sushi not
  answering, the amp not started; and a start refused, or a restart that
  left no rig up. The desk already said each on the line through its red
  lamp (`R.deskLampItems`); that voice is extended, not joined by a second:
  "Amp exited · Stop, then Start", the detail and what to press in its
  title and in Messages (`R.deskBroken`); a refused start's title says
  "Press Start to try again" (`R.deskRefusalWords`), and the page's own
  refusal goes from the line once a rig has come up since
  (`R.deskRefusalOver`).
- **Not playing yet** (the old Pedals section's `pedal-behind`): the rig
  file's pedal settings waiting for a restart, on the line while they
  wait, "Restart to play it" in the title (`R.deskPedalBehind`). Its row
  in Messages has Restart in the place a row's key goes, 80 px as Dismiss
  is, inside the row at 1280 and on a phone (the owner,
  8 Dec 2026: a change that needs a restart, played without a Stop and a
  Start), which asks, then sends the agent's restart; the line has no key.
- **Driven by pedal** (the old strip's "driven by pedal"): a channel's
  fader a pedal on its volume drives says "Pedal sets it" when touched,
  as a blend's does, its title naming the pedal and how
  (`R.deskDriver`); nothing is sent, so it never fights the pedal.

Three parts, as the other desk tests are laid out: rig.js's decisions in
a bare page; the desk in Chromium at 1280x800 against a real agent over
the stand-in rig (`ui_fake`); and `assert_holds`, its strict defaults,
over the pedal states at 1280x800 and on a phone (the failure states are
in test_ui_desk.py's and test_ui_desk_phone.py's walks).

What stands in for what. The rig's children and their crashes are the
supervisor's records (`exit_record`) put in the agent's list; Sushi not
answering is the stand-in's every connection refused; a refused start is
`UiLifecycle.refuse_up`; the pedals are `ui_fake.UiPedals`' fake port into
the agent's real MIDI listener, and the rig file the agent's real routes
write. Sushi's own mapping of the pedal onto a volume is not stood in:
the test sets the gain on the stand-in as Sushi would. The stand-in's
`up` does not compile the rig file again (only its restart does), so
where a test starts the rig again from its file it says so and does it
(`UpCompiles`). Not here: the real rig, a real Carla crashing, a real
FBV, Sushi's own MIDI mapping, a touch screen.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

pytest.importorskip("aiohttp")

from layout_hold import assert_holds  # noqa: E402
from test_ui import Page, blank, browser, expect, rigjs, served  # noqa: E402,F401
from test_ui_desk import (DESK, LONG_ARM_MS, GONE, amp_exited, desk_page, engine_down, lamp,  # noqa: E402
                          recorder_ready, start_refused, sushi_silent, until)
from test_ui_desk_keys import calls, drag  # noqa: E402
from test_ui_desk_left import settled  # noqa: E402
from test_ui_desk_mix import fader, gain_db, gain_posts, strip, well  # noqa: E402
from test_ui_desk_phone import PASS_THROUGH, STRIPS, Finger, phone_controls, phone_page  # noqa: E402
from test_ui_desk_rig import Refusing, down_page, power, record_ready  # noqa: E402
from ui_fake import RIG_FILE, Playing, Served, UiLifecycle  # noqa: E402

from sushi_rig import agent_client  # noqa: E402
from sushi_rig.live import LiveError  # noqa: E402
from sushi_rig.rigfile import level_to_gain  # noqa: E402
from sushi_rig.supervisor import exit_record  # noqa: E402

UP = {"running": True, "config_name": "electric_board", "pgid": 4242, "started_at": "2026-12-02T20:00:00+00:00",
      "uptime_seconds": 720, "rig": "electric_board", "children": {}}
LIVE_OK = {"ok": True, "status": 200, "body": {}}
READY = {"ok": True, "status": 200, "body": {"state": "idle", "stems": []}}
RESTART_NOW = ("Restart to play it: Restart, beside this in Messages (press the line), restarts electric_board from its "
               "file, keeping its setlist and Mute all. It asks: press it again.")
TODO = "To bring it back, press Stop (it asks: press it again), then Start, which starts electric_board again."
VOLUME_MAP = "midi:\n  controller: fbv\n  controls:\n  - {control: pedal, volume: vocal}\n"


def health(rig=None, **agent):
    return {"ok": True, "status": 200, "body": {"rig": UP if rig is None else rig, "agent": agent}}


def crash(name, run=UP, **more):
    return {**exit_record(name, 4300, -11, at="2026-12-02T21:00:00+00:00", phase="running", config_name="electric_board",
                          log=Path(f"/run/user/1000/sushi-rig/logs/{name}.log"), pgid=run["pgid"], started_at=run["started_at"]),
            **more}


def items(page, h, live=LIVE_OK, record=READY):
    return rigjs(page, "return R.deskLampItems(R.deskLamps(arg.h, arg.live, arg.record));", {"h": h, "live": live, "record": record})


# --------------------------------------------------------------------------- #
# rig.js: the rig has failed
# --------------------------------------------------------------------------- #

def test_a_failure_a_restart_brings_back_says_what_failed_and_stop_then_start(blank):
    amp = items(blank, health(supervisor={"crashed": [crash("amp")]}))
    assert [i["title"] for i in amp] == ["Amp exited · Stop, then Start"]
    detail = amp[0]["detail"]
    lines = detail.split("\n")
    assert lines[0] == "Amp exited." and lines[-1] == TODO, detail
    # The crash in the supervisor's words: what it means and where its log is.
    assert "the guitar through the amp is silent" in detail and "/run/user/1000/sushi-rig/logs/amp.log" in detail
    # Each child of the run, in the old band's words.
    for child, word in (("sushi", "Sushi exited"), ("recorder", "Recorder exited"), ("qpwgraph", "Patchbay exited")):
        assert [i["title"] for i in items(blank, health(supervisor={"crashed": [crash(child)]}))] == [f"{word} · Stop, then Start"]
    # Sushi not answering with the rig up, its reason in the title.
    silent = items(blank, health(), live={"ok": False, "status": 503, "reason": "Sushi is not reachable (test)"})
    assert [i["title"] for i in silent] == ["Sushi unreachable · Stop, then Start"]
    assert "Sushi is not reachable (test)" in silent[0]["detail"] and silent[0]["detail"].endswith(TODO)
    # The amp gone at its start, and a child the state file says is gone.
    no_amp = items(blank, health(warnings=["NO AMP: amp did not start: carla exited"]))
    assert [i["title"] for i in no_amp] == ["No amp · Stop, then Start"]
    gone = items(blank, health({**UP, "children": {"amp": {"pid": 9, "alive": False}}}))
    assert [i["title"] for i in gone] == ["Amp not running · Stop, then Start"]
    # The same failure keeps its id from poll to poll, so its place and time.
    assert items(blank, health(supervisor={"crashed": [crash("amp")]}))[0]["id"] == amp[0]["id"]


def test_what_a_restart_cannot_mend_or_is_mending_is_said_as_before(blank):
    # An earlier run's crash: not this rig's, nothing on the line.
    assert items(blank, health(supervisor={"crashed": [crash("amp", run={**UP, "pgid": 999})]})) == []
    # While the agent is busy (a restart may be what brings it back): the
    # lamp's own words, and no advice.
    busy = items(blank, health(busy="restart", supervisor={"crashed": [crash("amp")]}))
    assert [i["title"] for i in busy] == ["Amp: exited"] and "Stop" not in busy[0]["detail"]
    # Two faults on one lamp: its count, as ever, and what to press last.
    two = items(blank, health(stuck_live_calls=2, supervisor={"crashed": [crash("sushi")]}))
    assert [i["title"] for i in two] == ["Engine: 2 problems"] and two[0]["detail"].endswith(f"\n{TODO}")
    # A fault no restart is said to mend keeps the lamp's words.
    stuck = items(blank, health(stuck_live_calls=2))
    assert [i["title"] for i in stuck] == ["Engine: stuck"] and "Stop" not in stuck[0]["detail"]
    # The amp's settings not restored is not the amp gone.
    kept = items(blank, health(warnings=["amp parameters not restored: x"]))
    assert [i["title"] for i in kept] == ["Amp: not started"]


def test_sushi_exited_is_one_failure_with_the_read_that_fails_after_it(blank):
    # The supervisor restarts nothing, so Sushi's exit leaves its crash
    # record and every read of /live failing, and the agent's record of that
    # read: one failure, Sushi exited, not "Engine: 2 problems".
    gone = {"ok": False, "status": 503, "reason": "the rig is up but Sushi is not reachable (test)"}
    read = {"kind": "live", "command": ["GET", "/live"], "message": "the rig is up but Sushi is not reachable (test)"}
    for h in (health(supervisor={"crashed": [crash("sushi")]}),
              health(supervisor={"crashed": [crash("sushi")]}, last_error=read)):
        said = items(blank, h, live=gone)
        assert [i["title"] for i in said] == ["Sushi exited · Stop, then Start"], said
        detail = said[0]["detail"]
        assert detail.startswith("Sushi exited.\n") and detail.endswith(f"\n{TODO}"), detail
        # The failed read is in its title, not a second fault.
        assert "Sushi is not reachable (test)" in detail and "2 problems" not in detail
    # An earlier run's Sushi crash is not this one: the read failing is said as ever.
    earlier = items(blank, health(supervisor={"crashed": [crash("sushi", run={**UP, "pgid": 999})]}), live=gone)
    assert [i["title"] for i in earlier] == ["Sushi unreachable · Stop, then Start"]


def test_a_refused_start_says_press_start_and_a_failed_restart_too(blank):
    down = {"running": False, "verdict": "absent"}
    failed = {"kind": "lifecycle", "command": ["up", "electric_board", "--rig"], "at": "t",
              "message": "error: no machine file for this host (test)"}
    got = rigjs(blank, """
      const page = (reason) => R.deskRefusalWords('start', 'electric_board', {ok: false, status: 409, reason});
      const items = (rig, e) => R.deskLampItems(R.deskLamps({ok: true, status: 200, body: {rig, agent: {last_error: e}}}, null, arg.ready));
      return {
        lamp: items(arg.down, arg.failed), restart: items(arg.down, {...arg.failed, command: ['restart']}),
        restartKnown: items(arg.down, {...arg.failed, command: ['restart'],
          message: "x.yaml cannot be wired on this machine:\\n  role 'guitar-in': no live port with alias 'iD14:capture_AUX0'"}),
        unknown: page('error: no machine file for this host (test)'),
        plugins: page('not switched to x: 2 plugin(s) it loads are missing'),
        interface: page("x.yaml cannot be wired on this machine:\\n  role 'guitar-in': no live port with alias 'iD14:capture_AUX0'"),
        orphaned: page("a previous rig's supervisor (12) is gone but its process group still has members: …"),
        running: page('a rig is already running: clean is up.'),
        gone: page('no such rig: nope'),
        ownRestart: R.deskLifecycleWords('restart', 'electric_board', {ok: false, status: 500, reason: 'error: no machine file for this host (test)'}),
        ownRestartDown: R.deskLifecycleWords('restart', 'electric_board', {ok: false, status: 500, reason: 'error: no machine file for this host (test)'}, {down: true}),
        stop: R.deskRefusalWords('stop', 'electric_board', {ok: false, status: 409, reason: 'what?'}),
        switch: R.deskRefusalWords('switch', 'electric_board', {ok: false, status: 409, reason: 'what?'}),
      };""", {"down": down, "failed": failed, "ready": READY})
    # The agent's record of a refused start, on the line in the page's words,
    # what to press in its title before the agent's own words, whole.
    assert [i["title"] for i in got["lamp"]] == ["Not started · no machine file for this host"]
    assert got["lamp"][0]["detail"] == ("Not started: electric_board.\nPress Start to try again.\n\nThe agent said:\n"
                                        "error: no machine file for this host (test)")
    # A restart that left no rig up (the old band's "Restart failed"): Start.
    assert [i["title"] for i in got["restart"]] == ["Not restarted · no machine file for this host"]
    assert "\nPress Start to try again.\n" in got["restart"][0]["detail"]
    assert [i["title"] for i in got["restartKnown"]] == ["Interface not connected · plug it in"]
    assert "then press Start again." in got["restartKnown"][0]["detail"] and "restart again" not in got["restartKnown"][0]["detail"]
    # The page's own refusal says the same; said once where its cause says it.
    assert got["unknown"]["title"] == got["lamp"][0]["detail"]
    assert "\nThen press Start to try again.\n" in got["plugins"]["title"]
    assert got["interface"]["title"].count("press Start") == 1 and "Then press Start" not in got["interface"]["title"]
    assert "Then press Start" not in got["orphaned"]["title"] and "then Start again" in got["orphaned"]["title"]
    # The page's own restart refused: as before while it is not known to have
    # left the rig down; once it has, Start, as the agent's record of it says.
    assert got["ownRestart"] is None
    assert got["ownRestartDown"]["text"] == "Not restarted · no machine file for this host"
    assert "\nPress Start to try again.\n" in got["ownRestartDown"]["title"]
    # Not where Start is not the answer, nor for a stop or a switch.
    for name in ("running", "gone", "stop", "switch"):
        assert "press Start to try again" not in got[name]["title"].lower(), name


def test_the_pages_own_refused_start_is_over_once_a_rig_has_come_up_since(blank):
    down = health({"running": False})
    got = rigjs(blank, """
      const over = R.deskRefusalOver;
      return {
        start: [over({op: 'start'}, arg.down), over({op: 'start', down: true}, arg.down), over({op: 'start', down: true}, arg.up),
                over({op: 'start'}, arg.up)],
        restart: over({op: 'restart', down: true}, arg.up), stop: over({op: 'stop', down: true}, arg.up),
        none: [over({}, arg.up), over(null, arg.up), over({op: 'start', down: true}, null),
               over({op: 'start', down: true}, {ok: false, reason: 'x'}), over({op: 'start', down: true}, arg.busy)],
      };""", {"down": down, "up": health(), "busy": health(busy="up")})
    # Down after it: noted; then a rig up: over. Made while a rig was up (a
    # rig up already, unsaved work), it stays: no rig came up since.
    assert got["start"] == ["down", "down", "over", None]
    assert got["restart"] == "over" and got["stop"] is None
    assert got["none"] == [None] * 5


# --------------------------------------------------------------------------- #
# rig.js: not playing yet, and driven by pedal
# --------------------------------------------------------------------------- #

def midi(behind, assignments=()):
    fbv = {"name": "fbv", "type": "pedal", "port": "FBV", "channel": 0, "controls": [
        {"name": "pedal", "sends": {"cc": 7}, "kind": "expression", "behaviour": None, "range": [0, 127], "job": None,
         "takes": ["volume", "parameter", "blend"]}]}
    return {"ok": True, "status": 200, "body": {"ok": True, "controllers": [fbv], "rig": "electric_board", "behind": behind,
            "assignments": {"controller": "fbv", "port": 0, "programs": None, "controls": list(assignments)},
            "ignored": [], "machine": "box.yaml"}}


def test_a_pedal_setting_waiting_for_a_restart_is_a_message_with_what_to_press(blank):
    got = rigjs(blank, """
      const said = (m, o) => R.deskPedalBehind(R.pedalBoard(m, null), o);
      return {behind: said(arg.behind), ranges: said(arg.ranges), curve: said(arg.curve), playing: said(arg.playing),
              old: said(arg.behind, {current: false}), unread: said(null), refused: said({ok: false, status: 0, reason: 'x'})};""",
        {"behind": midi({"midi": True, "agent": True, "restart": True}),
         "ranges": midi({"midi": True, "agent": True, "ranges": True, "unconfirmed": None, "restart": True}),
         "curve": midi({"midi": True, "agent": True, "ranges": False, "curve": True, "unconfirmed": None, "restart": True}),
         "playing": midi({"midi": False, "agent": False, "restart": False})})
    b = got["behind"]
    # The plain tone: "ask" (the accent) is a key waiting for its second press.
    assert (b["title"], b["ok"], b["tone"]) == ("Not playing yet", True, "info")
    # The old Pedals section's words, then what to press: Restart, in
    # its row in Messages (no key on the line).
    assert b["detail"] == ("This file's pedal mappings are not playing yet: Sushi loads them when electric_board restarts.\n"
                           + RESTART_NOW)
    assert b["id"] == "pedals:behind:electric_board:Not playing yet" and b["restart"] == "electric_board"
    assert got["ranges"]["title"] == "Ranges changed" and "Restart to play it" in got["ranges"]["detail"]
    assert got["curve"]["title"] == "New blend curve" and "Restart to play it" in got["curve"]["detail"]
    # Nothing waiting, an answer for the run before, or none: nothing said.
    assert got["playing"] is None and got["old"] is None and got["unread"] is None and got["refused"] is None


def test_a_row_waiting_for_a_restart_has_restart_where_its_key_goes(blank):
    got = rigjs(blank, """
      const wait = {id: 'w', n: 2, at: 2000, ok: true, tone: 'info', title: 'Not playing yet', detail: 'x', restart: 'electric_board'};
      const rows = (o, items = [wait], history = []) => R.deskMessageRows(items, history, o);
      const key = 'restart\u0000electric_board';
      return {
        edit: rows({})[0], play: rows({locked: true})[0], busy: rows({busy: 'Restarting'})[0],
        armed: rows({arm: {key, what: 'restart', tell: null}})[0], drop: rows({arm: {key, what: 'discard'}})[0],
        past: rows({}, [], [wait])[0], dismissed: rows({}, [{...wait, dismiss: true}])[0],
        plain: rows({}, [{id: 'p', n: 1, ok: true, title: 'Muted'}])[0],
      };""")
    k = got["edit"]["restart"]
    assert (k["label"], k["held"], k["off"], k["busy"], k["asks"], k["aria"]) == (
        "Restart", None, None, False, "restart", "Restart electric_board now")
    assert k["title"].startswith("Restart electric_board now, from its file") and "keeps its setlist and Mute all" in k["title"]
    assert got["edit"]["clear"] is None
    # Live in Play, as Stop and Start are; asking first, as Stop does there.
    assert got["play"]["restart"]["held"] is None
    assert got["busy"]["restart"]["busy"] and got["busy"]["restart"]["title"].endswith("Restarting: wait for it to finish.")
    assert (got["armed"]["restart"]["label"], got["armed"]["restart"]["tell"]) == (
        "Restart?", "Press Restart? again to restart electric_board")
    assert got["drop"]["restart"]["label"] == "Drop?"
    assert "drop what no save has written" in got["drop"]["restart"]["tell"]
    # Only while it waits (standing), and never in place of a Dismiss.
    assert got["past"]["restart"] is None and got["plain"]["restart"] is None
    assert got["dismissed"]["restart"] is None and got["dismissed"]["clear"]["label"] == "Dismiss"


def test_a_standing_failure_is_said_over_a_setting_waiting_or_a_question(blank):
    got = rigjs(blank, """
      const crashed = {ok: true, status: 200, body: {rig: arg.up, agent: {supervisor: {crashed: [arg.crash]}}}};
      const [amp] = R.deskLampItems(R.deskLamps(crashed, {ok: true, status: 200, body: {}}, arg.ready)).map((i) => ({...i, n: 1}));
      const wait = {id: 'w', n: 2, ok: true, tone: 'info', title: 'Not playing yet'};
      const asked = {id: 'q', n: 3, ok: true, tone: 'ask', title: 'Changed: press again'};
      const done = {id: 'd', n: 4, ok: true, title: 'Muted'};
      const refused = {id: 'h', n: 1, ok: false, title: 'Pedal sets it'};
      const m = (items) => R.deskMessage(items);
      return {wait: m([amp, wait]), ask: m([amp, asked]), both: m([wait, amp, asked]), alone: m([wait]),
              done: m([amp, wait, done]), later: m([{...amp, n: 5}, wait]), pressed: m([refused, wait])};""",
        {"up": UP, "crash": crash("amp"), "ready": READY})
    # The amp silent is what the line says, red, whatever waits beside it.
    for name in ("wait", "ask", "both", "later"):
        assert (got[name]["text"], got[name]["tone"]) == ("Amp exited · Stop, then Start", "bad"), name
    assert (got["alone"]["text"], got["alone"]["tone"]) == ("Not playing yet", "info")
    # A result just said is still the newest thing said, and a press refused
    # (a moment's, not the rig's state) does not hold the line over what waits.
    assert got["done"]["text"] == "Muted"
    assert got["pressed"]["text"] == "Not playing yet"


def test_a_faders_pedal_is_named_and_how_it_drives_it(blank):
    vol = {"control": "pedal", "volume": "vocal"}
    blend = {"control": "pedal", "blend": ["board", "vocal"]}
    got = rigjs(blank, """
      const fader = (name, control, m) => R.deskFader(name, {db: -6, driven: R.deskDriver(name, control, m ? R.pedalBoard(m, null) : null)});
      return {volume: fader('vocal', 'pedal', arg.vol), blend: fader('vocal', 'pedal', arg.blend),
              waiting: fader('vocal', 'pedal', arg.waiting), ranges: fader('vocal', 'pedal', arg.ranges),
              curve: fader('vocal', 'pedal', arg.curve), unread: fader('vocal', 'pedal', null),
              free: fader('board', null, arg.vol), bare: R.deskFader('vocal', {db: -6, driven: 'b'})};""",
        {"vol": midi({"restart": False}, [vol]), "blend": midi({"restart": False}, [blend]),
         "waiting": midi({"midi": True, "agent": True, "restart": True}, [vol]),
         "ranges": midi({"midi": True, "agent": True, "ranges": True, "unconfirmed": None, "restart": True}, [vol]),
         "curve": midi({"midi": True, "agent": True, "curve": True, "unconfirmed": None, "restart": True}, [blend])})
    tail = ": it follows the pedal, so it is not set from here (and a save does not write it)."
    # "Pedal sets it" on the line when touched, as a blend's; the title says which pedal, and how.
    assert got["volume"]["off"] == {"text": "Pedal sets it", "title": f"Driven by fbv's pedal, the pedal on vocal's volume{tail}"}
    assert got["volume"]["title"] == f"vocal volume: −6.0 dB\nDriven by fbv's pedal, the pedal on vocal's volume{tail}"
    assert got["blend"]["off"]["title"] == f"Driven by fbv's pedal, a MIDI blend{tail}"
    # GET /midi's `behind` is the whole file's: it does not say which mapping
    # waits (only ranges moved, a blend's curve, another control assigned),
    # so the fader does not say "Not playing yet" of its own pedal; the line
    # says what waits, for the file (`deskPedalBehind`).
    for name in ("waiting", "ranges", "curve"):
        assert "Not playing yet" not in got[name]["title"] and "restart" not in got[name]["off"]["title"], name
    assert got["waiting"]["off"] == got["volume"]["off"]
    assert got["unread"]["off"]["title"] == f"Driven by pedal{tail}"
    assert got["free"]["off"] is None
    assert got["bare"]["off"]["title"].startswith("Driven by b, a MIDI blend")


SAVE_FIRST = "If the rig has unsaved changes, Save first: Stop and Start reload the rig file."
NOT_IN_GRAPH = ("Sushi is not in the audio graph, though it is running: PipeWire restarted or dropped it, and the rig "
                "is SILENT until it is started again: restart the rig (Save first if you've changed it)")
STALLED = ("the audio graph is not answering (pw-dump did not answer within 2 s): PipeWire may be stalled, and the rig "
           "is silent while it is. If it goes on, restart PipeWire (systemctl --user restart pipewire), then restart "
           "the rig; if the start is refused as cannot be wired, wait a moment and try again")
NO_PIPEWIRE = ("PipeWire is not running (pw-dump failed: can't connect: Host is down): the rig is SILENT. Start it: "
               "restart PipeWire (systemctl --user restart pipewire), then restart the rig; if the start is refused as "
               "cannot be wired, wait a moment and try again")


def graph(message):
    return {"problems": [{"kind": "graph", "at": "2026-12-02T21:10:00+00:00", "message": message}]}


def test_sushi_out_of_the_audio_graph_lights_the_engine_and_says_stop_then_start_saving_first(blank):
    """#344's page half: a supervisor problem of `kind: graph` (B2d) is the
    sound, so the Engine lamp's, not the Agent's "a problem". The agent's
    words name a Restart; the desk has no Restart key (the owner, 5 Dec), so
    the line says Stop, then Start, and the title says to Save first, since
    a Start reloads the rig file. PipeWire stalled or not running says to
    restart PipeWire before that."""
    def one(message):
        got = lamps(blank, health(supervisor=graph(message)))
        return got, items(blank, health(supervisor=graph(message)))

    for message, word, title in ((NOT_IN_GRAPH, "not in graph", "Not in audio graph · Stop, then Start"),
                                 (STALLED, "PipeWire stalled", "PipeWire stalled · Stop, then Start"),
                                 (NO_PIPEWIRE, "no PipeWire", "PipeWire not running · Stop, then Start")):
        state, said = one(message)
        assert (state["engine"], state["agent"]) == (("bad", word), ("ok", "answering")), message
        assert [i["title"] for i in said] == [title]
        detail = said[0]["detail"]
        assert f"The audio graph: {message}" in detail and detail.endswith(f"{TODO} {SAVE_FIRST}"), detail
        pipewire = "Restart PipeWire first (systemctl --user restart pipewire)"
        assert (pipewire in detail) == (message != NOT_IN_GRAPH), detail
    # Any other problem of the supervisor's is the Agent's, as it was.
    stuck = lamps(blank, health(supervisor={"problems": [{"kind": "stuck", "message": "pids 1, 2 still held"}]}))
    assert (stuck["agent"], stuck["engine"]) == (("bad", "a problem"), ("ok", "running"))
    # While the agent is busy, nothing to press: a restart may be mending it.
    busy = items(blank, health(busy="restart", supervisor=graph(NOT_IN_GRAPH)))
    assert [i["title"] for i in busy] == ["Engine: not in graph"]


def lamps(page, h, live=LIVE_OK, record=READY):
    got = rigjs(page, "return R.deskLamps(arg.h, arg.live, arg.record);", {"h": h, "live": live, "record": record})
    return {lamp["key"]: (lamp["state"], lamp["word"]) for lamp in got}


def links(linked, missing=(), **more):
    return {"links": {"linked": linked, "missing": [list(pair) for pair in missing], "patchbay": "rig.qpwgraph",
                      "at": "2026-12-02T21:10:00+00:00", **more}}


DROPPED = [("sushi:audio_output_0", "iface:playback_FL")]


def test_links_missing_light_the_links_lamp_red_naming_them_and_a_look_not_made_is_dark(blank):
    """#347's page half: `supervisor.links` (B2e). Links missing, the lamp
    red, "Not linked: <out> → <in>" by the names the owner knows, the
    patchbay's after; Stop, then Start, with Save first, as for the graph.
    A look that could not be made (`linked` null) is no finding: dark,
    "could not look", its problem the title. None yet, or all made, as
    before."""
    def lamp_of(h):
        got = rigjs(blank, "return R.deskLamps(arg, {ok: true, status: 200, body: {}}, null);", h)
        return next(lamp for lamp in got if lamp["key"] == "links")

    dropped = health(supervisor=links(False, DROPPED))
    assert lamps(blank, dropped)["links"] == ("bad", "not linked")
    said = items(blank, dropped)
    assert [i["title"] for i in said] == ["Not linked · Stop, then Start"]
    detail = said[0]["detail"].split("\n")
    assert detail[:3] == ["Not linked.", "Not linked: Sushi out 1 → iface playback FL.",
                          "In rig.qpwgraph: sushi:audio_output_0 -> iface:playback_FL."], detail
    assert detail[3].startswith("With qpwgraph running, a device that comes back is linked again by it")
    assert detail[3].endswith(f"{TODO} {SAVE_FIRST}"), detail
    # Many: four named, then how many more; all of them by the patchbay's names.
    many = [(f"sushi:audio_output_{i}", "iface:playback_FL") for i in range(6)]
    title = lamp_of(health(supervisor=links(False, many)))["title"]
    assert "Not linked: Sushi out 1 → iface playback FL; Sushi out 2 → iface playback FL; Sushi out 3 → iface " \
           "playback FL; Sushi out 4 → iface playback FL, and 2 more." in title, title
    assert "sushi:audio_output_5 -> iface:playback_FL." in title
    # A look not made: dark, with why; nothing on the line.
    unseen = health(supervisor=links(None, problem="pw-link -l failed: exit 1"))
    assert lamps(blank, unseen)["links"] == ("off", "could not look")
    assert lamp_of(unseen)["title"] == "Links: could not look at rig.qpwgraph. pw-link -l failed: exit 1"
    assert items(blank, unseen) == []
    # All made: green, and the title says the patchbay was looked at.
    made = lamp_of(health(supervisor=links(True)))
    assert (made["state"], made["word"]) == ("ok", "made")
    assert made["title"] == "Links: none reported missing. Every link of rig.qpwgraph is in the graph."
    # No look yet (null, or an agent that has none), as before.
    for none in ({"links": None}, {}):
        assert lamp_of(health(supervisor=none))["title"] == "Links: none reported missing."
    # No rig up, or the agent busy: the last look is not read.
    assert lamps(blank, health({**UP, "running": False}, supervisor=links(False, DROPPED)))["links"] == ("off", "off")
    assert lamps(blank, health(busy="switch", supervisor=links(False, DROPPED)))["links"] == ("off", "switching")


def test_a_port_is_named_as_the_owner_knows_it(blank):
    got = rigjs(blank, "return arg.map((p) => R.portWords(p));",
                ["sushi:audio_output_0", "sushi:audio_input_3", "NAM:Input", "NAM:Output", "iface:capture_AUX0",
                 "Desk 2:playback_FL", "sushi:midi_in", "bare"])
    assert got == ["Sushi out 1", "Sushi in 4", "Amp in", "Amp out", "iface capture AUX0", "Desk 2 playback FL",
                   "sushi midi in", "bare"]


# --------------------------------------------------------------------------- #
# In Chromium: the rig has failed
# --------------------------------------------------------------------------- #

def line(p):
    return p.locator(".desk-msg-text")


def messages(p):
    """The Messages tab, opened from the line (its key laid over it)."""
    if not p.locator("#desk-panel").is_visible():
        p.locator(".desk-msg").click()
    expect(p.locator("#desk-panel")).to_be_visible()
    expect(p.locator('.desk-panel-tab[data-tab="messages"]')).to_have_attribute("aria-selected", "true")
    return p.locator("#desk-panel .desk-msg-row[data-msg]")


def close_panel(p):
    p.keyboard.press("Escape")
    expect(p.locator("#desk-panel")).to_be_hidden()


def crash_the_amp(s):
    up = s.state["describe"]()
    s.agent.supervisor.crashed.append(exit_record(
        "amp", 8302, -11, at="2026-12-02T21:08:22+00:00", phase="running", config_name=up["config_name"],
        log=Path("/run/user/1000/sushi-rig/logs/amp.log"), pgid=up["pgid"], started_at=up["started_at"]))


def test_a_crashed_amp_says_so_on_the_line_and_in_messages_and_goes_once_stop_and_start_bring_it_back(browser):
    with Served() as s:
        page = desk_page(browser, s)
        p = page.page
        recorder_ready(p)
        crash_the_amp(s)
        expect(lamp(p, "amp")).to_have_attribute("data-state", "bad")
        expect(line(p)).to_have_text("Amp exited · Stop, then Start")
        title = p.locator(".desk-msg").get_attribute("title")
        assert title.startswith("Amp exited · Stop, then Start\nAmp exited.\n"), title
        assert "the guitar through the amp is silent" in title and "/run/user/1000/sushi-rig/logs/amp.log" in title
        assert title.endswith(f"\n{TODO}"), title
        # No band, no badge, no key in the message: the line and its title.
        assert p.locator(".desk-screen button", has_text=re.compile("Restart")).count() == 0
        row = messages(p).filter(has_text="Amp exited")
        expect(row).to_have_count(1)
        expect(row).to_have_class(re.compile(r"\bstanding\b"))
        expect(row.locator("strong")).to_have_text("Amp exited · Stop, then Start")
        expect(row.locator(".desk-msg-whole")).to_contain_text("press Stop (it asks: press it again), then Start")
        close_panel(p)
        # The desk's own keys: Stop (it asks), then Start; the crash is then
        # an earlier run's, and the line no longer says it.
        power(p).click()
        expect(power(p)).to_have_text("Sure?")
        power(p).click()
        until(lambda: s.lifecycle.calls == [["down"]])
        expect(power(p)).to_have_text("Start")
        power(p).click()
        until(lambda: s.lifecycle.calls == [["down"], ["up", "electric_board"]])
        expect(p.locator(".desk-rig-word")).to_have_text(re.compile(r"^Up "))
        expect(lamp(p, "amp")).not_to_have_attribute("data-state", "bad")
        expect(line(p)).not_to_have_text(re.compile("Amp exited"))
        row = messages(p).filter(has_text="Amp exited")
        expect(row).to_have_count(1)
        expect(row).not_to_have_class(re.compile(r"\bstanding\b"))
        assert page.errors == []
        p.unroute_all(behavior="wait")
        page.close()


POWER_LINE = ("the laptop is in power-saver, not performance (held by sushi-rig (performance, \"a rig is up\"), "
              "org.gnome.SettingsDaemon.Power (power-saver, \"low battery\")): the sound can crackle. The rig's hold "
              "on performance is held, but a power-saver hold wins over it. Run `powerprofilesctl set performance`")


def test_the_power_warning_lights_the_engine_and_is_said_on_the_line_and_on_the_old_page(blank):
    """Sonny's crackle of 22 Dec could come back mid-set (a profile changed
    by hand, GNOME's power-saver hold on a low battery outranking the
    rig's): /health's power line lights the Engine lamp, the sound's, and
    the line says it, the whole line with its fix in the title. The old
    page boxes it too. `up`'s other warnings stay on their notice."""
    got = rigjs(blank, """return {
      desk: R.deskLampItems(R.deskLamps(arg.h, arg.live, arg.ready)),
      lamp: R.deskLamps(arg.h, arg.live, arg.ready).find((l) => l.key === 'engine'),
      old: R.agentProblems(arg.h).map((p) => [p.title, p.reason]),
      boxed: R.boxedWarnings(['no machine file at box.yaml', arg.line]),
      other: R.deskLampItems(R.deskLamps(arg.other, arg.live, arg.ready)),
    };""", {"h": health(warnings=[POWER_LINE]), "live": LIVE_OK, "ready": READY, "line": POWER_LINE,
            "other": health(warnings=["the power profile is balanced, and no machine file at box.yaml",
                                      "doctor: the power profile is balanced, not performance, with a rig up",
                                      "no machine file: the laptop is in balanced, not performance"])})
    assert [(i["title"], i["detail"]) for i in got["desk"]] == [("Engine: not in Performance",
                                                                 f"Engine: not in Performance.\n{POWER_LINE}")]
    assert got["lamp"]["state"] == "bad" and got["lamp"]["word"] == "not in Performance"
    assert got["old"] == [["Not in Performance", POWER_LINE]]
    assert got["boxed"] == [POWER_LINE]
    assert got["other"] == [], "only the warning's own words light it"


def test_the_id14_warning_lights_the_engine_and_is_a_box_but_never_the_broken_band(blank):
    """#136: /health's line when the iD14's volume fix is missing, made by
    doctor itself so the page and the words cannot drift apart, lights the
    Engine lamp, the sound's, with the whole line and its fix; the old page
    boxes it as "Right side quiet". Restart, the broken band's first action,
    leaves the laptop's settings as they were, so it is never that band."""
    from sushi_rig import doctor

    line = doctor.id14_warning(doctor.check_id14_volume(True, "iD14", [83] * 4, True, "/rule"))
    got = rigjs(blank, """return {
      desk: R.deskLampItems(R.deskLamps(arg.h, arg.live, arg.ready)),
      lamp: R.deskLamps(arg.h, arg.live, arg.ready).find((l) => l.key === 'engine'),
      old: R.agentProblems(arg.h).map((p) => [p.title, p.reason]),
      boxed: R.boxedWarnings(['no machine file at box.yaml', arg.line]),
      band: R.brokenView(arg.h, {ok: true}),
    };""", {"h": health(warnings=[line]), "live": LIVE_OK, "ready": READY, "line": line})
    assert [(i["title"], i["detail"]) for i in got["desk"]] == [("Engine: right side quiet",
                                                                 f"Engine: right side quiet.\n{line}")]
    assert got["lamp"]["state"] == "bad" and got["lamp"]["word"] == "right side quiet"
    assert got["old"] == [["Right side quiet", line]]
    assert got["boxed"] == [line]
    assert got["band"] is None


def test_with_no_rig_up_the_id14_warning_still_lights_the_engine(blank):
    """#405's review: the iD14's fix is the laptop's, to be in place before
    anything plays, so its line lights the Engine lamp with no rig up too,
    where the lamp would otherwise say off. /health gives the line with no
    rig up (test_agent.py's iD14 test runs its agent with none)."""
    from sushi_rig import doctor

    line = doctor.id14_warning(doctor.check_id14_volume(True, "iD14", [83] * 4, True, "/rule"))
    down = {"running": False, "verdict": "absent"}
    got = rigjs(blank, """
      const engine = (h) => R.deskLamps(h, arg.live, arg.ready).find((l) => l.key === 'engine');
      return {id14: engine(arg.id14), none: engine(arg.none)};""",
                {"id14": health(down, warnings=[line]), "none": health(down), "live": LIVE_OK, "ready": READY})
    assert got["id14"]["state"] == "bad" and got["id14"]["word"] == "right side quiet"
    assert line in got["id14"]["title"]
    assert (got["none"]["state"], got["none"]["word"]) == ("off", "off")


def test_the_power_warning_is_on_the_desk_line_while_it_holds_and_goes_when_performance_is_back(browser):
    """Against a real agent: its power look stood in (the daemon answering
    balanced while the rig's hold runs, as after a change by hand), the
    desk's Engine lamp goes red and the line says it; performance back, the
    lamp is green again."""
    from sushi_rig.power import Hold, Look

    with Served() as s:
        own = s.state["describe"]

        def holding():
            up = own()
            return {**up, "children": {**up.get("children", {}), "power-hold": {"pid": 4246, "alive": True}}}

        s.state["describe"] = holding
        ours = Hold("sushi-rig", "performance", "a rig is up")
        answers = [Look("performance", (ours,))]
        s.agent.power_check = lambda described: answers[-1]
        s.agent.POWER_REFRESH = 0.0
        page = desk_page(browser, s)
        p = page.page
        recorder_ready(p)
        expect(lamp(p, "engine")).to_have_attribute("data-state", "ok")
        answers.append(Look("balanced"))
        expect(lamp(p, "engine")).to_have_attribute("data-state", "bad")
        expect(line(p)).to_have_text("Engine: not in Performance")
        title = p.locator(".desk-msg").get_attribute("title")
        assert "the laptop is in balanced, not performance" in title and "`powerprofilesctl set performance`" in title
        assert "`sushi-rig restart` holds it again" in title, title
        answers.append(Look("performance", (ours,)))
        expect(lamp(p, "engine")).to_have_attribute("data-state", "ok")
        expect(line(p)).not_to_have_text("Engine: not in Performance")
        assert page.errors == []
        p.unroute_all(behavior="wait")
        page.close()


def test_sushi_not_answering_says_so_and_what_to_press_until_it_answers(browser):
    with Served() as s:
        page = desk_page(browser, s)
        p = page.page
        recorder_ready(p)

        def refuse(*_):
            raise LiveError(GONE)

        s.rig.connect = refuse
        # Sushi gone quiet is nothing the agent pushes: with the push stream
        # open the page's next read of /live, within 5 s and its poll's
        # second (A3), is the first to hear it.
        expect(line(p)).to_have_text("Sushi unreachable · Stop, then Start", timeout=7000)
        title = p.locator(".desk-msg").get_attribute("title")
        assert "SushiUnavailableError" in title and title.endswith(f"\n{TODO}"), title
        assert "SushiUnavailableError" not in p.locator(".desk-screen").inner_text()
        expect(messages(p).filter(has_text="Sushi unreachable")).to_have_class(re.compile(r"\bstanding\b"))
        close_panel(p)
        del s.rig.connect
        expect(lamp(p, "engine")).to_have_attribute("data-state", "ok")
        expect(line(p)).not_to_have_text(re.compile("Sushi unreachable"))
        p.unroute_all(behavior="wait")
        page.close()


def test_sushi_out_of_the_audio_graph_says_stop_then_start_on_the_line_until_the_problem_goes(browser):
    """#344's page half, in Chromium: the supervisor's `kind: graph`
    problem (stood in on the fake's supervisor, as the stuck calls are)
    lights the Engine lamp, not the Agent's, and the line says what to
    press, Save first in its title; no Restart key appears for it."""
    with Served() as s:
        page = desk_page(browser, s)
        p = page.page
        recorder_ready(p)
        expect(lamp(p, "engine")).to_have_attribute("data-state", "ok")
        s.agent.supervisor.problems.append({"kind": "graph", "at": "2026-12-02T21:10:00+00:00", "message": NOT_IN_GRAPH})
        expect(lamp(p, "engine")).to_have_attribute("data-state", "bad")
        expect(lamp(p, "engine")).to_have_attribute("aria-label", "Engine: not in graph")
        expect(lamp(p, "agent")).to_have_attribute("data-state", "ok")
        expect(line(p)).to_have_text("Not in audio graph · Stop, then Start")
        title = p.locator(".desk-msg").get_attribute("title")
        assert f"The audio graph: {NOT_IN_GRAPH}" in title and title.endswith(f"{TODO} {SAVE_FIRST}"), title
        assert p.locator(".desk-screen button", has_text=re.compile("Restart")).count() == 0
        # A look that finds it right again takes the problem away.
        s.agent.supervisor.problems.clear()
        expect(lamp(p, "engine")).to_have_attribute("data-state", "ok")
        expect(line(p)).not_to_have_text(re.compile("audio graph"))
        assert page.errors == []
        p.unroute_all(behavior="wait")
        page.close()


def test_links_missing_light_the_links_lamp_and_say_which_and_a_look_not_made_goes_dark(browser):
    """#347's page half, in Chromium: /health's `supervisor.links` (the
    agent's B2e look, stood in on /health's answer, since this fake has
    none) lights the Links lamp red with the links named, and the line
    says what to press; a look that could not be made is dark, its problem
    the lamp's title, and nothing on the line."""
    with Served() as s:
        page = desk_page(browser, s)
        p = page.page
        recorder_ready(p)
        look = {"links": links(False, DROPPED)["links"]}

        def with_links(route):
            answer = route.fetch()
            body = answer.json()
            body["agent"]["supervisor"]["links"] = look["links"]
            route.fulfill(response=answer, json=body)

        p.route("**/health", with_links)
        expect(lamp(p, "links")).to_have_attribute("data-state", "bad")
        expect(lamp(p, "links")).to_have_attribute("aria-label", "Links: not linked")
        assert "Not linked: Sushi out 1 → iface playback FL." in lamp(p, "links").get_attribute("title")
        expect(line(p)).to_have_text("Not linked · Stop, then Start")
        title = p.locator(".desk-msg").get_attribute("title")
        assert "sushi:audio_output_0 -> iface:playback_FL" in title and title.endswith(SAVE_FIRST), title
        look["links"] = links(None, problem="pw-link -l failed: exit 1")["links"]
        expect(lamp(p, "links")).to_have_attribute("data-state", "off")
        expect(lamp(p, "links")).to_have_attribute("title", "Links: could not look at rig.qpwgraph. pw-link -l failed: exit 1")
        expect(line(p)).not_to_have_text(re.compile("Not linked"))
        assert page.errors == []
        p.unroute_all(behavior="wait")
        page.close()


def test_a_refused_start_says_press_start_and_goes_once_start_brings_a_rig_up(browser):
    life = Refusing()
    life.refused = "error: no machine file for this host (test)"
    with Served(lifecycle=life) as s:
        page = down_page(browser, s, last="electric_board")
        p = page.page
        record_ready(p)
        expect(power(p)).to_have_text("Start")
        power(p).click()
        until(lambda: life.calls == [["up", "electric_board"]])
        expect(line(p)).to_have_text("Not started · no machine file for this host")
        expect(p.locator(".desk-msg")).to_have_attribute("title", re.compile(re.escape("\nPress Start to try again.\n")))
        # The agent's record of it lights the Agent lamp, in the same words.
        expect(lamp(p, "agent")).to_have_attribute("data-state", "bad")
        rows = messages(p).filter(has_text="Not started")
        expect(rows.first.locator(".desk-msg-whole")).to_contain_text("Press Start to try again.")
        expect(p.locator("#desk-panel .desk-msg-row.standing[data-msg]", has_text="Not started")).to_have_count(2)
        close_panel(p)
        # Put right, and the same key pressed: a rig comes up, and neither
        # the page's refusal nor the lamp's is standing on the line.
        life.refused = None
        power(p).click()
        expect(p.locator(".desk-rig-word")).to_have_text(re.compile(r"^Up "))
        expect(lamp(p, "agent")).to_have_attribute("data-state", "ok")
        expect(line(p)).not_to_have_text(re.compile("^Not started"))
        messages(p)
        expect(p.locator("#desk-panel .desk-msg-row.standing[data-msg]", has_text="Not started")).to_have_count(0)
        expect(p.locator("#desk-panel .desk-msg-row[data-msg]", has_text="Not started").first).to_be_visible()
        assert page.errors == []
        p.unroute_all(behavior="wait")
        page.close()


def test_a_read_of_the_meters_that_fails_fades_them_and_says_nothing(browser):
    """The old page's rule (test_ui_broken_meters.py): a failed read of the
    levels is not the rig failing. The meters fade; the line says nothing."""
    before = list(Playing.levels)
    with Served(record=True) as s:
        try:
            s.recorder.engine = Playing
            page = desk_page(browser, s)
            p = page.page
            p.locator(".desk-rec").click()
            meters = p.locator(".desk-rec-meters")
            expect(meters).not_to_have_class(re.compile(r"\bidle\b"))
            said = line(p).text_content()
            p.route("**/record/levels", lambda route: route.fulfill(status=409, json={"ok": False, "reason": "no recorder (test)"}))
            expect(meters).to_have_class(re.compile(r"\bstale\b"))
            settled(p)
            expect(line(p)).to_have_text(said)
            assert "no recorder (test)" not in (p.locator(".desk-msg").get_attribute("title") or "")
            p.unroute("**/record/levels")
            expect(meters).not_to_have_class(re.compile(r"\bstale\b"))
            p.locator(".desk-rec").click()
            p.unroute_all(behavior="wait")
            page.close()
        finally:
            Playing.levels = before


# --------------------------------------------------------------------------- #
# In Chromium: not playing yet
# --------------------------------------------------------------------------- #

def midi_of(s):
    return yaml.safe_load((s.save.root / "config" / "rigs" / "electric_board.yaml").read_text()).get("midi")


class UpCompiles(UiLifecycle):
    """The stand-in's lifecycle with its `up` compiling the rig again from
    its file, as the real `up --rig` does (`UiSave.restarted`, which the
    stand-in runs for a restart only)."""

    async def run(self, args):
        outcome = await super().run(args)
        if args[0] == "up" and outcome.ok and self.on_restart:
            self.on_restart()
        return outcome


def test_a_pedal_setting_waiting_for_a_restart_is_said_and_goes_once_the_rig_starts_again(browser):
    """However the map got into the file (by hand here, as in
    test_ui_midi_assign.py), GET /midi says the running rig's mappings are
    behind it: the line says "Not playing yet", Restart to play it in its
    title, and Messages lists it, until the rig is started again."""
    with Served(save=True, pedals=True, lifecycle=UpCompiles()) as s:
        path = s.save.root / "config" / "rigs" / "electric_board.yaml"
        path.write_text(path.read_text() + VOLUME_MAP)
        page = desk_page(browser, s, unlocked=True)
        p = page.page
        recorder_ready(p)
        expect(line(p)).to_have_text("Not playing yet")
        title = p.locator(".desk-msg").get_attribute("title")
        assert title == ("Not playing yet\nThis file's pedal mappings are not playing yet: Sushi loads them when electric_board "
                         "restarts.\n" + RESTART_NOW), title
        expect(p.locator(".desk-msg")).to_have_attribute("data-tone", "info")
        # No key on the line: the line is words, and pressing it opens Messages.
        expect(p.locator(".desk-msg [data-key]")).to_have_count(0)
        row = messages(p).filter(has_text="Not playing yet")
        expect(row).to_have_class(re.compile(r"\bstanding\b"))
        expect(row.locator(".desk-msg-whole")).to_contain_text("Restart to play it")
        # Its one key, Restart, where a row's key goes, inside the row.
        expect(row.locator("[data-key]")).to_have_count(1)
        expect(row.locator("[data-key]")).to_have_text("Restart")
        restart_fits(p, row)
        close_panel(p)
        # The fader the map names does not say it waits: GET /midi's `behind`
        # is the whole file's and does not say which mapping waits. Its pedal
        # is named, and the line says what waits.
        expect(fader(p, "vocal")).to_have_attribute("title", re.compile(re.escape("Driven by fbv's pedal")))
        expect(fader(p, "vocal")).not_to_have_attribute("title", re.compile("Not playing yet"))
        # The desk's own keys: Stop, then Start, which starts it from its file.
        power(p).click()
        power(p).click()
        until(lambda: ["down"] in s.lifecycle.calls)
        expect(power(p)).to_have_text("Start")
        power(p).click()
        until(lambda: ["up", "electric_board"] in s.lifecycle.calls)
        expect(p.locator(".desk-rig-word")).to_have_text(re.compile(r"^Up "))
        expect(line(p)).not_to_have_text("Not playing yet")
        expect(messages(p).filter(has_text="Not playing yet")).not_to_have_class(re.compile(r"\bstanding\b"))
        close_panel(p)
        expect(fader(p, "vocal")).not_to_have_attribute("title", re.compile("Not playing yet"))
        assert page.errors == []
        p.unroute_all(behavior="wait")
        page.close()


def restart_now(p):
    """Restart, in the row of Messages for what waits."""
    return messages(p).filter(has_text="Not playing yet").locator('[data-key^="m:rst:"]')


def restart_fits(p, row):
    """Restart, and its words, inside its row, the row inside the page's
    width: nothing of it cut (a 120 px key ran past the row at 1280 and off
    a 390 px phone)."""
    key = row.locator('[data-key^="m:rst:"]')
    k, r = key.bounding_box(), row.bounding_box()
    width = p.evaluate("() => document.documentElement.clientWidth")
    assert r["x"] <= k["x"] and k["x"] + k["width"] <= r["x"] + r["width"] + 0.5, (k, r)
    assert k["x"] + k["width"] <= width and k["height"] >= 44, (k, width)
    assert key.evaluate("(el) => el.scrollWidth <= el.clientWidth"), "its word is cut"


def test_restart_beside_a_setting_waiting_plays_it_with_one_restart_in_play(browser):
    """The owner's ask of 8 Dec 2026: what waits for a restart is played
    without a Stop and a Start. In Play (the lock on), the line is pressed,
    and Restart beside "Not playing yet" asks, then sends the agent's
    restart (`/rig/restart`, the busy command `restart`), once, and nothing
    else: no `down`, no `up`. The rig is restarted from its file, so the
    setting plays and the message goes."""
    with Served(save=True, pedals=True, lifecycle=UpCompiles()) as s:
        path = s.save.root / "config" / "rigs" / "electric_board.yaml"
        path.write_text(path.read_text() + VOLUME_MAP)
        page = desk_page(browser, s)
        p = page.page
        sent = []
        p.on("request", lambda r: sent.append(r.post_data_json) if r.method == "POST" and "/rig/" in r.url
             and r.url.rsplit("/", 1)[-1] in ("up", "down", "restart") else None)
        recorder_ready(p)
        expect(p.locator(".desk-mode-keys .desk-play")).to_have_attribute("aria-pressed", "true")
        expect(line(p)).to_have_text("Not playing yet")
        key = restart_now(p)
        expect(key).to_have_text("Restart")
        key.click()
        expect(key).to_have_text("Restart?")
        restart_fits(p, messages(p).filter(has_text="Not playing yet"))
        expect(line(p)).to_have_text("Press Restart? again to restart electric_board")
        assert s.lifecycle.calls == [], "nothing sent on the first press"
        key.click()
        until(lambda: ["restart"] in s.lifecycle.calls)
        expect(line(p)).to_have_text("Restarted electric_board")
        assert s.lifecycle.calls == [["restart"]] and sent == [{}]
        close_panel(p)
        expect(line(p)).not_to_have_text("Not playing yet")
        expect(messages(p).filter(has_text="Not playing yet")).not_to_have_class(re.compile(r"\bstanding\b"))
        expect(restart_now(p)).to_have_count(0)
        assert page.errors == []
        p.unroute_all(behavior="wait")
        page.close()


def test_restart_refused_for_unsaved_work_asks_drop_and_then_drops_it(browser):
    with Served(save=True, pedals=True, lifecycle=UpCompiles()) as s:
        path = s.save.root / "config" / "rigs" / "electric_board.yaml"
        path.write_text(path.read_text() + VOLUME_MAP)
        agent_client.ask(s.url, "POST", "/live/parameter", {"processor": "board_send", "parameter": "gain", "value": 0.7})
        page = desk_page(browser, s, unlocked=True)
        p = page.page
        sent = []
        p.on("request", lambda r: sent.append(r.post_data_json) if r.method == "POST" and r.url.endswith("/rig/restart") else None)
        recorder_ready(p)
        expect(line(p)).to_have_text("Not playing yet")
        key = restart_now(p)
        key.click()
        key.click()
        until(lambda: len(sent) == 1)
        expect(key).to_have_text("Drop?")
        restart_fits(p, messages(p).filter(has_text="Not playing yet"))
        assert s.lifecycle.calls == [], "refused: nothing restarted"
        key.click()
        until(lambda: ["restart"] in s.lifecycle.calls)
        assert sent == [{}, {"discard": True}]
        close_panel(p)
        expect(line(p)).not_to_have_text("Not playing yet")
        p.unroute_all(behavior="wait")
        page.close()


@pytest.mark.parametrize("size", [(390, 844), (320, 640)], ids=["390", "320"])
def test_restart_beside_a_setting_waiting_fits_its_row_on_a_phone(browser, size):
    """On the stacked desk the row is narrower: Restart, and Restart?
    once pressed, stay inside it and on the screen."""
    with Served(save=True, pedals=True, lifecycle=UpCompiles()) as s:
        path = s.save.root / "config" / "rigs" / "electric_board.yaml"
        path.write_text(path.read_text() + VOLUME_MAP)
        page = phone_page(browser, s, size, edit=True)
        p = page.page
        recorder_ready(p)
        expect(line(p)).to_have_text("Not playing yet")
        row = messages(p).filter(has_text="Not playing yet")
        key = restart_now(p)
        expect(key).to_have_text("Restart")
        restart_fits(p, row)
        key.click()
        expect(key).to_have_text("Restart?")
        restart_fits(p, row)
        assert s.lifecycle.calls == []
        p.unroute_all(behavior="wait")
        page.close()


def test_a_sweep_assigned_from_the_desk_says_not_playing_yet(browser):
    """The desk's own pedal key (the old row's panel in its popover): a
    sweep, which plays once Sushi loads it, is written; the line then says
    it waits, and what to press."""
    with Served(save=True, pedals=True) as s:
        page = desk_page(browser, s, unlocked=True)
        p = page.page
        recorder_ready(p)
        p.locator('.desk-unit[data-unit="overdrive"] .desk-pedal').click()
        p.locator(".desk-pedal-pop").get_by_label("overdrive pedal sweeps").select_option("Drive")
        until(lambda: midi_of(s) == {"controller": "fbv", "controls": [{"control": "pedal", "parameter": "board/overdrive/Drive"}]})
        expect(line(p)).to_have_text("Not playing yet")
        expect(p.locator(".desk-msg")).to_have_attribute("title", re.compile(re.escape("Restart to play it: Restart, beside")))
        # What the assignment said is kept in Messages beside it.
        rows = messages(p)
        expect(rows.filter(has_text="Assigned pedal: board/overdrive/Drive")).to_have_count(1)
        expect(rows.filter(has_text="Not playing yet")).to_have_count(1)
        p.unroute_all(behavior="wait")
        page.close()


def test_a_crashed_amp_is_said_over_a_pedal_setting_that_waits(browser):
    """The amp silent, then a sweep assigned that waits for a restart: the
    line says the amp, red, not "Not playing yet"; Messages has both."""
    with Served(save=True, pedals=True) as s:
        page = desk_page(browser, s, unlocked=True)
        p = page.page
        recorder_ready(p)
        crash_the_amp(s)
        expect(line(p)).to_have_text("Amp exited · Stop, then Start")
        p.locator('.desk-unit[data-unit="overdrive"] .desk-pedal').click()
        p.locator(".desk-pedal-pop").get_by_label("overdrive pedal sweeps").select_option("Drive")
        until(lambda: midi_of(s) == {"controller": "fbv", "controls": [{"control": "pedal", "parameter": "board/overdrive/Drive"}]})
        rows = messages(p)
        expect(rows.filter(has_text="Not playing yet")).to_have_count(1)
        expect(rows.filter(has_text="Not playing yet")).to_have_class(re.compile(r"\bstanding\b"))
        close_panel(p)
        expect(line(p)).to_have_text("Amp exited · Stop, then Start")
        expect(p.locator(".desk-msg")).to_have_attribute("data-tone", "bad")
        p.unroute_all(behavior="wait")
        page.close()


# --------------------------------------------------------------------------- #
# In Chromium: driven by pedal
# --------------------------------------------------------------------------- #

def test_a_pedal_on_a_channels_volume_is_said_when_its_fader_is_touched_and_never_fought(browser):
    with Served(save=True, pedals=True, rig_file=RIG_FILE + VOLUME_MAP) as s:
        page = desk_page(browser, s, unlocked=True)
        p = page.page
        recorder_ready(p)
        sent = calls(p)
        f = fader(p, "vocal")
        why = "Driven by fbv's pedal, the pedal on vocal's volume: it follows the pedal"
        expect(f).to_have_attribute("aria-disabled", "true")
        expect(f).to_have_attribute("title", re.compile(re.escape(why)))
        # No mark on it: its strip looks as a blend's does.
        assert strip(p, "vocal").locator(".driven, .desk-driven").count() == 0
        expect(f).not_to_have_attribute("title", re.compile("Not playing yet"))
        # Touched: said on the line, the pedal named in its title; nothing sent.
        cap = strip(p, "vocal").locator(".desk-fader-cap")
        at = cap.bounding_box()
        drag(p, cap, -120)
        expect(line(p)).to_have_text("Pedal sets it")
        expect(p.locator(".desk-msg")).to_have_attribute("title", re.compile(re.escape(why)))
        assert cap.bounding_box() == at
        f.focus()
        p.keyboard.press("ArrowUp")
        p.mouse.move(at["x"] + at["width"] / 2, at["y"] + at["height"] / 2)
        p.mouse.wheel(0, -300)
        settled(p)
        assert gain_posts(sent, "vocal_send") == []
        assert gain_db(s, "vocal_send") == pytest.approx(-6, abs=1e-4)
        # The pedal moves it (Sushi's mapping, stood in): the fader follows.
        s.rig.set_parameter(None, "vocal_send", "gain", level_to_gain(-20.0))
        s.push()  # as the agent pushes a CC Sushi maps (A3)
        expect(well(p, "vocal")).to_have_value("−20.0")  # the level a field since TYPEDVOL
        settled(p)
        assert gain_posts(sent, "vocal_send") == []
        # The board's fader, which no pedal drives, is as it was.
        expect(fader(p, "board")).not_to_have_attribute("aria-disabled", "true")
        assert page.errors == []
        p.unroute_all(behavior="wait")
        page.close()


def test_a_driven_fader_says_pedal_sets_it_from_an_empty_line_by_every_way_in(browser):
    """Each way a player takes a fader, each on a line saying nothing: a
    drag, a key, the wheel (the pointer rested on it), and on a phone a
    finger's tap. Each says "Pedal sets it" and sends nothing."""
    with Served(save=True, pedals=True, rig_file=RIG_FILE + VOLUME_MAP) as s:
        def fresh(phone=False):
            page = phone_page(browser, s, (390, 844), edit=True) if phone else desk_page(browser, s, unlocked=True)
            p = page.page
            recorder_ready(p)
            expect(fader(p, "vocal")).to_have_attribute("aria-disabled", "true")
            expect(line(p)).to_have_text("")
            return page, p, calls(p), strip(p, "vocal").locator(".desk-fader-cap")

        def said(page, p, sent):
            expect(line(p)).to_have_text("Pedal sets it")
            settled(p)
            assert gain_posts(sent, "vocal_send") == []
            assert page.errors == []
            p.unroute_all(behavior="wait")
            page.close()

        page, p, sent, cap = fresh()
        drag(p, cap, -60)
        said(page, p, sent)

        page, p, sent, cap = fresh()
        fader(p, "vocal").focus()
        p.keyboard.press("ArrowUp")
        said(page, p, sent)

        page, p, sent, cap = fresh()
        b = cap.bounding_box()
        p.mouse.move(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2)
        p.wait_for_timeout(500)  # rested on it, so the wheel is meant (R.WHEEL_REST_MS)
        p.mouse.wheel(0, -100)
        said(page, p, sent)

        page, p, sent, cap = fresh(phone=True)
        Finger(p).on(cap, 0, 0)
        said(page, p, sent)
    assert gain_db(s, "vocal_send") == pytest.approx(-6, abs=1e-4)


def test_the_wheel_over_a_held_or_rigless_fader_is_the_pages_as_before(browser):
    """Only a fader a pedal drives takes a wheel it will not turn with, to
    say "Pedal sets it". Held in Play, a wheel over a fader the pointer
    rests on scrolls the page under it, as before; the line is left as it
    was and nothing is sent. With no rig up the strips are drawn blank, no
    channel's (a channel fader's "No rig" is only ever drawn before its
    first /live, as updaters run only with one), and the same holds there."""
    with Served(save=True) as s:
        page = phone_page(browser, s, (390, 844))
        p = page.page
        recorder_ready(p)
        sent = calls(p)

        def wheel_over(f, why):
            f.evaluate("e => e.scrollIntoView({block: 'center'})")
            p.wait_for_timeout(300)
            b = f.bounding_box()
            p.mouse.move(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2)
            p.wait_for_timeout(500)  # rested on it: a wheel meant for a fader that could take it
            said = line(p).text_content()
            y = p.evaluate("scrollY")
            p.mouse.wheel(0, -200)
            p.wait_for_timeout(500)
            assert p.evaluate("scrollY") < y, (why, y)
            assert line(p).text_content() == said, why
            p.mouse.move(1, 1)

        board = fader(p, "board")
        expect(board).to_have_attribute("aria-disabled", "true")
        expect(board).to_have_attribute("title", re.compile("Held in Play"))
        wheel_over(board, "held in Play")
        agent_client.ask(s.url, "POST", "/rig/down", {})
        expect(p.locator(".desk-power")).to_have_text("Start")
        expect(p.locator(".desk-mix-frame > .desk-strip[data-channel]")).to_have_count(0)
        wheel_over(p.locator(".desk-mix-frame > .desk-strip:nth-child(1) .desk-fader"), "no rig")
        settled(p)
        assert gain_posts(sent, "board_send") == [] and page.errors == []
        p.unroute_all(behavior="wait")
        page.close()


# --------------------------------------------------------------------------- #
# On a phone: each message whole on the line
# --------------------------------------------------------------------------- #

# The line's words as the player sees them: whether anything is cut (the
# text's box or the clamp in it overflowing), whether the first `key`
# characters are drawn whole inside the clamp, how many lines the words
# take, how far their middle is from the line's, and whether the clock shows.
SEEN = """(key) => {
  const box = document.querySelector('.desk-msg'), text = document.querySelector('.desk-msg-text');
  const inner = text.firstElementChild || text;
  const time = document.querySelector('.desk-msg-time');
  const r = document.createRange();
  r.selectNodeContents(inner);
  const words = r.getBoundingClientRect(), b = box.getBoundingClientRect(), clip = inner.getBoundingClientRect();
  const k = document.createRange(), node = inner.firstChild;
  k.setStart(node, 0);
  k.setEnd(node, key);
  const visible = [...r.getClientRects()].filter((x) => x.bottom <= clip.bottom + 0.5);
  return {text: text.textContent, clock: time.getClientRects().length > 0,
          cut: [text, inner].some((e) => e.scrollWidth > e.clientWidth + 0.5 || e.scrollHeight > e.clientHeight + 0.5),
          keyCut: [...k.getClientRects()].some((x) => x.bottom > clip.bottom + 0.5 || x.right > clip.right + 0.5),
          lines: new Set(visible.map((x) => Math.round(x.top))).size,
          off: Math.abs((Math.min(words.bottom, clip.bottom) + words.top) / 2 - (b.top + b.bottom) / 2), height: b.height};
}"""


def _quiet(enter, p):
    """A state's enter without its own check of the line's words, which
    `look` checks with the rest."""
    try:
        enter(p)
    except AssertionError:
        pass


@pytest.mark.parametrize("size", [(360, 800), (390, 844)], ids=["360", "390"])
def test_each_message_is_whole_on_a_phones_line(browser, size):
    """At a phone's width the line's clock is left out (Messages has the
    time) and the words wrap to two lines in the line's own 48 px: each of
    these messages whole, none cut, its words in the line's middle; a
    refused start's few words whole, the agent's cause after them cut at
    the end of two lines where it is long."""
    with Served(save=True, pedals=True, rig_file=RIG_FILE + VOLUME_MAP) as s:
        page = phone_page(browser, s, size, edit=True)
        p = page.page
        recorder_ready(p)
        seen = {}

        def look(words, key):
            try:
                expect(line(p)).to_have_text(words)
            except AssertionError:
                seen[words] = {"said instead": line(p).text_content()}
                return
            p.wait_for_timeout(150)
            seen[words] = {**p.evaluate(SEEN, len(key)), "whole": key == words}

        def enter_only(state):
            enter, leave = state
            return (lambda p: _quiet(enter, p)), leave

        pedals = pedal_states(s)
        for words, (enter, leave) in (("Amp exited · Stop, then Start", enter_only(next(iter(amp_exited(s).values())))),
                                      ("Sushi unreachable · Stop, then Start", enter_only(next(iter(sushi_silent(s).values())))),
                                      ("Pedal sets it", pedals["a driven fader touched"]),
                                      ("Not playing yet", pedals["a pedal setting not playing yet"]),
                                      ("Not started · no machine file for this host", enter_only(next(iter(start_refused(s).values())))),
                                      ("Sushi exited · Stop, then Start", engine_down(s))):
            enter(p)
            # A refused start ends in the agent's own words, of any length:
            # its few words are what must be whole; the rest may be cut at
            # the end of the second line, and Messages and the title have it.
            look(words, "Not started · " if words.startswith("Not started") else words)
            leave(p)
        problems = {w: v for w, v in seen.items() if "said instead" in v or v["clock"] or v["keyCut"]
                    or (v["whole"] and v["cut"]) or v["lines"] > 2 or v["off"] > 1 or v["height"] != 48}
        assert problems == {}, problems
        p.unroute_all(behavior="wait")
        page.close()


# --------------------------------------------------------------------------- #
# Nothing moves
# --------------------------------------------------------------------------- #

def pedal_states(s):
    """The pedal states, on a desk whose rig file maps the pedal onto the
    vocal's volume: the driven fader touched, and a sweep assigned from the
    desk that waits for a restart (and taken off again)."""
    def waiting(p):
        p.locator('.desk-unit[data-unit="overdrive"] .desk-pedal').click()
        p.locator(".desk-pedal-pop").get_by_label("overdrive pedal sweeps").select_option("Drive")
        expect(p.locator(".desk-pedal-pop")).to_be_hidden()
        expect(line(p)).to_have_text("Not playing yet")

    def played(p):
        p.locator('.desk-unit[data-unit="overdrive"] .desk-pedal').click()
        p.locator(".desk-pedal-pop").get_by_label("overdrive pedal sweeps").select_option("none")
        expect(p.locator(".desk-pedal-pop")).to_be_hidden()
        expect(line(p)).not_to_have_text("Not playing yet")

    def touched(p):
        cap = strip(p, "vocal").locator(".desk-fader-cap")
        cap.scroll_into_view_if_needed()  # the phone's strips are below the fold
        drag(p, cap, -60)
        expect(line(p)).to_have_text("Pedal sets it")

    def let_go(p):
        p.mouse.move(1, 1)

    # The fader first: the sweep takes the pedal off the vocal's volume in
    # the file, and taking it off again leaves the pedal on nothing.
    return {"a driven fader touched": (touched, let_go), "a pedal setting not playing yet": (waiting, played)}


@pytest.mark.parametrize("size", [(1280, 800), (390, 844), (360, 800)], ids=["1280", "390", "360"])
@pytest.mark.usefixtures("desk_skin")
def test_nothing_moves_through_the_pedal_messages(browser, size):
    with Served(save=True, pedals=True, rig_file=RIG_FILE + VOLUME_MAP) as s:
        phone = size[0] <= 932
        page = phone_page(browser, s, size, edit=True) if phone else desk_page(browser, s, unlocked=True, unlock_ms=LONG_ARM_MS)
        p = page.page
        recorder_ready(p)
        expect(fader(p, "vocal")).to_have_attribute("aria-disabled", "true")
        states = pedal_states(s)
        if phone:
            hold = assert_holds(p, {**phone_controls(3), **STRIPS}, states, restore_scroll=True, pass_through=PASS_THROUGH)
        else:
            mix = {"vocal fader": '.desk-strip[data-channel="vocal"] .desk-fader',
                   "vocal well": '.desk-strip[data-channel="vocal"] .desk-strip-db',
                   "board fader": '.desk-strip[data-channel="board"] .desk-fader',
                   "overdrive pedal": '.desk-unit[data-unit="overdrive"] .desk-pedal'}
            hold = assert_holds(p, {**DESK, **mix}, states)
        assert hold.never_seen == [] and set(hold.seen) == {*states, *(f"after {name}" for name in states)}
        p.unroute_all(behavior="wait")
        page.close()
