"""Synth channels (#286): an instrument in the machine file, `input: midi`
channels in the rig file, and what the compiler makes of them for Sushi.

Read off the frozen synth fixtures (`rig_fixtures.FROZEN_SYNTH`): a machine
with the FBV and a pickup whose port is a placeholder, and a rig of a guitar
channel and two synth channels split by MIDI channel. What Sushi 1.3.0 does
with the config is cited from its source in rigfile.py and
docs/reference/midi.md; the one test here that runs Sushi is slow, and needs
./sushi and mda's plugins in plugins/.
"""

from __future__ import annotations

import copy
import json
import subprocess
import textwrap
from pathlib import Path

import pytest
import yaml
from rig_fixtures import FROZEN_SYNTH_MACHINE, FROZEN_SYNTH_RIG

from sushi_rig import rigfile, transport
from sushi_rig.machine import MachineError, MachineSpec, instrument_of, instrument_problems
from sushi_rig.paths import checkout_root
from sushi_rig.rig import RigError, compile_rig_draft
from sushi_rig.rigfile import RigFileError, emit_rig, parse_rig

ROOT = checkout_root()
PICKUP = "PICKUP-CLIENT:PICKUP-PORT"  # the fixture's placeholder
JX10 = "http://drobilla.net/plugins/mda/JX10"
DX10 = "http://drobilla.net/plugins/mda/DX10"
OVERDRIVE = "http://drobilla.net/plugins/mda/Overdrive"


def machine() -> MachineSpec:
    return MachineSpec.load(FROZEN_SYNTH_MACHINE)


def raw_rig() -> dict:
    return yaml.safe_load(FROZEN_SYNTH_RIG.read_text())


def compiled(raw: dict | None = None) -> dict:
    m = machine()
    rig = parse_rig(raw or raw_rig())
    return emit_rig(rig, controller=m.controller_for(rig.midi.controller) if rig.midi else None)


def machine_with(tmp_path: Path, pickup: str) -> MachineSpec:
    path = tmp_path / "box.yaml"
    path.write_text(textwrap.dedent("""\
        schema_version: 1
        roles:
          guitar-in: {ports: ["Audient iD14:capture_AUX0"]}
          monitor-out: ["Audient iD14:playback_FL", "Audient iD14:playback_FR"]
        controllers:
          pickup:
        """) + textwrap.indent(textwrap.dedent(pickup), "    "))
    return MachineSpec.load(path)


def synth_channel(name="pad", chain=None, **extra) -> dict:
    return {"name": name, "input": "midi", "device": "pickup",
            "chain": chain if chain is not None else [{"name": f"{name}_synth", "uri": JX10}], **extra}


def rig_of(*channels, midi=None) -> dict:
    raw = {"kind": "rig", "schema_version": 1, "name": "synths", "channels": list(channels),
           "master": {"output": "monitor-out", "chain": []}}
    if midi is not None:
        raw["midi"] = midi
    return raw


def problems(raw) -> list[str]:
    with pytest.raises(RigFileError) as caught:
        parse_rig(raw)
    return caught.value.problems


def compile_problems(raw) -> list[str]:
    with pytest.raises(RigFileError) as caught:
        emit_rig(parse_rig(raw))
    return caught.value.problems


# --------------------------------------------------------------------------- #
# The machine file: an instrument
# --------------------------------------------------------------------------- #

def test_the_fixture_machine_is_valid_and_its_pickup_is_an_instrument_not_a_controller():
    m = machine()
    assert m.validate() == []
    assert m.instruments() == {"pickup": {"port": PICKUP, "mode": "mono", "channels": [0, 1, 2, 3, 4, 5]}}
    assert m.is_instrument("pickup") and not m.is_instrument("fbv")
    assert "pickup" not in m.steppers() and "pickup" not in m.devices()
    with pytest.raises(MachineError, match="describes as an instrument"):
        m.controller_for("pickup")


@pytest.mark.parametrize("text, expected", [
    ('type: instrument\nport: "P:p"\nmode: poly\nchannel: 3\n', {"port": "P:p", "mode": "poly", "channels": [3]}),
    ('type: instrument\nport: "P:p"\nmode: poly\nchannel: all\n', {"port": "P:p", "mode": "poly", "channels": "all"}),
    ('type: instrument\nport: "P:p"\nmode: mono\n', {"port": "P:p", "mode": "mono", "channels": [0, 1, 2, 3, 4, 5]}),
    ('type: instrument\nport: "P:p"\nmode: mono\nstrings: [10, 11, 12, 13, 14, 15]\n',
     {"port": "P:p", "mode": "mono", "channels": [10, 11, 12, 13, 14, 15]}),
])
def test_an_instrument_says_which_midi_channels_it_sends_on(tmp_path, text, expected):
    m = machine_with(tmp_path, text)
    assert m.validate() == []
    assert m.instrument_for("pickup") == expected == instrument_of(m.controllers["pickup"])


@pytest.mark.parametrize("text, said", [
    ('type: instrument\nmode: poly\n', "port"),
    ('type: instrument\nport: "no colon"\nmode: poly\n', "port"),
    ('type: instrument\nport: "P:p"\nmode: chord\n', "mode"),
    ('type: instrument\nport: "P:p"\nmode: poly\nchannel: 16\n', "channel"),
    ('type: instrument\nport: "P:p"\nmode: poly\nstrings: [0, 1, 2, 3, 4, 5]\n', "strings"),
    ('type: instrument\nport: "P:p"\nmode: mono\nchannel: 0\n', "channel"),
    ('type: instrument\nport: "P:p"\nmode: mono\nstrings: [0, 1, 2]\n', "strings"),
    ('type: instrument\nport: "P:p"\nmode: mono\nstrings: [0, 0, 1, 2, 3, 4]\n', "strings"),
    ('type: instrument\nport: "P:p"\nmode: poly\ncontrols: {}\n', "controls"),
])
def test_a_wrong_instrument_is_refused_by_the_key_that_is_wrong(tmp_path, text, said):
    found = machine_with(tmp_path, text).validate()
    assert found and all("pickup" in p for p in found), found
    assert any(said in p for p in found), found


# --------------------------------------------------------------------------- #
# The rig file: input: midi
# --------------------------------------------------------------------------- #

def test_a_synth_channel_parses_with_no_width_and_takes_no_audio_input():
    rig = parse_rig(raw_rig())
    pad = next(c for c in rig.channels if c.name == "pad")
    assert pad.is_midi and pad.device == "pickup" and pad.midi_channels == (0, 1, 2, 3)
    assert pad.width == "stereo" and pad.inputs_used == 0
    guitar = next(c for c in rig.channels if c.name == "guitar")
    assert not guitar.is_midi and guitar.inputs_used == 1


@pytest.mark.parametrize("entry, said", [
    ({"name": "pad", "input": "midi", "chain": [{"name": "s", "uri": JX10}]}, "names the instrument"),
    (synth_channel(midi_channels=[]), "midi_channels must be"),
    (synth_channel(midi_channels=[16]), "midi_channels must be"),
    (synth_channel(midi_channels=[1, 1]), "midi_channels must be"),
    (synth_channel(midi_channels=["1"]), "midi_channels must be"),
    (synth_channel(width="mono"), "leave width out"),
    (synth_channel(chain=[]), "has none"),
    ({"name": "gtr", "input": "guitar-in", "width": "mono", "device": "pickup"}, "device is a synth channel's"),
    ({"name": "gtr", "input": "guitar-in", "width": "mono", "midi_channels": [0]}, "midi_channels is a synth"),
])
def test_a_wrong_synth_channel_is_refused_by_what_is_wrong(entry, said):
    found = problems(rig_of(entry))
    assert any(said in p for p in found), found


def test_width_stereo_on_a_synth_channel_says_nothing_wrong():
    rig = parse_rig(rig_of(synth_channel(width="stereo")))
    assert rig.channels[0].width == "stereo"


# --------------------------------------------------------------------------- #
# The compiler
# --------------------------------------------------------------------------- #

def test_the_example_synth_rig_compiles_its_synth_tracks_with_no_audio_input():
    config = compiled()
    tracks = {t["name"]: t for t in config["tracks"]}
    assert tracks["pad"]["inputs"] == [] and tracks["bass"]["inputs"] == []
    assert [p["name"] for p in tracks["pad"]["plugins"]] == ["pad_synth", "pad_send"]
    assert [p["name"] for p in tracks["bass"]["plugins"]] == ["octave_down", "bass_synth", "bass_send"]
    assert tracks["guitar"]["inputs"], "the guitar channel keeps its input"
    spec, _ = rigfile.compile_rig(parse_rig(raw_rig()), machine().controller_for("fbv"))
    sources = {t.name: t.source for t in spec.tracks}
    assert sources["pad"] is None and sources["bass"] is None and sources["guitar"] == "guitar-in", \
        "no role for the patchbay to wire into a synth track"


def test_a_split_by_midi_channel_connects_each_channel_to_its_own_track():
    """The pickup on Sushi's input 1, after the pedal's 0; the pad hears
    MIDI channels 0 to 3, the bass 4 and 5, each a keyboard connection."""
    config = compiled()
    assert config["host_config"]["midi_inputs"] == 2
    assert config["midi"]["track_connections"] == [
        {"port": 1, "channel": c, "track": "pad", "raw_midi": False} for c in (0, 1, 2, 3)
    ] + [
        {"port": 1, "channel": c, "track": "bass", "raw_midi": False} for c in (4, 5)
    ]
    assert config["_meta"]["midi_instruments"] == {"pickup": 1}


def test_the_example_bass_is_transposed_an_octave_down():
    """Sushi's transposer runs from -24 to +24 semitones, and a config's
    value is normalised linearly over that (Sushi 1.3.0's
    src/plugins/transposer_plugin.cpp:39-46, src/library/plugin_parameters.h:143-149):
    an octave down is 0.25, where 0.375 (the fixture's first value) was a
    tritone."""
    (state,) = [e for e in compiled()["initial_state"] if e["processor"] == "octave_down"]
    low, high = -24.0, 24.0
    assert low + state["parameters"]["transpose"] * (high - low) == -12.0


def test_the_pedals_mappings_stay_on_the_pedals_input_and_nothing_of_the_pickup_is_there():
    """Sushi looks a CC up by the input it came in on (midi_dispatcher.cpp:628),
    so the pickup's CC 7 on input 1 cannot move the pad's volume, which the
    FBV's CC 7 moves on input 0; and no track hears input 0."""
    midi = compiled()["midi"]
    assert midi["cc_mappings"] and {m["port"] for m in midi["cc_mappings"]} == {0}
    assert [m["cc_number"] for m in midi["cc_mappings"]] == [7], "the FBV's pedal, which the pickup's knob also sends"
    assert {c["port"] for c in midi["track_connections"]} == {1}


def test_nothing_the_pickup_sends_but_notes_and_performance_reaches_a_synth():
    """No raw connection, which would pass every CC and Program Change on,
    and no Program Change connection on the pickup's input: in Hardware Mode
    its buttons send Program Changes (#284), which could load one of a
    synth's own presets behind its knobs. Sushi 1.3.0 hands a keyboard
    connection notes, bend, aftertouch and the mod wheel alone, and a
    Program Change only to `_pc_routes` (midi_dispatcher.cpp:594-771)."""
    midi = compiled()["midi"]
    assert all(c["raw_midi"] is False for c in midi["track_connections"])
    assert not [c for c in midi.get("program_change_connections") or [] if c.get("port") == 1]


def test_with_no_map_the_pickup_is_on_input_1_all_the_same():
    """Input 0 stays the pedal's, where one assigned live goes (#192): the
    pickup's input does not move when a map is added."""
    config = emit_rig(parse_rig(rig_of(synth_channel())))
    assert config["host_config"]["midi_inputs"] == 2
    assert config["midi"]["track_connections"] == [{"port": 1, "channel": "all", "track": "pad", "raw_midi": False}]
    assert not config["midi"].get("cc_mappings")


def test_two_instruments_each_have_an_input_of_their_own():
    raw = rig_of(synth_channel("pad"), {**synth_channel("keys"), "device": "keyboard"}, synth_channel("lead"))
    rig = parse_rig(raw)
    assert rigfile.instrument_ports(rig) == {"pickup": 1, "keyboard": 2}
    config = emit_rig(rig)
    assert config["host_config"]["midi_inputs"] == 3
    assert [(c["port"], c["track"]) for c in config["midi"]["track_connections"]] == [
        (1, "pad"), (2, "keys"), (1, "lead")]


def test_a_rig_with_no_synth_channel_compiles_as_it_did():
    raw = rig_of({"name": "gtr", "input": "guitar-in", "width": "mono", "chain": []})
    config = emit_rig(parse_rig(raw))
    assert "track_connections" not in (config.get("midi") or {})
    assert "midi_instruments" not in (config.get("_meta") or {})


@pytest.mark.parametrize("chain", [
    [{"name": "s", "uri": JX10}],
    [{"name": "up", "uid": "sushi.testing.transposer", "type": "internal"}, {"name": "s", "uri": DX10}],
    [{"name": "arp", "uid": "sushi.testing.arpeggiator", "type": "internal"},
     {"name": "s", "uid": "sushi.brickworks.simple_synth", "type": "internal"}],
    [{"name": "s", "uri": JX10}, {"name": "drive", "uri": OVERDRIVE}],
])
def test_a_chain_that_starts_with_a_synth_after_only_midi_effects_compiles(chain):
    emit_rig(parse_rig(rig_of(synth_channel(chain=chain))))


@pytest.mark.parametrize("chain, said", [
    ([{"name": "drive", "uri": OVERDRIVE}, {"name": "s", "uri": JX10}], "'drive'"),
    ([{"name": "up", "uid": "sushi.testing.transposer", "type": "internal"}], "only MIDI effects"),
    ([{"name": "gain", "uid": "sushi.testing.gain", "type": "internal"}, {"name": "s", "uri": JX10}], "'gain'"),
])
def test_a_chain_that_does_not_start_with_a_synth_is_refused(chain, said):
    found = compile_problems(rig_of(synth_channel(chain=chain)))
    assert any("starts with its synth" in p and said in p for p in found), found


def test_the_synth_check_is_the_compilers_and_the_patchbays_routing_does_not_need_it():
    """`routing_only` reads tracks and roles, and has no port table to tell
    a synth by."""
    raw = rig_of(synth_channel(chain=[{"name": "drive", "uri": OVERDRIVE}]))
    spec, _ = rigfile.compile_rig(parse_rig(raw), routing_only=True)
    assert [t.inputs for t in spec.tracks if t.name == "pad"] == [[]]


# --------------------------------------------------------------------------- #
# Against the machine file: prepare_rig's check
# --------------------------------------------------------------------------- #

def test_the_example_compiles_as_up_compiles_it():
    config = compile_rig_draft(raw_rig(), ROOT, FROZEN_SYNTH_MACHINE)
    assert config["_meta"]["midi_instruments"] == {"pickup": 1}


@pytest.mark.parametrize("device, said", [
    ("fbv", "describes as a controller, not an instrument"),
    ("theremin", "does not describe"),
])
def test_a_synth_channel_on_a_device_that_is_not_an_instrument_is_refused(device, said):
    raw = raw_rig()
    raw["channels"][1]["device"] = device
    with pytest.raises(RigError, match=said):
        compile_rig_draft(raw, ROOT, FROZEN_SYNTH_MACHINE)


def test_a_split_on_channels_the_instrument_never_sends_on_is_refused(tmp_path):
    """A pickup in poly mode sends on one channel: a split by string would
    leave the pad silent, and is said so before anything comes up."""
    m = machine_with(tmp_path, 'type: instrument\nport: "P:p"\nmode: poly\nchannel: 0\n')
    rig = parse_rig(rig_of(synth_channel(midi_channels=[0, 1]), synth_channel("bass", midi_channels=[0])))
    assert instrument_problems(rig, m) == [
        "channel 'pad' hears MIDI channel(s) 1, on which 'pickup' (poly) never sends: it sends on 0"]


def test_an_instrument_on_every_channel_takes_any_split(tmp_path):
    m = machine_with(tmp_path, 'type: instrument\nport: "P:p"\nmode: poly\nchannel: all\n')
    assert instrument_problems(parse_rig(rig_of(synth_channel(midi_channels=[9]))), m) == []


# --------------------------------------------------------------------------- #
# Elsewhere: a take, the rig editor
# --------------------------------------------------------------------------- #

def test_a_take_records_a_synth_channels_sound_and_no_dry_tap():
    rig = parse_rig(raw_rig())
    stems = transport.rig_stems(rig, machine(), compiled())
    taps = [(s.channel, s.tap) for s, _ in stems]
    assert ("pad", "processed") in taps and ("bass", "processed") in taps
    assert ("pad", "dry") not in taps and ("bass", "dry") not in taps
    assert ("guitar", "dry") in taps


def test_the_rig_editor_asks_for_no_role_line_for_a_synth_channel():
    from sushi_rig import rigedit

    m = machine()
    raw = rig_of(synth_channel())
    assert rigedit.machine_hint(m, raw, "machine.yaml") is None


# --------------------------------------------------------------------------- #
# Sushi 1.3.0, offline
# --------------------------------------------------------------------------- #

def _sushi_ready() -> bool:
    return (ROOT / "sushi").is_file() and (ROOT / "plugins" / "mda.lv2").is_dir()


@pytest.mark.slow
@pytest.mark.skipif(not _sushi_ready(), reason="needs ./sushi and mda's plugins in plugins/")
def test_sushi_loads_the_synth_rig_and_its_pad_plays_a_note(tmp_path):
    """The compiled pad, cut down as a render cuts a channel (`heard`), loads
    in Sushi with its MIDI input, track connections and the FBV's mapping,
    and JX10 on a track with no audio input sounds a note. A note given in
    the config's `events` goes straight to the plugin, not through Sushi's
    MIDI dispatcher, which has no MIDI input offline (a NullMidiFrontend):
    what the dispatcher does with the pickup's messages is cited from its
    source, and heard only on the rig."""
    import numpy as np

    from sushi_rig import signals
    from sushi_rig.render import sushi_argv
    from sushi_rig.verify import sushi_env

    views = dict(rigfile.heard(compiled()))
    pad = copy.deepcopy(views["pad-and-bass.pad"])
    assert pad["midi"]["track_connections"] and pad["midi"]["cc_mappings"]
    pad["events"] = [
        {"time": 0.2, "type": "note_on", "data": {"plugin_name": "pad_synth", "note": 57, "velocity": 0.8}},
        {"time": 1.2, "type": "note_off", "data": {"plugin_name": "pad_synth", "note": 57, "velocity": 0.0}},
    ]
    (tmp_path / "config.json").write_text(json.dumps(pad))
    signals.write_wav(tmp_path / "in.wav", np.zeros((96000, 2)), 48000, subtype="float32")
    argv = sushi_argv(tmp_path / "config.json", tmp_path / "in.wav", tmp_path / "out.wav", str(ROOT / "sushi"))
    result = subprocess.run(argv + ["-L", str(tmp_path / "sushi.log")], cwd=ROOT, env=sushi_env(ROOT),
                            capture_output=True, text=True, timeout=120)
    assert result.returncode == 0, result.stderr[-2000:]
    log = (tmp_path / "sushi.log").read_text()
    assert log.count('Connected MIDI port "1" to track') == 4, "one for each MIDI channel the pad hears"
    assert '(cc number "7")' in log
    out = signals.read_wav(tmp_path / "out.wav").samples
    before, during = out[: int(0.19 * 48000)], out[int(0.3 * 48000): int(1.1 * 48000)]
    assert float(np.abs(before).max()) == 0.0
    assert float(np.sqrt((during ** 2).mean())) > 0.01, "JX10 sounded the note"

    wrong = copy.deepcopy(pad)
    wrong["midi"]["track_connections"][0]["port"] = 2  # an input Sushi did not open
    (tmp_path / "wrong.json").write_text(json.dumps(wrong))
    argv = sushi_argv(tmp_path / "wrong.json", tmp_path / "in.wav", tmp_path / "wrong.wav", str(ROOT / "sushi"))
    refused = subprocess.run(argv + ["-L", str(tmp_path / "wrong.log")], cwd=ROOT, env=sushi_env(ROOT),
                             capture_output=True, text=True, timeout=120)
    assert refused.returncode != 0, "Sushi refuses a connection on an input it did not open"
    assert "Invalid port" in (tmp_path / "wrong.log").read_text(), \
        "refused for the port (json_configurator.cpp:330, INVALID_MIDI_PORT), not for anything else"
