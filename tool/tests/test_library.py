"""The plugin library (#32): what `GET /library` lists, read without lilv.

The bundles under `fixtures/lv2/` are **captured, not written**: the `.ttl`
files of three bundles exactly as Ubuntu 24.04's packages install them
(guitarix-lv2 0.46.0+dfsg-1, rubberband-lv2 3.3.0+dfsg-2build1, mda-lv2
1.2.10-2build1), extracted from the .deb files on 2026-11-02, with the shared
libraries left out. Four more were copied on 2026-11-16 from the packages
installed on the machine this was written on, again only their `.ttl` files:
`gx_chorus.lv2` (guitarix-lv2 0.46.0+dfsg-1), `darc.lv2` (x42-plugins
20230915+ds-1build2), and `MVerb.lv2` and `3BandEQ.lv2` (dpf-plugins-lv2
1.7+ds-2build3), so that each of the Library drawer's six kinds has a real
bundle behind it (#130); lv2info (lilv 0.24.22) gave each of the seven
plugins the one class read here. One thing is cut down, and only this: `mda.lv2` keeps its
full `manifest.ttl` but only one of the plugin data files it points at
(`Delay.ttl`), so the other 35 mda plugins are declared with no data, which is
also what a bundle missing a file looks like. The expected names and port counts
below are what lilv 0.24.22 reported for the same files (run once, by hand, with
the packages above on `LV2_PATH`); the last test asks lilv again where it is
installed.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from sushi_rig import library
from sushi_rig.library import (
    BNode,
    Literal,
    TurtleError,
    build_library,
    kind_of,
    load_profiles,
    parse_turtle,
    plugins_described,
    read_bundle,
    read_library,
    scan_plugins,
    uri_segment,
)
from sushi_rig.paths import checkout_root
from sushi_rig.plugins import read_manifest

FIXTURES = Path(__file__).parent / "fixtures" / "lv2"
ROOT = checkout_root()
MANIFEST = read_manifest((ROOT / "plugin-manifest.txt").read_text())
PROFILES = ROOT / "tool" / "examples" / "profiles"
GXTS9 = "http://guitarix.sourceforge.net/plugins/gxts9#ts9sim"
NAM = "http://github.com/mikeoliphant/neural-amp-modeler-lv2"
TUNER = "http://guitarix.sourceforge.net/plugins/gxtuner#tuner"

LV2 = "http://lv2plug.in/ns/lv2core#"
RDF_TYPE = "http://www.w3.org/1999/02/22-rdf-syntax-ns#type"


# --------------------------------------------------------------------------- #
# Turtle, the part of it LV2 bundles use
# --------------------------------------------------------------------------- #

def test_prefixes_relative_iris_and_the_a_keyword():
    triples = parse_turtle(
        "@prefix lv2: <http://lv2plug.in/ns/lv2core#> .\n"
        "PREFIX ex: <http://example.org/>\n"
        "ex:p a lv2:Plugin ; <http://www.w3.org/2000/01/rdf-schema#seeAlso> <p.ttl> .\n",
        base="file:///b/x.lv2/manifest.ttl",
    )
    assert triples == [
        ("http://example.org/p", RDF_TYPE, LV2 + "Plugin"),
        ("http://example.org/p", "http://www.w3.org/2000/01/rdf-schema#seeAlso",
         "file:///b/x.lv2/p.ttl"),
    ]


def test_literals_numbers_and_the_full_stop_that_ends_a_statement():
    """`lv2:index 0 .` is the integer 0 and then the end: a decimal needs a
    digit after its point, which is what keeps the two apart."""
    triples = parse_turtle(
        '@prefix : <http://e/> .\n'
        ':s :name "Tube \\"Screamer\\""@en , \'\'\'two\nlines\'\'\' ;\n'
        '   :n 0 ; :m -1.5 ; :d 1e3 ; :b true ; :t "x"^^:type .\n'
        ':s :last 5.\n',
        base="file:///f.ttl",
    )
    objects = [o for _, _, o in triples]
    assert objects[0] == Literal('Tube "Screamer"') and objects[0].lang == "en"
    assert objects[1] == Literal("two\nlines")
    assert [str(o) for o in objects[2:]] == ["0", "-1.5", "1e3", "true", "x", "5"]
    assert objects[6].datatype == "http://e/type"


def test_blank_nodes_nest_and_collections_are_lists():
    triples = parse_turtle(
        "@prefix : <http://e/> .\n"
        ":p :port [ :index 0 ; :name \"In\" ] , [ :index 1 ] ; :list ( 1 2 ) .\n"
        "_:x :q :r .\n",
        base="file:///f.ttl",
    )
    ports = [o for s, p, o in triples if p == "http://e/port"]
    assert len(ports) == 2 and all(isinstance(o, BNode) for o in ports)
    assert ("http://e/q" in {p for _, p, _ in triples})
    names = [o for s, p, o in triples if s == ports[0] and p == "http://e/name"]
    assert names == [Literal("In")]


@pytest.mark.parametrize("text, why", [
    ("<http://e/s> <http://e/p> .", "object"),
    ("ex:s <http://e/p> <http://e/o> .", "prefix 'ex'"),
    ('<http://e/s> <http://e/p> "never closed .', "unexpected"),
    ("<http://e/s> <http://e/p> <http://e/o>", "'.'"),
])
def test_what_is_not_turtle_is_refused_with_where(text, why):
    with pytest.raises(TurtleError, match=why):
        parse_turtle(text, base="file:///f.ttl")


def test_a_plugin_is_what_is_typed_one_and_its_name_is_its_own():
    """gxts9.ttl names its *project* "Gxts9sim" in the same file; a reader
    that took the first doap:name it met would call the pedal that."""
    base = (FIXTURES / "gxts9.lv2" / "gxts9.ttl").as_uri()
    described = plugins_described(parse_turtle((FIXTURES / "gxts9.lv2" / "gxts9.ttl").read_text(), base))
    assert described == {GXTS9: {"name": "GxTubeScreamer", "ports": 6, "classes": ["DistortionPlugin"]}}


def test_the_uris_last_segment_is_the_fallback_name():
    assert uri_segment(GXTS9) == "ts9sim"
    assert uri_segment("urn:ardour:a-reverb") == "a-reverb"
    assert uri_segment("http://drobilla.net/plugins/mda/Delay") == "Delay"
    assert uri_segment(NAM) == "neural-amp-modeler-lv2"
    assert uri_segment("http://e/x/") == "x"


# --------------------------------------------------------------------------- #
# Bundles, as installed
# --------------------------------------------------------------------------- #

def test_a_bundle_is_read_from_its_manifest_and_the_files_it_points_at():
    found, problems = read_bundle(FIXTURES / "gxts9.lv2")
    assert found == {GXTS9: {"name": "GxTubeScreamer", "ports": 6, "classes": ["DistortionPlugin"],
                             "bundle": "gxts9.lv2"}}
    assert problems == []


def test_one_file_can_describe_several_plugins_sharing_ports():
    """Rubber Band's four plugins live in one file and share a latency port
    node; lilv counts 9, 8, 11 and 10 ports."""
    found, problems = read_bundle(FIXTURES / "rubberband.lv2")
    assert problems == []
    assert {u.rsplit("#", 1)[1]: (m["name"], m["ports"]) for u, m in found.items()} == {
        "mono": ("Rubber Band Mono Pitch Shifter", 9),
        "r3mono": ("Rubber Band R3 Mono Pitch Shifter", 8),
        "stereo": ("Rubber Band Stereo Pitch Shifter", 11),
        "r3stereo": ("Rubber Band R3 Stereo Pitch Shifter", 10),
    }


def test_a_plugin_whose_data_file_is_missing_is_found_without_a_name_and_said():
    found, problems = read_bundle(FIXTURES / "mda.lv2")
    assert found["http://drobilla.net/plugins/mda/Delay"] == {
        "name": "MDA Delay", "ports": 10, "classes": ["DelayPlugin"], "bundle": "mda.lv2"}
    assert found["http://drobilla.net/plugins/mda/Combo"] == {
        "name": None, "ports": None, "classes": None, "bundle": "mda.lv2"}
    assert len(found) == 36
    assert any("Combo.ttl" in p and "cannot be read" in p for p in problems)
    assert len(problems) == 35, "one per missing file, not one per preset"


def test_a_data_file_outside_its_bundle_is_not_followed(tmp_path):
    bundle = tmp_path / "x.lv2"
    bundle.mkdir()
    (tmp_path / "elsewhere.ttl").write_text('<urn:x> <http://usefulinc.com/ns/doap#name> "No" .\n')
    (bundle / "manifest.ttl").write_text(
        "@prefix lv2: <http://lv2plug.in/ns/lv2core#> .\n"
        "@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .\n"
        "<urn:x> a lv2:Plugin ; rdfs:seeAlso <../elsewhere.ttl> .\n")
    found, problems = read_bundle(bundle)
    assert found == {"urn:x": {"name": None, "ports": None, "classes": None, "bundle": "x.lv2"}}
    assert any("outside the bundle" in p for p in problems)


def test_a_plugin_whose_data_does_not_parse_has_classes_not_known_and_one_with_none_has_none(tmp_path):
    bundle = tmp_path / "x.lv2"
    bundle.mkdir()
    (bundle / "manifest.ttl").write_text(
        "@prefix lv2: <http://lv2plug.in/ns/lv2core#> .\n"
        "@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .\n"
        "<urn:x> a lv2:Plugin ; rdfs:seeAlso <x.ttl> .\n<urn:y> a lv2:Plugin ; rdfs:seeAlso <y.ttl> .\n")
    (bundle / "x.ttl").write_text("<urn:x> {} .\n")
    (bundle / "y.ttl").write_text('<urn:y> <http://usefulinc.com/ns/doap#name> "Y" .\n')
    found, problems = read_bundle(bundle)
    assert (found["urn:x"]["classes"], found["urn:y"]["classes"]) == (None, [])
    assert len(problems) == 1 and "x.ttl" in problems[0]


def test_a_file_that_does_not_parse_is_a_problem_not_a_crash(tmp_path):
    bundle = tmp_path / "x.lv2"
    bundle.mkdir()
    (bundle / "manifest.ttl").write_text("<urn:x> a .\n")
    found, problems = read_bundle(bundle)
    assert found == {}
    assert len(problems) == 1 and "manifest.ttl" in problems[0]


def test_only_the_folder_given_is_scanned(tmp_path):
    """plugins/ and nothing else: never the system's LV2 paths, so the library
    is what the rig can load, not what this machine happens to have."""
    found, problems = scan_plugins(FIXTURES)
    assert set(found) >= {GXTS9, "http://drobilla.net/plugins/mda/Delay"}
    assert {m["bundle"] for m in found.values()} == {"gxts9.lv2", "rubberband.lv2", "mda.lv2", "gx_chorus.lv2",
                                                     "darc.lv2", "MVerb.lv2", "3BandEQ.lv2"}
    absent, problems = scan_plugins(tmp_path / "nope")
    assert absent == {}
    assert problems and "no plugins folder" in problems[0]


# --------------------------------------------------------------------------- #
# The library: manifest, bundles, profiles
# --------------------------------------------------------------------------- #

def test_every_manifest_uri_is_listed_once_in_manifest_order():
    entries = build_library(MANIFEST, {}, {})["plugins"]
    assert [e["uri"] for e in entries] == MANIFEST
    assert len(entries) == len(MANIFEST)


def test_a_name_read_from_the_bundle_is_marked_as_such():
    found, _ = read_bundle(FIXTURES / "gxts9.lv2")
    entry = next(e for e in build_library(MANIFEST, found, {})["plugins"] if e["uri"] == GXTS9)
    assert (entry["name"], entry["name_from"], entry["ports"], entry["bundle"]) == \
        ("GxTubeScreamer", "plugin", 6, "gxts9.lv2")
    assert "note" not in entry


def test_a_name_that_could_not_be_read_falls_back_to_the_uri_and_says_why():
    found, _ = read_bundle(FIXTURES / "mda.lv2")
    entries = {e["uri"]: e for e in build_library(MANIFEST, found, {})["plugins"]}
    overdrive = entries["http://drobilla.net/plugins/mda/Overdrive"]
    assert (overdrive["name"], overdrive["name_from"]) == ("Overdrive", "uri")
    assert "lilv" in overdrive["note"] and "doap:name" in overdrive["note"]
    reverb = entries["urn:ardour:a-reverb"]
    assert (reverb["name"], reverb["name_from"], reverb["bundle"]) == ("a-reverb", "uri", None)
    assert "not found in plugins/" in reverb["note"]


def test_the_amp_is_listed_but_cannot_be_added_and_says_why():
    entry = next(e for e in build_library(MANIFEST, {}, {})["plugins"] if e["uri"] == NAM)
    assert entry["addable"] is False
    assert "Carla" in entry["why_not"]
    others = [e for e in build_library(MANIFEST, {}, {})["plugins"] if e["uri"] not in (NAM, TUNER)]
    assert all(e["addable"] is True and "why_not" not in e for e in others)


def test_the_guitars_tuner_is_listed_but_cannot_be_added_and_says_why():
    """GxTuner is in the manifest because every rig with a guitar channel has
    it, the compiler's, on its own track (#58); on a chain it would show
    nothing, so the drawer never offers it."""
    entry = next(e for e in build_library(MANIFEST, {}, {})["plugins"] if e["uri"] == TUNER)
    assert entry["addable"] is False
    assert "the compiler's" in entry["why_not"] and "#58" in entry["why_not"]


def test_a_profile_gives_its_plugin_groups():
    # Not how many profiles there are: tool/examples/profiles/ grows (#154
    # added the room's and the hall's). The Tube Screamer's is the one known.
    profiles, problems = load_profiles(PROFILES)
    assert problems == []
    assert GXTS9 in profiles
    entries = {e["uri"]: e for e in build_library(MANIFEST, {}, profiles)["plugins"]}
    assert entries[GXTS9]["profile"] is True
    assert entries[GXTS9]["groups"] == [
        {"id": "dirt", "label": "Drive and tone", "provenance": "draft"},
        {"id": "output", "label": "Output", "provenance": "draft"},
    ]
    assert (entries[GXTS9]["name"], entries[GXTS9]["name_from"]) == ("GxTubeScreamer", "profile"), \
        "with no bundle to read, the profile's restated name is the next best"
    assert all(e["profile"] is False and e["groups"] is None
               for u, e in entries.items() if u not in profiles)
    assert all(e["profile"] is True for u, e in entries.items() if u in profiles)


def test_a_profile_for_a_plugin_the_manifest_lacks_is_a_problem(tmp_path):
    (tmp_path / "x.yaml").write_text("plugin: {uri: 'urn:nope', name: Nope}\ngroups: []\n")
    (tmp_path / "bad.yaml").write_text("plugin: [\n")
    profiles, problems = load_profiles(tmp_path)
    assert set(profiles) == {"urn:nope"}
    assert len(problems) == 1 and "bad.yaml" in problems[0]
    result = build_library(MANIFEST, {}, profiles)
    assert any("urn:nope" in p and "not in the manifest" in p for p in result["problems"])


def test_read_library_against_the_real_manifest_and_profile(tmp_path):
    """The real files; the plugins folder is the captured fixtures, since this
    machine may have no plugins/ (it is untracked)."""
    result = read_library(ROOT, plugins_dir=FIXTURES)
    entries = {e["uri"]: e for e in result["plugins"]}
    assert len(entries) == len(MANIFEST)
    assert entries[GXTS9]["name"] == "GxTubeScreamer" and entries[GXTS9]["name_from"] == "plugin"
    assert entries[GXTS9]["groups"][0]["id"] == "dirt"
    assert result["sources"]["plugins_dir"] == str(FIXTURES)
    assert all(not p.startswith("/usr/lib") for p in result["problems"])


# --------------------------------------------------------------------------- #
# Kinds, for the Library drawer (#130)
# --------------------------------------------------------------------------- #

def test_a_kind_is_the_plugins_own_lv2_class_and_none_is_none():
    assert [kind_of(c) for c in (["DistortionPlugin"], ["ChorusPlugin"], ["DelayPlugin"], ["ReverbPlugin"],
                                 ["CompressorPlugin"], ["MultiEQPlugin"], ["WaveshaperPlugin"], ["LimiterPlugin"])] == \
        ["drive", "mod", "delay", "reverb", "dynamics", "eq", "drive", "dynamics"]
    assert kind_of(["DelayPlugin", "ReverbPlugin"]) == "reverb", "a reverb is a delay in LV2's tree: the narrower wins"
    assert kind_of(["DynamicsPlugin", "DistortionPlugin"]) == "drive", "two kinds: the first in the drawer's order"
    # Not one of the six: "Other", whatever the name might suggest.
    assert [kind_of(c) for c in (["PitchPlugin"], ["FilterPlugin"], ["SimulatorPlugin"], [], None)] == [None] * 5


def test_every_kind_is_read_from_a_captured_bundle_and_an_unread_one_has_none():
    result = read_library(ROOT, plugins_dir=FIXTURES)
    entries = {e["uri"]: e for e in result["plugins"]}
    assert [k["id"] for k in result["kinds"]] == ["drive", "mod", "delay", "reverb", "dynamics", "eq"]
    assert [k["label"] for k in result["kinds"]] == ["Drive", "Mod", "Delay", "Reverb", "Dynamics", "EQ"]
    said = {u: (e["kind"], e["classes"]) for u, e in entries.items() if e["kind"]}
    assert said == {
        GXTS9: ("drive", ["DistortionPlugin"]),
        "http://guitarix.sourceforge.net/plugins/gx_chorus_stereo#_chorus_stereo": ("mod", ["ChorusPlugin"]),
        "http://drobilla.net/plugins/mda/Delay": ("delay", ["DelayPlugin"]),
        "http://distrho.sf.net/plugins/MVerb": ("reverb", ["ReverbPlugin"]),
        "http://gareus.org/oss/lv2/darc#mono": ("dynamics", ["CompressorPlugin"]),
        "http://gareus.org/oss/lv2/darc#stereo": ("dynamics", ["CompressorPlugin"]),
        "http://distrho.sf.net/plugins/3BandEQ": ("eq", ["EQPlugin"]),
    }
    # The octave shifts pitch, which is none of the six; mda's Overdrive is
    # declared, its data file missing (classes not known: None, not []);
    # a-reverb's bundle is not there at all (None), so it is not called a
    # reverb by its name.
    assert (entries["http://breakfastquay.com/rdf/lv2-rubberband#mono"]["kind"],
            entries["http://breakfastquay.com/rdf/lv2-rubberband#mono"]["classes"]) == (None, ["PitchPlugin"])
    assert (entries["http://drobilla.net/plugins/mda/Overdrive"]["kind"],
            entries["http://drobilla.net/plugins/mda/Overdrive"]["classes"]) == (None, None)
    assert (entries["urn:ardour:a-reverb"]["kind"], entries["urn:ardour:a-reverb"]["classes"]) == (None, None)


def test_read_library_says_when_the_manifest_cannot_be_read(tmp_path):
    with pytest.raises(library.LibraryError, match="plugin-manifest.txt"):
        read_library(tmp_path)


# --------------------------------------------------------------------------- #
# Against lilv, where it is installed
# --------------------------------------------------------------------------- #

def test_the_reader_agrees_with_lilv_on_every_bundle_in_plugins():
    """Where lilv and the rig's plugins/ are both present (the container, the
    rig machine), every name and port count read here is lilv's."""
    lilv = pytest.importorskip("lilv", reason="lilv is a system package (python3-lilv)")
    plugins_dir = ROOT / "plugins"
    if not plugins_dir.is_dir():
        pytest.skip(f"{plugins_dir} is not present (it is untracked; see docs/reference/plugins.md)")
    from sushi_rig.plugins import _lv2_path

    with _lv2_path(str(plugins_dir)):
        world = lilv.World()
        world.load_all()
    # lilv's collection iterator has a __next__ and no __iter__ (probe._each).
    from sushi_rig.probe import _each

    truth = {}
    for plugin in _each(world.get_all_plugins()):
        truth[str(plugin.get_uri())] = (str(plugin.get_name()), plugin.get_num_ports())
    found, _ = scan_plugins(plugins_dir)
    ours = {u: (m["name"], m["ports"]) for u, m in found.items()}
    assert ours == truth


def _lilv_world(lilv, path):
    from sushi_rig.plugins import _lv2_path

    with _lv2_path(path):
        world = lilv.World()
        world.load_all()
    return world


def test_the_classes_read_here_are_the_ones_each_plugin_in_plugins_declares():
    """The kinds (#130) come from each plugin's declared LV2 classes: where
    lilv and plugins/ are both present (the container, the rig machine),
    the classes read here are exactly the rdf:types lilv holds for the
    plugin, lv2:Plugin aside. This needs no LV2 specification: it compares
    what the bundles say, as lilv read them, with what this reader read."""
    lilv = pytest.importorskip("lilv", reason="lilv is a system package (python3-lilv)")
    plugins_dir = ROOT / "plugins"
    if not plugins_dir.is_dir():
        pytest.skip(f"{plugins_dir} is not present (it is untracked; see docs/reference/plugins.md)")
    from sushi_rig.probe import _each

    world = _lilv_world(lilv, str(plugins_dir))
    rdf_type = world.new_uri(library.RDF_TYPE)
    found, _ = scan_plugins(plugins_dir)
    wrong = {}
    for plugin in _each(world.get_all_plugins()):
        uri = str(plugin.get_uri())
        if uri not in found:
            continue
        declared = sorted({str(n)[len(library.LV2):] for n in _each(plugin.get_value(rdf_type))
                           if str(n).startswith(library.LV2) and str(n) != library.LV2_PLUGIN})
        if found[uri]["classes"] != declared:
            wrong[uri] = (declared, found[uri]["classes"])
    assert wrong == {}


def test_the_classes_read_here_hold_the_one_lilv_gives_with_the_lv2_specification_loaded(tmp_path):
    """And lilv's own answer for a plugin's class (`get_class`) is one of
    them. lilv can only give a class it knows from the LV2 specification's
    class tree (`core.lv2`, lv2core.ttl), which is not a plugin and so not in
    plugins/: with plugins/ alone on LV2_PATH it answers lv2:Plugin for every
    plugin (the container's first run of this test, 2026-11-16, and lv2info
    here, for the captured bundles alone). So the specification is copied
    beside plugins/ for the world this asks, and nothing else from the
    system's LV2 folders is put on the path. The container has it from
    `lv2-dev` (ci/Dockerfile); where no copy is found, this says so."""
    import shutil

    lilv = pytest.importorskip("lilv", reason="lilv is a system package (python3-lilv)")
    plugins_dir = ROOT / "plugins"
    if not plugins_dir.is_dir():
        pytest.skip(f"{plugins_dir} is not present (it is untracked; see docs/reference/plugins.md)")
    spec = next((d / "core.lv2" for d in (Path("/usr/lib/lv2"), Path("/usr/local/lib/lv2"),
                                          Path("/usr/lib/x86_64-linux-gnu/lv2"))
                 if (d / "core.lv2" / "lv2core.ttl").is_file()), None)
    if spec is None:
        pytest.skip("the LV2 specification (core.lv2, from the lv2-dev package) is not installed")
    shutil.copytree(spec, tmp_path / "spec" / "core.lv2")
    from sushi_rig.probe import _each

    world = _lilv_world(lilv, f"{plugins_dir}:{tmp_path / 'spec'}")
    found, _ = scan_plugins(plugins_dir)
    wrong, specific = {}, 0
    for plugin in _each(world.get_all_plugins()):
        uri, said = str(plugin.get_uri()), str(plugin.get_class().get_uri())
        if uri not in found:
            continue
        classes = [library.LV2 + c for c in found[uri]["classes"] or []]
        specific += said != library.LV2_PLUGIN
        if said not in classes and not (said == library.LV2_PLUGIN and found[uri]["classes"] == []):
            wrong[uri] = (said, classes)
    assert wrong == {}
    assert specific, "lilv gave no plugin a class of its own: the specification was not loaded"


# --------------------------------------------------------------------------- #
# Found by review (2026-11-02)
# --------------------------------------------------------------------------- #

def _bundle(tmp_path, files):
    bundle = tmp_path / "x.lv2"
    bundle.mkdir(parents=True)
    for name, text in files.items():
        (bundle / name).write_bytes(text if isinstance(text, bytes) else text.encode())
    return bundle


PREFIXES = ("@prefix lv2: <http://lv2plug.in/ns/lv2core#> .\n"
            "@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .\n"
            "@prefix doap: <http://usefulinc.com/ns/doap#> .\n")


def test_blank_nodes_from_different_files_of_a_bundle_are_different_nodes(tmp_path):
    """Each parse numbered its anonymous nodes from b1, so two data files'
    ports were the same two nodes once their triples were put together."""
    two_ports = PREFIXES + '<urn:x> lv2:port [ lv2:index {0} ] , [ lv2:index {1} ] .\n'
    bundle = _bundle(tmp_path, {
        "manifest.ttl": PREFIXES + "<urn:x> a lv2:Plugin ; rdfs:seeAlso <a.ttl> , <b.ttl> .\n",
        "a.ttl": two_ports.format(0, 1) + '<urn:x> doap:name "X" .\n',
        "b.ttl": two_ports.format(2, 3),
    })
    found, problems = read_bundle(bundle)
    assert problems == []
    assert found["urn:x"]["ports"] == 4
    labelled = PREFIXES + "<urn:x> lv2:port _:p .\n"
    bundle = _bundle(tmp_path / "labelled", {
        "manifest.ttl": PREFIXES + "<urn:x> a lv2:Plugin ; rdfs:seeAlso <a.ttl> , <b.ttl> .\n",
        "a.ttl": labelled, "b.ttl": labelled,
    })
    assert read_bundle(bundle)[0]["urn:x"]["ports"] == 2, "a label is scoped to its document"


def test_tokenising_is_linear_in_the_length_of_the_file():
    """The line number was counted from the start of the text for every token:
    131 KB took a second, and a plugins/ holds megabytes of Turtle, all read
    under the library's lock. 1 MB, a thousand plugins: about a second here,
    and about a minute as it was (scaled from the review's 1.1 s for 131 KB)."""
    import time

    plugins = "".join(
        f'<urn:p{i}> a lv2:Plugin ; doap:name "P{i}" ;\n'
        + "".join(f"  lv2:port [ lv2:index {j} ; lv2:symbol \"s{j}\" ] ;\n" for j in range(20))
        + "  lv2:symbol \"p\" .\n"
        for i in range(1000)
    )
    text = PREFIXES + plugins
    assert len(text) > 1_000_000
    started = time.monotonic()
    described = plugins_described(parse_turtle(text, "file:///big.ttl"))
    assert time.monotonic() - started < 10, "quadratically it was about a minute"
    assert len(described) == 1000 and described["urn:p7"] == {"name": "P7", "ports": 20, "classes": []}


def test_an_error_late_in_a_file_says_its_line():
    text = PREFIXES + "\n" * 40 + '<urn:x> doap:name "bad \\q escape" .\n'
    with pytest.raises(TurtleError, match="line 44: unknown escape"):
        parse_turtle(text, "file:///f.ttl")
    with pytest.raises(TurtleError, match="line 44: unexpected"):
        parse_turtle(PREFIXES + "\n" * 40 + "<urn:x> doap:name {} .\n", "file:///f.ttl")


def test_a_relative_plugins_folder_is_read_not_a_crash(monkeypatch):
    monkeypatch.chdir(FIXTURES.parent.parent)  # tool/tests
    result = read_library(ROOT, plugins_dir=Path("fixtures/lv2"))
    entries = {e["uri"]: e for e in result["plugins"]}
    assert entries[GXTS9]["name_from"] == "plugin"
    found, problems = read_bundle(Path("fixtures/lv2/gxts9.lv2"))
    assert found[GXTS9]["name"] == "GxTubeScreamer" and problems == []


def test_a_manifest_that_is_not_text_is_a_library_error(tmp_path):
    (tmp_path / "plugin-manifest.txt").write_bytes(b"urn:x\n\xff\xfe\n")
    with pytest.raises(library.LibraryError, match="plugin-manifest.txt"):
        read_library(tmp_path)


def test_a_bundle_folder_with_no_manifest_is_said_not_passed_over(tmp_path):
    shutil.copytree(FIXTURES / "gxts9.lv2", tmp_path / "gxts9.lv2")
    (tmp_path / "broken.lv2").mkdir()
    (tmp_path / "archive").mkdir()
    (tmp_path / "loose.ttl").write_text("")
    found, problems = scan_plugins(tmp_path)
    assert set(found) == {GXTS9}
    assert len(problems) == 1
    assert "broken.lv2" in problems[0] and "no manifest.ttl" in problems[0]
