**After the switch: the docs say the desk, and REPLACED-TESTS.md is
retired.** web-ui.md's present-tense "old page" lines now say the old
screens in the past, its notes on the stage at a phone's width and the
drawer on a phone are about the desk, and its account of the old
addresses is corrected: `#desk` is left as it is, not put back to `/`
(rig.js's `OLD_ADDRESSES`). ui/__init__.py's module docstring, which
described the rack and the stage screen, is rewritten for the desk and
points to web-ui.md for what each part shows. The stage's band, LOAD and
XRUNS in agent.py, setlist.py, amp_live.py and top.py are the desk's Song
and Load plates; words only. One behaviour moves: the guide's "Back to
the rig" (`guide.BACK`) goes to `/` for `desk`, `stage` and `rack`, where
it went to `/#desk`, `/#stage` and `/#rack`, which the desk drew the same
or put back to `/`; `new-rig` still goes to `/#new-rig`, which opens New
rig's form. Tests: test_guide.py's expected hrefs and a new pure test of
all four, and test_ui_desk_tabs.py's two Help tests, each failing with the
old `BACK`. tool/tests/REPLACED-TESTS.md had nothing left to move (its
section 4 empty): its "Feature gaps for the owner" table is moved whole,
every row and column in its own words, into web-ui.md's "Old features
left off the desk" (the owner's 5 Dec decisions, the sizes, the old tests
that held each, and the caveats: RIGBOX still ported (part) for the top
third, the desk without a master strip, BACK stopping at the first song),
and the file is removed. The test files that named it
by path name it alone, in the past tense; web-ui.md says how to read its
last version from git. What only ui/__init__.py's old docstring said and
the desk still does is now in web-ui.md: a stop's `take check` verdict and
the recorder's clock (Record), Save's count of what the agent saw and its
refusal for a v1 run (the Rig plate), and Save as's name rule (Rigs). No
code, CSS, route or test is removed. **Not run**
on the rig. *(2026-12-17)*
