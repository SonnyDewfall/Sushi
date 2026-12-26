"""The amp end to end (#212): a sine through Carla hosting NAM, as the rig
runs it, and what comes out is amped.

Everything else about the amp is tested pure (tests/test_amp.py, the fake
Carlas of tests/carla_fake.py). This is the one place a real Carla loads a
real NAM, on a real JACK graph, and the sound is measured. CI's container has
all three (ci/Dockerfile: Ubuntu's `carla` and `jackd2`, NAM built from a
pinned tag by scripts/build-nam.sh, with NAM Core's small MIT-licensed
example model), so here nothing skips; the rig-container job fails on any
skip, so an image that lost one of them fails rather than going green.

What runs is the rig's own code wherever the rig has code for it:

- `amp.prepare` writes the Carla project and the amp's patchbay from a config
  with an `_amp` section and a base patchbay, as `up` does;
- Carla is started with the command and environment the supervisor plans
  for it (`rig.plan_children`, `rig.child_environment`), less `pw-jack`,
  since here the server is a jackd;
- the links are the amp patchbay's, read with `patchbay.parse_patchbay`, so
  the port names `amp.AMP_INPUT` / `amp.AMP_OUTPUT` are held to the ones
  Carla really registers;
- the knobs are set by `rig._replay_amp`, over Carla's OSC, as `up` replays
  them, so `amp.PARAMETER_INDEX` is held to Carla's real numbering;
- the verdicts are selftest's (`selftest.level_findings`,
  `selftest.nonlinearity_findings`), the rig's own "is the amp modelling
  anything", here run against a real NAM for the first time.

The graph: a JACK client named `sushi` stands in for Sushi and the guitar
both. Its `guitar` port feeds its `audio_input_0` in the base patchbay, the
way the interface's capture port feeds Sushi's first input; `amp_patchbay`
redirects that link through the amp. A second link from `guitar` to the
client's `dry` port is not one the amp takes (it does not lead into a Sushi
input), so it records the dry signal in the same cycles as the wet one.
Each take is played in JACK's freewheel mode, so that a loaded machine
cannot make a cycle miss its clock (`TAKES`).

What it does not cover: real time. A take runs as fast as the clients
allow, not on the clock, so this says what the amp does to the sound, not
whether the rig keeps up. Nor Sushi. The amp's output here goes into the stand-in,
not into Sushi; Sushi's half is every other slow test. Nor PipeWire, `pw-jack`
or qpwgraph, which the rig machine has and CI does not: the links are made
by this test from the patchbay file, not by qpwgraph loading it.
"""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import threading
import time
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
try:
    import jack
except (ImportError, OSError) as exc:  # OSError: libjack missing (test_capture_jack.py)
    pytest.skip(f"needs the capture extra and libjack ({exc})", allow_module_level=True)
pytest.importorskip("pythonosc")

from sushi_rig import amp, selftest  # noqa: E402
from sushi_rig.analysis import band_energies, harmonic_distortion, rms_dbfs  # noqa: E402
from sushi_rig.patchbay import parse_patchbay  # noqa: E402
from sushi_rig.rig import _replay_amp, child_environment, plan_children  # noqa: E402
from sushi_rig.signals import sine  # noqa: E402

# Where ci/Dockerfile puts what scripts/build-nam.sh makes. Elsewhere, point
# these at a build of your own: SUSHI_RIG_NAM=DIR, DIR as the script was given.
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

SR = 48000
QUANTUM = 256
F0 = selftest.DEFAULT_FUNDAMENTAL_HZ   # 220 Hz, the sine selftest measures the amp with
LEVEL_DBFS = -12.0
TAKE_S = 2.0
# Measured from here on, past the start of the take: the links are made
# before it starts, but NAM's and the parameters' smoothing get time to settle.
STEADY_FROM_S = 0.5
STEADY_S = 1.0

STARTUP_TIMEOUT_S = 30.0
# The dummy jackd runs without realtime scheduling, and under load a client
# misses its cycle ("XRun: client = NAM was not finished" in its log): that
# cycle's audio is then not what was played, and what is measured is the
# machine, not the amp. So a take is played in JACK's freewheel mode, where
# the server runs each cycle when every client has finished the last one,
# with no clock to miss. An xrun reported while freewheeling still makes the
# take be taken again, up to this many times in all.
TAKES = 3
# How long to wait for the server to say it has entered or left freewheel.
FREEWHEEL_TIMEOUT_S = 10.0
SERVER = f"amp-e2e-{os.getpid()}"

# The stand-in client and its ports. `sushi`, so that `amp_patchbay` (which
# redirects links into `sushi:audio_input_*`) treats it as Sushi.
CLIENT = "sushi"
GUITAR = f"{CLIENT}:guitar"
WET = f"{CLIENT}:audio_input_0"
DRY = f"{CLIENT}:dry"

BASE_PATCHBAY = f"""<!DOCTYPE patchbay>
<patchbay version="0.9.2" name="amp-e2e">
 <items>
  <item node-type="pipewire" port-type="pipewire-audio">
   <output node="{CLIENT}" port="{GUITAR}"/>
   <input node="{CLIENT}" port="{WET}"/>
  </item>
  <item node-type="pipewire" port-type="pipewire-audio">
   <output node="{CLIENT}" port="{GUITAR}"/>
   <input node="{CLIENT}" port="{DRY}"/>
  </item>
 </items>
</patchbay>
"""


def _env() -> dict[str, str]:
    env = dict(os.environ)
    env["JACK_DEFAULT_SERVER"] = SERVER
    # jackd reserves its audio device through D-Bus, and a container has no
    # D-Bus session. Whether the dummy driver, which has no device, needs
    # this was not checked; it is set so that cannot matter.
    env["JACK_NO_AUDIO_RESERVATION"] = "1"
    # As the supervisor sets it for every child: the amp's tree alone.
    env["LV2_PATH"] = str(NAM_LV2)
    return env


def _stop(process: subprocess.Popen) -> None:
    """By its own pid, which this module started; never by name."""
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=10)


def _stop_carla(carla: subprocess.Popen) -> None:
    """Stopped, and its OSC port given up, before the next one starts."""
    _stop(carla)
    deadline = time.monotonic() + 10
    while _osc_port_open() and time.monotonic() < deadline:
        time.sleep(0.1)


def _osc_port_open() -> bool:
    try:
        with socket.create_connection(("127.0.0.1", amp.CARLA_OSC_PORT), timeout=0.2):
            return True
    except OSError:
        return False


class Player:
    """The stand-in: plays the sine out of `guitar`, records `audio_input_0`
    (through the amp) and `dry` in the same process cycles, in freewheel,
    and counts the xruns the server reports while it freewheels."""

    def __init__(self) -> None:
        self.client = jack.Client(CLIENT, servername=SERVER, no_start_server=True)
        self.out = self.client.outports.register("guitar")
        self.wet_in = self.client.inports.register("audio_input_0")
        self.dry_in = self.client.inports.register("dry")
        self.signal = sine(SR, TAKE_S, F0, LEVEL_DBFS)[:, 0].astype(np.float32)
        self.wet = np.zeros_like(self.signal)
        self.dry = np.zeros_like(self.signal)
        self.at = 0
        self.playing = False
        self.done = threading.Event()
        self.links: list[tuple[str, str]] = []
        self.xruns = 0            # all the server reported
        self.freewheel_xruns = 0  # those reported while it freewheeled
        self.retakes = 0
        self.freewheeling = False
        self.started = threading.Event()
        self.stopped = threading.Event()
        self.client.set_process_callback(self._process)
        self.client.set_xrun_callback(self._xrun)
        self.client.set_freewheel_callback(self._freewheel)

    # Both are called on the client's one notification thread, in the order
    # the server sent them: an xrun in the last freewheeling cycle is told
    # before the server says it has left freewheel.
    def _xrun(self, delayed_usecs: float) -> None:
        self.xruns += 1
        if self.freewheeling:
            self.freewheel_xruns += 1

    def _freewheel(self, starting: bool) -> None:
        self.freewheeling = starting
        (self.started if starting else self.stopped).set()

    def _process(self, frames: int) -> None:
        out = self.out.get_array()
        if not self.playing:
            out[:] = 0.0
            return
        at, n = self.at, min(frames, len(self.signal) - self.at)
        out[:n] = self.signal[at:at + n]
        out[n:] = 0.0
        self.wet[at:at + n] = self.wet_in.get_array()[:n]
        self.dry[at:at + n] = self.dry_in.get_array()[:n]
        self.at = at + n
        if self.at >= len(self.signal):
            self.playing = False
            self.done.set()

    def missing(self) -> list[tuple[str, str]]:
        return [(out, into) for out, into in self.links
                if into not in {p.name for p in self.client.get_all_connections(out)}]

    def link(self, links: list[tuple[str, str]]) -> None:
        """Each link made, and still there half a second later.

        Retried because jackd refuses (-1) a link to a port whose client has
        registered it but not yet activated, and `_wait_for_amp` waits only
        for Carla's ports to be registered. That is this harness's own
        race: on the rig the amp's links are qpwgraph's. A link that keeps
        failing still fails the test, after the timeout."""
        self.links = list(links)
        deadline = time.monotonic() + STARTUP_TIMEOUT_S
        while True:
            for out, into in self.missing():
                try:
                    self.client.connect(out, into)
                except jack.JackError:
                    pass
            time.sleep(0.5)
            missing = self.missing()
            if not missing:
                return
            assert time.monotonic() < deadline, f"could not link {missing}"

    def take(self) -> tuple["np.ndarray", "np.ndarray"]:
        """`(dry, wet)`, the steady part of one take, played in freewheel
        with no xrun reported while it freewheeled.

        A take with one is taken again, up to `TAKES` in all; the test fails
        if every one had one. The xruns the dummy driver reports as it
        leaves freewheel and catches up with its clock are outside the take
        and do not count. Nothing is loosened: a take is measured as before."""
        for _ in range(TAKES):
            self.at = 0
            self.done.clear()
            self.started.clear()
            self.client.set_freewheel(True)
            try:
                assert self.started.wait(FREEWHEEL_TIMEOUT_S), "the JACK server never entered freewheel"
                before = self.freewheel_xruns
                self.playing = True
                finished = self.done.wait(TAKE_S * 5)
            finally:
                self.playing = False
                self.stopped.clear()
                self.client.set_freewheel(False)
            assert self.stopped.wait(FREEWHEEL_TIMEOUT_S), "the JACK server never left freewheel"
            assert finished, "the JACK server stopped running the take's cycles"
            assert not self.missing(), f"links went during the take: {self.missing()}"
            if self.freewheel_xruns == before:
                steady = slice(int(STEADY_FROM_S * SR), int((STEADY_FROM_S + STEADY_S) * SR))
                return self.dry[steady].astype(np.float64), self.wet[steady].astype(np.float64)
            self.retakes += 1
            print(f"amp-e2e: {self.freewheel_xruns - before} xrun(s) in a take; taking it again", flush=True)
        raise AssertionError(f"an xrun in every take ({TAKES} taken), in freewheel: the JACK server "
                             f"is missing its cycles; {self.freewheel_xruns} so far")

def _close(player: "Player | None") -> None:
    """The stand-in's JACK client closed, whether or not it was activated."""
    if player is None:
        return
    try:
        player.client.deactivate()
    finally:
        player.client.close()


@pytest.fixture(scope="module")
def jack_server(tmp_path_factory):
    log = tmp_path_factory.mktemp("jackd") / "jackd.log"
    with open(log, "w") as out:
        server = subprocess.Popen(
            [JACKD, "--no-realtime", "-n", SERVER, "-d", "dummy", "-r", str(SR), "-p", str(QUANTUM)],
            stdout=out, stderr=subprocess.STDOUT, env=_env(),
        )
    try:
        deadline = time.monotonic() + STARTUP_TIMEOUT_S
        while True:
            assert server.poll() is None, f"jackd exited: {log.read_text()[-2000:]}"
            try:
                jack.Client("amp-e2e-probe", servername=SERVER, no_start_server=True).close()
                break
            except jack.JackError:
                assert time.monotonic() < deadline, f"jackd never answered: {log.read_text()[-2000:]}"
                time.sleep(0.1)
        yield
    finally:
        _stop(server)


def _start_carla(project: Path, workdir: Path) -> subprocess.Popen:
    # Carla's OSC port is fixed (amp.CARLA_OSC_PORT), and `_replay_amp` would
    # talk to whichever Carla holds it: a second one here would be set while
    # this one was measured.
    assert not _osc_port_open(), (
        f"something already holds Carla's OSC port {amp.CARLA_OSC_PORT}; this test "
        "would set that Carla's knobs, not its own"
    )
    # The supervisor's own plan for the amp, less `pw-jack`: on the rig that
    # puts PipeWire's libjack in front, and here the server is a jackd.
    child = next(c for c in plan_children(workdir, workdir / "config.json", amp_project=project)
                 if c["name"] == "amp")
    assert child["command"][:2] == ["pw-jack", "carla"], child["command"]
    log = workdir / "carla.log"
    with open(log, "w") as out:
        # cwd: Carla links the model into ./Carla/<plugin>/ beside where it runs.
        return subprocess.Popen([CARLA, *child["command"][2:]], cwd=workdir,
                                stdout=out, stderr=subprocess.STDOUT,
                                env=child_environment(_env(), child))


def _wait_for_amp(carla: subprocess.Popen, player: Player, log: Path) -> None:
    deadline = time.monotonic() + STARTUP_TIMEOUT_S
    while True:
        assert carla.poll() is None, f"Carla exited: {log.read_text()[-2000:]}"
        names = {p.name for p in player.client.get_ports(is_audio=True)}
        if {amp.AMP_INPUT, amp.AMP_OUTPUT} <= names and _osc_port_open():
            return
        assert time.monotonic() < deadline, (
            f"Carla never registered {amp.AMP_INPUT} and {amp.AMP_OUTPUT} with its OSC "
            f"port open; ports seen: {sorted(names)}; log: {log.read_text()[-2000:]}"
        )
        time.sleep(0.1)


@pytest.fixture(scope="module")
def prepared(tmp_path_factory):
    """`amp.prepare`'s files for a config whose amp is the test model."""
    root = tmp_path_factory.mktemp("rig")
    config = root / "config.json"
    config.write_text(json.dumps(amp.write_amp({"tracks": []}, str(MODEL), dict(amp.DEFAULTS))))
    base = root / "rig.qpwgraph"
    base.write_text(BASE_PATCHBAY)
    # No machine file, so the amp takes whatever feeds Sushi's first input
    # (`amp.guitar_port`'s fallback): here the stand-in's guitar port.
    run = amp.prepare(config, root, root / "runtime", base=base, machine_file=root / "none.yaml")
    assert run.get("warnings") == [], run
    return run


@pytest.fixture(scope="class")
def amped(jack_server, prepared, tmp_path_factory):
    """A running Carla with the model, wired by the amp's patchbay, and the
    stand-in that plays through it."""
    workdir = tmp_path_factory.mktemp("carla")
    player = carla = None
    try:
        player = Player()
        carla = _start_carla(prepared["project"], workdir)
        player.client.activate()
        _wait_for_amp(carla, player, workdir / "carla.log")
        player.link([(l.out_port, l.in_port) for l in parse_patchbay(prepared["patchbay"].read_text())])
        yield player
    finally:
        _close(player)
        if carla is not None:
            _stop_carla(carla)


def _knobs(**values: float) -> None:
    """Every knob, from the amp's defaults, as `up` replays a config's."""
    _replay_amp({**amp.DEFAULTS, **values})
    # UDP: sent is not applied. A few cycles for Carla to take the messages;
    # the take's settling time covers NAM's own smoothing.
    time.sleep(0.2)


def _probe(dry, wet) -> selftest.Probe:
    return selftest.Probe(name="amp", injected=dry, returned=wet, sample_rate=SR)


def test_the_amp_patchbay_puts_the_amp_between_the_guitar_and_sushi(prepared):
    """The wiring the rest of this file plays through: what `amp_patchbay`
    made of the base, read back as links."""
    links = {(l.out_port, l.in_port) for l in parse_patchbay(prepared["patchbay"].read_text())}
    assert links == {(GUITAR, amp.AMP_INPUT), (amp.AMP_OUTPUT, WET), (GUITAR, DRY)}


class TestWithTheModel:
    """One Carla with the model for these, stopped before the control below
    starts its own: there is one OSC port (`_start_carla`)."""

    def test_what_comes_out_of_the_amp_is_amped(self, amped):
        """The model is running: finite, not silent, a different level, and
        harmonics the dry sine does not have, judged as selftest judges the rig."""
        _knobs()
        dry, wet = amped.take()
        sent = amped.signal[int(STEADY_FROM_S * SR):int((STEADY_FROM_S + STEADY_S) * SR)]
        assert np.array_equal(dry, sent.astype(np.float64)), "the dry link is not the signal sent"

        levels = selftest.measure_levels(_probe(dry, wet))
        assert selftest.level_findings(levels) == [], str(levels)   # finite, arrived, not silent
        assert np.isfinite(wet).all()
        change = rms_dbfs(wet) - rms_dbfs(dry)
        # The test model at its default knobs measured -19.6 dB (2026-12-24).
        assert abs(change) > 3.0, f"the amp left the level where it was: {change:+.2f} dB"

        nonlinear = selftest.measure_nonlinearity(_probe(dry, wet), fundamental_hz=F0)
        assert selftest.nonlinearity_findings(nonlinear) == [], (
            f"THD in {nonlinear.injected.thd_percent:.3f} %, out {nonlinear.returned.thd_percent:.3f} %")

        # The spectrum changed shape, not only level: above the fundamental's band
        # the dry sine has next to nothing, and the amp's harmonics are there.
        # Taken relative to the fundamental's band, so a plain gain cannot pass.
        bands_dry, bands_wet = band_energies(dry, SR), band_energies(wet, SR)
        home = next(i for i, b in enumerate(bands_dry) if b.low_hz <= F0 < b.high_hz)
        shift = [
            (w.level_dbfs - bands_wet[home].level_dbfs) - (d.level_dbfs - bands_dry[home].level_dbfs)
            for d, w in zip(bands_dry, bands_wet)
        ]
        above = shift[home + 1:]
        assert max(above) > 20.0, f"no band above {F0:g} Hz rose against the fundamental: {shift}"

    def test_output_level_sent_as_up_sends_it_moves_the_amp_by_its_db(self, amped):
        """`rig._replay_amp` reaches the real Carla, and `Output Lvl` is the
        parameter it reaches (`amp.PARAMETER_INDEX`): -20 dB is 20 dB quieter,
        and the same distortion, since it is a gain after the model."""
        _knobs()
        _, at_zero = amped.take()
        _knobs(**{"Output Lvl": -20.0})
        _, at_minus_20 = amped.take()
        _knobs()
        drop = rms_dbfs(at_minus_20) - rms_dbfs(at_zero)
        assert drop == pytest.approx(-20.0, abs=0.5)
        thd = [harmonic_distortion(x, SR, F0).thd_percent for x in (at_zero, at_minus_20)]
        assert thd[1] == pytest.approx(thd[0], rel=0.05), thd

    def test_input_level_sent_as_up_sends_it_drives_the_model_harder(self, amped):
        """`Input Lvl` is the other parameter, and it is before the model: +12 dB
        in is more distortion out, not only more level."""
        _knobs()
        _, at_zero = amped.take()
        _knobs(**{"Input Lvl": 12.0})
        _, driven = amped.take()
        _knobs()
        thd = [harmonic_distortion(x, SR, F0).thd_percent for x in (at_zero, driven)]
        assert thd[1] > 2 * thd[0], thd


def test_without_its_model_the_amp_passes_the_guitar_dry(jack_server, tmp_path):
    """The control: the failure the tests above exist to catch. A Carla whose
    NAM could not load its model registers the same ports and answers OSC, and
    passes the sine through untouched, which selftest calls linear. If this
    ever measured amped, the checks above could not tell a model from none."""
    project = tmp_path / "amp.carxp"
    project.write_text(amp.carla_project(tmp_path / "no-such-model.nam"))
    player = carla = None
    try:
        player = Player()
        carla = _start_carla(project, tmp_path)
        player.client.activate()
        _wait_for_amp(carla, player, tmp_path / "carla.log")
        player.link([(GUITAR, amp.AMP_INPUT), (amp.AMP_OUTPUT, WET), (GUITAR, DRY)])
        dry, wet = player.take()
    finally:
        _close(player)
        if carla is not None:
            _stop_carla(carla)
    nonlinear = selftest.measure_nonlinearity(_probe(dry, wet), fundamental_hz=F0)
    assert [f.check for f in selftest.nonlinearity_findings(nonlinear)] == ["linear"]
    assert rms_dbfs(wet) == pytest.approx(rms_dbfs(dry), abs=0.1)
