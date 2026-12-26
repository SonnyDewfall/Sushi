**The agent's CPU under a page's poll, and fewer `pw-dump` runs.** On the
rig the agent sat at about 31% CPU while it crackled, and a `pw-dump` was
among the busiest processes (Sonny's capture of 22 Dec). Measured here with a
stand-in Sushi on gRPC (elkpy's own proto, the compiled `interesting-3`: 4
tracks, 25 processors, 129 parameters) and the desk page in headless
Chromium: about three quarters of the agent's CPU was GET /live, which every
open page polls once a second, and half of each /live's Sushi calls were the
same questions asked twice. `capture` and the parameter info walked the same
rig one after the other. `read_rig` now asks each track list, chain,
parameter list and value once for the two (`live._ReadingOnce`): 368 gRPC
calls a read become 209, about 73 ms of the agent's CPU a read becomes 45
here, and about 83 ms a poll of the whole desk page becomes 55. A bare
/health once a second was 0.1% before and after: it was never the cost. A
value both report is now one reading. The supervisor's look at Sushi's place
in the graph, its look at the patchbay's links and the agent's at the amp's
wiring now share one `pw-dump` (`patchbay.SHARED`): each takes the latest if
it is under its own interval old and not the one it had last, so a look made
again to be sure is a new reading, and a failed read is not kept. The
graph's look comes round every 10 s, with the other two, where it was every
5 s: about 0.1 dumps a second where they took about 0.4 (counted in the
tests, not on the rig), and a PipeWire stopped or stalled is said within
about 20 to 30 s, where it was about 10. The amp's look a restart is decided
on reads afresh. What waits for links to be made (`up`, a restart, the amp's
start), doctor and the CLI read their own, as before. **Not measured on the
rig**: the agent's CPU there and the `pw-dump` rate; with a real Sushi a
read's calls cost what they cost there, and a rig with more parameters costs
more. Open for Sonny, on the rig, before and after this lands, with a rig
up and the desk open in one browser tab: the agent's pid is
`jq .pid "$XDG_RUNTIME_DIR/sushi-rig/agent.json"`, then `pidstat -p <pid> 1
30` (or `top -b -d 1 -n 30 -p <pid>` where sysstat is not installed) and the
average of its %CPU column; `ps`'s %CPU is the average since the agent
started, not now. *(2026-12-24)*
