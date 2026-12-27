"""The named values (#232): the page's colours and its scale.

A rule in style.css names a colour, never writes one: every colour the page's
sheets use is in the skin's `:root` (skins/rack.css, the UI plan's pull
request 16), once, under a name that says what it is for, and a declaration
anywhere else, in either sheet, writes none of its own -- no hex, no `rgb()`,
`rgba()`, `hsl()` or `hsla()` (nor the newer colour functions), and no colour
by its CSS name (`white`, `red`, `Canvas`). `transparent`, `currentColor`,
`inherit` and `none` are not colours of the sheet's own and are allowed.
That is what lets a skin be a second list of values, and what stops the same
grey being written three ways in three features (the design review of 1 Dec
2026 counted 20 colours written by hand beside 24 named ones, and nine more
written as `rgba()`). These are checks of the file as text, with no browser:
the page looking the same after they were named was checked in a browser
once, by comparing every element's computed colours before and after, and is
not something a test here can hold.

Only style.css and the skins are held to it: Rack, and Glass (skins/glass.css,
the plan's pull request 17), which is laid over Rack and names colours of its
own beside Rack's, never Rack's again. The page's scripts set colours of their own
(app.js a unit's swatch, visualiser-eq.js its drawing), and `guide.css` (the
Help pages) is a page of its own with a palette of its own.
"""

from __future__ import annotations

import re
import textwrap
from decimal import Decimal
from pathlib import Path

import sushi_rig.ui

STATIC = Path(sushi_rig.ui.__file__).parent / "static"
HEX = re.compile(r"#(?:[0-9A-Fa-f]{8}|[0-9A-Fa-f]{6}|[0-9A-Fa-f]{3,4})\b")
FUNCTION = re.compile(r"(?<![\w-])(?:rgba?|hsla?|hwb|lab|lch|oklab|oklch|color-mix|color)\(", re.I)
WORD = re.compile(r"(?<![\w-])([A-Za-z]+)(?![\w-])")
# The properties a colour's name is read in: those that take a colour, and a
# custom property, which takes anything. Elsewhere a word is a name of the
# sheet's own (`grid-area: field`, `animation: red 1s`), not a colour.
TAKES_A_COLOUR = re.compile(r"^--|color|background|border|outline|shadow|fill|stroke|filter|caret|column-rule"
                            r"|text-decoration|text-emphasis|scrollbar|mask")
# A declaration: a property, its value, and the `;` or `}` that ends it. A
# selector (`#add`, `a:hover {`) or a media query (`(max-width: 640px) {`)
# ends in `{` and is never one.
DECLARATION = re.compile(r"([\w-]+)\s*:\s*([^;{}]+?)\s*(?=[;}])")
# The colours CSS knows by name (CSS Color 4: the named colours and the
# system colours). Lower case; CSS reads them in any case.
NAMED = set("""
aliceblue antiquewhite aqua aquamarine azure beige bisque black blanchedalmond
blue blueviolet brown burlywood cadetblue chartreuse chocolate coral
cornflowerblue cornsilk crimson cyan darkblue darkcyan darkgoldenrod darkgray
darkgreen darkgrey darkkhaki darkmagenta darkolivegreen darkorange darkorchid
darkred darksalmon darkseagreen darkslateblue darkslategray darkslategrey
darkturquoise darkviolet deeppink deepskyblue dimgray dimgrey dodgerblue
firebrick floralwhite forestgreen fuchsia gainsboro ghostwhite gold goldenrod
gray green greenyellow grey honeydew hotpink indianred indigo ivory khaki
lavender lavenderblush lawngreen lemonchiffon lightblue lightcoral lightcyan
lightgoldenrodyellow lightgray lightgreen lightgrey lightpink lightsalmon
lightseagreen lightskyblue lightslategray lightslategrey lightsteelblue
lightyellow lime limegreen linen magenta maroon mediumaquamarine mediumblue
mediumorchid mediumpurple mediumseagreen mediumslateblue mediumspringgreen
mediumturquoise mediumvioletred midnightblue mintcream mistyrose moccasin
navajowhite navy oldlace olive olivedrab orange orangered orchid palegoldenrod
palegreen paleturquoise palevioletred papayawhip peachpuff peru pink plum
powderblue purple rebeccapurple red rosybrown royalblue saddlebrown salmon
sandybrown seagreen seashell sienna silver skyblue slateblue slategray
slategrey snow springgreen steelblue tan teal thistle tomato turquoise violet
wheat white whitesmoke yellow yellowgreen
accentcolor accentcolortext activetext buttonborder buttonface buttontext
canvas canvastext field fieldtext graytext highlight highlighttext linktext
mark marktext selecteditem selecteditemtext visitedtext
""".split())


SKIN = "skins/rack.css"
GLASS = "skins/glass.css"
# What Glass may set, laid over Rack: a surface's paint, the colour of its
# edge, its words and its focus ring, never where anything is or how big
# (skins/glass.css).
PAINT = {"background", "background-attachment", "box-shadow", "filter", "backdrop-filter", "border-color", "color",
         "text-shadow", "outline-color"}


def sheet(name: str = "style.css") -> str:
    """A sheet without its comments, which name issues as #123."""
    return re.sub(r"/\*.*?\*/", "", (STATIC / name).read_text(encoding="utf-8"), flags=re.S)


def root_block(css: str) -> str:
    found = re.search(r":root\s*\{(.*?)\n\}", css, re.S)
    assert found, "the sheet has a :root block"
    return found.group(1)


def declared(css: str) -> dict[str, str]:
    return dict(re.findall(r"(--[\w-]+)\s*:\s*([^;]+);", root_block(css)))


def colours_written(prop: str, value: str) -> list[str]:
    """Each colour a declaration's value writes for itself, as written. A
    quoted string or a `url()` is not read: `content: "Red"` writes none."""
    value = re.sub(r"\"[^\"]*\"|'[^']*'|url\([^)]*\)", " ", value)
    named = [word for word in WORD.findall(value) if word.lower() in NAMED] if TAKES_A_COLOUR.search(prop) else []
    return HEX.findall(value) + [m.group(0) + "…" for m in FUNCTION.finditer(value)] + named


def written_outside_root(css: str) -> list[str]:
    outside = css.replace(root_block(css), "", 1)
    return [f"{prop}: {value}" for prop, value in DECLARATION.findall(outside) if colours_written(prop, value)]


def canonical(value: str) -> str | None:
    """A colour as a value, the same however it is spelt: `#000` and
    `#000000`, `rgba(0,0,0,.2)` and `rgba(0, 0, 0, 0.2)`. Opaque, `#RRGGBB`;
    otherwise `rgba(r, g, b, a)`. None for a value that is no colour."""
    value = value.strip()
    if HEX.fullmatch(value):
        digits = value[1:].upper()
        if len(digits) in (3, 4):
            digits = "".join(d * 2 for d in digits)
        r, g, b = (int(digits[i:i + 2], 16) for i in (0, 2, 4))
        alpha = Decimal(int(digits[6:], 16)) / 255 if len(digits) == 8 else Decimal(1)
        alpha = alpha.quantize(Decimal("0.0001"))  # a hex's alpha is in 255ths
    else:
        found = re.fullmatch(r"rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*(?:,\s*(\d*\.?\d+)\s*)?\)", value, re.I)
        if not found:
            return None
        r, g, b = (int(found.group(i)) for i in (1, 2, 3))
        alpha = Decimal(found.group(4) or "1")
    if alpha == 1:
        return f"#{r:02X}{g:02X}{b:02X}"
    return f"rgba({r}, {g}, {b}, {alpha.normalize()})"


def test_the_check_sees_each_way_of_writing_a_colour_and_nothing_else():
    """The check below is a pattern over text, so it is shown what it must
    catch and what it must leave, here, before it is trusted with the sheet."""
    css = textwrap.dedent("""
    :root {
      --ok: #7FB24A;
    }
    #add, a:hover { background: var(--ok); }
    @media (max-width: 640px) { .a { color: currentColor; border: 1px solid transparent; } }
    .b { white-space: nowrap; font-family: var(--mono); content: "Red"; background: url(x.svg#red); }
    .c { color: #fff; }
    .d { border-color: #ABCD }
    .e { box-shadow: 0 0 4px rgba(0, 0, 0, .5); }
    .f { background-image: linear-gradient(hsl(0 0% 0%), transparent); }
    .g { color: white; outline-color: Red; }
    .h { --mine: #123456; }
    .i { fill: Canvas; stroke: inherit; text-decoration-color: none; }
    .j { filter: drop-shadow(0 0 2px black); }
    .k { grid-area: field; animation: red 1s; }
    """)
    assert written_outside_root(css) == [
        "color: #fff",
        "border-color: #ABCD",
        "box-shadow: 0 0 4px rgba(0, 0, 0, .5)",
        "background-image: linear-gradient(hsl(0 0% 0%), transparent)",
        "color: white",
        "outline-color: Red",
        "--mine: #123456",
        "fill: Canvas",
        "filter: drop-shadow(0 0 2px black)",
    ]
    assert [canonical(v) for v in ("#000", "#000000", "#fff8", "#FFFFFF88", "rgba(0,0,0,.2)",
                                   "rgba(0, 0, 0, 0.20)", "rgb(127, 178, 74)", "12px", "var(--x)")] == \
        ["#000000", "#000000", "rgba(255, 255, 255, 0.5333)", "rgba(255, 255, 255, 0.5333)",
         "rgba(0, 0, 0, 0.2)", "rgba(0, 0, 0, 0.2)",
         "#7FB24A", None, None]


def test_no_rule_writes_a_colour_of_its_own():
    for name in ("style.css", SKIN, GLASS):
        assert written_outside_root(sheet(name)) == [], f"{name}: a colour written outside :root: name it there"


def test_the_palette_is_the_skins_and_style_css_writes_no_colour():
    """The skin's `:root` names every colour (the UI plan's pull request 16):
    style.css's holds the scale and the type, and writes none, so a second
    skin is a second list of the same names."""
    assert [f"{name}: {value}" for name, value in declared(sheet()).items() if colours_written(name, value)] == []
    for skin in (SKIN, GLASS):
        palette = declared(sheet(skin))
        assert palette and all(colours_written(name, value) for name, value in palette.items()), \
            (skin, [name for name, value in palette.items() if not colours_written(name, value)])


def test_glass_names_colours_of_its_own_and_never_rack_s_again():
    """Glass is laid over Rack (the plan's pull request 17): its `:root`
    adds names, and redefines none of Rack's or style.css's, which would
    change Rack's paint under Glass wherever Glass does not paint."""
    assert sorted(set(declared(sheet(GLASS))) & (set(declared(sheet(SKIN))) | set(declared(sheet())))) == []


# A surface's ground and shading, which the skin holds for the desk (the
# plan's pull request 16, skins/rack.css's header). How a ground fills its
# box (`background-size`, `-position`) is style.css's, as a take's cover's is.
GROUND_AND_SHADING = re.compile(r"^(background(-color|-image)?|box-shadow|filter)$")
# A desk rule: one whose selector names the desk or one of its screens.
DESK = re.compile(r"#desk\b|\.desk-|\.setup-")


def rules(css: str) -> list[tuple[str, str]]:
    """Each rule's selector and body, those inside an `@media` too."""
    return [(" ".join(sel.split()), body) for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css)]


def test_the_desk_s_ground_and_shading_are_the_skin_s_and_style_css_draws_none():
    """A desk rule in style.css says where a surface is, how big, its type
    and its edge; its ground and shading (`background`, `box-shadow`,
    `filter`) are the skin's, under the same selector, so a skin laid over
    Rack can repaint them. The skins review (#362) found the set-up
    screens' (#408) left in style.css: their ground over the desk's body,
    a fit past Sushi's, Save with a change, the line under the head."""
    left = [f"{sel} {{ {prop}: {value} }}" for sel, body in rules(sheet()) if DESK.search(sel)
            for prop, value in DECLARATION.findall(body) if GROUND_AND_SHADING.match(prop)]
    assert left == []


# The one name Glass may set in a rule, not in its `:root`: its focus ring's
# bands, set on focus and named first in each focusable control's shadow.
GLASS_RULE_NAMES = {"--glass-ring"}


def test_glass_paints_and_never_lays_out():
    """Glass sets a surface's paint, its edge's colour and its words'
    colour, never a width, a margin, a border's width, a position, a face
    or a transform: so the desk's layout tests hold in it as in Rack. A name
    it sets in a rule is one of `GLASS_RULE_NAMES` only, declared in no
    sheet's `:root` (so never one of style.css's or Rack's, redefined), and
    every property in any sheet that uses it is paint."""
    outside = sheet(GLASS).replace(root_block(sheet(GLASS)), "", 1)
    props = {prop for prop, _ in DECLARATION.findall(outside)}
    names = {prop for prop in props if prop.startswith("--")}
    assert props and sorted(props - names - PAINT) == []
    assert sorted(names - GLASS_RULE_NAMES) == []
    sheets = ("style.css", SKIN, GLASS)
    for name in GLASS_RULE_NAMES:
        assert [s for s in sheets if name in declared(sheet(s))] == [], name
        uses = {(s, prop) for s in sheets for prop, value in DECLARATION.findall(sheet(s))
                if re.search(rf"var\(\s*{re.escape(name)}(?![\w-])", value)}
        assert uses and sorted((s, prop) for s, prop in uses if prop not in PAINT) == [], (name, sorted(uses))


def test_a_colour_is_named_once():
    """Two names for one value are two things to keep in step, unless they
    mean different things. One green has three names that do, each said in
    the sheet: a sound that was measured, a string in tune, and a rig that is
    up with nothing wrong. Over both skins' palettes, Glass's beside Rack's:
    a colour Glass names is one Rack does not. A colour in `:root` is written
    as a hex, `rgb()` or `rgba()`, the forms compared here."""
    colours: dict[str, list[str]] = {}
    for name, value in (declared(sheet(SKIN)) | declared(sheet(GLASS))).items():
        if colours_written(name, value):
            key = canonical(value)
            assert key, f"{name}: {value} is a colour this test cannot compare: write it as a hex or rgba()"
            colours.setdefault(key, []).append(name)
    twice = {value: names for value, names in colours.items() if len(names) > 1}
    assert twice == {"#7FB24A": ["--measured", "--in-tune", "--ok"]}


def test_every_name_a_rule_uses_is_declared():
    """`var(--typo)` is no error to a browser: the property is dropped and the
    element takes whatever it inherits, silently. A name used with a fallback
    (`var(--dock-top, 56px)`) is one the page's script sets, and is left."""
    css = sheet() + sheet(SKIN) + sheet(GLASS)
    names = set(declared(sheet())) | set(declared(sheet(SKIN))) | set(declared(sheet(GLASS))) \
        | set(re.findall(r"(--[\w-]+)\s*:", css))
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
