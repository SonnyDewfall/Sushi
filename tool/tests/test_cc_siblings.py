"""A CC mapping removed live takes its siblings with it (#425), and the
agent puts them back: `Agent._midi_cc_live` against a stand-in Sushi whose
disconnect does what Sushi 1.3.0's does.

Sushi 1.3.0's `MidiDispatcher::disconnect_cc_from_parameter` takes off
every mapping of the processor on that input, CC and channel, whatever the
parameter (midi_dispatcher.cpp:198-206). test_cc_siblings_sushi.py shows it
on the binary, and the same fix there. Here, the cases: siblings connected
again after a remove and before the adds, never a second of one Sushi kept,
the read-back exact on each place a remove reached, and an undo that puts
back what its own disconnects took.

Called directly, with the running config's mappings (`was`) as the test
gives them: a compiled rig has no siblings today (the compiler refuses a
control bound twice and two controls on one CC), so no route reaches this
yet; a live change of mappings Sushi holds is what this guards.
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

pytest.importorskip("aiohttp")

from sushi_rig.agent import Agent, _MidiOrigin, cc_unlisted, cc_where  # noqa: E402


def mapping(parameter, cc=7, plugin="delay", channel=0, low=0.0, high=1.0):
    return {"plugin_name": plugin, "parameter_name": parameter, "cc_number": cc, "port": 0, "channel": channel,
            "min_range": low, "max_range": high, "mode": "absolute"}


MIX, FEEDBACK, SPREAD = mapping("Dry/Wet level"), mapping("Feedback"), mapping("Spread")
OTHER_CC, OTHER_CHANNEL, OTHER_PLUGIN = mapping("Feedback", cc=8), mapping("Spread", channel=1), mapping(
    "gain", plugin="vocal_send")


class Sushi:
    """CC mappings as Sushi 1.3.0 holds them: a connect adds one (a second of
    one it has, too), a disconnect takes off every one of its place
    (`cc_where`). `refuse` names connects that raise, by parameter, once
    each; `ignore` connects Sushi accepts and does not hold; `whole` lists
    ranges by their whole part, as 1.3.0 does."""

    def __init__(self, held, *, refuse=(), ignore=(), whole=False):
        self.held = [dict(m) for m in held]
        self.calls = []
        self.refuse = list(refuse)
        self.ignore = set(ignore)
        self.whole = whole
        self.disconnect_fails_after = None  # a disconnect that takes its place off, then raises this

    def live(self):
        return SimpleNamespace(connect=lambda: self, disconnect=lambda c: None, connect_cc=self.connect,
                               disconnect_cc=self.disconnect, cc_connections=self.read)

    def connect(self, controller, m):
        self.calls.append(("connect", m["parameter_name"]))
        if m["parameter_name"] in self.refuse:
            self.refuse.remove(m["parameter_name"])
            raise RuntimeError(f"Sushi refused {m['parameter_name']}")
        if m["parameter_name"] not in self.ignore:
            self.held.append(dict(m))

    def disconnect(self, controller, m):
        self.calls.append(("disconnect", m["parameter_name"]))
        self.held = [h for h in self.held if cc_where(h) != cc_where(m)]
        if self.disconnect_fails_after:
            raise RuntimeError(self.disconnect_fails_after)

    def read(self, controller):
        if self.whole:
            return [dict(h, min_range=float(int(h["min_range"])), max_range=float(int(h["max_range"])))
                    for h in self.held]
        return [dict(h) for h in self.held]

    def names(self):
        return sorted((h["plugin_name"], h["parameter_name"], h["cc_number"], h["channel"]) for h in self.held)


def names(*mappings):
    return sorted((m["plugin_name"], m["parameter_name"], m["cc_number"], m["channel"]) for m in mappings)


def change(sushi, removes, adds, was):
    agent = Agent(live=sushi.live())
    try:
        return asyncio.run(agent._midi_cc_live(_MidiOrigin("POST", "/test"), removes, adds, was=was))
    finally:
        agent._executor.shutdown(wait=True, cancel_futures=True)


def test_a_remove_connects_its_siblings_again_before_the_adds_and_answers_live():
    was = [MIX, FEEDBACK, OTHER_CC, OTHER_CHANNEL, OTHER_PLUGIN]
    sushi = Sushi(was)
    assert change(sushi, [MIX], [SPREAD], was) == (None, None)
    assert sushi.calls == [("disconnect", "Dry/Wet level"), ("connect", "Feedback"), ("connect", "Spread")]
    assert sushi.names() == names(FEEDBACK, SPREAD, OTHER_CC, OTHER_CHANNEL, OTHER_PLUGIN), \
        "another CC, channel or plugin is another place, and untouched"


def test_two_removes_on_one_place_put_back_only_what_stays():
    third = mapping("Spread")
    was = [MIX, FEEDBACK, third]
    sushi = Sushi(was)
    assert change(sushi, [MIX, FEEDBACK], [], was) == (None, None)
    assert sushi.calls == [("disconnect", "Dry/Wet level"), ("disconnect", "Feedback"), ("connect", "Spread")]
    assert sushi.names() == names(third)


def test_a_sibling_sushi_still_lists_is_not_connected_a_second_time():
    """A Sushi whose disconnect takes only the one (as the agent assumed
    before #425): nothing to put back, and nothing connected beside itself."""
    was = [MIX, FEEDBACK]
    sushi = Sushi(was)
    sushi.disconnect = lambda c, m: (sushi.calls.append(("disconnect", m["parameter_name"])),
                                     setattr(sushi, "held", [h for h in sushi.held if h != m]))
    assert change(sushi, [MIX], [], was) == (None, None)
    assert sushi.calls == [("disconnect", "Dry/Wet level")]
    assert sushi.names() == names(FEEDBACK)


def test_siblings_are_found_where_sushi_lists_ranges_by_their_whole_part():
    mix, feedback = mapping("Dry/Wet level", low=0.25, high=0.75), mapping("Feedback", low=0.1, high=0.9)
    sushi = Sushi([mix, feedback], whole=True)
    assert change(sushi, [mix], [], [mix, feedback]) == (None, None)
    assert sushi.calls == [("disconnect", "Dry/Wet level"), ("connect", "Feedback")]
    assert sushi.held == [feedback]


def test_a_sibling_that_will_not_connect_again_is_undone_to_the_map_as_it_was():
    was = [MIX, FEEDBACK]
    sushi = Sushi(was, refuse=["Feedback"])
    failure, unknown = change(sushi, [MIX], [SPREAD], was)
    assert "Sushi refused Feedback" in failure and unknown is None, (failure, unknown)
    assert sushi.calls == [("disconnect", "Dry/Wet level"), ("connect", "Feedback"),  # refused
                           ("connect", "Dry/Wet level"), ("connect", "Feedback")]  # the undo, then the sibling
    assert sushi.names() == names(MIX, FEEDBACK)


def test_an_undone_add_takes_its_places_others_off_and_they_are_put_back():
    """The spread accepted and not held: the read-back says so, its undo's
    disconnect takes the feedback (put back after the remove) off with it,
    and the mix is connected again. The agent then connects the feedback
    once more, and Sushi holds what `was` says: nothing unknown."""
    was = [MIX, FEEDBACK]
    sushi = Sushi(was, ignore=["Spread"])
    failure, unknown = change(sushi, [MIX], [SPREAD], was)
    assert "not there" in failure and unknown is None, (failure, unknown)
    assert sushi.calls[-3:] == [("disconnect", "Spread"), ("connect", "Dry/Wet level"), ("connect", "Feedback")]
    assert sushi.names() == names(MIX, FEEDBACK)


def test_an_undo_puts_back_only_at_the_places_it_touched():
    """#431's review, `lost`'s scope: a mapping of `was` at a place the
    change and its undo never touched, which Sushi does not list, is not
    connected by the undo; the read-back after says the map is not known."""
    was = [MIX, FEEDBACK, OTHER_PLUGIN]
    sushi = Sushi([MIX, FEEDBACK], ignore=["Spread"])
    failure, unknown = change(sushi, [MIX], [SPREAD], was)
    assert "not there" in failure, failure
    assert ("connect", "gain") not in sushi.calls, sushi.calls
    assert sushi.names() == names(MIX, FEEDBACK)
    assert unknown is not None and "gain" in unknown and "not the running config's" in unknown, unknown


def test_the_read_back_is_exact_where_a_remove_reached():
    """A sibling Sushi no longer lists once the change is made (here, taken
    off by something after its reconnect) is not answered as live: the
    place must hold what the change leaves."""
    was = [MIX, FEEDBACK]
    sushi = Sushi(was)
    reads = []
    real = sushi.read

    def read(controller):
        reads.append(1)
        held = real(controller)
        return [h for h in held if h["parameter_name"] != "Feedback"] if len(reads) == 2 else held

    sushi.read = read
    failure, unknown = change(sushi, [MIX], [], was)
    assert failure is not None and "Feedback" in failure and "not there" in failure, failure
    assert sushi.names() == names(MIX, FEEDBACK) and unknown is None


def test_a_mapping_the_config_does_not_have_goes_with_a_remove_at_its_place():
    """One Sushi held and the running config never had: Sushi's disconnect
    takes it too, and it is not put back (only `was` is), so Sushi then
    holds what the config says."""
    stray = mapping("Spread")
    sushi = Sushi([MIX, stray])
    assert change(sushi, [MIX], [], [MIX]) == (None, None)
    assert sushi.held == []


def test_a_place_a_remove_reached_listing_more_than_the_change_leaves_is_not_answered_live():
    """A second of the sibling listed after the change (as a Sushi that
    connects a second of one it has would hold it): the place is not what
    the change leaves, so not live."""
    was = [MIX, FEEDBACK]
    sushi = Sushi(was)
    reads = []
    real = sushi.read

    def read(controller):
        reads.append(1)
        held = real(controller)
        return held + [dict(FEEDBACK)] if len(reads) == 2 else held

    sushi.read = read
    failure, unknown = change(sushi, [MIX], [], was)
    assert failure is not None and "Feedback" in failure and "there and not in it" in failure, failure


def test_a_change_with_no_remove_is_read_back_as_before():
    """Only an add: no place a remove reached, so a mapping the config does
    not name on Sushi, even at the add's own place, is not this change's to
    judge (#431's review: one rule, whether or not a remove happened)."""
    stray = mapping("Spread", cc=9)
    sushi = Sushi([stray])
    assert change(sushi, [], [FEEDBACK], []) == (None, None)
    assert sushi.calls == [("connect", "Feedback")]
    beside = mapping("Spread")  # at FEEDBACK's own place
    sushi = Sushi([beside])
    assert change(sushi, [], [FEEDBACK], []) == (None, None)
    assert sushi.names() == names(beside, FEEDBACK)


def test_an_adds_place_is_not_read_exactly_when_a_remove_is_elsewhere():
    """The same rule with a remove at another place: that place is exact,
    the add's is not, so a stray at the add's place does not undo it."""
    beside = mapping("Spread")  # at FEEDBACK's place, which the config does not name
    was = [OTHER_CC]
    sushi = Sushi([OTHER_CC, beside])
    assert change(sushi, [OTHER_CC], [FEEDBACK], was) == (None, None)
    assert sushi.names() == names(beside, FEEDBACK)
    # Where the remove reached, a stray still refuses the change.
    stray = mapping("Spread", cc=8)
    sushi = Sushi([OTHER_CC])
    sushi.disconnect = lambda c, m: (sushi.calls.append(("disconnect", m["parameter_name"])),
                                     setattr(sushi, "held", [stray]))
    failure, unknown = change(sushi, [OTHER_CC], [], was)
    assert failure is not None and "there and not in it" in failure, failure


def test_cc_where_and_cc_unlisted():
    assert cc_where(MIX) == cc_where(FEEDBACK) == ("delay", 7, 0, 0)
    assert len({cc_where(m) for m in (MIX, OTHER_CC, OTHER_CHANNEL, OTHER_PLUGIN)}) == 4
    assert cc_where(mapping("x", channel="all")) == ("delay", 7, 0, "all")
    rounded = mapping("Dry/Wet level", low=0.25, high=0.75)
    assert cc_unlisted([MIX, FEEDBACK], [MIX]) == [FEEDBACK]
    assert cc_unlisted([rounded, FEEDBACK], [dict(rounded, min_range=0.0, max_range=0.0)]) == [FEEDBACK]
    assert cc_unlisted([MIX, MIX], [MIX]) == [MIX], "one listed entry is one mapping"
    assert cc_unlisted([MIX], []) == [MIX] and cc_unlisted([], [MIX]) == []
    unnamed = dict(FEEDBACK, parameter_name="parameter 3")
    assert cc_unlisted([FEEDBACK], [unnamed]) == [], "an unnamed entry at its place may be it: not connected over"
    assert cc_unlisted([FEEDBACK], [dict(unnamed, cc_number=8)]) == [FEEDBACK], "another place is not it"
    assert cc_unlisted([FEEDBACK], [dict(FEEDBACK, plugin_name="processor 4")]) == []
    # #431's review: an unnamed parameter on another, named processor is not it.
    assert cc_unlisted([FEEDBACK], [dict(FEEDBACK, plugin_name="other", parameter_name="parameter 3")]) == [FEEDBACK]


def test_a_sibling_sushi_lists_unnamed_is_not_connected_over_and_the_map_is_said_not_known():
    """Sushi's list names a parameter it cannot read "parameter N": the
    feedback may be that entry, so it is not connected again beside it; the
    exact read-back then cannot show the place as the change leaves it, so
    the change is undone and the map said not known."""
    was = [MIX, FEEDBACK]
    sushi = Sushi(was)
    sushi.disconnect = lambda c, m: (sushi.calls.append(("disconnect", m["parameter_name"])),
                                     setattr(sushi, "held", [h for h in sushi.held if h != m]))
    real = sushi.read
    sushi.read = lambda c: [dict(h, parameter_name="parameter 3") if h["parameter_name"] == "Feedback" else h
                            for h in real(c)]
    failure, unknown = change(sushi, [MIX], [], was)
    assert failure is not None and unknown is not None and "not the running config's" in unknown, (failure, unknown)
    assert ("connect", "Feedback") not in sushi.calls



def test_a_failed_disconnect_puts_back_the_siblings_it_took_at_its_own_place():
    """#431's review: the place of the mapping in flight is one the undo
    touched, though nothing at it is undone. MIX's disconnect takes the
    feedback off with it and then fails; an entry Sushi lists unnamed on
    MIX's CC ("processor 12", `cc_unnamed_alike`) may be MIX, so MIX is not
    connected again, and the undo has nothing of its own at that place. The
    feedback is still connected again, since the flight's place is in what
    the undo touched (`touched`'s `| {cc_where(flight)}`)."""
    unnamed = mapping("parameter 3", plugin="processor 12")
    was = [MIX, FEEDBACK]
    sushi = Sushi(was + [unnamed])
    sushi.disconnect_fails_after = "Sushi did not confirm the disconnect"
    failure, unknown = change(sushi, [MIX], [], was)
    assert failure is not None and "Sushi did not confirm the disconnect" in failure, failure
    assert sushi.calls == [("disconnect", "Dry/Wet level"), ("connect", "Feedback")], sushi.calls
    assert sushi.names() == names(FEEDBACK, unnamed)
    assert unknown is not None and "came off is not known" in unknown, unknown
