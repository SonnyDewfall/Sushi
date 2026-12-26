**A flaky test on the desk: a second counted from the page's load
again.** The desk's port of
`test_the_meters_are_read_only_while_a_take_runs_on_the_stage_and_cost_nothing_after`
counted the reads of `/record/levels` in `asked`, which runs from the
page's load, over a second of the test's own clock, so the reads made
while the meters appeared, and any while the test's thread was behind the
page, were counted too: master's fault of 9 Dec, brought back by the
port. Under 4 busy loops it failed 7 runs in 25 (13 to 15 reads, where 5
to 12 is the claim); with the test's thread held 0.5 s behind the page, 3
in 3 (15 or 16). It now counts as master's does, by the page's own clock:
the reads whose start falls within a second from the moment the meters
show (resource timing, cleared then). The claim is unchanged, 5 to 12.
After, 40 runs in 40 under 4 busy loops, and 3 in 3 with the thread held
behind (9 reads each). Only the test changed. *(2026-12-24)*
