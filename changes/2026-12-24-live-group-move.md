**A channel moves between recording groups live (#400).**
*Before:* a switch that put a channel in another group, or into or out of
none, was a restart (`properties`: its send's destination). *Now:*
`rigfile.diff` plans it as one `move_group` step for the channel, its sends
together, after the bypasses that go on and outside the master's dip; the
agent carries it out with `live.move_live_sends`, which points each send at
the other return as it plays. From Sushi 1.3.0's source, that is a
one-block hard switch (`SendPlugin::_set_destination`, on the event
dispatcher's worker thread), so the master does not change and each group's
stem is cut; a switch with a move is therefore refused while a take records
(409 `take_running`), with nothing changed. A recorder that does not answer
in time, or will not say, counts as one that may be recording, and is
refused the same way. Adding, removing or renaming a group is still a
restart.

From the review: Sushi stores a send's destination name whether or not it
finds a return of that name, so reading the property back shows only that
the change ran; before it points, the agent checks the destination is a
return by its uid in Sushi's session, and fails the step (a restart) if not.
A keep buffer armed with `keep: stems` is no take, so a move goes ahead
with one, and the switch's answer says "the keep buffer's group stems have
a cut at the move" (`notes`), which the page adds to its switch notice. A run started from the panel, which the agent
cannot ask about takes, is taken as recording nothing.

On Sushi 1.3.0 on a dummy JACK, ten moves a run, a centred channel (one
send) and a panned one (two, each side measured): the master exact to
2.2e-8 throughout, the stems cut cleanly, no xruns. Untested: the rig
itself, a real take's stems across a move, and the notice's test in a
browser (the text was checked with node; the container's Chromium is not
the build the browser tests want).
*(2026-12-24)*
