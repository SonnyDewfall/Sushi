**Playing out: the sleep lock, in the guide (from #339).** *New.*
playing-out.md's "With the lid closed" says that a rig that is up holds a
systemd sleep, idle and lid-switch inhibitor as `sushi-rig`, so the laptop
should not sleep or suspend on closing the lid; that logind can refuse it
(possible with the agent as a user service), when Start's notice says it
has a warning and the laptop may still sleep; that a desktop holding the lid
switch itself (gsd-power) can still suspend it before systemd 257; that the
lid setting below holds either way, so set it too; and that
`systemd-inhibit --list` shows the lock. As agent.md has it since #339
merged (`--what=sleep:idle:handle-lid-switch --who=sushi-rig`, the Start
notice's warning, gsd-power and systemd 257), checked against it after the
merge. It offers no workaround for a refused lock: `sushi-rig up` from a
terminal goes through the agent when one answers (cli.py, `route`), so it
meets the same refusal; whether polkit grants the lock at all is untried.
**Not run** on the rig. *(2026-12-09)*
