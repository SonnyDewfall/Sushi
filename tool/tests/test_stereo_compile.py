"""The compiler's copy to stereo after a mono plugin (stereo.py), without a Sushi.

What these pin is the decisions: which plugins get a copy, from what table,
what is refused, and that the copy stays invisible and attached -- to the rig
file, SAVE, the live diff, a move, an add, a remove, a bypass and undo. What
it sounds like is measured in CI's container (test_stereo.py); the live
calls that make a copy are not run against a live Sushi anywhere.
"""

from __future__ import annotations

import copy
from pathlib import Path

import pytest
import yaml

from sushi_rig import rigfile, stereo
from sushi_rig.agent import (
    AddRequest, AgentError, Conflict, add_request, chain_after_move, check_add, check_bypass,
    check_remove, check_undo_move, StaleUndo,
)
from sushi_rig.library import build_library
from sushi_rig.live import decide_move, protected_processor
from sushi_rig.plugins import read_manifest
from sushi_rig.stereo import COPY_UID, Ports

ROOT = Path(__file__).resolve().parents[2]
COMP = "http://guitarix.sourceforge.net/plugins/gx_compressor#_compressor"
TS9 = "http://guitarix.sourceforge.net/plugins/gxts9#ts9sim"
EQ = "http://distrho.sf.net/plugins/3BandEQ"
DELAY = "http://drobilla.net/plugins/mda/Delay"


def rig(chain, master=(), name="board"):
    return {
        "kind": "rig", "schema_version": 1, "name": "r",
        "channels": [{"name": name, "input": "guitar-in", "width": "mono", "chain": list(chain)}],
        "master": {"output": "monitor-out", "chain": list(master)},
    }


def chains_of(config):
    return {t["name"]: [p["name"] for p in t["plugins"]] for t in config["tracks"]}


# --------------------------------------------------------------------------- #
# The table
# --------------------------------------------------------------------------- #

def test_the_committed_table_reads_and_covers_the_manifest_but_the_amp():
    table = stereo.load_ports(ROOT)
    manifest = read_manifest((ROOT / "plugin-manifest.txt").read_text())
    assert set(manifest) - set(table) == {"http://github.com/mikeoliphant/neural-amp-modeler-lv2"}
    assert set(table) <= set(manifest)
    assert table[COMP] == Ports(1, 1) and table[EQ] == Ports(2, 2)


@pytest.mark.parametrize("text, problem", [
    ("1 1\n", "expected 'inputs outputs uri'"),
    ("one 1 urn:x\n", "expected 'inputs outputs uri'"),
    ("1 1 urn:x\n2 2 urn:x\n", "urn:x is listed twice"),
])
def test_a_malformed_table_is_refused_with_its_line(text, problem):
    with pytest.raises(stereo.PortsError, match=problem):
        stereo.read_ports("# a comment\n\n" + text)


# --------------------------------------------------------------------------- #
# The compiler
# --------------------------------------------------------------------------- #

def test_a_copy_follows_each_mono_plugin_and_no_stereo_one():
    config = rigfile.emit_rig(rigfile.parse_rig(rig(
        [{"name": "comp", "uri": COMP}, {"name": "eq", "uri": EQ}, {"name": "ts", "uri": TS9, "bypassed": True}],
        master=[{"name": "ceiling", "uri": TS9}],
    )))
    assert chains_of(config) == {
        "board": ["comp", "comp_to_stereo", "eq", "ts", "ts_to_stereo", "board_send"],
        # GxTuner is mono, on a track one channel wide that reaches no
        # output (#58): it needs no copy.
        "tuner": ["guitar_tuner"],
        "master": ["master_return", "ceiling", "ceiling_to_stereo", "master_limiter"],
    }
    copies = [p for t in config["tracks"] for p in t["plugins"] if p["name"].endswith("_to_stereo")]
    assert all(p == {"name": p["name"], "type": "internal", "uid": COPY_UID} for p in copies)
    assert not any(e["processor"].endswith("_to_stereo") for e in config["initial_state"]), \
        "the copy has nothing to set, and is never bypassed by the config"


@pytest.mark.parametrize("which", ["frozen", pytest.param("committed", marks=pytest.mark.rig_setup)])
def test_every_committed_guitar_chain_gets_its_copies(which):
    """Of the frozen rigs, which are known to hold both plugins
    (rig_fixtures.py); and, as `committed` (in the rigs job since 22 Dec,
    config/rigs/ being Sonny's and changing), of the rigs in config/rigs/
    as they are with the frozen ones, as this asked of them all before."""
    from rig_fixtures import FROZEN, compiled, valid_committed

    seen, without = set(), []
    for path in (valid_committed() if which == "committed" else []) + sorted(FROZEN.glob("*.yaml")):
        config = compiled(path)
        for track in config["tracks"]:
            names = [p["name"] for p in track["plugins"]]
            for plugin in track["plugins"]:
                if plugin.get("uri") in (COMP, TS9):
                    seen.add(plugin["uri"])
                    if names[names.index(plugin["name"]) + 1:][:1] != [plugin["name"] + "_to_stereo"]:
                        without.append(f"{path.name}: {plugin['name']}")
    assert without == [], "every rig is looked at before this fails"
    assert seen == {COMP, TS9}, "no rig holds the compressor and the overdrive, so this proved nothing"


@pytest.mark.parametrize("entry, problem", [
    ({"name": "x", "uri": "urn:not-in-the-table"}, "is not in plugin-ports.txt"),
    ({"name": "amp", "uri": "http://github.com/mikeoliphant/neural-amp-modeler-lv2"}, "runs in Carla"),
])
def test_a_plugin_the_compiler_cannot_place_is_refused_by_name(entry, problem):
    with pytest.raises(rigfile.RigFileError, match=problem) as caught:
        rigfile.emit_rig(rigfile.parse_rig(rig([entry])))
    assert repr(entry["name"]) in str(caught.value)


DETUNE = "http://guitarix.sourceforge.net/plugins/gx_detune_#_detune_"


@pytest.mark.parametrize("where", ["channel", "master"])
@pytest.mark.parametrize("bypassed", [False, True])
def test_a_rig_that_loads_gx_detune_is_refused_citing_423(where, bypassed):
    """#423: the plugin was removed. Refused by name and with why, bypassed
    or not, on a channel or the master, and not as a plugin missing from
    plugin-ports.txt, even with a table that lists it."""
    entry = {"name": "octave_up", "uri": DETUNE, "bypassed": bypassed}
    raw = rig([entry]) if where == "channel" else rig([], master=[entry])
    with pytest.raises(rigfile.RigFileError) as caught:
        rigfile.compile_rig(rigfile.parse_rig(raw), ports={DETUNE: Ports(1, 1)})
    said = str(caught.value)
    assert "plugin 'octave_up'" in said and DETUNE in said
    assert "removed from the rig (#423)" in said and "lv2-rubberband#livemono" in said
    assert "not in plugin-ports.txt" not in said


def test_the_removed_plugin_is_in_neither_the_manifest_nor_the_table():
    """Out of plugins/ too, then: `plugins assemble` takes the manifest."""
    assert DETUNE not in read_manifest((ROOT / "plugin-manifest.txt").read_text())
    assert DETUNE not in stereo.load_ports(ROOT)
    assert set(stereo.RETIRED_PLUGINS) == {DETUNE}


def test_a_plugin_with_no_audio_output_is_refused():
    with pytest.raises(rigfile.RigFileError, match="no audio output"):
        rigfile.compile_rig(rigfile.parse_rig(rig([{"name": "meter", "uri": "urn:meter"}])),
                            ports={"urn:meter": Ports(2, 0)})


def test_an_internal_plugin_is_left_as_written():
    spec, _ = rigfile.compile_rig(rigfile.parse_rig(rig([{"name": "g", "uid": "sushi.testing.gain",
                                                            "type": "internal"}])), ports={})
    assert [p.name for p in spec.tracks[0].plugins] == ["g", "board_send"]


@pytest.mark.parametrize("raw", [
    rig([{"name": "comp_to_stereo", "uri": EQ}]),
    rig([], name="lead_to_stereo"),
])
def test_the_copys_suffix_is_reserved(raw):
    with pytest.raises(rigfile.RigFileError, match="_to_stereo"):
        rigfile.compile_rig(rigfile.parse_rig(raw))


def test_a_captured_order_cannot_separate_a_plugin_from_its_copy():
    config = rigfile.emit_rig(
        rigfile.parse_rig(rig([{"name": "comp", "uri": COMP}, {"name": "eq", "uri": EQ}])),
        {"tracks": {"board": ["comp", "eq", "comp_to_stereo", "board_send"]},
         "processors": {"comp_to_stereo": {"bypassed": True, "parameters": {}}}},
    )
    assert chains_of(config)["board"] == ["comp", "comp_to_stereo", "eq", "board_send"]
    assert "comp_to_stereo" not in {e["processor"] for e in config["initial_state"]}


def test_a_save_writes_nothing_of_the_copies():
    raw = rig([{"name": "comp", "uri": COMP}, {"name": "eq", "uri": EQ}])
    captured = {
        "tracks": {"board": ["eq", "comp", "comp_to_stereo", "board_send"], "master": ["master_return"]},
        "processors": {"comp": {"bypassed": False, "parameters": {"RATIO": 0.5}},
                       "comp_to_stereo": {"bypassed": False, "parameters": {}},
                       "eq": {"bypassed": False, "parameters": {}}},
    }
    folded = rigfile.fold_state(copy.deepcopy(raw), captured)
    assert [e["name"] for e in folded["channels"][0]["chain"]] == ["eq", "comp"]
    assert "_to_stereo" not in yaml.safe_dump(folded)


def test_a_capture_naming_a_copy_of_nothing_the_rig_has_is_still_refused():
    raw = rig([{"name": "eq", "uri": EQ}])
    with pytest.raises(rigfile.RigFileError, match="ghost_to_stereo"):
        rigfile.fold_state(raw, {"processors": {"ghost_to_stereo": {}}})


# --------------------------------------------------------------------------- #
# Units, moves and undo
# --------------------------------------------------------------------------- #

CHAINS = {"board": ["comp", "comp_to_stereo", "eq", "ts", "ts_to_stereo", "board_send"]}
IDS = {"board": 1, "comp": 2, "comp_to_stereo": 3, "eq": 4, "ts": 5, "ts_to_stereo": 6, "board_send": 7}
UIDS = {"comp_to_stereo": COPY_UID, "ts_to_stereo": COPY_UID, "board_send": "sushi.testing.send"}


def test_a_chain_is_units_of_a_plugin_and_its_copy():
    assert stereo.units(CHAINS["board"], UIDS) == [
        ["comp", "comp_to_stereo"], ["eq"], ["ts", "ts_to_stereo"], ["board_send"]]
    assert stereo.units(["eq", "comp_to_stereo"]) == [["eq"], ["comp_to_stereo"]], \
        "a copy not after its plugin is not its unit"


@pytest.mark.parametrize("processor, direction, commands", [
    # Up past a plain neighbour: the unit, in order, in front of it.
    ("ts", -1, [(5, 1, 4, False), (6, 1, 4, False)]),
    # Up past a unit of two: in front of its head.
    ("eq", -1, [(4, 1, 2, False)]),
    # Down past a plain neighbour: the unit in front of what follows it.
    ("comp", 1, [(2, 1, 5, False), (3, 1, 5, False)]),
])
def test_a_move_takes_the_copy_with_its_plugin(processor, direction, commands):
    move = decide_move(CHAINS, IDS, processor, direction, UIDS)
    assert move.outcome == "planned"
    assert [move.command, *move.then] == commands


def test_a_move_past_a_neighbour_with_a_copy_steps_past_both():
    move = decide_move(CHAINS, IDS, "eq", 1, UIDS)
    assert [move.command, *move.then] == [(4, 1, 7, False)]
    assert chain_after_move(CHAINS["board"], "eq", "down") == [
        "comp", "comp_to_stereo", "ts", "ts_to_stereo", "eq", "board_send"]


@pytest.mark.parametrize("processor, direction, uids", [
    ("comp_to_stereo", 1, UIDS), ("comp_to_stereo", -1, {}), ("ts", 1, UIDS),
])
def test_a_copy_never_moves_alone_and_a_send_never_moves(processor, direction, uids):
    assert decide_move(CHAINS, IDS, processor, direction, uids).outcome == "protected"


def test_undo_of_a_move_knows_the_units():
    previous = CHAINS["board"]
    moved = chain_after_move(previous, "ts", "up")
    assert moved == ["comp", "comp_to_stereo", "ts", "ts_to_stereo", "eq", "board_send"]
    entry = {"op": "move", "args": {"processor": "ts", "direction": "up"}, "previous": previous}
    check_undo_move(entry, moved)
    with pytest.raises(StaleUndo):
        check_undo_move(entry, ["comp", "comp_to_stereo", "ts", "eq", "ts_to_stereo", "board_send"])
    assert chain_after_move(moved, "ts", "down") == previous


def test_the_copy_is_protected_by_uid_or_by_name():
    assert "copy to stereo" in protected_processor("board", "renamed", COPY_UID)
    assert "copy to stereo" in protected_processor("board", "comp_to_stereo")
    assert protected_processor("board", "comp") is None


# --------------------------------------------------------------------------- #
# Add, remove and bypass, live
# --------------------------------------------------------------------------- #

def library():
    manifest = read_manifest((ROOT / "plugin-manifest.txt").read_text())
    return build_library(manifest, {}, {}, audio=stereo.load_ports(ROOT))


def reading():
    return {"chains": copy.deepcopy(CHAINS), "ids": dict(IDS), "uids": dict(UIDS)}


def test_the_library_says_each_plugins_audio_ports_from_the_table():
    entries = {e["uri"]: e for e in library()["plugins"]}
    assert entries[COMP]["audio"] == {"in": 1, "out": 1}
    assert entries[EQ]["audio"] == {"in": 2, "out": 2}
    assert entries["http://github.com/mikeoliphant/neural-amp-modeler-lv2"]["audio"] is None


def test_a_mono_plugin_added_live_brings_its_copy_in_the_same_operation():
    asked = add_request({"track": "board", "uri": TS9, "name": "drive"}, library())
    assert asked.copy == "drive_to_stereo"
    addition = check_add(reading(), asked)
    assert addition.copy == "drive_to_stereo"
    assert addition.expected == ["comp", "comp_to_stereo", "eq", "ts", "ts_to_stereo",
                                 "drive", "drive_to_stereo", "board_send"]
    assert add_request({"track": "board", "uri": EQ, "name": "eq2"}, library()).copy is None


def test_an_add_after_a_mono_plugin_goes_after_its_copy():
    addition = check_add(reading(), AddRequest("board", EQ, "eq2", "comp", True))
    assert addition.expected[:3] == ["comp", "comp_to_stereo", "eq2"]
    assert addition.before_id == IDS["eq"]


def test_an_add_whose_copy_name_is_taken_is_a_conflict():
    taken = reading()
    taken["chains"]["board"].insert(2, "drive_to_stereo")
    with pytest.raises(Conflict, match="drive_to_stereo"):
        check_add(taken, AddRequest("board", TS9, "drive", None, True, "drive_to_stereo"))


@pytest.mark.parametrize("body, problem", [
    ({"track": "board", "uri": EQ, "name": "eq_to_stereo"}, "_to_stereo"),
    ({"track": "board", "uri": "urn:x"}, "not in plugin-manifest.txt"),
])
def test_an_add_the_compiler_could_not_make_is_refused(body, problem):
    with pytest.raises(AgentError, match=problem):
        add_request(body, library())


def test_an_add_of_a_plugin_the_table_does_not_list_is_refused():
    manifest = read_manifest((ROOT / "plugin-manifest.txt").read_text())
    without = build_library(manifest, {}, {}, audio={})
    with pytest.raises(AgentError, match="plugin-ports.txt"):
        add_request({"track": "board", "uri": EQ, "name": "eq2"}, without)


def test_a_remove_takes_the_copy_and_a_copy_is_not_removed_alone():
    found = {**reading(), "plugin": {"uri": TS9, "uid": None, "type": "lv2"}}
    removal = check_remove(found, "ts")
    assert (removal.copy, removal.copy_id) == ("ts_to_stereo", 6)
    assert removal.expected == ["comp", "comp_to_stereo", "eq", "board_send"]
    with pytest.raises(Conflict, match="copy to stereo"):
        check_remove({**reading(), "plugin": {"uri": None, "uid": COPY_UID, "type": "internal"}},
                     "ts_to_stereo")
    plain = check_remove({**reading(), "plugin": {"uri": EQ, "uid": None, "type": "lv2"}}, "eq")
    assert plain.copy is None and plain.expected == ["comp", "comp_to_stereo", "ts", "ts_to_stereo", "board_send"]


def test_a_copy_is_not_bypassed():
    with pytest.raises(AgentError, match="bypass 'comp' instead"):
        check_bypass({"chains": copy.deepcopy(CHAINS), "bypassed": False}, "comp_to_stereo")


# --------------------------------------------------------------------------- #
# The live switch
# --------------------------------------------------------------------------- #

def _compiled(raw, ports=None):
    rig_ = rigfile.parse_rig(raw)
    return rigfile.emit_compiled(rig_, *rigfile.compile_rig(rig_, ports=ports))


TWO_MONO = rig([{"name": "comp", "uri": COMP}, {"name": "ts", "uri": TS9}])
TABLE = {COMP: Ports(1, 1), TS9: Ports(1, 1)}


def test_a_switch_between_rigs_whose_copies_disagree_is_a_named_restart():
    """Only a changed table does this: the same plugin, a copy in one rig only."""
    running = _compiled(TWO_MONO, {**TABLE, COMP: Ports(1, 2)})
    decided = rigfile.diff(running, _compiled(TWO_MONO, TABLE))
    assert isinstance(decided, rigfile.NeedsRestart) and decided.codes == ["stereo"]
    assert "'comp'" in decided.reasons[0].detail


def test_a_running_rig_compiled_before_the_copies_is_its_own_reason():
    """Not "the table changed": a rig started before the copies existed has
    none at all, and a restart compiles them in (review)."""
    running = _compiled(TWO_MONO, {COMP: Ports(1, 2), TS9: Ports(1, 2)})
    decided = rigfile.diff(running, _compiled(TWO_MONO, TABLE))
    assert isinstance(decided, rigfile.NeedsRestart) and decided.codes == ["stereo_missing"]
    assert "left channel only" in decided.reasons[0].detail


def test_a_replaced_plugin_is_not_a_copy_disagreement():
    """The check runs on the survivors once replacements are dropped: a
    plugin replaced is removed with its copy and added with its own."""
    raw = rig([{"name": "comp", "uri": COMP, "parameters": {"RATIO": 0.3}}, {"name": "ts", "uri": TS9}])
    running = _compiled(raw, {**TABLE, COMP: Ports(1, 2)})
    plan = rigfile.diff(running, _compiled(TWO_MONO, TABLE))
    assert isinstance(plan, rigfile.SwitchPlan), plan
    adds = [s.args for s in plan.steps if s.op == "add"]
    assert adds and adds[0]["name"] == "comp" and adds[0]["copy"] == "comp_to_stereo"


def test_a_plan_step_that_cannot_be_applied_is_named_not_stored_as_none():
    plan = rigfile.SwitchPlan((rigfile.SwitchStep("move", {"processor": "eq", "direction": "down"}),))
    with pytest.raises(ValueError, match="'eq'.*cannot be applied|cannot be applied.*'eq'"):
        rigfile.apply_to_chains({"board": ["comp", "comp_to_stereo", "eq"]}, plan)


def test_a_planned_remove_takes_the_copy_only_as_the_real_remove_does():
    remove = rigfile.SwitchPlan((rigfile.SwitchStep("remove", {"processor": "comp"}),))
    assert rigfile.apply_to_chains({"board": ["comp", "comp_to_stereo", "eq"]}, remove) == {"board": ["eq"]}
    apart = {"board": ["comp", "eq", "comp_to_stereo"]}
    assert rigfile.apply_to_chains(apart, remove) == {"board": ["eq", "comp_to_stereo"]}
    assert check_remove({"chains": apart, "ids": {"board": 1, "comp": 2, "eq": 3, "comp_to_stereo": 4},
                         "plugin": {"uri": COMP, "uid": None, "type": "lv2"}}, "comp").expected == \
        ["eq", "comp_to_stereo"]


def test_a_digit_int_cannot_read_is_a_ports_error_with_its_line():
    with pytest.raises(stereo.PortsError, match="line 2"):
        stereo.read_ports("1 1 urn:a\n\u00b2 1 urn:b\n")


def test_a_broken_table_is_a_rig_file_error_and_a_library_problem(tmp_path, monkeypatch):
    from sushi_rig import paths
    from sushi_rig.library import read_library

    (tmp_path / "plugin-ports.txt").write_text("\u0663 1 " + EQ + "\n")
    (tmp_path / "plugin-manifest.txt").write_text(EQ + "\n")
    monkeypatch.setattr(paths, "checkout_root", lambda: tmp_path)
    with pytest.raises(rigfile.RigFileError, match="plugin-ports.txt line 1"):
        rigfile.compile_rig(rigfile.parse_rig(rig([{"name": "eq", "uri": EQ}])))
    built = read_library(tmp_path)
    assert any("line 1" in p for p in built["problems"]) and built["plugins"][0]["audio"] is None


def test_a_routing_only_compile_needs_no_table_and_makes_no_copies(tmp_path, monkeypatch):
    from sushi_rig import paths

    monkeypatch.setattr(paths, "checkout_root", lambda: tmp_path)  # no plugin-ports.txt here
    raw = rig([{"name": "comp", "uri": COMP}, {"name": "x", "uri": "urn:not-in-any-table"}])
    spec, _ = rigfile.compile_rig(rigfile.parse_rig(raw), routing_only=True)
    assert [p.name for p in spec.tracks[0].plugins] == ["comp", "x", "board_send"]
    with pytest.raises(rigfile.RigFileError, match="no plugin-ports.txt"):
        rigfile.compile_rig(rigfile.parse_rig(raw))
    path = tmp_path / "r.yaml"
    path.write_text(yaml.safe_dump(raw))
    assert [p.name for p in rigfile.spec_of(path, routing_only=True).tracks[0].plugins][:2] == ["comp", "x"]


def test_the_refusals_for_a_copy_read_as_one_sentence():
    move = decide_move(CHAINS, IDS, "comp_to_stereo", 1, UIDS)
    assert move.why == "'comp_to_stereo' is 'comp''s copy to stereo, which moves with 'comp': move that instead"
    with pytest.raises(Conflict) as caught:
        check_remove({**reading(), "plugin": {"uri": None, "uid": COPY_UID, "type": "internal"}}, "ts_to_stereo")
    assert str(caught.value) == "'ts_to_stereo' is 'ts''s copy to stereo, removed with 'ts': remove that instead"


# --------------------------------------------------------------------------- #
# A pair that a failing Sushi would leave apart (review, 2026-11-02)
# --------------------------------------------------------------------------- #

class Graph:
    """Sushi's audio graph as the live calls use it, over one track's chain
    by id, failing the commands numbered in `fail` (1 = the first command),
    and never confirming nor carrying out those in `unconfirmed`, whose
    read-back cannot tell (no chain to read here): may or may not."""

    def __init__(self, chain, fail=(), unconfirmed=()):
        self.ids = {"board": 1, **{name: i + 2 for i, name in enumerate(chain)}}
        self.chain = list(chain)
        self.fail, self.unconfirmed, self.count = set(fail), set(unconfirmed), 0

    def _name(self, processor_id):
        return next(n for n, i in self.ids.items() if i == processor_id)

    def _answer(self):
        from types import SimpleNamespace

        self.count += 1
        if self.count in self.unconfirmed:
            return SimpleNamespace(is_set=lambda: False, error=False)
        return SimpleNamespace(is_set=lambda: True, error=self.count in self.fail)

    def _place(self, name, before, add_to_back):
        if add_to_back:
            self.chain.append(name)
        else:
            self.chain.insert(self.chain.index(self._name(before)), name)

    def move_processor_on_track(self, processor, source_track, dest_track, before, add_to_back):
        answer = self._answer()
        if answer.is_set() and not answer.error:
            name = self._name(processor)
            self.chain.remove(name)
            self._place(name, before, add_to_back)
        return answer

    def create_processor_on_track(self, name, uid, path, processor_type, track_id, before_processor, add_to_back):
        answer = self._answer()
        if answer.is_set() and not answer.error:
            self.ids[name] = max(self.ids.values()) + 1
            self._place(name, before_processor, add_to_back)
        return answer

    def delete_processor_from_track(self, processor, track):
        answer = self._answer()
        if answer.is_set() and not answer.error:
            self.chain.remove(self._name(processor))
        return answer

    def get_processor_id(self, name):
        return self.ids[name]


def controller_of(graph):
    from types import SimpleNamespace

    return SimpleNamespace(audio_graph=graph)


PAIR = ["comp", "comp_to_stereo", "eq", "board_send"]


def _move(graph, processor, direction):
    from sushi_rig.live import send_live_move

    move = decide_move({"board": list(graph.chain)}, dict(graph.ids), processor, direction, {})
    return send_live_move(move, controller=controller_of(graph))


def test_a_move_whose_copy_fails_puts_the_plugin_back():
    from sushi_rig.live import LiveError

    graph = Graph(PAIR, fail={2})
    with pytest.raises(LiveError, match="put back in front of it: nothing moved"):
        _move(graph, "comp", 1)
    assert graph.chain == PAIR


def test_a_move_whose_copy_and_undo_both_fail_says_what_is_apart_and_the_stray_can_be_repaired():
    from sushi_rig.live import LiveError

    graph = Graph(PAIR, fail={2, 3})
    with pytest.raises(LiveError, match="the two are apart") as caught:
        _move(graph, "comp", 1)
    assert "move or remove 'comp_to_stereo'" in str(caught.value)
    assert graph.chain == ["comp_to_stereo", "eq", "comp", "board_send"]
    # The stray copy heads its own unit: it may be moved and removed now.
    assert decide_move({"board": graph.chain}, graph.ids, "comp_to_stereo", 1, UIDS).outcome == "planned"
    removal = check_remove({"chains": {"board": graph.chain}, "ids": graph.ids, "uids": UIDS,
                            "plugin": {"uri": None, "uid": COPY_UID, "type": "internal"}}, "comp_to_stereo")
    assert removal.expected == ["eq", "comp", "board_send"]


def _addition(graph):
    return check_add({"chains": {"board": list(graph.chain)}, "ids": dict(graph.ids), "uids": {}},
                     AddRequest("board", TS9, "drive", None, True, "drive_to_stereo"))


def test_an_add_whose_copy_fails_removes_the_plugin_again():
    pytest.importorskip("elkpy")
    from sushi_rig.agent import _add_with_copy
    from sushi_rig.live import LiveError

    graph = Graph(PAIR, fail={2})
    with pytest.raises(LiveError, match="was removed again: nothing was added"):
        _add_with_copy("unused", controller_of(graph), _addition(graph))
    assert graph.chain == PAIR


def test_an_add_whose_copy_and_undo_both_fail_says_the_plugin_is_alone():
    pytest.importorskip("elkpy")
    from sushi_rig.agent import _add_with_copy
    from sushi_rig.live import LiveError

    graph = Graph(PAIR, fail={2, 3})
    with pytest.raises(LiveError, match="'drive' is on 'board' without its copy"):
        _add_with_copy("unused", controller_of(graph), _addition(graph))
    assert graph.chain == ["comp", "comp_to_stereo", "eq", "drive", "board_send"]


def _removal(graph):
    return check_remove({"chains": {"board": list(graph.chain)}, "ids": dict(graph.ids), "uids": {},
                         "plugin": {"uri": COMP, "uid": None, "type": "lv2"}}, "comp")


def test_a_remove_whose_plugin_fails_puts_the_copy_back():
    pytest.importorskip("elkpy")
    from sushi_rig.agent import _remove_with_copy
    from sushi_rig.live import LiveError

    graph = Graph(PAIR, fail={2})
    with pytest.raises(LiveError, match="the copy was put back: nothing was removed"):
        _remove_with_copy("unused", controller_of(graph), _removal(graph))
    assert graph.chain == PAIR


def test_a_remove_whose_plugin_and_undo_both_fail_says_the_plugin_is_alone():
    pytest.importorskip("elkpy")
    from sushi_rig.agent import _remove_with_copy
    from sushi_rig.live import LiveError

    graph = Graph(PAIR, fail={2, 3})
    with pytest.raises(LiveError, match="'comp' is on 'board' without its copy"):
        _remove_with_copy("unused", controller_of(graph), _removal(graph))
    assert graph.chain == ["comp", "eq", "board_send"]


# #367 and its review: a command not confirmed, or Sushi gone while it was
# sent, may still land, and Sushi carries out commands in the order they
# were sent, so the second command landing late lands before the undo. The
# error names every state the pair may be in, and is a plain refusal
# (`LiveError`, uncoded) only when the rig is certainly as it was: the
# second command refused and the undo done. Anything else is
# `LiveUncertain`, the agent's 502 `not_held`. Every case is the same three
# commands: the first, which works, the second (2) and the undo (3).

@pytest.fixture
def quick_confirm(monkeypatch):
    from sushi_rig import live

    monkeypatch.setattr(live, "CONFIRM_TIMEOUT", 0.05)


REFUSED = "Sushi reported an error completing the command"
UNSURE = "Sushi did not confirm the command within 0.05s, so it may or may not have been applied"
MOVED = "moved 'comp' but "
ADDED = "added 'drive' but "
REMOVED = "removed 'comp''s copy to stereo 'comp_to_stereo' but "
APART = ("the two are apart, so the right channel is silent after 'comp' and 'comp_to_stereo' folds what "
         "comes before it. A copy with no plugin before it can be moved or removed: move or remove "
         "'comp_to_stereo', or restart the rig")
IF_APART = ". If the two are apart, move or remove 'comp_to_stereo', or restart the rig"
IF_DRIVE = ". If 'drive' is on 'board' without its copy, remove 'drive', or restart the rig"
IF_DRIVE_COPY = (". If 'drive_to_stereo' is on 'board' without 'drive', remove 'drive_to_stereo', or "
                 "restart the rig")
IF_COMP = ". If 'comp' is on 'board' without its copy, remove 'comp' again, or restart the rig"
IF_COMP_COPY = ". If 'comp_to_stereo' is on 'board' without 'comp', remove 'comp_to_stereo', or restart the rig"
BOTH_ADDED = "'drive' and its copy were both added"
BOTH_REMOVED = "'comp' and its copy were both removed"
TOGETHER = "'comp' and its copy moved together"

# (what, second, undo, certain, message, chain): `second` and `undo` are
# "refused" or "unconfirmed", `undo` also "done"; `certain` is True for the
# one uncoded case. The chain is the fake's, where nothing unconfirmed lands.
PAIR_FAILURES = [
    ("move", "refused", "done", True,
     MOVED + f"not its copy to stereo 'comp_to_stereo' ({REFUSED}), so 'comp' was put back in front of it: "
     "nothing moved", PAIR),
    ("move", "refused", "refused", False,
     MOVED + f"not its copy to stereo 'comp_to_stereo' ({REFUSED}), and putting 'comp' back in front of it "
     f"failed too ({REFUSED}): " + APART, ["comp_to_stereo", "eq", "comp", "board_send"]),
    ("move", "refused", "unconfirmed", False,
     MOVED + f"not its copy to stereo 'comp_to_stereo' ({REFUSED}), and putting 'comp' back in front of it "
     f"failed too ({UNSURE}): either nothing moved, or the two are apart: read /live" + IF_APART,
     ["comp_to_stereo", "eq", "comp", "board_send"]),
    ("move", "unconfirmed", "done", False,
     MOVED + f"its copy to stereo 'comp_to_stereo' was not confirmed ({UNSURE}), so 'comp' was put back in "
     f"front of it: either nothing moved, or {TOGETHER}: read /live", PAIR),
    ("move", "unconfirmed", "refused", False,
     MOVED + f"its copy to stereo 'comp_to_stereo' was not confirmed ({UNSURE}), and putting 'comp' back in "
     f"front of it failed too ({REFUSED}): either the two are apart, or {TOGETHER}: read /live" + IF_APART,
     ["comp_to_stereo", "eq", "comp", "board_send"]),
    ("move", "unconfirmed", "unconfirmed", False,
     MOVED + f"its copy to stereo 'comp_to_stereo' was not confirmed ({UNSURE}), and putting 'comp' back in "
     f"front of it failed too ({UNSURE}): either nothing moved, or the two are apart, or {TOGETHER}: "
     "read /live" + IF_APART, ["comp_to_stereo", "eq", "comp", "board_send"]),
    ("add", "refused", "done", True,
     ADDED + f"not its copy to stereo 'drive_to_stereo' ({REFUSED}), so 'drive' was removed again: "
     "nothing was added", PAIR),
    ("add", "refused", "refused", False,
     ADDED + f"not its copy to stereo 'drive_to_stereo' ({REFUSED}), and removing 'drive' again failed too "
     f"({REFUSED}): 'drive' is on 'board' without its copy, so the right channel is silent after it. Remove "
     "'drive', or restart the rig", ["comp", "comp_to_stereo", "eq", "drive", "board_send"]),
    ("add", "refused", "unconfirmed", False,
     ADDED + f"not its copy to stereo 'drive_to_stereo' ({REFUSED}), and removing 'drive' again failed too "
     f"({UNSURE}): either nothing was added, or 'drive' is on 'board' without its copy: read /live" + IF_DRIVE,
     ["comp", "comp_to_stereo", "eq", "drive", "board_send"]),
    ("add", "unconfirmed", "done", False,
     ADDED + f"its copy to stereo 'drive_to_stereo' was not confirmed ({UNSURE}), so 'drive' was removed "
     "again: either nothing was added, or 'drive_to_stereo' is on 'board' without 'drive': read /live"
     + IF_DRIVE_COPY, PAIR),
    ("add", "unconfirmed", "refused", False,
     ADDED + f"its copy to stereo 'drive_to_stereo' was not confirmed ({UNSURE}), and removing 'drive' again "
     f"failed too ({REFUSED}): either 'drive' is on 'board' without its copy, or {BOTH_ADDED}: read /live"
     + IF_DRIVE, ["comp", "comp_to_stereo", "eq", "drive", "board_send"]),
    ("add", "unconfirmed", "unconfirmed", False,
     ADDED + f"its copy to stereo 'drive_to_stereo' was not confirmed ({UNSURE}), and removing 'drive' again "
     f"failed too ({UNSURE}): either nothing was added, or 'drive' is on 'board' without its copy, or "
     f"'drive_to_stereo' is on 'board' without 'drive', or {BOTH_ADDED}: read /live" + IF_DRIVE
     + IF_DRIVE_COPY, ["comp", "comp_to_stereo", "eq", "drive", "board_send"]),
    ("remove", "refused", "done", True,
     REMOVED + f"not 'comp' ({REFUSED}), so the copy was put back: nothing was removed", PAIR),
    ("remove", "refused", "refused", False,
     REMOVED + f"not 'comp' ({REFUSED}), and putting the copy back failed too ({REFUSED}): 'comp' is on "
     "'board' without its copy, so the right channel is silent after it. Remove 'comp' again, or restart "
     "the rig", ["comp", "eq", "board_send"]),
    ("remove", "refused", "unconfirmed", False,
     REMOVED + f"not 'comp' ({REFUSED}), and putting the copy back failed too ({UNSURE}): either nothing "
     "was removed, or 'comp' is on 'board' without its copy: read /live" + IF_COMP,
     ["comp", "eq", "board_send"]),
    ("remove", "unconfirmed", "done", False,
     REMOVED + f"'comp''s removal was not confirmed ({UNSURE}), so the copy was put back: either nothing was "
     "removed, or 'comp_to_stereo' is on 'board' without 'comp': read /live" + IF_COMP_COPY, PAIR),
    ("remove", "unconfirmed", "refused", False,
     REMOVED + f"'comp''s removal was not confirmed ({UNSURE}), and putting the copy back failed too "
     f"({REFUSED}): either 'comp' is on 'board' without its copy, or {BOTH_REMOVED}: read /live" + IF_COMP,
     ["comp", "eq", "board_send"]),
    ("remove", "unconfirmed", "unconfirmed", False,
     REMOVED + f"'comp''s removal was not confirmed ({UNSURE}), and putting the copy back failed too "
     f"({UNSURE}): either nothing was removed, or 'comp' is on 'board' without its copy, or 'comp_to_stereo' "
     f"is on 'board' without 'comp', or {BOTH_REMOVED}: read /live" + IF_COMP + IF_COMP_COPY,
     ["comp", "eq", "board_send"]),
]


def _pair_edit(what, graph):
    """The pair's edit of `what` on `graph`, as the agent sends it."""
    if what == "move":
        return _move(graph, "comp", 1)
    pytest.importorskip("elkpy")
    from sushi_rig.agent import _add_with_copy, _remove_with_copy

    if what == "add":
        return _add_with_copy("unused", controller_of(graph), _addition(graph))
    return _remove_with_copy("unused", controller_of(graph), _removal(graph))


@pytest.mark.parametrize("what, second, undo, certain, message, chain", PAIR_FAILURES,
                         ids=[f"{case[0]}-{case[1]}-undo-{case[2]}" for case in PAIR_FAILURES])
def test_a_pair_whose_second_command_fails_names_every_state_it_may_be_in(
        quick_confirm, what, second, undo, certain, message, chain):
    from sushi_rig.live import LiveError, LiveUncertain

    failing = {"refused": set(), "unconfirmed": set()}
    failing[second].add(2)
    if undo != "done":
        failing[undo].add(3)
    graph = Graph(PAIR, fail=failing["refused"], unconfirmed=failing["unconfirmed"])
    with pytest.raises(LiveError) as caught:
        _pair_edit(what, graph)
    assert str(caught.value) == message
    assert type(caught.value) is (LiveError if certain else LiveUncertain), "uncoded only as it was"
    assert graph.chain == chain


class _GoneGraph(Graph):
    """Sushi gone as the second command is sent: elkpy's own error, whose
    str is its arguments' tuple."""

    def _answer(self):
        from elkpy.sushierrors import SushiUnavailableError

        if self.count + 1 == 2:
            self.count += 1
            raise SushiUnavailableError("failed to connect to all addresses", "Create processor on track")
        return super()._answer()


@pytest.mark.parametrize("what, said", [
    ("move", f"{MOVED}its copy to stereo 'comp_to_stereo' was not confirmed (SushiUnavailableError: "),
    ("add", f"{ADDED}its copy to stereo 'drive_to_stereo' was not confirmed (SushiUnavailableError: "),
    ("remove", f"{REMOVED}'comp''s removal was not confirmed (SushiUnavailableError: "),
], ids=["move", "add", "remove"])
def test_a_pair_whose_second_command_finds_sushi_gone_may_have_changed(what, said):
    """Sushi gone may come after the command landed (`may_have_landed`), so
    the undo that worked does not make it certain: `LiveUncertain`, the
    error named by its class, as `_sushi` names it (#367's review)."""
    pytest.importorskip("elkpy")
    from sushi_rig.live import LiveUncertain

    graph = _GoneGraph(PAIR)
    with pytest.raises(LiveUncertain) as caught:
        _pair_edit(what, graph)
    assert str(caught.value).startswith(said + "('failed to connect to all addresses', ")
    assert str(caught.value).endswith(": read /live" + ("" if what == "move" else
                                                        IF_DRIVE_COPY if what == "add" else IF_COMP_COPY))
    assert graph.chain == PAIR


def test_a_pair_moved_added_and_removed_through_the_fake_graph_stays_together():
    pytest.importorskip("elkpy")
    from sushi_rig.agent import _add_with_copy, _remove_with_copy

    graph = Graph(PAIR)
    _move(graph, "comp", 1)
    assert graph.chain == ["eq", "comp", "comp_to_stereo", "board_send"]
    _add_with_copy("unused", controller_of(graph), _addition(graph))
    assert graph.chain == ["eq", "comp", "comp_to_stereo", "drive", "drive_to_stereo", "board_send"]
    _remove_with_copy("unused", controller_of(graph), _removal(graph))
    assert graph.chain == ["eq", "drive", "drive_to_stereo", "board_send"]
