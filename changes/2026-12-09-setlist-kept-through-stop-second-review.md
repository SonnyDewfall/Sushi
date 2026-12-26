**The setlist kept through a stop, second review.** *Before:* a `down` or
a restart with no rig up dropped the kept setlist: a second device's Stop,
a `sushi-rig down` to make sure, a failed Start's group cleared with Stop,
or a stale page's Restart refused "no rig to restart". `rig.down` answers
0, "No rig is running.", so the agent took it for a rig stopped while
playing no setlist; the stand-in answered 1, which hid it. A kept time of
-Infinity (which JSON reads) made Start a 500 and hid `kept_setlist`, and
one ahead of the clock never aged. A phone whose own last rig was another
showed nothing of the setlist kept, and its Start started that rig and
dropped the record without a word. *Now:* a `down` or restart run with no
rig up (read before it runs) leaves the record as it is, and the stand-in's
`down` with no rig up answers 0 as the real one does. A time that is not
finite is taken as none, and one more than a minute ahead of the clock is
refused, its age not known. While a setlist is kept, the desk's Start,
the Rig plate's name and the Song plate are the rig it was kept for, where
config/rigs/ lists it (`deskStartRig`): the record is only kept while no
rig has come up since, through any device, so its rig is the last one up
anywhere; Start's title says "the last rig up, which stopped in the
setlist NAME". *Left as it is:* Restart in Messages sends no rig's name,
so a page that has not yet seen another device change the rig (about a
second, its poll) restarts the rig that is up, as Stop and the Rig
plate's keys do. The `--no-setlist` help says `--direct` leaves an older
record in place, and agent.md says all of the above. Tests: no-rig `down`
and restart keeping the record, the times, the Start rig in rig.js and
from a browser whose last rig was another; each shown failing with its
change taken out, the no-rig ones with the review's own probe too.
**Not run** on the rig, a real FBV or a phone. *(2026-12-09)*
