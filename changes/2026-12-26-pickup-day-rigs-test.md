**A test compiles pickup day's synth rigs before the day.**
`tool/tests/test_pickup_day_rigs.py` builds each rig of steps 12 to 16 as
Part 5 says: clean.yaml's board channel and shared amp, the synth channels at
-18 dB, and the FBV's pedal on the first one's volume. The rigs are
string-machine, ksvoice-midi, mda JX10, the split by string (MIDI channels
0–3 and 4–5) and ksvoice on the guitar channel. Each goes through
`iosetup.check_layout`, the agent's `/layout/check`, against the frozen
machine with a pickup, using the table as `day-ports.txt` appended leaves it
and with no bundle built. It also checks:
- that four of those rigs are refused on the committed table alone;
- that JX10's isn't;
- that ksvoice itself is still refused at the head of a synth channel;
- that each of ksvoice's lines matches its TTL;
- that the day's lines aren't in the committed table;
- that pickup-day.md quotes the append command and every line.

clean.yaml is frozen for it as `tests/fixtures/pickup-day/clean.yaml` (master's,
26 Dec, pinned in CHECKSUMS). A `rig_setup` test says when the live one
differs. Mutants killed:
- a missing or wrong line in day-ports.txt;
- the compiler taking any plugin as a synth;
- the step losing its command;
- the committed table gaining string-machine.

It shows that the rigs compile and wire, not that Sushi loads them or that
they play. *(2026-12-26)*
