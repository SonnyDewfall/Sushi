"""C's Next and D's Mute all on the page (#224): PEDALS, and the muted stage and rack.

Chromium against a real agent over the fake of `ui_fake.py` with pedals
(`Served(save=True, pedals=True)`): the machine file's FBV gives C `job: next`
and D `job: mute-all`, the agent's real listener reads `ui_fake.UiPedals`'
fake port, and the agent's real `POST /rig/mute` sets the fake rig's master
mute and keeps it in the fake's state file. What a monitor hears is not here:
tool/spikes/master_mute/ measured that on a running Sushi.
"""

from __future__ import annotations

import re

import pytest

pytest.importorskip("aiohttp")

from test_ui import Page, browser, expect, served, until  # noqa: E402,F401
from test_ui_midi_assign import PHONE, rack, summary, unlock  # noqa: E402
from ui_fake import RIG_FILE, Served  # noqa: E402


@pytest.fixture
def pedals_served():
    with Served(save=True, pedals=True) as s:
        yield s


def master_mute(s):
    return s.rig.info["master"]["mute"]["value"]


def stage(browser, s, **size):
    page = Page(browser, s.url + "/#stage", **size)
    page.page.wait_for_selector(".stage-screen .card")
    return page


# --------------------------------------------------------------------------- #
# PEDALS
# --------------------------------------------------------------------------- #


STALE = RIG_FILE + "midi:\n  controller: fbv\n  controls:\n  - {control: c, bypass: board/overdrive}   # an old line\n"


def stale_line(row):
    return row.locator(".pedal-stale")


def test_a_drop_refused_for_unsaved_work_offers_save_and_drop(browser):
    """#266: a Drop whose file needs a restart to play (here a pedal on the
    vocal's volume written after the rig came up) while knobs are turned and
    not saved is refused, as an assignment is; the activity zone offers
    Save & drop, which saves and then drops the line, the restart that plays
    the file offered after."""
    with Served(save=True, pedals=True, rig_file=STALE) as s:
        path = s.save.root / "config" / "rigs" / "electric_board.yaml"
        page = rack(browser, s)
        p = page.page
        unlock(p)
        path.write_text(STALE + "  - {control: pedal, volume: vocal}\n")
        from sushi_rig import agent_client

        assert agent_client.ask(s.url, "POST", "/live/parameter",
                                {"processor": "overdrive", "parameter": "Drive", "value": 0.4})[0] == 200
        row = p.locator('section.pedals .pedal-row[data-control="c"]')
        row.get_by_role("button", name="Drop").click()
        result = p.locator(".activity .pedal-result")
        expect(result.locator("strong")).to_have_text("Not dropped: C's old line")
        assert "control: c" in path.read_text(), "nothing written yet"
        p.locator(".activity").get_by_role("button", name="Save & drop").click()
        until(lambda: "control: c" not in path.read_text())
        assert "{control: pedal, volume: vocal}" in path.read_text()
        offer = p.locator(".activity .pedal-result").get_by_role("button", name="Restart", exact=True)
        expect(offer).to_be_visible()
        page.close()


# --------------------------------------------------------------------------- #
# Muted, on the stage
# --------------------------------------------------------------------------- #


# --------------------------------------------------------------------------- #
# Muted, on the rack
# --------------------------------------------------------------------------- #


# --------------------------------------------------------------------------- #
# PR #258's review: muted is Sushi's word, the state file's only as a fallback
# --------------------------------------------------------------------------- #

def test_muted_is_what_sushi_says_and_the_state_file_only_where_sushi_was_not_read(browser, pedals_served):
    from test_ui import rigjs

    page = Page(browser, pedals_served.url + "/profiles")
    out = rigjs(page.page, """
      const health = (muted) => ({ok: true, body: {rig: {running: true, config_name: 'r', uptime_seconds: 60,
        ...(muted ? {muted: true} : {})}, agent: {}}});
      const live = (v) => ({ok: true, body: {parameter_info: {master: {mute: {automatable: true, value: v}}}}});
      const view = (h, l) => { const v = R.muteView(h, l); return [v.muted, v.label, v.file]; };
      return {
        agree: view(health(true), live(1)),
        sushiOnly: view(health(false), live(1)),
        fileOnly: view(health(true), live(0)),
        unread: view(health(true), {ok: false, reason: 'no answer'}),
        none: view(health(false), null),
        tone: R.rigStatus(health(false), live(1)).tone,
        toneFile: R.rigStatus(health(true), live(0)).tone,
        title: R.muteView(health(false), live(1)).title,
      };""")
    assert out["agree"] == [True, "Unmute", None]
    assert out["sushiOnly"] == [True, "Unmute", "unmuted"], "silent, so Unmute is offered whatever the file says"
    assert out["fileOnly"] == [False, "Mute all", "muted"]
    assert out["unread"] == [True, "Unmute", None], "Sushi not read: the file's word"
    assert out["none"] == [False, "Mute all", None]
    assert (out["tone"], out["toneFile"]) == ("muted", "up")
    assert "The state file says unmuted, so a restart would come back unmuted" in out["title"]
    page.close()


