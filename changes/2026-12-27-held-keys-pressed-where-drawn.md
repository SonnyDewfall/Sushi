**A held key a redraw can replace is pressed where it is drawn, not by a
forced click.** `test_ui_setup.py`'s
`test_play_holds_save_and_says_why` failed 2 runs in 30 for a reviewer
with "Locator.click: Element is not visible" on Save's forced click. The
set-up screen is rebuilt (`setupDraw`, `replaceChildren`) whenever what it
shows changes, and one more redraw came about 34 ms after the check was
answered: the forced click could reach the new Save before Chromium had laid
it out, and Playwright does not try a forced click again. The test is kept
as a press of the pointer, since what it holds is a key the user presses
on the screen, not only Save's handler: the new `press` (test_ui.py) finds the
key and reads its place in one step in the page (an event sent to it by
`dispatch_event`, which finds and sends in one step, where
`locator.evaluate` takes two and a key rebuilt often enough is gone by the
second), checks that what is drawn at the key's middle is the key, and
presses the mouse there, so a key drawn again in its place takes the
press, as it would take a finger's, and a test that then finds nothing
happened knows the key it names was pressed. Every other forced click in
the desk's browser tests was looked at for the same exposure: those on a key
a region's redraw replaces (`patch`, `deskLibPatch`, `setupDraw`) press now:
live mode's switch on the set-up screen, a unit's held keys in the rack,
and a song's Go, Down and Remove in the setlist. Those on a key built once
and changed in place (Undo, a strip's fader, Add, Create, the amp offer and
the channel's keys) keep their forced click. A test of `press` presses a key
rebuilt in its place every 2 ms 20 times, and each press lands. The
rebuilds stop from the pointer going down to its click, since a rebuild
between the two sent the click to the box around the key, 4 runs in 60
for a reviewer; between finding the key and pressing it they go on. With
`click(force=True)` it fails 3 runs of 3 with the reviewer's error. Under
load here the original test did not fail in 30 runs. *(2026-12-27)*
