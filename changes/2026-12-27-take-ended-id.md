**A take's cover is asked only when it ends to idle, names its start, and a retake in the same second has its own.**
The page knows a take has stopped from having seen it run, and asks the
visualiser for its cover then. It compared names only. When another page
stopped one take and started the next between two of this page's polls,
the page asked for the first take's cover while the next one ran, if the
names differed. If the names were the same, it never saw the first take
end at all. An ask made while a take runs can only be refused (`no_take`),
because a start leaves the agent no take to give a cover. If that take was
stopped before the ask came, the ask was let in and put on that take's
folder, and then the take's own cover was refused (`cover_exists`).

The page now tells takes apart as the meters do, by `name`, `started_at`
and `take_id` wherever both sides say them. A field missing on either
side is no difference. `R.otherTake` and `R.TAKE_FIELDS` now live in
rig.js and serve both the meters' reads and `R.takeEnded`. A take that
ends as another records has ended, but only a take seen ending to idle is
asked its cover. A take's run, which keeps its cover to one ask, is now
its `take_id`, or `started_at` where none is said. Two starts in the same
second share `started_at`, so a retake begun in the same second as the
take before it was never asked its cover.

The cover's POST now names the take's `take_id` beside its name, where GET
/record said one. The recorder's stop now says the take's `take_id`, and the
agent keeps it with the name of the take it last stopped. A cover naming
another start is refused `not_latest`, so one meant for an earlier take of
the same name can never land on a later one. A cover naming none is taken
for the last stopped, as before.

GET /record's and the cover route's docstrings, docs/reference/web-ui.md
and docs/reference/agent.md now say `take_id`.

`test_a_take_replaced_under_its_own_name_has_ended_by_its_take_id` checks
`R.takeEnded` and the run on their own.
`test_a_take_switched_between_polls_asks_no_cover_then_and_the_next_has_its_own`
holds the page's GET /record while another page stops one take and starts
the next in the same second, under another name or the same one. No cover
is asked at the switch. The next take's cover is asked at its stop,
naming its `take_id`, and is written.
`test_a_retake_under_the_same_name_in_the_same_second_gets_its_own_cover`
stops and starts "riff" twice in one second, and each take is asked its
own cover. `test_a_cover_naming_another_start_of_the_same_name_is_refused_and_one_naming_none_is_kept`
checks the agent's side.
`test_a_cover_naming_a_start_is_kept_where_the_stop_named_none` checks an
older recorder whose stop says no `take_id`: a cover naming one is kept.

With master's page all four page tests fail: under another name it asks at
the switch, and it never names `take_id`. With the run kept by
`started_at`, the unit test and the same-second retake fail. Asking at
the switch fails both switch cases. Not sending `take_id` fails both
switch cases and the retake. Without the agent's comparison, the agent
test fails. Comparing even where the stop said none fails the older
recorder's.
*(2026-12-27)*
