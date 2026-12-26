**Three tests for a channel amp's chosen model, from part 5's review.**
*Before:* nothing showed any of these three. A new run reads a channel's
chosen model from the state file, so the agent says, saves and records the
model the channel plays, not the rig file's. A restart onto a rig where that
channel has no amp of its own drops the choice for good. A put-back Carla is
recorded only once its links are made. *Now:* one test each: the agent's GET
and a save after a restart that kept the model, a restart onto a rig without
that channel's amp, and a put-back Carla that exits before its look. Each
fails without the code it pins. *(2026-12-26)*
