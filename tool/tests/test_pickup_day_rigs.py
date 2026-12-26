"""Pickup day's rigs compile before the day (docs/design/pickup-day.md).

Part 5's synth rigs, and step 16's, are written on the laptop on the day and
checked with the agent's `/layout/check` before they start. Until 26 Dec two
of the three synths could not get past it: string-machine's synth and the
spike's plucked string were in no line of `plugin-ports.txt`, and ksvoice,
which has an audio input, is refused at the head of a synth channel (#286).
The day now builds ksvoice-midi, which has no audio input, and appends
`tool/spikes/synth_pick/day-ports.txt` to the rig's table. Here each rig the
steps describe goes through `iosetup.check_layout`, the check `/layout/check`
runs. The rigs are built as Part 5 says: clean.yaml's board channel and its
shared amp, from a copy frozen on 26 Dec (rig_fixtures.FROZEN_PICKUP_DAY_CLEAN), then
the synth channels, at -18 dB, with the FBV's pedal on the
first one's volume. They are checked against a machine with a pickup in mono
mode, with that table and with no bundle built. So CI says so before the day
if a step would stop at the layout check. Whether the live clean.yaml is
still the frozen one is a `rig_setup` test, since the live file is Sonny's.

What this does not show: that Sushi loads them, or that anything plays.
string-machine's counts (0 in, 2 out) were read from its upstream
DistrhoPluginInfo.h at 7050cb1 on 26 Dec, not from a bundle. CI has no
string-machine source to read them from again, so the day checks probe's
`audio` line against them.
"""

from __future__ import annotations

import copy
import os
import re
import subprocess
from pathlib import Path

import pytest
import yaml

from rig_fixtures import COMMITTED, FROZEN_PICKUP_DAY_CLEAN, FROZEN_SYNTH_MACHINE
from sushi_rig import iosetup, stereo
from sushi_rig.paths import checkout_root

ROOT = checkout_root()
SPIKE = ROOT / "tool" / "spikes" / "synth_pick"
DAY_PORTS = SPIKE / "day-ports.txt"
PICKUP_DAY = ROOT / "docs" / "design" / "pickup-day.md"

STRING_MACHINE = "http://jpcima.sdf1.org/lv2/string-machine-mk2"
CHORUS = "http://jpcima.sdf1.org/lv2/string-machine-chorus"
KSVOICE_MIDI = "urn:sushi-rig:spike:ksvoice-midi"
KSVOICE = "urn:sushi-rig:spike:ksvoice"
JX10 = "http://drobilla.net/plugins/mda/JX10"
NOT_LISTED = "is not in plugin-ports.txt"


def appended() -> str:
    """The rig's table as `cat day-ports.txt >> plugin-ports.txt` leaves it."""
    return (ROOT / stereo.PORTS_FILE).read_text() + DAY_PORTS.read_text()


@pytest.fixture
def day(monkeypatch):
    """The compiler reads the table as the day leaves it."""
    table = stereo.read_ports(appended())
    monkeypatch.setattr(stereo, "load_ports", lambda root: table)
    return table


def synth(name: str, uri: str, midi_channels: list[int] | None = None, **parameters) -> dict:
    channel = {"name": name, "input": "midi", "device": "pickup", "level": -18.0,
               "chain": [{"name": f"{name}_synth", "uri": uri, **({"parameters": parameters} if parameters else {})}]}
    if midi_channels is not None:
        channel["midi_channels"] = midi_channels
    return channel


def rig(name: str, *synths: dict, guitar_chain_add: list[dict] = ()) -> dict:
    """A pickup-day rig as Part 5 says to write it."""
    clean = yaml.safe_load(FROZEN_PICKUP_DAY_CLEAN.read_text())
    board = copy.deepcopy(next(c for c in clean["channels"] if c["name"] == "board"))
    board["chain"] = board["chain"] + list(guitar_chain_add)
    raw = {"kind": "rig", "schema_version": 1, "name": f"pickup-day-{name}", "amp": clean["amp"],
           "channels": [board, *synths], "master": clean["master"]}
    if synths:
        raw["midi"] = {"controller": "fbv", "controls": [{"control": "pedal", "volume": synths[0]["name"]}]}
    return raw


# Each rig of Part 5 (steps 12 to 15) and step 16's, by step
RIGS = {
    "12-string-machine": rig("string-machine", synth("strings", STRING_MACHINE)),
    "13-ksvoice-midi": rig("ksvoice", synth("pluck", KSVOICE_MIDI, bend_range=2.0)),
    "14-jx10": rig("jx10", synth("poly", JX10)),
    # high E to low E on MIDI channels 0 to 5, as the machine file counts them
    "15-split": rig("split", synth("strings", STRING_MACHINE, [0, 1, 2, 3]), synth("poly", JX10, [4, 5])),
    "16-ksvoice-on-the-guitar": rig("ksvoice-guitar", guitar_chain_add=[
        {"name": "pluck", "uri": KSVOICE, "parameters": {"input": 1.0}}]),
}


def check(raw: dict, tmp_path: Path) -> dict:
    return iosetup.check_layout(raw, FROZEN_SYNTH_MACHINE.read_text(), ROOT, tmp_path)


def test_the_days_lines_append_to_the_table_as_three_new_plugins():
    """A URI listed twice makes every compile refuse, so none of the day's may
    be in the committed table. If one is ever added there, the day's file and
    step must lose it."""
    committed = stereo.read_ports((ROOT / stereo.PORTS_FILE).read_text())
    lines = stereo.read_ports(DAY_PORTS.read_text())
    assert sorted(lines) == sorted([STRING_MACHINE, KSVOICE_MIDI, KSVOICE])
    assert set(lines) & set(committed) == set()
    assert stereo.read_ports(appended()) == {**committed, **lines}


def test_the_days_lines_are_the_ones_the_step_says_to_append():
    text = PICKUP_DAY.read_text()
    assert "cat ~/Sushi/tool/spikes/synth_pick/day-ports.txt >> ~/Sushi/plugin-ports.txt" in text
    for uri, ports in stereo.read_ports(DAY_PORTS.read_text()).items():
        assert f"`{ports.inputs} {ports.outputs} {uri}`" in text, uri


def ttl_ports(path: Path) -> tuple[str, stereo.Ports]:
    """The URI a spike TTL describes, and its audio inputs and outputs."""
    text = path.read_text()
    uri = re.search(r"^<([^>]+)>\s*$", text, re.M).group(1)
    audio = re.findall(r"lv2:AudioPort,\s*lv2:(Input|Output)Port", text)
    return uri, stereo.Ports(audio.count("Input"), audio.count("Output"))


@pytest.mark.parametrize("ttl", ["ksvoice.ttl", "ksvoice-midi.ttl"])
def test_ksvoices_lines_are_what_its_turtle_declares(ttl):
    uri, ports = ttl_ports(SPIKE / ttl)
    assert stereo.read_ports(DAY_PORTS.read_text())[uri] == ports


def test_ksvoice_midi_is_ksvoice_built_with_no_audio_input():
    source = (SPIKE / "ksvoice.c").read_text()
    midi_only = source[source.index("#ifdef KS_MIDI_ONLY"):source.index("#endif")]
    assert f'#define KS_URI "{KSVOICE_MIDI}"' in midi_only
    assert '"ksvoice-midi ksvoice.c -DKS_MIDI_ONLY"' in (SPIKE / "build.sh").read_text()
    assert ttl_ports(SPIKE / "ksvoice-midi.ttl") == (KSVOICE_MIDI, stereo.Ports(0, 1))


def test_string_machines_line_is_the_synth_not_its_chorus():
    """Its counts were read from upstream (the module's docstring). The URI
    is the one #166's and #289's renders loaded as string-machine's synth.
    The chorus is a different plugin, with its own committed line."""
    lines = stereo.read_ports(DAY_PORTS.read_text())
    assert lines[STRING_MACHINE] == stereo.Ports(0, 2)
    assert f'"{STRING_MACHINE}"' in (SPIKE / "pick.py").read_text()
    assert stereo.read_ports((ROOT / stereo.PORTS_FILE).read_text())[CHORUS] == stereo.Ports(1, 2)


@pytest.mark.parametrize("step", RIGS)
def test_each_pickup_day_rig_passes_the_layout_check(step, day, tmp_path):
    laid = check(RIGS[step], tmp_path)
    assert laid["ok"], laid["refused"]
    tracks = {t["name"]: t["inputs"] for t in laid["layout"]["tracks"]}
    for channel in RIGS[step]["channels"]:
        if channel.get("input") == "midi":
            assert tracks[channel["name"]] == [], f"{channel['name']} takes one of Sushi's inputs"


@pytest.mark.parametrize("step", ["12-string-machine", "13-ksvoice-midi", "15-split", "16-ksvoice-on-the-guitar"])
def test_without_the_days_lines_those_rigs_stop_at_the_layout_check(step, tmp_path):
    """What the day's lines are for: on the committed table alone each of
    these is refused, naming the plugin it lacks."""
    laid = check(RIGS[step], tmp_path)
    assert not laid["ok"]
    assert any(NOT_LISTED in line for line in laid["refused"]), laid["refused"]


def test_jx10s_rig_needs_none_of_the_days_lines(tmp_path):
    laid = check(RIGS["14-jx10"], tmp_path)
    assert laid["ok"], laid["refused"]


def test_ksvoice_with_its_audio_input_is_still_refused_at_the_head_of_a_synth_channel(day, tmp_path):
    """#286's rule holds with the day's lines in: a synth channel leads with
    a synth, a plugin with no audio input, so ksvoice itself stays step 16's."""
    laid = check(rig("ksvoice-audio", synth("pluck", KSVOICE)), tmp_path)
    assert not laid["ok"]
    assert any("starts with its synth" in line and KSVOICE in line for line in laid["refused"]), laid["refused"]


@pytest.mark.rig_setup
def test_the_live_clean_is_still_the_copy_the_day_rigs_are_built_from():
    """Pickup day copies the live config/rigs/clean.yaml. If it has changed,
    freeze it again and check the rigs above against it."""
    assert (COMMITTED / "clean.yaml").read_bytes() == FROZEN_PICKUP_DAY_CLEAN.read_bytes()


DUPLICATES = "grep -c -E 'string-machine-mk2|spike:ksvoice' ~/Sushi/plugin-ports.txt"


def test_the_duplicate_check_counts_0_before_the_append_and_3_after():
    """The step's grep, as its regex reads the table: 0 means go on, and 3
    (with the writeup's record) means an earlier session appended them."""
    assert f"`{DUPLICATES}`" in PICKUP_DAY.read_text()
    pattern = re.compile(DUPLICATES.split("'")[1])

    def count(text):
        return sum(1 for line in text.splitlines() if pattern.search(line))

    assert count((ROOT / stereo.PORTS_FILE).read_text()) == 0
    assert count(appended()) == 3


def put_back_command() -> str:
    found = re.findall(r"`(python3 -c '[^']*')`", PICKUP_DAY.read_text())
    assert len(found) == 1, found
    return found[0]


def a_laptop(home: Path, table: str) -> Path:
    sushi = home / "Sushi"
    (sushi / "tool" / "spikes" / "synth_pick").mkdir(parents=True)
    (sushi / "tool" / "spikes" / "synth_pick" / "day-ports.txt").write_text(DAY_PORTS.read_text())
    (sushi / stereo.PORTS_FILE).write_text(table)
    return sushi / stereo.PORTS_FILE


def put_back(home: Path) -> subprocess.CompletedProcess:
    return subprocess.run(["bash", "-c", put_back_command()], env={**os.environ, "HOME": str(home)},
                          capture_output=True, text=True, timeout=30)


def test_the_put_back_takes_out_only_what_the_day_appended(tmp_path):
    """A table that already held an edit of Sonny's keeps it (#483's review, L2)."""
    own = (ROOT / stereo.PORTS_FILE).read_text() + "2 2 urn:example:an-edit-already-there\n"
    table = a_laptop(tmp_path, own + DAY_PORTS.read_text())
    done = put_back(tmp_path)
    assert done.returncode == 0, done.stderr
    assert table.read_text() == own


def test_the_put_back_stops_when_the_table_does_not_end_with_the_days_lines(tmp_path):
    moved = (ROOT / stereo.PORTS_FILE).read_text() + DAY_PORTS.read_text() + "2 2 urn:example:added-after\n"
    table = a_laptop(tmp_path, moved)
    done = put_back(tmp_path)
    assert done.returncode != 0
    assert "does not end with day-ports.txt" in done.stderr
    assert table.read_text() == moved


def test_step_1_checks_for_the_days_own_files():
    """A laptop on a master from before them stops at step 1 (#483's review, L1)."""
    text = PICKUP_DAY.read_text()
    assert ("`ls ~/Sushi/tool/spikes/synth_pick/day-ports.txt ~/Sushi/tool/spikes/synth_pick/ksvoice-midi.ttl`"
            in text)
    assert DAY_PORTS.is_file() and (SPIKE / "ksvoice-midi.ttl").is_file()


def test_step_15s_example_is_the_split_compiled_here():
    step = next(line for line in PICKUP_DAY.read_text().splitlines() if line.startswith("15. **A split by string.**"))
    example = re.search(r"`midi_channels: (\[[0-9, ]*\])` for string-machine and `(\[[0-9, ]*\])` for JX10", step)
    assert example, step
    split = {c["name"]: c["midi_channels"] for c in RIGS["15-split"]["channels"] if c.get("input") == "midi"}
    assert [yaml.safe_load(example.group(1)), yaml.safe_load(example.group(2))] == [split["strings"], split["poly"]]
