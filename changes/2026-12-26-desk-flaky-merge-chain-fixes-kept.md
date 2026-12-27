**Merging the desk chain and master into the flaky desk tests: five of
this branch's fixes give way to theirs.** The desk chain (#485) and master
since fixed five of the flakes this branch fixed, in the same tests, later
and reviewed. The merges keep their version of each and drop this
branch's:

- the dial dragged without reading Undo (`test_ui_desk.py`): the chain
  holds the page's own reads against every write's landing (#444); this
  branch moved the page's clock 40 ms a step;
- the stale press whose read fails (`test_ui_desk_rest.py`): the chain
  answers every GET /undo 503 from a route registered last (#460); this
  branch answered held reads until the press was over;
- the write whose answer never came (`test_ui_desk_ported_activity.py`):
  the chain waits for the line's "Not confirmed" with `expect`, which
  pumps Playwright; this branch used `pumped_until`. The line's words
  changed in the chain, so this branch's version would fail there;
- the profile on another plugin of the same name
  (`test_ui_desk_ported.py`): master names the profile's three dials and
  waits up to 30 s for GET /profiles (#488); this branch read the names
  off the page once drawn, which can catch the rack drawn unprofiled;
- the meters' reads counted in one second
  (`test_ui_desk_ported_blend_meters.py`, #486): the code was the same on
  both sides, and master's comments are kept.

`2026-12-11-flaky-desk-tests-read-once.md` now describes only what the
branch still carries:

- conftest's close of a test's pages and the end of their route handlers;
- `ui_wait.moment` in each UI test's `until`;
- `test_ui_pages_end.py`;
- the `pumped_until` waits of the two Undo-key tests;
- the drawn names awaited in `test_ui_desk_ported_tabs.py`;
- the visualiser's clock paused at install, with master's count of
  fetches beside it. Master's pause once the page is up goes, as the pause
  at install makes it redundant.

One fix the first merge needed: `test_ui_pages_end.py`'s silent server is
shut down before it is closed, and its thread is waited for. Closed alone,
the socket went on listening, held by its thread's `accept`. With the
chain's desk tests after it, a page then failed to load from
`page_files_origin` (net::ERR_SOCKET_NOT_CONNECTED), in five runs of six.
*(2026-12-26)*
