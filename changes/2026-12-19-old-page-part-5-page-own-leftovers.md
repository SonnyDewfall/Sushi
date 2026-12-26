**Old page, part 5: the page's own leftovers in app.js.** What the old
screens drew and the desk never does goes from app.js: the level and strip
updaters (`window.sushiRigUpdaters` counts the rack, the amp and the
master); the offers on activity results, which the desk never draws (the
pedal panel's Save & assign and `saveThenAssign`, the wiring result's
Reload or Restart and `startReload`, the failure line's action and Add
amp's offer), while an outcome's own `offer`, which a key's second press
sends, stays; the activity zone's questions (`actAsk`), since the desk asks
on its armed keys, with `wiringActivity`'s and `loadActivity`'s and the
load panel's `ampAsk`; `restartForEdit` and the restart confirms, which
nothing set. rig.js's `songBand` loses `canOpen`, its `locked` option and
its own Leave, since the desk's Song plate and Back key always passed
`locked` and Leave is the Setlists tab's; `setlistSong` becomes
`setlistLeave`, its one call. test_ui_song_band.py drops its lines on
those three, the rest kept. Four desk tests (keys, rest, rig, panel) and
the amp's drop their checks that an op is or is not in test_ui_desk.py's
frozen `OLD_LOCK_OPS`, which were constant once the lock went; each keeps
its check of Play's rule, and test_ui_desk.py's test holds Play to every
op in the list. web-ui.md notes that ADDCHAN's and STEPS's tests were
removed, and midi.md says a refusal for unsaved work is saved on the
desk's Save key. **Not run** on the rig. *(2026-12-19)*
