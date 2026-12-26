**A rig save writes the shared amp with its plugin.** *Before:* when Set
up's save made or kept a shared amp from an amp with no knobs, it took only
the plugin the file's shared amp had. Converting a rig of own amps back to
one shared amp, from an own amp that no save had given knobs, wrote
`amp: {model: ...}` with no plugin. It played, since the amp defaults to
nam, but `sushi-rig plugins assemble`, `add` and `check` refuse an amp
naming no plugin, for the whole checkout. *Now:* the shared amp a rig save
writes always carries a plugin. It is the one the save gives (the kept
channel amp's), else a channel amp's of the file on that model, else nam.
The amps check reads an amp naming no plugin as nam, so a plain save that
writes the plugin in is still not checked and keeps knobs saved elsewhere.
Tested at the agent, including the compiled rig's plugins, and in the
layout code. *(2026-12-26)*
