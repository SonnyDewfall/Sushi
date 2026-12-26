**A test holds `plugins add` to carrying on past a rig it cannot read.**
`add` only adds, so it acts on the rigs it could read, names the rest and
exits 1, as `check` does; `assemble` changes nothing. No test ran `add`
past an unread rig, so a change that made `add` stop as `assemble` does
went unnoticed.

The new test in test_plugins.py runs `sushi-rig plugins add` over a
checkout of one good rig and one that does not compile, with the add
itself faked as the `check` test fakes the check. It holds that:

- the command exits 1;
- the add is given the good rig's plugins;
- the bad rig is named;
- the last line of stderr lists it as not counted.

That mutant fails it. No code changed. *(2026-12-26)*
