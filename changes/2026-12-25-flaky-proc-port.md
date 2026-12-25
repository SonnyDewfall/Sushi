**The proc readers' test finds a port free for both UDP and TCP.**
`test_the_proc_readers_find_this_process_holding_a_port_it_binds` (#439)
failed once in a full gate. It bound TCP to the port the system had just
given a UDP socket, and that TCP port can already be held: an
`EADDRINUSE` in 29 of 2000 runs of its body alone, 77 of 1000 beside four
busy loops, and none of either since. It now tries another
pair, as `carla_fake` already does for the same reason (a refused listen
too, which a bind beside a socket on the port not yet listening can be
followed by), and its
assertions are as they were. The code it tests was not at fault.
*(2026-12-25)*
