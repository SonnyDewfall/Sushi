**Restart beside "Not playing yet".** *Before:* a pedal setting that waits
for a restart said "press Stop (it asks: press it again), then Start": a
`down` and an `up`, which the owner's evening of 8 Dec 2026 shows losing
the setlist, and two presses on two keys mid-song. A restart that failed
and left no rig up lost the setlist too, since nothing kept it. *Now:* the
message's row in Messages (the line is pressed to open it) has Restart in
the place its key goes, 80 px as Dismiss is: a first press asks
("Restart?", the line saying what a second does), the second sends the
agent's `POST /rig/restart`, the busy command `restart`, live in Play as
Stop and Start are; refused over unsaved work, it asks "Drop?" and sends
`{"discard": true}`. The line itself still has no key (the owner, 5 Dec
2026), and nothing is added to the desk. The agent's restart keeps the
setlist and Mute all (`rig.restart_arguments`; tested already in
`test_supervisor.py`, `test_mute_all.py`, `test_agent_setlists.py`, so
nothing to fix there). A restart that fails and leaves no rig up now keeps
the setlist as a stop does, and the next Start plays on in it; one that
brings the rig back keeps nothing. A Restart key on the Rig plate was
measured and not added: at 1280 the top row is full (an 80 px key needs
about 82 px from another plate, or the rig's name well cut from 174 to
about 90 px, which cuts "electric_board"); at 390 the plate already uses
350 of 374 px, so it needs a second row (the plate about 56 to 64 px
taller, everything under it moved down) or the name cut. A 120 px "Restart
now" was tried in the row first and ran past it at 1280 and off a 390 px
phone; the tests now check the key inside its row and the screen, at 1280,
390 and 320. Tests: two in `test_agent_setlist_kept.py`, and in
`test_ui_desk_messages.py` the row's key, the restart in Play, the
"Drop?" path and the fit on a phone; each shown failing with its change
taken out. REPLACED-TESTS.md's rows for the old Restart offer say where it
is now. **Not run** on the rig, a real FBV or a phone. *(2026-12-09)*
