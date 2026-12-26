**A switch that moves two channels and adds one is tested whole.**
Before this, group moves and a live channel add in one switch were tested
only as a plan, and as steps called by hand. A test now runs the whole
switch on the stand-in Sushi. The second move uses the session the first
read, so the switch reads it once. The add reads its own chains, not the
session, and wires its input from the next rig the switch's shared context
holds. The rig read back is the next rig.
*(2026-12-26)*
