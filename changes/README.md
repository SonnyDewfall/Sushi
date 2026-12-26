# Changes

The change log, a file per change: what was done, what was found on the rig,
and what was decided. Before 2026-12-24 it is [MANIFEST.md](../MANIFEST.md),
which is kept as it stood then and is not written to again.

`sushi-rig changes` prints these newest first (`--since YYYY-MM-DD` for the
recent ones), and `sushi-rig changes --check` says what is wrong with them,
as the tests do (`tool/tests/test_changes.py`).

## Adding one

Each change adds one new file here, and never edits another's:

- **Named** `<YYYY-MM-DD>-<slug>.md`: the day it is written (UTC), and a
  slug of a few lower-case words and digits joined by hyphens, used by no
  other file here, whatever its date.
- **Written** as MANIFEST.md's entries were: a bold title, then prose, and
  last the date, `*(YYYY-MM-DD)*`, the same as the file's name. Say what is
  untested, and what is open for Sonny, as before.

A pull request that changes several things can add several files; one that
is a follow-up to its own change edits its own file before it merges.

## A branch begun before the cut-over

A branch with an entry at the end of MANIFEST.md moves it here when it next
merges master: the merge leaves MANIFEST.md with the entry in it, or in
conflict; take master's MANIFEST.md, and put the entry in a file here, named
with the date it already ends with. `tool/tests/test_changes.py` fails until
MANIFEST.md is master's again.
