"""Every test runs on every push, in a job that can run it, although no job
runs them all.

Review A15: the browser tests were three quarters of each fast leg's time and
ran on every leg and again in the container. They now run once, on the rig's
Python, in `ci.yml`'s browser-tests job, split into shards; the fast legs run
the rest of the quick tests, and the container everything but the browser
tests. These hold the three selections to covering every kind of test, the
shards to being disjoint and whole, and the skip check to failing on any
skip, as the container's does.
"""

from __future__ import annotations

import ast
import json
import os
import re
import subprocess
import sys
import warnings

import pytest
import yaml
from conftest import BROWSER, shard_of
from rig_fixtures import MARKER as COMMITTED_RIGS
from test_ci_rig_python import CI, CONTAINER, browser_job, fast_job, step

from sushi_rig.paths import checkout_root

TOOL = checkout_root() / "tool"
RIGS = checkout_root() / ".github" / "workflows" / "rig-setup.yml"
TESTS = TOOL / "tests"

# Each job's pytest run, read from the workflows; the job that can run each
# kind of test is the one below it in the docstring of test_every_kind_...
FAST = "fast-tests"
BROWSER_JOB = "browser-tests"
CONTAINER_JOB = "rig-container"
RIGS_JOB = "rigs"


def _marker_expression(run: str) -> str:
    found = re.findall(r'python -m pytest [^|\n]*?-m "([^"]+)"', run)
    assert len(found) == 1, f"one `python -m pytest ... -m \"...\"` expected in {run!r}"
    return found[0]


def selections() -> dict[str, str]:
    container = next(
        s["run"] for s in yaml.safe_load(CONTAINER.read_text())["jobs"]["slow"]["steps"]
        if "sushi-rig-ci python -m pytest" in s.get("run", "")
    )
    return {
        FAST: _marker_expression(step(fast_job(), "Run the fast test suite")["run"]),
        BROWSER_JOB: _marker_expression(step(browser_job(), "Run the browser tests")["run"]),
        CONTAINER_JOB: _marker_expression(container),
        RIGS_JOB: _marker_expression(step(rigs_job(), "The rig set-up's tests")["run"]),
    }


def rigs_job() -> dict:
    return yaml.safe_load(RIGS.read_text())["jobs"]["rigs"]


def shards() -> tuple[list, int]:
    """The matrix's shards, and the N of `--shard K/N` in the run."""
    run = step(browser_job(), "Run the browser tests")["run"]
    found = re.findall(r"--shard \$\{\{ matrix\.shard \}\}/(\d+)\b", run)
    assert len(found) == 1, run
    return browser_job()["strategy"]["matrix"]["shard"], int(found[0])


KINDS = {
    "test_quick": [],
    "test_slow": ["slow"],
    "test_browser": [BROWSER],
    "test_slow_browser": ["slow", BROWSER],
    # Sonny's rigs' tests, of every kind (22 Dec 2026): rig-setup.yml's alone.
    "test_committed": [COMMITTED_RIGS],
    "test_committed_slow": [COMMITTED_RIGS, "slow"],
    "test_committed_browser": [COMMITTED_RIGS, BROWSER],
    "test_committed_slow_browser": [COMMITTED_RIGS, "slow", BROWSER],
}


@pytest.fixture(scope="module")
def selected(tmp_path_factory) -> dict[str, set[str]]:
    """Which kinds of test each job's `-m` selects, asked of pytest itself
    over one test of each kind, so the expression is read as pytest reads it."""
    probe = tmp_path_factory.mktemp("kinds")
    (probe / "pytest.ini").write_text(f"[pytest]\nmarkers =\n    slow: x\n    browser: x\n    {COMMITTED_RIGS}: x\n")
    body = "import pytest\n"
    for name, marks in KINDS.items():
        body += "".join(f"@pytest.mark.{m}\n" for m in marks) + f"def {name}():\n    pass\n"
    (probe / "test_kinds.py").write_text(body)
    out = {}
    for job, expression in selections().items():
        done = subprocess.run(
            [sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider",
             "--strict-markers", "-m", expression, "test_kinds.py"],
            cwd=probe, capture_output=True, text=True, timeout=120,
        )
        assert done.returncode in (0, 5), done.stdout + done.stderr
        out[job] = {line.split("::")[1] for line in done.stdout.splitlines() if "::" in line}
    return out


def test_every_kind_of_test_runs_in_a_job_that_can_run_it(selected):
    """A quick test runs on every fast leg (every Python) and in the
    container; a slow one needs Sushi, which only the container has; a
    browser test runs in browser-tests, and in no other job, or the time is
    spent twice; a slow browser test needs Sushi and Chromium, and the
    container has both."""
    runs_in = {kind: {job for job, kinds in selected.items() if kind in kinds} for kind in KINDS}
    assert runs_in == {
        "test_quick": {FAST, CONTAINER_JOB},
        "test_slow": {CONTAINER_JOB},
        "test_browser": {BROWSER_JOB},
        "test_slow_browser": {CONTAINER_JOB},
        # The rig set-up's tests run in rig-setup.yml's job and in no gating
        # one, whatever else they are: config/rigs/ is Sonny's and changes.
        "test_committed": {RIGS_JOB},
        "test_committed_slow": {RIGS_JOB},
        "test_committed_browser": {RIGS_JOB},
        "test_committed_slow_browser": {RIGS_JOB},
    }


def test_the_matrix_runs_every_shard_once():
    listed, n = shards()
    assert listed == list(range(1, n + 1)), (listed, n)
    assert browser_job()["strategy"].get("fail-fast") is False, "one shard failing would cancel the others"


@pytest.mark.parametrize("n", [1, 2, 3, 6, 7])
def test_the_shards_are_disjoint_and_together_all_of_the_selection(n):
    ids = [f"tests/test_{m}.py::test_{i}[{p}]" for m in "abc" for i in range(13) for p in ("x", "y")]
    parts = [shard_of(list(reversed(ids)), k, n) for k in range(1, n + 1)]
    assert set().union(*parts) == set(ids)
    assert sum(len(p) for p in parts) == len(ids)
    assert max(map(len, parts)) - min(map(len, parts)) <= 1
    # The order tests are collected in does not change a shard.
    assert parts == [shard_of(ids, k, n) for k in range(1, n + 1)]


@pytest.mark.parametrize("bad", [(0, 3), (4, 3), (1, 0)])
def test_a_shard_outside_one_to_n_is_refused(bad):
    with pytest.raises(ValueError, match="K must be 1 to N"):
        shard_of(["a"], *bad)


def _collect(*args: str) -> list[str]:
    done = subprocess.run(
        [sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider", *args],
        cwd=TOOL, capture_output=True, text=True, timeout=300,
    )
    assert done.returncode == 0, done.stdout[-3000:] + done.stderr[-3000:]
    return [line for line in done.stdout.splitlines() if "::" in line]


def _ui_files() -> list[str]:
    """The files browser-tests collects (`tests/test_ui*.py`), whichever
    there are: a branch that removes one does not break what is asked of
    the rest."""
    return sorted(f"tests/{f.name}" for f in TESTS.glob("test_ui*.py"))


def test_the_shard_option_keeps_its_share_of_what_m_selected():
    """Through pytest, with the job's own expression and files: the shares
    of its browser tests are disjoint and together are all of them."""
    expression = selections()[BROWSER_JOB]
    targets = _ui_files()
    whole = _collect("-m", expression, *targets)
    assert len(whole) >= 3, whole
    parts = [_collect("-m", expression, "--shard", f"{k}/3", *targets) for k in (1, 2, 3)]
    assert all(parts), parts
    assert sorted(sum(parts, [])) == sorted(whole)


def test_a_malformed_shard_is_a_usage_error():
    done = subprocess.run(
        [sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider",
         "--shard", "7/6", "tests/test_ui_help.py"],
        cwd=TOOL, capture_output=True, text=True, timeout=300,
    )
    assert done.returncode == 4, done.stdout + done.stderr
    assert "--shard 7/6: K must be 1 to N" in done.stderr, done.stderr


def test_conftest_marks_the_tests_that_drive_chromium_and_only_those():
    """`browser` comes from the fixtures a test uses, `blank`'s included,
    so a new browser test cannot be left out of browser-tests by forgetting
    a mark; a test in test_ui.py that never opens the page stays with the
    quick tests, on every Python."""
    targets = _ui_files()
    # The rig set-up's tests too, which conftest leaves out unless `-m`
    # names their marker: a browser test among them is marked as any other.
    every = f"({COMMITTED_RIGS} or not {COMMITTED_RIGS})"
    marked = _collect("-m", f"{BROWSER} and {every}", *targets)
    unmarked = _collect("-m", f"not {BROWSER} and {every}", *targets)
    name = lambda ids: {(i.split("::")[0], i.split("::")[-1].split("[")[0]) for i in ids}
    session = ("tests/test_ui.py", "test_the_session_is_read_for_each_processors_plugin_and_track")
    assert session in name(unmarked)
    assert session not in name(marked)
    # Every test asking for `browser` itself, and every one through `blank`
    # (rig.js alone), found in the files as they are, so a branch that
    # removes one does not leave the claim without an example.
    asks = {"browser": set(), "blank": set()}
    for target in targets:
        for node in ast.walk(ast.parse((TOOL / target).read_text())):
            if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
                for fixture in asks.keys() & {a.arg for a in node.args.args}:
                    asks[fixture].add((target, node.name))
    assert asks["browser"] and asks["blank"], asks
    assert asks["browser"] | asks["blank"] <= name(marked), (asks["browser"] | asks["blank"]) - name(marked)


def test_the_browser_shards_fail_on_any_skip(tmp_path):
    """Nothing a browser test needs is missing in that job, so any skip is a
    broken install; a log that is not there is a failure too."""
    script = step(browser_job(), "No browser test skipped")["run"]
    suite = step(browser_job(), "Run the browser tests")
    assert suite["id"] == "browser" and "set -o pipefail" in suite["run"] and "| tee browser.log" in suite["run"]
    check = step(browser_job(), "No browser test skipped")
    assert check["working-directory"] == suite["working-directory"] == "tool"
    assert "continue-on-error" not in check and "continue-on-error" not in suite
    assert check["if"] == (
        "${{ !cancelled() && (steps.browser.outcome == 'success' || steps.browser.outcome == 'failure') }}"
    )

    def run(log: str | None):
        here = tmp_path / str(len(list(tmp_path.iterdir())))
        here.mkdir()
        if log is not None:
            (here / "browser.log").write_text(log)
        return subprocess.run(["bash", "-e", "-c", script], cwd=here, capture_output=True, text=True, timeout=60)

    skipped = run("..s.\nSKIPPED [1] tests/test_ui.py:40: chromium is not installed\n1 passed, 1 skipped\n")
    assert skipped.returncode == 1 and "::error title=Browser tests skipped::" in skipped.stdout, skipped
    clean = run("....\n4 passed\n")
    assert (clean.returncode, clean.stdout) == (0, ""), clean
    missing = run(None)
    assert missing.returncode == 1 and "::error title=No browser.log::" in missing.stdout, missing


def test_chromium_is_cached_under_the_playwright_version_and_installed_after():
    steps = browser_job()["steps"]
    cache = next(i for i, s in enumerate(steps) if s.get("uses", "").startswith("actions/cache@"))
    version = next(i for i, s in enumerate(steps) if s.get("id") == "playwright")
    install = next(i for i, s in enumerate(steps) if s.get("name") == "Install Chromium")
    assert version < cache < install
    assert steps[cache]["with"]["path"] == "~/.cache/ms-playwright"
    assert "${{ steps.playwright.outputs.version }}" in steps[cache]["with"]["key"]
    assert "--with-deps chromium" in steps[install]["run"]


def _binds_browser(source: str) -> bool:
    """Whether a module has the `browser` fixture in its namespace, the
    only way its tests can use it: imported (by name or `*`), or defined."""
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.ImportFrom) and any(a.name in (BROWSER, "*") or a.asname == BROWSER for a in node.names):
            return True
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == BROWSER:
            return True
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == BROWSER for t in node.targets):
            return True
    return False


def test_the_browser_job_runs_every_module_that_can_have_a_browser_test():
    """browser-tests collects only tests/test_ui*.py, so that a module-level
    skip elsewhere (test_probe.py's, for lilv) is not counted against it.
    Read from the source, not collected, so a module that skips here is
    checked too: a browser test outside that glob would run in no job."""
    run = step(browser_job(), "Run the browser tests")["run"]
    assert re.search(r"--shard \$\{\{ matrix\.shard \}\}/\d+ tests/test_ui\*\.py 2>&1", run), run
    # The modules pytest collects (its default `python_files`), and conftest,
    # whose fixtures every module sees; helpers such as guide_shots.py that
    # launch a browser of their own hold no tests.
    modules = {*TESTS.glob("test_*.py"), *TESTS.glob("*_test.py"), TESTS / "conftest.py"}
    having = sorted(p.name for p in modules if _binds_browser(p.read_text()))
    assert "test_ui.py" in having and len(having) > 10, having
    assert [name for name in having if not re.fullmatch(r"test_ui\w*\.py", name)] == []


@pytest.mark.parametrize("source, binds", [
    ("from test_ui import Page, browser, served\n", True),
    ("from test_ui import browser as b\n", True),
    ("from test_ui import *\n", True),
    ("import pytest\n@pytest.fixture\ndef browser():\n    pass\n", True),
    ("from test_ui import Page, served\n", False),
])
def test_what_counts_as_having_the_browser_fixture(source, binds):
    assert _binds_browser(source) is binds


def test_a_browser_shard_that_hangs_is_stopped_in_minutes_not_six_hours():
    """GitHub's default is 360 minutes. A shard is estimated at about 12
    (review A15), so 30 leaves room for a slow runner and none for a hang."""
    assert browser_job().get("timeout-minutes") == 30


def test_chromium_is_cached_per_architecture():
    """A Chromium fetched on x64 would not run on an arm64 runner."""
    key = next(s for s in browser_job()["steps"] if s.get("uses", "").startswith("actions/cache@"))["with"]["key"]
    assert "${{ runner.arch }}" in key and "${{ runner.os }}" in key, key


def _suites_that_feed_a_skip_check() -> dict[str, str]:
    """Each step whose log a skip check greps for `^SKIPPED`, and its run."""
    container = next(s for s in yaml.safe_load(CONTAINER.read_text())["jobs"]["slow"]["steps"]
                     if "sushi-rig-ci python -m pytest" in s.get("run", ""))
    return {
        "fast": step(fast_job(), "Run the fast test suite"),
        "browser": step(browser_job(), "Run the browser tests"),
        "container": container,
    }


def test_the_logs_the_skip_checks_read_are_not_coloured():
    """pytest colours its output when FORCE_COLOR or PY_COLORS=1 is set, and
    a coloured skip line starts with an escape, not `SKIPPED`, so `^SKIPPED`
    would pass over it. PY_COLORS=0 is read before FORCE_COLOR, so each
    suite whose log is checked sets it: in the step's env on a runner, and
    into the container with -e."""
    for name, suite in _suites_that_feed_a_skip_check().items():
        if name == "container":
            assert "docker run --rm -e PY_COLORS=0 sushi-rig-ci python -m pytest" in suite["run"], suite["run"]
        else:
            assert str(suite.get("env", {}).get("PY_COLORS")) == "0", (name, suite.get("env"))


@pytest.mark.parametrize("env, coloured", [
    ({"FORCE_COLOR": "1"}, True),
    ({"FORCE_COLOR": "1", "PY_COLORS": "0"}, False),
])
def test_py_colors_0_keeps_a_skip_line_plain_whatever_force_color_says(tmp_path, env, coloured):
    """What the test above relies on, asked of the installed pytest."""
    import os

    (tmp_path / "test_probe_colour.py").write_text(
        "import pytest\ndef test_skips():\n    pytest.skip('a reason')\n")
    clean = {k: v for k, v in os.environ.items() if k not in ("FORCE_COLOR", "PY_COLORS", "NO_COLOR")}
    done = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-rs", "-p", "no:cacheprovider", "test_probe_colour.py"],
        cwd=tmp_path, capture_output=True, text=True, timeout=120, env={**clean, **env},
    )
    plain = [line for line in done.stdout.splitlines() if line.startswith("SKIPPED")]
    assert ("\x1b[" in done.stdout) is coloured, done.stdout
    assert bool(plain) is not coloured, done.stdout


# --------------------------------------------------------------------------- #
# Sonny's rigs, in a job of their own that never blocks a merge (22 Dec 2026)
# --------------------------------------------------------------------------- #

def test_the_rigs_job_builds_the_image_rig_container_builds():
    """Its fetch and build steps, and what they read, are rig-container.yml's
    word for word: the committed rigs are checked against the Sushi and the
    plugins the gating suite is."""
    container = yaml.safe_load(CONTAINER.read_text())
    rigs = yaml.safe_load(RIGS.read_text())
    slow = container["jobs"]["slow"]
    for name in ("Fetch Sushi", "Build the image"):
        assert step(rigs_job(), name) == step(slow, name), name
    assert rigs_job()["steps"][0] == slow["steps"][0]  # the checkout
    assert rigs["env"] == container["env"] and rigs["permissions"] == container["permissions"]
    assert rigs_job()["runs-on"] == slow["runs-on"]
    ours, theirs = rigs[True], container[True]  # YAML 1.1 reads the `on:` key as True
    assert set(ours["pull_request"]["paths"]) == set(theirs["pull_request"]["paths"]) | {".github/workflows/rig-setup.yml"}
    assert ours["push"] == theirs["push"] and "workflow_dispatch" in ours


def test_the_rigs_job_is_its_own_check_and_cannot_hide_a_failure():
    """Its own workflow, so a broken rig is a red check of its own, named as
    not blocking, and no gating job waits on it; and never continue-on-error,
    which would show it green whatever failed."""
    rigs = yaml.safe_load(RIGS.read_text())
    assert list(rigs["jobs"]) == ["rigs"] and "non-blocking" in rigs["name"]
    assert "non-blocking" in rigs_job()["name"]
    for path in (CI, CONTAINER):
        jobs = yaml.safe_load(path.read_text())["jobs"]
        assert "rigs" not in jobs and all("rigs" not in str(job.get("needs", "")) for job in jobs.values())
    assert "continue-on-error" not in rigs_job()
    assert all("continue-on-error" not in s for s in rigs_job()["steps"])


def _fake_docker(tmp_path, log: str, status: int):
    """A `docker` that prints `log` and exits `status`, first on PATH."""
    bin_ = tmp_path / "bin"
    bin_.mkdir(exist_ok=True)
    (tmp_path / "out.txt").write_text(log)
    docker = bin_ / "docker"
    docker.write_text(f"#!/bin/sh\ncat {tmp_path / 'out.txt'}\nexit {status}\n")
    docker.chmod(0o755)
    return {"PATH": f"{bin_}:/usr/bin:/bin"}


def test_a_broken_rig_fails_the_rigs_job_naming_it(tmp_path):
    """The run step, as the workflow has it: a failing run is an error
    annotation that names each failed test, the rig in its id."""
    script = step(rigs_job(), "The rig set-up's tests")["run"]
    failed = "FAILED tests/test_rig_fixtures.py::test_every_committed_rig_parses_compiles_and_wires[broken] - boom"
    env = _fake_docker(tmp_path, f"..F\n{failed}\n1 failed, 2 passed\n", 1)
    done = subprocess.run(["bash", "-e", "-c", script], cwd=tmp_path, env=env, capture_output=True, text=True,
                          timeout=60)
    assert done.returncode == 1, done
    assert "::error title=The rig set-up fails its checks (non-blocking)::" in done.stdout
    assert "parses_compiles_and_wires[broken]" in done.stdout.split("::error", 1)[1]
    env = _fake_docker(tmp_path, "...\n3 passed\n", 0)
    done = subprocess.run(["bash", "-e", "-c", script], cwd=tmp_path, env=env, capture_output=True, text=True,
                          timeout=60)
    assert done.returncode == 0 and "::error" not in done.stdout, done


def test_the_rigs_job_fails_on_any_skip(tmp_path):
    check = step(rigs_job(), "No rig set-up test skipped")
    assert check["if"] == "${{ !cancelled() && (steps.rigs.outcome == 'success' || steps.rigs.outcome == 'failure') }}"
    assert step(rigs_job(), "The rig set-up's tests")["id"] == "rigs"

    def run(log):
        here = tmp_path / str(len(list(tmp_path.iterdir())))
        here.mkdir()
        if log is not None:
            (here / "rigs.log").write_text(log)
        return subprocess.run(["bash", "-e", "-c", check["run"]], cwd=here, capture_output=True, text=True, timeout=60)

    skipped = run("s.\nSKIPPED [1] tests/test_stereo.py:40: needs the Sushi binary\n1 passed, 1 skipped\n")
    assert skipped.returncode == 1 and "::error title=Rig set-up tests were skipped::" in skipped.stdout
    assert run(None).returncode == 1
    assert run("..\n2 passed\n").returncode == 0


def test_the_default_run_leaves_the_committed_rigs_out_and_m_names_them_in():
    """conftest: no `-m`, or one that does not name `rig_setup`, leaves
    them out; `-m rig_setup` runs them, and only them."""
    target = "tests/test_rig_fixtures.py"
    marked = set(_collect("-m", COMMITTED_RIGS, target))
    default = set(_collect(target))
    not_slow = set(_collect("-m", "not slow", target))
    everything = set(_collect("-m", f"{COMMITTED_RIGS} or not {COMMITTED_RIGS}", target))
    assert any("test_every_committed_rig_parses_compiles_and_wires" in i for i in marked), marked
    assert marked and not marked & default and not marked & not_slow
    assert everything == marked | default


def test_no_frozen_case_is_left_to_the_non_blocking_job():
    """A test that takes cases from both the frozen set and the live set-up
    is marked `rig_setup` on its live cases alone, so its frozen ones gate
    (review of #399: two of test_probes.py's and one of
    test_rigfile_master.py's were marked whole, and 39 frozen cases gated
    nowhere). Every frozen case says so in its id (test_probes.py's v1
    sources do not, but share their test with frozen cases that do).

    The quick half, by id, on every leg; the case that does not say it is
    frozen is `test_every_case_left_to_the_non_blocking_job_reads_the_rig_set_up`'s,
    which asks what each case reads."""
    marked = _collect("-m", COMMITTED_RIGS)
    # Not vacuous, whatever the set-up holds (a count would follow it):
    assert "tests/test_rig_fixtures.py::test_a_test_marked_as_reading_the_committed_rigs_may" in marked
    assert [i for i in marked if "frozen" in i.lower()] == []


_EVIDENCE_PLUGIN = """
import hashlib, inspect, json, os, sys, types
from pathlib import Path

import pytest

_live = []  # the set-up's three folders, the checkout's own and the stand-in's
_root = ""
_current = [None]
_read = set()
_called = set()


def _within(path, folder):
    return path == folder or path.startswith(folder + os.sep)


def _a_path(value):
    if isinstance(value, os.PathLike) or (isinstance(value, str) and os.sep in value and len(value) < 4096):
        return os.path.realpath(os.fsdecode(value))
    return None


def _holds_set_up(value, depth=0):
    \"\"\"Whether a path into the set-up is anywhere in `value`.\"\"\"
    if depth > 6:
        return False
    path = _a_path(value)
    if path is not None:
        return any(_within(path, folder) for folder in _live)
    if isinstance(value, dict):
        return any(_holds_set_up(v, depth + 1) for v in value.values())
    if isinstance(value, (list, tuple, set, frozenset)):
        return any(_holds_set_up(v, depth + 1) for v in value)
    return False


def _data(value, depth=0):
    \"\"\"`value` as data alone, for a digest that is the same in every
    process: an object that is not data, or a path outside the checkout,
    is a placeholder, so that only what was read can make two differ.\"\"\"
    if depth > 8:
        return "<deep>"
    if value is None or isinstance(value, (bool, int, float)):
        return repr(value)
    if isinstance(value, (str, os.PathLike)):
        path = _a_path(value)
        if path is not None:
            return path if _within(path, _root) else "<path>"
        return value
    if isinstance(value, dict):
        return sorted([_data(k, depth + 1), _data(v, depth + 1)] for k, v in value.items())
    if isinstance(value, (set, frozenset)):
        return sorted((_data(v, depth + 1) for v in value), key=repr)
    if isinstance(value, (list, tuple)):
        return [_data(v, depth + 1) for v in value]
    return "<object>"


# rig_fixtures' ways to the set-up ("The committed rigs, and the only ways
# to them"): a case whose code, or a helper's of its module, names one reads it.
_READERS = {"committed", "valid_committed", "committed_that", "controller_of",
            "COMMITTED", "COMMITTED_MACHINE", "LIVE_MACHINES", "LIVE_PATCHBAY"}


def _given(item):
    \"\"\"What a case is given, and whether it names a way to the set-up:
    its parameters, and the module globals its test's code names, and those
    of each helper of its own module it calls (three calls deep). A mapping indexed by one of the case's parameters, or by a string
    its test's code holds, is taken at that key alone (`SETS[where]`).\"\"\"
    params = dict(item.callspec.params) if hasattr(item, "callspec") else {}
    fn = getattr(item, "obj", None)
    fn = inspect.unwrap(getattr(fn, "__func__", fn))
    tests = os.environ["RIGS_STANDIN_TESTS"]
    named, seen, reads = {}, set(), [False]

    def names_of(code):
        names, consts = set(code.co_names), set()
        for const in code.co_consts:
            if isinstance(const, types.CodeType):
                more, more_consts = names_of(const)
                names |= more
                consts |= more_consts
            elif isinstance(const, str):
                consts.add(const)
        return names, consts

    top, keys = names_of(fn.__code__) if getattr(fn, "__code__", None) is not None else (set(), set())
    keys |= {v for v in params.values() if isinstance(v, str)}
    keys |= {d for d in (getattr(fn, "__defaults__", None) or ()) if isinstance(d, str)}

    def helper(fn, value):
        return (isinstance(value, types.FunctionType) and value.__module__ == fn.__module__
                and value.__code__.co_filename.startswith(tests))

    def walk(fn, names, depth):
        scope = fn.__globals__
        # A helper's string defaults are keys too, taken before any mapping
        # is (`compiled(name, where="frozen")` picks `SETS["frozen"]`): a
        # default is not in its code, and would leave the whole mapping in.
        keys.update(d for name in names if helper(fn, scope.get(name))
                    for d in (scope[name].__defaults__ or ()) if isinstance(d, str))
        for name in sorted(names):
            if name in _READERS and ("rig_fixtures" in names or getattr(scope.get(name), "__module__", "") == "rig_fixtures"):
                reads[0] = True
            if name not in scope or isinstance(scope[name], types.ModuleType):
                continue
            value = scope[name]
            if isinstance(value, dict):
                picked = [value[k] for k in sorted(keys) if k in value]
                value = picked or value
            named[f"{scope.get('__name__')}.{name}"] = value
            # A helper of the test's own module; not rig_fixtures' insides,
            # where every way to the set-up is named.
            if helper(fn, value) and value not in seen and depth < 3:
                seen.add(value)
                walk(value, names_of(value.__code__)[0], depth + 1)

    if getattr(fn, "__globals__", None) is not None:
        walk(fn, top, 0)
    return params, named, reads[0]


def _audit(event, args):
    if _current[0] is None or event not in ("open", "os.scandir", "os.listdir") or not args:
        return
    try:
        path = _a_path(args[0])
        if path is not None and any(_within(path, folder) for folder in _live):
            _read.add(_current[0])
    except Exception:
        return


@pytest.hookimpl(trylast=True)
def pytest_collection_modifyitems(config, items):
    global _root
    import rig_fixtures

    from sushi_rig.paths import checkout_root

    standin = Path(os.environ["RIGS_STANDIN"])
    _root = os.path.realpath(checkout_root())
    _live[:] = sorted({*rig_fixtures._LIVE, *(os.path.realpath(standin / f) for f in ("rigs", "machines", "Patchbay"))})
    cases = {}
    for item in items:
        params, named, reader = _given(item)
        skip = item.get_closest_marker("skip")
        cases[item.nodeid] = {
            # pytest's own case for a parametrize over nothing: the set-up's files, with none there.
            "over_nothing": bool(skip and str(skip.kwargs.get("reason", "")).startswith("got empty parameter set")),
            "path": reader or _holds_set_up(params) or _holds_set_up(named),
            "given": hashlib.sha256(json.dumps(_data([params, named])).encode()).hexdigest(),
        }
    config.stash_evidence = cases
    sys.addaudithook(_audit)


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_protocol(item, nextitem):
    _current[0] = item.nodeid
    yield
    _current[0] = None


def pytest_runtest_logreport(report):
    # A case whose set-up did not finish (a browser that would not start, a
    # fixture that failed) never reached its own code: what it reads there
    # was not seen, so it is not judged, rather than taken to read nothing.
    if report.when == "setup" and report.passed:
        _called.add(report.nodeid)


def pytest_sessionfinish(session):
    cases = getattr(session.config, "stash_evidence", {})
    for nodeid, case in cases.items():
        case["read"] = nodeid in _read
        case["called"] = nodeid in _called
    Path(os.environ["RIGS_EVIDENCE"]).write_text(json.dumps(cases))
"""


def _set_up_evidence(tmp_path, *, run: bool, standin, extra=()) -> dict:
    """Each `rig_setup` case, and what says it reads the rig set-up, from a
    pytest run (or, `run=False`, a collection) with `standin` for the
    set-up: `_EVIDENCE_PLUGIN`'s report."""
    plugin = tmp_path / "plugin"
    plugin.mkdir(exist_ok=True)
    (plugin / "rigs_standin.py").write_text(_STANDIN_PLUGIN)
    (plugin / "rigs_evidence.py").write_text(_EVIDENCE_PLUGIN)
    report = tmp_path / f"evidence-{standin.name}-{'run' if run else 'collect'}.json"
    env = dict(os.environ)
    env.update(RIGS_STANDIN=str(standin), RIGS_STANDIN_TESTS=str(TOOL / "tests"), RIGS_EVIDENCE=str(report),
               PYTHONPATH=os.pathsep.join([str(plugin), env.get("PYTHONPATH", "")]))
    done = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-p", "rigs_standin", "-p", "rigs_evidence",
         *([] if run else ["--collect-only"]), "-m", COMMITTED_RIGS, *extra],
        cwd=TOOL, capture_output=True, text=True, timeout=1500, env=env,
    )
    # What the cases find does not matter here, only what they read: passed
    # (0) and failed (1) are both a run that finished.
    assert done.returncode in (0, 1), done.stdout[-3000:] + done.stderr[-3000:]
    return json.loads(report.read_text())


def _set_ups(tmp_path):
    """Two stand-ins for the set-up: `none`, its three folders empty, and
    `others`, another machine's (eleven rigs under other names, another
    machine file and patchbay)."""
    from rig_fixtures import FIXTURES, FROZEN, FROZEN_MACHINE

    none, others = tmp_path / "none", tmp_path / "others"
    for standin in (none, others):
        for folder in ("rigs", "machines", "Patchbay"):
            (standin / folder).mkdir(parents=True)
    for path in sorted(FROZEN.glob("*.yaml")):
        (others / "rigs" / f"other-{path.name}").write_bytes(path.read_bytes())
    (others / "machines" / "other-host.yaml").write_bytes(FROZEN_MACHINE.read_bytes())
    (others / "Patchbay" / "rig.qpwgraph").write_bytes((FIXTURES / "patchbay-handmade.qpwgraph").read_bytes())
    return none, others


def _evidenced(nodeid: str, case: dict, other: dict) -> bool:
    return bool(case["over_nothing"] or case["path"] or case["read"]
                or nodeid not in other or other[nodeid]["given"] != case["given"])


def unevidenced(run: dict, other: dict) -> list[str]:
    """The cases of `run` (a run with the set-up emptied) that nothing says
    read the set-up. A case reads it if any of these holds:

    - it is pytest's case for a parametrize over nothing (the set-up's files,
      with none there);
    - its parameters, or a module global its test's code names, hold a path
      into the set-up, or its code names one of rig_fixtures' ways to it
      (`committed`, `valid_committed`, ...), itself or through a helper of
      its module;
    - what it is given (those parameters and globals, as data) differs with
      another set-up in its place (`other`), or it is not there at all then:
      it was made from what the set-up holds. A mapping is taken at the key
      the case picks, where a parameter, a string in its code, or a string
      default of a helper it calls names one (`SETS[where]`, `where="frozen"`);
    - it opened, scanned or listed something in the set-up while it ran.

    A case whose set-up did not finish is not judged here (`not_judged`):
    its own code never ran, so a read there could not be seen.

    What it does not see: a case that takes its frozen half by a test of a
    value in its own body, not by a key, of something that holds both, a
    way to the set-up it names (`valid_committed() if which == "committed"
    else []`) or a global (`COMMITTED_COMPILED if where == "committed" else
    {}`): it names the way, or is given what differs with the set-up, so
    each of its cases is taken to read it. Swept by hand for #404's review,
    eleven modules marked `rig_setup` whole (test_rig_diff, test_patchbay,
    test_ui_mix, test_doctor, test_probes, test_rigfile_master,
    test_ui_pedals, test_stereo, test_stereo_compile, test_render_spread,
    test_machine): of their 1,171 cases not marked already, 1,051 were
    named, 106 not judged (their set-up skips here, with no Sushi, lilv or
    plugins), and 14 passed. Thirteen of those have "frozen" in their ids,
    so the quick check names them;
    `test_rig_diff.py::test_steps_name_only_what_the_routes_take`, whose
    helper computes what it takes, passes both. Nor does it see a read by a
    child process, anything of a case not collected here, or a way to the
    set-up that does not go by its folders: `rig_fixtures.controller_of`
    globs the checkout's own machines/, not `LIVE_MACHINES`, and a case
    naming it is excused all the same.
    """
    return sorted(nodeid for nodeid, case in run.items()
                  if case.get("called", True) and not _evidenced(nodeid, case, other))


def not_judged(run: dict, other: dict) -> list[str]:
    """The cases of `run` with nothing to say they read the set-up whose own
    set-up did not finish, so whose code never ran: not judged either way."""
    return sorted(nodeid for nodeid, case in run.items()
                  if not case.get("called", True) and not _evidenced(nodeid, case, other))


@pytest.mark.slow
def test_every_case_left_to_the_non_blocking_job_reads_the_rig_set_up(tmp_path):
    """The marker is for the set-up's tests alone: a test of frozen data
    marked `rig_setup` gates nowhere, whatever it is called (review of
    #399: two of test_probes.py's and one of test_rigfile_master.py's were
    marked whole, and 39 frozen cases gated nowhere). Asked of what each
    case does, not of its id: every case `-m rig_setup` selects is run with
    the set-up emptied, and collected with another in its place, and each
    must be seen to read the set-up (`unevidenced`). What the cases find is
    not asked; slow, since it runs every one of them."""
    none, others = _set_ups(tmp_path)
    run = _set_up_evidence(tmp_path, run=True, standin=none)
    other = _set_up_evidence(tmp_path, run=False, standin=others)
    # Not vacuous: one case of each kind of evidence, whatever the set-up holds.
    assert run["tests/test_rig_fixtures.py::test_every_committed_rig_parses_compiles_and_wires[NOTSET]"]["over_nothing"]
    assert run["tests/test_patchbay.py::test_the_committed_patchbay_is_clean_against_the_capture[live]"]["path"]
    assert run["tests/test_doctor.py::test_the_command_runs_end_to_end_and_names_every_check"]["read"]
    assert "tests/test_rig_fixtures.py::test_every_committed_rig_parses_compiles_and_wires[other-accustomed]" in other
    assert unevidenced(run, other) == []
    # A case that could not start (no Chromium here, say) is said, as a
    # warning in the run's summary, not failed: its code never ran.
    if unjudged := not_judged(run, other):
        warnings.warn(f"{len(unjudged)} rig_setup case(s) not judged, their set-up did not finish: "
                      + ", ".join(unjudged), stacklevel=1)


def _case(**evidence):
    return {"over_nothing": False, "path": False, "read": False, "given": "a", **evidence}


@pytest.mark.parametrize("case, there, ok", [
    (_case(), _case(), False),
    (_case(over_nothing=True), _case(), True),
    (_case(path=True), _case(), True),
    (_case(read=True), _case(), True),
    (_case(), _case(given="b"), True),
    (_case(), None, True),
    (_case(called=True), _case(), False),
    (_case(called=False), _case(), True),
])
def test_what_counts_as_a_case_reading_the_set_up(case, there, ok):
    run = {"t::x": case}
    other = {} if there is None else {"t::x": there}
    assert (unevidenced(run, other) == []) is ok


def test_a_case_that_never_reached_its_code_is_not_judged_unless_its_evidence_says_already():
    run = {"t::a": _case(called=False), "t::b": _case(called=False, path=True), "t::c": _case(called=True)}
    other = {k: _case() for k in run}
    assert not_judged(run, other) == ["t::a"]
    assert unevidenced(run, other) == ["t::c"]


_STANDIN_PLUGIN = """
import os, sys
from pathlib import Path

import pytest


@pytest.hookimpl(tryfirst=True)
def pytest_collection(session):
    sys.path.insert(0, os.environ["RIGS_STANDIN_TESTS"])
    import rig_fixtures

    standin = Path(os.environ["RIGS_STANDIN"])
    rig_fixtures.COMMITTED = standin / "rigs"
    rig_fixtures.LIVE_MACHINES = standin / "machines"
    rig_fixtures.LIVE_PATCHBAY = standin / "Patchbay"
    rig_fixtures.COMMITTED_MACHINE = standin / "machines" / rig_fixtures.COMMITTED_MACHINE.name
"""


@pytest.mark.slow
def test_what_the_gating_jobs_run_does_not_follow_the_rig_set_up(tmp_path):
    """The whole suite less `rig_setup`, collected with the checkout's own
    set-up as it is, with none (no rigs, no machine file, no patchbay), and
    with another's (eleven other rigs under other names, another machine's
    file, another patchbay): the same tests, case for case. So a test that
    takes cases from config/rigs/, machines/ or Patchbay/ and lacks the
    marker fails here, whatever they hold, rather than in a gating job the
    day one changes or on another machine. (The guard catches a read inside
    a test; a read at import, to parametrize, is `rig_fixtures`' own and
    allowed, and this is what catches it unmarked.)"""
    from rig_fixtures import FIXTURES, FROZEN, FROZEN_MACHINE

    plugin = tmp_path / "plugin"
    plugin.mkdir()
    (plugin / "rigs_standin.py").write_text(_STANDIN_PLUGIN)
    none, others = tmp_path / "none", tmp_path / "others"
    for standin in (none, others):
        for folder in ("rigs", "machines", "Patchbay"):
            (standin / folder).mkdir(parents=True)
    for path in sorted(FROZEN.glob("*.yaml")):
        (others / "rigs" / f"other-{path.name}").write_bytes(path.read_bytes())
    (others / "machines" / "other-host.yaml").write_bytes(FROZEN_MACHINE.read_bytes())
    (others / "Patchbay" / "rig.qpwgraph").write_bytes((FIXTURES / "patchbay-handmade.qpwgraph").read_bytes())

    def collected(standin=None, expression=f"not {COMMITTED_RIGS}", *targets):
        env = dict(os.environ)
        if standin is not None:
            env.update(RIGS_STANDIN=str(standin), RIGS_STANDIN_TESTS=str(TOOL / "tests"),
                       PYTHONPATH=os.pathsep.join([str(plugin), env.get("PYTHONPATH", "")]))
        args = ["-p", "rigs_standin"] if standin is not None else []
        done = subprocess.run(
            [sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider", *args,
             "-m", expression, *targets],
            cwd=TOOL, capture_output=True, text=True, timeout=300, env=env,
        )
        assert done.returncode == 0, done.stdout[-3000:] + done.stderr[-3000:]
        return [line for line in done.stdout.splitlines() if "::" in line]

    real = collected()
    assert len(real) > 1000, len(real)
    for standin in (none, others):
        theirs = collected(standin)
        assert theirs == real, (standin.name, sorted(set(real) ^ set(theirs))[:20])
    # Not vacuous: the stand-in is what the marked tests read.
    marked = collected(others, COMMITTED_RIGS, "tests/test_rig_fixtures.py")
    assert "tests/test_rig_fixtures.py::test_every_committed_rig_parses_compiles_and_wires[other-accustomed]" in marked
    assert not [i for i in collected(none, COMMITTED_RIGS, "tests/test_rig_fixtures.py") if "parses_compiles" in i
                and "NOTSET" not in i]


def _commands(path, job: str) -> list[str]:
    """Each `sushi-rig` command line the job's steps run, its continuation
    lines joined."""
    found = []
    for s in yaml.safe_load(path.read_text())["jobs"][job]["steps"]:
        run = re.sub(r"\\\n\s*", " ", s.get("run", ""))
        found += [m.group(0) for m in re.finditer(r"sushi-rig (?:verify|nulltest)\b[^|\n]*", run)]
    return found


def test_the_gating_container_job_checks_only_the_frozen_half():
    """No `verify --all` (it reads config/rigs/ alone), and each nulltest is
    `--all --only frozen`; rig-setup.yml has the committed half of each."""
    gating = _commands(CONTAINER, "slow")
    assert gating and all(c.startswith("sushi-rig nulltest --all --only frozen ") for c in gating), gating
    assert not [c for c in gating if "verify" in c]
    assert len(gating) == 2  # the check, and its candidates on a failure
    rigs = _commands(RIGS, "rigs")
    assert "sushi-rig verify --all --sushi ./sushi 2>&1 " in rigs, rigs
    nulltests = [c for c in rigs if c.startswith("sushi-rig nulltest")]
    assert len(nulltests) == 2 and all(c.startswith("sushi-rig nulltest --all --only committed ") for c in nulltests)
    assert "--candidates /candidates" in nulltests[0] and "--calibrate" in nulltests[1]
