**Recording groups' follow-ups: one track count, and the uid cache keyed
to the run.** #416's Lows.

- **The set-up screen's track count is the compiler's.** `iosetup` kept a
  32-track count of its own from before the compiler had one. It now takes
  `rigfile.MAX_TRACKS`, and a rig past Sushi's 32 tracks is refused by
  `check_layout` in the compiler's words and with its sum (channels + the
  tuner + recording groups + the master), as `up` refuses it. Its own check
  stays as a backstop over the tracks the compiled config has, for any the
  compiler's count leaves out (none today); the docstring says so.
  `rigfile.track_count` is not imported there: the compiler's refusal
  already carries its sum, and the backstop counts the config, not the
  rig file.
- **The group tracks' uids are kept for the run** as well as the tracks
  (`Agent._group_uids`, keyed by `_run_identity`), so a rig restarted or
  switched from the command line while the agent runs, which no
  `_midi_sync` of the agent's sees, is read again from Sushi's session.
- **Tests:** `_midi_sync` forgetting the cache, a run the agent did not
  start, a group's send uid checked as well as its return, and
  `is_group_chain`'s other refusals, each failing with its line taken
  out; a grouped rig of 28 synth channels refused by `check_layout` with
  the compiler's sum, 27 fitting; and Lane 1's five tests of recording
  groups with channel amps (`test_groups_with_channel_amps.py`). Since
  #439 runs channel amps, its start test no longer expects the "does not
  run yet" refusal: it pins what the run prepares, a Carla project for each
  amp and each NAM wired in front of its own channel, the dry channel and
  the tuner hearing input 1 straight.

Shown against the stand-ins and the compiler only; not run on a running
grouped rig. *(2026-12-25)*
