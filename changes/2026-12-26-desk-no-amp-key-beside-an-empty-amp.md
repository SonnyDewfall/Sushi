**The desk offers no amp key beside an empty or blank `amp:`.** *Before:* a
rig file with an empty or blank rig-level `amp:` and a channel's own amp
read as the shared amp's form with an amp in it. So the channel's panel
said "Shared amp" and offered Remove amp from behind the shared amp. With a
blank `amp:`, a press wrote `amp: none` over the channel's own amp, its
model and knobs. With `amp: {}`, it met a shape error that did not say what
was wrong. *Now:* while the file's rig-level `amp:` is empty or blank, a
channel's panel offers neither form's key. It says "Empty amp: in file",
and its key, off ("Not offered"), gives the compiler's reason and that Set
up's Amps, or the shared amp's model there, mends it. A press writes
nothing. With no channel amp in the file, the old card's Add amp is still
the offer, and it replaces the empty `amp:`. Tested in Chromium for both,
with the reading checked against the compiler's. *(2026-12-26)*
