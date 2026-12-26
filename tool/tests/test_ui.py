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
from pathlib import Path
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
    (A wheel built from this tree was checked to hold them, 2026-11-02.)"""
    import fnmatch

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
                            "ui/static/screensaver.js", "ui/static/style.css",
                            "ui/static/vendor/butterchurn-2.6.7/LICENSE", "ui/static/vendor/butterchurn-2.6.7/SOURCE.txt",
                            "ui/static/vendor/butterchurn-2.6.7/butterchurn.min.js",
                            "ui/static/visualiser-eq.js", "ui/static/visualiser-presets.js", "ui/static/visualiser-tap.js",
                            "ui/static/visualiser.js"]
    assert [f for f in files if not any(fnmatch.fnmatch(f, g) for g in globs)] == []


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
    own = ("index.html", "app.js", "rig.js", "style.css", "screensaver.js", "visualiser.js", "visualiser-presets.js",
           "visualiser-tap.js", "visualiser-eq.js")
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
    from playwright.sync_api import expect, sync_playwright
except ImportError:  # the [ui-test] extra; the tests above need none of it
    expect = sync_playwright = None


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
      return [shape(R.rackModel(arg.live, arg.plugins, {})), shape(R.rackModel(arg.live, null, null)),
              R.channelLevels(R.rackModel(arg.live, arg.plugins, {}), arg.live)];""", {"live": live, "plugins": plugins})
    expected = [["board", ["overdrive", "octave", "delay"], "board_send", None],
                ["vocal", ["vocal_delay"], "vocal_send", None],
                ["master", [], None, "master_return"]]
    assert out[0] == expected and out[1] == expected
    assert out[2] == [{"channel": "board", "text": "0 dB"}, {"channel": "vocal", "text": "−6 dB"}]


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


def test_the_last_save_says_what_git_said_then_not_now(blank):
    """From the log entry alone, so it cannot know of a commit since: it says
    "when saved" (review, 2026-11-02)."""
    last = {"file": "config/rigs/a.yaml", "at": at(5), "library": {"file": "changed"}}
    assert rigjs(blank, "return R.lastSaveText(arg);", last) == {
        "time": at(5), "file": "config/rigs/a.yaml", "then": "not committed when saved"}
    assert rigjs(blank, "return R.lastSaveText(arg).then;", {**last, "library": {"file": "unchanged"}}) == \
        "as its commit had it when saved"
    assert rigjs(blank, "return R.lastSaveText(arg).then;", {**last, "library": None}) == "not committed when saved"
    assert rigjs(blank, "return R.lastSaveText(null);") is None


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


def test_a_two_state_control_is_on_past_half_its_travel_whatever_its_scale(blank):
    out = rigjs(blank, """
      const info = (v) => ({automatable: true, value: v, min_domain_value: 0, max_domain_value: 1});
      const linear = R.makeControl('m', info(0.3), {control: 'toggle', scale: 'linear'});
      const toggled = R.makeControl('t', info(1), {scale: 'toggle', toggled: true});
      return [R.isOn(linear, 0.3), R.isOn(linear, 0.7), R.isOn(linear, null), R.formatValue(linear, 0.7),
              R.isOn(toggled, 1), R.isOn(toggled, 0)];""")
    assert out == [False, True, False, "0.70", True, False]


def test_the_lock_refuses_structure_and_lets_sound_through(blank):
    out = rigjs(blank, """return [R.lockRefusal(true, 'move'), R.lockRefusal(true, 'add'),
      R.lockRefusal(true, 'parameter'), R.lockRefusal(true, 'bypass'), R.lockRefusal(false, 'move')];""")
    assert out[0].startswith("Locked: reordering") and out[1].startswith("Locked: adding")
    assert out[2:] == [None, None, None]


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


def until(predicate, timeout=5.0):
    """Wait for something the fake rig records, which the page cannot see."""
    import time

    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.05)
    raise AssertionError("not within %ss" % timeout)


def unsaved_count(page, count):
    """The one sign of unsaved work since 2026-11-06: the count on Save,
    empty (and hidden) at none. The itemised list that was beside it, and
    each knob's "was", are gone; what counts as unsaved is rig.js's
    `unsavedChanges`, pinned by the pure tests above."""
    dot = page.locator(".save-dot")
    expect(dot).to_have_text(str(count) if count else "")
    expect(dot).to_have_class(re.compile(r"\bhas\b") if count else re.compile(r"^save-dot$"))


def test_the_rack_shows_the_open_chain_as_a_row_of_cards_with_the_profiles_controls(rack):
    # One chain at a time, behind a tab per channel and Master (#135): the
    # first channel's is open (test_ui_tabs.py has the tabs themselves).
    expect(rack.get_by_role("tab")).to_have_text(["board", "vocal", "Master"])
    expect(rack.locator("section.track")).to_have_count(1)
    expect(rack.locator("#t-board .unit button.name")).to_have_text(["overdrive", "octave", "delay"])
    overdrive = rack.locator('.unit[data-unit="overdrive"]')
    expect(overdrive.get_by_role("slider")).to_have_count(3)
    for name, text in (("Drive", "0.62"), ("Tone", "480"), ("Level", "−3.0")):
        expect(slider(rack, f"overdrive {name}")).to_have_attribute("aria-valuetext", text)
    expect(overdrive).to_contain_text("GxTubeScreamer · profile")
    expect(rack.get_by_role("slider", name="overdrive BYPASS")).to_have_count(0)
    # No profile: every parameter, in a plain list, the read-only one said so.
    expect(rack.locator('.unit[data-unit="delay"]')).to_contain_text("no profile")
    expect(rack.locator('.unit[data-unit="delay"]').get_by_role("slider")).to_have_count(6)
    # The octave is bypassed, so a slim row: opened, its read-only one says so.
    rack.locator('.unit[data-unit="octave"] button.name').click()
    expect(slider(rack, "octave latency")).to_have_attribute("aria-readonly", "true")
    # The send is the channel's volume, at the top of its row, in dB; no
    # second control for it at the row's end (2026-11-06).
    expect(rack.locator("nav.channels").get_by_role("textbox", name="vocal volume value")).to_have_value("−6.0 dB")
    expect(rack.get_by_role("slider", name="vocal_send Level")).to_have_count(0)
    expect(rack.locator(".send")).to_have_count(0)


def test_a_turned_knob_is_heard_at_once_and_marked_unsaved(rack, served):
    drive = slider(rack, "overdrive Drive")
    drive.focus()
    for _ in range(10):
        rack.keyboard.press("ArrowDown")
    expect(drive).to_have_attribute("aria-valuetext", "0.52")
    until(lambda: abs(served.rig.info["overdrive"]["Drive"]["value"] - 0.52) < 1e-9)
    # Unsaved is the count on Save, and nothing beside the knob says "was".
    unsaved_count(rack, 1)
    expect(rack.locator('.knob[data-control$="Drive"]')).not_to_contain_text("was")
    # Nor in the rig box, where Save is since #257 (the itemised list that
    # stood beside Save is gone).
    expect(rack.locator(".rig-box .save-main")).to_have_count(1)
    expect(rack.locator(".change")).to_have_count(0)


def test_a_knob_turns_by_dragging_with_a_pointer(rack, served):
    box = slider(rack, "overdrive Drive").locator("svg").bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    rack.mouse.move(x, y)
    rack.mouse.down()
    rack.mouse.move(x, y - 80, steps=8)  # a quarter of a full sweep (320 px), upwards
    rack.mouse.up()
    expect(slider(rack, "overdrive Drive")).to_have_attribute("aria-valuetext", "0.87")
    until(lambda: abs(served.rig.info["overdrive"]["Drive"]["value"] - 0.87) < 1e-6)


def test_a_refused_change_shows_the_agents_reason_and_the_rigs_value(rack, served):
    served.rig.refuse[("delay", "Feedback")] = "Sushi would not set Feedback (test)"
    feedback = slider(rack, "delay Feedback")
    feedback.focus()
    rack.keyboard.press("ArrowUp")
    alert = rack.locator(".activity .problem.refused")
    expect(alert).to_contain_text("Not changed: delay · Feedback")
    expect(alert).to_have_attribute("title", re.compile(re.escape("Sushi would not set Feedback (test)")))
    expect(rack.locator('.unit[data-unit="delay"] .knob[data-control$="Feedback"] .note')).to_have_text("refused: Sushi would not set Feedback (test)")
    # Back to the rig's value, with the reason beside it: not a silent revert.
    expect(feedback).to_have_attribute("aria-valuetext", "0.35")
    # The agent remembered it too, and says so in the same glance.
    agent = rack.locator("header .problem.agent")
    expect(agent).to_have_attribute("title", re.compile("Sushi would not set Feedback"))
    expect(agent).to_have_attribute("title", "Sushi would not set Feedback (test)")
    assert served.rig.info["delay"]["Feedback"]["value"] == 0.35


def test_bypass_and_undo_are_one_tap_each(rack, served):
    rack.get_by_role("button", name="Bypass overdrive").click()
    expect(rack.get_by_role("button", name="Turn on overdrive")).to_be_visible()
    until(lambda: served.rig.bypassed["overdrive"] is True)
    unsaved_count(rack, 1)
    # The one Undo, in the header (#209), named for what it would take back.
    undo = rack.get_by_role("button", name="Undo bypass overdrive")
    undo.click()
    until(lambda: served.rig.bypassed["overdrive"] is False)
    unsaved_count(rack, 0)
    expect(rack.locator(".activity .undo-said strong")).to_have_text("Undone: bypass overdrive")


def test_reordering_is_refused_while_locked_and_works_once_unlocked_deliberately(rack, served):
    rack.get_by_role("button", name="Move delay up (locked)").click()
    expect(rack.locator(".activity .problem.refused")).to_have_attribute("title", re.compile(re.escape("Locked: reordering changes the rig's structure")))
    assert served.rig.writes() == []
    lock = rack.locator("button.lock")
    lock.click()
    expect(lock).to_have_text("Tap again to unlock")
    assert served.rig.writes() == [], "one tap does not unlock"
    lock.click()
    expect(lock).to_have_text("Lock off · editing")
    rack.get_by_role("button", name="Move delay up", exact=True).click()
    until(lambda: served.rig.chains["board"] == ["overdrive", "delay", "octave", "board_send"])
    expect(rack.locator("#t-board .unit button.name")).to_have_text(["overdrive", "delay", "octave"])
    unsaved_count(rack, 1)


# -- a plugin added or removed from outside the page (#32: the library screen to come) --

def unlock(p):
    """The page's lock off, by its two taps."""
    lock = p.locator("button.lock")
    lock.click()
    lock.click()
    expect(lock).to_have_text("Lock off · editing")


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


def test_an_added_plugin_is_unsaved_as_added_and_one_tap_undoes_it(browser, edits_served):
    served = edits_served
    page = Page(browser, served.url + "/#rack")
    p = page.page
    p.wait_for_selector(".unit")
    answer = post(served, "/live/add", {"track": "board", "uri": "http://drobilla.net/plugins/mda/Delay",
                                        "name": "slap", "after": "overdrive"})
    assert answer["ok"] and answer["chain"] == ["overdrive", "slap", "octave", "delay", "board_send"]
    unsaved_count(p, 1)
    expect(p.locator("#t-board .unit button.name")).to_have_text(["overdrive", "slap", "octave", "delay"])
    # #209: the lock holds the undo of an add, as it holds the add.
    expect(p.get_by_role("button", name="Locked: add slap")).to_be_disabled()
    unlock(p)
    undo = p.get_by_role("button", name="Undo add slap")
    undo.click()
    until(lambda: served.rig.chains["board"] == ["overdrive", "octave", "delay", "board_send"])
    unsaved_count(p, 0)
    expect(p.locator(".activity .undo-said strong")).to_have_text("Undone: add slap")
    expect(p.locator("#t-board .unit button.name")).to_have_text(["overdrive", "octave", "delay"])
    page.close()


def test_a_removed_plugin_is_unsaved_as_removed_and_its_undo_brings_it_back_as_it_was(browser, edits_served):
    served = edits_served
    page = Page(browser, served.url + "/#rack")
    p = page.page
    p.wait_for_selector(".unit")
    post(served, "/live/bypass", {"processor": "octave", "bypassed": False})
    post(served, "/live/remove", {"processor": "octave"})
    # Its bypass is no change of its own while it is gone: the remove says it.
    unsaved_count(p, 1)
    expect(p.locator("#t-board .unit button.name")).to_have_text(["overdrive", "delay"])
    unlock(p)  # #209: the lock holds the undo of a remove, as it holds the remove
    p.get_by_role("button", name="Undo remove octave").click()
    until(lambda: served.rig.chains["board"] == ["overdrive", "octave", "delay", "board_send"])
    expect(p.locator(".activity .undo-said strong")).to_have_text("Undone: remove octave")
    # Back with its values (Octaves at -1, not its default 0) and the bypass it had.
    expect(slider(p, "octave Octaves")).to_have_attribute("aria-valuetext", "−1.00")
    expect(p.get_by_role("button", name="Bypass octave")).to_be_visible()
    unsaved_count(p, 1)  # the bypass, back with it
    page.close()


def test_a_mono_plugin_added_is_one_card_and_one_change_and_its_copy_is_not_shown(browser, edits_served):
    served = edits_served
    page = Page(browser, served.url + "/#rack")
    p = page.page
    p.wait_for_selector(".unit")
    post(served, "/live/add", {"track": "vocal", "uri": "http://guitarix.sourceforge.net/plugins/gxts9#ts9sim",
                               "name": "grit"})
    assert served.rig.chains["vocal"] == ["vocal_delay", "grit", "grit_to_stereo", "vocal_send"]
    # Counted while its tab is closed, and there when the tab is opened.
    expect(p.get_by_role("tab", name="board")).to_have_attribute("aria-selected", "true")
    unsaved_count(p, 1)
    p.get_by_role("tab", name="vocal").click()
    expect(p.locator("#t-vocal .unit button.name")).to_have_text(["vocal_delay", "grit"])
    unlock(p)  # #209: the lock holds the undo of an add
    p.locator("button.undo").click()
    until(lambda: served.rig.chains["vocal"] == ["vocal_delay", "vocal_send"])
    unsaved_count(p, 0)
    page.close()


def test_a_save_after_an_add_and_a_remove_writes_them_and_nothing_is_unsaved(browser):
    from ui_fake import fixture_library

    with Served(save=True, library=fixture_library) as served:
        page = save_rack(browser, served)
        p = page.page
        post(served, "/live/add", {"track": "board", "uri": "http://drobilla.net/plugins/mda/Delay", "name": "slap"})
        post(served, "/live/remove", {"processor": "octave"})
        unsaved_count(p, 2)
        p.get_by_role("button", name="Save to electric_board").click()
        expect(p.locator(".activity .save-result.ok")).to_contain_text("Saved electric_board")
        unsaved_count(p, 0)
        chain = rig_file(served)["channels"][0]["chain"]
        assert [e["name"] for e in chain] == ["overdrive", "delay", "slap"]
        assert chain[2] == {"name": "slap", "uri": "http://drobilla.net/plugins/mda/Delay"}, \
            "at its defaults: its name and URI"
        text = (served.save.root / "config" / "rigs" / "electric_board.yaml").read_text()
        assert "# the drive: a comment the save keeps" in text
        page.close()


def test_a_rig_that_is_down_looks_down(browser):
    rig = UiRig()

    def refuse(*_):
        raise __import__("sushi_rig.live", fromlist=["LiveError"]).LiveError("no Sushi on 127.0.0.1:51051")

    rig.connect = refuse
    with Served(rig, describe=lambda: {"verdict": "absent", "running": False, "message": "No rig is running."}) as served:
        page = Page(browser, served.url + "/#rack")
        expect(page.page.locator(".rig-name")).to_have_text("Rig down")
        expect(page.page.locator(".status")).to_have_text("No rig is running.")
        expect(page.page.locator(".empty")).to_have_attribute("title", re.compile("[Nn]othing is running in Sushi"))
        expect(page.page.locator(".unit")).to_have_count(0)
        page.close()


def test_an_agent_that_stops_answering_is_said_within_a_poll(browser):
    served = Served()
    page = Page(browser, served.url + "/#rack")
    page.page.wait_for_selector(".unit")
    served.close()
    expect(page.page.locator(".rig-name")).to_have_text("Agent not answering")
    page.close()


# -- the stage screen (S5) ------------------------------------------------------------

@pytest.fixture
def stage(browser, served):
    # A phone, and no #stage: at phone width the stage screen is the default.
    page = Page(browser, served.url + "/", width=390, height=844)
    page.page.wait_for_selector(".card")
    yield page.page
    page.close()


def test_one_glance_says_which_rig_whether_it_is_up_and_what_is_not_measured(stage):
    expect(stage.locator(".stage-head .rig-name")).to_have_text("electric_board")
    expect(stage.locator(".stage-head .detail-line")).to_have_text("Up 12 min · sound not measured")
    # Up and unmeasured: the up colour, never the measured one (#49).
    expect(stage.locator(".stage-head .dot")).to_have_class("dot tone-up")
    # From pw-top (fixtures/pw-top-b-n2.txt): sushi 3 % and NAM 23 % of a
    # 1024-sample block at 48 kHz, which Sushi's driver states; 2 xruns
    # before the page looked, so none since.
    expect(stage.locator(".tile")).to_have_text(["LOAD26%of 21.3 ms", "XRUNS0since opened", "AMPnone"])
    expect(stage.locator(".detail-line")).to_have_attribute("title", re.compile(r"^Nothing measures the rig's sound yet"))
    expect(stage.locator(".level .n")).to_have_text(["board", "vocal"])
    expect(stage.get_by_role("textbox", name="board volume value")).to_have_value("0.0 dB")
    expect(stage.get_by_role("textbox", name="vocal volume value")).to_have_value("−6.0 dB")
    expect(stage.locator(".card .name")).to_have_text(["overdrive", "octave", "delay", "vocal_delay"])
    expect(stage.locator('.card[data-unit="overdrive"] .vals')).to_have_text("Drive 0.62 · Level −3.0 · Tone 480")
    expect(stage.locator(".problem")).to_have_count(0)


def test_the_stage_fits_a_phone_and_every_target_takes_a_thumb(stage):
    # Measured once the page has settled: the cards are drawn before the
    # profiles arrive, and each row is rebuilt when its profile does, so a
    # size read in between can be of a row being replaced (CI on PR #173: the
    # bypass button's box was None). The overdrive's summary in its profile's
    # labels is the sign its profile has been applied.
    expect(stage.locator('.card[data-unit="overdrive"] .vals')).to_have_text("Drive 0.62 · Level −3.0 · Tone 480")
    expect(stage.get_by_role("button", name="Bypass overdrive")).to_be_visible()
    width = stage.evaluate("() => [document.documentElement.scrollWidth, innerWidth]")
    assert width[0] <= width[1], "no sideways scrolling at phone width"
    sizes = stage.evaluate("""() => [...document.querySelectorAll('.stage-screen button, .stage-screen a')]
      .map((e) => [e.getAttribute('aria-label') || e.textContent.trim(), e.getBoundingClientRect().width, e.getBoundingClientRect().height])""")
    small = [s for s in sizes if s[1] < 44 or s[2] < 44]
    assert small == [], small
    bypass = stage.get_by_role("button", name="Bypass overdrive").bounding_box()
    assert bypass["width"] >= 56 and bypass["height"] >= 56


def test_on_stage_one_tap_bypasses_and_one_opens_the_knobs_lock_on(stage, served):
    expect(stage.locator("button.lock")).to_have_text("Locked")
    # The note under the cards that said what the lock holds is gone (#209):
    # the Lock button and the guide say it.
    expect(stage.locator(".lock-note")).to_have_count(0)
    # Start and stop are not there to be tapped at all while locked; the rig
    # dropdown is there, and off (#182).
    expect(stage.get_by_role("combobox", name="Rig")).to_be_disabled()
    expect(stage.get_by_role("button", name=re.compile("^Stop "))).to_have_count(0)
    stage.get_by_role("button", name="Bypass delay").click()
    until(lambda: served.rig.bypassed["delay"] is True)
    expect(stage.locator('.card[data-unit="delay"]')).to_have_class(re.compile(r"\bbypassed\b"))
    stage.locator('.card[data-unit="overdrive"] button.open-card').click()
    tone = slider(stage, "overdrive Tone")
    tone.focus()
    stage.keyboard.press("PageUp")  # ten steps of 5 Hz, 1 % of its 900 Hz rounded to a round number
    until(lambda: abs(served.rig.info["overdrive"]["Tone"]["value"] - (530 - 100) / 900) < 1e-6)
    expect(tone).to_have_attribute("aria-valuetext", "530")


def test_the_stage_shows_the_agents_last_error(stage, served):
    served.rig.refuse["octave"] = "Sushi did not confirm the bypass (test)"
    stage.get_by_role("button", name="Turn on octave").click()
    expect(stage.locator("header .problem.agent")).to_have_attribute("title", re.compile(re.escape("Sushi did not confirm the bypass (test)")))
    expect(stage.locator(".activity .problem.refused")).to_contain_text("Not changed: octave")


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


@pytest.mark.parametrize("screen", ["stage", "rack"])
def test_a_crashed_child_is_on_both_screens_as_loudly_as_the_last_error(browser, served, screen):
    page = Page(browser, served.url + ("/" if screen == "stage" else "/#rack"),
                **({"width": 390, "height": 844} if screen == "stage" else {}))
    p = page.page
    p.wait_for_selector(".card" if screen == "stage" else ".unit")
    expect(p.locator(".problem")).to_have_count(0)
    up = served.state["describe"]()
    served.agent.supervisor.crashed.append(recorder_crash(pgid=up["pgid"], started_at=up["started_at"]))
    served.agent.supervisor.crashed.append(recorder_crash(pgid=999, started_at=up["started_at"]))
    served.agent.supervisor.problems.append({"kind": "stuck", "at": "2026-11-02T21:09:00+00:00",
                                             "message": "the rig's group would not stop: pids 1, 2 are left"})
    crash = p.locator("header .problem.agent", has_text="The recorder exited")
    expect(crash).to_have_attribute("title", re.compile(re.escape("sound is unaffected")))
    expect(crash).to_have_attribute("title", re.compile(re.escape("Restart the rig to bring it back")))
    expect(p.locator("header .problem.agent", has_text="The rig's supervisor")).to_have_attribute("title", re.compile("would not stop"))
    expect(p.locator("header .problem.page", has_text="in an earlier run")).to_have_count(1)
    # The same element, and so the same weight, the last error is given.
    assert crash.evaluate("(e) => getComputedStyle(e).backgroundColor") == \
        p.evaluate("() => { const e = document.createElement('div'); e.className = 'problem agent'; "
                   "document.body.append(e); const c = getComputedStyle(e).backgroundColor; e.remove(); return c; }")
    page.close()


# -- what the page fetches, and when ----------------------------------------------------

def gxts9_info():
    from ui_fake import FIXTURES, info_of, probe_ports

    return info_of(probe_ports(FIXTURES / "probe_gxts9.json"))


@pytest.mark.parametrize("how", ["config_name", "started_at", "rig switch in the log"])
def test_a_rig_with_the_same_names_and_another_plugin_gets_that_plugins_profile(rack, served, how):
    delay = rack.locator('.unit[data-unit="delay"]')
    expect(delay).to_contain_text("no profile")
    with served.rig.lock:  # the agent reads the rig from its worker threads
        served.rig.classes["delay"] = {"uri": GXTS9, "uid": None, "type": "lv2"}
        served.rig.info["delay"] = gxts9_info()
    before = served.state["describe"]
    if how == "config_name":
        served.state["describe"] = lambda: {**before(), "config_name": "electric_board_2", "rig": "electric_board_2"}
    elif how == "started_at":
        served.state["describe"] = lambda: {**before(), "started_at": datetime.now(timezone.utc).isoformat()}
    else:  # a live swap (#93) writes a rig entry and need not restart
        served._loop.call_soon_threadsafe(served.agent._record, "rig", {"rig": "electric_board", "program": 3}, "electric_board")
    expect(delay).to_contain_text("GxTubeScreamer \u00b7 profile")
    expect(delay.get_by_role("slider")).to_have_count(3)
    expect(slider(rack, "delay Drive")).to_have_attribute("aria-valuetext", "0.50")


TOGGLE_PROFILE = """schema_version: 1
plugin: {uri: 'http://drobilla.net/plugins/mda/Delay', name: MDA Delay}
parameters:
  - name: FX Mix
    visibility: {value: primary, provenance: draft}
    scale: {value: linear, provenance: draft}
    control: {value: toggle, provenance: draft}
"""


def test_a_toggle_control_on_a_linear_scale_says_whether_it_is_on(browser, tmp_path):
    with Served(root=profiles_root(tmp_path, ("delay.yaml", TOGGLE_PROFILE))) as served:
        page = Page(browser, served.url + "/#rack")
        switch = page.page.get_by_role("button", name="delay FX Mix", exact=True)
        expect(switch).to_have_attribute("aria-pressed", "false")  # 0.30
        with served.rig.lock:
            served.rig.info["delay"]["FX Mix"]["value"] = 0.7
        expect(switch).to_have_attribute("aria-pressed", "true")
        switch.click()
        until(lambda: served.rig.info["delay"]["FX Mix"]["value"] == 0.0)
        expect(switch).to_have_attribute("aria-pressed", "false")
        page.close()


def advance(page, seconds):
    """Run the page's clock on, a second at a time, letting each poll's
    requests come back in real time between."""
    for _ in range(seconds):
        page.clock.run_for(1000)
        page.wait_for_timeout(120)


def test_profile_problems_are_shown_once_and_not_fetched_for_again(browser, tmp_path):
    with Served(root=profiles_root(tmp_path, ("bad.yaml", BAD_PROFILE))) as served:
        page = Page.__new__(Page)
        page.page = browser.new_page()
        page.errors = []
        asked = []
        page.page.on("request", lambda r: asked.append(r.url) if r.url.endswith("/profiles") else None)
        page.page.clock.install()
        page.page.goto(served.url + "/#rack")
        expect(page.page.locator("header .problem.page")).to_have_attribute("title", re.compile(re.escape("bad.yaml: Drive's group is not a name")))
        advance(page.page, 15)
        assert len(asked) == 1, "a loader problem is not a failed fetch"
        expect(page.page.locator('.unit[data-unit="overdrive"]')).to_contain_text("GxTubeScreamer \u00b7 profile")
        page.close()


def test_profiles_and_names_that_fail_to_arrive_are_asked_for_again_and_hold_nothing_up(browser, served):
    page = Page.__new__(Page)
    page.page = browser.new_page()
    page.errors = []
    calls = {"profiles": 0, "library": 0}
    held = []

    def profiles(route):
        calls["profiles"] += 1
        if calls["profiles"] == 1:
            route.fulfill(status=500, json={"ok": False, "reason": "profiles folder unreadable (test)"})
        else:
            route.continue_()

    def library(route):
        calls["library"] += 1
        if calls["library"] == 1:
            held.append(route)  # the first library build has not finished
        else:
            route.continue_()

    page.page.route("**/profiles", profiles)
    page.page.route("**/library", library)
    page.page.clock.install()
    page.page.goto(served.url + "/#rack")
    # The rig shows while the library is still being built (the open tab's chain).
    expect(page.page.locator(".unit")).to_have_count(3)
    expect(page.page.locator("header .problem.page")).to_have_attribute("title", re.compile(re.escape("profiles folder unreadable (test)")))
    held[0].abort()
    advance(page.page, 12)
    assert calls == {"profiles": 2, "library": 2}
    expect(page.page.locator('.unit[data-unit="overdrive"]')).to_contain_text("GxTubeScreamer \u00b7 profile")
    expect(page.page.locator("header .problem.page")).to_have_count(0)
    page.close()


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


def test_a_down_rig_is_a_state_and_the_page_does_not_ask_it_for_anything(browser):
    from ui_fake import UiLifecycle

    with Served(lifecycle=UiLifecycle(up=None)) as served:
        page = Watched(browser, served, "/#rack")
        expect(page.page.locator(".rig-name")).to_have_text("Rig down")
        expect(page.page.locator(".status")).to_have_class(re.compile(r"\btone-off\b"))
        page.page.wait_for_timeout(3500)  # three polls and more
        assert page.asked.count("/health") >= 3
        assert "/live" not in page.asked and "/rig/load" not in page.asked
        assert page.console == [], "a rig that is down is not an error"
        expect(page.page.locator(".problem")).to_have_count(0)
        expect(page.page.locator(".tile").first).to_have_text("LOAD—rig down")
        page.close()


def test_a_live_that_fails_while_the_rig_is_up_is_still_the_error_it_is(browser):
    rig = UiRig()

    def refuse(*_):
        raise __import__("sushi_rig.live", fromlist=["LiveError"]).LiveError("Sushi stopped answering (test)")

    rig.connect = refuse
    with Served(rig) as served:
        page = Watched(browser, served, "/#rack")
        status = page.page.locator(".status")
        expect(status).to_have_text("Up, but Sushi did not answer: Sushi stopped answering (test)")
        expect(status).to_have_class(re.compile(r"\btone-down\b"))
        expect(page.page.locator("header .problem.agent")).to_have_attribute("title", re.compile(re.escape("Sushi stopped answering (test)")))
        assert "/live" in page.asked
        assert any("502" in line for line in page.console), page.console
        page.close()


def rack_page(browser, served):
    page = Watched(browser, served, "/#rack")
    page.page.wait_for_selector(".rigs .rig")
    return page


def test_a_rig_is_started_from_the_picker_and_busy_is_shown_meanwhile(browser):
    from ui_fake import UiLifecycle

    world = UiLifecycle(up=None)
    world.delay = 1.5
    with Served(lifecycle=world) as served:
        page = rack_page(browser, served)
        p = page.page
        start = p.get_by_role("button", name="Choose a rig to start")
        expect(start).to_be_disabled()
        p.locator(".rig", has_text="electric_board").click()
        p.get_by_role("button", name="Start electric_board").click()
        expect(p.locator(".activity .rig-busy")).to_have_text("Starting electric_board…")
        expect(p.get_by_role("button", name="Start electric_board")).to_be_disabled()
        expect(p.locator(".rig-name")).to_have_text("electric_board")  # the agent's busy line meanwhile
        expect(p.locator(".activity .notice")).to_have_attribute("title", re.compile(re.escape("Started electric_board.")), timeout=8000)
        assert world.calls == [["up", "electric_board"]]
        expect(p.locator(".rig.up")).to_have_text("electric_boardup now")
        expect(p.get_by_role("tab")).to_have_text(["board", "vocal", "Master"])
        expect(p.locator(".unit")).to_have_count(3)
        expect(p.get_by_role("button", name="Stop electric_board")).to_be_enabled()
        page.close()


def test_a_refused_start_shows_the_agents_reason_and_nothing_starts(browser):
    from ui_fake import UiLifecycle

    world = UiLifecycle(up=None)
    world.refuse_up = "no machine file for this host (test)"
    with Served(lifecycle=world) as served:
        page = rack_page(browser, served)
        p = page.page
        p.locator(".rig", has_text="electric-delay").click()
        p.get_by_role("button", name="Start electric-delay").click()
        alert = p.locator(".activity .problem.refused")
        expect(alert).to_contain_text("Not started: electric-delay")
        expect(alert).to_have_attribute("title", re.compile(re.escape("error: no machine file for this host (test)")))
        expect(p.locator(".rig-name")).to_have_text("Rig down")
        assert world.calls == [["up", "electric-delay"]]
        page.close()


def test_a_start_refused_for_plugins_missing_from_plugins_says_which_and_the_fix(browser, tmp_path, monkeypatch):
    """#188: the agent's refusal of a rig whose plugins are not all in
    plugins/ (`rig.plugins_refusal`, as the real start says it) is what the
    page shows, not a generic failure: the plugin and the command."""
    from rig_fixtures import declaring, fake_lv2_system
    from sushi_rig.rig import plugins_refusal
    from ui_fake import UiLifecycle

    calf = "http://calf.sourceforge.net/plugins/EnvelopeFilter"
    declaring(fake_lv2_system(tmp_path, monkeypatch), "calf", calf)
    (tmp_path / "plugins").mkdir()
    refusal, _ = plugins_refusal({"tracks": [{"name": "lead", "plugins": [{"name": "filter", "uri": calf}]}]},
                                 tmp_path, "electric-delay", amp=False)
    world = UiLifecycle(up=None)
    world.refuse_up = refusal
    with Served(lifecycle=world) as served:
        page = rack_page(browser, served)
        p = page.page
        p.locator(".rig", has_text="electric-delay").click()
        p.get_by_role("button", name="Start electric-delay").click()
        alert = p.locator(".activity .problem.refused")
        expect(alert).to_contain_text("Not started: electric-delay")
        expect(alert).to_be_visible()
        expect(alert).to_have_attribute("title", re.compile(re.escape(f"{calf}: installed in ")))
        # The title is the refusal as the agent wrote it, its lines kept.
        expect(alert).to_have_attribute("title", re.compile(
            re.escape("Nothing was started. To fix it, run this, then start the rig again:") + r"\s+"
            + re.escape("sushi-rig plugins add")))
        expect(p.locator(".rig-name")).to_have_text("Rig down")
        page.close()


def test_stop_takes_a_confirm_because_it_cuts_the_sound(browser, served):
    page = rack_page(browser, served)
    p = page.page
    p.get_by_role("button", name="Stop electric_board").click()
    # One word since #209, with Yes and No; still a second tap.
    expect(p.locator(".activity .confirm")).to_have_text("Stop?YesNo")
    p.locator(".activity .confirm").get_by_role("button", name="No").click()
    expect(p.locator(".activity .confirm")).to_have_count(0)
    p.get_by_role("button", name="Stop electric_board").click()
    assert served.lifecycle.calls == [], "one tap stops nothing"
    p.locator(".activity .confirm").get_by_role("button", name="Yes").click()
    expect(p.locator(".rig-name")).to_have_text("Rig down")
    expect(p.locator(".activity .notice")).to_contain_text("Stopped")
    expect(p.locator(".activity .notice")).to_have_attribute("title", "Stopped electric_board.")
    assert served.lifecycle.calls == [["down"]]
    expect(p.get_by_role("button", name="Start electric_board")).to_be_enabled()
    page.close()


def test_a_switch_made_live_says_so(browser, served):
    page = rack_page(browser, served)
    p = page.page
    p.locator(".rig", has_text="electric-delay").click()
    p.get_by_role("button", name="Switch to electric-delay").click()
    expect(p.locator(".activity .notice strong")).to_have_text(re.compile(r"^Switched to electric-delay"))
    expect(p.locator(".activity .notice")).to_have_attribute("title", re.compile(
        r"^Switched to electric-delay live in 0\.4 s: Sushi was not restarted\."))
    expect(p.locator(".rig-name")).to_have_text("electric-delay")
    expect(p.locator(".rig.up")).to_have_text("electric-delayup now")
    assert served.lifecycle.calls == [["switch", "electric-delay"]]
    page.close()


def test_a_switch_made_by_restart_says_why(browser, served):
    served.lifecycle.how["accustomed"] = ("restart", [{"code": "amp", "detail": "the amp's settings differ (test)"}])
    page = rack_page(browser, served)
    p = page.page
    p.locator(".rig", has_text="accustomed").click()
    p.get_by_role("button", name="Switch to accustomed").click()
    expect(p.locator(".activity .notice")).to_have_attribute("title", re.compile(
        r"^Switched to accustomed by restart in 6\.2 s, because amp: the amp's settings differ \(test\)\."))
    expect(p.locator(".rig-name")).to_have_text("accustomed")
    page.close()


def test_on_stage_the_picker_is_usable_only_once_unlocked(browser, served):
    # Since #182 the stage's picker is a dropdown, shown off while locked
    # (test_ui_stage.py has the rest); Stop is still there only unlocked.
    page = Watched(browser, served, "/", width=390, height=844)
    p = page.page
    p.wait_for_selector(".card")
    rig = p.locator(".stage-head").get_by_role("combobox", name="Rig")
    expect(rig).to_be_disabled()
    expect(p.get_by_role("button", name="Stop electric_board")).to_have_count(0)
    lock = p.locator("button.lock")
    lock.click()
    lock.click()
    expect(lock).to_have_text("Lock off · editing")
    expect(rig).to_be_enabled()
    expect(rig.locator("option")).not_to_have_count(0)
    expect(p.get_by_role("button", name="Stop electric_board")).to_be_visible()
    width = p.evaluate("() => [document.documentElement.scrollWidth, innerWidth]")
    assert width[0] <= width[1], "the picker fits a phone"
    small = p.evaluate("""() => [...document.querySelectorAll('.stage-rigs button')]
      .map((e) => [e.textContent.trim(), e.getBoundingClientRect().height]).filter((s) => s[1] < 44)""")
    assert small == [], small
    lock.click()
    expect(rig).to_be_disabled()
    expect(p.get_by_role("button", name="Stop electric_board")).to_have_count(0)
    page.close()


def test_a_load_update_leaves_the_lock_button_and_its_focus_alone(browser, served):
    """The tiles change with every sample. In the header's key, they rebuilt
    it every 2 s, Lock button and Stage link included: a click between press
    and release was lost, and so was keyboard focus (found by review)."""
    page = rack_page(browser, served)
    p = page.page
    load = p.locator(".tile").first
    expect(load).to_contain_text("26%")
    lock = p.locator("button.lock")
    lock.focus()
    handle = lock.element_handle()
    served.pw_top_output = served.pw_top_output.replace("0.23    2", "0.53    2")  # NAM's B/Q
    expect(load).to_contain_text("56%", timeout=8000)
    assert handle.evaluate("(e) => e.isConnected && document.activeElement === e"), \
        "the same Lock button, still focused"
    page.close()


def test_the_racks_empty_message_follows_the_rig_through_a_start_that_fails(browser):
    """With no rig the message depends on the tone, which was not in its
    key: "Choose one under RIGS" stayed while a rig started, and "The rig is
    changing" after a start that failed (found by review)."""
    from ui_fake import UiLifecycle

    world = UiLifecycle(up=None)
    world.delay = 1.5
    world.refuse_up = "no machine file for this host (test)"
    with Served(lifecycle=world) as served:
        page = rack_page(browser, served)
        p = page.page
        empty = p.locator(".rack .empty")
        expect(empty).to_have_attribute("title", re.compile("Choose one under RIGS to start it"))
        p.locator(".rig", has_text="electric-delay").click()
        p.get_by_role("button", name="Start electric-delay").click()
        expect(empty).to_have_attribute("title", "The rig is changing; the rack comes back when it is up.")
        expect(p.locator(".activity .problem.refused")).to_contain_text("Not started: electric-delay", timeout=8000)
        expect(empty).to_have_attribute("title", re.compile("Choose one under RIGS to start it"))
        page.close()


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
    ({}, {"locked": True}, "Locked: changing the amp's model cuts the sound"),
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
    card, stage = rigjs(blank, "return [R.ampCard(arg.amp, arg.models), R.stageAmp(arg.amp)];",
                        {"amp": amp, "models": models})
    assert card["model"]["name"] == stage["name"] == "Clean Room"
    assert card["model"]["declared"] == "Twin Reverb Clean"
    assert [(o["label"], o["declared"]) for o in card["picker"]["options"]] == [
        ("Clean Room (playing)", "Twin Reverb Clean"), ("Edge", None)]


def test_the_stage_amp_is_the_model_and_the_output_level_only(blank):
    view = rigjs(blank, "return [R.stageAmp(arg), R.stageAmp(null)];", amp_answer())
    assert view[0]["name"] == "Clean Room" and view[0]["output"]["name"] == "Output Lvl"
    assert view[1] is None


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


def test_the_rack_shows_the_amp_with_its_model_faders_and_quality_not_on_one(browser, amp_served):
    page = amp_rack(browser, amp_served)
    p = page.page
    card = p.locator(".amp-card")
    expect(card.locator(".amp-model")).to_have_text("Clean Room")
    expect(card.get_by_role("slider")).to_have_count(2)
    expect(p.get_by_role("slider", name="amp Input Lvl")).to_have_attribute("aria-valuetext", "0.0 dB")
    expect(p.get_by_role("slider", name="amp Output Lvl")).to_have_attribute("aria-valuetext", "−3.0 dB")
    expect(p.get_by_role("slider", name="amp Quality")).to_have_count(0)
    expect(card.locator(".shown")).to_contain_text("Quality1.00")
    expect(card.locator("details.amp-about pre")).to_contain_text("matches the rig")
    expect(p.locator(".tile").last).to_have_text("AMPClean Room")
    # One name on both screens, the file's; what the file calls itself is in
    # its title (#209: no sentence beside it), not instead of it.
    expect(card.locator(".amp-model")).to_have_attribute("title", re.compile(
        re.escape(" · It calls itself Invented Twin Clean Room Mic") + "$"))
    expect(card.locator(".amp-declared")).to_have_count(0)
    expect(card.locator("select option", has_text="Edge")).to_have_text("Edge")
    page.close()


def test_an_amp_fader_is_sent_to_carla_marked_unsaved_and_undone(browser, amp_served):
    page = amp_rack(browser, amp_served)
    p = page.page
    output = p.get_by_role("slider", name="amp Output Lvl")
    output.focus()
    p.keyboard.press("ArrowRight")  # one step: 0.2 dB, 1 % of its 40 dB rounded, one change logged
    until(lambda: abs(amp_served.amp.carla.values().get("Output Lvl", 0) - -2.8) < 1e-6)
    expect(output).to_have_attribute("aria-valuetext", "−2.8 dB")
    expect(p.get_by_role("textbox", name="amp Output Lvl value")).to_have_value("−2.8 dB")
    expect(p.locator(".amp-card")).not_to_contain_text("was −3.0")
    unsaved_count(p, 1)
    undo = p.locator("button.undo")
    expect(undo).to_have_attribute("title", "Undo amp Output Lvl")
    undo.click()
    until(lambda: amp_served.amp.carla.values()["Output Lvl"] == -3.0)
    expect(output).to_have_attribute("aria-valuetext", "−3.0 dB")
    unsaved_count(p, 0)
    page.close()


def test_the_model_list_arriving_rebuilds_no_fader_under_the_hand(browser, amp_served):
    """GET /amp/models answers a poll after the card is drawn. Its first
    answer rebuilt the whole card, so a fader pressed or focused before it
    came was replaced: the drag and the next key went nowhere (CI on master
    58dd382, the fader's ArrowRight never reaching Carla). It is the
    picker's to redraw, not the faders'."""
    page = Page.__new__(Page)
    page.page = browser.new_page(viewport={"width": 1280, "height": 900})
    page.errors = []
    p = page.page
    p.on("pageerror", lambda error: page.errors.append(str(error)))
    held = []
    p.route("**/amp/models", lambda route: held.append(route))
    p.goto(amp_served.url + "/#rack")
    p.wait_for_selector(".amp-card .fader")
    fader = p.get_by_role("slider", name="amp Output Lvl")
    handle = fader.element_handle()
    box = fader.bounding_box()
    y = box["y"] + box["height"] / 2
    p.mouse.move(box["x"] + box["width"] * 0.3, y)
    p.mouse.down()
    until(lambda: "Output Lvl" in amp_served.amp.carla.values())
    pressed = amp_served.amp.carla.values()["Output Lvl"]
    expect(p.locator(".amp-picker option")).to_have_count(1)  # "Choose another model…": the list is still out
    assert len(held) == 1, "the list was asked for, and is held back"
    held[0].continue_()
    expect(p.locator(".amp-picker option")).to_have_count(4)
    assert handle.evaluate("(e) => e.isConnected && document.activeElement === e"), "the fader under the hand is the same one"
    p.mouse.move(box["x"] + box["width"] * 0.8, y, steps=5)
    p.mouse.up()
    until(lambda: amp_served.amp.carla.values()["Output Lvl"] > pressed + 5)
    assert p.evaluate("() => window.sushiRigUpdaters()")["amp"] == 2
    page.close()


def test_an_amp_change_carla_does_not_answer_shows_the_agents_reason(browser, amp_served):
    page = amp_rack(browser, amp_served)
    p = page.page
    amp_served.amp.carla.answering = False
    p.get_by_role("slider", name="amp Input Lvl").focus()
    p.keyboard.press("ArrowRight")
    expect(p.locator(".activity .problem.refused")).to_contain_text("Carla is not answering")
    expect(p.locator(".amp-card .fader.failed")).to_contain_text("refused: Carla is not answering")
    assert amp_served.amp.carla.sent == []
    page.close()


def test_the_model_is_changed_only_unlocked_and_after_a_confirm_that_warns_of_the_cut(browser, amp_served):
    page = amp_rack(browser, amp_served)
    p = page.page
    picker = p.get_by_role("combobox", name="Amp model")
    expect(picker).to_be_disabled()
    expect(picker).to_have_attribute("title", re.compile("^Locked: changing the amp's model cuts the sound"))
    lock = p.locator("button.lock")
    lock.click()
    lock.click()
    expect(picker).to_be_enabled()
    # The option's own property: Playwright's to_be_disabled reads an
    # option as enabled whatever its attribute (seen with 1.63).
    expect(picker.locator("option[value='Slow Tape.nam']")).to_have_js_property("disabled", True)
    picker.select_option("Edge.nam")
    # Two words since #209 (the warning was a sentence): Yes and No.
    confirm = p.locator(".activity").get_by_role("group", name="Restart amp?")
    expect(confirm.get_by_role("button")).to_have_text(["Yes", "No"])
    assert amp_served.amp.restarts == [], "nothing until the confirm"
    confirm.get_by_role("button", name="Yes").click()
    until(lambda: amp_served.amp.restarts)
    (restart,) = amp_served.amp.restarts
    assert restart["model"] == "amp/models/Edge.nam" and restart["override"] == "Edge.nam"
    assert restart["values"] == {"Input Lvl": 0.0, "Output Lvl": -3.0, "Quality": 1.0}
    expect(p.locator(".activity .notice")).to_have_attribute("title", re.compile("the amp now plays Edge.nam. The sound stopped"))
    expect(p.locator(".amp-card .amp-model")).to_have_text("Edge")
    unsaved_count(p, 1)
    page.close()


def test_a_model_change_that_failed_says_so_and_whether_the_old_one_is_back(browser, amp_served):
    from sushi_rig.supervisor import AmpRestart

    amp_served.amp.restart_result = AmpRestart(False, "Carla exited as it started (status 1)", pid=7, restored=True)
    page = amp_rack(browser, amp_served)
    p = page.page
    lock = p.locator("button.lock")
    lock.click()
    lock.click()
    p.get_by_role("combobox", name="Amp model").select_option("Edge.nam")
    p.locator(".activity").get_by_role("group", name="Restart amp?").get_by_role("button", name="Yes").click()
    alert = p.locator(".activity .problem.refused")
    expect(alert).to_contain_text("Amp model not changed: Edge")
    expect(alert).to_have_attribute("title", re.compile(re.escape("Carla exited as it started (status 1); the previous model was brought back")))
    expect(p.locator(".amp-card .amp-model")).to_have_text("Clean Room")
    page.close()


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
        return [R.ampCard(no({amp_on: true, rig: 'board'}), null), R.ampCard(no({amp_on: false}), null),
                R.ampCard(no({amp_on: true, rig: 'board'}), null, {locked: true})];""")
    assert cards[0]["ampOn"] == {"rig": "board", "why": None}
    assert cards[1]["ampOn"] is None
    assert cards[2]["ampOn"]["why"].startswith("Locked: turning the amp on restarts the rig")
    call = rigjs(blank, "return R.lifecycleCall('restart', 'board', {amp: true});")
    assert call == {"path": "/rig/restart", "json": {"amp": True}}


def test_an_unwired_amp_is_said_on_its_card_and_with_the_problems(browser, amp_served):
    """Carla runs and NAM's links are not made: by every other measure the
    rig is healthy and the guitar goes in dry (#246). Two words on the card
    and in the problems, what is missing on hover."""
    from sushi_rig.amp_live import wiring_said

    amp_served.amp.carla.wiring = wiring_said(["not linked: iface:capture_AUX0 -> NAM:Input"])
    page = amp_rack(browser, amp_served)
    p = page.page
    tag = p.locator(".amp-card .amp-unwired")
    expect(tag).to_have_text("Amp not wired")
    expect(tag).to_have_attribute("title", "The amp is not wired: not linked: iface:capture_AUX0 -> NAM:Input")
    expect(p.locator("header .problem.agent", has_text="Amp not wired")).to_have_count(1)
    page.close()


def test_amp_on_restarts_a_rig_started_with_no_amp_after_restart_and_says_what_up_warned(browser, amp_served):
    """A rig started with --no-amp whose file has one: its card offers Amp
    on, behind the lock, which asks "Restart?" and restarts with the amp
    (`POST /rig/restart {"amp": true}`). What that `up` warned of is on the
    notice and with the problems, in two words, the whole line on hover."""
    amp_served.amp.requested = False
    amp_served.lifecycle.warnings = [AMP_EXITED]
    page = rack_page(browser, amp_served)
    p = page.page
    card = p.locator(".amp-card")
    expect(card.locator(".amp-none")).to_contain_text("the running rig has no amp")
    button = card.get_by_role("button", name="Amp on")
    expect(button).to_be_disabled()
    expect(button).to_have_attribute("title", re.compile("^Locked: turning the amp on restarts the rig"))
    lock = p.locator("button.lock")
    lock.click()
    lock.click()
    expect(button).to_be_enabled()
    button.click()
    confirm = p.locator(".activity").get_by_role("group", name="Restart?")
    expect(confirm.get_by_role("button")).to_have_text(["Yes", "No"])
    assert ["restart", "--amp"] not in amp_served.lifecycle.calls, "nothing until the confirm"
    confirm.get_by_role("button", name="Yes").click()
    until(lambda: ["restart", "--amp"] in amp_served.lifecycle.calls)
    notice = p.locator(".activity .notice")
    expect(notice).to_contain_text("Restarted electric_board · No amp")
    expect(notice).to_have_attribute("title", re.compile(re.escape("NO AMP in the signal path")))
    warned = p.locator("header .problem.agent", has_text="No amp")
    expect(warned).to_have_count(1)
    expect(warned).to_have_attribute("title", AMP_EXITED)
    page.close()


def test_an_amp_card_for_a_rig_whose_file_has_no_amp_offers_add_amp(blank):
    """#246's cause 1: no `amp:` in the file (`add_amp`) is offered Add amp,
    with the models GET /amp/models lists, over Amp on (a restart from that
    file would bring none). Behind the lock, as Amp on is."""
    out = rigjs(blank, """const no = (body) => ({ok: false, code: 'no_amp', reason: 'its config has no _amp', body});
        const models = {ok: true, body: {models: [{model: 'Room.nam', usable: true, declared: 'A room'},
                                                  {model: 'Slow.nam', usable: false, why: 'trained at 44100 Hz'}]}};
        return [R.ampCard(no({add_amp: true, amp_on: false, rig: 'board'}), models),
                R.ampCard(no({add_amp: true, amp_on: true, rig: 'board'}), models),
                R.ampCard(no({add_amp: true, rig: 'board'}), models, {locked: true}),
                R.ampCard(no({add_amp: true, rig: 'board'}), {ok: true, body: {models: [models.body.models[1]]}}),
                R.ampCard(no({add_amp: true, rig: 'board'}), null),
                R.ampCard(no({add_amp: false, amp_on: false, rig: 'board'}), models),
                R.addAmpCall('board', 'Room.nam'), R.addAmpCall('board', 'Room.nam', {discard: true}),
                R.addAmpOutcome('board', 'Room.nam', {ok: true, body: {file: 'config/rigs/board.yaml', warnings: []}}),
                R.addAmpOutcome('board', 'Room.nam', {ok: true, body: {file: 'f', warnings: [arg]}}),
                R.addAmpOutcome('board', 'Room.nam', {ok: false, code: 'unsaved', reason: 'board is running with 1 change', body: {}}),
                R.undoButton({ok: true, body: {next: {kind: 'file', act: 'add_amp', label: 'add amp Room', can: true}}},
                             {locked: true}),
                R.lockRefusal(false, 'add_amp')];""", AMP_EXITED)
    assert out[0]["addAmp"] == {"rig": "board", "why": None, "options": [
        {"model": "Room.nam", "usable": True, "why": None, "declared": "A room", "label": "Room"},
        {"model": "Slow.nam", "usable": False, "why": "trained at 44100 Hz", "declared": None,
         "label": "Slow (cannot be played here)"}]}
    assert out[0]["ampOn"] is None
    assert out[1]["addAmp"]["rig"] == "board" and out[1]["ampOn"] is None, "Add amp, not Amp on"
    assert out[2]["addAmp"]["why"].startswith("Locked: adding an amp writes the rig's file and restarts the rig")
    assert out[3]["addAmp"]["why"] == "amp/models has no model that can be played here."
    assert out[4]["addAmp"]["why"] == "Reading amp/models…"
    assert out[5]["addAmp"] is None
    assert out[6] == {"path": "/amp/add", "json": {"model": "Room.nam", "rig": "board"}}
    assert out[7]["json"] == {"model": "Room.nam", "rig": "board", "discard": True}
    assert out[8] == {"ok": True, "title": "Amp: Room",
                      "text": "Room added to config/rigs/board.yaml; board restarted with it. Not committed."}
    assert out[9]["title"] == "Amp: Room · No amp" and out[9]["text"].endswith(AMP_EXITED)
    assert out[10] == {"ok": False, "title": "Amp not added: Room", "reason": "board is running with 1 change",
                       "offer": {"label": "Add anyway", "discard": True}}
    assert out[11]["disabled"] is True, "its Undo restarts the rig: held while locked"
    assert out[12] is None


def test_add_amp_gives_a_rig_whose_file_has_none_an_amp_after_restart(browser, save_served):
    """A rig whose file has no `amp:`: its card offers Add amp, behind the
    lock; it shows the models of amp/models, asks "Restart?" for the one
    chosen, and writes `amp:` (NAM, that model, the amp's defaults) into the
    rig's file, then switches the rig into it with the amp (`amp_on`)."""
    from sushi_rig.amp import DEFAULTS
    from ui_fake import nam

    models = save_served.save.root / "amp" / "models"
    models.mkdir(parents=True)
    nam(models / "Room.nam", "Invented Room")
    nam(models / "Slow Tape.nam", "Invented Slow Tape", rate=44100)
    save_served.lifecycle.how["electric_board"] = ("restart", [{"code": "amp", "detail": "the next rig has an amp"}])
    page = save_rack(browser, save_served)
    p = page.page
    card = p.locator(".amp-card")
    expect(card.locator(".amp-none")).to_contain_text("the running rig has no amp")
    button = card.get_by_role("button", name="Add amp")
    expect(button).to_be_disabled()
    expect(button).to_have_attribute("title", re.compile("^Locked: adding an amp"))
    unlock(p)
    expect(button).to_be_enabled()
    button.click()
    picker = card.get_by_role("combobox", name="Amp to add")
    expect(picker.locator("option")).to_have_text(["Choose a model…", "Room", "Slow Tape (cannot be played here)"])
    expect(p.locator(".activity").get_by_role("group", name="Restart?")).to_have_count(0)
    picker.select_option(label="Room")
    confirm = p.locator(".activity").get_by_role("group", name="Restart?")
    expect(confirm.get_by_role("button")).to_have_text(["Yes", "No"])
    assert "amp" not in rig_file(save_served), "nothing until the confirm"
    confirm.get_by_role("button", name="Yes").click()
    expect(p.locator(".activity .notice")).to_contain_text("Amp: Room")
    assert rig_file(save_served)["amp"] == {"plugin": "nam", "model": "amp/models/Room.nam", "parameters": DEFAULTS}
    assert ["switch", "electric_board", {"amp_on": True}] in save_served.lifecycle.calls
    assert page.errors == []
    page.close()


def test_on_stage_the_amp_is_its_model_and_output_level_and_only_unlocked(browser, amp_served):
    page = Watched(browser, amp_served, "/", width=390, height=844)
    p = page.page
    p.wait_for_selector(".card")
    expect(p.locator(".stage-amp")).to_be_hidden()
    lock = p.locator("button.lock")
    lock.click()
    lock.click()
    amp = p.locator(".stage-amp")
    expect(amp.locator(".amp-model")).to_have_text("Clean Room")
    expect(amp.get_by_role("slider")).to_have_count(1)
    output = amp.get_by_role("slider", name="amp Output Lvl")
    expect(output).to_have_attribute("aria-valuetext", "−3.0 dB")
    height = output.evaluate("(e) => e.closest('.fader').getBoundingClientRect().height")
    assert height >= 44, "a thumb's target"
    output.focus()
    p.keyboard.press("ArrowLeft")
    until(lambda: abs(amp_served.amp.carla.values().get("Output Lvl", 0) - -3.2) < 1e-6)
    width = p.evaluate("() => [document.documentElement.scrollWidth, innerWidth]")
    assert width[0] <= width[1], "it fits a phone"
    lock.click()
    expect(p.locator(".stage-amp")).to_be_hidden()
    page.close()


def test_a_model_change_in_flight_is_said_as_the_amp_restarting(blank):
    status = rigjs(blank, """return R.rigStatus({ok: true, body: {rig: {running: true, config_name: 'board'},
        agent: {busy: 'amp_model'}}}, null);""")
    assert status["tone"] == "busy" and status["detail"].startswith("The amp is restarting on another model")


def test_the_updaters_stay_flat_as_the_amp_region_is_rebuilt(browser, amp_served):
    """Picking a model, cancelling, a model list arriving: each rebuilds the
    amp region alone, and each used to add its faders' updaters again to a
    list only a rack rebuild emptied (review)."""
    page = amp_rack(browser, amp_served)
    p = page.page
    lock = p.locator("button.lock")
    lock.click()
    lock.click()
    picker = p.get_by_role("combobox", name="Amp model")
    expect(picker).to_be_enabled()
    # Counted once the chain is drawn with its profiles: the card is drawn
    # before them, and a count taken while the chain still read "Reading the
    # rig…" was {'rack': 0}, against the 18 its rows then held (CI on the
    # string machine's branch, Python 3.11: the rows, not a leak).
    expect(p.locator('.unit[data-unit="overdrive"]')).to_contain_text("GxTubeScreamer · profile")
    first = p.evaluate("() => window.sushiRigUpdaters()")
    assert first["amp"] == 2, "one per fader"
    for _ in range(5):
        picker.select_option("Edge.nam")
        p.locator(".activity").get_by_role("group", name="Restart amp?").get_by_role("button", name="No").click()
        expect(p.locator(".activity").get_by_role("group", name="Restart amp?")).to_have_count(0)
    p.wait_for_timeout(1200)  # a poll or so, to rebuild whatever it would
    assert p.evaluate("() => window.sushiRigUpdaters()") == first
    expect(p.get_by_role("slider", name="amp Output Lvl")).to_have_attribute("aria-valuetext", "−3.0 dB")
    page.close()


def test_a_model_copied_in_while_the_page_is_open_shows_in_the_picker(browser, amp_served):
    from ui_fake import nam

    page = Page.__new__(Page)
    page.page = browser.new_page()
    page.errors = []
    asked = []
    page.page.on("request", lambda r: asked.append(r.url) if r.url.endswith("/amp/models") else None)
    page.page.clock.install()
    page.page.goto(amp_served.url + "/#rack")
    p = page.page
    expect(p.locator(".amp-picker option")).to_have_count(4)
    nam(amp_served.amp.root / "amp" / "models" / "Fresh.nam", "Fresh")
    advance(p, 10)
    assert len(asked) == 1, "not asked on every poll"
    advance(p, 22)
    expect(p.locator(".amp-picker option[value='Fresh.nam']")).to_have_count(1)
    assert len(asked) == 2
    page.close()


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


def test_save_writes_the_running_rigs_file_in_place_and_says_it_is_not_committed(browser, save_served):
    page = save_rack(browser, save_served)
    p = page.page
    save = p.get_by_role("button", name="Save to electric_board")
    # Offered with nothing seen: the agent does not see every change.
    expect(save).to_be_enabled()
    unsaved_count(p, 0)
    expect(save).to_have_attribute("title", re.compile(r"^No unsaved changes seen since"))
    turn_drive_down(p)
    unsaved_count(p, 1)  # ten steps of one knob are one change: netted, as rig.js's unsavedChanges nets them
    expect(save).to_have_attribute("title", re.compile(r"^1 unsaved change made through the agent since"))
    save.click()
    result = p.locator(".activity .save-result.ok")
    expect(result).to_contain_text("Saved electric_board")
    # A few words since #209; what was written and what git says, on hover.
    expect(result).to_have_attribute("title", re.compile(re.escape(
        "Wrote config/rigs/electric_board.yaml in place, keeping its comments.")))
    expect(result).to_have_attribute("title", re.compile(re.escape(
        f"Not committed: changed on top of commit {save_served.save.commit[:7]}. "
        "sushi-rig does not commit: that is yours to do.")))
    assert abs(drive_of(rig_file(save_served)) - 0.52) < 1e-6
    text = (save_served.save.root / "config" / "rigs" / "electric_board.yaml").read_text()
    assert "# the drive: a comment the save keeps" in text
    # The save is the baseline: nothing seen since it.
    unsaved_count(p, 0)
    expect(p.locator(".last-save")).to_have_text(re.compile("^Saved "))
    expect(p.locator(".last-save")).to_have_attribute("title", "config/rigs/electric_board.yaml, not committed when saved")
    page.close()


def test_after_a_save_a_change_is_unsaved_again_and_so_is_an_undo(browser, save_served):
    page = save_rack(browser, save_served)
    p = page.page
    turn_drive_down(p, 1)  # one step, one entry: 0.62 to 0.61
    until(lambda: abs(save_served.rig.info["overdrive"]["Drive"]["value"] - 0.61) < 1e-9)
    p.get_by_role("button", name="Save to electric_board").click()
    unsaved_count(p, 0)
    # A change after the save.
    p.get_by_role("button", name="Bypass overdrive").click()
    unsaved_count(p, 1)
    # Undo it, then undo again. Until #209 the second went past the save to
    # the knob, and the save stood; the one Undo takes the save back first
    # (the file as it was, the knob unsaved again), then the knob.
    undo = p.locator("button.undo")
    expect(undo).to_have_attribute("title", "Undo bypass overdrive")
    undo.click()
    unsaved_count(p, 0)
    expect(undo).to_have_attribute("title", "Undo save electric_board")
    undo.click()
    # The file read once per look: two reads could straddle the write.
    until(lambda: (lambda drive: drive is None or abs(drive - 0.61) > 1e-6)(drive_of(rig_file(save_served))))
    unsaved_count(p, 1)
    expect(undo).to_have_attribute("title", "Undo overdrive Drive")
    undo.click()
    until(lambda: abs(save_served.rig.info["overdrive"]["Drive"]["value"] - 0.62) < 1e-9)
    unsaved_count(p, 0)
    page.close()


def test_save_as_writes_a_new_rig_which_becomes_the_running_one(browser, save_served):
    page = save_rack(browser, save_served)
    p = page.page
    turn_drive_down(p, 5)
    p.get_by_role("button", name="Save as…").click()
    name = p.get_by_label("Name", exact=True)
    name.fill("board-two")
    expect(p.locator(".save-check")).to_have_text("")  # a good name says nothing (#209)
    p.get_by_role("button", name="Save as board-two").click()
    result = p.locator(".activity .save-result.ok")
    expect(result).to_contain_text("Saved as board-two")
    expect(result).to_have_attribute("title", re.compile(re.escape(
        "Wrote config/rigs/board-two.yaml, a new rig, which is now the running rig.")))
    expect(result).to_have_attribute("title", re.compile(re.escape(
        f"Not committed: a new file git does not track yet, on commit {save_served.save.commit[:7]}. "
        "sushi-rig does not commit: that is yours to do.")))
    assert abs(drive_of(rig_file(save_served, "board-two")) - 0.57) < 1e-6
    assert drive_of(rig_file(save_served)) is None, "the source is untouched"
    assert save_served.save.state["rig"] == "config/rigs/board-two.yaml"
    assert save_served.save.compiled == ["board-two"]
    # The page follows: the rig's name, the picker, the next plain save.
    expect(p.locator("h1.rig-name")).to_have_text("board-two")
    expect(p.locator(".rig", has_text="board-two")).to_contain_text("up")
    expect(p.get_by_label("Name", exact=True)).to_have_count(0)
    turn_drive_down(p, 1)
    p.get_by_role("button", name="Save to board-two").click()
    expect(p.locator(".activity .save-result.ok")).to_have_attribute("title", re.compile("^Wrote config/rigs/board-two.yaml in place"))
    page.close()


def test_a_name_the_rule_refuses_is_said_before_sending_and_a_taken_one_by_the_agent(browser, save_served):
    hall = save_served.save.root / "config" / "rigs" / "hall.yaml"
    hall.write_text("# another rig\n")
    page = save_rack(browser, save_served)
    p = page.page
    p.get_by_role("button", name="Save as…").click()
    name = p.get_by_label("Name", exact=True)
    name.fill("Board Two")
    expect(p.locator(".save-check.bad")).to_have_attribute("title", re.compile(re.escape("lowercase letters, digits, '-' and '_'")))
    expect(p.locator(".save-as button[type=submit]")).to_be_disabled()
    name.fill("hall")
    p.get_by_role("button", name="Save as hall").click()
    refused = p.locator(".activity .save-result.refused")
    expect(refused).to_contain_text("Not saved as hall")
    expect(refused.locator(".said")).to_have_text("a rig called hall already exists")
    expect(refused).to_have_attribute("title", re.compile(re.escape("a rig called hall already exists (config/rigs/hall.yaml)")))
    assert hall.read_text() == "# another rig\n"
    assert save_served.save.state["rig"] == "config/rigs/electric_board.yaml"
    expect(p.get_by_label("Name", exact=True)).to_have_value("hall"), "the form stays, to choose another"
    page.close()


def test_a_refusal_from_the_agent_is_shown_with_its_reason(browser, save_served):
    """What the page cannot know ahead: a chain changed live (a plugin
    removed), which the agent refuses with why."""
    save_served.rig.chains["board"].remove("delay")
    page = save_rack(browser, save_served)
    p = page.page
    p.get_by_role("button", name="Save to electric_board").click()
    refused = p.locator(".activity .save-result.refused")
    expect(refused).to_contain_text("Not saved")
    expect(refused).to_have_attribute("title", re.compile(re.escape("the running rig lacks delay (on board), which electric_board has")))
    assert drive_of(rig_file(save_served)) is None
    page.close()


def test_the_stage_has_no_save(browser, save_served):
    page = Watched(browser, save_served, "/", width=390, height=844)
    page.page.wait_for_selector(".card")
    expect(page.page.locator(".save")).to_have_count(0)
    expect(page.page.get_by_role("button", name=re.compile("^Save"))).to_have_count(0)
    page.close()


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


def test_what_is_typed_is_what_differs_from_the_default_the_field_showed(blank):
    """#134: the field starts as the agent's default, so only text that is
    not it counts as the player's, and an emptied field is theirs no more."""
    typed = rigjs(blank, """
      const d = "electric_board-2026-11-12-take-03";
      return [R.takeTyped(d, d), R.takeTyped("", d), R.takeTyped("   ", d), R.takeTyped(` ${d} `, d),
              R.takeTyped("riff", d), R.takeTyped(d + "-solo", d), R.takeTyped("electric_board-2026-11-12-take-0", d),
              R.takeTyped(" riff ", d), R.takeTyped("riff", null), R.takeTyped("", null), R.takeTyped(undefined, d)];
    """)
    assert typed == ["", "", "", "", "riff", "electric_board-2026-11-12-take-03-solo",
                     "electric_board-2026-11-12-take-0", " riff ", "riff", "", ""]
    # Only what was typed is sent: an untouched field sends no name, and the agent names the take.
    assert rigjs(blank, 'return R.recordCall(R.takeTyped("x-take-03", "x-take-03"));') == {
        "path": "/record/start", "json": {}}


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
    page.page.goto(served.url + "/#stage")
    return page


def test_record_and_stop_are_one_tap_each_and_work_locked(browser, record_served):
    page = stage_page(browser, record_served)
    p = page.page
    expect(p.locator("button.lock")).to_have_text("Locked")
    bar = p.locator(".record-bar")
    expect(bar.locator("h2")).to_have_text("Record")
    expect(bar.locator(".record-stems")).to_have_text(
        "5 stems: board.wav, board-dry.wav, vocal.wav, vocal-dry.wav, master.wav")
    expect(p.get_by_role("button", name="Stop", exact=True)).to_be_disabled()
    p.get_by_label("Take name").fill("riff-idea")
    p.get_by_role("button", name="Record", exact=True).click()
    expect(bar).to_have_class(re.compile(r"\brecording\b"))
    expect(bar.locator("h2")).to_have_text("Recording")
    expect(bar.locator(".take-now .v")).to_have_text("riff-idea")
    expect(p.get_by_role("button", name="Record", exact=True)).to_be_disabled()
    # No confirm: one tap stops it.
    p.get_by_role("button", name="Stop", exact=True).click()
    result = p.locator(".activity .record-result")
    expect(result).to_contain_text("Recorded riff-idea")
    expect(result).to_have_attribute("title", re.compile("Whole · 5 stems · nothing lost"))
    expect(bar.locator("h2")).to_have_text("Record")
    take = record_served.recorder.takes / "riff-idea"
    assert __import__("sushi_rig.take", fromlist=["check_take"]).check_take(
        __import__("sushi_rig.take", fromlist=["load_take"]).load_take(take)) == []
    page.close()


def test_the_elapsed_time_ticks_and_follows_the_recorders_clock(browser, record_served):
    page = stage_page(browser, record_served, clock=True)
    p = page.page
    clock = record_served.recorder.clock
    p.get_by_role("button", name="Record", exact=True).click()
    elapsed = p.locator(".record-elapsed")
    expect(elapsed).to_have_text("0:00")
    for _ in range(5):  # the recorder's clock and the page's, a second at a time
        clock.advance(1)
        p.clock.run_for(1000)
        p.wait_for_timeout(120)
    expect(elapsed).to_have_text("0:05")
    # The recorder's clock is the truth: a poll brings the page to it.
    clock.advance(60)
    p.clock.run_for(1000)
    p.wait_for_timeout(150)
    expect(elapsed).to_have_text("1:05")
    # With no answer coming (the recorder slow, the network gone), the page
    # counts on from the last one by its own clock.
    held = []
    p.route("**/record", lambda route: held.append(route))
    for _ in range(3):
        p.clock.run_for(1000)
        p.wait_for_timeout(50)
    expect(elapsed).to_have_text("1:08")
    assert held, "the polls were held"
    page.close()


def test_a_page_opened_mid_take_shows_it_running(browser, record_served):
    first = stage_page(browser, record_served)
    first.page.get_by_role("button", name="Record", exact=True).click()
    expect(first.page.locator(".record-bar h2")).to_have_text("Recording")
    second = stage_page(browser, record_served)
    expect(second.page.locator(".record-bar .take-now .v")).to_have_text(FIRST)
    expect(second.page.get_by_role("button", name="Record", exact=True)).to_be_disabled()
    second.page.get_by_role("button", name="Stop", exact=True).click()
    expect(first.page.locator(".record-bar h2")).to_have_text("Record", timeout=5000)
    first.close()
    second.close()


def test_a_name_the_rule_refuses_is_said_before_sending_and_a_reused_one_warns(browser, record_served):
    page = stage_page(browser, record_served)
    p = page.page
    name = p.get_by_label("Take name")
    name.fill("Riff Idea")
    expect(p.locator("#take-note")).to_have_class(re.compile(r"\bbad\b"))
    expect(p.locator("#take-note")).to_have_attribute("title", re.compile("lowercase letters, digits"))
    expect(p.get_by_role("button", name="Record", exact=True)).to_be_disabled()
    name.fill("riff")
    p.get_by_role("button", name="Record", exact=True).click()
    p.get_by_role("button", name="Stop", exact=True).click()
    expect(p.locator(".activity .record-result")).to_contain_text("Recorded riff")
    p.get_by_label("Take name").fill("riff")
    expect(p.locator("#take-note")).to_have_text("Replaces riff")
    expect(p.locator("#take-note")).to_have_attribute("title", "Will replace the earlier riff, which moves to _archive/riff/.")
    p.get_by_role("button", name="Record", exact=True).click()
    expect(p.locator(".activity .record-result")).to_contain_text("Recording riff")
    expect(p.locator(".activity .record-result")).to_have_attribute("title", re.compile(re.escape("the earlier riff is in _archive/riff/")))
    p.get_by_role("button", name="Stop", exact=True).click()
    assert (record_served.recorder.takes / "_archive" / "riff").is_dir()
    page.close()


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


def a_take_from_elsewhere(served):
    """An unnamed take recorded and stopped by another page; its name."""
    name = post(served, "/record/start", {})["name"]
    post(served, "/record/stop", {})
    return name


def test_the_take_name_is_prefilled_with_the_agents_default_which_record_uses(browser, record_served):
    """The bar shows the name before Record is pressed; untouched, Record
    uses it; after the take the field refills with the next number."""
    page = stage_page(browser, record_served)
    p = page.page
    bar = p.locator(".record-bar")
    name = p.get_by_label("Take name")
    expect(name).to_have_value(FIRST)
    expect(name).to_be_editable()
    expect(p.locator("#take-note")).to_have_text("")
    sent = []
    p.on("request", lambda r: sent.append(r.post_data) if r.url.endswith("/record/start") else None)
    p.get_by_role("button", name="Record", exact=True).click()
    expect(bar.locator(".take-now .v")).to_have_text(FIRST)
    assert sent == ["{}"], "an untouched field sends no name: the agent names the take, by its count then"
    p.get_by_role("button", name="Stop", exact=True).click()
    expect(p.locator(".activity .record-result")).to_contain_text(f"Recorded {FIRST}")
    expect(p.get_by_label("Take name")).to_have_value(SECOND)
    assert (record_served.recorder.takes / FIRST / "take.yaml").is_file()
    # And the next one, with Enter in the untouched field.
    p.get_by_label("Take name").press("Enter")
    expect(bar.locator(".take-now .v")).to_have_text(SECOND)
    p.get_by_role("button", name="Stop", exact=True).click()
    expect(p.get_by_label("Take name")).to_have_value("electric_board-2026-11-12-take-03")
    page.close()


def test_an_untouched_field_follows_the_agent_through_midnight_and_a_rig_switch(browser, record_served):
    page = stage_page(browser, record_served)
    name = page.page.get_by_label("Take name")
    expect(name).to_have_value(FIRST)
    record_served.agent.take_clock = lambda: datetime(2026, 11, 13, 0, 0, 1)
    expect(name).to_have_value("electric_board-2026-11-13-take-01")
    switch_to(record_served, "acoustic")
    expect(name).to_have_value("acoustic-2026-11-13-take-01")
    page.close()


def name_selection(page):
    """`[start, end, length, focused]` of the take name field."""
    return page.evaluate("""() => {
      const i = document.querySelector('input[name="take-name"]');
      return [i.selectionStart, i.selectionEnd, i.value.length, document.activeElement === i];
    }""")


@pytest.mark.parametrize("held_ms", [0, 250])
def test_a_press_into_the_untouched_field_leaves_the_default_selected_once_released(browser, record_served, held_ms):
    """Press, release, then look: the sequence in which WebKit undoes a
    selection made in the focus event, so that the first key lands inside the
    default. Shown in Chromium only (none other is installed here): whether
    it holds on a phone is for the phone to say. The press is held as a
    finger is, and not at all, since the selection is made after the focus
    and again at the release."""
    page = stage_page(browser, record_served)
    p = page.page
    name = p.get_by_label("Take name")
    expect(name).to_have_value(FIRST)
    box = name.bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    p.mouse.move(x, y)
    p.mouse.down()
    p.wait_for_timeout(held_ms)
    p.mouse.up()
    p.wait_for_timeout(100)
    assert name_selection(p) == [0, len(FIRST), len(FIRST), True]
    # A second press places a caret, as anywhere: only entering the field selects.
    p.mouse.down()
    p.mouse.up()
    p.wait_for_timeout(100)
    start, end, _, focused = name_selection(p)
    assert start == end and focused, "a caret, not the whole name"
    name.press("End")
    p.keyboard.type("-solo")
    expect(name).to_have_value(FIRST + "-solo")
    page.close()


def test_a_new_default_keeps_the_caret_the_player_placed(browser, record_served):
    """The caret is put after the default, to add to it, and before a key is
    pressed the default changes (midnight; a take finished elsewhere) and the
    field is rebuilt. The rebuild used to give the focus back as a first
    focus does, selecting the name whole, and the keys replaced it."""
    page = stage_page(browser, record_served)
    p = page.page
    name = p.get_by_label("Take name")
    expect(name).to_have_value(FIRST)
    name.click()
    name.press("End")
    assert name_selection(p) == [len(FIRST), len(FIRST), len(FIRST), True]
    record_served.agent.take_clock = lambda: datetime(2026, 11, 13, 0, 0, 1)
    tomorrow = "electric_board-2026-11-13-take-01"
    expect(name).to_have_value(tomorrow)
    assert name_selection(p) == [len(tomorrow), len(tomorrow), len(tomorrow), True], "the caret is where it was"
    p.keyboard.type("-solo")
    expect(name).to_have_value(tomorrow + "-solo")
    page.close()


def test_a_default_selected_whole_stays_selected_whole_when_a_longer_one_replaces_it(browser, record_served):
    """Entered and not yet typed in: the next key is still to replace the
    name, all of it, though the new default is a character longer."""
    takes = record_served.recorder.takes
    (takes / "electric_board-2026-11-12-take-98").mkdir(parents=True)
    page = stage_page(browser, record_served)
    p = page.page
    name = p.get_by_label("Take name")
    expect(name).to_have_value("electric_board-2026-11-12-take-99")
    name.click()
    p.wait_for_timeout(100)
    assert name_selection(p) == [0, 33, 33, True]
    (takes / "electric_board-2026-11-12-take-99").mkdir()
    expect(name).to_have_value("electric_board-2026-11-12-take-100")
    assert name_selection(p) == [0, 34, 34, True]
    p.keyboard.type("riff")
    expect(name).to_have_value("riff")
    page.close()


def test_typing_replaces_the_default_and_what_is_typed_is_kept_until_it_is_used(browser, record_served):
    """Typed over, the name is the player's: a poll, a take finished on
    another page and a rig switch each bring a new default, and none of them
    touches the field. Recording with the name uses it up."""
    page = stage_page(browser, record_served)
    p = page.page
    bar = p.locator(".record-bar")
    name = p.get_by_label("Take name")
    expect(name).to_have_value(FIRST)
    name.click()
    p.keyboard.type("riff")
    expect(name).to_have_value("riff")  # the default was selected, so typing replaced it whole
    p.wait_for_timeout(2200)  # two polls and more
    expect(name).to_have_value("riff")
    switch_to(record_served, "acoustic")
    # The placeholder is the default as the agent now has it: the page has
    # read the new one, and left the field alone.
    expect(name).to_have_attribute("placeholder", "acoustic-2026-11-12-take-01")
    expect(name).to_have_value("riff")
    expect(name).to_be_focused()
    p.keyboard.type("-idea")  # and typing goes on where it was, in a field that poll rebuilt
    expect(name).to_have_value("riff-idea")
    assert a_take_from_elsewhere(record_served) == "acoustic-2026-11-12-take-01"
    expect(name).to_have_attribute("placeholder", "acoustic-2026-11-12-take-02")
    expect(name).to_have_value("riff-idea")
    p.get_by_role("button", name="Record", exact=True).click()
    expect(bar.locator(".take-now .v")).to_have_text("riff-idea")
    p.get_by_role("button", name="Stop", exact=True).click()
    expect(p.locator(".activity .record-result")).to_contain_text("Recorded riff-idea")
    expect(p.get_by_label("Take name")).to_have_value("acoustic-2026-11-12-take-02")
    assert (record_served.recorder.takes / "riff-idea" / "take.yaml").is_file()
    page.close()


def test_an_emptied_field_goes_back_to_the_default(browser, record_served):
    """Cleared, the name is the agent's again. While the field is held open
    and empty the default is its placeholder, so nothing is put under the
    caret; left empty, it shows the default as it does untouched."""
    page = stage_page(browser, record_served)
    p = page.page
    name = p.get_by_label("Take name")
    name.fill("riff")
    name.fill("")
    expect(name).to_have_value("")
    expect(name).to_have_attribute("placeholder", FIRST)
    expect(name).to_be_focused()
    expect(p.get_by_role("button", name="Record", exact=True)).to_be_enabled()
    # A new default while the field is held empty (midnight, here): shown as
    # the placeholder, and not written under the caret.
    record_served.agent.take_clock = lambda: datetime(2026, 11, 13, 0, 0, 1)
    tomorrow = "electric_board-2026-11-13-take-01"
    expect(name).to_have_attribute("placeholder", tomorrow)
    expect(name).to_have_value("")
    expect(name).to_be_focused()
    name.blur()
    expect(name).to_have_value(tomorrow)
    # Untouched again, so it follows the agent, and Record uses it.
    assert a_take_from_elsewhere(record_served) == tomorrow
    expect(p.get_by_label("Take name")).to_have_value("electric_board-2026-11-13-take-02")
    p.get_by_role("button", name="Record", exact=True).click()
    expect(p.locator(".record-bar .take-now .v")).to_have_text("electric_board-2026-11-13-take-02")
    p.get_by_role("button", name="Stop", exact=True).click()
    page.close()


def test_two_pages_show_the_same_next_name_and_each_gets_a_take_of_its_own(browser, record_served):
    first = stage_page(browser, record_served)
    second = stage_page(browser, record_served)
    for page in (first, second):
        expect(page.page.get_by_label("Take name")).to_have_value(FIRST)
    first.page.get_by_role("button", name="Record", exact=True).click()
    expect(second.page.locator(".record-bar .take-now .v")).to_have_text(FIRST)
    first.page.get_by_role("button", name="Stop", exact=True).click()
    for page in (first, second):
        expect(page.page.get_by_label("Take name")).to_have_value(SECOND)
    # Both press Record on the name both show. The second page's polls are
    # held from here, so it still shows that name when it is pressed: it gets
    # the next number, and no take is replaced.
    held = []
    second.page.route("**/record", lambda route: held.append(route))
    second.page.wait_for_timeout(300)  # a poll already out has answered
    first.page.get_by_role("button", name="Record", exact=True).click()
    expect(first.page.locator(".record-bar .take-now .v")).to_have_text(SECOND)
    first.page.get_by_role("button", name="Stop", exact=True).click()
    expect(first.page.locator(".activity .record-result")).to_contain_text(f"Recorded {SECOND}")
    second.page.wait_for_timeout(1500)  # a poll and more
    assert held, "the second page has asked since, and has not been answered"
    expect(second.page.get_by_label("Take name")).to_have_value(SECOND)
    second.page.get_by_role("button", name="Record", exact=True).click()
    third = "electric_board-2026-11-12-take-03"
    expect(second.page.locator(".record-bar .take-now .v")).to_have_text(third)
    second.page.get_by_role("button", name="Stop", exact=True).click()
    expect(second.page.locator(".activity .record-result")).to_contain_text(f"Recorded {third}")
    takes = record_served.recorder.takes
    assert sorted(entry.name for entry in takes.iterdir()) == [FIRST, SECOND, third], "three takes, none archived"
    first.close()
    second.close()


# -- a default name is all there to read, its number too, however narrow the field --

# The reported case (a 14-character rig, on a phone), the owner's longest
# kind of rig name, the longest a rig's name is in a default (a 43-character
# stem: 62 in all with a two-digit number, and 64, the name rule's limit, from
# its thousandth take of a day), and one short enough for any field.
LONGEST_RIG = "a-rig-with-a-name-as-long-as-the-rule-for-names-allows-one-to-be"
LONGEST = "a-rig-with-a-name-as-long-as-the-rule-for-n-2026-11-12-take-01"
RIGS_BY_LENGTH = ["clean", "electric_board", "hard-feelings-record", LONGEST_RIG]


def seen_in(page, selector, within):
    """Where the text of `selector` ends on the page: its text, and whether
    its last two characters (a default name's number) are drawn, inside the
    element, inside `within` and inside the window's width."""
    return page.evaluate("""([selector, within]) => {
      const el = document.querySelector(selector);
      const node = [...el.childNodes].find((n) => n.nodeType === Node.TEXT_NODE);
      if (!node || node.length < 2) return {text: el.textContent, shown: false};
      const range = document.createRange();
      range.setStart(node, node.length - 2);
      range.setEnd(node, node.length);
      const r = range.getBoundingClientRect(), own = el.getBoundingClientRect();
      const box = el.closest(within).getBoundingClientRect();
      const inside = (o) => r.left >= o.left - 0.5 && r.right <= o.right + 0.5 && r.top >= o.top - 0.5 && r.bottom <= o.bottom + 0.5;
      return {text: el.textContent, shown: r.width > 0 && r.height > 0 && inside(own) && inside(box)
        && r.left >= 0 && r.right <= innerWidth && getComputedStyle(el).visibility === "visible"};
    }""", [selector, within])


def no_sideways_scroll(page):
    width = page.evaluate("() => [document.documentElement.scrollWidth, innerWidth]")
    assert width[0] <= width[1], width


def field_and_line(page):
    """The name field's text, whether the field shows all of it, and the
    line under it."""
    return page.evaluate("""() => {
      const i = document.querySelector('input[name="take-name"]'), w = document.querySelector(".take-whole");
      return {value: i.value, fits: i.scrollWidth <= i.clientWidth, line: w.textContent,
              lineShown: getComputedStyle(w).display !== "none", size: parseFloat(getComputedStyle(i).fontSize)};
    }""")


@pytest.mark.parametrize("width, height", [(390, 844), (1280, 900)])
def test_the_take_number_is_always_on_the_page_whatever_the_rigs_name(browser, record_served, width, height):
    """At phone width the stage's field holds about 31 characters and cut a
    default name at its end, so `electric_board-2026-11-14-take-` had lost
    the one part that changes. A name the field cannot show whole is on a
    line under it, wrapped, and one it can show has no such line. The stage
    is 520 px at most, so the longest default is cut on a desktop too."""
    from sushi_rig.take import default_name

    page = Page(browser, record_served.url + "/#stage", width=width, height=height)
    p = page.page
    name = p.get_by_label("Take name")
    cut = []
    for rig in RIGS_BY_LENGTH:
        switch_to(record_served, rig)
        default = default_name(rig, TAKE_DAY, [])
        expect(name).to_have_value(default)
        shown = field_and_line(p)
        assert shown["size"] >= 16, "under 16 px a phone's browser zooms the page when the field is entered"
        if shown["fits"]:
            assert (shown["line"], shown["lineShown"]) == ("", False), "a name the field shows is not said twice"
        else:
            cut.append(rig)
            assert shown["line"] == default and shown["lineShown"]
            assert seen_in(p, ".take-whole", ".record-bar") == {"text": default, "shown": True}, (rig, width)
        no_sideways_scroll(p)
    assert default == LONGEST and len(LONGEST) == 62
    # No field here is wide enough for the longest, nor so narrow as to cut the shortest.
    assert LONGEST_RIG in cut and "clean" not in cut
    if width == 390:
        assert cut == RIGS_BY_LENGTH[1:], "what the phone cut before: every default but a short rig's"
    # The longest name there can be: 64 characters, the name rule's limit,
    # which a default reaches at that rig's thousandth take of the day.
    thousandth = LONGEST[:-2] + "1000"
    assert len(thousandth) == 64
    (record_served.recorder.takes / (LONGEST[:-2] + "999")).mkdir(parents=True)
    expect(name).to_have_value(thousandth)
    assert seen_in(p, ".take-whole", ".record-bar") == {"text": thousandth, "shown": True}
    no_sideways_scroll(p)
    (record_served.recorder.takes / (LONGEST[:-2] + "999")).rmdir()
    expect(name).to_have_value(LONGEST)
    # Recording, and recorded: the name is whole there too, and nothing scrolls sideways.
    p.get_by_role("button", name="Record", exact=True).click()
    expect(p.locator(".record-bar .take-now .v")).to_have_text(LONGEST)
    assert seen_in(p, ".record-bar .take-now .v", ".record-bar")["shown"]
    no_sideways_scroll(p)
    p.get_by_role("button", name="Stop", exact=True).click()
    expect(p.locator(".activity .record-result strong")).to_have_text(f"Recorded {LONGEST}")
    assert seen_in(p, ".activity .record-result strong", ".activity")["shown"]
    expect(name).to_have_value(LONGEST[:-2] + "02")
    expect(p.locator(".take-whole")).to_have_text(LONGEST[:-2] + "02")
    assert seen_in(p, ".take-whole", ".record-bar")["shown"]
    no_sideways_scroll(p)
    page.close()


def test_the_line_under_the_field_follows_what_is_typed_and_the_field_is_left_alone(browser, record_served):
    """The line is of whatever the field holds and cannot show: a long name
    typed is on it key by key, and a short one needs none. Nothing of the
    field's own is touched: its text, its caret and where it has scrolled to
    are the browser's, as they were."""
    page = stage_page(browser, record_served)
    p = page.page
    name = p.get_by_label("Take name")
    expect(name).to_have_value(FIRST)
    expect(p.locator(".take-whole")).to_have_text(FIRST)
    name.click()
    p.keyboard.type("riff")
    expect(p.locator(".take-whole")).to_have_text("")
    assert not field_and_line(p)["lineShown"]
    p.keyboard.type("-with-a-name-far-too-long-for-the-field-to-show")
    typed = "riff-with-a-name-far-too-long-for-the-field-to-show"
    expect(name).to_have_value(typed)
    expect(p.locator(".take-whole")).to_have_text(typed)
    assert seen_in(p, ".take-whole", ".record-bar")["shown"]
    assert name_selection(p) == [len(typed), len(typed), len(typed), True], "the caret is where typing left it"
    no_sideways_scroll(p)
    # Cleared: the name Record would use is the default again, which the
    # placeholder shows cut, so the line has it already; leaving the field
    # puts it in the field and changes nothing else.
    name.fill("")
    expect(name).to_have_attribute("placeholder", FIRST)
    expect(p.locator(".take-whole")).to_have_text(FIRST)
    assert seen_in(p, ".take-whole", ".record-bar")["shown"]
    name.blur()
    expect(name).to_have_value(FIRST)
    expect(p.locator(".take-whole")).to_have_text(FIRST)
    page.close()


def press_and_release(page, button, edge):
    """A press on `button` four pixels inside its top or bottom edge, then
    the release. Where the button was before the press, and while it was
    held."""
    before = button.bounding_box()
    y = before["y"] + 4 if edge == "top" else before["y"] + before["height"] - 4
    page.mouse.move(before["x"] + before["width"] / 2, y)
    page.mouse.down()
    held = button.bounding_box()
    page.mouse.up()
    return before, held


# What the name field may hold, and be holding the focus with, when Record is
# pressed: how to get it there, and the take that must start.
FIELD_STATES = [
    ("entered and not typed in", lambda name: name.click(), re.compile(r"^electric_board-2026-11-12-take-\d\d$")),
    ("a short name typed", lambda name: name.fill("riff"), "riff"),
    ("a name typed that the field cuts", lambda name: name.fill("a-name-typed-that-is-far-too-long-for-the-field"),
     "a-name-typed-that-is-far-too-long-for-the-field"),
    ("emptied", lambda name: (name.fill("riff"), name.fill("")), re.compile(r"^electric_board-2026-11-12-take-\d\d$")),
    ("only spaces", lambda name: name.fill("   "), re.compile(r"^electric_board-2026-11-12-take-\d\d$")),
    ("a name a take already has", lambda name: name.fill("riff"), "riff"),
]


@pytest.mark.parametrize("edge", ["top", "bottom"])
def test_record_and_stop_do_not_move_between_a_press_and_its_release(browser, record_served, edge):
    """Pressing Record takes the focus from the name field, and what the
    field does on losing it must move nothing: a press that lands on Record
    and a release that misses it starts no take. It did miss. With the field
    emptied there was no line under it; the press blurred the field, the
    default came back and its line with it, and Record was 26 px lower at the
    release, so the top 26 px of the button did nothing. Each state the field
    can be left in, at a phone's width, pressed four pixels inside the
    button's top edge or its bottom one; then Stop, the same way."""
    page = stage_page(browser, record_served)
    p = page.page
    bar = p.locator(".record-bar")
    name = p.get_by_label("Take name")
    record = p.get_by_role("button", name="Record", exact=True)
    stop = p.get_by_role("button", name="Stop", exact=True)
    for state, reach, take in FIELD_STATES:
        expect(name).to_have_value(re.compile(r"-take-\d\d$"))
        reach(name)
        expect(name).to_be_focused()
        if state == "a name a take already has":
            expect(p.locator("#take-note")).to_have_text("Replaces riff")
            expect(p.locator("#take-note")).to_have_attribute("title", "Will replace the earlier riff, which moves to _archive/riff/.")
        before, held = press_and_release(p, record, edge)
        assert held == before, f"Record moved under the press with the field {state}"
        expect(bar).to_have_class(re.compile(r"\brecording\b"))
        expect(bar.locator(".take-now .v")).to_have_text(take)
        before, held = press_and_release(p, stop, edge)
        assert held == before, f"Stop moved under the press after {state}"
        expect(bar).not_to_have_class(re.compile(r"\brecording\b"))
        expect(p.locator(".activity .record-result")).to_contain_text("Recorded")
    assert (record_served.recorder.takes / "_archive" / "riff").is_dir(), "the name typed twice replaced, as a typed name does"
    page.close()


# How the measure of a name's width can fail, as a script run before the
# page's own. The first is what took the stage down when a canvas did the
# measuring; the rest are the ruler in the page (`nameCut`) failing.
MEASURE_FAILS = {
    "no 2D context": "HTMLCanvasElement.prototype.getContext = () => null;",
    "the ruler throws": """
        const real = Element.prototype.getBoundingClientRect;
        Element.prototype.getBoundingClientRect = function () {
          if (this.parentElement && this.parentElement.classList.contains("take-rule")) throw new Error("no measure (test)");
          return real.call(this);
        };""",
    "the ruler has no width": """
        const real = Element.prototype.getBoundingClientRect;
        Element.prototype.getBoundingClientRect = function () {
          if (this.parentElement && this.parentElement.classList.contains("take-rule")) return new DOMRect(0, 0, 0, 0);
          return real.call(this);
        };""",
    "there is no ruler": """
        const real = Element.prototype.querySelector;
        Element.prototype.querySelector = function (selector) {
          return selector === ".take-rule span" ? null : real.call(this, selector);
        };""",
}


@pytest.mark.parametrize("how", list(MEASURE_FAILS))
def test_a_measure_that_cannot_be_made_shows_the_line_and_never_takes_the_page_down(browser, record_served, how):
    """With no 2D context the canvas that once measured the name threw from
    inside the draw, and the stage was replaced by "The page failed to draw
    the rig" at every poll. The measure is in the page's layout now; when it
    cannot be made it says the name is cut, since the name said twice costs
    nothing and the take's number off the page is the defect."""
    page = Watched.__new__(Watched)
    page.asked, page.console, page.errors = [], [], []
    page.page = p = browser.new_page(viewport={"width": 390, "height": 844})
    p.on("pageerror", lambda error: page.errors.append(str(error)))
    p.add_init_script(MEASURE_FAILS[how])
    p.goto(record_served.url + "/#stage")
    name = p.get_by_label("Take name")
    expect(name).to_have_value(FIRST)
    expect(p.locator(".take-whole")).to_have_text(FIRST)
    assert seen_in(p, ".take-whole", ".record-bar")["shown"]
    p.wait_for_timeout(1300)  # a poll's draw too
    expect(p.get_by_text("The page failed to draw the rig")).to_have_count(0)
    # Wide enough for the name: only a measure that was made may say so. The
    # line is drawn again with the bar, at the next poll, so that is waited for.
    p.set_viewport_size({"width": 1280, "height": 900})
    p.wait_for_timeout(1300)
    assert field_and_line(p)["fits"]
    expect(p.locator(".take-whole")).to_have_text("" if how == "no 2D context" else FIRST)
    no_sideways_scroll(p)
    p.get_by_role("button", name="Record", exact=True).click()
    expect(p.locator(".record-bar .take-now .v")).to_have_text(FIRST)
    p.get_by_role("button", name="Stop", exact=True).click()
    expect(p.locator(".activity .record-result")).to_contain_text(f"Recorded {FIRST}")
    page.close()


def test_text_the_browser_enlarges_past_its_computed_size_is_measured_as_it_is_drawn(browser, record_served):
    """A phone's font scale, or a browser's text-only zoom, draws the field's
    text larger than the size the page's script can read: a measure made at
    the computed 16 px (a canvas's) says a name fits that the field cuts, and
    the line is gone again. The ruler is laid out by the browser, so it is
    enlarged with the field.

    Emulated, since Chromium has no text-only zoom to switch on: a context
    that emulates a phone (`is_mobile`, which turns on Chromium's text
    autosizing), `text-size-adjust: 150%` on the field's and the ruler's one
    rule, and `getComputedStyle` made to answer 16px for the field's font
    size as a browser with text-only zoom does (Chromium itself answers
    24px). Not run on the browsers that have the setting."""
    context = browser.new_context(viewport={"width": 520, "height": 900}, is_mobile=True)
    p = context.new_page()
    errors = []
    p.on("pageerror", lambda error: errors.append(str(error)))
    p.add_init_script("""
      const real = window.getComputedStyle;
      window.getComputedStyle = function (element, ...rest) {
        const style = real.call(window, element, ...rest);
        if (!(element instanceof HTMLInputElement) || element.name !== "take-name") return style;
        return new Proxy(style, {get(target, key) {
          if (key === "fontSize") return "16px";
          const value = Reflect.get(target, key);
          return typeof value === "function" ? value.bind(target) : value;
        }});
      };""")
    p.goto(record_served.url + "/#stage")
    name = p.get_by_label("Take name")
    expect(name).to_have_value(FIRST)
    p.wait_for_timeout(200)
    before = field_and_line(p)
    assert before["fits"] and (before["line"], before["lineShown"]) == ("", False), "at 520 px the name fits"
    ruler = "() => document.querySelector('.take-rule span').getBoundingClientRect().width"
    narrow = p.evaluate(ruler)
    p.add_style_tag(content=".take-name input, .take-rule span { text-size-adjust: 150%; -webkit-text-size-adjust: 150%; }")
    expect(p.locator(".take-whole")).to_have_text(FIRST)
    after = field_and_line(p)
    assert after["size"] == 16, "what a script reads of the field's type has not changed"
    assert not after["fits"] and p.evaluate(ruler) > narrow * 1.4, "what is drawn has, and the ruler with it"
    assert seen_in(p, ".take-whole", ".record-bar") == {"text": FIRST, "shown": True}
    no_sideways_scroll(p)
    # An emptied field has only the ruler to go by: the line stays, so Record does not move.
    name.fill("riff")
    name.fill("")
    expect(p.locator(".take-whole")).to_have_text(FIRST)
    context.close()
    assert errors == []


@pytest.mark.parametrize("change, said", [
    (lambda s: s.save.state.update(rig=None), "was started from a v1 config"),
    (lambda s: setattr(s.recorder.link, "down", "no recorder is listening (test)"), "the recorder is not answering"),
])
def test_why_recording_is_off_is_said_on_the_bar(browser, record_served, change, said):
    change(record_served)
    page = stage_page(browser, record_served)
    bar = page.page.locator(".record-bar")
    expect(bar.locator("h2")).to_have_text("Recording is off")
    expect(bar.locator(".record-note")).to_have_attribute("title", re.compile(re.escape(said)))
    expect(page.page.get_by_role("button", name="Record", exact=True)).to_be_disabled()
    expect(page.page.get_by_role("button", name="Stop", exact=True)).to_be_disabled()
    page.close()


def test_a_take_the_agent_refuses_shows_its_reason(browser, record_served):
    from ui_fake import Pushing

    page = stage_page(browser, record_served)
    p = page.page
    Pushing.refuse = RuntimeError("no such port (test)")
    p.get_by_role("button", name="Record", exact=True).click()
    refused = p.locator(".activity .record-result.refused")
    expect(refused).to_contain_text("Not recording")
    expect(refused).to_have_attribute("title", re.compile(re.escape("the capture engine did not start: no such port (test)")))
    expect(p.locator(".record-bar h2")).to_have_text("Record")
    page.close()


def test_the_stage_with_the_record_bar_still_fits_a_phone(browser, record_served):
    page = stage_page(browser, record_served)
    p = page.page
    p.get_by_role("button", name="Record", exact=True).click()
    expect(p.locator(".record-bar h2")).to_have_text("Recording")
    width = p.evaluate("() => [document.documentElement.scrollWidth, innerWidth]")
    assert width[0] <= width[1]
    sizes = p.evaluate("""() => [...document.querySelectorAll('.record-bar button')]
      .map((e) => [e.textContent.trim(), e.getBoundingClientRect().width, e.getBoundingClientRect().height])""")
    assert all(w >= 44 and hgt >= 44 for _, w, hgt in sizes), sizes
    assert [s for s in sizes if s[0] in ("Record", "Stop")] and all(hgt >= 64 for t, _, hgt in sizes if t in ("Record", "Stop"))
    p.get_by_role("button", name="Stop", exact=True).click()
    page.close()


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


def new_rig_page(browser, served):
    page = Watched(browser, served, "/#rack")
    page.page.wait_for_selector(".unit")
    page.page.get_by_role("link", name="New rig…").click()
    expect(page.page.locator("h1.rig-name")).to_have_text("New rig")
    expect(page.page.get_by_label("Channel 1 input")).to_have_value("guitar-in")
    return page


def test_a_new_rig_is_made_from_the_pickers_screen_and_offered_to_switch_to(browser, files_served):
    page = new_rig_page(browser, files_served)
    p = page.page
    # The input picker shows each role's port, and no output role.
    options = p.get_by_label("Channel 1 input").locator("option")
    expect(options).to_have_text(["Choose an input…", "guitar-in · iface:capture_AUX0", "vocal-in · iface:capture_AUX1",
                                  "keys-in · iface:capture_AUX2", "pair-in · iface:capture_AUX4 + iface:capture_AUX5"])
    expect(p.get_by_label("Channel 1 name")).to_have_value("guitar")
    p.get_by_label("Rig name").fill("two-guitars")
    expect(p.locator('[data-check="new-rig-name"]')).to_have_text("")  # a good name says nothing (#209)
    p.get_by_role("button", name="Add channel").click()
    expect(p.get_by_label("Channel 2 input")).to_have_value("vocal-in")
    # Two channels on one input: allowed, the agent's answer.
    p.get_by_label("Channel 2 input").select_option("guitar-in")
    p.get_by_label("Channel 2 name").fill("dirty")
    expect(p.locator("span.sub", has_text="of at most")).to_have_text("2 of at most 3")
    p.get_by_role("button", name="Create two-guitars").click()
    result = p.locator(".rigfile-result.ok")
    expect(result).to_contain_text("Made two-guitars")
    expect(result).to_have_attribute("title", re.compile(re.escape("Wrote config/rigs/two-guitars.yaml, a new rig with 2 channels.")))
    expect(result).to_have_attribute("title", re.compile(re.escape(
        f"Not committed: a new file git does not track yet, on commit {files_served.save.commit[:7]}. "
        "sushi-rig does not commit: that is yours to do.")))
    doc = rig_file(files_served, "two-guitars")
    assert [(c["name"], c["input"], c["width"]) for c in doc["channels"]] == [
        ("guitar", "guitar-in", "mono"), ("dirty", "guitar-in", "mono")]
    assert doc["master"] == {"output": "monitor-out", "chain": []}
    # The form is fresh again, and the picker lists the new rig.
    expect(p.get_by_label("Rig name")).to_have_value("")
    result.get_by_role("button", name="Switch to two-guitars").click()
    expect(p.locator(".activity .notice")).to_contain_text("Switched to two-guitars")
    expect(p.locator(".activity .notice")).to_have_attribute("title", re.compile("^" + re.escape("Switched to two-guitars live")))
    assert ["switch", "two-guitars"] in files_served.lifecycle.calls
    expect(p.locator(".rack-body")).to_be_visible()  # back on the rack
    page.close()


def test_stereo_is_offered_only_where_the_role_allows_it(browser, files_served):
    page = new_rig_page(browser, files_served)
    p = page.page
    width = p.get_by_label("Channel 1 width")
    expect(width.locator("option[value=stereo]")).to_have_attribute("disabled", "")
    expect(p.locator(".channel-draft .width-why")).to_contain_text(
        "stereo is not offered: role 'guitar-in' has 1 port(s) but this track routes it to 2 engine channel(s)")
    expect(p.locator(".channel-draft .width-why")).to_contain_text("mono_to_stereo: true")
    p.get_by_label("Channel 1 input").select_option("keys-in")
    expect(width.locator("option[value=stereo]")).not_to_have_attribute("disabled", "")
    width.select_option("stereo")
    # A pair gives stereo only, and the width follows the agent's answer.
    p.get_by_label("Channel 1 input").select_option("pair-in")
    expect(width).to_have_value("stereo")
    expect(width.locator("option[value=mono]")).to_have_attribute("disabled", "")
    page.close()


def test_add_channel_refuses_past_the_ceiling_with_the_compilers_reason(browser, files_served):
    page = new_rig_page(browser, files_served)
    p = page.page
    add = p.get_by_role("button", name="Add channel")
    add.click()
    add.click()
    expect(p.locator(".channel-draft")).to_have_count(3)
    add.click()
    expect(p.locator(".channel-draft")).to_have_count(3)
    expect(p.locator(".add-refused")).to_have_text("No more channels")
    expect(p.locator(".add-refused")).to_have_attribute("title",
        "No more channels: 4 channels need 10 outputs — 2 for the master and 2 for each channel's stem — "
        "and Sushi has 8, so a rig has at most 3 channels.")
    p.get_by_role("button", name="Remove channel 3").click()
    expect(p.locator(".add-refused")).to_have_count(0)
    page.close()


def test_the_agents_refusals_of_a_new_rig_are_shown_in_place(browser, files_served):
    rigs = files_served.save.root / "config" / "rigs"
    page = new_rig_page(browser, files_served)
    p = page.page
    # A name the page cannot know is taken: made behind its back.
    p.get_by_label("Rig name").fill("hall")
    (rigs / "hall.yaml").write_text("# made elsewhere\n")
    p.get_by_role("button", name="Create hall").click()
    refused = p.locator(".rigfile-result.refused")
    expect(refused).to_contain_text("Not made: hall")
    expect(refused).to_have_attribute("title", re.compile(re.escape("a rig called hall already exists (config/rigs/hall.yaml)")))
    assert (rigs / "hall.yaml").read_text() == "# made elsewhere\n"
    # A channel started from a chain whose names, made for it, would be past
    # the naming rule (a copy is named for its channel, #208): the agent's
    # refusal, in its words. Two channels from one chain are made (test_agent_channel_load).
    p.get_by_label("Rig name").fill("copies")
    p.get_by_role("button", name="Add channel").click()
    p.get_by_label("Channel 1 name").fill("a" * 60)
    p.get_by_label("Channel 1 starts from").select_option(label="electric_board / board")
    p.get_by_role("button", name="Create copies").click()
    expect(refused).to_contain_text("Not made: copies")
    expect(refused).to_have_attribute("title", re.compile(re.escape(
        f"'{'a' * 60}_overdrive' would be the name of overdrive there")))
    assert not (rigs / "copies.yaml").exists()
    # A role gone from the machine file since the page read it: said with
    # the lines to add, which the agent never writes itself.
    machine = files_served.save.machine
    before = machine.read_text().replace('  keys-in: {ports: ["iface:capture_AUX2"], mono_to_stereo: true}\n', "")
    machine.write_text(before)
    p.get_by_label("Channel 2 starts from").select_option("")
    p.get_by_label("Channel 1 starts from").select_option("")
    p.get_by_label("Channel 2 input").select_option("keys-in")
    p.get_by_role("button", name="Create copies").click()
    expect(refused).to_have_attribute("title", re.compile(re.escape(
        "role 'keys-in' feeds a track but the machine file does not define it")))
    expect(refused.locator(".machine-hint")).to_contain_text("has no role keys-in. sushi-rig does not edit the machine file")
    assert machine.read_text() == before
    page.close()


def inputs_region(p):
    return p.locator("section.wiring")


def test_a_channel_is_added_to_the_running_rig_and_a_reload_is_offered(browser, files_served):
    """#142: the edit waits for a reload, offered in the bar with what the
    agent's diff says of it: a channel added is a restart, asked first, and
    the reload is behind the lock."""
    files_served.lifecycle.how["electric_board"] = ("restart", [{"code": "track_added", "detail": "track 'keys'"}])
    page = Watched(browser, files_served, "/#rack")
    p = page.page
    wiring = inputs_region(p)
    expect(wiring.locator(".strip .strip-name")).to_have_text(["board", "vocal", "master"])
    expect(wiring.locator(".wiring-row")).to_have_text([re.compile(r"^guitar-in · mono"), re.compile(r"^vocal-in · mono")])
    before = (files_served.save.root / "config" / "rigs" / "electric_board.yaml").read_text()
    wiring.get_by_role("button", name="Add channel").click()
    expect(p.get_by_label("New channel name")).to_have_value("keys")
    p.get_by_label("New channel width").select_option("stereo")
    p.get_by_role("button", name="Add keys").click()
    result = p.locator(".activity .rigfile-result.ok")
    expect(result).to_contain_text("Added keys to electric_board")
    expect(result).to_have_attribute("title", re.compile(re.escape(
        "electric_board keeps playing as it was until it is reloaded: Reload restarts it (track 'keys').")))
    expect(result.locator(".said")).to_have_text("Restart?")
    expect(result).to_have_attribute("title", re.compile("Not committed: changed on top of commit"))
    after = (files_served.save.root / "config" / "rigs" / "electric_board.yaml").read_text()
    import difflib

    assert [line for line in difflib.unified_diff(before.splitlines(), after.splitlines(), lineterm="", n=0)
            if line[:1] in "+-" and not line.startswith(("+++", "---"))] == [
        "+- name: keys", "+  input: keys-in", "+  width: stereo", "+  chain: []"], "only the channel's own lines"
    expect(wiring.locator(".wiring-row")).to_have_count(3)
    expect(p.get_by_role("tab")).to_have_text(["board", "vocal", "Master"]), "still playing as it was"
    expect(p.locator(".zone-status .problem.file")).to_have_text("File changed")
    # Locked (the page starts so): a reload adds the channel, which the lock refuses.
    result.get_by_role("button", name="Reload").click()
    refused = p.locator(".activity .act-item.refused")
    expect(refused.locator("strong")).to_have_text("Not reloaded")
    expect(refused).to_have_attribute("title", re.compile("^Locked: a reload plays the rig's file"))
    assert not [c for c in files_served.lifecycle.calls if c[0] == "switch"], "nothing was sent"
    unlock(p)
    result.get_by_role("button", name="Reload").click()
    confirm = p.locator(".activity").get_by_role("group", name="Restart?")
    expect(confirm.get_by_role("button")).to_have_text(["Yes", "No"])
    assert not [c for c in files_served.lifecycle.calls if c[0] == "switch"], "asked before anything restarts"
    confirm.get_by_role("button", name="Yes").click()
    done = p.locator(".activity .reload-result")
    expect(done.locator("strong")).to_have_text("Reloaded")
    expect(done.locator(".said")).to_have_text("Restarted")
    assert ["switch", "electric_board"] in files_served.lifecycle.calls
    expect(p.get_by_role("tab")).to_have_text(["board", "vocal", "keys", "Master"])
    expect(p.locator(".zone-status .problem.file")).to_have_count(0)
    page.close()


def test_a_channels_input_is_changed_from_the_rack(browser, files_served):
    page = Watched(browser, files_served, "/#rack")
    p = page.page
    wiring = inputs_region(p)
    wiring.get_by_role("button", name="Change vocal's input").click()
    width = p.get_by_label("vocal width")
    expect(width.locator("option[value=stereo]")).to_have_attribute("disabled", "")  # one port, no mono_to_stereo
    p.get_by_label("vocal input").select_option("keys-in")
    width.select_option("stereo")
    p.get_by_role("button", name="Apply").click()
    result = p.locator(".activity .rigfile-result.ok")
    expect(result).to_contain_text("Changed vocal's input")
    expect(result).to_have_attribute("title", re.compile("keeps playing as it was until it is reloaded: Reload restarts it"))
    expect(result.locator(".said")).to_have_text("Restart?")
    expect(result.get_by_role("button", name="Reload")).to_be_visible()
    expect(wiring.locator('.wiring-row[data-channel="vocal"]')).to_contain_text("keys-in · stereo")
    assert rig_file(files_served)["channels"][1] == {
        "name": "vocal", "input": "keys-in", "width": "stereo", "level": -6.0,
        "chain": [{"name": "vocal_delay", "uri": "http://drobilla.net/plugins/mda/Delay"}]}
    page.close()


def test_an_edit_of_the_running_rig_with_unsaved_work_is_refused_in_place(browser, files_served):
    page = Watched(browser, files_served, "/#rack")
    p = page.page
    turn_drive_down(p, 1)
    wiring = inputs_region(p)
    # The line that said "save first" before an edit is gone (#209): the agent's refusal says it.
    expect(wiring.locator(".warn")).to_have_count(0)
    wiring.get_by_role("button", name="Change board's input").click()
    p.get_by_label("board input").select_option("keys-in")
    p.get_by_role("button", name="Apply").click()
    refused = p.locator(".activity .rigfile-result.refused")
    expect(refused).to_contain_text("Not changed: board's input")
    expect(refused).to_have_attribute("title", re.compile("electric_board is running with 1 change made through the agent and not saved"))
    expect(refused).to_have_attribute("title", re.compile("Save first"))
    assert rig_file(files_served)["channels"][0]["input"] == "guitar-in"
    # Saved, the same change goes through.
    p.get_by_role("button", name="Save to electric_board").click()
    expect(p.locator(".activity .save-result.ok")).to_contain_text("Saved electric_board")
    p.get_by_role("button", name="Apply").click()
    expect(p.locator(".activity .rigfile-result.ok")).to_contain_text("Changed board's input")
    assert rig_file(files_served)["channels"][0]["input"] == "keys-in"
    page.close()


def test_the_stage_has_no_new_rig_and_no_channel_edits(browser, files_served):
    page = Watched(browser, files_served, "/#stage", width=390, height=844)
    p = page.page
    p.wait_for_selector(".card")
    lock = p.locator("button.lock")
    lock.click()
    lock.click()
    expect(lock).to_have_text("Lock off · editing")
    expect(p.locator(".stage-head select")).to_be_enabled()
    expect(p.get_by_role("link", name="New rig…")).to_have_count(0)
    expect(p.locator("section.wiring")).to_have_count(0)
    expect(p.get_by_role("button", name="Add channel")).to_have_count(0)
    page.close()


# -- review, 2026-11-06 -------------------------------------------------------

def test_after_an_edit_a_knob_turned_makes_the_offered_reload_refuse_until_told(browser, files_served):
    """(1) The reload an edit offers (#142, the restart it offered before)
    plays the file, so a knob turned after the edit would be lost by it: the
    agent refuses, the page says why in the bar, and dropping the change is
    a second, explicit tap."""
    files_served.lifecycle.how["electric_board"] = ("restart", [{"code": "track_added", "detail": "track 'keys'"}])
    page = Watched(browser, files_served, "/#rack")
    p = page.page
    wiring = inputs_region(p)
    wiring.get_by_role("button", name="Add channel").click()
    p.get_by_role("button", name="Add keys").click()
    result = p.locator(".activity .rigfile-result.ok")
    expect(result).to_contain_text("Added keys to electric_board")
    turn_drive_down(p, 1)
    until(lambda: abs(files_served.rig.info["overdrive"]["Drive"]["value"] - 0.61) < 1e-9)
    unlock(p)
    result.get_by_role("button", name="Reload").click()
    p.locator(".activity").get_by_role("group", name="Restart?").get_by_role("button", name="Yes").click()
    refused = p.locator(".activity .reload-result.refused")
    expect(refused.locator("strong")).to_have_text("Not reloaded")
    expect(refused).to_have_attribute("title", re.compile("electric_board is running with 1 change made through the agent and not saved"))
    expect(refused).to_have_attribute("title", re.compile("Save first"))
    assert ["switch", "electric_board"] not in files_served.lifecycle.calls
    refused.get_by_role("button", name="Reload anyway").click()
    expect(p.locator(".activity .reload-result strong")).to_have_text("Reloaded")
    assert files_served.lifecycle.calls[-1] == ["switch", "electric_board"]
    page.close()


def test_a_new_rig_that_moves_program_numbers_says_so_with_the_table(browser, files_served):
    """(6) A rig sorting before electric_board moves it from program 0 to 1."""
    page = new_rig_page(browser, files_served)
    p = page.page
    p.get_by_label("Rig name").fill("aa-board")
    p.get_by_role("button", name="Create aa-board").click()
    # The note and its table are the result's title since #209.
    moved = p.locator(".rigfile-result.ok")
    expect(moved).to_have_attribute("title", re.compile(re.escape(
        "Program Change numbers follow config/rigs by file name, so aa-board (program 0) "
        "moves 1 rig up one: program 0, which was electric_board, is now aa-board.")))
    expect(moved).to_have_attribute("title", re.compile(re.escape("electric_board: program 0 → 1")))
    page.close()


def test_an_edits_answer_is_shown_even_when_a_poll_lands_while_it_is_written(browser, files_served, monkeypatch):
    """(7) A poll that saw the run change replaced the rack's edit state while
    a write was in flight, and the write's answer went to an object nothing
    drew. The write is held a moment here, and the run changes meanwhile."""
    import time

    import sushi_rig.rigfile as rigfile

    real, started = rigfile.write_rig, []

    def slow(*args, **kwargs):
        started.append(time.monotonic())
        time.sleep(2.5)
        return real(*args, **kwargs)

    monkeypatch.setattr(rigfile, "write_rig", slow)
    page = Watched(browser, files_served, "/#rack")
    p = page.page
    wiring = inputs_region(p)
    wiring.get_by_role("button", name="Change vocal's input").click()
    p.get_by_label("vocal input").select_option("keys-in")
    p.get_by_role("button", name="Apply").click()
    until(lambda: started)
    # The run starts again elsewhere while the file is written: a new start time.
    files_served.lifecycle.started = files_served.lifecycle.started + timedelta(minutes=1)
    expect(p.locator(".activity .rigfile-result.ok")).to_contain_text("Changed vocal's input", timeout=8000)
    expect(wiring.locator('.wiring-row[data-channel="vocal"]')).to_contain_text("keys-in · mono")
    page.close()
