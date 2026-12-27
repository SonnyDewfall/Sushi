**Skins: Glass on the sea (the UI plan's pull request 17).** *Added.* The
second skin, the mock-up "Glass on the sea": glass plates, gel keys, lit
lenses and glass-bead lamps over a photo of the sea. Chosen in Help under
Visualiser (**Skin**: Rack or Glass, a key each, the one in use lit,
`R.deskSkinChoice`), kept in the browser (`sushi-rig.skin`). Offered on a
laptop's width only: the desk stacked (932 px and under) has no Skin and is
always Rack, whatever was chosen. `skins/glass.css` is laid over Rack, not
instead of it: Rack stays linked and paints what Glass does not, so a part
added later is drawn in Rack's paint until Glass gives it its own. Its link's
media is the complement of `R.deskPhoneQuery`, and `skin.js` writes it with
`document.write`, since only a link the parser makes holds the first paint
until the sheet is in (a link added as a node, or its media changed, did
not, in Chromium 159). Glass sets only paint (`background`, `box-shadow`,
`filter`, `backdrop-filter`, `border-color`, `color`, `text-shadow`), never a
size or a place, and names its colours in its own `:root`, never Rack's again
(`test_ui_tokens.py` holds both, and the colour checks now cover both
skins). The layout follows Rack's, not the mock-up's hand-placed one, so the
desk's 32 layout tests on the laptop run once in each skin (`[rack]` and
`[glass]`, the `desk_skin` fixture in `conftest.py`, which fails a Glass run
that never asked for Glass's sheet and a Rack run that did). Its type is the
page's own; the mock-up's faces are not bundled. **The sea**:
`skins/sea/sea.jpg`, "close up photo of water" by Angelo Pantazis, under the
Unsplash License, made 1920x1080 (97 KB), with `SOURCE.txt` giving its page,
original, licence, how it was made and its checksum. It is asked for only
where Glass is drawn. The mock-up's own photo (1280x800, no metadata) could
not be traced to a source or licence, so it is not used; this is the nearest
found that can be bundled, lighter than the mock-up's, under a dark wash.
Packaged: `ui/static/skins/sea/*`. Tests: Glass drawn where chosen at 1280,
1440 and 933 px and Rack at 390, 932 and 900 px, and a window narrowed and
widened across 932/933; the first paint held for Glass's sheet on a laptop
and not on a phone; skin.js's list and width the same as rig.js's; Help's
Skin (its keys, the choice kept across a reload, Rack again unlinking Glass,
none stacked) and nothing moving as it changes; the sea's checksum and where
it is fetched; paint only, and Glass's names its own. Each fails without
what it holds. Two tests changed: the unknown skins Rack falls back to are
now `sea` and `Glass`, since `glass` is known; and the package's file list
names Glass and the sea. **Not run** on the rig, and not seen at playing
distance. *(2026-12-17)*
