**Glass draws every field's words in its lens's light, and a placeholder
reads in both skins.** In Glass, the desk's fields still showed Rack's
near-white (#ECECEF): the panel's selects, a new rig's fields, the
visualiser's settings in Help, and the value fields (a dial's value, a
strip's dB and Master's). Over the Master plate's sandy lit top, Master's
"0.0 dB" read at 4.23:1. They are now Glass's lens text (#DFF8FF).
Master's field also gets an opaque lens ground of its own (#062238), as
the panel's selects have. Without it the sea showed through the plate,
and the sea behind it moves with the window: in the lens text, "0.0 dB"
read at 4.52:1 at 1280x800, 4.32:1 at 1440x900, 4.15:1 at 1920x1080 and
3.94:1 at 2560x1440. On its lens it reads at 14.69:1 at every size. A
refused level is now in the refused tone, a strip's as Master's, in both
skins. Before, style.css's own rule for a strip's level outranked the
refused rule, so in Rack a refused strip's "abc" was drawn in the
ordinary words' colour. A placeholder had been Chromium's grey
(#757575), at 3.52:1 in Glass and 4.13:1 in Rack. It is now the skin's quieter words: Rack's muted grey
(#A1A3AD, 7.58:1 over a field's ground) and Glass's dimmer lens text
(#7FA3B5, 6.04:1). In Rack those are the only changes. Over the desk, its
panel at each tab, a new rig's form, each unit's panel and Help, 10,814
elements' boxes and computed styles are as they were, except the
placeholder colour of the library's and a new rig's fields. The screens
before the desk get the same placeholder grey, and in Glass their value
fields get the lens text too. Two new browser tests cover the same
states. One measures each field's value, or its placeholder where it is
empty, against the pixels under its glyphs, in each skin, at 1280x800,
1440x900, 1920x1080 and 2560x1440. The other holds each field's words to
Glass's colours. Before the fix, the first failed on Master and the
placeholders, and the second on eight kinds of field. A third types
something unreadable into a strip's level and Master's, in each skin,
and checks the refused tone. The measure now scales its boxes by the
screen's pixel ratio, so it reads the same at 2x, and a word with no
glyphs drawn, hidden or covered, fails as such rather than reading as a
contrast. A
dial's field greyed as inert is left out, as a disabled one is. The desk's
other words in Glass were measured and not changed: several read under
4.5:1, and are listed for later. **Not run** on the rig. *(2026-12-27)*
