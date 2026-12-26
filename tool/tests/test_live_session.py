"""Sushi's session read when its reply cannot be decoded (`live._session_plugins`,
`live.SESSION_OSC_STATE`).

Sushi 1.3.0 run without its OSC frontend (the dummy frontend, as the tests
run it) sends an OSC state with a bool it never set; a byte of 0x80 or more
there makes Python's protobuf refuse the whole reply. Seen on the test Sushi
(test_limits_sushi.py), read from Sushi's source. Here the reply is built by
hand, with the message class elkpy registers, so no Sushi is needed."""

from __future__ import annotations

import contextlib
import io
from pathlib import Path
from types import SimpleNamespace

import pytest

from sushi_rig import live


def _pb():
    """elkpy's message module, got as test_live_confirm.py's `_generated` gets it."""
    pytest.importorskip("elkpy")
    from elkpy import sushicontroller

    rpc = Path(sushicontroller.__file__).parent / "rpc"
    if (rpc / "sushi_rpc_pb2.py").exists():
        from elkpy.rpc import sushi_rpc_pb2

        return sushi_rpc_pb2
    from elkpy import grpc_gen

    with contextlib.redirect_stdout(io.StringIO()):
        return grpc_gen.modules_from_proto(str(rpc / "sushi_rpc.proto"))[0]


ECHO = "http://guitarix.sourceforge.net/plugins/gxechocat#echocat"


def reply(pb, osc: bytes) -> bytes:
    """A SessionState in Sushi's order: the save date, the OSC state's bytes
    as given (field 3, length-delimited), then one track with EchoCat on it,
    so what follows the OSC state must be kept too."""
    head = pb.SessionState(save_date="2026-12-25 14:38").SerializeToString()
    rest = pb.SessionState()
    track = rest.tracks.add(name="board")
    plugin = track.processors.add(name="echo", path=ECHO, uid="")
    plugin.type.type = 4  # LV2
    return head + bytes([(live.SESSION_OSC_STATE << 3) | 2, len(osc)]) + osc + rest.SerializeToString()


# The OSC state Sushi sent here: field 1 (the bool) as 0xf5, a varint that
# does not end inside the message.
SEEN = b"\x08\xf5"


class Refused(Exception):
    """gRPC's error for a reply it could not decode, as elkpy passes it on."""

    def __init__(self, details="Exception deserializing response!", code=None):
        super().__init__(details)
        import grpc

        self._code = code or grpc.StatusCode.INTERNAL
        self._details = details

    def code(self):
        return self._code

    def details(self):
        return self._details


def controller_refusing(exc):
    def get_session():
        raise exc

    return SimpleNamespace(session=SimpleNamespace(get_session=get_session))


def test_the_reply_seen_is_refused_whole_and_decodes_without_its_osc_state():
    pb = _pb()
    raw = reply(pb, SEEN)
    with pytest.raises(Exception, match="corrupt|Error parsing"):
        pb.SessionState.FromString(raw)
    session = pb.SessionState.FromString(live.without_field(raw, live.SESSION_OSC_STATE))
    assert [p.path for t in session.tracks for p in t.processors] == [ECHO]


def test_without_field_takes_out_only_that_field_and_refuses_what_is_not_a_message():
    pb = _pb()
    raw = reply(pb, SEEN)
    kept = live.without_field(raw, live.SESSION_OSC_STATE)
    empty = reply(pb, b"")
    at = empty.index(bytes([(live.SESSION_OSC_STATE << 3) | 2, 0]))
    assert kept == empty[:at] + empty[at + 2:], "the rest byte for byte, the OSC state gone"
    assert live.without_field(kept, live.SESSION_OSC_STATE) == kept
    for broken in (b"\x08", b"\x0a\x05ab", b"\x0f"):  # a varint cut short, a field past the end, wire type 7
        with pytest.raises(ValueError):
            live.without_field(broken, 1)


def test_a_session_sushi_sent_undecodable_is_read_again_without_its_osc_state(monkeypatch):
    pb = _pb()
    asked = []
    monkeypatch.setattr(live, "_raw_session", lambda address: asked.append(address) or reply(pb, SEEN))
    plugins = live._session_plugins(controller_refusing(Refused()), "localhost:51051")
    assert plugins == {"echo": {"track": "board", "uri": ECHO, "uid": None, "type": "lv2"}}
    assert asked == ["localhost:51051"]
    assert live.session_uids(controller_refusing(Refused()), "localhost:51051") == {"echo": None}


@pytest.mark.parametrize("why", ["another code", "other details", "no address", "not grpc's"])
def test_any_other_failure_of_the_session_read_is_raised_as_it_was(monkeypatch, why):
    _pb()  # elkpy, and so grpc, or a skip as for every elkpy test
    import grpc

    monkeypatch.setattr(live, "_raw_session", lambda address: pytest.fail("read again"))
    exc = {
        "another code": Refused(code=grpc.StatusCode.UNAVAILABLE),
        "other details": Refused(details="Socket closed"),
        "no address": Refused(),
        "not grpc's": RuntimeError("Exception deserializing response!"),
    }[why]
    address = None if why == "no address" else "localhost:51051"
    with pytest.raises(type(exc)):
        live._session_plugins(controller_refusing(exc), address)


def test_the_reads_by_address_pass_their_address_down(monkeypatch):
    """Each read that names a Sushi by address hands it to the session read,
    so the read again has somewhere to go."""
    seen = []
    monkeypatch.setattr(live, "_session_plugins", lambda c, address=None: seen.append(address) or {})
    walked = SimpleNamespace()
    monkeypatch.setattr(live, "_walk_chains", lambda c: ({"board": ["echo"]}, {"echo": 1}))
    monkeypatch.setattr(live, "decide_move", lambda *a: None)
    live.read_live_plugins("here:1", walked)
    live.read_live_chains("here:2", walked, uids=True)
    live.read_live_removal("echo", "here:3", walked)
    live.plan_live_move("echo", 1, "here:4", walked, uids=True)
    assert seen == ["here:1", "here:2", "here:3", "here:4"]


CAPTURED = Path(__file__).parent / "fixtures" / "sushi_session" / "save-session-osc-state-d6.bin"


def test_the_reply_a_real_sushi_sent_decodes_to_its_three_tracks(monkeypatch):
    """Captured from Sushi 1.3.0 on `-d` (the fixture's README): its OSC
    state is `08 d6`, and without it the session is the test rig's."""
    pb = _pb()
    raw = CAPTURED.read_bytes()
    assert len(raw) == 3768
    with pytest.raises(Exception, match="corrupt|Error parsing"):
        pb.SessionState.FromString(raw)
    monkeypatch.setattr(live, "_raw_session", lambda address: raw)
    monkeypatch.setattr(live, "_OSC_SAID", set())
    session = live._session_without_osc("here:1")
    assert [t.name for t in session.tracks] == ["board", "tuner", "master"]
    assert [p.name for p in session.tracks[0].processors] == ["echo", "echo_to_stereo", "chorus", "board_send"]
    plugins = live._session_plugins(controller_refusing(Refused()), "here:1")
    assert plugins["echo"]["uri"] == ECHO and plugins["echo"]["track"] == "board"


def test_each_osc_state_dropped_is_said_once_for_each_value(monkeypatch, capsys):
    pb = _pb()
    replies = {"a": reply(pb, SEEN), "b": reply(pb, b"\x08\xd6")}
    monkeypatch.setattr(live, "_OSC_SAID", set())
    for which in ("a", "a", "b", "a", "b"):
        live._session_without_osc("here:1", read=lambda address, which=which: replies[which])
    said = [line for line in capsys.readouterr().err.splitlines() if "OSC state" in line]
    assert len(said) == 2, said
    assert "(08 f5)" in said[0] and "(08 d6)" in said[1]


@pytest.mark.parametrize("why", ["a field past the end", "not a session"])
def test_a_reply_still_undecodable_without_its_osc_state_is_a_live_error(monkeypatch, why):
    pb = _pb()
    good = reply(pb, SEEN)
    raw = {
        "a field past the end": good + b"\x32\x40ab",  # a track said to be 64 bytes, with 2
        "not a session": good + b"\x32\x02\x0a\xff",  # a track whose name is a string cut short
    }[why]
    with pytest.raises(live.LiveError, match="Sushi's session could not be read: its reply cannot be decoded") as caught:
        live._session_without_osc("here:1", read=lambda address: raw)
    assert why != "a field past the end" or "a field past the end" in str(caught.value)


def test_a_controller_of_the_callers_with_no_address_named_is_not_read_again(monkeypatch):
    """`UNNAMED_ADDRESS`: the default address, but not said. A caller with its
    own controller may be on another Sushi than localhost's, so the first
    failure is raised; one that named the address, even the default, or let
    the read connect there itself, gets the read again."""
    pb = _pb()
    asked = []
    monkeypatch.setattr(live, "_raw_session", lambda address: asked.append(address) or reply(pb, SEEN))
    refusing = controller_refusing(Refused())
    with pytest.raises(Refused):
        live.read_live_plugins(controller=refusing)
    monkeypatch.setattr(live, "_walk_chains", lambda c: ({"board": ["echo"]}, {"echo": 1}))
    for read in (lambda: live.read_live_chains(controller=refusing, uids=True),
                 lambda: live.read_live_removal("echo", controller=refusing),
                 lambda: live.plan_live_move("echo", 1, controller=refusing, uids=True)):
        with pytest.raises(Refused):
            read()
    assert asked == []
    assert live.read_live_plugins(live.DEFAULT_GRPC_ADDRESS, refusing)["echo"]["uri"] == ECHO
    monkeypatch.setattr(live, "_controller", lambda address: refusing)
    monkeypatch.setattr(live, "close_controller", lambda c: None)
    assert live.read_live_plugins()["echo"]["uri"] == ECHO
    assert asked == [live.DEFAULT_GRPC_ADDRESS] * 2
