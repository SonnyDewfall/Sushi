**The desk's meters fade when a take's first read of its levels fails.**
CI on #492 failed `test_a_read_that_fails_fades_the_meters_and_says_nothing`:
the meters stayed `idle` and never went `stale`. The test's own order was
part of it. It took five meters for a read that had landed, but the desk
draws an empty track for each of the take's stems before any read lands.
So under CI's load its failing route could catch the take's first read.
The page did the rest. It faded the meters only once a read had landed, so
a take whose every read failed was drawn as no take at all: empty tracks,
not faded, beside a Record key reading Stop. The stage it was ported from
faded them either way.

Holding the take's first read and failing it shows this every time. The
page now fades the meters whenever a take runs and its last read failed,
whether or not one landed before. The test now waits for a read to land
(`idle` gone) before it fails them. A new test,
`test_a_take_whose_first_read_fails_has_its_meters_faded_not_idle`, holds
the first read, fails every read, and then lets one land: faded and idle,
nothing said, then drawn. It fails every time with the old drawing. Under
four busy loops both tests passed 20 runs in 20, and the three files that
read the desk's meters passed whole.
*(2026-12-27)*
