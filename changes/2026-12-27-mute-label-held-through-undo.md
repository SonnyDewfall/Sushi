**Mute all's key no longer reads "Mute all" on a muted rig while an Undo is
under way.** After a press, the key shows the agent's answer until the next
poll reads the rig again. An Undo, or anything else that fades the key,
dropped that answer, so for that moment a muted rig's faded key said **Mute
all**. Now the answer is dropped only when no rig is up: faded, the key
still says **Unmute**, and it is still held until the Undo is done. A browser
test mutes with the agent's reads held, presses Undo and holds it, and checks
the faded key still says Unmute. It fails on the old code. Tried in Chromium
against the stand-in rig, not on the rig. *(2026-12-27)*
