"""Setlists (#224, part 2): the file, its validation, and the stepping, pure.

What setlist.py decides with no agent: what a setlist file may say and every
refusal of one that cannot be used; where C's Next, Back, Play and Go to land,
missing songs skipped; which song is current after an edit of the playing
setlist; what /health's band says; and the playing setlist carried in the
state file, through `up --setlist --song`, `restart`, a switch by restart and
the CLI. The agent's routes are test_agent_setlists.py's.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from sushi_rig import setlist as S
from sushi_rig.setlist import Song, SetlistError, SetlistRefused

RIGS = ["clean", "guitar_vocal", "lead"]


def songs(*rigs):
    return tuple(Song(r) if isinstance(r, str) else Song(*r) for r in rigs)


# --------------------------------------------------------------------------- #
# The file
# --------------------------------------------------------------------------- #

def test_a_setlist_file_reads_into_its_songs_in_order():
    text = """
kind: setlist
schema_version: 1
songs:
  - rig: clean
    name: Opener
  - rig: lead
  - rig: clean        # the same rig again
    name: "Encore: slow"
"""
    assert S.load_text(text) == (Song("clean", "Opener"), Song("lead"), Song("clean", "Encore: slow"))
    assert [s.title for s in S.load_text(text)] == ["Opener", "lead", "Encore: slow"]


def test_an_empty_setlist_is_a_setlist():
    assert S.load_text("kind: setlist\nschema_version: 1\nsongs: []\n") == ()


def test_what_the_agent_writes_reads_back_as_the_same_songs():
    given = (Song("clean", "Opener"), Song("lead"), Song("Guitar.Vocal", "Ünïcode: «ok»"), Song("clean"))
    text = S.dump(given)
    assert text.startswith(S.HEADER) and "setlist-file.md" in text
    assert S.load_text(text) == given
    assert S.load_text(S.dump(())) == ()
    assert "name" not in S.dump((Song("clean"),)), "no name is written where none was given"


@pytest.mark.parametrize("text, said", [
    ("[]", "a setlist file is a mapping, not list"),
    ("kind: rig\nschema_version: 1\nsongs: []\n", "kind must be 'setlist' (got 'rig')"),
    ("kind: setlist\nschema_version: 2\nsongs: []\n", "schema_version 2 is not one this tool reads (it reads 1)"),
    ("kind: setlist\nschema_version: 1\n", "songs must be a list of songs"),
    ("kind: setlist\nschema_version: 1\nsongs: {rig: clean}\n", "songs must be a list of songs"),
    ("kind: setlist\nschema_version: 1\nsongs: []\nname: gig\n", "setlist: unknown key 'name' (expected one of kind"),
    ("kind: setlist\nschema_version: 1\nsongs: [clean]\n", "song 1 is 'clean', not a song"),
    ("kind: setlist\nschema_version: 1\nsongs: [{name: Opener}]\n", "song 1 has no rig"),
    ("kind: setlist\nschema_version: 1\nsongs: [{rig: ../etc/passwd}]\n", "song 1: rig must be a rig's file name"),
    ("kind: setlist\nschema_version: 1\nsongs: [{rig: .deleted}]\n", "no leading dot"),
    ("kind: setlist\nschema_version: 1\nsongs: [{rig: 12}]\n", "song 1: rig must be a rig's file name"),
    ("kind: setlist\nschema_version: 1\nsongs: [{rig: clean, name: ''}]\n", "song 1: name must be text"),
    ("kind: setlist\nschema_version: 1\nsongs: [{rig: clean, name: 3}]\n", "song 1: name must be text"),
    ("kind: setlist\nschema_version: 1\nsongs: [{rig: clean, name: \"a\\nb\"}]\n", "song 1: name must be one line"),
    ("kind: setlist\nschema_version: 1\nsongs: [{rig: clean, key: E}]\n",
     "song 1: unknown key 'key' (expected one of rig, name)"),
    ("kind: [setlist\n", "not YAML"),
])
def test_a_setlist_that_cannot_be_used_is_refused_in_the_rig_files_words(text, said):
    with pytest.raises(SetlistError) as raised:
        S.load_text(text)
    assert any(said in problem for problem in raised.value.problems), raised.value.problems


def test_every_problem_is_said_not_the_first():
    with pytest.raises(SetlistError) as raised:
        S.load_text("kind: rig\nschema_version: 1\nsongs: [{name: x}, {rig: clean, tempo: 120}]\n")
    assert len(raised.value.problems) == 3, raised.value.problems
    assert raised.value.problems[1].startswith("song 1 ") and raised.value.problems[2].startswith("song 2:")


def test_a_song_name_too_long_for_the_stage_is_refused():
    problems: list[str] = []
    S.parse_songs([{"rig": "clean", "name": "x" * (S.MAX_SONG_NAME + 1)}], problems)
    assert problems == [f"song 1: name is {S.MAX_SONG_NAME + 1} characters; a song's name is at most "
                        f"{S.MAX_SONG_NAME}"]
    assert S.parse_songs([{"rig": "clean", "name": "  Opener "}], []) == (Song("clean", "Opener"),)


def test_missing_is_a_song_whose_rig_is_not_in_config_rigs():
    given = songs("clean", "gone", "lead", "gone")
    assert S.missing(given, RIGS) == [False, True, False, True]
    assert S.shown(given, RIGS)[1] == {"index": 1, "rig": "gone", "name": None, "title": "gone", "missing": True}


# --------------------------------------------------------------------------- #
# Stepping
# --------------------------------------------------------------------------- #

def test_next_goes_on_and_round_from_the_last_song_to_the_first():
    given = songs("clean", "lead", "guitar_vocal")
    assert S.next_song("gig", given, 0, RIGS) == 1
    assert S.next_song("gig", given, 1, RIGS) == 2
    assert S.next_song("gig", given, 2, RIGS) == 0


def test_next_skips_missing_songs_round_the_end_too():
    given = songs("clean", "gone", "lead", "gone")
    assert S.next_song("gig", given, 0, RIGS) == 2
    assert S.next_song("gig", given, 2, RIGS) == 0
    assert S.next_song("gig", given, 1, RIGS) == 2, "from a missing song (the current one's rig deleted)"


def test_the_same_rig_twice_is_two_songs():
    given = songs("clean", "clean", "lead")
    assert S.next_song("gig", given, 0, RIGS) == 1
    assert S.next_song("gig", given, 1, RIGS) == 2


def test_next_with_every_song_missing_is_refused_and_says_why():
    with pytest.raises(SetlistRefused) as raised:
        S.next_song("gig", songs("gone", "away"), 0, RIGS)
    assert raised.value.code == "all_missing"
    assert "every song of gig is missing" in str(raised.value) and "away, gone" in str(raised.value)
    with pytest.raises(SetlistRefused) as raised:
        S.next_song("gig", (), 0, RIGS)
    assert raised.value.code == "empty"


def test_next_with_one_song_there_and_it_current_is_refused():
    with pytest.raises(SetlistRefused) as raised:
        S.next_song("gig", songs("clean", "gone"), 0, RIGS)
    assert raised.value.code == "only"
    assert S.next_song("gig", songs("clean", "gone"), 1, RIGS) == 0, "from the missing one, it is another"


def test_back_stops_at_the_first_and_never_goes_round():
    given = songs("clean", "gone", "lead")
    assert S.previous_song("gig", given, 2, RIGS) == 0, "the missing song is skipped"
    with pytest.raises(SetlistRefused) as raised:
        S.previous_song("gig", given, 0, RIGS)
    assert raised.value.code == "first"
    with pytest.raises(SetlistRefused) as raised:
        S.previous_song("gig", songs("gone", "clean"), 1, RIGS)
    assert raised.value.code == "first", "nothing there before it"


def test_back_wrapping_goes_round_from_the_first_to_the_last_song_there():
    given = songs("clean", "lead", "gone")
    assert S.previous_song("gig", given, 0, RIGS, wrap=True) == 1, "round, past the missing last song"
    assert S.previous_song("gig", given, 1, RIGS, wrap=True) == 0
    assert S.previous_song("gig", given, 2, RIGS, wrap=True) == 1, "from the missing song, the one before it"
    assert S.previous_song("gig", given, 9, RIGS, wrap=True) == 1, "past the end counts as after the last"
    with pytest.raises(SetlistRefused) as raised:
        S.previous_song("gig", songs("gone", "clean"), 1, RIGS, wrap=True)
    assert raised.value.code == "only", "no other song to go back to"
    for given, code in (((), "empty"), (songs("gone"), "all_missing")):
        with pytest.raises(SetlistRefused) as raised:
            S.previous_song("gig", given, 0, RIGS, wrap=True)
        assert raised.value.code == code


def test_a_jump_is_changed_when_what_it_was_chosen_from_is_not_so():
    shown = songs("clean", "lead")
    base = ("gig", 1, shown)
    assert S.jump_changed(base, ("gig", 1)) is None
    assert S.jump_changed(base, ("gig", 1), shown) is None
    assert "no setlist is playing now, not gig" in S.jump_changed(base, None)
    assert "other is playing now, not gig" in S.jump_changed(base, ("other", 1))
    assert "song 1 of gig is playing now, not song 2" in S.jump_changed(base, ("gig", 0))
    assert "songs have changed" in S.jump_changed(base, ("gig", 1), songs("lead", "clean"))
    assert "songs have changed" in S.jump_changed(base, ("gig", 1), (Song("clean"), Song("lead", "Solo")))


def test_a_play_is_changed_when_the_songs_it_was_chosen_from_are_not_so():
    shown = songs("clean", "lead")
    assert S.songs_changed("gig", shown, shown) is None
    assert "gig's songs have changed" in S.songs_changed("gig", shown, songs("lead", "clean"))
    assert "nothing was switched" in S.songs_changed("gig", shown, (Song("clean"), Song("lead", "Solo")))
    assert S.songs_changed("gig", shown, songs("lead", "clean")) == S.jump_changed(("gig", 1, shown), ("gig", 1),
                                                                                    songs("lead", "clean"))


def test_a_play_is_changed_when_another_setlist_plays_than_the_one_shown_and_never_for_its_song():
    """The review of #314: what plays now against what the page showed
    playing (a name, None for none, `...` not said). C pressed since (the
    same setlist at another song) is no change."""
    assert S.playing_changed(..., ("gig", 1)) is None and S.playing_changed(..., None) is None
    assert S.playing_changed("gig", ("gig", 0)) is None
    assert S.playing_changed("gig", ("gig", 2)) is None, "C pressed since: the song is never asked"
    assert S.playing_changed(None, None) is None
    left = S.playing_changed("gig", None)
    assert left.startswith("no setlist is playing now, not gig") and "nothing was switched" in left
    assert S.playing_changed(None, ("gig", 0)).startswith("gig is playing now, where none was")
    other = S.playing_changed("gig", ("other", 0))
    assert other.startswith("other is playing now, not gig") and other.endswith("read it again")


def test_play_starts_at_the_first_song_there_and_go_to_is_that_song_or_refused():
    given = songs("gone", "lead", "clean")
    assert S.first_song("gig", given, RIGS) == 1
    assert S.song_at("gig", given, 2, RIGS) == 2
    for index, code in ((0, "missing"), (3, "range"), (-1, "range")):
        with pytest.raises(SetlistRefused) as raised:
            S.song_at("gig", given, index, RIGS)
        assert raised.value.code == code
    with pytest.raises(SetlistRefused) as raised:
        S.first_song("gig", (), RIGS)
    assert raised.value.code == "empty"


def test_the_band_says_the_song_the_count_and_where_c_goes():
    given = (Song("clean", "Opener"), Song("gone", "Lost"), Song("lead"))
    assert S.band("gig", given, 0, RIGS) == {
        "name": "gig", "song": 0, "count": 3, "title": "Opener", "rig": "clean", "missing": False,
        "next": {"song": 2, "title": "lead", "rig": "lead"},
        "back": {"song": 2, "title": "lead", "rig": "lead"}}
    alone = S.band("gig", given[:2], 0, RIGS)
    assert alone["next"] is None and "only song" in alone["next_why"]
    assert alone["back"] is None and "only song" in alone["back_why"]
    past = S.band("gig", given, 7, RIGS)
    assert past["title"] is None and past["next"]["song"] == 0
    assert past["back"]["song"] == 2


def test_the_bands_back_goes_round_and_skips_missing_songs_as_c_does():
    """The stage's Back (#224's part 4): the song before, round from the
    first to the last, skipping missing songs, the mirror of C's Next."""
    given = songs("clean", "gone", "lead", "gone")
    assert S.band("gig", given, 2, RIGS)["back"] == {"song": 0, "title": "clean", "rig": "clean"}, "past song 2"
    assert S.band("gig", given, 0, RIGS)["back"] == {"song": 2, "title": "lead", "rig": "lead"}, "round, past song 4"
    assert S.band("gig", given, 1, RIGS)["back"]["song"] == 0, "from a missing song, the one before it"
    every = S.band("gig", songs("gone", "away"), 0, RIGS)
    assert every["back"] is None and "every song of gig is missing" in every["back_why"]


# --------------------------------------------------------------------------- #
# An edit of the playing setlist
# --------------------------------------------------------------------------- #

def test_the_current_song_follows_its_entry_through_an_edit():
    old = songs("clean", "lead", "guitar_vocal")
    assert S.follow(old, songs("guitar_vocal", "clean", "lead"), 1) == (2, "kept"), "moved"
    assert S.follow(old, songs("lead", "guitar_vocal"), 1) == (0, "kept"), "one before it removed"
    assert S.follow(old, songs("clean", "x", "lead", "guitar_vocal"), 1) == (2, "kept"), "one added before it"


def test_of_two_songs_alike_the_current_one_keeps_its_place_among_them():
    old = songs("clean", "lead", "clean", "lead")
    assert S.follow(old, songs("lead", "clean", "lead", "clean"), 2) == (3, "kept"), "the second clean"
    assert S.follow(old, songs("clean", "lead", "x", "clean", "lead"), 3) == (4, "kept")
    named = (Song("clean", "A"), Song("clean", "B"))
    assert S.follow(named, (Song("clean", "B"), Song("clean", "A")), 0) == (1, "kept"), "told apart by name"


def test_the_current_song_removed_is_the_song_that_followed_it_or_the_last():
    old = songs("clean", "lead", "guitar_vocal")
    assert S.follow(old, songs("clean", "guitar_vocal"), 1) == (1, "removed")
    assert S.follow(old, songs("clean", "lead"), 2) == (1, "removed"), "none followed it: the last"
    assert S.follow(old, songs("guitar_vocal"), 1) == (0, "removed"), "the one that followed, moved"
    assert S.follow(old, songs("guitar_vocal", "clean"), 1) == (0, "removed"), \
        "the song now at its place is one the edit kept (clean moved there): not an edit in place"
    assert S.follow(old, (), 1) == (None, "emptied")


def test_the_current_song_removed_from_a_run_of_one_rig_is_followed_by_the_song_after_it():
    """#224's part 3 review: matched by kind alone, [A, B, A] less its first
    A matched the first A to the second, "kept", and B was skipped."""
    a, b = Song("clean"), Song("lead")
    assert S.follow((a, b, a), (b, a), 0) == (0, "removed")
    assert S.follow((a, b, a), (b, a), 2) == (1, "kept"), "the second A is the one that stayed"
    assert S.follow((a, b, a), (a, b), 2) == (1, "removed"), "the last A removed: the last song"
    assert S.follow((a, a, b), (a, b), 0)[0] == 0, \
        "of two alike in a row, which went cannot be told: the song at the front either way"
    assert S.follow((a, b, a, b), (a, b, b), 2) == (2, "removed")


# Every single removal, insertion and move, enumerated (#224's part 3
# review): `follow` once took difflib's greedy longest block for a longest
# common subsequence, and on a, b, a, b, a less its b at 1 put the current
# song on the wrong entry. A removal or an insertion inside a run of songs
# alike gives the same list whichever of the run it was, so every index
# that gives the new list is an answer, each with its own outcome.
PROPERTY_LISTS = ["ababa", "aabba", "aaaa", "abab", "abcde", "a", "ab", "abcab", "baaab"]


def as_songs(word):
    return tuple(Song(c) for c in word)


def removal_answers(old, new, current):
    """What `follow` may say for `current` when `new` is `old` less one song:
    for each index whose removal gives `new`, the current song kept (one
    place up if it was after it), or, removed, the song that followed it
    (at its place) or the last."""
    answers = set()
    for r in range(len(old)):
        if old[:r] + old[r + 1:] != new:
            continue
        if not new:
            answers.add((None, "emptied"))
        elif current == r:
            answers.add((min(r, len(new) - 1), "removed"))
        else:
            answers.add((current - (current > r), "kept"))
    return answers


@pytest.mark.parametrize("word", PROPERTY_LISTS)
def test_every_single_removal_keeps_the_current_song_or_hands_on_to_the_one_after(word):
    old = as_songs(word)
    for r in range(len(old)):
        new = old[:r] + old[r + 1:]
        for current in range(len(old)):
            got = S.follow(old, new, current)
            want = removal_answers(old, new, current)
            assert got in want, (word, r, current, got, want)
            if len(want) == 1 and current != r:
                assert got == (current - (current > r), "kept")


@pytest.mark.parametrize("word", PROPERTY_LISTS)
def test_every_single_insertion_keeps_the_current_song(word):
    old = as_songs(word)
    for at in range(len(old) + 1):
        for extra in "abz":
            new = old[:at] + (Song(extra),) + old[at:]
            for current in range(len(old)):
                got = S.follow(old, new, current)
                # Every place the extra song could have gone in, giving `new`.
                want = {(current + (current >= k), "kept") for k in range(len(old) + 1)
                        if old[:k] + (Song(extra),) + old[k:] == new}
                assert got in want, (word, at, extra, current, got, want)


@pytest.mark.parametrize("word", ["abcde", "ab", "abc", "a"])
def test_every_single_move_of_distinct_songs_takes_the_current_song_with_its_song(word):
    old = as_songs(word)
    for frm in range(len(old)):
        for to in range(len(old)):
            rest = list(old[:frm] + old[frm + 1:])
            rest.insert(to, old[frm])
            new = tuple(rest)
            for current in range(len(old)):
                assert S.follow(old, new, current) == (new.index(old[current]), "kept"), (word, frm, to, current)


def test_the_examples_the_review_found_on_ababa():
    old = as_songs("ababa")
    new = old[:1] + old[2:]
    assert [S.follow(old, new, c) for c in range(5)] == [
        (0, "kept"), (1, "removed"), (1, "kept"), (2, "kept"), (3, "kept")]


def test_follow_over_the_longest_setlist_is_quick():
    import time

    old = tuple(Song("abc"[i % 3]) for i in range(S.MAX_SONGS))
    new = old[:250] + old[251:]
    start = time.monotonic()
    assert S.follow(old, new, 250) == (250, "removed"), "no run here: the song that followed it"
    assert time.monotonic() - start < 5, "500 songs, 250k cells: well under a lock's patience"


def test_the_current_song_retitled_or_put_on_another_rig_in_place_is_an_edit_not_a_removal():
    """PR #260's review: matched by rig and name, a song whose title or rig
    changed was "removed", and current moved on, so C skipped a song."""
    old = (Song("clean", "Opener"), Song("lead"), Song("guitar_vocal"))
    assert S.follow(old, (Song("clean", "Intro"), Song("lead"), Song("guitar_vocal")), 0) == (0, "edited")
    assert S.follow(old, (Song("guitar_vocal", "Opener"), Song("lead"), Song("guitar_vocal")), 0) == (0, "edited")
    assert S.follow(old, (Song("lead"), Song("clean", "Intro"), Song("guitar_vocal")), 1) == (0, "kept"), \
        "lead moved, and it is lead that is current: kept where it went, not edited in place"
    assert S.follow(old, (Song("x"), Song("lead", "Retitled"), Song("guitar_vocal")), 1) == (1, "edited")


# --------------------------------------------------------------------------- #
# The playing setlist in the state file, and through `up`
# --------------------------------------------------------------------------- #

def test_the_state_files_record_reads_only_when_it_is_one():
    assert S.playing({"setlist": {"name": "gig", "song": 2}}) == ("gig", 2)
    for bad in (None, {}, {"setlist": "gig"}, {"setlist": {"name": "gig"}}, {"setlist": {"name": "", "song": 0}},
                {"setlist": {"name": "gig", "song": -1}}, {"setlist": {"name": "gig", "song": True}}):
        assert S.playing(bad) is None, bad
    state = {"rig": "config/rigs/clean.yaml", "setlist": {"name": "old", "song": 0}}
    assert S.with_playing(state, ("gig", 3)) == {"rig": "config/rigs/clean.yaml",
                                                 "setlist": {"name": "gig", "song": 3}}
    assert S.with_playing(state, None) == {"rig": "config/rigs/clean.yaml"}
    assert state["setlist"] == {"name": "old", "song": 0}, "pure"


def test_up_restart_and_a_switch_by_restart_carry_the_setlist_as_they_carry_mute_all():
    from sushi_rig.agent import lifecycle_arguments, switch_steps, switched_state
    from sushi_rig.rig import restart_arguments
    from sushi_rig.supervisor import parse_lifecycle
    from test_agent_midi import STATE

    playing = {**STATE, "setlist": {"name": "gig", "song": 2}}
    assert switch_steps(playing, "lead") == [["down"], ["up", "lead", "--setlist", "gig", "--song", "2"]]
    assert "--setlist" not in switch_steps(STATE, "lead")[1]
    assert restart_arguments(playing)[1]["setlist"] == "gig" and restart_arguments(playing)[1]["song"] == 2
    assert "setlist" not in restart_arguments(STATE)[1], "a restart with none asks what it always asked"
    assert switched_state(playing, "lead", "/run/rigs/lead.json")["setlist"] == {"name": "gig", "song": 2}
    assert lifecycle_arguments("up", {"config_name": "x", "setlist": "gig", "song": 1}) == [
        "up", "x", "--setlist", "gig", "--song", "1"]
    assert lifecycle_arguments("up", {"config_name": "x", "setlist": "gig"})[-2:] == ["--song", "0"]
    for body, said in (({"song": 1}, "name the setlist too"), ({"setlist": "gig", "song": -1}, "from 0"),
                       ({"setlist": "gig", "song": True}, "from 0"), ({"setlist": "../x"}, "not a plain name")):
        with pytest.raises(Exception, match=said):
            lifecycle_arguments("up", {"config_name": "x", **body})
    command, options = parse_lifecycle(["up", "x", "--muted", "--setlist", "gig", "--song", "3"])
    assert command == "up" and options["setlist"] == "gig" and options["song"] == 3 and options["muted"]
    assert "setlist" not in parse_lifecycle(["up", "x"])[1]
    for args in (["up", "x", "--song", "3"], ["up", "x", "--setlist", "gig", "--song", "three"]):
        with pytest.raises(ValueError):
            parse_lifecycle(args)


def test_the_state_record_describe_and_status_say_the_setlist():
    import dataclasses

    from sushi_rig.rig import Launch, describe_rig, state_record, status_lines

    launch = Launch(root=None, config_name="x", config="/run/x.json", children=[], amp_model=None,
                    amp_values={}, amp_requested=True, amp_model_requested=None,
                    rig_source="config/rigs/x.yaml", machine_file=None, setlist="gig", song=2)
    record = state_record(launch, supervisor_pid=1234, pgid=1234, children={"sushi": 1235},
                          log_dir="/logs", started_at="2026-11-28T00:00:00+00:00")
    assert record["setlist"] == {"name": "gig", "song": 2}
    none = state_record(dataclasses.replace(launch, setlist=None), supervisor_pid=1234, pgid=1234,
                        children={}, log_dir="/logs", started_at="2026-11-28T00:00:00+00:00")
    assert "setlist" not in none
    described = describe_rig(record, alive=lambda pid: True, group_alive=lambda pgid: True, tap_record={})
    assert described["setlist"] == {"name": "gig", "song": 2}
    assert "  setlist    gig, at song 3: C steps through its songs" in status_lines(described)
    assert "setlist" not in describe_rig(none, alive=lambda pid: True, group_alive=lambda pgid: True,
                                         tap_record={})


def test_the_supervisors_own_record_keeps_the_setlist():
    from sushi_rig.rig import Launch
    from sushi_rig.supervisor import Supervisor

    launch = Launch(root=None, config_name="x", config="/run/x.json", children=[], amp_model=None,
                    amp_values={}, amp_requested=True, amp_model_requested=None,
                    rig_source="config/rigs/x.yaml", machine_file=None)
    supervisor = Supervisor()
    supervisor.keep_setlist(("gig", 1))  # nothing held: nothing to keep, and no error
    supervisor.held = SimpleNamespace(launch=launch, record={"config_name": "x", "muted": True})
    supervisor.keep_setlist(("gig", 1))
    assert supervisor.held.launch.setlist == "gig" and supervisor.held.launch.song == 1
    assert supervisor.held.record == {"config_name": "x", "muted": True, "setlist": {"name": "gig", "song": 1}}
    supervisor.keep_setlist(None)
    assert supervisor.held.launch.setlist is None and supervisor.held.record == {"config_name": "x", "muted": True}


def test_up_setlist_from_the_command_line_directly_and_through_the_agent(tmp_path):
    from sushi_rig.agent_client import lifecycle_request
    from sushi_rig.cli import _setlist_args

    S.write_new(tmp_path, "gig", S.dump(()).encode())
    args = SimpleNamespace(config_name="x", amp=True, amp_model=None, visualiser_tap=True,
                           setlist="gig", song=2)
    assert lifecycle_request("up", args)[1] == {"config_name": "x", "amp": True,
                                                "setlist": "gig", "song": 2}
    assert "setlist" not in lifecycle_request("up", SimpleNamespace(**{**vars(args), "setlist": None}))[1]
    assert _setlist_args(args, tmp_path) == {"setlist": "gig", "song": 2}
    assert _setlist_args(SimpleNamespace(setlist="gig", song=None), tmp_path) == {"setlist": "gig", "song": 0}
    assert _setlist_args(SimpleNamespace(setlist=None, song=None), tmp_path) == {}
    # PR #260's review: a typo, a path, a hidden file are refused before
    # anything starts, by the CLI direct and before it asks the agent alike.
    (S.folder(tmp_path) / ".hidden.yaml").write_text(S.dump(()))
    for bad, said in ((SimpleNamespace(setlist=None, song=1), "give the setlist too"),
                      (SimpleNamespace(setlist="gig", song=-1), "numbered from 0"),
                      (SimpleNamespace(setlist="gig.yaml", song=None), "no setlist of that name"),
                      (SimpleNamespace(setlist="../gig", song=None), "no setlist of that name"),
                      (SimpleNamespace(setlist=".hidden", song=None), "no setlist of that name")):
        with pytest.raises(SystemExit, match=said):
            _setlist_args(bad, tmp_path)


def test_the_command_line_checks_the_setlist_before_it_asks_the_agent(tmp_path, monkeypatch):
    """`--song` with no `--setlist` was dropped on the way to the agent while
    `--direct` refused it: both refuse it now, before either path."""
    from sushi_rig import agent_client, cli

    asked = []
    monkeypatch.setattr(agent_client, "route", lambda command, args: asked.append(command) or 0)
    for argv in (["up", "x", "--song", "2"], ["up", "x", "--setlist", "nope"]):
        with pytest.raises(SystemExit):
            cli.main(argv)
    assert asked == [], "the agent was never asked"


def test_a_state_files_setlist_that_is_not_a_plain_name_is_no_setlist():
    """PR #260's review: one in the state file made every switch by restart
    raise in `switch_steps`; it is now no setlist, dropped and said."""
    from sushi_rig.agent import switch_steps
    from sushi_rig.rig import restart_arguments
    from sushi_rig.supervisor import parse_lifecycle
    from test_agent_midi import STATE

    bad = {**STATE, "setlist": {"name": "../x", "song": 0}}
    assert S.playing(bad) is None and "not one" in S.dropped(bad)
    assert S.dropped(STATE) is None and S.dropped({**STATE, "setlist": {"name": "gig", "song": 0}}) is None
    assert "--setlist" not in switch_steps(bad, "lead")[1]
    assert "setlist" not in restart_arguments(bad)[1]
    with pytest.raises(ValueError):
        parse_lifecycle(["up", "x", "--setlist", ".hidden"])


def test_more_than_five_hundred_songs_are_refused():
    problems: list[str] = []
    assert S.parse_songs([{"rig": "clean"}] * (S.MAX_SONGS + 1), problems) == ()
    assert problems == [f"songs has {S.MAX_SONGS + 1} songs; a setlist has at most {S.MAX_SONGS}"]
    assert len(S.parse_songs([{"rig": "clean"}] * S.MAX_SONGS, [])) == S.MAX_SONGS


# --------------------------------------------------------------------------- #
# The files
# --------------------------------------------------------------------------- #

def test_the_folder_its_names_and_what_uses_a_rig(tmp_path):
    assert S.names(tmp_path) == []
    S.write_new(tmp_path, "gig", S.dump(songs("clean", "lead")).encode())
    S.write_new(tmp_path, "b-side", S.dump(songs("lead")).encode())
    (S.folder(tmp_path) / "broken.yaml").write_text("kind: [\n")
    (S.folder(tmp_path) / ".hidden.yaml").write_text(S.dump(songs("clean")))
    (S.folder(tmp_path) / S.BIN).mkdir()
    (S.folder(tmp_path) / S.BIN / "old-20261128T000000Z.yaml").write_text(S.dump(songs("clean")))
    assert S.names(tmp_path) == ["b-side", "broken", "gig"], "the bin and a hidden file are not listed"
    assert S.using(tmp_path, "clean") == ["gig"] and S.using(tmp_path, "lead") == ["b-side", "gig"]
    with pytest.raises(FileExistsError):
        S.write_new(tmp_path, "gig", b"")
    S.rename(tmp_path, "gig", "friday")
    assert S.names(tmp_path) == ["b-side", "broken", "friday"]
    with pytest.raises(FileExistsError):
        S.rename(tmp_path, "friday", "b-side")
    assert S.read(tmp_path, "b-side")[1] == songs("lead"), "nothing was moved over it"
    binned = S.to_bin(tmp_path, "friday", b"x")
    again = S.to_bin(tmp_path, "friday", b"y", now=None)
    assert binned.parent.name == S.BIN and binned != again
    assert (binned.parent / ".gitignore").read_text() == S.IGNORE


def test_up_refuses_a_setlist_name_that_is_not_one_before_compiling_anything(monkeypatch):
    from sushi_rig import rig

    monkeypatch.setattr(rig, "read_state", lambda: None)
    monkeypatch.setattr(rig, "port_is_open", lambda host, port: False)
    monkeypatch.setattr(rig, "prepare_rig", lambda *a, **k: pytest.fail("compiled"))
    with pytest.raises(rig.RigError, match="is not a setlist's name"):
        rig.prepare_launch("x", setlist="../gig")
