**Two tests that raced the clock wait for what they test.** Both failed
under load in gating runs and passed alone. Neither is a fault of the agent.

**The abandoned start.** The test gives a start that hangs in qpwgraph half
a second and checks what the agent says and stops. The half second counted
from the step's start, so it raced the start's own steps before qpwgraph.

- **Before:** a 0.6 s stall in the rig's preparation ended the step with
  nothing started. The agent rightly said "Nothing had been started.", and
  the test failed reading the first process started. A stall when the holder
  started ended it with the agent rightly naming that step, and the test
  failed on "It was starting qpwgraph".
- **Now:** the test runs on a loop whose clock stands still until the hang
  is reached, so the deadline, which is on that clock, counts from the hang.
  Both stalls pass. Removing the teardown, not telling the start it was
  abandoned, or removing the deadline each still fails it.

**The opener and /health.** The test asks /health while an open waits for
its opener, and expects /health to answer first. The opener slept 0.8 s.

- **Before:** with the loop free, a 0.7 s hold-up on the test's side let
  the opener finish first, and the test failed. /health itself took 2 ms.
- **Now:** the opener waits until the test lets it go, which it does only
  after /health has answered, and the test checks the open is still waiting
  then. A 0.7 s hold-up passes. Running the opener on the loop fails it, as
  it should.

Test only; the agent is unchanged. Neither failure was seen again under
load here (80 runs of each, with 40 busy processes or three gating chunks
beside them): the stalls above were put in on purpose, to find each test's
window. That these were the windows the gating runs hit is the likeliest
reading, not a proven one.
*(2026-12-25)*
