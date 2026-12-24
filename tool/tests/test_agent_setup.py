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
from sushi_rig.rig import compile_named_rig  # noqa: E402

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


@pytest.mark.parametrize("body", [[], {"rig": []}, {"other": 1}, {"machine": {"roles": {"x": {}}}},
                                  {"machine": {"hash": "abc"}}])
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


@pytest.mark.parametrize("body", [None, [], {"roles": {}}, {"roles": {}, "hash": ""}, {"hash": "x", "rig": {}}])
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
    assert body["note"] == "guitar_vocal keeps what it was wired with until it next starts"


# --------------------------------------------------------------------------- #
# A rig's layout: GET and POST /rigs/{name}/layout, and what Save will do
# --------------------------------------------------------------------------- #

def test_the_layout_route_gives_the_rig_file_as_data(root):
    status, body = call(setup_agent(root), "GET", "/rigs/guitar_vocal/layout")
    assert status == 200, body
    assert body["raw"] == rig("guitar_vocal") and body["running"] is False
    assert call(setup_agent(root), "GET", "/rigs/nowhere/layout")[0] == 404


def test_a_layout_saved_writes_the_rig_in_place_keeping_its_comments(root):
    path = root / "config" / "rigs" / "guitar_vocal.yaml"
    before = path.read_text()
    status, body = call(setup_agent(root), "POST", "/rigs/guitar_vocal/layout", json={"layout": {
        "channels": [{"name": "guitar", "input": "guitar-in"}, {"name": "vocal", "input": "guitar-in"}]}})
    assert status == 200, body
    after = path.read_text()
    assert yaml.safe_load(after)["channels"][1]["input"] == "guitar-in"
    assert after.splitlines()[:14] == before.splitlines()[:14]  # the file's own comments
    assert body["takes_effect"] == "next start" and body["running"] is False


def test_a_layout_the_compiler_refuses_is_409_and_writes_nothing(root):
    before = files_of(root)
    status, body = call(setup_agent(root), "POST", "/rigs/guitar_vocal/layout", json={"layout": {
        "channels": [{"name": "guitar", "input": "nowhere-in"}, {"name": "vocal"}]}})
    assert status == 409 and body["code"] == "rig_problem", body
    assert "nowhere-in" in body["reason"]
    assert files_of(root) == before


@pytest.mark.parametrize("body", [{}, {"layout": []}, {"layout": {"chain": []}},
                                  {"layout": {"channels": [{"name": "a"}, {"name": "a"}]}},
                                  {"layout": {"channels": [{"name": "a", "chain": []}]}},
                                  {"layout": {"amp": {"plugin": "nam"}}}])
def test_a_layout_of_the_wrong_shape_is_400_and_writes_nothing(root, body):
    before = files_of(root)
    assert call(setup_agent(root), "POST", "/rigs/guitar_vocal/layout", json=body)[0] == 400
    assert files_of(root) == before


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
