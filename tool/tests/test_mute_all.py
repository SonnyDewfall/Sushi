"""Mute all (#224): the master out to the monitors muted, the takes recording.

D's job on the board, and a button on the page: the master track's own mute
(`rigfile.MASTER_MUTE`), set by `POST /rig/mute` or a press of a switch whose
job is `mute-all`, kept in the state file, held through a switch (live: the
plan never sets it; by restart: `up --muted`) and a restart, never an Undo
step, and a switch of its own beside a channel's mute (its send bypassed,
#210), so a channel muted alone stays muted after Unmute.

What it rests on was measured on a running Sushi 1.3.0 with the rig's own
compiled guitar_vocal (tool/spikes/master_mute/): the master's mute takes the
master's output to digital silence while both stems play at their level, a
vocal muted alone stays muted after Unmute, and a rig started with the mute in
its config is silent from the start. These tests are the agent's side of it,
against the fake Sushi of test_agent.py and the fake ports of
test_agent_midi.py: nothing here has heard a monitor.
"""

from __future__ import annotations

import asyncio
import copy
from pathlib import Path

import pytest

pytest.importorskip("aiohttp")

from sushi_rig import rigfile  # noqa: E402
from sushi_rig.agent import Switching, lifecycle_arguments, switch_steps  # noqa: E402
from sushi_rig.rig import describe_rig, restart_arguments, state_record, status_lines  # noqa: E402
from sushi_rig.supervisor import parse_lifecycle  # noqa: E402
from sushi_rig.verify import diff_state  # noqa: E402
from rig_fixtures import whole_plugins  # noqa: E402
from test_agent_midi import (  # noqa: E402
    FBV_PORT, RIG_UP, STATE, PedalboardWorld, Rig, SwitchingRunner, log, midi_agent, press, served, settle, until,
)

MUTE = {"automatable": True, "value": 0.0, "min_domain_value": 0.0, "max_domain_value": 1.0}


class MuteWorld(PedalboardWorld):
    """The pedalboard, with a state file that is written whole, as the real
    one is (a key taken out is gone)."""

    def switching(self):
        def write(state):
            self.state.clear()
            self.state.update(state)

        return Switching(compile=self.compile, read_config=lambda path: {"tracks": []},
                         write_config=lambda name, config: f"/run/rigs/{name}.json",
                         read_state=lambda: dict(self.state), write_state=write, plugins=whole_plugins)


def mute_agent(**kwargs):
    world = MuteWorld(**kwargs)
    agent, fake, _, runner, rig = midi_agent(world)
    fake.info["master"] = {"mute": dict(MUTE), "gain": {**MUTE, "value": 0.833333}}
    return agent, fake, world, runner


def master_mute(fake):
    return fake.info["master"]["mute"]["value"]


# --------------------------------------------------------------------------- #
# The page's route
# --------------------------------------------------------------------------- #

def test_the_page_mutes_and_unmutes_the_master_and_keeps_it_in_the_state_file():
    agent, fake, world, runner = mute_agent()

    async def test(client):
        r = await client.post("/rig/mute", json={"muted": True})
        assert r.status == 200, await r.text()
        assert await r.json() == {"ok": True, "muted": True, "was": False, "kept": True}
        assert master_mute(fake) == 1.0 and world.state["muted"] is True
        assert ("set_parameter", "master", "mute", 1.0) in fake.calls
        said = (await (await client.get("/health")).json())["agent"]["mute"]
        assert said["muted"] is True and said["by"] == "page"
        # Again: already muted, so nothing is sent.
        before = len(fake.writes())
        assert (await (await client.post("/rig/mute", json={"muted": True})).json())["was"] is True
        assert len(fake.writes()) == before
        r = await client.post("/rig/mute", json={"muted": False})
        assert (await r.json())["muted"] is False
        assert master_mute(fake) == 0.0 and "muted" not in world.state
        assert fake.one_connection_per_request_all_closed()

    served(agent, test)


def test_mute_all_is_not_an_undo_step_and_logs_nothing():
    agent, fake, world, runner = mute_agent()

    async def test(client):
        assert (await client.post("/rig/mute", json={"muted": True})).status == 200
        assert await log(client) == []
        undo = await (await client.get("/undo")).json()
        assert undo["next"] is None, undo

    served(agent, test)


def test_unmute_leaves_a_channel_muted_on_its_own_muted():
    """Two switches: the channel's send bypassed (#210) and the master's
    mute. Unmute clears only the second."""
    agent, fake, world, runner = mute_agent()
    fake.bypassed["main_send"] = True  # the channel muted alone

    async def test(client):
        assert (await client.post("/rig/mute", json={"muted": True})).status == 200
        assert (await client.post("/rig/mute", json={"muted": False})).status == 200
        assert fake.bypassed["main_send"] is True, "the channel is still muted"
        assert [w for w in fake.writes() if w[0] == "set_bypass"] == []

    served(agent, test)


@pytest.mark.parametrize("body", [None, {}, {"muted": "yes"}, {"muted": True, "who": "me"}])
def test_a_mute_that_is_not_one_is_refused(body):
    agent, fake, world, runner = mute_agent()

    async def test(client):
        r = await client.post("/rig/mute", json=body) if body is not None else await client.post("/rig/mute")
        assert r.status == 400
        assert "muted" in (await r.json())["reason"]
        assert fake.writes() == []

    served(agent, test)


def test_with_no_rig_up_there_is_nothing_to_mute():
    agent, fake, world, runner = mute_agent()
    agent.describe = lambda: {"verdict": "absent", "running": False, "message": "No rig is running."}

    async def test(client):
        r = await client.post("/rig/mute", json={"muted": True})
        assert r.status == 409 and (await r.json())["code"] == "not_running"

    served(agent, test)


def test_a_rig_with_no_master_track_says_so():
    agent, fake, world, runner = mute_agent()
    del fake.info["master"]

    async def test(client):
        r = await client.post("/rig/mute", json={"muted": True})
        assert r.status == 400 and "no processor 'master'" in (await r.json())["reason"]

    served(agent, test)


def test_a_state_file_that_cannot_be_written_is_said_and_sushi_still_mutes():
    agent, fake, world, runner = mute_agent()

    def broken(state):
        raise OSError("read-only file system")

    agent.switching = Switching(compile=world.compile, read_config=lambda path: {"tracks": []},
                                write_config=lambda name, config: "", read_state=lambda: dict(world.state),
                                write_state=broken, plugins=whole_plugins)

    async def test(client):
        body = await (await client.post("/rig/mute", json={"muted": True})).json()
        assert body["ok"] and body["muted"] and body["kept"] is False
        assert "read-only file system" in body["why"] and "restart" in body["why"]
        assert master_mute(fake) == 1.0

    served(agent, test)


# --------------------------------------------------------------------------- #
# D on the board
# --------------------------------------------------------------------------- #

def test_d_toggles_mute_all_on_each_press():
    agent, fake, world, runner = mute_agent(raw=[])

    async def test(client):
        await agent.midi_adopt()
        await until(lambda: FBV_PORT in world.named and agent._midi["state"] == "listening")
        board = world.named[FBV_PORT]
        press(board, 23)
        await until(lambda: master_mute(fake) == 1.0)
        await settle(agent)
        assert world.state["muted"] is True
        midi = (await (await client.get("/health")).json())["agent"]
        assert midi["mute"]["by"] == "d" and midi["mute"]["muted"] is True
        assert midi["midi"]["last"]["action"] == "d: Mute all, muted"
        assert await log(client) == [], "not an Undo step"
        await asyncio.sleep(0.06)  # past the debounce: a second press
        press(board, 23)
        await until(lambda: master_mute(fake) == 0.0)
        await settle(agent)
        assert "muted" not in world.state
        assert runner.calls == [], "no rig switch"

    served(agent, test)


def test_d_mutes_all_on_a_rig_whose_config_binds_d_to_a_channel(tmp_path):
    """#266: a job always wins, through the real `plan_for`. The rig file has
    a line on D, and the running config (compiled before #266) binds D to the
    channel's mute; D still mutes all, and the channel is left be."""
    from test_agent_midi import real_plan_agent

    stale = {"control": "d", "cc": 23, "channel": 0, "mute": "main", "switch": "momentary"}
    agent, fake, world, runner = real_plan_agent(
        tmp_path, midi="midi:\n  controller: fbv\n  controls:\n  - {control: d, mute: main}\n",
        agent_bindings=[stale], world=MuteWorld(raw=[]))
    fake.info["master"] = {"mute": dict(MUTE), "gain": {**MUTE, "value": 0.833333}}

    async def test(client):
        await agent.midi_adopt()
        await until(lambda: agent._midi["state"] == "listening")
        press(world.ports[-1], 23)
        await until(lambda: master_mute(fake) == 1.0)
        await settle(agent)
        assert [w for w in fake.writes() if w[0] == "set_bypass"] == [], "the channel is not muted on its own"

    served(agent, test)


def test_d_while_a_lifecycle_command_runs_is_refused_and_said():
    agent, fake, world, runner = mute_agent(raw=[])

    async def test(client):
        from sushi_rig import midi_listener

        await agent.midi_adopt()
        await until(lambda: FBV_PORT in world.named and agent._midi["state"] == "listening")
        async with agent._lock:
            agent.busy = "restart"
            agent._midi_heard(agent._midi_generation, midi_listener.Message("cc", 0, 23, 127), feed=0)
            await settle(agent)
            agent.busy = None
        assert "busy" in agent._midi["last_error"]["message"]
        assert master_mute(fake) == 0.0

    served(agent, test)


# --------------------------------------------------------------------------- #
# Held through a switch and a restart
# --------------------------------------------------------------------------- #

def test_a_switch_by_restart_and_a_restart_bring_a_muted_rig_back_muted():
    muted = {**STATE, "muted": True}
    assert switch_steps(muted, "lead") == [["down"], ["up", "lead", "--no-tuner", "--muted"]]
    assert "--muted" not in switch_steps(STATE, "lead")[1]
    assert restart_arguments(muted)[1]["muted"] is True
    assert "muted" not in restart_arguments(STATE)[1], "an unmuted restart asks what it always asked"
    assert lifecycle_arguments("up", {"config_name": "x"}, muted=True) == ["up", "x", "--muted"]
    assert lifecycle_arguments("up", {"config_name": "x", "muted": True}) == ["up", "x", "--muted"]
    with pytest.raises(Exception, match="'muted' must be true or false"):
        lifecycle_arguments("up", {"config_name": "x", "muted": "yes"})
    command, options = parse_lifecycle(["up", "x", "--muted"])
    assert command == "up" and options["muted"] is True
    assert "muted" not in parse_lifecycle(["up", "x"])[1]


def test_the_state_file_and_status_say_muted():
    from sushi_rig.rig import Launch

    launch = Launch(root=None, config_name="x", config="/run/x.json", children=[], amp_model=None,
                    amp_values={}, tuner_requested=True, amp_requested=True, amp_model_requested=None,
                    rig_source="config/rigs/x.yaml", machine_file=None, muted=True)
    record = state_record(launch, supervisor_pid=1234, pgid=1234, children={"sushi": 1235},
                          log_dir="/logs", started_at="2026-11-28T00:00:00+00:00")
    assert record["muted"] is True
    unmuted = state_record(dataclass_replace(launch, muted=False), supervisor_pid=1234, pgid=1234,
                           children={}, log_dir="/logs", started_at="2026-11-28T00:00:00+00:00")
    assert "muted" not in unmuted
    described = describe_rig(record, alive=lambda pid: True, group_alive=lambda pgid: True, tap_record={})
    assert described["muted"] is True
    assert any("MUTED" in line for line in status_lines(described))
    assert "muted" not in describe_rig(unmuted, alive=lambda pid: True, group_alive=lambda pgid: True,
                                       tap_record={})


def dataclass_replace(obj, **changes):
    import dataclasses

    return dataclasses.replace(obj, **changes)


def _two_rigs():
    from rig_fixtures import FROZEN
    from rig_fixtures import compiled as compiled_rig

    names = sorted(FROZEN.glob("*.yaml"))[:2]
    return [compiled_rig(path) for path in names]


def test_up_muted_sets_the_masters_mute_in_the_config_sushi_loads():
    first, _ = _two_rigs()
    muted = rigfile.muted_master(first)
    entry = next(e for e in muted["initial_state"] if e["processor"] == "master")
    assert entry["parameters"]["mute"] == 1.0
    assert first == _two_rigs()[0], "the config given is not changed"
    with_gain = copy.deepcopy(first)
    with_gain["initial_state"].append({"processor": "master", "parameters": {"gain": 0.5}})
    assert next(e for e in rigfile.muted_master(with_gain)["initial_state"]
                if e["processor"] == "master")["parameters"] == {"gain": 0.5, "mute": 1.0}


def test_a_live_switch_never_touches_the_masters_mute():
    """Muted live, or started muted (`up --muted`): either way the plan sets
    nothing of the master's mute, which the running config, compared with
    the next, would otherwise put back to the strip's unity; and a rig
    started muted plays as its file does."""
    first, _ = _two_rigs()
    started_muted = rigfile.muted_master(first)
    same = rigfile.diff(started_muted, first)
    assert isinstance(same, rigfile.SwitchPlan) and same.steps == ()
    back = rigfile.diff(first, started_muted)
    assert isinstance(back, rigfile.SwitchPlan) and back.steps == ()
    # The master's other strip parameters are still planned.
    louder = copy.deepcopy(first)
    louder["initial_state"].append({"processor": "master", "parameters": {"gain": 0.5}})
    steps = rigfile.diff(started_muted, louder).steps
    assert [(s.args["parameter"], s.args["value"]) for s in steps if s.args.get("processor") == "master"] == [
        ("gain", 0.5)]


def test_verify_checks_the_masters_mute_against_the_config_or_the_state_file():
    """Started with `up --muted`, a config whose master mute did not apply is
    found like any parameter; and given the state file's word (`muted`), the
    running rig's mute is compared with that, so a mute the start lost, or
    one set beside the agent, is said rather than ignored."""
    config = {"tracks": [{"name": "master", "plugins": []}],
              "initial_state": [{"processor": "master", "parameters": {"mute": 1.0, "gain": 0.5}}]}
    live = {"processors": {"master": {"parameters": {"mute": 0.0, "gain": 0.5}}}, "tracks": {"master": []}}
    assert [str(p) for p in diff_state(config, live)] == ["master: mute did not apply — config 1.0000, rig 0.0000"]
    assert diff_state(config, live, muted=False) == [], "unmuted since, as the state file says"
    (said,) = diff_state(config, live, muted=True)
    assert said.detail == "Mute all: the state file says muted, but Sushi's master is not muted"
    live["processors"]["master"]["parameters"]["mute"] = 1.0
    assert diff_state(config, live, muted=True) == []
    del live["processors"]["master"]["parameters"]["mute"]
    assert "could not be read" in diff_state(config, live, muted=True)[0].detail
    live["processors"]["master"]["parameters"].update(mute=1.0, gain=0.4)
    assert len(diff_state(config, live, muted=True)) == 1, "the master's other parameters are still checked"


def test_a_live_switch_keeps_the_state_files_muted():
    from sushi_rig.agent import switched_state

    after = switched_state({**STATE, "muted": True}, "lead", "/run/rigs/lead.json")
    assert after["muted"] is True and after["config_name"] == "lead"
    assert RIG_UP["running"]


def test_up_muted_from_the_command_line_through_the_agent():
    from types import SimpleNamespace

    from sushi_rig.agent_client import lifecycle_request

    args = SimpleNamespace(config_name="x", tuner=True, amp=True, amp_model=None, visualiser_tap=True, muted=True)
    assert lifecycle_request("up", args) == ("/rig/up", {"config_name": "x", "tuner": True, "amp": True,
                                                         "muted": True})
    assert "muted" not in lifecycle_request("up", SimpleNamespace(**{**vars(args), "muted": False}))[1]


# --------------------------------------------------------------------------- #
# PR #258's review: a mute in flight and a switch or a restart; the agent's
# own record; a muted start whose mute did not apply; (#266) the file's ignored lines
# --------------------------------------------------------------------------- #

class Recording(SwitchingRunner):
    """The runner, noting what the state file said of Mute all as each
    command started."""

    def __init__(self, rig, world):
        super().__init__(rig)
        self.world = world
        self.muted_at: list = []

    async def __call__(self, args):
        self.muted_at.append((args[0], self.world.state.get("muted")))
        return await super().__call__(args)


def racing_agent():
    world = MuteWorld(raw=[])
    rig = Rig(RIG_UP)
    runner = Recording(rig, world)
    agent, fake, _, _, _ = midi_agent(world, runner=runner)
    agent.describe = rig
    fake.info["master"] = {"mute": dict(MUTE)}
    fake.hang_on = "set_parameter"
    return agent, fake, world, runner


def test_a_mute_in_flight_lands_before_a_switch_by_restart_reads_the_state_file():
    """The switch waits for the live change in flight before it reads the
    state file, so the next rig comes up with `--muted`, not loud."""
    agent, fake, world, runner = racing_agent()

    async def test(client):
        mute = asyncio.ensure_future(client.post("/rig/mute", json={"muted": True}))
        await until(fake.reached.is_set)
        switch = asyncio.ensure_future(client.post("/rig/switch", json={"config_name": "lead"}))
        await asyncio.sleep(0.2)
        assert runner.calls == [], "the switch waits for the mute"
        fake.release.set()
        assert (await mute).status == 200
        assert (await switch).status == 200, await (await switch).text()
        assert runner.calls[-1][:2] == ["up", "lead"] and "--muted" in runner.calls[-1], runner.calls

    served(agent, test)


def test_a_mute_in_flight_lands_before_a_restart_that_drops_unsaved_work():
    """`{"discard": true}` skips the unsaved-work guard, which was all that
    drained the live lock: a restart now drains it whatever, so it reads a
    state file with the mute in it."""
    agent, fake, world, runner = racing_agent()

    async def test(client):
        mute = asyncio.ensure_future(client.post("/rig/mute", json={"muted": True}))
        await until(fake.reached.is_set)
        restart = asyncio.ensure_future(client.post("/rig/restart", json={"discard": True}))
        await asyncio.sleep(0.2)
        assert runner.calls == []
        fake.release.set()
        assert (await mute).status == 200
        assert (await restart).status == 200
        assert runner.muted_at == [("restart", True)]

    served(agent, test)


def test_the_agents_own_record_of_its_rig_keeps_mute_all_for_a_restart_without_a_state_file():
    agent, fake, world, runner = mute_agent()
    kept = []
    agent.supervisor.keep_muted = kept.append

    async def test(client):
        assert (await client.post("/rig/mute", json={"muted": True})).status == 200
        assert (await client.post("/rig/mute", json={"muted": False})).status == 200
        assert kept == [True, False]

    served(agent, test)


def test_a_muted_start_whose_mute_did_not_apply_is_muted_and_said():
    agent, fake, world, runner = mute_agent()
    world.state["muted"] = True  # the state file says muted; the fake Sushi is not

    async def test(client):
        assert (await client.post("/rig/restart", json={"discard": True})).status == 200
        assert master_mute(fake) == 1.0, "muted after the start"
        last = (await (await client.get("/health")).json())["agent"]["last_error"]
        assert last["kind"] == "mute" and "Sushi's master is not muted" in last["message"]

    served(agent, test)
    # And nothing is asked of Sushi for a run that is not muted.
    agent, fake, world, runner = mute_agent()

    async def unmuted(client):
        before = len(fake.calls)
        assert (await client.post("/rig/restart", json={"discard": True})).status == 200
        assert not [c for c in fake.calls[before:] if c[1:2] == ("master",)]

    served(agent, unmuted)


def test_ignored_is_the_files_lines_on_a_switch_with_a_job_whatever_plays(tmp_path):
    """#266: GET /midi's `ignored` is the rig file's own lines on a switch
    with a job, which is what PEDALS drops: a config that plays a binding of
    C (compiled before #266) with no such line in the file has nothing to
    drop, and a file with one has it, whatever plays."""
    import json

    from test_agent_midi import FakeWorld, pedal_files

    described = pedal_files(tmp_path)  # the file: no midi:
    Path(described["config"]).write_text(json.dumps({"tracks": [], "_meta": {"midi_controller": "fbv"},
                                                     "_midi_agent": [{"control": "c", "cc": 22, "channel": 0,
                                                                      "bypass": "main/drive"}]}))
    agent, *_ = midi_agent(FakeWorld(plan=False), described=described)
    agent.root = tmp_path

    async def plays(client):
        body = await (await client.get("/midi")).json()
        assert body["assignments"] is None
        assert body["ignored"] == [], "nothing in the file to drop"

    served(agent, plays)
    taken = tmp_path / "b"
    described = pedal_files(taken, midi="midi:\n  controller: fbv\n  controls:\n  - {control: c, bypass: main/drive}\n")
    Path(described["config"]).write_text(json.dumps({"tracks": [], "_meta": {"midi_controller": None}}))
    agent, *_ = midi_agent(FakeWorld(plan=False), described=described)
    agent.root = taken

    async def ahead(client):
        body = await (await client.get("/midi")).json()
        assert body["assignments"]["controls"] == [{"control": "c", "bypass": "main/drive"}]
        assert [(i["control"], i["job"]) for i in body["ignored"]] == [("c", "next")]

    served(agent, ahead)
