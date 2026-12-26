**Bluesbreaker comes off the manifest, and CI no longer builds it.** This
was Sonny's choice on 26 Dec, from the plugin audit (#437):
`urn:brummer:bluesbreaker`, brummer's Bluesbreaker-style overdrive (#325).
No rig played it. Its manifest and port lines go, and so do its
`plugins.BUILT` entry, its build script (`scripts/build-bluesbreaker.sh`),
its profile, its probe fixture and its stage in `ci/Dockerfile`, with that
stage's copy, `--from` and `BUILT-FROM` and `ldd` checks.

GlitchShifter and fomp's Triple chorus stay. Their tests are in
`test_glitchshifter_triple_chorus.py`, renamed from
`test_bluesbreaker_glitchshifter_triple_chorus.py`, a name that would be
wrong now. Bluesbreaker's own tests went with it: its build pins, its
`--revert` cases (one case of each parametrised build test), its port line,
its profile, its labels, its hidden switch, and its Level, Tone, Gain and
switch renders. One of its tests checked that a one-output plugin gets a
copy to stereo after the Triple chorus. That check used Bluesbreaker as the
plugin; it now uses GxTubeScreamer, with the same assertions.

docs/reference/plugins.md covers the two that stay. The rig machine's steps
no longer build Bluesbreaker or ask for g++, which only its build needed.
The page also says how to take out a `bluesbreaker.lv2` left in `plugins/`
from before. The dependency table loses its row.
*(2026-12-26)*
