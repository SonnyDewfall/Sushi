**`sushi-rig plugins` names a rig it cannot read, and carries on with the
rest.** Before, the command stopped at the first rig whose needs it could
not read. A rig that did not compile ended it at that rig with its
problems. A rig whose amp names a plugin this tool has no URI for ended it
with a traceback.

Now each such rig is named on stderr, with why:

- one that does not compile is reported as before, `<rig> does not
  compile, so what it needs cannot be said:` and then its problems;
- one whose plugins cannot be required gets `<rig>: what it needs cannot be
  said:` and the reason.

The other rigs are still read, and `check`, `add` or `assemble` runs for
them. A last line lists the rigs that were not counted, and the command
exits 1, so nothing takes the run as the whole answer. `verify --all`
already treated a rig it cannot check this way. The `--config-dir` configs
are read the same way.

Two new tests in test_plugins.py cover it, and both fail on master's code.

- The first runs the command over a checkout holding three rigs: one good,
  one that does not compile, and one whose compiled amp names an unknown
  plugin. The compiler refuses an unknown amp plugin before `plugins` sees
  it, so the test puts that rig's compiled config in place. On master the
  command stopped at the rig that does not compile.
- The second does the same for `--config-dir`, with one good config and
  one naming an unknown amp plugin.

Untested: `assemble` and `add` past an unread rig. They take the same
requirements `check` does, but only `check` was run, and the check itself
was a stand-in. *(2026-12-26)*
