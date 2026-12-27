**A read of the last take's levels no longer counts as the next take's.**
The desk reads a take's levels every tenth of a second, one read at a
time. A read still out when a take stopped held back the next take's
first read until it landed, and when it landed in the next take it was
counted as that take's. If it had failed, the new take's meters were
faded. If it had worked, they were drawn for a moment from the last
take's stems. The guard added in #493 only dropped answers that landed
while no take was running.

Each take's reads now have a generation, a counter moved on whenever the
meters stop being wanted: the take stopped, the desk left or hidden. Doing
so also lets go of the read in flight, so the next take asks its own
first read at once. An answer from an older generation is dropped
whenever it lands. It fades nothing, draws nothing and schedules no
further read, and the current take's reads carry on as their own.

`test_a_read_of_the_last_take_that_lands_in_the_next_is_not_the_next_ones`
holds a read of take 1 across its stop and the start of take 2. It then
lets that read land, once as a failure and once with take 1's own levels.
Take 2's meters stay neither faded nor drawn, and take 2's own first read,
asked while take 1's was still out, draws them. With the old page both
cases fail: faded in one, drawn from take 1 in the other. Two half-fixes
fail too. Dropping old answers without letting the read in flight go
leaves take 2's first read waiting. Letting it go without dropping old
answers fades or draws as before.

One case is not covered. The generation moves only when a draw shows no
take running. If another page stopped one take and started the next
between two of this page's reads of the record state, a read out across
both would still count as the new take's.
*(2026-12-27)*
