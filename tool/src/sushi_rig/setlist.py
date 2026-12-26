"""Setlists (#224, part 2): an ordered list of songs, each naming a rig.

A setlist is one file, `config/setlists/<name>.yaml`
([docs/reference/setlist-file.md](../../../docs/reference/setlist-file.md)):

    kind: setlist
    schema_version: 1
    songs:
      - rig: electric_board
        name: Opener
      - rig: guitar_vocal
      - rig: electric_board     # the same rig may come more than once
        name: Encore

Each song names a rig of config/rigs/ by its file name (`rig`, the stem), and
may carry a `name` for the desk to show, which is the rig's name otherwise.
Nothing else: the file is the order, and the rigs are the sound.

**Missing.** A song whose rig has no file in config/rigs/ (deleted, renamed
by hand, not written yet) stays in the setlist and is `missing`: C's Next
skips it, and every song missing is a refusal that says so. Nothing here
refuses a song for naming a rig that is not there, since a setlist outlives
the rigs it names; the agent says which are missing whenever it reads one.

**Playing.** Which setlist the agent follows, and the current song's index,
is the state file's `setlist: {"name", "song"}`, next to the running rig and
carried as Mute all is (`playing`, `record`, `with_playing`): through a live
switch (`agent.switched_state` spreads the state), a switch by restart and a
restart (`up --setlist NAME --song N`, `rig.restart_arguments`), and the
supervisor's own record of its rig. `down` ends the run, and the setlist
with it.

Pure, all but the reads and writes of the files at the bottom, so the
stepping (`next_song`, `previous_song`, `first_song`), the edit's following
of the current song (`follow`) and the validation are tested with no agent.
The agent (`agent.py`'s setlists block) does the locking and the answers.
"""

from __future__ import annotations

import math
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

KIND = "setlist"
SCHEMA_VERSION = 1
FOLDER = Path("config") / "setlists"
# A setlist deleted from the agent is copied here first, as the rig bin keeps
# a rig (rigbin.py): ignored by git, and by every listing (`names` globs the
# folder's own files). The one Undo puts a delete back from its own copy of
# the bytes; this is for after an agent restart, by hand.
BIN = ".deleted"
STAMP = "%Y%m%dT%H%M%SZ"
IGNORE = "# sushi-rig's own: setlists deleted through the agent (setlist.py). Never committed.\n*\n"
_KEYS = ("kind", "schema_version", "songs")
_SONG_KEYS = ("rig", "name")
# A song's name is what the desk shows: one line, and short enough to.
MAX_SONG_NAME = 200
# More songs than any set: a list longer is a mistake (a paste gone wrong, a
# loop in a script), refused rather than written and read on every poll.
MAX_SONGS = 500
# What the agent writes at the top of a file: what it is, and where it is
# described. A hand-written file's own comments are not kept by a save of
# its songs (the whole list is written), which the reference says.
HEADER = "# A setlist: songs in the order played, each a rig of config/rigs/ (docs/reference/setlist-file.md).\n"


class SetlistError(ValueError):
    """A setlist that cannot be used. Carries every problem, not the first,
    as `rigfile.RigFileError` does."""

    def __init__(self, problems: list[str]):
        self.problems = problems
        super().__init__("\n".join(problems))


class SetlistRefused(ValueError):
    """A song change or an edit that must not happen now (409), with its
    `code`: `none` (no setlist plays), `empty`, `missing` (the song asked
    for has no rig), `all_missing`, `only` (no other song to move on to),
    `first` (Back at the first song), `range` (no song of that number)."""

    def __init__(self, reason: str, code: str):
        super().__init__(reason)
        self.code = code


@dataclass(frozen=True)
class SongStep:
    """A press of C (a switch whose job is Next) while a setlist plays: the
    next song (`how` "next"), or for an older machine file's `previous-rig`
    the song before ("back"), which the agent decides from the state file
    under its lifecycle lock (`Agent._song_change`)."""

    control: str
    how: str  # "next" | "back"

    def describe(self) -> str:
        return f"{self.control}: the {'next' if self.how == 'next' else 'previous'} song of the setlist"


@dataclass(frozen=True)
class Song:
    rig: str
    name: str | None = None

    @property
    def title(self) -> str:
        """What the desk shows: the song's name, or its rig's."""
        return self.name or self.rig

    def as_dict(self) -> dict[str, Any]:
        """As the file writes it: `rig`, and `name` only when given."""
        return {"rig": self.rig, **({"name": self.name} if self.name is not None else {})}


# --------------------------------------------------------------------------- #
# Reading and validating
# --------------------------------------------------------------------------- #

def plain_rig(value: Any) -> bool:
    """Whether `value` can be a rig's file name in config/rigs/: what the rig
    bin calls a plain name (`rigbin.plain`), so a rig whose name the new-rig
    rule would refuse (`Guitar.Vocal.yaml` compiles) can still be a song."""
    from .rigbin import BinRefused, plain

    try:
        plain(value)
    except BinRefused:
        return False
    return True


def parse_songs(value: Any, problems: list[str], where: str = "songs") -> tuple[Song, ...]:
    """The songs of a list, each `{rig, name?}`, appending every problem to
    `problems`: the file's `songs:`, and a save's body, by one rule."""
    if not isinstance(value, list):
        problems.append(f"{where} must be a list of songs, each {{rig: <a rig of config/rigs/>}} "
                        f"(got {type(value).__name__})")
        return ()
    if len(value) > MAX_SONGS:
        problems.append(f"{where} has {len(value)} songs; a setlist has at most {MAX_SONGS}")
        return ()
    songs = []
    for index, entry in enumerate(value):
        at = f"song {index + 1}"
        if not isinstance(entry, dict):
            problems.append(f"{at} is {entry!r}, not a song: {{rig: <a rig of config/rigs/>, name: <optional>}}")
            continue
        problems += [f"{at}: unknown key {key!r} (expected one of {', '.join(_SONG_KEYS)})"
                     for key in entry if key not in _SONG_KEYS]
        rig = entry.get("rig")
        if "rig" not in entry:
            problems.append(f"{at} has no rig: each song names a rig of config/rigs/ by its file name")
        elif not plain_rig(rig):
            problems.append(f"{at}: rig must be a rig's file name in config/rigs/, without .yaml: no '/', "
                            f"no '..', no leading dot (got {rig!r})")
        name = entry.get("name")
        if name is not None:
            if not isinstance(name, str) or not name.strip():
                problems.append(f"{at}: name must be text, or left out for the rig's own name (got {name!r})")
            elif any(ord(c) < 32 or ord(c) == 127 for c in name):
                problems.append(f"{at}: name must be one line, with no control characters")
            elif len(name) > MAX_SONG_NAME:
                problems.append(f"{at}: name is {len(name)} characters; a song's name is at most {MAX_SONG_NAME}")
        if "rig" in entry and plain_rig(rig) and (name is None or (isinstance(name, str) and name.strip())):
            songs.append(Song(rig, name.strip() if isinstance(name, str) else None))
    return tuple(songs)


def parse(raw: Any) -> tuple[Song, ...]:
    """The songs of a parsed setlist file, or `SetlistError` naming every
    problem, in the rig file's words (`rigfile.parse_rig`)."""
    if not isinstance(raw, dict):
        raise SetlistError([f"a setlist file is a mapping, not {type(raw).__name__}: "
                            f"kind: {KIND}, schema_version: {SCHEMA_VERSION}, songs: [...]"])
    problems = [f"setlist: unknown key {key!r} (expected one of {', '.join(_KEYS)})"
                for key in raw if key not in _KEYS]
    if raw.get("kind") != KIND:
        problems.append(f"kind must be {KIND!r} (got {raw.get('kind')!r})")
    if raw.get("schema_version") != SCHEMA_VERSION:
        problems.append(f"schema_version {raw.get('schema_version')!r} is not one this tool reads "
                        f"(it reads {SCHEMA_VERSION})")
    songs = parse_songs(raw.get("songs"), problems)
    if problems:
        raise SetlistError(problems)
    return songs


def load_text(text: str) -> tuple[Song, ...]:
    import yaml

    try:
        raw = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise SetlistError([" ".join(f"not YAML: {exc}".split())]) from exc
    return parse(raw)


def dump(songs: Sequence[Song]) -> str:
    """The file the agent writes for `songs`: the header, the kind and the
    version, and the songs in order."""
    import yaml

    body = yaml.safe_dump({"kind": KIND, "schema_version": SCHEMA_VERSION,
                           "songs": [song.as_dict() for song in songs]},
                          sort_keys=False, default_flow_style=False, allow_unicode=True)
    return HEADER + body


def missing(songs: Sequence[Song], rigs: Sequence[str]) -> list[bool]:
    """For each song, whether its rig is not among `rigs` (config/rigs/ by
    name, `midi_listener.program_order`)."""
    there = set(rigs)
    return [song.rig not in there for song in songs]


def shown(songs: Sequence[Song], rigs: Sequence[str]) -> list[dict[str, Any]]:
    """The songs as the routes answer them: `{index, rig, name, title,
    missing}`, `name` null where the file gives none."""
    gone = missing(songs, rigs)
    return [{"index": i, "rig": s.rig, "name": s.name, "title": s.title, "missing": gone[i]}
            for i, s in enumerate(songs)]


# --------------------------------------------------------------------------- #
# The playing setlist, in the state file
# --------------------------------------------------------------------------- #

def record(name: str, song: int) -> dict[str, Any]:
    return {"name": name, "song": song}


def plain_name(value: Any) -> bool:
    """Whether `value` can be a setlist's name: a plain file name of
    config/setlists/ (the rig bin's rule: no `/`, no `..`, no leading dot)."""
    return plain_rig(value)


def playing(state: dict[str, Any] | None) -> tuple[str, int] | None:
    """`(name, song)` of the setlist the state file says is playing, or None:
    none, or a record that is not one (a hand edit, a name that is not a
    plain file name), which is no setlist rather than a crash in everything
    that reads the state file (`dropped` says why)."""
    held = (state or {}).get("setlist")
    if not isinstance(held, dict):
        return None
    name, song = held.get("name"), held.get("song")
    if not plain_name(name) or not isinstance(song, int) or isinstance(song, bool) or song < 0:
        return None
    return name, song


def dropped(state: dict[str, Any] | None) -> str | None:
    """Why the state file's `setlist` is not followed, or None: there is
    none, or it is one. A switch says it and drops the record rather than
    failing over it."""
    held = (state or {}).get("setlist")
    if held is None or playing(state) is not None:
        return None
    return (f"the state file's setlist {held!r} is not one (a plain setlist name and a song from 0), so it is "
            "no longer followed")


def with_playing(state: dict[str, Any], held: tuple[str, int] | None) -> dict[str, Any]:
    """The state file with `held` as its playing setlist, or none. Pure."""
    after = {k: v for k, v in state.items() if k != "setlist"}
    if held is not None:
        after["setlist"] = record(*held)
    return after


# --------------------------------------------------------------------------- #
# Kept through a stop: the setlist a rig was playing when it went down
# --------------------------------------------------------------------------- #

# How long a kept setlist is played on in: a Stop and a Start in an
# evening, not a rig started the next day (the review of the record: a record
# left from days before would be played on in). The runtime dir is cleared at
# a reboot, but not where a session lingers, nor in ~/.cache's stand-in.
KEPT_FOR_S = 12 * 3600
# A record kept up to this far "ahead" of the clock is taken as kept now (a
# clock corrected by a few seconds); further ahead, it is refused.
KEPT_AHEAD_S = 60


@dataclass(frozen=True)
class Kept:
    """A kept record (`kept`): rig `rig` stopped while setlist `name` played
    at `song`, whose rig was `song_rig` then (None where the file would not
    read, or a record from before it was kept); `at`, when, in seconds since
    the epoch (None in a record from before it was kept). The rig up need not
    be the song's: a switch from the picker or a Program Change keeps
    following the setlist at its song, off it (`on_song` false)."""
    rig: str
    name: str
    song: int
    song_rig: str | None = None
    at: float | None = None


def kept_record(rig: str, name: str, song: int, song_rig: str | None = None,
                at: float | None = None) -> dict[str, Any]:
    """What the agent keeps when rig `rig` stops while setlist `name` plays
    at `song`, which named rig `song_rig` then (`state.write_kept_setlist`),
    for a later `up` of that rig to play on in it."""
    return {"rig": rig, "name": name, "song": song, "song_rig": song_rig, "at": at}


def kept(raw: Any) -> Kept | None:
    """The kept record as a `Kept`, or None: none, or one that is not one (a
    hand edit), which is no setlist to resume."""
    if not isinstance(raw, dict):
        return None
    rig, name, song = raw.get("rig"), raw.get("name"), raw.get("song")
    if not plain_rig(rig) or not plain_name(name) or not isinstance(song, int) or isinstance(song, bool) or song < 0:
        return None
    song_rig, at = raw.get("song_rig"), raw.get("at")
    return Kept(rig, name, song, song_rig if plain_rig(song_rig) else None,
                float(at) if isinstance(at, (int, float)) and not isinstance(at, bool) and math.isfinite(at) else None)


def resume_refusal(kept: Kept, songs: Sequence[Song] | None, now: float | None = None) -> str | None:
    """Why the rig `kept` names may not play on in its setlist at its song,
    or None when it may: kept too long (`KEPT_FOR_S`, from `now`), or kept
    more than `KEPT_AHEAD_S` ahead of `now`, whose age is not known; the
    setlist gone (`songs` None), or changed so that the song is no longer
    there or no longer names the rig it named when the rig stopped
    (`song_rig`; the rig itself for a record that did not say). Never a
    resume into a song other than the one that was playing; never a refusal
    of a rig that was off its song, since the setlist did not change. Pure."""
    name, song = kept.name, kept.song
    at = kept.at if kept.at is not None and math.isfinite(kept.at) else None
    if now is not None and at is not None and now - at > KEPT_FOR_S:
        hours = int((now - at) // 3600)
        return f"it stopped {hours} h ago, and a setlist is played on in for {KEPT_FOR_S // 3600} h at most"
    if now is not None and at is not None and at - now > KEPT_AHEAD_S:
        # Kept "later" than now: a clock set back, or a hand edit. Its age
        # cannot be known, and a record that never ages is the one the age
        # is there to stop (the review of #318).
        return "it was kept with a time ahead of this machine's clock, so how long ago it stopped is not known"
    if songs is None:
        return f"the setlist {name} is no longer in config/setlists/"
    if song >= len(songs):
        return (f"the setlist {name} has {len(songs)} song{'' if len(songs) == 1 else 's'} now, so song {song + 1}, "
                "where it was, is not there")
    was = kept.song_rig or kept.rig
    if songs[song].rig != was:
        return f"song {song + 1} of {name} is {songs[song].rig} now, not {was}"
    return None


# --------------------------------------------------------------------------- #
# Stepping: Next (C), Back, Go to, Play
# --------------------------------------------------------------------------- #

def _present(songs: Sequence[Song], rigs: Sequence[str]) -> list[int]:
    gone = missing(songs, rigs)
    return [i for i in range(len(songs)) if not gone[i]]


def _none_there(name: str, songs: Sequence[Song]) -> SetlistRefused:
    if not songs:
        return SetlistRefused(f"{name} has no songs yet", "empty")
    rigs = ", ".join(sorted({s.rig for s in songs}))
    return SetlistRefused(f"every song of {name} is missing: none of its rigs ({rigs}) is in config/rigs/ any "
                          "more, so there is nothing to play", "all_missing")


def next_song(name: str, songs: Sequence[Song], current: int, rigs: Sequence[str]) -> int:
    """Where C's Next goes from song `current`: the next song whose rig is
    there, round from the last song to the first, as Next goes round the
    rigs. Missing songs are skipped. `SetlistRefused`: `empty`,
    `all_missing`, or `only` when the one song there is `current` itself.
    `current` past the end (an edit made it so by hand) counts as the last."""
    present = _present(songs, rigs)
    if not present:
        raise _none_there(name, songs)
    current = min(current, len(songs) - 1)
    after = [i for i in present if i > current] or present
    index = after[0]
    if index == current:
        raise SetlistRefused(f"{songs[current].title} is the only song of {name} whose rig is there, so there is "
                             "no other to move on to", "only")
    return index


def previous_song(name: str, songs: Sequence[Song], current: int, rigs: Sequence[str], *,
                  wrap: bool = False) -> int:
    """Where Back goes from song `current`: the nearest earlier song whose
    rig is there. By default it stops at the first, never round: an older
    machine file's `previous-rig` pedal, and `POST /rig/setlist/back` with
    no body. `wrap` (the old stage's Back, #224's part 4) goes round from the
    first song to the last, as C's Next goes round the other way, and is
    refused `only` when the one song there is `current` itself.
    `SetlistRefused` `first` when there is none before it (not `wrap`),
    `empty` and `all_missing` as Next."""
    present = _present(songs, rigs)
    if not present:
        raise _none_there(name, songs)
    before = [i for i in present if i < min(current, len(songs))]
    if wrap:
        index = (before or present)[-1]
        if index == current:
            raise SetlistRefused(f"{songs[current].title} is the only song of {name} whose rig is there, so there "
                                 "is no other to go back to", "only")
        return index
    if not before:
        raise SetlistRefused(f"{songs[min(current, len(songs) - 1)].title} is the first song of {name} whose rig "
                             "is there; there is none before it", "first")
    return before[-1]


def jump_changed(base: tuple[str, int, Sequence[Song]], held: tuple[str, int] | None,
                 songs: Sequence[Song] | None = None) -> str | None:
    """Why a jump to a song chosen from `base`, `(setlist, song, songs)` as
    the page showed them, must not be made now, or None: no setlist plays
    (`held` None), another does, its current song is not `base`'s, or (once
    read) its `songs` are not `base`'s, so the number tapped may now name
    another song. The agent refuses it `changed` (#224's part 4 review)."""
    name, song, shown = base
    if held is None:
        return (f"no setlist is playing now, not {name} (a Leave, or the rig stopped, since the songs were "
                "read): nothing was switched; read it again")
    if held[0] != name:
        return f"{held[0]} is playing now, not {name}: nothing was switched; read it again"
    if held[1] != song:
        return (f"song {held[1] + 1} of {name} is playing now, not song {song + 1} (a press of C or a song change "
                "since the songs were read): nothing was switched; read it again")
    return None if songs is None else songs_changed(name, shown, songs)


def songs_changed(name: str, shown: Sequence[Song], songs: Sequence[Song]) -> str | None:
    """Why a song chosen from `shown`, setlist `name`'s songs as the page
    showed them, must not be played now that its file says `songs`, or
    None: reordered, added to, taken from or renamed since, the number
    pressed may now name another song. A jump's last check, and the whole of
    a Play's that says what it was chosen from (the desk's Go on a setlist
    not playing). The agent refuses it `changed`."""
    if tuple(songs) != tuple(shown):
        return (f"{name}'s songs have changed since they were read (another page, an Undo or a hand edit): "
                "nothing was switched; read it again")
    return None


def playing_changed(believed: Any, held: tuple[str, int] | None) -> str | None:
    """Why a Play chosen while the page showed `believed` playing (a
    setlist's name, None for none, `...` when it did not say) must not be
    made now that `held` plays, or None: a Leave, or another setlist played,
    elsewhere since. Which song of it plays is never asked: a press of C
    changes nothing a song's key names. The agent refuses it `changed`."""
    if believed is ...:
        return None
    now = held[0] if held is not None else None
    if now == believed:
        return None
    if now is None:
        return (f"no setlist is playing now, not {believed} (a Leave, or the rig stopped, since the songs were "
                "read): nothing was switched; read it again")
    if believed is None:
        return f"{now} is playing now, where none was: nothing was switched; read it again"
    return f"{now} is playing now, not {believed}: nothing was switched; read it again"


def first_song(name: str, songs: Sequence[Song], rigs: Sequence[str]) -> int:
    """Where Play starts with no song asked for: the first song whose rig is
    there. `empty` and `all_missing` as Next."""
    present = _present(songs, rigs)
    if not present:
        raise _none_there(name, songs)
    return present[0]


def song_at(name: str, songs: Sequence[Song], index: int, rigs: Sequence[str]) -> int:
    """Song `index` (from 0), asked for by Play or Go to: refused `range` for
    a number the setlist has not, `missing` for a song whose rig is not there
    (never another song in its place: asked for by number, it is that one)."""
    if not songs:
        raise SetlistRefused(f"{name} has no songs yet", "empty")
    if not 0 <= index < len(songs):
        raise SetlistRefused(f"{name} has {len(songs)} song{'s' if len(songs) != 1 else ''}, numbered 0 to "
                             f"{len(songs) - 1} here; there is no song {index}", "range")
    if songs[index].rig not in set(rigs):
        raise SetlistRefused(f"song {index} of {name}, {songs[index].title}, is missing: there is no rig "
                             f"{songs[index].rig} in config/rigs/", "missing")
    return index


def band(name: str, songs: Sequence[Song], current: int, rigs: Sequence[str]) -> dict[str, Any]:
    """What /health says of the playing setlist, for the desk's Song plate
    ("3 / 12", the song, what Next plays): the song's index (from 0), the count,
    the current song (`title`, `rig`, `missing`), `next`, where C would
    go (`{song, title, rig}`), or None with `next_why`, and `back`, where
    a Back that goes round would go (`previous_song` going round), or None with
    `back_why`."""
    out: dict[str, Any] = {"name": name, "song": current, "count": len(songs)}
    if 0 <= current < len(songs):
        here = songs[current]
        out.update(title=here.title, rig=here.rig, missing=here.rig not in set(rigs))
    else:
        out.update(title=None, rig=None, missing=None)
    try:
        index = next_song(name, songs, current, rigs)
    except SetlistRefused as exc:
        out.update(next=None, next_why=str(exc))
    else:
        out["next"] = {"song": index, "title": songs[index].title, "rig": songs[index].rig}
    try:
        index = previous_song(name, songs, current, rigs, wrap=True)
    except SetlistRefused as exc:
        out.update(back=None, back_why=str(exc))
    else:
        out["back"] = {"song": index, "title": songs[index].title, "rig": songs[index].rig}
    return out


# --------------------------------------------------------------------------- #
# An edit of the playing setlist: which song is current afterwards
# --------------------------------------------------------------------------- #

def _lcs(old: Sequence[Song], new: Sequence[Song]) -> dict[int, int]:
    """Old index -> new index along a longest common subsequence of the two
    lists, by dynamic programming (O(n·m): at most MAX_SONGS² cells). Ties
    are broken one way throughout: a song that is equal at both heads is
    matched there when matching it still gives a longest one, otherwise the
    new song is passed over first, so of songs alike the later ones keep
    their places ([clean, lead, clean, lead] as [lead, clean, lead, clean]
    is the last lead moved to the front, and the second clean is still the
    second). A true LCS, not the greedy longest block
    `difflib` takes, which on [a, b, a, b, a] less its b at 1 kept the wrong
    songs (#224's part 3 review)."""
    n, m = len(old), len(new)
    # best[i][j]: the length of a longest common subsequence of old[i:] and new[j:].
    best = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        row, below = best[i], best[i + 1]
        for j in range(m - 1, -1, -1):
            row[j] = below[j + 1] + 1 if old[i] == new[j] else max(below[j], row[j + 1])
    out: dict[int, int] = {}
    i = j = 0
    while i < n and j < m:
        if old[i] == new[j] and best[i][j] == best[i + 1][j + 1] + 1:
            out[i] = j
            i, j = i + 1, j + 1
        elif best[i][j + 1] >= best[i + 1][j]:
            j += 1
        else:
            i += 1
    return out


def _matched(old: Sequence[Song], new: Sequence[Song]) -> dict[int, int]:
    """Old index -> new index for each song the edit kept. First by order:
    a longest common subsequence of the two lists (`_lcs`), so a song taken
    out of a list whose rigs repeat is the one gone, and the songs around it
    keep their entries ([A, B, A] less its first A is [B, A]: B and the
    second A kept; matched by kind alone, the first A was "kept" as the
    second and B was skipped, #224's part 3 review). A single removal or
    insertion is so followed exactly, but within a run of songs alike, which
    of them went cannot be told and does not matter to the list. Then by what
    they are (rig and name), the k-th left of a kind before to the k-th left
    after, so a song moved out of the order is found where it went."""
    out = _lcs(old, new)
    taken = set(out.values())
    free: dict[Song, list[int]] = {}
    for j, song in enumerate(new):
        if j not in taken:
            free.setdefault(song, []).append(j)
    for i, song in enumerate(old):
        if i not in out and free.get(song):
            out[i] = free[song].pop(0)
    return out


def follow(old: Sequence[Song], new: Sequence[Song], current: int) -> tuple[int | None, str]:
    """The current song's index after the songs `old` became `new`, and how:

    - `kept`: the same song, wherever it went (`_matched`: by order first,
      then by rig and name);
    - `edited`: no song is the same, but the new list has a song nothing
      was matched to at the current song's place: the same entry, its name
      or its rig changed in place. It stays current, and its rig is not
      switched to (the rig up is the old one until the next song change);
    - `removed`: it is gone, and the song that followed it (the first after
      it that the edit kept) is current, or the last song when none did; its
      rig is not switched to, so the rig that plays is the removed song's
      until the next song change;
    - `emptied`: no songs left, so the setlist stops playing (None), the rig
      left as it is."""
    if not new:
        return None, "emptied"
    matched = _matched(old, new)
    if current in matched:
        return matched[current], "kept"
    if current < len(new) and current not in matched.values():
        return current, "edited"
    for i in range(current + 1, len(old)):
        if i in matched:
            return matched[i], "removed"
    return len(new) - 1, "removed"


# --------------------------------------------------------------------------- #
# The files
# --------------------------------------------------------------------------- #

def folder(root: Path) -> Path:
    return Path(root) / FOLDER


def names(root: Path) -> list[str]:
    """config/setlists/*.yaml by name, sorted: the folder's own files, so
    the bin is in none of it, as config/rigs/'s is not. A file whose name is
    not a plain one (`.hidden.yaml`) is not a setlist."""
    where = folder(root)
    if not where.is_dir():
        return []
    return [p.stem for p in sorted(where.glob("*.yaml"), key=lambda p: p.name)
            if p.is_file() and plain_name(p.stem)]


def path_of(root: Path, name: str) -> Path:
    return folder(root) / f"{name}.yaml"


def read(root: Path, name: str) -> tuple[bytes, tuple[Song, ...]]:
    """`(bytes, songs)` of setlist `name`; `SetlistError` for one that will
    not read, `FileNotFoundError` for none."""
    data = path_of(root, name).read_bytes()
    try:
        text = data.decode()
    except UnicodeDecodeError as exc:
        raise SetlistError([f"not UTF-8 text: {exc}"]) from exc
    return data, load_text(text)


def using(root: Path, rig: str) -> list[str]:
    """The setlists of config/setlists/ with a song on rig `rig`, by name. One
    that will not read is left out: what it says is not known."""
    found = []
    for name in names(root):
        try:
            _, songs = read(root, name)
        except (OSError, SetlistError):
            continue
        if any(song.rig == rig for song in songs):
            found.append(name)
    return found


def write_new(root: Path, name: str, data: bytes) -> Path:
    """A setlist that was not there: created exclusively, so a file another
    program wrote in between is never replaced (`FileExistsError`)."""
    path = path_of(root, name)
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o666)
    try:
        os.write(handle, data)
        os.fsync(handle)
    finally:
        os.close(handle)
    return path


def write(root: Path, name: str, data: bytes) -> Path:
    """`data` over setlist `name`, whole or not at all (`state.write_atomically`)."""
    from .state import write_atomically

    path = path_of(root, name)
    path.parent.mkdir(parents=True, exist_ok=True)
    write_atomically(path, data.decode())
    return path


def rename(root: Path, name: str, to: str) -> Path:
    """Setlist `name` to `to`, by a hard link (which fails if `to` is taken,
    `FileExistsError`, so nothing is moved over) and the unlink of the old
    name, as the rig bin moves a rig (rigbin.py)."""
    src, dst = path_of(root, name), path_of(root, to)
    os.link(src, dst, follow_symlinks=False)
    os.unlink(src)
    return dst


def to_bin(root: Path, name: str, data: bytes, now: datetime | None = None) -> Path:
    """A copy of setlist `name`'s bytes in the bin, `config/setlists/.deleted/
    <name>-<stamp>.yaml` (`-2`, `-3` for a second in the same second), before
    the delete unlinks it: the bin file."""
    where = folder(root) / BIN
    where.mkdir(parents=True, exist_ok=True)
    ignore = where / ".gitignore"
    if not ignore.exists():
        ignore.write_text(IGNORE)
    stamp = (now or datetime.now(timezone.utc)).astimezone(timezone.utc).strftime(STAMP)
    n = 1
    while True:
        target = where / f"{name}-{stamp}{'' if n == 1 else f'-{n}'}.yaml"
        try:
            handle = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o666)
        except FileExistsError:
            n += 1
            continue
        try:
            os.write(handle, data)
            os.fsync(handle)
        finally:
            os.close(handle)
        return target
