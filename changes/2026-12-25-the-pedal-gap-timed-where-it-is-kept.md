**The pedal's gap is timed where the agent keeps it.** A test that a rocked
pedal sends a position at most every `POSITION_GAP` failed in CI, at 85 ms
for 100 ms. The throttle was right: the test timed it from a later moment.

**Before:** the test started its clock once it had read the first `pedal`
event. The agent starts its own when it has written it, on the loop's
monotonic clock, so anything that held the process up between the two came
off the measured gap. Under load, the gap the test measured came up short
in 2 of 100 runs, as low as 44 ms. The agent's own gap was never under 100 ms.

**Now:** the test times the agent's own writes, on its clock: the first
`pedal` write's end, and the second's start. It asks for the whole gap,
where it had forgiven a tenth.

A 20 ms hold-up after the first event is read fails the old test every time
and the new one never. Under load, in 100 runs each, the old test failed
once and the new one did not fail. A throttle shortened to 95% passes the
old test and fails the new one; at 50%, or with no throttle, both fail.

Test only; the agent is unchanged.
*(2026-12-25)*
