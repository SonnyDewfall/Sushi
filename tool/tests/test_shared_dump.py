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


def test_forget_has_the_next_look_read_afresh():
    reads, clock = Reads(), Clock()
    shared = SharedDump(read=reads, clock=clock)
    shared.take("graph", 10.0)
    shared.forget()
    assert shared.take("amp", 10.0) == "dump 2"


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
    patchbay.forget_shared()
    patchbay.shared_pw_links("amp", 10.0, 2.0)
    assert len(runs) == 2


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
