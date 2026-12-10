"""The setlist a rig was playing when it stopped, kept by the agent (the
owner's evening of 8 Dec 2026, its play log): a Stop and a Start of the rig
came up following no setlist, since `down` clears the state file and `up`
writes it afresh, and C then stepped through every rig in config/rigs/.

The agent now keeps `{rig, setlist, song}` when a `down` it runs stops a rig
playing a setlist (`state.KEPT_SETLIST`, in the runtime dir beside the state
file, which `down` clears and this outlives, as it outlives the agent), and
a later `up` of that rig that asks for no setlist plays on in it at that
song, whoever sent it: the desk's Start, a phone, `sushi-rig up` through the
agent. Dropped by any `up` that brings a rig up (`"setlist": null`, or
`up --no-setlist`, asks for none), by Leave, and by the start that finds the
setlist gone, unreadable or no longer that rig at that song, which its
answer says; never a resume into another song. A start that fails keeps it
for the next. A switch whose next rig fails and whose previous rig is
brought back keeps none, since that rig is up.

First the pure checks and the file, then the agent's routes over the
stand-in rig (`ui_fake`), whose `down` clears the state file's setlist and
whose `up` follows only the setlist it is asked for, as the real ones do.
Not here: the real rig's `down` and `up`, and `sushi-rig up --direct`, which
runs without the agent and so plays on in nothing.
"""

from __future__ import annotations

import pytest
import yaml

pytest.importorskip("aiohttp")

from sushi_rig import agent_client  # noqa: E402
from sushi_rig import setlist as S  # noqa: E402
from sushi_rig import state as state_module  # noqa: E402
from sushi_rig.agent import Switching, lifecycle_arguments, AgentError  # noqa: E402
from ui_fake import RIG_FILE, Served  # noqa: E402

# The evening's shape: a setlist of four whose third song is chorus-wide.
RIGS = ("clean", "chorus-wide", "chorus", "clean-delay", "fuzz-lead")
SONGS = ["electric_board", "clean", "chorus-wide", "fuzz-lead"]


def setlist_text(songs):
    return "kind: setlist\nschema_version: 1\nsongs:\n" + "".join(f"- rig: {r}\n" for r in songs)


# --------------------------------------------------------------------------- #
# Pure, and the file
# --------------------------------------------------------------------------- #

def test_a_kept_record_is_read_only_when_it_is_one():
    assert S.kept(S.kept_record("clean-delay", "test", 2, "chorus-wide", 1000.0)) == S.Kept(
        "clean-delay", "test", 2, "chorus-wide", 1000.0)
    # A record from before the song's rig and the time were kept.
    assert S.kept({"rig": "chorus-wide", "name": "test", "song": 2}) == S.Kept("chorus-wide", "test", 2, None, None)
    assert S.kept({"rig": "c", "name": "t", "song": 0, "song_rig": "../x", "at": True}) == S.Kept("c", "t", 0, None, None)
    for bad in (None, [], {"rig": "chorus-wide", "name": "test"}, {"rig": "../x", "name": "test", "song": 0},
                {"rig": "clean", "name": "a/b", "song": 0}, {"rig": "clean", "name": "test", "song": -1},
                {"rig": "clean", "name": "test", "song": True}, {"rig": "clean", "name": "test", "song": "2"}):
        assert S.kept(bad) is None, bad


def test_a_resume_is_refused_only_when_the_setlist_changed_or_the_record_is_old():
    songs = S.load_text(setlist_text(SONGS))
    on = S.Kept("chorus-wide", "test", 2, "chorus-wide", 1000.0)
    # Off its song (switched to clean-delay at song 3): the setlist did not
    # change, so not refused (the record's review, its blocker).
    off = S.Kept("clean-delay", "test", 2, "chorus-wide", 1000.0)
    assert S.resume_refusal(on, songs) is None and S.resume_refusal(off, songs) is None
    assert S.resume_refusal(on, None) == "the setlist test is no longer in config/setlists/"
    assert S.resume_refusal(off, S.load_text(setlist_text(["clean", "chorus-wide"]))) == (
        "the setlist test has 2 songs now, so song 3, where it was, is not there")
    moved = S.load_text(setlist_text(["electric_board", "chorus-wide", "fuzz-lead", "clean"]))
    assert S.resume_refusal(on, moved) == "song 3 of test is fuzz-lead now, not chorus-wide"
    assert S.resume_refusal(off, moved) == "song 3 of test is fuzz-lead now, not chorus-wide"
    # A record that did not keep the song's rig compares the rig itself.
    assert S.resume_refusal(S.Kept("chorus-wide", "test", 2), songs) is None
    assert S.resume_refusal(S.Kept("clean-delay", "test", 2), songs) == "song 3 of test is chorus-wide now, not clean-delay"
    # Kept too long: 12 h, then refused; a record with no time is not aged.
    assert S.resume_refusal(on, songs, now=1000.0 + S.KEPT_FOR_S) is None
    assert S.resume_refusal(on, songs, now=1000.0 + 13 * 3600) == (
        "it stopped 13 h ago, and a setlist is played on in for 12 h at most")
    assert S.resume_refusal(S.Kept("chorus-wide", "test", 2, "chorus-wide"), songs, now=10 ** 10) is None


def test_a_kept_time_that_is_not_a_time_or_ahead_of_the_clock_does_not_crash_or_never_age():
    """The review of #318: an `at` of -Infinity (json reads it) made Start a
    500 and hid `kept_setlist`; one far ahead of the clock never aged."""
    songs = S.load_text(setlist_text(SONGS))
    for bad in (float("-inf"), float("inf"), float("nan")):
        k = S.kept({"rig": "chorus-wide", "name": "test", "song": 2, "song_rig": "chorus-wide", "at": bad})
        assert k is not None and k.at is None, bad
        assert S.resume_refusal(k, songs, now=1000.0) is None
        # A Kept made by hand with it all the same.
        assert S.resume_refusal(S.Kept("chorus-wide", "test", 2, "chorus-wide", bad), songs, now=1000.0) is None
    ahead = S.Kept("chorus-wide", "test", 2, "chorus-wide", 1000.0 + 3600)
    assert S.resume_refusal(ahead, songs, now=1000.0) == (
        "it was kept with a time ahead of this machine's clock, so how long ago it stopped is not known")
    # A clock corrected by a few seconds is not that.
    assert S.resume_refusal(S.Kept("chorus-wide", "test", 2, "chorus-wide", 1000.0 + 5), songs, now=1000.0) is None


def test_the_record_is_a_file_the_next_agent_reads(tmp_path):
    """Outliving the agent: written by one Switching's default, read by a
    fresh one's, as an agent started again reads it (the conftest points
    the file into this test's folder); dropped by None."""
    state_module.write_kept_setlist(S.kept_record("chorus-wide", "test", 2, "chorus-wide", 1000.0))
    assert state_module.kept_setlist_path().parent.parent == tmp_path
    assert Switching().read_kept() == {"rig": "chorus-wide", "name": "test", "song": 2, "song_rig": "chorus-wide",
                                       "at": 1000.0}
    Switching().write_kept(None)
    assert Switching().read_kept() is None and not state_module.kept_setlist_path().exists()
    Switching().write_kept(None)  # none to drop: nothing
    # One that will not read is dropped as well.
    state_module.kept_setlist_path().write_text("{not json")
    assert Switching().read_kept() is None
    Switching().write_kept(None)
    assert not state_module.kept_setlist_path().exists()


def test_an_up_may_ask_for_no_setlist_by_name():
    assert lifecycle_arguments("up", {"config_name": "clean", "setlist": None}) == ["up", "clean"]
    with pytest.raises(AgentError, match="'setlist' is null"):
        lifecycle_arguments("up", {"config_name": "clean", "setlist": None, "song": 1})


# --------------------------------------------------------------------------- #
# The agent
# --------------------------------------------------------------------------- #

@pytest.fixture
def s():
    with Served(save=True) as served:
        rigs = served.save.root / "config" / "rigs"
        for name in RIGS:
            (rigs / f"{name}.yaml").write_text(RIG_FILE)
        folder = served.save.root / "config" / "setlists"
        folder.mkdir(parents=True)
        (folder / "test.yaml").write_text(setlist_text(SONGS))
        (folder / "other.yaml").write_text(setlist_text(["clean", "chorus-wide"]))
        served.agent.wall_clock = lambda: NOW
        yield served


NOW = 1_800_000_000.0  # the agent's wall clock in these tests


def rec(rig, name, song, song_rig=None):
    """The record kept, as the agent writes it at `NOW`: `song_rig` the
    rig the song names, the rig itself unless said."""
    return S.kept_record(rig, name, song, song_rig or rig, NOW)


def ask(s, method, path, body=None):
    return agent_client.ask(s.url, method, path, body)


def rig_health(s):
    return ask(s, "GET", "/health")[1]["rig"]


def playing(s):
    return s.save.state.get("setlist")


def at_chorus_wide_and_down(s):
    """The evening up to its Stop: the setlist played and moved on to its
    third song, chorus-wide; then the rig stopped."""
    s.save.keep_setlist(("test", 0))
    for _ in range(2):
        status, body = ask(s, "POST", "/rig/setlist/next", {})
        assert status == 200, body
    assert playing(s) == {"name": "test", "song": 2} and s.save.state["config_name"] == "chorus-wide"
    status, body = ask(s, "POST", "/rig/down", {})
    assert status == 200, body
    assert playing(s) is None, "down clears the state file, its setlist with it"


def test_a_start_with_no_setlist_plays_on_where_the_rig_stopped(s):
    """The owner's path, the start sent as a phone or `sushi-rig up` sends
    it: the rig's name alone. It plays on in the setlist at song 3, says so,
    and C's Next goes on through the setlist's songs."""
    at_chorus_wide_and_down(s)
    assert s.save.kept == rec("chorus-wide", "test", 2)
    assert rig_health(s)["kept_setlist"] == {"rig": "chorus-wide", "name": "test", "song": 2, "title": "chorus-wide",
                                             "refusal": None}
    status, body = ask(s, "POST", "/rig/up", {"config_name": "chorus-wide"})
    assert status == 200, body
    assert body["resumed"] == {"name": "test", "song": 2, "title": "chorus-wide",
                               "said": "plays on in setlist test, song 3"}
    assert "not_resumed" not in body
    assert body["command"] == ["up", "chorus-wide", "--setlist", "test", "--song", "2"]
    assert playing(s) == {"name": "test", "song": 2}
    assert s.save.kept is None, "the record is only kept while no rig is up"
    health = rig_health(s)
    assert "kept_setlist" not in health and health["setlist"]["name"] == "test"
    for want in ("fuzz-lead", "electric_board", "clean", "chorus-wide"):
        assert ask(s, "POST", "/rig/setlist/next", {})[0] == 200
        assert s.save.state["config_name"] == want and s.save.state["config_name"] in SONGS


def test_a_restart_keeps_the_setlist_and_keeps_no_record(s):
    s.save.keep_setlist(("test", 2))
    s.save.state.update(config_name="chorus-wide", rig="config/rigs/chorus-wide.yaml")
    status, body = ask(s, "POST", "/rig/restart", {"discard": True})
    assert status == 200, body
    assert playing(s) == {"name": "test", "song": 2} and s.save.kept is None


def test_a_rig_switched_to_off_the_setlist_then_stopped_plays_on_at_its_song(s):
    """The review of the record (blocker): Next, Next (song 3, chorus-wide),
    then a switch from the picker or a Program Change to clean-delay, which
    keeps following the setlist at song 3 off its song (`on_song` false);
    then a Stop and a Start of clean-delay. The setlist did not change, so
    it plays on: clean-delay up, following test at song 3, off its song, as
    it was before the Stop; C goes on to song 4."""
    s.save.keep_setlist(("test", 0))
    for _ in range(2):
        assert ask(s, "POST", "/rig/setlist/next", {})[0] == 200
    status, body = ask(s, "POST", "/rig/switch", {"config_name": "clean-delay"})
    assert status == 200, body
    assert s.save.state["config_name"] == "clean-delay" and playing(s) == {"name": "test", "song": 2}
    assert rig_health(s)["setlist"]["on_song"] is False
    assert ask(s, "POST", "/rig/down", {})[0] == 200
    status, body = ask(s, "POST", "/rig/up", {"config_name": "clean-delay"})
    assert status == 200, body
    assert "not_resumed" not in body, body.get("not_resumed")
    assert body["resumed"]["said"] == "plays on in setlist test, song 3"
    assert body["command"] == ["up", "clean-delay", "--setlist", "test", "--song", "2"]
    assert s.save.state["config_name"] == "clean-delay" and playing(s) == {"name": "test", "song": 2}
    assert rig_health(s)["setlist"]["on_song"] is False
    assert ask(s, "POST", "/rig/setlist/next", {})[0] == 200
    assert s.save.state["config_name"] == "fuzz-lead" and playing(s) == {"name": "test", "song": 3}


def test_the_record_is_read_for_a_start_under_the_lifecycle_lock(s):
    """The review of the record: a Leave (which takes the lifecycle lock)
    could drop the record between a start's reading it and its `up`, and
    the start would play on in a setlist just left. Read under the lock."""
    at_chorus_wide_and_down(s)
    held = []
    resume = s.agent._resume_kept

    def watched(name):
        held.append(s.agent._lock.locked())
        return resume(name)

    s.agent._resume_kept = watched
    status, body = ask(s, "POST", "/rig/up", {"config_name": "chorus-wide"})
    assert status == 200 and body["resumed"]["said"] == "plays on in setlist test, song 3", body
    assert held == [True]


def test_a_stop_of_a_rig_playing_no_setlist_drops_an_older_record(s):
    """The review of the record: a record left from before (a rig started
    since without the agent, by `sushi-rig up --direct`) is dropped by a
    stop through the agent of a rig playing none, so a later Start of the
    rig it names does not play on in a setlist from before."""
    s.save.kept = rec("chorus-wide", "test", 2)
    assert playing(s) is None
    assert ask(s, "POST", "/rig/down", {})[0] == 200
    assert s.save.kept is None and "kept_setlist" not in rig_health(s)
    status, body = ask(s, "POST", "/rig/up", {"config_name": "chorus-wide"})
    assert status == 200 and "resumed" not in body and "not_resumed" not in body and playing(s) is None


def test_a_record_kept_too_long_is_not_played_on_in_and_the_start_says_why(s):
    at_chorus_wide_and_down(s)
    s.agent.wall_clock = lambda: NOW + 13 * 3600
    why = "it stopped 13 h ago, and a setlist is played on in for 12 h at most"
    assert rig_health(s)["kept_setlist"]["refusal"] == why
    status, body = ask(s, "POST", "/rig/up", {"config_name": "chorus-wide"})
    assert status == 200 and "resumed" not in body, body
    assert body["not_resumed"] == ("chorus-wide started following no setlist: it was playing test at song 3 when it "
                                   f"stopped, and {why}")
    assert playing(s) is None and s.save.kept is None


def test_a_restart_that_fails_and_leaves_no_rig_keeps_the_setlist_for_the_next_start(s):
    """A restart is a `down` and an `up`: where the `up` fails and the rig is
    not brought back, the rig has stopped as a Stop stops it, and the state
    file with it, so the setlist is kept as a stop keeps it, and the next
    Start (the desk's, a phone's: the rig's name alone) plays on in it."""
    s.save.keep_setlist(("test", 0))
    for _ in range(2):
        assert ask(s, "POST", "/rig/setlist/next", {})[0] == 200
    s.lifecycle.refuse_restart = "Sushi never came up"
    status, body = ask(s, "POST", "/rig/restart", {"discard": True})
    assert status == 409 and not rig_health(s)["running"], body
    assert playing(s) is None, "the restart's down cleared the state file"
    assert s.save.kept == rec("chorus-wide", "test", 2)
    assert rig_health(s)["kept_setlist"]["name"] == "test"
    s.lifecycle.refuse_restart = None
    status, body = ask(s, "POST", "/rig/up", {"config_name": "chorus-wide"})
    assert status == 200 and body["resumed"]["said"] == "plays on in setlist test, song 3", body
    assert playing(s) == {"name": "test", "song": 2} and s.save.kept is None


def test_a_restart_that_fails_and_brings_the_rig_back_keeps_nothing(s):
    s.save.keep_setlist(("test", 0))
    s.lifecycle.refuse_restart = "Sushi never came up"
    s.lifecycle.brought_back = True
    status, body = ask(s, "POST", "/rig/restart", {"discard": True})
    assert status == 409 and rig_health(s)["running"], body
    assert playing(s) == {"name": "test", "song": 0} and s.save.kept is None


def test_a_stop_with_no_rig_up_keeps_the_record(s):
    """The review of #318 (blocker): a second device's Stop, or a
    `sushi-rig down` "to make sure", after the rig stopped in a setlist.
    `rig.down` answers 0, "No rig is running." (as the stand-in now does):
    nothing was stopped, so the record stays, and the next Start plays on."""
    at_chorus_wide_and_down(s)
    status, body = ask(s, "POST", "/rig/down", {})
    assert status == 200 and "No rig is running." in body["output"], body
    assert s.save.kept == rec("chorus-wide", "test", 2)
    status, body = ask(s, "POST", "/rig/up", {"config_name": "chorus-wide"})
    assert status == 200 and body["resumed"]["said"] == "plays on in setlist test, song 3", body


def test_a_restart_with_no_rig_up_keeps_the_record(s):
    """A stale page's Restart, refused with no rig to restart: nothing was
    taken down, so the record stays."""
    at_chorus_wide_and_down(s)
    status, body = ask(s, "POST", "/rig/restart", {"discard": True})
    assert status == 409, body
    assert s.save.kept == rec("chorus-wide", "test", 2)


def test_a_record_whose_time_is_not_a_number_still_plays_on(s):
    at_chorus_wide_and_down(s)
    s.save.kept = {**rec("chorus-wide", "test", 2), "at": float("-inf")}
    assert rig_health(s)["kept_setlist"]["refusal"] is None
    status, body = ask(s, "POST", "/rig/up", {"config_name": "chorus-wide"})
    assert status == 200 and body["resumed"]["said"] == "plays on in setlist test, song 3", body


def described_as(s, verdict):
    """/health's rig as `describe_rig` gives it for a rig whose state file
    is there but whose holder is not: `running` false, with the verdict."""
    real = s.agent.describe

    def described():
        d = dict(real())
        if d.get("running"):
            d.update(running=False, verdict=verdict)
        return d
    s.agent.describe = described


@pytest.mark.parametrize("verdict", ["orphaned", "gone"])
def test_a_stop_of_a_rig_orphaned_or_gone_keeps_its_setlist(s, verdict):
    """The re-review of #318: `running` is false for an orphaned rig (its
    holder dead, Sushi still sounding, which `up` tells the player to stop)
    and a gone one (a stale state file), but the state file is there, with
    the setlist: the stop keeps it. Only with no state file at all
    (`absent`) was nothing up."""
    s.save.keep_setlist(("test", 0))
    for _ in range(2):
        assert ask(s, "POST", "/rig/setlist/next", {})[0] == 200
    described_as(s, verdict)
    assert ask(s, "POST", "/rig/down", {})[0] == 200
    assert s.save.kept == rec("chorus-wide", "test", 2)


def test_a_failed_restart_of_a_gone_rig_keeps_its_setlist(s):
    """A recovery restart of a rig whose state file is stale, which fails
    and leaves no rig up: the setlist in the state file is kept."""
    s.save.keep_setlist(("test", 0))
    for _ in range(2):
        assert ask(s, "POST", "/rig/setlist/next", {})[0] == 200
    described_as(s, "gone")
    s.lifecycle.refuse_restart = "Sushi never came up"
    status, body = ask(s, "POST", "/rig/restart", {"discard": True})
    assert status == 409, body
    assert s.save.kept == rec("chorus-wide", "test", 2)


def test_a_stop_with_no_setlist_playing_keeps_nothing(s):
    assert ask(s, "POST", "/rig/down", {})[0] == 200
    assert s.save.kept is None and "kept_setlist" not in rig_health(s)
    status, body = ask(s, "POST", "/rig/up", {"config_name": "electric_board"})
    assert status == 200 and "resumed" not in body and "not_resumed" not in body
    assert playing(s) is None


def test_leave_while_the_rig_is_down_drops_the_record(s):
    at_chorus_wide_and_down(s)
    status, body = ask(s, "POST", "/rig/setlist/leave", {})
    assert status == 200 and body["how"] == "left" and body["was"] == {"name": "test", "song": 2}
    assert s.save.kept is None and "kept_setlist" not in rig_health(s)
    status, body = ask(s, "POST", "/rig/up", {"config_name": "chorus-wide"})
    assert status == 200 and "resumed" not in body and playing(s) is None


def test_leave_drops_a_record_that_is_not_one(s):
    """The review of the record: a record that will not read (a hand edit)
    is dropped by Leave as well, not left in the runtime dir."""
    assert ask(s, "POST", "/rig/down", {})[0] == 200
    s.save.kept = {"rig": "../x", "name": "test", "song": 0}
    status, body = ask(s, "POST", "/rig/setlist/leave", {})
    assert status == 200, body
    assert s.save.kept is None


def test_starting_another_rig_drops_the_record(s):
    at_chorus_wide_and_down(s)
    status, body = ask(s, "POST", "/rig/up", {"config_name": "clean"})
    assert status == 200 and "resumed" not in body
    # Said, as a rig renamed since would be (the record's review).
    assert body["not_resumed"] == ("clean started following no setlist: the setlist kept, test at song 3, was "
                                   "chorus-wide's, which was playing it when it stopped")
    assert playing(s) is None and s.save.kept is None
    assert ask(s, "POST", "/rig/down", {})[0] == 200
    status, body = ask(s, "POST", "/rig/up", {"config_name": "chorus-wide"})
    assert status == 200 and "resumed" not in body and playing(s) is None


def test_an_up_that_asks_for_another_setlist_or_for_none_follows_that(s):
    at_chorus_wide_and_down(s)
    status, body = ask(s, "POST", "/rig/up", {"config_name": "chorus-wide", "setlist": "other", "song": 1})
    assert status == 200 and "resumed" not in body
    assert playing(s) == {"name": "other", "song": 1} and s.save.kept is None

    assert ask(s, "POST", "/rig/down", {})[0] == 200
    assert s.save.kept == rec("chorus-wide", "other", 1)
    # Song 2 of other is chorus-wide: without the null, this would play on.
    status, body = ask(s, "POST", "/rig/up", {"config_name": "chorus-wide", "setlist": None})
    assert status == 200 and "resumed" not in body and "not_resumed" not in body
    assert body["command"] == ["up", "chorus-wide"]
    assert playing(s) is None and s.save.kept is None


@pytest.mark.parametrize("change, why", [
    (["electric_board", "clean", "fuzz-lead", "chorus-wide"], "song 3 of test is fuzz-lead now, not chorus-wide"),
    (["electric_board", "clean"], "the setlist test has 2 songs now, so song 3, where it was, is not there"),
    (None, "the setlist test is no longer in config/setlists/"),
    ("songs: [", "the setlist test cannot be read: "),
], ids=["moved", "shorter", "gone", "unreadable"])
def test_a_setlist_changed_under_the_record_is_not_played_on_in_and_the_start_says_why(s, change, why):
    at_chorus_wide_and_down(s)
    path = s.save.root / "config" / "setlists" / "test.yaml"
    if change is None:
        path.unlink()
    else:
        path.write_text(change if isinstance(change, str) else setlist_text(change))
    if change is not None:
        assert rig_health(s)["kept_setlist"]["title"] is None, "no title for a song that is not that rig's"
    said = (f"chorus-wide started following no setlist: it was playing test at song 3 when it stopped, and {why}")
    # A start refused or failed says so, and keeps the record for the next.
    s.lifecycle.refuse_up = "Sushi never came up"
    status, body = ask(s, "POST", "/rig/up", {"config_name": "chorus-wide"})
    assert status == 409 and body["not_resumed"].startswith(said), body
    assert s.save.kept == rec("chorus-wide", "test", 2)
    s.lifecycle.refuse_up = None
    status, body = ask(s, "POST", "/rig/up", {"config_name": "chorus-wide"})
    assert status == 200, body
    assert "resumed" not in body
    assert body["not_resumed"].startswith(said)
    if isinstance(change, list) or change is None:
        assert body["not_resumed"] == said
    assert body["command"] == ["up", "chorus-wide"]
    assert playing(s) is None and s.save.kept is None
    if isinstance(change, list):
        assert [x["rig"] for x in yaml.safe_load(path.read_text())["songs"]] == change, "the file is not written"
    elif change is not None:
        assert path.read_text() == change, "the file is not written"


def test_a_start_that_fails_keeps_the_record_and_the_next_plays_on(s):
    at_chorus_wide_and_down(s)
    s.lifecycle.refuse_up = "Sushi never came up"
    status, body = ask(s, "POST", "/rig/up", {"config_name": "chorus-wide"})
    assert status == 409 and body["resumed"]["said"] == "plays on in setlist test, song 3"
    assert s.save.kept == rec("chorus-wide", "test", 2)
    s.lifecycle.refuse_up = None
    status, body = ask(s, "POST", "/rig/up", {"config_name": "chorus-wide"})
    assert status == 200 and body["resumed"]["said"] == "plays on in setlist test, song 3"
    assert playing(s) == {"name": "test", "song": 2} and s.save.kept is None


# --------------------------------------------------------------------------- #
# The CLI through the agent
# --------------------------------------------------------------------------- #

def test_sushi_rig_up_through_the_agent_plays_on_says_so_and_no_setlist_says_none(s, monkeypatch, capsys):
    """`sushi-rig up NAME` sends no setlist (`agent_client.lifecycle_request`),
    so it plays on as the desk's Start does, and prints where; `--no-setlist`
    sends `"setlist": null`, which starts the rig following none."""
    from sushi_rig import cli

    monkeypatch.setattr(agent_client, "find_agent", lambda: (s.url, "as the test gives it"))
    at_chorus_wide_and_down(s)
    capsys.readouterr()
    assert cli._main(["up", "chorus-wide"]) == 0
    assert "sushi-rig: plays on in setlist test, song 3\n" in capsys.readouterr().err
    assert playing(s) == {"name": "test", "song": 2} and s.save.kept is None

    assert ask(s, "POST", "/rig/down", {})[0] == 200
    assert s.save.kept == rec("chorus-wide", "test", 2)
    assert cli._main(["up", "chorus-wide", "--no-setlist"]) == 0
    assert "plays on" not in capsys.readouterr().err
    assert playing(s) is None and s.save.kept is None

    with pytest.raises(SystemExit, match="--no-setlist is none"):
        cli._main(["up", "chorus-wide", "--no-setlist", "--setlist", "test"])


def test_the_cli_says_a_resume_refused_as_the_agent_said_it():
    why = "chorus-wide started following no setlist: it was playing test at song 3 when it stopped, and x"
    assert agent_client.lifecycle_result(200, {"ok": True, "output": "up\n", "not_resumed": why, "warnings": ["w"]}) == (
        0, "up\n", f"sushi-rig: {why}\nwarning: w\n")
    assert agent_client.lifecycle_result(200, {"ok": True, "output": "", "resumed": "nonsense"}) == (0, "", "")


# --------------------------------------------------------------------------- #
# A switch by restart whose next rig fails
# --------------------------------------------------------------------------- #

def test_a_switch_that_brings_the_previous_rig_back_keeps_no_record():
    """A Program Change switch by restart is `down` then `up`: the `down`
    keeps the setlist, and the `up` of the next rig drops it; when that `up`
    fails and the previous rig is brought back, that rig is up, playing on in
    the setlist, and nothing is kept for a start."""
    from sushi_rig.agent import Outcome
    from test_agent import NO_AMP, FakeRunner, call, switch_agent

    class UpOfNextFails(FakeRunner):
        async def __call__(self, args):
            self.calls.append(list(args))
            if args[:2] == ["up", "electric-chorus-2"]:
                return Outcome(False, 1, "", "Sushi never came up")
            return Outcome(True, 0, "", "")

    runner = UpOfNextFails()
    agent, _, _, _ = switch_agent("electric_board", runner=runner,
                                  state=S.with_playing(dict(NO_AMP), ("test", 1)))
    status, body = call(agent, "POST", "/rig/switch", json={"config_name": "electric-chorus-2"})
    assert status == 409 and body["how"] == "restart" and "was brought back" in body["reason"], body
    assert runner.calls[0] == ["down"] and runner.calls[-1][:2] == ["up", "electric_board"]
    assert "--setlist" in runner.calls[-1], "brought back in the setlist"
    assert state_module.read_kept_setlist() is None


def test_a_switch_by_restart_follows_the_setlist_and_keeps_no_record():
    """A Program Change switch by restart that succeeds: the `down` keeps
    the setlist and the `up` of the next rig, which follows it, drops it."""
    from test_agent import NO_AMP, FakeRunner, call, switch_agent

    runner = FakeRunner()
    agent, _, _, _ = switch_agent("electric_board", runner=runner,
                                  state=S.with_playing(dict(NO_AMP), ("test", 1)))
    import dataclasses

    written = []
    write = agent.switching.write_kept
    agent.switching = dataclasses.replace(agent.switching,
                                          write_kept=lambda kept: (written.append(kept), write(kept))[1])
    status, body = call(agent, "POST", "/rig/switch", json={"config_name": "electric-chorus-2"})
    assert status == 200 and body["how"] == "restart", body
    assert runner.calls[0] == ["down"]
    assert runner.calls[-1][:6] == ["up", "electric-chorus-2", "--setlist", "test", "--song", "1"]
    assert [(k or {}).get("name") for k in written] == ["test", None], "kept by the down, dropped by the up"
    assert state_module.read_kept_setlist() is None
