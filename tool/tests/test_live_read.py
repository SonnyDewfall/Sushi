"""The targeted reads behind the agent's live routes, against a stand-in
controller: that each costs what the request names, whatever the size of the
rig, and says what the decisions need. That a real Sushi answers the calls this
makes is not shown here (read from elkpy 1.3.0, not run)."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from sushi_rig import live

PARAMS_PER_PROCESSOR = 60


class _Controller:
    """Two tracks of three processors each, every processor with many parameters;
    records each call so a test can say what was *not* asked."""

    def __init__(self):
        self.calls = []
        self.closed = False
        self.audio_graph = self
        self.parameters = self
        self.tracks = {"main": ["comp", "drive", "reverb"], "aux": ["delay", "eq", "gate"]}
        self.next_id = 1
        self.ids = {}
        for track, chain in self.tracks.items():
            self.ids[track] = self._new()
            for name in chain:
                self.ids[name] = self._new()
        self.bypass = {"comp": False, "drive": True}

    def _new(self):
        self.next_id += 1
        return self.next_id

    def get_all_tracks(self):
        self.calls.append("get_all_tracks")
        return [SimpleNamespace(id=self.ids[t], name=t) for t in self.tracks]

    def get_track_processors(self, tid):
        self.calls.append("get_track_processors")
        track = next(t for t in self.tracks if self.ids[t] == tid)
        return [SimpleNamespace(id=self.ids[n], name=n) for n in self.tracks[track]]

    def get_processor_parameters(self, pid):
        self.calls.append(("get_processor_parameters", pid))
        return [SimpleNamespace(id=i, name=f"p{i}", automatable=i != 1)
                for i in range(PARAMS_PER_PROCESSOR)]

    def get_parameter_value(self, pid, param_id):
        self.calls.append(("get_parameter_value", pid, param_id))
        return 0.25

    def get_processor_bypass_state(self, pid):
        self.calls.append(("get_processor_bypass_state", pid))
        name = next(n for n, i in self.ids.items() if i == pid)
        if name not in self.bypass:
            raise RuntimeError("no state")
        return self.bypass[name]

    def close(self):
        self.closed = True


def _parameter_calls(controller, since=0):
    return [c for c in controller.calls[since:] if isinstance(c, tuple)]


@pytest.fixture
def controller(monkeypatch):
    fake = _Controller()
    monkeypatch.setattr(live, "_controller", lambda address: fake)
    return fake


def test_the_chains_are_the_tracks_and_nothing_else(controller):
    chains, ids = live._walk_chains(controller)
    assert chains == {"main": ["comp", "drive", "reverb"], "aux": ["delay", "eq", "gate"]}
    assert ids == controller.ids, "tracks and processors, by name"
    assert controller.calls == ["get_all_tracks", "get_track_processors", "get_track_processors"]


def test_a_controller_the_caller_passes_is_used_and_left_open(controller, monkeypatch):
    """Finding 3: the agent reads what a request names and sets it on one
    connection, so these must not build (or close) one of their own."""
    monkeypatch.setattr(live, "_controller", lambda address: pytest.fail("built a second connection"))
    assert live.read_live_parameter("drive", "p7", controller=controller)["value"] == 0.25
    assert live.read_live_bypass("drive", controller=controller)["bypassed"] is True
    assert not controller.closed, "it is the caller's to close"


def test_without_one_each_read_builds_and_closes_its_own(controller):
    live.read_live_bypass("drive")
    assert controller.closed


def test_one_parameter_costs_one_listing_and_one_value_not_the_rigs_parameters(controller):
    reading = live.read_live_parameter("drive", "p7")
    assert reading["value"] == 0.25
    assert reading["chains"]["main"] == ["comp", "drive", "reverb"]
    assert set(reading["parameters"]) == {f"p{i}" for i in range(PARAMS_PER_PROCESSOR)}
    assert reading["parameters"]["p1"] == {"automatable": False}
    assert _parameter_calls(controller) == [
        ("get_processor_parameters", controller.ids["drive"]),
        ("get_parameter_value", controller.ids["drive"], 7),
    ]
    assert controller.closed


def test_one_parameter_says_each_processors_id_and_each_parameters_range_for_nothing_more(controller, monkeypatch):
    """What the agent holds a profile's limit with (#178): Sushi's own range,
    which it normalises over, and the walk's ids, which key which plugin a
    processor is. No call beyond the two above."""
    ranged = [SimpleNamespace(id=7, name="p7", automatable=True, min_domain_value=0.0, max_domain_value=4.0),
              SimpleNamespace(id=1, name="p1", automatable=False)]
    monkeypatch.setattr(controller, "get_processor_parameters",
                        lambda pid: controller.calls.append(("get_processor_parameters", pid)) or ranged)
    reading = live.read_live_parameter("drive", "p7")
    assert reading["ids"] == controller.ids
    assert reading["parameters"] == {"p7": {"automatable": True, "min": 0.0, "max": 4.0},
                                     "p1": {"automatable": False}}, "no range where Sushi gives none"
    assert _parameter_calls(controller) == [
        ("get_processor_parameters", controller.ids["drive"]),
        ("get_parameter_value", controller.ids["drive"], 7),
    ]


def test_a_track_has_parameters_to_set_too(controller):
    assert live.read_live_parameter("main", "p3")["value"] == 0.25


def test_a_parameter_that_is_read_only_or_absent_is_not_read(controller):
    assert live.read_live_parameter("drive", "p1")["value"] is None, "a meter: not automatable"
    assert live.read_live_parameter("drive", "nope")["value"] is None
    assert not any(c[0] == "get_parameter_value" for c in _parameter_calls(controller))


def test_an_unknown_processor_reads_no_parameters_at_all(controller):
    reading = live.read_live_parameter("nope", "p3")
    assert reading["parameters"] is None and reading["value"] is None
    assert _parameter_calls(controller) == []


def test_a_bypass_read_is_the_chains_and_the_one_state(controller):
    reading = live.read_live_bypass("drive")
    assert reading == {"chains": {"main": ["comp", "drive", "reverb"], "aux": ["delay", "eq", "gate"]},
                       "bypassed": True}
    assert _parameter_calls(controller) == [("get_processor_bypass_state", controller.ids["drive"])]
    assert controller.closed


def test_a_bypass_state_sushi_would_not_give_is_none_and_a_track_is_not_asked(controller):
    assert live.read_live_bypass("reverb")["bypassed"] is None
    assert live.read_live_bypass("nope")["bypassed"] is None
    before = len(controller.calls)
    assert live.read_live_bypass("main")["bypassed"] is None
    assert _parameter_calls(controller, before) == []


def test_the_rig_is_read_on_one_connection(monkeypatch):
    """/live used to open one connection for `capture` and another for the
    parameter info."""
    opened = []
    fake = _Controller()
    fake.parameters = SimpleNamespace(
        get_processor_parameters=lambda pid: [SimpleNamespace(id=0, name="g", automatable=True)],
        get_parameter_value=lambda pid, param: 0.5,
        get_processor_properties=lambda pid: [],
        get_track_properties=lambda pid: [],
    )
    fake.audio_graph = SimpleNamespace(
        get_all_tracks=fake.get_all_tracks,
        get_track_processors=fake.get_track_processors,
        get_processor_bypass_state=lambda pid: False,
        get_processor_info=lambda pid: SimpleNamespace(program_count=0),
    )
    fake.programs = SimpleNamespace(get_processor_current_program=lambda pid: 0)
    monkeypatch.setattr(live, "_controller", lambda address: opened.append(address) or fake)
    rig = live.read_rig("somewhere:1")
    assert len(opened) == 1
    assert set(rig) == {"processors", "tracks", "parameter_info"}
    assert rig["parameter_info"]["drive"]["g"]["value"] == 0.5
    assert rig["processors"]["drive"]["parameters"] == {"g": 0.5}
    assert fake.closed


def test_a_caller_that_passes_a_connection_keeps_it_open():
    fake = _Controller()
    fake.parameters = SimpleNamespace(
        get_processor_parameters=lambda pid: [], get_parameter_value=lambda *a: 0.0)
    live.get_live_parameter_info(controller=fake)
    assert fake.closed is False


# --------------------------------------------------------------------------- #
# Whether Sushi answers at all (the rig review's B2c)
# --------------------------------------------------------------------------- #

def test_a_sushi_that_takes_the_connection_and_never_answers_is_said_within_the_deadline():
    """A stopped or hung Sushi still has its port open: the kernel takes
    the connection, nothing answers. elkpy's calls take no deadline;
    `answers` asks with one and says so in about that time. Stood in for
    by a socket that listens and never accepts: no Sushi, real gRPC."""
    import socket
    import time

    pytest.importorskip("grpc")
    pytest.importorskip("elkpy")
    with socket.socket() as silent:
        silent.bind(("127.0.0.1", 0))
        silent.listen(1)
        address = f"127.0.0.1:{silent.getsockname()[1]}"
        started = time.monotonic()
        with pytest.raises(live.SushiNotAnswering, match="gave no answer within 0.3s"):
            live.answers(address, deadline=0.3)
        assert time.monotonic() - started < 2.0


def test_no_sushi_at_all_is_not_the_probes_to_say():
    """A port nobody listens on is refused at once: `answers` returns, and
    the connect after it says the rig's Sushi is not reachable, as before."""
    import socket

    pytest.importorskip("grpc")
    pytest.importorskip("elkpy")
    with socket.socket() as taken:
        taken.bind(("127.0.0.1", 0))
        port = taken.getsockname()[1]
    assert live.answers(f"127.0.0.1:{port}", deadline=1.0) is None


class _GrpcSushi:
    """A gRPC server answering Sushi's `GetSushiVersion` under its name on
    the wire, as Sushi does: real gRPC, no elkpy, no Sushi. `hold` keeps
    each call unanswered until it is set (or 5 s pass), so a server that
    took the call and gives no answer can be stood for too. Records the
    request bytes it was sent."""

    def __init__(self, *, hold: bool = False):
        import threading
        from concurrent import futures

        grpc = pytest.importorskip("grpc")
        self.asked: list[bytes] = []
        self.release = threading.Event()
        if not hold:
            self.release.set()

        def version(request, context):
            self.asked.append(request)
            self.release.wait(5.0)
            return b"\x0a\x051.3.0"  # GenericStringValue {value: "1.3.0"}

        handler = grpc.method_handlers_generic_handler("sushi_rpc.SystemController", {
            "GetSushiVersion": grpc.unary_unary_rpc_method_handler(
                version, request_deserializer=lambda raw: raw, response_serializer=lambda raw: raw),
        })
        self.server = grpc.server(futures.ThreadPoolExecutor(max_workers=2), handlers=(handler,))
        self.address = f"127.0.0.1:{self.server.add_insecure_port('127.0.0.1:0')}"
        self.server.start()

    def stop(self):
        self.release.set()
        self.server.stop(0).wait(5)


def test_a_sushi_that_answers_its_version_is_asked_once_and_the_probe_returns():
    """Against a real gRPC server under Sushi's names, with whatever elkpy
    is installed: the probe reached into elkpy 1.3.0's own stub-making
    (`grpc_gen`, `sushicontroller.sushi_proto`), which 1.4.0, the rig
    container's, does not have, and every probe there failed with an
    AttributeError, a 502 to `GET /live`. The stand-ins in the agent's tests
    hid it; this makes the call for real."""
    pytest.importorskip("elkpy")
    sushi = _GrpcSushi()
    try:
        assert live.answers(sushi.address, deadline=2.0) is None
        assert sushi.asked == [b""], "one GetSushiVersion, with an empty GenericVoidValue"
    finally:
        sushi.stop()


def test_a_sushi_that_takes_the_call_and_never_answers_it_is_said_within_the_deadline():
    """The same server, holding the call: gRPC took it, no answer came. The
    listener above never accepts at all; this one is the hung Sushi a step
    further on, past the connection, with the request read."""
    import time

    pytest.importorskip("elkpy")
    sushi = _GrpcSushi(hold=True)
    try:
        started = time.monotonic()
        with pytest.raises(live.SushiNotAnswering, match="gave no answer within 0.3s"):
            live.answers(sushi.address, deadline=0.3)
        assert time.monotonic() - started < 2.0
        assert sushi.asked == [b""], "the call was made, and only once"
    finally:
        sushi.stop()


def test_the_probe_without_elkpy_says_so_as_the_connect_would(monkeypatch):
    """gRPC alone makes the call, but elkpy is still what the rig needs to
    be read at all: without it the probe says `ElkpyMissing` (the agent's
    500) before asking anything, as it did when it took elkpy's stubs, and
    not 504 for a Sushi that may be fine."""
    import sys

    pytest.importorskip("grpc")
    sushi = _GrpcSushi(hold=True)
    monkeypatch.setitem(sys.modules, "elkpy", None)
    try:
        with pytest.raises(live.ElkpyMissing, match="pip install elkpy"):
            live.answers(sushi.address, deadline=0.3)
        assert sushi.asked == []
    finally:
        sushi.stop()


def test_the_probes_call_is_the_one_elkpys_own_proto_declares():
    """The probe names its call itself (`live.GET_SUSHI_VERSION`); this
    holds that name to the proto of the elkpy installed, so a Sushi API that
    renamed it is caught here, and not as a probe that is always refused
    (UNIMPLEMENTED, which `answers` takes for an answer). The request is
    sent as no bytes, which only a message with no fields allows."""
    import re
    from pathlib import Path

    elkpy = pytest.importorskip("elkpy")
    proto = (Path(elkpy.__file__).parent / "rpc" / "sushi_rpc.proto").read_text()
    package = re.search(r"^package\s+([\w.]+)\s*;", proto, re.M).group(1)
    service = re.search(r"service\s+SystemController\s*\{(.*?)\n\}", proto, re.S).group(1)
    assert re.search(r"rpc\s+GetSushiVersion\s*\(\s*GenericVoidValue\s*\)", service)
    assert live.GET_SUSHI_VERSION == f"/{package}.SystemController/GetSushiVersion"
    assert re.search(r"message\s+GenericVoidValue\s*\{\s*\}", proto)


def test_the_probe_is_a_short_deadline_beside_the_agents_long_one():
    from sushi_rig.agent import LIVE_TIMEOUT

    assert live.ANSWER_DEADLINE == 2.0 and live.ANSWER_DEADLINE < LIVE_TIMEOUT


class _WholeController(_Controller):
    """`_Controller` with what a whole read of the rig asks besides:
    properties, a processor's info and its program."""

    def __init__(self):
        super().__init__()
        self.programs = self

    def get_track_properties(self, pid):
        self.calls.append(("get_track_properties", pid))
        return []

    def get_processor_properties(self, pid):
        self.calls.append(("get_processor_properties", pid))
        return []

    def get_processor_info(self, pid):
        return SimpleNamespace(program_count=0)


def test_a_whole_read_asks_sushi_each_answer_once_and_reads_as_the_two_reads_did():
    """GET /live, once a second for every open page: `capture` and the
    parameter info walk the same rig, and the second walk asked every
    question again (about half the agent's CPU under a page's poll)."""
    whole = _WholeController()
    rig = live.read_rig(controller=whole)
    assert whole.calls.count("get_all_tracks") == 1
    assert whole.calls.count("get_track_processors") == 2, "one per track"
    lists = [c for c in whole.calls if c[0] == "get_processor_parameters"]
    assert len(lists) == len(set(lists)) == 8, "each track and processor's list, once"
    values = [c for c in whole.calls if c[0] == "get_parameter_value"]
    assert len(values) == len(set(values)) == 8 * PARAMS_PER_PROCESSOR, \
        "each value once, the read-only one too (the info reports it)"
    apart = _WholeController()
    assert rig == {**live.capture(controller=apart), "parameter_info": live.get_live_parameter_info(controller=apart)}


def test_each_whole_read_asks_sushi_again():
    """What one read kept is for that read only: the next GET /live, on the
    same connection, asks every answer again and sees what changed since."""
    whole = _WholeController()
    first = live.read_rig(controller=whole)
    asked = len(whole.calls)
    whole.get_parameter_value = lambda pid, param_id: whole.calls.append(
        ("get_parameter_value", pid, param_id)) or 0.75
    second = live.read_rig(controller=whole)
    assert len(whole.calls) == 2 * asked, "every answer asked again"
    assert first != second and 0.75 in [v for p in second["processors"].values()
                                         for v in (p.get("parameters") or {}).values()]
