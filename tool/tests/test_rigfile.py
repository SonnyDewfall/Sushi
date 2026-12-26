"""A rig as channels and a master (#30), compiled to what Sushi runs.

Most of this is the compiler's arithmetic, checked by construction. The end is
a load through a real Sushi: that a compiled rig loads with its sends pointed
where the compiler pointed them. The render that shows a mono input really does
fill both halves of its channel needs numpy, so it is in test_rigfile_live.py.
"""

from __future__ import annotations

import json
import pytest
import yaml
from rig_fixtures import FROZEN_SRC, frozen

from sushi_rig import rigfile
from sushi_rig.paths import checkout_root
from sushi_rig.rigfile import RigFileError, compile_rig, emit_rig, parse_rig

ROOT = checkout_root()
EXAMPLE = frozen("guitar_vocal")  # the rig as these tests know it (rig_fixtures.py)


def rig_yaml(channels: list[dict], master: dict | None = None, **top) -> dict:
    raw = {"kind": "rig", "schema_version": 1, "name": "test", "channels": channels,
           "master": master or {"output": "monitor-out"}}
    raw.update(top)
    return raw


def channel(name: str, width: str = "mono", input: str | None = None, chain=None) -> list[dict]:
    entry = {"name": name, "input": input or name + "-in", "width": width}
    if chain is not None:
        entry["chain"] = chain
    return [entry]


def problems(raw) -> list[str]:
    with pytest.raises(RigFileError) as caught:
        parse_rig(raw)
    return caught.value.problems


def tracks(raw) -> dict[str, dict]:
    return {t["name"]: t for t in emit_rig(parse_rig(raw))["tracks"]}


# --------------------------------------------------------------------------- #
# Allocation
# --------------------------------------------------------------------------- #

def test_the_example_compiles_to_two_stems_and_a_master():
    config = emit_rig(rigfile.load_rig(EXAMPLE))
    # And the guitar's tuner's track (#58), which has no output.
    assert [t["name"] for t in config["tracks"]] == ["guitar", "vocal", "tuner", "master"]
    by_name = {t["name"]: t for t in config["tracks"]}
    assert by_name["guitar"]["outputs"] == [{"engine_bus": 1, "track_bus": 0}]
    assert by_name["vocal"]["outputs"] == [{"engine_bus": 2, "track_bus": 0}]
    assert by_name["master"]["outputs"] == [{"engine_bus": 0, "track_bus": 0}]
    assert by_name["master"]["inputs"] == []


def test_a_mono_input_uses_one_engine_channel_for_both_halves():
    t = tracks(rig_yaml(channel("guitar") + channel("vocal")))
    assert t["guitar"]["inputs"] == [
        {"engine_channel": 0, "track_channel": 0}, {"engine_channel": 0, "track_channel": 1},
    ]
    assert t["vocal"]["inputs"] == [
        {"engine_channel": 1, "track_channel": 0}, {"engine_channel": 1, "track_channel": 1},
    ]


def test_a_stereo_input_takes_the_next_two_engine_channels():
    t = tracks(rig_yaml(channel("guitar") + channel("keys", "stereo") + channel("vocal")))
    assert t["keys"]["inputs"] == [
        {"engine_channel": 1, "track_channel": 0}, {"engine_channel": 2, "track_channel": 1},
    ]
    assert t["vocal"]["inputs"][0]["engine_channel"] == 3


def test_every_channel_ends_in_a_send_to_the_master_and_the_master_is_last():
    config = emit_rig(parse_rig(rig_yaml(channel("guitar") + channel("vocal"))))
    assert config["tracks"][-1]["name"] == "master"
    # The guitar's tuner's track (#58) is no channel: it sends nowhere.
    assert config["tracks"][-2]["name"] == rigfile.TUNER_TRACK
    for track in config["tracks"][:-2]:
        last = track["plugins"][-1]
        assert last == {"name": f"{track['name']}_send", "type": "internal", "uid": rigfile.SEND_UID}
    assert config["tracks"][-1]["plugins"][0]["uid"] == rigfile.RETURN_UID
    # And the master ends with the compiler's limiter (#137), at its fixed settings.
    assert config["tracks"][-1]["plugins"][-1] == {
        "name": "master_limiter", "type": "lv2", "uri": "http://drobilla.net/plugins/mda/Limiter"}
    assert config["initial_state"] == [
        {"processor": "guitar_send", "properties": {"destination_name": "master_return"}},
        {"processor": "vocal_send", "properties": {"destination_name": "master_return"}},
        {"processor": "master_limiter", "bypassed": False,
         "parameters": {"Thresh": 0.975, "Output": 0.5, "Release": 0.5, "Attack": 0.15, "Knee": 0.0}},
        # And the guitar's tuner (#58): always on, its MIDI out pinned off.
        {"processor": "guitar_tuner", "bypassed": False, "parameters": {"MIDI_ON": 0.0}},
    ]


def test_the_master_chain_follows_the_return_and_the_limiter_follows_it():
    raw = rig_yaml(channel("guitar"), {"output": "monitor-out", "chain": [{"name": "ceiling", "uri": "http://drobilla.net/plugins/mda/Limiter"}]})
    assert [p["name"] for p in tracks(raw)["master"]["plugins"]] == ["master_return", "ceiling", "master_limiter"]


def test_roles_are_carried_for_the_patchbay():
    spec, _ = compile_rig(parse_rig(rig_yaml(channel("guitar", input="guitar-in"))))
    by_name = {t.name: t for t in spec.tracks}
    assert by_name["guitar"].source == "guitar-in" and by_name["guitar"].sink is None
    assert by_name["master"].sink == "monitor-out" and by_name["master"].source is None


# --------------------------------------------------------------------------- #
# The ceiling
# --------------------------------------------------------------------------- #

def test_three_channels_fit_and_a_fourth_is_refused_with_the_arithmetic():
    three = channel("a") + channel("b") + channel("c")
    assert len(emit_rig(parse_rig(rig_yaml(three)))["tracks"]) == 4
    (problem,) = problems(rig_yaml(three + channel("d")))
    assert problem == (
        "4 channels need 10 outputs — 2 for the master and 2 for each channel's stem — "
        "and Sushi has 8, so a rig has at most 3 channels"
    )


def test_inputs_are_counted_by_width():
    """Three stereo channels fit the outputs but need six inputs, which fits;
    the arithmetic is shown when it does not."""
    rig = rigfile.Rig("t", tuple(
        rigfile.Channel(n, "x", "stereo") for n in "abcde"
    ), rigfile.Master("out"))
    found = rigfile.check_rig(rig)
    assert "the channels need 10 inputs (a 2 + b 2 + c 2 + d 2 + e 2) and Sushi has 8" in found


# --------------------------------------------------------------------------- #
# Refusals
# --------------------------------------------------------------------------- #

def test_a_misspelt_key_is_refused_not_ignored():
    raw = rig_yaml([{"name": "keys", "input": "keys-in", "widht": "stereo"}])
    found = problems(raw)
    assert any("unknown key 'widht'" in p for p in found)
    assert any("width must be one of mono, stereo" in p for p in found)


def test_a_version_this_tool_does_not_read_is_refused():
    found = problems(rig_yaml(channel("guitar"), schema_version=2))
    assert found == ["schema_version 2 is not one this tool reads (it reads 1)"]


def test_names_the_compiler_owns_are_refused_by_name():
    found = problems(rig_yaml(
        channel("master") + channel("guitar", chain=[{"name": "guitar_send", "uri": "http://drobilla.net/plugins/mda/Limiter"}])
    ))
    assert any(p.startswith("channel 'master': a name the compiler gives") for p in found)
    assert any("plugin 'guitar_send' has a name the compiler gives" in p for p in found)


@pytest.mark.parametrize("name", ["master_return", "vocal_send"])
def test_a_channel_named_like_a_send_or_the_return_is_refused(name):
    found = problems(rig_yaml(channel("vocal") + channel(name)))
    assert any(p.startswith(f"channel {name!r}: a name the compiler gives") for p in found)


def test_a_hand_built_rig_with_a_bad_width_is_a_problem_not_a_crash():
    rig = rigfile.Rig("t", (rigfile.Channel("a", "in", "Mono"),), rigfile.Master("out"))
    with pytest.raises(RigFileError, match="width must be one of mono, stereo"):
        compile_rig(rig)


def test_a_name_that_cannot_be_a_stem_is_refused():
    found = problems(rig_yaml(channel("Lead Guitar")))
    assert any("channel 'Lead Guitar': a name must match" in p for p in found)


def test_every_problem_is_reported_at_once():
    raw = {"kind": "rig", "schema_version": 1, "name": "t",
           "channels": [{"name": "a", "width": "wide"}, "b"], "extra": 1}
    found = problems(raw)
    assert len(found) == 5, found


def test_a_v1_rig_is_not_mistaken_for_one():
    v1 = yaml.safe_load((FROZEN_SRC / "guitar_vocal.yaml").read_text())
    assert not rigfile.is_rig_file(v1)
    assert rigfile.is_rig_file(yaml.safe_load(EXAMPLE.read_text()))


# --------------------------------------------------------------------------- #
# Captured state
# --------------------------------------------------------------------------- #

def test_a_capture_keeps_its_values_but_not_a_moved_send_or_return():
    """A player who moves a pedal on the panel and saves keeps the move; the
    send and return stay where the monitor path needs them."""
    captured = {
        "processors": {
            "guitar_send": {"parameters": {"gain": 0.4}, "properties": {"destination_name": "nowhere"}},
            "guitar_delay": {"parameters": {"Delay": 0.2}},
        },
        "tracks": {
            "guitar": ["guitar_send", "guitar_delay", "guitar_room"],
            "master": ["ceiling", "master_return"],
        },
    }
    raw = rig_yaml(
        channel("guitar", chain=[{"name": "guitar_room", "uri": "urn:ardour:a-reverb"}, {"name": "guitar_delay", "uri": "http://drobilla.net/plugins/mda/Delay"}]),
        {"output": "monitor-out", "chain": [{"name": "ceiling", "uri": "http://drobilla.net/plugins/mda/Limiter"}]},
    )
    config = emit_rig(parse_rig(raw), captured)
    by_name = {t["name"]: t for t in config["tracks"]}
    assert [p["name"] for p in by_name["guitar"]["plugins"]] == ["guitar_delay", "guitar_room", "guitar_send"]
    assert [p["name"] for p in by_name["master"]["plugins"]] == ["master_return", "ceiling", "master_limiter"]
    state = {e["processor"]: e for e in config["initial_state"]}
    assert state["guitar_send"]["properties"] == {"destination_name": "master_return"}
    assert state["guitar_send"]["parameters"] == {"gain": 0.4}
    assert state["guitar_delay"]["parameters"] == {"Delay": 0.2}


def test_a_plugin_added_after_a_capture_still_comes_before_the_send():
    """emit appends what a capture does not mention, which once put it after
    the send: heard in the stem, missing from the monitors."""
    raw = rig_yaml(channel("guitar", chain=[{"name": "a", "uri": "http://drobilla.net/plugins/mda/DeEss"}, {"name": "b", "uri": "http://drobilla.net/plugins/mda/Dynamics"}]))
    for order in (["a", "guitar_send"], []):
        config = emit_rig(parse_rig(raw), {"tracks": {"guitar": order}})
        assert [p["name"] for p in config["tracks"][0]["plugins"]][-1] == "guitar_send", order


def test_a_state_file_with_null_properties_is_read(tmp_path):
    config = emit_rig(parse_rig(rig_yaml(channel("guitar"))),
                      {"processors": {"guitar_send": {"properties": None}}})
    (entry,) = [e for e in config["initial_state"] if e["processor"] == "guitar_send"]
    assert entry["properties"] == {"destination_name": "master_return"}


@pytest.mark.parametrize("kind", ["Rig", None])
def test_a_rig_file_with_its_kind_wrong_is_refused_not_emitted_empty(tmp_path, kind):
    from sushi_rig.cli import main

    raw = rig_yaml(channel("guitar"))
    if kind is None:
        del raw["kind"]
    else:
        raw["kind"] = kind
    path = tmp_path / "rig.yaml"
    path.write_text(yaml.safe_dump(raw))
    with pytest.raises(SystemExit) as caught:
        main(["emit", str(path), "-o", str(tmp_path / "x.json"), "--no-verify"])
    assert "kind must be 'rig'" in str(caught.value.code)
    assert not (tmp_path / "x.json").exists()


def test_the_tools_that_read_tracks_refuse_a_rig_file_by_name():
    """save, push, probes and the patchbay read tracks; given a rig file they
    would have run a rig with none."""
    from sushi_rig.spec import RigSpec

    with pytest.raises(ValueError, match="channels-and-master rig file"):
        RigSpec.load(EXAMPLE)


def test_the_command_emits_either_kind(tmp_path):
    from sushi_rig.cli import main

    out = tmp_path / "gv.json"
    assert main(["emit", str(EXAMPLE), "-o", str(out), "--no-verify"]) == 0
    assert json.loads(out.read_text())["tracks"][-1]["name"] == "master"
    v1 = tmp_path / "v1.json"
    assert main(["emit", str(FROZEN_SRC / "guitar_vocal.yaml"), "-o", str(v1), "--no-verify"]) == 0
    assert "master" not in [t["name"] for t in json.loads(v1.read_text())["tracks"]]


def test_the_command_refuses_a_bad_rig_with_every_problem(tmp_path):
    from sushi_rig.cli import main

    bad = tmp_path / "bad.yaml"
    bad.write_text(yaml.safe_dump(rig_yaml(channel("a") + channel("b") + channel("c") + channel("d"))))
    with pytest.raises(SystemExit) as caught:
        main(["emit", str(bad), "-o", str(tmp_path / "x.json"), "--no-verify"])
    assert "at most 3 channels" in str(caught.value.code)


# --------------------------------------------------------------------------- #
# A rig's version number, dropped (#143)
# --------------------------------------------------------------------------- #

VERSIONED = """\
# A rig saved before the format dropped its version number.
kind: rig
schema_version: 1
name: old
meta:
  version: '1.0'   # MAJOR.MINOR, by a rule nothing enforced
  status: stable
channels:
- name: board
  input: guitar-in
  width: mono
  chain:
  - name: drive
    uri: http://drobilla.net/plugins/mda/Overdrive
    parameters:
      Drive: 0.5
master:
  output: monitor-out
  chain: []
"""


def test_a_rig_file_that_still_has_a_version_loads_and_says_nothing(tmp_path, capsys, caplog, recwarn):
    """Ignored silently, and kept out of the compiled config: nothing ever
    read it, so there is nothing to tell anyone, and a note would be said at
    every compile until the file's next save. The rest of `meta` is kept."""
    path = tmp_path / "old.yaml"
    path.write_text(VERSIONED)
    rig = rigfile.load_rig(path)
    assert rig.meta == {"status": "stable"}
    config = emit_rig(rig)
    assert config["_meta"] == {"name": "old", "status": "stable"}
    assert capsys.readouterr() == ("", "")
    assert caplog.records == [] and len(recwarn) == 0
    # The same file without the line compiles to the very same config.
    assert emit_rig(parse_rig(yaml.safe_load(VERSIONED.replace("  version: '1.0'   # MAJOR.MINOR, by a rule "
                                                               "nothing enforced\n", "")))) == config


def test_a_save_writes_the_file_without_its_version(tmp_path):
    """In place and as a new name (Save and Save as are both `save_rig`): the
    line goes, and only that line; a `meta` that held only a version goes too."""
    from sushi_rig.save import save_rig

    path = tmp_path / "old.yaml"
    path.write_text(VERSIONED)
    state = {"processors": {"drive": {"parameters": {"Drive": 0.5}}}, "tracks": {"board": ["drive"]}}
    save_rig("old", path, state=state)
    assert path.read_text() == VERSIONED.replace(
        "  version: '1.0'   # MAJOR.MINOR, by a rule nothing enforced\n", "")

    path.write_text(VERSIONED)
    copy_ = save_rig("old-copy", path, state=state)
    assert yaml.safe_load(copy_.read_text())["meta"] == {"status": "stable"}
    assert path.read_text() == VERSIONED, "Save as leaves the rig it was made from as it was"

    only = VERSIONED.replace("  status: stable\n", "")
    path.write_text(only)
    save_rig("old", path, state=state)
    assert "meta" not in yaml.safe_load(path.read_text())
    assert path.read_text() == only.replace("meta:\n  version: '1.0'   # MAJOR.MINOR, by a rule nothing "
                                            "enforced\n", "")


def test_a_new_rig_and_a_copied_channel_have_no_version():
    """New rig writes no `meta`, and a channel copied from a rig that has a
    version takes its chain and level, never the rig's `meta`."""
    from sushi_rig import rigedit

    source = yaml.safe_load(VERSIONED)["channels"][0]
    request = {"name": "board", "input": "guitar-in", "width": "mono"}
    raw = rigedit.new_rig("fresh", [rigedit.channel_entry(request, source)], "monitor-out")
    assert "meta" not in raw and "version" not in json.dumps(raw).replace("schema_version", "")
    assert raw["channels"][0]["chain"] == source["chain"]
    parse_rig(raw)


# --------------------------------------------------------------------------- #
# Against a real Sushi
#
# The renders that need numpy are in test_rigfile_live.py, so a machine without
# numpy still runs everything above and this.
# --------------------------------------------------------------------------- #

SUSHI = ROOT / "sushi"
# And the rig's plugins/: every config `emit_rig` writes has the master's
# limiter in it, which Sushi loads from there, chains emptied or not.
needs_sushi = pytest.mark.skipif(
    not SUSHI.exists() or not (ROOT / "plugins").is_dir(),
    reason="needs the Sushi binary and the rig's plugins",
)


@needs_sushi
@pytest.mark.slow
def test_the_example_loads_with_its_sends_pointed_at_the_master(tmp_path):
    """Loaded headless, and its state read back: `verify` diffs what Sushi holds
    against what the config asked for, including each send's destination."""
    from sushi_rig.verify import verify

    config = tmp_path / "guitar_vocal_v2.json"
    config.write_text(json.dumps(emit_rig(rigfile.load_rig(EXAMPLE)), indent=2))
    assert verify(config, str(SUSHI)) == []


# --------------------------------------------------------------------------- #
# Values a person can type that are not the shape asked for
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("width", [["mono"], {"mono": 1}, 1, None])
def test_a_width_that_is_not_a_word_is_a_problem_not_a_traceback(width):
    """`width: [mono]` is unhashable, and `in` on the widths raised TypeError
    where every other bad value is named."""
    raw = rig_yaml(channel("a"))
    raw["channels"][0]["width"] = width
    assert any("width must be one of mono, stereo" in p for p in problems(raw))


def test_a_strip_that_names_no_gain_pan_or_mute_is_refused():
    """`strip: {}` compiled to an initial_state entry holding only the
    processor, which nothing here has ever sent to Sushi."""
    raw = rig_yaml(channel("a"))
    raw["channels"][0]["strip"] = {}
    assert any("channel 'a': strip must name gain, pan or mute" in p for p in problems(raw))


@pytest.mark.parametrize("strip", [{"volume": 1.0}, {"gain": 0.833333, "volume": 1.0}])
def test_a_strip_key_that_is_not_gain_pan_or_mute_is_refused_even_beside_one_that_is(strip):
    """`{gain: .., volume: 1.0}` compiled a track parameter `volume`."""
    raw = rig_yaml(channel("a"))
    raw["channels"][0]["strip"] = strip
    assert any("channel 'a': strip may only name gain, pan or mute, not volume" in p
               for p in problems(raw))


def test_a_strip_naming_one_of_the_three_is_still_read():
    raw = rig_yaml(channel("a"))
    raw["channels"][0]["strip"] = {"mute": 0.0}
    assert parse_rig(raw).settings["a"] == {"parameters": {"mute": 0.0}}


@pytest.mark.parametrize("description", [{"x": 1}, ["a"], 7, False])
def test_a_description_that_is_not_text_is_refused_by_name(description):
    """It was passed through `str()`, so a mapping became its Python repr in
    the emitted `_meta`."""
    found = problems(rig_yaml(channel("a"), description=description))
    assert any(p.startswith("description must be text") for p in found)


def test_the_rig_file_predicate_is_specs_one_not_a_copy():
    from sushi_rig import spec

    assert rigfile.looks_like_rig_file is spec.looks_like_rig_file


def test_a_description_that_is_text_or_absent_is_read():
    assert parse_rig(rig_yaml(channel("a"), description="a clean tone")).description == "a clean tone"
    assert parse_rig(rig_yaml(channel("a"), description=None)).description == ""
    assert parse_rig(rig_yaml(channel("a"))).description == ""


# --------------------------------------------------------------------------- #
# fold_state: a capture written back into the file (#30's last slice)
# --------------------------------------------------------------------------- #

from sushi_rig.rigfile import fold_state  # noqa: E402

FOLD_RAW = {
    "kind": "rig", "schema_version": 1, "name": "two",
    "channels": [{
        "name": "board", "input": "guitar-in", "width": "mono",
        "chain": [
            {"name": "comp", "uri": "http://drobilla.net/plugins/mda/Dynamics", "parameters": {"Ratio": 0.3, "Thresh": 0.5}},
            {"name": "drive", "uri": "http://drobilla.net/plugins/mda/Overdrive", "bypassed": True},
            {"name": "verb", "uri": "http://distrho.sf.net/plugins/MVerb", "program": 2},
        ],
    }],
    "master": {"output": "monitor-out", "chain": [{"name": "lim", "uri": "http://drobilla.net/plugins/mda/Dynamics"}]},
}


def test_fold_state_writes_the_captured_order_and_values_into_the_chain():
    folded = fold_state(FOLD_RAW, {
        "processors": {
            "comp": {"bypassed": False, "parameters": {"Ratio": 0.35}},
            "drive": {"bypassed": False},
            "lim": {"parameters": {"Ceiling": 0.9}},
            "board": {"parameters": {"gain": 0.8}},
            "board_send": {"parameters": {"gain": -6.0}},
        },
        "tracks": {"board": ["drive", "comp", "verb", "board_send"], "master": ["master_return", "lim"]},
    })
    chain = folded["channels"][0]["chain"]
    assert [p["name"] for p in chain] == ["drive", "comp", "verb"], "the panel's order is the file's"
    assert chain[0] == {"name": "drive", "uri": "http://drobilla.net/plugins/mda/Overdrive", "bypassed": False}
    assert chain[1]["parameters"] == {"Ratio": 0.35, "Thresh": 0.5}, "captured over the file's, key by key"
    assert "bypassed" not in chain[1], "false is the default, and the file never said otherwise"
    assert chain[2] == {"name": "verb", "uri": "http://distrho.sf.net/plugins/MVerb", "program": 2}, "untouched when the capture says nothing"
    assert folded["master"]["chain"][0]["parameters"] == {"Ceiling": 0.9}
    assert "strip" not in folded["channels"][0], "a strip moved live is not the file's"
    assert FOLD_RAW["channels"][0]["chain"][0]["parameters"] == {"Ratio": 0.3, "Thresh": 0.5}, "the input is not mutated"


def test_fold_state_a_captured_program_drops_the_previous_programs_parameters():
    folded = fold_state(FOLD_RAW, {"processors": {"comp": {"program": 4}}})
    assert folded["channels"][0]["chain"][0] == {"name": "comp", "uri": "http://drobilla.net/plugins/mda/Dynamics", "program": 4}


def test_fold_state_refuses_a_chain_that_lacks_one_of_the_files_plugins():
    """A plugin removed live: folding used to keep it in its place, so the
    saved file still had it with nothing said (found by review, 2026-11-02)."""
    with pytest.raises(RigFileError, match=r"the running rig lacks comp \(on board\), drive \(on board\), which two has"):
        fold_state(FOLD_RAW, {"tracks": {"board": ["verb"]}})


def test_fold_state_a_track_the_capture_does_not_name_says_nothing():
    folded = fold_state(FOLD_RAW, {"processors": {"comp": {"bypassed": True}}})
    assert [p["name"] for p in folded["channels"][0]["chain"]] == ["comp", "drive", "verb"]


def test_fold_state_a_capture_of_another_rig_is_said_as_that_before_any_chain():
    """Checked before the chains: a capture of another rig whose board holds
    neither of the file's plugins is not told as plugins removed live."""
    with pytest.raises(RigFileError, match="names hall, which two does not have: that is a capture of a different rig") as raised:
        fold_state(FOLD_RAW, {"tracks": {"board": ["hall"]}})
    assert "lacks" not in str(raised.value)


def test_fold_state_refuses_a_capture_of_a_different_rig():
    with pytest.raises(RigFileError, match="names hall, which two does not have"):
        fold_state(FOLD_RAW, {"processors": {"hall": {"parameters": {"Mix": 0.2}}}})


def test_fold_state_never_writes_properties():
    folded = fold_state(FOLD_RAW, {"processors": {"comp": {"properties": {"x": "y"}}}})
    assert "properties" not in folded["channels"][0]["chain"][0]


def test_fold_state_rounds_a_captures_float32_noise_and_writes_no_default_bypass():
    """A capture carries 0.3500000238418579 for 0.35; written as is, every
    parameter line would change on every save. And `bypassed: false` is the
    default, so an entry that never had the key does not gain it."""
    folded = fold_state(FOLD_RAW, {"processors": {
        "comp": {"bypassed": False, "parameters": {"Ratio": 0.3500000238418579, "Thresh": 0.5}},
        "verb": {"bypassed": False},
    }})
    comp, _, verb = folded["channels"][0]["chain"]
    assert comp["parameters"] == {"Ratio": 0.35, "Thresh": 0.5}
    assert "bypassed" not in comp and "bypassed" not in verb
    folded = fold_state(FOLD_RAW, {"processors": {"drive": {"bypassed": False}}})
    assert folded["channels"][0]["chain"][1]["bypassed"] is False, "the file said true, so false is a change"


# --------------------------------------------------------------------------- #
# A channel's level in the mix (#18): the send's gain, in dB in the file
# --------------------------------------------------------------------------- #

from sushi_rig.rigfile import gain_to_level, level_to_gain  # noqa: E402


def _two_channel(level=None):
    raw = {
        "kind": "rig", "schema_version": 1, "name": "two",
        "channels": [
            {"name": "clean", "input": "guitar-in", "width": "mono", "chain": []},
            {"name": "lead", "input": "guitar-in", "width": "mono", "chain": []},
        ],
        "master": {"output": "monitor-out", "chain": []},
    }
    if level is not None:
        raw["channels"][1]["level"] = level
    return raw


def test_a_level_is_the_sends_gain_and_unity_writes_nothing():
    """0 dB is the send's own default, so a channel without a level compiles
    exactly as before: every existing rig's config is unchanged."""
    _, state = compile_rig(parse_rig(_two_channel()))
    assert "parameters" not in state["processors"]["lead_send"]
    _, state = compile_rig(parse_rig(_two_channel(-6.0)))
    assert state["processors"]["lead_send"]["parameters"] == {"gain": level_to_gain(-6.0)}  # emit rounds
    assert state["processors"]["lead_send"]["properties"] == {"destination_name": "master_return"}
    config = emit_rig(parse_rig(_two_channel(-6.0)))
    entry = next(e for e in config["initial_state"] if e["processor"] == "lead_send")
    assert entry["parameters"]["gain"] == round((-6.0 + 120) / 144, 6)


def test_the_units_round_trip_and_unity_is_the_strips_gain():
    from sushi_rig.rigfile import UNITY_STRIP

    assert level_to_gain(0.0) == UNITY_STRIP["gain"]
    assert gain_to_level(level_to_gain(-6.0)) == -6.0
    assert gain_to_level(0.8333330154418945) == 0.0, "a float32 capture of unity reads as 0 dB"
    assert level_to_gain(-120.0) == 0.0 and level_to_gain(24.0) == 1.0


@pytest.mark.parametrize("bad, said", [
    ("loud", "must be a number"), (True, "must be a number"), (30, "outside"), (-121, "outside"),
])
def test_a_level_that_is_not_a_level_is_refused(bad, said):
    with pytest.raises(RigFileError, match=said):
        parse_rig(_two_channel(bad))


def test_a_send_gain_moved_live_is_saved_as_the_channels_level():
    folded = fold_state(_two_channel(), {"processors": {"lead_send": {"parameters": {"gain": level_to_gain(-6.0)}}}})
    assert folded["channels"][1]["level"] == -6.0
    assert "level" not in folded["channels"][0], "a send the capture does not mention is left alone"
    unity = fold_state(_two_channel(), {"processors": {"lead_send": {"parameters": {"gain": 0.8333330154418945}}}})
    assert "level" not in unity["channels"][1], "unity is the default, so nothing is written"
    back = fold_state(_two_channel(-6.0), {"processors": {"lead_send": {"parameters": {"gain": 0.8333330154418945}}}})
    assert back["channels"][1]["level"] == 0.0, "but a file that said -6 is told it is back at 0"
    assert str(back["channels"][1]["level"]) == "0.0", "never -0.0, which YAML would write as such"


def test_a_captured_gain_past_the_sends_range_is_clamped_not_refused():
    assert gain_to_level(1.05) == 24.0 and gain_to_level(-0.1) == -120.0


def test_a_level_written_with_more_precision_than_save_keeps_is_read_to_a_thousandth():
    rig = parse_rig(_two_channel(-6.0004))
    assert rig.channels[1].level == -6.0
    folded = fold_state(_two_channel(-6.0004), {"processors": {"lead_send": {"parameters": {"gain": level_to_gain(-6.0)}}}})
    assert folded["channels"][1]["level"] == -6.0


def test_a_level_saved_into_a_commented_file_lands_after_the_chain(tmp_path):
    """The path a real SAVE takes: fold_state adds `level` to a channel that
    never had one, and write_rig has to insert it into a commented file."""
    import textwrap

    from sushi_rig.rigfile import write_rig
    import yaml

    path = tmp_path / "two.yaml"
    path.write_text(textwrap.dedent("""\
        # Two chains on one guitar.
        kind: rig
        schema_version: 1
        name: two
        channels:
        - name: clean
          input: guitar-in
          width: mono
          chain: []
        # The lead, blended in with the pedal.
        - name: lead
          input: guitar-in
          width: mono
          chain:
          - name: drive   # on for the solos
            uri: http://drobilla.net/plugins/mda/Overdrive
        master:
          output: monitor-out
          chain: []
        """))
    raw = yaml.safe_load(path.read_text())
    folded = fold_state(raw, {"processors": {"lead_send": {"parameters": {"gain": level_to_gain(-6.0)}}}})
    write_rig(path, folded)
    text = path.read_text()
    assert "level: -6.0" in text
    assert "# The lead, blended in with the pedal." in text and "# on for the solos" in text
    assert yaml.safe_load(text)["channels"][1]["level"] == -6.0


# --------------------------------------------------------------------------- #
# The MIDI map (#34): named controls, compiled to Sushi's own mappings
# --------------------------------------------------------------------------- #

from sushi_rig.rigfile import compile_midi  # noqa: E402

MPD218 = {"port": "MPD218:MPD218 Port A", "channel": "all",
          "controls": {"knob1": ("cc", 3), "knob2": ("cc", 9), "pad1": ("note", 36)}}


def _midi_rig(controls, level=-6.0, **extra):
    return {
        "kind": "rig", "schema_version": 1, "name": "two",
        "channels": [
            {"name": "clean", "input": "guitar-in", "width": "mono",
             "chain": [{"name": "comp", "uri": "http://drobilla.net/plugins/mda/Dynamics"}]},
            {"name": "lead", "input": "guitar-in", "width": "mono", "level": level,
             "chain": [{"name": "drive", "uri": "http://drobilla.net/plugins/mda/Overdrive"}, {"name": "hall", "uri": "http://distrho.sf.net/plugins/MaGigaverb"}]},
        ],
        "master": {"output": "monitor-out", "chain": [{"name": "lim", "uri": "http://drobilla.net/plugins/mda/Dynamics"}]},
        "midi": {"controller": "mpd218", "controls": controls, **extra},
    }


def test_a_blend_is_the_agents_crossfade_and_not_a_cc_mapping():
    """#267: Sushi's mapping is a straight line in the send's normalised
    domain, which is linear in dB from -120, so the two opposite mappings a
    blend used to be left the fading channel 60 dB down at the pedal's
    middle. The blend is the agent's binding now, an equal-power crossfade,
    with what the listener needs: the pair (heel first), their sends, their
    levels as normalised gain (each its loudest, so the blend respects the
    mix), and the curve with its ends. Nothing of it is Sushi's."""
    from sushi_rig import midi_listener

    rig = parse_rig(_midi_rig([{"control": "knob1", "blend": ["clean", "lead"]}]))
    section, agent = compile_midi(rig, MPD218)
    assert section == {}, "no cc_mapping for a blend"
    assert agent == [{"control": "knob1", "cc": 3, "channel": "all", "blend": ["clean", "lead"],
                      "sends": ["clean_send", "lead_send"],
                      "levels": [round(level_to_gain(0.0), 6), round(level_to_gain(-6.0), 6)],
                      "curve": "equal-power", "heel": 0, "toe": 127}]
    (binding,) = midi_listener.parse_bindings(agent).controls
    assert binding.action == "blend" and binding.levels == (round(level_to_gain(0.0), 6), round(level_to_gain(-6.0), 6))
    # Beside a sweep, Sushi still gets the sweep and only the sweep.
    rig = parse_rig(_midi_rig([{"control": "knob1", "blend": ["clean", "lead"]},
                               {"control": "knob2", "parameter": "lead/hall/Mix"}]))
    section, agent = compile_midi(rig, MPD218)
    assert [m["plugin_name"] for m in section["cc_mappings"]] == ["hall"]
    assert [a["control"] for a in agent] == ["knob1"]


def test_a_blends_fades_are_each_channels_own_and_compile_heel_first():
    """#222: `fades:` on a blend line, keyed by channel, in whole percent of
    the pedal's travel. The binding carries them as `sends` and `levels`
    are, the heel channel's first, whichever order the file names them in;
    a channel not named fades over the whole travel. Turned round, each
    channel keeps its own."""
    from sushi_rig import midi_listener

    line = {"control": "knob1", "blend": ["clean", "lead"], "fades": {"lead": [30, 100], "clean": [0, 60]}}
    rig = parse_rig(_midi_rig([line]))
    (control,) = rig.midi.controls
    assert control.fade_of("clean") == (0, 60) and control.fade_of("lead") == (30, 100)
    _, agent = compile_midi(rig, MPD218)
    assert agent[0]["fades"] == [[0, 60], [30, 100]]
    (binding,) = midi_listener.parse_bindings(agent).controls
    assert binding.fades == ((0, 60), (30, 100))
    swapped = dict(line, blend=["lead", "clean"])
    _, agent = compile_midi(parse_rig(_midi_rig([swapped])), MPD218)
    assert agent[0]["sends"] == ["lead_send", "clean_send"] and agent[0]["fades"] == [[30, 100], [0, 60]]
    _, agent = compile_midi(parse_rig(_midi_rig([dict(line, fades={"lead": [30, 100]})])), MPD218)
    assert agent[0]["fades"] == [[0, 100], [30, 100]]
    # The file says them back as it wrote them, for the page.
    assert rigfile.control_line(control) == {"control": "knob1", "blend": ["clean", "lead"],
                                     "fades": {"lead": [30, 100], "clean": [0, 60]}}


def test_a_blend_at_the_default_compiles_as_before_with_no_fades():
    """Old files and old compiled configs: a blend with no `fades:`, or with
    both channels over the whole travel, compiles to #267's binding exactly,
    so a config compiled before the cuffs is not behind its file."""
    plain = compile_midi(parse_rig(_midi_rig([{"control": "knob1", "blend": ["clean", "lead"]}])), MPD218)
    even = compile_midi(parse_rig(_midi_rig([{"control": "knob1", "blend": ["clean", "lead"],
                                              "fades": {"clean": [0, 100], "lead": [0, 100]}}])), MPD218)
    assert plain == even and "fades" not in plain[1][0]


@pytest.mark.parametrize("fades, said", [
    ({"clean": [60, 0]}, "clean's fade must be \\[from, to\\]"),
    ({"clean": [50, 50]}, "from below to"),
    ({"clean": [0, 101]}, "from 0 to 100"),
    ({"clean": [-5, 50]}, "from 0 to 100"),
    ({"clean": [0, 60.5]}, "whole percents"),
    ({"clean": [0, True]}, "whole percents"),
    ({"clean": [0]}, "clean's fade must be"),
    ({"vocal": [0, 60]}, "fades names 'vocal', which is not one of the blend's two channels"),
    ([[0, 60], [30, 100]], "fades must be each blended channel's span"),
    ({}, "fades must be each blended channel's span"),
])
def test_a_blends_bad_fades_are_refused_naming_what_is_wrong(fades, said):
    with pytest.raises(RigFileError, match=said):
        parse_rig(_midi_rig([{"control": "knob1", "blend": ["clean", "lead"], "fades": fades}]))


def test_fades_on_anything_but_a_blend_are_refused():
    with pytest.raises(RigFileError, match="fades applies to a blend only"):
        parse_rig(_midi_rig([{"control": "knob1", "mute": "lead", "fades": {"lead": [0, 50]}}]))


def test_a_blend_with_fades_written_in_place_keeps_the_files_comments(tmp_path):
    raw = _midi_rig([{"control": "knob1", "blend": ["clean", "lead"]}])
    path = tmp_path / "two.yaml"
    rigfile.write_rig(path, raw)
    path.write_text("# the two\n" + path.read_text().replace("- control: knob1", "- control: knob1  # the pedal"))
    edited = yaml.safe_load(path.read_text())
    edited["midi"]["controls"][0]["fades"] = {"clean": [0, 60], "lead": [30, 100]}
    rigfile.write_rig(path, edited)
    text = path.read_text()
    assert "# the two" in text and "# the pedal" in text
    assert yaml.safe_load(text)["midi"]["controls"][0]["fades"] == {"clean": [0, 60], "lead": [30, 100]}
    (control,) = rigfile.load_rig(path).midi.controls
    assert control.fades == (("clean", (0, 60)), ("lead", (30, 100)))


def test_a_parameter_compiles_natively_and_a_mute_and_a_bypass_go_to_the_agent():
    """#210: a mute is the agent's, a knob's CC too. Sushi's own mapping of
    one drove the track's `mute`, which acts after the send and was not
    heard; the agent bypasses the send instead, which no CC mapping can."""
    rig = parse_rig(_midi_rig([
        {"control": "knob1", "parameter": "lead/hall/Mix", "range": [0.1, 0.9]},
        {"control": "knob2", "mute": "lead"},
        {"control": "pad1", "bypass": "lead/drive"},
    ], programs="rigs", port=1))
    section, agent = compile_midi(rig, MPD218)
    assert section["cc_mappings"] == [
        {"port": 1, "channel": "all", "cc_number": 3, "plugin_name": "hall", "parameter_name": "Mix",
         "min_range": 0.1, "max_range": 0.9, "mode": "absolute"},
    ]
    assert not any(m["parameter_name"] == "mute" for m in section["cc_mappings"])
    assert agent == [
        {"control": "knob2", "cc": 9, "channel": "all", "mute": "lead"},
        {"control": "pad1", "note": 36, "channel": "all", "bypass": "lead/drive"},
        {"programs": "rigs", "port": 1, "channel": "all"},
    ]


def test_a_note_cannot_sweep_and_an_unknown_control_is_named():
    rig = parse_rig(_midi_rig([{"control": "pad1", "parameter": "lead/hall/Mix"}]))
    with pytest.raises(RigFileError, match="sends a note, which cannot sweep"):
        compile_midi(rig, MPD218)
    rig = parse_rig(_midi_rig([{"control": "expression", "blend": ["clean", "lead"]}]))
    with pytest.raises(RigFileError, match="'expression' is not a control of controller 'mpd218'; it has: knob1, knob2, pad1"):
        compile_midi(rig, MPD218)


@pytest.mark.parametrize("controls, said", [
    ([{"control": "knob1", "blend": ["clean", "bass"]}], "names channel 'bass'"),
    ([{"control": "knob1", "blend": ["clean", "clean"]}], "two different channels"),
    ([{"control": "knob1", "parameter": "lead/verb/Mix"}], "'verb', which is not in lead's chain"),
    ([{"control": "knob1", "mute": "bass"}], "mute names channel 'bass'"),
    ([{"control": "knob1", "mute": "lead"}, {"control": "knob1", "mute": "clean"}], "bound twice"),
])
def test_a_midi_map_that_names_what_the_rig_lacks_is_refused_where_it_compiles(controls, said):
    """#266: what a map's lines name is checked where the map is compiled,
    against its controller (`map_problems` in `compile_midi`), not when the
    file is read, so a line a switch's job wins over can never stop a rig
    from loading. `up`, a switch and every page edit compile, so each is
    still refused there."""
    rig = parse_rig(_midi_rig(controls))
    with pytest.raises(RigFileError, match=said):
        compile_midi(rig, MPD218)
    with pytest.raises(RigFileError, match=said):
        rigfile.emit_rig(rig, controller=MPD218)


@pytest.mark.parametrize("controls, said", [
    ([{"control": "knob1", "parameter": "lead/hall"}], "channel/plugin/parameter"),
    ([{"control": "knob1", "mute": "lead", "bypass": "lead/drive"}], "exactly one of"),
    ([{"control": "knob1", "mute": "lead", "range": [0, 1]}], "range applies to a parameter only"),
    ([{"control": "knob1", "parameter": "lead/hall/Mix", "range": [0, 2]}], "two numbers from 0 to 1"),
    ([{"knob": "knob1", "mute": "lead"}], "unknown key"),
])
def test_a_midi_map_that_names_what_the_rig_lacks_or_the_wrong_shape_is_refused(controls, said):
    with pytest.raises(RigFileError, match=said):
        parse_rig(_midi_rig(controls))


def test_a_rig_with_a_map_still_compiles_for_routing_but_not_to_a_config_without_its_controller():
    """The patchbay and the probes read a rig's routing through compile_rig
    and must not need the controller; writing a config must, since a rig
    running without its pedals would be the silent failure."""
    rig = parse_rig(_midi_rig([{"control": "knob1", "blend": ["clean", "lead"]}]))
    spec, _ = compile_rig(rig)
    assert [t.name for t in spec.tracks] == ["clean", "lead", "tuner", "master"] and spec.midi == {}
    with pytest.raises(RigFileError, match="written for controller 'mpd218', and no controller was given"):
        emit_rig(rig)
    config = emit_rig(rig, controller=MPD218)
    # A blend is the agent's (#267): its binding, and no cc_mapping.
    assert "midi" not in config and [b["blend"] for b in config[rigfile.AGENT_BINDINGS]] == [["clean", "lead"]]


def test_a_rig_without_a_map_compiles_as_before():
    rig = parse_rig(_two_channel())
    assert "midi" not in emit_rig(rig)


@needs_sushi
@pytest.mark.slow
def test_a_rig_with_a_midi_map_loads_in_sushi_with_its_mappings(tmp_path):
    """The one thing the pure tests cannot settle: that Sushi 1.3.0 accepts
    what `compile_midi` writes (port 0, channel "all", a mapping on a send's
    gain, `midi_inputs` in the host config, and the agent's bindings beside
    it: a volume's heel and a mute) and still loads the rig. (A blend was
    the two mappings on the sends' gain here until #267 made it the
    agent's: a volume is what maps a send's gain now.) Headless, through `verify`, which also reads
    every send's destination back. Every chain the rig names is emptied
    first, the master's included: a made-up LV2 URI fails to load with
    "Failed to load tracks", which is how the first version of this test
    failed in CI. What the compiler adds itself stays, the master's limiter
    and the guitar's tuner, so Sushi still loads those from the rig's
    plugins/, which `needs_sushi` asks for."""
    from sushi_rig.verify import verify

    rig = parse_rig(_midi_rig([
        {"control": "knob1", "volume": "clean"},
        {"control": "knob2", "mute": "lead"},
    ]))
    for channel in rig.channels:
        object.__setattr__(channel, "chain", ())
    object.__setattr__(rig.master, "chain", ())
    config = tmp_path / "two_midi.json"
    config.write_text(json.dumps(emit_rig(rig, controller=MPD218), indent=2))
    assert verify(config, str(SUSHI)) == []


def test_the_agents_bindings_and_the_midi_port_are_written_into_the_config():
    """What Sushi cannot serve (a bypass, a Program Change) is not dropped: it
    sits in the config under an underscored key Sushi ignores, for the agent,
    and the host opens enough MIDI inputs to hold the map's port."""
    from sushi_rig.rigfile import AGENT_BINDINGS

    rig = parse_rig(_midi_rig([
        {"control": "knob1", "blend": ["clean", "lead"]},
        {"control": "pad1", "bypass": "lead/drive"},
    ], programs="rigs", port=1))
    config = emit_rig(rig, controller=MPD218, captured={"processors": {"drive": {"bypassed": True}}})
    assert config["host_config"]["midi_inputs"] == 2
    assert config[AGENT_BINDINGS] == [
        {"control": "knob1", "cc": 3, "channel": "all", "blend": ["clean", "lead"],
         "sends": ["clean_send", "lead_send"], "levels": [round(level_to_gain(0.0), 6), round(level_to_gain(-6.0), 6)],
         "curve": "equal-power", "heel": 0, "toe": 127},
        {"control": "pad1", "note": 36, "channel": "all", "bypass": "lead/drive"},
        {"programs": "rigs", "port": 1, "channel": "all"},
    ]
    state = {entry["processor"]: entry for entry in config["initial_state"]}
    assert state["drive"]["bypassed"] is True, "the capture still merges"
    assert AGENT_BINDINGS not in state, "the bindings are not a processor"


@pytest.mark.parametrize("value", ["two", -1, 1.5, True, [1]])
def test_a_host_midi_inputs_that_is_not_a_count_is_a_rig_file_problem(value):
    """`compile_rig` reads host.midi_inputs to size the MIDI inputs, and used
    to meet a string there as a bare ValueError from `int()`. It is checked
    with the rest of the file, by name, like every other rig-file problem."""
    raw = _midi_rig([{"control": "knob1", "blend": ["clean", "lead"]}])
    raw["host"] = {"samplerate": 48000, "midi_inputs": value}
    assert any("host.midi_inputs must be a whole number, 0 or more" in p for p in problems(raw))


def test_a_rig_built_directly_with_a_bad_midi_inputs_is_refused_by_the_compiler_not_a_typeerror():
    """`compile_rig` runs `check_rig`, so the count is checked there, not
    only on the way in from a file."""
    import dataclasses

    rig = parse_rig(_midi_rig([{"control": "knob1", "blend": ["clean", "lead"]}]))
    rig = dataclasses.replace(rig, host={"samplerate": 48000, "midi_inputs": "two"})
    with pytest.raises(RigFileError, match="host.midi_inputs must be a whole number"):
        compile_rig(rig, MPD218)


def test_an_empty_midi_inputs_is_none_given_as_it_always_was():
    """`midi_inputs:` with no value is YAML null, which the compiler has
    always read as 0; it is not a problem with the file."""
    raw = _midi_rig([{"control": "knob1", "blend": ["clean", "lead"]}], port=1)
    raw["host"] = {"samplerate": 48000, "midi_inputs": None}
    assert emit_rig(parse_rig(raw), controller=MPD218)["host_config"]["midi_inputs"] == 2


def test_a_host_midi_inputs_that_is_a_count_is_kept_and_raised_to_the_maps_port():
    raw = _midi_rig([{"control": "knob1", "blend": ["clean", "lead"]}], port=2)
    raw["host"] = {"samplerate": 48000, "midi_inputs": 1}
    assert emit_rig(parse_rig(raw), controller=MPD218)["host_config"]["midi_inputs"] == 3
    raw["host"]["midi_inputs"] = 5
    assert emit_rig(parse_rig(raw), controller=MPD218)["host_config"]["midi_inputs"] == 5


def test_the_agents_bindings_are_their_own_part_of_the_compiled_state_not_a_processor():
    """They used to ride in `fixed["processors"]` under a pseudo-processor
    name, which every reader of that map took for a processor."""
    rig = parse_rig(_midi_rig([{"control": "pad1", "bypass": "lead/drive"}], programs="rigs"))
    _, fixed = compile_rig(rig, MPD218)
    assert fixed["agent"] == [
        {"control": "pad1", "note": 36, "channel": "all", "bypass": "lead/drive"},
        {"programs": "rigs", "port": 0, "channel": "all"},
    ]
    assert all(isinstance(entry, dict) for entry in fixed["processors"].values())
    assert "_midi_agent" not in fixed["processors"]
    _, plain = compile_rig(parse_rig(_two_channel()))
    assert "agent" not in plain, "a rig without a map has nothing for the agent"


def test_a_parameter_whose_sushi_name_holds_a_slash_is_the_whole_rest_of_the_target():
    """#210's review: SWH lcrDelay's mix is called "Dry/Wet level" in Sushi
    (config/electric-delay.json), so a target is split at its first two
    slashes and the parameter is everything after them."""
    rig = parse_rig(_midi_rig([{"control": "knob1", "parameter": "lead/hall/Dry/Wet level"}]))
    (control,) = rig.midi.controls
    assert control.target == "lead/hall/Dry/Wet level"
    section, _ = compile_midi(rig, MPD218)
    (mapping,) = section["cc_mappings"]
    assert (mapping["plugin_name"], mapping["parameter_name"]) == ("hall", "Dry/Wet level")
    # A bypass stays channel/plugin exactly: a processor's name has no slash.
    with pytest.raises(RigFileError, match="bypass must be channel/plugin"):
        parse_rig(_midi_rig([{"control": "pad1", "bypass": "lead/hall/x"}]))


@pytest.mark.parametrize("target", ["lead//Mix", "/hall/Mix", "lead/hall/"])
def test_a_parameter_target_with_an_empty_segment_is_refused(target):
    with pytest.raises(RigFileError, match="channel/plugin/parameter"):
        parse_rig(_midi_rig([{"control": "knob1", "parameter": target}]))


def test_emit_does_not_write_a_blended_channels_captured_gain_into_the_config():
    """The other write path to the same hazard `fold_state` closes: a
    capture taken with the pedal at toe holds both sends at the pedal's
    positions, and writing them into `initial_state` brings the rig up with
    one channel silent until the pedal first moves. The compiler's value (the
    channel's level) wins for a blended channel; an unblended channel's
    captured gain is still the level it was moved to."""
    raw = _midi_rig([{"control": "knob1", "blend": ["clean", "lead"]}])
    raw["channels"].append({"name": "vox", "input": "guitar-in", "width": "mono", "chain": []})
    captured = {"processors": {
        "clean_send": {"parameters": {"gain": 0.0}},
        "lead_send": {"parameters": {"gain": level_to_gain(-40.0)}},
        "vox_send": {"parameters": {"gain": level_to_gain(-9.0)}},
    }}
    config = emit_rig(parse_rig(raw), captured=captured, controller=MPD218)
    gains = {entry["processor"]: (entry.get("parameters") or {}).get("gain")
             for entry in config["initial_state"] if entry["processor"].endswith("_send")}
    assert gains["lead_send"] == round(level_to_gain(-6.0), 6), "the level in the file, not the pedal's position"
    assert gains.get("clean_send") is None, "unity writes nothing; the capture's silence is not written either"
    assert gains["vox_send"] == round(level_to_gain(-9.0), 6), "an unblended channel's capture still merges"


def test_fold_state_does_not_save_a_blended_channels_gain_as_its_level():
    """A blend drives both sends' gain, so at save time the gain is the
    pedal's position, not the channel's level; folding it would make the
    next blend silent at every position. An unblended channel's gain is
    still the level (#18)."""
    raw = _midi_rig([{"control": "knob1", "blend": ["clean", "lead"]}])
    raw["channels"].append({"name": "vox", "input": "guitar-in", "width": "mono", "chain": []})
    folded = fold_state(raw, {"processors": {
        "clean_send": {"parameters": {"gain": level_to_gain(-40.0)}},
        "lead_send": {"parameters": {"gain": level_to_gain(-1.0)}},
        "vox_send": {"parameters": {"gain": level_to_gain(-9.0)}},
    }})
    assert "level" not in folded["channels"][0]
    assert folded["channels"][1]["level"] == -6.0
    assert folded["channels"][2]["level"] == -9.0


# --------------------------------------------------------------------------- #
# The pedalboard (#191): a typed device's controls, and a pedal on a volume
# --------------------------------------------------------------------------- #

# `MachineSpec.controller("fbv")` for the machine files' FBV entry (#224: A
# and B free, C Next and D Mute all), with B latching to show both
# behaviours on switches a rig's map may take (#266: C's and D's jobs win).
FBV = {
    "port": "FBV Express Mk II:FBV Express Mk II MIDI 1", "channel": 0, "type": "pedal",
    "controls": {"a": ("cc", 20), "b": ("cc", 21), "c": ("cc", 22), "d": ("cc", 23), "pedal": ("cc", 7)},
    "model": {
        "a": {"kind": "switch", "behaviour": "momentary", "range": None, "job": None},
        "b": {"kind": "switch", "behaviour": "latching", "range": None, "job": None},
        "c": {"kind": "switch", "behaviour": "momentary", "range": None, "job": "next"},
        "d": {"kind": "switch", "behaviour": "momentary", "range": None, "job": "mute-all"},
        "pedal": {"kind": "expression", "behaviour": None, "range": [0, 127], "job": None},
    },
}


def _fbv_rig(controls, level=-6.0):
    return parse_rig(_midi_rig(controls, level=level, controller="fbv"))


def test_a_pedal_on_a_channels_volume_runs_from_40_db_down_to_the_channels_own_level():
    """The toe is the rig file's level for that channel and never above it;
    the floor is 40 dB below it (half the travel about 20 dB down, not 60), and
    the heel's silence is the agent's, told the heel and the mapping's ends."""
    section, agent = compile_midi(_fbv_rig([{"control": "pedal", "volume": "lead"}]), FBV)
    assert section["cc_mappings"] == [
        {"port": 0, "channel": 0, "cc_number": 7, "plugin_name": "lead_send", "parameter_name": "gain",
         "min_range": round(level_to_gain(-46.0), 6), "max_range": round(level_to_gain(-6.0), 6),
         "mode": "absolute"}]
    assert agent == [{"control": "pedal", "cc": 7, "channel": 0, "snap": "lead", "heel": 0,
                      "low": round(level_to_gain(-46.0), 6), "high": round(level_to_gain(-6.0), 6)}]
    (unity,) = compile_midi(_fbv_rig([{"control": "pedal", "volume": "clean"}]), FBV)[0]["cc_mappings"]
    assert unity["max_range"] == round(level_to_gain(0.0), 6)
    half = rigfile.gain_to_level(unity["min_range"] + (unity["max_range"] - unity["min_range"]) * 64 / 127)
    assert -21 < half < -19, half


def test_a_momentary_switch_toggles_through_the_agent_and_a_latching_one_is_followed():
    """Sushi's own mapping follows the value: on a momentary footswitch that
    is "muted while held". So a momentary switch's mute goes to the agent,
    marked to toggle; a latching one's goes to the agent too (#210), marked
    to follow its value, since the mute is the send's bypass."""
    section, agent = compile_midi(_fbv_rig([
        {"control": "a", "mute": "lead"},
        {"control": "b", "bypass": "lead/drive"},
    ]), FBV)
    assert agent == [
        {"control": "a", "cc": 20, "channel": 0, "mute": "lead", "switch": "momentary"},
        {"control": "b", "cc": 21, "channel": 0, "bypass": "lead/drive", "switch": "latching"},
    ]
    assert section == {}
    latching = dict(FBV, model={**FBV["model"], "a": dict(FBV["model"]["a"], behaviour="latching")})
    section, agent = compile_midi(_fbv_rig([{"control": "a", "mute": "lead"}]), latching)
    assert agent == [{"control": "a", "cc": 20, "channel": 0, "mute": "lead", "switch": "latching"}]
    assert section == {}


def test_the_agent_reads_what_the_compiler_writes_for_a_footswitch():
    from sushi_rig.midi_listener import parse_bindings

    _, agent = compile_midi(_fbv_rig([{"control": "a", "mute": "lead"},
                                      {"control": "b", "bypass": "lead/drive"}]), FBV)
    parsed = parse_bindings(agent)
    assert [(b.control, b.action, b.switch) for b in parsed.controls] == [
        ("a", "mute", "momentary"), ("b", "bypass", "latching")]


def test_a_rigs_line_on_a_switch_with_a_job_is_not_compiled_and_said():
    """#266: a job always wins. C's Next and D's Mute all are the switch's on
    every rig, so a rig file's own line on C or D is left out of the compile,
    not refused (an older rig file still plays), with a warning naming the
    rig, the control, its job and the line. A and B are free, as any switch
    is; an older machine file's A (previous-rig) wins in the same way."""
    old = dict(FBV, model={**FBV["model"], "a": dict(FBV["model"]["a"], job="previous-rig")})
    rig = _fbv_rig([{"control": "a", "bypass": "lead/drive"}, {"control": "b", "mute": "lead"},
                    {"control": "c", "bypass": "lead/drive"}, {"control": "d", "mute": "clean"}])
    _, agent = compile_midi(rig, old)
    assert [(a["control"], "bypass" if "bypass" in a else "mute") for a in agent] == [("b", "mute")]
    ignored = rigfile.ignored_controls(rig, old)
    assert [(i["control"], i["job"], i["line"]) for i in ignored] == [
        ("a", "previous-rig", {"control": "a", "bypass": "lead/drive"}),
        ("c", "next", {"control": "c", "bypass": "lead/drive"}),
        ("d", "mute-all", {"control": "d", "mute": "clean"})]
    assert ignored[1]["warning"] == (
        f"{rig.name}: C is Next on every rig (its job in the machine file), so this rig's "
        "`{control: c, bypass: lead/drive}` is not used: drop the line from the rig file's midi:, or give C "
        "another job, or none, in the machine file")
    assert "D is Mute all on every rig" in ignored[2]["warning"]
    assert "A is Previous on every rig" in ignored[0]["warning"]
    assert rigfile.ignored_controls(rig, None) == [], "no controller to read the map against: nothing said"
    assert rigfile.ignored_controls(_fbv_rig([{"control": "a", "bypass": "lead/drive"}]), FBV) == []


def test_a_line_on_a_switch_with_a_job_is_not_used_whatever_it_binds():
    """#266: what the line asks for does not matter, a binding a switch
    cannot take included: the job wins, so the line is left out with the
    warning rather than refused."""
    rig = _fbv_rig([{"control": "c", "volume": "lead"}, {"control": "pedal", "volume": "clean"}])
    section, agent = compile_midi(rig, FBV)
    assert [m["plugin_name"] for m in section["cc_mappings"]] == ["clean_send"]
    assert [a["control"] for a in agent] == ["pedal"]
    assert [i["line"] for i in rigfile.ignored_controls(rig, FBV)] == [{"control": "c", "volume": "lead"}]


def test_the_compiled_config_carries_the_warning_for_up(tmp_path):
    """#266: `compile_rig` keeps the warnings in the config's `_meta`
    (`MIDI_IGNORED`), which `up` says (`prepare_rig`, through
    `ignored_warnings`); a rig with none carries no key, so every other
    rig compiles exactly as before."""
    rig = _fbv_rig([{"control": "c", "bypass": "lead/drive"}, {"control": "a", "mute": "lead"}])
    config = rigfile.emit_rig(rig, controller=FBV)
    (said,) = rigfile.ignored_warnings(config)
    assert said.startswith(f"{rig.name}: C is Next on every rig") and "{control: c, bypass: lead/drive}" in said
    assert [e["control"] for e in config[rigfile.AGENT_BINDINGS]] == ["a"]
    plain = rigfile.emit_rig(_fbv_rig([{"control": "a", "mute": "lead"}]), controller=FBV)
    assert rigfile.MIDI_IGNORED not in plain["_meta"] and rigfile.ignored_warnings(plain) == []
    assert rigfile.ignored_warnings({}) == [] and rigfile.ignored_warnings({"_meta": {rigfile.MIDI_IGNORED: 3}}) == []


@pytest.mark.parametrize("controls, said", [
    ([{"control": "a", "volume": "lead"}], "'a' is a switch, which can take bypass or mute, not a volume"),
    ([{"control": "b", "parameter": "lead/hall/Mix"}], "is a switch, which can take bypass or mute, not a parameter"),
    ([{"control": "pedal", "bypass": "lead/drive"}],
     "'pedal' is an expression pedal, which can take volume or parameter or blend, not a bypass"),
    ([{"control": "pedal", "mute": "lead"}], "is an expression pedal, which can take"),
    ([{"control": "e", "mute": "lead"}], "'e' is not a control of controller 'fbv'; it has: a, b, c, d, pedal"),
])
def test_a_control_given_what_its_kind_cannot_take_is_refused(controls, said):
    with pytest.raises(RigFileError, match=said):
        compile_midi(_fbv_rig(controls), FBV)


def test_a_pedal_on_the_masters_volume_is_refused_naming_the_cap():
    with pytest.raises(RigFileError, match=r"cannot drive the master's volume.*#172"):
        compile_midi(_fbv_rig([{"control": "pedal", "volume": "master"}]), FBV)
    with pytest.raises(RigFileError, match="volume names channel 'bass'"):
        compile_midi(_fbv_rig([{"control": "pedal", "volume": "bass"}]), FBV)


def test_an_expression_pedal_may_sweep_any_effects_parameter_the_masters_included():
    section, _ = compile_midi(_fbv_rig([{"control": "pedal", "parameter": "master/lim/Output"}]), FBV)
    assert section["cc_mappings"][0]["plugin_name"] == "lim"


def test_two_controls_on_one_channels_volume_are_refused():
    with pytest.raises(RigFileError, match="knob1 and knob2 both drive lead's volume"):
        compile_midi(parse_rig(_midi_rig([{"control": "knob1", "blend": ["clean", "lead"]},
                                          {"control": "knob2", "volume": "lead"}])), MPD218)


def test_an_untyped_controllers_cc_may_take_a_volume_too():
    section, _ = compile_midi(parse_rig(_midi_rig([{"control": "knob1", "volume": "lead"}])), MPD218)
    assert section["cc_mappings"][0]["plugin_name"] == "lead_send"
    with pytest.raises(RigFileError, match="sends a note, which cannot sweep a volume"):
        compile_midi(parse_rig(_midi_rig([{"control": "pad1", "volume": "lead"}])), MPD218)


def test_a_channel_a_pedal_drives_the_volume_of_is_not_saved_from_its_position():
    """As for a blend: the send's gain is the pedal's position, so SAVE must
    not fold it into the level (the pedal's top), and the page says the
    volume is the pedal's."""
    raw = _midi_rig([{"control": "pedal", "volume": "lead"}], controller="fbv")
    rig = parse_rig(raw)
    assert rigfile.blended_channels(rig) == {"lead"}
    assert rigfile.blend_controls(rig) == {"lead": "pedal"}
    folded = fold_state(raw, {"processors": {"lead_send": {"parameters": {"gain": level_to_gain(-40.0)}}}})
    assert folded["channels"][1]["level"] == -6.0


def test_what_each_control_may_take():
    assert rigfile.takes("cc", FBV["model"]["a"]) == ("bypass", "mute")
    assert rigfile.takes("cc", FBV["model"]["b"]) == ("bypass", "mute")
    assert rigfile.takes("cc", FBV["model"]["c"]) == (), "a job wins on every rig (#266)"
    assert rigfile.takes("cc", FBV["model"]["d"]) == ()
    assert rigfile.takes("cc", FBV["model"]["pedal"]) == ("volume", "parameter", "blend")
    assert rigfile.takes("note", None) == ("bypass", "mute")
    assert set(rigfile.takes("cc", None)) == {"blend", "parameter", "mute", "bypass", "volume"}


def test_a_single_switch_toggles_through_the_agent_as_a_momentary_one_does():
    single = dict(FBV, model={**FBV["model"], "a": dict(FBV["model"]["a"], behaviour="single"),
                              "b": dict(FBV["model"]["b"], behaviour="single")})
    section, agent = compile_midi(_fbv_rig([{"control": "a", "mute": "lead"},
                                            {"control": "b", "bypass": "lead/drive"}]), single)
    assert section == {}
    assert agent == [
        {"control": "a", "cc": 20, "channel": 0, "mute": "lead", "switch": "single"},
        {"control": "b", "cc": 21, "channel": 0, "bypass": "lead/drive", "switch": "single"},
    ]


def test_the_volume_pedals_heel_is_the_devices_and_its_floor_never_below_silence():
    heeled = dict(FBV, model={**FBV["model"], "pedal": dict(FBV["model"]["pedal"], range=[5, 120])})
    section, agent = compile_midi(_fbv_rig([{"control": "pedal", "volume": "lead"}], level=-100.0), heeled)
    assert agent[0]["heel"] == 5, "the agent silences at the pedal's own heel"
    (mapping,) = section["cc_mappings"]
    assert mapping["min_range"] == 0.0, "40 dB under -100 dB is below the send's range: silence"
    assert mapping["max_range"] == round(level_to_gain(-100.0), 6)
    _, untyped = compile_midi(parse_rig(_midi_rig([{"control": "knob1", "volume": "lead"}])), MPD218)
    assert untyped[0]["heel"] == 0 and untyped[0]["snap"] == "lead"


def test_the_agent_reads_what_the_compiler_writes_for_a_volume_pedal():
    from sushi_rig.midi_listener import parse_bindings

    _, agent = compile_midi(_fbv_rig([{"control": "pedal", "volume": "lead"}]), FBV)
    (snap,) = parse_bindings(agent).controls
    assert (snap.action, snap.target, snap.heel) == ("snap", "lead_send", 0)
    assert snap.gain_at(127) == round(level_to_gain(-6.0), 6) and snap.gain_at(0) == 0.0


def test_a_blend_follows_the_pedals_travel_so_the_toe_channel_is_silent_at_a_resting_heel():
    """#267's review: the owner's FBV is `range: [20, 127]` and its heel
    rests at 8 to 13. The blend's ends are the pedal's travel, as a
    volume's heel is, and a value below the heel is the heel end: the toe
    channel silent at 8, 13 and 20 (with 0 to 127 it was 12 to 20 dB down
    there, clearly heard), and both 3 dB down at the travel's middle."""
    import copy
    import math

    from sushi_rig import midi_listener

    controller = copy.deepcopy(FBV)
    controller["model"]["pedal"]["range"] = [20, 127]
    rig = parse_rig(_midi_rig([{"control": "pedal", "blend": ["clean", "lead"]}]))
    _, agent = compile_midi(rig, controller)
    (raw,) = [b for b in agent if "blend" in b]
    assert (raw["heel"], raw["toe"]) == (20, 127)
    (blend,) = midi_listener.parse_bindings([raw]).controls
    for value in (8, 13, 20):
        (_, heel), (_, toe) = blend.blend_at(value)
        assert toe == 0.0, f"the toe channel is silent at {value}"
        assert heel == blend.levels[0], f"the heel channel at its level at {value}"
    middle = (20 + 127) / 2
    heel, toe = midi_listener.blend_gains(middle, blend.levels, blend.heel, blend.toe)
    assert gain_to_level(heel) - 0.0 == pytest.approx(-3.0, abs=0.1)
    assert gain_to_level(toe) - (-6.0) == pytest.approx(-3.0, abs=0.1)
    assert midi_listener.blend_db(0.5)[0] == pytest.approx(20 * math.log10(math.cos(math.pi / 4)))
    # An untyped control (the MPD218's knob) keeps the full travel.
    _, agent = compile_midi(parse_rig(_midi_rig([{"control": "knob1", "blend": ["clean", "lead"]}])), MPD218)
    assert (agent[0]["heel"], agent[0]["toe"]) == (0, 127)
