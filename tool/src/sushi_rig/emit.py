"""rig.yaml (+ captured state) -> Sushi JSON config.

Refuses to emit on any spec problem (brief §6, emit.py). When `state` is
supplied, builds `initial_state` — never the `events` list, which the brief
(§2.4) says Sushi's own examples have moved away from since 1.3.0.

A processor present in captured state but absent from the spec means the capture
is of a different rig; `emit` refuses (`EmitError`) rather than skipping it, since
through the save listener a skip was a config written with the wrong chain and
no settings under the player's chosen name.

Captured state also carries chain order (`state["tracks"]`), and when present it
**overrides the order the yaml declares** — the same relationship the yaml and a
capture already have over parameter values: the yaml declares the starting
structure, a capture refines it. Pedal order is a tonal decision, so a session
reordered live and then saved has to keep that order or the save silently loses
it. The cost, accepted deliberately, is that the yaml's order and an emitted
config's order can drift apart exactly as their values already do.

`parameters` and `properties` inside each `initial_state` entry are **dicts**
of `{name: value}`, not a list of `{"name", "value"}` objects — confirmed
against Sushi's own shipped example configs (`usr/share/config_files/` inside
the AppImage), which is the authoritative source over the brief §2.4, whose
list-of-objects example does not match what Sushi 1.3.0 actually accepts. A
config built the list way fails to load with "Failed to load the initial
processor states." (exit 7), even when every parameter name and value is
otherwise correct — proven empirically before this was fixed.
"""

from __future__ import annotations

import sys
from typing import Any

from .spec import RigSpec

# The decimals a parameter's value is written to in the config (`emit`): a
# value nearer 0 than half the last of them is written as 0.
PARAMETER_DECIMALS = 6


class EmitError(ValueError):
    """A config that must not be written: a spec with problems, or captured
    state that belongs to a different rig.

    An exception rather than `sys.exit`, because `emit` runs inside the OSC
    listener as well as the CLI, and a `SystemExit` there ended the listener
    (found by the audit: the handlers caught Exception, which SystemExit is
    not). Carries every problem, so one fix cycle covers them all.
    """

    def __init__(self, problems: list[str]):
        self.problems = problems
        super().__init__("\n".join(problems))


def emit(rig: RigSpec, state: dict[str, Any] | None = None) -> dict[str, Any]:
    problems = rig.validate()
    if problems:
        raise EmitError(["rig spec invalid:"] + problems)
    strange = _unknown_names(rig, state) if state else []
    if strange:
        # Refused, not skipped. A capture naming processors the spec does not
        # have is a capture of a different rig, and writing the spec's chain
        # with none of the captured settings under the player's chosen name
        # is the silent wrong save the audit found: `up guitar_vocal`, SAVE,
        # and electric_board's nine pedals were written with no settings.
        raise EmitError([
            f"the captured state names {', '.join(repr(n) for n in strange)}, which "
            f"{'is' if len(strange) == 1 else 'are'} not in the rig spec. The capture "
            "is of a different rig from the one being saved; check which rig.yaml "
            "the save listener was started with"
        ])

    config: dict[str, Any] = {}
    if rig.meta:
        config["_meta"] = dict(rig.meta)
    config["host_config"] = dict(rig.host)
    config["tracks"] = [
        _ordered_track(track, (state or {}).get("tracks", {})) for track in rig.tracks
    ]
    if rig.midi:
        config["midi"] = rig.midi
    if rig.osc:
        config["osc"] = rig.osc
    if rig.cv_control:
        config["cv_control"] = rig.cv_control

    if state:
        initial_state = _build_initial_state(rig, state)
        if initial_state:
            config["initial_state"] = initial_state

    return config


def _unknown_names(rig: RigSpec, state: dict[str, Any]) -> list[str]:
    """Every processor the captured state names that the spec does not."""
    known = set(rig.plugin_names()) | {t.name for t in rig.tracks}
    named = set(state.get("processors") or {})
    for order in (state.get("tracks") or {}).values():
        named |= set(order or [])
    return sorted(named - known)


def _ordered_track(track, captured_order: dict[str, Any]) -> dict[str, Any]:
    """`track.to_sushi()`, with its plugins reordered to match captured state.

    Returns the track untouched when the capture says nothing about it — a
    state file predating order capture is not an instruction to reorder.

    Never mutates the `TrackSpec`. `emit` is called more than once in some
    flows, and a function that quietly reorders its own input would make the
    second call disagree with the first.
    """
    wanted = captured_order.get(track.name)
    if not wanted:
        return track.to_sushi()

    by_name = {p.name: p for p in track.plugins}
    ordered = []
    for name in wanted:
        plugin = by_name.pop(name, None)
        if plugin is None:
            # See `emit`: refused there, and here for a direct caller.
            raise EmitError([
                f"captured order for track {track.name!r} lists {name!r}, which is not "
                "in the rig spec"
            ])
        ordered.append(plugin)

    # Anything the capture didn't mention is kept rather than dropped: a stale
    # capture must not silently remove a plugin the spec asks for.
    for name, plugin in by_name.items():
        print(
            f"warning: {name!r} is in the rig spec but absent from the captured "
            f"order for track {track.name!r} — appending it to the end",
            file=sys.stderr,
        )
        ordered.append(plugin)

    entry = track.to_sushi()
    entry["plugins"] = [p.to_sushi() for p in ordered]
    return entry


def _build_initial_state(rig: RigSpec, state: dict[str, Any]) -> list[dict[str, Any]]:
    known = set(rig.plugin_names()) | {t.name for t in rig.tracks}
    track_names = {t.name for t in rig.tracks}
    initial_state = []
    for processor, values in state.get("processors", {}).items():
        if processor not in known:
            # Unreachable through `emit`, which refuses first; kept so a direct
            # caller cannot write a config that quietly dropped a processor.
            raise EmitError([f"captured state for {processor!r}, which is not in the rig spec"])

        entry: dict[str, Any] = {"processor": processor}
        # A track's `bypassed` is never written, even if the captured state has
        # one. Sushi cascades a track's bypass to every processor on it, so a
        # single `"bypassed": false` on the track silently undoes every
        # per-plugin bypass flag in the same file.
        #
        # `capture` no longer records it, but state files captured before that
        # still carry one — and re-emitting such a file is exactly how someone
        # would try to fix a config that loads with the wrong pedals on. Dropped
        # here too, so an old capture repairs itself rather than reproducing the
        # bug.
        if values.get("bypassed") is not None and processor not in track_names:
            entry["bypassed"] = values["bypassed"]
        # Dropped when the same entry carries parameters, for the reason in
        # live.py's capture: Sushi applies a program over them and the captured
        # values are lost. Guarded here too so a state file captured before that
        # fix repairs itself on the next emit rather than reproducing the bug.
        if values.get("program") is not None and not values.get("parameters"):
            entry["program"] = values["program"]
        if values.get("parameters"):
            # Rounded to ~6dp: full float repr makes the diff unreadable and
            # the precision is meaningless against a normalised 0.0-1.0 range.
            entry["parameters"] = {
                name: round(float(val), PARAMETER_DECIMALS) for name, val in values["parameters"].items()
            }
        if values.get("properties"):
            entry["properties"] = dict(values["properties"])
        initial_state.append(entry)

    return initial_state
