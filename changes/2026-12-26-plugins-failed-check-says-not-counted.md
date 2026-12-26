**A failed `plugins check` or `add` past an unread rig still ends by
naming what was not counted.** When the check or add itself failed (a URI
missing, say), the command exited with its own words, and the closing
"not counted, so the above is for the rest" line never came. The
missing-URI list could then be read as all that is missing, when an unread
rig's needs were never in it.

With a rig unread, the failure's words are printed and then that line,
last, and the command exits 1, as it did. With every rig read, a failure
exits with its own words alone, as it always has.

New tests in test_plugins.py: a failing `check` and a failing `add`, each
past a rig that does not compile, end with the line; both fail on the code
before this change. A failing `check` with every rig read exits with its
own words only. *(2026-12-26)*
