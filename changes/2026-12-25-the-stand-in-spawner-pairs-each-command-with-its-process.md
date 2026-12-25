**The supervisor tests pair each spawn with its own process.** Their stand-in
spawner records each command it is asked to start, a refused one too, and
each process it starts. Two helpers paired the two lists by position: the
one that waits for a stand-in to exit, and the one that finds the
visualiser taps. After a refused spawn, the first list is one longer, so
from there each command was paired with the process started after it.

**Now:** the spawner also records each process with the command it was
started for, and both helpers read that. What it was asked, refusals
included, is recorded as before, so no test that reads it changes.

A new test refuses one spawn, then starts a slow and a quick stand-in. The
wait for the quick one returns once it exits, and the wait for the slow one
does not. Paired by position, the wait for the quick one finds no process
of its own and runs out.

Each test that waits for a stand-in now records what the wait saw, and
asserts it in its own body: inside the callback the agent calls, a failed
assert is swallowed as a failed step. With nothing started for the command,
the wait says so at once, not after its ten seconds. A spawner that stopped
recording its processes now fails those tests in under a second each.

Test only; the agent is unchanged.
*(2026-12-25)*
