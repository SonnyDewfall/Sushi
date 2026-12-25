"""The page's knobs capped at a profile's limit (#178): rig.js's decisions,
imported into a bare page. The agent's refusals past a limit are
test_limits.py's; this is that the page never asks for one, whichever way
a value is made (a drag, a step, a typed value), and that a hidden
parameter shown by a card's All is capped as a shown one is.

GxEchoCat's Output is the case: 0 to 4 in Sushi, +78 dB at the top,
limited to 1.5 (examples/profiles/gxechocat.yaml), which is 0.375
normalised.
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("aiohttp")

from test_ui import blank, browser, rigjs  # noqa: E402,F401

from sushi_rig.profile import load_profile  # noqa: E402
from sushi_rig.ui import panel_profile  # noqa: E402

PROFILES = Path(__file__).parent.parent / "examples" / "profiles"
OUTPUT = "{automatable: true, value: 0.25, min_domain_value: 0, max_domain_value: 4}"


def echo_panel() -> dict:
    flat, problems = panel_profile(load_profile(PROFILES / "gxechocat.yaml"))
    assert problems == []
    return flat


def test_the_profiles_limit_is_sent_to_the_page():
    entries = {p["name"]: p for p in echo_panel()["parameters"]}
    assert entries["Output"]["limit"] == {"min": 0.0, "max": 1.5}
    assert entries["Input"]["limit"] == {"min": 0.0, "max": 0.5}
    assert entries["Sustain"]["limit"] is None


def test_a_knob_turned_past_the_limit_stops_there_however_it_is_turned(blank):
    out = rigjs(blank, f"""
      const c = R.makeControl('Output', {OUTPUT}, {{label: 'Output', limit: {{min: 0, max: 1.5}}}});
      const plain = R.makeControl('Output', {OUTPUT}, {{label: 'Output'}});
      return {{
        limit: c.limit, note: c.notes,
        drag: R.valueAt(c, 1), dragInside: R.valueAt(c, 0.2),
        typed: R.parseTyped(c, '4'), typedInside: R.parseTyped(c, '1'),
        display: R.fromDisplay(c, 3), step: R.stepped(c, 0.375, 10), stepDown: R.stepped(c, 0.375, -1),
        unlimited: R.valueAt(plain, 1),
      }};""")
    assert out["limit"] == {"min": 0, "max": 1.5}
    assert out["note"] == ["held to 0 to 1.5 by its profile"]
    assert out["drag"] == pytest.approx(0.375), "a full sweep stops at the limit"
    assert out["dragInside"] == pytest.approx(0.2), "inside it, the knob is as it was"
    assert out["typed"]["ok"] and out["typed"]["v"] == pytest.approx(0.375) and out["typed"]["clamped"]
    assert out["typedInside"]["v"] == pytest.approx(0.25) and not out["typedInside"]["clamped"]
    assert out["display"] == pytest.approx(0.375)
    assert out["step"] == pytest.approx(0.375), "a step up from the limit stays there"
    assert out["stepDown"] < 0.375
    assert out["unlimited"] == 1, "a control with no limit reaches its top"


def test_a_hidden_parameter_shown_by_all_is_capped_too(blank):
    """A card's All draws a hidden parameter plainly (`plainEntry`), and
    the agent refuses past its limit either way."""
    out = rigjs(blank, f"""
      const panel = R.unitPanel({{Output: {OUTPUT}, Input: {OUTPUT}}}, arg);
      const hidden = Object.fromEntries(panel.hidden.map((c) => [c.name, c]));
      return {{output: R.valueAt(hidden.Output, 1), input: R.valueAt(hidden.Input, 1), limit: hidden.Output.limit}};""",
                 echo_panel())
    assert out["limit"] == {"min": 0, "max": 1.5}
    assert out["output"] == pytest.approx(0.375)
    assert out["input"] == pytest.approx(0.125), "Input's 0.5 over this stand-in's 0 to 4"


@pytest.mark.parametrize("limit", ["null", "{min: 2, max: 1}", "{min: 'a', max: 1}", "{min: 5, max: 6}"])
def test_a_limit_that_is_not_one_caps_nothing(blank, limit):
    out = rigjs(blank, f"""
      const c = R.makeControl('Output', {OUTPUT}, {{label: 'Output', limit: {limit}}});
      return [c.limit, R.valueAt(c, 1)];""")
    assert out == [None, 1]


def test_a_limit_is_held_inside_sushis_range(blank):
    out = rigjs(blank, f"""
      const c = R.makeControl('Output', {OUTPUT}, {{label: 'Output', limit: {{min: -1, max: 1.5}}}});
      return c.limit;""")
    assert out == {"min": 0, "max": 1.5}
