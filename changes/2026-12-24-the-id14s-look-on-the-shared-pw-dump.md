**The iD14's look on the shared `pw-dump`.** /health's iD14 check (#405,
`agent.id14`), once a minute at most, read a `pw-dump` of its own. It takes
the one the graph's looks share now (`patchbay.SHARED`, up to a minute old,
never the one it had), its own when none is kept, and none at all where the
machine file's monitor output is not an iD14's, as `doctor.id14_now` reads
none there. A dump that cannot be read is left to `id14_now`, which reads,
and says why, itself. Tested with stand-ins, not on the rig. *(2026-12-24)*
