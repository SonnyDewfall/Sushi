**Two tests the reviews asked for: a wait for nothing started, and a press's own failed read.**
The supervisor tests' wait for a stand-in to exit returns false at once when
nothing was started for the command. No test asserted that, so a wait that
called nothing started "gone" passed them all. The refused-spawn test now
also waits for a command that was never started, and expects false.

On the desk, a press of Undo just after a change waits for its own read of
GET /undo. Answered 503, the line says "Sushi not answering" at once. The
test for it let the poll run, and the poll's own failed read says the same,
so a press that ignored its failed read passed it. The new test holds
/health, so the poll stalls and only the press's read can answer. The line
must say "Sushi not answering" within 2.5 s, before the press gives up and
says "Busy: press again" at three seconds. It presses only once the drag's
answer has reached the page, not just the agent: under load that answer can
come later than three seconds, and a press waiting for it then rightly says
"Busy".

Each test was run against the slip it is for: the old tests pass on it, and
the new ones fail. The desk test passed five times in a row with four
cores held busy.

Test only; the agent and the page are unchanged.
*(2026-12-25)*
