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
    LABEL, PlayLog, ProcReader, RouteCounts, Scrubber, SlowSchedule, SlowSys, SysReader, Writer, cpu_percent,
    exit_event, format_summary, git_commit, graph_signature, latency_chain, latency_frames, load_part,
    mhz_summary, parse_proc_stat, percentile, phase_name, phases, read_lines, role_ports, scheduling_summary,
    sessions, settings, summarise, sushi_facts, to_prune, xrun_deltas,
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


def test_proc_reader_resolves_once_at_a_runs_start_and_then_reads_only_those_pids(tmp_path):
    """The review (#311): no rescan. Sushi's recorded pid is the AppImage's
    wrapper and sushi.bin its child, so the children are found once, at the
    start; a process that appears later is not looked for."""
    now = [100.0]
    fake_proc(tmp_path, {
        50: stat_line(50, "pipewire", utime=10, rss=200),
        100: stat_line(100, "sushi", utime=100, threads=8, rss=1000),
        101: stat_line(101, "sushi.bin", ppid=100, utime=10, threads=2, rss=50),
        200: stat_line(200, "carla-rack", utime=40, rss=3000),
    })
    reader = ProcReader(tmp_path, clock=lambda: now[0])
    reader.hz, reader.page = 100, 4096
    assert reader.resolve({"sushi": 100, "carla": 200, "gone": 999, "nothing": None}) == {
        "sushi": [100, 101], "carla": [200], "gone": [999], "pipewire": [50]}
    first = reader.read({"agent": 999999})
    assert set(first) == {"sushi", "carla", "pipewire"}, "a pid that cannot be read is left out"
    assert first["sushi"] == {"pid": 100, "cpu": None, "rss_mb": round(1050 * 4096 / 1048576, 1), "threads": 10}
    fake_proc(tmp_path, {100: stat_line(100, "sushi", utime=150, threads=8, rss=1000),
                         101: stat_line(101, "sushi.bin", ppid=100, utime=20, threads=2, rss=50),
                         102: stat_line(102, "late", ppid=100, utime=999, threads=1, rss=1),
                         50: stat_line(50, "pipewire", utime=30, rss=200)})
    now[0] += 2.0
    second = reader.read()
    assert second["sushi"]["cpu"] == 30.0, "(150+20) - (100+10) ticks over 2 s at 100 Hz; 102 not looked for"
    assert second["pipewire"]["cpu"] == 10.0 and second["carla"]["cpu"] == 0.0


def test_a_pid_used_again_by_another_process_has_no_cpu(tmp_path):
    now = [0.0]
    fake_proc(tmp_path, {100: stat_line(100, "sushi", utime=500, start=1)})
    reader = ProcReader(tmp_path, clock=lambda: now[0])
    reader.resolve({"sushi": 100})
    reader.read()
    fake_proc(tmp_path, {100: stat_line(100, "sushi", utime=5, start=2)})
    now[0] += 1
    assert reader.read()["sushi"]["cpu"] is None


def test_a_threads_scheduling_is_read_from_its_stat_and_summarised(tmp_path):
    """Once at a run's start: are the audio threads SCHED_FIFO?"""
    def task(pid, tid, policy, prio):
        fields = ["S"] + ["0"] * 36 + [str(prio), str(policy), "0"]
        write(tmp_path / str(pid) / "task" / str(tid) / "stat", f"{tid} (t {tid}) " + " ".join(fields))

    task(100, 100, 0, 0)
    task(100, 101, 1, 88)
    task(101, 102, 1, 70)
    reader = ProcReader(tmp_path)
    assert reader.scheduling([100, 101, 404]) == {"threads": 3, "policies": {"other": 1, "fifo": 2},
                                                   "max_rt_priority": 88}
    assert scheduling_summary([]) == {"threads": 0, "policies": {}, "max_rt_priority": None}
    assert scheduling_summary([(2, 50), (3, 0)]) == {"threads": 2, "policies": {"rr": 1, "batch": 1},
                                                     "max_rt_priority": 50}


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
    for n, (gov, khz) in enumerate([("performance", 3_200_000), ("performance", 2_800_000), ("powersave", 1_000_000)]):
        write(cpus / f"cpu{n}" / "cpufreq" / "scaling_governor", gov)
        write(cpus / f"cpu{n}" / "cpufreq" / "scaling_cur_freq", str(khz))
    (cpus / "cpufreq").mkdir()  # not a cpuN
    hwmon = root / "class" / "hwmon"
    write(hwmon / "hwmon0" / "name", "acpitz")  # the firmware's: never read each sample
    write(hwmon / "hwmon0" / "temp1_input", "99000")
    write(hwmon / "hwmon1" / "name", "coretemp")
    write(hwmon / "hwmon1" / "temp1_label", "Core 0")
    write(hwmon / "hwmon1" / "temp1_input", "50000")
    write(hwmon / "hwmon1" / "temp2_label", "Package id 0")
    write(hwmon / "hwmon1" / "temp2_input", "61500")
    zones = root / "class" / "thermal"
    write(zones / "thermal_zone0" / "type", "acpitz")
    write(zones / "thermal_zone0" / "temp", "45000")
    write(zones / "thermal_zone1" / "type", "acpitz")
    write(zones / "thermal_zone1" / "temp", "47000")
    write(zones / "thermal_zone2" / "type", "broken")  # no temp: left out
    supplies = root / "class" / "power_supply"
    write(supplies / "AC" / "type", "Mains")
    write(supplies / "AC" / "online", "1")
    write(supplies / "BAT0" / "type", "Battery")
    write(supplies / "BAT0" / "capacity", "87")
    write(supplies / "BAT0" / "status", "Charging")


def test_each_sample_reads_only_cpufreq_and_the_cpus_own_temperature(tmp_path):
    """The review (#311): nothing that goes through ACPI or the EC each sample."""
    fake_sys(tmp_path)
    assert SysReader(tmp_path).read() == {
        "governor": {"performance": 2, "powersave": 1},
        "mhz": {"min": 1000, "mean": 2333, "max": 3200},
        "cpu_temp_c": 61.5,
    }


def test_the_firmwares_readings_are_mains_battery_and_the_acpi_zones(tmp_path):
    fake_sys(tmp_path)
    assert SlowSys(tmp_path).read() == {
        "ac": True, "battery": {"percent": 87, "status": "Charging"},
        "acpi_temps_c": {"acpitz": 45.0, "acpitz.1": 47.0},
    }
    assert SlowSys(tmp_path / "absent").read() == {}


def test_the_firmware_is_read_at_a_start_a_stop_a_burst_now_and_then_and_never_more():
    slow = SlowSchedule(every=300, burst_gap=60)
    assert slow.due(0, "interval"), "nothing read yet"
    slow.done(0, "rig_start")
    assert not slow.due(10, "interval") and not slow.due(299, "interval")
    assert slow.due(300, "interval")
    assert slow.due(20, "rig_start") and slow.due(20, "rig_stop"), "always at a run's start and end"
    assert slow.due(30, "xrun_burst")
    slow.done(30, "xrun_burst")
    assert not slow.due(60, "xrun_burst"), "a burst after a burst waits its gap"
    assert slow.due(90, "xrun_burst")
    assert not slow.due(300, "interval"), "any reading puts off the next periodic one"
    assert slow.due(330, "interval")


def test_sys_reader_on_nothing_is_empty_and_never_an_error(tmp_path):
    assert SysReader(tmp_path / "absent").read() == {}


def test_an_unreadable_value_is_left_out_not_an_error(tmp_path):
    fake_sys(tmp_path)
    governor = tmp_path / "devices" / "system" / "cpu" / "cpu2" / "cpufreq" / "scaling_governor"
    governor.unlink()
    governor.mkdir()  # reading a directory fails as an unreadable file does
    write(tmp_path / "class" / "hwmon" / "hwmon1" / "temp2_input", "not a number")
    read = SysReader(tmp_path).read()
    assert read["governor"] == {"performance": 2}
    assert "cpu_temp_c" not in read


def test_the_pure_sys_helpers():
    assert mhz_summary([None, 0, 2_000_000, 3_000_000]) == {"min": 2000, "mean": 2500, "max": 3000}
    assert mhz_summary([None]) is None


# --------------------------------------------------------------------------- #
# pw-top: load and xruns
# --------------------------------------------------------------------------- #

def test_xruns_are_counted_since_the_last_sample():
    assert xrun_deltas(None, {"sushi": 5}) is None, "no baseline: the rig may have been up for hours"
    assert xrun_deltas({"sushi": 5, "dev": 10}, {"sushi": 7, "dev": 10}) == {"sushi": 2, "dev": 0}
    assert xrun_deltas({"sushi": 5}, {"sushi": 5, "vistap": 3}) == {"sushi": 0, "vistap": 3}, \
        "a node that appeared counts whole"
    assert xrun_deltas({"sushi": 50}, {"sushi": 2}) == {"sushi": 2}, "made again: its count is new"


def test_the_load_part_is_the_rigs_nodes_and_the_devices_xruns_apart():
    """The review (#311): the rig's xruns are what the page's XRUNS tile
    counts, the device's are kept beside them."""
    part = load_part(parse_pw_top(PW_TOP), {"sushi": 1, "amp": 2})
    assert (part["quantum"], part["rate"], part["block_ms"]) == (1024, 48000, 21.333)
    assert part["driver"] == "alsa_input.usb-Audient"
    assert part["load"]["total"] == pytest.approx(0.26)
    assert part["load"]["nodes"]["NAM"] == {"load": 0.23, "busy_ms": 4.9}
    assert part["counts"] == {"NAM": 2, "Carla": 0, "sushi": 0}
    assert part["device"] == 1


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


def test_requests_are_a_count_and_a_total_time_per_route_taken_once():
    routes = RouteCounts()
    for ms in (1.0, 2.5):
        routes.add("/health", ms)
    routes.add("/events", None)
    routes.add("other", 4.0)
    assert routes.take() == {"/events": {"n": 1, "ms": 0.0}, "/health": {"n": 2, "ms": 3.5},
                             "other": {"n": 1, "ms": 4.0}}
    assert routes.take() == {}


# --------------------------------------------------------------------------- #
# The Broken band, from the agent's side
# --------------------------------------------------------------------------- #

RIG = {"running": True, "pgid": 40, "started_at": "2026-12-05T20:00:00"}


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
    ("keeping qpwgraph: seeing it stay up, and starting it again if it died", "qpwgraph_kept"),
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


def test_sushi_facts_are_its_versions_and_each_plugins_declared_latency_and_never_its_timings():
    controller = fake_controller()
    asked = []
    controller.timings.get_timings_enabled = lambda: asked.append("timings")
    assert sushi_facts(controller) == {
        "version": "1.3.0", "api": "1.2.0",
        "plugins": [{"track": "voice", "processor": "octave", "frames": 3421.0,
                     "source": "sushi parameter 'latency' (an LV2 latency port)"}],
    }
    assert asked == [], "the review (#311): Sushi's timings are not asked about"


def test_a_part_sushi_does_not_answer_is_said_and_the_rest_kept():
    facts = sushi_facts(fake_controller(broken=("api", "tracks")))
    assert facts["version"] == "1.3.0"
    assert facts["unread"] == ["api: RuntimeError", "plugins: RuntimeError"]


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


def test_every_entry_point_swallows_what_goes_wrong_inside_it(tmp_path):
    """The review (#311): `lifecycle` was not guarded, and the agent calls it
    before a switch's fallback. Each entry point here is given what makes its
    own work raise, and returns."""
    log = PlayLog(tmp_path, say=lambda m: None)
    log.lifecycle("up", ok=True, seconds="not a number", marks=[], rig="r")
    log.lifecycle("up", ok=False, seconds=1.0, marks=[("a", "b"), ("end", None)], rig="r", reason=7)
    log.logged("record", None)
    log.routes = None
    log.request("/x", 1.0)
    log._midi = None
    log.midi_heard()
    log._pending = None
    log.event("x")
    log.writer = None
    asyncio.run(log.stop())
    log.root = object()  # static_facts cannot read it
    asyncio.run(log.start())


def test_a_lifecycle_event_has_its_phases_and_a_failures_last_line():
    log = PlayLog(Path("/nonexistent"), say=lambda m: None)
    log.lifecycle("up", ok=False, seconds=2.3456, marks=[("starting sushi", 1.0), ("end", 2.0)], rig="board",
                  reason="first\nSushi exited during startup")
    event = json.loads(log._pending[-1])
    assert event["event"] == "start" and event["ok"] is False and event["seconds"] == 2.346
    assert event["phases"] == [{"phase": "spawn_sushi", "s": 1.0}] and event["rig"] == "board"
    assert event["reason"] == "Sushi exited during startup"


def test_a_start_says_how_many_qpwgraph_starts_it_took():
    """#349's run on the rig: a retry showed only as a long `qpwgraph_kept`."""
    log = PlayLog(Path("/nonexistent"), say=lambda m: None)
    log.lifecycle("up", ok=True, seconds=2.0, marks=[], rig="board", qpwgraph_attempts=2)
    assert json.loads(log._pending[-1])["qpwgraph_attempts"] == 2
    log.lifecycle("down", ok=True, seconds=1.0, marks=[], rig="board")
    assert "qpwgraph_attempts" not in json.loads(log._pending[-1]), "none given, none written"


def test_a_restart_that_brought_the_rig_back_logs_why_as_well_as_what_became_of_it():
    """Review of PR #324: the last line of a restart that failed and brought
    the rig back says only that it was brought back; why it failed is the
    failed start's first line that is not a warning (`cause`). And a run
    began, which the next sample counts from (`started`)."""
    log = PlayLog(Path("/nonexistent"), say=lambda m: None)
    log.lifecycle("restart", ok=False, seconds=3.0, marks=[], rig="board",
                  reason="warning: a link\nSushi exited during startup\nThe restart did not take, so board was "
                         "brought back as it was before the restart: it plays on.",
                  cause="warning: a link\nSushi exited during startup — see ~/x/failed-restart/sushi.log",
                  started=True)
    event = json.loads(log._pending[-1])
    assert event["reason"].endswith("it plays on.")
    assert event["cause"] == "Sushi exited during startup — see ~/x/failed-restart/sushi.log"
    assert log._started_here is True
    log._started_here = False
    log.lifecycle("restart", ok=False, seconds=1.0, marks=[], rig="board", reason="refused")
    assert "cause" not in json.loads(log._pending[-1]) and log._started_here is False


def test_a_stop_while_a_write_waits_its_turn_loses_no_line_and_keeps_their_order(tmp_path):
    """#384's review: `stop` cancelled the sampling task while its flush,
    the lines already taken off the queue, waited for a thread to write
    them. A write not yet begun was cancelled with it, and the log lost its
    last lines (seen as 3 samples of 4 under full load). Here the one thread
    is held busy, so the flush's write waits its turn when `stop` comes."""
    import threading
    from concurrent.futures import ThreadPoolExecutor

    log = PlayLog(tmp_path / "logs", say=lambda m: None, today=lambda: DAY, scrub=Scrubber(None, []))

    async def go():
        loop = asyncio.get_running_loop()
        pool = ThreadPoolExecutor(max_workers=1)
        loop.set_default_executor(pool)
        log._loop = loop
        release = threading.Event()
        busy = loop.run_in_executor(None, release.wait, 30.0)  # the one thread, busy
        log._queue({"type": "event", "t": "x", "event": "one"})
        log._queue({"type": "event", "t": "x", "event": "two"})
        log._task = asyncio.ensure_future(log._flush())  # as the sampling task, flushing
        deadline = time.monotonic() + 10.0
        while log._pending:
            assert time.monotonic() < deadline, "the flush never took its lines"
            await asyncio.sleep(0.01)
        stopping = asyncio.ensure_future(log.stop())
        while not log._task.done():
            assert time.monotonic() < deadline, "stop never cancelled the sampling task"
            await asyncio.sleep(0.01)
        release.set()
        await asyncio.wait_for(stopping, 10.0)
        await busy

    asyncio.run(go())
    events = [line.get("event") for line in written(tmp_path) if line["type"] == "event"]
    assert events == ["one", "two", "agent_stop"]


def test_a_write_waits_for_the_one_before_it_so_agent_stop_is_last(tmp_path):
    """The other half of that fix: with a thread for each, a later write
    (stop's) could land before an earlier one still writing. Each waits for
    the one before. The pause before the first is let go gives an unordered
    write the time to land first; with the order kept it changes nothing."""
    import threading
    from concurrent.futures import ThreadPoolExecutor

    log = PlayLog(tmp_path / "logs", say=lambda m: None, today=lambda: DAY, scrub=Scrubber(None, []))
    real, entered, release = log.writer.write, threading.Event(), threading.Event()

    def write(lines):
        if not entered.is_set():
            entered.set()
            release.wait(30.0)
        return real(lines)

    log.writer.write = write

    async def go():
        loop = asyncio.get_running_loop()
        loop.set_default_executor(ThreadPoolExecutor(max_workers=4))
        log._loop = loop
        log._queue({"type": "event", "t": "x", "event": "one"})
        log._task = asyncio.ensure_future(log._flush())
        assert await asyncio.to_thread(entered.wait, 10.0), "the first write never began"
        stopping = asyncio.ensure_future(log.stop())
        await asyncio.sleep(0.2)
        release.set()
        await asyncio.wait_for(stopping, 10.0)

    asyncio.run(go())
    events = [line.get("event") for line in written(tmp_path) if line["type"] == "event"]
    assert events == ["one", "agent_stop"]


def test_a_stop_with_no_line_of_its_own_still_waits_for_a_write_under_way(tmp_path):
    """The #384 re-review: `stop` waited for a write under way only by
    queuing its own behind it, so a stop with no line to write (here the
    queue refuses `agent_stop`, as `event` swallows that) returned while
    the write was still going."""
    import threading

    log = PlayLog(tmp_path / "logs", say=lambda m: None, today=lambda: DAY, scrub=Scrubber(None, []))
    real, entered, release = log.writer.write, threading.Event(), threading.Event()

    def write(lines):
        entered.set()
        release.wait(30.0)
        return real(lines)

    log.writer.write = write

    async def go():
        log._loop = asyncio.get_running_loop()
        log._queue({"type": "event", "t": "x", "event": "one"})
        log._task = asyncio.ensure_future(log._flush())
        assert await asyncio.to_thread(entered.wait, 10.0), "the write never began"

        def refuse(line):
            raise RuntimeError("the queue refuses it")

        log._queue = refuse
        stopping = asyncio.ensure_future(log.stop())
        await asyncio.sleep(0.2)
        still_writing = not stopping.done()
        release.set()
        await asyncio.wait_for(stopping, 10.0)
        return still_writing

    try:
        assert asyncio.run(go()), "stop returned with the write still under way"
    finally:
        release.set()
    assert [line.get("event") for line in written(tmp_path) if line["type"] == "event"] == ["one"]


@pytest.mark.parametrize("own_line", [True, False], ids=["agent_stop queued behind it", "no line of its own"])
def test_a_stop_gives_up_a_write_whose_thread_never_returns_and_says_so(tmp_path, own_line):
    """The #386 review: with a write stuck in its thread (a stuck disk),
    `stop` waited for it for ever and the agent's shutdown hung. It waits
    `stop_wait` seconds, here a fraction of one, then says what it left.
    Given up, the write is not cancelled (`asyncio.shield`): it may yet
    land, and its lines are counted among those left; the lines of a write
    that ended before it are not."""
    import threading

    said: list[str] = []
    log = PlayLog(tmp_path / "logs", say=said.append, today=lambda: DAY, scrub=Scrubber(None, []),
                  stop_wait=0.3)
    real, entered, release = log.writer.write, threading.Event(), threading.Event()

    def stuck(lines):
        if any('"before"' in line for line in lines):
            return real(lines)  # the write that ends first
        entered.set()
        release.wait(30.0)

    log.writer.write = stuck

    async def go():
        try:
            log._loop = asyncio.get_running_loop()
            for n in range(3):
                log._queue({"type": "event", "t": "x", "event": "before", "n": n})
            await asyncio.wait_for(log._flush(), 10.0)
            assert log._unwritten == 0
            log._queue({"type": "event", "t": "x", "event": "one"})
            log._task = asyncio.ensure_future(log._flush())
            assert await asyncio.to_thread(entered.wait, 10.0), "the write never began"
            if not own_line:
                def refuse(line):
                    raise RuntimeError("the queue refuses it")

                log._queue = refuse
            began = time.monotonic()
            await asyncio.wait_for(log.stop(), 5.0)
            return time.monotonic() - began
        finally:
            release.set()

    try:
        took = asyncio.run(go())
    finally:
        release.set()
    assert took < 5.0
    assert len(said) == 1 and "stopped without its last writes, still not done after 0.3 s" in said[0]
    left = 2 if own_line else 1  # "one", and agent_stop if it was queued behind it; not the three before
    assert f"; {left} line(s) may not have been written" in said[0]
    assert [line.get("n") for line in written(tmp_path) if line.get("event") == "before"] == [0, 1, 2]


def test_a_stop_leaves_no_flush_of_the_log_pending(tmp_path):
    """`stop` writes what the delayed flush would have, so that flush, and
    the one `agent_stop` asks for, are cancelled rather than left to wake
    after the log has stopped, or sat out by `stop` waiting for it: half a
    second of a shutdown spent on a flush with nothing left to write. The
    #384 re-review found nothing failed with the cancelling taken out."""
    log = PlayLog(tmp_path / "logs", say=lambda m: None, today=lambda: DAY, scrub=Scrubber(None, []))

    async def go():
        log._loop = asyncio.get_running_loop()
        log.event("one")  # its flush is delayed half a second
        assert log._flush_task is not None and not log._flush_task.done()
        await asyncio.wait_for(log.stop(), 10.0)
        assert log._flush_task.cancelled(), "stop waited the delayed flush out"
        return [t for t in asyncio.all_tasks() if t is not asyncio.current_task()]

    assert asyncio.run(go()) == []
    assert [line.get("event") for line in written(tmp_path) if line["type"] == "event"] == ["one", "agent_stop"]


def test_a_log_run_again_in_a_new_loop_writes_without_waiting_on_the_old_ones_writes(tmp_path):
    """#384's CI: chaining each write onto the one before broke a log used
    under a second `asyncio.run`, whose first write waited on a task of the
    first loop, closed by then (3.11 and 3.14 refused it, 3.13 let it by).
    A write done needs no waiting for, and one of another loop cannot be
    waited for here: one left pending in a closed loop stands for that, and
    fails on every Python without the check."""
    log = PlayLog(tmp_path / "logs", say=lambda m: None, today=lambda: DAY, scrub=Scrubber(None, []))

    async def flush(event):
        log._loop = asyncio.get_running_loop()
        log._queue({"type": "event", "t": "x", "event": event})
        await asyncio.wait_for(log._flush(), 10.0)

    asyncio.run(flush("one"))
    assert log._writing is not None and log._writing.done()
    asyncio.run(flush("two"))
    gone = asyncio.new_event_loop()
    try:
        log._writing = gone.create_future()  # a write that never finished, its loop closed
    finally:
        gone.close()
    asyncio.run(flush("three"))
    events = [line.get("event") for line in written(tmp_path) if line["type"] == "event"]
    assert events == ["one", "two", "three"]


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
    lines = a_session() + [
        {"type": "sys", "t": t(0), "why": "rig_start", "acpi_temps_c": {"acpitz": 48.0}},
        sample(1, 20, load=0.1, song=1, sys={"cpu_temp_c": 58.5}),
        sample(1, 30, load=0.1, song=1, sys={"cpu_temp_c": 66.0}),
    ]
    summary = summarise(lines)
    assert summary["samples"] == 6 and summary["interval_s"] == 10.0
    played = {row["what"]: row for row in summary["played"]}
    first = played["gig #1 Song 1 (board)"]
    assert (first["seconds"], first["xruns"]) == (30, 7)
    assert first["load"]["max"] == 0.5 and first["load"]["p95"] == pytest.approx(0.49)
    assert first["worst_minute"] == {"minute": "2026-12-05 20:01 UTC", "xruns": 5, "peak_load": 0.4}
    assert played["gig #2 Song 2 (board)"]["seconds"] == 30
    assert summary["starts"]["n"] == 1 and summary["starts"]["phases"]["sushi_up"]["p50"] == 2.0
    assert summary["switches"]["n"] == 1
    assert summary["latency"]["predicted"]["ms"] == 11.33 and summary["latency"]["capture"]["frames"] == 288.0
    assert summary["temps_c"]["cpu"]["min"] == 58.5 and summary["temps_c"]["cpu"]["max"] == 66.0
    assert summary["temps_c"]["acpitz"]["max"] == 48.0
    assert summary["log_cpu_ms"]["mean"] == 0.8
    assert set(summary) == {"from", "to", "interval_s", "samples", "played", "starts", "restarts", "switches",
                            "latency", "temps_c", "log_cpu_ms"}, "the review (#311): only these"


def test_the_printed_summary_has_each_section():
    text = format_summary(summarise(a_session() + [sample(1, 20, song=1, sys={"cpu_temp_c": 60.0})]))
    for heading in ("Played (per song or rig)", "Start and switch times", f"Latency chain ({LABEL})",
                    "Temperatures", "The log's own cost"):
        assert heading in text
    assert "round trip as reported: 544.0 frames = 11.33 ms" in text
    assert "gig #1 Song 1 (board): 0m30s, load peak 50% p95 49%, xruns 7" in text
    assert "start: 1, median 4.2 s" in text and "switch: 1, median 0.3 s" in text
    assert "phases (median): prepare 1.0 s, sushi_up 2.0 s" in text
    assert "cpu: 60.0-60.0 C" in text
    assert "mean 0.8 ms CPU a sample" in text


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

def test_the_clis_up_and_down_write_no_play_log_and_say_nothing_of_one_even_where_it_cannot_write(
        monkeypatch, tmp_path, capsys):
    """A rig started with no agent running is not sampled: the CLI has no log
    to write and no retry to promise ("tries again in 60 s" was not true there)."""
    from sushi_rig import agent_client, cli, rig
    from sushi_rig.agent_client import Absent

    def nothing_listening(base, *args, **kwargs):
        raise Absent(f"nothing is listening at {base}")

    (tmp_path / "a-file").write_text("")
    monkeypatch.setenv("SUSHI_RIG_PLAY_LOG_DIR", str(tmp_path / "a-file" / "playlogs"))
    monkeypatch.setattr(rig, "up", lambda name, **kw: 0)
    monkeypatch.setattr(rig, "down", lambda force=False: 0)
    monkeypatch.setattr(agent_client, "probe", nothing_listening)
    assert cli._main(["up", "board", "--direct"]) == 0
    assert cli._main(["up", "board"]) == 0
    assert cli._main(["down"]) == 0
    assert "play log" not in capsys.readouterr().err
    assert sorted(p.name for p in tmp_path.iterdir()) == ["a-file"]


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


# --------------------------------------------------------------------------- #
# The review (#311): the log's own flow, driven sample by sample
# --------------------------------------------------------------------------- #

DAY = "2026-12-05"
RUN = {"running": True, "config_name": "board", "started_at": "2026-12-05T20:00:00", "pgid": 40,
       "children": {"sushi": {"pid": 100}, "amp": {"pid": 200}}}


def top_text(nam: int, device: int) -> str:
    """The fixture a real rig printed, with NAM's and the device's ERR set."""
    text = PW_TOP.replace("0.23    2                   + NAM", f"0.23 {nam:4d}                   + NAM")
    return text.replace("0.00    1   S32LE 10 48000 alsa_input", f"0.00 {device:4d}   S32LE 10 48000 alsa_input")


def snap(rig=RUN, **over):
    return {"described": rig, "children": rig.get("children"), "pages": 0, "agent_pid": os.getpid(),
            "crashed": [], **over}


def driven(tmp_path, snaps, facts=None, scrub=None, said=None):
    feed = iter(snaps)

    async def snapshot():
        return next(feed)

    return PlayLog(tmp_path / "logs", snapshot=snapshot, latency_facts=(lambda: facts) if facts else None,
                   proc=ProcReader(tmp_path / "proc"), sys_reader=SysReader(tmp_path / "sys"),
                   slow_sys=SlowSys(tmp_path / "sys"), say=(said.append if said is not None else lambda m: None),
                   today=lambda: DAY, scrub=scrub or Scrubber(None, []))


async def tick(log, n=1):
    log._loop = asyncio.get_running_loop()
    for _ in range(n):
        await log._tick()
        if log._latency_task is not None:
            await log._latency_task
        await log._flush()


def written(tmp_path):
    return lines_of(tmp_path / "logs" / f"{DAY}.jsonl")


def test_the_rigs_xruns_are_the_xruns_tiles_and_the_devices_are_kept_apart(tmp_path):
    log = driven(tmp_path, [snap(pw_top=top_text(2, 1), pw_top_run="own"),
                            snap(pw_top=top_text(3, 11), pw_top_run="own")])
    asyncio.run(tick(log, 2))
    first, second = [line for line in written(tmp_path) if line["type"] == "sample"]
    assert first["xruns"]["total"] is None and first["device_xruns"] is None, "nothing to count from"
    assert second["xruns"] == {"total": 1, "nodes": {"NAM": 1}}
    assert second["device_xruns"] == 10, "the interface's own, not in the rig's total"


def test_the_sleep_locks_exit_is_a_child_exit_in_the_log_as_a_crash_is(tmp_path):
    """#339's re-review: the sleep lock's exit (B6) is kept out of the
    supervisor's `crashed`, which the log read alone, so the log no longer
    had it. It is a `child_exit` event, once, as a crash is."""
    lost = {"name": "sleep-lock", "pid": 99, "returncode": 1, "signal": None, "phase": "running",
            "at": "2026-12-05T20:01:00", "means": "nothing now stops this machine sleeping",
            "log": "/logs/sleep-lock.log"}
    log = driven(tmp_path, [snap(), snap(sleep_lock_lost=lost), snap(sleep_lock_lost=lost)])
    asyncio.run(tick(log, 3))
    exits = [line for line in written(tmp_path) if line.get("event") == "child_exit"]
    assert len(exits) == 1, exits
    assert {k: exits[0][k] for k in ("name", "pid", "returncode", "phase")} == \
        {"name": "sleep-lock", "pid": 99, "returncode": 1, "phase": "running"}
    assert "log" not in exits[0], "no log path in the play log"


def test_the_power_holds_exit_is_a_child_exit_in_the_log_as_the_sleep_locks_is(tmp_path):
    """The power hold's exit, kept out of `crashed` as the sleep lock's is,
    is a `child_exit` event, once."""
    lost = {"name": "power-hold", "pid": 98, "returncode": 1, "signal": None, "phase": "startup",
            "at": "2026-12-22T20:01:00", "means": "nothing holds the performance power profile",
            "log": "/logs/power-hold.log"}
    log = driven(tmp_path, [snap(), snap(power_hold_lost=lost), snap(power_hold_lost=lost)])
    asyncio.run(tick(log, 3))
    exits = [line for line in written(tmp_path) if line.get("event") == "child_exit"]
    assert len(exits) == 1, exits
    assert {k: exits[0][k] for k in ("name", "pid", "returncode", "phase")} == \
        {"name": "power-hold", "pid": 98, "returncode": 1, "phase": "startup"}


def test_a_live_switch_is_the_same_run_and_its_nodes_counts_go_on(tmp_path):
    """Found in the review's rework: the run was keyed by the rig's name too,
    so a live switch began a "new" run and counted Sushi's whole ERR again."""
    switched = {**RUN, "config_name": "lead"}
    log = driven(tmp_path, [snap(pw_top=top_text(50, 1), pw_top_run="own"),
                            snap(pw_top=top_text(50, 1), pw_top_run="own"),
                            snap(rig=switched, pw_top=top_text(51, 1), pw_top_run="own")])
    asyncio.run(tick(log, 3))
    samples = [line for line in written(tmp_path) if line["type"] == "sample"]
    assert [s["rig"] for s in samples] == ["board", "board", "lead"]
    assert [s["xruns"]["total"] for s in samples] == [None, 0, 1]
    assert [line["why"] for line in written(tmp_path) if line["type"] == "sys"] == ["rig_start"], \
        "a switch is not a run's start"


def test_a_burst_reads_the_firmware_and_a_burst_after_it_waits_its_gap(tmp_path):
    now = [0.0]
    log = driven(tmp_path, [snap(pw_top=top_text(0, 1), pw_top_run="own"),
                            snap(pw_top=top_text(10, 1), pw_top_run="own"),
                            snap(pw_top=top_text(20, 1), pw_top_run="own"),
                            snap(rig={"running": False}),
                            ])
    log.clock = lambda: now[0]

    async def go():
        await tick(log)
        now[0] = 10.0
        await tick(log)  # a burst: read
        now[0] = 20.0
        await tick(log)  # a burst 10 s after: not read
        now[0] = 30.0
        await tick(log)  # the run ended: read
    asyncio.run(go())
    lines = written(tmp_path)
    assert [line["why"] for line in lines if line["type"] == "sys"] == ["rig_start", "xrun_burst", "rig_stop"]
    assert [line["xruns"] for line in lines if line.get("event") == "xrun_burst"] == [10, 10]
    start = next(line for line in lines if line["type"] == "sys")
    assert "scheduling" in start, "the threads' scheduling, once, at the run's start"
    assert not any("scheduling" in line for line in lines if line["type"] == "sample")


def test_the_latency_line_waits_for_a_pw_top_sample_and_uses_the_quantum_the_graph_granted(tmp_path):
    facts = {"rig": "board", "pw_dump": PW_DUMP,
             "roles": {"guitar-in": [CAPTURE], "monitor-out": [PLAYBACK]}, "sushi": {"version": "1.3.0"}}
    log = driven(tmp_path, [snap(pw_top_run="none"), snap(pw_top=top_text(0, 0), pw_top_run="own")], facts=facts)
    asyncio.run(tick(log, 1))
    assert not any(line["type"] == "latency" for line in written(tmp_path)), "no granted quantum yet"
    asyncio.run(tick(log, 1))
    (latency,) = [line for line in written(tmp_path) if line["type"] == "latency"]
    assert latency["why"] == "rig_seen" and latency["quantum_from"].startswith("pw-top")
    assert (latency["quantum"], latency["rate"]) == (1024, 48000), "pw-top's, not Sushi's requested 256"
    assert latency["capture"]["capture"]["frames"] == 1024 + 32


def test_with_no_pw_top_sample_the_latency_line_says_it_used_the_requested_quantum(tmp_path):
    facts = {"rig": "board", "pw_dump": PW_DUMP, "roles": {"guitar-in": [CAPTURE], "monitor-out": [PLAYBACK]}}
    log = driven(tmp_path, [snap(load_error="pw-top is not installed", pw_top_run="failed")], facts=facts)
    asyncio.run(tick(log, 1))
    (latency,) = [line for line in written(tmp_path) if line["type"] == "latency"]
    assert latency["quantum"] == 256 and latency["quantum_from"].startswith("requested")
    assert "pw-top is not installed" in latency["quantum_from"]


def test_the_scrubber_takes_out_the_home_folder_and_the_hosts_names_in_any_case():
    scrub = Scrubber("/home/Sonny Dewfall/", ["sonny-dewfall-xps", "abc"])
    assert scrub.text("/home/Sonny Dewfall/x on Sonny-Dewfall-XPS") == "~/x on <host>"
    assert scrub.text("abc stays: too short to be taken out safely") == "abc stays: too short to be taken out safely"
    assert scrub.value({"/home/Sonny Dewfall/k": ["sonny-dewfall-xps.yaml", 3]}) == {"~/k": ["<host>.yaml", 3]}
    name = os.uname().nodename
    if len(name) >= 4:
        assert Scrubber.here().text(f"on {name.upper()}") == "on <host>"


def test_the_scrubber_takes_out_the_logins_names_as_whole_tokens(monkeypatch):
    """A desktop may name itself by the login in what logind lists (the
    laptop run, #349), and a login name may be its owner's. Fake names."""
    scrub = Scrubber("/home/alice-test", ["alice-test-xps"], ["alice-test", "bob", "pi", "root", "sushi"])
    assert scrub.text("by alice-test and ALICE-TEST") == "by <user> and <user>"
    assert scrub.text("/home/alice-test/x on alice-test-xps") == "~/x on <host>", "home, then host whole"
    assert scrub.text("bob, bobsleigh and pi") == "<user>, bobsleigh and pi", "whole tokens, three letters up"
    assert scrub.text("the checkout root and sushi-rig") == "the checkout root and sushi-rig", \
        "root is nobody's, and the log's own words stay"
    assert scrub.value({"who": ["alice-test"], "alice-test": 1}) == {"who": ["<user>"], "alice-test": 1}, \
        "a key is the log's own word (#381's review); only a map of names has the login's taken out"
    assert scrub.value({"procs": {"alice-test": {"pid": 3}}}) == {"procs": {"<user>": {"pid": 3}}}
    monkeypatch.setenv("USER", "alice-test")
    monkeypatch.setenv("LOGNAME", "carol-test")
    assert {"alice-test", "carol-test"} <= playlog.login_names()
    assert Scrubber.here().text("held by alice-test for carol-test") == "held by <user> for <user>"


@pytest.mark.parametrize("login", ["rig", "max", "why"])
def test_a_login_that_is_one_of_the_logs_words_leaves_its_keys_and_whys_alone(monkeypatch, login):
    """#381's review: with the login `rig`, the key `rig` was written
    `<user>`, `rig_seen` `<user>_seen` and `sushi-rig` `sushi-<user>`, and
    the play log's own readers lost them. Such a login is not taken out."""
    monkeypatch.setenv("USER", login)
    monkeypatch.setenv("LOGNAME", login)
    assert login in playlog.log_words()
    scrub = Scrubber.here()
    line = {"type": "meta", "why": "rig_seen", "rig": "board", "child": "sushi-rig",
            "load": {"max": 1.0, "min": 0.5}, "procs": {"sushi": {"pid": 3}}, "note": f"why the {login} max"}
    assert scrub.value(line) == line
    log = PlayLog(Path("/nonexistent"), say=lambda m: None)  # its own Scrubber.here()
    log.lifecycle("up", ok=False, seconds=1.0, marks=[], rig="board", reason="Sushi exited during startup")
    event = json.loads(log._pending[-1])
    assert event["rig"] == "board" and event["event"] == "start"
    lines = a_session()
    assert summarise([scrub.value(one) for one in lines]) == summarise(lines)
    assert format_summary(summarise([scrub.value(one) for one in lines])) == format_summary(summarise(lines))


def test_a_login_is_taken_out_whole_never_from_a_word_joined_by_an_underscore_nor_all_digits():
    scrub = Scrubber(None, [], ["alice", "1000"])
    assert scrub.text("alice, alice-test, alice_seen, x_alice") == "<user>, <user>-test, alice_seen, x_alice"
    assert scrub.text("uid 1000 at 2026-12-04T10:00:00.1000Z") == "uid 1000 at 2026-12-04T10:00:00.1000Z", \
        "an all-digit login is not taken out: it would take digits out of times and counts"


@pytest.mark.parametrize("users, hosts", [(["user"], []), (["host"], []), (["alice-test"], ["host"]),
                                          (["alice-test", "user"], ["alice-test-xps", "user"])])
def test_scrubbing_twice_is_scrubbing_once(users, hosts):
    """#381's review: a bundle scrubs each line again, and a login `user`
    wrote `<<user>>`; one called `host` broke `<host>`."""
    scrub = Scrubber("/home/alice-test", hosts, users)
    text = "/home/alice-test/x on alice-test-xps by alice-test, user and host <host> <user>"
    once = scrub.text(text)
    assert scrub.text(once) == once
    value = {"who": text, "procs": {"alice-test": text}}
    assert scrub.value(scrub.value(value)) == scrub.value(value)


def test_no_line_and_no_bundle_member_names_the_login(tmp_path):
    """What the agent writes of the lid (a holder named by the login) and
    anything else that names it is scrubbed as queued and again as bundled."""
    login = "alice-test"
    scrub = Scrubber(None, [], [login])
    log = driven(tmp_path, [], scrub=scrub)
    log.event("note", lid=f"{login} holds the lid switch", who=[login.upper()])
    asyncio.run(log._flush())
    text = (tmp_path / "logs" / f"{DAY}.jsonl").read_text()
    assert "<user> holds the lid switch" in text and login not in text.lower()
    old = tmp_path / "logs" / "2026-12-04.jsonl"
    old.write_text(json.dumps({"type": "meta", "t": "2026-12-04T10:00:00.000Z", "who": login}) + "\n"
                   + json.dumps(sample(0) | {"t": "2026-12-04T10:00:10.000Z", "load_error": f"as {login}"}) + "\n")
    out = tmp_path / "out.tar.gz"
    assert playlog.main("2026-12-04", make_bundle=True, out=out, directory=tmp_path / "logs", scrub=scrub) == 0
    with tarfile.open(out) as tar:
        members = [(m.name, tar.extractfile(m).read().decode()) for m in tar.getmembers()]
    assert members
    for name, content in members:
        assert login not in content.lower() and login not in name.lower(), name


def test_no_line_and_no_bundle_member_names_the_home_folder_or_the_host(tmp_path, capsys):
    """The review (#311): machine files are named after the host, and the
    host's name may be its owner's."""
    host = "sonny-dewfall-xps"
    home = str(tmp_path)  # the log's own folder is under it, as on the laptop
    scrub = Scrubber(home, [host])
    facts = {"rig": "board", "machine_name": "Sonny-Dewfall-XPS.yaml", "machine_sha256": "ab" * 32,
             "pw_dump_error": f"pw-dump failed reading {home}/.config on {host}"}
    log = driven(tmp_path, [snap(load_error=f"pw-top: {home}/bin/pw-top on {host}", pw_top_run="failed"),
                            snap(load_error="again", pw_top_run="failed")], facts=facts, scrub=scrub)
    (tmp_path / "logs").mkdir()
    (tmp_path / "logs" / f"{DAY}.jsonl").symlink_to("/dev/full")

    async def go():
        log._loop = asyncio.get_running_loop()
        log.lifecycle("up", ok=False, seconds=1.0, marks=[], rig="board", reason=f"see {home}/run/sushi.log")
        assert json.loads(log._pending[-1])["reason"] == "see ~/run/sushi.log", "scrubbed as it is queued"
        await tick(log)  # cannot write: said, dropped
        (tmp_path / "logs" / f"{DAY}.jsonl").unlink()
        log.writer._resume_at = 0
        log.event("note", where=f"{home}/x", who=host.upper())
        await tick(log)
    asyncio.run(go())
    text = (tmp_path / "logs" / f"{DAY}.jsonl").read_text()
    assert "log_resumed" in text and "~/logs" in text
    meta = [line for line in written(tmp_path) if line["type"] == "meta"]
    assert meta and all("machine_file" not in m and "machine_file_sha256" in m for m in meta)
    old = tmp_path / "logs" / "2026-12-04.jsonl"
    old.write_text(json.dumps({"type": "meta", "t": "2026-12-04T10:00:00.000Z",
                               "machine_file": {"name": "sonny-dewfall-xps.yaml", "sha256": "ab"}}) + "\n"
                   + json.dumps(sample(0) | {"t": "2026-12-04T10:00:10.000Z", "load_error": f"{home}/y"}) + "\n")
    out = tmp_path / "out.tar.gz"
    assert playlog.main("2026-12-04", make_bundle=True, out=out, directory=tmp_path / "logs", scrub=scrub) == 0
    assert playlog.main(DAY, make_bundle=True, out=tmp_path / "today.tar.gz", directory=tmp_path / "logs",
                        scrub=scrub) == 0
    members = []
    for bundle in (out, tmp_path / "today.tar.gz"):
        with tarfile.open(bundle) as tar:
            members += [(m.name, tar.extractfile(m).read().decode()) for m in tar.getmembers()]
    for name, content in [(f"{DAY}.jsonl", text), *members]:
        assert home not in content and host not in content.lower(), name
        assert "sonny-dewfall" not in name.lower()
    assert "sonny-dewfall-xps.yaml" not in members[0][1].lower()


def test_a_run_whose_nodes_pw_top_does_not_list_has_its_meta_and_a_latency_line_said_requested(tmp_path):
    """Found in the re-review: with none of the rig's nodes in pw-top there
    was no granted quantum and no load error, so the run's meta and latency
    line were never written."""
    facts = {"rig": "board", "pw_dump": PW_DUMP, "roles": {"guitar-in": [CAPTURE], "monitor-out": [PLAYBACK]},
             "sushi": {"version": "1.3.0"}}
    lonely = "\n".join(PW_TOP.splitlines()[3:6])  # the device and fmit: none of the rig's nodes
    log = driven(tmp_path, [snap(pw_top=lonely, pw_top_run="own")], facts=facts)
    asyncio.run(tick(log, 1))
    lines = written(tmp_path)
    (sample,) = [line for line in lines if line["type"] == "sample"]
    assert sample["missing_nodes"] and sample.get("quantum") is None
    (meta,) = [line for line in lines if line["type"] == "meta" and line["why"] == "rig_seen"]
    assert meta["sushi"] == "1.3.0"
    (latency,) = [line for line in lines if line["type"] == "latency"]
    assert latency["quantum"] == 256 and latency["quantum_from"].startswith("requested")
    assert "did not list the rig's nodes" in latency["quantum_from"]


def test_with_no_pw_top_run_the_meta_is_written_at_the_runs_start_and_the_latency_line_a_minute_later(tmp_path):
    facts = {"rig": "board", "pw_dump": PW_DUMP, "roles": {"guitar-in": [CAPTURE], "monitor-out": [PLAYBACK]},
             "sushi": {"version": "1.3.0"}}
    now = [0.0]
    log = driven(tmp_path, [snap(pw_top_run="none") for _ in range(7)], facts=facts)
    log.clock = lambda: now[0]

    async def go():
        for t in range(0, 70, 10):
            now[0] = float(t)
            await tick(log)
            if t == 0:
                kinds = [line["type"] for line in written(tmp_path)]
                assert "meta" in kinds[1:] and "latency" not in kinds, "the meta now, the latency line not yet"
    asyncio.run(go())
    lines = written(tmp_path)
    assert [line["why"] for line in lines if line["type"] == "meta"] == ["file", "rig_seen"]
    (latency,) = [line for line in lines if line["type"] == "latency"]
    assert latency["quantum"] == 256 and "no pw-top sample in the 60 s since the run began" in latency["quantum_from"]
    assert lines.index(latency) > [i for i, line in enumerate(lines) if line["type"] == "sample"][5]


def test_a_host_named_like_a_node_or_process_leaves_the_logs_words_alone(tmp_path):
    """The re-review: a host called "sushi" took every node name out."""
    scrub = Scrubber(None, ["sushi", "SUSHI.local", "box1"])
    assert scrub.text("+ sushi, Sushi.bin and sushi-rig") == "+ sushi, Sushi.bin and sushi-rig"
    assert scrub.text("box1 and toolbox12 and box1.yaml") == "<host> and toolbox12 and <host>.yaml", \
        "a whole token only"
    scrub.keep("Box1")
    assert scrub.text("box1") == "box1", "a node pw-top lists is never the host"
    log = driven(tmp_path, [snap(pw_top=top_text(0, 0), pw_top_run="own")],
                 scrub=Scrubber(str(tmp_path), ["sushi", "carla"]))
    asyncio.run(tick(log, 1))
    (sample,) = [line for line in written(tmp_path) if line["type"] == "sample"]
    assert {"sushi", "Carla", "NAM"} <= set(sample["load"]["nodes"])
    assert "<host>" not in (tmp_path / "logs" / f"{DAY}.jsonl").read_text()
    other = tmp_path / "other"
    other.mkdir()
    log = driven(other, [snap(pw_top=top_text(0, 0).replace("alsa_input.usb-Audient", "studiobox"), pw_top_run="own")],
                 scrub=Scrubber(None, ["studiobox"]))
    asyncio.run(tick(log, 1))
    (sample,) = [line for line in written(other) if line["type"] == "sample"]
    assert sample["driver"] == "studiobox", "a node pw-top lists keeps its name, whatever the host is called"


def test_what_json_cannot_hold_and_each_files_meta_are_scrubbed_too(tmp_path):
    home = str(tmp_path)
    scrub = Scrubber(home, ["buildbox"])

    class Odd:
        def __repr__(self):
            return f"Odd at {home}/x on buildbox"

    assert scrub.value({"p": Path(home) / "x", "o": Odd(), "n": 3, "b": True, "z": None}) == {
        "p": "PosixPath('~/x')", "o": "Odd at ~/x on <host>", "n": 3, "b": True, "z": None}
    log = driven(tmp_path, [], scrub=scrub)
    log._static = {"kernel_build": "#1 SMP built on buildbox", "where": f"{home}/src"}
    log.event("note", what=Odd())
    asyncio.run(log._flush())
    text = (tmp_path / "logs" / f"{DAY}.jsonl").read_text()
    assert json.loads(text.splitlines()[0])["kernel_build"] == "#1 SMP built on <host>"
    assert "buildbox" not in text and home not in text
