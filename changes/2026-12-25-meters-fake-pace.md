**A flaky test on master: the stand-in capture engine fell behind the
clock.** `test_time_is_measured_not_assumed_here` records for a second
through `ui_fake.Playing` and expects the take to hold 0.7 to 1.5 s of
frames. The stand-in pushed a block, then waited a quantum's time (2.7 ms
at the rig's 128), so the push and each late wake-up were added to every
block's time, about 375 times a second: under 4 busy loops it pushed 0.46
to 0.90 s of frames a second (0.92 to 0.95 without them), and the test
failed 33 runs in 40 (0.38 to 0.65 s). Not the test's clock against the
page's, as the blend meters' was: the bound is right, the stand-in was
slow. Each block is now due a quantum after the one before by the clock,
as a device's are, and one late goes at once. Under the same load it
pushes 0.99 to 1.01 s of frames a second, and the test passed 40 runs in
40. Only the test stand-in changed; every test that plays through it
(the meters' and the takes') gets the same pace. *(2026-12-25)*
