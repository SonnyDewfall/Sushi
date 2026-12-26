**An amp per channel (#128), part 4: the review's fixes.** *Before:* a knob of a
channel's own amp was in Undo's live log but was not a step of the page's one
Undo. So the page could not offer it, and an earlier step was given up on as too
old. A refusal for unsaved changes named it "channel_amp". A restarted Carla
that exited before its links were looked at was reported ok with no amp
playing, both for a channel's amp and for the shared amp. A save on a rig whose
shared amp's Carla had not started said the rig had no shared amp. *Now:* a
channel amp's knob is a step, labelled "<channel> amp <knob>", and a drag of one
knob of one channel is one step. A refusal names it in words. A Carla gone
before its wiring look is a failure: the channel, or the guitar, is linked dry,
the restart answers 502, and the dead pid is not signalled again. The save's
wording follows the rig as compiled. New tests cover the single-channel
restart's guards as the shared amp's are covered, `busy` during a restart, a
send that fails, and what a live switch carries over. *(2026-12-25)*
