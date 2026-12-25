**The live-mode arm test waits for the arm to be handled, not only sent.**
`test_a_change_wakes_the_arm_loop_at_once` failed once in a gate on the
buffer's stop. The stand-in link records an arm as it is sent, before the
recorder handles it off the loop, so under load the test could see the
arm, already carrying `live`, before the buffer was let go. The wake was
on time; the read was early. The test now waits for the stop inside the
same second as the arm (the same change as on claude/live-mode-lows, so
the two merge cleanly). Under six busy loops it failed 17 of 120 runs
before and passes all of them after, and it still fails with the wake
taken out. *(2026-12-25)*
