**The setlist kept through a stop, third review.** *Before:* "no rig up"
was read from `describe_rig`'s `running`, which is false for a rig
orphaned (its holder dead, Sushi still sounding: what `up` tells the
player to stop) and one gone (a stale state file), so their stop, or a
failed recovery restart, dropped the setlist their state file named. A
record the agent would refuse to play on in (too old, the setlist changed,
the rig renamed) still made its rig the desk's Start. *Now:* only a `down`
or restart with no state file at all (verdict `absent`) leaves the record
alone; orphaned, gone and running rigs keep what their state file names. A
refused record leaves Start to this browser's own last rig, where it has
one. agent.md says that after a `--direct` session Start still prefers the
record's rig. Tests: a stop of an orphaned and of a gone rig, a failed
restart of a gone one, and the refused record's Start; each shown failing
with its change taken out, the first with the review's probe too. **Not
run** on the rig, a real FBV or a phone. *(2026-12-09)*
