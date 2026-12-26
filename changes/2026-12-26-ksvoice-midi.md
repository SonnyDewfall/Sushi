**ksvoice-midi: the spike's plucked string, built with no audio input, so a
synth channel can lead with it.** A synth channel takes no audio (#286). The
compiler refuses a plugin with an audio input at the head of one, so pickup
day's step 13 was refused at the layout check: ksvoice, the #289 spike's
plucked string, has an input that feeds its strings. `ksvoice.c` built with
`-DKS_MIDI_ONLY` is now ksvoice-midi (`urn:sushi-rig:spike:ksvoice-midi`,
`ksvoice-midi.ttl`). It has the same strings, with no audio input and no
`input` control, and its ports are numbered from 0. `build.sh` builds it
beside ksvoice and the player. ksvoice, fed audio, stays for #290 and step 16.
The compiler's rule is unchanged. Built here with the system gcc, warning
free with `-Wall -Wextra`: lilv reads 0 in and 1 out, `sushi-rig probe` says
drivable with 4 parameters, and a small host of my own played A3 on one
channel through each build, the same peak from both with `input` at 0. Not
heard, and not run in Sushi. *(2026-12-26)*
