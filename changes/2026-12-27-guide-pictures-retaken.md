**The guide's pictures retaken from today's desk**

Eleven of the guide's thirteen pictures had aged and are taken afresh with
`tool/tests/guide_shots.py`, at the same sizes and clips as before. They now
show the **SETLIST** legend that the left-hand plate has had while a setlist
plays (8 Dec), the Rigs tab's **Set up inputs and devices…** key, the **Wah sweeps** list
on a plugin's pedal panel, the mix faders as they are drawn now, and the
Search field's lighter placeholder. The amp's picture and New rig's are
unchanged. The removed x42 Mono is in none of them: the old `library.png`
that showed it is no longer used by the guide.

Two fixes to the script. The Save and revert picture could not be taken:
with the page's clock held still, the page stopped reading the rig after a
dial turn, so **Save** never lit. The clock is now set to the picture's time
and left to run, which shows the same times. New rig's picture is clipped
below **Set up inputs and devices…**, so it keeps its framing, starting at Rig name.

That key read "Set up inputs …": it was 120 px wide and its words need
199, but the guides and pickup day tell the user to press the whole label.
It is now as wide as its words, 201 px, on its own line under New rig,
Save as… and Revert…, with nothing else on the Rigs tab moved. A browser
test checks that the keys show all their words and are at least 24 px
tall, at 1280x800 and 390x844, in Rack and Glass. It covers the Rigs tab,
shut and with each of its parts open, and Setlists and Help in full. On the
other tabs it reaches only the few keys the test's stand-in draws, not
their items' keys. It does not measure armed words, Setlists' own forms,
the More panels or `select`s. It found one
more: on a phone, the Help tab's "Switching rigs" link needed 111 px and
had 108. Its words were wider than the inside of the key, and showed whole
only by spilling into its 8 px sides. The Help keys now have 4 px sides, as
the Rigs tab's row of three has, so the words fit inside. They look the
same, and no key moves.

The alt texts that named the **SONG** plate, or left out the new key and
list, say what their pictures show, and the Setlists guide says when the
plate reads **SETLIST**.

*(2026-12-27)*
