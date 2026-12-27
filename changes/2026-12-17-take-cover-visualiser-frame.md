**A take's cover is a frame of the visualiser (#228).** *Before:* a take was
its stems, its config, its rig file and take.yaml, and nothing to look at.
*Now:* when a page sees a take stop (a GET /record answer that says the take
it saw running is running no longer, `R.takeEnded`), it asks its visualiser
for a frame and sends it, 512 px square as a PNG, to `POST
/record/cover?take=NAME`. The agent writes it as `cover.png` in the folder of
the take it last stopped, worked out from the takes folder and that name, never
from the request (the `take` sent is only compared with it); checked as a PNG,
at most 2 MiB and 1024 px a side, atomically, in a thread, after the take is
finished, and once: the first written stays, so of several pages the first
wins and the others are `409 cover_exists`. A take that starts ends the last
one's turn, and the agent asks again under the record lock, by the stop and
not the name, so a take started (or started and stopped) under the same name
while a cover was arriving never gets it. A page asks once a take, by its
name and when it began, so a retake under the same name on a page left open
is asked too, and a cover's address carries which cover it is (`?v=`, the
file's inode and time), so the page then shows the new one. A GET /record
answer that says the recorder did not answer (`no_recorder`,
`recorder_timeout`) is not taken for a stop: a missed poll mid-take once
sent the cover early, was refused, and left the take's real stop unasked. Sonny chose the visualiser's frame over a picture drawn from
the take's spectrum. **Which frame:** the visualiser is a screensaver that any
touch puts away, and Stop on the laptop is pressed after the touch that put it
away, so a page asked only for "a frame if it is drawing now" would give none
in the usual case. So the visualiser keeps the frame it showed as it went (a
close, or its tab hidden), and gives that for a take that was running when it
went; drawing at the stop, it gives the frame it draws. Only a frame drawn
hearing the input counts: a take a restart, a switch or an amp change
finished is seen to stop only once the rig is back, and the showing for the
rig being brought up draws on silence, so it gives none; one listening as
the restart began keeps the frame it drew then. Drawing one afresh
offscreen for a visualiser not shown during the take was rejected: it would
load butterchurn and a WebGL context and open the input at the end of a take,
for a picture of nothing heard. Not shown during the take, switched off, or
no page open: no cover, and nothing fails. butterchurn's canvas is WebGL
without `preserveDrawingBuffer`, so a frame is read by rendering one and
copying it in the same task (`snapshot`); read at any other moment it is
blank, which a test shows. **Shown:** the Record plate's well takes the last
take's cover as its ground under a shade (GET /record's `last_take`), so
nothing in it moves (a box of its own beside the clock left a ten-minute
take's clock no room); the cover and its shade are the skin's paint, the
ground's in Rack (`--cover-shade`, `skins/rack.css`) and the lens's, deeper,
in Glass (`--lens-cover`), and how it fills the well is `style.css`'s
(Glass's shorthand repeats it, and a test holds the two the same). Over a
cover the well's words are the skin's light text, `--text` in Rack and
`--lens-text` in Glass, where they were `--muted`: the state line, the clock
and the foot in its plain tone. The foot's warning keeps `--accent-soft`,
and its refusal (little space left) is `--refused-light`, as `--refused` is
3.5:1 there. In Glass the lens's glow round the words gives way, over a
cover, to a dark shadow (`--shadow-deep`), as the glow lightened the picture
round each letter. Before (the reviews of the merge): over a white cover
`--muted` was 2.84:1 in Rack and 2.77:1 in Glass, and with Glass's glow drawn
the clock was 3.77:1, the state line 4.07:1 and the foot's warning 3.68:1.
Measured as drawn, at 2x in Chromium, with each line's words made
transparent and their shadow kept, every pixel of its box against the
line's colour, over an all-white cover and a busy one with white flares: at
the worst Rack is 6.05:1 (the foot's warning 5.07:1, its refusal 5.12:1) and
Glass 6.3:1 (the warning 4.95:1, the refusal 5.0:1), with no pixel under
4.5:1. A test in each skin posts a white cover and holds every line, the
foot in each tone, 4.5:1 or more over it, and no shadow round them lighter
than the ground. It fails without the text fix, without the foot's, with
the shade at .1, with Glass's cover rule taken out, or with Glass's glow
over a cover. Takes shows the chosen take's (GET /takes's
`cover`). `take check` and `take repair` read only what take.yaml names, so
they needed no change to accept the file; a test holds that. Tests: the PNG
check, one write of many at once, the folder and the take the agent chooses,
the caps and how far a body is read, the write off the loop, a take started
or started and stopped while a cover arrived, the frame not blank, the frame
kept and when it is given (as it closes, and as its tab is hidden), the
page's own Stop, two pages, a retake under the same name on a page left
open, a poll the recorder missed mid-take, a take a restart finished (not
shown during it, and shown and listening), Takes read again once the cover is written, the visualiser off, and
the plate held in place; each shown failing with its change taken out, but
the take check one, which passes either way. **Not run** on the rig, a real
GPU or a phone: Chromium with SwiftShader passed off as a GPU, a chord for the
guitar, and the stand-in rig's recorder; nobody has looked at a cover to say
it is a good one. *(2026-12-17)*
