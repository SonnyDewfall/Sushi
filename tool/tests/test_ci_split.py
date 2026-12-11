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
import re
import subprocess
import sys

import pytest
import yaml
from conftest import BROWSER, shard_of
from test_ci_rig_python import CI, CONTAINER, browser_job, fast_job, step

from sushi_rig.paths import checkout_root

TOOL = checkout_root() / "tool"
TESTS = TOOL / "tests"

# Each job's pytest run, read from the workflows; the job that can run each
# kind of test is the one below it in the docstring of test_every_kind_...
FAST = "fast-tests"
BROWSER_JOB = "browser-tests"
CONTAINER_JOB = "rig-container"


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
    }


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
}


@pytest.fixture(scope="module")
def selected(tmp_path_factory) -> dict[str, set[str]]:
    """Which kinds of test each job's `-m` selects, asked of pytest itself
    over one test of each kind, so the expression is read as pytest reads it."""
    probe = tmp_path_factory.mktemp("kinds")
    (probe / "pytest.ini").write_text("[pytest]\nmarkers =\n    slow: x\n    browser: x\n")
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
    marked = _collect("-m", BROWSER, *targets)
    unmarked = _collect("-m", f"not {BROWSER}", *targets)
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
