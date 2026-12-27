**Skins: Rack in its own sheet (the UI plan's pull request 16).** *Changed.*
A skin is a stylesheet chosen per browser, loaded after `style.css`. Rack,
the default and the only one, is `skins/rack.css`, and the boundary is
drawn so: the skin holds the palette, every colour either sheet uses (the
colour names moved whole from `style.css`'s `:root`, with `color-scheme`),
and the desk's paint, each surface's ground and shading in every state
(139 declarations of `background`, `box-shadow` and `filter`
from the desk's rules, under the same selectors and in the same order, so
the cascade is as it was), and the page's ground. `style.css` keeps the
layout, the type, the scale, the borders, radii, text colours and opacity,
painted through the skin's names, and every comment on what a rule is for.
The rules for the screens before the desk keep their paint in `style.css`,
through the same names. The choice is `sushi-rig.skin` in the browser's
storage, read by `skin.js` (a plain script, not a module, since a module
runs only once the page is parsed; so not `rig.js`) before the body is
drawn, said on `<html>` as `data-skin`; one the page does not know, or
storage that refuses, is Rack. No picker: the second skin brings its own,
with the swap of the link and a test of its first paint. Packaged:
`ui/static/skins/*.css` added to the package data. No visible change:
over ten states of the desk at seven sizes (1280x800, 1440x900, 320x568,
360x780, 390x844, 430x932, 844x390), every element's computed style before
and after, 52,597 elements and 29.4 million values, none differed; of 70
screenshots (the rig's uptime, the load and the times masked), 60 were the
same bytes and 10 differed by at most 5 in 255 on a channel, where two runs
of the unchanged page differ in 13, by up to 23. Tests: the link after
`style.css` and the choice before the page's scripts; both files served;
the desk drawn in Rack by default and when chosen, and for a choice it does
not know or storage that throws (each failing with skin.js's check, its
`try` or the link taken out); the colour checks over both sheets, and
`style.css`'s `:root` writing no colour. The layout tests are unchanged.
From the review: the package-data test matched with `fnmatch`, whose `*`
crosses a `/`, so `ui/static/*.css` took `skins/rack.css` there and not in
setuptools (a wheel built without the skins line had no palette, and the
test passed); it matches with `glob` now, and fails with that line
dropped. **Not run** on the rig. *(2026-12-11)*
