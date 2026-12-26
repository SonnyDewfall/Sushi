**An amp per channel (#128), part 1: how to host more than one NAM.** *Before:*
one amp per rig, in one Carla, named `NAM` and set over OSC port 22752 as
plugin 0. Nobody knew what a second Carla would do. *Now:* a spike
(`tool/spikes/amp_hosting/`, run in a container on a dummy-driver jackd with
Ubuntu's Carla 2.5.8 and NAM v0.2.5) answers it, and
`docs/adr/0003-amp-per-channel.md` proposes one Carla per amped channel.
- Two Carlas started as the rig starts one today clash and say nothing. The
  second's plugin became `Carla.01/NAM`, and its OSC moved one port up.
- An OSC path is for the engine whose name it starts with, so today's
  `/Carla/0/…` works only because the engine is called `Carla`.
- With its own engine name, plugin name and OSC port, each Carla is
  addressed on its own. Restarting one, as a model change does, left the
  other playing with no silent block.
- One Carla holding both NAMs silenced both for about 0.3 s on a restart.
  Carla 2.5.8 can't change a model without one, since its OSC
  `set_custom_data` is a TODO.

The ADR keeps today's rig-level `amp:` as one NAM shared by every channel on
the guitar role, so no committed rig changes. It also says what each answer
to Sonny's two open questions (the tuner's input, and a vocal mic when both
iD14 inputs are instruments) would change. The CPU of two NAMs, the
dry-to-amped offset and a model change's gap are Sonny's to measure on the
rig. Proposed. *(2026-12-24)*
