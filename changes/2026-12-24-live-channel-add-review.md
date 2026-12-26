**Adding a channel live, from #428's review (#400).** *Before:* a link the
graph refused, or a port missing from it, failed the add's step and the
switch restarted into the file: the sound stopped mid-song to wire one
channel, the likeliest failure on the rig's first run. A second channel on
an input a running channel plays (a blend) was added live a chunk behind
it, summing as a comb filter (first notch near 375 Hz at 48 kHz) until the
next start. No load check ran before the add. The sends' ramp waited a
fixed 30 ms (8 ms to spare at a 1024 quantum, none at 2048). A removal
planned its unlinks from the role, so with the role's device unplugged it
found no links to take away. A run whose state file named no machine file
failed at the step. When Sushi failed the track after its input was
linked, the unlink read the running rig's config, which has no such track,
and took nothing away. The UI's stand-in switch took no `add_tracks`, so
Undo of a removal answered `how: restart` in the browser tests. *Now:* a
link refused before Sushi is asked for the track is refused, not restarted
into: 409 `not_wired`, the file put back, no Undo kept, any link made taken
away again, the rig untouched. A port not in the graph is found before
anything is written (`Links.check`) and asked as a restart
(`not_in_graph`). A blend is a restart, asked, with why (`shared_input`, by
role or engine input; the tuner's track does not count). The add runs
#137's `top.add_budget` check before writing (`over_budget`). The ramp's
wait is `ramp.settle` of the block pw-top measured, passed to
`live.add_live_track` and `remove_live_track` as `settle_s`. `unlink_track`
reads the track's Sushi inputs from its compiled `inputs` alone. A state
file with no `machine` plans the add as a restart (`track_added`). The
docstring on the add's order now says what keeps it unheard: the source is
connected last. `test_agent_channel_add.py`'s test of a refused link pinned
the old restart and now pins the refusal, on purpose; its channels and
`test_live_channels.py`'s plans are on a role no running channel plays (a
USB mic added to the test's machine file), as a blend is now a restart.
Tests added for each change, for `pw-link -d` on a link already gone, and
for `link_track` trying a source's second name. **Not run:** any of it on
the rig, or against PipeWire.

From the re-review: the Undo of a live removal whose channel cannot be
relinked answered 200 "Undone" with `how: restart` while the file held
the channel again; it now puts the file back (`saves.restore`), keeps the
step, and answers 409 `not_wired` as the add does. A refused add finished a
running take before it was refused, as every switch does, and said nothing
was changed; it now says the take was finished. A refused add left its
"before adding" revert point and put the file back with a plain write; the
point is now kept only once the add stands, and the file goes back
atomically. Tests pin that only a link refused with no step applied is
refused (one after a bypass step restarts), that a graph check that raises
is a restart, that the load is read again when another add went in during
the reading, and that the tuner's input alone is no blend while an engine
bus counts its two channels. With the amp per channel in (#417), a channel added live
behind a shared amp is told by the amp's own input (`amp.shared_role`) rather
than the guitar's alone, so one added on vocal-in behind a shared amp there
is a restart; a load's amp note already followed it. With #442 in, the note on a take a refused switch finished
is worded in one place for both forms, and a switch refused after a live
attempt that sent nothing (its restart check refusing) carries the take in
the switch's, the add's and the undo's answers, as `not_wired` does. A refused switch behind a file written (an add's, a revert's)
now reads as one sentence after another, with no "unless the switch got
part-way" after a refusal that touched nothing. With master's group moves
in, a channel added in the same switch as another's group move is planned
live, the move first; the moves look only at the tracks that stay. *(2026-12-24)*
