**An amp per channel (#128), part 4: the agent drives each channel's own
amp.** *Before:* the agent knew only the shared amp. A channel's own Carla
could not be read or set. Any change to a channel amp in a live switch
reloaded the rig, and a save left its values as compiled. *Now:*
- `GET /channels/<name>/amp` and `POST /channels/<name>/amp/parameter` read
  and set a channel's own amp, held as what the agent last sent it. Undo
  takes a change back.
- `POST /channels/<name>/amp/restart` starts that channel's Carla again
  alone. Its dry links go first, and the other channels play on.
- A live switch sets a channel amp's levels as steps. A channel gaining or
  losing its own amp, or changing its model, still reloads the rig, and says
  which channel.
- A save writes each channel amp's values into its own `amp:`.
- `top` and `doctor` see each channel amp's nodes.

A channel's model is still changed in its rig file, and a take carries the
channel amps as compiled. Not run on the rig: the node names under pw-jack,
and the restart with qpwgraph's links. *(2026-12-24)*
