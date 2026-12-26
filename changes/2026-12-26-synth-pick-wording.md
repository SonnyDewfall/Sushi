**The #289 spike's pages no longer say #285 is unmerged, and pickup day counts
MIDI channels from 0.** midi-rig.md's table column "Drivable once #285 lands"
is now "Drivable under #285's rule". Its note, and the spike README's probe
section, said every synth was not drivable on master. They now say #285 has
merged, so that column is what master's probe says. The README also gains
ksvoice-midi's row. midi-rig.md's RPN line says MIDI channels 0–5 (1–6 as the
pickup numbers them), and its shortlist and "write our own" case put
ksvoice-midi on a synth channel and the audio-fed ksvoice in a config written
by hand. Pickup day's step 15 says `midi_channels` counts from 0, as aseqdump
and the machine file do, with `[0, 1, 2, 3]` and `[4, 5]` as the example.
Its closing note no longer says the spike's files are on a branch of their
own. Probe was not run again for the old rows. *(2026-12-26)*
