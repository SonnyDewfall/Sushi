"""The record bar turned on (#57): which ports a take records, and the session
the recorder runs.

No JACK and no PipeWire anywhere: the port plan is pure, the engine is stood
in, and each fallback is a sentence checked here. Whether those ports carry
signal on the rig is the rig machine's question (transport.py, NOT VERIFIED).
"""

from __future__ import annotations

import json
import textwrap
from datetime import datetime
from pathlib import Path

import pytest
from rig_fixtures import FROZEN_MACHINE, FROZEN_SRC, frozen, frozen_v1

from sushi_rig import capture, transport
from sushi_rig import take as take_module
from sushi_rig.capture import CaptureUnavailable, plan_columns
from sushi_rig.machine import MachineSpec
from sushi_rig.paths import checkout_root
from sushi_rig.rigfile import compile_rig, emit_compiled, load_rig
from sushi_rig.take import DRY, PROCESSED, Stem
from sushi_rig.transport import (
    NoEngine,
    PlanError,
    TakeSession,
    TransportError,
    jack_port,
    record_session,
    rig_stems,
)
# Bound at import, before conftest's `_no_test_reads_the_live_graph` rebinds the module's own attribute:
# the one test that means to run the real reader needs the real one.
from sushi_rig.transport import _live_jack_names as live_jack_names

ROOT = checkout_root()
class Graph(dict):
    """A live graph's alias -> JACK names, as `patchbay.jack_port_names`
    gives it, for the ports a test names; any other port is its own name, as
    Sushi's are, unless `strict`, where only the ports named are there."""

    def __init__(self, names, strict=False):
        super().__init__(names)
        self.strict = strict

    def get(self, port, default=None):
        if port in self:
            return self[port]
        return default if self.strict else [port]


GUITAR_VOCAL = frozen("guitar_vocal")  # the rig as these tests know it (rig_fixtures.py)
THIS_MACHINE = FROZEN_MACHINE

TWO_CHANNELS = textwrap.dedent("""\
    kind: rig
    schema_version: 1
    name: duo
    channels:
      - name: guitar
        input: guitar-in
        width: mono
      - name: keys
        input: keys-in
        width: stereo
    master:
      output: monitor-out
    """)

MACHINE = textwrap.dedent("""\
    schema_version: 1
    roles:
      guitar-in:
        ports: ["iface:capture_AUX0"]
        mono_to_stereo: true
      keys-in: ["iface:capture_AUX2", "iface:capture_AUX3"]
      monitor-out: ["iface:playback_FL", "iface:playback_FR"]
    """)


def config_of(rig) -> dict:
    """The config `up` compiles for `rig`: what Sushi loads, and where the
    plan reads each track's output from."""
    return emit_compiled(rig, *compile_rig(rig))


def stems_of(rig_path, machine) -> tuple:
    rig = load_rig(rig_path)
    machine = machine if isinstance(machine, MachineSpec) else MachineSpec.load(machine)
    return rig_stems(rig, machine, config_of(rig))


# The real `pw-dump` from the rig, the same capture test_patchbay.py asserts
# against: the one evidence here of what a JACK client calls the rig's ports.
CAPTURED = (Path(__file__).parent / "fixtures" / "pw-dump-rig.json").read_text()


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


@pytest.fixture
def duo(tmp_path):
    """A two-channel rig, its machine file, and the config `up` would compile."""
    rig_path = write(tmp_path / "config" / "rigs" / "duo.yaml", TWO_CHANNELS)
    machine_path = write(tmp_path / "machines" / "box.yaml", MACHINE)
    rig = load_rig(rig_path)
    config = config_of(rig)
    config.setdefault("_meta", {})["source"] = "config/rigs/duo.yaml"
    config_path = write(tmp_path / "run" / "duo.json", json.dumps(config))
    return rig_path, config_path, machine_path


class StandInEngine:
    def __init__(self, sample_rate, quantum):
        self.made_with = (sample_rate, quantum)


def session_for(paths, tmp_path, **kw):
    rig_path, config_path, machine_path = paths
    kw.setdefault("engine", StandInEngine)
    return record_session(rig_path, config_path, machine_file=machine_path,
                          takes_dir=tmp_path / "takes", root=tmp_path, **kw)


# --------------------------------------------------------------------------- #
# The port plan
# --------------------------------------------------------------------------- #

def test_a_two_channel_rig_records_each_stem_its_dry_tap_and_the_master(duo):
    rig_path, _, machine_path = duo
    stems = stems_of(rig_path, machine_path)
    assert stems == (
        (Stem("guitar", PROCESSED, "sushi:audio_output_2"), 2),
        (Stem("guitar", DRY, "iface:capture_AUX0"), 1),
        (Stem("keys", PROCESSED, "sushi:audio_output_4"), 2),
        (Stem("keys", DRY, "iface:capture_AUX2"), 2),
        (Stem("master", PROCESSED, "sushi:audio_output_0"), 2),
    )
    # And the engine links every column from its own port.
    assert [c.source for c in plan_columns(stems)] == [
        "sushi:audio_output_2", "sushi:audio_output_3", "iface:capture_AUX0",
        "sushi:audio_output_4", "sushi:audio_output_5", "iface:capture_AUX2",
        "iface:capture_AUX3", "sushi:audio_output_0", "sushi:audio_output_1",
    ]


def test_guitar_vocal_on_this_machine_is_eight_columns():
    stems = stems_of(GUITAR_VOCAL, THIS_MACHINE)
    assert [(s.filename, s.port, n) for s, n in stems] == [
        ("guitar.wav", "sushi:audio_output_2", 2),
        ("guitar-dry.wav", "Audient iD14:capture_AUX0", 1),
        ("vocal.wav", "sushi:audio_output_4", 2),
        ("vocal-dry.wav", "Audient iD14:capture_AUX1", 1),
        ("master.wav", "sushi:audio_output_0", 2),
    ]
    assert len(plan_columns(stems)) == 8


def test_no_stem_is_tapped_from_a_port_the_patchbay_links_to_the_monitors():
    """A channel's stem is linked to nothing (rigfile.py); only the master is
    heard. A stem on a monitor port would hold the mix under a channel's name."""
    from sushi_rig.patchbay import parse_patchbay, patchbay_for

    rig = load_rig(GUITAR_VOCAL)
    machine = MachineSpec.load(THIS_MACHINE)
    xml, _ = patchbay_for(compile_rig(rig)[0], machine, None)
    linked_out = {link.out_port for link in parse_patchbay(xml)}
    columns = plan_columns(rig_stems(rig, machine, config_of(rig)))
    heard = {c.source for c in columns if c.source in linked_out and c.source.startswith("sushi:")}
    assert heard == {"sushi:audio_output_0", "sushi:audio_output_1"}
    assert {c.stem for c in columns if c.source in heard} == {"master.wav"}


# --------------------------------------------------------------------------- #
# The name the engine connects by (one socket, three names)
# --------------------------------------------------------------------------- #

def test_a_dry_tap_is_recorded_from_the_name_a_jack_client_sees():
    """The defect of 2026-11-06. The machine file names the guitar's port
    `Audient iD14:capture_AUX0`, which is no port at all to the capture
    engine; resolved through the live graph it is the socket the engine can
    connect. Sushi's ports are the same string either way."""
    from sushi_rig.patchbay import jack_port_names

    rig = load_rig(GUITAR_VOCAL)
    machine = MachineSpec.load(THIS_MACHINE)
    stems = rig_stems(rig, machine, config_of(rig), jack_port_names(CAPTURED, "out"))
    assert [(s.filename, s.port) for s, _ in stems] == [
        ("guitar.wav", "sushi:audio_output_2"),
        ("guitar-dry.wav", "Audient iD14 Multichannel:capture_AUX0"),
        ("vocal.wav", "sushi:audio_output_4"),
        ("vocal-dry.wav", "Audient iD14 Multichannel:capture_AUX1"),
        ("master.wav", "sushi:audio_output_0"),
    ]
    # And it is the resolved name the engine is told to link from.
    assert "Audient iD14 Multichannel:capture_AUX0" in {c.source for c in plan_columns(stems)}


def test_a_stereo_role_resolves_every_port_it_is_captured_from(tmp_path):
    """Both halves, not the first with the second guessed from it: the stem's
    second channel is linked from the port next to the resolved one, so the
    numbering is checked after resolution."""
    machine = write(tmp_path / "m.yaml", textwrap.dedent("""        schema_version: 1
        roles:
          keys-in: ["Audient iD14:capture_AUX2", "Audient iD14:capture_AUX3"]
          monitor-out: ["Audient iD14:playback_FL", "Audient iD14:playback_FR"]
        """))
    rig_path = write(tmp_path / "stereo.yaml", textwrap.dedent("""        kind: rig
        schema_version: 1
        name: stereo
        channels:
          - name: keys
            input: keys-in
            width: stereo
        master:
          output: monitor-out
        """))
    from sushi_rig.patchbay import jack_port_names

    rig = load_rig(rig_path)
    stems = rig_stems(rig, MachineSpec.load(machine), config_of(rig),
                      jack_port_names(CAPTURED, "out"))
    dry = next(s for s, _ in stems if s.tap == DRY)
    assert dry.port == "Audient iD14 Multichannel:capture_AUX2"
    assert [c.source for c in plan_columns(stems) if c.stem == "keys-dry.wav"] == [
        "Audient iD14 Multichannel:capture_AUX2", "Audient iD14 Multichannel:capture_AUX3",
    ]


def test_a_port_the_graph_does_not_have_is_refused_not_passed_on():
    """The one resolver is strict (#217). A port the live graph does not list
    used to be passed on as written, for the engine to look for among JACK's
    aliases: a second resolver, there for the OSC listener, which planned
    before Sushi registered, and one the rig never showed working. The
    recorder plans at RECORD, with the rig up, so a port the graph lacks is
    a device gone or a machine file that names it otherwise, and is said."""
    port, why = jack_port("iface:capture_AUX0", {"other:port": ["x:port"]})
    assert port == "iface:capture_AUX0"
    assert why.startswith("iface:capture_AUX0 is no capture port of the live graph")
    assert "machine file" in why
    assert jack_port("sushi:audio_output_0", {})[1] is not None, "Sushi's ports too"
    # No map at all is a plan from the files alone: every port as written.
    assert jack_port("Audient iD14:capture_AUX0", None) == ("Audient iD14:capture_AUX0", None)


def test_a_port_the_graph_does_not_have_refuses_the_whole_plan(duo, tmp_path, monkeypatch):
    monkeypatch.setattr(transport, "_live_jack_names", lambda: Graph({"iface:capture_AUX2": []}))
    said = no_engine(session_for(duo, tmp_path))
    assert "iface:capture_AUX2 is no capture port of the live graph" in said


def test_an_alias_two_live_nodes_answer_to_is_refused_not_guessed():
    """Two profiles of one device live at once, or two of the same interface:
    the alias names the socket and not the node, so either would be a guess at
    which one the player plugged into."""
    port, why = jack_port("Audient iD14:capture_AUX0", {
        "Audient iD14:capture_AUX0": [
            "Audient iD14 Pro:capture_AUX0", "Audient iD14 Multichannel:capture_AUX0",
        ],
    })
    assert port == "Audient iD14:capture_AUX0"
    assert "2 nodes at once" in why and "Audient iD14 Multichannel:capture_AUX0" in why


def test_two_of_one_interface_are_two_nodes_though_they_share_a_jack_name():
    """Two of the same interface: two nodes with one alias and one
    description, so both give one JACK name. Counted by node, not by name,
    they are two sockets and refused; counted by name they were taken for one
    (review of #217)."""
    from sushi_rig.patchbay import jack_port_names

    def node(id_, name):
        return {"id": id_, "type": "PipeWire:Interface:Node", "info": {"props": {
            "node.name": name, "node.nick": "Audient iD14", "node.description": "Audient iD14 Multichannel"}}}

    def port(id_, node_id):
        return {"id": id_, "type": "PipeWire:Interface:Port", "info": {"props": {
            "node.id": node_id, "port.alias": "Audient iD14:capture_AUX0", "port.name": "capture_AUX0",
            "port.direction": "out"}}}

    dump = json.dumps([node(1, "alsa_input.usb-Audient_iD14-00.multichannel-input"), port(11, 1),
                       node(2, "alsa_input.usb-Audient_iD14-01.multichannel-input"), port(21, 2)])
    names = jack_port_names(dump, "out")
    assert names["Audient iD14:capture_AUX0"] == ["Audient iD14 Multichannel:capture_AUX0"] * 2
    port_, why = jack_port("Audient iD14:capture_AUX0", names)
    assert port_ == "Audient iD14:capture_AUX0"
    assert why is not None and "2 nodes at once" in why
    # One of them alone is the one socket.
    one = jack_port_names(json.dumps([node(1, "alsa_input.a"), port(11, 1)]), "out")
    assert jack_port("Audient iD14:capture_AUX0", one) == ("Audient iD14 Multichannel:capture_AUX0", None)


def test_an_ambiguous_port_refuses_the_whole_plan():
    rig = load_rig(GUITAR_VOCAL)
    machine = MachineSpec.load(THIS_MACHINE)
    with pytest.raises(PlanError) as raised:
        rig_stems(rig, machine, config_of(rig), {
            "Audient iD14:capture_AUX0": ["a:capture_AUX0", "b:capture_AUX0"],
        })
    assert any("live port of 2 nodes" in p for p in raised.value.problems)


def test_the_live_graph_is_read_for_every_take_planned(duo, tmp_path, monkeypatch):
    """A device that came back under another profile is resolved afresh at the
    next RECORD, not held from an earlier plan."""
    reads = []

    def read():
        reads.append(1)
        return Graph({"iface:capture_AUX0": [f"profile-{len(reads)}:capture_AUX0"]})

    monkeypatch.setattr(transport, "_live_jack_names", read)
    first = session_for(duo, tmp_path).plan
    second = session_for(duo, tmp_path).plan
    assert [s.port for s, _ in first.stems if s.tap == DRY][0] == "profile-1:capture_AUX0"
    assert [s.port for s, _ in second.stems if s.tap == DRY][0] == "profile-2:capture_AUX0"


def test_a_graph_that_cannot_be_read_refuses_the_plan_and_says_why(monkeypatch):
    """`pw-dump` missing or hung used to leave the ports as they were
    written, for the engine's match by alias: the second resolver (#217). A
    take that cannot be named as JACK sees it is refused, saying what failed."""
    from sushi_rig import patchbay

    def no_dump(*a, **kw):
        raise patchbay.PatchbayError(["pw-dump is not installed"])

    monkeypatch.setattr(patchbay, "read_pw_dump", no_dump)
    with pytest.raises(PlanError) as refused:
        live_jack_names()
    assert "could not be read" in refused.value.problems[0] and "pw-dump is not installed" in refused.value.problems[0]

    def exploded(*a, **kw):
        raise RuntimeError("boom")

    monkeypatch.setattr(patchbay, "read_pw_dump", exploded)
    with pytest.raises(PlanError, match="RuntimeError: boom"):
        live_jack_names()

    # And it really is the reader, not a stand-in: a graph it can read answers.
    monkeypatch.setattr(patchbay, "read_pw_dump", lambda *a, **kw: CAPTURED)
    assert live_jack_names()["Audient iD14:capture_AUX0"] == [
        "Audient iD14 Multichannel:capture_AUX0"
    ]


def test_an_unreadable_graph_is_the_takes_refusal(duo, tmp_path, monkeypatch):
    def unread():
        raise PlanError(["the live graph could not be read to name the take's ports as JACK sees them (x)"])

    monkeypatch.setattr(transport, "_live_jack_names", unread)
    said = no_engine(session_for(duo, tmp_path))
    assert said.endswith("the live graph could not be read to name the take's ports as JACK sees them (x)")


# --------------------------------------------------------------------------- #
# Which ports a take records (#217): mono and stereo channels, and the amp
# --------------------------------------------------------------------------- #

AMPED = TWO_CHANNELS.replace("name: duo", "name: duo\namp: {plugin: nam, model: amp/models/x.nam}")

# What a JACK client calls the stand-in interface: its description, where the
# machine file's alias carries its nick, as the iD14's do on the rig.
GRAPH = {
    "iface:capture_AUX0": ["iface Multichannel:capture_AUX0"],
    "iface:capture_AUX2": ["iface Multichannel:capture_AUX2"],
    "iface:capture_AUX3": ["iface Multichannel:capture_AUX3"],
    **{f"sushi:audio_output_{n}": [f"sushi:audio_output_{n}"] for n in range(8)},
    # The amp's own output, which is not a take's: the guitar's dry tap is the
    # interface's port, before the amp, and its stem is Sushi's, after it.
    "NAM:Output": ["NAM:Output"],
}


@pytest.mark.parametrize("amp", [False, True], ids=["no amp", "amp"])
def test_a_take_records_these_ports_for_a_mono_and_a_stereo_channel(tmp_path, monkeypatch, amp):
    """Pinned whole (#217): which port each stem of a take of a rig with a
    mono channel (on one input port, widened in Sushi) and a stereo one (on
    two) is linked from, as JACK names it, with the amp in front of the
    guitar and without. The amp changes none of it: a channel's stem is its
    own track's output on Sushi, after the amp, and its dry tap the
    interface's port, before it."""
    rig_path = write(tmp_path / "config" / "rigs" / "duo.yaml", AMPED if amp else TWO_CHANNELS)
    machine_path = write(tmp_path / "machines" / "box.yaml", MACHINE)
    config = config_of(load_rig(rig_path))
    assert ("_amp" in config) is amp
    config_path = write(tmp_path / "run" / "duo.json", json.dumps(config))
    monkeypatch.setattr(transport, "_live_jack_names", lambda: Graph(GRAPH, strict=True))
    session = session_for((rig_path, config_path, machine_path), tmp_path)
    assert isinstance(session, TakeSession), session
    assert [(s.filename, s.port, width) for s, width in session.plan.stems] == [
        ("guitar.wav", "sushi:audio_output_2", 2),
        ("guitar-dry.wav", "iface Multichannel:capture_AUX0", 1),
        ("keys.wav", "sushi:audio_output_4", 2),
        ("keys-dry.wav", "iface Multichannel:capture_AUX2", 2),
        ("master.wav", "sushi:audio_output_0", 2),
    ]
    columns = plan_columns(session.plan.stems)
    assert [c.source for c in columns] == [
        "sushi:audio_output_2", "sushi:audio_output_3", "iface Multichannel:capture_AUX0",
        "sushi:audio_output_4", "sushi:audio_output_5",
        "iface Multichannel:capture_AUX2", "iface Multichannel:capture_AUX3",
        "sushi:audio_output_0", "sushi:audio_output_1",
    ]
    # The engine finds every one by that name among what JACK lists, and the
    # amp's port is never among them.
    listing = [capture.JackPort(name, (alias,)) for alias, (name,) in GRAPH.items()]
    matched, problems = capture.match_sources(columns, listing)
    assert problems == [] and [c.jack for c in matched] == [c.source for c in columns]
    assert "NAM:Output" not in {c.source for c in columns}


def test_a_channel_whose_input_role_is_not_in_the_machine_file_is_refused(duo, tmp_path):
    rig_path, _, _ = duo
    machine = write(tmp_path / "less.yaml", MACHINE.replace("keys-in", "piano-in"))
    with pytest.raises(PlanError) as caught:
        stems_of(rig_path, machine)
    assert caught.value.problems == [
        "channel 'keys' plays from 'keys-in', which the machine file gives no ports, "
        "so it has no dry tap"
    ]


def test_a_stereo_input_on_ports_that_are_not_consecutive_is_refused(duo, tmp_path):
    rig_path, _, _ = duo
    machine = write(tmp_path / "odd.yaml", MACHINE.replace(
        '["iface:capture_AUX2", "iface:capture_AUX3"]', '["iface:capture_AUX3", "iface:capture_AUX2"]'))
    with pytest.raises(PlanError) as caught:
        stems_of(rig_path, machine)
    (problem,) = caught.value.problems
    assert problem.startswith("keys's dry tap cannot be recorded: its ports iface:capture_AUX3, "
                              "iface:capture_AUX2 are not consecutively numbered")


BLEND = TWO_CHANNELS.replace("name: keys\n    input: keys-in\n    width: stereo",
                             "name: clean\n    input: guitar-in\n    width: mono")


def test_two_channels_on_one_input_share_one_dry_tap_named_for_the_input(tmp_path):
    """A blend of two chains on one guitar: one physical input, so one dry
    stem, named for the role, not two stems of one signal."""
    rig_path = write(tmp_path / "blend.yaml", BLEND)
    stems = stems_of(rig_path, write(tmp_path / "m.yaml", MACHINE))
    assert [(s.filename, s.port, n) for s, n in stems] == [
        ("guitar.wav", "sushi:audio_output_2", 2),
        ("guitar-in-dry.wav", "iface:capture_AUX0", 1),
        ("clean.wav", "sushi:audio_output_4", 2),
        ("master.wav", "sushi:audio_output_0", 2),
    ]


STEREO_GUITAR = TWO_CHANNELS.replace("input: guitar-in\n    width: mono", "input: guitar-in\n    width: stereo")
PLAIN_GUITAR = MACHINE.replace('ports: ["iface:capture_AUX0"]\n    mono_to_stereo: true',
                               'ports: ["iface:capture_AUX0"]')


def test_a_stereo_channel_on_a_mono_to_stereo_role_records_one_channel_dry(tmp_path):
    """#279: the machine file feeds the role's one port into both halves of
    the stereo channel, so the rig plays, and the dry signal is that port:
    one channel, recorded once, not a refusal of every take."""
    from sushi_rig.recorder_process import stems_shown

    assert STEREO_GUITAR != TWO_CHANNELS
    machine = MachineSpec.load(write(tmp_path / "m.yaml", MACHINE))
    assert machine.validate() == [] and "guitar-in" in machine.mono_roles()
    stems = stems_of(write(tmp_path / "stereo.yaml", STEREO_GUITAR), machine)
    assert [(s.filename, s.port, n) for s, n in stems] == [
        ("guitar.wav", "sushi:audio_output_2", 2),
        ("guitar-dry.wav", "iface:capture_AUX0", 1),
        ("keys.wav", "sushi:audio_output_4", 2),
        ("keys-dry.wav", "iface:capture_AUX2", 2),
        ("master.wav", "sushi:audio_output_0", 2),
    ]
    # One column for the dry tap, linked from the one port, and the stems the
    # recorder lists say so.
    columns = plan_columns(stems)
    assert [(c.channel, c.source, c.label) for c in columns if c.stem == "guitar-dry.wav"] == [
        (0, "iface:capture_AUX0", "guitar-dry.wav")]
    assert len(columns) == 9
    assert [(s["file"], s["channels"]) for s in stems_shown(stems)][1] == ("guitar-dry.wav", 1)


def test_a_stereo_channel_on_a_plain_one_port_role_is_still_refused(tmp_path):
    """Without `mono_to_stereo` the patchbay will not feed one port into a
    stereo channel, so there is no one input to call its dry tap."""
    assert PLAIN_GUITAR != MACHINE
    machine = MachineSpec.load(write(tmp_path / "plain.yaml", PLAIN_GUITAR))
    assert "guitar-in" not in machine.mono_roles()
    with pytest.raises(PlanError) as caught:
        stems_of(write(tmp_path / "stereo.yaml", STEREO_GUITAR), machine)
    assert caught.value.problems == [
        "channel 'guitar' is stereo but 'guitar-in' has 1 port(s), so its dry tap is not one input"
    ]


MIXED_BLEND = TWO_CHANNELS.replace("name: keys\n    input: keys-in\n    width: stereo",
                                   "name: wide\n    input: guitar-in\n    width: stereo")


def test_a_mono_and_a_stereo_channel_on_a_mono_to_stereo_role_share_one_mono_dry_tap(tmp_path):
    assert MIXED_BLEND != TWO_CHANNELS
    stems = stems_of(write(tmp_path / "mixed.yaml", MIXED_BLEND), write(tmp_path / "m.yaml", MACHINE))
    assert [(s.filename, s.port, n) for s, n in stems] == [
        ("guitar.wav", "sushi:audio_output_2", 2),
        ("guitar-in-dry.wav", "iface:capture_AUX0", 1),
        ("wide.wav", "sushi:audio_output_4", 2),
        ("master.wav", "sushi:audio_output_0", 2),
    ]


def test_the_outputs_are_the_ones_in_the_config_sushi_loaded(duo):
    """Not a fresh compile of the rig file, which may have changed since `up`."""
    rig_path, config_path, machine_path = duo
    rig = load_rig(rig_path)
    config = json.loads(config_path.read_text())
    guitar = next(t for t in config["tracks"] if t["name"] == "guitar")
    guitar["outputs"] = [{"engine_bus": 3, "track_bus": 0}]
    stems = rig_stems(rig, MachineSpec.load(machine_path), config)
    assert stems[0] == (Stem("guitar", PROCESSED, "sushi:audio_output_6"), 2)


def test_a_channel_the_loaded_config_lacks_is_refused(duo):
    rig_path, config_path, machine_path = duo
    config = json.loads(config_path.read_text())
    config["tracks"] = [t for t in config["tracks"] if t["name"] != "keys"]
    with pytest.raises(PlanError) as caught:
        rig_stems(load_rig(rig_path), MachineSpec.load(machine_path), config)
    assert caught.value.problems == [
        "the config Sushi loaded has no track 'keys', which the rig file has: the "
        "rig file has changed since `up`, so restart the rig"
    ]


# --------------------------------------------------------------------------- #
# The session the recorder runs
# --------------------------------------------------------------------------- #

def test_the_pieces_in_place_make_a_take_session(duo, tmp_path):
    session = session_for(duo, tmp_path)
    assert isinstance(session, TakeSession)
    plan = session.plan
    assert [s.filename for s, _ in plan.stems] == [
        "guitar.wav", "guitar-dry.wav", "keys.wav", "keys-dry.wav", "master.wav"]
    from sushi_rig.rig import QUANTUM

    assert (plan.sample_rate, plan.quantum) == (48000, QUANTUM)
    assert session.engine.made_with == (48000, QUANTUM)
    assert plan.config_source == "config/rigs/duo.yaml"
    assert plan.rig_path == duo[0] and plan.library_root == tmp_path
    assert plan.takes_dir == tmp_path / "takes"
    # The guitar's tuner (#58) is a track of the config, the compiler's, and
    # records nothing: no stem of its own.
    assert [t["name"] for t in plan.config["tracks"]] == ["guitar", "keys", "tuner", "master"]


def test_the_quantum_is_the_one_up_gives_sushi(duo, tmp_path):
    from sushi_rig.rig import QUANTUM

    assert session_for(duo, tmp_path).plan.quantum == QUANTUM


def no_engine(session) -> str:
    assert isinstance(session, NoEngine), session
    return session.message


def test_without_jack_client_record_says_how_to_get_it(duo, tmp_path, monkeypatch):
    def missing():
        raise CaptureUnavailable(["JACK-Client is not installed (No module named 'jack'): "
                                  'pip install -e "tool[capture]"'])

    monkeypatch.setattr(capture, "load_jack", missing)
    said = no_engine(session_for(duo, tmp_path, engine=None))
    assert said == ('recording is not available: JACK-Client is not installed (No module '
                    'named \'jack\'): pip install -e "tool[capture]"')


def test_with_jack_client_the_default_engine_is_a_capture_engine(duo, tmp_path, monkeypatch):
    monkeypatch.setattr(capture, "load_jack", lambda: object())
    session = session_for(duo, tmp_path, engine=None)
    assert isinstance(session.engine, capture.CaptureEngine)
    from sushi_rig.rig import QUANTUM

    assert (session.engine.sample_rate, session.engine.quantum) == (48000, QUANTUM)


def test_a_v1_rig_of_tracks_has_no_stems_to_record(tmp_path):
    v1 = FROZEN_SRC / "electric_board.yaml"
    said = no_engine(record_session(v1, frozen_v1("electric_board"),
                                    engine=StandInEngine))
    assert said == (
        f"recording is not available: no take can be planned for this run: {v1} is a "
        "rig.yaml of tracks, and takes are planned only for a rig of channels, where "
        "each channel has an output of its own to record: run a rig of config/rigs/ "
        "with `sushi-rig up <name>`"
    )


def test_no_rig_file_at_all(tmp_path):
    said = no_engine(record_session(None, None, engine=StandInEngine))
    assert said == (
        "recording is not available: no take can be planned for this run: this run has "
        "no rig file, so there is nothing to say which ports a take records"
    )


def test_no_config_to_carry(duo, tmp_path):
    rig_path, _, machine_path = duo
    said = no_engine(record_session(rig_path, None, machine_file=machine_path,
                                    engine=StandInEngine))
    assert said.endswith(
        "this run names no config Sushi loaded, which every take carries")


def test_a_config_with_no_sample_rate(duo, tmp_path):
    rig_path, config_path, machine_path = duo
    config = json.loads(config_path.read_text())
    del config["host_config"]["samplerate"]
    config_path.write_text(json.dumps(config))
    said = no_engine(session_for(duo, tmp_path))
    assert said.endswith(f"{config_path} states no sample rate (host_config.samplerate is None)")


def test_a_machine_file_that_is_not_there(duo, tmp_path):
    rig_path, config_path, _ = duo
    said = no_engine(session_for((rig_path, config_path, tmp_path / "gone.yaml"), tmp_path))
    assert said.startswith("recording is not available: no take can be planned for this "
                           "run: the machine file names the dry taps, and cannot read "
                           "machine file")


def test_a_plan_problem_is_named(duo, tmp_path):
    rig_path, config_path, _ = duo
    odd = write(tmp_path / "odd.yaml", MACHINE.replace("keys-in", "piano-in"))
    said = no_engine(session_for((rig_path, config_path, odd), tmp_path))
    assert said == (
        "recording is not available: no take can be planned for this run: channel "
        "'keys' plays from 'keys-in', which the machine file gives no ports, so it has "
        "no dry tap"
    )


def test_an_engine_that_cannot_be_made_is_named(duo, tmp_path):
    def broken(rate, quantum):
        raise RuntimeError("no libjack today")

    said = no_engine(session_for(duo, tmp_path, engine=broken))
    assert said == "recording is not available: the capture engine could not be made: no libjack today"


def test_nothing_unexpected_stops_a_session_being_made(duo, tmp_path, monkeypatch):
    def explode(*a, **k):
        raise KeyError("surprise")

    monkeypatch.setattr(transport, "rig_stems", explode)
    said = no_engine(session_for(duo, tmp_path))
    assert said == ("recording is not available: no take can be planned for this run: "
                    "unexpected error: 'surprise'")


def test_record_on_a_refused_run_says_the_reason():
    """What the recorder answers RECORD with on a run it cannot plan a take
    for: the session's own sentence, and nothing started."""
    refused = NoEngine("no take can be planned for this run: because")
    with pytest.raises(TransportError) as said:
        refused.start("riff-idea")
    assert str(said.value) == "recording is not available: no take can be planned for this run: because"
    assert NoEngine().message == NoEngine.MESSAGE


def test_a_session_names_an_unnamed_take_for_its_rig_file(duo, tmp_path):
    """#134 on `record_session`'s path, which the recorder plans each take
    by: the default comes from the rig file it was given and its takes
    folder, by the rule the agent's takes are named by (`take.next_name`)."""
    session = session_for(duo, tmp_path)
    now = datetime(2026, 11, 12, 21, 0)
    assert session.default_name(now) == "duo-2026-11-12-take-01"
    (tmp_path / "takes" / "duo-2026-11-12-take-01").mkdir(parents=True)
    (tmp_path / "takes" / "_archive" / "duo-2026-11-12-take-04").mkdir(parents=True)
    assert session.default_name(now) == "duo-2026-11-12-take-05"
    assert session.default_name(now) == take_module.next_name(tmp_path / "takes", "duo", now)


def test_a_run_without_an_amp_records_none(duo, tmp_path):
    session = session_for(duo, tmp_path)
    assert "_amp" not in session.amend_config({"_amp": {"model": "stale.nam"}})


def test_a_take_of_channel_amps_carries_each_as_it_played_and_the_rest_as_compiled(duo, tmp_path):
    """#128 part 5: each named channel's `_amps` entry gets the model it
    plays and the values last sent (one never sent, the plugin's default);
    a channel not named is kept as compiled, and nothing of the shared amp's
    is written or taken out."""
    from sushi_rig.amp import DEFAULTS

    session = session_for(duo, tmp_path,
                          channel_amps={"a": {"model": "amp/models/New.nam", "parameters": {"Output Lvl": 2.0}}})
    compiled = {"_amps": [{"channel": "a", "model": "amp/models/A.nam", "parameters": {"Output Lvl": 6.0}},
                          {"channel": "b", "model": "amp/models/B.nam", "parameters": {"Input Lvl": 1.0}}],
                "_amp_dry": []}
    carried = session.amend_config(compiled)
    a, b = carried["_amps"]
    assert a["model"] == "amp/models/New.nam"
    assert a["parameters"] == {**{name: DEFAULTS[name] for name in DEFAULTS}, "Output Lvl": 2.0}
    assert b == {"channel": "b", "model": "amp/models/B.nam", "parameters": {"Input Lvl": 1.0}}
    assert "_amp" not in carried and carried["_amp_dry"] == []


def test_a_config_that_cannot_be_made_is_the_takes_own_refusal(duo, tmp_path):
    session = session_for(duo, tmp_path)

    def broken(config):
        raise KeyError("Input Lvl")

    session.amend_config = broken
    with pytest.raises(TransportError) as refused:
        session.start(session.default_name(datetime(2026, 11, 12, 21, 0)))
    said = str(refused.value)
    assert said.startswith("cannot record duo-2026-11-12-take-01: ")
    assert said.endswith("the config it would carry could not be made (KeyError: 'Input Lvl')")
    assert not (tmp_path / "takes").exists()


def test_a_config_at_another_rate_is_refused_when_planned(duo, tmp_path):
    from sushi_rig.rig import RATE

    rig_path, config_path, machine_path = duo
    config = json.loads(config_path.read_text())
    config["host_config"]["samplerate"] = 44100
    config_path.write_text(json.dumps(config))
    said = no_engine(session_for(duo, tmp_path))
    assert said.endswith(
        f"{config_path} runs at 44100 Hz, but the rig runs PipeWire at {RATE} Hz, so a "
        "take could not be captured at the rate it would declare")


# --------------------------------------------------------------------------- #
# A whole take, through the session the recorder would run
# --------------------------------------------------------------------------- #

class Pushing:
    """Pushes forty blocks whose columns are the plan's, a different level on
    each, as the capture engine would from PipeWire's ports."""

    def __init__(self, rate, quantum):
        self.quantum = quantum

    def start(self, stems, push):
        np = pytest.importorskip("numpy")
        columns = sum(n for _, n in stems)
        block = np.tile(np.arange(1, columns + 1, dtype=np.float32) / 20, (self.quantum, 1))
        for _ in range(40):
            push(block)

    def stop(self):
        return None


def record(session, name):
    assert session.start(name) == f"recording {name}"
    said = session.stop()
    assert said.startswith(f"recorded {name}"), said


def test_a_take_of_the_planned_stems_checks_clean(tmp_path, monkeypatch):
    """Real folder, real recorder, real stems, and the real capture engine,
    over guitar_vocal on this machine's file and the ports JACK listed on the
    rig: only JACK itself stands in (`jack_fake.py`, whose aliases are a
    guess) and the live graph is the rig's captured `pw-dump`. The machine
    file's `Audient iD14:capture_AUX0` is not a JACK name, `Audient iD14
    Multichannel:capture_AUX0` is, and the take must link the second for the
    first: the plan names it so off the graph, the one resolver (#217). The stand-in this replaced pushed blocks
    without asking which ports, and so passed while the rig could not record
    at all (2026-11-02)."""
    np = pytest.importorskip("numpy")
    import yaml

    from sushi_rig.take import check_take, load_take, wav_info
    from jack_fake import ALIAS, JACK_NAME, JACK_PORTS, FakeJack
    from sushi_rig.rig import QUANTUM

    assert ALIAS not in JACK_PORTS, "the two spellings differ, as they did on the rig"
    levels = {port: (i + 1) / 40 for i, port in enumerate(JACK_PORTS)}
    jack = FakeJack(levels=levels, blocksize=QUANTUM)  # the graph granting what the rig asks
    jack.install(monkeypatch)
    from sushi_rig.patchbay import jack_port_names

    monkeypatch.setattr(transport, "_live_jack_names", lambda: jack_port_names(CAPTURED, "out"))
    config = config_of(load_rig(GUITAR_VOCAL))
    config_path = write(tmp_path / "run" / "guitar_vocal.json", json.dumps(config))
    session = record_session(
        GUITAR_VOCAL, config_path, machine_file=THIS_MACHINE, takes_dir=tmp_path / "takes", root=tmp_path,
        engine=lambda rate, quantum: capture.CaptureEngine(
            rate, quantum, settle_s=0.0, link_retry_s=0.0))
    assert session.start("first-idea") == "recording first-idea"
    for _ in range(40):
        jack.clients[-1].process(QUANTUM)
    said = session.stop()
    assert said.startswith("recorded first-idea"), said
    folder = tmp_path / "takes" / "first-idea"
    take = load_take(folder)
    assert check_take(take) == [] and take.complete
    meta = yaml.safe_load((folder / "take.yaml").read_text())
    assert {s["file"]: s["port"] for s in meta["stems"]}["guitar-dry.wav"] == JACK_NAME, \
        "named as the plan resolved it, which is as JACK names it"
    assert meta["capture"]["engine"]["sources"]["guitar-dry.wav"] == JACK_NAME, "linked as JACK names it"
    from sushi_rig.signals import read_wav

    dry = read_wav(folder / "guitar-dry.wav").samples
    assert np.allclose(dry, levels[JACK_NAME]), "the dry stem holds the guitar's port, not silence"
    assert wav_info(folder / "master.wav").frames == 40 * QUANTUM


def test_a_shared_dry_tap_makes_a_take_that_checks_clean(tmp_path):
    """`take check` accepts a dry stem named for one of its rig's inputs."""
    pytest.importorskip("numpy")
    from sushi_rig.take import check_take, load_take

    rig_path = write(tmp_path / "config" / "rigs" / "blend.yaml", BLEND)
    config_path = write(tmp_path / "run" / "blend.json", json.dumps(config_of(load_rig(rig_path))))
    paths = (rig_path, config_path, write(tmp_path / "machines" / "box.yaml", MACHINE))
    record(session_for(paths, tmp_path, engine=Pushing), "blend-idea")
    folder = tmp_path / "takes" / "blend-idea"
    assert (folder / "guitar-in-dry.wav").is_file()
    assert check_take(load_take(folder)) == []


def test_a_stereo_channel_on_a_mono_to_stereo_role_makes_a_take_that_checks_clean(tmp_path):
    """#279: the take of such a plan has a one-channel dry stem, listed as the
    plan made it, and `take check` finds nothing wrong with it."""
    pytest.importorskip("numpy")
    import yaml

    from sushi_rig.take import check_take, load_take, wav_info

    rig_path = write(tmp_path / "config" / "rigs" / "duo.yaml", STEREO_GUITAR)
    config_path = write(tmp_path / "run" / "duo.json", json.dumps(config_of(load_rig(rig_path))))
    paths = (rig_path, config_path, write(tmp_path / "machines" / "box.yaml", MACHINE))
    record(session_for(paths, tmp_path, engine=Pushing), "stereo-idea")
    folder = tmp_path / "takes" / "stereo-idea"
    assert wav_info(folder / "guitar-dry.wav").channels == 1
    assert wav_info(folder / "guitar.wav").channels == 2
    listed = yaml.safe_load((folder / "take.yaml").read_text())["stems"]
    assert {s["file"]: s["port"] for s in listed}["guitar-dry.wav"] == "iface:capture_AUX0"
    assert check_take(load_take(folder)) == []


def test_the_rig_file_and_library_are_read_at_each_record(duo, tmp_path, monkeypatch):
    """A SAVE rewrites the rig file and a commit moves the library while the
    rig runs; each take says where they were when it was made."""
    pytest.importorskip("numpy")
    commits = iter(["aaa", "bbb"])
    monkeypatch.setattr(transport, "library_state",
                        lambda root: {"commit": next(commits), "dirty": False})
    session = session_for(duo, tmp_path, engine=Pushing)
    record(session, "before")
    saved = TWO_CHANNELS.replace("name: duo", "name: duo\ndescription: saved since")
    duo[0].write_text(saved)
    record(session, "after")
    takes = tmp_path / "takes"
    assert (takes / "before" / "rig.yaml").read_text() == TWO_CHANNELS
    assert (takes / "after" / "rig.yaml").read_text() == saved
    import yaml

    assert yaml.safe_load((takes / "before" / "take.yaml").read_text())["library"]["commit"] == "aaa"
    assert yaml.safe_load((takes / "after" / "take.yaml").read_text())["library"]["commit"] == "bbb"
