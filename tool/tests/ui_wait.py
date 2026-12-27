"""A browser test's waits let Playwright deliver what it holds.

Playwright's sync API runs a test's route handlers and its `page.on`
handlers (a `page.on("request")` list, say) only inside a Playwright call.
A wait that only sleeps delivers nothing: once a click has returned before
its request's event came, a handler never ran while the test waited, and
the test failed "not within the time" (#366's and #371's CI runs), or read
a request list the agent had already answered but the test had not yet
been told of.

`moment` is the waits' one pause. In a browser test with a page still open
it waits in that page (`wait_for_timeout`), which sends no request: the
handlers of every page on the connection run meanwhile. Otherwise it
sleeps, as before. conftest's `_a_browser_tests_pages_end_with_it` names the
test's browser (`BROWSERS`) while the test runs.
"""

from __future__ import annotations

import threading
import time

# The browser of the browser test now running, if any (set by conftest).
BROWSERS: list = []


def open_page():
    """A page still open on the running test's browser, or None."""
    for browser in BROWSERS:
        for context in browser.contexts:
            for page in context.pages:
                if not page.is_closed():
                    return page
    return None


def moment(seconds: float = 0.05) -> None:
    """Pause `seconds`: in a page still open, where there is one and this is
    the thread Playwright runs in, so its handlers run; otherwise asleep.
    A page that closes during the pause ends its wait (TargetClosedError):
    the rest of the pause is slept."""
    page = open_page() if threading.current_thread() is threading.main_thread() else None
    if page is None:
        time.sleep(seconds)
        return
    from playwright.sync_api import Error

    end = time.monotonic() + seconds
    try:
        page.wait_for_timeout(seconds * 1000)
    except Error:
        if not page.is_closed():
            raise
        time.sleep(max(0.0, end - time.monotonic()))
