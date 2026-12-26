**A switch by restart to a rig `up` would refuse is refused before anything
stops.** *Before:* a switch checked that the next rig compiled, not that it
could be wired or that its devices were there. A rig the patchbay refuses (a
stereo channel on a one-port role without `mono_to_stereo`, after the machine
file changed), or one whose interface was unplugged, passed; the switch
restarted, took the running rig down, the restart's `up` failed at the wiring
and the previous rig was brought back: two restarts of silence mid-gig.
*Now:* a switch decided as a restart (from the page, Next/Back, a Program
Change or a footswitch assigned to a rig, a setlist's song, a revert, a
reload) first checks the next rig as `up` would, compiled and wired against
the live graph, and refuses it with `rig_problem`, naming it, with "Nothing
was stopped". A live switch is not checked, since it wires nothing, so a
machine file edited by hand since the rig started holds up neither a pedal's
Next nor a save as the running rig. A stereo problem is said once, not again
for the hidden tuner track. The check is a second compile and the wiring,
about 3 to 7 ms here, plus a `pw-dump` on the rig, only on a switch that is
restarting anyway. Tested against the real compile and patchbay with a graph
of the test's own and a fake Sushi; not tried on the rig.
*(2026-12-24)*
