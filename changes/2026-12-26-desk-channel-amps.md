**The desk shows each channel's own amp, and adds or removes one
(ADR-0003, step 4).** *Before:* on a rig with an amp per channel, the desk
showed no amp at all. A channel's own amp could be read, turned and given
another model only through the agent's routes. A strip did not say whether
its channel had an amp. A channel's panel could not add or remove one.
*Now:* each channel with its own amp has an amp unit at the head of its
own chain, with its own Input and Output dials and panel. It reads
`GET /channels/<name>/amp` and writes through that channel's own routes.
A model change says that only that channel's amp restarts and that the
other channels keep playing, before it is made and after. Each strip
carries a small tag: **Amp** where its channel plays through an amp (its
own or the shared one), **Dry** where it has none; a rig with no amp shows
neither. A channel's panel says what the rig's file gives that channel, in
the rig's own form, with **Add amp** or **Remove amp**. The change is
written through the set-up screen's save (`POST /rigs/{rig}/layout`), and
Undo takes it back. Reload then plays it, a restart. Behind a shared amp,
Remove writes `amp: none`. A channel on another input is not offered the
shared amp, and the key says why. With an amp per channel, Add needs a
model chosen first, and its title says that the CPU is not measured yet.
No CPU figure is shown anywhere, since none has been measured. The test
agent (`ui_fake.Served(channel_amps=...)`) now serves a rig of channel
amps through the agent's real routes. Browser tests show the units, the
levels going to that channel's own Carla, a model change, the tags, and
Add and Remove in both forms. Not shown: any of it on the rig. A channel
amp's faults are not yet marked on its tab. *(2026-12-26)*
