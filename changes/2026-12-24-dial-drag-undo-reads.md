**Flaky tests on master: Undo read while a dial's write was in flight, and
a drag that paused.** `test_a_dial_dragged_neither_flickers_undo_nor_reads_it_until_it_rests`
failed in 6 to 8 runs of 10 under 4 busy loops, for two reasons, read
from the page's own log of its writes and reads. *The page.* The pause
before GET /undo is read again (`UNDO_READ_MS`, 150 ms) ran from the last
write landing, so when the next write was still in flight 150 ms later
the page read Undo mid-drag (each such read in the log came 151 to 155 ms
after a landing, with a write out); the poll's own read of it was not
held back while a write was in flight either. Now a write sent stops the pause, nothing reads Undo while one of
the page's writes is in flight, and the pause runs from the last landing
with none outstanding (`undoReadLater`). This is the desk stack's change
of 11 Dec, the same code on master's page, with its test of a write held
600 ms mid-drag, which fails against master's page before it, 3 runs in
3. *The test.* It drags with 40 ms between moves by its own clock, and
under load the page saw up to 430 ms between two writes: the drag had
paused past `UNDO_READ_MS`, and the read the page made then was the one
it should. With the page's fix alone, the old test still failed 3 runs
in 10 that way. Both tests now hold the page to its rule
(`undo_read_too_soon`): no read with a write of its in flight, or within
`UNDO_READ_MS` of the last landing. A page that read Undo on each write,
or while one was in flight, still fails them. *After the drag.* "One to
three reads" in the 1.5 s after counted the page's own read and its
polls', each of which reads Undo for a step made elsewhere: two polls
most often, and a third where a poll began as the page's read did, or a
push of the drag's last writes polled again (2 runs in 14 under load,
each with 4 reads, every read but the page's own after a poll's GET
/health). Each read is now told by its caller (`readUndo` or `poll`,
from the stack), and the page's own once the dial rests must be exactly
one. *A dial not yet drawn.* Both tests measured the dial with
`bounding_box()`, which does not wait, and found none once in 40 runs
each under load; they now wait for it to be visible. **Not run** on the
rig. *(2026-12-24)*

