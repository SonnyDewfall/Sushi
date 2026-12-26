**A reorder in Set up is no longer refused over knobs it keeps.** *Before:*
the amps check compared each channel's amp, plugin and knobs in the file's
order. Reordering channels changed that order, so a reorder made while knobs
were saved elsewhere was refused, 409 `stale`, though it kept every knob.
*Now:* channel amps are compared by channel name. A reorder keeps them all
and goes through with the knobs saved since. A rename or a removal drops a
channel's amp and is still refused when its knobs changed since the read.
*(2026-12-26)*
