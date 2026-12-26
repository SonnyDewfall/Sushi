**"Not confirmed" for a change that may have landed, "Not changed" for a
refusal.** *Changed.* Every failed write of a control was said as "Not
changed: …" on the line, "Refused: " in its title and "was refused" on its
tab. With #358 the agent answers 502 when Sushi does not confirm a set
within about 0.5 s, and the value may land after; a 504, or no answer at
all (the connection dropped), is as uncertain. Those are now said as "Not
confirmed: …", "Not confirmed: " and the reason in the control's title,
and "A change to delay may not have been applied." on the tab
(`R.writeUncertain`, `R.writeFailedWord`, `R.failedLine`, `tabMarks`'s
`unconfirmed`); the rack's channel input says the same. The 502 is told by
its `code: "not_held"` alone, never its words; a 502 with no code is said
as a refusal, as are a 4xx, a 500 and the page's own refusals. Not every
502 the agent gives with no code is one yet: a set past its strict
timeout, Sushi gone during the change, and /live/parameters (the mix's
knob, whose answer drops the code) may have landed, and #367, an agent
change, marks them `not_held`. A 504 where nothing changed (the
version probe, Sushi not answering) is said as not confirmed, on the safe
side. From #366's review: Mute all said "Not muted" for a 502 `not_held`
(it goes to Sushi as a set of the master, which may land a moment later)
and for a connection dropped, and now says "Not confirmed"
(`muteOutcome`); a pedal's assignment said "Refused: Not assigned: the
agent did not answer" and says "Not confirmed: A: …" on the line and in
the pedal key's title (`pedalOutcome`); a unit's remove, move and pedal
keys take the same decision for their titles.
Tests: the decision for each status and code; the tab's words; and on the
desk, a dial's write answered 502 `not_held`, 504 and dropped (each fails
without the change on the line, and again with the title or the tab left
as it was) beside 502 with another code and 409, said as before; Mute
all's decision for each status, and on the desk its 502 `not_held` and a
drop; the bypass light, a strip's fader, a panel's switch and a pedal's
assignment, each answered uncertain (each fails with its title put back
to "Refused: "). One assertion changed: a mute whose connection failed
with no status was "Not muted", and is "Not confirmed". With
it, two from the second reviews of #356 and #357: three test comments
still called the heartbeat a comment line the page never sees, and now
name the `heartbeat` event; and a write's age, which bounds how long it
holds Undo's read back, was by the wall clock, so a clock stepped back
left a hung write young and the key stale for as long as the step. It is
by `performance.now()` (test: the clock stepped back an hour with a write
held, the key updated within 5.5 s; fails with the wall clock). And
`volumeFader` reads its failure's words once, not twice. **Not run** on
the rig, nor against the agent that sends `not_held`. *(2026-12-11)*
