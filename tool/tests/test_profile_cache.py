"""The parsed profiles kept between GET /profiles (`library.ProfileCache`).

The agent parsed every profile under tool/examples/profiles/ on every GET
/profiles: about 0.2 s of pure-Python YAML for 17 files on an idle machine,
4 to 10 s under a loaded test run. The cache keeps each file's parse by its
real path and `(st_mtime_ns, st_size, st_ino)`, and lists the folder on
every load. So it gives the same answers as `load_profiles`, a bad file's
problem included, and an edit, an add or a removal is seen on the next load.

The clock is the cache's seam: a file written by a test is seconds old, inside
the window (`RACY_S`) in which a parse is not kept (a second write in the same
filesystem tick, at the same size, leaves its stat unchanged), so each test
that wants a parse kept gives the cache a clock past it.
"""

from __future__ import annotations

import os
import shutil
import threading
import time
from pathlib import Path

import pytest

from sushi_rig import library
from sushi_rig.library import ProfileCache, load_profiles
from sushi_rig.paths import checkout_root

EXAMPLES = checkout_root() / "tool" / "examples" / "profiles"


def later():
    """A clock past every file's racy window."""
    return time.time() + 60


def profile_text(uri, name="One", extra=""):
    return f"schema_version: 1\nplugin:\n  uri: {uri}\n  name: {name}\nkind: effect\n{extra}"


def counting():
    """A file's reading, counted by the name read (the real one)."""
    counts: dict[str, int] = {}

    def read(path):
        counts[path.name] = counts.get(path.name, 0) + 1
        return path.read_text()
    return read, counts


@pytest.fixture
def folder(tmp_path):
    d = tmp_path / "profiles"
    d.mkdir()
    (d / "a.yaml").write_text(profile_text("urn:a", "A"))
    (d / "b.yaml").write_text(profile_text("urn:b", "B"))
    return d


def test_a_second_load_parses_nothing_and_answers_the_same(folder):
    read, counts = counting()
    cache = ProfileCache(clock=later, read_text=read)
    first = cache.load(folder)
    second = cache.load(folder)
    assert counts == {"a.yaml": 1, "b.yaml": 1}
    assert first == second == load_profiles(folder)
    assert cache.parsed == 2


def test_the_real_profiles_load_the_same_kept_or_not():
    cache = ProfileCache(clock=later)
    assert cache.load(EXAMPLES) == load_profiles(EXAMPLES)
    parsed = cache.parsed
    assert parsed == len(list(EXAMPLES.glob("*.yaml")))
    assert cache.load(EXAMPLES) == load_profiles(EXAMPLES)
    assert cache.parsed == parsed


def test_an_edit_is_seen_on_the_next_load(folder):
    read, counts = counting()
    cache = ProfileCache(clock=later, read_text=read)
    cache.load(folder)
    (folder / "a.yaml").write_text(profile_text("urn:a", "A edited"))
    profiles, problems = cache.load(folder)
    assert profiles["urn:a"]["plugin"]["name"] == "A edited" and problems == []
    assert counts == {"a.yaml": 2, "b.yaml": 1}


def test_an_edit_of_the_same_size_is_seen_by_its_mtime(folder):
    cache = ProfileCache(clock=later)
    cache.load(folder)
    path = folder / "a.yaml"
    st = path.stat()
    path.write_text(profile_text("urn:a", "Z"))  # "A" for "Z": the same size
    os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + 1_000_000_000))
    assert path.stat().st_size == st.st_size
    assert cache.load(folder)[0]["urn:a"]["plugin"]["name"] == "Z"


def test_a_file_replaced_with_its_old_mtime_and_size_is_seen_by_its_inode(folder):
    """An editor that writes a new file and renames it over the old one,
    keeping the old mtime (`cp -p`, a restore): a new inode."""
    cache = ProfileCache(clock=later)
    cache.load(folder)
    path = folder / "a.yaml"
    st = path.stat()
    new = folder / "a.yaml.new"
    new.write_text(profile_text("urn:a", "Z"))
    os.utime(new, ns=(st.st_atime_ns, st.st_mtime_ns))
    keep = folder / "keep"  # held, so the old inode is not reused for the new file
    os.link(path, keep)
    os.replace(new, path)
    assert (path.stat().st_mtime_ns, path.stat().st_size) == (st.st_mtime_ns, st.st_size)
    assert path.stat().st_ino != st.st_ino
    assert cache.load(folder)[0]["urn:a"]["plugin"]["name"] == "Z"


def test_a_rewrite_in_place_with_its_mtime_put_back_is_seen_by_its_ctime(folder):
    """`cp -p`, `touch -r` or `rsync -t --inplace` onto the file: the same
    inode, the same size and the old mtime; only the ctime moves."""
    cache = ProfileCache(clock=later)
    cache.load(folder)
    path = folder / "a.yaml"
    st = path.stat()
    time.sleep(0.02)  # past the filesystem's clock tick, so the ctime moves
    with open(path, "r+") as f:  # in place: the same inode
        f.write(profile_text("urn:a", "Z"))
    os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns))
    now = path.stat()
    assert (now.st_ino, now.st_size, now.st_mtime_ns) == (st.st_ino, st.st_size, st.st_mtime_ns)
    assert now.st_ctime_ns != st.st_ctime_ns
    assert cache.load(folder)[0]["urn:a"]["plugin"]["name"] == "Z"


def test_two_names_for_one_bad_file_each_name_their_own(tmp_path):
    """A symlink to a bad file, and the folder reached by a second spelling
    (a symlinked root): one parse kept, by the real path, and each problem
    names the file it was asked by, word for word as `load_profiles` alone."""
    real = tmp_path / "real"
    real.mkdir()
    (real / "a.yaml").write_text("plugin: [unclosed\n")
    (real / "b.yaml").symlink_to("a.yaml")
    (real / "c.yaml").write_text(profile_text("urn:c", "C"))
    (real / "d.yaml").symlink_to("c.yaml")
    other = tmp_path / "other"
    other.symlink_to(real)
    read, counts = counting()
    cache = ProfileCache(clock=later, read_text=read)
    for folder in (real, other, real, other):
        plain = load_profiles(folder)
        assert cache.load(folder) == plain
        bad = [p for p in plain[1] if "cannot be loaded" in p]
        assert [p.split(" cannot be loaded: ")[0] for p in bad] == ["profile a.yaml", "profile b.yaml"]
        assert bad[0].startswith(f"profile a.yaml cannot be loaded: {folder / 'a.yaml'}: not valid YAML")
        assert bad[1].startswith(f"profile b.yaml cannot be loaded: {folder / 'b.yaml'}: not valid YAML")
    assert counts == {"a.yaml": 1, "c.yaml": 1}, "each real file parsed once, whatever it was asked by"


def test_an_added_profile_is_seen_on_the_next_load(folder):
    read, counts = counting()
    cache = ProfileCache(clock=later, read_text=read)
    assert set(cache.load(folder)[0]) == {"urn:a", "urn:b"}
    (folder / "c.yaml").write_text(profile_text("urn:c", "C"))
    assert set(cache.load(folder)[0]) == {"urn:a", "urn:b", "urn:c"}
    assert counts == {"a.yaml": 1, "b.yaml": 1, "c.yaml": 1}


def test_a_removed_profile_is_gone_on_the_next_load_and_let_go_of(folder):
    cache = ProfileCache(clock=later)
    cache.load(folder)
    (folder / "b.yaml").unlink()
    assert set(cache.load(folder)[0]) == {"urn:a"}
    assert [p.name for p in cache._kept] == ["a.yaml"]


def test_a_bad_file_is_the_same_problem_kept_or_not_and_mended_is_seen(folder):
    (folder / "bad.yaml").write_text("plugin: [unclosed\n")
    (folder / "nouri.yaml").write_text("schema_version: 1\nplugin: {name: x}\n")
    (folder / "twin.yaml").write_text(profile_text("urn:a", "Twin"))
    read, counts = counting()
    cache = ProfileCache(clock=later, read_text=read)
    plain = load_profiles(folder)
    assert len(plain[1]) == 3, plain[1]
    assert plain[1][0].startswith("profile bad.yaml cannot be loaded: ")
    assert cache.load(folder) == plain
    assert cache.load(folder) == plain, "the same problems from what was kept"
    assert counts["bad.yaml"] == 1, "a bad parse is kept as its error"
    (folder / "bad.yaml").write_text(profile_text("urn:mended", "Mended"))
    profiles, problems = cache.load(folder)
    assert "urn:mended" in profiles and not any("bad.yaml" in p for p in problems)


def test_a_file_that_cannot_be_read_is_asked_again(folder):
    """A read that fails (permissions, which chmod mends without touching
    the mtime) is not kept: the next load reads the file again."""
    failing = [True]
    counts = {"a.yaml": 0}

    def read(path):
        if path.name == "a.yaml":
            counts["a.yaml"] += 1
            if failing[0]:
                raise PermissionError(13, "Permission denied", str(path))
        return path.read_text()

    cache = ProfileCache(clock=later, read_text=read)
    profiles, problems = cache.load(folder)
    assert "urn:a" not in profiles
    # The hook raises with the real path, which here is the folder's own
    # spelling, so this does not pin the rebuild of the OSError by the name
    # asked: the broken symlink's test does.
    shown = folder / "a.yaml"
    assert problems[0] == (f"profile a.yaml cannot be loaded: cannot read {shown}: "
                           f"[Errno 13] Permission denied: '{shown}'")
    failing[0] = False
    assert "urn:a" in cache.load(folder)[0]
    assert counts["a.yaml"] == 2


def test_a_file_written_inside_the_racy_window_is_parsed_again(folder):
    """A parse is kept only once its file's mtime is `RACY_S` older than
    the moment it was read; before that, each load reads it again."""
    now = [time.time()]
    read, counts = counting()
    cache = ProfileCache(clock=lambda: now[0], read_text=read)
    cache.load(folder)
    cache.load(folder)
    assert counts == {"a.yaml": 2, "b.yaml": 2}
    now[0] += ProfileCache.RACY_S + 1
    cache.load(folder)
    cache.load(folder)
    assert counts == {"a.yaml": 3, "b.yaml": 3}


def test_a_broken_symlink_is_the_problem_load_profiles_gives_naming_the_link(folder):
    """`b.yaml -> missing.yaml`: the read fails on the resolved path, and the
    problem must still name `.../b.yaml`, as `load_profile` words it."""
    (folder / "b.yaml").unlink()
    (folder / "b.yaml").symlink_to("missing.yaml")
    cache = ProfileCache(clock=later)
    plain = load_profiles(folder)
    assert plain[1] == [f"profile b.yaml cannot be loaded: cannot read {folder / 'b.yaml'}: "
                        f"[Errno 2] No such file or directory: '{folder / 'b.yaml'}'"]
    assert cache.load(folder) == plain
    assert cache.load(folder) == plain


def test_a_symlink_loop_is_one_problem_line_not_the_end_of_the_load(folder):
    """A link to itself and a two-link loop: on Python 3.11 and 3.12
    `Path.resolve()` raises RuntimeError for them, which would take every
    profile with it; each is its own problem, as uncached."""
    (folder / "l.yaml").symlink_to("l.yaml")
    (folder / "m.yaml").symlink_to("n.yaml")
    (folder / "n.yaml").symlink_to("m.yaml")
    cache = ProfileCache(clock=later)
    plain = load_profiles(folder)
    assert set(plain[0]) == {"urn:a", "urn:b"}
    assert [p.split(" cannot be loaded: ")[0] for p in plain[1]] == ["profile l.yaml", "profile m.yaml",
                                                                     "profile n.yaml"]
    assert cache.load(folder) == plain
    assert cache.load(folder) == plain


def test_a_file_changed_just_now_with_an_old_mtime_is_parsed_again(folder):
    """The racy window runs from the file's last change, its ctime, not its
    mtime: a rewrite in place with an old mtime put back moments before the
    read could be rewritten again inside the same ctime tick."""
    for name in ("a.yaml", "b.yaml"):
        os.utime(folder / name, ns=(0, 1_000_000_000))  # an mtime in 1970, a ctime of now
    read, counts = counting()
    cache = ProfileCache(clock=time.time, read_text=read)
    cache.load(folder)
    cache.load(folder)
    assert counts == {"a.yaml": 2, "b.yaml": 2}


def test_a_symlink_retargeted_while_it_is_read_keeps_each_parse_under_its_own_file(folder):
    """The file read is the one resolved, never the name asked by: a link
    retargeted between the two must not put the new target's parse under
    the old target's key."""
    (folder / "0-link.yaml").symlink_to("a.yaml")
    moved = []

    def read(path):
        if not moved:  # the first file asked is 0-link.yaml (name order); retarget it now
            moved.append(path)
            (folder / "0-link.yaml").unlink()
            (folder / "0-link.yaml").symlink_to("b.yaml")
        return path.read_text()

    cache = ProfileCache(clock=later, read_text=read)
    cache.load(folder)
    assert moved == [folder.resolve() / "a.yaml"], "the resolved file is the one read"
    assert cache.load(folder) == load_profiles(folder)


def test_what_a_load_returns_is_the_callers(folder):
    cache = ProfileCache(clock=later)
    profiles, _ = cache.load(folder)
    profiles["urn:a"]["plugin"]["name"] = "changed by a caller"
    profiles["urn:a"]["kind"] = None
    again, _ = cache.load(folder)
    assert again["urn:a"]["plugin"]["name"] == "A" and again["urn:a"]["kind"] == "effect"


def test_loads_at_once_parse_each_file_once_and_agree(folder):
    for i in range(20):
        (folder / f"p{i:02}.yaml").write_text(profile_text(f"urn:p{i}", f"P{i}"))
    read, counts = counting()
    cache = ProfileCache(clock=later, read_text=read)
    start = threading.Barrier(8)
    answers = []

    def load():
        start.wait()
        answers.append(cache.load(folder))

    threads = [threading.Thread(target=load) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    assert len(answers) == 8 and all(a == answers[0] for a in answers)
    assert set(counts.values()) == {1} and len(counts) == 22


def test_the_agents_profiles_come_from_the_cache_and_see_an_edit(tmp_path, monkeypatch):
    """GET /profiles through the agent, over a checkout of its own: the same
    answer as the parse of every file, the files not parsed again, and an
    edit seen without a restart."""
    pytest.importorskip("aiohttp")
    from test_agent_edits import UP, EditingLive, call, no_pw_top

    from sushi_rig.agent import Agent
    from sushi_rig.ui import panel_profiles

    profiles = tmp_path / library.PROFILES_DIR
    profiles.parent.mkdir(parents=True)
    shutil.copytree(EXAMPLES, profiles)
    read, counts = counting()
    monkeypatch.setattr(library, "PROFILE_CACHE", ProfileCache(clock=later, read_text=read))
    agent = Agent(root=tmp_path, describe=lambda: dict(UP), live=EditingLive(), pw_top=no_pw_top)
    status, body = call(agent, "GET", "/profiles")
    assert status == 200 and body == {"ok": True, **panel_profiles(*load_profiles(profiles))}
    status, again = call(agent, "GET", "/profiles")
    assert again == body
    assert set(counts.values()) == {1}, "parsed once each"
    gxts9 = profiles / "gxts9.yaml"
    gxts9.write_text(gxts9.read_text().replace("name: GxTubeScreamer", "name: GxTubeScreamer edited"))
    status, edited = call(agent, "GET", "/profiles")
    uri = "http://guitarix.sourceforge.net/plugins/gxts9#ts9sim"
    assert edited["profiles"][uri] != body["profiles"][uri]
    assert counts["gxts9.yaml"] == 2 and sum(counts.values()) == len(counts) + 1
