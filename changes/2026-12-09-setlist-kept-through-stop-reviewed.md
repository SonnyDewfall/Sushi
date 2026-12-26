**The setlist kept through a stop, reviewed.** *Before:* a rig switched
off the setlist's song (from the picker or by a Program Change, which
keeps following the setlist at that song) and then stopped and started was
refused its setlist, "song 3 of test is chorus-wide now, not clean-delay",
though the setlist had not changed; Start promised a resume the agent would
refuse; the record was read before the lifecycle lock, so a Leave could
drop it between the read and the `up`; a `down` of a rig playing no
setlist left an older record behind; a renamed rig, or another, dropped the
record without a word; Leave and an `up` left a record that would not read
in place; the page said "No setlist" on the Song plate while Start would
play on in one, and after a Leave with the rig down that "the rig that is
up stays up"; a reason ending with a full stop was said with two.
*Now:* the record also keeps the rig the song named when the rig stopped
and when (`song_rig`, `at`), and a start is refused only when the setlist
changed under it, or after 12 h (`setlist.KEPT_FOR_S`); the rig off its song
comes up as itself, following the setlist at that song, off it. The record
is read for a start under the lifecycle lock. A `down` through the agent of
a rig playing none drops any record, as Leave and any `up` that brings a
rig up drop whatever is there. A start of another rig says the record was
that rig's. /health's `rig.kept_setlist` adds `refusal`, and Start's title,
and Leave's, say "won't play on" and why instead of promising. The Song
plate, with no rig up, says "Setlist test · song 3 at Start" for the rig
Start starts, unlit. The reference docs (agent, commands) and the
`--no-setlist` help say all of this, and that `--direct` neither plays on
nor drops. Tests: 6 more in `test_agent_setlist_kept.py` (24) and more cases
in `test_ui_desk_in_setlist.py`; each fix was shown failing with it taken
out. **Not run** on the rig, a real FBV or a phone. *(2026-12-09)*
