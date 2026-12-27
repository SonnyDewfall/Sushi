**Skins: Glass polished (review of the UI plan's pull request 17).**
*Fixed.* Three things the review of Glass found. A lamp that was off said
its name as brightly as one that was on: its word is now a dimmer blue
(`--lens-text-dim`) and only an ok lamp's is the lens's light; a bad
lamp's stays coral. The focus ring, the page's amber, was lost on a key
lit in the sun: Glass now rings in orchid (`--orchid`) on every selector
`style.css` rings in the accent, by an outline or a border (a value
field's), and `outline-color` joins the paint Glass may set. Orchid is
3:1 against the named colours (3.1 to 3.3 against the sun, lime, aqua and
the sea; 1.49 against coral, which it is not held to), and distinct by
hue on the glass, not 3:1: measured pixel by pixel against what is drawn
under it, the ring is 1.05 to 1.6 on most keys, wells, dials and faders,
lying in a glow or on the glass. A two-tone ring was tried: a white band
beside it, drawn as a box shadow, keeps a key's own shadows only if each
of the 71 box-shadow rules of Rack's and Glass's sheets is written again
for focus, and even then reached 2.94 on a lit Play key and 2.77 on a lit
Power key, whose glow is as light; replacing the shadows on focus drops
the key's glow and drop. So the ring stays one tone. The `desk_skin` fixture checked that a Glass run asked for
Glass's sheet, not that the sheet was applied: it now reads each page as
it loads and fails a Glass run at a laptop's width whose page has no sea
(Glass's gradient on `<html>`), and a run in Rack, or stacked, whose page
has one. The photo and the Master slider's colour are unchanged. `desk_skin` asks for `browser` itself, so a test that uses it is a
browser test as collected. Tests: an off lamp's word dimmer than an ok
one's in both skins, and Glass's the two named colours; orchid's
contrast against the named colours; every accent ring in `style.css`, an
outline's, a border's or a box shadow's, rung in orchid in Glass (and
what counts as one); a lit Play key's ring orchid in Glass and amber in
Rack, and a strip's level's border; a `desk_skin` test that never names
`browser` has it among its fixtures; and the paint list. Each fails without
its part: the fixture, with Glass's link given a media that is never met
(the sheet asked for, not applied), errors the Glass runs of a layout test
the old one passed. **Not run** on the rig, and not seen at playing
distance. *(2026-12-19)*
