**Profile limits: the review's edges.** A value one step past a limit is
refused, and one exactly at it is set, over Sushi's range as well as the
profile's, on the live set and on the hold. Which plugin each processor is
is now kept for one Sushi run only, the run's start, process group and
Sushi's pid as the state file says them: a Sushi started again outside the
agent (`up --direct`, `restart --direct`) gives the same layout the same
ids, and a processor of the same name and id could otherwise be taken for
the plugin it was before. A run the state file cannot name keeps nothing.
Undoing a remove puts its values back held to the profile's limits, as a
preset's recall does, and says so in the answer and the log. Two ways a
limit could be lost without a word are now said, on stderr once and in
/health's `agent.limits.problems`: a profile that says `limit` and will not
load, and a processor whose plugin Sushi's session cannot name (it is let
through, as before). The review read in Sushi 1.3.0's source that a
parameter is normalised linearly over its port's range, log ports included.
**Not run** against a real Sushi: SaveSession. If it fails, every set of a
parameter some profile limits by name (Input, Output, Input Gain, Output
Gain, Wet gain, Dry gain) fails with a 502, whichever plugin it is on.
*(2026-12-24)*
