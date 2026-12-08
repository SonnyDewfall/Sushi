"""The guitar's tuner on the page (#58): its decisions, and how the desk's
Tuner plate asks for it. The plate's drawing is test_ui_desk_left.py's; the
rack's pill, the stage's band and the big tuner muted went with those
screens (the switch, the UI plan's pull request 14: tool/tests/REPLACED-TESTS.md).

Chromium against a real agent over `ui_fake.UiRig`, whose `tuner` is what
GxTuner's FREQ reads (None: a rig with no tuner). The agent's reader and GET
/tuner are the real ones (tuner.py): the page asks about ten times a second
while a tuner is on screen, never through /live. What is drawn is
`R.tunerView`'s: the note and octave, signed cents, a needle over −50 to +50
with the centre marked, green within ±3 cents, amber outside, and no note
greyed with "—" and no needle, never hidden. The page's decisions alone are
checked in a bare page (`rigjs`). A real string, the amp's position and
PipeWire are the rig's to show: none is here.
"""

from __future__ import annotations

import re
import time

import pytest

pytest.importorskip("aiohttp")

from test_ui import blank, browser, expect, rigjs, served, until  # noqa: E402,F401
from test_ui_desk import desk_page  # noqa: E402
from ui_fake import Served  # noqa: E402

A2 = 110.0
D3 = 146.832
G3 = 195.998


def cents(hz, c):
    return hz * 2 ** (c / 1200)


# --------------------------------------------------------------------------- #
# What the page draws of an answer
# --------------------------------------------------------------------------- #

def test_the_view_of_a_reading(blank):
    views = rigjs(blank, """
      const say = (body, before = false) => R.tunerView({ ok: true, body }, before);
      const note = (n, o, c, hz = 110) => say({ state: 'note', note: n, octave: o, cents: c, hz });
      return {
        sharp: note('A', 2, 5.2), flat: note('D', 3, -22.4), inTune: note('A', 2, 1), edge: note('G', 3, 3.4),
        out: note('G', 3, 3.6), zero: note('E', 2, -0.3), low: note('A#', 2, -50), high: note('A', 2, 49.99),
        quiet: say({ state: 'quiet', hz: 0 }),
        starting: say({ state: 'starting' }), startingShown: say({ state: 'starting' }, true),
        none: say({ state: 'no_tuner', reason: 'the running rig has no tuner' }, true),
        noRig: say({ state: 'no_rig' }, true), gone: R.tunerView(null, true),
        unreachable: say({ state: 'unreachable', reason: 'Sushi did not answer' }, true),
        poll: [R.tunerPollMs({ ok: true, body: { state: 'note' } }), R.tunerPollMs({ ok: true, body: { state: 'no_tuner' } }),
               R.tunerPollMs({ ok: false })],
      };
    """)
    v = views
    assert (v["sharp"]["note"], v["sharp"]["octave"], v["sharp"]["centsText"], v["sharp"]["tone"]) == ("A", "2", "+5¢", "off")
    assert v["sharp"]["verdict"] == "Sharp" and v["sharp"]["needle"] == pytest.approx(55.2)
    assert (v["flat"]["centsText"], v["flat"]["tone"], v["flat"]["verdict"]) == ("−22¢", "off", "Flat")
    assert v["flat"]["needle"] == pytest.approx(27.6)
    assert (v["inTune"]["centsText"], v["inTune"]["tone"], v["inTune"]["verdict"]) == ("+1¢", "in", "In tune")
    assert (v["edge"]["centsText"], v["edge"]["tone"]) == ("+3¢", "in"), "±3 cents as shown is in tune"
    assert (v["out"]["centsText"], v["out"]["tone"]) == ("+4¢", "off")
    assert v["zero"]["centsText"] == "0¢" and v["zero"]["cents"] == 0, "never −0"
    assert (v["low"]["needle"], v["high"]["needle"]) == (0, pytest.approx(99.99)), "the ends of the scale"
    # The detail in the title: hertz, the reference, where it listens.
    assert v["sharp"]["title"] == ("Tuner: A2, 110.0 Hz, +5 cents against A4 = 440 Hz: sharp, tune down. "
                                   "It hears the guitar before the amp and every effect.")
    # No note: greyed, "—", no needle, and shown.
    for name in ("quiet", "startingShown", "unreachable"):
        assert v[name]["shown"] and not v[name]["has"] and v[name]["note"] == "—" and v[name]["centsText"] == "—", name
        assert v[name]["needle"] is None and v[name]["tone"] == "none", name
    assert "Nothing played" in v["quiet"]["title"] and "before the amp" in v["quiet"]["title"]
    assert "Sushi did not answer" in v["unreachable"]["title"]
    # Hidden only where there is no tuner, and never shown first by an answer that read nothing.
    assert not v["starting"]["shown"]
    assert not v["none"]["shown"] and not v["noRig"]["shown"] and not v["gone"]["shown"]
    assert v["poll"] == [100, 1000, 100]


@pytest.mark.parametrize("cents, text, tone", [
    (3.49, "+3¢", "in"), (-3.49, "−3¢", "in"), (3.5, "+4¢", "off"), (-3.5, "−4¢", "off"),
    (-0.4, "0¢", "in"), (2.5, "+3¢", "in"), (-2.5, "−3¢", "in"),
])
def test_the_in_tune_zone_is_the_same_either_side_and_as_python_says(blank, cents, text, tone):
    """Math.round(-3.5) is -3 and Math.round(3.5) is 4: decided on the size
    alone, a half away from zero, as tuner.shown_cents and in_tune decide it
    (review of PR #277)."""
    from sushi_rig import tuner

    view = rigjs(blank, "return R.tunerView({ ok: true, body: { state: 'note', note: 'A', octave: 2, cents: arg } });",
                 cents)
    assert (view["centsText"], view["tone"]) == (text, tone)
    assert view["cents"] == tuner.shown_cents(cents)
    assert (view["tone"] == "in") is tuner.in_tune(cents)


# --------------------------------------------------------------------------- #
# The rack: beside MASTER
# --------------------------------------------------------------------------- #

def test_a_rig_without_a_tuner_says_so_and_is_asked_once_a_second(browser, served):
    """On the desk (the switch, the UI plan's pull request 14), whose Tuner
    plate is always there: a rig with no tuner says so in it, the page asks
    GET /tuner about once a second and the agent reads nothing; a rig that
    has one (a switch, as far as the page can tell) brings the note back."""
    s = served
    asked = []
    page = desk_page(browser, s)
    p = page.page
    p.on("request", lambda r: asked.append(time.monotonic()) if r.url.endswith("/tuner") else None)
    p.wait_for_timeout(2500)
    expect(p.locator(".desk-tuner-word")).to_have_text("No tuner")
    assert 1 <= len(asked) <= 4, asked
    assert s.rig.tuner_reads == 0
    s.rig.tuner = A2
    expect(p.locator(".desk-tuner-note")).to_have_text("A", timeout=4000)
    page.close()


def test_a_rig_going_down_takes_the_note_away_without_drawing_the_page_inside_a_draw(browser, served):
    """The tuner learns in a draw that no rig is up, and the draw that says
    so is the next one, never one inside it (review of PR #277). On the
    desk the plate stays, its note gone."""
    s = served
    s.rig.tuner = A2
    page = desk_page(browser, s)
    p = page.page
    expect(p.locator(".desk-tuner-note")).to_have_text("A")
    nested = p.evaluate("() => window.sushiRigNestedRenders()")
    s.state["describe"] = lambda: {"verdict": "absent", "running": False, "message": "No rig is running."}
    expect(p.locator(".desk-tuner-note")).to_have_text("—")
    expect(p.locator('.desk-plate[aria-label="Tuner"]')).to_be_visible()
    p.wait_for_timeout(300)
    assert p.evaluate("() => window.sushiRigNestedRenders()") == nested
    page.close()


def test_the_page_asks_about_ten_times_a_second_on_its_own_route_and_never_through_live(browser, served):
    s = served
    s.rig.tuner = A2
    page = desk_page(browser, s)
    p = page.page
    expect(p.locator(".desk-tuner-note")).to_have_text("A")
    seen = {"tuner": 0, "live": 0}

    def count(request):
        path = request.url.split("?")[0].rsplit("/", 1)[-1]
        if request.url.endswith("/tuner"):
            seen["tuner"] += 1
        elif request.url.endswith("/live"):
            seen["live"] += 1
        return path

    p.on("request", count)
    reads = s.rig.tuner_reads
    p.wait_for_timeout(2000)
    assert 10 <= seen["tuner"] <= 26, seen
    assert seen["live"] <= 4, "the poll stays at its second"
    assert 8 <= s.rig.tuner_reads - reads <= 30, "the agent reads at about 10 Hz, whatever asks"
    page.close()
    reads = s.rig.tuner_reads
    time.sleep(3)  # past the lease
    settled = s.rig.tuner_reads
    time.sleep(0.5)
    assert s.rig.tuner_reads == settled, "with no page asking the reader stops"
    assert settled - reads <= 30


def test_mute_alls_titles_no_longer_promise_a_big_tuner(blank):
    """The big tuner while muted went with the stage and the rack (the test
    below), so neither Mute's key nor D's job says the tuner is shown big
    (B8)."""
    out = rigjs(blank, """const board = {machine: 'box.yaml', controls: [{name: 'd', job: 'mute-all'}], assignments: [], ignored: []};
      return [R.MUTE_TITLE, R.pedalSummary(board, null, 0)[0].title];""")
    for title in out:
        assert "Mute all" in title and "Takes keep recording every channel" in title, title
        assert "tuner" not in title and "big" not in title, title


def test_muted_by_a_pedal_or_the_key_the_tuner_reads_on_in_its_place(browser):
    """The stage and the rack made the tuner big while muted, for tuning
    in silence. The desk keeps every plate where it is (the plan's "nothing
    moves"), so muted by D on the board or by Mute's key, the Tuner plate
    goes on reading the guitar, the same size, and unmuted as before."""
    with Served(save=True, pedals=True) as s:
        s.rig.tuner = cents(A2, -12)
        page = desk_page(browser, s)
        p = page.page
        plate = p.locator('.desk-plate[aria-label="Tuner"]')
        expect(p.locator(".desk-tuner-cents")).to_have_text("−12¢")
        size = plate.bounding_box()
        s.pedals.press("d")
        until(lambda: s.rig.info["master"]["mute"]["value"] == 1.0)
        expect(p.locator(".desk-mute")).to_have_class(re.compile(r"\blit\b"))
        s.rig.tuner = cents(D3, 2)
        expect(p.locator(".desk-tuner-note")).to_have_text("D")
        expect(p.locator(".desk-tuner-word")).to_have_text("In tune")
        assert plate.bounding_box() == size
        s.pedals.press("d")
        until(lambda: s.rig.info["master"]["mute"]["value"] == 0.0)
        expect(p.locator(".desk-mute")).to_have_attribute("aria-pressed", "false")
        p.locator(".desk-mute").click()
        until(lambda: s.rig.info["master"]["mute"]["value"] == 1.0)
        s.rig.tuner = cents(G3, 14)
        expect(p.locator(".desk-tuner-cents")).to_have_text("+14¢")
        assert plate.bounding_box() == size
        page.close()
