**A node's label, from #429's review.** Three more cases for
`patchbay._node_label`, each checked against qpwgraph's rule too: the
application name is compared with the label, not with the nick or
`node.name`, so a node described `D` whose nick or name is the application
name `a` is `a/D`, and a node with only a nick `x` and the application `x`
is `x`. The capture's comment on Sushi now says what the capture shows:
Sushi has no application name in it. `_node_label`'s docstring now says
what qpwgraph's source does with the two rules it does not compose, read
again in v0.9.9 and v1.1.0. `-N` numbers nodes that share a label, mode
and media type, in the order qpwgraph first sees them, so it cannot be
derived from a dump. ` [Monitor]` and ` [Control]` are per port and only
for a port that is not physical, composed on top by `_port_node_label`.
The monitor-port tests now take the node's label from `_node_label`, as
`live_port_nodes` does, rather than from `_display_name`. With #429 and
#430 together, the tuner's monitor port, not physical, is on
`PipeWire ALSA [fmit]/ALSA Capture [fmit] [Monitor]` and its input on the
label itself; #429's test now says so, port by port. Nothing generated
changes.
*(2026-12-25)*
