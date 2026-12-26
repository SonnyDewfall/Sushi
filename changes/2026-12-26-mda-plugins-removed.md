**23 MDA plugins come off the manifest.** These were Sonny's choices on
26 Dec, from the plugin audit (#437). The 23 are Bandisto, BeatBox, Combo,
Degrade, Detune, Dither, DubDelay, Image, Leslie, Loudness, MultiBand,
RePsycho!, RezFilter, RingMod, RoundPan, Shepard, Splitter, Stereo, TalkBox,
Tracker, Transient, VocInput and Vocoder. No rig played any of them. They
leave `plugin-manifest.txt` and `plugin-ports.txt`, so they leave the
Library too, and a rig that names one is refused as it would be for any
plugin not in the manifest.

The mda.lv2 bundle stays, for the 13 MDA plugins kept, the master limiter
among them, so `plugins/` and CI's image hold the same files as before.

Tests that only borrowed one of them now use a kept MDA plugin, with the
same assertions. Combo becomes Overdrive in test_library.py's Library
entries and in the rigs of test_live_mode_null.py and
test_recording_groups.py. Image and Loudness become Dynamics in
test_rigfile.py and test_midi_listener.py. The desk's Library search in
test_ui_desk_library.py looks for ThruZero, not DubDelay. test_probe.py
still probes Combo's Model port: it reads the installed bundle, which still
holds Combo, not the manifest.

One test relied on what the Library holds. test_ui_library.py's focus test
expected Shift+Tab from Close to land on the Library's last entry. That
entry used to be one of these MDA plugins. Now it is the tuner, which cannot
be added and is disabled, so the focus rightly goes past it. The test now
expects the last entry that can take the focus.
*(2026-12-26)*
