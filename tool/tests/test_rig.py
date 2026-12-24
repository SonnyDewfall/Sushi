"""The rig supervisor's decisions, pinned without starting anything.

Everything here runs with no audio hardware, no Sushi and no processes of the
rig's own. The parts that genuinely need a running rig are verified by hand
against real hardware, and are NOT covered here -- faking them would prove only
that the fakes were called:

- that a killed process group really does take `sushi.bin` and
  Carla and the recorder with it;
- that SIGINT is what lets Sushi release its JACK ports cleanly;
- that `up` leaves nothing holding the caller's stdout (the `| grep` hang);
- the real children themselves: Sushi's gRPC coming up and Carla's OSC replay.

What is testable offline is the logic that decides *what* to start, *whether*
to start it, *how far* to escalate when stopping and *what to say* -- plus one
test that forks a real supervisor with its children stubbed out, because the
`WARN`/`READY`/`FAIL` pipe protocol and the supervisor's `try` block are
exactly the kind of thing a mock would agree with whatever it was told.

Processes and signals are stood in for at the edges (`pid_alive`, `pgid_alive`,
`os.killpg`, `time`, `_fork_supervisor`); the state file is real, in a
temporary `XDG_RUNTIME_DIR`.
"""

from __future__ import annotations

import json
import os
import signal
from types import SimpleNamespace

import pytest

from sushi_rig.paths import checkout_root
from sushi_rig.procs import SHUTDOWN_STEPS
from sushi_rig.rig import (
    DEFAULT_CONFIG_NAME,
    QUANTUM,
    child_environment,
    format_uptime,
    plan_children,
)
from sushi_rig import amp as amp_module, procs, rig, state as state_file
from sushi_rig.state import liveness
from pathlib import Path


from rig_fixtures import FROZEN_MACHINE, FROZEN_PATCHBAY, declaring, fake_lv2_system, stand_in_plugins  # noqa: E402

ROOT = checkout_root()
CAPTURED_DUMP = (Path(__file__).parent / "fixtures" / "pw-dump-rig.json").read_text()
MACHINE = FROZEN_MACHINE  # frozen beside the capture above (rig_fixtures.py)


def test_up_warns_of_guitarixs_detune_and_brings_the_rig_up_all_the_same(tmp_path, frozen_root):
    """#423: a rig loading gx_detune is warned of on every `up` (and so in
    the agent's answer and /health), not refused."""
    out = rig.prepare_rig("electric-octave-up", frozen_root, tmp_path / "run",
                          machine_file=MACHINE, dump=CAPTURED_DUMP)
    said = [w for w in out["warnings"] if "#423" in w]
    assert len(said) == 2 and {w.split()[0] for w in said} == {"'octave_up'", "'octave_down'"}
    assert out["config"].exists()


def test_a_v2_rig_is_compiled_and_wired_from_its_own_file(tmp_path, frozen_root):
    """The committed patchbay describes the v1 layout: on guitar_vocal it would
    feed the guitar into input 1, the vocal channel under v2, and wire the
    microphone to inputs 2/3, which v2 does not read. Read off the files on
    2026-11-01. So a v2 run wires each channel from the rig and the machine
    file, through the same `patchbay_for` as `patchbay generate`, against a
    real pw-dump capture."""
    from sushi_rig.patchbay import parse_patchbay

    out = rig.prepare_rig("guitar_vocal", frozen_root, tmp_path / "run",
                          machine_file=MACHINE, dump=CAPTURED_DUMP)
    assert out["source"] == "config/rigs/guitar_vocal.yaml"
    config = json.loads(out["config"].read_text())
    assert [t["name"] for t in config["tracks"]] == ["guitar", "vocal", "tuner", "master"]
    assert config["_meta"]["source"] == "config/rigs/guitar_vocal.yaml"
    links = {(l.out_port, l.in_port) for l in parse_patchbay(out["patchbay"].read_text())}
    sushi_in = {(o, i) for o, i in links if i.startswith("sushi:audio_input")}
    assert sushi_in == {
        ("Audient iD14:capture_AUX0", "sushi:audio_input_0"),
        ("Audient iD14:capture_AUX1", "sushi:audio_input_1"),
        # The guitar's tuner (#58), at the top of the frontend, from the same port.
        ("Audient iD14:capture_AUX0", "sushi:audio_input_7"),
    }, "one link per mono source and channel: the widening happens inside Sushi, not in the patchbay"
    assert ("sushi:audio_output_0", "Audient iD14:playback_FL") in links
    assert out["warnings"] == []


def test_a_rig_with_a_midi_map_is_compiled_for_the_machines_controller(tmp_path):
    """The machine file says what the MPD218 sends; the rig names its
    controls; the compiled config carries the bindings for them: a blend's
    is the agent's (#267), on the CC the machine file gives the knob."""
    import textwrap

    root = tmp_path / "checkout"
    (root / "config" / "rigs").mkdir(parents=True)
    (root / "config" / "rigs" / "blend.yaml").write_text(textwrap.dedent("""\
        kind: rig
        schema_version: 1
        name: blend
        channels:
        - {name: clean, input: guitar-in, width: mono, chain: []}
        - {name: lead, input: guitar-in, width: mono, chain: [], level: -3}
        master: {output: monitor-out, chain: []}
        midi:
          controller: mpd218
          controls:
          - {control: knob1, blend: [clean, lead]}
        """))
    out = rig.prepare_rig("blend", root, tmp_path / "run", machine_file=MACHINE, dump=CAPTURED_DUMP)
    compiled = json.loads(out["config"].read_text())
    assert "midi" not in compiled, "a blend is no cc_mapping"
    assert [(b["sends"], b["cc"]) for b in compiled["_midi_agent"]] == [(["clean_send", "lead_send"], 3)]

    (root / "config" / "rigs" / "pedal.yaml").write_text(
        (root / "config" / "rigs" / "blend.yaml").read_text().replace("controller: mpd218", "controller: fs6")
    )
    with pytest.raises(rig.RigError, match="written for controller 'fs6', which sonny-dewfall-XPS-9320.yaml does not describe"):
        rig.prepare_rig("pedal", root, tmp_path / "run", machine_file=MACHINE, dump=CAPTURED_DUMP)


def test_a_rigs_line_on_a_switch_with_a_job_is_a_warning_of_ups_and_the_rig_still_compiles(tmp_path):
    """#266: a job always wins. A rig file whose map has a line on C (Next,
    the machine file's) still compiles, without that line, and `prepare_rig`
    returns the compiler's warning first among the start's warnings, which
    `up` says on stderr (`warning: ...`) and the agent hands the page."""
    import textwrap

    root = tmp_path / "checkout"
    (root / "config" / "rigs").mkdir(parents=True)
    machine = tmp_path / "box.yaml"
    machine.write_text(MACHINE.read_text() + (
        "  fbv:\n"
        "    type: pedal\n"
        '    port: "FBV Express Mk II:FBV Express Mk II MIDI 1"\n'
        "    channel: 0\n"
        "    controls:\n"
        "      a: {cc: 20, kind: switch, behaviour: momentary}\n"
        "      c: {cc: 22, kind: switch, behaviour: momentary, job: next}\n"))
    (root / "config" / "rigs" / "stale.yaml").write_text(textwrap.dedent("""\
        kind: rig
        schema_version: 1
        name: stale
        channels:
        - {name: clean, input: guitar-in, width: mono, chain: []}
        master: {output: monitor-out, chain: []}
        midi:
          controller: fbv
          controls:
          - {control: c, mute: clean}
          - {control: a, mute: clean}
        """))
    out = rig.prepare_rig("stale", root, tmp_path / "run", machine_file=machine, dump=CAPTURED_DUMP)
    compiled = json.loads(out["config"].read_text())
    assert [e["control"] for e in compiled["_midi_agent"]] == ["a"], "C's line is not compiled"
    assert out["warnings"][0] == (
        "stale: C is Next on every rig (its job in the machine file), so this rig's `{control: c, mute: clean}` "
        "is not used: drop the line from the rig file's midi:, or give C another job, or none, in the machine file")


def test_prepare_rig_reads_the_machine_file_once_and_says_which(tmp_path, monkeypatch):
    """The patchbay and the MIDI map both need the machine; the file is
    loaded and validated once, and the run's result names it so `up` can
    record what the running rig was compiled against (the listener's save
    check reads it back)."""
    import textwrap

    root = tmp_path / "checkout"
    (root / "config" / "rigs").mkdir(parents=True)
    (root / "config" / "rigs" / "blend.yaml").write_text(textwrap.dedent("""\
        kind: rig
        schema_version: 1
        name: blend
        channels:
        - {name: clean, input: guitar-in, width: mono, chain: []}
        - {name: lead, input: guitar-in, width: mono, chain: [], level: -3}
        master: {output: monitor-out, chain: []}
        midi:
          controller: mpd218
          controls:
          - {control: knob1, blend: [clean, lead]}
        """))
    from sushi_rig.machine import MachineSpec

    loads = []
    real_load = MachineSpec.load.__func__
    monkeypatch.setattr(MachineSpec, "load", classmethod(lambda cls, path: loads.append(path) or real_load(cls, path)))
    out = rig.prepare_rig("blend", root, tmp_path / "run", machine_file=MACHINE, dump=CAPTURED_DUMP)
    assert loads == [MACHINE]
    assert out["machine"] == MACHINE


def test_up_hands_the_supervisor_the_machine_file_the_rig_was_compiled_against(up_world, monkeypatch, tmp_path):
    """So the state file can record it. A v1 run has none to record."""
    compiled = tmp_path / "x.json"
    compiled.write_text(json.dumps({"tracks": [], "_meta": {"source": "config/rigs/x.yaml"}}))
    wired = tmp_path / "x.qpwgraph"
    wired.write_text("<patchbay/>")
    monkeypatch.setattr(rig, "prepare_rig", lambda name, root, runtime, **kw: {
        "config": compiled, "patchbay": wired, "source": "config/rigs/x.yaml", "warnings": [],
        "machine": MACHINE,
    })
    monkeypatch.setattr(rig, "plan_children", lambda *a, **kw: [])
    seen = []
    monkeypatch.setattr(rig, "_supervise", lambda launch, **kw: seen.append(launch))

    def fork(supervise):
        supervise(1)
        ready_r, ready_w = os.pipe()
        os.write(ready_w, b"READY\n")
        os.close(ready_w)
        state_file.write_state(running_state(config_name="x", rig="config/rigs/x.yaml"))
        return 4242, ready_r

    monkeypatch.setattr(rig, "_fork_supervisor", fork)
    assert rig.up("x", amp=False) == 0
    assert seen[0].machine_file == MACHINE


def test_a_rig_that_does_not_exist_is_refused_by_name(tmp_path, frozen_root):
    with pytest.raises(rig.RigError, match="no such rig"):
        rig.prepare_rig("nope", frozen_root, tmp_path, machine_file=MACHINE, dump=CAPTURED_DUMP)


def test_a_rig_without_a_machine_file_is_refused_not_half_wired(tmp_path, frozen_root):
    with pytest.raises(rig.RigError, match="machine file"):
        rig.prepare_rig("guitar_vocal", frozen_root, tmp_path,
                        machine_file=tmp_path / "missing.yaml", dump=CAPTURED_DUMP)


def test_up_on_a_v2_rig_uses_its_compiled_config_and_patchbay(up_world, monkeypatch, tmp_path):
    """`up --rig` plans the children on the compiled config and the generated
    patchbay, and tells the supervisor which rig file it came from."""
    compiled = tmp_path / "x.json"
    compiled.write_text(json.dumps({"tracks": [], "_meta": {"source": "config/rigs/x.yaml"}}))
    wired = tmp_path / "x.qpwgraph"
    wired.write_text("<patchbay/>")
    monkeypatch.setattr(rig, "prepare_rig", lambda name, root, runtime, **kw: {
        "config": compiled, "patchbay": wired, "source": "config/rigs/x.yaml", "warnings": ["w"],
        "machine": None,
    })
    seen = {}

    def plan(root, config, **kw):
        seen.update(config=config, patchbay=kw.get("patchbay"))
        return []

    monkeypatch.setattr(rig, "plan_children", plan)
    up_world.say("READY", then_write=running_state(config_name="x", rig="config/rigs/x.yaml"))
    assert rig.up("x", amp=False) == 0
    assert seen == {"config": compiled, "patchbay": wired}


def test_up_on_a_v2_rig_with_an_amp_wires_the_amp_into_the_generated_patchbay(up_world, monkeypatch, tmp_path):
    """The hazard this slice closes: the amp's patchbay used to be rewired from
    the committed file, which would feed guitar_vocal's guitar into the vocal
    channel. For a v2 run it is rewired from the generated one, and that
    rewired file is what qpwgraph loads."""
    compiled = tmp_path / "x.json"
    compiled.write_text(json.dumps({"tracks": [], "_meta": {"source": "config/rigs/x.yaml"}}))
    wired = tmp_path / "x.qpwgraph"
    wired.write_text("<patchbay/>")
    rewired = tmp_path / "rig-amp.qpwgraph"
    monkeypatch.setattr(rig, "prepare_rig", lambda name, root, runtime, **kw: {
        "config": compiled, "patchbay": wired, "source": "config/rigs/x.yaml", "warnings": [],
        "machine": tmp_path / "other-machine.yaml",
    })
    seen = {}

    def fake_prepare_amp(config, root, runtime, override, base=None, machine_file=None):
        seen["base"] = base
        # The run's machine file, not this host's: the patchbay in `base` was
        # generated from it, and the amp is wired by the guitar's port in it.
        assert machine_file == tmp_path / "other-machine.yaml"
        return {"model": "amp/models/M.nam", "values": {}, "project": tmp_path / "amp.carxp", "patchbay": rewired}

    monkeypatch.setattr("sushi_rig.amp.prepare", fake_prepare_amp)

    def plan(root, config, **kw):
        seen["patchbay"] = kw.get("patchbay")
        return []

    monkeypatch.setattr(rig, "plan_children", plan)
    up_world.say("READY", then_write=running_state(config_name="x", rig="config/rigs/x.yaml"))
    assert rig.up("x", amp=True) == 0
    assert seen == {"base": wired, "patchbay": rewired}


def test_up_says_an_amp_that_is_not_wired(up_world, monkeypatch, tmp_path, capsys):
    """`amp.prepare`'s warnings go out as the start's own: printed by `up`,
    and handed to `warn` for the agent, which returns them with its answer."""
    def unwired(config, root, runtime, override, base=None, machine_file=None):
        return {"model": "amp/models/M.nam", "values": {}, "project": tmp_path / "amp.carxp",
                "patchbay": None, "warnings": ["THE AMP IS NOT WIRED: rig-amp.qpwgraph has no link"]}

    monkeypatch.setattr("sushi_rig.amp.prepare", unwired)
    monkeypatch.setattr(rig, "plan_children", lambda root, config, **kw: [])
    up_world.say("READY", then_write=running_state())
    assert rig.up(amp=True) == 0
    assert "warning: THE AMP IS NOT WIRED: rig-amp.qpwgraph has no link" in capsys.readouterr().err

    heard = []
    rig.prepare_launch(amp=True, warn=heard.append)
    assert heard == ["THE AMP IS NOT WIRED: rig-amp.qpwgraph has no link"]


def test_a_rig_whose_amp_model_is_missing_starts_without_the_amp_on_the_dry_patchbay(
        runtime, monkeypatch, tmp_path, frozen_root):
    """The rig review of 4 Dec (B1): a model file missing at start refused
    the whole rig, so there was no sound at all. A real frozen rig with an
    amp, compiled and wired against the captured graph, with its model not
    in amp/models: the plan has no Carla, qpwgraph loads the rig's own
    patchbay (the guitar straight into Sushi), the amp is still recorded as
    asked for (a restart tries it again), and the warning says NO AMP."""
    from sushi_rig import patchbay

    monkeypatch.setattr(patchbay, "read_pw_dump", lambda *a, **k: CAPTURED_DUMP)
    monkeypatch.setattr(rig, "checkout_root", lambda: frozen_root)
    monkeypatch.setattr(rig, "port_is_open", lambda *a, **k: False)
    folder = stand_in_plugins(tmp_path / "plugins")
    monkeypatch.setattr(rig, "plugins_folder", lambda root: folder)
    present = rig.prepare_launch("electric-clean", amp=True, warn=lambda w: None, machine=str(MACHINE))
    assert [c["name"] for c in present.children if c["name"] == "amp"] == ["amp"], "with its model: Carla"
    (frozen_root / "amp" / "models" / "Neve 2.nam").unlink()
    heard: list[str] = []
    launch = rig.prepare_launch("electric-clean", amp=True, warn=heard.append, machine=str(MACHINE))
    assert [c["name"] for c in launch.children if c["name"] == "amp"] == []
    qpwgraph = rig._patchbay_in(launch.children, frozen_root)
    assert qpwgraph.name == "electric-clean.qpwgraph", "the rig's own patchbay, not the amp's"
    assert "NAM:Input" not in qpwgraph.read_text()
    assert launch.amp_requested is True and launch.amp_model is None
    [no_amp] = [w for w in heard if w.startswith("NO AMP")]
    assert "the guitar plays DRY" in no_amp and "amp model not found" in no_amp


def test_the_machine_file_is_recorded_as_an_absolute_path(tmp_path, monkeypatch):
    """The listener resolves it from its own directory, which is not where
    `up` was run: a relative path would fail every SAVE check."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / "box.yaml").write_text("x")
    assert rig._machine_record(Path("box.yaml")) == str(tmp_path / "box.yaml")
    assert rig._machine_record(None) is None


def test_a_v2_runs_artefacts_cannot_collide_with_the_state_file(tmp_path, frozen_root):
    """The state file is runtime/rig.json, so a rig called `rig` compiled into
    the runtime root would overwrite it, or be overwritten by it."""
    from sushi_rig.paths import state_path

    out = rig.prepare_rig("guitar_vocal", frozen_root, tmp_path / "run",
                          machine_file=MACHINE, dump=CAPTURED_DUMP)
    assert out["config"].parent == tmp_path / "run" / "rigs"
    assert out["config"].name != state_path().name or out["config"].parent != tmp_path / "run"


def test_the_patchbay_the_supervisor_checks_is_the_one_qpwgraph_loaded(tmp_path):
    plan = [{"name": "qpwgraph", "command": ["qpwgraph", "-a", str(tmp_path / "x.qpwgraph"), "-m"]}]
    assert rig._patchbay_in(plan, ROOT) == tmp_path / "x.qpwgraph"
    assert rig._patchbay_in([{"name": "qpwgraph", "command": ["true"]}], ROOT) == ROOT / "Patchbay" / "rig.qpwgraph"
    assert rig._patchbay_in([], ROOT) == ROOT / "Patchbay" / "rig.qpwgraph"


def test_the_planned_patchbay_is_qpwgraphs_positional_argument_wherever_a_is():
    """Review of #353: `-a` is `--activated`, a flag, not the file's option."""
    for command in (["qpwgraph", "-n", "/r/x.qpwgraph", "-a"], ["qpwgraph", "-a", "-m", "/r/x.qpwgraph"]):
        assert rig._patchbay_in([{"name": "qpwgraph", "command": command}], ROOT) == Path("/r/x.qpwgraph"), command


def test_unmade_links_are_one_loud_problem_and_an_unaskable_graph_is_said(tmp_path, monkeypatch):
    patchbay = tmp_path / "p.qpwgraph"
    patchbay.write_text(FROZEN_PATCHBAY.read_text())
    monkeypatch.setattr("sushi_rig.patchbay.read_pw_dump", lambda *a, **k: "[]")
    monkeypatch.setattr("sushi_rig.qpwgraph.wait_for_links",
                        lambda wanted, read_names, settle=0: [("Audient iD14:capture_AUX1", "sushi:audio_input_1")])
    running = {"sushi", "fmit", "qpwgraph"}
    (problem,) = rig._unmade_link_problems(patchbay, running)
    assert "1 link(s) in p.qpwgraph were not made: Audient iD14:capture_AUX1 -> sushi:audio_input_1" in problem
    assert "silent while everything looks healthy" in problem
    assert f"save {patchbay}" in problem, "a v1 run is told to fix the file qpwgraph loaded"
    (problem,) = rig._unmade_link_problems(patchbay, running, rig_run=True)
    assert "machine file" in problem, "a rig run's ports come from the machine file"

    def cannot(*a, **k):
        raise OSError("no pw-link")

    monkeypatch.setattr("sushi_rig.qpwgraph.wait_for_links", cannot)
    (problem,) = rig._unmade_link_problems(patchbay, running)
    assert "could not check" in problem and "no pw-link" in problem
    assert rig._unmade_link_problems(tmp_path / "missing.qpwgraph", running)[0].startswith("could not check")


def test_a_link_to_a_child_that_is_not_running_is_not_waited_for(tmp_path, monkeypatch):
    """A link to or from one of the rig's own processes that is not running
    was never going to be made: `up` must not wait the settle and then warn
    about it, since a child that failed to start is already reported as
    that. Every link of the committed patchbay touches Sushi."""
    patchbay = tmp_path / "p.qpwgraph"
    patchbay.write_text(FROZEN_PATCHBAY.read_text())
    monkeypatch.setattr("sushi_rig.patchbay.read_pw_dump", lambda *a, **k: "[]")
    asked = {}

    def record(wanted, read_names, settle=0):
        asked["sinks"] = {link.in_port for link in wanted}
        return []

    monkeypatch.setattr("sushi_rig.qpwgraph.wait_for_links", record)
    assert rig._unmade_link_problems(patchbay, {"qpwgraph"}) == []
    assert asked["sinks"] == set()
    rig._unmade_link_problems(patchbay, {"sushi", "qpwgraph"})
    assert "sushi:audio_input_0" in asked["sinks"], "wanted once Sushi runs"


AMP_PATCHBAY = """<patchbay name="rig" version="0.9.0"><items>
  <item><output node="iD14" port="Audient iD14:capture_AUX0"/><input node="NAM" port="NAM:Input"/></item>
  <item><output node="NAM" port="NAM:Output"/><input node="sushi" port="sushi:audio_input_0"/></item>
  <item><output node="sushi" port="sushi:audio_output_0"/><input node="iD14" port="Audient iD14:playback_FL"/></item>
</items></patchbay>"""


def test_the_amps_links_are_waited_for_while_the_amp_runs_and_not_while_it_does_not(tmp_path, monkeypatch):
    """#274: the check compared a link's node name with the children
    running, which are child names, so it worked only where the two agree,
    Sushi. `NAM` is the amp's node and never a child's name: every link to
    or from the amp was left out as a child not running, even with the amp
    up, and an amp qpwgraph did not link was said by nothing at the start.
    The node is taken to its child (`CHILD_NODES`): the amp's links are
    waited for and said while the amp runs, and left out while it does not.
    """
    patchbay = tmp_path / "p.qpwgraph"
    patchbay.write_text(AMP_PATCHBAY)
    monkeypatch.setattr("sushi_rig.patchbay.read_pw_dump", lambda *a, **k: "[]")
    asked = {}

    def record(wanted, read_names, settle=0):
        asked["links"] = {(link.out_port, link.in_port) for link in wanted}
        return []

    monkeypatch.setattr("sushi_rig.qpwgraph.wait_for_links", record)
    rig._unmade_link_problems(patchbay, {"sushi", "qpwgraph", "amp"})
    assert asked["links"] == {("Audient iD14:capture_AUX0", "NAM:Input"), ("NAM:Output", "sushi:audio_input_0"),
                              ("sushi:audio_output_0", "Audient iD14:playback_FL")}
    rig._unmade_link_problems(patchbay, {"sushi", "qpwgraph"})
    assert asked["links"] == {("sushi:audio_output_0", "Audient iD14:playback_FL")}, "no amp: not its links"
    rig._unmade_link_problems(patchbay, {"amp", "qpwgraph"})
    assert asked["links"] == {("Audient iD14:capture_AUX0", "NAM:Input")}, "no Sushi: not its links"
    monkeypatch.setattr("sushi_rig.qpwgraph.wait_for_links",
                        lambda wanted, read_names, settle=0: [("Audient iD14:capture_AUX0", "NAM:Input")])
    (problem,) = rig._unmade_link_problems(patchbay, {"sushi", "qpwgraph", "amp"}, rig_run=True)
    assert problem.startswith("1 of the amp's link(s) in p.qpwgraph were not made: "
                              "Audient iD14:capture_AUX0 -> NAM:Input. ")


def test_the_amps_links_not_made_are_said_apart_from_the_rest_and_each_once(tmp_path, monkeypatch):
    """#344's review: the amp's links not made are their own warning, so
    the agent can take it back once its wiring look finds them made (a NAM
    that registered after the settle) without losing the others; and a link
    saved under two profiles of a device is named once, not twice."""
    patchbay = tmp_path / "p.qpwgraph"
    patchbay.write_text(AMP_PATCHBAY)
    monkeypatch.setattr("sushi_rig.patchbay.read_pw_dump", lambda *a, **k: "[]")
    monkeypatch.setattr("sushi_rig.qpwgraph.wait_for_links", lambda wanted, read_names, settle=0: [
        ("Audient iD14:capture_AUX0", "NAM:Input"), ("sushi:audio_output_0", "Audient iD14:playback_FL"),
        ("sushi:audio_output_0", "Audient iD14:playback_FL")])
    others, amp = rig._unmade_link_problems(patchbay, {"sushi", "qpwgraph", "amp"}, rig_run=True)
    assert others.startswith("1 link(s) in p.qpwgraph were not made: sushi:audio_output_0 -> "
                             "Audient iD14:playback_FL. ")
    assert "NAM" not in others
    assert amp.startswith("1 of the amp's link(s) in p.qpwgraph were not made: "
                          "Audient iD14:capture_AUX0 -> NAM:Input. ")
    from sushi_rig.agent import amp_unwired_warning

    assert amp_unwired_warning(amp) and not amp_unwired_warning(others)


def _pw_link_lists(monkeypatch, listing: str, *, returncode: int = 0) -> list:
    """`pw-link -l` answering `listing`, every call recorded; any other
    command is refused, so nothing here reaches this machine's graph."""
    import subprocess as real

    asked: list = []

    def run(command, **kwargs):
        assert command == ["pw-link", "-l"], command
        asked.append(command)
        return real.CompletedProcess(command, returncode, listing, "refused (test)" if returncode else "")

    monkeypatch.setattr("sushi_rig.qpwgraph.subprocess.run", run)
    monkeypatch.setattr("sushi_rig.patchbay.read_pw_dump", lambda *a, **k: "[]")
    return asked


def test_one_look_at_the_patchbays_links_names_each_link_missing_once(tmp_path, monkeypatch):
    """B2e: `patchbay_links_now`, what the supervisor asks every few seconds
    while a rig plays. One `pw-link -l`, no settle: a link that is there
    counts, one that is not is named, and the links of a child not running
    are left out as `up` leaves them out."""
    patchbay = tmp_path / "p.qpwgraph"
    patchbay.write_text(AMP_PATCHBAY)
    made = ("NAM:Output\n  |-> sushi:audio_input_0\n"
            "sushi:audio_output_0\n  |-> Audient iD14:playback_FL\n")
    asked = _pw_link_lists(monkeypatch, made)
    assert rig.patchbay_links_now(patchbay, {"sushi", "qpwgraph"}) == {"linked": True, "missing": []}
    assert len(asked) == 1, "one look, no waiting for qpwgraph"
    asked = _pw_link_lists(monkeypatch, "NAM:Output\n  |-> sushi:audio_input_0\n")
    assert rig.patchbay_links_now(patchbay, {"sushi", "qpwgraph"}) == {
        "linked": False, "missing": [["sushi:audio_output_0", "Audient iD14:playback_FL"]]}
    assert len(asked) == 1, "a link missing is said at once, not after the start's settle"
    assert rig.patchbay_links_now(patchbay, {"sushi", "qpwgraph", "amp"}) == {
        "linked": False, "missing": [["Audient iD14:capture_AUX0", "NAM:Input"],
                                     ["sushi:audio_output_0", "Audient iD14:playback_FL"]]}


def test_a_look_at_the_links_that_cannot_be_made_says_why_and_never_raises(tmp_path, monkeypatch):
    patchbay = tmp_path / "p.qpwgraph"
    patchbay.write_text(AMP_PATCHBAY)
    _pw_link_lists(monkeypatch, "", returncode=1)
    said = rig.patchbay_links_now(patchbay, {"sushi"})
    assert said["linked"] is None and said["missing"] == []
    assert said["problem"] == "could not look at p.qpwgraph's links: pw-link -l exited 1: refused (test)"
    said = rig.patchbay_links_now(tmp_path / "gone.qpwgraph", {"sushi"})
    assert said["linked"] is None and said["problem"].startswith("could not look at gone.qpwgraph's links: ")


def test_a_link_saved_under_two_profiles_of_a_device_is_named_once(tmp_path, monkeypatch):
    patchbay = tmp_path / "p.qpwgraph"
    patchbay.write_text(AMP_PATCHBAY.replace("</items>", (
        '<item><output node="sushi" port="sushi:audio_output_0"/>'
        '<input node="iD14" port="Audient iD14:playback_FL"/></item></items>')))
    _pw_link_lists(monkeypatch, "")
    assert rig.patchbay_links_now(patchbay, {"sushi"})["missing"] == [
        ["sushi:audio_output_0", "Audient iD14:playback_FL"]]


def test_a_rig_node_is_taken_to_the_child_that_owns_it():
    """`patchbay.child_of_node`, shared by doctor and the start's check
    (#274): the amp's two nodes are the amp's, Sushi's is Sushi's, the forms
    PipeWire's ALSA layer gives a name are matched, and a device is none."""
    from sushi_rig.patchbay import child_of_node

    assert [child_of_node(n) for n in ("NAM", "Carla", "sushi", "PipeWire ALSA [NAM]/ALSA Capture [NAM]",
                                       "Audient iD14 Multichannel", "NAM Keys")] == \
        ["amp", "amp", "sushi", "amp", None, None]


OLD_TUNER_LINK = (
    '  <item node-type="pipewire" port-type="pipewire-audio">\n'
    '   <output node="Audient iD14 Multichannel" port="Audient iD14:capture_AUX0"/>\n'
    '   <input node="PipeWire ALSA [fmit]/ALSA Capture [fmit]" port="ALSA Capture [fmit]:input_MONO"/>\n'
    '  </item>\n'
)


def old_patchbay_with_the_tuner() -> str:
    """The committed patchbay (its frozen copy, rig_fixtures.FROZEN_PATCHBAY)
    as it was before the tuner was removed (#262):
    the same links and the tuner's tap after them."""
    text = FROZEN_PATCHBAY.read_text()
    return text.replace(" </items>", OLD_TUNER_LINK + " </items>")


def test_an_old_patchbays_tuner_link_is_never_waited_for_or_said(tmp_path, monkeypatch):
    """Back-compat for #262: a patchbay saved while the rig started fmit
    still wires it. Its link is not waited for and nothing is said about it,
    even with a state file from then that lists fmit as running, and the
    rest of the file is checked as before."""
    patchbay = tmp_path / "p.qpwgraph"
    patchbay.write_text(old_patchbay_with_the_tuner())
    monkeypatch.setattr("sushi_rig.patchbay.read_pw_dump", lambda *a, **k: "[]")
    asked = {}

    def record(wanted, read_names, settle=0):
        asked["sinks"] = {link.in_port for link in wanted}
        return []

    monkeypatch.setattr("sushi_rig.qpwgraph.wait_for_links", record)
    for running in ({"sushi", "qpwgraph"}, {"sushi", "qpwgraph", "fmit"}):
        assert rig._unmade_link_problems(patchbay, running) == []
        assert not any("fmit" in sink for sink in asked["sinks"])
        assert "sushi:audio_input_0" in asked["sinks"]
    # And when the rest is unmade, what is said names none of the tuner's.
    monkeypatch.setattr("sushi_rig.qpwgraph.wait_for_links",
                        lambda wanted, read_names, settle=0: [(w.out_port, w.in_port) for w in wanted][:1])
    (problem,) = rig._unmade_link_problems(patchbay, {"sushi", "qpwgraph", "fmit"}, rig_run=True)
    assert problem.startswith("1 link(s) in p.qpwgraph were not made: "
                              "Audient iD14:capture_AUX0 -> sushi:audio_input_0. ")
    assert "fmit" not in problem and "tuner" not in problem


def test_restart_brings_back_a_rig_of_channels_whatever_the_state_file_says():
    """Every `up` is a rig of channels since the v1 configs were retired
    (#218): a state file an older `up` wrote for a v1 config of the same
    name (no `rig`) is brought back as the rig of its name, as one with a
    rig file is."""
    from sushi_rig.rig import restart_arguments

    rig_run = restart_arguments({"config_name": "x", "rig": "config/rigs/x.yaml"})
    v1_run = restart_arguments({"config_name": "x", "rig": None})
    assert rig_run == v1_run and rig_run[0] == "x" and "rig" not in rig_run[1]


def test_status_names_the_rig_file_a_v2_run_came_from(world, capsys):
    world()
    state_file.write_state(running_state(rig="config/rigs/guitar_vocal.yaml"))
    assert rig.describe_rig()["rig"] == "config/rigs/guitar_vocal.yaml"
    rig.status()
    assert "rig        config/rigs/guitar_vocal.yaml" in capsys.readouterr().out


# --- second-instance guard --------------------------------------------------


def test_a_running_supervisor_is_running():
    """The guard that was missing: starting a second rig on top of a running one
    is what produced the two-wrapper collision that took a live session down."""
    yes = lambda n: True  # noqa: E731
    assert liveness({"supervisor_pid": 42, "pgid": 42}, yes, yes) == "running"


def test_a_rig_whose_group_is_gone_is_gone():
    """A crash must not leave `up` refusing forever."""
    no = lambda n: False  # noqa: E731
    assert liveness({"supervisor_pid": 42, "pgid": 42}, no, no) == "gone"


def test_no_state_is_not_stale_state():
    """Nothing recorded means nothing to clean up, not a stale file."""
    def never(n):
        pytest.fail("should not be consulted")

    assert liveness(None, never, never) == "absent"
    assert liveness({}, never, never) == "absent"


def test_ids_that_cannot_name_a_rig_are_invalid_without_asking_anyone():
    """The state file is trusted as identity, and these parse but are not one:
    0 is "my own group" to `killpg`, negatives are another call, 1 is init, and
    `true` is an `int` in Python. None may reach a liveness probe, or read as a
    running rig."""
    def never(n):
        pytest.fail("a nonsense id must not be probed")

    for pid, pgid in [(0, 42), (1, 42), (-5, 42), (42, 0), (42, 1), (42, -5),
                      (True, 42), (42, True), ("42", 42), (42, None),
                      (0, 0), (1, 1), (-5, -5)]:
        assert liveness({"supervisor_pid": pid, "pgid": pgid}, never, never) == "invalid", (pid, pgid)


def test_state_without_a_group_or_a_pid_is_invalid():
    def never(n):
        pytest.fail("not asked")

    assert liveness({"supervisor_pid": 42}, never, never) == "invalid"
    assert liveness({"config_name": "x"}, never, never) == "invalid"


def test_a_group_that_is_not_the_supervisors_own_is_invalid():
    """`_supervise` calls setsid, so it always leads a group of its own number.
    A file where the two differ was edited or damaged, and naming some other
    group is exactly how a stale or hostile file would get it signalled."""
    yes = lambda n: True  # noqa: E731
    assert liveness({"supervisor_pid": 10, "pgid": 11}, yes, yes) == "invalid"


def test_a_dead_supervisor_with_a_live_group_is_the_rigs_own_leftovers():
    """A group number cannot be handed to anything else while any member lives,
    and the group is the supervisor's own, so this is what a crash leaves
    behind -- not a stranger. `down` and `restart` exist to recover from it."""
    state = {"supervisor_pid": 10, "pgid": 10}
    yes, no = (lambda n: True), (lambda n: False)
    assert liveness(state, no, yes) == "orphaned"
    assert liveness(state, yes, yes) == "running"
    assert liveness(state, no, no) == "gone"
    assert liveness(state, yes, no) == "gone"


# --- what each persona starts -----------------------------------------------


def _names(children):
    return [c["name"] for c in children]


@pytest.fixture
def plan_args(tmp_path):
    return tmp_path, tmp_path / "config" / "electric_board.json"


def test_a_run_starts_no_save_listener(plan_args):
    """The listener served the Open Stage Control panel's save and reorder
    buttons. The panel is retired (#139), so nothing would ever talk to it."""
    root, config = plan_args
    names = _names(plan_children(root, config))
    assert "listen" not in names
    assert names == ["qpwgraph", "sushi"]


def test_no_tuner_is_started(plan_args):
    """fmit, the external tuner, was removed (#262): nothing plans it, with
    or without an amp and a recorder."""
    root, config = plan_args
    names = _names(plan_children(root, config, amp_project=root / "amp.carxp",
                                 recorder_socket=root / "recorder.sock"))
    assert "fmit" not in names


def test_sushi_starts_last(plan_args):
    """The patchbay has to be up before Sushi appears, or its ports arrive with
    nothing ready to connect them."""
    root, config = plan_args
    names = _names(plan_children(root, config))
    assert names[-1] == "sushi"
    assert names.index("qpwgraph") < names.index("sushi")


def test_only_the_audio_path_is_mandatory(plan_args):
    """qpwgraph failing should be reported, not abort the start — it is not
    in the audio path. Sushi is."""
    root, config = plan_args
    children = plan_children(root, config)
    optional = {c["name"] for c in children if c["optional"]}
    assert optional == {"qpwgraph"}


def test_the_sleep_lock_is_planned_first_optional_and_blocking_sleep_idle_and_the_lid(plan_args):
    """The rig review of 4 Dec (B6): nothing kept the laptop awake while a
    rig was up, so sleeping, or closing the lid, stopped the sound. Asked
    for, the sleep lock is the first child, optional (a lock logind refuses
    still leaves a rig that plays), and holds logind's block inhibitor on
    sleep, idle and the lid switch for as long as it runs, never waiting
    on a password prompt nobody sees (the review of #339). Not asked for,
    it is not planned."""
    root, config = plan_args
    children = plan_children(root, config, amp_project=root / "amp.carxp",
                             recorder_socket=root / "recorder.sock", sleep_lock=True)
    assert _names(children) == ["sleep-lock", "qpwgraph", "recorder", "sushi", "amp"]
    lock = children[0]
    assert lock["optional"] is True
    assert lock["command"] == [
        "systemd-inhibit", "--no-ask-password", "--what=sleep:idle:handle-lid-switch", "--who=sushi-rig",
        "--why=a rig is up", "--mode=block", "sleep", "infinity"]
    assert "env_set" not in lock, "not an audio client: no quantum to ask for"
    assert "sleep-lock" not in _names(plan_children(root, config))


def test_a_launch_plans_the_sleep_lock(runtime, monkeypatch, tmp_path, frozen_root):
    """What `up` and the agent start, `prepare_launch`, asks for the sleep
    lock (B6): a real frozen rig, compiled and wired against the captured
    graph."""
    from sushi_rig import patchbay

    monkeypatch.setattr(patchbay, "read_pw_dump", lambda *a, **k: CAPTURED_DUMP)
    monkeypatch.setattr(rig, "checkout_root", lambda: frozen_root)
    monkeypatch.setattr(rig, "port_is_open", lambda *a, **k: False)
    folder = stand_in_plugins(tmp_path / "plugins")
    monkeypatch.setattr(rig, "plugins_folder", lambda root: folder)
    launch = rig.prepare_launch("electric-clean", amp=True, warn=lambda w: None, machine=str(MACHINE))
    assert _names(launch.children)[:3] == ["sleep-lock", "power-hold", "qpwgraph"]
    assert launch.children[0]["command"][0] == "systemd-inhibit"
    assert launch.children[1]["command"][0] == "powerprofilesctl"


def test_the_power_hold_is_planned_after_the_sleep_lock_optional_and_holding_performance(plan_args):
    """Sonny's crackle of 22 Dec: the laptop was in power-saver. Asked for,
    the power hold comes after the sleep lock and before the sound,
    optional (a hold refused still leaves a rig that plays), and holds the
    performance profile through `powerprofilesctl launch` for as long as
    the command it runs, which never ends by itself. Named, so `list-holds`
    and doctor can tell it. Not asked for, it is not planned."""
    root, config = plan_args
    children = plan_children(root, config, amp_project=root / "amp.carxp",
                             recorder_socket=root / "recorder.sock", sleep_lock=True, power_hold=True)
    assert _names(children) == ["sleep-lock", "power-hold", "qpwgraph", "recorder", "sushi", "amp"]
    hold = children[1]
    assert hold["optional"] is True
    assert hold["command"] == [
        "powerprofilesctl", "launch", "--profile", "performance", "--reason", "a rig is up",
        "--appid", "sushi-rig", "--", "sleep", "infinity"]
    assert "env_set" not in hold, "not an audio client: no quantum to ask for"
    assert "power-hold" not in _names(plan_children(root, config, sleep_lock=True))
    assert rig.HOLDS == ("sleep-lock", "power-hold")


def test_up_says_plainly_what_a_power_hold_not_held_means_and_how_to_set_it_by_hand(tmp_path):
    """A hold refused at the start, or a `powerprofilesctl` not installed,
    is a warning from `up` that says what it costs and gives the command
    that sets the profile by hand; any other child's words are unchanged."""
    refused = rig.startup_exit_problem("power-hold", 1, tmp_path)
    assert refused.startswith(f"power-hold exited during startup (status 1) — see {tmp_path / 'power-hold.log'}")
    assert "the performance power profile is not held" in refused
    assert "refused the hold" in refused and "`powerprofilesctl set performance`" in refused
    missing = rig.power_hold_note("power-hold", started=False)
    assert "`powerprofilesctl` is not installed" in missing and "`powerprofilesctl set performance`" in missing
    assert rig.startup_exit_problem("qpwgraph", 1, tmp_path) == (
        f"qpwgraph exited during startup (status 1) — see {tmp_path / 'qpwgraph.log'}")
    assert rig.power_hold_note("sleep-lock") == ""


def test_commands_carry_no_shell_metacharacters(plan_args):
    """Every command is a list passed straight to exec, never a shell string —
    so a config or path containing a space or a quote cannot turn into
    something else on the way."""
    root, config = plan_args
    for child in plan_children(root, config):
        assert isinstance(child["command"], list)
        assert all(isinstance(part, str) for part in child["command"])


# --- shutdown policy --------------------------------------------------------


def test_shutdown_starts_politely_and_ends_decisively():
    """SIGINT first because that is what lets Sushi unhook its JACK ports
    cleanly; SIGKILL last so nothing can simply decline to stop."""
    signals = [sig for sig, _ in SHUTDOWN_STEPS]
    assert signals[0] == signal.SIGINT
    assert signals[-1] == signal.SIGKILL
    assert signal.SIGTERM in signals


def test_every_shutdown_step_waits_before_escalating():
    """Escalating instantly would defeat the point of asking politely first."""
    assert all(wait > 0 for _, wait in SHUTDOWN_STEPS)


def test_shutdown_is_bounded():
    """A stop that can hang forever is no better than the old one."""
    assert sum(wait for _, wait in SHUTDOWN_STEPS) <= 10


# --- reporting --------------------------------------------------------------


@pytest.mark.parametrize(
    "seconds,expected",
    [(0, "0s"), (45, "45s"), (60, "1m 0s"), (125, "2m 5s"), (3600, "1h 0m"),
     (7830, "2h 10m"), (-5, "0s")],
)
def test_uptime_reads_naturally(seconds, expected):
    assert format_uptime(seconds) == expected


def test_default_config_matches_what_the_old_script_launched():
    """Deleting the scripts must not quietly change which rig comes up."""
    assert DEFAULT_CONFIG_NAME == "electric_board"


def test_the_amp_is_planned_only_when_a_project_exists(plan_args):
    """A config with no `_amp` section describes a rig with no amp, and should
    start one no more than --no-amp does."""
    root, config = plan_args
    without = _names(plan_children(root, config))
    assert "amp" not in without

    with_amp = _names(plan_children(
        root, config,
        amp_project=root / "amp.carxp",
    ))
    assert "amp" in with_amp


def test_a_missing_carla_does_not_stop_the_rig(plan_args):
    """Optional in the same sense the patchbay is: the rig is perfectly playable
    without an amp, so Carla failing should be reported, not fatal."""
    root, config = plan_args
    amp = next(
        c for c in plan_children(
            root, config,
            amp_project=root / "amp.carxp",
        ) if c["name"] == "amp"
    )
    assert amp["optional"] is True
    assert amp["command"][:3] == ["pw-jack", "carla", "-n"]


def test_the_amp_runs_under_pw_jack(plan_args):
    """Carla links against the system libjack, which finds no server on a
    PipeWire-only machine and exits during startup. The previous rig machine
    had a jackd to fall back on, so this was invisible until a new one didn't
    — the same class of hidden portability break `LV2_PATH` is kept narrow to
    catch."""
    root, config = plan_args
    amp = next(
        c for c in plan_children(
            root, config,
            amp_project=root / "amp.carxp",
        ) if c["name"] == "amp"
    )
    assert amp["command"][0] == "pw-jack"


def test_the_dsp_children_ask_for_the_rigs_own_quantum(plan_args):
    """Left to the machine this was 2048 — 42.7 ms per block, which is what
    "high latency" turned out to mean. A JACK client locks whatever the graph
    was at when it started, so the rig has to say the number rather than
    inherit it."""
    root, config = plan_args
    children = {
        c["name"]: c for c in plan_children(
            root, config,
            amp_project=root / "amp.carxp",
        )
    }
    expected = f"{QUANTUM}/48000"
    assert children["sushi"]["env_set"]["PIPEWIRE_QUANTUM"] == expected
    # The same one: two JACK clients locking different quanta is a fight
    # nobody wins.
    assert children["amp"]["env_set"]["PIPEWIRE_QUANTUM"] == expected


def test_the_amp_starts_after_sushi(plan_args):
    """Nothing depends on the ordering for correctness, but Sushi is the part
    worth getting up first if anything is slow."""
    root, config = plan_args
    names = _names(plan_children(
        root, config,
        amp_project=root / "amp.carxp",
    ))
    assert names.index("sushi") < names.index("amp")


def test_a_run_with_an_amp_has_no_listener_to_tell(plan_args):
    """A run with an amp starts no listener (the panel's, which recorded the
    amp's values for its SAVE): the agent is the amp's one writer."""
    root, config = plan_args
    names = _names(plan_children(
        root, config, amp_project=root / "amp.carxp",
    ))
    assert "listen" not in names
    assert "amp" in names


# --- restart (principle 9: fail loudly, recover instantly) -------------------


def test_restart_brings_back_the_same_rig():
    """Recovery is the whole answer to a failure here, so it has to return what
    was running — not a default."""
    from sushi_rig.rig import restart_arguments

    name, options = restart_arguments({
        "config_name": "electric-chorus-2", "tuner_requested": True, "amp_requested": True, "visualiser_tap_requested": True,
        "children": {"fmit": 1, "sushi": 2, "amp": 3, "vistap": 5},
    })
    assert name == "electric-chorus-2"
    assert options == {
        "amp": True, "amp_model": None, "machine": None,
        "visualiser_tap": True,
    }


def test_restart_preserves_the_choices_the_rig_was_started_with():
    """A rig started --no-amp --no-visualiser-tap must not quietly gain an
    amp and a tap on the way back."""
    from sushi_rig.rig import restart_arguments

    _, options = restart_arguments({
        "config_name": "x", "tuner_requested": False, "amp_requested": False, "visualiser_tap_requested": False,
        "children": {"sushi": 1},
    })
    assert options == {
        "amp": False, "amp_model": None, "machine": None,
        "visualiser_tap": False,
    }


def test_the_tap_comes_back_as_it_was_asked_for_whatever_children_say():
    """The tap is optional, so one that could not be linked (and was stopped)
    is absent from `children`, and one declined is absent too: restart reads
    what was asked for. A state file from before the tap was recorded is
    from before there was one to decline, so it gets `up`'s default, on."""
    from sushi_rig.rig import restart_arguments

    asked = restart_arguments({"config_name": "x", "visualiser_tap_requested": True, "children": {"sushi": 1}})
    declined = restart_arguments({"config_name": "x", "visualiser_tap_requested": False,
                                  "children": {"sushi": 1, "vistap": 2}})
    older = restart_arguments({"config_name": "x", "children": {"sushi": 1}})
    odd = restart_arguments({"config_name": "x", "visualiser_tap_requested": "no", "children": {"sushi": 1}})
    assert asked[1]["visualiser_tap"] is True
    assert declined[1]["visualiser_tap"] is False
    assert older[1]["visualiser_tap"] is True and odd[1]["visualiser_tap"] is True


def test_restart_brings_a_rig_of_channels_back_on_the_machine_file_it_was_started_against():
    """The state file records the machine file a rig of channels was compiled
    against; until 2026-11-06 restart dropped it and `up` read this host's,
    which a draft the web UI checked against the run's need not match."""
    from sushi_rig.rig import restart_arguments

    _, options = restart_arguments({"config_name": "board", "rig": "config/rigs/board.yaml",
                                    "machine": "/m/stage.yaml", "children": {"sushi": 1}})
    assert options["machine"] == "/m/stage.yaml"
    _, v1 = restart_arguments({"config_name": "board", "children": {"sushi": 1}})
    assert v1["machine"] is None, "a state file an older `up` wrote for a v1 config names none"


def test_restart_carries_the_amp_model_override():
    """`--amp-model` is the whole reason for naming a model on the command line.
    Dropped on restart, the config's own model came back with nothing said --
    an amp that sounds plausible and is the wrong one."""
    from sushi_rig.rig import restart_arguments

    _, options = restart_arguments({
        "config_name": "x", "amp_requested": True,
        "amp_model": "amp/models/Other.nam",
        "amp_model_requested": "amp/models/Other.nam",
        "children": {"sushi": 1, "amp": 2},
    })
    assert options["amp_model"] == "amp/models/Other.nam"


def test_restart_does_not_pin_the_configs_own_model_as_an_override():
    """`amp_model` is what ran, which is the config's own choice unless one was
    named. Restoring that as an override would freeze today's model: edit the
    config afterwards and every restart would still bring back the old one."""
    from sushi_rig.rig import restart_arguments

    _, options = restart_arguments({
        "config_name": "x", "amp_requested": True,
        "amp_model": "amp/models/FromConfig.nam", "amp_model_requested": None,
        "children": {"sushi": 1, "amp": 2},
    })
    assert options["amp_model"] is None


def test_an_amp_that_was_asked_for_but_failed_comes_back_asked_for():
    """The amp is optional, so a Carla that died at startup is absent from the
    children. Deciding from the children made that permanent: every later
    restart had no amp, silently, which is the looks-healthy-but-dry failure
    this rig exists to avoid. The request is what is restored, so the next
    restart tries again and the failure is reported again."""
    from sushi_rig.rig import restart_arguments

    _, options = restart_arguments({
        "config_name": "x", "tuner_requested": True, "amp_requested": True,
        "amp_model": "amp/models/M.nam", "amp_model_requested": "amp/models/M.nam",
        "children": {"sushi": 1, "recorder": 3},  # no amp: it failed
    })
    assert options["amp"] is True
    assert options["amp_model"] == "amp/models/M.nam"


def test_a_state_file_from_before_requests_were_recorded_falls_back_to_children():
    """Written by an older `up`, it cannot say what was asked for; the children
    are the best evidence it has, and refusing to restart would be worse."""
    from sushi_rig.rig import restart_arguments

    _, options = restart_arguments({
        "config_name": "x", "children": {"sushi": 1, "amp": 2},
    })
    assert options["amp"] is True


def test_restart_falls_back_to_the_default_config_rather_than_failing():
    """A state file missing its config name is damaged, not a reason to refuse
    to bring the rig back."""
    from sushi_rig.rig import DEFAULT_CONFIG_NAME, restart_arguments

    assert restart_arguments({"children": {}})[0] == DEFAULT_CONFIG_NAME


# --- what environment a child actually gets ---------------------------------


def test_a_stated_value_beats_an_inherited_one():
    """The regression this closes: merging with `setdefault` meant a
    `PIPEWIRE_QUANTUM` already in the environment won, putting the rig back on
    the desktop's 2048-sample buffer with nothing said — undoing the fix it sat
    beside. Stating the number in the repository is the whole point."""
    env = child_environment(
        {"PIPEWIRE_QUANTUM": "2048/48000", "HOME": "/home/x"},
        {"env_set": {"PIPEWIRE_QUANTUM": "256/48000"}},
    )
    assert env["PIPEWIRE_QUANTUM"] == "256/48000"
    assert env["HOME"] == "/home/x"


def test_an_inherited_pipewire_props_cannot_replace_the_tuners():
    """Same bug, worse consequence: a `PIPEWIRE_PROPS` in the environment
    replaced `node.autoconnect = false` outright, so the tuner went back to
    auto-connecting and the webcam went back to clocking the rig."""
    env = child_environment(
        {"PIPEWIRE_PROPS": "{ node.latency = 2048/48000 }"},
        {"env_set": {"PIPEWIRE_PROPS": "{ node.autoconnect = false }"}},
    )
    assert env["PIPEWIRE_PROPS"] == "{ node.autoconnect = false }"


def test_env_unset_still_removes_what_a_child_must_not_see():
    env = child_environment({"LV2_PATH": "/usr/lib/lv2"}, {"env_unset": ["LV2_PATH"]})
    assert "LV2_PATH" not in env


# --- the supervisor's effects, with the world stood in for -------------------
#
# Fakes for what a process table and a clock would say, and a real state file in
# a temporary directory. Nothing is started and nothing is signalled.


def running_state(**over):
    state = {
        "supervisor_pid": 4001, "pgid": 4001, "config_name": "electric_board", "config": "/x/electric_board.json",
        "started_at": "2026-01-01T00:00:00+00:00",
        "children": {"sushi": 4002, "fmit": 4003}, "log_dir": "/x/logs",
        "amp_model": None, "tuner_requested": True, "amp_requested": False,
    }
    state.update(over)
    return state


class Clock:
    """Time that only moves when something sleeps, so a three-second grace
    period costs nothing and can still be asserted on."""

    def __init__(self):
        self.now = 0.0

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


@pytest.fixture
def clock(monkeypatch):
    clock = Clock()
    # Replaces the module's name, not `time.sleep` itself, so nothing else in
    # the process sees a clock that stands still. The escalation loop lives in
    # procs.stop_group, which is where the clock is read.
    monkeypatch.setattr(procs, "time", SimpleNamespace(
        monotonic=clock.monotonic, sleep=clock.sleep,
    ))
    return clock


class Group:
    """A process group that dies some time after receiving one of `dies_on`."""

    def __init__(self, clock, dies_on=(), delay=0.0, vanishes=False):
        self.clock = clock
        self.dies_on = set(dies_on)
        self.delay = delay
        self.vanishes = vanishes
        self.sent: list[tuple[signal.Signals, float]] = []
        self.dead_at: float | None = None

    def killpg(self, pgid, sig):
        if self.vanishes:
            self.dead_at = self.clock.now
            raise ProcessLookupError
        self.sent.append((sig, self.clock.now))
        if sig in self.dies_on and self.dead_at is None:
            self.dead_at = self.clock.now + self.delay

    def alive(self, pgid):
        return self.dead_at is None or self.clock.now < self.dead_at

    @property
    def signals(self):
        return [sig for sig, _ in self.sent]


@pytest.fixture
def world(runtime, clock, monkeypatch):
    """A live supervisor (pid 4001) owning a group the test can program."""

    def make(*, dies_on=(), delay=0.0, vanishes=False, supervisor_alive=True):
        group = Group(clock, dies_on, delay, vanishes)
        monkeypatch.setattr(rig, "pid_alive", lambda pid: supervisor_alive)
        monkeypatch.setattr(rig, "pgid_alive", group.alive)
        monkeypatch.setattr(procs, "pgid_alive", group.alive)
        monkeypatch.setattr(os, "killpg", group.killpg)
        state_file.write_state(running_state())
        return group

    return make


# down


def test_down_with_nothing_recorded_says_so_and_signals_nothing(runtime, monkeypatch, capsys):
    """Exit status 0, deliberately: stopping a rig that is not running has
    achieved what was asked, and a script that always runs `down` first should
    not have to tell the two apart. (`restart` has its own, non-zero refusal.)"""
    monkeypatch.setattr(os, "killpg", lambda *a: pytest.fail("signalled nothing's group"))
    assert rig.down() == 0
    assert "No rig is running." in capsys.readouterr().out


def test_down_stops_at_the_first_signal_after_which_the_group_is_gone(world, capsys):
    """SIGINT is the polite one, and it is what lets Sushi release its JACK
    ports. Escalating anyway would turn every clean stop into a kill."""
    group = world(dies_on={signal.SIGINT}, delay=1.5)
    assert rig.down() == 0
    assert group.signals == [signal.SIGINT]
    assert state_file.read_state() is None, "a stopped rig leaves no state"
    assert "Rig offline." in capsys.readouterr().out


def test_down_gives_each_signal_its_whole_grace_period_before_the_next(world):
    group = world(dies_on={signal.SIGTERM})
    assert rig.down() == 0
    assert group.signals == [signal.SIGINT, signal.SIGTERM]
    (_, int_at), (_, term_at) = group.sent
    assert term_at - int_at >= dict(SHUTDOWN_STEPS)[signal.SIGINT], (
        "SIGTERM came before SIGINT had its chance"
    )


def test_down_escalates_through_every_step_and_then_reports_a_stuck_group(world, capsys):
    group = world()  # nothing kills it
    assert rig.down() == 1
    assert group.signals == [sig for sig, _ in SHUTDOWN_STEPS]
    assert "survived SIGKILL" in capsys.readouterr().err
    assert state_file.read_state() is not None, "the evidence is kept"


def test_down_force_goes_straight_to_sigkill(world):
    group = world(dies_on={signal.SIGKILL})
    assert rig.down(force=True) == 0
    assert group.signals == [signal.SIGKILL]


def test_down_treats_a_group_that_vanishes_mid_stop_as_stopped(world):
    group = world(vanishes=True)
    assert rig.down() == 0
    assert state_file.read_state() is None


def test_down_clears_a_stale_file_without_signalling(world, monkeypatch, capsys):
    group = world()
    monkeypatch.setattr(rig, "pid_alive", lambda pid: False)
    monkeypatch.setattr(rig, "pgid_alive", lambda pgid: False)
    assert rig.down() == 0
    assert group.sent == []
    assert state_file.read_state() is None
    assert "stale" in capsys.readouterr().out


@pytest.mark.parametrize("pgid", [0, 1, -5, None, "7"])
def test_down_never_signals_a_group_id_that_cannot_be_a_rigs(world, pgid, capsys):
    """`killpg(0, ...)` is the caller's own group: it is the shell running
    `down`. The id comes from a file anyone could have edited, so it is checked
    before it is used, not after it has done damage -- and `--force` is no
    licence to signal something that is not a group at all."""
    group = world()
    state_file.write_state(running_state(pgid=pgid))
    assert rig.down() == 1
    assert rig.down(force=True) == 1
    assert group.sent == []
    assert state_file.read_state() is not None, "the evidence is kept"
    assert "cannot be signalled even with --force" in capsys.readouterr().err


def test_down_refuses_a_group_that_is_not_the_supervisors_own(world, capsys):
    """Refused, said so, file kept: nothing here says the group is the rig's."""
    group = world()
    state_file.write_state(running_state(pgid=4999))
    assert rig.down() == 1
    assert group.sent == []
    assert state_file.read_state() is not None
    err = capsys.readouterr().err
    assert "nothing was signalled" in err and "--force" in err


def test_down_force_signals_an_inconsistent_file_on_the_users_say_so(world, capsys):
    group = world(dies_on={signal.SIGKILL})
    state_file.write_state(running_state(pgid=4999))
    assert rig.down(force=True) == 0
    assert group.signals == [signal.SIGKILL], "no polite signals for a file we do not trust"
    assert "because --force was given" in capsys.readouterr().err
    assert state_file.read_state() is None


def test_down_never_forces_its_own_group(world, monkeypatch, capsys):
    group = world()
    monkeypatch.setattr(os, "getpgrp", lambda: 4999)
    state_file.write_state(running_state(pgid=4999))
    assert rig.down(force=True) == 1
    assert group.sent == []


def test_down_stops_the_leftovers_of_a_crashed_supervisor(world, capsys):
    """The post-crash path `restart` exists for: the supervisor is dead, its
    own group is not, and nothing else can be using that number. Refusing here
    would leave the rig's children running with no way to stop them but a
    hand-written kill."""
    group = world(dies_on={signal.SIGINT}, supervisor_alive=False)
    assert rig.down() == 0
    assert group.signals == [signal.SIGINT]
    assert state_file.read_state() is None
    assert "leftovers" in capsys.readouterr().out


def test_down_reports_a_group_it_may_not_signal_as_a_message(world, monkeypatch, capsys):
    """Someone else's group: `killpg` raises PermissionError. That is a sentence
    for the person at the keyboard, not a traceback."""
    world()

    def refuse(pgid, sig):
        raise PermissionError(1, "Operation not permitted")

    monkeypatch.setattr(os, "killpg", refuse)
    assert rig.down() == 1
    assert "Not permitted to signal process group 4001" in capsys.readouterr().err
    assert state_file.read_state() is not None


# _kill_group_of


@pytest.fixture
def kill_world(clock, monkeypatch):
    def make(group, *, pgid=4001, own_pgid=100):
        monkeypatch.setattr(os, "getpgid", lambda pid: pgid)
        monkeypatch.setattr(os, "getpgrp", lambda: own_pgid)
        monkeypatch.setattr(os, "waitpid", lambda pid, flags: (0, 0))
        monkeypatch.setattr(os, "killpg", group.killpg)
        monkeypatch.setattr(procs, "pgid_alive", group.alive)
        return group

    return make


def test_kill_group_of_stops_once_the_group_is_gone(clock, kill_world):
    group = kill_world(Group(clock, dies_on={signal.SIGINT}, delay=0.5))
    rig._kill_group_of(4001)
    assert group.signals == [signal.SIGINT]


def test_kill_group_of_escalates_when_the_group_holds_on(clock, kill_world):
    group = kill_world(Group(clock, dies_on={signal.SIGKILL}))
    rig._kill_group_of(4001)
    assert group.signals == [sig for sig, _ in SHUTDOWN_STEPS]


def test_kill_group_of_does_nothing_for_a_supervisor_that_is_already_gone(monkeypatch):
    def gone(pid):
        raise ProcessLookupError

    monkeypatch.setattr(os, "getpgid", gone)
    monkeypatch.setattr(os, "killpg", lambda *a: pytest.fail("nothing to signal"))
    rig._kill_group_of(4001)


def test_kill_group_of_never_signals_the_callers_own_group(clock, kill_world):
    """A supervisor that died before its `setsid` is still in the parent's
    group, and signalling that group kills the command reporting the failure."""
    group = kill_world(Group(clock), pgid=100, own_pgid=100)
    rig._kill_group_of(4001)
    assert group.sent == []


def test_kill_group_of_gives_up_quietly_on_a_group_it_may_not_signal(clock, kill_world, monkeypatch):
    kill_world(Group(clock))

    def refuse(pgid, sig):
        raise PermissionError

    monkeypatch.setattr(os, "killpg", refuse)
    rig._kill_group_of(4001)  # must not raise: this is already a failure path


# status


def test_status_marks_a_dead_child(world, monkeypatch, capsys):
    world()
    state_file.write_state(running_state(children={"sushi": 4002, "recorder": 4003}))
    monkeypatch.setattr(rig, "pid_alive", lambda pid: pid != 4003)
    assert rig.status() == 0
    out = capsys.readouterr().out
    assert "electric_board, up " in out
    sushi = next(l for l in out.splitlines() if "sushi" in l)
    recorder = next(l for l in out.splitlines() if "recorder" in l)
    assert "(DEAD)" not in sushi
    assert "(DEAD)" in recorder


@pytest.mark.parametrize("fmit_alive", [True, False])
def test_an_old_state_files_tuner_is_not_in_status_alive_or_dead(world, monkeypatch, capsys, fmit_alive):
    """Back-compat for #262: a state file an older `up` wrote lists fmit
    (`running_state` is one, with `tuner_requested` too). `status` and
    `describe_rig` read it as a running rig and say nothing of a tuner,
    whether that fmit is still running or long dead, and the rest of its
    children are reported as ever."""
    world()
    monkeypatch.setattr(rig, "pid_alive", lambda pid: fmit_alive or pid != 4003)
    described = rig.describe_rig()
    assert described["running"] is True
    assert described["children"] == {"sushi": {"pid": 4002, "alive": True}}
    assert rig.status() == 0
    out = capsys.readouterr().out
    assert "electric_board, up " in out and "  sushi      pid 4002" in out
    assert "fmit" not in out and "4003" not in out and "DEAD" not in out and "tuner" not in out.lower()


def test_down_still_stops_an_old_state_files_tuner_with_its_group(runtime, capsys):
    """Back-compat for #262, with real processes: an fmit an older `up`
    started was put into the rig's process group, so a stand-in for it is
    started into a real group led by a stand-in supervisor, and the state
    file names it among the children as an older `up` wrote it. `down`,
    which nothing here stands in for, takes it with the group: it signals
    the recorded group and nothing else, with no step for fmit, so it is
    not orphaned. Each process is reaped as it exits, as the rig's are by
    whoever started them, so a zombie does not count as a member left."""
    import subprocess
    import sys
    import threading

    sleeper = [sys.executable, "-c", "import time; time.sleep(60)"]
    # A group of its own in this session (as the agent's holder leads one),
    # since a group in another session cannot be joined.
    leader = subprocess.Popen(sleeper, process_group=0)
    started = [leader]
    try:
        fmit = subprocess.Popen(sleeper, process_group=leader.pid)
        started.append(fmit)
        for proc in started:
            threading.Thread(target=proc.wait, daemon=True).start()
        assert os.getpgid(fmit.pid) == leader.pid != os.getpgrp()
        state_file.write_state(running_state(
            supervisor_pid=leader.pid, pgid=leader.pid, started_at="2026-11-29T20:00:00+00:00",
            children={"sushi": leader.pid, "fmit": fmit.pid}, tuner_requested=True))
        assert rig.down() == 0
        assert "Rig offline." in capsys.readouterr().out
        fmit.wait(timeout=5)
        leader.wait(timeout=5)
        assert fmit.returncode is not None, "the old fmit went with the group"
        assert state_file.read_state() is None
    finally:
        for proc in started:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=5)


def test_status_survives_a_child_pid_that_is_not_a_pid(world, capsys):
    """Child pids come straight from the file. A null was a TypeError out of
    `os.kill`, in the command people run when things are already odd."""
    world()
    state_file.write_state(running_state(children={"sushi": None, "recorder": 0, "amp": "x"}))
    assert rig.status() == 0
    out = capsys.readouterr().out
    assert out.count("(INVALID)") == 3


def test_status_survives_children_that_is_not_a_mapping(world, capsys):
    world()
    state_file.write_state(running_state(children=["sushi"]))
    assert rig.status() == 0


def test_status_says_when_the_file_describes_no_rig_of_ours(world, capsys):
    world()
    state_file.write_state(running_state(pgid=4999))
    assert rig.status() == 0
    assert "does not describe a rig" in capsys.readouterr().out


def test_status_reports_the_amp_model_when_there_is_one(world, capsys):
    world()
    state_file.write_state(running_state(amp_model="amp/models/M.nam"))
    rig.status()
    assert "amp model  amp/models/M.nam" in capsys.readouterr().out


def test_status_with_nothing_recorded_or_a_stale_file(runtime, monkeypatch, capsys):
    assert rig.status() == 0
    assert "No rig is running." in capsys.readouterr().out
    state_file.write_state(running_state())
    monkeypatch.setattr(rig, "pid_alive", lambda pid: False)
    monkeypatch.setattr(rig, "pgid_alive", lambda pgid: False)
    assert rig.status() == 0
    assert "stale" in capsys.readouterr().out


def test_status_does_not_call_an_orphaned_group_a_running_rig(world, capsys):
    world(supervisor_alive=False)
    rig.status()
    out = capsys.readouterr().out
    assert "is gone" in out and "'sushi-rig down' stops them" in out
    assert "electric_board" not in out and "pid 4002" not in out, "it is not a status of a rig"


def test_describe_rig_is_status_as_data(world, monkeypatch):
    """The agent (#29) serves this; `status` prints it. One answer, two readers."""
    from datetime import datetime, timedelta

    world()
    state_file.write_state(running_state(children={"sushi": 4002, "recorder": 4003}))
    monkeypatch.setattr(rig, "pid_alive", lambda pid: pid != 4003)
    state = state_file.read_state()
    now = datetime.fromisoformat(state["started_at"]) + timedelta(minutes=2)
    described = rig.describe_rig(now=now)
    assert described["verdict"] == "running" and described["running"] is True
    assert described["config_name"] == "electric_board"
    assert "mode" not in described
    assert described["uptime_seconds"] == 120.0
    assert described["message"] == f"electric_board, up {format_uptime(120)}"
    assert described["children"]["sushi"]["alive"] is True
    assert described["children"]["recorder"] == {"pid": 4003, "alive": False}
    assert described["log_dir"] == state["log_dir"]
    assert "supervisor_pid" not in described, "the group is the handle, as for down"
    assert "machine" not in described, "a v1 run records none, and none is shown"
    assert described["panel"] is False


@pytest.mark.parametrize("over", [{"mode": "panel"},
                                  {"children": {"sushi": 4002, "listen": 4004}},
                                  {"children": {"sushi": 4002, "open-stage-control": 4005}}])
def test_a_run_an_older_up_started_with_the_panel_is_described_as_one(world, over):
    """A pull does not stop a run an older `up` started with the panel: its
    listener and panel run on beside the rig until it is stopped. The state
    file says so by its mode or by those children, and /health says it, so
    the page and the agent hold their writes until a restart."""
    world()
    state_file.write_state(running_state(**over))
    assert rig.started_with_panel(state_file.read_state())
    assert rig.describe_rig()["panel"] is True
    assert not rig.started_with_panel(running_state(mode="headless"))
    assert not rig.started_with_panel(running_state())


def test_the_machine_file_a_rig_was_compiled_against_is_described_and_shown(world, capsys):
    world()
    state_file.write_state(running_state(machine="/x/machines/box.yaml"))
    assert rig.describe_rig()["machine"] == "/x/machines/box.yaml"
    rig.status()
    assert "machine    /x/machines/box.yaml" in capsys.readouterr().out


def test_describe_rig_marks_a_child_pid_that_is_not_a_pid_as_unknown(world):
    world()
    state_file.write_state(running_state(children={"sushi": None, "amp": "x"}))
    children = rig.describe_rig()["children"]
    assert children == {"sushi": {"pid": None, "alive": None}, "amp": {"pid": "x", "alive": None}}


@pytest.mark.parametrize("verdict", ["absent", "gone", "invalid", "orphaned"])
def test_describe_rig_says_why_there_is_nothing_to_describe(runtime, monkeypatch, verdict):
    """Each non-running verdict is its own word plus the sentence `status`
    prints, and nothing that could read as a running rig."""
    if verdict != "absent":
        state_file.write_state(running_state(pgid=4999 if verdict == "invalid" else 4001))
    monkeypatch.setattr(rig, "pid_alive", lambda pid: False)
    monkeypatch.setattr(rig, "pgid_alive", lambda pgid: verdict == "orphaned")
    described = rig.describe_rig()
    assert described["verdict"] == verdict
    assert described["running"] is False
    assert "config_name" not in described
    assert described["message"]


# restart


def test_restart_with_nothing_running_refuses_and_says_how_to_start(runtime):
    with pytest.raises(rig.RigError, match="nothing to restart"):
        rig.restart()


def test_restart_hands_up_what_the_state_says_was_asked_for(runtime, monkeypatch, tmp_path):
    """The whole chain, end to end with `down` and `up` stubbed: an amp that
    failed to start, a model named on the command line and a declined
    visualiser tap all survive."""
    whole_plugins(tmp_path, monkeypatch)
    # The model named is in no checkout this runs in; a restart refused for
    # a missing model is the check's own test.
    monkeypatch.setattr(amp_module, "resolve_model", lambda model, root: root / model)
    state_file.write_state(running_state(
        amp_requested=True,
        amp_model="amp/models/Other.nam", amp_model_requested="amp/models/Other.nam",
        visualiser_tap_requested=False,
        children={"sushi": 4002},  # the amp is not here: it failed to start
    ))
    calls = []
    monkeypatch.setattr(rig, "down", lambda force=False: 0)
    monkeypatch.setattr(rig, "up", lambda name, **kw: calls.append((name, kw)) or 0)
    assert rig.restart() == 0
    assert calls == [("electric_board", {
        "amp": True,
        "amp_model": "amp/models/Other.nam", "machine": None, "visualiser_tap": False,
    })]


def test_restart_does_not_start_again_if_the_rig_would_not_stop(runtime, monkeypatch, tmp_path):
    whole_plugins(tmp_path, monkeypatch)
    state_file.write_state(running_state())
    monkeypatch.setattr(rig, "down", lambda force=False: 1)
    monkeypatch.setattr(rig, "up", lambda *a, **k: pytest.fail("started over a live rig"))
    with pytest.raises(rig.RigError, match="could not stop"):
        rig.restart()


# up


def whole_plugins(tmp_path, monkeypatch):
    """The rig's plugins/ as a stand-in holding every plugin
    (`stand_in_plugins`), as the rig machine's does, so the check before a
    start lets the rig through: for a test of `up` that is not about that
    check."""
    folder = stand_in_plugins(tmp_path / "plugins")
    monkeypatch.setattr(rig, "plugins_folder", lambda root: folder)
    stand_in_rigs(monkeypatch, tmp_path)


def frozen_config(name: str) -> dict:
    """The config frozen rig `name` compiles to (rig_fixtures.py): what
    `up` runs for it, the MIDI map aside, which no test here plays."""
    from rig_fixtures import compiled_to_render, frozen

    return compiled_to_render(frozen(name))


def stand_in_rigs(monkeypatch, tmp_path):
    """`prepare_rig` and `compile_named_rig` over the frozen rigs, with no
    live graph or machine file: every `up` is a rig of channels since the v1
    configs were retired (#218), and these tests are about what `up` does
    with one, not how it is wired (`prepare_rig`'s own tests above). A name
    the frozen set lacks is refused as `prepare_rig` refuses it."""
    from rig_fixtures import FROZEN

    def compile_named(name, root, machine_file=None):
        if not (FROZEN / f"{name}.yaml").is_file():
            raise rig.RigError(f"no such rig: {root / 'config' / 'rigs' / f'{name}.yaml'}")
        return frozen_config(name)

    def prepare(name, root, runtime, **kw):
        compiled = compile_named(name, root)
        out = tmp_path / "compiled" / f"{name}.json"
        out.parent.mkdir(exist_ok=True)
        out.write_text(json.dumps(compiled))
        return {"config": out, "patchbay": None, "source": f"config/rigs/{name}.yaml", "warnings": [],
                "machine": MACHINE}

    monkeypatch.setattr(rig, "prepare_rig", prepare)
    monkeypatch.setattr(rig, "compile_named_rig", compile_named)
    # A restart's check before `down`: compiled, and wired as standing in.
    monkeypatch.setattr(rig, "check_rig", lambda name, root, machine_file=None, **kw: compile_named(name, root))


@pytest.fixture
def up_world(runtime, monkeypatch, tmp_path):
    """`up` with the fork stood in for: a pipe pre-loaded with what a
    supervisor would have said, and a record of what was done about it. Its
    plugins/ holds every plugin (`whole_plugins`); a test of the check
    before a start sets `.plugins` to one with a plugin left out."""
    seen = SimpleNamespace(killed=[], forked=0, supervise_kwargs=[], plugins=stand_in_plugins(tmp_path / "plugins"))
    monkeypatch.setattr(rig, "plugins_folder", lambda root: seen.plugins)
    stand_in_rigs(monkeypatch, tmp_path)
    monkeypatch.setattr(rig, "pid_alive", lambda pid: False)
    monkeypatch.setattr(rig, "pgid_alive", lambda pgid: False)
    monkeypatch.setattr(rig, "port_is_open", lambda host, port, *a, **k: False)
    monkeypatch.setattr(rig, "_kill_group_of", lambda pid: seen.killed.append(pid))

    def say(*lines, then_write=None):
        def fork(supervise):
            seen.forked += 1
            ready_r, ready_w = os.pipe()
            os.write(ready_w, "".join(line + "\n" for line in lines).encode())
            os.close(ready_w)
            if then_write is not None:
                state_file.write_state(then_write)
            return 4242, ready_r

        monkeypatch.setattr(rig, "_fork_supervisor", fork)

    seen.say = say
    return seen


def test_up_refuses_when_a_live_rig_is_recorded(up_world, monkeypatch):
    state_file.write_state(running_state())
    monkeypatch.setattr(rig, "pid_alive", lambda pid: True)
    monkeypatch.setattr(rig, "pgid_alive", lambda pgid: True)
    up_world.say("READY")
    with pytest.raises(rig.RigError, match="already running"):
        rig.up()
    assert up_world.forked == 0
    assert state_file.read_state() is not None, "a refusal must not clear a live rig's state"


def test_up_clears_a_stale_state_file_and_carries_on(up_world, capsys):
    state_file.write_state(running_state(supervisor_pid=4001))  # pid_alive: False
    up_world.say("READY", then_write=running_state(supervisor_pid=4242, pgid=4242))
    assert rig.up(amp=False) == 0
    assert up_world.forked == 1
    assert state_file.read_state()["supervisor_pid"] == 4242, "the stale file was replaced"
    assert "Rig up: electric_board\n" in capsys.readouterr().out


def test_up_refuses_on_a_crashed_rigs_leftovers_and_points_at_down(up_world, monkeypatch):
    """Dead supervisor, live group: starting over would stack a second rig on
    the first one's children. Clearing the file would hide them. It refuses,
    keeps the file, and says what stops them."""
    state_file.write_state(running_state())
    monkeypatch.setattr(rig, "pgid_alive", lambda pgid: True)  # pid_alive: False
    up_world.say("READY")
    with pytest.raises(rig.RigError, match="sushi-rig down"):
        rig.up(amp=False)
    assert up_world.forked == 0
    assert state_file.read_state() is not None


@pytest.mark.parametrize("override", [
    {"supervisor_pid": 1, "pgid": 1}, {"supervisor_pid": 0, "pgid": 0},
    {"pgid": 4999},
])
def test_up_refuses_a_state_file_that_describes_no_rig_of_ours(up_world, monkeypatch, override):
    """Even when the ids it names happen to be alive. `up` uses the same verdict
    as `down` so the two cannot disagree about whether a rig exists."""
    state_file.write_state(running_state(**override))
    monkeypatch.setattr(rig, "pid_alive", lambda pid: True)
    monkeypatch.setattr(rig, "pgid_alive", lambda pgid: True)
    up_world.say("READY")
    with pytest.raises(rig.RigError, match="does not describe a rig"):
        rig.up(amp=False)
    assert up_world.forked == 0
    assert state_file.read_state() is not None


def test_up_refuses_when_something_already_holds_the_grpc_port(up_world, monkeypatch):
    """A Sushi this supervisor did not start is invisible to the state file, and
    starting on top of it passed the readiness check against the other one."""
    monkeypatch.setattr(rig, "port_is_open", lambda host, port, *a, **k: port == 51051)
    up_world.say("READY")
    with pytest.raises(rig.RigError, match="127.0.0.1:51051"):
        rig.up()
    assert up_world.forked == 0


def test_up_refuses_an_unknown_rig(up_world):
    up_world.say("READY")
    with pytest.raises(rig.RigError, match="no such rig"):
        rig.up("no_such_config_anywhere")
    assert up_world.forked == 0


def test_up_refuses_a_rig_whose_plugins_are_not_all_in_plugins_naming_them_and_the_fix(
        up_world, monkeypatch, tmp_path):
    """synth-lead on the laptop (#188): a plugin the chain loads was in the
    multiarch folder and not in plugins/, and Sushi quit saying only "Failed
    to load tracks from the Json config file". `up` now refuses before it
    starts anything, names the URI and where it is, says the command that
    fixes it, and exits non-zero."""
    from sushi_rig.cli import main
    from sushi_rig.plugins import config_uris

    config = frozen_config(rig.DEFAULT_CONFIG_NAME)
    missing = sorted(config_uris(config))[0]
    up_world.plugins = stand_in_plugins(tmp_path / "partial", leave_out=(missing,))
    multiarch = fake_lv2_system(tmp_path, monkeypatch)
    declaring(multiarch, "pedal", missing)
    up_world.say("READY", then_write=running_state())
    with pytest.raises(SystemExit) as exit_info:
        main(["up", "--direct", "--no-tuner", "--no-amp"])
    said = exit_info.value.code
    assert isinstance(said, str), "sys.exit with a message: exit status 1"
    assert said.startswith(f"{rig.DEFAULT_CONFIG_NAME} was not started: 1 plugin(s) it loads are not in "
                           f"{up_world.plugins}")
    assert f"  {missing}: installed in {multiarch}, which `sushi-rig plugins add` copies from" in said
    assert said.splitlines()[-1] == "  sushi-rig plugins add"
    assert "Nothing was started" in said
    assert up_world.forked == 0, "nothing was started"
    assert state_file.read_state() is None


def test_up_warns_of_an_amp_that_is_not_in_plugins_and_starts(tmp_path):
    """The amp runs in Carla, not Sushi: without it the rig plays, dry, as it
    does when Carla exits at startup, so its absence is said, not refused."""
    from sushi_rig.amp import NAM_URI

    config = {"tracks": [], "_amp": {"plugin": "nam", "model": "amp/models/x.nam"}}
    (tmp_path / "plugins").mkdir()
    refusal, (warning,) = rig.plugins_refusal(config, tmp_path, "x", amp=True)
    assert refusal is None
    assert NAM_URI in warning and "NO AMP" in warning and "--no-amp" in warning
    assert rig.plugins_refusal(config, tmp_path, "x", amp=False) == (None, [])


def test_restart_whose_rig_up_would_refuse_refuses_before_down_and_the_rig_plays_on(
        runtime, monkeypatch, tmp_path):
    """Review of PR #198: `restart` stopped the rig, then `up` refused it
    for a plugin plugins/ lacked, and there was no rig. Now asked first:
    nothing is stopped, and the message says so."""
    from sushi_rig.plugins import config_uris

    stand_in_rigs(monkeypatch, tmp_path)
    config = frozen_config(rig.DEFAULT_CONFIG_NAME)
    missing = sorted(config_uris(config))[0]
    partial = stand_in_plugins(tmp_path / "partial", leave_out=(missing,))
    monkeypatch.setattr(rig, "plugins_folder", lambda root: partial)
    fake_lv2_system(tmp_path, monkeypatch)
    state_file.write_state(running_state())
    monkeypatch.setattr(rig, "pid_alive", lambda pid: True)
    monkeypatch.setattr(rig, "pgid_alive", lambda pgid: True)
    monkeypatch.setattr(rig, "down", lambda force=False: pytest.fail("stopped a rig the restart would not bring back"))
    monkeypatch.setattr(rig, "up", lambda *a, **k: pytest.fail("started"))
    with pytest.raises(rig.RigError) as refused:
        rig.restart()
    said = str(refused.value)
    assert said.startswith(f"{rig.DEFAULT_CONFIG_NAME} was not restarted: 1 plugin(s) it loads are not in {partial}")
    assert missing in said
    assert f"Nothing was stopped: {rig.DEFAULT_CONFIG_NAME} plays on." in said
    assert "then restart it again:" in said
    assert state_file.read_state() is not None, "the running rig is still recorded"

    # A rig that crashed (its supervisor and group gone) does not play on,
    # whatever a restart's refusal says (re-review of PR #198).
    monkeypatch.setattr(rig, "pid_alive", lambda pid: False)
    monkeypatch.setattr(rig, "pgid_alive", lambda pgid: False)
    with pytest.raises(rig.RigError) as refused:
        rig.restart()
    said = str(refused.value)
    assert "Nothing was stopped. To fix it" in said and "plays on" not in said


@pytest.mark.parametrize("case", ["machine file broken", "interface unplugged", "nothing wrong"])
def test_a_restart_is_compiled_and_wired_before_down_and_one_that_cannot_be_is_refused(
        case, runtime, monkeypatch, tmp_path, frozen_root):
    """The rig review of 4 Dec (B3), observed: a broken machine file, then
    Restart, stopped the rig and `up` refused it, leaving no rig; the same
    with the interface unplugged. The restart's rig is now compiled and
    wired, for real, against the run's machine file and the live graph
    (the captured one; an empty graph for the interface gone) before
    anything is stopped."""
    from sushi_rig import patchbay

    machine = tmp_path / "machine.yaml"
    machine.write_text(MACHINE.read_text() + ("\nroles: [\n" if case == "machine file broken" else ""))
    dump = "[]" if case == "interface unplugged" else CAPTURED_DUMP
    monkeypatch.setattr(patchbay, "read_pw_dump", lambda *a, **k: dump)
    monkeypatch.setattr(rig, "checkout_root", lambda: frozen_root)
    folder = stand_in_plugins(tmp_path / "plugins")
    monkeypatch.setattr(rig, "plugins_folder", lambda root: folder)
    state_file.write_state(running_state(
        config_name="guitar_vocal", rig="config/rigs/guitar_vocal.yaml", machine=str(machine)))
    monkeypatch.setattr(rig, "pid_alive", lambda pid: True)
    monkeypatch.setattr(rig, "pgid_alive", lambda pgid: True)
    if case == "nothing wrong":
        monkeypatch.setattr(rig, "down", lambda force=False: 0)
        monkeypatch.setattr(rig, "up", lambda name, **kw: 0)
        assert rig.restart() == 0
        return
    monkeypatch.setattr(rig, "down", lambda force=False: pytest.fail("stopped a rig the restart would not bring back"))
    monkeypatch.setattr(rig, "up", lambda *a, **k: pytest.fail("started"))
    with pytest.raises(rig.RigError) as refused:
        rig.restart()
    said = str(refused.value)
    assert said.startswith("guitar_vocal was not restarted: ")
    assert ("machine file" if case == "machine file broken" else "cannot be wired on this machine") in said
    assert said.endswith("Nothing was stopped: guitar_vocal plays on. Put that right, then restart it again.")
    assert state_file.read_state() is not None, "the running rig is still recorded"


def playing_state(tmp_path, played: bytes) -> dict:
    """A running rig whose compiled config records that it plays rig file
    bytes `played` (`rig.stamp_source`), as every compiled config does."""
    config = tmp_path / "playing.json"
    config.write_text(json.dumps(rig.stamp_source({"tracks": []}, played)))
    return running_state(config=str(config))


@pytest.mark.parametrize("comes_back", [True, False])
def test_restart_whose_up_fails_brings_back_the_rig_that_was_playing(comes_back, runtime, monkeypatch, tmp_path):
    """The rig review of 4 Dec (B3): if `up` fails after `down`, the rig
    that was playing comes back as it was playing, from the bytes its
    compiled config records and with the options it ran with (no amp here,
    whatever `restart --amp` asked). The failure is still what is raised,
    with what became of the rig after it."""
    whole_plugins(tmp_path, monkeypatch)
    played = b"name: electric_board\n"
    state_file.write_state(playing_state(tmp_path, played))
    monkeypatch.setattr(rig, "pid_alive", lambda pid: True)
    monkeypatch.setattr(rig, "pgid_alive", lambda pgid: True)
    monkeypatch.setattr(rig, "down", lambda force=False: 0)
    calls = []

    def up(name, **kw):
        calls.append(kw)
        if "rig_bytes" not in kw:
            raise rig.RigError("Sushi exited during startup — see /x/sushi.log")
        if not comes_back:
            raise rig.RigError("Sushi exited during startup again")
        return 0

    monkeypatch.setattr(rig, "up", up)
    with pytest.raises(rig.RigError) as failed:
        rig.restart(amp=True)
    said = str(failed.value)
    assert said.startswith("Sushi exited during startup — see /x/sushi.log\n")
    assert said.endswith(rig.brought_back("electric_board") if comes_back
                         else rig.not_brought_back("electric_board", "Sushi exited during startup again"))
    assert [(kw["amp"], kw.get("rig_bytes")) for kw in calls] == [(True, None), (False, played)]


def test_restart_of_a_rig_that_is_not_playing_brings_nothing_back(runtime, monkeypatch, tmp_path):
    whole_plugins(tmp_path, monkeypatch)
    state_file.write_state(playing_state(tmp_path, b"name: electric_board\n"))
    monkeypatch.setattr(rig, "pid_alive", lambda pid: False)
    monkeypatch.setattr(rig, "pgid_alive", lambda pgid: False)
    monkeypatch.setattr(rig, "down", lambda force=False: 0)
    calls = []
    monkeypatch.setattr(rig, "up", lambda name, **kw: calls.append(kw) or (_ for _ in ()).throw(rig.RigError("no")))
    with pytest.raises(rig.RigError, match="^no$"):
        rig.restart()
    assert len(calls) == 1


@pytest.mark.parametrize("model", ["there", "renamed", "named on the command line and gone"])
def test_a_restart_whose_amp_model_is_gone_goes_ahead_to_start_the_rig_dry(
        model, runtime, monkeypatch, tmp_path, frozen_root):
    """Review of PR #324 found a renamed .nam passing the check before
    `down`, and both `up`s then raising, leaving no rig; it was refused
    before `down`. Since a missing model starts the rig without its amp,
    the guitar dry and said (B1, `amp.prepare`), `up` no longer raises on
    it, and the restart goes ahead whatever the model: a rig whose Sushi
    had crashed comes back dry rather than staying silent behind a
    refusal. That it starts dry is `prepare_launch`'s test."""
    from sushi_rig import patchbay

    monkeypatch.setattr(patchbay, "read_pw_dump", lambda *a, **k: CAPTURED_DUMP)
    monkeypatch.setattr(rig, "checkout_root", lambda: frozen_root)
    folder = stand_in_plugins(tmp_path / "plugins")
    monkeypatch.setattr(rig, "plugins_folder", lambda root: folder)
    if model == "renamed":
        (frozen_root / "amp" / "models" / "Neve 2.nam").rename(frozen_root / "amp" / "models" / "Neve 3.nam")
    state_file.write_state(running_state(
        config_name="electric-clean", rig="config/rigs/electric-clean.yaml", machine=str(MACHINE),
        amp_requested=True, children={"sushi": 4002, "amp": 4004},
        amp_model_requested="Gone.nam" if model.startswith("named") else None))
    monkeypatch.setattr(rig, "pid_alive", lambda pid: True)
    monkeypatch.setattr(rig, "pgid_alive", lambda pgid: True)
    steps = []
    monkeypatch.setattr(rig, "down", lambda force=False: steps.append("down") or 0)
    monkeypatch.setattr(rig, "up", lambda name, **kw: steps.append(("up", name, kw["amp"], kw["amp_model"])) or 0)
    assert rig.restart() == 0
    assert steps == ["down", ("up", "electric-clean", True, "Gone.nam" if model.startswith("named") else None)]


def test_a_refused_restart_of_a_rig_whose_sushi_died_does_not_say_it_plays_on(runtime, monkeypatch, tmp_path):
    """Review of PR #324: the holder outlives a crash of Sushi, so a refused
    restart said "plays on" of a silent rig. The children it needs to sound
    are read by their recorded pids."""
    whole_plugins(tmp_path, monkeypatch)
    monkeypatch.setattr(rig, "check_rig", lambda name, root, machine_file=None, **kw: (
        _ for _ in ()).throw(rig.RigError(f"{name}.yaml cannot be wired on this machine")))
    state_file.write_state(running_state(children={"sushi": 4002, "amp": 4004, "qpwgraph": 4005}))
    monkeypatch.setattr(rig, "pid_alive", lambda pid: pid != 4002)
    monkeypatch.setattr(rig, "pgid_alive", lambda pgid: True)
    monkeypatch.setattr(rig, "down", lambda force=False: pytest.fail("stopped"))
    with pytest.raises(rig.RigError) as refused:
        rig.restart()
    said = str(refused.value)
    assert "plays on" not in said
    assert "Nothing was stopped, but electric_board is NOT playing: sushi (pid 4002) is not running." in said


def test_not_sounding_names_the_children_a_rig_needs_that_are_gone():
    state = running_state(children={"sushi": 4002, "amp": 4004, "qpwgraph": 4005, "recorder": 4006})
    assert rig.not_sounding(state, alive=lambda pid: True) == []
    assert rig.not_sounding(state, alive=lambda pid: pid > 4004) == [
        "sushi (pid 4002) is not running", "amp (pid 4004) is not running"]
    assert rig.not_sounding(running_state(children={"sushi": 4002}), alive=lambda pid: True) == [], "no amp"


@pytest.mark.parametrize("after", ["warned", "sushi gone"])
def test_a_restart_that_brings_the_rig_back_says_plays_on_only_when_nothing_says_otherwise(
        after, runtime, monkeypatch, tmp_path):
    """Review of PR #324: the rig brought back was said to play on whatever
    its start warned of, or whatever had died as it came up."""
    whole_plugins(tmp_path, monkeypatch)
    state_file.write_state(playing_state(tmp_path, b"name: electric_board\n"))
    monkeypatch.setattr(rig, "pid_alive", lambda pid: True)
    monkeypatch.setattr(rig, "pgid_alive", lambda pgid: True)
    monkeypatch.setattr(rig, "down", lambda force=False: 0)

    def up(name, **kw):
        if "rig_bytes" not in kw:
            raise rig.RigError("Sushi exited during startup")
        if after == "warned":
            kw["warn"]("amp exited during startup (status 1)")
        else:
            monkeypatch.setattr(rig, "pid_alive", lambda pid: pid != 4002)
        state_file.write_state(running_state())
        return 0

    monkeypatch.setattr(rig, "up", up)
    with pytest.raises(rig.RigError) as failed:
        rig.restart()
    said = str(failed.value)
    assert "plays on" not in said
    if after == "warned":
        assert said.endswith(rig.brought_back("electric_board", warnings=["amp exited during startup (status 1)"]))
    else:
        assert said.endswith(rig.brought_back("electric_board", silent=["sushi (pid 4002) is not running"]))


def test_a_restart_that_brings_the_rig_back_keeps_the_failed_starts_logs(runtime, monkeypatch, tmp_path):
    """Review of PR #324: the rig brought back wrote over the failed start's
    logs, which its failure named."""
    whole_plugins(tmp_path, monkeypatch)
    state_file.write_state(playing_state(tmp_path, b"name: electric_board\n"))
    monkeypatch.setattr(rig, "pid_alive", lambda pid: True)
    monkeypatch.setattr(rig, "pgid_alive", lambda pgid: True)
    monkeypatch.setattr(rig, "down", lambda force=False: 0)
    logs = rig.log_dir()
    logs.mkdir(parents=True)

    def up(name, **kw):
        (logs / "sushi.log").write_text("brought back" if "rig_bytes" in kw else "first")
        if "rig_bytes" not in kw:
            raise rig.RigError(f"Sushi exited during startup — see {logs / 'sushi.log'}")
        return 0

    monkeypatch.setattr(rig, "up", up)
    with pytest.raises(rig.RigError) as failed:
        rig.restart()
    kept = logs / "failed-restart"
    assert str(failed.value).startswith(f"Sushi exited during startup — see {kept / 'sushi.log'}\n")
    assert (kept / "sushi.log").read_text() == "first" and (logs / "sushi.log").read_text() == "brought back"


def test_a_restart_whose_start_will_not_stop_brings_nothing_back(runtime, monkeypatch, tmp_path):
    """Review of PR #324: the CLI's `up` stopped a failed start's group as
    best it could and cleared the state file either way, and a restart then
    started the rig beside whatever was left."""
    whole_plugins(tmp_path, monkeypatch)
    state_file.write_state(playing_state(tmp_path, b"name: electric_board\n"))
    monkeypatch.setattr(rig, "pid_alive", lambda pid: True)
    monkeypatch.setattr(rig, "pgid_alive", lambda pgid: True)
    monkeypatch.setattr(rig, "down", lambda force=False: 0)
    calls = []

    def up(name, **kw):
        calls.append(kw)
        raise rig.StuckStart("Sushi exited during startup\nWhat it had started did NOT all stop: process group 77")

    monkeypatch.setattr(rig, "up", up)
    with pytest.raises(rig.RigError) as failed:
        rig.restart()
    assert str(failed.value).endswith(rig.not_brought_back_stuck("electric_board"))
    assert len(calls) == 1, "nothing brought back"


@pytest.mark.parametrize("recorded", [True, False])
def test_up_whose_failed_start_will_not_stop_says_so_and_keeps_a_state_file_that_names_it(
        recorded, up_world, monkeypatch):
    up_world.say("FAIL Sushi exited during startup",
                 then_write=running_state(supervisor_pid=4242, pgid=4242) if recorded else None)
    monkeypatch.setattr(rig, "_kill_group_of", lambda pid: 4242)
    with pytest.raises(rig.StuckStart) as stuck:
        rig.up(amp=False)
    said = str(stuck.value)
    assert said.startswith("Sushi exited during startup\nWhat it had started did NOT all stop: process group 4242")
    if recorded:
        assert "the state file names it: sushi-rig down tries again" in said
        assert state_file.read_state()["pgid"] == 4242
    else:
        # Review of #329: `_supervise` writes no state file before a FAIL, so
        # this is the path a failed `up` takes, and `down` cannot see it.
        assert "no state file names it, so sushi-rig down cannot stop it" in said
        assert "kill -KILL -- -4242" in said and state_file.read_state() is None


def test_a_restart_not_brought_back_over_a_stuck_start_says_how_to_stop_it_per_path():
    """Review of #329: the CLI said "no state file ... kill -KILL -- -N" and
    then "stop that first (POST /rig/down, or sushi-rig down)", which cannot
    see a group no state file names. The agent holds its stuck group, so
    its `down` is the way there."""
    cli = rig.not_brought_back_stuck("board")
    assert "sushi-rig down" not in cli and "POST /rig/down" not in cli and "as said above" in cli
    assert "POST /rig/down" in rig.not_brought_back_stuck("board", held=True)


def test_the_rig_bytes_a_restart_brings_back_are_read_before_its_up_writes_over_the_config(
        runtime, monkeypatch, tmp_path):
    """Review of PR #324: `up` writes the compiled config the state file
    names; read after it, the bytes brought back would be the failed rig's."""
    whole_plugins(tmp_path, monkeypatch)
    played = b"name: electric_board\n"
    state = playing_state(tmp_path, played)
    state_file.write_state(state)
    monkeypatch.setattr(rig, "pid_alive", lambda pid: True)
    monkeypatch.setattr(rig, "pgid_alive", lambda pgid: True)
    monkeypatch.setattr(rig, "down", lambda force=False: 0)
    calls = []

    def up(name, **kw):
        calls.append(kw.get("rig_bytes"))
        if "rig_bytes" not in kw:
            Path(state["config"]).write_text(json.dumps(rig.stamp_source({"tracks": []}, b"broken: [\n")))
            raise rig.RigError("no")
        return 0

    monkeypatch.setattr(rig, "up", up)
    with pytest.raises(rig.RigError):
        rig.restart()
    assert calls == [None, played]


def test_up_and_prepare_launch_hand_on_the_rig_bytes(up_world, monkeypatch, tmp_path):
    """Review of PR #324: dropping `rig_bytes` in `up` or in
    `prepare_launch` failed no test."""
    handed = []
    prepare = rig.prepare_rig

    def recording(name, root, runtime, **kw):
        handed.append(kw.get("rig_bytes"))
        return prepare(name, root, runtime, **kw)

    monkeypatch.setattr(rig, "prepare_rig", recording)
    up_world.say("READY", then_write=running_state(supervisor_pid=4242, pgid=4242))
    assert rig.up("electric_board", amp=False, rig_bytes=b"name: electric_board\n") == 0
    assert handed == [b"name: electric_board\n"]


def test_playing_bytes_are_the_ones_the_compiled_config_records(tmp_path):
    played = b"name: x\n"
    assert rig.playing_bytes(playing_state(tmp_path, played)) == played
    assert rig.playing_bytes(running_state(config=str(tmp_path / "gone.json"))) is None
    (tmp_path / "old.json").write_text(json.dumps({"tracks": []}))
    assert rig.playing_bytes(running_state(config=str(tmp_path / "old.json"))) is None, "compiled before #142"


def test_prepare_rig_compiles_the_bytes_it_is_handed_not_the_file(tmp_path, frozen_root):
    """What a restart's bringing back the rig as it was playing compiles:
    the bytes, recorded as what the run plays, whatever the file says now."""
    played = (frozen_root / "config" / "rigs" / "guitar_vocal.yaml").read_bytes()
    (frozen_root / "config" / "rigs" / "guitar_vocal.yaml").write_text("kind: rig\nnot: [a rig\n")
    out = rig.prepare_rig("guitar_vocal", frozen_root, tmp_path / "run",
                          machine_file=MACHINE, dump=CAPTURED_DUMP, rig_bytes=played)
    config = json.loads(out["config"].read_text())
    assert rig.playing_source(config)[1] == played
    assert [t["name"] for t in config["tracks"]] == ["guitar", "vocal", "tuner", "master"]


def test_up_exits_nonzero_when_sushi_exits_during_startup(up_world):
    """What the laptop's start printed (#188): the CLI's exit status after it,
    which the write-up could not capture, since the start ran through the
    agent. Directly, a message on stderr and status 1; through the agent, the
    agent answers 409 and `lifecycle_result` makes that 1 (test_agent_client)."""
    from sushi_rig.cli import main

    up_world.say("FAIL Sushi exited during startup — see /x/sushi.log")
    with pytest.raises(SystemExit) as exit_info:
        main(["up", "--direct", "--no-tuner", "--no-amp"])
    assert exit_info.value.code == "Sushi exited during startup — see /x/sushi.log"
    assert up_world.killed == [4242]


def test_up_reports_a_fail_line_as_an_error_and_kills_the_group(up_world):
    # The supervisor got as far as recording itself before it gave up, so the
    # state file `up` must remove is the one written during the start.
    up_world.say(
        "WARN the tuner is deaf", "FAIL Sushi exited during startup — see /x/sushi.log",
        then_write=running_state(supervisor_pid=4242, pgid=4242),
    )
    with pytest.raises(rig.RigError, match="Sushi exited during startup"):
        rig.up(amp=False)
    assert up_world.killed == [4242], "whatever did start must not be left running"
    assert state_file.read_state() is None, "a failed start leaves no state"


def test_up_reports_a_supervisor_that_went_silent_as_a_failure(up_world):
    """The pipe closing with neither READY nor FAIL -- the supervisor was killed
    or crashed -- is still a failed start, not a cheerful prompt."""
    up_world.say()
    with pytest.raises(rig.RigError, match="failed to start"):
        rig.up(amp=False)
    assert up_world.killed == [4242]


def test_up_prints_warnings_and_returns_zero_on_ready(up_world, capsys):
    up_world.say("WARN amp exited during startup (status 1)", "WARN the tuner is deaf", "READY",
                 then_write=running_state(supervisor_pid=4242, pgid=4242))
    assert rig.up(amp=False) == 0
    printed = capsys.readouterr()
    assert "warning: amp exited during startup (status 1)" in printed.err
    assert "warning: the tuner is deaf" in printed.err
    assert "Rig up:" in printed.out
    assert up_world.killed == [], "a rig that came up is not torn down"


def test_up_does_not_wait_for_lines_after_ready(up_world):
    """READY ends the wait. The supervisor keeps the pipe's write end only until
    it closes it, but `up` must not depend on that."""
    up_world.say("READY", "FAIL too late to matter")
    assert rig.up(amp=False) == 0


def test_up_tells_the_supervisor_what_was_asked_for(runtime, monkeypatch, tmp_path):
    """What `restart` later restores is recorded from these, so they must be
    the caller's request and not a guess."""
    whole_plugins(tmp_path, monkeypatch)
    monkeypatch.setattr(rig, "pid_alive", lambda pid: False)
    monkeypatch.setattr(rig, "port_is_open", lambda *a, **k: False)
    got = {}

    def supervise(launch, *, ready_w):
        got.update(vars(launch))
        os.write(ready_w, b"READY\n")

    def fork(run):
        ready_r, ready_w = os.pipe()
        run(ready_w)  # in-process: no fork, just the same call
        os.close(ready_w)
        return 4242, ready_r

    monkeypatch.setattr(rig, "_supervise", supervise)
    monkeypatch.setattr(rig, "_fork_supervisor", fork)
    assert rig.up(amp=False, amp_model="M.nam") == 0
    assert "tuner_requested" not in got, "the tuner was removed (#262): nothing to ask for"
    assert got["amp_requested"] is False
    assert got["amp_model_requested"] == "M.nam", "the override as given, not as resolved"


# --- a real supervisor, children stubbed out ----------------------------------


@pytest.fixture
def real_supervisor(runtime, monkeypatch, tmp_path):
    """Let `up` really fork, with the *children* replaced.

    The pipe protocol and the supervisor's `try` block are where a mock would
    agree with whatever it was told, so this runs the real thing: a real fork,
    a real `setsid`, a real pipe, a real state file. Only what would start
    external programs is swapped, and the swaps are inherited by the child.

    The supervisor never exits on its own once the rig is up, so it is killed by
    its recorded pid afterwards -- never by pattern.
    """
    spawned: list[int] = []
    real_fork = rig._fork_supervisor

    def recording_fork(supervise):
        pid, ready_r = real_fork(supervise)
        spawned.append(pid)
        return pid, ready_r

    monkeypatch.setattr(rig, "_fork_supervisor", recording_fork)
    monkeypatch.setattr(rig, "pid_alive", lambda pid: False)
    monkeypatch.setattr(rig, "port_is_open", lambda *a, **k: False)
    monkeypatch.setattr(rig, "wait_for_grpc", lambda *a, **k: True)
    whole_plugins(tmp_path, monkeypatch)
    yield spawned
    for pid in spawned:
        try:
            os.kill(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        try:
            os.waitpid(pid, 0)
        except ChildProcessError:
            pass


def test_a_patchbay_that_will_not_stay_up_is_a_warning_not_a_failed_rig(
    real_supervisor, monkeypatch, capsys
):
    """qpwgraph is optional. When all its attempts fail the supervisor words a
    warning -- and while that f-string named a constant nobody had imported, the
    NameError landed in the supervisor's blanket `except`, was reported as FAIL,
    and `up` tore down a rig whose only problem was the patchbay."""
    from sushi_rig.qpwgraph import QPWGRAPH_ATTEMPTS

    monkeypatch.setattr(rig, "plan_children", lambda *a, **k: [{
        "name": "qpwgraph", "command": ["qpwgraph"], "optional": True,
    }])
    monkeypatch.setattr(rig, "launch_qpwgraph", lambda *a, **k: None)

    assert rig.up(amp=False) == 0

    printed = capsys.readouterr()
    assert "warning:" in printed.err and "patchbay" in printed.err
    assert f"{QPWGRAPH_ATTEMPTS} attempts" in printed.err
    assert "Rig up:" in printed.out
    recorded = state_file.read_state()
    assert recorded is not None and recorded["supervisor_pid"] == real_supervisor[0]
    assert recorded["pgid"] == real_supervisor[0], "the supervisor leads its own group"
    assert "tuner_requested" not in recorded and recorded["amp_requested"] is False


def test_a_child_that_cannot_start_fails_up_and_takes_the_group_down_promptly(
    real_supervisor, monkeypatch
):
    """A required child that cannot be executed is FAIL. The supervisor then
    exits as an unreaped zombie of `up`, and a zombie still counts as a group
    member -- so, until `_kill_group_of` reaped it, the error arrived after the
    whole eight-second escalation had run against a process already dead."""
    import time

    monkeypatch.setattr(rig, "plan_children", lambda *a, **k: [{
        "name": "sushi", "command": ["/nonexistent/sushi"], "optional": False,
    }])
    started = time.monotonic()
    with pytest.raises(rig.RigError, match="sushi did not start"):
        rig.up(amp=False)
    assert time.monotonic() - started < 3.0
    assert state_file.read_state() is None


# --- qpwgraph watched while the rest starts (the rig review's C2) -----------


class _StandIn:
    """A started child that runs until killed."""

    def __init__(self, name: str):
        self.name, self.pid, self.returncode, self.killed = name, 0, None, False

    def poll(self):
        return -9 if self.killed else None

    def kill(self):
        self.killed = True

    def wait(self, timeout=None):
        return -9


def _start_overlapped(tmp_path, *, ready=True, keep=lambda proc: proc, abandon_after=None, steps=None,
                      abandon_in_keep=False, cannot_spawn=None):
    """`start_children` over a plan of qpwgraph, Sushi and the amp, with
    every step recorded in `events` as it happens."""
    import time

    events: list = []
    made: dict[str, _StandIn] = {}
    plan = [{"name": name, "command": [name], "optional": False} for name in ("qpwgraph", "sushi", "amp")]
    launch = SimpleNamespace(root=tmp_path, children=plan, amp_model=None, amp_values={})

    gave_up: list[bool] = []

    def launch_qpwgraph(child, root, env, logs):
        events.append(("launch", "qpwgraph", time.monotonic()))
        made["qpwgraph"] = _StandIn("qpwgraph")
        return made["qpwgraph"]

    def keep_qpwgraph(proc, child, root, env, logs, *, since, retried=None):
        events.append(("keep", "qpwgraph", since))
        if abandon_in_keep:
            gave_up.append(True)  # the agent gave up while it was kept
        return keep(proc)

    def spawn(command, *, cwd, env, log):
        if command[0] == cannot_spawn:
            raise OSError(f"no {command[0]} (test)")
        events.append(("spawn", command[0], time.monotonic()))
        made[command[0]] = _StandIn(command[0])
        return made[command[0]]

    def sushi_ready(alive):
        events.append(("grpc",))
        time.sleep(0.2)  # Sushi loading: time qpwgraph's watch spends meanwhile
        return ready

    def link_problems(plan, root, running, rig_run):
        events.append(("links", sorted(running)))
        return []

    def abandoned():
        return bool(gave_up) or (abandon_after is not None and any(e[:2] == ("spawn", abandon_after) for e in events))

    procs, problems, failure = rig.start_children(
        launch, env={}, logs=tmp_path, spawn=spawn, launch_qpwgraph=launch_qpwgraph,
        keep_qpwgraph=keep_qpwgraph, sushi_ready=sushi_ready, link_problems=link_problems,
        replay_amp=lambda values: None, abandoned=abandoned,
        on_start=lambda name, proc, log: events.append(("on_start", name)),
        step=(steps.append if steps is not None else lambda doing: None),
    )
    return procs, problems, failure, events, made


def test_sushi_and_the_amp_start_while_qpwgraph_is_watched(tmp_path):
    """qpwgraph's 1.5 s watch for #14 came before anything else started, and
    a start took it every time. It is started first and believed after
    Sushi's gRPC is up: the watch overlaps the rest of the start. Once kept
    it is handed on in the plan's place, and its links are checked."""
    from sushi_rig.playlog import phase_name

    steps: list[str] = []
    procs, problems, failure, events, _ = _start_overlapped(tmp_path, steps=steps)
    assert failure is None and problems == []
    assert [phase_name(doing) for doing in steps] == [
        "qpwgraph", "spawn_sushi", "spawn_amp", "sushi_up", "qpwgraph_kept", "links"], steps
    assert [e[:2] for e in events] == [
        ("launch", "qpwgraph"), ("spawn", "sushi"), ("on_start", "sushi"), ("spawn", "amp"),
        ("on_start", "amp"), ("grpc",), ("keep", "qpwgraph"), ("on_start", "qpwgraph"),
        ("links", ["amp", "qpwgraph", "sushi"])], events
    launched = next(e[2] for e in events if e[0] == "launch")
    since = next(e[2] for e in events if e[0] == "keep")
    assert since == pytest.approx(launched, abs=0.05), "its watch counts from its start"
    assert list(procs) == ["qpwgraph", "sushi", "amp"], "in the plan's order, as the state file had it"


def test_a_qpwgraph_that_will_not_stay_up_while_the_rest_starts_is_the_patchbay_warning(tmp_path):
    procs, problems, failure, events, _ = _start_overlapped(tmp_path, keep=lambda proc: None)
    assert failure is None
    assert problems == [rig.qpwgraph_problem(tmp_path)]
    assert "qpwgraph" not in procs and ("on_start", "qpwgraph") not in events
    assert not [e for e in events if e[0] == "links"], "no patchbay running, no links to check"


def test_a_start_that_fails_before_qpwgraph_is_kept_hands_it_on_to_be_stopped(tmp_path):
    """A qpwgraph not kept yet when the start fails is handed on with the
    rest, which the caller stops; it is not left running unknown."""
    procs, problems, failure, events, made = _start_overlapped(tmp_path, ready=False)
    assert failure and "gRPC" in failure
    assert procs["qpwgraph"] is made["qpwgraph"] and ("on_start", "qpwgraph") in events
    assert not [e for e in events if e[0] == "keep"], "a failed start does not wait to believe it"


def test_a_start_abandoned_before_qpwgraph_is_kept_kills_it(tmp_path):
    procs, problems, failure, events, made = _start_overlapped(tmp_path, abandon_after="amp")
    assert failure == "abandoned"
    assert made["qpwgraph"].killed and made["amp"].killed
    assert "qpwgraph" not in procs and ("on_start", "qpwgraph") not in events


def test_up_without_an_agent_watches_qpwgraph_while_the_rest_starts(
    real_supervisor, monkeypatch, capsys
):
    """The forked supervisor starts qpwgraph and keeps it as the agent does
    (C2): one that dies is the patchbay warning, not a child that started
    and exited."""
    import subprocess
    import sys

    from sushi_rig.qpwgraph import QPWGRAPH_ATTEMPTS

    monkeypatch.setattr(rig, "plan_children", lambda *a, **k: [{
        "name": "qpwgraph", "command": ["qpwgraph"], "optional": True,
    }])
    monkeypatch.setattr(rig, "launch_qpwgraph", lambda child, root, env, logs, **k: subprocess.Popen(
        [sys.executable, "-c", "pass"], stdin=subprocess.DEVNULL))
    monkeypatch.setattr(rig, "keep_qpwgraph", lambda proc, *a, **k: (proc.wait(), None)[1])

    assert rig.up(amp=False) == 0

    printed = capsys.readouterr()
    assert f"{QPWGRAPH_ATTEMPTS} attempts" in printed.err, printed.err
    assert "exited" not in printed.err, printed.err


def test_a_start_abandoned_while_qpwgraph_is_kept_kills_it_and_checks_no_links(tmp_path):
    """#349's review: given up while qpwgraph was kept (its retries take up
    to 3 s), the start went on to wait for the links of a rig torn down."""
    procs, problems, failure, events, made = _start_overlapped(tmp_path, abandon_in_keep=True)
    assert failure == "abandoned"
    assert made["qpwgraph"].killed and "qpwgraph" not in procs
    assert not [e for e in events if e[0] == "links"], events


def test_a_start_abandoned_while_a_qpwgraph_that_never_stayed_up_was_kept_checks_no_links(tmp_path):
    procs, problems, failure, events, _ = _start_overlapped(
        tmp_path, abandon_in_keep=True, keep=lambda proc: None)
    assert failure == "abandoned" and "qpwgraph" not in procs
    assert not [e for e in events if e[0] == "links"], events


def test_a_start_whose_child_cannot_be_started_hands_qpwgraph_on_to_be_stopped(tmp_path):
    procs, problems, failure, events, made = _start_overlapped(tmp_path, cannot_spawn="amp")
    assert failure and failure.startswith("amp did not start")
    assert procs["qpwgraph"] is made["qpwgraph"] and ("on_start", "qpwgraph") in events
    assert not [e for e in events if e[0] == "keep"]
