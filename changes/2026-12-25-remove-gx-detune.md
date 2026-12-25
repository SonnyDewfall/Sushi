**gx_detune_ removed (#423).** Sonny decided to stop using the plugin and
remove it. Its octave up can render NaN from a hop on, about one load in a
hundred (`tool/spikes/gx_detune_nan/`, which stays as the upstream report).
No rig in config/rigs/ had loaded it since #152.

- **Manifest and port table.** It is out of `plugin-manifest.txt` and
  `plugin-ports.txt`, so `plugins/` is assembled without it.
- **The compiler refuses it.** A rig that loads
  `gx_detune_#_detune_`, bypassed or not, on a channel or the master, is
  refused by name. The reason cites #423 and points to Rubber Band's live
  shifter (`stereo.RETIRED_PLUGINS`). It is not reported as a plugin missing
  from the table.
- **The package stays.** The bundle is part of `guitarix-lv2`, which CI's
  image and the rig install for the other Guitarix plugins (checked in the
  image: `dpkg -L guitarix-lv2` lists `gx_detune.lv2`).

**The one-retry policy is gone, and so is all the code that served only
it.** Until now a NaN render with the plugin's signature was rendered once
more. The signature was a config running it unbypassed, the NaN starting on
its hop grid, and NaN to the end. Every NaN now fails the first time.

Removed:

- From `render.py`: `detune_nan`, `runs_detune`, the hop-grid constants,
  `RETRIED`/`RETRIED_PREFIX`/`report_retry`, and `measure`'s and
  `calibrate`'s `retried=`.
- From the `nulltest` command: its retry lines and summary.
- From the test harness: conftest's retry summary and `spread_table.RETRIES`.
- From the tests: the retry handling in test_stereo.py's v1 renders and in
  test_convert.py.
- From the workflows: the `RETRIED-NAN:` counts in rig-container.yml and
  rig-setup.yml.
- From docs/reference/testing.md: the policy, now a note that a NaN fails.

The tests of the retry are replaced by tests that a NaN of the old shape
fails after one render, and that nothing reports a retry.

test_render_spread.py now fails on any render that is not finite. It used
to allow the known NaN. Two of its parts were removed:

- the `DETUNE` "just under an octave" candidate, a setting the shifter does
  not have;
- the committed-rigs gx_detune_ test (`rig_setup`), which cannot have a case
  now that the compiler refuses the plugin.

Its guard is now `test_the_octave_up_alone_renders_finite`.

**The frozen test rigs.** Eight rigs loaded the plugin: accustomed,
electric-chorus-2, electric-chorus-hall, electric-delay, electric-octave-up,
electric-spacey-delay, electric_board and hard-feelings. Their v1 configs
did too, and so did `v1/src/electric_board.yaml`.

In all of them, octave_down and octave_up are now Rubber Band's live
shifter (`lv2-rubberband#livemono`). Their names and bypass are as they
were, and each is set as config/rigs/ sets the shifter: an octave down or
up, the octave alone. There are two exceptions:

- **The octave_up with WET 0.44 under DRY 0.73**, electric-octave-up's
  (the one that plays) and electric-spacey-delay's (bypassed), has a mix
  of 0.62. That keeps the same share of dry as WET 0.44 under DRY 0.73 did.
  For spacey-delay's bypassed one it changes nothing: rendered with 0.0
  and with 0.62 in the CI image, the two renders are bit for bit the same,
  so its sound reference stands; only its two fixtures' sha256s changed.
- **electric_board's pair** set nothing and still sets nothing, so it plays
  at the plugin's defaults, no shift.

test_stereo.py's v1 render of electric-octave-up runs through the shifter
too. test_probe.py's check that every plugin of the shipped electric_board
is config-drivable now probes with LV2_PATH at plugins/ alone, as the rig
loads them: it read the caller's path, in CI's image /usr/lib/lv2, which
had gx_detune_ but has Ubuntu's Rubber Band 3.3, with no live shifter, so
the swapped rig's octave was not found there (the container job's one
failure on the first push). test_agent.py's missing-plugin switch now leaves out the shifter.

**The re-pinned references.** All eight sound references were calibrated
again in the CI image (`nulltest <rig> --calibrate`). In the same image,
master's references all sounded the same. Each changed
file has its new sha256 in test_rig_fixtures.py.

What changed in each reference, old to new:

- **The six with the pair bypassed** (accustomed, electric-chorus-2,
  electric-chorus-hall, electric-delay, electric-spacey-delay,
  hard-feelings):
  - The levels are 0.0016 to 0.0038 dB lower. For example, accustomed's RMS
    went from -16.9935 to -16.9954 and electric-spacey-delay's from
    -21.5427 to -21.5464.
  - electric-spacey-delay's 20–80 Hz band moved -0.0057 dB.
  - The bypassed shifter is not quite nothing. accustomed rendered without
    the pair measures as it did with gx_detune_ bypassed (-16.9934), and I
    have not found why.
- **electric-octave-up:**
  - Its delay went from 0 to 2142 samples, because the shifter delays its
    dry by 45 ms.
  - RMS went from -21.77 to -22.66 and peak from -7.75 to -7.90.
  - The 8–20 kHz band went up 5.1 dB, and the bands under 2.5 kHz went down
    0.6 to 1.1 dB.
- **electric_board:**
  - Its delay went from 1 to 5309 samples, two shifters in series.
  - RMS went from -25.60 to -25.23 and peak from -10.77 to -9.66.
  - The 8–20 kHz band went up 10.8 dB.
- **Both of those** had a hand-set 0.01 dB tolerance for gx_detune_'s FFT
  plans. The shifter rendered identically twice, so they are now held to
  0.0001 dB like the rest. The spread table in the CI image
  (`SUSHI_RIG_SPREAD=1 pytest -m spread`, 40 renders each, Rubber Band
  4.0.0 from `plugins/`) shows a spread of 0.00000 dB in every column for
  both, every render bit for bit the same, and 0 of 40 outside the
  tolerance, so it stays 0.0001.

**Untested:** CI has not rendered the new references yet. They were made in
a local copy of the CI image (built 30 Nov, whose `plugins/` was copied
without `gx_detune.lv2`), not on a runner. If a runner's FFTW plans differ,
the 0.0001 dB tolerance on electric-octave-up and electric_board is where it
would show, and the job's candidate references would be the evidence.
Nothing was heard on the rig, and nothing there changes: no rig in
config/rigs/ loaded the plugin. *(2026-12-25)*
