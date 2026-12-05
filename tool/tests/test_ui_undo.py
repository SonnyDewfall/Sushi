"""The one Undo (#209), in Chromium against the real agent over the fake.

`Served(save=True, pedals=True)`: `UiRig` for Sushi, `UiSave`'s checkout for
the rig files, the bin and the saves, its machine file with the FBV. Each
test makes a change through the page and takes it back with the one Undo
button, then reads what was put back where it lives (Sushi's value, the
rig file's bytes, config/rigs/), not the page's words alone.

Also the confirms (#209): no confirm stands over what Undo takes back
(Delete, Remove, a revert, a pedal's assignment), and those still asked
(Stop, a restart, the amp's model) are one or two words with Yes and No.

NOT shown: any of it against a live Sushi.
"""

from __future__ import annotations

import re
import time

import pytest

pytest.importorskip("aiohttp")

from test_ui import Page, blank, browser, expect, rigjs  # noqa: E402,F401
from test_ui_tabs import unit  # noqa: E402
from ui_fake import RIG_FILE, Served  # noqa: E402

from sushi_rig import agent_client  # noqa: E402


@pytest.fixture
def served():
    with Served(save=True, pedals=True) as s:
        (s.save.root / "config" / "rigs" / "clean.yaml").write_text(RIG_FILE)
        yield s


def until(check, timeout=8.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if check():
            return
        time.sleep(0.05)
    assert check()


def open_page(browser, served, screen="#rack", locked=False, width=1280, height=900):
    page = Page(browser, served.url + "/" + screen, width=width, height=height)
    p = page.page
    p.evaluate(f"localStorage.setItem('sushi-rig.locked', '{'on' if locked else 'off'}')")
    p.reload()
    p.wait_for_selector(".card" if screen == "#stage" else ".unit")
    return page


def bar(p):
    """The activity zone (#245): what Undo said, and what it and the rest ask."""
    return p.locator(".activity")


def undo_button(p):
    return p.locator("button.undo")


def press_undo(p, label):
    button = undo_button(p)
    expect(button).to_have_attribute("title", f"Undo {label}")
    button.click()
    expect(bar(p).locator(".undo-said strong")).to_have_text(f"Undone: {label}")


def rig_file(served, name="electric_board"):
    return served.save.root / "config" / "rigs" / f"{name}.yaml"


def test_the_button_undoes_a_knob(browser, served):
    page = open_page(browser, served)
    p = page.page
    expect(undo_button(p)).to_be_disabled()
    expect(undo_button(p)).to_have_attribute("title", "Nothing to undo")
    before = served.rig.info["delay"]["Feedback"]["value"]
    field = p.get_by_role("textbox", name="delay Feedback value", exact=True)
    field.fill("0.9")
    p.keyboard.press("Enter")
    until(lambda: abs(served.rig.info["delay"]["Feedback"]["value"] - 0.9) < 1e-6)
    press_undo(p, "delay Feedback")
    until(lambda: abs(served.rig.info["delay"]["Feedback"]["value"] - before) < 1e-6)
    expect(undo_button(p)).to_be_disabled()
    page.close()


def test_the_button_undoes_a_plugin_removal_and_remove_takes_no_confirm(browser, served):
    page = open_page(browser, served)
    p = page.page
    unit(p, "delay").get_by_role("button", name="delay", exact=True).click()
    unit(p, "delay").get_by_role("button", name="Remove delay", exact=True).click()
    until(lambda: "delay" not in served.rig.chains["board"])
    assert p.locator(".confirm").count() == 0
    press_undo(p, "remove delay")
    until(lambda: "delay" in served.rig.chains["board"])
    page.close()


def test_the_button_undoes_a_rig_delete_and_delete_takes_no_confirm(browser, served):
    page = open_page(browser, served)
    p = page.page
    clean = rig_file(served, "clean")
    p.locator('.rig-row[data-rig="clean"] .rig-del').click()
    until(lambda: not clean.exists())
    assert p.locator(".confirm").count() == 0, "a delete Undo takes back asks nothing"
    expect(p.locator('.rig-row[data-rig="clean"]')).to_have_count(0)
    press_undo(p, "delete clean")
    until(clean.exists)
    assert clean.read_text() == RIG_FILE
    expect(p.locator('.rig-row[data-rig="clean"]')).to_have_count(1)
    page.close()


def test_the_button_undoes_a_save_over_the_file(browser, served):
    page = open_page(browser, served)
    p = page.page
    path = rig_file(served)
    original = path.read_bytes()
    field = p.get_by_role("textbox", name="delay Feedback value", exact=True)
    field.fill("0.9")
    p.keyboard.press("Enter")
    until(lambda: abs(served.rig.info["delay"]["Feedback"]["value"] - 0.9) < 1e-6)
    p.locator("button.save-main").click()
    until(lambda: path.read_bytes() != original)
    press_undo(p, "save electric_board")
    until(lambda: path.read_bytes() == original)
    # The knob is next: the save is taken back, the knob is not.
    expect(undo_button(p)).to_have_attribute("title", "Undo delay Feedback")
    page.close()


def test_the_history_survives_a_reload(browser, served):
    page = open_page(browser, served)
    p = page.page
    p.locator('.rig-row[data-rig="clean"] .rig-del').click()
    until(lambda: not rig_file(served, "clean").exists())
    p.reload()
    p.wait_for_selector(".unit")
    press_undo(p, "delete clean")
    until(rig_file(served, "clean").exists)
    page.close()


def test_locked_the_button_holds_what_the_lock_holds_and_lets_the_rest_through(browser, served):
    """The lock holds a pedal's assignment, and lets a knob and a delete
    (which is not behind the lock on the rack) be undone, as they were done."""
    page = open_page(browser, served, locked=True)
    p = page.page
    # A delete made elsewhere (another page, curl): not behind the lock, so neither is its undo.
    assert p.evaluate("async () => (await fetch('/rigs/clean/delete', {method: 'POST'})).status") == 200
    expect(undo_button(p)).to_have_attribute("title", "Undo delete clean")
    # A pedal assigned elsewhere: locked, it is not undone here.
    assert p.evaluate("""async () => (await fetch('/rig/midi/assign', {method: 'POST',
        headers: {'content-type': 'application/json'},
        body: JSON.stringify({control: 'a', bypass: 'board/delay'})})).status""") == 200
    expect(undo_button(p)).to_be_disabled()
    expect(undo_button(p)).to_have_attribute("title", "Locked: pedal a")
    page.close()
    # The same page unlocked undoes it, then the delete.
    page = open_page(browser, served, locked=False)
    p = page.page
    press_undo(p, "pedal a")
    press_undo(p, "delete clean")
    until(rig_file(served, "clean").exists)
    page.close()


def test_locked_a_knob_is_undone(browser, served):
    page = open_page(browser, served, locked=True)
    p = page.page
    field = p.get_by_role("textbox", name="delay Feedback value", exact=True)
    field.fill("0.9")
    p.keyboard.press("Enter")
    until(lambda: abs(served.rig.info["delay"]["Feedback"]["value"] - 0.9) < 1e-6)
    press_undo(p, "delay Feedback")
    page.close()


def test_locked_a_structural_live_edit_is_held_too(browser, served):
    page = open_page(browser, served, locked=True)
    p = page.page
    assert p.evaluate("""async () => (await fetch('/live/remove', {method: 'POST',
        headers: {'content-type': 'application/json'}, body: JSON.stringify({processor: 'delay'})})).status""") == 200
    expect(undo_button(p)).to_be_disabled()
    expect(undo_button(p)).to_have_attribute("title", "Locked: remove delay")
    page.close()


def test_on_the_stage_the_button_is_there_and_for_live_edits(browser, served):
    page = open_page(browser, served, screen="#stage", width=390, height=844)
    p = page.page
    expect(undo_button(p)).to_be_visible()
    assert p.evaluate("async () => (await fetch('/rigs/clean/delete', {method: 'POST'})).status") == 200
    expect(undo_button(p)).to_be_disabled()
    expect(undo_button(p)).to_have_attribute("title", "Undo delete clean on the rack")
    p.locator('.card[data-unit="delay"] button.bypass').click()
    until(lambda: served.rig.bypassed["delay"] is True)
    press_undo(p, "bypass delay")
    until(lambda: served.rig.bypassed["delay"] is False)
    page.close()


def held_reads(p):
    """GET /undo held while `holding` is not empty (in `held`); the POSTs
    to /undo sent, in `sent`."""
    held, holding, sent = [], [True], []
    p.route("**/undo", lambda route: held.append(route) if holding and route.request.method == "GET"
            else route.fallback())
    p.on("request", lambda r: sent.append(r.post_data_json)
         if r.method == "POST" and r.url.endswith("/undo") else None)
    return held, holding, sent


def let_go(p, held, holding):
    holding.clear()
    for route in held:
        route.fallback()


def pumped(p, check, timeout=8.0):
    """`until`, letting Playwright run the route handlers between checks."""
    end = time.monotonic() + timeout
    while not check():
        assert time.monotonic() < end, "not within the time"
        p.wait_for_timeout(50)


def test_on_the_stage_a_press_before_the_page_reads_its_change_waits_and_takes_it_back(browser, served):
    """The stage's Undo, pressed after its own bypass landed but before the
    page read /undo again (those reads held): nothing is sent until one
    answers, then the bypass's own step."""
    agent_client.ask(served.url, "POST", "/live/bypass", {"processor": "overdrive", "bypassed": True})
    page = open_page(browser, served, screen="#stage", width=390, height=844)
    p = page.page
    expect(undo_button(p)).to_have_attribute("title", "Undo bypass overdrive")
    held, holding, sent = held_reads(p)
    p.locator('.card[data-unit="delay"] button.bypass').click()
    until(lambda: served.rig.bypassed["delay"] is True)
    newest = agent_client.ask(served.url, "GET", "/undo")[1]["next"]["seq"]
    undo_button(p).click()
    expect(undo_button(p)).to_have_attribute("title", "Undoing…")
    p.wait_for_timeout(1000)
    assert sent == []
    let_go(p, held, holding)
    pumped(p, lambda: served.rig.bypassed["delay"] is False)
    assert sent == [{"restart": False, "seq": newest}]
    expect(bar(p).locator(".undo-said strong")).to_have_text("Undone: bypass delay")
    assert served.rig.bypassed["overdrive"] is True
    p.unroute_all(behavior="wait")
    page.close()


def test_on_the_stage_a_stale_press_that_finds_a_racks_step_says_so(browser, served):
    """The review of PR #312: held for a fresh read, a press whose newest
    step is one the stage's key would not send (another device's rig
    delete, the rack's to undo) was let go in silence. It says why on the
    line, as the key's own title does, and sends nothing."""
    agent_client.ask(served.url, "POST", "/live/bypass", {"processor": "overdrive", "bypassed": True})
    page = open_page(browser, served, screen="#stage", width=390, height=844)
    p = page.page
    expect(undo_button(p)).to_have_attribute("title", "Undo bypass overdrive")
    held, holding, sent = held_reads(p)
    p.locator('.card[data-unit="delay"] button.bypass').click()
    until(lambda: served.rig.bypassed["delay"] is True)
    assert agent_client.ask(served.url, "POST", "/rigs/clean/delete")[0] == 200
    undo_button(p).click()
    expect(undo_button(p)).to_have_attribute("title", "Undoing…")
    let_go(p, held, holding)
    expect(bar(p).locator(".undo-said strong")).to_have_text("Undo delete clean on the rack")
    expect(undo_button(p)).to_have_attribute("title", "Undo delete clean on the rack")
    p.wait_for_timeout(500)
    assert sent == []
    assert served.rig.bypassed["delay"] is True
    p.unroute_all(behavior="wait")
    page.close()


def test_what_cannot_be_undone_says_so_in_the_title_and_the_next_press_goes_on(browser, served):
    page = open_page(browser, served)
    p = page.page
    p.locator('.rig-row[data-rig="clean"] .rig-del').click()
    until(lambda: not rig_file(served, "clean").exists())
    rig_file(served, "clean").write_text("# made since\n")  # a file of that name is there again
    button = undo_button(p)
    expect(button).to_have_attribute("title", "Can't undo: a rig called clean is there again")
    button.click()
    # Which step, on the page: a phone shows no title (#235's review).
    expect(bar(p).locator(".undo-said strong")).to_have_text("Can't undo: delete clean")
    expect(bar(p).locator(".undo-said")).to_have_attribute("title", re.compile("a rig called clean is there again"))
    expect(button).to_have_attribute("title", "Nothing to undo")
    assert rig_file(served, "clean").read_text() == "# made since\n"
    page.close()


def test_stop_asks_one_word_with_yes_and_no(browser, served):
    page = open_page(browser, served)
    p = page.page
    p.get_by_role("button", name="Stop electric_board").click()
    confirm = bar(p).get_by_role("group", name="Stop?")
    expect(confirm).to_contain_text("Stop?")
    expect(confirm.get_by_role("button")).to_have_text(["Yes", "No"])
    confirm.get_by_role("button", name="No").click()
    expect(bar(p).get_by_role("group", name="Stop?")).to_have_count(0)
    assert all(c[0] != "down" for c in served.lifecycle.calls)
    page.close()


def test_the_old_undo_controls_are_gone(browser, served):
    page = open_page(browser, served)
    p = page.page
    p.locator('.rig-row[data-rig="clean"] .rig-del').click()
    until(lambda: not rig_file(served, "clean").exists())
    expect(p.locator("button.undo")).to_have_count(1)
    assert p.locator(".bin-offers, .undo-delete").count() == 0
    # The save column's place is the rig box since #257: no Undo there either.
    expect(p.locator(".rig-box .save")).to_have_count(1)
    assert p.locator(".rig-box button", has_text=re.compile("^Undo")).count() == 0, \
        "the save column has no Undo of its own"
    page.close()


def test_a_pedal_moved_off_what_it_did_asks_nothing_and_undo_puts_it_back(browser, served):
    import yaml

    from test_ui_midi_assign import open_panel, summary

    def midi():
        return yaml.safe_load(rig_file(served).read_text()).get("midi")

    page = open_page(browser, served)
    p = page.page
    p.wait_for_selector(".pedal-badge")
    open_panel(p, "overdrive").get_by_label("overdrive on/off").select_option("a")
    expect(summary(p, "a")).to_have_text("board/overdrive on/off")
    open_panel(p, "vocal").get_by_label("vocal on/off").select_option("a")
    # Moved at once: no "Move A" or "Keep it" to answer.
    expect(summary(p, "a")).to_have_text("vocal on/off")
    assert p.locator(".pedal-panel .confirm").count() == 0
    assert midi()["controls"] == [{"control": "a", "mute": "vocal"}]
    press_undo(p, "pedal a")
    until(lambda: midi()["controls"] == [{"control": "a", "bypass": "board/overdrive"}])
    expect(summary(p, "a")).to_have_text("board/overdrive on/off")
    page.close()


def test_a_revert_is_one_tap_and_undo_puts_the_file_back(browser, served):
    page = open_page(browser, served)
    p = page.page
    path = rig_file(served)
    field = p.get_by_role("textbox", name="delay Feedback value", exact=True)
    field.fill("0.9")
    p.keyboard.press("Enter")
    until(lambda: abs(served.rig.info["delay"]["Feedback"]["value"] - 0.9) < 1e-6)
    p.locator("button.save-main").click()
    expect(undo_button(p)).to_have_attribute("title", "Undo save electric_board")
    saved = path.read_bytes()
    p.locator("button.revert-open").click()
    p.locator("button.revert-point", has_text="Commit").first.click()
    until(lambda: path.read_bytes() != saved)
    assert p.locator(".confirm").count() == 0, "a revert Undo takes back asks nothing"
    press_undo(p, "revert electric_board")
    until(lambda: path.read_bytes() == saved)
    page.close()


def test_a_restart_asks_one_word_with_yes_and_no(browser, served):
    page = open_page(browser, served)
    p = page.page
    p.get_by_role("button", name="Change vocal's input").click()
    p.get_by_label("vocal input").select_option("keys-in")
    p.get_by_role("button", name="Apply").click()
    bar(p).locator(".rigfile-result").get_by_role("button", name="Reload").click()
    confirm = bar(p).get_by_role("group", name="Restart?")
    expect(confirm.get_by_role("button")).to_have_text(["Yes", "No"])
    calls = len(served.lifecycle.calls)
    confirm.get_by_role("button", name="Yes").click()
    until(lambda: any(c[0] == "switch" for c in served.lifecycle.calls[calls:]))
    page.close()


def test_a_refusal_is_cut_to_what_is_wrong_in_a_few_words(blank):
    cut = rigjs(blank, """
      return [
        R.shortSaid("a rig called hall already exists (config/rigs/hall.yaml)"),
        R.shortSaid("nothing was written: duplicate name 'overdrive' in track guitar; rename one"),
        R.shortSaid("Sushi would not set Feedback (test)"),
        R.shortSaid("the rig is using 86% of its 21.333 ms block, over the 80% a live add may start from"),
        R.shortSaid("nothing was written"),
        R.shortSaid(""),
        R.shortSaid(null),
        // The heading it is shown under, when the words begin with it, is passed over.
        R.shortSaid("Not switched to x: 1 plugin it loads is missing. Nothing was changed", 40, "Not switched to x"),
        R.shortSaid("error: x was not started: 1 plugin missing"),
        R.shortSaid("Not switched to x", 40, "Not switched to x"),
      ];""")
    assert cut == ["a rig called hall already exists", "duplicate name 'overdrive' in track…",
                   "Sushi would not set Feedback", "the rig is using 86% of its 21.333 ms…",
                   "nothing was written", "", "", "1 plugin it loads is missing", "x was not started",
                   "Not switched to x"]


# ------------------------------------------------------------- PR #235's review

def test_the_button_holds_a_switch_back_locked_and_says_which_step_and_why(blank):
    out = rigjs(blank, """
      const next = (extra) => ({ok: true, body: {next: {seq: 7, kind: 'file', label: 'x', can: true, ...extra}}});
      return {
        load: R.undoButton(next({act: 'load', label: 'load crunch'}), {locked: true}),
        revert: R.undoButton(next({act: 'revert', label: 'revert board'}), {locked: true}),
        save: R.undoButton(next({act: 'save', label: 'save board'}), {locked: true}),
        setlists: ['setlist_new', 'setlist_songs', 'setlist_rename', 'setlist_delete'].map((act) =>
          [R.undoButton(next({kind: 'setlist', act, label: act}), {locked: true}),
           R.undoButton(next({kind: 'setlist', act, label: act}), {locked: false})]),
        call: R.undoCall({seq: 7}), again: R.undoCall({seq: 7}, {discard: true, restart: true}), none: R.undoCall(null),
        cant: R.undoOutcome({ok: false, status: 409, code: 'cant_undo', reason: "can't undo bypass delay: moved",
                             body: {skipped: {label: 'bypass delay'}}}),
        sushi: R.undoOutcome({ok: false, status: 502, reason: 'Sushi did not answer in 2 s'}),
        late: R.undoOutcome({ok: false, status: 504, reason: 'timed out'}),
        gone: R.undoOutcome({ok: false, status: 0, reason: 'the agent did not answer (x)'}),
        held: R.undoOutcome({ok: false, status: 409, code: 'unsaved', reason: 'board is running with 1 change'}),
        panel: R.undoOutcome({ok: false, status: 409, code: 'panel', reason: 'board was started with the panel'}),
        restarts: R.undoOutcome({ok: false, status: 409, code: 'restarts', reason: 'switching board back restarts'}),
        changed: R.undoOutcome({ok: false, status: 409, code: 'changed', reason: 'the step shown is no longer'}),
        other: R.undoOutcome({ok: false, status: 400, reason: 'the body of an undo is {}'}),
      };""")
    assert out["load"] == {"disabled": True, "title": "Locked: load crunch", "cant": False}
    assert out["revert"] == {"disabled": True, "title": "Locked: revert board", "cant": False}
    assert out["save"]["disabled"] is False, "a save is not behind the lock, nor its Undo"
    # #224: a setlist's edits are behind the lock, and so is their Undo.
    for (locked, unlocked), act in zip(out["setlists"], ["setlist_new", "setlist_songs", "setlist_rename",
                                                          "setlist_delete"]):
        assert locked == {"disabled": True, "title": f"Locked: {act}", "cant": False}
        assert unlocked == {"disabled": False, "title": f"Undo {act}", "cant": False}
    assert out["call"] == {"path": "/undo", "json": {"restart": False, "seq": 7}}
    assert out["again"] == {"path": "/undo", "json": {"restart": True, "seq": 7, "discard": True}}
    assert out["none"] == {"path": "/undo", "json": {"restart": False}}
    assert out["cant"]["text"] == "Can't undo: bypass delay" and "moved" in out["cant"]["title"]
    assert out["sushi"]["text"] == "Sushi not answering" and out["sushi"]["title"] == "Sushi did not answer in 2 s"
    assert out["late"]["text"] == "Timed out" and out["gone"]["text"] == "Agent not answering"
    assert (out["held"]["ask"], out["held"]["text"]) == ("drop", "Drop changes?")
    assert (out["panel"]["ask"], out["panel"]["text"]) == ("drop", "Drop changes?"), \
        "a run started with the retired panel is switched back with discard, which restarts it without"
    assert (out["restarts"]["ask"], out["restarts"]["text"]) == ("restart", "Restart?")
    assert out["changed"]["text"] == "Changed: press again" and out["changed"]["ask"] is None
    assert out["other"]["text"] == "Not undone: the body of an undo is {}"


def test_an_undo_that_would_drop_unsaved_work_asks_drop_changes_first(browser, served):
    """A revert, then a bypass that cannot be undone (moved elsewhere) and
    still plays: the revert's Undo would drop it, so the page asks, and only
    Yes puts the file back."""
    path = rig_file(served)
    page = open_page(browser, served)
    p = page.page
    field = p.get_by_role("textbox", name="delay Feedback value", exact=True)
    field.fill("0.9")
    p.keyboard.press("Enter")
    until(lambda: abs(served.rig.info["delay"]["Feedback"]["value"] - 0.9) < 1e-6)
    p.locator("button.save-main").click()
    expect(undo_button(p)).to_have_attribute("title", "Undo save electric_board")
    saved = path.read_bytes()
    p.locator("button.revert-open").click()
    p.locator("button.revert-point", has_text="Commit").first.click()
    until(lambda: path.read_bytes() != saved)
    reverted = path.read_bytes()
    # The revert's answer is in, so the agent is no longer busy with it.
    expect(undo_button(p)).to_have_attribute("title", "Undo revert electric_board")
    assert p.evaluate("""async () => (await fetch('/live/bypass', {method: 'POST',
        headers: {'content-type': 'application/json'},
        body: JSON.stringify({processor: 'delay', bypassed: true})})).status""") == 200
    served.rig.bypassed["delay"] = False  # moved since from elsewhere: not undoable
    expect(undo_button(p)).to_have_attribute("title", "Undo bypass delay")
    undo_button(p).click()
    expect(bar(p).locator(".undo-said strong")).to_have_text("Can't undo: bypass delay")
    served.rig.bypassed["delay"] = True  # and it plays, unsaved
    expect(undo_button(p)).to_have_attribute("title", "Undo revert electric_board")
    undo_button(p).click()
    ask = bar(p).get_by_role("group", name="Drop changes?")
    expect(ask.get_by_role("button")).to_have_text(["Yes", "No"])
    assert path.read_bytes() == reverted, "nothing put back while it is asked"
    ask.get_by_role("button", name="Yes").click()
    expect(bar(p).locator(".undo-said strong")).to_have_text("Undone: revert electric_board")
    until(lambda: path.read_bytes() == saved)
    page.close()


def test_a_revert_point_that_would_restart_sushi_asks_restart_first(browser, served):
    """A revert is one tap, unless it would restart Sushi, which cuts the
    sound: then "Restart?", and only Yes writes the file."""
    path = rig_file(served)
    page = open_page(browser, served)
    p = page.page
    assert p.evaluate("""async () => (await fetch('/rigs/electric_board/channels/add', {method: 'POST',
        headers: {'content-type': 'application/json'},
        body: JSON.stringify({name: 'keys', input: 'keys-in', width: 'mono'})})).status""") == 200
    assert p.evaluate("async () => (await fetch('/rig/restart', {method: 'POST'})).status") == 200
    with_keys = path.read_bytes()
    p.locator("button.revert-open").click()
    p.locator("button.revert-point", has_text="Commit").first.click()
    ask = bar(p).get_by_role("group", name="Restart?")
    expect(ask.get_by_role("button")).to_have_text(["Yes", "No"])
    assert path.read_bytes() == with_keys, "nothing written while it is asked"
    ask.get_by_role("button", name="Yes").click()
    until(lambda: path.read_bytes() != with_keys)
    expect(bar(p).get_by_role("group", name="Restart?")).to_have_count(0)
    page.close()
