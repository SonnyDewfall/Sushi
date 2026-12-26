**A switch that moves a channel and adds one is tested whole.**
Before this, a group move and a live channel add in one switch were tested
only as a plan, and as steps called by hand. A test now runs the whole
switch on the stand-in Sushi. The move reads the session once, the add wires
its input from the next rig the switch's shared context holds, and the rig
read back is the next rig.
*(2026-12-26)*
