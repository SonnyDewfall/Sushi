**The tuner's lease is held to its length and to its renewal (#467's
review).** Every reader test gave the reader its own short lease, and the
agent's tests shrink the module's lease, so nothing held the rig's 2 s. A
lease of half or a quarter of that, or one that an ask does not renew
(armed only when the reader starts), passed the whole of test_tuner.py.

The new test is
`test_the_lease_is_two_seconds_from_the_last_ask_on_the_readers_own_clock`.
It makes the reader with the module's lease and steps the reader's own
clock, the `clock` seam it already had for every deadline:

- just under 2 s after an ask it still reads, and just over it stops and
  lets go of its connection;
- after another ask, an ask mid-lease moves the deadline to 2 s after it.
  At 2.5 s from the first ask of that lease it still reads, and just over
  2 s from the second it stops.

The test then checks that the reader the agent makes has the module's
lease, because the agent passes a lease of its own (#468's review).

Each of these mutants now fails it:

- the module's lease set to 1 s or to 0.5 s;
- the ask's lease halved or quartered;
- the deadline set only when the reader starts;
- the lease the agent passes halved or quartered.

The test's waits are on the stepped clock, so a pause of the runner cannot
run the lease out. It passed 15 of 15 runs under six busy loops on Python
3.11 and on 3.13. No code changed. *(2026-12-26)*
