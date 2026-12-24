"""Three plugins from packages the rig already installs (#325, #326, #327):
GxTape, guitarix's tape preamp, an overdrive whose level a pedal sets; SWH
Reverse Delay, which after the rig's GxZita_rev1 makes a reverse reverb; and
Calf Multi Chorus, a chorus of 1 to 8 voices. Each with a profile.

The fast half needs nothing installed: each plugin is in the inventory with
the ports lilv reads; each profile is clean against its plugin's probe, frozen
in `fixtures/probe_*.json` (`sushi-rig probe <uri> --json` over Ubuntu 24.04's
guitarix-lv2 0.46.0, swh-lv2 1.0.16 and calf-plugins 0.90.3, the CI image's,
2026-12-08); and the panels show what the profiles say they do.

The slow half needs the rig's plugins/ (and Sushi): each plugin, compiled as
a mono channel through the master, does what its profile tells a player. The
tape is silent at Drive 0 and much louder at 75 % than at 35 %, and hisses at
its default Hiss in silence; the reverse delay swells into each note rather
than starting on it, and its repeats die at Feedback 90 % but hold for ever at
100 % with Wet at 0 dB; after a fully wet hall it is a reverse reverb; the
chorus is stereo.
No rig is read here (the #133 rule): every chain is written out below.
"""

from __future__ import annotations

import pytest

from sushi_rig import stereo
from sushi_rig.plugins import read_manifest
from sushi_rig.profile import dump_profile, load_profile, validate

from synth_renders import HERE, PLUGINS, ROOT, SR, SUSHI, compiled, normalised, padded, probe, render, rms_db, string

PROFILES = HERE.parent / "examples" / "profiles"

TAPE = "http://guitarix.sourceforge.net/plugins/gxtape#tape"
REVERSE = "http://plugin.org.uk/swh-plugins/revdelay"
CHORUS = "http://calf.sourceforge.net/plugins/MultiChorus"
HALL = "http://guitarix.sourceforge.net/plugins/gx_zita_rev1_stereo#_zita_rev1_stereo"

# uri: (profile, frozen probe, audio in and out as lilv reads them)
PLUGINS_OF = {
    TAPE: ("gxtape.yaml", "gxtape", (1, 1)),
    REVERSE: ("swh-revdelay.yaml", "swh-revdelay", (1, 1)),
    CHORUS: ("calf-multichorus.yaml", "calf-multichorus", (2, 2)),
}
IDS = {uri: probe_name for uri, (_, probe_name, _) in PLUGINS_OF.items()}

needs_sushi = pytest.mark.skipif(not SUSHI.exists() or not PLUGINS.is_dir(),
                                 reason="needs the Sushi binary and the rig's plugins")


def profile(uri: str) -> dict:
    return load_profile(PROFILES / PLUGINS_OF[uri][0])


def facts(uri: str) -> dict:
    return probe(PLUGINS_OF[uri][1])


def params(uri: str) -> dict:
    return {p["name"]: p for p in profile(uri)["parameters"]}


def shown(uri: str, visibility: str) -> list[str]:
    return [p["label"]["value"] for p in profile(uri)["parameters"] if p["visibility"]["value"] == visibility]


# --- the inventory ------------------------------------------------------------

@pytest.mark.parametrize("uri", PLUGINS_OF, ids=IDS.get)
def test_each_plugin_is_in_the_manifest_and_the_port_table(uri):
    assert uri in read_manifest((ROOT / "plugin-manifest.txt").read_text())
    ports = stereo.load_ports(ROOT)[uri]
    assert (ports.inputs, ports.outputs) == PLUGINS_OF[uri][2]
    assert (facts(uri)["audio_in"], facts(uri)["audio_out"]) == PLUGINS_OF[uri][2], "as probe read them"
    assert facts(uri)["config_drivable"] is True


# --- the profiles -------------------------------------------------------------

@pytest.mark.parametrize("uri", PLUGINS_OF, ids=IDS.get)
def test_each_profile_is_clean_against_its_plugin_and_canonical(uri):
    """SWH and Calf declare no version, so their pins (the packages', swh-lv2
    1.0.16 and calf-plugins 0.90.3) are the one warning, and unverifiable."""
    prof = profile(uri)
    assert prof["plugin"]["uri"] == uri
    findings = validate(prof, facts(uri))
    assert [f.code for f in findings] == ([] if uri == TAPE else ["unverified-version"])
    path = PROFILES / PLUGINS_OF[uri][0]
    assert dump_profile(load_profile(path)) == path.read_text()


@pytest.mark.parametrize("uri", PLUGINS_OF, ids=IDS.get)
def test_every_label_a_player_sees_is_one_or_two_words(uri):
    for visibility in ("primary", "advanced"):
        for label in shown(uri, visibility):
            assert 1 <= len(label.split()) <= 2 and label[0].isupper(), label


def test_the_panels_put_the_pedals_parameter_first():
    assert shown(TAPE, "primary") == ["Drive", "Level"]
    assert shown(REVERSE, "primary") == ["Time", "Feedback", "Wet", "Dry"]
    assert shown(CHORUS, "primary") == ["Depth", "Rate", "Voices", "Wet", "Dry"]
    assert params(TAPE)["Drive"]["phone"]["value"] == 1
    assert params(CHORUS)["Mod Depth"]["phone"]["value"] == 1
    assert "a pedal to 90 % at most" in params(REVERSE)["Feedback"]["description"]["value"]


def test_the_tapes_hiss_is_on_by_default_and_can_be_found():
    """GxTape hisses at its own default, 0.4, which is what a pedal added from
    the library starts at: so Hiss is shown, under More, and says so."""
    hiss = params(TAPE)["Hiss"]
    assert hiss["facts"]["default"] == pytest.approx(0.4)
    assert hiss["visibility"]["value"] == "advanced"
    assert "0 for none" in hiss["description"]["value"]
    assert "silent at 0" in params(TAPE)["Drive"]["description"]["value"]


def test_the_reverse_delays_time_starts_at_nothing_and_says_so():
    time = params(REVERSE)["Delay Time (s)"]
    assert time["facts"]["default"] == 0.0 and time["visibility"]["value"] == "primary"
    assert "does nothing" in time["description"]["value"]


@pytest.mark.parametrize("uri, switch", [(TAPE, "On"), (CHORUS, "Active")], ids=["gxtape", "calf-multichorus"])
def test_the_plugins_own_switches_are_hidden_and_on(uri, switch):
    assert params(uri)[switch]["visibility"]["value"] == "hidden"
    assert params(uri)[switch]["facts"]["default"] == 1.0, "hidden, it must be on"


def test_the_choruss_x64_gains_are_hidden_at_unity():
    for name in ("Input Gain", "Output Gain"):
        assert params(CHORUS)[name]["visibility"]["value"] == "hidden"
        assert params(CHORUS)[name]["facts"]["default"] == 1.0


# --- under Sushi --------------------------------------------------------------

def _tape(drive: float, hiss: float = 0.0) -> list[dict]:
    values = normalised(facts(TAPE), {"Drive": drive, "Gain": 0.5, "Hiss": hiss})
    return [{"name": "tape", "uri": TAPE, "parameters": values}]


@needs_sushi
@pytest.mark.slow
def test_the_tape_is_silent_at_drive_0_and_its_pedal_span_swells(tmp_path):
    """Drive is the level too: silent at 0, and from 35 % to 75 %, the span
    the profile suggests for a pedal, well over 6 dB louder (#325's research
    measured about 12 dB on its guitar)."""
    np = pytest.importorskip("numpy")
    x = padded(np, string(np, 110.0))
    note = slice(SR // 2, SR // 2 + SR)
    quiet = render(np, tmp_path, "d0", compiled(_tape(0.0)), x)[:, 0]
    heel = render(np, tmp_path, "d35", compiled(_tape(0.35)), x)[:, 0]
    toe = render(np, tmp_path, "d75", compiled(_tape(0.75)), x)[:, 0]
    assert rms_db(np, quiet[note]) < -80, rms_db(np, quiet[note])
    assert rms_db(np, toe[note]) - rms_db(np, heel[note]) > 6, (rms_db(np, heel[note]), rms_db(np, toe[note]))


@needs_sushi
@pytest.mark.slow
def test_the_tape_hisses_at_its_default_and_not_at_0(tmp_path):
    np = pytest.importorskip("numpy")
    x = padded(np, string(np, 110.0), after=3.0)
    tail = slice(-SR, None)  # the last second: two seconds after the note has gone
    hissing = render(np, tmp_path, "hiss", compiled(_tape(0.5, hiss=0.4)), x)[:, 0]
    none = render(np, tmp_path, "nohiss", compiled(_tape(0.5, hiss=0.0)), x)[:, 0]
    assert rms_db(np, hissing[tail]) > rms_db(np, none[tail]) + 20, (rms_db(np, hissing[tail]), rms_db(np, none[tail]))


def _reverse(feedback: float) -> list[dict]:
    values = normalised(facts(REVERSE), {"Delay Time (s)": 0.6, "Feedback": feedback, "Wet Level (dB)": 0.0,
                                         "Dry Level (dB)": -70.0})
    return [{"name": "reverse", "uri": REVERSE, "parameters": values}]


def _rising(np, y, start: float, stop: float, win: float = 0.02) -> float:
    """The share of 20 ms frames whose level is above the frame before: a
    note swelling in rises, one plucked dies away."""
    m = y[int(start * SR):int(stop * SR)]
    n = int(win * SR)
    env = np.array([np.sqrt(np.mean(m[i:i + n] ** 2)) + 1e-9 for i in range(0, len(m) - n, n)])
    return float(np.mean(np.diff(np.log(env)) > 0))


@needs_sushi
@pytest.mark.slow
def test_the_reverse_delay_swells_into_a_note(tmp_path):
    """Wet only, as after a hall: far more of what comes out rises than of
    the plucked notes that went in."""
    np = pytest.importorskip("numpy")
    notes = np.concatenate([string(np, f, seconds=0.6) for f in (110.0, 146.8, 196.0, 246.9)])
    x = padded(np, notes)
    dry_share = _rising(np, x, 0.5, 0.5 + len(notes) / SR)
    y = render(np, tmp_path, "rev", compiled(_reverse(0.3)), x)[:, 0]
    assert _rising(np, y, 0.5, 0.5 + len(notes) / SR + 0.6) > dry_share + 0.15


@needs_sushi
@pytest.mark.slow
def test_the_reverse_delays_feedback_dies_at_90_and_never_at_100_with_wet_at_0_db(tmp_path):
    """Why the profile says a pedal on Feedback should stop at 90 %: Wet Level
    is inside the loop, so at Feedback 100 % and Wet 0 dB the repeats hold
    at one level for as long as nothing is played (measured here: about
    -17 dBFS for 24 s, over the playing's -22). #326's research saw it die
    at 100 % with Wet at -3 dB. At 90 % it falls away."""
    np = pytest.importorskip("numpy")
    notes = np.concatenate([string(np, f, seconds=0.6) for f in (110.0, 146.8, 196.0, 246.9)])
    x = padded(np, notes, after=12.0)
    early, late = slice(8 * SR, 10 * SR), slice(12 * SR, 14 * SR)
    ninety = render(np, tmp_path, "rev-90", compiled(_reverse(0.9)), x)[:, 0]
    assert rms_db(np, ninety[late]) < rms_db(np, ninety[early]) - 5, "90 % does not die away"
    full = render(np, tmp_path, "rev-100", compiled(_reverse(1.0)), x)[:, 0]
    assert abs(rms_db(np, full[late]) - rms_db(np, full[early])) < 3, "100 % at Wet 0 dB now dies away"


@needs_sushi
@pytest.mark.slow
def test_the_reverse_delay_after_a_wet_hall_is_a_reverse_reverb(tmp_path):
    """The chain the profile's Dry describes: GxZita_rev1 fully wet, then the
    reverse delay wet only. What comes out swells, as a reverse reverb does."""
    np = pytest.importorskip("numpy")
    hall = normalised(probe("gxzita-rev1"), {"DRY_WET_MIX": 1.0, "MID_RT60": 3.0, "LOW_RT60": 3.0})
    chain = [{"name": "hall", "uri": HALL, "parameters": hall}] + _reverse(0.3)
    x = padded(np, string(np, 146.8, seconds=1.0), after=4.0)
    y = render(np, tmp_path, "reverse-reverb", compiled(chain), x)[:, 0]
    only_hall = render(np, tmp_path, "hall", compiled(chain[:1]), x)[:, 0]
    assert _rising(np, y, 0.5, 3.0) > _rising(np, only_hall, 0.5, 3.0) + 0.15
    assert rms_db(np, y[SR // 2:3 * SR]) > -60, "the reversed hall is heard"


@needs_sushi
@pytest.mark.slow
def test_the_chorus_is_stereo_at_its_own_settings(tmp_path):
    np = pytest.importorskip("numpy")
    x = padded(np, string(np, 220.0))
    y = render(np, tmp_path, "chorus", compiled([{"name": "chorus", "uri": CHORUS, "parameters": {}}]), x)
    note = slice(SR // 2, SR // 2 + SR)
    assert abs(rms_db(np, y[note, 0]) - rms_db(np, y[note, 1])) < 3
    assert rms_db(np, y[note, 0] - y[note, 1]) > rms_db(np, y[note, 0]) - 40, "the two sides are the same"
