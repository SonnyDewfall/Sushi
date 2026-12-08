"""The GitHub actions the workflows use run on Node 24, and
docs/reference/dependencies.md records the versions the workflows really use.

#322: `actions/checkout@v4`, `actions/setup-python@v5` and
`actions/upload-artifact@v4` target Node 20, which GitHub has deprecated: the
runner forced them onto Node 24 and said so in every job's log.
"""

from __future__ import annotations

import re

import yaml

from sushi_rig.paths import checkout_root

ROOT = checkout_root()
WORKFLOWS = sorted((ROOT / ".github" / "workflows").glob("*.yml"))
DEPENDENCIES = ROOT / "docs" / "reference" / "dependencies.md"

# The first major of each action whose action.yml has `runs.using: node24`,
# read from each one's tags with git (2026-12-08): checkout's v4 is node20 and
# v5 node24; setup-python's v5 node20 and v6 node24; upload-artifact's v4 and
# v5 node20 and v6 node24; cache's v4 node20 and v5 node24. An action from `actions/` not in this table fails
# below until its first Node 24 major is looked up and added.
NODE24_FROM = {
    "actions/checkout": 5,
    "actions/setup-python": 6,
    "actions/upload-artifact": 6,
    "actions/cache": 5,
}


def uses() -> dict[str, set[str]]:
    """Every `uses:` in the workflows, and the files that use it."""
    found: dict[str, set[str]] = {}
    for path in WORKFLOWS:
        for job in yaml.safe_load(path.read_text())["jobs"].values():
            for step in job.get("steps", []):
                if "uses" in step:
                    found.setdefault(step["uses"], set()).add(path.name)
    return found


def test_the_workflows_use_actions():
    """So the tests below are not passing over nothing."""
    assert {u.split("@")[0] for u in uses()} >= set(NODE24_FROM)


def test_every_action_from_actions_runs_on_node_24():
    for use in uses():
        name, _, ref = use.partition("@")
        if not name.startswith("actions/"):
            continue
        assert name in NODE24_FROM, f"{use}: add its first Node 24 major to NODE24_FROM"
        major = re.fullmatch(r"v(\d+)(?:\.\d+)*", ref)
        assert major, f"{use}: not a version tag"
        assert int(major.group(1)) >= NODE24_FROM[name], f"{use} runs on Node 20 or older"


def test_dependencies_md_records_the_versions_and_files_used():
    row = next(l for l in DEPENDENCIES.read_text().splitlines() if l.startswith("| **GitHub Actions** |"))
    used_cell = row.split(" | ")[1]
    recorded = set(re.findall(r"`(actions/[\w-]+@v\d+)`", used_cell))
    assert recorded == set(uses()), (recorded, set(uses()))
    for use, files in uses().items():
        # Each action is followed by the files it is used in, in brackets.
        after = used_cell[used_cell.index(f"`{use}`"):]
        named = after[after.index("(") : after.index(")")]
        assert set(re.findall(r"`([\w-]+\.yml)`", named)) == files, (use, named, files)
