**A run with no recorder is said as no recorder in live mode too, and the
Record lamp stays red for it.** *Before:* in live mode, GET /record answered
`live` before it looked for a recorder, so a run with none (one started before
recording from the web UI, or one whose recorder exited) went dark with the
word **live mode** once the page next read it.
`test_the_record_lamp_is_still_red_where_the_recorder_cannot_record` said
the opposite ("the agent answers no_recorder, not live"), and passed only
when its checks ran before that read, on the page as it was before live mode
went on. It failed once that read came first: once in 6 on master, twice in
5 on a branch, and on a CI shard. *Now:* in live mode the agent answers
`no_recorder` where the state file names no recorder or the supervisor says
it exited, as at any other time. It reads that from the state file and the
supervisor alone; it still asks the recorder nothing in live mode. A crash
counts only where it is the running run's (`same_run`, as doctor reads
them): the supervisor keeps an earlier run's until it starts one itself, so
a run it did not start, with a healthy recorder, is said as live mode, not
no recorder, and no stale pid is named. A
recorder that should be running is said as `live`, as before. This keeps the
rule of 2 Dec, "every other reason nothing can record stays red", beside
Sonny's of 26 Dec that the lamp is dark in live mode: a missing recorder is
a fault, and live mode does not hide it. The page test now waits for the
GET /record answer of a poll whose /health said live mode was on, and checks
that answer was `no_recorder`, so it no longer depends on when it ran. That
check fails every time on the code before (3 of 3); two agent tests pin the
answer for a run with none and for one that exited, and a third pins `live`
for a recorder that should be running. web-ui.md, agent.md,
playing-live.md and recording.md say so, and recording.md that RECORD reads
**No recorder** then, not **Live mode**. **Not run** on the rig. *(2026-12-27)*
