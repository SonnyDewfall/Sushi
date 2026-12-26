**The set-up screens: recording groups renamed, removed, and recorded as
the master alone (#408).** *Before:* the screens could add a group and put a
channel in it, and nothing else: no way back to a stem per channel, no
rename, no removal, and no group on the tracks plate. *Now:* "Records" is a
dropdown, a stem per channel, in groups, or the master alone (`groups: []`,
offered by name); a group's name is edited in place, renaming it on every
channel in the same save; Remove takes a group away and clears its
channels' `group:`, and the last one gone is a stem per channel again, no
`recording:`; the tracks plate lists each group, greyed with none in it,
from the check's track kinds (`rigfile.is_group_track`, `is_tuner_track`).
Saving the running rig's groups restarts it at the reload, and the line
says so, with why, before Save. Tested in Chromium against the fake rig;
not tried on the rig. *(2026-12-24)*
