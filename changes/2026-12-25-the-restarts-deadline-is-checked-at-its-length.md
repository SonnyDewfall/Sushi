**The restart's held deadline is checked at its length.** The test of a
restart given up while bringing the rig back held its deadline for the
bringing back, but checked only that some timer was held, not that it was
the one that gave the step up.

**Before:** another timer of the same length, set in `run` before the
step's own deadline, would be the one held. The real deadline then ran
from the step's start, and the test still passed.

**Now:** the test times when the restart answers, on the loop's clock, and
asks for 0.6 s or more after the bringing back began, and under 1.0 s,
the length of the stand-in prepare it hangs in. So the answer came while
that prepare was still hung, not once it had finished.
Given up while preparing the rig to bring back, nothing has started, so
there is no teardown to time as the start's test does. With that other
timer put in, the restart answers 0.39 s after; with the answer held back
0.45 s, it answers 1.05 s after. Both fail, and both passed the test before
this.

Test only; the agent is unchanged.
*(2026-12-25)*
