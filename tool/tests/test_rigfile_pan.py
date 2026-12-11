"""A channel's pan and mute in the rig file (#141): parsed, compiled to one
send or two on Sushi's own pan law, kept by a save (compiled, read back as
a capture reads it, folded, the same file), merged from a capture with the
file's routing, and the pedals that drive a panned channel's sends."""

from __future__ import annotations

import copy
import json
import math
import struct

import pytest

from sushi_rig import midi_listener, rigfile
from sushi_rig.rigfile import (
    RigFileError, compile_midi, emit_rig, fold_state, level_to_gain, merged_state, mix_of, pan_problem,
    pan_sides, parse_rig, side_gains,
)

LEFT, RIGHT = "lead_send", "lead_send_r"
TOP = rigfile.LEVEL_RANGE[1]
EDGE = round(TOP - rigfile.pan_lift(1.0), 3)  # the loudest level a hard pan allows: 21.0


def two(**lead):
    return {
        "kind": "rig", "schema_version": 1, "name": "two",
        "channels": [
            {"name": "clean", "input": "guitar-in", "width": "mono", "chain": []},
            {"name": "lead", "input": "guitar-in", "width": "mono", "chain": [], **lead},
        ],
        "master": {"output": "monitor-out", "chain": []},
    }


def f32(value):
    return struct.unpack("f", struct.pack("f", value))[0]


def captured(config, changes=None):
    """What `live.capture` reads of a rig `config` started: each processor's
    parameters as float32, a send's gain at its default where the config set
    none, its bypass; `changes` set over it, as a live change would."""
    states = {e["processor"]: e for e in config.get("initial_state", [])}
    processors, tracks = {}, {}
    for track in config["tracks"]:
        tracks[track["name"]] = [p["name"] for p in track["plugins"]]
        for plugin in track["plugins"]:
            state = states.get(plugin["name"], {})
            parameters = {k: f32(v) for k, v in (state.get("parameters") or {}).items()}
            if plugin.get("uid") == rigfile.SEND_UID:
                parameters.setdefault("gain", f32(level_to_gain(0.0)))
                parameters.setdefault("channel_count", f32(2 / 16))
            processors[plugin["name"]] = {"parameters": parameters, "bypassed": bool(state.get("bypassed", False))}
    for name, values in (changes or {}).items():
        entry = processors.setdefault(name, {"parameters": {}})
        entry["parameters"].update({k: f32(v) for k, v in values.get("parameters", {}).items()})
        if "bypassed" in values:
            entry["bypassed"] = values["bypassed"]
    if changes and RIGHT in changes and RIGHT not in tracks["lead"]:
        tracks["lead"].append(RIGHT)  # added live
    return {"processors": processors, "tracks": tracks}


def lead_sends(config):
    (track,) = [t for t in config["tracks"] if t["name"] == "lead"]
    return [p["name"] for p in track["plugins"] if p.get("uid") == rigfile.SEND_UID]


def state_of(config, name):
    return next(e for e in config["initial_state"] if e["processor"] == name)


# --------------------------------------------------------------------------- #
# The law
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("pan, left, right", [
    (0.0, 1.0, 1.0), (-1.0, 1.412537, 0.0), (1.0, 0.0, 1.412537), (-0.5, 1.2062685, 0.5),
    (0.3, 0.7, 1.1237611),
])
def test_the_pan_law_is_sushis_own(pan, left, right):
    """Sushi 1.3.0's track.cpp `calc_l_r_gain`; observed offline on its
    compiled sends to the sample (rigfile's comment)."""
    assert pan_sides(pan) == (pytest.approx(left), pytest.approx(right))


@pytest.mark.parametrize("level, pan", [
    (0.0, 0.0), (-6.0, -0.5), (EDGE, 1.0), (EDGE, -1.0), (-3.0, 0.3), (12.5, 0.99), (-40.0, -0.01),
    (-80.0, 0.5), (TOP, 0.0),
])
def test_two_sends_gains_read_back_as_the_level_and_pan_they_came_from(level, pan):
    left, right = side_gains(level, pan)
    assert mix_of(round(left, 6), round(right, 6)) == (level, pan)
    assert mix_of(f32(left), f32(right)) == (level, pan), "through a float32 capture too"


def test_a_side_at_the_floor_reads_back_as_panned_away():
    assert mix_of(0.0, level_to_gain(-6.0)) == (round(-6.0 - rigfile.pan_lift(1.0), 3), 1.0)
    assert mix_of(level_to_gain(-6.0), 0.0) == (round(-6.0 - rigfile.pan_lift(-1.0), 3), -1.0)
    assert mix_of(0.0, 0.0) == (-120.0, 0.0), "both at the floor: the floor, at the centre"


def test_the_loudest_level_at_hard_pan_is_3_01_db_under_the_top():
    assert EDGE == 21.0
    assert pan_problem(EDGE, 1.0) is None and pan_problem(EDGE, -1.0) is None
    assert "21.00 dB at most" in pan_problem(EDGE + 0.01, 1.0)
    assert pan_problem(TOP, 0.0) is None and pan_problem(TOP, 0.01) is not None


# --------------------------------------------------------------------------- #
# Parsing and compiling
# --------------------------------------------------------------------------- #

def test_pan_zero_and_mute_false_compile_exactly_as_a_file_without_them():
    plain = json.dumps(emit_rig(parse_rig(two(level=-6.0))), sort_keys=True)
    stated = json.dumps(emit_rig(parse_rig(two(level=-6.0, pan=0, mute=False))), sort_keys=True)
    assert plain == stated
    assert lead_sends(json.loads(plain)) == [LEFT]


@pytest.mark.parametrize("written, held", [(0.333, 0.33), (-0.996, -1.0), (1, 1.0), (0.004, 0.0), (-0.0, 0.0)])
def test_a_pan_is_held_to_the_hundredth_a_save_writes(written, held):
    (_, lead) = parse_rig(two(pan=written)).channels
    assert lead.pan == held and str(lead.pan) == str(held), "and never -0.0"


@pytest.mark.parametrize("entry, said", [
    ({"pan": 1.5}, "pan 1.5 is outside -1 (left) to 1 (right)"),
    ({"pan": "left"}, "pan must be a number"),
    ({"pan": True}, "pan must be a number"),
    ({"mute": "yes"}, "mute must be true or false"),
    ({"pan": 1.0, "level": EDGE + 0.5}, "over the send's top of 24 dB"),
])
def test_a_pan_or_mute_that_is_not_one_is_refused_by_name(entry, said):
    with pytest.raises(RigFileError, match="channel 'lead'|channels\\[1\\]") as caught:
        parse_rig(two(**entry))
    assert said in str(caught.value)


@pytest.mark.parametrize("where", ["channel", "plugin"])
def test_the_right_send_s_name_is_the_compilers(where):
    raw = two()
    if where == "channel":
        raw["channels"][0]["name"] = "lead_send_r"
    else:
        raw["channels"][0]["chain"] = [{"name": "lead_send_r", "uri": "http://drobilla.net/plugins/mda/Overdrive"}]
    with pytest.raises(RigFileError, match="'lead_send_r'.*(a name the compiler gives|has a name the compiler)"):
        parse_rig(raw)


def test_a_panned_channel_compiles_to_two_sends_one_a_side_each_one_channel_wide():
    config = emit_rig(parse_rig(two(level=-3.0, pan=-0.5)))
    assert lead_sends(config) == [LEFT, RIGHT], "the left first, both last on the track"
    left, right = side_gains(-3.0, -0.5)
    assert state_of(config, LEFT)["parameters"] == {"gain": round(left, 6), "channel_count": 0.0625}
    assert state_of(config, RIGHT)["parameters"] == {
        "gain": round(right, 6), "channel_count": 0.0625, "start_channel": 0.0625, "dest_channel": 0.0625}
    for name in (LEFT, RIGHT):
        assert state_of(config, name)["properties"] == {"destination_name": rigfile.RETURN}
        assert "bypassed" not in state_of(config, name)


def test_a_muted_channel_compiles_with_its_sends_bypassed_and_its_gain_kept():
    config = emit_rig(parse_rig(two(level=-3.0, pan=0.25, mute=True)))
    for name in (LEFT, RIGHT):
        assert state_of(config, name)["bypassed"] is True
    assert state_of(config, LEFT)["parameters"]["gain"] == round(side_gains(-3.0, 0.25)[0], 6)
    assert state_of(emit_rig(parse_rig(two(mute=True))), LEFT)["bypassed"] is True


def test_a_panned_channels_two_sends_stay_last_left_first_after_the_chain():
    raw = two(pan=0.5)
    raw["channels"][1]["chain"] = [{"name": "drive", "uri": "http://drobilla.net/plugins/mda/Overdrive"}]
    config = emit_rig(parse_rig(raw))
    (track,) = [t for t in config["tracks"] if t["name"] == "lead"]
    assert [p["name"] for p in track["plugins"]][-2:] == [LEFT, RIGHT]


# --------------------------------------------------------------------------- #
# SAVE: compiled, read back, folded, the same file
# --------------------------------------------------------------------------- #

ROUND_TRIPS = [
    {}, {"level": -6.0}, {"pan": -1.0}, {"pan": 1.0}, {"pan": -0.5, "level": -3.0},
    {"pan": 1.0, "level": EDGE}, {"pan": -1.0, "level": EDGE}, {"pan": 0.01}, {"pan": -0.99, "level": 12.25},
    {"pan": 0.3, "level": -40.0}, {"mute": True}, {"mute": True, "pan": 0.75, "level": 2.5},
]


@pytest.mark.parametrize("lead", ROUND_TRIPS)
def test_a_save_of_a_rig_nothing_moved_writes_the_file_it_came_from(lead):
    raw = two(**lead)
    folded = fold_state(copy.deepcopy(raw), captured(emit_rig(parse_rig(raw))))
    assert folded == raw


@pytest.mark.parametrize("level, pan", [(-2.0, 0.6), (EDGE, -1.0), (-9.5, 0.0), (0.0, 1.0)])
def test_a_save_writes_a_level_and_pan_moved_live_on_two_sends(level, pan):
    raw = two(pan=0.2)
    left, right = side_gains(level, pan)
    folded = fold_state(copy.deepcopy(raw), captured(emit_rig(parse_rig(raw)), {
        LEFT: {"parameters": {"gain": left}}, RIGHT: {"parameters": {"gain": right}}}))
    want = two(**({"level": level} if level else {}), **({"pan": pan} if pan else {}))
    assert folded == want, "a pan back at the centre is saved as none"


def test_a_save_after_a_pan_set_live_on_one_send_writes_the_pan():
    raw = two(level=-4.0)
    left, right = side_gains(-4.0, -0.35)
    folded = fold_state(copy.deepcopy(raw), captured(emit_rig(parse_rig(raw)), {
        LEFT: {"parameters": {"gain": left, "channel_count": 1 / 16}}, RIGHT: {"parameters": {"gain": right}}}))
    assert folded == two(level=-4.0, pan=-0.35)


def test_a_save_writes_a_mute_and_an_unmute_as_bypass_is_written():
    raw = two(pan=0.5)
    config = emit_rig(parse_rig(raw))
    muted = fold_state(copy.deepcopy(raw), captured(config, {LEFT: {"bypassed": True}, RIGHT: {"bypassed": True}}))
    assert muted == two(pan=0.5, mute=True)
    unmuted = fold_state(copy.deepcopy(muted), captured(emit_rig(parse_rig(muted)), {
        LEFT: {"bypassed": False}, RIGHT: {"bypassed": False}}))
    assert unmuted == two(pan=0.5, mute=False), "the file's `true` turned off, as a bypass is"


def test_a_file_panned_whose_capture_has_one_send_keeps_its_level_and_pan():
    raw = two(level=-3.0, pan=0.4)
    capture = captured(emit_rig(parse_rig(two(level=-3.0))), {LEFT: {"parameters": {"gain": level_to_gain(5.0)}}})
    assert fold_state(copy.deepcopy(raw), capture) == raw


def test_a_channel_a_pedal_drives_saves_its_mute_and_neither_its_level_nor_pan():
    raw = two(pan=0.5, level=-3.0)
    raw["midi"] = {"controller": "mpd218", "controls": [{"control": "knob1", "volume": "lead"}]}
    capture = captured(emit_rig(parse_rig(raw), controller=MPD218), {
        LEFT: {"parameters": {"gain": 0.1}, "bypassed": True}, RIGHT: {"parameters": {"gain": 0.2}}})
    folded = fold_state(copy.deepcopy(raw), capture)
    assert folded["channels"][1] == {**raw["channels"][1], "mute": True}


# --------------------------------------------------------------------------- #
# A capture merged into the file's config
# --------------------------------------------------------------------------- #

def test_a_capture_cannot_change_which_channels_a_send_carries():
    raw = two(level=-3.0)
    spec, fixed = rigfile.compile_rig(parse_rig(raw))
    left, right = side_gains(-3.0, 0.5)
    capture = {"processors": {LEFT: {"parameters": {"gain": left, "channel_count": 1 / 16}},
                              RIGHT: {"parameters": {"gain": right}}}}
    merged = merged_state(fixed, capture)
    assert RIGHT not in merged["processors"], "a right send added live is not the file's"
    assert merged["processors"][LEFT].get("parameters", {}) == {"gain": level_to_gain(-3.0)}, \
        "its routing the compiler's, and a side's gain not taken for the channel's"


def test_a_capture_of_the_files_shape_keeps_its_gains_and_not_its_routing():
    raw = two(level=-3.0, pan=0.5)
    spec, fixed = rigfile.compile_rig(parse_rig(raw))
    capture = {"processors": {LEFT: {"parameters": {"gain": 0.5, "channel_count": 2 / 16, "start_channel": 0.5}},
                              RIGHT: {"parameters": {"gain": 0.6, "dest_channel": 0.0}, "bypassed": True}}}
    merged = merged_state(fixed, capture)["processors"]
    assert merged[LEFT]["parameters"] == {"gain": 0.5, "channel_count": 1 / 16}
    assert merged[RIGHT]["parameters"] == {"gain": 0.6, "channel_count": 1 / 16, "start_channel": 1 / 16,
                                           "dest_channel": 1 / 16}
    assert merged[RIGHT]["bypassed"] is True


# --------------------------------------------------------------------------- #
# The pedals on a panned channel
# --------------------------------------------------------------------------- #

MPD218 = {"port": "MPD218:MPD218 Port A", "channel": "all",
          "controls": {"knob1": ("cc", 3), "knob2": ("cc", 9), "pad1": ("note", 36)}}


def midi(raw, controls):
    raw["midi"] = {"controller": "mpd218", "controls": controls}
    return parse_rig(raw)


def test_a_volume_pedal_on_a_panned_channel_maps_each_side_and_snaps_both():
    rig = midi(two(level=-3.0, pan=-0.5), [{"control": "knob1", "volume": "lead"}])
    section, agent = compile_midi(rig, MPD218)
    sides = rigfile.side_levels(-3.0, -0.5)
    ends = [(rigfile.db_to_gain(s - rigfile.VOLUME_FLOOR_DB), rigfile.db_to_gain(s)) for s in sides]
    assert [(m["plugin_name"], m["min_range"], m["max_range"]) for m in section["cc_mappings"]] == [
        (LEFT, round(ends[0][0], 6), round(ends[0][1], 6)), (RIGHT, round(ends[1][0], 6), round(ends[1][1], 6))]
    (snap,) = agent
    assert (snap["low"], snap["high"], snap["right"]) == (
        round(ends[0][0], 6), round(ends[0][1], 6), {"low": round(ends[1][0], 6), "high": round(ends[1][1], 6)})
    binding = midi_listener.parse_bindings(agent).controls[0]
    assert [n for n, _ in binding.snap_at(127)] == [LEFT, RIGHT]
    assert binding.snap_at(0) == ((LEFT, 0.0), (RIGHT, 0.0)), "silent at the heel, both sides"
    assert binding.snap_at(127)[1][1] == pytest.approx(ends[1][1], abs=1e-6)


def test_a_volume_pedal_on_a_hard_panned_channel_maps_the_side_it_is_on_alone():
    section, agent = compile_midi(midi(two(pan=1.0), [{"control": "knob1", "volume": "lead"}]), MPD218)
    assert [m["plugin_name"] for m in section["cc_mappings"]] == [RIGHT]
    assert (agent[0]["low"], agent[0]["high"]) == (0.0, 0.0)


def test_a_volume_pedal_at_the_centre_compiles_as_before():
    section, agent = compile_midi(midi(two(level=-3.0), [{"control": "knob1", "volume": "lead"}]), MPD218)
    assert [m["plugin_name"] for m in section["cc_mappings"]] == [LEFT] and "right" not in agent[0]


def test_a_blend_of_a_panned_channel_blends_each_side_from_its_own_level():
    rig = midi(two(level=-3.0, pan=0.5), [{"control": "knob1", "blend": ["clean", "lead"]}])
    _, (blend,) = compile_midi(rig, MPD218)
    left, right = side_gains(-3.0, 0.5)
    assert blend["levels"] == [round(level_to_gain(0.0), 6), round(left, 6)]
    assert (blend["right_sends"], blend["right_levels"]) == ([None, RIGHT], [None, round(right, 6)])
    binding = midi_listener.parse_bindings([blend]).controls[0]
    sets = dict(binding.blend_at(127))
    assert sets["lead_send"] == pytest.approx(round(left, 6)) and sets[RIGHT] == pytest.approx(round(right, 6))
    assert sets["clean_send"] == 0.0 and list(dict(binding.blend_at(0))) == ["clean_send", "lead_send", RIGHT]
    assert dict(binding.blend_at(0))[RIGHT] == 0.0, "the toe channel's right side silent at the heel too"


def test_a_blend_of_two_at_the_centre_writes_no_right_side():
    _, (blend,) = compile_midi(midi(two(), [{"control": "knob1", "blend": ["clean", "lead"]}]), MPD218)
    assert "right_sends" not in blend and "right_levels" not in blend


@pytest.mark.parametrize("change", [
    {"right": {"low": 0.5}},
    {"right": {"low": 0.9, "high": 0.1}},
    {"right": "lead_send_r"},
])
def test_a_snaps_right_side_that_is_not_one_is_refused(change):
    entry = {"control": "knob1", "cc": 3, "channel": "all", "snap": "lead", "heel": 0, "low": 0.1, "high": 0.8,
             **change}
    with pytest.raises(midi_listener.BindingError, match="right must be the right send's low and high"):
        midi_listener.parse_bindings([entry])


@pytest.mark.parametrize("right_sends, right_levels", [
    ([None, None], [None, None]),
    (["lead_send_r"], [0.5]),
    ([None, "lead_send_r"], [0.5, None]),
    ([None, "lead_send"], [None, 0.5]),
    ([None, "lead_send_r"], [None, 1.5]),
    ([None, "lead_send_r"], None),
])
def test_a_blends_right_side_that_is_not_one_is_refused(right_sends, right_levels):
    entry = {"control": "knob1", "cc": 3, "channel": "all", "blend": ["clean", "lead"],
             "sends": ["clean_send", "lead_send"], "levels": [0.8, 0.8], "curve": midi_listener.BLEND_CURVE,
             "heel": 0, "toe": 127, "right_sends": right_sends, "right_levels": right_levels}
    with pytest.raises(midi_listener.BindingError, match="right_sends and right_levels"):
        midi_listener.parse_bindings([entry])


# --------------------------------------------------------------------------- #
# Switching
# --------------------------------------------------------------------------- #

def test_a_rig_whose_right_send_was_added_live_restarts_on_the_next_switch():
    running = emit_rig(parse_rig(two(level=-3.0)))
    reading = captured(running, {RIGHT: {"parameters": {"gain": 0.5}}})
    plan = rigfile.diff(running, emit_rig(parse_rig(two(level=-6.0))), reading)
    assert isinstance(plan, rigfile.NeedsRestart)
    assert [r.code for r in plan.reasons] == ["drifted"]
    assert "lead_send_r" in plan.reasons[0].detail
    assert isinstance(rigfile.diff(running, emit_rig(parse_rig(two(level=-6.0))), captured(running)),
                      rigfile.SwitchPlan), "without the live add, the same switch is live"


@pytest.mark.parametrize("before, after, codes", [
    ({}, {"pan": 0.5}, {"protected", "properties"}),
    ({"pan": 0.5}, {}, {"protected", "parameter_default"}),
])
def test_a_switch_that_adds_or_takes_away_a_right_send_restarts(before, after, codes):
    running = emit_rig(parse_rig(two(**before)))
    plan = rigfile.diff(running, emit_rig(parse_rig(two(**after))), captured(running))
    assert isinstance(plan, rigfile.NeedsRestart) and {r.code for r in plan.reasons} == codes
    assert any("lead_send_r" in r.detail for r in plan.reasons)


@pytest.mark.parametrize("before, after, steps", [
    ({"pan": 0.5}, {"pan": -0.5, "level": -2.0},
     [("parameter", LEFT, "gain", round(side_gains(-2.0, -0.5)[0], 6)),
      ("parameter", RIGHT, "gain", round(side_gains(-2.0, -0.5)[1], 6))]),
    ({"pan": 0.5, "mute": True}, {"pan": 0.5},
     [("bypass", LEFT, None, False), ("bypass", RIGHT, None, False)]),
    ({}, {"mute": True}, [("bypass", LEFT, None, True)]),
])
def test_a_switch_between_rigs_of_the_same_shape_moves_the_sends_live(before, after, steps):
    running = emit_rig(parse_rig(two(**before)))
    plan = rigfile.diff(running, emit_rig(parse_rig(two(**after))), captured(running))
    assert isinstance(plan, rigfile.SwitchPlan)
    sends = [(s.op, s.args["processor"], s.args.get("parameter"), s.args.get("value", s.args.get("bypassed")))
             for s in plan.steps if s.args.get("processor") in (LEFT, RIGHT)]
    assert sends == steps
