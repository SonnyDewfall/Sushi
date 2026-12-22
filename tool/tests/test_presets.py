"""Plugin presets (#370, the first slice): presets.py's pure decisions, and
the agent's GET /plugin-presets, POST /plugin-presets/save and POST /live/preset against
a stand-in Sushi (no rig, no Sushi: what Sushi would answer is the fake's)."""

from __future__ import annotations

import asyncio
import copy
import shutil
import threading
from pathlib import Path

import pytest
import yaml
from aiohttp.test_utils import TestClient, TestServer

from sushi_rig import presets
from sushi_rig.agent import Agent, Switching
from sushi_rig.library import PROFILES_DIR
from sushi_rig.presets import Preset, PresetError, PresetFile, PresetRefused

TAPE = "http://guitarix.sourceforge.net/plugins/gxtape#tape"
DELAY = "urn:example:delay"
UP = {"verdict": "running", "running": True, "config_name": "electric_board", "message": "electric_board, up 2m"}
REPO = Path(__file__).resolve().parents[2]


# --------------------------------------------------------------------------- #
# presets.py: pure
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("name", ["Slapback", "Big hall", "x", "a" * presets.MAX_NAME, "Écho 2"])
def test_a_preset_name_is_a_few_ordinary_words(name):
    assert presets.name_problem(name) is None


@pytest.mark.parametrize("name", ["", None, 3, "a" * (presets.MAX_NAME + 1), "two\nlines", "tab\there",
                                  " padded", "padded "])
def test_a_preset_name_is_refused_with_why(name):
    assert presets.name_problem(name)


@pytest.mark.parametrize("args, stem", [
    ((TAPE, "gxtape.yaml", "GxTape"), "gxtape"),
    ((TAPE, None, "GxTape"), "gxtape"),
    ((TAPE, None, "Calf Multi Chorus"), "calf-multi-chorus"),
    ((TAPE, None, None), "tape"),
    (("urn:x:", None, "!!!"), "x"),
    (("", None, None), "plugin"),
])
def test_a_new_file_is_named_after_the_profile_else_the_plugin_else_the_uri(args, stem):
    assert presets.file_stem(*args) == stem


def a_file(*named: str) -> PresetFile:
    return PresetFile(uri=TAPE, name="GxTape", presets=tuple(
        Preset(name=n, parameters={"Drive": 0.1 * (i + 1), "BYPASS": 1.0}, saved="2026-12-22", version="43.0")
        for i, n in enumerate(named)))


def test_a_file_written_reads_back_the_same_and_says_what_it_is():
    file = a_file("Slapback", "Big wobble")
    text = presets.dump(file)
    assert text.startswith("# Presets for GxTape:")
    raw = yaml.safe_load(text)
    assert raw["kind"] == "presets" and raw["schema_version"] == 1
    assert raw["plugin"] == {"uri": TAPE, "name": "GxTape"}
    assert raw["presets"][0] == {"name": "Slapback", "saved": "2026-12-22", "version": "43.0",
                                 "parameters": {"Drive": 0.1, "BYPASS": 1.0}}
    assert presets.load_text(text) == file


def test_a_file_that_cannot_be_used_says_every_problem():
    raw = {"kind": "setlist", "schema_version": 2, "plugin": {"uri": ""}, "extra": 1,
           "presets": [{"name": "A", "parameters": {"Drive": 1.5}},
                       {"name": "Slap", "parameters": {"Drive": 0.5}},
                       {"name": "slap", "parameters": {"Drive": 0.5}},
                       {"name": " x", "parameters": {"Drive": 0.5}},
                       {"name": "B", "parameters": {}},
                       {"name": "C", "parameters": {"Drive": True}, "saved": 2026}]}
    with pytest.raises(PresetError) as caught:
        presets.parse(raw)
    said = "\n".join(caught.value.problems)
    for expected in ("unknown key(s) extra", "kind is 'setlist'", "schema_version is 2", "plugin.uri",
                     "presets[0]: Drive is 1.5", "presets[2]: 'slap' is presets[1]'s name too",
                     "presets[3]: a preset's name has no space", "presets[4]: parameters is a mapping",
                     "presets[5]: saved is text", "presets[5]: Drive is True"):
        assert expected in said, said


def test_a_file_with_no_presets_yet_reads():
    assert presets.parse({"kind": "presets", "schema_version": 1, "plugin": {"uri": TAPE}}) == \
        PresetFile(uri=TAPE, name=TAPE, presets=())


def test_a_save_adds_at_the_end_and_refuses_a_name_taken_unless_it_replaces():
    new = Preset(name="SLAPBACK", parameters={"Drive": 0.9})
    added, replaced = presets.with_saved(a_file("Big wobble"), TAPE, "GxTape", new)
    assert [p.name for p in added.presets] == ["Big wobble", "SLAPBACK"] and replaced is False
    with pytest.raises(PresetRefused) as caught:
        presets.with_saved(a_file("Slapback", "Big wobble"), TAPE, "GxTape", new)
    assert caught.value.code == "taken" and "'Slapback'" in str(caught.value)
    over, replaced = presets.with_saved(a_file("Slapback", "Big wobble"), TAPE, "GxTape", new, replace=True)
    assert [p.name for p in over.presets] == ["SLAPBACK", "Big wobble"] and replaced is True
    assert over.presets[0].parameters == {"Drive": 0.9}
    first, _ = presets.with_saved(None, TAPE, "GxTape", new)
    assert (first.uri, first.name, first.presets) == (TAPE, "GxTape", (new,))


def test_a_save_past_the_most_is_refused_and_a_bad_name_too(monkeypatch):
    monkeypatch.setattr(presets, "MAX_PRESETS", 2)
    with pytest.raises(PresetRefused) as caught:
        presets.with_saved(a_file("a", "b"), TAPE, "GxTape", Preset(name="c", parameters={"Drive": 0}))
    assert caught.value.code == "full"
    assert presets.with_saved(a_file("a", "b"), TAPE, "GxTape", Preset(name="B", parameters={"Drive": 0}),
                              replace=True)[1] is True
    with pytest.raises(PresetRefused) as caught:
        presets.with_saved(None, TAPE, "GxTape", Preset(name="", parameters={"Drive": 0}))
    assert caught.value.code == "name"


def test_a_recall_leaves_what_a_pedal_drives_and_what_the_plugin_lacks_and_names_them():
    preset = Preset(name="Slapback", parameters={"Drive": 0.4, "Mix": 0.2, "Wow": 0.7, "BYPASS": 1.0})
    apply, skipped = presets.recall_plan(preset, running=["Drive", "Mix", "BYPASS", "Tone"], pedals={"Mix"})
    assert apply == {"Drive": 0.4, "BYPASS": 1.0}
    assert skipped == [{"parameter": "Mix", "why": "pedal"}, {"parameter": "Wow", "why": "absent"}]
    assert presets.skipped_said(skipped, "GxTape") == \
        "Mix left to the pedal that drives it; Wow not on this version of GxTape, so left out"
    assert presets.skipped_said([], "GxTape") is None


def test_the_controls_a_pedal_drives_are_read_off_the_running_configs_mappings():
    config = {"midi": {"cc_mappings": [
        {"plugin_name": "tape", "parameter_name": "Mix", "cc_number": 7},
        {"plugin_name": "delay", "parameter_name": "Time", "cc_number": 8},
        {"plugin_name": "tape", "parameter_name": 3},
        "junk"]}}
    assert presets.pedal_parameters(config, "tape") == {"Mix"}
    assert presets.pedal_parameters(None, "tape") == set()
    assert presets.pedal_parameters({"midi": {}}, "tape") == set()


def test_a_plugins_values_are_kept_from_0_to_1_to_six_places():
    assert presets.rounded({"a": 0.1234567, "b": 1.5, "c": -0.2, "d": None, "e": True, "f": float("nan")}) == \
        {"a": 0.123457, "b": 1.0, "c": 0.0}


def test_the_file_for_a_plugin_is_the_one_that_says_its_uri_whatever_it_is_called(tmp_path):
    where = tmp_path / presets.FOLDER
    where.mkdir(parents=True)
    (where / "renamed-by-hand.yaml").write_text(presets.dump(a_file("Slapback")))
    (where / "broken.yaml").write_text("kind: [")
    found, problems = presets.for_uri(tmp_path, TAPE)
    assert found[0].name == "renamed-by-hand.yaml" and found[2].named("slapback").name == "Slapback"
    assert problems and problems[0].startswith("broken.yaml cannot be read")
    path, before, current, _ = presets.find(tmp_path, TAPE, "gxtape")
    assert path.name == "renamed-by-hand.yaml" and before == path.read_bytes() and current is not None
    path, before, current, _ = presets.find(tmp_path, DELAY, "delay")
    assert (path, before, current) == (where / "delay.yaml", None, None)
    with pytest.raises(PresetError, match="broken.yaml is there and is not a presets file"):
        presets.find(tmp_path, DELAY, "broken")


def test_two_files_for_one_plugin_use_the_first_and_say_so(tmp_path):
    where = tmp_path / presets.FOLDER
    where.mkdir(parents=True)
    (where / "a.yaml").write_text(presets.dump(a_file("One")))
    (where / "b.yaml").write_text(presets.dump(a_file("Two")))
    found, problems = presets.for_uri(tmp_path, TAPE)
    assert found[0].name == "a.yaml" and problems == [f"a.yaml, b.yaml are all for {TAPE}; using a.yaml"]


# --------------------------------------------------------------------------- #
# The agent, against a stand-in Sushi
# --------------------------------------------------------------------------- #

class PresetLive:
    """A Sushi with a channel `board` carrying `tape` (GxTape), `delay` (a
    plugin with no profile) and the channel's send, answering as `live.py`'s
    reads do. Every call must use the request's open connection."""

    def __init__(self):
        self.calls, self.opened, self.closed = [], [], []
        self.session = {
            "tape": {"track": "board", "uri": TAPE, "uid": None, "type": "lv2"},
            "delay": {"track": "board", "uri": DELAY, "uid": None, "type": "lv2"},
            "board_send": {"track": "board", "uri": None, "uid": "sushi.testing.send", "type": "internal"},
            "nameless": {"track": "board", "uri": None, "uid": None, "type": "lv2"},
        }
        self.values_of = {
            "tape": {"parameters": {"Drive": 0.25, "Gain": 0.5, "Tone": 0.75, "BYPASS": 1.0}, "bypassed": False},
            "delay": {"parameters": {"Time": 0.3, "Mix": 0.4}, "bypassed": False},
            "nameless": {"parameters": {"A": 0.1}, "bypassed": False},
        }
        self.lock = threading.Lock()

    def _enter(self, name, connection, *args):
        assert connection in self.opened and connection not in self.closed
        self.calls.append((name, *args))

    def connect(self):
        with self.lock:
            self.opened.append(len(self.opened) + 1)
            return self.opened[-1]

    def disconnect(self, connection):
        self.closed.append(connection)

    def plugins(self, connection):
        self._enter("plugins", connection)
        return copy.deepcopy(self.session)

    def values(self, connection, processor):
        self._enter("values", connection, processor)
        return copy.deepcopy(self.values_of[processor])

    def parameter(self, connection, processor, parameter):
        self._enter("parameter", connection, processor, parameter)
        parameters = (self.values_of.get(processor) or {}).get("parameters")
        return {"chains": {"board": list(self.session)},
                "parameters": None if parameters is None else {n: {"automatable": True} for n in parameters},
                "value": None if parameters is None else parameters.get(parameter)}

    def set_parameter(self, connection, processor, parameter, value):
        self._enter("set_parameter", connection, processor, parameter, value)
        self.values_of[processor]["parameters"][parameter] = value

    def sets(self):
        return [c[1:] for c in self.calls if c[0] == "set_parameter"]


def call(agent, method, path, **kwargs):
    async def go():
        async with TestClient(TestServer(agent.app())) as client:
            response = await client.request(method, path, **kwargs)
            return response.status, await response.json()

    return asyncio.run(go())


@pytest.fixture
def served(tmp_path):
    """An agent on a checkout at `tmp_path` with the real GxTape profile, and
    its stand-in Sushi; `config` is the running rig's compiled config."""
    profiles = tmp_path / PROFILES_DIR
    profiles.mkdir(parents=True)
    shutil.copy(REPO / PROFILES_DIR / "gxtape.yaml", profiles / "gxtape.yaml")
    fake = PresetLive()
    config = {"midi": {"cc_mappings": []}}
    agent = Agent(root=tmp_path, live=fake, describe=lambda: dict(UP),
                  switching=Switching(read_state=lambda: {"config": "running.json"},
                                      read_config=lambda path: copy.deepcopy(config)))
    yield agent, fake, config, tmp_path
    agent._executor.shutdown(wait=True, cancel_futures=True)


def saved_file(root):
    return yaml.safe_load((root / "config" / "presets" / "gxtape.yaml").read_text())


def test_a_save_writes_every_control_of_the_running_plugin_into_its_file(served):
    agent, fake, _, root = served
    status, body = call(agent, "POST", "/plugin-presets/save", json={"processor": "tape", "name": "Slapback"})
    assert status == 200, body
    assert body["file"] == "config/presets/gxtape.yaml" and body["replaced"] is False
    assert body["plugin"] == "GxTape" and body["uri"] == TAPE
    on_disk = saved_file(root)
    assert on_disk["plugin"] == {"uri": TAPE, "name": "GxTape"}
    [preset] = on_disk["presets"]
    assert preset["name"] == "Slapback" and preset["version"] == "43.0"  # the profile's
    assert preset["parameters"] == {"Drive": 0.25, "Gain": 0.5, "Tone": 0.75, "BYPASS": 1.0}, \
        "every control, the plugin's own bypass switch too"
    assert body["preset"]["controls"] == 4
    assert fake.sets() == [], "a save changes nothing on the rig"
    status, listed = call(agent, "GET", "/plugin-presets", params={"uri": TAPE})
    assert status == 200 and [p["name"] for p in listed["presets"]] == ["Slapback"]
    assert listed["file"] == "config/presets/gxtape.yaml"


def test_a_plugin_with_no_profile_gets_a_file_named_after_its_uri_and_no_version(served):
    agent, _, _, root = served
    status, body = call(agent, "POST", "/plugin-presets/save", json={"processor": "delay", "name": "Short"})
    assert status == 200, body
    assert body["file"] == "config/presets/delay.yaml"
    on_disk = yaml.safe_load((root / body["file"]).read_text())
    assert "version" not in on_disk["presets"][0] and on_disk["plugin"]["uri"] == DELAY


def test_a_name_taken_is_refused_unless_replace_and_each_save_is_one_undo(served):
    agent, fake, _, root = served
    assert call(agent, "POST", "/plugin-presets/save", json={"processor": "tape", "name": "Slapback"})[0] == 200
    path = root / "config" / "presets" / "gxtape.yaml"
    first = path.read_bytes()
    fake.values_of["tape"]["parameters"]["Drive"] = 0.9
    status, body = call(agent, "POST", "/plugin-presets/save", json={"processor": "tape", "name": "slapback"})
    assert (status, body["code"]) == (409, "taken") and path.read_bytes() == first
    status, body = call(agent, "POST", "/plugin-presets/save",
                        json={"processor": "tape", "name": "slapback", "replace": True})
    assert status == 200 and body["replaced"] is True
    assert saved_file(root)["presets"][0]["parameters"]["Drive"] == 0.9
    status, next_step = call(agent, "GET", "/undo")
    assert next_step["next"]["label"] == "save preset slapback" and next_step["next"]["kind"] == "presets"
    status, undone = call(agent, "POST", "/undo")
    assert status == 200 and undone["how"] == "file" and path.read_bytes() == first
    status, undone = call(agent, "POST", "/undo")
    assert status == 200 and undone["said"] == "Undone: save preset Slapback"
    assert not path.exists(), "the save that made the file is undone by removing it"


def test_a_save_is_not_undone_over_a_file_changed_since(served):
    agent, _, _, root = served
    assert call(agent, "POST", "/plugin-presets/save", json={"processor": "tape", "name": "Slapback"})[0] == 200
    path = root / "config" / "presets" / "gxtape.yaml"
    path.write_text(path.read_text() + "# edited by hand\n")
    status, body = call(agent, "POST", "/undo")
    assert (status, body["code"]) == (409, "cant_undo") and "has changed since" in body["reason"]
    assert path.read_text().endswith("# edited by hand\n"), "the hand's edit is kept"


def test_a_recall_sets_the_presets_values_live_as_one_change_and_one_undo(served):
    agent, fake, _, root = served
    assert call(agent, "POST", "/plugin-presets/save", json={"processor": "tape", "name": "Slapback"})[0] == 200
    fake.values_of["tape"]["parameters"].update(Drive=0.0, Gain=0.0, Tone=0.0, BYPASS=0.0)
    status, body = call(agent, "POST", "/live/preset", json={"processor": "tape", "preset": "slapback"})
    assert status == 200, body
    assert body["preset"] == "Slapback" and body["skipped"] == [] and body["said"] is None
    assert body["applied"] == ["Drive", "Gain", "Tone", "BYPASS"]
    assert fake.values_of["tape"]["parameters"] == {"Drive": 0.25, "Gain": 0.5, "Tone": 0.75, "BYPASS": 1.0}
    assert body["op"] == "parameters" and body["args"]["preset"] == "Slapback"
    _, log = call(agent, "GET", "/live/log")
    assert [e["op"] for e in log["log"]] == ["parameters"], "one log entry"
    _, next_step = call(agent, "GET", "/undo")
    assert next_step["next"]["label"] == "preset Slapback on tape" and next_step["next"]["kind"] == "live"
    status, undone = call(agent, "POST", "/undo")
    assert status == 200, undone
    assert fake.values_of["tape"]["parameters"] == {"Drive": 0.0, "Gain": 0.0, "Tone": 0.0, "BYPASS": 0.0}
    assert (root / "config" / "presets" / "gxtape.yaml").exists(), "the recall's undo leaves the file"


def test_a_recall_leaves_a_pedals_control_and_one_the_plugin_lacks_and_says_so(served):
    agent, fake, config, root = served
    where = root / "config" / "presets"
    where.mkdir(parents=True)
    (where / "gxtape.yaml").write_text(presets.dump(PresetFile(uri=TAPE, name="GxTape", presets=(
        Preset(name="Old one", parameters={"Drive": 0.6, "Gain": 0.1, "Wow": 0.5}),))))
    config["midi"]["cc_mappings"].append({"plugin_name": "tape", "parameter_name": "Gain", "cc_number": 7})
    status, body = call(agent, "POST", "/live/preset", json={"processor": "tape", "preset": "Old one"})
    assert status == 200, body
    assert fake.sets() == [("tape", "Drive", 0.6)]
    assert body["skipped"] == [{"parameter": "Gain", "why": "pedal"}, {"parameter": "Wow", "why": "absent"}]
    assert body["said"] == ("Gain left to the pedal that drives it; "
                            "Wow not on this version of GxTape, so left out")


def test_a_recall_with_nothing_to_set_or_no_such_preset_is_refused_and_sets_nothing(served):
    agent, fake, config, root = served
    status, body = call(agent, "POST", "/live/preset", json={"processor": "tape", "preset": "Slapback"})
    assert (status, body["code"], body["presets"]) == (409, "unknown", [])
    assert "it has none saved" in body["reason"]
    where = root / "config" / "presets"
    where.mkdir(parents=True)
    (where / "gxtape.yaml").write_text(presets.dump(PresetFile(uri=TAPE, name="GxTape", presets=(
        Preset(name="Pedal only", parameters={"Gain": 0.1, "Wow": 0.5}),))))
    status, body = call(agent, "POST", "/live/preset", json={"processor": "tape", "preset": "Other"})
    assert (status, body["code"], body["presets"]) == (409, "unknown", ["Pedal only"])
    config["midi"]["cc_mappings"].append({"plugin_name": "tape", "parameter_name": "Gain", "cc_number": 7})
    status, body = call(agent, "POST", "/live/preset", json={"processor": "tape", "preset": "Pedal only"})
    assert (status, body["code"]) == (409, "nothing")
    assert [s["why"] for s in body["skipped"]] == ["pedal", "absent"]
    assert fake.sets() == []


@pytest.mark.parametrize("processor, said", [
    ("board_send", "the rig's own"),
    ("gone", "the running rig has no processor 'gone'"),
    ("nameless", "Sushi does not say which plugin nameless is"),
])
def test_a_processor_with_no_presets_is_refused_for_a_save_and_a_recall(served, processor, said):
    agent, fake, _, root = served
    for path, body in (("/plugin-presets/save", {"processor": processor, "name": "X"}),
                       ("/live/preset", {"processor": processor, "preset": "X"})):
        status, answer = call(agent, "POST", path, json=body)
        assert status == 400 and said in answer["reason"], answer
    assert fake.sets() == [] and not (root / "config" / "presets").exists()


@pytest.mark.parametrize("path, body, said", [
    ("/plugin-presets/save", {"processor": "tape"}, "'name' is required"),
    ("/plugin-presets/save", {"processor": "tape", "name": " x"}, "no space at either end"),
    ("/plugin-presets/save", {"processor": "tape", "name": "x", "replace": "yes"}, "'replace' must be true or false"),
    ("/plugin-presets/save", {"processor": "tape", "name": "x", "colour": 1}, "unknown key(s) 'colour'"),
    ("/live/preset", {"processor": "tape"}, "'preset' is required"),
    ("/live/preset", {"preset": "x"}, "'processor' is required"),
])
def test_a_body_that_is_not_one_is_refused_before_sushi_is_asked(served, path, body, said):
    agent, fake, _, _ = served
    status, answer = call(agent, "POST", path, json=body)
    assert status == 400 and said in answer["reason"], answer
    assert fake.calls == []


def test_a_sushi_connection_that_cannot_name_plugins_is_501(served):
    agent, fake, _, _ = served
    fake.plugins = None
    status, body = call(agent, "POST", "/plugin-presets/save", json={"processor": "tape", "name": "X"})
    assert status == 501 and "cannot say which plugin" in body["reason"]


def test_a_file_that_will_not_read_is_never_written_over(served):
    agent, _, _, root = served
    where = root / "config" / "presets"
    where.mkdir(parents=True)
    (where / "gxtape.yaml").write_text("kind: [\n")
    status, body = call(agent, "POST", "/plugin-presets/save", json={"processor": "tape", "name": "Slapback"})
    assert (status, body["code"]) == (409, "unreadable") and "is not written over" in body["reason"]
    assert (where / "gxtape.yaml").read_text() == "kind: [\n"
    status, listed = call(agent, "GET", "/plugin-presets")
    assert status == 200 and listed["plugins"] == []
    assert listed["problems"][0].startswith("gxtape.yaml cannot be read")


def test_every_plugins_presets_are_listed_without_a_uri(served):
    agent, _, _, _ = served
    for processor, name in (("tape", "Slapback"), ("delay", "Short"), ("tape", "Big wobble")):
        assert call(agent, "POST", "/plugin-presets/save", json={"processor": processor, "name": name})[0] == 200
    status, listed = call(agent, "GET", "/plugin-presets")
    assert status == 200 and listed["problems"] == []
    assert [(p["file"], [x["name"] for x in p["presets"]]) for p in listed["plugins"]] == [
        ("config/presets/delay.yaml", ["Short"]), ("config/presets/gxtape.yaml", ["Slapback", "Big wobble"])]
    status, none = call(agent, "GET", "/plugin-presets", params={"uri": "urn:none"})
    assert status == 200 and (none["file"], none["presets"]) == (None, [])
    assert call(agent, "GET", "/plugin-presets", params={"uri": " "})[0] == 400
