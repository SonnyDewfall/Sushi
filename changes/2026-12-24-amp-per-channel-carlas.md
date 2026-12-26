**An amp per channel (#128), part 3: a Carla for each channel's amp.**
*Before:* a rig with channel amps compiled but was refused at the start, as
nothing ran them. *Now:* each channel amp is a Carla of its own in the rig's
process group, child `amp-<channel>`, wired in front of its own channel alone.
- `amp.prepare` writes `amp-<channel>.carxp` for each, its plugin named
  `NAM-<channel>`, and one amp patchbay: whatever fed the channel's Sushi
  inputs now feeds its NAM, and every other link is left as it was, so the
  socket also feeds a dry channel and the tuner directly. A channel whose
  model is missing plays dry, said; the other amps start.
- Each Carla is given its engine name and OSC port in its environment
  (`CARLA_CLIENT_NAME`, `CARLA_OSC_TCP_PORT`, `CARLA_OSC_UDP_PORT`), its
  knobs are sent to its own port and path after the start, and `amp_group`
  checks that it has its ports by their exact names and holds its OSC port
  over UDP and TCP. Carla says nothing when either is taken, so each
  mismatch is a warning naming what was found.
- When a channel amp's Carla exits, the agent links that channel dry, the
  others playing on, and /health says so by channel (`amp_dry_channels`).
- `--amp-model` sets the shared amp, so it is refused for a rig with channel
  amps.
- A channel amp whose role the run's machine file gives other than one port
  plays dry, said; otherwise only that port feeds its NAM.
- A take of a rig with channel amps keeps them in its config as compiled.
Run with real Carlas and NAM on a dummy jackd (`test_amp_channels_e2e.py`,
for CI's image once #411 is in it): two came up as asked, one killed left
the other, and a Carla given another's name and port, which came up as
`Carla-<channel>.01/...` on the next port, was caught by the checks. Not run
on PipeWire or the rig. Changing a channel's model live, `/channels/<name>/amp`
and save are part 4. *(2026-12-24)*
