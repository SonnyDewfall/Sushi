**A take replaced under its own name has ended, even when the page missed the stop.**
The page knows a take has stopped from having seen it run: it ended when
GET /record no longer showed it recording. It only compared names, so
another page could stop take 1 and start take 2 under the same name
between two of this page's polls. Take 1 was then never seen to end, and
this page never asked the visualiser for its cover.

The page now tells takes apart as the meters do, by `name`,
`started_at` and `take_id` wherever both sides say them. A field missing
on either side is no difference. `R.otherTake` and `R.TAKE_FIELDS` now
live in rig.js and serve both: the meters' reads and `R.takeEnded`. A
take's run, which keeps its cover to one ask, is now its `take_id`, or
`started_at` where none is said. Two starts in the same second share
`started_at`, and the second take's cover was not asked for.

The agent refuses take 1's cover then (409 `no_take`). It has archived
take 1, and a cover is only for the take that has just stopped, as for any
take another has started since. So the page asks and is refused, as it
already was when the next take had another name. Take 2 is asked its own
cover at its stop and keeps it.

GET /record's docstring and docs/reference/web-ui.md now say `take_id`.

`test_a_take_replaced_under_its_own_name_has_ended_by_its_take_id` checks
`R.takeEnded` and the run on their own.
`test_a_take_replaced_under_its_own_name_between_polls_is_asked_its_cover_and_so_is_the_next`
holds the page's GET /record while another page stops and starts "riff"
in the same second. It checks that take 1's cover is asked for and
refused `no_take`, and that take 2's cover is written. With the old page
both tests fail. With the run kept by `started_at`, both fail too: take
2's cover is never asked.
*(2026-12-27)*
