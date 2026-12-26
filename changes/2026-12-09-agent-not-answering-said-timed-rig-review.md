**The agent not answering, said and timed (the rig review of 4 Dec 2026,
B2a and B2b, the page's half).** *Fixed.* The page's `fetch` had no limit,
so a hung agent, or the laptop's Wi-Fi gone, left the desk on "Up" for as
long as it lasted (observed in the review: 30 s of a stopped clock). A GET
now has one (`R.requestTimeout`): /health 4 s, any other 30 s, longer than
the agent's own 20 s for a read of Sushi so that a slow Sushi is said in
its words; a write has none. With /health unanswered the Rig plate reads
Not answering, and beside it, in "Unmeasured"'s place, when the agent was
last heard ("5 s ago", counting; `R.deskHeard`), also in the Agent lamp's
title; the line's words stay "Agent: not answering", so it is one message
while it lasts. What writes is faded, as the agent being gone already made
it. *Held.* A child of the run gone with no crash record, as after an agent
restarted and adopted the rig, was shown only on the old desk; the desk is
every screen now, and a test holds it red on the laptop and the phone.
Tests: the limits, the words, a hung /health at 1280x800 and 390x844
(Not answering within 7 s, counting, Start and Save faded, Up again once
answered), and the dead child at both; each fails without its fix.
**Not run** on the rig: the hang was a /health left unanswered in Chromium,
not a stopped agent or a dropped Wi-Fi. *After review.* A 4 s limit took
a busy rig for a gone one: with /health taking 5 s every one was given up
unheard, and the desk went Not answering for as long as it lasted, Mute
all faded and unlit on a muted rig ("No rig is up to mute"), the lamps
dark, the record clock 0:00 and Stop faded, the visualiser closed. On the
rig /health can take seconds (`describe` is synchronous: the first wiring
look waits on pw-dump and pw-link, a setlist adds its files). Now a
/health still waiting past 4 s is said Slow, counting ("Slow · 6 s",
`R.deskHeard`), and the desk keeps what the agent said last; it is given up
at 15 s, and only then Not answering. Mute all is never faded or unlit on
the agent not answering alone (`R.agentUnheard`): it stays as the agent
last said, and a press is still sent. The Sender's rig is the one last
heard (`R.healthHeard`), so a fader's move queued behind one in flight is
no longer dropped, unsaid, when a /health fails between. /live and
/live/plugins wait 45 s, longer than the agent's 20 s to reach Sushi and
20 s for its snapshot; the limit is a timer and an AbortController, for
Safari before iOS 16, and covers the body, so a body cut off by it is the
agent not answering, not "200 OK"; times are `performance.now()`. Tests:
the limits, the slow words, Mute all and the rig kept, an agent answering
/health in 5 s over 20 s (Mute all enabled and lit, the lamps, Stop and
the clock kept, the visualiser told the rig runs at every poll, Slow said),
a hung /health at both sizes (Slow from 4 s, Not answering at 15 s, Mute
all lit and pressable), and a fader's queued move sent across a failed
/health; each failed on the code before. A body cut off after its headers
has no test. *After the re-review.* Slow was kept
in one slot every /health set and cleared, so a push's own /health
(`readLights`, on a pedal's "midi") answered while the poll's still waited
hid it, and covered /health alone, so a poll held on /live said nothing
for its 45 s: Slow is now the poll's (`state.pollAt`, set and cleared by
the poll alone), whichever of its questions waits. Mute all's press was a
write with no limit, the key faded and unsaid while it hung: it says
"Sending…" on the line, and at 15 s (`R.MUTE_TIMEOUT_MS`) "Not confirmed",
that it may or may not have landed (`R.muteOutcome`); its body names the
state asked for, so a late one cannot invert a later press. `muteView`'s
unused `unheard` and `R.healthHeard`, never called, are gone. Known and
left: the Sender keyed on the rig last heard sends a fader's queued move
across an outage, so if the rig was switched elsewhere meanwhile it goes
to that rig, where before it was dropped unsaid; the browser tab's title
(`R.rigStatus`) does not say Slow, the desk being every screen; and
`performance.now()` does not move while a laptop or phone sleeps, so
"N s ago" reads low after a wake. Tests: a push's /health answered during
the poll's, a poll held on /live (Slow from 4 s, counting), a mute press
left unanswered (Sending…, then Not confirmed at 15 s, the key back), the
outcome's words and the limit; each failed on the code before. Slow's
title says "No full answer from the rig", the whole poll's, /live
included. Left: "Not confirmed" stays on the line after a poll has shown
where Mute all is. *(2026-12-09)*
