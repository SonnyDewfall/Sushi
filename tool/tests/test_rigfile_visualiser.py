"""A rig's look on the visualiser (#229): the rig file's `visualiser:`, its
`palette` and `looks` by the page's own names, parsed and refused by name
as the rest of the file is, carried into the compiled config for the agent
to serve, kept by a save, and no reason for a switch to restart. The names
are held to the page's (ui/static/rig.js, read as text, not run)."""

from __future__ import annotations

import copy
import re

import pytest

from sushi_rig import rigfile
from sushi_rig.paths import checkout_root
from sushi_rig.rigfile import RigFileError, diff, emit_rig, fold_state, parse_rig

RIG_JS = checkout_root() / "tool" / "src" / "sushi_rig" / "ui" / "static" / "rig.js"


def rig(**top):
    return {
        "kind": "rig", "schema_version": 1, "name": "two",
        "channels": [{"name": "lead", "input": "guitar-in", "width": "mono", "chain": []}],
        "master": {"output": "monitor-out", "chain": []},
        **top,
    }


def refusal(visualiser):
    with pytest.raises(RigFileError) as caught:
        parse_rig(rig(visualiser=visualiser))
    return caught.value.problems


def test_the_names_are_the_pages_own():
    text = RIG_JS.read_text()
    colours = text[text.index("export const EQ_COLOURS = ["):]
    colours = colours[:colours.index("];")]
    looks = text[text.index("export const VISUALISER_LOOKS = ["):]
    looks = looks[:looks.index("];")]
    assert tuple(re.findall(r'\{ name: "([^"]+)", rgb:', colours)) == rigfile.VISUALISER_COLOURS
    assert tuple(re.findall(r'\{ name: "([^"]+)", kind:', looks)) == rigfile.VISUALISER_LOOKS


def test_a_palette_and_looks_are_read_as_written():
    said = {"palette": ["violet", "deep red", "cyan"], "looks": ["Tunnel", "Mono bars"]}
    assert parse_rig(rig(visualiser=copy.deepcopy(said))).visualiser == said
    assert parse_rig(rig(visualiser={"looks": ["Embers"]})).visualiser == {"looks": ["Embers"]}
    assert parse_rig(rig(visualiser={"palette": ["red"]})).visualiser == {"palette": ["red"]}
    assert parse_rig(rig()).visualiser is None, "a rig without one has none"


@pytest.mark.parametrize("visualiser, said", [
    (None, "visualiser must be a mapping of palette and looks (got None)"),
    (["red"], "visualiser must be a mapping of palette and looks"),
    ({}, "visualiser must name a palette, looks, or both"),
    ({"colours": ["red"]}, "visualiser: unknown key 'colours' (expected one of palette, looks)"),
    ({"palette": "red"}, "visualiser: palette must be a list of the visualiser's colours, at least one"),
    ({"palette": []}, "visualiser: palette must be a list of the visualiser's colours, at least one"),
    ({"looks": "Embers"}, "visualiser: looks must be a list of the visualiser's looks, at least one"),
    ({"palette": ["pink"]}, "visualiser: palette: 'pink' is not one of the visualiser's colours (deep red, red,"),
    ({"palette": [1]}, "visualiser: palette: 1 is not one of the visualiser's colours"),
    ({"looks": ["embers"]}, "visualiser: looks: 'embers' is not one of the visualiser's looks (Embers, Tide,"),
    ({"looks": ["random"]}, "visualiser: looks: 'random' is not one of the visualiser's looks"),
    ({"palette": ["red", "blue", "red"]}, "visualiser: palette names 'red' more than once"),
    ({"looks": ["Tide", "Tide"]}, "visualiser: looks names 'Tide' more than once"),
])
def test_a_visualiser_that_is_not_one_is_refused_by_name(visualiser, said):
    problems = refusal(visualiser)
    assert any(p.startswith(said) for p in problems), problems


def test_every_problem_of_it_is_said_at_once_beside_the_rest_of_the_file():
    raw = rig(visualiser={"palette": ["pink"], "looks": ["Nope"], "speed": 2})
    raw["name"] = "no spaces allowed"
    with pytest.raises(RigFileError) as caught:
        parse_rig(raw)
    said = "\n".join(caught.value.problems)
    for part in ("'pink'", "'Nope'", "unknown key 'speed'", "name 'no spaces allowed'"):
        assert part in said, said


def test_it_is_compiled_for_the_agent_and_nothing_else_changes():
    said = {"palette": ["orange", "yellow"], "looks": ["Embers", "Bloom"]}
    plain = emit_rig(parse_rig(rig()))
    config = emit_rig(parse_rig(rig(visualiser=said)))
    assert config[rigfile.VISUALISER] == said
    assert {k: v for k, v in config.items() if k != rigfile.VISUALISER} == plain
    assert rigfile.VISUALISER not in plain, "a rig without one compiles as before"


def test_a_switch_between_rigs_that_differ_only_in_it_is_made_live():
    before = emit_rig(parse_rig(rig(visualiser={"palette": ["red"]})))
    after = emit_rig(parse_rig(rig(visualiser={"looks": ["Storm"]})))
    plain = emit_rig(parse_rig(rig()))
    for running, upcoming in ((before, after), (plain, after), (before, plain)):
        plan = diff(running, upcoming)
        assert isinstance(plan, rigfile.SwitchPlan), getattr(plan, "codes", plan)


def test_a_save_keeps_it_as_written():
    raw = rig(visualiser={"palette": ["green", "blue"], "looks": ["Aurora"]})
    folded = fold_state(copy.deepcopy(raw), {"processors": {}, "tracks": {"lead": ["lead_send"]}})
    assert folded["visualiser"] == raw["visualiser"]
