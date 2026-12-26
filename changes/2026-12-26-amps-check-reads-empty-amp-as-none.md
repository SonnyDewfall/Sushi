**The amps check reads an empty `amp: {}` as a blank `amp:`.** The rig
save's amps check (`amps_parts`) read `amp: {}` as an amp of the default
plugin, and a blank `amp:` as no amp. So mending the first with a model
counted as no change to the amps, while taking it away counted as one, and
a blank `amp:` was the other way round. #478 has the two alike: refused by
the compiler, and no amp to Add amp. Both now read as no amp, so mending
either is checked against the amps hash and taking either away is not.
Neither ever lost knobs, so a save only changes in whether it is checked.
The layout hash still tells them apart. *(2026-12-26)*
