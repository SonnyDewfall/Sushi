"""Two NAMs in Carla at once (#128): how to host them, measured.

    python3 tool/spikes/amp_hosting/spike.py --nam DIR --work DIR

`--nam` is a NAM build as scripts/build-nam.sh (#212) leaves it: DIR/lv2/
holding neural_amp_modeler.lv2 and DIR/model/test.nam. `--work` is emptied
and used for the run's files. Needs jackd, Carla (run here as Ubuntu's
/usr/bin/carla runs it, under `--python`), and the JACK-Client, numpy and
python-osc packages in the Python that runs this.

It starts its own jackd on the dummy driver under a server name of its own,
and keeps every Carla off the rig's OSC port 22752, so it touches no rig and
no other test's Carla. Every process it starts is recorded by pid, started in
a session of its own, and stopped by that pid's group. It prints what it
found as JSON; README.md has what it found on 2026-12-24.

1. Two Carlas started as the rig starts one today: the same project, the
   same OSC port asked for.
2. Two Carlas each with its own engine client name, plugin name and OSC
   port; a parameter sent to one; then one restarted, as a model change
   restarts it, with the other's output measured throughout.
3. One Carla holding both NAMs, a parameter sent to the second by id.
"""
from __future__ import annotations

import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

import jack
import numpy as np
from pythonosc.udp_client import SimpleUDPClient

import argparse

_args = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
_args.add_argument("--nam", type=Path, required=True, help="a NAM build: DIR/lv2 and DIR/model/test.nam")
_args.add_argument("--work", type=Path, required=True, help="emptied, then used for the run's files")
_args.add_argument("--python", default="python3", help="the Python Carla's frontend runs under [python3]")
ARGS = _args.parse_args()
WORK = ARGS.work
NAM_LV2 = ARGS.nam / "lv2"
MODEL = ARGS.nam / "model" / "test.nam"
SERVER = "amp-hosting-spike"
SR, QUANTUM = 48000, 256
URI = "http://github.com/mikeoliphant/neural-amp-modeler-lv2"
PIDS: list[int] = []
FIND: dict = {}


def project(names: list[str]) -> str:
    plugins = "".join(
        " <Plugin>\n  <Info>\n   <Type>LV2</Type>\n"
        f"   <Name>{n}</Name>\n   <URI>{URI}</URI>\n  </Info>\n"
        "  <Data>\n   <Active>Yes</Active>\n   <CustomData>\n"
        "    <Type>http://lv2plug.in/ns/ext/atom#Path</Type>\n"
        f"    <Key>{URI}#model</Key>\n    <Value>{MODEL}</Value>\n"
        "   </CustomData>\n  </Data>\n </Plugin>\n"
        for n in names)
    return ("<?xml version='1.0' encoding='UTF-8'?>\n<!DOCTYPE CARLA-PROJECT>\n"
            f"<CARLA-PROJECT VERSION='2.0'>\n{plugins}</CARLA-PROJECT>\n")


def env(**extra: str) -> dict[str, str]:
    e = dict(os.environ)
    e.update(JACK_DEFAULT_SERVER=SERVER, JACK_NO_AUDIO_RESERVATION="1", LV2_PATH=str(NAM_LV2),
             QT_QPA_PLATFORM="offscreen", HOME=str(WORK / "home"))
    e.update(extra)
    return e


def start(cmd: list[str], log: Path, cwd: Path, **extra: str) -> subprocess.Popen:
    cwd.mkdir(parents=True, exist_ok=True)
    out = open(log, "w")
    p = subprocess.Popen(cmd, cwd=cwd, stdout=out, stderr=subprocess.STDOUT, env=env(**extra),
                         start_new_session=True)
    PIDS.append(p.pid)
    return p


def stop(p: subprocess.Popen) -> None:
    if p.poll() is None:
        os.killpg(p.pid, signal.SIGTERM)  # its own session: the pid we started and its children
        try:
            p.wait(timeout=10)
        except subprocess.TimeoutExpired:
            os.killpg(p.pid, signal.SIGKILL)
            p.wait(timeout=10)


def carla(tag: str, names: list[str], **extra: str) -> subprocess.Popen:
    d = WORK / tag
    d.mkdir(parents=True, exist_ok=True)
    (d / "amp.carxp").write_text(project(names))
    # /usr/bin/carla's own lines, with the Python named: a container's
    # python3 may not be the one its PyQt5 was built for.
    return start([ARGS.python, "/usr/share/carla/carla", "--with-appname=/usr/bin/carla",
                  "--with-libprefix=/usr", "-n", str(d / "amp.carxp")],
                 d / "carla.log", d, PATH="/usr/lib/carla:" + os.environ["PATH"], **extra)


def listening(pid: int) -> list[str]:
    """TCP ports listened on and UDP ports bound by the session of `pid`
    (read from /proc: this container has no ss)."""
    pids = []
    for d in Path("/proc").iterdir():
        if d.name.isdigit():
            try:
                fields = (d / "stat").read_text().rsplit(")", 1)[1].split()
            except OSError:
                continue
            if int(fields[3]) == pid:  # session id
                pids.append(d)
    inodes = set()
    for d in pids:
        try:
            for fd in (d / "fd").iterdir():
                try:
                    t = os.readlink(fd)
                except OSError:
                    continue
                if t.startswith("socket:["):
                    inodes.add(t[8:-1])
        except OSError:
            pass
    found = set()
    for proto in ("tcp", "tcp6", "udp", "udp6"):
        table = Path(f"/proc/net/{proto}")
        if not table.exists():
            continue
        for line in table.read_text().splitlines()[1:]:
            f = line.split()
            if f[9] in inodes and (proto.startswith("udp") or f[3] == "0A"):
                found.add(f"{proto[:3]} {int(f[1].split(':')[1], 16)}")
    return sorted(found)


class Player:
    def __init__(self) -> None:
        self.c = jack.Client("spike-player", servername=SERVER, no_start_server=True)
        self.out = self.c.outports.register("src")
        self.ins = [self.c.inports.register(f"back{i}") for i in range(2)]
        t = np.arange(SR) / SR
        self.sine = (0.1 * np.sin(2 * np.pi * 220 * t)).astype(np.float32)
        self.at = 0
        self.blocks: list[list[float]] = [[], []]
        self.recording = False
        self.c.set_process_callback(self._process)
        self.c.activate()

    def _process(self, frames: int) -> None:
        idx = (self.at + np.arange(frames)) % SR
        self.out.get_array()[:] = self.sine[idx]
        self.at = (self.at + frames) % SR
        if self.recording:
            for i, port in enumerate(self.ins):
                a = port.get_array()
                self.blocks[i].append(float(np.sqrt(np.mean(a * a))))

    def ports(self) -> list[str]:
        return sorted(p.name for p in self.c.get_ports(is_audio=True) if not p.name.startswith("spike-player"))

    def clients(self) -> list[str]:
        return sorted({p.name.split(":")[0] for p in self.c.get_ports()} - {"spike-player", "system"})

    def wait_ports(self, want: set[str], timeout: float = 30) -> bool:
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if want <= set(self.ports()):
                return True
            time.sleep(0.1)
        return False

    def link(self, src: str, dst: str) -> None:
        for _ in range(20):
            try:
                self.c.connect(src, dst)
                return
            except jack.JackError:
                time.sleep(0.25)
        raise RuntimeError(f"could not link {src} -> {dst}")

    def rms(self, seconds: float = 1.0) -> list[float]:
        self.blocks = [[], []]
        self.recording = True
        time.sleep(seconds)
        self.recording = False
        return [round(20 * np.log10(max(np.mean(b[len(b) // 4:]) if b else 0, 1e-9)), 2) for b in self.blocks]


def wait_port_open(port: int, timeout: float = 30) -> bool:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                return True
        except OSError:
            time.sleep(0.1)
    return False


def main() -> None:
    if WORK.exists():
        shutil.rmtree(WORK)
    WORK.mkdir(parents=True)
    (WORK / "home").mkdir()
    jackd = start(["jackd", "--no-realtime", "-n", SERVER, "-d", "dummy", "-r", str(SR), "-p", str(QUANTUM)],
                  WORK / "jackd.log", WORK)
    procs: list[subprocess.Popen] = [jackd]
    try:
        for _ in range(100):
            try:
                jack.Client("spike-probe", servername=SERVER, no_start_server=True).close()
                break
            except jack.JackError:
                time.sleep(0.1)
        player = Player()

        # --- 1. (a) as today's code would do it: same project, same OSC port asked for.
        a1 = carla("naive-1", ["NAM"], CARLA_OSC_TCP_PORT="23752", CARLA_OSC_UDP_PORT="23752")
        procs.append(a1)
        assert player.wait_ports({"NAM:Input", "NAM:Output"}), player.ports()
        wait_port_open(23752)
        a2 = carla("naive-2", ["NAM"], CARLA_OSC_TCP_PORT="23752", CARLA_OSC_UDP_PORT="23752")
        procs.append(a2)
        time.sleep(8)
        FIND["1_naive_two_carlas"] = {
            "clients": player.clients(), "ports": player.ports(),
            "first_listens": listening(a1.pid), "second_listens": listening(a2.pid),
            "second_alive": a2.poll() is None,
        }
        stop(a2); stop(a1); procs[1:] = []
        time.sleep(1)

        # --- 2. (a) named: own client name, own plugin name, own OSC port.
        b = {}
        for tag, osc in (("in0", 23760), ("in2", 23770)):
            b[tag] = carla(f"named-{tag}", [f"NAM-{tag}"], CARLA_CLIENT_NAME=f"Carla-{tag}",
                           CARLA_OSC_TCP_PORT=str(osc), CARLA_OSC_UDP_PORT=str(osc))
            procs.append(b[tag])
        ok = player.wait_ports({"NAM-in0:Input", "NAM-in0:Output", "NAM-in2:Input", "NAM-in2:Output"})
        wait_port_open(23760); wait_port_open(23770)
        FIND["2_named_two_carlas"] = {
            "ports_appeared": ok, "clients": player.clients(), "ports": player.ports(),
            "in0_listens": listening(b["in0"].pid), "in2_listens": listening(b["in2"].pid),
        }
        for i, tag in enumerate(("in0", "in2")):
            player.link("spike-player:src", f"NAM-{tag}:Input")
            player.link(f"NAM-{tag}:Output", f"spike-player:back{i}")
        time.sleep(1.5)
        before = player.rms()
        SimpleUDPClient("127.0.0.1", 23770).send_message("/Carla_in2/0/set_parameter_value", [1, -20.0])
        time.sleep(1.0)
        after = player.rms()
        FIND["2_named_two_carlas"]["output_dbfs_before"] = before
        FIND["2_named_two_carlas"]["output_dbfs_after_in2_output_lvl_-20"] = after

        # A model change on in2: stop its Carla and start it again; in0 measured throughout.
        player.blocks = [[], []]
        player.recording = True
        t0 = time.monotonic()
        stop(b["in2"])
        stopped = time.monotonic() - t0
        b["in2"] = carla("named-in2b", ["NAM-in2"], CARLA_CLIENT_NAME="Carla-in2",
                         CARLA_OSC_TCP_PORT="23770", CARLA_OSC_UDP_PORT="23770")
        procs.append(b["in2"])
        back = player.wait_ports({"NAM-in2:Input", "NAM-in2:Output"})
        ports_back = time.monotonic() - t0
        osc_back = wait_port_open(23770)
        player.link("spike-player:src", "NAM-in2:Input")
        player.link("NAM-in2:Output", "spike-player:back1")
        time.sleep(1.0)
        player.recording = False
        in0 = np.array(player.blocks[0])
        FIND["2_restart_in2"] = {
            "carla_stopped_after_s": round(stopped, 2), "ports_back_after_s": round(ports_back, 2),
            "osc_back": osc_back, "ports_back": back,
            "in0_blocks": len(in0), "in0_silent_blocks": int((in0 < 1e-4).sum()),
            "in0_min_block_rms_dbfs": round(20 * np.log10(max(in0.min(), 1e-9)), 2),
            "in2_listens_after": listening(b["in2"].pid),
        }
        for tag in ("in0", "in2"):
            stop(b[tag])
        procs[1:] = []
        time.sleep(1)

        # --- 3. (b) one Carla, two plugins.
        one = carla("one-carla", ["NAM-in0", "NAM-in2"], CARLA_CLIENT_NAME="Carla-amps",
                    CARLA_OSC_TCP_PORT="23780", CARLA_OSC_UDP_PORT="23780")
        procs.append(one)
        ok = player.wait_ports({"NAM-in0:Input", "NAM-in0:Output", "NAM-in2:Input", "NAM-in2:Output"})
        wait_port_open(23780)
        FIND["3_one_carla_two_plugins"] = {"ports_appeared": ok, "clients": player.clients(),
                                           "ports": player.ports(), "listens": listening(one.pid)}
        if ok:
            for i, tag in enumerate(("in0", "in2")):
                player.link("spike-player:src", f"NAM-{tag}:Input")
                player.link(f"NAM-{tag}:Output", f"spike-player:back{i}")
            time.sleep(1.5)
            before = player.rms()
            SimpleUDPClient("127.0.0.1", 23780).send_message("/Carla_amps/1/set_parameter_value", [1, -20.0])
            time.sleep(1.0)
            FIND["3_one_carla_two_plugins"]["output_dbfs_before"] = before
            FIND["3_one_carla_two_plugins"]["output_dbfs_after_id1_output_lvl_-20"] = player.rms()
            # A model change here is a restart of the one Carla, so of both amps.
            player.blocks = [[], []]
            player.recording = True
            t0 = time.monotonic()
            stop(one)
            one = carla("one-carla-b", ["NAM-in0", "NAM-in2"], CARLA_CLIENT_NAME="Carla-amps",
                        CARLA_OSC_TCP_PORT="23780", CARLA_OSC_UDP_PORT="23780")
            procs.append(one)
            player.wait_ports({"NAM-in0:Input", "NAM-in0:Output", "NAM-in2:Input", "NAM-in2:Output"})
            ports_back = time.monotonic() - t0
            for i, tag in enumerate(("in0", "in2")):
                player.link("spike-player:src", f"NAM-{tag}:Input")
                player.link(f"NAM-{tag}:Output", f"spike-player:back{i}")
            time.sleep(1.0)
            player.recording = False
            blocks = [np.array(b) for b in player.blocks]
            FIND["3_restart_the_one_carla"] = {
                "ports_back_after_s": round(ports_back, 2),
                "silent_blocks": [int((b < 1e-4).sum()) for b in blocks],
                "blocks": [len(b) for b in blocks],
                "block_s": QUANTUM / SR,
            }
        stop(one)
        procs[1:] = []
        player.c.deactivate(); player.c.close()
    finally:
        for p in reversed(procs):
            stop(p)
        FIND["pids_started"] = PIDS
        FIND["pids_still_running"] = [p for p in PIDS if subprocess.run(["kill", "-0", str(p)],
                                                                          capture_output=True).returncode == 0]
        print(json.dumps(FIND, indent=1))


if __name__ == "__main__":
    main()
