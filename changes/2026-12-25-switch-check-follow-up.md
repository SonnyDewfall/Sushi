**A live switch that fails into a rig that would not come up brings the old
rig back at once (#426's follow-up).** *Before:* a live switch that failed
part way restarted into the next rig without asking whether its `up` would
refuse it, so a rig that could not be wired went down, failed and came back:
the two restarts of silence the switch's check was there to stop. *Now:* the
check `up` would make is asked after a live switch fails too. If it refuses
and steps were sent, the rig it was is restarted at once at the song it was
on, and the answer (`ok: false`, `switched_back`, `rig_problem`) says that
the next rig would not come up and what plays. If nothing was sent, nothing
is stopped. A refusal now uses the words a restart's refusal uses: "plays
on" only when the rig's Sushi (and amp) are alive, else "is NOT playing",
and a problem that ends with a question ("is this its current name?") gets
no stray full stop. In the test suite, the stand-in for the check now wires
each test's own rig offline rather than passing everything, and the two
MIDI tests that switch use a temporary checkout. A test pins that a restart
switch the check refuses leaves a take recording. Tested with a fake Sushi
and a fake runner; not tried on the rig. From the review: when the old rig cannot be
taken down, the answer says it was to be restarted and could not be, that
the rig is half-switched, and either that Sushi may hold part of the next
rig (no step applied) or how many steps were; when its `up` fails, that
nothing is running and `POST /rig/up` starts a rig. A take finished before
the switch is named in the switch back and in the refusal with nothing
sent. Tests cover both failure branches and the case with no rig to go back
to, which restarts into the next rig as before. *(2026-12-25)*
