import json
from pathlib import Path

import pytest
import rig_fixtures

EXAMPLES = Path(__file__).parent.parent / "examples"

# The guard on config/rigs/ (rig_fixtures.py): on before any test module is
# imported, so that a rig read as one is imported is seen too.
rig_fixtures.watch()


def pytest_collection_finish(session):
    """What read config/rigs/ while the test modules were imported, set aside
    for test_rig_fixtures.py to fail on: no test was running to blame."""
    rig_fixtures.AT_COLLECTION[:] = rig_fixtures.STRAY
    del rig_fixtures.STRAY[:]


def pytest_sessionfinish(session, exitstatus):
    """A read of config/rigs/ that no test was failed for fails the run: one
    made in a module-, class- or session-scoped fixture is set up before the
    fixture below looks and torn down after it, and passed unseen, its
    entries left behind (review of 0ae6593). Said in the summary, below."""
    if rig_fixtures.left_unreported() and session.exitstatus == pytest.ExitCode.OK:
        session.exitstatus = pytest.ExitCode.TESTS_FAILED


@pytest.fixture(autouse=True)
def _config_rigs_is_read_only_on_purpose(request):
    """Fails a test that read the checkout's config/rigs/ without being
    marked `committed_rigs` (rig_fixtures.py, the guard): from its fixtures'
    set-up to its last line. First of the autouse fixtures, so it is around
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
    `committed_rigs` gets the frozen rigs (rig_fixtures.py) instead, so that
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


@pytest.fixture(autouse=True)
def _the_play_log_writes_to_the_tests_own_folder(tmp_path, monkeypatch):
    """The play log is on by default in every agent `serve` starts
    (playlog.py), test_phone.py's agents in a subprocess included: no test
    writes to the real `~/.local/state/sushi-rig/playlogs/`."""
    monkeypatch.setenv("SUSHI_RIG_PLAY_LOG_DIR", str(tmp_path / "playlogs"))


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


def pytest_collection_modifyitems(config, items):
    """Leave the `spread` tests out unless `SUSHI_RIG_SPREAD=1`."""
    import os

    if os.environ.get(SPREAD_ENV) == "1":
        return
    left_out = [item for item in items if item.get_closest_marker("spread")]
    if left_out:
        config.hook.pytest_deselected(items=left_out)
        items[:] = [item for item in items if not item.get_closest_marker("spread")]


def pytest_terminal_summary(terminalreporter):
    """Print the stereo renders' table (test_stereo.py), the repeated
    renders' (test_render_spread.py) and the octave's (test_octave.py), when
    any ran: the CI container's log is
    the only place those numbers can be read. Then every render the null tests
    retried after a NaN, with a count, on every run that had one."""
    import octave_table
    import spread_table
    import stereo_table

    unreported = rig_fixtures.left_unreported()
    if unreported:
        terminalreporter.section("config/rigs/ read outside any test: THE RUN FAILS", sep="!", red=True, bold=True)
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
    retried = stash.get(spread_table.RETRIES, [])
    if retried:
        from sushi_rig.render import RETRIED_PREFIX

        # One prefixed line per retry, which the CI job counts (`^RETRIED-NAN:`).
        terminalreporter.section(spread_table.RETRIES_TITLE)
        for note in retried:
            terminalreporter.write_line(f"{RETRIED_PREFIX} {note}")
        terminalreporter.write_line(f"{len(retried)} render(s) retried after a NaN, each once")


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
