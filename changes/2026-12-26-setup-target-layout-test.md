**The set-up check is tested on the target layout of #408.** The layout
check already asks the compiler for Sushi's inputs, outputs and tracks.
No test showed one rig that fits because of its recording groups and is
refused without them. The target layout from 24 Dec is that size, so three
tests in test_iosetup.py now hold it.

The rig is a fixture in the test, not anyone's rig file:

- the interface's input 1 through its own amp on in 0, and dry on in 1;
- its input 2 the same, on in 2 and in 3;
- a USB mic on in 4;
- the tuner on in 7;
- groups a, b and c.

It runs on the frozen laptop machine, with the mic's role added the way the
set-up screen adds one (`machine_edit`). The test checks that every role the
rig names is in that machine file.

- **With its groups it fits.** The outputs are pinned: the master on 0–1,
  and groups a, b and c on 2–3, 4–5 and 6–7.
- **With no groups it is refused**, in the compiler's exact words: "5
  channels need 12 outputs — 2 for the master and 2 for each channel's
  stem — and Sushi has 8, so a rig has at most 3 channels".
- **A fourth group is refused**, in the compiler's exact words.

Each test fails against a mutant of the compiler's count it guards:

- a grouped rig counted as stems as well;
- a fourth group allowed;
- the stems undercounted.

No code changed. *(2026-12-26)*
