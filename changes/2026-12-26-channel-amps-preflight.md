**The check before a start asks for a channel amp's plugin, as it does the
shared amp's.** `plugins.amp_starts` read only the shared amp (`_amp`). A
rig whose only amps are channel amps (`_amps`) therefore got no warning at
`up`, or at a switch, when plugins/ lacked NAM, and its channel Carlas
started without it.

The rule is now `plugins.amp_plugins`, which follows `amp.prepare`:

- where the compiled config has channel amps, each one with a model starts
  a Carla, as `prepare` starts them in place of the shared amp;
- otherwise, the shared amp starts when it has a model, or `--amp-model`
  starts one when there is no `_amp`;
- `--no-amp` starts none.

Each amp's URI is `PLUGIN_URIS[plugin_of(amp)]`, not a fixed NAM URI. A
plugin this tool has no URI for is left for the compile to refuse, so it
is never a reason to refuse a start here. `amp_starts` is now whether that
set is empty. The `plugins add` advice in a refusal waives any amp plugin's
URI, where it used to waive NAM's by name; with NAM the only amp plugin,
what it says is the same.

`config_uris` counts each channel amp's plugin too. `plugins check`,
`add` and `assemble`, and a refusal's `plugins add` advice, require the amp
of a rig of channel amps alone. An unknown plugin there is refused, naming
the config and the channel. The check before a start keeps every amp out of
the plugins Sushi loads, so a missing NAM is a warning there, as before, and
not a refusal. Since plugin-manifest.txt lists NAM, `plugins check` already
required it for every checkout.

New tests in test_plugins.py: two-amps (two channel amps, no shared amp),
compiled, warns with NAM missing and is not refused, and says nothing with
NAM there. `amp_starts` is checked case by case for channel amps, and
`config_uris` for their plugins. These fail on master's code: the warning
test, the `config_uris` test, and the two `amp_starts` cases where an amp
starts. The NAM-present test and the cases where no amp starts passed on
master too.

The warning names what goes dry. For the shared amp it keeps its words:
"the rig will have NO AMP: the guitar runs dry". For channel amps it names
them, for example "channels in1-amp and in2-amp will have NO AMP: they run
dry", or "channel in1-amp ... it runs dry" for one. The channels and the
URIs both come from `plugins.starting_amps`, which `amp_plugins` reads too,
so the warning cannot name an amp that is not asked for. The warning test
pins the exact words for two channel amps, one channel amp, and the shared
amp.

Untested on the rig: a start of a rig of channel amps with NAM missing.
*(2026-12-26)*
