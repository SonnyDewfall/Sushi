"""Every use this tool makes of elkpy's insides, in one place (#214).

elkpy offers no public way to do the three things below, so each reads or
writes something elkpy keeps for itself. Nothing else in the tool may: a
caller goes through these functions, and `tests/test_elkpy_seam.py` checks
each one against the installed elkpy, so an elkpy that changes any of them
fails there by name rather than quietly on the rig.

- **Closing a connection** (`notification_loop`, `disarm`). elkpy 1.3.0's
  `SushiController.close()` only asks its notification loop to stop: it never
  waits for the loop's thread or closes the loop, and its sub-controllers
  point back at it, a cycle only the cyclic collector breaks. The agent,
  connecting once a second, ran out of file descriptors on the rig
  (2026-11-02; `live.close_controller`). This reads the
  `NotificationController`'s `notification_thread`, `loop` and `_async`, and
  writes `tasks`, `_async` and `_parent`, and each sub-controller's `_parent`.
- **Its prints** (`PRINTING`, `set_print`). elkpy prints to stdout from its
  own modules, with no option to stop it, three lines on every connection
  (#111; `live.quiet_elkpy`). This gives those modules a `print` of their
  own: which modules print is elkpy's business, and named here.
- **Its pending commands** (`keep_responses`). `SushiController` keeps the
  commands Sushi has yet to confirm in `command_responses`, a plain dict that
  its notification thread matches notices against. It has no underscore, but
  how elkpy uses it is not offered: `live.Confirmations` stands in for it and
  relies on elkpy using it by `[id] = ...`, `.get(id)` and `.pop(id)` alone
  (#241).

`CHECKED` is the elkpy each of these was read against. At run time each
function asks for what it needs with `getattr` and does less, never raises,
when it is not there (`missing` names what is not): a connection that is not
fully tidied is better than one that fails. Less is not silent: `fit` names
an elkpy not in `CHECKED` and what of it is missing, and `live` says it once
a process, on the first connection, on stderr and in /health
(`agent.elkpy`), since a close that cannot be finished leaves descriptors
behind, once a connection.

What is not here, and is not elkpy's insides, but leans on elkpy all the
same: `live.PEDAL_IDS`, an attribute of the tool's own that
`live.set_live_parameters` keeps on elkpy's controller object (it relies
only on the object taking one), and `live.ELKPY_CHATTER` and
`live.ELKPY_ONCE`, the lines elkpy 1.3.0 prints, matched by their text.
"""

from __future__ import annotations

import importlib
from typing import Any, Callable

# The elkpy versions the functions below were read against, from the
# installed source. `test_elkpy_seam.py` fails on any other.
CHECKED = ("1.3.0",)

# The elkpy modules that call print(), each of which `quiet_elkpy` gives a
# print of its own. Read from 1.3.0; the test checks it is every such module.
PRINTING = ("grpc_gen", "sushicontroller", "notificationcontroller", "sushierrors", "sushi_info_types")

# What `notification_loop` and `disarm` read on elkpy's NotificationController.
NOTIFICATION_ATTRIBUTES = ("notification_thread", "loop", "_async", "tasks", "_parent")


def fit(controller: Any) -> list[str]:
    """What keeps this module from doing all it does with `controller`'s
    elkpy, said in words: an installed elkpy not in `CHECKED`, and each
    thing `missing` names. Empty for an elkpy it fits."""
    from importlib import metadata

    try:
        version = metadata.version("elkpy")
    except metadata.PackageNotFoundError:
        version = None
    said = []
    if version not in CHECKED:
        said.append(f"elkpy {version or '(version unknown)'} is installed, and the tool was read against "
                    f"{', '.join(CHECKED)} only")
    said += [f"elkpy's controller has no {name}" for name in missing(controller)]
    return said


def missing(controller: Any) -> list[str]:
    """What this module reads that `controller` does not have, by name: empty
    for an elkpy it fits."""
    notifications = getattr(controller, "notifications", None)
    gaps = [] if hasattr(controller, "command_responses") else ["command_responses"]
    if notifications is None:
        return gaps + ["notifications"]
    return gaps + [f"notifications.{name}" for name in NOTIFICATION_ATTRIBUTES if not hasattr(notifications, name)]


def notification_loop(controller: Any) -> tuple[Any, Any] | None:
    """elkpy's notification thread and the event loop it runs, when elkpy
    made them (a caller with no running loop of its own), else None."""
    notifications = getattr(controller, "notifications", None)
    thread = getattr(notifications, "notification_thread", None)
    loop = getattr(notifications, "loop", None)
    if notifications is None or getattr(notifications, "_async", True) or thread is None or loop is None:
        return None
    return thread, loop


def disarm(controller: Any) -> None:
    """Once the notification loop is closed: leave elkpy's own `__del__`,
    which calls `close()` again and would find the loop closed and raise,
    nothing to do, and break the cycles between the controller and its
    sub-controllers so the controller goes when it is let go of."""
    notifications = getattr(controller, "notifications", None)
    if notifications is None:
        return
    notifications.tasks, notifications._async, notifications._parent = [], True, None
    for sub in list(vars(controller).values()):
        if sub is not notifications and hasattr(sub, "_parent") and hasattr(sub, "__dict__"):
            sub.__dict__.clear()


def set_print(name: str, fn: Callable[..., None]) -> None:
    """Give elkpy's module `elkpy.<name>` `fn` as its `print`. Raises what
    the import raises, for a module elkpy does not have."""
    module = importlib.import_module(f"elkpy.{name}")
    module.print = fn  # type: ignore[attr-defined]


def keep_responses(controller: Any, responses: dict) -> None:
    """Stand `responses` in for the controller's `command_responses`, before
    any command is sent on it."""
    controller.command_responses = responses
