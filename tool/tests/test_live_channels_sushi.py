"""A channel put in and taken out of a running Sushi on JACK, live, beside a
channel that plays on (#400): what the agent's `add_track` and
`remove_track` steps do to the sound.

Sushi 1.3.0 runs on a dummy JACK server, as the probe of the same add runs
it (test_live_add_sushi.py, whose recorder, measurements and freewheel this
borrows), with a rig the compiler made (`rigfile.emit_rig`): `stays` on
input 0 playing throughout. Each time round, on one gRPC connection:

1. The next rig compiled, `live_N` added as a rig file adds it, and the
   switch planned (`rigfile.diff`, `add_tracks`): it must be one
   `add_track` step.
2. That step made, by the agent's own command, `live.add_live_track`: the
   track built silent, its sends pointed and bypassed, its stem and source
   connected, its sends ramped in.
3. Heard for half a second.
4. The way back planned (`remove_tracks`), one `remove_track` step, and
   made by `live.remove_live_track`: the sends ramped out, the track let go,
   `delete_track` alone.

Twice over, in two rigs:

- **Without recording groups**: `stays`, a synth channel `pad` (mda JX10,
  silent: it opens the MIDI input a synth channel added live plays from)
  and each `live_N` with a stem of its own on outputs 6 and 7. Even ones
  are plain (input 1 through mda Overdrive), odd ones synth channels (JX10
  on `pad`'s instrument, a keyboard connection on its MIDI input, and a
  note held by gRPC once it is in: the stand-in sequencer delivers no MIDI).
  Measured as the probe measures: the playing channel's stem is input 0 to
  float rounding for the whole run; the master less the playing channel is
  the new channel alone, at unity, one chunk (64 samples) late (Sushi has a
  track made live after the master); no step of its level in 2 ms bigger
  than a ramp's coming in or going out; nothing of it before its sends
  come in or once they are out.
- **With recording groups** `a` and `b`: `stays` in `a`, each `live_N` in
  `b` with no stem, plain and no plugins, so group `b`'s stem is its input
  at its sends' gain. Measured: group `a`'s stem untouched; group `b`'s is
  the new channel alone, a chunk late, ramped in and out with no step
  bigger than a ramp's, silent before and after; the master is exactly the
  two groups' stems, so nothing reaches it but through its group.

And neither may stop Sushi: every command is confirmed or read back within
`live.CONFIRM_TIMEOUT` (a stuck `delete_track`, as #190's probe saw with
processors taken off first, fails the test, and the fixture kills Sushi by
its process group), and Sushi holds the tracks it started with at the end.

The master's limiter is taken out of both rigs: it is the master's, never
touched by an add, and a limiter is not a sum, so with it the master could
not be taken apart into its channels to the sample.

Where: CI's rig container (as the probe). Not shown: the rig itself
(PipeWire, the iD14, the laptop), the graph's links (livechannel.py: the
recorder is linked to Sushi's inputs 0 and 1 from the start, as the agent
links a channel's input before Sushi connects it), and MIDI from a pickup.
"""

from __future__ import annotations

import copy
import json
import os
import socket
import subprocess
import time
import warnings

import pytest

from test_live_add_sushi import (CHUNK, EXACT, JACKD, MARGIN, MAX_LAG, MAX_STEP, NOTE, PERIOD, ROOT, SEQUENCER,
                                 SETTLE, SR, STANDIN, SUSHI, Recorder, _free_port, _stop, analyse, envelope,
                                 first_off, fit, largest_step, needs_rig_on_jack, shifted)

np = pytest.importorskip("numpy")

OVERDRIVE = "http://drobilla.net/plugins/mda/Overdrive"
JX10 = "http://drobilla.net/plugins/mda/JX10"
CYCLES = 20
HOLD_S = 0.5
AFTER_S = 0.25
BASELINE_S = 1.5


# --------------------------------------------------------------------------- #
# The rigs, compiled
# --------------------------------------------------------------------------- #

def base_rig(groups: bool) -> dict:
    stays = {"name": "stays", "input": "a-in", "width": "mono", "chain": []}
    raw = {"kind": "rig", "schema_version": 1, "name": "live-channels", "channels": [stays],
           "master": {"output": "monitor-out"}}
    if groups:
        raw["recording"] = {"groups": ["a", "b"]}
        stays["group"] = "a"
    else:
        raw["channels"].append({"name": "pad", "input": "midi", "device": "pickup",
                                "chain": [{"name": "pad_synth", "uri": JX10}]})
    return raw


def channel(index: int, groups: bool) -> dict:
    name = f"live_{index}"
    if groups:
        return {"name": name, "input": "b-in", "width": "mono", "group": "b", "chain": []}
    if index % 2:
        return {"name": name, "input": "midi", "device": "pickup", "chain": [{"name": f"{name}_synth", "uri": JX10}]}
    return {"name": name, "input": "b-in", "width": "mono", "chain": [{"name": f"{name}_drive", "uri": OVERDRIVE}]}


def compiled(raw: dict) -> dict:
    """`raw` compiled as the agent's switch sees a rig, its master's limiter
    taken out (the module's docstring says why)."""
    from sushi_rig import rigfile

    config = rigfile.emit_rig(rigfile.parse_rig(copy.deepcopy(raw)))
    for track in config["tracks"]:
        track["plugins"] = [p for p in track["plugins"] if p["name"] != rigfile.LIMITER]
    config["initial_state"] = [e for e in config["initial_state"] if e["processor"] != rigfile.LIMITER]
    return config


def test_the_rigs_compile_as_the_docstring_says():
    """The fast half: what each rig is, and that each add and its way back
    plan as one step, before any Sushi."""
    from sushi_rig import rigfile

    for groups in (False, True):
        running = compiled(base_rig(groups))
        names = [t["name"] for t in running["tracks"]]
        assert names == (["stays", "group_a", "group_b", "master"] if groups else ["stays", "pad", "master"])
        assert not any(p["name"] == rigfile.LIMITER for t in running["tracks"] for p in t["plugins"])
        for index in (0, 1):
            raw = base_rig(groups)
            raw["channels"].append(channel(index, groups))
            upcoming = compiled(raw)
            plan = rigfile.diff(running, upcoming, add_tracks=(f"live_{index}",))
            assert [s.op for s in plan.steps] == ["add_track"], plan
            args = plan.steps[0].args
            if groups:
                assert args["outputs"] == [] and args["inputs"][0]["engine_channel"] == 1
                assert args["state"][f"live_{index}_send"]["properties"]["destination_name"] == "group_b_return"
            elif index % 2:
                assert args["inputs"] == [] and args["keyboard"] == [{"port": 1, "channel": "all", "raw_midi": False}]
                assert args["outputs"] == [{"engine_bus": 3, "track_bus": 0}], "its stem on outputs 6 and 7"
            else:
                assert args["inputs"][0]["engine_channel"] == 1 and args["outputs"] == [
                    {"engine_bus": 3, "track_bus": 0}]
            back = rigfile.diff(upcoming, running, remove_tracks=(f"live_{index}",))
            assert [s.op for s in back.steps] == ["remove_track"], back


# --------------------------------------------------------------------------- #
# The grouped rig's measurements, pure: tested on signals whose answer is known
# --------------------------------------------------------------------------- #

def analyse_grouped(columns: dict, cycles: list[dict], baseline_end: int, xruns: list[int]) -> tuple[list[str], str]:
    """What a grouped run's recording shows. `stem` is group `a`'s stem (the
    playing channel's), `new` group `b`'s (the added channel's, after its
    sends), `master` the master; the added channel is plain, so its source is
    input 1 itself."""
    in0, in1 = columns["in0"], columns["in1"]
    group_a, group_b, master = columns["stem_l"], columns["new_l"], columns["master_l"]
    fitted = slice(int(0.25 * SR), baseline_end)
    d_a, g_a = fit(in0[fitted], group_a[fitted], MAX_LAG)
    lag_m, g_m = fit(group_a[fitted], master[fitted], MAX_LAG)
    tol = EXACT * float(np.max(np.abs(group_a[fitted])))
    problems: list[str] = []
    off = first_off(group_a - g_a * shifted(in0, d_a), tol, start=d_a + PERIOD)
    if off is not None:
        problems.append(f"group a's stem left input 0 at frame {off} ({off / SR:.3f} s): the playing channel touched")
    left = master - g_m * (shifted(group_a, lag_m) + shifted(group_b, lag_m))
    off = first_off(left, tol, start=d_a + PERIOD)
    if off is not None:
        problems.append(f"the master is not its two groups at frame {off} ({off / SR:.3f} s)")
    if xruns:
        problems.append(f"{len(xruns)} xrun(s), at frames {xruns[:10]}")
    lates, rows = [], []
    quiet_from = baseline_end
    for cyc in cycles:
        where = cyc["name"]
        steady = slice(cyc["on"] + SETTLE + MARGIN, cyc["off_call"])
        try:
            d_b, g_b = fit(in1[steady], group_b[steady], MAX_LAG)
        except ValueError as exc:
            problems.append(f"{where}: not in group b's stem once its send was un-bypassed ({exc})")
        else:
            late = d_b - d_a
            lates.append(late)
            source = shifted(in1, d_b)
            rise = largest_step(envelope(group_b, source, cyc["armed"], steady.start))
            fall = largest_step(envelope(group_b, source, steady.stop, cyc["off"] + SETTLE + MARGIN))
            residual = first_off(group_b - g_b * source, tol, start=steady.start, stop=steady.stop)
            rows.append(f"{where}: {late} samples later than the playing channel, send gain {g_b:.4f}, "
                        f"step in {rise:.2f}, step out {fall:.2f}; took {cyc['took']}")
            if late != CHUNK:
                problems.append(f"{where}: {late} samples later than the playing channel, not one chunk ({CHUNK})")
            if not abs(g_b - g_a) < 0.01:
                problems.append(f"{where}: in its group at gain {g_b:.4f}, the playing channel's is {g_a:.4f}")
            if not rise < MAX_STEP:
                problems.append(f"{where}: a click coming in: the send's gain stepped {rise:.2f} in 2 ms")
            if not fall < MAX_STEP:
                problems.append(f"{where}: a click going out: the send's gain stepped {fall:.2f} in 2 ms")
            if residual is not None:
                problems.append(f"{where}: group b's stem left its input at frame {residual} while it played")
        before = first_off(group_b, tol, start=quiet_from, stop=cyc["armed"])
        after = first_off(group_b, tol, start=cyc["off"] + SETTLE + MARGIN, stop=cyc["quiet_end"])
        if before is not None:
            problems.append(f"{where}: heard in group b at frame {before}, before its send was un-bypassed")
        if after is not None:
            problems.append(f"{where}: still in group b at frame {after}, after it was taken out")
        quiet_from = cyc["off"] + SETTLE + MARGIN
    summary = (f"live channels on JACK, grouped: input 0 to group a {d_a} frames at {g_a:.6f}, group to "
               f"master {lag_m} at {g_m:.6f}; added channels late by {sorted(set(lates))} samples; xruns "
               f"{len(xruns)}; {len(master) / SR:.1f} s recorded\n  " + "\n  ".join(rows))
    return problems, summary


def _simulated_grouped(*, cut: bool = False, late: int = CHUNK, dropout_at: int | None = None,
                       leak: bool = False, master_dropout_at: int | None = None, cycles: int = 3):
    rng = np.random.default_rng(11)
    n = int((BASELINE_S + cycles * 1.0 + 0.5) * SR)
    in0, in1 = 0.1 * rng.standard_normal(n), 0.1 * rng.standard_normal(n)
    group_a = shifted(in0, PERIOD)
    group_b = np.zeros(n)
    baseline_end = int(BASELINE_S * SR)
    plan, at = [], baseline_end
    for index in range(cycles):
        armed, on = at + int(0.05 * SR), at + int(0.05 * SR) + 2 * PERIOD
        off_call = on + int(HOLD_S * SR)
        off, quiet_end = off_call + 2 * PERIOD, off_call + 2 * PERIOD + int(AFTER_S * SR)
        gain = np.zeros(n)
        up, down = on + PERIOD + 17, off_call + PERIOD + 5
        ramp = 1 if cut else 480
        gain[up:up + ramp] = np.linspace(0.0, 1.0, ramp, endpoint=False) if ramp > 1 else 1.0
        gain[up + ramp:down] = 1.0
        gain[down:down + ramp] = np.linspace(1.0, 0.0, ramp, endpoint=False) if ramp > 1 else 0.0
        if leak and index == 1:
            gain[off + SETTLE + MARGIN + 100:off + SETTLE + MARGIN + 200] = 0.3
        group_b += shifted(in1, PERIOD + late) * gain
        plan.append({"name": f"live_{index}", "armed": armed, "on": on, "off_call": off_call, "off": off,
                     "quiet_end": quiet_end, "took": {}})
        at = quiet_end + int(0.05 * SR)
    if dropout_at is not None:
        group_a[dropout_at:dropout_at + CHUNK] = 0.0
    master = group_a + group_b
    if master_dropout_at is not None:
        master[master_dropout_at:master_dropout_at + CHUNK] = 0.0
    columns = {"in0": in0, "in1": in1, "master_l": master, "stem_l": group_a, "new_l": group_b}
    return columns, plan, baseline_end


def test_the_grouped_analysis_passes_a_clean_run_and_reads_its_numbers():
    columns, plan, baseline_end = _simulated_grouped()
    problems, summary = analyse_grouped(columns, plan, baseline_end, [])
    assert problems == [], problems
    assert f"input 0 to group a {PERIOD} frames" in summary and f"late by [{CHUNK}] samples" in summary


@pytest.mark.parametrize("change, said", [
    ({"cut": True}, "a click coming in"),
    ({"cut": True}, "a click going out"),
    ({"late": 0}, "0 samples later than the playing channel, not one chunk"),
    ({"dropout_at": int((BASELINE_S + 1.3) * SR)}, "group a's stem left input 0"),
    ({"master_dropout_at": int((BASELINE_S + 1.3) * SR)}, "the master is not its two groups"),
    ({"leak": True}, "live_1: still in group b"),
])
def test_the_grouped_analysis_names_what_is_wrong(change, said):
    columns, plan, baseline_end = _simulated_grouped(**change)
    problems, _ = analyse_grouped(columns, plan, baseline_end, [])
    assert any(said in p for p in problems), problems
    assert analyse_grouped(*_simulated_grouped(cycles=1), [7])[0] == ["1 xrun(s), at frames [7]"]


# --------------------------------------------------------------------------- #
# Sushi on JACK
# --------------------------------------------------------------------------- #

def _sushi_on_jack(tmp_path, config: dict, outputs: list[int]):
    """jackd on its dummy driver and Sushi on it with `config`, the recorder
    playing into inputs 0 and 1 and recording the outputs `outputs` (the
    master's two, then the playing channel's, then the new one's), paced.
    A generator: yields (address, recorder, sushi, logs), then stops each by
    its own handle."""
    import jack

    from sushi_rig.verify import sushi_env

    server = f"live-channels-{os.getpid()}"
    procs: list[subprocess.Popen] = []
    recorder = None
    logs = {"jackd": tmp_path / "jackd.log", "sushi": tmp_path / "sushi.log", "elk": tmp_path / "sushi-elk.log"}
    said: list[str] = []
    try:
        with open(logs["jackd"], "wb") as log:
            jackd = subprocess.Popen([JACKD, "--no-realtime", "-n", server, "-d", "dummy", "-r", str(SR),
                                      "-p", str(PERIOD)], stdout=log, stderr=subprocess.STDOUT,
                                     start_new_session=True)
        procs.append(jackd)
        deadline = time.monotonic() + 15
        while True:
            assert jackd.poll() is None, f"jackd exited: {logs['jackd'].read_text()[-2000:]}"
            try:
                jack.Client("live-channels-wait", servername=server, no_start_server=True).close()
                break
            except jack.JackError:
                assert time.monotonic() < deadline, "jackd never answered"
                time.sleep(0.1)
        path = tmp_path / "rig.json"
        path.write_text(json.dumps(config))
        port = _free_port()
        address = f"localhost:{port}"
        env = sushi_env(ROOT)
        if not SEQUENCER.exists():
            env["LD_PRELOAD"] = str(STANDIN)
        with open(logs["sushi"], "wb") as log:
            sushi = subprocess.Popen(
                [str(SUSHI), "-j", f"--server-name={server}", "-c", str(path), f"--grpc-address={address}",
                 "-L", str(logs["elk"])], cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT,
                start_new_session=True)
        procs.append(sushi)
        deadline = time.monotonic() + 30
        while True:
            try:
                socket.create_connection(("127.0.0.1", port), timeout=0.5).close()
                break
            except OSError:
                if sushi.poll() is not None or time.monotonic() > deadline:
                    raise AssertionError(
                        f"Sushi on JACK did not start (exit {sushi.poll()}): "
                        f"{logs['sushi'].read_text(errors='replace')[-1500:]}; its log: "
                        f"{logs['elk'].read_text(errors='replace')[-1500:] if logs['elk'].exists() else 'none'}")
                time.sleep(0.1)
        recorder = Recorder(server)
        recorder.client.activate()
        for i, out in enumerate(recorder.outs):
            recorder.client.connect(out, f"sushi:audio_input_{i}")
        for output, into in zip(outputs, recorder.ins):
            recorder.client.connect(f"sushi:audio_output_{output}", into)
        recorder.pace()
        time.sleep(0.5)
        recorder.recording = True
        yield address, recorder, sushi, logs
    finally:
        if recorder is not None:
            recorder.recording = False
            try:
                recorder.client.set_freewheel(False)
                recorder.client.deactivate()
                recorder.client.close()
            except Exception:  # noqa: BLE001 -- stopping anyway
                pass
        for proc in reversed(procs):
            how = _stop(proc)
            if how:
                said.append(f"{proc.args[0]} {how}")
    assert not said, "; ".join(said)


def _run(tmp_path, monkeypatch, groups: bool):
    """The cycles of the module's docstring, against Sushi; what was
    recorded and when each step was made."""
    pytest.importorskip("elkpy")
    pytest.importorskip("jack")
    from sushi_rig import live, rigfile
    from sushi_rig.agent import connect_quietly

    running = compiled(base_rig(groups))
    outputs = [0, 1, 2, 3, 4, 5] if groups else [0, 1, 2, 3, 6, 7]
    session = _sushi_on_jack(tmp_path, running, outputs)
    address, recorder, sushi, logs = next(session)
    try:
        # The frame at which each send's bypass was set, and to what: the
        # add sets it on before connecting anything and off at the end, the
        # removal on first. So the moments the channel starts coming in
        # and going out are read inside the agent's own two commands.
        bypasses: list[tuple[str, bool, int]] = []
        real = live.set_live_bypass

        def watched(processor, bypassed, *args, **kwargs):
            if processor.endswith(rigfile.SEND_SUFFIX):
                bypasses.append((processor, bool(bypassed), recorder.now()))
            return real(processor, bypassed, *args, **kwargs)

        def first(send: str, bypassed: bool, after: int) -> int:
            return min(at for name, state, at in bypasses if name == send and state is bypassed and at >= after)

        monkeypatch.setattr(live, "set_live_bypass", watched)
        time.sleep(BASELINE_S)
        baseline_end = recorder.now()
        cycles = []
        c = connect_quietly(address)
        try:
            time.sleep(0.5)  # elkpy's notice subscription up (#190's README)
            started_with = sorted(t.name for t in c.audio_graph.get_all_tracks())
            for index in range(CYCLES):
                raw = base_rig(groups)
                raw["channels"].append(channel(index, groups))
                upcoming = compiled(raw)
                name = f"live_{index}"
                synth = not groups and bool(index % 2)
                send = name + rigfile.SEND_SUFFIX
                (step,) = rigfile.diff(running, upcoming, add_tracks=(name,)).steps
                start = recorder.now()
                t0 = time.monotonic()
                live.add_live_track(step.args, controller=c)
                took = {"add": round(time.monotonic() - t0, 3)}
                on = recorder.now()
                if synth:
                    c.keyboard.send_note_on(c.audio_graph.get_track_id(name), 0, NOTE, 0.8)
                time.sleep(HOLD_S)
                (back,) = rigfile.diff(upcoming, running, remove_tracks=(name,)).steps
                assert back.op == "remove_track"
                t0 = time.monotonic()
                live.remove_live_track(name, controller=c)
                took["remove"] = round(time.monotonic() - t0, 3)
                off = recorder.now()
                time.sleep(AFTER_S)
                quiet_end = recorder.now()
                cycles.append({"name": name, "synth": synth, "start": start, "on": on, "off": off,
                               "armed": first(send, False, start), "off_call": first(send, True, on),
                               "quiet_end": quiet_end, "took": took})
            time.sleep(0.3)
            ended_with = sorted(t.name for t in c.audio_graph.get_all_tracks())
            kbd = [k.track for k in c.midi_controller.get_all_kbd_input_connections()]
        finally:
            live.close_controller(c)
        recorder.stop()
        alive = sushi.poll() is None
        columns = {name: recorder.column(name) for name in Recorder.COLUMNS}
        return columns, cycles, baseline_end, list(recorder.xruns), alive, started_with, ended_with, kbd, \
            recorder.full
    finally:
        session.close()


@needs_rig_on_jack
@pytest.mark.slow
@pytest.mark.parametrize("groups", [False, True], ids=["stems", "groups"])
def test_a_channel_added_and_removed_live_twenty_times_is_clean_and_leaves_the_playing_one_untouched(
        tmp_path, monkeypatch, groups):
    columns, cycles, baseline_end, xruns, alive, started, ended, kbd, full = _run(tmp_path, monkeypatch, groups)
    assert not full, "the recording ran out: raise test_live_add_sushi.RECORD_S"
    if groups:
        problems, summary = analyse_grouped(columns, cycles, baseline_end, xruns)
    else:
        # The probe's measurements: the added channel's own stem is its
        # source, and the master less the playing channel is it alone.
        problems, summary = analyse(columns, cycles, baseline_end, xruns)
    if not alive:
        problems.insert(0, "Sushi exited")
    if ended != started:
        problems.append(f"Sushi holds {ended} at the end, not the {started} it started with")
    if not groups and len(kbd) != 1:
        problems.append(f"keyboard connections left: {kbd} (only pad's should be)")
    took = [c["took"] for c in cycles]
    summary += ("\n  add took " + ", ".join(f"{t['add']:.2f}" for t in took) + " s; remove took "
                + ", ".join(f"{t['remove']:.2f}" for t in took) + " s")
    warnings.warn(summary)
    assert not problems, "\n".join(problems) + "\n\n" + summary
