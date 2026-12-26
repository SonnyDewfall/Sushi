**A reaper's own child is stopped on its own time in the test of it.** The
test that `stop_group` with no poll leaves a reaper's own child its exit
status failed under load in two ways. SIGINT could reach the child while
Python was still starting, which ends it with 1 rather than the signal, and
a child slow to exit was looked at after a fixed 0.3 s grace, while still
running. The child now says when it is past its start before it is
signalled, and the step lasts until `stop_group`'s own look at the group
finds the child a zombie, so the test shows it was not reaped by that tick
or any before it, however long its exit takes. That ends the step early,
so a second stop, on the zombie, then runs a whole step out and is shown
to leave it unreaped at every tick and at the step's end, with no timing
involved. Nothing in the tool changed. *(2026-12-26)*
