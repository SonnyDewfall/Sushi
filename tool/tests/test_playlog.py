"""The play log (playlog.py): what the agent writes while a rig is up.

The pure parts are tested on their own: /proc and /sys read from fake trees,
the latency chain from a pw-dump taken off a real PipeWire 1.0.5 (two ALSA
null devices and a real Sushi 1.3.0 between them, `fixtures/pw-dump-latency.json`,
trimmed to the objects the chain reads), the summary's maths, retention and
the back-off. Then the log in an agent with the stand-ins test_agent.py uses:
a rig up for a few samples writes well-formed lines, and a log that cannot
write leaves the routes and the rig as they were.

NOT covered, and not claimed: a sample on the rig's laptop, whose /sys has
the cpufreq, thermal and power files this container lacks, and an iD14's
latency params. MANIFEST.md says what the next play is to check.
"""

from __future__ import annotations

import asyncio
import json
import os
import tarfile
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from sushi_rig import paths, playlog
from sushi_rig.playlog import (
    LABEL, PlayLog, ProcReader, Requests, SysReader, Writer, cpu_percent, exit_event, fault_changes, faults,
    format_summary, git_commit, graph_signature, latency_chain, latency_frames, load_part, mhz_summary,
    note_direct, parse_proc_stat, percentile, phase_name, phases, power, read_lines, request_stats,
    role_ports, rt_threads, sessions, settings, summarise, sushi_facts, sushi_timings, temperatures,
    to_prune, xrun_deltas,
)
from sushi_rig.top import parse_pw_top

FIXTURES = Path(__file__).parent / "fixtures"
PW_TOP = (FIXTURES / "pw-top-b-n2.txt").read_text(encoding="utf-8")
PW_DUMP = json.loads((FIXTURES / "pw-dump-latency.json").read_text(encoding="utf-8"))
CAPTURE, PLAYBACK = "Fake Capture:capture_FL", "Fake Playback:playback_FL"


# --------------------------------------------------------------------------- #
# Settings and where the files go
# --------------------------------------------------------------------------- #

def test_the_log_is_on_by_default_every_ten_seconds():
    assert settings({}) == {"enabled": True, "interval": 10.0, "why": None}


@pytest.mark.parametrize("said", ["0", "off", "no", "false", "OFF", " False "])
def test_the_environment_turns_it_off(said):
    answer = settings({"SUSHI_RIG_PLAY_LOG": said})
    assert answer["enabled"] is False and "SUSHI_RIG_PLAY_LOG" in answer["why"]


def test_anything_else_in_the_environment_leaves_it_on():
    assert settings({"SUSHI_RIG_PLAY_LOG": "1"})["enabled"] is True
    assert settings({"SUSHI_RIG_PLAY_LOG": ""})["enabled"] is True


def test_the_flag_turns_it_off_whatever_the_environment_says():
    assert settings({"SUSHI_RIG_PLAY_LOG": "1"}, off=True) == {
        "enabled": False, "interval": 10.0, "why": "--no-play-log"}


def test_the_interval_comes_from_the_flag_then_the_environment_and_a_bad_one_is_the_default_said():
    assert settings({"SUSHI_RIG_PLAY_LOG_INTERVAL": "5"})["interval"] == 5.0
    assert settings({"SUSHI_RIG_PLAY_LOG_INTERVAL": "5"}, interval=30)["interval"] == 30
    bad = settings({"SUSHI_RIG_PLAY_LOG_INTERVAL": "soon"})
    assert bad["interval"] == 10.0 and "not a number" in bad["why"]
    small = settings({}, interval=0.1)
    assert small["interval"] == 10.0 and "below 1 s" in small["why"]


def test_the_files_go_in_the_xdg_state_dir_or_its_fallback(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    assert paths.playlog_dir() == tmp_path / "state" / "sushi-rig" / "playlogs"
    monkeypatch.delenv("XDG_STATE_HOME")
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    assert paths.playlog_dir() == tmp_path / "home" / ".local" / "state" / "sushi-rig" / "playlogs"
    monkeypatch.setenv("XDG_STATE_HOME", "relative/not/allowed")
    assert paths.playlog_dir() == tmp_path / "home" / ".local" / "state" / "sushi-rig" / "playlogs"


def test_the_environment_can_name_the_folder():
    assert playlog.default_dir({"SUSHI_RIG_PLAY_LOG_DIR": "/x/y"}) == Path("/x/y")


# --------------------------------------------------------------------------- #
# /proc
# --------------------------------------------------------------------------- #

def stat_line(pid, comm, ppid=1, utime=0, stime=0, threads=1, start=1000, rss=100):
    # Fields 3 to 24 of /proc/<pid>/stat; the rest are not read.
    return (f"{pid} ({comm}) S {ppid} {pid} {pid} 0 -1 4194304 10 0 0 0 {utime} {stime} 0 0 20 0 "
            f"{threads} 0 {start} 123456 {rss} 18446744073709551615 0 0 0\n")


def test_a_stat_line_is_read_from_after_the_names_last_parenthesis():
    parsed = parse_proc_stat(stat_line(7, "a (weird) name", ppid=3, utime=11, stime=4, threads=5,
                                       start=999, rss=250))
    assert parsed == {"comm": "a (weird) name", "state": "S", "ppid": 3, "ticks": 15, "threads": 5,
                      "start": 999, "rss_pages": 250}


@pytest.mark.parametrize("text", ["", "no parentheses here", "7 (short) S 1 2"])
def test_what_is_not_a_stat_line_is_none(text):
    assert parse_proc_stat(text) is None


def test_cpu_percent_is_of_one_core_and_none_without_time_between():
    assert cpu_percent(100, 150, 1.0, 100) == 50.0
    assert cpu_percent(0, 300, 1.0, 100) == 300.0, "busy on three cores"
    assert cpu_percent(100, 150, 0.0, 100) is None
    assert cpu_percent(150, 100, 1.0, 100) is None, "a count that went down is another process"


def fake_proc(root: Path, stats: dict[int, str]) -> None:
    for pid, line in stats.items():
        (root / str(pid)).mkdir(parents=True, exist_ok=True)
        (root / str(pid) / "stat").write_text(line)


def test_proc_reader_sums_a_childs_children_finds_pipewire_and_gives_cpu_from_the_second_reading(tmp_path):
    now = [100.0]
    fake_proc(tmp_path, {
        50: stat_line(50, "pipewire", utime=10, rss=200),
        100: stat_line(100, "sushi", utime=100, threads=8, rss=1000),
        101: stat_line(101, "helper", ppid=100, utime=10, threads=2, rss=50),
        200: stat_line(200, "carla-rack", utime=40, rss=3000),
    })
    reader = ProcReader(tmp_path, clock=lambda: now[0])
    reader.hz, reader.page = 100, 4096
    first = reader.read({"sushi": 100, "carla": 200, "gone": 999, "nothing": None})
    assert set(first) == {"sushi", "carla", "pipewire"}, "a pid that cannot be read is left out"
    assert first["sushi"] == {"pid": 100, "cpu": None, "rss_mb": round(1050 * 4096 / 1048576, 1), "threads": 10}
    fake_proc(tmp_path, {100: stat_line(100, "sushi", utime=150, threads=8, rss=1000),
                         101: stat_line(101, "helper", ppid=100, utime=20, threads=2, rss=50),
                         50: stat_line(50, "pipewire", utime=30, rss=200)})
    now[0] += 2.0
    second = reader.read({"sushi": 100, "carla": 200})
    assert second["sushi"]["cpu"] == 30.0, "(150+20) - (100+10) ticks over 2 s at 100 Hz"
    assert second["pipewire"]["cpu"] == 10.0
    assert second["carla"]["cpu"] == 0.0


def test_a_pid_used_again_by_another_process_has_no_cpu(tmp_path):
    now = [0.0]
    fake_proc(tmp_path, {100: stat_line(100, "sushi", utime=500, start=1)})
    reader = ProcReader(tmp_path, clock=lambda: now[0])
    reader.read({"sushi": 100})
    fake_proc(tmp_path, {100: stat_line(100, "sushi", utime=5, start=2)})
    now[0] += 1
    assert reader.read({"sushi": 100})["sushi"]["cpu"] is None


def test_proc_reader_on_the_real_proc_reads_this_process():
    reader = ProcReader()
    reader.read({"agent": os.getpid()})
    sum(i * i for i in range(200000))
    time.sleep(0.05)
    again = reader.read({"agent": os.getpid()})["agent"]
    assert again["pid"] == os.getpid() and again["cpu"] is not None and again["rss_mb"] > 0


# --------------------------------------------------------------------------- #
# /sys
# --------------------------------------------------------------------------- #

def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text + "\n")


def fake_sys(root: Path) -> None:
    cpus = root / "devices" / "system" / "cpu"
    for n, (gov, epp, khz) in enumerate([("performance", "performance", 3_200_000),
                                         ("performance", "performance", 2_800_000),
                                         ("powersave", "balance_power", 1_000_000)]):
        write(cpus / f"cpu{n}" / "cpufreq" / "scaling_governor", gov)
        write(cpus / f"cpu{n}" / "cpufreq" / "energy_performance_preference", epp)
        write(cpus / f"cpu{n}" / "cpufreq" / "scaling_cur_freq", str(khz))
        write(cpus / f"cpu{n}" / "thermal_throttle" / "core_throttle_count", str(n))
    write(cpus / "cpu0" / "thermal_throttle" / "package_throttle_count", "4")
    (cpus / "cpufreq").mkdir()  # not a cpuN
    write(cpus / "intel_pstate" / "no_turbo", "0")
    write(root / "firmware" / "acpi" / "platform_profile", "performance")
    zones = root / "class" / "thermal"
    write(zones / "thermal_zone0" / "type", "acpitz")
    write(zones / "thermal_zone0" / "temp", "45000")
    write(zones / "thermal_zone1" / "type", "x86_pkg_temp")
    write(zones / "thermal_zone1" / "temp", "61500")
    write(zones / "thermal_zone2" / "type", "acpitz")
    write(zones / "thermal_zone2" / "temp", "47000")
    write(zones / "thermal_zone3" / "type", "broken")  # no temp: left out
    supplies = root / "class" / "power_supply"
    write(supplies / "AC" / "type", "Mains")
    write(supplies / "AC" / "online", "1")
    write(supplies / "BAT0" / "type", "Battery")
    write(supplies / "BAT0" / "capacity", "87")
    write(supplies / "BAT0" / "status", "Charging")
    write(supplies / "BAT0" / "power_now", "12500000")


def test_sys_reader_reads_what_is_there(tmp_path):
    fake_sys(tmp_path)
    assert SysReader(tmp_path).read() == {
        "governor": {"performance": 2, "powersave": 1},
        "epp": {"performance": 2, "balance_power": 1},
        "mhz": {"min": 1000, "mean": 2333, "max": 3200},
        "platform_profile": "performance",
        "no_turbo": False,
        "throttle_counts": {"package": 4, "cores": 3},
        "temps_c": {"acpitz": 45.0, "x86_pkg_temp": 61.5, "acpitz.1": 47.0},
        "power": {"ac": True, "battery": {"percent": 87, "status": "Charging", "watts": 12.5}},
    }


def test_sys_reader_on_nothing_is_empty_and_never_an_error(tmp_path):
    assert SysReader(tmp_path / "absent").read() == {}


def test_an_unreadable_value_is_left_out_not_an_error(tmp_path):
    fake_sys(tmp_path)
    governor = tmp_path / "devices" / "system" / "cpu" / "cpu2" / "cpufreq" / "scaling_governor"
    governor.unlink()
    governor.mkdir()  # reading a directory fails as an unreadable file does
    write(tmp_path / "class" / "thermal" / "thermal_zone1" / "temp", "not a number")
    read = SysReader(tmp_path).read()
    assert read["governor"] == {"performance": 2}
    assert read["temps_c"] == {"acpitz": 45.0, "acpitz.1": 47.0}


def test_the_pure_sys_helpers():
    assert mhz_summary([None, 0, 2_000_000, 3_000_000]) == {"min": 2000, "mean": 2500, "max": 3000}
    assert mhz_summary([None]) is None
    assert temperatures([("a", "1000"), ("a", "2000"), ("a", "3000"), (None, "1")]) == {
        "a": 1.0, "a.1": 2.0, "a.2": 3.0}
    assert power([{"type": "Mains", "online": "0"}, {"type": "Mains", "online": None}]) == {"ac": False}
    assert power([{"type": "USB", "online": "1"}]) == {}


# --------------------------------------------------------------------------- #
# pw-top: load and xruns
# --------------------------------------------------------------------------- #

def test_xruns_are_counted_since_the_last_sample():
    assert xrun_deltas(None, {"sushi": 5}) is None, "no baseline: the rig may have been up for hours"
    assert xrun_deltas({"sushi": 5, "dev": 10}, {"sushi": 7, "dev": 10}) == {"sushi": 2, "dev": 0}
    assert xrun_deltas({"sushi": 5}, {"sushi": 5, "vistap": 3}) == {"sushi": 0, "vistap": 3}, \
        "a node that appeared counts whole"
    assert xrun_deltas({"sushi": 50}, {"sushi": 2}) == {"sushi": 2}, "made again: its count is new"


def test_the_load_part_is_the_rigs_nodes_and_the_driver_sushi_runs_under():
    part = load_part(parse_pw_top(PW_TOP), {"sushi": 1, "amp": 2})
    assert (part["quantum"], part["rate"], part["block_ms"]) == (1024, 48000, 21.333)
    assert part["driver"] == "alsa_input.usb-Audient"
    assert part["load"]["total"] == pytest.approx(0.26)
    assert part["load"]["nodes"]["NAM"] == {"load": 0.23, "busy_ms": 4.9}
    assert part["counts"] == {"NAM": 2, "Carla": 0, "sushi": 0, "alsa_input.usb-Audient": 1}


def test_the_graph_signature_changes_with_a_node_or_the_quantum():
    nodes = parse_pw_top(PW_TOP)
    same = parse_pw_top(PW_TOP)
    assert graph_signature(nodes) == graph_signature(same)
    assert graph_signature(nodes) != graph_signature(nodes[:-1])
    changed = [dict(n, driver_quantum="256") for n in nodes]
    assert graph_signature(nodes) != graph_signature(changed)


# --------------------------------------------------------------------------- #
# HTTP
# --------------------------------------------------------------------------- #

def test_percentiles_interpolate_as_numpys_default_does():
    assert percentile([], 50) is None
    assert percentile([7], 95) == 7.0
    assert percentile([1, 2, 3, 4], 50) == 2.5
    assert percentile([4, 1, 3, 2], 95) == pytest.approx(3.85)
    assert percentile(list(range(1, 101)), 95) == pytest.approx(95.05)


def test_requests_are_counted_per_route_and_taken_once():
    requests = Requests()
    for ms in (1.0, 2.0, 3.0, 4.0):
        requests.add("GET /health", ms)
    requests.add("GET /events", None)
    assert requests.take() == {
        "GET /events": {"n": 1},
        "GET /health": {"n": 4, "p50_ms": 2.5, "p95_ms": 3.85, "max_ms": 4.0},
    }
    assert requests.take() == {}


def test_past_the_kept_number_a_request_is_counted_not_timed(monkeypatch):
    monkeypatch.setattr(playlog, "HTTP_KEPT", 2)
    requests = Requests()
    for ms in (1.0, 2.0, 100.0):
        requests.add("GET /rig", ms)
    assert requests.take()["GET /rig"] == {"n": 3, "p50_ms": 1.5, "p95_ms": 1.95, "max_ms": 2.0}
    assert request_stats({"x": 2}, {}) == {"x": {"n": 2}}


# --------------------------------------------------------------------------- #
# The Broken band, from the agent's side
# --------------------------------------------------------------------------- #

RIG = {"running": True, "pgid": 40, "started_at": "2026-12-05T20:00:00"}


def test_faults_are_what_the_broken_band_would_show():
    crashed = [{"name": "amp", "pid": 41, "pgid": 40, "started_at": RIG["started_at"]},
               {"name": "sushi", "pid": 9, "pgid": 7, "started_at": "an earlier run"}]
    found = faults(RIG, crashed=crashed, unreachable={"at": "x"},
                   warnings=["AMP IS NOT WIRED: NAM:Input has no link"], wiring=None)
    assert found == {"sushi_unreachable": "Sushi unreachable", "exited:amp:41": "Amp exited",
                     "warning:Amp not wired": "Amp not wired"}
    assert faults(RIG, wiring={"wired": False}, warnings=["AMP IS NOT WIRED"]) == {
        "amp_not_wired": "Amp not wired"}, "said once"
    assert faults(RIG, warnings=["2 link(s) in x.qpwg were not made"]) == {"warning:Links not made": "Links not made"}
    assert faults(RIG, warnings=["amp did not start: no Carla"]) == {"warning:No amp": "No amp"}


def test_a_failed_start_is_a_fault_only_while_no_rig_runs():
    error = {"kind": "lifecycle", "command": ["up", "x"], "at": "t1"}
    assert faults({"running": False}, last_error=error) == {"up_failed:t1": "Start failed"}
    assert faults({"running": False}, last_error={**error, "command": ["restart"]}) == {
        "restart_failed:t1": "Restart failed"}
    assert faults(RIG, last_error=error) == {}
    assert faults({"running": False}, unreachable={"at": "x"}) == {}, "no rig, no outage"


def test_fault_changes_are_raised_and_cleared_events():
    before = {"a": "Amp exited", "b": "Sushi unreachable"}
    now = {"b": "Sushi unreachable", "c": "Links not made"}
    assert fault_changes(before, now) == [
        {"event": "problem", "state": "raised", "key": "c", "word": "Links not made"},
        {"event": "problem", "state": "cleared", "key": "a", "word": "Amp exited"},
    ]


def test_a_childs_exit_is_its_record_without_its_logs_path():
    record = {"name": "sushi", "pid": 3, "returncode": -9, "signal": "SIGKILL", "phase": "running",
              "log": "/home/someone/.local/run/sushi.log", "at": "t"}
    assert exit_event(record) == {"event": "child_exit", "name": "sushi", "pid": 3, "returncode": -9,
                                  "signal": "SIGKILL", "phase": "running", "at": "t"}


# --------------------------------------------------------------------------- #
# Phases of a start
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("doing, name", [
    ("preparing the rig (rig.prepare_launch: compiling it, reading the graph, the amp, the plan)", "prepare"),
    ("starting qpwgraph, clearing any it finds first", "qpwgraph"),
    ("starting sushi", "spawn_sushi"),
    ("starting amp", "spawn_amp"),
    ("starting vistap", "spawn_vistap"),
    ("waiting for Sushi's gRPC on localhost:51051", "sushi_up"),
    ("checking the patchbay's links were made", "links"),
    ("restoring the amp's knobs", "amp_knobs"),
    ("stopping the rig (rig.down: the shutdown escalation)", "stop"),
])
def test_each_thing_the_supervisor_says_it_does_has_a_short_name(doing, name):
    assert phase_name(doing) == name


def test_a_phase_lasts_until_the_next_mark_and_end_closes_the_last():
    marks = [("preparing the rig (x)", 10.0), ("starting sushi", 10.5), ("waiting for Sushi's gRPC on a", 10.75),
             ("end", 12.0)]
    assert phases(marks) == [{"phase": "prepare", "s": 0.5}, {"phase": "spawn_sushi", "s": 0.25},
                             {"phase": "sushi_up", "s": 1.25}]
    assert phases([]) == [] and phases([("end", 1.0)]) == []


# --------------------------------------------------------------------------- #
# The latency chain, from a real pw-dump
# --------------------------------------------------------------------------- #

def test_a_latency_param_is_put_in_frames_at_the_quantum_and_rate():
    param = {"minQuantum": 1.0, "maxQuantum": 1.0, "minRate": 32, "maxRate": 32, "minNs": 0, "maxNs": 0}
    assert latency_frames(param, 256, 48000) == {"frames": 288.0, "quantum": 1.0, "rate": 32.0, "ns": 0.0}
    with_ns = {**param, "minNs": 1_000_000, "maxNs": 2_000_000}
    assert latency_frames(with_ns, 256, 48000) == {"frames": 336.0, "quantum": 1.0, "rate": 32.0,
                                                   "ns": 1e6, "max_frames": 384.0}
    assert latency_frames(param, None, 48000)["frames"] is None, "a quantum part with no quantum"
    assert latency_frames(None, 256, 48000) is None


def test_the_chain_from_capture_to_playback_and_its_round_trip_as_reported():
    plugins = [{"track": "voice", "processor": "octave", "frames": 3421.0},
               {"track": "guitar", "processor": "eq", "frames": 0.0}]
    chain = latency_chain(PW_DUMP, sources=["nowhere", CAPTURE], sinks=[PLAYBACK], quantum=256, rate=48000,
                          plugins=plugins)
    assert chain["label"] == LABEL == "reported, not measured"
    assert chain["problems"] == []
    assert [hop["node"] for hop in chain["path"]] == ["fakecap", "sushi", "fakeplay"]
    assert chain["path"][1]["in"]["port"] == "sushi:audio_input_0", "the first link's port"
    assert chain["path"][1]["in"]["capture"]["frames"] == 288.0, "what PipeWire propagates to Sushi's input"
    assert chain["capture"]["alsa"]["headroom"] == 32 and chain["capture"]["capture"]["frames"] == 288.0
    assert chain["playback"]["alsa"]["headroom"] == 0 and chain["playback"]["playback"]["frames"] == 256.0
    predicted = chain["predicted"]
    assert predicted["label"] == LABEL and "converters" in predicted["excludes"]
    assert predicted["pipewire_frames"] == 544.0 == predicted["from_settings_frames"]
    assert (predicted["frames"], predicted["ms"]) == (544.0, 11.33)
    assert predicted["voices"] == {"voice": {"frames": 3965.0, "ms": 82.6}}, "a plugin's latency is not compensated"
    assert chain["plugins_by_track"] == {"voice": 3421.0}


def test_with_no_measured_quantum_the_chain_takes_sushis_forced_one_and_the_graphs_rate():
    chain = latency_chain(PW_DUMP, sources=[CAPTURE], sinks=[PLAYBACK])
    assert (chain["quantum"], chain["rate"]) == (256, 48000)
    assert chain["clock"]["clock.quantum"] == 1024
    assert playlog.pipewire_version(PW_DUMP) == "1.0.5"


def test_what_the_chain_cannot_find_is_said_not_raised():
    chain = latency_chain(PW_DUMP, sources=["no such port"], sinks=[PLAYBACK], quantum=256, rate=48000)
    assert chain["problems"] == ["no capture port with the alias 'no such port'"]
    assert chain["path"] == [] and "frames" not in chain["predicted"] or chain["predicted"].get("frames") is None
    unlinked = [o for o in PW_DUMP if not o["type"].endswith("Link")]
    chain = latency_chain(unlinked, sources=[CAPTURE], sinks=[PLAYBACK], quantum=256, rate=48000)
    assert chain["problems"] == ["no chain of links from the capture port to the playback port"]
    assert chain["predicted"]["frames"] == 544.0, "the devices' own latency is still read"
    assert latency_chain([], sources=[], sinks=[])["problems"] == [
        "no capture port with the alias (none named)", "no playback port with the alias (none named)"]


def test_role_ports_put_the_guitars_input_first_and_the_monitors_as_the_sink():
    roles = {"monitor-out": ["iD14:playback_FL", "iD14:playback_FR"], "mic-in": ["iD14:capture_FR"],
             "guitar-in": {"ports": ["iD14:capture_FL"]}, "line-out": ["x"]}
    assert role_ports(roles) == (["iD14:capture_FL", "iD14:capture_FR"], ["iD14:playback_FL", "iD14:playback_FR"])


# --------------------------------------------------------------------------- #
# Sushi, through a stand-in controller shaped as elkpy 1.3.0's
# --------------------------------------------------------------------------- #

def fake_controller(timings_on=False, broken=()):
    def fails(name, value):
        def call(*args):
            if name in broken:
                raise RuntimeError(name)
            return value(*args) if callable(value) else value
        return call

    tracks = [SimpleNamespace(id=1, name="voice"), SimpleNamespace(id=2, name="guitar")]
    procs = {1: [SimpleNamespace(id=10, name="octave")], 2: [SimpleNamespace(id=20, name="eq")]}
    params = {10: [SimpleNamespace(id=0, name="latency", label="", automatable=False),
                   SimpleNamespace(id=1, name="mix", label="", automatable=True)],
              20: [SimpleNamespace(id=0, name="latency", label="", automatable=True)]}
    timing = SimpleNamespace(average=0.086, min=0.05, max=0.3)
    return SimpleNamespace(
        system=SimpleNamespace(get_sushi_version=fails("version", "1.3.0"),
                               get_sushi_api_version=fails("api", "1.2.0")),
        timings=SimpleNamespace(get_timings_enabled=fails("timings", timings_on),
                                get_engine_timings=lambda: (timing, []),
                                get_track_timings=lambda track: (0.01 * track, 0.02 * track, 0.001)),
        audio_graph=SimpleNamespace(get_all_tracks=fails("tracks", tracks), get_track_processors=lambda t: procs[t]),
        parameters=SimpleNamespace(get_processor_parameters=lambda p: params[p],
                                   get_parameter_value_in_domain=lambda p, q: 3421.0),
    )


def test_sushi_facts_are_its_versions_whether_timings_are_on_and_each_plugins_declared_latency():
    assert sushi_facts(fake_controller()) == {
        "version": "1.3.0", "api": "1.2.0", "timings_enabled": False,
        "plugins": [{"track": "voice", "processor": "octave", "frames": 3421.0,
                     "source": "sushi parameter 'latency' (an LV2 latency port)"}],
    }


def test_a_part_sushi_does_not_answer_is_said_and_the_rest_kept():
    facts = sushi_facts(fake_controller(broken=("timings", "tracks")))
    assert facts["version"] == "1.3.0"
    assert facts["unread"] == ["timings_enabled: RuntimeError", "plugins: RuntimeError"]


def test_sushis_timings_read_the_track_tuple_as_elkpy_gives_it():
    said = sushi_timings(fake_controller(timings_on=True))
    assert said["engine"] == {"avg": 0.086, "min": 0.05, "max": 0.3}
    assert said["tracks"]["guitar"] == {"avg": 0.02, "min": 0.001, "max": 0.04}
    assert said["unit"] == "fraction of a chunk's time"


def test_rt_threads_count_fifo_and_rr():
    assert rt_threads([("a", 0, 0), ("b", 1, 70), ("c", 2, 88)]) == {"threads": 3, "rt": 2, "max_priority": 88}
    assert rt_threads([("a", 0, 0)]) == {"threads": 1, "rt": 0, "max_priority": None}


# --------------------------------------------------------------------------- #
# The commit, read from the checkout's files
# --------------------------------------------------------------------------- #

def test_git_commit_from_a_ref_a_packed_ref_a_detached_head_and_a_worktree(tmp_path):
    repo = tmp_path / "repo"
    write(repo / ".git" / "HEAD", "ref: refs/heads/main")
    write(repo / ".git" / "refs" / "heads" / "main", "a" * 40)
    assert git_commit(repo) == "a" * 40
    (repo / ".git" / "refs" / "heads" / "main").unlink()
    write(repo / ".git" / "packed-refs", f"# pack-refs\n{'b' * 40} refs/heads/main")
    assert git_commit(repo) == "b" * 40
    work = tmp_path / "work"
    write(repo / ".git" / "worktrees" / "work" / "HEAD", "ref: refs/heads/feature")
    write(repo / ".git" / "worktrees" / "work" / "commondir", "../..")
    write(repo / ".git" / "refs" / "heads" / "feature", "c" * 40)
    write(work / ".git", f"gitdir: {repo / '.git' / 'worktrees' / 'work'}")
    assert git_commit(work) == "c" * 40
    write(repo / ".git" / "HEAD", "d" * 40)
    assert git_commit(repo) == "d" * 40
    assert git_commit(tmp_path / "none") is None


def test_the_static_facts_name_no_user_host_or_path():
    facts = playlog.static_facts(None)
    assert set(facts) == {"python", "elkpy", "kernel", "kernel_build", "machine_arch"}
    said = json.dumps(facts)
    assert os.uname().nodename not in said and str(Path.home()) not in said


# --------------------------------------------------------------------------- #
# Retention and the writer
# --------------------------------------------------------------------------- #

def test_days_past_keep_go_then_the_oldest_until_under_the_cap_and_never_today():
    files = [("2026-10-01", 10), ("2026-11-05", 10), ("2026-11-06", 10), ("2026-12-04", 10), ("2026-12-05", 10)]
    assert to_prune(files, "2026-12-05") == ["2026-10-01", "2026-11-05"], \
        "thirty days, today counted: 11-06 is the thirtieth, 11-05 the thirty-first"
    assert to_prune(files, "2026-12-05", keep_days=31) == ["2026-10-01"]
    assert to_prune(files, "2026-12-05", max_bytes=25) == ["2026-10-01", "2026-11-05", "2026-11-06"]
    assert to_prune([("2026-12-05", 100)], "2026-12-05", max_bytes=10) == [], "today's file is never deleted"
    assert to_prune(files, "not a day") == []


def lines_of(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines()]


def a_writer(directory, said, now=None, today=None, **kw):
    now = now if now is not None else [0.0]
    return Writer(directory, meta=lambda: {"type": "meta", "why": "file"}, say=said.append,
                  clock=lambda: now[0], today=today or (lambda: "2026-12-05"), **kw)


def test_a_new_file_begins_with_a_meta_line_and_retention_runs_when_one_is_begun(tmp_path):
    said = []
    old = tmp_path / "2026-10-01.jsonl"
    old.parent.mkdir(parents=True, exist_ok=True)
    old.write_text("{}\n")
    (tmp_path / "notes.txt").write_text("not the log's")
    (tmp_path / "bundles").mkdir()
    stale = tmp_path / "bundles" / "sushi-rig-playlog-old.tar.gz"
    stale.write_bytes(b"x")
    os.utime(stale, (time.time() - 40 * 86400,) * 2)
    writer = a_writer(tmp_path, said)
    assert writer.write(['{"type":"event","n":1}'])
    assert writer.write(['{"type":"event","n":2}'])
    assert [line.get("type") for line in lines_of(tmp_path / "2026-12-05.jsonl")] == ["meta", "event", "event"]
    assert not old.exists() and not stale.exists()
    assert (tmp_path / "notes.txt").exists(), "nothing that is not the log's is touched"
    assert said == [] and writer.write_ms is not None


def test_a_writer_that_cannot_write_says_so_once_backs_off_and_says_what_was_lost_when_it_can(tmp_path):
    """A full disk, stood in by /dev/full: every write fails with ENOSPC."""
    if not Path("/dev/full").exists():
        pytest.fail("/dev/full is what stands in for a full disk here")
    said, now = [], [0.0]
    writer = a_writer(tmp_path, said, now)
    target = tmp_path / "2026-12-05.jsonl"
    target.symlink_to("/dev/full")
    assert writer.write(["{}"]) is False
    assert len(said) == 1 and "cannot write 2026-12-05.jsonl" in said[0] and "not affected" in said[0]
    now[0] = 30.0
    assert writer.write(["{}", "{}"]) is False, "within the back-off nothing is tried"
    now[0] = 61.0
    assert writer.write(["{}"]) is False
    assert len(said) == 1, "said once"
    assert writer._backoff == 120.0, "and the back-off doubles"
    target.unlink()
    now[0] = 61.0 + 121.0
    assert writer.write(['{"type":"sample"}'])
    lines = lines_of(target)
    assert [line["type"] for line in lines] == ["meta", "event", "sample"]
    assert lines[1]["event"] == "log_resumed" and lines[1]["dropped"] == 4
    assert "No space left on device" in lines[1]["after"]
    assert said[-1] == "play log: writing again, after 4 line(s) were lost"
    assert writer.failing is None and writer._backoff == playlog.BACKOFF_FIRST


def test_a_folder_that_cannot_be_made_is_a_failure_said_once(tmp_path):
    (tmp_path / "a-file").write_text("")
    said = []
    writer = a_writer(tmp_path / "a-file" / "playlogs", said)
    assert writer.write(["{}"]) is False
    assert len(said) == 1


def test_the_backoff_stops_at_its_most(tmp_path):
    (tmp_path / "a-file").write_text("")
    said, now = [], [0.0]
    writer = a_writer(tmp_path / "a-file" / "x", said, now)
    for _ in range(10):
        writer.write(["{}"])
        now[0] += writer._backoff + 1
    assert writer._backoff == playlog.BACKOFF_MAX and len(said) == 1


def test_todays_file_alone_at_the_cap_stops_writing_for_the_day_said_once(tmp_path):
    said = []
    day = ["2026-12-05"]
    writer = a_writer(tmp_path, said, today=lambda: day[0], max_bytes=200)
    assert writer.write(["{" + '"x":"' + "y" * 50 + '"}'])
    assert writer.write(["{" + '"x":"' + "y" * 50 + '"}'])
    assert writer.write(["{" + '"x":"' + "y" * 100 + '"}']) is False
    assert writer.write(["{}"]) is False
    assert len(said) == 1 and "nothing more is written today" in said[0]
    day[0] = "2026-12-06"
    assert writer.write(["{}"]), "a new day writes again, the old day pruned to fit"
    assert not (tmp_path / "2026-12-05.jsonl").exists()


# --------------------------------------------------------------------------- #
# The log's hooks and its sampling
# --------------------------------------------------------------------------- #

def test_the_hooks_never_raise_even_on_what_json_cannot_hold(tmp_path):
    log = PlayLog(tmp_path, say=lambda m: None)
    log.event("odd", value=object(), when={1, 2})
    log.request("GET /x", 1.0)
    log.midi_heard()
    log.logged("record", {"action": "start", "stems": ["a", "b"]})
    log.poke()
    log.graph_changed("x")
    log.lifecycle("up", ok=True, seconds=1.0, marks=[], rig="r")
    assert log.recording is True
    events = [json.loads(line) for line in log._pending]
    assert events[0]["event"] == "odd" and "object" in events[0]["value"]
    assert [e["event"] for e in events] == ["odd", "take_start", "start"]
    assert events[1]["stems"] == 2
    log.logged("record", {"action": "stop", "seconds": 12.5, "ok": False})
    assert log.recording is False
    assert json.loads(log._pending[-1]) | {"t": None} == {
        "type": "event", "t": None, "event": "take_stop", "seconds": 12.5, "problems": None, "by": None, "ok": False}


def test_a_lifecycle_event_has_its_phases_and_a_failures_last_line():
    log = PlayLog(Path("/nonexistent"), say=lambda m: None)
    log.lifecycle("up", ok=False, seconds=2.3456, marks=[("starting sushi", 1.0), ("end", 2.0)], rig="board",
                  reason="first\nSushi exited during startup")
    event = json.loads(log._pending[-1])
    assert event["event"] == "start" and event["ok"] is False and event["seconds"] == 2.346
    assert event["phases"] == [{"phase": "spawn_sushi", "s": 1.0}] and event["rig"] == "board"
    assert event["reason"] == "Sushi exited during startup"


def test_the_queue_drops_its_oldest_past_its_most_and_counts_them(tmp_path, monkeypatch):
    monkeypatch.setattr(playlog, "QUEUE_MAX", 3)
    log = PlayLog(tmp_path, say=lambda m: None, today=lambda: "2026-12-05")
    for n in range(5):
        log.event("e", n=n)
    asyncio.run(log._flush())
    lines = lines_of(tmp_path / "2026-12-05.jsonl")
    assert lines[1] == {**lines[1], "event": "lines_lost", "count": 2}
    assert [line.get("n") for line in lines[2:]] == [2, 3, 4]


def test_sampling_that_fails_says_so_once_backs_off_and_says_when_it_samples_again(tmp_path):
    said, now, asked = [], [0.0], []
    broken = [True]

    async def snapshot():
        asked.append(now[0])
        if broken[0]:
            raise RuntimeError("no /sys today")
        return {"described": {"running": False}}

    log = PlayLog(tmp_path, interval=0.01, snapshot=snapshot, say=said.append, clock=lambda: now[0],
                  sys_reader=SysReader(tmp_path / "nothing"))

    async def go():
        await log.start()
        await asyncio.sleep(0.15)
        assert len(asked) == 1, "nothing is asked during the back-off"
        now[0] = 61.0
        await asyncio.sleep(0.1)
        assert len(asked) == 2 and log._backoff == 120.0
        broken[0] = False
        now[0] = 61.0 + 121.0
        await asyncio.sleep(0.1)
        await log.stop()

    asyncio.run(go())
    assert said[0].startswith("play log: a sample failed (RuntimeError: no /sys today)")
    assert said[1:] == ["play log: sampling again"]


# --------------------------------------------------------------------------- #
# Reading it back: sessions, the summary, the bundle
# --------------------------------------------------------------------------- #

def t(minute: int, second: int = 0) -> str:
    return f"2026-12-05T20:{minute:02d}:{second:02d}.000Z"


def sample(minute, second=0, load=0.3, xruns=0, song=None, rig="board", cpu=1.5, sys=None, http=None):
    line = {"type": "sample", "t": t(minute, second), "rig": rig, "quantum": 256, "rate": 48000,
            "load": {"total": load}, "xruns": {"total": xruns, "nodes": {}}, "pages": 1,
            "procs": {"agent": {"cpu": cpu}, "sushi": {"cpu": 20.0}},
            "cost": {"cpu_ms": 0.8, "pw_top": "shared"}, "http": http or {}}
    if song is not None:
        line["setlist"] = {"name": "gig", "song": song, "title": f"Song {song + 1}"}
    if sys is not None:
        line["sys"] = sys
    return line


def a_session() -> list[dict]:
    return [
        {"type": "meta", "t": t(0), "why": "rig_start", "python": "3.12.3", "sushi": "1.3.0", "pipewire": "1.0.5",
         "kernel": "6.8", "commit": "0123456789abcdef", "machine_file": {"name": "laptop.yaml", "sha256": "ab" * 32},
         "settings": {"interval_s": 10.0}},
        {"type": "event", "t": t(0), "event": "start", "ok": True, "seconds": 4.2, "rig": "board",
         "phases": [{"phase": "prepare", "s": 1.0}, {"phase": "sushi_up", "s": 2.0}]},
        {"type": "latency", "t": t(0, 5), "why": "rig_start", "label": LABEL, "quantum": 256, "rate": 48000,
         "capture": {"node": "iD14", "alsa": {"period_size": 256, "period_num": 2, "headroom": 32},
                     "capture": {"frames": 288.0}},
         "playback": {"node": "iD14 out", "alsa": {"period_size": 256, "period_num": 2, "headroom": 0},
                      "playback": {"frames": 256.0}},
         "predicted": {"label": LABEL, "frames": 544.0, "ms": 11.33, "from_settings_frames": 544,
                       "from_settings": "2 x 256 (Q) + 32 + 0", "excludes": "the converters"},
         "plugins": [], "problems": [], "sushi_timings": {"enabled": False}},
        sample(0, 10, load=0.30, song=0, sys={"temps_c": {"pkg": 55.0}, "governor": {"performance": 4},
                                               "mhz": {"mean": 2400}, "power": {"ac": True}},
               http={"GET /health": {"n": 4, "p50_ms": 1.0, "p95_ms": 2.0}}),
        sample(0, 20, load=0.50, xruns=2, song=0, sys={"temps_c": {"pkg": 61.0}, "governor": {"performance": 4},
                                                        "mhz": {"mean": 2600}, "power": {"ac": True}}),
        sample(1, 0, load=0.40, xruns=5, song=0),
        {"type": "event", "t": t(1, 0), "event": "xrun_burst", "xruns": 5},
        {"type": "event", "t": t(1, 5), "event": "switch", "how": "live", "ok": True, "seconds": 0.3},
        sample(1, 10, load=0.20, song=1),
        {"type": "event", "t": t(1, 15), "event": "take_start", "stems": 2},
        {"type": "event", "t": t(1, 45), "event": "take_stop", "seconds": 30.0},
        {"type": "event", "t": t(2), "event": "problem", "state": "raised", "word": "Amp exited"},
        {"type": "event", "t": t(2), "event": "child_exit", "name": "amp", "returncode": 1, "phase": "running"},
    ]


def test_lines_more_than_the_gap_apart_are_two_sessions_and_the_last_with_a_sample_is_taken():
    earlier = [sample(0), sample(1)]
    later = [{"type": "event", "t": "2026-12-05T22:00:00.000Z", "event": "agent_stop"}]
    assert [len(s) for s in sessions(later + earlier)] == [2, 1]
    assert playlog.last_session(earlier + later) == earlier, "an agent's stop alone is not the last play"


def test_the_summary_per_song_with_its_worst_minute_and_the_rest():
    summary = summarise(a_session())
    assert summary["samples"] == 4 and summary["interval_s"] == 10.0
    played = {row["what"]: row for row in summary["played"]}
    first = played["gig #1 Song 1 (board)"]
    assert (first["samples"], first["seconds"], first["xruns"]) == (3, 30, 7)
    assert first["load"]["max"] == 0.5 and first["load"]["p95"] == pytest.approx(0.49)
    assert first["worst_minute"] == {"minute": "2026-12-05 20:01 UTC", "xruns": 5, "peak_load": 0.4}
    assert played["gig #2 Song 2 (board)"]["seconds"] == 10
    assert summary["xruns"] == 7 and summary["xrun_bursts"] == 1
    assert summary["starts"]["n"] == 1 and summary["starts"]["phases"]["sushi_up"]["p50"] == 2.0
    assert summary["switches"]["how"] == {"live": 1}
    assert summary["latency"]["predicted"]["ms"] == 11.33 and summary["latency"]["capture"]["frames"] == 288.0
    assert summary["temps_c"]["pkg"]["max"] == 61.0 and summary["governor"] == {"performance": 8}
    assert summary["on_ac"] == 1.0
    assert summary["polling"]["http"]["GET /health"] == {"n": 4, "per_s": 0.1, "p50_ms_median": 1.0,
                                                         "p95_ms_worst": 2.0}
    assert summary["polling"]["log_cpu_ms"]["mean"] == 0.8
    assert summary["takes"] == {"n": 1, "seconds": 30.0}
    assert summary["problems"] == [{"t": t(2), "state": "raised", "word": "Amp exited"}]
    assert summary["versions"]["sushi"] == "1.3.0" and summary["machine_file"]["name"] == "laptop.yaml"


def test_a_first_sample_with_no_baseline_is_said_as_not_counted():
    first = sample(0)
    first["xruns"]["total"] = None
    summary = summarise([first, sample(0, 10, xruns=1)])
    assert summary["played"][0]["xruns"] == 1 and summary["played"][0]["xruns_unknown"] == 1
    assert "(+1 sample(s) not counted)" in format_summary(summary)


def test_the_printed_summary_has_each_section():
    text = format_summary(summarise(a_session()))
    for heading in ("Played (per song or rig)", "Start and switch times", f"Latency chain ({LABEL})", "Machine",
                    "Polling cost", "Events"):
        assert heading in text
    assert "round trip as reported: 544.0 frames = 11.33 ms" in text
    assert "gig #1 Song 1 (board): 0m30s, load peak 50% p95 49%, xruns 7" in text
    assert "start: 1, median 4.2 s" in text and "switch: 1 (live 1)" in text
    assert "this log's own work: mean 0.8 ms CPU a sample" in text
    assert "amp exited (1, running)" in text


def test_an_empty_span_prints_and_says_so():
    text = format_summary(summarise([]))
    assert "no samples: no rig was up while the agent logged" in text and "none recorded" in text


def test_lines_that_are_not_json_objects_are_counted_not_fatal(tmp_path):
    path = tmp_path / "2026-12-05.jsonl"
    path.write_text('{"type":"sample"}\n{"cut short\n[1,2]\n\n')
    lines, bad = read_lines([path, tmp_path / "missing.jsonl"])
    assert lines == [{"type": "sample"}] and bad == 2


def write_day(directory: Path, day: str, lines: list[dict]) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{day}.jsonl"
    path.write_text("".join(json.dumps(line) + "\n" for line in lines))
    return path


def test_playlog_prints_the_last_session_and_bundles_the_days_with_the_summary(tmp_path, capsys):
    directory = tmp_path / "playlogs"
    write_day(directory, "2026-12-04", [sample(0) | {"t": "2026-12-04T10:00:00.000Z"}])
    write_day(directory, "2026-12-05", a_session())
    assert playlog.main(None, make_bundle=True, directory=directory) == 0
    out = capsys.readouterr().out
    assert "Played (per song or rig)" in out and "gig #1 Song 1" in out
    bundle = Path(out.split("Bundle: ")[1].split(" (")[0])
    assert bundle.parent == directory / "bundles" and bundle.name.startswith("sushi-rig-playlog-2026-12-05")
    with tarfile.open(bundle) as tar:
        names = sorted(Path(n).name for n in tar.getnames())
        summary_json = json.loads(tar.extractfile([m for m in tar.getmembers()
                                                   if m.name.endswith("summary.json")][0]).read())
    assert names == ["2026-12-05.jsonl", "summary.json", "summary.txt"], "the last session's day only"
    assert summary_json["samples"] == 4
    assert bundle.stat().st_size < 64 * 1024, "small enough to attach to a message"


def test_playlog_for_a_given_day_and_as_json(tmp_path, capsys):
    directory = tmp_path / "playlogs"
    write_day(directory, "2026-12-04", [sample(0) | {"t": "2026-12-04T10:00:00.000Z"}])
    write_day(directory, "2026-12-05", a_session())
    assert playlog.main("2026-12-04", directory=directory, as_json=True) == 0
    assert json.loads(capsys.readouterr().out)["samples"] == 1
    out = tmp_path / "here.tar.gz"
    assert playlog.main("2026-12-04", make_bundle=True, out=out, directory=directory) == 0
    assert out.exists() and f"Bundle: {out}" in capsys.readouterr().out


def test_playlog_with_nothing_to_read_or_a_bad_day_says_so(tmp_path, capsys):
    assert playlog.main(None, directory=tmp_path / "none") == 1
    assert "no play log at all" in capsys.readouterr().err
    assert playlog.main("05/12/2026", directory=tmp_path) == 2
    assert "YYYY-MM-DD" in capsys.readouterr().err


def test_the_cli_reaches_playlog(tmp_path, capsys):
    from sushi_rig import cli

    write_day(tmp_path, "2026-12-05", a_session())
    assert cli.main(["playlog", "2026-12-05", "--dir", str(tmp_path)]) == 0
    assert "Latency chain" in capsys.readouterr().out


# --------------------------------------------------------------------------- #
# A start no agent saw: the CLI notes it
# --------------------------------------------------------------------------- #

def test_a_direct_start_is_noted_with_its_path_and_nothing_said(tmp_path):
    said = []
    assert note_direct("up", ok=True, seconds=3.21, rig="board", direct=True, env={}, directory=tmp_path,
                       say=said.append)
    lines = lines_of(next(tmp_path.glob("*.jsonl")))
    assert lines[0]["type"] == "meta"
    assert lines[1] | {"t": None} == {"type": "event", "t": None, "event": "start", "ok": True, "seconds": 3.21,
                                      "phases": [], "via": "cli --direct", "rig": "board"}
    assert said == [], "the CLI's one line per command says which path it took"
    assert note_direct("down", ok=True, seconds=1.0, rig=None, direct=False, env={}, directory=tmp_path,
                       say=said.append)
    assert lines_of(next(tmp_path.glob("*.jsonl")))[-1]["via"] == "cli, no agent running"
    assert said == []


def test_a_direct_note_is_not_written_when_the_log_is_off_and_never_fails_the_step(tmp_path):
    assert note_direct("up", ok=True, seconds=1.0, rig="x", direct=True, env={"SUSHI_RIG_PLAY_LOG": "0"},
                       directory=tmp_path, say=lambda m: None) is False
    assert list(tmp_path.iterdir()) == []
    (tmp_path / "a-file").write_text("")
    said = []
    assert note_direct("up", ok=True, seconds=1.0, rig="x", direct=True, env={},
                       directory=tmp_path / "a-file" / "x", say=said.append) is False
    assert len(said) == 1 and "cannot write" in said[0]


def test_up_direct_and_up_with_no_agent_note_their_start_through_the_cli(monkeypatch, tmp_path, capsys):
    from sushi_rig import agent_client, cli, rig
    from sushi_rig.agent_client import Absent

    def nothing_listening(base, *args, **kwargs):
        raise Absent(f"nothing is listening at {base}")

    monkeypatch.setenv("SUSHI_RIG_PLAY_LOG_DIR", str(tmp_path))
    monkeypatch.setattr(rig, "up", lambda name, **kw: 0)
    monkeypatch.setattr(rig, "down", lambda force=False: 1)
    monkeypatch.setattr(agent_client, "probe", nothing_listening)
    assert cli._main(["up", "board", "--direct"]) == 0
    assert cli._main(["up", "board"]) == 0
    assert cli._main(["down"]) == 1
    events = [line for line in lines_of(next(tmp_path.glob("*.jsonl"))) if line["type"] == "event"]
    assert [(e["event"], e["ok"], e.get("rig"), e["via"]) for e in events] == [
        ("start", True, "board", "cli --direct"), ("start", True, "board", "cli, no agent running"),
        ("stop", False, None, "cli, no agent running")]
    assert "play log" not in capsys.readouterr().err, "one line per command, which path it took, as before"


def test_the_agents_flags_reach_serve_and_without_them_serve_reads_the_environment(monkeypatch):
    from sushi_rig import agent as agent_module
    from sushi_rig import cli

    served = []
    monkeypatch.setattr(agent_module, "serve", lambda host, port, allow_hosts=(), **kw: served.append(kw) or 0)
    assert cli.main(["agent"]) == 0
    assert cli.main(["agent", "--no-play-log"]) == 0
    assert cli.main(["agent", "--play-log-interval", "30"]) == 0
    assert served[0] == {}, "the default asks nothing of the owner"
    assert served[1]["play_log"] == {"enabled": False, "interval": 10.0, "why": "--no-play-log"}
    assert served[2]["play_log"] == {"enabled": True, "interval": 30.0, "why": None}
