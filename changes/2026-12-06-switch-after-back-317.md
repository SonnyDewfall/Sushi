**The switch after Back (#317).** With master merged in, Back is on
the Song plate, under Next. Its two old-page ids move to section 1 of
`tests/REPLACED-TESTS.md`, both ported (part), and their old tests are
removed with their rows. `test_back_goes_to_the_song_before_and_round_from_the_first`:
the song before, the skip over a missing song and not an Undo step are
held by `test_ui_desk_back.py`; the round is not, because the desk's Back
stops at the first song (the owner was told and has not asked for it to
go round). `test_back_and_leave_in_the_slim_row_keep_the_focus`: Back's
focus is held; Leave's is not, the desk's Leave being the Setlists tab's.
The table holds 516 ids and section 4 none: no old-page test is left
failing. `POST /rig/setlist/back` is used again, by #317's Back, so it is
no longer flagged as a route the page does not call; `POST
/rig/setlist/song` and `POST /rigs/<rig>/channels/add` stay flagged.
`freeze_health` in `test_ui_song_band.py`, which the switch had removed
with its last users, is back for #317's tests. **Not run** on the rig or
on a phone. *(2026-12-06)*
