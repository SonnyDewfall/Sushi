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
tests. **Not run** on the rig. *(2026-12-25)*
