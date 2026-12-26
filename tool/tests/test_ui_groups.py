"""Recording groups' tracks on the page (#400, #416's reviews).

A group's track is the compiler's, as the tuner's is: its return, then a
unity send into the master's return. The agent leaves it out of GET /live
(test_recording_groups.py), and rig.js's `rackModel` gives a reading that
still has one no strip either, since the desk's mixer draws a strip for each
track with a send (app.js), and POST /live/level refuses a group's fader. A
group's track is told by Sushi's uids in GET /live/plugins, not by its names
alone: a channel a rig without that group called `group_a`, with a plugin
called `group_a_return`, keeps its strip. rig.js imported into a bare page
in Chromium; nothing here is a real Sushi.
"""

from __future__ import annotations

import pytest

pytest.importorskip("aiohttp")

from test_ui import blank, browser, rigjs  # noqa: E402,F401


def test_a_group_track_gives_no_strip_and_a_channel_named_like_one_does(blank):
    out = rigjs(blank, """
      const live = {tracks: {in1_dry: ['in1_dry_send'], group_a: ['group_a_return', 'group_a_send'],
                             group_b: ['group_b_return', 'group_b_send'], group_c: ['echo', 'group_c_send'],
                             master: ['master_return', 'master_limiter']},
                    processors: {}, parameter_info: {}};
      const plugins = {in1_dry_send: {uid: R.SEND_UID, role: 'send'},
                       group_a_return: {uid: R.RETURN_UID, role: 'return'}, group_a_send: {uid: R.SEND_UID, role: 'send'},
                       // The reviewer's channel: an LV2 plugin called group_b_return.
                       group_b_return: {uid: null, uri: 'http://drobilla.net/plugins/mda/Limiter', role: null},
                       group_b_send: {uid: R.SEND_UID, role: 'send'},
                       echo: {uid: null, role: null}, group_c_send: {uid: R.SEND_UID, role: 'send'},
                       master_return: {uid: R.RETURN_UID, role: 'return'}, master_limiter: {role: 'limiter'}};
      const model = R.rackModel(live, plugins, null);
      const bare = R.rackModel(live, null, null);
      return {tracks: model.tracks.map((t) => t.name),
              strips: model.tracks.filter((t) => t.send).map((t) => t.name),
              lookalike: model.tracks.find((t) => t.name === 'group_b').units.map((u) => u.name),
              bare: bare.tracks.map((t) => t.name),
              uids: [R.SEND_UID, R.RETURN_UID],
              group: R.isGroupTrack('group_a', ['group_a_return', 'group_a_send'], plugins),
              reordered: R.isGroupTrack('group_a', ['group_a_send', 'group_a_return'], plugins),
              named: R.isGroupTrack('group_b', ['group_b_return', 'group_b_send'], plugins),
              other: R.isGroupTrack('in1_dry', ['in1_dry_return', 'in1_dry_send'], plugins)};""")
    assert out["tracks"] == ["in1_dry", "group_b", "group_c", "master"]
    # The mixer's strips are the tracks with a send (app.js): group_a has none.
    assert out["strips"] == ["in1_dry", "group_b", "group_c"]
    assert out["lookalike"] == ["group_b_return"], "the channel's own plugin is a unit on it"
    assert out["bare"] == ["in1_dry", "group_a", "group_b", "group_c", "master"], \
        "without the uids no track is taken for a group's: the agent has left the real ones out of /live"
    assert out["uids"] == ["sushi.testing.send", "sushi.testing.return"]
    assert out["group"] is True and out["reordered"] is False and out["named"] is False and out["other"] is False
