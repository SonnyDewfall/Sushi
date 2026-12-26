**A port a stopped listener was still opening makes no link.** #424 made a
port left reading past its listener's stop only read and report its links
(`retire_ports`), but a port opened after the stop, by a listener whose
thread was in its open as the agent stopped it, took the era current at
its open and could still make or take down a link, and record a hold, for
a listener that had gone (#424's review). Each `Listener` now keeps the era
it was made in, and the ports its thread opens take that one
(`midi_listener._OPENING`, kept for the thread so the agent's opener and
every stand-in keep their `open_port(name[, link])`); a port opened on any
other thread takes the current era, as before. A listener stopped before
its thread runs opens nothing. Three tests in test_midi_listener.py: an
opener that sets the stop and retires the ports before it makes the port
(its port makes no link, and says why), the listener made after a stop
(linked), and a stop before the thread runs (nothing opened); the first
and last fail with the change taken out. And one in test_agent.py, through
the agent: a port left reading after `_midi_stop` sees Sushi come up and
makes no link, and the next port links it; it fails with `_midi_stop`'s
`retire_ports()` taken out (#441's review). Shown against the stand-ins for
alsa-midi only; not run with a sequencer. *(2026-12-25)*
