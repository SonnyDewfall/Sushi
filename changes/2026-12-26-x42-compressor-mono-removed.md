**x42's mono compressor comes off the manifest.** This was Sonny's choice on
26 Dec, from the plugin audit (#437):
`http://gareus.org/oss/lv2/darc#mono`. No rig played it. The stereo one, in
eight of Sonny's rigs, stays, and so does its bundle, darc.lv2.

Tests that borrowed it now use a kept plugin:

- In test_ui_library.py, the collapse warning after a stereo plugin is now
  checked on GxCompressor, a second one-output plugin beside
  GxTubeScreamer. The add that Undo takes back, with its copy to stereo,
  adds GxTubeScreamer.
- In test_ui_library.py, the drawer lists what the Library now holds: one
  x42 in Dynamics, one fewer plugin with a kind, and the search for
  "compressor" finds the x42 and GxCompressor.
- test_library.py's list of kinds loses its line for the mono compressor.
*(2026-12-26)*
