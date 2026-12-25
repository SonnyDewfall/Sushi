**The desk's stale-press test fails every read until the line says so.**
`test_a_stale_press_whose_read_fails_says_so_sends_nothing_and_the_key_comes_back`
failed under load with "Undone: pedal" where "Sushi not answering" was
expected. It let GET /undo through before answering the reads it held
with a 503, and the page's poll, which reads GET /undo each second, could
slip a real answer in between: the press was then rightly sent, since it
had a fresh answer naming the page's own change. The page was not at
fault. Every GET /undo now fails until the line has said so, and the
reads are let through after, for the key to come back. With a pause put
in that window the old test failed three runs of three and the new one
passes them. *(2026-12-25)*
