**A MIDI test helper that could spin for ever.** `settle` in
tool/tests/test_agent_midi.py waits for the agent's MIDI tasks by gathering
them until the set is empty. A task leaves the set by a callback that runs
after it finishes, and on Python 3.13 gathering tasks that are all done
returns without giving the loop a turn, so a finished task whose callback
was still queued kept `settle` spinning with the callback never run: the
test hung until its timeout. Seen here about one run in two of
test_agent_midi.py with two other modules collected beside it, under load;
not seen on master in eleven runs, though nothing on this branch touches
the MIDI path (the timing moved). `settle` now gives the loop a turn each
round. A wall-clock bound in one blend test (`woken and ended, not
lingered`, under 0.5 s) also failed once here under a load average of 14;
left as it is. *(2026-12-24)*
