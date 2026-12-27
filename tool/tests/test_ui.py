"""The web UI, v0 (#31): the rack (S1), its Save (S4) and takes (S8), and the
stage screen (S5) with its record bar (S7).

Three layers, in this order. The Python decisions (`ui.panel_profile`) and the
agent's UI routes, with no browser. Then `rig.js`'s decisions, imported into a
bare page and called, since the rig machine has no Node and the UI is plain
files: Chromium is the one JavaScript engine this suite can count on having.
Then the two screens, driven in Chromium against a real agent over the fake
rig in `ui_fake.py`, which says what in it is observed and what invented.

Not shown here: any of it against a real Sushi. The fake answers as
`agent.Live` is specified, and `live.read_live_plugins` is read from elkpy
1.3.0, not run.
"""

from __future__ import annotations

import asyncio
import copy
import re
import time
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from datetime import datetime, timedelta, timezone

import pytest

pytest.importorskip("aiohttp")
from aiohttp.test_utils import TestClient, TestServer  # noqa: E402

from sushi_rig.agent import Agent  # noqa: E402
from sushi_rig.library import load_profiles, PROFILES_DIR  # noqa: E402
from sushi_rig.paths import checkout_root  # noqa: E402
from sushi_rig.ui import UI_DIR, panel_profile, panel_profiles  # noqa: E402

from ui_fake import Served, UiRig  # noqa: E402

GXTS9 = "http://guitarix.sourceforge.net/plugins/gxts9#ts9sim"


def gxts9_profile():
    profiles, problems = load_profiles(checkout_root() / PROFILES_DIR)
    assert problems == []
    return profiles[GXTS9]


# --------------------------------------------------------------------------- #
# The profile, flattened for the browser (pure)
# --------------------------------------------------------------------------- #

def test_a_profile_is_flattened_in_the_order_the_panel_lays_it_out():
    flat, problems = panel_profile(gxts9_profile())
    assert problems == []
    assert flat["uri"] == GXTS9 and flat["name"] == "GxTubeScreamer" and flat["file"] == "gxts9.yaml"
    assert flat["groups"] == [{"id": "dirt", "label": "Drive and tone"}, {"id": "output", "label": "Output"}]
    # Groups in the profile's order, then `order` in each; BYPASS has no group and goes last.
    assert [(p["name"], p["group"], p["visibility"]) for p in flat["parameters"]] == [
        ("Drive", "dirt", "primary"), ("Tone", "dirt", "primary"),
        ("Level", "output", "primary"), ("BYPASS", None, "hidden"),
    ]
    level = flat["parameters"][2]
    assert (level["unit"], level["scale"], level["control"], level["phone"]) == \
        (None, "linear", "fader", 1), "the plugin declares no unit, so none is invented"


def test_only_what_the_browser_reads_is_sent_and_no_range():
    """The range comes from Sushi's parameter_info, which is what Sushi
    normalises over; a profile's restated min and max, `order` (used here to
    sort) and `enumeration` would be a contract the page does not honour."""
    flat, _ = panel_profile(gxts9_profile())
    assert set(flat["parameters"][0]) == {
        "name", "label", "group", "visibility", "scale", "control", "phone", "description",
        "unit", "integer", "toggled", "scale_points", "symbol", "limit"}
    # A limit is sent (#178): where the page caps the knob. GxTS9 has none.
    assert flat["parameters"][0]["limit"] is None
    # The port's symbol, a fact, which a card's All reads to leave out the
    # plugin's own bypass (R.ownSwitch).
    symbols = {p["name"]: p["symbol"] for p in gxts9_profile()["parameters"]}
    assert {p["name"]: p["symbol"] for p in flat["parameters"]} == symbols and symbols["BYPASS"] == "BYPASS"


def test_ungrouped_parameters_go_last_in_their_own_order():
    """Ranked once every group is known: an undefined group met between two
    ungrouped parameters must not split them by file position."""
    flat, problems = panel_profile({
        "_file": "u.yaml", "groups": [{"id": "a", "label": "A"}],
        "parameters": [
            {"name": "U1", "order": {"value": 5}},
            {"name": "X", "group": {"value": "x"}},
            {"name": "U2", "order": {"value": 1}},
        ],
    })
    assert [p["name"] for p in flat["parameters"]] == ["X", "U2", "U1"]
    assert problems == ["u.yaml: X names group 'x', which groups does not define"]


@pytest.mark.parametrize("bad, said", [
    ({"parameters": [{"name": "Drive", "group": {"value": ["dirt"]}}]}, "Drive's group is not a name: ['dirt']"),
    ({"plugin": "not a mapping", "parameters": [{"name": "Drive", "group": {"value": {"a": 1}}}]}, "group is not a name"),
    ({"parameters": 3}, "parameters is not a list: 3"),
    ({"groups": "dirt"}, "groups is not a list: 'dirt'"),
])
def test_a_profile_that_cannot_be_laid_out_is_named_and_the_rest_served(bad, said):
    answer = panel_profiles({GXTS9: gxts9_profile(), "urn:bad": {"_file": "bad.yaml", **bad}}, [])
    assert list(answer["profiles"]) == [GXTS9]
    assert len(answer["problems"]) == 1
    assert answer["problems"][0].startswith("bad.yaml: ") and said in answer["problems"][0]
    assert answer["problems"][0].endswith("this profile is not used")


def test_a_non_mapping_plugin_does_not_stop_a_profile_being_laid_out():
    flat, problems = panel_profile({"_file": "p.yaml", "plugin": ["x"], "parameters": [{"name": "A"}]})
    assert (flat["uri"], [p["name"] for p in flat["parameters"]], problems) == (None, ["A"], [])


def test_what_a_profile_does_not_say_is_named_not_guessed():
    flat, problems = panel_profile({
        "_file": "odd.yaml", "plugin": {"uri": "urn:odd"},
        "groups": [{"id": "a", "label": "A"}, {"label": "no id"}],
        "parameters": [
            {"name": "Late", "group": {"value": "a"}, "order": {"value": 2}},
            {"name": "Early", "group": {"value": "a"}, "order": {"value": 1}, "visibility": {"value": "advanced"}},
            {"name": "Stray", "group": {"value": "b"}},
            {"group": {"value": "a"}},
            "not a mapping",
        ],
    })
    assert [p["name"] for p in flat["parameters"]] == ["Early", "Late", "Stray"]
    assert flat["parameters"][1]["visibility"] == "primary", "no visibility is shown, not hidden"
    assert flat["parameters"][1]["label"] == "Late", "no label is the name"
    assert flat["groups"][-1] == {"id": "b", "label": "b"}
    assert problems == [
        "odd.yaml: a group with no id is left out: {'label': 'no id'}",
        "odd.yaml: Stray names group 'b', which groups does not define",
        "odd.yaml: parameter 4 has no name and is left out",
        "odd.yaml: parameter 5 has no name and is left out",
    ]


def test_the_profiles_answer_keeps_the_loaders_problems_first():
    answer = panel_profiles({GXTS9: gxts9_profile()}, ["profile x.yaml cannot be loaded: bad"])
    assert list(answer["profiles"]) == [GXTS9]
    assert answer["problems"] == ["profile x.yaml cannot be loaded: bad"]


# --------------------------------------------------------------------------- #
# The agent's UI routes (no browser)
# --------------------------------------------------------------------------- #

def call(agent, method, path):
    async def go():
        async with TestClient(TestServer(agent.app())) as client:
            response = await client.request(method, path)
            body = await response.read()
            return response.status, response.headers.get("Content-Type", ""), body
    try:
        return asyncio.run(go())
    finally:
        agent._executor.shutdown(wait=True, cancel_futures=True)


def ui_agent(**kwargs):
    kwargs.setdefault("describe", lambda: {"verdict": "running", "running": True, "config_name": "x"})
    kwargs.setdefault("root", checkout_root())
    return Agent(**kwargs)


def test_the_page_and_its_files_are_served_and_nothing_beside_them():
    status, kind, body = call(ui_agent(live=UiRig()), "GET", "/")
    assert status == 200 and kind.startswith("text/html") and b'src="/ui/app.js"' in body
    status, kind, _ = call(ui_agent(live=UiRig()), "GET", "/ui/rig.js")
    assert status == 200 and "javascript" in kind, "a module script must be served as JavaScript"
    for path in ("/ui/../__init__.py", "/ui/%2e%2e/__init__.py", "/ui/../../agent.py", "/ui/__init__.py"):
        status, _, body = call(ui_agent(live=UiRig()), "GET", path)
        assert status in (403, 404) and b"import" not in body, path


@pytest.mark.parametrize("path", ["/ui/", "/ui"])
def test_the_ui_folder_itself_sends_the_browser_to_the_page(path):
    """#111: /ui/ typed by hand answered a JSON 403, which read as a broken
    UI. The folder is not a page; the page is /. A 302, not a 301, which a
    browser would keep for good."""
    async def go():
        async with TestClient(TestServer(ui_agent(live=UiRig()).app())) as client:
            response = await client.get(path, allow_redirects=False)
            return response.status, response.headers.get("Location")
    assert asyncio.run(go()) == (302, "/")


@pytest.mark.parametrize("which", ["frozen", pytest.param("committed", marks=pytest.mark.rig_setup)])
def test_the_rigs_a_start_or_switch_can_name_are_config_rigs(which, frozen_root):
    """The picker's list: config/rigs/ by name, in program order, whether or
    not the running rig's MIDI map switches rigs (which is when /rig lists
    them as `programs`). Which one is up is /health's to say. Of a checkout
    of the frozen rigs, whose names are known, and of this one, whatever
    config/rigs/ holds today."""
    import json

    root = frozen_root if which == "frozen" else checkout_root()
    status, _, body = call(ui_agent(live=UiRig(), root=root), "GET", "/rigs")
    answer = json.loads(body)
    # By file name, as a Program Change counts them: "electric-chorus-2.yaml"
    # sorts before "electric-chorus.yaml", though its name sorts after.
    names = [p.stem for p in sorted((root / "config" / "rigs").glob("*.yaml"), key=lambda p: p.name)]
    # `running` is the running rig's file among them (#129): the fake's
    # state names no file of config/rigs/, so none (test_agent_rigbin.py has it).
    assert status == 200 and answer == {"ok": True, "rigs": names, "running": None}
    if which == "frozen":
        assert names.index("electric-chorus-2") < names.index("electric-chorus") and "electric_board" in names


def profiles_root(tmp_path, *extra):
    """A checkout root whose profiles are gxts9's and `extra`, (name, text) pairs."""
    import shutil

    folder = tmp_path / PROFILES_DIR
    folder.mkdir(parents=True)
    shutil.copy(checkout_root() / PROFILES_DIR / "gxts9.yaml", folder / "gxts9.yaml")
    for name, text in extra:
        (folder / name).write_text(text, encoding="utf-8")
    return tmp_path


BAD_PROFILE = """schema_version: 1
plugin: {uri: 'urn:bad', name: Bad}
parameters:
  - name: Drive
    group: {value: [dirt], provenance: draft}
"""


def test_one_bad_profile_file_is_a_problem_not_a_500(tmp_path):
    import json

    root = profiles_root(tmp_path, ("bad.yaml", BAD_PROFILE))
    status, _, body = call(ui_agent(live=UiRig(), root=root), "GET", "/profiles")
    answer = json.loads(body)
    assert status == 200 and list(answer["profiles"]) == [GXTS9]
    assert answer["problems"] == ["bad.yaml: Drive's group is not a name: ['dirt']; this profile is not used"]


def test_the_ui_files_are_in_the_package_data_a_wheel_carries():
    """`add_static` serves them from the installed package, so a non-editable
    install must carry every one: each file must match a package-data glob.
    (A wheel built from this tree was checked to hold them, 2026-11-02.)
    Matched as setuptools matches: `*` stops at a `/` (glob's, not
    fnmatch's, whose `*` let `ui/static/*.css` take `skins/rack.css`, which
    a wheel then left out: the review of #362)."""
    import glob

    import tomllib

    config = tomllib.loads((checkout_root() / "tool" / "pyproject.toml").read_text(encoding="utf-8"))
    globs = config["tool"]["setuptools"]["package-data"]["sushi_rig"]
    package = UI_DIR.parent.parent
    files = [path.relative_to(package).as_posix() for path in UI_DIR.rglob("*") if path.is_file()]
    assert sorted(files) == ["ui/static/app.js",
                            # The three fonts and their licences (#139), and the home-screen icons.
                            "ui/static/fonts/README.md",
                            "ui/static/fonts/geist-mono/GeistMono.woff2", "ui/static/fonts/geist-mono/OFL.txt",
                            "ui/static/fonts/instrument-sans/InstrumentSans.woff2",
                            "ui/static/fonts/instrument-sans/OFL.txt",
                            "ui/static/fonts/newsreader/Newsreader.woff2", "ui/static/fonts/newsreader/OFL.txt",
                            "ui/static/guide.css",
                            "ui/static/icons/apple-touch-icon.png", "ui/static/icons/icon-192.png",
                            "ui/static/icons/icon-512.png", "ui/static/icons/icon-maskable-512.png",
                            "ui/static/icons/icon-maskable.svg", "ui/static/icons/icon.svg",
                            "ui/static/index.html", "ui/static/manifest.webmanifest", "ui/static/rig.js",
                            "ui/static/screensaver.js",
                            # The skins (the UI plan's pull requests 16 and 17): the choice,
                            # Glass, its sea and where the sea is from, and Rack.
                            "ui/static/skin.js", "ui/static/skins/glass.css", "ui/static/skins/rack.css",
                            "ui/static/skins/sea/SOURCE.txt", "ui/static/skins/sea/sea.jpg", "ui/static/style.css",
                            "ui/static/vendor/butterchurn-2.6.7/LICENSE", "ui/static/vendor/butterchurn-2.6.7/SOURCE.txt",
                            "ui/static/vendor/butterchurn-2.6.7/butterchurn.min.js",
                            "ui/static/visualiser-eq.js", "ui/static/visualiser-presets.js", "ui/static/visualiser-tap.js",
                            "ui/static/visualiser.js"]
    carried = {name for g in globs for name in glob.glob(g, root_dir=package)}
    assert [f for f in files if f not in carried] == []


def test_profiles_are_served_flattened_with_no_rig_needed():
    import json

    status, _, body = call(ui_agent(live=UiRig(), describe=lambda: {"verdict": "absent", "running": False}), "GET", "/profiles")
    answer = json.loads(body)
    assert status == 200 and answer["ok"] is True and answer["problems"] == []
    assert [p["name"] for p in answer["profiles"][GXTS9]["parameters"]] == ["Drive", "Tone", "Level", "BYPASS"]


def test_which_plugin_each_processor_is_comes_with_the_compilers_roles():
    import json

    status, _, body = call(ui_agent(live=UiRig()), "GET", "/live/plugins")
    processors = json.loads(body)["processors"]
    assert status == 200
    assert processors["overdrive"] == {"track": "board", "uri": GXTS9, "uid": None, "type": "lv2", "role": None,
                                       "width": "mono"}  # 1 1 in plugin-ports.txt
    assert {n: p["role"] for n, p in processors.items() if p["role"]} == {
        "board_send": "send", "vocal_send": "send", "master_return": "return", "master_limiter": "limiter"}


def test_a_mono_plugins_copy_to_stereo_has_the_role_stereo_by_its_uid():
    """The page hides role "stereo" (rig.js rackModel); the agent gives it to
    the compiler's copy, known by Sushi's uid whatever it is called."""
    import json

    rig = UiRig()
    rig.chains["board"].insert(1, "renamed")
    rig.classes["renamed"] = {"uri": None, "uid": "sushi.testing.mono_summing", "type": "internal"}
    status, _, body = call(ui_agent(live=rig), "GET", "/live/plugins")
    assert status == 200 and json.loads(body)["processors"]["renamed"]["role"] == "stereo"


def test_a_live_that_cannot_say_which_plugin_is_501_not_an_empty_answer():
    import json

    class Mute(UiRig):
        plugins = None

    status, _, body = call(ui_agent(live=Mute()), "GET", "/live/plugins")
    assert status == 501 and "cannot say which plugin" in json.loads(body)["reason"]


def test_which_plugin_is_refused_while_the_rig_is_changing():
    agent = ui_agent(live=UiRig())

    async def go():
        async with TestClient(TestServer(agent.app())) as client:
            async with agent._lock:  # what a running lifecycle command holds
                agent.busy = "restart"
                response = await client.get("/live/plugins")
                return response.status, (await response.json())["code"]

    try:
        assert asyncio.run(go()) == (409, "busy")
    finally:
        agent._executor.shutdown(wait=True, cancel_futures=True)
    assert agent.live.calls == [], "Sushi was not asked"


def test_the_session_is_read_for_each_processors_plugin_and_track():
    """The stand-in session has elkpy 1.3.0's `SessionState` shape, as
    test_agent_edits.py's does; what Sushi fills it with is not known here."""
    pytest.importorskip("elkpy")
    from types import SimpleNamespace as NS

    from sushi_rig.live import read_live_plugins

    def plugin(name, uid, path, kind):
        return NS(name=name, uid=uid, path=path, type=NS(type=kind))

    session = NS(tracks=[NS(name="guitar", processors=[
        plugin("drive", "", GXTS9, 4), plugin("guitar_send", "sushi.testing.send", "", 1)])])
    controller = NS(session=NS(get_session=lambda: session))
    assert read_live_plugins(controller=controller) == {
        "drive": {"track": "guitar", "uri": GXTS9, "uid": None, "type": "lv2"},
        "guitar_send": {"track": "guitar", "uri": None, "uid": "sushi.testing.send", "type": "internal"},
    }


def test_the_ui_files_are_plain_and_need_no_build():
    """The UI runs from a checkout (sushi_rig/ui/__init__.py): no bundler's
    imports, nothing fetched from the network."""
    # The visualiser's own files too (#176); its vendored butterchurn is
    # test_ui_visualiser.py's to check. Its line about where it runs names
    # http://localhost in words, which fetches nothing.
    own = ("index.html", "app.js", "rig.js", "style.css", "skin.js", "skins/rack.css", "screensaver.js", "visualiser.js",
           "visualiser-presets.js", "visualiser-tap.js", "visualiser-eq.js")
    for name in own:
        text = (UI_DIR / name).read_text(encoding="utf-8").replace("at http://localhost:", "")
        assert "http://" not in text.replace("http://www.w3.org/2000/svg", "") and "https://" not in text, name
    for name in own[1:]:
        if not name.endswith(".js"):
            continue
        for line in (UI_DIR / name).read_text(encoding="utf-8").splitlines():
            if line.startswith("import "):
                assert line.endswith(('from "./rig.js";', 'from "./visualiser-presets.js";',
                                      'from "./visualiser-tap.js";', 'from "./visualiser-eq.js";')), line


def test_a_connection_the_stand_in_takes_as_it_closes_is_closed_with_it(monkeypatch):
    """`Served.close` while a browser is still connecting: a connection taken
    off the listening socket in the loop's last turn before the close is
    closed with the rest, not left half-made with its socket open. Left so,
    the garbage collector found it later, in whatever test was running, and
    asyncio raised in its `__del__` (`PytestUnraisableExceptionWarning`).
    The turn is forced: the loop is held while the client connects and the
    close is asked for, so both are waiting when it runs again."""
    import gc
    import socket
    import sys
    import threading
    import warnings

    gc.collect()  # what earlier tests left is theirs
    unraisable = []
    monkeypatch.setattr(sys, "unraisablehook", lambda u: unraisable.append(f"{u.exc_type.__name__}: {u.exc_value}"))
    s = Served()
    held, go, asked = threading.Event(), threading.Event(), threading.Event()
    s._loop.call_soon_threadsafe(lambda: (held.set(), go.wait(10)))
    assert held.wait(10)
    queue = s._loop.call_soon_threadsafe

    def asking(*a, **k):
        handle = queue(*a, **k)
        asked.set()
        return handle

    monkeypatch.setattr(s._loop, "call_soon_threadsafe", asking)
    closed = []
    closing = threading.Thread(target=lambda: closed.append(s.close() or "closed"))
    try:
        client = socket.create_connection(("127.0.0.1", int(s.url.rsplit(":", 1)[1])), timeout=10)
        closing.start()
        assert asked.wait(10)
    finally:
        go.set()
        if closing.is_alive():
            closing.join(30)
        else:
            s.close()
    assert closed == ["closed"]
    with warnings.catch_warnings(record=True) as said:
        warnings.simplefilter("always")
        gc.collect()
    with client:
        assert client.recv(1) == b""
    assert unraisable == []
    assert [str(w.message) for w in said if "unclosed transport" in str(w.message)] == []


# --------------------------------------------------------------------------- #
# The browser: rig.js's decisions, then the two screens
# --------------------------------------------------------------------------- #

try:
    from playwright.sync_api import Error as PlaywrightError, expect, sync_playwright
except ImportError:  # the [ui-test] extra; the tests above need none of it
    PlaywrightError = expect = sync_playwright = None


@pytest.fixture(scope="module")
def browser():
    # Without the package the browser tests skip, as the lilv and Sushi ones
    # do where those are absent, and the container job (which installs the
    # extra and fails on any skip) is where they must run. A Chromium that
    # will not start is a failure, not a skip: a UI suite that quietly did not
    # run is the silent pass principle 8 is against.
    if sync_playwright is None:
        pytest.skip("the browser tests need playwright: pip install -e 'tool[ui-test]', "
                    "then python -m playwright install chromium")
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        yield browser
        browser.close()


@pytest.fixture
def served():
    with Served() as served:
        yield served


class Page:
    """A page and the JavaScript errors it raised: any is a failure."""

    def __init__(self, browser, url, width=1280, height=900):
        self.page = browser.new_page(viewport={"width": width, "height": height})
        self.errors = []
        self.page.on("pageerror", lambda error: self.errors.append(str(error)))
        self.page.goto(url)

    def close(self):
        self.page.close()
        assert self.errors == []


@pytest.fixture
def blank(request, browser):
    """A page with nothing drawn, to import rig.js into. Its origin is the
    test's agent where the test has one (it asks for `served`, or a fixture
    it uses does); otherwise only the page's own files (conftest's
    `page_files_origin`): rig.js's decisions need no agent, and starting one
    for each was most of these tests' time (review A14)."""
    if "served" in request.fixturenames:
        url = request.getfixturevalue("served").url + "/profiles"
    else:
        url = request.getfixturevalue("page_files_origin") + "/"
    page = Page(browser, url)
    yield page.page
    page.close()


def rigjs(page, body, arg=None):
    """Run `body` (a function body with `R`, rig.js, and `arg`) in the page."""
    return page.evaluate(f"async (arg) => {{ const R = await import('/ui/rig.js'); {body} }}", arg)


# -- values -------------------------------------------------------------------

def test_values_are_shown_in_the_plugins_own_range_and_never_as_0_to_1(blank):
    shown = rigjs(blank, """
      const info = (min, max, value) => ({automatable: true, value, min_domain_value: min, max_domain_value: max});
      const show = (i, e) => R.formatValue(R.makeControl('x', i, e), i.value);
      return [
        show(info(-20, 4, 0.7083333), {label: 'Level'}),            // gxts9 Level at -3
        show(info(100, 1000, 0.4222222), null),                      // Tone at 480: spans 900, no decimals
        show(info(0, 1, 0.62), null),
        show(info(-100, 100, 0.5), {integer: true}),                 // Cents: integer, and never "-0"
        show(info(-120, 24, 120 / 144), {unit: 'dB'}),               // a send at 0 dB
        show(info(-120, 24, 114 / 144), {unit: 'dB'}),
        show(info(0.001, 10, (1 - 0.001) / (10 - 0.001)), {scale: 'db'}), // a linear gain of 1 is 0 dB
        show(info(0, 1, 1), {scale: 'toggle', toggled: true}),
        show(info(0, 3, 1 / 3), {scale: 'enum', scale_points: [{value: 0, label: 'Smooth'}, {value: 1, label: 'Crisp'}]}),
        show({automatable: true, value: 0.3}, null),                 // Sushi gave no range
        R.formatValue(R.makeControl('x', undefined, {label: 'Gone'}), null),
      ];""")
    assert shown == ["−3.0", "480", "0.62", "0", "0 dB", "−6 dB", "0.0 dB", "on", "Crisp", "0.300", "—"]


def test_a_log_scale_drags_by_ratio_and_lands_back_where_it_was(blank):
    out = rigjs(blank, """
      const c = R.makeControl('f', {automatable: true, value: 0, min_domain_value: 20, max_domain_value: 20000}, {scale: 'log'});
      const v = R.valueAt(c, 0.5);
      const zero = R.makeControl('g', {automatable: true, value: 0, min_domain_value: 0, max_domain_value: 10}, {scale: 'log'});
      const step = R.makeControl('s', {automatable: true, value: 0, min_domain_value: -12, max_domain_value: 12}, {integer: true});
      return {real: R.realOf(c, v), back: R.positionOf(c, v), zero: [zero.scale, zero.notes],
              rounded: R.realOf(step, R.valueAt(step, 0.52)), step: R.stepOf(step)};""")
    assert abs(out["real"] - 632.4555) < 1e-3, "halfway from 20 Hz to 20 kHz is their geometric mean"
    assert abs(out["back"] - 0.5) < 1e-9
    assert out["zero"] == ["linear", ["log scale over a range reaching zero: drawn linear"]]
    assert out["rounded"] == 0 and abs(out["step"] - 1 / 24) < 1e-12


# -- what a card shows ----------------------------------------------------------

def test_a_profiled_card_shows_its_groups_and_says_what_the_profile_did_not_foresee(blank, served):
    profile = rigjs(blank, "return (await (await fetch('/profiles')).json()).profiles[arg];", GXTS9)
    info = copy.deepcopy(served.rig.info["overdrive"])
    del info["Tone"]
    info["Extra"] = {"automatable": True, "value": 0.1, "min_domain_value": 0, "max_domain_value": 1}
    panel = rigjs(blank, """
      const p = R.unitPanel(arg.info, arg.profile);
      const names = (cs) => cs.map((c) => [c.name, c.label, c.notes]);
      return {mode: p.mode, groups: p.groups.map((g) => [g.label, names(g.controls)]),
              advanced: names(p.advanced), missing: names(p.missing)};""", {"info": info, "profile": profile})
    assert panel == {
        "mode": "profile",
        "groups": [["Drive and tone", [["Drive", "Drive", []]]], ["Output", [["Level", "Level", []]]]],
        "advanced": [["Extra", "Extra", ["not in the profile"]]],
        "missing": [["Tone", "Tone", []]],
    }, "BYPASS is hidden as the profile says; Tone is missing from the plugin, and said"


def test_a_card_without_a_profile_shows_every_parameter_read_only_ones_too(blank, served):
    panel = rigjs(blank, """
      const p = R.unitPanel(arg, null);
      return [p.mode, p.groups[0].controls.map((c) => [c.name, c.readOnly])];""", served.rig.info["octave"])
    assert panel == ["plain", [["latency", True], ["Cents", False], ["Semitones", False], ["Octaves", False],
                               ["Crispness", False], ["Formant Preserving", False], ["Wet-Dry Mix", False]]]


def test_a_control_no_profile_judged_is_on_a_log_scale_where_its_range_is_positive_and_wider_than_ten(blank):
    """#139's second gap: a plugin with no profile got linear knobs however
    wide its range, where the retired Open Stage Control panel had put a wide
    range on a log drag (its LOG_SCALE_DOMAIN_THRESHOLD, a top of 10 or more).
    A log knob needs a bottom above zero, so the rule is a range above zero
    whose top is more than ten times its bottom; a profile's own scale still
    wins, linear where it says linear."""
    out = rigjs(blank, """
      const info = (min, max) => ({automatable: true, value: 0, min_domain_value: min, max_domain_value: max});
      const plain = (min, max) => R.makeControl('x', info(min, max), null).scale;
      const f = R.makeControl('Freq', info(20, 20000), null);
      return {
        scales: [plain(20, 20000), plain(0.016, 63), plain(100, 1000), plain(0, 1000), plain(-12, 12),
                 plain(0, 1), plain(1, 10.5)],
        mid: R.realOf(f, R.valueAt(f, 0.5)),
        profiled: R.makeControl('Freq', info(20, 20000), {scale: 'linear'}).scale,
        unjudged: R.makeControl('Freq', info(20, 20000), {label: 'Freq'}).scale,
        notProfiled: R.unitPanel({Extra: info(20, 20000)}, {groups: [], parameters: []}).advanced[0].scale,
        ratio: R.LOG_RANGE_RATIO,
      };""")
    assert out["scales"] == ["log", "log", "linear", "linear", "linear", "linear", "log"], \
        "positive and wider than ten: log; ten exactly, reaching zero or crossing it: linear"
    assert abs(out["mid"] - 632.4555) < 1e-3, "halfway is the geometric mean, as a profile's log is"
    assert out["profiled"] == "linear" and out["unjudged"] == "linear", "a profile's entry keeps the profile's word"
    assert out["notProfiled"] == "log", "a parameter the profile does not name is drawn as no profile would"
    assert out["ratio"] == 10


def test_a_card_keeps_what_its_profile_hides_for_its_all_drawn_plainly(blank, served):
    """#139's first gap: a parameter a profile hides was out of reach from the
    page. `unitPanel` keeps each hidden one the running plugin has and can be
    set, drawn plainly: the plugin's own name, its unit and toggle from the
    profile's facts, none of the profile's judgements. Not the plugin's own
    bypass, though (review of #139): the GxTS9 profile hides only its BYPASS,
    which Sushi's bypass stands for, so its card offers no All at all; Level,
    hidden here for the test, is offered by its own name, with no unit, since
    the plugin declares none (a unit is a fact, never invented)."""
    profile = rigjs(blank, "return (await (await fetch('/profiles')).json()).profiles[arg];", GXTS9)
    info = copy.deepcopy(served.rig.info["overdrive"])
    out = rigjs(blank, """
      const profile = JSON.parse(JSON.stringify(arg.profile));
      const shown = (c) => [c.name, c.label, c.scale, c.unit, c.profiled, c.visibility, c.readOnly];
      const asShipped = R.unitPanel(arg.info, profile);
      const level = profile.parameters.find((e) => e.name === 'Level');
      level.visibility = 'hidden';
      level.label = 'Volume';
      const p = R.unitPanel(arg.info, profile);
      // A read-only parameter the profile hides is not offered: it cannot be set.
      const info = JSON.parse(JSON.stringify(arg.info));
      info.Level.automatable = false;
      const plain = R.unitPanel(arg.info, null);
      return {shipped: asShipped.hidden.map(shown), hidden: p.hidden.map(shown),
              readOnly: R.unitPanel(info, profile).hidden.length,
              plain: plain.hidden, shownElsewhere: R.primaryControls(p).concat(p.advanced).map((c) => c.name)};""",
                {"info": info, "profile": profile})
    assert out["shipped"] == [], "the profile hides only BYPASS, the plugin's own bypass: no All"
    assert out["hidden"] == [["Level", "Level", "linear", None, False, "primary", False]], \
        "the plugin's name, not the profile's label 'Volume'; no unit, as the plugin declares none"
    assert out["readOnly"] == 0
    assert out["plain"] == [], "a card with no profile hides nothing"
    assert "BYPASS" not in out["shownElsewhere"] and "Level" not in out["shownElsewhere"]


def test_a_cards_all_leaves_out_the_plugins_own_bypass_or_on_switch(blank):
    """The profiles hide GxTS9's BYPASS, calf's Bypass, a-reverb's Enable and
    string-machine's Enabled (symbol lv2_enabled), GxTape's On and Calf
    Multi Chorus's Active (symbol on): Sushi's bypass is what switches a
    pedal. Bypass and enable(d) are matched as whole words, in any case, in
    the name or the symbol; a word that only contains one is not. On and
    active only as the whole name or symbol: an LFO's or an EQ band's Active
    switches a part of the plugin, and stays in All and on the dials."""
    out = rigjs(blank, """
      const own = (name, symbol) => R.ownSwitch({name, symbol});
      return [own('BYPASS', 'BYPASS'), own('Bypass', 'bypass'), own('Enable', 'enable'),
              own('Enabled', 'lv2_enabled'), own('On', 'lv2_enabled'), own('Fx Bypass', null),
              own('Bypassed', 'byp'), own('Enabler', 'x'), own('Tone', 'fslider1_'), own('Level', null),
              own('On', 'on'), own('Active', 'on'), own('LFO Active', null), own('Online', 'online'),
              own('Inactive', 'x'), own('Tone', 'tone'), own('F1 Active', 'f1_active'),
              own('Floor active', null), own('LFO On', 'lfo_on')];""")
    assert out == [True, True, True, True, True, True, False, False, False, False,
                   True, True, False, False, False, False, False, False, False]


@pytest.mark.parametrize("uri, switch", [
    ("http://guitarix.sourceforge.net/plugins/gxtape#tape", "On"),
    ("http://calf.sourceforge.net/plugins/MultiChorus", "Active"),
], ids=["gxtape", "calf-multichorus"])
def test_a_cards_all_leaves_out_gxtapes_on_and_the_choruss_active(blank, served, uri, switch):
    """Review of #338: GxTape's On and Calf Multi Chorus's Active (symbol
    `on`) are the plugins' own switches, hidden by their profiles. Set to 0
    from All, either silences or bypasses the plugin while the rack shows it
    on, so All leaves them out, as it does a BYPASS; the rest of what each
    profile hides stays in it."""
    profile = rigjs(blank, "return (await (await fetch('/profiles')).json()).profiles[arg];", uri)
    out = rigjs(blank, """
      const info = {};
      for (const e of arg.parameters) {
        info[e.name] = {automatable: true, value: 0.5, min_domain_value: 0, max_domain_value: 1};
      }
      return {hidden: R.unitPanel(info, arg).hidden.map((c) => c.name),
              profileHides: arg.parameters.filter((e) => e.visibility === 'hidden').map((e) => e.name)};""",
                profile)
    assert switch in out["profileHides"]
    assert switch not in out["hidden"], out
    assert sorted(out["hidden"]) == sorted(n for n in out["profileHides"] if n != switch)


def test_a_hidden_parameter_the_plugin_names_the_values_of_is_a_selector_of_them(blank):
    """A hidden enumerated parameter is drawn as one a profile shows is: a
    selector of the plugin's own names for its values (review of #139)."""
    out = rigjs(blank, """
      const info = {automatable: true, value: 0, min_domain_value: 0, max_domain_value: 2};
      const points = [{value: 0, label: 'Off'}, {value: 1, label: 'Soft'}, {value: 2, label: 'Hard'}];
      const entry = R.plainEntry({name: 'Mode', label: 'Clip', unit: null, integer: true, scale_points: points,
                                  visibility: 'hidden', scale: 'linear', control: 'knob'});
      const c = R.makeControl('Mode', info, entry);
      const none = R.makeControl('Mode', info, R.plainEntry({name: 'Mode', integer: true}));
      return {entry, scale: c.scale, control: c.control, choices: c.choices, label: c.label,
              noneScale: none.scale, noneControl: none.control};""")
    assert out["entry"]["scale_points"] == [{"value": 0, "label": "Off"}, {"value": 1, "label": "Soft"},
                                            {"value": 2, "label": "Hard"}]
    assert (out["scale"], out["control"], out["label"]) == ("enum", "selector", "Mode")
    assert [c["label"] for c in out["choices"]] == ["Off", "Soft", "Hard"]
    assert (out["noneScale"], out["noneControl"]) == ("linear", "knob"), "no named values: a knob"


def test_an_integer_on_a_log_scale_steps_by_at_least_one_whole_number(blank):
    """A hidden 1 to 64 integer is drawn on a log scale (wider than ten), and
    a wheel notch or an arrow key of a log knob is a hundredth of its travel,
    which near 1 rounds back to 1: it never moved (review of #139). Each
    step now moves it one whole number at least, the way it was turned, and
    holds at its ends."""
    out = rigjs(blank, """
      const info = {automatable: true, value: 0, min_domain_value: 1, max_domain_value: 64};
      const c = R.makeControl('Voices', info, R.plainEntry({name: 'Voices', integer: true}));
      const at = (real) => R.normalisedOf(c, real);
      const real = (v) => Math.round(R.realOf(c, v));
      const up = [], down = [];
      let v = at(1);
      for (let i = 0; i < 5; i++) { v = R.stepped(c, v, 1); up.push(real(v)); }
      v = at(6);
      for (let i = 0; i < 6; i++) { v = R.stepped(c, v, -1); down.push(real(v)); }
      return {scale: c.scale, up, down, scroll: real(R.scrolled(c, at(2), 1)), fine: real(R.stepped(c, at(3), 1, true)),
              top: real(R.stepped(c, at(64), 1)), far: real(R.stepped(c, at(32), 10))};""")
    assert out["scale"] == "log"
    assert out["up"] == [2, 3, 4, 5, 6] and out["down"] == [5, 4, 3, 2, 1, 1]
    assert out["scroll"] == 3 and out["fine"] == 4, "a notch and a fine step move it too"
    assert out["top"] == 64, "held at the top"
    assert out["far"] > 33, "ten steps high up the range are a log knob's ten, more than one each"


def test_the_rack_keeps_the_send_and_return_apart_by_role_or_by_name(blank, served):
    live = served.rig.snapshot(served.rig.connect())
    plugins = served.rig.plugins(None)
    out = rigjs(blank, """
      const shape = (m) => m.tracks.map((t) => [t.name, t.units.map((u) => u.name), t.send && t.send.name, t.ret && t.ret.name]);
      return [shape(R.rackModel(arg.live, arg.plugins, {})), shape(R.rackModel(arg.live, null, null))];""",
               {"live": live, "plugins": plugins})
    expected = [["board", ["overdrive", "octave", "delay"], "board_send", None],
                ["vocal", ["vocal_delay"], "vocal_send", None],
                ["master", [], None, "master_return"]]
    assert out[0] == expected and out[1] == expected


def test_the_rack_does_not_show_a_mono_plugins_copy_to_stereo_by_role_or_by_name(blank, served):
    """The compiler's `<plugin>_to_stereo` (stereo.py) goes with its plugin,
    so the rack does not offer it: the units are what a move steps past. The
    track's `chain` is still Sushi's whole chain, as the agent logs it."""
    live = copy.deepcopy(served.rig.snapshot(served.rig.connect()))
    board = live["tracks"]["board"]
    board.insert(board.index("overdrive") + 1, "overdrive_to_stereo")
    plugins = copy.deepcopy(served.rig.plugins(None))
    plugins["overdrive_to_stereo"] = {"track": "board", "uri": None, "uid": "sushi.testing.mono_summing",
                                      "type": "internal", "role": "stereo"}
    out = rigjs(blank, """
      const shape = (m) => m.tracks.filter((t) => t.name === 'board').map((t) => [t.units.map((u) => u.name), t.chain]);
      return [shape(R.rackModel(arg.live, arg.plugins, {})), shape(R.rackModel(arg.live, null, null))];""",
                {"live": live, "plugins": plugins})
    expected = [[["overdrive", "octave", "delay"], board]]
    assert out == [expected, expected]


# -- unsaved, and what undo would take ------------------------------------------

STARTED = datetime(2026, 11, 2, 12, 0, 0, 500000, tzinfo=timezone.utc)


def at(seconds):
    return (STARTED.replace(microsecond=0) + timedelta(seconds=seconds)).isoformat(timespec="seconds")


def entry(op, args, previous, seconds=10, **marks):
    return {"at": at(seconds), "op": op, "args": args, "previous": previous, **marks}


def unsaved(page, log, live, first=0):
    return rigjs(page, "return R.unsavedChanges(arg.log, arg.live, arg.rig);",
                 {"log": {"log": log, "first": first}, "live": live, "rig": {"started_at": STARTED.isoformat()}})


def test_unsaved_is_what_differs_from_what_the_first_change_replaced(blank, served):
    live = served.rig.snapshot(served.rig.connect())  # Drive 0.62, delay on, board as built
    drive = lambda v, was, s=10: entry("parameter", {"processor": "overdrive", "parameter": "Drive", "value": v}, was, s)  # noqa: E731
    # Moved and moved back: nothing unsaved.
    assert unsaved(blank, [drive(0.7, 0.62), drive(0.62, 0.7)], live) == {"items": [], "partial": False}
    # Moved, then a second time: one change, from the first value.
    log = [drive(0.5, 0.40), drive(0.62, 0.5, 11),
           entry("bypass", {"processor": "delay", "bypassed": True}, True, 12),
           entry("bypass", {"processor": "delay", "bypassed": False}, True, 13, source="midi")]
    assert unsaved(blank, log, live)["items"] == [
        {"kind": "parameter", "processor": "overdrive", "parameter": "Drive", "from": 0.40, "to": 0.62, "source": None},
        {"kind": "bypass", "processor": "delay", "from": True, "to": False, "source": "midi"},
    ]
    # An undo is a change like the others.
    log = [drive(0.7, 0.62), entry("undo", {"of": "parameter", "processor": "overdrive", "parameter": "Drive", "value": 0.62}, 0.7, 11, undoes=0)]
    assert unsaved(blank, log, live)["items"] == []


def test_unsaved_leaves_out_another_rigs_changes_and_says_when_the_log_is_short(blank, served):
    live = served.rig.snapshot(served.rig.connect())
    drive = entry("parameter", {"processor": "overdrive", "parameter": "Drive", "value": 0.62}, 0.1)
    before_start = {**drive, "at": at(-60)}
    switch = entry("rig", {"rig": "electric_board", "program": 2}, "guitar_vocal")
    assert unsaved(blank, [before_start], live)["items"] == [], "a restart since reloaded the file"
    assert unsaved(blank, [drive, switch], live)["items"] == [], "before the switch was another rig"
    # The same second as the start counts: the log's `at` is to the second.
    assert len(unsaved(blank, [{**drive, "at": at(0)}], live)["items"]) == 1
    assert unsaved(blank, [drive], live, first=40)["partial"] is True
    assert unsaved(blank, [before_start, drive], live, first=40)["partial"] is False


def test_a_reordered_chain_is_unsaved_until_it_is_put_back(blank, served):
    rig = served.rig
    before = list(rig.chains["board"])
    rig.chains["board"][1:3] = ["delay", "octave"]
    moved = entry("move", {"processor": "delay", "direction": "up"}, before)
    items = unsaved(blank, [moved], rig.snapshot(rig.connect()))["items"]
    assert items == [{"kind": "chain", "track": "board", "from": before, "to": rig.chains["board"], "source": None}]
    rig.chains["board"] = before
    assert unsaved(blank, [moved], rig.snapshot(rig.connect()))["items"] == []


def test_a_move_of_a_processor_since_removed_keeps_the_chain_it_started_from(blank):
    """[a, b, c]; c moved up, then removed. The move's own `previous` is the
    baseline, not the chain the remove found: against it, c was removed and
    nothing else moved."""
    live = {"tracks": {"board": ["a", "b"]}, "processors": {}, "parameter_info": {}}
    log = [entry("move", {"processor": "c", "direction": "up"}, ["a", "b", "c"]),
           entry("remove", {"processor": "c"}, {"track": "board", "chain": ["a", "c", "b"], "uri": None, "uid": None, "type": "lv2"}, 11)]
    assert unsaved(blank, log, live)["items"] == [
        {"kind": "removed", "processor": "c", "track": "board", "source": None}]


BOARD = ["overdrive", "octave", "delay", "board_send"]


def add_entry(name, chain_after, s=10, previous=BOARD):
    return entry("add", {"track": "board", "uri": "urn:x", "name": name, "after": None, "copy": None,
                         "chain": chain_after, "defaults": {}}, list(previous), s)


def remove_entry(name, chain_before, s=10):
    return entry("remove", {"processor": name}, {"track": "board", "chain": list(chain_before), "uri": "urn:x",
                                                 "uid": None, "type": "lv2", "copy": None, "parameters": {},
                                                 "bypassed": False}, s)


def board(chain):
    return {"tracks": {"board": list(chain), "master": ["master_return"]}, "processors": {}, "parameter_info": {}}


def test_a_plugin_added_or_removed_is_unsaved_as_that_and_its_undo_nets_it_out(blank):
    added = ["overdrive", "slap", "octave", "delay", "board_send"]
    log = [add_entry("slap", added)]
    assert unsaved(blank, log, board(added))["items"] == [
        {"kind": "added", "processor": "slap", "track": "board", "source": None}]
    # Its undo is logged shaped as the remove it applied, and read as one.
    undone = log + [entry("undo", {"of": "add", "processor": "slap"},
                          {"track": "board", "chain": added, "uri": "urn:x", "uid": None, "type": "lv2",
                           "copy": None, "parameters": {}, "bypassed": False}, 11, undoes=0)]
    assert unsaved(blank, undone, board(BOARD))["items"] == []
    gone = ["overdrive", "octave", "board_send"]
    log = [remove_entry("delay", BOARD)]
    assert unsaved(blank, log, board(gone))["items"] == [
        {"kind": "removed", "processor": "delay", "track": "board", "source": None}]
    # A remove's undo is shaped as the add it applied.
    undone = log + [entry("undo", {"of": "remove", "track": "board", "uri": "urn:x", "name": "delay",
                                   "after": "octave", "parameters": {}, "bypassed": False}, gone, 11, undoes=0)]
    assert unsaved(blank, undone, board(BOARD))["items"] == []


def test_a_copy_to_stereo_is_not_a_change_and_a_move_beside_an_add_is_said_too(blank):
    mono = ["overdrive", "octave", "delay", "ts9", "ts9_to_stereo", "board_send"]
    assert unsaved(blank, [add_entry("ts9", mono)], board(mono))["items"] == [
        {"kind": "added", "processor": "ts9", "track": "board", "source": None}]
    moved = ["octave", "overdrive", "delay", "ts9", "ts9_to_stereo", "board_send"]
    log = [add_entry("ts9", mono), entry("move", {"processor": "octave", "direction": "up"}, mono, 11)]
    assert unsaved(blank, log, board(moved))["items"] == [
        {"kind": "added", "processor": "ts9", "track": "board", "source": None},
        {"kind": "chain", "track": "board", "from": BOARD, "to": moved, "source": None}]
    # Added and removed again: nothing.
    log = [add_entry("ts9", mono), remove_entry("ts9", mono, 11)]
    assert unsaved(blank, log, board(BOARD))["items"] == []


def test_a_chain_whose_baseline_the_log_lacks_is_one_row_not_every_plugin_added(blank):
    """Review of #32: a move logged with no chain before it (`previous`
    null) gave an empty baseline, and every plugin on the track was listed
    as added. With no baseline the change is the chain, from unknown."""
    moved = ["octave", "overdrive", "delay", "board_send"]
    log = [entry("move", {"processor": "octave", "direction": "up"}, None)]
    assert unsaved(blank, log, board(moved))["items"] == [
        {"kind": "chain", "track": "board", "from": None, "to": moved, "source": None}]


def test_a_remove_undone_after_a_save_is_unsaved_as_an_add(blank):
    """The save wrote the rig without the delay; undo passes over it and puts
    the delay back, which the file does not have."""
    gone = ["overdrive", "octave", "board_send"]
    saved = entry("save", {"file": "config/rigs/electric_board.yaml", "how": "updated"}, "config/rigs/electric_board.yaml", 11)
    log = [remove_entry("delay", BOARD), saved,
           entry("undo", {"of": "remove", "track": "board", "uri": "urn:x", "name": "delay", "after": "octave",
                          "parameters": {}, "bypassed": False}, gone, 12, undoes=0)]
    assert unsaved(blank, log, board(BOARD))["items"] == [
        {"kind": "added", "processor": "delay", "track": "board", "source": None}]


def test_a_save_undo_took_back_is_no_baseline(blank, served):
    """#209: a save the one Undo took back (`withdrawn`) put its file back as
    it was, so what came before it is unsaved again, and it is not the last
    save; the agent's own walk (`since_baseline`) skips it alike."""
    live = served.rig.snapshot(served.rig.connect())  # Drive 0.62
    drive = entry("parameter", {"processor": "overdrive", "parameter": "Drive", "value": 0.62}, 0.4, 10)
    saved = {**entry("save", {"file": "config/rigs/electric_board.yaml", "how": "updated"}, "x", 12), "withdrawn": True}
    assert len(unsaved(blank, [drive, saved], live)["items"]) == 1
    assert rigjs(blank, "return R.lastSave(arg);", {"log": [saved], "first": 0}) is None


# -- saving (S4) -------------------------------------------------------------------

def test_unsaved_counts_from_the_newest_save_and_comes_back_after_it(blank, served):
    live = served.rig.snapshot(served.rig.connect())  # Drive 0.62
    drive = lambda v, was, s: entry("parameter", {"processor": "overdrive", "parameter": "Drive", "value": v}, was, s)  # noqa: E731
    saved = entry("save", {"file": "config/rigs/electric_board.yaml", "how": "updated"}, "config/rigs/electric_board.yaml", 12)
    assert len(unsaved(blank, [drive(0.62, 0.4, 10)], live)["items"]) == 1
    assert unsaved(blank, [drive(0.62, 0.4, 10), saved], live)["items"] == [], "the save wrote it"
    # A change after the save is unsaved, from what the save wrote.
    after = unsaved(blank, [drive(0.62, 0.4, 10), saved, drive(0.62, 0.62, 13)], {**live})["items"]
    assert after == [], "moved to what the file has is nothing to save"
    changed = copy.deepcopy(live)
    changed["parameter_info"]["overdrive"]["Drive"]["value"] = 0.3
    assert unsaved(blank, [drive(0.62, 0.4, 10), saved, drive(0.3, 0.62, 13)], changed)["items"] == [
        {"kind": "parameter", "processor": "overdrive", "parameter": "Drive", "from": 0.62, "to": 0.3, "source": None}]
    # And so is an undo after it: undo passes over the save and puts back
    # what the file does not have.
    rolled = copy.deepcopy(live)
    rolled["parameter_info"]["overdrive"]["Drive"]["value"] = 0.4
    undo = entry("undo", {"of": "parameter", "processor": "overdrive", "parameter": "Drive", "value": 0.4}, 0.62, 14, undoes=0)
    assert unsaved(blank, [drive(0.62, 0.4, 10), saved, undo], rolled)["items"] == [
        {"kind": "parameter", "processor": "overdrive", "parameter": "Drive", "from": 0.62, "to": 0.4, "source": None}]
    # A trimmed log that kept the save has its baseline: nothing is missing.
    assert unsaved(blank, [saved], live, first=40)["partial"] is False


@pytest.mark.parametrize("name", ["electric-board-2", "a", "x" * 64, "Board", "../hall", "-lead", "x" * 65,
                                  "a b", "", "café", "hall\n"])
def test_the_page_checks_a_name_by_the_rule_the_agent_saves_by(blank, name):
    from sushi_rig.save import NAME_PATTERN, SaveError, validate_name

    assert rigjs(blank, "return R.NAME_PATTERN;") == NAME_PATTERN.pattern
    try:
        validate_name(name)
        accepted = True
    except SaveError:
        accepted = False
    problem = rigjs(blank, "return R.checkRigName(arg);", name)
    assert (problem is None) == accepted, problem
    assert rigjs(blank, "return R.checkRigName(arg, arg);", "board") == "board is the running rig: Save writes into it."


def test_save_is_offered_whenever_a_rig_saveable_from_here_is_up(blank):
    """Not only while the unsaved list has something: it is what the agent
    saw, and pedals mapped in Sushi, or an agent restarted since, leave the
    rig differing from its file with nothing listed (review, 2026-11-02). A
    v1 run is not offered, with how; nor is a run an older `up` started
    with the retired panel (#139), which /health says (`panel`) because its
    SAVE listener still runs beside it until a restart."""
    def view(rig, busy=None, items=1, pending=None, log=None, agent_started="2026-11-02T09:00:00+00:00"):
        health = {"ok": True, "body": {"rig": rig, "agent": {"busy": busy, "started_at": agent_started}}}
        return rigjs(blank, "return R.saveView(arg.health, {items: new Array(arg.items).fill({})}, arg.pending, arg.log);",
                     {"health": health, "items": items, "pending": pending, "log": log})

    up = {"running": True, "config_name": "electric_board", "rig": "config/rigs/electric_board.yaml",
          "started_at": "2026-11-02T10:00:00+00:00"}
    v = view(up)
    assert (v["save"]["label"], v["save"]["disabled"], v["saveAs"]["disabled"]) == ("Save to electric_board", False, False)
    assert "not committed" in v["note"]
    v = view(up, items=0)
    assert not v["save"]["disabled"] and not v["saveAs"]["disabled"], "nothing seen is not nothing to save"
    assert v["note"] == "Save writes config/rigs/electric_board.yaml in place, keeping its comments. It is not committed: that is yours to do.", \
        "one note whatever the count: the column does not reflow as values change"
    assert (v["dot"]["count"], v["dot"]["text"]) == (0, "")
    assert v["dot"]["title"].startswith("No unsaved changes seen since 2026-11-02T10:00:00+00:00. The agent does not see")
    v = view(up, items=3)
    assert (v["dot"]["count"], v["dot"]["text"], v["dot"]["spoken"]) == (3, "3", ", 3 unsaved changes")
    assert v["dot"]["title"].startswith("3 unsaved changes made through the agent since") and not v["revert"]["disabled"]
    assert view(up, items=0, agent_started="2026-11-02T11:00:00+00:00")["since"] == "2026-11-02T11:00:00+00:00", \
        "an agent started after the rig saw nothing before it"
    log = {"log": [entry("save", {"file": "x"}, None, 30)], "first": 0}
    assert view(up, items=0, log=log)["since"] == at(30)
    v = view(up, busy="restart")
    assert v["save"]["disabled"] and v["saveAs"]["disabled"] and v["note"] == "restart is running: saving waits for it."
    v = view(up, pending={"name": "b"})
    assert v["save"]["disabled"] and v["note"] == "Saving as b…"
    v = view({"running": False})
    assert v["save"]["disabled"] and v["saveAs"]["disabled"] and v["note"] == "No rig is running to save."
    v = view({**up, "rig": None, "config_name": "guitar_vocal"})
    assert v["save"]["disabled"] and v["saveAs"]["disabled"]
    assert v["note"] == ("guitar_vocal was started from a v1 config by an older sushi-rig, so it has no rig file to "
                         "save into. Restart it, which runs config/rigs/guitar_vocal.yaml, and save that.")
    v = view({**up, "mode": "panel", "panel": False})
    assert not v["save"]["disabled"] and not v["saveAs"]["disabled"], "only the agent's word, `panel`, blocks"
    assert "panel" not in v["note"]
    v = view({**up, "panel": True})
    assert v["save"]["disabled"] and v["saveAs"]["disabled"]
    assert v["note"] == ("electric_board was started with the retired panel by an older sushi-rig, and its panel "
                         "and SAVE listener still run beside it. Restart it, which stops them, and save from here.")


def test_a_saves_answer_says_what_was_written_and_what_git_says_of_the_file(blank):
    def outcome(name, answer):
        return rigjs(blank, "return R.saveOutcome(arg.name, arg.answer);", {"name": name, "answer": answer})

    lib = {"commit": "0123456789ab", "dirty": True, "file": "changed", "others": False}
    body = {"ok": True, "file": "config/rigs/electric_board.yaml", "rig": "electric_board", "how": "updated",
            "previous": "config/rigs/electric_board.yaml", "library": lib,
            "amp": {"saved": True, "model": "amp/models/Clean Room.nam"}}
    said = outcome(None, {"ok": True, "body": body})
    assert said["title"] == "Saved electric_board"
    assert said["text"].startswith("Wrote config/rigs/electric_board.yaml in place, keeping its comments.")
    assert "as the agent last sent it (Clean Room)" in said["text"]
    tail = " sushi-rig does not commit: that is yours to do."
    assert said["commit"] == "Not committed: changed on top of commit 0123456." + tail
    new = {**body, "file": "config/rigs/b.yaml", "rig": "b", "how": "new",
           "library": {**lib, "dirty": False, "file": "untracked"},
           "amp": {"saved": False, "why": "the running rig has no amp: it was started with --no-amp, so the file's amp was left as it was"}}
    said = outcome("b", {"ok": True, "body": new})
    assert said["title"] == "Saved as b" and "now the running rig" in said["text"]
    assert "without the comments of config/rigs/electric_board.yaml" in said["text"]
    assert "The amp is not saved: the running rig has no amp" in said["text"]
    assert said["commit"] == "Not committed: a new file git does not track yet, on commit 0123456." + tail

    def commit(**over):
        return rigjs(blank, "return R.commitText(arg);", {**lib, **over})

    # The checkout's `dirty` is not the file's: each is said for itself.
    assert commit(file="unchanged", others=True) == \
        "Nothing to commit: the file is as commit 0123456 has it. Other tracked files have uncommitted changes too."
    assert commit(others=True) == \
        "Not committed: changed on top of commit 0123456. Other tracked files have uncommitted changes too." + tail
    assert commit(file="ignored") == "Not committed: git ignores this file (on commit 0123456)."
    assert commit(file=None, others=None).startswith("Not committed, on commit 0123456: whether this file differs")
    assert rigjs(blank, "return R.commitText(null);").startswith("Not committed. Which commit it sits on is not known")
    refused = outcome("hall", {"ok": False, "reason": "a rig called hall already exists", "code": "taken"})
    assert refused == {"ok": False, "title": "Not saved as hall", "reason": "a rig called hall already exists", "code": "taken"}
    half = outcome("b", {"ok": False, "reason": "config/rigs/b.yaml was written ...", "code": None,
                         "body": {"ok": False, "recorded": False, "file": "config/rigs/b.yaml"}})
    assert half["title"] == "Written, but not running: config/rigs/b.yaml", "not \"not saved\": the file is there"


def test_the_last_save_is_the_newest_save_in_the_log(blank):
    log = [entry("save", {"file": "a"}, None, 10), entry("parameter", {}, 0, 11), entry("save", {"file": "b"}, None, 12)]
    assert rigjs(blank, "return R.lastSave(arg);", {"log": log, "first": 0}) == {"file": "b", "at": at(12)}
    assert rigjs(blank, "return R.lastSave(arg);", {"log": log[1:2], "first": 0}) is None


# -- the rig's state, and the lock -------------------------------------------------

def test_an_up_rig_is_never_shown_as_measured_and_down_is_said(blank):
    states = rigjs(blank, """
      const health = (rig, agent = {}) => ({ok: true, body: {rig, agent}});
      const up = {running: true, config_name: 'electric_board', uptime_seconds: 4320};
      return [
        R.rigStatus(health(up), {ok: true}),
        R.rigStatus(health(up), {ok: false, reason: 'Sushi went away'}),
        R.rigStatus(health({running: false, message: 'No rig is running.'}), null),
        R.rigStatus(health(up, {busy: 'restart'}), null),
        R.rigStatus({ok: false, reason: 'the agent did not answer'}, null),
      ].map((s) => [s.tone, s.title, s.detail, s.measured]);""")
    assert states == [
        ["up", "electric_board", "Up 1 h 12 min · sound not measured", False],
        ["down", "electric_board", "Up, but Sushi did not answer: Sushi went away", False],
        # A rig not running is a state the player chose, not a failure (#111).
        ["off", "Rig down", "No rig is running.", False],
        ["busy", "electric_board", "restart is running", False],
        ["down", "Agent not answering", "the agent did not answer", False],
    ]


def test_live_is_asked_for_only_while_a_rig_is_up_and_still(blank):
    """#111: with no rig up, /live answers 503 every second, and those were
    110 console errors in one session that buried any real one."""
    asks = rigjs(blank, """
      const health = (rig, agent = {}) => ({ok: true, body: {rig, agent}});
      return [
        R.readsLive(health({running: true})),
        R.readsLive(health({running: false})),
        R.readsLive(health({running: true}, {busy: 'up'})),
        R.readsLive({ok: false, reason: 'no agent'}),
        R.readsLive(null),
      ];""")
    assert asks == [True, False, False, False, False]


def test_with_the_push_stream_open_live_is_read_every_five_seconds_unless_asked(blank):
    """The rig review of 4 Dec 2026, A3: /live is a full read of Sushi. With
    the stream open it is read every 5 s, at once when a push or a gesture
    asks, and whenever the page holds no good answer of this run; with the
    stream down, every poll, as before."""
    out = rigjs(blank, """
      const up = {ok: true, body: {rig: {running: true}, agent: {}}};
      const r = (o, h = up) => R.pollReadsLive(h, o);
      const s = {streaming: true, had: true, lastAt: 10000};
      return {ms: R.LIVE_STREAM_MS,
        early: r({...s, now: 14999}), due: r({...s, now: 15000}), asked: r({...s, asked: true, now: 10001}),
        polled: [r({...s, pollMs: 1000, now: 13999}), r({...s, pollMs: 1000, now: 14000})],
        none: r({...s, had: false, now: 10001}), never: r({...s, lastAt: null, now: 10001}),
        down: r({...s, streaming: false, now: 10001}), bare: r(),
        noRig: r({...s, asked: true, now: 99999}, {ok: true, body: {rig: {running: false}, agent: {}}}),
        busy: r({streaming: false}, {ok: true, body: {rig: {running: true}, agent: {busy: 'restart'}}})};""")
    assert out["ms"] == 5000
    assert out["early"] is False and out["due"] is True
    # The review of #356: a poll starts its second after the last one ends,
    # so the read is due that second sooner, and comes by 5 s and a poll's time.
    assert out["polled"] == [False, True]
    assert out["asked"] is True, "a push or a gesture reads it at once"
    assert out["none"] is True and out["never"] is True, "nothing good of this run held: read"
    assert out["down"] is True and out["bare"] is True, "no stream: every poll"
    assert out["noRig"] is False and out["busy"] is False, "readsLive first (#111)"


def test_an_open_stream_counts_only_while_the_agent_is_heard_on_it_and_is_opened_again_after_thirty_quiet_polls(blank):
    """The review of #356: an EventSource stays OPEN on a connection whose
    far end went without closing it (a phone that roamed). So the stream
    counts while an event (its `hello`, a `changed`, the agent's `heartbeat`
    every 15 s of quiet) came within 30 polls, each a second or more apart,
    and one open and quiet that long is opened again."""
    out = rigjs(blank, """
      const h = (o) => R.streamHeard(o);
      return {polls: R.STREAM_QUIET_POLLS,
        heard: h({open: true, heardAt: 10, since: 4, now: 39}),
        quiet: h({open: true, heardAt: 10, since: 4, now: 40}),
        unheard: h({open: true, heardAt: null, since: 4, now: 5}),
        neverHeard: h({open: true, heardAt: null, since: 4, now: 34}),
        closed: h({open: false, heardAt: 10, since: 4, now: 999}),
        bare: h()};""")
    from sushi_rig import events
    assert out["polls"] * 1.0 >= 2 * events.HEARTBEAT, "polls a second or more apart: twice the agent's heartbeat"
    assert out["polls"] == 30
    assert out["heard"] == {"streaming": True, "reopen": False}
    assert out["quiet"] == {"streaming": False, "reopen": True}
    assert out["unheard"] == {"streaming": False, "reopen": False}, "opened, its hello not yet come: not trusted"
    assert out["neverHeard"] == {"streaming": False, "reopen": True}
    assert out["closed"] == {"streaming": False, "reopen": False}, "a stream not open is the browser's to reconnect"
    assert out["bare"] == {"streaming": False, "reopen": False}


def test_a_write_that_failed_is_not_changed_when_refused_and_not_confirmed_when_it_may_have_landed(blank):
    """#358's review: no answer (status 0), a 504, or a 502 the agent marks
    `not_held` (#359: Sushi did not confirm the set in time, and it may land
    after) may have been done: "Not confirmed", and a control's title says
    "Not confirmed: " where it says "Refused: " for the rest. A 4xx, any
    other 502 (Sushi refused it, or the agent put back what it had set), a
    500, an answer saying `ok: false` and the page's own refusal (no
    status) are certain: "Not changed". By code alone, never the words."""
    out = rigjs(blank, """
      const w = (status, code) => R.writeFailedWord(status === undefined ? {ok: false} : {ok: false, status, code});
      const input = (status, code) => R.rigFileOutcome('input', "vocal's input", {ok: false, status, code, reason: 'x', body: {}}).title;
      return {
        unsure: [w(0), w(504), w(502, 'not_held')],
        sure: [w(400), w(404), w(409, 'not_held'), w(422), w(200), w(500), w(502), w(502, 'other'), w(503), w(undefined)],
        words: R.writeFailedWord({ok: false, status: 502, reason: 'Sushi does not hold delay/Feedback at 0.6'}),
        bare: R.writeFailedWord(null),
        input: [input(409), input(502, 'not_held'), input(0), input(502)],
        lines: [R.failedLine('x (test)'), R.failedLine('x (test)', true)]};""")
    assert out["unsure"] == ["Not confirmed"] * 3
    assert out["sure"] == ["Not changed"] * 10
    assert out["words"] == "Not changed", "a 502 without the code, whatever its words"
    assert out["bare"] == "Not changed"
    assert out["input"] == ["Not changed: vocal's input", "Not confirmed: vocal's input",
                            "Not confirmed: vocal's input", "Not changed: vocal's input"]
    assert out["lines"] == ["Refused: x (test)", "Not confirmed: x (test)"]


def test_a_tab_says_a_change_may_not_have_been_applied_where_it_was_not_confirmed(blank):
    """#358's review: the tab's mark says a refused change was refused, and
    one that may have landed (`unconfirmed`, among `failed`) may not have
    been applied; a refusal beside it, certain, is what the tab says."""
    out = rigjs(blank, """
      const model = {tracks: [{name: 'board', units: [{name: 'delay'}, {name: 'drive'}]}]};
      const tabs = [{id: 'board', label: 'board'}];
      const m = (failed, unconfirmed) => R.tabMarks(tabs, model, {failed, unconfirmed}).board;
      const p = (n, c) => `p\u0000${n}\u0000${c}`;
      return [m([p('delay', 'Feedback')], []), m([p('delay', 'Feedback')], [p('delay', 'Feedback')]),
        m([p('delay', 'Feedback'), p('delay', 'Mix')], [p('delay', 'Feedback')]),
        m([p('delay', 'Feedback'), p('drive', 'Tone')], [p('drive', 'Tone')]), m([], [])];""")
    assert out == ["A change to delay was refused.", "A change to delay may not have been applied.",
                   "A change to delay was refused.",
                   "A change to delay was refused. A change to drive may not have been applied.", None]


def test_a_two_state_control_is_on_past_half_its_travel_whatever_its_scale(blank):
    out = rigjs(blank, """
      const info = (v) => ({automatable: true, value: v, min_domain_value: 0, max_domain_value: 1});
      const linear = R.makeControl('m', info(0.3), {control: 'toggle', scale: 'linear'});
      const toggled = R.makeControl('t', info(1), {scale: 'toggle', toggled: true});
      return [R.isOn(linear, 0.3), R.isOn(linear, 0.7), R.isOn(linear, null), R.formatValue(linear, 0.7),
              R.isOn(toggled, 1), R.isOn(toggled, 0)];""")
    assert out == [False, True, False, "0.70", True, False]


def test_changes_are_sent_one_at_a_time_and_the_newest_wins(blank):
    out = rigjs(blank, """
      const sent = [], replies = [], failures = [];
      let seq = 0;
      const post = (body) => new Promise((resolve) => { sent.push(body); replies.push(resolve); });
      const s = new R.Sender(post, {pollSeq: () => seq, onFailure: (k, r) => failures.push([k, r.reason])});
      const tick = () => new Promise((r) => setTimeout(r, 0));
      s.change('k', 0.1, (v) => v); s.change('k', 0.2, (v) => v); s.change('k', 0.3, (v) => v);
      const shownWhileSending = s.displayed('k', 0.9, 0);
      replies[0]({ok: true}); await tick();         // 0.1 confirmed; 0.3 goes next, 0.2 never
      replies[1]({ok: true}); await tick();         // 0.3 confirmed at poll 0
      const shownAfterAnOldPoll = s.displayed('k', 0.1, 0);
      seq = 1;
      const shownAfterANewPoll = s.displayed('k', 0.3, 1);
      s.change('j', 0.5, (v) => v);
      replies[2]({ok: false, reason: 'Sushi refused it'}); await tick();
      return {sent, shownWhileSending, shownAfterAnOldPoll, shownAfterANewPoll, failures,
              shownAfterFailure: s.displayed('j', 0.25, 1), busy: s.busy('j')};""")
    assert out == {
        "sent": [0.1, 0.3, 0.5], "shownWhileSending": 0.3, "shownAfterAnOldPoll": 0.3,
        "shownAfterANewPoll": 0.3, "failures": [["j", "Sushi refused it"]],
        "shownAfterFailure": 0.25, "busy": False,
    }


# -- the rack (S1) ------------------------------------------------------------------

@pytest.fixture
def rack(browser, served):
    page = Page(browser, served.url + "/#rack")
    page.page.wait_for_selector(".unit")
    yield page.page
    page.close()


def slider(page, name):
    return page.get_by_role("slider", name=name, exact=True)


# Read by `press`: a listener, put in the page once, that answers an event
# sent to a key with the key's place and what is drawn at its middle. The
# event is sent by `dispatch_event`, which finds the key and sends it in
# one step in the page, so the place read is that of a key in the page then.
PLACE_LISTENER = """() => { if (window.__pressPlace) return; window.__pressPlace = true;
  window.addEventListener('test:press-place', (ev) => { const e = ev.target; ev.stopImmediatePropagation();
    e.scrollIntoView({ block: 'nearest', inline: 'nearest' });
    const r = e.getBoundingClientRect();
    const top = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2);
    window.__pressRead = { x: r.x, y: r.y, width: r.width, height: r.height, hit: !!top && e.contains(top),
                           over: top ? top.outerHTML.slice(0, 120) : null }; }, true); }"""


def press(locator, timeout=10.0):
    """A press of the pointer where `locator` is drawn, for a key that
    Playwright's own `click` waits on (`aria-disabled`, held or disabled):
    what `click(force=True)` does, without holding on to the element it
    found. A region the page rebuilds when what it shows changes (`patch`,
    `deskLibPatch`, the set-up screen's `setupDraw`) can put a new key in
    the old one's place between Playwright finding it and pressing it, and a
    forced click on the old one, or on the new one before Chromium has laid
    it out, fails "Element is not visible" and is not tried again. Here the
    key is found, scrolled to and its place read in one step in the page
    (`PLACE_LISTENER`), and the mouse pressed at that place: a key drawn
    again in its place takes the press, as it would take a finger's. What
    is at the key's middle is checked to be the key, as hit-tested in that
    same step, so the press is known to reach it, and a test that then
    finds nothing happened knows the key it names was pressed. (Reading the
    place with `locator.evaluate` finds the key and reads it in two steps,
    and a key rebuilt often enough is never still in the page by the
    second.)"""
    page = locator.page
    page.evaluate(PLACE_LISTENER)
    page.evaluate("() => { window.__pressRead = null; }")
    locator.dispatch_event("test:press-place", timeout=timeout * 1000)
    place = page.evaluate("() => window.__pressRead")
    assert place is not None, "the key's place was not read"
    assert place["width"] > 0 and place["height"] > 0, f"the key is not drawn to be pressed: {place}"
    assert place["hit"], f"the key's middle is under something else: {place['over']}"
    page.mouse.click(place["x"] + place["width"] / 2, place["y"] + place["height"] / 2)


REDRAWN = """() => { const box = document.createElement('div'); document.body.append(box); window.pressed = 0;
  const draw = () => { const b = document.createElement('button'); b.textContent = 'Save'; b.setAttribute('aria-disabled', 'true');
    b.style.cssText = 'position: absolute; left: 40px; top: 40px; width: 120px; height: 40px';
    b.addEventListener('click', () => { window.pressed += 1; }); box.replaceChildren(b); };
  const run = () => { window.redraws = setInterval(draw, 2); };
  // Held from the pointer going down to its click, so a rebuild between
  // down and up does not send the click to the box around the key: what
  // is tested is a key replaced between being found and being pressed.
  box.addEventListener('pointerdown', () => clearInterval(window.redraws), true);
  box.addEventListener('click', run);
  draw(); run(); }"""


def test_a_press_lands_on_a_key_drawn_again_in_its_place(blank):
    """`press`: a held key rebuilt in its place every 2 ms, as a region the
    page patches can be, takes every press, each once. The rebuilds stop
    from the pointer going down to its click, as no region of the page is
    rebuilt under a press held that briefly; between the key being found
    and being pressed they go on, which is the race `press` closes (a
    forced click fails it, "Element is not visible", before the pointer
    goes down)."""
    blank.evaluate(REDRAWN)
    key = blank.locator("button", has_text="Save")
    for _ in range(20):
        press(key)
    blank.evaluate("() => clearInterval(window.redraws)")
    assert blank.evaluate("() => window.pressed") == 20

def until(predicate, timeout=5.0):
    """Wait for something the fake rig records, which the page cannot see,
    or a Playwright handler fills: each pause lets Playwright deliver what
    it holds (`ui_wait.moment`)."""
    import time

    import ui_wait

    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        ui_wait.moment(0.05)
    raise AssertionError("not within %ss" % timeout)


def unsaved_count(page, count):
    """The one sign of unsaved work since 2026-11-06: the count on Save,
    empty (and hidden) at none. The itemised list that was beside it, and
    each knob's "was", are gone; what counts as unsaved is rig.js's
    `unsavedChanges`, pinned by the pure tests above."""
    dot = page.locator(".save-dot")
    expect(dot).to_have_text(str(count) if count else "")
    expect(dot).to_have_class(re.compile(r"\bhas\b") if count else re.compile(r"^save-dot$"))


# -- a plugin added or removed from outside the page (#32: the library screen to come) --

def post(served, path, body):
    """A request the way a library screen would make it, from outside the page."""
    import json
    import urllib.request

    request = urllib.request.Request(served.url + path, data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(request, timeout=10) as response:
        return json.loads(response.read())


@pytest.fixture
def edits_served():
    from ui_fake import fixture_library

    with Served(library=fixture_library) as served:
        yield served


# -- a child of the rig that exited (the rig, 2026-11-02) ---------------------------------
#
# After `kill` of a child (the tuner the rig then ran), /health, `status` and the agent's terminal all said
# so, and a text search of either screen found nothing: the page drew
# `agent.last_error` and not `agent.supervisor.crashed`.

def recorder_crash(started_at="2026-11-02T20:30:00+00:00", pgid=8301):
    """The supervisor's own record of a child killed on the rig: the
    recorder, since the tuner it was is no longer started (#262)."""
    from sushi_rig.supervisor import exit_record

    return exit_record("recorder", 8302, -15, at="2026-11-02T21:08:22+00:00", phase="running",
                       config_name="electric-chorus-2", log=Path("/run/user/1000/sushi-rig/logs/recorder.log"),
                       pgid=pgid, started_at=started_at)


RUNNING = {"running": True, "pgid": 8301, "started_at": "2026-11-02T20:30:00+00:00"}


def test_a_crashed_child_is_named_with_what_it_means_and_what_to_do(blank):
    up, earlier = rigjs(blank, "return [R.crashProblem(arg.c, arg.rig), R.crashProblem(arg.c, {...arg.rig, started_at: 'x'})];",
                        {"c": recorder_crash(), "rig": RUNNING})
    assert up["title"] == "The recorder exited"
    assert up["reason"] == ("The recorder was killed by SIGTERM in electric-chorus-2; sound is unaffected, but Record "
                            "cannot start a take, and a take it was recording is cut off. Restart the rig to bring it "
                            "back: nothing restarts it on its own. Its log is /run/user/1000/sushi-rig/logs/recorder.log.")
    assert up["at"] == "2026-11-02T21:08:22+00:00" and "kind" not in up
    assert earlier["kind"] == "page" and earlier["title"] == "The recorder exited in an earlier run"
    assert "Restart" not in earlier["reason"] and "no longer the one up" in earlier["reason"]


def test_what_a_child_is_comes_from_the_agent_not_a_copy_in_the_page(blank):
    """The labels are the supervisor's (`CHILD_ROLES`), carried in each crash
    record; a name the page has never heard of is said as the agent says it."""
    record = {**recorder_crash(), "name": "newchild", "label": "the new child", "means": "it means this"}
    got = rigjs(blank, "return R.crashProblem(arg.c, arg.rig);", {"c": record, "rig": RUNNING})
    assert got["title"] == "The new child exited" and "; it means this." in got["reason"]
    source = (UI_DIR / "rig.js").read_text()
    assert "sound is unaffected" not in source and "the tuner (fmit)" not in source.lower()


def test_crashes_and_the_supervisors_problems_come_before_the_last_error_and_earlier_runs_last(blank):
    health = {"ok": True, "body": {"rig": RUNNING, "agent": {
        "last_error": {"message": "record failed", "command": ["POST", "/record/start"], "at": "t"},
        "supervisor": {"crashed": [recorder_crash(pgid=7001), recorder_crash()], "problems": [
            {"kind": "holder_lost", "at": "t2", "message": "the group holder of x (pid 9) exited"}]}}}}
    got = rigjs(blank, "return R.agentProblems(arg);", health)
    assert [g["title"] for g in got] == ["The recorder exited", "The rig's supervisor",
                                         "Last error (POST /record/start)", "The recorder exited in an earlier run"]
    assert got[1]["reason"] == "the group holder of x (pid 9) exited"


# -- what the page fetches, and when ----------------------------------------------------

def gxts9_info():
    from ui_fake import FIXTURES, info_of, probe_ports

    return info_of(probe_ports(FIXTURES / "probe_gxts9.json"))


TOGGLE_PROFILE = """schema_version: 1
plugin: {uri: 'http://drobilla.net/plugins/mda/Delay', name: MDA Delay}
parameters:
  - name: FX Mix
    visibility: {value: primary, provenance: draft}
    scale: {value: linear, provenance: draft}
    control: {value: toggle, provenance: draft}
"""


# -- the page's fake clock, moved on with its requests let come back -------------------
#
# Playwright's fake clock (`clock.install`) fakes the page's timers and
# `performance.now`, and the page times each GET by them (`R.requestTimeout`:
# a timer that aborts it; /health said slow from `R.HEALTH_SLOW_MS`). A jump
# of the clock past that, with a request of the page's in flight in real
# time, aborts it or calls it slow: the agent or the recorder read as not
# answering (#340's CI run), though nothing was slow. So a jump goes a second
# at a time, and before each second every fetch the page has in flight comes
# back: a request is never in flight across more than a second or two of the
# page's time, whatever the runner's load. `count_fetches` is added wherever
# the clock is installed, before the page loads.

# What the page has in flight that a jump could abort: each fetch given a
# signal, which the page aborts by a timer of its own (a GET's limit,
# `R.requestTimeout`; Mute all's press; the visualiser's tap, POST
# /visualiser/tap), from the moment it is asked until its body has come or it
# failed. A fetch with no signal (most writes, which may be held as long as a
# test likes) no jump can cut off, so it is not counted. EventSource is not a
# fetch, so the push stream (#139), which never ends, is not counted.
COUNT_FETCHES = """(() => {
  if (window.__fetching) return;
  const fetching = window.__fetching = new Map();
  const fetch = window.fetch.bind(window);
  let seq = 0;
  window.fetch = (input, init) => {
    if (!(init && init.signal)) return fetch(input, init);
    const id = ++seq;
    fetching.set(id, String((input && input.url) || input));
    const done = () => { fetching.delete(id); };
    return fetch(input, init).then((response) => {
      response.clone().arrayBuffer().then(done, done);
      return response;
    }, (error) => { done(); throw error; });
  };
})()"""


def pause_ahead(page, ms):
    """Pause the page's fake clock `ms` past its time as read now: what
    `clock.pause_at` does, which takes seconds and moves the clock on to the
    pause, firing what falls due. The time is read in one call and the pause
    asked in the next; under load the page's clock can run on past the
    target between the two, and `pause_at` refuses a time already past
    ("Cannot fast-forward to the past"). Then it is read and asked again,
    so the pause is never more than `ms` on from a moment the page saw."""
    for _ in range(50):
        now = page.evaluate("() => Date.now()")
        try:
            page.clock.pause_at((now + ms) / 1000)
            return
        except PlaywrightError as exc:
            if "fast-forward to the past" not in str(exc):
                raise
    raise AssertionError(f"the page's clock ran past {ms} ms ahead 50 times over")


def count_fetches(target):
    """Count what `target` (a page, or a context its pages open in) has in
    flight, from its next load: see `COUNT_FETCHES`."""
    target.add_init_script(COUNT_FETCHES)


def fetches_settled(page, held=(), timeout=10.0):
    """Wait, in real time, for every fetch the page has in flight that a
    jump could abort (`COUNT_FETCHES`) to come back, but those whose path is
    one in `held`, which the test holds itself (a `route` it never answers). The page's clock does not move meanwhile."""
    deadline = time.monotonic() + timeout
    while True:
        flying = page.evaluate("() => window.__fetching ? [...window.__fetching.values()] : null")
        assert flying is not None, "the page counts no fetches: count_fetches(it) before it loads"
        left = [url for url in flying if urlsplit(urljoin(page.url, url)).path not in held]
        if not left:
            return
        assert time.monotonic() < deadline, f"still in flight: {left}"
        page.wait_for_timeout(20)


def run_clock(page, ms, held=(), step=1000):
    """Run the page's fake clock on by `ms`, firing its timers as it goes,
    at most `step` at a time, with the page's fetches let come back before
    each step and after the last (`fetches_settled`; `held` as there)."""
    left = ms
    while left > 0:
        fetches_settled(page, held)
        page.clock.run_for(min(step, left))
        left -= step
    fetches_settled(page, held)


def fast_forward(page, ms, held=()):
    """Jump the page's fake clock on by `ms` as `clock.fast_forward` does
    (the timers due fire once, at the end), with nothing in flight across
    the jump (`fetches_settled`, before it and after)."""
    fetches_settled(page, held)
    page.clock.fast_forward(ms)
    fetches_settled(page, held)


def advance(page, seconds):
    """Run the page's clock on, a second at a time, letting each poll's
    requests come back in real time between (`run_clock`)."""
    run_clock(page, seconds * 1000)


# --------------------------------------------------------------------------- #
# v0.1 (#111): a down rig is quiet, load from pw-top, start, stop and switch
# --------------------------------------------------------------------------- #

LOAD = {
    "nodes": [
        {"name": "NAM", "child": "amp", "running": True, "load": 0.23, "busy_ms": 4.9, "xruns": 2, "driver": "alsa_in"},
        {"name": "sushi", "child": "sushi", "running": True, "load": 0.03, "busy_ms": 0.675, "xruns": 0, "driver": "alsa_in"},
    ],
    "missing": [], "budget": {"quantum": 256, "rate": 48000, "block_ms": 5.333, "driver": "alsa_in"},
    "drivers": ["alsa_in"], "total_load": 0.26, "warn_at": 0.7,
}


def test_load_and_xruns_are_read_as_top_reads_them_and_unknowns_are_said(blank):
    tiles = rigjs(blank, """
      const ok = (body) => ({ok: true, body});
      const load = arg;
      const show = (t) => t.map((x) => [x.k, x.v, x.s, x.tone]);
      return {
        down: show(R.loadTiles(null, false, null)),
        waiting: show(R.loadTiles(null, true, null)),
        failed: R.loadTiles({ok: false, reason: 'pw-top is not installed'}, true, null).map((x) => [x.v, x.s, x.tone, x.title]),
        fine: show(R.loadTiles(ok(load), true, null)),
        title: R.loadTiles(ok(load), true, null)[0].title,
        // Three seen since the page began, the last sample adding them: climbing.
        rising: show(R.loadTiles(ok(load), true, {seen: {last: {}, count: 3}, added: 3})),
        steady: show(R.loadTiles(ok(load), true, {seen: {last: {}, count: 3}, added: 0})),
        near: show(R.loadTiles(ok({...load, total_load: 0.71}), true, null))[0],
        over: show(R.loadTiles(ok({...load, total_load: 1.2}), true, null))[0],
        unmeasured: R.loadTiles(ok({...load, total_load: null, nodes: [{...load.nodes[1], load: null}]}), true, null)[0],
        split: R.loadTiles(ok({...load, drivers: ['alsa_in', 'Dummy-Driver'], missing: ['fmit']}), true, null)[0],
      };""", LOAD)
    assert tiles["down"] == [["LOAD", "—", "rig down", ""], ["XRUNS", "—", "rig down", ""]]
    assert tiles["waiting"] == [["LOAD", "—", "reading", ""], ["XRUNS", "—", "reading", ""]]
    assert tiles["failed"][0][:3] == ["—", "unreadable", "failed"]
    assert tiles["failed"][0][3] == "pw-top could not be read: pw-top is not installed"
    assert tiles["fine"] == [["LOAD", "26%", "of 5.3 ms", ""], ["XRUNS", "0", "since opened", ""]]
    assert tiles["title"] == "NAM 23%, sushi 3% · quantum 256 @ 48000 Hz · clocked by alsa_in"
    assert tiles["rising"][1] == ["XRUNS", "3", "rising", "warn"]
    assert tiles["steady"][1] == ["XRUNS", "3", "since opened", ""]
    assert tiles["near"] == ["LOAD", "71%", "of 5.3 ms", "warn"]
    assert tiles["over"] == ["LOAD", "120%", "over budget", "over"]
    assert (tiles["unmeasured"]["v"], tiles["unmeasured"]["s"]) == ("—", "not measured"), "never 0 % unmeasured"
    assert "no timing for sushi" in tiles["unmeasured"]["title"]
    assert tiles["split"]["tone"] == "warn"
    assert "split across 2 clocks (alsa_in, Dummy-Driver)" in tiles["split"]["title"]
    assert "pw-top does not list fmit" in tiles["split"]["title"]


def test_xruns_are_counted_per_node_so_one_missing_then_back_adds_nothing(blank):
    """One sum over every node, reset when it fell, read a node missing from
    one sample and back in the next as its whole lifetime count, new and
    rising (found by review)."""
    steps = rigjs(blank, """
      const sample = (...pairs) => ({nodes: pairs.map(([name, xruns]) => ({name, xruns}))});
      const out = [];
      let seen = null;
      for (const body of [
        sample(['NAM', 2], ['sushi', 0]),      // the page's first look: a baseline, nothing new
        sample(['sushi', 0]),                  // NAM missing from this sample
        sample(['NAM', 2], ['sushi', 0]),      // ...and back, as it was: still nothing new
        sample(['NAM', 4], ['sushi', 1]),      // three more: rising
        sample(['NAM', 4], ['sushi', 1]),      // steady
        sample(['NAM', 1], ['sushi', 1]),      // NAM appeared afresh, with one already: one more
      ]) {
        const step = R.xrunsStep(seen, body);
        seen = step.seen;
        out.push([step.seen.count, step.added]);
      }
      return out;""")
    assert steps == [[0, 0], [0, 0], [0, 0], [3, 3], [3, 0], [4, 1]]


def test_a_start_is_a_rig_of_channels_and_a_switch_names_its_rig(blank):
    calls = rigjs(blank, """return [R.lifecycleCall('start', 'electric-delay'), R.lifecycleCall('stop', 'x'),
                                    R.lifecycleCall('switch', 'accustomed')];""")
    assert calls == [
        {"path": "/rig/up", "json": {"config_name": "electric-delay", "rig": True}},
        {"path": "/rig/down", "json": {}},
        {"path": "/rig/switch", "json": {"config_name": "accustomed"}},
    ]


def test_the_picker_offers_what_the_rig_can_take_and_nothing_while_busy(blank):
    views = rigjs(blank, """
      const health = (rig, agent = {}) => ({ok: true, body: {rig, agent}});
      const rigs = {ok: true, body: {rigs: ['accustomed', 'electric-delay', 'electric_board']}};
      const up = {running: true, config_name: 'electric_board'};
      const acts = (v) => v.actions.map((a) => [a.op, a.label, a.disabled]);
      return {
        down: acts(R.rigPicker(health({running: false}), rigs, 'accustomed', null)),
        none: acts(R.rigPicker(health({running: false}), rigs, null, null)),
        gone: acts(R.rigPicker(health({running: false}), rigs, 'deleted-since', null)),
        same: acts(R.rigPicker(health(up), rigs, 'electric_board', null)),
        other: acts(R.rigPicker(health(up), rigs, 'electric-delay', null)),
        mine: R.rigPicker(health(up), rigs, 'electric-delay', {op: 'switch', name: 'electric-delay'}),
        theirs: R.rigPicker(health(up, {busy: 'restart'}), rigs, 'electric-delay', null),
        rows: R.rigPicker(health(up), rigs, 'electric-delay', null).rows,
        unlisted: R.rigPicker(health(up), {ok: false, reason: '500 boom'}, null, null).problem,
        noAgent: R.rigPicker({ok: false, reason: 'x'}, rigs, null, null),
      };""")
    assert views["down"] == [["start", "Start accustomed", False]]
    assert views["none"] == [["start", "Choose a rig to start", True]]
    assert views["gone"] == [["start", "Choose a rig to start", True]], "only a rig config/rigs/ still holds"
    assert views["same"] == [["stop", "Stop electric_board", False]]
    assert views["other"] == [["switch", "Switch to electric-delay", False], ["stop", "Stop electric_board", False]]
    assert views["mine"]["busy"] == "Switching to electric-delay…"
    assert all(a["disabled"] for a in views["mine"]["actions"])
    assert views["theirs"]["busy"] == "restart is running", "another client's command holds this one too"
    assert all(a["disabled"] for a in views["theirs"]["actions"])
    assert views["rows"] == [
        {"name": "accustomed", "up": False, "chosen": False},
        {"name": "electric-delay", "up": False, "chosen": True},
        {"name": "electric_board", "up": True, "chosen": False},
    ]
    assert views["unlisted"] == "config/rigs/ could not be listed: 500 boom"
    assert views["noAgent"]["actions"] == [] and "not answering" in views["noAgent"]["problem"]


def test_what_a_lifecycle_answer_says_how_and_why_a_switch_was_made(blank):
    said = rigjs(blank, """
      const ok = (body) => ({ok: true, status: 200, body});
      const no = (status, body) => ({ok: false, status, body, reason: body.reason, code: body.code});
      return [
        R.lifecycleOutcome('switch', 'electric-delay', ok({how: 'live', seconds: 0.412})),
        R.lifecycleOutcome('switch', 'accustomed', ok({how: 'restart', seconds: 6.2,
          why: [{code: 'amp', detail: 'the amp runs in Carla'}, {code: 'tracks', detail: 'master differs'}]})),
        R.lifecycleOutcome('switch', 'accustomed', no(409, {how: 'restart', why: [{code: 'amp', detail: 'x'}],
          reason: 'up failed; electric_board was brought back'})),
        R.lifecycleOutcome('switch', 'accustomed', no(409, {code: 'busy', reason: "busy: 'up' is still running"})),
        R.lifecycleOutcome('start', 'electric_board', ok({warnings: ['a patchbay link was not made']})),
        R.lifecycleOutcome('start', 'electric_board', no(409, {reason: 'error: a rig is already running'})),
        R.lifecycleOutcome('stop', 'electric_board', ok({})),
        R.lifecycleOutcome('switch', 'grouped', ok({how: 'live', seconds: 0.03,
          notes: ["the keep buffer's group stems have a cut at the move"]})),
      ];""")
    assert said[0] == {"ok": True, "title": "Switched to electric-delay",
                       "text": "Switched to electric-delay live in 0.4 s: Sushi was not restarted."}
    assert said[1]["text"] == ("Switched to accustomed by restart in 6.2 s, because amp: the amp runs in Carla; "
                               "tracks: master differs.")
    assert said[2] == {"ok": False, "title": "Not switched to accustomed (by restart)",
                       "reason": "up failed; electric_board was brought back. It restarted because amp: x"}
    assert said[3] == {"ok": False, "title": "Not switched to accustomed", "reason": "busy: 'up' is still running"}
    assert said[4]["text"] == "Started electric_board. Warnings: a patchbay link was not made"
    assert said[5] == {"ok": False, "title": "Not started: electric_board", "reason": "error: a rig is already running"}
    assert said[6]["text"] == "Stopped electric_board."
    assert said[7]["text"] == ("Switched to grouped live in 0.0 s: Sushi was not restarted. "
                               "Note: the keep buffer's group stems have a cut at the move.")
    # The title is what the notice shows; the text is only its hover.
    assert said[7]["title"] == "Switched to grouped · Note: the keep buffer's group stems have a cut at the move"
    assert said[0]["title"] == "Switched to electric-delay"


class Watched(Page):
    """A page, every request it made by path, and every console error: what
    #111 counted (110 errors while the rig was down)."""

    def __init__(self, browser, served, url, **size):
        self.asked = []
        self.console = []
        self.page = browser.new_page(viewport={"width": size.get("width", 1280), "height": size.get("height", 900)})
        self.errors = []
        self.page.on("pageerror", lambda error: self.errors.append(str(error)))
        self.page.on("console", lambda m: self.console.append(m.text) if m.type == "error" else None)
        self.page.on("request", lambda r: self.asked.append(r.url[len(served.url):]))
        self.page.goto(served.url + url)


def rack_page(browser, served):
    page = Watched(browser, served, "/#rack")
    page.page.wait_for_selector(".rigs .rig")
    return page


# --------------------------------------------------------------------------- #
# The amp: what was last sent to Carla, faders, and the model picker
# --------------------------------------------------------------------------- #
#
# Against `Served(amp=True)`: the agent's real amp routes over `UiAmp` in
# ui_fake.py (a FakeCarla, invented models, a stand-in for the Carla-only
# restart). Nothing here is Carla, or the restart's silence.

def amp_answer(**over):
    body = {
        "ok": True, "known": "sent", "known_note": "what this agent last sent Carla, not what Carla holds",
        "model": {"stored": "amp/models/Clean Room.nam", "name": "Clean Room", "path": "/x/Clean Room.nam",
                  "description": "Clean Room  (/x)\n  rate      48000 Hz  (matches the rig)", "problem": None,
                  "warning": None},
        "parameters": [
            {"name": "Input Lvl", "value": 0.0, "min": -20.0, "max": 20.0, "unit": "dB", "panel": True, "source": "replayed"},
            {"name": "Output Lvl", "value": -3.0, "min": -20.0, "max": 20.0, "unit": "dB", "panel": True, "source": "sent"},
            {"name": "Quality", "value": None, "min": 0.0, "max": 1.0, "unit": None, "panel": False, "source": None},
        ],
        "carla": {"pid": 4244, "alive": True}, "held": True, "override": None,
    }
    body.update(over)
    return {"ok": True, "status": 200, "body": body}


MODELS = {"ok": True, "status": 200, "body": {"rate": 48000, "models": [
    {"model": "Clean Room.nam", "name": "Clean Room", "usable": True, "playing": True, "why": None},
    {"model": "Edge.nam", "name": "Edge", "usable": True, "playing": False, "why": None},
    {"model": "Slow Tape.nam", "name": "Slow Tape", "usable": False, "playing": False,
     "why": "Slow Tape was trained at 44100 Hz"},
]}}


def test_the_amp_card_has_faders_for_the_panels_parameters_and_quality_shown_beside(blank):
    card = rigjs(blank, "return R.ampCard(arg.amp, arg.models);", {"amp": amp_answer(), "models": MODELS})
    assert card["state"] == "up" and card["known"] == "sent"
    assert [f["name"] for f in card["faders"]] == ["Input Lvl", "Output Lvl"]
    assert card["faders"][0] == {"name": "Input Lvl", "label": "Input Lvl", "min": -20.0, "max": 20.0, "unit": "dB",
                                 "step": 0.1, "disabled": False}
    assert card["shown"] == [{"name": "Quality", "text": "not sent",
                              "note": "not on a fader: it trades CPU for accuracy (a lite or a full path), not tone"}]
    assert card["model"]["name"] == "Clean Room" and "48000 Hz" in card["model"]["description"]
    options = card["picker"]["options"]
    assert [(o["model"], o["usable"], o["label"]) for o in options] == [
        ("Clean Room.nam", False, "Clean Room (playing)"), ("Edge.nam", True, "Edge"),
        ("Slow Tape.nam", False, "Slow Tape (cannot be played here)")]
    assert card["picker"]["canChange"] and card["picker"]["why"] is None
    assert "sound cuts out for a moment" in card["picker"]["warning"]


@pytest.mark.parametrize("over, options, why", [
    # A run an older sushi-rig started with the retired panel, whose
    # listener still writes to Carla: nothing is offered until a restart.
    ({"known": "panel"}, {}, "started with the retired panel, which still writes to the amp: restart the rig"),
    ({"carla": {"pid": 4244, "alive": False}}, {}, "Carla is not running"),
    ({"held": False}, {}, "did not start the running rig"),
    ({}, {"pending": "Edge.nam"}, "Loading Edge"),
])
def test_the_model_picker_says_why_it_cannot_be_used_when_it_cannot(blank, over, options, why):
    card = rigjs(blank, "return R.ampCard(arg.amp, arg.models, arg.options);",
                 {"amp": amp_answer(**over), "models": MODELS, "options": options})
    assert not card["picker"]["canChange"] and why in card["picker"]["why"]
    writable = "known" not in over and "carla" not in over
    assert all(f["disabled"] is not writable for f in card["faders"])


def test_an_amp_card_is_hidden_with_no_rig_and_says_why_with_no_amp(blank):
    states = rigjs(blank, """return [
        R.ampCard(null, null), R.ampCard({ok: false, code: 'no_rig', reason: 'x'}, null),
        R.ampCard({ok: false, code: 'busy', reason: 'x'}, null),
        R.ampCard({ok: false, code: 'no_amp', reason: 'the running rig has no amp: it was started with --no-amp'}, null),
        R.ampCard({ok: false, status: 0, reason: 'the agent did not answer'}, null)];""")
    assert [s["state"] for s in states] == ["hidden", "hidden", "hidden", "none", "failed"]
    assert states[3]["why"].endswith("--no-amp") and states[4]["why"] == "the agent did not answer"


def test_amp_values_are_in_their_own_units_and_one_never_sent_says_so(blank):
    shown = rigjs(blank, """const db = {unit: 'dB', min: -20, max: 20}, q = {unit: null, min: 0, max: 1};
        return [R.ampText(db, -3), R.ampText(db, 0), R.ampText(db, -0.04), R.ampText(q, 1), R.ampText(db, null),
                R.modelName('amp/models/Edge.nam'), R.modelName('/m/x.nam'), R.modelName(null)];""")
    assert shown == ["−3.0 dB", "0.0 dB", "0.0 dB", "1.00", "not sent", "Edge", "x", "none"]


def test_a_model_is_titled_by_its_file_and_what_it_calls_itself_is_its_description(blank):
    """On the rig the stage said "Neve 2" and the rack "Rupert Tape 1 Silk RED
    Tape rupert Tape 1" of one model. The file's name is the title everywhere."""
    amp = amp_answer(model={**amp_answer()["body"]["model"], "name": "Clean Room", "declared": "Twin Reverb Clean"})
    models = {**MODELS, "body": {**MODELS["body"], "models": [
        {**MODELS["body"]["models"][0], "name": "Clean Room", "declared": "Twin Reverb Clean"},
        {**MODELS["body"]["models"][1], "declared": None}]}}
    card = rigjs(blank, "return R.ampCard(arg.amp, arg.models);", {"amp": amp, "models": models})
    assert card["model"]["name"] == "Clean Room"
    assert card["model"]["declared"] == "Twin Reverb Clean"
    assert [(o["label"], o["declared"]) for o in card["picker"]["options"]] == [
        ("Clean Room (playing)", "Twin Reverb Clean"), ("Edge", None)]


def test_unsaved_amp_changes_are_what_was_sent_against_what_the_first_replaced(blank, served):
    log = [entry("amp", {"name": "Output Lvl", "value": -1.0}, -3.0),
           entry("amp", {"name": "Output Lvl", "value": 2.0}, -1.0),
           entry("amp", {"name": "Input Lvl", "value": 1.0}, 0.0),
           entry("undo", {"of": "amp", "name": "Input Lvl", "value": 0.0}, 1.0, undoes=2),
           entry("amp_model", {"model": "amp/models/Edge.nam"}, "amp/models/Clean Room.nam")]
    amp = amp_answer(model={"stored": "amp/models/Edge.nam", "name": "Edge"})["body"]
    amp["parameters"][1]["value"] = 2.0
    got = rigjs(blank, "return R.unsavedChanges({log: arg.log, first: 0}, arg.live, null, arg.amp).items;",
                {"log": log, "live": served.rig.snapshot(0), "amp": amp})
    assert [(i["kind"], i.get("name"), i["from"], i["to"]) for i in got] == [
        ("amp", "Output Lvl", -3.0, 2.0), ("amp_model", None, "amp/models/Clean Room.nam", "amp/models/Edge.nam")]
    without = rigjs(blank, "return R.unsavedChanges({log: arg.log, first: 0}, arg.live, null).items;",
                    {"log": log, "live": served.rig.snapshot(0)})
    assert without == [], "no amp read: not said either way"


@pytest.fixture
def amp_served():
    with Served(amp=True) as served:
        yield served


def amp_rack(browser, served):
    page = Page(browser, served.url + "/#rack")
    page.page.wait_for_selector(".amp-card .fader")
    return page


# -- #246: the amp's warnings, its wiring, and Amp on ----------------------------

AMP_EXITED = ("amp exited during startup (status 1) — see /run/logs/amp.log; the rig is playable but "
              "there is NO AMP in the signal path, so the guitar is running dry")


def test_up_s_warnings_are_said_in_a_word_or_two_with_every_line_in_the_title(blank):
    """The owner's rule: one or two words on the page, the rest on hover. The
    amp's first, since its absence is a sound."""
    got = rigjs(blank, """return [
        R.warningsTag([]), R.warningsTag(null),
        R.warningsTag(['x', arg.exited]),
        R.warningsTag(['THE AMP IS NOT WIRED: rig-amp.qpwgraph has no link into NAM:Input, because ...']),
        R.warningsTag(['2 link(s) in rig.qpwgraph were not made: a -> NAM:Input, NAM:Output -> sushi:audio_input_0']),
        R.warningsTag(['a link not made']), R.warningsTag(['a', 'b']),
        R.wiringTag({wired: false, problems: ['not linked: NAM:Output -> sushi:audio_input_0']}),
        R.wiringTag({wired: null, problems: ['pw-dump is not installed']}), R.wiringTag(null)];""",
                {"exited": AMP_EXITED})
    assert got[:2] == [None, None]
    assert got[2] == {"text": "No amp", "title": f"x\n{AMP_EXITED}"}
    assert got[3]["text"] == got[4]["text"] == "Amp not wired"
    assert [got[5]["text"], got[6]["text"]] == ["1 warning", "2 warnings"]
    assert got[7] == {"text": "Amp not wired",
                      "title": "The amp is not wired: not linked: NAM:Output -> sushi:audio_input_0"}
    assert got[8] is None and got[9] is None, "not looked at is not unwired"


def test_only_the_amps_warnings_and_links_not_made_are_boxes_for_the_run(blank):
    """#246's review and #245: every warning a box for the whole run was more
    to scroll past. The amp's and a link not made (a channel or the amp
    silent) stay; the rest are on the notice that said them, and in
    /health's `agent.warnings`."""
    health = lambda warnings: {"ok": True, "body": {"agent": {"warnings": warnings}, "rig": {"running": True}}}
    got = rigjs(blank, """return arg.map((h) => R.agentProblems(h).map((p) => [p.title, p.reason]));""", [
        health(["no machine file at box.yaml, so the amp is wired to whatever feeds Sushi's first input"]),
        health(["no machine file at box.yaml", "2 link(s) in rig.qpwgraph were not made: a -> sushi:audio_input_2"]),
        health(["no machine file at box.yaml", AMP_EXITED]),
    ])
    assert got[0] == []
    assert got[1] == [["Links not made", "2 link(s) in rig.qpwgraph were not made: a -> sushi:audio_input_2"]]
    assert got[2] == [["No amp", AMP_EXITED]]
    notice = rigjs(blank, """return R.lifecycleOutcome('restart', 'lead', {ok: true, body: {warnings: ['no machine file at box.yaml']}});""")
    assert notice["title"] == "Restarted lead · 1 warning", "still said where it was said"


def test_a_switch_by_restart_that_warned_says_so_on_its_notice(blank):
    said = rigjs(blank, """return [
        R.lifecycleOutcome('switch', 'lead', {ok: true, body: {how: 'restart', why: [{code: 'amp', detail: 'd'}],
                                                              warnings: [arg]}}),
        R.lifecycleOutcome('switch', 'lead', {ok: true, body: {how: 'restart', why: [], warnings: []}}),
        R.lifecycleOutcome('restart', 'lead', {ok: true, body: {warnings: [arg]}})];""", AMP_EXITED)
    assert said[0]["title"] == "Switched to lead · No amp" and said[0]["text"].endswith(AMP_EXITED)
    assert said[1]["title"] == "Switched to lead"
    assert said[2]["title"] == "Restarted lead · No amp"


def test_an_amp_card_with_no_amp_offers_amp_on_only_for_a_rig_whose_file_has_one(blank):
    cards = rigjs(blank, """const no = (body) => ({ok: false, code: 'no_amp', reason: 'it was started with --no-amp', body});
        return [R.ampCard(no({amp_on: true, rig: 'board'}), null), R.ampCard(no({amp_on: false}), null)];""")
    assert cards[0]["ampOn"] == {"rig": "board", "why": None}
    assert cards[1]["ampOn"] is None
    call = rigjs(blank, "return R.lifecycleCall('restart', 'board', {amp: true});")
    assert call == {"path": "/rig/restart", "json": {"amp": True}}


def test_an_amp_card_for_a_rig_whose_file_has_no_amp_offers_add_amp(blank):
    """#246's cause 1: no `amp:` in the file (`add_amp`) is offered Add amp,
    with the models GET /amp/models lists, over Amp on (a restart from that
    file would bring none). Its Undo is held in Play, as Amp on's is."""
    out = rigjs(blank, """const no = (body) => ({ok: false, code: 'no_amp', reason: 'its config has no _amp', body});
        const models = {ok: true, body: {models: [{model: 'Room.nam', usable: true, declared: 'A room'},
                                                  {model: 'Slow.nam', usable: false, why: 'trained at 44100 Hz'}]}};
        return [R.ampCard(no({add_amp: true, amp_on: false, rig: 'board'}), models),
                R.ampCard(no({add_amp: true, amp_on: true, rig: 'board'}), models),
                R.ampCard(no({add_amp: true, rig: 'board'}), {ok: true, body: {models: [models.body.models[1]]}}),
                R.ampCard(no({add_amp: true, rig: 'board'}), null),
                R.ampCard(no({add_amp: false, amp_on: false, rig: 'board'}), models),
                R.addAmpCall('board', 'Room.nam'), R.addAmpCall('board', 'Room.nam', {discard: true}),
                R.addAmpOutcome('board', 'Room.nam', {ok: true, body: {file: 'config/rigs/board.yaml', warnings: []}}),
                R.addAmpOutcome('board', 'Room.nam', {ok: true, body: {file: 'f', warnings: [arg]}}),
                R.addAmpOutcome('board', 'Room.nam', {ok: false, code: 'unsaved', reason: 'board is running with 1 change', body: {}}),
                R.undoButton({ok: true, body: {next: {kind: 'file', act: 'add_amp', label: 'add amp Room', can: true}}},
                             {locked: true})];""", AMP_EXITED)
    assert out[0]["addAmp"] == {"rig": "board", "why": None, "options": [
        {"model": "Room.nam", "usable": True, "why": None, "declared": "A room", "label": "Room"},
        {"model": "Slow.nam", "usable": False, "why": "trained at 44100 Hz", "declared": None,
         "label": "Slow (cannot be played here)"}]}
    assert out[0]["ampOn"] is None
    assert out[1]["addAmp"]["rig"] == "board" and out[1]["ampOn"] is None, "Add amp, not Amp on"
    assert out[2]["addAmp"]["why"] == "amp/models has no model that can be played here."
    assert out[3]["addAmp"]["why"] == "Reading amp/models…"
    assert out[4]["addAmp"] is None
    assert out[5] == {"path": "/amp/add", "json": {"model": "Room.nam", "rig": "board"}}
    assert out[6]["json"] == {"model": "Room.nam", "rig": "board", "discard": True}
    assert out[7] == {"ok": True, "title": "Amp: Room",
                      "text": "Room added to config/rigs/board.yaml; board restarted with it. Not committed."}
    assert out[8]["title"] == "Amp: Room · No amp" and out[8]["text"].endswith(AMP_EXITED)
    assert out[9] == {"ok": False, "title": "Amp not added: Room", "reason": "board is running with 1 change",
                      "offer": {"label": "Add anyway", "discard": True}}
    assert out[10]["disabled"] is True, "its Undo restarts the rig: held while locked"


def test_a_model_change_in_flight_is_said_as_the_amp_restarting(blank):
    status = rigjs(blank, """return R.rigStatus({ok: true, body: {rig: {running: true, config_name: 'board'},
        agent: {busy: 'amp_model'}}}, null);""")
    assert status["tone"] == "busy" and status["detail"].startswith("The amp is restarting on another model")


# -- saving from the rack (S4) ----------------------------------------------------

@pytest.fixture
def save_served():
    with Served(save=True) as served:
        yield served


def save_rack(browser, served):
    page = Page(browser, served.url + "/#rack")
    page.page.wait_for_selector(".unit")
    return page


def rig_file(served, name="electric_board"):
    import yaml

    return yaml.safe_load((served.save.root / "config" / "rigs" / f"{name}.yaml").read_text())


def drive_of(doc):
    return doc["channels"][0]["chain"][0].get("parameters", {}).get("Drive")


def turn_drive_down(page, steps=10):
    drive = slider(page, "overdrive Drive")
    drive.focus()
    for _ in range(steps):
        page.keyboard.press("ArrowDown")
    return drive


# --------------------------------------------------------------------------- #
# Recording (S7, S8): the record bar on the stage, the takes in the rack
# --------------------------------------------------------------------------- #

def health_up(busy=None):
    return {"ok": True, "body": {"rig": {"running": True, "config_name": "electric_board"}, "agent": {"busy": busy}}}


STEMS = [{"file": "board.wav"}, {"file": "board-dry.wav"}, {"file": "master.wav"}]


def test_seconds_are_said_as_a_clock(blank):
    assert rigjs(blank, "return [0, 7.9, 107, 3723, -1, null].map(R.clockText);") == \
        ["0:00", "0:07", "1:47", "1:02:03", None, None]
    # What the recorder said, plus how long ago by this page's clock.
    assert rigjs(blank, "return R.elapsedNow({elapsed: 10, at: 1000}, 3500);") == 12.5


def test_the_record_bar_follows_what_the_recorder_says(blank):
    views = rigjs(blank, """
      const up = arg.up, recording = {ok: true, body: {state: "recording", name: "riff", elapsed: 3, stems: arg.stems,
        said: "recording riff"}};
      const idle = {ok: true, body: {state: "idle", stems: arg.stems, names: ["riff"],
        default_name: "electric_board-2026-11-12-take-03"}};
      const unnamed = {ok: true, body: {state: "idle", stems: arg.stems, names: []}};
      return [
        R.recordBar({ok: false, reason: "x"}, null, "", null),
        R.recordBar({ok: true, body: {rig: {running: false}, agent: {}}}, null, "", null),
        R.recordBar(arg.busy, idle, "", null),
        R.recordBar(up, {ok: true, body: {state: "unavailable", reason: "no take can be planned for this run (test)"}}, "", null),
        R.recordBar(up, idle, "", null),
        R.recordBar(up, idle, "Riff Idea", null),
        R.recordBar(up, idle, "riff", null),
        R.recordBar(up, recording, "", null),
        R.recordBar(up, recording, "", "stop"),
        R.recordBar(up, idle, "", "start"),
        R.recordBar(up, unnamed, "", null),
        R.recordBar(up, idle, "riff-idea", null),
      ];
    """, {"up": health_up(), "busy": health_up("restart"), "stems": STEMS})
    off = [v for v in views[:4]]
    assert [v["reason"] for v in off] == [
        "The agent is not answering.", "No rig is running to record.", "restart is running: recording waits for it.",
        "no take can be planned for this run (test)"]
    assert all(v["record"]["disabled"] and v["stop"]["disabled"] for v in off), "nothing to press"
    idle = views[4]
    assert (idle["state"], idle["record"], idle["stop"]["disabled"]) == ("idle", {"label": "Record", "disabled": False}, True)
    # #134: the agent's name for the next take is the view's, for the field
    # to show; a field showing it needs no note.
    assert (idle["default"], idle["note"]) == ("electric_board-2026-11-12-take-03", None)
    assert idle["stems"] == "3 stems: board.wav, board-dry.wav, master.wav"
    # The note that said the agent names a take with none is gone (#209).
    assert (views[10]["default"], views[10]["note"]) == (None, None)
    assert (views[11]["default"], views[11]["note"], views[11]["record"]["disabled"]) == (
        "electric_board-2026-11-12-take-03", None, False), "a typed name does not hide what the default is"
    assert all("default" not in v for v in views[:4] + views[7:9]), "no default but while a take could start"
    assert views[5]["record"]["disabled"] and views[5]["bad"] and "lowercase letters" in views[5]["note"]
    assert views[6]["note"] == "Replaces riff"
    assert views[6]["noteTitle"] == "Will replace the earlier riff, which moves to _archive/riff/."
    rec = views[7]
    assert (rec["state"], rec["title"], rec["name"]) == ("recording", "Recording", "riff")
    assert rec["record"]["disabled"] and not rec["stop"]["disabled"], "two buttons, each what it says"
    assert views[8]["stop"] == {"label": "Stopping…", "disabled": True}
    assert views[9]["record"] == {"label": "Starting…", "disabled": True}


def test_what_a_start_or_stop_said_is_shown_as_it_was_said(blank):
    said = rigjs(blank, """
      return [
        R.recordOutcome("start", {ok: false, reason: "already recording riff: stop it first", code: "recording", body: {}}),
        R.recordOutcome("start", {ok: true, body: {name: "riff", replaced: true, said: "recording riff — the earlier riff is in _archive/riff/"}}),
        R.recordOutcome("stop", {ok: true, body: {name: "riff", seconds: 64, stems: [{}, {}], problems: []}}),
        R.recordOutcome("stop", {ok: false, reason: "not recording", code: "not_recording", body: {}}),
        R.recordCall("  riff "), R.recordCall(""), R.STOP_CALL,
      ];
    """)
    assert said[0] == {"ok": False, "title": "Not recording", "reason": "already recording riff: stop it first", "code": "recording"}
    assert said[1] == {"ok": True, "title": "Recording riff", "text": "recording riff — the earlier riff is in _archive/riff/"}
    assert said[2] == {"ok": True, "title": "Recorded riff", "text": "1:04 · Whole · 2 stems · nothing lost",
                       "reason": None, "folder": None}  # the folder, when the stop names one: test_ui_takes.py
    assert said[3]["title"] == "Not stopped"
    assert said[4:7] == [{"path": "/record/start", "json": {"name": "riff"}}, {"path": "/record/start", "json": {}},
                         {"path": "/record/stop", "json": {}}]


# The day the fake's agent names takes for (#134): its take clock is held, so
# a default name here is one string and a test can move midnight past it.
TAKE_DAY = datetime(2026, 11, 12, 21, 58)
FIRST, SECOND = "electric_board-2026-11-12-take-01", "electric_board-2026-11-12-take-02"


@pytest.fixture
def record_served():
    with Served(record=True) as served:
        served.agent.take_clock = lambda: TAKE_DAY
        yield served


def stage_page(browser, served, clock=False):
    page = Watched.__new__(Watched)
    page.asked, page.console, page.errors = [], [], []
    page.page = browser.new_page(viewport={"width": 390, "height": 844})
    page.page.on("pageerror", lambda error: page.errors.append(str(error)))
    if clock:
        page.page.clock.install()
        count_fetches(page.page)
    page.page.goto(served.url + "/#stage")
    return page


# -- the take's default name (#134): the rig, the day and a number, from the agent --

def switch_to(served, name):
    """The state file after a switch to rig `name`, a copy of the running
    rig's file under that name: what the agent reads the running rig from.
    The fake's own switch (`UiLifecycle.switch_held`) stands in the switch's
    body and does not write the state file, so this does."""
    rigs = served.save.root / "config" / "rigs"
    (rigs / f"{name}.yaml").write_text(
        (rigs / "electric_board.yaml").read_text().replace("name: electric_board", f"name: {name}"))
    served.save.state.update(rig=f"config/rigs/{name}.yaml", config_name=name)


def no_sideways_scroll(page):
    width = page.evaluate("() => [document.documentElement.scrollWidth, innerWidth]")
    assert width[0] <= width[1], width


# --------------------------------------------------------------------------- #
# Rig files: the New rig screen, and the rack's Add channel and input change
# --------------------------------------------------------------------------- #

def roles_answer(**over):
    """GET /machine/roles as the agent answers it for ui_fake's MACHINE_FILE."""
    def role(name, ports, m2s=False, direction="input", mono=True, stereo=False, why=None):
        return {"name": name, "ports": ports, "mono_to_stereo": m2s, "direction": direction, "used_by": [],
                "widths": {"mono": {"ok": mono, "why": None if mono else "two ports"},
                           "stereo": {"ok": stereo, "why": None if stereo else why}},
                "master": {"ok": direction == "output", "why": None}}
    body = {"ok": True, "machine": "machines/fake.yaml", "output": "monitor-out",
            "ceiling": {"channels": 3, "why": "4 channels need 10 outputs, so a rig has at most 3 channels"},
            "roles": [role("guitar-in", ["iface:capture_AUX0"], why="declare it: mono_to_stereo: true"),
                      role("keys-in", ["iface:capture_AUX2"], m2s=True, stereo=True),
                      role("monitor-out", ["iface:playback_FL", "iface:playback_FR"], direction="output",
                           mono=False, stereo=True)], **over}
    return {"ok": True, "status": 200, "body": body}


def test_the_new_rig_form_hints_only_from_the_agents_own_answers(blank):
    said = rigjs(blank, """
      const roles = arg;
      const choices = R.roleChoices(roles);
      const health = {ok: true, body: {agent: {busy: null}, rig: {running: true}}};
      const rigs = {ok: true, body: {rigs: ['electric_board']}};
      const draft = (channels, name = 'two') => ({name, channels});
      const g = R.newChannel(choices, []);
      const k = R.newChannel(choices, [g]);
      const three = [g, k, R.newChannel(choices, [g, k])];
      return {
        inputs: choices.inputs.map((r) => r.label),
        widths: R.widthOptions(choices, 'guitar-in'),
        g, k, third: three[2],
        names: [R.suggestName('guitar-in', ['guitar', 'guitar-2']), R.suggestName('Odd Role', [])],
        ceiling: R.newRigView(draft(three), roles, rigs, health, false).add,
        below: R.newRigView(draft([g]), roles, rigs, health, false),
        taken: R.newRigView(draft([g], 'electric_board'), roles, rigs, health, false).nameProblem,
        stereoOnGuitar: R.newRigView(draft([{...g, width: 'stereo'}]), roles, rigs, health, false).channels[0].problem,
        twice: R.newRigView(draft([g, {...k, name: 'guitar'}]), roles, rigs, health, false).channels[1].problem,
        busy: R.newRigView(draft([g]), roles, rigs, {ok: true, body: {agent: {busy: 'up'}, rig: {}}}, false).create,
        call: R.newRigCall('two', [{...g, from: {rig: 'electric_board', channel: 'board', extra: 1}}]),
        restart: R.lifecycleCall('restart', 'electric_board'),
        failed: R.roleChoices({ok: false, reason: '409 machine'}).problem,
      };
    """, roles_answer())
    assert said["inputs"] == ["guitar-in · iface:capture_AUX0", "keys-in · iface:capture_AUX2"], "no output role"
    assert said["widths"] == [{"width": "mono", "ok": True, "why": None},
                              {"width": "stereo", "ok": False, "why": "declare it: mono_to_stereo: true"}]
    assert said["g"] == {"name": "guitar", "input": "guitar-in", "width": "mono", "from": None}
    assert said["k"] == {"name": "keys", "input": "keys-in", "width": "mono", "from": None}
    assert said["third"]["name"] == "guitar-2", "the inputs ran out, so the first again, named apart"
    assert said["names"] == ["guitar-3", "odd-role"]
    assert said["ceiling"] == {"refused": "No more channels: 4 channels need 10 outputs, so a rig has at most 3 channels."}
    assert said["below"]["add"] == {"refused": None} and said["below"]["countText"] == "1 of at most 3"
    assert said["below"]["create"] == {"disabled": False, "label": "Create two"}
    assert said["taken"] == "electric_board is already a rig in config/rigs/: choose another name."
    assert said["stereoOnGuitar"] == "stereo on guitar-in: declare it: mono_to_stereo: true"
    assert said["twice"] == "Another channel is called guitar."
    assert said["busy"]["disabled"] is True
    assert said["call"] == {"path": "/rigs/new", "json": {"name": "two", "channels": [
        {"name": "guitar", "input": "guitar-in", "width": "mono", "from": {"rig": "electric_board", "channel": "board"}}]}}
    assert said["restart"] == {"path": "/rig/restart", "json": {}}
    assert said["failed"] == "The machine file's roles could not be read: 409 machine"


def test_what_a_rig_file_answer_says_and_the_gesture_it_offers(blank):
    said = rigjs(blank, """
      const lib = {commit: 'abcdef1234', dirty: true, file: 'changed', others: false};
      const ok = (body) => ({ok: true, status: 200, body: {ok: true, library: lib, ...body}});
      return [
        R.rigFileOutcome('new', 'two', ok({rig: 'two', file: 'config/rigs/two.yaml', offer: 'switch',
          library: {...lib, file: 'untracked'},
          channels: [{name: 'a', from: {rig: 'x', channel: 'board'}}, {name: 'b', from: null}]})),
        R.rigFileOutcome('new', 'two', ok({rig: 'two', file: 'config/rigs/two.yaml', offer: 'start', channels: []})).offer,
        R.rigFileOutcome('add', 'keys to board', ok({rig: 'board', file: 'config/rigs/board.yaml', running: true,
          offer: 'restart', why: [{code: 'track_added', detail: "track 'keys'"}]})),
        R.rigFileOutcome('input', "vocal's input", ok({rig: 'hall', file: 'config/rigs/hall.yaml', running: false})),
        R.rigFileOutcome('new', 'keys', {ok: false, status: 409, code: 'rig_problem', reason: 'nothing was written: no role',
          body: {machine_hint: 'add\\n  keys-in: [...]'}}),
      ];
    """)
    made, start, added, changed, refused = said
    assert made["title"] == "Made two" and made["offer"] == {"op": "switch", "name": "two", "label": "Switch to two"}
    assert made["text"] == "Wrote config/rigs/two.yaml, a new rig with 2 channels. Chains copied: a from x / board."
    assert made["commit"].startswith("Not committed: a new file git does not track yet, on commit abcdef1")
    assert start == {"op": "start", "name": "two", "label": "Start two"}
    assert added["text"] == ("Wrote config/rigs/board.yaml in place, keeping its comments. board keeps playing as "
                             "it was until it restarts (track 'keys').")
    assert added["offer"] == {"op": "restart", "name": "board", "label": "Restart board to play it"}
    assert changed["offer"] is None and "it plays as edited when it is next started or switched to" in changed["text"]
    assert refused == {"ok": False, "title": "Not made: keys", "reason": "nothing was written: no role",
                       "hint": "add\n  keys-in: [...]", "code": "rig_problem"}


@pytest.fixture
def files_served():
    with Served(save=True) as served:
        yield served


# -- review, 2026-11-06 -------------------------------------------------------


