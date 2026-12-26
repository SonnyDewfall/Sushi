**The agent keeps the setlist through a stop.** The page's own copy of
the setlist playing (above, in this browser only) is replaced by the
agent's. When a `down` the agent runs stops a rig playing a setlist, it
keeps `{rig, name, song}` in `setlist-kept.json` beside the state file in
the runtime dir: `rig.down` clears the state file and this outlives it,
and the agent restarting (12 h at most: see the review below, since a
logout or a reboot clears the runtime dir only where no session lingers
and not in the ~/.cache stand-in). A
later `POST /rig/up` of that rig that names no setlist plays on in it at
that song, whatever sent it: the desk, a phone, `sushi-rig up` through the
agent, which prints the line. Its answer says `resumed` (`said`: "plays on
in setlist X, song n"), and the page's message "Plays on in setlist X,
song n"; /health says, while no rig is up, `rig.kept_setlist`, which
Start's title reads. Dropped by any `up` that brings a rig up (another
rig, an `up` naming another setlist, or `"setlist": null`, new, which asks
for none, as `sushi-rig up --no-setlist` does), by Leave (live on the
Setlists tab for the kept setlist while the rig is down), and by the start
that finds the setlist gone, unreadable, shorter, or naming another rig at
that song (`setlist.resume_refusal`): that rig starts following none, and
the answer's `not_resumed` says why. A start that fails keeps the record
for the next; a switch by restart whose next rig fails and whose previous
rig is brought back keeps none, since that rig is up. Pedals start no rig
(the listener runs only while one is up), so they have no path to cover.
Not covered: `sushi-rig up --direct` or `down --direct`, which do not go
through the agent, a restart that fails and leaves no rig up (kept since:
see Restart beside "Not playing yet", below), and a rig that dies on its
own. The page sends the rig's name alone and drops the
old `sushi-rig.last-setlist` key. The stand-in's `down` now drops the
state file's setlist and its `up` names the rig it brings up, as the real
ones do; every test's kept record is written to its own folder (conftest).
Tests: `test_agent_setlist_kept.py` (18) and `test_ui_desk_in_setlist.py`.
**Not run** on the rig, a real FBV or a phone. *(2026-12-08)*
