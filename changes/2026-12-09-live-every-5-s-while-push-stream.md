**/live every 5 s while the push stream is open (the rig review of 4 Dec
2026, A3, the page's half).** *Changed.* The page read `/live`, a full read
of Sushi on the laptop that plays, once a second for as long as it was
open, beside the push stream that already brings every change the agent
makes or hears; the reason in its comment, an OSC panel talking to Sushi
past the agent, was retired. With the stream open it now reads `/live`
every 5 s (`R.pollReadsLive`, `R.LIVE_STREAM_MS`), and at once on a push
or a gesture of its own; with the stream down, or no good answer of this
run held, every second as before. `/health`, the log, the amp, the
recorder and Undo stay at the second. The agent pushes `live` for every
CC the running rig's cc_mappings map (`moves_sushi`, read in the code). The
agent's half, one held Sushi connection instead of one per request, is
not in this. Tests: the decision; a page's reads over 10 s of its clock,
one to three of `/live` with the stream open (ten without the change) and
ten with it refused, as before; and a change at Sushi that nothing pushes
(the delay bypassed at the fake, as something outside the agent would)
shown within 5 s of the page's clock with the stream open, so the slower
path stays in sight. The browser tests that changed the fake Sushi
directly, standing in for a pedal, a restart or a crash, leaned on the
second's read; they now push as the agent does for those (`Served.push`:
`live`, or `supervisor` for a crash recorded), found by running them all
with the stream's read at 60 s. One stands for what no agent pushes,
Sushi gone quiet: its line waits 7 s for "Sushi unreachable", the 5 s and
a poll's second. One held the next read of `/live` and waited 5 s for it
(2 of 6 runs missed it): it pushes, as a read is asked for. A control's value sent is shown until a read of the rig
begun after the agent confirmed it (`R.Sender`), and a poll that only held
the read made before the change counted as one: the control went back for
a moment, until the push's read (a phone swipe's master was found so, in
3 of 6 runs of a few tests together, and in none without A3). The held read's poll is now the one checked (`liveSeq`);
the amp, read every poll, is checked against the poll. Test: a bypass
whose push does not come stays as sent through such a poll, and the read
within 5 s has it. From the review: a poll starts a second after the last
ends, so the read was due by 6 s, not 5; it is now due a second sooner
(`pollReadsLive`'s `pollMs`), and comes by 5 s and one poll's own time.
"Streaming" was the EventSource being open, and one left open with
nothing on it (a phone that roamed, a laptop gone without closing) held
the page at 5 s for as long as it stayed so: the agent's 15 s heartbeat is
a comment, which a page never sees. The stream now counts while the agent
is heard on it (its `hello`, each `changed`), and one quiet for 30 polls is
taken for gone (`R.streamHeard`, `R.STREAM_QUIET_POLLS`): `/live` every
second, and the stream opened again. Polls, not the clock, so a clock that
jumps is not 30 s of nothing. **The agent changed too:** its heartbeat,
every 15 s of quiet, is a named event, `heartbeat` (`data: {}`, no `id`),
not a comment (events.py `HEARTBEAT_LINE`), so a quiet stream that is fine
is heard on and kept. The
stream's first open reads the rig too when a read began before it was
there. Two more tests changed the fake Sushi and passed on a push that
happened to follow something else (the master's limiter bypassed after an
add, a pedal's volume): they push, as the agent does; and Sushi gone quiet
in the states the desk holds still for waits 7 s, as its own test does,
since nothing pushes it. Found by reading every place a test changes the
fake, and each shown to fail with the read at 60 s and to pass with its
push. Tests: the agent's heartbeat as a named event, again after a change
(times out with the comment); a quiet stream with heartbeats kept past 40
polls, never opened again, `/live` every 5 s (fails both with the comment
and with the page not listening for it); the decisions; a stream that says hello and then nothing,
read every 5 s, opened again after 30 polls, and read every second while
the new one says nothing (it fails without the change at the reopen, and,
reopened but still counted as streaming, at the second's read); and the
delay bypassed at the fake while the stream is held back, shown as it
opens with the page's clock stopped (it fails without the first open's
read). **Not
run** on the rig: the saving in CPU is not measured, and no phone has
roamed with the page open. *(2026-12-09; the review, 2026-12-11)*
