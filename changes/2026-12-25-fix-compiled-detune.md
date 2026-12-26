**The frozen compile hashes follow #440's detune swap.** Master was red.
`test_compiled_unchanged.py` came in with #416 after #440's CI had run, so
the two were never tested together. 40 of the 60 rig-machine pairs had
moved: the eight frozen rigs #440 changed (accustomed, electric-chorus-2,
electric-chorus-hall, electric-delay, electric-octave-up,
electric-spacey-delay, electric_board and hard-feelings), on all five frozen
machines. The test passes at the merge before #440 and fails from #440's
merge on.

Before regenerating, every pair was compiled at both points. Each one's
Sushi config, patchbay and refusal text was dumped in full and diffed
field by field, with list items matched by processor name:

- **Patchbays and refusals.** None of the 60 patchbays and none of the 5
  refusals changed. The 20 other pairs did not change at all.
- **The configs.** In each of the 40 that moved, every difference is in
  octave_down or octave_up and is one of these:
  - its plugin went from `gx_detune_#_detune_` to `lv2-rubberband#livemono`;
  - its parameters went from gx_detune_'s set to the shifter's;
  - the copy of the rig file the config carries changed by the same swap
    and nothing else, comments included, with that copy's sha256
    recomputed.
- **Nothing else moved.** Bypass, order, wiring, tracks, the amp and every
  other plugin's settings are the same.
- **The new settings are the ones #440 describes:**
  - octave down is set to 0.25 and octave up to 0.75, with the mix at 0.0;
  - electric-octave-up's and electric-spacey-delay's octave up have the
    mix at 0.62;
  - electric_board's pair sets nothing.
- **#439** (amps per channel, merged after #440) changes none of the 60
  pairs.
- **The check itself.** It was tried on doctored copies and flagged each
  one: a changed bypass, another plugin's setting, the wiring, a comment
  and a patchbay.

`tool/tests/fixtures/compiled-sha256.json` was regenerated the way the
test's docstring says. Only the 40 pairs' config hashes changed. No test
logic changed. *(2026-12-25)*
