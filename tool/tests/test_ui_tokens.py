"""The page's named values (#232): style.css's colours and its scale.

A rule in style.css names a colour, never writes one: every hex is in
`:root`, once, under a name that says what it is for. That is what lets a
skin be a second list of values, and what stops the same grey being written
three ways in three features (the design review of 1 Dec 2026 counted 20
colours written by hand beside 24 named ones). These are checks of the file
as text, with no browser: the page looking the same after the 20 were named
was checked in a browser once, by comparing every element's computed colours
before and after, and is not something a test here can hold.

`guide.css` (the Help pages) is not held to this: it is a page of its own
with a palette of its own.
"""

from __future__ import annotations

import re
from pathlib import Path

import sushi_rig.ui

STATIC = Path(sushi_rig.ui.__file__).parent / "static"
HEX = re.compile(r"#[0-9A-Fa-f]{3,8}\b")


def sheet() -> str:
    """style.css without its comments, which name issues as #123."""
    return re.sub(r"/\*.*?\*/", "", (STATIC / "style.css").read_text(encoding="utf-8"), flags=re.S)


def root_block(css: str) -> str:
    found = re.search(r":root\s*\{(.*?)\n\}", css, re.S)
    assert found, "style.css has a :root block"
    return found.group(1)


def declared(css: str) -> dict[str, str]:
    return dict(re.findall(r"(--[\w-]+)\s*:\s*([^;]+);", root_block(css)))


def test_no_rule_writes_a_colour_of_its_own():
    css = sheet()
    outside = css.replace(root_block(css), "")
    assert HEX.findall(outside) == [], "a hex outside :root: name it there and use the name"


def test_a_colour_is_named_once():
    """Two names for one value are two things to keep in step, unless they
    mean different things. One green has three names that do, each said in
    the sheet: a sound that was measured, a string in tune, and a rig that is
    up with nothing wrong."""
    colours: dict[str, list[str]] = {}
    for name, value in declared(sheet()).items():
        if HEX.fullmatch(value.strip()):
            colours.setdefault(value.strip().upper(), []).append(name)
    twice = {value: names for value, names in colours.items() if len(names) > 1}
    assert twice == {"#7FB24A": ["--measured", "--in-tune", "--ok"]}


def test_every_name_a_rule_uses_is_declared():
    """`var(--typo)` is no error to a browser: the property is dropped and the
    element takes whatever it inherits, silently. A name used with a fallback
    (`var(--dock-top, 56px)`) is one the page's script sets, and is left."""
    css = sheet()
    names = set(declared(css)) | set(re.findall(r"(--[\w-]+)\s*:", css))
    used = set(re.findall(r"var\(\s*(--[\w-]+)\s*\)", css))
    assert sorted(used - names) == []


def test_the_scale_is_what_the_design_review_set():
    values = declared(sheet())
    assert [values[f"--size-{step}"] for step in ("small", "body", "strong", "name", "title")] == \
        ["12px", "14px", "16px", "20px", "28px"]
    assert [values[f"--space-{step}"] for step in "1234"] == ["4px", "8px", "12px", "16px"]
    assert (values["--radius-box"], values["--radius-round"]) == ("10px", "999px")
    # A control is a thumb high: the 44 px the stage's own tests measure.
    assert (values["--control"], values["--control-large"], values["--fade"]) == ("44px", "64px", ".45")
