"""A browser test's route handlers end with its pages (conftest's
`_a_browser_tests_pages_end_with_it`), so nothing one test routed runs in
the next.

Playwright's sync API runs a route handler only inside a Playwright call.
A handler still waiting when its test ended (its event held, or inside a
`route.fetch`) ran in the next test's first call, and what it raised was
that test's failure: "Route.fetch: connect ECONNREFUSED" against the
closed agent of a test that had failed (#366's and #371's CI runs), or
"Route.fetch: Request context disposed" after a test that had passed and
closed its page. Each test here ends a page as a test does, then makes the
next test's first call, `browser.new_page`, in the same test.

And a browser test's waits pause in an open page (`ui_wait.moment`), so
what Playwright holds is delivered while the test waits.

Chromium against a real agent over the stand-in rig (`ui_fake`).
"""

from __future__ import annotations

import socket
import threading
import time

import pytest
import ui_wait

pytest.importorskip("aiohttp")

from conftest import end_contexts_left_open  # noqa: E402
from test_ui import Page, browser, until  # noqa: E402,F401
from ui_fake import Served  # noqa: E402


def silent_server():
    """A socket that takes connections and never answers: a fetch to it
    waits until it is given up. And `end`, which closes it and what it
    took."""
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    sock.listen(8)
    taken = []

    def take():
        while True:
            try:
                taken.append(sock.accept()[0])
            except OSError:
                return

    taker = threading.Thread(target=take, daemon=True)
    taker.start()

    def end():
        """Shut the socket down before closing it. Closed alone, it went on
        listening (Linux): its thread's `accept` held it, and both stayed
        for the rest of the session. So left, a later module's pages failed
        to load from conftest's `page_files_origin`
        (net::ERR_SOCKET_NOT_CONNECTED) in five runs of six; shut down, in
        none of three."""
        sock.shutdown(socket.SHUT_RDWR)  # ends the thread's accept
        sock.close()
        taker.join(10)
        assert not taker.is_alive(), "the silent server's thread did not end"
        for conn in taken:
            conn.close()

    return sock, end


def next_tests_first_call(browser):
    """What the next test does first: a page of its own."""
    page = browser.new_page()
    page.close()


def fetching_forever(routed, port):
    """Route `routed`'s requests for /onwards into a fetch to `port`, which
    never answers; what is routed so far."""
    fetching = []

    def onwards(route):
        fetching.append(route.request.url)
        route.fetch(url=f"http://127.0.0.1:{port}/never", timeout=0)

    routed.route("**/onwards", onwards)
    return fetching


def test_a_page_closed_while_its_route_handler_fetches_leaves_nothing_to_the_next_test(browser):
    sock, end = silent_server()
    port = sock.getsockname()[1]
    try:
        with Served() as s:
            page = Page(browser, s.url + "/#desk")
            p = page.page
            fetching = fetching_forever(p, port)
            p.evaluate("() => { fetch('/onwards').catch(() => {}); }")
            deadline = time.monotonic() + 10
            while not fetching:  # the handler runs only while Playwright is pumped
                assert time.monotonic() < deadline, "the handler never ran"
                p.wait_for_timeout(20)
            page.close()
        next_tests_first_call(browser)
    finally:
        end()


def test_a_page_left_open_with_a_route_event_held_ends_with_its_test(browser):
    """As a test that fails before its `page.close()`: its page left open, a
    request routed after its last Playwright call (so the handler has not
    run), its agent closed. What the fixture does once the test is over
    (`end_contexts_left_open`) ends it, and the next test's first call
    raises nothing."""
    before = set(browser.contexts)
    with Served() as s:
        p = browser.new_page()
        p.goto(s.url + "/#desk")
        p.route("**/onwards", lambda route: route.fetch())
        p.evaluate("() => { setTimeout(() => fetch('/onwards').catch(() => {}), 200); }")
    time.sleep(0.6)  # the request routed against a closed agent, its event held
    end_contexts_left_open(browser, before)
    next_tests_first_call(browser)
    assert p.is_closed()


@pytest.mark.parametrize("routed_by", ["page", "context"])
def test_a_context_closed_while_a_route_handler_fetches_leaves_nothing_to_the_next_test(browser, routed_by):
    """Its context closed, not its page (as `end_contexts_left_open` does,
    and a test that made a context of its own): the handlers of its pages,
    and its own, are ended first."""
    sock, end = silent_server()
    port = sock.getsockname()[1]
    try:
        with Served() as s:
            context = browser.new_context()
            p = context.new_page()
            p.goto(s.url + "/#desk")
            fetching = fetching_forever(p if routed_by == "page" else context, port)
            p.evaluate("() => { fetch('/onwards').catch(() => {}); }")
            deadline = time.monotonic() + 10
            while not fetching:
                assert time.monotonic() < deadline, "the handler never ran"
                p.wait_for_timeout(20)
            context.close()
        next_tests_first_call(browser)
    finally:
        end()


def test_a_context_closes_where_playwright_cannot_say_a_context_is_closed(browser, monkeypatch):
    """`BrowserContext.is_closed` is Playwright 1.59's; pyproject allows
    1.49. A close, and a second close, still end the handlers without it."""
    from playwright.sync_api import BrowserContext

    monkeypatch.delattr(BrowserContext, "is_closed")
    context = browser.new_context()
    context.new_page().route("**/onwards", lambda route: route.abort())
    context.route("**/onwards", lambda route: route.abort())
    context.close()
    context.close()
    assert context not in browser.contexts


def test_a_wait_lets_playwright_fill_a_request_list(browser):
    """A request made after the test's last Playwright call (as a click's,
    once the click has returned): its event is held until the next call.
    `until` pauses in the open page, so the list fills while it waits; a
    wait that only slept never delivered it."""
    with Served() as s:
        page = Page(browser, s.url + "/#desk")
        p = page.page
        asked = []
        p.on("request", lambda request: asked.append(request.url) if request.url.endswith("/later") else None)
        p.evaluate("() => { setTimeout(() => fetch('/later').catch(() => {}), 100); }")
        time.sleep(0.4)  # the request made, its event held
        until(lambda: asked, timeout=2)
        page.close()


def test_a_wait_in_a_page_that_closes_meanwhile_sleeps_the_rest(browser):
    p = browser.new_page()
    p.evaluate("() => { setTimeout(() => window.close(), 100); }")
    start = time.monotonic()
    ui_wait.moment(1.0)
    assert time.monotonic() - start >= 1.0
    assert p.is_closed()


@pytest.fixture(scope="module")
def closes_as_a_module_fixture_sees_them():
    """Whether a page's and a context's close end their handlers, as a
    module-scoped fixture sees them at its setup: one is set up before each
    test's own fixtures and torn down after them, where it closes what it
    opened."""
    from playwright.sync_api import BrowserContext
    from playwright.sync_api import Page as PlaywrightPage

    return [getattr(PlaywrightPage.close, "ends_routes_first", False),
            getattr(BrowserContext.close, "ends_routes_first", False)]


def test_a_module_s_own_pages_end_their_handlers_when_they_close(browser, closes_as_a_module_fixture_sees_them):
    assert closes_as_a_module_fixture_sees_them == [True, True]
