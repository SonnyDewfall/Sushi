"""Render every ```mermaid block of a Markdown page, to check each one parses (#400).

GitHub renders a ```mermaid block when the page is viewed, and says nothing
when one does not parse: the reader sees an error box where the diagram was.
Mermaid's C4 diagrams (C4Context, C4Container, C4Component) are marked
experimental, so a page of them is worth rendering before it is pushed.

    python3 tool/spikes/channels/render_mermaid.py docs/design/channels.md --out /tmp/diagrams

Each block becomes `<page>-<n>.mmd`, `.svg` and `.png` in `--out`, numbered
from 1 in page order, and the script exits 1 if any block fails, naming it by
its line. It needs mermaid-cli (`npm install @mermaid-js/mermaid-cli`, whose
`mmdc` it finds through `npx` in `--mmdc-dir`) and a Chromium for it to drive,
named in a puppeteer config (`--puppeteer`), e.g.

    {"executablePath": "/opt/pw-browsers/chromium", "args": ["--no-sandbox"]}

Nothing here is installed by the tool, run by the tests or used by CI. Kept as
the check the diagrams in docs/design/channels.md and docs/adr/ were rendered
with, and as the starting point for a docs test if one is wanted.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

_OPEN = re.compile(r"^```mermaid\s*$")
_CLOSE = re.compile(r"^```\s*$")


def blocks(text: str) -> list[tuple[int, str]]:
    """Each ```mermaid block in `text`, as (the line its fence opens on, its body)."""
    found, body, start = [], None, 0
    for number, line in enumerate(text.splitlines(), start=1):
        if body is None and _OPEN.match(line):
            body, start = [], number
        elif body is not None and _CLOSE.match(line):
            found.append((start, "\n".join(body) + "\n"))
            body = None
        elif body is not None:
            body.append(line)
    if body is not None:
        raise SystemExit(f"the ```mermaid block opened on line {start} is never closed")
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("pages", nargs="+", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--mmdc-dir", type=Path, default=Path.cwd(),
                        help="where `npm install @mermaid-js/mermaid-cli` was run")
    parser.add_argument("--puppeteer", type=Path, required=True)
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    failed = 0
    for page in args.pages:
        for index, (line, body) in enumerate(blocks(page.read_text(encoding="utf-8")), start=1):
            stem = args.out / f"{page.stem}-{index}"
            stem.with_suffix(".mmd").write_text(body, encoding="utf-8")
            for suffix in (".svg", ".png"):
                done = subprocess.run(
                    ["npx", "mmdc", "-p", str(args.puppeteer.resolve()), "-i", str(stem.with_suffix(".mmd")),
                     "-o", str(stem.with_suffix(suffix)), "-b", "white", "-s", "2"],
                    cwd=args.mmdc_dir, capture_output=True, text=True, timeout=180)
                if done.returncode != 0:
                    failed += 1
                    said = [l for l in done.stderr.splitlines() if "rror" in l] or done.stderr.splitlines()[-1:]
                    print(f"FAIL {page}:{line} ({suffix}): {said[0].strip() if said else 'mmdc failed'}")
                    break
            else:
                print(f"ok   {page}:{line} -> {stem}.svg, .png")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
