"""One `pw-dump` for the looks that run while a rig plays (`patchbay.SHARED`).

The supervisor's look at Sushi's place in the graph, its look at the
patchbay's links and the agent's at the amp's wiring each ran a `pw-dump` of
their own: about 0.4 a second while a page was open, on the machine running
the audio, where a `pw-dump` was among the busiest processes while the rig
crackled (Sonny's capture of 22 Dec). Here: that they share one, about 0.1 a
second; that a look is never handed the dump it had before; that a failed
read is not kept; and that what waits for links still reads afresh. Against
a stand-in for `read_pw_dump`: no PipeWire is asked. That the rate is what
the rig sees is Sonny's to measure there.
"""

from __future__ import annotations

import asyncio
import json
import random
import subprocess
from pathlib import Path

import pytest

from sushi_rig import amp_live, patchbay, rig, supervisor
from sushi_rig.patchbay import PatchbayError, SharedDump

# What the supervisor's looks are, before the conftest stands in for them
# (its fixtures run after this module is imported).
REAL_GRAPH_NOW = supervisor._graph_now
REAL_LINKS_NOW = supervisor._links_now

DUMP = (Path(__file__).parent / "fixtures" / "pw-dump-rig.json").read_text()


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


class Reads:
    """A stand-in `read_pw_dump`: counts, and prints dump number n."""

    def __init__(self, fail: bool = False):
        self.n = 0
        self.fail = fail
        self.timeouts = []

    def __call__(self, timeout=patchbay.PW_DUMP_TIMEOUT):
        self.timeouts.append(timeout)
        if self.fail:
            raise PatchbayError([f"pw-dump did not answer within {timeout:g}s"])
        self.n += 1
        return f"dump {self.n}"


def test_a_dump_is_shared_by_the_lookers_within_its_age():
    reads, clock = Reads(), Clock()
    shared = SharedDump(read=reads, clock=clock)
    assert shared.take("graph", 10.0) == "dump 1"
    clock.now += 3
    assert shared.take("links", 10.0) == "dump 1"
    clock.now += 3
    assert shared.take("amp", 10.0) == "dump 1"
    assert reads.n == 1
    clock.now += 4.5  # 10.5 s after it was taken
    assert shared.take("id14", 10.0) == "dump 2", "too old, even for a looker that has not had it: read again"


def test_a_looker_is_never_handed_the_dump_it_had():
    """The links' look made again two seconds on, to be sure of a drop
    (#347's review), must see the graph as it is then."""
    reads, clock = Reads(), Clock()
    shared = SharedDump(read=reads, clock=clock)
    assert shared.take("links", 10.0) == "dump 1"
    clock.now += 2
    assert shared.take("links", 10.0) == "dump 2"
    clock.now += 1
    assert shared.take("graph", 10.0) == "dump 2", "another's newest is still the graph since"
    assert shared.take("graph", 10.0) == "dump 3"


def test_a_read_that_fails_is_the_askers_and_is_not_kept():
    reads, clock = Reads(), Clock()
    shared = SharedDump(read=reads, clock=clock)
    shared.take("links", 10.0)
    reads.fail = True
    clock.now += 11
    with pytest.raises(PatchbayError, match="did not answer within 2s"):
        shared.take("graph", 10.0, timeout=2.0)
    assert reads.timeouts[-1] == 2.0, "with the asker's own timeout"
    with pytest.raises(PatchbayError):
        shared.take("amp", 10.0)
    reads.fail = False
    assert shared.take("amp", 10.0) == "dump 2"


def test_a_dump_is_handed_only_to_an_asker_whose_timeout_it_was_read_within():
    """#419's review, M1: the graph's look gives `pw-dump` 2 s. A dump the
    links' look waited 3 s for, with its 5 s, is not the graph's: from a
    read of its own the graph would have found PipeWire not answering."""
    clock = Clock()

    def slow(timeout):
        clock.now += 3
        return "slow dump"

    shared = SharedDump(read=slow, clock=clock)
    assert shared.take("links", 10.0, timeout=5.0) == "slow dump"
    assert shared.take("amp", 10.0, timeout=5.0) == "slow dump", "within the amp's 5 s: shared"
    took = []
    shared._read = lambda timeout: took.append(timeout) or "the graph's own"
    assert shared.take("graph", 10.0, timeout=3.0) == "slow dump", "exactly its timeout: within it"
    assert shared.take("id14", 10.0, timeout=2.0) == "the graph's own"
    assert took == [2.0]


def test_a_look_made_again_soon_is_never_handed_a_dump_begun_just_after_its_own():
    """#419's review, L2: the links' look made again 2 s on, to be sure of
    a drop, is not handed a dump another look began 0.1 s after its own
    (the graph then, not now): only one begun `gap` or more after."""
    reads, clock = Reads(), Clock()
    shared = SharedDump(read=reads, clock=clock)
    assert shared.take("links", 10.0, gap=2.0) == "dump 1"
    clock.now += 0.1
    assert shared.take("graph", 0.05) == "dump 2", "a look that will have none older than 0.05 s reads"
    clock.now += 1.9
    assert shared.take("links", 10.0, gap=2.0) == "dump 3", "dump 2 began 0.1 s after its own"
    clock.now += 2.1
    assert shared.take("graph", 0.05) == "dump 4"
    clock.now += 0.4
    assert shared.take("links", 10.0, gap=2.0) == "dump 4", "begun 2.1 s after its own: a new reading"
    assert reads.n == 4


def test_a_dump_that_finishes_after_a_newer_one_began_does_not_replace_it():
    """Two looks read at once, the first slower: the one kept is the one
    begun last, whichever finished last."""
    clock = Clock()
    shared = SharedDump(clock=clock)

    def first(timeout):
        clock.now += 1
        # While the first is still reading, another look begins and ends.
        shared._read = lambda timeout: "newer"
        assert shared.take("links", 10.0) == "newer"
        clock.now += 1
        return "older"

    shared._read = first
    assert shared.take("graph", 10.0) == "older"
    shared._read = lambda timeout: "read again"
    assert shared.take("amp", 10.0) == "newer", "the one begun last"


def test_a_look_within_read_afresh_reads_its_own_and_leaves_the_shared_alone(monkeypatch):
    reads = Reads()
    monkeypatch.setattr(patchbay, "read_pw_dump", reads)
    assert patchbay.shared_pw_dump("graph", 10.0) == "dump 1"
    with patchbay.read_afresh():
        assert patchbay.shared_pw_dump("amp", 10.0, timeout=2.5) == "dump 2"
    assert reads.timeouts[-1] == 2.5
    assert patchbay.shared_pw_dump("links", 10.0) == "dump 1", "the fresh one was not kept for the others"
    assert patchbay.shared_pw_dump("amp", 10.0) == "dump 1", "and outside it, shared again"


def test_a_look_that_comes_round_once_a_minute_takes_the_others_dump():
    """The iD14's look (#405), when it uses this: the dump of the 10 s looks
    while a rig plays, its own read when none does."""
    reads, clock = Reads(), Clock()
    shared = SharedDump(read=reads, clock=clock)
    shared.take("graph", 10.0)
    clock.now += 9
    assert shared.take("id14", 60.0) == "dump 1"
    clock.now += 61
    assert shared.take("id14", 60.0) == "dump 2"


def test_the_three_looks_come_round_together():
    assert supervisor.GRAPH_EVERY == supervisor.LINKS_EVERY == amp_live.WIRING_EVERY == 10.0


# --------------------------------------------------------------------------- #
# The looks themselves, on the shared dump
# --------------------------------------------------------------------------- #

@pytest.fixture
def looks(monkeypatch, tmp_path):
    """The supervisor's two looks and the agent's amp look as they are
    made, over a stand-in `read_pw_dump` printing the rig's captured graph
    and a `pw-link -l` that lists nothing missing, with `SHARED` on a clock
    the test moves. Returns (reads, clock, the three looks): `reads["n"]`
    the dumps, `reads["listings"]` the `pw-link -l` runs."""
    calls = {"n": 0, "listings": 0}

    def read_pw_dump(timeout=patchbay.PW_DUMP_TIMEOUT):
        calls["n"] += 1
        return DUMP

    def read_pw_links(timeout):
        calls["listings"] += 1
        return subprocess.CompletedProcess(["pw-link", "-l"], 0, stdout="", stderr="")

    monkeypatch.setattr(patchbay, "read_pw_dump", read_pw_dump)
    monkeypatch.setattr(patchbay, "read_pw_links", read_pw_links)
    clock = Clock()
    monkeypatch.setattr(patchbay, "SHARED", SharedDump(clock=clock))
    monkeypatch.setattr(patchbay, "SHARED_LINKS", patchbay.shared_links(clock=clock))
    monkeypatch.setattr(supervisor, "_graph_now", REAL_GRAPH_NOW)
    monkeypatch.setattr(supervisor, "_links_now", REAL_LINKS_NOW)
    # The links' look's `pw-link -l` and the patchbay it wants, stood in:
    # it reads the graph's names through the dump it is given.
    from sushi_rig import qpwgraph

    monkeypatch.setattr(rig, "_wanted_links", lambda patchbay_file, running: [])
    monkeypatch.setattr(qpwgraph, "wait_for_links", one_look)
    # The amp's: `read_links`, given the dump and the listing it should read.

    def read_links(path, dump=None, listing=None):
        names = (dump or patchbay.read_pw_dump)()
        listed = (listing or (lambda: patchbay.read_pw_links(2.0)))()
        return {"wired": bool(names) and listed.returncode == 0, "problems": []}

    monkeypatch.setattr(amp_live, "read_links", read_links)
    carla = amp_live.Carla.at()
    patchbay_file = tmp_path / "rig.qpwgraph"
    graph = lambda: supervisor.World().graph_look()
    links = lambda: supervisor.World().links_look(patchbay_file, {"sushi"})
    return calls, clock, {"graph": graph, "links": links, "amp": carla.links}


def one_look(wanted, read_names, settle=0, listing=None):
    """`qpwgraph.wait_for_links` with no settle, stood in: the names and the
    listing it is given (its own `pw-link -l` when none), nothing missing."""
    read_names()
    (listing or (lambda: patchbay.read_pw_links(2.0)))()
    return []


def test_each_look_reads_the_graph_and_says_what_it_did_before(looks):
    calls, _, look = looks
    assert look["graph"]() is None, "Sushi is in the captured graph"
    assert look["links"]() == {"linked": True, "missing": []}
    assert look["amp"]() == {"wired": True, "problems": []}
    assert calls["n"] == 1, "one pw-dump for the three"
    assert calls["listings"] == 1, "one pw-link -l for the two that list"


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_a_minute_of_the_three_looks_is_six_pw_dumps_not_eighteen(looks, seed):
    """Each look every 10 s, at its own phase, as the watch and the page's
    poll bring them round: six dumps a minute, about 0.1 a second, where
    the three made 24 (the graph's every 5 s), about 0.4."""
    calls, clock, look = looks
    phase = random.Random(seed)
    due = {name: clock.now + phase.uniform(0, 10) for name in look}
    end = clock.now + 60
    while True:
        name = min(due, key=due.get)
        if due[name] >= end:
            break
        clock.now = due[name]
        look[name]()
        due[name] = clock.now + 10.0 + phase.uniform(0, 0.2)  # a watch tick's lateness
    assert calls["n"] <= 7, calls
    assert calls["listings"] <= 7, "and six listings, where the two made twelve"


def test_a_look_after_a_settle_reads_afresh(looks):
    calls, clock, look = looks
    look["links"]()
    clock.now += 2
    look["links"]()
    assert calls["n"] == 2 and calls["listings"] == 2


def test_what_waits_for_links_still_reads_afresh(monkeypatch):
    """`up`, a restart and the amp's start wait for links to be made: a
    dump kept from before they were made would say they never were."""
    reads = Reads()
    monkeypatch.setattr(patchbay, "read_pw_dump", reads)
    patchbay.SHARED.take("links", 10.0)
    assert reads.n == 1
    from sushi_rig import qpwgraph

    monkeypatch.setattr(rig, "_wanted_links", lambda patchbay_file, running: [])
    listings = []
    monkeypatch.setattr(patchbay, "read_pw_links", lambda timeout: listings.append(timeout)
                        or subprocess.CompletedProcess([], 0, stdout="", stderr=""))
    patchbay.SHARED_LINKS.take("links", 10.0, 2.0)
    monkeypatch.setattr(qpwgraph, "wait_for_links", one_look)
    monkeypatch.setattr(patchbay, "live_port_names", lambda dump: {"x": [dump]})
    rig.patchbay_links_now(Path("rig.qpwgraph"), set())
    assert reads.n == 2, "no dump given: its own"
    assert len(listings) == 2, "no listing given: its own"


def test_the_amps_look_a_restart_is_decided_on_reads_afresh(monkeypatch):
    """`_amp_wiring_decided` looks again, `fresh`, before it restarts on a
    look that said not wired: not on a dump another look took meanwhile."""
    from sushi_rig.agent import Agent

    reads = Reads()
    monkeypatch.setattr(patchbay, "read_pw_dump", reads)
    seen = []
    agent = Agent(live=None, describe=lambda: {"running": False})
    agent.carla = amp_live.Carla(answering=lambda: True, send=lambda a, p: None,
                                 links=lambda: seen.append(patchbay.shared_pw_dump("amp", 10.0))
                                 or {"wired": True, "problems": []})
    try:
        patchbay.SHARED.take("graph", 10.0)  # dump 1
        asyncio.run(agent._amp_wiring_once(("run",)))
        patchbay.SHARED.take("graph", 10.0)  # the graph's next: dump 2
        asyncio.run(agent._amp_wiring_once(("run",)))
        assert seen == ["dump 1", "dump 2"], "a look not fresh takes the newer dump another look took"
        assert reads.n == 2
        patchbay.SHARED.take("graph", 10.0)  # dump 3
        asyncio.run(agent._amp_wiring_once(("run",), fresh=True))
        assert seen[-1] == "dump 4", "a fresh look reads its own"
    finally:
        agent._executor.shutdown(wait=True, cancel_futures=True)


def test_the_captured_graph_has_sushi_in_it():
    """The fixture the looks read here is the rig's own, taken running."""
    assert any((o.get("info", {}).get("props", {}) or {}).get("node.name") == "sushi"
               for o in json.loads(DUMP) if isinstance(o, dict))


def test_a_slow_pipewire_is_said_by_the_graph_look_through_the_shared_dump(looks, monkeypatch):
    """#419's review, M1: PipeWire answering every `pw-dump` in 3 s, for ten
    minutes of the three looks at their own phases. The links' and the
    amp's reads, with 5 s, get it; the graph's, with 2 s, never does, and
    is never handed theirs: every graph look finds PipeWire not answering,
    so the supervisor says it at its second look, as with a dump of its own."""
    _, clock, look = looks

    def slow(timeout=patchbay.PW_DUMP_TIMEOUT):
        if timeout < 3:
            clock.now += timeout
            raise PatchbayError([f"pw-dump did not answer within {timeout:g}s"])
        clock.now += 3
        return DUMP

    monkeypatch.setattr(patchbay, "read_pw_dump", slow)
    for seed in range(5):
        phase = random.Random(seed)
        due = {name: clock.now + phase.uniform(0, 10) for name in look}
        end = clock.now + 600
        graph = []
        while True:
            name = min(due, key=due.get)
            if due[name] >= end:
                break
            clock.now = max(clock.now, due[name])
            said = look[name]()
            if name == "graph":
                graph.append(said)
            due[name] = clock.now + 10.0 + phase.uniform(0, 0.2)
        assert len(graph) >= 40, len(graph)  # the reads' 3 s each slow the looks' round
        assert all(said and "not answering" in said for said in graph), (seed, graph)


def test_the_graph_look_asks_with_its_own_timeout(monkeypatch):
    asked = []
    monkeypatch.setattr(patchbay, "shared_pw_dump",
                        lambda looker, max_age, timeout=None, gap=0.0: asked.append((looker, max_age, timeout))
                        or DUMP)
    assert REAL_GRAPH_NOW() is None
    assert asked == [("graph", supervisor.GRAPH_EVERY, supervisor.GRAPH_TIMEOUT)]


def test_the_links_look_is_never_handed_a_dump_within_a_settle_of_its_own(monkeypatch):
    asked, listed = [], []
    monkeypatch.setattr(patchbay, "shared_pw_dump",
                        lambda looker, max_age, timeout=None, gap=0.0: asked.append((looker, max_age, gap)) or DUMP)
    monkeypatch.setattr(patchbay, "shared_pw_links", lambda looker, max_age, timeout, gap=0.0: listed.append(
        (looker, max_age, timeout, gap)) or subprocess.CompletedProcess([], 0, stdout="", stderr=""))
    from sushi_rig import qpwgraph

    monkeypatch.setattr(rig, "_wanted_links", lambda patchbay_file, running: [])
    monkeypatch.setattr(qpwgraph, "wait_for_links", one_look)
    REAL_LINKS_NOW(Path("rig.qpwgraph"), set())
    assert asked == [("links", supervisor.LINKS_EVERY, supervisor.LINKS_SETTLE)]
    assert listed == [("links", supervisor.LINKS_EVERY, qpwgraph.PATCHBAY_TIMEOUT, supervisor.LINKS_SETTLE)]


def test_the_amps_look_takes_a_dump_at_most_half_its_pace_old(monkeypatch, tmp_path):
    """#419's review, L1: a "wired" a switch goes on is kept for a look's
    interval, so the dump under it is at most half that old."""
    asked, listed = [], []
    monkeypatch.setattr(patchbay, "shared_pw_dump", lambda looker, max_age, timeout=None, gap=0.0:
                        asked.append((looker, max_age)) or DUMP)
    monkeypatch.setattr(patchbay, "shared_pw_links", lambda looker, max_age, timeout, gap=0.0:
                        listed.append((looker, max_age)) or subprocess.CompletedProcess([], 0, stdout="", stderr=""))
    monkeypatch.setattr(amp_live, "read_links", lambda path, dump=None, listing=None:
                        dump() and listing() and {"wired": True})
    amp_live.Carla.at().links()
    assert asked == [("amp", amp_live.WIRING_EVERY / 2)] == [("amp", amp_live.AMP_SHARED_AGE)]
    assert listed == asked, "and the listing likewise"


def test_a_channel_amps_look_shares_the_dump_and_the_listing_as_a_looker_of_its_own(monkeypatch):
    """#128 part 5: a channel amp's look (`agent._channel_links`) takes the
    shared dump and the shared `pw-link -l`, as the shared amp's look does,
    at the same age, and each channel is its own looker, so one channel's
    look does not make the next one's read the graph afresh."""
    from sushi_rig import agent

    asked, listed, read = [], [], []
    monkeypatch.setattr(patchbay, "shared_pw_dump", lambda looker, max_age, timeout=None, gap=0.0:
                        asked.append((looker, max_age)) or DUMP)
    monkeypatch.setattr(patchbay, "shared_pw_links", lambda looker, max_age, timeout, gap=0.0:
                        listed.append((looker, max_age)) or subprocess.CompletedProcess([], 0, stdout="", stderr=""))
    monkeypatch.setattr(amp_live, "read_links", lambda path, client=None, dump=None, listing=None:
                        read.append(client) or (dump() and listing() and {"wired": True}))
    assert agent._channel_links("NAM-in1-amp") == {"wired": True}
    agent._channel_links("NAM-in2-amp")
    assert read == ["NAM-in1-amp", "NAM-in2-amp"]
    assert asked == [("amp:NAM-in1-amp", amp_live.AMP_SHARED_AGE), ("amp:NAM-in2-amp", amp_live.AMP_SHARED_AGE)]
    assert listed == asked, "and the listing likewise"


def test_a_fresh_amp_look_never_rests_on_a_dump_begun_before_it_was_asked(monkeypatch):
    """#419's review, M2: a graph look's read under way when the fresh look
    is asked for, and done before the look reads the graph. That dump is of
    the graph before the look was asked: the fresh look reads its own."""
    import threading

    from sushi_rig.agent import Agent

    began, release = threading.Event(), threading.Event()
    order = []

    def read(timeout=patchbay.PW_DUMP_TIMEOUT):
        if threading.current_thread().name == "graph":
            order.append("graph began")
            began.set()
            assert release.wait(10)
            order.append("graph done")
            return "begun before"
        order.append("fresh read")
        return "after it was asked"

    monkeypatch.setattr(patchbay, "read_pw_dump", read)
    seen = []
    agent = Agent(live=None, describe=lambda: {"running": False})
    graph = threading.Thread(target=lambda: patchbay.shared_pw_dump("graph", 10.0), name="graph")

    def links():
        release.set()  # the graph's read, under way when the look was asked, ends first
        graph.join(10)
        seen.append(patchbay.shared_pw_dump("amp", 10.0))
        return {"wired": True, "problems": []}

    agent.carla = amp_live.Carla(answering=lambda: True, send=lambda a, p: None, links=links)
    try:
        graph.start()
        assert began.wait(10)
        asyncio.run(agent._amp_wiring_once(("run",), fresh=True))
        assert seen == ["after it was asked"]
        assert order == ["graph began", "graph done", "fresh read"]
    finally:
        release.set()
        graph.join(10)
        agent._executor.shutdown(wait=True, cancel_futures=True)


def test_a_listing_that_failed_is_the_askers_and_is_not_kept(monkeypatch):
    """`pw-link -l` exiting non-zero is answered, for the asker to say in
    its own words, and the next look lists again."""
    answers = iter([1, 0, 0])
    runs = []

    def read_pw_links(timeout):
        runs.append(timeout)
        return subprocess.CompletedProcess(["pw-link", "-l"], next(answers), stdout="", stderr="can't connect")

    monkeypatch.setattr(patchbay, "read_pw_links", read_pw_links)
    assert patchbay.shared_pw_links("links", 10.0, 2.0).returncode == 1
    assert patchbay.shared_pw_links("amp", 10.0, 2.0).returncode == 0, "not kept: listed again"
    assert patchbay.shared_pw_links("links", 10.0, 2.0).returncode == 0
    assert len(runs) == 2, "the good one shared"


def test_the_amps_look_reads_a_failed_listing_as_could_not_look(monkeypatch, tmp_path):
    """The real `read_links`, on a shared listing that failed: as before."""
    path = tmp_path / "rig-amp.qpwgraph"
    path.write_text("<patchbay/>")
    monkeypatch.setattr(patchbay, "live_port_names", lambda dump: {})
    said = amp_live.read_links(path, dump=lambda: "{}", listing=lambda: subprocess.CompletedProcess(
        [], 1, stdout="", stderr="can't connect"))
    assert said["wired"] is None and "pw-link -l exited 1: can't connect" in said["problems"][0]


def test_a_fresh_amp_look_lists_afresh_too(monkeypatch):
    runs = []
    monkeypatch.setattr(patchbay, "read_pw_links", lambda timeout: runs.append(timeout)
                        or subprocess.CompletedProcess([], 0, stdout="", stderr=""))
    patchbay.shared_pw_links("links", 10.0, 2.0)
    with patchbay.read_afresh():
        patchbay.shared_pw_links("amp", 10.0, 2.5)
    assert runs == [2.0, 2.5], "its own, with its timeout"
    patchbay.shared_pw_links("amp", 10.0, 2.0)
    assert len(runs) == 2, "the fresh one was not kept; outside it, shared again"


def test_one_look_at_links_reads_the_listing_it_is_given(monkeypatch):
    """`qpwgraph.wait_for_links` with no settle, the real one: the listing
    given is the one read, and one that failed is said as before."""
    from sushi_rig import qpwgraph

    def no_run(*args, **kwargs):
        raise AssertionError("pw-link -l was run, not the listing given")

    monkeypatch.setattr(qpwgraph.subprocess, "run", no_run)
    given = []
    listing = lambda: given.append(1) or subprocess.CompletedProcess([], 0, stdout="", stderr="")
    assert qpwgraph.wait_for_links([], dict, settle=0, listing=listing) == []
    assert given == [1]
    failed = lambda: subprocess.CompletedProcess([], 1, stdout="", stderr="can't connect")
    with pytest.raises(qpwgraph.GraphUnreadable, match="pw-link -l exited 1: can't connect"):
        qpwgraph.wait_for_links([], dict, settle=0, listing=failed)


@pytest.fixture
def id14_agent(monkeypatch, tmp_path):
    """An agent whose machine file is the frozen laptop's (its monitor on an
    iD14), with `doctor.id14_now` stood in to say what it was given."""
    from rig_fixtures import FROZEN_LAPTOP

    from sushi_rig import doctor, machine
    from sushi_rig.agent import Agent

    monkeypatch.setattr(machine, "machine_path", lambda root: FROZEN_LAPTOP)
    given = []
    monkeypatch.setattr(doctor, "id14_now", lambda spec, dump, root=None: given.append((spec is not None, dump)))
    agent = Agent(live=None, describe=lambda: {"running": False}, root=tmp_path)
    yield agent, given
    agent._executor.shutdown(wait=True, cancel_futures=True)


def test_the_id14_look_takes_the_dump_the_graphs_looks_share(monkeypatch, id14_agent):
    agent, given = id14_agent
    reads = Reads()
    monkeypatch.setattr(patchbay, "read_pw_dump", reads)
    patchbay.shared_pw_dump("graph", 10.0)
    agent._id14_now()
    assert given == [(True, "dump 1")] and reads.n == 1, "the graph's, not a read of its own"
    agent._id14_now()
    assert given[-1] == (True, "dump 2"), "never the one it had"


def test_the_id14_look_leaves_a_graph_it_cannot_read_to_id14_now(monkeypatch, id14_agent):
    agent, given = id14_agent
    monkeypatch.setattr(patchbay, "read_pw_dump", Reads(fail=True))
    agent._id14_now()
    assert given == [(True, None)], "id14_now reads, and says why, itself"


def test_the_id14_look_reads_no_graph_where_the_monitor_is_no_id14(monkeypatch, id14_agent):
    from sushi_rig import machine

    agent, given = id14_agent
    monkeypatch.setattr(machine, "machine_path", lambda root: root / "no-machine-file.yaml")
    monkeypatch.setattr(patchbay, "read_pw_dump", lambda timeout=None: pytest.fail("a pw-dump was read"))
    agent._id14_now()
    assert given == [(False, None)]
