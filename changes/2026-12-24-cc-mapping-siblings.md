**A pedal's mapping removed live no longer takes its siblings with it
(#425).** *Before:* Sushi 1.3.0's `disconnect_cc_from_parameter` takes
off every mapping of the processor on that MIDI input, CC and channel,
whatever the parameter (`midi_dispatcher.cpp:198-206`, found from the
source in #424's review). The agent's live change of mappings
(`_midi_cc_live`) disconnected one and read back only that the one was
gone, so a sibling (another parameter of the same plugin on the same CC)
could go too while the answer said live, and the running config would
disagree with Sushi until the next restart; an undo's disconnect could do
the same. *Now:* confirmed on Sushi 1.3.0 by
`tests/test_cc_siblings_sushi.py` (slow, in the rig container): with
`eq`'s frequency and gain on CC 7, one disconnect leaves neither, while
another CC, another channel and another processor's mapping stay. After its
removes the agent reads Sushi's list and connects again each mapping of the
running config that stays at a place a remove reached and that Sushi no
longer lists (`cc_where`, `cc_unlisted`: never a second of one still
listed), before the adds. The read-back is exact at each place a remove
reached: Sushi must list there what the change leaves, and nothing else. An
undo puts back, the same way, what its own disconnects took. Tests:
`tests/test_cc_siblings.py` against a stand-in Sushi whose disconnect does
what 1.3.0's does, and `test_agent_midi_assign.LiveCC`'s disconnect now
does the same. No rig file makes siblings today (the compiler refuses a
control bound twice and two controls on one CC), so no route reaches this
yet; it guards the live path for when one does. A sibling is unmapped for
the two gRPC calls between its removal and its reconnect.

Run here on Sushi 1.3.0 (the release's AppImage, approved by Sonny for
local tests; CI's Sushi is what counts): the three slow tests passed three
runs in three. Against master's agent the same tests fail: the change is
answered live with `eq`'s gain gone from Sushi's list. Not run on the rig.

From the review: an unnamed entry at a sibling's place counts for it only
when its processor is unnamed, or is the sibling's with its parameter
unnamed (the rule #424's `cc_unnamed_alike` now takes too, and
`cc_unlisted` calls it); the read-back is exact only where a remove reached,
an add's place never; and a test pins that an undo connects nothing at a
place it did not touch.
*(2026-12-24)*
