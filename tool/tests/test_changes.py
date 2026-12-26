"""The change log: a file per change under `changes/`, and MANIFEST.md frozen.

Every change used to append to the end of MANIFEST.md, so every merge broke
every open pull request there. From 2026-12-24 each change adds its own file,
`changes/<YYYY-MM-DD>-<slug>.md` (changes/README.md), and MANIFEST.md is the
record up to then. This holds each file to its name, its date and the shape
MANIFEST.md's entries had, every slug to one file, and MANIFEST.md to the text
it was frozen with.
"""

from __future__ import annotations

import hashlib
from datetime import date
from pathlib import Path

import pytest

from sushi_rig import changes
from sushi_rig.cli import main

ROOT = Path(__file__).resolve().parents[2]

# MANIFEST.md as it was frozen: its SHA-256. A branch begun before the
# cut-over that merges master can carry its entry at the end of MANIFEST.md
# into the merge; this is what says so. Move the entry into a file under
# changes/ (changes/README.md, "A branch begun before the cut-over") and take
# master's MANIFEST.md. Change this only to correct the frozen record itself,
# on purpose, in a change that says so.
MANIFEST_FROZEN = "9ec3f65ed6d230f87c58a4f1d6b46a851e3f4246a3832910815522c2dca4dc75"

GOOD = "**A title.** What was done, and what is untested. *(2026-12-24)*\n"


def write(root: Path, name: str, text: str = GOOD) -> Path:
    path = root / "changes" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def test_manifest_is_frozen():
    digest = hashlib.sha256((ROOT / "MANIFEST.md").read_bytes()).hexdigest()
    assert digest == MANIFEST_FROZEN, (
        "MANIFEST.md has changed since it was frozen on 2026-12-24. New entries go in changes/, a file "
        "per change: move the entry there (changes/README.md says how) and take master's MANIFEST.md.")


def test_manifest_says_where_the_record_went():
    top = (ROOT / "MANIFEST.md").read_text().splitlines()[:8]
    assert any("[changes/](changes/)" in line for line in top)


def test_every_file_in_changes_is_an_entry():
    assert changes.check(ROOT) == []


def test_there_are_entries_to_check():
    assert changes.entries(ROOT), "changes/ has at least the entry that made it"


def test_a_good_entry_is_said_to_be_good(tmp_path):
    write(tmp_path, "2026-12-24-a-title.md")
    write(tmp_path, "README.md", "# not an entry")
    assert changes.check(tmp_path, today=date(2026, 12, 24)) == []


def test_an_entry_moved_from_a_branch_keeps_its_older_date(tmp_path):
    write(tmp_path, "2026-12-20-older.md", "**Older.** Moved from MANIFEST.md. *(2026-12-20)*")
    assert changes.check(tmp_path, today=date(2026, 12, 24)) == []


def test_a_date_may_say_more_after_it(tmp_path):
    write(tmp_path, "2026-12-24-more.md", "**More.** Text. *(2026-12-24 — and a note)*")
    assert changes.check(tmp_path, today=date(2026, 12, 24)) == []


@pytest.mark.parametrize("name, text, said", [
    ("2026-12-24 A Title.md", GOOD, "not named"),
    ("2026-12-24-a_title.md", GOOD, "not named"),
    ("2026-12-24-a-title.txt", GOOD, "not named"),
    ("a-title.md", GOOD, "not named"),
    ("2026-12-24-.md", GOOD, "not named"),
    ("2026-02-30-a-title.md", GOOD, "is not a date"),
    ("2026-12-24-a-title.md", "A title. Text. *(2026-12-24)*", "bold title"),
    ("2026-12-24-a-title.md", "**A title.** Text.", "does not end with its date"),
    ("2026-12-24-a-title.md", "**A title.** Text. *(2026-12-24)* and more", "does not end with its date"),
    ("2026-12-24-a-title.md", "**A title.** Text. *(2026-12-23)*", "ends dated 2026-12-23"),
    ("2026-12-28-a-title.md", "**A title.** Text. *(2026-12-28)*", "after today"),
])
def test_a_bad_entry_is_said(tmp_path, name, text, said):
    write(tmp_path, name, text)
    problems = changes.check(tmp_path, today=date(2026, 12, 24))
    assert len(problems) == 1 and said in problems[0], problems


def test_tomorrow_is_allowed_for_time_zones(tmp_path):
    write(tmp_path, "2026-12-25-ahead.md", "**Ahead.** Text. *(2026-12-25)*")
    assert changes.check(tmp_path, today=date(2026, 12, 24)) == []


def test_a_slug_is_used_once_whatever_the_dates(tmp_path):
    write(tmp_path, "2026-12-24-same.md")
    write(tmp_path, "2026-12-25-same.md", "**Same.** Again. *(2026-12-25)*")
    problems = changes.check(tmp_path, today=date(2026, 12, 25))
    assert problems == [("changes/2026-12-25-same.md: its slug 'same' is 2026-12-24-same.md's too; "
                         "name the change once")]


def test_entries_are_newest_first(tmp_path):
    write(tmp_path, "2026-12-24-b.md")
    write(tmp_path, "2026-12-24-a.md")
    write(tmp_path, "2026-12-26-c.md", "**C.** Text. *(2026-12-26)*")
    write(tmp_path, "2026-12-20-d.md", "**D.** Text. *(2026-12-20)*")
    assert [e.path.name for e in changes.entries(tmp_path)] == [
        "2026-12-26-c.md", "2026-12-24-b.md", "2026-12-24-a.md", "2026-12-20-d.md"]


def test_render_prints_newest_first_then_where_the_rest_is(tmp_path):
    write(tmp_path, "2026-12-24-a.md", "**A.** Text. *(2026-12-24)*")
    write(tmp_path, "2026-12-26-c.md", "**C.** Text. *(2026-12-26)*")
    out = changes.render(tmp_path)
    assert out.index("**C.**") < out.index("**A.**")
    assert out.rstrip().endswith("Before 2026-12-24: MANIFEST.md, oldest first.")
    since = changes.render(tmp_path, since=date(2026, 12, 25))
    assert "**C.**" in since and "**A.**" not in since


def test_render_with_none_says_so(tmp_path):
    assert changes.render(tmp_path).startswith("No changes recorded yet.")


def test_the_command_prints_and_checks_the_checkout(capsys):
    assert main(["changes"]) == 0
    out = capsys.readouterr().out
    assert "## 2026-12-24-a-file-per-change.md" in out and "MANIFEST.md" in out
    assert main(["changes", "--check"]) == 0
    assert capsys.readouterr() == ("", "")


def test_the_command_says_what_is_wrong(tmp_path, monkeypatch, capsys):
    write(tmp_path, "2026-12-24-a-title.md", "no title, no date")
    monkeypatch.setattr("sushi_rig.paths.checkout_root", lambda: tmp_path)
    assert main(["changes", "--check"]) == 1
    err = capsys.readouterr().err
    assert "bold title" in err and "does not end with its date" in err


def test_the_command_refuses_a_day_it_cannot_read(capsys):
    with pytest.raises(SystemExit, match="--since takes a day"):
        main(["changes", "--since", "yesterday"])
