**Recording groups, from the review (#400).** *Before:* GET /live listed a
group track as a channel, with a mix of its own, and GET /live/plugins gave
its return and send roles, so the desk drew a strip for it whose fader
POST /live/level refused. A take missing a group's stem passed `take check`.
A grouped rig was never counted against Sushi's 32 tracks, so a rig of 40
synth channels compiled to a config of 44 that Sushi 1.3.0 cannot load. A
group could be called `-a`, or a name so long its return passed 64
characters. A live pan whose left send's destination could not be read
sent the right side to the master's return, past the channel's group.
*Now:* the group tracks are left out of GET /live, its mix and GET
/live/plugins as the tuner's are, and the rack gives a reading that still
has one no strip. A take of a grouped rig needs the stem of each group with
a channel in it, at the start and in `take check`. Every rig is counted:
channels, the tuner, the groups and the master, at most 32 (`MAX_TRACKS`),
refused with the sum, so whatever compiles a rig to check its layout has
the compiler's count and words. A group's name matches the names' rule itself,
and its return must fit it, so a name is at most 51 characters. A live pan
reads the left send's destination before it adds anything, and refuses
with the channel as it was where it cannot. And a guard for "existing rigs
unchanged": every frozen rig, the synth fixture's included, on every frozen
machine file, config and patchbay, held by sha256 per pair in
tool/tests/fixtures/compiled-sha256.json (60 pairs, 55 compiled, 5 refused
for a role the machine lacks), the same on master as on this change, with
the step to regenerate it in tool/tests/test_compiled_unchanged.py.
*(2026-12-24)*
