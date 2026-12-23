"""machines/loopback-test.yaml, the loopback test's machine file: the rig's
inputs are tones from `stereo_check.py tones`, the interface's own outputs
are the monitors.

Two things the live run of 8 Dec 2026 found (its Step 3): a rig whose
`midi:` names the FBV was refused, the file describing only the MPD218; and
`up` refuses any rig while the tones are not running, since the guitar's
port is a tone's. The first is the file's to fix (the FBV, copied from the
laptop's own file); the second is the order of the steps: the tones first.
"""

from __future__ import annotations

import json
import textwrap
from pathlib import Path

import pytest
from rig_fixtures import FROZEN_LAPTOP, FROZEN_LOOPBACK

from sushi_rig import rig
from sushi_rig.machine import MachineSpec
from sushi_rig.paths import checkout_root

MACHINES = checkout_root() / "machines"
LOOPBACK = MACHINES / "loopback-test.yaml"
# The loopback file frozen with the tests (rig_fixtures.FROZEN_LOOPBACK),
# whose cases gate, and machines/ as it is, the machines' own set-up, whose
# cases are `rig_setup` and run in the non-blocking job (Sonny's decision,
# 22 Dec 2026; the frozen half, review of #399).
LOOPBACKS = [pytest.param(FROZEN_LOOPBACK, id="frozen"),
             pytest.param(LOOPBACK, id="live", marks=pytest.mark.rig_setup)]
CAPTURED_DUMP = (Path(__file__).parent / "fixtures" / "pw-dump-rig.json").read_text()

# A rig on the guitar's input whose `midi:` names the FBV's controls.
FBV_RIG = textwrap.dedent("""\
    kind: rig
    schema_version: 1
    name: pedal
    channels:
    - {name: guitar, input: guitar-in, width: mono, chain: []}
    master: {output: monitor-out, chain: []}
    midi:
      controller: fbv
      controls:
      - {control: pedal, volume: guitar}
    """)


def with_tones(dump: str) -> str:
    """The captured graph, with `stereo_check.py tones`' two JACK clients in
    it as pw-jack shows one: a node and its one output port, `output_MONO`."""
    objects = json.loads(dump)
    for number, name in enumerate(("stereo-check-guitar", "stereo-check-vocal")):
        node_id, port_id = 9000 + 2 * number, 9001 + 2 * number
        objects.append({"id": node_id, "type": "PipeWire:Interface:Node", "info": {"props": {
            "client.api": "jack", "node.name": name, "node.description": name, "object.id": node_id,
            "media.type": "Audio"}}})
        objects.append({"id": port_id, "type": "PipeWire:Interface:Port", "info": {"props": {
            "node.id": node_id, "object.id": port_id, "port.alias": f"{name}:output_MONO",
            "port.name": "output_MONO", "port.direction": "out", "port.id": 0,
            "object.path": f"{name}:output_0", "format.dsp": "32 bit float mono audio"}}})
    return json.dumps(objects)


@pytest.fixture
def checkout(tmp_path):
    root = tmp_path / "checkout"
    (root / "config" / "rigs").mkdir(parents=True)
    (root / "config" / "rigs" / "pedal.yaml").write_text(FBV_RIG)
    return root


@pytest.mark.parametrize("loopback_file, others", [
    pytest.param(FROZEN_LOOPBACK, [FROZEN_LAPTOP], id="frozen"),
    pytest.param(LOOPBACK, None, id="live", marks=pytest.mark.rig_setup)])
def test_the_loopback_file_describes_the_fbv_as_the_laptop_does(loopback_file, others):
    """Copied, not rewritten: every committed machine file that describes the
    FBV describes it the same, control for control. (`frozen`: the two
    frozen copies; `live`: every file of machines/ as it is.)"""
    loopback = MachineSpec.load(loopback_file)
    assert loopback.validate() == []
    assert set(loopback.controllers) == {"mpd218", "fbv"}
    if others is None:
        others = [path for path in sorted(MACHINES.glob("*.yaml")) if path != LOOPBACK]
    others = [MachineSpec.load(path) for path in others]
    with_fbv = [spec for spec in others if "fbv" in (spec.controllers or {})]
    assert with_fbv, "a committed machine file describes the FBV to copy from"
    for spec in with_fbv:
        assert loopback.controller("fbv") == spec.controller("fbv")


@pytest.mark.parametrize("loopback_file", LOOPBACKS)
def test_a_rig_naming_the_fbv_wires_on_the_loopback_file_with_the_tones_running(checkout, tmp_path, loopback_file):
    out = rig.prepare_rig("pedal", checkout, tmp_path / "run", machine_file=loopback_file,
                          dump=with_tones(CAPTURED_DUMP))
    patchbay = out["patchbay"].read_text()
    assert "stereo-check-guitar:output_MONO" in patchbay and "Audient iD14:playback_FL" in patchbay
    assert "Audient iD14:capture" not in patchbay, "the interface's inputs feed nothing but the test's recorder"
    compiled = json.loads(out["config"].read_text())
    assert [(b["control"], b["cc"], b["heel"]) for b in compiled["_midi_agent"]] == [("pedal", 7, 20)], (
        "the FBV's pedal, on the CC and heel the machine file gives it")
    assert out["warnings"] == []


@pytest.mark.parametrize("loopback_file", LOOPBACKS)
def test_without_the_tones_the_start_is_refused_naming_the_tones_port(checkout, tmp_path, loopback_file):
    """Step 3's order: `stereo_check.py tones &` before `sushi-rig up`.
    Without the tones there is no guitar port, and nothing starts."""
    with pytest.raises(rig.RigError, match=r"no live port with alias 'stereo-check-guitar:output_MONO'"):
        rig.prepare_rig("pedal", checkout, tmp_path / "run", machine_file=loopback_file, dump=CAPTURED_DUMP)
