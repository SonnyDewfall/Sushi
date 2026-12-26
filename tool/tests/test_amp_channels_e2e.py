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

A grouped rig (#416's recording groups) is heard too: the links its amp
patchbay names are made by hand, both NAMs are played through, and what
reached each Sushi input is rendered through the compiled rig on Sushi's
offline frontend, so each group's stem is measured.

What it does not: PipeWire, `pw-jack` and qpwgraph, which CI lacks (the
links are made here, not by qpwgraph); Sushi on the same graph as the
Carlas; and real time.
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


# --- a grouped rig with two channel amps (#128 with #416's recording groups) --------

ROOT_DIR = Path(__file__).resolve().parents[2]
SUSHI_BIN = ROOT_DIR / "sushi"
SR = 48000
TAKE_S = 2.0
# What each socket plays: input 1 and input 2 at frequencies of their own, so
# each NAM's output, and each stem, says which socket it came from.
SOCKETS = {"capture_AUX0": 220.0, "capture_AUX1": 330.0}
TAKES = 3
FREEWHEEL_TIMEOUT_S = 10.0
# A copy, or the same sums in another order, to float32 rounding (as
# test_recording_groups.py's EXACT).
EXACT = 1e-6
STANDIN = "standin"


def _grouped_two_amps(tmp_path: Path):
    """two-amps.yaml with #416's recording groups: in1-amp in group a, in2-amp
    in group b, in1-dry in none, heard through the master alone. Compiled,
    its base patchbay written for the frozen machine as `up` writes it, and
    `amp.prepare` run on both, each model the test model. `(config, the
    channel amps, the amp patchbay's links, the planned children)`."""
    import json

    import yaml
    from rig_fixtures import FROZEN_MACHINE

    from sushi_rig.machine import MachineSpec
    from sushi_rig.patchbay import parse_patchbay, patchbay_for
    from sushi_rig.rigfile import compile_rig, parse_rig

    raw = yaml.safe_load(FROZEN_TWO_AMPS.read_text())
    raw["recording"] = {"groups": ["a", "b"]}
    for channel in raw["channels"]:
        channel.update({"in1-amp": {"group": "a"}, "in2-amp": {"group": "b"}}.get(channel["name"], {}))
    rig = parse_rig(raw)
    config = emit_rig(rig)
    (tmp_path / "config.json").write_text(json.dumps(config))
    (tmp_path / "amp" / "models").mkdir(parents=True)
    for entry in config["_amps"]:
        shutil.copy(MODEL, tmp_path / entry["model"])
    base = tmp_path / "rig.qpwgraph"
    base.write_text(patchbay_for(compile_rig(rig)[0], MachineSpec.load(FROZEN_MACHINE), None)[0])
    prepared = amp.prepare(tmp_path / "config.json", tmp_path, tmp_path / "run", base=base,
                           machine_file=FROZEN_MACHINE)
    assert not prepared.get("warnings"), prepared.get("warnings")
    links = parse_patchbay(prepared["patchbay"].read_text())
    plan = plan_children(tmp_path, tmp_path / "config.json", channel_amps=prepared["amps"])
    return config, prepared["amps"], links, {child["name"]: child for child in plan}


class Standin:
    """The interface and Sushi both, as one JACK client, so what is played
    and what is recorded are in the same process cycles: each link of the
    amp patchbay is made as written, with every port of a node that is not
    a NAM put on this client by its own port name. Plays each socket's sine
    and records every Sushi input, in freewheel, taken again on an xrun
    there (as test_amp_e2e.py's `Player`)."""

    def __init__(self, links) -> None:
        import threading

        import numpy as np

        from sushi_rig.signals import sine

        self.client = jack.Client(STANDIN, servername=SERVER, no_start_server=True)
        self.links = []
        outs, ins = {}, {}
        for link in links:
            ends = []
            for port, table, register in ((link.out_port, outs, self.client.outports.register),
                                          (link.in_port, ins, self.client.inports.register)):
                if port.split(":", 1)[0].startswith(amp.CLIENT_PREFIX):
                    ends.append(port)
                    continue
                name = port.split(":", 1)[1]
                if name not in table:
                    table[name] = register(name)
                ends.append(f"{STANDIN}:{name}")
            self.links.append(tuple(ends))
        self.outs, self.ins = outs, ins
        n = int(SR * TAKE_S)
        self.signals = {name: sine(SR, TAKE_S, SOCKETS[name], -12.0)[:, 0].astype(np.float32) if name in SOCKETS
                        else np.zeros(n, dtype=np.float32) for name in outs}
        self.recorded = {name: np.zeros(n, dtype=np.float32) for name in ins}
        self.n, self.at, self.playing = n, 0, False
        self.done, self.started, self.stopped = threading.Event(), threading.Event(), threading.Event()
        self.freewheeling, self.freewheel_xruns = False, 0
        self.client.set_process_callback(self._process)
        self.client.set_xrun_callback(self._xrun)
        self.client.set_freewheel_callback(self._freewheel)

    def _xrun(self, delayed_usecs: float) -> None:
        if self.freewheeling:
            self.freewheel_xruns += 1

    def _freewheel(self, starting: bool) -> None:
        self.freewheeling = starting
        (self.started if starting else self.stopped).set()

    def _process(self, frames: int) -> None:
        if not self.playing:
            for port in self.outs.values():
                port.get_array()[:] = 0.0
            return
        at, n = self.at, min(frames, self.n - self.at)
        for name, port in self.outs.items():
            out = port.get_array()
            out[:n] = self.signals[name][at:at + n]
            out[n:] = 0.0
        for name, port in self.ins.items():
            self.recorded[name][at:at + n] = port.get_array()[:n]
        self.at = at + n
        if self.at >= self.n:
            self.playing = False
            self.done.set()

    def missing(self):
        return [(a, b) for a, b in self.links if b not in {p.name for p in self.client.get_all_connections(a)}]

    def link(self) -> None:
        """Every link made and still there half a second later; retried, as
        `Player.link` is, for a Carla port registered but not yet active."""
        deadline = time.monotonic() + STARTUP_TIMEOUT_S
        while True:
            for a, b in self.missing():
                try:
                    self.client.connect(a, b)
                except jack.JackError:
                    pass
            time.sleep(0.5)
            if not self.missing():
                return
            assert time.monotonic() < deadline, f"could not link {self.missing()}"

    def take(self):
        for _ in range(TAKES):
            self.at = 0
            self.done.clear()
            self.started.clear()
            self.client.set_freewheel(True)
            try:
                assert self.started.wait(FREEWHEEL_TIMEOUT_S), "the JACK server never entered freewheel"
                before = self.freewheel_xruns
                self.playing = True
                finished = self.done.wait(TAKE_S * 10)
            finally:
                self.playing = False
                self.stopped.clear()
                self.client.set_freewheel(False)
            assert self.stopped.wait(FREEWHEEL_TIMEOUT_S), "the JACK server never left freewheel"
            assert finished, "the JACK server stopped running the take's cycles"
            assert not self.missing(), f"links went during the take: {self.missing()}"
            if self.freewheel_xruns == before:
                return {name: values.astype("float64") for name, values in self.recorded.items()}
        raise AssertionError(f"an xrun in every take ({TAKES} taken), in freewheel")


def _offline_view(config: dict, sides: dict[str, int], bus: int) -> dict:
    """What engine bus `bus` carries, as the offline frontend can render it
    (test_recording_groups.py's `view`): its tracks moved to bus 0, every
    other track's output taken away, every send still running, each channel
    in `sides` fed from that offline side and every other input left
    unfed."""
    import copy

    out = copy.deepcopy(config)
    for track in out["tracks"]:
        if track["name"] in sides:
            track["inputs"] = [{"engine_channel": sides[track["name"]], "track_channel": 0},
                               {"engine_channel": sides[track["name"]], "track_channel": 1}]
        elif track["inputs"]:
            track["inputs"] = []
        on_bus = any(o.get("engine_bus") == bus for o in track["outputs"])
        track["outputs"] = [{"engine_bus": 0, "track_bus": 0}] if on_bus else []
    return out


def _dominant_hz(x) -> float:
    import numpy as np

    spectrum = np.abs(np.fft.rfft(x * np.hanning(len(x))))
    return float(np.fft.rfftfreq(len(x), 1 / SR)[int(np.argmax(spectrum))])


@pytest.mark.skipif(not SUSHI_BIN.exists() or not (ROOT_DIR / "plugins").is_dir(),
                    reason="needs the Sushi binary and the rig's plugins (as test_recording_groups.py's render)")
def test_a_grouped_rig_with_two_channel_amps_puts_each_amped_channel_in_its_own_groups_stem(server, tmp_path):
    """Both channel amps up as the rig starts them, on a real JACK graph
    wired as the amp patchbay `amp.prepare` wrote for a grouped rig: input 1
    into NAM-in1-amp and into in1-dry, input 2 into NAM-in2-amp, each NAM
    into its channel's Sushi input. What reached each Sushi input is then
    rendered through the compiled rig on Sushi 1.3.0's offline frontend:
    group a's stem is in1-amp alone, group b's in2-amp alone, the dry
    channel is in neither, and the master hears all three.

    Not shown: Sushi on the same JACK graph as the Carlas (the offline
    frontend has two inputs, so the Sushi inputs are fed in renders of two
    at a time, from what the take recorded); PipeWire, `pw-jack` and
    qpwgraph (the links are made here, from the patchbay qpwgraph would
    load); real time."""
    np = pytest.importorskip("numpy")
    from sushi_rig.render import Stimulus, render_offline

    config, entries, links, children = _grouped_two_amps(tmp_path)
    tracks = {t["name"]: t for t in config["tracks"]}
    assert [t["name"] for t in config["tracks"]][-3:] == ["group_a", "group_b", "master"]
    inputs = {name: f"audio_input_{tracks[name]['inputs'][0]['engine_channel']}"
              for name in ("in1-amp", "in1-dry", "in2-amp")}
    feeds = {(l.out_port, l.in_port) for l in links}
    for entry in entries:
        assert (f"{entry['client']}:Output", f"sushi:{inputs[entry['channel']]}") in feeds, \
            f"the amp patchbay does not feed {entry['client']} into its channel's Sushi input"

    first = _start(children["amp-in1-amp"], tmp_path, group=None)
    pgid = first.pid
    standin = None
    try:
        _start(children["amp-in2-amp"], tmp_path, group=pgid)
        _wait(lambda: _ready(server, entries), "both Carlas' ports and OSC")
        for entry in entries:
            _replay_amp(entry["values"], port=entry["osc_port"], engine=entry["engine"])
        standin = Standin(links)
        standin.client.activate()
        standin.link()
        recorded = standin.take()
    finally:
        if standin is not None:
            standin.client.deactivate()
            standin.client.close()
        _stop_group(pgid)

    steady = slice(SR // 2, SR * 3 // 2)
    heard = {name: recorded[port] for name, port in inputs.items()}
    for name, hz in (("in1-amp", 220.0), ("in1-dry", 220.0), ("in2-amp", 330.0)):
        x = heard[name][steady]
        assert np.max(np.abs(x)) > 1e-3, f"{name}'s Sushi input is silent"
        assert abs(_dominant_hz(x) - hz) < 5, f"{name}'s Sushi input is not its own socket's ({_dominant_hz(x)} Hz)"
    assert np.max(np.abs(heard["in1-amp"][steady] - heard["in1-dry"][steady])) > 1e-3, \
        "in1-amp's input is the dry socket's: it did not go through its NAM"

    class Fed(Stimulus):
        def __init__(self, left, right):
            super().__init__(duration_s=TAKE_S)
            object.__setattr__(self, "fed", np.stack([left, right], axis=1))

        def render(self, sample_rate):
            return self.fed

    silence = np.zeros(int(SR * TAKE_S))
    renders: dict = {}

    def render(name, sides, bus, left, right):
        path = tmp_path / f"{name}.json"
        path.write_text(__import__("json").dumps(_offline_view(config, sides, bus)))
        renders[name] = render_offline(path, ROOT_DIR, tmp_path / name, stimulus=Fed(left, right),
                                       sushi_bin=str(SUSHI_BIN))["rendered"]
        return renders[name]

    amped = {"in1-amp": 0, "in2-amp": 1}
    one, two = heard["in1-amp"], heard["in2-amp"]
    peak = lambda x: float(np.max(np.abs(x)))  # noqa: E731
    a = render("a", amped, 1, one, two)
    b = render("b", amped, 2, one, two)
    assert peak(a) > 1e-3 and peak(b) > 1e-3, "a group's stem is silent"
    assert peak(a - render("a_in1_alone", amped, 1, one, silence)) < EXACT, "group a's stem has in2-amp in it"
    assert peak(b - render("b_in2_alone", amped, 2, silence, two)) < EXACT, "group b's stem has in1-amp in it"
    assert abs(_dominant_hz(a[steady, 0]) - 220) < 5 and abs(_dominant_hz(b[steady, 0]) - 330) < 5
    master = render("master", amped, 0, one, two)
    for alone, left, right in (("master_in1_alone", one, silence), ("master_in2_alone", silence, two)):
        assert peak(master - render(alone, amped, 0, left, right)) > 1e-3, f"the master does not hear both: {alone}"
    # in1-dry fed, against the same render with nothing fed: a plugin fed
    # silence can still put out a denormal guard's 1e-37 (seen here), which
    # is no channel's sound.
    dry = {"in1-dry": 0}
    for bus, group in ((1, "a"), (2, "b")):
        unfed = render(f"{group}_unfed", {}, bus, silence, silence)
        fed = render(f"{group}_dry", dry, bus, heard["in1-dry"], silence)
        assert peak(unfed) < EXACT, f"group {group}'s stem is not silent with nothing fed"
        assert peak(fed - unfed) == 0.0, f"group {group}'s stem has in1-dry in it, which is in no group"
    assert peak(render("master_dry", dry, 0, heard["in1-dry"], silence)) > 1e-3, "the master does not hear in1-dry"
