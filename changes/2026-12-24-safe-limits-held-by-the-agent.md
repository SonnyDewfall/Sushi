**Safe limits on dangerous controls, held by the agent (#178).** The page
held each control to its profile, but nothing else did: a preset, a rig
file, `POST /live/parameter(s)`, an Undo or a switch's step could set any
parameter to its full range, and GxEchoCat's Output reaches +78 dB at 4. A
profile's parameter can now carry `limit: {value: {min, max}, provenance:
draft}`, in the parameter's own units. The validator checks that both ends
are numbers inside the range, min below max, that the range is restated
under `facts`, that the port is not a toggle or an enumeration, and that
every control driving the parameter stays inside it (`outside-limit`). A
default outside the limit is a warning. The plugin-profile skill says how to
choose one.

How each path holds it (`limits.py`):

- A set asked for now is refused (400), as an out-of-range value is:
  `_apply_parameter` and `_apply_parameters`, and so the routes, a batch,
  an Undo and a switch's step. The value is read over Sushi's own range for
  the parameter, which the one-parameter read now returns at no extra cost.
- What was stored is played at the limit and said. A rig file's value or
  its pedal's range past a limit is held to it when it is compiled (`up`, a
  restart, a switch, `check`), and kept in `_meta` as a warning that `up`
  and a live switch say. A preset recalled past a limit sets the limit and
  answers `limited`. Refusing would leave a rig that will not come up, or a
  preset that will not load, on stage, for a value that is only too loud;
  holding it means the log and Undo record what was really set. A pedal's
  range is held too, since Sushi moves a mapped parameter with no agent in
  the path.
- The page caps the knob: a drag, a step, a scroll or a typed value stops
  at the limit, a hidden parameter shown by a card's All too.

Which plugin a processor is comes only from Sushi's session, and reading it
saves the whole session. So it is read once and kept by processor name and
Sushi's id. It is read again after an add, a remove, a live switch or its
structural steps, a start or a restart. A set of a parameter that no
profile limits (a send, a strip, the master) never looks. The profiles are
looked at every 2 s at most, and only the files that say `limit` are parsed,
first as the agent starts.

Limited, with the bench host (`tool/spikes/plugin_research/host.c`, a
-18 dBFS sine and the bench's guitar phrase):

- **GxEchoCat Output, 0 to 1.5.** Sine, by Output: 1 gives -22.9 dBFS, 1.5
  gives -9.5, 2 gives +3.6 and 4 gives +55.8 (+78.7 over 1). On the
  phrase, Level's top (1.17) is unity, 1.5 is +8.8 dB over the guitar and 4
  is +74.
- **GxEchoCat Input, 0 to 0.5.** Input 0.25 (default), 0.5 and 1 give +0,
  +5.6 and +11.2 dB on the sine. With Output at 1.5, Input 1 peaks at +8.3
  dBFS on the phrase and Input 0.5 at +2.7, which the master's limiter
  holds.
- **Calf Envelope Filter Input Gain and Output Gain, 1/64 to 4.** At 64 each
  is +36 dB over 1 (measured: +36.1 on the sine, Output +30 dB over its
  default of 2 on the phrase). 4 is +12 dB, and Level drives Output to 0.55.
- **Calf Multi Chorus Input Gain and Output Gain, 1/64 to 4.** At 64, +36.1
  dB over 1 on the sine, measured; 4 is +12.
- **String Machine Chorus Wet gain and Dry gain, -60 to +6 dB.** The ports
  reach +20 dB; read from the facts, not measured, as the plugin is not
  installed here. The committed rigs set Wet gain at 0 dB or lower.

Left alone: anything whose top is near unity or a few dB over it, as GxTS9
Level (+4 dB), zita LEVEL (+4 dB), Multi Chorus Amount and Dry (+12 dB at 4,
the same as the limits above), Big Muff Volume (-2 dBFS peak on the phrase)
and GxTape Gain. GxShimmizita's Dry/Wet is +17 dB over the guitar at 1, but
only +5.5 dB over its default of 0.5; its Mix knob stops at 0.15. GxEchoCat
Sustain at 1 holds a note at about -17 dBFS without running away.
swh-revdelay Feedback at 1 never dies but does not grow. GlitchShifter's
Trim was not measured, as the plugin is not installed here. No committed rig
or preset sets a value past the new limits.

Tests: the validator's rules; the arithmetic; the compiler holding a rig's
values and a pedal's range, and saying so; the agent refusing on each path,
holding a preset, and looking a plugin up once per change of the
processors; the read's ids and ranges; and the page's caps in Chromium.
Each fails with its piece taken out (by mutation). **Not run** against a
real Sushi: that Sushi's `min_domain_value` and `max_domain_value` are the
port's range, as the page already assumes, and that SaveSession answers
(the session read is the one the presets and the page already make).
*(2026-12-24)*
