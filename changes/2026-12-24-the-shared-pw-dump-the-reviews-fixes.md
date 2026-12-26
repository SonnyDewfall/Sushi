**The shared `pw-dump`: the review's fixes.** A PipeWire slow to answer but
answering was never said any more: the links' and the amp's looks read with
5 s and kept a dump that took 3 s, the graph's look was handed it, found
Sushi there and never reached its second miss. A kept dump is now handed only
to a look whose timeout it was read within, so the graph's look keeps its
2 s. The amp's look a switch or a restart is decided on reads its own dump
(`patchbay.read_afresh`), where emptying the shared one could be undone by a
read already under way. The amp's look takes a dump at most 5 s old, half
its pace, so a "wired" a switch goes on is of the graph at most about 15 s
before (it was 10, and the sharing had made it 20). A look is never handed a
dump begun before its own last, and the links' look none begun within its
2 s settle of it, so the look made again to be sure sees the graph as it is
then; and a slow dump finishing after a newer one began no longer replaces
it. Simulated with stand-ins (a PipeWire answering in 3 s for ten minutes:
every graph look says it not answering), not on the rig. *(2026-12-24)*
