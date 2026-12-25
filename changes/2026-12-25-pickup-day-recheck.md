**The pickup-day prompt, re-checked against master.** *Before:*
`docs/design/pickup-day.md` was written before live mode (#420), the
switch check (#426), amp per channel (#417) and the set-up back end (#418),
and it had five mistakes that would have stopped the day or misled the
session:
- It never checked live mode, so the takes in steps 12 and 13 would be
  refused if live mode was still on from a gig.
- It copied clean.yaml's board channel without the rig's shared `amp:`, so
  the guitar would play dry.
- It ran `aseqdump -p` with names, which the machine-file page says works
  only by luck.
- It read the pickup's state from `sushi-rig status`, which says nothing
  about MIDI.
- It started an agent for each rig and never said how to get from one rig
  to the next.

*Now:*
- **Live mode:** the prompt reads it at the start (from the agent, or its
  state file), asks Sonny before turning it off with `curl`, and offers to
  put it back at the end. The writeup records both states.
- **One agent:** the session checks for an agent already running and uses
  it, and moves between rigs by `down` and `up` or by a switch. A switch
  that would not come up is refused with `rig_problem`.
- **The amp:** the shared `amp:` is copied with the board channel, and no
  channel gets an `amp:` of its own.
- **`aseqdump`:** it takes port numbers, read again after each replug.
- **MIDI state:** it comes from `/health`'s `agent.midi`.
- **The minor items:**
  - probe and lv2ls run with the rig's LV2_PATH, and Part 6 points at
    supervisor.py for it;
  - latency.py allows for the dry stems' unmeasured 5 ms;
  - once #428 lands, latency is measured only on a rig that was started,
    not one a channel was added to live;
  - once #416 lands, pickup-day rigs have no recording groups;
  - a rig's `midi:` map leaves C and D, which have jobs;
  - an optional `label:` on the pickup;
  - each rig is checked with `POST /layout/check` before it is shown, with
    the agent started first, once, before any rig is up.

Step 1 also checks for midi-rig.md's "Which synth: the #289 findings", the
second prerequisite.

`docs/guide/recording.md` now says that nothing records in live mode, and
how to turn it off until the desk has its switch. The prompt's
prerequisites are unchanged: `tool/spikes/synth_pick/` and midi-rig.md's
"Which synth: the #289 findings" are still only on claude/synth-pick.
Untested: the prompt has still not been run, and nothing was tried with a
pickup.
*(2026-12-25)*
