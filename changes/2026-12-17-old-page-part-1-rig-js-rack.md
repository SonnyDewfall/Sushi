**Old page, part 1: rig.js's rack and activity-zone helpers removed.**
Fourteen top-level declarations in rig.js that nothing on the desk reaches
(no call from app.js, index.html, screensaver.js or visualiser-eq.js, nor
from rig.js itself) are removed, with the comments above them: the rack's
`mixValueOf`, `summaryOf`, `channelLevels`, `unitRow`, `unitTapped`,
`bypassSeen` and `tabLeft`; the old page's `isDismissed`, `lastSaveText`,
`takeTyped` and `cuffPercent`; the stage's `stageAmp`; and the old
activity bar's `ACTIVITY_SHOWN` and `activityView`. The desk's own
(`keyDismissed`, `deskDials`, `deskCuffPercent`, `recordCall`,
`activitySeen`, `deskMessageRows`) stay, and five comments that named the
removed ones say what the desk does instead. A reachability check over
the static files found the same declarations unreached after as before,
less these fourteen, so nothing else became dead. Tests: five pure tests
of removed code only are removed (the last save's text, the stage's amp,
the activity bar's choice, the slim rows, the typed take name, whose one
live line, `recordCall("")`, another test already asserts); nine keep
their live checks and lose only the lines on removed code, six of them
asking the live function instead (dismissed keys through `keyDismissed`,
and five cards' first dials through `deskDials` where their phone summary
was read); the shimmer's and the echo's Mix value, which the summary said,
is asserted as the desk's dial says it (`mixPosition`, `formatValue`,
`deskDialText`: "50"). No CSS, route or desk behaviour changes. **Not run** on the rig.
*(2026-12-17)*
