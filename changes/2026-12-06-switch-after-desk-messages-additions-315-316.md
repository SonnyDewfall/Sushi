**The switch after the desk's messages and additions (#315, #316).**
With master merged in, the broken state, Not playing yet and
driven-by-pedal (#315, as messages on the line) and the tab marks, sound
not measured, the phone's address, a half-typed level, the mono mark,
the plugin's name, the strip's tab and the setlist drag (#316) are done
on the desk. The 22 of their old-page ids still in the tree move to
section 1 of `tests/REPLACED-TESTS.md`, one replaced and 21 ported (part),
each naming the desk test that holds it and what the desk does
differently (Broken is a message with no keys, as the owner dropped keys
in messages; "Unmeasured" is a word beside Up; the phone's address is in
Help; the master has no strip; a rig is carried by the Add key, not
dragged from a library drawer). Their old tests are removed in the same
commits: the table held 514 ids then, and section 4 two, Back's.
`POST /rigs/<rig>/channels/add` and `POST /rig/setlist/song` stay flagged. *The merge's own fixes.*
Four of the switch's ported tests read the line as it was before #315.
Three assigned or saved a pedal map that waits for a restart and read the
result on the line; since #315 the line holds "Not playing yet" while it
waits and the result is in Messages, and the stand-in's old run puts
"Record: no recorder" over results by turns, so they failed or passed by
timing. They now make the recorder ready and read "Not playing yet" on the
line and the result's own words in Messages, as #315's tests do. The
fourth held the old rack's rule that the wheel over a fader a blend
drives is the page's; since #315 a wheel meant for a driven fader (rested
on, or focused) is taken to say "Pedal sets it". It now holds the old rule
for a wheel not meant and #315's for one rested on, and its row in
`REPLACED-TESTS.md` is ported (part). **Not run** on the rig or on a
phone. *(2026-12-06)*
