**Playing out: the sleep lock, in the guide (from #339).** *New.*
playing-out.md's "With the lid closed" says that a rig that is up holds a
systemd sleep, idle and lid-switch inhibitor as `sushi-rig`, so the laptop
should not sleep or suspend on closing the lid; that logind can refuse it
(possible with the agent as a user service), when Start's notice says "1
warning" and the laptop may still sleep, which starting with `sushi-rig up`
from a terminal avoids; and that `systemd-inhibit --list` shows it. As
agent.md has it since #339 merged (`--what=sleep:idle:handle-lid-switch
--who=sushi-rig`, "Started *rig* · 1 warning"), checked against it after
the merge. **Not run** on the rig. *(2026-12-09)*
