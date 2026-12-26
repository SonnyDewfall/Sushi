**Undo's read after a refused write, and after a write that never
answers (#436's review).** Two gaps the review of #436 found in when the
page reads GET /undo again. *A refused write.* A write sent stops the
pause before the read, but no test showed it: with each write answered,
the landing restarts the pause anyway, so without that stop every read
still kept the rule. A refused write makes nothing stale and restarts
nothing, so the pause begun by the write before it ran on and read Undo
about 50 ms after the refused one's answer. A new test drags a dial a
move every 100 ms, every other write refused, each answered before the
next goes, and holds the page to no read within UNDO_READ_MS of any
write's answer: it fails without the stop (3 runs in 3); with every write
answered it passes without it, as it must. *A write that never answers*
held Undo's read back for good, and a long switch did for its whole
length, since a write's fetch has no limit. The desk stack's change of
11 Dec (the review of #357) is now on master's page too, the same code:
a write in flight holds the read back only UNDO_WAIT_MS (3 s) from when
it was sent (`undoHeld`, `R.writesHoldUndo`), with its two tests; the one
of a write held unanswered fails without it. The desk stack already has
the 3-second hold, and not the refused-write test, which reaches it with
master (as do `waited` and `let_go`, already there: merging master in
keeps one copy of each). *A dial not drawn.* The drag tests read the
dial's box with `bounding_box()`, which found none once in 20 runs under
load even just after the dial was seen visible, as it was redrawn between
the two; they now read it in the page, waiting until it has one
(`dial_box`). Under 4 busy loops, 20 runs in 20 of each of the four
tests. *The review of this change* found the refused-write test failing
one run in ten under load: a poll read GET /undo 38 ms after a refused
write's answer, the drag having paused 199 ms and the page read once. The
page was right: a refused write makes nothing stale, so no pause runs and
a poll reads. The test was wrong, holding a poll's read to the pause as
it did the page's own, and counting the one read once the dial rests from
the last write even when that one was refused and the read had come
before it. Each write's status is logged now: the page's own reads are
held to UNDO_READ_MS after every landing, refused or not (still failing
3 runs in 3 without the stop), a poll's only while an answered write has
landed since the last read, and the read at rest is counted from the last
answered write. Under 20 busy loops (load average about 24) the test as it
was failed 2 runs in 20, both the reviewer's case. With the poll's rule
alone it failed 1 in 20, on the read at rest after a refused last write;
with that counted from the last answered write too it passed 30 in 30. A
write landing beside
one hung past 3 s has Undo read once the writes pause, UNDO_READ_MS after
it, not at the next poll (`undoReadLater` asks `undoHeld`, not whether any
write is in flight): a new test fails 3 runs in 3 with the in-flight check
put back, and passed 10 runs in 10 under the same load. `dial_box` gives up after 10 s, naming the dial. *Known, not
fixed here* (from the change of 11 Dec): a stuck write still holds a
push's read back for as long as it hangs (`settlePush` waits while any
write is in flight), so meanwhile only the poll reads another device's
changes. **Not run** on the rig. *(2026-12-25)*
