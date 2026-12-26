**The switch after the review of #318.** *320 px.* `PHONES` starts at
320x568 now, so every stacked-desk test that walks the phones runs there.
Before the fix six of them failed at 320 (the mix scrolled sideways with
six channels, the rack's seven tabs fell in rows of 3, 3 and 1, the
panel's and the amp's value fields were 40 px, and the walk could not
reach strip 6). Below six strips across (`DESK_MIX_ROW`), the Mix wraps
into even rows (`R.deskMixGrid`: six channels at 320 are two rows of
three, each strip 46 px or more, the 44 px keys kept), and the plate grows
by a row's height so nothing below it moves under a press. The rack's tab
rows are shared out evenly, the longer first (`R.deskTabRowStarts`: seven
tabs in three rows are 3, 2 and 2). A panel's controls are two a row
where three would make a value field narrower than two thumbs (320); 360
is unchanged at three. Turning a phone re-lays the desk out (an
`orientation` listener), since 320 to 568 crosses no width query. At 320x568
`test_a_phone_gets_the_desk_stacked_with_what_is_played_first[320]` wants
the Song plate's Next on the first screen, and the four top rows (Rig,
Status, Load and Master, Mode) took 472 px, so Next ended at 629. The
owner's call: below 360 px those rows are tighter (96 px, not 112: each
plate's padding 6 px above and below, its legend 4 px over what it holds,
Status's lamps 24 px tall rather than 30, from the top, so the Pedals
lamp's key still ends at the plate's foot), every plate, lamp and its
words kept and every key at its size, and Next ends at 565. With Next in sight the same test found the message line
120 px wide at 320, under the 160 it keeps for its words, so below 360 px
the band's Undo is 64 px wide and Mute 60 (88 and 80 above), each a thumb
with "Undo?" and "Mute" whole: the line is 164. Nothing at 360 px and over
changes, and a 320 px phone turned sideways is over it. *Smaller
fixes.* Amp on from the panel says Play's refusal
first, as the amp card does (not reachable from the page today, since
Play closes the panel). Applying a setlist, making one and deleting one
say Play's words where they said the lock's. A key armed while the page
draws (a new rig followed by the agent's revert question, kept) is drawn
armed after that draw, not by a draw inside it. An old address followed from the desk
goes back rather than leaving a second history entry for Back. Undo's
`screen` defaults to the desk, and `saveThenDrop`, uncalled, is gone.
*Tests.* The refused-change test also has the line's words with the vocal
tab open and a recorder crash lighting the Record lamp; the drawer's add
is ported, and names what it does not hold (the units after the new one
are rebuilt one place down; Add is not marked busy); Play's hold on a
fader adds a tap on the lane and the wheel each way; a channel's removal
keeps board's MIDI control `a`. In `tests/REPLACED-TESTS.md` the 122
rows whose note was a matched word ("holds \"…\"") now say what the desk
test asserts: 33 cite another test (7 of them also reclassified), 31 are
ported (part) with what is missing named, 65 keep their test with a
precise note. The [320] rows cite tests that run at 320. The table is
176 replaced, 177 ported, 99 ported (part), 18 dropped by design, 42
dropped by the owner and 4 for #314: 516 ids. **Not run** on the rig or
on a phone. *(2026-12-06)*
