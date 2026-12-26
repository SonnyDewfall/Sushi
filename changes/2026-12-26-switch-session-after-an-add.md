**A switch that moves channels and adds one reads the session again after the add.**
A live switch reads Sushi's session once for all its group moves (#462),
and with a channel added live (#428) the same switch also puts a track in.
The one reading now sits in what a switch's steps share (`_switch_step`'s
`context`, beside the configs a channel's wiring is read from), and a step
that changes a chain's processors or the uids (a track or a processor put in
or taken out) lets it go. A move after such a step reads the session again
rather than one from before it; an add does its own walks either way. The
plan puts its moves before its adds, so no switch it makes today has a move
after an add, and a switch of moves alone still reads the session once.
*(2026-12-26)*
