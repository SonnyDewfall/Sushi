**A flaky tuner test: its own waits ran the reader's lease out.**
`test_a_save_or_any_command_but_a_start_stop_or_switch_leaves_the_reader_reading`
failed now and then in a full run and passed alone. It asks GET /tuner
once, on the test's 0.4 s lease (`TUNER_LEASE_S`, shortened for the
tests), and then waits: for two reads, 0.25 s inside a save, for the
restart to begin. On a slow thread those waits passed the lease, the
reader stopped and closed its connection, and the next ask started it
again and said "starting": seen inside the save, with the connection
closed though nothing had closed it, and in place of "busy" at the
restart, where the close the test waited for was then the lease's and not
the restart's. A third failure was the test's own: after the restart it
waited for the new connection "and `fake.reads > 0`", which was true
since the first read, so it asked between the connection opening and the
first read on it and was told "busy". The test now asks as a page open on
the tuner does, a quarter of the lease apart (`keep_asking`), so the
lease runs out only if the reader's does, and after the restart it waits
for a read counted past the restart's, said in the same step as it is
counted. The lease, the reader and its bounds are unchanged. Under 16 busy
loops it failed 3 runs in 30 as it was, and 12 in 40 in a second run (a load average near
24, other lanes busy too); it passed 40 in 40 after. It still fails with a save greying the
tuner, and with a restart not standing it back. *(2026-12-25)*
