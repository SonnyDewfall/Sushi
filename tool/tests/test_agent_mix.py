"""A channel's place in the mix, live (#141): POST /live/level, /live/pan
and /live/mute against a stand-in Sushi with a channel and its sends, the
refusals of one of two sends set alone, undo, a pedal's mute on two sends,
and a muted channel's sends checked after a start."""

from __future__ import annotations

import asyncio
import copy

import pytest
from aiohttp.test_utils import TestClient, TestServer

from sushi_rig import agent as agent_module
from sushi_rig import history, midi_listener, ramp, rigfile
from sushi_rig.agent import Agent, _MidiOrigin, mixes, muted_sends, pedal_channels, undo_inverse

LEFT, RIGHT = "gtr_send", "gtr_send_r"
UP = {"verdict": "running", "running": True, "config_name": "duo", "message": "duo, up 2m"}


class MixLive:
    """A Sushi with one channel, `gtr`, its send (and right send when
    `panned`), and a master whose gain a dip turns down. Records each write."""

    def __init__(self, level=-6.0, pan=0.0, muted=False, add=True):
        self.chains = {"gtr": ["comp", LEFT], "master": ["master_return", "master_limiter"]}
        self.values = {("master", "gain"): 0.8, ("comp", "attack"): 0.1}
        self.bypassed = {"comp": False, LEFT: muted, "master_limiter": False}
        if pan:
            self.chains["gtr"].append(RIGHT)
            left, right = rigfile.side_gains(level, pan)
            self.values[(LEFT, "gain")], self.values[(RIGHT, "gain")] = left, right
            self.bypassed[RIGHT] = muted
        else:
            self.values[(LEFT, "gain")] = rigfile.level_to_gain(level)
        self.calls = []
        if not add:
            self.add_send = None

    def connect(self):
        return 1

    def disconnect(self, connection):
        pass

    def _known(self, processor):
        return processor in self.chains or any(processor in chain for chain in self.chains.values())

    def parameter(self, c, processor, name):
        self.calls.append(("parameter", processor, name))
        names = {n for p, n in self.values if p == processor}
        return {"chains": copy.deepcopy(self.chains),
                "parameters": {n: {"automatable": True} for n in names} if self._known(processor) else None,
                "value": self.values.get((processor, name))}

    def bypass(self, c, processor):
        self.calls.append(("bypass", processor))
        return {"chains": copy.deepcopy(self.chains), "bypassed": self.bypassed.get(processor)}

    def set_parameter(self, c, processor, name, value):
        self.calls.append(("set_parameter", processor, name, value, self.values[("master", "gain")]))
        self.values[(processor, name)] = value

    def set_parameters(self, c, changes):
        self.calls.append(("set_parameters", list(changes)))
        for processor, name, value in changes:
            self.values[(processor, name)] = value

    def set_bypass(self, c, processor, bypassed):
        self.calls.append(("set_bypass", processor, bypassed))
        self.bypassed[processor] = bypassed

    def add_send(self, c, track, left, right, bypassed):
        # The master is down while it goes in: the dip's.
        self.calls.append(("add_send", track, left, right, bypassed, self.values[("master", "gain")]))
        self.chains[track].append(track + rigfile.RIGHT_SEND_SUFFIX)
        self.values[(track + rigfile.SEND_SUFFIX, "gain")] = left
        self.values[(track + rigfile.RIGHT_SEND_SUFFIX, "gain")] = right
        self.bypassed[track + rigfile.RIGHT_SEND_SUFFIX] = bypassed

    def snapshot(self, c):
        processors = {}
        for (processor, name), value in self.values.items():
            processors.setdefault(processor, {"parameters": {}})["parameters"][name] = value
        for processor, state in self.bypassed.items():
            processors.setdefault(processor, {"parameters": {}})["bypassed"] = state
        return {"processors": processors, "tracks": copy.deepcopy(self.chains), "parameter_info": {}}

    def writes(self):
        return [c for c in self.calls if c[0] in ("set_parameter", "set_parameters", "set_bypass", "add_send")]


class Switching:
    """The running config, for the pedals and the mutes it states."""

    def __init__(self, config=None):
        self.config = config or {}

    def read_state(self):
        return {"config": "running.json"}

    def read_config(self, path):
        return self.config


def mix_agent(live=None, config=None):
    live = live or MixLive()
    agent = Agent(live=live, describe=lambda: dict(UP), switching=Switching(config), sleep=_no_wait)
    return agent, live


async def _no_wait(seconds):
    return None


def served(agent, test):
    async def go():
        async with TestClient(TestServer(agent.app())) as client:
            return await test(client)

    return asyncio.run(go())


def call(agent, method, path, **kwargs):
    async def test(client):
        response = await client.request(method, path, **kwargs)
        return response.status, await response.json()

    return served(agent, test)


def calls(agent, *requests):
    async def test(client):
        out = []
        for method, path, body in requests:
            response = await client.request(method, path, json=body)
            out.append((response.status, await response.json()))
        return out

    return served(agent, test)


def gain(live, processor):
    return live.values[(processor, "gain")]


# --------------------------------------------------------------------------- #
# The routes
# --------------------------------------------------------------------------- #

def test_a_level_on_a_channel_with_one_send_sets_its_gain_and_is_logged_as_a_level():
    agent, live = mix_agent()
    status, body = call(agent, "POST", "/live/level", json={"channel": "gtr", "level": -3.0})
    assert status == 200, body
    assert gain(live, LEFT) == pytest.approx(rigfile.level_to_gain(-3.0))
    assert (body["op"], body["args"]) == ("level", {"channel": "gtr", "level": -3.0, "pan": 0.0})
    assert body["previous"]["level"] == -6.0 and body["previous"]["pan"] == 0.0
    assert body["previous"]["gains"] == {LEFT: pytest.approx(rigfile.level_to_gain(-6.0))}
    assert RIGHT not in live.chains["gtr"], "no second send for a level at the centre"


def test_panning_a_channel_with_one_send_adds_its_right_send_inside_the_dip():
    agent, live = mix_agent()
    status, body = call(agent, "POST", "/live/pan", json={"channel": "gtr", "pan": -50})
    assert status == 200, body
    (added,) = [c for c in live.calls if c[0] == "add_send"]
    left, right = rigfile.side_gains(-6.0, -0.5)
    assert added[1:5] == ("gtr", pytest.approx(left), pytest.approx(right), False)
    assert added[5] == ramp.FLOOR, "the master was down while it went in"
    assert body["dip"]["made"] is True and live.values[("master", "gain")] == pytest.approx(0.8)
    assert (body["op"], body["args"]) == ("pan", {"channel": "gtr", "level": -6.0, "pan": -50})
    assert live.chains["gtr"] == ["comp", LEFT, RIGHT]


def test_a_muted_channel_panned_live_gets_its_right_send_bypassed():
    agent, live = mix_agent(MixLive(muted=True))
    status, _ = call(agent, "POST", "/live/pan", json={"channel": "gtr", "pan": 30})
    assert status == 200
    assert [c for c in live.calls if c[0] == "add_send"][0][4] is True and live.bypassed[RIGHT] is True


def test_a_channel_with_two_sends_sets_both_sides_together_and_keeps_its_pan_on_a_level():
    agent, live = mix_agent(MixLive(pan=0.4))
    (s1, level), (s2, pan) = calls(agent, ("POST", "/live/level", {"channel": "gtr", "level": -10.0}),
                                   ("POST", "/live/pan", {"channel": "gtr", "pan": 0.0}))
    assert (s1, s2) == (200, 200)
    sets = [c for c in live.calls if c[0] == "set_parameters"]
    assert sets[0][1] == [(LEFT, "gain", pytest.approx(rigfile.side_gains(-10.0, 0.4)[0])),
                          (RIGHT, "gain", pytest.approx(rigfile.side_gains(-10.0, 0.4)[1]))]
    assert level["args"] == {"channel": "gtr", "level": -10.0, "pan": 40}
    # Back to the centre: both sends kept, each at the level, until the rig reloads.
    assert pan["args"] == {"channel": "gtr", "level": -10.0, "pan": 0.0}
    assert live.chains["gtr"] == ["comp", LEFT, RIGHT]
    assert gain(live, LEFT) == pytest.approx(gain(live, RIGHT)) == pytest.approx(rigfile.level_to_gain(-10.0))
    assert not [c for c in live.calls if c[0] == "add_send"]


def test_a_pan_whose_louder_side_would_be_over_the_top_is_refused_with_nothing_set():
    agent, live = mix_agent(MixLive(level=22.0))
    status, body = call(agent, "POST", "/live/pan", json={"channel": "gtr", "pan": 100})
    assert status == 400 and "over the send's top" in body["reason"]
    assert live.writes() == []


@pytest.mark.parametrize("path, body, said", [
    ("/live/level", {"channel": "gtr"}, "'level' is required"),
    ("/live/level", {"channel": "gtr", "level": 30}, "from -120 to 24"),
    ("/live/pan", {"channel": "gtr", "pan": -150}, "outside -100 (left) to 100 (right), a percentage"),
    ("/live/pan", {"channel": "gtr", "pan": True}, "a whole number from -100 (left) to 100 (right)"),
    ("/live/pan", {"channel": "gtr", "pan": 0.5}, "a pan is a percentage now, -100 (left) to 100 (right): for "
                                                  "this one write 50"),
    ("/live/pan", {"channel": "gtr", "pan": 33.3}, "must be a whole percentage: write 33"),
    ("/live/mute", {"channel": "gtr", "muted": "yes"}, "true or false"),
    ("/live/mute", {"channel": "gtr", "muted": True, "send": "x"}, "unknown key"),
    ("/live/level", {"channel": "", "level": 0}, "non-empty"),
    ("/live/level", {"channel": "master", "level": 0}, "no channel 'master'"),
    ("/live/level", {"channel": "bass", "level": 0}, "no channel 'bass'"),
])
def test_a_mix_request_that_is_not_one_is_refused_400(path, body, said):
    agent, live = mix_agent()
    status, answer = call(agent, "POST", path, json=body)
    assert status == 400 and said in answer["reason"]
    assert live.writes() == []


def test_a_pan_is_a_whole_percentage_as_the_rig_file_holds_it():
    """The owner's decision of 2026-12-17: -100 (left) to 100 (right)."""
    agent, live = mix_agent()
    status, body = call(agent, "POST", "/live/pan", json={"channel": "gtr", "pan": 33.0})
    assert status == 200 and body["args"]["pan"] == 33 and type(body["args"]["pan"]) is int
    left, right = rigfile.side_gains(-6.0, 0.33)
    assert gain(live, LEFT) == pytest.approx(left) and gain(live, RIGHT) == pytest.approx(right), \
        "33 percent is Sushi's 0.33"


@pytest.mark.parametrize("binding", [
    {"control": "exp1", "cc": 7, "snap": "gtr", "heel": 0, "low": 0.5, "high": 0.8},
    {"control": "exp2", "cc": 8, "blend": ["gtr", "vox"], "sends": ["gtr_send", "vox_send"]},
])
@pytest.mark.parametrize("path, body", [
    ("/live/pan", {"channel": "gtr", "pan": 50}),
    ("/live/level", {"channel": "gtr", "level": -3.0}),
])
def test_a_pedal_channels_level_and_pan_are_refused_409_pointing_to_the_rig_file(binding, path, body):
    agent, live = mix_agent(config={rigfile.AGENT_BINDINGS: [binding]})
    status, answer = call(agent, "POST", path, json=body)
    assert status == 409 and answer["code"] == "pedal"
    assert f"{binding['control']} pedal's" in answer["reason"] and "in the rig file" in answer["reason"]
    assert live.writes() == []


def test_a_pedal_channel_may_still_be_muted():
    agent, live = mix_agent(config={rigfile.AGENT_BINDINGS: [
        {"control": "exp1", "cc": 7, "snap": "gtr", "heel": 0, "low": 0.5, "high": 0.8}]})
    assert call(agent, "POST", "/live/mute", json={"channel": "gtr", "muted": True})[0] == 200


def test_panning_without_a_live_add_is_a_restart_not_a_half_pan():
    agent, live = mix_agent(MixLive(add=False))
    status, body = call(agent, "POST", "/live/pan", json={"channel": "gtr", "pan": 50})
    assert status == 409 and body["code"] == "restart" and "`pan:`" in body["reason"]
    assert live.writes() == []


@pytest.mark.parametrize("path, body", [
    ("/live/parameter", {"processor": LEFT, "parameter": "gain", "value": 0.5}),
    ("/live/parameter", {"processor": RIGHT, "parameter": "gain", "value": 0.5}),
    ("/live/parameters", {"processor": LEFT, "parameters": {"gain": 0.5}}),
    ("/live/bypass", {"processor": RIGHT, "bypassed": True}),
    ("/live/bypass", {"processor": LEFT, "bypassed": True}),
])
def test_one_of_a_channels_two_sends_set_alone_is_refused_409(path, body):
    agent, live = mix_agent(MixLive(pan=0.5))
    status, answer = call(agent, "POST", path, json=body)
    assert status == 409 and answer["code"] == "two_sends" and "/live/level" in answer["reason"]
    assert live.writes() == []


def test_a_channels_one_send_is_still_set_alone_as_before():
    agent, live = mix_agent()
    status, _ = call(agent, "POST", "/live/parameter", json={"processor": LEFT, "parameter": "gain", "value": 0.5})
    assert status == 200 and gain(live, LEFT) == 0.5
    assert call(agent, "POST", "/live/bypass", json={"processor": LEFT, "bypassed": True})[0] == 200


def test_a_mute_bypasses_every_send_of_the_channel_and_keeps_their_gain():
    agent, live = mix_agent(MixLive(pan=-0.2))
    before = dict(live.values)
    status, body = call(agent, "POST", "/live/mute", json={"channel": "gtr", "muted": True})
    assert status == 200
    assert live.bypassed[LEFT] is True and live.bypassed[RIGHT] is True and live.values == before
    assert (body["op"], body["args"], body["previous"]) == (
        "mute", {"channel": "gtr", "muted": True, "sends": [LEFT, RIGHT]}, False)


def test_a_mute_whose_second_send_fails_puts_the_first_back_and_says_so(monkeypatch):
    agent, live = mix_agent(MixLive(pan=0.5))
    real = agent._sushi

    async def failing(origin, fn, *args, **kwargs):
        if fn == live.set_bypass and args[1] == RIGHT:
            from aiohttp import web
            raise web.HTTPBadGateway(reason="Sushi refused it")
        return await real(origin, fn, *args, **kwargs)

    monkeypatch.setattr(agent, "_sushi", failing)
    status, body = call(agent, "POST", "/live/mute", json={"channel": "gtr", "muted": True})
    assert status == 502 and f"{LEFT} was put back as it was" in body["reason"]
    assert live.bypassed[LEFT] is False and agent.log == []


def test_a_mute_whose_second_send_is_not_held_keeps_the_code_that_says_so(monkeypatch):
    """A second send not held may yet be bypassed: the 502 keeps `code:
    "not_held"`, so the page does not take the rig for as it was."""
    agent, live = mix_agent(MixLive(pan=0.5))
    real = agent._sushi

    async def failing(origin, fn, *args, **kwargs):
        if fn == live.set_bypass and args[1] == RIGHT:
            from aiohttp import web
            error = web.HTTPBadGateway(reason="Sushi does not hold gtr_send_r bypassed")
            error.agent_code = "not_held"
            raise error
        return await real(origin, fn, *args, **kwargs)

    monkeypatch.setattr(agent, "_sushi", failing)
    status, body = call(agent, "POST", "/live/mute", json={"channel": "gtr", "muted": True})
    assert status == 502 and body["code"] == "not_held", body
    assert f"{LEFT} was put back as it was" in body["reason"]


def test_get_live_says_each_channels_level_pan_and_mute():
    agent, _ = mix_agent(MixLive(level=-4.0, pan=0.25, muted=True))
    status, body = call(agent, "GET", "/live")
    assert status == 200 and body["mix"] == {"gtr": {"level": -4.0, "pan": 25, "muted": True}}


# --------------------------------------------------------------------------- #
# Undo
# --------------------------------------------------------------------------- #

def test_a_level_a_pan_and_a_mute_are_undone_newest_first_to_what_they_were():
    agent, live = mix_agent()
    answers = calls(agent,
                    ("POST", "/live/level", {"channel": "gtr", "level": -2.0}),
                    ("POST", "/live/pan", {"channel": "gtr", "pan": 60}),
                    ("POST", "/live/mute", {"channel": "gtr", "muted": True}),
                    ("POST", "/live/undo", None), ("POST", "/live/undo", None), ("POST", "/live/undo", None))
    assert [s for s, _ in answers] == [200] * 6, answers
    assert live.bypassed[LEFT] is False and live.bypassed[RIGHT] is False
    # The pan's undo leaves two sends at the centre: the right one stays until the rig reloads.
    assert gain(live, LEFT) == pytest.approx(gain(live, RIGHT)) == pytest.approx(rigfile.level_to_gain(-6.0))
    assert [a["args"].get("of") for _, a in answers[3:]] == ["mute", "pan", "level"]


def test_a_level_moved_since_is_a_stale_undo_not_overwritten():
    agent, live = mix_agent()

    async def test(client):
        await client.post("/live/level", json={"channel": "gtr", "level": -2.0})
        live.values[(LEFT, "gain")] = rigfile.level_to_gain(-9.0)  # a pedal, say
        response = await client.post("/live/undo")
        return response.status, await response.json()

    status, body = served(agent, test)
    assert status == 409 and body["code"] == "stale" and "-9 dB" in body["reason"]
    assert gain(live, LEFT) == pytest.approx(rigfile.level_to_gain(-9.0))


def test_an_older_change_of_the_one_send_is_undone_as_the_channels_level_once_it_has_two():
    """A fader moved on `gtr_send` before the channel was panned live is a
    level: undone as one, on both sides, and not as half a pan."""
    agent, live = mix_agent()
    answers = calls(agent,
                    ("POST", "/live/parameter", {"processor": LEFT, "parameter": "gain",
                                                 "value": rigfile.level_to_gain(-1.0)}),
                    ("POST", "/live/bypass", {"processor": LEFT, "bypassed": True}),
                    ("POST", "/live/pan", {"channel": "gtr", "pan": -40}),
                    ("POST", "/live/undo", None), ("POST", "/live/undo", None), ("POST", "/live/undo", None))
    assert [s for s, _ in answers] == [200] * 6, answers
    assert live.chains["gtr"] == ["comp", LEFT, RIGHT]
    assert gain(live, LEFT) == pytest.approx(gain(live, RIGHT)) == pytest.approx(rigfile.level_to_gain(-6.0))
    assert live.bypassed[LEFT] is False and live.bypassed[RIGHT] is False


def test_undo_inverse_of_a_level_a_pan_and_a_mute():
    before = {"level": -6.0, "pan": 0, "gains": {LEFT: 0.79}}
    assert undo_inverse({"op": "pan", "args": {"channel": "gtr", "level": -6.0, "pan": 50}, "previous": before}) \
        == ("mix", {"channel": "gtr", "level": -6.0, "pan": 0})
    assert undo_inverse({"op": "mute", "args": {"channel": "gtr", "muted": True}, "previous": False}) \
        == ("mute", {"channel": "gtr", "muted": False})
    with pytest.raises(agent_module.StaleUndo):
        undo_inverse({"op": "mute", "args": {"channel": "gtr", "muted": True}, "previous": None})


def test_a_discard_puts_back_each_send_a_level_or_mute_touched():
    values, bypasses, structural = agent_module._touched([
        {"op": "level", "args": {"channel": "gtr", "level": -2.0, "pan": 50},
         "previous": {"level": -6.0, "pan": 50, "gains": {LEFT: 0.7, RIGHT: 0.6}}},
        {"op": "mute", "args": {"channel": "gtr", "muted": True, "sends": [LEFT, RIGHT]}, "previous": False},
    ])
    assert values == {(LEFT, "gain"): 0.7, (RIGHT, "gain"): 0.6}
    assert bypasses == {LEFT: False, RIGHT: False} and structural is False


def test_the_one_undo_says_a_level_pan_and_mute_and_merges_a_dragged_level():
    assert history.live_label({"op": "pan", "args": {"channel": "gtr"}}) == "gtr pan"
    assert history.live_label({"op": "mute", "args": {"channel": "gtr", "muted": False}}) == "unmute gtr"
    steps = history.History(clock=lambda: 0.0)
    for index in range(3):
        steps.push_live(index, {"op": "level", "args": {"channel": "gtr", "level": -float(index), "pan": 0.0}})
    steps.push_live(3, {"op": "level", "args": {"channel": "vox", "level": 0.0, "pan": 0.0}})
    assert [e["indices"] for e in steps.entries] == [[0, 1, 2], [3]]


# --------------------------------------------------------------------------- #
# A pedal's mute, and the mutes a start must hold
# --------------------------------------------------------------------------- #

def midi_mute(agent, action):
    async def test(client):
        await agent._midi_mute(_MidiOrigin("MIDI", action.control), action)

    served(agent, test)


def test_a_pedals_mute_bypasses_both_sends_of_a_panned_channel_as_one_mute():
    agent, live = mix_agent(MixLive(pan=0.5))
    midi_mute(agent, midi_listener.ToggleMute("d", "gtr"))
    assert live.bypassed[LEFT] is True and live.bypassed[RIGHT] is True
    (entry,) = agent.log
    assert (entry["op"], entry["args"], entry["source"]) == (
        "mute", {"channel": "gtr", "muted": True, "sends": [LEFT, RIGHT]}, "midi")
    midi_mute(agent, midi_listener.SetMute("d", "gtr", muted=False))
    assert live.bypassed[LEFT] is False and live.bypassed[RIGHT] is False


def test_a_pedals_mute_of_a_channel_with_one_send_is_its_bypass_as_before():
    agent, live = mix_agent()
    midi_mute(agent, midi_listener.ToggleMute("d", "gtr"))
    (entry,) = agent.log
    assert (entry["op"], entry["args"]) == ("bypass", {"processor": LEFT, "bypassed": True})


def test_a_pedals_mute_already_where_it_asks_changes_and_logs_nothing():
    agent, live = mix_agent(MixLive(pan=0.5, muted=True))
    midi_mute(agent, midi_listener.SetMute("d", "gtr", muted=True))
    assert live.writes() == [] and agent.log == []


COMPILED_MUTED = {
    "tracks": [{"name": "gtr"}, {"name": "master"}],
    "initial_state": [{"processor": LEFT, "bypassed": True}, {"processor": RIGHT, "bypassed": True},
                      {"processor": "comp", "bypassed": True}, {"processor": "gtr", "bypassed": True}],
}


def test_the_sends_a_config_loads_bypassed_are_its_muted_channels():
    assert muted_sends(COMPILED_MUTED) == [LEFT, RIGHT], "not a plugin's bypass, nor a track's"
    assert muted_sends({}) == [] and muted_sends(None) == []


def test_a_muted_send_sushi_does_not_hold_after_a_start_is_bypassed_and_nothing_is_logged():
    live = MixLive(pan=0.5)
    live.bypassed[RIGHT] = True
    agent, _ = mix_agent(live, config=COMPILED_MUTED)

    async def test(client):
        await agent._muted_sends_after_start()

    served(agent, test)
    assert [c for c in live.writes()] == [("set_bypass", LEFT, True)], "only the one not held"
    assert agent.log == [] and agent.last_error is None


@pytest.mark.parametrize("command, checked", [(["up", "duo"], True), (["restart"], True), (["down"], False)])
def test_an_up_or_a_restart_checks_the_muted_sends_and_a_down_does_not(command, checked):
    from sushi_rig.supervisor import Outcome

    live = MixLive(pan=0.5)
    live.bypassed[RIGHT] = True
    agent, _ = mix_agent(live, config=COMPILED_MUTED)

    async def run(args):
        return Outcome(True, 0, "", "")

    agent.run = run

    async def test(client):
        outcome, _ = await agent._lifecycle_steps([command])
        assert outcome.ok

    served(agent, test)
    assert (("set_bypass", LEFT, True) in live.writes()) is checked


def test_a_muted_send_that_cannot_be_bypassed_after_a_start_is_said():
    live = MixLive(pan=0.5)
    agent, _ = mix_agent(live, config=COMPILED_MUTED)
    real = agent._sushi

    async def failing(origin, fn, *args, **kwargs):
        if fn == live.set_bypass:
            from aiohttp import web
            raise web.HTTPBadGateway(reason="Sushi refused it")
        return await real(origin, fn, *args, **kwargs)

    agent._sushi = failing

    async def test(client):
        await agent._muted_sends_after_start()

    served(agent, test)
    assert agent.last_error["kind"] == "mute" and "may be heard" in agent.last_error["message"]


def test_the_channels_a_pedal_drives_are_its_volumes_and_blends():
    config = {rigfile.AGENT_BINDINGS: [
        {"control": "exp1", "snap": "gtr"}, {"control": "exp2", "blend": ["a", "b"]},
        {"control": "fs1", "mute": "c"}, "junk"]}
    assert pedal_channels(config) == {"gtr": "exp1", "a": "exp2", "b": "exp2"}
    assert pedal_channels(None) == {} and pedal_channels({rigfile.AGENT_BINDINGS: "x"}) == {}


def test_mixes_reads_a_channel_with_one_send_or_two_and_leaves_out_what_it_cannot():
    left, right = rigfile.side_gains(-3.0, -1.0)
    processors = {LEFT: {"parameters": {"gain": left}, "bypassed": False},
                  RIGHT: {"parameters": {"gain": right}},
                  "vox_send": {"parameters": {"gain": rigfile.level_to_gain(2.0)}, "bypassed": True},
                  "bass_send": {"parameters": {}}}
    tracks = {"gtr": [], "vox": [], "bass": [], "master": []}
    assert mixes(tracks, processors) == {"gtr": {"level": -3.0, "pan": -100, "muted": False},
                                         "vox": {"level": 2.0, "pan": 0, "muted": True}}


def test_a_volume_pedal_on_a_panned_channel_sets_both_sides_where_it_is():
    """The heel's silence and the set after it (#191's `_midi_snap`) are
    both sides', so a panned channel is silent at the heel, not on one side."""
    (binding,) = midi_listener.parse_bindings([
        {"control": "pedal", "cc": 7, "channel": 0, "snap": "gtr", "heel": 20, "low": 0.4, "high": 0.8,
         "right": {"low": 0.3, "high": 0.7}}]).controls
    action = midi_listener.Snap("pedal", LEFT, binding)
    agent = Agent(live=MixLive(pan=0.5), describe=lambda: UP, sleep=_no_wait)
    assert agent._midi_pedal_changes(action, 10) == [(LEFT, "gain", 0.0), (RIGHT, "gain", 0.0)]
    assert agent._midi_pedal_changes(action, 127) == [(LEFT, "gain", 0.8), (RIGHT, "gain", 0.7)]


def test_a_blend_with_a_panned_channel_sets_its_right_side_after_the_left_sends():
    (binding,) = midi_listener.parse_bindings([
        {"control": "pedal", "cc": 7, "channel": 0, "blend": ["clean", "gtr"], "sends": ["clean_send", LEFT],
         "levels": [0.8, 0.7], "curve": midi_listener.BLEND_CURVE, "heel": 0, "toe": 127,
         "right_sends": [None, RIGHT], "right_levels": [None, 0.6]}]).controls
    action = midi_listener.Blend("pedal", binding)
    agent = Agent(live=MixLive(pan=0.5), describe=lambda: UP, sleep=_no_wait)
    assert agent._midi_pedal_changes(action, 127) == [("clean_send", "gain", 0.0), (LEFT, "gain", 0.7),
                                                      (RIGHT, "gain", 0.6)]
    assert [p for p, _, _ in agent._midi_pedal_changes(action, 0)] == ["clean_send", LEFT, RIGHT]


@pytest.mark.parametrize("binding", [
    {"control": "pedal", "cc": 7, "channel": 0, "snap": "gtr", "heel": 0, "low": 0.4, "high": 0.8,
     "right": {"low": 0.3, "high": 0.7}},
    {"control": "pedal", "cc": 7, "channel": 0, "blend": ["clean", "gtr"], "sends": ["clean_send", LEFT],
     "levels": [0.8, 0.7], "curve": "equal-power", "heel": 0, "toe": 127,
     "right_sends": [None, RIGHT], "right_levels": [None, 0.6]},
])
def test_a_pedal_on_a_panned_channel_is_live_only_where_the_running_rig_has_its_right_send(binding):
    """A pedal assigned from the rack (#192) is served live only where every
    send it sets is on the running rig: a channel panned in the file since
    the rig started has no right send yet, and the restart plays the file."""
    from sushi_rig.agent import assignment_not_live

    running = {"tracks": [{"name": "clean", "plugins": [{"name": "clean_send"}]},
                          {"name": "gtr", "plugins": [{"name": "comp"}, {"name": LEFT}]}]}
    compiled = {rigfile.AGENT_BINDINGS: [binding]}
    (reason,) = assignment_not_live(running, compiled, {})
    assert reason["code"] == "not_running" and reason["detail"].startswith(f"{RIGHT} is in the file"), reason
    running["tracks"][1]["plugins"].append({"name": RIGHT})
    assert assignment_not_live(running, compiled, {}) == []
