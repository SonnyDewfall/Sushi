**A ValueError from the rig compiler is no longer reported as a rig that
cannot be read.** The `sushi-rig plugins` rig loop caught ValueError so
that a rig file which is not UTF-8 is named "cannot be read". That catch
was around the compile as well. A ValueError raised by a bug inside the
compiler was reported as that rig being unreadable, and the command
carried on.

Only the read and parse step is caught now: the file read, the UTF-8
decode, and the YAML load, the same calls `rigfile.load_rig` makes. A file
that fails any of them is named "cannot be read", as before. A ValueError
from the compile is raised, a traceback, as the bug it is.

The new test in test_plugins.py makes the compile raise a ValueError. It
holds that the command raises it and that "cannot be read" is not said; it
fails on master's code. The tests for a rig file that is not YAML or not
UTF-8 pass as before.

A rig file is now read twice, once for this check and once to compile it.
*(2026-12-26)*
