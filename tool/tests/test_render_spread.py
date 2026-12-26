"""electric-octave-up against itself, rendered again and again, and the pieces
of its chain alone, to find what makes it differ from itself and whether it
ever renders NaN.

Written for gx_detune_ (CI, 2 Nov: `electric-octave-up.json rendered unusable
audio: non_finite`, three times, each passing when re-run unchanged). Its
pitch shifter reads one float past the end of two arrays in every hop, and
when the heap left a NaN, an Inf or a large value there the output was NaN
from that hop on (2026-11-03, tool/spikes/gx_detune_nan/). The null tests
rendered such a NaN once more, and this file allowed it and no other.

#423 removed the plugin. The frozen electric-octave-up and electric_board,
the two rigs that ran it unbypassed, run Rubber Band's live shifter in its
place, the octave the rigs use, and nothing is rendered twice any more. So
the same renders now ask more: no render of any target may be NaN at all.

What is rendered, `RENDERS` times each, with the null tests' own stimulus:

- electric-octave-up as `nulltest --all` renders it: the rig through its
  master (`render.rig_channels`) and the v1 config whole;
- electric_board's rig, for comparison: it runs the shifter twice, at the
  plugin's defaults;
- each plugin of electric-octave-up's chain alone, with the rig's settings,
  compiled as the compiler compiles a one-plugin mono channel, and not
  bypassed, since a bypassed plugin alone would measure only Sushi's bypass.

Each target's row goes into a table that `conftest.pytest_terminal_summary`
prints at the end of the run (`spread_table.py`): the CI container's log is
the only place it can be read.

What is asserted is only what the measurement rests on: every render
completes, and is finite.

**Opt-in.** The full table is 480 renders, about a minute of CI, so it
is marked `spread` and deselected unless `SUSHI_RIG_SPREAD=1` (conftest):
not skipped, which the container job would fail on. To print the table
again, in the image:

    docker run --rm -e SUSHI_RIG_SPREAD=1 sushi-rig-ci python -m pytest -rs -m spread

What runs by default is the guard, `test_the_octave_up_alone_renders_finite`:
the octave up alone, `GUARD_RENDERS` times, with the same assertion.
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
import subprocess
import time

import pytest
import yaml

np = pytest.importorskip("numpy")

import spread_table  # noqa: E402
from rig_fixtures import FROZEN_SOUND, frozen, frozen_v1  # noqa: E402
from sushi_rig import rigfile  # noqa: E402
from sushi_rig.analysis import first_non_finite  # noqa: E402
from sushi_rig.nulltest import compare, fingerprint, from_dict  # noqa: E402
from sushi_rig.paths import checkout_root  # noqa: E402
from sushi_rig.render import (  # noqa: E402
    Stimulus, channels_of, prepare_stimulus, render_offline, rig_channels, sushi_argv,
)
from sushi_rig.verify import sushi_env  # noqa: E402

ROOT = checkout_root()
SUSHI = ROOT / "sushi"
# The frozen copies (rig_fixtures.py), which are these two rigs as they were
# when this was measured, but for the octave pair #423 moved to Rubber Band:
# the targets below are built from electric-octave-up's chain as this file is
# imported, so on the committed file a save that renamed a plugin would stop
# the whole suite at collection. The rigs are priced against the frozen rigs'
# own references (rig_fixtures.FROZEN_SOUND, #144), which do not follow the
# committed rigs: the committed electric_board lost its octave pair (#152),
# and electric-octave-up is retired. Its v1 config is read from the frozen
# copy too, and priced against nothing (`_targets`).
OCTAVE_UP = frozen("electric-octave-up")
BOARD = frozen("electric_board")

# Forty of each: twelve targets at about a quarter of a second a render, and
# a fingerprint for each distinct one, is two to four minutes. A NaN in one
# render in a few hundred, which is what CI's history suggests, may well not
# show in forty; what forty does show is which pieces differ from themselves.
RENDERS = 40

# The null tests' own sweep: what `nulltest` and the references use.
STIMULUS = Stimulus()

# And the rig's plugins/: every config the compiler writes has the master's
# limiter in it, which Sushi loads from there, as it does every plugin here.
needs_sushi = pytest.mark.skipif(
    not SUSHI.exists() or not (ROOT / "plugins").is_dir(),
    reason="needs the Sushi binary and the rig's plugins",
)


def _raw(path) -> dict:
    return yaml.safe_load(path.read_text())


def _compiled(raw: dict) -> tuple[str, dict]:
    """A rig as the null tests render it: compiled as `up --rig` loads it, the
    master alone (`render.rig_channels`), for a rig given as a dict."""
    rig = rigfile.parse_rig(raw)
    spec, fixed = rigfile.compile_rig(rig)
    ((name, view),) = rigfile.heard(rigfile.emit_compiled(rig, spec, fixed))
    return name, view


def _as_nulltest(path) -> tuple[str, dict]:
    (channel,) = rig_channels(path)
    return channel.name, channel.config


def _v1(path) -> tuple[str, dict]:
    (channel,) = channels_of(json.loads(path.read_text()), path)
    return channel.name, channel.config


def _alone(entry: dict) -> tuple[str, dict]:
    """One plugin of the chain, with its settings, unbypassed, on a mono
    channel as the compiler builds one (its copy to stereo after it when it is
    mono), through the master."""
    entry = {k: v for k, v in entry.items() if k != "bypassed"}
    return _compiled({
        "kind": "rig", "schema_version": 1, "name": f"alone-{entry['name']}",
        "channels": [{"name": "board", "input": "guitar-in", "width": "mono", "chain": [entry]}],
        "master": {"output": "monitor-out", "chain": []},
    })


SECTION_CONFIGS = "the configs, as the null tests render them"
SECTION_ALONE = "each plugin of electric-octave-up's chain alone, its settings, not bypassed"


def _targets() -> list[tuple[str, str, object, str | None]]:
    """(section, what, a builder of (name, config), the reference file to compare against)."""
    found = [
        (SECTION_CONFIGS, "electric-octave-up (rig)", lambda: _as_nulltest(OCTAVE_UP),
         FROZEN_SOUND / "electric-octave-up.yaml"),
        # No reference: config/retired/sound/'s `.v1-mono` is of this config
        # as it was, with gx_detune_ (#423), and no frozen one is kept.
        (SECTION_CONFIGS, "electric-octave-up.json (v1)", lambda: _v1(frozen_v1("electric-octave-up")),
         None),
        (SECTION_CONFIGS, "electric_board (rig)", lambda: _as_nulltest(BOARD), FROZEN_SOUND / "electric_board.yaml"),
    ]
    for entry in _raw(OCTAVE_UP)["channels"][0]["chain"]:
        plugin = entry["uri"].rsplit("/", 1)[-1].split("#")[0].rsplit(":", 1)[-1]
        label = f"{plugin} [{entry['name']}]"
        found.append((SECTION_ALONE, label, (lambda e=entry: _alone(e)), None))
    return found


TARGETS = _targets()


def _spread(values) -> float | None:
    return None if not values else float(max(values) - min(values))


def _measure(section, what, build, reference, renders, tmp_path, request):
    """Render one target `renders` times; add its row to the table; fail on
    any render that is not finite."""
    name, config = build()
    path = tmp_path / f"{name}.json"
    path.write_text(json.dumps(config, indent=2))
    # Written once: every render of a target is fed the same file.
    prepared = prepare_stimulus(tmp_path / "stimulus", STIMULUS)

    non_finite, prints = [], []
    # Fingerprinted once per distinct render: a render identical bit for bit
    # measures the same, and most of these targets render identically.
    by_digest: dict = {}
    started = time.monotonic()
    for _ in range(renders):
        out = render_offline(path, ROOT, tmp_path / "work", sushi_bin=str(SUSHI), prepared=prepared)
        rendered = out["rendered"]
        bad = ~np.isfinite(rendered)  # once per render; everything below reads it
        first = first_non_finite(bad)
        if first is not None:
            frame, channel = first
            non_finite.append((frame, channel, int(bad.sum())))
            continue
        digest = hashlib.sha1(np.ascontiguousarray(rendered).tobytes()).hexdigest()
        if digest not in by_digest:
            by_digest[digest] = fingerprint(rendered, out["sample_rate"], config=name,
                                            stimulus=out["stimulus"],
                                            stimulus_samples=out["stimulus_samples"])
        prints.append(by_digest[digest])
    seconds = (time.monotonic() - started) / renders

    note = ""
    if reference and prints:
        expected, tolerance = from_dict(yaml.safe_load(reference.read_text()))
        against = [compare(expected, fp, tolerance) for fp in prints]
        outside = sum(1 for found in against if found)
        worst = max(against, key=len)
        note = (f"against {reference.relative_to(ROOT)}: {outside} of {len(prints)} finite renders outside its tolerance"
                + (f"; the worst: {'; '.join(str(f) for f in worst[:3])}"
                   + (f"; and {len(worst) - 3} more" if len(worst) > 3 else "") if worst else ""))

    bands = None
    if prints:
        bands = tuple(_spread([fp.bands[i].level_dbfs for fp in prints]) for i in range(len(prints[0].bands)))
    spread_table.rows(request.config).append(spread_table.Row(
        section=section, what=what, renders=renders, non_finite=tuple(non_finite),
        distinct=len(by_digest),
        rms=_spread([fp.rms_dbfs for fp in prints]), peak=_spread([fp.peak_dbfs for fp in prints]),
        channel_rms=(tuple(_spread([fp.channel_rms_dbfs[c] for fp in prints])
                           for c in range(len(prints[0].channel_rms_dbfs))) if prints else None),
        bands=bands,
        band_names=tuple(f"{b.low_hz / 1000:g}k" if b.low_hz >= 1000 else f"{b.low_hz:g}"
                         for b in (prints[0].bands if prints else ())),
        delays=tuple(sorted({fp.delay_samples for fp in prints if fp.delay_samples is not None})),
        seconds_per_render=seconds, note=note,
    ))
    assert non_finite == [], (
        f"{what}: {len(non_finite)} of {renders} render(s) not finite: "
        + ", ".join(f"from frame {frame}, channel {channel}" for frame, channel, _ in non_finite)
    )


@needs_sushi
@pytest.mark.slow
@pytest.mark.spread
@pytest.mark.parametrize("section, what, build, reference", TARGETS, ids=[t[1] for t in TARGETS])
def test_rendered_again_and_again(section, what, build, reference, tmp_path, request):
    _measure(section, what, build, reference, RENDERS, tmp_path, request)


# The default run's guard: a handful of renders, about a second, of the piece
# that rendered NaN when it was gx_detune_, asserting none does now.
GUARD_RENDERS = 5


@needs_sushi
@pytest.mark.slow
def test_the_octave_up_alone_renders_finite(tmp_path, request):
    (target,) = [t for t in TARGETS if t[1] == "lv2-rubberband [octave_up]"]
    _, what, build, reference = target
    _measure("the guard, in every run: the octave up alone", what, build, reference,
             GUARD_RENDERS, tmp_path, request)


def _tree(pid: int) -> list[int]:
    """`pid` and its descendants, from /proc."""
    found, todo = [], [pid]
    while todo:
        p = todo.pop()
        found.append(p)
        try:
            for task in os.listdir(f"/proc/{p}/task"):
                with open(f"/proc/{p}/task/{task}/children") as f:
                    todo.extend(int(c) for c in f.read().split())
        except OSError:
            pass
    return found


def _threads(pids: list[int]) -> dict[tuple[int, int], tuple[str, int]]:
    """{(pid, tid): (name, user + system clock ticks)} for every thread of `pids`."""
    seen = {}
    for pid in pids:
        try:
            tasks = os.listdir(f"/proc/{pid}/task")
        except OSError:
            continue
        for tid in tasks:
            try:
                with open(f"/proc/{pid}/task/{tid}/stat") as f:
                    stat = f.read()
            except OSError:
                continue
            name = stat[stat.index("(") + 1:stat.rindex(")")]
            fields = stat[stat.rindex(")") + 2:].split()
            seen[(pid, int(tid))] = (name, int(fields[11]) + int(fields[12]))
    return seen


@needs_sushi
@pytest.mark.slow
@pytest.mark.spread
def test_the_threads_of_an_offline_render(tmp_path, request):
    """Whether Sushi's offline frontend renders on more than one thread: its
    source says the file is processed on the calling thread, chunk by chunk
    (`OfflineFrontend::_run_blocking`), before the event dispatcher, which runs
    LV2 workers, is even started (`ConcreteSushi::start`). Measured by reading
    /proc while electric-octave-up renders: every thread seen, and the CPU
    each had used at the last look before Sushi exited."""
    name, config = _as_nulltest(OCTAVE_UP)
    path = tmp_path / f"{name}.json"
    path.write_text(json.dumps(config, indent=2))
    stimulus_wav, out_wav = prepare_stimulus(tmp_path, STIMULUS).path, tmp_path / "rendered.wav"
    process = subprocess.Popen(sushi_argv(path, stimulus_wav, out_wav, str(SUSHI)), cwd=ROOT,
                               env=sushi_env(ROOT), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    last: dict = {}
    most = 0
    while process.poll() is None:
        now = _threads(_tree(process.pid))
        if now:
            last.update(now)
            most = max(most, len(now))
        time.sleep(0.002)
    assert process.returncode == 0
    busy = sorted(last.items(), key=lambda kv: -kv[1][1])
    ticks = os.sysconf("SC_CLK_TCK")
    summary = ", ".join(f"{n} {t / ticks:.2f}s" for (_, _), (n, t) in busy[:6])
    spread_table.rows(request.config).append(spread_table.Row(
        section="threads of one offline render of electric-octave-up (/proc)",
        what=f"{len(last)} threads seen, at most {most} at once", renders=0, non_finite=(),
        distinct=0, rms=None, peak=None, channel_rms=None, bands=None, band_names=(), delays=(),
        seconds_per_render=0.0, note=f"CPU by thread, busiest first: {summary}",
    ))
