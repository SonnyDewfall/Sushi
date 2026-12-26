**An amp the set-up screen's conversion makes says its plugin.** Made
shared from no amp, a rig got `amp: {model: ...}` and nothing else. The
compiler plays NAM for an amp that names no plugin, so the rig ran, but it
compiled to an `_amp` with no plugin, and `sushi-rig plugins` refused that
config. A single rig written this way stopped `plugins check`, `add` and
`assemble` for every rig in the checkout.

`rigfile.with_amp_form` now writes `plugin: nam` on every amp it makes
where the amp names none:

- the shared amp made from no amp;
- the shared amp kept from a channel amp;
- each channel's copy of a shared amp.

An amp that already names its plugin is left exactly as it was. The default
is one constant, `amp.DEFAULT_PLUGIN`. The compiler reads it through
`amp.plugin_of`, and the shared amp `write_amp` writes also uses it.

One test changed its expected value. In test_agent_amp_form.py, the shared
amp made from no amp is now expected to be `{plugin: nam, model: ...}` in
place of the model alone; this is the new behaviour, compared exactly as
before. That test and three new ones, one for each conversion above, fail
on master's code. A fourth new test checks that an amp which names its
plugin keeps the same mapping, key order included; it passes on master too.

`amp_per_channel` and `shared_amp` still copy an amp as it is written. Only
`with_amp_form` and the tests call them. Every rig in config/rigs/ names
its plugin, and none of them changed. *(2026-12-26)*
