"""Keep that from the agent (#225): POST /record/keep, GET /record's `keep`,
/health's `agent.keep`, the arm the agent sends, and a pedal's `keep` job.

The recorder is real (`RecorderCore`, through `ui_fake.CoreLink`), planning
from real files in a temporary checkout as test_agent_record's does; its
engines are stood in: `Pushing` for a take's, `test_keep.Held` for the
buffer's. NOT run: any of it against a live PipeWire, or an FBV press.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

pytest.importorskip("aiohttp")
pytest.importorskip("numpy")
from aiohttp.test_utils import TestClient, TestServer  # noqa: E402

from sushi_rig import midi_listener  # noqa: E402
from sushi_rig.recorder_process import RecorderCore  # noqa: E402
from sushi_rig.take import check_take, load_take  # noqa: E402

from test_agent_record import World, on_the_day, record_agent, root  # noqa: E402,F401
from test_keep import Held, _held_is_fresh, closing  # noqa: E402,F401
from test_record_session import MACHINE  # noqa: E402
from ui_fake import CoreLink, FakeClock, Pushing  # noqa: E402


def keep_agent(root, text=""):
    (root / "machines" / "box.yaml").write_text(MACHINE + text)
    link = CoreLink(RecorderCore(engine=Pushing, keep_engine=Held, clock=FakeClock(), say=lambda m: None))
    agent, world, link, clock = record_agent(root, link=link)
    on_the_day(agent)
    return agent, world, link


def set_keep(root, text):
    path = root / "machines" / "box.yaml"
    path.write_text(MACHINE + text)
    import os

    stat = path.stat()
    os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000))


def against(agent, test):
    async def go():
        try:
            async with TestClient(TestServer(agent.app())) as client:
                return await test(client)
        finally:
            agent._executor.shutdown(wait=True, cancel_futures=True)

    return asyncio.run(go())


def arms(link):
    return [r for r in link.asked if r["op"] == "arm"]


def test_with_keep_off_the_agent_sends_no_arm_and_a_keep_is_refused_not_armed(root):
    agent, world, link = keep_agent(root)

    async def test(client):
        assert await agent.keep_arm() is None
        assert arms(link) == [], "an arm was sent with keep off"
        response = await client.post("/record/keep", json={})
        body = await response.json()
        assert response.status == 409 and body["code"] == "not_armed"
        status = await (await client.get("/record")).json()
        assert status["keep"]["state"] == "off"
        health = (await (await client.get("/health")).json())["agent"]["keep"]
        assert health == {"buffer": None, "last": None}

    against(agent, test)
    assert Held.made == []


def test_the_agent_arms_while_keep_is_on_and_once_more_to_turn_it_off(root):
    agent, world, link = keep_agent(root, "recorder:\n  keep: mix\n")

    async def test(client):
        answer = await agent.keep_arm()
        assert answer["keep"]["state"] == "filling" and len(arms(link)) == 1
        health = (await (await client.get("/health")).json())["agent"]["keep"]
        assert health["buffer"]["mode"] == "mix" and health["buffer"]["length_s"] == 90
        set_keep(root, "recorder:\n  keep: off\n")
        assert (await agent.keep_arm())["keep"]["state"] == "off"
        assert Held.made[0].stopped == 1
        await agent.keep_arm()
        assert len(arms(link)) == 2, "nothing more is sent once it is off"
        world.running = False
        assert await agent.keep_arm() is None and agent.keep_health()["buffer"] is None

    against(agent, test)


def test_a_keep_from_the_page_is_a_take_named_and_logged_like_a_start(root, closing):
    agent, world, link = keep_agent(root, "recorder:\n  keep: stems\n  keep_seconds: 60\n")
    closing(link.core)

    async def test(client):
        await agent.keep_arm()
        response = await client.post("/record/keep", json={})
        assert response.status == 409 and (await response.json())["code"] == "empty"
        Held.made[0].play(100)
        response = await client.post("/record/keep", json={})
        body = await response.json()
        assert response.status == 200, body
        assert body["name"].startswith("duo-") and body["problems"] == [] and body["mode"] == "stems"
        assert body["entry"]["op"] == "record" and body["entry"]["args"]["action"] == "keep"
        assert body["entry"]["args"]["by"] == "request" and body["amp"]["saved"] is True
        take = load_take(root / "takes" / body["name"])
        assert check_take(take) == [] and take.metadata["kept"]["mode"] == "stems"
        health = (await (await client.get("/health")).json())["agent"]["keep"]
        assert health["last"]["name"] == body["name"] and health["last"]["by"] == "request"
        named = await client.post("/record/keep", json={"name": "Not A Name"})
        assert named.status == 400
        status = await (await client.get("/record")).json()
        assert status["keep"]["state"] == "filling" and status["keep"]["stems"][-1] == "master.wav"

    against(agent, test)


def test_a_pedals_keep_job_keeps_and_says_so_and_with_keep_off_says_why(root):
    agent, world, link = keep_agent(root, "recorder:\n  keep: mix\n")

    async def test(client):
        await agent.keep_arm()
        Held.made[0].play(50)
        agent._midi["last"] = {"action": "d: Keep that"}
        await agent._midi_act_locked(agent._midi_generation, midi_listener.KeepThat("d"), 0)
        await asyncio.gather(*agent._keep_tasks)  # saved as a task of its own, outside the MIDI lock
        assert agent._midi["last"]["action"].startswith("d: Keep that, duo-")
        (entry,) = [e for e in agent.log if e["op"] == "record"]
        assert entry["args"]["action"] == "keep" and entry["args"]["by"] == "d"
        assert check_take(load_take(root / "takes" / entry["args"]["name"])) == []
        set_keep(root, "recorder:\n  keep: off\n")
        await agent._midi_act_locked(agent._midi_generation, midi_listener.KeepThat("d"), 0)
        await asyncio.gather(*agent._keep_tasks)
        assert "d: Keep that: off: the machine file's recorder: keep turns it on" in \
            agent._midi["last_error"]["message"]

    against(agent, test)


def test_the_arm_loop_arms_at_the_start_and_a_lifecycle_change_wakes_it(root, closing):
    """The loop `serve` starts (`keep_arm_start`) sends an arm at once, then
    every `KEEP_ARM_S`, and sooner when the rig changes (`_midi_sync`)."""
    agent, world, link = keep_agent(root, "recorder:\n  keep: mix\n")
    closing(link.core)

    async def test(client):
        await agent.keep_arm_start()
        try:
            for _ in range(300):
                if arms(link):
                    break
                await asyncio.sleep(0.01)
            assert len(arms(link)) == 1
            agent._keep_wake.clear()
            await agent._midi_sync()
            for _ in range(100):  # a second, well inside KEEP_ARM_S
                if len(arms(link)) == 2:
                    break
                await asyncio.sleep(0.01)
            assert len(arms(link)) == 2, "a lifecycle change arms at once, not after KEEP_ARM_S"
        finally:
            await agent.keep_arm_stop()
        assert agent._keep_task is None

    against(agent, test)


# --------------------------------------------------------------------------- #
# #361's review
# --------------------------------------------------------------------------- #

def test_keep_turned_off_while_a_take_shares_the_buffer_is_sent_until_it_is_off(root):
    """The recorder only notes an off while a take reads the buffer; the
    agent sends again until it answers off, so the client, its ports and its
    memory go once the take stops, not when the rig restarts."""
    agent, world, link = keep_agent(root, "recorder:\n  keep: mix\n")

    async def test(client):
        await agent.keep_arm()
        Held.made[0].play(50)
        response = await client.post("/record/start", json={"name": "the-take"})
        assert response.status == 200, await response.json()
        set_keep(root, "recorder:\n  keep: off\n")
        said = await agent.keep_arm()
        assert said["keep"]["state"] != "off" and "from when the take reading it stops" in said["keep"]["note"]
        assert agent.keep_health()["buffer"]["note"] == said["keep"]["note"]
        Held.made[0].play(10)
        assert (await client.post("/record/stop", json={})).status == 200
        sent = len(arms(link))
        assert (await agent.keep_arm())["keep"]["state"] == "off"
        assert Held.made[0].stopped == 1 and link.core._keep is None, "the buffer was let go"
        assert agent.keep_health()["buffer"] is None
        for _ in range(3):
            assert await agent.keep_arm() is None
        assert len(arms(link)) == sent + 1, "nothing more is sent once it answered off"

    against(agent, test)


def test_with_keep_off_an_arm_is_one_stat_until_the_file_changes_or_the_rig_does(root, closing):
    """Every `KEEP_ARM_S` all evening: with keep off and the machine file
    untouched, the rig is not described again; an edit, or a nudge (a rig
    up or switched), reads it all afresh."""
    agent, world, link = keep_agent(root)
    closing(link.core)
    described = []
    real = agent.describe

    def counting():
        described.append(1)
        return real()

    agent.describe = counting

    async def test(client):
        assert await agent.keep_arm() is None
        full = len(described)
        assert full >= 1
        for _ in range(3):
            assert await agent.keep_arm() is None
        assert len(described) == full, "described at every tick with keep off"
        agent.keep_nudge()
        assert await agent.keep_arm() is None
        assert len(described) > full, "a nudge reads the run afresh"
        set_keep(root, "recorder:\n  keep: mix\n")
        assert (await agent.keep_arm())["keep"]["state"] == "filling", "an edit is seen at the next tick"
        assert len(arms(link)) == 1

    against(agent, test)


def test_a_pedals_keep_does_not_hold_the_midi_lock_while_it_is_written(root):
    agent, world, link = keep_agent(root, "recorder:\n  keep: mix\n")
    release = asyncio.Event()
    entered = []

    async def slow_keep(origin, name, *, by):
        entered.append(by)
        await release.wait()
        return {"name": "kept", "seconds": 1.0}

    agent._keep_that = slow_keep

    async def test(client):
        agent._midi["last"] = {"action": "d: Keep that"}
        # Bounded: a keep awaited where the press is acted on would wait on
        # `release` for ever, so it is a failure after a second, not a hang.
        act = asyncio.ensure_future(
            agent._midi_act_locked(agent._midi_generation, midi_listener.KeepThat("d"), 0))
        done, _ = await asyncio.wait({act}, timeout=1)
        if act not in done:
            release.set()
            await act
            pytest.fail("the press waited for the keep's write")
        await asyncio.sleep(0)
        assert entered == ["d"] and not agent._midi_lock.locked(), "the MIDI lock held for the keep's write"
        release.set()
        await asyncio.gather(*agent._keep_tasks)
        assert agent._midi["last"]["action"] == "d: Keep that, kept (1.0 s)"

    against(agent, test)


def test_a_keep_lets_the_amps_lock_go_before_the_recorder_writes(root, closing):
    agent, world, link = keep_agent(root, "recorder:\n  keep: mix\n")
    closing(link.core)
    held = {}
    real = agent._recorder_call

    async def watched(origin, state, described, ask, timeout):
        if ask["op"] == "keep":
            held["amp"] = agent._amp_lock.locked()
            held["record"] = agent._record_lock.locked()
        return await real(origin, state, described, ask, timeout)

    agent._recorder_call = watched

    async def test(client):
        await agent.keep_arm()
        Held.made[0].play(50)
        response = await client.post("/record/keep", json={})
        assert response.status == 200, await response.json()
        assert held == {"amp": False, "record": True}

    against(agent, test)
