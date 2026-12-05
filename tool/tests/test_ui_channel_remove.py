"""A channel removed from the running rig on the page (#190): a strip's
Remove, which asks "Remove?" naming what goes, then removes the channel, its
chain and its send, the MIDI controls that name it once dropped, and asks
"Restart?" before a removal that restarts Sushi.

Two layers, as test_ui_channel_load.py has them: rig.js's decisions imported
into a bare page, then the rack driven in Chromium against a real agent
over the fake of `ui_fake.py`, with a checkout in a temporary folder whose
rig file the agent's real route writes, compiled by the real compiler first.

What stands in for what. The running rig is `ui_fake.UiRig`; the switch
into the edited file is `UiLifecycle.switch_held`, which says "live" (or a
restart, when a test says so), and the fake then takes the file's tracks
(`UiSave.switched`), so the strip going is a reading of the fake. Whether
the removal is live or a restart is decided by the agent's real
`rigfile.diff`, over `UiRig.remove_track`. Nothing here is the rig machine,
a phone or a pedal.
"""

from __future__ import annotations

import re

import pytest
import yaml

pytest.importorskip("aiohttp")

from test_ui import Watched, blank, browser, expect, rigjs, served  # noqa: E402,F401
from ui_fake import RIG_FILE, Served  # noqa: E402

# On B and A: a line on C or D is not used, and names nothing (#266).
MAPPED = RIG_FILE + "midi:\n  controller: fbv\n  controls:\n  - {control: b, mute: vocal}\n  - {control: a, bypass: board/delay}\n"


@pytest.fixture
def files_served():
    with Served(save=True) as served:
        yield served


def rack(browser, served):
    page = Watched(browser, served, "/#rack")
    page.page.wait_for_selector(".unit")
    return page


def unlock(p):
    lock = p.locator("button.lock")
    lock.click()
    lock.click()
    expect(lock).to_have_text("Lock off · editing")


def path_of(served):
    return served.save.root / "config" / "rigs" / "electric_board.yaml"


def channels(served):
    return [c["name"] for c in yaml.safe_load(path_of(served).read_text())["channels"]]


def ask(p, channel):
    """The strip's Remove pressed: its panel, which says what goes. The
    question and what the removal said are the activity zone's (`bar`)."""
    p.get_by_role("button", name=f"Remove {channel}", exact=True).click()
    group = p.get_by_role("group", name=f"Remove {channel}?")
    expect(group).to_be_visible()
    return group


def bar(p):
    """The activity zone (#245), where the question is asked and the answer said."""
    return p.locator(".activity")


# --------------------------------------------------------------------------- #
# The decisions, pure (rig.js)
# --------------------------------------------------------------------------- #

def test_the_call_what_goes_and_what_names_the_channel(blank):
    out = rigjs(blank, """
      const controls = [{control: 'd', mute: 'vocal'}, {control: 'c', bypass: 'board/delay'},
                        {control: 'k', parameter: 'vocal/vocal_delay/Mix'}, {control: 'p', blend: ['board', 'vocal']},
                        {control: 'v', volume: 'vocalist'}, null, {control: 'x'}];
      return {
        calls: [R.channelRemoveCall('my vocal', {}, 'electric_board'),
                R.channelRemoveCall('vocal', {discard: true, dropMidi: true, restart: true, label: 'x'})],
        named: R.midiNaming(controls, 'vocal').map((m) => m.control),
        none: R.midiNaming(null, 'vocal'),
        goes: R.channelGoes({name: 'vocal', plugins: ['vocal_delay']}, controls),
        bare: R.channelGoes({name: 'board', plugins: ['a', 'b']}, null),
        locked: R.lockRefusal(true, 'remove_channel'),
        unlocked: R.lockRefusal(false, 'remove_channel'),
        undoLocked: R.undoButton({ok: true, body: {next: {seq: 3, kind: 'file', act: 'remove_channel',
          label: 'remove channel vocal', can: true}}}, {locked: true}),
      };""")
    assert out["calls"][0] == {"path": "/rig/channels/my%20vocal/remove",
                               "json": {"restart": False, "rig": "electric_board"}}
    assert out["calls"][1] == {"path": "/rig/channels/vocal/remove",
                               "json": {"restart": True, "discard": True, "drop_midi": True}}
    assert out["named"] == ["d", "k", "p"] and out["none"] == []
    assert out["goes"]["words"] == "vocal · 1 plugin · 3 MIDI"
    assert out["goes"]["title"] == ("vocal, its chain (vocal_delay) and its send (vocal_send), and MIDI d (mute vocal), "
                                    "k (parameter vocal/vocal_delay/Mix), p (blend board, vocal) go.")
    assert out["bare"]["words"] == "board · 2 plugins"
    assert out["locked"].startswith("Locked: removing a channel changes the rig's structure")
    assert out["unlocked"] is None
    assert out["undoLocked"] == {"disabled": True, "title": "Locked: remove channel vocal", "cant": False}


def test_what_a_removal_says_and_the_second_tap_each_refusal_offers(blank):
    out = rigjs(blank, """
      const ok = (body) => ({ok: true, status: 200, body: {ok: true, ...body}});
      const no = (code, reason, body = {}) => ({ok: false, status: 409, code, reason, body: {ok: false, code, reason, ...body}});
      const mappings = [{control: 'd', binding: 'mute', target: 'vocal', why: "it is the channel's mute"},
                        {control: 'p', binding: 'blend', target: ['board', 'vocal'], why: 'a blend needs two channels'}];
      return {
        live: R.removeOutcome('vocal', ok({file: 'config/rigs/r.yaml', how: 'live', why: [], dropped: [mappings[0]],
          kept_before: {id: 'x'}})),
        restarted: R.removeOutcome('board', ok({file: 'f', how: 'restart',
          why: [{code: 'track', detail: "track 'vocal': inputs differ"}], dropped: []})).text,
        filed: R.removeOutcome('keys', ok({file: 'f', how: 'file', dropped: [], kept_before: {id: 'x'}})),
        unsaved: R.removeOutcome('vocal', no('unsaved', 'r is running with 1 change')),
        midi: R.removeOutcome('vocal', no('midi', 'names vocal', {mappings}), {discard: true}),
        restarts: R.removeOutcome('vocal', no('restarts', 'nothing was written: removing vocal restarts Sushi: x',
          {why: []}), {dropMidi: true}),
        last: R.removeOutcome('vocal', no('last_channel', "vocal is r's only channel")),
        unswitched: R.removeOutcome('vocal', no('not_switched', "r's file was written (without vocal), but",
          {written: true, midi_note: 'the pedals follow the rig as it runs'})),
      };""")
    assert out["unswitched"]["title"] == "Not switched" and out["unswitched"]["offer"] is None
    assert out["unswitched"]["notes"] == ["the pedals follow the rig as it runs."]
    assert out["live"]["title"] == "Removed vocal"
    assert out["live"]["text"] == "Live. Wrote config/rigs/r.yaml; not committed. Revert… goes back."
    assert out["live"]["notes"] == ["Dropped MIDI d (mute vocal)."]
    assert out["restarted"] == "Restarted (track 'vocal': inputs differ). Wrote f; not committed."
    assert out["filed"]["title"] == "Removed keys"
    assert out["filed"]["text"] == "Removed from file. Wrote f; not committed. Revert… goes back.", \
        "a channel not yet playing: nothing restarted"
    assert out["unsaved"]["title"] == "Not removed"
    assert out["unsaved"]["offer"] == {"label": "Remove anyway", "discard": True}
    assert out["midi"]["offer"] == {"label": "Drop 2 and remove", "discard": True, "dropMidi": True}
    assert out["midi"]["midi"] == "d, p", "the controls are named on the page"
    assert out["midi"]["notes"] == ["d: mute vocal. it is the channel's mute.", "p: blend board, vocal. a blend needs two channels."]
    assert out["restarts"]["ask"] == "restart"
    assert out["restarts"]["offer"] == {"dropMidi": True, "restart": True}, "what was said yes to is kept"
    assert out["last"]["offer"] is None and out["last"]["ask"] is None


# --------------------------------------------------------------------------- #
# The rack, against the agent
# --------------------------------------------------------------------------- #


def test_a_channel_not_yet_playing_is_said_as_removed_from_the_file(browser, files_served):
    """Re-review of PR #238: a channel added to the file and not yet played
    is taken out of the file alone (`how: "file"`), which is said as that,
    never as a restart."""
    page = rack(browser, files_served)
    p = page.page
    status = p.evaluate("""async () => (await fetch('/rigs/electric_board/channels/add', {method: 'POST',
      headers: {'content-type': 'application/json'},
      body: JSON.stringify({name: 'keys', input: 'keys-in', width: 'mono'})})).status""")
    assert status == 200
    assert channels(files_served) == ["board", "vocal", "keys"]
    p.reload()  # the rig's file read again, as after the page's own Add channel
    p.wait_for_selector(".unit")
    unlock(p)
    ask(p, "keys")
    bar(p).get_by_role("button", name="Yes").click()
    done = bar(p).locator(".remove-done")
    expect(done).to_contain_text("Removed keys")
    expect(done).to_have_attribute("title", re.compile("^Removed from file\\. Wrote config/rigs/electric_board\\.yaml"))
    assert channels(files_served) == ["board", "vocal"]
    assert files_served.lifecycle.calls == [], "nothing switched or restarted"
    assert page.errors == []
    page.close()
