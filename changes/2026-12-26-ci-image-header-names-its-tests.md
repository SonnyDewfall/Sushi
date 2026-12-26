**The CI image's header names every test its Sushi and amp stages serve.**
The header of `ci/Dockerfile` said only two tests used the sequencer
stand-in, but `tests/test_live_group_move_sushi.py` uses it too. It said
only `tests/test_amp_e2e.py` used Carla and NAM, but
`tests/test_amp_channels_e2e.py` does too. Both lists, and the check after
the amp's build, now name them all. Comments only: the image is unchanged.
*(2026-12-26)*
