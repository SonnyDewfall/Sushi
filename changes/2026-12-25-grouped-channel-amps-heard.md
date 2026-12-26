**A grouped rig with two channel amps, heard end to end.** *Before:* the real
Carla test of channel amps checked each Carla's names, ports and OSC, made no
links and heard nothing, and recording groups were measured with no amp in
front of any channel. *Now:* a new slow test takes two-amps.yaml with
recording groups (in1-amp in group a, in2-amp in group b, in1-dry in none). It
brings both channel amps up on a real JACK graph wired as the amp patchbay
`amp.prepare` writes for it, and plays each socket through its own NAM. What
reached each Sushi input is then rendered through the compiled rig on Sushi
1.3.0's offline frontend. Group a's stem is in1-amp alone, group b's in2-amp
alone, the dry channel is in neither, and the master hears all three. Not run:
Sushi live on the same graph as the Carlas, PipeWire and qpwgraph, and real
time. *(2026-12-25)*
