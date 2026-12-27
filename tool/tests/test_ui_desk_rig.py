"""The desk's Rig plate (`#desk`): Start or Stop, and Save, either side of
the rig's name (the UI plan of 2 Dec 2026, its pull request 11; #280's
point 7, the review's observations 25, 32 and 44).

Three parts, as the other desk tests are laid out. First rig.js's
decisions (`R.deskPowerKey`, `R.deskSaveKey`, `R.deskLastRig`,
`R.deskRefusalWords` and the words a red Agent lamp says on the line),
imported into a bare page and called; the failed start's words are tried
on the agent's own refusals, made by the real code that makes them
(`rig.prepare_rig` over the frozen rigs and the rig machine's captured
PipeWire graph with the interface taken out of it, as on 2 Dec;
`rig.plugins_refusal`), not on words copied by hand where that can be
helped. Then the screen in Chromium at 1280x800 against a real agent over
the stand-in rig (`ui_fake`), a fresh stand-in each: Start, Stop and Save
making the same calls as the old page's, Stop arming and letting go, the
last rig kept in this browser (and storage refusing), Save lit and unlit,
a refused start said in the desk's words, through the agent's own route
and answer, and Play. Last, `assert_holds` with its strict defaults.

Not here: the real rig, its interface unplugged for real, and a touch
screen.
"""

from __future__ import annotations

import functools
import json
import re
import tempfile
from pathlib import Path

import pytest

pytest.importorskip("aiohttp")

from layout_hold import assert_holds  # noqa: E402
from test_ui import Page, blank, browser, expect, rigjs, served  # noqa: E402,F401
from test_ui_desk import DESK, LONG_ARM_MS, desk_page, lamp, modes, on_loop, recorder_ready, until  # noqa: E402
from test_ui_desk_left import posts, press_held, settled  # noqa: E402
from test_ui_desk_mix import chan_key, opened  # noqa: E402
from ui_fake import Served, UiLifecycle  # noqa: E402

from sushi_rig import agent_client, rig  # noqa: E402
from sushi_rig.supervisor import Outcome  # noqa: E402

LAST = "sushi-rig.last-rig"
LIT = re.compile(r"\blit\b")
GO = re.compile(r"\bgo\b")
ARMED = re.compile(r"\barmed\b")
HELD = re.compile(r"\bheld\b")


# --------------------------------------------------------------------------- #
# The agent's own refusals, made by the code that makes them
# --------------------------------------------------------------------------- #

@functools.lru_cache(maxsize=None)
def refusals():
    """What the agent answers for a refused start, as the real code words
    it: `{cause: reason}`. The supervisor answers `str(RigError)` (after any
    warnings) as the `reason` of POST /rig/up's 409 (`Supervisor.up`,
    `Agent.lifecycle`); these are those strings.

    - "interface": the 2 Dec case. The rig machine's own PipeWire graph
      (fixtures/pw-dump-rig.json), its Audient iD14's nodes and ports taken
      out, as when PipeWire did not see it, and `prepare_rig` asked to wire
      the frozen electric-chorus against the frozen machine file.
    - "gone": `prepare_rig` for a rig config/rigs/ does not have.
    - "plugins": `plugins_refusal`, the compiled electric-chorus against an
      empty plugins folder.
    """
    from rig_fixtures import FIXTURES, FROZEN_MACHINE, frozen_checkout

    graph = json.loads((FIXTURES / "pw-dump-rig.json").read_text())
    gone = {o["id"] for o in graph if o.get("type") == "PipeWire:Interface:Node" and "iD14" in json.dumps(o)}
    assert len(gone) == 2, "the captured graph holds the iD14's two nodes"

    def kept(o):
        props = (o.get("info") or {}).get("props") or {}
        return o["id"] not in gone and props.get("node.id") not in gone

    unplugged = json.dumps([o for o in graph if kept(o)])
    out = {}
    with tempfile.TemporaryDirectory() as folder:
        root = frozen_checkout(Path(folder) / "checkout")
        run = Path(folder) / "run"
        # Wired against the whole graph, it comes up: the refusal is the
        # interface's absence, nothing else.
        rig.prepare_rig("electric-chorus", root, run, machine_file=FROZEN_MACHINE,
                        dump=(FIXTURES / "pw-dump-rig.json").read_text())
        for cause, name, dump in (("interface", "electric-chorus", unplugged), ("gone", "nope", unplugged)):
            with pytest.raises(rig.RigError) as refused:
                rig.prepare_rig(name, root, run, machine_file=FROZEN_MACHINE, dump=dump)
            out[cause] = str(refused.value)
        compiled = rig.compile_named_rig("electric-chorus", root, FROZEN_MACHINE)
        (Path(folder) / "empty").mkdir()
        out["plugins"], _ = rig.plugins_refusal(compiled, root, "electric-chorus", amp=False, folder=Path(folder) / "empty")
    assert out["interface"].startswith("electric-chorus.yaml cannot be wired on this machine:\n  role 'guitar-in': "
                                       "no live port with alias 'Audient iD14:capture_AUX0'"), out["interface"]
    return out


class Refusing(UiLifecycle):
    """The stand-in's lifecycle with `up` refused in the supervisor's own
    shape (`Supervisor.up`: `Outcome(False, 1, "", reason)`, the reason as
    `str(RigError)` is, with no "error: " before it) while `refused` is set;
    the agent's real route then answers the page. With no rig up."""

    def __init__(self):
        super().__init__(up=None)
        self.refused: str | None = None

    async def run(self, args):
        if args[0] == "up" and self.refused:
            self.calls.append(list(args))
            return Outcome(False, 1, "", self.refused)
        return await super().run(args)


# --------------------------------------------------------------------------- #
# rig.js: the decisions
# --------------------------------------------------------------------------- #

def health(rig=None, **agent):
    return {"ok": True, "status": 200, "body": {"rig": rig or {"running": False}, "agent": agent}}


UP = {"running": True, "config_name": "clean", "rig": "config/rigs/clean.yaml"}
RIGS = {"ok": True, "status": 200, "body": {"rigs": ["clean", "electric-delay"]}}


def test_the_last_rig_is_a_plain_name_kept_from_whatever_rig_was_up(blank):
    got = rigjs(blank, """
      return {
        read: ['clean', 'electric-chorus', 'guitar_vocal', '', null, 7, '../x', '.hidden', 'a b', 'a/b', 'x'.repeat(129)]
          .map((v) => R.deskLastRigRead(v)),
        up: R.deskLastRig('old', arg.up), down: R.deskLastRig('old', arg.down), none: R.deskLastRig(null, arg.down),
        silent: R.deskLastRig('old', {ok: false, status: 0, reason: 'x'}), asking: R.deskLastRig('old', null),
        junk: R.deskLastRig('../x', arg.down), key: R.DESK_LAST_RIG_KEY,
      };""", {"up": health(UP), "down": health()})
    assert got["read"] == ["clean", "electric-chorus", "guitar_vocal"] + [None] * 8
    assert (got["up"], got["down"], got["none"], got["silent"], got["asking"], got["junk"]) == ("clean", "old", None, "old", "old", None)
    assert got["key"] == LAST


def test_a_kept_rig_is_only_a_name_the_agents_config_name_takes(blank):
    """`deskLastRigRead` mirrors the agent's `CONFIG_NAME` (and its "..")
    check for POST /rig/up, so Start never offers a name the agent refuses."""
    from sushi_rig.agent import CONFIG_NAME

    names = ["A.b-c_1", "9lives", "electric_board", "a..b", "-x", "_x", ".x", "a+b", "é", "a b", "a/b", "a\\b",
             "a\n", "", "a:b", "x" * 128, "x" * 129]
    got = rigjs(blank, "return arg.map((v) => R.deskLastRigRead(v));", names)
    agent = [n if CONFIG_NAME.fullmatch(n) and ".." not in n and len(n) <= 128 else None for n in names]
    assert got == agent
    assert got[:3] == names[:3] and got[3:15] == [None] * 12 and got[15] == "x" * 128 and got[16] is None


def test_start_starts_the_rig_kept_at_once_and_with_none_opens_the_rigs_never_a_disabled_choose(blank):
    got = rigjs(blank, """
      const k = (h, o) => R.deskPowerKey(h, o);
      return {
        kept: k(arg.down, {last: 'clean', rigs: arg.rigs}), keptPlay: k(arg.down, {last: 'clean', rigs: arg.rigs, locked: true}),
        unread: k(arg.down, {last: 'clean', rigs: null}), deleted: k(arg.down, {last: 'gone', rigs: arg.rigs}),
        none: k(arg.down, {rigs: arg.rigs}), nonePlay: k(arg.down, {locked: true}),
        pending: k(arg.down, {last: 'clean', pending: {op: 'start', name: 'clean'}}),
        busy: k(arg.busy, {last: 'clean'}),
        asking: k(null, {last: 'clean'}), silent: k({ok: false, status: 0, reason: 'the agent did not answer'}, {last: 'clean'}),
        rule: ['start', 'stop', 'save', 'library'].map((a) => R.playRule(a)),
      };""", {"down": health(), "busy": health(busy="up"), "rigs": RIGS})
    for name in ("kept", "keptPlay", "unread"):
        k = got[name]
        assert (k["op"], k["name"], k["label"], k["tone"], k["held"], k["off"], k["busy"]) == \
            ("start", "clean", "Start", "go", None, None, False), name
        assert k["aria"] == "Start clean" and k["title"].startswith("Start clean, the last rig up in this browser."), k
    # None kept, or one config/rigs/ no longer lists: still "Start", never
    # held or off (observation 44), and a press opens the rigs.
    for name in ("deleted", "none", "nonePlay"):
        k = got[name]
        assert (k["op"], k["label"], k["held"], k["off"], k["busy"], k["tone"]) == ("pick", "Start", None, None, False, None), name
        assert k["title"].endswith("Start opens the rigs, to choose one."), k
    assert got["deleted"]["title"].startswith("gone, the last rig up in this browser, is no longer in config/rigs/")
    assert got["none"]["title"].startswith("No rig has been up in this browser yet")
    assert got["pending"]["busy"] is True and got["pending"]["title"] == "Start clean\nStarting clean…"
    assert got["busy"]["busy"] is True and got["busy"]["title"].endswith("Starting: wait for it to finish.")
    assert (got["asking"]["op"], got["asking"]["off"]["text"]) == (None, "Asking")
    assert (got["silent"]["op"], got["silent"]["off"]["text"]) == (None, "No agent")
    assert "the agent did not answer" in got["silent"]["off"]["title"]
    # Start, Stop and Save are live in Play (PLAY_RULE), as the old lock
    # never refused them: nothing of the plate is held.
    assert got["rule"] == ["live"] * 4


def test_stop_asks_on_its_own_key_and_says_the_rig_only_in_its_title(blank):
    got = rigjs(blank, """
      const up = (o) => R.deskPowerKey(arg.up, o);
      const plain = up({});
      const armed = up({arm: {key: plain.armKey, what: 'sure'}});
      return {
        plain, armed, armedPlay: up({arm: {key: plain.armKey, what: 'sure'}, locked: true}),
        other: up({arm: {key: R.deskArmKey('remove', 'vocal'), what: 'sure'}}),
        stale: up({arm: {key: R.deskArmKey('stop', 'electric-delay'), what: 'sure'}}),
        busyArmed: up({arm: {key: plain.armKey, what: 'sure'}, pending: {op: 'stop', name: 'clean'}}),
        presses: [R.deskArmPress(null, plain.armKey), R.deskArmPress({key: plain.armKey}, plain.armKey)],
        nameless: R.deskPowerKey(arg.nameless, {}),
      };""", {"up": health(UP), "nameless": health({"running": True})})
    plain, armed = got["plain"], got["armed"]
    # Observation 32: "Stop", the name in the title and the key's name only.
    assert (plain["op"], plain["name"], plain["label"], plain["asks"], plain["armed"], plain["tone"]) == \
        ("stop", "clean", "Stop", "sure", False, None)
    assert plain["title"] == "Stop clean: the sound stops, and Undo cannot start it again. Press twice: a first press asks."
    assert plain["aria"] == "Stop clean"
    # #280.7: armed, the key itself asks, and the line says what a second press does.
    assert (armed["label"], armed["armed"], armed["tone"]) == ("Sure?", True, "stop")
    assert armed["tell"] == "Press Stop again to stop clean: the sound stops"
    assert armed["title"] == "Press Stop again to stop clean: the sound stops.\nLeft alone, it is not done."
    assert got["armedPlay"]["armed"] is True and got["armedPlay"]["held"] is None, "asks in Play as in Edit"
    assert got["other"]["armed"] is False and got["stale"]["armed"] is False
    assert got["busyArmed"]["armed"] is False and got["busyArmed"]["busy"] is True
    assert got["presses"] == ["arm", "act"]
    assert (got["nameless"]["label"], got["nameless"]["aria"]) == ("Stop", "Stop the rig")


def test_save_is_lit_only_with_something_to_save_and_offered_unlit(blank):
    got = rigjs(blank, """
      const k = (h, o) => R.deskSaveKey(h, o);
      const two = {items: [{}, {}], partial: false};
      return {
        lit: k(arg.up, {unsaved: two}), litPlay: k(arg.up, {unsaved: two, locked: true}),
        clean: k(arg.up, {unsaved: {items: [], partial: false}}), unread: k(arg.up, {}),
        saving: k(arg.up, {unsaved: two, saving: {name: null}}), busy: k(arg.busy, {unsaved: two}),
        mine: k(arg.up, {unsaved: two, pending: {op: 'switch', name: 'electric-delay'}}),
        mineDown: k(arg.down, {unsaved: two, pending: {op: 'start', name: 'clean'}}),
        down: k(arg.down, {unsaved: two}), v1: k(arg.v1, {unsaved: two}),
      };""", {"up": health(UP), "busy": health(UP, busy="switch"), "down": health(),
              "v1": health({"running": True, "config_name": "old", "rig": None})})
    lit = got["lit"]
    assert (lit["label"], lit["lit"], lit["count"], lit["held"], lit["off"], lit["busy"]) == ("Save", True, 2, None, None, False)
    assert lit["aria"] == "Save to clean, 2 unsaved changes"
    assert lit["title"].startswith("Save 2 unsaved changes into config/rigs/clean.yaml.\n")
    assert got["litPlay"]["lit"] is True and got["litPlay"]["held"] is None, "Save is live in Play"
    for name in ("clean", "unread"):
        k = got[name]
        assert (k["lit"], k["off"], k["busy"], k["held"]) == (False, None, False, None), name
        assert k["title"].startswith("Nothing unsaved seen: Save writes config/rigs/clean.yaml anyway."), k
    for name in ("saving", "busy", "mine"):
        assert got[name]["busy"] is True and got[name]["lit"] is False, name
    # This page's own start, stop or switch, before /health says the agent
    # is busy with it.
    assert got["mine"]["title"] == "Save to clean\nSwitching to electric-delay…"
    assert got["mineDown"]["off"]["text"] == "No rig" and got["mineDown"]["busy"] is False
    assert got["saving"]["title"] == "Save to clean\nSaving clean…"
    assert (got["down"]["off"]["text"], got["down"]["lit"]) == ("No rig", False)
    assert got["v1"]["off"]["text"] == "No file" and "v1 config" in got["v1"]["off"]["title"]


def words(page, op, name, answer):
    return rigjs(page, "return R.deskRefusalWords(arg.op, arg.name, arg.answer);", {"op": op, "name": name, "answer": answer})


def refused(reason, status=409, code=None):
    return {"ok": False, "status": status, "reason": reason, **({"code": code} if code else {})}


def test_a_refused_start_says_what_is_wrong_and_what_to_do_with_the_agents_words_whole(blank):
    real = refusals()
    # The 2 Dec case, the agent's words as its code writes them.
    got = words(blank, "start", "electric-chorus", refused(real["interface"]))
    assert (got["cause"], got["text"]) == ("interface", "Interface not connected · plug it in")
    assert got["title"].startswith("Not started: electric-chorus.\nThe audio interface (Audient iD14) is not connected, "
                                   "or PipeWire does not see it: plug it in, or unplug it and plug it in again, then press Start again.")
    assert got["title"].endswith(f"The agent said:\n{real['interface']}")
    # With `up`'s warnings before it, a line each, as `_with_warnings` puts
    # them; and one-lined, as a switch's refusal is.
    warned = words(blank, "start", "electric-chorus", refused(f"warning: no machine file for this host\n{real['interface']}"))
    assert warned["cause"] == "interface" and "warning: no machine file" in warned["title"]
    switched = words(blank, "switch", "electric-chorus",
                     refused(" ".join(f"not switched to electric-chorus, which would not come up: {real['interface']}".split()),
                             code="rig_problem"))
    assert (switched["cause"], switched["text"]) == ("interface", "Interface not connected · plug it in")
    assert switched["title"].startswith("Not switched: electric-chorus.\n") and "then switch again" in switched["title"]
    # An alias holding a "'" is in double quotes, as Python's repr writes it.
    quoted = words(blank, "start", "kates", refused("kates.yaml cannot be wired on this machine:\n  role 'guitar-in': "
                                                   "no live port with alias \"Kate's iD14:capture_AUX0\" — is the interface "
                                                   "connected, and is this its current name?"))
    assert (quoted["cause"], quoted["text"]) == ("interface", "Interface not connected · plug it in")
    assert "The audio interface (Kate's iD14) is not connected" in quoted["title"]
    # The other refusals a start meets, each in a few words.
    cases = [
        (refused(real["gone"]), "gone", "Rig file gone · choose another"),
        (refused(real["plugins"]), "plugins", "Plugins missing · add them"),
        (refused("not switched to x: 2 plugin(s) …", code="plugins_missing"), "plugins", "Plugins missing · add them"),
        # Supervisor._start's failure, in its words (rig.start_children).
        (refused("Sushi exited during startup — see /run/user/1000/sushi-rig/logs/sushi.log"), "engine",
         "Sushi did not start · see its log"),
        (refused("cannot read the PipeWire graph to wire the rig: pw-dump is not installed, so the live graph cannot be read"),
         "pipewire", "PipeWire not read · run doctor"),
        (refused("x.yaml cannot be wired on this machine:\n  role 'guitar-in' is used as both a source and a sink"),
         "wiring", "Can't be wired · run doctor"),
        (refused("a rig is already running: clean is up.\nRun 'sushi-rig down' first — starting a second rig …"), "running",
         "A rig is up already"),
        (refused("a previous rig's supervisor (12) is gone but its process group still has members: …"), "orphaned",
         "Old rig left · run sushi-rig down"),
        (refused("/run/x/rig.json does not describe a rig this tool started (its ids are missing …"), "state",
         "State file unclear · check it"),
        (refused("something is already listening on 127.0.0.1:51051 — a Sushi is running that this supervisor did not start.\n…"),
         "sushi", "Another Sushi up · stop it"),
        (refused("amp model not found: amp/models/x.nam\n\nModels in amp/models/:\n  y.nam"), "amp", "Amp model missing · fix the rig"),
        (refused("a rig of channels needs the machine file to wire its inputs, and h.yaml could not be read: gone"), "machine",
         "Machine file unread · fix it"),
        (refused("clean.yaml:\n  channel 'x': no such plugin"), "file", "Rig file has errors · fix it"),
        (refused("'up clean' did not finish within 120s, so the agent stopped waiting …", status=504), "timeout",
         "Took too long · try again"),
        (refused("busy: 'switch' is still running", code="busy"), "busy", "Busy · try when it is done"),
        (refused("the agent did not answer (Failed to fetch)", status=0), "no_agent", "No agent · try again"),
        # None of those: the agent's own first words.
        (refused("error: the fake does not know 'up': ask again"), "agent", "Not started · the fake does not know 'up'"),
        (refused(""), "agent", "Not started · no reason given"),
    ]
    for answer, cause, text in cases:
        got = words(blank, "start", "clean", answer)
        assert (got["cause"], got["text"]) == (cause, text), (answer, got)
        assert got["title"].startswith("Not started: clean.\n") and got["title"].endswith(answer["reason"] or "the agent gave no reason")
    assert words(blank, "start", "clean", {"ok": True, "status": 200, "body": {}}) is None


def test_the_page_says_its_own_refusal_in_these_words_and_the_agent_lamp_says_the_same(blank):
    real = refusals()
    got = rigjs(blank, """
      const life = (op, reason) => R.deskLifecycleWords(op, 'clean', {ok: false, status: 409, reason});
      const lamp = (e) => R.deskLampItems(R.deskLamps(arg.h(e), {ok: true, status: 200, body: {}}, arg.ready));
      arg.h = (e) => ({ok: true, status: 200, body: {rig: {running: false}, agent: {last_error: e}}});
      return {
        start: life('start', arg.real), startOther: life('start', 'what?'), stopOther: life('stop', 'what?'),
        switchKnown: life('switch', arg.real), switchOther: life('switch', 'what?'), restartOther: life('restart', 'what?'),
        lampUp: lamp({kind: 'lifecycle', command: ['up', 'electric-chorus'], message: arg.real}),
        lampSwitch: lamp({kind: 'lifecycle', command: ['switch', 'electric-chorus'], message: 'not switched: ' + arg.real}),
        lampOther: lamp({kind: 'lifecycle', command: ['up', 'x'], message: 'Something odd'}),
        lampSwitchOther: lamp({kind: 'lifecycle', command: ['switch', 'x'], message: 'Something odd'}),
        lampLive: lamp({kind: 'live', command: ['POST', '/live/parameter'], message: 'no live port with alias \\'x\\''}),
        lampWord: R.deskLamps(arg.h({kind: 'lifecycle', command: ['up', 'x'], message: arg.real}), null, arg.ready)[0],
      };""", {"real": real["interface"], "ready": {"ok": True, "status": 200, "body": {"state": "idle"}}})
    assert got["start"]["text"] == "Interface not connected · plug it in"
    assert got["startOther"]["text"] == "Not started · what?" and got["stopOther"]["text"] == "Not stopped · what?"
    assert got["switchKnown"]["text"] == "Interface not connected · plug it in"
    # A switch or restart whose cause is not known is said as it was.
    assert got["switchOther"] is None and got["restartOther"] is None
    # The Agent lamp, red for the agent's record of it, says the same words
    # on the line: the line shows whichever it saw last.
    assert [i["title"] for i in got["lampUp"]] == ["Interface not connected · plug it in"]
    assert got["lampUp"][0]["detail"].startswith("Not started: electric-chorus.\nThe audio interface (Audient iD14)")
    assert real["interface"] in got["lampUp"][0]["detail"]
    assert [i["title"] for i in got["lampSwitch"]] == ["Interface not connected · plug it in"]
    # A start whose cause is not known: the agent's first words, as the
    # page's own refusal said them; a switch's, the lamp's own.
    assert [i["title"] for i in got["lampOther"]] == ["Not started · Something odd"]
    assert [i["title"] for i in got["lampSwitchOther"]] == ["Agent: last error"]
    assert [i["title"] for i in got["lampLive"]] == ["Engine: last error"]
    # The lamp itself is as it was: red, "last error".
    assert (got["lampWord"]["state"], got["lampWord"]["word"]) == ("bad", "last error")


def test_with_a_rig_up_the_lamp_gives_no_start_advice_and_keeps_what_else_the_agent_said(blank):
    """A start refused before is over once a rig is up (started from the CLI,
    say): its "plug it in" is no longer what to do, so the Agent lamp's item
    on the line is the lamp's own. A refused stop's rig is still up, and so
    is its advice. The agent's `also` stays in the item's title either way."""
    real = refusals()
    got = rigjs(blank, """
      const items = (rig, e) => R.deskLampItems(R.deskLamps({ok: true, status: 200, body: {rig, agent: {last_error: e}}},
        {ok: true, status: 200, body: {}}, arg.ready));
      const up = {running: true, config_name: 'electric_board'};
      const e = (command) => ({kind: 'lifecycle', command, message: arg.real, also: ['the rig then: electric_board']});
      return {
        upStart: items(up, e(['up', 'electric-chorus'])), upSwitch: items(up, e(['switch', 'electric-chorus'])),
        upRestart: items(up, e(['restart'])), upStop: items(up, e(['down'])),
        downStart: items({running: false}, e(['up', 'electric-chorus'])),
        words: R.deskLastErrorWords(e(['up', 'electric-chorus']), up),
      };""", {"real": real["interface"], "ready": {"ok": True, "status": 200, "body": {"state": "idle"}}})
    for name in ("upStart", "upSwitch", "upRestart"):
        assert [i["title"] for i in got[name]] == ["Agent: last error"], name
        assert "plug it in" not in got[name][0]["detail"] and "the rig then: electric_board" in got[name][0]["detail"]
    assert got["words"] is None
    assert [i["title"] for i in got["upStop"]] == ["Interface not connected · plug it in"]
    assert [i["title"] for i in got["downStart"]] == ["Interface not connected · plug it in"]
    for name in ("upStop", "downStart"):
        assert got[name][0]["detail"].endswith(f"{real['interface']}\nthe rig then: electric_board"), name


def test_a_channel_panel_keeps_the_plates_arm_whatever_the_names(blank):
    """`deskArmKept` judges only its own channel's arms. Stop's key is
    "stop\\0<rig>", so a rig named as one of its channels (rig guitar,
    channel guitar, its panel open) once let Stop go the moment it armed."""
    got = rigjs(blank, """
      const stop = {key: R.deskArmKey('stop', 'guitar'), what: 'sure', panel: 'plate'};
      const lib = {key: R.deskArmKey('switch', 'guitar'), what: 'sure', panel: 'library', tab: 'rigs'};
      const remove = {key: R.deskArmKey('remove', 'guitar'), what: 'sure'};
      const keys = {remove: {armed: false}, stop: {armed: false}, switch: {armed: false}};
      return {
        stop: R.deskArmKept(stop, keys, 'guitar'), lib: R.deskArmKept(lib, keys, 'guitar'),
        removeLet: R.deskArmKept(remove, keys, 'guitar'), removeKept: R.deskArmKept(remove, {remove: {armed: true}}, 'guitar'),
        other: R.deskArmKept(remove, keys, 'vocal'),
      };""")
    assert got["stop"]["panel"] == "plate" and got["lib"]["panel"] == "library"
    assert got["removeLet"] is None and got["removeKept"]["what"] == "sure" and got["other"]["what"] == "sure"


def test_stops_second_press_stops_only_the_rig_it_was_armed_for(blank):
    got = rigjs(blank, """
      const rig = (body) => ({ok: true, status: 200, body});
      return {
        same: R.deskStopRecheck('electric_board', rig({running: true, config_name: 'electric_board'})),
        nameless: R.deskStopRecheck(null, rig({running: true})),
        switched: R.deskStopRecheck('electric_board', rig({running: true, config_name: 'electric-delay'})),
        stopped: R.deskStopRecheck('electric_board', rig({running: false})),
        silent: R.deskStopRecheck('electric_board', {ok: false, status: 0, reason: 'Failed to fetch'}),
      };""")
    assert got["same"] is None and got["nameless"] is None
    assert got["switched"]["text"] == "Rig changed · not stopped"
    assert got["switched"]["title"].startswith("Not stopped: electric-delay is up now, not electric_board, which Stop was armed for.")
    assert got["stopped"]["text"] == "Already stopped"
    assert got["silent"]["text"] == "No agent · try again" and "Failed to fetch" in got["silent"]["title"]


# --------------------------------------------------------------------------- #
# The screen
# --------------------------------------------------------------------------- #

def down_page(browser, s, last=None, unlocked=False, storage=True, scale=1):
    """`#desk` over `s` with no rig up, `last` kept in this browser as the
    last rig up (or nothing kept), and Stop's arm and Edit's first press
    held long. `storage=False`: localStorage refuses, as a private window's
    can (every read and write throws)."""
    page = Page(browser, s.url + "/#desk", width=1280, height=800) if scale == 1 else ScaledPage(browser, s.url + "/#desk", scale)
    p = page.page
    p.add_init_script(f"window.SUSHI_TEST_UNLOCK_MS = {LONG_ARM_MS};")
    p.add_init_script(f"window.SUSHI_TEST_ARM_MS = {LONG_ARM_MS};")
    p.evaluate("() => localStorage.setItem('sushi-rig.visualiser', JSON.stringify({ on: false }))")
    p.evaluate(f"() => localStorage.setItem('sushi-rig.locked', '{'off' if unlocked else 'on'}')")
    if last is None:
        p.evaluate(f"() => localStorage.removeItem('{LAST}')")
    else:
        p.evaluate(f"() => localStorage.setItem('{LAST}', '{last}')")
    if not storage:
        p.add_init_script("""Object.defineProperty(window, 'localStorage', { configurable: true,
          get() { throw new DOMException('storage refused (test)', 'SecurityError'); } });""")
    p.reload()
    expect(p.locator(".desk-rig-word")).to_have_text("Off")
    return page


class ScaledPage(Page):
    """A Page at 1280x800 drawn at twice the pixels, for the screenshots."""

    def __init__(self, browser, url, scale=2):
        self.page = browser.new_page(viewport={"width": 1280, "height": 800}, device_scale_factor=scale)
        self.errors = []
        self.page.on("pageerror", lambda error: self.errors.append(str(error)))
        self.page.goto(url)


def record_ready(p):
    """GET /record answered as a recorder ready, as `recorder_ready` does,
    for a page with no rig up yet: the stand-in's run, once started, is an
    old one to the recorder, and its red Record lamp would be newest on the
    line. Unrouted (`unroute_all`, waiting) before the page closes."""
    p.route("**/record", lambda route: route.fulfill(json={"ok": True, "state": "idle", "stems": []})
            if route.request.method == "GET" else route.continue_())


def power(p):
    return p.locator(".desk-power")


def save_key(p):
    return p.locator(".desk-save")


def line(p):
    return p.locator(".desk-msg-text")


def stored(p):
    return p.evaluate(f"() => {{ try {{ return localStorage.getItem('{LAST}'); }} catch {{ return 'refused'; }} }}")


def test_the_plates_two_keys_are_where_the_frame_kept_them_a_thumb_high(browser):
    with Served() as s:
        page = desk_page(browser, s)
        p = page.page
        boxes = p.evaluate("""() => ['.desk-power', '.desk-rig-well', '.desk-save', '.desk-rig']
          .map((q) => { const b = document.querySelector(q).getBoundingClientRect(); return [b.x, b.y, b.width, b.height]; })""")
        key, well, save, plate = boxes
        assert (key[2], key[3]) == (84, 64) and (save[2], save[3]) == (72, 64), "the mock-up's widths, the plate's row high"
        assert key[0] < well[0] < save[0] and key[1] == well[1] == save[1]
        assert save[0] + save[2] <= plate[0] + plate[2] - 12
        expect(power(p)).to_have_text("Stop")
        expect(save_key(p)).to_have_text("Save")
        # The rig's Stop and the take's Stop (observation 33): one word
        # each, told apart by their titles; only the rig's asks.
        expect(power(p)).to_have_attribute("title", re.compile(r"^Stop electric_board: the sound stops"))
        expect(p.locator(".desk-rec")).not_to_have_attribute("title", re.compile("the sound stops"))
        page.close()


def test_start_stop_and_save_make_the_old_pages_calls(browser):
    """Each on a fresh stand-in from the desk: the POSTs the rack's rig box
    made, in the same order, with the same bodies, and the stand-in's
    lifecycle asked the same (`expected`, as the rack's half of this test
    found them before the switch)."""
    def desk_start(p, s):
        expect(power(p)).to_have_class(GO)
        power(p).click()

    def desk_stop(p, s):
        power(p).click()
        expect(power(p)).to_have_text("Sure?")
        power(p).click()

    def desk_save(p, s):
        save_key(p).click()

    def run(how, act):
        up = how != "start"
        s = Served(lifecycle=UiLifecycle(up="electric_board" if up else None), save=how == "save")
        with s:
            if up:
                page = desk_page(browser, s)
            else:
                page = down_page(browser, s, last="electric_board")
            p = page.page
            sent = posts(p, "/rig/")
            act(p, s)
            if how == "save":
                until(lambda: any(path == "rig/save" for path, _ in sent))
                expect(p.locator(".desk-msg-text")).to_contain_text("Saved electric_board")
            else:
                until(lambda: len(s.lifecycle.calls) == 1)
            settled(p)
            page.close()
            return [x for x in sent if x[0] in ("rig/up", "rig/down", "rig/save")], s.lifecycle.calls

    expected = {
        "start": ([("rig/up", {"config_name": "electric_board", "rig": True})], [["up", "electric_board"]]),
        "stop": ([("rig/down", {})], [["down"]]),
        "save": ([("rig/save", {})], []),
    }
    for how, desk_act in (("start", desk_start), ("stop", desk_stop), ("save", desk_save)):
        desk = run(how, desk_act)
        assert desk == expected[how], (how, desk)


def test_stop_arms_in_place_and_lets_go_by_time_escape_the_focus_and_the_screen(browser):
    with Served() as s:
        page = desk_page(browser, s)
        p = page.page
        sent = posts(p, "/rig/down")
        stop = power(p)
        box = stop.bounding_box()

        def arm():
            stop.click()
            expect(stop).to_have_text("Sure?")
            expect(stop).to_have_class(ARMED)
            expect(line(p)).to_have_text("Press Stop again to stop electric_board: the sound stops")
            assert stop.bounding_box() == box, "armed, it moves nothing"

        def let_go():
            expect(stop).to_have_text("Stop")
            expect(stop).not_to_have_class(ARMED)
            expect(line(p)).not_to_have_text(re.compile("Press Stop again"))

        # Escape lets it go, and nothing is sent.
        arm()
        expect(stop).to_have_attribute("aria-label", "Sure? Stop electric_board")
        p.keyboard.press("Escape")
        let_go()
        # The focus leaving it.
        arm()
        save_key(p).focus()
        let_go()
        # Another key's arm in its place: the rig's name opens the rigs,
        # which lets it go too.
        arm()
        p.locator('[data-opener="rig"]').click()
        expect(p.locator("#desk-panel")).to_be_visible()
        let_go()
        p.keyboard.press("Escape")
        # Left alone: let go after the arm's eight seconds (CONFIRM_MS).
        arm()
        expect(stop).to_have_text("Stop", timeout=12000)
        let_go()
        settled(p)
        assert sent == [] and s.lifecycle.calls == []
        # And the second press stops, through the old page's call.
        arm()
        stop.click()
        until(lambda: s.lifecycle.calls == [["down"]])
        expect(stop).to_have_text("Start")
        expect(stop).to_have_class(GO)
        expect(line(p)).to_have_text("Stopped")
        assert [x[1] for x in sent] == [{}]
        page.close()


def test_stops_arm_left_alone_is_let_go_by_its_own_time(browser):
    """`SUSHI_TEST_ARM_MS` can only lengthen the arm, so here, unset, the
    page's own eight seconds are what let it go: still armed at four."""
    with Served() as s:
        page = desk_page(browser, s)
        p = page.page
        power(p).click()
        expect(power(p)).to_have_text("Sure?")
        armed_at = p.evaluate("() => performance.now()")
        expect(power(p)).to_have_text("Stop", timeout=12000)
        gone_at = p.evaluate("() => performance.now()")
        assert gone_at - armed_at > 7000, gone_at - armed_at
        assert s.lifecycle.calls == []
        page.close()


def test_the_last_rig_is_kept_in_this_browser_and_start_is_one_press(browser):
    with Served(lifecycle=UiLifecycle(up=None)) as s:
        # Nothing kept: Start, unlit, opens the Rigs tab and sends nothing.
        page = down_page(browser, s)
        p = page.page
        record_ready(p)
        sent = posts(p, "/rig/")
        start = power(p)
        expect(start).to_have_text("Start")
        expect(start).not_to_have_class(GO)
        expect(start).not_to_have_attribute("aria-disabled", "true")
        expect(start).to_have_attribute("aria-label", "Choose a rig to start")
        expect(start).to_have_attribute("title", "No rig has been up in this browser yet: Start opens the rigs, to choose one.")
        start.click()
        expect(p.locator("#desk-panel")).to_be_visible()
        expect(p.locator('.desk-panel-tab[data-tab="rigs"]')).to_have_attribute("aria-selected", "true")
        expect(p.locator('.desk-panel-tab[data-tab="rigs"]')).to_be_focused()
        # Pressed again with the tab shown, it stays, the focus on its tab.
        start.click()
        expect(p.locator("#desk-panel")).to_be_visible()
        # Escape: closed, the focus back on Start.
        p.keyboard.press("Escape")
        expect(p.locator("#desk-panel")).to_be_hidden()
        expect(start).to_be_focused()
        settled(p)
        assert sent == [] and stored(p) is None
        # A rig started from the Rigs tab is kept.
        start.click()
        p.locator('#desk-panel .desk-lib-item', has_text="electric-delay").locator('[data-key^="r:go:"]').click()
        until(lambda: s.lifecycle.calls == [["up", "electric-delay"]])
        expect(start).to_have_text("Stop")
        until(lambda: stored(p) == "electric-delay")
        p.keyboard.press("Escape")
        # Stopped: Start is the rig kept, lit, its name on the plate and in
        # Start's title; and kept across a reload.
        start.click()
        start.click()
        until(lambda: s.lifecycle.calls[-1] == ["down"])
        expect(start).to_have_text("Start")
        expect(start).to_have_class(GO)
        expect(start).to_have_attribute("title", re.compile(r"^Start electric-delay, the last rig up in this browser\."))
        p.reload()
        expect(p.locator(".desk-rig-word")).to_have_text("Off")
        expect(p.locator(".desk-rig-name")).to_have_text("electric-delay")
        expect(start).to_have_class(GO)
        start.click()
        until(lambda: s.lifecycle.calls[-1] == ["up", "electric-delay"])
        expect(p.locator(".desk-rig-word")).to_have_text(re.compile(r"^Up"))
        expect(line(p)).to_have_text("Started electric-delay")
        assert [x for x in sent if x[0] == "rig/up"] == [("rig/up", {"config_name": "electric-delay", "rig": True})] * 2
        # A rig started elsewhere (a pedal, another page) is kept too.
        agent_client.ask(s.url, "POST", "/rig/down", {})
        agent_client.ask(s.url, "POST", "/rig/up", {"config_name": "electric-clean", "rig": True})
        until(lambda: stored(p) == "electric-clean")
        p.unroute_all(behavior="wait")
        page.close()


def test_a_rig_kept_that_config_rigs_no_longer_lists_opens_the_rigs(browser):
    with Served(lifecycle=UiLifecycle(up=None)) as s:
        page = down_page(browser, s, last="deleted-since")
        p = page.page
        start = power(p)
        expect(start).to_have_attribute("title", re.compile(r"^deleted-since, the last rig up in this browser, is no longer"))
        expect(start).not_to_have_class(GO)
        start.click()
        expect(p.locator('.desk-panel-tab[data-tab="rigs"]')).to_have_attribute("aria-selected", "true")
        settled(p)
        assert s.lifecycle.calls == []
        page.close()


def test_with_storage_refusing_the_rig_is_kept_for_the_pages_life_only(browser):
    with Served(lifecycle=UiLifecycle(up=None)) as s:
        page = down_page(browser, s, last="electric_board", storage=False)
        p = page.page
        assert stored(p) == "refused"
        start = power(p)
        # Nothing could be read: Start opens the rigs.
        expect(start).to_have_attribute("aria-label", "Choose a rig to start")
        start.click()
        p.locator('#desk-panel .desk-lib-item', has_text="electric_board").locator('[data-key^="r:go:"]').click()
        until(lambda: s.lifecycle.calls == [["up", "electric_board"]])
        p.keyboard.press("Escape")
        expect(start).to_have_text("Stop")
        start.click()
        start.click()
        until(lambda: s.lifecycle.calls[-1] == ["down"])
        # Kept in the page, though not in the browser: one press.
        expect(start).to_have_class(GO)
        start.click()
        until(lambda: s.lifecycle.calls[-1] == ["up", "electric_board"])
        expect(start).to_have_text("Stop")
        agent_client.ask(s.url, "POST", "/rig/down", {})
        # A reload forgets it.
        p.reload()
        expect(p.locator(".desk-rig-word")).to_have_text("Off")
        expect(start).to_have_attribute("aria-label", "Choose a rig to start")
        page.close()


def test_save_is_lit_with_something_to_save_and_writes_the_file(browser):
    with Served(save=True) as s:
        page = desk_page(browser, s)
        p = page.page
        sent = posts(p, "/rig/save")
        save = save_key(p)
        # Nothing unsaved: unlit, still offered.
        expect(save).not_to_have_class(LIT)
        expect(save).not_to_have_attribute("aria-disabled", "true")
        expect(save).to_have_attribute("title", re.compile(r"^Nothing unsaved seen: Save writes config/rigs/electric_board\.yaml"))
        # A dial changed: lit, the count in its name.
        agent_client.ask(s.url, "POST", "/live/parameter", {"processor": "overdrive", "parameter": "Drive", "value": 0.25})
        expect(save).to_have_class(LIT)
        expect(save).to_have_attribute("aria-label", "Save to electric_board, 1 unsaved change")
        save.click()
        expect(line(p)).to_have_text("Saved electric_board")
        expect(save).not_to_have_class(LIT)
        assert sent == [("rig/save", {})]
        # Unlit and pressed: it saves all the same, as the old Save does;
        # its answer in and drawn before the rig goes.
        with p.expect_response(lambda r: r.url.endswith("/rig/save")) as answered:
            save.click()
        assert answered.value.status == 200 and len(sent) == 2
        expect(save).not_to_have_attribute("aria-disabled", "true")
        # No rig: off, in place, a press says why and sends nothing.
        agent_client.ask(s.url, "POST", "/rig/down", {})
        expect(save).to_have_attribute("aria-disabled", "true")
        expect(save).to_have_attribute("title", "Save\nNo rig is running to save.")
        press_held(p, save)
        expect(line(p)).to_have_text("No rig")
        settled(p)
        assert len(sent) == 2
        page.close()


@pytest.mark.parametrize("cause", ["interface", "gone", "plugins", "engine", "unknown"])
def test_a_refused_start_says_what_to_do_through_the_agents_own_answer(browser, cause):
    real = refusals()
    reason = {**real, "engine": "Sushi exited during startup — see /run/user/1000/sushi-rig/logs/sushi.log",
              "unknown": "the rig would not come up: no reason the page knows"}[cause]
    text = {"interface": "Interface not connected · plug it in", "gone": "Rig file gone · choose another",
            "plugins": "Plugins missing · add them", "engine": "Sushi did not start · see its log",
            "unknown": "Not started · the rig would not come up"}[cause]
    life = Refusing()
    life.refused = reason
    with Served(lifecycle=life) as s:
        page = down_page(browser, s, last="electric-chorus")
        p = page.page
        record_ready(p)
        # The agent's record of the refusal held back from the page's polls
        # at first, so that the line has only the page's own item on it.
        held = {"on": True}

        def health_without_its_record(route):
            answer = route.fetch()
            body = answer.json()
            if held["on"]:
                body["agent"]["last_error"] = None
            route.fulfill(response=answer, json=body)

        p.route("**/health", health_without_its_record)
        with p.expect_response(lambda r: r.url.endswith("/rig/up")) as answered:
            power(p).click()
        until(lambda: life.calls == [["up", "electric-chorus"]])
        # The page's own item: its words, the lamp still green.
        expect(line(p)).to_have_text(text)
        settled(p)
        expect(lamp(p, "agent")).to_have_attribute("data-state", "ok")
        # What the agent answered: 409, its reason the supervisor's words, no code.
        status, body = answered.value.status, answered.value.json()
        assert status == 409 and body["reason"] == reason and "code" not in body
        title = p.locator(".desk-msg").get_attribute("title")
        assert title.startswith(f"{text}\nNot started: electric-chorus.\n") and title.endswith(reason), title
        # The agent's record of it, as /health gives it, makes the lamp's
        # own item: the same words, and the agent's record whole.
        _, now = agent_client.ask(s.url, "GET", "/health")
        record = now["agent"]["last_error"]
        assert record["kind"] == "lifecycle" and record["command"][0] == "up" and record["message"].endswith(reason)
        item = rigjs(p, "return R.deskLampItems(R.deskLamps({ok: true, status: 200, body: arg}, null, null));", now)
        assert [i["title"] for i in item] == [text] and item[0]["id"].startswith("lamp:agent:")
        assert item[0]["detail"].startswith("Not started: electric-chorus.\n") and item[0]["detail"].endswith(record["message"])
        # Let through: the lamp lights, and the line, its item now newest,
        # says the same words.
        held["on"] = False
        expect(lamp(p, "agent")).to_have_attribute("data-state", "bad")
        settled(p)
        expect(line(p)).to_have_text(text)
        title = p.locator(".desk-msg").get_attribute("title")
        assert title == f"{text}\n{item[0]['detail']}", title
        expect(p.locator(".desk-rig-word")).to_have_text("Off")
        expect(power(p)).to_have_text("Start")
        if cause == "interface":
            assert "Audient iD14:capture_AUX0" in p.locator(".desk-msg").get_attribute("title")
            # Plugged in again: the same press starts it, and the lamp clears.
            life.refused = None
            power(p).click()
            until(lambda: life.calls[-1] == ["up", "electric-chorus"] and len(life.calls) == 2)
            expect(p.locator(".desk-rig-word")).to_have_text(re.compile(r"^Up"))
            expect(lamp(p, "agent")).to_have_attribute("data-state", "ok")
            expect(line(p)).to_have_text("Started electric-chorus")
        p.unroute_all(behavior="wait")
        page.close()


def test_a_start_refused_as_busy_says_so_through_the_agents_real_refusal(browser):
    """The agent's lock held, as by a command from elsewhere that /health
    has not yet said: the real `_refuse_while_busy` answers 409 `busy`."""
    with Served(lifecycle=UiLifecycle(up=None)) as s:
        page = down_page(browser, s, last="electric_board")
        p = page.page
        on_loop(s, s.agent._lock.acquire())
        try:
            power(p).click()
            expect(line(p)).to_have_text("Busy · try when it is done")
            assert s.lifecycle.calls == []
        finally:
            async def release():
                s.agent._lock.release()
            on_loop(s, release())
        page.close()


def test_play_holds_none_of_the_plate_and_stop_still_asks(browser):
    """Start, Stop and Save are live in Play (PLAY_RULE; the old lock never had
    them), Stop asking there as in Edit; song changes stay one press."""
    with Served(save=True) as s:
        page = desk_page(browser, s)
        p = page.page
        expect(p.locator(".desk-play")).to_have_class(LIT)
        for key in (power(p), save_key(p)):
            expect(key).not_to_have_class(HELD)
            expect(key).not_to_have_attribute("aria-disabled", "true")
        agent_client.ask(s.url, "POST", "/live/parameter", {"processor": "overdrive", "parameter": "Drive", "value": 0.25})
        expect(save_key(p)).to_have_class(LIT)
        save_key(p).click()
        expect(line(p)).to_have_text("Saved electric_board")
        power(p).click()
        expect(power(p)).to_have_text("Sure?")
        assert s.lifecycle.calls == []
        power(p).click()
        until(lambda: s.lifecycle.calls == [["down"]])
        expect(power(p)).to_have_class(GO)
        power(p).click()
        until(lambda: s.lifecycle.calls[-1] == ["up", "electric_board"])
        expect(power(p)).to_have_text("Stop")
        expect(p.locator(".desk-play")).to_have_class(LIT)
        assert rigjs(p, "return R.playRule('song');") == "live" and rigjs(p, "return R.playRule('next');") == "live"
        page.close()


def test_stops_second_press_stops_nothing_where_the_rig_was_switched_since_the_page_last_looked(browser):
    """A pedal switches the rig between Stop's two presses, before the page's
    next poll: POST /rig/down names no rig, so it would stop the other. The
    press asks the agent which rig is up (GET /rig) first. The page's polls
    are held at the rig armed for, so the arm stands until the press."""
    with Served() as s:
        page = desk_page(browser, s)
        p = page.page
        recorder_ready(p)
        sent = posts(p, "/rig/down")
        _, before = agent_client.ask(s.url, "GET", "/health")

        def as_before(route):
            answer = route.fetch()
            body = answer.json()
            body["rig"] = before["rig"]
            route.fulfill(response=answer, json=body)

        p.route("**/health", as_before)
        stop = power(p)
        stop.click()
        expect(stop).to_have_text("Sure?")
        s.lifecycle.rig = "electric-delay"  # a pedal's switch, as the agent sees it
        settled(p)
        settled(p)
        expect(stop).to_have_text("Sure?")
        stop.click()
        expect(line(p)).to_have_text("Rig changed · not stopped")
        expect(p.locator(".desk-msg")).to_have_attribute(
            "title", re.compile(r"Not stopped: electric-delay is up now, not electric_board, which Stop was armed for\."))
        expect(stop).to_have_text("Stop")
        settled(p)
        assert sent == [] and s.lifecycle.calls == []
        # The page sees the switch: two presses stop the rig up now.
        p.unroute("**/health")
        expect(stop).to_have_attribute("title", re.compile(r"^Stop electric-delay: "))
        stop.click()
        expect(stop).to_have_text("Sure?")
        stop.click()
        until(lambda: s.lifecycle.calls == [["down"]])
        expect(line(p)).to_have_text("Stopped")
        assert [x[1] for x in sent] == [{}]
        p.unroute_all(behavior="wait")
        page.close()


def test_stops_arm_lets_go_when_the_rig_stops_or_switches_elsewhere(browser):
    """`renderDesk` keeps a plate arm only while Stop draws armed: a rig
    stopped or switched by a pedal, another page or the CLI lets it go."""
    for how in ("stopped", "switched"):
        with Served() as s:
            page = desk_page(browser, s)
            p = page.page
            recorder_ready(p)
            stop = power(p)
            stop.click()
            expect(stop).to_have_text("Sure?")
            expect(line(p)).to_have_text(re.compile("^Press Stop again"))
            if how == "stopped":
                agent_client.ask(s.url, "POST", "/rig/down", {})
                expect(stop).to_have_text("Start")
            else:
                s.lifecycle.rig = "electric-delay"
                expect(stop).to_have_attribute("title", re.compile(r"^Stop electric-delay: "))
                expect(stop).to_have_text("Stop")
            expect(stop).not_to_have_class(ARMED)
            expect(line(p)).not_to_have_text(re.compile("Press Stop again"))
            assert p.evaluate("() => document.querySelectorAll('.armed').length") == 0
            # And a press now is a first press again: it asks, it does not stop.
            calls = list(s.lifecycle.calls)
            if how == "switched":
                stop.click()
                expect(stop).to_have_text("Sure?")
                settled(p)
                assert s.lifecycle.calls == calls
            p.unroute_all(behavior="wait")
            page.close()


def test_another_keys_question_lets_stop_go_and_a_channel_named_as_the_rig_keeps_it(browser):
    """One question at a time: Remove armed on a channel's panel lets Stop
    go. And a channel named as the rig (its panel open) keeps Stop's arm,
    which `deskArmKept` once took for the channel's own."""
    with Served(save=True) as s:
        page = desk_page(browser, s, unlocked=True)
        p = page.page
        p.add_init_script(f"window.SUSHI_TEST_ARM_MS = {LONG_ARM_MS};")
        p.reload()
        expect(p.locator(".desk-rig-word")).to_have_text(re.compile(r"^Up "))
        opened(p, "vocal")
        stop = power(p)
        stop.click()
        expect(stop).to_have_text("Sure?")
        remove = chan_key(p, "remove")
        remove.click()
        expect(remove).to_have_text("Sure?")
        expect(stop).to_have_text("Stop")
        expect(stop).not_to_have_class(ARMED)
        expect(line(p)).to_have_text("Press Remove again to remove vocal and its chain")
        # And back: Stop's question lets Remove's go.
        stop.click()
        expect(stop).to_have_text("Sure?")
        expect(remove).to_have_text("Remove")
        expect(line(p)).to_have_text(re.compile("^Press Stop again"))
        settled(p)
        assert s.lifecycle.calls == []
        page.close()
    # A rig named as one of its channels: the stand-in's vocal, up as "vocal".
    with Served(lifecycle=UiLifecycle(up="vocal")) as s:
        page = desk_page(browser, s, unlocked=True)
        p = page.page
        p.add_init_script(f"window.SUSHI_TEST_ARM_MS = {LONG_ARM_MS};")
        p.reload()
        expect(p.locator(".desk-rig-word")).to_have_text(re.compile(r"^Up "))
        opened(p, "vocal")
        stop = power(p)
        stop.click()
        expect(stop).to_have_text("Sure?")
        settled(p)
        settled(p)
        expect(stop).to_have_text("Sure?")
        expect(stop).to_have_class(ARMED)
        expect(line(p)).to_have_text("Press Stop again to stop vocal: the sound stops")
        stop.click()
        until(lambda: s.lifecycle.calls == [["down"]])
        page.close()


def test_a_rig_another_tab_saw_up_is_the_one_start_starts_here(browser):
    """The last rig is kept per browser: another tab's (its `noteLastRig`
    writing the key) is this tab's too, at once, through the `storage`
    event, as dismissed problems are. A value no rig could have is not, and
    a key cleared there leaves this tab's."""
    with Served(lifecycle=UiLifecycle(up=None)) as s:
        context = browser.new_context(viewport={"width": 1280, "height": 800})
        errors = []
        p = context.new_page()
        p.on("pageerror", lambda e: errors.append(str(e)))
        p.goto(s.url + "/#desk")
        p.evaluate("() => localStorage.setItem('sushi-rig.visualiser', JSON.stringify({ on: false }))")
        p.evaluate(f"() => localStorage.setItem('{LAST}', 'electric_board')")
        p.reload()
        start = power(p)
        expect(start).to_have_attribute("title", re.compile(r"^Start electric_board, "))
        other = context.new_page()
        other.goto(s.url + "/profiles")
        other.evaluate(f"() => localStorage.setItem('{LAST}', 'electric-delay')")
        expect(start).to_have_attribute("title", re.compile(r"^Start electric-delay, "))
        expect(p.locator(".desk-rig-name")).to_have_text("electric-delay")
        other.evaluate(f"() => localStorage.setItem('{LAST}', '../nope')")
        other.evaluate(f"() => localStorage.removeItem('{LAST}')")
        other.evaluate("() => localStorage.setItem('sushi-rig.visualiser', JSON.stringify({ on: false }))")
        settled(p)
        expect(start).to_have_attribute("title", re.compile(r"^Start electric-delay, "))
        start.click()
        until(lambda: s.lifecycle.calls == [["up", "electric-delay"]])
        context.close()
        assert errors == []


def test_start_opens_the_rigs_and_takes_them_over_from_the_rigs_name(browser):
    """With nothing kept, Start controls the panel (`aria-controls`,
    `aria-expanded`); pressed while the rig's name has the Rigs tab open,
    Escape comes back to Start, the key pressed last."""
    with Served(lifecycle=UiLifecycle(up=None)) as s:
        page = down_page(browser, s)
        p = page.page
        start = power(p)
        expect(start).to_have_attribute("aria-controls", "desk-panel")
        expect(start).to_have_attribute("aria-expanded", "false")
        p.locator('[data-opener="rig"]').click()
        expect(p.locator('.desk-panel-tab[data-tab="rigs"]')).to_have_attribute("aria-selected", "true")
        expect(start).to_have_attribute("aria-expanded", "true")
        start.click()
        expect(p.locator('.desk-panel-tab[data-tab="rigs"]')).to_be_focused()
        p.keyboard.press("Escape")
        expect(p.locator("#desk-panel")).to_be_hidden()
        expect(start).to_be_focused()
        expect(start).to_have_attribute("aria-expanded", "false")
        page.close()
    with Served() as s:
        page = desk_page(browser, s)
        expect(power(page.page)).not_to_have_attribute("aria-expanded", re.compile("."))
        expect(power(page.page)).not_to_have_attribute("aria-controls", re.compile("."))
        page.close()


# --------------------------------------------------------------------------- #
# Nothing moves
# --------------------------------------------------------------------------- #

PLATE = {**DESK, "Start or Stop": ".desk-power", "Save": ".desk-save"}


@pytest.mark.usefixtures("desk_skin")
def test_nothing_moves_through_stop_armed_save_lit_no_rig_a_refused_start_and_play(browser):
    life = Refusing()
    life.rig = "electric_board"
    with Served(lifecycle=life, save=True) as s:
        page = desk_page(browser, s, unlock_ms=LONG_ARM_MS)
        p = page.page
        p.add_init_script(f"window.SUSHI_TEST_ARM_MS = {LONG_ARM_MS};")
        p.reload()
        expect(p.locator(".desk-rig-word")).to_have_text(re.compile(r"^Up "))

        def stop_armed():
            def enter(p):
                power(p).click()
                expect(power(p)).to_have_text("Sure?")

            def leave(p):
                expect(power(p)).to_have_text("Sure?", timeout=100)
                p.keyboard.press("Escape")
                expect(power(p)).to_have_text("Stop")
            return {"Stop armed": (enter, leave)}

        def save_lit():
            def enter(p):
                agent_client.ask(s.url, "POST", "/live/parameter", {"processor": "overdrive", "parameter": "Drive", "value": 0.2})
                expect(save_key(p)).to_have_class(LIT)

            def leave(p):
                agent_client.ask(s.url, "POST", "/rig/save", {})
                expect(save_key(p)).not_to_have_class(LIT)
            return {"Save lit": (enter, leave)}

        def no_rig():
            def enter(p):
                agent_client.ask(s.url, "POST", "/rig/down", {})
                expect(power(p)).to_have_class(GO)
                expect(save_key(p)).to_have_attribute("aria-disabled", "true")

            def leave(p):
                agent_client.ask(s.url, "POST", "/rig/up", {"config_name": "electric_board", "rig": True})
                expect(power(p)).to_have_text("Stop")
            return {"no rig, one kept": (enter, leave)}

        def refused_start():
            def enter(p):
                agent_client.ask(s.url, "POST", "/rig/down", {})
                expect(power(p)).to_have_class(GO)
                life.refused = refusals()["interface"]
                power(p).click()
                expect(line(p)).to_have_text("Interface not connected · plug it in")
                expect(lamp(p, "agent")).to_have_attribute("data-state", "bad")

            def leave(p):
                life.refused = None
                agent_client.ask(s.url, "POST", "/rig/up", {"config_name": "electric_board", "rig": True})
                expect(power(p)).to_have_text("Stop")
                expect(lamp(p, "agent")).to_have_attribute("data-state", "ok")
            return {"a refused start": (enter, leave)}

        states = {**stop_armed(), **save_lit(), **no_rig(), **refused_start(), **modes()}
        hold = assert_holds(p, PLATE, states)
        assert hold.never_seen == [] and set(hold.seen) == {*states, *(f"after {name}" for name in states)}
        page.close()


def test_stop_and_the_rigs_switch_wait_while_this_pages_undo_runs_and_send_nothing(browser, monkeypatch):
    """#393: while this page's Undo is in flight the agent refuses a
    lifecycle command (409 `busy`), so the Rig plate's Stop and the Rigs
    tab's Switch wait as they do for another page's command: held, why in
    their titles, a press sending nothing and arming nothing. /health is
    held as it was before the Undo (the page between two polls). Once the
    Undo has answered, both are live again."""
    from test_ui_desk_back import undo_held, undoable_setlist_step
    from test_ui_desk_left import setlist_served
    from test_ui_desk_library import key as lib_key
    from test_ui_desk_library import open_tab
    from test_ui_desk_left import left_page
    from test_ui_song_band import freeze_health

    s = setlist_served()
    try:
        undoable_setlist_step(s)
        running = s.save.state["config_name"]
        status, answer = agent_client.ask(s.url, "GET", "/rigs")
        other = next(r for r in answer["rigs"] if r != running)
        page = left_page(browser, s, unlocked=True)
        p = page.page
        stop = power(p)
        expect(stop).to_have_text("Stop")
        open_tab(p, "rig", "rigs")
        switch = lib_key(p, f"r:go:{other}")
        for k in (stop, switch):
            expect(k).not_to_have_attribute("aria-disabled", "true")
        undo = p.locator(".desk-undo")
        expect(undo).to_have_attribute("title", "Undo songs of probe")
        sent = posts(p, "/rig/")
        frozen = freeze_health(p)
        with undo_held(monkeypatch) as (written, release):
            undo.click()
            assert written.wait(10), "the Undo never wrote the setlist back"
            status, answer = agent_client.ask(s.url, "POST", "/rig/switch", {"config_name": other})
            assert status == 409 and answer.get("code") == "busy", (status, answer)
            for k in (stop, switch):
                expect(k).to_have_attribute("aria-disabled", "true")
                expect(k).to_have_attribute("title", re.compile(r"(Undoing|undo is running): wait for it to finish\.$"))
                press_held(p, k)
            settled(p)
            assert sent == [], sent
            expect(stop).to_have_text("Stop")
            release.set()
            expect(undo).not_to_have_attribute("title", "Undoing…")
            for k in (stop, switch):
                expect(k).not_to_have_attribute("aria-disabled", "true")
        p.unroute(frozen)
        assert s.save.state["config_name"] == running
        page.close()
    finally:
        s.close()


@pytest.mark.parametrize("which", ["save", "mute"])
def test_save_and_mute_all_wait_while_this_pages_undo_runs_and_send_nothing(browser, monkeypatch, which):
    """The re-review of #410: the Rig plate's Save and Mute all read the
    busy agent through `undoBusyHealth` too, and nothing showed it (Save
    read from raw /health passed every test). While this page's Undo holds
    the agent, which refuses both (409 `busy`), each is held, says why, and
    a press sends nothing; once the Undo has answered it is live again.
    /health is held as it was before the Undo (the page between two polls)."""
    from test_ui_desk_back import undo_held, undoable_setlist_step
    from test_ui_desk_left import left_page, setlist_served
    from test_ui_song_band import freeze_health

    path, body = {"save": ("/rig/save", {}), "mute": ("/rig/mute", {"muted": True})}[which]
    s = setlist_served()
    try:
        undoable_setlist_step(s)
        page = left_page(browser, s, unlocked=True)
        p = page.page
        k = save_key(p) if which == "save" else p.locator(".desk-mute")

        def held(on):
            # Save is held as the plate's keys are (aria-disabled, why in its
            # title); Mute all is a plain disabled button while the agent is
            # busy, for any page's command, and says no reason.
            if which == "save":
                (expect(k).to_have_attribute if on else expect(k).not_to_have_attribute)("aria-disabled", "true")
                if on:
                    expect(k).to_have_attribute("title", re.compile(r"(Undoing|undo is running)"))
            else:
                (expect(k).to_be_disabled if on else expect(k).to_be_enabled)()

        held(False)
        undo = p.locator(".desk-undo")
        expect(undo).to_have_attribute("title", "Undo songs of probe")
        sent = posts(p, path.lstrip("/"))
        frozen = freeze_health(p)
        with undo_held(monkeypatch) as (written, release):
            undo.click()
            assert written.wait(10), "the Undo never wrote the setlist back"
            status, answer = agent_client.ask(s.url, "POST", path, body)
            assert status == 409 and answer.get("code") == "busy", (status, answer)
            held(True)
            press_held(p, k)
            settled(p)
            assert sent == [], sent
            release.set()
            expect(undo).not_to_have_attribute("title", "Undoing…")
            held(False)
        p.unroute(frozen)
        page.close()
    finally:
        s.close()


def test_mute_all_waits_for_this_pages_undo_and_the_live_switch_does_not(browser, monkeypatch):
    """#410 beside #482: while this page's Undo is in flight, Mute all is
    held (the agent refuses it, 409 `busy`) and comes back once the Undo has
    answered; the Live switch, on the set-up screen's head, stays pressable
    throughout, since the agent takes live mode while busy ("not refused
    while a lifecycle command runs: it changes nothing of the rig"), and a
    press of it then lands. /health is held as it was before the Undo (the
    page between two polls)."""
    from test_ui_desk_back import undo_held, undoable_setlist_step
    from test_ui_desk_left import left_page, setlist_served
    from test_ui_song_band import freeze_health

    s = setlist_served(record=True)
    try:
        undoable_setlist_step(s)
        page = left_page(browser, s, unlocked=True)
        p = page.page
        p.locator('[data-opener="rig"]').click()
        p.locator('#desk-panel [data-key="r:setup"]').click()
        live = p.locator('#desk-setup [data-setup="live-mode"]')
        mute = p.locator(".desk-mute")
        expect(live).to_have_attribute("aria-pressed", "false")
        for k in (live, mute):
            expect(k).to_be_enabled()
        undo = p.locator(".desk-undo")
        expect(undo).to_have_attribute("title", "Undo songs of probe")
        muted = posts(p, "/rig/mute")
        switched = posts(p, "/live-mode")
        frozen = freeze_health(p)
        with undo_held(monkeypatch) as (written, release):
            undo.click()
            assert written.wait(10), "the Undo never wrote the setlist back"
            status, answer = agent_client.ask(s.url, "POST", "/rig/mute", {"muted": True})
            assert status == 409 and answer.get("code") == "busy", (status, answer)
            expect(mute).to_be_disabled()
            expect(live).to_be_enabled()
            press_held(p, mute)
            with p.expect_response(re.compile(r"/live-mode$")) as said:
                live.click()
            assert said.value.status == 200, said.value.text()
            expect(live).to_have_attribute("aria-pressed", "true")
            settled(p)
            assert muted == [], muted
            assert switched == [("live-mode", {"live": True})], switched
            assert agent_client.ask(s.url, "GET", "/live-mode")[1]["live"] is True
            release.set()
            expect(undo).not_to_have_attribute("title", "Undoing…")
            for k in (live, mute):
                expect(k).to_be_enabled()
        p.unroute(frozen)
        page.close()
    finally:
        s.close()
