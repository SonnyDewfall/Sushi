**Three tests that raced the clock wait for what they test.** All three
failed under load in gating runs and passed alone. None is a fault of the
agent.

**The abandoned start.** The test gives a start that hangs in qpwgraph half
a second and checks what the agent says and stops. The half second counted
from the step's start, so it raced the start's own steps before qpwgraph.

- **Before:** a 0.6 s stall in the rig's preparation ended the step with
  nothing started. The agent rightly said "Nothing had been started.", and
  the test failed reading the first process started. A stall when the holder
  started ended it with the agent rightly naming that step, and the test
  failed on "It was starting qpwgraph".
- **Now:** the test runs on a loop that holds the step's deadline back
  until the start hangs, then sets it for its whole half second from then.
  The loop's clock and its other timers are left alone. Both stalls pass.
  The test also checks the start is given up at the deadline, half a second
  after the hang, and not as late as a second. A deadline doubled, halved
  or 0.6 s late fails it. So do removing the teardown, not telling the start
  it was abandoned, or removing the deadline.

**The restart given up while bringing the rig back.** The test fails a
restart's own start, makes bringing the rig back take a second, and checks
the 504 still says why the rig was being brought back. Its 0.6 s also
counted from the step's start, and raced the stop and the failed start.

- **Before:** a 0.7 s stall in the failed start ended the step there. The
  agent rightly said it was preparing the rig, and the test failed.
- **Now:** its deadline is held for the bringing back in the same way.
  Stalls of 0.7 s in the failed start, or in the stop, pass. Not keeping the
  failure fails it, and so does any change to the deadline.

**The opener and /health.** The test asks /health while an open waits for
its opener, and expects /health to answer first. The opener slept 0.8 s.

- **Before:** with the loop free, a 0.7 s hold-up on the test's side let
  the opener finish first, and the test failed. /health itself took 2 ms.
- **Now:** the opener waits until the test lets it go, which it does only
  after /health has answered, and the test checks the open is still waiting
  then. A 0.7 s hold-up passes. Running the opener on the loop fails it, as
  it should.

Test only; the agent is unchanged. No failure was seen again under load
here (80 runs of the first two, with 40 busy processes or three gating
chunks beside them): the stalls above were put in on purpose, to find each
test's window. That these were the windows the gating runs hit is the
likeliest reading, not a proven one.
*(2026-12-25)*
