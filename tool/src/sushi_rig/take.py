"""A take is a folder: its stems, the config that made them, and how they line up.

Issue #55. The premise of this project is that a tone is a readable, versioned
artefact rather than state trapped in a session file, and a recording made by
that tone should not throw the connection away. So a take is not loose WAVs. It
carries the config that was live, which makes it a take you can re-amp through
the exact rig that made it, months later, because the rig is in the folder.

## Layout

    <takes>/<name>/
        take.yaml         what this is, and how its stems line up
        config.json       the config that was live, amp included
        rig.yaml          the v2 rig it was compiled from, when there was one
        guitar.wav        what you heard
        guitar-dry.wav    what went in
        vocal.wav
        vocal-dry.wav
        cover.png         a frame of the visualiser, when a page had one to give (#228)
    <takes>/_archive/<name>/<recorded at>/    an earlier take of that name

Naming and archiving follow `save`, as the issue asks, rather than inventing a
second convention: a take's name passes `save.NAME_PATTERN` — the security
boundary for names arriving over unauthenticated OSC, which is exactly how the
record button will send them — and recording over a name archives the old take
instead of replacing it. Nothing recorded is ever lost; that matters more here
than for configs, because a config can be re-captured and a performance cannot.

The archive is `_archive`, not `archive`. `NAME_PATTERN` allows a take called
"archive", which would have been the archive directory; it cannot start with an
underscore, so `_archive` can never collide with a take.

A take recorded without a name is `<rig>-<date>-take-<nn>` (#134,
`default_name`): `electric-clean-2026-11-12-take-03` is the third take of that
rig that day, which says what was played, when, and which attempt, and is
found again without having been typed. Until then it was the moment alone,
`take-20261112-142501`; takes named so are takes like any other, here and in
the archive, and count towards nobody's number.

A stem is named after its channel, which is the track's name in the config, and
its tap: the processed stem gets the plain name because it is what you heard,
and the dry tap carries the suffix.

A rig with recording groups (#400) has no stem per channel. Its take holds
one stem per group a channel is in, `group_<name>.wav`, the group track's
output, with `groups:` in take.yaml saying which channels are summed in each;
a group with no channel is silent and is not written. `take check` holds a
take of such a rig to that (`check_groups`).

## The offset is carried, not compensated

The dry tap leads the processed stem by the rig's buffering — 257 samples, 5.35
ms, as measured at a quantum of 256, the default then (not measured at 128). The issue leaves open whether to compensate on write or
carry the number, and says both are defensible. Carried, for three reasons:

1. **Compensating needs the number before the first sample is written.** The
   shift is applied by writing silence ahead of a stem, and a WAV cannot have
   audio inserted at its start afterwards without rewriting the whole file.
   Before a take the only number available is an assumption (one quantum) or
   an earlier measurement — and this project does not write in numbers it has
   not measured. Carrying lets the offset be measured from this take, after it,
   and recorded beside audio nothing has touched.
2. **A stem is a capture.** The fixture corollary of principle 1
   (docs/design/principles.md) was paid for once
   already: a capture tidied into something neater encodes a guess as a fact.
   If an offset is ever wrong, a carried one is corrected by editing one line;
   a compensated one is baked into every stem.
3. **Re-amping wants the dry signal exactly as it arrived**, and re-amping is
   the reason a dry tap exists at all.

The cost is principle 7's: the stems do not line up by themselves in a DAW. So
`take.yaml` states the fix as a sentence in milliseconds near its top, making it
a slide rather than a calculation. If the friction turns out to matter in use,
compensation can be added at finish time as an option; the number it needs is
already in the file.

## No two stems from one port

Refused before the take starts, not reported after it. Two stems from one port
are one signal under two names, and the routing that ships today produces
exactly that: `guitar_vocal.json` sends both tracks to engine bus 0, where Sushi
sums them into the monitor mix, so a "processed guitar" tap there carries the
vocal too. #57 requires that neither stem contain the other. A stem whose file
name says "guitar" while it holds the vocal is a lie this module will not write.

## Two phases

`start_take` makes the folder, copies the config, and writes `take.yaml` marked
`complete: false` before a sample is recorded; `finish_take` records the
offsets and marks it complete. A rig killed mid-take therefore leaves a folder
that still describes itself, says plainly that it was cut off, and points at
what was captured — principle 9 applied to a recording. Metadata is replaced
atomically, so a kill *during* that write cannot leave a half-written file.

`complete` means the take recorded what it was asked to, not only that its
folder was finished: a take whose capture failed (`capture.error`, which is
the recorder's own failure, or a capture engine or recorder that did not start) is
finished with `complete: false` and the failure beside it. Until 2026-11-02 it
was finished `complete: true`, and the rig's first take from the web UI said so
beside `frames: 0` and an engine that never started; anything filtering takes
on the flag would have kept it as a good one. `check_take` reports that
contradiction in a take written before then (`Take.failed`).

What is not here: capturing audio (#53, `recorder.py`, streams into the paths
`start_take` returns), measuring the offset (the caller passes it in, with what
measured it), and the record button, which is `transport.py` (#57).

## The cover

`cover.png` (#228) is a frame of the visualiser, sent by a page that had it
drawing when the take stopped, and written by `write_cover` after the take is
finished: never by the recorder, never during a take. It is not part of what a
take is. `take.yaml` does not list it, `check_take` and `repair_take` read only
the files `take.yaml` names, so a take with a cover checks as it did without
one, and a take with none (no page open, the visualiser off) is as whole as
any. One cover a take: the first written stays (`write_cover` refuses another).
"""

from __future__ import annotations

import json
import os
import re
import shutil
import stat
import struct
import subprocess
import sys
import threading
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Collection, Sequence

from .save import NAME_PATTERN, unused_path
from .signals import SUBTYPES, repair_wav, wav_info

# Bumped when the shape of take.yaml changes incompatibly. A reader that meets a
# version it does not know refuses rather than guessing, for machine.py's
# reason: a guess about what a field means here is a take that lines up wrong.
SCHEMA_VERSION = 1

TAKE_FILE = "take.yaml"
CONFIG_FILE = "config.json"
RIG_FILE = "rig.yaml"  # the v2 rig the config was compiled from, when there was one
ARCHIVE_DIR = "_archive"
COVER_FILE = "cover.png"  # a frame of the visualiser (#228): `write_cover`

DRY = "dry"
PROCESSED = "processed"
TAPS = (PROCESSED, DRY)

# Regenerated on every write: take.yaml is read back and rewritten by
# `finish_take`, which would drop any comment a human had added.
_HEADER = (
    "# A take recorded by sushi-rig. The stems are exactly as captured; see\n"
    "# `alignment` for how they line up. config.json is the rig that made them,\n"
    "# rig.yaml the file it was compiled from, and `library` the commit the\n"
    "# library was at.\n"
)


class TakeError(ValueError):
    """A take that must not be started, or a folder that is not a take.

    Carries every problem rather than the first, the way `RigSpec.validate`
    and `MachineSpec.validate` do: a take set up wrong should be fixed in one
    pass, not one error per attempt, with a performance waiting on it.
    """

    def __init__(self, problems: list[str]):
        self.problems = problems
        super().__init__("; ".join(problems))


def default_takes_dir() -> Path:
    """Where takes go unless told otherwise: `~/sushi-rig-takes`.

    Outside the checkout on purpose. Inside it, a takes directory has to be
    gitignored — `*.wav` already is — and `git clean -x` deletes ignored files,
    so a routine cleanup would wipe every performance recorded. A half-ignored
    layout is no better: take.yaml and config.json would be committable while
    the stems beside them were not.

    `paths.py` resolves the *checkout* from the package's own location and never
    from `$HOME`, and that rule is right for code. Takes are the player's, not a
    checkout's, so two worktrees writing to one place is the intent here.
    """
    return Path.home() / "sushi-rig-takes"


# --------------------------------------------------------------------------- #
# Decisions
# --------------------------------------------------------------------------- #

@dataclass(frozen=True)
class Stem:
    """One file in a take.

    `channel` is the track it belongs to, by the name the config gives it.
    `tap` is `processed` (what you heard) or `dry` (what went in). `port` is the
    PipeWire port it was captured from, recorded because it is the one thing
    that says what is actually in the file — two stems meant to be different
    and captured from one port are visibly the same signal here. It is named as
    the machine file names it, by alias (`Audient iD14:capture_AUX0`); the JACK
    name it was linked from on the day is in `capture.engine.sources`.

    `latency_samples` is how much later this stem's audio is than the dry
    taps', which are the moment the sound entered the rig. Dry stems are 0;
    `None` means not measured.
    """

    channel: str
    tap: str
    port: str
    latency_samples: int | None = None

    @property
    def filename(self) -> str:
        return stem_filename(self.channel, self.tap)


def _with_reference(stems: Sequence[Stem]) -> list[Stem]:
    """Dry stems at latency 0, which is what being the reference means.

    Left as `None` they were written as `latency_samples: null`, which reads as
    "not measured" — wrong, and exactly the kind of near-enough a reader then
    has to second-guess.
    """
    return [
        Stem(s.channel, s.tap, s.port, 0) if s.tap == DRY and s.latency_samples is None else s
        for s in stems
    ]


def stem_filename(channel: str, tap: str) -> str:
    """`guitar.wav` for what you heard, `guitar-dry.wav` for what went in."""
    return f"{channel}.wav" if tap == PROCESSED else f"{channel}-{tap}.wav"


def check_name(name: Any) -> list[str]:
    if not isinstance(name, str) or not NAME_PATTERN.fullmatch(name):
        return [
            f"invalid take name {name!r}: must match {NAME_PATTERN.pattern} "
            "(lowercase letters, digits, '-', '_'; starts with a letter or digit; "
            "max 64 characters) — the same rule as a config's"
        ]
    return []


# The longest name `NAME_PATTERN` passes. Written out, since the pattern does
# not say it as a number; test_take.py holds the two together.
NAME_MAX = 64

# How many digits of take number a default name always has room for, and so
# how much of a long rig name it keeps: `NAME_MAX` less `-YYYY-MM-DD-take-`
# and this many digits, 43 characters. Fixed, so that what a rig is called in
# its takes' names never depends on how many takes it has had.
NUMBER_ROOM = 4
RIG_ROOM = NAME_MAX - len("-0000-00-00-take-") - NUMBER_ROOM


def rig_in_name(rig: str) -> str:
    """`rig` as the start of its takes' default names: at most `RIG_ROOM`
    characters that the rule for names passes. Pure.

    A rig's name is its file's, and one the rule would refuse (capitals, a
    space, a dot) is spelt so that it passes rather than left to refuse
    every take recorded without a name: the default is never the reason
    RECORD does nothing. Whatever is not a lowercase letter or a digit is a
    separator; a run of separators becomes its first, and none is kept at
    either end, so the date never follows two (`My Rig!` is `my-rig`). That
    holds for a name the rule would pass too: `a__b` is `a_b` in its takes.

    A long name is cut once, to `RIG_ROOM`, whatever the take's number: cut
    by as much as each number needed, a rig of 45 characters became one of
    44 at its hundredth take, and from then on counted with whatever rig
    had that shorter name. Two rigs alike in their first `RIG_ROOM`
    characters, or alike but for their separators, share one run of
    numbers; that costs a number, never a take."""
    part = re.sub(r"[^a-z0-9_-]", "-", str(rig).lower())
    part = re.sub(r"[-_]{2,}", lambda run: run.group()[0], part).strip("-_")
    return part[:RIG_ROOM].rstrip("-_") or "rig"


def default_name(rig: str, day: date, taken: Collection[str]) -> str:
    """The name of a take recorded without one: `<rig>-<date>-take-<nn>`,
    `electric-clean-2026-11-12-take-03` (#134).

    `rig` is the running rig's name (as `rig_in_name` spells it), `day` the
    day as the player's clock has it (local, because the name is for the
    player to recognise; `take.yaml` records the moment in UTC) and `taken`
    the names to count from (`names_used`: the takes folder and its
    archive). Pure.

    The number is one more than the highest among `taken` for that rig and
    day. So a take that was archived keeps its number, and a gap below the
    highest (a take renamed or deleted) is never filled, which keeps the
    numbers in the order the takes were played. It is not a promise that a
    number is never given twice: nothing remembers a take once it is gone
    from both folders, so removing the newest take frees its number, and
    the next take gets it. Two digits, so take 10 sorts after take 9, and
    as many as it needs past 99.

    Takes are counted by the name this would give them, whatever digits the
    number is written with: one numbered by hand (`-take-3`) counts, and a
    name that only looks like one does not. The name fits `NAME_MAX` up to
    take 9999 of the longest rig name (`NUMBER_ROOM`); the next would be
    refused by the name rule, loudly, and has to be named by hand.
    """
    stem = f"{rig_in_name(rig)}-{day.strftime('%Y-%m-%d')}-take-"
    highest = 0
    for name in taken:
        name = str(name)
        if name.startswith(stem) and re.fullmatch(r"[0-9]+", name[len(stem):]):
            highest = max(highest, int(name[len(stem):]))
    return f"{stem}{highest + 1:02d}"


def check_stems(stems: Sequence[Stem]) -> list[str]:
    """Every reason these stems cannot make an honest take. Empty means fine.

    Pure, and run before anything is written: a take set up wrong is refused
    while there is still no performance to lose.
    """
    if not stems:
        return ["a take needs at least one stem"]
    problems: list[str] = []
    for stem in stems:
        if not isinstance(stem.channel, str) or not NAME_PATTERN.fullmatch(stem.channel):
            # It becomes a file name, and it comes from a config's track name.
            problems.append(
                f"channel {stem.channel!r} cannot name a file: it must match "
                f"{NAME_PATTERN.pattern}"
            )
        if stem.tap not in TAPS:
            problems.append(
                f"stem {stem.channel!r}: tap must be one of {', '.join(TAPS)}, "
                f"got {stem.tap!r}"
            )
        if not isinstance(stem.port, str) or ":" not in stem.port:
            problems.append(
                f"stem {stem.channel!r} ({stem.tap}): port {stem.port!r} is not in "
                "<client>:<port> form"
            )
        latency = stem.latency_samples
        if latency is not None and (type(latency) is not int or latency < 0):
            problems.append(
                f"stem {stem.channel!r} ({stem.tap}): latency_samples must be a "
                f"whole number of samples, 0 or more, or unset (got {latency!r})"
            )
        elif stem.tap == DRY and latency not in (None, 0):
            problems.append(
                f"stem {stem.channel!r}: a dry tap is the reference the others are "
                f"measured from, so its latency is 0, not {latency}"
            )

    seen_files: dict[str, Stem] = {}
    for stem in stems:
        if stem.filename in seen_files:
            problems.append(f"two stems would both be written to {stem.filename}")
        seen_files[stem.filename] = stem

    by_port: dict[str, list[Stem]] = {}
    for stem in stems:
        by_port.setdefault(stem.port, []).append(stem)
    for port, sharing in by_port.items():
        if len(sharing) > 1:
            names = " and ".join(s.filename for s in sharing)
            problems.append(
                f"{names} would both be captured from {port}, so they are one signal "
                f"under two names. If these are two channels' processed outputs, "
                f"they are being summed before they reach that port — give each "
                f"track its own engine output bus so each can be tapped on its own"
            )
    return problems


def alignment_note(stems: Sequence[Stem], sample_rate: int) -> str:
    """How the stems line up, as a sentence a musician can act on.

    Derived from the stems' `latency_samples` every time, never stored as the
    truth: `take.yaml` carries this sentence for a person reading the file, but
    the number is what is authoritative, and `check_take` reports the sentence
    as stale if someone corrects the number by hand.
    """
    late: dict[int, list[str]] = {}
    unmeasured = []
    for stem in stems:
        if stem.latency_samples is None:
            if stem.tap != DRY:
                unmeasured.append(stem.filename)
        elif stem.latency_samples > 0:
            late.setdefault(stem.latency_samples, []).append(stem.filename)

    has_dry = any(stem.tap == DRY for stem in stems)
    sentences = []
    for samples, files in sorted(late.items()):
        ms = 1000.0 * samples / sample_rate
        verb = "is" if len(files) == 1 else "are"
        if has_dry:
            sentences.append(
                f"{_listed(files)} {verb} {samples} samples ({ms:.2f} ms) later than "
                f"the dry stems. To line them up in a DAW, move "
                f"{'it' if len(files) == 1 else 'them'} {ms:.2f} ms earlier."
            )
        else:
            # Nothing to slide against. The old wording told people to line a
            # stem up with dry stems the take did not have.
            sentences.append(
                f"{_listed(files)} {verb} {samples} samples ({ms:.2f} ms) behind "
                f"what was played."
            )
    measured = {s.latency_samples for s in stems if s.latency_samples is not None}
    if not has_dry and len(measured) == 1 and not unmeasured and late:
        sentences.append("There is no dry tap, and the stems line up with each other.")
    if unmeasured:
        sentences.append(
            f"The offset of {_listed(unmeasured)} was not measured, so "
            f"{'it is' if len(unmeasured) == 1 else 'they are'} exactly as captured "
            f"and may need lining up by ear."
        )
    return " ".join(sentences) or "All the stems line up as they are."


def _recorded_at(value: Any) -> datetime | None:
    """`recorded_at` as written, or as YAML reads it back after a hand edit.

    An unquoted timestamp in YAML loads as a `datetime`, not a string, and a
    naive one at that; this file is always written in UTC, so that is what a
    naive one means.
    """
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value)
        except ValueError:
            return None
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    return None


def check_format(sample_rate: Any, subtype: Any, quantum: Any) -> list[str]:
    """The numbers every later step divides by or writes into a header.

    Checked when a take starts, because the first thing that would otherwise
    notice a sample rate of 0 is `finish_take` dividing by it — after the
    performance, leaving a take that can never be marked complete.
    """
    problems = []
    if type(sample_rate) is not int or sample_rate <= 0:
        problems.append(f"sample_rate must be a positive whole number of Hz, got {sample_rate!r}")
    if subtype not in SUBTYPES:
        problems.append(f"subtype {subtype!r} is not one of {', '.join(SUBTYPES)}")
    if quantum is not None and (type(quantum) is not int or quantum <= 0):
        problems.append(f"quantum must be a positive block size or unset, got {quantum!r}")
    return problems


def check_channels(stems: Sequence[Stem], config: Any, roles: Collection[str] = ()) -> list[str]:
    """Every stem's channel is a track the config actually has.

    A stem is named after its track, and that name is how a take is re-amped:
    `guitr.wav` beside a config with no `guitr` track cannot be put back through
    anything.

    The one exception is a dry tap shared by channels that play from one
    input (`transport.rig_stems`): it is one signal, so it is named for the
    input role, which is how the rig says which channels to re-amp it through.
    `roles` are the input roles of the take's rig (`rig_input_roles`).
    """
    tracks = config.get("tracks") if isinstance(config, dict) else None
    if not isinstance(tracks, list):
        return []
    names = {t.get("name") for t in tracks if isinstance(t, dict)}
    roles = set(roles)
    return [
        f"stem {stem.filename} names channel {stem.channel!r}, but the config has no "
        f"such track (it has {', '.join(sorted(map(str, names))) or 'none'})"
        + (f" and the rig no such input (it has {', '.join(sorted(roles))})"
           if stem.tap == DRY and roles else "")
        for stem in stems
        if stem.channel not in names and not (stem.tap == DRY and stem.channel in roles)
    ]


def rig_input_roles(rig_text: str | None) -> set[str]:
    """The input roles a rig file's channels play from; empty for no rig, or
    one that cannot be read (its own check reports that)."""
    import yaml

    if rig_text is None:
        return set()
    try:
        parsed = yaml.safe_load(rig_text)
    except yaml.YAMLError:
        return set()
    channels = parsed.get("channels") if isinstance(parsed, dict) else None
    return {
        c["input"] for c in (channels if isinstance(channels, list) else [])
        if isinstance(c, dict) and isinstance(c.get("input"), str)
    }


def recorded_groups(rig_text: str | None) -> dict[str, list[str]] | None:
    """For a rig with recording groups (#400), each group a take records, by
    its stem's track (`group_<name>`), and the channels in it, in the rig's
    order. A group no channel is in is left out: its track is silent, so a
    take has no stem of it. None for a rig without `recording:`, for no rig,
    or one that cannot be read (its own check reports that)."""
    import yaml

    from .rigfile import group_track

    if rig_text is None:
        return None
    try:
        parsed = yaml.safe_load(rig_text)
    except yaml.YAMLError:
        return None
    recording = parsed.get("recording") if isinstance(parsed, dict) else None
    groups = recording.get("groups") if isinstance(recording, dict) else None
    if not isinstance(groups, list):
        return None
    channels = parsed.get("channels")
    channels = [c for c in (channels if isinstance(channels, list) else []) if isinstance(c, dict)]
    recorded = {}
    for group in groups:
        members = [c["name"] for c in channels if c.get("group") == group and isinstance(c.get("name"), str)]
        if isinstance(group, str) and members:
            recorded[group_track(group)] = members
    return recorded


def check_groups(stems: Sequence[Stem], groups: dict[str, list[str]] | None) -> list[str]:
    """A take of a rig with recording groups (#400) records the master and
    each group with a channel in it, and no channel's own output, which such a
    rig does not have: a stem of one is the compiler's assumption from before
    groups, and a stem of an empty group is silence under a name. Each group
    with a channel in it must have its stem: without it, what those channels
    played is in the master alone. `groups` is `recorded_groups`'s answer;
    None checks nothing."""
    from .rigfile import GROUP_PREFIX, MASTER

    if groups is None:
        return []
    problems = []
    recorded = {stem.channel for stem in stems if stem.tap == PROCESSED}
    for group, channels in groups.items():
        if group not in recorded:
            problems.append(
                f"{stem_filename(group, PROCESSED)} is not in the take, and {_listed(list(channels))} "
                f"{'is' if len(channels) == 1 else 'are'} in that group: what {'it' if len(channels) == 1 else 'they'} "
                f"played is in no stem but the master"
            )
    for stem in stems:
        if stem.tap != PROCESSED or stem.channel == MASTER or stem.channel in groups:
            continue
        if stem.channel.startswith(GROUP_PREFIX):
            problems.append(
                f"stem {stem.filename} is a recording group no channel is in, so its track is "
                f"silent and a take does not record it"
            )
        else:
            problems.append(
                f"stem {stem.filename} is the own output of channel {stem.channel!r}, and in a rig with "
                f"recording groups a channel has none: it is recorded in its group's stem, or in the "
                f"master alone"
            )
    return problems


def describe_alignment(take: "Take") -> str | None:
    """The sentence to show a person: recomputed for a finished take, so a
    corrected number is never undercut by a stale sentence; the stored one for a
    take that was cut off; nothing when the take cannot say."""
    if not take.complete:
        alignment = take.metadata.get("alignment")
        note = alignment.get("note") if isinstance(alignment, dict) else None
        return note if isinstance(note, str) else None
    rate = take.metadata.get("sample_rate")
    if type(rate) is not int or rate <= 0 or check_stems(take.stems):
        return None
    return alignment_note(take.stems, rate)


def _listed(names: Sequence[str]) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def take_metadata(
    name: str,
    stems: Sequence[Stem],
    *,
    sample_rate: int,
    subtype: str,
    quantum: int | None,
    recorded_at: datetime,
    config_source: str,
    complete: bool,
    measured_by: str = "",
    capture: dict[str, Any] | None = None,
    rig: str | None = None,
    library: dict[str, Any] | None = None,
    kept: dict[str, Any] | None = None,
    groups: dict[str, list[str]] | None = None,
) -> dict[str, Any]:
    """take.yaml as written: what a person needs first, first.

    `capture` is what the recorder says it captured and lost
    (`recorder.Recording.summary`). Near the top, because a take with a gap in
    it, or one whose writer died, is one a person needs to know about before
    they use it.

    `rig` is the file in the folder holding the v2 rig the config was compiled
    from, or None for a v1 config, which has no such file. `library` is where
    the library was when the take was made (`library_state`), or None when
    that could not be read. Both are written as null rather than left out, so
    a take from before they existed and a take that had nothing to say look
    the same, on purpose: neither names a rig.

    `kept` is for a take Keep that saved from the recorder's buffer (#225):
    `{"seconds", "mode"}`, how much of what had just been played it holds
    (its `recorded_at` being when that began) and which of the buffer's
    modes held it, `mix` or `stems`. Left out of any other take, whose
    take.yaml is as it always was.

    `groups` is for a take of a rig with recording groups (#400,
    `recorded_groups`): each group recorded, by its stem's track, and the
    channels summed in it. Left out of any other take.
    """
    failure = capture_failure(capture)
    if complete:
        note = alignment_note(stems, sample_rate)
    elif failure:
        note = (
            "This take failed, so no offsets were measured: " + failure + ". "
            "The stems hold whatever was captured before it, which may be nothing."
        )
    else:
        note = (
            "This take was cut off before it finished, so no offsets were "
            "measured. The stems hold everything captured up to then."
        )
    return {
        "schema_version": SCHEMA_VERSION,
        "name": name,
        "complete": complete,
        "recorded_at": recorded_at.astimezone(timezone.utc).isoformat(timespec="seconds"),
        **({"kept": dict(kept)} if kept is not None else {}),
        **({"capture": dict(capture)} if capture is not None else {}),
        "alignment": {
            "note": note,
            "measured_by": measured_by,
        },
        "sample_rate": sample_rate,
        "subtype": subtype,
        "quantum": quantum,
        "config": CONFIG_FILE,
        "config_source": config_source,
        "rig": rig,
        "library": library,
        **({"groups": {k: list(v) for k, v in groups.items()}} if groups is not None else {}),
        "stems": [
            {
                "file": stem.filename,
                "channel": stem.channel,
                "tap": stem.tap,
                "port": stem.port,
                "latency_samples": stem.latency_samples,
            }
            for stem in stems
        ],
    }


# --------------------------------------------------------------------------- #
# Reading a take back
# --------------------------------------------------------------------------- #

@dataclass
class Take:
    """A take folder, as read back from disk."""

    folder: Path
    metadata: dict[str, Any]
    stems: list[Stem] = field(default_factory=list)

    @property
    def complete(self) -> bool:
        """What take.yaml says. A take written before 2026-11-02 can say
        `true` of a capture that failed; `failed` says whether it did."""
        return self.metadata.get("complete") is True

    @property
    def failed(self) -> str | None:
        """The capture's own failure, or None: what makes a finished take not
        complete (`capture_failure`)."""
        return capture_failure(self.metadata.get("capture"))


def capture_failure(capture: Any) -> str | None:
    """Why a take's capture failed, or None: the recorder's summary's `error`.

    It is set when the recorder's writer stopped, and when the capture engine
    or the recorder did not start (`transport.TakeSession`). Not an engine
    that would not stop (`stop_error`): the recorder holds every block pushed,
    and the take is whole. Not the engine's own `error`
    (`capture.engine.error`) either: that is the first exception of a process
    callback that carried on, a block lost and counted, and the take around it
    is still a take. `check_take` reports both on their own."""
    if isinstance(capture, dict) and isinstance(capture.get("error"), str) and capture["error"]:
        if capture["error"].startswith(OLD_STOP_ERROR):
            return None  # an old take's stop failure: see `stop_failure`
        return capture["error"]
    return None


# What `transport.TakeSession.stop` wrote into `capture.error` before
# 2026-11-02, when an engine would not stop, for a take whose stems are whole.
# It is now `capture.stop_error`; an old take is read the same way.
OLD_STOP_ERROR = "the capture engine did not stop cleanly"


def stop_failure(capture: Any) -> str | None:
    """An engine that would not stop: `capture.stop_error`, or the same
    sentence in an old take's `capture.error`. Not a failed capture: the
    recorder holds every block pushed."""
    if not isinstance(capture, dict):
        return None
    stop, error = capture.get("stop_error"), capture.get("error")
    if isinstance(stop, str) and stop:
        return stop
    if isinstance(error, str) and error.startswith(OLD_STOP_ERROR):
        return error
    return None


def _check_rig_file(folder: Path, rig: Any) -> list[str]:
    """The rig file a take names must be there and be a rig file.

    Only its shape is checked, not that it compiles to config.json: a rig that
    needed plugins to compile would make `take check` need them too, and the
    config is the record of what ran. The rig is the record of what was meant.
    """
    import yaml

    from .spec import looks_like_rig_file

    if rig != RIG_FILE:
        return [f"rig is {rig!r}, but this tool writes the rig as {RIG_FILE!r}"]
    try:
        parsed = yaml.safe_load((folder / RIG_FILE).read_text())
    except OSError as exc:
        return [f"{RIG_FILE} is missing, so the take no longer says what rig it was compiled from: {exc}"]
    except yaml.YAMLError as exc:
        return [f"{RIG_FILE} is not valid YAML: {exc}"]
    if not looks_like_rig_file(parsed):
        return [f"{RIG_FILE} is not a channels-and-master rig file"]
    return []


def library_state(root: Path) -> dict[str, Any] | None:
    """Where the library is: the commit `root` is at, and whether its tracked
    files have uncommitted changes. None when the commit cannot be read, which
    is said in the take as null rather than guessed at.

    The library is the checkout itself until #27 moves it out; this is what
    lets a take say which commit of config/ made it, which `config_source`
    alone (a path) cannot once that file has moved on.

    Three things it will not do. It will not report an enclosing repository's
    commit for a `root` that is not itself a checkout (`git -C` walks upward,
    so the top level is checked against `root`). It will not call the library
    dirty for an untracked scratch file: `dirty` is about the tracked files,
    since those are the library. And it will not throw away a commit it has
    read because the status call failed: `dirty` is then None, said as such.
    """
    env = {**os.environ, "GIT_OPTIONAL_LOCKS": "0"}  # status must not take the index lock

    def git(*args: str) -> str | None:
        try:
            done = subprocess.run(
                ["git", "-C", str(root), *args],
                capture_output=True, text=True, check=False, timeout=10, env=env,
            )
        except (OSError, subprocess.SubprocessError):
            return None
        return done.stdout if done.returncode == 0 else None

    top = git("rev-parse", "--show-toplevel")
    try:
        if top is None or Path(top.strip()).resolve() != Path(root).resolve():
            return None
    except OSError:
        return None
    commit = git("rev-parse", "HEAD")
    if not commit or not commit.strip():
        return None
    status = git("status", "--porcelain", "--untracked-files=no")
    return {
        "commit": commit.strip(),
        "dirty": None if status is None else bool(status.strip()),
    }


def check_library(library: Any) -> list[str]:
    """`library` is null or `{commit: str, dirty: bool | null}`; anything else
    is a damaged record, reported rather than read as nothing to say."""
    if library is None:
        return []
    if (
        isinstance(library, dict)
        and set(library) == {"commit", "dirty"}
        and isinstance(library["commit"], str) and library["commit"]
        and (library["dirty"] is None or isinstance(library["dirty"], bool))
    ):
        return []
    return [
        f"library is {library!r}, not null or a mapping of commit and dirty, so the "
        f"take no longer says where the library was"
    ]


def _check_rig_text(rig_text: str) -> list[str]:
    """What `start_take` is given as the rig must be a rig file, before
    anything is written; the same test `take check` applies afterwards."""
    import yaml

    from .spec import looks_like_rig_file

    try:
        parsed = yaml.safe_load(rig_text)
    except yaml.YAMLError as exc:
        return [f"the rig text is not valid YAML: {exc}"]
    if not looks_like_rig_file(parsed):
        return ["the rig text is not a channels-and-master rig file"]
    return []


def load_take(folder: Path) -> Take:
    """Read take.yaml. Raises `TakeError` only for a folder that is not a take.

    Anything that is wrong *with* a take comes from `check_take` instead, so a
    damaged take can still be opened and described.
    """
    import yaml

    folder = Path(folder)
    path = folder / TAKE_FILE
    try:
        raw = yaml.safe_load(path.read_text())
    except OSError as exc:
        raise TakeError([f"{folder} is not a take: cannot read {TAKE_FILE}: {exc}"]) from exc
    except yaml.YAMLError as exc:
        raise TakeError([f"{path} is not valid YAML: {exc}"]) from exc
    if not isinstance(raw, dict):
        raise TakeError([f"{path}: expected a mapping, got {type(raw).__name__}"])
    if raw.get("schema_version") != SCHEMA_VERSION or type(raw.get("schema_version")) is not int:
        raise TakeError([
            f"{path}: schema_version {raw.get('schema_version')!r} is not one this tool "
            f"reads ({SCHEMA_VERSION}). Not guessing at the rest of the file"
        ])
    # Entries that are not mappings are skipped here and *reported* by
    # `check_take`. Skipping them silently made a four-stem take with one
    # damaged entry check out as "ok, 3 stem(s)".
    stems = []
    entries = raw.get("stems")
    for entry in entries if isinstance(entries, list) else []:
        if isinstance(entry, dict):
            stems.append(Stem(
                channel=entry.get("channel"),
                tap=entry.get("tap"),
                port=entry.get("port"),
                latency_samples=entry.get("latency_samples"),
            ))
    return Take(folder, raw, stems)


def _count(value: Any) -> int:
    """A whole number from a hand-editable file, or 0: a take.yaml that says
    `xruns: lots` has not told us of any, and `check_take` must not crash on it."""
    return value if type(value) is int and value > 0 else 0


def _check_capture_witnesses(capture: dict[str, Any], meta: dict[str, Any],
                             stems: Sequence[Stem]) -> list[str]:
    """What the capture engine and the recorder's silence watch saw, as problems.

    Neither is a lost frame, which is why the recorder's own count can read
    zero beside them: audio that arrived as zeros (#81), a missed deadline, a
    block size that changed mid-take. Each is something a person should know
    before trusting the take, and none is certain, so each says what it might
    be rather than that it is a fault.
    """
    problems: list[str] = []
    silent = capture.get("silent_blocks")
    if isinstance(silent, dict):
        port_of = {stem.filename: stem.port for stem in stems}
        for label, info in sorted(silent.items(), key=lambda item: str(item[0])):
            count = _count(info.get("count")) if isinstance(info, dict) else 0
            if not count:
                continue
            at = info.get("first_at_seconds")
            where = f", first {at:.1f} s in" if isinstance(at, (int, float)) and not isinstance(at, bool) else ""
            port = port_of.get(str(label).split("[")[0])
            problems.append(
                f"{label}{f' (captured from {port})' if port else ''} went silent {count} time(s) "
                f"after carrying signal{where}: a block of exact zeros, which is what a dropped "
                f"link looks like and nothing was counted as lost. A noise gate or a muted "
                f"chain looks the same; listen at that point"
            )
    engine = capture.get("engine")
    if isinstance(engine, dict):
        if engine.get("error"):
            errors = _count(engine.get("errors"))
            problems.append(
                f"the capture engine failed: {engine['error']}"
                + (f" ({errors} time(s) in all)" if errors > 1 else "")
            )
        if _count(engine.get("xruns")):
            problems.append(
                f"the audio server reported {engine['xruns']} xrun(s) during the take — a "
                f"deadline was missed, so audio may be missing that nothing counted as lost"
            )
        if _count(engine.get("skipped_frames")):
            problems.append(
                f"the capture engine could not copy {engine['skipped_frames']} frame(s) in "
                f"{_count(engine.get('skipped_blocks'))} block(s), so they are not in the stems "
                f"and the recorder does not know"
            )
        if _count(engine.get("off_quantum_blocks")):
            problems.append(
                f"{engine['off_quantum_blocks']} block(s) were not the take's quantum of "
                f"{meta.get('quantum')} frames — the graph ran at another block size than the "
                f"plan, so take.yaml says quantum: {meta.get('quantum')} for audio that did not"
            )
        if _count(engine.get("quantum_changes")):
            problems.append(
                f"the block size changed {engine['quantum_changes']} time(s) during the take, "
                f"so its quantum ({meta.get('quantum')}) is not what all of it ran at"
            )
    return problems


def check_take(take: Take) -> list[str]:
    """Every problem with a take, including that it was never finished.

    An unfinished take is reported, loudly, but still opened and described:
    whatever it captured is still a performance.
    """
    problems = []
    meta = take.metadata
    failed = take.failed
    if not take.complete and not failed:
        problems.append(
            "this take was never finished — the rig stopped mid-take, so its stems "
            "hold whatever was captured up to then and no offsets were measured. "
            "If a stem cannot be read, `sushi-rig take repair` fixes its header"
        )
    capture = meta.get("capture")
    if isinstance(capture, dict):
        if failed and capture.get("frames") == 0:
            problems.append(f"nothing was recorded: {failed} — the stems hold no audio")
        elif failed:
            problems.append(
                f"the recorder stopped early: {failed} — the stems hold "
                "what was written before it"
            )
        stopped = stop_failure(capture)
        if stopped:
            problems.append(
                f"{stopped} — the stems hold every block it pushed, but what "
                "it saw of the take (xruns, blocks it could not copy) is not in take.yaml"
            )
        if failed and take.complete:
            # The writer before 2026-11-02 finished a failed take as complete.
            problems.append(
                "take.yaml says complete: true beside a capture that failed, which this "
                "tool wrote before 2026-11-02; the take is not complete, and anything that "
                "trusts the flag would keep it as a good one"
            )
        lost = _count(capture.get("lost_frames"))
        if lost:
            dropouts = capture.get("dropouts") or []
            episodes = (len(dropouts) if isinstance(dropouts, list) else 0) + (
                capture.get("unrecorded_episodes") or 0
            )
            rate = _count(meta.get("sample_rate"))
            problems.append(
                f"the recorder lost audio {episodes} time(s)"
                + (f", {1000.0 * lost / rate:.1f} ms in all" if rate else "")
                + " — the stems are still aligned with each other, but each gap is "
                "a skip in the performance"
            )
        problems += _check_capture_witnesses(capture, meta, take.stems)
    problems += check_name(meta.get("name"))
    entries = meta.get("stems")
    if not isinstance(entries, list):
        problems.append(f"stems is not a list, so the take does not say what it holds (got {entries!r})")
        entries = []
    for index, entry in enumerate(entries):
        if not isinstance(entry, dict):
            problems.append(
                f"stem entry {index + 1} is {entry!r}, not a description of a stem, "
                f"so whatever file it was is no longer part of the take"
            )
    stem_problems = check_stems(take.stems)
    problems += stem_problems

    files = [entry.get("file") for entry in entries if isinstance(entry, dict)]
    for stem, written in zip(take.stems, files):
        if written != stem.filename:
            problems.append(
                f"stem {stem.channel!r} ({stem.tap}) is listed as {written!r}, but "
                f"this tool names it {stem.filename!r}"
            )

    config = take.folder / CONFIG_FILE
    try:
        parsed = json.loads(config.read_text())
    except OSError as exc:
        problems.append(f"{CONFIG_FILE} is missing, so the take no longer says what rig made it: {exc}")
    except ValueError as exc:
        problems.append(f"{CONFIG_FILE} is not valid JSON: {exc}")
    else:
        if not isinstance(parsed, dict) or not isinstance(parsed.get("tracks"), list):
            problems.append(f"{CONFIG_FILE} has no tracks, so it is not a Sushi config")
        else:
            rig_text = None
            if meta.get("rig") == RIG_FILE:
                try:
                    rig_text = (take.folder / RIG_FILE).read_text()
                except OSError:
                    pass  # reported by _check_rig_file below
            problems += check_channels(take.stems, parsed, rig_input_roles(rig_text))
            expected = recorded_groups(rig_text)
            problems += check_groups(take.stems, expected)
            written = meta.get("groups")
            if expected is not None and written != expected:
                problems.append(
                    f"take.yaml's groups are {written!r}, but {RIG_FILE} records {expected!r}: "
                    "a group's stem no longer says which channels are summed in it"
                )
            elif expected is None and written is not None:
                problems.append(
                    f"take.yaml lists groups {written!r}, but {RIG_FILE} has no recording groups"
                )

    rig = meta.get("rig")
    if rig is not None:
        problems += _check_rig_file(take.folder, rig)
    problems += check_library(meta.get("library"))

    rate, subtype = meta.get("sample_rate"), meta.get("subtype")
    format_problems = check_format(rate, subtype, meta.get("quantum"))
    problems += format_problems

    alignment = meta.get("alignment")
    if not isinstance(alignment, dict):
        problems.append(
            f"alignment is {alignment!r}, not a mapping, so the take does not say how "
            f"its stems line up"
        )
    elif take.complete and not stem_problems and not format_problems:
        # The number is the truth and the sentence is for reading. Correcting a
        # `latency_samples` by hand — the fix the carried-offset design relies
        # on — must not leave the instruction above it telling someone to slide
        # a stem by the old amount.
        expected = alignment_note(take.stems, rate)
        if alignment.get("note") != expected:
            problems.append(
                f"the alignment note is out of date with the stems' offsets: it says "
                f"{alignment.get('note')!r}, and the offsets say {expected!r}"
            )
    lengths: dict[str, int] = {}
    for stem in take.stems:
        path = take.folder / stem.filename
        if not path.exists():
            problems.append(f"{stem.filename} is listed but not in the folder")
            continue
        try:
            info = wav_info(path)
        except (ValueError, OSError) as exc:
            # OSError too: a directory where a stem should be, or a file this
            # user cannot read, must be one line in the list, not the end of it.
            problems.append(f"{stem.filename} cannot be read: {exc}")
            continue
        if info.sample_rate != rate:
            problems.append(
                f"{stem.filename} is at {info.sample_rate} Hz, but the take says {rate} Hz"
            )
        if info.subtype != subtype:
            problems.append(
                f"{stem.filename} is {info.subtype}, but the take says {subtype}"
            )
        lengths[stem.filename] = info.frames
    if len(set(lengths.values())) > 1:
        # One capture stream writes every tap in lockstep, so unequal lengths
        # mean one stem lost audio the others kept.
        problems.append(
            "the stems are different lengths ("
            + ", ".join(f"{f} {n} frames" for f, n in lengths.items())
            + "), so at least one is missing audio the others have"
        )
    return problems


# --------------------------------------------------------------------------- #
# Effects
# --------------------------------------------------------------------------- #

def _write_atomic(path: Path, text: str | bytes) -> None:
    """Replace `path` in one step, so a kill or a power cut mid-write leaves the
    old file or the new one and never half of either.

    The rename alone survives a killed process, because the data is already in
    the page cache. It does not survive losing power: ext4 and xfs can commit the
    rename before the data, leaving a zero-byte file, so the data is synced
    before the rename and the directory after it. A rig losing power on stage is
    not a hypothetical worth skipping two syscalls for.
    """
    tmp = path.with_name(f".{path.name}.tmp")
    with tmp.open("wb" if isinstance(text, bytes) else "w") as handle:
        handle.write(text)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp, path)
    directory = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)


def _write_metadata(folder: Path, metadata: dict[str, Any]) -> None:
    import yaml

    _write_atomic(
        folder / TAKE_FILE,
        _HEADER + yaml.dump(metadata, default_flow_style=False, sort_keys=False,
                            allow_unicode=True),
    )


def _archive_existing(takes_dir: Path, name: str, folder: Path, now: datetime) -> Path:
    """Move an earlier take of this name aside, keyed by when it was recorded.

    Keyed by its own `recorded_at` where that can be read, because "the take
    from Tuesday evening" is how a person looks for it; by now otherwise. A
    collision gets a suffix rather than replacing anything.
    """
    stamp = now
    try:
        stamp = _recorded_at(load_take(folder).metadata.get("recorded_at")) or now
    except TakeError:
        pass
    base = takes_dir / ARCHIVE_DIR / name
    base.mkdir(parents=True, exist_ok=True)
    label = stamp.astimezone(timezone.utc).strftime("%Y-%m-%dT%H-%M-%S")
    # Claimed as an empty directory, which the rename then replaces: renaming a
    # directory onto an empty one is allowed.
    target = unused_path(base / label, directory=True)
    folder.rename(target)
    print(f"archived the earlier take {name!r} -> {target}", file=sys.stderr)
    return target


def start_take(
    takes_dir: Path,
    name: str,
    config: dict[str, Any],
    stems: Sequence[Stem],
    *,
    sample_rate: int,
    subtype: str,
    quantum: int | None,
    config_source: str,
    now: datetime | None = None,
    rig_text: str | None = None,
    library: dict[str, Any] | None = None,
    kept: dict[str, Any] | None = None,
) -> dict[str, Path]:
    """Make the take's folder before a sample is recorded. Returns stem -> path.

    `config` is the config **as it was live**, amp included. The caller builds
    it, because only the caller knows: `up --amp-model` runs an amp the file on
    disk does not name, and `--no-amp` runs none where the file names one. See
    `amp.write_amp` for how the amp is written into a config.

    `rig_text` is the v2 rig file the config was compiled from, copied in as
    rig.yaml beside config.json for the same reason the config is: the file in
    config/rigs/ moves on, the take must not. None for a v1 config. `library`
    is `library_state`'s answer, recorded as it is. `kept` marks a take
    Keep that saved (`take_metadata`).

    Refuses, writing nothing, if the plan cannot make an honest take.
    """
    stems = _with_reference(stems)
    problems = check_name(name) + check_stems(stems)
    problems += check_format(sample_rate, subtype, quantum)
    if not isinstance(config, dict) or not isinstance(config.get("tracks"), list):
        problems.append("the config has no tracks, so it is not a Sushi config")
    else:
        problems += check_channels(stems, config, rig_input_roles(rig_text))
        problems += check_groups(stems, recorded_groups(rig_text))
    if rig_text is not None:
        problems += _check_rig_text(rig_text)
    problems += check_library(library)
    # Serialised here, before anything is moved or made. Writing it after the
    # earlier take had been archived and the new folder created meant a config
    # holding something JSON cannot encode left an empty folder behind, which
    # is exactly what "writes nothing" promised not to.
    config_text = ""
    try:
        config_text = json.dumps(config, indent=2) + "\n"
    except (TypeError, ValueError) as exc:
        problems.append(f"the config cannot be written as JSON: {exc}")
    if problems:
        raise TakeError(problems)

    now = now or datetime.now(timezone.utc)
    takes_dir = Path(takes_dir)
    folder = takes_dir / name
    if folder.exists():
        _archive_existing(takes_dir, name, folder, now)
    folder.mkdir(parents=True)

    # A copy, never a reference: a take that points at config/electric-clean.json
    # says nothing once that file has moved on, which is the failure the
    # project's versioning exists to prevent.
    try:
        _write_atomic(folder / CONFIG_FILE, config_text)
        if rig_text is not None:
            _write_atomic(folder / RIG_FILE, rig_text)
        _write_metadata(folder, take_metadata(
            name, stems, sample_rate=sample_rate, subtype=subtype, quantum=quantum,
            recorded_at=now, config_source=config_source, complete=False,
            rig=RIG_FILE if rig_text is not None else None, library=library, kept=kept,
            groups=recorded_groups(rig_text),
        ))
    except OSError:
        # A full disk here would leave a folder that is not a take and does not
        # say why. It was made by this call and holds no audio, so it goes; a
        # take it replaced is already safe in the archive.
        shutil.rmtree(folder, ignore_errors=True)
        raise
    return {stem.filename: folder / stem.filename for stem in stems}


def repair_take(folder: Path) -> tuple[dict[str, int], dict[str, str]]:
    """Make every stem of a take cut off mid-write readable.

    Returns frames per repaired stem, and why each of the others could not be.
    Every stem is tried: stopping at the first that failed left the rest with
    their stale headers, each of which could have been fixed.

    The recorder rewrites each stem's header after every block, so only a kill
    in the instant between a block and its header leaves one stale; this sets
    it from the file's own length.
    """
    take = load_take(folder)
    repaired: dict[str, int] = {}
    failed: dict[str, str] = {}
    for stem in take.stems:
        path = Path(folder) / stem.filename
        if not path.exists():
            failed[stem.filename] = "not in the folder"
            continue
        try:
            repaired[stem.filename] = repair_wav(path)
        except (ValueError, OSError) as exc:
            failed[stem.filename] = str(exc)
    return repaired, failed


def finish_take(
    folder: Path,
    latencies: dict[str, int | None],
    *,
    measured_by: str,
    capture: dict[str, Any] | None = None,
) -> Take:
    """Record each stem's measured offset and mark the take finished: complete,
    unless its capture failed (`capture_failure`), when `complete: false` is
    written beside the failure.

    `latencies` maps a stem's file name to its offset; a stem missing from it
    keeps what it had. Dry stems are the reference and need no entry.
    `measured_by` says how the numbers were arrived at, because an offset whose
    provenance is lost is indistinguishable from one somebody guessed.
    """
    take = load_take(folder)
    meta = take.metadata
    recorded_at = _recorded_at(meta.get("recorded_at"))
    problems = check_name(meta.get("name")) + check_format(
        meta.get("sample_rate"), meta.get("subtype"), meta.get("quantum")
    )
    if recorded_at is None:
        problems.append(f"recorded_at {meta.get('recorded_at')!r} is not a time")
    if problems:
        # As a TakeError, which the callers catch. A KeyError here would be a
        # traceback at the end of a take, the worst moment to have one.
        raise TakeError(problems)
    known = {stem.filename for stem in take.stems}
    unknown = sorted(set(latencies) - known)
    if unknown:
        raise TakeError([f"no stem called {name} in this take" for name in unknown])
    stems = _with_reference([
        Stem(s.channel, s.tap, s.port, latencies.get(s.filename, s.latency_samples))
        for s in take.stems
    ])
    problems = check_stems(stems)
    if problems:
        raise TakeError(problems)
    # Kept when not given: finishing a take again to correct an offset used to
    # rewrite its record of what was lost as nothing at all.
    capture = capture if capture is not None else meta.get("capture")
    _write_metadata(Path(folder), take_metadata(
        meta["name"], stems,
        sample_rate=meta["sample_rate"], subtype=meta["subtype"],
        quantum=meta.get("quantum"), recorded_at=recorded_at,
        config_source=str(meta.get("config_source", "")),
        # Finished, but not complete when the capture failed: see the module
        # docstring, "Two phases".
        complete=capture_failure(capture) is None,
        measured_by=measured_by,
        capture=capture,
        # Kept always: the rig and the library are what was true at the start.
        rig=meta.get("rig"),
        library=meta.get("library"),
        kept=meta.get("kept") if isinstance(meta.get("kept"), dict) else None,
        groups=meta.get("groups") if isinstance(meta.get("groups"), dict) else None,
    ))
    return load_take(folder)


# --------------------------------------------------------------------------- #
# The cover (#228)
# --------------------------------------------------------------------------- #

# A page sends a frame about 512 px square (screensaver.js): these leave it
# room and refuse anything that is not a small picture. 512 by 512, RGBA,
# stored without compression, is just over 1 MiB.
COVER_MAX_BYTES = 2 * 1024 * 1024
COVER_MAX_SIDE = 1024
_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_PNG_IEND = b"\x00\x00\x00\x00IEND\xaeB`\x82"
# Held around "is there a cover yet" and the write, so of two pages' covers
# the first written is the one kept. The agent is the only writer.
_COVER_LOCK = threading.Lock()


def check_cover(data: Any) -> list[str]:
    """Why `data` will not do as a take's cover, or nothing: a PNG (its
    signature, an IHDR first, an IEND last), at most `COVER_MAX_BYTES`, each
    side at most `COVER_MAX_SIDE`. The structure only: the browser that
    shows it decodes it, served as image/png with nosniff. Pure."""
    if not isinstance(data, (bytes, bytearray)) or not data:
        return ["no picture was sent"]
    if len(data) > COVER_MAX_BYTES:
        return [f"the picture is {len(data)} bytes, more than a cover's {COVER_MAX_BYTES}"]
    if not data.startswith(_PNG_SIGNATURE):
        return ["the picture is not a PNG: it does not start with PNG's signature"]
    if len(data) < 8 + 25 + 12 or data[8:16] != b"\x00\x00\x00\x0dIHDR":
        return ["the PNG is cut short or does not start with its header (IHDR)"]
    width, height = struct.unpack(">II", data[16:24])
    if not (0 < width <= COVER_MAX_SIDE and 0 < height <= COVER_MAX_SIDE):
        return [f"the PNG is {width} by {height}: a cover is at most {COVER_MAX_SIDE} a side"]
    if not data.endswith(_PNG_IEND):
        return ["the PNG does not end with its end chunk (IEND), so it was cut short"]
    return []


def write_cover(folder: Path, data: bytes) -> Path:
    """Write `data` as `folder`'s cover.png, once: `TakeError` for a picture
    `check_cover` refuses, `FileExistsError` when the take has a cover
    already (the first written stays), and `TakeError` for a folder that is
    not a take, which is not given one. Atomic, as take.yaml is
    (`_write_atomic`). The caller chooses `folder`; the agent's is the take
    it has just stopped (`Agent.record_cover_route`)."""
    problems = check_cover(data)
    if problems:
        raise TakeError(problems)
    folder = Path(folder)
    if not (folder / TAKE_FILE).is_file():
        raise TakeError([f"{folder} is not a take: it has no {TAKE_FILE}"])
    path = folder / COVER_FILE
    with _COVER_LOCK:
        if os.path.lexists(path):
            raise FileExistsError(f"{folder.name} has a cover already, and the first one stays")
        try:
            _write_atomic(path, bytes(data))
        except OSError:
            path.with_name(f".{COVER_FILE}.tmp").unlink(missing_ok=True)
            raise
    return path


def cover_version(folder: Path) -> str | None:
    """Which cover.png `folder` has, for its address (`?v=`), or None for
    none: its inode and its modification time, so a cover written later
    under the same take name, the earlier take archived, is another address
    and a page shows the new picture, not the one it had (#228)."""
    try:
        st = os.stat(Path(folder) / COVER_FILE)
    except OSError:
        return None
    return f"{st.st_ino:x}-{st.st_mtime_ns:x}" if stat.S_ISREG(st.st_mode) else None


# --------------------------------------------------------------------------- #
# A list of takes, for the web UI (S8)
# --------------------------------------------------------------------------- #

# How many takes a list summarises, newest first. Each costs `check_take`: a
# read of take.yaml, config.json and every stem's header. A guess at what a
# rack shows usefully; the rest are counted, not dropped silently.
TAKES_LISTED = 50


def take_summary(folder: Path) -> dict[str, Any]:
    """One take as a list shows it: its name, when, how long, its stems,
    whether it was finished, any audio lost, whether it has a cover
    (`cover`, #228, and which: `cover_v`, `cover_version`), and `take check`'s verdict
    (`problems`, the same list `sushi-rig take check` prints; empty when the
    take is whole). A folder that is not a take is said as one (`take:
    false`), with why, rather than left out.

    The length is the first readable stem's, from its header, so a take cut
    off mid-write has the length it has on disk. A take still being recorded
    reads as unfinished, which it is: the caller knows which one that is
    (GET /record) and says so instead. Reads files; never raises for what is
    in them."""
    folder = Path(folder)
    shown: dict[str, Any] = {"name": folder.name, "folder": str(folder)}
    try:
        take = load_take(folder)
    except TakeError as exc:
        return {**shown, "take": False, "complete": False, "recorded_at": None, "seconds": None,
                "stems": [], "lost_ms": None, "cover": False, "cover_v": None,
                "problems": list(exc.problems)}
    meta = take.metadata
    rate = meta.get("sample_rate") if type(meta.get("sample_rate")) is int and meta["sample_rate"] > 0 else None
    frames = None
    for stem in take.stems:
        try:
            frames = wav_info(folder / str(stem.filename)).frames
            break
        except (ValueError, OSError):
            continue  # unreadable, which `check_take` says; the next may be readable
    capture = meta.get("capture") if isinstance(meta.get("capture"), dict) else {}
    lost = _count(capture.get("lost_frames"))
    cover = cover_version(folder)
    return {
        **shown, "take": True, "complete": take.complete and take.failed is None,
        "recorded_at": meta.get("recorded_at") if isinstance(meta.get("recorded_at"), str) else None,
        "seconds": round(frames / rate, 3) if frames is not None and rate else None,
        "stems": [stem.filename for stem in take.stems],
        "lost_ms": round(1000.0 * lost / rate, 1) if rate else None,
        "cover": cover is not None, "cover_v": cover,
        "problems": check_take(take),
        # A take Keep that saved (#225) says so; any other has no such key.
        **({"kept": dict(meta["kept"])} if isinstance(meta.get("kept"), dict) else {}),
    }


def _is_take_folder(entry: Path) -> bool:
    return not entry.name.startswith(("_", ".")) and entry.is_dir()


def take_names(takes_dir: Path) -> list[str]:
    """The names of the takes in `takes_dir`, sorted: a listing of one folder
    and nothing read, for a page to say a name will replace a take."""
    try:
        return sorted(entry.name for entry in Path(takes_dir).iterdir() if _is_take_folder(entry))
    except OSError:
        return []


def names_used(takes_dir: Path) -> set[str]:
    """The names in `takes_dir` now: the takes there, and the earlier ones
    kept in `_archive/` (one folder per name), for `default_name` to count
    from. A listing of two folders and nothing read.

    A folder that cannot be listed counts as holding nothing, as in
    `take_names` (a takes folder not made yet is the usual case), and a
    listing that fails part-way keeps what it had read. Either can leave the
    count too low, which is why `next_name` does not rest on it."""
    used: set[str] = set()
    for folder in (Path(takes_dir), Path(takes_dir) / ARCHIVE_DIR):
        try:
            for entry in folder.iterdir():
                used.add(entry.name)
        except OSError:
            continue
    return used


def next_name(takes_dir: Path, rig: str, day: date) -> str:
    """`default_name` for `rig` on `day`, counted from what is in
    `takes_dir` now, and free: no take has it there or in `_archive/`. The
    one function every RECORD without a name asks (the agent's, the
    listener's) and the record bar shows, so the name shown is the name used.

    Free whatever the listing did. `start_take` archives a take whose name it
    is given, which is right for a name the player typed and would be wrong
    for one worked out here: a listing that came back short (`names_used`)
    would count too low, and the take already under that name would be moved
    aside by a RECORD nobody named. So each candidate is looked for by name,
    in both folders, and the number steps on until neither has it: a take
    recorded without a name never archives one that exists."""
    takes_dir = Path(takes_dir)
    taken = names_used(takes_dir)
    while True:
        name = default_name(rig, day, taken)
        if not (os.path.lexists(takes_dir / name) or os.path.lexists(takes_dir / ARCHIVE_DIR / name)):
            return name
        taken.add(name)


def _folder_key(folder: Path) -> tuple:
    """What is in a take's folder, by name, time and size: a summary made
    from one key holds until a file in it is written, added or removed (a
    take finished rewrites take.yaml; a take repaired rewrites its stems)."""
    try:
        return tuple(sorted((e.name, e.stat().st_mtime_ns, e.stat().st_size) for e in os.scandir(folder)))
    except OSError:
        return ("unreadable",)


def list_takes(takes_dir: Path, limit: int = TAKES_LISTED, *,
               cache: dict[str, Any] | None = None) -> dict[str, Any]:
    """The takes in `takes_dir`, newest first, each as `take_summary` gives it:
    `{"takes_dir", "exists", "takes", "more", "archived"}`. `more` counts the
    takes past `limit`, not summarised; `archived` the earlier takes kept in
    `_archive/`, which are not listed. Newest by take.yaml's own time on disk
    (the folder's for one that has none), which `finish_take` rewrites, so a
    take is placed by when it was last finished, without reading every one.

    Folders whose names start with `_` or `.` are not takes: `_archive` is the
    archive (a take's name cannot start with either, `NAME_PATTERN`).

    `cache`, when given, keeps each take's summary by what is in its folder
    (`_folder_key`: a stat per file), so a list asked for again checks only
    the takes that changed; it is the caller's, and is trimmed to the takes
    listed."""
    takes_dir = Path(takes_dir)
    answer: dict[str, Any] = {"takes_dir": str(takes_dir), "exists": takes_dir.is_dir(), "takes": [],
                              "more": 0, "archived": 0}
    if not answer["exists"]:
        return answer
    found = []
    for entry in takes_dir.iterdir():
        if not _is_take_folder(entry):
            continue
        try:
            stamp = (entry / TAKE_FILE).stat().st_mtime_ns
        except OSError:
            try:
                stamp = entry.stat().st_mtime_ns
            except OSError:
                continue
        found.append((stamp, entry.name, entry))
    found.sort(key=lambda item: (item[0], item[1]), reverse=True)
    listed = found[:limit]
    summaries = []
    for _, name, entry in listed:
        if cache is None:
            summaries.append(take_summary(entry))
            continue
        key = _folder_key(entry)
        kept = cache.get(name)
        if kept is None or kept[0] != key:
            kept = (key, take_summary(entry))
            cache[name] = kept
        summaries.append(kept[1])
    if cache is not None:
        for gone in set(cache) - {name for _, name, _ in listed}:
            del cache[gone]
    answer["takes"] = summaries
    answer["more"] = max(0, len(found) - limit)
    archive = takes_dir / ARCHIVE_DIR
    if archive.is_dir():
        answer["archived"] = sum(
            1 for name in archive.iterdir() if name.is_dir() for kept in name.iterdir() if kept.is_dir())
    return answer
