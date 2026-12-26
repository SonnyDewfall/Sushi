**Old page, part 3: the band's jump list, the rack's setlist buttons and
Add channel's call removed.** The owner left Add channel off the desk
(ADDCHAN, 5 Dec 2026), and the stage's song band and the rack's setlist
panel went with the old screens, so rig.js's decisions for them that
nothing on the desk calls are removed: `addChannelCall` (Add channel's
call), `jumpCall` and `bandSongs` (the band's list of songs to jump to),
`setlistActs` (the rack's Play, Go and Leave), `gapAt` (the rack's drop
gap) and `rigMatch` (the old Rigs search). The desk's own setlist and
song calls, `setlistSongsCall`, `songsBody`, `setlistRows`, `songBand` and
`newRigCall`, stay. A reachability check over the static files leaves
only `eqX` and `eqOctave` unreached, which the visualiser's work has. The
agent's routes stay: `POST /rigs/<name>/channels/add`, which the agent
tests use to set a rig up, and `POST /rig/setlist/song`, an API route the
owner has not decided on. Tests: test_ui_song_band.py's jump and band
list tests are removed, being tests of removed code; test_ui_setlists.py
and test_ui_channel_load.py lose only their lines on removed code. **Not
run** on the rig. *(2026-12-17)*
