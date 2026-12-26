**The reaper's own child in its test hears SIGINT as the rig's children do.**
The test that `stop_group` with no poll leaves a reaper's own child its exit
status still failed after #484. All four failures came from one lane's
gates, which were started as a script's background job. A non-interactive
shell's `&` starts the job with SIGINT ignored, "ignored" survives exec,
and the test's child was a plain Popen, so it ignored SIGINT too. The stop
then rightly went no further than a step every member ignores
(`group_ignores`), and returned False in a few milliseconds: "its tick saw
the child a zombie". Before #484 the same cause read "not waited for behind
its Popen", which had been taken for load. Started this way, the failure is
certain: 1 in 1 as a `bash -c '… &'` job, and none in 15 runs under four
busy loops or 150 runs beside a gate run normally, nor in three gate-order
runs at once.

The tool was right, and the test's premise was wrong. The child is now
started as the rig starts its own, with `stop_signals_preexec()` (#236),
which puts SIGINT back to its default where this process ignores it. The
test runs both ways, with this process hearing SIGINT and ignoring it, and
checks that its child hears it. Without the preexec the ignored case fails
every time. With it, both cases still fail on reaping at a step's end with
no poll ("a step run out reaped it") and on reaping at each tick with no
poll ("not waited for behind its Popen").

For the rig, nothing changes: the children it starts and stops already have
the preexec. A test that starts a child it means to stop with SIGINT needs
it too, or it stops working when the suite is run as a background job.
*(2026-12-26)*
