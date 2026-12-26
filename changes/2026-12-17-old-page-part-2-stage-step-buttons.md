**Old page, part 2: the stage's step buttons and rig dropdown removed.**
The owner left the stage's half-dB step buttons off the desk (STEPS,
5 Dec 2026), and the stage is gone, so rig.js's decisions for them and
for the stage's rig dropdown are removed: `VOLUME_HOLD_MS`,
`VOLUME_REPEAT_MS`, `VOLUME_REPEAT_MAX`, `VOLUME_SAME_DB` and
`volumeNudged`, and `rigSelect` and `rigSelected`. Nothing on the desk
called them; the desk's faders step with `volumeStepped` and `volumeKey`,
and the Rigs tab picks with `rigPicker`, which stay. The CSS for the
volumes the desk never builds goes too: `.volume-stage`, `.volume-rack`
and `.volume-strip` (the one fader the page draws is the desk's master,
`.volume-desk`). A reachability check over the static files finds no
declaration newly unreached. Tests: test_ui_stage.py's step test and
dropdown test are removed, being tests of removed code; the step test's
two lines on live code (a step is `VOLUME_STEP_DB`, half a dB, and a
wheel's notch near a whole dB snaps to it) move into test_ui_knobs.py's
volume test. test_ui_stage.py keeps its lock test for now. **Not run** on
the rig. *(2026-12-17)*
