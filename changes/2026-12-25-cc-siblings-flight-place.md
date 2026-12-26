**A test pins that an undo puts back the siblings at the place of the
mapping that failed (#431's review).** A remove whose disconnect takes its
place's mappings off and then fails leaves that place one the undo has
touched, even where nothing at it is undone (Sushi lists an entry there it
cannot name, which may be the mapping, so it is not connected again). The
siblings it took are connected again all the same. The stand-in Sushi of
`test_cc_siblings.py` gains `disconnect_fails_after`, as
`test_agent_midi_assign.LiveCC` has. The test fails if the flight's place
is dropped from what the undo touched. Tests only; nothing on the rig.
*(2026-12-25)*
