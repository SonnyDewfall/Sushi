**Merging the desk chain into the flaky desk tests: three of this branch's
fixes give way to the chain's own.** The desk chain (#485) fixed three of
the flakes this branch fixed, in the same tests, later and reviewed. The
merge keeps the chain's version of each and drops this branch's:

- the dial dragged without reading Undo (`test_ui_desk.py`): the chain
  holds the page's own reads against every write's landing (#444); this
  branch moved the page's clock 40 ms a step;
- the stale press whose read fails (`test_ui_desk_rest.py`): the chain
  answers every GET /undo 503 from a route registered last (#460); this
  branch answered held reads until the press was over;
- the write whose answer never came (`test_ui_desk_ported_activity.py`):
  the chain waits for the line's "Not confirmed" with `expect`, which
  pumps Playwright; this branch used `pumped_until`. The line's words
  changed in the chain, so this branch's version would fail there.

2026-12-11-flaky-desk-tests-read-once.md still describes this branch's versions of
those three. The rest of the branch is kept as it was:

- conftest's close of a test's pages and the end of their route handlers;
- `ui_wait.moment` in each UI test's `until`;
- `test_ui_pages_end.py`;
- the `pumped_until` waits of the two Undo-key tests;
- the profile tests' names read once drawn;
- the meters counted by the page's clock;
- the visualiser's clock paused at install. *(2026-12-26)*
