**The set-up screens in Glass: Glass's own paint, words that read, and the
focus ring checked there too.** The skins review left four small things.
First, Rack's paint for the set-up screens was still in `style.css`: their
ground over the desk's body, a fit past Sushi's, Save with a change to
write, and the line under the head with its refused tone. It is in
`skins/rack.css` now, the boundary the skins drew: ground and shading in
the skin, place, size, type and edges in `style.css`. The rules sit before
the phone's held keys, so Save held in Play on a phone keeps a held key's
ground as before. Rack is unchanged: 22 states (both screens, a channel
open, a change to save, a layout past Sushi's, a pair refused, at 1280×800
and 390×844, in Edit and Play) give the same boxes and computed styles
before and after, 7,472 elements and 4.18 million values. A new check
fails if a desk rule in `style.css` sets its own ground or shading.

In Glass the screens had been a near-black slab over the sea. They are now
glass nearly opaque, as the panel is, so the desk under them does not
show. A row's edge, the line's and a fit's past Sushi's are a lens's, and
so is every select's and field's, on the desk too. An open row or device
is edged in aqua, as what is open is in Glass. Save with a change to write
is a lit key. A new browser test checks that every surface on the
screens, in each state, is painted in Glass's colours.

Second, dim words in Glass. A free input, an output no track uses and a
paired port were in Rack's grey. Measured against the pixels under their
glyphs, they read at 1.5 to 2.6:1, because the lens's glow lightened what
was under them. A row's second line, a field's name and the screens' own
lines read at 3.4 to 4.2:1 where a plate is lit along its top. Glass has
two new names for them, a softer light and a quiet one, and the quiet words
have no glow. A new browser test measures every word on the screens, in
each state, against each pixel under its glyphs as drawn, and holds it to
4.5:1 (3:1 for large type). Words on a greyed-off control are left out, as
is a list faded while no check says what it will be. A plate's name is the
desk's own and is left out too: over the lit screen key's glow, "Set up"
reads at 4.49:1, as it did before.

Third, Glass's focus-ring test now covers the set-up screens, Save with a
change among them. A shadow given to an open row without the ring first
fails it. Fourth, `test_ui_setup.py`'s docstring said the screens were not
shown in Glass, and that the machine file names a RØDE. Both were wrong.
It now says where layout and Glass are tested, and a check fails if a file
that runs over its fixture is not named there.

**Not shown:** a fit drawn past Sushi's. The check that refuses a layout
returns no counts, so no state here reaches one, and Glass's red for it is
written but never drawn. In Rack, a free row's words read at 3.8 to 3.9:1
over its well. The review asked about Glass only, so that is left as it
was. **Not run** on the rig. *(2026-12-27)*
