"""Recording groups' tracks on the page (#400, #416's review M1).

A group's track is the compiler's, as the tuner's is: its return, then a
unity send into the master's return. The agent leaves it out of GET /live
(test_recording_groups.py), and rig.js's `rackModel` gives a reading that
still has one no strip either, since the desk's mixer draws a strip for each
track with a send (app.js), and POST /live/level refuses a group's fader.
rig.js imported into a bare page in Chromium; nothing here is a real Sushi.
"""

from __future__ import annotations

import pytest

pytest.importorskip("aiohttp")

from test_ui import blank, browser, rigjs  # noqa: E402,F401


def test_a_group_track_gives_no_strip_and_a_channel_named_like_one_does(blank):
    out = rigjs(blank, """
      const live = {tracks: {in1_dry: ['in1_dry_send'], group_a: ['group_a_return', 'group_a_send'],
                             group_b: ['echo', 'group_b_send'], master: ['master_return', 'master_limiter']},
                    processors: {}, parameter_info: {}};
      const model = R.rackModel(live, null, null);
      return {tracks: model.tracks.map((t) => t.name),
              strips: model.tracks.filter((t) => t.send).map((t) => t.name),
              group: R.isGroupTrack('group_a', ['group_a_return', 'group_a_send']),
              reordered: R.isGroupTrack('group_a', ['group_a_send', 'group_a_return']),
              other: R.isGroupTrack('in1_dry', ['in1_dry_return', 'in1_dry_send'])};""")
    assert out["tracks"] == ["in1_dry", "group_b", "master"]
    # The mixer's strips are the tracks with a send (app.js): group_a has none.
    assert out["strips"] == ["in1_dry", "group_b"], "a plugin of its own makes group_b a channel"
    assert out["group"] is True and out["reordered"] is False and out["other"] is False
