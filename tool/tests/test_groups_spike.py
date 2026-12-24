"""Recording groups on Sushi 1.3.0 (#400): the spike's measurements.

Sonny's layout: Sushi's eight outputs are the master (out 0-1) and three
stereo recording groups (out 2-3, 4-5, 6-7); any channel in any group or in
none; a group's stem is the sum of its channels, and a channel in no group
is heard through the master only. Nothing of it is built. The prototype is
`tool/spikes/groups/groups.py`, off the shipped path, and what was found is
in `tool/spikes/groups/README.md`.

What these hold, on CI's Sushi 1.3.0 (the slow ones; rig-container.yml):

- **Two tracks on one engine output are added**, so option (b), channels
  sharing a group's bus with no group track, gives a sum, but of the
  channels *before* their level and pan, since those are their sends'.
- **Option (a), a group track**, gives the channels at their level and pan,
  and with the group tracks after every channel and before the master, an
  impulse reaches the master, and the group's stem, on the sample it went
  in, as one through no group does. Placed before its channels, or after
  the master, a group is one chunk (64 samples) late: the two controls,
  which show this test can see the delay it is looking for.
- **What you hear does not change**: the grouped rig's master nulls against
  the same rig with no groups, and the stems plus the channels in no group
  add up to the master before its limiter.
- **An idle group track's CPU**, on the dummy frontend, roughly: CI's
  runner, not the laptop.

Rendered offline, bus 0 at a time (`groups.view`), since the offline
frontend has one stereo bus: the same graph each time, with only the bus
being listened to moved to bus 0. Every send still runs.
"""

from __future__ import annotations

import importlib.util
import json
import socket
import subprocess
import sys
import time
import warnings

import pytest
import yaml

np = pytest.importorskip("numpy")

from sushi_rig import rigfile  # noqa: E402
from sushi_rig.paths import checkout_root  # noqa: E402
from sushi_rig.render import Stimulus, offline_problem, render_offline  # noqa: E402

ROOT = checkout_root()
SUSHI = ROOT / "sushi"
# The chains below and the master's limiter are LV2, loaded from plugins/.
needs_sushi = pytest.mark.skipif(
    not SUSHI.exists() or not (ROOT / "plugins").is_dir(),
    reason="needs the Sushi binary and the rig's plugins",
)


def _spike():
    path = ROOT / "tool" / "spikes" / "groups" / "groups.py"
    spec = importlib.util.spec_from_file_location("groups_spike", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


groups = _spike()

SR = 48000
# Sushi's AUDIO_CHUNK_SIZE: include/sushi/constants.h:33, from CMake's
# SUSHI_AUDIO_BUFFER_SIZE_DEFAULT (CMakeLists.txt:66). A send that lands
# after its return has run is this late (return_plugin.cpp:59-60).
CHUNK = 64
# A copy, or the same sums in another order, to float32 rounding.
EXACT = 1e-6
# A sum worked out here from the gains the config holds, against Sushi's own:
# Sushi turns a normalised gain into dB and dB into linear in float32.
GAINED = 1e-5
# A send's gain is smoothed over 20 ms from its default (GAIN_SMOOTHING_TIME,
# include/sushi/constants.h:43); the arithmetic below starts after it.
SETTLED = SR // 10


class Distinct(Stimulus):
    """The default sweep on the left, and on the right the same sweep inverted
    and 6 dB down, so a channel that took the wrong input cannot match."""

    def render(self, sample_rate: int):
        fed = super().render(sample_rate).copy()
        fed[:, 1] *= -0.5
        return fed


LEFT_AT, RIGHT_AT, IMPULSE = 2000, 7000, 0.25


class Impulses(Stimulus):
    """One impulse on the left, at `LEFT_AT`, and one on the right, at
    `RIGHT_AT`: two inputs whose arrival can be read to the sample."""

    def render(self, sample_rate: int):
        fed = np.zeros((int(sample_rate * self.duration_s), 2))
        fed[LEFT_AT, 0] = IMPULSE
        fed[RIGHT_AT, 1] = IMPULSE
        return fed


def chain(*plugins: tuple[str, str]) -> list[dict]:
    return [{"name": name, "uri": uri} for name, uri in plugins]


MDA = "http://drobilla.net/plugins/mda/"
EQ = "http://distrho.sf.net/plugins/3BandEQ"

# Named by input and amp, as Sonny names channels (#400, 24 Dec (4)). The
# neural amp runs outside Sushi and is not in CI's image, so each "nam"
# channel has an mda amp in its place: what is measured is the routing.
# Levels low enough that the master's limiter, transparent below -1 dBFS,
# never acts: checked below, not assumed.
RIG = {
    "kind": "rig", "schema_version": 1, "name": "grouped",
    "channels": [
        {"name": "in1_nam", "input": "in-1", "width": "mono", "level": -12.0,
         "chain": chain(("in1_amp", MDA + "Combo"), ("in1_eq", EQ))},
        {"name": "in1_dry", "input": "in-1", "width": "mono", "level": -9.0, "pan": -40, "chain": []},
        {"name": "in2_nam", "input": "in-2", "width": "mono", "level": -12.0, "pan": 30,
         "chain": chain(("in2_amp", MDA + "Overdrive"), ("in2_delay", MDA + "Delay"))},
        {"name": "in2_dry", "input": "in-2", "width": "mono", "level": -6.0, "chain": chain(("in2_eq", EQ))},
        {"name": "mic", "input": "mic-in", "width": "mono", "level": -6.0,
         "chain": chain(("mic_dynamics", MDA + "Dynamics"), ("mic_deess", MDA + "DeEss"),
                        ("mic_limiter", MDA + "Limiter"))},
    ],
    "master": {"output": "monitor-out", "chain": []},
}
# Group a: input 1 amped and dry, one of them panned. Group b: the mic alone.
# Group c: nothing, an idle group. Input 2's two channels in no group.
GROUPS = {"a": ["in1_nam", "in1_dry"], "b": ["mic"], "c": []}
UNGROUPED = ["in2_nam", "in2_dry"]
# Which offline input stands in for each channel's socket: iD14 input 1 on
# the left, input 2 on the right, the mic on the left.
INPUTS = {"in1_nam": 0, "in1_dry": 0, "in2_nam": 1, "in2_dry": 1, "mic": 0}

IMPULSE_RIG = {
    "kind": "rig", "schema_version": 1, "name": "impulses",
    "channels": [
        {"name": "in1_dry", "input": "in-1", "width": "mono", "chain": []},
        {"name": "in2_dry", "input": "in-2", "width": "mono", "chain": []},
    ],
    "master": {"output": "monitor-out", "chain": []},
}
IMPULSE_GROUPS = {"a": ["in1_dry"], "b": [], "c": []}
IMPULSE_INPUTS = {"in1_dry": 0, "in2_dry": 1}


def peak(x) -> float:
    return float(np.max(np.abs(x)))


def arrivals(x) -> list[int]:
    """The samples of `x` (one channel) that are not silent: an impulse
    passed through a chain-less channel is one sample, wherever it lands."""
    return [int(i) for i in np.flatnonzero(np.abs(x) > 1e-4)]


def render(tmp, name: str, config: dict, stimulus: Stimulus):
    problem = offline_problem(config)
    assert problem is None, problem
    path = tmp / f"{name}.json"
    path.write_text(json.dumps(config))
    return render_offline(path, ROOT, tmp / name, stimulus=stimulus, sushi_bin=str(SUSHI))["rendered"]


def gained(config: dict, tap, channel: str):
    """What `channel`'s send(s) pass on of its track's output `tap`, at the
    gains `config` gives them."""
    left, right = groups.send_gains(config, channel)
    return tap * np.array([left, right])


def tell(what: str) -> None:
    """A measurement, said in the run's warnings summary, which is where CI's
    log shows it when the test passes."""
    print(what)
    warnings.warn(f"#400 groups spike: {what}", UserWarning)


# --------------------------------------------------------------------------- #
# The prototype's shape (no Sushi): this is what the slow tests render
# --------------------------------------------------------------------------- #

def test_the_prototype_puts_three_groups_between_the_channels_and_the_master():
    rig = groups.parse(RIG)
    config = groups.compile_grouped(rig, GROUPS)
    names = [t["name"] for t in config["tracks"]]
    channels = [c["name"] for c in RIG["channels"]]
    assert names == channels + ["group_a", "group_b", "group_c", rigfile.MASTER]
    outputs = {t["name"]: t["outputs"] for t in config["tracks"]}
    assert all(outputs[c] == [] for c in channels), "no channel keeps a stem of its own"
    assert [outputs[g] for g in ("master", "group_a", "group_b", "group_c")] == [
        [{"engine_bus": bus, "track_bus": 0}] for bus in (0, 1, 2, 3)
    ], "the master on out 0-1, the groups on 2-3, 4-5 and 6-7: all eight"
    to = groups.destinations(config)
    assert to == {
        "in1_nam_send": "group_a_return", "in1_dry_send": "group_a_return", "in1_dry_send_r": "group_a_return",
        "in2_nam_send": "master_return", "in2_nam_send_r": "master_return", "in2_dry_send": "master_return",
        "mic_send": "group_b_return",
        "group_a_send": "master_return", "group_b_send": "master_return", "group_c_send": "master_return",
    }
    # Every view the slow tests render is one the offline frontend can host.
    for bus in range(4):
        assert offline_problem(groups.view(config, bus, INPUTS)) is None


def test_the_prototype_refuses_a_fourth_group_and_a_channel_in_two():
    rig = groups.parse(RIG)
    with pytest.raises(rigfile.RigFileError, match="4 groups"):
        groups.compile_grouped(rig, {"a": [], "b": [], "c": [], "d": []})
    with pytest.raises(rigfile.RigFileError, match="'mic' is in group 'a' and 'b'"):
        groups.compile_grouped(rig, {"a": ["mic"], "b": ["mic"]})
    with pytest.raises(rigfile.RigFileError, match="'in3_nam', which is no channel"):
        groups.compile_grouped(rig, {"a": ["in3_nam"]})


def test_the_shipped_compiler_is_untouched_by_the_prototype():
    """The prototype lifts the three-channel limit only while it compiles:
    afterwards `parse_rig` refuses five channels as it always has, and the
    frozen rigs compile to the same JSON as before it ran."""
    from rig_fixtures import FROZEN

    def compiled() -> dict:
        out = {}
        for path in sorted(FROZEN.glob("*.yaml")):
            rig = rigfile.parse_rig(yaml.safe_load(path.read_text()))
            out[path.name] = json.dumps(rigfile.emit_compiled(rig, *rigfile.compile_rig(rig)), sort_keys=True)
        return out

    before = compiled()
    assert before, "no frozen rigs read"
    groups.compile_grouped(groups.parse(RIG), GROUPS)
    assert compiled() == before
    with pytest.raises(rigfile.RigFileError, match="at most 3 channels"):
        rigfile.parse_rig(RIG)


# --------------------------------------------------------------------------- #
# The renders, made once for the module
# --------------------------------------------------------------------------- #

@pytest.fixture(scope="module")
def heard(tmp_path_factory):
    """Every render the sweep tests compare, by name."""
    tmp = tmp_path_factory.mktemp("groups")
    rig = groups.parse(RIG)
    sweep = Distinct(duration_s=2.0)
    shipped = groups.shipped(rig)  # each channel's own output on a bus of its own
    flat = groups.flat(rig)
    grouped = groups.compile_grouped(rig, GROUPS)
    direct = groups.compile_direct(rig, GROUPS)
    out = {"configs": {"grouped": grouped, "flat": flat}}
    out["flat"] = render(tmp, "flat", groups.view(flat, 0, INPUTS), sweep)
    out["flat_again"] = render(tmp, "flat_again", groups.view(flat, 0, INPUTS), sweep)
    out["grouped"] = render(tmp, "grouped", groups.view(grouped, 0, INPUTS), sweep)
    out["grouped_pre"] = render(tmp, "grouped_pre", groups.view(grouped, 0, INPUTS, pre_limiter=True), sweep)
    for index, name in enumerate(GROUPS):
        bus = groups.group_bus(index)
        out[f"stem_{name}"] = render(tmp, f"stem_{name}", groups.view(grouped, bus, INPUTS), sweep)
        if GROUPS[name]:
            # In (b) an empty group is a bus nothing is on: there is no track.
            out[f"direct_{name}"] = render(tmp, f"direct_{name}", groups.view(direct, bus, INPUTS), sweep)
    for index, channel in enumerate(RIG["channels"]):
        name = channel["name"]
        out[f"tap_{name}"] = render(tmp, f"tap_{name}", groups.view(shipped, 1 + index, INPUTS), sweep)
    # Something came out, on both sides, from every channel, or every
    # comparison below is between silences.
    for name in [c["name"] for c in RIG["channels"]]:
        tap = out[f"tap_{name}"]
        assert peak(tap[:, 0]) > 1e-3 and peak(tap[:, 1]) > 1e-3, f"{name} is silent"
    return out


@pytest.fixture(scope="module")
def impulses(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("impulses")
    rig = groups.parse(IMPULSE_RIG)
    fed = Impulses(duration_s=0.256)  # 192 chunks
    out = {"flat": render(tmp, "flat", groups.view(groups.flat(rig), 0, IMPULSE_INPUTS), fed)}
    for order in groups.ORDERS:
        config = groups.compile_grouped(rig, IMPULSE_GROUPS, order=order)
        out[f"{order}_master"] = render(tmp, f"{order}_master", groups.view(config, 0, IMPULSE_INPUTS), fed)
        out[f"{order}_stem"] = render(tmp, f"{order}_stem", groups.view(config, 1, IMPULSE_INPUTS), fed)
    return out


# --------------------------------------------------------------------------- #
# 1. How a group is built: (b) shares an engine bus, (a) is a group track
# --------------------------------------------------------------------------- #

@needs_sushi
@pytest.mark.slow
def test_option_b_two_tracks_on_one_engine_output_are_added(heard):
    """`AudioEngine::_copy_audio_from_tracks` adds every connection into its
    engine channel (`engine_out.add`, audio_engine.cpp:1190-1198): group a's
    bus with its two channels on it is each channel's own output, summed."""
    both = heard["tap_in1_nam"] + heard["tap_in1_dry"]
    error = peak(heard["direct_a"] - both)
    tell(f"(b) two tracks on one engine bus against their sum: {error:.2e}")
    assert error < EXACT, f"two tracks on one engine output are not their sum: off by {error:.3g}"


@needs_sushi
@pytest.mark.slow
def test_option_b_stem_is_the_channels_before_their_level_and_pan_and_option_a_after(heard):
    """A channel's level and pan are its sends' (rigfile.py's docstring), so
    a track's own output is the channel before them. Option (b)'s stem is
    that sum; option (a)'s, the group track's, is the channels as the master
    hears them. For a group whose channels are not at 0 dB and centred, the
    two differ by the mix."""
    grouped = heard["configs"]["grouped"]
    a = heard["stem_a"][SETTLED:]
    as_heard = sum(gained(grouped, heard[f"tap_{c}"], c) for c in GROUPS["a"])[SETTLED:]
    error = peak(a - as_heard)
    tell(f"(a) group a's stem against its channels at their level and pan: {error:.2e}")
    assert error < GAINED, f"(a)'s stem is not its channels at their level and pan: off by {error:.3g}"
    b = heard["direct_a"][SETTLED:]
    apart = peak(b - a) / peak(a)
    tell(f"(b)'s stem against (a)'s, relative to (a)'s peak: {apart:.3f}")
    assert apart > 0.5, f"(b)'s stem is within {apart:.3g} of (a)'s: the levels in this rig should show"


# --------------------------------------------------------------------------- #
# 2. Order: no group lands a chunk late
# --------------------------------------------------------------------------- #

@needs_sushi
@pytest.mark.slow
def test_an_impulse_through_a_group_reaches_the_master_and_the_stem_on_the_sample_it_went_in(impulses):
    """Group tracks after every channel and before the master: in1_dry, in
    group a, and in2_dry, in none, arrive at the master on the samples they
    went in, as both do with no groups; and group a's stem has in1_dry on
    that sample too, and nothing of in2_dry."""
    for name in ("flat", "proposed_master"):
        for side in (0, 1):
            got = arrivals(impulses[name][:, side])
            assert got == [LEFT_AT, RIGHT_AT], f"{name}, side {side}: impulses at {got}"
            assert impulses[name][LEFT_AT, side] == pytest.approx(IMPULSE, abs=EXACT)
    stem = impulses["proposed_stem"]
    for side in (0, 1):
        assert arrivals(stem[:, side]) == [LEFT_AT], f"the stem's side {side}: {arrivals(stem[:, side])}"
        assert stem[LEFT_AT, side] == pytest.approx(IMPULSE, abs=EXACT)
    assert peak(impulses["proposed_master"] - impulses["flat"]) < EXACT
    tell(f"impulses through group a and through no group, at the master: {arrivals(impulses['proposed_master'][:, 0])}"
         f", at the stem: {arrivals(stem[:, 0])}, sent at {[LEFT_AT, RIGHT_AT]}")


@needs_sushi
@pytest.mark.slow
def test_a_group_before_its_channels_is_a_chunk_late_in_its_stem_and_the_master(impulses):
    """The control: a group track ahead of its channels has run when they
    send to it, so they reach its return a chunk later
    (return_plugin.cpp:59-60), and the master later by as much."""
    for side in (0, 1):
        assert arrivals(impulses["groups_first_master"][:, side]) == [LEFT_AT + CHUNK, RIGHT_AT]
        assert arrivals(impulses["groups_first_stem"][:, side]) == [LEFT_AT + CHUNK]


@needs_sushi
@pytest.mark.slow
def test_a_group_after_the_master_is_a_chunk_late_in_the_master_only(impulses):
    """The other control: after the master, a group's stem is on time and
    its send to the master lands a chunk late."""
    for side in (0, 1):
        assert arrivals(impulses["after_master_master"][:, side]) == [LEFT_AT + CHUNK, RIGHT_AT]
        assert arrivals(impulses["after_master_stem"][:, side]) == [LEFT_AT]


# --------------------------------------------------------------------------- #
# 3. What you hear does not change
# --------------------------------------------------------------------------- #

@needs_sushi
@pytest.mark.slow
def test_the_grouped_master_nulls_against_the_same_rig_without_groups(heard):
    again = peak(heard["flat_again"] - heard["flat"])
    error = peak(heard["grouped"] - heard["flat"])
    tell(f"master, grouped against no groups: {error:.2e} (two renders with no groups: {again:.2e}; "
         f"master peak {peak(heard['flat']):.3f})")
    assert again < EXACT, (f"two renders of the same rig differ by {again:.3g}: a chain here is not "
                           "deterministic, and the null below cannot be read")
    assert error < EXACT, f"the master with groups differs from the master without by {error:.3g}"


@needs_sushi
@pytest.mark.slow
def test_the_stems_and_the_channels_in_no_group_add_up_to_the_master_before_its_limiter(heard):
    grouped = heard["configs"]["grouped"]
    pre = heard["grouped_pre"]
    threshold = 10 ** (rigfile.LIMITER_CEILING_DBFS / 20)
    assert peak(pre) < threshold, (f"the mix peaks at {peak(pre):.3f}, over the limiter's {threshold:.3f}: "
                                   "this test's levels are to be lowered, so the limiter does not act")
    # Below its threshold the limiter passes the mix bit for bit
    # (tool/spikes/master_limiter/), so the master is the mix before it.
    assert peak(heard["grouped"] - pre) < EXACT
    assert peak(heard["stem_c"]) == 0.0, "the idle group's stem is not silent"
    b = gained(grouped, heard["tap_mic"], "mic")
    assert peak((heard["stem_b"] - b)[SETTLED:]) < GAINED
    total = heard["stem_a"] + heard["stem_b"] + heard["stem_c"] + sum(
        gained(grouped, heard[f"tap_{c}"], c) for c in UNGROUPED)
    error = peak((pre - total)[SETTLED:])
    tell(f"the stems plus the channels in no group, against the master before its limiter: {error:.2e}")
    assert error < GAINED, f"the stems and the ungrouped channels miss the mix by {error:.3g}"


# --------------------------------------------------------------------------- #
# 4. Cost, roughly, on CI's runner
# --------------------------------------------------------------------------- #

def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _started(config_path, port: int, cwd) -> subprocess.Popen:
    """Sushi on its dummy frontend (ten channels, real time, gRPC), with its
    timings on. In `cwd`, where it writes timings.txt as it exits."""
    from sushi_rig.verify import sushi_env

    proc = subprocess.Popen([str(SUSHI), "-d", "-c", str(config_path), f"--grpc-address=localhost:{port}",
                             "--timing-statistics"],
                            cwd=cwd, env=sushi_env(ROOT), stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    deadline = time.monotonic() + 20
    while True:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                return proc
        except OSError:
            if proc.poll() is not None:
                said = proc.stderr.read().decode(errors="replace")[-1500:]
                pytest.fail(f"Sushi exited {proc.returncode} before its gRPC answered: {said}")
            assert time.monotonic() < deadline, "Sushi's gRPC never answered"
            time.sleep(0.1)


def _stopped(proc: subprocess.Popen) -> None:
    proc.terminate()
    try:
        proc.wait(10)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(5)


# What a group track may cost and still be called cheap: a hundredth of a
# chunk (13.3 us of 1333 us), about a third of what GxTuner costs running
# (MANIFEST, the tuner's spike: 4.3-5.0 us). It holds a return and a send.
CHEAP = 0.01


@needs_sushi
@pytest.mark.slow
def test_a_grouped_rig_loads_as_compiled_and_an_idle_group_costs_little(tmp_path):
    """The whole of Sonny's layout, all eight outputs, loaded by Sushi
    1.3.0's dummy frontend (ten channels; the rig's JACK frontend has
    eight, untested here): every send's destination as compiled. Then
    Sushi's own timings of each group track over three seconds: group a
    with a channel in it, b and c idle. Rough, and CI's runner's."""
    pytest.importorskip("elkpy")
    from sushi_rig import live
    from sushi_rig.agent import connect_quietly
    from sushi_rig.verify import diff_state

    rig = groups.parse(IMPULSE_RIG)
    config = groups.compile_grouped(rig, IMPULSE_GROUPS)
    path = tmp_path / "grouped.json"
    path.write_text(json.dumps(config))
    port = _free_port()
    address = f"localhost:{port}"
    proc = _started(path, port, tmp_path)
    try:
        c = connect_quietly(address)
        try:
            captured = live.capture(address, c)
            assert diff_state(config, captured) == [], "the grouped rig as compiled is what runs"
            for name in IMPULSE_GROUPS:
                track = groups.group_track(name)
                assert captured["tracks"][track] == [groups.group_return(name), groups.group_send(name)]
            time.sleep(1.0)
            c.timings.reset_all_timings()
            time.sleep(3.0)
            # elkpy's getters give (average, max, min), each a fraction of
            # one chunk's time (tool/spikes/tuner/probe.py, `timings`).
            costs = {}
            for track in ["in1_dry", "in2_dry", *map(groups.group_track, IMPULSE_GROUPS), rigfile.MASTER]:
                average, high, _ = c.timings.get_track_timings(c.audio_graph.get_track_id(track))
                costs[track] = (average, high)
            engine = c.timings.get_engine_timings()
            main = engine[0] if isinstance(engine, tuple) else engine
        finally:
            live.close_controller(c)
    finally:
        _stopped(proc)
    budget_us = 1e6 * CHUNK / SR
    said = ", ".join(f"{t} {a * budget_us:.2f} us (max {h * budget_us:.1f})" for t, (a, h) in costs.items())
    tell(f"Sushi's timings a chunk on CI's runner, dummy frontend: {said}; "
         f"engine {main.average * budget_us:.1f} us of {budget_us:.0f}")
    for name in IMPULSE_GROUPS:
        average, _ = costs[groups.group_track(name)]
        assert average > 0.0, f"no timing for group {name!r}: were Sushi's timings on?"
        assert average < CHEAP, (f"group {name!r} costs {average * budget_us:.2f} us a chunk, "
                                 f"over {CHEAP * budget_us:.1f}")
