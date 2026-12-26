**A blend reassigned live while its set was with Sushi lingered.**
`test_a_blend_reassigned_live_to_a_volume_never_sets_the_old_curve_again`
failed on CI for #409: the blend's task ended 0.508 s after the pedal was
reassigned to a volume, against a bound of 0.5 s and a linger of 0.5 s.
Neither the bound nor a stand-in was slow. Timed under load, the task
ended within 7 ms of the reassignment in 40 runs of 40, and the test's own
steps took at most 73 ms. A task that runs its whole linger, though, ends
just inside 0.5 s of the reassignment, the linger having begun a little
before it, and the test notices up to 10 ms later: 0.508 s fits that. The
agent had a race. `_midi_swap` wakes a blend's task that is waiting for its
next value, and the test reassigned when it saw the set reach Sushi. If
Sushi had not yet answered, no task was waiting, and nothing woke it. Once
answered, with no value since (a volume above its heel hands the agent
nothing), it lingered connected for its whole `MIDI_PEDAL_LINGER` (1 s on
the rig) for a pedal no longer its binding's. It set nothing wrong; it
held Sushi's connection that long. Held in that order (the set's answer
30 ms late, the values 100 ms after the reassignment), the test failed
10 runs in 10. Now the task looks, after each set, whether the plan still
binds it, and lets go if not: 10 in 10 passed. A new test holds the
blend's set with Sushi until the reassignment is done, with a 5 s linger,
and wants the task gone within 2 s of the answer: it fails 3 runs in 3
without the change. The test that failed on CI is unchanged. Its own rate
could not be measured here: 0 failures in 60 runs under 20 busy loops
before the change, and 60 in 60 passed after it, so the race is rarer on
this machine than on CI's.
**Not run** on the rig. *(2026-12-25)*
