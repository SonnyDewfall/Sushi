**A start with `--amp-model` on a rig of channel amps gets no amp warning
before it is refused.** `--amp-model` sets the one shared amp, and
`amp.prepare` refuses it for a rig whose channels have amps of their own.
The check before a start (`plugins.starting_amps`) asked for the channel
amps all the same. With NAM missing from plugins/, a user saw "channels …
will have NO AMP", and then the start was refused. The warning described a
start that never happens.

`starting_amps` now follows `prepare` here: with `--amp-model` and channel
amps, no amp starts, so none is asked for and no amp warning is given.
`prepare`'s refusal is what the user sees. The check runs before
`prepare` in `rig.prepare_launch`, so the only change is the warning that
came first.

New in test_plugins.py: that case in the channel-amps table, and a test
that the compiled two-amps rig with `--amp-model` and NAM missing gets no
warning and no refusal from the check, while `prepare` refuses it. Both
fail on master's code. *(2026-12-26)*
