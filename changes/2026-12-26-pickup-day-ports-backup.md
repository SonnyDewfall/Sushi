**Pickup day puts plugin-ports.txt back from a byte-for-byte copy taken before
the append.** #483's re-review found that the earlier put-back could wipe or
mangle Sonny's own edits:
- an empty day-ports.txt emptied the file;
- `assert` is off under PYTHONOPTIMIZE;
- appending to a file with no final newline joined two lines;
- reading and writing the text lost CRLF.

Now the session:
- copies the file with `cp -p` to ~/midi-spike/plugin-ports.txt.before
  before appending, keeping a copy already there, so a resumed day keeps the
  first day's;
- stops if the file is not empty and its last byte is not a newline, rather
  than adding one;
- at the end shows the diff against the copy and asks, then restores it with
  `cp -p` and shows `git diff`, which should be Sonny's own edits alone.

An edit Sonny makes to the file during the day is lost by the restore, and the
doc says so. The checkout branch, the one-liner and step 2's porcelain record
are gone. test_pickup_day_rigs runs the doc's commands through bash with a
temporary HOME: backup, newline check, append, `grep -c` and restore. It runs
them on a clean file, one with an uncommitted edit, CRLF lines, an empty file,
a file with no final newline (which stops) and a resumed day (whose backup is
kept). It holds each command to the doc's text. Mutants killed: a backup that
overwrites, no newline check, and a restore that drops CR. Not run on the
laptop. *(2026-12-26)*
