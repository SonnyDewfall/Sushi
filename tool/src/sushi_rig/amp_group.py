"""The channel amps' Carlas, checked after they start (#128, ADR-0003).

A rig with an amp per channel runs one Carla for each, in the rig's process
group, each given its own engine name, plugin name and OSC port
(`rig.plan_children`). Carla says nothing when one of those is taken: the
spike of ADR-0003 measured a second Carla whose plugin came up as
`Carla.01/NAM` and whose OSC server moved to the port asked for + 1, and
Carla 2.5.8 tries the next four ports in silence (CarlaEngineOsc.cpp). A rig
in that state looks healthy: the patchbay's links to `NAM-<channel>` are
never made, and a knob sent to the port asked for reaches another process.

So after the start, `identity_problems` looks at what each Carla really has:

- **its ports**, `NAM-<channel>:Input` and `:Output`, by those exact names in
  the graph (`port_problems`), naming any near miss such as
  `Carla.01/NAM-<channel>:Input`;
- **its OSC port**, held over both UDP (what the knobs are sent over) and TCP
  (what readiness is waited on) by that Carla's own process or one it
  started, and by no other (`osc_problems`), naming the holder if not.

The checks are pure over what was read; the readers (`graph_ports`,
`socket_holders`, `process_tree`) read the graph and /proc. Each problem is a
warning of the start, as the shared amp's are: never fatal.
"""

from __future__ import annotations

import os
import subprocess
import time
from pathlib import Path
from typing import Any, Callable, Collection, Iterable, Mapping

from .amp import amp_ports

# Carla 2.5.8 tries the port asked for and the next four
# (CarlaEngineOsc.cpp:94, :127): where to look for one that moved.
CARLA_PORT_TRIES = 4
PROC = Path("/proc")


# --- the checks, pure ---------------------------------------------------------

def port_problems(amps: Iterable[Mapping[str, Any]], ports: Collection[str]) -> list[str]:
    """What of each channel amp's two ports the graph lacks by name, with any
    port of the graph that ends as it should under another client (Carla's
    `Carla.01/` when the name was taken). `ports` is every port name the
    graph has, in any of its namings. Pure."""
    problems = []
    for amp in amps:
        client = str(amp.get("client"))
        absent = [port for port in amp_ports(client) if port not in ports]
        if not absent:
            continue
        near = sorted(p for p in ports if p not in amp_ports(client)
                      and any(p.endswith("/" + port) or p.endswith(port) for port in absent))
        problems.append(
            f"channel {amp.get('channel')}'s amp has no port {' or '.join(absent)} in the graph"
            + (f" (there is {', '.join(near)}: its plugin's name was taken, so the patchbay's links to "
               "it are not made)" if near else ": its Carla is not running the amp it was given, or "
               "registered no ports"))
    return problems


def osc_problems(
    amps: Iterable[Mapping[str, Any]],
    pids: Mapping[str, int],
    holders: Callable[[str, int], set[int]],
    family: Callable[[int], set[int]],
    names: Callable[[int], str] = lambda pid: "",
) -> list[str]:
    """Whether each channel amp's OSC port is held by its own Carla over UDP
    and TCP. `pids` is each amp child's pid; `holders(protocol, port)` the
    pids holding `port` ("udp", or "tcp" listening); `family(pid)` a pid
    and every process under it (`pw-jack` and Carla's launcher may start
    the process that opens the port); `names(pid)` a process's name, to say
    who holds a port that is not the amp's. Pure over what they answer."""
    problems = []
    for amp in amps:
        channel, port = amp.get("channel"), int(amp["osc_port"])
        pid = pids.get(str(amp.get("child")))
        if pid is None:
            continue
        ours = family(pid)
        for protocol in ("udp", "tcp"):
            held = holders(protocol, port)
            if held & ours:
                continue
            moved = next((port + k for k in range(1, CARLA_PORT_TRIES + 1)
                          if holders(protocol, port + k) & ours), None)
            others = sorted(held - ours)
            who = ", ".join(f"pid {p}" + (f" ({names(p)})" if names(p) else "") for p in others)
            if others:
                problems.append(
                    f"channel {channel}'s amp does not hold its OSC port {port}/{protocol}: {who} does"
                    + (f", and its Carla took {moved} instead" if moved else "")
                    + ", so its knobs are sent to another process")
            elif moved:
                problems.append(f"channel {channel}'s amp holds OSC port {moved}/{protocol}, not the "
                                f"{port} it was given, so its knobs are sent where it is not listening")
            else:
                problems.append(f"nothing holds channel {channel}'s OSC port {port}/{protocol}: its Carla "
                                "is not listening, so its knobs are not reaching it")
    return problems


# --- the readers ---------------------------------------------------------------

def sockets_on(table: str, port: int, *, listening: bool) -> set[int]:
    """The socket inodes of a /proc/net/{tcp,udp}[6] table bound to local
    `port`, only those in LISTEN (state 0A) when `listening`. Pure."""
    inodes = set()
    for line in table.splitlines()[1:]:
        fields = line.split()
        if len(fields) < 10 or ":" not in fields[1]:
            continue
        try:
            local_port = int(fields[1].rsplit(":", 1)[1], 16)
            inode = int(fields[9])
        except ValueError:
            continue
        if local_port == port and (not listening or fields[3] == "0A") and inode:
            inodes.add(inode)
    return inodes


def socket_holders(protocol: str, port: int, proc: Path = PROC) -> set[int]:
    """The pids holding `port`: over UDP, or listening over TCP."""
    inodes: set[int] = set()
    for suffix in ("", "6"):
        try:
            table = (proc / "net" / f"{protocol}{suffix}").read_text()
        except OSError:
            continue
        inodes |= sockets_on(table, port, listening=protocol == "tcp")
    if not inodes:
        return set()
    wanted = {f"socket:[{inode}]" for inode in inodes}
    pids = set()
    for entry in proc.iterdir():
        if not entry.name.isdigit():
            continue
        try:
            for fd in (entry / "fd").iterdir():
                try:
                    if os.readlink(fd) in wanted:
                        pids.add(int(entry.name))
                        break
                except OSError:
                    continue
        except OSError:
            continue
    return pids


def parent_of(stat: str) -> int | None:
    """The parent pid in a /proc/<pid>/stat line, read after the command's
    closing parenthesis, since a command may hold spaces or one. Pure."""
    try:
        return int(stat[stat.rindex(")") + 2:].split()[1])
    except (ValueError, IndexError):
        return None


def process_tree(pid: int, proc: Path = PROC) -> set[int]:
    """`pid` and every process under it."""
    parents: dict[int, int] = {}
    for entry in proc.iterdir():
        if entry.name.isdigit():
            try:
                parent = parent_of((entry / "stat").read_text())
            except OSError:
                continue
            if parent is not None:
                parents[int(entry.name)] = parent
    tree, grew = {pid}, True
    while grew:
        grew = False
        for child, parent in parents.items():
            if parent in tree and child not in tree:
                tree.add(child)
                grew = True
    return tree


def process_name(pid: int, proc: Path = PROC) -> str:
    try:
        return (proc / str(pid) / "comm").read_text().strip()
    except OSError:
        return ""


def graph_ports() -> set[str]:
    """Every port name in the PipeWire graph, in each of its namings (the
    alias, `pw-link`'s name, a JACK client's name)."""
    from .patchbay import jack_port_names, live_port_names, read_pw_dump

    dump = read_pw_dump()
    names = set(live_port_names(dump))
    for table in (live_port_names(dump), jack_port_names(dump)):
        for listed in table.values():
            names.update(listed)
    return names


# How long the identity check waits for each channel amp's ports to appear
# (#128 part 3's review, L1): with a real Carla, its OSC port opened 30 to
# 80 ms before its NAM-<channel> ports did, so a check at once failed two
# times in five. A bound, not a measurement of how long Carla can take.
PORTS_SETTLE = 5.0
PORTS_EVERY = 0.1


def identity_problems(
    amps: tuple, procs: Mapping[str, subprocess.Popen],
    *, ports: Callable[[], Collection[str]] = graph_ports, settle: float = PORTS_SETTLE,
    every: float = PORTS_EVERY, sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> list[str]:
    """`port_problems` and `osc_problems` for the channel amps `amps` (a
    Launch's `channel_amps`, those running) whose processes are `procs`, by
    child name: what `rig.start_children` warns of. The graph's ports are
    looked at again every `every` seconds, for `settle` at most, until each
    amp's are there: Carla answers OSC before its plugin's ports appear.
    What is still missing then is said. Blocking."""
    deadline = clock() + settle
    while True:
        problems = port_problems(amps, set(ports()))
        if not problems or clock() >= deadline:
            break
        sleep(every)
    problems += osc_problems(amps, {name: proc.pid for name, proc in procs.items()},
                             socket_holders, process_tree, process_name)
    return problems
