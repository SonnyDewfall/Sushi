**Recording groups: a rig records by group, not by channel (#400).**
*Before:* every channel's track had an output of its own, its stem, on
out 2-3, 4-5 or 6-7, so a rig had at most three channels, every channel was
recorded, and a take held a stem per channel. *Now:* a rig may say
`recording: {groups: [a, b, c]}` and put each channel in one group,
`group: a`, or in none. Then no channel has an output of its own, and each
group is a group track of the compiler's, `group_<name>`: its return, which
its channels' sends reach in place of the master's, then a send at unity
into the master's return, its own output the group's stem, the first group
on out 2-3. The group tracks come after every channel and the tuner and
before the master, the one place no group is a chunk late (the spike's
measurement, on CI's Sushi 1.3.0). A group's stem is its channels as the
master hears them, at their level, pan and mute, and a channel in no group
is in the master alone. With the outputs the master's and at most three
groups', a grouped rig's channels are held by its eight inputs alone. An
empty group keeps its track, so the outputs do not move; a take does not
record it. The take planner records the dry taps, each group with a channel
in it (`group_<name>.wav`) and the master; take.yaml says which channels
each group's stem holds, and `take check` holds the take to the rig in its
folder. The agent takes no group track for a channel and puts no plugin on
one; SAVE writes the groups back as they were; a live pan sends its new
right side where the left goes. A rig without `recording:` compiles exactly
as before: all 18 committed rigs on each of the three machine files, config
and patchbay, are byte for byte the same. schema_version stays 1. No
committed rig names groups yet, and the desk's Live switch and group
pickers are still to come. *(2026-12-24)*
