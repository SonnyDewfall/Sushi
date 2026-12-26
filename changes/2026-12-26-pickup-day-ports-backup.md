**Pickup day puts plugin-ports.txt back from a byte-for-byte copy taken just
before the append.** #483's re-reviews found that the earlier put-back could
wipe or mangle Sonny's own edits:
- an empty day-ports.txt emptied the file;
- `assert` is off under PYTHONOPTIMIZE;
- appending to a file with no final newline joined two lines;
- reading and writing the text lost CRLF;
- a copy kept from an earlier attempt undid edits Sonny made after it.

Part 5 now runs in this order:
1. The duplicate count.
2. At 0:
   - a newline check, which stops rather than adds one;
   - a fresh `cp -p` copy to ~/midi-spike/plugin-ports.txt.before, overwriting
     any older one;
   - the append;
   - the count again, which should be 3.
3. At 3, a resumed day: no copy and no append, and a stop if the copy to
   restore from is missing.

At the end the session shows the diff against the copy and asks. Then it
restores the copy with `cp -p`, shows `git diff`, which should be Sonny's own
edits alone, and removes the copy so none is left stale. An edit Sonny makes
to the file between the append and the put-back is lost by the restore, and
the doc says so.

test_pickup_day_rigs runs the doc's commands through bash with a temporary
HOME, using real grep, cp, tail and diff:
- day 1 on a clean file, an uncommitted edit, CRLF lines and an empty file,
  each restored byte for byte;
- an edit between days, kept by day 2's put-back;
- a stop for the newline, then Sonny's fix, kept;
- a resumed day restored from day 1's copy;
- a resumed day with no copy, which stops.

It holds each command, and their order in Part 5, to the doc's text. Mutants
killed: a copy kept from before with no removal, a resumed-day check that
always passes, and the copy moved ahead of the newline check. Not run on the
laptop. *(2026-12-26)*
