**Three Rubber Band shifters come off the manifest.** These were Sonny's
choices on 26 Dec, from the plugin audit (#437): R3 Mono, R3 Stereo and
Stereo (`#r3mono`, `#r3stereo` and `#stereo`). No rig played them, and no
test named them from the manifest. They leave `plugin-manifest.txt` and
`plugin-ports.txt`, and so the Library.

The built rubberband.lv2 (4.0.0) stays: it is the octave, Live Mono, in the
rigs. Mono stays as well, as the octave the UI's tests stand in with. The
bundle still declares all six, and test_library.py still reads the four the
vendored 3.3.0 copy declares. docs/reference/plugins.md says which ones are
in the manifest now.
*(2026-12-26)*
