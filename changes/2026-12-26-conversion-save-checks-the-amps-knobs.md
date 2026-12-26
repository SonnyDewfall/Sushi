**A rig save that writes amp knobs refuses knobs changed since it read
them.** *Before:* after an Amps conversion in Set up (shared amp to an amp
per channel, or back), the save sends each amp whole, plugin and knobs,
and they are written over the file's. The layout hash covered only each
amp's model and input. So knobs saved elsewhere meanwhile (the shared amp
turned on the desk and saved) were written over with no refusal: each
channel got the old knobs, and the shared amp, new knobs and all, went.
*Now:* `GET /rigs/{name}/layout` also answers `amps_hash`, of every amp's
plugin and knobs, read by the same reader (`_amp_rest`) that `with_layout`
keeps them by. A save whose layout writes knobs (`layout_gives_knobs`)
must send it back (a 400 without), and under the rig files' lock a file
whose amps differ is refused, 409 `stale`, nothing written. A save that
writes no knobs needs no amps hash and is not checked against one, so knobs
saved elsewhere are still kept (#445's review, M2, whose test passes
unchanged). The answer gives both hashes as written. The set-up screen
sends the amps hash it read, and Read again reads it afresh. The desk sends
it too. Tests: the reviewer's case in the agent and in Chromium, a
conversion that goes through when no knob changed, the 400, a plain save
after a knob change, and the hash's own cases. Left as is: a file with no
`master.output` that another writer gives one is refused, though a save
would not touch it, because the layout hash reads the key as absent. That
refusal is safe. *(2026-12-26)*
