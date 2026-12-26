**Live mode, from the review.** *Before:* a recorder older than the agent
answered an arm carrying `live` as a bad request, its keep buffer stayed
held, and /health showed nothing armed. With no take to start from here (no
rig, a v1 run), turning live mode on never asked the recorder, so a take it
might still hold (Sushi crashed mid-take, say) was not stopped. Live mode on because
its file would not read gave the plain refusal, with no word of why it was
on. *Now:* a refused arm is said in /health's keep buffer, and in live
mode's `problem`, which says to restart the rig. A recorder the state file
names is asked for its status when no take can start here, and a take it
holds is stopped first. The 409s and GET /record's reason carry the file's
problem where there is one. agent.md says one agent per rig, since a second
would not see the first's live mode. The three lock races the review found
untested (the switch under the record lock, Keep that's second check, the
arm loop woken on a change) each have a test that holds the recorder's
keep or stop and fires the other request meanwhile. *(2026-12-24)*
