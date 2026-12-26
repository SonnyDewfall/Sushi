**Which synth for the first guitar-MIDI rig (#289): string-machine, with a
voice of our own as the likely next step, read from source and TTL.** The
candidates were mda JX10 and DX10, string-machine, Calf Monosynth,
ZynAddSubFX, Surge XT, Cardinal, sfizz, Sushi's simple_synth and a
Karplus-Strong string written for the spike (`tool/spikes/synth_pick/`).
string-machine's source keeps a controller set per MIDI channel, so one
instance can bend each string on its own; under #285's rule it is drivable,
and its TTL puts all its sound in control ports. Its bend range is 2 and can
only be changed by RPN 0. A Sushi keyboard connection drops every CC but
CC 1, so the pickup is to be set to ±2 to match, or the range sent through a
`raw_midi` connection: neither is tried. mda JX10 reads every channel alike
and its bend is fixed at ±2; DX10 bends only at a note's start. Surge XT
starts with MPE off, turned on only by an RPN or saved state. Sushi registers
only control ports as an LV2 plugin's parameters, so a config can't give
sfizz its library. The spike also holds a player plugin that sends notes and
bends on six channels in Sushi's offline frontend (whose config notes are on
channel 1 alone), and a script that renders every candidate through it. No
render result is published: they were run once on a copy of Sushi that was
not cleared for use, and are held back until Sonny decides. Surge XT's and
Cardinal's releases were fetched the same way, so their TTL isn't used
either. The table, the shortlist for pickup day and the case for and against
our own are in `docs/design/midi-rig.md`, "Which synth". Nothing was heard
and nothing ran on the rig. *(2026-12-24)*
