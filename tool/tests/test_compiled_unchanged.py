"""Existing rigs compile as they did (#416's review, L2).

Every frozen rig, the synth fixture's included, is compiled on every frozen
machine file exactly as `up --rig` compiles it: the Sushi config, and the
offline patchbay `patchbay_for` wires it with. Each pair's sha256 is held in
fixtures/compiled-sha256.json, the config's and the patchbay's apart, or the
refusal's where a rig does not fit a machine. So a change to the compiler,
the patchbay or the machine format that moves any of them shows in review as
a diff of that file, pair by pair, and is made on purpose or not at all.

A feature that is opt-in (recording groups, #400; amps per channel, #128;
the set-up screens, #408) leaves every hash as it is. One that is meant to
change an existing rig changes the file in the same commit, and says why.

**To regenerate** after a deliberate change, from tool/:

    PYTHONPATH=src:tests python3 tests/test_compiled_unchanged.py --write

then read `git diff tests/fixtures/compiled-sha256.json`: every pair that
moved is one line, and each should be one the change means to move.

The frozen set (rig_fixtures.py) is what is compiled, never config/rigs/ or
machines/, so the gating run reads none of the owner's set-up. A refusal
names the machine file's path, which is the temporary checkout's here: it is
hashed with the checkout's root written as `<root>`, so the hash does not
move with the folder the test runs in.
"""

from __future__ import annotations

import hashlib
import json
import sys
import tempfile
from pathlib import Path

import pytest
import yaml
from rig_fixtures import (FIXTURES, FROZEN, FROZEN_EXAMPLE, FROZEN_LAPTOP, FROZEN_LOOPBACK, FROZEN_MACHINE,
                          FROZEN_SYNTH, FROZEN_SYNTH_MACHINE, frozen_checkout)

CHECKSUMS = FIXTURES / "compiled-sha256.json"

# The frozen machine files, by what each is (not by the machine's own name).
MACHINES = {
    "rig-machine": FROZEN_MACHINE,
    "laptop": FROZEN_LAPTOP,
    "example": FROZEN_EXAMPLE,
    "loopback-test": FROZEN_LOOPBACK,
    "synth-machine": FROZEN_SYNTH_MACHINE,
}


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def compiled_hashes(root: Path) -> dict[str, dict[str, str]]:
    """`{"<rig> @ <machine>": {"config": sha, "patchbay": sha} or {"refused":
    sha}}` for every frozen rig on every frozen machine, `root` a frozen
    checkout (`frozen_checkout`). A refusal is the compiler's or the
    patchbay's: a machine without a role the rig plays from."""
    from sushi_rig.patchbay import PatchbayError, patchbay_for
    from sushi_rig.rig import RigError, _compile_loaded, _compile_named_rig
    from sushi_rig.rigfile import RigFileError, parse_rig

    rigs = [(path.stem, path, False) for path in sorted(FROZEN.glob("*.yaml"))]
    rigs += [(f"synth/{path.stem}", path, True) for path in sorted(FROZEN_SYNTH.glob("*.yaml"))
             if (yaml.safe_load(path.read_text()) or {}).get("kind") == "rig"]
    out: dict[str, dict[str, str]] = {}
    for label, path, loose in rigs:
        for machine_label, machine_file in MACHINES.items():
            key = f"{label} @ {machine_label}"
            try:
                if loose:
                    # Not in config/rigs/: parsed and compiled as a draft is,
                    # the same half of `up --rig` after the file is read.
                    _, machine, spec, config = _compile_loaded(
                        parse_rig(yaml.safe_load(path.read_text())), path.name, root, machine_file)
                else:
                    _, _, machine, spec, config = _compile_named_rig(path.stem, root, machine_file)
                xml, _ = patchbay_for(spec, machine, None, rig_name=path.name)
                out[key] = {"config": _sha(json.dumps(config, sort_keys=True)), "patchbay": _sha(xml)}
            except (RigError, RigFileError, PatchbayError) as exc:
                said = str(exc).replace(str(root), "<root>").replace(str(machine_file), f"<{machine_label}>")
                out[key] = {"refused": _sha(said)}
    return out


def current() -> dict[str, dict[str, str]]:
    with tempfile.TemporaryDirectory() as folder:
        return compiled_hashes(frozen_checkout(Path(folder) / "checkout"))


@pytest.fixture(scope="module")
def hashes():
    return current()


def test_every_frozen_rig_on_every_frozen_machine_compiles_and_wires_as_it_did(hashes):
    held = json.loads(CHECKSUMS.read_text())
    assert sorted(hashes) == sorted(held), (
        "the pairs are not the ones held: a frozen rig or machine was added or removed, so regenerate "
        "(this module's docstring) in the same commit")
    moved = sorted(key for key in held if hashes[key] != held[key])
    assert not moved, (
        f"{len(moved)} of {len(held)} pairs compile or wire differently: {moved}. If the change means to "
        "move them, regenerate (this module's docstring) and say why in the commit; if not, it is a regression")


def test_the_pairs_are_every_rig_on_every_machine_and_most_of_them_compile(hashes):
    rigs = len(list(FROZEN.glob("*.yaml"))) + 1  # the synth fixture's one rig
    assert len(hashes) == rigs * len(MACHINES)
    compiled = [key for key, value in hashes.items() if "config" in value]
    assert len(compiled) > len(hashes) // 2, "a guard over refusals alone would hold nothing of the config"


def test_the_hashes_do_not_move_with_the_folder_the_checkout_is_in(hashes):
    with tempfile.TemporaryDirectory() as folder:
        elsewhere = compiled_hashes(frozen_checkout(Path(folder) / "somewhere" / "else"))
    assert elsewhere == hashes


if __name__ == "__main__":
    if sys.argv[1:] != ["--write"]:
        sys.exit("usage, from tool/: PYTHONPATH=src:tests python3 tests/test_compiled_unchanged.py --write")
    CHECKSUMS.write_text(json.dumps(current(), sort_keys=True, indent=1) + "\n")
    print(f"wrote {CHECKSUMS}")
