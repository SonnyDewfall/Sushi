**A setlist edit pressed just after Undo waits for the Undo (#393).**
*Before:* the agent puts an Undo's file back, then answers, and stays busy
until it has answered. A setlist edit pressed in that gap (Create, most
often, as the setlist's file was already back on the page) was sent, refused
409 `busy`, and said "Not created", to be pressed again. Only an edit of the
page's own in flight held the keys. *Now:* while this page's Undo is in
flight (`state.undo.pending`) the Setlists tab's keys wait as they do for an
edit in flight: New setlist, Add, Delete, each song's Up, Down, Remove and
Go, and Leave are held busy, their titles saying "Wait: the Undo is still
under way.", and a press sends nothing. A drag let go over the songs adds
nothing meanwhile either. Once the Undo has answered, one press works. The
test holds the agent, under its lock, after the Undo has written the file
back, checks that the agent refuses an edit then, presses Create, and finds
nothing sent and no "Not created"; released, one press makes the setlist. It
fails without the change. *After review.* The rest of the desk's keys
that the agent refuses while an Undo runs wait for it too: those that
already wait for another page's command, read from /health's `busy`, now
read this page's Undo in flight as `busy: "undo"` (`undoBusyHealth`),
whether or not a poll has seen it. They are the Song plate's Next and Back,
the Rig plate's Start or Stop and Save, the Rigs tab's Start and Switch,
Save as and New rig, Record, Mute all, a plugin's Add, a channel's Reload
and Messages' Restart. The rest of the page reads /health as heard. A busy
`undo` is said "Undoing" (`busyWord`). Two more tests hold the agent as
the first does, with the page's /health held as it was before the Undo (a
page between two polls): Next and Back, then Stop and the Rigs tab's
Switch, are held with why in their titles, a press sends nothing, and the
agent refuses the same command meanwhile; both fail without the change.
Left: knobs, faders and bypasses, which the agent also refuses while a
setlist or file Undo holds it, are not held, as they are not for another
page's command. *After the second review.* Once the Undo has answered, the
setlist shown is read again before its keys are live (`stale`, as when the
tab opens): they said live on the list from before the Undo, and an edit
sent on it was refused "Changed elsewhere". Until the read lands they say
"Reading…" and send nothing. Another page's Undo holds the setlist keys
too (/health's `busy: "undo"`). POST /undo is given up after 150 s
(`UNDO_TIMEOUT_MS`), past the longest the agent holds one (a restart's
120 s), so a hung one does not hold the keys for ever. The first test now
holds the read after the Undo and presses Down on it, and presses Add and
Go during the Undo; a new test has a second page's setlist keys wait for
the first page's Undo. Each fails without its change. *After the
re-review.* An Undo whose failure may have landed (a 504 or no answer:
`R.writeUncertain`), or whose answer names another step as next, has the
setlist read again before its keys are live, as one done does: a 504
after the file was back left them live on the list from before. The
desk's ported test of an edit right after an Undo now has it wait for
the read ("Reading…", nothing sent) and then go, rather than be refused
"Changed elsewhere". New tests hold Save and Mute all during the Undo,
which nothing showed (Save read from raw /health passed every test),
and press Down after an Undo answered 504 once done. Each fails without
its change. Mute all, while any command holds the agent, is a plain
disabled button and says no reason; that is as it was. **Not run** on
the rig. *(2026-12-24)*
