**The desk's meters tell one take's reads from the next's by the take's name.**
The meters' generation (see "A read of the last take's levels no longer
counts as the next take's") moves on only when a draw shows no take
running. Another page can stop one take and start the next between two of
this page's reads of GET /record, about a second apart. This page then
never shows the meters unwanted, and a read of take 1 out across both was
counted as take 2's: a fade, or take 1's peaks, carried into take 2.
The other way round, the page still showed take 1 while its reads already
answered take 2's, and take 1's peak holds carried into take 2.

A read is now dropped when it is of another take than the one shown. That
covers two cases: the page showed another take when it asked, failed or
not, or GET /record/levels answered another take's `name` than GET
/record's. The meters are emptied and the reads go on at their usual pace
for the take shown. Takes are told apart only where both names are said,
so an answer without one draws as before. Every recording answer of GET
/record/levels carries the name: the recorder has one such answer, and the
agent passes it on as it is. `test_agent_record_levels` now pins it.

Three new browser tests cover this. In
`test_a_read_of_one_take_that_lands_once_another_is_shown_is_dropped`,
another page's stop and start happen while this page's GET /record is held,
and a held read of take 1 lands once take 2 is shown, failed or with take
1's own levels. Nothing of it or of take 1's meters is drawn, and take 2's
own reads draw.
`test_reads_of_a_take_this_page_does_not_show_yet_are_dropped_until_it_does`
holds GET /record after the switch: take 2's reads are dropped, and still
asked, until the page shows take 2. `test_a_take_with_no_name_said_is_still_drawn`
takes the name out of either answer, and the meters still draw. With the
old page the first two fail. Without the check made at asking, the failed
case fails. Without the answer's name, the page-behind test fails. Without
going on with the reads after a drop, the page-behind test fails. With a
plain comparison of names, the nameless test fails both ways.
*(2026-12-27)*
