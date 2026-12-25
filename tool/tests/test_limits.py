"""Profile limits (#178): a parameter's safe range, in its profile, held on
every path a value gets in by.

The validator's rules on a `limit` (profile.py, "Limits"); limits.py's
arithmetic; the compiler holding a rig file's values and its pedals' ranges
to it, said as warnings; and the agent refusing a set past it through POST
/live/parameter(s), an undo and a switch's step, holding a preset's stored
values to it, and looking which plugin a processor is up once per change of
the processors, not per knob. Against a stand-in Sushi: what Sushi would
answer is the fake's. The page's knobs are test_ui_limits.py's.

The facts are real: `fixtures/probe_*.json` is `probe` run against the
installed bundles, and the profiles are the committed ones.
"""

from __future__ import annotations

import asyncio
import copy
import json
import shutil
import threading
import types
from pathlib import Path

import pytest
import yaml

from sushi_rig import limits, rigfile
from sushi_rig.limits import Limit
from sushi_rig.profile import dump_profile, errors, limit_of, load_profile, validate, warnings

HERE = Path(__file__).parent
REPO = HERE.resolve().parents[1]
PROFILES = HERE.parent / "examples" / "profiles"
ECHO = "http://guitarix.sourceforge.net/plugins/gxechocat#echocat"
TAPE = "http://guitarix.sourceforge.net/plugins/gxtape#tape"


def facts(name: str) -> dict:
    return json.loads((HERE / "fixtures" / f"probe_{name}.json").read_text())


def codes(findings) -> list[str]:
    return [f.code for f in findings]


def echocat() -> dict:
    return load_profile(PROFILES / "gxechocat.yaml")


def parameter(profile: dict, name: str) -> dict:
    return next(p for p in profile["parameters"] if p["name"] == name)


# --------------------------------------------------------------------------- #
# The profiles that carry one
# --------------------------------------------------------------------------- #

LIMITED = {
    "gxechocat.yaml": ("gxechocat", {"Output": (0.0, 1.5), "Input": (0.0, 0.5)}),
    "calf-envelope-filter.yaml": ("calf-envelope-filter", {"Input Gain": (0.015625, 4.0),
                                                           "Output Gain": (0.015625, 4.0)}),
    "calf-multichorus.yaml": ("calf-multichorus", {"Input Gain": (0.015625, 4.0), "Output Gain": (0.015625, 4.0)}),
    "string-machine-chorus.yaml": ("string-machine-chorus", {"Wet gain": (-60.0, 6.0), "Dry gain": (-60.0, 6.0)}),
}


@pytest.mark.parametrize("file", sorted(LIMITED))
def test_the_dangerous_profiles_are_limited_clean_and_canonical(file):
    probe, expected = LIMITED[file]
    profile = load_profile(PROFILES / file)
    assert errors(validate(profile, facts(probe))) == []
    assert not [f for f in validate(profile, facts(probe)) if "limit" in f.code]
    assert {p["name"]: limit_of(p) for p in profile["parameters"] if limit_of(p)} == expected
    assert dump_profile(profile) == (PROFILES / file).read_text()


def test_a_limit_is_one_line_in_its_canonical_place():
    text = (PROFILES / "gxechocat.yaml").read_text()
    assert "    limit: {value: {min: 0.0, max: 1.5}, provenance: draft}\n" in text
    block = text.split("  - name: Output\n", 1)[1].split("\n\n", 1)[0]
    assert block.rstrip().endswith("limit: {value: {min: 0.0, max: 1.5}, provenance: draft}"), \
        "after every other judgement"


def test_every_level_control_stays_inside_the_limits_it_drives():
    """The page's own knob for each: GxEchoCat's Level tops out at 1.17,
    unity on the guitar (measured), under Output's 1.5."""
    for file in LIMITED:
        profile = load_profile(PROFILES / file)
        held = {p["name"]: limit_of(p) for p in profile["parameters"] if limit_of(p)}
        for control in profile.get("controls") or []:
            for drive in control["drives"]["value"]:
                if drive["parameter"] in held:
                    low, high = held[drive["parameter"]]
                    assert low <= drive["at_0"] <= high and low <= drive["at_1"] <= high, (file, control["id"])


# --------------------------------------------------------------------------- #
# The validator
# --------------------------------------------------------------------------- #

def with_limit(value, provenance="draft", name="Output") -> dict:
    profile = echocat()
    parameter(profile, name)["limit"] = {"value": value, "provenance": provenance}
    return profile


def test_a_limit_is_a_judgement_never_a_fact():
    found = validate(with_limit({"min": 0.0, "max": 1.5}, "fact"), facts("gxechocat"))
    assert "fact-not-derivable" in codes(errors(found))


@pytest.mark.parametrize("value, why, read", [
    ({"min": 0.0, "max": 5.0}, "outside", (0.0, 5.0)),  # read, and no more than the range by `Limit.bounds`
    ({"min": -1.0, "max": 1.0}, "outside", (-1.0, 1.0)),
    ({"min": 1.5, "max": 1.5}, "must be below", None),
    ({"min": 1.5, "max": 1.0}, "must be below", None),
    ({"min": "0", "max": 1.0}, "must be a number", None),
    ({"min": 0.0}, "must be a number", None),
    ({"min": True, "max": 1.0}, "must be a number", None),
    ({"min": 0.0, "max": float("inf")}, "must be a number", None),
    ([0.0, 1.5], "is a mapping of min and max", None),
])
def test_a_limit_that_is_not_two_numbers_inside_the_range_is_refused(value, why, read):
    found = errors(validate(with_limit(value), facts("gxechocat")))
    assert any(f.code == "bad-value" and why in f.message for f in found), [str(f) for f in found]
    assert limit_of(parameter(with_limit(value), "Output")) == read, "what is not two numbers is not read as a limit"


def test_a_limit_with_a_key_of_its_own_is_refused():
    found = errors(validate(with_limit({"min": 0.0, "max": 1.5, "top": 2}), facts("gxechocat")))
    assert any("top" in f.message for f in found)


def test_a_toggle_cannot_be_limited():
    profile = load_profile(PROFILES / "gxts9.yaml")
    parameter(profile, "BYPASS")["limit"] = {"value": {"min": 0.0, "max": 1.0}, "provenance": "draft"}
    assert "limit-not-allowed" in codes(errors(validate(profile, facts("gxts9"))))


def test_a_limit_needs_its_range_restated_for_the_compiler():
    profile = with_limit({"min": 0.0, "max": 1.5})
    del parameter(profile, "Output")["facts"]
    assert "limit-needs-range" in codes(errors(validate(profile, facts("gxechocat"))))


def test_a_default_outside_the_limit_is_warned_of():
    found = validate(with_limit({"min": 0.0, "max": 0.5}), facts("gxechocat"))  # Output's default is 1
    assert "limit-excludes-default" in codes(warnings(found))


def test_a_control_that_drives_past_a_limit_is_refused():
    """Level drives Output from 0.725 to 1.17: under a limit of 1, its top is past it."""
    found = errors(validate(with_limit({"min": 0.0, "max": 1.0}), facts("gxechocat")))
    assert [f.code for f in found] == ["outside-limit"]
    assert "1.17" in found[0].message and "Output" in found[0].message


# --------------------------------------------------------------------------- #
# limits.py
# --------------------------------------------------------------------------- #

# As the agent and the compiler load them: from the folder, each knowing its file.
ECHO_LIMITS = {ECHO: limits.load(PROFILES)[ECHO]}
OUTPUT = ECHO_LIMITS[ECHO]["Output"]


def test_a_limit_is_normalised_over_sushis_range_else_the_profiles():
    assert OUTPUT.bounds() == (0.0, 0.375), "Output's range is 0 to 4"
    assert OUTPUT.bounds(0.0, 2.0) == (0.0, 0.75), "Sushi's range, where read, is the one used"
    assert OUTPUT.held(0.375) is None and OUTPUT.held(0.375 + 1e-7) is None, "met, or met to a float's error"
    assert OUTPUT.held(1.0) == 0.375 and OUTPUT.held(0.5) == 0.375
    bare = Limit("x", "y", 1.0, 2.0, None, None, None, None)
    assert bare.bounds() is None and bare.held(1.0) is None, "no range known: nothing to say"


def test_stored_values_are_held_and_each_said():
    values = {"Output": 1.0, "Input": 0.25, "Sustain": 1.0}
    held, said = limits.hold("echo", ECHO_LIMITS[ECHO], values)
    assert held == {"Output": 0.375, "Input": 0.25, "Sustain": 1.0}
    assert said == ["echo Output: GxEchoCat's Output is held to 0 to 1.5 by its profile (gxechocat.yaml): "
                    "4 is past it, so it plays at 1.5"]


def test_a_table_reads_again_only_when_a_profile_changes(tmp_path, monkeypatch):
    shutil.copy(PROFILES / "gxechocat.yaml", tmp_path / "gxechocat.yaml")
    loads = []
    real = limits.load
    monkeypatch.setattr(limits, "load", lambda d, problems=None: loads.append(d) or real(d, problems))
    table = limits.Table(tmp_path)
    assert set(table.get()) == {ECHO} and table.names() == {"Output", "Input"}
    table.get()
    assert len(loads) == 1, "nothing changed: not read again"
    shutil.copy(PROFILES / "gxtape.yaml", tmp_path / "gxtape.yaml")
    assert set(table.get()) == {ECHO} and len(loads) == 2, "a file added is read"
    (tmp_path / "gxechocat.yaml").unlink()
    assert table.get() == {} and table.names() == frozenset()


# --------------------------------------------------------------------------- #
# The compiler: a rig file's values and its pedals' ranges
# --------------------------------------------------------------------------- #

def echo_rig(output: float, midi: dict | None = None) -> rigfile.Rig:
    raw = {"kind": "rig", "schema_version": 1, "name": "test",
           "channels": [{"name": "guitar", "input": "guitar-in", "width": "mono",
                         "chain": [{"name": "echo", "uri": ECHO, "parameters": {"Output": output, "Sustain": 0.9}}]}],
           "master": {"output": "monitor-out"}}
    if midi:
        raw["midi"] = midi
    return rigfile.parse_rig(raw)



def test_a_rig_file_past_a_limit_comes_up_at_it_and_says_so():
    """Clamped, not refused: a rig saved before the limit must still come up
    on stage (#178)."""
    rig = echo_rig(1.0)
    spec, fixed = rigfile.compile_rig(rig, limits=ECHO_LIMITS)
    assert fixed["processors"]["echo"]["parameters"] == {"Output": 0.375, "Sustain": 0.9}
    config = rigfile.emit_compiled(rig, spec, fixed)
    [echo] = [state for state in config["initial_state"] if state["processor"] == "echo"]
    assert echo["parameters"] == {"Output": 0.375, "Sustain": 0.9}, "what Sushi loads"
    said = rigfile.compile_warnings(config)
    assert said == ["the rig file sets echo Output: GxEchoCat's Output is held to 0 to 1.5 by its profile "
                    "(gxechocat.yaml): 4 is past it, so it plays at 1.5"]
    assert rig.settings["echo"]["parameters"]["Output"] == 1.0, "the file's own value is left as it was"


def test_the_checkouts_limits_are_the_compilers_own():
    assert rigfile.compile_rig(echo_rig(1.0))[1]["processors"]["echo"]["parameters"]["Output"] == 0.375


def test_a_rig_inside_its_limits_compiles_exactly_as_before():
    rig = echo_rig(0.25)
    spec, fixed = rigfile.compile_rig(rig, limits=ECHO_LIMITS)
    assert "limited" not in fixed
    config = rigfile.emit_compiled(rig, spec, fixed)
    assert rigfile.LIMITED not in (config.get("_meta") or {})
    assert config == rigfile.emit_compiled(rig, *rigfile.compile_rig(rig, limits={}))


def test_routing_only_holds_nothing():
    assert "limited" not in rigfile.compile_rig(echo_rig(1.0), routing_only=True)[1]


def test_a_pedal_sweeping_a_limited_parameter_is_held_to_the_limit():
    """Sushi moves a mapped parameter itself, with no agent in the path, so
    the mapping's own range is what holds it."""
    midi = {"controller": "pad", "controls": [{"control": "knob", "parameter": "guitar/echo/Output"}]}
    controller = {"port": "x:y", "channel": "all", "controls": {"knob": ("cc", 20)}}
    rig = echo_rig(0.25, midi)
    spec, fixed = rigfile.compile_rig(rig, controller, limits=ECHO_LIMITS)
    [mapping] = spec.midi["cc_mappings"]
    assert (mapping["min_range"], mapping["max_range"]) == (0.0, 0.375)
    config = rigfile.emit_compiled(rig, spec, fixed)
    [said] = rigfile.compile_warnings(config)
    assert said == ("midi: knob sweeps echo Output over 0 to 1 (normalised); GxEchoCat's Output is held "
                    "to 0 to 1.5 by its profile (gxechocat.yaml), so it sweeps 0 to 0.375")
    spec, _ = rigfile.compile_rig(rig, controller, limits={})
    assert (spec.midi["cc_mappings"][0]["min_range"], spec.midi["cc_mappings"][0]["max_range"]) == (0.0, 1.0)


def test_a_live_switch_says_what_the_next_rigs_limits_hold():
    """No `up` runs, so the switch's answer says it (agent.py)."""
    config = rigfile.emit_compiled(echo_rig(1.0), *rigfile.compile_rig(echo_rig(1.0), limits=ECHO_LIMITS))
    assert rigfile.ignored_warnings(config, rigfile.LIMITED) == rigfile.compile_warnings(config)


# --------------------------------------------------------------------------- #
# The agent
# --------------------------------------------------------------------------- #

aiohttp = pytest.importorskip("aiohttp")
from aiohttp.test_utils import TestClient, TestServer  # noqa: E402

from sushi_rig.agent import UNKNOWN_RUN_KEEP, Agent, AgentError, Switching  # noqa: E402
from sushi_rig.library import PROFILES_DIR  # noqa: E402

# A run the state file names (`Agent._sushi_run`): which plugin each processor
# is is kept for the Sushi of this run only.
UP = {"verdict": "running", "running": True, "config_name": "board", "message": "board, up 2m",
      "started_at": "2026-12-24T10:00:00+00:00", "pgid": 4100, "children": {"sushi": {"pid": 4101, "alive": True}}}


class EchoLive:
    """A Sushi with a channel `board` carrying `echo` (GxEchoCat), `tape`
    (GxTape) and the channel's send, answering as `live.py`'s reads do,
    each processor's id and each parameter's range among them. Every call
    must use the request's open connection."""

    def __init__(self, ranges: bool = True):
        self.calls, self.opened, self.closed = [], [], []
        self.ranges = ranges
        self.session = {
            "echo": {"track": "board", "uri": ECHO, "uid": None, "type": "lv2"},
            "tape": {"track": "board", "uri": TAPE, "uid": None, "type": "lv2"},
            "board_send": {"track": "board", "uri": None, "uid": "sushi.testing.send", "type": "internal"},
        }
        self.ids = {"board": 1, "echo": 2, "tape": 3, "board_send": 4}
        self.domain = {("echo", "Output"): (0.0, 4.0), ("echo", "Input"): (0.0, 1.0)}
        self.values_of = {
            "echo": {"parameters": {"Output": 0.25, "Input": 0.25, "Sustain": 0.5}, "bypassed": False},
            "tape": {"parameters": {"Drive": 0.25, "Gain": 0.5}, "bypassed": False},
            "board_send": {"parameters": {"gain": 0.8333}, "bypassed": False},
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

        def info(name):
            out = {"automatable": True}
            if self.ranges:
                out.update(zip(("min", "max"), self.domain.get((processor, name), (0.0, 1.0))))
            return out

        return {"chains": {"board": list(self.session)}, "ids": dict(self.ids),
                "parameters": None if parameters is None else {n: info(n) for n in parameters},
                "value": None if parameters is None else parameters.get(parameter)}

    def walk(self, connection, *args):
        self._enter("walk", connection)
        return {"chains": {"board": list(self.session)}}

    def set_parameter(self, connection, processor, parameter, value):
        self._enter("set_parameter", connection, processor, parameter, value)
        self.values_of[processor]["parameters"][parameter] = value

    def sets(self):
        return [c[1:] for c in self.calls if c[0] == "set_parameter"]

    def looks(self):
        return sum(1 for c in self.calls if c[0] == "plugins")


def call(agent, method, path, **kwargs):
    async def go():
        async with TestClient(TestServer(agent.app())) as client:
            response = await client.request(method, path, **kwargs)
            return response.status, await response.json()

    return asyncio.run(go())


@pytest.fixture
def served(tmp_path):
    """An agent on a checkout at `tmp_path` with the real GxEchoCat and
    GxTape profiles, and its stand-in Sushi."""
    profiles = tmp_path / PROFILES_DIR
    profiles.mkdir(parents=True)
    for name in ("gxechocat.yaml", "gxtape.yaml"):
        shutil.copy(REPO / PROFILES_DIR / name, profiles / name)
    fake = EchoLive()
    config = {"midi": {"cc_mappings": []}}
    fake.described = copy.deepcopy(UP)  # what the state file says: a test may start another Sushi
    agent = Agent(root=tmp_path, live=fake, describe=lambda: copy.deepcopy(fake.described),
                  switching=Switching(read_state=lambda: state_of(fake.described),
                                      read_config=lambda path: copy.deepcopy(config)))
    yield agent, fake, tmp_path
    agent._executor.shutdown(wait=True, cancel_futures=True)


def state_of(described: dict) -> dict:
    """The state file `described` was read from: a run's start, its process
    group and its children's pids, whatever its verdict; nothing when absent."""
    if isinstance(described, Exception):
        raise described
    if described.get("verdict") == "absent":
        return {}
    children = {name: child["pid"] for name, child in (described.get("children") or {}).items()}
    return {"config": "running.json", "started_at": described.get("started_at"), "pgid": described.get("pgid"),
            "children": children}


def set_one(agent, processor, parameter, value):
    return call(agent, "POST", "/live/parameter", json={"processor": processor, "parameter": parameter, "value": value})


def test_a_set_past_a_limit_is_refused_with_why_and_nothing_is_set(served):
    agent, fake, _ = served
    status, body = set_one(agent, "echo", "Output", 1.0)
    assert status == 400
    assert body["reason"] == ("echo Output: GxEchoCat's Output is held to 0 to 1.5 by its profile (gxechocat.yaml): "
                              "4 is past it, so it was not set (normalised 1; at full scale it is dangerously loud)")
    assert fake.sets() == []
    status, body = set_one(agent, "echo", "Output", 0.375)
    assert status == 200, body
    assert fake.sets() == [("echo", "Output", 0.375)], "the limit itself is inside it"


def test_sushis_own_range_is_the_one_a_value_is_read_over(served):
    agent, fake, _ = served
    fake.domain[("echo", "Output")] = (0.0, 2.0)  # as if Sushi said so: 1.5 is 0.75 of it
    assert set_one(agent, "echo", "Output", 0.7)[0] == 200
    assert set_one(agent, "echo", "Output", 0.8)[0] == 400
    fake.ranges = False  # a Sushi that gives none: the profile's range, 0 to 4
    assert set_one(agent, "echo", "Output", 0.4)[0] == 400
    assert set_one(agent, "echo", "Output", 0.3)[0] == 200


def test_a_batch_with_one_past_a_limit_is_refused_whole(served):
    agent, fake, _ = served
    status, body = call(agent, "POST", "/live/parameters",
                        json={"processor": "echo", "parameters": {"Sustain": 0.9, "Input": 0.75}})
    assert status == 400 and "Input is held to 0 to 0.5" in body["reason"]
    assert fake.sets() == [], "all or none"


def test_a_parameter_no_profile_limits_never_costs_a_look(served):
    """A send's gain, a strip, the master: the knob's stream is as before."""
    agent, fake, _ = served
    for value in (0.5, 0.6, 0.7):
        assert set_one(agent, "board_send", "gain", value)[0] == 200
        assert set_one(agent, "tape", "Drive", value)[0] == 200
    assert fake.looks() == 0


def test_which_plugin_a_processor_is_is_looked_up_once_until_the_processors_change(served):
    agent, fake, _ = served
    for value in (0.1, 0.2, 0.3, 0.35):
        assert set_one(agent, "echo", "Output", value)[0] == 200
    assert fake.looks() == 1, "one read of the session for a knob's whole stream"
    agent._record("add", {"track": "board", "uri": TAPE, "name": "tape2"}, None)
    assert set_one(agent, "echo", "Output", 0.3)[0] == 200
    assert fake.looks() == 2, "an add: read again"
    agent._record("rig", {"rig": "next", "how": "live"}, None)
    assert set_one(agent, "echo", "Output", 0.3)[0] == 200
    assert fake.looks() == 3, "a switch: read again"


def test_a_processor_made_again_under_its_name_is_not_taken_for_the_old_one(served):
    """Kept by Sushi's id as well as the name: a remove and an add the agent
    was not told of (a CLI, another tool) still reads the session again."""
    agent, fake, _ = served
    assert set_one(agent, "echo", "Output", 1.0)[0] == 400
    fake.session["echo"] = {"track": "board", "uri": TAPE, "uid": None, "type": "lv2"}
    fake.ids["echo"] = 9
    assert set_one(agent, "echo", "Output", 1.0)[0] == 200, "GxTape has no Output limit"
    assert fake.looks() == 2


def test_a_start_or_restart_reads_which_plugin_each_is_again(served):
    agent, fake, _ = served
    assert set_one(agent, "echo", "Output", 0.3)[0] == 200

    async def ran(args):
        from sushi_rig.supervisor import Outcome
        return Outcome(ok=True, returncode=0, stdout="", stderr="")

    agent.run = ran
    asyncio.run(agent._lifecycle_steps([["restart"]]))
    assert set_one(agent, "echo", "Output", 0.3)[0] == 200
    assert fake.looks() == 2


def test_an_undo_that_would_put_a_value_back_past_a_limit_is_refused(served):
    """Output at full scale from before the limit: turned down, it cannot be
    undone back up to +78 dB."""
    agent, fake, _ = served
    fake.values_of["echo"]["parameters"]["Output"] = 1.0
    assert set_one(agent, "echo", "Output", 0.25)[0] == 200
    status, body = call(agent, "POST", "/undo")
    assert status in (400, 409), body
    assert "held to 0 to 1.5" in body["reason"]
    assert fake.values_of["echo"]["parameters"]["Output"] == 0.25, "left where the player put it"


def test_a_switchs_step_past_a_limit_is_refused():
    """A switch's steps are the compiled next rig's, held at compile; one
    that is not (a config written by hand) fails, and the switch restarts."""
    fake = EchoLive()
    root = Path(__file__).resolve().parents[2]
    agent = Agent(root=root, live=fake, describe=lambda: dict(UP))
    origin = types.SimpleNamespace(method="POST", path="/rig/switch")
    step = rigfile.SwitchStep("parameter", {"processor": "echo", "parameter": "Output", "value": 1.0})

    async def go():
        connection = fake.connect()
        await agent._switch_step(origin, connection, step)

    try:
        with pytest.raises(AgentError, match="held to 0 to 1.5"):
            asyncio.run(go())
        assert fake.sets() == []
    finally:
        agent._executor.shutdown(wait=True, cancel_futures=True)


def test_a_switchs_structural_step_reads_which_plugin_each_is_again(served):
    """A remove, an add or a channel removed under a switch: the processors
    change, so the next set looks again, whether the step worked or not."""
    agent, fake, _ = served
    assert set_one(agent, "echo", "Output", 0.3)[0] == 200
    origin = types.SimpleNamespace(method="POST", path="/rig/switch")
    step = rigfile.SwitchStep("remove_track", {"track": "gone"})

    async def go():
        await agent._switch_step(origin, fake.connect(), step)

    with pytest.raises(Exception, match="no track 'gone'"):
        asyncio.run(go())
    assert set_one(agent, "echo", "Output", 0.3)[0] == 200
    assert fake.looks() == 2


def save_preset(root: Path, parameters: dict) -> None:
    folder = root / "config" / "presets"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "gxechocat.yaml").write_text(yaml.safe_dump({
        "kind": "presets", "schema_version": 1, "plugin": {"uri": ECHO, "name": "GxEchoCat"},
        "presets": [{"name": "Loud", "saved": "2026-12-01", "parameters": parameters}]}))


def test_a_preset_saved_past_a_limit_loads_at_it_and_says_so(served):
    """Clamped, not refused: a preset saved before the limit still loads on
    stage, and the answer says what it held."""
    agent, fake, root = served
    save_preset(root, {"Output": 1.0, "Input": 0.25, "Sustain": 0.7})
    status, body = call(agent, "POST", "/live/preset", json={"processor": "echo", "preset": "Loud"})
    assert status == 200, body
    assert fake.values_of["echo"]["parameters"] == {"Output": 0.375, "Input": 0.25, "Sustain": 0.7}
    assert body["limited"] == ["echo Output: GxEchoCat's Output is held to 0 to 1.5 by its profile "
                               "(gxechocat.yaml): 4 is past it, so it plays at 1.5"]
    assert body["limited"][0] in body["said"]
    assert body["args"]["parameters"]["Output"] == 0.375, "logged, and undone, as what was set"


def test_a_preset_inside_its_limits_loads_as_it_was_saved(served):
    agent, fake, root = served
    save_preset(root, {"Output": 0.3, "Input": 0.4})
    status, body = call(agent, "POST", "/live/preset", json={"processor": "echo", "preset": "Loud"})
    assert status == 200 and body["limited"] == [] and body["said"] is None
    assert fake.values_of["echo"]["parameters"]["Output"] == 0.3


# --------------------------------------------------------------------------- #
# #409's review: the edges of a limit, a Sushi the agent did not start, an
# undo's values, and a limit that is not being held said so
# --------------------------------------------------------------------------- #

# The smallest step past a limit that is not a float's error (`limits.TOLERANCE`).
STEP = 2e-6


def test_a_value_a_step_past_a_limit_is_held_and_one_exactly_at_it_is_not():
    """Over Sushi's range and over the profile's, at the top and the bottom."""
    assert OUTPUT.held(0.75, 0.0, 2.0) is None, "exactly at 1.5 of Sushi's 0 to 2"
    assert OUTPUT.held(0.75 + STEP, 0.0, 2.0) == 0.75
    assert OUTPUT.held(0.375 + STEP) == 0.375, "over the profile's 0 to 4"
    gain = Limit("x", "Gain", 1.0, 2.0, 0.0, 4.0, None, None)
    assert gain.bounds() == (0.25, 0.5)
    assert gain.held(0.25) is None and gain.held(0.5) is None
    assert gain.held(0.25 - STEP) == 0.25 and gain.held(0.5 + STEP) == 0.5


def test_stored_values_a_step_past_a_limit_over_sushis_range_are_held_and_at_it_are_not():
    ranges = {"Output": (0.0, 2.0)}
    held, said = limits.hold("echo", ECHO_LIMITS[ECHO], {"Output": 0.75}, ranges)
    assert (held, said) == ({"Output": 0.75}, [])
    held, said = limits.hold("echo", ECHO_LIMITS[ECHO], {"Output": 0.75 + STEP}, ranges)
    assert held == {"Output": 0.75} and len(said) == 1


def test_a_live_set_a_step_past_a_limit_over_sushis_range_is_refused_and_at_it_is_set(served):
    agent, fake, _ = served
    fake.domain[("echo", "Output")] = (0.0, 2.0)  # 1.5 is 0.75 of it
    assert set_one(agent, "echo", "Output", 0.75 + STEP)[0] == 400
    assert fake.sets() == []
    assert set_one(agent, "echo", "Output", 0.75)[0] == 200
    assert fake.sets() == [("echo", "Output", 0.75)]
    status, _ = call(agent, "POST", "/live/parameters", json={"processor": "echo", "parameters": {"Output": 0.75 + STEP}})
    assert status == 400, "the batch's path too"


def test_a_preset_a_step_past_a_limit_is_held_and_one_at_it_is_not(served):
    agent, fake, root = served
    save_preset(root, {"Output": 0.375 + STEP})
    status, body = call(agent, "POST", "/live/preset", json={"processor": "echo", "preset": "Loud"})
    assert status == 200 and len(body["limited"]) == 1
    assert fake.values_of["echo"]["parameters"]["Output"] == 0.375
    save_preset(root, {"Output": 0.375})
    status, body = call(agent, "POST", "/live/preset", json={"processor": "echo", "preset": "Loud"})
    assert status == 200 and body["limited"] == []


def test_a_sushi_started_again_outside_the_agent_is_asked_which_plugin_each_is_again(served):
    """`up --direct` or `restart --direct`: Sushi gives ids per process, so
    the same layout has the same ids, and `echo` may now be EchoCat where it
    was GxTape. The run the state file names is part of what is kept."""
    agent, fake, _ = served
    fake.session["echo"] = {"track": "board", "uri": TAPE, "uid": None, "type": "lv2"}
    assert set_one(agent, "echo", "Output", 1.0)[0] == 200, "GxTape has no Output limit"
    assert set_one(agent, "echo", "Output", 0.9)[0] == 200
    assert fake.looks() == 1, "the same run: kept"
    fake.session["echo"] = {"track": "board", "uri": ECHO, "uid": None, "type": "lv2"}
    fake.described.update(started_at="2026-12-24T10:05:00+00:00", pgid=4200,
                          children={"sushi": {"pid": 4201, "alive": True}})
    status, body = set_one(agent, "echo", "Output", 1.0)
    assert status == 400 and "held to 0 to 1.5" in body["reason"], body
    assert fake.looks() == 2


class Ticks:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


@pytest.mark.parametrize("state", [{"verdict": "absent", "running": False}, OSError("unreadable")],
                         ids=["absent", "unreadable"])
def test_a_run_the_state_file_cannot_name_keeps_it_a_moment_only(served, state):
    """No state file, or one that will not read: a drag's sets read Sushi's
    session at most every `UNKNOWN_RUN_KEEP`, not on each step (#409's
    re-review), and not for longer, since any Sushi may be the one there."""
    agent, fake, _ = served
    agent._uri_clock = clock = Ticks()
    fake.described = state
    for value in (0.1, 0.2, 0.3):
        assert set_one(agent, "echo", "Output", value)[0] == 200
    assert fake.looks() == 1, "a drag: one look"
    clock.now += UNKNOWN_RUN_KEEP
    assert set_one(agent, "echo", "Output", 0.25)[0] == 200
    assert fake.looks() == 2, "and again once it has been kept a while"
    fake.described = copy.deepcopy(UP)
    assert set_one(agent, "echo", "Output", 0.2)[0] == 200
    assert fake.looks() == 3, "a run named now is another key"


def test_a_sushi_left_up_by_a_supervisor_that_went_is_still_its_run(served):
    """Orphaned: the state file names the run and `describe` says it is not
    running. The same run, kept, so a drag never looks twice."""
    agent, fake, _ = served
    agent._uri_clock = clock = Ticks()
    fake.described = {**copy.deepcopy(UP), "verdict": "orphaned", "running": False}
    for value in (0.1, 0.2, 0.3):
        clock.now += UNKNOWN_RUN_KEEP
        assert set_one(agent, "echo", "Output", value)[0] == 200
    assert fake.looks() == 1


def test_an_unheld_line_goes_with_its_processor(served):
    """A processor whose plugin could not be told, then removed or switched
    away: its line leaves /health with it (#409's re-review)."""
    agent, fake, _ = served
    fake.session["echo"] = {"track": "board", "uri": None, "uid": None, "type": "lv2"}
    assert set_one(agent, "echo", "Output", 1.0)[0] == 200
    assert len(agent.limits_status()["problems"]) == 1
    agent._plugins_changed()
    assert agent.limits_status()["problems"] == []


def test_a_processor_whose_plugin_cannot_be_told_is_let_through_and_said(served, capsys):
    """Failing open, as a parameter no profile limits is, but not quietly."""
    agent, fake, _ = served
    fake.session["echo"] = {"track": "board", "uri": None, "uid": None, "type": "lv2"}  # no path
    assert set_one(agent, "echo", "Output", 1.0)[0] == 200
    assert set_one(agent, "echo", "Output", 0.9)[0] == 200
    said = ("which plugin echo is could not be told from Sushi's session (it is not there, or has no path), "
            "so no profile limit is held on its Output")
    assert agent.limits_status()["problems"] == [said]
    assert capsys.readouterr().err.count(said) == 1, "on stderr once"
    status, health = call(agent, "GET", "/health")
    assert status == 200
    assert health["agent"]["limits"]["problems"] == [said]
    fake.session["echo"] = {"track": "board", "uri": ECHO, "uid": None, "type": "lv2"}
    agent._plugins_changed()
    assert set_one(agent, "echo", "Output", 0.3)[0] == 200
    assert agent.limits_status()["problems"] == [], "told again: no longer said"


def test_a_profile_that_says_limit_and_will_not_load_is_said(tmp_path, served):
    agent, _, root = served
    (root / PROFILES_DIR / "broken.yaml").write_text("plugin: {uri: urn:x}\nparameters:\n  - limit: [\n")
    problems: list = []
    assert ECHO in limits.load(root / PROFILES_DIR, problems)
    assert len(problems) == 1 and problems[0].startswith("broken.yaml mentions a limit but will not load (")
    assert set_one(agent, "echo", "Output", 0.3)[0] == 200
    status, health = call(agent, "GET", "/health")
    assert status == 200
    assert health["agent"]["limits"]["problems"] == problems
    (root / PROFILES_DIR / "quiet.yaml").write_text("not: [a profile\n")
    problems = []
    limits.load(root / PROFILES_DIR, problems)
    assert len(problems) == 1, "a file that says nothing of a limit has none to lose"


def test_undoing_a_remove_puts_its_values_back_held_to_the_limits_and_says_so(tmp_path):
    """A plugin removed with a value past its limit (set before the limit
    was): put back by undo at the limit, said, and logged as what was set."""
    import test_agent_edits as edits

    profiles = tmp_path / PROFILES_DIR
    profiles.mkdir(parents=True)
    text = (REPO / PROFILES_DIR / "gxts9.yaml").read_text()
    drive = "    label: {value: Drive, provenance: fact}\n"
    assert text.count(drive) == 1
    (profiles / "gxts9.yaml").write_text(text.replace(drive, drive + "    limit: {value: {min: 0.0, max: 0.5}, provenance: draft}\n"))
    agent, fake = edits.edit_agent(root=tmp_path)
    try:
        fake.values_of["drive"]["parameters"]["Drive"] = 0.9
        status, _ = edits.call(agent, "POST", "/live/remove", json={"processor": "drive"})
        assert status == 200
        status, body = edits.undo(agent)
        assert status == 200, body
        assert fake.values_of["drive"]["parameters"]["Drive"] == 0.5
        assert fake.values_of["drive"]["parameters"]["Level"] == 0.4
        said = [("drive Drive: GxTubeScreamer's Drive is held to 0 to 0.5 by its profile (gxts9.yaml): 0.9 is past it, "
                 "so it plays at 0.5")]
        assert body["state"]["limited"] == said
        assert body["args"]["parameters"] == {"Drive": 0.5, "Level": 0.4} and body["args"]["limited"] == said
    finally:
        agent._executor.shutdown(wait=True, cancel_futures=True)
