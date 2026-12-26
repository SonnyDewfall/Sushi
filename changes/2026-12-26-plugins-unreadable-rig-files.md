**`sushi-rig plugins` names a rig file it cannot read, as it names one that
does not compile.** Two kinds of rig file still crashed the rig loop with a
traceback: one that is not YAML, and one that is not UTF-8. In the
`--config-dir` loop, malformed JSON, bytes that are not UTF-8, and JSON
whose top level is not an object each did the same.

Each is now counted as unread, as a rig that does not compile is: it is
named on stderr, with why.

- A rig file gets `<rig> cannot be read, so what it needs cannot be said:`
  and then the error.
- A config gets either `<config> cannot be read, ...` and the error, or
  `<config> is not a config, ...` and what its top level is.

`check` and `add` carry on with the rest and exit 1. `assemble` changes
nothing and exits 1.

The `plugins add` advice in a start's refusal (`_add_requires`) already
took a rig that cannot be read as "cannot be said", and gave a plain
`plugins add`. A rig file that is not YAML still raised out of it, so the
refusal of any rig in that checkout was a traceback. It is caught too now.

New tests in test_plugins.py: a rig file of each kind beside a good rig, a
`--config-dir` file of each kind beside a good config, and the refusal
over a checkout holding a rig file that is not YAML. Each fails on the code
before this change. *(2026-12-26)*
