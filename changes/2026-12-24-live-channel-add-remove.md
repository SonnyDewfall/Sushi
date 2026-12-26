**A channel is added to the running rig, and taken out, with no restart
(#400).** *Before:* adding a channel to the rig file meant a restart, and
so did taking one out: the agent's own Sushi link put in no track and took
none out (PR #238's review), though the live removal had been probed
(#190) and the add was probed on JACK (PR #421). *Now:* `POST
/rig/channels/add {"channel"}` takes a rig file's channel entry, writes the
rig file with it last (`write_rig`, comments kept, the same save path as a
removal), and switches the running rig to it. `rigfile.diff(...,
add_tracks=...)` plans the channel's track as one `add_track` step, holding
everything it needs from the compiled config: its plugins, their values,
its sends' destination (a grouped rig's group return, or the master's), its
inputs, its stem (none in a grouped rig) and a synth's keyboard
connections. `live.add_live_track` makes it in the probe's order: the
track and its plugins, the values, the sends pointed, then bypassed, 30 ms
for their ramp to run out on silence, its outputs, its inputs, its
keyboard, then the sends un-bypassed; a failure part way takes the track
out again. Before Sushi connects the input, `livechannel.link_track` links
the input's ports into Sushi's as the patchbay would at a start
(`pw-link`); a link refused fails the step. A channel taken out live
(`live.remove_live_track`, now the agent's): its sends bypassed, 30 ms, its
connections let go, then `delete_track` alone, read back, then its links
taken away. The master is no longer dipped around either: each ramps its
own sends, and a dip would touch the channels playing (`ramp.STRUCTURAL`).
Undo of an add takes it out live, and of a removal puts it back live.
Refused, before anything is written: what the compiler refuses, in its
words (a fourth channel of a rig without groups, past 8 inputs or 32
tracks); a channel with an `amp:` of its own, `channel_amp`, until an amp
per channel is built (#128 part 4). Asked as a restart (`restarts`, unless
`"restart": true`): the first synth channel on an instrument no MIDI input
is open for (Sushi opens them as it starts; a second on the same
instrument is live), a guitar channel that brings the tuner, a channel on
the amp's input while the amp runs, and removing a channel that is not the
rig's last (the tracks after it would move). A channel added live is one
64-frame chunk late into the master until the next start, which builds the
rig in the file's order (Sonny accepted the difference).

Tests: `test_live_channels.py` (the plans, against rigs compiled for real;
the commands, in order, against a stand-in Sushi, with the waits on a
stand-in clock; the links, against a stand-in `pw-link`),
`test_agent_channel_add.py` (the route and its Undo through the agent's
real switch, against `test_agent.RigLive`, which now adds a track, and a
stand-in graph), and `test_live_channels_sushi.py` (slow, in CI's image):
Sushi 1.3.0 on a dummy jackd, the agent's own commands, twenty adds and
removes in a rig without groups (plain and JX10 alternately) and twenty in
a grouped one, asserting the probe's measurements and, in the grouped rig,
that the group's stem ramps in and out with no step and that the master is
exactly its two groups. Two assertions changed with the behaviour:
`test_safety.py`'s dip now leaves out `add_track` and `remove_track`, and
`test_agent_channel_remove.py`'s pin that `Live.at` takes no track out live
is now that it adds and removes them. `test_rig_diff.py`'s table names
`channel_amp` among the reasons a pair of rig files never gives.

Run here on Sushi 1.3.0 (the release's AppImage, approved by Sonny for
local tests; CI's Sushi is what counts), with Ubuntu's mda-lv2 and the
sequencer stand-in: both slow tests passed, the playing channel exact at
every frame, every added channel 64 frames late at unity, the send's
largest step in 2 ms 0.14 to 0.25 coming in and 0.22 to 0.25 going out, no
xrun; an add took 0.12 to 0.23 s and a removal 0.10 to 0.18 s. Then 300
adds and removes on each rig with nothing recorded: no command
unconfirmed, Sushi up, and it held the tracks it started with. **Not
run:** any of it on the rig. Whether `pw-link` makes and takes away the
links there as here, and whether qpwgraph (started by `up` with `-a`) puts
back a link taken away from a channel removed live, are untried. No
machine file, rig or patchbay changed. *(2026-12-24)*
