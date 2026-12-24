**An amp per channel (#128), part 4: the rig-level amp's knobs are checked
when the rig is compiled.** *Before:* a shared amp with a knob past its range
or a name NAM does not have compiled. Only the tests' own check of each
committed rig said so, and `up` sent the knob clamped. *Now:* the compiler
refuses it, with the same words as for a channel's own amp (#417's review,
M4). Every committed and frozen rig's amp passed when this came in. A rig amp
naming no model still compiles, and starts no amp. The five cases in
`test_rig_fixtures.py` that pinned the tests' own wording now pin the
compiler's. *(2026-12-24)*
