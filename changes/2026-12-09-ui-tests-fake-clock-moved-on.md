**UI tests: the page's fake clock moved on without cutting off what it
asked (#340's CI run).** Playwright's fake clock fakes the page's timers
and `performance.now`, and the page times each GET by them
(`R.requestTimeout`: a timer that aborts it; /health said slow past
`R.HEALTH_SLOW_MS`). A test that moved the clock on by a minute in one
jump, with a GET of the page's in flight in real time, aborted it: "Record:
not answering" took the message line where "Not opened" should have
stayed, though nothing was slow. `run_clock` (test_ui.py) now moves the
clock a second at a time and lets every fetch with a limit come back
before each step (`count_fetches`, added wherever the clock is installed;
`fetches_settled`); `fast_forward` settles before and after its one jump;
`advance` uses `run_clock`; every jump in the UI tests goes through them.
A write has no limit, so it is not waited for. The visualiser's test page
pauses its clock once loaded, as its docstring said it ran, so the real
time between steps does not count towards a restart's 60 s ceiling. The
limits themselves are unchanged. With the recorder slowed to 1.5 s, a
plain 60 s jump put "Record: not answering" on the line in every run (3
of 3 on the earlier limits, again on the current ones); through
`run_clock`, never (3 of 3, with and without the delay). On the earlier
limits the jump alone also said "Agent: not answering" (3 of 3). The
three tests that jump furthest, 20 runs under 4 busy loops: 60 of 60
passed, before and after the current limits came in. The visualiser's
128 tests take no longer than before. After review: the push tests'
pause was given milliseconds where Playwright's Python clock takes
seconds, which moved the clock some 57,000 years and fired every timer the
page had; it is now a millisecond on, with the page's fetches let come
back first. A fetch is counted where it has a signal, the visualiser's tap
(a POST) among them. desk-b2's tests of Slow from 4 s (a push's /health, a
held /live) and of Mute all's "Not confirmed" at 15 s timed the page by
the wall clock (under 7 s; 14 to 19 s), which a loaded runner stretches;
they run on the paused fake clock (`desk_page(clock=True)`) and check the
page's own times (not Slow at 3.9 s, Slow by 6.9; Sending at 14 s, Not
confirmed by 15.5), each failing on the page code before #345's
re-review; 20 runs of the three under 4 busy loops, 60 of 60. Merged
with the desk stack (26 Dec), two of those tests met its changes to the
page and keep both: the Slow test pushes first, as a push now reads /live
at once (A3); and since "Not confirmed" now goes once a poll begun after
it reads the agent (#345's nit), the Mute all test holds /health from 12 s
of the page's time, as the stack's own version did, and runs the clock on
until the next poll clears the line. 10 runs of each under 4 busy loops, 20
of 20. **Not run**: CI. *(2026-12-09)*
