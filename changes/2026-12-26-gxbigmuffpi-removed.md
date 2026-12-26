**GxBigMuffPi comes off the manifest, and the synth lead is tested without
it.** This was Sonny's choice on 26 Dec, from the plugin audit (#437). The
fuzz was the synth lead's alone, and that rig is no longer in Sonny's rigs
(docs/design/synth-lead-exit.md). Its manifest and port lines go, along with
its profile, its probe fixture and its place in test_pedals.py's list of the
old presets' plugins. The guide's synth-lead section, the dependency table
and the environment page no longer name it. The guide's Level now gives the
fuzzless figure, about 5 dB under the guitar at 100 %, and says to raise the
fader, not the fuzz, for more.

test_synth_lead.py keeps testing the rest of the lead (the compressor, Calf's
Envelope Filter and GxEchoCat), with these changes:

- The fuzz's own tests are gone. Those are its port line (one case of the
  parametrised manifest test), its profile's three knobs, and its Volume
  running from silence.
- The lead's loudness check is gone; its other checks stay, renamed
  `test_the_lead_is_mono_under_the_limiter_and_echoes`. It used to hold the
  lead within 6 dB of the guitar, at -4.4 dB on a G3. Without the fuzz the
  same chain is -9.7 dB, and no rig plays it. The mono, limiter-headroom
  and echo checks are unchanged.
- The guard on the filter's Level keeps its power. It is renamed
  `test_the_filters_level_at_100_fails_where_it_failed_with_the_fuzz`.
  With the fuzz the lead at Level 100 % had to be no louder than the guitar
  (0 dB). That bound was crossed between Output Gain 0.58 (-0.04 dB) and
  0.585 (+0.03). Without the fuzz the lead is about 5 dB quieter, so the
  bound is now -4.95 dB (`LEVEL_TOP_DB`). That is crossed at the same
  place: -4.97 dB at 0.58 and -4.90 at 0.585. Level's top today (0.55) is
  -5.41 dB, 0.46 dB inside the bound, where with the fuzz it was 0.47.
  Widening Level's top in the profile to 0.585 or 0.6 fails the test, and
  0.58 passes, the same as with the fuzz. These figures were measured under
  Sushi 1.3.0 with Ubuntu 24.04's Calf and guitarix. Every render was
  identical on a second run.
*(2026-12-26)*
