"""The three alternatives (#325, #326, #327), each needing something the rig
does not have yet: bluesbreaker.lv2, brummer's Bluesbreaker-style overdrive,
built from a pinned commit (`scripts/build-bluesbreaker.sh`); Airwindows
GlitchShifter, a pitch shifter with feedback, built from airwindows-lv2's
pinned tag (`scripts/build-glitchshifter.sh`); and fomp's Triple chorus, a
three-line chorus, from the `fomp` package. Each with a profile.

The fast half needs nothing installed: each build pins its source, refuses
another and keeps the bundle it had, and `--revert` removes only its own
bundle; each plugin is in the inventory with the ports lilv reads, and the
compiler treats the Triple chorus's three outputs as stereo; each profile is
clean against its plugin's probe, frozen in `fixtures/probe_*.json`
(`sushi-rig probe <uri> --json`, 2026-12-08: the two built ones from the
scripts' builds, the chorus over Ubuntu 24.04's fomp 1.2.2, all in CI's
image); and the panels show what the profiles say.

The slow half needs the rig's plugins/ (and Sushi): plugins/ holds the
pinned builds, and each plugin, compiled as a mono channel through the
master, does what its profile tells a player. The Bluesbreaker's Level is
low but not silent at 0 and rises most in its first quarter, its Tone is
brighter up, its Gain barely moves the level, and its own switch at 0 passes
the guitar untouched; GlitchShifter's repeats die away even at Feedback
100 %; the Triple chorus is wet only and stereo. No rig is read here (the #133 rule): every chain is written out below.
"""

from __future__ import annotations

import os
import re
import subprocess

import pytest

from sushi_rig import plugins, stereo
from sushi_rig.plugins import read_manifest
from sushi_rig.profile import dump_profile, load_profile, validate

from synth_renders import HERE, PLUGINS, ROOT, SR, SUSHI, compiled, normalised, padded, probe, render, rms_db, string

PROFILES = HERE.parent / "examples" / "profiles"

BLUES = "urn:brummer:bluesbreaker"
GLITCH = "https://hannesbraun.net/ns/lv2/airwindows/glitchshifter"
TRIPLE = "http://drobilla.net/plugins/fomp/triple_chorus"

# uri: (profile and frozen probe, audio in and out as lilv reads them)
PLUGINS_OF = {
    BLUES: ("bluesbreaker", (1, 1)),
    GLITCH: ("airwindows-glitchshifter", (2, 2)),
    TRIPLE: ("fomp-triple-chorus", (1, 3)),
}
IDS = {uri: name for uri, (name, _) in PLUGINS_OF.items()}

# The built ones: uri: (script, bundle it leaves, the pins it carries)
BUILDS = {
    BLUES: ("build-bluesbreaker.sh", "bluesbreaker.lv2",
            {"COMMIT": "3ec021c878a9cc9b9586db27cb7301bacf9de43f"}),
    GLITCH: ("build-glitchshifter.sh", "airwindows-glitchshifter.lv2",
             {"TAG": "v34.0", "COMMIT": "1dfdf2839166809701654bd44b2a3a018ec21bf1"}),
}
BUILD_IDS = {uri: IDS[uri] for uri in BUILDS}

needs_sushi = pytest.mark.skipif(not SUSHI.exists() or not PLUGINS.is_dir(),
                                 reason="needs the Sushi binary and the rig's plugins")


def profile(uri: str) -> dict:
    return load_profile(PROFILES / f"{PLUGINS_OF[uri][0]}.yaml")


def facts(uri: str) -> dict:
    return probe(PLUGINS_OF[uri][0])


def params(uri: str) -> dict:
    return {p["name"]: p for p in profile(uri)["parameters"]}


def shown(uri: str, visibility: str) -> list[str]:
    return [p["label"]["value"] for p in profile(uri)["parameters"] if p["visibility"]["value"] == visibility]


# --- the builds ---------------------------------------------------------------

def script(uri: str):
    return ROOT / "scripts" / BUILDS[uri][0]


def pinned(uri: str) -> dict[str, str]:
    text = script(uri).read_text()
    return dict(re.findall(r"^(TAG|COMMIT)=(\S+)", text, re.M))


@pytest.mark.parametrize("uri", BUILDS, ids=BUILD_IDS.get)
def test_each_build_pins_its_source_and_is_the_one_plugins_names(uri):
    """By full commit (and tag, where there is one), checked after the fetch;
    and `plugins` names the script, so a rig missing the plugin is told to
    run it."""
    assert pinned(uri) == BUILDS[uri][2]
    text = script(uri).read_text()
    assert "not the pinned" in text and "BUILT-FROM" in text and "--revert" in text
    assert os.access(script(uri), os.X_OK)
    assert plugins.BUILT[uri] == f"scripts/{BUILDS[uri][0]}"


# A `git` that answers as the source would, without the network: any
# `rev-parse` gives STUB_HEAD; init makes its folder; the rest succeed and do
# nothing.
GIT_STUB = """#!/usr/bin/env bash
args=()
while [ $# -gt 0 ]; do
    case "$1" in
        -C|-c) shift 2 ;;
        *) args+=("$1"); shift ;;
    esac
done
case "${args[0]}" in
    init) mkdir -p "${args[-1]}" ;;
    rev-parse) echo "$STUB_HEAD" ;;
esac
exit 0
"""


def _run(tmp_path, uri: str, *args: str, head: str = "", bundle: str = "# the bundle there before\n"):
    stub = tmp_path / "bin"
    stub.mkdir(exist_ok=True)
    (stub / "git").write_text(GIT_STUB)
    (stub / "git").chmod(0o755)
    env = {**os.environ, "PATH": f"{stub}{os.pathsep}{os.environ['PATH']}", "STUB_HEAD": head}
    out = tmp_path / "lv2"
    name = BUILDS[uri][1]
    if bundle is not None:
        (out / name).mkdir(parents=True)
        (out / name / "manifest.ttl").write_text(bundle)
    done = subprocess.run(["bash", str(script(uri)), *args, str(out)], env=env, capture_output=True, text=True,
                          timeout=60)
    return done, out, out / name


OTHER = "0123456789abcdef0123456789abcdef01234567"


@pytest.mark.parametrize("uri", BUILDS, ids=BUILD_IDS.get)
def test_a_build_of_another_commit_is_refused_and_the_bundle_there_is_kept(tmp_path, uri):
    done, out, bundle = _run(tmp_path, uri, head=OTHER)
    assert done.returncode != 0, done.stdout + done.stderr
    assert OTHER in done.stderr and "not the pinned" in done.stderr, done.stderr
    assert sorted(p.name for p in out.iterdir()) == [bundle.name], "staging left behind"
    assert (bundle / "manifest.ttl").read_text() == "# the bundle there before\n"


@pytest.mark.parametrize("uri", BUILDS, ids=BUILD_IDS.get)
def test_revert_removes_the_bundle_the_script_built(tmp_path, uri):
    done, out, bundle = _run(tmp_path, uri, "--revert", bundle=None)
    assert done.returncode == 0 and "nothing to remove" in done.stdout, done.stdout + done.stderr
    bundle.mkdir(parents=True)
    first = {BLUES: "bluesbreaker.lv2, commit ", GLITCH: "airwindows-lv2 v34.0, commit "}[uri]
    (bundle / "BUILT-FROM").write_text(f"{first}{BUILDS[uri][2]['COMMIT']}, from upstream\n")
    done, out, bundle = _run(tmp_path, uri, "--revert", bundle=None)
    assert done.returncode == 0, done.stdout + done.stderr
    assert not bundle.exists() and f"removed {bundle}" in done.stdout


@pytest.mark.parametrize("uri", BUILDS, ids=BUILD_IDS.get)
def test_revert_leaves_a_bundle_it_did_not_build(tmp_path, uri):
    done, out, bundle = _run(tmp_path, uri, "--revert")
    assert done.returncode != 0 and "not made by it, left alone" in done.stderr, done.stdout + done.stderr
    assert (bundle / "manifest.ttl").read_text() == "# the bundle there before\n"


@pytest.mark.parametrize("uri", BUILDS, ids=BUILD_IDS.get)
def test_revert_keeps_a_staging_folder_that_holds_a_bundle_a_failed_restore_kept(tmp_path, uri):
    """Review of #338: a run that could not put the previous bundle back
    leaves it in the staging folder as old.lv2 and says so; --revert must
    not delete it with the folder. An empty leftover folder still goes."""
    stage = tmp_path / "lv2" / f".{BUILDS[uri][1][:-len('.lv2')]}-staging"
    (stage / "old.lv2").mkdir(parents=True)
    (stage / "old.lv2" / "manifest.ttl").write_text("# the bundle a failed restore kept\n")
    done, out, bundle = _run(tmp_path, uri, "--revert", bundle=None)
    assert done.returncode == 0, done.stdout + done.stderr
    assert (stage / "old.lv2" / "manifest.ttl").is_file(), "the kept bundle was deleted"
    assert f"kept {stage}" in done.stderr, done.stderr
    (stage / "old.lv2" / "manifest.ttl").unlink()
    (stage / "old.lv2").rmdir()
    done, out, bundle = _run(tmp_path, uri, "--revert", bundle=None)
    assert done.returncode == 0 and not stage.exists(), done.stdout + done.stderr


# --- the inventory ------------------------------------------------------------

@pytest.mark.parametrize("uri", PLUGINS_OF, ids=IDS.get)
def test_each_plugin_is_in_the_manifest_and_the_port_table(uri):
    assert uri in read_manifest((ROOT / "plugin-manifest.txt").read_text())
    ports = stereo.load_ports(ROOT)[uri]
    assert (ports.inputs, ports.outputs) == PLUGINS_OF[uri][1]
    assert (facts(uri)["audio_in"], facts(uri)["audio_out"]) == PLUGINS_OF[uri][1], "as probe read them"
    assert facts(uri)["config_drivable"] is True


def test_the_triple_choruss_three_outputs_are_stereo_to_the_compiler():
    """Sushi gives it min(3, 2) outputs on a stereo track, so it needs no copy
    to stereo, where the one-output Bluesbreaker gets one."""
    config = compiled([{"name": "tri", "uri": TRIPLE, "parameters": {}},
                       {"name": "drive", "uri": BLUES, "parameters": {}}])
    names = [p["name"] for track in config["tracks"] for p in track.get("plugins", [])]
    assert "tri" in names and "tri" + stereo.COPY_SUFFIX not in names
    assert names[names.index("drive") + 1] == "drive" + stereo.COPY_SUFFIX


# --- the profiles -------------------------------------------------------------

@pytest.mark.parametrize("uri", PLUGINS_OF, ids=IDS.get)
def test_each_profile_is_clean_against_its_plugin_and_canonical(uri):
    """Each declares a version, so each pin is checked: no finding at all."""
    prof = profile(uri)
    assert prof["plugin"]["uri"] == uri
    assert [f.code for f in validate(prof, facts(uri))] == []
    path = PROFILES / f"{PLUGINS_OF[uri][0]}.yaml"
    assert dump_profile(load_profile(path)) == path.read_text()


@pytest.mark.parametrize("uri", PLUGINS_OF, ids=IDS.get)
def test_every_label_a_player_sees_is_one_or_two_words(uri):
    for visibility in ("primary", "advanced"):
        for label in shown(uri, visibility):
            assert 1 <= len(label.split()) <= 2 and label[0].isupper(), label


def test_the_panels_put_the_pedals_parameter_first_on_a_phone():
    assert shown(BLUES, "primary") == ["Gain", "Tone", "Level"]
    assert shown(GLITCH, "primary") == ["Interval", "Feedback", "Tighten", "Mix"]
    assert shown(TRIPLE, "primary") == ["Depth", "Rate", "Delay"]
    for uri, pedal in ((BLUES, "volume"), (GLITCH, "Feedback"), (TRIPLE, "Mod Amplitude 1")):
        assert params(uri)[pedal]["phone"]["value"] == 1
        assert "the pedal" in params(uri)[pedal]["description"]["value"]


def test_the_bluesbreakers_own_switch_is_hidden_and_on():
    """Its `lv2:enabled` port: 1 is on and 0 bypasses it, so hidden it must
    start at 1, and say so."""
    switch = params(BLUES)["bypass"]
    assert switch["visibility"]["value"] == "hidden" and switch["facts"]["default"] == 1.0
    assert "0 bypasses it" in switch["description"]["value"]


def test_the_triple_chorus_says_it_is_wet_only():
    assert "Wet only" in params(TRIPLE)["Mod Amplitude 1"]["description"]["value"]


# --- plugins/ -----------------------------------------------------------------

@pytest.mark.slow
@pytest.mark.parametrize("uri", BUILDS, ids=BUILD_IDS.get)
def test_plugins_holds_the_pinned_build(uri):
    """Slow, as test_string_machine's check is: it asks what this machine's
    plugins/ holds. It skips only where there is no plugins/."""
    pytest.importorskip("lilv")
    if not PLUGINS.is_dir():
        pytest.skip("the rig's plugins/ folder is not present (it is untracked)")
    build_it = f"run scripts/{BUILDS[uri][0]} {PLUGINS}"
    found = plugins.plugins_on(str(PLUGINS))
    assert found.get(uri) == PLUGINS / BUILDS[uri][1], f"{PLUGINS} has no {uri}; {build_it}"
    stamp = PLUGINS / BUILDS[uri][1] / "BUILT-FROM"
    built = stamp.read_text() if stamp.is_file() else ""
    assert f"commit {BUILDS[uri][2]['COMMIT']}" in built, f"not the pinned build; {build_it}"


# --- under Sushi --------------------------------------------------------------

def _blues(**real) -> list[dict]:
    values = normalised(facts(BLUES), {"gain": 0.5, "tone": 0.5, "volume": 0.5, "bypass": 1.0, **real})
    return [{"name": "drive", "uri": BLUES, "parameters": values}]


@needs_sushi
@pytest.mark.slow
def test_the_bluesbreakers_level_is_low_not_silent_at_0_and_rises_most_in_its_first_quarter(tmp_path):
    """What the Level's description says. Measured here: -54.6 dBFS at 0,
    -18.8 at 25 %, -12.8 at 50 % and -7.0 at 100 %, the guitar alone -24.6."""
    np = pytest.importorskip("numpy")
    x = padded(np, string(np, 110.0))
    note = slice(SR // 2, SR // 2 + SR)
    level = {v: rms_db(np, render(np, tmp_path, f"v{v}", compiled(_blues(volume=v)), x)[note, 0])
             for v in (0.0, 0.25, 1.0)}
    assert -70 < level[0.0] < level[0.25] - 25, level
    assert level[0.25] - level[0.0] > 2 * (level[1.0] - level[0.25]), level


@needs_sushi
@pytest.mark.slow
def test_the_bluesbreakers_tone_is_brighter_up_and_its_gain_barely_moves_the_level(tmp_path):
    np = pytest.importorskip("numpy")
    x = padded(np, string(np, 110.0))
    note = slice(SR // 2, SR // 2 + SR)

    def centroid(y):
        mag = np.abs(np.fft.rfft(y))
        return float((mag * np.fft.rfftfreq(len(y), 1 / SR)).sum() / mag.sum())

    dark, bright = (render(np, tmp_path, f"t{t}", compiled(_blues(tone=t)), x)[note, 0] for t in (0.0, 1.0))
    assert centroid(bright) > centroid(dark) * 1.1, (centroid(dark), centroid(bright))
    low, high = (render(np, tmp_path, f"g{g}", compiled(_blues(gain=g)), x)[note, 0] for g in (0.0, 1.0))
    assert abs(rms_db(np, high) - rms_db(np, low)) < 2, (rms_db(np, low), rms_db(np, high))


@needs_sushi
@pytest.mark.slow
def test_the_bluesbreakers_own_switch_at_0_passes_the_guitar_untouched(tmp_path):
    """Why the profile keeps it hidden and on: at 0 the pedal is gone."""
    np = pytest.importorskip("numpy")
    x = padded(np, string(np, 110.0))
    off = render(np, tmp_path, "off", compiled(_blues(bypass=0.0)), x)[:, 0]
    on = render(np, tmp_path, "on", compiled(_blues()), x)[:, 0]
    clean = render(np, tmp_path, "clean", compiled([]), x)[:, 0]
    assert rms_db(np, off - clean) < rms_db(np, clean) - 80, "switched off, it still changes the guitar"
    assert rms_db(np, on - clean) > rms_db(np, clean) - 20, "switched on, it does nothing"


def _glitch(**real) -> list[dict]:
    values = normalised(facts(GLITCH), {"Note": 7.0, "Trim": 0.0, "Tighten": 0.5, "Feedback": 0.0,
                                        "Dry/Wet": 1.0, **real})
    return [{"name": "glitch", "uri": GLITCH, "parameters": values}]


@needs_sushi
@pytest.mark.slow
def test_glitchshifters_repeats_die_away_even_at_feedback_100(tmp_path):
    """Why the profile need not cap the pedal. At a fifth up, measured here:
    a second after the note -137 dBFS at Feedback 0 and -74 at 100 %, and
    at 100 % under -140 from 4 s on (#326's research: gone by 7 to 10 s)."""
    np = pytest.importorskip("numpy")
    x = padded(np, string(np, 146.8, seconds=1.0), after=12.0)
    playing = slice(SR // 2, 3 * SR // 2)
    after = slice(5 * SR // 2, 7 * SR // 2)
    late = slice(10 * SR, 12 * SR)
    none = render(np, tmp_path, "fb0", compiled(_glitch()), x)[:, 0]
    full = render(np, tmp_path, "fb100", compiled(_glitch(Feedback=1.0)), x)[:, 0]
    assert rms_db(np, none[after]) < rms_db(np, none[playing]) - 60
    assert rms_db(np, full[after]) > rms_db(np, none[after]) + 20, "Feedback 100 % leaves no repeats"
    assert rms_db(np, full[late]) < rms_db(np, full[playing]) - 60, "Feedback 100 % does not die away"


@needs_sushi
@pytest.mark.slow
def test_the_triple_chorus_is_wet_only_and_stereo(tmp_path):
    """An impulse comes out only at the delay (10 ms here), none at once; and
    the two sides Sushi takes of its three lines differ."""
    np = pytest.importorskip("numpy")
    values = normalised(facts(TRIPLE), {"Delay": 10.0, "Mod Amplitude 1": 1.0, "Mod Amplitude 2": 0.5})
    chain = [{"name": "tri", "uri": TRIPLE, "parameters": values}]
    click = np.zeros(SR)
    click[SR // 2] = 0.5
    y = render(np, tmp_path, "click", compiled(chain), click)[:, 0]
    at_once = np.abs(y[SR // 2:SR // 2 + 48]).max()
    delayed = np.abs(y[SR // 2 + 240:SR // 2 + 960]).max()
    assert at_once < 1e-4 and delayed > 1e-3, (at_once, delayed)
    x = padded(np, string(np, 220.0))
    z = render(np, tmp_path, "note", compiled(chain), x)
    note = slice(SR // 2, SR // 2 + SR)
    assert abs(rms_db(np, z[note, 0]) - rms_db(np, z[note, 1])) < 3
    assert rms_db(np, z[note, 0] - z[note, 1]) > rms_db(np, z[note, 0]) - 40, "the two sides are the same"
