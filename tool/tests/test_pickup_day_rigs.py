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


# Part 5's commands for plugin-ports.txt, as the doc gives them, run through
# bash with a temporary HOME (#483's re-reviews): the count, then the newline
# check, a fresh copy and the append when it is 0; at 3, a resumed day, the
# check that the copy is there; and the put-back from that copy.
NEWLINE = '[ ! -s ~/Sushi/plugin-ports.txt ] || [ -z "$(tail -c1 ~/Sushi/plugin-ports.txt)" ]'
BACKUP = "mkdir -p ~/midi-spike && cp -p ~/Sushi/plugin-ports.txt ~/midi-spike/plugin-ports.txt.before"
APPEND = "cat ~/Sushi/tool/spikes/synth_pick/day-ports.txt >> ~/Sushi/plugin-ports.txt"
RESUMED = "test -f ~/midi-spike/plugin-ports.txt.before"
COMPARE = "diff ~/midi-spike/plugin-ports.txt.before ~/Sushi/plugin-ports.txt"
RESTORE = "cp -p ~/midi-spike/plugin-ports.txt.before ~/Sushi/plugin-ports.txt"
REMOVE = "rm ~/midi-spike/plugin-ports.txt.before"
COMMITTED_TABLE = (ROOT / stereo.PORTS_FILE).read_bytes()


@pytest.mark.parametrize("command", [DUPLICATES, NEWLINE, BACKUP, APPEND, RESUMED, COMPARE, RESTORE, REMOVE])
def test_the_commands_run_here_are_the_ones_the_doc_gives(command):
    assert f"`{command}`" in PICKUP_DAY.read_text()


def test_part_5_runs_them_in_the_reviewed_order():
    """The count, the newline check, the copy, the append, the count again:
    a copy taken before a stop for the newline would be stale once Sonny
    fixed it."""
    text = PICKUP_DAY.read_text()
    part = text[text.index("Then, when the count was 0, go ahead without asking"):]
    at = [part.index(f"`{command}`") for command in (NEWLINE, BACKUP, APPEND)]
    assert at == sorted(at)
    assert part.index("Count again", at[-1]) > at[-1]


def bash(home: Path, command: str) -> subprocess.CompletedProcess:
    return subprocess.run(["bash", "-c", command], env={**os.environ, "HOME": str(home)},
                          capture_output=True, text=True, timeout=30)


def a_laptop(home: Path, table: bytes) -> Path:
    spike = home / "Sushi" / "tool" / "spikes" / "synth_pick"
    spike.mkdir(parents=True)
    (spike / "day-ports.txt").write_bytes(DAY_PORTS.read_bytes())
    ports = home / "Sushi" / stereo.PORTS_FILE
    ports.write_bytes(table)
    return ports


def count(home: Path) -> str:
    return bash(home, DUPLICATES).stdout.strip()


def a_day(home: Path) -> str:
    """Part 5 as the doc orders it, as far as it goes: what it ended on."""
    found = count(home)
    if found == "3":
        return "resumed" if bash(home, RESUMED).returncode == 0 else "stopped: no copy to restore from"
    assert found == "0", found
    if bash(home, NEWLINE).returncode != 0:
        return "stopped: no final newline"
    assert bash(home, BACKUP).returncode == 0
    assert bash(home, APPEND).returncode == 0
    assert count(home) == "3"
    return "appended"


def put_back(home: Path) -> None:
    assert bash(home, COMPARE).returncode == 1  # the day's lines, which putting it back undoes
    assert bash(home, RESTORE).returncode == 0
    assert bash(home, REMOVE).returncode == 0
    assert not (home / "midi-spike" / "plugin-ports.txt.before").exists()


@pytest.mark.parametrize("table", [
    pytest.param(COMMITTED_TABLE, id="clean"),
    pytest.param(COMMITTED_TABLE + b"2 2 urn:example:an-edit-not-committed\n", id="an-uncommitted-edit"),
    pytest.param(COMMITTED_TABLE.replace(b"\n", b"\r\n"), id="crlf"),
    pytest.param(b"", id="empty"),
])
def test_day_1_appends_and_putting_it_back_restores_the_file_byte_for_byte(table, tmp_path):
    ports = a_laptop(tmp_path, table)
    assert a_day(tmp_path) == "appended"
    assert set(stereo.read_ports(DAY_PORTS.read_text())) <= set(stereo.read_ports(ports.read_bytes().decode()))
    put_back(tmp_path)
    assert ports.read_bytes() == table


def test_an_edit_between_days_is_kept_by_day_2s_put_back(tmp_path):
    """Day 1 appended and put back; Sonny edits; day 2 starts at 0 and takes
    a fresh copy, so its put-back keeps the edit."""
    ports = a_laptop(tmp_path, COMMITTED_TABLE)
    assert a_day(tmp_path) == "appended"
    put_back(tmp_path)
    edited = COMMITTED_TABLE + b"2 2 urn:example:an-edit-between-days\n"
    ports.write_bytes(edited)
    assert a_day(tmp_path) == "appended"
    put_back(tmp_path)
    assert ports.read_bytes() == edited


def test_a_stop_for_the_newline_then_sonnys_fix_is_kept_by_the_put_back(tmp_path):
    unfixed = COMMITTED_TABLE + b"2 2 urn:example:no-newline-after-me"
    ports = a_laptop(tmp_path, unfixed)
    assert a_day(tmp_path) == "stopped: no final newline"
    assert ports.read_bytes() == unfixed
    assert not (tmp_path / "midi-spike" / "plugin-ports.txt.before").exists()
    fixed = unfixed + b"\n"
    ports.write_bytes(fixed)
    assert a_day(tmp_path) == "appended"
    put_back(tmp_path)
    assert ports.read_bytes() == fixed


def test_a_resumed_day_puts_it_back_from_day_1s_copy(tmp_path):
    first = COMMITTED_TABLE + b"2 2 urn:example:an-edit-from-before\n"
    ports = a_laptop(tmp_path, first)
    assert a_day(tmp_path) == "appended"
    appended_once = ports.read_bytes()
    assert a_day(tmp_path) == "resumed"
    assert ports.read_bytes() == appended_once  # no second append
    assert (tmp_path / "midi-spike" / "plugin-ports.txt.before").read_bytes() == first
    put_back(tmp_path)
    assert ports.read_bytes() == first


def test_a_resumed_day_with_no_copy_stops(tmp_path):
    ports = a_laptop(tmp_path, COMMITTED_TABLE + DAY_PORTS.read_bytes())
    assert a_day(tmp_path) == "stopped: no copy to restore from"
    assert ports.read_bytes() == COMMITTED_TABLE + DAY_PORTS.read_bytes()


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
