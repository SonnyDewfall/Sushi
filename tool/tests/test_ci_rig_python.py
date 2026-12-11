"""CI runs what the rig runs: one leg of `ci.yml`'s fast suite is the rig's
Python with the rig's elkpy, and the `live` extra pins that elkpy.

Review A1 (2026-12-04): CI ran Python 3.11 and 3.13 without `live`, so every
test guarded by `pytest.importorskip("elkpy")` skipped there, and the
container ran Python 3.12 with whatever elkpy pip chose, which was 1.4.0. The
rig runs Python 3.14 and elkpy 1.3.0, and the two elkpys confirm commands
differently (#241).

The rig's versions are read from docs/reference/dependencies.md, the record
of what the rig runs, so a change there that CI does not follow fails here.
"""

from __future__ import annotations

import re
import subprocess
import sys
import tomllib

import yaml

from sushi_rig.paths import checkout_root

ROOT = checkout_root()
CI = ROOT / ".github" / "workflows" / "ci.yml"
CONTAINER = ROOT / ".github" / "workflows" / "rig-container.yml"
DOCKERFILE = ROOT / "ci" / "Dockerfile"
PYPROJECT = ROOT / "tool" / "pyproject.toml"
DEPENDENCIES = ROOT / "docs" / "reference" / "dependencies.md"

# The one expression the install step may use to add `live` on some legs.
LIVE_EXPRESSION = "${{ matrix.live && ',live' || '' }}"


def _rig(row: str, pattern: str) -> str:
    """A version the rig runs, from its row of dependencies.md."""
    line = next((l for l in DEPENDENCIES.read_text().splitlines() if l.startswith(f"| **{row}**")), None)
    assert line is not None, f"dependencies.md has no **{row}** row"
    found = re.search(pattern, line)
    assert found, f"dependencies.md's **{row}** row does not say what the rig runs ({pattern!r})"
    return found.group(1)


def rig_python() -> str:
    """`3.14` from the Python row's `Rig: 3.14.4`."""
    return _rig("Python", r"Rig: (3\.\d+)\.\d+")


def rig_elkpy() -> str:
    return _rig("elkpy", r"Rig: \*\*(\d+\.\d+\.\d+)\*\*")


def fast_job() -> dict:
    return yaml.safe_load(CI.read_text())["jobs"]["fast-tests"]


def browser_job() -> dict:
    return yaml.safe_load(CI.read_text())["jobs"]["browser-tests"]


def legs(job: dict) -> list[dict]:
    """Each leg of the matrix, with what `include` adds to it."""
    matrix = job["strategy"]["matrix"]
    out = [{"python-version": str(v)} for v in matrix["python-version"]]
    for extra in matrix.get("include", []):
        version = str(extra["python-version"])
        leg = next((l for l in out if l["python-version"] == version), None)
        assert leg is not None, f"`include` adds a leg ({version}) the matrix does not have"
        leg.update({k: v for k, v in extra.items() if k != "python-version"})
    return out


def step(job: dict, name: str) -> dict:
    found = [s for s in job["steps"] if s.get("name") == name]
    assert len(found) == 1, f"the job has {len(found)} steps named {name!r}"
    return found[0]


def extras(job: dict, leg: dict) -> set[str]:
    """The extras the install step gives `tool` on this leg."""
    install = next(s["run"] for s in job["steps"] if "pip install -e" in s.get("run", ""))
    spec = re.search(r'pip install -e "tool\[([^\]]*)\]"', install)
    assert spec, f"no `pip install -e \"tool[...]\"` in {install!r}"
    text = spec.group(1).replace(LIVE_EXPRESSION, ",live" if leg.get("live") else "")
    assert "${{" not in text, f"an expression this test does not know: {text!r}"
    return set(text.split(","))


def test_the_rigs_versions_are_read_from_the_record():
    assert re.fullmatch(r"3\.\d+", rig_python())
    assert re.fullmatch(r"\d+\.\d+\.\d+", rig_elkpy())


def test_the_live_extra_pins_the_rigs_elkpy():
    live = tomllib.loads(PYPROJECT.read_text())["project"]["optional-dependencies"]["live"]
    assert f"elkpy=={rig_elkpy()}" in live, live


def test_a_fast_leg_is_the_rigs_python_with_live_installed():
    job = fast_job()
    rigs = [leg for leg in legs(job) if leg["python-version"] == rig_python()]
    assert len(rigs) == 1, f"no fast-tests leg on the rig's Python {rig_python()}"
    assert "live" in extras(job, rigs[0]), "the rig's Python leg does not install `live` (elkpy)"
    assert step(job, "Run the fast test suite")["working-directory"] == "tool"


def test_only_the_rigs_python_has_live_and_the_others_have_everything_else():
    """`live` is the one difference between the legs: the floor and 3.13
    keep every other extra they had, and no elkpy, so a runner without it
    is still tested."""
    job = fast_job()
    by_leg = {leg["python-version"]: extras(job, leg) for leg in legs(job)}
    everything = {"dev", "audio", "agent", "capture", "midi", "ui-test"}
    for version, have in by_leg.items():
        assert have - {"live"} == everything, (version, have)
        assert ("live" in have) == (version == rig_python()), (version, have)
    assert min(by_leg, key=lambda v: tuple(map(int, v.split(".")))) == "3.11", "the floor still runs"


def test_the_browser_tests_run_on_the_rigs_python_with_what_its_leg_installs():
    """They moved out of the fast legs (review A15), so they run on the rig's
    Python, with elkpy, and nothing less than the 3.14 leg has."""
    job = browser_job()
    setup = next(s for s in job["steps"] if s.get("uses", "").startswith("actions/setup-python@"))
    assert str(setup["with"]["python-version"]) == rig_python()
    rig_leg = next(leg for leg in legs(fast_job()) if leg["python-version"] == rig_python())
    assert extras(job, {"live": "live"}) == extras(fast_job(), rig_leg)
    assert step(job, "Run the browser tests")["working-directory"] == "tool"


def test_the_skip_check_reads_the_suites_log_wherever_the_suite_ran():
    """Same directory as the suite's step, never allowed to fail quietly, and
    run whenever the suite ran on the leg with elkpy, passed or failed."""
    job = fast_job()
    suite = step(job, "Run the fast test suite")
    check = step(job, "No elkpy test skipped")
    assert suite["id"] == "fast"
    assert "set -o pipefail" in suite["run"] and "| tee fast.log" in suite["run"], suite["run"]
    assert check.get("working-directory") == suite.get("working-directory") == "tool"
    assert "continue-on-error" not in check and "continue-on-error" not in suite
    assert check["if"] == (
        "${{ !cancelled() && matrix.live && "
        "(steps.fast.outcome == 'success' || steps.fast.outcome == 'failure') }}"
    )


def _probe_log(tmp_path, *, elkpy: bool) -> str:
    """What pytest really prints with `-rs` for a lilv skip, and an elkpy one."""
    probe = tmp_path / "probe"
    probe.mkdir()
    body = "import pytest\n"
    body += "def test_needs_lilv():\n    pytest.importorskip('no_such_lilv_here', reason='lilv is a system package')\n"
    if elkpy:
        body += "def test_needs_elkpy():\n    pytest.importorskip('elkpy.no_such_module_here')\n"
    (probe / "test_probe_skips.py").write_text(body)
    done = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-rs", "-p", "no:cacheprovider", "test_probe_skips.py"],
        cwd=probe, capture_output=True, text=True, timeout=120,
    )
    assert done.stdout.count("\nSKIPPED") == (2 if elkpy else 1), done.stdout
    return done.stdout


def _run_check(directory) -> subprocess.CompletedProcess:
    """The check step's script as the runner runs it (`bash -e`)."""
    script = step(fast_job(), "No elkpy test skipped")["run"]
    return subprocess.run(["bash", "-e", "-c", script], cwd=directory, capture_output=True, text=True, timeout=60)


def test_the_skip_check_fails_on_an_elkpy_skip_and_only_on_that(tmp_path):
    with_elkpy, without = tmp_path / "a", tmp_path / "b"
    with_elkpy.mkdir(), without.mkdir()
    (with_elkpy / "fast.log").write_text(_probe_log(with_elkpy, elkpy=True))
    (without / "fast.log").write_text(_probe_log(without, elkpy=False))

    failed = _run_check(with_elkpy)
    assert failed.returncode == 1, failed
    error = next(line for line in failed.stdout.splitlines() if line.startswith("::error"))
    assert "elkpy.no_such_module_here" in error and "lilv" not in error, error

    passed = _run_check(without)
    assert (passed.returncode, passed.stdout) == (0, ""), passed


def test_the_skip_check_fails_when_the_log_is_missing(tmp_path):
    """grep exits 2 for a file that is not there, which `if grep` reads as no
    match: without the guard the check would pass having read nothing."""
    missing = _run_check(tmp_path)
    assert missing.returncode == 1, missing
    assert "::error title=No fast.log::" in missing.stdout, missing.stdout


def test_the_container_runs_the_suite_as_python_m_pytest():
    """elkpy 1.3.0 compiles Sushi's proto when a controller is constructed,
    into the working directory (or beside the running script), and imports
    it from sys.path. Under the `pytest` script the directory is not there,
    and every test that constructs one fails with "No module named
    'sushi_rpc_pb2'" (seen in the image,
    2026-12-08); `python -m pytest` puts it there, as on the rig."""
    assert re.search(r"docker run --rm (?:-e \S+ )*sushi-rig-ci python -m pytest -rs\b", CONTAINER.read_text())
    assert not re.search(r"docker run --rm (?:-e \S+ )*sushi-rig-ci pytest\b", CONTAINER.read_text())
    assert 'CMD ["python", "-m", "pytest", "-rs"]' in DOCKERFILE.read_text()
    assert "python -m pytest" in step(fast_job(), "Run the fast test suite")["run"]
