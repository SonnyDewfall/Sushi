"""The state file: what is running, so `down`, `status` and `restart` can find it.

Kept apart from the supervisor because reading it is most of what the other
commands do, and none of that needs to know how a rig is started.
"""

from __future__ import annotations

import json
from typing import Any, Callable

from .paths import state_path


def _read_umask() -> int:
    import os

    mask = os.umask(0)
    os.umask(mask)
    return mask


# Read once, as the module loads: setting it to read it is not safe while
# other threads create files (`write_atomically`).
_UMASK = _read_umask()


# Children the rig used to start and no longer does: the tuner, fmit, removed
# in #262 (a tuner in the rig is to replace it, #58). A state file an older `up`
# wrote can still list one, and a saved patchbay can still wire one. Either
# is ignored quietly, never reported as broken, missing or failed: the rig
# does not start it, so its absence is not news, and its presence is a
# leftover the group's stop takes with it (`rig.down` signals the recorded
# process group, which such a child was started into). The one copy:
# `rig.describe_rig` leaves these out of a run's children, and
# `patchbay.without_retired` out of a patchbay's links.
RETIRED_CHILDREN = frozenset({"fmit"})


def read_state() -> dict[str, Any] | None:
    """The recorded rig, or None for no file, an unreadable one or a corrupt one.

    Valid JSON that is not an object (a hand-edited `[]`, say) counts as corrupt:
    every caller indexes into the result, and a list would raise from deep
    inside `down` instead of reading as "nothing recorded".
    """
    try:
        state = json.loads(state_path().read_text())
    except (OSError, ValueError):
        return None
    return state if isinstance(state, dict) else None


def write_state(state: dict[str, Any]) -> None:
    path = state_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    write_atomically(path, json.dumps(state, indent=2) + "\n")


def write_atomically(path: Any, text: str) -> None:
    """`text` into `path` whole or not at all: written to a scratch file of
    its own beside it, flushed to the disk, and renamed over it, so a reader
    (the agent's MIDI listener, `status`) never sees half a file, a write
    that dies part way leaves the old one, and two writers at once (the
    supervisor's threads and an assignment's, #192) each replace it whole
    rather than sharing one scratch name. The file keeps its permissions."""
    import os
    import stat
    import tempfile
    from pathlib import Path

    path = Path(path)
    try:
        mode = stat.S_IMODE(path.stat().st_mode)
    except FileNotFoundError:
        mode = None
    handle, scratch = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(handle, "w") as out:
            out.write(text)
            out.flush()
            os.fsync(out.fileno())
        os.chmod(scratch, mode if mode is not None else 0o666 & ~_UMASK)
        os.replace(scratch, path)
    except BaseException:
        Path(scratch).unlink(missing_ok=True)
        raise
    try:
        folder = os.open(path.parent, os.O_RDONLY)
    except OSError:
        return  # a directory that cannot be opened to sync: the rename stands
    try:
        os.fsync(folder)
    except OSError:
        pass
    finally:
        os.close(folder)



# The setlist a rig was playing when it stopped (the owner's evening of 8 Dec
# 2026): `setlist.kept_record`'s `{rig, name, song, song_rig, at}`, beside
# the state file in the runtime dir, which `down` clears and this outlives.
# So a later `up` of that rig with no setlist asked for plays on in it
# (`agent.lifecycle`), whichever page or client sent it, and after the agent
# restarts. Not after `setlist.KEPT_FOR_S`: the runtime dir is cleared at
# logout or a reboot, but not while a session lingers, nor in the ~/.cache
# stand-in (`paths.runtime_dir`), so the age is what keeps a setlist from
# being resumed into the next day's first start.
KEPT_SETLIST = "setlist-kept.json"


def kept_setlist_path():
    from .paths import runtime_dir

    return runtime_dir() / KEPT_SETLIST


def read_kept_setlist() -> dict[str, Any] | None:
    """The kept record as written, or None for none, or one that will not
    read (`setlist.kept` says whether it is one)."""
    try:
        kept = json.loads(kept_setlist_path().read_text())
    except (OSError, ValueError):
        return None
    return kept if isinstance(kept, dict) else None


def write_kept_setlist(kept: dict[str, Any] | None) -> None:
    """Keep `kept`, or drop the record with None."""
    path = kept_setlist_path()
    if kept is None:
        try:
            path.unlink()
        except FileNotFoundError:
            pass
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    write_atomically(path, json.dumps(kept, indent=2) + "\n")


def clear_state() -> None:
    try:
        state_path().unlink()
    except FileNotFoundError:
        pass


def is_real_id(value: Any) -> bool:
    """Whether a recorded pid or pgid could possibly name a rig process.

    The state file is trusted as *identity* -- `down` signals whatever group it
    names -- so a value that merely parses is not enough. 0 is "my own group"
    to `killpg`, a negative number is a different call entirely, and 1 is init.
    `bool` is an `int` in Python, so `true` in a hand-edited file is refused
    explicitly rather than read as pid 1.
    """
    return isinstance(value, int) and not isinstance(value, bool) and value > 1


def liveness(
    state: dict[str, Any] | None,
    pid_alive: Callable[[int], bool],
    pgid_alive: Callable[[int], bool],
) -> str:
    """What the state file amounts to, as one of five words.

    - `absent`: no state file, nothing recorded.
    - `invalid`: it does not describe a rig this code could have started, so
      nothing in it may be trusted. That includes ids that are not real ones
      and a `pgid` that is not the `supervisor_pid`: `_supervise` calls `setsid`
      and so always leads a group of its own number, and the agent's group
      holder is started as the leader of a new group (`supervisor.py`), which
      makes the two equal by construction either way. A file where they differ
      was edited or is damaged.
    - `gone`: the group has no members left; a leftover file.
    - `orphaned`: the supervisor is dead but its group still has members. These
      are this rig's leftovers after a crash -- a group number cannot be handed
      to anything else while any member lives, so there is no reuse to fear --
      and recovering from exactly this is what `down` and `restart` are for.
    - `running`: the supervisor and its group are both alive.

    Pure, taking the probes as arguments, so the decision that guards `killpg`
    is a test rather than a claim.
    """
    if not state:
        return "absent"
    pid, pgid = state.get("supervisor_pid"), state.get("pgid")
    if not (is_real_id(pid) and is_real_id(pgid)) or pid != pgid:
        return "invalid"
    if not pgid_alive(pgid):
        return "gone"
    return "running" if pid_alive(pid) else "orphaned"
