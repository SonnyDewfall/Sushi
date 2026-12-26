**The desk reads the agent's graph and links looks, and a take's trouble
(#344 and #347, the page's half).** *New.* The agent's halves (#344,
#347) are said on the desk. A supervisor problem of `kind: graph`
(Sushi not in the audio graph, PipeWire stalled, PipeWire not running)
lights Engine, not Agent's "a problem", with "Not in audio graph · Stop,
then Start" (or "PipeWire stalled", "PipeWire not running") on the line.
`supervisor.links` lights Links red, naming the links missing ("Not
linked: Sushi out 1 → iface playback FL"), with "Not linked · Stop, then
Start"; a look that could not be made is dark, "could not look", its
problem the title. The agent's words name a Restart, which guards unsaved
work. The desk has no Restart key (the owner, 5 Dec 2026), so it says
Stop then Start, and the title says to Save first where there are unsaved
changes, since Stop and Start reload the rig file (`deskRestartTell`).
The rack's Broken band keeps its Restart. The interface is not guessed
at: every link of the patchbay touches it, so links missing cannot tell
an interface unplugged from one link taken away by hand. A take that
stopped writing (GET /record's `error`) says "Not writing · take 02",
red, and to press Stop; one losing frames (`lost_frames`) says "Audio
lost · take 02", with how long; either lights Record red
(`recordTrouble`). A Record refused for room (409 `space`) says "Disk full
· not recording", the seconds that fit in its title. GET /live's 504 at
its 2 s deadline, "Sushi is not answering: …", is the same timeout as
"Sushi did not answer within …" (`liveReadClass`), so a dismissal of the
one holds as the agent's words turn into the other. The shapes are
master's agent (#344, #347, the recorder's `space`), not in this branch:
the tests build them, or stand them in on /health and GET /record. Tests: each
decision, and in Chromium the graph problem, links missing then not
looked at, a take that stopped writing, and a Record refused for room;
each fails without the change. With it, from #345's review: Mute all's
"Not confirmed" stayed on the line until dismissed, though the key shows
what the agent says once a poll reads it; it now goes once a poll begun
after the press has /health answered, and Messages keeps it
(`R.unconfirmedOver`; tests: the decision, and on the desk with /health
held then let go, failing without it). The two Mute tests of #366's
review hold /health while they read the line, since it no longer stays.
And from #366's re-review: a move's or remove's line said "Not moved" or
"Not removed" where its key's title said "Not confirmed"; the line now
takes the same decision ("Not confirmed: move delay up",
`R.failedTitle`), and the channel panel's Load, Remove and Reload say
"Not confirmed: " in their titles where they hard-coded "Refused: "
(tests: the decision; a unit's Remove and a move answered 502
`not_held`, which fail with the key's `uncertain` forced off and again
with the old line words; the panel's Remove with its connection dropped,
failing with "Refused: " put back). Mute's reason has a colon where it
had a comma. **Not run** on the rig, nor against master's agent.
*(2026-12-11)*
