**A graph look that Sushi exited during was counted.**
`test_the_graph_is_not_looked_at_for_a_sushi_that_exited_or_by_a_failing_look`
failed 9 runs in 40 under 40 busy loops (the last few with timings
added to the test): a graph problem, "gone (test)",
beside Sushi's crash, with no look after the crash was seen. The 0.3 s
sleep after the crash was not the cause. There were two causes, one in the
supervisor and one in the test. *The supervisor:* the watch begins a look
only while Sushi runs (`_graph_tick`), but a look begun just before Sushi
exited landed after the watch had seen the exit, and counted as a miss;
with the miss before it, that made `GRAPH_MISSES`, and a graph problem
beside the crash, which is the crash's to say. One failure, traced, had
exactly that: a look made with Sushi already reaped, and the problem said
after the crash. On the rig it takes a miss already counted and a crash
during the next look, so it is rare there; it was still wrong. A look
that lands with Sushi exited (seen by the watch, or by `proc.poll()`) is
now no finding. A new test has the look itself kill Sushi and wait for it,
after a miss: it failed 3 runs in 3 without the change. *The test:* its
stand-in says Sushi is gone from the graph at every look, and a kill takes
effect only when the process next runs, so on a loaded machine the watch
looked twice at a Sushi still running, and two misses at a running Sushi
are a graph problem by design. Forced (the kill sent 0.2 s late), it failed
3 runs in 3 even with the supervisor's change. The test now waits for the
kill to take effect before the watch looks again, so it looks only at a
Sushi that has exited, as its name says. Both tests still fail with
`_graph_tick` looking at an exited Sushi. Under 40 busy loops afterwards
each passed 40 runs in 40. **Not run** on the rig. *(2026-12-25)*
