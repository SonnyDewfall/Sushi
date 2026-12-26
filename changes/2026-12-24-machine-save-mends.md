**The machine file's Save: four small mends from #418's review (#408).**
*Before:* a rig that already failed to come up on this machine (a plugin
missing, a device it lacks) blocked every rewire of a role it named; a kind
saved offline, or with its ports unplugged, was a plain 200; a pw-dump ran
for any edit that gave `ports` or `kind`, changed or not; and a role named
as a mapping's key in a rig file was not seen. *Now:* only a rig the edit
stops coming up is refused, and one already broken is a warning only when
the edit adds no reason to its failure (after its review: an edit that
broke such a rig on a second role was saved with the warning; it is now
refused, naming the new reason); an unchecked kind is saved with a warning
that says so; the graph is read only for a role with a kind whose kind or
ports change, and outside the Save's lock, a stale hash refused before it;
and a mapping's key counts as naming a role. Not tried on the rig.
*(2026-12-24)*
