"""The change log: a file per change under `changes/`, newest first.

MANIFEST.md was one file that every change appended to, so every merge
conflicted with every open pull request at its end. From `CUTOVER` each
change adds its own file instead, `changes/<date>-<slug>.md`, written as
MANIFEST.md's entries are: a bold title, prose, and the date last, `*(date)*`.
Two pull requests then never touch the same file. MANIFEST.md is kept as it
stood at the cut-over, the record up to then, and is not written to again
(`tests/test_changes.py` holds it to that).

`sushi-rig changes` prints the entries newest first (`render`), and `check`
is what the tests hold every file to. Pure, but for reading the folder.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

#: The day the change log moved to `changes/`: no entry in it is older.
CUTOVER = date(2026, 12, 24)

#: The folder, under a checkout's root.
FOLDER = "changes"

#: What is in the folder and is not an entry.
NOT_ENTRIES = frozenset({"README.md"})

_NAME = re.compile(r"^(\d{4}-\d{2}-\d{2})-([a-z0-9]+(?:-[a-z0-9]+)*)\.md$")
_DATED = re.compile(r"\*\((\d{4}-\d{2}-\d{2})[^)]*\)\*\s*$")


@dataclass(frozen=True)
class Entry:
    path: Path
    day: date
    slug: str
    text: str


def _day(text: str) -> date | None:
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def files(root: Path) -> list[Path]:
    """Every file in the folder that ought to be an entry, by name."""
    folder = root / FOLDER
    if not folder.is_dir():
        return []
    return sorted(p for p in folder.iterdir() if p.name not in NOT_ENTRIES and not p.name.startswith("."))


def check(root: Path, today: date | None = None) -> list[str]:
    """What is wrong with the folder, one line each; [] when nothing is.

    Each file: named `<YYYY-MM-DD>-<slug>.md`, the slug lower case words
    joined by hyphens; a real date, not after tomorrow (`today`, else today in
    UTC, and a day's grace for time zones), and older than the
    cut-over only for an entry a branch begun before it moved here, which
    keeps the day it was written; its text opening with a bold title (`**`) and ending with
    `*(<the same date>)*`, as MANIFEST.md's entries do, which may say more
    inside the brackets after the date. And no slug used twice, whatever
    the dates, so a change is named once."""
    today = today or datetime.now(UTC).date()
    problems: list[str] = []
    slugs: dict[str, str] = {}
    for path in files(root):
        name = path.name
        match = _NAME.match(name)
        if not path.is_file() or not match:
            problems.append(f"{FOLDER}/{name}: not named <YYYY-MM-DD>-<slug>.md, the slug lower-case words "
                            "and digits joined by hyphens")
            continue
        day = _day(match.group(1))
        if day is None:
            problems.append(f"{FOLDER}/{name}: {match.group(1)} is not a date")
            continue
        if day > today + timedelta(days=1):
            problems.append(f"{FOLDER}/{name}: dated {day}, after today ({today})")
        slug = match.group(2)
        if slug in slugs:
            problems.append(f"{FOLDER}/{name}: its slug {slug!r} is {slugs[slug]}'s too; name the change "
                            "once")
        slugs.setdefault(slug, name)
        text = path.read_text(encoding="utf-8").strip()
        if not text.startswith("**"):
            problems.append(f"{FOLDER}/{name}: does not open with a bold title (**...**)")
        dated = _DATED.search(text)
        if dated is None:
            problems.append(f"{FOLDER}/{name}: does not end with its date, *({day})*")
        elif dated.group(1) != match.group(1):
            problems.append(f"{FOLDER}/{name}: ends dated {dated.group(1)}, but is named {match.group(1)}")
    return problems


def entries(root: Path) -> list[Entry]:
    """Every entry that is named as one, newest first: by date, and within a
    day by name, last first."""
    found = []
    for path in files(root):
        match = _NAME.match(path.name)
        day = _day(match.group(1)) if match else None
        if match and day is not None and path.is_file():
            found.append(Entry(path, day, match.group(2), path.read_text(encoding="utf-8").strip()))
    return sorted(found, key=lambda e: (e.day, e.path.name), reverse=True)


def render(root: Path, since: date | None = None) -> str:
    """The entries, newest first, each under its file's name, then where
    the record before the cut-over is. `since` leaves out older ones."""
    shown = [e for e in entries(root) if since is None or e.day >= since]
    parts = [f"## {e.path.name}\n\n{e.text}" for e in shown]
    if not shown:
        parts.append("No changes recorded" + (f" since {since}." if since else " yet."))
    parts.append(f"Before {CUTOVER}: MANIFEST.md, oldest first.")
    return "\n\n".join(parts) + "\n"
