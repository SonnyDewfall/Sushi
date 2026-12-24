"""Recording groups (#400): the spike's prototype compiler pass, and the
offline views it is measured with.

Nothing here is on the shipped path. `rigfile.compile_rig` is called as it
is, and what it emits is rewritten afterwards, so every committed rig still
compiles to the same JSON. `tests/test_groups_spike.py` is what runs this,
against CI's Sushi 1.3.0; `README.md` beside this file says what it found.

Sonny's layout (#400, 24 Dec): Sushi's eight outputs are the master (out
0-1) and three stereo recording groups (out 2-3, 4-5, 6-7). Any channel can
be in any group, or in none. A group's stem is the sum of its channels; a
channel in no group is heard through the master only.

Two ways to build a group, both here:

- **(a) a group track** (`compile_grouped`): a track per group, carrying a
  return and then a send into the master's return. Each channel in the group
  points its send (both of them, when it is panned) at the group's return
  instead of the master's, so its level, pan and mute are the send's, as
  today. The group track's own output is the group's stem.
- **(b) a shared engine bus** (`compile_direct`): no group tracks. Each
  channel in a group has its own output on the group's engine bus, and
  Sushi adds tracks that share an output (`AudioEngine::_copy_audio_from_tracks`).
  The channels still send to the master as today.

`view` cuts a compiled config down to what one engine bus carries, moved to
bus 0, because Sushi's offline frontend has bus 0 alone (`render.py`).
"""

from __future__ import annotations

import contextlib
import copy
from typing import Any, Iterator

from sushi_rig import rigfile

# Sonny's layout: the master and three groups fill Sushi's eight outputs.
MAX_GROUPS = rigfile.MAX_FRONTEND_CHANNELS // 2 - 1
GROUP_PREFIX = "group_"
# Where a group track goes. "proposed" is the spike's answer; the other two
# are the orders it is checked against, each a chunk late somewhere.
ORDERS = ("proposed", "groups_first", "after_master")


def group_track(name: str) -> str:
    return f"{GROUP_PREFIX}{name}"


def group_return(name: str) -> str:
    return f"{GROUP_PREFIX}{name}_return"


def group_send(name: str) -> str:
    # `<track>_send`, the name a channel's send has, so `pin_monitor_path`'s
    # rule (a track's sends last) would hold for it as well.
    return group_track(name) + rigfile.SEND_SUFFIX


def group_bus(index: int) -> int:
    """The engine bus of the `index`th group: out 2-3, 4-5, 6-7."""
    return rigfile.MASTER_BUS + 1 + index


@contextlib.contextmanager
def uncapped() -> Iterator[None]:
    """`compile_rig` with its three-channel limit lifted, and nothing else.

    `check_rig` is called by `parse_rig` and by `compile_rig`, so both are
    run inside this (`parse`, `shipped`).

    The limit is outputs = 2 x (1 + channels) (`check_rig`), which a rig whose
    channels have no stem of their own does not need. Only that one problem
    is dropped, by its text; every other problem `check_rig` finds still
    refuses the rig. The stems it then allocates past bus 3 are removed by
    the callers below. Restored on the way out, so the shipped path is never
    left changed."""
    original = rigfile.check_rig

    def check(rig):
        return [p for p in original(rig) if "outputs — 2 for the master" not in p]

    rigfile.check_rig = check
    try:
        yield
    finally:
        rigfile.check_rig = original


def parse(raw: dict[str, Any]) -> rigfile.Rig:
    """`rigfile.parse_rig`, which checks the rig as `compile_rig` does, with
    the three-channel limit lifted (`uncapped`)."""
    with uncapped():
        return rigfile.parse_rig(raw)


def shipped(rig: rigfile.Rig) -> dict[str, Any]:
    """The config the shipped compiler makes, each channel with its own stem
    (bus 1 + its index), with the three-channel limit lifted (`uncapped`)."""
    with uncapped():
        return rigfile.emit_compiled(rig, *rigfile.compile_rig(rig))


def _channels(config: dict[str, Any]) -> list[dict[str, Any]]:
    return [t for t in config["tracks"]
            if t["name"] != rigfile.MASTER and not rigfile.is_tuner_track(t)]


def flat(rig: rigfile.Rig) -> dict[str, Any]:
    """The same rig with no groups and no stems: every channel heard through
    the master only, the master the one output. What a grouped rig must
    sound like."""
    config = shipped(rig)
    for track in _channels(config):
        track["outputs"] = []
    return config


def _check_groups(rig: rigfile.Rig, groups: dict[str, list[str]]) -> None:
    problems = []
    names = [c.name for c in rig.channels]
    if len(groups) > MAX_GROUPS:
        problems.append(f"{len(groups)} groups, and Sushi's outputs hold the master and {MAX_GROUPS}")
    seen: dict[str, str] = {}
    for group, members in groups.items():
        if not rigfile.NAME_PATTERN.fullmatch(group_track(group)):
            problems.append(f"group {group!r} cannot name a track")
        if group_track(group) in names:
            problems.append(f"group {group!r}'s track would share a channel's name")
        for member in members:
            if member not in names:
                problems.append(f"group {group!r} names {member!r}, which is no channel")
            elif member in seen:
                problems.append(f"channel {member!r} is in group {seen[member]!r} and {group!r}")
            seen.setdefault(member, group)
    if problems:
        raise rigfile.RigFileError(problems)


def _sends_of(config: dict[str, Any], channel: str) -> list[str]:
    """`channel`'s sends, as its track holds them: one, or two when panned."""
    track = next(t for t in config["tracks"] if t["name"] == channel)
    own = rigfile.channel_sends(channel, True)
    return [p["name"] for p in track["plugins"] if p["name"] in own]


def _state(config: dict[str, Any], processor: str) -> dict[str, Any]:
    for entry in config["initial_state"]:
        if entry["processor"] == processor:
            return entry
    entry = {"processor": processor}
    config["initial_state"].append(entry)
    return entry


def compile_grouped(rig: rigfile.Rig, groups: dict[str, list[str]], *,
                    order: str = "proposed") -> dict[str, Any]:
    """Option (a): `rig` with a group track for each of `groups`.

    `groups` is each group's name and its channels, in output order: the
    first on out 2-3. Every channel loses its own stem. A channel in a group
    sends to the group's return; one in none sends to the master's, as today.
    Each group track is a return, then a send at unity into the master's
    return, and its own output, the stem, on its bus.

    `order` places the group tracks: "proposed" after every channel (and the
    tuner) and before the master; "groups_first" before the channels;
    "after_master" after the master.
    """
    if order not in ORDERS:
        raise ValueError(f"order {order!r} is not one of {ORDERS}")
    _check_groups(rig, groups)
    config = flat(rig)
    group_tracks = []
    for index, (group, members) in enumerate(groups.items()):
        group_tracks.append({
            "name": group_track(group),
            "channels": 2,
            "inputs": [],
            "outputs": [{"engine_bus": group_bus(index), "track_bus": 0}],
            "plugins": [
                {"name": group_return(group), "type": "internal", "uid": rigfile.RETURN_UID},
                {"name": group_send(group), "type": "internal", "uid": rigfile.SEND_UID},
            ],
        })
        _state(config, group_send(group))["properties"] = {"destination_name": rigfile.RETURN}
        for member in members:
            for send in _sends_of(config, member):
                _state(config, send).setdefault("properties", {})["destination_name"] = group_return(group)
        config[rigfile.WIRING][group_track(group)] = {"source": None, "sink": None}
    master = next(t for t in config["tracks"] if t["name"] == rigfile.MASTER)
    rest = [t for t in config["tracks"] if t is not master]
    config["tracks"] = {
        "proposed": rest + group_tracks + [master],
        "groups_first": group_tracks + rest + [master],
        "after_master": rest + [master] + group_tracks,
    }[order]
    return config


def compile_direct(rig: rigfile.Rig, groups: dict[str, list[str]]) -> dict[str, Any]:
    """Option (b): no group tracks. Each channel in a group puts its own
    output, its track's output after its chain, on the group's bus; the rest
    have none. Every channel still sends to the master as today."""
    _check_groups(rig, groups)
    config = flat(rig)
    tracks = {t["name"]: t for t in config["tracks"]}
    for index, members in enumerate(groups.values()):
        for member in members:
            tracks[member]["outputs"] = [{"engine_bus": group_bus(index), "track_bus": 0}]
    return config


def view(config: dict[str, Any], bus: int, inputs: dict[str, int], *,
         pre_limiter: bool = False) -> dict[str, Any]:
    """What engine bus `bus` carries in `config`, as a config Sushi's offline
    frontend can render: every track whose output is on `bus` moved to bus
    0, every other track's output taken away, and nothing else changed, so
    every send still runs. `inputs` gives each channel the offline input
    (0, left, or 1, right) that stands in for its socket, as a mono input.

    `pre_limiter`: the master without its limiter (or its chain), so its
    output is what its return gathered, the mix before the limiter."""
    out = copy.deepcopy(config)
    for track in out["tracks"]:
        if track["inputs"]:
            if track["name"] not in inputs:
                raise ValueError(f"track {track['name']!r} has inputs and no offline input given")
            side = inputs[track["name"]]
            track["inputs"] = [{"engine_channel": side, "track_channel": 0},
                               {"engine_channel": side, "track_channel": 1}]
        on_bus = any(o.get("engine_bus") == bus for o in track["outputs"])
        track["outputs"] = [{"engine_bus": 0, "track_bus": 0}] if on_bus else []
        if pre_limiter and track["name"] == rigfile.MASTER:
            track["plugins"] = [p for p in track["plugins"] if p["name"] == rigfile.RETURN]
    if pre_limiter:
        kept = {p["name"] for t in out["tracks"] for p in t["plugins"]} | {t["name"] for t in out["tracks"]}
        out["initial_state"] = [e for e in out["initial_state"] if e["processor"] in kept]
    if not any(t["outputs"] for t in out["tracks"]):
        raise ValueError(f"nothing in this config is on engine bus {bus}")
    return out


def send_gains(config: dict[str, Any], channel: str) -> tuple[float, float]:
    """The linear gains `channel`'s send(s) apply to its left and right, as
    Sushi turns the config's normalised gain into one: -120 to +24 dB,
    then dB to linear (`send_plugin.cpp`, `dBToLinPreProcessor`). A send
    with no gain written is at its default, 0 dB."""
    def linear(send: str) -> float:
        entry = next((e for e in config["initial_state"] if e["processor"] == send), {})
        normalised = (entry.get("parameters") or {}).get("gain")
        if normalised is None:
            return 1.0
        low, high = rigfile.LEVEL_RANGE
        return 10 ** ((low + normalised * (high - low)) / 20)

    sends = _sends_of(config, channel)
    left = linear(sends[0])
    return left, (linear(sends[1]) if len(sends) > 1 else left)


def destinations(config: dict[str, Any]) -> dict[str, str]:
    """Each send's destination, by the send's name."""
    return {e["processor"]: e["properties"]["destination_name"]
            for e in config["initial_state"] if "destination_name" in (e.get("properties") or {})}
