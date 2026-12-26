**New rig's form a thumb high, its picture, and a Help key for Setlists.**
*Fixed.* In the Rigs tab New rig's form drew a channel's name field 142 px
tall and its pickers 177: the old screen's share of a wrapping row (180
and 200 px) was taken as a height in the panel's column. Each field is now
a row, its word then its control at 44 px, across the channel's box; a
channel's name field says Name under its Channel N legend, its accessible
name unchanged. A test holds every field 44 px high beside its word, with
two channels, at 1280x800 and 390x844 (fits, no sideways scroll); it fails
without the fix (157 and 177 px). *New.* `docs/guide/img/new-rig.png`
(`guide_shots.py`'s new_rig: the form with a name typed, from Rig name to
Create; at 1280x800 the panel is 8 px short of holding the row of Close
form, Save as… and Revert… whole as well, so the picture starts below it
rather than show it cut by the tabs) in building-a-rig.md. Help's twelfth key, Setlists, opens
setlists.md (`HELP.setlists`, "About setlists"), last, filling the fourth
row of three, so no key moved. Tests: the decision (`deskHelpLinks`,
`helpLink`) and the key in Chromium to the guide and Back to the desk.
**Not run** on the rig or a phone. *(2026-12-08)*
