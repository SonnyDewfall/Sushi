**A sink's monitor ports are named under qpwgraph's ` [Monitor]` node
(#430).** *Before:* `patchbay.live_port_nodes` put every port under its
node's own label, so a role naming a sink's monitor port (to record what
goes to the speakers, say) would save a link to a node qpwgraph does not
show, and the link would not be made. *Now:* a port that is not
`port.physical` and is `port.monitor` or `port.control` is under
`<label> [Monitor]` or `<label> [Control]` (both, in that order, for one
that is both), as `findNodePort` in qpwgraph's source names it, the same in
v0.9.9 and v1.1.0; and `live_node_names` holds those names, so `patchbay
check` finds a saved link to one live. pw-link's and a JACK client's names
for the port are unchanged. Tested against the rig capture's 17 monitor
ports, none physical; no machine file names one today, so nothing
generated changes. *(2026-12-24)*
