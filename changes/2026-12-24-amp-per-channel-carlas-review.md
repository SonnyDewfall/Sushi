**An amp per channel (#128), part 3: the review's fixes.** *Before:* `sushi-rig
top` and the page's LOAD and XRUNS tiles showed only Sushi on a rig of channel
amps, because they knew the shared amp's nodes alone. The check after the start
looked at the graph once, and a real Carla answers OSC tens of milliseconds
before its ports appear, so it could say an amp's ports were missing when they
were not. *Now:* each channel amp is a row of its own, `NAM-<channel>` and
`Carla-<channel>`, in `top` and in the tiles. The check looks again for up to
five seconds until each amp's ports are there. New tests pin that each channel
amp's knobs go to its own OSC port and engine, and that a rig taken down while a
channel is being linked dry records nothing. *(2026-12-24)*
