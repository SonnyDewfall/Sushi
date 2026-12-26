"""Which rig files a test reads: the committed ones, or the frozen copies;
and the same for the machine's own set-up, machines/ and Patchbay/.

`config/rigs/` is the owner's: rigs are saved there from the web UI and
committed, whenever a sound changes. On 2026-11-12 one such commit (a new rig,
and a second channel on electric-chorus-2) failed eight tests that were right
about the code and had only pinned what two rig files held. So, the rule:

- A test may fail because the code is wrong, or because a committed rig is
  not a valid rig. It reads the committed rigs through this module, takes
  every one, and assumes nothing about what any of them holds: not how many
  there are, not their names, channels, plugins or values.
- A test that needs a rig it knows (one channel called board, an amp at
  -0.4 dB, two rigs that differ only in the amp's levels) reads a frozen one.
  The frozen set is test data. A frozen file changes only with the code that
  reads it (a field the format drops, say), in the commit that changes that
  code, and test_rig_fixtures.py pins each by checksum so that it does not
  change any other way.

**The frozen set**, all under fixtures/, each file byte for byte what master
held at c494625 (2026-11-07):

- `rigs/*.yaml`: the eleven rigs of config/rigs/ (`FROZEN`, `frozen(name)`),
  less the `version:` line under `meta:` each had, taken out when the format
  dropped the field (#143, 2026-11-26).
- `v1/*.json`: the eleven v1 configs of config/ those rigs were converted
  from (`FROZEN_V1`, `frozen_v1(name)`), and `v1/src/*.yaml`, config/src/'s
  three sources (`FROZEN_SRC`).
- But for #423 (2026-12-25), which removed gx_detune_: in each rig, v1
  config and source above that loaded it, its octave_down and octave_up are
  Rubber Band's live shifter, names and bypass as they were
  (test_rig_fixtures.py's CHECKSUMS says what they are set to).
- `machines/sonny-dewfall-XPS-9320.yaml`: the machine file (`FROZEN_MACHINE`)
  the frozen rigs are wired against, with the pw-dump capture it describes
  (fixtures/pw-dump-rig.json, there before this).
- `sound/*.yaml` (#144, 2026-11-16): the sound reference of each frozen rig's
  channels (`FROZEN_SOUND`, `render.FROZEN_SOUND`), which `nulltest --all`
  and test_convert.py's slow test hold the frozen rigs to exactly. Not of
  c494625: each is the reference its rig's channel had in config/sound/ when
  the committed rig compiled to the same channel as the frozen one, byte for
  byte, as test_rig_fixtures.py's CHECKSUMS says where each came from;
  except `electric-delay.yaml` and `electric_board.yaml`, whose
  `delay_samples` (and electric_board's note on it) changed with the code
  that measures it (#143, 2026-11-24: the earliest path, not the strongest),
  19440 to 0 and 4163 to 1, every other byte as it came.

- `setup/` (2026-12-22): the machine's own set-up, byte for byte what
  master held at 616b21a. `laptop.yaml` (`FROZEN_LAPTOP`) is the laptop's
  machine file, the frozen one above with the FBV board added (#191);
  `rig.qpwgraph` (`FROZEN_PATCHBAY`) is Patchbay/rig.qpwgraph, which
  `patchbay generate` makes from the frozen machine file. `example.yaml`
  (`FROZEN_EXAMPLE`) and `loopback-test.yaml` (`FROZEN_LOOPBACK`) are
  machines/' template and the loopback test's file, frozen in the review of
  #399. Named for what they are, not for the machine: the rig is to run on
  others, each with its own machine file and patchbay (Sonny's decision,
  22 Dec 2026).
- `synth/` (#286, 2026-12-24): written as test data, not copied from
  anywhere. `machine.yaml` (`FROZEN_SYNTH_MACHINE`) is a machine with the
  FBV and a MIDI pickup, its port a placeholder until the real one is known;
  `pad-and-bass.yaml` (`FROZEN_SYNTH_RIG`) a rig of a guitar channel and two
  synth channels split by MIDI channel. Not in `rigs/`, so the tests that
  take every frozen rig (the sound references, nulltest) do not take it.

- `amps/` (#128, 2026-12-24): written as test data for an amp per channel
  (ADR-0003), not copied from anywhere. `two-amps.yaml` (`FROZEN_TWO_AMPS`)
  is iD14 input 1 through its own NAM and dry, and input 2 through its own;
  `four-inputs.yaml` (`FROZEN_FOUR_INPUTS`) is Sonny's four-channel layout,
  refused until #400 for its outputs alone. Not in `rigs/`, so the tests
  over every frozen rig don't take them.

`frozen_checkout` lays them out as a checkout. Two things a frozen rig still
takes from the real one, and why: `plugin-ports.txt`, which is the compiler's
table and changes with the compiler; and nothing of amp/models/, where a
frozen checkout holds an empty stand-in under each name its rigs give, since
no test reads a model's contents.

**The machine's own set-up** (Sonny's decision, 22 Dec 2026, so the rig can
run on other machines): machines/ (`LIVE_MACHINES`) and Patchbay/
(`LIVE_PATCHBAY`) are held as config/rigs/ is. Each machine the rig runs on
has its own machine file and its own qpwgraph patchbay, so a test that knows
a port's name, a controller's CC or a link reads the frozen copies under
setup/ (or machines/, above); a test that checks the files as they are
(that each machine file validates, that the patchbay is what `patchbay
generate` makes of it) is marked `rig_setup` with the rigs' tests. One
marker for the three, not one each: they are one thing, the set-up a
machine plays from, run in one job, and a test of the patchbay marked
`committed_rigs`, the marker's name until then, would have said the wrong
thing about what it reads.

**Where they run** (Sonny's decision, 22 Dec 2026): not in the suite run by
default, nor in any CI job that gates a merge. The set-up changes often, so a
test over it is a report on Sonny's set-up, not on the code: conftest.py
leaves every test marked `rig_setup` out unless `-m` names the marker,
every gating job's -m says `not rig_setup`, and
.github/workflows/rig-setup.yml runs `-m rig_setup`, all of them, in the
container, as a check of its own that shows red on a broken rig and never
blocks a merge. `pytest -m rig_setup` runs them here. So a test that
takes even one case from config/rigs/, machines/ or Patchbay/ is marked, on that case if the others
are frozen (`pytest.param(..., marks=pytest.mark.rig_setup)`), and its
frozen cases stay in the gating run.

**What a committed rig is held to** (`valid`, and test_rig_fixtures.py): it
parses; it compiles, its MIDI map for a controller a machine file describes;
its amp's model is a file, found as `up` finds it; its amp's parameters are
the amp's, numbers, and inside the amp's range; and it wires on the committed
machine file. In the container, where there is a Sushi, every parameter it
names is one its plugin has (`verify`'s names check). No file in the checkout
lists a plugin's parameters, so that last one cannot be asked without Sushi.
A rig `valid` refuses fails one test, by name, and is left out of every
other test over the committed rigs (`valid_committed`, `committed_that`).

**The guard** (`watch`, conftest.py). Every `open`, `os.scandir` and
`os.listdir` in the test process is audited (`sys.addaudithook`), and one that
lands in the checkout's config/rigs/, machines/ or Patchbay/ while nothing
here is reading it, and in a test not marked `rig_setup`, fails that test.
So a test cannot read a committed rig, the machine file or the patchbay by
any spelling of its path, nor through code that is handed the checkout's
root (`prepare_rig("guitar_vocal", ROOT, ...)`, `rigs_to_check(ROOT)`, an
`Agent` whose root is the checkout asked for `/machine/roles`), without
saying that it means to. A read in a
fixture wider than one test (module, class, session) is nobody's to fail, so
whatever is left unreported when the run ends fails the run, with its lines
(`left_unreported`, conftest's `pytest_sessionfinish`).

What it costs: every audited call in the process runs `_audit`. Timed
here on 2026-11-12, by calling it: about 0.1 microseconds for an event that
is not a file's or a folder's, 0.3 for an open of an absolute path with no
"rigs" in it, 0.7 for a relative one (one `getcwd`, to see whether the
working directory is the folder), and 14 for a path that does say "rigs",
which is the only kind resolved: a frozen rig, a temporary checkout's.
Timed again on 2026-12-22, once "machines" and "Patchbay" were words that
get a path resolved too: 0.1, 0.6 for an absolute path with none of the
three words, 15 to 17 for one with any; a relative path cost 5.5 there only
because that checkout's own folder was called rigs-ci, so every relative
path was resolved.

What it does not see: a rig read by a child process; a path only tested for
existence (`is_file`, which opens nothing); a symbolic link into the folder
whose own path has no "rigs", "machines" or "Patchbay" in it, since only a
path that says one is resolved; a file opened relative to a directory descriptor
(`os.open(name, dir_fd=...)`), whose path the event does not carry; a test
that is not run where the suite is (the slow ones here: the container runs
them, and the guard with them); and a marked test that goes on to name one
rig, which is left to whoever reads the marker.
"""

from __future__ import annotations

import contextlib
import os
import shutil
import sys
from pathlib import Path

from sushi_rig.paths import checkout_root
from sushi_rig.stereo import PORTS_FILE

FIXTURES = Path(__file__).parent / "fixtures"
FROZEN = FIXTURES / "rigs"
FROZEN_V1 = FIXTURES / "v1"
FROZEN_SRC = FROZEN_V1 / "src"
FROZEN_MACHINE = FIXTURES / "machines" / "sonny-dewfall-XPS-9320.yaml"
FROZEN_SOUND = FIXTURES / "sound"
# The machine's own set-up as the laptop held it on 2026-12-22, frozen so
# that no test that gates reads machines/ or Patchbay/ (Sonny's decision,
# 22 Dec 2026, so the rig can run on other machines, each with its own).
FROZEN_SETUP = FIXTURES / "setup"
FROZEN_LAPTOP = FROZEN_SETUP / "laptop.yaml"
FROZEN_PATCHBAY = FROZEN_SETUP / "rig.qpwgraph"
# machines/example.yaml, the template doctor tells a new machine to copy, and
# machines/loopback-test.yaml, the loopback test's (review of #399).
FROZEN_EXAMPLE = FROZEN_SETUP / "example.yaml"
FROZEN_LOOPBACK = FROZEN_SETUP / "loopback-test.yaml"
# A machine with a MIDI pickup, and a small rig of synth channels on it
# (#286, 2026-12-24): test data written for the synth channels, not copied
# from config/rigs/ or machines/, whose pickup port is a placeholder.
FROZEN_SYNTH = FIXTURES / "synth"
FROZEN_SYNTH_MACHINE = FROZEN_SYNTH / "machine.yaml"
FROZEN_SYNTH_RIG = FROZEN_SYNTH / "pad-and-bass.yaml"
# config/rigs/clean.yaml as master held it on 2026-12-26, frozen for pickup
# day's synth rigs, which copy its board channel and its amp
# (docs/design/pickup-day.md, Part 5; test_pickup_day_rigs.py). A folder of
# its own: it is the day's starting point, not one more rig of the frozen set
# that test_compiled_unchanged.py compiles on every machine.
FROZEN_PICKUP_DAY = FIXTURES / "pickup-day"
FROZEN_PICKUP_DAY_CLEAN = FROZEN_PICKUP_DAY / "clean.yaml"
# Two rigs with an amp per channel (#128, 2026-12-24): test data written for
# ADR-0003, not copied from anywhere, wired against FROZEN_MACHINE.
FROZEN_AMPS = FIXTURES / "amps"
FROZEN_TWO_AMPS = FROZEN_AMPS / "two-amps.yaml"
FROZEN_FOUR_INPUTS = FROZEN_AMPS / "four-inputs.yaml"
COMMITTED = checkout_root() / "config" / "rigs"
# The machine file the committed rigs are wired against: the rig machine's.
COMMITTED_MACHINE = checkout_root() / "machines" / "sonny-dewfall-XPS-9320.yaml"
# The rest of the checkout's own set-up, the machine's (22 Dec 2026): every
# machine file, and qpwgraph's patchbays. Each machine the rig runs on will
# have its own, so a test that gates reads a frozen copy instead
# (`FROZEN_MACHINE`, `FROZEN_PATCHBAY`).
LIVE_MACHINES = checkout_root() / "machines"
LIVE_PATCHBAY = checkout_root() / "Patchbay"

# The marker of a test that reads the checkout's own set-up on purpose,
# config/rigs/, machines/ or Patchbay/ (pyproject.toml). It was
# `committed_rigs` until the set-up's other two folders joined it.
MARKER = "rig_setup"


# --------------------------------------------------------------------------- #
# The frozen set
# --------------------------------------------------------------------------- #

def frozen(name: str) -> Path:
    """The frozen copy of the rig called `name`."""
    path = FROZEN / f"{name}.yaml"
    assert path.is_file(), f"no frozen rig called {name} (tests/fixtures/rigs/ holds: {frozen_names()})"
    return path


def frozen_names() -> list[str]:
    return sorted(path.stem for path in FROZEN.glob("*.yaml"))


def frozen_v1(name: str) -> Path:
    """The frozen copy of the v1 config called `name` (config/<name>.json)."""
    path = FROZEN_V1 / f"{name}.json"
    assert path.is_file(), f"no frozen v1 config called {name}"
    return path


def frozen_files() -> list[Path]:
    """Every file of the frozen set, for the checksums."""
    return sorted([*FROZEN.glob("*.yaml"), *FROZEN_V1.glob("*.json"), *FROZEN_SRC.glob("*.yaml"), FROZEN_MACHINE,
                   *FROZEN_SOUND.glob("*.yaml"), *FROZEN_SETUP.iterdir(), *FROZEN_SYNTH.iterdir(),
                   *FROZEN_AMPS.iterdir(), *FROZEN_PICKUP_DAY.iterdir()])


def frozen_controller_entry(name: str, machine: Path = FROZEN_EXAMPLE) -> str:
    """Controller `name`'s entry in a frozen machine file, its comments and
    all, as text indented under `controllers:`, for a test's own machine
    file to carry the real thing (#205: the FBV as #204 captured it)."""
    lines = machine.read_text().splitlines()
    start = next(i for i, line in enumerate(lines) if line == f"  {name}:" or line.startswith(f"  {name}: "))
    block = [lines[start]]
    for line in lines[start + 1:]:
        if line.strip() and not line.startswith("   "):
            break
        block.append(line)
    return "\n".join(block).rstrip() + "\n"


def frozen_checkout(folder: Path) -> Path:
    """The frozen set laid out as a checkout at `folder`, for code that is
    given a root and a name (`prepare_rig`, `compile_named_rig`,
    the agent): config/rigs/, the frozen v1 configs as config/*.json and config/src/,
    machines/ and a stand-in plugins/ holding every plugin
    (`stand_in_plugins`). With them the real port table, and an empty stand-in for
    each amp model a frozen rig names, so that a model is found as `up` finds
    one without this depending on what amp/models/ holds."""
    import yaml

    rigs = folder / "config" / "rigs"
    src = folder / "config" / "src"
    machines = folder / "machines"
    for made in (rigs, src, machines):
        made.mkdir(parents=True)
    for path in sorted(FROZEN.glob("*.yaml")):
        shutil.copy(path, rigs / path.name)
        model = (yaml.safe_load(path.read_text()).get("amp") or {}).get("model")
        if model:
            stand_in = folder / model
            stand_in.parent.mkdir(parents=True, exist_ok=True)
            stand_in.write_text("")
    for path in sorted(FROZEN_V1.glob("*.json")):
        shutil.copy(path, folder / "config" / path.name)
    for path in sorted(FROZEN_SRC.glob("*.yaml")):
        shutil.copy(path, src / path.name)
    shutil.copy(FROZEN_MACHINE, machines / FROZEN_MACHINE.name)
    shutil.copy(checkout_root() / PORTS_FILE, folder / PORTS_FILE)
    # plugins/, whole, as the rig machine's is: a start or a switch checks
    # the rig's plugins are all there first (`rig.plugins_refusal`).
    stand_in_plugins(folder / "plugins")
    return folder


def _uris_in(data) -> set[str]:
    """Every string under a `uri` key, anywhere in `data`."""
    if isinstance(data, dict):
        return {v for k, v in data.items() if k == "uri" and isinstance(v, str)} | {
            u for v in data.values() for u in _uris_in(v)}
    if isinstance(data, list):
        return {u for v in data for u in _uris_in(v)}
    return set()


def stand_in_plugins(folder: Path, leave_out: tuple[str, ...] = ()) -> Path:
    """A plugins/ at `folder` whose one bundle declares every plugin a rig
    here can load, but `leave_out`: each URI in plugin-manifest.txt and each
    a frozen rig or v1 config names. A manifest and nothing else, which is
    what the check before a start or a switch reads (`plugins.preflight`,
    `rig.plugins_refusal`), not a bundle Sushi could load: for a test that
    starts or switches a rig of fakes, which that check must let through as
    it would on the rig machine, whose plugins/ is whole."""
    import json

    import yaml

    from sushi_rig.plugins import read_manifest

    uris = set(read_manifest((checkout_root() / "plugin-manifest.txt").read_text()))
    for path in sorted(FROZEN.glob("*.yaml")):
        uris |= _uris_in(yaml.safe_load(path.read_text()))
    for path in sorted(FROZEN_V1.glob("*.json")):
        uris |= _uris_in(json.loads(path.read_text()))
    bundle = folder / "stand-in.lv2"
    bundle.mkdir(parents=True, exist_ok=True)
    (bundle / "manifest.ttl").write_text(
        "@prefix lv2: <http://lv2plug.in/ns/lv2core#> .\n"
        + "".join(f"<{uri}> a lv2:Plugin .\n" for uri in sorted(uris - set(leave_out))))
    return folder


# --------------------------------------------------------------------------- #
# The committed rigs, and the only ways to them
# --------------------------------------------------------------------------- #

_reading = 0  # how many readers of this module are at work; the guard lets those through


@contextlib.contextmanager
def reading_committed():
    """While this is open, reading config/rigs/ is meant. This module's own
    readers use it; a test that reads the committed rigs itself is marked
    `rig_setup` instead, and conftest opens this around it."""
    global _reading
    _reading += 1
    try:
        yield
    finally:
        _reading -= 1


def committed() -> list[Path]:
    """Every rig file in config/rigs/, whatever is there today."""
    with reading_committed():
        return sorted(COMMITTED.glob("*.yaml"))


def controller_of(rig):
    """The controller a rig's MIDI map names, from a committed machine file
    that describes it; None for a rig with no map. A rig may have one (none
    did on 2026-11-12), and `emit_rig` refuses a map with no controller, so a
    test that compiles a rig it does not know asks here first."""
    if rig.midi is None:
        return None
    from sushi_rig.machine import MachineSpec

    for machine in sorted((checkout_root() / "machines").glob("*.yaml")):
        spec = MachineSpec.load(machine)
        if rig.midi.controller in (spec.controllers or {}):
            return spec.controller(rig.midi.controller)
    raise AssertionError(f"no committed machine file describes {rig.midi.controller}")


def compiled(path: Path) -> dict:
    """The config `path` compiles to, as a run would load it: its MIDI map,
    if it has one, compiled for the controller a machine file describes."""
    from sushi_rig import rigfile

    with reading_committed():
        rig = rigfile.load_rig(path)
        return rigfile.emit_rig(rig, controller=controller_of(rig))


def compiled_to_render(path: Path) -> dict:
    """The config `path` compiles to with no MIDI map, which no offline
    render can play: what `render.rig_channels` renders for the null tests,
    and for a rig with no map exactly `emit_rig(load_rig(path))`."""
    from sushi_rig import rigfile

    with reading_committed():
        rig = rigfile.load_rig(path)
        return rigfile.emit_compiled(rig, *rigfile.compile_rig(rig))


def amp_problems(config: dict, root: Path) -> list[str]:
    """What `up` would trip on, or quietly change, in a compiled rig's amp:
    a model that is not a file (`amp.prepare` resolves it, and refuses), a
    parameter the amp does not have, a value that is not a number, and one
    outside the amp's range, which Carla would be sent clamped, so that the
    rig would not play what its file says."""
    from sushi_rig.amp import PARAMETER_INDEX, PARAMETER_RANGE, AmpError, clamp, read_amp, resolve_model

    amp = read_amp(config)
    if not amp:
        return []
    found = []
    if not amp.get("model"):
        found.append("the amp names no model, so `up` starts no amp for it")
    else:
        try:
            resolve_model(amp["model"], root)
        except AmpError as exc:
            found.append(str(exc).split("\n", 1)[0])
    # The knob checks below are a backstop behind the compiler's own
    # (`rigfile.parse_rig` runs `amp.amp_problems` on the shared amp, #445):
    # no rig that parses reaches them now. Kept for a compiled config made
    # some other way, and in case the compiler's check is ever loosened.
    parameters = amp.get("parameters") or {}
    if not isinstance(parameters, dict):
        return found + ["the amp's parameters are not a mapping"]
    for name, value in parameters.items():
        if name not in PARAMETER_INDEX:
            found.append(f"amp parameter {name!r} is not one the amp has ({', '.join(PARAMETER_INDEX)})")
        elif isinstance(value, bool) or not isinstance(value, (int, float)):
            found.append(f"amp parameter {name} is {value!r}, not a number")
        else:
            try:
                sent = clamp(name, value)
            except AmpError as exc:
                found.append(str(exc))
                continue
            if sent != float(value):
                low, high = PARAMETER_RANGE[name]
                found.append(f"amp parameter {name} is {value}, outside {low} to {high}: the amp would be sent {sent}")
    return found


def valid(path: Path, root: Path | None = None) -> dict:
    """The compiled config of the rig at `path`, if it is a rig `up --rig`
    would bring up as its file says, as far as that can be told with no Sushi
    and no graph: it parses, compiles, and its amp is one that starts and is
    set to what is written (`amp_problems`). `root` is the checkout its model
    is looked for in. Raises, saying why, for one that is not; wiring is
    test_rig_fixtures.py's to add, which has a machine file."""
    config = compiled(path)
    problems = amp_problems(config, root if root is not None else checkout_root())
    assert not problems, f"{Path(path).name}: " + "; ".join(problems)
    return config


def valid_committed() -> list[Path]:
    """Every committed rig that is `valid`: what a test over all of them
    takes. One that is not fails test_rig_fixtures.py, by name, and nothing
    else: a test here that took it too would fail on a rig that is already
    said to be broken, and a loop would stop there with the rigs after it
    unlooked at."""
    return [path for path, _ in committed_that(lambda path: path)]


def committed_that(read) -> list[tuple[Path, object]]:
    """`(path, read(path))` for every committed rig that is `valid` and that
    `read` accepts, for a module that reads them all as it is imported (to
    parametrize over them). A rig refused by either is left out: raised
    there, it would stop the whole run at collection, every test unrun,
    behind a traceback from whichever module was imported first, and left in
    it would fail a dozen tests about other things. It is not passed over:
    test_rig_fixtures.py fails on it, once and by name."""
    found = []
    with reading_committed():
        for path in committed():
            try:
                valid(path)
                found.append((path, read(path)))
            except Exception:  # noqa: BLE001 -- any refusal; said by test_rig_fixtures.py
                continue
    return found


# --------------------------------------------------------------------------- #
# The guard
# --------------------------------------------------------------------------- #

# Each read of the set-up (config/rigs/, machines/, Patchbay/) that nothing here meant: (event, path, where from).
STRAY: list[tuple[str, str, str]] = []
# Those of them made while the test modules were imported (conftest moves them here).
AT_COLLECTION: list[tuple[str, str, str]] = []
_WATCHED = ("open", "os.scandir", "os.listdir")
_LIVE = tuple(os.path.realpath(folder) for folder in (COMMITTED, LIVE_MACHINES, LIVE_PATCHBAY))
# A path is resolved only if it, or the working directory it is relative
# to, says one of these: the folders' own names.
_WORDS = ("rigs", "machines", "Patchbay")
_TESTS = str(Path(__file__).parent)
_watching = False


def _where() -> str:
    """The line of a test file the read came from, for the failure to name."""
    frame = sys._getframe(2)
    while frame is not None:
        name = frame.f_code.co_filename
        if name.startswith(_TESTS) and name != __file__:
            return f"{os.path.basename(name)}:{frame.f_lineno}"
        frame = frame.f_back
    return "not from a test file's own line"


def _within(path: str, folder: str) -> bool:
    return path == folder or path.startswith(folder + os.sep)


def _audit(event: str, args: tuple) -> None:
    if event not in _WATCHED or _reading:
        return
    try:
        target = args[0] if args else None
        if not isinstance(target, (str, bytes, os.PathLike)):
            return  # a file descriptor, or the current directory
        text = os.fsdecode(target)
        if not any(word in text for word in _WORDS) and (
                text.startswith(os.sep) or not any(word in os.getcwd() for word in _WORDS)):
            # The cheap half, where nearly every open in a run ends: a path
            # with none of the folders' names in it, nor in the working
            # directory it is relative to (a relative path costs one getcwd).
            return
        resolved = os.path.realpath(text)
        if any(_within(resolved, live) for live in _LIVE):
            STRAY.append((event, resolved, _where()))
    except Exception:  # noqa: BLE001 -- an audit hook that raises breaks the call it watches
        return


def watch() -> None:
    """Start the guard, once for the process (a hook cannot be taken off)."""
    global _watching
    if not _watching:
        sys.addaudithook(_audit)
        _watching = True


def left_unreported() -> str | None:
    """What to say, when the run ends, of reads no test was failed for: ones
    made in a fixture wider than a test, set up before the test's own guard
    looked and torn down after. None when there are none."""
    if not STRAY:
        return None
    return ("Not reported by any test (read in a module-, class- or session-scoped fixture, or between "
            "tests):\n" + said(STRAY))


def said(stray: list[tuple[str, str, str]]) -> str:
    lines = sorted({f"  {where}: {event} {os.path.relpath(path, checkout_root())}" for event, path, where in stray})
    return (
        "The checkout's own set-up (config/rigs/, machines/ or Patchbay/) was read by a test that does "
        "not say it reads it. It is Sonny's, changes with every save, and differs on each machine the "
        "rig runs on: read a frozen copy (rig_fixtures.frozen, the frozen_root fixture, FROZEN_MACHINE, "
        f"FROZEN_PATCHBAY), or read the live one on purpose and mark the test `{MARKER}`.\n"
        + "\n".join(lines)
    )


_whole: "tempfile.TemporaryDirectory | None" = None


def whole_plugins(root: Path | None = None) -> Path:
    """A `stand_in_plugins` folder, made once for the test process, whatever
    `root`: where a switch's test world says the rig's plugins are
    (`Switching(plugins=whole_plugins)`), as it says what the state file
    holds, so the check before a switch reads a whole plugins/ for real."""
    import tempfile

    global _whole
    if _whole is None:
        _whole = tempfile.TemporaryDirectory(prefix="whole-plugins-")
        stand_in_plugins(Path(_whole.name) / "plugins")
    return Path(_whole.name) / "plugins"


def declaring(folder: Path, name: str, *uris: str) -> Path:
    """A bundle `name`.lv2 in `folder` whose manifest declares `uris`, and
    nothing else: what the check before a start reads."""
    bundle = folder / f"{name}.lv2"
    bundle.mkdir(parents=True)
    (bundle / "manifest.ttl").write_text(
        "@prefix lv2: <http://lv2plug.in/ns/lv2core#> .\n" + "".join(f"<{u}> a lv2:Plugin .\n" for u in uris))
    return bundle


def fake_lv2_system(tmp_path: Path, monkeypatch) -> Path:
    """Empty stand-ins for /usr/lib (with its multiarch folder,
    x86_64-linux-gnu), /usr/local/lib and the home folder, for the account
    of where a plugin missing from plugins/ is (`plugins.advise`), so a test
    of it does not depend on what this machine has installed. Returns the
    multiarch folder, /usr/lib/x86_64-linux-gnu/lv2's stand-in."""
    from sushi_rig import plugins

    system = tmp_path / "lv2-system"
    for folder in ("usr/lib/lv2", "usr/lib/x86_64-linux-gnu/lv2", "usr/local/lib", "home"):
        (system / folder).mkdir(parents=True)
    monkeypatch.setattr(plugins, "USR_LIB", system / "usr" / "lib")
    monkeypatch.setattr(plugins, "USR_LOCAL_LIB", system / "usr" / "local" / "lib")
    monkeypatch.setattr(plugins, "_multiarch", lambda: "x86_64-linux-gnu")
    monkeypatch.setenv("HOME", str(system / "home"))
    return system / "usr" / "lib" / "x86_64-linux-gnu" / "lv2"
