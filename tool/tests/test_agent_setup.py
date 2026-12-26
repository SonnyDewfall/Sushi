"""The set-up screens' routes (#408): GET /devices, GET /machine,
POST /layout/check and POST /machine (agent.py's set-up block, iosetup.py's
decisions).

Against a temporary checkout: two frozen rigs and a copy of the frozen
machine file where this host's would be (`machine_path`), so no test here
reads or writes machines/. The graph is the rig's pw-dump capture, handed in
for `patchbay.read_pw_dump`; nothing runs pw-dump. No rig is started.

NOT shown: any of it on the rig, or from a page.
"""

from __future__ import annotations

import asyncio
import copy
import shutil
import socket
from pathlib import Path

import pytest
import yaml

pytest.importorskip("aiohttp")
from aiohttp.test_utils import TestClient, TestServer  # noqa: E402

from sushi_rig import iosetup, midi_listener, patchbay  # noqa: E402
from sushi_rig.agent import Agent, Switching  # noqa: E402
from sushi_rig.plugins import config_uris  # noqa: E402
from sushi_rig.rig import compile_named_rig, compile_rig_draft  # noqa: E402

from rig_fixtures import FROZEN as RIGS  # noqa: E402
from rig_fixtures import FROZEN_LAPTOP  # noqa: E402

CAPTURED = (Path(__file__).parent / "fixtures" / "pw-dump-rig.json").read_text()
LAPTOP = FROZEN_LAPTOP.read_text()


@pytest.fixture(autouse=True)
def _agents_release_their_pools(monkeypatch):
    made = []
    original = Agent.__init__

    def recording(self, *args, **kwargs):
        original(self, *args, **kwargs)
        made.append(self)

    monkeypatch.setattr(Agent, "__init__", recording)
    yield
    for agent in made:
        agent._executor.shutdown(wait=True, cancel_futures=True)


@pytest.fixture(autouse=True)
def graph(monkeypatch):
    """The graph `GET /devices` reads: the rig's capture unless a test says."""
    held = {"dump": CAPTURED, "calls": 0}

    def read(timeout=None):
        held["calls"] += 1
        if isinstance(held["dump"], Exception):
            raise held["dump"]
        return held["dump"]

    monkeypatch.setattr(patchbay, "read_pw_dump", read)
    return held


@pytest.fixture
def root(tmp_path):
    rigs = tmp_path / "config" / "rigs"
    rigs.mkdir(parents=True)
    for name in ("guitar_vocal", "accustomed"):
        shutil.copy(RIGS / f"{name}.yaml", rigs / f"{name}.yaml")
    (tmp_path / "machines").mkdir()
    machine_file(tmp_path).write_text(LAPTOP)
    return tmp_path


def machine_file(root):
    return root / "machines" / f"{socket.gethostname()}.yaml"


class World:
    """No rig up, or `rig` up on the machine file."""

    def __init__(self, root, rig=None):
        self.rig = rig
        self.state = {}
        if rig is not None:
            self.state = {"supervisor_pid": 10, "pgid": 10, "config_name": rig, "config": f"/run/rigs/{rig}.json",
                          "rig": f"config/rigs/{rig}.yaml", "started_at": "2026-12-24T10:00:00+00:00",
                          "amp_requested": False, "amp_model": None, "machine": str(machine_file(root)),
                          "children": {"sushi": 11}}
            self.config = compile_named_rig(rig, root, machine_file(root))

    def described(self):
        if self.rig is None:
            return {"verdict": "absent", "running": False, "message": "No rig is running."}
        return {"verdict": "running", "running": True, "config_name": self.rig, "rig": self.state["rig"],
                "config": self.state["config"], "children": {"sushi": {"pid": 11, "alive": True}},
                "message": f"{self.rig}, up 2m"}

    def switching(self):
        return Switching(read_state=lambda: copy.deepcopy(self.state),
                         read_config=lambda path: copy.deepcopy(self.config),
                         write_state=lambda state: pytest.fail("the set-up routes write no state file"),
                         write_config=lambda name, compiled: pytest.fail("nor a compiled config"),
                         compile=lambda name, root, machine: pytest.fail("nor compile through a switch"))


class _NoSushi:
    def __getattr__(self, name):
        raise AssertionError(f"a set-up route reached Sushi ({name})")


async def _never(args):
    raise AssertionError(f"no lifecycle command is run by a set-up route: {args}")


def setup_agent(root, rig=None):
    world = World(root, rig)
    return Agent(root=root, describe=world.described, switching=world.switching(), run=_never, live=_NoSushi(),
                 library=lambda: {"plugins": [], "problems": []},
                 midi=midi_listener.World(plan=lambda described, root: midi_listener.Off("no pedals here")))


def calls(agent, *requests):
    async def go():
        out = []
        async with TestClient(TestServer(agent.app())) as client:
            for method, path, kwargs in requests:
                response = await client.request(method, path, **kwargs)
                out.append((response.status, await response.json()))
        return out

    return asyncio.run(go())


def call(agent, method, path, **kwargs):
    return calls(agent, (method, path, kwargs))[0]


def files_of(root):
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def layout_hash(root, name="guitar_vocal"):
    """The layout hash GET /rigs/{name}/layout answers for the file as it is now."""
    return iosetup.layout_hash(yaml.safe_load((root / "config" / "rigs" / f"{name}.yaml").read_text()))


def amps_hash(root, name="guitar_vocal"):
    """The amps hash GET /rigs/{name}/layout answers for the file as it is now."""
    return iosetup.amps_hash(yaml.safe_load((root / "config" / "rigs" / f"{name}.yaml").read_text()))


def hashes(root, name="guitar_vocal"):
    """Both hashes a layout save sends, of the file as it is now."""
    return {"hash": layout_hash(root, name), "amps_hash": amps_hash(root, name)}


def guitar_in(**more):
    return {"ports": ["Audient iD14:capture_AUX0"], "mono_to_stereo": True, **more}


# --------------------------------------------------------------------------- #
# GET /devices, GET /machine
# --------------------------------------------------------------------------- #

def test_devices_are_one_snapshot_with_the_machine_files_names_and_warnings(root, graph):
    status, body = call(setup_agent(root), "GET", "/devices")
    assert status == 200, body
    assert graph["calls"] == 1
    assert body["machine"] == f"machines/{socket.gethostname()}.yaml"
    assert [d["name"] for d in body["devices"]][:5] == [
        "Midi Through", "BLE MIDI 1", "sof-soundwire", "Logitech BRIO", "Audient iD14"]
    assert body["roles"]["guitar-in"]["present"] is True
    assert body["warnings"] == ["mpd218 (mpd218): MPD218:MPD218 Port A is not plugged in",
                                "fbv (fbv): FBV Express Mk II:FBV Express Mk II MIDI 1 is not plugged in"]
    assert body["problems"] == [] and body["graph_error"] is None
    assert [o["value"] for o in body["options"]["inputs"]] == ["guitar-in", "vocal-in"]
    assert [o["value"] for o in body["options"]["outputs"]] == ["monitor-out"]


def test_devices_without_pipewire_still_give_the_roles_and_say_why(root, graph):
    graph["dump"] = patchbay.PatchbayError(["pw-dump is not installed, so the live graph cannot be read"])
    status, body = call(setup_agent(root), "GET", "/devices")
    assert status == 200, body
    assert body["devices"] is None
    assert body["graph_error"] == "pw-dump is not installed, so the live graph cannot be read"
    assert set(body["roles"]) == {"guitar-in", "vocal-in", "monitor-out"}


def test_devices_and_the_machine_are_409_without_a_machine_file(root):
    machine_file(root).unlink()
    for path in ("/devices", "/machine"):
        status, body = call(setup_agent(root), "GET", path)
        assert status == 409 and body["code"] == "machine", (path, body)


def test_the_machine_route_gives_the_data_and_the_hash_a_save_sends_back(root):
    status, body = call(setup_agent(root), "GET", "/machine")
    assert status == 200, body
    assert body["hash"] == iosetup.text_hash(LAPTOP)
    assert body["roles"] == yaml.safe_load(LAPTOP)["roles"]
    assert set(body["controllers"]) == {"mpd218", "fbv"}
    assert body["problems"] == []


# --------------------------------------------------------------------------- #
# POST /layout/check
# --------------------------------------------------------------------------- #

def rig(name):
    return yaml.safe_load((RIGS / f"{name}.yaml").read_text())


def test_a_layout_that_fits_says_so_and_writes_nothing(root):
    before = files_of(root)
    status, body = call(setup_agent(root), "POST", "/layout/check", json={"rig": rig("guitar_vocal")})
    assert status == 200, body
    assert body["ok"] and body["refused"] == []
    assert body["layout"]["counts"] == {"inputs": 3, "outputs": 6, "tracks": 4}
    assert body["options"]["groups"] == [None] and body["options"]["amps"] == ["none"]
    assert files_of(root) == before


def test_a_layout_past_sushi_is_refused_with_the_compilers_reason(root):
    raw = rig("guitar_vocal")
    raw["channels"] += [dict(raw["channels"][1], name=f"v{n}", chain=[]) for n in (2, 3)]
    status, body = call(setup_agent(root), "POST", "/layout/check", json={"rig": raw})
    assert status == 200 and not body["ok"], body
    assert body["rig_problems"] == body["refused"] == [
        "guitar_vocal.yaml: 4 channels need 10 outputs — 2 for the master and 2 for each channel's stem — "
        "and Sushi has 8, so a rig has at most 3 channels"]
    assert body["layout"] is None


def test_a_layout_checks_the_rig_against_the_machine_as_edited_not_as_saved(root):
    before = files_of(root)
    raw = rig("guitar_vocal")
    raw["channels"][1]["input"] = "usb-mic"
    status, body = call(setup_agent(root), "POST", "/layout/check", json={"rig": raw})
    assert not body["ok"]
    mic = {"ports": ["RØDE NT-USB Mini:capture_MONO"], "mono_to_stereo": True, "label": "RØDE mic", "kind": "mic"}
    status, body = call(setup_agent(root), "POST", "/layout/check",
                        json={"rig": raw, "machine": {"roles": {"usb-mic": mic}}})
    assert status == 200 and body["ok"], body
    assert files_of(root) == before


def test_a_machine_edit_alone_is_checked_and_a_role_in_use_cannot_go(root):
    status, body = call(setup_agent(root), "POST", "/layout/check", json={"machine": {"roles": {"vocal-in": None}}})
    assert status == 200 and not body["ok"]
    assert body["machine_problems"] == ["vocal-in cannot go: guitar_vocal uses it. Change the rig first"]


def test_a_machine_edit_that_would_stop_rigs_coming_up_is_refused_naming_them(root):
    """#418 review, H1: guitar-in made stereo (as the Devices screen's
    "Stereo, with the next port" writes it) was checked ok and saved, and
    both rigs then failed to wire at their next start."""
    stereo = {"ports": ["Audient iD14:capture_AUX0", "Audient iD14:capture_AUX1"], "mono_to_stereo": None}
    status, body = call(setup_agent(root), "POST", "/layout/check", json={"machine": {"roles": {"guitar-in": stereo}}})
    assert status == 200 and not body["ok"], body
    assert [p.split(":")[0] for p in body["machine_problems"]] == [
        "accustomed would not come up", "guitar_vocal would not come up"]
    assert "role 'guitar-in' has 2 port(s)" in body["machine_problems"][1]
    before = files_of(root)
    status, body = call(setup_agent(root), "POST", "/machine",
                        json={"hash": iosetup.text_hash(LAPTOP), "roles": {"guitar-in": stereo}})
    assert status == 409 and body["code"] == "machine", body
    assert [p.split(":")[0] for p in body["problems"]] == ["accustomed would not come up", "guitar_vocal would not come up"]
    assert files_of(root) == before


def test_a_kind_the_graph_contradicts_is_refused_and_offline_it_is_not(root, graph):
    """#418 review, M1: `guitar-in kind: output` was saved."""
    before = files_of(root)
    status, body = call(setup_agent(root), "POST", "/machine",
                        json={"hash": iosetup.text_hash(LAPTOP), "roles": {"guitar-in": {"kind": "output"}}})
    assert status == 409 and body["problems"] == [
        "guitar-in cannot be an output: its ports are ones the rig reads from"], body
    status, body = call(setup_agent(root), "POST", "/layout/check", json={"machine": {"roles": {"guitar-in": {"kind": "output"}}}})
    assert body["machine_problems"] == ["guitar-in cannot be an output: its ports are ones the rig reads from"]
    assert files_of(root) == before
    graph["dump"] = patchbay.PatchbayError(["pw-dump: not found"])
    status, body = call(setup_agent(root), "POST", "/layout/check",
                        json={"machine": {"roles": {"guitar-in": {"kind": "output"}}}})
    assert body["ok"] and body["warnings"] == ["guitar-in's kind was not checked: there is no graph to read"], body
    status, body = call(setup_agent(root), "POST", "/machine",
                        json={"hash": iosetup.text_hash(LAPTOP), "roles": {"guitar-in": {"kind": "output"}}})
    # #418 review, L2: saved, and said unchecked rather than a plain 200.
    assert status == 200 and body["warnings"] == ["guitar-in's kind was not checked: there is no graph to read"], body


def test_a_save_of_ports_and_kind_unchanged_reads_no_graph(root, graph):
    """#418 review, L3: the graph was read for any edit giving ports or kind."""
    status, body = call(setup_agent(root), "POST", "/machine", json={
        "hash": iosetup.text_hash(LAPTOP), "roles": {"guitar-in": guitar_in(label="In 1")}})
    assert status == 200 and body["warnings"] == [], body
    assert graph["calls"] == 0


def test_a_label_check_reads_no_rig_and_no_graph(root, graph, monkeypatch):
    """#418 review, M3: config/rigs/ is read for a role taken away or rewired, not on every check."""
    monkeypatch.setattr(iosetup, "rig_files", lambda root: pytest.fail("read every rig for a label"))
    status, body = call(setup_agent(root), "POST", "/layout/check",
                        json={"machine": {"roles": {"guitar-in": {"label": "In 1"}}}})
    assert status == 200 and body["ok"], body
    assert graph["calls"] == 0


def test_a_rig_of_any_shape_is_checked_not_a_500(root):
    """#418 review, L2: `recording.groups: 5` was a 500 from the options."""
    for bad in ({"recording": {"groups": 5}}, {"recording": 5}, {"channels": 5}, {"channels": [5, "x"]}):
        status, body = call(setup_agent(root), "POST", "/layout/check", json={"rig": {**rig("guitar_vocal"), **bad}})
        assert status == 200 and not body["ok"] and body["refused"], (bad, body)
        assert body["options"]["groups"] == [None]


@pytest.mark.parametrize("body", [[], {"rig": []}, {"other": 1}, {"machine": {"roles": {"x": {}}}},
                                  {"machine": {"hash": "abc"}},
                                  # #418 review, L1: None and an int were 500s, a dict was taken.
                                  {"machine": {"roles": {"guitar-in": {"ports": None}}}},
                                  {"machine": {"roles": {"guitar-in": {"ports": 4}}}},
                                  {"machine": {"roles": {"guitar-in": {"ports": {"a": "b"}}}}}])
def test_a_check_of_the_wrong_shape_is_400(root, body):
    assert call(setup_agent(root), "POST", "/layout/check", json=body)[0] == 400


# --------------------------------------------------------------------------- #
# POST /machine: the save
# --------------------------------------------------------------------------- #

def test_a_save_writes_the_edit_keeping_every_comment_and_answers_the_new_hash(root):
    agent = setup_agent(root)
    _, read = call(agent, "GET", "/machine")
    status, body = call(agent, "POST", "/machine", json={
        "hash": read["hash"], "roles": {"guitar-in": guitar_in(label="iD14 input 1", kind="instrument")},
        "controllers": {"fbv": {"label": "FBV"}}})
    assert status == 200, body
    text = machine_file(root).read_text()
    assert body["changed"] is True and body["hash"] == iosetup.text_hash(text)
    assert yaml.safe_load(text)["roles"]["guitar-in"]["label"] == "iD14 input 1"
    assert yaml.safe_load(text)["controllers"]["fbv"]["label"] == "FBV"
    assert [line for line in LAPTOP.splitlines() if line.strip().startswith("#")] == \
           [line for line in text.splitlines() if line.strip().startswith("#")]
    assert body["note"] is None


def test_a_save_of_a_file_changed_since_it_was_read_is_refused_and_writes_nothing(root):
    agent = setup_agent(root)
    _, read = call(agent, "GET", "/machine")
    machine_file(root).write_text(LAPTOP + "# changed by hand\n")
    before = files_of(root)
    status, body = call(agent, "POST", "/machine", json={"hash": read["hash"],
                                                         "roles": {"guitar-in": guitar_in(label="x")}})
    assert status == 409 and body["code"] == "stale", body
    assert files_of(root) == before


def test_a_save_that_unnames_a_role_a_rig_uses_is_refused_with_the_rig(root):
    before = files_of(root)
    status, body = call(setup_agent(root), "POST", "/machine",
                        json={"hash": iosetup.text_hash(LAPTOP), "roles": {"vocal-in": None}})
    assert status == 409 and body["code"] == "machine", body
    assert body["problems"] == ["vocal-in cannot go: guitar_vocal uses it. Change the rig first"]
    assert files_of(root) == before


def test_a_save_machine_check_refuses_is_refused_in_its_words(root):
    before = files_of(root)
    status, body = call(setup_agent(root), "POST", "/machine",
                        json={"hash": iosetup.text_hash(LAPTOP), "roles": {"guitar-in": guitar_in(kind="drum")}})
    assert status == 409 and body["code"] == "machine", body
    assert body["problems"] == [f"machines/{socket.gethostname()}.yaml: role 'guitar-in': kind must be one of "
                                "instrument, mic, output (got 'drum')"]
    assert files_of(root) == before


def test_a_save_that_changes_nothing_writes_nothing(root):
    before = machine_file(root).stat().st_mtime_ns
    status, body = call(setup_agent(root), "POST", "/machine",
                        json={"hash": iosetup.text_hash(LAPTOP), "roles": {"guitar-in": guitar_in()}})
    assert status == 200 and body["changed"] is False, body
    assert machine_file(root).stat().st_mtime_ns == before


@pytest.mark.parametrize("body", [None, [], {"roles": {}}, {"roles": {}, "hash": ""}, {"hash": "x", "rig": {}},
                                  {"hash": "x", "roles": {"guitar-in": {"ports": None}}},
                                  {"hash": "x", "roles": {"guitar-in": {"label": "In\t1"}}}])
def test_a_save_without_a_hash_or_of_the_wrong_shape_is_400_and_writes_nothing(root, body):
    before = files_of(root)
    kwargs = {} if body is None else {"json": body}
    assert call(setup_agent(root), "POST", "/machine", **kwargs)[0] == 400
    assert files_of(root) == before


def test_a_save_with_a_rig_up_writes_its_machine_file_and_says_the_rig_keeps_its_wiring(root):
    agent = setup_agent(root, rig="guitar_vocal")
    status, body = call(agent, "POST", "/machine", json={"hash": iosetup.text_hash(LAPTOP),
                                                          "roles": {"guitar-in": guitar_in(label="In 1")}})
    assert status == 200, body
    assert yaml.safe_load(machine_file(root).read_text())["roles"]["guitar-in"]["label"] == "In 1"
    # L5 of #418's review: a switch reads the machine file too, live or not.
    assert body["note"] == ("guitar_vocal keeps what it was wired with until it is next started, reloaded or "
                            "switched: each reads the machine file as saved")


# --------------------------------------------------------------------------- #
# A rig's layout: GET and POST /rigs/{name}/layout, and what Save will do
# --------------------------------------------------------------------------- #

def test_the_layout_route_gives_the_rig_file_as_data(root):
    status, body = call(setup_agent(root), "GET", "/rigs/guitar_vocal/layout")
    assert status == 200, body
    assert body["raw"] == rig("guitar_vocal") and body["running"] is False
    assert body["hash"] == layout_hash(root) and body["amps_hash"] == amps_hash(root)
    assert call(setup_agent(root), "GET", "/rigs/nowhere/layout")[0] == 404


def test_a_layout_saved_writes_the_rig_in_place_keeping_its_comments(root):
    path = root / "config" / "rigs" / "guitar_vocal.yaml"
    before = path.read_text()
    status, body = call(setup_agent(root), "POST", "/rigs/guitar_vocal/layout", json={"layout": {
        "channels": [{"name": "guitar", "input": "guitar-in"}, {"name": "vocal", "input": "guitar-in"}]},
        **hashes(root)})
    assert status == 200, body
    assert body["hash"] == layout_hash(root), "the hash as written, for the next save"
    after = path.read_text()
    assert yaml.safe_load(after)["channels"][1]["input"] == "guitar-in"
    assert after.splitlines()[:14] == before.splitlines()[:14]  # the file's own comments
    assert body["takes_effect"] == "next start" and body["running"] is False


def test_a_layout_the_compiler_refuses_is_409_and_writes_nothing(root):
    before = files_of(root)
    status, body = call(setup_agent(root), "POST", "/rigs/guitar_vocal/layout", json={"layout": {
        "channels": [{"name": "guitar", "input": "nowhere-in"}, {"name": "vocal"}]}, **hashes(root)})
    assert status == 409 and body["code"] == "rig_problem", body
    assert "nowhere-in" in body["reason"]
    assert files_of(root) == before


@pytest.mark.parametrize("body", [{}, {"layout": []}, {"layout": {"chain": []}},
                                  {"layout": {"channels": [{"name": "a"}, {"name": "a"}]}},
                                  {"layout": {"channels": [{"name": "a", "chain": []}]}},
                                  {"layout": {"amp": {"plugin": "nam"}}}])
def test_a_layout_of_the_wrong_shape_is_400_and_writes_nothing(root, body):
    before = files_of(root)
    # With the file's hashes, so what is refused is the layout's shape.
    assert call(setup_agent(root), "POST", "/rigs/guitar_vocal/layout", json={**body, **hashes(root)})[0] == 400
    assert files_of(root) == before


@pytest.mark.parametrize("seen", [None, "", 7])
def test_a_layout_save_without_the_files_hash_is_400_and_writes_nothing(root, seen):
    """As POST /machine (#473's review, L3): a save names the file it was
    made on, by the hash GET /rigs/{name}/layout answered."""
    before = files_of(root)
    body = {"layout": {"channels": [{"name": "guitar"}, {"name": "vocal", "input": "guitar-in"}]},
            "amps_hash": amps_hash(root)}
    if seen is not None:
        body["hash"] = seen
    status, answer = call(setup_agent(root), "POST", "/rigs/guitar_vocal/layout", json=body)
    assert status == 400 and answer["reason"].startswith("give the hash GET"), answer
    assert files_of(root) == before


def _other_writer(root, name, change):
    """Another writer's edit of rig `name` (by hand, another page): `change`
    of the file's data, written as the rig files' writers write it
    (`rigfile.write_rig`, comments kept). The file's bytes after it."""
    from sushi_rig.rigfile import write_rig

    path = root / "config" / "rigs" / f"{name}.yaml"
    raw = yaml.safe_load(path.read_text())
    change(raw)
    write_rig(path, raw)
    return path.read_bytes()


def _add_keys(raw):
    raw["channels"].append({"name": "keys", "input": "vocal-in", "width": "mono", "chain": []})


def _vocal_on_guitar(raw):
    raw["channels"][1]["input"] = "guitar-in"


SAVE = {"layout": {"channels": [{"name": "guitar"}, {"name": "vocal", "group": None}]}}


@pytest.mark.parametrize("change", [_add_keys, _vocal_on_guitar], ids=["a-channel-added", "an-input-changed"])
def test_a_layout_save_over_another_writers_layout_change_is_refused_stale_and_writes_nothing(root, change):
    """#473's review, L3: the desk and the set-up screen each read the file,
    then post a whole layout; another writer's change in between to what
    the save overwrites (a channel added, which the save would take away;
    an input changed, which it would put back) was written over. Now
    refused 409 `stale`, the file left as the other writer made it."""
    agent = setup_agent(root)
    status, read = call(agent, "GET", "/rigs/guitar_vocal/layout")
    assert status == 200, read
    theirs = _other_writer(root, "guitar_vocal", change)
    before = files_of(root)
    status, body = call(agent, "POST", "/rigs/guitar_vocal/layout", json={**SAVE, "hash": read["hash"],
                                                                              "amps_hash": read["amps_hash"]})
    assert status == 409 and body["code"] == "stale", body
    assert body["reason"] == ("guitar_vocal.yaml's channels, inputs, amps or groups changed since it was read: "
                              "nothing was written. Read it again and make the change on that")
    assert files_of(root) == before
    assert (root / "config" / "rigs" / "guitar_vocal.yaml").read_bytes() == theirs
    # Read again, a save is made on the file as it is now.
    status, read = call(agent, "GET", "/rigs/guitar_vocal/layout")
    status, body = call(agent, "POST", "/rigs/guitar_vocal/layout", json={**SAVE, "hash": read["hash"],
                                                                              "amps_hash": read["amps_hash"]})
    assert status == 200, body


def test_a_change_to_what_a_layout_save_keeps_refuses_no_save(root):
    """#445's review, M2, kept through L3: the save keeps the shared amp's
    knobs, a chain, comments; another writer's change to those since the
    read refuses nothing, and is kept."""
    agent = setup_agent(root)
    status, read = call(agent, "GET", "/rigs/accustomed/layout")
    assert status == 200, read

    def knobs_and_comment(raw):
        raw["amp"]["parameters"]["Input Lvl"] = 5.0
        raw["description"] = "edited elsewhere"

    _other_writer(root, "accustomed", knobs_and_comment)
    path = root / "config" / "rigs" / "accustomed.yaml"
    path.write_text(path.read_text() + "# a comment by hand\n")
    status, body = call(agent, "POST", "/rigs/accustomed/layout", json={
        "layout": {"channels": [{"name": "board", "group": None}]}, "hash": read["hash"],
        "amps_hash": read["amps_hash"]})
    assert status == 200, body
    saved = yaml.safe_load(path.read_text())
    assert saved["amp"]["parameters"]["Input Lvl"] == 5.0 and saved["description"] == "edited elsewhere"
    assert path.read_text().endswith("# a comment by hand\n")
    assert body["hash"] == layout_hash(root, "accustomed")


def _shared_to_own(read):
    """The body the set-up screen sends after its Amps conversion, shared to
    an amp per channel (#445): board's own amp, the shared amp's plugin and
    knobs as the screen read them, written whole; the shared amp gone."""
    amp = read["raw"]["amp"]
    return {"layout": {"channels": [{"name": "board", "group": None,
                                     "amp": {"model": amp["model"], "plugin": amp["plugin"],
                                             "parameters": amp["parameters"]}}], "amp": None},
            "hash": read["hash"], "amps_hash": read["amps_hash"]}


def _desk_turns_the_amp(raw):
    raw["amp"]["parameters"]["Output Lvl"] = 6.0  # the desk's knob, saved to the file


STALE_AMPS = ("accustomed.yaml's amp plugins or knobs changed since it was read, and this save would change "
              "them: nothing was written. Read it again and make the change on that")


def test_a_conversion_over_knobs_saved_since_the_read_is_refused_stale_and_writes_nothing(root):
    """#473's re-review, M1, the reviewer's case: Set up switched to an amp
    per channel and left as a draft; on the desk the shared amp's Output
    Lvl turned to 6.0 and saved; then Set up's Save. Its body writes the
    knobs it read (8.0) over the file whole, and the layout hash does not
    cover knobs: board's own amp got the old knobs and the shared amp, new
    knobs and all, went. Now refused 409 `stale` on the amps hash; the file
    as the desk left it."""
    agent = setup_agent(root)
    status, read = call(agent, "GET", "/rigs/accustomed/layout")
    assert status == 200 and read["amps_hash"] == iosetup.amps_hash(read["raw"]), read
    theirs = _other_writer(root, "accustomed", _desk_turns_the_amp)
    before = files_of(root)
    status, body = call(agent, "POST", "/rigs/accustomed/layout", json=_shared_to_own(read))
    assert status == 409 and body["code"] == "stale", body
    assert body["reason"] == STALE_AMPS
    assert files_of(root) == before
    assert (root / "config" / "rigs" / "accustomed.yaml").read_bytes() == theirs
    # Read again, the conversion carries the desk's 6.0 across.
    status, read = call(agent, "GET", "/rigs/accustomed/layout")
    status, body = call(agent, "POST", "/rigs/accustomed/layout", json=_shared_to_own(read))
    assert status == 200, body
    saved = yaml.safe_load((root / "config" / "rigs" / "accustomed.yaml").read_text())
    assert "amp" not in saved and saved["channels"][0]["amp"]["parameters"]["Output Lvl"] == 6.0
    assert body["amps_hash"] == iosetup.amps_hash(saved) and body["hash"] == iosetup.layout_hash(saved)


def test_a_conversion_with_no_knob_changed_since_the_read_goes_through(root):
    agent = setup_agent(root)
    status, read = call(agent, "GET", "/rigs/accustomed/layout")

    def described(raw):  # a change the save keeps, neither layout nor knobs
        raw["description"] = "edited elsewhere"

    _other_writer(root, "accustomed", described)
    status, body = call(agent, "POST", "/rigs/accustomed/layout", json=_shared_to_own(read))
    assert status == 200, body
    saved = yaml.safe_load((root / "config" / "rigs" / "accustomed.yaml").read_text())
    assert saved["channels"][0]["amp"] == {"model": "amp/models/Neve 2.nam", "plugin": "nam",
                                           "parameters": {"Input Lvl": -2.8, "Output Lvl": 8.0, "Quality": 1.0}}
    assert saved["description"] == "edited elsewhere"


@pytest.mark.parametrize("plain", [False, True], ids=["a-conversion", "a-plain-save"])
@pytest.mark.parametrize("seen", [None, "", 7])
def test_a_layout_save_without_the_amps_hash_is_400_and_writes_nothing(root, seen, plain):
    """#473's second re-review, M1b: every layout save sends the amps hash,
    a plain one too, since what decides whether it is checked is the write."""
    agent = setup_agent(root)
    status, read = call(agent, "GET", "/rigs/accustomed/layout")
    body = _shared_to_own(read)
    if plain:
        body["layout"] = {"channels": [{"name": "board", "group": None}]}
    if seen is None:
        body.pop("amps_hash")
    else:
        body["amps_hash"] = seen
    before = files_of(root)
    status, answer = call(agent, "POST", "/rigs/accustomed/layout", json=body)
    assert status == 400 and answer["reason"].startswith("give the amps_hash GET"), answer
    assert files_of(root) == before


def test_a_plain_save_after_a_knob_change_goes_through_whatever_amps_hash_it_brings(root):
    """M2 (#445's review) kept through M1 and M1b: a save that leaves every
    amp's plugin and knobs as the file has them is not checked against the
    amps hash, whatever it sends, and keeps the knobs saved since."""
    agent = setup_agent(root)
    status, read = call(agent, "GET", "/rigs/accustomed/layout")
    _other_writer(root, "accustomed", _desk_turns_the_amp)
    plain = {"channels": [{"name": "board", "group": None}],
             "amp": {"model": read["raw"]["amp"]["model"]}}
    for amps in (read["amps_hash"], "not-the-files"):
        body = {"layout": plain, "hash": read["hash"], "amps_hash": amps}
        status, answer = call(agent, "POST", "/rigs/accustomed/layout", json=body)
        assert status == 200, answer
        saved = yaml.safe_load((root / "config" / "rigs" / "accustomed.yaml").read_text())
        assert saved["amp"]["parameters"]["Output Lvl"] == 6.0
        read = {**read, "hash": answer["hash"]}


def _knobless_shared(raw):
    # A shared amp no rig Save has given knobs yet: `with_amp_form` from no
    # amp writes the model alone, and a file can name its plugin by hand.
    raw["amp"] = {"plugin": "nam", "model": raw["amp"]["model"]}


def _knobless_own(raw):
    raw["channels"][0]["amp"] = {"plugin": "nam", "model": raw.pop("amp")["model"]}


def _desk_turns_boards_amp(raw):
    raw["channels"][0]["amp"]["parameters"] = {"Output Lvl": 6.0}


def _knobs_saved(raw):
    raw["amp"]["parameters"] = {"Output Lvl": 6.0}  # the rig Save writes an amp's knobs (save.py)


def _to_own(read):
    """Shared to an amp per channel as the screen sends it from a shared amp
    with no knobs: board's own amp by plugin and model, no `parameters`."""
    amp = read["raw"]["amp"]
    return {"layout": {"channels": [{"name": "board", "group": None,
                                     "amp": {"model": amp["model"], "plugin": amp["plugin"]}}], "amp": None},
            "hash": read["hash"], "amps_hash": read["amps_hash"]}


def _to_shared_keeping_board(read):
    """Back to one shared amp, keeping board's (`keep`), from an own amp with no knobs."""
    amp = read["raw"]["channels"][0]["amp"]
    return {"layout": {"channels": [{"name": "board", "group": None, "amp": None}],
                       "amp": {"model": amp["model"], "plugin": amp["plugin"]}},
            "hash": read["hash"], "amps_hash": read["amps_hash"]}


def _remove_amp(read):
    return {"layout": {"channels": [{"name": "board", "group": None}], "amp": None},
            "hash": read["hash"], "amps_hash": read["amps_hash"]}


def _new_model(read):
    return {"layout": {"channels": [{"name": "board", "group": None}], "amp": {"model": "amp/models/Other.nam"}},
            "hash": read["hash"], "amps_hash": read["amps_hash"]}


# (what the file is at the read, the knobs saved since, the save): each save
# changes an amp's rest, dropping or replacing knobs saved since the read.
AMP_REST_WRITES = {
    "shared-to-own-from-no-knobs": (_knobless_shared, _knobs_saved, _to_own),
    "own-to-shared-keeping-no-knobs": (_knobless_own, _desk_turns_boards_amp, _to_shared_keeping_board),
    "shared-to-own-with-knobs": (None, _desk_turns_the_amp, _shared_to_own),
    "remove-amp": (None, _desk_turns_the_amp, _remove_amp),
    "a-model-change": (None, _desk_turns_the_amp, _new_model),
}


@pytest.mark.parametrize("what", list(AMP_REST_WRITES))
def test_a_save_that_changes_an_amps_rest_over_knobs_saved_since_is_refused_stale(root, what):
    """#473's second re-review, M1b: the check follows what the write does,
    not what the body carries. Shared to per channel from an amp with no
    knobs (as Add amp and the Amps conversion write one), and back keeping
    a channel's amp with none, both sent no `parameters`, so were not
    checked, and dropped the knobs saved since the read; Remove amp and a
    model change drop them too. Each is refused 409 `stale`, nothing written."""
    first, since, save = AMP_REST_WRITES[what]
    if first:
        _other_writer(root, "accustomed", first)
    agent = setup_agent(root)
    status, read = call(agent, "GET", "/rigs/accustomed/layout")
    assert status == 200, read
    theirs = _other_writer(root, "accustomed", since)
    before = files_of(root)
    status, body = call(agent, "POST", "/rigs/accustomed/layout", json=save(read))
    assert status == 409 and body["code"] == "stale", body
    assert body["reason"] == STALE_AMPS
    assert files_of(root) == before
    assert (root / "config" / "rigs" / "accustomed.yaml").read_bytes() == theirs


@pytest.mark.parametrize("what", ["shared-to-own-from-no-knobs", "own-to-shared-keeping-no-knobs", "remove-amp"])
def test_the_same_save_with_no_knob_changed_since_the_read_goes_through(root, what):
    first, _since, save = AMP_REST_WRITES[what]
    if first:
        _other_writer(root, "accustomed", first)
    agent = setup_agent(root)
    status, read = call(agent, "GET", "/rigs/accustomed/layout")
    _other_writer(root, "accustomed", lambda raw: raw.update(description="edited elsewhere"))
    status, body = call(agent, "POST", "/rigs/accustomed/layout", json=save(read))
    assert status == 200, body
    saved = yaml.safe_load((root / "config" / "rigs" / "accustomed.yaml").read_text())
    assert saved["description"] == "edited elsewhere"
    if what == "shared-to-own-from-no-knobs":
        assert "amp" not in saved and saved["channels"][0]["amp"] == {"plugin": "nam", "model": "amp/models/Neve 2.nam"}
    elif what == "own-to-shared-keeping-no-knobs":
        assert saved["amp"] == {"plugin": "nam", "model": "amp/models/Neve 2.nam"}
        assert "amp" not in saved["channels"][0]
    else:
        assert "amp" not in saved and "amp" not in saved["channels"][0]


def _own_amps(raw):
    for c, knob in zip(raw["channels"], (1.0, 2.0)):
        c["amp"] = {"plugin": "nam", "model": "amp/models/Neve 2.nam", "parameters": {"Output Lvl": knob}}


def _guitars_knob_saved(raw):
    raw["channels"][0]["amp"]["parameters"]["Output Lvl"] = 6.0


# (a save of guitar_vocal with an own amp on each channel, whether it keeps
# every amp): a reorder does; a rename or a removal drops guitar's.
OWN_AMP_SAVES = {
    "a-reorder": ([{"name": "vocal"}, {"name": "guitar"}], True),
    "a-rename": ([{"name": "axe", "input": "guitar-in"}, {"name": "vocal"}], False),
    "a-removal": ([{"name": "vocal"}], False),
}


@pytest.mark.parametrize("what", list(OWN_AMP_SAVES))
def test_a_reorder_after_a_knob_change_keeps_the_knobs_and_a_rename_or_removal_is_refused(root, what):
    """#473's third re-review, L1: the amps were listed in the file's order,
    so a plain reorder in Set up, which keeps every amp's knobs, was refused
    `stale` when knobs were saved elsewhere meanwhile. Keyed by channel
    name, a reorder goes through and keeps them; a rename or a removal,
    which drops guitar's amp and the knob saved since, is still refused."""
    _other_writer(root, "guitar_vocal", _own_amps)
    agent = setup_agent(root)
    status, read = call(agent, "GET", "/rigs/guitar_vocal/layout")
    assert status == 200, read
    theirs = _other_writer(root, "guitar_vocal", _guitars_knob_saved)
    channels, keeps = OWN_AMP_SAVES[what]
    status, body = call(agent, "POST", "/rigs/guitar_vocal/layout", json={
        "layout": {"channels": channels}, "hash": read["hash"], "amps_hash": read["amps_hash"]})
    path = root / "config" / "rigs" / "guitar_vocal.yaml"
    if keeps:
        assert status == 200, body
        saved = {c["name"]: c for c in yaml.safe_load(path.read_text())["channels"]}
        assert list(saved) == ["vocal", "guitar"]
        assert saved["guitar"]["amp"]["parameters"] == {"Output Lvl": 6.0}
        assert saved["vocal"]["amp"]["parameters"] == {"Output Lvl": 2.0}
    else:
        assert status == 409 and body["code"] == "stale", body
        assert body["reason"].startswith("guitar_vocal.yaml's amp plugins or knobs changed since it was read")
        assert path.read_bytes() == theirs


@pytest.mark.parametrize("sends_plugin", [True, False], ids=["with-the-channels-plugin", "with-none"])
def test_back_to_one_shared_amp_writes_it_with_its_plugin(root, sends_plugin):
    """#473's third re-review, L2: keeping a channel's amp as the shared one,
    a layout amp with no knobs took only the file's shared plugin, of which
    there is none, and wrote `amp: {model}`. It plays (the compiler
    defaults to nam), but `plugins assemble`, `add` and `check` read the
    plugin from the compiled `_amp` and refuse one without. Written with
    it now: the layout's, else the kept channel amp's, else nam."""
    _other_writer(root, "accustomed", _knobless_own)
    agent = setup_agent(root)
    status, read = call(agent, "GET", "/rigs/accustomed/layout")
    body = _to_shared_keeping_board(read)
    if not sends_plugin:
        body["layout"]["amp"].pop("plugin")
    status, answer = call(agent, "POST", "/rigs/accustomed/layout", json=body)
    assert status == 200, answer
    saved = yaml.safe_load((root / "config" / "rigs" / "accustomed.yaml").read_text())
    assert saved["amp"] == {"plugin": "nam", "model": "amp/models/Neve 2.nam"}
    compiled = compile_rig_draft(saved, root, machine_file(root))
    assert compiled["_amp"]["plugin"] == "nam"
    assert config_uris(compiled, "accustomed")  # refuses an `_amp` naming no plugin


def test_a_check_of_the_running_rig_says_whether_its_save_restarts_it(root):
    agent = setup_agent(root, rig="guitar_vocal")
    same = rig("guitar_vocal")
    moved = copy.deepcopy(same)
    moved["channels"][1]["input"] = "guitar-in"
    (_, as_is), (_, edited), (_, other) = calls(
        agent, ("POST", "/layout/check", {"json": {"rig": same, "name": "guitar_vocal"}}),
        ("POST", "/layout/check", {"json": {"rig": moved, "name": "guitar_vocal"}}),
        ("POST", "/layout/check", {"json": {"rig": rig("accustomed"), "name": "accustomed"}}))
    assert as_is["running"] is True and edited["running"] is True and other["running"] is False
    assert edited["restart"] and edited["restart"] != as_is["restart"]
    assert "restart" not in other


def test_a_check_names_a_rig_only_with_its_rig(root):
    assert call(setup_agent(root), "POST", "/layout/check", json={"name": "guitar_vocal"})[0] == 400


def test_a_save_while_the_agent_is_busy_is_refused_and_writes_nothing(root):
    """#418 review, M2: the busy refusal was untested."""
    agent = setup_agent(root)
    before = files_of(root)

    async def go():
        async with TestClient(TestServer(agent.app())) as client:
            async with agent._lock:
                agent.busy = "rig file edit"
                # Bounded: a save that waited for the lock, not refusing,
                # would wait here for ever.
                response = await asyncio.wait_for(client.post("/machine", json={
                    "hash": iosetup.text_hash(LAPTOP), "roles": {"guitar-in": {"label": "In 1"}}}), 5)
                agent.busy = None
                return response.status, await response.json()

    status, body = asyncio.run(go())
    assert status == 409 and body["code"] == "busy", body
    assert files_of(root) == before


def test_two_saves_on_one_hash_at_once_exactly_one_is_written(root, monkeypatch):
    """#418 review, M2: without the lock both read the same file, both
    matched the hash and both wrote, the second over the first. The write
    is slowed so the two overlap."""
    import time

    from sushi_rig import state

    real = state.write_atomically

    def slow(path, text):
        time.sleep(0.4)
        real(path, text)

    monkeypatch.setattr(state, "write_atomically", slow)
    agent = setup_agent(root)
    seen = iosetup.text_hash(LAPTOP)

    async def go():
        async with TestClient(TestServer(agent.app())) as client:
            async def save(label):
                response = await client.post("/machine", json={"hash": seen, "roles": {"guitar-in": {"label": label}}})
                return response.status, await response.json()

            return await asyncio.gather(save("First"), save("Second"))

    answers = asyncio.run(go())
    statuses = sorted(status for status, _ in answers)
    assert statuses == [200, 409], answers
    refused = next(body for status, body in answers if status == 409)
    assert refused["code"] in ("busy", "stale"), refused
    won = next(body for status, body in answers if status == 200)
    text = machine_file(root).read_text()
    assert won["hash"] == iosetup.text_hash(text)
    assert yaml.safe_load(text)["roles"]["guitar-in"]["label"] in ("First", "Second")


def test_a_saves_graph_is_read_before_its_lock_and_a_stale_hash_reads_none(root, graph):
    """#432's review: the graph was read under the Save's lock, so a hung
    pw-dump held starts, switches and a pedal's Next off as busy for its
    5 s. Now it is read first, outside the lock, for the file as it is; a
    stale hash is refused before any of it."""
    agent = setup_agent(root)
    seen = []
    real = agent._graph_directions

    def read():
        seen.append({"busy": agent.busy, "locked": agent._lock.locked()})
        return real()

    agent._graph_directions = read
    status, body = call(agent, "POST", "/machine",
                        json={"hash": iosetup.text_hash(LAPTOP), "roles": {"guitar-in": {"kind": "instrument"}}})
    assert status == 200, body
    assert seen == [{"busy": None, "locked": False}] and graph["calls"] == 1
    seen.clear()
    graph["calls"] = 0
    status, body = call(agent, "POST", "/machine", json={"hash": "not-the-files", "roles": {"guitar-in": {"kind": "mic"}}})
    assert status == 409 and body["code"] == "stale", body
    assert seen == [] and graph["calls"] == 0


def test_a_file_changed_between_the_check_before_the_lock_and_the_write_is_refused_stale(root, monkeypatch):
    """#432's re-review: the hash is asked twice, before the lock and under
    it. A hand edit landing between the two (here, while the edit is looked
    at before the lock) is refused `stale` under the lock, and kept: the
    concurrency test's second save is refused `busy` before it gets there."""
    real = iosetup.graph_wanted
    hand = LAPTOP + "# a hand edit, made while the save waited\n"

    def wanted(text, edit):
        machine_file(root).write_text(hand)
        return real(text, edit)

    monkeypatch.setattr(iosetup, "graph_wanted", wanted)
    status, body = call(setup_agent(root), "POST", "/machine",
                        json={"hash": iosetup.text_hash(LAPTOP), "roles": {"guitar-in": {"label": "In 1"}}})
    assert status == 409 and body["code"] == "stale", body
    assert machine_file(root).read_text() == hand
