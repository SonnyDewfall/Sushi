**A new amp model whose Carla exits while its links are waited for is not
kept.** *Before:* a model change, for the shared amp or a channel's own,
recorded the new model in the state file before the look at the new Carla's
links. A Carla that exited during that wait was then reported as left
unlinked (`not_linked`), and the next `restart` brought back the model that
had crashed. *Now:* an exit there counts as a start that failed
(`did_not_start`). The previous model is put back, and the state file never
names the new one. If that Carla exits too, the guitar or the channel is
linked dry. A Carla that exited by itself is not signalled again. A new test
also pins that a live switch is planned against what the agent last sent each
channel amp: a knob moved live is put back when the next rig's file states
the running value. *(2026-12-25)*
