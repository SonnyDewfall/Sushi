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

Chromium against a real agent over the stand-in rig (`ui_fake`).
"""

from __future__ import annotations

import socket
import threading
import time

import pytest

pytest.importorskip("aiohttp")

from conftest import end_contexts_left_open  # noqa: E402
from test_ui import Page, browser  # noqa: E402,F401
from ui_fake import Served  # noqa: E402


def silent_server():
    """A socket that takes connections and never answers: a fetch to it
    waits until it is given up."""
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

    threading.Thread(target=take, daemon=True).start()
    return sock, taken


def next_tests_first_call(browser):
    """What the next test does first: a page of its own."""
    page = browser.new_page()
    page.close()


def test_a_page_closed_while_its_route_handler_fetches_leaves_nothing_to_the_next_test(browser):
    sock, taken = silent_server()
    port = sock.getsockname()[1]
    try:
        with Served() as s:
            page = Page(browser, s.url + "/#desk")
            p = page.page
            fetching = []

            def onwards(route):
                fetching.append(route.request.url)
                route.fetch(url=f"http://127.0.0.1:{port}/never", timeout=0)

            p.route("**/onwards", onwards)
            p.evaluate("() => { fetch('/onwards').catch(() => {}); }")
            deadline = time.monotonic() + 10
            while not fetching:  # the handler runs only while Playwright is pumped
                assert time.monotonic() < deadline, "the handler never ran"
                p.wait_for_timeout(20)
            page.close()
        next_tests_first_call(browser)
    finally:
        sock.close()
        for conn in taken:
            conn.close()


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
