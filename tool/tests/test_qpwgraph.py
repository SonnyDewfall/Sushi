"""Starting qpwgraph — issue #14, and the two causes that were found.

No qpwgraph, no PipeWire and no audio needed: what is pinned here is the
decisions — which lock files are safe to remove, what environment the process
needs, and how hard to try before giving up.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from types import SimpleNamespace

from sushi_rig import qpwgraph
from sushi_rig.qpwgraph import stale_qpwgraph_sockets
from sushi_rig.rig import plan_children


def _names(children):
    return [c["name"] for c in children]


@pytest.fixture
def plan_args(tmp_path):
    return tmp_path, tmp_path / "config" / "electric_board.json", "config/src/x.yaml"


# --- qpwgraph's single-instance lock (issue #14) -----------------------------


def test_a_live_instances_socket_is_never_removed():
    """That socket is how a running qpwgraph is reachable. Deleting it would
    break a patchbay the user may be watching, to fix a problem that isn't
    there."""
    sockets = [Path("/tmp/qpwgraph:someone@host")]
    assert stale_qpwgraph_sockets(sockets, any_running=True) == []


def test_sockets_left_by_a_dead_instance_are_removed():
    """The actual cause of issue #14: qpwgraph's lock socket survives SIGKILL,
    and the next instance then exits immediately and silently — no error, no
    crash, an empty log — leaving the patchbay unconnected while Sushi looks
    perfectly healthy. Confirmed by killing one and relaunching: it dies; delete
    the socket first and the identical command survives.

    Waiting for the process to disappear, which is what the shell scripts did,
    cannot fix this on its own."""
    sockets = [Path("/tmp/qpwgraph:someone@host")]
    assert stale_qpwgraph_sockets(sockets, any_running=False) == sockets


def test_no_sockets_is_not_an_error():
    assert stale_qpwgraph_sockets([], any_running=False) == []


def test_qpwgraph_is_detached_from_the_desktop_session_manager():
    """qpwgraph registers with the session manager over ICE, and from the
    supervisor's own session that registration makes Qt quit immediately and
    silently — empty log, no error, patchbay never connected. Isolated by A/B:
    identical command and environment, the only difference being a new session,
    dies; with SESSION_MANAGER removed it lives.

    This is the second, independent half of issue #14 — the stale lock socket
    is the first, and fixing either alone still leaves it broken."""
    children = plan_children(
        Path("/rig"), Path("/rig/config/x.json"),
        amp_project=Path("/rig/amp.carxp"), recorder_socket=Path("/run/recorder.sock"),
    )
    qpwgraph = next(c for c in children if c["name"] == "qpwgraph")
    assert "SESSION_MANAGER" in qpwgraph["env_unset"]


def test_qpwgraph_is_started_non_exclusive_so_it_leaves_the_dry_links_alone():
    """Review of #329: `-m` is --minimized, and exclusivity came from the
    user's qpwgraph.conf, so an exclusive one would take away the guitar's
    dry link (`amp_live.link_dry`), which its file does not name. `-n`
    (--nonexclusive) is in qpwgraph's option parser at v0.9.9 and v1.0.5;
    the patchbay file stays the one positional argument
    (`stereo_check.patchbay_of` reads it so)."""
    children = plan_children(Path("/rig"), Path("/rig/config/x.json"), patchbay=Path("/run/rig-amp.qpwgraph"))
    qpwgraph = next(c for c in children if c["name"] == "qpwgraph")
    assert qpwgraph["command"] == ["qpwgraph", "-a", "/run/rig-amp.qpwgraph", "-n", "-m"]


def test_nothing_else_has_its_environment_stripped():
    """Sushi, Carla and the recorder have no business losing environment; keep the
    workaround aimed at the one thing that needs it."""
    children = plan_children(
        Path("/rig"), Path("/rig/config/x.json"),
        amp_project=Path("/rig/amp.carxp"), recorder_socket=Path("/run/recorder.sock"),
    )
    for child in children:
        if child["name"] != "qpwgraph":
            assert not child.get("env_unset")


# --- qpwgraph start retry (issue #14) ---------------------------------------


class _FakeProc:
    """A Popen stand-in whose exit behaviour the test dictates."""

    def __init__(self, exits_after: bool):
        self.pid = 4321
        self._exits = exits_after

    def poll(self):
        return 2 if self._exits else None


@pytest.fixture
def fake_launch(monkeypatch, tmp_path):
    """Record every attempt without launching anything."""
    from sushi_rig import qpwgraph

    calls = {"cleared": 0, "launched": 0, "outcomes": []}

    def fake_stop(*_args, **_kwargs):
        calls["cleared"] += 1

    def fake_popen(*_args, **_kwargs):
        proc = _FakeProc(calls["outcomes"][calls["launched"]])
        calls["launched"] += 1
        return proc

    monkeypatch.setattr(qpwgraph, "stop_existing_qpwgraph", fake_stop)
    monkeypatch.setattr(qpwgraph.subprocess, "Popen", fake_popen)
    return calls


def _launched_and_kept(child, root, env, logs, attempts, settle):
    """qpwgraph started and kept as a start does it: `launch_qpwgraph`, then
    `keep_qpwgraph` from the moment it was launched."""
    import time

    launched = time.monotonic()
    proc = qpwgraph.launch_qpwgraph(child, root, env, logs)
    return None if proc is None else qpwgraph.keep_qpwgraph(
        proc, child, root, env, logs, since=launched, attempts=attempts, settle=settle)


def test_a_qpwgraph_that_stays_up_is_accepted_first_time(fake_launch, tmp_path):
    fake_launch["outcomes"] = [False]
    proc = _launched_and_kept(
        {"command": ["qpwgraph"], "env_unset": []}, tmp_path, {}, tmp_path,
        attempts=3, settle=0,
    )
    assert proc is not None
    assert fake_launch["launched"] == 1, "no pointless retry of a working start"


def test_a_silent_exit_is_retried_rather_than_warned_about(fake_launch, tmp_path):
    """qpwgraph exits with status 2 and writes nothing at all. Warning the user
    and carrying on leaves them with no audio; trying again usually just
    works."""
    fake_launch["outcomes"] = [True, True, False]
    proc = _launched_and_kept(
        {"command": ["qpwgraph"], "env_unset": []}, tmp_path, {}, tmp_path,
        attempts=3, settle=0,
    )
    assert proc is not None
    assert fake_launch["launched"] == 3


def test_every_attempt_clears_the_lock_first(fake_launch, tmp_path):
    """A failed attempt can leave a socket of its own, which would then block
    the next one — so clearing has to happen per attempt, not once up front."""
    fake_launch["outcomes"] = [True, True, False]
    _launched_and_kept(
        {"command": ["qpwgraph"], "env_unset": []}, tmp_path, {}, tmp_path,
        attempts=3, settle=0,
    )
    assert fake_launch["cleared"] == 3


def test_giving_up_is_reported_rather_than_retried_forever(fake_launch, tmp_path):
    """Bounded: a patchbay that will not start should say so, not hang the
    start of the rig."""
    fake_launch["outcomes"] = [True, True, True]
    proc = _launched_and_kept(
        {"command": ["qpwgraph"], "env_unset": []}, tmp_path, {}, tmp_path,
        attempts=3, settle=0,
    )
    assert proc is None
    assert fake_launch["launched"] == 3


# --- the neural amp ----------------------------------------------------------


def test_a_missing_pw_link_is_raised_not_reported_as_wired(monkeypatch):
    """`up` must be able to tell "every link is made" from "I could not ask".
    Reporting the second as the first is how the amp stayed dead for a session."""
    def boom(*a, **k):
        raise FileNotFoundError("pw-link")

    monkeypatch.setattr(qpwgraph.subprocess, "run", boom)
    with pytest.raises(OSError):
        qpwgraph.wait_for_links([], lambda: {}, settle=0.0)


def test_a_pw_link_that_fails_is_unreadable_not_empty(monkeypatch):
    """A non-zero exit with no stdout would otherwise read as "nothing is
    linked" and name every link as unmade: a confident answer to a question
    that was never answered."""
    monkeypatch.setattr(
        qpwgraph.subprocess, "run",
        lambda *a, **k: SimpleNamespace(stdout="", stderr="can't connect", returncode=1),
    )
    with pytest.raises(qpwgraph.GraphUnreadable, match="exited 1"):
        qpwgraph.wait_for_links([], lambda: {}, settle=0.0)


# --- every link the patchbay asked for (2026-11-01) -------------------------

from sushi_rig.patchbay import Link, live_port_names  # noqa: E402
from sushi_rig.qpwgraph import listed_links, unmade_links  # noqa: E402

# `pw-link -l` as the rig machine printed it on 2026-11-01 (RESULTS-hear-v2),
# device names shortened the way the results file shortened them.
PW_LINK_LIST = """alsa_output.usb-Audient_Audient_iD14-00.analog-surround-40:playback_FL
  |<- sushi:audio_output_0
alsa_output.usb-Audient_Audient_iD14-00.analog-surround-40:playback_FR
  |<- sushi:audio_output_1
alsa_input.usb-Audient_Audient_iD14-00.multichannel-input:capture_AUX0
  |-> sushi:audio_input_1
  |-> sushi:audio_input_0
alsa_input.usb-Audient_Audient_iD14-00.multichannel-input:capture_AUX1
  |-> sushi:audio_input_2
  |-> sushi:audio_input_3
sushi:audio_output_0
  |-> alsa_output.usb-Audient_Audient_iD14-00.analog-surround-40:playback_FL
sushi:audio_output_1
  |-> alsa_output.usb-Audient_Audient_iD14-00.analog-surround-40:playback_FR
sushi:audio_input_0
  |<- alsa_input.usb-Audient_Audient_iD14-00.multichannel-input:capture_AUX0
sushi:audio_input_1
  |<- alsa_input.usb-Audient_Audient_iD14-00.multichannel-input:capture_AUX0
sushi:audio_input_2
  |<- alsa_input.usb-Audient_Audient_iD14-00.multichannel-input:capture_AUX1
sushi:audio_input_3
  |<- alsa_input.usb-Audient_Audient_iD14-00.multichannel-input:capture_AUX1
"""
IN = "alsa_input.usb-Audient_Audient_iD14-00.multichannel-input"
OUT = "alsa_output.usb-Audient_Audient_iD14-00.analog-surround-40"
NAMES = {
    "Audient iD14:capture_AUX0": [f"{IN}:capture_AUX0"],
    "Audient iD14:capture_AUX1": [f"{IN}:capture_AUX1"],
    "Audient iD14:playback_FL": [f"{OUT}:playback_FL"],
    "Audient iD14:playback_FR": [f"{OUT}:playback_FR"],
}


def test_listed_links_reads_both_directions_as_one_set_of_pairs():
    links = listed_links(PW_LINK_LIST)
    assert (f"{IN}:capture_AUX0", "sushi:audio_input_0") in links
    assert ("sushi:audio_output_0", f"{OUT}:playback_FL") in links
    # Printed under both ends, counted once.
    assert len(links) == 6


def test_the_v1_patchbay_is_fully_made_on_the_rigs_own_listing():
    wanted = [
        Link("Audient iD14 Multichannel", "Audient iD14:capture_AUX0", "sushi", "sushi:audio_input_0"),
        Link("Audient iD14 Multichannel", "Audient iD14:capture_AUX1", "sushi", "sushi:audio_input_2"),
        Link("sushi", "sushi:audio_output_0", "Audient iD14 Analog Surround 4.0", "Audient iD14:playback_FL"),
    ]
    assert unmade_links(wanted, NAMES, PW_LINK_LIST) == []


def test_a_v2_rig_on_the_v1_graph_names_the_vocal_channel_as_unwired():
    """The hazard this check exists for: under v2 the vocal is on input 1 and
    nothing feeds it from the microphone, while every process is healthy."""
    wanted = [
        Link("Audient iD14 Multichannel", "Audient iD14:capture_AUX0", "sushi", "sushi:audio_input_0"),
        Link("Audient iD14 Multichannel", "Audient iD14:capture_AUX1", "sushi", "sushi:audio_input_1"),
    ]
    assert unmade_links(wanted, NAMES, PW_LINK_LIST) == [
        ("Audient iD14:capture_AUX1", "sushi:audio_input_1"),
    ]


def test_a_port_that_is_not_in_the_graph_is_unmade_not_skipped():
    """An alias with no live name cannot be wired: the device is unplugged or
    on another profile. Silence here would be the device-renamed failure the
    patchbay check was built to end."""
    wanted = [Link("Pro", "Audient iD14 Pro:capture_1", "sushi", "sushi:audio_input_0")]
    assert unmade_links(wanted, NAMES, PW_LINK_LIST) == [("Audient iD14 Pro:capture_1", "sushi:audio_input_0")]


def test_an_alias_with_two_live_names_is_made_if_either_is_linked():
    names = dict(NAMES)
    names["Audient iD14:capture_AUX0"] = ["alsa_input.other-profile:capture_AUX0", f"{IN}:capture_AUX0"]
    wanted = [Link("x", "Audient iD14:capture_AUX0", "sushi", "sushi:audio_input_0")]
    assert unmade_links(wanted, names, PW_LINK_LIST) == []


def test_live_port_names_maps_the_patchbays_alias_to_pw_links_name():
    """Against the real capture: the alias qpwgraph shows against the
    node.name:port.name that pw-link prints."""
    from pathlib import Path

    dump = (Path(__file__).parent / "fixtures" / "pw-dump-rig.json").read_text()
    names = live_port_names(dump)
    assert names["Audient iD14:capture_AUX0"] == [f"{IN}:capture_AUX0"]
    assert names["sushi:audio_input_0"] == ["sushi:audio_input_0"]


def test_wait_for_links_reads_the_names_again_on_every_poll(monkeypatch):
    """A node that registers during the settle has no live name until it
    does; a map taken once before it appeared would report its links unmade
    for ever."""
    wanted = [Link("x", "Audient iD14:capture_AUX0", "sushi", "sushi:audio_input_0")]
    reads = iter([{}, NAMES, NAMES])
    monkeypatch.setattr(
        qpwgraph.subprocess, "run",
        lambda *a, **k: SimpleNamespace(stdout=PW_LINK_LIST, stderr="", returncode=0),
    )
    monkeypatch.setattr(qpwgraph.time, "sleep", lambda s: None)
    assert qpwgraph.wait_for_links(wanted, lambda: next(reads), settle=5.0) == []


def test_wait_for_links_gives_up_at_the_settle_and_names_what_is_missing(monkeypatch):
    wanted = [Link("x", "Audient iD14:capture_AUX1", "sushi", "sushi:audio_input_1")]
    monkeypatch.setattr(
        qpwgraph.subprocess, "run",
        lambda *a, **k: SimpleNamespace(stdout=PW_LINK_LIST, stderr="", returncode=0),
    )
    assert qpwgraph.wait_for_links(wanted, lambda: NAMES, settle=0.0) == [
        ("Audient iD14:capture_AUX1", "sushi:audio_input_1")
    ]


def test_keeping_qpwgraph_waits_only_what_is_left_of_its_watch(fake_launch, tmp_path, monkeypatch):
    """The rig review's C2: the time spent starting the rest of the rig
    since qpwgraph started counts towards its watch, so keeping it waits
    only for the rest."""
    from sushi_rig.qpwgraph import keep_qpwgraph

    slept: list[float] = []
    monkeypatch.setattr(qpwgraph.time, "monotonic", lambda: 101.0)
    monkeypatch.setattr(qpwgraph.time, "sleep", slept.append)
    proc = keep_qpwgraph(_FakeProc(False), {"command": ["qpwgraph"], "env_unset": []}, tmp_path, {},
                         tmp_path, since=100.0, attempts=3, settle=1.3)
    assert proc is not None and fake_launch["launched"] == 0
    assert slept == [pytest.approx(0.3)], slept


def test_keeping_a_qpwgraph_that_died_starts_it_again_in_the_rigs_group(monkeypatch, tmp_path):
    from sushi_rig.qpwgraph import keep_qpwgraph

    asked: list = []
    outcomes = [True, False]

    def launch(child, root, env, logs, process_group=None):
        asked.append(process_group)
        return _FakeProc(outcomes[len(asked) - 1])

    monkeypatch.setattr(qpwgraph, "launch_qpwgraph", launch)
    proc = keep_qpwgraph(_FakeProc(True), {"command": ["qpwgraph"]}, tmp_path, {}, tmp_path,
                         since=0.0, attempts=3, settle=0.0, process_group=4242)
    assert proc is not None and proc.poll() is None
    assert asked == [4242, 4242], "two attempts after the first, each in the rig's group"


def test_wait_for_links_looks_again_within_a_tenth_of_a_second(monkeypatch):
    """The rig review's C2: a second look a whole second after the first was
    most of a start whose amp's ports came up just after the first."""
    wanted = [Link("x", "Audient iD14:capture_AUX0", "sushi", "sushi:audio_input_0")]
    reads = iter([{}, {}, NAMES])
    slept: list[float] = []
    monkeypatch.setattr(
        qpwgraph.subprocess, "run",
        lambda *a, **k: SimpleNamespace(stdout=PW_LINK_LIST, stderr="", returncode=0),
    )
    monkeypatch.setattr(qpwgraph.time, "sleep", slept.append)
    assert qpwgraph.wait_for_links(wanted, lambda: next(reads), settle=5.0) == []
    assert len(slept) == 2 and max(slept) <= 0.1, slept
