"""The stage's controls for a phone (#182): the lock held every volume, each
volume had −0.5 dB and +0.5 dB buttons, and the rig was chosen from a
dropdown.

The stage is gone (step 14), and its browser tests went with the step
buttons, which the owner left off the desk (STEPS, 5 Dec 2026). The step
buttons' and the dropdown's decisions (`volumeNudged`, `rigSelect`,
`rigSelected`) went with the old page too. What is left is the lock's
refusals for the stage (`lockRefusal`), tested pure in a bare page.
"""

from __future__ import annotations

import pytest

pytest.importorskip("aiohttp")

from test_ui import blank, browser, rigjs, served  # noqa: E402,F401


# --------------------------------------------------------------------------- #
# The decisions, pure (rig.js)
# --------------------------------------------------------------------------- #

def test_the_lock_holds_the_stages_volumes_and_its_switch_and_nothing_else_new(blank):
    out = rigjs(blank, """
      return {vol: R.lockRefusal(true, 'stage_volume'), sw: R.lockRefusal(true, 'stage_switch'),
        open: [R.lockRefusal(false, 'stage_volume'), R.lockRefusal(false, 'stage_switch')],
        knob: R.lockRefusal(true, 'parameter'), bypass: R.lockRefusal(true, 'bypass'), record: R.lockRefusal(true, 'record')};""")
    assert out["vol"].startswith("Locked: the stage's volumes do not move while locked")
    assert out["sw"] == "Locked: switching rigs is off while locked. Unlock to switch."
    assert out["open"] == [None, None]
    assert out["knob"] is None and out["bypass"] is None and out["record"] is None
