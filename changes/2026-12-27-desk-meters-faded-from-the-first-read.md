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

The review found a fade that outlived its take, which the rule above made
show. The page never put `stale` back when the meters stopped being
wanted, and a failed read still in flight at a stop could set it after.
So the next take, or the desk shown again mid-take, began faded until its
first read landed. The fade is now cleared whenever the meters stop being
wanted, and an answer that lands after then is dropped.
`test_a_take_after_one_whose_reads_failed_starts_unfaded` fails every read
of take 1, stops it, and holds take 2's first read. It runs once with take
1's last read answered before the stop, and once with it in flight and
failing after. Without either change both cases fail. Without the clearing
alone, the answered case fails, 3 runs in 3. Without the dropping alone
both pass, because the next draw clears the fade: dropping only closes the
moment before that draw, which the test cannot hold open.
*(2026-12-27)*
