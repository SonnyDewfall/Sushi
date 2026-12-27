**The Rig plate follows a mute press as its key does (#482's re-review, three Nits).**

**Before:** after a Mute all press, the key showed the press's answer
until a poll begun after it read the rig again. The Rig plate still read
Sushi's mute from the poll before, so it showed the rig unmuted beside a
key saying **Unmute**. A key showing a press's answer while the agent was
not answering lost the note that said so. And the tests' shared
`hold_health` unrouted its route before letting the held /health requests
go, which fails where no other route is left, so the live mode tests kept a
copy of their own.

**Now:**
- **The Rig plate and `rigStatus` follow the held answer.** The plate reads
  **Muted · Up** in its muted tone from the answer until that poll, as the
  key does.
- **A key showing a press's answer keeps the not-answering note.** Mute all's
  and live mode's titles say both that this is the agent's answer to this
  page and that the agent is not answering, where both hold.
- **`hold_health` keeps its route while it lets the held requests go,**
  passing every later /health on. The live mode tests use it, and their copy
  is gone.

Tested in Chromium against the agent over the fake rig; not run on the rig.
*(2026-12-26)*
