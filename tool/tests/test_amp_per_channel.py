"""An amp per channel (#128, docs/adr/0003-amp-per-channel.md): a channel's own
`amp:` in the rig file, what the compiler makes of it, and the conversions
between one shared amp and an amp on each channel.

The rig-level `amp:` is unchanged: every committed rig compiles as before,
which the before-and-after compare of every committed rig and machine file
showed when this was built (MANIFEST, 2026-12-24); these tests pin the new
form and the rules between the two.
"""

from __future__ import annotations

import copy

import pytest
import yaml
from rig_fixtures import FROZEN, FROZEN_FOUR_INPUTS, FROZEN_TWO_AMPS

from sushi_rig import amp, rigfile
from sushi_rig.rigfile import (
    RigFileError, amp_per_channel, check_rig, emit_rig, load_rig, parse_rig, shared_amp, tuner_channel,
)


def raw(path):
    return yaml.safe_load(path.read_text())


def rig_with(**changes):
    """two-amps.yaml as a mapping, with `changes` applied by a function each."""
    out = raw(FROZEN_TWO_AMPS)
    for change in changes.values():
        change(out)
    return out


def problems_of(document) -> list[str]:
    with pytest.raises(RigFileError) as caught:
        parse_rig(document)
    return caught.value.problems


# --- the names and ports each channel amp is started with ---------------------

def test_a_channel_amp_is_named_after_its_channel():
    assert amp.engine_name("in1-amp") == "Carla-in1-amp"
    assert amp.client_name("in1-amp") == "NAM-in1-amp"


@pytest.mark.parametrize("engine, prefix", [
    ("Carla", "/Carla"),               # today's: /Carla/0/set_parameter_value
    ("Carla-in1-amp", "/Carla_in1_amp"),
    ("Carla-a_b", "/Carla_a_b"),
    ("Carla-x.y", "/Carla_x_y"),
])
def test_an_osc_path_starts_with_the_engine_name_as_carla_makes_it_safe(engine, prefix):
    """Carla answers only a path that starts with its engine's name, each
    character but a letter, a digit or `_` made `_` (measured: a message to
    /Carla/0 was refused by an engine called Carla-in2)."""
    assert amp.osc_prefix(engine) == prefix


def test_channel_amps_take_ports_ten_apart_from_22760_and_never_todays():
    """Carla tries four ports past the one asked for when it is taken, so ten
    apart no amp slides onto another's; and none is the shared amp's 22752."""
    ports = [amp.channel_osc_port(i) for i in range(8)]
    assert ports[:3] == [22760, 22770, 22780]
    for a, b in zip(ports, ports[1:]):
        assert b - a > 4
    assert all(port - 4 > amp.CARLA_OSC_PORT for port in ports)


# --- the rig file ---------------------------------------------------------------

def test_a_channel_may_carry_its_own_amp_and_one_without_is_dry():
    rig = load_rig(FROZEN_TWO_AMPS)
    by_name = {c.name: c for c in rig.channels}
    assert by_name["in1-amp"].amp == {"plugin": "nam", "model": "amp/models/Neve 2.nam",
                                      "parameters": {"Input Lvl": 2.0, "Output Lvl": -3.0, "Quality": 1.0}}
    assert by_name["in2-amp"].amp == {"model": "amp/models/Neve 1.nam"}
    assert by_name["in1-dry"].amp is None
    assert rig.amp is None


def test_a_rig_level_amp_and_a_channel_amp_together_are_refused_by_name():
    document = rig_with(shared=lambda r: r.update(amp={"plugin": "nam", "model": "amp/models/Neve 2.nam"}))
    said = problems_of(document)
    assert len(said) == 1, said
    assert "never both" in said[0] and "in1-amp, in2-amp" in said[0]


@pytest.mark.parametrize("amp_said, expected", [
    ({"model": "m.nam", "gain": 1}, "unknown key 'gain'"),
    ({"model": "m.nam", "plugin": "other"}, "plugin must be one of nam"),
    ({"parameters": {}}, "model must name a .nam file"),
    ({"model": ""}, "model must name a .nam file"),
    ({"model": "m.nam", "parameters": {"Drive": 1}}, "unknown parameter 'Drive'"),
    ({"model": "m.nam", "parameters": {"Input Lvl": "loud"}}, "Input Lvl must be a number"),
    ({"model": "m.nam", "parameters": {"Quality": True}}, "Quality must be a number"),
    ({"model": "m.nam", "parameters": {"Output Lvl": 21}}, "Output Lvl must be from -20 to 20"),
    ({"model": "m.nam", "parameters": [1]}, "parameters must be a mapping"),
    ("m.nam", "amp must be a mapping with a model"),
])
def test_a_channel_amp_that_cannot_be_run_is_refused_with_what_is_wrong(amp_said, expected):
    document = rig_with(bad=lambda r: r["channels"][0].update(amp=amp_said))
    said = problems_of(document)
    assert any(expected in p and "channel 'in1-amp'" in p for p in said), said


def test_an_amped_channel_name_too_long_for_jack_is_refused_and_a_dry_one_is_not():
    long = "a" * (amp.AMP_CHANNEL_NAME_MAX + 1)
    said = problems_of(rig_with(name=lambda r: r["channels"][0].update(name=long)))
    assert any("at most 57 characters" in p for p in said), said
    parse_rig(rig_with(name=lambda r: r["channels"][1].update(name=long)))
    parse_rig(rig_with(name=lambda r: r["channels"][0].update(name="a" * amp.AMP_CHANNEL_NAME_MAX)))


# --- what the compiler makes ----------------------------------------------------

def test_channel_amps_compile_to_amps_with_their_names_ports_and_every_knob():
    config = emit_rig(load_rig(FROZEN_TWO_AMPS))
    assert "_amp" not in config
    assert config["_amps"] == [
        {"channel": "in1-amp", "plugin": "nam", "model": "amp/models/Neve 2.nam",
         "parameters": {"Input Lvl": 2.0, "Output Lvl": -3.0, "Quality": 1.0},
         "engine": "Carla-in1-amp", "client": "NAM-in1-amp", "osc_port": 22760},
        {"channel": "in2-amp", "plugin": "nam", "model": "amp/models/Neve 1.nam",
         "parameters": dict(amp.DEFAULTS),
         "engine": "Carla-in2-amp", "client": "NAM-in2-amp", "osc_port": 22770},
    ]


def test_the_inputs_are_sonnys_layout_and_the_tuner_hears_input_1():
    """In 0 input 1 through its NAM, in 1 input 1 dry, in 2 input 2 through
    its NAM; the tuner at in 7 on input 1 (guitar-in, capture_AUX0 on the
    frozen machine), as it always is (Sonny, 24 Dec)."""
    config = emit_rig(load_rig(FROZEN_TWO_AMPS))
    tracks = {t["name"]: t for t in config["tracks"]}
    first = {name: tracks[name]["inputs"][0]["engine_channel"] for name in ("in1-amp", "in1-dry", "in2-amp")}
    assert first == {"in1-amp": 0, "in1-dry": 1, "in2-amp": 2}
    assert [i["engine_channel"] for i in tracks["tuner"]["inputs"]] == [7]
    assert config["_wiring"]["tuner"]["source"] == "guitar-in"
    assert tuner_channel(load_rig(FROZEN_TWO_AMPS)).name == "in1-amp"


def test_the_tuner_is_on_input_1_even_when_only_input_2_has_an_amp():
    document = rig_with(
        swap=lambda r: (r["channels"][0].pop("amp"),),
    )
    rig = parse_rig(document)
    assert tuner_channel(rig).input == "guitar-in"


def test_a_rig_with_nothing_on_input_1_has_no_tuner_as_today():
    document = rig_with(only2=lambda r: r.update(channels=[r["channels"][2]]))
    rig = parse_rig(document)
    assert tuner_channel(rig) is None
    assert "tuner" not in {t["name"] for t in emit_rig(rig)["tracks"]}


def test_sonnys_four_channel_layout_is_refused_for_its_outputs_alone_until_400():
    with pytest.raises(RigFileError) as caught:
        load_rig(FROZEN_FOUR_INPUTS)
    assert len(caught.value.problems) == 1, caught.value.problems
    assert "4 channels need 10 outputs" in caught.value.problems[0]


def test_read_amps_gives_one_shape_for_both_forms():
    shared = {"_amp": {"plugin": "nam", "model": "m.nam", "parameters": {"Input Lvl": 1.0}}}
    assert amp.read_amps(shared) == [{"plugin": "nam", "model": "m.nam", "parameters": {"Input Lvl": 1.0},
                                      "channel": None, "engine": "Carla", "client": "NAM", "osc_port": 22752}]
    config = emit_rig(load_rig(FROZEN_TWO_AMPS))
    assert amp.read_amps(config) == config["_amps"]
    assert amp.read_amps({}) == []
    assert amp.read_amps({**config, **shared}) == config["_amps"]


def test_a_channel_amp_is_prepared_to_run_not_refused(tmp_path):
    """Refused at the start while nothing ran channel amps (part 2); part 3
    starts a Carla for each (test_amp_channels_run.py), so `prepare` gives
    one per channel, and none for the shared amp."""
    import json

    config = tmp_path / "config.json"
    config.write_text(json.dumps(emit_rig(load_rig(FROZEN_TWO_AMPS))))
    (tmp_path / "amp" / "models").mkdir(parents=True)
    for name in ("Neve 1.nam", "Neve 2.nam"):
        (tmp_path / "amp" / "models" / name).write_text(json.dumps({"architecture": "WaveNet", "sample_rate": 48000,
                                                                    "config": {}, "weights": []}))
    out = amp.prepare(config, tmp_path, tmp_path / "runtime", base=tmp_path / "absent.qpwgraph")
    assert [a["child"] for a in out["amps"]] == ["amp-in1-amp", "amp-in2-amp"] and "project" not in out


# --- converting between the two forms -------------------------------------------

def _two_on_guitar():
    """Two channels on guitar-in behind one shared amp, as six committed rigs
    are: two-amps.yaml's two channels on input 1, with in1-amp's amp made the
    rig's. Built here, since no frozen rig has that shape and no test reads
    config/rigs/ for one."""
    document = raw(FROZEN_TWO_AMPS)
    document["channels"] = [c for c in document["channels"] if c["input"] == "guitar-in"]
    document["amp"] = document["channels"][0].pop("amp")
    parse_rig(document)  # a rig as it stands
    return document


def test_amp_per_channel_copies_the_shared_amp_and_its_knobs_to_each_channel_that_heard_it():
    before = _two_on_guitar()
    kept = copy.deepcopy(before)
    after, notes = amp_per_channel(before)
    assert before == kept  # pure
    assert "amp" not in after
    hearing = [c for c in after["channels"] if c["input"] == "guitar-in"]
    assert len(hearing) == 2 and all(c["amp"] == before["amp"] for c in hearing)
    assert any("2 amps where there was one" in n and "CPU" in n for n in notes), notes
    compiled = emit_rig(parse_rig(after))
    assert [a["model"] for a in compiled["_amps"]] == [before["amp"]["model"]] * 2
    for entry in compiled["_amps"]:
        for name, value in (before["amp"].get("parameters") or {}).items():
            assert entry["parameters"][name] == pytest.approx(value)


def test_shared_amp_takes_it_back_to_exactly_the_file_it_came_from():
    before = _two_on_guitar()
    there, _ = amp_per_channel(before)
    back, notes = shared_amp(there)
    assert back == before
    assert notes == [f"the shared amp has {there['channels'][0]['name']}'s model and settings"]


def test_shared_amp_keeps_the_first_channels_settings_and_says_whose_are_dropped():
    there, _ = amp_per_channel(_two_on_guitar())
    second = [c for c in there["channels"] if "amp" in c][1]
    second["amp"] = {**second["amp"], "parameters": {"Input Lvl": 5.0}}
    back, notes = shared_amp(there)
    first = [c for c in there["channels"] if "amp" in c][0]
    assert back["amp"] == first["amp"]
    assert any(second["name"] in n and "not kept" in n for n in notes), notes


def test_shared_amp_refuses_amps_on_two_inputs_and_keeps_a_dry_channel_dry():
    """two-amps.yaml has amps on input 1 and input 2, which one shared NAM
    can't take at once; with input 2's dry, in1-dry is written amp: none."""
    with pytest.raises(RigFileError) as caught:
        shared_amp(raw(FROZEN_TWO_AMPS))
    assert any("on 'guitar-in' and 'vocal-in'" in p and "the shared amp would be on 'guitar-in'" in p
               and "may not use the same shared amp" in p and "an amp per channel for a second amped input" in p
               for p in caught.value.problems), caught.value.problems
    document = raw(FROZEN_TWO_AMPS)
    document["channels"][2].pop("amp")
    back, notes = shared_amp(document)
    by_name = {c["name"]: c for c in back["channels"]}
    assert by_name["in1-dry"]["amp"] == "none" and "amp" not in by_name["in1-amp"]
    assert any("in1-dry: amp: none" in n for n in notes), notes
    assert emit_rig(parse_rig(back))["_amp_dry"] == ["in1-dry"]


def test_amp_per_channel_refuses_with_nothing_to_convert():
    with pytest.raises(RigFileError, match="no shared amp"):
        amp_per_channel(raw(FROZEN_TWO_AMPS))
    document = _two_on_guitar()
    for channel in document["channels"]:
        channel["input"] = "vocal-in"
    with pytest.raises(RigFileError, match="no channel is on 'guitar-in'"):
        amp_per_channel(document)


def test_check_rig_names_both_forms_for_a_rig_built_without_parse():
    rig = load_rig(FROZEN_TWO_AMPS)
    import dataclasses

    both = dataclasses.replace(rig, amp={"plugin": "nam", "model": "m.nam"})
    assert any("never both" in p for p in check_rig(both))
    assert rigfile.check_rig(rig) == []


# --- amp: none, no amp on a channel in either form (Sonny, 24 Dec) -------------

def _shared_with_one_dry():
    """in1-amp and in1-dry both on input 1 behind one shared amp, in1-dry
    opted out with amp: none; in2-amp on input 2, dry, as any channel off the
    shared amp's input is."""
    document = raw(FROZEN_TWO_AMPS)
    document["amp"] = document["channels"][0].pop("amp")
    document["channels"][2].pop("amp")
    document["channels"][1]["amp"] = "none"
    return document


def test_amp_none_parses_as_no_amp_and_compiles_to_the_dry_list():
    rig = parse_rig(_shared_with_one_dry())
    by_name = {c.name: c for c in rig.channels}
    assert by_name["in1-dry"].no_amp and by_name["in1-dry"].amp is None
    assert not by_name["in1-amp"].no_amp
    config = emit_rig(rig)
    assert config["_amp_dry"] == ["in1-dry"]
    assert config["_amp"] == rig.amp


def _amp_patchbay_of(document, tmp_path):
    """What amp.prepare wires for `document` on the frozen machine file."""
    import json

    from rig_fixtures import FROZEN_MACHINE

    from sushi_rig.machine import MachineSpec
    from sushi_rig.patchbay import parse_patchbay, patchbay_for
    from sushi_rig.rigfile import compile_rig

    rig = parse_rig(document)
    config = emit_rig(rig)
    model = tmp_path / rig.amp["model"]
    model.parent.mkdir(parents=True)
    model.write_text(json.dumps({"architecture": "WaveNet", "sample_rate": 48000,
                                 "config": {"layers": [{"channels": 8}]}, "weights": [0.0] * 10}))
    base = tmp_path / "rig.qpwgraph"
    base.write_text(patchbay_for(compile_rig(rig)[0], MachineSpec.load(FROZEN_MACHINE), None)[0])
    (tmp_path / "config.json").write_text(json.dumps(config))
    out = amp.prepare(tmp_path / "config.json", tmp_path, tmp_path / "run", base=base,
                      machine_file=FROZEN_MACHINE)
    assert not out.get("warnings"), out.get("warnings")
    inputs = {t["name"]: [f"sushi:audio_input_{i['engine_channel']}" for i in t["inputs"]]
              for t in config["tracks"]}
    return parse_patchbay(out["patchbay"].read_text()), inputs


def test_a_channel_with_amp_none_takes_the_socket_dry_and_the_rest_stay_behind_the_nam(tmp_path):
    links, inputs = _amp_patchbay_of(_shared_with_one_dry(), tmp_path)
    socket = "Audient iD14:capture_AUX0"
    feeding = {}
    for link in links:
        feeding.setdefault(link.in_port, set()).add(link.out_port)
    for port in inputs["in1-dry"]:
        assert feeding[port] == {socket}, (port, feeding.get(port))
    for port in inputs["in1-amp"]:
        assert feeding[port] == {amp.AMP_OUTPUT}, (port, feeding.get(port))
    for port in inputs["tuner"]:
        assert feeding[port] == {socket}
    assert feeding[amp.AMP_INPUT] == {socket}
    assert amp.AMP_OUTPUT not in {o for p in inputs["in1-dry"] + inputs["in2-amp"] for o in feeding[p]}


def test_without_amp_none_every_channel_on_the_socket_is_behind_the_nam(tmp_path):
    """The same rig with in1-dry's amp: none taken out: today's rule."""
    document = _shared_with_one_dry()
    document["channels"][1].pop("amp")
    links, inputs = _amp_patchbay_of(document, tmp_path)
    for port in inputs["in1-dry"] + inputs["in1-amp"]:
        assert {link.out_port for link in links if link.in_port == port} == {amp.AMP_OUTPUT}
    assert "_amp_dry" not in emit_rig(parse_rig(document))


def test_amp_none_changes_nothing_compiled_on_a_rig_with_no_amp_or_off_the_shared_amps_input():
    """Accepted, and ignored where it can say nothing: with no amp anywhere a
    channel is dry already, and so is one off the shared amp's input."""
    no_amp = raw(FROZEN_TWO_AMPS)
    for channel in no_amp["channels"]:
        channel.pop("amp", None)
    marked = copy.deepcopy(no_amp)
    for channel in marked["channels"]:
        channel["amp"] = "none"
    assert emit_rig(parse_rig(marked)) == emit_rig(parse_rig(no_amp))

    shared = _shared_with_one_dry()
    off_input = copy.deepcopy(shared)
    off_input["channels"][2]["amp"] = "none"
    assert emit_rig(parse_rig(off_input)) == emit_rig(parse_rig(shared))


def test_amp_none_beside_channel_amps_is_a_dry_channel():
    document = raw(FROZEN_TWO_AMPS)
    plain = emit_rig(parse_rig(document))
    document["channels"][1]["amp"] = "none"
    assert emit_rig(parse_rig(document)) == plain
    assert "_amp_dry" not in plain


def test_a_shared_amp_no_channel_hears_is_refused():
    document = _shared_with_one_dry()
    document["channels"][0]["amp"] = "none"
    said = problems_of(document)
    assert len(said) == 1 and "heard by no channel" in said[0] and "in1-amp, in1-dry" in said[0], said


@pytest.mark.parametrize("value", [None, False, "None", "off", ""])
def test_anything_but_amp_none_or_a_mapping_is_refused_and_names_none(value):
    document = _shared_with_one_dry()
    document["channels"][1]["amp"] = value
    said = problems_of(document)
    assert any("or none for no amp on this channel" in p for p in said), said


def test_conversions_keep_amp_none_dry_both_ways():
    shared = _shared_with_one_dry()
    there, _ = amp_per_channel(shared)
    by_name = {c["name"]: c for c in there["channels"]}
    assert by_name["in1-amp"]["amp"] == shared["amp"]
    assert by_name["in1-dry"]["amp"] == "none"
    assert "amp" not in by_name["in2-amp"]
    assert [a["channel"] for a in emit_rig(parse_rig(there))["_amps"]] == ["in1-amp"]
    back, _ = shared_amp(there)
    assert back == shared


@pytest.mark.parametrize("change", ["opt out", "an amp per channel"])
def test_the_live_switch_does_not_change_what_an_amp_feeds_and_says_why(change):
    """Which links go through which NAM is the patchbay's, loaded with the
    rig, so a change to `_amp_dry` or to which channels have amps of their
    own is a reload, each said (#128 part 4, `_channel_amps_plan`): never a
    live switch that leaves the links as they were."""
    from sushi_rig.rigfile import NeedsRestart, diff

    shared = _shared_with_one_dry()
    shared["channels"][1].pop("amp")
    running = emit_rig(parse_rig(shared))
    if change == "opt out":
        shared["channels"][1]["amp"] = "none"
        nxt = emit_rig(parse_rig(shared))
    else:
        nxt = emit_rig(parse_rig(amp_per_channel(shared)[0]))
    plan = diff(running, nxt)
    assert isinstance(plan, NeedsRestart)
    said = " / ".join(f"{r.code}: {r.detail}" for r in plan.reasons)
    if change == "opt out":
        assert "amp: the channels that take the shared amp's socket dry are" in said, said
    else:
        assert "amp: channel in1-amp has an amp of its own in the next rig" in said, said
        assert "amp: the running rig has an amp and the next has none" in said, said


# --- the shared amp's input (Sonny, 24 Dec) ---------------------------------------

def _shared_on_input_2():
    """The shared amp on vocal-in (iD14 input 2 on the frozen machine), in
    front of in2-amp; in1-amp and in1-dry on input 1, dry."""
    document = raw(FROZEN_TWO_AMPS)
    document["amp"] = {**document["channels"][0].pop("amp"), "input": "vocal-in"}
    document["channels"][2].pop("amp")
    return document


def test_the_shared_amp_can_sit_on_another_input_and_the_tuner_stays_on_input_1(tmp_path):
    document = _shared_on_input_2()
    rig = parse_rig(document)
    config = emit_rig(rig)
    assert config["_amp"]["input"] == "vocal-in"
    assert tuner_channel(rig).input == "guitar-in"
    links, inputs = _amp_patchbay_of(document, tmp_path)
    feeding = {}
    for link in links:
        feeding.setdefault(link.in_port, set()).add(link.out_port)
    assert feeding[amp.AMP_INPUT] == {"Audient iD14:capture_AUX1"}
    for port in inputs["in2-amp"]:
        assert feeding[port] == {amp.AMP_OUTPUT}, (port, feeding.get(port))
    for port in inputs["in1-amp"] + inputs["in1-dry"] + inputs["tuner"]:
        assert feeding[port] == {"Audient iD14:capture_AUX0"}, (port, feeding.get(port))


def test_amp_none_opts_out_of_the_shared_amp_on_its_own_input_only():
    document = _shared_on_input_2()
    document["channels"][1]["amp"] = "none"   # in1-dry, on input 1: the amp isn't there
    assert "_amp_dry" not in emit_rig(parse_rig(document))
    document["channels"].append({"name": "in2-dry", "input": "vocal-in", "width": "mono", "amp": "none",
                                 "chain": [{"name": "in2_delay", "uri": "http://drobilla.net/plugins/mda/Delay"}]})
    document["channels"].pop(1)
    assert emit_rig(parse_rig(document))["_amp_dry"] == ["in2-dry"]
    document["channels"][1]["amp"] = "none"
    assert any("every channel on 'vocal-in'" in p for p in problems_of(document))


@pytest.mark.parametrize("value", [None, "", 2, ["guitar-in", "vocal-in"]])
def test_a_shared_amp_input_that_is_not_one_role_is_refused(value):
    document = _shared_on_input_2()
    document["amp"]["input"] = value
    assert any("amp: input must name the one role" in p for p in problems_of(document))


def test_conversions_carry_the_shared_amps_input_both_ways():
    shared = _shared_on_input_2()
    there, _ = amp_per_channel(shared)
    by_name = {c["name"]: c for c in there["channels"]}
    assert "input" not in by_name["in2-amp"]["amp"]
    assert {k: v for k, v in shared["amp"].items() if k != "input"} == by_name["in2-amp"]["amp"]
    assert "amp" not in by_name["in1-amp"] and "amp" not in by_name["in1-dry"]
    back, notes = shared_amp(there)
    assert back == shared
    assert any("it sits on 'vocal-in'" in n for n in notes), notes


def test_a_save_and_a_take_keep_the_shared_amps_input():
    """`write_amp` rewrites the amp from the listener's model and values; the
    role is the rig's, and stays."""
    config = emit_rig(parse_rig(_shared_on_input_2()))
    out = amp.write_amp(copy.deepcopy(config), "amp/models/Other.nam", {"Input Lvl": 1.0})
    assert out["_amp"]["input"] == "vocal-in" and out["_amp"]["model"] == "amp/models/Other.nam"
    assert "input" not in amp.write_amp({}, "m.nam", {})["_amp"]


# --- synth channels (#286) ---------------------------------------------------------

@pytest.mark.parametrize("value", [{"model": "amp/models/Neve 1.nam"}, "none"])
def test_a_synth_channel_takes_no_amp(value):
    from rig_fixtures import FROZEN_SYNTH_RIG

    document = raw(FROZEN_SYNTH_RIG)
    synth = next(c for c in document["channels"] if c.get("input") == "midi")
    synth["amp"] = value
    said = problems_of(document)
    assert len(said) == 1, said
    assert f"channel {synth['name']!r}" in said[0] and "an amp: only on an audio channel" in said[0]


def test_the_shared_amp_cannot_sit_on_midi():
    document = _shared_on_input_2()
    document["amp"]["input"] = "midi"
    assert any("amp: input must be an audio role" in p for p in problems_of(document))


# --- #417's review ---------------------------------------------------------------

@pytest.mark.parametrize("role", ["vocal_in", "monitor-out", "guitar-in-2"])
def test_a_shared_amp_input_no_channel_plays_from_is_refused_at_compile(role):
    """H1: a typo (`vocal_in`) or an output role compiled, and the amp went
    in front of input 1 by position, in silence."""
    document = _shared_on_input_2()
    document["amp"]["input"] = role
    said = [p for p in problems_of(document) if f"input: {role!r}" in p]
    assert len(said) == 1 and "no channel plays from" in said[0] and "'guitar-in', 'vocal-in'" in said[0], said


def test_an_explicit_guitar_in_is_no_change():
    document = _two_on_guitar()
    document["amp"]["input"] = "guitar-in"
    config = emit_rig(parse_rig(document))
    assert config["_amp"]["input"] == "guitar-in"


def _prepared_on(tmp_path, role):
    """`amp.prepare` for the shared amp on input 2, its config's role then
    set to `role` by hand, as a hand-edited config might."""
    import json

    from rig_fixtures import FROZEN_MACHINE

    _amp_patchbay_of(_shared_on_input_2(), tmp_path)
    config = json.loads((tmp_path / "config.json").read_text())
    config["_amp"]["input"] = role
    (tmp_path / "config.json").write_text(json.dumps(config))
    out = amp.prepare(tmp_path / "config.json", tmp_path, tmp_path / "run", base=tmp_path / "rig.qpwgraph",
                      machine_file=FROZEN_MACHINE)
    from sushi_rig.patchbay import parse_patchbay

    return out, parse_patchbay(out["patchbay"].read_text()), parse_patchbay((tmp_path / "rig.qpwgraph").read_text())


@pytest.mark.parametrize("role, why", [("vocal_in", "gives 'vocal_in' 0 ports"),
                                       ("monitor-out", "gives 'monitor-out' 2 ports")])
def test_a_shared_amp_on_a_role_that_is_not_one_port_is_never_wired_by_position(tmp_path, capsys, role, why):
    """H1: no positional fallback off the guitar's role. The patchbay is the
    base's, every channel dry and nothing through NAM, and the start says
    THE AMP IS NOT WIRED with the reason."""
    out, links, base = _prepared_on(tmp_path, role)
    pairs = {(l.out_port, l.in_port) for l in links}
    assert pairs == {(l.out_port, l.in_port) for l in base}, "the base patchbay, unchanged"
    assert not any(amp.AMP_NODE in (l.out_port + l.in_port) for l in links)
    [warning] = out["warnings"]
    assert warning.startswith("THE AMP IS NOT WIRED") and f"sits on {role!r}" in warning and why in warning
    assert "input position" not in capsys.readouterr().err


def test_the_guitars_role_alone_still_falls_back_by_position_and_says_so(tmp_path, capsys):
    from sushi_rig.amp import role_port

    port, why = role_port(tmp_path, tmp_path / "absent.yaml", "vocal-in")
    assert port is None and "no machine file" in why
    assert amp.guitar_port(tmp_path, tmp_path / "absent.yaml") is None
    assert "first input" in capsys.readouterr().err


def test_a_channel_amp_on_a_stereo_channel_is_refused():
    """L6: NAM is mono."""
    document = raw(FROZEN_TWO_AMPS)
    document["channels"][0]["width"] = "stereo"
    said = [p for p in problems_of(document) if "only on a mono channel" in p]
    assert len(said) == 1 and "'in1-amp'" in said[0] and "stereo" in said[0], said


@pytest.mark.parametrize("change, said", [
    (lambda a: a.setdefault("parameters", {}).__setitem__("Input Lvl", 30), "Input Lvl must be from"),
    (lambda a: a.setdefault("parameters", {}).__setitem__("Gain", 1.0), "unknown parameter 'Gain'"),
    (lambda a: a.pop("model"), "model must name a .nam file"),
])
def test_the_rig_amps_knobs_are_refused_at_compile_as_a_channel_amps_are(change, said):
    """#417's review, M4, as a follow-up (#128 part 4): a rig amp whose knobs
    a channel's amp may not have is refused when the rig is compiled. A rig
    amp with no model is the run's to say, as before: it starts none."""
    document = _two_on_guitar()
    change(document["amp"])
    if said.startswith("model"):
        assert not [p for p in problems_of_or_none(document) if p.startswith("rig: amp:")]
        return
    assert any(p.startswith("rig: amp: ") and said in p for p in problems_of(document)), problems_of(document)


def problems_of_or_none(document) -> list[str]:
    try:
        parse_rig(document)
    except RigFileError as exc:
        return exc.problems
    return []


@pytest.mark.parametrize("change, said", [
    (lambda a: a.setdefault("parameters", {}).__setitem__("Input Lvl", 30), "Input Lvl must be from"),
    (lambda a: a.setdefault("parameters", {}).__setitem__("Gain", 1.0), "unknown parameter 'Gain'"),
    (lambda a: a.pop("model"), "model must name a .nam file"),
])
def test_amp_per_channel_refuses_a_shared_amp_the_compiler_would_refuse_in_a_channel(change, said):
    """M4: it copied them into channel amps the compiler then refused. The
    rig-level amp itself is still checked where it was, by the fixtures'
    `valid` (test_rig_fixtures.py pins those messages), not at compile."""
    document = _two_on_guitar()
    change(document["amp"])
    with pytest.raises(RigFileError) as caught:
        amp_per_channel(document)
    assert any(p.startswith("the shared amp: amp: ") and said in p for p in caught.value.problems)


def _amps_checked(rigs) -> int:
    checked = 0
    for path in rigs:
        document = yaml.safe_load(path.read_text())
        if isinstance(document, dict) and document.get("kind") == "rig" and isinstance(document.get("amp"), dict):
            checked += 1
            stated = {k: v for k, v in document["amp"].items() if k != "input"}
            assert amp.amp_problems("rig", stated) == [], path.name
    return checked


def test_every_frozen_rig_amp_passes_the_knob_check():
    """M4's condition, for a compile-time check of the rig-level amp: every
    rig file's amp would pass a channel amp's check."""
    from rig_fixtures import frozen_files

    assert _amps_checked([p for p in frozen_files() if p.suffix == ".yaml"]) >= 5


@pytest.mark.rig_setup
def test_every_committed_rig_amp_passes_the_knob_check():
    """The same of the rigs in config/rigs/, Sonny's, which change with every save."""
    from rig_fixtures import committed

    assert _amps_checked(committed()) >= 1


def test_shared_amp_refuses_different_models_unless_told_which_to_keep():
    """M5: the second channel's model was dropped in silence."""
    there, _ = amp_per_channel(_two_on_guitar())
    first, second = [c for c in there["channels"] if "amp" in c][:2]
    second["amp"] = {**second["amp"], "model": "amp/models/Other.nam"}
    with pytest.raises(RigFileError) as caught:
        shared_amp(there)
    [said] = caught.value.problems
    assert "different models" in said and "Other.nam" in said and "(keep)" in said
    back, notes = shared_amp(there, keep=second["name"])
    assert back["amp"] == second["amp"]
    assert any(f"{first['name']}'s ({first['amp']['model']})" in n and "not kept" in n for n in notes), notes
    assert any(first["name"] in n and "settings differed" in n for n in notes), notes
    with pytest.raises(RigFileError, match="keep: 'nope' is not an amped channel"):
        shared_amp(there, keep="nope")


def test_a_stated_guitar_in_comes_back_when_the_caller_says_it_was_stated():
    """L2: the channel amps keep no record of it."""
    before = _two_on_guitar()
    before["amp"]["input"] = "guitar-in"
    there, _ = amp_per_channel(before)
    assert shared_amp(there)[0]["amp"] == {k: v for k, v in before["amp"].items() if k != "input"}
    assert shared_amp(there, state_input=True)[0] == before


def test_write_amp_with_no_model_takes_out_every_form_of_amp():
    """L3."""
    config = {"_amp": {"model": "m"}, "_amps": [{"channel": "a"}], "_amp_dry": ["b"], "tracks": []}
    assert amp.write_amp(config, None, {}) == {"tracks": []}


def test_the_both_forms_refusal_names_the_shared_amps_own_input():
    """L1."""
    document = _shared_on_input_2()
    document["channels"][0]["amp"] = {"model": "amp/models/Neve 1.nam"}
    [said] = [p for p in problems_of(document) if "never both" in p]
    assert "the guitar's input" not in said and "on its input (its input:" in said


def test_add_amp_and_the_doctor_see_channel_amps(tmp_path):
    """L5: Add amp offered to a rig with channel amps was a dead button.
    L4: the doctor's model list had none of their models."""
    from sushi_rig import doctor, rigedit

    document = raw(FROZEN_TWO_AMPS)
    assert rigedit.has_amp(document)
    for channel in document["channels"]:
        channel.pop("amp", None)
    assert not rigedit.has_amp(document)
    document["channels"][0]["amp"] = "none"
    assert not rigedit.has_amp(document)

    import shutil

    (tmp_path / "config" / "rigs").mkdir(parents=True)
    shutil.copy(FROZEN_TWO_AMPS, tmp_path / "config" / "rigs" / "two-amps.yaml")
    library = tmp_path / "amp" / "models"
    library.mkdir(parents=True)
    (library / "Neve 1.nam").write_text("{}")
    models = doctor._models(tmp_path)
    by_name = {m.name: m for m in models}
    assert by_name["Neve 2.nam"].error == "the file is not there", by_name
    assert by_name["Neve 2.nam"].used_by == ("two-amps",)
    assert by_name["Neve 1.nam"].used_by == ("two-amps",), by_name["Neve 1.nam"]


def _frozen_rig_files():
    from rig_fixtures import FROZEN_AMPS, frozen_files

    out = []
    for path in frozen_files():
        if path.suffix != ".yaml" or path.parent == FROZEN_AMPS:
            continue
        document = yaml.safe_load(path.read_text())
        if isinstance(document, dict) and document.get("kind") == "rig":
            out.append(path)
    return out


def test_every_frozen_rig_compiles_its_amp_exactly_as_before_and_no_channel_amp():
    """M1: existing rigs unchanged, as a committed guard. A compiler that
    wrote `_amps: []` into every config passed the whole gate; this is the
    assertion that would have caught it, until Lane 7's per-pair checksums
    (#416) land and take over."""
    from rig_fixtures import compiled

    rigs = _frozen_rig_files()
    assert len(rigs) >= 10, [p.name for p in rigs]
    with_amp = 0
    for path in rigs:
        config = compiled(path)
        document = yaml.safe_load(path.read_text())
        assert amp.AMPS_KEY not in config and amp.DRY_KEY not in config, path.name
        if "amp" in document and document["amp"] is not None:
            with_amp += 1
            assert config[amp.CONFIG_KEY] == document["amp"], path.name
        else:
            assert amp.CONFIG_KEY not in config, path.name
    assert with_amp >= 5, with_amp


def _probe_names(document, tmp_path, **kwargs):
    from sushi_rig.cli import _shared_amp_of
    from sushi_rig.probes import plan_probes
    from sushi_rig.rigfile import compile_rig

    path = tmp_path / "r.yaml"
    path.write_text(yaml.safe_dump(document))
    asked = _shared_amp_of(path)
    plan = plan_probes(compile_rig(parse_rig(document))[0], amp=True, **asked)
    return asked, plan


def _via(plan) -> set[str]:
    """The tracks planned through the amp, probed or said not to be."""
    said = [p.name for p in plan.points] + [n.split(":")[0] for n in plan.not_checked]
    return {name.split(" via amp")[0] for name in said if " via amp" in name}


def test_the_probes_put_the_shared_amp_on_its_own_role(tmp_path):
    """M2: a valid shared amp on vocal-in raised ProbeError, the probes
    looking for it on guitar-in."""
    asked, plan = _probe_names(_shared_on_input_2(), tmp_path)
    assert asked == {"amp_role": "vocal-in", "amp_dry": []}
    [amp_point] = [p for p in plan.points if p.name == "amp"]
    assert amp_point.beside == "vocal-in"
    # The frozen machine's 8 outputs leave no room for a probe track, so
    # each "via amp" is said, not probed: what matters is whose it is.
    assert _via(plan) == {"in2-amp"}


def test_the_probes_leave_an_amp_none_channel_dry(tmp_path):
    """M2: the dry channel was planned "via amp"."""
    document = _two_on_guitar()
    document["channels"][1]["amp"] = "none"
    asked, plan = _probe_names(document, tmp_path)
    dry = document["channels"][1]["name"]
    assert asked == {"amp_role": "guitar-in", "amp_dry": [dry]}
    assert _via(plan) == {document["channels"][0]["name"]}


def test_the_guitars_positional_fallback_is_one_of_the_starts_warnings(tmp_path, capsys):
    """#417's re-review: where the machine file gives guitar-in other than
    one port, the fallback to Sushi's first input was said on stderr alone,
    which neither `up`'s warnings nor the agent's answer carry. Without a
    machine file it stays on stderr alone, as it was."""
    import json

    import yaml as _yaml

    from rig_fixtures import FROZEN_MACHINE

    _amp_patchbay_of(_two_on_guitar(), tmp_path)
    machine = _yaml.safe_load(FROZEN_MACHINE.read_text())
    machine["roles"]["guitar-in"] = {"ports": ["Audient iD14:capture_AUX0", "Audient iD14:capture_AUX2"]}
    two = tmp_path / "two.yaml"
    two.write_text(_yaml.safe_dump(machine))
    out = amp.prepare(tmp_path / "config.json", tmp_path, tmp_path / "run", base=tmp_path / "rig.qpwgraph",
                      machine_file=two)
    [warning] = out["warnings"]
    assert warning.startswith("THE AMP IS WIRED BY POSITION: two.yaml gives 'guitar-in' 2 ports, and NAM has one input")
    assert "input position" in capsys.readouterr().err
    assert json.loads((tmp_path / "config.json").read_text())["_amp"]
    out = amp.prepare(tmp_path / "config.json", tmp_path, tmp_path / "run2", base=tmp_path / "rig.qpwgraph",
                      machine_file=tmp_path / "absent.yaml")
    assert not any(w.startswith("THE AMP IS WIRED BY POSITION") for w in out["warnings"])


def test_a_machine_with_no_guitar_port_leaves_the_shared_amp_unwired_not_wired_by_position(tmp_path, capsys):
    """#128 part 4's review, L1a: with no port for guitar-in, Sushi's first
    input is another role's (a vocal's, on a vocal-only rig), and the
    positional fallback put NAM in front of it. Now it is left unwired and
    said, as a shared amp on another role is; nothing says it was wired by
    position."""
    import yaml as _yaml

    from rig_fixtures import FROZEN_MACHINE

    _amp_patchbay_of(_two_on_guitar(), tmp_path)
    machine = _yaml.safe_load(FROZEN_MACHINE.read_text())
    del machine["roles"]["guitar-in"]
    none = tmp_path / "none.yaml"
    none.write_text(_yaml.safe_dump(machine))
    out = amp.prepare(tmp_path / "config.json", tmp_path, tmp_path / "run", base=tmp_path / "rig.qpwgraph",
                      machine_file=none)
    assert out["patchbay"].read_text() == (tmp_path / "rig.qpwgraph").read_text(), "no NAM put in by position"
    [warning] = out["warnings"]
    assert warning.startswith("THE AMP IS NOT WIRED"), warning
    assert "none.yaml gives 'guitar-in' 0 ports" in warning and "not put in front of it by position" in warning
    assert "input position" not in capsys.readouterr().err


def test_the_positional_fallback_says_the_guitars_second_port_stays_dry(tmp_path):
    """L1b: NAM has one input, so with two guitar ports only what feeds
    Sushi's first input goes through it; the warning says the second stays
    dry rather than leaving a stereo channel's right half to be found dry by
    ear."""
    import yaml as _yaml

    from rig_fixtures import FROZEN_MACHINE

    _amp_patchbay_of(_two_on_guitar(), tmp_path)
    machine = _yaml.safe_load(FROZEN_MACHINE.read_text())
    machine["roles"]["guitar-in"] = {"ports": ["Audient iD14:capture_AUX0", "Audient iD14:capture_AUX2"]}
    two = tmp_path / "two.yaml"
    two.write_text(_yaml.safe_dump(machine))
    out = amp.prepare(tmp_path / "config.json", tmp_path, tmp_path / "run", base=tmp_path / "rig.qpwgraph",
                      machine_file=two)
    [warning] = out["warnings"]
    assert "the second port stays dry" in warning and "plays its second half without the amp" in warning


# --- the live switch and channel amps (#128 part 4) ------------------------------

def _amps_config(**entries):
    return {"tracks": [], "_amps": [{"channel": c, "plugin": "nam", "model": f"amp/models/{c}.nam",
                                     "parameters": p, "engine": f"Carla-{c}", "client": f"NAM-{c}",
                                     "osc_port": 22760 + 10 * i}
                                    for i, (c, p) in enumerate(entries.items())]}


def _channel_plan(running, nxt, sent=None, **kwargs):
    from sushi_rig.rigfile import _channel_amps_plan

    steps, reasons = _channel_amps_plan(running, nxt, sent, **kwargs)
    return [s.as_dict() for s in steps], [f"{r.code}: {r.detail}" for r in reasons]


def test_a_channel_amps_changed_level_is_a_step_on_that_channel_alone():
    running = _amps_config(a={"Input Lvl": 0.0, "Output Lvl": 0.0}, b={"Output Lvl": 1.0})
    nxt = _amps_config(a={"Input Lvl": 0.0, "Output Lvl": 30.0}, b={"Output Lvl": 1.0})
    assert _channel_plan(running, nxt) == (
        [{"op": "channel_amp", "channel": "a", "name": "Output Lvl", "value": 20.0}], [])


def test_what_was_last_sent_a_channel_amp_is_what_its_next_levels_are_compared_with():
    running = _amps_config(a={"Output Lvl": 0.0})
    nxt = _amps_config(a={"Output Lvl": 0.0})
    sent = {"a": {"parameters": {"Input Lvl": None, "Output Lvl": 5.0, "Quality": None}}}
    assert _channel_plan(running, nxt, sent) == (
        [{"op": "channel_amp", "channel": "a", "name": "Output Lvl", "value": 0.0}], [])


@pytest.mark.parametrize("nxt, said", [
    (_amps_config(a={"Output Lvl": 0.0}, b={}), "channel b has an amp of its own in the next rig"),
    (_amps_config(), "channel a has no amp of its own in the next rig"),
    ({**_amps_config(a={"Output Lvl": 0.0}), "_amp_dry": ["c"]}, "take the shared amp's socket dry"),
    (_amps_config(a={}), "channel a's own amp: the next rig leaves amp parameter Output Lvl unstated"),
])
def test_what_a_channel_amp_switch_cannot_do_live_is_a_restart_that_says_which(nxt, said):
    steps, reasons = _channel_plan(_amps_config(a={"Output Lvl": 0.0}), nxt)
    assert steps == [] and any(said in r for r in reasons), reasons
    assert all(r.startswith("amp: ") for r in reasons)


def test_a_channel_amps_model_change_is_a_restart_naming_the_channel():
    running = _amps_config(a={"Output Lvl": 0.0})
    nxt = copy.deepcopy(running)
    nxt["_amps"][0]["model"] = "amp/models/other.nam"
    steps, reasons = _channel_plan(running, nxt)
    assert steps == [] and reasons == [
        "amp: channel a's own amp: the amp's model 'amp/models/a.nam' becomes 'amp/models/other.nam'"]


def test_a_run_with_no_amp_has_no_channel_amp_steps_or_reasons():
    assert _channel_plan(_amps_config(a={"Output Lvl": 0.0}), _amps_config(), off=True) == ([], [])
