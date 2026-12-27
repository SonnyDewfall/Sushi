**A channel's panel reads its rig's file once as it opens.**

Opening a channel's panel read the rig's file for Add amp and Remove amp
twice. It read the file directly, and then again once every rig's channel
list had answered. That second read could land after the file was changed by
hand. It then redrew the key from the changed file before anything was
pressed: a held "Add amp" waiting for a model. The test that presses Remove amp
over such an edit then waited on that key until it timed out, about one run in
four under load. Two reads of one file could also answer out of order and draw
the older one.

The panel now reads the file once as it opens. A write still reads it again
afterwards, as before. A new browser test holds the channel lists until after
an edit by hand and checks the file was read once and the key is unchanged.

Tested in this container's browser under load; not run on the rig.
*(2026-12-27)*
