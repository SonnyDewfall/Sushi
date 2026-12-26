**The pedal's link to Sushi: which Sushi, and a remove's undo (#233).**
Three edge cases from the re-review of #223. *Before:* (1) the record of the
links the agent made to Sushi was kept by ALSA address alone, and ALSA gives
the next Sushi the last one's client number, so after a Sushi stopped with
no listener up to hear it go, a link made by hand to the next one counted as
the agent's, and a re-plan that wanted no link took it down. (2) A link taken
down by hand was remembered by the port, so a port opened again after a read
error, or a listener a refresh restarted, linked it again for the same Sushi.
(3) A live CC remove whose disconnect failed with the mapping still on was
undone by connecting it again, and Sushi 1.3.0 connects a second of one it
has (`MidiDispatcher::connect_cc_to_parameter` appends,
`src/engine/midi_dispatcher.cpp:177`, read in the cloned source, not run):
two where the running config says one, which the read-back marked
unconfirmed. *Now:* (1) and (2) are kept for the process with the Sushi
they are for, its client number and its process id from ALSA's client info
(`SequencerClient.get_client_info`, `ClientInfo.pid`, now in `ALSA_NAMES`);
where ALSA gives no pid, the number alone, as before. (3) The undo connects
an in-flight remove again only where Sushi's list says it came off; with
the list unreadable it is left, and Sushi's mappings marked not known. The
same read of the source shows a disconnect takes off every mapping of that
processor on that CC and channel, whatever its parameter (lines 198-206).
After the review: a hold is lifted on `up`, a restart and a switch
(`midi_listener.clear_by_hand`), as the link's reason had always said, and
kept by a re-plan; it is on the one input taken down, not every input of
that Sushi; with a pid not known either side it is only the port's that
saw it, as before, so it lifts in doubt; a listener's thread left reading
past its stop records none (`retire_ports`), and after the re-review
makes and takes down no link either; the port that saw a link go is known
by a token of its own, not `id()`, which CPython gives the next port (its
test opens every other next port on the last one's own object, so one is
at that address every run: CPython did not oblige once on #424's CI); a
hold goes once the pedal is linked to another input; and an `up` or
restart that changed nothing keeps the holds. The undo also leaves a
mapping alone where Sushi lists one on its CC, input and channel that it
cannot name ("parameter N"), and says it is not known. Shown against the
stand-ins for alsa-midi and Sushi's connection only; not run with a
sequencer or a real Sushi. *(2026-12-24)*
