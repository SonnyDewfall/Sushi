**UI tests: pausing the page's fake clock no longer races it, nor a pedal sweep its rig read.** The push
tests' `freeze` read the page's `Date.now()` and then asked Playwright to
pause the clock a millisecond after it. The two are separate calls, and the
page's clock runs on between them. Under load it ran past that millisecond,
and `pause_at` refused with "Cannot fast-forward to the past". That is how
test_ui_push's pedal-sweep test failed in a browser run. `pause_ahead`, in
test_ui.py, reads the time and asks for the pause in one place. If
Playwright refuses for that reason, it reads the time again and asks again,
up to 50 times. Any other error is raised as before. So a pause is never
further on than its margin from a moment the page saw, which is what every
test's timing assumed.

The four pauses that read the time this way now go through it, each with
its own margin: the push tests' 1 ms, and a second for `desk_page(clock=True)`,
the visualiser's paused page and test_ui_rigbin's `pause_clock`. The first
three came with the fake-clock work (#348). test_ui_rigbin's is older and
had the same race, though a second's margin makes it rare.

Measured with the pedal-sweep test repeated 30 times under 8 busy loops.
Before the fix, the race failed 7 of 30 in one run and 3 of 30 in another.
The first run's 4 other failures were not logged.
After it, none of 30 failed that way, and every push test repeated 5 times
under the same load passed, 65 of 65.

The same test had a second race. It checked the fake agent's count of rig
reads straight after the page had sent its /live request, but the agent
counts the read as it answers, a moment later, so the assertion sometimes
saw the old count. It failed 1 of 30 in the logged run before the clock fix,
and 1 of 30 after. The test now waits up to 5 s for the count to pass the
one before the sweep, and fails at that limit naming both counts. The claim
is the same `>`. With both fixes, the pedal-sweep test repeated 30 times
under 8 busy loops failed neither way: 30 of 30. **Not run**: CI.
*(2026-12-26)*
