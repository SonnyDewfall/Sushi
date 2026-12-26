"""An amp per channel, run (#128 part 3, docs/adr/0003-amp-per-channel.md):
each channel amp's Carla project and its place in the amp patchbay
(`amp.prepare`), its child in the rig's process group (`rig.plan_children`),
its knobs and the check of its names and ports after the start
(`rig.start_children`, `amp_group`), and how the rig's other readers name it.

The supervisor's half (a channel linked dry when its Carla exits, the others
playing on) is in test_supervisor.py, beside the shared amp's; real Carlas
on a real JACK graph in test_amp_channels_e2e.py, which CI's image runs.
"""

from __future__ import annotations

import dataclasses
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from rig_fixtures import FROZEN_MACHINE, FROZEN_TWO_AMPS

from sushi_rig import amp, amp_group, rig
from sushi_rig.machine import MachineSpec
from sushi_rig.patchbay import child_of_node, parse_patchbay, patchbay_for
from sushi_rig.rigfile import compile_rig, emit_rig, load_rig

SOCKET_1, SOCKET_2 = "Audient iD14:capture_AUX0", "Audient iD14:capture_AUX1"
MODEL = json.dumps({"architecture": "WaveNet", "sample_rate": 48000,
                    "config": {"layers": [{"channels": 8}]}, "weights": [0.0] * 10})


def checkout(tmp_path, models=("Neve 1.nam", "Neve 2.nam")):
    """two-amps.yaml compiled, its base patchbay on the frozen machine, and
    a stand-in for each model named, under `tmp_path` as a checkout."""
    rig_ = load_rig(FROZEN_TWO_AMPS)
    config = emit_rig(rig_)
    (tmp_path / "amp" / "models").mkdir(parents=True)
    for name in models:
        (tmp_path / "amp" / "models" / name).write_text(MODEL)
    (tmp_path / "config.json").write_text(json.dumps(config))
    base = tmp_path / "rig.qpwgraph"
    base.write_text(patchbay_for(compile_rig(rig_)[0], MachineSpec.load(FROZEN_MACHINE), None)[0])
    return config, base


def feeding(patchbay: Path) -> dict[str, set[str]]:
    said: dict[str, set[str]] = {}
    for link in parse_patchbay(patchbay.read_text()):
        said.setdefault(link.in_port, set()).add(link.out_port)
    return said


# --- names ------------------------------------------------------------------------

def test_a_channel_amps_carla_project_names_its_plugin_and_the_shared_amps_is_as_it_was():
    assert "<Name>NAM-in1-amp</Name>" in amp.carla_project("/m.nam", "NAM-in1-amp")
    assert amp.carla_project("/m.nam") == amp.carla_project("/m.nam", "NAM")
    assert "<Name>NAM</Name>" in amp.carla_project("/m.nam")


def test_a_knob_is_sent_on_the_path_of_the_engine_it_is_for():
    assert amp.parameter_message("Output Lvl", 2.0) == ("/Carla/0/set_parameter_value", [1, 2.0])
    assert amp.parameter_message("Output Lvl", 2.0, "Carla-in1-amp")[0] == "/Carla_in1_amp/0/set_parameter_value"


@pytest.mark.parametrize("node, child", [
    ("NAM-in1-amp", "amp-in1-amp"), ("Carla-in2-amp", "amp-in2-amp"),
    ("NAM", "amp"), ("Carla", "amp"), ("sushi", "sushi"), ("Audient iD14", None), ("NAM-", None),
])
def test_a_channel_amps_nodes_are_its_childs(node, child):
    assert child_of_node(node) == child


def test_amp_children_are_the_shared_one_and_each_channels():
    assert amp.amp_child(None) == "amp" and amp.amp_child("in1-amp") == "amp-in1-amp"
    assert all(amp.is_amp_child(n) for n in ("amp", "amp-in1-amp"))
    assert not any(amp.is_amp_child(n) for n in ("amp-", "sushi", "recorder", None))


# --- the amp patchbay and prepare ------------------------------------------------------

def test_each_channel_amp_stands_in_front_of_its_own_channel_alone(tmp_path):
    """One socket feeds a NAM and Sushi at once: in1-amp through NAM-in1-amp,
    in1-dry and the tuner straight from input 1; in2-amp through its own."""
    config, base = checkout(tmp_path)
    out = amp.prepare(tmp_path / "config.json", tmp_path, tmp_path / "run", base=base)
    assert out["warnings"] == []
    said = feeding(out["patchbay"])
    tracks = {t["name"]: f"sushi:audio_input_{t['inputs'][0]['engine_channel']}" for t in config["tracks"]
              if t.get("inputs")}
    assert said[tracks["in1-amp"]] == {"NAM-in1-amp:Output"}
    assert said[tracks["in2-amp"]] == {"NAM-in2-amp:Output"}
    assert said[tracks["in1-dry"]] == {SOCKET_1} and said[tracks["tuner"]] == {SOCKET_1}
    assert said["NAM-in1-amp:Input"] == {SOCKET_1} and said["NAM-in2-amp:Input"] == {SOCKET_2}
    assert "NAM:Input" not in said


def test_prepare_writes_a_project_for_each_channel_amp_with_its_names_and_port(tmp_path):
    checkout(tmp_path)
    out = amp.prepare(tmp_path / "config.json", tmp_path, tmp_path / "run", base=tmp_path / "rig.qpwgraph")
    assert "project" not in out, "the shared amp's keys are absent: no shared Carla starts"
    assert [(a["child"], a["engine"], a["client"], a["osc_port"]) for a in out["amps"]] == [
        ("amp-in1-amp", "Carla-in1-amp", "NAM-in1-amp", 22760),
        ("amp-in2-amp", "Carla-in2-amp", "NAM-in2-amp", 22770),
    ]
    first = out["amps"][0]
    assert first["project"] == tmp_path / "run" / "amp-in1-amp.carxp"
    text = first["project"].read_text()
    assert "<Name>NAM-in1-amp</Name>" in text and str(tmp_path / "amp" / "models" / "Neve 2.nam") in text
    assert first["values"] == {"Input Lvl": 2.0, "Output Lvl": -3.0, "Quality": 1.0}


def test_a_channel_whose_model_is_missing_plays_dry_and_the_other_amp_starts(tmp_path):
    config, base = checkout(tmp_path, models=("Neve 1.nam",))
    out = amp.prepare(tmp_path / "config.json", tmp_path, tmp_path / "run", base=base)
    assert [a["channel"] for a in out["amps"]] == ["in2-amp"]
    [warning] = out["warnings"]
    assert warning.startswith("NO AMP on channel in1-amp: it plays DRY")
    said = feeding(out["patchbay"])
    assert said["sushi:audio_input_0"] == {SOCKET_1}, "in1-amp straight from its socket"
    assert said["sushi:audio_input_2"] == {"NAM-in2-amp:Output"}


def test_with_no_channel_amp_left_the_base_patchbay_plays_every_channel_dry(tmp_path):
    checkout(tmp_path, models=())
    out = amp.prepare(tmp_path / "config.json", tmp_path, tmp_path / "run", base=tmp_path / "rig.qpwgraph")
    assert set(out) == {"warnings"} and len(out["warnings"]) == 2


def test_a_channel_amp_with_nothing_feeding_its_channel_is_said_unwired(tmp_path):
    checkout(tmp_path)
    base = tmp_path / "rig.qpwgraph"
    base.write_text(base.read_text().replace("sushi:audio_input_2", "sushi:audio_input_5"))
    out = amp.prepare(tmp_path / "config.json", tmp_path, tmp_path / "run", base=base)
    assert any(w.startswith("THE AMP OF CHANNEL in2-amp IS NOT WIRED") for w in out["warnings"]), out["warnings"]


def test_amp_model_on_the_command_line_is_refused_for_channel_amps(tmp_path):
    checkout(tmp_path)
    with pytest.raises(amp.AmpError, match="--amp-model sets the one shared amp.*in1-amp, in2-amp"):
        amp.prepare(tmp_path / "config.json", tmp_path, tmp_path / "run", "amp/models/Neve 1.nam")


def test_a_model_chosen_for_one_channels_amp_is_what_its_project_loads_and_the_other_keeps_its_own(tmp_path):
    """#128 part 5: what `restart` brings back after a model change of one
    channel's amp (`channel_amp_models`): that channel's project loads it,
    and its entry says it runs it, as `prepare` stores a model; the other's
    is its rig file's. One for a channel with no amp of its own is said."""
    checkout(tmp_path)
    out = amp.prepare(tmp_path / "config.json", tmp_path, tmp_path / "run", base=tmp_path / "rig.qpwgraph",
                      channel_models={"in1-amp": "Neve 1.nam", "in1-dry": "Neve 2.nam"})
    first, second = out["amps"]
    assert first["model"] == "amp/models/Neve 1.nam"
    assert str(tmp_path / "amp" / "models" / "Neve 1.nam") in first["project"].read_text()
    assert str(tmp_path / "amp" / "models" / "Neve 1.nam") in second["project"].read_text(), "its rig file's"
    assert out["warnings"] == ["the model 'Neve 2.nam' chosen for channel in1-dry's own amp is not used: channel "
                               "in1-dry has no amp of its own in this rig any longer"]


def test_a_chosen_channel_model_that_is_gone_plays_that_channel_dry_and_said(tmp_path):
    checkout(tmp_path)
    out = amp.prepare(tmp_path / "config.json", tmp_path, tmp_path / "run", base=tmp_path / "rig.qpwgraph",
                      channel_models={"in2-amp": "Gone.nam"})
    assert [a["channel"] for a in out["amps"]] == ["in1-amp"]
    assert out["warnings"][0].startswith("NO AMP on channel in2-amp: it plays DRY")


def test_the_state_file_records_each_channel_amps_model_and_restart_keeps_only_the_chosen_ones():
    launch = rig.Launch(root=Path("/r"), config_name="t", config=Path("/r/t.json"), children=[], amp_model=None,
                        amp_values={}, amp_requested=True, amp_model_requested=None, rig_source="t",
                        machine_file=Path("/m.yaml"),
                        channel_amps=({"channel": "a", "model": "amp/models/A.nam"},
                                      {"channel": "b", "model": "amp/models/New.nam"}),
                        channel_amp_models_requested={"b": "New.nam"})
    state = rig.state_record(launch, supervisor_pid=1, pgid=1, children={}, log_dir=Path("/l"), started_at="t")
    assert state["channel_amp_models"] == {"a": "amp/models/A.nam", "b": "amp/models/New.nam"}
    assert state["channel_amp_models_requested"] == {"b": "New.nam"}
    assert rig.restart_arguments(state)[1]["channel_amp_models"] == {"b": "New.nam"}
    plain = rig.state_record(dataclasses.replace(launch, channel_amps=(), channel_amp_models_requested={}),
                          supervisor_pid=1, pgid=1, children={}, log_dir=Path("/l"), started_at="t")
    assert "channel_amp_models" not in plain and "channel_amp_models_requested" not in plain
    assert "channel_amp_models" not in rig.restart_arguments(plain)[1]


def test_a_channel_model_change_rewrites_only_that_channels_record():
    state = {"children": {"amp-a": 1, "amp-b": 2}, "channel_amp_models": {"a": "amp/models/A.nam",
                                                                        "b": "amp/models/B.nam"},
             "channel_amp_models_requested": {"b": "B.nam"}}
    after = rig.channel_amp_restarted_state(state, channel="a", child="amp-a", model="amp/models/C.nam",
                                            override="C.nam", pid=9)
    assert after["children"] == {"amp-a": 9, "amp-b": 2}
    assert after["channel_amp_models"] == {"a": "amp/models/C.nam", "b": "amp/models/B.nam"}
    assert after["channel_amp_models_requested"] == {"a": "C.nam", "b": "B.nam"}
    back = rig.channel_amp_restarted_state(after, channel="b", child="amp-b", model="amp/models/B0.nam",
                                           override=None, pid=10)
    assert back["channel_amp_models_requested"] == {"a": "C.nam"}, "the rig file's own: no override kept"


def test_dry_ports_and_unwired_amp_read_one_amp_of_several(tmp_path):
    checkout(tmp_path)
    out = amp.prepare(tmp_path / "config.json", tmp_path, tmp_path / "run", base=tmp_path / "rig.qpwgraph")
    xml = out["patchbay"].read_text()
    assert amp.dry_ports(xml, "NAM-in2-amp") == ([SOCKET_2], ["sushi:audio_input_2"])
    assert amp.dry_ports(xml) == ([], [])
    assert amp.unwired_amp(xml, "NAM-in1-amp") == []
    assert amp.unwired_amp(xml) == ["into NAM:Input", "out of NAM:Output"]


# --- the process group -----------------------------------------------------------

def test_each_channel_amp_is_a_child_with_its_engine_name_and_osc_port_in_its_environment(tmp_path):
    checkout(tmp_path)
    out = amp.prepare(tmp_path / "config.json", tmp_path, tmp_path / "run", base=tmp_path / "rig.qpwgraph")
    plan = rig.plan_children(tmp_path, tmp_path / "config.json", channel_amps=out["amps"], quantum=256)
    by_name = {c["name"]: c for c in plan}
    assert "amp" not in by_name
    child = by_name["amp-in2-amp"]
    assert child["command"] == ["pw-jack", "carla", "-n", str(tmp_path / "run" / "amp-in2-amp.carxp")]
    assert child["optional"] is True
    env = rig.child_environment({"CARLA_OSC_UDP_PORT": "1"}, child)
    assert (env["CARLA_CLIENT_NAME"], env["CARLA_OSC_TCP_PORT"], env["CARLA_OSC_UDP_PORT"]) == (
        "Carla-in2-amp", "22770", "22770")
    assert env["PIPEWIRE_QUANTUM"] == by_name["sushi"]["env_set"]["PIPEWIRE_QUANTUM"]
    assert rig.amp_project_of(plan) is None


def test_a_launch_keeps_what_the_start_needs_of_each_channel_amp(tmp_path):
    checkout(tmp_path)
    out = amp.prepare(tmp_path / "config.json", tmp_path, tmp_path / "run", base=tmp_path / "rig.qpwgraph")
    kept = rig._launch_amp(out["amps"][0])
    assert set(kept) == {"channel", "child", "engine", "client", "osc_port", "model", "values"}


class _Running:
    def __init__(self, pid=4321, code=None):
        self.pid, self.returncode = pid, code

    def poll(self):
        return self.returncode


def _start(tmp_path, amps, *, replay=None, check=None, dead=()):
    plan = [{"name": n, "command": [n], "optional": n != "sushi"}
            for n in ("sushi", *(a["child"] for a in amps))]
    launch = SimpleNamespace(root=tmp_path, children=plan, amp_model=None, amp_values={}, channel_amps=tuple(amps))
    return rig.start_children(
        launch, env={}, logs=tmp_path,
        spawn=lambda command, *, cwd, env, log: _Running(code=1 if command[0] in dead else None),
        launch_qpwgraph=lambda *a, **k: None, keep_qpwgraph=lambda *a, **k: None,
        sushi_ready=lambda alive: True, link_problems=lambda *a: [], replay_amp=lambda values: None,
        replay_channel_amp=replay, channel_amp_problems=check)


AMPS = ({"channel": "a", "child": "amp-a", "engine": "Carla-a", "client": "NAM-a", "osc_port": 22760,
         "values": {"Input Lvl": 1.0}},
        {"channel": "b", "child": "amp-b", "engine": "Carla-b", "client": "NAM-b", "osc_port": 22770,
         "values": {}})


def test_the_start_restores_each_running_channel_amps_knobs_and_checks_it(tmp_path):
    replayed, checked = [], []
    procs, problems, failure = _start(
        tmp_path, AMPS, replay=lambda a: replayed.append(a["child"]),
        check=lambda amps, procs: checked.append(([a["child"] for a in amps], sorted(procs))) or ["said"],
        dead=("amp-b",))
    assert failure is None
    assert replayed == ["amp-a"], "not a Carla that exited"
    assert checked == [(["amp-a"], ["amp-a"])]
    assert "said" in problems
    assert any("amp-b exited during startup" in p and "channel b has NO AMP" in p for p in problems)


def test_each_channel_amps_knobs_go_to_its_own_osc_port_and_engine(tmp_path, monkeypatch):
    """#128 part 3's review, L2 (mutant R5): the start's own replay, with no
    stand-in, sends each channel amp's values to the port and engine its
    entry names, never the shared amp's (22752, `/Carla`), where they would
    reach nothing or the wrong Carla. Then through the real sender to an OSC
    listener on that port, so the path is the engine's."""
    from carla_fake import OscCarla

    sent = []
    monkeypatch.setattr(rig, "_replay_amp", lambda values, timeout=5.0, **where: sent.append((dict(values), where)))
    _, problems, failure = _start(tmp_path, AMPS, check=lambda amps, procs: [])
    assert failure is None, problems
    assert sent == [({"Input Lvl": 1.0}, {"port": 22760, "engine": "Carla-a"}),
                    ({}, {"port": 22770, "engine": "Carla-b"})]
    monkeypatch.undo()

    with OscCarla() as carla:
        amps = ({**AMPS[0], "osc_port": carla.port},)
        _, problems, failure = _start(tmp_path, amps, check=lambda amps, procs: [])
        assert failure is None and problems == [], problems
        assert carla.got.wait(5)
        assert carla.received == [("/Carla_a/0/set_parameter_value", [amp.PARAMETER_INDEX["Input Lvl"], 1.0])]


def test_a_knob_replay_or_a_check_that_fails_is_a_warning_not_a_failed_start(tmp_path):
    def replay(a):
        raise RuntimeError("Carla's OSC server never came up")

    def check(amps, procs):
        raise OSError("no pw-dump")

    _, problems, failure = _start(tmp_path, AMPS, replay=replay, check=check)
    assert failure is None
    assert "channel a's amp parameters not restored: Carla's OSC server never came up" in problems
    assert any(p.startswith("could not check the channel amps' names and ports: OSError") for p in problems)


def test_a_dead_channel_amp_is_not_sounding_by_its_recorded_pid():
    state = {"children": {"sushi": 1, "amp-a": 2, "amp-b": 3}}
    assert rig.not_sounding(state, alive=lambda pid: pid != 3) == ["amp-b (pid 3) is not running"]


# --- amp_group: the checks after the start ---------------------------------------------

def test_a_channel_amp_with_its_ports_has_no_port_problem_and_one_renamed_is_said():
    ports = {"NAM-a:Input", "NAM-a:Output", "Carla.01/NAM-b:Input", "Carla.01/NAM-b:Output", "sushi:audio_input_0"}
    [said] = amp_group.port_problems(AMPS, ports)
    assert said.startswith("channel b's amp has no port NAM-b:Input or NAM-b:Output")
    assert "Carla.01/NAM-b:Input" in said and "name was taken" in said
    [none] = amp_group.port_problems(AMPS[1:], {"sushi:audio_input_0"})
    assert "registered no ports" in none


def test_the_identity_check_waits_for_the_ports_carla_registers_after_its_osc(monkeypatch):
    """#128 part 3's review, L1: a real Carla answered OSC 30 to 80 ms before
    its NAM-<channel> ports appeared, and a check at once said they were
    missing two times in five. It looks again until they are there, within
    a bound, and says only what is still missing then."""
    monkeypatch.setattr(amp_group, "osc_problems", lambda *args, **kwargs: [])
    both = {"NAM-a:Input", "NAM-a:Output", "NAM-b:Input", "NAM-b:Output"}
    looks = iter([set(), {"NAM-a:Input", "NAM-a:Output"}, both])
    now = [0.0]
    slept = []

    def sleep(seconds):
        slept.append(seconds)
        now[0] += seconds

    assert amp_group.identity_problems(AMPS, {}, ports=lambda: next(looks), sleep=sleep,
                                       clock=lambda: now[0]) == []
    assert slept == [amp_group.PORTS_EVERY] * 2, "looked again until both were there, and no longer"

    slept.clear()
    said = amp_group.identity_problems(AMPS, {}, ports=lambda: {"NAM-a:Input", "NAM-a:Output"}, sleep=sleep,
                                       clock=lambda: now[0], settle=1.0, every=0.25)
    assert len(slept) == 4 and len(said) == 1 and said[0].startswith("channel b's amp")


def _holders(table):
    return lambda protocol, port: set(table.get((protocol, port), ()))


def test_an_osc_port_held_by_the_amps_own_process_or_one_under_it_is_no_problem():
    held = _holders({("udp", 22760): {11}, ("tcp", 22760): {12}, ("udp", 22770): {20}, ("tcp", 22770): {20}})
    family = {10: {10, 11, 12}, 20: {20}}
    assert amp_group.osc_problems(AMPS, {"amp-a": 10, "amp-b": 20}, held, family.__getitem__) == []


def test_an_osc_port_held_by_another_process_or_moved_or_unheld_is_said():
    held = _holders({("udp", 22760): {99}, ("tcp", 22760): {99}, ("udp", 22761): {10}, ("tcp", 22761): {10}})
    said = amp_group.osc_problems(AMPS, {"amp-a": 10, "amp-b": 20}, held, lambda pid: {pid},
                                  names=lambda pid: "carla" if pid == 99 else "")
    assert said[0] == ("channel a's amp does not hold its OSC port 22760/udp: pid 99 (carla) does, and its "
                       "Carla took 22761 instead, so its knobs are sent to another process")
    assert said[2].startswith("nothing holds channel b's OSC port 22770/udp")
    held = _holders({("udp", 22763): {10}, ("tcp", 22760): {10}})
    [moved] = amp_group.osc_problems(AMPS[:1], {"amp-a": 10}, held, lambda pid: {pid})
    assert moved.startswith("channel a's amp holds OSC port 22763/udp, not the 22760 it was given")


def test_the_proc_tables_are_read_by_port_and_state():
    table = ("  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode\n"
             "   0: 0100007F:58D8 00000000:0000 0A 00000000:00000000 00:00000000 00000000  1000        0 4242 1\n"
             "   1: 0100007F:58D8 0100007F:9C40 01 00000000:00000000 00:00000000 00000000  1000        0 4343 1\n"
             "   2: 00000000:58E2 00000000:0000 07 00000000:00000000 00:00000000 00000000  1000        0 4444 1\n")
    assert amp_group.sockets_on(table, 22744, listening=True) == {4242}
    assert amp_group.sockets_on(table, 22744, listening=False) == {4242, 4343}
    assert amp_group.sockets_on(table, 22754, listening=False) == {4444}
    assert amp_group.parent_of("123 (carla (x) y) S 77 123 123 0") == 77


def _udp_and_tcp_on_one_port():
    """A UDP socket and a listening TCP one on the same loopback port, as a
    Carla's OSC port is. The UDP port is the system's choice and TCP's may
    be held already (an EADDRINUSE seen in a full gate, about 1 in 70 alone
    here), so another pair is tried, as carla_fake's is."""
    import socket

    for _ in range(20):
        udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        udp.bind(("127.0.0.1", 0))
        port = udp.getsockname()[1]
        tcp = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        tcp.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            # listen too: beside a socket bound to the port and not listening,
            # SO_REUSEADDR lets the bind through and the listen refuses.
            tcp.bind(("127.0.0.1", port))
            tcp.listen()
        except OSError:
            tcp.close()
            udp.close()
            continue
        return udp, tcp, port
    raise OSError("no loopback port was free for both UDP and TCP in 20 tries")


def test_the_proc_readers_find_this_process_holding_a_port_it_binds():
    import os

    udp, tcp, port = _udp_and_tcp_on_one_port()
    with udp, tcp:
        assert os.getpid() in amp_group.socket_holders("udp", port)
        assert os.getpid() in amp_group.socket_holders("tcp", port)
    assert os.getpid() in amp_group.process_tree(os.getppid())


def test_a_channel_amp_is_wired_from_its_roles_one_port_and_refused_on_a_role_of_two(tmp_path):
    """#417's review, L6: NAM is mono, so a channel amp's role must be one
    port in the run's machine file; one of two ports plays dry, said, and
    the other amps start. With the frozen machine each is one port."""
    import yaml

    config, base = checkout(tmp_path)
    out = amp.prepare(tmp_path / "config.json", tmp_path, tmp_path / "run", base=base, machine_file=FROZEN_MACHINE)
    assert out["warnings"] == [] and [a["port"] for a in out["amps"]] == [SOCKET_1, SOCKET_2]
    machine = yaml.safe_load(FROZEN_MACHINE.read_text())
    machine["roles"]["vocal-in"] = {"ports": [SOCKET_2, "Audient iD14:capture_AUX2"]}
    two = tmp_path / "two.yaml"
    two.write_text(yaml.safe_dump(machine))
    out = amp.prepare(tmp_path / "config.json", tmp_path, tmp_path / "run2", base=base, machine_file=two)
    assert [a["channel"] for a in out["amps"]] == ["in1-amp"]
    [warning] = out["warnings"]
    assert warning.startswith("NO AMP on channel in2-amp: it plays DRY") and "'vocal-in' 2 ports" in warning
    assert feeding(out["patchbay"])["sushi:audio_input_2"] == {SOCKET_2}


def test_only_the_roles_port_goes_through_a_channel_amp():
    base = ('<!DOCTYPE patchbay>\n<patchbay version="0.9.2" name="t">\n <items>\n'
            '  <item node-type="pipewire" port-type="pipewire-audio">\n'
            '   <output node="iface" port="iface:a"/>\n   <input node="sushi" port="sushi:audio_input_0"/>\n  </item>\n'
            '  <item node-type="pipewire" port-type="pipewire-audio">\n'
            '   <output node="iface" port="iface:b"/>\n   <input node="sushi" port="sushi:audio_input_0"/>\n  </item>\n'
            ' </items>\n</patchbay>\n')
    links = {(l.out_port, l.in_port) for l in parse_patchbay(
        amp.channel_amps_patchbay(base, [("NAM-x", ["sushi:audio_input_0"], "iface:a")]))}
    assert links == {("NAM-x:Output", "sushi:audio_input_0"), ("iface:a", "NAM-x:Input"),
                     ("iface:b", "sushi:audio_input_0")}


def test_a_restart_onto_a_rig_without_that_channels_amp_drops_its_chosen_model_for_good(
        runtime, monkeypatch, tmp_path, frozen_root):
    """#128 part 5's review, L1: `prepare_launch` keeps a model chosen for a
    channel's amp only while a channel amp of the run plays it. A restart
    onto a rig where in2-amp has no amp of its own warns once that the
    choice is dropped, and the run's state file no longer holds it: so a
    live switch is not refused for it, and the next restart does not ask
    for it, or warn again."""
    import yaml
    from rig_fixtures import stand_in_plugins

    from sushi_rig import agent, patchbay

    dump = (Path(__file__).parent / "fixtures" / "pw-dump-rig.json").read_text()
    monkeypatch.setattr(patchbay, "read_pw_dump", lambda *a, **k: dump)
    monkeypatch.setattr(rig, "checkout_root", lambda: frozen_root)
    monkeypatch.setattr(rig, "port_is_open", lambda *a, **k: False)
    folder = stand_in_plugins(tmp_path / "plugins")
    monkeypatch.setattr(rig, "plugins_folder", lambda root: folder)
    rigs = frozen_root / "config" / "rigs"
    document = yaml.safe_load(FROZEN_TWO_AMPS.read_text())
    (rigs / "two-amps.yaml").write_text(yaml.safe_dump(document, sort_keys=False))
    del document["channels"][2]["amp"]
    document["name"] = "one-amp"
    (rigs / "one-amp.yaml").write_text(yaml.safe_dump(document, sort_keys=False))
    chosen = {"in2-amp": "Neve 2.nam"}

    kept = rig.prepare_launch("two-amps", amp=True, warn=lambda w: None, machine=str(FROZEN_MACHINE),
                              channel_amp_models=chosen)
    assert kept.channel_amp_models_requested == chosen, "a channel amp of this run plays it"
    heard: list[str] = []
    launch = rig.prepare_launch("one-amp", amp=True, warn=heard.append, machine=str(FROZEN_MACHINE),
                                channel_amp_models=chosen)
    assert [a["channel"] for a in launch.channel_amps] == ["in1-amp"]
    assert launch.channel_amp_models_requested == {}
    assert [w for w in heard if "in2-amp" in w and "not used" in w], heard
    state = rig.state_record(launch, supervisor_pid=1, pgid=1, children={}, log_dir=tmp_path, started_at="t")
    assert "channel_amp_models_requested" not in state
    assert agent.state_blockers(state) == [], "nothing chosen is left to rule a live switch out"
    assert "channel_amp_models" not in rig.restart_arguments(state)[1], "the next restart asks for nothing"
