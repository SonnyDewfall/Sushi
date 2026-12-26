**The live group move's tests on CI: a printed digit, and the sequencer's
stand-in.** Two failures on #448's CI. *fast-tests (3.11):* the analysis's
test asked for the master's residual as printed, `8.3e-17`, and CI's run
said `1.1e-16`: on a run made in float64 that figure is the fitted gains'
rounding, about an ulp of the master's peak, and its last digit is
numpy's: 2.5.5 gives 8.3e-17, and 2.4.6, CI's, 1.1e-16 (both run here).
The test now holds the summary to its format and the figure to a
thousand ulps of the master's peak, still far inside the analysis's own
bound (`EXACT`, for a float32 Sushi): a master off by 1e-10, which the
analysis lets pass, fails it. The cut's figures are unchanged. *slow:* CI
fails on any skip, and the run on Sushi skipped for want of a sequencer.
`docker run` gives the container no /dev/snd/seq, and ci/Dockerfile never
built the stand-in the test looks for (its docstring said it did). The
image now builds it from tool/spikes/tuner/alsa_seq_standin.c, in a stage
of its own, to /opt/alsa-seq-standin/alsa_seq_standin.so, where the test
looks by default. That stage is #421's (`seq-standin`, built with
`-Wall -Werror`), which merged first with the same stand-in at the same
path for tests/test_live_add_sushi.py; this change's own copy of it was
dropped as master was merged in, and the stage's comments name both
tests. The other three needs were there already: ./sushi, mda's plugins
in plugins/ (every compiled rig's limiter), and jackd.
**Not run here:** the image's build and the slow test, which need Docker
and Sushi; the stand-in compiles with gcc 13.3 here, with `-Wall -Werror`, and
exports its 23 `snd_seq_*` calls. *(2026-12-25)*
