**Flaky desk tests: a test's route handlers end with it, its waits let
Playwright deliver what it holds, and the visualiser's clock is paused
as it is installed.** *A route handler waited on by sleeping
(#366's CI run).* A test's route handler runs only inside a Playwright
call, and `until` only sleeps: when the key press returned before the
move reached the route, the move never reached the agent ("not within the
time"). The held-undo test, whose condition a handler fills, waits with
`pumped_until`; the activity test beside it waits with the desk chain's
`expect` on the line, which pumps Playwright too. The failed test's page stayed
open on the module's browser and its held handler ran in the next test
against the closed server (`Route.fetch: connect ECONNREFUSED`): conftest
now unroutes and closes every context a browser test left open. Shown
with the move's fetch delayed 300 ms in the page: `until` fails as CI did,
`pumped_until` passes, and a test failing so fails the next with CI's
error 3 of 3 without the fixture (Playwright 1.65.3) and 0 of 3 with it
(1.65.3 and 1.66.0 each). *(2026-12-17)* #371's CI run (3.13) failed the
same pair on a branch without this fix, and two more ways a test's
handlers outlive it were found. A handler still inside its `route.fetch`
when a test that passed closed its page raised "Route.fetch: Request
context disposed" in the next test's first call: every close of a page or
a context in a browser test now ends its handlers first, their errors
ignored, however the test closes it. `test_ui_pages_end.py` holds both
ends, each failing without its part (the closed page's 2 of 2, the page
left open 3 of 3 with CI's ECONNREFUSED). And `until` itself slept: nine
waits on what `page.on("request")` records (`posts`, `calls`, `adds`), and
about 25 asserts that read such a list straight after an `until` on the
agent's state, could miss a request the agent already had. Each `until`
of the UI tests (test_ui.py's, test_ui_desk.py's, test_ui_setlists.py's,
test_ui_undo.py's) now pauses with `ui_wait.moment`: in a browser test
with a page still open it waits in that page, so Playwright delivers what
it holds, and sends no request; otherwise it sleeps, as before. Its limit,
message and 50 ms pause are unchanged. Shown with the move's and the
restart's POST each sent 300 ms late: the old `until` fails both 2 of 2,
the new one passes both 2 of 2 (the restart's later `assert sent == [{},
{"discard": True}]` included). *(2026-12-17)* Review: the close's wrap
asked a context `is_closed()`, which Playwright has only from 1.59, and
pyproject allows 1.49; a context now counts as closed, where it cannot
say, once its browser no longer lists it. The floor stays where it is,
for a test helper's three lines; nothing has been run on 1.49 to 1.58,
so whether the rest of the suite needs a newer one is not known. The wraps are put on
for the session, not each test, so a module-scoped fixture's page or
context, closed after a test's patches are undone, ends its handlers too.
`moment` in a page that closes during its pause sleeps the rest of it.
`test_ui_pages_end.py` gains a test for each, each failing without its
part: a context closed while a handler of its page's or its own is in
`route.fetch` (the next call raised "Request context disposed"), a
context closed twice with `is_closed` taken away (AttributeError), a
request list filled after the call that caused it returned, waited for
with `until` (fails when `moment` only sleeps), a page that closes itself
during a `moment` (TargetClosedError), and the closes a module-scoped
fixture sees at its setup (unwrapped when patched per test).
*(2026-12-19)* *The visualiser's idle time counted the wall's.*
`test_the_idle_time_is_set_from_the_page` failed on #385's CI run (3.11,
68 minutes) with `due` 1 after 3.9 s of a 4 s idle time. Its fake clock
was installed and never paused, and an installed clock runs on with the
wall between a test's calls, so the time the runner took between the
Enter that set the idle time and the `advance` counted too. With 0.3 s
of real sleep there it failed 2 of 3, and with 0.4 or 0.6 s 3 of 3,
always `assert 1 == 0` on that line; the two other tests that count up to
an idle time (`test_it_starts_after_the_idle_time_...` and
`test_input_keeps_it_away`) failed the same way with 0.6 s. The clock
is now paused as it is installed, before the page loads (`VPage`), so
the wall's time is counted nowhere, from the page's load on (the last
input's time starts there); pausing it only once the page was up left
the time before that counted, and 2.5 s of it failed the idle test 3 of
3 in review. The three pass with the 0.6 s added (3 of 3), and every
clock test of the module passes (the random-order test no longer pauses
it itself). `test_the_idle_count_is_the_tests_not_the_walls` sleeps
3.5 s after the page is up, before any input, and 0.6 s between an input
and the `advance`: it fails 3 of 3 (`assert 1 == 0`) without the pause at
install. Not reproduced by load alone here (6 busy loops on 4 CPUs, the
old tests passing 10 of 10). *(2026-12-19)*

*A route's handler waited on by sleeping.* Playwright runs a test's route
and event handlers only inside its own calls, so `until`, which sleeps,
never lets one run. Of the UI tests' waits on what a handler records (an
AST search of every `until` for a name or attribute a handler changes),
nine already pumped as they waited (`settled`) and one did not:
`test_where_undo_must_ask_its_key_asks_and_a_second_press_answers` waited
for the second press's POST with `until`, which holds only if the click
returns after the POST has reached the handler. With that POST sent
300 ms after the click it timed out; with `pumped_until` it passed (3 of
3), and 20 runs of 20 under 4 busy loops. *(2026-12-09)*

*A profile arriving under a drag.*
`test_a_profile_arriving_under_a_drag_waits_for_the_drag_to_end` in
`test_ui_desk_ported_tabs.py` read the overdrive's plain names once after
waiting only for them not to be the profile's, which none would satisfy
too; it now waits for them to be drawn first. No failure of that one has
been seen, so this is a guard, not a fix shown failing. Its sibling in
`test_ui_desk_ported.py`, which failed so on #328's and #362's CI runs, has
master's fix (#488), the profile's names written in the test. *(2026-12-11)*
