**In a setlist on the desk (the owner's evening of 8 Dec 2026).** Two
complaints: it was hard to tell a setlist was playing, and stepping on
through it brought in songs that were never put in it. *The extra songs.*
The evening's play log has it: the setlist moved on by C to its third
song, five pedal assignments on that song's rig, a stop of the rig and a
start of it six seconds later (counted as `POST /rig/up`, no
`/rig/restart`), after which the samples follow no setlist, and C then
went to the next two rigs in config/rigs/ by file name, neither in the
setlist. The desk has no Restart, so a restart there is Stop and Start,
and Start sent `POST /rig/up` with the rig's name alone; `rig.down` clears
the state file and `up` writes it afresh, so the run came up in no
setlist and C, whose job is Next, stepped through every rig. No setlist
file was written; only the record of which one plays was lost. The page
now keeps the setlist the rig up was playing, in this browser as it keeps
the last rig (`R.deskSetlistKept`, `sushi-rig.last-setlist`), and a Start
of that rig sends `setlist` and `song` with it (`R.deskStartResume`), its
title saying so; a Leave, or another rig started, drops what was kept, and
a Start the agent refuses as `gone` drops it too. The stand-in's `up` now
follows only the setlist it is asked for (`UiSave.came_up`), as `up` does,
which it did not model before; the phone's walk through the rig down and up (`test_ui_desk_phone.py`) now brings the rig up in the setlist it found it in, as the desk's Start does, since its song states that follow need one playing. *Being in one.* While a setlist plays the
Song plate's legend says "Setlist" (else "Song"), the well is lit amber
and its count bold amber (`R.deskSong`'s `playing` and `legend`), and its
title says how to leave: the well opens the Setlists tab, whose Leave is
live in Play. Only words and light change; nothing on the plate moves
between the two. Tests in `test_ui_desk_in_setlist.py`: rig.js's keeping,
resuming and the plate's words, the log's sequence in Chromium against the
agent's real MIDI listener on a stand-in FBV, a Start after a Leave, and
the plate at 1280x800 and 390x844 with Leave pressed from it. *Left as it
is.* Mute all is lost through a Stop and a Start the same way. A Leave key
on the plate itself would need room the column does not have. **Not run**
on the rig, a real FBV or a phone. *(2026-12-08)*
