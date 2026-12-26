**A ValueError from the rig compiler is no longer reported as a rig that
cannot be read.** The `sushi-rig plugins` rig loop caught ValueError so
that a rig file which is not UTF-8 is named "cannot be read". That catch
was around the compile as well. A ValueError raised by a bug inside the
compiler was reported as that rig being unreadable, and the command
carried on.

Only the read and parse step is caught now: the file read, the UTF-8
decode, and the YAML load, the same calls `rigfile.load_rig` makes. Any
read or parse error counts the rig as unread and names it "cannot be
read", as before. That includes the plain ValueErrors PyYAML raises for
YAML it cannot construct, such as a date of 2026-02-30 or 2026-13-01, or
`!!int abc`. A ValueError from the compile is raised, a traceback, as the
bug it is.

The new test in test_plugins.py makes the compile raise a ValueError. It
holds that the command raises it and that "cannot be read" is not said; it
fails on master's code. The tests for a rig file that is not YAML or not
UTF-8 pass as before. A third case, a rig file whose `meta` holds the date
2026-02-30, is named "cannot be read". It failed with a traceback on this
change's first version, whose catch left out PyYAML's ValueErrors.

A rig file is now read twice, once for this check and once to compile it.
*(2026-12-26)*
