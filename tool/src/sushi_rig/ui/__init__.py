"""The web UI (#31): one screen, the desk (the UI plan of 2 Dec 2026, step 14).

The agent serves the page at `/` and its files under `/ui/` (`/ui/` itself
redirects to `/`), and the page reads and changes the rig through the
agent's own routes, nothing else. The desk is drawn at every width: the
laptop's, and stacked on a phone. The old screens' addresses (`#rack`,
`#stage`, `#new-rig`) still open it (`R.deskAddress`). What each part of the
desk shows and why is docs/reference/web-ui.md's; this says how the UI is
built.

## Plain files, no build step and no framework

HTML, CSS and JavaScript modules, written as they are served. The rig machine
has no Node, and the UI must run from a checkout: a `git pull` and an agent
restart are the whole deployment, with nothing to compile, install or keep in
step. A framework would also be a moving part the size of the rest of the UI
(principle 3), and the page is small enough to do without: one screen, a
poll, a few kinds of control. The fonts the mockups name are bundled
(`static/fonts/`, #139, its README says from where), so the page is drawn in
them and needs no network (the UX doc's rule 6). It installs to a phone's
home screen (`static/manifest.webmanifest` and `static/icons/`), with no
service worker.

## Where the decisions are

Decisions are pure and tested (principle 1), in two places:

- here, `panel_profile`: what a profile says about each control, flattened
  for the browser and checked by pytest without one;
- `static/rig.js`: everything decided from what the agent answers -- a value in real
  units, what each plate, unit and tab of the desk shows, what is unsaved,
  the rig's state, what Play holds (`playHeld`). No DOM in it, so
  `test_ui.py` runs its functions in a bare page and asserts on what they
  return.

`static/app.js` is the DOM and the network: polling, sending, drawing.

## What the page reads and sends

docs/reference/web-ui.md ("How it reads the rig") has the whole of it. In
short: a poll once a second asks GET /health, and with the agent answering
the log (GET /live/log) and GET /undo (held back while this page's own
writes land). While a rig is up and no lifecycle command runs
(`readsLive`), every poll also asks GET /amp and GET /record, and GET
/live, a full read of Sushi, once a second while the agent's push stream
(GET /events) is down or silent and every 5 s while it is heard on
(`pollReadsLive`). The rest (the tuner, the takes, the rigs, the setlists,
the library and the profiles) is asked for as the desk needs it.
Every change goes through the agent's routes, a refusal's `reason` is shown
on the desk, and nothing is reverted without saying why.

/live is not asked while the rig is down (#111): it can only answer 503
then, and a 503 a second was a console error a second, 110 of them in one
session, burying any real failure. A rig that is down is shown as a state,
not as a failure; a /live failure while the rig is up is still shown as the
failure it is.

## The visualiser (#176)

A screensaver on the laptop, `static/screensaver.js`, loaded beside app.js
and apart from it: after a spell with no input on the page, while a rig runs
(app.js says so after each poll, as a "sushi-rig:health" event) and the
window is wide enough, a visualisation fills the window, hearing the guitar
through the browser's own capture: butterchurn's looks, or the page's own
equaliser looks (#196). Only it, the presets, the equaliser looks
(`static/visualiser-eq.js`) and butterchurn (`static/vendor/`, the one file
here not written for the rig) are loaded on its first start, never with the
page. Its decisions are rig.js's; the
reference (docs/reference/web-ui.md) says why each is what it is.

## The amp

The amp runs in Carla, not Sushi, and what the agent knows of it is what it
last sent (amp_live.py), so its values are what was last sent, not read
back, and a value never sent is "not sent", not a default.

## Notices that go by themselves (#189)

A notice that something worked leaves after `NOTICE_MS` (15 s); a refusal
stays until it is dismissed, so an error is never gone unread. The Undos of
deletes are no longer kept across a reload (#129 kept them in
`sushi-rig.binned`, which the page now removes as it loads and never reads):
the file stays in config/rigs/.deleted/, to move back by hand.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..profile import CURVES, limit_of

#: The folder the agent serves: the page's files and nothing else, so this
#: module's own source is not among them.
UI_DIR = Path(__file__).parent / "static"

# Judgements the panel reads (`order` only to sort, here), and the facts the
# browser uses. Not the range: the browser takes min and max from Sushi's
# parameter_info, which is what Sushi normalises over, so a profile's
# restated range would be a second answer it does not honour, and is not sent.
_JUDGEMENTS = ("visibility", "group", "order", "label", "description", "scale", "control", "phone")
_SENT = ("label", "group", "visibility", "scale", "control", "phone", "description")
_FACTS = ("unit", "integer", "toggled", "scale_points")
# A control's (profile.py, "Controls"): what it sets and how it is shown.
_CONTROL_SENT = ("label", "group", "visibility", "control", "phone", "description")
_DRIVE_KEYS = ("parameter", "curve", "at_0", "at_1")


class PanelError(ValueError):
    """A profile the panel cannot lay out at all: `panel_profiles` reports it
    by file and serves the others."""


def _judged(entry: dict[str, Any], key: str) -> Any:
    """A judgement's value: `{value, provenance}` in the file, the value here.
    Provenance is for review, not for the panel."""
    judgement = entry.get(key)
    return judgement.get("value") if isinstance(judgement, dict) else None


def panel_profile(profile: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """A profile as the browser draws it, and the problems met on the way.

    `{"uri", "name", "file", "groups": [{"id", "label"}], "parameters": [...]}`,
    each parameter `{"name", "label", "group", "visibility", "scale",
    "control", "phone", "description", "unit", "integer", "toggled",
    "scale_points", "symbol", "limit"}`, sorted as the panel lays them out: by their group's
    place in `groups` (ungrouped last), then `order`, then the file's order.
    A profile's controls (one knob driving several parameters, profile.py)
    are laid out among them by the same rule, after the parameters where the
    two tie, each as `{"name": <its id>, "label", "group", "visibility",
    "control", "phone", "description", "drives": [{"parameter", "curve",
    "at_0", "at_1"}]}`: `drives` is what tells the browser it is one. A
    control whose drives are not a list of such mappings is left out and
    named in the problems.
    `name` is the one Sushi uses for the parameter (the profile's `name` is the
    port's `lv2:name`, which is how Sushi addresses it: profile.py). No range:
    see `_FACTS`. `limit` is the profile's (#178), `{"min", "max"}` in the
    parameter's own units, or None: where the page caps its knob, as the
    agent refuses past it (`profile.limit_of`, which reads only two numbers,
    min below max).

    The profiles are loaded, not validated (validation needs probe's facts,
    which need lilv), so this takes nothing on trust. A parameter that is not
    a mapping with a name is left out and named in the problems. One with no
    `visibility` is shown as primary: hiding a control on a guess is the worse
    mistake, since a hidden control cannot be found to be wrong. A group a
    parameter names that `groups` does not define goes after the defined ones,
    under its id. A group that is not a name at all is `PanelError`: the
    layout cannot be decided, and the whole profile is reported, not guessed.
    Pure.
    """
    problems: list[str] = []
    plugin = profile.get("plugin") if isinstance(profile.get("plugin"), dict) else {}
    where = profile.get("_file") or plugin.get("uri") or "a profile"
    for key in ("groups", "parameters", "controls"):
        if profile.get(key) is not None and not isinstance(profile.get(key), list):
            raise PanelError(f"{where}: {key} is not a list: {profile.get(key)!r}")
    for position, entry in enumerate(profile.get("controls") or []):
        if not isinstance(entry, dict):
            raise PanelError(f"{where}: control {position + 1} is not a mapping: {entry!r}")
    groups = []
    for group in profile.get("groups") or []:
        if isinstance(group, dict) and isinstance(group.get("id"), str):
            groups.append({"id": group["id"], "label": group.get("label") or group["id"]})
        else:
            problems.append(f"{where}: a group with no id is left out: {group!r}")
    rank = {group["id"]: i for i, group in enumerate(groups)}

    placed = []
    for position, entry in enumerate(profile.get("parameters") or []):
        if not isinstance(entry, dict) or not isinstance(entry.get("name"), str) or not entry["name"]:
            problems.append(f"{where}: parameter {position + 1} has no name and is left out")
            continue
        facts = entry.get("facts") if isinstance(entry.get("facts"), dict) else {}
        judged = {key: _judged(entry, key) for key in _JUDGEMENTS}
        group = judged["group"]
        if group is not None and not isinstance(group, str):
            raise PanelError(f"{where}: {entry['name']}'s group is not a name: {group!r}")
        if group is not None and group not in rank:
            problems.append(f"{where}: {entry['name']} names group {group!r}, which groups does not define")
            groups.append({"id": group, "label": group})
            rank[group] = len(groups) - 1
        flat: dict[str, Any] = {"name": entry["name"], **{key: judged[key] for key in _SENT}}
        flat["label"] = flat["label"] or entry["name"]
        # The port's symbol, a fact: what a card's All reads, with the name, to
        # leave out the plugin's own bypass or on switch (rig.js `ownSwitch`).
        flat["symbol"] = entry["symbol"] if isinstance(entry.get("symbol"), str) else None
        flat["visibility"] = flat["visibility"] or "primary"
        held = limit_of(entry)
        flat["limit"] = {"min": held[0], "max": held[1]} if held else None
        for key in _FACTS:
            flat[key] = facts.get(key)
        order = judged["order"]
        order = order if isinstance(order, (int, float)) and not isinstance(order, bool) else float("inf")
        placed.append((group, order, position, flat))
    for position, entry in enumerate(profile.get("controls") or []):
        flat = _panel_control(entry, where, position, problems)
        if flat is None:
            continue
        group = flat["group"]
        if group is not None and not isinstance(group, str):
            raise PanelError(f"{where}: control {flat['name']}'s group is not a name: {group!r}")
        if group is not None and group not in rank:
            problems.append(f"{where}: control {flat['name']} names group {group!r}, which groups does not define")
            groups.append({"id": group, "label": group})
            rank[group] = len(groups) - 1
        order = _judged(entry, "order")
        order = order if isinstance(order, (int, float)) and not isinstance(order, bool) else float("inf")
        placed.append((group, order, len(profile.get("parameters") or []) + position, flat))
    # Ranked once every group is known: an undefined one met later extends
    # `groups`, and the ungrouped go after all of them.
    placed.sort(key=lambda p: (rank[p[0]] if p[0] is not None else len(groups), p[1], p[2]))
    return {
        "uri": plugin.get("uri"),
        "name": plugin.get("name"),
        "file": profile.get("_file"),
        "groups": groups,
        "parameters": [flat for *_, flat in placed],
    }, problems


def _panel_control(entry: Any, where: str, position: int, problems: list[str]) -> dict[str, Any] | None:
    """One of a profile's controls as the browser draws it, or None (and a
    problem said) when it cannot be: no id, or drives that are not a
    non-empty list of {parameter, curve, at_0, at_1} with numbers at the
    ends and a curve `profile.CURVES` names. Loaded unvalidated, as the
    parameters are."""
    if not isinstance(entry, dict) or not isinstance(entry.get("id"), str) or not entry["id"]:
        problems.append(f"{where}: control {position + 1} has no id and is left out")
        return None
    drives = _judged(entry, "drives")
    ok = isinstance(drives, list) and drives and all(
        isinstance(d, dict) and isinstance(d.get("parameter"), str) and d.get("curve") in CURVES
        and all(isinstance(d.get(k), (int, float)) and not isinstance(d.get(k), bool) for k in ("at_0", "at_1"))
        for d in drives)
    if not ok:
        problems.append(f"{where}: control {entry['id']} has no drives the panel can follow and is left out")
        return None
    flat: dict[str, Any] = {"name": entry["id"], **{key: _judged(entry, key) for key in _CONTROL_SENT}}
    flat["label"] = flat["label"] or entry["id"]
    flat["visibility"] = flat["visibility"] or "primary"
    flat["drives"] = [{key: d[key] for key in _DRIVE_KEYS} for d in drives]
    return flat


def panel_profiles(profiles: dict[str, dict[str, Any]], problems: list[str]) -> dict[str, Any]:
    """`/profiles`'s answer from `library.load_profiles`'s: every profile by
    URI, flattened, and every problem, the loader's first. A profile that
    cannot be laid out is a problem naming its file, and the rest are served:
    one bad file must not take every card's profile with it. Pure."""
    out: dict[str, Any] = {}
    problems = list(problems)
    for uri, profile in profiles.items():
        try:
            flat, found = panel_profile(profile)
        except PanelError as exc:
            problems.append(f"{exc}; this profile is not used")
            continue
        out[uri] = flat
        problems += found
    return {"profiles": out, "problems": problems}
