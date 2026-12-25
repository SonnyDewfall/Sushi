"""An amp per channel with real Carlas (#128 part 3, ADR-0003): two NAMs, a
Carla each, in one process group, on a real JACK graph, as the rig starts
them.

CI's image has Carla, jackd and NAM with NAM Core's test model (ci/Dockerfile,
scripts/build-nam.sh, #212), as test_amp_e2e.py uses them. What runs is the
rig's own code:

- `amp.prepare` writes each channel's Carla project from two-amps.yaml
  compiled, each model a copy of the test model;
- each Carla is started with the command and environment `rig.plan_children`
  plans for it (`rig.child_environment`), less `pw-jack`, since here the
  server is a jackd: its engine name, and its OSC port over UDP and TCP;
- `amp_group`'s checks are run against what the graph and /proc say:
  `port_problems` with the ports JACK lists, `osc_problems` with
  `socket_holders` and `process_tree`;
- the knobs are sent by `rig._replay_amp` to each amp's own port and path.

What it holds: each Carla comes up with the names and port it was given;
one killed leaves the other with its ports and its OSC port; and a third
Carla started with the first's name and port while it runs (the clash the
spike measured, which Carla does not refuse) is caught by the checks.

What it does not: PipeWire, `pw-jack` and qpwgraph, which CI lacks, so no
links are made and nothing is heard; and real time.
"""

from __future__ import annotations

import os
import shutil
import signal
import socket
import subprocess
import time
from pathlib import Path

import pytest

try:
    import jack
except (ImportError, OSError) as exc:  # OSError: libjack missing (test_capture_jack.py)
    pytest.skip(f"needs the capture extra and libjack ({exc})", allow_module_level=True)
pytest.importorskip("pythonosc")

from rig_fixtures import FROZEN_TWO_AMPS  # noqa: E402

from sushi_rig import amp, amp_group  # noqa: E402
from sushi_rig.rig import _replay_amp, child_environment, plan_children  # noqa: E402
from sushi_rig.rigfile import emit_rig, load_rig  # noqa: E402

# As test_amp_e2e.py: where ci/Dockerfile puts what scripts/build-nam.sh makes.
NAM_DIR = Path(os.environ.get("SUSHI_RIG_NAM", "/opt/nam"))
NAM_LV2 = NAM_DIR / "lv2"
MODEL = NAM_DIR / "model" / "test.nam"
CARLA = shutil.which("carla")
JACKD = shutil.which("jackd")

pytestmark = [
    pytest.mark.slow,
    pytest.mark.skipif(
        not (CARLA and JACKD and (NAM_LV2 / "neural_amp_modeler.lv2").is_dir() and MODEL.is_file()),
        reason=f"needs carla and jackd on PATH and NAM with its test model under {NAM_DIR} "
               "(scripts/build-nam.sh; ci/Dockerfile has all three)",
    ),
]

SERVER = f"amp-channels-e2e-{os.getpid()}"
STARTUP_TIMEOUT_S = 30.0


def _env() -> dict[str, str]:
    env = dict(os.environ)
    env["JACK_DEFAULT_SERVER"] = SERVER
    env["JACK_NO_AUDIO_RESERVATION"] = "1"
    env["LV2_PATH"] = str(NAM_LV2)
    return env


def _stop_group(pgid: int) -> None:
    """The group this module started, by its pgid; never by name."""
    try:
        os.killpg(pgid, signal.SIGTERM)
    except ProcessLookupError:
        return
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        try:
            os.killpg(pgid, 0)
        except ProcessLookupError:
            return
        time.sleep(0.1)
    try:
        os.killpg(pgid, signal.SIGKILL)
    except ProcessLookupError:
        pass


def _tcp_open(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.2):
            return True
    except OSError:
        return False


@pytest.fixture
def server():
    """A dummy-driver jackd of this module's own, in a group of its own."""
    jackd = subprocess.Popen([JACKD, "-n", SERVER, "-d", "dummy", "-r", "48000", "-p", "256"],
                             env=_env(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             start_new_session=True)
    deadline = time.monotonic() + STARTUP_TIMEOUT_S
    client = None
    while client is None:
        try:
            client = jack.Client("amp-channels-e2e", servername=SERVER, no_start_server=True)
        except jack.JackError:
            assert time.monotonic() < deadline, "jackd did not come up"
            time.sleep(0.2)
    client.activate()
    yield client
    client.deactivate()
    client.close()
    _stop_group(jackd.pid)


@pytest.fixture
def amps(tmp_path):
    """`amp.prepare`'s channel amps for two-amps.yaml, each model the test
    model, and their planned children."""
    import json

    config = emit_rig(load_rig(FROZEN_TWO_AMPS))
    (tmp_path / "config.json").write_text(json.dumps(config))
    models = tmp_path / "amp" / "models"
    models.mkdir(parents=True)
    for entry in config["_amps"]:
        shutil.copy(MODEL, tmp_path / entry["model"])
    base = tmp_path / "rig.qpwgraph"
    base.write_text('<!DOCTYPE patchbay>\n<patchbay version="0.9.2" name="t">\n <items>\n </items>\n</patchbay>\n')
    prepared = amp.prepare(tmp_path / "config.json", tmp_path, tmp_path / "run", base=base)
    plan = plan_children(tmp_path, tmp_path / "config.json", channel_amps=prepared["amps"])
    children = {child["name"]: child for child in plan}
    return prepared["amps"], children, tmp_path


def _start(child, tmp_path, *, group: int | None) -> subprocess.Popen:
    """A planned Carla, less `pw-jack`, in `group` (a new one when None),
    in this session, as the rig's children share their holder's group."""
    command = list(child["command"])
    assert command[:2] == ["pw-jack", "carla"]
    log = open(tmp_path / f"{child['name']}.log", "w")  # noqa: SIM115 -- closed with the process
    return subprocess.Popen([CARLA, *command[2:]], env=child_environment(_env(), child), cwd=tmp_path,
                            stdout=log, stderr=subprocess.STDOUT,
                            process_group=0 if group is None else group)


def _ports(client) -> set[str]:
    return {port.name for port in client.get_ports()}


def _wait(condition, what: str) -> None:
    deadline = time.monotonic() + STARTUP_TIMEOUT_S
    while not condition():
        assert time.monotonic() < deadline, f"timed out waiting for {what}"
        time.sleep(0.2)


def _ready(client, entries) -> bool:
    return not amp_group.port_problems(entries, _ports(client)) and all(_tcp_open(a["osc_port"]) for a in entries)


def _osc(entries, procs):
    return amp_group.osc_problems(entries, {name: p.pid for name, p in procs.items()},
                                  amp_group.socket_holders, amp_group.process_tree, amp_group.process_name)


def test_two_channel_amps_come_up_with_their_names_and_ports_and_one_killed_leaves_the_other(server, amps):
    entries, children, tmp_path = amps
    first = _start(children["amp-in1-amp"], tmp_path, group=None)
    pgid = first.pid
    try:
        second = _start(children["amp-in2-amp"], tmp_path, group=pgid)
        procs = {"amp-in1-amp": first, "amp-in2-amp": second}
        assert os.getpgid(second.pid) == pgid, "both in one process group"
        _wait(lambda: _ready(server, entries), "both Carlas' ports and OSC")
        assert amp_group.port_problems(entries, _ports(server)) == []
        assert _osc(entries, procs) == []
        for entry in entries:
            _replay_amp(entry["values"], port=entry["osc_port"], engine=entry["engine"])

        first.kill()
        first.wait(timeout=10)
        _wait(lambda: not any(p.startswith("NAM-in1-amp:") for p in _ports(server)), "the first amp's ports to go")
        assert amp_group.port_problems(entries[1:], _ports(server)) == []
        assert _osc(entries[1:], {"amp-in2-amp": second}) == [], "the other plays on, its port its own"
        assert second.poll() is None
    finally:
        _stop_group(pgid)


def test_a_carla_given_a_name_and_port_already_taken_is_caught_by_the_checks(server, amps):
    """The clash the spike measured: Carla neither refuses nor says. A second
    Carla planned as in1-amp's, started while the first runs, comes up under
    another name or port, and the checks say so of it."""
    entries, children, tmp_path = amps
    first = _start(children["amp-in1-amp"], tmp_path, group=None)
    pgid = first.pid
    try:
        _wait(lambda: _ready(server, entries[:1]), "the first Carla")
        before = _ports(server)
        clash = _start(children["amp-in1-amp"], tmp_path, group=pgid)
        _wait(lambda: len(_ports(server) - before) >= 2, "the second Carla's ports")
        assert _osc(entries[:1], {"amp-in1-amp": clash}), "its OSC port is the first's, not its own"
        new = _ports(server) - before
        assert not ({"NAM-in1-amp:Input", "NAM-in1-amp:Output"} & new), (
            f"JACK gave the second the same names: {sorted(new)}")
    finally:
        _stop_group(pgid)


def test_a_channel_carla_started_again_from_its_plan_gets_its_own_names_and_port_back(server, amps):
    """#128 part 4: `Supervisor.restart_channel_amp` starts a channel's Carla
    again from its plan, the command and environment `up` gave it. Here a
    plan's Carla is started by `_start`, not by `rig.start_child`: the
    plan's command less its `pw-jack`, with the child's environment
    (`child_environment`), against this test's JACK server. Killed and
    started again so while the other plays, it comes back as itself: its
    client's ports, its OSC port held by it, and nothing of the other moved.
    Not shown: `rig.start_child` itself, and the supervisor's steps around
    it (dry links, qpwgraph's links), which are test_supervisor.py's, with a
    stand-in Carla."""
    entries, children, tmp_path = amps
    first = _start(children["amp-in1-amp"], tmp_path, group=None)
    pgid = first.pid
    try:
        second = _start(children["amp-in2-amp"], tmp_path, group=pgid)
        _wait(lambda: _ready(server, entries), "both Carlas' ports and OSC")
        first.kill()
        first.wait(timeout=10)
        _wait(lambda: not any(p.startswith("NAM-in1-amp:") for p in _ports(server)), "the first amp's ports to go")
        again = _start(children["amp-in1-amp"], tmp_path, group=pgid)
        _wait(lambda: _ready(server, entries), "the restarted Carla's ports and OSC")
        procs = {"amp-in1-amp": again, "amp-in2-amp": second}
        assert amp_group.port_problems(entries, _ports(server)) == []
        assert _osc(entries, procs) == [], "each OSC port held by its own Carla"
        _replay_amp(entries[0]["values"], port=entries[0]["osc_port"], engine=entries[0]["engine"])
        assert second.poll() is None and again.poll() is None
    finally:
        _stop_group(pgid)


def test_a_channel_carla_started_again_on_a_new_project_loads_its_new_model_under_its_own_names(server, amps):
    """#128 part 5: a model change of one channel's amp rewrites that
    channel's planned project (`amp.carla_project` of the new model, under
    its plugin name) and starts its Carla again from its plan. Started so,
    it comes back as itself, names and OSC port, with the other playing on.
    Not shown: that the new model is the one heard, or the supervisor's
    steps around it (test_supervisor.py, with a stand-in Carla)."""
    entries, children, tmp_path = amps
    first = _start(children["amp-in1-amp"], tmp_path, group=None)
    pgid = first.pid
    try:
        second = _start(children["amp-in2-amp"], tmp_path, group=pgid)
        _wait(lambda: _ready(server, entries), "both Carlas' ports and OSC")
        project = Path(children["amp-in1-amp"]["command"][-1])
        new = tmp_path / "amp" / "models" / "Changed.nam"
        shutil.copy(MODEL, new)
        first.kill()
        first.wait(timeout=10)
        _wait(lambda: not any(p.startswith("NAM-in1-amp:") for p in _ports(server)), "the first amp's ports to go")
        project.write_text(amp.carla_project(new, entries[0]["client"]))
        again = _start(children["amp-in1-amp"], tmp_path, group=pgid)
        _wait(lambda: _ready(server, entries), "the restarted Carla's ports and OSC")
        assert amp_group.port_problems(entries, _ports(server)) == []
        assert _osc(entries, {"amp-in1-amp": again, "amp-in2-amp": second}) == []
        assert str(new) in project.read_text()
        assert second.poll() is None and again.poll() is None
    finally:
        _stop_group(pgid)
