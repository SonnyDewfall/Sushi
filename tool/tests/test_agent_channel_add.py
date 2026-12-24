"""A channel added to the running rig live through the agent (#400): POST
/rig/channels/add, its One Undo, and a channel taken out live through POST
/rig/channels/<channel>/remove, now that the agent's Sushi link takes one
out (`live.remove_live_track`).

Against real files in a temporary checkout, as test_agent_channel_remove.py
runs a removal: the frozen rigs, their machine file and the real compiler.
The running rig is `test_agent.RigLive`, a fake Sushi loaded from that
compile, which the agent's real live switch drives, its `add_track` and
`remove_track` standing in for live.py's; the graph's links are a stand-in
`livechannel.Links` that records what it is asked. So "the rig plays it" is
a reading of the fake after the add, not a word in an answer.

NOT shown here: any of it against a live Sushi (that is
test_live_channels_sushi.py's, for live.py's half) or PipeWire (nothing is).
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

pytest.importorskip("aiohttp")

from sushi_rig import livechannel, rigfile  # noqa: E402

from rig_fixtures import FROZEN_SYNTH_MACHINE  # noqa: E402
from test_agent_channel_load import (  # noqa: E402,F401
    _agents_release_their_pools, call, make_agent, rig_file, root,
)

OVERDRIVE = "http://drobilla.net/plugins/mda/Overdrive"
JX10 = "http://drobilla.net/plugins/mda/JX10"
VOX2 = {"name": "vox2", "input": "vocal-in", "width": "mono", "level": -3.0,
        "chain": [{"name": "vox2_drive", "uri": OVERDRIVE}]}


class FakeLinks:
    """The graph's side, recorded into the fake Sushi's own call log so the
    order of a link and Sushi's commands can be read; `problems` is what a
    link answers."""

    def __init__(self, fake, problems=()):
        self.fake = fake
        self.problems = list(problems)

    def links(self):
        return livechannel.Links(link=self.link, unlink=self.unlink)

    def link(self, track, source, machine):
        self.fake.calls.append(("link", track["name"], source, Path(machine).name))
        return {"links": [] if self.problems else [("port", "sushi")], "problems": list(self.problems)}

    def unlink(self, track, source, machine):
        self.fake.calls.append(("unlink", track["name"], source, Path(machine).name))
        return []


def agent_with_links(root, rig="guitar_vocal", problems=()):
    agent, world, fake, runner = make_agent(root, rig)
    agent.channel_links = FakeLinks(fake, problems).links()
    return agent, world, fake, runner


def add(agent, channel, **body):
    return call(agent, "POST", "/rig/channels/add", json={"channel": channel, **body})


def grouped_rig(root, name="grouped", extra=()):
    """guitar_vocal with recording groups a and b, the guitar in a and the
    vocal in b, and `extra` channels after them, as config/rigs/<name>.yaml."""
    raw = yaml.safe_load(rig_file(root, "guitar_vocal").read_text())
    raw["name"] = name
    raw["recording"] = {"groups": ["a", "b"]}
    raw["channels"][0]["group"] = "a"
    raw["channels"][1]["group"] = "b"
    raw["channels"] += [dict(e) for e in extra]
    rigfile.write_rig(rig_file(root, name), raw)


def with_pickup(root):
    """The checkout's machine file given the synth fixture's pickup, so a
    synth channel compiles against it."""
    from rig_fixtures import FROZEN_MACHINE

    path = root / "machines" / FROZEN_MACHINE.name
    raw = yaml.safe_load(path.read_text())
    raw["controllers"]["pickup"] = yaml.safe_load(FROZEN_SYNTH_MACHINE.read_text())["controllers"]["pickup"]
    path.write_text(yaml.safe_dump(raw, sort_keys=False))


def ops(fake):
    return [c[0] for c in fake.calls if c[0] in ("link", "unlink", "add_track", "remove_track", "set_parameter",
                                                 "set_bypass", "add", "remove", "move")]


# --------------------------------------------------------------------------- #
# Live
# --------------------------------------------------------------------------- #

def test_a_channel_is_added_live_its_input_linked_first_the_file_written_and_nothing_else_touched(root):
    agent, world, fake, runner = agent_with_links(root)
    path = rig_file(root, "guitar_vocal")
    before = path.read_text()
    status, body = add(agent, VOX2, rig="guitar_vocal")
    assert status == 200, body
    assert body["how"] == "live" and [s["op"] for s in body["plan"]] == ["add_track"], body
    assert body["channel"] == "vox2" and body["written"] is True and runner.calls == [], "no restart"
    # The graph first, then Sushi, and nothing else: no dip of the master,
    # no knob of the channels playing.
    assert ops(fake) == ["link", "add_track"], fake.calls
    assert ("link", "vox2", "vocal-in", world.machine.name) in fake.calls
    assert fake.tracks[-2:] == ["master", "vox2"], "Sushi appends a track made live after the master"
    assert fake.chains["vox2"] == ["vox2_drive", "vox2_send"]
    assert fake.properties["vox2_send"] == {"destination_name": rigfile.RETURN}
    assert fake.values["vox2_send"]["gain"] == pytest.approx(rigfile.level_to_gain(-3.0), abs=1e-6)
    # The file: the channel last, the rest as it was, comments kept.
    raw = yaml.safe_load(path.read_text())
    assert [c["name"] for c in raw["channels"]] == ["guitar", "vocal", "vox2"]
    assert raw["channels"][-1] == VOX2
    assert path.read_text().startswith(before.rstrip("\n").rsplit("\n", 1)[0][:400])
    assert "# Guitar and vocals as a v2 rig" in path.read_text()
    # The running config is the file's, so the next switch or restart plans from it.
    assert [t["name"] for t in world.configs[world.state["config"]]["tracks"]][:3] == ["guitar", "vocal", "vox2"]
    status, undo = call(agent, "GET", "/undo")
    assert undo["next"]["act"] == "add_channel" and undo["next"]["label"] == "add channel vox2", undo


def test_the_undo_of_an_add_takes_the_channel_out_live_and_puts_the_file_back(root):
    agent, world, fake, runner = agent_with_links(root)
    path = rig_file(root, "guitar_vocal")
    before = path.read_bytes()
    assert add(agent, VOX2)[0] == 200
    fake.calls.clear()
    status, body = call(agent, "POST", "/undo", json={})
    assert status == 200, body
    assert path.read_bytes() == before and runner.calls == [], body
    assert ops(fake) == ["remove_track", "unlink"], fake.calls
    assert "vox2" not in fake.chains and fake.tracks == ["guitar", "vocal", "tuner", "master"]


def test_a_channel_added_live_is_removed_live_and_its_removal_undone_live(root):
    agent, world, fake, runner = agent_with_links(root)
    assert add(agent, VOX2)[0] == 200
    fake.calls.clear()
    status, body = call(agent, "POST", "/rig/channels/vox2/remove", json={"restart": False})
    assert status == 200 and body["how"] == "live", body
    assert ops(fake) == ["remove_track", "unlink"] and runner.calls == []
    assert [c["name"] for c in yaml.safe_load(rig_file(root, "guitar_vocal").read_text())["channels"]] == [
        "guitar", "vocal"]
    fake.calls.clear()
    status, body = call(agent, "POST", "/undo", json={"restart": False})
    assert status == 200, body
    assert ops(fake) == ["link", "add_track"] and fake.chains["vox2"] == ["vox2_drive", "vox2_send"]
    assert runner.calls == []


def test_the_last_channel_of_a_rig_is_removed_live_on_the_agents_own_terms(root):
    """A channel that was in the file from the start comes out live too, by
    the same step: its sends ramped out by `remove_track`, never a dip."""
    agent, world, fake, runner = agent_with_links(root)
    status, body = call(agent, "POST", "/rig/channels/vocal/remove", json={"restart": False})
    assert status == 200 and body["how"] == "live", body
    assert ops(fake) == ["remove_track", "unlink"], fake.calls


def test_a_grouped_rigs_channel_sends_to_its_groups_return_and_has_no_stem(root):
    grouped_rig(root)
    agent, world, fake, runner = agent_with_links(root, "grouped")
    status, body = add(agent, dict(VOX2, group="b"))
    assert status == 200 and body["how"] == "live", body
    step = body["plan"][0]
    assert step["outputs"] == [] and step["state"]["vox2_send"]["properties"] == {
        "destination_name": rigfile.group_return("b")}
    assert fake.properties["vox2_send"] == {"destination_name": "group_b_return"}
    status, body = add(agent, dict(VOX2, name="vox3", chain=[]))
    assert status == 200 and fake.properties["vox3_send"] == {"destination_name": rigfile.RETURN}, \
        "a channel in no group goes to the master"


def test_a_synth_channel_is_added_live_with_its_keyboard_connection(root):
    with_pickup(root)
    pad = {"name": "pad", "input": "midi", "device": "pickup", "chain": [{"name": "pad_synth", "uri": JX10}]}
    grouped_rig(root, extra=[pad])
    agent, world, fake, runner = agent_with_links(root, "grouped")
    lead = {"name": "lead", "input": "midi", "device": "pickup", "midi_channels": [5], "group": "a",
            "chain": [{"name": "lead_synth", "uri": JX10}]}
    status, body = add(agent, lead)
    assert status == 200 and body["how"] == "live", body
    assert ops(fake) == ["add_track"], "a synth channel has no input to link"
    assert {"port": 1, "channel": 5, "raw_midi": False, "track": "lead"} in fake.keyboard


# --------------------------------------------------------------------------- #
# Refused, nothing written
# --------------------------------------------------------------------------- #

def test_a_fourth_channel_of_a_rig_without_groups_is_the_compilers_refusal(root):
    agent, world, fake, runner = agent_with_links(root)
    assert add(agent, VOX2)[0] == 200
    path = rig_file(root, "guitar_vocal")
    before = path.read_bytes()
    status, body = add(agent, dict(VOX2, name="vox3", chain=[]))
    assert status == 409 and body["code"] == "rig_problem", body
    assert "4 channels need 10 outputs" in body["reason"] and "at most 3 channels" in body["reason"]
    assert path.read_bytes() == before and "vox3" not in fake.chains


def test_an_add_past_sushis_eight_inputs_is_the_compilers_refusal(root):
    grouped_rig(root)
    agent, world, fake, runner = agent_with_links(root, "grouped")
    for name in ("vox2", "vox3"):
        status, body = add(agent, dict(VOX2, name=name, width="stereo", chain=[]))
        assert status == 200, body
    status, body = add(agent, dict(VOX2, name="vox4", width="stereo", chain=[]))
    assert status == 409 and body["code"] == "rig_problem", body
    assert "need 9 inputs" in body["reason"] and "Sushi has 8" in body["reason"], body
    assert "vox4" not in fake.chains


def test_an_add_past_sushis_thirty_two_tracks_is_the_compilers_refusal(root):
    """A synth channel takes no input, so it is the tracks that hold a rig
    of them: 28 channels, the tuner, two groups and the master are 32."""
    with_pickup(root)
    synths = [{"name": f"synth_{i}", "input": "midi", "device": "pickup",
               "chain": [{"name": f"synth_{i}_jx10", "uri": JX10}]} for i in range(26)]
    grouped_rig(root, extra=synths)
    agent, world, fake, runner = agent_with_links(root, "grouped")
    assert len(fake.tracks) == 32
    before = rig_file(root, "grouped").read_bytes()
    status, body = add(agent, {"name": "one_more", "input": "midi", "device": "pickup",
                               "chain": [{"name": "one_more_jx10", "uri": JX10}]})
    assert status == 409 and body["code"] == "rig_problem", body
    assert "the rig needs 33 tracks" in body["reason"] and "Sushi holds 32" in body["reason"], body
    assert rig_file(root, "grouped").read_bytes() == before and "one_more" not in fake.chains


def test_a_channel_with_an_amp_of_its_own_is_refused_until_amps_per_channel(root):
    agent, world, fake, runner = agent_with_links(root)
    before = rig_file(root, "guitar_vocal").read_bytes()
    status, body = add(agent, dict(VOX2, amp={"model": "amp/models/x.nam"}))
    assert status == 409 and body["code"] == "channel_amp", body
    assert "#128 part 4" in body["reason"]
    assert rig_file(root, "guitar_vocal").read_bytes() == before and fake.calls == []


def test_an_add_that_cannot_be_live_is_asked_and_made_by_a_restart_only_when_said(root):
    with_pickup(root)
    agent, world, fake, runner = agent_with_links(root)
    lead = {"name": "lead", "input": "midi", "device": "pickup", "chain": [{"name": "lead_synth", "uri": JX10}]}
    before = rig_file(root, "guitar_vocal").read_bytes()
    status, body = add(agent, lead)
    assert status == 409 and body["code"] == "restarts", body
    assert [r["code"] for r in body["why"]] == ["host"], "no MIDI input is open for the pickup"
    assert rig_file(root, "guitar_vocal").read_bytes() == before and runner.calls == []
    status, body = add(agent, lead, restart=True)
    assert status == 200 and body["how"] == "restart" and runner.calls[0][0] == "down", body


def test_an_input_that_cannot_be_linked_fails_the_step_and_restarts(root):
    """The graph refused the link: a channel that would be silent is not
    played as added. The switch's rule for any step that fails: a restart
    into the file, which wires the rig afresh."""
    agent, world, fake, runner = agent_with_links(root, problems=["not linked: a -> b: refused"])
    status, body = add(agent, VOX2)
    assert status == 200 and body["how"] == "restart", body
    assert "not linked: a -> b: refused" in body["why"][0]["detail"]
    assert "add_track" not in ops(fake)


def test_an_agent_with_no_way_to_link_plans_the_add_as_a_restart_and_asks(root):
    agent, world, fake, runner = make_agent(root)
    assert agent.channel_links is None
    before = rig_file(root, "guitar_vocal").read_bytes()
    status, body = add(agent, VOX2)
    assert status == 409 and body["code"] == "restarts", body
    assert [r["code"] for r in body["why"]] == ["track_added"], "not tried live and failed into a restart"
    assert rig_file(root, "guitar_vocal").read_bytes() == before and fake.calls == []
    status, body = add(agent, VOX2, restart=True)
    assert status == 200 and body["how"] == "restart" and runner.calls[0][0] == "down", body


@pytest.mark.parametrize("body, said", [
    ({}, "'channel' must be a channel"),
    ({"channel": "vox2"}, "'channel' must be a channel"),
    ({"channel": {"input": "vocal-in"}}, "'channel' must be a channel"),
    ({"channel": VOX2, "restart": "yes"}, "'restart' must be true or false"),
    ({"channel": VOX2, "rig": ""}, "'rig' must name the rig"),
    ({"channel": VOX2, "from": "x"}, "is not read here"),
])
def test_a_body_that_is_not_an_add_is_a_bad_request(root, body, said):
    agent, world, fake, runner = agent_with_links(root)
    status, answer = call(agent, "POST", "/rig/channels/add", json=body)
    assert status == 400 and said in answer.get("reason", "") + str(answer), answer


def test_an_add_meant_for_another_rig_is_refused(root):
    agent, world, fake, runner = agent_with_links(root)
    status, body = add(agent, VOX2, rig="electric-delay")
    assert status == 409 and body["code"] == "changed", body


def test_a_name_the_rig_has_is_the_compilers_refusal(root):
    agent, world, fake, runner = agent_with_links(root)
    status, body = add(agent, dict(VOX2, name="vocal", chain=[]))
    assert status == 409 and body["code"] == "rig_problem" and "appears twice" in body["reason"], body
