"""The agent line names the phone's URL (#181), as rig.js says it.

rig.js's `agentLine` imported into a bare page, as test_ui.py has it. The
rack in Chromium went with the old screens: the desk names the phone's
address in Help (test_ui_desk_adds.py; REPLACED-TESTS.md, PHONEURL).
"""

from __future__ import annotations

import pytest

pytest.importorskip("aiohttp")

from test_ui import blank, browser, expect, rigjs, served  # noqa: E402,F401


def test_the_agent_line_names_the_phones_urls_or_says_it_is_this_machines_alone(blank):
    out = rigjs(blank, """
      const urls = [{url: 'http://192.168.1.150:8029/', interface: 'wlp0s20f3', kind: 'Wi-Fi'},
                    {url: 'http://192.168.1.147:8029/', interface: 'enx0', kind: 'ethernet'}];
      return {
        old: R.agentLine(null, 'localhost:8029'),
        local: R.agentLine({host: '127.0.0.1', port: 8029, network: false, urls: []}, 'localhost:8029'),
        phone: R.agentLine({host: '0.0.0.0', port: 8029, network: true, urls}, '192.168.1.150:8029'),
        none: R.agentLine({host: '0.0.0.0', port: 8029, network: true, urls: []}, 'localhost:8029'),
        junk: R.agentLine({network: true, urls: [null, {url: 5}]}, 'h'),
      };""")
    # A few words on the line (#209); what they mean is its title.
    assert out["old"] == {"text": "Agent on localhost:8029", "urls": [], "after": "",
                          "title": "Phone and laptop see the same rig."}
    assert out["local"]["text"] == "This machine only"
    assert "for this machine only: a phone cannot reach it" in out["local"]["title"]
    assert "sushi-rig agent --phone" in out["local"]["title"]
    assert out["phone"]["text"] == "Phone:"
    assert out["phone"]["title"].startswith("Agent on 192.168.1.150:8029. On a phone on the same network, open")
    assert out["phone"]["urls"] == [{"url": "http://192.168.1.150:8029/", "label": "Wi-Fi, wlp0s20f3"},
                                    {"url": "http://192.168.1.147:8029/", "label": "ethernet, enx0"}]
    assert "No password" in out["phone"]["title"]
    assert out["none"]["text"] == "No network" and out["none"]["urls"] == []
    assert "no network address" in out["none"]["title"]
    assert out["junk"]["urls"] == [] and "no network address" in out["junk"]["title"]


