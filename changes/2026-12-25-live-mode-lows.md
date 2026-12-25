**Live mode's Lows (#420's re-review).** There were four.

**Before:**
- Live mode could be turned on beside a run still holding the retired Open
  Stage Control panel, whose own record bar records outside the agent.
- An off that could not be written said "the next agent starts as that
  file says", while the file still said on. The next agent then came back
  on without saying why.
- Any refusal of the live arm was said to come from a recorder older than
  the agent.
- Two refused paths of the recorder status check were untested.

**Now:**
- **Beside such a run, turning live mode on is `409 panel`:** restart the
  rig first. Live mode is left off and nothing is written. Turning it off
  is never refused.
- **An off that cannot be written takes the file away instead,** since no
  file is off too, as a full disk still allows. Where the removal fails as
  well, the agent says the next agent starts in live mode again. That next
  agent, finding the file says on and its folder cannot be written, says
  so: in `problem`, and in the `409 live` refusals.
- **Only `bad_request` is said to be the older recorder.** Any other refusal
  is given in the recorder's own words.
- **The two refused paths are tested.** A recorder the state file names
  that times out on its status leaves live mode off (`502 take_running`).
  One that is down lets it go on.

Nine mutants, one for each fix, are all caught.

Lane 5 made the first commit of this (24 Dec): the panel refusal, the
plainer off message, the `bad_request` check and the two tests. The file's
removal and the next agent saying why came after.

Tested against the stand-in recorder and Sushi only; not run on the rig.
*(2026-12-25)*
