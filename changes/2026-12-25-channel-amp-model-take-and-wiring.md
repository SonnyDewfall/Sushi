**An amp per channel (#128), part 5: one channel amp's model, its take,
and its wiring.** *Before:* a channel's own amp could change model only in
its rig file, with a reload. A take carried the channel amps as compiled, not
as they played. Nothing said whether a channel amp's links were made.
*Now:*
- `POST /channels/<name>/amp/model` changes one channel amp's model by
  restarting that channel's Carla alone. The other channels play on. If the
  new Carla does not start, the previous model is brought back. Undo takes
  the change back, and a save writes the model the channel plays.
- The state file records each channel amp's model, and the ones chosen over
  the rig file's. A restart keeps the chosen ones, as it keeps the shared
  amp's `--amp-model`, and a chosen one rules out a live switch.
- A take carries each running channel amp as last sent: its model and its
  knobs. One that is not running is kept as compiled, and the take says so.
- `GET /channels/<name>/amp` says whether that amp's links are made
  (`wiring`). `/health` says it of each channel amp (`channel_amp_wiring`),
  and drops a channel's "THE AMP OF CHANNEL … IS NOT WIRED" start warning once
  a later look finds its links made.
- Undo's history (`POST /undo`) now has a channel amp's knob and model
  changes as steps.

A previous model's Carla, put back after a new model failed, that exits
before its links are looked at is not said to be brought back: the channel is
linked dry, and its pid is not signalled again. Not run on the rig: a real Carla restarted on a new model, a take of channel
amps, and the links read through pw-link. The desk has no control for any of
this yet. *(2026-12-25)*
