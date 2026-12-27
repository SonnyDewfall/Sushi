"""Pushed changes (#139) between two pages in Chromium.

A change made on one page shows on another in well under a second, and it
is the push that brings it: the watching page's clock is stopped
(Playwright's `clock.pause_at`) once it has drawn, so its one-second poll,
a timer, never fires again: the poll made infinitely long. Whatever that
page shows after is what a `changed` event made it read. Then: the stream
comes back after the agent restarts, and a page of another site cannot
open one.

What stands in for what: both pages are Chromium on 127.0.0.1, against a
real agent over `ui_fake.py`'s rig (which says what in it is invented);
not two phones, not a pedal (test_agent_events.py pushes a log entry and a
`busy` as a pedal's change makes them). The agent's stream is tested
without a browser in test_agent_events.py.
"""

from __future__ import annotations

import http.server
import threading
import time

import pytest

pytest.importorskip("aiohttp")

from test_ui import browser, count_fetches, expect, fetches_settled, pause_ahead, run_clock, served, slider, until  # noqa: E402,F401
from ui_fake import Served  # noqa: E402

from sushi_rig import agent_client  # noqa: E402

PHONE = {"width": 390, "height": 844}
# A dial on the desk's rack, drawn: the page has read the rig and its profiles.
DIAL = ".desk-unit .desk-dial"


class Watching:
    """A page whose poll never fires once it has drawn: its clock is
    installed before it loads and paused after (`freeze`). `asked` is every
    request it made, by path, from then on. Playwright's sync API hands a
    page's events to Python only inside one of its own calls, so every wait
    here is the page's `wait_for_timeout` (Playwright's own timer, not the
    page's stopped clock), never `time.sleep`."""

    def __init__(self, browser, served, url, before=None):  # noqa: F811
        self.served = served
        self.context = browser.new_context(viewport=PHONE)
        self.context.clock.install()
        count_fetches(self.context)  # a jump of the clock lets them come back (`run_clock`)
        if before:
            before(self.context)  # routes set before the page loads
        self.page = self.context.new_page()
        self.errors = []
        self.asked = []
        self.page.on("pageerror", lambda error: self.errors.append(str(error)))
        self.page.on("request", lambda r: self.asked.append(r.url.split("/", 3)[-1]))
        self.page.goto(served.url + url)

    def freeze(self):
        # Nothing in flight as the clock is moved to the pause, and the pause
        # a millisecond on (`pause_ahead`, which reads the time again if the
        # clock ran past it first).
        fetches_settled(self.page)
        pause_ahead(self.page, 1)
        self.wait(500)  # a poll already reading when the clock stopped ends
        self.asked.clear()

    def polls(self):
        return self.asked.count("health")

    def wait(self, ms):
        self.page.wait_for_timeout(ms)

    def until(self, predicate, timeout=5.0):
        deadline = time.monotonic() + timeout
        while not predicate():
            if time.monotonic() > deadline:
                raise AssertionError("not within %ss" % timeout)
            self.wait(50)

    def close(self):
        self.context.close()
        assert self.errors == [], self.errors


def frozen(watching, seconds=2.5):
    """Prove the watching page's poll is stopped: over `seconds` of real
    time, more than two of its seconds, it asks nothing."""
    watching.wait(seconds * 1000)
    assert watching.asked == [], f"the poll should be stopped: {watching.asked}"


def test_a_change_on_one_page_shows_on_another_in_well_under_a_second(browser, served):  # noqa: F811
    """On the desk (the switch, the UI plan's pull request 14): a phone's
    stacked desk watches, a laptop's desk changes, the delay's light and
    the overdrive's Tone dial; the stage's card and the rack's row did."""
    watching = Watching(browser, served, "/")
    watching.page.wait_for_selector(DIAL)
    watcher = watching.page
    tone = slider(watcher, "overdrive Tone")
    was = int(tone.get_attribute("aria-valuetext"))
    watching.freeze()
    frozen(watching)

    turning = browser.new_page(viewport={"width": 1280, "height": 900})
    turning.goto(served.url + "/")
    turning.wait_for_selector(DIAL)

    # A bypass, tapped on the other page: the delay's light.
    began = time.monotonic()
    turning.locator('.desk-unit[data-unit="delay"] .desk-light').click()
    expect(watcher.locator('.desk-unit[data-unit="delay"]')).to_have_attribute("data-on", "false", timeout=1000)
    bypass_took = time.monotonic() - began

    # A knob, turned with the keyboard on the other page. The watching page's
    # clock is moved on 0.6 s first, past the half-second a push waits after
    # the last that read the rig, and short of its one-second poll.
    run_clock(watching.page, 600)
    assert watching.polls() == 1, "the bypass's read, and no poll"
    knob = slider(turning, "overdrive Tone")
    knob.focus()
    began = time.monotonic()
    turning.keyboard.press("PageUp")
    expect(knob).not_to_have_attribute("aria-valuetext", str(was))
    turned = knob.get_attribute("aria-valuetext")
    expect(tone).to_have_attribute("aria-valuetext", turned, timeout=1000)
    knob_took = time.monotonic() - began

    assert bypass_took < 1.0 and knob_took < 1.0, (bypass_took, knob_took)
    # Each read was the push's: the watching page's clock has not moved since it was stopped.
    assert watching.polls() >= 2
    still = watcher.evaluate("() => Date.now()")
    watching.wait(300)
    assert watcher.evaluate("() => Date.now()") == still
    print(f"pushed: a bypass in {bypass_took * 1000:.0f} ms, a knob in {knob_took * 1000:.0f} ms")
    turning.close()
    watching.close()


def test_the_stream_comes_back_after_the_agent_restarts(browser):  # noqa: F811
    """The agent stops and starts again on its port, with a change made
    meanwhile (the delay bypassed): the page, its poll stopped, opens its
    stream again by itself, reads the rig as it opens (so it shows what it
    missed), and is pushed the next change."""
    from ui_fake import UiRig

    first = Served()
    port = int(first.url.rsplit(":", 1)[1])
    watching = Watching(browser, first, "/")
    delay = watching.page.locator('.desk-unit[data-unit="delay"]')
    watching.page.wait_for_selector(DIAL)
    expect(delay).to_have_attribute("data-on", "true")
    watching.freeze()
    assert len(first.agent.events.streams) == 1
    first.close()  # the agent stops: the stream ends, and the page tries again
    watching.wait(300)

    meanwhile = UiRig()
    meanwhile.bypassed["delay"] = True
    with Served(rig=meanwhile, port=port) as second:
        watching.until(lambda: len(second.agent.events.streams) == 1, timeout=15.0)
        # On the stream's return the page read the rig at once, its poll still stopped.
        expect(delay).to_have_attribute("data-on", "false", timeout=1000)
        assert watching.polls() >= 1
        changer = browser.new_page(viewport=PHONE)
        changer.goto(second.url + "/")
        changer.wait_for_selector(DIAL)
        changer.locator('.desk-unit[data-unit="delay"] .desk-light').click()
        expect(delay).to_have_attribute("data-on", "true", timeout=1000)
        changer.close()
        watching.close()


def test_a_page_in_the_background_gives_its_stream_up_and_takes_it_again(browser, served):  # noqa: F811
    page = browser.new_page(viewport=PHONE)
    page.goto(served.url + "/")
    page.wait_for_selector(DIAL)
    until(lambda: len(served.agent.events.streams) == 1)
    hidden = """(state) => {
      Object.defineProperty(document, 'visibilityState', {configurable: true, get: () => state});
      document.dispatchEvent(new Event('visibilitychange'));
    }"""
    page.evaluate(hidden, "hidden")
    until(lambda: len(served.agent.events.streams) == 0, timeout=3.0)
    page.evaluate(hidden, "visible")
    until(lambda: len(served.agent.events.streams) == 1, timeout=3.0)
    page.close()


@pytest.fixture
def elsewhere(served):  # noqa: F811
    """A page of another site, on another port of this machine, that opens
    the agent's stream itself."""
    target = served.url + "/events"
    html = f"""<!doctype html><title>elsewhere</title>
<script>
  window.said = [];
  const source = new EventSource("{target}");
  source.onopen = () => window.said.push("open");
  source.onmessage = () => window.said.push("message");
  source.addEventListener("changed", () => window.said.push("changed"));
  source.onerror = () => window.said.push("error " + source.readyState);
</script>""".encode()

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(html)))
            self.end_headers()
            self.wfile.write(html)

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_address[1]}/"
    server.shutdown()
    server.server_close()
    thread.join(5)


def test_another_sites_page_cannot_open_the_stream(browser, served, elsewhere):  # noqa: F811
    """Chromium sends the request (its Origin is the other site's) and the
    agent's guard refuses it before the route opens a stream: none is ever
    opened, which a stream opened and then dropped by the browser (it has
    no CORS header to read it by) would not show."""
    opened = []
    real_open = served.agent.events.open
    served.agent.events.open = lambda: opened.append(1) or real_open()
    page = browser.new_page()
    failed = []
    page.on("requestfailed", lambda r: failed.append(r.url))
    page.goto(elsewhere)
    page.wait_for_function("() => window.said.some((s) => s.startsWith('error'))")
    page.wait_for_timeout(1500)  # past the stream's `retry`: a refusal is not tried again
    assert failed == [served.url + "/events"]
    assert page.evaluate("() => window.said") == ["error 2"], "closed for good (readyState 2)"
    assert opened == [] and served.agent.events.streams == set()
    page.close()


def rig_reads(served):  # noqa: F811
    return sum(1 for call in served.rig.calls if call == ("snapshot",))


def test_a_burst_of_pedal_presses_and_changes_costs_a_bounded_number_of_rig_reads(browser):  # noqa: F811
    """Three pages open while, for two seconds each, a footswitch is pressed
    twenty times a second, then a knob is set twenty times a second from
    elsewhere. Each push is read, but: a press (its light) is a read of
    /health alone, so the rig is read only by the pages' second's poll; and
    a change reads the rig at most twice a second a page more, and pages
    reading together share one read of Sushi. Before (#242's review) each
    press and each change was a whole poll, back to back on every page."""
    with Served(save=True, pedals=True) as s:
        pages = []
        for _ in range(3):
            page = browser.new_page(viewport=PHONE)
            page.goto(s.url + "/")
            page.wait_for_selector(DIAL)
            pages.append(page)
        until(lambda: len(s.agent.events.streams) == 3)
        clock = pages[0]

        before, began = rig_reads(s), time.monotonic()
        for _ in range(40):
            s.pedals.press("b")
            clock.wait_for_timeout(50)
        lights = rig_reads(s) - before
        took = time.monotonic() - began
        # The second's poll alone: a page polls once a second, and one more
        # read each is room for a poll at either end.
        assert lights <= len(pages) * (took + 2), (lights, took)

        before, began = rig_reads(s), time.monotonic()
        for n in range(40):
            agent_client.ask(s.url, "POST", "/live/parameter",
                             {"processor": "overdrive", "parameter": "Tone", "value": 0.3 + n * 0.01})
            clock.wait_for_timeout(50)
        changes = rig_reads(s) - before
        took = time.monotonic() - began
        # The poll, and at most two reads a second from pushes, a page.
        assert changes <= len(pages) * (3 * took + 2), (changes, took)
        print(f"rig reads: {lights} over {len(pages)} pages for 40 presses, {changes} for 40 changes")
        # And the last change shows everywhere.
        for page in pages:
            expect(slider(page, "overdrive Tone")).to_have_attribute("aria-valuenow", "69")
        for page in pages:
            page.close()


def test_a_mapped_pedal_swept_reads_the_rig_and_a_footswitch_only_health(browser):  # noqa: F811
    """The expression pedal, once the rig maps it (a volume, here, played
    after the restart the assignment asks for), moves a parameter through
    Sushi's own mapping, with no write of the agent's: its push names "live"
    and the watching page reads the rig. Footswitch B, on nothing, is a light
    only: the page reads /health and not the rig. The watching page's poll is
    stopped, so each read is the push's."""
    with Served(save=True, pedals=True) as s:
        assert agent_client.ask(s.url, "POST", "/rig/midi/assign", {"control": "pedal", "volume": "vocal"})[0] == 200
        assert agent_client.ask(s.url, "POST", "/rig/restart", {})[0] == 200
        until(lambda: any(f.sushi_ccs for f in s.agent._midi_plan.feeds))
        watching = Watching(browser, s, "/")
        watching.page.wait_for_selector(DIAL)
        watching.freeze()
        frozen(watching, seconds=1.5)

        reads = rig_reads(s)
        s.pedals.press("b")
        watching.until(lambda: "health" in watching.asked)
        watching.wait(500)
        assert "live" not in watching.asked and rig_reads(s) == reads, watching.asked

        watching.asked.clear()
        s.pedals.sweep(90)
        watching.until(lambda: "live" in watching.asked)
        # The page has sent /live; the fake agent reads the rig as it answers
        # it, a moment later, so its count is waited for, not read at once.
        try:
            watching.until(lambda: rig_reads(s) > reads, timeout=5.0)
        except AssertionError:
            raise AssertionError(f"the rig read {rig_reads(s)} times 5 s after the page asked /live, "
                                 f"no more than the {reads} before the sweep") from None
        assert rig_reads(s) > reads
        watching.close()


def _live_reads_over(watching, seconds):
    """`/live` and `/health` asked over `seconds` of the page's clock,
    moved a second at a time, each poll's answers waited for."""
    watching.asked.clear()
    for _ in range(seconds):
        watching.page.clock.run_for(1000)
        watching.wait(250)
    return watching.asked.count("live"), watching.asked.count("health")


@pytest.mark.parametrize("stream", ["open", "down"])
def test_with_the_stream_open_live_is_read_every_five_seconds_and_health_every_second(browser, served, stream):  # noqa: F811
    """The rig review of 4 Dec 2026, A3: /live is a full read of Sushi on
    the laptop that plays. With the push stream open the poll reads it
    every 5 s (a push still reads it at once: the tests above); with the
    stream down, every second, as before. /health stays at its second."""
    refuse = (lambda c: c.route("**/events", lambda route: route.abort())) if stream == "down" else None
    watching = Watching(browser, served, "/", before=refuse)
    watching.page.wait_for_selector(DIAL)
    watching.freeze()
    live, health = _live_reads_over(watching, 10)
    assert health >= 9, (live, health)
    if stream == "open":
        assert 1 <= live <= 3, f"every 5 s over 10 s: {live} reads of /live, {health} of /health"
    else:
        assert live >= 9, f"every second with no stream: {live} reads of /live, {health} of /health"
    watching.close()


def test_a_change_at_sushi_that_no_one_pushes_shows_within_five_seconds_with_the_stream_open(browser, served):  # noqa: F811
    """A3's slower path, kept in sight: something outside the agent changes
    Sushi (the delay bypassed at the fake, no push), with the push stream
    open. The page has it by its next read of /live, within 5 s of its
    clock, moved a second at a time; nothing else reads the rig for it.
    The other browser tests push what they change (`Served.push`), as the
    agent does for a pedal or a restart."""
    watching = Watching(browser, served, "/")
    watching.page.wait_for_selector(DIAL)
    delay = watching.page.locator('.desk-unit[data-unit="delay"]')
    expect(delay).to_have_attribute("data-on", "true")
    watching.freeze()
    with served.rig.lock:
        served.rig.bypassed["delay"] = True
    seconds = 0
    while seconds < 5 and delay.get_attribute("data-on") != "false":
        watching.page.clock.run_for(1000)
        seconds += 1
        watching.wait(250)
    # The clock stays where it is: only a read made by then can show it.
    expect(delay).to_have_attribute("data-on", "false", timeout=2000)
    assert "events" not in watching.asked, "the stream stayed open"
    print(f"an unpushed bypass shown after {seconds} s of the page's clock")
    watching.close()


def test_a_change_sent_stays_shown_through_a_poll_that_held_the_rig_read_before_it(browser, served, monkeypatch):  # noqa: F811
    """A3 and the Sender: a control shows the value it sent until a read of
    the rig begun after the agent confirmed it. With /live read every 5 s, a
    poll that reads only /health still holds the /live answer read before
    the change, and the light went back to it for a moment (a phone swipe's
    master was found at its old level so). Here the push the agent makes
    for the change does not come (the stream reconnecting, say), so the
    poll after holds the old read; the light stays as sent, and the next
    read of the rig, within 5 s, has it."""
    watching = Watching(browser, served, "/")
    watching.page.wait_for_selector(DIAL)
    light = watching.page.locator('.desk-unit[data-unit="delay"]')
    expect(light).to_have_attribute("data-on", "true")
    watching.freeze()
    # A read of the rig just made, so the next polls hold it and read none.
    watching.until(lambda: (watching.page.clock.run_for(1000), watching.wait(250), "live" in watching.asked)[-1])
    monkeypatch.setattr(served.agent.events, "publish", lambda what: None)
    watching.asked.clear()
    light.locator(".desk-light").click()
    watching.until(lambda: served.rig.bypassed.get("delay") is True)
    expect(light).to_have_attribute("data-on", "false")
    watching.wait(300)  # the write's answer, as well as the change
    watching.page.clock.run_for(1000)
    watching.until(lambda: "health" in watching.asked)
    watching.wait(300)
    assert "live" not in watching.asked, f"this poll held the read before the change: {watching.asked}"
    expect(light).to_have_attribute("data-on", "false", timeout=100)
    seconds = 1
    while seconds < 6 and "live" not in watching.asked:
        watching.page.clock.run_for(1000)
        seconds += 1
        watching.wait(250)
    assert "live" in watching.asked, "a read of the rig within 5 s"
    watching.wait(300)
    expect(light).to_have_attribute("data-on", "false", timeout=100)
    watching.close()


# An EventSource whose connection stays open with nothing on it after its
# first `hello` (the review of #356): a phone that roamed off the Wi-Fi, an
# agent's laptop gone without closing. The first one made says hello, as
# the agent does on opening; every one after opens and says nothing.
SILENT_STREAM = """
(() => {
  window.__streams = 0;
  class Silent extends EventTarget {
    constructor(url) {
      super();
      this.url = url;
      this.readyState = 0;
      const first = ++window.__streams === 1;
      setTimeout(() => {
        if (this.readyState === 2) return;
        this.readyState = 1;
        this.dispatchEvent(new Event('open'));
        if (first) this.dispatchEvent(new MessageEvent('hello', {data: '{"seq": 0}'}));
      }, 0);
    }
    close() { this.readyState = 2; }
  }
  Silent.CONNECTING = 0; Silent.OPEN = 1; Silent.CLOSED = 2;
  window.EventSource = Silent;
})();
"""


def test_a_stream_left_open_with_nothing_on_it_is_given_up_after_thirty_polls_and_live_read_every_second(browser, served):  # noqa: F811
    """The review of #356: "streaming" was the EventSource's OPEN alone, so
    a stream gone quiet without closing (not even the agent's `heartbeat`
    event on it) held the page at a read of /live every 5 s for as long as
    it stayed so. Heard on (its hello) it is read every 5 s; 30
    polls of the page's clock with nothing on it, the stream is opened again,
    and while the new one says nothing /live is read every second
    (`R.STREAM_QUIET_POLLS`)."""
    watching = Watching(browser, served, "/", before=lambda c: c.add_init_script(SILENT_STREAM))
    watching.page.wait_for_selector(DIAL)
    watching.freeze()
    assert watching.page.evaluate("() => window.__streams") == 1
    live, health = _live_reads_over(watching, 20)
    assert live <= 6, f"heard on: every 5 s, {live} reads of /live in 20 s"
    _live_reads_over(watching, 12)  # past thirty polls since its hello
    assert watching.page.evaluate("() => window.__streams") == 2, "opened again"
    live, health = _live_reads_over(watching, 10)
    assert live >= 9, f"the new one silent: every second, {live} reads of /live in 10 s"
    watching.close()


def test_a_change_before_the_stream_first_opens_is_read_as_it_opens(browser, served):  # noqa: F811
    """The review of #356: the stream's first open did not read the rig, so
    a change made after the page's first read of /live and before the
    stream was there (nothing to push it to) waited for the next read, 5 s
    on. The stream is held back until the page has drawn and its clock is
    stopped; the delay bypassed at the fake meanwhile, unpushed. As the
    stream opens, the page reads the rig."""
    held = []
    watching = Watching(browser, served, "/", before=lambda c: c.route("**/events", lambda route: held.append(route)))
    watching.page.wait_for_selector(DIAL)
    delay = watching.page.locator('.desk-unit[data-unit="delay"]')
    expect(delay).to_have_attribute("data-on", "true")
    watching.freeze()
    assert len(held) == 1 and served.agent.events.streams == set()
    with served.rig.lock:
        served.rig.bypassed["delay"] = True
    held[0].continue_()
    watching.until(lambda: len(served.agent.events.streams) == 1)
    # The clock stays where it is: only the open's read can show it.
    expect(delay).to_have_attribute("data-on", "false", timeout=2000)
    assert "live" in watching.asked
    watching.close()


# The page's EventSource, counted as it is made (the browser's own).
COUNTED_STREAM = """
(() => {
  window.__streams = 0;
  const Real = window.EventSource;
  class Counted extends Real {
    constructor(url, opts) { super(url, opts); window.__streams += 1; }
  }
  window.EventSource = Counted;
})();
"""


def test_a_quiet_stream_that_is_fine_is_kept_by_its_heartbeats(browser, served, monkeypatch):  # noqa: F811
    """The review of #356: the agent's heartbeat is a named event, so a
    quiet stream that is fine is heard on, kept past 30 polls and never
    opened again, and /live stays at every 5 s. The heartbeat every second
    of real time here (`HEARTBEAT`, events.py; 15 s on the rig), the page's
    40 polls moved over some 10 s; nothing changes meanwhile."""
    from sushi_rig import events as events_module

    monkeypatch.setattr(events_module, "HEARTBEAT", 1.0)
    watching = Watching(browser, served, "/", before=lambda c: c.add_init_script(COUNTED_STREAM))
    watching.page.wait_for_selector(DIAL)
    watching.freeze()
    live, health = _live_reads_over(watching, 40)
    assert watching.page.evaluate("() => window.__streams") == 1, "never opened again"
    assert len(served.agent.events.streams) == 1
    assert health >= 36 and live <= 10, f"every 5 s over 40 polls: {live} reads of /live, {health} of /health"
    watching.close()
