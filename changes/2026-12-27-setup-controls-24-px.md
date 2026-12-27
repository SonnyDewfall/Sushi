**Every control on the set-up screens is at least 24 px tall.** The
"+ Group" key on the outputs' feet was 16 px tall beside its 32 px
field, under a hand's least target of 24 px, and squashed. A recording
group's "Remove" key was the same. Both are now 32 px, the height of the
field beside them, centred on the same line, so the line itself does not
move. A browser test found two more on the devices screen, fixed the same
way. "Show devices with nothing named" had a 13 px box to tick, and it is
now 24 px. A named port's label field was 20 px, because its `flex: 1` in a
column gave it no height of its own; it is now the 30 px its rule asks
for. A named port's row is 8 px taller on the laptop (44 to 52 px) where
the label sets its height, and 10 px taller on a phone. The test checks
every button, pick and field on the set-up screens, on each screen and
device and with a group added, at 1280x800 and 390x844, in Rack and
Glass.

The pick-width test now waits for the page's fonts before it measures. The
amp tag's place on the Mix plate is now checked to within half a pixel, so
a fractional zoom's rounding is not read as a move; it still holds the
fader 20 px down its row. Nothing was run on the rig or on a phone.

*(2026-12-27)*
