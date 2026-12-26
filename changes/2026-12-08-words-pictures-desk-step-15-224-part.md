**Words and pictures for the desk (step 15, #224 part 5, #21).** The
guides, the reference and the README describe the desk, the one screen, in
its own labels: the plates (Rig, Status, Load, Master, Mute, Mode), the
message line and Undo, Tuner, Song and Record, the rack and its units, the
mix and a channel's panel, and the panel's seven tabs. Nothing in them
names the old rack, the stage, the lock, the New rig screen, the Library
drawer, RIGS, PEDALS or the song band, except as the history of a route or
a measurement. *New.* `docs/guide/setlists.md`, #224's part 5: the Song
plate, making, playing and changing a setlist, songs whose rig has gone,
the phone, and what goes wrong; the guides' README and the root README
link it. `troubleshooting.md` gains "From a terminal" (#21: `status`,
`up`, `down`, `restart`, the PATH and "a rig is already running"); `sushi-
rig logs` and `up --headless`, which #21 names, are not commands now and
are not written. *Changed.* `web-ui.md` goes from 2,526 lines to 1,334:
the old screens' sections are gone, and it says what the desk is, with the
phone's layout, the dials and faders, and a note that every run on the rig
it records was made on the screens the desk replaced. `midi.md`'s
"Assigning from the rack (#192)" is "Assigning from the page (#192)", and
its links and `agent.md`'s follow. `docs/ui/rack.png` and
`docs/ui/stage.png`, which nothing links now, are gone. *Pictures.*
`tests/guide_shots.py` takes them all from the fake rig in Chromium at
1280x800 and 390x844, at twice the density: desk, desk-phone, setlists,
setlists-phone, start-a-rig, shaping-a-sound, amp, add-a-plugin, save-and-
revert, recording, channel and pedals; rack, stage-phone, library and new-
rig are gone. *Left as it is.* New rig's form in the Rigs tab draws its
fields about 142 px tall, before and after the switch (#318), so it has no
picture; `guide.py`'s docstrings still name the old screens' `from`
values. No Help key leads to the Setlists guide yet (the User guide key
does). *After review.* A key that cannot act now keeps its word and is
faded; a press says why on the message line (Save's "No rig", Remove's
"Last channel"), and the guides say so where they had it reading the word.
Switch and Stop ask before dropping unsaved changes (C, Go, Next and Back
do not); Save as is an Undo step that cannot be taken back; Save as… and
Revert… open in Play; Back is live in Play. The pictures wait for what
each shows; the free space, the saves' times, the commit's dates and that
page's clock are fixed, so save-and-revert.png is the same file run to
run; a stand-in with no recorder answers GET /record as the real recorder
does for its rig. Troubleshooting adds the patchbay (qpwgraph, the Links
lamp) and `LV2_PATH` for a hand-run Sushi (#21); #21's crossover note is
left out (no rig's plugin with bands and crossovers was found to check it
against), and HOWTO.md is the guide. Mute all is released, never Unmuted
(the desk's key always reads Mute), and xruns are the Load plate's; a test
keeps the old screen's MUTED band, XRUNS tile and Unmute out of every page;
the Master fader's title while muted says Mute all too.
**Not run** on the rig, a phone or Carla: every word was checked against
the page over the fake rig only.
*(2026-12-08)*
