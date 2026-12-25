**A port on a client through PipeWire's ALSA layer is named by qpwgraph's
label (#402's review).** *Before:* `live_port_nodes` named a port's node by
its description alone, so a role on the tuner's ALSA stream would have
been written into the generated patchbay as `ALSA Capture [fmit]`, which
is not what qpwgraph shows or saved (`PipeWire ALSA [fmit]/ALSA Capture
[fmit]`), and its link would not have been made. The #62 test's docstring
said `_display_name` gave the saved label; for that node it does not.
*Now:* `_node_label` puts the application name in front as qpwgraph does,
when it is set and is not the label itself, and `live_port_nodes` names a
port's node by it; the JACK name a take records by is unchanged. Tested on
the capture (`fixtures/pw-dump-rig.json`): the tuner's ports are on the
saved label, Sushi's on `sushi`. The docstring is corrected. qpwgraph's two
other naming rules that #402's review reported, `-N` for a label already
taken and ` [Monitor]`/` [Control]`, are named in a comment and not
composed; qpwgraph's source was not re-read for them. A generated patchbay
with a role on such a node has not been loaded into qpwgraph. *(2026-12-24)*
