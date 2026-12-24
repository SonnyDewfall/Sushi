"""The CLI's choice between the agent and acting directly (#29).

`up`, `down`, `restart` and `status` ask the agent when it is running and act
as they always have when it is not, saying in one line which. Both ways are
pinned here through `cli._main` itself, with the agent and the direct path
stood in; the client is then run for real against a served agent (its routes
real, its runner a fake), against a port with nothing on it, and against a
port with something on it that is not the agent.
"""

from __future__ import annotations

import argparse
import asyncio
import http.server
import os
import socket
import subprocess
import sys
import threading
from pathlib import Path

import pytest

from sushi_rig import agent_client, cli, rig
from sushi_rig.agent_client import Absent, Unusable


def namespace(**over):
    values = dict(config_name="guitar_vocal", rig=False, headless=False,
                  amp=True, amp_model=None, force=False)
    values.update(over)
    return argparse.Namespace(**values)


@pytest.fixture(autouse=True)
def _private_runtime(runtime):
    """A private runtime dir, so an agent.json of a real agent is never read."""
    return runtime


HEALTH = {"ok": True, "agent": {"supervisor": {"holds": None, "crashed": [], "note": None}},
          "rig": {"verdict": "absent", "running": False, "message": "No rig is running."}}


# --------------------------------------------------------------------------- #
# The decisions, pure
# --------------------------------------------------------------------------- #

def test_each_command_becomes_the_route_and_body_the_cli_would_have_run():
    assert agent_client.lifecycle_request("up", namespace()) == ("/rig/up", {
        "config_name": "guitar_vocal", "amp": True})
    assert agent_client.lifecycle_request(
        "up", namespace(rig=True, headless=True, amp=False, amp_model="M.nam"),
    ) == ("/rig/up", {"config_name": "guitar_vocal",
                      "amp": False, "amp_model": "M.nam"}), \
        "every run is headless and a rig of channels: neither is sent"
    assert agent_client.lifecycle_request("down", namespace(force=True)) == ("/rig/down", {"force": True})
    assert agent_client.lifecycle_request("restart", namespace()) == ("/rig/restart", {})
    assert agent_client.lifecycle_request("restart", namespace(amp_on=True)) == ("/rig/restart", {"amp": True}), \
        "`restart --amp` (#246): the amp back on a run started with --no-amp"


def test_no_visualiser_tap_reaches_the_agent_as_up_takes_it_and_comes_back_as_the_flag():
    """Off is said in the body; on, the default on both sides, is left out."""
    from sushi_rig.agent import lifecycle_arguments

    _, body = agent_client.lifecycle_request("up", namespace(visualiser_tap=False))
    assert body["visualiser_tap"] is False
    assert "visualiser_tap" not in agent_client.lifecycle_request("up", namespace(visualiser_tap=True))[1]
    assert lifecycle_arguments("up", body) == ["up", "guitar_vocal", "--no-visualiser-tap"]
    assert lifecycle_arguments("up", {"config_name": "x"}) == ["up", "x"]
    with pytest.raises(Exception, match="true or false"):
        lifecycle_arguments("up", {"config_name": "x", "visualiser_tap": "no"})


def test_up_no_visualiser_tap_on_the_command_line_reaches_up(direct, monkeypatch):
    monkeypatch.setattr(agent_client, "probe", nothing_listening)
    assert cli._main(["up", "board", "--no-visualiser-tap"]) == 0
    assert cli._main(["up", "board"]) == 0
    assert [call[2]["visualiser_tap"] for call in direct] == [False, True]


def test_the_answer_is_printed_as_the_cli_would_have_printed_it():
    ok = {"ok": True, "output": "Rig up: x\n", "warnings": ["the tuner is deaf"]}
    assert agent_client.lifecycle_result(200, ok) == (
        0, "Rig up: x\n", "warning: the tuner is deaf\n")
    refused = {"ok": False, "output": "", "reason": "a rig is already running: x"}
    assert agent_client.lifecycle_result(409, refused) == (1, "", "a rig is already running: x\n")
    code, _, problem = agent_client.lifecycle_result(400, {"ok": False, "reason": "invalid amp model 'a/b'"})
    assert code == 1 and "invalid amp model" in problem and "--direct" in problem
    assert agent_client.lifecycle_result(500, ["nonsense"])[0] == 1


def test_status_through_the_agent_says_what_status_says_and_the_crashes_too():
    running = {
        "verdict": "running", "running": True, "message": "board, up 5s",
        "config": "/c/board.json", "rig": None, "pgid": 4000, "amp_model": None,
        "log_dir": "/logs", "children": {"sushi": {"pid": 4002, "alive": True},
                                         "amp": {"pid": 4001, "alive": False}},
    }
    health = {"rig": running, "agent": {"supervisor": {"crashed": [
        {"name": "amp", "pid": 4001, "returncode": 3, "signal": None, "at": "T",
         "log": "/logs/amp.log"}], "note": None}}}
    health["agent"]["supervisor"]["problems"] = [{"kind": "holder_lost", "message": "the group holder died"}]
    text = agent_client.status_text(health)
    assert text.splitlines()[: len(rig.status_lines(running))] == rig.status_lines(running)
    assert "  CRASHED    amp (pid 4001) exited 3 at T — see /logs/amp.log" in text
    assert "  PROBLEM    the group holder died" in text


def test_status_through_the_agent_says_why_the_sleep_lock_is_dead_and_where_its_log_is():
    """#339's re-review: the sleep lock's exit (B6) is not in `crashed`, so
    `status` printed only the state file's "(DEAD)" for it. It says what
    that means and where the log is."""
    running = {
        "verdict": "running", "running": True, "message": "board, up 5s",
        "config": "/c/board.json", "rig": None, "pgid": 4000, "amp_model": None,
        "log_dir": "/logs", "children": {"sleep-lock": {"pid": 4003, "alive": False},
                                         "sushi": {"pid": 4002, "alive": True}},
    }
    health = {"rig": running, "agent": {"supervisor": {"crashed": [], "problems": [], "note": None,
        "sleep_lock_lost": {"name": "sleep-lock", "pid": 4003, "returncode": 1, "signal": None, "at": "T",
                            "log": "/logs/sleep-lock.log",
                            "means": "the sound is unaffected, but nothing now stops this machine sleeping"}}}}
    text = agent_client.status_text(health)
    assert ("  NO LOCK    sleep-lock (pid 4003) exited 1 at T: the sound is unaffected, but nothing now "
            "stops this machine sleeping — see /logs/sleep-lock.log") in text, text
    assert "CRASHED" not in text


def test_status_through_the_agent_says_the_power_hold_lost_and_the_profile_it_left():
    """The power hold's exit is not a crash either: `status` says what it
    means and where its log is. A hold dropped while its holder runs (a
    change by hand) is /health's power warning, said with the command that
    fixes it. /health gives one or the other, never both."""
    running = {
        "verdict": "running", "running": True, "message": "board, up 5s",
        "config": "/c/board.json", "rig": None, "pgid": 4000, "amp_model": None,
        "log_dir": "/logs", "children": {"power-hold": {"pid": 4004, "alive": False},
                                         "sushi": {"pid": 4002, "alive": True}},
    }
    supervisor = {"crashed": [], "problems": [], "note": None, "sleep_lock_lost": None, "power_hold_lost": None}
    lost = {"rig": running, "agent": {
        "supervisor": {**supervisor,
                       "power_hold_lost": {"name": "power-hold", "pid": 4004, "returncode": 1, "signal": None,
                                           "at": "T", "log": "/logs/power-hold.log",
                                           "means": "nothing holds the performance power profile"}},
        "power": {"warning": None}}}
    text = agent_client.status_text(lost)
    assert ("  NO HOLD    power-hold (pid 4004) exited 1 at T: nothing holds the performance power profile — "
            "see /logs/power-hold.log") in text, text
    assert "POWER" not in text and "CRASHED" not in text and "NO LOCK" not in text

    holding = {**running, "children": {**running["children"], "power-hold": {"pid": 4004, "alive": True}}}
    dropped = {"rig": holding, "agent": {
        "supervisor": supervisor,
        "power": {"warning": "the laptop is in power-saver, not performance: run `powerprofilesctl set performance`"}}}
    text = agent_client.status_text(dropped)
    assert ("  POWER      the laptop is in power-saver, not performance: run `powerprofilesctl set performance`"
            in text), text
    assert "NO HOLD" not in text and "CRASHED" not in text


def test_status_through_an_agent_from_before_262_says_nothing_of_its_tuner():
    """Back-compat for #262: an agent still running the code from before can
    hold a rig with fmit and a crash of it. `status` asked of it from an
    updated checkout says nothing of a tuner, and the rest as it was."""
    running = {
        "verdict": "running", "running": True, "message": "board, up 5s",
        "config": "/c/board.json", "rig": None, "pgid": 4000, "amp_model": None,
        "log_dir": "/logs", "children": {"sushi": {"pid": 4002, "alive": True},
                                         "fmit": {"pid": 4001, "alive": False}},
    }
    health = {"rig": running, "agent": {"supervisor": {"crashed": [
        {"name": "fmit", "pid": 4001, "returncode": 3, "signal": None, "at": "T",
         "log": "/logs/fmit.log", "label": "the tuner (fmit)", "means": "sound is unaffected; there is no tuner"}],
        "note": None}}}
    text = agent_client.status_text(health)
    assert "fmit" not in text and "tuner" not in text and "CRASHED" not in text and "DEAD" not in text
    assert "  sushi      pid 4002" in text


@pytest.mark.parametrize("name", [["fmit"], {"fmit": 1}, 7, None])
def test_a_crash_whose_name_is_not_a_string_is_printed_as_before(name):
    """The retired-child check takes only a str: a malformed record's name
    (a list or a dict, which a set's `in` would raise on) is printed as it
    always was, never raised and never mistaken for the retired tuner."""
    running = {"verdict": "running", "running": True, "message": "board, up 5s", "config": "/c/board.json",
               "rig": None, "pgid": 4000, "amp_model": None, "log_dir": "/logs", "children": {}}
    health = {"rig": running, "agent": {"supervisor": {"crashed": [
        {"name": name, "pid": 4001, "returncode": 3, "signal": None, "at": "T", "log": None}], "note": None}}}
    assert f"  CRASHED    {name} (pid 4001) exited 3 at T" in agent_client.status_text(health)


# --------------------------------------------------------------------------- #
# The choice, both ways, through the CLI
# --------------------------------------------------------------------------- #

@pytest.fixture
def living_pid():
    """A pid that is alive and is not 1, for an address file to name. Not
    this process's own: in the container job pytest runs as pid 1, which
    `address_from` rightly takes for no agent at all."""
    proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    try:
        yield proc.pid
    finally:
        proc.kill()
        proc.wait()


@pytest.fixture
def direct(monkeypatch):
    """The direct path stood in, recording what it was asked to do."""
    calls = []
    monkeypatch.setattr(rig, "up", lambda name, **kw: calls.append(("up", name, kw)) or 0)
    monkeypatch.setattr(rig, "down", lambda force=False: calls.append(("down", force)) or 0)
    monkeypatch.setattr(rig, "restart", lambda: calls.append(("restart",)) or 0)
    monkeypatch.setattr(rig, "status", lambda: calls.append(("status",)) or 0)
    return calls


def nothing_listening(base, *args, **kwargs):
    raise Absent(f"nothing is listening at {base}")


def test_restart_amp_with_no_agent_brings_the_amp_back_directly(monkeypatch):
    """`sushi-rig restart --amp` (#246) acting directly: `rig.restart(amp=True)`."""
    calls = []
    monkeypatch.setattr(rig, "restart", lambda amp=False: calls.append(amp) or 0)
    monkeypatch.setattr(agent_client, "probe", nothing_listening)
    assert cli._main(["restart", "--amp"]) == 0
    assert cli._main(["restart"]) == 0
    assert calls == [True, False]


def test_with_no_agent_running_each_command_acts_directly_and_says_so(direct, monkeypatch, capsys):
    monkeypatch.setattr(agent_client, "probe", nothing_listening)
    monkeypatch.setattr(agent_client, "ask", lambda *a, **k: pytest.fail("asked an absent agent"))
    # `--headless` is taken, and changes nothing, since every run is (#139).
    assert cli._main(["up", "guitar_vocal", "--headless", "--no-amp"]) == 0
    assert cli._main(["down", "--force"]) == 0
    assert cli._main(["restart"]) == 0
    assert cli._main(["status"]) == 0
    assert direct == [
        ("up", "guitar_vocal", {"amp": False, "amp_model": None,
                                "machine": None, "visualiser_tap": True}),
        ("down", True), ("restart",), ("status",),
    ]
    said = capsys.readouterr().err.splitlines()
    assert len(said) == 4 and len(set(said)) == 1
    assert said[0].startswith("sushi-rig: no agent is running at http://127.0.0.1:8029 (the default; "
                              "no agent has written ")
    assert said[0].endswith("agent.json), so acting directly")


def test_with_the_agent_running_each_command_asks_it_and_says_so(direct, monkeypatch, capsys):
    asked = []

    def ask(base, method, path, body=None, timeout=None):
        asked.append((method, path, body))
        return 200, {"ok": True, "output": f"did {path}\n", "warnings": []}

    monkeypatch.setattr(agent_client, "probe", lambda base, timeout=None: HEALTH)
    monkeypatch.setattr(agent_client, "ask", ask)
    assert cli._main(["up", "guitar_vocal", "--no-tuner"]) == 0
    assert cli._main(["down"]) == 0
    assert cli._main(["restart"]) == 0
    assert cli._main(["status"]) == 0
    assert direct == [], "nothing was done directly"
    assert asked == [
        ("POST", "/rig/up", {"config_name": "guitar_vocal", "amp": True}),
        ("POST", "/rig/down", {"force": False}),
        ("POST", "/rig/restart", {}),
    ], "status reads the /health the probe already fetched"
    printed = capsys.readouterr()
    assert printed.err.splitlines() == [
        "sushi-rig: asking the agent at http://127.0.0.1:8029"] * 4
    assert printed.out == "did /rig/up\ndid /rig/down\ndid /rig/restart\nNo rig is running.\n"


def test_a_refusal_from_the_agent_is_the_clis_failure(direct, monkeypatch, capsys):
    monkeypatch.setattr(agent_client, "probe", lambda base, timeout=None: HEALTH)
    monkeypatch.setattr(agent_client, "ask", lambda *a, **k: (409, {
        "ok": False, "output": "", "reason": "busy: 'up' is still running"}))
    assert cli._main(["down"]) == 1
    assert "busy: 'up' is still running" in capsys.readouterr().err
    assert direct == []


def test_direct_never_asks_and_says_so(direct, monkeypatch, capsys):
    monkeypatch.setattr(agent_client, "probe", lambda *a, **k: pytest.fail("probed with --direct"))
    assert cli._main(["up", "x", "--direct"]) == 0
    assert cli._main(["status", "--direct"]) == 0
    assert [c[0] for c in direct] == ["up", "status"]
    assert capsys.readouterr().err.splitlines() == [
        "sushi-rig: --direct, so acting without asking the agent"] * 2


def test_something_on_the_port_that_is_not_the_agent_is_refused_and_nothing_is_done(direct, monkeypatch, capsys):
    def stuck(base, timeout=None):
        raise Unusable(f"{base} accepted the connection but did not answer within 2s")

    monkeypatch.setattr(agent_client, "probe", stuck)
    with pytest.raises(SystemExit) as exit_:
        cli._main(["up", "x"])
    assert "did not answer within 2s. Nothing was done." in str(exit_.value)
    assert "'sushi-rig up --direct' acts without it" in str(exit_.value)
    assert direct == []


def test_an_agent_that_vanishes_mid_request_is_not_taken_for_an_absent_one(direct, monkeypatch):
    monkeypatch.setattr(agent_client, "probe", lambda base, timeout=None: HEALTH)
    monkeypatch.setattr(agent_client, "ask", nothing_listening)
    with pytest.raises(SystemExit, match="went away before it answered"):
        cli._main(["up", "x"])
    assert direct == [], "acting directly could stack a second rig on the agent's"


# --------------------------------------------------------------------------- #
# The client, for real
# --------------------------------------------------------------------------- #

def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_a_port_with_nothing_on_it_is_absent():
    with pytest.raises(Absent):
        agent_client.probe(f"http://127.0.0.1:{free_port()}")


def test_a_port_that_accepts_and_never_answers_is_unusable():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)  # connections queue; nothing ever reads them
        port = listener.getsockname()[1]
        with pytest.raises(Unusable, match="did not answer within 0.3s"):
            agent_client.probe(f"http://127.0.0.1:{port}", timeout=0.3)


def test_a_web_server_that_is_not_the_agent_is_unusable():
    class Page(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"<html>hello</html>")

        def log_message(self, *args):
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Page)
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    try:
        with pytest.raises(Unusable, match="not with JSON"):
            agent_client.probe(f"http://127.0.0.1:{server.server_port}")
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def test_the_cli_against_a_served_agent(monkeypatch, capsys, direct, living_pid):
    """The real routes and the real client, over a real socket; the agent's
    runner is a fake, so nothing starts."""
    pytest.importorskip("aiohttp")
    from aiohttp import web

    from sushi_rig.agent import Agent, Outcome

    calls = []

    async def runner(args):
        calls.append(list(args))
        return Outcome(True, 0, "Stopping x...\nRig offline.\n", "")

    agent = Agent(describe=lambda: dict(HEALTH["rig"]), run=runner)
    port = free_port()
    ready = threading.Event()
    loop = asyncio.new_event_loop()

    def serve():
        asyncio.set_event_loop(loop)
        site_runner = web.AppRunner(agent.app())
        loop.run_until_complete(site_runner.setup())
        loop.run_until_complete(web.TCPSite(site_runner, "127.0.0.1", port).start())
        ready.set()
        loop.run_forever()
        loop.run_until_complete(site_runner.cleanup())
        # Its worker threads too: one left alive makes a later test's real
        # fork (test_rig's supervisor) a fork of a threaded process.
        loop.run_until_complete(loop.shutdown_default_executor())
        loop.close()

    thread = threading.Thread(target=serve)
    thread.start()
    assert ready.wait(5)
    # As the agent's serve() says where it listens: an address beside the
    # state file, on a port that is not the default.
    agent_client.write_address(f"http://127.0.0.1:{port}", living_pid)
    try:
        assert cli._main(["down"]) == 0
        assert cli._main(["status"]) == 0
    finally:
        loop.call_soon_threadsafe(loop.stop)
        thread.join(5)
        agent._executor.shutdown(wait=True)
    assert calls == [["down"]]
    assert direct == []
    printed = capsys.readouterr()
    assert printed.out == "Stopping x...\nRig offline.\nNo rig is running.\n"
    assert printed.err.count(f"asking the agent at http://127.0.0.1:{port}") == 2


# --------------------------------------------------------------------------- #
# Where the agent is: what it wrote, or the default
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("host, port, url", [
    ("127.0.0.1", 8029, "http://127.0.0.1:8029"),
    ("0.0.0.0", 9000, "http://127.0.0.1:9000"),
    ("192.168.1.5", 8029, "http://192.168.1.5:8029"),
    ("::", 8029, "http://[::1]:8029"),
])
def test_an_agent_is_reached_where_it_can_be_from_this_machine(host, port, url):
    assert agent_client.agent_url(host, port) == url


def test_the_address_file_is_trusted_only_while_its_agent_lives():
    good = '{"url": "http://127.0.0.1:9000", "pid": 4242}'
    assert agent_client.address_from(good, lambda pid: True) == (
        "http://127.0.0.1:9000", "written by agent pid 4242")
    assert agent_client.address_from(good, lambda pid: False) == (
        None, "names agent pid 4242, which is gone")
    assert agent_client.address_from("[]", lambda pid: True)[0] is None
    assert agent_client.address_from('{"url": "file:///x", "pid": 4242}', lambda pid: True)[0] is None
    assert agent_client.address_from('{"url": "http://x", "pid": true}', lambda pid: True)[0] is None


def test_the_cli_probes_the_address_a_running_agent_wrote_and_says_so(monkeypatch, capsys, direct, living_pid):
    agent_client.write_address("http://127.0.0.1:9123", living_pid)
    probed = []

    def absent(base, *args, **kwargs):
        probed.append(base)
        raise Absent(base)

    monkeypatch.setattr(agent_client, "probe", absent)
    assert cli._main(["status"]) == 0
    assert probed == ["http://127.0.0.1:9123"]
    line = capsys.readouterr().err.strip()
    assert line.startswith("sushi-rig: no agent is running at http://127.0.0.1:9123 (from ")
    assert f"written by agent pid {living_pid}), so acting directly" in line


def test_a_stale_address_file_is_said_and_the_default_probed(monkeypatch, capsys, direct):
    agent_client.write_address("http://127.0.0.1:9123", 2 ** 22 + 7)  # beyond any pid in use
    probed = []
    monkeypatch.setattr(agent_client, "probe", lambda base, *a, **k: probed.append(base) or nothing_listening(base))
    assert cli._main(["status"]) == 0
    assert probed == ["http://127.0.0.1:8029"]
    assert "which is gone), so acting directly" in capsys.readouterr().err


def test_an_agent_takes_its_address_away_only_if_it_is_its_own():
    from sushi_rig.paths import agent_path

    agent_client.write_address("http://127.0.0.1:9000", 4242)
    agent_client.remove_address(4243)
    assert agent_path().is_file(), "another agent's address is not erased"
    agent_client.remove_address(4242)
    assert not agent_path().exists()


# --------------------------------------------------------------------------- #
# --amp-model by path, through the agent
# --------------------------------------------------------------------------- #

def test_an_amp_model_path_is_made_absolute_against_the_checkout_as_up_would(tmp_path):
    assert agent_client.model_for_agent("Some Amp.nam") == "Some Amp.nam"
    assert agent_client.model_for_agent("/abs/M.nam") == "/abs/M.nam"
    assert agent_client.model_for_agent("amp/models/M.nam", tmp_path) == str(tmp_path / "amp/models/M.nam")


def test_up_with_an_amp_model_path_goes_through_the_agent(monkeypatch, direct):
    from sushi_rig.paths import checkout_root

    asked = []
    monkeypatch.setattr(agent_client, "probe", lambda base, timeout=None: HEALTH)
    monkeypatch.setattr(agent_client, "ask", lambda base, method, path, body=None, timeout=None: (
        asked.append(body) or (200, {"ok": True, "output": "", "warnings": []})))
    assert cli._main(["up", "x", "--amp-model", "../elsewhere/M.nam"]) == 0
    assert asked[0]["amp_model"] == str(checkout_root() / "../elsewhere/M.nam")


def test_restart_discard_asks_the_agent_to_drop_unsaved_work_and_nothing_else_does():
    """The agent refuses a restart that would drop live work it saw and no
    save has written (409 `unsaved`); `--discard` is saying to drop it."""
    assert agent_client.lifecycle_request("restart", namespace(discard=True)) == ("/rig/restart", {"discard": True})
    assert agent_client.lifecycle_request("restart", namespace(discard=False)) == ("/rig/restart", {})


def test_up_takes_a_machine_file_directly_and_never_through_the_agent(direct, monkeypatch, tmp_path):
    """The agent takes no path from a request, so `--machine` is refused
    unless `--direct`, with nothing done; directly, it reaches `up` absolute."""
    monkeypatch.setattr(agent_client, "probe", lambda *a, **k: pytest.fail("asked the agent"))
    with pytest.raises(SystemExit) as refused:
        cli._main(["up", "board", "--machine", str(tmp_path / "m.yaml")])
    assert "--machine is taken with --direct only" in str(refused.value.code) and direct == []
    monkeypatch.chdir(tmp_path)
    assert cli._main(["up", "board", "--machine", "m.yaml", "--direct"]) == 0
    assert direct == [("up", "board", {"amp": True, "amp_model": None,
                                       "machine": str(tmp_path / "m.yaml"), "visualiser_tap": True})]
