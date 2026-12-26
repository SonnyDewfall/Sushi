# The setlist file

A setlist is one file, `config/setlists/<name>.yaml`: the songs of a set in the
order they are played, each naming the rig it is played on (#224). The agent
follows one at a time, and C on the pedals steps on through its songs
([the agent](agent.md#setlists-224), [MIDI](midi.md#c-is-next-and-d-is-mute-all-224)).
The desk's Setlists tab ([the web UI](web-ui.md), [the guide](../guide/setlists.md))
writes these files through the agent's routes, and they can be written by hand.

```yaml
# A setlist: songs in the order played, each a rig of config/rigs/ (docs/reference/setlist-file.md).
kind: setlist
schema_version: 1
songs:
- rig: electric_board          # a rig of config/rigs/, by its file name
  name: Opener                 # optional: what the Song plate shows, the rig's name otherwise
- rig: guitar_vocal
- rig: electric_board          # the same rig may come more than once
  name: Encore
```

That is the whole format: no name (the file's name is the setlist's), no
description, nothing of the sound. A song is a place in the list, not a rig, so
two songs on one rig are two songs.

## What is checked

A file that cannot be used is refused with every problem, not the first, in the
rig file's words ([the rig file](rig-file.md)):

- `kind` must be `setlist` and `schema_version` 1; any other key at the top is
  refused (`setlist: unknown key 'name'`), as a misspelt key in a rig file is.
- `songs` must be a list, `[]` for none, of at most 500 songs. A setlist with
  no songs is a setlist: `POST /setlists/new` makes one.
- Each song is a mapping with `rig`, and `name` if it wants one; any other key
  (`tempo`, `key`) is refused, naming the song by its number from 1.
- `rig` is a rig's file name in `config/rigs/`, without `.yaml`: a plain name,
  with no `/`, no `..` and no leading dot, by the rig bin's rule
  (`rigbin.plain`), so a rig whose name a new rig could not take
  (`Guitar.Vocal.yaml`) can still be a song.
- `name` is text on one line, at most 200 characters; spaces at either end are
  dropped. Left out, the Song plate shows the rig's name.

**A song whose rig is not there is not refused.** A setlist outlives the rigs it
names: a rig deleted, or renamed by hand, leaves its songs in place, `missing`.
`GET /setlists/<name>` says which, C's Next skips them, and a setlist whose songs
are all missing is refused when played, saying so. Deleting a rig through the
agent names the setlists that use it, and does not refuse the delete.

New setlists and renamed ones take the new rig's naming rule (lowercase letters,
digits, `-` and `_`, starting with a letter or a digit, at most 64 characters).
A file written by hand under another plain name is listed and can be played,
edited and deleted by that name. A file whose name is not a plain one
(`.hidden.yaml`) is no setlist: it is not listed, and cannot be played.

## Written by the agent

A save of a setlist's songs writes the whole file: the header line above, the
kind and the version, and the songs in order. **A hand-written file's own
comments are not kept** by a save through the agent; a rig file's are, because
rig files are edited in place, and a setlist is one list given whole. Each
write is whole or not at all (written beside the file and renamed over it); a
new setlist and a rename never replace a file another program wrote at that
name. A setlist deleted through the agent is copied first to
`config/setlists/.deleted/<name>-<stamp>.yaml`, which git ignores; the one Undo
puts it back while it can, and that copy is for afterwards, by hand.

`config/setlists/*.yaml` is what is listed, the folder's own files only, so the
bin is in no list, as `config/rigs/.deleted/` is in none of the rigs'.

## The playing setlist

Which setlist plays, and its current song, is not in the setlist file: it is the
state file's `setlist: {"name", "song"}`, the song's index **from 0**, beside the
running rig and kept as Mute all is: through a live switch, a switch by restart
and a restart (`up --setlist NAME --song N`), and in the agent's own record of
the rig it holds. `down` ends the run, and the setlist with it. `sushi-rig
status` says `setlist    <name>, at song <n>` (from 1) while one plays.

**Numbering**: the routes, `/health`, the state file and `up --song` count
songs from 0; what a person reads (`status`, the Song plate's "3 / 12", a pedal's
line in `/health`'s `agent.midi.last`) counts from 1. A state file whose
`setlist` is not one (a hand edit, a name that is not plain) is no setlist: the
next switch drops it and says so (`setlist_dropped`), rather than failing.
