**A port with two picks on the set-up screen gets its height, and a focus
ring in a set-up list is drawn whole.** On This machine's devices, a port
with its kind and "Stereo with the next…" needs about 62 px, and was drawn
44 px high. Its list is a flex column, which shrinks its rows to fit, and a
row with a min-height of its own has no floor from its content. The second
pick and the name under the label ran over the next row, and a click at
the pick's centre landed on that row. A list's rows, and a channel's
settings, now keep their own height, and the list scrolls. A focus ring on
a full-width row, or on a pick at a list's edge, was cut off by the list's
scroll box. The lists now have 4 px of padding inside, taken back by a
margin, so nothing in them moves, and a scroll padding, so a row focus
scrolls to the edge keeps its ring. A new browser test checks, on both
screens with a channel open and on each device's ports, at 1280×800 and
390×844, that every control is what a click at its centre lands on, that
no row runs into the next, and that every ring in a list is whole.
*(2026-12-27)*
