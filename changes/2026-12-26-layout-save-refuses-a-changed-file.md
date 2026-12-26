**A rig's layout save refuses another writer's change to what it would
overwrite, and nothing else.** *Before:* the set-up screen read a rig with
`GET /rigs/{name}/layout` and posted the whole layout back on Save; the
desk's Add amp and Remove amp did the same in a smaller window. `POST
/rigs/{name}/layout` took no word of what the layout was made on, so a
change that landed in between was written over: a channel added elsewhere
was taken away, an input changed elsewhere was put back. *Now:* the read
answers a layout hash, `iosetup.layout_hash`, of exactly what the save
overwrites. That is the channels, their names and order, each one's input,
amp (its model, "none", or none) and group, the shared amp's model and
input, the master's output and the recording groups. It is read key by key
from the same lists the save takes (`LAYOUT_KEYS`, and the channel's), and
a key added to those without a reader fails at import. The save must send
the hash back, or it is a 400. Under the rig files' lock, a file whose
layout parts differ is refused, 409 `stale`, and nothing is written. The
answer gives the hash as written. What the save keeps from the file (amp
knobs and plugins, chains, levels, widths, comments) is not in the hash,
so a change there never refuses a save (#445's review, M2, whose test
passes unchanged). The set-up screen sends the hash it read the rig at,
and its Read again reads it afresh. The desk sends the hash of the file as
it reads it again at the press. Tests: the hash catches each part and
ignores each kept change, and a save of every key leaves each ignored
change in the file. The agent refuses a channel added and an input changed
between the read and the save, and goes through over knobs, a description
and a comment changed. The set-up screen and the desk are each refused a
channel added and an input changed by another writer, the file left as
that writer made it. *(2026-12-26)*
