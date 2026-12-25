**A stop keeps a known child's exit status, and reaps orphans where it can adopt them (#439's review)**

Two Lows from the review of the agent's `down` fix, both about zombies,
which stay members of their group until their parent waits for them.

A child the agent knows (a Popen it holds) that exited between its own
`poll` and the wait for the rest of the group was reaped by that group
wait, so its Popen read 0 and its record said "exited with status 0" where
it had been killed. `procs.reap_group` finds exited children with
`waitid(P_PGID, ..., WNOWAIT)`, leaves each known one to its own Popen, and
reaps only the rest; `Supervisor._reap` is it.

A stop with no `poll` did not wait for children it did not start: `rig.down`
for a rig the agent does not hold (started with `--direct`, or by an agent
before this one), a failed start's `rig._kill_group_of`, and `verify`'s stop
of its Sushi. Where the process stopping the group is a reaper (pid 1, as
pytest is in CI's container, or a subreaper), an orphan of the group's
members is its child, and a crashed Carla's left `down` failing as
"survived SIGKILL", as the held rig's had. `stop_group` now reaps the
group itself there when given no `poll`, `_kill_group_of` reaps the group
beside its supervisor, and `verify` reaps it with its Sushi's Popen kept.
A process that is no reaper is not changed: no orphan is ever its child.

Tested with this test process made a subreaper (`PR_SET_CHILD_SUBREAPER`)
and a real orphan in each path, and with a child killed in the window
between its poll and the group wait. Not run on the rig, where the agent
is neither pid 1 nor a subreaper, so nothing there changes. *(2026-12-25)*
