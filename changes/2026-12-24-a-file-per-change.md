**The change log is a file per change.** Every change appended to the end of
MANIFEST.md, so every merge conflicted with every open pull request there.
From today each change adds its own file under `changes/`, named
`<YYYY-MM-DD>-<slug>.md` and written as MANIFEST.md's entries were, so two
pull requests never touch the same file. MANIFEST.md is frozen as the record
up to now, with a note at its top: it is history, read oldest first, and a
generated file would be one every change rewrites, which is the conflict
again. `sushi-rig changes` prints the new entries newest first (`--since` for
the recent ones) and `--check` says what is wrong with them.
`tool/tests/test_changes.py` holds each file's name, date and shape, every
slug unique, and MANIFEST.md to its frozen text; changes/README.md says how
a branch with an entry in MANIFEST.md moves it here. *(2026-12-24)*
