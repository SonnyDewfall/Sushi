"""Old tests of the takes (#189), from test_ui_takes.py, ported to the desk
at the switch (the UI plan of 2 Dec 2026, its pull request 14): Record on
the desk's left column, the Takes tab in the panel, and what a stop says
on the message line, its title and the Messages list.

Chromium against a real agent over the fake of `ui_fake.py` with a recorder
(`Served(record=True)`), whose takes are real folders in a temporary
checkout. The file manager's opener is a stand-in; nothing here opens a
folder on a desktop. The 15 s a notice that worked stays is passed on
Playwright's fake clock, paused once the page has loaded, so it moves only
as a test moves it. tool/tests/REPLACED-TESTS.md lists each test beside the
one it came from.
"""

from __future__ import annotations

import re

import pytest

pytest.importorskip("aiohttp")

from test_ui import FIRST, TAKE_DAY, browser, count_fetches, expect, record_served, run_clock  # noqa: E402,F401
from test_ui_desk import LONG_ARM_MS, until  # noqa: E402
from test_ui_desk_phone import assert_fits, phone_page  # noqa: E402
from test_ui_rigbin import pause_clock  # noqa: E402

from sushi_rig import agent_client  # noqa: E402


class DeskPage:
    """`#desk` over `served`, every request it made by path, and the
    JavaScript errors it raised (any is a failure); Playwright's clock
    installed before it loads, and paused, where `clock`."""

    def __init__(self, browser, served, width=1280, height=800, clock=False):
        self.asked, self.errors = [], []
        self.page = browser.new_page(viewport={"width": width, "height": height})
        p = self.page
        p.on("pageerror", lambda error: self.errors.append(str(error)))
        p.on("request", lambda r: self.asked.append(r.url[len(served.url):]))
        if clock:
            p.clock.install()
            count_fetches(p)  # a jump of the clock lets them come back (`run_clock`)
        p.add_init_script(f"window.SUSHI_TEST_UNLOCK_MS = {LONG_ARM_MS}; window.SUSHI_TEST_ARM_MS = {LONG_ARM_MS};")
        p.goto(served.url + "/#desk")
        p.evaluate("() => localStorage.setItem('sushi-rig.visualiser', JSON.stringify({ on: false }))")
        p.reload()
        expect(p.locator(".desk-rig-word")).to_have_text(re.compile(r"^Up "))
        expect(p.locator(".desk-rec-state")).to_have_text(re.compile(r"^Ready"))
        if clock:
            pause_clock(p)

    def close(self):
        self.page.close()
        assert self.errors == []


def takes_dir(served):
    return str(served.recorder.takes.resolve())


def rec(p):
    return p.locator(".desk-rec")


def line(p):
    return p.locator(".desk-msg-text")


def msg(p):
    return p.locator(".desk-msg")


def record_and_stop(p):
    rec(p).click()
    expect(rec(p)).to_have_text("Stop")
    expect(p.locator(".desk-rec-state")).to_have_text(re.compile(r"^Recording"))
    rec(p).click()


def messages(p):
    """The Messages list, opened from the message line."""
    p.locator(".desk-msg").click()
    expect(p.locator("#desk-panel")).to_have_attribute("aria-label", "Messages")


def test_neither_screen_asks_for_the_takes(browser, record_served):
    """No GET /takes from a desk, as it opens, while a take starts and
    stops on another page, nor over the polls after; the Takes tab, never
    opened here, is the only thing that reads them."""
    watcher = DeskPage(browser, record_served)
    p = watcher.page
    phone = DeskPage(browser, record_served, width=390, height=844)
    record_and_stop(phone.page)
    expect(line(phone.page)).to_have_text(f"Recorded {FIRST}")
    # The watcher has seen the take start and stop (its /record follows
    # /live), then a few more polls.
    expect(p.locator(".desk-rec-state")).to_have_text(re.compile(r"take 02"))
    polls = watcher.asked.count("/health")
    p.wait_for_function(f"() => performance.getEntriesByType('resource').filter((r) => r.name.endsWith('/health')).length > {polls + 3}")
    assert "/record" in watcher.asked
    assert "/takes" not in watcher.asked and "/takes" not in phone.asked
    phone.close()
    watcher.close()


def test_open_folder_with_no_opener_installed_says_so_and_stays(browser, record_served):
    record_served.recorder.takes.mkdir(parents=True, exist_ok=True)
    record_served.agent.folder_opener = lambda: None
    page = DeskPage(browser, record_served, clock=True)
    p = page.page
    p.locator(".desk-rec-well").click()
    p.locator('#desk-panel [data-key="t:open"]').click()
    expect(line(p)).to_have_text("Not opened")
    expect(msg(p)).to_have_attribute("title", re.compile(re.escape("neither xdg-open nor gio open is installed")))
    expect(msg(p)).to_have_attribute("title", re.compile(re.escape(f"The takes are in {takes_dir(record_served)}")))
    expect(msg(p)).to_have_attribute("data-tone", "bad")
    run_clock(p, 60_000)
    expect(line(p)).to_have_text("Not opened")  # a refusal stays until it is dismissed
    messages(p)
    row = p.locator("#desk-panel .desk-msg-row.standing", has_text="Not opened")
    expect(row).to_have_count(1)
    row.get_by_role("button", name="Dismiss Not opened").click()
    expect(line(p)).not_to_have_text("Not opened")
    expect(p.locator("#desk-panel .desk-msg-row.standing", has_text="Not opened")).to_have_count(0)
    page.close()


def test_a_stop_says_the_take_its_folder_and_its_verdict(browser, record_served):
    page = phone_page(browser, record_served, (390, 844))
    p = page.page
    record_and_stop(p)
    expect(line(p)).to_have_text(f"Recorded {FIRST}")
    expect(msg(p)).to_have_attribute("title", re.compile(r"(^|· )Whole · 5 stems · nothing lost "
                                                         + re.escape(str(record_served.recorder.takes.resolve() / FIRST))
                                                         + "$"))
    # Whole: the line says the take alone, the verdict is in its title, and its tone is ok.
    expect(msg(p)).to_have_attribute("data-tone", "ok")
    assert_fits(p, "after a stop")
    page.close()


def broken_stop(problem):
    def broken(route):
        response = route.fetch()
        body = response.json()
        body["problems"] = [problem]
        route.fulfill(response=response, json=body)
    return broken


def test_a_broken_take_is_flagged_when_it_stops(browser, record_served):
    """The stop's answer as the agent gives it for a take `take check` finds
    problems in (here the recorder's real answer, with a problem added on its
    way to the page): marked bad, with the first problem said."""
    page = phone_page(browser, record_served, (390, 844))
    p = page.page
    p.route("**/record/stop", broken_stop("the recorder lost audio 2 time(s), 10.7 ms in all — the stems are still aligned"))
    record_and_stop(p)
    expect(line(p)).to_have_text(f"Recorded {FIRST}")
    expect(msg(p)).to_have_attribute("data-tone", "bad")
    expect(msg(p)).to_have_attribute("title", re.compile(
        re.escape("1 problem: the recorder lost audio 2 time(s), 10.7 ms in all") + ".*"
        + re.escape(str(record_served.recorder.takes.resolve() / FIRST)) + "$", re.S))
    # The few words the old result said ("1 problem"), whole in Messages.
    messages(p)
    expect(p.locator("#desk-panel .desk-msg-row.standing", has_text=f"Recorded {FIRST}")).to_contain_text("1 problem")
    page.close()


def test_a_whole_takes_result_goes_after_15_s_and_a_broken_ones_stays(browser, record_served):
    page = DeskPage(browser, record_served, clock=True)
    p = page.page
    record_and_stop(p)
    expect(line(p)).to_have_text(f"Recorded {FIRST}")
    expect(msg(p)).to_have_attribute("title", re.compile("Whole · 5 stems · nothing lost"))
    run_clock(p, 14_000)
    expect(line(p)).to_have_text(f"Recorded {FIRST}")
    run_clock(p, 1_500)
    expect(line(p)).not_to_have_text(f"Recorded {FIRST}")
    # A broken take: the same stop, a problem added on its way to the page.
    p.route("**/record/stop", broken_stop("this take was never finished"))
    second = FIRST.replace("take-01", "take-02")
    record_and_stop(p)
    expect(line(p)).to_have_text(f"Recorded {second}")
    expect(msg(p)).to_have_attribute("title", re.compile(re.escape("1 problem: this take was never finished")))
    run_clock(p, 60_000)
    expect(line(p)).to_have_text(f"Recorded {second}")  # a take with problems is never gone unread
    expect(msg(p)).to_have_attribute("data-tone", "bad")
    page.close()
