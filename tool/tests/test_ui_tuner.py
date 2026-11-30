"""The guitar's tuner on the page (#58): the rack, the stage, a phone, and muted.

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

from test_ui import Page, blank, browser, expect, rigjs, served, until  # noqa: E402,F401
from test_ui_midi_assign import PHONE  # noqa: E402
from ui_fake import Served  # noqa: E402

A2 = 110.0
D3 = 146.832
G3 = 195.998


def cents(hz, c):
    return hz * 2 ** (c / 1200)


def at(browser, s, where="#rack", **size):
    page = Page(browser, s.url + "/" + where, **size)
    page.page.wait_for_selector(".zone-status .rig-name" if where == "#rack" else ".stage-head .rig-name",
                                state="attached")
    return page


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

def tuner_of(p, kind="pill"):
    return p.locator(f".tuner.tuner-{kind}")


def test_the_rack_has_a_small_tuner_beside_master_in_each_state(browser, served):
    s = served
    s.rig.tuner = cents(A2, 1)
    page = at(browser, s, width=1440, height=800)
    p = page.page
    pill = tuner_of(p)
    expect(pill).to_be_visible()
    expect(pill).to_have_accessible_name("Tuner")
    # Beside MASTER: the control right after it is the master's fader.
    assert p.evaluate("() => document.querySelector('.zone-controls .tuner-pill').parentElement.nextElementSibling.matches('.volume-rack')")
    for hz, note, octave, said, tone in [(cents(A2, 1), "A", "2", "+1¢", "in"), (cents(D3, -22), "D", "3", "−22¢", "off"),
                                         (cents(G3, 14), "G", "3", "+14¢", "off")]:
        s.rig.tuner = hz
        expect(pill.locator(".tuner-cents")).to_have_text(said)
        expect(pill.locator(".tuner-name")).to_have_text(note)
        expect(pill.locator(".tuner-octave")).to_have_text(octave)
        expect(pill).to_have_class(re.compile(f"tone-{tone}"))
        expect(pill.locator(".tuner-needle")).to_be_visible()
        expect(pill).to_have_attribute("title", re.compile(r"Hz, .* cents against A4 = 440 Hz.* before the amp"))
    colour = pill.locator(".tuner-cents").evaluate("(e) => getComputedStyle(e).color")
    assert colour == "rgb(245, 165, 36)", "amber out of tune"
    s.rig.tuner = cents(A2, -2)
    expect(pill).to_have_class(re.compile("tone-in"))
    assert pill.locator(".tuner-cents").evaluate("(e) => getComputedStyle(e).color") == "rgb(127, 178, 74)", "green in tune"
    # Nothing played: greyed, "—", no needle, and still there.
    s.rig.tuner = 0.0
    expect(pill.locator(".tuner-cents")).to_have_text("—")
    expect(pill.locator(".tuner-name")).to_have_text("—")
    expect(pill.locator(".tuner-needle")).to_be_hidden()
    expect(pill).to_have_class(re.compile("tone-none"))
    expect(pill).to_be_visible()
    expect(pill).to_have_attribute("title", re.compile("^Tuner: no note"))
    # The needle sits where the cents say, the centre marked.
    s.rig.tuner = cents(A2, -25)
    expect(pill.locator(".tuner-cents")).to_have_text("−25¢")
    scale = pill.locator(".tuner-scale").bounding_box()
    needle = pill.locator(".tuner-needle").bounding_box()
    centre = pill.locator(".tuner-centre").bounding_box()
    assert abs(centre["x"] - (scale["x"] + scale["width"] / 2)) <= 1.5
    assert abs((needle["x"] + needle["width"] / 2) - (scale["x"] + scale["width"] * 0.25)) <= 2, (scale, needle)
    page.close()


def test_a_rig_without_a_tuner_shows_none_and_is_asked_once_a_second(browser, served):
    s = served
    asked = []
    page = at(browser, s, width=1440, height=800)
    p = page.page
    p.on("request", lambda r: asked.append(time.monotonic()) if r.url.endswith("/tuner") else None)
    p.wait_for_timeout(2500)
    expect(p.locator(".tuner")).to_have_count(0)
    assert 1 <= len(asked) <= 4, asked
    assert s.rig.tuner_reads == 0
    # A rig that has one (a switch, as far as the page can tell) brings it back.
    s.rig.tuner = A2
    expect(tuner_of(p)).to_be_visible(timeout=4000)
    page.close()


def test_a_rig_going_down_takes_the_tuner_away_without_drawing_the_page_inside_a_draw(browser, served):
    """The tuner learns in a draw that no rig is up, and the draw that takes
    it away is the next one, never one inside it (review of PR #277: the
    activity zone's items were gathered twice)."""
    s = served
    s.rig.tuner = A2
    page = at(browser, s, width=1440, height=800)
    p = page.page
    expect(tuner_of(p)).to_be_visible()
    nested = p.evaluate("() => window.sushiRigNestedRenders()")
    s.state["describe"] = lambda: {"verdict": "absent", "running": False, "message": "No rig is running."}
    expect(p.locator(".tuner")).to_have_count(0)
    p.wait_for_timeout(300)
    assert p.evaluate("() => window.sushiRigNestedRenders()") == nested
    page.close()


def test_the_page_asks_about_ten_times_a_second_on_its_own_route_and_never_through_live(browser, served):
    s = served
    s.rig.tuner = A2
    page = at(browser, s, width=1440, height=800)
    p = page.page
    expect(tuner_of(p)).to_be_visible()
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


# --------------------------------------------------------------------------- #
# The stage, a phone, muted
# --------------------------------------------------------------------------- #

def test_the_stage_has_a_band_the_width_of_the_stage(browser, served):
    s = served
    s.rig.tuner = cents(G3, 14)
    page = at(browser, s, "#stage", width=1280, height=800)
    p = page.page
    band = tuner_of(p, "band")
    expect(band).to_be_visible()
    expect(band.locator(".tuner-cents")).to_have_text("+14¢")
    expect(band.locator(".tuner-name")).to_have_text("G")
    expect(band.locator(".tuner-labels span")).to_have_text(["−50", "−25", "0", "+25", "+50"])
    head = p.locator("header.stage-head").bounding_box()
    box = band.bounding_box()
    assert box["width"] >= head["width"] - 40, (head, box)
    # Under the head and its activity zone, before the record bar.
    order = p.evaluate("""() => [...document.querySelector('.stage-screen').children]
      .filter((e) => getComputedStyle(e).display !== 'none').map((e) => e.className.split(' ')[0])""")
    assert order[:4] == ["stage-head", "activity", "tuner-band-slot", "record-bar"], order
    s.rig.tuner = 0.0
    expect(band.locator(".tuner-cents")).to_have_text("—")
    expect(band).to_be_visible()
    page.close()


@pytest.mark.parametrize("where", ["#stage", "#rack"])
def test_on_a_phone_the_tuner_strip_is_always_shown(browser, served, where):
    s = served
    s.rig.tuner = cents(A2, 7)
    page = at(browser, s, where, **PHONE)
    p = page.page
    strip = tuner_of(p, "band")
    expect(strip).to_be_visible()
    expect(strip.locator(".tuner-cents")).to_have_text("+7¢")
    expect(tuner_of(p)).to_be_hidden()  # no pill on a phone's rack: the strip is the one
    box = strip.bounding_box()
    assert box["x"] >= 0 and box["x"] + box["width"] <= PHONE["width"], box
    width = p.evaluate("() => document.documentElement.scrollWidth")
    assert width <= PHONE["width"], "nothing wider than the phone"
    s.rig.tuner = 0.0
    expect(strip.locator(".tuner-name")).to_have_text("—")
    expect(strip).to_be_visible()
    page.close()


def note_height(p, where):
    return p.locator(f"{where} .tuner-band .tuner-name").bounding_box()["height"]


def test_mute_all_makes_the_tuner_big_and_unmute_puts_it_back(browser):
    with Served(save=True, pedals=True) as s:
        s.rig.tuner = cents(A2, -12)
        page = at(browser, s, "#stage", width=1280, height=800)
        p = page.page
        band = tuner_of(p, "band")
        expect(band.locator(".tuner-cents")).to_have_text("−12¢")
        small = note_height(p, ".stage-screen")
        expect(band.locator(".tuner-verdict")).to_be_hidden()
        # D on the board: muted, the MUTED band with Tuning and Unmute, the tuner big.
        s.pedals.press("d")
        until(lambda: s.rig.info["master"]["mute"]["value"] == 1.0)
        muted = p.locator(".stage-head .muted-band")
        expect(muted).to_be_visible()
        expect(muted.locator(".muted-tuning")).to_have_text("Tuning")
        expect(band.locator(".tuner-verdict")).to_have_text("Flat")
        p.wait_for_function("(h) => document.querySelector('.stage-screen .tuner-band .tuner-name').getBoundingClientRect().height > 1.5 * h",
                            arg=small)
        # Unmute: back as it was.
        muted.get_by_role("button", name="Unmute").click()
        until(lambda: s.rig.info["master"]["mute"]["value"] == 0.0)
        expect(muted).to_have_count(0)
        p.wait_for_function("(h) => Math.abs(document.querySelector('.stage-screen .tuner-band .tuner-name').getBoundingClientRect().height - h) < 1",
                            arg=small)
        # And D again does the same as Unmute.
        s.pedals.press("d")
        until(lambda: s.rig.info["master"]["mute"]["value"] == 1.0)
        expect(band.locator(".tuner-verdict")).to_be_visible()
        s.pedals.press("d")
        until(lambda: s.rig.info["master"]["mute"]["value"] == 0.0)
        expect(band.locator(".tuner-verdict")).to_be_hidden()
        page.close()


def test_the_rack_muted_by_its_own_button_shows_the_big_tuner_under_the_band(browser):
    with Served(save=True, pedals=True) as s:
        s.rig.tuner = cents(D3, 2)
        page = at(browser, s, "#rack", width=1440, height=900)
        p = page.page
        big = p.locator(".rack-tuner .tuner-band")
        expect(tuner_of(p)).to_be_visible()
        expect(big).to_be_hidden()  # on a laptop's rack, the pill alone until muted
        p.locator(".zone-controls button.mute-all").click()
        until(lambda: s.rig.info["master"]["mute"]["value"] == 1.0)
        expect(big).to_be_visible()
        expect(big.locator(".tuner-cents")).to_have_text("+2¢")
        expect(big).to_have_class(re.compile("tone-in"))
        expect(tuner_of(p)).to_be_hidden()  # the big one in its place
        assert p.locator(".rack-tuner .tuner-name").bounding_box()["height"] > 120
        # The rig's name and its state are never cut, muted or not.
        p.locator(".muted-band").get_by_role("button", name="Unmute").click()
        until(lambda: s.rig.info["master"]["mute"]["value"] == 0.0)
        expect(big).to_be_hidden()
        expect(tuner_of(p)).to_be_visible()
        page.close()


@pytest.mark.parametrize("width", [1024, 1180, 1240, 1241, 1280, 1366, 1440, 1920])
def test_on_a_laptop_the_rigs_name_and_state_are_never_cut_by_the_tuner(browser, served, width):
    """#245's review: the status zone's name and state are never cut. The pill
    narrows, and below 1241 px gives way to the strip under the head."""
    s = served
    s.rig.tuner = A2
    page = at(browser, s, width=width, height=700)
    p = page.page
    expect(p.locator(".tuner").first).to_be_attached()
    p.wait_for_timeout(300)
    fits = p.evaluate("""() => { const z = document.querySelector('.zone-status').getBoundingClientRect();
      const n = document.querySelector('.zone-status .rig-name').getBoundingClientRect();
      const st = document.querySelector('.zone-status .status-slot').getBoundingClientRect();
      return n.left >= z.left - 1 && st.right <= z.right + 1; }""")
    assert fits
    shown = p.locator(".tuner-pill" if width > 1240 else ".rack-tuner .tuner-band")
    expect(shown).to_be_visible()
    page.close()
