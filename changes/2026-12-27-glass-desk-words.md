**In Glass the desk's words on a lens read at 4.5:1 at every window size,
its words on the glass are shaded, the idle tuner is greyed rather than
hidden, and a refused field shows its refused edge.**
In Glass, much of the desk's text was in Rack's colours over glass and
lenses that the sea shows through, and it read under 4.5:1 as drawn:
- the status's quiet words (the xruns, a take's "0:00", "Unmeasured",
  "No setlist", "Next · —", the tuner's scale) at 2.3 to 3.7:1;
- the off "Amp" lamp at 3.0:1;
- the refused tone ("Up 12 min", "Record: old run", "Old run", the
  message's time) at 3.2 to 4.4:1;
- a plate's name over the glass's lit top at 2.7 to 4.4:1;
- a strip's name at 3.3 to 3.8:1;
- a rack unit's name, plugin, dial names and dial values at 1.6 to 4.5:1.

At 2560x1440 not even white read at 4.5:1 over the lit glass. The
lens's quieter words are now its soft light and unlit, and the refused
tone on a lens is coral's light, as a bad lamp's word already was. Those
read at 4.5:1 or more at 1280x800, 1440x900, 1920x1080 and 2560x1440.

A word on the glass (a plate's name, a strip's, a unit's name, plugin and
dials) is now in the lens's words with a dark halo close round it. That
is a change to how Glass looks, for Sonny to judge by eye, and the halo
does not make every such word 4.5:1:
- The test measures the ink against the ground under the glyph, where
  the halo is darkest. There each word reads at 4.5:1 or more at every
  size, and at 5.0:1 or more at 1280x800 and 2560x1440.
- An eye reads a glyph's edge against what is just outside it. Measured
  1 to 2 px outside the glyph, the 10th percentile is 4.1 to 7.7:1 at
  1280x800 and 3.6 to 6.4:1 at 2560x1440.
- At 2560x1440, eleven words are under 4.5:1 there: "0.62" 3.57,
  "GxTubeScreamer" 3.81, "Level" 3.86, "Rack" 3.88, "Load" 4.01,
  "Drive" 4.11, "Mix" 4.16, "Status" 4.21, "overdrive" 4.23, "Tone"
  4.34 and "Tuner" 4.37. At 1280x800 five are: "Load" 4.05, "Rig"
  4.07, "Status" 4.31, "0.62" 4.33 and "delay" 4.48.
- Without the halo, in the same colours, the same ring reads at 2.8 to
  5.0:1 at 2560x1440.

Four things are greyed on purpose and are not held to 4.5:1:
- a plugin switched off, faded by style.css (in Glass 1.4:1, in Rack
  2.4:1);
- a pinned unit (the amp, the limiter) switched off, faded by style.css
  (not measured: the test's rig shows no pinned unit);
- a dial that is read-only or missing, faded in the panel (2.3 and
  2.4:1);
- the tuner hearing nothing, greyed by rack.css's `--tuner-none`
  ("greyed, never hidden", 3.0:1 in Rack).

The first three are unchanged. In Glass the tuner's grey was about the
colour of the lens under it, 1.0:1, so it was hidden. It now uses the
lens's dim words, unlit, at 3.5 to 4.3:1.

A value field is refused only while it is being typed in, and the focus
edge was drawn over the refused one: the accent on a strip's level in
Rack, and the orchid on every field in Glass. Refused, the edge is now
the refused tone in both skins. In Glass a field being typed in is on a
solid lens, a strip's and a dial's as Master's already was, where those
two took Rack's ground. Rack is otherwise unchanged.

The as-drawn test now measures every word on the desk as well as every
field, in both skins at the four sizes, against the ground under each
glyph. The greyed words are named by the state that greys them, are held
only to being drawn, and the idle tuner is held to 2.5:1. Before the fix it failed in Glass at every size,
on 368 to 392 lines. The refused-tone test now checks the edge. A new
test checks the ground of a field being typed in. **Not run** on the rig.
*(2026-12-27)*
