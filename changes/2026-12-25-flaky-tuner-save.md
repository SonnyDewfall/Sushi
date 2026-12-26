**The tuner's save test is held to the save, not to the runner's pauses.**
`test_a_save_or_any_command_but_a_start_stop_or_switch_leaves_the_reader_reading`
failed on CI's Python 3.11 job for a change that does not touch the tuner
(#461). The reader had opened a second connection during the 0.25 s save,
after 9 reads.

**The cause was the test, not the agent.** The `fast` fixture's lease is
0.4 s, and the test's page asks every 0.1 s, which left 0.3 s of slack. A
runner that paused the test's process for longer than that let the lease run
out. When the process woke, the reader looked first and found no ask within
the lease, so it let go of its connection. The page's next ask then opened
a second one. The save played no part in this. The reader's `busy` reads
only `_sushi_changing`, which a save never sets.

- **The window, forced.** A 0.45 s `time.sleep` in the save gives exactly
  CI's figures: connections [1, 2], 1 closed, 9 reads.
- **Pausing from outside.** The test's process was paused with SIGSTOP for
  0.45 s at a random point in each run, 20 runs on each interpreter. It
  failed "still on its connection" in 11 of 20 runs on Python 3.13 and 5 of
  20 on 3.11.

**Now** this test sets its lease to 30 s. The lease is not what it holds:
`test_get_tuner_reads_on_a_lease_and_live_never_shows_it` holds that. Every
assertion is as it was.

- With the fix, the forced 0.45 s and 1.5 s pauses in the save pass, and so
  do 20 of 20 runs under random SIGSTOPs on each interpreter.
- A mutant that makes the reader treat a save as busy (`busy` also true
  while the agent's `busy` is set) still fails it.
- Six busy loops: 25 of 25 runs of the test pass on each interpreter, and
  the whole tuner module passes three times on each.

Nothing in the agent changed. In use, the lease is 2 s and the page asks
once a second, so a pause of over a second would close the connection too,
by design: no ask was heard in that time.
*(2026-12-25)*
