"""A channel put in or taken out of the running rig (#400): its links in the
patchbay.

Sushi's side of a live channel is live.py's (`add_live_track`,
`remove_live_track`) and the plan is `rigfile.diff`'s (`add_tracks`,
`remove_tracks`). What neither can do is wire the channel's input: Sushi's
JACK ports are all there from the start, eight in and eight out, and the
machine's port for a role reaches one only through a link in the graph,
which `up` has qpwgraph make from the patchbay it generates (`rig.prepare_rig`,
`patchbay.patchbay_for`). A channel added live gets the same links that
patchbay would give it, made with `pw-link` as the amp's dry links are
(`amp_live.link_dry`); a channel taken out has every link into its Sushi
inputs taken away, so an input a later channel reuses carries nothing of the
old one. Its outputs are linked by nothing: a stem is linked only while a take
records it, and a synth channel has no input to link.

The links are planned from the compiled track alone (`input_links`): its
engine inputs and the role `_wiring` names for it, through `patchbay_for`
against the machine file the run was compiled with, so a channel added live
is wired exactly as the next start wires it.

Made before Sushi connects the input to the track and taken away after Sushi
has let it go, so neither is heard: a Sushi input no track reads is silent.

NOT RUN ON THE RIG. No PipeWire here: `Links.at` is `pw-dump`, `pw-link` and
`pw-link -d` as amp_live.py runs them, shown against stand-ins only
(tests/test_agent_channel_add.py, tests/test_live_channels.py). What is unverified: that qpwgraph, which
holds the run's patchbay with `-n` (it leaves a link its file does not name
alone, as the amp's dry links rely on), does not put back a link taken away
here that its file does name.
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from types import SimpleNamespace
from typing import Any, Callable


def input_links(track: dict[str, Any], source: str | None, machine: Any, dump: str | None) -> list[Any]:
    """The patchbay's links into compiled track `track`'s Sushi inputs, each
    a `patchbay.Link` by alias, as `up` would wire them on `machine` (a
    `MachineSpec`) for a track fed from role `source`: `patchbay_for` over
    the track alone. `dump` is the live graph's pw-dump text, None the
    offline form (`patchbay_for`). `[]` for a track with no inputs or no
    role (a synth channel). Raises `PatchbayError` as `patchbay_for` does."""
    from .patchbay import parse_patchbay, patchbay_for

    if not source or not track.get("inputs"):
        return []
    alone = SimpleNamespace(tracks=[SimpleNamespace(name=track.get("name"), source=source, sink=None,
                                                    inputs=list(track["inputs"]), outputs=[])])
    xml, _ = patchbay_for(alone, machine, dump, rig_name=str(track.get("name")))
    return parse_patchbay(xml)


@dataclass(frozen=True)
class Links:
    """The graph, as a live channel needs it. Each call blocks.

    - `link(track, source, machine)`: the links `input_links` plans for the
      track, made; `{"links": [(source, sink), ...], "problems": [...]}`, by
      the names `pw-link -l` lists, a link already there counting as made.
    - `unlink(track, source, machine)`: every link into the track's Sushi
      inputs taken away, whatever feeds it; what could not be, `[]` when
      all went. The inputs are the track's own (`sushi_inputs`), so a
      role's device unplugged since does not keep its links.
    - `check(track, source, machine)`: what `link` would not find in the
      graph, nothing made: `[]` when every port the links need is there.
      Asked before the add is planned (`Agent._would_restart`), so a
      device unplugged is a restart asked first, not a step that fails.
      None (a stand-in's default): nothing is asked first.

    `machine` is the machine file's path, as the run's state file names it.
    A stand-in replaces them in the tests."""

    link: Callable[[dict[str, Any], str | None, Any], dict[str, Any]]
    unlink: Callable[[dict[str, Any], str | None, Any], list[str]]
    check: Callable[[dict[str, Any], str | None, Any], list[str]] | None = None

    @classmethod
    def at(cls) -> "Links":
        return cls(link=link_track, unlink=unlink_track, check=check_track)


def _planned(track: dict[str, Any], source: str | None, machine_file: Any) -> tuple[list[Any], dict[str, list[str]]]:
    from .machine import MachineSpec
    from .patchbay import live_port_names, read_pw_dump

    dump = read_pw_dump()
    return input_links(track, source, MachineSpec.load(machine_file), dump), live_port_names(dump)


def sushi_inputs(track: dict[str, Any]) -> list[str]:
    """The Sushi ports compiled track `track` reads, by alias
    (`sushi:audio_input_<n>`, `patchbay.sushi_ports`), from its `inputs`
    alone: no machine file and no graph, so they are known whatever is
    plugged in. `[]` for a track with none (a synth channel)."""
    from .patchbay import SUSHI_NODE, sushi_ports, track_route

    if not track.get("inputs"):
        return []
    route, _ = track_route(SimpleNamespace(name=track.get("name"), inputs=list(track["inputs"])), "inputs")
    return list(sushi_ports(SUSHI_NODE, "input", route))


def check_track(track: dict[str, Any], source: str | None, machine_file: Any) -> list[str]:
    """`Links.check` on the live graph: each link `input_links` plans whose
    ends are not both in it, said as `link_track` would say it; the graph
    planned against refusing (`PatchbayError`: a port of the role that is
    not there) is said in its words. Nothing is linked."""
    from .patchbay import PatchbayError

    try:
        wanted, names = _planned(track, source, machine_file)
    except PatchbayError as exc:
        return [f"{track.get('name')}'s input ({source}) cannot be wired: {problem}" for problem in exc.problems]
    return [f"not linked: {want.out_port} -> {want.in_port}: "
            + (f"{want.out_port} is not in the graph" if not names.get(want.out_port)
               else f"{want.in_port} is not in the graph")
            for want in wanted if not names.get(want.out_port) or not names.get(want.in_port)]


def link_track(track: dict[str, Any], source: str | None, machine_file: Any) -> dict[str, Any]:
    """`Links.link` on the live graph: `pw-link` each planned link, by the
    first of each end's live names that takes it."""
    from .qpwgraph import PATCHBAY_TIMEOUT

    wanted, names = _planned(track, source, machine_file)
    made: list[tuple[str, str]] = []
    problems: list[str] = []
    for want in wanted:
        sources, sinks = names.get(want.out_port) or [], names.get(want.in_port) or []
        why = (f"{want.out_port} is not in the graph" if not sources
               else f"{want.in_port} is not in the graph" if not sinks else "")
        done = False
        for out in sources:
            for into in sinks:
                try:
                    result = subprocess.run(["pw-link", out, into], capture_output=True, text=True,
                                            check=False, timeout=PATCHBAY_TIMEOUT)
                except (OSError, subprocess.TimeoutExpired) as exc:
                    why = f"pw-link {out} {into}: {exc}"
                    continue
                if result.returncode == 0 or "exists" in result.stderr.lower():
                    made.append((out, into))
                    done = True
                    break
                why = f"pw-link {out} {into}: {result.stderr.strip() or f'exit {result.returncode}'}"
            if done:
                break
        if not done:
            problems.append(f"not linked: {want.out_port} -> {want.in_port}: {why}")
    return {"links": made, "problems": problems}


def unlink_track(track: dict[str, Any], source: str | None, machine_file: Any) -> list[str]:
    """`Links.unlink` on the live graph: `pw-link -d` every link `pw-link -l`
    lists into the track's Sushi inputs (`sushi_inputs`, from its `inputs`
    alone, #428's review: planned from the role, a removal with the role's
    device unplugged found no links to take away, and left them). The graph
    is read only for the names `pw-link` lists those inputs under. `source`
    and `machine_file` are `Links`' shape, not used."""
    from .patchbay import live_port_names, read_pw_dump
    from .qpwgraph import PATCHBAY_TIMEOUT, GraphUnreadable, listed_links

    aliases = sushi_inputs(track)
    if not aliases:
        return []
    names = live_port_names(read_pw_dump())
    inputs = {name for alias in aliases for name in (names.get(alias) or [alias])}
    result = subprocess.run(["pw-link", "-l"], capture_output=True, text=True, check=False,
                            timeout=PATCHBAY_TIMEOUT)
    if result.returncode != 0:
        raise GraphUnreadable(f"pw-link -l exited {result.returncode}: {result.stderr.strip() or 'no output'}")
    left = []
    for out, into in sorted(listed_links(result.stdout)):
        if into not in inputs:
            continue
        try:
            gone = subprocess.run(["pw-link", "-d", out, into], capture_output=True, text=True, check=False,
                                  timeout=PATCHBAY_TIMEOUT)
        except (OSError, subprocess.TimeoutExpired) as exc:
            left.append(f"{out} -> {into}: {exc}")
            continue
        said = gone.stderr.lower()
        if gone.returncode != 0 and not ("no such" in said or "not found" in said or "not exist" in said):
            left.append(f"{out} -> {into}: {gone.stderr.strip() or f'exit {gone.returncode}'}")
    return left
