import json
import re
from pathlib import Path

import pytest
import rig_fixtures
import ui_wait

EXAMPLES = Path(__file__).parent.parent / "examples"

# The guard on the checkout's rig set-up, config/rigs/, machines/ and
# Patchbay/ (rig_fixtures.py): on before any test module is imported, so
# that a file read as one is imported is seen too.
rig_fixtures.watch()


def pytest_collection_finish(session):
    """What read the set-up while the test modules were imported, set aside
    for test_rig_fixtures.py to fail on: no test was running to blame."""
    rig_fixtures.AT_COLLECTION[:] = rig_fixtures.STRAY
    del rig_fixtures.STRAY[:]


def pytest_sessionfinish(session, exitstatus):
    """A read of the set-up that no test was failed for fails the run: one
    made in a module-, class- or session-scoped fixture is set up before the
    fixture below looks and torn down after it, and passed unseen, its
    entries left behind (review of 0ae6593). Said in the summary, below."""
    if rig_fixtures.left_unreported() and session.exitstatus == pytest.ExitCode.OK:
        session.exitstatus = pytest.ExitCode.TESTS_FAILED


@pytest.fixture(autouse=True)
def _config_rigs_is_read_only_on_purpose(request):
    """Fails a test that read the checkout's config/rigs/, machines/ or
    Patchbay/ without being marked `rig_setup` (rig_fixtures.py, the guard):
    from its fixtures' set-up to its last line. First of the autouse fixtures, so it is around
    the others."""
    if request.node.get_closest_marker(rig_fixtures.MARKER):
        with rig_fixtures.reading_committed():
            yield
        return
    before = len(rig_fixtures.STRAY)
    yield
    stray = rig_fixtures.STRAY[before:]
    del rig_fixtures.STRAY[before:]
    if stray:
        pytest.fail(rig_fixtures.said(stray), pytrace=False)


@pytest.fixture(autouse=True)
def _the_checkouts_rigs_to_check_are_the_frozen_ones(request, monkeypatch):
    """`verify.configs_to_check` lists config/rigs/: what `verify --all`,
    `plugins` and `doctor` take, and what a refusal's `plugins add` advice is
    worked out over (`plugins._add_requires`), since the v1 configs it once
    listed were retired (#218). For the real checkout, a test not marked
    `rig_setup` gets the frozen rigs (rig_fixtures.py) instead, so that
    what it is told does not change with the owner's saves and no read of
    config/rigs/ is made that it did not mean. Another root, a test's own
    checkout, is listed as it is."""
    if request.node.get_closest_marker(rig_fixtures.MARKER):
        yield
        return
    from sushi_rig import verify
    from sushi_rig.paths import checkout_root

    real = verify.configs_to_check
    here = checkout_root().resolve()

    def listed(root):
        if Path(root).resolve() == here:
            return sorted(rig_fixtures.FROZEN.glob("*.yaml"))
        return real(root)

    monkeypatch.setattr(verify, "configs_to_check", listed)
    yield


class GraphAsWritten(dict):
    """A live graph in which every port is one JACK client sees by the name
    it is written with: `patchbay.jack_port_names` of a graph that holds
    whatever a plan asks for, once. What Sushi's own ports are, and what
    every test's stand-in ports are."""

    def get(self, port, default=None):
        return [port]


@pytest.fixture(autouse=True)
def _no_test_reads_the_live_graph(monkeypatch):
    """A take's plan names each port as JACK sees it, off the live `pw-dump`
    (`transport._live_jack_names`), and refuses where it cannot (#217). No
    test reads the machine's graph: on one with a rig up every assertion
    would depend on what is plugged in, and on one with none every plan
    would be refused. Each port is its own name here (`GraphAsWritten`); a
    test of the resolver gives its own map, and the reader's own tests bind
    it at import."""
    from sushi_rig import transport

    monkeypatch.setattr(transport, "_live_jack_names", lambda: GraphAsWritten())


def _closed(target):
    """Whether a Playwright Page or BrowserContext is closed. A context says
    so itself (`is_closed`) from Playwright 1.59 on, and pyproject allows
    1.49: before it, a context is closed once its browser no longer lists
    it (a persistent context, which has no browser, counts as open)."""
    is_closed = getattr(target, "is_closed", None)
    if is_closed is not None:
        return is_closed()
    owner = target.browser
    return owner is not None and target not in owner.contexts


def _ending_routes_first(close, of):
    """`close` of a Playwright Page or BrowserContext that first ends the
    route handlers of each page `of` gives (and a context's own), ignoring
    what they raise from then on (`unroute_all(behavior="ignoreErrors")`,
    as Playwright's own hint says). Without it a handler still inside a
    `route.fetch` when its page closed raised "Route.fetch: Request context
    disposed" in the next test's first Playwright call, though this test
    had passed and closed its page."""

    def closing(self, *args, **kwargs):
        if not _closed(self):
            for routed in of(self):
                if not _closed(routed):
                    routed.unroute_all(behavior="ignoreErrors")
        return close(self, *args, **kwargs)

    closing.ends_routes_first = True
    return closing


def end_contexts_left_open(module_browser, before):
    """Close each context of `module_browser` not in `before`: those a test
    opened and left open, its route handlers ended first."""
    for context in [c for c in module_browser.contexts if c not in before]:
        context.close()


@pytest.fixture(autouse=True, scope="session")
def _closes_end_routes_first():
    """Every close of a page or a context, all session long, ends its route
    handlers first, their errors ignored (`_ending_routes_first`), however
    it is closed (the `Page` helper, `p.close()`, a context's close). For
    the session, not the test: a module's own page or context (a
    module-scoped fixture's) is closed after each test's monkeypatch is
    undone, and its handlers would not be ended."""
    try:
        from playwright.sync_api import BrowserContext, Page
    except ImportError:  # the browser tests skip
        yield
        return
    patch = pytest.MonkeyPatch()
    patch.setattr(Page, "close", _ending_routes_first(Page.close, lambda page: [page]))
    patch.setattr(BrowserContext, "close",
                  _ending_routes_first(BrowserContext.close, lambda context: [*context.pages, context]))
    yield
    patch.undo()


@pytest.fixture(autouse=True)
def _a_browser_tests_pages_end_with_it(request):
    """A browser test's route handlers end with its pages, so none runs in
    the next test against a server already closed.

    Every close ends its page's handlers first (`_closes_end_routes_first`).
    And a test that fails before its `page.close()` leaves its page open on
    the module's browser, its handlers with it: one whose event Playwright
    still held ran inside the next test (`Route.fetch: connect
    ECONNREFUSED`, #366's and #371's CI runs), so each context the test
    opened and left open is closed once it is over."""
    if "browser" not in request.fixturenames:
        yield
        return
    module_browser = request.getfixturevalue("browser")  # skips where playwright is not installed
    before = set(module_browser.contexts)
    ui_wait.BROWSERS[:] = [module_browser]  # the waits pump through its pages
    try:
        yield
    finally:
        ui_wait.BROWSERS.clear()
    end_contexts_left_open(module_browser, before)


@pytest.fixture(autouse=True)
def _the_play_log_writes_to_the_tests_own_folder(tmp_path, monkeypatch):
    """The play log is on by default in every agent `serve` starts
    (playlog.py), test_phone.py's agents in a subprocess included: no test
    writes to the real `~/.local/state/sushi-rig/playlogs/`."""
    monkeypatch.setenv("SUSHI_RIG_PLAY_LOG_DIR", str(tmp_path / "playlogs"))


@pytest.fixture(autouse=True)
def _the_setlist_kept_through_a_stop_is_the_tests_own(tmp_path, monkeypatch):
    """The setlist an agent keeps when a rig stops while playing one
    (`state.KEPT_SETLIST`) is written to, and read from, the test's own
    folder: no test reads or drops a record in the real runtime dir, whatever
    stand-in for the state file its agent was given."""
    from sushi_rig import state

    monkeypatch.setattr(state, "kept_setlist_path", lambda: tmp_path / "kept" / state.KEPT_SETLIST)


@pytest.fixture(autouse=True)
def _no_supervisor_asks_this_machines_pipewire(monkeypatch):
    """A held rig's Sushi is looked for in the audio graph every few
    seconds (`supervisor.sushi_graph_problem`, the rig review's B2d), by
    `pw-dump`. No test's supervisor asks this machine's PipeWire, whose
    graph has no stand-in Sushi in it: Sushi is in the graph. A test of the
    look gives its world its own `graph_look` (or `links_look`), or calls
    the function."""
    from sushi_rig import supervisor

    monkeypatch.setattr(supervisor, "_graph_now", lambda: None)
    # And the loaded patchbay's links (B2e, `rig.patchbay_links_now`), by
    # `pw-link -l` and `pw-dump`: every one made.
    monkeypatch.setattr(supervisor, "_links_now", lambda patchbay, running: {"linked": True, "missing": []})


@pytest.fixture(autouse=True)
def _no_switch_asks_this_machines_pipewire(monkeypatch):
    """A switch that would restart checks the next rig as `up` would first
    (`Switching.check_restart`, `rig.check_rig`, #426). No test's switch
    reads this machine's PipeWire, where what is plugged in would decide
    the test, so here the check wires offline instead (`patchbay_for` with
    no graph, as `compile_rig_draft` wires): a rig of the test's own root
    is compiled and wired as `up` would, and refused in `up`'s words where
    its wiring is; a rig that does not compile from that root (a test whose
    compile is a stand-in, with no rig files) passes. The root is the
    test's: one pointed at the checkout would read its config/rigs/, which
    the guard above fails it for. A test of the real check puts
    `agent._restart_switch_check` back and gives `patchbay.read_pw_dump` a
    graph of its own (test_agent_switch_wiring.py)."""
    from sushi_rig import agent, rig

    def offline(name, root, machine):
        from sushi_rig.patchbay import PatchbayError, patchbay_for

        try:
            path, _, spec_machine, spec, _ = rig._compile_named_rig(name, root, Path(machine) if machine else None)
        except rig.RigError:
            return  # not a rig of the test's own: its own compile decides
        try:
            patchbay_for(spec, spec_machine, None, rig_name=path.name)
        except PatchbayError as exc:
            raise rig.RigError(f"{path.name} cannot be wired on this machine:\n  " + "\n  ".join(exc.problems)) from exc

    monkeypatch.setattr(agent, "_restart_switch_check", offline)


@pytest.fixture(autouse=True)
def _each_test_has_its_own_shared_pw_dump(monkeypatch):
    """The looks of a playing rig share one `pw-dump` (`patchbay.SHARED`),
    kept between them for up to a look's interval: each test has its own,
    so no test is handed a dump another test's stand-in printed."""
    from sushi_rig import patchbay

    monkeypatch.setattr(patchbay, "SHARED", patchbay.SharedDump())
    # And the `pw-link -l` the looks at links share.
    monkeypatch.setattr(patchbay, "SHARED_LINKS", patchbay.shared_links())


@pytest.fixture(autouse=True)
def _no_agent_asks_logind_what_the_lid_does(monkeypatch):
    """/health carries doctor's `lid` check, looked at on a thread of the
    agent's own (`Agent.lid_status`, B6): up to four `busctl` calls to the
    machine's logind, each allowed 5 s. No test's agent makes them: what
    they said would depend on the machine, and a slow logind made a test
    that polls /health late (the review of #339). A test of the lid gives
    its agent its own `lid_check`; doctor's own tests call `lid_now`."""
    from sushi_rig import doctor
    from sushi_rig.agent import Agent

    said = doctor.Check("lid", doctor.UNCHECKED, "a test's agent does not ask logind")
    monkeypatch.setattr(Agent, "lid_check", staticmethod(lambda: said))


@pytest.fixture(autouse=True)
def _no_test_asks_the_power_profiles_daemon(monkeypatch):
    """/health and doctor read the power profile (`power.look`): up to
    three `busctl` calls to the machine's power-profiles daemon. No test
    makes them: what they said would depend on the machine. The stand-in
    says performance, held by a rig, which warns of nothing; a test of the
    power profile gives its own (`Agent.power_check`, or `power.look`
    patched again)."""
    from sushi_rig import power

    held = power.Look(power.PERFORMANCE, (power.Hold(power.HOLD_APP, power.PERFORMANCE, power.HOLD_REASON),))
    monkeypatch.setattr(power, "look", lambda: held)


@pytest.fixture(autouse=True)
def _no_test_agent_looks_at_the_id14(monkeypatch):
    """/health looks at the iD14's volume fix (`Agent.id14_check`,
    `doctor.id14_now`): the machine file, `pw-dump` and `amixer`. No test's
    agent does: what they said would depend on the machine, and the machine
    file is Sonny's. The stand-in says no iD14 is attached, which warns of
    nothing; a test of it gives its agent its own `id14_check`."""
    from sushi_rig import doctor
    from sushi_rig.agent import Agent

    said = doctor.Check("id14-volume", doctor.UNCHECKED, "a test's agent does not look at the iD14")
    monkeypatch.setattr(Agent, "id14_check", staticmethod(lambda: said))


@pytest.fixture(autouse=True)
def _no_test_reads_the_machines_id14(monkeypatch):
    """Doctor's iD14 check reads the card's control with `amixer` and looks
    for the WirePlumber rule in the user's and the system's folders
    (`doctor._id14_amixer`, `doctor._id14_rule_file`). No test does: on the
    laptop that is Sonny's card and his ~/.config. The stand-ins say amixer
    was not run and no rule was found; a test of either gives its own, or
    the real one back (test_doctor_id14.py keeps them)."""
    from sushi_rig import doctor

    monkeypatch.setattr(doctor, "_id14_amixer", lambda card: (None, "amixer is not run under the tests"))
    monkeypatch.setattr(doctor, "_id14_rule_file", lambda: None)


@pytest.fixture(scope="session")
def page_files_origin():
    """An origin that serves the page's own files, `/ui/<file>` from
    `sushi_rig/ui/static/` as the agent does, and an empty page at `/`, and
    nothing else: for the tests that only import rig.js and call it
    (test_ui.py's `blank`), which need no agent. One for the session: the
    files are read-only, and each test opens its own page. Anything else,
    `/profiles` say, is a 404, so a test that needed the agent fails."""
    import functools
    import http.server
    import threading

    from sushi_rig.ui import UI_DIR

    class Files(http.server.SimpleHTTPRequestHandler):
        def translate_path(self, path):
            path = path.split("?", 1)[0].split("#", 1)[0]
            if not path.startswith("/ui/"):
                return str(UI_DIR / "no such file")
            return super().translate_path(path[len("/ui"):])

        def do_GET(self):
            if self.path.split("?", 1)[0] == "/":
                body = b"<!doctype html><meta charset=utf-8><title>blank</title>"
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            super().do_GET()

        def list_directory(self, path):
            self.send_error(404)

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Files, directory=str(UI_DIR)))
    thread = threading.Thread(target=server.serve_forever, name="page-files", daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(10)
        assert not thread.is_alive(), "the page files' server did not stop"


@pytest.fixture
def real_dump() -> dict:
    """The real `--dump-plugins` output captured from Sushi 1.3.0.

    Loaded with raw_decode because the file — like Sushi's actual stdout —
    carries a trailing "Parameter dump completed - exiting." line after the
    JSON value.
    """
    raw = (EXAMPLES / "dump.example.json").read_text()
    payload, _ = json.JSONDecoder().raw_decode(raw, raw.index("{"))
    return payload


@pytest.fixture
def runtime(tmp_path, monkeypatch):
    """A private runtime dir, so the real state file is neither read nor hurt.

    `XDG_RUNTIME_DIR` is pointed at a temporary directory; the fixture's value
    is the rig's own directory inside it, where the state file and logs go.
    """
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "run"))
    return tmp_path / "run" / "sushi-rig"


@pytest.fixture
def frozen_root(tmp_path):
    """A checkout whose config/rigs/ is the frozen rigs (rig_fixtures.py): the
    root to give code that looks a rig up by name, in a test that knows what
    the rig holds. The committed config/rigs/ is the owner's and changes."""
    return rig_fixtures.frozen_checkout(tmp_path / "frozen-checkout")


# The marker of an investigation kept to be run again, not on every push
# (test_render_spread.py). Deselected, not skipped: the container job fails on
# any skip, and an opt-in measurement is not a missing dependency.
SPREAD_ENV = "SUSHI_RIG_SPREAD"


# The rig set-up's tests (`rig_setup`, rig_fixtures.py) are left out
# unless `-m` names the marker: config/rigs/ is Sonny's, saved from the page
# and committed often, and machines/ and Patchbay/ are the machine's own,
# different on each machine the rig runs on, so the suite run by default,
# and every gating CI job, does not depend on what they hold (Sonny's
# decision, 22 Dec 2026). They run in their own job, rig-setup.yml, which
# reports what broke and never blocks a merge. `-m rig_setup` runs them alone; `-m "rig_setup or
# not rig_setup"` runs everything.
COMMITTED_RIGS_NAMED = re.compile(rf"\b{rig_fixtures.MARKER}\b")


# The marker of a test that drives the page in Chromium: one that uses the
# `browser` fixture (test_ui.py), however it gets it. Given here, from the
# fixtures, so it cannot be forgotten. CI runs these in one job, in shards
# (.github/workflows/ci.yml's `browser-tests`), and the rest in the others
# (review A15; tests/test_ci_split.py holds the jobs to covering every test).
BROWSER = "browser"


def pytest_addoption(parser):
    parser.addoption(
        "--shard", default=None, metavar="K/N",
        help="run only the K-th of N shares of the selected tests (1 <= K <= N); "
             "the N shares of one selection are disjoint and together are all of it",
    )


def shard_of(nodeids, k: int, n: int) -> set:
    """The K-th of N shares of `nodeids`: every N-th id in sorted order, so it
    does not depend on the order tests are collected in, and each module's
    tests, slow and quick, are spread over every share."""
    if not 1 <= k <= n:
        raise ValueError(f"--shard {k}/{n}: K must be 1 to N")
    return set(sorted(nodeids)[k - 1 :: n])


@pytest.hookimpl(hookwrapper=True)
def pytest_collection_modifyitems(config, items):
    """Around every other plugin's selection, `-m` and `-k` included. Before
    it: mark each test that uses Chromium `browser`, so `-m` can read the
    mark, leave the `spread` tests out unless `SUSHI_RIG_SPREAD=1`, and the
    `rig_setup` tests unless `-m` names that marker
    (`COMMITTED_RIGS_NAMED`). After it: keep only `--shard`'s share of what
    is left."""
    import os

    for item in items:
        if BROWSER in getattr(item, "fixturenames", ()):
            item.add_marker(BROWSER)
    if os.environ.get(SPREAD_ENV) != "1":
        left_out = [item for item in items if item.get_closest_marker("spread")]
        if left_out:
            config.hook.pytest_deselected(items=left_out)
            items[:] = [item for item in items if not item.get_closest_marker("spread")]
    if not COMMITTED_RIGS_NAMED.search(config.getoption("markexpr") or ""):
        left_out = [item for item in items if item.get_closest_marker(rig_fixtures.MARKER)]
        if left_out:
            config.hook.pytest_deselected(items=left_out)
            items[:] = [item for item in items if not item.get_closest_marker(rig_fixtures.MARKER)]
    yield
    shard = config.getoption("--shard")
    if shard:
        k, _, n = shard.partition("/")
        if not (k.isdigit() and n.isdigit()):
            raise pytest.UsageError(f"--shard {shard}: give it as K/N, say 2/6")
        try:
            keep = shard_of([item.nodeid for item in items], int(k), int(n))
        except ValueError as e:
            raise pytest.UsageError(str(e)) from None
        others = [item for item in items if item.nodeid not in keep]
        if others:
            config.hook.pytest_deselected(items=others)
            items[:] = [item for item in items if item.nodeid in keep]


def pytest_terminal_summary(terminalreporter):
    """Print the stereo renders' table (test_stereo.py), the repeated
    renders' (test_render_spread.py) and the octave's (test_octave.py), when
    any ran: the CI container's log is
    the only place those numbers can be read. (Until #423 it then listed every
    render the null tests retried after gx_detune_'s NaN; nothing is retried
    now.)"""
    import octave_table
    import spread_table
    import stereo_table

    unreported = rig_fixtures.left_unreported()
    if unreported:
        terminalreporter.section("the rig set-up read outside any test: THE RUN FAILS", sep="!", red=True, bold=True)
        terminalreporter.write_line(unreported)
    stash = terminalreporter.config.stash
    found = stash.get(stereo_table.ROWS, [])
    if found:
        terminalreporter.section(stereo_table.TITLE)
        for line in stereo_table.lines(found):
            terminalreporter.write_line(line)
    spread = stash.get(spread_table.ROWS, [])
    if spread:
        terminalreporter.section(spread_table.TITLE)
        for line in spread_table.lines(spread):
            terminalreporter.write_line(line)
    octave = stash.get(octave_table.ROWS, [])
    if octave:
        terminalreporter.section(octave_table.TITLE)
        for line in octave_table.lines(octave):
            terminalreporter.write_line(line)


# The skins (the UI plan's pull request 17): the desk's layout tests run once
# per skin. A test that uses `desk_skin` (`@pytest.mark.usefixtures`) is run
# twice, `[rack]` and `[glass]`: in Rack, the default, as every other test
# is; in Glass, chosen in every page it opens (each page and context of its
# `browser` stores the choice before the page's own scripts run, as a
# browser that chose it has). Each run fails unless it was what it says:
# Glass's sheet asked for in the Glass run, and never in Rack's, and each
# page read once loaded drawn on Glass's sea exactly where it is Glass on a
# laptop's width (`DRAWN`). Glass is for a laptop's width, so a phone's
# size run in Glass is drawn in Rack: it holds that choosing Glass changes
# nothing there.
GLASS_SHEET = "/ui/skins/glass.css"


def pytest_generate_tests(metafunc):
    if "desk_skin" in metafunc.fixturenames:
        metafunc.parametrize("desk_skin", ["rack", "glass"], indirect=True)


# What a page drew, read once it has loaded: its skin, its width, and
# whether the page's own ground is Glass's sea (a gradient), as Rack's is
# never. A sheet asked for is not one applied: a link whose media does not
# match is still fetched (review of #374).
DRAWN = """() => ({skin: document.documentElement.dataset.skin || null, width: innerWidth,
  sea: getComputedStyle(document.documentElement).backgroundImage.includes('linear-gradient')})"""


@pytest.fixture
def desk_skin(request, browser):
    """Asks for `browser` itself, so a test that uses it is a browser test by
    its fixtures, as pytest collects it, whether or not it names `browser`."""
    skin = request.param
    module_browser = browser
    asked, drawn = [], []
    choose = f"try {{ localStorage.setItem('sushi-rig.skin', {skin!r}); }} catch (e) {{}}"
    new_page, new_context = module_browser.new_page, module_browser.new_context

    def read(page):
        try:
            drawn.append(page.evaluate(DRAWN))
        except Exception:  # noqa: BLE001 -- closed, or gone on: nothing drawn to read
            pass

    def watched(made, page=False):
        made.on("request", lambda r: asked.append(r.url))
        if page:
            made.on("load", read)
        else:  # a context: each page it makes
            made.on("page", lambda p: p.on("load", read))
        if skin != "rack":
            made.add_init_script(choose)
        return made

    module_browser.new_page = lambda *a, **k: watched(new_page(*a, **k), page=True)
    module_browser.new_context = lambda *a, **k: watched(new_context(*a, **k))
    try:
        yield skin
    finally:
        del module_browser.new_page, module_browser.new_context
    glass = [url for url in asked if url.split("?")[0].endswith(GLASS_SHEET)]
    if skin == "glass":
        assert glass, "run in Glass, and no page asked for Glass's sheet"
    else:
        assert not glass, f"run in Rack, and a page asked for Glass's sheet: {glass}"
    # Applied: the sea under every page drawn in Glass on a laptop's width,
    # and under none other (a run at a phone's width is Rack's paint, Glass
    # chosen or not); and, where a page was read at a laptop's width, at
    # least one read so.
    desk = [d for d in drawn if d["skin"]]
    wrong = [d for d in desk if d["sea"] != (skin == "glass" and d["skin"] == "glass" and d["width"] > 932)]
    assert wrong == [], f"run in {skin}, and a page drawn so: {wrong}"
    if skin == "glass" and any(d["width"] > 932 for d in desk):
        assert any(d["sea"] for d in desk), f"run in Glass, and no page was seen drawn in it: {drawn}"
