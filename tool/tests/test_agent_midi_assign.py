"""Assigning a pedal from the rack (#192): POST /rig/midi/assign, and the
"heard" counts in /health's `agent.midi.seen`.

Against a real agent served on a port (`ui_fake.Served(save=True,
pedals=True)`): a checkout in a temporary folder holding `ui_fake.RIG_FILE`
(the rig the fake Sushi holds, with comments a write must keep) and a machine
file with the FBV Express MkII (`ui_fake.FBV_CONTROLLERS`), the real compiler
(`rig.compile_rig_draft`) before every write, the real `rigfile.write_rig`,
and the agent's real MIDI listener and `plan_for` over fake ports, into which
a test sends what the board sends (#204).

What stands in for what: Sushi is `ui_fake.UiRig`; the running config is
the real compile of the rig file as it was when the fake rig "came up", and
a restart (`UiLifecycle`) compiles the file again. Nothing here is a board,
ALSA, or a running Sushi; what the fake board sends is what #204's aseqdump
capture heard the real one send.
"""

from __future__ import annotations

import json
import re
import time
import urllib.request

import pytest
import yaml

pytest.importorskip("aiohttp")

from sushi_rig import agent_client  # noqa: E402
from sushi_rig.rigfile import AGENT_BINDINGS, level_to_gain  # noqa: E402

from ui_fake import FBV_CONTROLLERS, FBV_HEEL, MACHINE_FILE, RIG_FILE, Served  # noqa: E402

RIG = "electric_board"

# A map already written, each entry with a comment of its own, for the
# writes that must keep them with their entries.
MAPPED = RIG_FILE + """\
midi:
  controller: fbv   # the board on the floor
  controls:
  - {control: a, bypass: board/overdrive}   # A: the drive
  - {control: b, mute: vocal}               # B: the vocal
  - {control: pedal, parameter: board/delay/FX Mix}   # the pedal: the delay's mix
"""


@pytest.fixture
def served():
    with Served(save=True, pedals=True) as s:
        yield s


@pytest.fixture
def mapped():
    with Served(save=True, pedals=True, rig_file=MAPPED) as s:
        yield s


def until(condition, timeout=5.0, what="the condition"):
    deadline = time.monotonic() + timeout
    while not condition():
        if time.monotonic() > deadline:
            raise AssertionError(f"timed out waiting for {what}")
        time.sleep(0.01)


def ask(s, method, path, body=None):
    return agent_client.ask(s.url, method, path, body)


def assign(s, **body):
    return ask(s, "POST", "/rig/midi/assign", body)


def rig_text(s):
    return (s.save.root / "config" / "rigs" / f"{RIG}.yaml").read_text()


def rig_midi(s):
    return yaml.safe_load(rig_text(s)).get("midi")


def midi_health(s):
    return ask(s, "GET", "/health")[1]["agent"]["midi"]


def listening(s):
    until(lambda: midi_health(s)["state"] == "listening", what="the listener")


# --------------------------------------------------------------------------- #
# Assigning, written as the rack's other edits write the file
# --------------------------------------------------------------------------- #

def test_a_switch_on_an_effect_is_written_with_the_controller_and_plays_now(served):
    """No midi: in the file, one typed device in the machine file: the map is
    written for it, the file keeps its comments, and since a bypass is the
    agent's alone the running config takes the binding and the listener is
    re-planned, so a press of A toggles the drive with no restart."""
    listening(served)
    before = rig_text(served)
    status, body = assign(served, control="a", bypass="board/overdrive")
    assert status == 200, body
    assert body["how"] == "live" and body["takes_effect"] == "now" and body["offer"] is None
    assert body["change"]["controller_set"] is True and body["change"]["was"] is None
    assert body["assignments"] == {"controller": "fbv", "controls": [{"control": "a", "bypass": "board/overdrive"}]}
    after = rig_text(served)
    assert after.startswith(before), "the file changes by its new midi: lines and nothing else"
    assert "# the drive: a comment the save keeps" in after and after.startswith("# The fake rig")
    assert rig_midi(served) == {"controller": "fbv", "controls": [{"control": "a", "bypass": "board/overdrive"}]}
    assert served.save.config[AGENT_BINDINGS] == [
        {"control": "a", "cc": 20, "channel": 0, "bypass": "board/overdrive", "switch": "single"}]
    assert served.lifecycle.calls == [], "nothing restarted"
    listening(served)
    assert any("bypass board/overdrive" in b for b in midi_health(served)["bindings"]), midi_health(served)
    assert served.rig.bypassed["overdrive"] is False
    served.pedals.press("a")
    until(lambda: served.rig.bypassed["overdrive"] is True, what="A to bypass the drive")
    (entry,) = ask(served, "GET", "/live/log")[1]["log"]
    assert entry["source"] == "midi" and entry["control"] == "a" and entry["op"] == "bypass"


def test_a_pedal_assigned_live_leaves_the_file_what_plays_and_so_does_its_undo(served):
    """#142's review: a live assignment writes the file and the rig plays it
    at once, so it records what it wrote; its Undo, live too, records the
    file put back. Neither is "File changed"."""
    assert ask(served, "GET", "/rig/reload")[1]["changed"] is False
    status, body = assign(served, control="a", bypass="board/overdrive")
    assert status == 200 and body["how"] == "live", body
    assert ask(served, "GET", "/rig/reload")[1]["changed"] is False
    status, body = ask(served, "POST", "/undo", {})
    assert status == 200 and body["said"] == "Undone: pedal a", body
    assert ask(served, "GET", "/rig/reload")[1]["changed"] is False


def test_without_the_re_plan_the_listener_would_still_serve_the_old_bindings(served, monkeypatch):
    """The re-plan is what makes it live: with `_midi_sync` stood down, the
    same write leaves A doing nothing. (Shows the test above is about the
    listener, not about the file.)"""
    listening(served)
    calls = []

    async def no_sync():
        calls.append(1)

    monkeypatch.setattr(served.agent, "_midi_sync", no_sync)
    assert assign(served, control="a", bypass="board/overdrive")[0] == 200
    assert calls == [1]
    assert not any("bypass" in b for b in midi_health(served)["bindings"])


def test_a_pedal_on_a_volume_is_written_and_plays_after_a_restart(served):
    """A volume is a cc_mapping, which Sushi loads only with the config: the
    file is written, the running config and the listener are left as they
    are, and the answer offers the restart with the compiler's reason."""
    listening(served)
    running_before = json.loads(json.dumps(served.save.config))
    bindings_before = midi_health(served)["bindings"]
    status, body = assign(served, control="pedal", volume="vocal")
    assert status == 200, body
    assert body["how"] == "restart" and body["offer"] == "restart" and body["takes_effect"] == "restart"
    # The cc_mappings, and the MIDI input Sushi opens for them (a rig with
    # no map had none): both loaded only when Sushi starts.
    assert [r["code"] for r in body["why"]] == ["host", "midi"], body["why"]
    assert "plays when electric_board restarts" in body["note"]
    assert rig_midi(served) == {"controller": "fbv", "controls": [{"control": "pedal", "volume": "vocal"}]}
    assert served.save.config == running_before, "the running config still says what Sushi loaded"
    assert midi_health(served)["bindings"] == bindings_before
    assert ask(served, "POST", "/rig/restart")[0] == 200
    listening(served)
    assert any("silence vocal" in b for b in midi_health(served)["bindings"]), "the restart brought it in"


def test_assigning_a_control_in_use_moves_it_and_says_from_what(mapped):
    """A was the drive's; given the vocal's mute it leaves the drive, keeps
    its place and its comment in the map, and the answer names what it was
    taken from. B was on the vocal's mute, so it is taken off it: a target
    holds one control of a binding."""
    listening(mapped)
    status, body = assign(mapped, control="a", mute="vocal")
    assert status == 200, body
    assert body["change"]["moved"] == {"control": "a", "from": {"bypass": "board/overdrive"},
                                       "said": "bypass board/overdrive"}
    assert body["change"]["replaced"] == [{"control": "b", "mute": "vocal"}]
    assert rig_midi(mapped)["controls"] == [{"control": "a", "mute": "vocal"},
                                            {"control": "pedal", "parameter": "board/delay/FX Mix"}]
    text = rig_text(mapped)
    assert re.search(r"- \{control: a, mute: vocal\} +# A: the drive\n", text), text
    assert "# B: the vocal" not in text, "B's comment went with B's entry"
    assert "# the pedal: the delay's mix" in text and "# the board on the floor" in text


def test_none_takes_a_control_off_and_the_others_keep_their_comments(mapped):
    """B, in the middle of the map, is taken off: A and the pedal keep their
    own comments (the map's list is matched by `control`, not by position)."""
    listening(mapped)
    status, body = assign(mapped, control="b", none=True)
    assert status == 200, body
    assert body["change"]["was"] == {"mute": "vocal"}
    text = rig_text(mapped)
    assert re.search(r"- \{control: a, bypass: board/overdrive\} +# A: the drive\n", text), text
    assert re.search(r"- \{control: pedal, parameter: board/delay/FX Mix\} +# the pedal: the delay's mix\n", text)
    assert "# B: the vocal" not in text and "control: b" not in text


def test_taking_off_the_last_control_takes_the_map_out(served):
    listening(served)
    assert assign(served, control="a", bypass="board/overdrive")[0] == 200
    status, body = assign(served, control="a", none=True)
    assert status == 200, body
    assert body["assignments"] is None and rig_midi(served) is None
    assert AGENT_BINDINGS not in served.save.config
    assert body["how"] == "live"


def test_a_parameter_keeps_its_range_only_for_the_same_parameter(served):
    raw = yaml.safe_load(rig_text(served))
    raw["midi"] = {"controller": "fbv", "controls": [
        {"control": "pedal", "parameter": "board/delay/FX Mix", "range": [0.2, 0.6]}]}
    from sushi_rig.rigedit import with_assignment

    same, _ = with_assignment(raw, "fbv", {"control": "pedal", "binding": "parameter",
                                           "target": "board/delay/FX Mix", "controller": None})
    other, said = with_assignment(raw, "fbv", {"control": "pedal", "binding": "parameter",
                                               "target": "board/delay/Feedback", "controller": None})
    assert same["midi"]["controls"] == [{"control": "pedal", "parameter": "board/delay/FX Mix", "range": [0.2, 0.6]}]
    assert other["midi"]["controls"] == [{"control": "pedal", "parameter": "board/delay/Feedback"}]
    assert said["moved"]["said"] == "parameter board/delay/FX Mix"


# --------------------------------------------------------------------------- #
# Refused, with the compiler's words, and nothing written
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("body, code, said", [
    ({"control": "pedal", "bypass": "board/overdrive"}, "rig_problem",
     "'pedal' is an expression pedal, which can take volume or parameter or blend, not a bypass"),
    ({"control": "a", "volume": "vocal"}, "rig_problem", "'a' is a switch, which can take bypass or mute, not a volume"),
    ({"control": "e", "bypass": "board/overdrive"}, "rig_problem", "'e' is not a control of controller 'fbv'"),
    ({"control": "a", "bypass": "board/chorus"}, "rig_problem", "'chorus', which is not in board's chain"),
    ({"control": "pedal", "volume": "master"}, "rig_problem", "a pedal cannot drive the master's volume"),
    ({"control": "a", "bypass": "board/overdrive", "controller": "mpd218"}, "controller",
     "no controller called 'mpd218'"),
])
def test_what_the_compiler_refuses_is_refused_with_its_words_and_nothing_written(served, body, code, said):
    before = rig_text(served)
    status, answer = assign(served, **body)
    assert status == 409, answer
    assert answer["code"] == code and said in answer["reason"], answer["reason"]
    assert rig_text(served) == before


def test_a_second_driver_of_a_volume_is_refused(mapped):
    """The pedal on the vocal's volume while a blend of board and vocal
    drives it: two drivers of one send, the compiler's refusal."""
    raw = yaml.safe_load(rig_text(mapped))
    raw["midi"]["controls"].append({"control": "b", "blend": ["board", "vocal"]})
    raw["midi"]["controls"] = [c for c in raw["midi"]["controls"] if c["control"] != "b" or "blend" in c]
    path = mapped.save.root / "config" / "rigs" / f"{RIG}.yaml"
    from sushi_rig.rigfile import write_rig

    write_rig(path, raw)
    before = rig_text(mapped)
    status, answer = assign(mapped, control="pedal", volume="vocal")
    assert status == 409 and "both drive vocal's volume" in answer["reason"], answer
    assert rig_text(mapped) == before


# #222: a blend from the page, its Swap and its Undo. The fake's FBV is the
# board's own entry (#205), with both its expression controls, the pedal and
# the wah.


def with_keys(s):
    """A third channel in the file (not on the rig until it restarts)."""
    status, answer = ask(s, "POST", "/rigs/electric_board/channels/add",
                         {"name": "keys", "input": "guitar-in", "width": "mono"})
    assert status == 200, answer


def test_a_blend_turned_round_is_swapped_not_moved_and_undo_takes_each_step_back(served):
    """Swap is the same control on the same two channels, heel and toe the
    other way: `swapped`, not `moved` (the page said "came off blend board,
    vocal", which it had not). The one Undo takes the swap back, then the
    blend, each as one step."""
    status, body = assign(served, control="pedal", blend=["board", "vocal"])
    assert status == 200 and body["change"]["swapped"] is False and body["change"]["moved"] is None, body
    assert ask(served, "GET", "/rigs/electric_board/channels")[1]["blended"] == {"board": "pedal", "vocal": "pedal"}
    status, body = assign(served, control="pedal", blend=["vocal", "board"])
    assert status == 200 and body["how"] != "unchanged", body
    assert body["change"]["swapped"] is True and body["change"]["moved"] is None, body["change"]
    assert body["change"]["was"] == {"blend": ["board", "vocal"]}
    assert rig_midi(served)["controls"] == [{"control": "pedal", "blend": ["vocal", "board"]}]
    # Swapped again to the same: nothing to change, nothing written.
    assert assign(served, control="pedal", blend=["vocal", "board"])[1]["how"] == "unchanged"
    status, body = ask(served, "POST", "/undo", {"restart": True})
    assert status == 200 and body["said"] == "Undone: pedal", body
    assert rig_midi(served)["controls"] == [{"control": "pedal", "blend": ["board", "vocal"]}]
    status, body = ask(served, "POST", "/undo", {"restart": True})
    assert status == 200, body
    assert rig_midi(served) is None, "the blend's own Undo takes the map out with it"


def test_a_blend_moved_from_a_volume_says_where_it_came_from(served):
    assert assign(served, control="pedal", volume="vocal")[0] == 200
    status, body = assign(served, control="pedal", blend=["vocal", "board"])
    assert status == 200, body
    assert body["change"]["swapped"] is False
    assert body["change"]["moved"] == {"control": "pedal", "from": {"volume": "vocal"}, "said": "volume vocal"}


def test_a_blend_given_to_another_control_takes_the_first_off_it(served):
    """The page keeps a blend's channels and their order when its control
    changes, so it is the same target, and the other control comes off it."""
    assert assign(served, control="pedal", blend=["board", "vocal"])[0] == 200
    status, body = assign(served, control="wah", blend=["board", "vocal"])
    assert status == 200, body
    assert body["change"]["replaced"] == [{"control": "pedal", "blend": ["board", "vocal"]}]
    assert rig_midi(served)["controls"] == [{"control": "wah", "blend": ["board", "vocal"]}]


def test_a_blend_given_to_another_control_turned_round_takes_the_first_off_it_too(served):
    """A blend's pair is the same target in either order: the wah on
    [vocal, board] drives the same two volumes the pedal on [board, vocal]
    did, so the pedal comes off it, as the same order would take it off."""
    assert assign(served, control="pedal", blend=["board", "vocal"])[0] == 200
    status, body = assign(served, control="wah", blend=["vocal", "board"])
    assert status == 200, body
    assert body["change"]["replaced"] == [{"control": "pedal", "blend": ["board", "vocal"]}]
    assert body["change"]["swapped"] is False and body["change"]["moved"] is None
    assert rig_midi(served)["controls"] == [{"control": "wah", "blend": ["vocal", "board"]}]


@pytest.mark.parametrize("second", [{"blend": ["vocal", "keys"]}, {"volume": "vocal"}],
                         ids=["a second blend", "a volume beside the blend"])
def test_one_driver_per_channel_refuses_a_second_driver_beside_a_blend(served, second):
    """A second blend sharing one channel with the first, or a volume on
    one of its channels: two drivers of vocal's volume."""
    with_keys(served)
    assert assign(served, control="pedal", blend=["board", "vocal"])[0] == 200
    before = rig_text(served)
    status, answer = assign(served, control="wah", **second)
    assert status == 409 and answer["code"] == "rig_problem", answer
    assert "pedal and wah both drive vocal's volume" in answer["reason"], answer["reason"]
    assert rig_text(served) == before


@pytest.mark.parametrize("body", [
    {"control": "a"}, {"control": "a", "bypass": "a/b", "mute": "vocal"}, {"control": "a", "none": False},
    {"control": "a", "none": True, "mute": "vocal"}, {"control": "", "mute": "vocal"},
    {"control": "a", "blend": "board"}, {"control": "a", "mute": "vocal", "learn": True}, ["a"],
])
def test_a_body_of_the_wrong_shape_is_400(served, body):
    before = rig_text(served)
    status, answer = ask(served, "POST", "/rig/midi/assign", body)
    assert status == 400, answer
    assert rig_text(served) == before


def test_several_typed_devices_and_no_controller_in_the_map_is_a_question(served):
    """Two pedals described, a rig whose map names neither: the answer asks
    which, with their names; named, it is written for that one."""
    served.save.machine.write_text(MACHINE_FILE + FBV_CONTROLLERS + FBV_CONTROLLERS.split("\n", 1)[1]
                                   .replace("  fbv:", "  fbv2:").replace("FBV Express Mk II MIDI 1", "MIDI 2"))
    before = rig_text(served)
    status, answer = assign(served, control="a", bypass="board/overdrive")
    assert status == 409 and answer["code"] == "which_controller", answer
    assert answer["controllers"] == ["fbv", "fbv2"]
    assert rig_text(served) == before
    status, answer = assign(served, control="a", bypass="board/overdrive", controller="fbv2")
    assert status == 200, answer
    assert rig_midi(served)["controller"] == "fbv2"
    status, answer = assign(served, control="b", mute="vocal", controller="fbv")
    assert status == 409 and answer["code"] == "controller" and "written for fbv2" in answer["reason"]


def test_a_change_for_the_restart_waits_for_unsaved_work_and_a_live_one_does_not(served):
    """A restart would drop knob turns not saved, so an assignment that plays
    only after one is refused until they are (`rigfile_refusal`); one that
    plays now loses nothing and is written."""
    listening(served)
    assert ask(served, "POST", "/live/parameter", {"processor": "overdrive", "parameter": "Drive", "value": 0.4})[0] == 200
    before = rig_text(served)
    status, answer = assign(served, control="pedal", volume="vocal")
    assert status == 409 and answer["code"] == "unsaved", answer
    assert rig_text(served) == before
    status, answer = assign(served, control="a", bypass="board/overdrive")
    assert status == 200 and answer["how"] == "live", answer


def test_with_no_rig_up_there_is_nothing_to_assign_on():
    from ui_fake import UiLifecycle

    with Served(save=True, pedals=True, lifecycle=UiLifecycle(up="electric_board")) as s:
        s.lifecycle.rig = None
        status, answer = assign(s, control="a", bypass="board/overdrive")
        assert status == 409 and answer["code"] == "no_rig", answer


def test_another_sites_page_cannot_assign(served):
    """Behind the one guard (#161): refused before the body is read."""
    before = rig_text(served)
    request = urllib.request.Request(
        served.url + "/rig/midi/assign", data=json.dumps({"control": "a", "bypass": "board/overdrive"}).encode(),
        method="POST", headers={"Content-Type": "application/json", "Origin": "https://example.invalid"})
    try:
        urllib.request.urlopen(request, timeout=5)
        raise AssertionError("not refused")
    except urllib.error.HTTPError as exc:
        assert exc.code == 403 and json.loads(exc.read())["code"] == "cross_site"
    assert rig_text(served) == before


# --------------------------------------------------------------------------- #
# Heard: the last message from each control
# --------------------------------------------------------------------------- #

def test_each_control_heard_is_counted_bound_or_not_with_its_value(served):
    """B is bound to nothing and the pedal neither, on a rig with no map:
    each is still counted, by what the machine file says it sends, and the
    pedal's value is its last."""
    listening(served)
    served.pedals.press("b")
    served.pedals.sweep(40)
    served.pedals.sweep(90)
    until(lambda: midi_health(served)["seen"].get("fbv", {}).get("pedal", {}).get("count") == 2, what="the pedal")
    seen = midi_health(served)["seen"]["fbv"]
    # A press of B is CC 21 = 0, its release CC 0 = 0 (#204): the press is
    # B's, the release no control's.
    assert seen["b"]["count"] == 1 and seen["b"]["value"] == 0, "a press, its release on CC 0"
    assert seen["pedal"]["value"] == 90 and seen["pedal"]["ago"] < 5
    assert set(seen) == {"b", "pedal"}
    served.pedals.send(0xB1, 7, 30)  # channel 1: not the board's
    served.pedals.send(0xB0, 99, 1)  # a CC no control sends
    served.pedals.press("a")
    until(lambda: "a" in midi_health(served)["seen"]["fbv"], what="A")
    assert midi_health(served)["seen"]["fbv"]["pedal"]["count"] == 2


def test_the_device_states_are_the_feeds(served):
    """Not connected when unplugged and the rig's map does not need it; once
    the map is on it, waiting (a problem) until it is plugged in."""
    listening(served)
    served.pedals.plugged = False
    until(lambda: midi_health(served)["feeds"][0]["state"] == "absent", what="absent")
    assert midi_health(served)["state"] == "absent"
    assert assign(served, control="a", bypass="board/overdrive")[0] == 200
    until(lambda: midi_health(served)["feeds"][0]["state"] == "waiting", what="waiting")
    assert midi_health(served)["state"] == "failed" and midi_health(served)["feeds"][0]["required"] is True
    served.pedals.plugged = True
    listening(served)


# --------------------------------------------------------------------------- #
# PR #202's review
# --------------------------------------------------------------------------- #

BOTH = RIG_FILE + """\
midi:
  controller: fbv
  controls:
  - {control: a, bypass: board/overdrive}
  - {control: pedal, volume: board}
"""


def on_loop(s, coroutine):
    """Run `coroutine` on the served agent's loop and wait for it."""
    import asyncio

    return asyncio.run_coroutine_threadsafe(coroutine, s._loop).result(10)


def refused_restart(s):
    """A live change, then a restart the agent refuses for it: the lifecycle's
    `finally` re-syncs the listener with the rig still up."""
    assert ask(s, "POST", "/live/bypass", {"processor": "delay", "bypassed": True})[0] == 200
    status, answer = ask(s, "POST", "/rig/restart", {})
    assert status == 409 and answer["code"] == "unsaved", answer


def test_a_map_written_for_the_restart_does_not_turn_the_running_rigs_pedals_off():
    """The file loses its midi: (both controls taken off, for the restart):
    a re-sync before that restart still plans from what runs, so A still
    switches the drive and A and B still step (the reviewer's scenario)."""
    with Served(save=True, pedals=True, rig_file=BOTH) as s:
        listening(s)
        assert assign(s, control="pedal", none=True)[1]["how"] == "restart"
        assert assign(s, control="a", none=True)[1]["how"] == "restart"
        assert rig_midi(s) is None
        refused_restart(s)
        listening(s)
        health = midi_health(s)
        assert health["problem"] is None and health["feeds"][0]["required"] is True
        assert any("bypass board/overdrive" in b for b in health["bindings"]), health["bindings"]
        before = s.rig.bypassed["overdrive"]
        s.pedals.press("a")
        until(lambda: s.rig.bypassed["overdrive"] is (not before), what="A, as the running rig was compiled")


def test_a_map_gained_for_the_restart_does_not_make_the_running_rig_wait_for_its_pedal(served):
    """No map runs; one is written for the restart. Unplugged, the board is
    still only not connected after a re-sync: the running rig needs no pedal."""
    listening(served)
    assert assign(served, control="pedal", volume="vocal")[1]["how"] == "restart"
    assert rig_midi(served)["controller"] == "fbv"
    served.pedals.plugged = False
    until(lambda: midi_health(served)["feeds"][0]["state"] == "absent", what="absent")
    refused_restart(served)
    assert midi_health(served)["feeds"][0] == {**midi_health(served)["feeds"][0], "state": "absent", "required": False}
    assert midi_health(served)["state"] == "absent"


def test_a_switch_on_a_channel_the_file_has_and_the_rig_does_not_waits_for_the_restart(served):
    """A channel added to the file is not on the rig until it restarts: B on
    its mute is written for that restart, not served on nothing."""
    listening(served)
    status, answer = ask(served, "POST", "/rigs/electric_board/channels/add",
                         {"name": "lead", "input": "guitar-in", "width": "mono"})
    assert status == 200, answer
    status, answer = assign(served, control="b", mute="lead")
    assert status == 200, answer
    assert answer["how"] == "restart" and "not_running" in [r["code"] for r in answer["why"]], answer
    assert AGENT_BINDINGS not in served.save.config
    assert not any("mute lead" in b for b in midi_health(served)["bindings"])


def test_a_switch_on_a_plugin_taken_out_live_is_not_served_live(served):
    """Taken out through the agent and not saved: the file still has it, the
    rig does not. Not live; and the restart that would play it would drop the
    unsaved remove, so it waits for a Save, with nothing written."""
    listening(served)
    assert ask(served, "POST", "/live/remove", {"processor": "overdrive"})[0] == 200
    before = rig_text(served)
    status, answer = assign(served, control="a", bypass="board/overdrive")
    assert status == 409 and answer["code"] == "unsaved", answer
    assert rig_text(served) == before
    assert ask(served, "POST", "/rig/save", {})[0] == 200, "SAVE is not blocked by a map naming nothing"


def test_a_re_plan_while_the_heel_is_being_silenced_keeps_the_silence_it_lands():
    """The pedal at its heel: the agent's silencing is in flight (Sushi slow
    to answer) when the plan changes under it. The listener takes the new
    plan in place, so the silencing lands for the plan that runs, and the
    pedal's next rise has the agent put Sushi's value back."""
    import threading

    mapped = RIG_FILE + "midi:\n  controller: fbv\n  controls:\n  - {control: pedal, volume: vocal}\n"
    with Served(save=True, pedals=True, rig_file=mapped) as s:
        listening(s)
        gate, entered = threading.Event(), threading.Event()
        real = s.rig.set_parameter

        def slow(connection, processor, parameter, value):
            if processor == "vocal_send" and value == 0.0 and not gate.is_set():
                entered.set()
                gate.wait(10)
            return real(connection, processor, parameter, value)

        s.rig.set_parameter = slow
        s.pedals.sweep(FBV_HEEL)
        until(entered.is_set, what="the silencing to reach Sushi")
        # The plan changes (A given the drive, as an assignment applied live
        # leaves the running config) while that call is out.
        config = json.loads(json.dumps(s.save.config))
        config[AGENT_BINDINGS] = config[AGENT_BINDINGS] + [
            {"control": "a", "cc": 20, "channel": 0, "bypass": "board/overdrive", "switch": "momentary"}]
        s.save.write_config("electric_board", config)
        on_loop(s, s.agent._midi_sync())
        assert any("bypass board/overdrive" in b for b in midi_health(s)["bindings"])
        gate.set()
        until(lambda: s.rig.info["vocal_send"]["gain"]["value"] == 0.0, what="the silence")
        s.pedals.sweep(100)
        until(lambda: any(c[:3] == ("set_parameter", "vocal_send", "gain") and c[3] > 0 for c in s.rig.calls),
              what="the agent to put Sushi's value back as the pedal rises")


def test_a_press_a_stopped_listener_heard_is_said_as_dropped():
    """A press waiting its turn when the listener is replaced is not acted on,
    and /health says so rather than naming it as done."""
    mapped = RIG_FILE + "midi:\n  controller: fbv\n  controls:\n  - {control: a, bypass: board/overdrive}\n"
    with Served(save=True, pedals=True, rig_file=mapped) as s:
        listening(s)
        on_loop(s, s.agent._midi_lock.acquire())
        s.pedals.press("a")
        until(lambda: "a" in (midi_health(s)["seen"].get("fbv") or {}), what="the press")
        on_loop(s, s.agent._midi_stop("a test replacing it"))

        async def release():
            s.agent._midi_lock.release()

        on_loop(s, release())
        until(lambda: "dropped" in ((midi_health(s)["last_error"] or {}).get("message") or ""), what="said")
        assert s.rig.bypassed["overdrive"] is False


def test_nothing_to_change_is_not_written_and_not_a_question(served):
    """`none` for a control the map does not have, or the same assignment
    again, writes nothing and says so; a control no device has is refused.
    With two devices and no map, a no-op is not answered with `which`."""
    listening(served)
    path = served.save.root / "config" / "rigs" / f"{RIG}.yaml"
    stamp = path.stat().st_mtime_ns
    status, answer = assign(served, control="b", none=True)
    assert status == 200 and answer["how"] == "unchanged", answer
    assert path.stat().st_mtime_ns == stamp and rig_midi(served) is None
    status, answer = assign(served, control="zz", none=True)
    assert status == 409 and answer["code"] == "no_control", answer
    assert assign(served, control="a", bypass="board/overdrive")[1]["how"] == "live"
    stamp = path.stat().st_mtime_ns
    status, answer = assign(served, control="a", bypass="board/overdrive")
    assert status == 200 and answer["how"] == "unchanged" and path.stat().st_mtime_ns == stamp, answer
    assert assign(served, control="a", none=True)[1]["how"] == "live"
    served.save.machine.write_text(MACHINE_FILE + FBV_CONTROLLERS + FBV_CONTROLLERS.split("\n", 1)[1]
                                   .replace("  fbv:", "  fbv2:").replace("FBV Express Mk II MIDI 1", "MIDI 2"))
    status, answer = assign(served, control="a", none=True)
    assert status == 200 and answer["how"] == "unchanged", answer


def test_a_write_that_outlasts_the_answer_is_still_followed_by_the_listener(served, monkeypatch):
    """The running config's write is slow past the deadline: the answer is a
    504, and once the write is over the listener serves what it wrote."""
    import threading

    from sushi_rig import agent as agent_module

    listening(served)
    monkeypatch.setattr(agent_module, "SAVE_TIMEOUT", 0.5)
    gate = threading.Event()
    real = served.save.write_config

    def slow(name, compiled):
        gate.wait(10)
        return real(name, compiled)

    served.save.write_config = slow
    served.agent.switching = served.save.switching()
    status, answer = assign(served, control="a", bypass="board/overdrive")
    assert status == 504, answer
    assert not any("bypass" in b for b in midi_health(served)["bindings"])
    gate.set()
    until(lambda: any("bypass board/overdrive" in b for b in midi_health(served)["bindings"]),
          what="the listener to follow the late write")


@pytest.mark.parametrize("which", ["state", "compiled"])
def test_the_running_config_and_the_state_file_are_written_whole_or_not_at_all(tmp_path, monkeypatch, which):
    """A write that dies part way (the disk full as it is flushed) leaves the
    file as it was, never half of it, and no scratch file beside it."""
    import os

    from sushi_rig import rig, state

    monkeypatch.setattr(state, "state_path", lambda: tmp_path / "rig.json")
    target = tmp_path / "rig.json" if which == "state" else tmp_path / "rigs" / "lead.json"
    target.parent.mkdir(exist_ok=True)
    target.write_text('{"old": true}\n')

    def dies(fd):
        raise OSError("the disk filled")

    monkeypatch.setattr(os, "fsync", dies)
    with pytest.raises(OSError):
        if which == "state":
            state.write_state({"new": True, "and": "more"})
        else:
            rig.write_compiled("lead", {"new": True, "and": "more"}, tmp_path)
    monkeypatch.undo()
    assert json.loads(target.read_text()) == {"old": True}
    assert [p.name for p in target.parent.iterdir()] == [target.name]


def test_two_writers_at_once_each_replace_the_file_whole(tmp_path):
    """The supervisor's threads and an assignment's write the state file
    and the running config: two at once each land whole, with no scratch
    file shared between them, and the file keeps its permissions."""
    import os
    import threading

    from sushi_rig.state import write_atomically

    target = tmp_path / "rig.json"
    target.write_text("{}\n")
    os.chmod(target, 0o640)
    failures = []

    def writer(tag):
        try:
            for i in range(300):
                write_atomically(target, json.dumps({"writer": tag, "i": i, "pad": "x" * 2000}) + "\n")
        except Exception as exc:  # noqa: BLE001 -- collected, then asserted
            failures.append(exc)

    threads = [threading.Thread(target=writer, args=(tag,)) for tag in ("a", "b")]
    for t in threads:
        t.start()
    for t in threads:
        t.join(30)
    assert failures == []
    assert json.loads(target.read_text())["i"] == 299
    assert [p.name for p in tmp_path.iterdir()] == ["rig.json"]
    assert target.stat().st_mode & 0o777 == 0o640


# --------------------------------------------------------------------------- #
# PR #202's re-review
# --------------------------------------------------------------------------- #

@pytest.fixture
def real_compile(monkeypatch):
    """A save-as's compile the real one, as `up --rig` compiles (the fake's
    stands in a config of no tracks)."""
    from pathlib import Path

    import ui_fake
    from sushi_rig.rig import compile_named_rig

    def compile_(self, name, root, machine):
        self.compiled.append(name)
        return compile_named_rig(name, Path(root), Path(machine) if machine else None)

    monkeypatch.setattr(ui_fake.UiSave, "compile", compile_)


def test_a_save_as_keeps_the_running_config_when_its_file_waits_for_a_restart(real_compile):
    """The pedal assigned to a volume for the restart, then Save as: the
    run, renamed, still says what Sushi loaded (no cc_mappings, no MIDI
    input, no controller) and the listener does not silence the channel at
    the heel with no mapping to bring it back; the answer says a restart is
    needed."""
    with Served(save=True, pedals=True) as s:
        listening(s)
        before = json.loads(json.dumps(s.save.config))
        assert assign(s, control="pedal", volume="board")[1]["how"] == "restart"
        status, answer = ask(s, "POST", "/rig/save", {"name": "foo"})
        assert status == 200 and answer["ok"], answer
        assert "midi" in [r["code"] for r in answer["restart"]["why"]], answer
        config = s.save.config
        assert config.get("midi") == before.get("midi") and config["host_config"] == before["host_config"]
        assert "midi_controller" not in config["_meta"] and config["_meta"]["source"] == "config/rigs/foo.yaml"
        listening(s)
        assert midi_health(s)["rig"] == "foo"
        assert not any("silence" in b for b in midi_health(s)["bindings"]), midi_health(s)["bindings"]


def test_a_save_as_keeps_the_running_tracks_when_a_channel_waits_for_a_restart(real_compile):
    with Served(save=True, pedals=True) as s:
        listening(s)
        tracks = [t["name"] for t in s.save.config["tracks"]]
        status, answer = ask(s, "POST", "/rigs/electric_board/channels/add",
                             {"name": "lead", "input": "guitar-in", "width": "mono"})
        assert status == 200, answer
        status, answer = ask(s, "POST", "/rig/save", {"name": "foo"})
        assert status == 200 and answer["ok"], answer
        assert "track_added" in [r["code"] for r in answer["restart"]["why"]], answer
        assert [t["name"] for t in s.save.config["tracks"]] == tracks


def test_a_save_as_with_nothing_waiting_records_the_new_compile(real_compile):
    """And with nothing for a restart, the run is the new file's compile, as
    before: no restart said."""
    with Served(save=True, pedals=True) as s:
        listening(s)
        status, answer = ask(s, "POST", "/rig/save", {"name": "foo"})
        assert status == 200 and answer["ok"] and "restart" not in answer, answer
        assert s.save.config["_meta"]["source"] == "config/rigs/foo.yaml"


def test_a_late_write_after_another_command_writes_nothing(served, monkeypatch):
    """The assignment's write outlasts its answer (504); a restart then makes
    another run. When the write gets going again it finds the run changed,
    writes nothing (the file, the running config), and the listener does
    not follow it."""
    import threading

    from sushi_rig import agent as agent_module

    listening(served)
    monkeypatch.setattr(agent_module, "SAVE_TIMEOUT", 0.5)
    gate = threading.Event()
    real = served.agent._rigfile_compile

    def slow(raw, run):
        gate.wait(10)
        return real(raw, run)

    served.agent._rigfile_compile = slow
    before = rig_text(served)
    status, answer = assign(served, control="a", bypass="board/overdrive")
    assert status == 504, answer
    assert ask(served, "POST", "/rig/restart", {})[0] == 200
    listening(served)
    started = served.save.state["started_at"]
    gate.set()
    until(lambda: not served.agent._midi_tasks, what="the late write to be over")
    assert rig_text(served) == before
    assert AGENT_BINDINGS not in served.save.config and served.save.state["started_at"] == started
    assert not any("bypass" in b for b in midi_health(served)["bindings"])


def test_following_a_late_write_says_what_holds_the_agent(served, monkeypatch):
    """While the listener follows a late write it holds the lifecycle lock,
    and a refusal meanwhile names it rather than "None"."""
    import threading

    from sushi_rig import agent as agent_module

    listening(served)
    monkeypatch.setattr(agent_module, "SAVE_TIMEOUT", 0.5)
    gate, syncing, release = threading.Event(), threading.Event(), threading.Event()
    real_write = served.save.write_config

    def slow_write(name, compiled):
        gate.wait(10)
        return real_write(name, compiled)

    served.save.write_config = slow_write
    served.agent.switching = served.save.switching()
    real_sync = served.agent._midi_sync

    async def slow_sync():
        import asyncio

        syncing.set()
        while not release.is_set():
            await asyncio.sleep(0.01)
        await real_sync()

    served.agent._midi_sync = slow_sync
    assert assign(served, control="a", bypass="board/overdrive")[0] == 504
    gate.set()
    until(syncing.is_set, what="the listener to follow")
    status, answer = ask(served, "POST", "/rig/restart", {})
    release.set()
    assert status == 409 and answer["reason"] == "busy: 'MIDI' is still running", answer


def test_a_heel_silencing_refused_as_busy_lands_once_the_agent_is_free():
    """The pedal reaches its heel while an assignment holds the agent: the
    silencing is refused as busy, waits, and lands when the assignment is
    done, from where the pedal is then."""
    import threading

    mapped = RIG_FILE + "midi:\n  controller: fbv\n  controls:\n  - {control: pedal, volume: vocal}\n"
    with Served(save=True, pedals=True, rig_file=mapped) as s:
        listening(s)
        gate, compiling = threading.Event(), threading.Event()
        real = s.agent._rigfile_compile

        def slow(raw, run):
            compiling.set()
            gate.wait(10)
            return real(raw, run)

        s.agent._rigfile_compile = slow
        answer = {}
        t = threading.Thread(target=lambda: answer.update(r=assign(s, control="a", bypass="board/overdrive")))
        t.start()
        until(compiling.is_set, what="the assignment to hold the agent")
        s.pedals.sweep(FBV_HEEL)
        until(lambda: s.agent._midi_snapping, what="the silencing to start")
        assert s.rig.info["vocal_send"]["gain"]["value"] != 0.0
        gate.set()
        t.join(10)
        assert answer["r"][0] == 200, answer
        until(lambda: s.rig.info["vocal_send"]["gain"]["value"] == 0.0, what="the silence, once free")
        assert "busy" not in ((midi_health(s)["last_error"] or {}).get("message") or "")


# --------------------------------------------------------------------------- #
# PR #202's fourth review
# --------------------------------------------------------------------------- #

def test_a_late_write_does_not_point_a_new_run_at_this_rigs_config(served, monkeypatch):
    """The narrow gap: the run changes after the write's first check, while
    the running config is being written. The state file of the run that is
    up now is not pointed at that config."""
    import threading

    from sushi_rig import agent as agent_module

    listening(served)
    monkeypatch.setattr(agent_module, "SAVE_TIMEOUT", 0.5)
    gate, entered = threading.Event(), threading.Event()
    real = served.save.write_config
    first = []

    def slow(name, compiled):
        if first:
            return real(name, compiled)
        first.append(1)
        entered.set()
        gate.wait(10)
        real(name, compiled)
        return "/elsewhere/electric_board.json"  # another path, which a repointing would write

    served.save.write_config = slow
    served.agent.switching = served.save.switching()
    assert assign(served, control="a", bypass="board/overdrive")[0] == 504
    until(entered.is_set, what="the write to be under way")
    assert ask(served, "POST", "/rig/restart", {})[0] == 200
    after = dict(served.save.state)
    gate.set()
    until(lambda: not served.agent._midi_tasks, what="the late write to be over")
    assert served.save.state["config"] == after["config"] != "/elsewhere/electric_board.json"


def test_a_heel_silencing_waiting_on_a_busy_agent_stops_if_its_binding_goes():
    """The silencing waits for the agent; meanwhile the plan swaps to one
    where the pedal no longer rides that volume. It does not land."""
    mapped = RIG_FILE + "midi:\n  controller: fbv\n  controls:\n  - {control: pedal, volume: vocal}\n"
    with Served(save=True, pedals=True, rig_file=mapped) as s:
        listening(s)
        on_loop(s, s.agent._lock.acquire())  # the agent held, as a lifecycle command holds it
        s.pedals.sweep(FBV_HEEL)
        until(lambda: s.agent._midi_snapping, what="the silencing to wait")
        config = json.loads(json.dumps(s.save.config))
        config.pop(AGENT_BINDINGS)
        s.save.write_config("electric_board", config)
        on_loop(s, s.agent._midi_sync())
        assert not any("silence" in b for b in midi_health(s)["bindings"])

        async def release():
            s.agent._lock.release()

        on_loop(s, release())
        until(lambda: not s.agent._midi_snapping, what="the silencing to end")
        assert not any(c[:3] == ("set_parameter", "vocal_send", "gain") for c in s.rig.calls)


# --------------------------------------------------------------------------- #
# #210: each pedal linked to Sushi's MIDI input, said in /health
# --------------------------------------------------------------------------- #

def opened_links(s):
    return [port.link for port in s.pedals.ports]


def test_the_pedal_is_linked_to_sushi_at_the_start_and_after_a_restart(mapped):
    """A rig whose map has Sushi sweep something on the board: every listener
    the agent starts asks its port to link the board to Sushi's input 0,
    and /health says it is linked, per feed, with why."""
    listening(mapped)
    until(lambda: midi_health(mapped)["feeds"][0]["linked_to_sushi"] is True, what="the link")
    feed = midi_health(mapped)["feeds"][0]
    assert feed["link"].startswith("linked by the agent") and feed["link_wanted"] is True, feed
    assert opened_links(mapped) == [0]
    assert ask(mapped, "POST", "/rig/restart", {})[0] == 200  # a new Sushi
    listening(mapped)
    assert opened_links(mapped) == [0, 0], "the restarted rig's listener links again"
    until(lambda: midi_health(mapped)["feeds"][0]["linked_to_sushi"] is True, what="the link")
    # A switch's own stop and start of the listener: test_agent_midi.py.


def test_a_pedal_that_cannot_be_linked_says_not_linked_and_why(mapped):
    listening(mapped)
    mapped.pedals.sushi = False  # Sushi's input gone from the sequencer's list
    until(lambda: midi_health(mapped)["feeds"][0]["linked_to_sushi"] is False, what="unlinked")
    feed = midi_health(mapped)["feeds"][0]
    assert feed["linked_to_sushi"] is False and "no ALSA MIDI input called 'Sushi'" in feed["link"], feed
    mapped.pedals.sushi = True  # Sushi's input appears: the port says so on its next read
    until(lambda: midi_health(mapped)["feeds"][0]["linked_to_sushi"] is True, what="the link")
    mapped.pedals.plugged = False  # hot-unplugged: the link goes with the board
    until(lambda: midi_health(mapped)["feeds"][0]["linked_to_sushi"] is False, what="unlinked")
    assert "not plugged in" in midi_health(mapped)["feeds"][0]["link"]
    mapped.pedals.plugged = True  # hot-plugged: linked again
    until(lambda: midi_health(mapped)["feeds"][0]["linked_to_sushi"] is True, what="relinked")


def test_a_pedal_sushi_maps_nothing_of_is_not_linked_until_an_assignment_needs_it(served):
    """#210's review: the board on a rig with no map steps rigs and nothing
    else, so it is not linked, and /health says why. A volume assigned live
    links it; taken off again, the agent's own link comes down, and
    /health says what ALSA has, not what the plan said."""
    sushi = LiveCC(served.rig)
    listening(served)
    feed = midi_health(served)["feeds"][0]
    assert feed["linked_to_sushi"] is False and feed["link_wanted"] is False, feed
    assert "not written for" in feed["link"] or "play nothing of it" in feed["link"], feed
    assert served.pedals.links == {} and opened_links(served) == [None]
    assert assign(served, control="pedal", volume="vocal")[1]["how"] == "live"
    until(lambda: midi_health(served)["feeds"][0]["linked_to_sushi"] is True, what="the link")
    assert served.pedals.links == {0: "agent"} and opened_links(served)[-1] == 0
    assert assign(served, control="pedal", none=True)[1]["how"] == "live"
    assert sushi.held == []
    until(lambda: midi_health(served)["feeds"][0]["linked_to_sushi"] is False, what="unlinked")
    assert served.pedals.links == {}, "the agent's own link is taken down"
    assert midi_health(served)["feeds"][0]["link_wanted"] is False


def test_a_link_made_by_hand_is_said_and_never_taken_down(served):
    served.pedals.links[0] = "hand"  # aconnect, before the agent looked
    listening(served)
    until(lambda: midi_health(served)["feeds"][0]["linked_to_sushi"] is True, what="the hand link said")
    feed = midi_health(served)["feeds"][0]
    assert "not by this agent" in feed["link"] and feed["link_wanted"] is False, feed
    LiveCC(served.rig)
    assert assign(served, control="pedal", volume="vocal")[1]["how"] == "live"
    assert assign(served, control="pedal", none=True)[1]["how"] == "live"
    listening(served)
    assert served.pedals.links == {0: "hand"}
    assert midi_health(served)["feeds"][0]["linked_to_sushi"] is True


# --------------------------------------------------------------------------- #
# #210: Sushi's mappings applied live, where the connection can, else a restart
# --------------------------------------------------------------------------- #

class LiveCC:
    """A Sushi connection that maps CCs live, as `Live.connect_cc` and its
    siblings are meant to on a real Sushi (unverified there): `held` is
    Sushi's own list, `fail` makes a connect fail, and `ignore` makes Sushi
    accept a connect and not list it (the read-back's case)."""

    def __init__(self, rig, start=()):
        self.held = [dict(m) for m in start]
        self.calls: list = []
        self.fail = None
        self.ignore = False
        self.made_then_failed = False  # a connect Sushi makes, then fails to say it made
        self.stuck = False  # a disconnect that takes nothing off
        self.disconnect_fails = None  # a disconnect that raises this, taking nothing off
        self.disconnect_fails_after = None  # a disconnect that takes it off, then raises this
        self.read_fails = None  # a read of Sushi's list that raises this
        self.skew = 0.0  # Sushi holds each connect's ranges this far off
        # Sushi 1.3.0 lists a range by its whole part (static_cast<int> in
        # midi_controller.cpp:59-60; seen on the real binary, 2026-12-08).
        self.whole = False
        rig.connect_cc, rig.disconnect_cc, rig.cc_connections = self.connect, self.disconnect, self.read

    @staticmethod
    def key(m):
        return (m["plugin_name"], m["parameter_name"], m["cc_number"], m.get("port", 0), m.get("channel"))

    def connect(self, controller, mapping):
        self.calls.append(("connect", mapping["plugin_name"], mapping["cc_number"]))
        if self.made_then_failed:
            self.held.append(dict(mapping))
            raise RuntimeError("Sushi did not confirm")
        if self.fail:
            raise RuntimeError(self.fail)
        if not self.ignore:
            self.held.append(dict(mapping, min_range=mapping["min_range"] + self.skew))

    @staticmethod
    def place(m):
        return (m["plugin_name"], m["cc_number"], m.get("port", 0), m.get("channel"))

    def disconnect(self, controller, mapping):
        self.calls.append(("disconnect", mapping["plugin_name"], mapping["cc_number"]))
        if self.disconnect_fails:
            raise RuntimeError(self.disconnect_fails)
        if not self.stuck:
            # As Sushi 1.3.0 does (#425, test_cc_siblings_sushi.py): every
            # mapping of the processor on that input, CC and channel goes,
            # whatever its parameter.
            self.held = [m for m in self.held if self.place(m) != self.place(mapping)]
        if self.disconnect_fails_after:
            raise RuntimeError(self.disconnect_fails_after)

    def read(self, controller):
        if self.read_fails:
            raise RuntimeError(self.read_fails)
        if self.whole:
            return [dict(m, min_range=float(int(m["min_range"])), max_range=float(int(m["max_range"])))
                    for m in self.held]
        return [dict(m) for m in self.held]


def midi_of_midi_route(s):
    return ask(s, "GET", "/midi")[1]


def test_a_pedal_on_a_volume_plays_now_where_sushi_takes_the_mapping_live(served):
    """With a connection that maps CCs live, the volume's cc_mapping goes to
    Sushi at once, the running config records it (and the agent's heel
    binding beside it), the listener serves the heel now, and /midi says the
    running map is not behind the file."""
    sushi = LiveCC(served.rig)
    listening(served)
    status, body = assign(served, control="pedal", volume="vocal")
    assert status == 200 and body["how"] == "live" and body["offer"] is None, body
    assert "not yet heard on a real Sushi" in body["note"]
    assert sushi.calls == [("connect", "vocal_send", 7)]
    (mapping,) = served.save.config["midi"]["cc_mappings"]
    assert (mapping["plugin_name"], mapping["parameter_name"], mapping["cc_number"]) == ("vocal_send", "gain", 7)
    assert served.save.config["host_config"]["midi_inputs"] == 1
    until(lambda: any("silence vocal" in b for b in midi_health(served)["bindings"]), what="the heel binding")
    assert midi_of_midi_route(served)["behind"] == {"midi": False, "agent": False, "ranges": False, "curve": False, "unconfirmed": None, "restart": False}
    # Taken off again: disconnected live, and the config says so.
    status, body = assign(served, control="pedal", none=True)
    assert status == 200 and body["how"] == "live", body
    assert sushi.calls[-1] == ("disconnect", "vocal_send", 7) and sushi.held == []
    assert not (served.save.config.get("midi") or {}).get("cc_mappings")


def test_a_mapping_sushi_will_not_take_live_falls_back_to_the_restart_offer(served):
    sushi = LiveCC(served.rig)
    sushi.fail = "Sushi refused: no such parameter"
    listening(served)
    running_before = json.loads(json.dumps(served.save.config))
    status, body = assign(served, control="pedal", volume="vocal")
    assert status == 200 and body["how"] == "restart" and body["offer"] == "restart", body
    live = [r for r in body["why"] if r["code"] == "midi_live"]
    assert live and "Sushi refused: no such parameter" in live[0]["detail"], body["why"]
    assert served.save.config == running_before, "the running config still says what Sushi loaded"
    assert rig_midi(served) == {"controller": "fbv", "controls": [{"control": "pedal", "volume": "vocal"}]}
    assert midi_of_midi_route(served)["behind"] == {"midi": True, "agent": True, "ranges": False, "curve": False, "unconfirmed": None, "restart": True}
    assert ask(served, "POST", "/rig/restart")[0] == 200
    assert midi_of_midi_route(served)["behind"] == {"midi": False, "agent": False, "ranges": False, "curve": False, "unconfirmed": None, "restart": False}


def test_a_mapping_sushi_accepts_and_does_not_list_is_undone_and_a_restart(served):
    """The read-back is what tells a call Sushi took and ignored from one it
    honoured: not there, so undone and answered as the restart."""
    sushi = LiveCC(served.rig)
    sushi.ignore = True
    listening(served)
    status, body = assign(served, control="pedal", volume="vocal")
    assert status == 200 and body["how"] == "restart", body
    assert any("does not show the change" in r["detail"] for r in body["why"] if r["code"] == "midi_live")
    assert sushi.calls == [("connect", "vocal_send", 7), ("disconnect", "vocal_send", 7)]


def test_a_change_of_ranges_alone_goes_live(served):
    """#210's review: the same mapping with other ranges is a remove and an
    add of it. Sushi's list showing the new ranges is the change made, not
    the old mapping "still there". A volume whose channel's level was moved
    in the file (a blend turned round was the example until #267 made a
    blend the agent's): the next assignment takes its range live with it."""
    sushi = LiveCC(served.rig)
    listening(served)
    assert assign(served, control="pedal", volume="vocal")[1]["how"] == "live"
    (before,) = [(m["min_range"], m["max_range"]) for m in sushi.held]
    path = served.save.root / "config" / "rigs" / f"{RIG}.yaml"
    path.write_text(path.read_text().replace("level: -6.0", "level: -3.0"))
    status, body = assign(served, control="a", mute="board")
    assert status == 200 and body["how"] == "live", body
    (after,) = [(m["min_range"], m["max_range"]) for m in sushi.held]
    assert after != before and after[1] == round(level_to_gain(-3.0), 6), (before, after)
    (mapping,) = served.save.config["midi"]["cc_mappings"]
    assert (mapping["min_range"], mapping["max_range"]) == after


def test_a_volume_goes_live_where_sushi_lists_its_ranges_as_whole_numbers(served):
    """Sushi 1.3.0 lists a mapping's ranges by their whole part (a volume's
    0.51-0.79 as 0-0): what it lists is the mapping, so live, not "not there"
    and a restart."""
    sushi = LiveCC(served.rig)
    sushi.whole = True
    listening(served)
    status, body = assign(served, control="pedal", volume="vocal")
    assert status == 200 and body["how"] == "live", body
    assert sushi.calls == [("connect", "vocal_send", 7)]
    (held,) = sushi.held
    assert 0 < held["min_range"] < held["max_range"] < 1, "the volume's ranges are fractional"
    status, body = assign(served, control="pedal", none=True)
    assert status == 200 and body["how"] == "live", body
    assert sushi.held == []


def test_a_change_of_ranges_alone_goes_live_where_sushi_lists_them_as_whole_numbers(served):
    """The old range and the new list alike (0-0): Sushi listing one entry
    is the change made."""
    sushi = LiveCC(served.rig)
    sushi.whole = True
    listening(served)
    assert assign(served, control="pedal", volume="vocal")[1]["how"] == "live"
    (before,) = [(m["min_range"], m["max_range"]) for m in sushi.held]
    path = served.save.root / "config" / "rigs" / f"{RIG}.yaml"
    path.write_text(path.read_text().replace("level: -6.0", "level: -3.0"))
    status, body = assign(served, control="a", mute="board")
    assert status == 200 and body["how"] == "live", body
    (after,) = [(m["min_range"], m["max_range"]) for m in sushi.held]
    assert after != before and after[1] == round(level_to_gain(-3.0), 6), (before, after)


def test_an_old_range_left_on_where_sushi_lists_whole_numbers_is_still_there(served):
    """A disconnect that takes nothing off leaves two entries that list
    alike: the second is the old mapping, still there, so a restart."""
    sushi = LiveCC(served.rig)
    sushi.whole = True
    listening(served)
    assert assign(served, control="pedal", volume="vocal")[1]["how"] == "live"
    path = served.save.root / "config" / "rigs" / f"{RIG}.yaml"
    path.write_text(path.read_text().replace("level: -6.0", "level: -3.0"))
    sushi.stuck = True
    status, body = assign(served, control="a", mute="board")
    assert status == 200 and body["how"] == "restart", body
    assert any("still there" in r["detail"] for r in body["why"] if r["code"] == "midi_live"), body["why"]


def test_an_old_range_left_on_where_sushi_lists_whole_numbers_marks_the_running_config_after_the_undo(served):
    """Review of #337: the same steps, then the undo, whose disconnect takes
    nothing off either. Sushi then lists three mappings of CC 7 to the
    volume, all 0-0, where the running config has one: two are not in it,
    so the config is marked unconfirmed and the next switch restarts. Each
    listed entry counts for one of the config's mappings at most, as for
    the change itself; "any match" let every 0-0 entry pass as the one."""
    from sushi_rig.rigfile import MIDI_UNCONFIRMED

    sushi = LiveCC(served.rig)
    sushi.whole = True
    listening(served)
    assert assign(served, control="pedal", volume="vocal")[1]["how"] == "live"
    path = served.save.root / "config" / "rigs" / f"{RIG}.yaml"
    path.write_text(path.read_text().replace("level: -6.0", "level: -3.0"))
    sushi.stuck = True
    status, body = assign(served, control="a", mute="board")
    assert status == 200 and body["how"] == "restart", body
    assert [m["cc_number"] for m in sushi.held] == [7, 7, 7], sushi.held
    said = served.save.config.get(MIDI_UNCONFIRMED)
    assert said and "not the running config's" in said and "there and not in it" in said, served.save.config
    assert midi_of_midi_route(served)["behind"]["unconfirmed"] == said


def test_an_undo_sushi_refuses_marks_the_running_config_unconfirmed(served):
    """Review of #337: Sushi takes a connect and does not list it, so it is
    undone, and the undo's disconnect fails. Its list then reads as the
    running config's (nothing), but a list of whole numbers cannot say a
    mapping is not there with other ranges, so a failed undo leaves Sushi's
    mappings not known: marked, and the next switch restarts."""
    from sushi_rig.rigfile import MIDI_UNCONFIRMED

    sushi = LiveCC(served.rig)
    sushi.ignore = True
    sushi.disconnect_fails = "Sushi refused the disconnect"
    listening(served)
    status, body = assign(served, control="pedal", volume="vocal")
    assert status == 200 and body["how"] == "restart", body
    assert sushi.calls == [("connect", "vocal_send", 7), ("disconnect", "vocal_send", 7)]
    said = served.save.config.get(MIDI_UNCONFIRMED)
    assert said and "Sushi refused the disconnect" in said, served.save.config
    assert midi_of_midi_route(served)["behind"]["unconfirmed"] == said


@pytest.mark.parametrize("whole", [False, True], ids=["exact", "whole-numbers"])
def test_a_remove_that_fails_taking_nothing_off_is_not_connected_again(served, whole):
    """#233 (3): taking a mapping off live, the disconnect fails and Sushi
    still has the mapping. The undo connected it again, and Sushi 1.3.0
    connects a second of the same (`MidiDispatcher::connect_cc_to_parameter`
    appends, midi_dispatcher.cpp:177, read, not run): two where the running
    config says one. Sushi's list, read before the undo, says it is still
    there, so it is left as it is: one, and Sushi known."""
    sushi = LiveCC(served.rig)
    # As Sushi 1.3.0 lists them, a volume's fractional ranges read as 0-0:
    # still there by `cc_held_as`, not by `cc_same` (#424's review).
    sushi.whole = whole
    listening(served)
    assert assign(served, control="pedal", volume="vocal")[1]["how"] == "live"
    running_before = json.loads(json.dumps(served.save.config))
    sushi.disconnect_fails = "Sushi refused the disconnect"
    status, body = assign(served, control="pedal", none=True)
    assert status == 200 and body["how"] == "restart", body
    assert sushi.calls == [("connect", "vocal_send", 7), ("disconnect", "vocal_send", 7)], sushi.calls
    assert [m["cc_number"] for m in sushi.held] == [7], "one, not a second connected over it"
    assert served.save.config == running_before
    assert midi_of_midi_route(served)["behind"]["unconfirmed"] is None


def test_a_remove_that_takes_it_off_and_then_fails_is_connected_again(served):
    """The other side of #233 (3): the disconnect took the mapping off and
    then failed. Sushi's list says it is gone, so the undo connects it
    again, and Sushi is back as the running config says."""
    sushi = LiveCC(served.rig)
    listening(served)
    assert assign(served, control="pedal", volume="vocal")[1]["how"] == "live"
    sushi.disconnect_fails_after = "Sushi did not confirm the disconnect"
    status, body = assign(served, control="pedal", none=True)
    assert status == 200 and body["how"] == "restart", body
    assert sushi.calls == [("connect", "vocal_send", 7), ("disconnect", "vocal_send", 7),
                           ("connect", "vocal_send", 7)], sushi.calls
    assert [m["cc_number"] for m in sushi.held] == [7]
    assert midi_of_midi_route(served)["behind"]["unconfirmed"] is None


def test_a_remove_that_fails_with_sushis_list_unreadable_is_left_and_not_known(served):
    """#233 (3): the disconnect fails and Sushi's list cannot be read, so
    whether the mapping came off is not known: it is not connected again
    (that could make two), and the running config is marked for the
    restart, saying why."""
    from sushi_rig.rigfile import MIDI_UNCONFIRMED

    sushi = LiveCC(served.rig)
    listening(served)
    assert assign(served, control="pedal", volume="vocal")[1]["how"] == "live"
    sushi.disconnect_fails = "Sushi refused the disconnect"
    sushi.read_fails = "Sushi did not answer"
    status, body = assign(served, control="pedal", none=True)
    assert status == 200 and body["how"] == "restart", body
    assert sushi.calls == [("connect", "vocal_send", 7), ("disconnect", "vocal_send", 7)], sushi.calls
    said = served.save.config.get(MIDI_UNCONFIRMED)
    assert said and "came off is not known" in said and "Sushi did not answer" in said, said


def test_a_remove_that_fails_where_sushi_lists_an_unnamed_mapping_on_its_cc_is_left_and_not_known(served):
    """#424's review (L1): Sushi's list names a parameter it cannot read
    "parameter N" (`live.read_live_cc`), so the mapping still on may list
    so, and not match by name. One on the same CC, input and channel that
    is unnamed is not reconnected over: it is left, and said not known."""
    from sushi_rig.rigfile import MIDI_UNCONFIRMED

    sushi = LiveCC(served.rig)
    listening(served)
    assert assign(served, control="pedal", volume="vocal")[1]["how"] == "live"
    sushi.disconnect_fails = "Sushi refused the disconnect"
    named = sushi.read
    sushi.read = lambda controller: [dict(m, parameter_name="parameter 3") for m in named(controller)]
    served.rig.cc_connections = sushi.read
    status, body = assign(served, control="pedal", none=True)
    assert status == 200 and body["how"] == "restart", body
    assert sushi.calls == [("connect", "vocal_send", 7), ("disconnect", "vocal_send", 7)], sushi.calls
    said = served.save.config.get(MIDI_UNCONFIRMED)
    assert said and "came off is not known" in said and "parameter 3" in said, said


def test_an_unnamed_mapping_is_alike_only_on_the_same_cc_input_and_channel():
    from sushi_rig.agent import cc_unnamed_alike

    m = {"plugin_name": "vocal_send", "parameter_name": "gain", "cc_number": 7, "port": 0, "channel": "all",
         "min_range": 0.5, "max_range": 0.8, "mode": "absolute"}
    assert cc_unnamed_alike(m, dict(m, parameter_name="parameter 3"))
    assert cc_unnamed_alike(m, dict(m, plugin_name="processor 12"))
    assert not cc_unnamed_alike(m, dict(m)), "named: `cc_held_as` says"
    assert not cc_unnamed_alike(m, dict(m, parameter_name="parameter 3", cc_number=11))
    assert not cc_unnamed_alike(m, dict(m, parameter_name="parameter 3", port=1))
    assert not cc_unnamed_alike(m, dict(m, parameter_name="parameter 3", channel=2))
    assert not cc_unnamed_alike(m, dict(m, parameter_name="parameter 3x"))
    # #431's review: the parameter unnamed, the processor named and another.
    assert not cc_unnamed_alike(m, dict(m, plugin_name="other", parameter_name="parameter 3"))
    assert cc_unnamed_alike(m, dict(m, plugin_name="processor 12", parameter_name="parameter 3"))


def test_sushis_list_of_whole_number_ranges_is_read_as_sushi_writes_it():
    """`cc_disagreement` over a list as Sushi 1.3.0 gives it (pure)."""
    from sushi_rig.agent import cc_disagreement

    volume = {"plugin_name": "vocal_send", "parameter_name": "gain", "cc_number": 7, "port": 0,
              "channel": "all", "min_range": 0.513889, "max_range": 0.791667, "mode": "absolute"}
    listed = dict(volume, min_range=0.0, max_range=0.0)
    louder = dict(volume, min_range=0.534722, max_range=0.8125)
    assert cc_disagreement([listed], [volume], []) == []
    assert cc_disagreement([listed], [louder], [volume]) == []
    assert cc_disagreement([listed, listed], [louder], [volume]) == [
        "cc 7 to vocal_send's gain [0.513889, 0.791667] still there"]
    assert cc_disagreement([], [volume], []) == ["cc 7 to vocal_send's gain [0.513889, 0.791667] not there"]
    full = dict(volume, min_range=0.0, max_range=1.0)
    assert cc_disagreement([full], [volume], []) != [], "a whole part that differs is not the mapping"
    assert cc_disagreement([listed], [volume], [], exact=True) == []
    assert cc_disagreement([listed, full], [volume], [], exact=True) == [
        "cc 7 to vocal_send's gain [0.0, 1.0] there and not in it"]


def test_a_blends_swap_and_its_undo_go_live(served):
    """#222: Swap from the page, live; its Undo turns the heel and toe back,
    live too. A blend is the agent's binding (#267), so each step is the
    running config's `_midi_agent` and the listener re-planned: Sushi is
    asked to map nothing, whatever its connection can do."""
    sushi = LiveCC(served.rig)
    listening(served)

    def heel_first():
        (blend,) = [b for b in served.save.config.get("_midi_agent") or [] if "blend" in b]
        return blend["sends"]

    def served_blend():
        return [b for b in midi_health(served)["bindings"] if "blend" in b]

    status, body = assign(served, control="pedal", blend=["board", "vocal"])
    assert status == 200 and body["how"] == "live", body
    assert "only the agent's bindings changed" in body["note"]
    assert heel_first() == ["board_send", "vocal_send"], "board at the heel, vocal at the toe"
    until(lambda: any("blend board and vocal" in b for b in served_blend()), what="the blend served")
    status, body = assign(served, control="pedal", blend=["vocal", "board"])
    assert status == 200 and body["how"] == "live" and body["change"]["swapped"] is True, body
    assert heel_first() == ["vocal_send", "board_send"]
    until(lambda: any("blend vocal and board" in b for b in served_blend()), what="the swap served")
    status, body = ask(served, "POST", "/undo", {"restart": False})
    assert status == 200 and body["said"] == "Undone: pedal", body
    assert heel_first() == ["board_send", "vocal_send"]
    assert sushi.calls == [] and not (served.save.config.get("midi") or {}).get("cc_mappings")


# --------------------------------------------------------------------------- #
# A blend's cuffs (#222): `fades` beside `blend` in the same route
# --------------------------------------------------------------------------- #

CUFFS = {"board": [0, 60], "vocal": [30, 100]}


def blend_binding(s):
    (blend,) = [b for b in s.save.config.get(AGENT_BINDINGS) or [] if "blend" in b]
    return blend


def test_a_blends_cuffs_from_the_page_play_at_once_and_one_undo_takes_them_back(served):
    """The cuffs are the agent's binding alone: written to the file in
    place, the running config's `_midi_agent` carries them, the listener is
    re-planned and the pedal plays the new curve, with no restart and
    nothing asked of Sushi's mappings. One change, one Undo."""
    from sushi_rig import midi_listener

    sushi = LiveCC(served.rig)
    listening(served)
    assert assign(served, control="pedal", blend=["board", "vocal"])[1]["how"] == "live"
    assert "fades" not in blend_binding(served)
    before = rig_text(served)
    status, body = assign(served, control="pedal", blend=["board", "vocal"], fades=CUFFS)
    assert status == 200 and body["how"] == "live" and body["takes_effect"] == "now", body
    assert body["change"]["fades"] == CUFFS and body["change"]["fades_was"] is None, body["change"]
    assert body["change"]["swapped"] is False and body["change"]["moved"] is None
    assert "fading board 0-60%, vocal 30-100%" in body["note"]
    assert rig_midi(served)["controls"] == [{"control": "pedal", "blend": ["board", "vocal"], "fades": CUFFS}]
    assert rig_text(served).startswith(before.split("midi:")[0]), "the rest of the file as it was"
    assert blend_binding(served)["fades"] == [[0, 60], [30, 100]]
    assert served.lifecycle.calls == [] and sushi.calls == []
    assert body["assignments"]["controls"][0]["fades"] == CUFFS
    # The pedal plays the cuffs: at 20% of the travel, the vocal (the toe
    # channel, from 30%) is silent and the board already fading.
    listening(served)
    binding = blend_binding(served)
    served.rig.calls.clear()
    served.pedals.sweep(25)
    expected = midi_listener.blend_gains(25, binding["levels"], binding["heel"], binding["toe"],
                                         binding["fades"])
    assert expected[1] == 0.0 and 0.0 < expected[0] < binding["levels"][0]
    until(lambda: [c[1:] for c in served.rig.calls if c[0] == "set_parameter" and c[2] == "gain"][-2:]
          == [("board_send", "gain", expected[0]), ("vocal_send", "gain", expected[1])],
          what="the pedal to set both sends on the cuffed curve")
    # One Undo takes the cuffs back, live.
    status, body = ask(served, "POST", "/undo", {"restart": False})
    assert status == 200 and body["said"] == "Undone: pedal", body
    assert rig_midi(served)["controls"] == [{"control": "pedal", "blend": ["board", "vocal"]}]
    assert "fades" not in blend_binding(served)
    assert midi_of_midi_route(served)["behind"]["restart"] is False


def gain_sets(s):
    return [c[1:] for c in s.rig.calls if c[0] == "set_parameter" and c[2] == "gain"]


def test_cuffs_moved_reach_a_pedal_at_rest_on_the_new_curve(served):
    """The pedal at CC 64, both channels about 3 dB down; the cuffs moved
    to board [0, 40] and vocal [70, 100], a gap where the pedal rests: both
    sends land silent, heel channel first, without the pedal moving, through
    the pedal's own task (`_midi_snap`)."""
    from sushi_rig import midi_listener

    listening(served)
    assert assign(served, control="pedal", blend=["board", "vocal"])[1]["how"] == "live"
    listening(served)
    served.pedals.sweep(64)
    even = blend_binding(served)
    at_rest = midi_listener.blend_gains(64, even["levels"], even["heel"], even["toe"])
    until(lambda: gain_sets(served)[-2:] == [("board_send", "gain", at_rest[0]), ("vocal_send", "gain", at_rest[1])],
          what="the pedal at rest on the even curve")
    assert 0.0 < at_rest[0] and 0.0 < at_rest[1]
    served.rig.calls.clear()
    status, body = assign(served, control="pedal", blend=["board", "vocal"],
                          fades={"board": [0, 40], "vocal": [70, 100]})
    assert status == 200 and body["how"] == "live", body
    until(lambda: gain_sets(served)[-2:] == [("board_send", "gain", 0.0), ("vocal_send", "gain", 0.0)],
          what="both sends silent in the gap, the pedal not moved")
    # A Swap plays the mirror at once too: the pedal at 64 is x = 0.504,
    # vocal now the heel channel over [0, 30], board the toe over [60, 100].
    served.rig.calls.clear()
    status, body = assign(served, control="pedal", blend=["vocal", "board"])
    assert status == 200 and body["how"] == "live", body
    until(lambda: gain_sets(served)[-2:] == [("vocal_send", "gain", 0.0), ("board_send", "gain", 0.0)],
          what="the swapped curve set at the pedal's rest, vocal's send first")


def test_cuffs_moved_before_the_pedal_was_heard_send_nothing(served):
    listening(served)
    assert assign(served, control="pedal", blend=["board", "vocal"])[1]["how"] == "live"
    served.rig.calls.clear()
    status, body = assign(served, control="pedal", blend=["board", "vocal"], fades=CUFFS)
    assert status == 200 and body["how"] == "live", body
    time.sleep(0.5)
    assert gain_sets(served) == [], "no value seen: nothing to play"


MIRRORED = {"vocal": [0, 70], "board": [40, 100]}


def test_swap_mirrors_each_channels_cuffs_and_even_writes_none(served):
    """Turned round, each channel's span is mirrored, [100 - to, 100 -
    from], so the crossfade is the mirror image of what it was: board
    fading out over [0, 60] at the heel fades in over [40, 100] at the toe.
    (Until the review of PR #272 a Swap kept the numbers, which turned a
    gap into an overlap.) Even, both at [0, 100], takes the key out of the
    file."""
    listening(served)
    assert assign(served, control="pedal", blend=["board", "vocal"], fades=CUFFS)[0] == 200
    status, body = assign(served, control="pedal", blend=["vocal", "board"])
    assert status == 200 and body["how"] == "live" and body["change"]["swapped"] is True, body
    assert body["change"]["fades_was"] == CUFFS and body["change"]["fades"] == MIRRORED, body["change"]
    assert rig_midi(served)["controls"] == [{"control": "pedal", "blend": ["vocal", "board"], "fades": MIRRORED}]
    assert blend_binding(served)["fades"] == [[0, 70], [40, 100]], "the heel channel's first, as sends are"
    # Swapped back, the numbers the file had.
    assert assign(served, control="pedal", blend=["board", "vocal"])[1]["change"]["fades"] == CUFFS
    assert assign(served, control="pedal", blend=["vocal", "board"])[0] == 200
    status, body = assign(served, control="pedal", blend=["vocal", "board"],
                          fades={"vocal": [0, 100], "board": [0, 100]})
    assert status == 200 and body["how"] == "live" and body["change"]["fades"] is None, body
    assert "fading even" in body["note"]
    assert rig_midi(served)["controls"] == [{"control": "pedal", "blend": ["vocal", "board"]}]
    assert "fades" not in blend_binding(served)
    assert assign(served, control="pedal", blend=["vocal", "board"],
                  fades={"vocal": [0, 100], "board": [0, 100]})[1]["how"] == "unchanged"


def test_cuffs_another_change_would_not_keep_are_dropped_with_the_blend():
    from sushi_rig.rigedit import with_assignment

    raw = {"midi": {"controller": "fbv", "controls": [
        {"control": "pedal", "blend": ["board", "vocal"], "fades": dict(CUFFS)}]}}
    asked = {"control": "pedal", "binding": "blend", "target": ["board", "keys"], "controller": None}
    other, said = with_assignment(raw, "fbv", asked)
    assert other["midi"]["controls"] == [{"control": "pedal", "blend": ["board", "keys"]}]
    assert said["fades"] is None and said["fades_was"] == CUFFS
    bare = {"midi": {"controller": "fbv", "controls": [{"control": "pedal", "blend": ["board", "vocal"]}]}}
    one, _ = with_assignment(bare, "fbv", dict(asked, target=["board", "vocal"], fades={"vocal": [30, 100]}))
    assert one["midi"]["controls"][0]["fades"] == {"board": [0, 100], "vocal": [30, 100]}, \
        "both channels written, in the blend's order, once either is not even"


def test_cuffs_for_one_channel_keep_the_other_channels_own():
    """A request naming one channel's fades leaves the other's as the file
    has them (the review of PR #272: it was reset to the whole travel)."""
    from sushi_rig.rigedit import with_assignment

    raw = {"midi": {"controller": "fbv", "controls": [
        {"control": "pedal", "blend": ["clean", "lead"], "fades": {"clean": [0, 40], "lead": [60, 100]}}]}}
    asked = {"control": "pedal", "binding": "blend", "target": ["clean", "lead"], "controller": None,
             "fades": {"clean": [0, 50]}}
    out, said = with_assignment(raw, "fbv", asked)
    assert out["midi"]["controls"][0]["fades"] == {"clean": [0, 50], "lead": [60, 100]}
    assert said["fades"] == {"clean": [0, 50], "lead": [60, 100]}
    # Swapped with one channel named: the other's mirrored, the named one as asked.
    out, said = with_assignment(raw, "fbv", dict(asked, target=["lead", "clean"], fades={"clean": [50, 100]}))
    assert said["swapped"] is True
    assert out["midi"]["controls"][0]["fades"] == {"lead": [0, 40], "clean": [50, 100]}


def test_a_swapped_blend_at_x_is_the_original_at_the_other_end():
    """The mirror, on the curve itself: the swapped blend's heel channel at x
    is the original's toe channel at 1 - x, and the other way round."""
    from sushi_rig import midi_listener
    from sushi_rig.rigedit import mirrored_fade

    for board, vocal in (([0, 60], [30, 100]), ([0, 40], [70, 100]), ([10, 50], [20, 90]), ([0, 100], [0, 100])):
        original = (board, vocal)  # board at the heel
        swapped = (mirrored_fade(vocal), mirrored_fade(board))  # vocal at the heel
        for step in range(101):
            x = step / 100
            b_heel, v_toe = midi_listener.blend_db(x, original)
            v_heel, b_toe = midi_listener.blend_db(1 - x, swapped)
            assert v_heel == pytest.approx(v_toe, abs=1e-9) and b_toe == pytest.approx(b_heel, abs=1e-9), (board, vocal, x)
    assert mirrored_fade([0, 40]) == [60, 100] and mirrored_fade([60, 0]) == [60, 0], "a bad span is left to the compiler"


@pytest.mark.parametrize("fades, status, said", [
    ({"board": [60, 20]}, 409, "board's fade must be \\[from, to\\]"),
    ({"board": [0, 120]}, 409, "from 0 to 100"),
    ({"keys": [0, 50]}, 409, "fades names 'keys', which is not one of the blend's two channels"),
    ({"board": [0, 60.5]}, 400, "fades must be {channel: \\[from, to\\]}"),
    ({"board": "half"}, 400, "fades must be"),
    ([[0, 60], [30, 100]], 400, "fades must be"),
])
def test_bad_cuffs_are_refused_and_nothing_is_written(served, fades, status, said):
    listening(served)
    assert assign(served, control="pedal", blend=["board", "vocal"])[0] == 200
    before, running = rig_text(served), json.loads(json.dumps(served.save.config))
    answer_status, body = assign(served, control="pedal", blend=["board", "vocal"], fades=fades)
    assert answer_status == status, body
    assert re.search(said, body.get("reason") or body.get("error") or json.dumps(body)), body
    assert rig_text(served) == before and served.save.config == running


def test_fades_beside_anything_but_a_blend_are_refused_as_the_wrong_shape(served):
    status, body = assign(served, control="pedal", volume="vocal", fades=CUFFS)
    assert status == 400 and "fades go with a blend, not a volume" in json.dumps(body), body
    assert assign(served, control="pedal", blend=["board", "vocal"], fades=CUFFS)[0] == 200
    before = rig_text(served)
    status, body = assign(served, control="pedal", none=True, fades=CUFFS)
    assert status == 400 and 'fades go with a blend, not with \\"none\\": true' in json.dumps(body), body
    assert rig_text(served) == before


def test_another_control_taking_the_blend_says_its_cuffs_were_dropped(served):
    assert assign(served, control="pedal", blend=["board", "vocal"], fades=CUFFS)[0] == 200
    status, body = assign(served, control="wah", blend=["board", "vocal"])
    assert status == 200, body
    assert body["change"]["replaced"] == [{"control": "pedal", "blend": ["board", "vocal"], "fades": CUFFS}]
    assert "(pedal came off it, and its cuffs, board 0-60%, vocal 30-100%, were dropped)" in body["note"]
    assert rig_midi(served)["controls"] == [{"control": "wah", "blend": ["board", "vocal"]}]


def test_cuffs_wait_for_a_busy_agent_as_every_assignment_does(served):
    """Behind the lifecycle lock: refused as busy while a lifecycle command
    holds the agent, nothing written; taken once it is free."""
    listening(served)
    assert assign(served, control="pedal", blend=["board", "vocal"])[0] == 200
    before = rig_text(served)
    on_loop(served, served.agent._lock.acquire())
    served.agent.busy = "switch"
    try:
        status, body = assign(served, control="pedal", blend=["board", "vocal"], fades=CUFFS)
    finally:
        async def release():
            served.agent.busy = None
            served.agent._lock.release()

        on_loop(served, release())
    assert status == 409 and body["code"] == "busy", body
    assert rig_text(served) == before
    status, body = assign(served, control="pedal", blend=["board", "vocal"], fades=CUFFS)
    assert status == 200 and body["how"] == "live", body


def test_cuffs_edited_by_hand_say_ranges_changed_and_offer_the_restart(served):
    """A hand edit of `fades:` is the agent's half alone, as a blended
    channel's `level:` is: **Ranges changed**, with the restart."""
    from sushi_rig.agent import BLEND_SCALE, map_behind

    assert "fades" in BLEND_SCALE
    listening(served)
    assert assign(served, control="pedal", blend=["board", "vocal"])[1]["how"] == "live"
    path = served.save.root / "config" / "rigs" / f"{RIG}.yaml"
    raw = yaml.safe_load(path.read_text())
    raw["midi"]["controls"][0]["fades"] = CUFFS
    from sushi_rig.rigfile import write_rig

    write_rig(path, raw)
    behind = midi_of_midi_route(served)["behind"]
    assert behind == {"midi": False, "agent": True, "ranges": True, "curve": False, "unconfirmed": None,
                      "restart": True}, behind
    cuffed = dict(BLEND_BINDING, fades=[[0, 60], [30, 100]])
    assert map_behind({AGENT_BINDINGS: [BLEND_BINDING]}, {AGENT_BINDINGS: [cuffed]})["ranges"] is True
    assert map_behind({AGENT_BINDINGS: [cuffed]}, {AGENT_BINDINGS: [cuffed]}) == {
        "midi": False, "agent": False, "ranges": False, "curve": False}
    assert map_behind({AGENT_BINDINGS: [BLEND_BINDING]}, {AGENT_BINDINGS: [BLEND_BINDING]})["agent"] is False, \
        "a config compiled before the cuffs is not behind a file without them"


def test_a_mapping_sushi_holds_with_other_ranges_is_not_confirmed(served):
    sushi = LiveCC(served.rig)
    sushi.skew = 0.05
    listening(served)
    running_before = json.loads(json.dumps(served.save.config))
    status, body = assign(served, control="pedal", volume="vocal")
    assert status == 200 and body["how"] == "restart", body
    assert any("not there" in r["detail"] for r in body["why"] if r["code"] == "midi_live"), body["why"]
    assert sushi.held == [] and served.save.config == running_before


def test_a_connect_sushi_made_before_it_failed_is_taken_back(served):
    """#210's review: the connect that was in flight when it failed is
    disconnected too, and with Sushi's list then the running config's
    again, the config is left as it was."""
    sushi = LiveCC(served.rig)
    sushi.made_then_failed = True
    listening(served)
    running_before = json.loads(json.dumps(served.save.config))
    status, body = assign(served, control="pedal", volume="vocal")
    assert status == 200 and body["how"] == "restart", body
    assert sushi.calls == [("connect", "vocal_send", 7), ("disconnect", "vocal_send", 7)]
    assert sushi.held == [], "what Sushi made is taken back"
    assert served.save.config == running_before
    assert midi_of_midi_route(served)["behind"]["unconfirmed"] is None


def test_a_mapping_left_in_sushi_marks_the_running_config_for_a_restart(served):
    """The in-flight connect cannot be taken back (the disconnect takes
    nothing off): Sushi now maps what the running config does not say, so
    the config is marked, GET /midi offers the restart, and the next switch
    restarts rather than trust it (`rigfile.diff`'s midi_unconfirmed)."""
    from sushi_rig.rigfile import MIDI_UNCONFIRMED, diff

    sushi = LiveCC(served.rig)
    sushi.made_then_failed = True
    sushi.stuck = True
    listening(served)
    status, body = assign(served, control="pedal", volume="vocal")
    assert status == 200 and body["how"] == "restart", body
    assert len(sushi.held) == 1
    said = served.save.config.get(MIDI_UNCONFIRMED)
    assert said and "not the running config's" in said, served.save.config
    behind = midi_of_midi_route(served)["behind"]
    assert behind["restart"] is True and behind["unconfirmed"] == said
    clean = {k: v for k, v in served.save.config.items() if k != MIDI_UNCONFIRMED}
    assert "midi_unconfirmed" in diff(served.save.config, clean).codes
    assert ask(served, "POST", "/rig/restart")[0] == 200
    assert MIDI_UNCONFIRMED not in served.save.config, "a restart loads the file: known again"


def test_without_a_live_mapping_the_volume_still_waits_for_unsaved_work(served):
    """No live seam (the stand-in has none, as an agent whose connection
    lacks it): the old answer, refused until the knob turns are saved."""
    listening(served)
    assert ask(served, "POST", "/live/parameter", {"processor": "overdrive", "parameter": "Drive", "value": 0.4})[0] == 200
    status, answer = assign(served, control="pedal", volume="vocal")
    assert status == 409 and answer["code"] == "unsaved", answer
    LiveCC(served.rig)
    status, answer = assign(served, control="pedal", volume="vocal")
    assert status == 200 and answer["how"] == "live", "live, there is no restart to lose the work"


def test_midi_says_the_running_map_is_behind_a_file_edited_for_the_restart(served):
    """A map written into the file by hand (or by an assignment that could
    not be live): /midi says the running rig's mappings are behind it, and
    that a restart is what brings Sushi's half in."""
    listening(served)
    assert midi_of_midi_route(served)["behind"] == {"midi": False, "agent": False, "ranges": False, "curve": False, "unconfirmed": None, "restart": False}
    path = served.save.root / "config" / "rigs" / f"{RIG}.yaml"
    path.write_text(path.read_text() + "midi:\n  controller: fbv\n  controls:\n  - {control: pedal, volume: vocal}\n")
    assert midi_of_midi_route(served)["behind"] == {"midi": True, "agent": True, "ranges": False, "curve": False, "unconfirmed": None, "restart": True}


def test_a_parameter_whose_name_holds_a_slash_is_assigned_and_mapped_live(served):
    """#210's review, from the owner's laptop: SWH lcrDelay's "Dry/Wet
    level". The route takes it, the file says it as written, and Sushi is
    asked to map that whole name."""
    sushi = LiveCC(served.rig)
    listening(served)
    status, body = assign(served, control="pedal", parameter="board/delay/Dry/Wet level")
    assert status == 200 and body["how"] == "live", body
    assert rig_midi(served) == {"controller": "fbv", "controls": [
        {"control": "pedal", "parameter": "board/delay/Dry/Wet level"}]}
    assert sushi.calls == [("connect", "delay", 7)]
    (held,) = sushi.held
    assert (held["plugin_name"], held["parameter_name"]) == ("delay", "Dry/Wet level")
    (mapping,) = served.save.config["midi"]["cc_mappings"]
    assert mapping["parameter_name"] == "Dry/Wet level"


def test_a_mapping_is_planned_live_only_on_an_input_sushi_opened_and_a_processor_it_has():
    from sushi_rig.agent import live_cc_plan, map_behind

    on = {"name": "vocal_send"}
    running = {"host_config": {"samplerate": 48000}, "tracks": [{"name": "vocal", "plugins": [on]}]}
    mapping = {"port": 0, "channel": 0, "cc_number": 7, "plugin_name": "vocal_send", "parameter_name": "gain",
               "min_range": 0.5, "max_range": 0.8, "mode": "absolute"}
    assert live_cc_plan(running, {"midi": {"cc_mappings": [mapping]}}, {}) == ([], [mapping])
    said = live_cc_plan(running, {"midi": {"cc_mappings": [dict(mapping, port=1)]}}, {})
    assert said == "the map is on Sushi's MIDI input 1, and the running Sushi opened 1 at its start"
    said = live_cc_plan(running, {"midi": {"cc_mappings": [dict(mapping, plugin_name="hall")]}}, {})
    assert "hall is not on the running rig" in said
    assert live_cc_plan(running, {"midi": {"cc_mappings": [dict(mapping, plugin_name="hall")]}},
                        {"added": {"hall": {}}}) == ([], [dict(mapping, plugin_name="hall")]), "added live"
    moved = dict(mapping, cc_number=11)
    assert live_cc_plan({**running, "midi": {"cc_mappings": [mapping]}},
                        {"midi": {"cc_mappings": [moved]}}, {}) == ([mapping], [moved])
    assert map_behind(None, {}) is None
    assert map_behind({"midi": {"cc_mappings": [mapping]}}, {}) == {"midi": True, "agent": False, "ranges": False,
                                                                     "curve": False}
    # A Save that moved the channel's level moves the volume's range with it:
    # the same mapping, other ranges (#210's review).
    louder = {"midi": {"cc_mappings": [dict(mapping, min_range=0.6, max_range=0.9)]}}
    assert map_behind({"midi": {"cc_mappings": [mapping]}}, louder) == {"midi": True, "agent": False, "ranges": True,
                                                                         "curve": False}
    assert map_behind({"midi": {"cc_mappings": [mapping]}}, {"midi": {"cc_mappings": [moved]}})["ranges"] is False


# --------------------------------------------------------------------------- #
# #210: a rig's midi: kept by Save, Save as and a switch
# --------------------------------------------------------------------------- #

def test_save_in_place_keeps_the_files_midi_and_its_comments(mapped):
    listening(mapped)
    before = rig_midi(mapped)
    assert ask(mapped, "POST", "/live/parameter", {"processor": "overdrive", "parameter": "Drive", "value": 0.4})[0] == 200
    status, answer = ask(mapped, "POST", "/rig/save", {})
    assert status == 200 and answer["ok"], answer
    assert rig_midi(mapped) == before
    assert "controller: fbv   # the board on the floor" in rig_text(mapped)
    assert re.search(r"- \{control: b, mute: vocal\} +# B: the vocal", rig_text(mapped)), rig_text(mapped)


def test_save_as_writes_the_midi_into_the_new_file_and_leaves_the_old_ones(mapped, real_compile):
    listening(mapped)
    before = rig_midi(mapped)
    status, answer = ask(mapped, "POST", "/rig/save", {"name": "foo"})
    assert status == 200 and answer["ok"], answer
    saved = yaml.safe_load((mapped.save.root / "config" / "rigs" / "foo.yaml").read_text())
    assert saved["midi"] == before, "the new rig keeps the map"
    assert rig_midi(mapped) == before, "and the rig saved from keeps its own"
    # The run, renamed foo, still serves the map it was started with.
    listening(mapped)
    assert midi_health(mapped)["rig"] == "foo"
    assert any(b.startswith("a: cc 20") for b in midi_health(mapped)["bindings"]), midi_health(mapped)["bindings"]


def test_a_switch_compiles_the_next_rigs_map_into_what_it_runs_and_writes_no_rig_file(tmp_path):
    """What a switch runs is `compile_named_rig` of the next rig (#93): its
    map is in it (Sushi's cc_mappings, the agent's bindings, the controller
    in `_meta`), and no rig file is written by it, so the next save starts
    from the file's own midi:."""
    import socket

    from sushi_rig.rig import compile_named_rig
    from ui_fake import MACHINE_FILE

    rigs = tmp_path / "config" / "rigs"
    rigs.mkdir(parents=True)
    (rigs / "mapped.yaml").write_text(BOTH)
    machine = tmp_path / "machines" / f"{socket.gethostname()}.yaml"
    machine.parent.mkdir()
    machine.write_text(MACHINE_FILE + FBV_CONTROLLERS)
    before = (rigs / "mapped.yaml").read_text()
    config = compile_named_rig("mapped", tmp_path, machine)
    assert [m["plugin_name"] for m in config["midi"]["cc_mappings"]] == ["board_send"]
    assert {b["control"] for b in config[AGENT_BINDINGS]} == {"a", "pedal"}
    assert config["_meta"]["midi_controller"] == "fbv"
    assert (rigs / "mapped.yaml").read_text() == before


# --------------------------------------------------------------------------- #
# #266: a job always wins. A switch with a job is never assigned, and a rig
# file's line on one is not used, and can be dropped as any line is taken off
# --------------------------------------------------------------------------- #

# A file written before #266, whose map has C on the drive: on this rig C is
# Next all the same, and A is the map's.
STALE = RIG_FILE + """\
midi:
  controller: fbv
  controls:
  - {control: c, bypass: board/overdrive}   # C: an old line
  - {control: a, mute: vocal}               # A: the vocal
"""


@pytest.mark.parametrize("control, job, body", [
    ("c", "Next", {"bypass": "board/overdrive"}),
    ("d", "Mute all", {"mute": "vocal"}),
])
def test_a_switch_with_a_job_is_refused_with_the_reason_and_nothing_is_written(served, control, job, body):
    """#266: the job wins on every rig, so assigning C or D is refused, 409
    `job`, saying where the job is changed; the file is not touched."""
    path = served.save.root / "config" / "rigs" / f"{RIG}.yaml"
    before = path.read_bytes()
    status, answer = assign(served, control=control, **body)
    assert status == 409 and answer["code"] == "job", answer
    assert answer["reason"].startswith(f"{control.upper()} is {job} on every rig: its job is ")
    assert "always wins over a rig's pedal map" in answer["reason"] and "in the machine file" not in answer["reason"]
    assert ".yaml" in answer["reason"], "the machine file is named"
    assert path.read_bytes() == before
    assert ask(served, "GET", "/undo")[1]["next"] is None, "nothing to undo"
    # Taking it off, with no line to take, is not refused: there is nothing to change.
    status, answer = assign(served, control=control, none=True)
    assert status == 200 and answer["how"] == "unchanged", answer


def test_a_job_switch_is_refused_whatever_the_map_already_says():
    """#266: a stale line on C is not a way in: assigning C to something
    else on a rig whose file has a line on it is refused too."""
    with Served(save=True, pedals=True, rig_file=STALE) as s:
        before = rig_text(s)
        status, answer = assign(s, control="c", mute="vocal")
        assert status == 409 and answer["code"] == "job", answer
        assert rig_text(s) == before


def test_a_rig_whose_file_maps_c_plays_and_c_is_next_and_get_midi_lists_the_line():
    """#266: the stale line is not compiled (the running config binds A
    only), the listener does Next on C, and GET /midi says the line is not
    used, for PEDALS to offer to drop."""
    with Served(save=True, pedals=True, rig_file=STALE) as s:
        listening(s)
        assert [e["control"] for e in s.save.config[AGENT_BINDINGS]] == ["a"]
        bindings = midi_health(s)["bindings"]
        assert any(b.startswith("c: cc 22") and "next" in b.lower() for b in bindings), bindings
        assert not any("bypass board/overdrive" in b for b in bindings), bindings
        status, midi = ask(s, "GET", "/midi")
        assert status == 200
        (ignored,) = midi["ignored"]
        assert ignored["control"] == "c" and ignored["job"] == "next"
        assert ignored["line"] == {"control": "c", "bypass": "board/overdrive"}
        assert "C is Next on every rig" in ignored["warning"]


def test_drop_takes_the_stale_line_out_live_and_undo_puts_it_back_byte_for_byte():
    """#266's Drop is `none` on the job switch: allowed, written as taking a
    control off is (A and its comment kept), live (no binding of C plays to
    take out), one Undo step, and the Undo puts the file's bytes back."""
    with Served(save=True, pedals=True, rig_file=STALE) as s:
        listening(s)
        before = rig_text(s)
        (said,) = s.save.config["_meta"]["midi_ignored"]
        assert said.startswith("electric_board: C is Next on every rig"), said
        status, answer = assign(s, control="c", none=True)
        assert status == 200 and answer["how"] == "live", answer
        assert answer["change"]["was"] == {"bypass": "board/overdrive"}
        after = rig_text(s)
        assert "control: c" not in after and "# C: an old line" not in after
        assert re.search(r"- \{control: a, mute: vocal\} +# A: the vocal\n", after), after
        assert ask(s, "GET", "/midi")[1]["ignored"] == []
        assert "midi_ignored" not in s.save.config["_meta"], "the running config says the line is gone"
        assert s.lifecycle.calls == [], "nothing restarted"
        undo = ask(s, "GET", "/undo")[1]["next"]
        assert undo["act"] == "pedal" and undo["label"] == "pedal c", undo
        status, body = ask(s, "POST", "/undo", {})
        assert status == 200 and body["said"] == "Undone: pedal c", body
        assert rig_text(s) == before
        assert [i["control"] for i in ask(s, "GET", "/midi")[1]["ignored"]] == ["c"]
        listening(s)
        assert [e["control"] for e in s.save.config[AGENT_BINDINGS]] == ["a"], "the line is back, still not used"


# --------------------------------------------------------------------------- #
# PR #268's review: a line on a job switch never stops a rig, whatever it
# names, and is never counted as a pedal anywhere
# --------------------------------------------------------------------------- #

def _stale(*lines):
    return RIG_FILE + "midi:\n  controller: fbv\n  controls:\n" + "".join(f"  - {line}\n" for line in lines)


@pytest.mark.parametrize("lines", [
    ["{control: c, bypass: board/gone}"],                               # a plugin the rig does not have
    ["{control: c, mute: nochannel}"],                                  # a channel it does not have
    ["{control: c, volume: master}"],                                   # the master's volume
    ["{control: c, volume: vocal}", "{control: pedal, volume: vocal}"],  # a second driver of a volume
    ["{control: c, bypass: board/overdrive}", "{control: c, mute: vocal}"],  # C bound twice
], ids=["missing-plugin", "missing-channel", "master-volume", "second-driver", "bound-twice"])
def test_a_line_on_c_never_stops_the_rig_c_is_next_and_drop_takes_it_out(lines):
    """#266's review: what a line on C names is not checked, since it is not
    used, so the rig loads, plays (its running config is the real compile)
    and restarts; C is Next; GET /midi lists the line for PEDALS' Drop, and
    Drop takes it (each of C's lines) out."""
    with Served(save=True, pedals=True, rig_file=_stale(*lines)) as s:
        listening(s)
        bindings = midi_health(s)["bindings"]
        assert "c: cc 22 on channel 0 (single), step next" in bindings, bindings
        assert not [e for e in s.save.config.get(AGENT_BINDINGS) or [] if e.get("control") == "c"]
        status, midi = ask(s, "GET", "/midi")
        assert status == 200 and midi["rig_problem"] is None, midi
        assert [i["said"] for i in midi["ignored"]] == [line for line in lines if "control: c," in line]
        status, body = ask(s, "POST", "/rig/restart", {"discard": True})
        assert status == 200, body
        status, answer = assign(s, control="c", none=True)
        assert status == 200, answer
        assert "control: c" not in rig_text(s)
        assert ask(s, "GET", "/midi")[1]["ignored"] == []
        if any("pedal" in line for line in lines):
            assert {"control": "pedal", "volume": "vocal"} in rig_midi(s)["controls"], "the real pedal stays"


def test_a_stale_volume_line_on_c_drives_nothing_the_real_pedal_is_assigned_and_the_level_saves():
    """#266's review: a line on C giving it a volume is not used, so it is
    no driver: the page's channels do not say the vocal is driven by C, a
    real pedal on the vocal's volume is assigned (not refused as a second
    driver), and before that a save writes the vocal's level as any other."""
    with Served(save=True, pedals=True, rig_file=_stale("{control: c, volume: vocal}")) as s:
        listening(s)
        status, channels = ask(s, "GET", f"/rigs/{RIG}/channels")
        assert status == 200 and channels["blended"] == {}, channels
        from sushi_rig import rigfile

        raw = yaml.safe_load(rig_text(s))
        assert rigfile.blended_channels(rigfile.parse_rig(raw)) == {"vocal"}, "the line read alone names it"
        jobs = rigfile.map_jobs(raw, s.save.machine)
        assert jobs == {"c", "d"}
        assert rigfile.blended_channels(rigfile.parse_rig(raw), jobs) == frozenset()
        folded = rigfile.fold_state(raw, {"processors": {"vocal_send": {"parameters": {
            "gain": rigfile.level_to_gain(-12.0)}}}}, ignore=jobs)
        assert folded["channels"][1]["level"] == -12.0, "the vocal's level is saved"
        status, answer = assign(s, control="pedal", volume="vocal")
        assert status == 200, answer
        status, channels = ask(s, "GET", f"/rigs/{RIG}/channels")
        assert channels["blended"] == {"vocal": "pedal"}


def test_removing_a_channel_a_stale_line_on_c_names_is_not_refused_for_it():
    """#266's review: `midi_naming` does not count a line on C as a pedal that
    names the channel: the vocal goes without `drop_midi`, and the line stays,
    still not used, for Drop."""
    with Served(save=True, pedals=True, rig_file=_stale("{control: c, mute: vocal}")) as s:
        listening(s)
        status, answer = ask(s, "POST", "/rig/channels/vocal/remove", {})
        assert status == 200, answer
        assert [c["name"] for c in yaml.safe_load(rig_text(s))["channels"]] == ["board"]
        assert rig_midi(s)["controls"] == [{"control": "c", "mute": "vocal"}]
        assert [i["control"] for i in ask(s, "GET", "/midi")[1]["ignored"]] == ["c"]


def test_a_channel_load_leaves_a_stale_line_on_c_as_it_was():
    """#266's review: `midi_after_load` neither follows nor orphans a line on
    C: loading the board's chain onto the vocal is not refused for it, and
    the line is left as the file had it."""
    with Served(save=True, pedals=True, rig_file=_stale("{control: c, bypass: vocal/vocal_delay}")) as s:
        listening(s)
        status, answer = ask(s, "POST", "/rig/channels/vocal/load", {"from": {"rig": RIG, "channel": "board"}})
        assert status == 200, answer
        assert rig_midi(s)["controls"] == [{"control": "c", "bypass": "vocal/vocal_delay"}]
        assert [i["control"] for i in ask(s, "GET", "/midi")[1]["ignored"]] == ["c"]


def test_a_job_switch_is_refused_with_its_controller_named_too(served):
    """#266's review: naming the controller does not get round the job."""
    status, answer = assign(served, control="c", bypass="board/overdrive", controller="fbv")
    assert status == 409 and answer["code"] == "job", answer
    assert rig_midi(served) is None


def test_an_older_machine_files_a_previous_rig_is_refused_as_any_job():
    """#266: an older machine file's A (`previous-rig`) and B (`next-rig`)
    win over a rig's map as C and D do; assigning A is refused, said as
    "Previous", and C, free on such a file, is assigned."""
    with Served(save=True, pedals=True) as s:
        old = s.save.machine.read_text().replace(
            "a: {cc: 20, kind: switch, behaviour: single}",
            "a: {cc: 20, kind: switch, behaviour: momentary, job: previous-rig}").replace(
            "b: {cc: 21, kind: switch, behaviour: single}",
            "b: {cc: 21, kind: switch, behaviour: momentary, job: next-rig}").replace(
            ", job: next}", "}").replace(", job: mute-all}", "}")
        assert old != s.save.machine.read_text()
        s.save.machine.write_text(old)
        status, answer = assign(s, control="a", bypass="board/overdrive")
        assert status == 409 and answer["code"] == "job" and answer["job"] == "previous-rig", answer
        assert answer["reason"].startswith("A is Previous on every rig")
        status, answer = assign(s, control="b", mute="vocal")
        assert status == 409 and answer["job"] == "next", answer
        status, answer = assign(s, control="c", bypass="board/overdrive")
        assert status == 200, answer


# --------------------------------------------------------------------------- #
# #267: a rig compiled before the agent served blends
# --------------------------------------------------------------------------- #

def test_a_blend_still_on_sushis_old_mappings_is_behind_until_a_restart():
    """A rig brought up before #267 has its blend as two cc_mappings on the
    sends' gain, and no binding of it for the agent: Sushi plays the old
    straight line, alone, until a restart. `map_behind` says so (`curve`),
    with `midi` (the file's compile has no such mapping), and the restart is
    what /midi offers."""
    from sushi_rig.agent import map_behind

    old = [{"port": 0, "channel": 0, "cc_number": 7, "plugin_name": "board_send", "parameter_name": "gain",
            "min_range": 0.833333, "max_range": 0.0, "mode": "absolute"},
           {"port": 0, "channel": 0, "cc_number": 7, "plugin_name": "vocal_send", "parameter_name": "gain",
            "min_range": 0.0, "max_range": 0.791667, "mode": "absolute"}]
    blend = {"control": "pedal", "cc": 7, "channel": 0, "blend": ["board", "vocal"],
             "sends": ["board_send", "vocal_send"], "levels": [0.833333, 0.791667], "curve": "equal-power",
             "heel": 0, "toe": 127}
    running = {"midi": {"cc_mappings": old}}
    compiled = {AGENT_BINDINGS: [blend]}
    assert map_behind(running, compiled) == {"midi": True, "agent": True, "ranges": False, "curve": True}
    assert map_behind({**running, AGENT_BINDINGS: [blend]}, {**compiled, "midi": {"cc_mappings": old}})["curve"] is False
    # A volume's mapping on a send the file does not blend is not the old curve.
    volume = [dict(old[1], min_range=0.5)]
    assert map_behind({"midi": {"cc_mappings": volume}}, {})["curve"] is False


def test_midi_offers_the_restart_for_a_blend_compiled_before_the_agent_served_it(served):
    """The served rig as an older `up` left it: its blend in Sushi's
    cc_mappings and nothing of it in `_midi_agent`. /midi says the curve is
    behind, and the restart brings it in."""
    listening(served)
    assert assign(served, control="pedal", blend=["board", "vocal"])[1]["how"] == "live"
    config = json.loads(json.dumps(served.save.config))
    config["_midi_agent"] = [b for b in config["_midi_agent"] if "blend" not in b]
    config["midi"] = {"cc_mappings": [
        {"port": 0, "channel": 0, "cc_number": 7, "plugin_name": "board_send", "parameter_name": "gain",
         "min_range": 0.833333, "max_range": 0.0, "mode": "absolute"},
        {"port": 0, "channel": 0, "cc_number": 7, "plugin_name": "vocal_send", "parameter_name": "gain",
         "min_range": 0.0, "max_range": 0.791667, "mode": "absolute"}]}
    served.save.config.clear()
    served.save.config.update(config)
    behind = midi_of_midi_route(served)["behind"]
    assert behind["curve"] is True and behind["restart"] is True, behind
    assert ask(served, "POST", "/rig/restart")[0] == 200
    assert midi_of_midi_route(served)["behind"]["curve"] is False


def test_a_blends_two_sends_must_be_on_the_running_rig_to_be_live():
    from sushi_rig.agent import assignment_not_live

    running = {"tracks": [{"name": "board", "plugins": [{"name": "board_send"}]}]}
    compiled = {AGENT_BINDINGS: [{"control": "pedal", "cc": 7, "channel": 0, "blend": ["board", "keys"],
                                  "sends": ["board_send", "keys_send"], "levels": [0.8, 0.8],
                                  "curve": "equal-power", "heel": 0, "toe": 127}]}
    (reason,) = assignment_not_live(running, compiled, {})
    assert reason["code"] == "not_running" and reason["detail"].startswith("keys_send is in the file"), reason
    running["tracks"].append({"name": "keys", "plugins": [{"name": "keys_send"}]})
    assert assignment_not_live(running, compiled, {}) == []


OLD_BLEND_MAPPINGS = [
    {"port": 0, "channel": 0, "cc_number": 7, "plugin_name": "board_send", "parameter_name": "gain",
     "min_range": 0.833333, "max_range": 0.0, "mode": "absolute"},
    {"port": 0, "channel": 0, "cc_number": 7, "plugin_name": "vocal_send", "parameter_name": "gain",
     "min_range": 0.0, "max_range": 0.791667, "mode": "absolute"}]
BLEND_BINDING = {"control": "pedal", "cc": 7, "channel": 0, "blend": ["board", "vocal"],
                 "sends": ["board_send", "vocal_send"], "levels": [0.833333, 0.791667], "curve": "equal-power",
                 "heel": 0, "toe": 127}


def test_only_an_old_blends_own_shape_is_the_old_curve():
    """#267's review: a volume pedal's mapping on a blended send, or two
    mappings that are not one CC falling on one send and rising on the
    other, is not "New blend curve"."""
    from sushi_rig.agent import old_blend_mapping

    compiled = {AGENT_BINDINGS: [BLEND_BINDING]}

    def old(mappings):
        return old_blend_mapping({"midi": {"cc_mappings": mappings}}, compiled)

    assert old(OLD_BLEND_MAPPINGS) and old(list(reversed(OLD_BLEND_MAPPINGS)))
    falling, rising = OLD_BLEND_MAPPINGS
    volume = dict(rising, min_range=0.5)
    assert not old([volume]), "a volume pedal on a blended send"
    assert not old([falling]) and not old([rising]), "half of one"
    assert not old([falling, dict(rising, cc_number=11)]), "two CCs"
    assert not old([falling, dict(rising, channel=1)]), "two channels"
    assert not old([falling, dict(rising, plugin_name="keys_send")]), "a send the file does not blend"
    assert not old([falling, dict(falling, plugin_name="vocal_send")]), "both falling"


def test_a_blended_channels_level_moved_in_the_file_says_ranges_changed_and_offers_the_restart(served):
    """#267's review: a blend's levels are the agent's binding now, so a
    hand edit of a blended channel's `level:` leaves Sushi's half alone and
    moves only the agent's. PEDALS still says so, **Ranges changed**, with
    the restart that plays it, as it did when the levels were Sushi's."""
    from sushi_rig.agent import map_behind

    listening(served)
    assert assign(served, control="pedal", blend=["board", "vocal"])[1]["how"] == "live"
    assert midi_of_midi_route(served)["behind"]["restart"] is False
    path = served.save.root / "config" / "rigs" / f"{RIG}.yaml"
    path.write_text(path.read_text().replace("level: -6.0", "level: -3.0"))
    behind = midi_of_midi_route(served)["behind"]
    assert behind == {"midi": False, "agent": True, "ranges": True, "curve": False, "unconfirmed": None,
                      "restart": True}, behind
    other = {AGENT_BINDINGS: [dict(BLEND_BINDING, control="wah", cc=11)]}
    assert map_behind({AGENT_BINDINGS: [BLEND_BINDING]}, other)["ranges"] is False, "another control is not a level"


def test_an_assignment_sushi_takes_live_moves_an_old_blend_onto_the_curve_too(served):
    """A rig running a blend as Sushi's old mappings: any assignment Sushi
    takes live takes them off with it, and the agent serves the blend from
    then on, with no restart (as midi.md says)."""
    listening(served)
    assert assign(served, control="pedal", blend=["board", "vocal"])[1]["how"] == "live"
    config = json.loads(json.dumps(served.save.config))
    config["_midi_agent"] = [b for b in config["_midi_agent"] if "blend" not in b]
    config["midi"] = {"cc_mappings": json.loads(json.dumps(OLD_BLEND_MAPPINGS))}
    served.save.config.clear()
    served.save.config.update(config)
    sushi = LiveCC(served.rig, start=OLD_BLEND_MAPPINGS)
    assert midi_of_midi_route(served)["behind"]["curve"] is True
    status, body = assign(served, control="a", mute="board")
    assert status == 200 and body["how"] == "live", body
    assert sorted(sushi.calls) == [("disconnect", "board_send", 7), ("disconnect", "vocal_send", 7)]
    assert sushi.held == [] and not (served.save.config.get("midi") or {}).get("cc_mappings")
    assert [b["sends"] for b in served.save.config["_midi_agent"] if "blend" in b] == [["board_send", "vocal_send"]]
    assert midi_of_midi_route(served)["behind"]["curve"] is False
    until(lambda: any("blend board and vocal" in b for b in midi_health(served)["bindings"]), what="the blend served")


def test_a_pedals_range_moved_in_the_machine_file_says_ranges_changed():
    """#267's re-review: a machine file's `range:` moves a blend's `heel`
    and `toe`, which play at a restart as its levels do: `ranges`, so
    PEDALS says Ranges changed and offers Restart."""
    from sushi_rig.agent import blend_scale_only, map_behind

    running = {AGENT_BINDINGS: [BLEND_BINDING]}
    moved = {AGENT_BINDINGS: [dict(BLEND_BINDING, heel=20)]}
    assert map_behind(running, moved) == {"midi": False, "agent": True, "ranges": True, "curve": False}
    both = {AGENT_BINDINGS: [dict(BLEND_BINDING, heel=20, toe=120, levels=[0.8, 0.8])]}
    assert blend_scale_only(running, both)
    swapped = {AGENT_BINDINGS: [dict(BLEND_BINDING, blend=["vocal", "board"], sends=["vocal_send", "board_send"])]}
    assert map_behind(running, swapped)["ranges"] is False, "a Swap is not a range"


def test_a_blend_on_a_channel_panned_live_and_back_waits_for_the_restart(served):
    """A channel panned live keeps its right send until the rig reloads, even
    panned back and saved (#141): a blend assigned on it from a file at the
    centre would drive its left send alone, so it waits for the restart
    (#368's review, B3)."""
    from ui_fake import send

    rig = served.rig

    def add_send(connection, track, left, right, bypassed):
        with rig.lock:
            name = track + "_send_r"
            rig.chains[track].append(name)
            rig.info[name] = send(0.0)
            rig.info[name]["gain"]["value"] = right
            rig.info[track + "_send"]["gain"]["value"] = left
            rig.bypassed[name] = bypassed
            rig.classes[name] = dict(rig.classes[track + "_send"])

    rig.add_send = add_send
    listening(served)
    for pan in (30, 0):
        status, body = ask(served, "POST", "/live/pan", {"channel": "vocal", "pan": pan})
        assert status == 200, body
    assert ask(served, "POST", "/rig/save", {})[0] == 200
    assert "pan:" not in rig_text(served)
    status, body = assign(served, control="pedal", blend=["board", "vocal"])
    assert status == 200, body
    assert body["how"] == "restart" and [r["code"] for r in body["why"]][:1] == ["two_sends"], body


def test_a_right_send_added_live_is_remembered_past_the_logs_trim(served):
    """The right send a pan added live is on the rig however many changes
    follow it: the live log keeps its newest `log_limit` entries, and the
    pan is not one of them by the time a pedal is assigned (#368's delta
    review: 500 changes later, a blend on that channel was made live)."""
    from ui_fake import send

    rig = served.rig

    def add_send(connection, track, left, right, bypassed):
        with rig.lock:
            name = track + "_send_r"
            rig.chains[track].append(name)
            rig.info[name] = send(0.0)
            rig.info[name]["gain"]["value"] = right
            rig.info[track + "_send"]["gain"]["value"] = left
            rig.bypassed[name] = bypassed
            rig.classes[name] = dict(rig.classes[track + "_send"])

    rig.add_send = add_send
    listening(served)
    for pan in (30, 0):
        status, body = ask(served, "POST", "/live/pan", {"channel": "vocal", "pan": pan})
        assert status == 200, body
    for i in range(served.agent.log_limit):
        status, body = ask(served, "POST", "/live/level", {"channel": "vocal", "level": -6.0 - i % 2})
        assert status == 200, body
    assert all(e["op"] == "level" for e in served.agent.log), "the pans are trimmed away"
    assert ask(served, "POST", "/rig/save", {})[0] == 200
    status, body = assign(served, control="pedal", blend=["board", "vocal"])
    assert status == 200, body
    assert body["how"] == "restart" and [r["code"] for r in body["why"]][:1] == ["two_sends"], body


def test_get_midi_answers_for_a_rig_whose_map_names_an_instrument(mapped):
    """#286: an instrument has no controls, so a map written for one, which
    the compiler refuses, must not take GET /midi down with it: the page
    still lists the controllers (the instrument not among them) and the
    map as the file says it."""
    s = mapped
    s.save.machine.write_text(s.save.machine.read_text() + (
        '  pickup:\n    type: instrument\n    port: "PICKUP-CLIENT:PICKUP-PORT"\n    mode: mono\n'))
    path = s.save.root / "config" / "rigs" / f"{RIG}.yaml"
    text = path.read_text()
    assert "controller: fbv" in text
    path.write_text(text.replace("controller: fbv", "controller: pickup"))
    status, midi = ask(s, "GET", "/midi")
    assert status == 200, midi
    assert midi["machine_problem"] is None and "pickup" not in [c["name"] for c in midi["controllers"]]
    assert midi["assignments"]["controller"] == "pickup" and midi["ignored"] == []


# --------------------------------------------------------------------------- #
# The toe switch and the wah, the board as it is set up (#204, #205)
# --------------------------------------------------------------------------- #

def test_the_toe_on_an_effect_is_latching_and_plays_now_its_value_the_effects_state(served):
    """The toe switch sends CC 43, 127 then 0, one message a press, and is
    `latching` in the machine file: assigned to an effect's on/off it is
    the agent's alone, so it plays now, and the effect follows its value,
    on at 127 and bypassed at 0 (`SetBypass`), as the board's toe flips.
    The effect is off first, so each press is seen to change it."""
    listening(served)
    status, body = assign(served, control="toe", bypass="board/overdrive")
    assert status == 200 and body["how"] == "live", body
    assert rig_midi(served) == {"controller": "fbv", "controls": [{"control": "toe", "bypass": "board/overdrive"}]}
    assert served.save.config[AGENT_BINDINGS] == [
        {"control": "toe", "cc": 43, "channel": 0, "bypass": "board/overdrive", "switch": "latching"}]
    listening(served)
    with served.rig.lock:
        served.rig.bypassed["overdrive"] = True  # off, so the first press is seen to act
    # The toe's first press sends 127: the effect on.
    served.pedals.press("toe")
    until(lambda: served.rig.bypassed["overdrive"] is False, what="the toe's 127 to bring the drive on")
    assert served.pedals.pedal_mode == "wah", "the board's pedal is in Wah now"
    served.pedals.press("toe")
    until(lambda: served.rig.bypassed["overdrive"] is True, what="the toe's 0 to bypass the drive")
    served.pedals.press("toe")
    until(lambda: served.rig.bypassed["overdrive"] is False, what="the toe's 127 to bring it back")
    assert midi_health(served)["seen"]["fbv"]["toe"]["count"] == 3


def test_the_wah_on_a_parameter_is_sushis_mapping_on_cc_11_and_live_where_sushi_takes_it(served):
    """The wah is the pedal in the toe's other mode, CC 11: on a parameter
    it is Sushi's own cc_mapping, on CC 11, not the volume pedal's CC 7, and
    goes live where Sushi maps CCs live."""
    sushi = LiveCC(served.rig)
    listening(served)
    status, body = assign(served, control="wah", parameter="board/overdrive/Drive")
    assert status == 200, body
    assert rig_midi(served) == {"controller": "fbv", "controls": [{"control": "wah", "parameter": "board/overdrive/Drive"}]}
    assert body["how"] == "live", body
    assert sushi.calls == [("connect", "overdrive", 11)]
    (mapping,) = served.save.config["midi"]["cc_mappings"]
    assert (mapping["plugin_name"], mapping["cc_number"]) == ("overdrive", 11)


def test_a_wah_sweep_is_heard_as_the_wah_after_the_toe_and_as_the_pedal_after_it_again(served):
    """The pedal sweeps on CC 7 in Vol and on CC 11 once the toe has put it
    in Wah; each is counted under its own control, by what the machine file
    says it sends."""
    listening(served)
    served.pedals.sweep(40)
    until(lambda: "pedal" in midi_health(served)["seen"].get("fbv", {}), what="the pedal in Vol")
    served.pedals.press("toe")
    served.pedals.sweep(90)
    until(lambda: "wah" in midi_health(served)["seen"]["fbv"], what="the pedal in Wah")
    seen = midi_health(served)["seen"]["fbv"]
    assert seen["wah"]["value"] == 90 and seen["wah"]["count"] == 1
    assert seen["pedal"]["value"] == 40 and seen["pedal"]["count"] == 1
    served.pedals.press("toe")
    served.pedals.sweep(100)
    until(lambda: midi_health(served)["seen"]["fbv"]["pedal"]["value"] == 100, what="back in Vol")
    assert midi_health(served)["seen"]["fbv"]["wah"]["count"] == 1
