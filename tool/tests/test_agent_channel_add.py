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
# On a role of its own (`more_roles`): a channel added live on an input a
# running channel plays from is a restart, asked (`shared_input`, below).
VOX2 = {"name": "vox2", "input": "mic-in", "width": "mono", "level": -3.0,
        "chain": [{"name": "vox2_drive", "uri": OVERDRIVE}]}


@pytest.fixture(autouse=True)
def more_roles(root, monkeypatch):
    """The checkout's machine file given two more inputs, a USB mic and a
    line in, each one port fed to both halves of a stereo channel, so a
    channel can be added on an input no running channel plays from. And no
    pw-top: the load before an add (#137) is the stand-in's to say, and
    unread it refuses nothing."""
    from rig_fixtures import FROZEN_MACHINE
    from sushi_rig import top

    path = root / "machines" / FROZEN_MACHINE.name
    raw = yaml.safe_load(path.read_text())
    raw["roles"]["mic-in"] = {"ports": ["USB mic:capture_MONO"], "mono_to_stereo": True}
    raw["roles"]["line-in"] = {"ports": ["Line box:capture_MONO"], "mono_to_stereo": True}
    path.write_text(yaml.safe_dump(raw, sort_keys=False))

    def no_pw_top(timeout):
        raise top.LoadError("no pw-top here (test)", "failed")

    monkeypatch.setattr(top, "read_pw_top", no_pw_top)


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
    agent.channel_input_links = FakeLinks(fake, problems).links()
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
    assert ("link", "vox2", "mic-in", world.machine.name) in fake.calls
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
    status, body = add(agent, dict(VOX2, name="vox3", input="line-in", chain=[]))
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
    for name, role in (("vox2", "mic-in"), ("vox3", "line-in")):
        status, body = add(agent, dict(VOX2, name=name, input=role, width="stereo", chain=[]))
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


def test_an_input_the_graph_will_not_link_is_refused_the_file_put_back_and_the_rig_untouched(root):
    """#428's review, M1, a deliberate change: this was a restart. The graph
    refused the link (or a port went missing since it was checked), and
    Sushi has not been asked for the track: a restart would stop the sound
    mid-song to wire one channel, so the add is refused instead, 409
    `not_wired`, the file as it was, no Undo step, and any link made of the
    input taken away again."""
    agent, world, fake, runner = agent_with_links(root, problems=["not linked: a -> b: refused"])
    path = rig_file(root, "guitar_vocal")
    before = path.read_bytes()
    status, body = add(agent, VOX2)
    assert status == 409 and body["code"] == "not_wired", body
    assert body["written"] is False and body["ok"] is False, body
    assert "vox2 was not added: its input could not be linked" in body["reason"], body["reason"]
    assert "not linked: a -> b: refused" in body["reason"] and "plays on untouched" in body["reason"]
    assert path.read_bytes() == before, "the file is put back"
    assert runner.calls == [], "no restart"
    assert ops(fake) == ["link", "unlink"], "the half made of the input is taken away; Sushi is not asked"
    assert "vox2" not in fake.chains
    status, undo = call(agent, "GET", "/undo")
    assert undo["next"] is None, "nothing was done, so there is nothing to undo"
    status, health = call(agent, "GET", "/health")
    assert "vox2 was not added" in health["agent"]["last_error"]["message"]


def test_a_track_sushi_would_not_add_has_its_input_links_taken_away_before_the_restart(root):
    """Linked, then Sushi failed the track: the links go, read from the next
    rig's track (the running rig has none, and before #428's review the
    unlink read the running rig's and took nothing away), and the switch
    restarts into the file, as one that fails part-way does."""
    from sushi_rig.live import LiveError

    agent, world, fake, runner = agent_with_links(root)
    fake.fail, fake.fail_on = LiveError("Sushi said no (test)"), "add_track"
    status, body = add(agent, VOX2)
    assert body["how"] == "restart" and runner.calls[0][0] == "down", body
    assert ops(fake) == ["link", "add_track", "unlink"], fake.calls
    assert ("unlink", "vox2", "mic-in", world.machine.name) in fake.calls


def test_a_port_not_in_the_graph_is_asked_as_a_restart_before_anything_is_written(root):
    """#428's review, M1: a device unplugged is found before the add is
    planned (`Links.check`), and asked as the restart it needs; agreed to,
    it is made by one, not tried live."""
    agent, world, fake, runner = make_agent(root)
    links = FakeLinks(fake)
    asked = []

    def check(track, source, machine):
        asked.append((track["name"], source))
        return ["not linked: USB mic:capture_MONO -> sushi:audio_input_4: USB mic:capture_MONO is not in the graph"]

    agent.channel_input_links = livechannel.Links(link=links.link, unlink=links.unlink, check=check)
    before = rig_file(root, "guitar_vocal").read_bytes()
    status, body = add(agent, VOX2)
    assert status == 409 and body["code"] == "restarts", body
    assert [r["code"] for r in body["why"]] == ["not_in_graph"], body["why"]
    assert "vox2's input (mic-in)" in body["why"][0]["detail"] and "is not in the graph" in body["why"][0]["detail"]
    assert rig_file(root, "guitar_vocal").read_bytes() == before and fake.calls == [] and runner.calls == []
    assert asked == [("vox2", "mic-in")]
    status, body = add(agent, VOX2, restart=True)
    assert status == 200 and body["how"] == "restart" and runner.calls[0][0] == "down", body
    assert "link" not in ops(fake), "not tried live"


def test_a_channel_on_an_input_a_running_channel_plays_is_asked_as_a_restart(root):
    """#428's review, M2: a blend made live would sum a chunk (64 samples)
    behind the channel already on that input, a comb filter, until the next
    start. So it is a restart, asked, and the answer says why."""
    agent, world, fake, runner = agent_with_links(root)
    before = rig_file(root, "guitar_vocal").read_bytes()
    blend = dict(VOX2, input="vocal-in")
    status, body = add(agent, blend)
    assert status == 409 and body["code"] == "restarts", body
    assert [r["code"] for r in body["why"]] == ["shared_input"], body["why"]
    detail = body["why"][0]["detail"]
    assert "'vox2' plays from vocal-in, as 'vocal' does" in detail and "comb filter" in detail, detail
    assert "375 Hz" in detail
    assert rig_file(root, "guitar_vocal").read_bytes() == before and fake.calls == [] and runner.calls == []
    status, body = add(agent, blend, restart=True)
    assert status == 200 and body["how"] == "restart" and runner.calls[0][0] == "down", body
    assert "link" not in ops(fake) and "add_track" not in ops(fake)


def test_an_add_over_the_load_budget_is_refused_before_anything_is_written(root, monkeypatch):
    """#428's review, M3: the CPU check a plugin's live add makes (#137,
    `top.add_budget`), before the file is written."""
    from sushi_rig import top

    sample = (Path(__file__).parent / "fixtures" / "pw-top-b-n2.txt").read_text(encoding="utf-8")
    assert "0.00  0.03    0" in sample
    agent, world, fake, runner = agent_with_links(root)
    agent.pw_top = lambda timeout: sample.replace("0.00  0.03    0", "0.00  0.85    0")  # Sushi's B/Q
    before = rig_file(root, "guitar_vocal").read_bytes()
    status, body = add(agent, VOX2)
    assert status == 409 and body["code"] == "over_budget", body
    assert body["reason"].startswith("the rig is using 85%") and body["load"]["measured"] == 0.85, body
    assert rig_file(root, "guitar_vocal").read_bytes() == before and fake.calls == [] and runner.calls == []
    agent.pw_top = lambda timeout: sample
    agent._load_last = None  # the refused reading's sample, shared for a while, let go
    status, body = add(agent, VOX2)
    assert status == 200 and body["load"] == {"measured": 0.03, "budget": top.ADD_BUDGET}, body


def test_the_sends_ramp_waits_the_settle_of_the_block_pw_top_measured(root):
    """#428's review, L1: a send's bypass ramp moves only as Sushi processes
    audio, a block at a time, so the wait is `ramp.settle` of the block, the
    master dip's wait, not a fixed 30 ms (8 ms to spare at a 1024 quantum,
    none at 2048)."""
    from sushi_rig import ramp

    agent, world, fake, runner = agent_with_links(root)
    assert add(agent, VOX2)[0] == 200
    agent._block_s = 2048 / 48000
    assert call(agent, "POST", "/rig/channels/vox2/remove", json={"restart": False})[0] == 200
    assert fake.settled == [("add_track", ramp.settle(None)), ("remove_track", ramp.settle(2048 / 48000))]
    assert ramp.settle(2048 / 48000) > 0.03 + 2048 / 48000 - 0.001


def test_a_run_whose_state_file_names_no_machine_plans_the_add_as_a_restart(root):
    """#428's review, L4: with no machine file the links cannot be planned,
    so the add is the restart it would end in, asked, not a step that fails."""
    from sushi_rig.machine import machine_path

    agent, world, fake, runner = agent_with_links(root)
    # A state file an older `up` wrote: the compile falls back to this
    # host's machine file, given here as the run's own.
    machine_path(root).write_bytes(world.machine.read_bytes())
    del world.state["machine"]
    status, body = add(agent, VOX2)
    assert status == 409 and body["code"] == "restarts", body
    assert [r["code"] for r in body["why"]] == ["track_added"], body["why"]
    assert fake.calls == [] and runner.calls == []


def test_a_channels_input_links_and_a_channel_amps_links_are_two_arguments():
    """The patchbay links into a live-added track's input (#400,
    `channel_input_links`, a `livechannel.Links`) and the look at a channel
    amp's links (#128 part 5, `channel_links`, a callable) are each their
    own argument: once both were named `channel_links`, and the merge of
    the two did not compile. Each goes where it is read, and neither
    reaches the other's place."""
    from sushi_rig import agent as agent_module

    links = livechannel.Links(link=lambda *a: {}, unlink=lambda *a: [], check=None)

    def look(client):
        return None

    made = []
    try:
        made.append(agent_module.Agent(channel_input_links=links))
        assert made[-1].channel_input_links is links
        assert made[-1]._channel_links_look is agent_module._channel_links
        made.append(agent_module.Agent(channel_links=look))
        assert made[-1]._channel_links_look is look
        assert made[-1].channel_input_links is None
    finally:
        for agent in made:
            agent._executor.shutdown(wait=True, cancel_futures=True)


def test_serve_gives_the_agent_its_input_links_by_their_own_name(monkeypatch):
    """`_serve_on` makes the agent with the real patchbay links
    (`livechannel.Links.at()`) as `channel_input_links`, and leaves part 5's
    `channel_links` to its default: the wiring the rename (#428's merge of
    #466) had no test for. The agent is a stub that keeps what it was given
    and stops `_serve_on` there, before anything is served."""
    from sushi_rig import agent as agent_module

    sentinel = object()
    made: dict = {}

    class Stop(Exception):
        pass

    def stub(**kwargs):
        made.update(kwargs)
        raise Stop

    monkeypatch.setattr(livechannel.Links, "at", staticmethod(lambda *a, **k: sentinel))
    monkeypatch.setattr(agent_module, "Agent", stub)
    with pytest.raises(Stop):
        agent_module._serve_on("127.0.0.1", 0, [], None, (), play_log={"enabled": False})
    assert made["channel_input_links"] is sentinel, made
    assert "channel_links" not in made, made


def test_an_agent_with_no_way_to_link_plans_the_add_as_a_restart_and_asks(root):
    agent, world, fake, runner = make_agent(root)
    assert agent.channel_input_links is None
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


# --------------------------------------------------------------------------- #
# #428's re-review
# --------------------------------------------------------------------------- #

def test_an_undo_whose_channel_cannot_be_relinked_puts_the_file_back_and_keeps_the_step(root):
    """Low 1: the Undo of a live removal puts the channel back live; the
    graph refusing its link, before Sushi changed, is refused as the add's
    route refuses it. Before, it answered 200 "Undone" with `how: restart`
    and said nothing was changed, with the file holding the channel again."""
    agent, world, fake, runner = agent_with_links(root)
    path = rig_file(root, "guitar_vocal")
    status, body = call(agent, "POST", "/rig/channels/vocal/remove", json={"restart": False})
    assert status == 200 and body["how"] == "live", body
    removed = path.read_bytes()
    agent.channel_input_links = FakeLinks(fake, ["not linked: a -> b: refused"]).links()
    fake.calls.clear()
    status, body = call(agent, "POST", "/undo", json={"restart": False})
    assert status == 409 and body["code"] == "not_wired", body
    assert "could not have its input linked" in body["reason"] and "not linked: a -> b: refused" in body["reason"]
    assert "plays on untouched" in body["reason"] and body["written"] is False, body
    assert path.read_bytes() == removed, "the file is what the rig plays again"
    assert runner.calls == [] and "add_track" not in ops(fake) and "vocal" not in fake.chains
    status, undo = call(agent, "GET", "/undo")
    assert undo["next"]["label"] == "remove channel vocal", "the step stays, to be tried again"
    agent.channel_input_links = FakeLinks(fake).links()
    status, body = call(agent, "POST", "/undo", json={"restart": False})
    assert status == 200 and fake.chains.get("vocal"), body


def test_a_refused_add_says_the_take_it_finished_and_not_that_nothing_changed(root, monkeypatch):
    """Low 2: every switch finishes a take recording before it touches the
    rig (`_finish_take`), and the link is refused after that: the refusal
    says so rather than "nothing was changed"."""
    agent, world, fake, runner = agent_with_links(root, problems=["not linked: a -> b: refused"])

    async def finish(origin, by):
        return {"name": "riff-idea", "by": by, "problems": []}

    monkeypatch.setattr(agent, "_finish_take", finish)
    status, body = add(agent, VOX2)
    assert status == 409 and body["code"] == "not_wired", body
    assert body["take"]["name"] == "riff-idea", body
    assert "the take 'riff-idea' that was recording was finished first" in body["reason"], body["reason"]
    assert "nothing was changed" not in body["reason"].lower()


def finishing_a_take(agent, monkeypatch, remembered=None):
    """A take running when the switch starts: `_finish_take` finishes it,
    as before every switch; and, with `remembered`, each reason the agent
    remembers for /health, by command."""
    async def finish(origin, by):
        return {"name": "riff-idea", "by": by, "problems": []}

    monkeypatch.setattr(agent, "_finish_take", finish)
    if remembered is not None:
        original = agent._remember

        def remember(command, reason, kind="request"):
            remembered.append((tuple(command or ()), reason))
            return original(command, reason, kind)

        monkeypatch.setattr(agent, "_remember", remember)


TAKE_SAID = "the take 'riff-idea' that was recording was finished first"


def test_the_switchs_own_refusal_names_the_take_it_finished(root, monkeypatch):
    """#428's re-review, Low A: the switch's not_wired reason (remembered for
    /health under the switch) says the take was finished, as the add's does."""
    agent, world, fake, runner = agent_with_links(root, problems=["not linked: a -> b: refused"])
    remembered = []
    finishing_a_take(agent, monkeypatch, remembered)
    status, body = add(agent, VOX2)
    assert status == 409 and body["code"] == "not_wired", body
    (switch,) = [reason for command, reason in remembered if command[:1] == ("switch",)]
    assert "not switched to guitar_vocal" in switch and TAKE_SAID in switch, switch
    assert "The rig was not changed" in switch


def test_an_undo_refused_for_its_link_names_the_take_it_finished_and_carries_it(root, monkeypatch):
    """#428's re-review, Low A: the Undo's not_wired refusal says the take
    was finished, and carries it (`take`), as the add's refusal does."""
    agent, world, fake, runner = agent_with_links(root)
    status, body = call(agent, "POST", "/rig/channels/vocal/remove", json={"restart": False})
    assert status == 200 and body["how"] == "live", body
    agent.channel_input_links = FakeLinks(fake, ["not linked: a -> b: refused"]).links()
    finishing_a_take(agent, monkeypatch)
    status, body = call(agent, "POST", "/undo", json={"restart": False})
    assert status == 409 and body["code"] == "not_wired", body
    assert TAKE_SAID in body["reason"], body["reason"]
    assert body["take"] == {"name": "riff-idea", "by": "switch", "problems": []}, body


def test_a_refused_add_puts_the_file_back_atomically(root, monkeypatch):
    """Low 3: the file goes back by `saves.restore` (a scratch file, then a
    rename), never written over in place, where a crash halfway would leave
    half a rig file."""
    from sushi_rig import saves

    agent, world, fake, runner = agent_with_links(root, problems=["not linked: a -> b: refused"])
    path = rig_file(root, "guitar_vocal")
    before = path.read_bytes()
    restored = []
    original = saves.restore

    def restore(where, data):
        restored.append(Path(where))
        return original(where, data)

    monkeypatch.setattr(saves, "restore", restore)
    status, body = add(agent, VOX2)
    assert status == 409 and body["code"] == "not_wired", body
    assert restored == [path] and path.read_bytes() == before


def test_a_refused_add_keeps_no_revert_point_and_a_made_one_keeps_it(root):
    """Low 3: the file as it was is kept for Revert once the add stands; a
    refused add puts the file back (`saves.restore`) and keeps none."""
    from sushi_rig import saves

    agent, world, fake, runner = agent_with_links(root, problems=["not linked: a -> b: refused"])
    before = saves.snapshots(root, "guitar_vocal")[0]
    status, body = add(agent, VOX2)
    assert status == 409 and "kept_before" not in body, body
    assert saves.snapshots(root, "guitar_vocal")[0] == before
    agent.channel_input_links = FakeLinks(fake).links()
    status, body = add(agent, VOX2)
    assert status == 200 and body["kept_before"]["how"] == "before adding vox2", body
    after = saves.snapshots(root, "guitar_vocal")[0]
    assert len(after) == len(before) + 1 and after[0]["how"] == "before adding vox2"


def test_a_link_refused_after_a_step_was_applied_restarts_rather_than_refuses(root):
    """M1's line: only a link refused at the switch's first step, with
    nothing applied, is refused. Here the file also bypasses a plugin of
    the guitar's, a step before the add (bypass on comes first): Sushi has
    changed, so the switch restarts, as one that fails part-way does."""
    agent, world, fake, runner = agent_with_links(root, problems=["not linked: a -> b: refused"])
    path = rig_file(root, "guitar_vocal")
    raw = yaml.safe_load(path.read_text())
    first = raw["channels"][0]["chain"][0]
    first["bypassed"] = True
    rigfile.write_rig(path, raw)
    status, body = add(agent, VOX2)
    assert body.get("how") == "restart", {k: body.get(k) for k in ("code", "reason")}
    assert runner.calls[0][0] == "down", runner.calls
    assert [s["op"] for s in body["plan"]] == ["bypass", "add_track"], body["plan"]
    assert ("set_bypass", first["name"], True) in [c[:3] for c in fake.calls], "the step before was applied"
    assert "not linked: a -> b: refused after 1 of 2 steps had been applied" in body["why"][0]["detail"]


def test_a_graph_check_that_cannot_be_made_is_a_restart_asked(root):
    agent, world, fake, runner = make_agent(root)
    links = FakeLinks(fake)

    def check(track, source, machine):
        raise RuntimeError("pw-dump would not answer (test)")

    agent.channel_input_links = livechannel.Links(link=links.link, unlink=links.unlink, check=check)
    status, body = add(agent, VOX2)
    assert status == 409 and body["code"] == "restarts", body
    assert [r["code"] for r in body["why"]] == ["not_in_graph"]
    assert "the graph could not be read: RuntimeError: pw-dump would not answer (test)" in body["why"][0]["detail"]
    assert fake.calls == [] and runner.calls == []


def test_the_load_is_read_again_under_the_lock_when_an_add_went_in_meanwhile(root):
    """M3: a reading made while another add went in (`_load_gen` moved) is
    of the rig without it, so it is read again, and that one decides."""
    sample = (Path(__file__).parent / "fixtures" / "pw-top-b-n2.txt").read_text(encoding="utf-8")
    agent, world, fake, runner = agent_with_links(root)
    reads = []

    def pw_top(timeout):
        reads.append(timeout)
        if len(reads) == 1:
            agent._load_gen += 1  # another add went in during this reading
            return sample
        return sample.replace("0.00  0.03    0", "0.00  0.85    0")

    agent.pw_top = pw_top
    before = rig_file(root, "guitar_vocal").read_bytes()
    status, body = add(agent, VOX2)
    assert status == 409 and body["code"] == "over_budget", body
    assert len(reads) == 2 and rig_file(root, "guitar_vocal").read_bytes() == before


def refusing_restart(monkeypatch):
    from sushi_rig import agent as agent_module
    from sushi_rig.rig import RigError

    def check(name, root, machine):
        raise RigError(f"{name}.yaml cannot be wired on this machine:\n  a port went (test)")

    monkeypatch.setattr(agent_module, "_restart_switch_check", check)


NOTHING_SENT = (
    "guitar_vocal's file was written (with vox2), but the rig was not switched to it: not switched to "
    "guitar_vocal: its live switch failed (failed: Sushi: RuntimeError: Sushi would not answer (test)), and it "
    "would not come up by restart: guitar_vocal.yaml cannot be wired on this machine: a port went (test). "
    "Nothing was stopped: guitar_vocal plays on.{take} Restart the rig to play the file as it is now.")


@pytest.mark.parametrize("take", [False, True], ids=["no take", "a take"])
def test_an_add_whose_live_switch_sent_nothing_and_would_not_come_up_says_so_whole(root, monkeypatch, take):
    """The live add fails before a step is planned (Sushi cannot be read),
    and the restart's check refuses the rig: nothing is stopped. The 409's
    whole text: one full stop between sentences, no "unless the switch got
    part-way" after "Nothing was stopped", and the take the switch finished
    named, and carried, as not_wired's is."""
    agent, world, fake, runner = agent_with_links(root)
    if take:
        finishing_a_take(agent, monkeypatch)
    refusing_restart(monkeypatch)
    fake.fail = RuntimeError("Sushi would not answer (test)")
    status, body = add(agent, VOX2)
    assert status == 409 and body["code"] == "not_switched" and runner.calls == [], body
    said = (" The take 'riff-idea' that was recording was finished first, as before any switch: start another "
            "to go on recording.") if take else ""
    assert body["reason"] == NOTHING_SENT.format(take=said), body["reason"]
    assert (body.get("take") or {}).get("name") == ("riff-idea" if take else None), body


PART_WAY = (
    "guitar_vocal's file was written (with vox2), but the rig was not switched to it: RuntimeError: the "
    "switch broke off (test). It keeps playing as it was, unless the switch got part-way; restart it to play "
    "the file as it is now.")


def test_an_add_whose_switch_raised_says_it_may_have_got_part_way_whole(root, monkeypatch):
    """The other form of the revert's wording (`_revert_switch`): the switch
    raised something that is not a refusal, so it may have changed the rig
    before it stopped. The 409's whole text says so, after one full stop,
    and asks for a restart; the file stays written."""
    agent, world, fake, runner = agent_with_links(root)

    async def broke_off(*args, **kwargs):
        raise RuntimeError("the switch broke off (test)")

    monkeypatch.setattr(agent, "_switch_held", broke_off)
    status, body = add(agent, VOX2)
    assert status == 409 and body["code"] == "not_switched" and runner.calls == [], body
    assert body["reason"] == PART_WAY, body["reason"]
    assert body.get("written") is True and "take" not in body, body
    assert "vox2" in rig_file(root, "guitar_vocal").read_text()


def test_a_not_wired_refusal_names_the_take_as_a_clause(root, monkeypatch):
    """The other form of the one wording (`_take_note`): after a reason that
    does not end a sentence, "; but the take ...", the whole 409 text."""
    agent, world, fake, runner = agent_with_links(root, problems=["not linked: a -> b: refused"])
    finishing_a_take(agent, monkeypatch)
    status, body = add(agent, VOX2)
    assert status == 409 and body["code"] == "not_wired", body
    assert body["reason"] == (
        "vox2 was not added: its input could not be linked (not linked: a -> b: refused after 0 of 1 steps had "
        "been applied), so guitar_vocal.yaml is as it was and the rig plays on untouched; but the take "
        "'riff-idea' that was recording was finished first, as before any switch: start another to go on "
        "recording"), body["reason"]


def test_an_undo_whose_live_switch_sent_nothing_and_would_not_come_up_carries_the_take(root, monkeypatch):
    agent, world, fake, runner = agent_with_links(root)
    status, body = call(agent, "POST", "/rig/channels/vocal/remove", json={"restart": False})
    assert status == 200 and body["how"] == "live", body
    finishing_a_take(agent, monkeypatch)
    refusing_restart(monkeypatch)
    fake.fail = RuntimeError("Sushi would not answer (test)")
    status, body = call(agent, "POST", "/undo", json={"restart": False})
    assert runner.calls == [], (status, body)
    assert body["take"]["name"] == "riff-idea", body
