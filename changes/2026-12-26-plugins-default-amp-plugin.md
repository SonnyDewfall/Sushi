**`sushi-rig plugins` reads an amp that names no plugin as the compiler
does.** The compiler plays NAM for an `amp:` with no `plugin:`. But
`plugins.config_uris` refused an `_amp` with no plugin, so a single rig of
that kind stopped `plugins check`, `add` and `assemble` for every rig in
the checkout.

It also emptied the advice a start's refusal gives. `_add_requires` works
out over every rig what `plugins add` requires; it returned nothing, so the
refusal's `plugins add` lost the waivers it needs.

`config_uris` now takes the plugin through `amp.plugin_of`, which is how
the compiler reads it. A missing plugin is NAM, and NAM's URI is required.
An unknown name is refused, and the refusal still names the config. So is
`plugin: null`, which the compiler refuses too; it was reported as a
missing key before.

Two tests in test_plugins.py pinned the old refusal, and they are replaced:

- the one that checked the refusal names its config now does so for an
  unknown plugin;
- the one that checked a missing key is reported as missing now checks that
  NAM is required.

New tests cover a compiled rig whose shared amp names no plugin, and
`_add_requires` over a checkout holding one. Both fail on master's code. So
does the `plugin: null` test. *(2026-12-26)*
