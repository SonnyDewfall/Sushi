"""guitarix's Detune is warned of, not refused (#423).

gx_detune reads one float past each of two of its arrays; what it finds
there goes into its phase every hop, and when that is large its output goes
NaN for good, at a moment that differs from one start to the next. No rig of
config/rigs loads it; the retired electric-octave-up does."""
from __future__ import annotations

import json

import pytest
from rig_fixtures import FROZEN, FROZEN_MACHINE, compiled_to_render

from sushi_rig import rigfile
from sushi_rig.paths import checkout_root


def _config(*plugins):
    return {"tracks": [{"name": "board", "plugins": list(plugins)},
                       {"name": "master", "plugins": [{"name": "master_limiter", "uri": "urn:limiter"}]}]}


def test_a_config_loading_guitarixs_detune_is_warned_of_once_per_processor_naming_423():
    config = _config({"name": "octave_up", "uri": rigfile.DETUNE_URI}, {"name": "eq", "uri": "urn:eq"},
                     {"name": "second", "uri": rigfile.DETUNE_URI})
    said = rigfile.plugin_warnings(config)
    assert len(said) == 2
    assert all("#423" in w and "'board'" in w for w in said)
    assert "'octave_up'" in said[0] and "'second'" in said[1]


def test_a_config_without_it_is_warned_of_nothing():
    assert rigfile.plugin_warnings(_config({"name": "octave", "uri": "urn:rubberband"})) == []
    for odd in (None, {}, {"tracks": None}, {"tracks": [None, {"plugins": [None]}]}):
        assert rigfile.plugin_warnings(odd) == []


def test_the_retired_octave_rig_is_warned_of_and_still_compiles():
    """Warned, not refused: a retired rig can be brought back to be heard.
    Both its octaves are gx_detune; the NaN was seen with the one up (an
    octave down leaves the bin that carries it silent), and both are said."""
    said = rigfile.plugin_warnings(compiled_to_render(FROZEN / "electric-octave-up.yaml"))
    assert len(said) == 2 and all("#423" in w for w in said)
    assert {w.split()[0] for w in said} == {"'octave_up'", "'octave_down'"}


@pytest.mark.rig_setup
def test_no_rig_of_config_rigs_loads_it():
    """What makes the warning enough for now (#423): were a rig to load it,
    the warning would say so on every `up`, but this says it here first.
    Sonny's own rigs, read on purpose."""
    rigs = sorted((checkout_root() / "config" / "rigs").glob("*.yaml"))
    assert rigs
    assert [r.name for r in rigs if rigfile.DETUNE_URI in r.read_text()] == []


def test_emit_says_it_on_stderr_and_still_writes_the_config(tmp_path, capsys):
    from sushi_rig.cli import main

    out = tmp_path / "octave.json"
    assert main(["emit", str(FROZEN / "electric-octave-up.yaml"), "-o", str(out), "--no-verify",
                 "--machine", str(FROZEN_MACHINE)]) == 0
    err = capsys.readouterr().err
    assert "warning:" in err and "#423" in err and "'octave_up'" in err and "'octave_down'" in err
    assert any(p.get("uri") == rigfile.DETUNE_URI for t in json.loads(out.read_text())["tracks"]
               for p in t["plugins"])
