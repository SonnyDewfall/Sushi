"""The amp that runs outside Sushi, and how it travels in a config.

None of this needs Carla, NAM or audio hardware. What it pins is the knowledge
that was established empirically against the real thing — Carla's plugin and
parameter numbering, the shape of a project file, and the fact that Sushi
tolerates an `_amp` key in its own config — so that none of it has to be
rediscovered by ear.
"""

from __future__ import annotations

import json
import os

import pytest

from sushi_rig.amp import (
    CONFIG_KEY,
    DEFAULTS,
    MODEL_PROPERTY,
    NAM_URI,
    PANEL_PARAMETERS,
    PARAMETER_INDEX,
    AmpError,
    carla_project,
    clamp,
    parameter_message,
    read_amp,
    relative_model,
    resolve_model,
    write_amp,
)


# --- the Carla project ------------------------------------------------------


def test_project_carries_the_model_as_atom_path_custom_data():
    """This is the only way the model can be set: Sushi cannot do it, and Carla
    persists an LV2 plugin's patch state as CustomData typed atom:Path."""
    xml = carla_project("/rig/amp/models/Marshall.nam")
    assert NAM_URI in xml
    assert MODEL_PROPERTY in xml
    assert "http://lv2plug.in/ns/ext/atom#Path" in xml
    assert "/rig/amp/models/Marshall.nam" in xml


def test_a_model_path_with_xml_characters_is_escaped():
    """Model names come from a public library and are entirely arbitrary — a
    stray ampersand would otherwise produce a project file Carla cannot parse,
    and the failure would look like 'the amp did not start'."""
    xml = carla_project("/rig/amp/models/Vox AC30 <Top Boost> & Bright.nam")
    assert "&amp;" in xml and "&lt;" in xml and "&gt;" in xml
    assert "<Top Boost>" not in xml


def test_project_is_valid_xml():
    from xml.etree import ElementTree

    ElementTree.fromstring(carla_project("/rig/m.nam"))


# --- Carla's numbering ------------------------------------------------------


def test_parameter_message_uses_carlas_own_indices():
    """Carla numbers parameters over control ports only, in port order — NOT by
    LV2 port index, which for NAM is 4, 5 and 6. Established against a running
    Carla."""
    address, args = parameter_message("Input Lvl", 6.0)
    assert address == "/Carla/0/set_parameter_value"
    assert args == [0, 6.0]
    assert parameter_message("Output Lvl", -3.0)[1][0] == 1
    assert parameter_message("Quality", 1.0)[1][0] == 2


def test_plugin_is_numbered_from_zero():
    """Carla said so itself: id 1 came back 'invalid plugin id', id 0 was
    accepted."""
    assert parameter_message("Input Lvl", 0.0)[0] == "/Carla/0/set_parameter_value"


def test_an_unknown_parameter_is_refused_rather_than_guessed():
    with pytest.raises(AmpError):
        parameter_message("Presence", 1.0)


def test_values_are_clamped_to_what_the_plugin_declares():
    """Carla clamps too, but doing it here means the value remembered for saving
    is the value that actually took effect."""
    assert clamp("Input Lvl", 50.0) == 20.0
    assert clamp("Input Lvl", -50.0) == -20.0
    assert clamp("Quality", 2.0) == 1.0
    assert parameter_message("Output Lvl", 99.0)[1][1] == 20.0


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf")])
def test_a_value_that_is_not_a_number_is_refused_not_clamped_to_the_top(bad):
    """`min(high, nan)` is `high`: a NaN on the amp's OSC address sent Carla
    +20 dB, and said nothing."""
    with pytest.raises(AmpError, match="not a number"):
        parameter_message("Input Lvl", bad)
    with pytest.raises(AmpError, match="not a number"):
        clamp("Input Lvl", bad)


# --- the config section -----------------------------------------------------


def test_amp_rides_in_the_sushi_config():
    """One file describes the whole rig. Sushi ignores unknown top-level keys —
    confirmed by loading a config carrying this one, which it accepted without
    comment — so the amp does not need a sidecar."""
    config = write_amp({"tracks": []}, "amp/models/M.nam", {"Input Lvl": 3.0})
    assert config[CONFIG_KEY]["model"] == "amp/models/M.nam"
    assert config[CONFIG_KEY]["parameters"]["Input Lvl"] == 3.0
    assert read_amp(config)["model"] == "amp/models/M.nam"


def test_unset_parameters_fall_back_to_the_plugins_defaults():
    config = write_amp({}, "m.nam", {"Input Lvl": 3.0})
    assert config[CONFIG_KEY]["parameters"]["Output Lvl"] == DEFAULTS["Output Lvl"]
    assert config[CONFIG_KEY]["parameters"]["Quality"] == DEFAULTS["Quality"]


def test_quality_is_saved_even_though_it_is_not_on_the_panel():
    """It trades CPU against accuracy rather than shaping tone, so it gets no
    fader — but a config that did not restore it would come back subtly
    different."""
    assert "Quality" not in PANEL_PARAMETERS
    assert "Quality" in write_amp({}, "m.nam", {})[CONFIG_KEY]["parameters"]
    assert "Quality" in PARAMETER_INDEX


def test_no_amp_means_no_key_rather_than_an_empty_one():
    """A config for a rig with no amp should look like one."""
    config = write_amp({CONFIG_KEY: {"model": "old.nam"}, "tracks": []}, None, {})
    assert CONFIG_KEY not in config
    assert read_amp(config) is None


def test_a_config_without_an_amp_reads_as_none():
    assert read_amp({"tracks": []}) is None
    assert read_amp({CONFIG_KEY: "not a dict"}) is None


# --- model paths ------------------------------------------------------------


def test_models_inside_the_checkout_are_stored_relative(tmp_path):
    """An absolute path bakes in one machine's home directory, which is exactly
    the portability problem issue #6 is about."""
    model = tmp_path / "amp" / "models" / "M.nam"
    model.parent.mkdir(parents=True)
    model.touch()
    assert relative_model(model, tmp_path) == "amp/models/M.nam"


def test_models_outside_the_checkout_stay_absolute(tmp_path):
    """Better an honest absolute path than a chain of `..` that breaks the
    moment the config moves."""
    outside = tmp_path.parent / "elsewhere.nam"
    assert relative_model(outside, tmp_path) == str(outside)


def test_a_relative_model_resolves_against_the_checkout(tmp_path):
    model = tmp_path / "amp" / "models" / "M.nam"
    model.parent.mkdir(parents=True)
    model.touch()
    assert resolve_model("amp/models/M.nam", tmp_path) == model


def test_a_missing_model_is_refused_loudly(tmp_path):
    """A Carla started with a model that is not there comes up looking perfectly
    healthy and processes silence — the most confusing failure this rig can
    produce, so it must not be allowed to happen quietly."""
    with pytest.raises(AmpError, match="not found"):
        resolve_model("amp/models/gone.nam", tmp_path)


# --- patchbay rewiring ------------------------------------------------------


BASE_PATCHBAY = """<!DOCTYPE patchbay>
<patchbay name="rig" version="0.9.9">
 <items>
  <item node-type="pipewire" port-type="pipewire-audio">
   <output node="iface" port="iface:capture_AUX0"/>
   <input node="sushi" port="sushi:audio_input_0"/>
  </item>
  <item node-type="pipewire" port-type="pipewire-audio">
   <output node="iface" port="iface:capture_AUX0"/>
   <input node="sushi" port="sushi:audio_input_1"/>
  </item>
  <item node-type="pipewire" port-type="pipewire-audio">
   <output node="iface" port="iface:capture_AUX1"/>
   <input node="sushi" port="sushi:audio_input_2"/>
  </item>
  <item node-type="pipewire" port-type="pipewire-audio">
   <output node="sushi" port="sushi:audio_output_0"/>
   <input node="iface" port="iface:playback_AUX0"/>
  </item>
  <item node-type="pipewire" port-type="pipewire-audio">
   <output node="iface" port="iface:capture_AUX0"/>
   <input node="fmit" port="fmit:input"/>
  </item>
 </items>
</patchbay>
"""


def _links(xml):
    import re
    return [
        (m.group(1), m.group(2))
        for m in re.finditer(
            r'<output node="[^"]*" port="([^"]*)"/>\s*<input node="[^"]*" port="([^"]*)"/>',
            xml,
        )
    ]


def test_the_guitar_goes_through_the_amp_instead_of_straight_in():
    from sushi_rig.amp import amp_patchbay

    links = _links(amp_patchbay(BASE_PATCHBAY))
    assert ("iface:capture_AUX0", "NAM:Input") in links
    assert ("NAM:Output", "sushi:audio_input_0") in links
    assert ("NAM:Output", "sushi:audio_input_1") in links
    assert ("iface:capture_AUX0", "sushi:audio_input_0") not in links, "no dry path"
    assert ("iface:capture_AUX0", "sushi:audio_input_1") not in links


def test_a_second_input_channel_is_not_summed_into_a_mono_amp():
    """NAM is mono. The saved patchbay also wires a second interface channel
    into Sushi's spare inputs, and a naive 'redirect everything feeding Sushi'
    rule summed both physical inputs into one amp input. Caught by generating it
    and reading the result."""
    from sushi_rig.amp import amp_patchbay

    links = _links(amp_patchbay(BASE_PATCHBAY))
    assert ("iface:capture_AUX1", "NAM:Input") not in links
    assert ("iface:capture_AUX1", "sushi:audio_input_2") in links, "left alone"


def test_outputs_and_the_tuner_are_untouched():
    """The tuner wants the dry signal, not the amped one, and Sushi's outputs
    have nothing to do with the amp."""
    from sushi_rig.amp import amp_patchbay

    links = _links(amp_patchbay(BASE_PATCHBAY))
    assert ("sushi:audio_output_0", "iface:playback_AUX0") in links
    assert ("iface:capture_AUX0", "fmit:input") in links


def test_a_patchbay_feeding_nothing_into_sushi_is_left_alone():
    """Better an unchanged patchbay than a guessed one."""
    from sushi_rig.amp import amp_patchbay

    empty = '<!DOCTYPE patchbay>\n<patchbay name="rig">\n <items>\n </items>\n</patchbay>\n'
    assert amp_patchbay(empty) == empty


def test_the_result_is_still_valid_xml():
    from xml.etree import ElementTree

    from sushi_rig.amp import amp_patchbay

    ElementTree.fromstring(
        amp_patchbay(BASE_PATCHBAY).replace("<!DOCTYPE patchbay>", "")
    )


# --- the amp follows the guitar role, not an input index (#18) ----------------


def test_a_declared_guitar_port_is_what_goes_through_the_amp():
    """The role-based path. `guitar-in`'s port is amped wherever it sits, so the
    amp no longer depends on the guitar happening to be on input 0."""
    from sushi_rig.amp import amp_patchbay

    links = _links(amp_patchbay(BASE_PATCHBAY, "iface:capture_AUX0"))
    assert ("iface:capture_AUX0", "NAM:Input") in links
    assert ("NAM:Output", "sushi:audio_input_0") in links
    assert ("NAM:Output", "sushi:audio_input_1") in links
    assert ("iface:capture_AUX0", "sushi:audio_input_0") not in links


def test_the_amp_follows_the_guitar_when_it_is_not_on_the_first_input():
    """The hazard #18 names, and the reason this stopped being positional. Put
    the vocal channel on bus 0 and the guitar on bus 1 and the old rule — amp
    whatever feeds `audio_input_0` — would have been reprofiling the singer."""
    from sushi_rig.amp import amp_patchbay

    links = _links(amp_patchbay(BASE_PATCHBAY, "iface:capture_AUX1"))
    assert ("iface:capture_AUX1", "NAM:Input") in links
    assert ("NAM:Output", "sushi:audio_input_2") in links
    assert ("iface:capture_AUX0", "sushi:audio_input_0") in links, "the mic is dry"
    assert ("iface:capture_AUX0", "NAM:Input") not in links


def test_the_tuner_still_hears_the_dry_string_with_a_declared_port():
    """The tuner taps the same port the amp is fed from, and must not be rewired
    onto the amp's output: a pitch read through a neural amp is a pitch read
    through its compression and its noise floor."""
    from sushi_rig.amp import amp_patchbay

    links = _links(amp_patchbay(BASE_PATCHBAY, "iface:capture_AUX0"))
    assert ("iface:capture_AUX0", "fmit:input") in links


def test_a_declared_port_that_feeds_nothing_leaves_the_patchbay_alone():
    """A machine file naming a port the patchbay does not route is a mismatch to
    report, not to paper over by falling back to input 0 — which would amp some
    other channel."""
    from sushi_rig.amp import amp_patchbay

    assert amp_patchbay(BASE_PATCHBAY, "iface:capture_AUX9") == BASE_PATCHBAY


def test_the_guitar_port_comes_from_the_machine_file(tmp_path, monkeypatch, capsys):
    from sushi_rig.amp import guitar_port

    (tmp_path / "machines").mkdir()
    (tmp_path / "machines" / "testhost.yaml").write_text(
        "schema_version: 1\nroles:\n  guitar-in:\n"
        "    ports: ['Audient iD14:capture_AUX0']\n    mono_to_stereo: true\n"
    )
    monkeypatch.setattr("socket.gethostname", lambda: "testhost")
    assert guitar_port(tmp_path) == "Audient iD14:capture_AUX0"
    assert capsys.readouterr().err == "", "nothing to warn about"


def test_the_amp_is_wired_from_the_runs_machine_file_not_the_hosts(tmp_path, monkeypatch):
    """`up --rig --machine other.yaml` generates the patchbay from other.yaml,
    so the guitar's port in the host's file feeds nothing in it. Read from the
    host's file, the amp's patchbay came out as the base, with no link to or
    from NAM: the amp ran unwired and the guitar went in dry (found on the rig,
    2026-11-12, with machines/loopback-test.yaml)."""
    from sushi_rig.amp import guitar_port, prepare

    root = _rig_tree(tmp_path)
    (root / "machines").mkdir(exist_ok=True)
    (root / "machines" / "testhost.yaml").write_text(
        "schema_version: 1\nroles:\n  guitar-in:\n"
        "    ports: ['Audient iD14:capture_AUX0']\n    mono_to_stereo: true\n"
    )
    other = root / "machines" / "other.yaml"
    other.write_text(
        "schema_version: 1\nroles:\n  guitar-in:\n"
        "    ports: ['tone:output_MONO']\n    mono_to_stereo: true\n"
    )
    monkeypatch.setattr("socket.gethostname", lambda: "testhost")
    assert guitar_port(root, other) == "tone:output_MONO"

    base = root / "generated.qpwgraph"
    base.write_text(
        '<patchbay name="rig">\n <items>\n'
        '  <item node-type="pipewire" port-type="pipewire-audio">\n'
        '   <output node="tone" port="tone:output_MONO"/>\n'
        '   <input node="sushi" port="sushi:audio_input_0"/>\n'
        '  </item>\n </items>\n</patchbay>\n'
    )
    config = root / "c.json"
    config.write_text(json.dumps({"_amp": {"model": "amp/models/M.nam", "parameters": {}}}))

    hosts = prepare(config, root, root / "run", base=base)["patchbay"].read_text()
    assert "NAM:Input" not in hosts, "the host's guitar port feeds nothing in this patchbay"

    runs = prepare(config, root, root / "run", base=base, machine_file=other)["patchbay"].read_text()
    assert 'port="tone:output_MONO"/>\n   <input node="NAM" port="NAM:Input"' in runs
    assert 'port="NAM:Output"/>\n   <input node="sushi" port="sushi:audio_input_0"' in runs


@pytest.mark.parametrize(
    "roles, expected",
    [
        (None, "no machine file"),
        ("roles:\n  vocal-in: ['x:1']\n", "0 ports"),
        ("roles:\n  guitar-in: ['x:1', 'x:2']\n", "2 ports"),
    ],
)
def test_falling_back_to_the_positional_rule_is_said_out_loud(
    tmp_path, monkeypatch, capsys, roles, expected
):
    """The fallback is right for a single-channel rig and wrong the moment a
    second channel moves the guitar off input 0, and a misrouted amp sounds like
    a broken amp. Quality principle 8: failures must be loud."""
    from sushi_rig.amp import guitar_port

    (tmp_path / "machines").mkdir()
    if roles is not None:
        (tmp_path / "machines" / "testhost.yaml").write_text(f"schema_version: 1\n{roles}")
    monkeypatch.setattr("socket.gethostname", lambda: "testhost")

    assert guitar_port(tmp_path) is None
    message = capsys.readouterr().err
    assert expected in message, message
    assert "input position" in message or "first input" in message, message


def test_every_node_the_guitar_port_is_saved_under_is_rewired():
    """An ALSA device's port appears once per profile, so
    `Audient iD14 Multichannel:capture_AUX0` and
    `Audient iD14 Pro:capture_AUX0` are the same socket under two names.
    Matching on one node left the other profile's link feeding Sushi dry — the
    dry-under-amped failure the two-file design exists to prevent. Checked
    against the real hand-wired patchbay, which has exactly that shape."""
    from pathlib import Path as _Path

    from sushi_rig.amp import amp_patchbay

    handmade = (
        _Path(__file__).parent / "fixtures" / "patchbay-handmade.qpwgraph"
    ).read_text()
    links = _links(amp_patchbay(handmade, "Audient iD14:capture_AUX0"))

    dry = [
        (src, dst) for src, dst in links
        if src == "Audient iD14:capture_AUX0" and dst.startswith("sushi:")
    ]
    assert dry == [], f"a dry path survived under a second node name: {dry}"
    assert ("NAM:Output", "sushi:audio_input_0") in links
    assert ("Audient iD14:capture_AUX0", "NAM:Input") in links


def test_an_unvalidated_machine_file_does_not_wire_the_amp(tmp_path, monkeypatch, capsys):
    """`machine check` and `patchbay generate` both refuse this file. Without the
    same refusal here, `up --amp-model` was the one path that wired NAM from a
    machine file every other command rejects."""
    from sushi_rig.amp import guitar_port

    (tmp_path / "machines").mkdir()
    (tmp_path / "machines" / "testhost.yaml").write_text(
        "schema_version: 99\nroles:\n  guitar-in: ['Audient iD14:capture_AUX0']\n"
    )
    monkeypatch.setattr("socket.gethostname", lambda: "testhost")

    assert guitar_port(tmp_path) is None
    assert "schema_version" in capsys.readouterr().err


# --- reading a .nam model ---------------------------------------------------


def _a2_model():
    """A NAM A2 container: two WaveNet paths, lite and full."""
    return {
        "version": "0.7.0",
        "architecture": "SlimmableContainer",
        "sample_rate": 48000,
        "metadata": {"name": "Test Amp", "gear_make": "Acme", "gear_type": "amp"},
        "config": {"submodels": [
            {"max_value": 0.5, "model": {
                "architecture": "WaveNet",
                "config": {"layers": [{"channels": 3}]},
                "weights": [0.0] * 1871,
            }},
            {"max_value": 1, "model": {
                "architecture": "WaveNet",
                "config": {"layers": [{"channels": 8}]},
                "weights": [0.0] * 12146,
            }},
        ]},
    }


def _write(tmp_path, payload, name="m.nam"):
    path = tmp_path / name
    path.write_text(json.dumps(payload))
    return path


def test_an_a2_container_reports_its_separate_quality_tiers(tmp_path):
    """A2 is not one model but a container, and NAM's Quality control picks
    which path runs — which is why that control does something on an A2 model
    and nothing at all on an A1 one."""
    from sushi_rig.amp import describe_model

    d = describe_model(_write(tmp_path, _a2_model()))
    assert d["slimmable"] is True
    assert [t["channels"] for t in d["tiers"]] == [[3], [8]]
    assert [t["weights"] for t in d["tiers"]] == [1871, 12146]


def test_an_a1_model_reports_a_single_path(tmp_path):
    """Older models name their architecture directly and carry one set of
    weights, so there is no tier to choose between."""
    from sushi_rig.amp import describe_model

    d = describe_model(_write(tmp_path, {
        "architecture": "WaveNet",
        "sample_rate": 48000,
        "config": {"layers": [{"channels": 16}]},
        "weights": [0.0] * 500,
    }))
    assert d["slimmable"] is False
    assert len(d["tiers"]) == 1
    assert d["tiers"][0]["channels"] == [16]


def test_quality_hints_name_the_setting_that_selects_each_path(tmp_path):
    from sushi_rig.amp import quality_hint

    assert quality_hint(2, 0) == "Quality < 0.5"
    assert quality_hint(2, 1) == "Quality > 0.5"
    assert "no effect" in quality_hint(1, 0), "a single-path model ignores it"


def test_a_sample_rate_mismatch_is_shouted_about(tmp_path):
    """NAM does no resampling. A 44.1 kHz model in a 48 kHz rig plays at the
    wrong pitch and speed, and nothing else warns you."""
    from sushi_rig.amp import describe_model, summarise_model

    payload = _a2_model() | {"sample_rate": 44100}
    out = summarise_model(describe_model(_write(tmp_path, payload)), rig_rate=48000)
    assert "MISMATCH" in out and "44100" in out
    assert "wrong pitch" in out


def test_a_matching_sample_rate_says_so(tmp_path):
    from sushi_rig.amp import describe_model, summarise_model

    out = summarise_model(describe_model(_write(tmp_path, _a2_model())), rig_rate=48000)
    assert "MISMATCH" not in out and "matches the rig" in out


def test_a_float_sample_rate_is_read_as_a_rate(tmp_path):
    """Models from different toolchains write 48000.0 rather than 48000."""
    from sushi_rig.amp import describe_model

    assert describe_model(
        _write(tmp_path, _a2_model() | {"sample_rate": 48000.0})
    )["sample_rate"] == 48000


def test_something_that_is_not_a_model_is_refused_clearly(tmp_path):
    from sushi_rig.amp import AmpError, describe_model

    broken = tmp_path / "broken.nam"
    broken.write_text("{not json")
    with pytest.raises(AmpError, match="not valid JSON"):
        describe_model(broken)
    with pytest.raises(AmpError, match="architecture"):
        describe_model(_write(tmp_path, {"hello": "world"}, "wrong.nam"))
    with pytest.raises(AmpError, match="cannot read"):
        describe_model(tmp_path / "absent.nam")


# --- preparing the amp for a run --------------------------------------------


def _rig_tree(tmp_path, model_name="M.nam"):
    (tmp_path / "amp" / "models").mkdir(parents=True)
    (tmp_path / "amp" / "models" / model_name).write_text(json.dumps({
        "architecture": "WaveNet", "sample_rate": 48000,
        "config": {"layers": [{"channels": 8}]}, "weights": [0.0] * 10,
    }))
    (tmp_path / "Patchbay").mkdir()
    (tmp_path / "Patchbay" / "rig.qpwgraph").write_text(BASE_PATCHBAY)
    return tmp_path


def test_a_config_with_no_amp_prepares_nothing(tmp_path):
    """The supervisor's signal to start no amp at all."""
    from sushi_rig.amp import prepare

    config = tmp_path / "c.json"
    config.write_text(json.dumps({"tracks": []}))
    assert prepare(config, tmp_path, tmp_path / "run") == {}


def test_preparing_writes_a_project_and_a_patchbay(tmp_path):
    """Both are generated per run — the project because the model changes with
    the config, the patchbay so it cannot drift from the saved one."""
    from sushi_rig.amp import prepare

    root = _rig_tree(tmp_path)
    config = root / "c.json"
    config.write_text(json.dumps({"_amp": {"model": "amp/models/M.nam",
                                           "parameters": {"Input Lvl": 3.0}}}))
    out = prepare(config, root, root / "run")
    assert out["project"].read_text().count("neural-amp-modeler") >= 1
    assert "NAM:Input" in out["patchbay"].read_text()
    assert out["values"] == {"Input Lvl": 3.0}


def test_an_amp_the_patchbay_does_not_wire_is_said_and_a_wired_one_is_not(tmp_path, monkeypatch):
    """`amp_patchbay` hands the base back unchanged when the guitar's port
    feeds no Sushi input in it, and `prepare` wrote that as `rig-amp.qpwgraph`
    without a word: Carla ran the model and the guitar went in dry. The
    comment in `amp_patchbay` said `up` reports the amp as unwired; nothing
    did. Now `prepare` returns the warning, for `rig.prepare_launch` to say
    with the start's others."""
    from sushi_rig.amp import prepare, unwired_amp

    root = _rig_tree(tmp_path)
    (root / "machines").mkdir()
    machine = root / "machines" / "testhost.yaml"
    monkeypatch.setattr("socket.gethostname", lambda: "testhost")
    config = root / "c.json"
    config.write_text(json.dumps({"_amp": {"model": "amp/models/M.nam", "parameters": {}}}))

    # The guitar on a port the patchbay does not route: nothing to rewire.
    machine.write_text(
        "schema_version: 1\nroles:\n  guitar-in:\n"
        "    ports: ['iface:capture_AUX9']\n    mono_to_stereo: true\n"
    )
    out = prepare(config, root, root / "run")
    assert out["patchbay"].read_text() == BASE_PATCHBAY, "the base, unchanged: no NAM in it"
    (warning,) = out["warnings"]
    assert warning.startswith("THE AMP IS NOT WIRED: rig-amp.qpwgraph has no link "
                              "into NAM:Input and none out of NAM:Output")
    assert "iface:capture_AUX9, feeds no Sushi input in rig.qpwgraph" in warning
    assert "amp/models/M.nam" in warning and "dry" in warning

    # The same rig with the guitar where the patchbay has it: wired, and quiet.
    machine.write_text(
        "schema_version: 1\nroles:\n  guitar-in:\n"
        "    ports: ['iface:capture_AUX0']\n    mono_to_stereo: true\n"
    )
    out = prepare(config, root, root / "run")
    assert unwired_amp(out["patchbay"].read_text()) == []
    assert out["warnings"] == []

    # No patchbay to wire it into at all is the same amp, linked to nothing.
    (root / "Patchbay" / "rig.qpwgraph").unlink()
    out = prepare(config, root, root / "run")
    assert out["patchbay"] is None
    assert out["warnings"][0].startswith("THE AMP IS NOT WIRED: there is no patchbay at")


def test_each_side_of_the_amp_left_unlinked_is_named():
    from sushi_rig.amp import amp_patchbay, unwired_amp

    assert unwired_amp(BASE_PATCHBAY) == ["into NAM:Input", "out of NAM:Output"]
    wired = amp_patchbay(BASE_PATCHBAY)
    assert unwired_amp(wired) == []
    fed_only = "\n".join(line for line in wired.splitlines() if 'port="NAM:Output"' not in line)
    assert unwired_amp(fed_only) == ["out of NAM:Output"]


def test_an_override_model_wins_over_the_config(tmp_path):
    """--amp-model is for auditioning without editing the config."""
    from sushi_rig.amp import prepare

    root = _rig_tree(tmp_path, "Other.nam")
    (root / "amp" / "models" / "M.nam").write_text(
        (root / "amp" / "models" / "Other.nam").read_text())
    config = root / "c.json"
    config.write_text(json.dumps({"_amp": {"model": "amp/models/M.nam", "parameters": {}}}))
    assert prepare(config, root, root / "run", "Other.nam")["model"] == "amp/models/Other.nam"


def test_an_override_works_on_a_config_that_has_never_had_an_amp(tmp_path):
    """Trying a model on a rig with no amp section is a reasonable thing to
    want, and refusing would be surprising."""
    from sushi_rig.amp import prepare

    root = _rig_tree(tmp_path)
    config = root / "c.json"
    config.write_text(json.dumps({"tracks": []}))
    assert prepare(config, root, root / "run", "M.nam")["model"] == "amp/models/M.nam"


def test_the_dry_ports_are_what_fed_the_amp_and_what_the_amp_fed():
    """What the guitar is linked to when the amp exits (the rig review of 4
    Dec, B1): every node the guitar's port is saved under, and each Sushi
    input NAM's output fed, read off the amp patchbay. The tuner's dry tap
    is no input the amp fed, so it is not one."""
    from sushi_rig.amp import amp_patchbay, dry_ports

    base = """<patchbay name="rig" version="0.9.0"><items>
  <item node-type="pipewire" port-type="pipewire-audio">
   <output node="iD14 Multichannel" port="Audient iD14:capture_AUX0"/>
   <input node="sushi" port="sushi:audio_input_0"/>
  </item>
  <item node-type="pipewire" port-type="pipewire-audio">
   <output node="iD14 Pro" port="Audient iD14:capture_AUX0"/>
   <input node="sushi" port="sushi:audio_input_1"/>
  </item>
  <item node-type="pipewire" port-type="pipewire-audio">
   <output node="iD14 Multichannel" port="Audient iD14:capture_AUX0"/>
   <input node="sushi" port="sushi:audio_input_7"/>
  </item>
  <item node-type="pipewire" port-type="pipewire-audio">
   <output node="sushi" port="sushi:audio_output_0"/>
   <input node="iD14 Multichannel" port="Audient iD14:playback_FL"/>
  </item>
</items></patchbay>"""
    wired = amp_patchbay(base, "Audient iD14:capture_AUX0", dry_inputs=["sushi:audio_input_7"])
    assert dry_ports(wired) == (["Audient iD14:capture_AUX0"], ["sushi:audio_input_0", "sushi:audio_input_1"])
    assert dry_ports(base) == ([], []), "no amp in it: nothing to link dry"


def test_linking_dry_runs_pw_link_by_the_live_names_and_unlinking_takes_them_away(tmp_path, monkeypatch):
    """`amp_live.link_dry` and `unlink_dry` with a stand-in `pw-link` on
    PATH that logs what it was asked and fails for one sink: each Sushi input
    the amp fed gets the guitar by the names `pw-link -l` lists, a link that
    exists counts, and what could not be linked is said. Real PipeWire is in
    MANIFEST.md's run, not here."""
    from sushi_rig import amp_live, patchbay as patchbay_module

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    asked = tmp_path / "asked"
    (bin_dir / "pw-link").write_text(
        "#!/bin/sh\n"
        f"echo \"$*\" >> {asked}\n"
        '[ "$1" = -d ] && exit 0\n'
        'case "$*" in *audio_input_1*) echo "failed to link ports: File exists" >&2; exit 1;; esac\n'
        'case "$*" in *audio_input_2*) echo "failed to link ports: Invalid argument" >&2; exit 1;; esac\n'
        "exit 0\n")
    (bin_dir / "pw-link").chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}:{os.environ['PATH']}")
    monkeypatch.setattr(patchbay_module, "read_pw_dump", lambda *a, **k: "[]")
    monkeypatch.setattr(patchbay_module, "live_port_names", lambda dump: {
        "Audient iD14:capture_AUX0": ["alsa_input.usb-Audient:capture_AUX0"],
        **{f"sushi:audio_input_{i}": [f"sushi:audio_input_{i}"] for i in range(3)}})
    wired = tmp_path / "rig-amp.qpwgraph"
    wired.write_text("""<patchbay name="rig" version="0.9.0"><items>
  <item><output node="iD14" port="Audient iD14:capture_AUX0"/><input node="NAM" port="NAM:Input"/></item>
  <item><output node="NAM" port="NAM:Output"/><input node="sushi" port="sushi:audio_input_0"/></item>
  <item><output node="NAM" port="NAM:Output"/><input node="sushi" port="sushi:audio_input_1"/></item>
  <item><output node="NAM" port="NAM:Output"/><input node="sushi" port="sushi:audio_input_2"/></item>
  <item><output node="NAM" port="NAM:Output"/><input node="sushi" port="sushi:audio_input_9"/></item>
</items></patchbay>""")
    done = amp_live.link_dry(wired)
    guitar = "alsa_input.usb-Audient:capture_AUX0"
    assert done["links"] == [(guitar, "sushi:audio_input_0"), (guitar, "sushi:audio_input_1")]
    assert done["problems"] == [
        f"not linked dry: pw-link {guitar} sushi:audio_input_2: failed to link ports: Invalid argument",
        "not linked dry: sushi:audio_input_9 is not in the graph"]
    assert asked.read_text().splitlines() == [f"{guitar} sushi:audio_input_{i}" for i in range(3)]
    asked.unlink()
    assert amp_live.unlink_dry(done["links"]) == []
    assert asked.read_text().splitlines() == [f"-d {guitar} sushi:audio_input_{i}" for i in range(2)]


def test_linking_dry_keeps_the_links_made_when_a_pw_link_hangs(tmp_path, monkeypatch):
    """Review of #329: `link_dry` let a `pw-link` that timed out (or could
    not be run) out of the loop, so the links already made were lost to
    the supervisor, which then could not take them away before Carla came
    back. Each call is caught now, as `unlink_dry` catches its own."""
    from sushi_rig import amp_live, patchbay as patchbay_module, qpwgraph

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "pw-link").write_text(
        "#!/bin/sh\n"
        'case "$*" in *audio_input_1*) exec sleep 30;; esac\n'
        "exit 0\n")
    (bin_dir / "pw-link").chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}:{os.environ['PATH']}")
    monkeypatch.setattr(qpwgraph, "PATCHBAY_TIMEOUT", 0.5)
    monkeypatch.setattr(patchbay_module, "read_pw_dump", lambda *a, **k: "[]")
    monkeypatch.setattr(patchbay_module, "live_port_names", lambda dump: {
        "Audient iD14:capture_AUX0": ["guitar"], **{f"sushi:audio_input_{i}": [f"sushi:audio_input_{i}"] for i in range(2)}})
    wired = tmp_path / "rig-amp.qpwgraph"
    wired.write_text("""<patchbay name="rig" version="0.9.0"><items>
  <item><output node="iD14" port="Audient iD14:capture_AUX0"/><input node="NAM" port="NAM:Input"/></item>
  <item><output node="NAM" port="NAM:Output"/><input node="sushi" port="sushi:audio_input_0"/></item>
  <item><output node="NAM" port="NAM:Output"/><input node="sushi" port="sushi:audio_input_1"/></item>
</items></patchbay>""")
    done = amp_live.link_dry(wired)
    assert done["links"] == [("guitar", "sushi:audio_input_0")]
    [problem] = done["problems"]
    assert problem.startswith("not linked dry: pw-link guitar sushi:audio_input_1: ") and "timed out" in problem


def test_the_dry_links_looked_at_again_are_those_pw_link_no_longer_lists(tmp_path, monkeypatch):
    """`amp_live.dry_links_gone` (review of #329): the links `pw-link -l`
    lists, under either end, are there; the rest are gone; a `pw-link` that
    fails is a look that could not be taken, never "all gone"."""
    from sushi_rig import amp_live, qpwgraph

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "pw-link").write_text(
        "#!/bin/sh\n"
        f"[ -e {tmp_path / 'fail'} ] && exit 3\n"
        "printf 'guitar\\n  |-> sushi:audio_input_0\\nsushi:audio_input_2\\n  |<- guitar\\n'\n")
    (bin_dir / "pw-link").chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}:{os.environ['PATH']}")
    links = [("guitar", f"sushi:audio_input_{i}") for i in range(3)]
    assert amp_live.dry_links_gone(links) == [("guitar", "sushi:audio_input_1")]
    (tmp_path / "fail").touch()
    with pytest.raises(qpwgraph.GraphUnreadable):
        amp_live.dry_links_gone(links)


def test_an_amp_that_exits_at_start_is_not_said_to_leave_the_guitar_dry():
    """Review of #329: the start's warning said "the guitar is running dry"
    of an amp that exited as the rig came up, while the guitar, patched
    through the amp, was silent until something linked it dry, which only a
    rig the agent holds does (and says, in its own words)."""
    from sushi_rig import rig

    from pathlib import Path

    said = rig.startup_exit_problem("amp", 1, Path("/run/logs"))
    assert "NO AMP in the signal path" in said, "what the agent matches the amp's warnings by"
    assert "running dry" not in said
    assert "silent unless it is linked dry" in said


@pytest.mark.parametrize("state, config, said", [
    ({"amp_model": None, "amp_requested": True}, {"_amp": {"model": "amp/models/Gone.nam"}},
     "its model (amp/models/Gone.nam) could not be found when it started"),
    ({"amp_model": None, "amp_requested": True, "amp_model_requested": "Gone.nam"}, {"tracks": []},
     "its model (Gone.nam) could not be found when it started"),
    ({"amp_model": None, "amp_requested": True}, {"tracks": []}, "its config has no _amp"),
    ({"amp_model": None, "amp_requested": True}, None, "its config has no _amp"),
])
def test_a_rig_with_no_carla_says_whether_its_model_was_missing_or_it_has_no_amp(state, config, said):
    """Review of #329: a rig started with its model's file missing starts
    dry (B1), and GET /amp said "its config has no _amp" of it."""
    from sushi_rig import amp_live

    problem = amp_live.amp_problem(state, {"running": True, "children": {"sushi": {}}}, writing=False,
                                   config=config)
    assert problem.code == "no_amp" and said in str(problem)


def test_a_dead_carla_is_said_to_come_back_by_the_amp_restart():
    from sushi_rig import amp_live

    problem = amp_live.amp_problem({"amp_model": "amp/models/A.nam"},
                                   {"running": True, "children": {"amp": {"pid": 5, "alive": False}}}, writing=True)
    assert problem.code == "carla_down" and "POST /amp/restart" in str(problem)


def test_a_missing_model_starts_no_carla_and_says_so_loudly(tmp_path):
    """A Carla started without its model processes silence while looking
    healthy — the loudness has to survive the move into prepare(). Until the
    rig review of 4 Dec (B1) that loudness was a refusal of the whole rig,
    so a model renamed or deleted was no sound at all. Now no Carla is
    planned (no project), the rig keeps its base patchbay, which plays the
    guitar dry, and a warning the page boxes as "No amp" names the file."""
    from sushi_rig.amp import prepare

    root = _rig_tree(tmp_path)
    config = root / "c.json"
    config.write_text(json.dumps({"_amp": {"model": "amp/models/gone.nam", "parameters": {}}}))
    prepared = prepare(config, root, root / "run")
    assert "project" not in prepared and "patchbay" not in prepared, "no Carla, and the base patchbay"
    assert not (root / "run" / "amp.carxp").exists()
    [warning] = prepared["warnings"]
    assert warning.startswith("NO AMP: the rig started without it, and the guitar plays DRY")
    assert "amp model not found" in warning and "gone.nam" in warning


def test_replaying_a_saved_amp_sends_what_is_valid_and_then_names_what_was_not(monkeypatch):
    """A NaN in a saved config used to be skipped without a word, leaving that
    knob at Carla's default; it now reaches the supervisor's 'amp parameters
    not restored' report, after the good knobs have been sent."""
    pytest.importorskip("pythonosc")
    from sushi_rig import rig

    sent = []

    class Client:
        def __init__(self, host, port):
            pass

        def send_message(self, address, payload):
            sent.append(payload)

    monkeypatch.setattr(rig, "port_is_open", lambda host, port: True)
    monkeypatch.setattr("pythonosc.udp_client.SimpleUDPClient", Client)
    with pytest.raises(RuntimeError, match="Quality") as caught:
        rig._replay_amp({"Quality": float("nan"), "Input Lvl": 5.0})
    assert "Input Lvl" not in str(caught.value)
    assert [p[1] for p in sent] == [5.0], "the valid one went out"


# --------------------------------------------------------------------------- #
# Whether the amp is wired, read off the live graph (#246)
# --------------------------------------------------------------------------- #

# `pw-link -l` with every link of `amp_patchbay(BASE_PATCHBAY)` made, under
# the live names `live_port_names` maps each alias to (here, the same).
WIRED_LISTING = """iface:capture_AUX0
  |-> NAM:Input
  |-> fmit:input
NAM:Output
  |-> sushi:audio_input_0
  |-> sushi:audio_input_1
"""


def test_an_amp_whose_links_are_all_made_is_wired():
    from sushi_rig.amp import amp_patchbay
    from sushi_rig.amp_live import unmade_amp_links

    assert unmade_amp_links(amp_patchbay(BASE_PATCHBAY), {}, WIRED_LISTING) == []


def test_a_carla_running_with_a_link_into_or_out_of_nam_missing_is_not_wired():
    """Carla runs and the model is loaded, and the guitar goes in dry: what
    GET /amp and /health now say (#246). Only NAM's links are looked at: the
    second channel's, not made here either, is the start's check to say."""
    from sushi_rig.amp import amp_patchbay
    from sushi_rig.amp_live import unmade_amp_links

    xml = amp_patchbay(BASE_PATCHBAY)
    out_missing = WIRED_LISTING.replace("  |-> sushi:audio_input_1\n", "")
    assert unmade_amp_links(xml, {}, out_missing) == ["not linked: NAM:Output -> sushi:audio_input_1"]
    none = "iface:capture_AUX0\n  |-> fmit:input\n"
    assert unmade_amp_links(xml, {}, none) == [
        "not linked: NAM:Output -> sushi:audio_input_0, NAM:Output -> sushi:audio_input_1, "
        "iface:capture_AUX0 -> NAM:Input"]


def test_a_patchbay_that_asks_for_no_link_to_the_amp_is_said_as_that():
    from sushi_rig.amp_live import unmade_amp_links

    assert unmade_amp_links(BASE_PATCHBAY, {}, WIRED_LISTING) == [
        "rig-amp.qpwgraph has no link into NAM:Input", "rig-amp.qpwgraph has no link out of NAM:Output"]


def test_one_port_saved_under_two_profiles_is_one_link():
    """`amp_patchbay` feeds NAM from each node the guitar's port is saved
    under (two ALSA profiles of one socket): one link to the graph."""
    from sushi_rig.amp import amp_patchbay
    from sushi_rig.amp_live import unmade_amp_links

    two = BASE_PATCHBAY.replace(
        " </items>",
        '  <item node-type="pipewire" port-type="pipewire-audio">\n'
        '   <output node="iface Pro" port="iface:capture_AUX0"/>\n'
        '   <input node="sushi" port="sushi:audio_input_0"/>\n'
        "  </item>\n </items>")
    xml = amp_patchbay(two, "iface:capture_AUX0")
    assert unmade_amp_links(xml, {}, "") == [
        "not linked: NAM:Output -> sushi:audio_input_0, NAM:Output -> sushi:audio_input_1, "
        "iface:capture_AUX0 -> NAM:Input"]


def test_the_wiring_is_not_called_unwired_when_it_could_not_be_looked_at(tmp_path):
    from sushi_rig.amp_live import read_links, wiring_said

    assert read_links(tmp_path / "rig-amp.qpwgraph") is None, "no amp patchbay: nothing to say"
    assert wiring_said(None, checked=False, why="pw-dump is not installed") == {
        "wired": None, "problems": ["pw-dump is not installed"]}
    assert wiring_said([]) == {"wired": True, "problems": []}


def test_the_knobs_are_sent_within_a_twentieth_of_a_second_of_carla_listening(monkeypatch):
    """The rig review's C2: Carla's OSC port is asked about every 0.05 s,
    not every 0.2 s, so a start waits that much less for its knobs."""
    pytest.importorskip("pythonosc")
    from sushi_rig import rig

    answers = iter([False, False, True])
    slept: list[float] = []

    class Client:
        def __init__(self, host, port):
            pass

        def send_message(self, address, payload):
            pass

    monkeypatch.setattr(rig, "port_is_open", lambda host, port: next(answers))
    monkeypatch.setattr(rig.time, "sleep", slept.append)
    monkeypatch.setattr("pythonosc.udp_client.SimpleUDPClient", Client)
    rig._replay_amp({})
    assert len(slept) == 2 and max(slept) <= 0.05, slept
