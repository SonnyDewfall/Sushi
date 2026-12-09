"""The quantum the rig asks PipeWire for: 128 by default (`rig.QUANTUM`),
another for one start with `up --quantum N`, kept by a restart and a switch,
and recorded where the run is (the state file, the play log, doctor's check,
the recorder's plan).

The owner's loopback measured the interface alone at 28-29.5 ms round trip
at 256, 20.4 ms at 128 and 15.7 ms at 64, so the default went from 256 to
128 on 8 Dec 2026. Going back is the one line `QUANTUM = 256` in rig.py.
No PipeWire or Sushi here: what each layer asks for, as data.
"""

from __future__ import annotations

import ast
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from sushi_rig import agent_client, cli, doctor, rig
from sushi_rig.agent import AgentError, lifecycle_arguments, switch_steps
from sushi_rig.playlog import PlayLog
from sushi_rig.rig import (
    QUANTA, QUANTUM, RATE, Launch, RigError, describe_rig, plan_children, prepare_launch, quantum_of,
    quantum_refusal, restart_arguments, state_record,
)
from sushi_rig.supervisor import parse_lifecycle


STATE = {"config_name": "board", "pgid": 4000, "children": {"sushi": 4002}, "amp_requested": True,
         "visualiser_tap_requested": True, "started_at": "2026-12-08T20:00:00+00:00"}


def quanta_asked(children: list[dict]) -> dict[str, str]:
    return {child["name"]: child["env_set"]["PIPEWIRE_QUANTUM"]
            for child in children if "PIPEWIRE_QUANTUM" in (child.get("env_set") or {})}


# --------------------------------------------------------------------------- #
# The default, and the one line that sets it
# --------------------------------------------------------------------------- #

def test_the_default_is_one_line_in_rig_py():
    """The owner's step back to 256 is one line: `QUANTUM = 256`. Pinned so
    that it stays one assignment, not a value spread across files, and not
    its value: with that line changed, every test here still passes (#334's
    review)."""
    source = Path(rig.__file__).read_text()
    assigned = [node for node in ast.parse(source).body if isinstance(node, ast.Assign)
                and any(getattr(t, "id", None) == "QUANTUM" for t in node.targets)]
    assert len(assigned) == 1 and ast.literal_eval(assigned[0].value) == QUANTUM
    assert QUANTUM in QUANTA
    assert "QUANTUM = 256" in source, "the comment names the line to go back with"
    assert QUANTA == (64, 128, 256, 512) and RATE == 48000


def test_every_child_in_the_audio_path_asks_for_the_same_quantum(tmp_path):
    config = tmp_path / "board.json"
    kwargs = dict(amp_project=tmp_path / "amp.carxp", patchbay=tmp_path / "rig.qpwgraph",
                  recorder_socket=tmp_path / "recorder.sock")
    assert quanta_asked(plan_children(tmp_path, config, **kwargs)) == {
        "recorder": f"{QUANTUM}/48000", "sushi": f"{QUANTUM}/48000", "amp": f"{QUANTUM}/48000"}
    for quantum in QUANTA:
        asked = quanta_asked(plan_children(tmp_path, config, quantum=quantum, **kwargs))
        assert set(asked.values()) == {f"{quantum}/48000"} and len(asked) == 3


def test_prepare_launch_asks_every_audio_child_for_the_quantum_it_was_given(runtime, monkeypatch, tmp_path,
                                                                          frozen_root):
    """#334's review: nothing showed that `prepare_launch` hands its quantum
    to `plan_children`; without it the state file said 64 while Sushi, Carla
    and the recorder ran at the default. A real frozen rig with an amp,
    compiled and wired against the captured graph."""
    from rig_fixtures import FROZEN_MACHINE, stand_in_plugins

    from sushi_rig import patchbay

    dump = (Path(__file__).parent / "fixtures" / "pw-dump-rig.json").read_text()
    monkeypatch.setattr(patchbay, "read_pw_dump", lambda *a, **k: dump)
    monkeypatch.setattr(rig, "checkout_root", lambda: frozen_root)
    monkeypatch.setattr(rig, "port_is_open", lambda *a, **k: False)
    folder = stand_in_plugins(tmp_path / "plugins")
    monkeypatch.setattr(rig, "plugins_folder", lambda root: folder)
    launch = prepare_launch("electric-clean", amp=True, warn=lambda w: None, machine=str(FROZEN_MACHINE),
                            quantum=64)
    asked = quanta_asked(launch.children)
    assert {"sushi", "amp", "recorder"} <= set(asked), asked
    assert set(asked.values()) == {"64/48000"}
    assert launch.quantum == 64 and launch.quantum_requested == 64


@pytest.mark.parametrize("bad", [100, 0, 1024, "128", 128.0, True])
def test_a_quantum_the_rig_does_not_run_at_is_refused_before_anything_starts(bad, runtime):
    assert all(quantum_refusal(q) is None for q in QUANTA)
    said = quantum_refusal(bad)
    assert said and "64, 128, 256, 512" in said
    with pytest.raises(RigError, match="Nothing was started"):
        prepare_launch("board", quantum=bad)
    with pytest.raises(RigError, match="Nothing was stopped"):
        rig.restart(quantum=bad)


def test_quantum_of_reads_what_plan_children_sets_and_nothing_else():
    assert quantum_of("128/48000") == 128 and quantum_of("64/48000") == 64 and quantum_of("512") == 512
    for other in (None, "", "100/48000", "256/44100", "x/48000", "/48000", "-128/48000"):
        assert quantum_of(other) is None, other


# --------------------------------------------------------------------------- #
# Kept by a restart and a switch; recorded in the state file
# --------------------------------------------------------------------------- #

def launch(**over) -> Launch:
    fields = dict(root=None, config_name="board", config="/run/board.json", children=[], amp_model=None,
                  amp_values={}, amp_requested=True, amp_model_requested=None,
                  rig_source="config/rigs/board.yaml", machine_file=None)
    fields.update(over)
    return Launch(**fields)


def record_of(launched: Launch) -> dict:
    return state_record(launched, supervisor_pid=4000, pgid=4000, children={"sushi": 4002},
                        log_dir="/logs", started_at="2026-12-08T20:00:00+00:00")


def test_the_state_file_records_the_quantum_and_whether_it_was_asked_for():
    default = record_of(launch(quantum=QUANTUM))
    assert default["quantum"] == QUANTUM and "quantum_requested" not in default
    asked = record_of(launch(quantum=64, quantum_requested=64))
    assert asked["quantum"] == 64 and asked["quantum_requested"] == 64
    described = describe_rig(asked, alive=lambda pid: True, group_alive=lambda pgid: True, tap_record={})
    assert described["quantum"] == 64
    assert "  quantum    64 samples at 48000 Hz (asked of PipeWire)" in rig.status_lines(described)
    assert "quantum" not in describe_rig(STATE, alive=lambda pid: True, group_alive=lambda pgid: True,
                                         tap_record={}), "a state file from before says nothing, not a guess"


def test_a_restart_keeps_a_quantum_asked_for_and_follows_the_default_otherwise():
    assert restart_arguments({**STATE, "quantum": 64, "quantum_requested": 64})[1]["quantum"] == 64
    assert "quantum" not in restart_arguments({**STATE, "quantum": 128})[1], (
        "a start that took QUANTUM comes back on what QUANTUM says then")
    assert "quantum" not in restart_arguments({**STATE, "quantum_requested": 100})[1]
    assert switch_steps({**STATE, "quantum": 256, "quantum_requested": 256}, "lead")[1][-2:] == [
        "--quantum", "256"]
    assert "--quantum" not in switch_steps({**STATE, "quantum": 128}, "lead")[1]


# --------------------------------------------------------------------------- #
# Through the agent and the CLI
# --------------------------------------------------------------------------- #

def test_the_agent_turns_quantum_into_the_option_and_refuses_one_it_does_not_run_at():
    assert lifecycle_arguments("up", {"config_name": "x", "quantum": 64}) == ["up", "x", "--quantum", "64"]
    assert lifecycle_arguments("up", {"config_name": "x"}, quantum=256) == ["up", "x", "--quantum", "256"]
    assert lifecycle_arguments("up", {"config_name": "x"}) == ["up", "x"]
    assert lifecycle_arguments("restart", {"quantum": 512}) == ["restart", "--quantum", "512"]
    assert lifecycle_arguments("restart", {"amp": True, "quantum": 64}) == ["restart", "--amp", "--quantum", "64"]
    for bad in (100, "64", True):
        with pytest.raises(AgentError, match="'quantum'"):
            lifecycle_arguments("up", {"config_name": "x", "quantum": bad})


def test_the_supervisor_reads_the_option_back_and_refuses_anything_else():
    assert parse_lifecycle(["up", "x", "--quantum", "64"])[1]["quantum"] == 64
    assert "quantum" not in parse_lifecycle(["up", "x"])[1]
    assert parse_lifecycle(["restart", "--quantum", "256"]) == ("restart", {"quantum": 256})
    assert parse_lifecycle(["restart", "--amp", "--quantum", "64"]) == ("restart", {"amp": True, "quantum": 64})
    assert parse_lifecycle(["restart"]) == ("restart", {})
    for bad in (["up", "x", "--quantum", "100"], ["up", "x", "--quantum"], ["restart", "--quantum", "x"],
                ["restart", "--quantum", "64", "--amp"]):
        with pytest.raises(ValueError):
            parse_lifecycle(bad)


def namespace(**over):
    fields = dict(config_name="board", rig=False, headless=True, amp=True, amp_model=None,
                  visualiser_tap=True, muted=False, setlist=None, song=None, force=False,
                  amp_on=False, discard=False, quantum=None)
    fields.update(over)
    return SimpleNamespace(**fields)


def test_the_cli_sends_quantum_to_the_agent_only_when_asked():
    assert agent_client.lifecycle_request("up", namespace(quantum=64))[1]["quantum"] == 64
    assert "quantum" not in agent_client.lifecycle_request("up", namespace())[1]
    assert agent_client.lifecycle_request("restart", namespace(quantum=256)) == ("/rig/restart", {"quantum": 256})


def test_the_cli_takes_quantum_on_up_and_restart_and_acts_on_it_directly(monkeypatch):
    calls = []
    monkeypatch.setattr(rig, "up", lambda name, **kw: calls.append(("up", kw.get("quantum"))) or 0)
    monkeypatch.setattr(rig, "restart", lambda **kw: calls.append(("restart", kw)) or 0)

    def absent(base, *args, **kwargs):
        raise agent_client.Absent(f"nothing is listening at {base}")

    monkeypatch.setattr(agent_client, "probe", absent)
    assert cli._main(["up", "board", "--quantum", "64", "--direct"]) == 0
    assert cli._main(["up", "board", "--direct"]) == 0
    assert cli._main(["restart", "--quantum", "256", "--direct"]) == 0
    assert cli._main(["restart", "--amp", "--direct"]) == 0
    assert calls == [("up", 64), ("up", None), ("restart", {"quantum": 256}), ("restart", {"amp": True})]
    with pytest.raises(SystemExit):
        cli._main(["up", "board", "--quantum", "100", "--direct"])


# --------------------------------------------------------------------------- #
# Doctor and the play log
# --------------------------------------------------------------------------- #

def test_doctor_checks_sushi_against_the_quantum_the_running_rig_asked_for():
    assert doctor.expected_quantum({"running": True, "quantum": 64}, QUANTUM) == 64
    assert doctor.expected_quantum({"running": False, "quantum": 64}, QUANTUM) == QUANTUM
    assert doctor.expected_quantum({"running": False}, QUANTUM) == QUANTUM
    assert doctor.expected_quantum({"running": True}, QUANTUM) == 256, (
        "a rig left up across the change was started at 256, before the quantum was recorded")


def test_doctor_reads_an_orphaned_rigs_quantum_from_its_state_file():
    """#334's review: `describe_rig` says nothing of an orphaned rig but
    that it is, so doctor expected the default and blamed an override for a
    rig still playing at the quantum it was started with."""
    state = {**STATE, "quantum": 64, "supervisor_pid": 4000}
    orphaned = describe_rig(state, alive=lambda pid: False, group_alive=lambda pgid: True, tap_record={})
    assert orphaned["verdict"] == "orphaned" and "quantum" not in orphaned
    assert doctor.expected_quantum(orphaned, QUANTUM, state) == 64
    unrecorded = {k: v for k, v in state.items() if k != "quantum"}
    assert doctor.expected_quantum(orphaned, QUANTUM, unrecorded) == 256, "started before it was recorded"
    gone = describe_rig(state, alive=lambda pid: False, group_alive=lambda pgid: False, tap_record={})
    assert doctor.expected_quantum(gone, QUANTUM, state) == QUANTUM, "a rig that is not up: the default"


def test_the_play_log_says_the_quantum_a_start_asked_for():
    log = PlayLog(Path("/nonexistent"), say=lambda m: None)
    log.lifecycle("up", ok=True, seconds=1.0, marks=[], rig="board", quantum=128)
    assert json.loads(log._pending[-1])["quantum"] == 128
    log.lifecycle("down", ok=True, seconds=1.0, marks=[], rig="board")
    assert "quantum" not in json.loads(log._pending[-1])



def test_the_agent_logs_the_quantum_the_run_it_started_asked_for():
    """The play log's start and restart say the quantum of the run that
    began (`Launch.quantum`), from the supervisor holding it; a stop does
    not, and neither does a run the agent did not start itself."""
    from sushi_rig.agent import Agent
    from sushi_rig.supervisor import Outcome

    events: list[dict] = []

    class Log:
        def lifecycle(self, command, **fields):
            events.append({"command": command, **fields})

    agent = Agent(describe=lambda: {}, playlog=Log())
    agent.supervisor = SimpleNamespace(run=agent.run, marks=[],
                                       held=SimpleNamespace(launch=SimpleNamespace(quantum=64)))
    for args in (["up", "board", "--quantum", "64"], ["restart"], ["down"]):
        agent._playlog_lifecycle(args, Outcome(True, 0, "", ""), 0.0, "board")
    assert [e["quantum"] for e in events] == [64, 64, None]
    agent.supervisor = SimpleNamespace(run=lambda args: None, marks=[],
                                       held=SimpleNamespace(launch=SimpleNamespace(quantum=64)))
    agent._playlog_lifecycle(["up", "board"], Outcome(True, 0, "", ""), 0.0, None)
    assert events[-1]["quantum"] is None
