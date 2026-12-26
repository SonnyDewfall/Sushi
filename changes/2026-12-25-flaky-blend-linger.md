**The blend linger test plays its next value once the task is waiting.**
`test_a_blend_keeps_its_connection_for_the_next_value_and_lets_go_after`
failed in a slow CI job with "both on one connection" (two connections
opened). It played the second value a fixed 0.1 s after seeing the first
sets, and that pause, its oversleep and the listener thread's hand-off
all ran against the 0.5 s linger itself: under load they outran it, and
the value rightly got a connection of its own. The agent was not at
fault. The test now plays the value once the task is in its own wait for
it (`_midi_pedal_waits`, watched: a state read off the agent also held
while a linger that had run out was closing its connection), and checks
the connection is kept at least the linger from the last wait's start, a
lower bound that load can only lengthen. The linger is still 0.5 s. With
the listener's hand-off slowed to 0.42 s the old test failed three of
three and the new one passes; it fails with the linger cut to a tenth,
when a value no longer wakes the lingering task, with no linger, and
when the connection is never let go. *(2026-12-25)*
