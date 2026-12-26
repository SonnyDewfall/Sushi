**Flaky tests on master: a hold read half written, and a writer left
running.** *The power hold.* The stand-in `powerprofilesctl` created its
`hold-<pid>` file and then wrote the hold's JSON into it, so a look
between the two read an empty file:
`test_the_power_hold_is_kept_over_an_amp_restarted_alone` failed with
JSONDecodeError in 3 runs of 40 under 4 busy loops, every time in
`ppd_look`. The daemon answers over D-Bus whole; the stand-in now writes
the hold under another name and moves it into place. With 0.3 s held
between creating the file and writing it, 5 of the 9 power tests failed
before and all 9 pass after; under 4 busy loops after, 60 runs in 60 of
that test and 20 in 20 of each other power test. *The recorder's
writer.* Four tests in test_agent_record_levels started a take and never
stopped it, and the take's writer thread, which pulls from its ring each
quantum, ran on into the tests after them. When test_signals'
`test_missing_numpy…` blocked numpy for a moment, a writer pulling then
died in `require_numpy` ("Exception in thread recorder-writer … import
of numpy halted", said on the next test, `wav_info…[pcm16]` or `[pcm24]`).
A `held` fixture now gives `held_agent`'s agent and closes the recorder
after the test, as a `down` does, so the take ends and its writer is
joined. Before, a writer was left running by each of the four (four at
the file's end), and with numpy blocked 0.3 s after the file the warning
came every time; after, none is left and no warning comes, 3 runs in 3.
The file takes 5 s rather than 25 under the same load: the four writers
were polling. Over the whole gating selection no test leaves a recorder
thread running (a watch on the threads after each test). Only tests
changed. *(2026-12-24)*
