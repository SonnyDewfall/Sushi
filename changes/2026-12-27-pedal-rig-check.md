**A prompt for checking the pedals on the rig.** MIDI's "Not yet verified on
the rig" lists what the FBV does that nobody has heard on the rig yet, and
the pickup-day prompt has no step for any of it. `docs/design/pedal-check.md`
is the prompt Sonny pastes into Claude Code on the laptop to hear it, in the
same shape as pickup day's: what to read, the rules, the steps, and a writeup
to send back. It runs on one test rig copied from one of his, and asks before
it writes that copy, takes his rig down, steps with C or restarts. It covers
the agent's link at the start, the heel's silence, a mute, the Pedals tab, an
assignment made on the desk, a mapping taken live, a blend and its cuffs, and
an unplug, all with no restart. The restart and a step by C come last. Each
step names the bullet it closes, with the exact `curl`, CLI and desk path,
checked against the code. MIDI's list links to it. It has not been run.

Its review found three things the session would have got wrong. The foot
presses count as unsaved changes, so the restart would have been refused.
It now reads `unsaved` first and offers a Save of the test rig or a discard,
each asked. `down` has no such guard, so before taking Sonny's own rig down
it says how many changes would be lost, and leaves saving them to him. And
the heel's check now allows for where the pedal comes to rest, since Sushi
maps the whole 0 to 127. A mapping that can't be taken live now moves the
steps that need it after the restart. Every change of rig or of the test
rig's file is now asked or announced first. A setlist that was playing is
offered back at the end. In Part 2 only a Save is offered, never a
discard, and the session first checks that the Save is of the test rig and
wrote its file. A setlist kept with no rig up is offered back as well.
*(2026-12-27)*
