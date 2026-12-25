**An amp per channel (#128), part 2: the rig file and the compiler.** *Before:*
a rig had one amp or none, the rig's `amp:`, in front of every channel on the
guitar's input, and a channel could not refuse it. *Now:* ADR-0003 is
accepted, with Sonny's answers recorded, and the rig file takes both forms.
- A channel may carry its own `amp:`, compiled to `_amps`: its name, model,
  every knob, and the Carla engine name, plugin name and OSC port it will be
  started with (`Carla-<channel>`, `NAM-<channel>`, 22760 + 10 for each).
  A rig with both forms is refused, as is an amped channel's name too long
  for JACK.
- `amp: none` on a channel means no amp on it, in either form. Behind the
  shared amp it takes the socket dry while the rest stay behind the NAM
  (`_amp_dry`, which the amp patchbay reads).
- `rigfile.amp_per_channel` and `rigfile.shared_amp` convert between the
  forms, copying the knob values across. Each says what it did, and is
  refused where the other form can't say what the rig does.
- The shared amp may sit on another input: the rig-level `amp:` takes an
  `input:` role, the guitar's when left out. A save keeps it. Two inputs
  never share one amp (Sonny's decision): a conversion that would need it
  is refused.
- The tuner stays on iD14 input 1 (the guitar's role), the rule as it was.
- A start with channel amps is refused by name until part 3 starts them.
- Every committed rig compiles as before: `emit`, `patchbay generate` and
  `amp.prepare`, run for every rig under config/rigs/ and the frozen rigs
  against every machine file, gave the same files before and after, byte
  for byte. The two new fixture rigs are under `tool/tests/fixtures/amps/`.
Nothing here starts a second Carla yet. *(2026-12-24)*
