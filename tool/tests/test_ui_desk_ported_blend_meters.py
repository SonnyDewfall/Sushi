"""Old tests of a pedal blend between two channels (#222, #267), from
test_ui_pedal_blend.py, and of the take's meters, from
test_ui_broken_meters.py, ported to the desk at the switch (the UI plan of
2 Dec 2026, its pull request 14).

A blend is made in a channel's panel (its Pedal section's Blend row, the
old strip's), shows on both strips as the blend's cuffs, in the Pedals
list, and on the message line. The meters stand in the Record plate's
well. REPLACED-TESTS.md listed each test beside the one it came
from.

Chromium against the real agent over `ui_fake` (`Served(save=True,
pedals=True)` for the blend, `Served(record=True)` with takes that play on
for the meters); nothing here is a board, a real Sushi or a phone.
"""

from __future__ import annotations

import re

import pytest

pytest.importorskip("aiohttp")

from test_ui import Page, browser, expect  # noqa: E402,F401
from ui_fake import Playing  # noqa: E402
from test_ui_desk import LONG_ARM_MS, until  # noqa: E402
from test_ui_desk_mix import line, mix_page, opened, panel, strip  # noqa: E402
from test_ui_desk_ported import closed_panel, does, pedals_list  # noqa: E402
from test_ui_midi_assign import midi_of  # noqa: E402
from ui_fake import Served  # noqa: E402

from sushi_rig import agent_client  # noqa: E402


@pytest.fixture
def pedals_served():
    with Served(save=True, pedals=True) as s:
        yield s


def msg(p):
    return p.locator(".desk-msg")


def blend(p, channel):
    """The channel's panel opened: its Blend row."""
    opened(p, channel)
    group = panel(p).get_by_role("group", name=f"Blend for {channel}")
    expect(group).to_be_visible()
    return group


def driven(p, channel, control):
    """`channel`'s strip carries the blend's cuffs, driven by `control` (the
    old strip's badge and its "driven by pedal")."""
    expect(strip(p, channel).locator(".desk-fader-cuffs")).to_have_attribute(
        "title", re.compile(f"^Driven by {control}, a blend"))


def not_driven(p, channel):
    expect(strip(p, channel).get_by_role("slider", name=re.compile("fade"))).to_have_count(0)


def summary(p, control, text):
    """The Pedals list says `control` does `text`; the panel shut again."""
    pedals_list(p)
    expect(does(p, control)).to_have_text(text)
    closed_panel(p)


def undo_pressed(p, label):
    expect(p.locator(".desk-undo")).to_have_attribute("title", f"Undo {label}")
    p.locator(".desk-undo").click()
    expect(line(p)).to_have_text(f"Undone: {label}")


# --------------------------------------------------------------------------- #
# From test_ui_pedal_blend.py
# --------------------------------------------------------------------------- #

def test_a_blend_assigned_from_one_strip_shows_on_both(browser, pedals_served):
    s = pedals_served
    page = mix_page(browser, s)
    p = page.page
    row = blend(p, "board")
    expect(row).to_have_attribute("title", re.compile("^Blend board with another channel.*board alone at the heel"))
    expect(row.get_by_label("board blend with", exact=True)).to_have_value("vocal")
    expect(row.get_by_label("board blend", exact=True).locator("option")).to_have_text(["none", "pedal", "wah"])
    expect(row.get_by_role("button", name="Swap")).to_have_count(0)
    row.get_by_label("board blend", exact=True).select_option("pedal")
    expect(line(p)).to_have_text("Assigned pedal: blend board → vocal")
    assert midi_of(s) == {"controller": "fbv", "controls": [{"control": "pedal", "blend": ["board", "vocal"]}]}
    driven(p, "board", "pedal")
    driven(p, "vocal", "pedal")
    closed_panel(p)
    summary(p, "pedal", "blend board → vocal")
    # From the other side: the row filled in, vocal at the toe.
    row = blend(p, "vocal")
    expect(row.get_by_label("vocal blend", exact=True)).to_have_value("pedal")
    expect(row.get_by_label("vocal blend with", exact=True)).to_have_value("board")
    expect(row).to_have_attribute("title", re.compile(
        re.escape("pedal blends board and vocal: board alone at the heel, vocal alone at the toe.")))
    expect(row.get_by_role("button", name="Swap")).to_be_visible()
    page.close()


def test_swap_turns_the_blend_round_and_none_takes_it_off(browser, pedals_served):
    s = pedals_served
    page = mix_page(browser, s)
    p = page.page
    blend(p, "board").get_by_label("board blend", exact=True).select_option("pedal")
    expect(line(p)).to_have_text("Assigned pedal: blend board → vocal")
    closed_panel(p)
    summary(p, "pedal", "blend board → vocal")
    swap = blend(p, "vocal").get_by_role("button", name="Swap")
    expect(swap).to_have_attribute("title", "Swap heel and toe: vocal alone at the heel, board alone at the toe")
    swap.click()
    expect(line(p)).to_have_text("Assigned pedal: blend vocal → board")
    assert midi_of(s)["controls"] == [{"control": "pedal", "blend": ["vocal", "board"]}]
    expect(msg(p)).to_have_attribute("title", re.compile(re.escape("Heel and toe swapped: vocal alone at the heel")))
    driven(p, "board", "pedal")
    driven(p, "vocal", "pedal")
    closed_panel(p)
    summary(p, "pedal", "blend vocal → board")
    row = blend(p, "board")
    expect(row.get_by_label("board blend with", exact=True)).to_have_value("vocal")
    expect(row).to_have_attribute("title", re.compile(re.escape("vocal alone at the heel, board alone at the toe")))
    row.get_by_label("board blend", exact=True).select_option("")
    until(lambda: midi_of(s) is None)
    not_driven(p, "board")
    not_driven(p, "vocal")
    closed_panel(p)
    summary(p, "pedal", "nothing on this rig")
    page.close()


def test_a_second_driver_is_refused_by_the_agent_and_said_in_a_few_words(browser, pedals_served):
    """The pedal on vocal's volume, then a blend of board and vocal on wah:
    the compiler refuses two drivers of vocal's volume. The option said it
    ahead in its title; the refusal says it in a few words, the compiler's
    whole sentence in its title and in Messages, and nothing is written."""
    s = pedals_served
    assert agent_client.ask(s.url, "POST", "/rig/midi/assign", {"control": "pedal", "volume": "vocal"})[0] == 200
    before = midi_of(s)
    page = mix_page(browser, s)
    p = page.page
    row = blend(p, "board")
    other = row.get_by_label("board blend with", exact=True)
    expect(other.locator('option[value="vocal"]')).to_have_attribute("title", re.compile(r"^vocal \(has Volume\)"))
    expect(other.locator('option[value="vocal"]')).to_have_text("vocal")
    row.get_by_label("board blend", exact=True).select_option("wah")
    expect(line(p)).to_have_text("Not assigned: wah: blend board → vocal")
    expect(msg(p)).to_have_attribute("data-tone", "bad")
    expect(msg(p)).to_have_attribute("title", re.compile(re.escape("pedal and wah both drive vocal's volume")))
    assert midi_of(s) == before
    msg(p).click()
    expect(p.locator("#desk-panel .desk-msg-row.standing", has_text="Not assigned: wah")).to_contain_text("nothing was written")
    closed_panel(p)
    summary(p, "wah", "nothing on this rig")
    page.close()


def test_a_blend_with_unsaved_work_plays_at_once_and_asks_for_no_save(browser, pedals_served):
    """#267: a blend is the agent's binding, not Sushi's mapping, so it
    plays at once as a footswitch's assignment does: with knobs turned and
    not saved nothing is refused, nothing is saved first, and no restart is
    asked for."""
    s = pedals_served
    page = mix_page(browser, s)
    p = page.page
    assert agent_client.ask(s.url, "POST", "/live/parameter",
                            {"processor": "overdrive", "parameter": "Drive", "value": 0.4})[0] == 200
    blend(p, "vocal").get_by_label("vocal blend", exact=True).select_option("pedal")
    expect(line(p)).to_have_text("Assigned pedal: blend vocal → board")
    expect(msg(p)).to_have_attribute("data-tone", "ok")
    expect(msg(p)).not_to_have_attribute("title", re.compile("restart", re.I))
    expect(p.locator(".desk-key.armed")).to_have_count(0)
    assert midi_of(s)["controls"] == [{"control": "pedal", "blend": ["vocal", "board"]}], "vocal at the heel"
    assert "restart" not in [c[0] for c in s.lifecycle.calls if c]
    assert s.save.config["_midi_agent"][0]["sends"] == ["vocal_send", "board_send"], "the running rig serves it"
    page.close()


def test_the_one_undo_takes_back_a_swap_then_the_blend(browser, pedals_served):
    s = pedals_served
    page = mix_page(browser, s)
    p = page.page
    blend(p, "board").get_by_label("board blend", exact=True).select_option("pedal")
    expect(line(p)).to_have_text("Assigned pedal: blend board → vocal")
    closed_panel(p)
    blend(p, "board").get_by_role("button", name="Swap").click()
    expect(line(p)).to_have_text("Assigned pedal: blend vocal → board")
    closed_panel(p)
    undo_pressed(p, "pedal")
    until(lambda: midi_of(s)["controls"] == [{"control": "pedal", "blend": ["board", "vocal"]}])
    summary(p, "pedal", "blend board → vocal")
    undo_pressed(p, "pedal")
    until(lambda: midi_of(s) is None)
    not_driven(p, "board")
    not_driven(p, "vocal")
    page.close()


def test_from_the_toe_strip_the_control_is_changed_and_taken_off(browser, pedals_served):
    """vocal is the toe: its row changes the control on the same pair, in
    the same order (the pedal comes off it), and none takes it off."""
    s = pedals_served
    page = mix_page(browser, s)
    p = page.page
    blend(p, "board").get_by_label("board blend", exact=True).select_option("pedal")
    expect(line(p)).to_have_text("Assigned pedal: blend board → vocal")
    closed_panel(p)
    row = blend(p, "vocal")
    expect(row.get_by_label("vocal blend", exact=True).locator("option")).to_have_text(["none", "pedal", "wah"])
    row.get_by_label("vocal blend", exact=True).select_option("wah")
    until(lambda: midi_of(s)["controls"] == [{"control": "wah", "blend": ["board", "vocal"]}])  # vocal still at the toe
    expect(msg(p)).to_have_attribute("title", re.compile(re.escape("pedal came off it.")))
    driven(p, "board", "wah")
    driven(p, "vocal", "wah")
    closed_panel(p)
    pedals_list(p)
    expect(does(p, "wah")).to_have_text("blend board → vocal")
    expect(does(p, "pedal")).to_have_text("nothing on this rig")
    closed_panel(p)
    blend(p, "vocal").get_by_label("vocal blend", exact=True).select_option("")
    until(lambda: midi_of(s) is None)
    not_driven(p, "board")
    not_driven(p, "vocal")
    closed_panel(p)
    summary(p, "wah", "nothing on this rig")
    page.close()


# --------------------------------------------------------------------------- #
# From test_ui_broken_meters.py
# --------------------------------------------------------------------------- #

@pytest.fixture
def playing():
    """A served rig whose takes play on (`Playing`), as test_ui_broken_meters.py's."""
    before = list(Playing.levels)
    with Served(record=True) as served:
        served.recorder.engine = Playing
        yield served
    Playing.levels = before


def recording(browser, served, levels=None):
    """The desk on a phone's width, a take started from its Record key, and
    every request it makes by path. `levels`, where given, answers each
    GET /record/levels from before the take starts."""
    page = Page(browser, f"{served.url}/#desk", width=390, height=844)
    p = page.page
    p.add_init_script(f"window.SUSHI_TEST_UNLOCK_MS = {LONG_ARM_MS};")
    p.evaluate("() => localStorage.setItem('sushi-rig.visualiser', JSON.stringify({ on: false }))")
    p.reload()
    asked = []
    p.on("request", lambda r: asked.append(r.url[len(served.url):]))
    page.asked = asked
    if levels is not None:
        p.route("**/record/levels", levels)
    expect(p.locator(".desk-rec-state")).to_have_text(re.compile(r"^Ready"))
    p.locator(".desk-rec").click()
    expect(p.locator(".desk-rec")).to_have_text("Stop")
    return page


def meters(p):
    return p.locator(".desk-rec-meters")


def test_the_meters_are_read_only_while_a_take_runs_on_the_stage_and_cost_nothing_after(browser, playing):
    page = recording(browser, playing)
    p = page.page
    expect(meters(p).locator(".desk-meter")).to_have_count(5)
    expect(meters(p)).not_to_have_class(re.compile(r"\bidle\b"))
    # One second by the page's own clock, from now, as on master (its
    # MANIFEST, 9 Dec): `asked` runs from the page's load, so the reads made
    # before the meters showed, or while this thread was behind the page,
    # were counted too (13 to 15 under load, where 5 to 12 is the claim).
    since = p.evaluate("() => { performance.clearResourceTimings(); return performance.now(); }")
    p.wait_for_timeout(1300)  # the second, and the answer to a read asked at its end
    reads = p.evaluate("""(since) => performance.getEntriesByType('resource').filter((e) =>
        new URL(e.name).pathname === '/record/levels' && e.startTime >= since && e.startTime < since + 1000).length""", since)
    assert 5 <= reads <= 12, f"about ten reads a second while shown, {reads}"
    meter = playing.recorder.core._take.session._recorder.meter
    assert meter.armed()
    # No page showing the meters (the desk is the only screen now, so the
    # page is left for another): no reads, and the recorder stops measuring.
    p.goto(playing.url + "/profiles")
    page.asked.clear()
    p.wait_for_timeout(2300)
    assert "/record/levels" not in page.asked
    assert not meter.armed(), "no page asking: the writer measures nothing"
    # Back on the desk, then stopped: no more reads.
    p.goto(playing.url + "/#desk")
    # Drawn first, a meter a stem, so the check below reads the drawn
    # meters and cannot hold before the desk is drawn.
    expect(meters(p).locator(".desk-meter")).to_have_count(5)
    expect(meters(p)).not_to_have_class(re.compile(r"\bidle\b"))
    expect(p.locator(".desk-rec")).to_have_text("Stop")
    p.locator(".desk-rec").click()
    expect(p.locator(".desk-rec")).to_have_text("Record")
    expect(meters(p)).to_have_class(re.compile(r"\bidle\b"))
    p.wait_for_timeout(300)
    page.asked.clear()
    p.wait_for_timeout(800)
    assert "/record/levels" not in page.asked
    page.close()


NO_RECORDER = {"status": 409, "json": {"ok": False, "reason": "no recorder (test)"}}


def test_a_read_that_fails_fades_the_meters_and_says_nothing(browser, playing):
    """After a read has landed (`idle` gone: five empty tracks are drawn
    from the take's stems before any read, so their count alone does not
    say one did)."""
    page = recording(browser, playing)
    p = page.page
    expect(meters(p).locator(".desk-meter")).to_have_count(5)
    expect(meters(p)).not_to_have_class(re.compile(r"\bidle\b"))
    said = p.locator(".desk-msg-text").inner_text()
    p.route("**/record/levels", lambda route: route.fulfill(status=409, json={"ok": False, "reason": "no recorder (test)"}))
    expect(meters(p)).to_have_class(re.compile(r"\bstale\b"))
    expect(p.locator(".desk-msg-text")).to_have_text(said)
    expect(p.locator(".desk-msg")).not_to_have_attribute("title", re.compile("no recorder \\(test\\)"))
    p.unroute("**/record/levels")
    expect(meters(p)).not_to_have_class(re.compile(r"\bstale\b"))
    page.close()


def test_a_take_whose_first_read_fails_has_its_meters_faded_not_idle(browser, playing):
    """The order CI found on #492: every read of the take fails, the first
    too. The empty tracks are faded, as they are once a read has landed,
    rather than drawn as no take at all; nothing is said; and the first
    read that lands draws the levels, unfaded."""
    held = []
    page = recording(browser, playing, levels=lambda route: held.append(route))  # the first read waits
    p = page.page
    expect(meters(p).locator(".desk-meter")).to_have_count(5)
    expect(meters(p)).to_have_class(re.compile(r"\bidle\b"))
    for _ in range(200):  # the page's clock, so the held route is seen as it comes
        if held:
            break
        p.wait_for_timeout(50)
    assert held, "the take's first read was asked"
    said = p.locator(".desk-msg-text").inner_text()
    p.route("**/record/levels", lambda route: route.fulfill(**NO_RECORDER))
    for route in held:
        route.fulfill(**NO_RECORDER)
    expect(meters(p)).to_have_class(re.compile(r"\bstale\b"))
    expect(meters(p)).to_have_class(re.compile(r"\bidle\b"))
    expect(p.locator(".desk-msg-text")).to_have_text(said)
    p.unroute("**/record/levels")  # both routes, the held one's and the failing one's
    expect(meters(p)).not_to_have_class(re.compile(r"\bstale\b"))
    expect(meters(p)).not_to_have_class(re.compile(r"\bidle\b"))
    page.close()


def _first_asked(p, held, more_than=0):
    """Wait, by the page's clock, for a held read beyond the first
    `more_than`, and give it."""
    for _ in range(200):
        if len(held) > more_than:
            return held[more_than]
        p.wait_for_timeout(50)
    raise AssertionError("no read of the levels was asked")


@pytest.mark.parametrize("last", ["answered", "in flight"])
def test_a_take_after_one_whose_reads_failed_starts_unfaded(browser, playing, last):
    """#493's review, L1: take 1's reads all fail, so its meters fade; it is
    stopped, and take 2's first read is held. Take 2's meters are empty
    tracks, not faded: the fade was take 1's. `last`: take 1's last read
    answered before the stop, or still in flight then and failing after it,
    where it must not fade take 2's."""
    held = []

    def take_one(route):
        if last == "in flight":
            held.append(route)
        else:
            route.fulfill(**NO_RECORDER)

    page = recording(browser, playing, levels=take_one)
    p = page.page
    if last == "in flight":
        _first_asked(p, held).fulfill(**NO_RECORDER)
        in_flight = _first_asked(p, held, 1)  # the next read, held across the stop
    expect(meters(p)).to_have_class(re.compile(r"\bstale\b"))
    p.locator(".desk-rec").click()
    expect(p.locator(".desk-rec")).to_have_text("Record")
    if last == "in flight":
        in_flight.fulfill(**NO_RECORDER)
    expect(meters(p)).to_have_class(re.compile(r"\bidle\b"))
    expect(meters(p)).not_to_have_class(re.compile(r"\bstale\b"))
    p.unroute("**/record/levels")
    second = []
    p.route("**/record/levels", lambda route: second.append(route))
    expect(p.locator(".desk-rec-state")).to_have_text(re.compile(r"^Ready"))
    p.locator(".desk-rec").click()
    expect(p.locator(".desk-rec")).to_have_text("Stop")
    first = _first_asked(p, second)  # take 2's first read, held: nothing of take 2 has failed
    p.wait_for_timeout(300)
    assert re.search(r"\bidle\b", meters(p).get_attribute("class")), meters(p).get_attribute("class")
    assert not re.search(r"\bstale\b", meters(p).get_attribute("class")), "take 1's fade on take 2"
    first.continue_()
    p.unroute("**/record/levels")  # and any read held since goes on to the agent
    expect(meters(p)).not_to_have_class(re.compile(r"\bidle\b"))
    expect(meters(p)).not_to_have_class(re.compile(r"\bstale\b"))
    p.locator(".desk-rec").click()
    expect(p.locator(".desk-rec")).to_have_text("Record")
    page.close()


@pytest.mark.parametrize("landed", ["failed", "worked"])
def test_a_read_of_the_last_take_that_lands_in_the_next_is_not_the_next_ones(browser, playing, landed):
    """#493's follow-up: a read of take 1 is held across its stop and the
    start of take 2, then lands, failed or with take 1's levels. It is
    take 1's: take 2's meters are neither faded by it nor drawn from it,
    and take 2's own first read, asked while take 1's was still out, draws
    them."""
    phase = {"now": "through"}
    held, second = [], []

    def levels(route):
        if phase["now"] == "through":
            route.continue_()
        elif phase["now"] == "take 1":
            held.append(route)
        else:
            second.append(route)

    page = recording(browser, playing, levels=levels)
    p = page.page
    expect(meters(p)).not_to_have_class(re.compile(r"\bidle\b"))  # take 1's meters drawn from a read
    phase["now"] = "take 1"
    late = _first_asked(p, held)  # take 1's read, held across its stop and take 2's start
    if landed == "worked":
        answer = late.fetch()  # take 1's own levels, asked of the agent while it runs
        assert answer.ok and answer.json()["state"] == "recording", answer.status
    p.locator(".desk-rec").click()
    expect(p.locator(".desk-rec")).to_have_text("Record")
    expect(meters(p)).to_have_class(re.compile(r"\bidle\b"))
    phase["now"] = "take 2"
    expect(p.locator(".desk-rec-state")).to_have_text(re.compile(r"^Ready"))
    p.locator(".desk-rec").click()
    expect(p.locator(".desk-rec")).to_have_text("Stop")
    p.wait_for_timeout(300)
    asked_before = len(second)
    if landed == "worked":
        late.fulfill(response=answer)
    else:
        late.fulfill(**NO_RECORDER)
    p.wait_for_timeout(300)  # the late answer handled, and anything it would draw drawn
    drawn = meters(p).get_attribute("class")
    assert not re.search(r"\bstale\b", drawn), f"take 1's failed read faded take 2's meters: {drawn}"
    assert re.search(r"\bidle\b", drawn), f"take 2's meters drawn from take 1's read: {drawn}"
    assert asked_before >= 1, "take 2's first read waited for take 1's to land"
    first = _first_asked(p, second)
    first.continue_()
    phase["now"] = "through"
    for route in second[1:]:
        route.continue_()
    expect(meters(p)).not_to_have_class(re.compile(r"\bidle\b"))
    expect(meters(p)).not_to_have_class(re.compile(r"\bstale\b"))
    p.locator(".desk-rec").click()
    expect(p.locator(".desk-rec")).to_have_text("Record")
    page.close()


def _post(p, path, json):
    """A write to the agent from the page's own origin but not through the
    page's code: another page's, as far as this one's state goes."""
    return p.evaluate("""async ([path, json]) => {
        const r = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json" },
                                      body: JSON.stringify(json) });
        return { status: r.status, body: await r.json() };
    }""", [path, json])


def _shown_name(p):
    """The running take's name, as GET /record says it to anyone."""
    return p.evaluate("() => fetch('/record').then((r) => r.json())")["name"]


# Take 2's name: another, or take 1's own, as a start may replace a take
# (`replaced`), so only the start tells them apart.
SECOND = ["another", "the same"]


@pytest.mark.parametrize("named", SECOND)
@pytest.mark.parametrize("landed", ["failed", "worked"])
def test_a_read_of_one_take_that_lands_once_another_is_shown_is_dropped(browser, playing, landed, named):
    """#502's follow-up: another page stops take 1 and starts take 2 between
    two of this page's reads of GET /record, so this page never shows no
    take running. A read of take 1 out across both then lands, failed or
    with take 1's own levels: nothing of it, or of take 1's meters, is
    drawn on take 2, and take 2's own reads go on and draw it. Take 2 is
    named another name, or take 1's own (#506's review)."""
    phase = {"levels": "through", "polls": "through"}
    held, second, polls = [], [], []

    def levels(route):
        {"through": route.continue_, "take 1": lambda: held.append(route),
         "take 2": lambda: second.append(route)}[phase["levels"]]()

    def record(route):
        if phase["polls"] == "hold" and route.request.method == "GET":
            polls.append(route)
        else:
            route.continue_()

    page = recording(browser, playing, levels=levels)
    p = page.page
    p.route("**/record", record)
    expect(meters(p)).not_to_have_class(re.compile(r"\bidle\b"))  # take 1's meters drawn from a read
    second_name = _shown_name(p) if named == "the same" else "second-take"
    phase["levels"] = "take 1"
    late = _first_asked(p, held)  # a read of take 1, held across its stop and take 2's start
    if landed == "worked":
        answer = late.fetch()  # take 1's own levels, asked of the agent while it runs
        assert answer.ok and answer.json()["state"] == "recording", answer.status
        assert answer.json()["name"], answer.json()
    phase["polls"] = "hold"
    _first_asked(p, polls)  # this page's next read of GET /record, held: none is out
    assert _post(p, "/record/stop", {})["status"] == 200
    started = _post(p, "/record/start", {"name": second_name})
    assert started["status"] == 200 and started["body"]["replaced"] is (named == "the same"), started
    phase["levels"] = "take 2"
    phase["polls"] = "through"
    with p.expect_response(lambda r: r.url.endswith("/record") and r.request.method == "GET"):
        for route in polls:
            route.continue_()
    p.wait_for_timeout(200)  # take 2 drawn: still recording, as far as this page has seen
    expect(p.locator(".desk-rec")).to_have_text("Stop")
    expect(meters(p)).not_to_have_class(re.compile(r"\bidle\b"))  # take 1's meters, the late read still out
    if landed == "worked":
        late.fulfill(response=answer)
    else:
        late.fulfill(**NO_RECORDER)
    p.wait_for_timeout(300)  # the late answer handled, and anything it would draw drawn
    drawn = meters(p).get_attribute("class")
    assert not re.search(r"\bstale\b", drawn), f"take 1's failed read faded take 2's meters: {drawn}"
    assert re.search(r"\bidle\b", drawn), f"take 2's meters drawn from take 1's: {drawn}"
    first = _first_asked(p, second)  # take 2's own read goes on
    own = first.fetch()
    assert own.json().get("name") == second_name, own.json()
    first.fulfill(response=own)
    phase["levels"] = "through"
    for route in second[1:]:
        route.continue_()
    expect(meters(p)).not_to_have_class(re.compile(r"\bidle\b"))
    expect(meters(p)).not_to_have_class(re.compile(r"\bstale\b"))
    p.locator(".desk-rec").click()
    expect(p.locator(".desk-rec")).to_have_text("Record")
    page.close()


@pytest.mark.parametrize("named", SECOND)
def test_reads_of_a_take_this_page_does_not_show_yet_are_dropped_until_it_does(browser, playing, named):
    """The other way round: another page stops take 1 and starts take 2, and
    this page's GET /record has not caught up, so it still shows take 1
    while its reads of the levels answer take 2's. They are not drawn on
    take 1's meters, whose peaks would then carry into take 2's: the meters
    are emptied and the reads go on, and once this page shows take 2 they
    draw it. Take 2 is named another name, or take 1's own."""
    phase = {"polls": "through"}
    polls = []

    def record(route):
        if phase["polls"] == "hold" and route.request.method == "GET":
            polls.append(route)
        else:
            route.continue_()

    page = recording(browser, playing)
    p = page.page
    p.route("**/record", record)
    expect(meters(p)).not_to_have_class(re.compile(r"\bidle\b"))  # take 1's meters drawn from a read
    second_name = _shown_name(p) if named == "the same" else "second-take"
    phase["polls"] = "hold"
    _first_asked(p, polls)  # this page's next read of GET /record, held: none is out
    assert _post(p, "/record/stop", {})["status"] == 200
    started = _post(p, "/record/start", {"name": second_name})
    assert started["status"] == 200 and started["body"]["replaced"] is (named == "the same"), started
    expect(p.locator(".desk-rec")).to_have_text("Stop")
    expect(meters(p)).to_have_class(re.compile(r"\bidle\b"))  # take 2's reads, dropped
    page.asked.clear()
    p.wait_for_timeout(500)
    assert "/record/levels" in page.asked, "the reads go on while dropped"
    expect(meters(p)).to_have_class(re.compile(r"\bidle\b"))
    expect(meters(p)).not_to_have_class(re.compile(r"\bstale\b"))
    phase["polls"] = "through"
    for route in polls:
        route.continue_()
    expect(meters(p)).not_to_have_class(re.compile(r"\bidle\b"))  # take 2 shown, and drawn
    expect(meters(p)).not_to_have_class(re.compile(r"\bstale\b"))
    p.locator(".desk-rec").click()
    expect(p.locator(".desk-rec")).to_have_text("Record")
    page.close()


@pytest.mark.parametrize("unnamed", ["levels", "record"])
def test_a_take_with_no_name_said_is_still_drawn(browser, playing, unnamed):
    """Takes are told apart only by what both sides say of them: an answer
    of GET /record/levels, or of GET /record, with no `name`, `started_at`
    or `take_id` does not keep the meters from drawing."""
    def nameless(route):
        answer = route.fetch()
        body = answer.json()
        for field in ("name", "started_at", "take_id"):
            body.pop(field, None)
        route.fulfill(response=answer, json=body)

    page = Page(browser, f"{playing.url}/#desk", width=390, height=844)
    p = page.page
    p.add_init_script(f"window.SUSHI_TEST_UNLOCK_MS = {LONG_ARM_MS};")
    p.evaluate("() => localStorage.setItem('sushi-rig.visualiser', JSON.stringify({ on: false }))")
    p.reload()
    p.route("**/record/levels" if unnamed == "levels" else "**/record", nameless)
    expect(p.locator(".desk-rec-state")).to_have_text(re.compile(r"^Ready"))
    p.locator(".desk-rec").click()
    expect(p.locator(".desk-rec")).to_have_text("Stop")
    expect(meters(p)).not_to_have_class(re.compile(r"\bidle\b"))
    p.wait_for_timeout(1500)  # past this page's next GET /record
    expect(meters(p)).not_to_have_class(re.compile(r"\bidle\b"))
    expect(meters(p)).not_to_have_class(re.compile(r"\bstale\b"))
    p.locator(".desk-rec").click()
    expect(p.locator(".desk-rec")).to_have_text("Record")
    page.close()
