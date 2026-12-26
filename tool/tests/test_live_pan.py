"""A channel panned live (#141): `live.add_live_right_send` against a
stand-in elkpy controller that carries each command out at once and reads
back what it holds. What Sushi 1.3.0 itself does with it was run once in
dummy mode (the docstring's note); this holds the order, the values and the
putting back when a step fails."""

from __future__ import annotations

import sys
from types import SimpleNamespace

import pytest

from sushi_rig import live, rigfile

TRACK, LEFT, RIGHT = "gtr", "gtr_send", "gtr_send_r"
PARAMETERS = ("gain", "channel_count", "start_channel", "dest_channel")


class _Done:
    """A response whose notice has come."""
    error = False

    def is_set(self):
        return True


class _Rig:
    """One track, `gtr`, of a plugin and its send; a send created on it gets
    the send's four parameters at Sushi's defaults and its property. Every
    command is recorded, in order, by name. `fail` names commands (each with
    the processor it is on) that raise, each the first time it is sent."""

    def __init__(self, fail=(), muted=False):
        self.audio_graph = self.parameters = self
        self.names = {1: TRACK, 2: "comp", 3: LEFT}
        self.chain = [2, 3]
        self.values = {(3, p): v for p, v in zip(PARAMETERS, (0.8125, 1.0, 0.0, 0.0))}
        self.bypassed = {2: False, 3: muted}
        self.props = {3: rigfile.RETURN}
        self.fail = set(fail)
        self.done = []

    def _id(self, name):
        return {v: k for k, v in self.names.items()}[name]

    def _command(self, what, pid, change):
        self.done.append((what, self.names.get(pid)))
        if (what, self.names.get(pid)) in self.fail:
            self.fail.discard((what, self.names.get(pid)))
            raise RuntimeError(f"Sushi refused {what} on {self.names.get(pid)}")
        change()
        return _Done()

    # reads
    def get_track_id(self, name):
        return self._id(name)

    def get_processor_id(self, name):
        return self._id(name)

    def get_parameter_id(self, pid, name):
        return PARAMETERS.index(name)

    def get_parameter_info(self, pid, param):
        return SimpleNamespace(min_domain_value=0.0, max_domain_value=1.0)

    def get_parameter_value(self, pid, param):
        return self.values[(pid, PARAMETERS[param])]

    def get_processor_bypass_state(self, pid):
        return self.bypassed[pid]

    def get_track_processors(self, tid):
        return [SimpleNamespace(id=p, name=self.names[p]) for p in self.chain]

    def get_processor_properties(self, pid):
        return [SimpleNamespace(id=0, name="destination_name")] if pid in self.props else []

    def get_property_value(self, pid, prop):
        return self.props[pid]

    # commands
    def create_processor_on_track(self, name, uid, path, processor_type, track_id, before_processor, add_to_back):
        def create():
            assert (uid, add_to_back) == (rigfile.SEND_UID, True)
            self.names[4] = name
            self.chain.append(4)
            self.values.update({(4, p): v for p, v in zip(PARAMETERS, (0.8333, 1.0, 0.0, 0.0))})
            self.bypassed[4] = False
            self.props[4] = ""
        return self._command("create", None, create)

    def delete_processor_from_track(self, pid, tid):
        return self._command("delete", pid, lambda: self.chain.remove(pid))

    def set_parameter_value(self, pid, param, value):
        def put():
            self.values[(pid, PARAMETERS[param])] = value
        self.done.append(("set " + PARAMETERS[param], self.names[pid]))
        if ("set " + PARAMETERS[param], self.names[pid]) in self.fail:
            self.fail.discard(("set " + PARAMETERS[param], self.names[pid]))
            raise RuntimeError(f"Sushi refused {PARAMETERS[param]} on {self.names[pid]}")
        put()
        return _Done()

    def set_processor_bypass_state(self, pid, state):
        return self._command("bypass", pid, lambda: self.bypassed.__setitem__(pid, state))

    def set_property_value(self, pid, prop, value):
        return self._command("destination", pid, lambda: self.props.__setitem__(pid, value))

    def track(self):
        return [self.names[p] for p in self.chain]

    def value(self, name, parameter):
        return self.values[(self._id(name), parameter)]


@pytest.fixture(autouse=True)
def info_types(monkeypatch):
    """What `add_live_right_send` imports from elkpy, so it runs where elkpy
    is not installed (the fast job)."""
    stand_in = SimpleNamespace(PluginType=SimpleNamespace(INTERNAL=1, VST2X=2, VST3X=3, LV2=4))
    monkeypatch.setitem(sys.modules, "elkpy", SimpleNamespace(sushi_info_types=stand_in))
    monkeypatch.setitem(sys.modules, "elkpy.sushi_info_types", stand_in)
    monkeypatch.setattr(live, "CONFIRM_TIMEOUT", 0.5)


def test_the_right_send_goes_on_at_the_back_one_channel_wide_and_then_the_left_is_narrowed():
    rig = _Rig()
    live.add_live_right_send(TRACK, 0.7, 0.6, False, controller=rig)
    assert rig.track() == ["comp", LEFT, RIGHT]
    assert {p: rig.value(RIGHT, p) for p in PARAMETERS} == {
        "gain": 0.6, "channel_count": 1 / 16, "start_channel": 1 / 16, "dest_channel": 1 / 16}
    assert rig.props[4] == rigfile.RETURN and rig.bypassed[4] is False
    assert (rig.value(LEFT, "gain"), rig.value(LEFT, "channel_count")) == (0.7, 1 / 16)
    assert (rig.value(LEFT, "start_channel"), rig.value(LEFT, "dest_channel")) == (0.0, 0.0)
    order = [step for step in rig.done if step[0] != "bypass"]
    assert order.index(("create", None)) < order.index(("destination", RIGHT)) \
        < order.index(("set channel_count", LEFT)) < order.index(("set gain", LEFT)), \
        "the right side is whole before the left stops carrying it"


def test_a_grouped_channels_right_send_goes_to_its_groups_return():
    """In a rig with recording groups (#400) a channel's left send reaches
    its group's return, not the master's: the right side goes where the left
    does, or the right half of the channel would skip its group's stem."""
    rig = _Rig()
    rig.props[3] = rigfile.group_return("a")
    live.add_live_right_send(TRACK, 0.7, 0.6, False, controller=rig)
    assert rig.props[4] == "group_a_return"


@pytest.mark.parametrize("destination", ["", None])
def test_a_left_send_with_no_destination_to_read_is_refused_before_anything_is_added(destination):
    """#416's review (L4): where the left send's destination cannot be read,
    the right side used to go to the master's return, past a grouped
    channel's group. It is refused now, before the add, the channel as it was."""
    rig = _Rig()
    rig.props[3] = destination
    with pytest.raises(live.LiveError, match="no destination to read.*as it was, centred"):
        live.add_live_right_send(TRACK, 0.7, 0.6, False, controller=rig)
    assert rig.track() == ["comp", LEFT] and rig.done == [], "nothing was sent to Sushi"
    assert rig.value(LEFT, "channel_count") == 1.0


def test_a_left_send_without_the_property_is_refused_too():
    rig = _Rig()
    del rig.props[3]
    with pytest.raises(live.LiveError, match="no destination to read"):
        live.add_live_right_send(TRACK, 0.7, 0.6, False, controller=rig)
    assert rig.track() == ["comp", LEFT] and rig.done == []


def test_a_muted_channels_right_send_is_bypassed_before_it_is_heard():
    rig = _Rig(muted=True)
    live.add_live_right_send(TRACK, 0.7, 0.6, True, controller=rig)
    assert rig.bypassed[4] is True
    assert rig.done.index(("bypass", RIGHT)) < rig.done.index(("set gain", RIGHT))


@pytest.mark.parametrize("fail", [("destination", RIGHT), ("set gain", RIGHT), ("set channel_count", LEFT),
                                  ("set gain", LEFT)])
def test_a_step_that_fails_takes_the_right_send_off_and_puts_the_left_back(fail):
    rig = _Rig(fail=[fail])
    with pytest.raises(RuntimeError, match="Sushi refused"):
        live.add_live_right_send(TRACK, 0.7, 0.6, False, controller=rig)
    assert rig.track() == ["comp", LEFT], "one send carrying both sides, as before"
    assert rig.value(LEFT, "channel_count") == 1.0


def test_a_failure_whose_putting_back_fails_too_says_both():
    rig = _Rig(fail=[("destination", RIGHT), ("delete", RIGHT)])
    with pytest.raises(live.LiveError, match="(?s)refused destination.*refused delete.*heard twice"):
        live.add_live_right_send(TRACK, 0.7, 0.6, False, controller=rig)


def test_an_add_sushi_refuses_leaves_the_channel_as_it_was():
    rig = _Rig(fail=[("create", None)])
    with pytest.raises(RuntimeError):
        live.add_live_right_send(TRACK, 0.7, 0.6, False, controller=rig)
    assert rig.track() == ["comp", LEFT] and rig.value(LEFT, "channel_count") == 1.0
    assert [s for s in rig.done if s[0].startswith("set")] == []


def test_a_right_send_is_the_compilers_as_the_send_is():
    assert live.is_send(TRACK, RIGHT) and live.protected_processor(TRACK, RIGHT)
    assert not live.is_send(TRACK, "other_send_r") and not live.is_send(TRACK, "gtr_send_rx")


class _Pending:
    """A response whose notice never comes."""
    error = False

    def is_set(self):
        return False


class _SlowRig(_Rig):
    """A create Sushi does not confirm, whose reading cannot tell (the
    track's processors cannot be read) until `lands` reads, after which it
    is on the track."""

    def __init__(self, lands=None, **kwargs):
        super().__init__(**kwargs)
        self.reads, self.lands, self.created = 0, lands, False

    def create_processor_on_track(self, name, uid, path, processor_type, track_id, before_processor, add_to_back):
        self.done.append(("create", None))
        self.created = name
        return _Pending()

    def get_track_processors(self, tid):
        self.reads += 1
        if self.lands is None or self.reads < self.lands:
            raise RuntimeError("Sushi would not list the track")
        if self.created and 4 not in self.chain:
            self.names[4] = self.created
            self.chain.append(4)
        return super().get_track_processors(tid)


@pytest.fixture
def quick(monkeypatch):
    monkeypatch.setattr(live, "CONFIRM_TIMEOUT", 0.1)


def test_a_create_not_confirmed_that_a_reading_cannot_rule_out_is_doubled_not_as_before(quick):
    # L8: it may yet land beside a left send carrying both sides.
    rig = _SlowRig()
    with pytest.raises(live.LiveDoubled, match="heard twice on the right"):
        live.add_live_right_send(TRACK, 0.7, 0.6, False, controller=rig)
    assert rig.value(LEFT, "channel_count") == 1.0, "the left still carries both sides"


def test_a_create_not_confirmed_found_on_the_track_is_taken_off_again(quick, monkeypatch):
    rig = _SlowRig()
    waited = live._wait

    def wait(*args, **kwargs):
        try:
            return waited(*args, **kwargs)
        finally:
            rig.lands = rig.reads + 1  # it lands after the wait: the next look sees it

    monkeypatch.setattr(live, "_wait", wait)
    with pytest.raises(live.LiveError, match="taken off again") as caught:
        live.add_live_right_send(TRACK, 0.7, 0.6, False, controller=rig)
    assert not isinstance(caught.value, live.LiveUncertain), "as it was: certain"
    assert ("delete", RIGHT) in rig.done and rig.track() == ["comp", LEFT]


def test_a_create_not_confirmed_then_read_as_not_on_the_track_is_not_applied(quick, monkeypatch):
    # #368's delta review: a look that reads the track without it is "not
    # applied", as `_wait` takes such a reading at its deadline, not doubled:
    # the agent's dip then puts the master back.
    rig = _SlowRig()
    waited = live._wait

    def wait(*args, **kwargs):
        try:
            return waited(*args, **kwargs)
        finally:
            rig.created, rig.lands = False, rig.reads + 1  # the next look reads the track, without it

    monkeypatch.setattr(live, "_wait", wait)
    with pytest.raises(live.LiveError, match="was not added") as caught:
        live.add_live_right_send(TRACK, 0.7, 0.6, False, controller=rig)
    assert not isinstance(caught.value, live.LiveUncertain), "as it was: certain, so not LiveDoubled"
    assert ("delete", RIGHT) not in rig.done and rig.track() == ["comp", LEFT]
    assert rig.value(LEFT, "channel_count") == 1.0


def test_a_failure_whose_putting_back_fails_too_is_doubled():
    rig = _Rig(fail=[("destination", RIGHT), ("delete", RIGHT)])
    with pytest.raises(live.LiveDoubled):
        live.add_live_right_send(TRACK, 0.7, 0.6, False, controller=rig)
