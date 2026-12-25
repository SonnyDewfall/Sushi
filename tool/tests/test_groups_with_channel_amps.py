"""A grouped rig (#400) whose channels have amps of their own (#128): the
two merged in one branch, in five places of rigfile.py, with nothing that
compiled the pair. Two channel amps, on iD14 inputs 1 and 2, in two
recording groups; input 1 dry in the first group with its amp.

What a channel amp is today: compiled into `_amps`, its Carla and NAM named
for its channel, an OSC port each; `up` refuses to start one ("does not run
yet", #128), so the amps' wiring is what the compiled config says of it, and
nothing here runs a Carla.
"""

from __future__ import annotations

import copy
import json

import pytest
import yaml
from rig_fixtures import FROZEN_MACHINE, FROZEN_TWO_AMPS

from sushi_rig import amp, rigfile
from sushi_rig.machine import MachineSpec
from sushi_rig.rigfile import compile_rig, emit_compiled, parse_rig
from sushi_rig.take import DRY, PROCESSED
from sushi_rig.transport import rig_stems


def grouped() -> dict:
    """two-amps.yaml with recording groups: in1-amp and in1-dry in `one`,
    in2-amp in `two`."""
    raw = yaml.safe_load(FROZEN_TWO_AMPS.read_text())
    raw["name"] = "two-amps-grouped"
    raw["recording"] = {"groups": ["one", "two"]}
    groups = {"in1-amp": "one", "in1-dry": "one", "in2-amp": "two"}
    for channel in raw["channels"]:
        channel["group"] = groups[channel["name"]]
    return raw


def compiled(raw: dict) -> dict:
    rig = parse_rig(copy.deepcopy(raw))
    return emit_compiled(rig, *compile_rig(rig))


def test_it_compiles_with_both_amps_named_for_their_channels():
    config = compiled(grouped())
    assert "_amp" not in config
    assert [(a["channel"], a["engine"], a["client"], a["osc_port"], a["model"]) for a in config["_amps"]] == [
        ("in1-amp", "Carla-in1-amp", "NAM-in1-amp", 22760, "amp/models/Neve 2.nam"),
        ("in2-amp", "Carla-in2-amp", "NAM-in2-amp", 22770, "amp/models/Neve 1.nam"),
    ]
    assert config["_amps"][0]["parameters"] == {"Input Lvl": 2.0, "Output Lvl": -3.0, "Quality": 1.0}
    assert config["_amps"][1]["parameters"] == dict(amp.DEFAULTS)
    # The same amps as the rig without groups: the groups change no amp.
    assert config["_amps"] == compiled(yaml.safe_load(FROZEN_TWO_AMPS.read_text()))["_amps"]


def test_the_tracks_and_their_outputs_are_the_groups_not_the_channels():
    config = compiled(grouped())
    tracks = {t["name"]: t for t in config["tracks"]}
    assert list(tracks) == ["in1-amp", "in1-dry", "in2-amp", rigfile.TUNER_TRACK, "group_one", "group_two", "master"]
    for name in ("in1-amp", "in1-dry", "in2-amp", rigfile.TUNER_TRACK):
        assert tracks[name]["outputs"] == [], name
    assert [o["engine_bus"] for o in tracks["group_one"]["outputs"]] == [1]
    assert [o["engine_bus"] for o in tracks["group_two"]["outputs"]] == [2]
    assert [o["engine_bus"] for o in tracks["master"]["outputs"]] == [0]


def test_each_channel_hears_its_input_and_sends_to_its_group():
    config = compiled(grouped())
    tracks = {t["name"]: t for t in config["tracks"]}
    first = {n: tracks[n]["inputs"][0]["engine_channel"] for n in ("in1-amp", "in1-dry", "in2-amp")}
    assert first == {"in1-amp": 0, "in1-dry": 1, "in2-amp": 2}
    assert [i["engine_channel"] for i in tracks[rigfile.TUNER_TRACK]["inputs"]] == [7]
    wiring = config["_wiring"]
    assert {n: wiring[n]["source"] for n in ("in1-amp", "in1-dry", "in2-amp", rigfile.TUNER_TRACK)} == {
        "in1-amp": "guitar-in", "in1-dry": "guitar-in", "in2-amp": "vocal-in", rigfile.TUNER_TRACK: "guitar-in"}
    sends = {e["processor"]: e["properties"]["destination_name"]
             for e in config["initial_state"] if "destination_name" in (e.get("properties") or {})}
    assert sends == {
        "in1-amp_send": "group_one_return", "in1-dry_send": "group_one_return",
        "in2-amp_send": "group_two_return",
        "group_one_send": "master_return", "group_two_send": "master_return",
    }


def test_a_take_records_each_input_dry_and_each_group():
    """Input 1's dry tap is named for its role, since two channels hear it;
    input 2's for its one channel, as a grouped rig's mic is."""
    rig = parse_rig(grouped())
    machine = MachineSpec.load(FROZEN_MACHINE)
    stems = rig_stems(rig, machine, emit_compiled(rig, *compile_rig(rig)))
    assert [(s.channel, s.tap, s.port, width) for s, width in stems] == [
        ("guitar-in", DRY, "Audient iD14:capture_AUX0", 1),
        ("in2-amp", DRY, "Audient iD14:capture_AUX1", 1),
        ("group_one", PROCESSED, "sushi:audio_output_2", 2),
        ("group_two", PROCESSED, "sushi:audio_output_4", 2),
        ("master", PROCESSED, "sushi:audio_output_0", 2),
    ]


def test_starting_it_refuses_both_amps_by_name(tmp_path):
    """The one thing a real run would say today: a channel amp does not run
    yet, and the start is refused rather than played dry."""
    config = tmp_path / "config.json"
    config.write_text(json.dumps(compiled(grouped())))
    with pytest.raises(amp.AmpError, match=r"in1-amp, in2-amp.*does not run yet.*--no-amp"):
        amp.prepare(config, tmp_path, tmp_path / "runtime")
