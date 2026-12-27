**Skins: Glass's focus ring in three bands.** *Changed.* Glass's focus
ring was an outline in orchid, which a lit key's glow and the glass lost:
measured on the desk as drawn, pixel by pixel against what lies under it,
it was 1.0 on Play lit, Start lit, Mute lit in coral, a plain key and a
dial, 1.13 on a lens and 1.69 on a key in the mix. It is now three bands of 2 px,
white, orchid and near-black (`--orchid-ink`, new) from the control
outward, drawn as shadows (the outline made transparent), so nothing
moves: at every point round each of those seven, one band or another, as
drawn, is 3:1 or more against what it covers there, measured band by band
(3.41 at the worst, Play lit beside Edit; 4.1 or more on the rest), and
the orchid is 3:1 or more against the white and the near-black beside it.
A focused desk key, well, tab, dial, unit key or light is raised above its
neighbours in `style.css` (`z-index: 1`, nothing moved): Edit, 4 px from
Play, covered Play's outer band (2.7 without it). Each control keeps its
own shadows under the ring: the focus sets one name, `--glass-ring`, and
each focusable control's shadow in Glass names it first, a no-op until
focused; the few focusable controls whose shadow was Rack's or
`style.css`'s (a failed ear, a lifted key, the old board's selected tab
and lit badge) have it repeated in Glass, ring first, the same paint
otherwise. Where `style.css` draws the ring inside a control (a key
in the mix, a unit's ear), the bands are inside, the near-black at the
edge. A value field's focus stays its orchid border. `test_ui_tokens.py`'s
paint list lets Glass set one name in a rule, `--glass-ring`, declared in
no sheet's `:root`, and every use of it in any sheet paint. Tests: the
bands against the named colours (coral now among them) and each other;
the measured ring on the seven controls (fails on the orchid outline, on
an outer band of mid-grey, and without the raise);
every control the desk draws, in its panel at each tab and on each unit,
in Play, with Mute lit and the rig down, focused: its shadow the bands and
then its own as they were, its outline transparent, no other shadow and no
box changed; each accent outline in `style.css` banded in Glass; a lit
Play key's ring in Glass and in Rack. Each fails on the orchid outline.
A knob's dial, the amp's picker and the old board's controls are not drawn
in those states, and are held by their rules alone. Below 3:1 at some
point, or with points where no band shows, measured over all 50 controls
the desk draws and not fixed: Next, Back and Record held and a pedal's
faded keys (about 1.13); the Visualiser key, faded (no band's own pixel);
a unit's lights (1.07–1.1), round remove keys (1.12–1.16), dials
(1.16–1.17, the ring cut top and bottom by the unit's frame) and ears,
`.desk-handle-left` (1.0, points missing); the rack's "board" tab (2.71,
points missing); `.desk-hit` (2.2, clipped). On screen most of these
bands are visible; they fall short where a frame cuts or covers the ring,
or the control is faded. `a.desk-key.desk-help-link` is static inside
`li.desk-help-item`, so the raise does nothing there and its ring is not
raised. **Not run**
on the rig, not seen at playing distance, and not seen in forced colours.
*(2026-12-22)*
