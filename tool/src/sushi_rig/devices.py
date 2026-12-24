"""This machine's devices and their ports, as one pw-dump snapshot shows them (#408).

What the desk's Devices screen would list, so the user can name the ports a rig
may use instead of editing the machine file by hand
(`docs/design/io-setup.md`). Read-only: nothing here runs `pw-dump`, writes
a machine file or knows about roles. The caller hands it a snapshot, as
`doctor` and the patchbay check do (`patchbay.read_pw_dump`).

A device is a sound card, with every node PipeWire made of it gathered
under it: the iD14's ten capture ports and its four playback ports are one
device, though they are two nodes, one for each ALSA profile in use. What
has no card (the ALSA MIDI bridge's clients, such as a USB pedal board, or a
Bluetooth MIDI node) is a device of its own per client, named as its ports'
aliases name it. A port is listed by its alias, `<client>:<port>`, which is
how the machine file writes it (`machines/example.yaml`).

Only physical ports: Sushi's, Carla's, NAM's and every other program's are
not devices. A playback port's monitor is not physical either; a card's are
listed only when asked for (`include_monitors`), as a device's output that
could be recorded, and a program's never. Video ports are never listed.

Settled against the rig's capture (`tests/fixtures/pw-dump-rig.json`, test
`tests/test_devices.py`): the iD14, the RØDE USB mic, the laptop's own card,
the webcam's mic, the dock and the MIDI bridge's `Midi Through`. Not tried
on a snapshot with the FBV or the pickup plugged in: the capture has
neither, so their MIDI ports' aliases here are as the machine file writes
the FBV's, not seen in a dump.
"""

from __future__ import annotations

from dataclasses import dataclass

from . import patchbay

AUDIO = "audio"
MIDI = "midi"


@dataclass(frozen=True)
class DevicePort:
    # `<client>:<port>`, as the machine file and qpwgraph write it.
    alias: str
    # PipeWire's `port.direction`, from the device's side: "out" for a port
    # the rig reads from (a capture, or a MIDI device's sending port), "in"
    # for one it writes to (a playback).
    direction: str
    # AUDIO or MIDI, from the port's `format.dsp`.
    media: str
    # True for a playback port's monitor: the same audio, readable.
    monitor: bool = False

    @property
    def is_source(self) -> bool:
        return self.direction == "out"


@dataclass(frozen=True)
class Device:
    name: str
    # `device.api` ("alsa", "bluez5") and `device.bus` ("usb", "pci"), where
    # the dump gives them.
    api: str | None
    bus: str | None
    ports: tuple[DevicePort, ...]

    @property
    def sources(self) -> tuple[DevicePort, ...]:
        return tuple(p for p in self.ports if p.is_source)

    @property
    def sinks(self) -> tuple[DevicePort, ...]:
        return tuple(p for p in self.ports if not p.is_source)


def _media(port: dict) -> str | None:
    dsp = str(port.get("format.dsp") or "")
    if "midi" in dsp:
        return MIDI
    if "audio" in dsp:
        return AUDIO
    return None


def _client(alias: str, node: dict) -> str:
    if ":" in alias:
        return alias.split(":", 1)[0]
    return node.get("node.description") or node.get("node.nick") or node.get("node.name") or alias


def from_pw_dump(dump: str, include_monitors: bool = False) -> list[Device]:
    """The devices in `dump`, each with its physical ports, in the order the
    dump first mentions each device and, within one, each port.

    A port that two nodes of one card both carry (two profiles of it live at
    once) is listed once. Raises `patchbay.PatchbayError` for a dump that is
    not pw-dump's JSON, as the patchbay's own readers do.
    """
    order: list[tuple] = []
    names: dict[tuple, str] = {}
    where: dict[tuple, tuple[str | None, str | None]] = {}
    ports: dict[tuple, list[DevicePort]] = {}
    for node, props in patchbay.ports_with_nodes(dump):
        alias, media = props.get("port.alias"), _media(props)
        monitor = props.get("port.monitor") is True
        if not alias or media is None or props.get("port.direction") not in ("in", "out"):
            continue
        card = node.get("device.id")
        if not (props.get("port.physical") is True or (monitor and include_monitors and isinstance(card, int))):
            continue
        if isinstance(card, int):
            key: tuple = ("card", card)
            name = node.get("api.alsa.card.name") or node.get("node.nick") or _client(alias, node)
        else:
            name = _client(alias, node)
            key = ("client", name)
        if key not in names:
            order.append(key)
            names[key] = name
            where[key] = (node.get("device.api"), node.get("device.bus"))
            ports[key] = []
        port = DevicePort(alias, props["port.direction"], media, monitor)
        if port not in ports[key]:
            ports[key].append(port)
    return [Device(names[k], where[k][0], where[k][1], tuple(ports[k])) for k in order]
