**Glass draws every field's words in its lens's light, and a placeholder
reads in both skins.** In Glass, the desk's fields still showed Rack's
near-white (#ECECEF): the panel's selects, a new rig's fields, the
visualiser's settings in Help, and the value fields (a dial's value, a
strip's dB and Master's). Over the Master plate's sandy lit top, Master's
"0.0 dB" read at 4.23:1. They are now Glass's lens text (#DFF8FF), and
Master's reads at 4.52:1 as drawn. A refused strip dB keeps its red. A
placeholder had been Chromium's grey (#757575), at 3.52:1 in Glass and
4.13:1 in Rack. It is now the skin's quieter words: Rack's muted grey
(#A1A3AD, 7.58:1 over a field's ground) and Glass's dimmer lens text
(#7FA3B5, 6.04:1). In Rack that is the only change. Over the desk, its
panel at each tab, a new rig's form, each unit's panel and Help, 10,814
elements' boxes and computed styles are as they were, except the
placeholder colour of the library's and a new rig's fields. The screens
before the desk get the same placeholder grey, and in Glass their value
fields get the lens text too. Two new browser tests cover the same
states. One measures each field's value, or its placeholder where it is
empty, against the pixels under its glyphs, in each skin. The other holds
each field's words to Glass's colours. Before the fix, the first failed on
Master and the placeholders, and the second on eight kinds of field. A
dial's field greyed as inert is left out, as a disabled one is. The desk's
other words in Glass were measured and not changed: several read under
4.5:1, and are listed for later. **Not run** on the rig. *(2026-12-27)*
