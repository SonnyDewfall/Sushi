**Flaky desk tests: values read once from a page that redraws.** *A
profile on another plugin of the same name (#328's CI run).*
`test_a_rig_with_the_same_names_and_another_plugin_gets_that_plugins_profile_on_the_desk`
took what the delay should show from the overdrive's dial names, read
once (`all_inner_texts`) right after the rig changed. A page that has
seen another rig holds every unit back until that rig's plugins are
read, so both units are empty for a moment, then drawn together; read
in that moment, the names were none, and once the moment was over the
delay's Drive, Level and Tone never matched them (CI: "expected [] ...
14 x resolved to 3 elements"). The names are now read before the change,
once drawn, and both units are waited for to show them after it.
Reproduced by holding the first plugins read after the change back for
a second and taking the names inside that moment: the old test failed
as on CI (by rig name and by start time); the new one passed 3 runs of
3. 20 runs of the old test and 20 of the new under 4 busy loops: 60 of
60 passed each (the old one failed once of 3 here on a cold first
run). *(2026-12-09)* The same read failed on #362's CI run (by start
time, on 3.11), on a branch without this fix. Its sibling in
`test_ui_desk_ported_tabs.py`, a profile arriving under a drag, read the
overdrive's plain names once after waiting only for them not to be the
profile's, which none would satisfy too; it now waits for them to be drawn
first. No failure of that one has been seen, so this is a guard, not a fix
shown failing. *(2026-12-11)* *A route handler waited on by sleeping
(#366's CI run).* A test's route handler runs only inside a Playwright
call, and `until` only sleeps: when the key press returned before the
move reached the route, the move never reached the agent ("not within the
time"). The activity test and the held-undo test, whose conditions a
handler fills, wait with `pumped_until`. The failed test's page stayed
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

*A read held, then answered 503, let through as it came.*
`test_a_stale_press_whose_read_fails_says_so_sends_nothing_and_the_key_comes_back`
held the page's reads of /undo in a route, stopped holding, then answered
those held 503. The press's own read reaches the route only while
Playwright is pumped, which can be after the click has returned; one that
came after the holding stopped went through to the agent, was answered
as Sushi would, and the drag was undone ("Undone: pedal", once in a full
run). Each read held is now answered 503 until the press is over, and
only then are reads let go. With the page's read of /undo sent 300 ms
after the click, the old test failed 2 runs of 2 and the new one passed
3 of 3; 20 runs of 20 under 4 busy loops. The other two tests that hold
these reads let them through (`fallback`), as a late one goes anyway, so
they have no such race. *(2026-12-09)*

`test_ui_desk.py`'s
`test_a_dial_dragged_neither_flickers_undo_nor_reads_it_until_it_rests`
dragged a dial 24 steps 40 ms apart on the real clock and asserted no GET
/undo until the drag ended. The page reads it once its writes have paused
150 ms (UNDO_READ_MS), and on a loaded runner the drag paused that long
between two steps, the test's own or a write answered late, so the page
read, as it should for a pause; a late write also let the sender fold
steps together, under the 18 writes asked for. With every sixth write
answered 0.25 s late, the old test failed 3 runs of 3 (twice "no read
while the dial moves", once 16 writes). The page's clock is now
Playwright's, paused, and moved on 40 ms a step once that step's write
has landed and been read, so a pause is the page's own, never the
runner's. The new test passed 3 of 3 with the late writes, 30 of 30 under
4 busy loops, and the file 44 of 44; it fails with UNDO_READ_MS at 0 or
30, a read once a write. **Not decided here**: a write in flight for more
than 150 ms lets the page read /undo mid-drag on the rig too, since the
pause is timed from the last write landed, not from the last write sent;
that is the page's choice, left as it is. *(2026-12-11)*

From the review of the PR: on the paused clock no poll fell inside the
drag. The last poll before it set its next 1000 ms on at a frozen
instant, and the drag is 960 ms, so the poll's own guard, that it reads
/undo only once the writes have paused (`readsUndo`), was tested nowhere.
The test now moves the clock until a poll has run and ended, then 500 ms,
so the next poll falls mid-drag, and asserts that one did. With that
guard taken out of the page, the test fails 5 runs of 5 ("no read while
the dial moves"); as the page is, it passed 3 of 3, 3 of 3 with every
sixth write 0.25 s late, 30 of 30 under 4 busy loops, and the file 44 of
44. *(2026-12-11)*

The meters' "about ten reads a second" in
`test_ui_desk_ported_blend_meters.py`, the desk's port of
`test_ui_broken_meters.py`'s
`test_the_meters_are_read_only_while_a_take_runs_on_the_stage_and_cost_nothing_after`,
counted every read from the take's start over a `wait_for_timeout(1000)`,
the flake fixed on master in the original (14 in a run here, where the
claim is 5 to 12). It now counts as master's does: the reads that start
in one second of the page's own clock, by resource timing, bounds
unchanged. With this thread held 0.5 s behind the page, the old count
was 15 (2 of 2) and the new one passed 2 of 2; 20 of 20 under 4 busy
loops. **For the next merge of master into this stack**: master changed
that test in `test_ui_broken_meters.py`, which the desk removed from it;
keep the removal, since the port here carries the change. *(2026-12-11)*

The stale press whose read fails, again: it failed once in 17 on a desk
branch without the change above, "Undone: pedal" for "Sushi not
answering". The path there is the one that change closes: the cuff's
write landed in the page after the test had let reads go, and the read
the press then asked for was a real one. With the agent answering the
cuff's write 0.3 s after making it, the test as it was failed 3 runs of
3 with those words; as it is now, it passed 6 of 6 with the write 0.15,
0.3 and 0.6 s late, and 20 of 20 under 4 busy loops. Nothing more to
change: a branch with the flake takes the fix by merging this one.
*(2026-12-11)*
