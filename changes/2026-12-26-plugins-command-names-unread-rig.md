**`sushi-rig plugins` names a rig it cannot read; `check` and `add` carry
on with the rest, and `assemble` changes nothing.** Before, the command stopped at the first rig whose needs it could
not read. A rig that did not compile ended it at that rig with its
problems. A rig whose amp names a plugin this tool has no URI for ended it
with a traceback.

Now each such rig is named on stderr, with why:

- one that does not compile is reported as before, `<rig> does not
  compile, so what it needs cannot be said:` and then its problems;
- one whose plugins cannot be required gets `<rig>: what it needs cannot be
  said:` and the reason.

The other rigs are still read. What happens next depends on the command:

- `check` and `add` run for the rigs that were read. A last line lists the
  rigs that were not counted, and the command exits 1, so nothing takes
  the run as the whole answer. `verify --all` already treated a rig it
  cannot check this way. `add` only adds, so carrying on is safe.
- `assemble`, with or without `--replace`, changes nothing in plugins/ and
  exits 1. Its last line says so: `<plugins/> was left as it is: assemble
  rebuilds it from what every rig needs, and what <rigs> need could not be
  read`. A rebuild that left out an unread rig's needs could remove
  plugins that rig needs.

The `--config-dir` configs are read the same way.

Three new tests in test_plugins.py cover it, and each fails on master's
code.

- The first runs the command over a checkout holding three rigs: one good,
  one that does not compile, and one whose compiled amp names an unknown
  plugin. The compiler refuses an unknown amp plugin before `plugins` sees
  it, so the test puts that rig's compiled config in place. On master the
  command stopped at the rig that does not compile.
- The second does the same for `--config-dir`, with one good config and
  one naming an unknown amp plugin.
- The third runs the real `assemble`, and `assemble --replace`, over a
  checkout holding one rig that does not compile. Without `--replace`
  there is no plugins/ and none is made. With it, an old plugins/ (a
  bundle and a link) is kept byte for byte. Both cases also fail on this
  change's first version, which carried on: that version built plugins/,
  or replaced it.

Untested: `add` past an unread rig. It takes the same requirements as
`check`, but only `check` was run through the command, and with the check
itself a stand-in. *(2026-12-26)*
