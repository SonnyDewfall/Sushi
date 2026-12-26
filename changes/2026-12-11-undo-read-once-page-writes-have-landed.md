**Undo is read once this page's writes have landed, not mid-drag.** *Fixed.*
The page reads `GET /undo` again once its writes pause for 150 ms
(`UNDO_READ_MS`), so a dial's drag is one read, not one a write. The pause
was timed from the last write that landed, and the next of a drag is sent
as that one lands: on the rig, a write slower than 150 ms had the page read
Undo mid-drag, and the poll read it too once the pause had run out. Now a
write sent stops the pause, nothing reads Undo while one of this page's is
in flight (the pause's own read, the poll's), and the pause starts from
the last landing with none outstanding (`undoReadLater`). A press of Undo
still reads at once and waits, as it did. So while a long write of this
page's runs (a rig switched), the poll does not read Undo, and a change
another device makes meanwhile shows on the key once it ends. Test: a
dial's drag with one write held 600 ms before it goes: no read of `/undo`
from the first write sent to the last landed, and the first after it at
least 150 ms on (failed 3 of 3 without the change, a read mid-drag).
From the review: a write in flight held the read back for as long as it
hung (a POST stuck on a dead phone connection, a long switch), so a change
another device made meanwhile never reached the key; one held 6 s kept it
stale throughout. A write now holds the read back for 3 s from when it was
sent (`UNDO_WAIT_MS`, `R.writesHoldUndo`), the bound a press already waits:
the key is stale no longer than that and a poll. Tests: the decision; a
bypass of this page's held unanswered, another device's change named on
the key after 3 s and a poll (4.3 s in 3 of 3 runs), not at 2 s (failed 3
of 3 without the bound). *Known, not fixed here:* the same stuck write
holds a push's read back for as long as it hangs (`settlePush` waits
while any write is in flight), so the page shows another device's changes
only at the 5 s read meanwhile. **Not run** on the rig. *(2026-12-11)*
