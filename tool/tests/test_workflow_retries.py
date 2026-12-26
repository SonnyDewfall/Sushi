"""What the CI jobs count in their logs, and the opt-in of the spread table:
what `.github/workflows/rig-container.yml` and `rig-setup.yml` grep for,
against what the reporting code prints, and what conftest leaves out by
default.

Until #423 the jobs also counted the renders retried after gx_detune_'s known
NaN, one `RETRIED-NAN:` line each. The plugin was removed and the retry with
it, so there is nothing of that left to count, and nothing counts it.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from sushi_rig.paths import checkout_root

WORKFLOW = checkout_root() / ".github" / "workflows" / "rig-container.yml"
RIGS_WORKFLOW = checkout_root() / ".github" / "workflows" / "rig-setup.yml"
TESTS = Path(__file__).parent


def _patterns(workflow=WORKFLOW) -> list[str]:
    """Every pattern the workflow counts a log's lines with."""
    return re.findall(r"grep -c '([^']*)' (?:suite|nulltest)\.log", workflow.read_text())


def test_the_workflows_count_only_the_warnings_and_no_retries():
    """rig-setup.yml, which renders the committed rigs (22 Dec 2026), counts
    nulltest's two warnings (#144, test_sound_refs.py), once each;
    rig-container.yml counts nothing, its suite and its nulltest failing
    outright on a NaN render. Neither looks for a retry (#423)."""
    from sushi_rig.nulltest import ORPHAN_PREFIX, STALE_PREFIX

    assert _patterns() == []
    assert sorted(_patterns(RIGS_WORKFLOW)) == sorted([f"^{STALE_PREFIX} ", f"^{ORPHAN_PREFIX} "])
    for workflow in (WORKFLOW, RIGS_WORKFLOW):
        assert "RETRIED-NAN" not in workflow.read_text()
        assert "retried after a NaN" not in workflow.read_text()


class _Reporter:
    def __init__(self, config):
        self.config = config
        self.lines: list[str] = []

    def section(self, title):
        self.lines.append(f"===== {title} =====")

    def write_line(self, line):
        self.lines.append(line)


def test_the_summary_says_nothing_of_retries():
    """With nothing in the stash, the end of a run prints nothing; there is
    no list of retries for a test to put a line in."""
    import conftest
    import spread_table

    reporter = _Reporter(SimpleNamespace(stash={}))
    conftest.pytest_terminal_summary(reporter)
    assert reporter.lines == []
    assert not hasattr(spread_table, "RETRIES") and not hasattr(spread_table, "retries")


def test_the_spread_table_is_left_out_unless_asked_for():
    """Deselected rather than skipped: the container job fails on any skip."""
    pytest.importorskip("numpy")  # test_render_spread.py needs it to be collected at all

    def collected(env):
        result = subprocess.run(
            # The committed rigs' test selected too, which the default run
            # leaves out as well (22 Dec 2026): the count is the spread's.
            [sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider",
             "-m", "rig_setup or not rig_setup", str(TESTS / "test_render_spread.py")],
            capture_output=True, text=True, cwd=TESTS.parent, env=env,
        )
        return result.stdout

    env = {k: v for k, v in os.environ.items() if k != "SUSHI_RIG_SPREAD"}
    default = collected(env)
    assert "test_the_octave_up_alone_renders_finite" in default
    assert "test_rendered_again_and_again" not in default
    assert "13 deselected" in default
    asked = collected({**env, "SUSHI_RIG_SPREAD": "1"})
    assert "test_rendered_again_and_again[electric-octave-up (rig)]" in asked
    assert "deselected" not in asked


@pytest.mark.parametrize("name", ["test_rendered_again_and_again", "test_the_threads_of_an_offline_render"])
def test_the_investigation_carries_the_spread_marker(name):
    pytest.importorskip("numpy")
    import test_render_spread

    marks = {m.name for m in getattr(test_render_spread, name).pytestmark}
    assert {"spread", "slow"} <= marks
