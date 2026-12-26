**Old page, part 4: the old screens' lock removed.** Play is the desk's
lock, by its own rule (`PLAY_RULE`, `playHeld`), and every live caller of
the old lock passed it nothing, so rig.js's lock goes: `lockRefusal`,
`LOCK_OPS`, `STRUCTURAL` and `SETLIST_LOCKED`; the `locked` option of
`ampCard` and `addAmpOffer`, which the desk never passes (it holds Amp on,
Add amp and the model by `playHeld`); `undoButton`'s `screen` and its
"stage" branch, with the `screen` the page's Undo carried to it, always
"desk"; and Help's `from` for the stage, the rack and New rig, so a link
names only the desk (the guide's Back still takes the old screens' `from`
from a link kept elsewhere). `undoButton`'s `locked`, which is Play, stays.
A reachability check over the static files leaves only `eqX` and
`eqOctave` unreached. The six desk tests that read `LOCK_OPS` to hold
that Play holds everything the old lock refused now read a frozen copy of
it, test_ui_desk.py's `OLD_LOCK_OPS` (checked equal to `LOCK_OPS` before
it went), so none is weaker; test_ui_desk.py's test of it asks
`playHeld` of each op, locked and not. Tests of the old lock's own words
go: test_ui.py's `test_the_lock_refuses_structure_and_lets_sound_through`,
and test_ui_stage.py, whose one test left was the stage's lock; the lock
lines in test_ui.py's two amp card tests (and its model picker's locked
case), test_ui_channel_load.py,
test_ui_channel_remove.py, test_ui_midi_assign.py, test_ui_reload.py and
test_ui_setlists.py go, the rest of each kept. test_ui_help.py asks the
desk's links, and that an old screen's is no longer carried. web-ui.md
names `OLD_LOCK_OPS` where it named `LOCK_OPS`, and ui_fake.py's note on
32-bit values names the desk's ported stage tests. **Not run** on the rig.
*(2026-12-17)*
