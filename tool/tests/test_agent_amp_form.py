"""`POST /rigs/{name}/amps`: a rig in another amp form (#128, ADR-0003), as
`rigfile.with_amp_form` converts it, for the set-up screen, which converted
on its own before and differed from the rig file's code in two ways that
matter (Lane 4's compare, 25 Dec): to an amp per channel it kept the model
and dropped the plugin and every knob, a level change on conversion; and
it made two amps on two inputs one shared amp without a word, the second
input's channel playing dry after, where `shared_amp` refuses (Sonny, 24
Dec: two channels on different inputs never share one amp).

Against frozen rigs (rig_fixtures.py) copied into a temporary checkout, and
the real conversions: every refusal here is `rigfile`'s own words. Nothing
is written and no rig is started.

NOT shown: the screen using it, which tests/test_ui_setup.py shows in a
browser.
"""

from __future__ import annotations

import copy
import shutil

import pytest
import yaml

pytest.importorskip("aiohttp")

from rig_fixtures import FROZEN, FROZEN_TWO_AMPS  # noqa: E402
from test_agent_rigfiles import call, files_of, rig_agent, root  # noqa: E402,F401 -- `root`, a fixture

from sushi_rig import rigfile  # noqa: E402


@pytest.fixture
def checkout(root):  # noqa: F811 -- the fixture of test_agent_rigfiles, imported to be used
    """`root`, the rig files tests' checkout, with a rig of a shared amp
    with knobs (electric-clean) and one of two amps on two inputs."""
    rigs = root / "config" / "rigs"
    shutil.copy(FROZEN / "electric-clean.yaml", rigs / "electric-clean.yaml")
    shutil.copy(FROZEN_TWO_AMPS, rigs / "two-amps.yaml")
    return root


def doc(path):
    return yaml.safe_load(path.read_text())


def amps(path, form, **extra):
    agent, _ = rig_agent(path.parents[2])
    return call(agent, "POST", f"/rigs/{path.stem}/amps", json={"form": form, **extra})


def test_to_an_amp_per_channel_each_channel_keeps_the_plugin_and_every_knob(checkout):
    """electric-clean's shared amp at Output Lvl -0.4 is each channel's amp
    at -0.4, its plugin too: not a model alone, at the knobs' defaults."""
    path = checkout / "config" / "rigs" / "electric-clean.yaml"
    before = files_of(checkout)
    shared = doc(path)["amp"]
    status, body = amps(path, "per_channel")
    assert status == 200, body
    assert body["form"] == "per_channel" and body["was"] == "shared"
    assert "amp" not in body["rig"]
    amped = [c for c in body["rig"]["channels"] if "amp" in c]
    assert amped, body["rig"]
    for channel in amped:
        assert channel["amp"] == shared
        assert channel["amp"]["parameters"]["Output Lvl"] == -0.4
        assert channel["amp"]["plugin"] == "nam"
    assert (body["rig"], body["notes"]) == rigfile.amp_per_channel(doc(path))
    assert files_of(checkout) == before, "a conversion writes nothing"


def test_two_amps_on_two_inputs_made_one_shared_amp_is_refused_with_rigfiles_reason(checkout):
    """in2-amp, on vocal-in, would play dry behind a shared amp on
    guitar-in: refused, 409 `amp_form`, in `shared_amp`'s words."""
    path = checkout / "config" / "rigs" / "two-amps.yaml"
    before = files_of(checkout)
    status, body = amps(path, "shared")
    assert status == 409, body
    assert body["code"] == "amp_form"
    with pytest.raises(rigfile.RigFileError) as caught:
        rigfile.shared_amp(doc(path))
    assert body["problems"] == caught.value.problems
    assert any("two channels on different inputs may not use the same shared amp" in p for p in body["problems"])
    assert files_of(checkout) == before


def test_a_draft_sent_is_converted_not_the_file(checkout):
    """The screen sends its draft: the answer is of that, not of the file.
    two-amps with in2-amp moved onto guitar-in shares, keeping in1-amp's."""
    path = checkout / "config" / "rigs" / "two-amps.yaml"
    draft = doc(path)
    draft["channels"][2]["input"] = "guitar-in"
    status, body = amps(path, "shared", rig=draft, keep="in1-amp")
    assert status == 200, body
    assert body["rig"]["amp"] == doc(path)["channels"][0]["amp"]
    assert {c["name"]: c.get("amp") for c in body["rig"]["channels"]} == {
        "in1-amp": None, "in1-dry": "none", "in2-amp": None}
    assert (body["rig"], body["notes"]) == rigfile.shared_amp(draft, "in1-amp")


def test_to_none_every_amp_goes(checkout):
    path = checkout / "config" / "rigs" / "two-amps.yaml"
    status, body = amps(path, "none")
    assert status == 200, body
    assert "amp" not in body["rig"] and all("amp" not in c for c in body["rig"]["channels"])
    assert body["was"] == "per_channel"


def test_from_no_amp_to_shared_takes_the_model_given_or_is_refused(checkout):
    path = checkout / "config" / "rigs" / "two-amps.yaml"
    _, none = amps(path, "none")
    status, body = amps(path, "shared", rig=none["rig"])
    assert status == 409 and body["code"] == "amp_form", body
    status, body = amps(path, "shared", rig=none["rig"], model="amp/models/Neve 2.nam")
    assert status == 200, body
    # Its plugin stated: a model alone left `plugins` with a rig it could not read.
    assert body["rig"]["amp"] == {"plugin": "nam", "model": "amp/models/Neve 2.nam"}


def test_the_form_it_has_is_the_rig_as_it_is(checkout):
    path = checkout / "config" / "rigs" / "electric-clean.yaml"
    status, body = amps(path, "shared")
    assert status == 200 and body["rig"] == doc(path) and body["notes"] == []


@pytest.mark.parametrize("body, said", [
    ({"form": "both"}, "form must be one of"),
    ({}, "form must be one of"),
    ({"form": "shared", "extra": 1}, "give"),
    ({"form": "shared", "keep": 3}, "keep must be a string"),
    ({"form": "shared", "rig": [1]}, "rig must be"),
])
def test_a_body_of_the_wrong_shape_is_400(checkout, body, said):
    agent, _ = rig_agent(checkout)
    status, answer = call(agent, "POST", "/rigs/two-amps/amps", json=body)
    assert status == 400 and said in answer["reason"], answer


def test_a_rig_not_in_config_rigs_is_404(checkout):
    agent, _ = rig_agent(checkout)
    status, _ = call(agent, "POST", "/rigs/nothing-here/amps", json={"form": "none"})
    assert status == 404


def test_the_conversion_is_pure():
    """`with_amp_form` leaves what it was given as it was."""
    raw = doc(FROZEN_TWO_AMPS)
    kept = copy.deepcopy(raw)
    for form in rigfile.AMP_FORMS:
        try:
            rigfile.with_amp_form(raw, form, keep="in1-amp")
        except rigfile.RigFileError:
            pass
    assert raw == kept


# --- #445's review ------------------------------------------------------------------

@pytest.mark.parametrize("parameters, said", [
    ({"Input Lvl": "loud"}, "Input Lvl must be a number (got 'loud')"),
    ({"Bogus": 1.0}, "unknown parameter 'Bogus'"),
    ({"Input Lvl": 1e9}, "Input Lvl must be from"),
    ({"Input Lvl": True}, "Input Lvl must be a number (got True)"),
])
def test_the_compiler_checks_the_shared_amps_knobs_as_a_channel_amps(parameters, said):
    """M1: a rig-level amp's knobs were not checked, so a knob that is not
    a number, not NAM's, or out of its range compiled."""
    raw = doc(FROZEN / "electric-clean.yaml")
    raw["amp"]["parameters"] = {**raw["amp"]["parameters"], **parameters}
    with pytest.raises(rigfile.RigFileError) as caught:
        rigfile.parse_rig(raw)
    assert any(p.startswith("the shared amp: amp: ") and said in p for p in caught.value.problems), \
        caught.value.problems
    channel = doc(FROZEN_TWO_AMPS)
    channel["channels"][0]["amp"]["parameters"] = parameters
    with pytest.raises(rigfile.RigFileError) as same:
        rigfile.parse_rig(channel)
    assert any(said in p for p in same.value.problems), "the channel amp's check, which the shared amp's is"


def test_a_channel_amp_that_is_not_one_is_refused_not_a_500(checkout):
    """L1: a draft whose channel `amp` is a list, made shared, was a
    TypeError in `shared_amp`, a 500."""
    path = checkout / "config" / "rigs" / "two-amps.yaml"
    draft = doc(path)
    draft["channels"][2]["input"] = "guitar-in"
    draft["channels"][2]["amp"] = ["amp/models/Neve 1.nam"]
    for form in ("shared", "per_channel"):
        status, body = amps(path, form, rig=draft, keep="in1-amp")
        assert status == 409 and body["code"] == "amp_form", body
        assert any("channel 'in2-amp': amp must be a mapping" in p for p in body["problems"]), body


def test_none_takes_away_amp_none_too_on_a_rig_already_of_no_amp(checkout):
    """L2: "none" on a rig whose only amps are `amp: none` takes those away
    as well, as its docstring says, and the form was "none" (R7: `amp:
    none` is no amp)."""
    path = checkout / "config" / "rigs" / "two-amps.yaml"
    draft = doc(path)
    for channel in draft["channels"]:
        channel["amp"] = "none"
    assert rigfile.amp_form_of(draft) == "none"
    status, body = amps(path, "none", rig=draft)
    assert status == 200 and body["was"] == "none", body
    assert all("amp" not in c for c in body["rig"]["channels"])
    status, body = amps(path, "per_channel", rig=draft)
    assert status == 200 and body["was"] == "none" and body["rig"] == draft, body


def test_shared_to_none_takes_the_shared_amp_away(checkout):
    """R2: from one shared amp, "none" leaves no rig-level amp, and says so."""
    path = checkout / "config" / "rigs" / "electric-clean.yaml"
    status, body = amps(path, "none")
    assert status == 200 and body["was"] == "shared", body
    assert "amp" not in body["rig"]
    assert body["notes"] == ["the shared amp is gone: every channel is dry"]


@pytest.mark.parametrize("model", ["", "   "])
def test_a_shared_amp_from_no_amp_with_no_model_to_name_is_refused(checkout, model):
    """R6: the model a shared amp is made of, from no amp, is checked."""
    path = checkout / "config" / "rigs" / "two-amps.yaml"
    _, none = amps(path, "none")
    status, body = amps(path, "shared", rig=none["rig"], model=model)
    assert status == 409 and body["code"] == "amp_form", body
    assert body["problems"] == (["the rig has no amp to share: give the shared amp's model"] if not model
                                else ["the shared amp: amp: model must name a .nam file (got '   ')"])


def test_none_on_a_rig_with_no_amp_at_all_says_nothing_dry():
    """C7: no amp to take away, so no "dry" note: the rig as it was."""
    raw = doc(FROZEN / "guitar_vocal.yaml")
    assert "amp" not in raw and all("amp" not in c for c in raw["channels"])
    out, notes = rigfile.with_amp_form(raw, "none")
    assert out == raw and notes == []


# --- every amp a conversion makes says its plugin -----------------------------------

def test_a_shared_amp_made_from_no_amp_states_its_plugin():
    """A shared amp of a model alone compiled to an `_amp` with no plugin,
    which `plugins` could not read, so `plugins check` failed for the whole
    checkout over the one rig: it is written `plugin: nam`, the plugin the
    compiler plays for it."""
    raw = doc(FROZEN_TWO_AMPS)
    none, _ = rigfile.with_amp_form(raw, "none")
    out, _ = rigfile.with_amp_form(none, "shared", model="amp/models/Neve 2.nam")
    assert out["amp"] == {"plugin": "nam", "model": "amp/models/Neve 2.nam"}
    assert rigfile.parse_rig(out).amp == out["amp"]


def test_a_shared_amp_kept_from_a_channel_amp_with_no_plugin_states_it():
    """two-amps' in2-amp names no plugin: moved onto guitar-in and kept, the
    shared amp it becomes says `plugin: nam`, its model and knobs as they were."""
    raw = doc(FROZEN_TWO_AMPS)
    raw["channels"][2]["input"] = "guitar-in"
    assert "plugin" not in raw["channels"][2]["amp"]
    out, _ = rigfile.with_amp_form(raw, "shared", keep="in2-amp")
    assert out["amp"] == {"plugin": "nam", "model": "amp/models/Neve 1.nam"}


def test_channel_amps_copied_from_a_shared_amp_with_no_plugin_state_it():
    """A shared amp of a model alone, made an amp per channel: each copy
    says `plugin: nam`, and nothing else of it changes."""
    raw = doc(FROZEN / "electric-clean.yaml")
    del raw["amp"]["plugin"]
    shared = copy.deepcopy(raw["amp"])
    out, _ = rigfile.with_amp_form(raw, "per_channel")
    amped = [c["amp"] for c in out["channels"] if "amp" in c]
    assert amped and all(a == {"plugin": "nam", **shared} for a in amped), amped


def test_a_conversion_keeps_a_plugin_the_amp_already_names():
    """Stated only where it is missing: an amp that names its plugin keeps
    the mapping it had, key order too, so a file round-trips as it was."""
    raw = doc(FROZEN / "electric-clean.yaml")
    out, _ = rigfile.with_amp_form(raw, "per_channel")
    amped = [c["amp"] for c in out["channels"] if "amp" in c]
    assert amped and all(list(a.items()) == list(raw["amp"].items()) for a in amped)
