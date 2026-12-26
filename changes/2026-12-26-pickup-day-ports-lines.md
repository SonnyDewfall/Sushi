**Pickup day appends the ports lines its built synths need, and says exactly
how.** The compiler refuses a plugin that `plugin-ports.txt` doesn't list.
That table lists neither string-machine's synth nor the spike's plucked
strings, so steps 12, 13, 15 and 16 would have stopped at the layout check.
`tool/spikes/synth_pick/day-ports.txt` holds their three lines:
- `0 2 http://jpcima.sdf1.org/lv2/string-machine-mk2`, read from
  string-machine's `DistrhoPluginInfo.h` at 7050cb1 on GitHub;
- `0 1` for ksvoice-midi;
- `1 1` for ksvoice.

Pickup day now has the laptop session append that file to ~/Sushi/plugin-ports.txt
after the bundles are built. First it checks that none of the three is
listed already, and that probe's audio counts match. It does this with
Sonny's yes, as a second exception to its rule of not changing ~/Sushi, and
at the end asks whether to put the file back. Step 12 now names
string-machine's URI. The lines are not committed to the table because CI
builds neither bundle. Every committed line must be a plugin of the manifest
that lilv reads under CI's `plugins/` (`test_stereo.py`'s port-table test).
Every manifest URI must also be provided when CI's image runs
`plugins assemble`, where only the neural amp is waived. So a line in either
file would break CI's container jobs until CI's image builds the bundles, as
it does for bluesbreaker. That is for #291, once Sonny has heard them.
Untested: none of it has been run on the laptop, and the counts for
string-machine come from its source, not a built bundle. Open for Sonny:
whether pickup-day rigs naming these synths stay in config/rigs/ after the
day. Once plugin-ports.txt is put back they don't compile, and committed,
they would fail CI. *(2026-12-26)*
