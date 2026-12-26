**The switch after the three desk gaps (#319).** With master merged in,
the rig box's row, the amp on its own and Add refused where its place has
gone are on the desk the switch made the page. *The merge's own fixes.*
#319 drew the amp alone's levels only under `screen === "desk"`, a name
the switch had taken out of `renderOnce` with the old screens, so it read
`window.screen` and the levels were never drawn (four of
`test_ui_desk_gaps.py`'s amp tests, five ids, failed); the desk being the page, the
condition is gone. `#new-rig` set `deskLib.newOpen`, which #319 replaced
with `deskLib.rigOpen`: it now opens New rig's part under the Rigs tab's
row in Edit, and in Play leaves it shut. Five of the switch's desk tests
typed Save as's name or pressed a save's Revert without opening its part
(`test_ui_desk_ported.py`'s `save_as`, and one each in
`test_ui_desk_ported_page.py`, `test_ui_desk_ported_tabs.py`,
`test_ui_desk_ported_undo.py` and `test_ui_desk_library.py`, the last the
review of #318's new rig after a kept revert question); each now presses
Save as… or Revert… first, as #319 did for its own five, and nothing they
assert changed. *The table.* In `tests/REPLACED-TESTS.md` AMPALONE's two
ids and the drawer's place taken away
(`test_another_device_adding_and_removing_moves_nothing_in_the_open_drawer`)
are ported, each citing the `test_ui_desk_gaps.py` test that holds what
was missing. RIGBOX's two laptop ids cite it too but stay ported (part):
the old box was in the window's top third, and the desk's row of three
ends 403 px down at 1440x900 and at 1280x800, under the panel's head. The
rig box's two phone ids, and the drawer's focus test for its "no longer on
board", also name the gaps tests now; their classes are as they were. The
table is 176 replaced, 180 ported, 96 ported (part), 18 dropped by design,
42 dropped by the owner and 4 for #314: 516 ids. The four ported tests
whose docstrings said the desk lacked these now name the gaps tests.
*Unreachable code.* A reachability pass from the page's scripts over
rig.js finds the same 29 top-level declarations listed above, none of
them #319's, and #319 calls none of them. *Left as it is.* A revert
question kept for the Rigs tab arms its save's Revert, which is in the
Revert… part; `#new-rig` followed while it is kept opens New rig's part
instead, so the armed key is drawn shut away. **Not run** on the rig, a phone or Carla.
*(2026-12-07)*
