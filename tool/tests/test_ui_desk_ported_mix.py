"""Old tests of a channel's actions, its reload and the master, from
test_ui_channel_remove.py, test_ui_channel_load.py, test_ui_reload.py and
test_ui_limiter.py, ported to the desk at the switch (the UI plan of 2 Dec
2026, its pull request 14): a channel's Load, With amp, Remove, Left and
Reload in its panel, opened from its strip's More; what they say on the
message line; the one Undo, held in Play as the lock held it.

Each keeps the old test's name. Where the old page asked in the activity
zone with Yes and No, the desk asks on the key pressed (the owner's one
rule, PLAN.md steps 9 to 11): a first press arms it, the second answers.
tool/tests/REPLACED-TESTS.md lists each test beside the one it came from.

Chromium against a real agent over the stand-in rig (`ui_fake`); not the
real rig or Sushi.
"""

from __future__ import annotations

import re

import pytest
import yaml

pytest.importorskip("aiohttp")

from test_ui import browser, expect  # noqa: E402,F401
from test_ui_channel_load import AMPED, SPARE  # noqa: E402
from test_ui_desk import until  # noqa: E402
from test_ui_desk_left import settled  # noqa: E402
from test_ui_desk_mix import chan_key, closed, line, mix_page, opened, panel, strip  # noqa: E402
from test_ui_desk_rest import rkey, rwell  # noqa: E402
from ui_fake import RIG_FILE, Served  # noqa: E402

from sushi_rig import agent_client  # noqa: E402

HELD = re.compile(r"\bheld\b")
ARMED = re.compile(r"\barmed\b")
SLOW = 12000  # GET /rig/reload is read every 3 s


@pytest.fixture
def files_served():
    """As test_ui_channel_load.py's: spare, one channel (lead), beside electric_board."""
    with Served(save=True) as served:
        (served.save.root / "config" / "rigs" / "spare.yaml").write_text(SPARE)
        yield served


def path_of(served):
    return served.save.root / "config" / "rigs" / "electric_board.yaml"


def channels(served):
    return [c["name"] for c in yaml.safe_load(path_of(served).read_text())["channels"]]


def rig(served):
    return yaml.safe_load(path_of(served).read_text())


def msg(p):
    return p.locator(".desk-msg")


def undo(p):
    return p.locator(".desk-undo")


def to_play(p):
    p.locator(".desk-play").click()
    expect(p.locator(".desk-play")).to_have_class(re.compile(r"\blit\b"))


def to_edit(p):
    p.locator(".desk-edit").click()
    p.locator(".desk-edit").click()
    expect(p.locator(".desk-edit")).to_have_class(re.compile(r"\blit\b"))


def remove(p, channel):
    """The channel's Remove pressed twice: asked on its key, then answered."""
    opened(p, channel)
    key = chan_key(p, "remove")
    key.click()
    expect(key).to_have_text("Sure?")
    key.click()


def picker(p, channel):
    return p.get_by_label(f"Channel to load onto {channel}")


def load(p, channel, label):
    """`label` (rig / channel) chosen in the channel's panel and Load pressed."""
    opened(p, channel)
    picker(p, channel).select_option(label=label)
    chan_key(p, "load").click()


def messages(p):
    """The Messages list, opened from the message line."""
    msg(p).click()
    expect(panel(p)).to_have_attribute("aria-label", "Messages")


def busy(key, title):
    """A key that waits for another's answer: off, saying for what."""
    expect(key).to_have_attribute("aria-disabled", "true")
    expect(key).to_have_attribute("title", re.compile(re.escape(title)))


def unsaved(served):
    status, body = agent_client.ask(served.url, "POST", "/live/parameter",
                                    {"processor": "vocal_send", "parameter": "gain", "value": 0.7})
    assert status == 200, body


# --------------------------------------------------------------------------- #
# From test_ui_channel_remove.py
# --------------------------------------------------------------------------- #

def test_a_removal_is_taken_back_by_the_one_undo_held_while_locked(browser, files_served):
    """#209: the one Undo puts the file back as it was; Play holds it, as it
    holds the removal. Putting a channel back is a restart, asked on Undo's
    own key."""
    before = path_of(files_served).read_bytes()
    page = mix_page(browser, files_served)
    p = page.page
    remove(p, "vocal")
    expect(line(p)).to_have_text("Removed vocal")
    expect(undo(p)).to_have_attribute("title", "Undo remove channel vocal")
    to_play(p)
    expect(undo(p)).to_have_class(HELD)
    expect(undo(p)).to_have_attribute("aria-disabled", "true")
    expect(undo(p)).to_have_attribute("title", re.compile(r"^remove channel vocal: held in Play"))
    to_edit(p)
    undo(p).click()
    expect(undo(p)).to_have_text("Undo?")
    expect(undo(p)).to_have_class(ARMED)
    expect(line(p)).to_have_text("Undo again restarts the rig")
    assert path_of(files_served).read_bytes() != before, "nothing written while it is asked"
    undo(p).click()
    expect(line(p)).to_have_text("Undone: remove channel vocal")
    until(lambda: path_of(files_served).read_bytes() == before)
    page.close()


def test_a_removal_written_and_not_switched_is_said_under_the_strips(browser, files_served):
    """Review of PR #238: the file is written and the rig could not be made
    to play it (`not_switched`, `written: true`). The panel is gone with the
    channel, so what was said is on the message line: "Not switched", the
    reason and the pedals' note in its title."""
    files_served.lifecycle.refuse_switch = ("Sushi went away mid-switch", "failed")
    page = mix_page(browser, files_served)
    p = page.page
    remove(p, "vocal")
    # The line moves on to the agent's own last error (the failed switch);
    # the removal's answer is in Messages, whole.
    expect(line(p)).not_to_have_text(re.compile(r"Sure\?|^$"))
    messages(p)
    row = p.locator("#desk-panel .desk-msg-row.standing").filter(has=p.get_by_text("Not switched", exact=True))
    expect(row).to_have_count(1)
    expect(row).to_have_class(re.compile(r"\bbad\b"))
    expect(row).to_contain_text("Sushi went away mid-switch")
    expect(row).to_contain_text("pedals' bindings follow the rig")
    assert channels(files_served) == ["board"], "written"
    assert "vocal" in files_served.rig.chains, "and not played"
    page.close()


def test_what_a_removal_said_is_shown_under_its_own_rig_only(browser, files_served):
    (files_served.save.root / "config" / "rigs" / "clean.yaml").write_text(RIG_FILE)
    page = mix_page(browser, files_served)
    p = page.page
    remove(p, "vocal")
    expect(line(p)).to_have_text("Removed vocal")
    status, body = agent_client.ask(files_served.url, "POST", "/rig/switch", {"config_name": "clean"})
    assert status == 200, body
    expect(p.locator(".desk-rig-name")).to_have_text("clean")
    expect(line(p)).not_to_have_text("Removed vocal")
    # Back to electric_board: the notice was for the run before, and stays gone.
    status, body = agent_client.ask(files_served.url, "POST", "/rig/switch", {"config_name": "electric_board"})
    assert status == 200, body
    expect(strip(p, "vocal")).to_have_count(0)
    expect(strip(p, "board")).to_have_count(1)
    expect(line(p)).not_to_have_text("Removed vocal")
    page.close()


def test_a_load_and_a_removal_wait_for_each_other(browser, files_served):
    """Review of PR #238: while a removal waits, no load starts, and while a
    load waits, no removal does."""
    (files_served.save.root / "config" / "rigs" / "clean.yaml").write_text(RIG_FILE)
    page = mix_page(browser, files_served)
    p = page.page
    held = []
    # A load waiting: no removal starts.
    p.route("**/rig/channels/*/load", lambda route: held.append(route))
    load(p, "board", "clean / vocal")
    busy(chan_key(p, "load"), "Loading onto board…")
    until(lambda: settled(p) or held)
    opened(p, "vocal")
    busy(chan_key(p, "remove"), "Loading onto board…")
    held.pop().continue_()
    p.unroute("**/rig/channels/*/load")
    expect(line(p)).to_have_text("Loaded clean / vocal onto board")
    expect(chan_key(p, "remove")).not_to_have_attribute("aria-disabled", "true")
    # A removal waiting: no load starts.
    p.route("**/rig/channels/*/remove", lambda route: held.append(route))
    remove_key = chan_key(p, "remove")
    remove_key.click()
    expect(remove_key).to_have_text("Sure?")
    remove_key.click()
    busy(chan_key(p, "remove"), "Removing vocal…")
    until(lambda: settled(p) or held)
    opened(p, "board")
    picker(p, "board").select_option(label="clean / vocal")
    busy(chan_key(p, "load"), "Removing vocal…")
    busy(chan_key(p, "remove"), "Removing vocal…")
    held.pop().continue_()
    p.unroute("**/rig/channels/*/remove")
    expect(line(p)).to_have_text("Removed vocal")
    page.close()


# --------------------------------------------------------------------------- #
# From test_ui_channel_load.py
# --------------------------------------------------------------------------- #

def test_the_picker_lists_every_rigs_channels_as_rig_slash_channel(browser, files_served):
    page = mix_page(browser, files_served)
    p = page.page
    opened(p, "board")
    choices = picker(p, "board")
    expect(choices.locator("option")).to_have_text(["Choose…", "electric_board / vocal", "spare / lead"])
    expect(choices.locator("optgroup")).to_have_count(2)
    assert choices.locator("optgroup").evaluate_all("(gs) => gs.map((g) => g.label)") == ["electric_board", "spare"]
    expect(chan_key(p, "load")).to_have_attribute("aria-disabled", "true")
    page.close()


def test_a_load_with_unsaved_work_offers_to_drop_it(browser, files_served):
    page = mix_page(browser, files_served)
    p = page.page
    unsaved(files_served)
    load(p, "vocal", "spare / lead")
    key = chan_key(p, "load")
    expect(key).to_have_text("Drop?")
    expect(key).to_have_class(ARMED)
    expect(line(p)).to_have_text("Unsaved changes: press Load again to drop them and load spare / lead")
    key.click()
    expect(line(p)).to_have_text("Loaded spare / lead onto vocal")
    # What the agent said of the refusal, whole, in Messages.
    messages(p)
    row = p.locator("#desk-panel .desk-msg-row", has_text="Not loaded: spare / lead onto vocal")
    expect(row).to_contain_text("electric_board is running with 1 change")
    expect(row).to_contain_text("not saved")
    page.close()


def test_a_loads_answer_stays_with_its_channel_and_its_second_tap_goes_there(browser, files_served):
    """Review of PR #234: a load onto one channel, waiting, leaves the other
    channels' Load waiting; its refusal arms its own channel's key only, and
    the second press loads onto that channel, naming the rig the page drew
    (`rig`)."""
    page = mix_page(browser, files_served)
    p = page.page
    unsaved(files_served)
    held, sent = [], []

    def hold(route):
        sent.append((route.request.url, route.request.post_data_json))
        held.append(route)

    p.route("**/rig/channels/*/load", hold)
    load(p, "vocal", "spare / lead")
    busy(chan_key(p, "load"), "Loading onto vocal…")
    until(lambda: settled(p) or held)
    assert sent == [(sent[0][0], {"from": {"rig": "spare", "channel": "lead"}, "rig": "electric_board"})]
    assert sent[0][0].endswith("/rig/channels/vocal/load")
    opened(p, "board")
    picker(p, "board").select_option(label="spare / lead")
    busy(chan_key(p, "load"), "Loading onto vocal…")
    held.pop().continue_()
    # Answered with the board's panel open: the refusal is the vocal's, said
    # on the line as the vocal's, and arms nothing of the board's.
    expect(line(p)).to_have_text("Not loaded: spare / lead onto vocal")
    expect(chan_key(p, "load")).not_to_have_attribute("aria-disabled", "true")
    expect(chan_key(p, "load")).not_to_have_class(ARMED)
    # Back to the vocal: a load there again is the vocal's, its second
    # press the vocal's too.
    p.unroute("**/rig/channels/*/load")
    p.route("**/rig/channels/*/load", lambda route: sent.append(
        (route.request.url, route.request.post_data_json)) or route.continue_())
    load(p, "vocal", "spare / lead")
    expect(chan_key(p, "load")).to_have_text("Drop?")
    chan_key(p, "load").click()
    expect(line(p)).to_have_text("Loaded spare / lead onto vocal")
    assert [url.rsplit("/", 2)[-2] for url, _ in sent] == ["vocal", "vocal", "vocal"]
    assert sent[-1][1] == {"from": {"rig": "spare", "channel": "lead"}, "discard": True, "rig": "electric_board"}
    assert [e["name"] for e in rig(files_served)["channels"][1]["chain"]] == ["vocal_drive", "vocal_echo"]
    page.close()


def test_a_waiting_loads_panel_stays_open_until_its_answer_is_seen(browser, files_served):
    """Re-review of PR #234: closing the panel of a load that waits left
    every Load off, and reopening it then wiped the answer, so a refusal's
    second press was never seen. While it waits every Load waits; the
    answer arms the key in the panel left open, its offer with it."""
    page = mix_page(browser, files_served)
    p = page.page
    unsaved(files_served)
    held = []
    p.route("**/rig/channels/*/load", lambda route: held.append(route))
    load(p, "vocal", "spare / lead")
    busy(chan_key(p, "load"), "Loading onto vocal…")
    until(lambda: settled(p) or held)
    held.pop().continue_()
    p.unroute("**/rig/channels/*/load")
    expect(panel(p)).to_be_visible()
    expect(p.locator(".desk-panel-name")).to_have_text("vocal")
    expect(chan_key(p, "load")).to_have_text("Drop?")
    expect(chan_key(p, "load")).not_to_have_attribute("aria-disabled", "true")
    chan_key(p, "load").click()
    expect(line(p)).to_have_text("Loaded spare / lead onto vocal")
    page.close()


def test_a_load_is_taken_back_by_the_one_undo_held_while_locked(browser, files_served):
    """#209: the one Undo puts the file back as it was before the load; Play
    holds it, as it holds the load (#235's review)."""
    before = path_of(files_served).read_bytes()
    page = mix_page(browser, files_served)
    p = page.page
    load(p, "vocal", "spare / lead")
    expect(line(p)).to_have_text("Loaded spare / lead onto vocal")
    assert path_of(files_served).read_bytes() != before
    expect(undo(p)).to_have_attribute("title", "Undo load spare / lead")
    to_play(p)
    expect(undo(p)).to_have_class(HELD)
    expect(undo(p)).to_have_attribute("title", re.compile(r"^load spare / lead: held in Play"))
    to_edit(p)
    undo(p).click()
    expect(line(p)).to_have_text("Undone: load spare / lead")
    until(lambda: path_of(files_served).read_bytes() == before)
    page.close()


def test_a_channel_is_loaded_with_its_rigs_amp_after_restart(browser, files_served):
    """From amped, whose file has an amp, onto electric_board, whose file has
    none: the panel offers With amp beside Load, which asks "Restart?" on
    its key and writes amped's `amp:` into the rig's file with the channel;
    from spare, which has none, it is off."""
    root = files_served.save.root
    (root / "config" / "rigs" / "amped.yaml").write_text(AMPED)
    (root / "amp" / "models").mkdir(parents=True)
    (root / "amp" / "models" / "Invented.nam").write_text("")
    files_served.lifecycle.how["electric_board"] = ("restart", [{"code": "amp", "detail": "the next rig has an amp"}])
    page = mix_page(browser, files_served)
    p = page.page
    opened(p, "board")
    picker(p, "board").select_option(label="spare / lead")
    expect(chan_key(p, "load")).not_to_have_attribute("aria-disabled", "true")
    expect(chan_key(p, "amp")).to_have_attribute("aria-disabled", "true")
    picker(p, "board").select_option(label="amped / lead")
    amp = chan_key(p, "amp")
    expect(amp).not_to_have_attribute("aria-disabled", "true")
    expect(amp).to_have_attribute("title", re.compile(r"^Load amped / lead onto board with amped's amp"))
    amp.click()
    expect(amp).to_have_text("Restart?")
    expect(amp).to_have_class(ARMED)
    expect(line(p)).to_have_text("electric_board gains amped's amp and restarts: press With amp again to load")
    settled(p)
    assert "amp" not in rig(files_served), "nothing until the second press"
    amp.click()
    expect(line(p)).to_have_text("Loaded amped / lead onto board with amp")
    written = rig(files_served)
    assert written["amp"] == yaml.safe_load(AMPED)["amp"]
    assert [e["name"] for e in written["channels"][0]["chain"]] == ["board_drive", "board_echo"]
    assert ["switch", "electric_board", {"amp_on": True}] in files_served.lifecycle.calls
    page.close()


# --------------------------------------------------------------------------- #
# From test_ui_reload.py
# --------------------------------------------------------------------------- #

def test_an_edits_reload_goes_once_the_file_is_what_plays_again(browser, files_served):
    """#256's review (finding 8): after another page's reload, or an Undo,
    the channel's Reload says there is nothing to reload; it never stands
    over a file that is what plays, nor says the file changed."""
    page = mix_page(browser, files_served)
    p = page.page
    opened(p, "vocal")
    chan_key(p, "left").click()
    expect(line(p)).to_have_text("Moved vocal up")
    expect(rwell(p)).not_to_have_text("No change", timeout=SLOW)
    expect(rkey(p)).not_to_have_attribute("aria-disabled", "true")
    # Another page reloads it (the fake's switch takes the file whole).
    status, body = agent_client.ask(files_served.url, "POST", "/rig/reload", {"restart": True})
    assert status == 200, body
    if not panel(p).is_visible():  # a run change closes the channel's panel
        opened(p, "vocal")
    expect(rwell(p)).to_have_text("No change", timeout=SLOW)
    expect(rkey(p)).to_have_attribute("aria-disabled", "true")
    # Its words stay where they are kept.
    messages(p)
    expect(p.locator("#desk-panel .desk-msg-row", has_text="Moved vocal up")).to_have_count(1)
    opened(p, "vocal")
    # Moved back, then undone: the file is what plays again, and nothing offers a reload.
    chan_key(p, "right").click()
    expect(line(p)).to_have_text("Moved vocal down")
    expect(rwell(p)).not_to_have_text("No change", timeout=SLOW)
    expect(undo(p)).to_have_attribute("title", "Undo move channel vocal")
    undo(p).click()
    expect(line(p)).to_have_text("Undone: move channel vocal")
    if not panel(p).is_visible():
        opened(p, "vocal")
    expect(rwell(p)).to_have_text("No change", timeout=SLOW)
    expect(rkey(p)).to_have_attribute("aria-disabled", "true")
    page.close()


# --------------------------------------------------------------------------- #
# From test_ui_limiter.py
# --------------------------------------------------------------------------- #

def test_the_master_tab_shows_the_limiter_and_the_master_fader_stops_at_unity(browser):
    from test_ui_limiter import MASTER_GAIN_MAX as MAX, level_to_gain

    with Served() as served:
        page = mix_page(browser, served, edit=False)
        p = page.page
        p.locator('.desk-tab[data-tab="master"]').click()
        lim = p.locator(".desk-limiter-unit")
        expect(lim.locator(".desk-pinned-line")).to_have_attribute(
            "title", re.compile(r"^Limiter: mda Limiter at −1\.0 dBFS"))
        expect(p.locator('.desk-unit[data-unit="master_limiter"]')).to_have_count(0)
        master = p.locator(".desk-master").get_by_role("group", name="Master volume")
        fader = master.get_by_role("slider", name="Master volume")
        expect(fader).to_have_attribute("max", "0")
        field = master.get_by_role("textbox", name="Master volume value")
        field.click()
        p.keyboard.type("+4")
        p.keyboard.press("Enter")
        # Typed over the top: held to it, and the agent sent unity, never more.
        until(lambda: abs(served.rig.info["master"]["gain"]["value"] - MAX) < 1e-6)
        expect(field).to_have_value("0.0 dB")
        field.fill("-6")
        p.keyboard.press("Enter")
        until(lambda: abs(served.rig.info["master"]["gain"]["value"] - level_to_gain(-6.0)) < 1e-6)
        fader.focus()
        p.keyboard.press("End")
        until(lambda: abs(served.rig.info["master"]["gain"]["value"] - MAX) < 1e-6)
        page.close()
