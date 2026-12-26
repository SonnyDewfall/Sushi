"""Recording groups (#400): a rig that records by group, not by channel.

ADR-0002's option B, built as the spike found (tool/spikes/groups/README.md
on the spike's branch): each group is a track of the compiler's, its return
and then a unity send into the master's return, on out 2-3, 4-5 or 6-7,
placed after every channel and before the master. A rig without
`recording:` compiles exactly as it always has.

The fast tests are the schema, the compiled layout, the take planner and a
take. The slow ones render the compiled rig on CI's Sushi 1.3.0
(rig-container.yml): what the master hears does not change, a group's stem
is its channels as the master hears them, an impulse reaches a group's stem
on the sample it went in, and an empty group's stem is silence.
"""

from __future__ import annotations

import copy
import json
import tempfile
import textwrap
import warnings
from datetime import datetime, timezone
from pathlib import Path

import pytest
import yaml
from rig_fixtures import FROZEN

np = pytest.importorskip("numpy")

from sushi_rig import rigfile, signals  # noqa: E402
from sushi_rig import take as take_module  # noqa: E402
from sushi_rig.machine import MachineSpec  # noqa: E402
from sushi_rig.paths import checkout_root  # noqa: E402
from sushi_rig.render import Stimulus, offline_problem, render_offline  # noqa: E402
from sushi_rig.rigfile import RigFileError, compile_rig, emit_compiled, parse_rig  # noqa: E402
from sushi_rig.take import DRY, PROCESSED, Stem  # noqa: E402
from sushi_rig.transport import PlanError, rig_stems  # noqa: E402

ROOT = checkout_root()


def chain(*plugins: tuple[str, str]) -> list[dict]:
    return [{"name": name, "uri": uri} for name, uri in plugins]


MDA = "http://drobilla.net/plugins/mda/"
EQ = "http://distrho.sf.net/plugins/3BandEQ"

# Sonny's layout (#400): iD14 input 1 through an amp and dry, input 2 the
# same, and a USB microphone. Group a is input 1, both ways, one of them
# panned; group b input 2's amp; group c the mic; input 2's dry channel in
# no group, heard through the master only. Each "nam" channel has an mda
# amp in the neural amp's place, which runs outside Sushi and is not in CI's
# image: what is measured is the routing.
RIG = {
    "kind": "rig", "schema_version": 1, "name": "grouped",
    "recording": {"groups": ["a", "b", "c"]},
    "channels": [
        {"name": "in1_nam", "input": "in-1", "width": "mono", "level": -12.0, "group": "a",
         "chain": chain(("in1_amp", MDA + "Overdrive"), ("in1_eq", EQ))},
        {"name": "in1_dry", "input": "in-1", "width": "mono", "level": -9.0, "pan": -40, "group": "a",
         "chain": []},
        {"name": "in2_nam", "input": "in-2", "width": "mono", "level": -12.0, "pan": 30, "group": "b",
         "chain": chain(("in2_amp", MDA + "Overdrive"), ("in2_delay", MDA + "Delay"))},
        {"name": "in2_dry", "input": "in-2", "width": "mono", "level": -6.0, "chain": chain(("in2_eq", EQ))},
        {"name": "mic", "input": "mic-in", "width": "mono", "level": -6.0, "group": "c",
         "chain": chain(("mic_dynamics", MDA + "Dynamics"), ("mic_deess", MDA + "DeEss"))},
    ],
    "master": {"output": "monitor-out", "chain": []},
}
CHANNELS = [c["name"] for c in RIG["channels"]]

MACHINE = textwrap.dedent("""\
    schema_version: 1
    roles:
      in-1:
        ports: ["iface:capture_AUX0"]
        mono_to_stereo: true
      in-2:
        ports: ["iface:capture_AUX1"]
        mono_to_stereo: true
      mic-in:
        ports: ["usbmic:capture_MONO"]
        mono_to_stereo: true
      monitor-out: ["iface:playback_FL", "iface:playback_FR"]
    """)


def rig_of(raw: dict, **changes) -> rigfile.Rig:
    raw = copy.deepcopy(raw)
    raw.update(changes)
    return parse_rig(raw)


def compiled(raw: dict) -> dict:
    rig = parse_rig(copy.deepcopy(raw))
    return emit_compiled(rig, *compile_rig(rig))


def destinations(config: dict) -> dict[str, str]:
    return {e["processor"]: e["properties"]["destination_name"]
            for e in config["initial_state"] if "destination_name" in (e.get("properties") or {})}


def with_group(raw: dict, channel: str, group) -> dict:
    raw = copy.deepcopy(raw)
    for entry in raw["channels"]:
        if entry["name"] == channel:
            if group is None:
                entry.pop("group", None)
            else:
                entry["group"] = group
    return raw


def refused(raw: dict) -> list[str]:
    with pytest.raises(RigFileError) as caught:
        parse_rig(raw)
    return caught.value.problems


# --------------------------------------------------------------------------- #
# The schema
# --------------------------------------------------------------------------- #

def test_a_rig_names_its_groups_and_each_channel_one_or_none():
    rig = parse_rig(copy.deepcopy(RIG))
    assert rig.recording == rigfile.Recording(("a", "b", "c"))
    assert {c.name: c.group for c in rig.channels} == {
        "in1_nam": "a", "in1_dry": "a", "in2_nam": "b", "in2_dry": None, "mic": "c",
    }


def test_a_rig_without_recording_has_none_and_its_channels_no_group():
    for path in sorted(FROZEN.glob("*.yaml")):
        rig = rigfile.load_rig(path)
        assert rig.recording is None, path.name
        assert all(c.group is None for c in rig.channels), path.name


def test_five_channels_compile_with_groups_where_without_them_three_is_the_most():
    """Without groups each channel's stem takes two outputs, so three is the
    most; with them the outputs are the master's and the groups', and the
    channels are held by the inputs alone."""
    parse_rig(copy.deepcopy(RIG))
    without = copy.deepcopy(RIG)
    del without["recording"]
    for entry in without["channels"]:
        entry.pop("group", None)
    assert any("at most 3 channels" in p for p in refused(without))


def test_the_inputs_still_hold_a_grouped_rig_to_eight():
    raw = copy.deepcopy(RIG)
    raw["channels"] = [{"name": f"ch{i}", "input": "in-1", "width": "mono", "chain": []} for i in range(9)]
    problems = refused(raw)
    assert any("the channels need 9 inputs" in p for p in problems), problems
    assert not any("outputs" in p for p in problems), problems


@pytest.mark.parametrize("groups, said", [
    (["a", "b", "c", "d"], "4 groups, and Sushi has 8 outputs: 2 for the master and 2 for each group, "
                           "so a rig has at most 3"),
    (["a", "a"], "recording: group 'a' appears twice"),
    (["A"], "recording: group 'A' must be a name"),
    (["-a"], "recording: group '-a' must be a name that matches"),
    (["_a"], "recording: group '_a' must be a name that matches"),
    (["a" * 52], f"recording: group {'a' * 52!r} is too long: its return is 'group_{'a' * 52}_return', 65 "
                 "characters, and a name has at most 64, so a group's name has at most 51"),
    ([3], "recording: group 3 must be a name"),
    ("a", "recording: groups must be a list of names"),
])
def test_a_rig_names_at_most_three_groups_each_once_by_a_name(groups, said):
    raw = copy.deepcopy(RIG)
    raw["recording"] = {"groups": groups}
    for entry in raw["channels"]:
        entry.pop("group", None)
    problems = refused(raw)
    assert any(said in p for p in problems), problems


def test_the_longest_group_name_makes_names_that_all_hold_the_pattern():
    """#416's review (L3): the group's name is checked itself, and its
    longest derived name, its return, is held to the same 64."""
    from sushi_rig.save import NAME_PATTERN

    group = "a" * 51
    raw = copy.deepcopy(RIG)
    raw["recording"] = {"groups": [group]}
    for entry in raw["channels"]:
        entry.pop("group", None)
    raw["channels"][0]["group"] = group
    config = compiled(raw)
    names = [t["name"] for t in config["tracks"]] + [p["name"] for t in config["tracks"] for p in t["plugins"]]
    assert rigfile.group_return(group) in names and len(rigfile.group_return(group)) == 64
    assert all(NAME_PATTERN.fullmatch(n) for n in names), [n for n in names if not NAME_PATTERN.fullmatch(n)]


def test_a_grouped_rig_is_held_to_sushis_32_tracks_with_the_arithmetic():
    """#416's review (L1): a grouped rig has no channel outputs to count,
    so its tracks are counted: channels, the tuner, the groups, the master.
    Sushi 1.3.0 fails to load a config of 33 (`MAX_TRACKS`)."""
    from sushi_rig.patchbay import GUITAR_ROLE

    def synths(n: int, tuner: bool) -> dict:
        # Synth channels, as the reviewer's 40: a channel of MIDI takes no
        # input, so only the tracks hold such a rig.
        channels = [{"name": f"s{i}", "input": "midi", "device": f"keys{i // 16}", "midi_channels": [i % 16],
                     "group": "a", "chain": chain((f"s{i}_synth", MDA + "JX10"))} for i in range(n)]
        if tuner:
            channels[0] = {"name": "gtr", "input": GUITAR_ROLE, "width": "mono", "group": "a", "chain": []}
        return {"kind": "rig", "schema_version": 1, "name": "many", "recording": {"groups": ["a", "b", "c"]},
                "channels": channels, "master": {"output": "monitor-out", "chain": []}}

    assert rigfile.MAX_TRACKS == 32
    rig = parse_rig(synths(27, tuner=True))
    assert rigfile.track_count(rig) == {"channels": 27, "tuner": 1, "groups": 3, "master": 1}
    assert len(emit_compiled(rig, *compile_rig(rig))["tracks"]) == 32
    problems = refused(synths(28, tuner=True))
    assert ("the rig needs 33 tracks (28 channels + 1 for the tuner + 3 recording groups + 1 master) and "
            "Sushi holds 32: with this tuner and these groups, a rig has at most 27 channels") in problems, problems
    parse_rig(synths(28, tuner=False))
    problems = refused(synths(40, tuner=False))
    assert any(p.startswith("the rig needs 44 tracks (40 channels + 0 for the tuner + 3 recording groups")
               for p in problems), problems


def test_recording_is_a_mapping_of_groups_alone():
    assert any("recording must be a mapping" in p for p in refused({**RIG, "recording": ["a"]}))
    problems = refused({**RIG, "recording": {"groups": ["a", "b", "c"], "live": True}})
    assert any("recording" in p and "live" in p for p in problems), problems


def test_a_channel_names_a_group_the_rig_has():
    problems = refused(with_group(RIG, "in2_dry", "d"))
    assert any("channel 'in2_dry': group 'd' is not one of the rig's recording groups (a, b, c)" in p
               for p in problems), problems
    problems = refused(with_group(RIG, "in2_dry", ["a"]))
    assert any("channel 'in2_dry': group must name one" in p for p in problems), problems


def test_a_group_without_recording_is_refused():
    raw = {k: v for k, v in copy.deepcopy(RIG).items() if k != "recording"}
    raw["channels"] = raw["channels"][:2]
    problems = refused(raw)
    assert any("channel 'in1_nam': group 'a' needs the rig's recording: groups" in p for p in problems), problems


@pytest.mark.parametrize("name", ["group_a", "group_b_return", "group_c_send"])
def test_the_groups_names_are_the_compilers(name):
    raw = copy.deepcopy(RIG)
    raw["channels"][3]["name"] = name
    problems = refused(raw)
    assert any(f"channel {name!r}: a name the compiler gives" in p for p in problems), problems
    raw = copy.deepcopy(RIG)
    raw["channels"][3]["chain"] = chain((name, EQ))
    problems = refused(raw)
    assert any(f"plugin {name!r} has a name the compiler gives" in p for p in problems), problems


def test_a_name_like_a_groups_is_a_channels_in_a_rig_without_that_group():
    """`group_x` is the compiler's only where the rig has a group x: a rig
    with no recording may still call a channel `group_a`."""
    raw = {"kind": "rig", "schema_version": 1, "name": "plain",
           "channels": [{"name": "group_a", "input": "in-1", "width": "mono"}],
           "master": {"output": "monitor-out"}}
    assert parse_rig(raw).channels[0].name == "group_a"


# --------------------------------------------------------------------------- #
# The compiler
# --------------------------------------------------------------------------- #

def test_the_group_tracks_come_after_the_channels_and_before_the_master():
    config = compiled(RIG)
    assert [t["name"] for t in config["tracks"]] == CHANNELS + ["group_a", "group_b", "group_c", "master"]
    outputs = {t["name"]: t["outputs"] for t in config["tracks"]}
    assert all(outputs[c] == [] for c in CHANNELS), "no channel keeps a stem of its own"
    assert [outputs[t] for t in ("master", "group_a", "group_b", "group_c")] == [
        [{"engine_bus": bus, "track_bus": 0}] for bus in (0, 1, 2, 3)
    ], "the master on out 0-1, the groups on 2-3, 4-5 and 6-7"
    for group in "abc":
        track = next(t for t in config["tracks"] if t["name"] == f"group_{group}")
        assert track["inputs"] == []
        assert [p["name"] for p in track["plugins"]] == [f"group_{group}_return", f"group_{group}_send"]
        assert [p["uid"] for p in track["plugins"]] == [rigfile.RETURN_UID, rigfile.SEND_UID]
        assert rigfile.is_group_track(track)


def test_each_channel_sends_to_its_groups_return_and_each_group_to_the_masters():
    assert destinations(compiled(RIG)) == {
        "in1_nam_send": "group_a_return", "in1_dry_send": "group_a_return", "in1_dry_send_r": "group_a_return",
        "in2_nam_send": "group_b_return", "in2_nam_send_r": "group_b_return",
        "in2_dry_send": "master_return", "mic_send": "group_c_return",
        "group_a_send": "master_return", "group_b_send": "master_return", "group_c_send": "master_return",
    }


def test_a_rig_with_groups_and_an_amp_on_each_input_keeps_both():
    """#428's re-review, Low B: #416's groups and #417's channel amps in one
    rig, Sonny's layout with an amp of its own on each input's "nam"
    channel and `amp: none` on input 1's dry one. The merge kept both
    fields: the sends go to the groups as before, and the amps are the two
    channels', in channel order, the dry one without."""
    raw = copy.deepcopy(RIG)
    amps = {"in1_nam": "amp/models/One.nam", "in2_nam": "amp/models/Two.nam"}
    for entry in raw["channels"]:
        if entry["name"] in amps:
            entry["amp"] = {"model": amps[entry["name"]]}
        elif entry["name"] == "in1_dry":
            entry["amp"] = "none"
    rig = parse_rig(copy.deepcopy(raw))
    assert {c.name: (c.group, c.amp and c.amp["model"], c.no_amp) for c in rig.channels} == {
        "in1_nam": ("a", "amp/models/One.nam", False), "in1_dry": ("a", None, True),
        "in2_nam": ("b", "amp/models/Two.nam", False), "in2_dry": (None, None, False),
        "mic": ("c", None, False),
    }
    config = compiled(raw)
    assert destinations(config) == {
        "in1_nam_send": "group_a_return", "in1_dry_send": "group_a_return", "in1_dry_send_r": "group_a_return",
        "in2_nam_send": "group_b_return", "in2_nam_send_r": "group_b_return",
        "in2_dry_send": "master_return", "mic_send": "group_c_return",
        "group_a_send": "master_return", "group_b_send": "master_return", "group_c_send": "master_return",
    }
    assert [(a["channel"], a["model"]) for a in config["_amps"]] == [
        ("in1_nam", "amp/models/One.nam"), ("in2_nam", "amp/models/Two.nam")]
    assert "_amp" not in config and "_amp_dry" not in config


def test_a_groups_send_is_at_unity_so_its_stem_is_what_the_master_hears():
    state = {e["processor"]: e for e in compiled(RIG)["initial_state"]}
    for group in "abc":
        entry = state[f"group_{group}_send"]
        assert entry == {"processor": f"group_{group}_send", "properties": {"destination_name": "master_return"}}


def test_an_empty_group_keeps_its_track_so_the_outputs_do_not_move():
    """Moving the mic out of group c leaves c empty: its track and its
    output stay, and every other track's output is where it was."""
    full, emptied = compiled(RIG), compiled(with_group(RIG, "mic", None))
    assert [t["name"] for t in emptied["tracks"]] == [t["name"] for t in full["tracks"]]
    assert {t["name"]: t["outputs"] for t in emptied["tracks"]} == {t["name"]: t["outputs"] for t in full["tracks"]}
    assert destinations(emptied)["mic_send"] == "master_return"


def test_the_tuner_is_in_no_group():
    raw = copy.deepcopy(RIG)
    raw["channels"][0]["input"] = raw["channels"][1]["input"] = "guitar-in"
    config = compiled(raw)
    names = [t["name"] for t in config["tracks"]]
    assert names == CHANNELS + [rigfile.TUNER_TRACK, "group_a", "group_b", "group_c", "master"]
    tuner = next(t for t in config["tracks"] if t["name"] == rigfile.TUNER_TRACK)
    assert tuner["outputs"] == [] and rigfile.is_tuner_track(tuner)
    assert not any(p.get("uid") == rigfile.SEND_UID for p in tuner["plugins"])


def test_a_grouped_rig_wires_like_any_other():
    """The patchbay links the inputs and the master, and nothing of a group:
    a group's stem is on Sushi's own output port, as a channel's was."""
    from sushi_rig.patchbay import routes_from_rig

    rig = parse_rig(copy.deepcopy(RIG))
    spec, _ = compile_rig(rig, routing_only=True)
    sources, sinks = routes_from_rig(spec)
    assert set(sources) == {"in-1", "in-2", "mic-in"}
    assert set(sinks) == {"monitor-out"}


def test_the_frozen_rigs_compile_as_they_did():
    """Nothing about groups reaches a rig that does not name them: every
    track keeps its stem and every send goes to the master's return."""
    for path in sorted(FROZEN.glob("*.yaml")):
        config = compiled(yaml.safe_load(path.read_text()))
        assert not any(rigfile.is_group_track(t) for t in config["tracks"]), path.name
        assert set(destinations(config).values()) == {"master_return"}, path.name
        channels = [t for t in config["tracks"] if t["name"] != "master" and not rigfile.is_tuner_track(t)]
        assert [t["outputs"] for t in channels] == [
            [{"engine_bus": 1 + i, "track_bus": 0}] for i in range(len(channels))
        ], path.name


def test_what_the_monitors_hear_is_rendered_per_channel_through_its_group():
    views = dict(rigfile.heard(compiled(RIG)))
    assert sorted(views) == sorted(f"grouped.{c}" for c in CHANNELS)
    a = views["grouped.in1_nam"]
    assert [t["name"] for t in a["tracks"]] == ["in1_nam", "group_a", "master"]
    assert [t["name"] for t in a["tracks"] if t["outputs"]] == ["master"]
    assert [t["name"] for t in views["grouped.in2_dry"]["tracks"]] == ["in2_dry", "master"]


def test_a_save_folds_no_group_into_a_channel():
    """SAVE reads a live capture: the group tracks are the compiler's, so
    the file written is the file read, groups and all."""
    raw = copy.deepcopy(RIG)
    config = compiled(raw)
    captured = {"tracks": {t["name"]: {p["name"]: {"bypassed": False} for p in t["plugins"]}
                           for t in config["tracks"]}}
    folded = rigfile.fold_state(copy.deepcopy(raw), captured)
    assert folded["recording"] == raw["recording"]
    assert [c.get("group") for c in folded["channels"]] == [c.get("group") for c in raw["channels"]]
    assert [c["name"] for c in folded["channels"]] == CHANNELS
    parse_rig(folded)


def test_the_agent_takes_no_group_track_for_a_channel():
    """A running rig read as its chains: a group's track is the compiler's,
    as the master's and the tuner's are. No plugin goes on it, it is no
    channel to set, and its return and send are protected as a channel's
    send is."""
    from sushi_rig.agent import Agent, AddRequest, AgentError, Conflict, check_add
    from sushi_rig.live import protected_processor

    reading = {"chains": {"in1_dry": ["in1_dry_send"], "group_a": ["group_a_return", "group_a_send"],
                          "master": ["master_return", "master_limiter"]},
               "ids": {}, "uids": {"group_a_return": rigfile.RETURN_UID, "group_a_send": rigfile.SEND_UID}}
    with pytest.raises(Conflict, match="'group_a' is a recording group's track"):
        check_add(reading, AddRequest(track="group_a", uri=MDA + "Delay", name="echo", after=None, named=True))
    with pytest.raises(AgentError, match=r"no channel 'group_a': it has \['in1_dry'\]"):
        Agent._channel_of(reading, "group_a")
    assert Agent._channel_of(reading, "in1_dry") == ["in1_dry_send"]
    assert protected_processor("group_a", "group_a_return", rigfile.RETURN_UID) == "'group_a_return' is a return"
    assert protected_processor("group_a", "group_a_send", rigfile.SEND_UID)
    uids = reading["uids"]
    assert not rigfile.is_group_chain("group_a", ["group_a_return", "echo", "group_a_send"], uids)
    # The reviewer's channel called group_a, its plugin an LV2 called
    # group_a_return: a plugin goes on it, and it is a channel to set.
    lookalike = {**reading, "uids": {"group_a_return": None, "group_a_send": rigfile.SEND_UID},
                 "ids": {"group_a": 1, "group_a_return": 2, "group_a_send": 3}}
    added = check_add(lookalike, AddRequest(track="group_a", uri=MDA + "Delay", name="echo", after=None, named=True))
    assert added.expected == ["group_a_return", "echo", "group_a_send"]
    assert Agent._channel_of(lookalike, "group_a") == ["group_a_return", "group_a_send"]


def test_a_group_track_is_told_by_sushis_uids_and_in_order():
    """#416's re-review: by name alone, a channel `group_a` with a plugin of
    its own called `group_a_return` reads as a group's track. Sushi's uids
    tell them apart; and the order is the compiler's, return then send."""
    real = {"group_a_return": rigfile.RETURN_UID, "group_a_send": rigfile.SEND_UID}
    named = {"group_a_return": None, "group_a_send": rigfile.SEND_UID}  # an LV2 plugin has no uid
    chain = ["group_a_return", "group_a_send"]
    assert rigfile.is_group_chain("group_a", chain, real)
    assert not rigfile.is_group_chain("group_a", chain, named)
    assert not rigfile.is_group_chain("group_a", chain, None), "without the uids, no track is a group's"
    assert not rigfile.is_group_chain("group_a", chain, {"group_a_return": rigfile.SEND_UID,
                                                         "group_a_send": rigfile.RETURN_UID})
    backwards = ["group_a_send", "group_a_return"]
    assert not rigfile.is_group_chain("group_a", backwards, real)
    assert rigfile.is_group_chain("group_a", backwards, real, ordered=False)
    assert not rigfile.is_group_chain("group_a", ["group_a_return"], real, ordered=False)
    assert rigfile.group_shaped("group_a", chain) and not rigfile.group_shaped("group_a", backwards)


def named_like_a_group() -> dict:
    """The reviewer's rig: no group a, and a channel called `group_a` whose
    one plugin is called `group_a_return` (mda Limiter)."""
    return {"kind": "rig", "schema_version": 1, "name": "lookalike",
            "channels": [{"name": "group_a", "input": "in-1", "width": "mono",
                          "chain": chain(("group_a_return", MDA + "Limiter"))},
                         {"name": "pad", "input": "midi", "device": "keys", "midi_channels": [0],
                          "chain": chain(("group_b_return", MDA + "JX10"))}],
            "master": {"output": "monitor-out", "chain": []}}


def test_a_channel_named_like_a_group_compiles_as_a_channel_and_is_not_taken_for_one():
    """#416's re-review (L-a): the compiled channel has the group's chain by
    name, `group_a_return` then `group_a_send`, and inputs; a synth channel
    called so has none. Neither is a group's track: their plugins are not
    Sushi's return."""
    raw = named_like_a_group()
    raw["channels"][1]["name"] = "group_b"
    config = compiled(raw)
    tracks = {t["name"]: t for t in config["tracks"]}
    assert [p["name"] for p in tracks["group_a"]["plugins"]] == ["group_a_return", "group_a_send"]
    assert tracks["group_a"]["inputs"] and not tracks["group_b"]["inputs"]
    assert [p["name"] for p in tracks["group_b"]["plugins"]] == ["group_b_return", "group_b_send"]
    assert not rigfile.is_group_track(tracks["group_a"]) and not rigfile.is_group_track(tracks["group_b"])
    real = {t["name"]: t for t in compiled(RIG)["tracks"]}["group_a"]
    assert rigfile.is_group_track(real)
    assert not rigfile.is_group_track({**real, "inputs": [{"engine_channel": 0, "track_channel": 0}]})


def test_get_live_shows_no_group_track_as_a_channel():
    """#416's review (M1): a group's track has a send, so the mix read it as
    a channel and the desk drew it a strip whose fader POST /live/level
    refuses. `mixes` skips it, and GET /live leaves it out as the tuner's."""
    from sushi_rig.agent import mixes

    tracks = {"in1_dry": ["in1_dry_send"], "tuner": ["guitar_tuner"],
              "group_a": ["group_a_return", "group_a_send"], "master": ["master_return", "master_limiter"]}
    processors = {"in1_dry_send": {"parameters": {"gain": 0.5}, "bypassed": False},
                  "group_a_return": {"parameters": {}}, "group_a_send": {"parameters": {"gain": 0.8125}},
                  "master_return": {"parameters": {}}, "master_limiter": {"parameters": {}}}
    uids = {"group_a_return": rigfile.RETURN_UID, "group_a_send": rigfile.SEND_UID}
    assert list(mixes(tracks, processors, uids)) == ["in1_dry"]
    reading = rigfile.without_groups({"ok": True, "tracks": tracks, "processors": processors,
                                      "parameter_info": {name: {} for name in processors},
                                      "mix": mixes(tracks, processors, uids)}, uids)
    assert list(reading["tracks"]) == ["in1_dry", "tuner", "master"]
    assert "group_a_return" not in reading["processors"] and "group_a_send" not in reading["parameter_info"]
    assert list(reading["mix"]) == ["in1_dry"]
    # A track only named like one, with a plugin of its own, is a channel.
    assert rigfile.without_groups({"tracks": {"group_a": ["echo", "group_a_send"]}}, uids)["tracks"] == {
        "group_a": ["echo", "group_a_send"]}
    # Without the session's uids nothing is taken for a group's track.
    assert list(mixes(tracks, processors)) == ["in1_dry", "group_a"]


def grouped_ui_rig():
    """The UI's fake rig with a recording group's track before the master,
    as `compile_rig` places one: its return, then its unity send."""
    from ui_fake import UiRig, send

    rig = UiRig()
    master = rig.chains.pop("master")
    rig.chains["group_a"] = ["group_a_return", "group_a_send"]
    rig.chains["master"] = master
    rig.info.update({"group_a": {}, "group_a_return": {}, "group_a_send": send(0.0)})
    rig.bypassed.update({"group_a_return": False, "group_a_send": False})
    rig.classes.update({"group_a_return": {"uri": None, "uid": rigfile.RETURN_UID, "type": "internal"},
                        "group_a_send": {"uri": None, "uid": rigfile.SEND_UID, "type": "internal"}})
    return rig


def test_live_and_live_plugins_leave_the_group_tracks_out():
    """GET /live and GET /live/plugins against an agent whose rig has a
    group's track: neither lists it, its return or its send, so the desk's
    mixer and the rack have no strip for it."""
    pytest.importorskip("aiohttp")
    from test_ui import call, ui_agent

    status, _, body = call(ui_agent(live=grouped_ui_rig()), "GET", "/live")
    assert status == 200, body
    answer = json.loads(body)
    assert list(answer["tracks"]) == ["board", "vocal", "master"]
    assert not {"group_a_return", "group_a_send"} & (set(answer["processors"]) | set(answer["parameter_info"]))
    assert sorted(answer["mix"]) == ["board", "vocal"]
    status, _, body = call(ui_agent(live=grouped_ui_rig()), "GET", "/live/plugins")
    assert status == 200, body
    processors = json.loads(body)["processors"]
    assert not {"group_a_return", "group_a_send"} & set(processors)
    assert {n: p["role"] for n, p in processors.items() if p["role"]} == {
        "board_send": "send", "vocal_send": "send", "master_return": "return", "master_limiter": "limiter"}


def lookalike_ui_rig():
    """The UI's fake rig with the reviewer's channel added: `group_a`, its
    one plugin an LV2 called `group_a_return`, then its send."""
    from ui_fake import UiRig, send, strip

    rig = UiRig()
    master = rig.chains.pop("master")
    rig.chains["group_a"] = ["group_a_return", "group_a_send"]
    rig.chains["master"] = master
    rig.info.update({"group_a": strip(), "group_a_return": {}, "group_a_send": send(-6.0)})
    rig.bypassed.update({"group_a_return": False, "group_a_send": False})
    rig.classes.update({"group_a_return": {"uri": MDA + "Limiter", "uid": None, "type": "lv2"},
                        "group_a_send": {"uri": None, "uid": rigfile.SEND_UID, "type": "internal"}})
    return rig


def _requests(agent, *asked):
    import asyncio

    from aiohttp.test_utils import TestClient, TestServer

    async def go():
        out = []
        async with TestClient(TestServer(agent.app())) as client:
            for method, path, body in asked:
                response = await client.request(method, path, **({"json": body} if body is not None else {}))
                out.append((response.status, await response.json()))
        return out

    try:
        return asyncio.run(go())
    finally:
        agent._executor.shutdown(wait=True, cancel_futures=True)


def test_a_channel_named_like_a_group_is_a_channel_on_the_running_rig():
    """#416's re-review (M1'): the reviewer's channel stays in GET /live, its
    mix and GET /live/plugins, and its level, pan and mute are set, where a
    real group's track is left out and refused."""
    pytest.importorskip("aiohttp")
    from test_ui import ui_agent

    rig = lookalike_ui_rig()
    (status, live), (_, plugins), (level, _), (pan, panned), (mute, _) = _requests(
        ui_agent(live=rig), ("GET", "/live", None), ("GET", "/live/plugins", None),
        ("POST", "/live/level", {"channel": "group_a", "level": -3.0}),
        ("POST", "/live/pan", {"channel": "group_a", "pan": -30}),
        ("POST", "/live/mute", {"channel": "group_a", "muted": True}))
    assert status == 200 and "group_a" in live["tracks"] and "group_a" in live["mix"]
    assert {"group_a_return", "group_a_send"} <= set(live["processors"])
    assert plugins["processors"]["group_a_return"]["role"] is None
    assert plugins["processors"]["group_a_send"]["role"] == "send"
    assert (level, mute) == (200, 200)
    # This stand-in cannot add a second send live, for any channel: the pan
    # is refused for that, as `board`'s is, not as no channel.
    assert pan == 409 and panned["code"] == "restart" and "panning group_a" in panned["reason"]
    real = grouped_ui_rig()
    (status, live), (level, said) = _requests(
        ui_agent(live=real), ("GET", "/live", None), ("POST", "/live/level", {"channel": "group_a", "level": -3.0}))
    assert "group_a" not in live["tracks"] and level != 200, said
    assert "no channel 'group_a'" in said.get("reason", "")


def test_the_session_is_read_for_the_uids_only_when_the_group_tracks_change():
    """GET /live is polled: the session (the heaviest read) is asked once
    for a rig's group tracks, and again only after a rig change."""
    import asyncio

    pytest.importorskip("aiohttp")
    from aiohttp.test_utils import TestClient, TestServer

    from test_ui import ui_agent

    rig = grouped_ui_rig()
    agent = ui_agent(live=rig)

    async def go():
        async with TestClient(TestServer(agent.app())) as client:
            for _ in range(3):
                assert (await client.get("/live")).status == 200
            first = rig.calls.count(("plugins",))
            agent._group_uids_seen = None  # as `_midi_sync` forgets it on a rig change
            assert (await client.get("/live")).status == 200
            return first, rig.calls.count(("plugins",))

    try:
        assert asyncio.run(go()) == (1, 2)
    finally:
        agent._executor.shutdown(wait=True, cancel_futures=True)
    from ui_fake import UiRig

    plain = UiRig()
    agent = ui_agent(live=plain)
    _requests(agent, ("GET", "/live", None))
    assert ("plugins",) not in plain.calls, "a rig with no track shaped as a group's costs no session read"


def _live_reads_of_the_session(agent, rig, between) -> tuple[int, int]:
    """The session reads GET /live made over three polls, and over a fourth
    after `between(agent)`, awaited: a cached read costs none."""
    import asyncio

    pytest.importorskip("aiohttp")
    from aiohttp.test_utils import TestClient, TestServer

    async def go():
        async with TestClient(TestServer(agent.app())) as client:
            for _ in range(3):
                assert (await client.get("/live")).status == 200
            first = rig.calls.count(("plugins",))
            await between(agent)
            assert (await client.get("/live")).status == 200
            return first, rig.calls.count(("plugins",))

    try:
        return asyncio.run(go())
    finally:
        agent._executor.shutdown(wait=True, cancel_futures=True)


def test_a_rig_change_the_agent_follows_reads_the_group_uids_again():
    """`_midi_sync`, which every start, stop and switch of the agent's ends
    with, forgets the group tracks' uids: the next GET /live asks again."""
    from test_ui import ui_agent

    rig = grouped_ui_rig()

    async def sync(agent):
        await agent._midi_sync()
        await agent._midi_stop("the test is done")

    assert _live_reads_of_the_session(ui_agent(live=rig), rig, sync) == (1, 2)


def test_a_run_the_agent_did_not_start_reads_the_group_uids_again():
    """#416's re-review (L): a rig restarted from the command line while the
    agent runs is another run (`_run_identity`), with the same tracks and no
    `_midi_sync` of the agent's: its uids are read again, not kept."""
    from test_ui import ui_agent

    rig = grouped_ui_rig()
    run = {"verdict": "running", "running": True, "config_name": "x", "started_at": "16:00", "pgid": 100}
    agent = ui_agent(live=rig, describe=lambda: dict(run))

    async def restarted(agent):
        run.update(started_at="16:05", pgid=200)

    assert _live_reads_of_the_session(agent, rig, restarted) == (1, 2)

    same = grouped_ui_rig()
    agent = ui_agent(live=same, describe=lambda: dict(run))

    async def nothing(agent):
        pass

    assert _live_reads_of_the_session(agent, same, nothing) == (1, 1), "the same run: read once"


def test_a_group_track_needs_sushis_send_as_well_as_its_return():
    """The send's uid is checked too: a track whose return is Sushi's but
    whose `group_a_send` is not (a plugin a channel named so) is no group's."""
    chain = ["group_a_return", "group_a_send"]
    real = {"group_a_return": rigfile.RETURN_UID, "group_a_send": rigfile.SEND_UID}
    assert rigfile.is_group_chain("group_a", chain, real)
    for send in (None, "", rigfile.RETURN_UID, "some-other-uid"):
        uids = {**real, "group_a_send": send}
        assert not rigfile.is_group_chain("group_a", chain, uids), send
        assert not rigfile.is_group_chain("group_a", chain, uids, ordered=False), send
    assert not rigfile.is_group_chain("group_a", chain, {"group_a_return": rigfile.RETURN_UID})


def test_only_a_group_named_track_with_the_groups_two_processors_is_a_group_chain():
    """`is_group_chain`'s other refusals: the track's name, the chain's
    type, and what is on it, ordered or not."""
    real = {"group_a_return": rigfile.RETURN_UID, "group_a_send": rigfile.SEND_UID}
    chain = ["group_a_return", "group_a_send"]
    assert not rigfile.is_group_chain("board", chain, real), "not a group's name"
    assert not rigfile.is_group_chain("group_b", chain, real), "another group's track"
    assert not rigfile.is_group_chain(None, chain, real)
    assert not rigfile.is_group_chain("group_a", "group_a_return,group_a_send", real), "not a chain"
    assert not rigfile.is_group_chain("group_a", None, real)
    assert rigfile.is_group_chain("group_a", tuple(chain), real), "a tuple is a chain"
    for extra in (chain + ["echo"], ["echo"] + chain, chain + ["group_a_send"]):
        assert not rigfile.is_group_chain("group_a", extra, real), extra
        assert not rigfile.is_group_chain("group_a", extra, real, ordered=False), extra
    assert not rigfile.is_group_chain("group_a", ["group_a_return", "group_a_return"], real, ordered=False)


# --------------------------------------------------------------------------- #
# The take planner
# --------------------------------------------------------------------------- #

def machine() -> MachineSpec:
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "machine.yaml"
        path.write_text(MACHINE)
        spec = MachineSpec.load(path)
    assert spec.validate() == []
    return spec


def plan(raw: dict) -> list[tuple[str, str, str, int]]:
    rig = parse_rig(copy.deepcopy(raw))
    stems = rig_stems(rig, machine(), emit_compiled(rig, *compile_rig(rig)))
    return [(s.channel, s.tap, s.port, width) for s, width in stems]


def test_a_take_records_the_dry_taps_each_group_with_a_channel_and_the_master():
    assert plan(RIG) == [
        ("in-1", DRY, "iface:capture_AUX0", 1),
        ("in-2", DRY, "iface:capture_AUX1", 1),
        ("mic", DRY, "usbmic:capture_MONO", 1),
        ("group_a", PROCESSED, "sushi:audio_output_2", 2),
        ("group_b", PROCESSED, "sushi:audio_output_4", 2),
        ("group_c", PROCESSED, "sushi:audio_output_6", 2),
        ("master", PROCESSED, "sushi:audio_output_0", 2),
    ]


def test_an_empty_groups_stem_is_not_in_a_take():
    planned = plan(with_group(RIG, "mic", None))
    assert "group_c" not in [channel for channel, *_ in planned]
    assert [c for c, tap, *_ in planned if tap == PROCESSED] == ["group_a", "group_b", "master"]


def test_a_take_of_a_rig_without_groups_is_planned_as_before():
    raw = {"kind": "rig", "schema_version": 1, "name": "duo",
           "channels": [{"name": "one", "input": "in-1", "width": "mono"},
                        {"name": "two", "input": "in-2", "width": "mono"}],
           "master": {"output": "monitor-out"}}
    assert [(c, tap) for c, tap, *_ in plan(raw)] == [
        ("one", PROCESSED), ("one", DRY), ("two", PROCESSED), ("two", DRY), ("master", PROCESSED),
    ]


def test_a_config_whose_group_track_is_gone_is_not_recorded():
    rig = parse_rig(copy.deepcopy(RIG))
    config = emit_compiled(rig, *compile_rig(rig))
    config["tracks"] = [t for t in config["tracks"] if t["name"] != "group_b"]
    with pytest.raises(PlanError) as caught:
        rig_stems(rig, machine(), config)
    assert any("no track 'group_b'" in p for p in caught.value.problems), caught.value.problems


# --------------------------------------------------------------------------- #
# A take
# --------------------------------------------------------------------------- #

def grouped_stems(raw: dict) -> list[Stem]:
    return [Stem(channel, tap, port) for channel, tap, port, _ in plan(raw)]


def take_of(tmp_path, raw: dict, stems=None):
    rig_text = yaml.safe_dump(raw, sort_keys=False)
    paths = take_module.start_take(
        tmp_path, "grouped-take", compiled(raw), stems if stems is not None else grouped_stems(raw),
        sample_rate=48000, subtype="pcm24", quantum=128, config_source="config/rigs/grouped.yaml",
        now=datetime(2026, 12, 24, 20, 0, tzinfo=timezone.utc), rig_text=rig_text,
    )
    for path in paths.values():
        signals.write_wav(path, signals.sine(48000, 0.1, 220.0), 48000, subtype="pcm24")
    return take_module.finish_take(tmp_path / "grouped-take", {}, measured_by="test"), paths


def test_a_take_says_which_channels_each_groups_stem_holds(tmp_path):
    finished, paths = take_of(tmp_path, RIG)
    assert sorted(paths) == sorted([
        "in-1-dry.wav", "in-2-dry.wav", "mic-dry.wav", "group_a.wav", "group_b.wav", "group_c.wav", "master.wav",
    ])
    written = yaml.safe_load((tmp_path / "grouped-take" / take_module.TAKE_FILE).read_text())
    assert written["groups"] == {"group_a": ["in1_nam", "in1_dry"], "group_b": ["in2_nam"], "group_c": ["mic"]}
    assert take_module.check_take(finished) == []


def test_a_take_of_an_empty_group_writes_no_stem_of_it(tmp_path):
    raw = with_group(RIG, "mic", None)
    finished, paths = take_of(tmp_path, raw)
    assert "group_c.wav" not in paths
    assert not (tmp_path / "grouped-take" / "group_c.wav").exists()
    written = yaml.safe_load((tmp_path / "grouped-take" / take_module.TAKE_FILE).read_text())
    assert written["groups"] == {"group_a": ["in1_nam", "in1_dry"], "group_b": ["in2_nam"]}
    assert take_module.check_take(finished) == []


def test_a_take_is_refused_a_stem_of_an_empty_group_or_of_a_channel(tmp_path):
    raw = with_group(RIG, "mic", None)
    stems = grouped_stems(raw) + [Stem("group_c", PROCESSED, "sushi:audio_output_6")]
    with pytest.raises(take_module.TakeError) as caught:
        take_of(tmp_path, raw, stems)
    assert any("group_c.wav is a recording group no channel is in" in p for p in caught.value.problems)
    stems = grouped_stems(RIG) + [Stem("in2_dry", PROCESSED, "sushi:audio_output_7")]
    with pytest.raises(take_module.TakeError) as caught:
        take_of(tmp_path, RIG, stems)
    assert any("in2_dry.wav is the own output of channel 'in2_dry'" in p for p in caught.value.problems)


def test_a_grouped_take_without_a_groups_stem_is_refused_and_fails_its_check(tmp_path):
    """#416's review (M2): the reviewer recorded the test rig without
    group_b's stem and `take check` said nothing. A group with a channel in
    it must have its stem, or what that channel played is in the master alone."""
    stems = [s for s in grouped_stems(RIG) if s.channel != "group_b"]
    with pytest.raises(take_module.TakeError) as caught:
        take_of(tmp_path, RIG, stems)
    said = "group_b.wav is not in the take, and in2_nam is in that group: what it played is in no stem but the master"
    assert said in caught.value.problems, caught.value.problems
    # A folder that has it missing all the same (written before the check,
    # or by hand) fails `take check`.
    finished, _ = take_of(tmp_path, RIG)
    path = tmp_path / "grouped-take" / take_module.TAKE_FILE
    meta = yaml.safe_load(path.read_text())
    meta["stems"] = [s for s in meta["stems"] if not str(s.get("file", s)).startswith("group_b")]
    path.write_text(yaml.safe_dump(meta, sort_keys=False))
    (tmp_path / "grouped-take" / "group_b.wav").unlink()
    problems = take_module.check_take(take_module.load_take(tmp_path / "grouped-take"))
    assert said in problems, problems
    assert take_module.check_groups(grouped_stems(RIG), take_module.recorded_groups(
        yaml.safe_dump(RIG, sort_keys=False))) == []


def test_take_check_holds_the_groups_to_the_rig_in_the_folder(tmp_path):
    finished, _ = take_of(tmp_path, RIG)
    path = tmp_path / "grouped-take" / take_module.TAKE_FILE
    meta = yaml.safe_load(path.read_text())
    meta["groups"]["group_a"] = ["in1_nam"]
    path.write_text(yaml.safe_dump(meta, sort_keys=False))
    problems = take_module.check_take(take_module.load_take(tmp_path / "grouped-take"))
    assert any("take.yaml's groups are" in p for p in problems), problems


def test_a_take_of_a_rig_without_groups_says_nothing_of_them(tmp_path):
    raw = {"kind": "rig", "schema_version": 1, "name": "duo",
           "channels": [{"name": "one", "input": "in-1", "width": "mono"}],
           "master": {"output": "monitor-out"}}
    finished, _ = take_of(tmp_path, raw)
    written = yaml.safe_load((tmp_path / "grouped-take" / take_module.TAKE_FILE).read_text())
    assert "groups" not in written
    assert take_module.check_take(finished) == []


# --------------------------------------------------------------------------- #
# Heard, on CI's Sushi 1.3.0
# --------------------------------------------------------------------------- #

SUSHI = ROOT / "sushi"
needs_sushi = pytest.mark.skipif(
    not SUSHI.exists() or not (ROOT / "plugins").is_dir(),
    reason="needs the Sushi binary and the rig's plugins",
)
SR = 48000
# A copy, or the same sums in another order, to float32 rounding.
EXACT = 1e-6
# A send's gain is smoothed over 20 ms from its default (GAIN_SMOOTHING_TIME,
# include/sushi/constants.h:43); comparisons across rigs start after it.
SETTLED = SR // 10
# Which offline input stands in for each socket: input 1 on the left,
# input 2 on the right, the mic on the left.
SIDES = {"in-1": 0, "in-2": 1, "mic-in": 0}


class Distinct(Stimulus):
    """The default sweep on the left, and on the right the same sweep
    inverted and 6 dB down, so a channel on the wrong input cannot match."""

    def render(self, sample_rate: int):
        fed = super().render(sample_rate).copy()
        fed[:, 1] *= -0.5
        return fed


class Impulse(Stimulus):
    """One impulse on the left at `AT`: an arrival read to the sample."""

    def render(self, sample_rate: int):
        fed = np.zeros((int(sample_rate * self.duration_s), 2))
        fed[AT, 0] = 0.25
        return fed


AT = 2000


def view(config: dict, raw: dict, bus: int, *, pre_limiter: bool = False) -> dict:
    """What engine bus `bus` carries in `config`, as the offline frontend can
    render it: the tracks on `bus` moved to bus 0, every other track's output
    taken away, every send still running, and each channel's input the
    offline side its socket stands for. `pre_limiter`: the master as its
    return gathered it, without the limiter."""
    sides = {c["name"]: SIDES[c["input"]] for c in raw["channels"]}
    out = copy.deepcopy(config)
    for track in out["tracks"]:
        if track["inputs"]:
            side = sides[track["name"]]
            track["inputs"] = [{"engine_channel": side, "track_channel": 0},
                               {"engine_channel": side, "track_channel": 1}]
        on_bus = any(o.get("engine_bus") == bus for o in track["outputs"])
        track["outputs"] = [{"engine_bus": 0, "track_bus": 0}] if on_bus else []
        if pre_limiter and track["name"] == rigfile.MASTER:
            track["plugins"] = [p for p in track["plugins"] if p["name"] == rigfile.RETURN]
    if pre_limiter:
        kept = {p["name"] for t in out["tracks"] for p in t["plugins"]} | {t["name"] for t in out["tracks"]}
        out["initial_state"] = [e for e in out["initial_state"] if e["processor"] in kept]
    assert any(t["outputs"] for t in out["tracks"]), f"nothing is on engine bus {bus}"
    problem = offline_problem(out)
    assert problem is None, problem
    return out


def render(tmp, name: str, config: dict, stimulus: Stimulus):
    path = tmp / f"{name}.json"
    path.write_text(json.dumps(config))
    return render_offline(path, ROOT, tmp / name, stimulus=stimulus, sushi_bin=str(SUSHI))["rendered"]


def peak(x) -> float:
    return float(np.max(np.abs(x)))


def tell(what: str) -> None:
    """A measurement, said in the run's warnings summary, which is where CI's
    log shows it when the test passes."""
    warnings.warn(f"#400 recording groups: {what}", UserWarning)


def ungrouped(raw: dict) -> dict:
    """`raw` with its groups named and no channel in any: every channel to
    the master, as in a rig with no groups."""
    raw = copy.deepcopy(raw)
    for entry in raw["channels"]:
        entry.pop("group", None)
    return raw


def without_recording(raw: dict, channels: list[str]) -> dict:
    """The rig of `channels` alone with no `recording:`, as every rig
    before groups compiles: each channel straight to the master's return."""
    raw = ungrouped(raw)
    del raw["recording"]
    raw["channels"] = [c for c in raw["channels"] if c["name"] in channels]
    return raw


@pytest.fixture(scope="module")
def heard(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("recording_groups")
    sweep = Distinct(duration_s=2.0)
    grouped, flat = compiled(RIG), compiled(ungrouped(RIG))
    out = {
        "master": render(tmp, "master", view(grouped, RIG, 0), sweep),
        "flat": render(tmp, "flat", view(flat, RIG, 0), sweep),
    }
    for index, group in enumerate("abc"):
        out[group] = render(tmp, group, view(grouped, RIG, 1 + index), sweep)
        members = [c["name"] for c in RIG["channels"] if c.get("group") == group]
        alone = without_recording(RIG, members)
        out[f"{group}_alone"] = render(tmp, f"{group}_alone", view(compiled(alone), alone, 0, pre_limiter=True),
                                       sweep)
    emptied = with_group(RIG, "mic", None)
    out["empty_c"] = render(tmp, "empty_c", view(compiled(emptied), emptied, 3), sweep)
    for name in ("master", "a", "b", "c"):
        assert peak(out[name][:, 0]) > 1e-3 and peak(out[name][:, 1]) > 1e-3, f"{name} is silent"
    return out


@needs_sushi
@pytest.mark.slow
def test_what_the_master_hears_is_the_same_with_the_channels_in_groups(heard):
    error = peak(heard["master"] - heard["flat"])
    tell(f"the grouped rig's master against the same rig with no channel in a group: {error:.2e}")
    assert error < EXACT, f"putting channels in groups changed the master by {error:.3g}"


@needs_sushi
@pytest.mark.slow
def test_a_groups_stem_is_its_channels_as_the_master_hears_them(heard):
    """Each group's stem against the master, before its limiter, of a rig of
    that group's channels alone and no groups: the channels at their level
    and pan, which is what a rig before groups sent to the master."""
    for group in "abc":
        error = peak(heard[group][SETTLED:] - heard[f"{group}_alone"][SETTLED:])
        tell(f"group {group}'s stem against its channels alone through a rig with no groups: {error:.2e}")
        assert error < EXACT, f"group {group}'s stem is not its channels as the master hears them: {error:.3g}"


@needs_sushi
@pytest.mark.slow
def test_an_empty_groups_stem_is_silent(heard):
    assert peak(heard["empty_c"]) == 0.0, "a group with no channel in it is not silent"


@needs_sushi
@pytest.mark.slow
def test_an_impulse_reaches_a_groups_stem_and_the_master_on_the_sample_it_went_in(tmp_path):
    raw = {"kind": "rig", "schema_version": 1, "name": "impulse",
           "recording": {"groups": ["a", "b", "c"]},
           "channels": [{"name": "in1_dry", "input": "in-1", "width": "mono", "chain": [], "group": "a"}],
           "master": {"output": "monitor-out", "chain": []}}
    config = compiled(raw)
    fed = Impulse(duration_s=0.256)
    for bus, name in ((0, "master"), (1, "group a's stem")):
        out = render(tmp_path, f"bus{bus}", view(config, raw, bus), fed)
        arrived = [int(i) for i in np.flatnonzero(np.abs(out[:, 0]) > 1e-4)]
        tell(f"an impulse fed at sample {AT} reaches {name} at {arrived}")
        assert arrived == [AT], f"{name}: the impulse fed at {AT} arrived at {arrived}"


# --------------------------------------------------------------------------- #
# Synth channels (#286) are channels too
# --------------------------------------------------------------------------- #

def synth_grouped() -> dict:
    """The frozen synth rig with groups: the guitar in a, both synths in b,
    and c empty."""
    from rig_fixtures import FROZEN_SYNTH_RIG

    raw = yaml.safe_load(FROZEN_SYNTH_RIG.read_text())
    raw["recording"] = {"groups": ["a", "b", "c"]}
    groups = {"guitar": "a", "pad": "b", "bass": "b"}
    for entry in raw["channels"]:
        entry["group"] = groups[entry["name"]]
    return raw


def test_a_synth_channel_sends_to_its_group_and_has_no_stem_of_its_own():
    from rig_fixtures import FROZEN_SYNTH_MACHINE

    spec = MachineSpec.load(FROZEN_SYNTH_MACHINE)
    rig = parse_rig(synth_grouped())
    config = rigfile.emit_rig(rig, controller=spec.controller_for(rig.midi.controller))
    tracks = {t["name"]: t for t in config["tracks"]}
    assert [t["name"] for t in config["tracks"]][-4:] == ["group_a", "group_b", "group_c", "master"]
    assert tracks["pad"]["outputs"] == [] and tracks["bass"]["outputs"] == []
    assert tracks["pad"]["inputs"] == [] and tracks["bass"]["inputs"] == []
    to = destinations(config)
    assert (to["pad_send"], to["bass_send"], to["guitar_send"]) == ("group_b_return", "group_b_return",
                                                                     "group_a_return")
    stems = rig_stems(rig, spec, config)
    assert [(s.channel, s.tap) for s, _ in stems] == [
        ("guitar", DRY), ("group_a", PROCESSED), ("group_b", PROCESSED), ("master", PROCESSED),
    ], "no dry tap for a synth, and no stem of the empty group"


def _free_port() -> int:
    import socket

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@needs_sushi
@pytest.mark.slow
def test_a_grouped_rig_loads_as_compiled(tmp_path):
    """Five channels and three groups, every one of Sushi's eight outputs,
    loaded by Sushi 1.3.0's dummy frontend (ten channels; the rig's JACK
    frontend has eight, which this does not run): what runs is what was
    compiled, every send's destination included."""
    import socket
    import subprocess
    import time

    pytest.importorskip("elkpy")
    from sushi_rig import live
    from sushi_rig.agent import connect_quietly
    from sushi_rig.verify import diff_state, sushi_env

    config = compiled(RIG)
    path = tmp_path / "grouped.json"
    path.write_text(json.dumps(config))
    port = _free_port()
    proc = subprocess.Popen([str(SUSHI), "-d", "-c", str(path), f"--grpc-address=localhost:{port}"],
                            cwd=tmp_path, env=sushi_env(ROOT), stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    try:
        deadline = time.monotonic() + 20
        while True:
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                    break
            except OSError:
                if proc.poll() is not None:
                    said = proc.stderr.read().decode(errors="replace")[-1500:]
                    pytest.fail(f"Sushi exited {proc.returncode} before its gRPC answered: {said}")
                assert time.monotonic() < deadline, "Sushi's gRPC never answered"
                time.sleep(0.1)
        c = connect_quietly(f"localhost:{port}")
        try:
            captured = live.capture(f"localhost:{port}", c)
        finally:
            live.close_controller(c)
    finally:
        proc.terminate()
        try:
            proc.wait(10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(5)
    assert diff_state(config, captured) == [], "the grouped rig as compiled is what runs"
    for group in "abc":
        assert captured["tracks"][f"group_{group}"] == [f"group_{group}_return", f"group_{group}_send"]
