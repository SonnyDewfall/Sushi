**Pickup day checks for its own files at step 1, and can put plugin-ports.txt
back without losing an edit already in it.** These are the fixes from #483's
review:
- **Step 1** lists `day-ports.txt` and `ksvoice-midi.ttl`, which the preamble
  now names, so a laptop on an older master stops there and not in Part 5.
- **Step 2** records `git status --porcelain` for plugin-ports.txt. At the
  end, a file that was clean is put back with checkout. One that already held
  Sonny's edits loses only the block the day appended: a python3 one-liner
  that removes it only if the file ends with it, and stops otherwise. The
  diff is shown again afterwards.
- **The duplicate check** says that a count of 3, with the writeup recording
  an earlier append, means the append is done.
- **ksvoice's `1 1` line** goes in with the other two even when Part 6's
  bundle isn't built, recorded as unchecked, so the file is appended and
  taken out as one block.
- **The preamble** names the plugin-ports.txt edit among what the session
  asks before doing.

test_pickup_day_rigs runs the put-back command as the doc writes it, against
a table that already holds an edit and one that doesn't end with the day's
lines. It also checks the grep's 0 and 3, step 1's files, and that step 15's
example is the split it compiles. Not run on the laptop. *(2026-12-26)*
