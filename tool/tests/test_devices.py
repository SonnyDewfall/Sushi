"""This machine's devices from one pw-dump snapshot (#408): `devices.from_pw_dump`.

Against the rig's real capture (`fixtures/pw-dump-rig.json`, the iD14 and the
RØDE USB mic among others), the latency fixture's fake card, and small
dumps made here for the cases neither capture has.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml
from rig_fixtures import FROZEN_LAPTOP

from sushi_rig import devices, patchbay
from sushi_rig.devices import AUDIO, MIDI, DevicePort

FIXTURES = Path(__file__).parent / "fixtures"
CAPTURED = (FIXTURES / "pw-dump-rig.json").read_text()
LATENCY = (FIXTURES / "pw-dump-latency.json").read_text()


def _by_name(found: list[devices.Device]) -> dict[str, devices.Device]:
    return {d.name: d for d in found}


def test_the_rigs_capture_lists_each_device_once_in_the_dumps_order():
    assert [d.name for d in devices.from_pw_dump(CAPTURED)] == [
        "Midi Through",
        "BLE MIDI 1",
        "sof-soundwire",
        "Logitech BRIO",
        "Audient iD14",
        "RØDE NT-USB Mini",
        "Triple-display Mini Docking sta",
    ]


def test_the_id14_is_one_device_though_pipewire_made_two_nodes_of_it():
    id14 = _by_name(devices.from_pw_dump(CAPTURED))["Audient iD14"]
    assert (id14.api, id14.bus) == ("alsa", "usb")
    assert [p.alias for p in id14.sources] == [f"Audient iD14:capture_AUX{n}" for n in range(10)]
    assert [p.alias for p in id14.sinks] == [f"Audient iD14:playback_{c}" for c in ("FL", "FR", "RL", "RR")]
    assert {p.media for p in id14.ports} == {AUDIO}


def test_the_usb_mic_is_listed_by_the_alias_qpwgraph_shows():
    # The port Sonny read off qpwgraph on 24 Dec: `RØDE NT-USB Mini:capture_MONO`.
    rode = _by_name(devices.from_pw_dump(CAPTURED))["RØDE NT-USB Mini"]
    assert rode.sources == (DevicePort("RØDE NT-USB Mini:capture_MONO", "out", AUDIO),)


def test_programs_are_not_devices():
    aliases = {p.alias for d in devices.from_pw_dump(CAPTURED, include_monitors=True) for p in d.ports}
    for program in ("sushi:", "Carla:", "NAM:", "ALSA Capture [fmit]:", "Sushi:"):
        assert not [a for a in aliases if a.startswith(program)], program
    # Sushi's MIDI ports sit on the MIDI bridge beside Midi Through's, and
    # are not physical.
    assert "Sushi" not in {d.name for d in devices.from_pw_dump(CAPTURED)}


def test_video_is_never_listed():
    # The webcam's 34 video ports: only its two audio captures are its.
    brio = _by_name(devices.from_pw_dump(CAPTURED, include_monitors=True))["Logitech BRIO"]
    assert [p.alias for p in brio.ports] == ["Logitech BRIO:capture_FL", "Logitech BRIO:capture_FR"]


def test_monitors_are_left_out_unless_asked_for_and_then_marked():
    plain = _by_name(devices.from_pw_dump(CAPTURED))["Audient iD14"]
    assert not any(p.monitor for p in plain.ports)
    shown = _by_name(devices.from_pw_dump(CAPTURED, include_monitors=True))["Audient iD14"]
    monitors = [p for p in shown.ports if p.monitor]
    assert [p.alias for p in monitors] == [f"Audient iD14:monitor_{c}" for c in ("FL", "FR", "RL", "RR")]
    # A monitor is audio the rig could read: a source.
    assert all(p.is_source for p in monitors)


def test_a_programs_monitor_is_not_listed_even_when_monitors_are():
    # fmit, the tuner the rig once ran, has a monitor port; it is a program's.
    names = {d.name for d in devices.from_pw_dump(CAPTURED, include_monitors=True)}
    assert "ALSA Capture [fmit]" not in names


def test_midi_ports_are_midi_in_both_directions():
    through = _by_name(devices.from_pw_dump(CAPTURED))["Midi Through"]
    assert through.ports == (
        DevicePort("Midi Through:Midi Through Port-0", "in", MIDI),
        DevicePort("Midi Through:Midi Through Port-0", "out", MIDI),
    )
    assert [p.direction for p in through.sources] == ["out"]


def test_a_node_whose_aliases_name_no_client_takes_its_description():
    ble = _by_name(devices.from_pw_dump(CAPTURED))["BLE MIDI 1"]
    assert (ble.api, [p.alias for p in ble.ports]) == ("bluez5", ["in", "out"])


def test_every_port_the_laptops_machine_file_names_for_audio_is_listed_the_right_way_round():
    roles = yaml.safe_load(FROZEN_LAPTOP.read_text())["roles"]
    listed = {(p.alias, p.direction) for d in devices.from_pw_dump(CAPTURED) for p in d.ports}
    for role, value in roles.items():
        ports = value["ports"] if isinstance(value, dict) else value
        direction = "in" if role.endswith("-out") else "out"
        for port in ports:
            assert (port, direction) in listed, (role, port)


def test_a_card_without_a_device_id_is_its_ports_client():
    assert [(d.name, [p.alias for p in d.ports]) for d in devices.from_pw_dump(LATENCY)] == [
        ("Fake Capture", ["Fake Capture:capture_FL", "Fake Capture:capture_FR"]),
        ("Fake Playback", ["Fake Playback:playback_FL", "Fake Playback:playback_FR"]),
    ]


def _node(id_: int, **props) -> dict:
    return {"id": id_, "type": "PipeWire:Interface:Node", "info": {"props": props}}


def _port(id_: int, node: int, alias: str, direction: str = "out", dsp: str = "32 bit float mono audio",
          **props) -> dict:
    return {"id": id_, "type": "PipeWire:Interface:Port", "info": {"props": {
        "node.id": node, "port.alias": alias, "port.direction": direction, "format.dsp": dsp,
        "port.physical": True, **props}}}


def test_a_port_two_profiles_of_one_card_both_carry_is_listed_once():
    dump = json.dumps([
        _node(1, **{"device.id": 9, "api.alsa.card.name": "Card"}),
        _node(2, **{"device.id": 9, "api.alsa.card.name": "Card"}),
        _port(10, 1, "Card:capture_AUX0"),
        _port(11, 2, "Card:capture_AUX0"),
        _port(12, 2, "Card:capture_AUX1"),
    ])
    (card,) = devices.from_pw_dump(dump)
    assert [p.alias for p in card.ports] == ["Card:capture_AUX0", "Card:capture_AUX1"]


def test_two_cards_of_the_same_name_stay_two_devices():
    dump = json.dumps([
        _node(1, **{"device.id": 8, "api.alsa.card.name": "Twin"}),
        _node(2, **{"device.id": 9, "api.alsa.card.name": "Twin"}),
        _port(10, 1, "Twin:capture_FL"),
        _port(11, 2, "Twin:capture_FL"),
    ])
    assert [d.name for d in devices.from_pw_dump(dump)] == ["Twin", "Twin"]


def test_a_card_is_named_by_its_card_then_its_nick_then_its_ports_client():
    dump = json.dumps([
        _node(1, **{"device.id": 7, "node.nick": "Nick"}),
        _node(2, **{"device.id": 8}),
        _port(10, 1, "Alias one:capture_FL"),
        _port(11, 2, "Alias two:capture_FL"),
    ])
    assert [d.name for d in devices.from_pw_dump(dump)] == ["Nick", "Alias two"]


def test_ports_without_an_alias_a_direction_or_a_known_node_are_left_out():
    dump = json.dumps([
        _node(1, **{"device.id": 7, "api.alsa.card.name": "Card"}),
        _port(10, 1, "Card:capture_FL"),
        _port(11, 1, ""),
        _port(12, 1, "Card:capture_FR", direction="sideways"),
        _port(13, 99, "Gone:capture_FL"),
        _port(14, 1, "Card:video", dsp=""),
        _port(15, 1, "Card:capture_RL", **{"port.physical": False}),
    ])
    (card,) = devices.from_pw_dump(dump)
    assert [p.alias for p in card.ports] == ["Card:capture_FL"]


def test_ports_with_nodes_pairs_each_port_with_its_node():
    pairs = patchbay.ports_with_nodes(json.dumps([
        _node(1, **{"node.name": "one"}),
        _port(10, 1, "one:capture_FL"),
        _port(11, 2, "nowhere:capture_FL"),
    ]))
    assert [(node["node.name"], port["port.alias"]) for node, port in pairs] == [("one", "one:capture_FL")]


def test_a_dump_that_is_not_pw_dumps_json_is_refused():
    with pytest.raises(patchbay.PatchbayError):
        devices.from_pw_dump("not json")
    with pytest.raises(patchbay.PatchbayError):
        devices.from_pw_dump("{}")


def test_an_empty_graph_has_no_devices():
    assert devices.from_pw_dump("[]") == []
