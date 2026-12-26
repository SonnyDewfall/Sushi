**Pickup day's rigs keep one shared amp, for the reasons master's compiler
gives today.** Part 5 said a channel's own `amp:` was refused at the start
until an amp per channel was built (#128). It is built now: a start runs a
Carla for each channel amp (`amp.prepare`). The step now says to keep the
shared amp copied from clean.yaml, and gives the three refusals that still
apply:
- the board channel is `width: stereo`, and a channel's own amp is only for
  a mono channel;
- a synth channel has no audio input for an amp;
- a rig has the shared amp or channel amps, never both.

Each was checked by compiling a pickup-day rig with a channel amp put in,
against the frozen pickup machine. *(2026-12-26)*
