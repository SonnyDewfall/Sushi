"""Setlists in the agent (#224, part 2): the routes, C with a setlist playing,
the state file, the busy rules, Mute all across a song change, and Undo.

A setlist is config/setlists/<name>.yaml, a list of songs each naming a rig of
config/rigs/ (setlist.py, pinned on its own in test_setlist.py). The agent
follows one at a time, in the state file (`setlist: {name, song}`), and a song
change is a rig switch by the path `POST /rig/switch` takes, or, into the rig
already up, the state file alone.

Against the fake Sushi of test_agent.py, the fake ports of test_agent_midi.py,
and a runner that writes the state file from the `up` it is given as `up`
does (`StateRunner`), so a switch by restart is followed by what the next
rig's state file would say. Nothing here has switched a song on the rig.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

pytest.importorskip("aiohttp")

from sushi_rig import setlist as S  # noqa: E402
from sushi_rig.agent import Agent, Switching  # noqa: E402
from sushi_rig.supervisor import parse_lifecycle  # noqa: E402
from rig_fixtures import whole_plugins  # noqa: E402
from test_agent_midi import (  # noqa: E402
    FBV_PORT, RIG_UP, RIGS, STATE, PedalboardWorld, Rig, SwitchingRunner, log, midi_agent, press, served, settle,
    until,
)

MUTE = {"automatable": True, "value": 0.0, "min_domain_value": 0.0, "max_domain_value": 1.0}


class SetlistWorld(PedalboardWorld):
    """The pedalboard, with a state file written whole, as the real one is (a
    key taken out is gone)."""

    def switching(self):
        def write(state):
            self.state.clear()
            self.state.update(state)

        return Switching(compile=self.compile, read_config=lambda path: {"tracks": []},
                         write_config=lambda name, config: f"/run/rigs/{name}.json",
                         read_state=lambda: dict(self.state), write_state=write, plugins=whole_plugins)


class StateRunner(SwitchingRunner):
    """`down` clears the state file and `up` writes it from its arguments, as
    `rig.state_record` does: the rig, what was asked for, Mute all and the
    setlist. `restart` brings back what the state file says, as it does."""

    def __init__(self, rig, world):
        super().__init__(rig)
        self.world = world

    async def __call__(self, args):
        if args[0] == "restart":
            from sushi_rig.rig import restart_arguments

            name, options = restart_arguments(dict(self.world.state))
            self.calls.append(list(args))
            self.restarted.append((name, options))
            self._up(name, options)
            return self.outcome
        outcome = await super().__call__(args)
        if outcome.ok and args[0] == "down":
            self.world.state.clear()
        elif outcome.ok and args[0] == "up":
            _, options = parse_lifecycle(args)
            self._up(options["config_name"], options)
        return outcome

    restarted: list = []

    def _up(self, name, options):
        self.rig.described = dict(RIG_UP, config_name=name, rig=f"config/rigs/{name}.yaml")
        self.world.state.clear()
        self.world.state.update({
            "config_name": name, "rig": f"config/rigs/{name}.yaml", "config": f"/run/rigs/{name}.json",
            "tuner_requested": options.get("tuner", True), "amp_requested": options.get("amp", True),
            "amp_model_requested": options.get("amp_model"),
            **({"muted": True} if options.get("muted") else {}),
            **({"setlist": {"name": options["setlist"], "song": options.get("song", 0)}}
               if options.get("setlist") else {}),
        })


def rigs_and(root: Path, **setlists):
    """config/rigs/ with RIGS (and nothing in them: the fake compile reads
    none), and each setlist given as its songs."""
    (root / "config" / "rigs").mkdir(parents=True, exist_ok=True)
    for name in RIGS:
        (root / "config" / "rigs" / f"{name}.yaml").write_text(f"kind: rig\nname: {name}\n")
    for name, songs in setlists.items():
        S.write_new(root, name, S.dump(tuple(S.Song(*s) if isinstance(s, tuple) else S.Song(s)
                                             for s in songs)).encode())


def setlist_agent(tmp_path, playing=None, **setlists):
    """An agent on guitar_vocal, with the FBV's jobs, the files given, and
    the setlist `playing` (`(name, song)`) in the state file."""
    rigs_and(tmp_path, **setlists)
    world = SetlistWorld(raw=[])
    if playing is not None:
        world.state["setlist"] = S.record(*playing)
    rig = Rig(RIG_UP)
    runner = StateRunner(rig, world)
    runner.restarted = []
    agent, fake, _, _, _ = midi_agent(world, runner=runner)
    agent.describe = rig
    agent.root = tmp_path
    fake.info["master"] = {"mute": dict(MUTE), "gain": {**MUTE, "value": 0.833333}}
    return agent, fake, world, runner


async def body_of(response):
    return await response.json()


async def band(client):
    return (await (await client.get("/health")).json())["rig"].get("setlist")


GIG = ["clean", "lead", "guitar_vocal"]  # guitar_vocal, the rig up, is the last song


# --------------------------------------------------------------------------- #
# The files: list, read, create, save, rename, delete
# --------------------------------------------------------------------------- #

def test_a_setlist_is_made_empty_filled_read_renamed_and_deleted(tmp_path):
    agent, fake, world, runner = setlist_agent(tmp_path)

    async def test(client):
        assert await body_of(await client.get("/setlists")) == {"ok": True, "setlists": [], "playing": None}
        r = await client.post("/setlists/new", json={"name": "friday"})
        assert r.status == 200, await r.text()
        assert await r.json() == {"ok": True, "name": "friday", "file": "config/setlists/friday.yaml",
                                  "how": "created", "count": 0, "songs": []}
        assert S.read(tmp_path, "friday")[1] == ()
        r = await client.post("/setlists/friday/songs", json={"songs": [
            {"rig": "clean", "name": "Opener"}, {"rig": "lead"}, {"rig": "clean", "name": "Encore"}]})
        said = await r.json()
        assert r.status == 200 and said["how"] == "saved" and said["count"] == 3, said
        assert said["playing"] is False and said["song"] is None and "current" not in said
        read = await body_of(await client.get("/setlists/friday"))
        assert read["songs"] == [
            {"index": 0, "rig": "clean", "name": "Opener", "title": "Opener", "missing": False},
            {"index": 1, "rig": "lead", "name": None, "title": "lead", "missing": False},
            {"index": 2, "rig": "clean", "name": "Encore", "title": "Encore", "missing": False}]
        assert read["playing"] is False and read["song"] is None and read["count"] == 3
        listed = await body_of(await client.get("/setlists"))
        assert listed["setlists"] == [{"name": "friday", "file": "config/setlists/friday.yaml", "count": 3,
                                       "missing": 0, "problem": None}]
        r = await client.post("/setlists/friday/rename", json={"name": "saturday"})
        assert (await r.json())["how"] == "renamed" and S.names(tmp_path) == ["saturday"]
        r = await client.post("/setlists/saturday/delete")
        said = await r.json()
        assert r.status == 200 and said["how"] == "deleted" and S.names(tmp_path) == []
        assert said["binned"]["file"].startswith("config/setlists/.deleted/saturday-")
        assert (tmp_path / said["binned"]["file"]).read_bytes().startswith(S.HEADER.encode())
        assert runner.calls == [] and fake.writes() == [], "nothing played"

    served(agent, test)


def test_a_song_whose_rig_is_gone_reads_as_missing(tmp_path):
    agent, *_ = setlist_agent(tmp_path, gig=["clean", "deleted-rig"])

    async def test(client):
        songs = (await body_of(await client.get("/setlists/gig")))["songs"]
        assert [s["missing"] for s in songs] == [False, True]
        assert (await body_of(await client.get("/setlists")))["setlists"][0]["missing"] == 1

    served(agent, test)


def test_the_files_refusals(tmp_path):
    agent, *_ = setlist_agent(tmp_path, gig=["clean"])
    (tmp_path / "config" / "setlists" / "broken.yaml").write_text("kind: setlist\nschema_version: 9\nsongs: x\n")

    async def test(client):
        async def answer(method, path, json=None, status=409):
            r = await client.request(method, path, json=json)
            body = await r.json()
            assert r.status == status, (path, body)
            return body

        assert (await answer("POST", "/setlists/new", {"name": "gig"}))["code"] == "taken"
        assert (await answer("POST", "/setlists/new", {"name": "Bad Name"}))["code"] == "name"
        assert "setlist name" in (await answer("POST", "/setlists/new", {"name": "Bad Name"}))["reason"]
        assert "'name' is required" in (await answer("POST", "/setlists/new", {}, status=400))["reason"]
        await answer("POST", "/setlists/new", {"name": "x", "other": 1}, status=400)
        await answer("GET", "/setlists/nope", status=404)
        await answer("POST", "/setlists/nope/songs", {"songs": []}, status=404)
        assert (await answer("GET", "/setlists/..%2Fx"))["code"] == "name"
        broken = await answer("GET", "/setlists/broken")
        assert broken["code"] == "invalid" and len(broken["problems"]) == 2, broken
        listed = await body_of(await client.get("/setlists"))
        assert "schema_version 9" in next(s for s in listed["setlists"] if s["name"] == "broken")["problem"]
        bad = await answer("POST", "/setlists/gig/songs", {"songs": [{"rig": "a/b"}, {"name": "x"}]}, status=400)
        assert len(bad["problems"]) == 2 and "song 1: rig must be" in bad["problems"][0]
        await answer("POST", "/setlists/gig/songs", {"songs": "clean"}, status=400)
        await answer("POST", "/setlists/gig/songs", {"songs": [{"rig": "clean"}], "song": 3}, status=400)
        assert (await answer("POST", "/setlists/gig/songs", {"songs": [{"rig": "clean"}], "song": 0}))["code"] == \
            "not_playing"
        assert (await answer("POST", "/setlists/gig/rename", {"name": "broken"}))["code"] == "taken"
        await answer("POST", "/setlists/gig/rename", {"name": "gig"}, status=400)
        assert S.read(tmp_path, "gig")[1] == (S.Song("clean"),), "nothing refused was written"

    served(agent, test)


def test_saving_the_same_songs_changes_nothing_and_is_no_undo_step(tmp_path):
    agent, *_ = setlist_agent(tmp_path, gig=["clean", "lead"])

    async def test(client):
        r = await client.post("/setlists/gig/songs", json={"songs": [{"rig": "clean"}, {"rig": "lead"}]})
        assert (await r.json())["how"] == "unchanged"
        assert (await body_of(await client.get("/undo")))["next"] is None

    served(agent, test)


# --------------------------------------------------------------------------- #
# Play, Next, Back, Go to, Leave
# --------------------------------------------------------------------------- #

def test_play_switches_to_the_songs_rig_and_the_state_file_names_both(tmp_path):
    agent, fake, world, runner = setlist_agent(tmp_path, gig=GIG)

    async def test(client):
        r = await client.post("/rig/setlist/play", json={"setlist": "gig", "song": 1})
        said = await r.json()
        assert r.status == 200, said
        assert said["how"] == "restart" and said["rig"] == "lead" and said["previous"] == "guitar_vocal"
        assert (said["setlist"], said["song"], said["count"], said["title"], said["was"]) == ("gig", 1, 3, "lead",
                                                                                             None)
        assert runner.calls == [["down"], ["up", "lead", "--setlist", "gig", "--song", "1"]]
        assert world.state["setlist"] == {"name": "gig", "song": 1} and world.state["config_name"] == "lead"
        said = await band(client)
        rig_as_is = {k: said.pop(k) for k in ("kept_live_edits", "file_changed")}
        assert said == {
            "name": "gig", "song": 1, "count": 3, "title": "lead", "rig": "lead", "missing": False,
            "next": {"song": 2, "title": "guitar_vocal", "rig": "guitar_vocal"},
            "back": {"song": 0, "title": "clean", "rig": "clean"}, "on_song": True, "problem": None}
        assert rig_as_is["kept_live_edits"] is False
        (entry,) = await log(client)
        assert entry["op"] == "rig" and entry["args"]["setlist"] == "gig" and entry["args"]["song"] == 1
        assert (await body_of(await client.get("/undo")))["next"] is None, "a song change is not an Undo step"
        listed = await body_of(await client.get("/setlists"))
        assert listed["playing"] == {"name": "gig", "song": 1}
        assert (await body_of(await client.get("/setlists/gig")))["song"] == 1

    served(agent, test)


def test_play_with_no_song_starts_at_the_first_song_whose_rig_is_there(tmp_path):
    agent, fake, world, runner = setlist_agent(tmp_path, gig=["gone", "lead", "clean"])

    async def test(client):
        r = await client.post("/rig/setlist/play", json={"setlist": "gig"})
        assert r.status == 200 and (await r.json())["song"] == 1
        assert runner.calls[-1][:2] == ["up", "lead"]

    served(agent, test)


def test_next_goes_round_from_the_last_song_to_the_first_and_skips_missing_ones(tmp_path):
    agent, fake, world, runner = setlist_agent(tmp_path, playing=("gig", 2), gig=["gone", "lead", "guitar_vocal"])

    async def test(client):
        r = await client.post("/rig/setlist/next")
        said = await r.json()
        assert r.status == 200 and said["song"] == 1 and said["rig"] == "lead", said
        assert said["was"] == 2
        assert world.state["setlist"] == {"name": "gig", "song": 1}

    served(agent, test)


def test_a_song_on_the_rig_already_up_moves_the_song_and_switches_nothing(tmp_path):
    """guitar_vocal plays; the next song is guitar_vocal again: the state file
    moves to it, nothing stops, nothing is logged."""
    agent, fake, world, runner = setlist_agent(tmp_path, playing=("gig", 0), gig=["guitar_vocal", "guitar_vocal"])

    async def test(client):
        r = await client.post("/rig/setlist/next")
        said = await r.json()
        assert r.status == 200 and said["how"] == "same rig" and said["song"] == 1, said
        assert runner.calls == [] and fake.writes() == [] and await log(client) == []
        assert world.state["setlist"] == {"name": "gig", "song": 1}
        assert world.state["config_name"] == "guitar_vocal"

    served(agent, test)


def test_every_song_missing_is_refused_and_says_why(tmp_path):
    agent, fake, world, runner = setlist_agent(tmp_path, playing=("gig", 0), gig=["gone", "away"])

    async def test(client):
        r = await client.post("/rig/setlist/next")
        said = await r.json()
        assert r.status == 409 and said["code"] == "all_missing", said
        assert "every song of gig is missing" in said["reason"]
        assert runner.calls == [] and world.state["setlist"] == {"name": "gig", "song": 0}
        assert (await band(client))["next"] is None

    served(agent, test)


def test_back_goes_to_the_song_before_and_stops_at_the_first(tmp_path):
    agent, fake, world, runner = setlist_agent(tmp_path, playing=("gig", 2), gig=["lead", "gone", "guitar_vocal"])

    async def test(client):
        r = await client.post("/rig/setlist/back")
        assert r.status == 200 and (await r.json())["song"] == 0, "past the missing song"
        r = await client.post("/rig/setlist/back")
        said = await r.json()
        assert r.status == 409 and said["code"] == "first", said
        assert world.state["setlist"] == {"name": "gig", "song": 0}
        assert len(runner.calls) == 2, "one switch, no wrap"

    served(agent, test)


def test_back_round_goes_from_the_first_song_to_the_last_as_the_band_says(tmp_path):
    """The stage's Back (#224's part 4): `"round": true` goes round from the
    first song to the last, skipping missing songs, where /health's band
    said it would; without it, Back still stops at the first."""
    agent, fake, world, runner = setlist_agent(tmp_path, playing=("gig", 0), gig=["guitar_vocal", "lead", "gone"])

    async def test(client):
        assert (await band(client))["back"] == {"song": 1, "title": "lead", "rig": "lead"}
        r = await client.post("/rig/setlist/back")
        assert r.status == 409 and (await r.json())["code"] == "first"
        r = await client.post("/rig/setlist/back", json={"round": True})
        said = await r.json()
        assert r.status == 200 and said["song"] == 1 and said["rig"] == "lead" and said["was"] == 0, said
        assert world.state["setlist"] == {"name": "gig", "song": 1}
        assert (await body_of(await client.get("/undo")))["next"] is None, "not an Undo step"
        assert (await band(client))["back"]["song"] == 0
        for bad in ({"round": 1}, {"round": "yes"}, {"wrap": True}):
            r = await client.post("/rig/setlist/back", json=bad)
            assert r.status == 400, bad
        assert world.state["setlist"] == {"name": "gig", "song": 1}

    served(agent, test)


def test_back_round_with_one_song_there_is_refused_only(tmp_path):
    agent, fake, world, runner = setlist_agent(tmp_path, playing=("gig", 0), gig=["guitar_vocal", "gone"])

    async def test(client):
        shown = await band(client)
        assert shown["back"] is None and "only song" in shown["back_why"]
        r = await client.post("/rig/setlist/back", json={"round": True})
        said = await r.json()
        assert r.status == 409 and said["code"] == "only", said
        assert runner.calls == []

    served(agent, test)


def jump(song, setlist="gig", current=0, songs=("guitar_vocal", "lead", "clean")):
    return {"song": song, "base": {"setlist": setlist, "song": current, "songs": [{"rig": r} for r in songs]}}


def test_a_jump_with_its_base_goes_to_the_song_when_nothing_changed(tmp_path):
    """The stage's list (#224's part 4 review): a jump says what it was
    chosen from, and is made when that is still so."""
    agent, fake, world, runner = setlist_agent(tmp_path, playing=("gig", 0), gig=["guitar_vocal", "lead", "clean"])

    async def test(client):
        r = await client.post("/rig/setlist/song", json=jump(2))
        said = await r.json()
        assert r.status == 200 and said["song"] == 2 and said["rig"] == "clean" and said["was"] == 0, said
        assert world.state["setlist"] == {"name": "gig", "song": 2}
        assert (await body_of(await client.get("/undo")))["next"] is None, "not an Undo step"

    served(agent, test)


@pytest.mark.parametrize("what", ["left", "another", "moved on", "reordered", "renamed song"])
def test_a_jump_whose_base_is_no_longer_so_is_refused_changed_and_switches_nothing(tmp_path, what):
    """Each way the list a jump was chosen from can be out of date: Leave,
    another setlist played, C pressed, the songs reordered or edited by
    hand. Without `base` each would have played whatever is song 2 now."""
    agent, fake, world, runner = setlist_agent(tmp_path, playing=("gig", 0), gig=["guitar_vocal", "lead", "clean"],
                                               other=["lead", "clean"])
    if what == "left":
        del world.state["setlist"]
    elif what == "another":
        world.state["setlist"] = S.record("other", 0)
    elif what == "moved on":
        world.state["setlist"] = S.record("gig", 1)
    elif what == "reordered":
        S.write(tmp_path, "gig", S.dump((S.Song("guitar_vocal"), S.Song("clean"), S.Song("lead"))).encode())
    else:
        S.write(tmp_path, "gig", S.dump((S.Song("guitar_vocal"), S.Song("lead"), S.Song("clean", "Encore"))).encode())
    before = dict(world.state)

    async def test(client):
        r = await client.post("/rig/setlist/song", json=jump(2))
        said = await r.json()
        assert r.status == 409 and said["code"] == "changed", said
        assert "nothing was switched" in said["reason"]
        assert runner.calls == [] and fake.writes() == [] and world.state == before

    served(agent, test)


def test_a_jump_base_that_is_not_one_is_400_and_one_without_base_is_as_before(tmp_path):
    agent, fake, world, runner = setlist_agent(tmp_path, playing=("gig", 0), gig=["guitar_vocal", "lead", "clean"])

    async def test(client):
        for base in ({"setlist": "gig", "song": 0}, {"setlist": "gig", "song": -1, "songs": []},
                     {"setlist": "gig", "song": True, "songs": []}, {"setlist": "../x", "song": 0, "songs": []},
                     {"setlist": "gig", "song": 0, "songs": [{"tempo": 1}]},
                     {"setlist": "gig", "song": 0, "songs": [], "extra": 1}, []):
            r = await client.post("/rig/setlist/song", json={"song": 1, "base": base})
            assert r.status == 400, (base, await r.json())
        assert world.state["setlist"] == {"name": "gig", "song": 0}
        r = await client.post("/rig/setlist/song", json={"song": 1})
        assert r.status == 200 and (await r.json())["song"] == 1
        # And with none playing and no base, still `none`.
        del world.state["setlist"]
        r = await client.post("/rig/setlist/song", json={"song": 1})
        assert r.status == 409 and (await r.json())["code"] == "none"

    served(agent, test)


def test_a_play_with_its_base_goes_when_the_songs_are_as_shown_and_is_refused_changed_when_not(tmp_path):
    """SONGGUARD: the desk's Go on a setlist that is not playing says the
    songs it was chosen from, as a jump does. The same songs, it plays at
    once; reordered or edited by hand since, it is refused `changed` and
    nothing switches, where without `base` it played whatever is that song
    now."""
    agent, fake, world, runner = setlist_agent(tmp_path, gig=["guitar_vocal", "lead", "clean"])
    shown = [{"rig": "guitar_vocal"}, {"rig": "lead"}, {"rig": "clean"}]

    async def test(client):
        S.write(tmp_path, "gig", S.dump((S.Song("guitar_vocal"), S.Song("clean"), S.Song("lead"))).encode())
        before = dict(world.state)
        r = await client.post("/rig/setlist/play", json={"setlist": "gig", "song": 2, "base": {"songs": shown}})
        said = await r.json()
        assert r.status == 409 and said["code"] == "changed", said
        assert "gig's songs have changed" in said["reason"] and "nothing was switched" in said["reason"]
        assert runner.calls == [] and fake.writes() == [] and world.state == before
        r = await client.post("/rig/setlist/play", json={"setlist": "gig", "song": 2,
                                                        "base": {"songs": [shown[0], shown[2], shown[1]]}})
        said = await r.json()
        assert r.status == 200 and said["song"] == 2 and said["rig"] == "lead", said
        assert world.state["setlist"] == {"name": "gig", "song": 2}

    served(agent, test)


def test_a_play_base_is_read_as_one_whatever_is_inside_it(tmp_path):
    """`base` as Play reads it (the review of #314: this test was all 400s,
    which master gave as well, base being a key nobody read there). What is
    wrong inside a base is said, 400, and nothing plays; an empty list of
    songs is a base, refused `changed` for a setlist that has songs; songs
    named twice are compared as they stand; and the base as the file is
    plays. Without `base`, as before."""
    agent, fake, world, runner = setlist_agent(tmp_path, gig=["lead", "lead", "clean"])
    as_read = [{"rig": "lead"}, {"rig": "lead"}, {"rig": "clean"}]

    async def test(client):
        async def play(base, song=1):
            r = await client.post("/rig/setlist/play", json={"setlist": "gig", "song": song, "base": base})
            return r.status, await r.json()

        for base, says in (({}, "base.songs required"), ({"songs": [{"tempo": 1}]}, "base cannot be read"),
                           ({"songs": [], "setlist": "gig"}, "nobody reads base.setlist"),
                           ({"songs": "gig"}, "base cannot be read"),
                           ({"songs": as_read, "playing": 5}, "base.playing is the setlist shown playing"),
                           ({"songs": as_read, "playing": "../gig"}, "base.playing is the setlist shown playing")):
            status, said = await play(base)
            assert status == 400 and says in said["reason"], (base, said)
        status, said = await play([])
        assert status == 400 and "base must be an object" in said["reason"], said
        assert "setlist" not in world.state and runner.calls == [] and fake.writes() == []
        status, said = await play({"songs": []})
        assert status == 409 and said["code"] == "changed", said
        status, said = await play({"songs": as_read[:2]})
        assert status == 409 and said["code"] == "changed", said
        assert "setlist" not in world.state and runner.calls == [] and fake.writes() == []
        # Named twice, as the file has it: the song asked for plays.
        status, said = await play({"songs": as_read, "playing": None}, song=2)
        assert status == 200 and said["song"] == 2 and said["rig"] == "clean", said
        assert world.state["setlist"] == {"name": "gig", "song": 2}
        status, said = await play({"songs": as_read, "playing": "gig"}, song=1)
        assert status == 200 and said["song"] == 1 and said["rig"] == "lead", said
        assert world.state["setlist"] == {"name": "gig", "song": 1}
        r = await client.post("/rig/setlist/play", json={"setlist": "gig", "song": 0})
        assert r.status == 200 and (await r.json())["song"] == 0

    served(agent, test)


@pytest.mark.parametrize("since", ["C pressed", "left", "another played", "none shown, gig played"])
def test_a_play_base_says_the_setlist_shown_playing_never_its_song(tmp_path, since):
    """The review of #314: Go after a press of C the page has not seen yet
    plays at once (the song playing is never in a Play's base); after a
    Leave, or another setlist played, since the list was shown, it is
    refused `changed` and nothing switches."""
    agent, fake, world, runner = setlist_agent(tmp_path, playing=("gig", 0), gig=["guitar_vocal", "lead", "clean"],
                                               other=["guitar_vocal", "clean"])
    as_read = [{"rig": "guitar_vocal"}, {"rig": "lead"}, {"rig": "clean"}]
    shown = None if since.startswith("none shown") else "gig"

    async def test(client):
        if since == "C pressed":
            r = await client.post("/rig/setlist/next")
        elif since == "left":
            r = await client.post("/rig/setlist/leave")
        elif since == "another played":
            r = await client.post("/rig/setlist/play", json={"setlist": "other", "song": 0})
        else:
            r = await client.post("/rig/setlist/play", json={"setlist": "gig", "song": 0})
        assert r.status == 200, await r.json()
        before, calls = dict(world.state), list(runner.calls)
        r = await client.post("/rig/setlist/play", json={"setlist": "gig", "song": 2,
                                                        "base": {"songs": as_read, "playing": shown}})
        said = await r.json()
        if since == "C pressed":
            assert r.status == 200 and said["song"] == 2 and said["rig"] == "clean", said
            assert world.state["setlist"] == {"name": "gig", "song": 2}
            return
        assert r.status == 409 and said["code"] == "changed", said
        assert "nothing was switched" in said["reason"], said
        assert world.state == before and runner.calls == calls

    served(agent, test)


def test_go_to_a_song_and_its_refusals(tmp_path):
    agent, fake, world, runner = setlist_agent(tmp_path, playing=("gig", 0), gig=["guitar_vocal", "gone", "clean"])

    async def test(client):
        for song, code in ((1, "missing"), (3, "range")):
            r = await client.post("/rig/setlist/song", json={"song": song})
            assert r.status == 409 and (await r.json())["code"] == code
        assert (await client.post("/rig/setlist/song", json={"song": -1})).status == 400
        assert (await client.post("/rig/setlist/song", json={})).status == 400
        r = await client.post("/rig/setlist/song", json={"song": 2})
        assert r.status == 200 and (await r.json())["rig"] == "clean"
        assert world.state["setlist"] == {"name": "gig", "song": 2}

    served(agent, test)


def test_leave_stops_following_and_keeps_the_rig_up(tmp_path):
    agent, fake, world, runner = setlist_agent(tmp_path, playing=("gig", 1), gig=GIG)

    async def test(client):
        r = await client.post("/rig/setlist/leave")
        assert await r.json() == {"ok": True, "how": "left", "was": {"name": "gig", "song": 1}}
        assert "setlist" not in world.state and world.state["config_name"] == "guitar_vocal"
        assert runner.calls == [] and fake.writes() == []
        assert await band(client) is None
        r = await client.post("/rig/setlist/leave")
        assert await r.json() == {"ok": True, "how": "none", "was": None}, "nothing to leave is not refused"
        r = await client.post("/rig/setlist/next")
        assert r.status == 409 and (await r.json())["code"] == "none"

    served(agent, test)


def test_song_changes_need_a_rig_up_and_a_setlist_there(tmp_path):
    agent, fake, world, runner = setlist_agent(tmp_path, gig=GIG)
    agent.describe = lambda: {"verdict": "absent", "running": False, "message": "No rig is running."}

    async def test(client):
        r = await client.post("/rig/setlist/play", json={"setlist": "gig"})
        assert r.status == 409 and (await r.json())["code"] == "not_running"

    served(agent, test)
    agent, fake, world, runner = setlist_agent(tmp_path / "b")

    async def gone(client):
        r = await client.post("/rig/setlist/play", json={"setlist": "nope"})
        assert r.status == 409 and (await r.json())["code"] == "gone"
        assert (await client.post("/rig/setlist/play", json={})).status == 400

    served(agent, gone)


def test_a_song_change_while_another_switch_or_lifecycle_command_runs_is_refused_not_queued(tmp_path):
    agent, fake, world, runner = setlist_agent(tmp_path, playing=("gig", 0), gig=GIG)

    async def test(client):
        async with agent._lock:
            agent.busy = "switch"
            for path in ("/rig/setlist/next", "/rig/setlist/back", "/rig/setlist/leave"):
                r = await client.post(path)
                assert r.status == 409 and (await r.json())["code"] == "busy", path
            r = await client.post("/rig/setlist/play", json={"setlist": "gig"})
            assert r.status == 409 and (await r.json())["code"] == "busy"
            r = await client.post("/setlists/gig/songs", json={"songs": []})
            assert r.status == 409 and (await r.json())["code"] == "busy", "an edit waits for no switch either"
            agent.busy = None
        await asyncio.sleep(0.05)
        assert runner.calls == [] and world.state["setlist"] == {"name": "gig", "song": 0}

    served(agent, test)


# --------------------------------------------------------------------------- #
# C on the board
# --------------------------------------------------------------------------- #

def test_c_with_a_setlist_playing_steps_to_the_next_song(tmp_path):
    agent, fake, world, runner = setlist_agent(tmp_path, playing=("gig", 0), gig=["guitar_vocal", "clean"])

    async def test(client):
        await agent.midi_adopt()
        await until(lambda: FBV_PORT in world.named and agent._midi["state"] == "listening")
        press(world.named[FBV_PORT], 22)
        await until(lambda: len(runner.calls) == 2)
        await settle(agent)
        assert runner.calls == [["down"], ["up", "clean", "--setlist", "gig", "--song", "1"]]
        (entry,) = await log(client)
        assert entry["source"] == "midi" and entry["control"] == "c"
        assert entry["args"]["setlist"] == "gig" and entry["args"]["song"] == 1
        assert agent._midi["last_error"] is None
        # C again, on the last song: round to the first, guitar_vocal, not
        # the next rig by name (lead).
        await until(lambda: agent._midi["state"] == "listening" and FBV_PORT in world.named)
        await until(lambda: len(world.ports) == 2)
        await asyncio.sleep(0.06)
        press(world.ports[-1], 22)
        await until(lambda: len(runner.calls) == 4)
        await settle(agent)
        assert runner.calls[-1][:2] == ["up", "guitar_vocal"] and world.state["setlist"]["song"] == 0

    served(agent, test)


def test_c_onto_a_song_on_the_rig_already_up_moves_the_song_and_says_so(tmp_path):
    agent, fake, world, runner = setlist_agent(tmp_path, playing=("gig", 0),
                                               gig=["guitar_vocal", ("guitar_vocal", "Second")])

    async def test(client):
        await agent.midi_adopt()
        await until(lambda: FBV_PORT in world.named and agent._midi["state"] == "listening")
        press(world.named[FBV_PORT], 22)
        await until(lambda: world.state["setlist"]["song"] == 1)
        await settle(agent)
        assert runner.calls == [] and await log(client) == []
        assert agent._midi["last"]["action"] == "c: song 2 of gig, Second (guitar_vocal, same rig)"
        assert agent._midi["state"] == "listening" and not world.ports[-1].closed.is_set(), "nothing stopped"

    served(agent, test)


def test_an_older_machine_files_previous_rig_steps_back_through_the_songs(tmp_path):
    """A's `previous-rig`, from a machine file written before #224: while a
    setlist plays it is Back, stopping at the first song."""
    from sushi_rig import midi_listener

    agent, fake, world, runner = setlist_agent(tmp_path, playing=("gig", 2), gig=["lead", "clean", "guitar_vocal"])

    async def test(client):
        await agent.midi_adopt()
        await until(lambda: agent._midi["state"] == "listening")
        agent._midi_switch_pending = True
        await agent._midi_act(agent._midi_generation, midi_listener.StepRig("a", "previous"), feed=0,
                              switching=True)
        await settle(agent)
        assert runner.calls[-1][:2] == ["up", "clean"] and world.state["setlist"]["song"] == 1
        await until(lambda: agent._midi["state"] == "listening")
        await agent._midi_act(agent._midi_generation, midi_listener.StepRig("a", "previous"), feed=0)
        assert world.state["setlist"]["song"] == 0
        await until(lambda: agent._midi["state"] == "listening")
        await agent._midi_act(agent._midi_generation, midi_listener.StepRig("a", "previous"), feed=0)
        assert "the first song of gig" in agent._midi["last_error"]["message"]
        assert world.state["setlist"]["song"] == 0 and len(runner.calls) == 4

    served(agent, test)


def test_c_with_no_setlist_playing_steps_the_rigs_as_before(tmp_path):
    agent, fake, world, runner = setlist_agent(tmp_path, gig=["clean"])

    async def test(client):
        await agent.midi_adopt()
        await until(lambda: FBV_PORT in world.named and agent._midi["state"] == "listening")
        press(world.named[FBV_PORT], 22)
        await until(lambda: len(runner.calls) == 2)
        await settle(agent)
        assert runner.calls == [["down"], ["up", "lead"]]

    served(agent, test)


def test_c_with_every_song_missing_is_refused_and_said(tmp_path):
    agent, fake, world, runner = setlist_agent(tmp_path, playing=("gig", 0), gig=["gone"])

    async def test(client):
        await agent.midi_adopt()
        await until(lambda: FBV_PORT in world.named and agent._midi["state"] == "listening")
        press(world.named[FBV_PORT], 22)
        await until(lambda: agent._midi["last_error"])
        await settle(agent)
        assert "every song of gig is missing" in agent._midi["last_error"]["message"]
        assert runner.calls == []

    served(agent, test)


def test_c_while_a_lifecycle_command_holds_the_rig_is_refused_with_a_setlist_playing(tmp_path):
    from sushi_rig import midi_listener

    agent, fake, world, runner = setlist_agent(tmp_path, playing=("gig", 0), gig=GIG)

    async def test(client):
        await agent.midi_adopt()
        await until(lambda: FBV_PORT in world.named and agent._midi["state"] == "listening")
        async with agent._lock:
            agent.busy = "restart"
            agent._midi_heard(agent._midi_generation, midi_listener.Message("cc", 0, 22, 127), feed=0)
            agent.busy = None
        assert "busy: 'restart'" in agent._midi["last_error"]["message"]
        await settle(agent)
        assert runner.calls == [] and world.state["setlist"]["song"] == 0

    served(agent, test)


# --------------------------------------------------------------------------- #
# Held through a restart, a switch, and an agent restart
# --------------------------------------------------------------------------- #

def test_a_restart_comes_back_following_the_setlist_at_its_song(tmp_path):
    agent, fake, world, runner = setlist_agent(tmp_path, playing=("gig", 2), gig=GIG)

    async def test(client):
        r = await client.post("/rig/restart", json={"discard": True})
        assert r.status == 200, await r.text()
        (restarted,) = runner.restarted
        assert restarted[1]["setlist"] == "gig" and restarted[1]["song"] == 2
        assert world.state["setlist"] == {"name": "gig", "song": 2}
        assert (await band(client))["song"] == 2

    served(agent, test)


def test_a_switch_from_the_page_keeps_following_the_setlist_at_its_song(tmp_path):
    """Another rig from the picker (or a Program Change) mid-song: the setlist
    stays where it was, and C goes on to the song after; /health says the rig
    up is not the song's."""
    agent, fake, world, runner = setlist_agent(tmp_path, playing=("gig", 2), gig=GIG)

    async def test(client):
        r = await client.post("/rig/switch", json={"config_name": "lead"})
        assert r.status == 200
        assert runner.calls[-1] == ["up", "lead", "--setlist", "gig", "--song", "2"]
        said = await band(client)
        assert said["song"] == 2 and said["rig"] == "guitar_vocal" and said["on_song"] is False
        r = await client.post("/rig/setlist/next")
        assert (await r.json())["song"] == 0 and world.state["config_name"] == "clean"

    served(agent, test)


def test_a_song_change_by_restart_that_fails_brings_the_previous_rig_back_at_its_song(tmp_path):
    from sushi_rig.supervisor import Outcome

    agent, fake, world, runner = setlist_agent(tmp_path, playing=("gig", 2), gig=GIG)

    async def failing(args, real=runner.__call__):
        if args[:2] == ["up", "clean"]:
            runner.calls.append(list(args))
            return Outcome(False, 1, "", "clean would not come up")
        return await real(args)

    agent.run = failing

    async def test(client):
        r = await client.post("/rig/setlist/next")
        said = await r.json()
        assert r.status == 409 and said["ok"] is False, said
        assert runner.calls[-1] == ["up", "guitar_vocal", "--setlist", "gig", "--song", "2"]
        assert world.state["setlist"] == {"name": "gig", "song": 2}

    served(agent, test)


def test_an_agent_started_again_reads_the_setlist_from_the_state_file(tmp_path):
    agent, fake, world, runner = setlist_agent(tmp_path, playing=("gig", 1), gig=GIG)
    again = Agent(describe=agent.describe, run=runner, live=fake, switching=world.switching(), root=tmp_path)

    async def test(client):
        assert (await band(client))["song"] == 1
        r = await client.post("/rig/setlist/next")
        assert (await r.json())["song"] == 2 and (await r.json())["how"] == "same rig"

    served(again, test)


def test_health_says_a_playing_setlist_whose_file_went(tmp_path):
    agent, fake, world, runner = setlist_agent(tmp_path, playing=("gig", 1), gig=GIG)
    S.path_of(tmp_path, "gig").unlink()

    async def test(client):
        said = await band(client)
        assert said["name"] == "gig" and said["count"] is None and "not there" in said["problem"]
        r = await client.post("/rig/setlist/next")
        assert r.status == 409 and (await r.json())["code"] == "gone"

    served(agent, test)


# --------------------------------------------------------------------------- #
# Mute all across a song change
# --------------------------------------------------------------------------- #

def test_mute_all_holds_across_a_song_change_by_restart(tmp_path):
    agent, fake, world, runner = setlist_agent(tmp_path, playing=("gig", 2), gig=GIG)

    async def test(client):
        assert (await client.post("/rig/mute", json={"muted": True})).status == 200
        r = await client.post("/rig/setlist/next")
        assert r.status == 200
        assert runner.calls[-1] == ["up", "clean", "--muted", "--setlist", "gig", "--song", "0"]
        assert world.state["muted"] is True and world.state["setlist"]["song"] == 0

    served(agent, test)


def test_a_song_change_switches_live_where_it_can_and_mute_all_holds(tmp_path):
    """electric-delay to electric-octave-up, live (test_agent.py's pair), muted
    first: the master's mute is never planned by a live switch, so the next
    song plays muted, and the state file names the song with the rig."""
    from test_agent import switch_agent

    agent, fake, world, runner = switch_agent("electric-delay")
    rigs = tmp_path / "config" / "rigs"
    rigs.mkdir(parents=True)
    for name in ("electric-delay", "electric-octave-up"):
        (rigs / f"{name}.yaml").write_text("kind: rig\n")
    S.write_new(tmp_path, "gig", S.dump((S.Song("electric-delay"), S.Song("electric-octave-up", "Two"))).encode())
    agent.root = tmp_path
    world.state["setlist"] = S.record("gig", 0)
    kept = []
    agent.supervisor.keep_setlist = kept.append

    async def test(client):
        assert (await client.post("/rig/mute", json={"muted": True})).status == 200
        assert fake.values["master"]["mute"] == 1.0
        r = await client.post("/rig/setlist/next")
        said = await r.json()
        assert r.status == 200 and said["how"] == "live" and said["title"] == "Two", said
        assert runner.calls == [], "nothing restarted"
        assert fake.values["master"]["mute"] == 1.0, "still muted"
        assert world.state["config_name"] == "electric-octave-up" and world.state["muted"] is True
        assert world.state["setlist"] == {"name": "gig", "song": 1}
        assert kept == [("gig", 1)], "and in the supervisor's own record"

    served(agent, test)


# --------------------------------------------------------------------------- #
# Editing the playing setlist
# --------------------------------------------------------------------------- #

def test_an_edit_of_the_playing_setlist_keeps_the_current_song_on_its_entry(tmp_path):
    agent, fake, world, runner = setlist_agent(tmp_path, playing=("gig", 2), gig=GIG)

    async def test(client):
        # guitar_vocal (current) moved to the front.
        r = await client.post("/setlists/gig/songs", json={"songs": [
            {"rig": "guitar_vocal"}, {"rig": "clean"}, {"rig": "lead"}]})
        said = await r.json()
        assert said["current"] == {"how": "kept", "song": 0, "was": 2} and said["song"] == 0
        assert world.state["setlist"] == {"name": "gig", "song": 0}
        # Removed: the song that followed it is current; nothing switches.
        r = await client.post("/setlists/gig/songs", json={"songs": [{"rig": "clean"}, {"rig": "lead"}]})
        assert (await r.json())["current"] == {"how": "removed", "song": 0, "was": 0}
        assert world.state["setlist"]["song"] == 0 and world.state["config_name"] == "guitar_vocal"
        # Asked: the page says which song is current.
        r = await client.post("/setlists/gig/songs", json={"songs": [{"rig": "clean"}, {"rig": "lead"}], "song": 1})
        assert (await r.json())["current"]["how"] == "asked" and world.state["setlist"]["song"] == 1
        # Emptied: the setlist stops playing, the rig stays.
        r = await client.post("/setlists/gig/songs", json={"songs": []})
        said = await r.json()
        assert said["current"]["how"] == "emptied" and said["playing"] is False
        assert "setlist" not in world.state
        assert runner.calls == []

    served(agent, test)


def test_the_playing_setlist_is_renamed_with_the_state_file_and_not_deleted(tmp_path):
    agent, fake, world, runner = setlist_agent(tmp_path, playing=("gig", 1), gig=GIG)

    async def test(client):
        r = await client.post("/setlists/gig/rename", json={"name": "tour"})
        assert (await r.json())["playing"] is True
        assert world.state["setlist"] == {"name": "tour", "song": 1}
        r = await client.post("/setlists/tour/delete")
        said = await r.json()
        assert r.status == 409 and said["code"] == "playing" and "leave it first" in said["reason"]
        assert S.names(tmp_path) == ["tour"]

    served(agent, test)


# --------------------------------------------------------------------------- #
# Undo
# --------------------------------------------------------------------------- #

def test_undo_puts_a_songs_edit_back_and_the_current_song_with_it(tmp_path):
    agent, fake, world, runner = setlist_agent(tmp_path, playing=("gig", 2), gig=GIG)
    before = S.path_of(tmp_path, "gig").read_bytes()

    async def test(client):
        r = await client.post("/setlists/gig/songs", json={"songs": [
            {"rig": "guitar_vocal", "name": "Now first"}, {"rig": "guitar_vocal"}, {"rig": "clean"}, {"rig": "lead"}]})
        assert (await r.json())["current"]["song"] == 1
        undo = await body_of(await client.get("/undo"))
        assert undo["next"] == {"seq": undo["next"]["seq"], "kind": "setlist", "label": "songs of gig",
                                "act": "setlist_songs", "setlist": "gig", "can": True, "why": None}
        r = await client.post("/undo", json={"seq": undo["next"]["seq"]})
        said = await r.json()
        assert r.status == 200 and said["said"] == "Undone: songs of gig" and said["how"] == "file", said
        assert S.path_of(tmp_path, "gig").read_bytes() == before
        assert world.state["setlist"] == {"name": "gig", "song": 2}, "back on its entry"
        assert runner.calls == [], "no switch"

    served(agent, test)


def test_undo_of_a_rename_a_delete_and_a_new_setlist(tmp_path):
    agent, fake, world, runner = setlist_agent(tmp_path, playing=("gig", 0), gig=GIG, spare=["lead"])

    async def test(client):
        assert (await client.post("/setlists/gig/rename", json={"name": "tour"})).status == 200
        assert (await client.post("/setlists/spare/delete")).status == 200
        assert (await client.post("/setlists/new", json={"name": "fresh"})).status == 200
        assert S.names(tmp_path) == ["fresh", "tour"]
        for label in ("new setlist fresh", "delete setlist spare", "rename gig to tour"):
            said = await body_of(await client.post("/undo"))
            assert said["said"] == f"Undone: {label}", said
        assert S.names(tmp_path) == ["gig", "spare"]
        assert S.read(tmp_path, "spare")[1] == (S.Song("lead"),)
        assert world.state["setlist"] == {"name": "gig", "song": 0}, "the rename's undo takes the state back"

    served(agent, test)


def test_an_edit_changed_since_by_hand_cannot_be_undone_and_is_dropped(tmp_path):
    agent, *_ = setlist_agent(tmp_path, gig=GIG)

    async def test(client):
        assert (await client.post("/setlists/gig/songs", json={"songs": [{"rig": "clean"}]})).status == 200
        S.path_of(tmp_path, "gig").write_text(S.dump((S.Song("lead"),)))
        undo = await body_of(await client.get("/undo"))
        assert undo["next"]["can"] is False and "has changed since" in undo["next"]["why"]
        r = await client.post("/undo")
        said = await r.json()
        assert r.status == 409 and said["code"] == "cant_undo"
        assert S.read(tmp_path, "gig")[1] == (S.Song("lead"),), "the hand edit is left"
        assert said["next"] is None

    served(agent, test)


# --------------------------------------------------------------------------- #
# A rig deleted
# --------------------------------------------------------------------------- #

def test_deleting_a_rig_names_the_setlists_that_use_it_and_is_not_blocked(tmp_path):
    agent, fake, world, runner = setlist_agent(tmp_path, gig=GIG, spare=["lead", "lead"], other=["clean"])

    async def test(client):
        r = await client.post("/rigs/lead/delete", json={"dry_run": True})
        said = await r.json()
        assert said["setlists"] == ["gig", "spare"] and "would each keep" in said["note"], said
        r = await client.post("/rigs/lead/delete")
        said = await r.json()
        assert r.status == 200 and said["setlists"] == ["gig", "spare"], said
        assert "The setlists gig, spare each keep its song on lead, missing" in said["note"]
        songs = (await body_of(await client.get("/setlists/gig")))["songs"]
        assert [s["missing"] for s in songs] == [False, True, False]
        r = await client.post("/rigs/clean/delete")
        assert (await r.json())["setlists"] == ["gig", "other"]
        r = await client.post("/rigs/guitar_vocal/delete", json={"dry_run": True})
        assert r.status == 409, "the running rig is still refused as before"

    served(agent, test)


# --------------------------------------------------------------------------- #
# PR #260's review
# --------------------------------------------------------------------------- #

def test_the_current_song_retitled_or_put_on_another_rig_stays_current_and_c_goes_on(tmp_path):
    """An edit in place of the playing song is not a removal: it stays
    current. On another rig, nothing switches; the band says the rig up is
    not the song's, and C goes on to the song after as ever."""
    agent, fake, world, runner = setlist_agent(tmp_path, playing=("gig", 0),
                                               gig=[("guitar_vocal", "Opener"), "clean", "lead"])

    async def test(client):
        r = await client.post("/setlists/gig/songs", json={"songs": [
            {"rig": "guitar_vocal", "name": "Intro"}, {"rig": "clean"}, {"rig": "lead"}]})
        assert (await r.json())["current"] == {"how": "edited", "song": 0, "was": 0}
        r = await client.post("/setlists/gig/songs", json={"songs": [
            {"rig": "lead", "name": "Intro"}, {"rig": "clean"}, {"rig": "lead"}]})
        assert (await r.json())["current"] == {"how": "edited", "song": 0, "was": 0}
        assert runner.calls == [] and world.state["config_name"] == "guitar_vocal", "no switch"
        said = await band(client)
        assert said["song"] == 0 and said["rig"] == "lead" and said["on_song"] is False
        assert said["next"] == {"song": 1, "title": "clean", "rig": "clean"}
        r = await client.post("/rig/setlist/next")
        assert (await r.json())["song"] == 1 and world.state["config_name"] == "clean"

    served(agent, test)


def test_undo_of_a_removal_puts_the_removed_song_back_as_current(tmp_path):
    """[A, B, C] with B current, saved as [A, C]: C is current. Its Undo puts
    B back, and B current, so C's next press plays C, not A."""
    agent, fake, world, runner = setlist_agent(tmp_path, playing=("gig", 1), gig=["clean", "guitar_vocal", "lead"])

    async def test(client):
        r = await client.post("/setlists/gig/songs", json={"songs": [{"rig": "clean"}, {"rig": "lead"}]})
        assert (await r.json())["current"] == {"how": "removed", "song": 1, "was": 1}
        said = await body_of(await client.post("/undo"))
        assert said["said"] == "Undone: songs of gig" and said["current"] == {"song": 1, "was": 1}, said
        assert world.state["setlist"] == {"name": "gig", "song": 1}
        assert (await band(client))["next"]["rig"] == "lead", "C plays lead, the song after"

    served(agent, test)


def test_undo_of_an_edit_that_emptied_the_playing_setlist_plays_it_again(tmp_path):
    agent, fake, world, runner = setlist_agent(tmp_path, playing=("gig", 2), gig=["clean", "lead", "guitar_vocal"])

    async def test(client):
        r = await client.post("/setlists/gig/songs", json={"songs": []})
        assert (await r.json())["current"]["how"] == "emptied" and "setlist" not in world.state
        said = await body_of(await client.post("/undo"))
        assert said["current"] == {"song": 2, "was": None}, said
        assert world.state["setlist"] == {"name": "gig", "song": 2}
        assert runner.calls == [], "no rig switched"

    served(agent, test)


def test_undo_of_an_emptying_does_not_take_over_a_setlist_played_since(tmp_path):
    agent, fake, world, runner = setlist_agent(tmp_path, playing=("gig", 0), gig=["guitar_vocal"],
                                               other=["guitar_vocal", "clean"])

    async def test(client):
        assert (await client.post("/setlists/gig/songs", json={"songs": []})).status == 200
        r = await client.post("/rig/setlist/play", json={"setlist": "other"})
        assert (await r.json())["how"] == "same rig"
        said = await body_of(await client.post("/undo"))
        assert said["said"] == "Undone: songs of gig" and "current" not in said
        assert world.state["setlist"] == {"name": "other", "song": 0}
        assert S.read(tmp_path, "gig")[1] == (S.Song("guitar_vocal"),)

    served(agent, test)


def test_undo_of_an_edit_while_another_song_is_current_follows_that_song(tmp_path):
    """The edit moved the current song, then C moved on: the Undo does not
    put back the song the edit was on, it keeps the song C went to, on its
    entry in the list put back."""
    agent, fake, world, runner = setlist_agent(tmp_path, playing=("gig", 0),
                                               gig=["guitar_vocal", "clean", ("guitar_vocal", "Again")])

    async def test(client):
        # Again moved to the front: guitar_vocal (current) is now index 1.
        r = await client.post("/setlists/gig/songs", json={"songs": [
            {"rig": "guitar_vocal", "name": "Again"}, {"rig": "guitar_vocal"}, {"rig": "clean"}]})
        assert (await r.json())["current"]["song"] == 1
        r = await client.post("/rig/setlist/next")  # to clean, index 2
        assert (await r.json())["song"] == 2
        said = await body_of(await client.post("/undo"))
        assert said["said"] == "Undone: songs of gig", said
        assert world.state["setlist"] == {"name": "gig", "song": 1}, "clean, where it was before the edit"

    served(agent, test)


def test_a_setlist_record_that_is_not_one_is_dropped_by_a_switch_not_fatal_to_it(tmp_path, capsys):
    agent, fake, world, runner = setlist_agent(tmp_path, gig=GIG)
    world.state["setlist"] = {"name": "../etc", "song": 0}

    async def test(client):
        r = await client.post("/rig/switch", json={"config_name": "lead"})
        said = await r.json()
        assert r.status == 200, said
        assert "no longer followed" in said["setlist_dropped"]
        assert runner.calls[-1] == ["up", "lead"]
        assert "setlist" not in world.state
        assert await band(client) is None

    served(agent, test)
    assert "no longer followed" in capsys.readouterr().err


def test_a_setlist_record_that_is_not_one_is_dropped_by_a_live_switch_too(tmp_path):
    from test_agent import switch_agent

    agent, fake, world, runner = switch_agent("electric-delay")
    world.state["setlist"] = {"name": ".hidden", "song": 0}

    async def test(client):
        r = await client.post("/rig/switch", json={"config_name": "electric-octave-up"})
        said = await r.json()
        assert r.status == 200 and said["how"] == "live" and "setlist_dropped" in said, said
        assert "setlist" not in world.state

    served(agent, test)


def test_up_with_a_setlist_that_is_not_there_is_refused_before_anything_runs(tmp_path):
    agent, fake, world, runner = setlist_agent(tmp_path, gig=GIG)
    agent.describe = lambda: {"verdict": "absent", "running": False, "message": "No rig is running."}
    (tmp_path / "config" / "setlists" / ".hidden.yaml").write_text(S.dump(()))

    async def test(client):
        for name, status, code in (("gig.yaml", 409, "gone"), ("nope", 409, "gone"), ("../gig", 400, None),
                                   (".hidden", 400, None)):
            r = await client.post("/rig/up", json={"config_name": "lead", "setlist": name})
            said = await r.json()
            assert r.status == status and said.get("code") == code, (name, said)
        r = await client.post("/rig/up", json={"config_name": "lead", "song": 1})
        assert r.status == 400 and "name the setlist too" in (await r.json())["reason"]
        assert runner.calls == []
        r = await client.post("/rig/up", json={"config_name": "lead", "setlist": "gig", "song": 2})
        assert r.status == 200 and runner.calls == [["up", "lead", "--setlist", "gig", "--song", "2"]]
        assert world.state["setlist"] == {"name": "gig", "song": 2}

    served(agent, test)


def test_a_hidden_file_is_no_setlist_to_list_read_or_play(tmp_path):
    agent, fake, world, runner = setlist_agent(tmp_path, gig=GIG)
    (tmp_path / "config" / "setlists" / ".foo.yaml").write_text(S.dump((S.Song("lead"),)))

    async def test(client):
        assert [s["name"] for s in (await body_of(await client.get("/setlists")))["setlists"]] == ["gig"]
        r = await client.post("/rig/setlist/play", json={"setlist": ".foo"})
        assert r.status == 409 and (await r.json())["code"] == "gone"
        assert runner.calls == []

    served(agent, test)


def test_a_song_on_the_rig_up_says_live_edits_were_kept_and_whether_its_file_changed(tmp_path):
    import hashlib

    agent, fake, world, runner = setlist_agent(tmp_path, playing=("gig", 0), gig=["guitar_vocal", "guitar_vocal"])
    rig_file = tmp_path / "config" / "rigs" / "guitar_vocal.yaml"
    plays = hashlib.sha256(rig_file.read_bytes()).hexdigest()
    base = agent.switching
    agent.switching = Switching(compile=base.compile, read_config=lambda path: {
        "tracks": [], "_meta": {"source_sha256": plays}}, write_config=base.write_config,
        read_state=base.read_state, write_state=base.write_state, plugins=whole_plugins)

    async def test(client):
        r = await client.post("/rig/setlist/next")
        said = await r.json()
        assert said["how"] == "same rig" and said["kept_live_edits"] is False and said["file_changed"] is False
        assert (await client.post("/live/bypass", json={"processor": "drive", "bypassed": False})).status == 200
        rig_file.write_text(rig_file.read_text() + "description: edited\n")
        r = await client.post("/rig/setlist/back")
        said = await r.json()
        assert said["how"] == "same rig" and said["kept_live_edits"] is True, said
        reload = await body_of(await client.get("/rig/reload"))
        assert said["file_changed"] is reload["changed"] is True
        shown = await band(client)
        assert shown["kept_live_edits"] is True and shown["file_changed"] is True
        assert fake.writes() == [("set_bypass", "drive", False)], "the live edit is still there: no switch"

    served(agent, test)


def test_the_supervisors_record_is_kept_on_the_loop(tmp_path):
    import threading

    agent, fake, world, runner = setlist_agent(tmp_path, playing=("gig", 0), gig=["guitar_vocal", "guitar_vocal"])
    where = []
    agent.supervisor.keep_setlist = lambda held: where.append((held, threading.current_thread().name))

    async def test(client):
        assert (await client.post("/rig/setlist/next")).status == 200
        assert (await client.post("/setlists/gig/rename", json={"name": "tour"})).status == 200
        assert (await client.post("/setlists/tour/songs", json={"songs": [{"rig": "guitar_vocal"}]})).status == 200
        assert (await client.post("/undo")).status == 200
        assert (await client.post("/rig/setlist/leave")).status == 200
        loop = threading.current_thread().name
        assert [h for h, _ in where] == [("gig", 1), ("tour", 1), ("tour", 0), ("tour", 1), None], where
        assert {t for _, t in where} == {loop}, "never from a worker thread"

    served(agent, test)


def test_the_remaining_refusals_only_invalid_and_gone(tmp_path, monkeypatch):
    agent, fake, world, runner = setlist_agent(tmp_path, playing=("gig", 0), gig=["guitar_vocal", "gone"],
                                               broken=["lead"])
    S.path_of(tmp_path, "broken").write_text("kind: setlist\nschema_version: 1\nsongs: [{tempo: 1}]\n")

    async def test(client):
        r = await client.post("/rig/setlist/next")
        said = await r.json()
        assert r.status == 409 and said["code"] == "only", said
        assert (await band(client))["next"] is None
        r = await client.post("/rig/setlist/play", json={"setlist": "broken"})
        said = await r.json()
        assert r.status == 409 and said["code"] == "invalid" and "song 1 has no rig" in said["reason"], said
        # A file gone between the route finding it and the save writing it.
        real = S.names
        monkeypatch.setattr(S, "names", lambda root: real(root) + ["vanished"])
        r = await client.post("/setlists/vanished/songs", json={"songs": []})
        said = await r.json()
        assert r.status == 409 and said["code"] == "gone", said
        assert not S.path_of(tmp_path, "vanished").exists(), "nothing written in its place"
        assert runner.calls == []

    served(agent, test)


# --------------------------------------------------------------------------- #
# #224's part 3 review: an edit says what it was made on (`base`)
# --------------------------------------------------------------------------- #

def songs_json(*rigs):
    return [{"rig": r} for r in rigs]


def test_an_edit_made_on_the_list_and_song_that_are_there_is_written(tmp_path):
    agent, fake, world, runner = setlist_agent(tmp_path, playing=("gig", 1), gig=GIG)

    async def test(client):
        r = await client.post("/setlists/gig/songs", json={
            "songs": songs_json("lead", "clean", "guitar_vocal"), "song": 0,
            "base": {"songs": songs_json(*GIG), "song": 1}})
        said = await r.json()
        assert r.status == 200 and said["how"] == "saved", said
        assert [s.rig for s in S.read(tmp_path, "gig")[1]] == ["lead", "clean", "guitar_vocal"]
        assert world.state["setlist"] == {"name": "gig", "song": 0}
        # Not playing: the song believed is none, and that matches too.
        r = await client.post("/setlists/other/songs", json={"songs": songs_json("lead"), "base": {"songs": [], "song": None}})
        assert r.status == 200 and (await r.json())["how"] == "saved"

    rigs_and(tmp_path, other=[])
    served(agent, test)


def test_an_edit_made_on_a_list_that_has_changed_since_is_refused_and_writes_nothing(tmp_path):
    agent, fake, world, runner = setlist_agent(tmp_path, gig=GIG)
    before = S.path_of(tmp_path, "gig").read_bytes()

    async def test(client):
        # Made on the list as it was before another page took lead out.
        r = await client.post("/setlists/gig/songs", json={
            "songs": songs_json("clean", "guitar_vocal", "lead", "x"), "base": {"songs": songs_json("clean", "guitar_vocal", "lead")}})
        said = await r.json()
        assert r.status == 409 and said["code"] == "changed", said
        assert "has changed since this edit's songs were read" in said["reason"]
        assert S.path_of(tmp_path, "gig").read_bytes() == before
        assert (await (await client.get("/undo")).json())["next"] is None, "no Undo step"
        # A name told apart: a song retitled since is a change too.
        r = await client.post("/setlists/gig/songs", json={
            "songs": songs_json(*GIG), "base": {"songs": [{"rig": "clean", "name": "Opener"}, {"rig": "lead"}, {"rig": "guitar_vocal"}]}})
        assert r.status == 409 and (await r.json())["code"] == "changed"

    served(agent, test)


def test_an_edit_made_on_a_song_since_moved_by_c_is_refused_and_writes_nothing(tmp_path):
    """The page believed song 1 current; C has since moved to song 2: its
    edit's `song` would put the state file back on song 1 while song 2's rig
    plays."""
    agent, fake, world, runner = setlist_agent(tmp_path, playing=("gig", 2), gig=GIG)
    before = S.path_of(tmp_path, "gig").read_bytes()

    async def test(client):
        r = await client.post("/setlists/gig/songs", json={
            "songs": songs_json("lead", "clean", "guitar_vocal"), "song": 0,
            "base": {"songs": songs_json(*GIG), "song": 1}})
        said = await r.json()
        assert r.status == 409 and said["code"] == "changed", said
        assert "song 3 is playing, not song 2" in said["reason"]
        assert S.path_of(tmp_path, "gig").read_bytes() == before
        assert world.state["setlist"] == {"name": "gig", "song": 2}
        # Believed playing, and none is.
        world.state.pop("setlist")
        r = await client.post("/setlists/gig/songs", json={
            "songs": songs_json("lead"), "base": {"songs": songs_json(*GIG), "song": 0}})
        assert r.status == 409 and "no song of it is playing, not song 1" in (await r.json())["reason"]
        # The song not said: the list alone is checked.
        r = await client.post("/setlists/gig/songs", json={"songs": songs_json("lead"), "base": {"songs": songs_json(*GIG)}})
        assert r.status == 200

    served(agent, test)


def test_an_edit_with_no_base_is_written_as_before_and_a_base_that_is_not_one_is_400(tmp_path):
    agent, fake, world, runner = setlist_agent(tmp_path, gig=GIG)

    async def test(client):
        # Changed by hand since anyone read it: with no base, nothing is checked.
        S.write(tmp_path, "gig", S.dump((S.Song("lead"),)).encode())
        r = await client.post("/setlists/gig/songs", json={"songs": songs_json("clean")})
        assert r.status == 200 and (await r.json())["how"] == "saved"
        for base, said in (([], "base must be"), ({"song": 0}, "base.songs is required"),
                           ({"songs": [{"rog": "x"}]}, "base cannot be read"),
                           ({"songs": [], "song": -1}, "base.song is the song"),
                           ({"songs": [], "song": True}, "base.song is the song"),
                           ({"songs": [], "when": 1}, "nobody reads base.when")):
            r = await client.post("/setlists/gig/songs", json={"songs": songs_json("clean"), "base": base})
            assert r.status == 400 and said in (await r.json())["reason"], (base, await r.json())

    served(agent, test)


def test_the_playing_song_removed_from_a_run_of_one_rig_makes_the_song_after_it_current(tmp_path):
    """[A, B, A] with song 1 (the first A) playing, less that song, is [B, A]:
    B, which followed it, is current, not the second A."""
    agent, fake, world, runner = setlist_agent(tmp_path, playing=("gig", 0), gig=["guitar_vocal", "lead", "guitar_vocal"])

    async def test(client):
        r = await client.post("/setlists/gig/songs", json={"songs": songs_json("lead", "guitar_vocal")})
        said = await r.json()
        assert said["current"] == {"how": "removed", "song": 0, "was": 0}, said
        assert world.state["setlist"] == {"name": "gig", "song": 0}
        assert runner.calls == []

    served(agent, test)
