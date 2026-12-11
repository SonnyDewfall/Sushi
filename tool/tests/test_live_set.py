"""`set_live_parameter` and `set_live_bypass` against a stand-in controller:
that they look names up to ids, set the value as a float, and close the
connection however it goes. That elkpy answers these calls as written here is
not shown by this file: it was read from elkpy 1.3.0, and no Sushi was
available when they were added."""

from __future__ import annotations

import re
import struct
import sys
from types import SimpleNamespace

import pytest

from sushi_rig import live


class _Controller:
    def __init__(self):
        self.calls = []
        self.closed = False
        self.audio_graph = self
        self.parameters = self

    def get_processor_id(self, name):
        self.calls.append(("get_processor_id", name))
        return {"reverb": 7}[name]

    def get_parameter_id(self, pid, name):
        self.calls.append(("get_parameter_id", pid, name))
        return {"Mix": 3}[name]

    response = None  # what a setter hands back; None is a Sushi that answered at once

    def set_parameter_value(self, pid, param_id, value):
        self.calls.append(("set_parameter_value", pid, param_id, value))
        return self.response

    def set_processor_bypass_state(self, pid, state):
        self.calls.append(("set_processor_bypass_state", pid, state))
        return self.response

    def close(self):
        self.closed = True


class _Holding(_Controller):
    """A Sushi that holds what it is set at once, as a read back shows."""

    def set_parameter_value(self, pid, param_id, value):
        self.__dict__.setdefault("values", {})[(pid, param_id)] = value
        return super().set_parameter_value(pid, param_id, value)

    def get_parameter_value(self, pid, param_id):
        return self.__dict__.get("values", {}).get((pid, param_id), 0.0)

    def set_processor_bypass_state(self, pid, state):
        self.__dict__.setdefault("bypassed", {})[pid] = state
        return super().set_processor_bypass_state(pid, state)

    def get_processor_bypass_state(self, pid):
        return self.__dict__.get("bypassed", {}).get(pid, False)


@pytest.fixture
def controller(monkeypatch):
    fake = _Controller()
    monkeypatch.setattr(live, "_controller", lambda address: fake)
    return fake


@pytest.fixture
def holding(monkeypatch):
    """A stand-in that can be read back, as a real Sushi can: a parameter's
    set (#270) and a bypass return only once a read shows them held, so one
    that cannot be read never is."""
    fake = _Holding()
    monkeypatch.setattr(live, "_controller", lambda address: fake)
    return fake


def test_a_parameter_is_set_by_the_ids_its_names_resolve_to(holding):
    controller = holding
    live.set_live_parameter("reverb", "Mix", 1, "somewhere:1")
    assert controller.calls == [
        ("get_processor_id", "reverb"),
        ("get_parameter_id", 7, "Mix"),
        ("set_parameter_value", 7, 3, 1.0),
    ]
    assert isinstance(controller.calls[-1][-1], float)
    assert controller.closed


def test_bypass_is_set_on_the_processor_the_name_resolves_to(holding):
    controller = holding
    live.set_live_bypass("reverb", True)
    assert controller.calls == [
        ("get_processor_id", "reverb"), ("set_processor_bypass_state", 7, True),
    ]
    assert controller.closed


@pytest.mark.parametrize("call", [
    lambda: live.set_live_parameter("nope", "Mix", 0.5),
    lambda: live.set_live_parameter("reverb", "nope", 0.5),
    lambda: live.set_live_bypass("nope", True),
])
def test_an_unknown_name_propagates_and_the_connection_is_still_closed(controller, call):
    with pytest.raises(KeyError):
        call()
    assert controller.closed


# --------------------------------------------------------------------------- #
# A change Sushi did not confirm is an error, not a warning
# --------------------------------------------------------------------------- #

class _Response:
    """Stands in for elkpy's SushiCommandResponse: an event Sushi sets, with
    `error` true if what it set it for was a failure."""

    def __init__(self, set_=True, error=False):
        self._set, self.error = set_, error

    def is_set(self):
        return self._set


def test_a_strict_wait_raises_on_an_error_and_on_silence():
    live._wait(_Response(), strict=True)
    with pytest.raises(live.LiveError, match="reported an error"):
        live._wait(_Response(error=True), strict=True)
    with pytest.raises(live.LiveError, match="did not confirm"):
        live._wait(_Response(set_=False), timeout=0.05, interval=0.01, strict=True)


def test_a_strict_wait_tells_a_change_that_may_have_landed_from_one_that_did_not():
    """#366's review: not confirmed in time, with a reading that cannot tell,
    may or may not have been applied, and is `LiveUncertain` (the agent's
    502 `not_held`); read back unapplied, or reported failed, it is certain,
    and a plain `LiveError`."""
    with pytest.raises(live.LiveUncertain, match="so it may or may not have been applied$"):
        live._wait(_Response(set_=False), timeout=0.05, interval=0.01, strict=True, applied=lambda: None)
    with pytest.raises(live.LiveError, match="reading it back shows it was not applied$") as caught:
        live._wait(_Response(set_=False), timeout=0.05, interval=0.01, strict=True, applied=lambda: False)
    assert not isinstance(caught.value, live.LiveUncertain)
    with pytest.raises(live.LiveError, match="reported an error") as caught:
        live._wait(_Response(error=True), strict=True)
    assert not isinstance(caught.value, live.LiveUncertain)


def test_a_lenient_wait_still_only_warns(capsys):
    """`push` builds a whole rig with it and carries on past a slow answer."""
    live._wait(_Response(error=True))
    live._wait(_Response(set_=False), timeout=0.05, interval=0.01)
    err = capsys.readouterr().err
    assert "Sushi reported an error" in err and "not confirmed" in err


@pytest.mark.parametrize("response, said, uncertain", [(_Response(error=True), "reported an error", False),
                                                       (_Response(set_=False), "did not confirm", True)])
@pytest.mark.parametrize("call", [
    lambda: live.set_live_parameter("reverb", "Mix", 0.5),
    lambda: live.set_live_bypass("reverb", True),
])
def test_a_setter_raises_when_sushi_does_not_confirm(controller, monkeypatch, response, said, uncertain, call):
    """The first send's own failure, by its words: the read-back that follows
    (`_not_held`) raises a `LiveError` of its own half a second later, so a
    first send that was not strict would still have raised one (#359's
    review), and the resend's failure has the same words: so the failure is
    also the only send made. Sushi reporting an error is a refusal; one not
    confirmed, with a reading that cannot tell (this stand-in has none), is
    `LiveUncertain`, the agent's `not_held` (#366's review)."""
    monkeypatch.setattr(live, "CONFIRM_TIMEOUT", 0.05)
    controller.response = response
    with pytest.raises(live.LiveError, match=said) as caught:
        call()
    assert not isinstance(caught.value, live.LiveNotHeld), "the first send's own failure, not the read-back's"
    assert isinstance(caught.value, live.LiveUncertain) is uncertain
    sends = [c for c in controller.calls if c[0].startswith("set_")]
    assert len(sends) == 1, f"refused at the first send, not after a read-back and a resend: {sends}"
    assert controller.closed


def test_a_missing_elkpy_is_an_exception_with_the_hint_not_an_exit(monkeypatch):
    """A library module that exits the process takes the agent's executor
    thread, and with it the event loop, down."""
    monkeypatch.setitem(sys.modules, "elkpy", None)
    monkeypatch.delitem(sys.modules, "elkpy.sushicontroller", raising=False)
    with pytest.raises(live.ElkpyMissing, match=re.escape('pip install -e "tool[live]"')) as caught:
        live._controller("localhost:1")
    assert isinstance(caught.value, live.LiveError)


class _MoveGraph:
    """Two tracks, so a wrong track id would show; records the one command."""

    def __init__(self, fake):
        self.fake = fake
        self.moves = []

    def get_all_tracks(self):
        return [SimpleNamespace(id=1, name="main"), SimpleNamespace(id=9, name="aux")]

    def get_track_processors(self, tid):
        if tid == 9:
            return [SimpleNamespace(id=7, name="delay")]
        return [SimpleNamespace(id=2, name="comp"), SimpleNamespace(id=3, name="drive"),
                SimpleNamespace(id=4, name="reverb")]

    def move_processor_on_track(self, *args):
        self.moves.append(args)
        return self.fake.response


@pytest.fixture
def move_controller(monkeypatch):
    fake = _Controller()
    fake.audio_graph = _MoveGraph(fake)
    monkeypatch.setattr(live, "_controller", lambda address: fake)
    monkeypatch.setattr(live, "CONFIRM_TIMEOUT", 0.05)
    return fake


def test_a_move_is_only_reported_when_sushi_confirmed_it(move_controller):
    """The agent and the listener both act on `outcome == "moved"`."""
    fake = move_controller
    fake.response = _Response()
    move = live.move_live_processor("drive", -1)
    assert move.outcome == "moved" and move.message == "moved drive earlier"
    assert move.chain == ["comp", "drive", "reverb"], "the chain it was on before"
    assert fake.audio_graph.moves == [(3, 1, 1, 2, False)], \
        "processor, source track, destination track, before comp, not at the back"
    for response in (_Response(error=True), _Response(set_=False)):
        fake.response = response
        with pytest.raises(live.LiveError):
            live.move_live_processor("drive", -1)
        assert fake.closed


def test_a_move_that_is_a_no_op_or_has_no_target_sends_nothing(move_controller):
    fake = move_controller
    unchanged = live.move_live_processor("comp", -1)
    assert (unchanged.outcome, unchanged.message) == ("unchanged", "comp is already first in the chain")
    assert live.move_live_processor("reverb", 1).message == "reverb is already last in the chain"
    absent = live.move_live_processor("main", 1)
    assert (absent.outcome, absent.chain) == ("absent", None), "a track is not a processor"
    assert absent.message == "no processor named 'main' on any track"
    assert fake.audio_graph.moves == []


def test_the_last_step_later_is_the_back_of_the_chain(move_controller):
    move_controller.response = _Response()
    live.move_live_processor("drive", 1)
    assert move_controller.audio_graph.moves == [(3, 1, 1, 0, True)]


def test_a_planned_move_is_sent_as_planned_without_walking_again(move_controller):
    fake = move_controller
    fake.response = _Response()
    planned = live.plan_live_move("drive", -1)
    assert planned.outcome == "planned" and fake.audio_graph.moves == [], "planning sends nothing"
    fake.audio_graph.get_all_tracks = lambda: pytest.fail("walked again")
    sent = live.send_live_move(planned)
    assert sent.outcome == "moved" and fake.audio_graph.moves == [(3, 1, 1, 2, False)]


@pytest.mark.parametrize("processor, direction", [("comp", -1), ("nope", 1)])
def test_only_a_planned_move_can_be_sent(move_controller, processor, direction):
    with pytest.raises(ValueError, match="planned"):
        live.send_live_move(live.plan_live_move(processor, direction))
    assert move_controller.audio_graph.moves == []


def test_a_move_on_the_callers_controller_walks_once_and_leaves_it_open(move_controller):
    fake = move_controller
    fake.response = _Response()
    walks = []
    real = fake.audio_graph.get_all_tracks
    fake.audio_graph.get_all_tracks = lambda: (walks.append(1), real())[1]
    live.move_live_processor("drive", -1, controller=fake)
    assert len(walks) == 1, "one walk, one decision, one command"
    assert not fake.closed


def test_a_setter_on_the_callers_controller_uses_it_and_leaves_it_open(holding, monkeypatch):
    controller = holding
    monkeypatch.setattr(live, "_controller", lambda address: pytest.fail("built a second connection"))
    live.set_live_parameter("reverb", "Mix", 0.5, controller=controller)
    live.set_live_bypass("reverb", True, controller=controller)
    assert len(controller.calls) == 5
    assert not controller.closed


def test_a_pedals_sets_are_looked_up_then_sent_back_to_back_in_their_order(monkeypatch):
    """#267: a blend's two sends' gains, the heel channel's first. Every id
    first, then both sets, then each confirmed, so the second does not wait
    a confirmation behind the first; polled at the pedal's interval."""
    class Two(_Holding):
        def get_processor_id(self, name):
            self.calls.append(("get_processor_id", name))
            return {"clean_send": 4, "lead_send": 5}[name]

        def get_parameter_id(self, pid, name):
            self.calls.append(("get_parameter_id", pid, name))
            return {"gain": 0}[name]

    fake = Two()
    waits = []
    monkeypatch.setattr(live, "_controller", lambda address: fake)
    monkeypatch.setattr(live, "_wait", lambda response, **kw: waits.append((fake.calls[-1][0], kw["interval"])))
    live.set_live_parameters([("clean_send", "gain", 0.7), ("lead_send", "gain", 0.2)])
    assert fake.calls == [
        ("get_processor_id", "clean_send"), ("get_parameter_id", 4, "gain"),
        ("get_processor_id", "lead_send"), ("get_parameter_id", 5, "gain"),
        ("set_parameter_value", 4, 0, 0.7), ("set_parameter_value", 5, 0, 0.2),
    ]
    assert waits == [("set_parameter_value", live.PEDAL_CONFIRM_POLL)] * 2, "both sent before either waited"
    assert fake.closed


def test_a_pedals_ids_are_looked_up_once_a_connection(monkeypatch):
    """The pedal's task holds its connection while the pedal moves: its
    sends are looked up on the first set and not again on that connection."""
    fake = _Holding()
    monkeypatch.setattr(live, "_wait", lambda response, **kw: None)
    for value in (0.1, 0.2):
        live.set_live_parameters([("reverb", "Mix", value)], controller=fake)
    assert fake.calls == [("get_processor_id", "reverb"), ("get_parameter_id", 7, "Mix"),
                          ("set_parameter_value", 7, 3, 0.1), ("set_parameter_value", 7, 3, 0.2)]
    assert not fake.closed, "the caller's connection stays the caller's"
    other = _Holding()
    live.set_live_parameters([("reverb", "Mix", 0.3)], controller=other)
    assert other.calls[0] == ("get_processor_id", "reverb"), "another connection looks them up again"


class Lagging(_Controller):
    """Sushi as the CI run saw it (#267): a set answered at once (no async
    response to wait on), its value held only some reads later, and
    the sets `dropped` counts, by processor id, never held at all."""

    def __init__(self, lag=3, dropped=None):
        super().__init__()
        self.lag, self.dropped = lag, dict(dropped or {})
        self.held: dict = {}
        self.queued: dict = {}
        self.reads = 0

    def get_processor_id(self, name):
        return {"clean_send": 4, "lead_send": 5}[name]

    def get_parameter_id(self, pid, name):
        return 0

    def set_parameter_value(self, pid, param_id, value):
        self.calls.append(("set_parameter_value", pid, param_id, value))
        if self.dropped.get(pid):
            self.dropped[pid] -= 1
            return None
        self.queued[(pid, param_id)] = [value, self.lag]
        return None

    def get_parameter_value(self, pid, param_id):
        self.reads += 1
        waiting = self.queued.get((pid, param_id))
        if waiting is not None:
            waiting[1] -= 1
            if waiting[1] <= 0:
                self.held[(pid, param_id)] = self.queued.pop((pid, param_id))[0]
        return self.held.get((pid, param_id), 0.8333333)


PAIR = [("clean_send", "gain", 0.25), ("lead_send", "gain", 0.5)]


def test_a_pedals_sets_return_only_once_sushi_holds_both(monkeypatch):
    """#267's CI run on a real Sushi: read straight after the call, the
    heel's send still had its old gain. The call reads each set back until
    Sushi holds it, so it returns with both there, and sends nothing twice."""
    fake = Lagging(lag=3)
    live.set_live_parameters(PAIR, controller=fake)
    assert [fake.get_parameter_value(4, 0), fake.get_parameter_value(5, 0)] == [0.25, 0.5]
    assert [c[1] for c in fake.calls] == [4, 5], "each sent once, heel first"
    assert fake.reads > 2, "read back, more than once"


def test_a_set_sushi_did_not_take_is_sent_again(monkeypatch):
    """The heel's first set dropped (the other way the run could be read):
    not held within `PEDAL_HELD_TIMEOUT`, so it is sent once more, and the
    call returns with both held."""
    monkeypatch.setattr(live, "PEDAL_HELD_TIMEOUT", 0.02)
    fake = Lagging(lag=1, dropped={4: 1})
    live.set_live_parameters(PAIR, controller=fake)
    assert [c[1:] for c in fake.calls] == [(4, 0, 0.25), (5, 0, 0.5), (4, 0, 0.25)], "the heel's again, alone"
    assert fake.held == {(4, 0): 0.25, (5, 0): 0.5}


def test_a_set_sushi_never_holds_is_an_error_naming_it(monkeypatch):
    """Never left at a stale value without a word: set twice, not held,
    `LiveError` naming the send (the pedal's task says it in /health)."""
    monkeypatch.setattr(live, "PEDAL_HELD_TIMEOUT", 0.02)
    fake = Lagging(lag=1, dropped={4: 2})
    with pytest.raises(live.LiveError, match="Sushi does not hold clean_send/gain at 0.25: set twice"):
        live.set_live_parameters(PAIR, controller=fake)
    assert [c[1] for c in fake.calls] == [4, 5, 4]


# --------------------------------------------------------------------------- #
# A page's set, read back until Sushi holds it (#270)
# --------------------------------------------------------------------------- #

def test_a_page_set_returns_only_once_sushi_holds_it():
    """#269's CI run, and this branch's own on a real Sushi 1.3.0: a set is
    answered before Sushi holds it, so a read straight after found the value
    from before. The page's single set reads its value back until Sushi
    holds it, as a pedal's do, and sends it once."""
    fake = Lagging(lag=3)
    live.set_live_parameter("clean_send", "gain", 0.25, controller=fake)
    assert fake.held == {(4, 0): 0.25}, "held when the call returns, not queued"
    assert [c[1:] for c in fake.calls] == [(4, 0, 0.25)], "sent once"
    assert fake.reads > 2, "read back, more than once"


def test_a_page_set_sushi_did_not_take_is_sent_again(monkeypatch):
    """Not held within `HELD_TIMEOUT` (here, dropped): sent once more, and
    the call returns with it held."""
    monkeypatch.setattr(live, "HELD_TIMEOUT", 0.02)
    fake = Lagging(lag=1, dropped={4: 1})
    live.set_live_parameter("clean_send", "gain", 0.25, controller=fake)
    assert [c[1:] for c in fake.calls] == [(4, 0, 0.25), (4, 0, 0.25)]
    assert fake.held == {(4, 0): 0.25}


def test_a_page_set_sushi_never_holds_is_an_error_naming_it(monkeypatch):
    """Set twice and still at the value from before: `LiveError` naming the
    parameter (the agent's 502), so the page never shows a change Sushi does
    not hold, and nothing is logged for undo."""
    monkeypatch.setattr(live, "HELD_TIMEOUT", 0.02)
    fake = Lagging(lag=1, dropped={4: 2})
    with pytest.raises(live.LiveError, match="Sushi does not hold clean_send/gain at 0.25: set twice"):
        live.set_live_parameter("clean_send", "gain", 0.25, controller=fake)
    assert [c[1:] for c in fake.calls] == [(4, 0, 0.25), (4, 0, 0.25)]


class Stepped(Lagging):
    """A parameter Sushi holds at steps of a quarter: a set lands, some
    reads later, on the step nearest the value asked."""

    def set_parameter_value(self, pid, param_id, value):
        return super().set_parameter_value(pid, param_id, round(value * 4) / 4)


def test_a_page_set_held_at_a_step_next_to_the_value_asked_is_held(monkeypatch):
    """Sushi may hold a stepped or clamped parameter at a value next to the
    one asked, which a read back can never match. The value it held before
    the set is read first, and a reading that is no longer that value is the
    set held: the call returns, having sent it once, with no error."""
    monkeypatch.setattr(live, "HELD_TIMEOUT", 0.02)
    fake = Stepped(lag=2)
    live.set_live_parameter("clean_send", "gain", 0.3, controller=fake)
    assert fake.held == {(4, 0): 0.25}
    assert [c[1:] for c in fake.calls] == [(4, 0, 0.25)], "sent once: held at its step"


def test_a_page_set_that_rounds_to_the_step_already_held_is_an_error(monkeypatch):
    """The case the docs name: a stepped parameter asked a value that rounds
    to the step it already holds never reads as anything but the value from
    before, so it cannot be told from a set not yet held, and is `LiveError`
    (the route's 502) after the resend. Whether a real Sushi holds a stepped
    parameter at a step has not been seen."""
    monkeypatch.setattr(live, "HELD_TIMEOUT", 0.02)
    fake = Stepped(lag=1)
    fake.held[(4, 0)] = 0.25
    with pytest.raises(live.LiveError, match="Sushi does not hold clean_send/gain at 0.3: set twice"):
        live.set_live_parameter("clean_send", "gain", 0.3, controller=fake)
    assert fake.held == {(4, 0): 0.25}
    assert [c[1:] for c in fake.calls] == [(4, 0, 0.25)] * 2


def test_a_page_set_smaller_than_the_tolerance_waits_until_sushi_holds_it():
    """#358's review: from 0.5, a set to 0.504 read within `verify.TOLERANCE`
    of the value asked on the first read, while Sushi still held 0.5, so the
    call returned before the set was held. With the value from before known,
    it returns once the reading is no longer that value."""
    fake = Lagging(lag=4)
    fake.held[(4, 0)] = 0.5
    live.set_live_parameter("clean_send", "gain", 0.504, controller=fake)
    assert fake.held == {(4, 0): 0.504}, "held when the call returned"
    assert [c[1:] for c in fake.calls] == [(4, 0, 0.504)], "sent once"


def test_a_page_set_to_the_value_already_held_returns_at_once():
    fake = Lagging(lag=10_000)
    fake.held[(4, 0)] = 0.5
    live.set_live_parameter("clean_send", "gain", 0.5, controller=fake)
    assert [c[1:] for c in fake.calls] == [(4, 0, 0.5)], "sent once, and not waited for"


def _float32(x: float) -> float:
    return struct.unpack("f", struct.pack("f", x))[0]


class Ranged(Lagging):
    """A parameter whose domain is [`low`, `high`], held as Sushi holds one:
    the normalised value sent becomes the float32 domain value nearest it,
    and a read gives that back normalised, in float32 (#359's review)."""

    def __init__(self, low, high, **kw):
        super().__init__(**kw)
        self.low, self.high = low, high

    def get_parameter_info(self, pid, param_id):
        return SimpleNamespace(min_domain_value=self.low, max_domain_value=self.high)

    def round_trip(self, value):
        low, width = _float32(self.low), _float32(self.high - self.low)
        domain = _float32(low + _float32(_float32(value) * width))
        return _float32(_float32(domain - low) / width)

    def set_parameter_value(self, pid, param_id, value):
        return super().set_parameter_value(pid, param_id, self.round_trip(value))


def test_a_value_that_is_the_one_held_after_sushis_round_trip_is_held_at_once():
    """#359's review: on a domain far from zero for its width ([990, 1000]),
    0.37 worked out outside Sushi is held as 0.3700012, 1.2e-6 away, which
    `UNCHANGED` alone took for a change not yet held: never seen to change,
    sent twice, the route's 502. The margin is the domain's float32 step,
    so the call returns at once, having sent it once."""
    fake = Ranged(990.0, 1000.0, lag=10_000)
    fake.held[(4, 0)] = fake.round_trip(0.37)
    assert abs(fake.held[(4, 0)] - 0.37) > live.UNCHANGED, "the case: farther apart than UNCHANGED"
    live.set_live_parameter("clean_send", "gain", 0.37, controller=fake)
    assert [c[1:] for c in fake.calls] == [(4, 0, fake.round_trip(0.37))], "sent once, and not waited for"


def test_a_set_sushi_holds_just_past_the_margin_is_held(monkeypatch):
    """#359's second review: asked just past the margin from the value held
    before, a set Sushi then held could read back within the margin of that
    value, after its own float32 round trip, and was taken for one not yet
    held: sent twice, `LiveError`, 105 of 200 in the reviewer's probe. The
    reading and the value from before are both Sushi's, so the set is held
    once they differ at all (`UNCHANGED`)."""
    monkeypatch.setattr(live, "HELD_TIMEOUT", 0.02)
    margin = live._unchanged_margin(Ranged(990.0, 1000.0), 4, 0)
    for k in range(200):
        fake = Ranged(990.0, 1000.0, lag=2)
        fake.held[(4, 0)] = before = fake.round_trip(0.3 + k * 0.0031)
        asked = before + margin * 1.02
        live.set_live_parameter("clean_send", "gain", asked, controller=fake)
        assert fake.held == {(4, 0): fake.round_trip(asked)}, k
        assert len(fake.calls) == 1, f"sent once: {k}"


@pytest.mark.parametrize("low, high", [(990.0, 1000.0), (0.0, 1.0), (0.0, 1000.0)])
def test_a_change_on_a_ranged_parameter_still_waits_until_sushi_holds_it(low, high):
    """The margin is a few float32 steps, never a change a page makes: a
    set still returns only once Sushi holds it, on an offset domain as on
    [0, 1], and 0.5 to 0.504 there as before."""
    for start, value in ((0.37, 0.5), (0.5, 0.504)):
        fake = Ranged(low, high, lag=4)
        fake.held[(4, 0)] = fake.round_trip(start)
        live.set_live_parameter("clean_send", "gain", value, controller=fake)
        assert fake.held == {(4, 0): fake.round_trip(value)}, "held when the call returned"
        assert len(fake.calls) == 1, "sent once"


def test_the_margin_is_unchanged_on_a_domain_near_zero_and_grows_far_from_it():
    for low, high in ((0.0, 1.0), (-1.0, 1.0), (0.0, 1000.0), (0.016, 63.0), (-60.0, 12.0)):
        assert live._unchanged_margin(Ranged(low, high), 4, 0) == live.UNCHANGED, (low, high)
    far = live._unchanged_margin(Ranged(990.0, 1000.0), 4, 0)
    assert 6e-6 < far < 1e-4, far
    assert live._unchanged_margin(Ranged(1000.0, 990.0), 4, 0) == far, "a domain written high to low"
    # The step of the far end: 1030 is in [1024, 2048), a float32 step of
    # 2**-13, where 1000's is 2**-14.
    assert live._unchanged_margin(Ranged(1000.0, 1030.0), 4, 0) == live.ROUNDING_STEPS * 2.0 ** -13 / 30
    assert live._unchanged_margin(Ranged(-1030.0, -1000.0), 4, 0) == live.ROUNDING_STEPS * 2.0 ** -13 / 30
    assert live._unchanged_margin(Lagging(), 4, 0) == live.UNCHANGED, "no domain to read"
    assert live._unchanged_margin(Ranged(5.0, 5.0), 4, 0) == live.UNCHANGED, "an empty domain"


def test_the_value_from_before_is_read_before_the_set_is_sent():
    """Read after the set, a reading could already be the value set and be
    taken for the value from before."""
    class Ordered(Lagging):
        def get_parameter_value(self, pid, param_id):
            self.calls.append(("get_parameter_value", pid, param_id))
            return super().get_parameter_value(pid, param_id)

    fake = Ordered(lag=1)
    live.set_live_parameter("clean_send", "gain", 0.25, controller=fake)
    assert fake.calls[0] == ("get_parameter_value", 4, 0)
    assert fake.calls[1] == ("set_parameter_value", 4, 0, 0.25)


def test_a_page_set_that_cannot_be_read_back_is_not_taken_for_held(monkeypatch):
    """A reading that fails says nothing either way (`_read_back`): it is not
    a held value, so the call does not return as if the set were held."""
    monkeypatch.setattr(live, "HELD_TIMEOUT", 0.02)

    class Unreadable(Lagging):
        def get_parameter_value(self, pid, param_id):
            raise RuntimeError("gone")

    fake = Unreadable()
    with pytest.raises(live.LiveError, match="Sushi does not hold clean_send/gain at 0.25"):
        live.set_live_parameter("clean_send", "gain", 0.25, controller=fake)


# --------------------------------------------------------------------------- #
# A bypass is done when Sushi holds it, as a parameter's set is
# --------------------------------------------------------------------------- #

class LaggingBypass(Lagging):
    """A Sushi whose bypass, answered at once, holds only some reads later, as
    a channel's send's did on a real Sushi 1.3.0; and the bypasses `dropped`
    counts, by processor id, never held at all. Not bypassed to begin with."""

    def __init__(self, lag=3, dropped=None):
        super().__init__(lag, dropped)
        self.bypassed: dict = {}

    def set_processor_bypass_state(self, pid, state):
        self.calls.append(("set_processor_bypass_state", pid, state))
        if self.dropped.get(pid):
            self.dropped[pid] -= 1
            return None
        self.queued[("bypass", pid)] = [state, self.lag]
        return None

    def get_processor_bypass_state(self, pid):
        self.reads += 1
        waiting = self.queued.get(("bypass", pid))
        if waiting is not None:
            waiting[1] -= 1
            if waiting[1] <= 0:
                self.bypassed[pid] = self.queued.pop(("bypass", pid))[0]
        return self.bypassed.get(pid, False)


@pytest.mark.parametrize("state", [True, False])
def test_a_bypass_returns_only_once_sushi_holds_it(state):
    fake = LaggingBypass(lag=4)
    fake.bypassed[4] = not state
    live.set_live_bypass("clean_send", state, controller=fake)
    assert fake.bypassed[4] is state, "held when the call returned, not some reads later"
    assert fake.calls == [("set_processor_bypass_state", 4, state)], "sent once"


def test_a_bypass_already_held_is_sent_once_and_not_waited_for():
    fake = LaggingBypass(lag=10_000)
    live.set_live_bypass("clean_send", False, controller=fake)
    assert fake.calls == [("set_processor_bypass_state", 4, False)]


def test_a_bypass_sushi_did_not_take_is_sent_again(monkeypatch):
    monkeypatch.setattr(live, "HELD_TIMEOUT", 0.02)
    fake = LaggingBypass(lag=2, dropped={4: 1})
    live.set_live_bypass("clean_send", True, controller=fake)
    assert fake.bypassed[4] is True
    assert fake.calls == [("set_processor_bypass_state", 4, True)] * 2


def test_a_bypass_sushi_never_holds_is_an_error_naming_it(monkeypatch):
    monkeypatch.setattr(live, "HELD_TIMEOUT", 0.02)
    fake = LaggingBypass(dropped={5: 2})
    with pytest.raises(live.LiveError, match="Sushi does not hold lead_send bypassed: set twice"):
        live.set_live_bypass("lead_send", True, controller=fake)
    assert fake.calls == [("set_processor_bypass_state", 5, True)] * 2, "sent twice, no more"
    fake = LaggingBypass(dropped={5: 2})
    fake.bypassed[5] = True
    with pytest.raises(live.LiveError, match="Sushi does not hold lead_send not bypassed"):
        live.set_live_bypass("lead_send", False, controller=fake)


def test_a_bypass_that_cannot_be_read_back_is_not_taken_for_held(monkeypatch):
    monkeypatch.setattr(live, "HELD_TIMEOUT", 0.02)

    class Unreadable(LaggingBypass):
        def get_processor_bypass_state(self, pid):
            raise RuntimeError("gone")

    with pytest.raises(live.LiveError, match="Sushi does not hold clean_send bypassed"):
        live.set_live_bypass("clean_send", True, controller=Unreadable())


@pytest.mark.parametrize("call", [
    lambda fake: live.set_live_parameter("clean_send", "gain", 0.25, controller=fake),
    lambda fake: live.set_live_bypass("clean_send", True, controller=fake),
])
def test_a_change_sushi_does_not_hold_says_it_may_yet_be_applied(monkeypatch, call):
    """#358's review: the set may land after the error, unlogged, so the
    error (which the page shows) does not say it was not made."""
    monkeypatch.setattr(live, "HELD_TIMEOUT", 0.02)
    with pytest.raises(live.LiveNotHeld, match=r"so it may or may not be applied yet: read /live$"):
        call(LaggingBypass(dropped={4: 4}))
