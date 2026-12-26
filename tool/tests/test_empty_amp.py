"""An `amp:` with nothing in it (Sonny, 26 Dec; ADR-0003): a rig-level
`amp: {}` or a blank `amp:` is refused, as an `amp:` that names no model
is, and so is a channel's. A rig with no amp leaves `amp:` out.

Every reader of the rig-level `amp:` agrees with the refusal: the amp form
(`rigfile.amp_form_of`, the conversion `with_amp_form`, the set-up screen's
`iosetup.rig_options`) reads it as the shared amp's, never as a rig with no
amp, and the set-up screen's check (`iosetup.check_layout`) gives the
refusal. `rigedit.has_amp` reads it as no amp: it holds nothing to lose, so
Add amp and a load "with amp" put a real shared amp in its place, and the
file compiles.

Against the real compiler and the frozen rigs; the Add amp and load routes
through the agent, as test_agent_amp_add.py drives them. NOT shown: any of
it on the rig.
"""

from __future__ import annotations

import copy

import pytest
import yaml
from rig_fixtures import FROZEN, FROZEN_LAPTOP

from sushi_rig import iosetup, rigedit, rigfile
from sushi_rig.paths import checkout_root

EMPTY = [pytest.param({}, id="empty"), pytest.param(None, id="blank")]


def base() -> dict:
    """guitar_vocal.yaml: two channels and no `amp:`."""
    raw = yaml.safe_load((FROZEN / "guitar_vocal.yaml").read_text())
    assert "amp" not in raw
    return raw


def refusal(raw) -> list[str]:
    with pytest.raises(rigfile.RigFileError) as refused:
        rigfile.parse_rig(copy.deepcopy(raw))
    return list(refused.value.problems)


# --------------------------------------------------------------------------- #
# The refusals
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("amp", EMPTY)
def test_an_empty_or_blank_rig_amp_is_refused_saying_what_to_write(amp):
    assert refusal({**base(), "amp": amp}) == [
        f"the shared amp: amp: is empty (got {amp!r}): name a model for the shared amp, "
        "or leave amp: out for a rig with no amp; Add amp gives it one"]


def test_a_blank_rig_amp_in_yaml_is_the_same_refusal():
    text = (FROZEN / "guitar_vocal.yaml").read_text().replace("\nchannels:", "\namp:\nchannels:", 1)
    raw = yaml.safe_load(text)
    assert "amp" in raw and raw["amp"] is None
    assert refusal(raw)[0].startswith("the shared amp: amp: is empty (got None)")


@pytest.mark.parametrize("amp", EMPTY)
def test_an_empty_or_blank_channel_amp_is_refused_saying_what_to_write(amp):
    raw = base()
    raw["channels"][0]["amp"] = amp
    assert refusal(raw) == [
        f"channel 'guitar': amp: is empty (got {amp!r}): give it a model for the channel's own amp, "
        "or none for no amp on this channel"]


@pytest.mark.parametrize("form", ["shared", "per_channel"])
@pytest.mark.parametrize("amp", EMPTY)
def test_a_conversion_refuses_an_empty_or_blank_channel_amp_in_the_compilers_words(amp, form):
    raw = base()
    raw["channels"][0]["amp"] = amp
    with pytest.raises(rigfile.RigFileError) as refused:
        rigfile.with_amp_form(raw, form, model="amp/models/x.nam")
    assert list(refused.value.problems) == refusal(raw)


@pytest.mark.parametrize("amp", EMPTY)
def test_a_conversion_to_none_takes_a_channels_empty_amp_away_without_calling_it_dry(amp):
    raw = base()
    raw["channels"][0]["amp"] = amp
    none, notes = rigfile.with_amp_form(raw, "none")
    assert notes == ["guitar: the empty amp: is gone: no amp of its own"]
    assert all("amp" not in c for c in none["channels"])
    rigfile.parse_rig(none)
    raw["channels"][1]["amp"] = amp
    assert rigfile.with_amp_form(raw, "none")[1] == ["guitar, vocal: the empty amp: is gone: no amp of their own"]


def test_a_rig_that_leaves_amp_out_compiles_with_no_amp():
    rig = rigfile.parse_rig(base())
    config = rigfile.emit_compiled(rig, *rigfile.compile_rig(rig))
    assert "_amp" not in config and "_amps" not in config
    assert rigfile.amp_form_of(base()) == "none"


# --------------------------------------------------------------------------- #
# The readers agree
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("amp", EMPTY)
def test_the_amp_form_of_an_empty_or_blank_amp_is_the_shared_amps(amp):
    raw = {**base(), "amp": amp}
    assert rigfile.amp_form_of(raw) == "shared"
    options = iosetup.rig_options(raw)
    assert options["amp_form"] == "shared" and options["amp_input"] == "guitar-in"
    assert iosetup.rig_options(base())["amp_form"] is None, "amp: left out is no amp"


@pytest.mark.parametrize("form", ["shared", "per_channel"])
@pytest.mark.parametrize("amp", EMPTY)
def test_a_conversion_of_an_empty_or_blank_amp_is_refused_but_to_none_takes_it_away(amp, form):
    raw = {**base(), "amp": amp}
    with pytest.raises(rigfile.RigFileError) as refused:
        rigfile.with_amp_form(raw, form, model="amp/models/x.nam")
    assert refused.value.problems[0].startswith(f"the shared amp: amp: is empty (got {amp!r})")
    none, notes = rigfile.with_amp_form(raw, "none")
    assert "amp" not in none and notes == ["the empty amp: is gone: the rig has no amp"]
    rigfile.parse_rig(none)


@pytest.mark.parametrize("amp", EMPTY)
def test_the_set_up_screens_check_gives_the_refusal(amp, tmp_path):
    laid = iosetup.check_layout({**base(), "amp": amp}, FROZEN_LAPTOP.read_text(), checkout_root(), tmp_path)
    assert not laid["ok"] and laid["layout"] is None
    assert any(f"the shared amp: amp: is empty (got {amp!r})" in line for line in laid["refused"]), laid


@pytest.mark.parametrize("amp", EMPTY)
def test_an_empty_or_blank_amp_is_no_amp_to_add_over(amp):
    raw = {**base(), "amp": amp}
    assert not rigedit.has_amp(raw)
    fixed = rigedit.with_amp(raw, rigedit.new_amp("amp/models/x.nam"))
    assert rigedit.has_amp(fixed)
    rigfile.parse_rig(fixed)
    assert rigfile.amp_form_of(fixed) == "shared"
