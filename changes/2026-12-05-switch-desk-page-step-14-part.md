**The switch: the desk is the page (step 14), in part.** `/` opens the
desk at every width. `#rack` and `#stage` open the desk as it is, and
`#new-rig` opens the Rigs tab with New rig's form in Edit (Play holds the
form). Each address is put back to `/` (`R.deskAddress`). The manifest
starts at `/` and keeps its `id`, so an installed app stays the same app.
There is no service worker, and the page and its files are `no-cache`.
The rack, the stage and New rig's screen are gone from app.js (3,972
lines), and their rules from style.css (843 lines; `cssprune`, by the
classes the scripts still name). The lock's 19 checks: six went with the
screens, one was a comment, and the twelve under calls the desk makes now
ask `R.playHeld`. Play holds everything the lock refused, so no guard
went. `R.lockRefusal` and `LOCK_OPS` stay, because the desk's tests read
them and reachable code still names `lockRefusal`: the amp card
(`R.ampCard`, its Amp on and amp-model reasons, rig.js:2512 and 2551) and
`R.addAmpOffer` (rig.js:2577), which the desk calls with no `locked`, so
what it shows in Play is `R.playHeld`'s; `R.addBlocked` and
`R.setlistEditBlocked` called it too until the review of #318, and now say
Play's words. Twenty-six top-level rig.js declarations only the old
screens reached stay too (about 162 lines; 29 and 176 counting
`channelLevels`, `eqX` and `eqOctave`, unreachable on master already),
because pure tests with no desk counterpart test them: `mixValueOf`,
`summaryOf`, `unitRow`, `unitTapped`, `bypassSeen`, `tabLeft`,
`isDismissed`, `rigSelect`, `rigSelected`, `lastSaveText`,
`VOLUME_HOLD_MS`, `VOLUME_REPEAT_MS`, `VOLUME_REPEAT_MAX`,
`VOLUME_SAME_DB`, `volumeNudged`, `stageAmp`, `takeTyped`,
`addChannelCall`, `cuffPercent`, `ACTIVITY_SHOWN`, `activityView`,
`gapAt`, `setlistActs`, `rigMatch`, `jumpCall` and `bandSongs` (a
reachability pass from app.js's calls; the count was 33 and 240 lines
when this was first written, which was wrong). `docs/guide/*` and
`docs/reference/web-ui.md` still describe the old screens (the stage, the
rack, the Lock, Add channel) until the plan's step 15, and the desk's
Help links to the guide: `docs/guide/README.md`, `building-a-rig.md`,
`channel-from-another-rig.md`, `effects.md`, `getting-started.md`,
`mixing.md`, `playing-live.md`, `playing-out.md`, `recording.md`,
`saving.md`, `shaping-a-sound.md`, `string-machine.md` and
`troubleshooting.md` (`audio-interface.md` names none of them).
Screenshots of the desk before and after, at 1280x800 and 390x844, in
Play, in Edit and with a panel open, are pixel-identical apart from the
message line's clock. The desk's suites pass, with the edits
`tests/REPLACED-TESTS.md` lists: 492 old-page test ids removed or ported,
each beside its desk replacement or the reason it went. The owner decided
the gaps on 5 Dec 2026: SONGGUARD and RUNGUARD are done on the desk (#314)
and their six ids ported; HELDSLOT's four ids are dropped, the held dial
freezing the rack (#314); the message line's offers (OFFERS), naming a
take (TAKENAME), Save & assign (SAVEASSIGN), the stage's half-dB steps
(STEPS) and Add channel (ADDCHAN) are dropped, "leave it": 42 ids, 40 of
them removed now with their rows (Save & assign's two went in the switch). **Not finished** when this was written (all of it since
done on the desk and mapped, in the two entries after this one): 24 old-page browser tests
still drove the gone screens and failed, each a feature being built (the
broken state, Not playing yet and driven-by-pedal as messages on the line,
on another branch; Back, the tab marks, sound not measured, the phone's
address, a half-typed volume, the mono mark, the setlist drag, and the
plugin's name and the strip's tab unless the owner says no). They are
listed at the table's end, not deleted. Agent routes the page no longer
calls: `POST /rig/setlist/back` (called again since #317, by the Song
plate's Back), `POST /rig/setlist/song` (the band's
jump) and `POST /rigs/<rig>/channels/add`. They are flagged here, not
removed. By the owner's decision the last of those, Add channel's, is now
unused for good, and so are Save & assign's paths: `saveThenAssign` in
app.js and the `saveThen` it reads off a refusal `unsaved` (the pedal
panel's offer, which the desk never draws); and `R.addChannelCall`, which
names the route. Flagged, not removed.
**Not tested:** a real
phone, an installed app's upgrade to the new start, and an evening's
playing. *(2026-12-05)*
