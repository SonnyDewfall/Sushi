**Three agent tests finish the take they leave recording**

A full test run sometimes warned of an exception in a thread named
`recorder-writer`: a `SystemExit` from `require_numpy`, reported at a test
in `test_signals.py`. Three tests started a take in the agent's in-process
recorder and ended without stopping it: one where a rig switch is refused
and the take is meant to go on recording, one that asks the agent whether a
take is recording, and one in `test_agent_live_mode.py` whose stop is made
to time out on purpose. Their takes' writer threads ran on for the rest of
the run, draining an empty buffer, and when `test_signals.py` hid numpy to
check its message, a writer's next read met it. With the earlier test run
before the numpy one, the warning came 10 times in 15; now it comes 0 in 15.

Each of the three now finishes its take at the end, as the recorder process
does when it exits (`RecorderCore.close`), and checks that no take writer
is left running. Across the whole fast selection these were the only tests
that left one running. No take's writer was seen outliving its stop: in all
three, the take was never stopped. Nothing in the recorder changed.
*(2026-12-26)*
