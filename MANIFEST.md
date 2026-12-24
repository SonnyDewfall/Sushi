# Work manifest

What is being worked on, why, and what's been learned along the way. The live
backlog of what's left to do now lives in
[GitHub Issues](https://github.com/SonnyDewfall/Sushi/issues) — this file is
the narrative record: decisions, defects found and fixed, and facts settled
empirically about Sushi and its ecosystem. Work items below that still have
open issues link to them rather than duplicating the task description.

> Not to be confused with `plugin-manifest.txt`, which is the list of available
> LV2 plugin URIs.

**Status:** 🟢 done · 🟡 in progress · ⚪ not started · 🔵 ongoing

---

## 1. 🟢 Shared understanding — README and manifest

Establish what the project is, how it is shaped, and what is in flight, so the
next session (human or model) can pick it up cold.

- [x] Read the implementation brief and prototype; audit the live environment
- [x] `README.md` — goal, architecture, workflow, layout, environment
- [x] `MANIFEST.md` — this file
- [x] Smoke-tested every tracked config against the real Sushi 1.3.0 — surfaced
      the defects recorded below
- [x] Restructured into a two-zone monorepo: rig at root, tool under `tool/`.
      Split `config/` (patchbay → `Patchbay/`, inventory → `plugin-manifest.txt`,
      leaving only Sushi JSON), and moved the prototype + examples under `tool/`.
      Full package layout (`tool/src/sushi_rig/`, `pyproject.toml`, `tool/tests/`)
      lands with item 2.

**Done when** someone unfamiliar can clone, read the README, and run the rig.

---

## 2. 🟢 Modelling → config workflow

The core of the project: a stable loop from *tweaking sound by ear* to *a
committed Sushi config*.

Build order (deliberately reordered from the brief's dependency-safe §10 order
to reach a working tweak-by-ear loop as fast as possible — see the plan at
`Project_files` history / chat for the tradeoff discussion):

| Phase | Module | Depends on | Offline-testable |
|---|---|---|---|
| A | environment + package scaffold | — | — |
| B1 | `dump.py` — fix the 1.3.0 trailing-text parse break | — | ✅ |
| B2 | `panel.py` — OSC faders, using `osc_path` verbatim | — | ✅ |
| C1 | `live.py capture` | elkpy | ❌ |
| C2 | `spec.py` — rig.yaml model + validation | PyYAML | ✅ |
| C3 | `emit.py` — spec + state → Sushi JSON | PyYAML | ✅ |
| D | prove the loop on the real rig; fix the defect — 🟢 `acoustic_chorus` ([#1](https://github.com/SonnyDewfall/Sushi/issues/1) for `acoustic_reverb`) | elkpy | ❌ |
| E1 | `verify.py` — [#2](https://github.com/SonnyDewfall/Sushi/issues/2) | — | ✅ |
| E2 | `probe.py` — LV2 metadata catalogue — [#3](https://github.com/SonnyDewfall/Sushi/issues/3) | lilv | ❌ |
| E3 | config test suite — [#4](https://github.com/SonnyDewfall/Sushi/issues/4) | — | mixed |

A working single-file prototype of all these existed at
`tool/prototype_reference.py`, as reference for data shapes and emit logic rather
than the target structure; it was split into `tool/src/sushi_rig/` with
`pyproject.toml` and `tool/tests/`. *(Deleted 2026-10-31: the package superseded
it and nothing imported it.)*

- [x] Environment ready: `python3-pip`, `python3-venv`, `python3-lilv`,
      `lv2-dev`, `lilv-utils`, and `liblilv-dev` installed system-wide (the
      unversioned `liblilv-0.so` symlink lilv's ctypes binding needs ships in
      `liblilv-dev`, not `lv2-dev` — tripped this up initially). `tool/.venv`
      created with `--system-site-packages` so it sees `python3-lilv`; `pyyaml`
      and `elkpy` installed into it and both import cleanly on Python 3.14 —
      the brief's predicted 3.14 risk didn't materialise.
- [x] All open questions from the brief (§7) settled empirically against a live
      Sushi 1.3.0 — see *Open questions* below. Two more elkpy-vs-brief
      mismatches found along the way, on top of the ones already known:
      `create_processor_on_track`'s real argument names, and the correct
      synchronous wait pattern for graph-editing calls. Nothing left blocking
      `live.py`, `probe.py`, or `panel.py`.
- [x] Package scaffold: `tool/pyproject.toml` (src layout, `pytest` dev group,
      `sushi-rig` console script), `tool/src/sushi_rig/`, `tool/tests/`.
      Renamed `tool/sushi_rig.py` → `tool/prototype_reference.py` — its old name
      collided with the new package's import name and, since `tool/` sits on
      `sys.path` at runtime, silently shadowed it. Left in place as reference
      until the package superseded it; deleted 2026-10-31, imported by nothing.
- [x] **B1 `dump.py`** — fixed break, parses with `JSONDecoder().raw_decode`
      from the first `{`, ignoring the trailing `Parameter dump completed -
      exiting.` line. `collect_parameter_info` added alongside the prototype's
      `collect_parameter_names`, keeping each parameter's full record
      (`osc_path` included) rather than just its name.
- [x] **B2 `panel.py`** — rebuilt to use each parameter's `osc_path` from the
      dump verbatim instead of constructing one from the name.
- [x] **B2 revisited: `panel.py`'s session schema verified against real
      open-stage-control 1.31.1**, not just against the brief's description.
      Installed it (`.deb` from openstagecontrol.ammd.net — apt/snap don't
      package it; note its `_apt` sandbox needs the `.deb` somewhere
      world-traversable, `$HOME` at `750` blocks it, copy to `/tmp` first),
      then actually loaded generated panels into it and watched them render.
      Two real defects found this way, neither visible from reading docs:
      - `sendPort` on the root object **is not a real property** — the
        prototype invented it. The actual send target is set via
        open-stage-control's own `--send ip:port` CLI flag at launch.
        Removed; `cli.py panel` now prints the matching launch command
        instead.
      - `layout: "grid"` on a container **collapses every fader inside it to
        a sliver** — confirmed by isolating one fader (renders correctly at
        its set height alone) against the same fader inside a grid container
        (collapses to near-nothing). Switched to plain flow layout (`layout`
        left unset — `"default"` is already open-stage-control's own
        default), which was confirmed to wrap same-sized widgets correctly
        at full height.
      Final result — generated from the live `acoustic_chorus_fx.json` dump,
      loaded into real open-stage-control, all 4 tabs and all faders
      rendered and were confirmed draggable (watched a handle move on drag).
- [x] 13 offline tests passing (`cd tool && source .venv/bin/activate && pytest`),
      run against the real `dump.example.json` fixture plus a synthetic
      differently-nested one for the generic-walk claim.
- [x] **C1 `live.py capture`** — fixed a real API break found only by running
      it: `AudioGraphController` has no `get_tracks` in elkpy 1.2.0, the real
      method is `get_all_tracks()`. Also fixed a second, more consequential
      bug: `capture` was pulling in every parameter Sushi reports, including
      non-automatable (read-only) ones like `"Latency OUT"` and the various
      `*_meter`/`*_visibility` params — baking one of those into
      `initial_state` makes Sushi **refuse to load the config at all**
      (exit 7, not a silent no-op). `capture` now filters on
      `ParameterInfo.automatable`. `push()` also written (kwarg-name fixes
      from the earlier session, plus the `.is_set()` poll loop), though the
      chosen workflow (launch Sushi on a full config, tweak, capture, emit)
      doesn't require it for the core loop.
- [x] **C2 `spec.py`, C3 `emit.py`** — ported and tested; 36 offline tests
      passing in total.
- [x] **A schema bug bigger than anything found so far**: `initial_state`'s
      `parameters` and `properties` are **dicts** of `{name: value}`, not a
      list of `{"name", "value"}` objects. Both the brief §2.4's own example
      and the prototype used the list form — confirmed wrong against Sushi's
      *own* shipped example configs (extracted from inside the AppImage,
      `usr/share/config_files/*.json`, five different files, unanimous). The
      list form doesn't error loudly on its own shape; it fails with the same
      "Failed to load the initial processor states." Sushi gives for a
      genuinely bad parameter name, which is what made this take real
      bisection to find rather than a quick read of an error message. Fixed
      in `emit.py`.
- [x] **The full loop proven against a live Sushi 1.3.0**, not just unit
      tested: `emit` → config loads → `capture` → `emit` with real captured
      state → **that config also loads**, with the captured values actually
      applied on startup (set `Ratio` to a deliberately non-default `0.9`
      normalised, restarted Sushi from the baked config, read back `0.9`
      normalised / `90.1` real-world — matching `1 + 0.9×99` on the `[1,100]`
      domain exactly).
- [x] **Phase D done for `acoustic_chorus`, for real, on real hardware
      (2026-09-13):** two hardware-only bugs found and fixed along the way —
      see *Known defects*, `panel.py` fader defaults and `logScale`. Once
      those were fixed, tweaked by ear through a real guitar + audio
      interface, captured, emitted, and adopted the naming convention in the
      same pass: `config/acoustic_chorus.json` (renamed from the never-working
      `acoustic_chorus_fx.json`), `config/src/acoustic_chorus.yaml`,
      `config/archive/acoustic_chorus/v1.0.json`, `start-rig.sh` updated.
      `acoustic_reverb_fx.json` still needs the same pass.

**Future direction for phase D:** the tweak-by-ear step currently runs as an
interactive session — launch Sushi, open Open Stage Control, tweak, then a
person (or Claude) manually runs `sushi-rig capture` at the point the sound is
right. Backlog moved to GitHub Issues (2026-09-13) — see
[#10](https://github.com/SonnyDewfall/Sushi/issues/10).

---

## 3. Headless runs and a config test suite

Backlog moved to GitHub Issues (2026-09-13) — see
[#4](https://github.com/SonnyDewfall/Sushi/issues/4). The real
`--dump-plugins` fixture this depends on already exists at
`tool/examples/dump.example.json`. The smoke test was once a shell loop over
`config/*.json` run with an `LV2_PATH` that included `/usr/lib/lv2` and
`plugins/lv2`. That path is gone, deliberately (it hid the rig not being
self-contained; see the README's *Plugins and portability*). Use
`sushi-rig verify --all` instead: it and the supervisor (`sushi-rig up`) set
`LV2_PATH` to `plugins/` alone (`rig.py`, `verify.py`).

---

## 4. 🟢 Config library structure and versioning

- [x] Physically separated the kinds of file that were mixed in `config/`:
      patchbay routing → `Patchbay/`, plugin inventory → `plugin-manifest.txt`,
      leaving `config/` holding only Sushi JSON configs.
- [x] Naming and versioning convention agreed (below). Applied for real to
      the first config in item 2 phase D (2026-09-13): `acoustic_chorus`, all
      three layers — source (`config/src/acoustic_chorus.yaml`), live config
      (`config/acoustic_chorus.json`, `_meta` populated), and an archived
      `v1.0` snapshot.
- [x] Remaining three configs (`acoustic_reverb_fx.json` as part of
      [#1](https://github.com/SonnyDewfall/Sushi/issues/1); `empty.json`,
      `fx.json` as [#5](https://github.com/SonnyDewfall/Sushi/issues/5))
      still used the old names. *Moot:* all three are in `config/retired/` now,
      so there is nothing left to rename.

### Naming

> **Followed loosely and inconsistently, and dropped (2026-10-31).** Some names
> fit the stem (`acoustic_chorus`, `electric_board`, `guitar_vocal`), but many
> do not (`electric-clean`, `hard-feelings`, `accustomed`, ...), the `test_`
> prefix is unused, and nothing enforces any of it. Config names are free-form.
> The rest of this section records what was once intended.

Shared `<instrument>_<character>` stem across the hand-authored source, the
deployable config, and any archived snapshot:

```
config/src/acoustic_chorus.yaml            hand-authored source
config/acoustic_chorus.json                emitted, deployable — what start-rig.sh loads
config/archive/acoustic_chorus/v1.2.json   frozen snapshot
```

Utility/test configs get a `test_` prefix (`test_passthrough.json`, currently
`empty.json`). Live configs drop the redundant `_fx` suffix
(`acoustic_chorus_fx.json` → `acoustic_chorus.json`).

### Versioning — three layers, each doing a different job

> **The version number is dropped (2026-11-26, #143).** Layer 2 was enforced by
> nothing: every rig file said `1.0`, and no save ever changed it. The owner's
> decision: "Rigs will have their own identity and the setlist functionality
> will make them more usable." A rig file has no `version`; one that still has
> `meta.version` loads, and it is ignored without a message
> (`rigfile.RETIRED_META`). Git (layer 1) is the history. The v1 configs'
> `_meta.version` and `config/archive/<name>/v<MAJOR>.<MINOR>.json` (layer 3)
> belong to the v1 path, which is being retired, and are left to that. The
> rest of this section records what was once intended.

1. **Git** is the version of record for the project and for every change to a
   sound. Live config *filenames* stay stable forever — `start-rig.sh` never
   needs editing on a tonal change, and `git diff` on the JSON is exactly how
   parameter drift becomes visible.
2. **`MAJOR.MINOR` in a metadata header**, so a config self-identifies without
   consulting git log: **MAJOR** bumps when the plugin chain changes (added,
   removed, reordered); **MINOR** bumps when only parameter values changed.
3. **`config/archive/<name>/v<MAJOR>.<MINOR>.json`** — a deliberate, named
   snapshot taken when a tone is worth keeping before moving on. Since the
   emitted JSON carries the full chain plus `initial_state`, an archived file
   alone reproduces that exact tone.

### Metadata header

A top-level `_meta` block — confirmed empirically that Sushi 1.3.0 tolerates an
unrecognised top-level key (exit 0, no schema complaint). Only stable fields;
deliberately no timestamp or commit hash, which would diff on every emit and
defeat layer 1:

```json
{
  "_meta": {
    "name": "acoustic_chorus",
    "version": "1.2",
    "source": "config/src/acoustic_chorus.yaml",
    "description": "Acoustic guitar — compressor, EQ, chorus, light reverb",
    "status": "wip"
  },
  "host_config": { ... }
}
```

Archived copies additionally carry `archived_at`. `emit` copies `_meta` through
verbatim from the YAML source; nothing bumps the version automatically — that's
a deliberate act when a change is worth calling MAJOR or MINOR.

Sources live at `config/src/<name>.yaml` — separate from the generated JSON
they produce, sharing a stem so the pairing is obvious, without changing where
`start-rig.sh` looks for the configs it loads.

---

## 5. Portability to other machines

Backlog moved to GitHub Issues (2026-09-13) — see
[#6](https://github.com/SonnyDewfall/Sushi/issues/6). Folds in two open
defects (`start-rig.sh`'s `LV2_PATH` and the duplicate LSP versions) —
see *Known defects* below for the diagnosis; the fix is tracked on the issue.

---

## 6. Grow the rig

Backlog moved to GitHub Issues (2026-09-13) — see
[#7](https://github.com/SonnyDewfall/Sushi/issues/7): an open-ended place to
hang specific plugin/track/instrument additions as they come up.

Constraint worth knowing up front regardless of what lands there: **Sushi
does not support the LV2 `patch:` extension.** Any plugin whose state lives
outside control ports — convolution reverbs, sample players, sfz loaders,
anything taking a file path — cannot be configured from a JSON config at all.
`probe` (issue [#3](https://github.com/SonnyDewfall/Sushi/issues/3)) should
flag these, because discovering it late changes the shape of the rig.

---

## 7. Choose which parameters a panel actually shows

Requested by the user (2026-09-13). Backlog moved to GitHub Issues — see
[#8](https://github.com/SonnyDewfall/Sushi/issues/8).

## 8. Manage tracks and plugin chains from outside (or inside) the panel

Requested by the user (2026-09-13). Backlog moved to GitHub Issues — see
[#9](https://github.com/SonnyDewfall/Sushi/issues/9). Depends on #7 landing
first, since both touch how the panel is generated from the rig spec.

---

## Open questions

Blocking item 2, steps 4–6. Each has a command that settles it; none should be
guessed.

### Settled

**Sushi names LV2 parameters from `lv2:name`, not the port symbol.** Spaces and
capitalisation are preserved verbatim — `"Attack threshold"`, `"Band gain 1.6K"`,
`"Show pre-mix overlay"`. No symbol-to-name mapping layer is needed. Internal
plugins differ from LV2 in that `name` and `label` diverge (Freeverb reports
name `room_size`, label `Room Size`); for LV2 the two were identical throughout.
*(2026-09-13, via `--dump-plugins` on Sushi 1.3.0.)*

**`--dump-plugins` output shape on 1.3.0** is `{"plugins": [{name, label,
parameters: [{name, label, osc_path, id}]}]}` — followed on **stdout** by the
literal line `Parameter dump completed - exiting.`. Captured verbatim as
`tool/examples/dump.example.json`.

> ⚠️ This breaks the prototype (`prototype_reference.py`, since deleted
> 2026-10-31). `sushi_rig.py:dump_plugins()` handles *leading*
> log lines but not a *trailing* message, so both `json.loads` paths raise
> `Extra data`. `verify` and `panel` cannot work on 1.3.0 until it parses with
> `JSONDecoder().raw_decode()` from the first `{`. First thing to fix in item 2.

**`osc_path` is provided per parameter**, with spaces replaced by underscores
(`/parameter/compressor_mono/Show_pre-mix_overlay`). `panel.py` must use these
verbatim rather than constructing paths from names — the prototype constructs
them and would produce addresses that never match.

**`get_parameter_value` is normalised; `get_parameter_value_in_domain` is
real-world.** elkpy's own docstring on `get_parameter_value_in_domain` claims it
returns "the normalised value" — that is backwards. Proven against a live Sushi
1.3.0 (dummy frontend, `compressor_mono`'s `Ratio`, domain `[1.0, 100.0]`):
`get_parameter_value` returned `0.030303`, `get_parameter_value_in_domain`
returned `4.0`, and `get_parameter_value_as_string` agreed (`"4.000000"`). The
`sushi_rpc.proto` message `ParameterInfo` carries `min_domain_value` /
`max_domain_value`, confirming "domain" means real-world plugin units.
`capture` must use `get_parameter_value` — which is what the prototype already
does; this was a risk in the prototype's design, not a bug in it.
*(2026-09-13, elkpy on Sushi API 1.2.0.)*

**Sushi ignores the LV2 `pprops:logarithmic` hint and normalises every control
port linearly against `[min, max]`.** Checked four log-tagged ports on the real
compressor (`Ratio` 1–100, `Attack time` 0–2000, `High-pass filter frequency`
10–20000, `Knee` 0.063–1.0) — in every case, measured normalised value equalled
`(domain_value − min) / (max − min)` to 4+ decimal places. `probe.py`'s planned
warning-not-guess stance for logarithmic ports (brief §2.3) can be relaxed: the
existing linear `normalise()` helper in the prototype is correct as-is, no
special-casing needed. *(2026-09-13, empirical, same session as above.)*

**Toggled ports are exposed as ordinary `FLOAT` parameters** (`ParameterType.FLOAT
= 3`, not a distinct `BOOL`), domain `[0, 1]`, normalisation therefore identity.
Confirmed on `compressor_mono`'s `Enabled`. Not exposed as a two-value
enumeration — the brief's suspicion was unfounded. *(2026-09-13)*

**`create_processor_on_track`'s real signature** (this elkpy version, source-read
in `audiographcontroller.py:525`):

```python
create_processor_on_track(name, uid, path, processor_type, track_id, before_processor, add_to_back)
```

Two argument names differ from the prototype's call: `processor_type` (not
`plugin_type`) and `before_processor` (not `before_processor_id`) — the
prototype's `push()` would raise `TypeError` immediately. `PluginType` enum
members (`INTERNAL`, `LV2`, `VST2X`, `VST3X`) do match what the prototype
assumes. *(2026-09-13)*

**Graph-editing calls return a `SushiCommandResponse` (an `asyncio.Event`
subclass with `.id`, `.error`, `.result`), not the brief's `ElkpyEvent` shape
(`.sushi_id`, `.data`, `.params`)** — API drift between elkpy versions, exactly
as §2.8 warned. Its own docstring is explicit about the sync-context contract:
*"await it in an asynchronous program, or check `.is_set()` on it in a
[synchronous one]"*. The prototype's `_wait()` helper calls `.wait()` directly
and, on seeing an awaitable back, just returns — it never actually blocks in
sync code, so `push()` races exactly as brief §2.8 warned it might. `live.py`
needs a real poll loop on `.is_set()` with a timeout. *(2026-09-13, source-read
+ docstring)*

All open questions from the brief are now settled. No more empirical checks
block `live.py`, `probe.py`, or `panel.py`.

---

## Known defects

### 🟢 The amp was never running: Carla needs `pw-jack` too (2026-10-26)

Reported as "NAM may not be working correctly" on a machine set up that day.
It was not working at all, and had never started: `sushi-rig status` showed
`amp pid 39178 (DEAD)`, and `amp.log` held the whole story —

```
Cannot connect to server socket err = No such file or directory
jack server is not running or cannot be started
libjack.so.0 loaded successfully!
Engine failed to initialize, possible reasons:
Failed to create new JACK client
```

Sushi is launched as `pw-jack ./sushi`; Carla was launched as plain `carla`.
`pw-jack` is an `LD_PRELOAD` shim that puts PipeWire's `libjack.so.0` — which
lives in `/usr/lib/x86_64-linux-gnu/pipewire-0.3/jack/`, a directory the
dynamic loader does not search — in front of the system one. Without it Carla
loads the real JACK client library, finds no JACK server (there is no `jackd`
on this machine, and no `ld.so.conf.d` entry redirecting it), and exits.

**Why it survived until a new machine:** the previous rig machine had a `jackd`
for the system libjack to find. This is the same class of hidden portability
break that `LV2_PATH` is deliberately kept narrow to prevent — a dependency
satisfied by the machine rather than by the rig, invisible until the machine
changes. Fixed by launching the amp as `pw-jack carla -n <project>`.

Verified by running `pw-jack carla -n /run/user/1000/sushi-rig/amp.carxp` by
hand before changing anything: the `NAM` JACK client appeared, and Carla logged
`Creating symlink for '.../amp/models/Neve 2.nam'` — the model loads fine, and
always would have.

### 🟢 A child that started and then died was reported as a knob problem (2026-10-26)

Found alongside the above, and the reason it was mistaken for "NAM sounds
wrong" rather than "NAM is absent". The supervisor only caught `OSError` from
`Popen`, which means *the binary does not exist*. A child that execs
successfully and exits a second later — Carla, for want of JACK — left the
supervisor printing `READY`.

The one warning that did appear came from `_replay_amp` timing out on Carla's
OSC port, worded "amp parameters not restored". To a musician that reads as
*your knobs are at their defaults*, not *you have no amp and your guitar is
running dry*. Silent degradation wearing a misleading label, which is worse
than silence (principle 8).

Fixed by polling every child's `poll()` before reporting `READY`, naming the
exit status and the log, and saying plainly for the amp that there is no amp in
the signal path. The parameter replay is now skipped when the amp is already
dead, so the real fault is not buried under a consequence of it.

### 🟢 The rig inherited a 2048-sample quantum and locked itself to it (2026-10-26)

Reported as "high latency — perceptible delay while playing". Measured, it was
**42.69 ms through Sushi alone**, and about **149 ms round trip** by PipeWire's
own declared device latencies. Nothing in the rig set the buffer size, so it
took whatever the desktop happened to be at, which was `clock.max-quantum`.

Three separate facts, each worth keeping:

**PipeWire's quantum is sticky once a JACK client has it.** Sushi runs under
`pw-jack`, and PipeWire's JACK layer sets `node.lock-quantum = True`. Sushi
therefore pins whatever the graph was at *the moment it started* and holds it
for its whole life. Removing the node that caused the large quantum did not
bring it back down — confirmed directly: cutting the offending links moved the
driver but left the quantum at 2048. Startup order decides the buffer size, and
nothing later can undo it.

**The tuner was dragging a webcam into the rig's clock domain.** `fmit` is a
pipewire-alsa client with no explicit target, so it auto-connects to the
*default source* — on this machine a Logitech BRIO webcam. `fmit` is also wired
to the Audient by the patchbay, so it bridged the two devices into one driver
group, and `pw-dump` showed every rig node, the interface and Sushi included,
carrying `node.driver-id = 63` — the webcam. A guitar rig clocked by a webcam.

**The fix is for the rig to state the number.** `PIPEWIRE_QUANTUM` is now set
per-child on Sushi and the amp (`rig.QUANTUM`, 256), for the same reason
`LV2_PATH` is set explicitly: a value this audible belongs in the repository,
not in the machine's current mood. Deliberately *not* set on the tuner or the
panel, which do no DSP.

Measured after the change, on this machine, with the full `electric-chorus`
chain and the amp:

| | before (quantum 2048) | after (quantum 256) |
|---|---|---|
| graph block | 42.7 ms | 5.3 ms |
| Sushi in → Sushi out | 2049 samples / 42.69 ms | 257 samples / 5.35 ms |
| ALSA period / headroom | 512 / 512 | 128 / 128 |
| round trip, computed | ≈149 ms | ≈21 ms |
| total DSP load | — | 7–8%, no xruns |

**The plugin chain costs nothing measurable.** Port-to-port through Sushi is
exactly one quantum (+1 sample of correlation resolution) at both buffer sizes,
so the whole delay is buffering, not DSP. **Nor does the amp**: NAM in → NAM
out is 256 samples, Sushi in → Sushi out is 257, and NAM in → *Sushi* out — the
two in series — is still 257. PipeWire schedules both inside one graph cycle,
so inserting the amp in front of Sushi adds no latency at all. Worth knowing
before anyone trades it away for a shorter chain.

The remaining ≈21 ms is PipeWire's device buffering (one quantum plus 128
samples of headroom in each direction, both of which PipeWire scales from the
quantum automatically) plus the interface's own converters. 128 and 64 both run
here; below about 256 the headroom dominates and the gain gets small.

> **Round trip is computed, not measured.** Measuring it needs a physical cable
> from an interface output back to an input, and there is none on this machine.
> Two traps found while looking for one: `pw-record --target <id>` **silently
> ignores the target** and auto-connects to the default source, so a capture
> that looks like the interface can be the webcam picking the room up through
> the monitors — which is exactly what produced a convincing false positive
> here. Link the ports by hand with `pw-link` and verify with `pw-link -l`.
> And measure *differentially*: record the output monitor and the returning
> input as two channels of one stream, so the software start offset cancels
> instead of swamping the figure.

### 🟢 NAM was invisible to the check meant to catch its absence (2026-10-26)

Found while writing up the session above, not by it failing: **the one
component no package provides was the one component `sushi-rig plugins check`
did not check.**

- `plugin-manifest.txt` listed 54 URIs and NAM's was not among them.
- `config_uris()` walked `config["tracks"][*]["plugins"][*]["uri"]`, and the
  amp lives in the top-level `_amp` section, which records `"plugin": "nam"`
  and carries no `uri` key at all.

So NAM fell through both halves of the "needed" definition. Deleting
`plugins/neural_amp_modeler.lv2` left `check` reporting *"54 required plugin
URI(s) all resolve"* and exiting 0 — the silent portability break the whole
`plugins/` layout exists to prevent, in the single place it would hurt most,
since NAM is the one bundle `plugins assemble` can never rebuild.

Fixed in three parts:

1. NAM's URI added to `plugin-manifest.txt` (now 55).
2. `amp.PLUGIN_URIS` maps the short name a config records to the real URI, and
   `config_uris()` resolves `_amp` through it. The amp belongs there because
   the supervisor hands Carla the *same* `LV2_PATH` as everything else — if NAM
   is not in `plugins/`, the rig has no amp. An amp plugin the tool has no URI
   for raises rather than being skipped, since quietly not requiring an amp the
   config asks for is the very failure this widening prevents.
3. `ci/Dockerfile` waives the URI by name, because no distro packages NAM and
   `assemble` fails on a URI with no provider. **The waiver is the point, not a
   workaround**: `--waive` reports on every run, so "NAM is the thing you carry
   by hand" became something the build says out loud. The image has no amp —
   which was already true, and is now stated.

Verified both ways against a symlink tree with the bundle withheld (`plugins/`
itself untouched): without the waiver it exits 1 naming the URI, with it exits
0 and prints `waived, not provided: ...`.

### 🟢 The tuner clocked the rig off a webcam (2026-10-26)

`fmit` reaches PipeWire through the ALSA compatibility layer, which
auto-connects a capture stream to the **default source** — on this machine a
Logitech BRIO webcam. The patchbay also wires `fmit` to the interface, so the
tuner bridged the two devices into a single driver group: `pw-dump` showed the
Audient and Sushi both carrying `node.driver-id = 63`, the webcam. The audio
path was resampled to a webcam's clock and inherited its xruns.

Fixed by giving `fmit` `PIPEWIRE_PROPS='{ node.autoconnect = false }'`, which
puts its routing where every other connection in this rig already lives — the
patchbay. Verified: the Audient is now the driver (`sushi-rig top` says
`[clocked by alsa_input.usb-Audient...]`), the webcam has no `driver-id` at
all, and `fmit` joins the rig's group only once the patchbay wires it.

**Two consequences worth knowing.**

An unconnected `fmit` negotiates the single `input_MONO` port it actually
wants, instead of the stereo pair the default source imposed on it. So the
saved patchbay's `ALSA Capture [fmit]:input_FL` / `input_FR` entries no longer
match anything and the tuner comes up unwired.

That failure is silent — a tuner showing nothing looks exactly like a tuner
that cannot hear the guitar — so `_supervise` now checks it. The supervisor
asks `pw-link -l -i` which of the tuner's input ports have no source (after a
bounded settle, since qpwgraph wires as nodes appear) and warns by name:

```
warning: the tuner is running but nothing is connected to
alsa_capture.fmit:input_MONO — wire the guitar's input to it in qpwgraph and
save .../Patchbay/rig.qpwgraph, or the tuner will show nothing
```

### 🟠 qpwgraph saves to the *derived* patchbay, not the repository's

Found while writing the re-wiring instructions above, and a trap for anyone
editing routing with the amp running.

With an amp configured, `up` launches `qpwgraph -a
/run/user/1000/sushi-rig/rig-amp.qpwgraph`, the amp patchbay derived at launch
(see `amp.amp_patchbay`). So **qpwgraph's Save button writes to `/run`** — a
file regenerated from `Patchbay/rig.qpwgraph` on every launch and wiped on
reboot. A change made the obvious way looks saved, survives until the next
`restart`, and then silently reverts.

Not fixed. *(Updated 2026-10-31: `Patchbay/rig.qpwgraph` is now generated, so
the remedies first listed here — `up --no-amp` then wire and save, **Save As**
onto `Patchbay/rig.qpwgraph`, editing the XML by hand — all write the committed
file directly, and `test_the_committed_patchbay_is_what_generate_produces` fails
on any of them.)* The real remedy: change the routing at its source, in
`machines/<hostname>.yaml` (and the rig file's roles), then regenerate:

```bash
sushi-rig patchbay generate config/src/guitar_vocal.yaml -o Patchbay/rig.qpwgraph
```

(`--machine` defaults to `machines/<this hostname>.yaml`, so the committed
patchbay is regenerated only on the rig machine, `sonny-dewfall-XPS-9320`;
anywhere else the output differs and the byte-for-byte test fails.) qpwgraph is for
looking at a wiring, or trying one out; what survives is what the machine file
says.

Worth a real fix: either derive the amp patchbay somewhere that saves back, or
have `up` notice the derived file changed and offer to fold it in. Related to
the hand-wiring being uncommitted and unreproducible more generally.

### 🟢 `sushi-rig top` could never show the quantum it is built to explain (2026-10-26)

On a real rig `top` printed `quantum 0 @ 0 Hz` and no block time. `pw-top`
states the quantum and rate on the *driver* row only; every follower reads 0,
and Sushi is always a follower. `format_sample` read them off the rig's own
first node, so the one display built to explain latency could never show the
number that causes it — during the investigation above it reported `0 @ 0 Hz`
while the rig sat at 42.7 ms per block.

It went unnoticed because the test fixture gave every row a quantum, including
the followers. A fixture that was *tidier than reality*, encoding a guess
rather than a discovered fact. It now matches real output, and the parser
associates each node with the driver it runs under.

`top` also names the driving device now — `[clocked by <node>]`. The wrong
driver has no symptom other than latency, and nothing in the tool said so; with
this line the webcam above would have been obvious at a glance.


### 🟢 `panel.py` defaulted every fader to 0.5 normalised — real clipping on real hardware

Found by testing with an actual guitar and audio interface, not in review.
Touching almost any fader on the compressor, chorus or EQ tabs caused a sudden,
dramatic gain increase into clipping — including faders with no obvious
connection to level, because the parameters affected were graphic EQ band
gains, not anything obviously labelled "output".

Root cause, confirmed with real numbers: many LSP parameters described as
"gain" are **linear amplitude multipliers with wide domains** — every graphic
EQ band gain has domain `[~0.016, ~63]`; `Input gain`, `Output gain` and
`Makeup gain` on the compressor and chorus have domain `[0, 1000]`. Their real
default sits near the *bottom* of that range (`~1.0`, i.e. unity gain). The
panel generator hardcoded every fader's starting value to `0.5` normalised —
on a `[0, 1000]` domain that's real-world `500`: **500x amplification**,
instantly clipping, the moment that fader's value was touched or sent.

Fixed by sourcing each fader's starting value from `live.get_live_parameter_info`
— the parameter's actual current value in the running Sushi, captured over
gRPC at panel-generation time — rather than a guessed constant. Verified
against a live instance: `Input gain`/`Output gain` now default to `0.001`,
`Makeup gain` to `0.000999`, matching unity gain exactly, and confirmed
visually in real open-stage-control that these faders now sit near the bottom
of their track rather than at the dangerous midpoint. Read-only meter/
visibility parameters (which were also present as draggable-but-meaningless
faders) are now excluded from the panel entirely, using the same
`automatable` filter `capture()` already applied.

**Takeaway for the future:** anything that puts a number in front of Sushi and
lets a value be set needs to reason about the parameter's actual domain, not
just its normalised range. `0.0–1.0` is uniform; what a plugin actually does
with that range is very much not.

### 🟢 Same root cause, second symptom: those faders were still unusable to drag

Reported immediately after the fix above shipped — the *starting* values were
now safe, but "something funky" remained on the frequency-band gain faders
specifically. Same root cause as the defect above, different consequence:
Sushi normalises every port **linearly** regardless of domain (a separate
confirmed finding — it ignores LV2's `pprops:logarithmic` hint entirely), so
on a `[~0.016, ~63]` domain the entire musically useful ±12dB range occupies
the **bottom ~6% of the fader's travel**. Barely anything happens for most of
a drag, then a small movement near the bottom swings wildly — annoying rather
than dangerous now that the starting point is safe, but still not usable for
actually dialling in a tone.

Fixed with open-stage-control's own `logScale` fader property, applied to any
fader whose real-world domain spans `10x` or more
(`LOG_SCALE_DOMAIN_THRESHOLD` in `panel.py`). Verified two ways before
trusting it: read the actual client-side implementation
(`mapToScale()` in open-stage-control's `client/index.js`, not just its docs)
to confirm `logScale` only reshapes how *drag distance* maps to the widget's
own `[0,1]` output — the value Sushi receives is unaffected, still a plain
float in `[0,1]`, interpreted exactly as before. Then dragged two otherwise-
identical faders the same pixel distance: the plain one read back `0.25`, the
`logScale` one `0.09` — confirming it genuinely redistributes resolution
toward the low end rather than just changing a visual label.

Also added, at the same time and for the same reason (letting the operator
see what they're about to send rather than only feel it): a small read-only
value readout paired with every fader, via open-stage-control's `@{widgetId}`
live-reference syntax. A bare shared `id` between the fader and a
differently-typed widget — which the docs describe as an equivalent "clone"
mechanism — was tried first and did not visibly update; `@{...}` did.
Needed `"label": false` on the readout to stop it from falling back to
showing its own (long, processor-qualified) `id` as a label, which had been
overlapping the row above it.

### 🟢 The plugin settings in `acoustic_reverb_fx.json` do nothing (chorus fixed)

> **Moot (2026-10-31).** `acoustic_reverb_fx.json` is in `config/retired/`: it
> depended on the LSP suite, which left `LV2_PATH`, and the rig was rebuilt on
> `electric_board`. Nothing launches the file, so the fix below is never needed.

Affects `config/acoustic_reverb_fx.json` only now — `acoustic_chorus_fx.json`
was fixed for real on 2026-09-13 (see below) and renamed to
`config/acoustic_chorus.json` in the process. `acoustic_reverb_fx.json` still
has the exact defect described below and needs the same treatment: author
`config/src/acoustic_reverb.yaml`, tweak by ear through a generated panel,
capture, emit.


Both plugins carry a `properties` block *inside the plugin entry*, holding
real-world values:

```json
{ "name": "compressor_mono", "type": "lv2",
  "properties": { "Attack threshold": -30.0, "Ratio": 4.0, "Knee": -6.00 } }
```

That is not a mechanism Sushi implements. Startup parameter values belong in a
**top-level `initial_state` array**, and every value must be **normalised
0.0–1.0** — `-30.0 dB` is not a value Sushi can interpret.

Proven, not inferred: replacing the block with a fabricated parameter name
(`"Totally Fake Parameter": 999999.0`) still exits **0**, while the same
fabricated name inside `initial_state` exits **7**. `initial_state` is
validated; `properties` here is silently discarded.

The parameter *names* are all correct and do exist on the plugins — only the
placement and the value domain are wrong. This is exactly the "loads cleanly,
sounds wrong" failure the whole project exists to prevent, and it is sitting in
the rig that `start-rig.sh` launches today.

**`acoustic_chorus` fixed and proven, end to end, on real hardware
(2026-09-13):** authored `config/src/acoustic_chorus.yaml` (D1); ran it via
`start-rig.sh` with a real guitar and audio interface through the panel/logScale
tooling above, tweaked by ear, and captured the result once the sound was
right (D2); emitted with that captured `initial_state`, verified it loads
(`--dump-plugins`, exit 0), and adopted the naming convention in the same
pass — written as `config/acoustic_chorus.json` (dropping the dead `_fx`
suffix), `start-rig.sh` updated to load it, the old broken file removed
(nothing in it ever worked, so nothing was lost), and a `v1.0` snapshot saved
to `config/archive/acoustic_chorus/v1.0.json`.

**`acoustic_reverb_fx.json` still needs the same treatment** — tracked as
[#1](https://github.com/SonnyDewfall/Sushi/issues/1). Values can be computed
directly from each port's domain (`probe`, or `get_parameter_value_in_domain`
live) without the caution the brief urged around logarithmic ports, since
Sushi's linear normalisation is now confirmed regardless of that hint.

### 🟢 `start-rig.sh` does not put the bundled plugins on `LV2_PATH`

> **Resolved.** `start-rig.sh` was replaced by the supervisor, and `plugins/` is
> now flat (bundles at the top level, the rest in `plugins/archive/`) with
> `LV2_PATH` set to `plugins/` alone. See the README's *Plugins and portability*.

The script sets `LV2_PATH="$HOME/Sushi/plugins:…"`, but `LV2_PATH` entries must
be directories *containing* `.lv2` bundles. Only `plugins/lsp-plugins.lv2` sits
at that level. The 262 bundles in `plugins/lv2/` are never seen — lilv treats
`plugins/lv2` as a single malformed bundle and logs
`Error reading …/plugins/lv2/manifest.ttl` on every launch.

The rig works anyway, because the fallback `/usr/lib/lv2` is also on the path —
which means the "portable plugins directory" is not actually supplying anything
except the newer LSP build. Portability here is currently illusory — fix
tracked as [#6](https://github.com/SonnyDewfall/Sushi/issues/6).

### 🟢 Two LSP versions are installed simultaneously

> **Moot.** The LSP suite was moved to `plugins/archive/` and is off `LV2_PATH`
> (see `config/retired/README.md`), and `/usr/lib/lv2` is no longer on the path,
> so there is no longer a choice of version to drift.

`plugins/lsp-plugins.lv2` is v0.26; `plugins/lv2/lsp-plugins.lv2` and
`/usr/lib/lv2/lsp-plugins.lv2` are v0.22. lilv resolves this by silently
preferring 0.26. Which build a config resolves against therefore depends on
`LV2_PATH` ordering — precisely the version drift the catalogue diff in
[#6](https://github.com/SonnyDewfall/Sushi/issues/6) is meant to catch.

Also note `plugins/lv2/` is a byte-identical copy of `/usr/lib/lv2/` (262 of
262 bundles, no extras either way), so it is ~358 MB of pure redundancy that is
shadowed on the current path anyway.

### 🟢 Sushi requires `LV2_PATH` to be set explicitly

> **Resolved in tooling.** `sushi-rig up` and `sushi-rig verify` set `LV2_PATH`
> themselves (`rig.py`, `verify.py`). Running `./sushi` by hand still needs it.

With `LV2_PATH` unset, Sushi loads no LV2 plugins at all and exits 4
(`Failed to load tracks from the Json config file`) — even though `lv2ls` finds
648 plugins using lilv's built-in defaults. Running `./sushi -c <config>` by
hand, outside `start-rig.sh`, fails for this reason and the error does not
mention `LV2_PATH`.

### 🟢 qpwgraph's silent exit: two causes, not the one assumed (issue #14)

qpwgraph fails to start by exiting with status 2 within a second, writing
nothing — no error, no crash, an empty log. The patchbay then never
auto-connects, so Sushi runs with no audio in or out while looking perfectly
healthy.

The standing explanation was that the ~50% rate was simply how often a qpwgraph
happened to be running already, since it is single-instance. That was
incomplete, and its fix — kill, then wait for the process to disappear — could
not work on its own. Two causes were found by bisecting against the real thing:

1. **The lock socket survives SIGKILL.** qpwgraph is single-instance via
   `/tmp/qpwgraph:<user>@<host>`. Kill one and the file stays; the next instance
   exits immediately. Waiting for the *process* to go does nothing about the
   *socket*. Proved directly: SIGKILL, relaunch → dies; delete the socket first
   → the identical command survives. It also explains what the old theory could
   not — why retrying never helped, and why the failure rate tracked how the
   previous instance had exited, since a clean quit removes the socket and a
   kill does not.

2. **The desktop session manager.** qpwgraph registers over ICE, and from a
   detached session (which the supervisor runs in) that registration makes Qt
   quit silently. Isolated by A/B: same command, same environment, new session →
   dies; `SESSION_MANAGER` removed from that same new session → lives.

Both are fixed at source in `tool/src/sushi_rig/rig.py`. Neither accounts for
all of it: with both applied and no socket present it still failed
intermittently, tracking nothing the supervisor controls. Rather than
reverse-engineer someone else's GUI app further, `start_qpwgraph` verifies the
process is still alive after launching and retries up to three times, clearing
the socket before each. Five consecutive up/down cycles then connected the
patchbay every time with no warning. Issue #14 stays open: the underlying
flakiness is upstream's, and this makes it either work or say so loudly.

### 🟢 The shell scripts were replaced by a supervisor

`start-rig.sh`, `start-rig-and-panel.sh` and `stop-rig.sh` are gone, replaced by
`sushi-rig up` / `down` / `status`. Every lifecycle failure logged here was the
same underlying bug: identifying processes by *pattern* rather than by
*identity*. `killall sushi` missed `sushi.bin`; `pkill -f "sushi-rig listen"`
matched the command line of the shell invoking it and killed its own caller;
`stop-rig.sh` had no pattern for open-stage-control and routinely left it and
its Electron helpers running.

The supervisor puts every child in one process group and signals that group by
the id recorded when it was created, so a process is reachable regardless of
what it renames itself to or whether anyone remembered a pattern for it. The
`$HOME/Sushi` hard-coding and the `LV2_PATH` defects below also go with it: the
checkout root is now resolved from the package's own location.

### 🟢 `stop-rig.sh` never actually stopped Sushi

Reported by the user (2026-09-13): "doesn't seem to work". `killall` matches a
process's short `comm` name, but Sushi runs as an AppImage — the process
actually doing the work is `sushi.bin`, re-exec'd from a randomly-named mount
(`/tmp/.mount_sushiXXXXXX/usr/bin/sushi.bin`), not `sushi`, which is just the
wrapper. `killall -INT sushi` (and the force-kill `killall -9 sushi` after it)
therefore never touched the real process, leaving it running and holding the
JACK ports open — exactly the AppImage process-naming trap this session hit
repeatedly while testing (`pgrep`/`killall` against `sushi` matching nothing,
`pgrep -f "sushi.bin"` matching correctly). Fixed by switching those two lines
to `pkill -f sushi.bin`, which matches on the full command line rather than
the truncated comm name. Verified directly: launched a real instance, ran the
new kill command, confirmed via `ps` that `sushi.bin` was gone.

---

## Decisions

**Plugin binaries are not tracked in git.** `plugins/` is an exact copy of
`/usr/lib/lv2` (262 of 262 bundles). Tracking it meant ~358 MB of third-party
GPL binaries in a public repo, reproducible from a package manager in seconds.
Configs address plugins by URI, so `plugin-manifest.txt` is the artefact
worth versioning. *(2026-09-13 — purged from history; repo went from 141 MB to
under 1 MB.)*

**One monorepo, two zones — not two repos.** The rig (personal, machine-specific
configs and scripts, at the root) and the tool (reusable config-generating
software, under `tool/`) are separate concerns but share one workflow, so they
share one repo while this is a personal project. If the tool needs to be
operationalised independently later, it can be split out then. *(2026-09-13)*

**Open Stage Control, not a bespoke web GUI.** Generated OSC fader panels close
the loop with far less code and match the brief. A custom UI — and any
patchbay-style graph view — is deferred until the workflow is proven.
*(2026-09-13)*

**Sushi is the authoring host, not just the deployment target.** Rejected
converting from a desktop host session format; see README for the three
compounding reasons. *(Pre-dates this repo — from the implementation brief.)*

**Two personas frame the backlog: rig builder and rig user.** Rig builder
models sound and generates configs (everything built so far serves this one).
Rig user runs the headless rig and switches between configs at runtime —
defining this persona surfaced a real gap: nothing in the backlog covered
runtime config-switching itself, only building and deploying configs. Added
as [#11](https://github.com/SonnyDewfall/Sushi/issues/11). *(2026-09-13)*

**`selftest` ships its decisions before its capture.** What counts as silent, as
linear, as the wrong buffer size, and the harmonic measurement all of that rests
on, are pure and tested against signals whose answer is known by construction —
plus one functional test that renders a passthrough through a real Sushi and
asserts it reads as linear, which is the amp failure's exact shape. Injecting
into the live PipeWire graph and capturing back out of it is deliberately a
second piece of work: it can only be verified on the rig machine, and this
project has shipped enough "I have not run this" to know how that ends. Two of
the three thresholds come from the 2026-10-26 figures above (1 % THD against
NAM's 4.06 %, a one-to-two-block window against 257-at-256 and 2049-at-2048);
the third,
`MAX_NOISE_PERCENT`, has nothing measured behind it and says so where it is
defined. [#49](https://github.com/SonnyDewfall/Sushi/issues/49) also assumed
`signals.py` and `analysis.py` between them already had everything needed —
they did not, because neither had any harmonic measurement at all, which is
most of what this adds. *(2026-10-30)*

**`doctor` reads the request; `selftest` measures the result.** Issue #48 asks
`doctor` for "the quantum the rig will actually get". A `pw-dump` cannot give
that: the running quantum lives in PipeWire's settings metadata, and what the
node carries is `node.force-quantum` — the value Sushi *asked* for. So the two
commands split along that line, which turns out to be the useful one anyway.
`doctor` checks that the rig asked for the right thing and that nothing
overrode it, which is a setup question with a remedy; `selftest` measures the
delay that actually comes out, which is a sound question with a number. Each
says which it is, because reporting a request as though it were a result is the
near-enough this project keeps paying for. The same split sends the dead amp to
`selftest`: a pw-dump does not carry the config, so nothing in `doctor` can
know whether an amp *ought* to be running, while "is anything being modelled"
is measurable. *(2026-10-30)*

**Two nodes in that capture carry `node.driver = True`.** Worth recording
because it is a trap with a plausible wrong answer. "Which node is clocking the
rig" looks like a search for the node flagged as a driver, and in
`tests/fixtures/pw-dump-rig.json` — a healthy rig — both the Audient and the
Logitech webcam carry that flag, because each drives its own group. A check
written that way finds two and has nothing to choose between them. The rig's
clock is whatever Sushi's own `node.driver-id` points at, followed from Sushi
outwards, and the webcam being a driver in the healthy capture is now a test.
*(2026-10-30)*

**A take carries its offset rather than compensating for it.** #55 left the
choice open. Compensating means writing silence ahead of a stem, which needs the
offset before the first sample is recorded — and before a take the only number
available is an assumption (one quantum) or an earlier measurement. Carried, the
offset is measured from the take itself, after it, and written beside audio
nothing has touched; if it is ever wrong, the number in `take.yaml` is corrected
instead of every stem. The number is the truth and the sentence above it is for
reading: `take check` recomputes the sentence from the number and flags the old
one as stale, because the first version printed the stored sentence and would
have had someone slide a corrected stem by the old amount. The cost is that stems do not line up by themselves in a
DAW, so the file states the fix in milliseconds near its top. Compensation can
be added at finish time later if that friction matters: the number is already
there. *(2026-10-30)*

**Today's routing cannot record separate processed stems.** Found while
designing #55. `guitar_vocal.json` sends both tracks to engine bus 0 — that is
how Sushi makes the monitor mix — so no port anywhere carries the processed
guitar or the processed vocal on its own. A "processed guitar" tap would hold
the vocal too, which #57 rules out. The fix is routing, not recording: one
engine output bus per track, with the monitor mix made by the patchbay instead,
since PipeWire sums several links into one input port. That touches
`patchbay generate` and the machine file's `monitor-out`, so it belongs to #57's
design rather than to the take folder. In the meantime `take.start_take` refuses
two stems captured from one port, so the routing that ships cannot produce a
take whose file names lie about what is in them. The dry taps are unaffected —
they come straight off the interface. *(2026-10-30)* *Superseded 2026-10-31: the
monitor mix is made in Sushi, not by the patchbay; see "The monitor mix is made
in Sushi" below.*

### 🟢 Sushi's offline frontend: one stereo bus, and a stack overflow past it (2026-10-30)

Found calibrating #40's references in CI, then settled from Sushi 1.3.0's own
source (`src/audio_frontends/offline_frontend.{h,cpp}`), not inferred:

- **The offline engine has exactly two channels**, fixed at compile time:
  `set_audio_channels(OFFLINE_FRONTEND_CHANNELS, ...)` with
  `OFFLINE_FRONTEND_CHANNELS = 2`. The dummy frontend `verify` uses has ten. So
  a config with a track on engine bus 1 loads under `verify` and is refused
  offline with "Failed to load tracks from the Json config file" — the same
  message an unloadable plugin gives. `guitar_vocal`, whose vocal track is on
  bus 1, cannot be rendered offline by any stimulus.
- **A file wider than two channels overflows Sushi's stack.** It reads
  `AUDIO_CHUNK_SIZE` frames into `float file_buffer[OFFLINE_FRONTEND_CHANNELS *
  AUDIO_CHUNK_SIZE]` and checks only for mono, so a four-channel file writes
  256 floats into 128. CI saw `*** stack smashing detected ***` from a
  four-channel stimulus on `electric_board`, which uses bus 0 alone. Sushi does
  not refuse such a file, so `render_offline` does.

Isolated by rendering two configs at two channel counts in one CI step, because
the obvious reading of the first failure — that a four-channel stimulus would
reach bus 1 — was wrong twice over.

**What it cost, and how it was closed.** At first `guitar_vocal` could not be
null-tested at all, and was reported as NOT RENDERABLE OFFLINE on every run. A
config the offline frontend cannot host is now checked one channel at a time:
each track rendered alone through a copy of the config holding only that track,
moved to bus 0, with its own `initial_state` and MIDI entries and those of any
`pre_track` or `post_track`. Each channel has its own reference,
`config/sound/<config>.<channel>.yaml`. It works for any number of channels,
which matters because rigs will be set up with one, two or more from the UI,
and a failure says *which* chain moved.

A config that *can* be rendered whole still is, under its own name. The first
version split every multi-track config, and review caught what that cost: the
whole is the stronger check, because it fingerprints the mix, and #18's one
input through two parallel chains is only audible as a blend. So the split is
the fallback, and what it does not cover — the summing between channels — is
routing, and `verify`'s to check.

Adding a channel used to mean following a hint to recalibrate the whole
config, which would also have accepted any accidental change in the other
channels as their new sound. `--calibrate --missing` calibrates only what has
no reference.

A channel that needs more than two engine channels on its own is still
unrenderable and reported as such. One that *had* a reference and becomes
unrenderable fails, so a routing mistake cannot quietly drop protection, and
with `--all` a reference nothing produces any more fails as orphaned.

**Not reported upstream**, by decision on 2026-10-30: the stack overflow is
noted here and left for now.

### 🟡 Three configs are one tone under three names (2026-10-30)

`electric-chorus-2`, `electric-chorus-hall` and `hard-feelings` are identical
apart from `_meta`: the same tracks, parameters and amp. Their sound references
are identical to four decimals, which is the null test working rather than
failing. Whether that is intended is for whoever saved them.

**Decided (2026-11-26, #143):** `electric-chorus-hall` and `hard-feelings` are
kept as they are, two names for one tone. The owner: "Let me police which rigs
we keep and delete." (`electric-chorus-2` has differed since it gained a vocal
channel.)

### 🟢 One calibration understates a config's spread (2026-10-30)

Eight configs rendered bit-identically, to the 0.0001 dB a reference is written
at, in all three CI calibrations. Two did not: `electric_board` differed from
itself by 0.0025, 0.0007 and 0.0001 dB in a band across the three, and
`electric-octave-up` by 0.0005, 0.0001 and 0.0001. A tolerance taken from one
calibration — which `--calibrate` does — would have been 0.0001 for both and
failed at random.

Nor did three calibrations settle it. Their references first carried four times
the largest spread those three had shown — and the very next CI run measured
`electric-octave-up`'s peak 0.0021 dB from its reference, five times the
tolerance. The peak is a single sample, the most sensitive figure in a
fingerprint, and the first three runs had all shown it steady. So both now carry
0.01 dB for band and level, set by hand and saying so in the file: four times
the worst difference either showed in four calibrations, rather than a fit to a
spread that had already been overtaken once. That is the visible judgement
`floor_between` leaves to whoever commits a reference.

Not explained: the other configs carrying the same octave plugins are
deterministic, so the octave pair alone is not the cause.

**The recorder's core is built before its engine.** #53's ring buffer, writer
thread and files are tested here by feeding them a synthetic source — faster
than real time, with the writer stalled until the ring overflows, with the disk
failing mid-take — which a rig machine cannot do on demand. What is left for
the rig machine is the engine that takes audio from PipeWire and calls `push`,
and with it the biggest open question in Phase 2: whether a Python callback
keeps up at a 256 quantum. If not, the engine becomes a native helper and
nothing else changes. Three decisions, each with its reason in the code:
float32, because a recorder cannot stop mid-take to refuse a sample past full
scale; one ring for every tap, so a dropout costs every stem the same frames
and they stay aligned; and lost frames not replaced with silence, which would
need both threads to agree on positions while running, so `take.yaml` records
where audio was lost instead. Two seconds of headroom is chosen, not measured.

Found by its own test: the streaming writer's header was never valid on disk.
Python's buffer held the last size field back until the next seek, so the file
always had a data size one block stale — and a killed process would have lost
it outright. It flushes after every block now. *(2026-10-31)*

**Record and stop are two buttons, decided by the listener.** #57's record bar
follows the save bar's two hardware findings from the start — the name is its
own message sent as you type, and the buttons carry no payload — and adds a
third rule: the panel holds no idea of its own about whether a take is running.
A toggle would, and a panel reloaded mid-take, or a second one open on a phone,
would then show the opposite of the truth. RECORD while recording and STOP
while stopped are refused with a sentence instead. A reload empties the name
fields, so the listener forgets the names it held — the save bar's too, which
had the same gap — and tells the reloaded panel if a take is still running.
Recording again under a name archives the earlier take, as #55 asks, and says
so on the panel. A second panel's name field is its own; the last one typed
in wins. The bar is off by default
until there is a capture engine, and a listener without one answers RECORD by
saying so rather than ignoring it. Offsets are recorded as not measured: whether
a dry tap can be measured against what came out of an amp is a question for the
rig machine, not a number to write in beforehand. Not yet seen in real
open-stage-control: whether a second fixed bar stacks under the first. *(2026-10-31)*

**selftest's probes are planned from the rig, not written down.** #49 part 2's
decisions — which ports each probe links — come from the rig's own routing,
read by the same function the patchbay generator uses, so the two cannot
disagree on a port. One probe per output half, so a chain silent on one side
fails there; the guitar's own port reaching only one of Sushi's inputs is the
patchbay's to catch, since a probe drives both inputs itself. With the amp on, a second probe from
`NAM:Input` through Sushi catches the amp working and its output never
arriving. Probes add links and never remove them: a selftest killed between
unlinking the guitar and restoring it would leave a rig with no guitar, which is
worse than a little noise in a measurement. Three things this rests on are not
yet seen on the rig: that PipeWire sums a second link into an input, that
qpwgraph leaves links not in its file alone, and that Carla names the amp's
ports `NAM:Input` and `NAM:Output` live. *(2026-10-31)*

**The monitor mix is made in Sushi, and its send and return cost nothing if
the master track comes last.** *Supersedes the 2026-10-30 entry above ("Today's
routing cannot record separate processed stems"), which proposed making the
monitor mix in the patchbay.* Decided by Sonny on 2026-10-31: each channel keeps
its own output so stems exist, and sends a copy to a master track that feeds the
monitors and carries #29's limiter. What that puts in the path you hear was
measured before anything was built on it (`test_send_return.py`, real Sushi
1.3.0, offline, comparing whole stereo renders sample for sample): through a
master track listed *after* the channel, a 0 dB send is the channel exactly —
no delay, both sides, nothing inverted or swapped — and a channel that sends
keeps its own output untouched. A master track listed *before* the channel is
64 samples late, 1.33 ms: one of Sushi's internal chunks, not a PipeWire block.
Both are what return_plugin.cpp says: a send ahead of its return on the same
thread lands in the block about to play. So the master track goes last, and
item 6 makes that `emit`'s job, with a test, rather than this note's. Not yet seen: whether the
live JACK frontend keeps every track on one thread, as it should without
`--multicore-processing`; a send on another thread is always a chunk late. The
cost that stays is outputs: the master takes 2 of Sushi's 8, leaving room for
three stereo stems. *(2026-10-31)*

**A rig is channels and a master; the compiler allocates the rest.** #30's
first layer (`rigfile.py`, `config/rigs/`). A channel is a name, an input role,
mono or stereo, and a chain; a rig compiles to the `RigSpec` everything else
already reads, so `emit`, `verify` and the null tests gained no second path to
Sushi. Decisions, each with its reason in the module: the master on output bus
0 because it is the one bus the offline frontend has, so what is heard is what
renders; the master track last, because a master listed first is 64 samples
late; a send pinned last in its chain and the return first in the master even
when a capture saved them elsewhere, because a moved send makes the monitors
hear a different tone from the stem; a mono input routed to both halves of its
track from one engine channel, which spends one of Sushi's eight inputs instead
of the two the patchbay's duplication spends today; and unknown keys refused,
since `widht: stereo` silently giving a mono channel would be heard, not read.
The ceiling is three channels: the master and three stereo stems fill eight
outputs. Not yet done: the patchbay and probes from this layout, today's tones
converted and null-testing identically, and `up` running one. *(2026-10-31)*

**The patchbay and the probes read v2 rigs.** One loader (`rigfile.spec_of`)
gives them either kind of file as tracks. Two things changed underneath, both
with tests: a route naming one engine channel twice is one port — a mono
channel feeds both halves of its track from engine channel 0, and counted twice
it asked its one-port role for two — and the probes follow sends, so each
channel is probed through its stem and through the master, which is what the
monitors hear. Generated against this machine's file, guitar_vocal links each
input once, the master to the speakers, the tuner to the guitar, and the stems
to nothing. A stereo channel on a one-port role is refused unless the machine
file declares `mono_to_stereo`, which then duplicates the port across two
engine inputs as it does for a v1 bus. Separation is now measurable — the
stems are apart — and still unprobed. *(2026-10-31)*

**Today's tones are v2 rigs too, and held to the configs they replace.** #30's
third slice. A rig file now carries settings — a chain entry's `bypassed`,
`program`, `parameters` and `properties`, a channel's `strip`, the rig's `amp`
and provenance `meta` — because a tone is its settings as much as its chain.
`sushi-rig convert` writes one from a v1 config and refuses to write it unless
it compiles back to every plugin, in order, and every setting the config held.
A single-track config is taken to be the guitar on `guitar-in`, mono, which is
how every one here is played; anything with more tracks has to be told. The
hand-written guitar_vocal rig was checked the same way. Found by its own test:
the converter shared its dicts with the config it read, so editing the rig
edited the config and the agreement check could never fail; it copies now.
Until `up` runs v2 rigs both forms exist, and CI holds them together twice —
by settings in the fast suite and by sound in the container, each rig rendered
through its master against the reference its v1 config was calibrated to.
*(2026-10-31)*

**SAVE refuses rather than guesses which rig it is saving.** Found by the
2026-10-31 audit: `up` chose the save listener's rig.yaml from a config's
`_meta.source` and fell back to electric_board's, and only `save` and `convert`
write that field. Running guitar_vocal and pressing SAVE captured both chains,
`emit` warned for each processor that it was not in electric_board's spec and
skipped it, and the file written under the typed name was electric_board's nine
pedals with no settings, with the panel saying saved and the warnings in
listen.log. Three things changed: the source is the file of the config's own
name under config/src or config/rigs when `_meta.source` is absent, and None
when neither exists, in which case `up` says SAVE is off and the listener
answers SAVE with why; `emit` raises `EmitError` instead of warning when a
capture names processors the spec lacks, because that is a capture of a
different rig; and the listener's handlers catch everything but
KeyboardInterrupt, since a `SystemExit` from library code (elkpy missing, a
spec failing validation at SAVE time) used to end the listener and with it the
save button. *(2026-10-31)*

**`verify` now reads properties, so a send's destination is checked.** Found
by the 2026-10-31 audit: `diff_state` compared parameters, bypass and chain
order and never properties, and `live.capture` recorded none, so a compiled
rig whose send never reached its return passed `verify` with the monitors
silent. #78's description said the slow test read each send's destination
back; it proved only that the config loaded. `capture` now records each
processor's properties through elkpy's property calls, `diff_state` compares
them, and a rig that could not be asked is reported as unchecked rather than
passed over. The slow test in test_rigfile.py now checks what it said it did.
*(2026-10-31)*

**The rig agent exists (#29, first slice).** `sushi-rig agent` serves the
lifecycle and the two readings over HTTP on localhost: `/health`, `/rig`
(`status` as data), `/doctor` (its checks as data), and `POST /rig/up`, `down`,
`restart`. Two refactors fell out of it, both pure: `rig.describe_rig` is what
`status` prints and the agent serves, one answer with two readers; and the
body of the `doctor` command moved to `doctor.run`, which returns the checks
the command prints. The lifecycle commands run as the CLI in a child process
rather than in the agent: `up` forks the supervisor, and a fork from a
multi-threaded process (an event loop plus its executor) inherits whatever
locks another thread held, which Python itself warns about. The honest
consequence is that the supervisor is still the one `up` detaches, not the
agent; the agent becoming the supervisor and a service is the next slice. One
lifecycle command at a time, `409 busy` otherwise; a command the CLI refuses
is `409` with its words, and one the agent gave up waiting for is `504` with
the rig as it stands, since killing `up` does not stop the supervisor it
detached; every request argument is checked before anything runs (a config
name and an amp model are file names, never paths); the real agent was run against this container
(no rig, no PipeWire) and every route answered as the tests say. *(2026-10-31)*


**A take carries the v2 rig it was compiled from and the library commit.**
config.json is what ran; rig.yaml, copied in beside it when the config came
from a v2 rig, is what was meant, and `library` in take.yaml is the commit
the checkout (the library, until #27) was at and whether it was dirty. Written
as null when there is nothing to say, so a take from before these fields and a
take from a v1 config read the same. `take check` finds a rig file that went
missing or is not a rig; it does not compile it, since that would make the
check need the plugins. Nothing builds a `TakePlan` yet outside the tests
(the record bar waits on the capture engine), so these are fields on the plan
for the engine's caller to fill from `resolve_rig_yaml` and `library_state`.
*(2026-10-31)*

**`verify --quick` names a mistyped property on a send or return.** Follow-up
from #88's review: `check_names` covered parameters only, and Sushi refuses a
config whose `initial_state` names a property the plugin lacks with exit 7
and no name. `--dump-plugins` lists parameters and never properties (checked
against the captured dump), so an LV2 plugin's properties can only be checked
live, which `diff_state` does. The internal plugins the compiler writes are
different: a send accepts `destination_name` and a return accepts nothing,
from Sushi 1.3.0's source (`src/plugins/send_plugin.cpp` registers the one,
`return_plugin.cpp` none), so those are checked offline with the usual near
miss, and a destination that names no return in the config is caught too,
which the live check cannot see: the rig echoes back whatever string was
set. A config `--quick` finds fault with is no longer run for the deep check,
which used to lose the names behind Sushi's exit 7. *(2026-10-31)*
from Sushi 1.3.0's source, so those are checked offline with the usual near
miss. *(2026-10-31)*
**A rig file keeps its comments when the tool rewrites it.** Phase 2 decided
that v2 rig files are written with ruamel.yaml, not PyYAML, because `save` will
rewrite a rig file's settings after a capture and `config/rigs/guitar_vocal.yaml`
is a third comment: PyYAML drops every one on a dump, and the reasons a chain is
the way it is would go with them. `rigfile.write_rig` loads the file
round-trip, updates it in place to hold the rig, and dumps it back, so an
unchanged rig is a byte-identical file; a file that does not exist is written
fresh in the layout `convert` always used. Two things found doing it: ruamel
keeps the comment lines between two entries on the entry *before* them, so a
plain delete or insert hands the next entry's comments to the wrong one
(`yamlmerge.py` moves them), and it drops a comment line above a flow-style
entry that has a trailing comment of its own even with no change at all, which
`write_rig` refuses with the comment named rather than lose. Rig files are still
read with PyYAML (YAML 1.1), so what ruamel writes is read back with it and
compared before the file is replaced; strings like `on` and floats like `1e-05`
are written so PyYAML reads them as they were. Review added the refusals: a
file whose layout ruamel cannot reproduce exactly (a hand-wrapped flow entry,
mixed indents) is not rewritten, since an update would re-lay-out lines nobody
touched; an update that leaves a comment written twice or lost, other than with
a removed entry, is not written; and ruamel.yaml is pinned to 0.19 with a test
that asserts the comment slots `yamlmerge.py` relies on. *(2026-10-31)*

**`up --rig` runs a rig of channels, with its own patchbay.** #30's last slice,
first half, unblocked by the hearing on 2026-11-01. The rig is compiled by
`emit_rig` into the runtime directory with `_meta.source` set, so SAVE's
source resolution works and nothing generated lands in `config/`. The patchbay
comes from the rig and the machine file through `patchbay_for`, which
`patchbay generate` now also uses, so the two cannot wire a channel
differently; the amp's patchbay is rewired from that one rather than the
committed file. Why not the committed patchbay: read off the files that night,
on `guitar_vocal` it would feed the guitar into input 1, the vocal channel
under v2, and wire the microphone to inputs 2/3, which the rig does not read,
with every process healthy. A rig whose channels cannot be wired (no machine
file, a port the live graph lacks) is refused rather than brought up
half-wired. Opt-in behind `--rig` while a v1 config of the same name exists;
`restart` keeps the kind and `status` names the file. Not yet: SAVE on a v2
rig, a post-start check that each channel's source reached its input, and the
agent's `rig` flag. *(2026-11-01)*

**Four small fixes from running the agent on the rig machine.** (1) `POST
/rig/up` with no `config_name` is a 400 ("config_name is required: the name of a
file in config/") instead of defaulting to electric_board, so a stray empty
request against an idle agent starts nothing. (2) A successful lifecycle command
clears `/health`'s `last_error`; before, one refused request was reported by a
healthy agent forever. (3) The agent prints "sushi-rig agent stopping" on
SIGTERM/SIGINT, with whether a lifecycle command was running, so a handled stop
can be told from a kill. (4) `PATCHBAY_SETTLE` is 10 s, not 3: fmit's ALSA
capture node took longer than 3 s to appear on a cold start, so `up` warned of a
missing tuner node that was only late. The wait already polled every 0.25 s and
returns as soon as the node is wired, so the common case is no slower.
*(2026-11-01)*

**`up` checks that every link in its patchbay was made.** Until now only the
tuner's input was checked after start; a channel whose source never reached
it came up with every process healthy and no sound, which is what the
committed patchbay would have done to a v2 guitar_vocal (read off the files
on 2026-11-01). The supervisor now reads the patchbay qpwgraph was started
with, maps each alias to the name `pw-link` lists it under (through pw-dump's
`port.alias` and `node.name`, since the two tools name a port differently),
waits the settle for the links to appear, and reports every link not made as
one loud warning naming the pairs. A graph it cannot ask is said to be
unchecked, never passed over, and nothing here can take a playing rig down.
The tuner's own check is folded into this one, since its tap is a link like
any other; a running tuner the patchbay never taps gets its own warning. A
link to a child that is not running (`--no-tuner`) is not waited for, the
alias map is re-read on every poll so a node that registers late is not
reported unmade for ever, and a `pw-link` that fails is unreadable, never
"nothing is linked". *(2026-11-01)*

**A reordered chain keeps each plugin's comments with it.** `yamlmerge` matched a
chain by name only while its order held; once two plugins swapped it fell back
to matching by position, so a comment stayed at its line and ended up beside
the other plugin (`comp  # squash first` came out on drive, reproduced by a
reviewer on 2026-11-01), which the player's SAVE would now do every time the
panel reorders a chain. A reorder is now a move: each plugin takes the comment
lines above it, what is inside it and its trailing comment, while a heading a
blank line sets apart at the top, and what follows the last entry, stay at
their positions. A plugin renamed in the same update
(or beside an insertion or a removal) is still the same plugin when its
`uri` is unique (a same name wins over a same uri). The comments directly above
a first entry that goes with the reorder go with it. It refuses, naming the
entry, a list whose comments sit in a slot it does not read. A comment after a
`|` or `>` scalar is read correctly now (ruamel.yaml stores it as the scalar's
trailing comment, which silently misattached it on remove and insert too), as is
one under a key that has a comment of its own. A blank line goes with the entry
below it. The comment count and the read-back still run after a move. *(2026-11-01)*

**SAVE on a rig of channels writes the rig file, with its comments.** The
other half of #30's last slice. `rigfile.fold_state` is the decision: the
captured order of a track's processors becomes the chain's order, each
plugin's captured bypass, program and parameters land on its entry, a program
with no parameters drops the previous program's, properties are never
written, and a capture naming a processor the rig lacks is refused as a
capture of a different rig. `save.save_rig` captures, folds, sets the amp as
the listener last sent it, and writes through `write_rig`, so the file is
updated in place and the player's comments survive; a new name is a new
file, and there is no archive because the file is in git. The listener tells
the two kinds of source apart by their `kind`, saves into `config/rigs/`,
and checks the save by compiling it beside the state file rather than into
`config/`. `up --rig` hands the rig file to the listener; a v1 run whose
source resolves to a rig of channels keeps SAVE off and says to use `--rig`,
since saving the rig would leave the v1 config behind. Not folded, and said in
the docstring: a channel's strip (held at unity) and the sends' gains, where
a channel's level in the mix lives (#18); a send gain moved live is lost at
save until the file can hold it. Found by review before merging: captured
values are rounded as `emit` rounds them, since a capture's float32 noise
would rewrite every parameter line on every save; `bypassed: false` is
written only where the file said true; a name that already belongs to
another rig file is refused rather than updated into this rig; a run without
the amp leaves the file's amp alone; and the save check compiles into a
scratch directory, not over the running rig's compiled config. The one thing
that stayed open, a per-plugin comment staying at its line when a chain was
reordered from the panel, is closed by the yamlmerge entry above: a
reordered chain now moves each entry with its comments. *(2026-11-01)*

**A channel's level in the mix is `level:` on the channel, in dB.** The #18
answer, made concrete: a strip acts after the send and changes the stem, so
the strip stays at unity and the level is the send's gain, which Sushi 1.3.0
holds normalised over -120 to +24 dB (`send_plugin.cpp`; unity is 120/144,
the 0.833333 every v1 track carries). A channel without a level compiles
exactly as before, so no existing config or null-test reference changes. SAVE
folds a send gain moved live back into the file as dB to a thousandth, below
anything audible and above a float32 capture's noise. This is what the
expression pedal's blend will drive: one CC, two channels' levels, opposite
directions (#34). *(2026-11-02)*

**A rig carries its MIDI map, compiled to Sushi's own mappings (#34).** The
machine file gains `controllers`, each control named and described as what it
sends (`cc` or `note`, the port as PipeWire lists it, the channel as Sushi
counts it or `all`); the rig's `midi:` names a controller and binds its
controls. Blend, parameter and mute compile into `cc_mappings`, verified
against 1.3.0's `json_configurator.cpp` and `midi_dispatcher.cpp`: a CC drives
a parameter as `min + (max - min) * value / 127` in its normalised domain, a
reversed range inverts, a track's `mute` is a parameter, and any string for
the channel is omni. A blend is two mappings on the two channels' sends, each
from its channel's own level down to silence, so the mix is respected. A
note cannot sweep and is refused for one; bypass and Program Change rig
switching are returned for the agent, which Sushi cannot do natively. The
spec still compiles for routing without the controller (the patchbay, the
probes, SAVE's source check need no pedals), but a config does not: a rig
running without its pedals would be silent degradation. The MPD218 is
recorded as this machine's development controller with the facts measured on
2026-11-01. Two hypotheses for the rig session: whether Sushi counts MIDI
channels from 0 (the file passes the number through unchanged), and the name
PipeWire gives Sushi's MIDI input, which the patchbay will need to link the
pedal; a slow test loads a mapped rig in the container's Sushi to settle
what `--dummy` accepts. *(2026-11-02)*

**The MIDI map's follow-ups from review (#103).** `host.midi_inputs` is checked
in `check_rig`, which `compile_rig` runs, as a whole number of 0 or more (an
empty value is none given, as it always was), so a stray string is a named
problem, from a file or a Rig built in code, and not an `int()` traceback from
the compiler. A
machine file whose controller has two controls sending the same cc, or the same
note, is refused naming both, since a rig binding both would fire two mappings
from one pedal; a cc and a note of one number are different messages and stay
allowed. The agent's bindings are `fixed["agent"]`, a key of the compiled state
beside `processors`, no longer a pseudo-processor in that map that two
functions had to pop back out; the config's `_midi_agent` key is unchanged.
The three places that resolved a rig's controller (`up --rig`, `emit`, the
listener's save check) go through one `machine.rig_controller`, which takes a
loaded machine, a path, or nothing for this host's; a loaded `MachineSpec`
remembers the file it came from (`source`) for its messages, and `prepare_rig`
loads the machine file once, passing the loaded spec on. The state
file now records the machine file a rig run was compiled against (`machine`,
as an absolute path, since the listener reads it from another directory;
`status` and the agent's `/rig` show it for a rig run), and
the listener's save check reads it back, so SAVE compiles against the file the
running rig used and not this host's default. `up` has no `--machine` flag, so
today the two are the same file; the record is what keeps them so when it gains
one. A state file from before this change has no `machine` and falls back to the
default. Not run live: the recorded path is tested through the state file and
`up`'s hand-off to the supervisor, not through a real supervisor. The other write path to the blend hazard is closed too:
`merged_state` ignores a captured `gain` on the send of a channel a blend
drives, so `emit --state` with the pedal at toe no longer brings the rig up
with a channel silent; the channel's `level` holds, and `fold_state` and
`merged_state` share one `blended_channels` derivation. An unblended channel's
captured gain still merges. *(2026-11-02)*

**The capture engine is in the tool, with a check for silence that arrives as
data.** #53's engine and #81's silent-block check, moved out of the spike into
`capture.py`. A Python JACK callback is the engine, not a stopgap: the three
rig runs of 31 Oct 2026 (`capture-*.json`) had 0 xruns and 0 lost frames at
quantum 256 idle (p99.9 862 us of 5333), 256 under 16 busy processes (293 us),
and 128 idle (889 us of 2667), and the callback was faster under load than
idle. The module registers one input port per column of a take, refuses a
graph not running at the rate and quantum the take was planned for, refuses a
source port that is not in the graph (naming ports that are), links, then reads
the links back and refuses any port fed by more than its one source, since a
second link would be summed in. The spike's counter source is now a test
fixture. The silent-block check is in the recorder, where every engine's blocks
pass: a block of exact zeros on a column that carried signal in the block
before is counted per column, and `take.yaml` carries it under
`capture.silent_blocks` with the time of the first; `take check` names the stem
and the port. That is the shape of the one thing the runs found: in the 256
idle run three of six ports delivered 256 zeros at 207.6 s, in one of two
identical 600 s runs, with every counter green; the read-back called it 257
jumps and the results file showed it was silence in place. Cause not found.
The check is evidence, not a verdict: a noise gate looks the same, and a port
that never carried signal is not counted, since "went silent" needs a before
(a port that cannot be linked is refused at start instead). It costs about 9 us
a 256 by six block, measured on a development machine, not the rig. Two things
the spike did silently are now counted: it skipped any block whose size was not
the quantum, leaving the take short with nothing saying so (blocks of another
size are now recorded and counted), and an exception in the callback would have
made JACK drop the client and end the capture (it is now held and reported).
Take format: `capture` gains `silent_blocks` (always present, `{}` when watched
and clean, so a take from before the watch differs from a clean one) and
`engine` (the engine's account: xruns, block size changes, skipped frames,
slowest callback against its budget); both additive, so the schema version
stays 1, and `Engine.stop` may return that account. JACK-Client is the
`[capture]` extra, imported only inside `load_jack`, because `import jack` fails
with `OSError` where libjack is absent and every pure part would then be
untestable; `ci.yml` installs libjack and the extra, the container image
already had libjack and now has the extra, and the pure tests run with neither
numpy nor jack importable. The one JACK test checks that the names the engine
calls exist in JACK-Client 0.5.7; the no-server path through `Client(...)` ran
for real, nothing else did. Found while reading: the 1 Nov hear-v2 results do
not mention the capture runs; they are in the 31 Oct file, and so are dated
here. **Not run: the engine against a live PipeWire.** Untested are the order
of activate and connect, the port names PipeWire gives the iD14 and Sushi
through `pw-jack`, that a stereo stem's ports are the consecutive numbers from
the one named (true of Sushi's outputs in `patchbay.py`, an assumption for
anything else), that the listener can run under `pw-jack`, and that a take's
silent blocks line up with what is heard. The listener does not construct an
engine yet, because the ports a take records follow from the machine file and
the rig. Found by review the same day, and fixed: the engine read the graph's
quantum with an activation and a half-second wait on every `start`, on what
will be the listener's one OSC thread, so every RECORD would have stalled the
panel; it is now read once per engine (`prepare`, to be called where a pause is
harmless), and a quantum that changes later shows in the take's `engine`
account instead of being refused up front. The link read-back ran the instant
after `connect`, which under pipewire-jack may be before the client sees its
own link; it now retries for up to half a second, and whether the read is
synchronous there is still unverified. A `push` that raised after the ring had
kept the block was counted as skipped frames, telling the take they were
missing from stems that hold them; a raise in the push is now `push_errors`
and claims no frames. A refused start no longer returns the previous take's
account from `stop`; the account of an engine that failed to start is now kept
under `capture.engine`. (A take that never got a recorder was first
given `silent_blocks: {}` as well; a second review pointed out that `{}` means
watched and found clean, so it now carries no key, and absent reads as "nobody
watched": a take from before the watch, or one whose recorder never started.) The JACK test module skipped on a missing
package but errored at collection on a missing libjack (`importorskip` catches
only `ImportError`); it skips for both, and CI, which has both, still runs it.
The flow of calls in `CaptureEngine` is now tested against a hand-written
stand-in for JACK, which proves its own decisions (what it calls, how often,
what it does when a read is empty) and nothing about JACK itself. A second review found nine
more, all fixed. The start sequence activated the client, and so ran the
process callback, before any link existed, pushing zeros into the recorder:
the take opened with silence, columns linked on different cycles sat a quantum
apart while the take declares no offset, and a refused start had already fed
the recorder. The pump is now gated until every link has been read back; the
gate also hides the block size's start-up transient (256, 1024, 256, plus the
one callback JACK makes on activation), which had been counted as a change
mid-take on clean takes, and xruns before the gate are not the take's. One
client does the whole start, reading the quantum after activation, where the
first take had opened a throwaway probe of the same name first (so two opens
and a possible `-01` rename); `prepare()` stays for a listener that wants the
answer early, on a client named `-probe`. `check_take` now reports blocks that
ran at another size than the take's quantum, which a client granted a size it
was not planned for (a stale cached read, no change event) would otherwise show
as clean. A failed start before the pump existed returned `{}`, which became
`engine: {}` in take.yaml; `stop()` returns None for no account, as the
protocol says, and the account counts every callback exception (`errors`),
keeping the first message. Engine messages name a column as the recorder does
(`guitar-dry.wav`, `guitar.wav[1]`) and the JACK test now checks the keyword and
positional names the engine calls with, not only that the names exist. Still
unverified: all of it against a live PipeWire, and in particular that
`client.blocksize` read after activation plus a fixed wait is settled, and
that a cached read stays true between takes. *(2026-11-02)*

**The agent's second slice: live operations (#29).** `/live` reads the running
rig (`live.read_rig`: `capture` and `get_live_parameter_info` on one connection,
so a client has each parameter's range) and changes it: `POST /live/parameter`,
`/live/bypass` and `/live/move`, with `GET /live/log`. A parameter is set by
processor and parameter name to a normalised 0 to 1 value, and nothing else
until the profiles bring real units. The decisions are pure and tested
directly: the shape of a request is refused before Sushi is contacted at all;
whether the rig has the processor and parameter, whether the parameter is
writable (a meter is not), and whether a name is a track where a pedal was meant
(a track's bypass cascades to everything on it) are decided from a targeted read
(`read_live_parameter`, `read_live_bypass`, `get_live_chains`: the tracks, one
processor's parameter listing and one value, never every parameter of the rig),
before anything is set; a move already at the end of its chain is
`changed: false` and never sent. Live calls are `409 busy` while a lifecycle
command runs, checked when the request gets its turn, but do not take its lock,
and are serialised among themselves so each logged `previous` is the value that
change replaced. A rig not up is `503`; Sushi gone, refusing or not confirming
is `502` with the reason, and **not logged**; elkpy missing is `500`. All but
the `503` are remembered in `last_error` until a live change next works. Each
confirmed change is appended to an in-memory log (`at`, `op`, `args`,
`previous`; last 500, newest last): the source undo will use, not built yet, and
lost when the agent stops. Found on the way and fixed after review:
`live._wait` turned a Sushi error or silence into a stderr warning, so the
agent answered 200 and logged a change that never happened; the setters and
`move_processor` now wait strictly and raise `LiveError` (`push` keeps the
lenient wait it was built with, since it carries on past a slow answer). And
`live._controller` called `sys.exit` when elkpy was missing, which in an executor
thread ends the event loop: it raises `ElkpyMissing` now, `cli.main` turns that
back into the same exit, and the listener reports it as it did a SystemExit.
`live.py` gained `set_live_parameter`, `set_live_bypass` and the reads above;
`capture` and `get_live_parameter_info` take an optional shared connection.
**Not run against a live Sushi:** no Sushi was available, so the elkpy calls the
new functions make (`get_parameter_value` and `get_processor_parameters` on a
chain's ids, `get_parameter_id` with `set_parameter_value`, and
`set_processor_bypass_state`) were read from elkpy 1.3.0's source, not
exercised; only the unreachable path ran for real, `capture` against a closed
port giving elkpy's `SushiUnavailableError`. Run a parameter, a bypass and a
move against `up` before relying on them. *(2026-11-02)*

**The agent's live routes, answering the second review of PR #102 (#29).** Eight
findings, behaviour changing in four places. (1) **A bound on every call to
Sushi.** elkpy's gRPC calls have no deadline, so one hung call held `_live_lock`
for ever and every later `/live` request waited behind it with no 409, 502 or
timeout. `Agent._sushi` now wraps the executor call in `asyncio.wait_for` with
`LIVE_TIMEOUT` (20 s, a guess: four times the 5 s `CONFIRM_TIMEOUT` and well
over a full read of the rig; not measured on a live Sushi); past it the lock is
released and the answer is `504` with a reason, remembered in `last_error`, and,
for a change, saying it may or may not have been applied. The stuck worker
thread cannot be cancelled and stays in its pool until Sushi answers or the
process ends; that is stated beside the constant rather than hidden, and see
the third review below for what the agent does about it. (2) **Reads no longer take the lock.** `GET /live` held `_live_lock` for
a full-rig read, so a polling panel starved fader writes; a read cannot disturb
the `previous` the lock exists to keep true, so only changes take it, and a read
keeps the busy check (409 during a lifecycle command). (3) **One connection per
request**, read and set on the same controller (the pattern `read_rig` already
used): each `SushiController` builds a dozen sub-controllers, makes an RPC and
starts a notification thread, and a request used to build two. Chosen over one
long-lived controller on the `Agent`, which would have to reconnect whenever
Sushi restarts (`up`, `down` and `restart` do that on purpose) and whose failed
reconnection would be state outliving the request that met it; reconnect
logic I could not exercise without a Sushi is not something to add on spec.
`live.py`'s reads and setters take an optional `controller=` (a context manager,
`_connection`, builds and closes one only if none is passed); the `Live` record
the agent injects now has `connect` and `disconnect` and every call takes the
connection first; a connection is not closed after a timeout (a worker is still
inside a call on it), and one that will not close is printed to stderr and
remembered, not swallowed. Using one controller from two executor threads (the
read and the set are separate hops) rests on gRPC channels and elkpy's
`run_coroutine_threadsafe` being thread-safe, as read from elkpy's source: not
run on a live Sushi. `get_live_chains` had no caller left and is gone.
(4) **A move is decided once and nothing matches text.** `live_move` read the
chains, then called `move_processor`, which walked again, planned again (its
answer could differ) and returned a sentence the route prefix-matched with
`"moved "`, so a processor found already at the end only on the second look was
a 502. Now `live.decide_move` (pure, tested) turns one walk into a `Move`
(`planned`, `unchanged`, `absent`, then `moved`), `plan_live_move` reads and
`send_live_move` sends the very command that was planned, and the route maps
the outcome: absent is 400, unchanged is `changed: false`, moved is logged. The
`503` for an unreachable Sushi is kept, because the plan is a read and the send
a change. `move_processor` and `agent.check_move`'s chain arguments are gone;
`Move.message` is the panel's line. (5) That walk is `_walk_chains`, which
`move_processor` had been duplicating by hand. (6) **The listener's move.**
Strictness made a move Sushi applied but confirmed late raise `LiveError`, which
the OSC listener reported as "move failed" without rebuilding the panel, leaving
its tab order stale with no hint. `listen.handle_move` (extracted from the
closure so it can be tested) now rebuilds the panel on a `LiveError` and says
"the move may have happened"; it does not rebuild when nothing was sent
(unchanged, absent), when elkpy is missing, or when the move failed some other
way. Chosen over a lenient move because the point of the strict wait is that
nothing says "moved" of a change Sushi did not confirm, and a rebuild reads the
truth from Sushi either way. (7) `check_bypass`'s inline list of the processors
on chains is `_on_the_rig(chains, with_tracks=False)`. (8) `_name` checks
`key not in body` before reading it. **Not run against a live Sushi:** the
timeout, the shared connection and the late-confirmed move are shown against
fakes and a stand-in controller; the only thing run for real is elkpy against a
closed port, which still gives `503` through the new connect-then-read path.
Run a parameter, a bypass, a move and a read in a loop against `up`, and a
Sushi paused with SIGSTOP, before relying on the 504.

*A third review of the same branch found six more, all in the connection and
timeout code just described.* (a) **A connection abandoned after a 504 was never
closed**, even when the stuck call later returned, so every merely slow request
leaked a controller, its notification thread and its channels. The agent now
keeps the call's future and, when it returns, closes the connection it was using
(or, where the connect itself timed out, the one it returns late), and says how
the call came back: stderr, and `last_error` (as `also` if another failure is
already there). A call that returns late without error was a change that was
applied; the message says so. (b) **`asyncio.TimeoutError` is the builtin
`TimeoutError` on 3.11+**, so a socket or gRPC deadline raised inside the call
was reported as the agent's 20 s timeout and its connection left "abandoned"
though the thread had returned. Told apart now by whether the call's future has
returned: its own error is a 502 with its type, and the connection is closed at
once. (c) **A failing close overwrote `last_error`**, hiding the real reason
for a 502 or 504 from `/health`; it is now added beside it (`also`) and only
becomes `last_error` where there was none. (d) `check_move`'s refusal names what
the rig has, like the other two, which gives `Move.chains` a reader. (e) **The
connection is made before the live lock** in the three change routes, so queued
fader writes construct their controllers while they wait and only read-and-set
is serialised; busy is checked before connecting and again under the lock, and
`previous` is unchanged. (f) **Sushi calls run in a pool of their own**
(`LIVE_WORKERS`, 8), not the loop's default executor that `/doctor` shares, which
a Sushi that never answered used up after a few 504s, after which requests
queued for a worker and were blamed on Sushi though their call never started. A
full pool is a 503 saying how many calls have not returned, and `/health` has
`agent.stuck_live_calls`. Closing a connection goes to the pool without that
count, since refusing it would leak what it was to release. The threads
themselves cannot be reclaimed (a thread inside a gRPC call with no deadline
cannot be interrupted from Python), and the interpreter waits for them at exit,
as it did before. **Still not run against a live Sushi**: the late close, the
pool and the 503 are shown against fakes, with a fake whose calls finish after
the timeout; whether elkpy's `close()` is safe once a call that was running on
it has returned is read from its source (it stops the notification loop and
joins its thread), not run.

*A fourth review found two more in the abandon bookkeeping.* A connect cancelled
in flight (the client went) was not handled like one that timed out, so the
connection it returned late was never closed: both are now. And a call that
returned in the gap between the timeout check (on the loop) and counting it as
abandoned (the done-callback that uncounts it runs in the worker thread) stayed
counted for ever, inflating `stuck_live_calls` and the count in the 503; it is
now counted first and uncounted if it has already returned. The second is shown
with a future that completes from inside the check; neither was run against a
live Sushi. *(2026-11-02)*

**A probe plays through a probe track, never beside the instrument (#81).**
*Supersedes the 2026-10-31 entry above ("selftest's probes are planned from
the rig"), which had probes add a link into the track's own input.* The rig
results of 31 Oct showed why that fails: PipeWire sums two links into one
input at unity, but Sushi 1.3.0 reads only the first 64 frames of each quantum
of a doubly-linked input, so at 256 the probe read back at a quarter of its
level, aligned and with nothing to say so, and the guitar sharing the input
would have been chopped the same way. `live_paths.py`'s own
`pipewire_sums_two_links` check reads `false` in all four committed reports for
this reason. Each probe through Sushi now drives `selftest_probe`, the track
under test with its engine numbers moved to the lowest ones no track uses and a
copy of its chain (sends and returns left off, settings read from the running
processors). For `config/rigs/guitar_vocal.yaml` that is input 2 and outputs
6/7, for `electric_board` input 1 and outputs 4/5; tests pin both, with and
without the amp, and hold every committed rig to probing no port a track uses.
Unlinking the guitar for the probe was the alternative and is rejected: qpwgraph
reconnects a missing link by itself, which would put the second link back
mid-probe without a word, and a run killed between unlink and relink leaves a
silent guitar. The copy's cost is said in the plan rather than hidden: a fault
only the running instance has, the tracks' own outputs, and the send and return
into the master (verify's, #88) are not probed, and with the master's chain
empty the monitor path is not probed twice. The amp cannot be copied — a second
Carla would pass while the running one is dead, #49's own failure — so its
probes still go into the amp the guitar plays into and carry `beside`; the "via
amp" probe links `NAM:Output` into the probe track, the shape of link seen to
survive qpwgraph on the rig. `crowded_ports` is the live check the effect runs
before playing, on both ends of the probe track — an input with a second link,
an output linked to anything but the selftest's own capture — tested against
the `pw-link -l` listing the spike captured. A
three-channel rig has no free output pair and its chains are listed as not
probed. Untested, since no PipeWire or soundcard was available: creating and
removing a track over gRPC in a running Sushi, whether a copied chain sounds as
its source does, and whether Carla reads all of a doubly-linked `NAM:Input`.
The effect itself is still unwritten; selftest.py lists what it owes the plan.
A review the same day found five things, all fixed: the live check covered the
probe track's inputs only, so an output left linked to the monitors would have
played the probe to the player (now both ends); a probe track left by a killed
run made SAVE refuse the capture as "a different rig", losing the save under
the wrong cause (`live.capture` now leaves the track out with a warning naming
it, and `selftest_probe` is a name no rig may take, so nothing real is ever
dropped); the amp-to-monitors path vanished without a word when the master's
chain was empty (now its own NOT CHECKED line); the "via amp" note blamed a lack
of free ports when the guitar track had no inputs (the two causes are now told
apart); and the probe track's routing re-parsed track entries beside
`track_route` (`patchbay.track_entries` is now the one reading of them).
A second review found four more, also fixed: a guitar with no stem whose probe
through the master had no room was still blamed on the missing stem (the amp's
note now gives the cause of the path tried last); a rig was refused over
`<send>_probe`, a name no copy is ever given, since sends and returns are not
copied; the `selftest_probe` name check existed three times, and is now one
function in spec.py, run by `RigSpec.validate` — which every path to a running
rig reaches, a v2 rig through `compile_rig` — and called by the plan for a spec
given to it unvalidated, so `check_rig` no longer has its own copy; and a probe
track's ports are worked out once when it is planned and carried on it, rather
than rebuilt from its routing at every use. The listings are unchanged.

**The agent's undo, `POST /live/undo` (#29).** The newest log entry that is not an
undo and has not been undone is put back through the calls the routes use: a
parameter to `previous`, a bypass to `previous`, a move by the opposite step. The
undo is logged as `op: "undo"` with `undoes: <index>`, `args` (`of` the op, then
what was applied) and `previous` (what it replaced), so a redo can be built from
the entry alone; the answer carries that entry, the entry `undone` and the
`state` set. **The index is a count of entries since the agent started**, not a
position, because `trim_log` drops from the front and a position would change
under the `undoes` pointing at it; the agent keeps how many it has dropped and
`GET /live/log` reports `first`. Ordinary entries keep their four keys; only
undos have `undoes`. A single pass from the newest end is enough because an undo
is always newer than its target: trimming can lose a target and keep its undo, but
never the reverse (tested with `LOG_LIMIT` lowered, which needed `_record` to read
the module's value instead of `trim_log`'s default bound at definition). **Refused
rather than guessed**, as 409 with a reason and nothing logged: nothing to undo
(empty log or only undos; answered without connecting, so no rig need be up); a
`previous` of None (Sushi would not say a bypass state); a processor the rig no
longer has; and a move whose processor is not exactly where the move left it,
checked by `chain_after_move` against the chain read now, since the panel's
listener also moves processors and is not behind the agent's lock. A refused entry
is not skipped to reach an older one. A body is 400. Same busy checks, lock,
`LIVE_TIMEOUT` and 503/502/504 mapping as the other changes. **Not done:** undoing
an undo. **Not run against a live Sushi:** the three undos are shown against the
fake `Live`, so that `set_live_parameter` takes the value back, that moving the
other way is exact on Sushi's real chain, and that the chain read for the check is
still the chain at the moment of the send (it is read under the lock, but the
listener is outside it) are unverified; try each against `up`.

*A review of the same branch found six more.* (1) **The stack could wedge.** The
newest entry being a move the panel's listener has since disturbed (it moves
processors outside the agent's lock) was refused and never skipped, and the route
took no body, so every older change was unreachable. The way out is
`{"skip": true}`, not naming an entry (a named index would let a request undo
out of order): it runs the same checks as an undo without sending, and if the
newest entry is refused records an `op: "stale"` entry with `stale: <index>` and
the reason, so the history stays honest and `pick_undo` passes over it; an entry
that can be undone is refused with `not_stale`, so a skip cannot give up on a
change that would have gone through. (2) **A parameter or bypass undo overwrote
whatever had been set meanwhile**; `check_undo_state` now refuses unless the rig
still has what the change set. The parameter comparison has a tolerance
(`PARAMETER_TOLERANCE`, 1e-4) because Sushi holds a float32 and a value read
back is not bit-equal to the one sent: a guess, not measured, and the first
thing to check on a live Sushi (too tight and every parameter undo is `stale`).
A value Sushi would not say is refused, not assumed equal. (3) **Undo no longer
duplicates the routes**: `_apply_parameter`, `_apply_bypass` and `_apply_move`
are the read-check-set of each, called by the route and by undo with an `expect`
hook (undo's staleness check, run after the existing checks and before sending)
and a `dry_run` (skip); `live_undo` dispatches on `op` once. (4) **Busy is
checked before the "nothing to undo" fast path**, which had reported an empty log
during a lifecycle command. (5) **Statuses and a `code`**: 409 `busy`,
`nothing_to_undo` and `stale` are told apart by a `code` field beside `reason`
(on the busy refusal of every live route too); a processor the rig lost is 400,
as `check_parameter` and `check_bypass` are on the other routes, where it had
been 409 here. (6) **The log limit is `Agent(log_limit=...)`** and not a module
global re-read at call time (the tests now pass it to the constructor);
`trim_log`'s default, dead since, is gone. The unreachable "not planned" branch
after `check_undo_move` is removed, replaced by a test of the fact it leaned on:
wherever a one-step move was possible, its opposite from the result is possible
and restores the chain. Everything here is shown against the fake `Live` only.
*(2026-11-02)*

**The agent serves the pedals Sushi cannot: bypass and rig switching (#34, #93).**
When the running rig's compiled config has `_midi_agent`, the agent opens the
controller's port itself and serves it (`midi_listener.py`, wired in a block at
the end of `Agent`). A pad's note on toggles its plugin's bypass through the
calls `POST /live/bypass` makes (one connection, the live lock, the same read
and check), a CC on a bypass is a switch (the effect on at 64 and above,
bypassed below, acting only when it crosses; the first value heard counts as a
crossing), a pad on a mute toggles the track's `mute` parameter, and a Program
Change selects program *n* = the *n*th rig of `config/rigs/*.yaml` sorted by
file name, brought up by `down` then `up --rig` through the same
`_run_lifecycle` a request uses (the lifecycle route was refactored onto it),
with the options `restart_arguments` reads from the state file less the amp
model override. A Program Change for the rig already playing does nothing; one
past the last rig is refused and said. `GET /rig` lists the order as `programs`
while the rig switches by them. Each change is in the live log with `source:
"midi"` and `control`; a switch is logged as op `rig`, which undo will have to
refuse or handle. The decisions are pure and tested for every shape
(`decode`, `parse_bindings`, `dispatch`, `next_bypass`, `next_mute`,
`program_order`, `find_port`, `plan_for`); aftertouch, releases and unbound
messages do nothing. The listener is a thread that opens, reads and closes the
port and hands messages to the loop; it starts with `up` (and at the agent's
start, for a rig already up) and stops before `down`, `restart` and a switch, and
a generation number drops anything it handed over that was not yet acted on.
A port that will not open, or dies, is a named problem in `/health`'s
`agent.midi` (port, controller, what ALSA lists) and is not retried until the
next `up` or `restart`; MIDI failures never reach `last_error` except a switch's
lifecycle failure, which is one. The library is **alsa-midi** (new `midi` extra,
in both CI installs, with `libasound2t64` on the runner): it reads the ALSA
sequencer the machine file's port names come from, by those names, and has
wheels for CPython 3.10 to 3.14; mido's python-rtmidi had none past 3.12 at
1.5.8. Channels are 0-based in the agent's listener, as ALSA and `aseqdump` give
them. What libasound's decoder makes of each MPD218 event is checked against
`decode` with the real library (test_midi_alsa.py); the wiring is tested with a
fake port and the fake Sushi. **Nothing has been heard from a real pedal**:
`AlsaPort` has never opened a sequencer (none in CI or here), so the port name
as the sequencer gives it, the channel the pedal sends on, a footswitch's CC
and polarity, hearing the pedal alongside PipeWire's and Sushi's own
subscriptions, and the unplug detection (system announcements) are for the rig
session. Not done here: learn mode, a diff-based switch, the patchbay link from
the controller to Sushi's MIDI input, and noticing a rig brought up from the
CLI while the agent is already running. *(2026-11-02)*

**The agent's pedals, answering review of the branch (#34, #93).** Seven
findings. (1) **Undo stopped at a rig switch.** With `/live/undo` in (#107), an
`op: "rig"` entry answered 400, and a skip then undid the previous rig's
changes against the rig now running, whose processors can share their names.
`pick_undo` treats a switch as a barrier (`UndoBarrier`): nothing before it is
undone, skip included, and the answer is 409 `nothing_to_undo` saying a rig
switch is in the way; changes after it undo as before. (2) **A failed switch
left no rig and no pedals.** The rig switched to is now checked to compile
first (`midi_listener.rig_problem`: load, machine file, controller, compile and
emit, with no pw-dump and no Sushi), and refused with the running rig untouched
and the reason in `last_error`; and if its `up` fails anyway, `_run_lifecycle`
runs a fallback, the previous rig's `up` with the same options, and says which
in the reason. (3) **`midi_release` cancels and awaits the actions first, then
stops the listener**, and `_midi_sync` does nothing once released, so a switch
cancelled mid-`up` no longer opens the port again from its finally. (4) **A CC
switch's state is committed when its action went through** (or Sushi was
already there), not when it was decided, so a dropped or failed crossing is
played again by the next value on that side. (5) **Bindings on overlapping
channels clash**: note 36 on "all" and on channel 1 are refused, since
`dispatch` would only ever serve the first. (6) **`up` stops the listener too**,
so one still following a rig that died outside the agent cannot act on the rig
coming up. (7) **The program order is read off the loop**: a Program Change is
decided in its task with the folder listed in a thread, and `/rig` lists it in
one. Each is tested; still nothing heard from a real pedal, and the compile
check cannot see what only `up` finds (the live graph, Sushi loading the rig),
which is what the fallback is for. *(2026-11-02)*

**The library and live chain edits (#32).** `GET /library`, `POST /live/add`
and `POST /live/remove` on the agent, for S3 of the UX story: pick a plugin
from the library, add it to a chain, drag it into place (`/live/move`, already
there), take one out. **The library** (`library.py`) is every URI in
`plugin-manifest.txt`, in its order, with a name, the port count, the bundle,
whether a profile exists and the profile's groups; built on first use and kept
for the agent's life; read from `plugins/` only, never the system's LV2 paths.
lilv is not on every machine the agent runs on, so the bundles' Turtle is read
directly: `parse_turtle` is enough of Turtle 1.1 for LV2 bundles, and a bundle
is read as lilv reads it for these facts (`manifest.ttl`, then the
`rdfs:seeAlso` data files of what it declares `a lv2:Plugin`; the plugin's own
`doap:name`, since a file often names its project too: gxts9's says
"Gxts9sim"). **Checked against lilv**: Ubuntu 24.04's packages for the
manifest's plugins (guitarix-lv2, mda-lv2, rubberband-lv2, x42-plugins,
dpf-plugins-lv2, swh-lv2, zynaddsubfx-lv2, ardour-lv2-plugins) were extracted to
a scratch folder, `sushi-rig plugins assemble` built a `plugins/` from them (54
of 55 URIs; the amp is not packaged, and was waived), and lilv 0.24.22, loaded
from the extracted .debs rather than installed, agreed on every name and port
count. That comparison is now a test, which runs where lilv and `plugins/` are
both present (the container) and skips here. The fixtures are the captured
`.ttl` files of three of those bundles, `mda.lv2` cut down to one data file and
saying so. A name that cannot be read falls back to a profile's restated name,
then the URI's last segment, marked (`name_from`) with a `note`. The amp is
listed `addable: false`: it runs in Carla because Sushi cannot set its model,
and on a Sushi chain it would pass audio with none. **An add** is checked for
shape and against the manifest (400, Sushi untouched), then against a walk of
the chains under the live lock (409 for a track the rig lacks, a name it
already has anywhere, an `after` not on that track, or `after` the send). With
no `name` it is named from the plugin (`derive_name`, to `save.NAME_PATTERN`);
with no `after` it goes in front of the channel's send, never behind it, since
the send carries the channel to the master. **A remove** is 409 for a track, a
send or return (known by name where the compiler puts them and by uid where
Sushi reports one) or what the rig lacks. Its plugin class comes from Sushi's
saved session, the one place the gRPC API names the plugin a processor is
(`ProcessorInfo` has no URI); a remove Sushi cannot name is refused (502)
rather than made unundoable. Each edit is sent as decided, confirmed by reading
the chain back, and logged only if the read-back matches (502 and not logged
otherwise): `add` with the name used and the chain before, `remove` with the
chain before and the plugin's `uri`, `uid` and `type`, so an undo can re-add it,
at its defaults, since parameter values are not recorded. Routes, decisions and
tests are in sections of their own (`test_agent_edits.py`) to keep the merge
with `/live/undo` small; the log format is unchanged. Found on the way: lilv's
Python collection iterator has no `__iter__`, so on Python 3.13 a comprehension
over `world.get_all_plugins()` fails where a `for` loop works. **Not run against
a live Sushi:** `create_processor_on_track(name, uid, path, processor_type,
track_id, before_processor, add_to_back)`, `delete_processor_from_track(processor,
track)` and `session.get_session()` (SaveSession) are read from elkpy 1.3.0's
source, and the tests bind the calls to those signatures; whether Sushi 1.3.0
places a processor as `before_processor` says, shows it in the chain read
straight after confirming, and reports an LV2 plugin's URI in the session's
`PluginClass.path` is not known. Add, move and remove on a rig that is `up`, and
read `/live` after each, before relying on them. Not done from #32 yet: the mute
ramp around an edit and the CPU budget check before an insert. *(2026-11-02)*
*A review of the branch found nine more, seven in the Turtle reader.* (1)
**Blank nodes from two files of a bundle were the same nodes**: each parse
numbered its anonymous nodes from one, so a plugin with two anonymous ports in
each of two data files had two; each file's blank nodes now carry a prefix of
their own (`parse_turtle(blank_prefix=)`). (2) **Tokenising was quadratic**,
counting the line from the start for every token (131 KB took a second, under
the library's lock); the line is now counted as the text is consumed, and a
megabyte with a thousand plugins reads in about a second. (3) A relative
plugins folder crashed the build in `Path.as_uri` (a 500); bundles are resolved
first. (4) A manifest that is not UTF-8 escaped as a 500; it is a
`LibraryError` that names the file. (5) **An add knew the send by name only**,
while a remove also knew it by uid, so an add on a rig whose send had another
name went in behind it, read back as asked, and was logged and inaudible. One
rule now, `live.protected_processor`, by uid and by name, serves the add, the
remove and the move: the walk an add decides on and a move plans on reads the
uids from Sushi's saved session (`read_live_chains(uids=True)`,
`plan_live_move(uids=True)`), and `decide_move` has an outcome `protected` for
a move of a send or return or a swap with one, which `/live/move` refuses (400,
as its other refusals) and sends nothing. That closes the move behind the send
reported above. The panel's listener plans its moves without the session read
and keeps the name rule alone, so a renamed send can still be passed there. The
cost: the agent's add and move now also depend on SaveSession, which is
unverified against Sushi 1.3.0; if it is not answered they fail loudly (502),
and do not fall back to names. (6) A bundle folder with no `manifest.ttl` was
skipped silently, its plugins then "not found in plugins/"; it is a problem
naming the folder. (7) The remove's read-back took `["chains"]` directly, a
`KeyError` 500 for a walk without them; `_confirm` is the one accessor and
returns the chains it confirmed, a 502 otherwise. (8) An unknown escape's
`TurtleError` had no line; it has. (9) `plugins_described` scanned every triple
three times per plugin; it indexes once per bundle. Every name and port count
still agrees with lilv on the assembled `plugins/` (rerun). *(2026-11-02)*

**The record bar records a `--rig` run (#57).** The listener now builds its
session at start (`transport.record_session`) instead of always running
`NoEngine`: a `TakeSession` over a `capture.CaptureEngine` when the run can be
recorded, and otherwise a `NoEngine` whose message names the reason, printed in
the listener's log at start and shown on the panel at the first press.
**Which ports a take records** (`transport.rig_stems`, decided in its module
docstring): for a rig of channels, in the rig's order, each channel's stem (its
track's own output, engine bus 1 + index, which the patchbay links to nothing,
so it is the channel alone, after its chain and before its level), its dry tap
(the machine file's port(s) for its input role: the physical input, because with
the amp running Sushi's input is the amp's output), and then the master
(`sushi:audio_output_0`/`_1`, the only place the mix and the master chain are).
guitar_vocal on this machine is eight columns: `sushi:audio_output_2`/`_3`,
`Audient iD14:capture_AUX0`, `_4`/`_5`, `capture_AUX1`, `_0`/`_1`. Sushi's
ports are spelt by `patchbay.sushi_ports`, which selftest's probes now share
rather than keeping their own copy, from `track_route`; the inputs by
`MachineSpec.role_ports`. A two-port stem must be two consecutively numbered
ports, since that is all `capture.numbered_ports` links; anything else is
refused. The rate is the compiled config's `host_config.samplerate`, the quantum
`rig.QUANTUM`; the take carries the config Sushi loaded, read at start, with the
amp as the listener last sent it (`TakeSession.amend_config`, set by `serve`,
the rule SAVE uses), `rig.yaml` as read at start, and `library_state`.
Parameters moved since `up` are not in the take's config: a take does not
capture Sushi's state as SAVE does. **Each fallback, as the panel words it
after "recording is not available:"**: JACK-Client or libjack missing
(`CaptureUnavailable`'s own sentence, with the pip extra or the package);
no `--rig`; a rig.yaml of tracks (v1), which gets no plan because the routing
that ships sums its tracks into the monitor bus ("run it with `sushi-rig up
--rig <name>`"); no `--panel-config`; a config with no sample rate; a machine
file that cannot be read or does not validate; any problem in the plan (an
input role the machine file lacks, a channel whose width does not match its
role's ports, ports not consecutively numbered, two stems on one port); an
engine that cannot be made; and anything unexpected, all prefixed "no take can
be planned for this run:" where the plan is the cause. `NoEngine` takes a
`reason`; with none it says what it said before. **`up` changes:** the listener
starts under `pw-jack` with `PIPEWIRE_QUANTUM` at the rig's quantum, as Sushi
and the amp do, because the capture engine is a JACK client; and it is given
`--machine`, the file the rig was compiled against, since the state file that
records it is written after the children start. `listen` gains `--machine` and
`--takes-dir`. `CaptureEngine.prepare` is not called at start: the listener
starts before Sushi, so the quantum read then may not be the one Sushi holds;
the first RECORD reads it, half a second once. Tested without JACK or PipeWire
(`test_record_session.py`): the plans for a two-channel rig and guitar_vocal,
that no channel stem is on a port the patchbay links, each fallback's sentence,
that `sushi-rig listen` hands `serve` a `TakeSession` with the engine stood in,
the amp hook, `up`'s listener command, and a whole take through the planned
stems (real recorder, engine stood in) that `take check` passes. **NOT
VERIFIED: no take has been recorded this way.** Nothing ran against a live
PipeWire. Unknown: whether the machine file's port names (as qpwgraph shows
them) are what a JACK client sees through `pw-jack`; whether eight columns keep
up as the spike's six did; whether an output the patchbay leaves unlinked
carries its signal to a capture client; whether `pw-jack` in front of the
listener changes anything else about it. **The check, on the rig:** `sushi-rig
up --rig guitar_vocal`, confirm the listener's log says "RECORD records ...",
press RECORD, play both inputs for ten seconds, press STOP, then `sushi-rig take
check ~/sushi-rig-takes/<name>`, and listen to each stem alone: the guitar stem
must hold no vocal, the dry taps no effects, and the master both. Record the
result here either way. *(2026-11-02)*

*A review of the same branch found nine more.* (1) **Two channels on one input
were refused**, since both dry taps landed on one port; a blend of two chains on
one guitar is a supported rig. They now share one dry tap, recorded once and
named for the role (`guitar-in-dry.wav`), and `take.check_channels` accepts a
dry stem named for one of the take's rig's inputs, at start and in `take check`.
(2) The "RECORD records ..." line went to block-buffered stdout, which the
SIGTERM from `down` could lose; it goes to stderr. (3) The listener's
`PIPEWIRE_QUANTUM` hard-coded 48000 while the plan read the config's rate. The
rate is fixed at 48000 for Sushi too, so it is `rig.RATE` in all three
`env_set`s, and a config at another rate is refused when the plan is made
rather than by the engine at every RECORD. (4) A failure in the amp hook
escaped as "unexpected error"; it is now "cannot record <name>: the config it
would carry could not be made (...)", before anything is written. (5) The rig
file and `library_state` were read once at listener start, so takes after a
SAVE or a commit recorded stale provenance; `TakePlan` carries `rig_path` and
`library_root`, read at each RECORD. (6) `NoEngine`'s default says no take was
planned for this run. (7) The amp rule lived in `serve` as an isinstance patch;
`record_session` now builds every `TakeSession` with it, over the dict the
listener updates in place (`serve` no longer copies `amp_parameters`). (8)
probes call `sushi_ports` directly. (9) The stem outputs are read off the
tracks of the config Sushi loaded, not a fresh compile of the rig file, so they
are the ports running; a channel the loaded config lacks is refused with "the
rig file has changed since `up`, so restart the rig". The channels and their
input roles still come from the rig file, read at listener start: the config
does not say which role a track plays from. Still NOT VERIFIED on the rig; the
check above stands, with a blend rig added if one is to hand. *(2026-11-02)*

**Switching rigs live by diff (#93).** `POST /rig/switch {"config_name"}`, and
the Program Change switch, which now takes the same path, turn the running rig
into another rig of `config/rigs/` through the live operations instead of
restarting Sushi, where the two allow it. `rigfile.diff(running, next, live=None)`
is the decision, pure: two compiled configs in, a `SwitchPlan` of live steps
out (each step's `args` the body of the route that makes it), or `NeedsRestart`
with every reason by code (`rigfile.RESTART_REASONS`, and the agent's
`SWITCH_RESTART_REASONS`). **The order, and why it is safe:** bypass on, for
pedals the next rig has off, before anything else changes; removes, since
Sushi's processor names are one namespace and a replacement, or a processor
changing tracks, can be created only once the old one is gone; moves, of
survivors only, by neighbour swaps that are each an out-of-order pair, so the
fewest possible, and never of a send or return, which are last and first in
every compiled chain; adds, each chain from its end, each in front of what
follows it in the next rig, which by then is there, so nothing needs moving
after and nothing goes behind a send, each bypassed as soon as it is added so
it is not heard at the plugin's defaults; parameters, once every processor
exists; bypass off last, so a pedal comes in with its settings. A survivor is
a processor of the same name, track and plugin; one whose next state is not
reachable by setting values (the next rig leaves at its default a parameter,
program or property the running rig set) is **replaced**, since a fresh plugin
is the only way to its defaults; the strips and sends, whose defaults are known,
are set back to them instead. **Every restart reason:** `unreadable` (a config
that is not a compiled rig); `host` (the host config); `midi` (Sushi's midi
section, `cc_mappings` above all, loaded only with the config); `config_section`
(any other section, unknown ones refused rather than assumed harmless);
`amp` (Carla's, model or settings); `wiring` and `wiring_unknown` (a channel's
input or the master's output on another role, which only the patchbay wires:
compiled configs now carry `_wiring`, each track's roles, and one compiled
before this has none, so the first switch from it restarts); `track_added`,
`track_removed`, `track_order`, `track` (channels, inputs, outputs);
`protected` (a send or return to add, remove or replace); `plugin_type` (an
add that is not LV2, the only kind `/live/add` makes); `program` and
`properties` (nothing live sets one); `parameter_default` (a parameter of the
compiler's own whose default is not known); `midi_target` (a processor a
cc_mapping drives would be replaced); `drifted` (the reading's chains are not
the running config's); and from the agent `panel` (the panel and its SAVE
listener were started for the rig being left: switched live, SAVE would write
the next rig into the previous rig's file), `amp_override` (`--amp-model`
belonged to the rig being left), `failed` (a step failed part-way) and
`unverified` (the read-back is not the next rig). The route compiles the next
rig with the run's machine file (`rig.compile_named_rig`, the first half of
`prepare_rig`, now shared), refuses one that will not compile (409
`rig_problem`, the running rig and its pedals untouched), and under the
lifecycle lock (`busy: "switch"`, so live changes meanwhile are 409 busy) and
the live lock reads the rig, plans again from the reading -- so a knob turned
in the last song is put where the next rig says, and a chain changed by hand is
`drifted` -- applies each step through the routes' own read-check-set (each
chain edit confirmed by its read-back), and checks the reading afterwards with
`verify.diff_state`. Only then are the compiled config and the state file
written (`switched_state`: the same supervisor and options, the next rig's
name, config and file, `switched_at`). Anything else restarts into the next
rig by the MIDI switch's `down` and `up --rig`, with the previous rig brought
back if that `up` fails (`_lifecycle_steps`, split out of `_run_lifecycle`
unchanged). One `op: "rig"` entry is logged, with `how` and the plan's counts
or the reasons, also for a restart that failed, since the rig was restarted;
undo stops at it. The MIDI listener is stopped once a switch is decided on and
follows the rig afterwards. Of the committed rigs, 26 of the 110 ordered pairs
switch live; the others differ in the amp (most), or in tracks (guitar_vocal).
Tests: `test_rig_diff.py` plays every pair's plan on a model of what a loaded
config holds and requires exactly what loading the next rig gives, and the
order above, or named reasons; `test_agent.py` drives the route against
`RigLive`, the fake Sushi holding a whole rig, through live switches, a restart,
a verification failure that restarts, a step failing part-way, drift, the
refusals and undo. **Not run against a live Sushi, and not heard**; how long a
live switch takes is not measured. Guesses about Sushi 1.3.0 the plan relies
on, named in rigfile.py: a processor with no `bypassed` in `initial_state`
loads un-bypassed; one added live starts at the same defaults a load gives it;
a deleted processor's name is free at once; a cc_mapping is bound at load and
lost with its processor; and a track's strip is at unity when unset. elkpy
1.3.0's `MidiController.connect_cc_to_parameter` and `disconnect_cc` look like a
live way to set cc_mappings and are unverified, so those differences still
restart. Not covered, and said: a plugin's parameter that neither rig file
states keeps what the running rig has, where a restart would give the plugin's
default; it matters only for one turned live. *(2026-11-02)*

**The live switch, answering review of the branch (#93).** Eight findings. (1)
**A rig file that could not be read was a bare 500**: the switch caught only
`RigError` from the compile, so a YAML typo, an unreadable file or a
`MachineError` escaped with nothing in `/health` and a raw type on the MIDI
path. `rig.compile_named_rig` now turns every failure into a `RigError` naming
the file, and the agent refuses on any exception (409 `rig_problem`, said in
`/health`). Testing it against the real compile found a second 500 behind the
first: an HTTP reason cannot hold a newline, and YAML errors and the compile's
own problem lists have them; the refusal is one line. Tested with a YAML typo
through the route and through a Program Change. (2) **What the plan set beyond
the config was never checked**: `verify.diff_state` compares only what the
next config states, so a strip or send put back to its default, or a
survivor's un-bypass, that Sushi acknowledged and did not apply passed as
`how: live, ok: true`. `rigfile.unapplied(plan, reading)` checks each
parameter's and processor's last target in the plan against the read-back,
beside `diff_state`; a fake that acknowledges without applying now restarts,
`why: unverified`. (3) **A half-switched rig is said as one**: steps applied
live, then the restart's `down` failed, leaves part of the next rig in Sushi
and the previous rig in the state file. `/health` `last_error` and the answer
(`half_switched: true`) say so, naming both rigs, and nothing more is tried. (4)
`prepare_rig`'s provenance is unconditional again (`config/rigs/<name>.yaml`),
not read back out of `_meta`. (5) **A switch's add could land in front of the
master's return** (`before: "master_return"` was accepted); `place_switch_add`
refuses any position ahead of a return, by `protected_processor`'s rule, so by
uid too. (6) The `parameter_default` reason names what is actually left at a
default: parameters, the program, or the properties. (7) **One compile**:
`midi_listener.rig_problem` and `World.check_rig`, dead since the switch moved
to `compile_named_rig` and already diverging from it, are gone; their test
asks `compile_named_rig`, with the YAML typo and an unreadable file added. (8)
**One seam for the state file**: `World.read_state` is gone, so `Switching` is
the only way a test steers the state a switch reads and writes. Still not run
against a live Sushi, and not heard. *(2026-11-02)*

**The web UI, v0: the rack and the stage screen (#31).** The agent serves a
page at `/` from `tool/src/sushi_rig/ui/static/`: plain HTML, CSS and JavaScript
modules, no build step and no framework, since the rig machine has no Node and
the UI must run from a checkout (`ui/__init__.py` says so). Two screens from the
"Rig UI mockups v2" canvas and nothing else from it: **the rack** (S1), every
channel a row of plugin cards with knobs from the profile, and **the stage
screen** (S5), one glance and one tap at phone width, with a lock. It polls
`/health`, `/live` and `/live/log` once a second and sends each change as it
happens, one request in flight per control with the newest value next
(`Sender`). Two routes are new, in a block of their own in `agent.py`:
`GET /profiles`, every profile flattened for the browser (`ui.panel_profile`,
no rig needed), and `GET /live/plugins`, which plugin each processor is, from
Sushi's saved session (`live.read_live_plugins`), with the send and return
marked by `live.protected_processor`; `/live` cannot say, since `ProcessorInfo`
names no plugin. `Live` gains a `plugins` field (default None, which
`/live/plugins` answers 501) and `app()` one line; nothing else outside the
block. **Decisions are pure:** `panel_profile` in Python, and in `ui/static/rig.js`
the value in real units (Sushi normalises linearly over the domain, so real =
min + v·(max − min); a profile's `log` or `db` scale changes the drag and the
text, never that), which controls a card shows (the profile's groups; `hidden`
left out; what the profile names and the plugin lacks, and the reverse, each
listed, not dropped), what is unsaved (netted from the log: each key against
what its first change replaced, since the rig's start and the last rig switch),
the undo on offer (the agent's `pick_undo`, tested against it on the same logs),
the state line, and the lock's refusals. `test_ui.py` runs rig.js's functions in
a bare Chromium page and drives both screens against a real agent over a fake
rig (`tests/ui_fake.py`) whose parameter names and ranges are read from the
repository's captured plugin data, and which says what it invents. **Failures
are loud:** a refused change shows the agent's reason in an alert and beside the
knob, and the knob shows the rig's value again; the agent's `last_error` and a
failed MIDI listener are in the same glance. **Said on screen, not built:**
load and xruns read "not measured" (the agent measures neither), so an up rig is
amber, never green (#49); saving (S4); the lock is the page's own, in this
browser's storage and on by default, because the agent has no performance lock
(#29), so another client is not held by it; "unsaved" knows only changes made
through the agent since the rig came up, so the OSC panel's, a MIDI mapping's
inside Sushi, or a `sushi-rig save` since, are not reflected, and the log does
not survive the agent; changes go over HTTP, not the WebSocket S1 names. CI
gets Chromium from `python -m playwright install --with-deps chromium`, in
`ci.yml` and in `ci/Dockerfile` (with the `[ui-test]` extra); without the
package the browser tests skip, and a Chromium that will not start fails them.
**Not run:** any of it against a live Sushi, a phone's own browser, or the
Docker build (no Docker here; the Dockerfile step is untested until CI builds
it). *(2026-11-02)*

*Review of the web UI found nine; fixed, each with a test.* (1) **A rig of the
same names showed the old plugin's profile**: which plugin each processor is
was read again only when the processors' names changed, so a switch to a rig
with the same names and another plugin kept the first one's profile. It is now
keyed on the rig too: `/health`'s `config_name`, `rig` and `started_at`, and the
newest rig switch in the live log, which a live swap writes without a restart
(the coming `POST /rig/switch`); the old answer is dropped before the new one
is asked for. (2) Ungrouped parameters were ranked by a group count taken
mid-loop, so an undefined group named between two of them split them by file
position; they are ranked once every group is known, last, by `order`. (3) A
group that is not a name (`{value: [dirt]}`) or a `plugin` that is not a
mapping raised in `panel_profile`, making `/profiles` a 500 for every profile;
the plugin is read safely, and a profile that cannot be laid out
(`PanelError`) is a problem naming its file while the rest are served. (4) The
page took `/profiles`' loader problems for a failed fetch and asked again every
10 s for ever; a failed fetch is retried, problems are shown once. (5)
`live.read_live_plugins` copied `_session_plugins`; there is one walk of the
session now, and it carries each processor's track (the remove's record already
names the track and keeps only uri, uid and type). (6) A move of a processor
removed since was dropped from "unsaved" and the remove's chain taken as the
baseline: the move's own `previous` is used, its track found from a later
remove, where the processor is, or a neighbour it had. (7) The first poll
waited on `/library` (built on first use) and `/profiles` before drawing
anything, and a failed `/library` was kept as empty for good: both are fetched
beside the poll and retried. (8) A toggle control on a linear scale was never
`aria-pressed`, the state being read from its text; it is read from its travel
(`rig.isOn`), as its click is. (9) `/profiles` sent `min`, `max`, `order` and
`enumeration`, which the page never reads: the range comes from Sushi's
`parameter_info`, what Sushi normalises over, so they are no longer sent and
the docstring says why. The package-data globs are checked against the UI's
files by a test. Still not run against a live Sushi. *(2026-11-02)*

**The agent is the supervisor, and can run as a user service (#29).** `POST
/rig/up` no longer runs the CLI in a child process: the agent starts the
children itself (`supervisor.py`) and holds their process group. It cannot fork
a supervisor (a fork from its threaded loop is the deadlock the first slice
avoided) or lead the group it signals, so it starts a group holder -- a Python
that waits for a signal, with `process_group=0` -- and each child with
`process_group=<holder>`, through `subprocess`'s fork-and-exec, which runs no
Python in between. The holder is the state file's `supervisor_pid`, so the file
has the forked supervisor's shape and `liveness`, `status`, `describe_rig` and
`restart_arguments` read it unchanged (a test round-trips it through
`status`). The children are `Popen`s rather than asyncio subprocesses, because
asyncio's transport kills a still-running child when it is closed or collected:
seen on 3.13 in this container, where a `sleep` started with
`create_subprocess_exec` was killed when `asyncio.run` returned (on 3.11 it
lived). A task on the loop polls them every 0.2 s; an exit no `down` caused is
a crash, in `/health` under `agent.supervisor.crashed` (name, pid, status or
signal, when, startup or running, log), on the agent's stderr, and as `CRASHED`
in `status`. Nothing is restarted (principle 9). An exit is classified one tick
after it is seen, holder first, so a group signalled from outside the agent
(`down --direct`, a `kill`) reads as that stop and not as crashes. The rig
outlives the agent: stopping it leaves the holder keeping the group, and the
next agent stops or restarts it through the state file (`rig.down`) without
watching it, which `/health` says in `agent.supervisor.note`. **What changed
for the code:** `up` is split into `rig.prepare_launch` (the guards, the rig
compile, the amp, `plan_children`, unchanged) and the fork, so both
supervisors start the same `Launch`; `state_record`, `qpwgraph_problem`,
`startup_exit_problem`, `panel_commands`, `up_summary` and `status_lines` are
shared helpers; `down` takes the streams it speaks on; `start_qpwgraph` takes a
`process_group`. `Agent._run_lifecycle` is unchanged: its runner is now
`Supervisor.run`, which takes the same CLI arguments (`parse_lifecycle`, pinned
as the inverse of `lifecycle_arguments`), so a Program Change switch and its
fallback run as before. `run_cli` and `LIFECYCLE_TIMEOUT` are gone; `Outcome`
lives in `supervisor.py` and is re-exported from `agent.py`. A successful
answer carries `warnings`. **The CLI:** `up`, `down`, `restart` and `status`
probe 127.0.0.1:8029 (`agent_client.py`, standard library, no proxy); an agent
there is asked, nothing listening means today's behaviour, and either way one
line on stderr says which. Something there that does not answer as the agent
(no answer in 2 s, not JSON, not /health's shape), or an agent that vanishes
between the probe and the request, is refused with nothing done; `--direct`
acts without asking. **The service:** `systemd/sushi-rig-agent.service`, a
template with `@CHECKOUT@`, and `sushi-rig agent install-service`, which fills
it in, writes it to `~/.config/systemd/user/` (or `$XDG_CONFIG_HOME`), links it
into `graphical-session.target.wants/` as `enable` would, refuses a checkout
path systemd would read as more than a path or one with no venv, and prints
`systemctl --user daemon-reload` and `start` without running systemctl.
Fast suite 2164 -> 2224 passed. Tested with fake children (`test_supervisor.py`:
real processes in a real group, standing in for the programs), the CLI's
choice both ways (`test_agent_client.py`, including a real agent on a real
socket), and the installer (`test_service.py`). Also run in this container: the
real agent and the real CLI, with stand-in `pw-jack`, `fmit` and `qpwgraph`
scripts on PATH (the `pw-jack` one holding port 51051 as Sushi's gRPC would):
`up` through the CLI came up in 2 s with the state file in the old shape, a
SIGSEGV to the tuner showed in `/health` and `status` and was not restarted,
SIGTERM to the agent left the group playing under pid 1, and a second agent
took it down through the state file in 1.4 s with nothing left; without the
stand-ins, `up` failed on the missing `pw-jack` and tore down what it had
started. **NOT VERIFIED: the service has not been installed on a real machine,
and the agent-run `up` has not been run against real Sushi and PipeWire.**
Guesses, each to check there: that `graphical-session.target` is reached on the
rig machine's desktop and hands the agent `DISPLAY`/`WAYLAND_DISPLAY`, without
which qpwgraph, fmit and open-stage-control cannot start; that the user
manager's PATH finds `pw-jack`, `carla`, `fmit`, `qpwgraph` and
`open-stage-control` (`curl localhost:8029/doctor` shows the service's view);
that `KillMode=process` leaves the rig playing across `systemctl --user
restart` (systemd may warn about processes left in the unit); that Sushi,
started from a process in a background process group of the agent's session
rather than a session of its own, behaves as it did from the forked
supervisor; and the 60 s bound on `sushi-rig panel`, which the forked
supervisor never had. **The check, on the rig:** `sushi-rig agent
install-service`, the two printed commands, then `sushi-rig up --rig
guitar_vocal` (it must say it asked the agent), play, `kill -SEGV` the tuner's
pid and read `curl localhost:8029/health | jq .agent.supervisor`, `systemctl
--user restart sushi-rig-agent.service` while playing (the sound must not
stop), then `sushi-rig down`. Record the result here either way. *(2026-11-02)*

**The agent's supervisor, answering review (#29).** Ten findings. (1) **A step
had no overall bound** once `run_cli` went, so a hang in `prepare_launch`, the
amp's preparation or the qpwgraph cleanup held the lifecycle lock, and every
`/rig/*` and Program Change was `409 busy` until the agent restarted.
`Supervisor.run` now gives each step `LIFECYCLE_TIMEOUT` (120 s, as before):
past it the answer is `504`, saying what was still running (`agent.supervisor.doing`
names it while it runs), what the step had started is stopped, and the stuck
worker thread is left to finish, told it is abandoned so it starts nothing
more. Tested with a preparation and a qpwgraph start that hang, and through
the route (504, then `down` is not busy). (2) **The holder's death was taken for
the group's stop**, after which every crash read as a stop and `/health` said
"stopping" for a playing rig. Each child is now judged on its own; the holder
dying is a problem of its own in `agent.supervisor.problems` (and `PROBLEM` in
`status`). The cost: a group signalled from outside the agent shows its
children's exits as crashes, by signal. (3) **A start's teardown that failed was
forgotten**: the group is now kept held and said, by pid (from /proc), in the
answer and in `problems`, and `down` stops it through `rig.down` with the
agent's record, there being no state file. Tested with a teardown that fails
and the `down` that then succeeds. The teardown also reaps any child of ours in
the group (`waitpid(-pgid)`), since a start abandoned mid-step can have started
one the watch did not know yet, whose zombie kept the group alive. (4) **A
child that exited during a failed start was a crash** pointing at a restart
with nothing to restart; it is now part of the failure's answer. (5) **The CLI
saw only 127.0.0.1:8029**: the agent writes `agent.json` beside the state file
at start (its address on loopback for a wildcard bind, and its pid) and removes
it at stop if it is still its own; the CLI probes what it names while that pid
lives, and the "acting directly" line says which address and where it came
from. Run here: an agent on `--port 8131` was found and asked, and the file was
gone after SIGTERM. (6) **`up --amp-model <path>` through the agent was 400.**
`MODEL_NAME` exists so a LAN client cannot name a file on the machine; a
loopback peer (`agent.is_local`) may now pass an absolute path, which the CLI
makes from a relative one against the checkout, as `amp.prepare` resolves it.
Not proof of who sent it -- a local process, a browser page posting to
localhost, or a reverse proxy on this machine all look local -- which is why it
allows only what the CLI here could do without the agent. (7) **One start
routine**, `rig.start_children`, run by `_supervise` and, in a worker thread,
by the agent with `spawn` and `start_qpwgraph` bound to the held group; the
panel bound (`PANEL_TIMEOUT`, now in rig.py) and the amp replay guard are the
same for both. (8) **`down` is `rig.down`** for the held rig too, given the state
file when it names the held group and the agent's record otherwise (`state=`;
the file is cleared only when it names the group stopped). The agent's
escalation is therefore the CLI's again (SIGINT, SIGTERM, SIGKILL).
`restart` shares `rig.restart`'s words (`NOTHING_TO_RESTART`, `NOT_RESTARTED`,
`restart_heading`) and now reads the state file first: after a live switch
(#112) the file names the rig switched to, and the agent's own record of what
it started named the one before, so restart would have brought back the wrong
rig. (9) **Not done:** carrying the request's options to `Supervisor.up` instead of
argv. The steps `switch_steps` and `fallback_arguments` build (#112) are argv,
`_lifecycle_steps` remembers them, and the answers carry them as `command`, so
changing the step's type changes that branch's answer shape; `parse_lifecycle`
stays, pinned as `lifecycle_arguments`' inverse. (10) **`_supervise(launch,
ready_w)` and `state_record(launch, ...)`** take the `Launch`. Fast suite 2612
-> 2639 passed. Run here with the stand-in scripts: a SIGKILL to the holder
alone was reported as a problem with the rig still "up", `status` read it as
orphaned, and `down` stopped the group by its id. Still NOT VERIFIED on the rig:
the service and the agent-run `up` against real Sushi and PipeWire, as the
entry above says. *(2026-11-02)*

**An elkpy connection is closed for real (hotfix).** On the rig machine the
agent died after the web UI had polled `/live` for a few minutes: `OSError:
[Errno 24] Too many open files`, raised while elkpy read its own
`api_version.proto`. Each poll connects and closes, and elkpy 1.3.0's
`SushiController.close()` only asks its NotificationController's event loop to
stop. It never waits for the loop's thread or closes the loop, and the
sub-controllers refer back to the controller, a cycle only the garbage
collector breaks. So every connection left its loop's descriptors and its
pending gRPC channel open until a collection that, in a long-running process,
came too late. Measured here with nothing listening and the collector off: 45
descriptors left after 15 connections under elkpy's close, none under the
fix. `live.close_controller` closes elkpy's way, waits briefly for the
notification thread, cancels and finishes what is left on its loop, closes the
loop and breaks the cycle; every close in `live.py` and the agent's
`disconnect` now go through it. A thread that will not stop in time is left,
with its loop, rather than closed from under it. It reads elkpy's private
attributes, checked against 1.3.0 only: `test_live_close.py` measures the
descriptors with real elkpy where it is installed (the container job), so a
later elkpy that renames them fails there. Not yet run against a live Sushi;
the check on the rig is the UI open for ten minutes on a running rig, with
`ls /proc/$(pgrep -f "sushi-rig agent" | head -1)/fd | wc -l` read at the start
and the end. *(2026-11-02)*

**Web UI v0.1: what the first real session found (#111).** Sonny's first use of
the UI on the rig laptop found four faults and asked for one feature. (1) **A
down rig flooded the console**: the page asked `/live` every second whatever
the rig, and with none up each was a 503, 110 console errors in one session,
burying any real one. The page now asks `/health` first and `/live` only while
it says a rig is up and no lifecycle command runs (`readsLive` in rig.js); a
rig that is down is a state, grey (`tone: "off"`), not red, and a `/live`
failure with the rig up is still the red failure it was. Tested both ways in
Chromium: no `/live` request and no console error over three polls of a down
rig; the 502 and its reason shown for an up one. (2) **LOAD and XRUNS read "not
measured" with a rig up and playing.** New `GET /rig/load`: one `pw-top -b -n 2`
off the loop with a deadline (`LOAD_TIMEOUT`, 5 s, killed past it), read by
`top.parse_pw_top` and summed by `top.load_report` as `sushi-rig top` sums it,
the budget from Sushi's driver row. Missing pw-top 500 `no_pw_top`, a failure or
output without a sample 502, an overrun 504, no rig 409 `no_rig`; said once on
stderr when it starts failing, not put in `last_error`. The page reads it every
2 s while a rig is up. `parse_pw_top` now keeps a row whose timings are `---`
(the one such row on record, in tool/spikes/live_rig/RESULTS-...-2026-10-31.md)
as unmeasured, and no longer lets it act as the driver of the rows after it:
dropped, Sushi in that state read as absent. Sound stays "not measured", with a
tooltip saying what load and xruns are not. **Not run against a real pw-top**:
the parsing rests on test_top.py's sample (said there to be real output, trimmed)
and the spike's one line. Note that the two disagree on followers: the sample's
follower rows carry B/Q figures, the spike's state-C follower carries `---`; the
route handles both, and which a running Sushi shows is the first thing to look at
on the rig. (3) **Three `ELKPY:` lines per poll**, from elkpy 1.3.0's own prints on
every connection (`grpc_gen`, `sushicontroller`, `notificationcontroller`).
`live.quiet_elkpy` gives elkpy's modules a `print` that drops the chatter and
sends anything else to stderr (an API mismatch once); a module-level `print`,
not a redirect of stdout, which would be the whole process's. "Could not find a
running Sushi" is among the dropped, because the agent now says it itself from
the call that fails: with the state file saying a rig is up, a read finding no
Sushi is remembered in `/health` and printed once until Sushi answers again.
Tested against the real elkpy with nothing listening, in a child process: three
polls with no rig print nothing at all, three with one "up" print one line.
`Live.at`'s close path is untouched: elkpy's leaking `close()` is fixed apart
(PR #114), and the child in that test leaves with `os._exit` because
those leaked controllers are torn down noisily at exit. (4) **`/ui/` answered a
JSON 403**: `/ui` and `/ui/` now 302 to `/`. (5) **Start, stop and switch from the
page.** `GET /rigs` lists config/rigs/ in program order with the running rig
(`/rig`'s `programs` exists only when a MIDI map switches rigs). A picker, the
rack's left column as the mockups' S1 draws it and, on the stage screen, only
while unlocked: Start (`rig: true`, headless), Switch (`/rig/switch`, saying live
or restart and why), Stop behind a confirm. Nothing is offered while a command
runs here or elsewhere, and what runs is said. Tested in Chromium against the
fake, whose lifecycle and switch body are stand-ins (`ui_fake.UiLifecycle`, the
agent's routes, lock and busy real): a start with busy shown, a refused start,
stop with confirm and cancel, a live switch, a restart switch, the stage
picker hidden while locked. Fast suite 2696 -> 2732 passed. NOT VERIFIED on the
rig: any of it against real Sushi, PipeWire and pw-top. *(2026-11-02)*

**Web UI v0.1, answering review (#111).** Ten findings. (1) **"Sushi is not
reachable" stayed in /health** after Sushi answered or the rig stopped, and a
later outage kept the first one's time: the agent now keeps the outage's record
apart (`_unreachable`) and clears it when a call to Sushi next answers or
/health finds no rig running; a new outage has its own `at`. (2) **The rack's
empty-state message never redrew** (its key was a constant with no rig): the
tone is in the key, tested through a start that fails. (3) **The xruns
baseline was one sum**, so a node missing from one sample and back showed its
lifetime count as new and rising: `xrunsStep` counts per node by name, a node's
fall in count read as a fresh node. (4) **The header was rebuilt every load
sample**, Lock button and Stage link with it, losing a click mid-press and the
focus: the tiles are patched in an element of their own, and a browser test
holds the Lock button's element and focus across a load update. (5) **pw-top's
first, all-zero sample alone read as 0 % and no xruns, measured**: fewer than
two samples is now `no_sample`. (6) **Every GET /rig/load ran its own pw-top**:
one run at a time now, its output shared for `LOAD_SHARED` (1.5 s); two
requests at once make one run. (7) **`quiet_elkpy` patched all or nothing, and
any import error but ImportError stopped the agent starting**; it now goes
module by module, never raises, names what it could not patch once, and runs
on the first connection (`connect_quietly`), so an Agent no longer imports
elkpy, gRPC and protobuf at start (tested in a child process). (8) **The
unreachable fault overwrote a lifecycle failure's reason**: beside one it goes
in `also`, and leaves with the outage. (9) The `pw-top` header text is one
constant, `top.PW_TOP_HEADER`. (10) `/rigs` no longer answers `running` (the
page reads /health), and `rig_load`'s alias is gone. With #114's
`close_controller` merged, the child-process test of a poll's output no longer
needs `os._exit` to dodge elkpy's teardown noise: it exits normally and asserts
the child printed nothing else, stable over five runs here. Fast suite 2736 ->
2746 passed. Still NOT VERIFIED on the rig. *(2026-11-02)*

**The amp from the web UI (agent, rig switch, UI).** The first of three: change
the amp from the page; save and record follow, and save will read the amp
state this keeps. (1) **The agent holds the amp's live state**
(`amp_live.py`): what it last sent Carla for each parameter, seeded per run of
the rig (group, start, config) from the running config's `_amp` as `up`
replays it, and the model the state file says ran. `GET /amp` answers the
model (path, and `summarise_model`'s description) and each parameter with
value, range, unit and `panel`, under `known: "sent"`; a value the config does
not state is `null`, not a default. `GET /amp/models` lists amp/models with
each model's rate, refusing (`usable: false`) one at another rate as `doctor`
faults it. (2) **`POST /amp/parameter {name, value}`** sends through
`parameter_message`; unknown names are 400, out-of-range values clamped and
said (`clamped`). Carla answering is decided as a TCP connection to its OSC
port before each UDP send (Carla serves OSC on both; `rig._replay_amp` waits on
the same thing): refused, it is 502 `carla_not_answering` and nothing is
recorded. That proves a listener, not that the value took. Each change is in
the live log (op `amp`); `/live/undo` puts back the previous value through the
same call, and stale detection compares only with what was last sent (a later
send, a restart's replay), never with Carla. (3) **`POST /amp/model {model}`
restarts Carla alone** (`Supervisor.restart_amp`): the project is rewritten,
Carla stopped by its pid and what it started (never the group, which is the
whole rig), started again through `rig.start_child` (factored out of
`start_children`, the one way a planned child starts) into the held group, its
knobs replayed by `World.replay_amp`, the patchbay's links checked; a model
that does not come up has the previous project put back and started the same
way, and one that comes back on neither is a `no_amp` problem in /health. Its
exit is the restart's, not a crash (`Held.restarting`). Refused while a
lifecycle command runs (`busy: "amp_model"`), for a model at another rate
(`wrong_rate`), a path from a remote caller (`MODEL_NAME`), or a rig this agent
did not start (`not_held`). The state file records the model as an override
(`amp_restarted_state`), so `restart` keeps it; choosing the config's own
model again records none. The sound stopping is said in the answer, on stderr
and in the page's confirm. Undo restarts Carla on the model before. (4) **Rig
switch: amp parameters are live steps** (`rigfile._amp_plan`, op `amp`, sent
by the call `/amp/parameter` makes, after Sushi's parameters), compared with
what the agent last sent when the agent passes it in the reading. A model
change, or an amp on one side only, **stays a restart reason**: Carla is
started with the patchbay wired through it only with the rig, and a Carla
restart cannot be verified by reading back as the switch verifies Sushi, so
it does not fit verify-then-commit. An amp parameter the next rig leaves
unstated, or cannot send, is a restart rather than a guessed default. 26 of
110 committed pairs were live; 72 are now (of the 38 that restart, 36 have an
amp on one side only, 20 other tracks). (5) **The panel owns the amp while it runs**: GET /amp says
`known: "panel"` and every write is 409 `panel`. Chosen over forwarding the
listener's amp messages to the agent: that adds a channel from the listener to
the agent for a mode the page never starts, and the listener would still keep
its own record for SAVE, two records again. (6) **UI**: an amp card above the
rack's channels (model, description, Input and Output faders in dB, Quality
shown and not on a fader, a model picker behind a confirm that says the sound
cuts out, refused while locked) and, on the stage, the model and the output
level only, hidden while locked. Tested in Chromium against `ui_fake.UiAmp`
(the agent's real amp routes over a FakeCarla and invented models). Fast suite
2746 -> 2850 passed, 27 skipped as before. **NOT RUN AGAINST A REAL CARLA**:
that the TCP probe at fader rates is harmless to Carla's liblo server, that a
Carla stopped by SIGINT releases its JACK client and OSC port before the next
starts, how long the restart silences the amp, that qpwgraph rewires the new
Carla's ports, and that a model change sounds as `up` on that model would.
*(2026-11-02)*

**The amp from the web UI: answering review.** Ten findings, each with a test.
(1) **A rig up with `--no-amp` restarted for an amp that was not running**:
`_amp_plan` still made a model or an amp on one side a restart reason, and the
agent only dropped amp steps from a plan. `rigfile.diff(..., amp_off=True)` now
leaves both rigs' `_amp` out entirely, before and during the live attempt, so
such a rig switches live to one with another model or none. (2) **The panel
rule**: the agent refused writes only for `mode == "panel"`, so a state file
with no mode let it write beside a panel. One function, `rig.runs_panel`
(anything but "headless"), now serves `state_blockers`, `restart_arguments`
and the amp. (3) **The amp faders' updaters leaked** into the rack's list on
every amp-region rebuild: the region keeps its own (`ampUpdaters`), emptied as
it rebuilds; a browser test holds the count flat over five pick-and-cancels.
(4) **A model change after a live switch recorded the rig `up` started**
(`held.provisional()`, a fresh `started_at`): `restart_amp` now reads the state
file before touching Carla, refuses (`no_state`) when it does not name the held
group, and writes the new model into the run as it is, the switch's config
included. (5) **Every refusal was `not_held`**: `AmpRestart.code` says which
(`not_held`, `no_amp`, `project_unreadable`, `no_state`; `would_not_stop`,
`did_not_start` for failures) and the agent answers with it. (6) The project
read and the state file's read and write are off the event loop. (7) **A TCP
probe and a new UDP client per send**: one client per Carla run (its pid),
dropped on a new run or a failed send; the probe on the first send to a run,
after any failure, and at most every `PROBE_EVERY` (2 s) otherwise. Every send
still checks Carla's process is alive, so what a quiet interval can miss is a
Carla alive whose OSC went silent, for at most 2 s. (8) GET /amp keeps its
model view per (run, model) instead of reading the model on every poll. (9)
**A model was compared as written**: `_amp_plan` compares it as a file with
`amp_live.same_model` from the checkout's root, so one `.nam` by a relative and
an absolute path is no restart. (10) **amp/models was listed once**: the page
lists it again every 30 s. Still **NOT RUN AGAINST A REAL CARLA**. *(2026-11-02)*

**python-osc joins the agent extra.** CI's fast job installs `agent` but not
`live`, and two of the amp tests failed there for want of `pythonosc`: the
agent now sets the amp in Carla over OSC itself (`amp_live.Carla`), so the
agent needs python-osc as much as the listener does. Missing, the agent still
refuses an amp write with a sentence rather than failing to start; the
sentence now names the agent extra. *(2026-11-02)*

**Save the running rig from the web UI (S4).** `POST /rig/save {name?}` on the
agent, and Save and Save as… in the rack, since the panel's SAVE listener runs
only beside the panel and the page starts rigs headless. The agent captures
on its own connection under the live lock and the amp's, so no change lands
between the capture and the log entry, and folds it into the running rig's
file with `save.save_rig` (now taking the capture as `state=`): in place,
keeping comments, the amp as the agent last sent it, a run with no amp
leaving the file's `amp` alone. A name is "save as": a new
`config/rigs/<name>.yaml` beside it, refused if another rig owns the name
(`taken`), which becomes the running rig in the state file as a live switch
records one (compiled config and `saved_as_state`), so `restart`, the next
plain save, /health and /rigs follow it; the amp's record carries over as
sent, and the MIDI listener follows the renamed rig. A save in place leaves
the state file alone. Refused while a lifecycle command runs (`busy`), in
panel mode (`panel`), for a v1 run (`v1`, pointing at `sushi-rig save`), and
past `SAVE_TIMEOUT` for the write (504, said, nothing logged). A save is `op:
"save"` in the log, with the file and `library` (commit, dirty, from
`take.library_state`); `pick_undo` and the page's `nextUndo` pass over it,
and the page's unsaved baseline is the newest save or rig switch, so a change
or an undo after a save is unsaved again. **Not committed, by design**: the
answer and the page say the file is not committed and the commit it sits on.
Found on the way, and fixed in `save_rig` for every caller (the panel's SAVE
and `sushi-rig save` too): **a plugin removed live was kept in the saved file
with nothing said**, since `fold_state` keeps what a capture omits; a chain
whose plugins differ from the file's is now refused (`structure_problems`),
naming what was added or removed, as an added one always was (with a
misleading "capture of a different rig"). Route tests against `ui_fake.UiRig`
as the capture and real rig files in tmp (comments kept, amp from the agent's
record, undo over a save, a change mid-capture waiting for the save, git state
from a real repository); browser tests against `Served(save=True)` (save in
place, save as, a refused name before sending and a taken one from the agent,
panel mode, unsaved clearing and coming back). Of the UX doc's S4: the
unsaved list in plain words was already there; **not met**: save does not
commit, history does not list saves with revert (the rack shows the last
save only), the rig file is not shown on screen, and the mockup's commit
message and "throw all away" are not built. A save-as file is written fresh
(`write_rig` has no source text for a new path), so it starts without the
source's comments, which the answer says. **NOT RUN AGAINST A LIVE SUSHI.**
Follow-ons: a commit route (the player's call to make, with a message, as the
mockup has it), the history of saves with revert, carrying a save-as's
comments over from its source, and saving a plugin added or removed live
(rewriting a chain's membership in the file). *(2026-11-02)*

**Save from the web UI: answering review.** Ten findings, each with a test.
(1) **A save-as was logged before it was the running rig**: if recording the
new rig failed, the log held a save, the page reset its unsaved baseline and
the rig ran on under its old name. The save is now logged only once it has
wholly happened; a save-as whose file was written but could not be made the
running rig is a 500 that says exactly that (and that retrying the name is
refused as taken because the file is there), logs nothing, and the page
titles it "Written, but not running". (2) **Save was off whenever the unsaved
list was empty**, which is only what the agent saw: it is now offered
whenever a saveable rig is up, and an empty list says "No changes seen"
since when (the newest of the last save, the rig's start and the agent's).
(3, 7) **The structure check moved into `rigfile.fold_state`**, after its
check for a capture of another rig, so a switch racing a save is not told as
a chain edit, and there is one copy of which processors are the compiler's;
`save.structure_problems` is gone. An added plugin is said as "a capture of
a different rig, or a plugin added live". (4) The save-as's state write and
the amp's record moving to the renamed run happen under the amp lock, in one
step, before the save is logged. (5) **"This file among them" was said
whenever the checkout was dirty**: `save.file_git_state` asks git about the
file itself (untracked, changed, unchanged, ignored) and whether other
tracked files are changed, and the page says each. (6) The last-save line
says "not committed when saved", since it is from the log and cannot see a
commit made since. (8) A save-as reads the state file once under its locks
and uses that reading; no third read. (9) For a v1 run or one with its panel
Save and Save as… are off and say how to save instead (the CLI line; the
panel's SAVE). (10) **A rig whose file name the name rule refuses could not
be saved in place** (`Guitar.Vocal.yaml` compiles): `save_rig` checks only a
name chosen for a new file, and in place keeps the file's own `name:`.
Still **NOT RUN AGAINST A LIVE SUSHI**. *(2026-11-02)*

**git joins the CI image.** The container job had no `git` binary, so the save
tests that build a real repository (`file_git_state`, the UI fake's checkout)
errored there while the fast job, on a runner with git, passed. The code itself
already said "no git state" without git rather than failing; the tests check
the real thing, so the image now has what the rig machine always has. *(2026-11-02)*

**Record from the web UI (S7, S8).** The panel's record bar is its listener's,
and the listener runs only beside the panel; the page starts rigs headless, so
until now a take could not be made from it. **A recorder process the rig owns**:
`sushi-rig recorder` (`recorder_process.py`), planned by `plan_children` for a
headless run of a rig of channels in the listener's place, started with the rig
into its held group under `pw-jack` with the rig's quantum (the capture engine
is a JACK client; the agent is not under `pw-jack` and must not be). Chosen over
starting it at the first RECORD: as a child it is supervised for nothing (a
crash is in `/health` under `agent.supervisor.crashed`, said on stderr, and not
restarted), it stops with the rig (`down`'s SIGINT finishes a running take
before it exits), and it opens no JACK client until a take. **Its channel is a
Unix socket** beside the state file (`paths.recorder_socket()`, mode 0600, one
JSON line each way), not its stdin: the rig outlives the agent, and a pipe would
tie the recorder to the agent that started it, where a socket at a known path is
found by the next agent too. A stale socket is replaced, a live one refused.
Each request names the run's files from the state file as the agent reads it
then, and the recorder plans the take at its RECORD with
`transport.record_session`, the listener's own: the same ports (guitar_vocal's
eight columns), the same refusals, a take carrying the config Sushi loaded for
the rig running now (a live switch rewrites it, so it is read at RECORD, not at
the recorder's start as the listener reads it), the rig file as it is at RECORD
(#110) and the amp as the agent last sent it (`_take_amp`, #117's rule: no amp
run is no `_amp`, a model the state file does not name keeps the compiled one).
A status never waits behind a stop, and one engine is kept per rate and quantum
so the graph's quantum is read on the first take only. **Agent routes**: `GET
/record` (idle with the stems a take would record, recording with name, start,
`elapsed` by the recorder's clock and stems, or unavailable with a code and
why), `POST /record/start {name?}` (none is `transport.auto_name`; a name is
`take.check_name`'s, 400 otherwise), `POST /record/stop` (answers `take check`'s
problems), `GET /takes` (`take.list_takes`, off the loop: newest first, each
with length, stems, finished or not, audio lost and `take check`'s verdict;
past 50, counted; `_archive/` counted). Refused with a code: `busy`, `no_rig`,
`panel` (the listener's record bar owns recording), `v1` (only a rig of channels
gives each channel an output of its own), `recording`, `not_recording`,
`no_recorder` (a run started before this, or a recorder that crashed, said as a
crash), `unavailable` (the recorder's own reason: no JACK-Client, a machine
file without a role...); a take tried that did not start is 502 with its folder
saying why. Each start and stop is in the live log (`op: "record"`), and
`pick_undo` and the page's `nextUndo` pass over them. **A stop, restart, rig
switch (by request or Program Change) or model change while recording finishes
the take first** (`Agent._finish_take`), its stop in the command's answer as
`take` and in the log with `by`; finished rather than refused, because the
command is the player's and a refused Program Change is a pedal that does
nothing mid-set. A switch refused before it began (no rig, a rig that will not
compile) leaves the take running. A recorder that cannot be asked is said, and
the command goes on: `down` must always be possible. **UI**: a record bar on the
stage screen, under the rig's state as the canvas's Record frame has it: a take
name, a 64 px Record and Stop, and while recording the name and elapsed time in
red, counted on by the page's clock between answers (`elapsedNow`) and brought
back to the recorder's at each. Both buttons work with the lock on; Stop has no
confirm. Whether a take runs is the agent's answer, so a page opened mid-take
shows it. A name is checked before sending, and one already taken says the
earlier take moves to `_archive/`. The rack lists the takes beside Save
(`takeRows`), the one recording as "Recording now". **Tests**:
`test_recorder_process.py` (the request; the core over real files with a
stand-in engine; a real recorder process in its own group over its socket,
whose take passes `sushi-rig take check`, which finishes a take on SIGINT,
refuses a second recorder and replaces a dead one's socket; the planned child
crashing is a crash in `describe` and is started once), `test_agent_record.py`
(every route and refusal, the amp and rig file a take carries, finish-first for
down, restart, switch and model change, undo over a take, `/takes`, and the
agent with a real recorder process, whose take passes `take check`), and
`test_ui.py` (rig.js's decisions; in Chromium against `Served(record=True)`:
record and stop locked, the elapsed time ticking under Playwright's clock and
counting on with the polls held, a second page seeing the take, a refused name
and a reused one, why recording is off for the panel, a v1 run and a recorder
not answering, the agent's refusal shown, the bar at phone width, the takes list
with a whole take, a cut-off one and the one recording). Of the UX doc's S7 and
S8, met: record and stop one tap each; a take without a name named from the
time; recording over a name keeps the earlier take (said before and after);
the UI shows recording and for how long; the list shows each take's length,
whether it is complete and audio lost; the folder carries stems, config and rig
file; a cut-off take says so. **Not met, or not built**: the canvas's meters
(nothing measures levels), its free space and hours of takes left, its Open
button, the take row's "offset carried" (offsets are not measured, #57), and
"where it is" only as the takes folder and each take's folder in its title.
**NOT RUN AGAINST A LIVE PIPEWIRE: no take has been captured through this
path**, nor has `sushi-rig recorder` run under `pw-jack` on the rig. The first
RECORD from the page on a `--rig --headless` run, and `sushi-rig take check` on
what it wrote, is the test; how long a stop takes on the rig (the 20 s
`STOP_TIMEOUT` is a guess) is for it to measure. *(2026-11-02)*

**Record from the web UI: answering review.** Ten findings and one flaky test,
each with a test. (1) **`up` stopped a take and then refused**: the take is
finished only for a command that takes the rig down (`down`, `restart`, a
switch past its refusals, a model change past its), never for `up`. (2) **A
start read the amp and let its lock go before starting**: it now holds the
amp's lock, then the record lock, until the take has started (lifecycle, amp,
record is the one order), so a fader or model change asked for meanwhile waits;
a test holds a start in flight and sees both wait. (3) **A status could build a
capture engine** beside a first start: a status now plans with `plan_for_run`
alone and builds nothing, JACK-Client's absence is found once at the process's
start (`engine_problem`), and the engines dict has its own lock. (4) **GET
/record passed refusals on as `ok`**: a recorder's refusal is answered with the
status its code means, and an answer without `recording`, `idle` or
`unavailable` is 502. (5) **A stop whose read-back failed was a bare `failed`**:
it names the take, says `stopped: true` with the read-back error beside it, and
the agent logs the stop. (6) **A busy recorder was taken for a dead one**: only
ENOENT and ECONNREFUSED are a crash's leftover; a connect timeout or EAGAIN is
`RecorderTimeout` (`recorder_timeout` to the agent, 504 on a start), and `bind`
never unlinks a socket it got no answer from (tested against a real socket
whose queue is full). (7) **Every page checked every take every 10 s**: each
take's summary is kept until a file in its folder changes, the stage no longer
asks for /takes (the replace warning reads `names` from an idle GET /record),
and the rack asks on arrival, every 10 s, and when a take starts or stops. (8)
**Overlapping /takes answers** are numbered (`Latest`) and an older one is
dropped; a test holds the first answer back and sends it last. (9) The start
and stop routes and `_finish_take` read the rig once, inside the record lock.
(10) **The recorder's request threads were kept** (`block_on_close`, every
thread on Python 3.10): they are daemon threads now and not joined, chosen
over serving one request at a time so a status never waits behind a stop; a
stop in flight at exit is still finished, since `RecorderCore.close` waits for
the core's lock. (11) `test_live_close.py`'s descriptor test counted the whole
process's descriptors, which other tests' threads move: it now runs a warm-up
batch and two equal ones and asserts the last grows by at most 2; with elkpy's
own `close()` in place of `close_controller` it fails at 45 a batch (checked,
then put back). Also found running the suite twice as pid 1:
`carla_fake.OscCarla` binds TCP on the port number the system gave its UDP
socket, which another socket may hold (`EADDRINUSE`, once); it now tries
another pair. Still **NOT RUN AGAINST A LIVE PIPEWIRE**. *(2026-11-02)*

**A mono source reaches both monitors: the compiler's copy to stereo after a
mono plugin.** Sonny on the rig: "I only get the left channel out." Measured
before anything was changed, in CI's container (`tests/test_stereo.py`, run
on ba0f918, PR #119), with a mono sweep fed equally to both channels as
`mono_to_stereo` feeds a guitar. Each plugin the rigs use, alone on a stereo
track at its defaults (L and R in dBFS; "silent" is digital silence; lilv's
audio ins/outs):

| plugin | lilv | as is | bypassed | + mono_summing |
|---|---|---|---|---|
| gx_compressor | 1/1 | -23.01 / silent | -23.01 / silent | -23.01 / -23.01 |
| gxts9 | 1/1 | -29.03 / silent | -23.01 / silent | -29.03 / -29.03 |
| gx_detune_ | 1/1 | -24.42 / silent | -23.01 / silent | -24.42 / -24.42 |
| gx_oc_2_ | 1/1 | -15.37 / silent | -23.00 / silent | -15.37 / -15.37 |
| 3BandEQ, DeEss, lcrDelay | 2/2 | -23.01 / -23.01 | -23.01 / -23.01 | -16.99 / -16.99 |
| gx_chorus_stereo | 2/2 | -22.30 / -22.31 | -23.01 / -23.01 | -16.52 / -16.52 |
| a-reverb | 2/2 | -25.85 / -25.85 | -23.01 / -23.01 | -19.91 / -19.91 |
| MaGigaverb, MVerb, mda Delay, Dynamics, Limiter | 2/2 | balanced | balanced | 5 to 6 dB up, folded |

And each committed rig through the master, as compiled at ba0f918 ("before")
and with mono_summing after each one-output plugin ("after"; what the
compiler now builds), L / R dBFS (correlation):

| rig | before | after |
|---|---|---|
| accustomed | -17.17 / -279.07 | -17.17 / -17.19 (0.646) |
| electric-chorus-2 | -16.11 / -279.07 | -16.11 / -16.13 (0.650) |
| electric-chorus-hall | -16.11 / -279.07 | -16.11 / -16.13 (0.650) |
| electric-chorus | -24.88 / -278.76 | -24.88 / -24.87 (0.979) |
| electric-clean | -26.56 / -277.57 | -26.56 / -26.56 (0.957) |
| electric-delay | -31.37 / -36.30 | -28.80 / -28.80 (0.873) |
| electric-octave-up | -22.02 / -40.18 | -21.86 / -21.76 (0.632) |
| electric-spacey-delay | -22.61 / -35.53 | -22.07 / -21.96 (0.648) |
| electric_board | -26.89 / -37.48 | -26.07 / -26.35 (0.575) |
| guitar_vocal.guitar | -31.23 / -278.88 | -31.23 / -31.28 (0.947) |
| guitar_vocal.vocal | -18.49 / -18.55 (0.663) | the same |
| hard-feelings | -16.11 / -279.07 | -16.11 / -16.13 (0.650) |

The v1 configs measured exactly as the "before" column. An empty stereo track
and the compiler's send and return with empty chains were -23.01 / -23.01,
correlation 1.000: the send and return are not it. Sushi 1.3.0's source says
why the plugins are (`audio_engine.cpp add_plugin_to_track`, `track.cpp
_process_plugins`, `processor.cpp bypass_process`): a plugin on a track gets
the lesser of its ports and the track's channels, the track then clears every
channel the plugin did not write, and a bypassed plugin keeps its count. Every
guitar chain starts with the mono compressor. The -279 dBFS is not digital
silence, and what puts that little there was not looked into; the four rigs
at 5 to 18 dB down are the ones whose later stereo reverb or delay feeds some
of the left across.

**The fix, in the compiler** (`stereo.py`, `rigfile.compile_rig`): after every
LV2 plugin with one audio output, `<plugin>_to_stereo`, Sushi's internal
`sushi.testing.mono_summing`, which writes the sum of its inputs to each
output. Straight after a mono plugin the right has just been cleared, so the
sum is the left exactly, on both. Chosen over (b), a mono track feeding the
stereo part, because that needs a second track per channel, a send between
them and the ceiling of eight outputs re-argued, for the same result; and
over `stereo_mixer`, which needs pan and gain set and scales by 1/sqrt(2).
Which plugins are mono is `plugin-ports.txt` (54 of the manifest's 55; not the
amp, which runs in Carla and is refused on a chain), since Sushi reports no
channel counts (`--dump-plugins` has none, nor gRPC's `ProcessorInfo`, whose
fields are id, label, name and the parameter and program counts); CI checks it
against lilv over `plugins/` (`test_the_port_table_is_what_lilv_reads`). A
plugin the table lacks is refused by name with how to add it, at compile and
at a live add. The copy is invisible to the rig file and SAVE (`fold_state`,
`merged_state`), pinned after its plugin whatever a capture's order says
(`pin_monitor_path`), planned with its plugin by the live switch (`diff`
compares chains without the copies; an add step names the copy; a restart,
`stereo`, if two rigs disagree on one), and known by uid or reserved suffix
(`live.protected_processor`, `stereo.is_copy`): never moved, removed or
bypassed alone; a move swaps units (`stereo.units`, `live.decide_move`, two
commands where one was), a remove takes the copy first, a live add of a mono
plugin adds its copy in the same operation (rather than refusing: a
compressor added from the library is the common case), undo of a move checks
the pair, `/live/plugins` says role "stereo" and the page and the OSC panel do
not show it. Names ending `_to_stereo` are refused for plugins and channels;
Sushi 1.3.0 keys processors by std::string with no length limit
(processor_container.cpp), so uniqueness is the only constraint.

**The guarantee**: `test_each_rig_through_the_master` asserts every committed
rig as compiled has L and R within 1 dB and neither silent for the mono
stimulus, and `test_each_plugin_compiled_alone_is_balanced` the same for each
plugin compiled alone; the table still prints, now with each rig "as
compiled" and "without the copies to stereo". **Null tests**: a fingerprint
records each channel's RMS (`channel_rms_dbfs`, schema 2; schema 1 still
read, its channels not compared), and a channel that went silent or moved is
its own finding; the stale comment that "both halves of a centred channel are
identical" is corrected. `nulltest --all` now checks the rigs of
`config/rigs/` too, through the master, under `config/sound/<name>.yaml`;
**the v1 configs' references are renamed `<name>.v1-mono.yaml`**, unchanged,
because the v1 configs are not fixed: **`up` without `--rig` still plays the
left channel only**; `up --rig`, the agent and the web UI are stereo. The
rigs' references have to be calibrated afresh, in CI, since their sound
changed on purpose (right channel present, and every stereo plugin after a
mono one now fed both sides): the first run of this has none, fails nulltest
and the parity test in `test_convert.py` for that reason, and its candidates
are what to commit. nulltest now runs in CI whether or not the suite passed,
so that can happen in one run. **Not heard on the rig**: all of the above is
offline renders. **Not run against a live Sushi**: creating the copy live
(`live.add_live_copy`, the internal type with an empty path, as `push` sends
the sends), the two-command move and remove, and Sushi placing the second of
two adds in front of the same processor. Known limits: on a stereo channel a
mono plugin hears the left input only; a track bypassed whole would bypass
the copy too (nothing here bypasses a track). *(2026-11-02)*

**The copy to stereo: the rigs' references, and answering review.** The rigs'
own references are committed from CI's candidates for fabbc12, where the suite
failed only for their absence (11 "no reference" in `test_convert.py`), every
guarantee test passed, and all 12 v1 rows sounded the same against the renamed
`.v1-mono.yaml`. `config/sound/<rig>.yaml`, twelve, as calibrated, except
`electric-octave-up.yaml` and `electric_board.yaml`, which calibrated at
0.0001 dB and about 0.003 dB: both render non-deterministically in this
container (30 Oct; a NaN render of electric-octave-up twice on 2 Nov), so
they carry the v1 references' hand-set 0.01 dB band and level and the same
note. Ten `.v1-mono.yaml` gain their per-channel levels (schema 2), checked
against the candidates: every other measurement and every tolerance
identical, the committed note kept. electric-octave-up's and electric_board's
v1 candidates measured differently within their tolerance, so those two stay
as they were, schema 1. To watch: `electric-delay.yaml` measures a delay of
19440 samples where its v1 reference measures 0. Channel 0's strongest path
is now the delay's echo, likely because the delay is fed on both sides; it is
unverified, and the reference fails on delay alone if the dry signal and the
echo ever swap places, as electric_board's note already warns for its own
delay. A channel's level below -200 dBFS now counts as silent when comparing
(`nulltest.SILENCE_FLOOR_DBFS`): the v1 right channel is float residue near
-279 dBFS, which could move by decibels for nothing.

Review of ba0f918..fabbc12, ten findings, each with a test
(`test_stereo_compile.py` unless said). (1) **A pair left apart**: an add,
remove or move of a mono plugin is two commands. If the second fails, the
first is undone (plugin removed again, copy put back where it was, plugin
moved back in front of its copy), and if that fails too, the error says what
the chain holds. A copy with no plugin before it, the stray that leaves, may
then be moved or removed. Each path is tested against a fake graph that fails
the commands named. (2) `apply_to_chains` stored `step_units`' None and
raised TypeError on the next step; it now raises ValueError naming the step.
(3) `read_ports` took `str.isdigit`, which accepts "²" and "٣", and then a
bare ValueError crashed every compile and GET /library. It now checks ASCII
digits, raises PortsError with the line, and an unreadable file is a
PortsError too. (4) The diff's `stereo` restart ran before replacements were
dropped, and named a changed table for a running rig compiled before the
copies existed. It now runs after them, and that case is `stereo_missing`,
said as what it is. (5) A rig that did not compile exempted its v1 config's
`.v1-mono` references from the orphan check; now only its own
(`test_render.py`). (6) `compile_rig(routing_only=True)`, and
`spec_of(routing_only=True)` for the patchbay and SAVE's source check, need
no table and make no copies. SAVE's check leaves the copies out of the
running config's names. The renders and the probes keep the copies, since
Sushi loads their chains (render.rig_channels renders what `up --rig` loads,
so it is not routing-only). Each docstring says which kind. (7) The refusal
for moving a copy reads "... is 'comp''s copy to stereo, which moves with
'comp': move that instead", and for removing one "... removed with 'ts':
remove that instead". (8) `heard`'s docstring names the rig's own
references. (9) `live.plan_move` is removed; its position tests now run
against `decide_move`, and cli uses `render.v1_reference_path`. (10)
`apply_to_chains` removes by `stereo.units`, as `check_remove` does. **Not run
against a live Sushi**: every undo above, and `get_processor_id` for an added
processor's id. *(2026-11-02)*

**Record from the web UI: the live test's findings.** The first RECORD on the
rig (`RESULTS-ui-2026-11-02.md` in PR #132) was refused every time:
`cannot record ui-take-1: the capture engine did not start: no port called
'Audient iD14:capture_AUX0' (for board-dry.wav) is in the graph; output ports
in the graph include: ... Audient iD14 Multichannel:capture_AUX0, ...`. **Two
port readers disagreed.** The machine file names a port by its PipeWire alias,
which the patchbay matches (`live_port_nodes`) and must keep matching, so the
file is unchanged; `capture.missing_sources` looked that alias up among JACK's
names, which for an ALSA device are `<node.description>:<port.name>`. Sushi's
ports, whose alias and JACK name coincide, were found, so only the dry taps
failed. Now a take still names its ports as the machine file does, and at each
RECORD `CaptureEngine.start` reads `pw-dump` and resolves them through
`patchbay.jack_port_names` (`resolve_port`, shared with `resolve_nodes`, then
`LivePort.jack`, from `jack_client_name`: description, nick or `node.name`,
prefixed by a differing `application.name`, as pipewire-jack names a client,
read from its source and not run), checks those names against JACK's list, and
links them; what was linked is `capture.engine.sources` in take.yaml. A JACK
name more than one node would carry is refused rather than guessed. The places
that turn a machine-file port into a JACK port were the capture engine alone
(`rig_stems` plans by alias, the listener and `sushi-rig recorder` build the
engine with `record_session`, and the amp's `guitar_port`, the patchbay, the
tuner tap, `rig.wait_for_links` and the probes name aliases, `pw-link` names
or Sushi's and NAM's own ports, never a JACK name); `doctor` is the second
caller now. The fakes listed the alias as a JACK name and satisfied both
spellings: `tests/jack_fake.py` pairs the real `pw-dump` capture with the JACK
names the rig's refusal listed, and the whole-take test in
`test_record_session.py` runs guitar_vocal through the real engine on them,
checking the dry stem holds the guitar's port. Eight more: (1) **doctor's
`record-ports`** plans the running rig's take as the recorder does and
resolves it by the same call, so it fails when RECORD would at that step, and
names each JACK name; a test runs one plan through both on three graphs. (2)
**A failed take is `complete: false`**: `finish_take` writes it so beside a
capture error (an engine or recorder that did not start, a writer that
stopped); an engine that would not stop is `stop_error`, the take whole;
`take check` says "nothing was recorded" of a take with no frames and names
`complete: true` beside a failure in an old take, and the takes list does not
call one whole. (3) **`'master_return' returned no parameters`** about once a
second: the compiler's send and return are not mentioned, anything else once
per processor per process. (4) **A crashed child is on both screens**, in the
last error's box, naming it and what it means ("the tuner (fmit) was killed by
SIGTERM ...; sound is unaffected; there is no tuner. Restart the rig to bring
it back"), and so are the supervisor's problems (`rig.js` `crashProblem`;
Chromium, both screens). (5) **A one-knob save is one line** (#117):
`fold_state` keeps the file's own value when the capture's is the same number,
and a float stays a float, tested by saving one knob into a copy of
electric-chorus-2 and accustomed. (6) **Doctor's unchecked patchbay item** with
the rig up says which process is absent and why (the agent's crash record,
which the command asks a running agent for; the state file's pid; or a child
not started), with `sushi-rig restart` and not `up`. (7) **`verify
<rig>.yaml`** compiles a rig file of `config/rigs/` as `up --rig` does
(`rig.compile_named_rig`) and checks that, chosen over refusing since the
compiled file lives under the runtime directory; any other YAML, or a file
that is not JSON, is a sentence saying what to pass. (8) **The amp is named by
its file** everywhere (`amp_live` `name` is the stem, the metadata name is
`declared`, shown as what the file calls itself); the UI fake's models now
call themselves something other than their files, as the rig's do. **NOT RUN
ON THE RIG**: RECORD on the stage screen and `sushi-rig take check` on what it
writes is the test, and whether `jack_client_name` names every device as
pipewire-jack does past the two spellings observed, whether a take's eight
columns keep up, and doctor's agent query and wording with a real crash, are
all for it to say. *(2026-11-02)*

**Record from the web UI: answering review of the port fix.** Nine findings.
(7, the main one) **Ports are found through JACK's own aliases, not a
prediction of JACK's names.** The rig's refusal came from comparing the machine
file's names with JACK's port names alone; pipewire-jack gives every port
aliases, and its own port lookup matches them. The engine now matches each
column's machine-file name against the name and aliases of each port its own
client lists (`capture.jack_ports`, `match_sources`), at RECORD; a name no port
carries, or more than one does, is refused with every port and its aliases
listed (the rig's refusal cut the list at eight). Gone with it:
`patchbay.jack_client_name`, `jack_port_names`, `LivePort.jack` and the
per-RECORD `pw-dump` subprocess, which also settles (1) the uniqueness rule
that refused a port whenever two nodes shared a description, though
pipewire-jack renames only duplicates of different clients (the iD14's
pro-audio profile, whose sink and source share "Audient iD14 Pro", would have
refused every take), and (8) the latency and stall a pw-dump added to a take's
start. `patchbay.resolve_port` stays, as one port's half of `resolve_nodes`.
doctor's `record-ports` lists JACK's ports in a child under `pw-jack`
(`capture.list_jack_ports`, running `python -m sushi_rig.capture`, which lists
with `jack_ports`) and matches with `match_sources`; where no client can be
opened it is "needs JACK", unchecked. `tests/jack_fake.py` lists ports whose
name is `Audient iD14 Multichannel:capture_AUX0` and whose aliases include
`Audient iD14:capture_AUX0`; **that alias list is a guess until seen on the
rig.** (2) An unexpected error planning a take in `record_check` is that
check's fault, not the end of doctor. (3) and (4) A crash record carries its
run (`pgid`, `started_at`, stamped by the supervisor) and is the running rig's
only when they match the state file (`supervisor.same_run`; `sameRun` in
rig.js): doctor no longer blames an earlier rig's crash on this one, and the
page shows an earlier run's crash last, muted, with nothing to restart. (5) An
old take's "the capture engine did not stop cleanly" in `capture.error` is read
as a stop failure (`take.stop_failure`), whole and complete, as `stop_error` is
now. (6) `verify` refuses a `.yml` rig file, since `compile_named_rig` loads
only `<name>.yaml`. (9) What each child is and what its exit means is
`supervisor.CHILD_ROLES`, carried in every exit record as `label` and `means`;
doctor words an absent child with `child_label` and `how_it_ended`, which
`crash_message` uses too, and rig.js shows the record's own words and keeps no
copy. **Rig check, before anything else is trusted**: with the rig up, run

    pw-jack jack_lsp -A | grep -A3 capture_AUX0

and paste the output here. If `Audient iD14:capture_AUX0` is not among the
aliases printed under `Audient iD14 Multichannel:capture_AUX0`, the engine
refuses every take (saying so, with every port listed) and this fix comes back.
Then RECORD on the stage screen, `sushi-rig take check` on what it wrote, and
`sushi-rig doctor` with the rig up (`record-ports`). None of it has run on the
rig. *(2026-11-02)*

**Hygiene pass: facts the later work made untrue** *(2026-11-03)*. No new
behaviour. (1) `requires-python` is `>=3.11`, as the agent's supervisor,
CI (3.11 and 3.13) and the rig (3.14) already were; the runtime 3.10 refusal in
`Supervisor.up` is gone (its reason, `process_group`, stays as a comment), the
three `skipif(version_info < (3, 11))` marks in test_supervisor,
test_agent_record and test_recorder_process are dropped, and test_ui imports
`tomllib` outright. The recorder_process comment and test that called 3.10 "the
floor" now say what 3.11 does (it never keeps a daemon thread). (2) README's
file tree: `Patchbay/Default.qpwgraph` and `Test_1.qpwgraph` are hand-made
qpwgraph sessions added in #67 and read by nothing in `tool/src` (only
`rig.qpwgraph` is), and are described so; `electric_stereo` stays listed under
`config/src/` because that source is tracked, with a note that its built
config is in `retired/`; `stereo` was missing from the module list (45
modules, not 44); `docs/ui/` and `spikes/live_rig/` were missing from the tree.
(3) README's "`LIFECYCLE_TIMEOUT`, as when the agent ran them as the CLI" is now
`supervisor.LIFECYCLE_TIMEOUT` (the constant exists in `supervisor.py`; the
earlier entry's "gone" meant gone from `cli`). Checked and found already true,
so unchanged: nothing says undo is missing; "the listener constructs one" is
correct (#57); no README or docstring says a rig plays left only except as the
dated 2026-11-02 account of the bug and v1 configs; no TypeScript or Vite
(README and `ui/__init__.py` say plain files, no build step); no `run_cli`.
Earlier entries above still say `run_cli` and `LIFECYCLE_TIMEOUT` are gone and
mention 3.10; they are history and were left. Not run: anything beyond the
test suite.

**Hygiene pass, addition: lilv collections on Python 3.13** *(2026-11-03)*.
`lilv.Collection.__iter__` returns an `Iter` with `__next__` and no
`__iter__`; on Python 3.13 a comprehension or `sorted()` over it raised
`TypeError: 'Iter' object is not iterable`, which failed 9 `test_probe` tests
here once python3-lilv 0.24.22 was installed (CI's fast jobs have no lilv, and
its container runs 3.12, so it never saw it). `probe._each(collection)` now
walks a collection with `next()` on `iter(collection)` and never needs the
iterator to be iterable; every walk of a lilv collection in `probe.py`
(`_unit_symbol`, `_port_scale_points`, `describe`'s `get_value` reads, `probe`,
`parameter_units`) and `plugins.plugins_on` goes through it, and the loop in
`test_library` uses it. `test_stereo` only calls `get_by_uri`, so it needed
nothing. `tests/test_lilv_each.py` pins it with fakes shaped like lilv's, with
no lilv installed. Checked: `test_probe.py` on python3.13 with the real lilv,
22 passed, 6 skipped. **The rig's Python 3.14 is unverified**: not run there,
and whether its lilv has the same `Iter` depends on its version.

**Live chain edits: undo an add or a remove, and save them (#32).** The rest of
the milestone's agent side: add a plugin from the library, undo, save.
(1) **Undo of an add** removes what it added, its copy to stereo with it,
through the remove route's own path (`Agent._apply_remove`, shared now), and
is `409 stale` unless the track is exactly the `chain` the add left, which
the add's entry now records with its `copy` and `defaults` (the plugin's
values read straight after the add, `live.read_live_values`). (2) **Undo of a
remove** adds the plugin back through the add route's path (`_apply_add`),
after the unit it followed in the chain before or first if it was first
(`place_undo_remove`), with its copy, then sets every value and the bypass
the remove now records (read just before it; a remove whose values cannot be
read removes nothing). A predecessor or track gone, or a name taken, is
`stale` with the reason, never another place; a value Sushi refuses removes
the plugin again (`502`, nothing put back). Each undo is logged shaped as
what it applied, `of` naming the op undone. (3) **Save** writes the chains as
they run: the agent passes its log's adds and removes since the rig came up
and the last switch (`agent.live_edits`) to `save_rig` and
`rigfile.fold_state`, which writes an added plugin as `name`, `uri`,
`bypassed: true` if so and only the values off its defaults
(`added_entry`, and so on later saves), drops a removed one's entry with its
comments, and still refuses what the log does not explain as a capture of a
different rig; the CLI and the panel's SAVE, with no log, refuse as before,
saying so. **How "added live" is told from "a different rig": the log.** A
processor the file lacks is written only if the log added it to the track
the capture has it on; a file plugin a captured chain lacks is dropped only
if the log removed it from that track; the log never changes a capture, only
explains it. A name removed and added back with the file's URI is the file's
entry. (4) yamlmerge: removing a chain's **first** entry now takes the
comment directly above it, as a reorder always did (a heading a blank line
sets apart stays), so the same save drops the same comments whether or not a
plugin moved; `test_the_first_plugin_can_go...` and review finding 1's test
say so now. (5) **UI**: unsaved lists "added X to <track>" and "removed X"
(copies never), read by entry shape so an undo needs no special case; tested
in Chromium against `ui_fake` (`UiRig` takes adds and removes;
`Served(library=fixture_library)`). Save diffs tested on copies of
`accustomed.yaml` (exactly the three edits, with and without comments
written in), `guitar_vocal.yaml` (flow entries) and `electric-clean.yaml`
(an empty master). **NOT RUN against a live Sushi**: `read_live_values`, that
a processor added live starts at its defaults and un-bypassed, the values set
on a put-back plugin (acknowledged, not read back), and every undo and save
path here, shown against the fakes only. *(2026-11-03)*

**Live chain edits: answering review.** Nine findings, each with a test.
(1) A plugin removed from one channel and added to another under the same
name and URI vanished from the save, which said it worked: `fold_state` now
keys what the file holds on (track, name), so it is a new entry on its new
channel. (2) A chain whose baseline the log lacks (a move logged with no
chain) is one "unknown → chain" row again, not every plugin "added". (3) A
timeout or a full pool (504, 503) while a removed plugin is put back runs
the same take-back as a refusal (`Agent._take_back`): removed again, `502`
saying what the track holds; the stuck call keeps the connection open until
it returns (`_keep_pending`). (4) A plugin put back is bypassed by the very
next command after its add, set, then given the bypass it had (on if
unknown), so it is not heard at its defaults; the add itself takes no
bypass, so the gap is one command. (5) A defaults read after an add that
times out logs the add with `defaults: null` and a note, instead of leaving
an unlogged plugin. (6) The yamlmerge rule that a removed first entry takes
the comment above it is a chain's only (`_is_chain`: a named list under a
`chain` key), in a plain removal and a reorder; the comment above a rig
file's first channel stays. (7) A remove logs its chain as `units`, grouped
with Sushi's uids as `check_remove` grouped it, and its undo uses that; today
`stereo.units` pairs a copy by its name either way, so the record and a
regrouping agree, and the test pins that the record is what is read. (8)
"removed X from <track>". (9) `live_edits` walks the log back from the
newest entry to the newest save, switch or the run's start, comparing log
times as strings with `since` parsed once; a save's entry carries the
plugins added live it wrote (`args.added`, with defaults), which the next
save starts from, so a second save still writes only values off defaults.
**NOT RUN against a live Sushi**, as before. *(2026-11-03)*

### 🟡 electric-octave-up's NaN flake is a plugin bug, in gx_detune_ (2026-11-03)

CI's container job failed three times on 2 Nov with `electric-octave-up.json
rendered unusable audio: non_finite: ...`, NaN from frame 15296, 57536 and
202688, and passed each time it was re-run. All 193 rig-container logs were
read: those three are the only NaN renders, all electric-octave-up.

**Measured in CI** (`tool/tests/test_render_spread.py`, 997dd73, draft PR
#122): forty renders of each, with the null tests' sweep. Spreads are max −
min over the finite renders, dB; `dist` counts renders that differ bit for
bit.

| what | NaN | dist | rms | peak | 250–800 | 800–2500 | 2.5–8k | first NaN (mod 256) |
|---|---|---|---|---|---|---|---|---|
| electric-octave-up (rig) | 0 | 3 | 0.00003 | 0.00050 | 0.00001 | 0.00001 | 0.00030 | |
| electric-octave-up.json (v1) | 1 | 12 | 0.00002 | 0.00173 | 0.00001 | 0.00002 | 0.00011 | 12992 (192) |
| electric_board (rig) | 0 | 3 | 0.00011 | 0.00103 | 0.00030 | 0.00043 | 0.00412 | |
| gx_compressor alone | 0 | 1 | 0 | 0 | 0 | 0 | 0 | |
| 3BandEQ alone | 0 | 1 | 0 | 0 | 0 | 0 | 0 | |
| gxts9 alone | 0 | 1 | 0 | 0 | 0 | 0 | 0 | |
| gx_detune_ [octave_down] alone | 0 | 7 | 0.06920 | 0.31975 | 0.12829 | 0.09810 | 0 | |
| gx_detune_ [octave_up] alone | 1 | 28 | 0.00001 | 0.06433 | 0 | 0 | 0.00013 | 12736 (192) |
| gx_chorus_stereo alone | 0 | 1 | 0 | 0 | 0 | 0 | 0 | |
| lcrDelay alone | 0 | 1 | 0 | 0 | 0 | 0 | 0 | |
| a-reverb alone | 0 | 1 | 0 | 0 | 0 | 0 | 0 | |
| MaGigaverb alone | 0 | 1 | 0 | 0 | 0 | 0 | 0 | |
| rig, octave_up DETUNE 0.99995 | 0 | 6 | 0.00004 | 0.00051 | 0.00002 | 0.00002 | 0.00048 | |

Each plugin alone is the rig's own settings, unbypassed, compiled on a mono
channel. Every finite render of the three configs was within its reference
(0 of 40, 0 of 39, 0 of 40 outside); the candidate setting was outside in 40
of 40 (rms −0.151 dB, peak +0.468 dB, 20–80 Hz +0.083 dB). Threads, read from
/proc during one render: 15 seen, and all the CPU (0.16 s) on one `sushi.bin`
thread.

**The cause.** guitarix 0.46.0's gx_detune_ (`detune.cc`, `smbPitchShift`)
allocates `fpb` and `expect` with `fftFrameSize2` floats and reads index
`fftFrameSize2` of both in every hop, one past the end. Whatever the heap left
there is added into the Nyquist bin's running phase; when it is NaN, Inf or
large enough to overflow, the phase is NaN, the inverse FFT spreads it, the
overlap-add keeps it, and the output is NaN to the end. Only a shift of 2 or
more writes that bin: electric-octave-up's octave up does; the octave down,
and electric_board's two detunes at no shift, do not. The non-determinism is
mostly the plugin's `FFTW_MEASURE` plans, chosen by timing; the stray value
changes the bits too. Only electric-octave-up and electric_board run the
plugin unbypassed, which is the "not explained" of 30 Oct above: every other
config carrying it has it bypassed. The other suspects do not hold: every
other plugin of the chain, both reverbs included, renders the same 40 times
in 40; Sushi's offline frontend renders on one thread (its source:
`_run_blocking` on the calling thread, before the event dispatcher that runs
LV2 workers is started; and /proc above); denormals are flushed by Sushi and
by guitarix both. Every NaN recorded, in CI then and now and on the bench,
started 192 frames past a multiple of 256: a hop boundary of the pitch
shifter.

valgrind 3.22, the plugin alone: `Invalid read of size 4 ... 0 bytes after a
block of size 1,024 alloc'd`, four times, two in each of the two blocks. A
bench host running the plugin alone as Sushi does (`tool/spikes/gx_detune_nan/`,
Ubuntu 24.04, the same packages):

| | renders | NaN | distinct |
|---|---|---|---|
| as it is | 210 | 2 | most |
| `fpb`, `expect` padded with 0 | 360 | 0 | many |
| `FFTW_ESTIMATE` forced | 140 | 6 | many |
| padded with 0 and `FFTW_ESTIMATE` | 140 | 0 | 1 |
| padded with NaN / 1e37 / 1e36 | 3 each | 3 each, from frame 2240 / 11200 / 92352 | |

**Containment, (c).** No setting removes the cause within the tolerance: the
one that keeps the Nyquist bin unwritten, DETUNE a tenth of a cent flat, is
the candidate above, 0.15 dB off. No render-side fix is legitimate either:
padding the heap or forcing `FFTW_ESTIMATE` would make the renders something
the rig is not. So `render.measure` renders a NaN once more, only when the
config runs gx_detune_ unbypassed and the NaN starts on its hop grid
(`render.detune_nan`); any other NaN fails at once, and a second fails
saying what the first looked like. It says "retried after a NaN" every time:
beside the channel and in a summary at the end of `nulltest`, at the end of
the pytest run (the parity test, `spread_table.RETRIES`), as a warning to a
caller with nowhere to put it, and as a warning annotation on the check run.
The test above stays, asserting that every NaN is that one. **No config is
changed**: the retune is Sonny's decision. The spike folder's README holds
the reproduction, the evidence and the fix to suggest upstream (`new
float[fftFrameSize2 + 1]` for both; `FFTW_ESTIMATE` or wisdom; three smaller
valgrind faults); **not filed**. The CI time added is about 70 s (the suite
step went from 3m05s to 4m10s; the renders are 0.07 to 0.25 s each).

**On the rig**: the same bug is there. Each load of electric-octave-up risks
a NaN from some seconds in until it is loaded again: 2 in 120 renders of an
octave up in CI here, 2 in 210 on the bench, about 1 to 2 in a hundred. If
the octave-up goes silent mid-set, `sushi-rig restart` (README, the known
issue). **Not tried on the rig**: what a NaN sounds like through PipeWire,
and whether bypassing the octave would bring the sound back. *(2026-11-03)*

**The NaN retry: answering review.** Ten findings, each with a test
(`test_render.py` unless said). (1) A retry with no list to go into is printed
on stderr every time, `RETRIED-NAN: ...`, as well as warned: a warning alone
shows once per call site, and not at all under `-W ignore`. (2) A grid frame
alone is not the bug's signature, since 192 mod 256 is also a chunk boundary:
`detune_nan` now also requires every sample from the first bad frame to the
end to be non-finite on each channel that carries the octave (the left, and
the right too when the compiler's copy to stereo follows it). A 64-frame burst
at frame 2240 fails without a retry, as does NaN on the left alone of a copied
octave. (3, 4) The job counts `^RETRIED-NAN: ` lines, which only the
reporting code prints and only once per retry (nulltest's summary, pytest's
end of run), so tracebacks and the lines beside each channel are not counted;
the annotation's title carries the count (`test_workflow_retries.py`). (5)
`measure` reads the config against the rig root, where Sushi runs, and a
config it cannot read is an error naming it, not a retry skipped. (6) A retry
made before a channel failed is printed beside the failure. (7) The 520-render
table is opt-in, marker `spread`, deselected (not skipped) unless
`SUSHI_RIG_SPREAD=1`; every run renders gx_detune_ an octave up alone five
times instead, with the same assertion, about a second. To print the table:
`docker run --rm -e SUSHI_RIG_SPREAD=1 sushi-rig-ci pytest -rs -m spread`.
(8) One lookup of the first non-finite sample, `analysis.first_non_finite`,
for `check_finite` and `detune_nan`. (9) The spread test computes each
render's mask once and writes its stimulus once per target
(`render.prepare_stimulus`, `render_offline(prepared=...)`). (10) The
bypassed-or-absent test now uses its parameter. *(2026-11-03)*

**The New rig screen: a rig of channels made, and a channel added or moved,
from the web UI.** Phase 2's "a 'new rig' flow that asks how many channels,
mono or stereo for each, and which input each listens on, and refuses past the
8-channel ceiling with the reason". On the agent: `GET /machine/roles` (each
role's ports, `mono_to_stereo`, the widths it can feed and whether it can take
the master, each as the patchbay answers, which of the running rig's tracks use
it, and the ceiling as the compiler refuses a fourth channel), `GET
/rigs/<rig>/channels`, `POST /rigs/new` (a new `config/rigs/<name>.yaml`,
master on `monitor-out`, chains empty unless `from: {rig, channel}` copies a
channel's chain and `level:`), `POST /rigs/<rig>/channels/add` and `POST
/rigs/<rig>/channels/<channel>/input` (in place through `write_rig`; on copies
of guitar_vocal, electric-chorus-2 and accustomed an add changes exactly the
channel's four lines and an input change exactly its one or two). **Every
check is the compiler's**: `rig.compile_rig_draft` parses, compiles and wires
a draft offline exactly as `up --rig` does, against the run's machine file,
and is pinned to give what `compile_named_rig` gives for each committed rig.
Found on the way: **`compile_named_rig` alone does not know the roles**. A
channel on a role the machine file lacks, or stereo on a one-port role without
`mono_to_stereo`, compiles cleanly and is refused only by the patchbay at
`up`; so the draft is wired too, and the patchbay's channel-form refusal of
stereo on one port now says what to declare, as its bus form did. Refusals are
409 with those words and a code (`rig_problem`, `name`, `taken`, `no_source`,
`no_channel`); a missing role comes with the lines to add (`machine_hint`), and
**the machine file is never written**. Two channels may share an input.
Choices: **an edit of the running rig's file is refused while the agent saw
unsaved changes** (`unsaved`) or the panel runs (`panel`), since the edit plays
only after a restart from the file, which would drop them; Save still works
after an edit (a capture says nothing of a track the rig lacks, so the file
keeps the new channel: the brief's "Save refuses a capture whose channels
differ" is not what `fold_state` does for an added channel), so a refusal costs
one Save and a warning would have lost the work at the restart offered beside
it. **Remote callers** as `/rig/save`: no loopback check, since Save writes the
same files without one. **`from` reads the source file as it stands**, not
git's commit of it (a saved, uncommitted tone is the one heard), and says what
git says of it; worth having for the new-rig flow (a vocal channel started
from guitar_vocal's), limited by Sushi's one namespace for processors: two
channels copied from one chain are refused by the compiler for their
duplicate names, and nothing renames them. Direction (input or output) is read
from a role's name, since the machine file does not say. Writes take the
lifecycle lock (`busy`) and, for the running rig, the live lock; never
committed, the answer giving the commit and the file's git state. On the page:
"New rig…" under the rack's picker opens `#new-rig` (name; per channel a name,
an input picker showing each role's port, mono or stereo with stereo offered
only where the role can give it and the patchbay's reason where not, "start
from"; Add channel up to three, then the compiler's arithmetic; Create, then
Start or Switch to it), and the rack's INPUTS lists the running rig's file's
channels with Change input and Add channel, each offering the restart (with a
confirm: the sound stops). Nothing on the stage. Tested: every route against
real rig files in tmp and the real compiler (each refusal, a shared input, the
ceiling, stereo on one port, busy, unsaved, panel, the run's own machine
file); browser tests against `ui_fake` (`UiSave` now has a machine file and a
running config that is the real compile, and a restart that brings a new
channel up as an empty track). **NOT RUN AGAINST A LIVE SUSHI, and no rig made
this way has been started on the rig.** *(2026-11-06)*

**The New rig screen: answering review.** Ten findings, each with a test
(`test_agent_rigfiles.py` and `test_ui.py` unless said). (1) **The offered
restart could lose live work**: a knob turned after an edit was dropped by
the restart the edit offered. `POST /rig/restart` itself now refuses (409
`unsaved`, naming the newest change) while the agent saw changes no save has
written, unless `{"discard": true}`: the page's restart after an edit, the
picker's and the CLI's alike. The page shows the refusal with "Restart
anyway, dropping them" as a second tap; the CLI gains `restart --discard`
(`test_agent_client.py`). Not refused with Sushi's process gone (the work
went with it, and recovery must not wait) or with the panel running (the
agent cannot see it). Stop and a switch still drop unsaved work, as before.
(2) **Restart and switch dropped the run's machine file**: drafts were
checked against the state file's `machine`, but `restart` and **every switch
by restart** (`switch_steps`) ran `up --rig`, which read this host's file.
`restart_arguments` now carries `machine`, `up` and `prepare_launch` take it
(`up --machine`, CLI `--direct` only, since the agent takes no path from a
request), and `switch_steps` passes it (`test_agent.py`'s switch tests now
expect it; `test_rig.py`, `test_supervisor.py`). (3) `machine_hint` gives one
line per role, satisfying every use; pasted into the machine file it
validates and the rig compiles. (4) What git says of a written file is read
after the lifecycle lock is let go, within `SAVE_TIMEOUT`; past it the answer
says git is not known. (5) A hand-written `master: monitor-out` is the
compiler's refusal, not a 500: `machine_hint` reads the file defensively,
and a failure in it never replaces the refusal. (6) A new rig that moves
Program Change numbers says which rigs moved, before and after, in the answer
(`programs`) and on the page; the order rule is unchanged. (7) A poll that saw
the run change no longer loses an edit's answer: the write in flight and the
last result are kept across the reset (the browser test fails on the old
code). (8) Save and the rig files share one off-loop write
(`_write_off_loop`). (9) One probe (`rigedit._probe`). (10) One walk back to
the newest save, switch or run start (`since_baseline`) for `live_edits` and
`unsaved_entries`; `freshWiring` is the page's one literal. **Still not run
against a live Sushi.** *(2026-11-06)*

**The record button's first live run: one socket, three names, and the record
path used the wrong one.** The thing written down as unknown on 2026-11-02 —
"whether the machine file's port names (as qpwgraph shows them) are what a JACK
client sees through `pw-jack`" — is answered, and the answer is no. Three takes
were refused on the rig, each with `the capture engine did not start: no port
called 'Audient iD14:capture_AUX0' (for board-dry.wav) is in the graph`, and
each left a folder of 58-byte stems: headers, no audio. `ui-take-1` of
2026-11-02 holds the same, so no take has ever captured a sample. **A port is
named three ways.** `port.alias` (`Audient iD14:capture_AUX0`) is what qpwgraph
shows and what the machine file and the saved patchbay use; `pw-link -l` prints
`<node.name>:<port.name>`
(`alsa_input.usb-Audient_Audient_iD14-00.multichannel-input:capture_AUX0`); and
a JACK client through `pw-jack` sees `<node.description>:<port.name>`
(`Audient iD14 Multichannel:capture_AUX0`). For an ALSA device all three
differ, because the alias carries the node's *nick*, which every profile of the
device shares — the same fact `patchbay.py` already records as the reason an
alias cannot identify a node. For Sushi all three are `sushi`, which is why
nothing caught this until a take needed a physical port: the processed stems
and the master would have recorded. Verified on the rig by registering a JACK
client of our own and listing its ports, and against
`tests/fixtures/pw-dump-rig.json`, which gives the same mapping. **The fix.**
`patchbay.jack_port_names(dump, "out")` is the third naming, beside
`live_port_names`' second, from the one reader of the dump's ports; it is
composed from `node.description` falling back to `node.name` and never the
nick. `transport.jack_port` resolves each of a plan's ports through it, and
`rig_stems` does so *before* its checks, so the consecutive numbering and the
two-stems-on-one-port check are made on the names that will be linked.
`plan_for_run` reads the graph at every RECORD (`_live_jack_names`), so a device
back under another profile is resolved afresh. Forgiving by design: a port the
graph does not have is left as written — `up` starts the listener before Sushi,
so a plan made then sees no `sushi:` port, and the engine's own check names what
is there — and a `pw-dump` that is missing or hung gives an empty map rather
than stopping a take. Only ambiguity is refused, an alias two live nodes answer
to, because either would be a guess at which socket the player plugged into.
`take.yaml` now records the name the column was really linked from. Twelve tests
(`test_patchbay.py`, `test_record_session.py`), and the suite's constructed
ports now carry the `port.name` every real dump has. **Still not verified: a
take that captures audio.** Nothing has been linked yet, so the engine's
activate/connect order, the link read-back and eight columns on the rig remain
untested; see `capture.py`. Found while troubleshooting a failed record on the
rig, not by review. *(2026-11-06)*

**The first take that captured audio.** `take-20261106-203817` on the rig, two
hours after the three that were refused: electric-chorus-2, five columns,
1178368 frames (24.6 s at 48 kHz), `take check` ok, and the dry tap recorded
from `Audient iD14 Multichannel:capture_AUX0` — so the resolution above is
proven end to end, by a take and not by a plan. Clean on both witnesses: 0 lost
frames, no dropouts, no unrecorded episodes, `silent_blocks` watched and empty,
and 4603 blocks at quantum 256 with 0 xruns, no quantum change, nothing
off-quantum or skipped, no push errors. **The one thing worth watching: the
slowest callback was 10174 us against a 5333 us budget**, 1.9× over, with no
xrun and nothing lost — against the spike's worst of 1344 us over three runs.
Unexplained, like the single 5774 us block the spike saw once; it is the margin
that would become a dropout under load, and it is now a second data point
rather than a story about one. `capture.py` carries both. **Still not verified:
eight columns** (this was five; guitar_vocal is eight and the spike's callback
evidence is six), and a **stereo dry tap** — whether a device's
`capture_AUX2`/`_3` are consecutive as `numbered_ports` assumes, which this
take's mono tap did not exercise. *(2026-11-06)*

**Knobs that can be set, volume, Revert, and the rack as a mixing desk.**
Sonny's requests after using the web UI on the rig, and five more from him
on the way (A to E below). **History:** the per-knob "was …" labels and the
itemised unsaved list are gone, since they came and went as values changed;
the one sign of unsaved work is a count on Save in a box that is always
there, and nothing comes, goes or moves as values change (a browser test
compares every element's box before and after four changes). Undo stays.
**Revert to a previous save:** every save from here (POST /rig/save, save-as
too) keeps a snapshot of the file as written, with time, rig and the commit
it sat on, in `<checkout>/.sushi-rig/saves/<rig>/` (`saves.py`), gitignored
and ignoring itself, the newest 50 per rig; the file's own commits are listed
beside them (`git log`, off the loop, with a timeout). `GET
/rigs/<name>/saves`; `POST /rigs/<name>/revert {"save", "discard"?}` writes
the point back byte for byte (a plain write: `write_rig` keeps the current
file's comments, not the snapshot's), compiled first, and plays it on the
running rig through the live switch (#112), live where it can be; 409
`unsaved` with live work unless `discard`. The page's "Revert…" lists them
with how long ago, and its confirm names what is lost. **Master volume:** in
both headers, on the master track's gain through POST /live/parameter
(logged, undone), saved as the new `master: level:` (rigfile.py: compiled to
that gain as a channel's level is to its send's; unity writes nothing, and
every committed rig compiles byte for byte as before), a live step of a
switch; −∞ then −60 to +6 dB, −∞ being the gain's −120 dB floor; usable
while locked, no confirm. **Knobs:** a vertical drag of 320 px for the whole
travel with the pointer captured, shift or a second finger a tenth; the wheel
a notch at a time (about 1 % of the range, rounded to 1, 2 or 5 × 10ⁿ),
preventing page scroll only over the control; arrows, PageUp/Down ×10,
Home/End; the value a text field (click selects, Enter or blur commits,
Escape cancels, lenient, clamped, exact; nonsense refused in place; a focused
field is never overwritten by a poll); whole display units sticky (caught
within 0.15, held to 0.35 on a drag; a scroll snaps without holding; a 0–1
parameter with no unit held to hundredths; fine never snaps). The amp's
faders and every volume take typed values and the wheel. All decisions are
pure in rig.js and tested. **(A)** The rack's inputs always say why they
cannot be edited (no rig; a v1 run) and New rig… is offered whatever runs.
**(B)** The page and `/ui/*` are served `Cache-Control: no-cache`, so a
browser revalidates against the ETag and never runs a stale app.js. **(C)**
Each channel's volume (its send's gain, `level:`) is the same fader as the
master's, on the rack and the stage, locked or not, replacing the small
"send to master" knob; a channel a MIDI blend drives says "driven by
<control>" and cannot be set from the page (the pedal would undo it, and a
save does not write it; `rigfile.blend_controls`, on `GET
/rigs/<rig>/channels`). **(D)** The rack is a mixing desk: channel strips on
the left (name, a quiet input line with Change input and Add channel, the
volume large), the chains and amp in the middle, the files (rigs, New rig,
start/stop/switch, Undo, Save, Revert, takes) on the right, the master in the
header; at phone width they stack in that order. **(E)** The compiler's
copies to stereo are recognised by uid, reserved suffix or role before any
role `/live/plugins` gives, and shown nowhere; the plugin before one has a
small "mono" badge, amber with "after <stereo plugin>: this collapses its
stereo width" where it follows one, from plugin-ports.txt via `width` on
`/live/plugins`. Tests: `test_agent_revert.py` (real rig files, git, the real
compile and the real live switch over `RigLive`: save, change, save, revert
to the first, and file and rig match the first save), `test_rigfile_master.py`,
`test_ui_knobs.py` (pure and browser), `test_ui.py` updated. **NOT RUN AGAINST
A LIVE SUSHI:** the master track's gain (range read from parameter_info,
recorded from 1.3.0's source), a revert's live switch into the rig already
up, a blend's fader against a real pedal, and the knobs' feel on the rig's
touch screen. *(2026-11-07)*

**Knobs, volume and Revert: answering review.** Seven findings and three
smaller ones, each with a test (`test_ui_knobs.py` and `test_agent_revert.py`
unless said). (1) A value field committed its stale text on blur when the
value had moved under it (the wheel, a pedal, another page): only typed text
is committed now; untouched, the field shows the value again. (2) The
channel strips were one region keyed on the agent's busy state, an edit's
answer and the forms, so a save from another device ended a fader drag: the
column is now three parts patched apart, each strip's input line on its own,
the faders rebuilt only when the channels change and kept while a command
runs; the faders have names for `refocus`. (3) The wheel was taken over a
knob's label and text, and over a fader that could not be set, so scrolling a
rack stopped at the first knob and turned it: it is taken only over the dial
or fader, only when settable, and only after the pointer has rested 300 ms
since it arrived and since the page last scrolled, or with the focus
(`R.takesWheel`). (4) Volume steps outside −60..+6 moved against their
direction (+10 dB up gave +6): they now step toward the range or not at all,
and only −∞ sits on the −∞ notch. (5) A slow scroll could not leave a whole
number on a small range: a notch is stateless and always moves, landing on a
whole number only when it crosses one. (6) A slow git hid the whole Revert
list: the snapshots are read apart from git, and git's timeout is said in
`git_note`. (7) A save on a clock behind the last could be pruned as it was
kept: snapshots carry a write sequence, pruning goes by it, and never takes
the new one. (a) Any error from the switch after a revert's write answers
`written: true` and the reason. (b) The unsaved diff knows a copy by
`isCopy`, uid included. (c) A master strip leads to the master's chain. *(2026-11-07)*

**Knobs, volume and Revert: the re-review, and CI at phone width.** (1) A
notch or key press stuck on a float32 read-back (7 reads back 6.9999998, and
a floor put the next step on 7 again): `stepped` now works in whole steps,
taking a value within a thousandth of a step of a grid line as on it, and
`scrolled` reads the whole number it starts from the same way; a test feeds
twenty notches each way through `Math.fround` on four controls and every one
moves. (2) The strips' key no longer holds the master's plugin count (drawn
in place), so a change to the master chain rebuilds nothing; a rebuild that
must happen gives back the focus and any typed text, still to commit. (3) A
removed copy known only by its uid is known from the log's own record (an
add's `copy`, a remove's `previous.copy`). CI: at 390 px the rack was 439 px
wide on CI's Chromium. The cause found here: the desk's `.channels` rule came
after the phone rule and won, leaving the strips a 260 px column beside the
chains; the phone rule is restated after it, the header's master shrinks at
phone width, and paths in problems and code wrap. The phone test now also
checks each column is the phone's width and nothing is wider, with the
page's fonts and a wider fallback. *(2026-11-07)*

**Master green again: tests stop pinning what the rig files hold, and the CI
image gets libatomic.** Two causes, both from outside the code. (1) 2c36874
committed rigs saved on the laptop (a new rig, a second channel on
electric-chorus-2) and eight tests failed that had pinned those files:
`(72, 110)` pairs, accustomed to electric-chorus-2 as the known live switch,
each rig equal to its v1 config. The rule now, in `tests/rig_fixtures.py`: a
test may fail because the code is wrong or because a committed rig is not a
valid rig, never because a rig changed. So a test reads all of `config/rigs/`
and assumes nothing of its contents, or reads `tests/fixtures/rigs/`, the
eleven rigs as they were at c494625, frozen. `tests/test_rig_fixtures.py`
checks every committed rig parses, compiles and wires as `up --rig` does it
(all twelve do, the two-channel electric-chorus-2 and clean among them),
every frozen one still does, and that no test writes a path into
`config/rigs/`. test_rig_diff's contract runs on both sets; the count and
"restarts only for the amp or the tracks" are of the frozen rigs; of the
committed ones, a rig no distance from itself, and tracks or an amp that
differ a restart that says so (the rest of what was written here, "decided,
the same way twice", could not fail; the entry after next says what
replaced it). test_convert holds each v1 config to the conversion committed on the day
(frozen) and to what `convert` writes now, and no longer to the rig in
`config/rigs/`, whose first line says to edit it: a list of diverged rigs was
not taken, since the next save would fail it the same way. Every test that
named a committed rig reads the frozen one, and the web UI's fake serves a
checkout of them. **Tried, not assumed:** on a copy of the tree with the
saves an owner might make next (rigs deleted, renamed and added, a master
level, a third channel, another amp model and levels, an amp taken off, a
vocals-only rig, two guitars, a chain reordered with a plugin removed and
every value changed, a MIDI map) the fast suite passes; with a rig that does
not parse, one on a role the machine lacks and one naming an unknown plugin,
it fails on each by name and still runs. That trial, and reading each test
that takes every rig, found more that pinned content, fixed here: no
committed rig stated a master level
(test_rigfile_master; the page's master fader writes one), none had a MIDI
map (rigs were compiled with no controller), every rig had one track on the
guitar's role and an output pair free for the probe (test_probes: a
vocals-only or three-channel rig is refused or unprobed, and says so), each
v1 config's rig of the same name still described it
(`test_every_committed_config_has_a_source_to_save_from`), and
test_render_spread read electric-octave-up's chain as it was imported. (2)
`ci/Dockerfile`: pip resolved playwright 1.65.1 (1.64.1 on the last green
build, 2026-11-07), whose bundled node 26 links `libatomic.so.1`, absent from
a bare ubuntu:24.04, so `playwright install` died loading; `libatomic1` is
installed with the other packages. Shown here: the failure reproduced in
ubuntu:24.04, and with the package this Dockerfile builds (a stand-in for the
Sushi AppImage) through its apt, pip and the playwright step's own apt
install, as far as the Chromium download, which this sandbox's network
refuses. **Not built past that, and not run in CI.** `ui-test` is still
`playwright>=1.49,<2`: that range is what let 1.65 in, and it is not narrowed
here because no pin could be shown to work in the container. **Still red
after this, and not fixed here:** the container job's sound check. `clean`
has no reference in `config/sound/`, and electric-chorus-2, now two channels,
is looked for as `electric-chorus-2.board` and `.vocal` with its old
`electric-chorus-2.yaml` orphaned, so `nulltest --all` and
`test_every_v2_rig_sounds_like_its_reference` fail on both until references
are calibrated in the container (the job prints the candidates). Read from
the code, not run: there is no Sushi here. **The rewritten numbers in
2c36874** (`1.0` to `1` on fifteen lines of electric-chorus-2) are what a
save wrote before 709cea5 (2026-11-02, #117): that code, run here on the old
file, rewrites exactly those fifteen lines, and today's save and add-channel
rewrite none, though neither puts a `.0` back. The compiled config is the
same byte for byte either way (`emit` writes every parameter as a float).
*(2026-11-12)*

**References for the laptop's rigs, from the container's own candidates.** CI
ran on 8ef207d (run 43309457857): the fast suite passed on 3.11 and 3.13 and
the image built, playwright 1.65.1 with `libatomic1`, which is that fix
shown. The container job then failed as the entry above said it would, and
on nothing else: the full suite 4256 passed with two failures, both
`test_every_v2_rig_sounds_like_its_reference` (clean, electric-chorus-2), no
skip and no retried render; `nulltest --all` could not confirm 4 of 27, the
three missing references and `config/sound/electric-chorus-2.yaml` orphaned,
with every other config and channel "sounds the same". The job calibrated
all 27 and printed them. Added from that log, byte for byte: `clean.yaml`,
`electric-chorus-2.board.yaml`, `electric-chorus-2.vocal.yaml`.
`electric-chorus-2.yaml` is renamed to the `.board` file, which is how the
code says to treat an orphan (delete it); `electric-chorus-2.v1-mono.yaml`
stays, since `electric-chorus-2.json` is still there and still sounds like
it, and clean gets no `.v1-mono` because it has no v1 config. Checked before
committing: the board's candidate is the old `electric-chorus-2.yaml` in
every line but its `config:` name, so neither the second channel nor the
whole numbers written without `.0` moved the guitar's sound by 0.0001 dB;
the vocal's measurements are `guitar_vocal.vocal.yaml`'s exactly, the same
five plugins at their defaults; clean's sides are -24.0403 and -24.0400
dBFS. No reference of a rig that did not change was touched. Thirteen of the
other candidates are the committed files byte for byte; eight differ only in
the tolerance note's wording; `electric_board.yaml` differs by up to 0.0028
dB, inside its hand-set 0.01 (gx_detune_, as the README says); and
`electric-octave-up.v1-mono.yaml` and `electric_board.v1-mono.yaml` are
still schema 1 in the repository, with no level for each channel, where the
candidates are schema 2 with the same measurements: left as they are, and
said. **Not shown:** `verify --all` did not run (the job skips it when the
suite fails), so neither new rig has been through it; the artifact could not
be fetched here, so the three files are the log's text and not the zip's;
and the references say what Sushi rendered, not that anyone heard clean: the
amp is not in that image. *(2026-11-12)*

**Review of 8ef207d: the committed rigs had been left under-checked.** Moving
the tests onto frozen copies took away what tied a rig in `config/rigs/` to
anything; seven findings, each tried before it was fixed. (1) **A committed
rig is held to more** (`rig_fixtures.valid`, one test for each rig by name):
its amp's model is a file, found as `up` finds it (`amp.resolve_model`; `up`
refuses after it has prepared the rig, and the test did not), and its amp's
parameters are the amp's, numbers, and in range. `Output Lvl: 99.0` used to
pass that test and fail seven tests of pairs; now it fails the rig's own
test and the rig is left out of the others (`committed_that`). A parameter
its plugin does not have (`RATIOO_NOT_A_PARAMETER`) passed the whole fast
suite, and still does: **no file in the checkout lists a plugin's
parameters** (`plugin-ports.txt` is audio ports, the bundles under
`tests/fixtures/lv2` are three plugins), so that is `verify`'s names check
against Sushi's own dump, one test for each committed rig, which runs in the
container and skips on a bare runner. The three trials are tests, on copies
of a frozen rig. (2) **An empty `config/rigs/` fails**, where it passed 444
tests lighter. (3) **The guard is behavioural**, replacing the search of the
tests' source, which missed eight ways of writing the path and flagged one
that was not a read: `sys.addaudithook` hears every `open` and folder
listing in the test process, and a test that reads `config/rigs/` without
the marker `committed_rigs`, or a module that reads it at import other than
through `rig_fixtures`, fails with the line that did it. It was run on the
whole fast suite, which reads the folder nowhere else, and on Python 3.11
and 3.12 for the rig tests. What it cannot see is in `rig_fixtures.py`: a
child process, a path only tested for existence, a test not run where the
suite is, and a marked test that goes on to name one rig. (4) **The frozen
set has its companions**: the eleven v1 configs and three sources under
`tests/fixtures/v1/` and the machine file under `tests/fixtures/machines/`,
byte for byte c494625's, and every test that paired a frozen rig with the
live one of those reads the frozen one. The conversions are an explicit list
of eleven names. The committed machine file gets its own validity test, and
committed rigs are wired against it with no graph, since the one capture
there is belongs to the frozen file. Still read from the checkout by frozen
tests, and said in the docstring: `plugin-ports.txt`. (5) **The NaN guard**
renders each gx_detune_ of each committed rig, by its settings (five today),
beside the frozen octave up. Written with no Sushi; set up and collected
here, never rendered. (6) **The pair test that could not fail** is replaced:
the restart reasons a pair must give are read off the two configs with none
of `diff`'s code (tracks, their shape, wiring, the amp's model or presence,
host, MIDI map), a restart must name each and nothing the rigs do not show,
so rigs alike in those are a live switch. With the amp's parameters made a
restart again, or the amp ignored, it fails on both sets (tried). It found
one thing `diff` does that is not quite right and is left as it is: from a
rig with no mono plugin to one with some, it restarts as `stereo_missing`,
"compiled before the copies existed". (7) **Every frozen file is pinned** by
sha256, and fails under its own name. Tried again on the copy of the tree
with a dozen saves an owner might make: the fast suite passes. **Not run:**
the two tests that need Sushi (the names check, the NaN guard on committed
rigs), and whether the guard is quiet under the slow tests, which were read
for it and not run; the container job is the test of all three.
*(2026-11-12)*

**Re-review of 0ae6593: four more, the first of them the failure this work
is to end.** (1) **The pair test took every plugin for LV2.** A rig file may
hold a plugin that is not (`type: internal`, a uid), a program, properties
and a chain on its master; with an internal gain added to electric-clean,
`diff` rightly answered `plugin_type`, the test had no place for it, and a
valid save failed the suite. Every reason `diff` can give is now read off
its source and placed (`test_rig_diff.py`): nine it must give for a
difference the two configs show, eight it may give where they hold a
particular fact (a plugin that is not LV2 and not already there, a
parameter such a plugin leaves unstated, a program or properties the next
rig states, a send a player stated, a MIDI map, no copies to stereo), and
four that cannot arise between two rig files, each with why and a test that
they do not. A reason added to `diff` fails until it is placed. The trial
is a test, among sixteen saves of one rig. (2) **A read in a fixture
wider than a test** was nobody's to fail and passed: whatever is left
unreported when the run ends now fails the run, with each line. (3) **A
relative path read from inside the folder** is seen (one `getcwd` for a
relative open, 0.7 microseconds against 0.3); a symlink whose path has no
"rigs" in it and a read by directory descriptor are not, and are in the
docstring's list. (4) **A rig that is not valid fails one test and no
other, which the entry above said before it was so**: four tests took the
committed rigs unfiltered, and two of them stopped at the broken one. They
take `valid_committed()` now, and the two loops look at every rig before
they fail. Tried on copies: a module fixture reading every rig ends the run
with status 1 and thirteen lines; a rig that does not parse, sorted in the
middle, is one failure in the fast suite (run without tests/test_ui.py,
which compiles no rig); and with thirteen rigs saved the ways the review named (an
internal plugin added, a parameter dropped, a plugin replaced by one of
another type, a third channel, a stereo channel, no amp, plugins on the
master, a MIDI map, vocals only, two guitars) the whole fast suite passes.
*(2026-11-12)*

**The next rig from the laptop, mid-review: hard-feelings-record.** 612e179
went to master while this branch was in review, and the pull request's CI
runs on the merge. Merged here as it is (3052003). **The fast suite passes
with it there and nothing changed for it**: 4185 passed, 41 skipped, which is
what the work above was for. The container job (run 43323360288, on the
merge with 61e4c81) failed on one test of 4396,
`test_every_v2_rig_sounds_like_its_reference[hard-feelings-record]`, and
`nulltest --all` on 2 of 28, both the new rig's channels with no reference;
no skip, no retried render, nothing from the guard. The three things that
had never run did, and passed: the names check on all thirteen rigs and its
trial, the NaN guard over the committed rigs' five gx_detune_ settings (no
NaN in five renders of each), and the guard under the slow tests. One number
from that table worth keeping: electric-octave-up's octave_down, alone and
not bypassed, differed between its five renders by 0.03 dB overall and 0.3
dB in one band, where the README says a few thousandths for the chains as
they are played (it is bypassed in the rig). Added from that run's
candidates, byte for byte from the log: `hard-feelings-record.board.yaml`
and `hard-feelings-record.vocal.yaml`, each with both sides level (-25.68
and -25.70; -12.46 and -12.53 dBFS). The folder is the 28 names `nulltest
--all` looks for, none missing, none orphaned. No other reference is
touched: of the 26 others, fifteen candidates are the committed file byte
for byte, eight differ in the note's wording alone, and three, all running
gx_detune_ (`electric_board.yaml`, and the two schema 1 `.v1-mono` files of
electric_board and electric-octave-up), moved by at most 0.004 dB, inside
their hand-set 0.01. **Not run here:** nulltest and the slow tests on this
commit. *(2026-11-12)*
**The loopback test, answering review (PR #132).** `stereo_check.py rig`
(tool/spikes/live_rig) had six findings against it, and one was against the
shipped amp. (1) Its feedback guard looked only at what feeds Sushi's inputs
directly, so the interface through the amp (`iD14 -> NAM -> sushi`) passed:
`feedback` now walks back from every Sushi input through any node between and
`rig` refuses, before linking and again after; a node with one name going in
and another coming out is not seen through, so `rig` also refuses any node it
does not know upstream of Sushi, and a `pw-link -l` that fails. (2) A PASS counted inputs heard
without saying which, and the amp's products on the vocal's pitches counted
as a vocal: `--inputs` names the rig's inputs, each must be heard on both
sides equally, within 20 dB of the strongest and 10 dB above the level beside
its own pitches, and one not named is reported and never counted; `--expect`
is refused. The two pitch sets were chosen again so that no product of the
guitar's below the 7th order falls on the vocal's, and none of the vocal's on
the guitar's. (3) `rig` made the amp's links itself, ignored `pw-link`'s exit
status and left its links in the rig: it now reads the patchbay the rig's
qpwgraph loaded, makes only the tones' links that file asks for, fails an amp
that is running and unwired by name, wires it by hand only under `--wire-amp`
(and says so in the verdict), and removes every link it made in a `finally`.
(4) `amp.prepare` wrote an unwired `rig-amp.qpwgraph` without a word: it now
returns `warnings` (`amp.unwired_amp`) that `rig.prepare_launch` says with
the start's others. (5) SIGTERM, SIGHUP and Ctrl-C now end every subcommand through
its cleanup: felt only in the waits, noted anywhere else, so no cleanup is cut
and a child or a link is on record before one is felt. (6) Noise alone can no longer be heard as an input. New:
`tool/tests/test_stereo_check.py`, which loads the script by path and tests
the walk, the plan, the verdict, the pitches and the cleanup against
stand-ins for `pw-link` and `pw-record`. **Nothing here has been run against
the interface, PipeWire or Sushi**; the results file has a dated note on the
four logged verdicts this changes the reading of. Also:
`tests/test_rigfile_master.py` names the machine file it means. *(2026-11-12)*

**Removed: `idctl` and the iD14 routing-on-connect service**
(`tool/spikes/live_rig/`: `idctl.c`, `id14_profile.*`, `idctl.mk`, the two
`.expected` files, `85-id14-route.rules`, `id14-route@.service`,
`id14-route-on-connect.sh`, their three tests, `ID14-AUTO-ROUTING-2026-11-04.md`
and `BRIEF-auto-connect.md`). At Sonny's word: stereo and the headphones work
without the routing since the volume fix of 12 Nov, and the routing bypasses the
volume control (a tone came back 52 dB louder with it), so the connect service
was a hazard to leave installable. The write-ups of the device's controls and
every results file stay; the tool is at `b8192b7` in history, and the spike
folder's README says so. *(2026-11-12)*

**A take without a name is named for the rig, the day and a take number
(#134).** It was `take-<date>-<time>` (`transport.auto_name`, now removed: it
has no caller left); it is `<rig>-<date>-take-<nn>`,
`electric-clean-2026-11-12-take-03`. **The rule** is `take.default_name(rig,
day, taken)`, pure: the rig's name, the local date as `YYYY-MM-DD`, and one
more than the highest number present for that rig and that day, two digits and
more past 99. `take.names_used` lists what it counts from, the takes folder and
`_archive/` (so a take recorded over keeps its number), and `take.next_name`
is the two together, the one function every caller asks. Chosen where the
issue left it open: the number is one past the highest, not the first gap, so
a gap below the highest is never filled and the numbers stay in the order
played, while removing the newest take frees its number (nothing remembers a
take gone from both folders); a number written by hand with other digits
(`-take-3`) counts; a long rig name is cut to its first 43 characters, the
same at every take number (two rigs alike in those share one run of numbers);
a rig file's name the name rule would refuse (capitals, a dot) is spelt so
that it passes, a run of separators as one and none at either end. **The agent** works
it out, from the state file's rig file name and its own clock
(`Agent.take_clock`, `datetime.now`): `GET /record` carries `default_name`
while idle and at no other time, and `POST /record/start` with no name asks
the same function under the record lock, after the refusals, so a run that
cannot be recorded is refused as before and a second page pressing Record on
the name both showed gets the next number, not the first one's take. **The
page**: the record bar's name field shows that default and is editable.
`state.takeName` holds only what the player typed (`R.takeTyped`: text that is
not the default the field showed), so an untouched field sends no name and the
agent names the take. Entering the field selects a default, so typing replaces
it; typed text is kept through polls, a rig switch and finished takes until it
is recorded with or cleared; a field held open and empty keeps the default as
its placeholder and is not written into, and one left empty shows the default
again. **The listener** (the panel's RECORD): `Transport.on_record` asks its
session (`Session.default_name`), and `TakeSession` answers by the same
`take.next_name`, from its rig file's name and its takes folder; `NoEngine`
answers with why recording is off, as it did. The panel's own name field is
not filled in: open-stage-control holds that widget's value, and nothing here
can show a value pushed to it. `recorder_process` never named a take; the
agent sends it the name. Takes named `take-<date>-<time>` are listed, checked
and archived as before and count towards no number
(`test_a_take_named_from_the_time_is_still_a_take_everywhere`). Tests: the
rule in `test_take.py`, the agent's routes in `test_agent_record.py`, the
listener's path in `test_transport.py`, `test_transport_take.py` and
`test_record_session.py`, and five browser tests in `test_ui.py` (prefilled
and used; midnight and a rig switch; typing over; an emptied field; two
pages). The fast suite: 4307 passed, 41 skipped (4260 before). **Not run
here:** a take captured for real (there is no Sushi, PipeWire or JACK here:
the recorder's core and the agent are real, the engine is stood in); the
panel in open-stage-control; the page in any browser but headless Chromium,
so not the select-on-focus on a phone's keyboard; the slow tests and the
container job. *(2026-11-14)*

**The take's default name, answering review (PR #145).** Six findings, none
of which lost a take; the entry above is corrected where it said what was not
so. (1) The page selected the default inside the focus event, which is the
pattern WebKit undoes when the tap places the caret, so that on a phone the
first key could land inside the default (`…take-0riff3`). The selection is now
made after the press: the focus defers it to the next task, and the release of
a press that gave the focus is kept from moving the caret and selects then
and once more in the task after, with `setSelectionRange`, not `select()`. A
deferred selection is dropped at the next key, press or blur: Chromium was
seen to run a 0 ms timer 11 ms late, after an End pressed meanwhile.
**WebKit is not installed here and this is untested on it.** (2) A rebuild
(a new default while the field is held) gave the focus back as a first focus,
selecting the name whole, so a caret placed to add `-solo` was lost and the
keys replaced the name. Only a focus from outside the field selects now; a
rebuild puts back the caret or selection the field had, within the new text,
and a name selected whole stays whole. (3) "A number is never given twice"
was not true of the highest: delete the newest take by hand and its number is
the next one. No counter is kept; the docstring, the README and the entry
above now say that. (4) A listing that failed part-way was counted as
complete, so the count could come out low and an unnamed start be given a
name in use, which `start_take` would archive. `take.next_name` now looks for
the name itself in the takes folder and in `_archive/` and steps the number
until neither has it, so an unnamed start never archives a take, whatever the
listing did. (5) The rig's name was cut by as much as each number's digits
needed, so a rig of 45 characters became one of 44 at take 100 and shared
numbers from then on with a rig of that name. It is cut once, to 43
characters (`take.RIG_ROOM`: room for four digits), at every count; a name
past take 9999 of the longest rig would be refused by the name rule, and said.
(6) `My Rig!.yaml` gave `my-rig--2026-11-12-take-01`: a run of separators is
now one and none is kept at either end, cut or not (`take.rig_in_name`), which
holds for a valid name too (`a__b` is `a_b` in its takes). Tests: for (1) a
press, a release and the whole default still selected, with the press held
and not; for (2) the caret kept through a new default, and a whole selection
kept through a longer one; for (4) a listing that raises part-way, in
`test_take.py`, and one that comes back empty, through the agent. The fast
suite: 4325 passed, 41 skipped. **Not run
here:** any of it on WebKit, so on the rig: tap the take name on the phone and
type, and the name should be what was typed and nothing of the default; the
slow tests and the container job on this commit. *(2026-11-14)*

**The documentation, restructured: a front page, user guides, reference and
design.** At Sonny's word ("easy to read user guides for each of our
experiences"). `README.md` was 1,979 lines, about 1,000 of them one section;
it is now a front page of about a hundred: what the rig is, what it needs, how
to start it, and links. **`docs/guide/`**: nine guides and an index, one for
each thing a player does (getting started, playing live, shaping a sound,
mixing, saving and going back, building a rig, recording, the audio interface,
when something's wrong), written for a musician and not a programmer, every
button and label taken from `app.js` and `rig.js` as master has them and
checked against the page; seven screenshots in `img/`, of the real page over
`ui_fake.py`, made by `tool/tests/guide_shots.py`. **`docs/reference/`**: the
README's detail, moved by section and not rewritten (the rig file, the machine
file, the commands, the agent, the web UI, MIDI, takes, plugins, the
environment, tests and CI, the v1 workflow, the layout). **`docs/design/`**:
the problem and the decision, the principles, v2, what the project owns, and
`IMPLEMENTATION_BRIEF.md`, moved there. This file stays where it is. **Stale
facts corrected on the way**, each against the code or an entry above: the
capture engine "has not been run against a live PipeWire" (the take of
2026-11-06); the web UI, the agent's `up`, the live switch, the amp and Save
"not run" on the rig (RESULTS-ui-2026-11-02 ran them); "none of this has been
heard on the rig" of the copy to stereo and "a two-channel rig has not been"
(the loopback of 2026-11-12 measured both); rigs of channels "not yet what
`up` runs", and each tone "held together" with its v1 config by CI (not since
the frozen fixtures); the rig picker in "the rack's left column" (the right,
since the desk layout); the machine file's example monitors on
`playback_AUX0/1` (the rig's are `playback_FL/FR`); a take's folder shown
without `master.wav`; "45 modules" (47: `saves`, `rigedit`); `start_qpwgraph`
"in `rig.py`" (`qpwgraph.py`); "nothing in the code calls `SaveSession`"
(`live.read_live_plugins` does, to learn which plugin a processor is); "v1
gets tagged" (it is: `v1.0`, `v1.1`); and the Open Stage Control panel as how
parameters are tweaked (the web UI is; the panel is the v1 workflow's page
now). History the entries above already hold was cut from the reference
pages; history they do not hold was kept. Pointers that named a README
section or the brief (code messages, docstrings, the CI files, the unit's
`Documentation=`, `.gitignore`) name where the text now lives; the spikes and
the entries above are dated records and were left. New:
`tool/tests/test_docs.py`, in the fast suite: every relative link and image in
`README.md` and under `docs/` leads to a file that exists, a link to a heading
names one the page has, every image has alt text, the front page links to
every guide and reference page, and the README stays under 200 lines. **What
the guides say is not yet tried on the rig**, because nothing above records
it: Undo, the volume faders, Revert, the New rig screen and the channel edits,
pedals, and a take of a two-channel rig. **Not in the guides**, because the
page does not do it: adding or removing a plugin. Two changes in flight will
update their own guides: take names (#134) and the rack's tab per channel
(#135). *(2026-11-14)*

**Used on the rig between 7 and 12 Nov, at Sonny's word; and the guides
corrected after an accuracy review (PR #146).** Three things the entries above
still listed as not run on the rig have been, by the owner, in use and not in a
measured session, so nothing here has figures: **each channel's volume fader**
on the web UI (he mixed with them; `config/rigs/hard-feelings-record.yaml`
carries levels of -10.0 and 6.0 saved from the laptop); **Add channel from the
rack, then the restart it offers** (the vocal channel on electric-chorus-2 was
added that way); and **a take of a two-channel rig**, guitar and vocal,
recorded from the page and listened back as `master.wav`. The guides and the
reference no longer hedge those three. **Still with nothing to say they were
tried:** Undo, Revert, the master volume fader, the New rig screen and a
channel's input change, pedals, a stop or switch or model change during a
take, and the page from a phone's own browser (the entry of 2026-11-02 says
"Not run: ... a phone's own browser", and nothing since records one); the
guides now say so of the phone and of the take finished by a stop, which they
had stated as working. The review's other corrections, each checked against
the code first: **a take made by RECORD does not measure its stems' offsets**
(`transport._finish` passes none; `take.yaml` says "not measured" and "may
need lining up by ear"), where the recording guide and `docs/reference/takes.md`
had carried the old README's "`take.yaml` says how far to slide them"; **a
take's `config.json` and `rig.yaml` are the files as they stood at RECORD, not
a capture of the running Sushi**, so a knob turned and not saved is in neither
(`transport.py`), which the guide had as "the rig exactly as it was"; two
channels on one input share one dry stem named for the input
(`guitar-in-dry.wav`); an agent restarted under a playing rig does not watch
it, so a part that stops gives no box; Undo takes back an amp model change
too, by restarting the amp; the lock keeps Stop and Switch off the stage
screen only, the rack has both while locked; on the stage RIGS is the last
thing on the screen; a locked move is a box headed "Not moved:" and a locked
model change a greyed list, never a box starting "Locked:"; the button is
"Remove channel 2", numbered. The guides' index now says what the page means
by Sushi, Carla, stems and headless. `transport.py`'s own docstring still
says "NOT VERIFIED: no take has been recorded this way"; it was left, as code
outside this change. *(2026-11-14)*

**The take's default name, in the documentation.** #134 landed while the
README was being cut to a front page, so what it added to the old README is
under `docs/` now, written from the code (`take.default_name`, `rig_in_name`,
`next_name`; the record bar in `app.js` and `rig.js`): the rule in full in
`docs/reference/takes.md` ("Names"), the route's `default_name` in
`docs/reference/agent.md`, the name field's behaviour in
`docs/reference/web-ui.md`, the panel's RECORD in
`docs/reference/v1-workflow.md`, and the short of it in
`docs/guide/recording.md`. The guide's pictures of the record bar were retaken
and show a default name. Seen in the retaken phone-width picture: at 390 px
the name field is narrower than a default name and cuts
`electric_board-2026-11-14-take-` before its number. Selecting the default on
a tap is still untried on a real phone, as the entry above says.
*(2026-11-14)*

**The take's name is all there to read on a phone.** Retaking the guide's
screenshots showed the stage's name field, at 390 px, holding about 31
characters and cutting a default name at its end:
`electric_board-2026-11-14-take-`, with the number, the one part that changes,
off the edge. Every rig but the shortest lost it (a default is the rig's name
and 19 characters more), and the stage screen is 520 px at most, so the
longest defaults (62 characters for a rig's name cut to 43, and 64 from its
thousandth take of a day) are cut on a desktop too. Now a name the field
cannot show whole is also on a line under it, wrapped (`drawNameWhole` in
app.js, `.take-whole` in style.css); a name the field shows has no such line.
Chosen over the others because it is the one that shows the whole name at any
length and touches nothing of the field: not shrinking the type (to fit
`hard-feelings-record`'s default the field would need 12 px, and a phone's
browser zooms the page on entering a field under 16), and not scrolling the
field to its end (that shows the number and hides the rig, and puts the
field's scroll in this page's hands beside the caret and selection #145 took
care over). The line is of whatever the field holds, a typed name too; it is
measured (`scrollWidth` against `clientWidth`) when the bar is drawn, which is
every poll, on each key, and when the field is left, and it stays while the
field is held, so leaving the field for Record does not move Record. The
rack has no name field: its takes list, the take while it records and the
line that says it was recorded already wrapped, and are now tested to.
Tests, in `test_ui.py`: at 390 and 1280 px, for `clean`, `electric_board`,
`hard-feelings-record` and the longest rig (62 characters), the number is drawn inside
the bar and the window and nothing scrolls sideways, idle, recording and
recorded; the line follows typing and leaves the caret alone; the rack's list
shows the longest name whole. #145's tests pass unchanged. **The docs**
(#146 was merged into this branch): `docs/guide/recording.md` and
`docs/reference/web-ui.md` said the box could be too short to show the number,
which is no longer so; the guide now says the whole name is written out under
the box, and tells the stems line by where it is (just above **Record**), not
as the line under the box, which on a phone is now the name; the reference
says what the field does. The two pictures that show the record bar were
retaken with `tests/guide_shots.py`: `stage-phone.png`, which now shows the
name in full under the box, and `recording.png`, in which only the day in the
take's name differs; their alt texts follow. The script retakes every
picture; `save-and-revert.png` came out different too (it does not show the
bar) and was left as it was. The fast suite: 4372 passed, 41 skipped.
**Not run here:**
any browser but headless Chromium, so not the phone: whether Safari reports a
field's `scrollWidth` as Chromium does is unchecked, and if it does not the
line is simply absent, as before; the slow tests and the container job.
*(2026-11-15)*

**The take's name under the field, answering review (PR #147).** One defect
and one wrong number. (1) Record moved between a press and its release. With
the name field emptied there was no line under it (its placeholder showed the
default, cut, and the line was drawn from the field's text); a press on Record
took the focus, the field put the default back, the line came with it, and
Record was 26 px lower when the finger came up: the top 26 px of a 64 px
button started no take. Reproduced here (Record's top at 412 px before the
press and 438 after, the bar still idle). The line is now of the name Record
would use, so with the field empty, or holding only spaces, it is the default,
and leaving the field draws nothing. Its width is measured as the field draws
text (`nameCut`: a canvas in the field's own type, within a pixel of the
field's `scrollWidth` for the names tried), not read from `scrollWidth`, which
a name that is not in the field does not have; one measure for the default
whether it is the field's text or its placeholder. That also ends the
dependence on a browser reporting a field's `scrollWidth`. The other things a
blur could change were looked at: the note under the field follows what was
typed, not the focus, and is there before the press. Test:
`test_record_and_stop_do_not_move_between_a_press_and_its_release`, at 390 px,
the field holding the focus in each of six states (entered, a short name, a
name it cuts, emptied, only spaces, a name a take has), Record pressed four
pixels inside its top edge and its bottom one, then Stop the same way: the
button is where it was while held, and a take starts and stops. It fails on
the code as reviewed, at "emptied". (2) "The 64-character longest" default is
62 characters; 64 is the name rule's limit, which a default reaches at a rig's
thousandth take of a day. The reference, the entry above and the test's
comment say 62, and the width test now has the 64-character name too. The
fast suite: 4374 passed, 41 skipped. **Not run here:** WebKit, as before; a
phone, where leaving the field also puts the keyboard away, which moves the
page in ways no test here sees; the slow tests and the container job.
*(2026-11-15)*

**The take's name under the field: the measure is in the page, not a canvas
(re-review of PR #147).** The canvas of the entry above had two faults, and is
gone. (1) With no 2D context `nameCut` threw from inside the draw, and the
stage was replaced by "The page failed to draw the rig" at every poll
(reproduced: `getContext` returning null). Its other failures failed the wrong
way: no room in the field read as "fits", and so did a font string the canvas
refused. (2) It measured at the computed font size, which is not always the
size drawn: text-only zoom and a phone's font scale enlarge the text and leave
the computed 16 px alone, so the field cut a name the canvas said fitted, and
the line was gone again, which the first `scrollWidth` version did not do.
Now a hidden ruler in the bar (`.take-rule`: out of the flow, no size of its
own and clipped to it, `aria-hidden`, its text one unwrapped line) carries the
field's type by one CSS rule shared with the field, and its width with the
name in it is compared with the room inside the field: the browser lays the
ruler out, so what it does to the field's text it does to the ruler's. One
measure for a typed name and for the default, as before; where the field
holds the name its `scrollWidth` is asked too, and a cut either sees shows the
line. Every failure (no ruler, no width, no room, anything thrown) says "cut":
the name said twice is harmless, and the number off the page is the defect.
Tests: the page draws and shows the line with no 2D context, a ruler that
throws, one with no width and none at all, and at a width the name fits only
a measure that was made may say so; text enlarged past its computed size
shows the line for a name that fitted. **How that last was emulated, since
Chromium has no text-only zoom:** a context emulating a phone (`is_mobile`,
which turns on text autosizing), `text-size-adjust: 150%` on the rule the
field and the ruler share, and `getComputedStyle` made to answer 16px for the
field as a browser with text-only zoom does (Chromium itself answers 24px).
On the code as reviewed that test's case leaves the field cutting the name
and the line empty; here the line is there. The press-and-release test and the
width tests pass unchanged, the 64-character name in the ruler widens nothing
(`scrollWidth <= innerWidth`). The fast suite: 4379 passed, 41 skipped.
**Not run here:** Firefox's Zoom Text Only, Android's font scale, or any
phone; whether a phone's font scale enlarges a field and a hidden element
alike is not known, and where it does not, the field's own `scrollWidth`
still shows the line for a name the field holds, and only an emptied field
goes by the ruler alone; WebKit; the slow tests and the container job.
*(2026-11-15)*

**The rack: a tab per channel, and bypassed plugins minimised (#135).** The
middle of the rack stacked every channel's chain and the master's, each plugin
at full size, bypassed or not. Now it shows **one chain at a time behind
tabs**, one per channel in the rig's order and then Master, and **a bypassed
plugin is a slim row** (its name, its switch, its mono badge) that opens when
it is switched on, from anywhere, or tapped. The decisions are `rig.js`'s
(`rackTabs`, `openTab`, `rememberedTab`, `tabKey`, `ampTab`, `tabMarks`,
`unitRow`, `unitTapped`, `bypassSeen`); `app.js` draws them. What the issue
and its brief did not settle, and how each was settled: (1) **the amp's tab**
is the first channel the running rig's file plays from `guitar-in`
(`patchbay.GUITAR_ROLE`), the first channel where the file does not say; the
card waits for the file rather than be drawn in one tab and then another.
(2) **What is remembered** is one record, the rig and the tab, in the
browser's storage: a rig gone back to opens on its first channel, since the
issue says the tab "falls back to the first channel when the rig changes".
(3) **"Tapped open"** is the name's button, as it already was for a plugin
that is on: on a slim row it opens the row with all its controls, and closes
it again; a tap anywhere else on a slim row does the same. (4) **A slim row
has no move buttons**: the issue lists what it holds. (5) **A row in use is
not minimised under the hand**: a knob mid-drag or a value half typed when
the plugin is bypassed keeps its row open, as one tapped open, until it is
closed or the tab changes; a knob merely left focused does not. (6) **A strip
opens its tab** by its name, now a button, or by a tap on the strip that
lands on nothing else; its fader, its value and Change input do not, so
setting one channel's volume does not take the middle column from another's
chain. (7) **A tab carries a red dot**, its reason in its title, while a
change to one of its plugins stands refused or its amp is not playing: the
second was said only on the amp's card, which a closed tab now hides.
(8) While a command runs the tabs stay as the strips do; with no rig there
are none. How a gesture survives: each plugin's row is patched on its own
key, a bypass only hides or shows what the row already holds, and the rows
are put in a new order round the one holding the focus, so a bypass from
elsewhere, a neighbour opening, or a plugin added, removed or moved from
another device rebuilds nothing under a drag or a half-typed value. The stage
screen is unchanged. Tests: `test_ui_tabs.py`, 6 of the decisions and 30 in
the browser, among them the frozen guitar_vocal laid out by the real compiler
(`ui_fake.rig_of`) with the fake's amp; six tests of `test_ui.py` and
`test_ui_knobs.py` that named every chain on one page now name the open tab's.
The guides (`shaping-a-sound.md`, `mixing.md`), `docs/reference/web-ui.md`
and three pictures (`docs/guide/img/rack.png` and `shaping-a-sound.png` by
`guide_shots.py`, `docs/ui/rack.png` by hand as before) follow. The fast
suite: 4404 passed, 41 skipped (36 of them this change's). **Not run here:**
anything on the rig. There is no Sushi, no phone and no touch screen here:
the page was driven in headless Chromium only, where a tap is a click, so a
finger's tap on a slim row or a strip, and two fingers at once (one dragging
a knob while another taps), are untried; "a pedal" in the tests is the fake
Sushi's bypass changed under the agent, not a pedal through the MIDI
listener; no other browser (WebKit, Firefox) was tried, nor a browser's own
scrollbar, which headless Chromium hides and which a row changing height
could bring or remove; the slow tests and the container job. *(2026-11-15)*

**The rack's tabs, answering review and the container (PR #148).** The
container's run failed one of #135's own tests: a value half typed into the
overdrive was taken out of the page when the delay was moved past it from
another device. It was not the reorder (which moved the delay, never the row
in use) but the read of `/live/plugins`: the page dropped the plugins it knew
as soon as the chains changed and then waited for the answer with the new
chains already shown, so a render in that wait (the load tiles redraw every
two seconds) rebuilt every row as a plain list, and again when the answer
came. Here it failed 6 times in 50 under load, and none in 50 since. The
review's seven findings, each reproduced with a test that fails on the code
reviewed and passes now: (1) the amp's card vanished whenever there were no
tabs, and one failed `/live` poll took it from under a fader drag: the tabs
now stay while the rig is up, and with none the card shows on its own; (2)
the plugins read above, now shown with what was held for the same rig and
read before anything is shown for another; (3) the chain was drawn and then
pushed down 380 px by the card arriving above it: the amp's tab is decided
once a run, the chain held back with the card until then (at most two
seconds, then the first channel); (4) the amp's tab followed the rig's file,
so Change input moved it before the restart: it follows the running rig now
(`GET /machine/roles`'s `used_by`, from the running config's wiring), the
file only when that cannot say; (5) a reorder could take out a row being
dragged once the focus was elsewhere, and a drag whose pointer was lost
stayed set: rows holding the focus or a drag are never moved, and a drag ends
when its capture is lost; (6) a pedal's bypass dropped the focus to the page:
it goes to the row's name; (7) the tab's dot missed the model's rate warning
and an unlisted models folder, and said nothing while the amp's tab was not
known: every fault the card can show is on its tab, and on every channel's
tab meanwhile. Also: `refocus` escapes a field's name as `giveBack` does; the
phone test uses three channels with long names at 390 and 320 px, which found
a strip's long name widening a 320 px page (it now breaks anywhere); and
`test_live_close.py` no longer gathers an empty list of tasks, which asks for
a current event loop that thread has none of (a RuntimeError on 3.12, a
ValueError on 3.13 here) whenever the cancelled task happened to be done
already: forced empty, the old test fails and the new passes; run 30 times
here it never was empty, so the container is its real test. The fast suite:
4414 passed, 41 skipped before merging master (#147), 4425 passed and 41
skipped after. **Not run here:** anything on the rig, a phone or a touch screen (a
tap is a click in headless Chromium, and a lost pointer capture was made with
`releasePointerCapture`, not by a browser); the amp placed by a real running
config's wiring (the fake rig has an amp or a rig file, not both, so that
answer was given to the page by the test); the slow tests and the container
job. *(2026-11-16)*

**The rack's tabs, the run the page is showing (PR #148, re-review).** Three
findings, each tied to which run is on screen, and one CI failure. (1) Tabs
kept while `/live` failed were kept across a restart, so a new run's amp
could be placed against the run before's tabs (with a channel added on the
guitar's input, in the old first channel for the whole run): a held model is
now held for its own run only (`config_name` and `started_at`), and the amp's
tab is decided only against tabs drawn from this run's `/live`. (2) While
another rig's `/live/plugins` was read, the rig switched from stayed on the
page with its knobs live, and a knob turned would have been sent to the rig
switched to: another rig is now shown at once, its chain held back ("Reading
the rig…", at most two seconds) until its plugins come, which keeps the rows
from being drawn plain and then again under a hand; and a change still
waiting to be sent when the rig shown changes is dropped. The agent's `/live`
routes take no word of which rig a change is for, so one already in flight
cannot be recalled; no such word is added here. (3) The amp's decision was
the rack frame's, so leaving for the stage and coming back decided it again,
from a file edited since: it is the page's now, by run. CI on 3.13 failed
`test_an_edit_of_the_running_rig_with_unsaved_work_is_refused_in_place`: its
knob was focused before the profiles arrived, the row was rebuilt with them,
the focus fell to the page's body and the key turned nothing, so the edit
went through as if nothing were unsaved. Not reproduced in 50 runs under
load here; made to happen every time by holding `/profiles` back. A rebuilt
row now gives the focus back to the control that had it. Each has a test
that fails on 049778a and passes now. Under load (four loops at once): 10
runs of `test_ui_tabs.py` and 20 each of the two tests that failed in CI,
none failed. The fast suite: 4430 passed, 41 skipped. **Not run here:** a
real restart or switch on the rig, a phone, the slow tests and the container
job. *(2026-11-16)*

**The rack's tabs: a rig change needs a sign, and a row is drawn once (PR
#148, second re-review).** (1) The rig's identity held the log's index of
its last `op: "rig"` entry, which goes to nothing when 500 knob turns trim
it away or when one `/live/log` fails: either read as "another rig", which
cleared the plugins, held the chain back and dropped a queued change. A
live switch is now counted only on a positive sign, an `op: "rig"` entry
newer than every entry seen (`R.switchesSeen`); a switch to another rig is
also a new `config_name` in `/health`, which does not carry the state file's
`switched_at`. (2) A rebuilt row gave the focus back by `aria-label`, which
the switch gets only from an updater and changes when pressed, and a move
button's changes with the lock: a probe of a689de9 lost the focus from the
switch (open row and slim) and the move buttons. Each focusable control of a
row now says what it is (`data-focus`), set as it is built. CI then failed a
third existing test, on 3.11 (`test_a_knob_turns_by_dragging_with_a_pointer`:
the knob's box was None), the second after 3.13's: the common cause was the
first chain drawn before the profiles' first answer, so every row was drawn
again a moment after the page looked settled (the rack fixture waits for the
first row). The first chain now waits for the profiles (at most two
seconds), which are asked for as the page opens, and the plugin's name under
a unit's is written in place rather than by a rebuild when the library
answers. Under load on a689de9's page the 3.11 test failed 10 times in 20;
on this one none in 20, nor the 3.13 test or the container's (20 each).
Each fix has a test that fails on a689de9. The fast suite: 4442 passed, 41
skipped. **Not run here:** the browser tests on 3.11 (this machine's 3.11
has no Playwright: CI is that test), the rig, a phone, the slow tests and
the container job. *(2026-11-16)*

**The rack's tabs: an agent started again, and a drag under a late profile
(PR #148, third re-review).** (1) A live switch was counted by its log
entry's number being newer than any seen, but an agent started again numbers
its log from 0 while Sushi keeps running, so a switch just after an agent's
restart (its entry numbered below what the page had seen) went uncounted,
and the rows kept the plugins of the rig before. `R.switchesSeen` now keys
what it has seen to the agent's start (`/health`'s `agent.started_at`, set
once each time the agent starts, to the second): in a log of another start,
any rig entry counts; an unread log changes nothing, that start included.
(2) Profiles arriving after the first draw's two-second wait rebuilt a row
under a knob being dragged: a row with a drag is now left as it is, and
takes its profile when the drag ends. Each has a test that fails on 4fe129e
and passes now. The fast suite: 4445 passed, 41 skipped. **Not run here:**
an agent really restarted under a running Sushi (`/health` and `/live/log`
were given to the page by the test), the browser tests on 3.11, the rig, a
phone, the slow tests and the container job. *(2026-11-16)*

**Adding, removing and moving plugins from the page: the Library drawer
(#130).** The agent could add, remove and move a plugin live (#32), and the
page could only move one. Now each chain has a place to add a plugin at its
start and under each plugin ("Add at the start…", "Add after overdrive…"),
which opens **the Library drawer**: the manifest's plugins, searchable,
grouped Drive, Mod, Delay, Reverb, Dynamics, EQ, then Other, each with its
name, its bundle and a mono badge; an open row has **Remove**, behind a
confirm in the row; and the ▲ ▼ moves keep a mono plugin with its copy. All
of it is live work: logged, undone by Undo, counted and written by Save. What
the issue and its brief did not settle, and how each was settled: (1) **A
plugin's kind** is its bundle's own LV2 class (`library.KINDS`, `kind_of`:
lv2:ReverbPlugin before lv2:DelayPlugin, which it is a kind of, then the
drawer's order), read with the name and ports; filters, pitch shifters,
instruments, simulators and anything unread are Other. Over Ubuntu 24.04's
packages as installed here, 27 of the manifest's 55 are under Other (the amp
and the four Rubber Band shifters among them; zynaddsubfx's chorus was not
installed, so it was not read and is Other here). Four more bundles are
captured into `tool/tests/fixtures/lv2` (gx_chorus, darc, MVerb, 3BandEQ, the
`.ttl` files as installed), so every kind has a real bundle in the tests;
lv2info gave each the class read here. (2) **The start of a chain** cannot be
said with `after`, so the agent's add takes `"first": true` instead: in front
of the first plugin, or the send on a channel with none, and behind the
master's return. (3) **Names**: none is sent when the name the agent would
derive is free across the rig (its copy's too, for a mono plugin), else that
name and a number; a name ending as the compiler's copies do loses the suffix.
(4) **The warning** is on each drawer entry before the add, in the badge's
words, and also for a stereo plugin put in front of a mono one. (5)
**Remove** is at the foot of an open row, not on a closed one: a closed row's
height and its knobs stay as they were, and a slim row is opened first, as it
is to move it. (6) **The drawer** is over the page at every width (a panel at
the top on a laptop, a sheet from the bottom on a phone), with the rest of
the page inert while it is open, rather than a column; with no rig there is
"Browse the library…". (7) The added plugin's row is drawn once: the page
knows from the add which plugin it is and does not wait for `/live/plugins`.
Also found: the fake rig moved one processor by one place whatever the agent
sent, so a mono plugin moved there left its copy behind; it now applies the
agent's commands by stable ids, as Sushi would. Tests: `test_ui_library.py`,
9 of the decisions and 15 in the browser (16 runs: the phone at 390 and 320 px); `test_library.py` (kinds, and a
lilv comparison of the classes for CI); `test_agent_edits.py` (`first`).
The guide (`shaping-a-sound.md`, and `building-a-rig.md`'s "cannot add"),
`docs/reference/web-ui.md`, `agent.md`, three retaken pictures and one new
(`library.png`) follow. The fast suite: 4481 passed, 42 skipped (the one more skipped is the lilv
class comparison). Under load, two loops side by side of 10 runs each of
`test_ui_library.py`: 20 of 20 passed. **Not run here:** anything on the rig: no Sushi,
so that a real Sushi places a processor added first or moved as a pair as
the commands say is unseen; the container test of #130's "done" list (add,
move and remove from the page's request shapes, then `verify` against a fresh
load) is not written; no phone, touch screen or pedal (a tap is a click in
headless Chromium, "a phone" a 390 px viewport, and the drawer's focus on a
touch screen, which goes to the sheet and not the search, is untried); the
lilv class comparison (no python3-lilv here); the slow tests and the
container job. *(2026-11-16)*

**The Library drawer, answering review and the container (PR #149).** Six
findings in the page, each reproduced by a test that fails on 6ae3e79's page
and passes now (`test_ui_library.py`, "Found by review"). (1) The same plugin
added twice at once, from one page or two, was refused the second time with
the agent's "give a 'name'", which the page cannot do: names of this page's
adds in flight now count as taken, and a name taken since the last read
comes back `409 name_taken` (a code the agent's add now gives), on which the
page reads `/live` again and sends the next free name, once; a second clash
says to try again. (2) The drawer was not modal: Tab left it for the page's
body, and an entry turned off under the focus dropped it there, after which
Escape did nothing. Escape now closes it from anywhere, Tab goes round it, and
focus lost is put back in it. (3) Closing it, or confirming a remove, left
the focus on the body when what it came from was gone: the drawer goes back
to its place by key (or the place before, the start, the open tab), a remove
to the row that took its place. (4) An armed Remove, "Adding…" and a place's
refusal outlived a switch to a rig with the same names, where the confirm was
one tap from removing the new rig's plugin: they belong to the rig shown
(`rigIdentity`) and go when it changes or the chain is drawn again. (5) A
drawer left open across a switch would add to the rig switched to: it is for
the rig it was opened on, says when that changed, and adds nothing until it
is opened again; an add or remove in flight across it is said as the rig it
was sent to (the fake's live switch does not wait for an add held in Sushi,
so this happens). (6) A "Locked:" line stayed after unlocking: every lock
refusal goes on unlock. Also: an add made `first` says so in the log; a
plugin whose data file did not parse has classes `None` (not read), not `[]`;
the fake's ids only ever go up. **The container's failure** of
`test_the_classes_read_here_hold_the_one_lilv_gives_every_bundle_in_plugins`
was the test, not the reading: lilv's `get_class` resolves a class against
the LV2 specification's class tree (`core.lv2`, from `lv2-dev`), which is not
in plugins/, and with plugins/ alone on LV2_PATH it gives lv2:Plugin for
everything. Shown here with lv2info: the seven captured bundles alone give
"Plugin" for each, and with `core.lv2` beside them their own classes; over
this machine's /usr/lib/lv2 (the specification included), lv2info's class for
each of the 49 manifest plugins installed is the one read here. It is now two
tests: the classes read here equal the rdf:types lilv holds for each plugin
(no specification needed), and lilv's `get_class`, with a copy of `core.lv2`
beside plugins/ and nothing else from the system's folders, is one of them.
Neither has run here (no python3-lilv); the container is their test. The
fast suite: 4494 passed, 43 skipped. Under load, two loops side by side of 10
runs each of `test_ui_library.py` and `test_ui_tabs.py` (101 tests a run):
20 of 20 passed. **Not run here:** the rig, a phone, a
touch screen, a pedal, the lilv tests, the slow tests and the container job.
*(2026-11-16)*

**The Library drawer: no answer is not another rig (PR #149, re-review).**
Fix 5 of the round before read a `/health` that did not answer as a switch to
another rig: an add or a remove answered then was said as another rig's, its
place kept "Adding…" and its name counted as taken for good, and a remove
refused stayed pending, so the plugin could not be removed again until a
reload. Now the rig shown is "not known" while `/health` does not answer, an
answer arriving then is held (`placeAnswer`) and placed once it answers again
(`settleEdits`): on its row or place if that rig is still shown and the row
is drawn, in the boxes at the top if it is not (the chain is not drawn
during the outage, so that is where these land), as the earlier rig's if it
is not; every add and remove in flight ends, and a confirmed add whose row
never shows is let go after five seconds. A drawer opened while the rig is
not known takes the first rig it sees, and nothing in `addFrom` returns
without saying why in the drawer. Three tests (an add answered, an add
refused, a remove refused, each during a `/health` outage made by
Playwright's routing) fail on 63d0f29 and pass now. The fourth, a drawer
opened during an outage, passes on 63d0f29 too: the scenario reviewed is not
reachable as written, since a place to add from is only drawn while
`/health` answers, so the only drawer that can be opened without a rig known
is "Browse the library…", which adds nothing either way; the test pins that
it says why before and after. The fast suite: 4498 passed, 43 skipped. Under
load, two loops side by side of 10 runs each of `test_ui_library.py` and
`test_ui_tabs.py` (105 tests a run): 20 of 20 passed. **Not run here:** the
rig, a phone, a touch screen, a real agent restart, the slow tests and the
container job.
*(2026-11-16)*

**Safety: the master's dip around a chain edit, and the load before an add
(#137). The limiter is not built.** Nothing of this has been heard on the rig.

- **The limiter: stopped, for Sonny to choose** (`tool/spikes/master_limiter/`).
  The default given was mda/Limiter, the manifest's only limiter. It has no
  latency and is transparent below its threshold, bit for bit (its code keeps
  the gain at exactly 1.0 there; rendered with lv2apply, a -20 dBFS sweep and a
  -1.5 dBFS sine come out identical), so at a -1 dBFS ceiling no sound
  reference would change: the loudest peaks at -1.69 dBFS. But it holds no
  ceiling: its own Turtle says "not a brickwall limiter"; it watches the sum
  of the channels, so opposite phases pass (+6 dBFS in, +6 out); at its
  default attack a +20 dBFS sweep or noise comes out at +2.6 dBFS; and its
  gain step has no floor, so at +40 dBFS its two fastest attacks, the
  default among them, come out louder than they went in. The one limiter on the machine that holds
  a ceiling, x42's dpl (already in CI's image, not in the manifest), looks
  64 samples ahead at 48 kHz (1.33 ms, from its source), which would change
  `delay_samples` in every one of the 28 references and the rig's monitoring
  latency; its atom ports kept it from lv2apply, and nothing has shown Sushi
  hosting it. Per the brief, stopped before recalibrating anything. Also found:
  Sushi applies a track's gain after its plugins, so a limiter last on the
  master's chain sits ahead of the master volume, which goes to +6 dB. The
  defaults the brief gave for it (-1 dBFS, last on the master, placed by the
  compiler, hidden like the send and return, a read-only line in the Master
  tab) are unused, and none of that machinery was written.
- **The dip** (`ramp.py`, `Agent._dip`). An add, a remove and a move, and
  their undos, go inside it: the master's gain read, set to 0 (Sushi's
  -120 dB floor), a wait, the edit and its confirmation (a walk for an add
  and a remove, Sushi's strict answer for a move, as the routes already
  confirmed them), the gain read again and the level put back, also on a
  failure part-way or an exception. A live switch dips once around its
  removes, moves and adds, to the bypass after its last add, with its
  parameters after. *Default:* one set each way, since Sushi 1.3.0 smooths a
  track's gain itself (one pole, 20 ms rise, per 64-sample chunk with a ramp
  across each: `track.cpp`, `value_smoother.h`, `constants.h` at the 1.3.0
  tag, read 2026-11-16, not measured; nothing in the repository had recorded
  it for #131). *Default:* the wait is 37 ms, the 32 ms that smoother takes
  to fall 30 dB plus one 256-sample block; the master is more than 1 dB down
  for about 57 ms plus the edit's own commands, which are untimed. *Default:*
  a master volume set during the dip is not lost: through the agent it waits
  for the live lock and lands after; beside it (Sushi's own MIDI mapping, the
  v1 panel) it is seen on the second read, being neither the floor nor the
  level before, and left. Never logged, never undone, never saved; `GET
  /live` shows the level the dip puts back; a level that cannot be put back
  is a `warning` and stays in `/health`.
- **The load before an add.** `POST /live/add` reads the shared pw-top
  sample `GET /rig/load` reads and is refused, `409 over_budget` with the
  figure, over 80 % of the block (`top.ADD_BUDGET`, *default*); unreadable,
  it is said in the answer and blocks nothing. The page shows the refusal at
  its place, unchanged code.
- **Tests changed, for the dip or the check:** in `test_agent_edits.py`, the
  fake gained the master's gain and a `parameter` read, `edit_agent` a
  pw-top that is never this machine's, and six tests that pin the calls an
  edit makes now pin the dip's calls around them; three that fail a plugin's
  `set_parameter` aim it at the plugin, not the dip (`only`).
  `test_agent_save.py`'s agent reads the captured pw-top sample. New:
  `test_safety.py` (33) and one browser test in `test_ui_library.py`.
- The fast suite: 4532 passed, 43 skipped. Under load, two loops side by
  side of 10 runs each of `test_ui_library.py` and `test_ui_tabs.py` (106
  tests a run): 20 of 20 passed. **Not run:** the rig (nothing
  heard: no pop or its absence, no dip, no refusal), a live Sushi, the slow
  tests and the container job.
*(2026-11-16)*

**Safety: the review of PR #150 (#137).** The limiter stays out, Sonny not
having chosen. Each finding has a test that fails on 36f4cf9 and passes now,
except the move undo's, which dipped already and is now pinned.

1. `GET /live` read the dip as over once the snapshot returned, so a walk that
   read the floor mid-dip and answered after it showed -inf. It now hides the
   floor when a dip was under way as the read began or ended, or began and
   ended within it (a count of dips), with the level the last dip left; not
   where that dip could not put its level back, when the floor is the truth.
2. A master a dip could not put back was only `last_error`, which the next
   failure replaced and the next change cleared. It is now `master_down` in
   `/health` too, until the master volume is set through the agent, a dip puts
   a level back or a lifecycle command works. *Decided:* a save then writes the
   level the dip meant to put back, never the floor, and says so; once the
   player has set the master, theirs.
3. The wait assumed a 256-sample block; the rig's own captured pw-top sample
   ran at 1024. *Default:* the block pw-top last measured (kept from any
   reading until a lifecycle command), else 1024 at 48 kHz: 37 ms at 256,
   53 ms unmeasured. The gap is about 57 or 73 ms plus the edit's commands.
4. The remove that takes back a plugin an undo could not set ran outside any
   dip: it has its own now.
5. A second add could pass on the reading the first passed on. Every add drops
   the sample and the run under way, and an add that waited for the lock while
   another went in reads the load again under it (a pw-top run, about a second,
   that other live changes then wait behind).
6. An edit that timed out and a level that could not be put back raised a new
   502, losing the stuck call, so a pedal's switch closed the connection under
   the worker. The error keeps the edit's class and its `pending`.
7. The reference said a move's undo did not dip; it does, and says so.
8. Only pw-top's own `LoadError` let an add through: a pw-top that cannot be
   run, a state file that cannot be read, anything, now lets it go ahead with
   the reason in `load.why` and a warning on stderr.

Also: a gain read as nothing says so in `dip.why`, and the failed switch's
test asserts the level coming back and the restart in one sequence (the old
test, which checked them in two lists, is folded into it). The fast suite:
4548 passed, 43 skipped; `test_ui_library.py` and `test_ui_tabs.py` (106
tests) in a loop of 5: 5 of 5 passed. **Not run:** the rig (nothing heard), a live Sushi, the slow tests
and the container job.
*(2026-11-16)*

**#137, PR #150: the re-review's two findings.** A master left down by a dip
was put right only by `POST /live/parameter`. An undo or a live switch's step
that set the master volume left `master_down` standing, and a lifecycle
command that worked cleared `master_down` but left the master's warning in
`last_error`. Now every set of the master through `_apply_parameter` (the
route, an undo, a switch's step; not a dry run) puts it right, and a lifecycle
success clears both. Tests: `test_a_master_left_down_is_put_right_by_any_set_of_the_master_not_only_the_route`,
`test_a_dry_run_of_a_master_set_does_not_put_it_right`, and the lifecycle test
now checks `last_error` too; both fail without the fix. The load check's
docstring now says an add that waited reads the load again under the live
lock. **Not run:** the rig, a live Sushi.
*(2026-11-16)*

**Synth research: thick, synth-like and string-machine sounds (#166).** A
spike, `tool/spikes/synth_research/` (its README has the numbers and the
ranking); no rig file, tool code or config changed. Rendered in Sushi 1.3.0's
own offline frontend. *Found:* Sushi routes an LV2 plugin's MIDI output to
the next processor on its track, through internal plugins only; GuitarMidi-LV2
tracks chords when run at real time; Rubber Band 4.0's `wetdry` delays the
dry by 2,142 samples. **Not run:** the rig, anything heard.
*(2026-11-17)*

**Plugin research: an octave that works (#153) and pedals to add (#155).**
A spike, `tool/spikes/plugin_research/`; no rig file, tool code or manifest
changed. Renders are offline, in a bench host (`host.c`) that offers exactly
Sushi 1.3.0's host features (read from its source at the tag: urid, log,
worker, makePath, options, loadDefaultState, buf-size; atom ports connected,
`patch:writable` never a parameter, CV unsupported, latency ports read and
not compensated), bit-identical to lv2apply on five plugins, over a
synthesised guitar (no DI recording is in the repository), Ubuntu 24.04's
packages. (1) **Octave.** Nothing packaged for 24.04 is good enough. Rubber
Band 4.0's Live shifter (`lv2-rubberband#livemono`, built from source; 24.04
has 3.3.0, Launchpad shows 4.0.0 from 26.04) is the cleanest octave up of
the candidates tried, polyphonic, deterministic, valgrind-clean and NaN-free
over 270 s; latency port 3,421 samples, a 500 Hz burst out after 3,203 (67 ms),
about today's gx_detune_ (port 1,984; its octave 3,142 samples behind the dry
note at electric-octave-up's settings). *Recommended*, at the cost of carrying
the build. Nothing quick is clean on chords: MOD's Drop (built) is right for
single notes an octave down at 652 samples; gx_oc_2_, MaPitchshift, swh's and
mda's shifters are not usable as an octave. (2) **Two manifest URIs cannot
load on 24.04**: rubberband-lv2 3.3.0 declares `#r3mono` and `#r3stereo` but
its library exports `lv2-rubberband-r3#mono`/`#stereo`; `plugins check`
passes, instantiation fails. No rig uses them. Also: swh pitchScaleHQ's
library has an unresolved `fftwf_execute`, and mda Tracker passes its input
through unchanged. (3) **Pedals**, ranked: GxBigMuffPi, fomp Auto-wah,
GxTremolo, GxZita_rev1-Stereo, abGate, GxPhaser, mda Leslie (already in the
manifest), GxFlanger, Gxshimmizita, GxEchoCat; seven come from guitarix-lv2,
already in CI's image; fomp and abgate would be new packages. **Not run:**
Sushi itself (its AppImage was not executed), the rig, anything heard; CPU is
the container's; gx_livelooper_, MOD's Harmonizer, x42 fil4, ZAM and B.Shapr
were not rendered. The fast suite: 4585 passed, 35 skipped.

**Delete a rig file from the UI, and Undo (#129).** Each row of the rack's
rig picker has **Delete**; the stage's picker has none. `POST
/rigs/{name}/delete` moves `config/rigs/<name>.yaml` to
`config/rigs/.deleted/<name>-<UTC stamp>.yaml` (`rigbin.py`), and `POST
/rigs/{name}/restore {"entry"?}` moves it back. *Decided:* (1) **Undo across
a reload** is the restore taking the bin entry the delete answered with,
which the page keeps in its own storage (`sushi-rig.binned`) as it keeps the
lock and the open tab; with no entry the restore takes the newest of that
name's, for `curl`. It needs nothing of the agent's memory, so an agent
restarted meanwhile does it too; another browser does not offer it. (2)
**The confirm is a dry run** of the delete (`{"dry_run": true}`), so its
refusals are the delete's own; it shows "X moves from program a to b" for
each rig whose number moves and nothing about programs when none does, and
what git's HEAD holds of the file: committed, with `git checkout HEAD --
config/rigs/<name>.yaml` (and, when the file differs from HEAD, that the
changes since are only in the bin), or not committed, the bin its only copy.
(3) **The running rig** is `/health`'s `rig.rig`, the state file's file, not
the config's name: refused `409 running` under the lifecycle lock, and its
row's Delete is off with the reason under the list. A v1 run holds no rig
file and greys out none. (4) **Names** are plain: no `/` or `\`, no `..`, no
leading dot, no control character, refused `409 name` however the URL spelt
them (`%2F`, `%2E%2E`); a plain name `/rigs` does not list is 404. Not
`validate_name`, which is for a name a new file is given: a listed rig such
as `Guitar.Vocal` can go and come back. (5) **Undo is refused** `409 taken`
when a file of that name is there again (never replaced: the place is
claimed by creating it, and the binned file stays), and `409 gone` when the
bin file is not there; the page keeps Undo after `taken` and drops it after
`gone`. (6) **The bin is in no list of rigs** with no change to any of
them: `program_order` (so `/rigs`, the picker and the Program Change
numbers), `render.rigs_to_check` (the sound references) and
`rig_fixtures.committed` all glob `config/rigs/*.yaml` and nothing deeper;
a test pins each. It is gitignored twice, a line in `.gitignore` and a
`.gitignore` of `*` the bin writes in itself (as `.sushi-rig/` does), so a
`git add config/rigs` never commits it. Nothing is committed or staged by
either route. Tests: `test_agent_rigbin.py` (40) and `test_ui_rigbin.py`
(4 of the decisions, 8 in the browser). The guide (`building-a-rig.md`, a
new "Delete a rig"), `docs/reference/agent.md`, `web-ui.md` and the two
guide pictures with the picker in them (`rack.png`, `start-a-rig.png`)
follow. Merged origin/master (#156) on the way. The fast suite: 4638 passed,
35 skipped. Under load, two loops side by side of 5 runs each of
`test_ui_rigbin.py`, `test_ui_tabs.py` and `test_ui_library.py` (118 tests a
run): 10 of 10 passed. **Not run:** anything on the rig machine
(no Sushi here): no rig deleted or put back there, and no Program Change
sent from a pedal after a delete, so that a pedal's numbers move as
`program_order` says is shown only through that function; no phone or touch
screen; the reload that keeps Undo is Playwright's in one browser context;
the slow tests and the container job. `docs/ui/rack.png`, taken by hand, is
not retaken and shows the picker without Delete.
*(2026-11-16)*

**Delete a rig: the review of PR #160 (#129).** Each finding has a test (not
each run against the code before it). (1) **No placeholder.** A restore
made an empty file at `config/rigs/<name>.yaml` and moved over it, so a file
the CLI's `save`, a `git checkout` or an editor wrote meanwhile (none takes
the agent's lock) was replaced, or removed on a failure; the empty file was
listed meanwhile and, left by a crash, made every Undo `taken`. Both moves
are now a hard link, which fails atomically if the name is taken, and an
unlink of the old name; a delete unlinks the rig file only while it is
still the file it linked (device and inode), else takes its link back and
is refused `409 changed`. Left: the instant between that check and the
unlink. (2) **Cross-site POSTs**: both routes refuse with 403 a request a
browser marks `Sec-Fetch-Site: cross-site`, or whose `Origin` is not the
agent's own scheme, host and port (another port of this machine included),
or `null`; no header (curl, the CLI) and this origin (the page, a phone on
the LAN) pass. `cross_site_refusal` is pure over headers and `Host`, for a
middleware over every POST route, which is its own issue. (3) **Long
names**: an entry was held to the name's 200-byte cap, so a rig of 179 to
200 bytes went and could not come back; an entry's rig part is now held to
the name rule and the entry to the cap plus stamp and suffix. (4) **Symbolic
links** (a rig file, the bin, an entry, or a path resolving outside
`config/rigs/` or the bin) are refused `409 link`, never followed. (5) The
`git checkout` given is `shlex.quote`d, shown restoring `my rig`, `it's` and
`x$(touch pwned)` through bash with nothing run. (6) **Undo checked
again**: `GET /rigs/bin` lists the bin, newest first, with `back` (a rig of
that name is in `config/rigs/` again) and `agent` (a hash of this machine's
name and the checkout's path). The page keeps up to five Undos, newest
first, under that `agent`, offers one only while the bin still has it and
its rig is not back (read with `/rigs`, and again after every delete and
Undo), lets go of one that is not, in storage too, and says a `taken`
refusal once without keeping its Undo. Deleting B keeps A's. (7) **One
notion of the running rig**: `GET /rigs` gives `running` from the agent's
own (`running_rig_listed`: the file `/health` names, resolved, among those
listed), the page marks that row, and reads `/rigs` again whenever
`/health`'s run changes (a pedal, another page). A refusal that may pass
(`busy`, no answer) offers **Try again** in the confirm. (8) The guide and
`agent.md` say `git clean -x` empties the bin. Also: `test_ui.py`'s check of
`/rigs`'s answer gains `running`. Merged origin/master (#157). Tests:
`test_agent_rigbin.py` 69, `test_ui_rigbin.py` 17 (6 of the decisions, 11 in
the browser). The fast suite: 4672 passed, 35 skipped. Under load, two loops
side by side of 5 runs each of `test_ui_rigbin.py`, `test_ui_tabs.py` and
`test_ui_library.py` (123 tests a run): 10 of 10 passed. **Not run:** the rig machine, a phone, a
pedal's switch (stood in by the state file changed under the agent), a real
cross-site page (the headers are set by the test, as a browser sets them),
a filesystem without hard links (the moves then fail with a 500 and move
nothing), the slow tests and the container job.
*(2026-11-16)*

**#129, PR #160: the re-review's two findings.**
- **Impossible stamps.** A bin file shaped like an entry, but stamped with no real time (say month 13, from a hand rename), made every `GET /rigs/bin` a 500. After a reload, the page then offered none of its kept Undos. `rigbin.parse_entry` now refuses such a stamp, so the listing leaves the file out and a restore of it is refused with 409.
  - Test: `test_a_bin_file_whose_stamp_is_no_real_time_is_left_out_and_the_listing_still_answers`, which fails without the fix.
- **DNS rebinding.** `cross_site_refusal`'s docstring said binding to localhost defends against it. It does not: a rebound page sends its own name as both `Host` and `Origin`, so it passes. The docstring now says so. A `Host` allowlist is left to #161, which puts the check on every route.
- **Not run:** the rig, or a real rebinding page.
*(2026-11-16)*

**The octave pair is out of every rig; electric-octave-up is retired (#152).**
Both gx_detune_ units (`octave_down`, `octave_up`) are removed from the nine
rigs of `config/rigs/` that had them (accustomed, clean, electric-chorus-2,
electric-chorus-hall, electric-delay, electric-spacey-delay, electric_board,
hard-feelings, hard-feelings-record), and their descriptions no longer list an
octave. electric-octave-up, which existed for its octave up, is in
`config/retired/` with its v1 config and both references
(`retired/rigs/`, `retired/sound/`; its README says how to bring it back).
Rigs are not generated from `config/src/`, which builds the v1 configs only,
so `config/src/` and `config/*.json` are left as they were: the v1
`electric_board.json` still runs the pair at no shift. gx_oc_2_, the other
octaver (electric-chorus, electric-clean, bypassed in both), was not in the
issue and stays. The plugin stays in `plugin-manifest.txt`. **Measured here**,
with Sushi 1.3.0's release AppImage over this machine's Ubuntu 24.04 plugin
packages (the CI image's): `nulltest --all` on master passed every one of its
28 references, and a calibration of master here reproduced 26 of them to the
last digit (the other two, electric_board's and electric-octave-up's rig, are
the two gx_detune_ made non-deterministic), so a calibration here is CI's.
(1) **electric_board** ran the pair unbypassed at the plugin's defaults, so its
sound changes: +0.2 dB overall, 8 to 20 kHz +12 dB, and the strongest path's
delay from 4163 samples to 1 (the 4163 was the pair's, not the delay pedal's
echo, as the old reference guessed). Its reference is re-recorded; without
gx_detune_ it renders the same twice, so its tolerance is the measured 0.0001
dB, not the hand-set 0.01. (2) **The bypassed ones are not bit for bit the
same**, which was not expected. Rendered before and after, sample by sample,
every rig whose pair was bypassed differs, in frames 1 to 511 only (-37 to
-40 dB against the signal there), and then where the delay and reverbs repeat
those frames, under -96 dB within a second. Sushi 1.3.0 starts each processor
running and ramps a saved bypass in over 10 ms (`BypassManager`,
`processor.h`: 7 chunks, 448 frames), so a bypassed plugin is heard fading out
at every load; without the pair there is nothing to fade. Six rigs still pass
their references; electric-delay, electric-spacey-delay and
hard-feelings-record's board moved 0.0001 to 0.0002 dB against a 0.0001
tolerance and are re-recorded, in a commit of their own. Each re-recording is
three calibrations, identical. After: `nulltest --all` passes all 26, with no
orphaned reference. `tests/test_render_spread.py` (opt-in) read the retired
v1 config and references from `config/`: it now reads the frozen v1 copy and
`config/retired/sound/`, and its electric_board row is priced against
nothing, since the frozen board still has the pair; run here with
`SUSHI_RIG_SPREAD=1`, with `test_every_v2_rig_sounds_like_its_reference`: 27
passed. The frozen fixtures and their pins are untouched. Docs: the known
issue in `docs/reference/plugins.md`, `troubleshooting.md`, `testing.md`,
`rig-file.md`, `agent.md`'s example and `repository-layout.md`. The guide's
pictures show `ui_fake.py`'s invented rig, not a committed one, and were left.
**Not run here:** anything on the rig (nothing heard; the load fade of a
bypassed plugin is read from the source and the renders, not heard); the CI
container job, whose calibration this one stands in for. *(2026-11-16)*

**A Mix on each reverb, and one knob that drives several parameters (#154).**
Sonny chose to keep MaGigaverb as the hall, with one Mix; it is not swapped for
MVerb, and MVerb has no profile (made optional, not done). **The room**
(`urn:ardour:a-reverb`, `tool/examples/profiles/a-reverb.yaml`): Blend shown
as **Mix**, then Room size; its own Enable hidden. Rendered here with lv2apply
on a plucked, guitar-like input (an E minor strum, a single A, a muted stab;
peak -12 dBFS): Blend 0 is the input exactly, 1 has no direct signal left,
0.5 is half of each, so Blend is a straight linear crossfade, and so it dips:
at 0.5 the level is 4 dB under dry. It is shown 0 to 1, as the plugin
declares it; the profile cannot give it a unit. **The hall**
(`magigaverb.yaml`): a profile could not make one control of several
parameters, so it can now: a `controls` entry (profile.py, "Controls"), a knob
whose travel, 0 to 100 %, sets each parameter it `drives` along a curve
(`linear`, `sine`, `cosine`) between real values at 0 and 100 %, validated
against probe's facts like a parameter (each driven parameter real, numeric,
both ends in range; `drives` a judgement, never `fact`; a driven parameter
left showing is warned of). The page (rig.js `makeMix`, `mixTargets`,
`mixPosition`; app.js's knob) sets one by sending each driven parameter
through `POST /live/parameter`, as its own knob would, so each is logged,
undone and saved as that parameter: **Undo takes one parameter at a time**, so
one step of Mix is three presses (grouping them would be a change to the
agent's log, not made; since made, by the review below: one change a step).
It shows the control from what its parameters are,
the nearest point of its curve (least squares, as a fraction of each range)
when they are off it, with a note saying so, and sends nothing until it is
turned. Mix drives dry on `cosine` from 1 to 0, early on `sine` from 0 to 0.8
and tail on `sine` from 0 to 0.4: equal power, with early twice tail as six of
the eleven rigs with a hall have it (0.16 and 0.08; corrected by the review
below, which this first said of every rig). Hidden: dry, early, tail. Primary: Mix,
Room size, Reverb time (log knobs). Advanced: damping, bandwidth, spread. No
rig's saved values change, so no reference does. **Rendered here**, through
Sushi 1.3.0's offline frontend as the compiler builds a one-plugin mono
channel, at the rigs' hall settings (revtime 3.7, roomsize 87, damping and
bandwidth 0.12, spread 0), the same input: Mix 0, 25, 50, 75 and 100 % gave
-32.92, -32.93, -32.95, -33.07 and -33.36 dBFS RMS, so the midpoint is where 0
% is and the whole travel is within 0.44 dB; the saved hall (dry 0.92, early
0.16, tail 0.08) gave -33.18 and shows as Mix 14 %. At the plugin's defaults
(revtime 11, roomsize 75) the wet is louder, and the same travel rises 3.6
dB: the ends were chosen at the rigs' settings. 0.4 and 0.2 at 100 % would have
put the saved hall on the curve at about 25 %, but fell 2.9 dB across the
travel. **Found in the plugin:** MaGigaverb's dry, early and tail at 0 are not
silence. Its Gen source (DPF-Max-Gen, `plugins/gigaverb/gen_exported.cpp`,
read 2026-11-16) adds the input, unscaled, ahead of the three allpasses on its
output (`add_859 = add_847 + in1`), so a copy of the guitar, smeared over a
few milliseconds, is always there at the input's level: an impulse of 0.25
comes out at 0.0732 at once with all three at 0, which is 0.75 x 0.625 x 0.625,
the three allpasses' gains. So 0 % is the dry level plus that copy (4 dB over
the input, and coloured where the two add), and 100 % still has it; no
setting of the plugin's is wet only. Tests: `test_profile_controls.py` (the
two profiles clean against their real probes, canonical, and the validator's
refusals), `test_ui_mix.py` (the flattening; the curves, equal power, the
read-back and the nearest point in rig.js; and in Chromium over the fake with
a hall added: a page that loads shows the nearest Mix and sends nothing over
several polls, a step sends one set of each of the three through the agent
and the log, the poll after sends nothing, three undos put the saved values
back, and a typed 50 % is saved as its three levels with nothing else
moved). `test_library.py`'s "the one profile" and the drawer test's
a-reverb name assumed no other profile; they now take whatever profiles
there are (a-reverb is named "ACE Reverb", its profile's restated name, where
its bundle is not captured). `ui_fake.py` can carry a hall and a rig file of
the test's own. The plugin-profile skill, `web-ui.md` and the guide say how
Mix behaves. The probe facts are committed (`tests/fixtures/probe_MaGigaverb.json`,
`probe_a-reverb.json`). **Not tried on the rig:** nothing heard; how a Mix
turned live sounds while its three sets land one after another; a phone; the
container job. *(2026-11-16)*

**Mix, answering the review of PR #159 (#154).** (1) **A hall saved off the
curve jumped on the first touch.** electric-delay and electric-chorus save
the hall at dry 0.81, early 0.16, tail 0.09, electric-spacey-delay at tail
0.11; shown at their nearest point (16.5 and 17.3 %), one step along the
curve from there raised dry about 1.5 dB and early up to 2.9 dB (rendered
through Sushi at each rig's own hall settings: +0.8 dB overall). Now a turn
starts from the levels as they are (rig.js `mixAnchor`, `mixPath`): each goes
from its value to its curve's own end, at the pace the curve itself goes from
the point shown to that end, so the point shown leaves every level as it is,
0 and 100 % are still exactly the curve's ends, and on each side each level
moves one way only (turning up never raises dry; turning down never raises a
wet level). The knob keeps that start while the levels are where it put them,
and takes a new one from whatever they are otherwise (a load, an undo,
another page). Rendered, first step up and down: electric-delay and
electric-chorus dry -0.02 / +0.13 dB, early +0.32 / -0.28, tail +0.27 /
-0.28, overall +0.02 / +0.04 dB; electric-spacey-delay dry -0.03 / +0.07,
early +0.49 / -0.15, overall +0.03 / +0.01; the 0.92 / 0.16 / 0.08 hall
(shown at 13.8 %) at most 0.53 dB on a wet level, overall +0.00 / +0.03.
*Decided:* "no more than a normal step on the curve" is held as no more than
a 1 % step moves that level where the curve is steepest, not where the
curve is at the point shown: a hall at dry 0.81 has 0.19 to go to reach 1.0
at 0 %, where the curve at 16 % has 0.03, so some step down has to move dry
more than the curve does there. The tests take every distinct saved hall,
the committed rigs' (through `committed_that`) and the frozen rigs' (which
hold the off-curve ones), and assert the first step each way: one way per
level, within that bound, dry under 0.2 dB, and the ends the curve's.
The MANIFEST's "early twice tail as every rig's hall has it" was wrong: six of
the eleven rigs with a hall have 0.16 / 0.08; corrected above. (2) **Undo.** A
knob today is one log entry per value sent: the page's sender keeps one send
in flight per control and sends the newest value when it returns, so a drag
is a few entries, each undone by one press. Mix sent three such streams, so
three entries a step and the hall part-way between steps after each undo.
Now `POST /live/parameters` sets several of one processor's parameters as one
change (one entry, `op: "parameters"`, undone as one, refused as stale if any
of them moved since, unsaved as each parameter, saved from Sushi as any is),
and Mix sends one per step under one key: the same entries and undos as a
knob, and each undo puts back a whole earlier setting. Tested: ten steps of
Mix and of the Drive knob, each at most ten entries, every undo leaving the
three as one of the steps had them. (3) **All or none.** The route reads and
checks every parameter before setting any; if Sushi refuses one part-way, the
ones set are put back, newest first, and the error keeps its class (502, or
504 with its pending call) and says what was put back or could not be.
Tested with the fake refusing `early`: dry set and put back, tail never set,
nothing logged, the page showing the reason. The page's sender dropped a
value asked for while a send that failed was in flight; it now says the
failure and sends that value. (4) A drive with `at_0` equal to `at_1` is
refused (`constant-drive`), and a control whose drives are all so
(`constant-control`). (5) A control sharing an order with a parameter in its
group is warned of (`duplicate-order`). (6) The panel refuses `controls` that
are not a list of mappings (`PanelError`). (7) `curveAt` throws on a curve it
does not know, `makeMix` will not draw one (said in its note), and the panel
leaves one out. (8) The agent's library test names the profiles it expects
(the Tube Screamer's, a-reverb's, MaGigaverb's; MVerb has none). The hall's
Mix sweep, rendered again through Sushi: as before (-32.92 to -33.36 dBFS).
Docs: the guide, `web-ui.md`, `agent.md` (the route) and the skill. Merged
origin/master (#156, #157) first. **Not tried on the rig:** nothing heard,
a phone, the container job. *(2026-11-16)*

**#154, PR #159: the re-review's two findings on the batched route (`POST /live/parameters`).**
- **A master left down could be cleared too early.** The route cleared `master_down` as soon as the master's gain was set. A batch whose next parameter then failed put the gain back to the floor with the warning already gone, and a save afterwards wrote the floor as the rig's volume. Now `_master_back` runs only once every parameter is set.
- **Put-backs went through a stuck connection.** After a 504, the route went on putting back the parameters already set, through the connection a call was still stuck in and under the live lock. Each put-back waited `LIVE_TIMEOUT` again, and only the first stuck call was kept, so the connection could be closed under a later one. Now nothing more is sent after a call that did not answer, or after a put-back that did not answer. The answer names each parameter that was not tried, and keeps the `pending` of the call that is stuck.
- **What is still not covered:** what such a failure leaves changed is not logged. The answer says to read `/live`.
- **Tests:** `test_a_batched_master_change_that_fails_part_way_leaves_a_master_left_down_still_down`, `test_a_batched_master_change_that_works_puts_a_master_left_down_right`, and `test_a_batch_whose_set_does_not_answer_puts_nothing_back_through_the_stuck_connection`. The first and third fail without the fix.
- **Not run:** the rig.
*(2026-11-17)*
**A saved rig no longer turns CI red for want of a sound reference (#144).**
The sound check did two jobs, catching a change of code or plugin that alters
the sound and pinning the sound of files the owner is meant to edit; it now
does the first with rigs the owner cannot touch. (1) **The frozen rigs carry
the pinned references**: `tool/tests/fixtures/sound/`, twelve, one for each
channel of the eleven frozen rigs, checked exactly by `nulltest --all` (as
"frozen <rig>.yaml") and by the new slow
`test_every_frozen_rig_sounds_like_its_reference`; a reference missing, a
sound changed or an orphan there fails. Eleven are config/sound/'s files of the
same name at 155e6c8, byte for byte, where each committed rig compiled to the
very channel config its frozen copy does (checked here, for all twelve
channels of the frozen set) and CI run 43891871551, on that commit, found
every reference "sounds the same". electric-chorus-2's is
`config/sound/electric-chorus-2.yaml` from before 8c9bb76, which renamed it
to the two-channel rig's `.board`: the two differ in their `config:` line
alone, and the frozen rig's channel differs from the board's in its
`_wiring` metadata alone, which no render reads. Each is pinned by sha256 in
`test_rig_fixtures.py`'s CHECKSUMS, the git blob's, with where it came from;
no other pin changed. (2) **A committed rig's reference records which rig it
was made from**: `made_from: {rig, hash, hash_rule}`, the hash a sha256 of the
rig file as parsed (`yaml.safe_load`, as `load_rig` reads it), its mappings in
key order, every whole number written as an int (so `1.0` and `1`, `-0.0`
and `0`, `1.000e+2` and `100` hash alike), compact json, with the rule's
number inside what is hashed (`nulltest.rig_hash`, `RIG_HASH_RULE = 1`).
Comments, layout, quoting and key order change nothing; a value, a key, a
list's order or a bool against a number does; and a compiler change makes no
reference stale. The sixteen rig references in `config/sound/` were stamped
with their rigs' hashes as of 155e6c8 (four lines appended to each, the rest
untouched), on the same evidence: CI run 43891871551 compared every one of
them with its rig at that commit, and none of `config/rigs/` has changed
since. (3) **The rule** (`cli._nulltest`): a committed rig whose reference
was made from it is compared exactly, as before, and a difference fails; one
changed since, with a reference that records no rig, or with none, is
rendered and held to `heard_findings` alone (two sides, neither silent,
within `BALANCE_DB`, 1 dB, test_stereo's guarantee and now its constant; NaN
was already refused by `measure`), and is then **STALE**, a warning: beside
the channel, and as one `STALE-REFERENCE:` line in the summary.
`--candidates DIR` calibrates each stale channel (two renders) and writes its
candidate there with its `made_from`. A committed rig's orphaned reference is
a warning (`ORPHANED-REFERENCE:`); a v1 config's or a frozen rig's still
fails. Every rig render, stale, compared or calibrated, fails on NaN,
silence, one side or more than 1 dB between them whatever its reference says,
and `--calibrate` writes no reference for such a render. A fingerprint of a
render whose left side is silent now records no delay, rather than raising
"no correlation" from `estimate_delay`, so that the finding is the silence.
The v1 configs are as they were. **The job** (`rig-container.yml`) runs
`nulltest --all --candidates`, turns the STALE lines into one warning
annotation that names each channel and holds each candidate, prints them in
the log, uploads them as `stale-sound-references`, and warns on the orphans;
its exit is nulltest's, so warnings alone leave it green. The failure-path
calibration now also calibrates the frozen references, into `frozen/` of
`sound-reference-candidates`. `test_every_v2_rig_sounds_like_its_reference`
holds each committed rig to the generic checks, and to its reference only when
that was made from it, warning otherwise. Tests (`tests/test_sound_refs.py`,
49): the hash's stability and its changes, staleness, the generic checks,
and through `cli.main` on a temporary checkout with a passthrough for Sushi:
an unchanged rig compared exactly and a code-made change failing, a rig
rewritten with its numbers written otherwise still compared, a changed rig
STALE with its candidate (which, committed, passes), a new rig, a reference
from before the record, a broken `made_from`, NaN, silence, either side alone
and imbalance failing with and without a reference, a one-sided reference
failing the exact compare too, calibration refused, the orphan warning, and
the frozen rigs failing by name; and the workflow's own warning shell, run
in bash on nulltest's real output. The two orphan tests of test_render.py now
name `.v1-mono` references, which still fail; test_workflow_retries.py counts
the two new greps. Docs: `testing.md` (a table of what fails and what warns),
`rig-file.md`, `repository-layout.md`, and the guide, `saving.md`'s "When you
push a saved rig", with a line in `building-a-rig.md`. **Run here:** the fast
suite, 4646 passed and 35 skipped (4585 and 35 on 155e6c8 here); `nulltest --all` over this checkout with a passthrough
for Sushi (`--sushi`, a shell script that copies its input): all 40 checks
found their references, 12 v1, 16 committed (compared exactly, none stale) and
12 frozen, with no orphan, and each failed as a passthrough must. **Not run
here:** Sushi (there is none on this machine; `lv2apply` is, but renders one
plugin and not Sushi's graph, so it would check nothing these references
describe), the slow tests, the rig, and the container job, which is the first
real render of the frozen references from their new place and of the
warning annotation. Step 4 of the issue, the job committing candidates
itself, is not done. *(2026-11-16)*

**#144, PR #158: the review's five findings.** (1) **A silent v1 render could
be calibrated and then pass for good.** The guard that let a render with a
silent left side be fingerprinted (no delay, rather than "no correlation")
took away the one thing that had stopped a silent v1 render: v1 configs are
not held to `heard_findings`, and `compare` passes a side silent in both. So
a plugin update that silenced a v1 config failed `--all`, and the failure
path's `--calibrate` wrote a silent candidate that, once committed, passed
every silent render after it. Now every render is held to what it plays
(`nulltest.played_findings`): a rig to `heard_findings`, a v1 config to
`v1_findings`, its left side not silent (its right may be). That is added to
every exact comparison, and `render.calibrate(refuse=...)` raises `Unplayable`
on either of its two renders, so no reference is written of one by
`--calibrate`, `--calibrate --missing`, `--candidates` or the job's failure
path; a recalibration leaves the committed reference as it was. (2) **The
hash covered what the render never uses.** Rule 2 (`RIG_HASH_RULE`) hashes
`rendered_part`: `schema_version`, `host`, and the channels and master less
their machine roles (`nulltest.RENDERED`). Read off the compiler, not
assumed: `compile_rig` takes the tracks from the channels' names, widths,
chains, levels and strips and the master's chain and level, and `host` as
`host_config`; `name`, `description` and `meta` go to `_meta`, the amp to
`_amp`, the roles to `_wiring`, all of which Sushi ignores, and a render
compiles without a controller, so the MIDI map reaches nothing (its blends
act only on captured state, which a render has none of). Then shown: on all
eleven frozen rigs, changing the amp's levels, taking the amp off, the
description, `meta`, adding a MIDI map, every channel's input, the master's
output and the rig's name leaves Sushi's part of every rendered config, and
the hash, as they were; a level, the master's level, `host` or a plugin
taken out changes both. A key added to the rig format fails a test until it
is placed. The sixteen committed references are re-stamped under rule 2, on
the evidence the first stamps had (CI run 43891871551 on 155e6c8, and
`config/rigs/` unchanged since, checked again). (3) **The STALE annotation's
title lost its names at the comma**: a workflow command's properties are
split on `,`. The title is now `N rig channel(s) STALE`, with no comma or
colon, and the names open the message. The test reads the job's output as
the runner does, properties split on `,` and ended at `::`, and checks the
title whole. (4) The rule test patches `RIG_HASH_RULE` and sees the hash
change; an unchanged rig compared exactly fails on silence and on a silent
right side (the earlier "with its reference" case was stale, as the review
said); the workflow's shell runs as GitHub runs a step, `bash --noprofile
--norc -eo pipefail`, with and without warnings to give. (5)
`test_render_spread.py` prices the frozen rigs against
`rig_fixtures.FROZEN_SOUND`; its v1 row still reads config/sound/'s
`.v1-mono`, the only reference of a v1 config there is, so when
PR #159 retires electric-octave-up that row needs its path
then. Docs: `testing.md`, `rig-file.md`, `saving.md`. Merged master's #157
(a spike), MANIFEST kept both. **Run here:** the fast suite, 4683 passed and 35 skipped. **Not
run here:** Sushi, the slow tests, the spread table, the container job.
*(2026-11-16)*

**#144 after #152: master's octave removal merged, every reference stamped,
and all of it rendered.** ebc7db0 (PR #159) merged into PR #158's branch.
MANIFEST kept both sides. `config/sound/` takes #159's four re-recorded
references as they are on master, byte for byte (electric_board,
electric-delay, electric-spacey-delay, hard-feelings-record.board); the merge
had put this branch's rule-1 stamp, of the rig before the removal, under
three of them. The retired electric-octave-up's two references keep the
`made_from` they had, which is of the retired rig file, unchanged by the
retiring. `test_render_spread.py` prices both rigs against the frozen
references, electric_board too (master had priced it against nothing, the
committed board having lost its pair), and the v1 row reads the frozen v1
config and `config/retired/sound/`'s `.v1-mono`, as master does. Then every
committed reference was stamped with the rule-2 hash of the merged rig file:
seven re-stamped (the other channels of the rigs #152 changed), four stamped
for the first time (#159's re-recordings), and four already current
(electric-chorus, electric-clean and guitar_vocal's two, which #152 did not
touch). **Rendered
here, before committing**: Sushi 1.3.0's release AppImage (git
08f24e9cd47ce2f95c827db19350593b023cebe9, the build options vst3, lv2, jack,
rpc control, ableton link), over a `plugins/` assembled from this machine's
Ubuntu 24.04 packages (`plugins assemble` and `check`, 54 URIs; guitarix-lv2
0.46.0, the CI image's set), `nulltest --all --candidates`: all 38 checks
"sounds the same", the 11 v1 configs, the 15 committed rig channels compared
exactly against their new stamps (none STALE, so no candidate was written),
and the 12 frozen references, which is their first render from their new
place, electric-chorus-2's old reference among them; no orphan, no retried
render, exit 0. So each stamp is of a reference that matches its rig as it
now is. The slow tests of `test_convert.py` and `test_sound_refs.py` with that
Sushi: 23 passed (11 frozen, 12 committed rigs, no warning). The spread
table's priced rows (`SUSHI_RIG_SPREAD=1`): the frozen octave up 0 of 38
finite renders outside its frozen reference, the v1 config 0 of 39 against
the retired `.v1-mono`, the frozen board 0 of 40 against its frozen
reference; 7 passed. `./sushi` and `plugins/` were a link and a folder made
for this and removed after. The fast suite: 4664 passed, 33 skipped (fewer
than before the merge: electric-octave-up's committed rig, and the cases
over it, are retired). **Not run here:** the rest of the slow suite, the
container job and its annotation, the rig.
*(2026-11-17)*

**Channel presets, step 1 of 6: the file (#127).** A channel's sound, saved
by name apart from any rig: `config/channels/<name>.yaml`, read and written
by `tool/src/sushi_rig/presets.py`. It holds `kind: channel`,
`schema_version: 1`, its `name`, the chain with each plugin's settings and
bypass (entries as a rig file writes them), the channel's `level` when not
unity, the `width` it prefers, and two optional lines of where it came from
(`saved_from: {rig, channel}`, and `heard_through_amp`, the model the amp in
front of it played, since the amp is not part of a preset). **No input.**
Written by `write_rig`'s rules through yamlmerge (in place, comments kept;
fresh under a header saying what it is). The validator is two layers:
`parse_preset` for the shape (unknown keys refused, `input:` among them; a
`_to_stereo` name refused, as in a rig file; a plugin twice; no URI), and
`check_preset`, which compiles the chain as a one-channel rig with the real
compiler and the committed port table, so the amp, a plugin missing from
`plugin-ports.txt` and a name that becomes the compiler's own are refused in
its words. **Names are per channel**: a preset stores base names (the
channel's prefix taken off, `guitar_compressor` on `guitar` is
`compressor`; none taken off where that would make two names one), and a
load names each for the channel it lands on (`lead_compressor`), so two
channels from one preset compile with distinct processors (tested; #125's
copy of a rig's channel, unrenamed, is still refused for the duplicates).
Also pure and tested here, for the steps after: what a load does to a MIDI
map (a mapping follows the same plugin, by URI, under its new name, or is
orphaned and said with why), and when to say a channel has no amp. Decided:
the preset carries no amp and records the one it was heard through, rather
than an amp section, since the amp is one Carla instance (an amp per
channel is out of scope); a preset's identity is its file name; a level at
unity is written nowhere, as in rig files. Tested against every channel of
every frozen rig (`tests/test_presets.py`, 53 tests), and the checkout's
`config/channels/` (empty today) is held to the same validity, assuming
nothing of what is there. **Not tried on the rig**: nothing here touches
Sushi; no preset has been saved or loaded on the rig machine.
*(2026-11-17)*

**Channel presets, step 2: Save channel as… (#127), the agent's half.**
`POST /rig/channels/<channel>/save-as {"name", "replace"?}` writes the
running rig's channel as it plays into `config/channels/<name>.yaml`, not
committed. The capture is a save's, under the live lock with the log's adds
and removes (`live_edits` over `_chain_log`, #156), folded by
`rigfile.fold_state` exactly as `POST /rig/save` folds it, and the channel's
entry of that fold is the preset: so a preset holds what a save of the rig
would write for that channel, and **never a `_to_stereo` copy** (a fold
never writes one; `from_channel` drops any name ending so as well). Its
plugins are stored under base names, its width as the preferred width, and
`heard_through_amp` when it plays from `guitar-in` with the amp running
(`running_amp`: none for `--no-amp`). Refused as a save is (`no_rig`,
`panel`, `v1`, `changed`, `not_saved` for a capture of another rig), and
`no_channel`, `taken` (a preset of that name, unless `"replace": true`,
which updates the file in place keeping its comments and its
`description`), `preset_problem` (a chain that would not compile as a
preset). `GET /presets` lists config/channels/ with each preset's width,
level, plugins, amp and origin, or why it cannot be loaded. Decided: a
channel save is **not logged** and does not touch the unsaved count, since
the rig is unchanged; it takes the live lock (as a save in place does), not
the lifecycle lock. Tested (`tests/test_agent_presets.py`) on a temporary
checkout of the frozen rigs, against `test_agent.RigLive` loaded from the
real compile, whose chains hold the compiler's copies. **Not tried on the
rig.** *(2026-11-17)*

**Channel presets, step 3: loading one onto a channel of the running rig
(#127), the agent's half.** `POST /rig/channels/<channel>/load {"preset",
"discard"?, "drop_midi"?}` replaces the channel's chain with the preset's
and its level with the preset's (its input, width and strip stay), each
plugin named for the channel (`lead_compressor`), **writes the rig file**
in place, and then plays it through the live switch (#112), as a revert
does (`_revert_switch`, now taking a `mark` and its words): live where
`rigfile.diff` can do it (removes, adds, moves, parameters, bypass, the
send's level), by restart where not, with `why`. The switch's `op: "rig"`
entry is the baseline, carrying `args.preset`, so nothing is unsaved after
it and Undo stops there, as after a revert. **Refused while there is unsaved
live work** (409 `unsaved`, `load_refusal`) unless `"discard": true`. The
file as it was is kept as a revert point first (`saves.keep`, `how:
"before loading channel preset X onto Y"`) unless a save already keeps it,
so Revert… goes back. **Every refusal before anything is written**:
`no_preset`, `preset_problem`, `no_channel`, `name` (a made name past the
naming rule), `rig_problem` (the compiler's own words, e.g. a name another
channel has), and **`midi`**: a mapping onto that channel's old plugins
**follows** the same plugin (by URI, under the same base name) to its new
name, and one that would point at nothing (no such plugin, or a plugin of
that name that is another plugin) is refused with each mapping and why
(`mappings`), or with `"drop_midi": true` dropped and said (`dropped`).
**Found and fixed on the way:** a chain replaced whole could not be written
by a plain merge into a flow-style chain (guitar_vocal's): ruamel folded the
new entries' parameters across lines mid-key and the read-back refused it,
so `write_rig` gains `replace_chains`, which takes the old chain out with
its comments and writes the new one as new entries (block style). **Found,
not fixed (it is not this issue's, and fixing it changes how saves write
rig files):** the same folding makes `POST /rig/save` of a rig whose chain
entries are flow style and carry no `parameters` (the committed
guitar_vocal) write a file the next save refuses as a layout it cannot
reproduce; shown on a frozen copy here, and not reported by any earlier
test because none saves twice into a flow-style chain. Decided: the
channel keeps its width (it is its input's; the answer says when the preset
was saved from another width); the chain's own comments go with the chain;
a bypass binding's change is live (the agent serves it), a knob's is a
restart (Sushi's `cc_mappings`). One more restart the switch's own rules
give: loading an all-stereo chain where it leaves the rig with no copy to
stereo anywhere, then loading back a mono one, reads as `stereo_missing`.
Tested (24 tests): a guitar's sound loaded live onto the vocal's input with
distinct names and the copies, the same preset onto its own channel setting
only what differs, unsaved, the snapshot and Revert back, every refusal
leaving the file's bytes as they were, a name clash, a mapping orphaned and
dropped, a mapping followed through a rename into a restart, the amp's note,
another width. **Not tried on the rig**: no load has been heard.
*(2026-11-17)*

**Channel presets, step 4: a channel from a preset, on Add channel and New
rig (#127), the agent's half.** #125's `from` takes `{"preset": <name>}`
beside `{"rig", "channel"}`, in `POST /rigs/new` and `POST
/rigs/<rig>/channels/add` alike (`rigedit.channel_request`,
`Agent._preset_copy`): the preset's chain is copied as a load copies it,
each plugin named for the new channel, with its level; a request with no
`width` takes the preset's preferred one. So **two channels from one preset
on two inputs compile**, with distinct processors (tested: `left_compressor`
and `right_compressor` in one new rig, compiled by `compile_named_rig`).
The answer's `from` carries `amp` (`presets.amp_note`): **a second guitar,
on an input the amp is not in front of, is told it has no amp** ("second
has no amp: guitar was saved with the amp (Neve 2) in front of it, and
second plays from vocal-in, and the rig's one amp is patched in front of
guitar-in only. An amp per channel is not built"); on `guitar-in` of a rig
with an amp nothing is said, and a new rig (which has no amp) says it of
every preset heard through one. The new rig's header names the preset each
channel came from. Refusals as before, before anything is written: the
width a preset prefers is the compiler's to refuse on its input
(`rig_problem`, stereo on one port without `mono_to_stereo`, with the
patchbay's words, tested), and `no_preset`, `preset_problem`, `name`.
Decided: what is in front of a channel is read from the rig file's `amp`
for an add (the file is what the next start plays), from the run for a
load. **Not tried on the rig.** *(2026-11-17)*

**Channel presets, steps 2 to 4, the page's half (#127).** Each strip's
input line on the rack has **Preset…** beside Change input, which opens a
panel in the strip (`presetPanel`, a group "Presets for <channel>"):
**Save <channel> as** a name (checked by the naming rule before sending; a
name a preset has already says Save will offer to replace it, and the
agent's `taken` refusal offers **Replace <name>**, which updates the file in
place), and **Load onto <channel>**, a picker of config/channels/ (a preset
that cannot be loaded is listed off, with why) and **Load <preset> onto
<channel>**. The answer is shown in the panel: a load says live or the
restart's reasons, and notes the amp ("vocal has no amp: …"), another width,
a MIDI mapping that followed its plugin, one dropped, and that the file as it
was is kept for Revert…. A refusal a second tap answers offers it, keeping
the first yes: **Load anyway, dropping the unsaved changes**, and **Load,
dropping N MIDI mapping(s)**, each mapping listed with what it was and why.
Decided: **Save channel as… works locked** (it changes nothing of the rig,
as Save does); **Load is behind the lock** (`lockRefusal(…, "load_preset")`:
it changes the rig's structure, as an add or a remove does). "Start from" on
Add channel and the New rig screen lists the presets first, as a group of
their own (`sourceChoices(…, presets)`, `sourceValue`/`sourceFrom`), and
choosing one sets the channel's width to the preset's preferred one
(`presetWidth`), which the form's own hint refuses on an input that cannot
give it, before anything is sent; the agent's answer on a new channel says
when it has no amp. The page reads `GET /presets` when a panel, Add channel
or the New rig screen opens, and after a save. `ui_fake.UiSave.switched`
makes the fake rig take the file's chains after a switch into its own file,
so a load is seen on the page. Tested (`tests/test_ui_presets.py`, 8 tests,
run 5 times in a loop: 5 of 5 passed): the decisions, pure; a save, its
refusal and replace; a load onto the other channel, locked then unlocked,
its plugins drawn and its copies not; unsaved work dropped on the second
tap; a channel added from a preset on a chosen input; a new rig of two
channels from one preset. test_ui.py, test_ui_tabs, test_ui_rigbin,
test_ui_library, test_ui_mix and test_ui_knobs pass with it (389). **Not
tried on the rig, a phone or the touch screen.** The guides' screenshots are
not retaken. *(2026-11-17)*

**Channel presets, step 5: the provenance line (#127).** A copy from a
preset says so in the rig file, as a comment directly above the channel's
`chain:` key: `# From channel preset crunch (config/channels/crunch.yaml),
2026-11-17: its chain and level were copied, so editing the preset later
changes nothing here.` Written by a load, an Add channel and a New rig from a
preset (`write_rig(..., provenance=...)`, `rigfile.with_provenance`),
folded within the 100 columns the files are written to (continuation lines
`#   `), so a long name never widens the layout an update measures; a later
load onto the same channel replaces it rather than stacking a second.
Comments only: it is checked that the file reads back as the same document
and that `yamlmerge.merged` still gives it back unchanged, and a channel that
cannot carry it (a flow-style channel) is left without it and said
(`provenance_note`), never written wrongly. Decided: a comment, not a key,
so the rig file's schema, the compiler and a sound reference's `made_from`
(a hash of the parsed channels) are untouched. Tested on every channel of
every frozen rig (placed, replaced, still mergeable) and through the agent's
three routes. **Not tried on the rig.** *(2026-11-17)*

**Channel presets, step 6: the documentation (#127).** A guide of its own,
[Channel presets](docs/guide/channel-presets.md) (save a channel, load one
onto a channel, start a channel or a rig from one, and what may surprise:
the names per channel, a copy and not a link, the amp, the width, pedals
following their plugin, Undo stopping at a load and Revert going back, and
nothing committed), linked from the guides' index, the README's table and
Building a rig (whose note on two channels copied from one chain now says a
preset can). The agent's routes and rules under [the agent's Channel
presets](docs/reference/agent.md#channel-presets) and its route list; the
file's format and the provenance comment under [the rig
file's](docs/reference/rig-file.md#channel-presets); the panel and "Start
from" in [the web UI](docs/reference/web-ui.md), with what has not run on
the rig; `config/channels/` in the repository's layout. **Not done:** the
guides' screenshots (`docs/guide/img/`, `guide_shots.py`) are not retaken
and show no Preset… button; `docs/ui/rack.png` likewise. *(2026-11-17)*

**Channel presets (#127): the counts on the branch's head.** The fast suite
on 5bb5dec: 4855 passed, 33 skipped (4751 passed on master, dc9c050, before
this). `tests/test_ui_presets.py` in a loop of 5 after a container restart:
5 of 5 passed (8 tests a run); test_ui.py, test_ui_tabs, test_ui_rigbin,
test_ui_library, test_ui_mix and test_ui_knobs, which share the fake and the
"Start from" picker this changed, passed once each (389), not looped. **Not
run:** the slow tests and the container job; anything on the rig machine;
WebKit, a phone or the touch screen; the guides' screenshots.
*(2026-11-17)*

**Channel presets: the review of PR #162 (#127).** Eight findings, each with
a test (`tests/test_agent_presets.py`, `tests/test_presets.py` unless said),
and the two of (1) and (5) shown failing against the code before the fix.
(1) **A load or a revert with `discard` left the discarded work playing**
where the switch changed nothing: `rigfile.diff` sets what the two configs
differ in and leaves a value neither states as the rig has it, so a knob
turned on the vocal stayed turned after loading onto the guitar, under a
baseline that said nothing was unsaved. Fixed in the shared path:
`_switch_held` and `_switch_live` take the entries being discarded, and
`agent.discard_plan` adds a step for each parameter and bypass they set,
to the next config's value or, where it states none, the value before the
first of them (a value Sushi did not report is a restart, code
`discarded`); a discarded add, remove or move leaves chains the running
config lacks, which the switch already refuses as `drifted`, so it
restarts from the file. The answer's `discard` says which, with the values
put back. Tested on a channel the load and the revert leave alone, and the
structural case. (2) **Save channel as… and load refuse another site's
page** (`_same_origin_only`, #160's guard): 403 for `Sec-Fetch-Site:
cross-site` and a foreign `Origin`, allowed with no header and from the
agent's own page. (3) **Names one-to-one**: `processor_name` now always puts
the channel's name in front (`eq` and `guitar_eq` become `guitar_eq` and
`guitar_guitar_eq`, where both had been `guitar_eq` and the load back of
such a channel was a duplicate), and `check_preset` compiles on the channel
a preset was saved from, so `GET /presets` says `ok` only of one that loads
back there; the round trip is tested. (4) **A MIDI mapping follows its
plugin by URI** (the one plugin of that URI, or among several the same base
name, then the same place), so two plugins trading names keep their pedals;
and an orphan's reason compares like with like and names what the new chain
holds there (it had compared `overdrive` with `board_overdrive` on an
unprefixed rig and said there was none). (5) **A comment directly above a
channel's `chain:` survives a load** (`rigfile.comments_above_chain`,
`put_above_chain`; refused rather than lost if it cannot be put back), as
two loads in a row show. (6) A load whose switch fails is in `/health` as
`["load", ...]`, not `["revert", ...]` (and a revert's failed restart is now
remembered too); its answer's `midi_note` says the pedals follow the rig as
it runs: the agent's bindings are planned from the compiled config the state
file names, never from the file, which the test shows by a bypass binding
still naming the processor Sushi has after the file renamed it. (7) **The
#133 guard covers config/channels/** (`rig_fixtures.COMMITTED_PRESETS`,
marker `committed_presets`, in pyproject.toml and conftest.py); the test
over the owner's presets is marked, and a test shows an unmarked read
caught. (8) **The revert point a load keeps is kept only once the write has
happened**; a refused write leaves none. The page shows the `discard` and
`midi_note` notes; `ui_fake`'s switch stand-in takes the new argument. Not
fixed here: the flow-style save bug, which is #163. **Not tried on the
rig.** *(2026-11-17)*

**Channel presets: the re-review of PR #162 (#127).** `discard_plan` (a load
or revert with `discard`) set a processor the plan replaces (removed, then
added fresh under the same name, because the next rig leaves a value the
running one set unstated) to the value the old instance had before the
discarded turn, so the switch reported ok while playing what a restart from
the file would not give, and with another plugin under that name sent it a
parameter not its own. (a) A processor the plan adds, or its copy to stereo,
is now left to the plan. (b) The restored values went after the plan's
closing bypass-offs, so a pedal the plan brings in was heard a moment with
the discarded value; they now go in front of them, as diff's step 7 has it.
Two tests, on `discard_plan` directly, each shown failing with its half of
the fix taken out. The counts of the review's fixes before this: the fast
suite 4873 passed, 33 skipped on 1114d07; `test_ui_presets.py`, `test_ui.py`
and `test_ui_tabs.py` (264 tests) 5 of 5 in a loop. **Not tried on the
rig.** *(2026-11-17)*

**A second save of a flow-style rig is no longer refused (#163).** `POST
/rig/save` of guitar_vocal, whose chain entries are `- {name: ..., uri:
"..."}` with no parameters, wrote the capture's parameters inside those flow
entries, and ruamel.yaml folded each across lines at the width the file was
read at (109 columns, its widest line, the chorus entry). Where a fold fell
between two values the file read back, but its widest line was now 121, so
the next save's `_choose` never tried 109 and refused the file, "layout cannot
be reproduced"; where it fell inside a key with a space in it (`C delay
(ms)`), the first save was itself refused as text that would not read back.
Which of the two turns on how long the values are. **Older than #127:** a key
new to a flow entry has been written in flow style since `write_rig` first
kept layouts (290f462, 2026-10-31), SAVE has folded captures into rigs of
channels since 52d2e1e (2026-11-01), and guitar_vocal has been flow style
since #30 (e05663e). #127 found it because a loaded preset met the same
fold; no test had saved twice into a flow chain, and the one that saved once
used a capture with no parameters. **Fixed in yamlmerge**, which `write_rig`
and `presets.write_preset` share: an entry that gains a nested mapping or
list is rewritten in block style, one setting a line, as the other rigs
write one; any other flow entry an update changes that would not fit its
line (`bypassed: true` on the 107-column chorus line) is too; an entry
nobody changed is left as written. Its comments stay: a trailing one on its
first line with the gap it had, the lines after it below its last line. And
an update's result is held to the layout test the next update applies, or
nothing is written. Every entry due to move is moved before the result is
read back, once: checked one at a time, an entry still folded inside a key
was blamed on the one just moved, and 3 in 60 first saves of guitar_vocal
with every entry gaining parameters were refused (review of PR #169). What
cannot move (a flow list, a mapping under a key with a trailing comment) is
written folded, as before, when the next update can make that file, and
refused, saying what was left in flow style and why, when it cannot. Found
on the way, in ruamel.yaml 0.19: it writes a block entry wrongly right after
a flow entry with its own trailing comment in a list holding other comments
(keys run together; such a file was already refused untouched), so when
the read-back fails, a moved entry in that place goes back to flow style;
and a dump is not free of effects (it re-adds the end comments and marks
comments above entries as written), so the extra dumps leave the document
as they found it (`_dump_aside`). **The other
writers, round-tripped** on the frozen guitar_vocal: channel save-as, and
save-as over itself; a load onto the vocal (`replace_chains`), then two
saves; a revert to the commit and to a save's snapshot, each then saved
twice; rig new from guitar_vocal's guitar and a channel added from its
vocal, then written twice (both write block style and were never affected:
a guard, not a regression test). `tests/test_flow_style_save.py`, 15 tests,
10 shown failing on f6303f5, 4 on the first version of this fix (115f684)
and 1 on the second (c8254d9, where putting one entry back in flow style
wrote the list's end comments back too, after the last entry had moved
them, and the save was refused as writing them twice);
the agent's fake now knows the vocal plugins' parameters, so a save grows
every entry, as on the rig.
**Not done:** a folded file an old save left behind (a revert point from
before this) is still one no save can update; its entries need writing in
block style by hand. **Not tried on the rig.** *(2026-11-17)*

**The master limiter and the master volume's top (#137, option 2).** Sonny
chose option 2 on 2026-11-17. **Built:** every compiled rig's master ends with
`master_limiter`, mda/Limiter, placed by the compiler (`rigfile.compile_rig`,
after the master's own chain, as it places the sends and the return), at the
spike's settings (`rigfile.LIMITER_SETTINGS`: Thresh 0.975, a -1 dBFS
threshold; Output 0.5, a trim of exactly 1; Attack 0.15; Release 0.5; hard
knee), all stated because its own defaults are a -16 dBFS threshold and +2 dB.
No rig file was edited: the limiter is never in one (its name is reserved),
never saved into one (`fold_state`), and a capture cannot bypass, retune or
move it (`merged_state`, `pin_monitor_path`). The agent treats it by the rule
the sends go by (`live.protected_processor`, `live.is_tail`): not removed,
moved or moved past, an add with no place goes in front of it, none after it,
a switch never adds behind it; never bypassed and never set to anything but
its settings (`rigfile.limiter_problem`, 400), on every path that sets a
parameter; setting it to its own value is allowed, which is how a switch puts
right one changed beside the agent. `/live/plugins` gives it the role
`limiter`; the page's Master tab shows one read-only line for it, and the v1
panel no tab. **The master volume stops at 0 dB** (`rigfile.MASTER_LEVEL_MAX`),
since Sushi applies the master's gain after the limiter. *Decided:* a set above
it is **refused** (400), as the agent refuses any value outside a parameter's
range, not clamped, in `_apply_parameter(s)`, so the route,
`/live/parameters`, an undo and a switch's step are all held to it; the page's
master fader stops at 0 dB (a typed value over it is held to 0, channels keep
+6); the dip never puts back more than 0 dB; a save writes no more than 0.
*Decided:* a rig file that says more **still loads**, read as written and
compiled at 0 dB, and the next save writes `level: 0.0`. A rig running from
before the limiter gets it only by a restart: a live switch from one says
`protected` and restarts, and the Master tab says so. `verify` holds a
compiled rig to ending with it (`verify.limiter_problems`); `convert` and the
probes (`_copied` does not count it) know it.

**The sound references:** none remade, no hash rule changed. `rig_hash` reads
the rig file, and the limiter is compiled, not written, so no reference went
STALE; all of them are compared exactly against renders that now go through
it, and `nulltest --all` here, with Sushi 1.3.0 over Ubuntu 24.04's mda-lv2
1.2.10, said "sounds the same" for every v1, committed and frozen reference.
Writing it into the files would have made all of them stale and left the
code's sound unchecked until each was remade.

**Measured in Sushi 1.3.0 here** (offline renders; nothing heard):
transparent below the threshold sample for sample (a -6 dBFS sweep with and
without it); +12 dBFS of sweep or sine out at about -0.9 dBFS; +20 dBFS of
noise out at +4.7 dBFS arriving through a send at +24 dB and at -0.4 dBFS from
a file that loud (lv2apply's +2.6 is not what Sushi gives sample for sample;
the overshoot is chaotic near where it fails), +26 dBFS at about +12, +40
dBFS louder than it went in. An **infinity** reaching it leaves the master NaN
until the rig restarts (verified); a NaN passes and it recovers. The deep
`verify` of a compiled frozen rig shows Sushi applied the settings.

**Tests:** `test_limiter.py` (40, fast), `test_ui_limiter.py` (3),
`test_limiter_sushi.py` (slow, Sushi: transparency, a hot input caught with it
and not without, the settings applied, NaN recovery, and each committed rig's
master as compiled catching +12 dBFS, every render finite and two-sided).
Changed for the compiled form, each to expect the limiter last on the
master: four in `test_rigfile.py`, two in `test_ui_library.py`, one each in
`test_convert.py`, `test_stereo_compile.py`, `test_probes.py` and
`test_ui.py` (its roles), and `test_verify.py`'s hand-made compiled rig;
`ui_fake`'s master, and `test_ui_tabs.one_track`'s, end with the limiter. Channel presets: their loads and saves pass
unchanged with the limiter on the master. The fast suite: 4946 passed, 5 skipped, 175 deselected. The slow tests touched (`test_limiter_sushi.py`, `test_stereo.py`, `test_send_return.py`, `test_convert.py`, `test_rigfile.py`, `test_rigfile_live.py`, `test_configs.py`) each passed here, but this machine's Sushi crashed now and then starting its gRPC server (`server_cc.cc:241`), a different render each run and on clean master the same, so no one run of them was clean; `nulltest --all` was. **Not run:** the rig, by ear
or at all (no pop, no squeal caught, no fader on the touch screen), a live
Sushi under the agent, the container job, and the guide's screenshots were not
remade.

**PR #172's review, fixed in the same entry.** (1) **The master's pan gets
round the cap**: Sushi pans after the plugins, and its pan law lifts the side
panned to (a +12 dBFS sine came out at +2.0 dBFS left at pan 0.0, -1.0 at the
centre; the reviewer's render, reproduced in `test_limiter_sushi.py`). Every
pan but the centre lifts one side above unity, so *decided:* the master's pan
is held at the centre (`rigfile.MASTER_PAN`), refused otherwise (400) on the
route, `/live/parameters`, undo and a switch's step, put back in a compiled
config from a capture; a rig file has no key for it and the page no control.
(2) **The compiler's names are refused on a live add** (`master`,
`master_return`, `master_limiter`): on a rig from before the limiter, one
added as `master_limiter` could be neither removed, bypassed nor saved.
(3) rigfile.py's comments give Sushi's figures, not lv2apply's. (4) The guide
says at extreme levels the limiter may not turn a sound down at all.
(5) **A step up on a master over 0 dB sends nothing** (a rig from before the
cap at +6: one notch up used to send 0 dB); a step down goes to 0 dB, the
fader says "over the top" and why; a channel over its +6 sends nothing on a
step up too. A browser test, shown failing with the fix taken out. (6) **A
dip that brings an old rig's master down to 0 dB says so**: `dip.capped` and
`master_capped` in the edit's answer, stderr, and `agent.master_capped` in
`/health` until a lifecycle command works; the behaviour is kept. Also a
`write_rig` round trip: a file at `level: 4.5` saves as `level: 0.0` and
nothing else. The fast suite, after merging #168: 5046 passed, 5 skipped, 1 failed, `test_live_close.py`'s count of a real elkpy connection's descriptors (16 against 12, the batch before -4), which passed alone 7 times in 8 and touches nothing here. The slow limiter tests, three runs
in a private network namespace (another session's Sushi held port 51051):
every test passed at least twice, the rest Sushi's gRPC start-up crash.
**Not run:** the rig. *(2026-11-17)*

**Help: the user guide, served by the agent (#167).** The page had no way to
the guides in `docs/guide/`. The agent now serves them itself at `/help/`
(`guide.py`): each page rendered to HTML on request, its pictures at
`/help/img/`, nothing fetched from the network, so they open at a venue and
from a phone. Read from `docs/guide/` of the checkout the package runs from,
which is how the rig runs it (an editable install in the checkout's
`tool/.venv`, started by the systemd unit from the checkout). **Installed
any other way there is no guide**: the Help links stay, and each opens a 404
page saying where it looked (`<venv>/lib/docs/guide`) and that the guide
comes with `pip install -e`; a test installs a copy into a venv's
site-packages and runs it to show that. **No new dependency**: the
Markdown is rendered by a small renderer covering what the guide uses
(headings with GitHub's anchors, nested lists, fenced code, tables, links
with CommonMark's balanced parentheses, images and inline `<img>`); any
other HTML is shown as text, a NUL as U+FFFD (one had hung the restore of
held HTML), and only a picture of the guide's own `img/` is shown: one on
the web is a link, never fetched, and counted missing like a bad `src`. Links between
pages are rewritten to `/help/<page>` and carry `?from=` the screen the guide
was opened from, so **Back to the rig**, sticky at the top of every page,
returns there; a link into `docs/reference/` is shown as its path, since only
the guide is served. Only a page name (`[a-z0-9-]+`, a `.md` there) or a
picture's file name in `img/` is served, resolved and checked to be inside
the folder; nineteen ways of writing a way out, symlinks out included, are
refused in the tests, sent raw over a socket as well as through a client.
`README.md`, `recording.md` and other cases of a name redirect to the page.
**Help** is in the rack's header and, narrower than the two tabs, at the end
of the stage's nav (to *Playing live*); quiet links go from the record bar
and takes to `recording.md`, a channel's presets to `channel-presets.md`,
Save to `saving.md`, the rigs, the amp card and the New rig screen to
theirs (`HELP` in `rig.js`). None moves the stage: the review of PR #168
measured the lock note's link squeezing its text (82 to 114 px tall at 390)
and the record head's growing it 18 px, so the note has none and the head's
keeps its 44 px with negative margins; browser tests measure both at 320 and
390. Tests: the renderer, the routes and
path safety (`test_guide.py`, which also crawls the served guide from its
front page and follows every link, picture and anchor), and the links on
both screens and back, at a phone's width on the stage (`test_ui_help.py`).
**Not tried on the rig, or on a real phone**: the phone is Chromium at 390
by 844. *(2026-11-17)*

**The octave pedal, on Rubber Band 4.0's Live shifter (#164).** Decided
2026-11-17 from #153's research. (1) **The build**:
`scripts/build-rubberband4.sh DIR` clones breakfastquay/rubberband at the tag
`v4.0.0`, refuses it unless it is commit `1d95888bec3a…`, builds the LV2
bundle alone with #153's options (FFTW, libsamplerate; Rubber Band linked in
statically) and leaves `DIR/rubberband.lv2`, with a `BUILT-FROM` note. The
same script builds it in a stage of `ci/Dockerfile` (the compiler stays out of
the image) and on the rig, straight into `plugins/`
(`scripts/build-rubberband4.sh ~/Sushi/plugins`, the exact commands in
`docs/reference/plugins.md`). (2) **The URI clash**: Ubuntu's rubberband-lv2
3.3.0 has a bundle of the same name declaring the same four URIs. Sushi reads
`plugins/` alone, which holds one `rubberband.lv2`; `plugin-manifest.txt` now
lists `#livemono` (56 URIs), so `plugins check` fails on 3.3.0's, and
`test_octave.py` checks every Rubber Band URI resolves to the pinned build.
The system's 3.3.0 stays in `/usr/lib/lv2` (lilv's default path, and the
tests that probe installed plugins). *Settled*: with both trees on one
`LV2_PATH`, in either order, lilv 0.24.22 takes 4.0.0's bundle for every URI
(its `lv2:minorVersion` 6 against 4) and ignores 3.3.0's; CI's `assemble`
lists 4.0.0's directory first anyway. 4.0.0 also makes `#r3mono` load (rendered
under Sushi). (3) **Found: the plugin's own Wet-Dry Mix is no blend.** It
delays the dry to line up with the octave (its source reads the dry from a
delay line of the shifter's start delay): at Mix 1, the dry alone, the guitar
came out 2,144 samples (44.7 ms) late under Sushi. So (4) **the rig**,
`config/rigs/electric-octave.yaml`, is electric-octave-up's board without the
gx_detune_ pair, and a second channel `octave` on the same `guitar-in`: the
same compressor and EQ, the Live shifter fully wet at +1 octave (Octaves 0.75
normalised), the same chorus and hall, at -4.4 dB (the retired WET 44 against
DRY 73), so the board is on time and the octave behind it as before. The first
committed rig with two channels on one input: each gets an engine input and
the patchbay links the port to both. Its references,
`config/sound/electric-octave.board.yaml` and `.octave.yaml`, are
`made_from` it (hash rule 2), calibrated in this session's container, and
matched exactly by `nulltest --all` in a local build of `ci/Dockerfile`
(below); the octave's
`delay_samples` is the sweep's cross-correlation against a shifted signal, a
number, not a lag. (5) **The profile**, `tool/examples/profiles/rubberband-live.yaml`,
from probe output committed as `tests/fixtures/probe_rubberband-live.json`
(0 errors, 0 warnings): Octave the one primary; Semitones, Cents, Formant and
Mix advanced, Mix saying its dry is late. No `face`: the bundle has no GUI. (6)
**Measured under Sushi 1.3.0** (`tool/tests/test_octave.py`, slow, which the
container job runs; its table prints at the end of the run): up and down
within 0.01 cent on E2 to A4, finite, the note itself 77 to 113 dB under the
octave up; the octave 3,202 samples (66.7 ms) after the note. Fast suite
counts pinned to the manifest's 55 now say 56. (7) **`ci/Dockerfile` was built
here**, through a copy that only pointed apt at https and trusted this
sandbox's proxy, and left out Playwright's browser download: the Rubber Band
stage built from the pin, `assemble` took 4.0.0's bundle and ignored
3.3.0's, `check`, the `BUILT-FROM` grep and the `ldd` check passed, and in
the image the whole suite less the browser tests, `nulltest --all` (40 of
40) and `verify --all` passed, but for three renders that Sushi aborted (next).
Sushi sometimes aborts at start with `Check failed:
grpc_server_request_registered_call`: seen here under load in renders of rigs
without the octave, inside the image too, and passing when run again; and
two Sushis at once on this machine, other sessions' among them, did it to 53
renders in a row until offline renders were given `--no-grpc` in a local
wrapper (not committed). The octave's check on the rig is therefore run with
the rig down. **Not done:** installed on the rig, heard, or
played; the octave's level against the board is from the files, not the ear;
the amp in front of two channels was read in the code, not run. *(2026-11-17)*

**The octave: the review of PR #171 (#164).** (1) **The amp's probe plan
refused electric-octave** ("tracks 'board', 'octave' all take 'guitar-in', so
which one the amp sits in front of is not decided"), though
`amp.amp_patchbay` already feeds `NAM:Output` into both channels' inputs.
`probes.plan_probes` now probes the amp once and each channel on the
guitar's role through it, as the patchbay wires them; a channel there that
can never be heard is still refused by name. `test_probes`'s two-guitar test
asks for both "via amp" probes, and its helper over every committed rig
(`_plan_with_the_amp`) now plans with the amp for any rig with a guitar and
requires each such channel probed through the amp or said not to be; both
fail on the old plan (shown). (2) **`build-rubberband4.sh` stages the new
bundle one level down**, in `DIR/.rubberband4-staging/`, whose own
`manifest.ttl` declares nothing, so lilv never loads a staged or leftover
copy as a second Rubber Band (checked: lilv sees no plugin with only that
folder present); it is removed at the start of a run and on any exit (an
error, Ctrl-C, a kill: TERM and INT now run the cleanup), and the swap is two
renames. Shown: a leftover folder removed, a rerun leaving only
`rubberband.lv2`, a TERM mid-build leaving nothing behind. (3) **A
`plugins/` still on 3.3.0**, as on the rig until the build, now fails
`test_plugins_holds_rubber_band_4_and_only_it` saying which URI is missing
and the command to run, not with a KeyError; a render that cannot load the
plugin says the same. *Decided:* that test and
`test_rig_fixtures.test_every_parameter_a_committed_rig_names_is_one_its_plugin_has`
are marked `slow`, as `test_stereo`'s port-table test already was: they ask
what this machine's `plugins/` holds. Run on a `plugins/` assembled from
3.3.0, the fast suite was red on the second of them alone (Sushi's "Failed
to load tracks" for electric-octave), which now also names the plugin
`plugins/` lacks. They skip only with no `plugins/` or no Sushi at all, as
before; the container job runs both, and the rig's install steps run the
octave's file. (4) **The rig's steps** in `docs/reference/plugins.md` now
stop the rig first, build, check, run the octave's tests and start the rig
with `sushi-rig up --rig electric-octave` (`restart` brings back only what
was running). Nits: `library.py`'s count, and the probe fixture's bundle
path made `plugins/rubberband.lv2`. *(2026-11-17)*

**The octave: the re-review of `build-rubberband4.sh` (#164, PR #171).** The
swap could delete the bundle `plugins/` had: once the old one was renamed into
the staging folder, a failed second rename, or a Ctrl-C or TERM between the
two, sent the exit's cleanup to remove the staging folder with the old bundle
in it, leaving no Rubber Band at all. The cleanup (`restore_and_clean`, also
run at the start for a leftover) now moves the old bundle back first when the
new one is not in place, and keeps the staging folder if that fails, saying
where the bundle is. Shown with a stand-in `mv` on `PATH`: a TERM between the
renames and a failed second rename each leave the old bundle in place; a
leftover from a kill between them is put back by the next run; a failed move
back keeps it staged and says so; a clean run still lands the pinned build.
The comment saying the staging folder has no `manifest.ttl` was wrong (it has
one that declares nothing); it is invisible because lilv reads each top-level
entry's `manifest.ttl` and does not recurse. *(2026-11-18)*

**One guard in front of every route: another site's writes, and DNS
rebinding (#161, review of PR #174).** Every POST route acted on a request
from any web page open in a browser on the rig machine or a phone on the
LAN (`fetch(url, {method: "POST", mode: "no-cors"})` needs no preflight);
#160 and #162 had guarded four routes by hand, and their `_same_origin_only`
calls are gone. One aiohttp middleware, `Agent._same_site_only`, before the
router's 404 and 405, answers `403 cross_site`: (1) for a POST, PUT, PATCH
or DELETE with `Sec-Fetch-Site: cross-site`, an `Origin` that is not the
agent's own scheme, host and port, or `Origin: null` (`cross_site_refusal`);
(2) for any request, GETs and page loads included, whose `Host` is not an
IP, `localhost`, the hostname, its first label, that label with `.local`,
the bound `--host`, or a name given with the new `sushi-rig agent
--allow-host NAME` (`rebinding_refusal`). **Decided: the Host check belongs
here**, since without it the guard is passed by rebinding (the attacker's
name is both `Host` and `Origin`); any IP is allowed rather than a list of
the machine's addresses, because a page loaded by IP has no name to rebind.
**Found in the review: the check must not wait for a browser's headers.**
The first version read `Host` only of writes, and the review asked for it
on any request with `Origin` or a `Sec-Fetch-*` header; captured from
Chromium 153, a plain-http name other than localhost (a rebound one, a
phone's `.local`) gets no `Sec-Fetch-*` at all, and a GET or page load no
`Origin`, so a rebound page's reads carried only `Host`, and the gated
check let them through (`test_ui_cross_site.py` fails with it). So curl
and the CLI are held to the names too, and pass by the ones they use (the
CLI asks at the address the agent wrote); curl by another name needs
`--allow-host`. Also from the review: an `--allow-host` name is trusted as
an `Origin` whatever `Host` says, on any scheme and port, so a reverse proxy
that rewrites `Host` to 127.0.0.1 works (what does and does not, behind a
proxy, is in docs/reference/agent.md); a value with a scheme, port or path
(or an IP, always allowed, which would be trusted on every port) is refused
at the command line and in `Agent` rather than kept and never matched. A GET from another site is still allowed (a link to the page is
one; its answer has no CORS header), and a test lists the GET routes, the
help link's `/help/` included, so a new one is reviewed. Tests:
`test_agent_cross_site.py` (169: each refusal and allowance, reads by each
kind of browser request, proxies, `--allow-host`, a walk of every route of
every method) and `test_ui_cross_site.py` (5, Chromium with
`--host-resolver-rules`: the page by IP, localhost and `rig-box.local` loads,
reads and writes; a rebound name's page load, reads and writes are 403;
another site's no-cors fetch and form reach the agent and are 403), each
half shown failing with its fix taken out. With master merged at 9bb1053:
the fast suite 5288 passed, 21 skipped; every `test_ui_*.py` file with
`test_agent_cross_site.py` (589 tests) 2 of 3 in a loop, the first failing
once in `test_ui_tabs.py`'s amp-card drag, a test of timed waits that
passed 5 of 5 alone and in the next two loops. Not covered: a device on the LAN that sends no `Origin`, or a
browser too old to send one on a POST, which needs authentication (#29).
**Not tried on the rig, from a real phone, behind a real proxy, with a
pedal or MIDI hardware;** the names were resolver rules, not DNS or mDNS.
*(2026-11-17)*

**Four pedals: tremolo, flanger, shimmer reverb, tape echo (#165).** From
#155's shortlist, all guitarix-lv2 43.0, which CI already installs:
GxTremolo, GxFlanger, Gxshimmizita, GxEchoCat. Their four lines in
`plugin-manifest.txt` (now 59 URIs) and `plugin-ports.txt` (1 1, 1 1, 2 2,
1 1, as lilv reads them); a profile each (`tool/examples/profiles/gx*.yaml`,
validated against `probe` over `plugins/` and over `/usr/lib/lv2`, whose
output is frozen as `tests/fixtures/probe_gx*.json`); a channel preset each
(`config/channels/tremolo`, `flanger`, `tape-echo`, `shimmer`); a guide,
`docs/guide/effects.md`. No visual read: this machine has no Carla and no
jackd, so no profile has a `face`. **Measured** (the bench host of #155, and
Sushi 1.3.0's offline frontend as the compiler builds a one-plugin mono
channel, on #155's synthetic guitar): GxTremolo's Depth swings 5 dB at 0.5,
11 at 0.7, 24 at 1 (Dry/Wet 100, 5 Hz); its Dry/Wet 50 default makes every
dip shallower. GxFlanger's WIDTH 0 stops the sweep; its MIX (-1 to 1) moves
the sweep only a little and its role is not documented. Gxshimmizita's
DRYWET is a straight linear crossfade to a wet about 17 dB over the guitar
(13 dB on a noise burst); its PSDRYWET is how much of the tail goes through
the shifter (at SHIFT 2 and PSDRYWET 1 a 440 Hz tail is 5 semitones up at
1.5 s, at 0 not at all); MODE changes the output even at DEPTH 0, CONTROL
and ENVELOPE only above it; F1, F2, T60DS and T60M have zita-rev1's ranges
and defaults. GxEchoCat's Swell is the echoes' level and leaves the dry as
it is; heads 1 to 3 are an eighth, a quarter and a dotted quarter at BPM
(250, 500, 750 ms at 120); no head on, no echo; its Output is about 27 dB a
unit, so 1.5 is +13 dB on 1 and 4 is +78. **Decided:** the shimmer's
**Mix** drives DRYWET 0 to 0.3 (linear): past 0.3 the wet only gets louder;
rendered through Sushi, Mix 0, 25, 50, 75, 100 % gave +0.0, +1.3, +3.4,
+5.5, +7.3 dB on the left (+0.0 to +8.0 right). The echo's **Mix** drives
Swell 0 to 1; its Output is hidden, and an advanced **Level** drives it from
0.725 to 1.39: -12.3 to +5.9 dB of the guitar bypassed, level with it at
1.17 (67 %). A first try lowered Output along Mix's travel to hold the level
(within 0.5 dB through Sushi), and was dropped: the plugin's own settings
(Swell 0, Output 1.0) are off that curve, and rig.js's anchored turn
(`mixPath`) keeps them off it while the knob keeps its start (in Chromium:
up to 100 % and back to 0 % left Output at 1.0, not 1.17), so an echo added
from the library would stay about 5 dB under the guitar; a one-parameter
Level puts the default on its travel (41 %). Hidden:
the tremolo's Reset (a trigger), the shimmer's DRYWET, the echo's Swell and
Output. **Presets, not a rig:** a rig in `config/rigs/` with the shimmer in
it fails `test_stereo.py`'s `test_each_plugin_compiled_alone_is_balanced`
(L -14.23, R -11.23 dBFS, tried here with a scratch rig and the shimmer
bypassed, then deleted), and with it on, `nulltest` too (3.35 dB apart on
the sweep at the preset's settings); the bench host gives 1.4 to 3.5 dB on
the sweep at every setting tried, and about 1 dB on the guitar. It is a
stereo reverb, not a lost channel; whether such a plugin should be held to
`BALANCE_DB` is left open, and the guide says a committed rig with it fails
CI. So no sound reference was made: the #158 references are for rigs.
**Tests:** `tests/test_pedals.py` (the inventory, each profile clean and
canonical against its frozen probe, the panels' primaries, the Mixes and
Level; slow: each pedal alone in Sushi is finite, two-sided, well above
silence, the mono ones balanced, and at least -20 dB away from the same
channel bypassed; checked by hand that the flanger with WET 0 fails it, at
-174 dB), `tests/test_ui_pedals.py` (Chromium: each card's groups, More,
summary, the echo's heads as whole-number knobs, the controls' targets as
profile.py's, the echo's own defaults on its Mix and Level),
`test_agent_edits.py`'s library route (the manifest's count, and the four
profiles by URI). `sushi-rig verify` of a rig made from the four presets'
chains: ok (every parameter name real, every value applied). **Found on the
way, fixed:** two renders at once on one machine (another worktree's slow
tests) made Sushi's gRPC server fail to bind 51051; Sushi then exits 0 with
a WAV header and no audio, and prints its bind error with raw bytes, which
`render_offline`'s strict decode turned into a UnicodeDecodeError. Now the
streams decode with replacement and an empty render is a `RenderError` that
names the port (two tests in `test_render.py`; the first fails without its
fix). The library's tests held the manifest at 55 (`test_library.py`
twice, `test_ui_library.py` twice, `test_agent_edits.py`); they now count
it. **Counts, here:** the fast suite with Chromium (Playwright's browser at
`/opt/pw-browsers`), 4927 passed, 5 skipped (`test_probe.py`'s five that
want the rig machine's `~/Sushi/plugins`); before the count fixes, 3 of
them failed at 55. Slow, against Sushi 1.3.0 and a `plugins/` assembled
from this machine's packages: `test_pedals.py` 4 passed; `test_stereo.py`
101 passed in a clean run, while other worktrees' Sushis held port 51051
one or two renders a run failed, now as a `RenderError` naming the port or
as Sushi aborting in gRPC (exit -6), never on a pedal. **Not run:** the
rest of the slow suite; the container job; anything on the rig; nothing
heard; a phone or the touch screen. *(2026-11-17)*

**Four pedals: the review of PR #173 (#165).** (1) **The echo could get past
its Level.** Input, under More, raised the dry and the echoes together
(+11.6 dB at 1; +17.5 with Level at its top), and with Repeats, Mix and all
three heads up the page reached +8.9 dBFS peaks from a -20 dBFS sweep. Now
Input is hidden (the presets keep the plugin's 0.25), Repeats is a control
(Sustain 0 to 0.3), Mix is Swell 0 to 0.7 and Level is Output 0.725 to 1.17
(-12 dB to level with the guitar). Measured through Sushi on a 3 s, -20
dBFS sweep, every tempo step and head combination at those tops: at worst
+3.1 dB RMS and +10.9 dB peak over the guitar bypassed (all heads, 360
BPM); the guide promises 4 and 12. Sustain's top is where three heads stop
ringing on: at 0.4 the slowest tempo held -35 dBFS for twenty seconds after
a one-second sweep, at 0.35 it fell to -47, at 0.3 to -78. (2) **A shimmer
added from the library was past its Mix**: the plugin's own Dry/Wet is 0.5
and Mix stopped at 0.3. Mix now runs to 0.5 on `cosine` (half way is
0.146, where the preset is), so the default is Mix 100 %: +10.6 dB RMS and
+19.1 dB peak on the sweep, said in the guide. (3) The library tests and
the Dockerfile no longer write a manifest count. (4) **Nothing outside the
page bounds a parameter** (a preset or rig with the echo's Output at 1.0
loads): **not done**, and said in the guide and the web UI reference. A
limit the agent enforces needs each live set to know its processor's
plugin, which only Sushi's session says (`live._session_plugins`, a save of
the whole session, kept off the per-knob path on purpose), so a cache with
its own invalidation, plus checks in the preset loader, save-as, the rig
loader and the page: past a contained change, so stopped and reported.
(5) **Offline renders pass `--no-grpc`**: nothing talks to one, and the
port clash and the gRPC aborts are gone (three slow runs of test_stereo.py
and test_pedals.py beside another worktree's renders, 105 passed each); the
empty-render error stays. (6) Slow tests hold the echo at its loudest at
two tempos, its repeats dying away at 24 BPM, Level's two ends (-12.5 and
-0.2 dB) and the shimmer at Mix 100 % against its own defaults, each with
settings from the profile's curves; widening Repeats to 0.35, Mix to 0.8,
Level to 1.2 or the shimmer's Mix to 0.6 each failed at least one (tried,
then put back). (7) The presets are read under `committed_presets`: each
plugin with controls must sit on each control's curve and inside its
travel, in Python and in rig.js (`mixPosition`), and each preset of the four
renders in Sushi. **Not run:** the rig, by ear, a phone, the container job.
*(2026-11-17)*

**The shimmer on #166's stress signal (#165, PR #173).** #166's survey
(`tool/spikes/synth_research/`, PR #175) saw
Gxshimmizita reach +20 dBFS on its 70 s stress signal (the guitar three
times, full-scale noise, a DC step, a full-scale 30 Hz sine, ten seconds of
silence). Rebuilt here from its `measures.stress()` and rendered through
Sushi at the preset, at Mix 100 % with the preset's other knobs, at the
plugin's own settings, at #166's own (Shift 2, both decays 6, Dry/Wet 0.5),
and at the page's longest and most shifted (both decays 8, Pitch mix 1,
Shift 0, +6 and -6): **it does not run away.** Peaks +9.8, +18.4, +17.7,
+20.0 and up to +23.8 dBFS. Every one was exactly 20 dB lower with the input
at a tenth, so this is the wet's gain on a full-scale input, not feedback.
In the silence the tail always fell: from about 0 dBFS to -86 in eight
seconds at #166's settings, and by 48 dB at the longest decays. So nothing
was capped. The level the guide gave was only for the plugin's own decays,
though. On the sweep the shimmer's loudest corner (Mix 100 %, both decays 8,
Pitch mix 0, found on a grid of Pitch mix, Shift, Crossover, Damping and the
decays) is +14.9 dB RMS and +25.7 dB peak over the guitar bypassed. The
guide now promises at most 16 and 27. Slow tests:
`test_the_shimmer_at_its_loudest_corner_stays_inside_the_guides_window`,
and `test_the_shimmer_does_not_run_away_at_its_longest_and_most_shifted`.
The second runs #166's signal without the guitar, at full scale and at a
tenth, with Shift at 0, +6 and -6. It asks that the peaks differ by
20 ± 0.5 dB and that the tail falls 30 dB in eight seconds of silence. An
echo that rings on (three heads, Sustain 0.6) fails both: 13.9 dB apart,
and a flat tail. *(2026-11-18)*

**Stereo reverbs may be 4 dB apart, and a committed rig of the pedals (#165,
PR #173).** The owner decided the balance question: a stereo reverb's two
sides may be up to 4 dB apart, and everything else keeps 1 dB.
`nulltest.REVERB_BALANCE_DB` is 4.0. `nulltest.STEREO_REVERBS` is an
explicit list: MaGigaverb, MVerb, mda Ambience, Gxshimmizita and a-reverb.
That is every manifest plugin whose own bundle declares `lv2:ReverbPlugin`
and has two outputs in `plugin-ports.txt`. `test_stereo.py` checks it is
still exactly that wherever `plugins/` is present, so a new reverb has to
be added by hand. `balance_db_of(config)` gives 4 dB to a render with one
of them playing, not bypassed. It is applied by `nulltest`
(`heard_findings`/`played_findings`, through the CLI) and by
`test_stereo.py`'s rig and compiled-alone checks. A silent or one-sided
render still fails. Tests in `test_sound_refs.py`: the shimmer at 3 dB
passes and at 5 dB fails; each reverb at 4 dB still fails silent or
one-sided; a chorus, an EQ and a bypassed shimmer at 3 dB fail. **The
shimmer is not inside 4 dB at every setting.** On the bench host's sweep,
Dry/Wet 0.2 with both decays at 1 gave 4.08 dB, and the guide says so; the
preset's settings gave 3.31, its defaults 2.86. **A committed rig, as well
as the presets:** `config/rigs/pedals.yaml` has the four after the amp, the
echo and the shimmer on at their presets' settings, the tremolo and the
flanger off. `config/sound/pedals.yaml` was calibrated here (band and level
0.0001 dB, sides 3.34 dB apart, `made_from` hash rule 2), so CI now pins
the echo's and the shimmer's sound, and `test_stereo.py` holds all four
compiled alone. Here: `test_stereo.py`, `test_rig_fixtures.py`,
`test_sound_refs.py`, `test_pedals.py` and `test_presets.py`, slow ones
included, 410 passed. `nulltest --all`: 39 "sounds the same", exit 0, before
and after merging #172's master limiter. The limiter holds a full-scale
input's +20 dBFS down. The shimmer's runaway test, which took its channel
through the master, then read that as non-linear and failed. It now renders
the plugin alone on a stereo track, and passes. *(2026-11-18)*

**The shimmer's Mix stops at Dry/Wet 0.15 (#165, PR #173).** Coordinator's
choice B. The page's loudest shimmer corner was +14.9 dB RMS. With Mix
running to the plugin's own Dry/Wet 0.5 it could not come under +6: at 0.5
even the shortest decays in the grid gave +10.4. Mix is now Dry/Wet 0 to
0.15, linear. The loudest corner (both decays 8, Pitch mix 0) is +5.9 dB
RMS and +16.2 dB peak over the guitar bypassed; the guide promises 6 and 17,
and the slow test holds exactly that. Widening Mix to 0.2 fails it (+7.7,
tried and put back). At the plugin's own decays Mix 100 % is +3.5 dB. On
the bench host's sweep the sides stay within 3.8 dB anywhere on Mix. The
preset and the pedals rig are re-placed at Mix 100 % (0.15, from 0.146),
and `config/sound/pedals.yaml` is recalibrated (sides 3.35 dB apart).
**Documented exception:** the plugin's own Dry/Wet 0.5 is past Mix's top,
and a shimmer added from the library has it. The page shows it at 100 %,
off the curve (tested in Chromium), and a turn down brings it to 0. The
slow test of the plugin's own settings holds it at +10 to +11.5 dB RMS and
at least 5 dB over Mix 100 %. The runaway test now runs at that 0.5, the
wettest a library add reaches. **Starting values on a library add: not
done.** `add_request` takes no parameters on this branch or on master. The
log, undo and save of an add record only where it went and the plugin's
defaults. It would take: an optional `parameters` in `add_request`; the add
made bypassed, those set, then un-bypassed, as `_undo_remove` already puts a
plugin back; a take-back if one is refused; a profile field for the values
(validated against probe); the panel flattening carrying it; and the
drawer's add sending it, normalised, with tests at each step. That is
beyond a small change, so the exception stays and the guide says why.
*(2026-11-18)*

**A reverb's 4 dB is the reverb's alone (re-review of PR #173).**
`balance_db_of` gave 4 dB to a whole render once one stereo reverb played
in it. That covered all 18 renders of the 15 committed rigs, so a chorus or
`lcrDelay` 3 dB lopsided beside a-reverb or MaGigaverb would have passed and
been calibrated. Now a render with a stereo reverb playing is rendered a
second time with its stereo reverbs bypassed (`nulltest.reverbs_bypassed`),
and that render is held to 1 dB (`without_reverbs_findings`). Its findings
say so ("with its stereo reverbs bypassed, ..."). This runs once per
channel, in every rig path of `nulltest`: compare, STALE, `--candidates`
and `--calibrate`, which then makes no reference of it.
`test_stereo.py`'s rig test does the same. A rig with no stereo reverb is
still rendered once (tested). I chose the second render over an allowance
worked out per plugin, because a reverb mixes its input across both sides,
so what the chain before it did cannot be told apart in the first render.
Tests in `test_sound_refs.py`, through the CLI with a stand-in Sushi: a
rig of a chorus and a reverb 3 dB apart both ways fails, and no reference
is made of it; the reverb alone 3 dB apart, with the rest balanced, passes;
at 5 dB it fails; the no-reverb rig is rendered once. The first fails with
`reverbs_bypassed` returning nothing (tried). Every committed rig, its
reverbs bypassed, measured within 1 dB here (`test_stereo.py`, 144 passed
with `test_pedals.py`), and `nulltest --all` gives 41 "sounds the same".
The shimmer's corner test stays at exactly its promise of +6 dB RMS
(measured +5.88). Those renders are bit-identical in CI and here: every
reference, the frozen ones calibrated in CI included, matches at 0.0001 dB.
The comment that said the limits were held "a little inside" now says that
is the echo's only. *(2026-11-18)*

**CI's slow job on 7779b5e: two failures (PR #173).** (1)
`test_convert.py`'s `test_every_v2_rig_sounds_like_its_reference[pedals]`
called `heard_findings` at the 1 dB default and failed the shimmer's
3.35 dB. The whole rule is now one function, `nulltest.rig_findings(fp,
config, render_without)`: the reverb's allowance, and the render with its
stereo reverbs bypassed at 1 dB. The CLI and both of `test_convert.py`'s
rig tests call it. Every other caller of `heard_findings`, `_balanced` and
`BALANCE_DB` now applies the same rule: `test_stereo.py`'s rig test,
`test_limiter_sushi.py`'s `render` (its own reverbs-bypassed render), and
`test_sound_refs.py`'s frozen-reference check (at the channel's allowance;
the render half is `test_convert.py`'s). `test_pedals.py`'s 1 dB is the
mono pedals' alone. Slow here: `test_convert`, `test_stereo`,
`test_sound_refs`, `test_limiter_sushi` and `test_pedals`, 189 passed. (2)
`test_ui.py`'s `test_the_stage_fits_a_phone_and_every_target_takes_a_thumb`
is a race in the test, and master has it too. Its fixture waits for the
first `.card`; each row is rebuilt when its profile arrives after that
first draw, and a box read in between can be None. Under full CPU load the
old read failed 4 of 25 here and 5 of 25 on master (9bb1053, a scratch
worktree, since removed). The test now waits until the overdrive's summary
is in its profile's labels and its bypass button is visible, then measures:
25 of 25 under the same load. *(2026-11-18)*

**The visualiser: a screensaver that moves with the guitar (#176).** After a
spell with no pointer, touch or key on the page (10 s, set on the page from 3
to 600), while a rig is running and the window is at least 900 px wide, a
MilkDrop visualisation fills the window; any input puts the page back, and
that input reaches nothing under it. **The sound is the browser's own capture
of the guitar's input** (`getUserMedia`, through PipeWire's PulseAudio
server), chosen over the agent streaming a tap to the page: both go through
that server, which buffers each client apart from the graph (though not
its own capture stream, which works in Sushi's cycle: corrected below), and
they cost about the same (`parec` and a reader
2.4% of a core; Chromium's capture 1.6% in the server and about 5% in
Chromium), but the agent's way puts a stream through its one event loop. A
JACK or `pw-record` tap was not tried: it is a node of Sushi's cycle (no
`node.async` in PipeWire 1.0.5). Settled by measuring in a container on the
rig's PipeWire 1.0.5, with a JACK stand-in for Sushi at 256 frames
(`tool/spikes/visualiser_audio/`): **Chromium does not list monitor
sources**, so it cannot hear what the rig plays; it does list the
interface's 10-channel input, and gets its first two channels as left and
right (AUX0, the guitar, on the left); its stream asked for 1024 frames and
the graph stayed at 256. So the page listens to the machine file's
`guitar-in` port, found by name among the browser's inputs, on its channel,
with an input and channel chosen on the page winning; nothing to set in
PipeWire. Chromium's context plays nowhere (`sinkId: {type: "none"}`, no
output node in `pw-top`); the capture is opened on each start and let go on
each dismissal. **Never on a software WebGL renderer** (SwiftShader drew
butterchurn with 1.6 of the four cores), under reduced motion, on a phone
(plain HTTP on the LAN is not a secure context, and a phone would hear its
own microphone), or in a hidden tab (drawing stops, the context is
suspended). At most 30 frames a second, into at most 1280 by 800. **Library:
butterchurn 2.6.7, MIT**, vendored byte for byte with its licence and a
`SOURCE.txt` of where it came from and its checksums, which a test holds;
lazy, with `visualiser.js` and the presets, so the page loads only
`screensaver.js` until it first starts. audioMotion-analyzer is AGPL-3.0;
Wave.js (MIT) is a set of canvas bars and lines. **No preset pack**: butterchurn-presets is labelled
MIT, but its presets are MilkDrop authors' work with no licence from them,
so three presets were written for the rig. `app.js` changes by one line (it
tells `screensaver.js` after each poll whether a rig runs). Tests
(`test_ui_visualiser.py`): the vendored files and their checksums, the
routes, rig.js's decisions, and in Chromium the idle timing, lazy loading,
the off switch kept, the idle time set from the page, a click, a tap, Enter
and Space each putting the page back and reaching nothing (shown failing
with the swallowing taken out, and the click and tap with the wait for the
release taken out), reduced motion, a narrow window, a rig stopping, a
software renderer refused, a hidden tab and polling carrying on under it.
They run on Chromium's fake input with its renderer renamed, since
SwiftShader is refused. The fast suite, after merging #174: 5347 passed, 21 skipped (none of them these). **Not run:** the rig, its GPU, its real
PipeWire graph with Sushi and the iD14, the permission prompt (answered by a
Chromium switch in the tests), Firefox, a phone, and anyone looking at what
it draws on a real screen. *(2026-11-18)*

**The visualiser, after the review of PR #183 (#176).** Seven findings, all
fixed. (1) **A key whose release went elsewhere left the invisible
visualiser taking every click until a reload**: Control (or Alt+Tab, Ctrl+T,
Super) put the page back, its keyup went to another window, and the
`closing` overlay waited for it for ever. What is held is now forgotten on
`blur`, on the tab being hidden and on `lostpointercapture`, and `closing`
never outlasts 1.5 s whatever is held. (2) **Put back while the
AudioContext was resuming, butterchurn drew on, unseen, at 30 fps**: a run
now checks after its `await` that no stop came, and suspends the context
again if it is the latest. (3) **The safety claim was overstated.** The
browser is kept apart from Sushi by pipewire-pulse's buffer, but
pipewire-pulse's capture stream is a node in Sushi's cycle (a follower of
the interface, BUSY about 17 to 22 µs in `pw-top`), so a late pipewire-pulse
data thread can xrun the rig; the guide, the reference, the spike README and
the code say so now, and that a `pw-record` tap would be no safer. Two
safeguards: while it listens, the page watches XRUNS (pw-top's, sent by
app.js after each sample) and on any rise stops the capture and the
visualiser, says "Stopped: the rig glitched while the visualiser was
listening" and stays off until a reload or the box is ticked again; and
`sushi-rig doctor` has `pulse-realtime`, which reads pipewire-pulse's
threads' scheduling policy from `/proc/<pid>/task/*/stat` (never a fault:
the rig does not use it), checked here against a running pipewire-pulse
(`pw-data-loop`, SCHED_FIFO 83, as `ps -L` showed). (4) **A visualiser that
could not be made leaked its AudioContext** and was tried every idle spell:
the context is closed and it is not tried again until a reload or the box
is ticked; a lost WebGL context stops it, is said, and it starts afresh on a
new canvas, a second loss leaving it off. (5) **A hidden tab now lets go of
the capture**, and hears again when shown. (6) **The timing tests are
deterministic**: the idle timer runs on Playwright's fake clock (not at 2.9 s,
by 3.5 s), and "never starts" is a condition (the timer was due and the gate
said no), not a sleep. (7) The cross-site tests list the presets file and
/machine/roles, and SOURCE.txt names `window.log10`. Each new test was shown
failing with its fix taken out (the blur and hidden cases fail only with the
ceiling taken out too, since the ceiling alone also ends it). The visualiser's tests: 48 (was 39). The fast suite, with #173 merged: 5488 passed, 22 skipped, 0 failed.
**Not run:** the rig, its GPU, its PipeWire graph with Sushi, Firefox, a
phone; whether pipewire-pulse runs realtime on the rig is for `doctor` to
say there. *(2026-11-19)*

**The visualiser's lost-context test failed in CI on Python 3.13 (#176, PR
#183).** It read `phase` off, `lost` 1 and no `error`. The page set the
error and went off together, but after a WebGL context loss it started again
on its next half-second check, since the page had been left long before,
and a start clears the error: the line's "context lost" lasted under half a
second, and `off()` could read a state from after it. The state CI saw is
reachable only if that restart then ended with no error of its own (as a
start that cannot be made does: `broken` set, `error` cleared); this was not
reproduced here, so whether CI's restart failed that way is not known. Fixed
in the page: a lost context waits another idle spell before it starts again,
as any failed start does, so what happened stays on the line meanwhile; and
the test waits for the whole condition (off, `lost` 1, no session, "context
lost" in the error and on the line), then for the next showing, whose wait
reports the state if it does not come. The test, 20 runs with all four cores
kept busy: 20 passed. The fast suite, with #185 merged: 5588 passed, 22 skipped,
0 failed. *(2026-11-19)*

**The stage for a phone: the lock holds the volumes, 0.5 dB steps, a rig
dropdown (#182).** Asked for on 2026-11-18 after using the stage on a phone.
(1) **Locked, no stage volume moves**: the master's and each channel's
(`volumeFader` with `where` "stage", `R.lockRefusal` "stage_volume") take no
drag, tap or key (the fader is disabled), no wheel (left to the page), no
typed value (read-only, and a commit is refused) and no step; each shows the
Lock button's icon and says why. Knobs, bypass and Record still work locked.
*Decided:* the rack's volumes stay usable locked, as before: the rack's lock
already leaves Stop and Switch to usable, so the two screens' locks were not
alike before this either, and the stage is where a thumb knocks one.
(2) **−0.5 and +0.5 buttons on every stage volume**, either side of the
fader, the value above (`R.volumeNudged`): a tap is exactly half a dB, never
held to whole dB as a wheel notch is (−6.3 goes to −5.8; a notch gives −6);
held 400 ms it repeats every 100 ms until let go. The ends are
`volumeStepped`'s: the master stops at 0 dB, and over it (#137) + sends
nothing and − goes to 0; a channel stops at +6. *Decided:* a press steps on
its release (a tap) or once it is a hold, not on touching down, so a scroll
that starts on a button moves nothing (pointercancel). 52 by 44 px each.
(3) **A native `<select>` of `config/rigs/` replaces the stage's list of
rigs**, the list removed, in the header under the rig's state rather than
below every card: the running rig selected (else the one chosen, else
"Choose a rig…"), shown but off while locked, while a command runs or with
no agent (`R.rigSelect`). Choosing another rig switches through the same
`lifecycle("switch")` the list's Switch to used: live or by restart, the
same notices, busy line and refusals (`R.rigSelected`); with no rig up it
chooses the rig for Start. Start, and Stop with its confirm, are under it
only unlocked, as they were. The rack's picker is unchanged.
**Tests:** `test_ui_stage.py`, 24: the decisions, and in Chromium at 320,
390 and 1280 px every way into a locked volume (nothing sent), exact half-dB
steps with both tops and a master over its top, a held button repeating in
whole steps and stopping when let go, a cancelled press moving nothing, the
dropdown off locked and switching live and by restart once unlocked, busy
while a switch runs, a down rig chosen and started and Stop still asking,
and no sideways scroll with every button, link, select and fader at least 44
px, locked and unlocked. The lock and hold tests were shown failing with the
lock and the repeat taken out. Changed for the new behaviour: two stage tests
in `test_ui.py` and one in `test_ui_rigbin.py` (the list is a dropdown), and
`test_ui_knobs.py`'s stage volumes, which now unlock first and scroll the
channel's fader clear of the sticky nav (the header is taller). Guide
pictures remade: `stage-phone.png` and `recording.png` (both show the
header); `docs/ui/stage.png`, taken by hand, is not, and its alt text says
so. The fast suite on clean master here (9bb1053): 5114 passed, 21 skipped,
210 deselected; on this branch with master merged at 1b39df9: 5311 passed, 21
skipped, 210 deselected, 1 failed, `test_live_close.py`'s count of a real
elkpy connection's descriptors (16 against 12, as on 2026-11-17), which
failed alone 2 runs in 3 on this loaded machine and touches nothing here.
**Not tried on a real phone or any touch screen**: the phone is Chromium at
320 and 390 wide with a mouse, so a thumb's hold, a scroll starting on a
step button, and the phone's own picker for the select are untested; nor on
the rig. *(2026-11-18)*

**The stage for a phone: the review of PR #184 (#182).** No way round the
lock was found; six findings and one more, all fixed. (1) **The header pushed
the channels off a small phone**: at 320 by 568 it was 348 px locked and 456
unlocked against master's 240, the first channel's volume at 659 or 767
against 551. The dropdown now stands in the rig's name's place, in the first
row beside the Lock button, styled as the title (no border and no arrow
while off); the `h1` stays for screen readers. Start, Stop with its confirm,
the guide's link, the busy line and any problem are one row under the tiles,
and only the busy line and a problem show locked. Each stage volume is one
row: a cell with its name over its value, then −0.5, the fader and +0.5.
Measured at 320 by 568: the header 234 px locked (340 unlocked, where Stop
and the link take a row each), the first channel at 545. (2) **The typed
values were 78 by 19 px**: the value field now fills its 44 px cell, the
name drawn over its top; a knob's typed value on the stage is 44 px high as
well. The 44 px test now takes every input, text fields included.
(3) **A hold could outlive its press**: it also stops on `pointerleave`
(the touch's implicit capture is let go, so sliding off is seen), the
window's own blur, the page hidden, and after `VOLUME_REPEAT_MAX`, 12 steps
(6 dB) a hold. (4) **Float32 at the master's top**: a step starts from the
level rounded to 0.1 dB and anything within `VOLUME_SAME_DB` (1e-4 dB) of
where it is sends nothing, so + at a master read back as −0.0000029 dB sends
nothing and ten taps from −6.3 land on −1.3. The fake rig can hold its
values as 32-bit floats (`UiRig.hold_as_float32`), and the stage's tests use
it; the step tests fail with the old step and tolerance put back (shown).
*Decided:* it is off by default: on for every test it failed eleven of them
on the rounding alone (exact comparisons of what was sent with what is held,
in `test_ui.py`, `test_ui_mix.py`, `test_ui_tabs.py` and `test_agent_save.py`).
That 32-bit floats are what Sushi holds is the review's word, not checked
here against Sushi. (5) **The hold test's fixed 0.3 s** is a wait until no
new gain has come for 0.5 s (5 s ceiling), then a check that none follows.
(6) **New safety tests**: a hold lost five ways (the window's blur, the page
hidden, slid off, the lock engaged with the other hand, the region drawn
again under it) each stops sending, shown failing with the new stops taken
out (the lock is caught by `set` refusing as well); the lock engaged
mid-drag stops the fader sending; a hold whose release is never heard stops
at 6 dB. The forced clicks on disabled buttons and the keys pressed at a
disabled fader are gone: a real click where a thumb lands, a check that the
fader cannot take the focus, its key handler fed the keys directly, and a
value forced into the read-only field and committed, refused with the
lock's reason. (7) **The rig's name broke mid-word** (`electric_boar` / `d`
at 390): as the select it is one line, cut short with an ellipsis, its
title the whole name. Guide pictures remade: `stage-phone.png`,
`recording.png`.
`test_ui_stage.py` is 33 tests. The fast suite, with master merged at
7a3b508 (#173): 5443 passed, 22 skipped, 249 deselected, none failed.
**Not tried on a real phone or any touch screen**, as before: Chromium at
320 and 390 with a mouse, so a thumb sliding off a held button, a scroll
started on one and the phone's own picker are untested. *(2026-11-19)*

**The stage for a phone: CI on PR #184 (#182).** The 320 by 568 test failed
in both CI jobs: the rig dropdown had no box when measured. GET /rigs answers
on its own, after the live answer the test waited for (`.card`), and the
dropdown is drawn again when it comes, so the one measured had been taken
off the page. Shown here with /rigs held 1.5 s in the browser: the select
present at `.card` had one option and was gone from the page 2.5 s later.
Every stage test now waits for the stage as it stays (`drawn`): the cards,
config/rigs/ listed in the dropdown and the running rig selected, the load
tile measured and the master's value shown; the down-rig test waits for
the list, and the unlocked header for its Stop. No sleep added and nothing
loosened. `test_ui_stage.py` ran 10 times in a row, 33 passed each time,
with four CPU-bound processes beside it (load average about 8 on 4 cores).
Master merged at e7fbed9 (#185, phone access) with no conflicts; the fast
suite: 5543 passed, 22 skipped, 249 deselected. *(2026-11-19)*

**The stage for a phone: CI again on PR #184 (#182), and the visualiser.**
The 320 by 568 test measured the locked header at 244 px in CI, 234 here.
Reproduced here by keeping Inter from Chromium (a fontconfig file rejecting
it, so the sans-serif is DejaVu Sans, as in CI): 244 exactly, all of it the
XRUNS tile's "since opened" taking two lines at 320. Master's header that
way is 250, and its first channel at 581, below the first screen; this
branch's 565. *Decided:* (b), the header's sizes held in CSS pixels, not
(a): master's layout cannot be measured from this branch's page. The detail
line and each tile line have a fixed height, and a tile's lines never wrap,
cut short with an ellipsis (the tile's title has it all); the header is
234 px in either font. The test now measures the locked header in the page's
fonts and in four others (monospace, serif, Courier New, cursive), all
equal and at most 240, which fails here without the fixed heights (244 in
monospace, as CI had). *Changed:* "the first channel within one screen" is
checked as nothing added between the header and the channels (the problems,
the record bar, then CHANNELS and the first volume, each gap at most 16 px)
rather than as a pixel count: the record bar's wrapped text, untouched by
#182, moves with the font, and master fails the count in CI's fonts. The
unlocked header still moves with the font (292 to 346 px here: the Lock's
label and the Start and Stop row wrap). The other pixel checks in the stage
tests are on fixed CSS sizes (44 px targets, the 46 px volume row, the
select, the faders' travel between fixed-width cells). **The visualiser
(#183), merged at b34bf88**: a new test at a laptop's width on its fake
clock, idle 3 s, presses a step button 2.5 s after the last input; the
visualiser is not due during the hold's twelve steps nor 2.9 s after the
press, comes when left, and the press that puts the page back on the same
button steps nothing. The stage's header and volume rows are unchanged with
the screensaver loaded (234 px locked at 320 by 568). `test_ui_stage.py`
and `test_ui_visualiser.py` three times, 82 passed each; the stage tests
with DejaVu Sans for Inter, 34 passed; the fast suite 5622 passed, 22
skipped, 249 deselected. *(2026-11-19)*

**The string machine and the synth lead, as rigs to play with (#177).** Asked
for 2026-11-18, from #166's research: "something that lets me play
polyphonic picked parts with a string like sound". Two rigs, their channels
as presets, and a guide page (`docs/guide/string-machine.md`) of what to try
on each.

(1) **The build.** `scripts/build-string-machine-chorus.sh DIR` fetches
jpcima/string-machine at commit `7050cb1516fb…` and DPF at `f24e5317cd7b…`,
each by commit, refuses unless string-machine records that DPF for its
submodule, compiles the chorus's DSP alone with g++ and #166's flags, writes
the Turtle with DPF's own generator, and leaves `DIR/string-machine-chorus.lv2`
with a `BUILT-FROM` note, staged and swapped as `build-rubberband4.sh` does
(the old bundle put back on any failed exit). Seven seconds here; it links
only the C++ runtime. `ci/Dockerfile` builds it in a stage of its own and
assembles it into `plugins/`, installing `calf-plugins` and `abgate` beside
the other packages. **Built here**: the chorus stage in a clean ubuntu:24.04
(identical Turtle to the local build), and a copy of the image down to
`plugins check`, in a local dockerd, through a copy of the Dockerfile that
trusted this sandbox's proxy and left out Sushi and the browser: after #173
merged, both build stages, `assemble`, `check` (64 URIs), the two
`BUILT-FROM` greps, the two `ldd` checks and the Calf link check passed. The
whole image was not built, and the suite was not run in it.

(2) **The inventory**: string-machine chorus (`1 2`), Calf Envelope Filter
(`4 2`: two sides and two optional side-chains; the track feeds the first
two), abGate, GxBigMuffPi and GxZita_rev1-Stereo, in the manifest and the port
table. The library tests count the manifest, as #173 does.

(3) **Found: an assembled `plugins/` had no Calf binary.** Ubuntu's
`calf.lv2/calf.so` is a relative link, `../../x86_64-linux-gnu/calf/calf.so`;
`copy_bundles` keeps links as links, so the copy led nowhere, and `plugins
check`, which reads only the Turtle, passed. Sushi then refused the rig
("Failed to load tracks"). `copy_bundles` now makes a relative link that
leads out of its bundle absolute, to what it led to (`_relink_outside`; a test
with the package's own layout, failing without it); CI's image checks the link
leads to a file; the rig's steps copy with `cp -rL`.

(4) **Profiles**, from probes frozen in `tests/fixtures/` (every judgement
`draft`, none with a `face`): string-machine chorus (Depth; Mix, the dry
under the ensemble, -3 dB at 0 % to the plugin's own -60 at 100 %, cosine;
Level, Model, the two rates and depths under More; its own Enabled hidden),
GxZita_rev1 (Mix, dry/wet -1 to 1, the plugin's 0 at 50 %; Size, both decays
1 to 8 s together; pre-delay, level, damping and EQ under More), abGate (Swell,
its attack; Threshold; Close, Hold, Range and its own switch under More: the
switch is off by default, and off it passes everything, measured, so hiding it
would make an abGate from the library a gate that never closes), and
GxBigMuffPi (Sustain, Tone, Volume). 0 errors; abGate's one warning is its
unverifiable version (lilv reads none; the pin is the package's 1.2.0).
**Calf's Envelope Filter has none**: probe counts its two atom ports (MIDI and
property events, connection-optional) and calls it not drivable, and the
validator then refuses any parameter or control. *Measured:* Sushi sets every
control the synth lead uses (an Upper of 500 against 8,000 Hz changes the
render by more than 6 dB; Mix 0 is the dry note), so probe is cautious here.
*Left to the owner:* whether probe's rule should pass atom ports a plugin
declares no `patch:writable` or state for; until then the rack shows the
filter's 13 knobs as Sushi reports them. Sushi's brickworks fuzz, #166's,
was not used: probe and the profiles know LV2 plugins only, and the agent's
undo of a remove refuses a non-LV2 plugin; GxBigMuffPi is #166's second
(junk -33.7 dB on notes, 0.6 % CPU).

(5) **`string-machine`** (`config/rigs/string-machine.yaml`): two channels on
`guitar-in`, as electric-octave's. `strings`: GxCompressor (ratio 4, -30 dB),
abGate (bypassed; its own switch on, 500 ms, -45 dB), the chorus (wet -3 dB,
no dry) and GxZita_rev1 (5 s, dry/wet -0.3, 40 ms pre-delay). `octave`: the
same with Rubber Band 4.0 an octave up, fully wet, after the compressor, at
-3 dB, #166's balance. Two halls and two ensembles where #166 had one of each
after a send and return, which a rig file cannot say. *Measured* (Sushi 1.3.0
offline, #153's synthetic guitar, each channel rendered through the master
as `rigfile.heard` gives it): the rig 2.4 dB under the guitar, peak -13 dBFS,
the sides within 0.2 dB; `strings` answers a burst 169 samples (3.5 ms) late
and rises 11.5 ms from silence (the dry guitar 5), so the pick comes
through; the octave 3,376 samples (70 ms), rising in 81. Swells on: 534 ms
from silence, 20 ms legato, as #166 found. CPU, three runs each on this
2.1 GHz Xeon: `strings` 2.4 to 3.2 % of a core, `octave` 6.0 to 6.4 %
(Rubber Band 3.7 to 3.9 of it), about 8.5 to 9.5 % for the rig, against
#166's 6 % for its one-track chain. Chords: the ensemble is linear (residual
under -100 dB, tested); the octave up is Rubber Band's (#166: junk -27 dB on
chords).

(6) **`synth-lead`** (`config/rigs/synth-lead.yaml`): GxCompressor,
GxBigMuffPi (Sustain 0.8, Tone 0.4, Volume 0.4), Calf's Envelope Filter and
GxEchoCat at the tape-echo preset's settings. **Changed from #166:** its
12 dB band-pass made the lead 29 dB quieter on a low E than a high E (G3
-18 dB against the guitar); a 24 dB low-pass, Resonance 4, the sweep still
300 Hz to 2.5 kHz, is within 6 dB across the neck, at Output Gain 0.4.
*Measured:* +1.6 dB against the guitar, peak -14.9 dBFS, 46 samples late,
rising in 8 ms; 3.1 to 4.9 % of a core (the echo about half).

(7) **Presets** `config/channels/string-ensemble`, `string-octave` (level -3)
and `synth-lead`, each a rig's channel. **References** `config/sound/
string-machine.strings`, `.octave` and `synth-lead`, calibrated here and
`made_from` the rigs (hash rule 2); `nulltest --all`: 44 of 44 sound the same.
GxZita_rev1-Stereo joins `nulltest.STEREO_REVERBS` (#173's rule: every
manifest reverb with two outputs), measured 2.0 dB apart on a note at its
own dry/wet 0; the string machine's sweeps are within 0.25 dB.

(8) **Tests**: `test_string_machine.py` (13 fast; 5 slow: plugins/ holds the
pinned build, and under Sushi the ensemble's spread, lag and balance on a
sweep, its linearity on an E major chord, abGate on and off, the hall's two
ends) and `test_synth_lead.py` (4 fast; 3 slow: Sushi sets Calf's controls,
the fuzz's Volume from silence, the whole lead's level, balance and echo);
`synth_renders.py` compiles each one-channel chain as the compiler does. No
test reads a rig or a preset by name (#133). *Found on the way:* a single
plucked note through the chorus is 3.4 dB louder on the right, every note
tried, since each render starts the slow LFO in one place; a sweep is
balanced. The fast suite: 5629 passed, 5 skipped. The slow tests of the files touched
passed; the whole slow suite passed here but for the twelve that need gRPC
on loopback, run in a private network namespace with no loopback, which
then passed outside it.

**Not done:** nothing was heard, on the rig or anywhere; the guitar is
synthetic and every setting a guess. Not installed on the rig: the rig needs
the steps in `docs/reference/plugins.md` first. The whole CI image was not
built (no Sushi AppImage context, no browser download); its plugins half
was, as above. CPU is this container's, not the XPS 9320's. The
rigs' amp (NAM) in front of the two channels was not run. *(2026-11-19)*

**The string machine: the review of PR #186 (#177).** (1) **The rig's steps
no longer delete a bundle before copying it**, nor run on past a failure.
The hand-run `rm -rf … && cp -rL …` loop is gone: **`sushi-rig plugins add`**
copies into `plugins/`, as it is, only the bundles the rig needs and it
lacks, and never touches one already there (the amp, the built bundles,
GxEchoCat from the pedals' steps). All or nothing: each is copied into a
staging folder inside `plugins/` whose manifest declares nothing, its links
checked, and then all are renamed into place; it refuses, copying nothing, a
bundle whose name is already taken by one that provides something else. The
steps in `docs/reference/plugins.md` are joined with `&&`, so the first that
fails stops the rest. (2) **A link loop no longer escapes as RuntimeError**
(Python 3.12's `Path.resolve`; 3.13's is OSError): every link is resolved
strictly, and a loop or a link to nothing is a `PluginsError` naming the
bundle and the link. **`assemble` builds beside `plugins/`** and renames the
copy in only when it is whole, so a failed copy leaves `plugins/` as it was,
`--replace` or not; it used to delete it first. (3) **A link into another
bundle being copied now means the copy** (`a.lv2/lib.so -> ../b.lv2/lib.so`
stays relative when b.lv2 is copied too; one into a bundle not copied points
at the package's file). (4) **`plugins check` fails on a link in `plugins/`
that leads nowhere** (`archive/` aside, being off the path) **and on a
required plugin whose `lv2:binary` is not a file**, which is what a `cp -r` of
Calf leaves and what lilv, reading only the Turtle, cannot see; CI's
Calf-only `test -e` is gone. The synthetic bundles of `test_plugins.py` now
have their binary and a non-empty Turtle (lilv logs "Error loading file" for
an empty one once `check` reads the plugin's data). (5) **Calf's Envelope
Filter has a profile.** Its two atom ports are both `lv2:connectionOptional`,
so `probe.is_config_drivable` no longer counts them (`optional_atom_ports`,
in probe's output); a `patch:writable` or `state:interface` still makes a
plugin not drivable. Over the manifest, it is the only plugin that changes
(mda's DX10, EPiano, JX10 and Piano have a required MIDI port and stay not
drivable). The profile hides Input and Output Gain (linear, 1/64 to 64: the
rig's 0.4 was 0.6 % of the knob, 10 % of it +24 dB) and shows Level (Output
Gain 0.05 to the plugin's own 2, cosine; the rig's 0.4 at 39 %; 2 measured
+14.8 dB against the guitar, 0.4 +1.6), Sensitivity (Activation 0.5 to 32,
the rig's 8 at 45 %) and Resonance (0.708 to 12, the rig's 4 at 50 %), with
Lower, Upper and Mode; the guide says to raise the fuzz's Volume or the
fader for more. No rig setting changed. The ensemble's Wet gain, to +20 dB,
is hidden behind a Level of -24 to 0 dB. (6) **The rack's cards are tested**
(`test_ui_synth.py`: the filter and the ensemble drawn by `unitPanel` with no
note, no missing control and no page error, Mode a selector reading "24dB/oct
Lowpass", each control on its curve at the rigs' settings), and the Sushi
test of the filter covers Mode (low-pass against band-pass on a low E, more
than 10 dB apart). (7) **The build script's pins are tested by running
it**, with a `git` that answers as the sources would: a string-machine that
is not the pin, one that records another DPF, and a DPF fetched as another
commit each exit non-zero, saying so, and leave DIR's bundle as it was.
Shown failing: the reviewer's script (`relink_t.py`) gave a sibling link
pointed at the source, a dangling link and a loop kept, and under 3.12 the
loop as RuntimeError; it now gives the copy, and the refusal for the other
two. **Not run:** the rig; `plugins add` against the rig's own `plugins/`
(rehearsed on a copy of this machine's, without five bundles: it added
those five, `check` passed, and a second run added nothing). *(2026-11-19)*

**The string machine: the re-review of PR #186 (#177).** (1) **The filter's
Level tops out near the guitar's level**, as #173's echo does: Output Gain
0.05 to 0.55, linear, the synth lead's 0.4 at 70 %. *Measured* in Sushi
through the whole lead: 0.55 is +4.3 dB on #153's guitar and -0.5 dB on eight
plucked notes from the low E to the top E (0.6 +0.2, 0.7 +1.5, the plugin's
own 2 +9.7). A slow test renders Level's top, read from the profile's own
curve, on those eight notes and fails above 0 dB, so a Level widened past
about 0.6 fails it. The plugin's own 2 is now past the top, as the shimmer's
Dry/Wet is past its Mix: a filter added from the library shows there and
turns down onto the knob (the guide says so). (2) **`plugins add` no longer
takes a bundle in `plugins/` that is a link to one elsewhere for one to
add**: it judged by the resolved path's parent, so `plugins/nam.lv2 ->
/opt/…/nam.lv2` clashed with itself and the rig's `add && …` step stopped.
It now goes by where `decide` took each bundle from. A test with a linked
bundle, shown failing on the old code. (3) **`assemble`'s swap cannot lose
the old `plugins/`**: a failure between its two renames puts the old folder
back, and a run that died there (no `plugins/`, `.plugins.previous` beside
it) is recovered by the next, which renames `.plugins.previous` back before
anything else and then goes on as for any `plugins/` that is there (refusing
without `--replace`, saying it put it back). `.plugins.previous` is deleted
only once a `plugins/` is in place. Two tests: a rename that fails, and the
state a kill between the renames leaves. *(2026-11-19)*

**The rack's header moved when a load reading came in (#177, CI on PR #186).**
`test_at_phone_width_the_desk_stacks_strips_then_chains_then_files[a wider
fallback font]` failed in the container job: the chains' bottom 7 px below the
files' top. Reproduced here by sampling the layout every 20 ms after the
strips appear: the header was 293 px tall, then 285, as the first pw-top
reading replaced "LOAD — reading" with "LOAD 26% of 21.3 ms". The tiles are
sized by their values and the header wraps, so a wider LOAD tile pushed XRUNS
to the next row and pulled Lock up beside Stage and Help. The test measures
the rack in three steps, so a header shrinking between them read as an
overlap. A layout bug any rig can meet; this branch only changed the timing
(its larger `/profiles` and library). *Fixed at the root*, as #184 fixed the
stage's header: at phone width the tiles are a row of their own, a third of
it each, every line of each one line at a fixed height and cut short with an
ellipsis (the tile's title says it all). Sampled again, the header stays at
268 px from the first frame, and nothing above the chains ever shrinks. New
test `test_at_phone_width_the_header_is_as_tall_whatever_its_tiles_read`
(both fonts) sets the tiles to the readings' shortest and longest and holds
the header's height; it fails without the fix (294 against 334 px). Every
`test_ui_*` file passed: 520, then the four with font cases again, 160.
*(2026-11-19)*

**The pedalboard, part 1: a MIDI device has a model (#191).** The board is a
Line 6 FBV Express MkII, not yet arrived. A controller in the machine file can
now have a `type` (`pedal`), and then each control a `kind` (`switch`,
`expression`), a switch's `behaviour` (`momentary`, `latching`), a pedal's
`range`, and a switch's `job` (`previous-rig`, `next-rig`); an untyped
controller (the MPD218's) reads as it did. A rig's `midi:` gains `volume:
<channel>`, a pedal on a channel's send gain from silence to the channel's
`level`, never above it, and refused on the master (#172). The compile refuses
a control the device lacks, one its kind cannot take (a switch on a volume, the
pedal on a bypass) and one with a job. *Found:* Sushi's `cc_mappings` follow
the value, a mute included, so a momentary footswitch read as "on at 64" is on
while held; a momentary switch's press now toggles, through the agent for a
bypass and for a mute alike, and its release does nothing. A and B step rigs
on every rig, from the machine file and not a rig's map: the agent's listener,
which used to start only for a config with `_midi_agent`, now runs a listener
a port, so a rig mapped on the MPD218 on a machine with the FBV is two ports.
A step goes through `POST /rig/switch`'s path, stops at either end without
wrapping, and a press during a switch or a lifecycle command is refused, not
queued. A pedal-driven volume counts as a blend's does: the page shows it as
driven, SAVE does not write it as the level. `GET /midi` gives the devices,
what each control may take and the running rig's assignments, for #192's
page. The FBV's entry in `machines/example.yaml` and the rig machine's file is
marked unverified line by line: the port name, channel, the switch CCs (20 to
23 are placeholders), "momentary" and the pedal's CC 7 are guesses from Line
6's guide read second-hand (line6.com, mcgrp.ru and scribd were not reachable
from the session); the guide says the board takes no MIDI from the host over
USB, so nothing sends to it. `docs/reference/midi.md` says how to check it with
`aseqdump -l` and `aseqdump -p` when it arrives. Not run on the rig; until the
pedal is plugged in, the agent reports its port missing on every rig.
*(2026-11-19)*

**The pedalboard, part 1, after review (PR #199).** Eight findings, each
fixed with a test that fails without it. (1) A pedal not plugged in made
every rig show a Pedals problem: each port is now `required` only for the
controller the running rig's `midi:` names (read from the rig file, so a map
of sweeps alone counts), `find_port` raises `PortAbsent` for a name not
listed, and an absent port no rig needs is `absent`, "not connected", as is a
machine with no alsa-midi or sequencer. (2) Hot-plug: `AlsaPort` stays open
on ALSA's announcements, and a client or port that starts has the ports
listed again; a pedal plugged in later or replugged mid-set is picked up with
no `up` (shown against a stand-in for alsa-midi). (3) A momentary switch is
pressed by its rise through 64, not by every value of 64 or more; `single`
(FBV Control's Single) is pressed by every message; both have a 40 ms
debounce, for bypass, mute and steps. (4) A volume pedal sweeps from 40 dB
below the channel's level, not from -120 dB, so half the travel is about
-20 dB; the agent silences the send at the heel and, if the pedal has left
the heel meanwhile, puts back Sushi's value. Without the agent the heel is
40 dB down. (5) The pedal's `range` stays informational but for the heel:
scaling the mapping to it would rely on Sushi clamping, which no MIDI in the
container could show. (6) A rig run from outside `config/rigs/`
(`config/src/electric_board.yaml`) is not stepped from, whatever its name.
(7) `/health`'s `last` says what became of a refused step or Program Change.
*(2026-11-20)*

**The pedalboard, part 1, re-review (PR #199).** A momentary switch's release
that bounced (0, 127, 0 inside 10 ms after a long hold) toggled again: a rise
within the debounce of the last release is now ignored too. The heel's
silencing was keyed by port and control, which the next rig shares, so one
still waiting on Sushi across a switch held up the next rig's: the key carries
the generation. A silence that landed after Sushi had followed a rise the
agent had not yet read left the channel silent with the pedal up: the first
message above the heel after the agent silenced a pedal now has it set
Sushi's value. A rig file that will not read behind a map of sweeps alone is
said in `/health` (`agent.midi.rig_problem`) instead of swallowed; A and B
still work. *(2026-11-20)*

**Takes and rig deletion notices that never left (#189).** Found on the rig:
the rack's TAKES list stayed for ever, and the × and Cancel on a rig
deletion's notices "did not work". *Takes:* the list, its 10 s `GET /takes`
poll and the reads on each take start and stop are gone from the page
(`takeRows`, `refreshTakes`, `Latest` with them). One line beside Save names
the takes folder, from a new `/health` field, `agent.takes: {dir,
can_open}`; `can_open` is whether the request came from a loopback peer, and
only then does the page offer **Open folder**, which calls the new `POST
/takes/open`. That route refuses any other peer (`403 not_local`), is behind
the #174 guard as every write is, takes no path (its body must be empty),
and runs `xdg-open`, else `gio open`, on `takes_dir` with no shell, in its
own session, in a thread (`open_folder`; one still running after 5 s is
reaped by a daemon thread). `no_opener`, `no_folder` and `open_failed` say
what went wrong. `GET /takes` stays: docs/reference/agent.md gives it as a
curl route, though nothing in the tool calls it now. A stop's box now shows
the take's folder (the recorder's answer already had `folder`), and a take
with problems shows its verdict. **That was a second bug**: the box drew
`reason` whenever `ok` was false, and a take `take check` faults is `ok:
false` with no `reason`, so its verdict was never shown. *Notices:*
reproduced in Playwright. The outcome's × and the confirm's Cancel worked,
but the × beside each **Undo** did nothing. `offersBox(b)` was handed
`binKey()`, a copy of `state.bin` made for the region's `patch` key, and
the × changed the copy (and wrote storage under `b.agent`, which the copy
lacks), so the state and the key stayed the same and nothing was redrawn.
The handler now changes `state.bin`. A delete's or Undo's outcome that
worked, and each Undo, now leave after 15 s (`NOTICE_MS`, `noticesLeft`,
one timer per notice as `armStop`'s), as an opened folder's notice does. A
refusal stays until dismissed. The Undos are no longer kept across a reload:
`sushi-rig.binned` is removed as the page loads (`RETIRED_KEYS`) and never
read, and `rememberedOffers`/`offersToRemember` are gone. The guide says how
to move a file back from `config/rigs/.deleted/` by hand. Tests: the
endpoint's refusals and the opener's arguments (`test_agent_takes_folder.py`),
the guard over `/takes/open`, and the page's line, button, phone view, stop
box, no `/takes` request and timed notices (`test_ui_takes.py`,
`test_ui_rigbin.py`, on Playwright's fake clock). **Not tried:** `xdg-open`
or `gio open` on the rig's desktop, from a systemd user service.
*(2026-11-19)*

**#189's review (PR #197).**
- **A stop that failed read "Whole · 0 stems · nothing lost"** beside its
  reason. Now it shows `take check`'s problems only when there are some, and
  drops its reason when that is the read-back failure a problem already
  states (`summary_error`).
- **The 15 s were measured on the wall clock by one timer**, so a clock
  stepped back held a notice for ever. Now they run on `performance.now()`,
  with one timer set for the soonest notice due (`nextNoticeIn`) and set
  again after each pass.
- **Playwright's `clock.install()` keeps real time flowing.** The reviewer
  showed a 1.2 s step before `run_for(14000)` already lost the notice. The
  timed tests now pause the clock once the page has loaded
  (`pause_clock`). Playwright's Python clock takes seconds, not ms.
- **A whole take's stop box** now leaves after 15 s, as does a start's
  "replaced" note. A take with problems, a failed stop and a refusal stay.
- **The focus on an Undo that leaves** goes to its rig's row if the rig is
  listed, else to the picker's first rig, not to `<body>`.
- **An Undo kept through a busy or no-answer refusal** is restamped, so it
  gets 15 s afresh.
- **Stale reload text** removed from `app.js`, `agent.py`, `rig.js`
  (`deletedOutcome`'s unused `agent`) and `web-ui.md`.
- **`takeVerdict`'s lost-audio clause and plural** are tested again.
- **The takes folder is resolved once**, when the agent is made, not on
  every `/health`.

Each fix has a test that fails without it, apart from the clock pause:
there, the reviewer's own scenario now keeps the notice.
*(2026-11-20)*

**The visualiser hears the rig's output (#195).** The user wanted the
visualiser on what the rig plays, which is what they EQ, not the guitar's
input. Chromium lists no monitor sources, so the tap is a real
`Audio/Source`: `up` and the agent start a child `vistap`, a `pw-loopback`
(`tool/src/sushi_rig/vistap.py`) whose playback side is `sushi_rig_output`,
"Sushi rig output", and whose capture side is linked from Sushi's master
outputs (the master track's, engine bus 0, after the limiter; bus 0 for a v1
config) with `pw-link` once Sushi answers, read back from `pw-link -l`.
Chosen over a `support.null-audio-sink` adapter made by `pw-cli`: its nodes
die with its process (any signal), so it is a child like the tuner, in the
group, stopped by `down`, watched by the agent ("the visualiser tap stopped:
the sound is unaffected"), and kept by `restart` and switches through the
state file's `visualiser_tap_requested`; a stream never drives the graph;
both sides are `node.autoconnect = false`, so it is never linked to the
interface. A tap that cannot be linked is stopped by its pid and the start
warns, so the page is never offered a silent source. `--no-visualiser-tap`
(`"visualiser_tap": false` on POST /rig/up) leaves it out. `GET
/machine/roles` names it to the page, and `pickInput` takes it after a hand
choice and before the guitar. Its nodes are in `top.CHILD_NODES`, so LOAD,
XRUNS and the visualiser's xrun safeguard count them; doctor has
`visualiser-tap` (its data thread's scheduling, by the state file's pid).
**Two things found by running it**, against the spike's PipeWire 1.0.5
session (`tool/spikes/visualiser_audio/README.md`, "The rig's output"):
`pw-loopback` refuses `--channel-map` though its help lists it, and exits
(the first run linked nothing and said so; short options now, pinned by a
test); and `pw-loopback` reads `client.conf`, which loads no `module-rt`, so
its data thread ran at normal priority inside Sushi's cycle and was "too
slow" about once a second: it is started with
`PIPEWIRE_CONFIG_NAME=client-rt.conf` (SCHED_FIFO 83 seen). Measured there:
both nodes followers of the driver every cycle, listening or not, BUSY 5 to
13 µs and 2 to 3 µs against a 5333 µs cycle, "too slow" once in 20 s
(each an unfinished cycle; see the next entry); Chromium listed "Sushi rig output" and captured the stand-in Sushi's
output; `kill -9` left no node. With no other source WirePlumber made it the
default source; on the rig every ALSA input has a higher `priority.session`
(1680 to 2109 in the captured graph), so it should not be there. Every key
test was shown failing with its fix taken out (18 mutations). **Not run:**
the rig: the iD14 as driver, the real Sushi, rtkit granting realtime,
Firefox. The CI container runs no PipeWire, so there is no slow test of the
real source appearing and going. *(2026-11-20)*

**The visualiser's tap on demand (#195, review of PR #200).** The review
found the tap's "too slow" to be a cycle the graph did not finish (the
driver waits for its followers; PipeWire 1.0 logs `client too slow!` in
`check_states` beside `graph not finished`), not a lateness of its own:
once in 20 s is some 360 unfinished cycles in a two-hour set, visualiser
open or not. The README's "the driver's ERR stayed at 0" said nothing,
since ERR is charged to the late node and the driver there was a null
sink's timer. So: (1) **on demand.** `up` never starts a tap. The page asks
the agent (`POST /visualiser/tap {"page"}`, loopback peers only, behind
#174's guard) when the visualiser is about to listen; the agent starts the
`pw-loopback` in the group it holds (as `restart_amp` starts Carla), links
it, reads its threads, and answers with the source once it is linked and
realtime, else 409 and why, and the page hears the guitar's input. Each page
renews a 30 s lease every 10 s; two pages share one tap; released (`POST
/visualiser/tap/release`: a close, a hidden tab, the page going) it lingers
3 minutes, then the watch stops it by its pid. The agent's stop, `down`,
`restart` and a switch by restart tidy it; `--no-visualiser-tap` means never
offered. (2) **Realtime or nothing**: no SCHED_FIFO or SCHED_RR thread, and
it is stopped by pid and refused, saying what to install. Doctor's
`visualiser-tap` is a fault for a running tap without one, a refusal for
want of one, or a machine where nothing would give one (the agent's
realtime limit 0 and no rtkit-daemon). `LimitRTPRIO` is not added to the
unit: a user service asking above the account's hard limit fails to start;
the unit says why and the reference how. (3) **A trip lets the tap go at
once** (`"now": true`), and the trip message says so; the tap's nodes count
in LOAD and XRUNS only while it runs (`Agent._load_children`). (4) **An
input that ends** (the tap stopped, the interface gone) is chosen again and
heard, on the track's `ended`. (5) The docs' overstatements dropped ("never
in its way", "no new xruns in 15 s", the driver's ERR). (6) `link`'s settle
is read when it runs, so an override is one. (7) The start-routine test
with a 0.5 s sleep went with the start routine; the new tests wait on
conditions. (8) **A stop on purpose is never a crash**: `Child.on_purpose`,
set before the signal, which `_sweep` reads; the old `forget` popped the
child from another thread while a sweep could hold it. (9) The tap's label
comes with the tap's answer, not from `/machine/roles`, whose 409 lost it;
`VISUALISER.tapLabel` in rig.js is held to `vistap.SOURCE_LABEL`. **CI on
01b0e71**: `test_a_child_that_crashes_is_reported_and_not_restarted` read a
crash 0.3 s after start as the start's on the 3.11 runner. Not from the
tap (the test's plan had none; under eight busy loops the start took 12 to
65 ms on master and the branch alike); the test assumed a start under
0.3 s, and on master too fails with a start 0.35 s slower. The crasher now
waits for a file the test writes once the rig is up. Re-run live through
the real Supervisor (`tool/spikes/visualiser_audio/README.md`, "On
demand"): answered in 0.32 s, realtime, linked; the lease ran out and the
watch stopped it by pid, no node left; released at once, gone at once.
Realtime, it was "too slow" five times in 15 s on that busy container (the
stand-in Sushi three). **Not run:** the rig, rtkit granting realtime, the
page against a real agent's tap, Firefox. *(2026-11-20)*

**The tap on demand, re-review (#195, PR #200).** (1) "Sushi rig output"
chosen by hand gave its lease back at once (`pickInput` said `chosen`): a
kept input named as the tap (by `tapLabel` or the name the agent last
gave) is the rig's output, and keeps its lease. (2) An agent that died
uncleanly (SIGKILL, OOM; `KillMode=process` keeps the rig) left the tap in
Sushi's cycle unseen: it is recorded beside the state file (`vistap.json`,
pid, group and start time; not in rig.json, which a live switch rewrites
under the lifecycle lock the tap does not take), `status` shows it,
`/rig/load` counts it, doctor faults it while no agent holds it, `down`
clears it with the group, and the next agent stops it by pid at start once
its start time matches. (3) An answer later than the page's 9 s left a
lease nobody held: the page gives it back then (`asked`, not only
`holding`). (4) A tab hidden while the agent answered listened and renewed:
`listenAndRun` checks `document.hidden` after each wait. (5) The linger
started at the first lease to lapse, not the last. (6) Two more tests had
the timed crasher's race: `crash_when`. (7) The trip message no longer
claims the tap left Sushi's cycle (another page may hold it). (8) A tap
that exits between its links and the thread check is refused as
`did_not_start`, not `not_realtime`, and is the start's until accepted
(`on_purpose`), never a crash. (9) A lease from a tap that crashed held up
the next: cleared when a tap starts, and given back with no tap running.
(10) The state file is read in the worker as the tap starts and stops; a
release takes the tap's lock first. Each with a test that fails without
it. *(2026-11-20)*

**The visualiser's looks: random, stark, and three that read like an
equaliser (#196).** Asked for 2026-11-19: "more monochrome and dramatic
looking visualisers … let's go more crazy with it. Also let's have a couple
that look more like a display from an equaliser", a few random selections,
and a display where "when you know what to look for, you can tell what
frequency you're looking at", with no numbers. Thirteen looks now, named in
`rig.js` (`VISUALISER_LOOKS`): Embers, Tide and Bloom as they were; six
butterchurn looks written for the rig, black and white or one colour
(Tunnel, Shutter, Smoke, Mirror, Storm, Eclipse), some with a short `warp` or
`comp` GLSL body; and four drawn by the page on a 2D canvas from two
AnalyserNodes on the same capture (`visualiser-eq.js`: Bars, Curve, Aurora,
Mono bars), on a log axis of eight equal octaves from 46.875 Hz to 12 kHz,
each octave a fixed colour from deep red to violet (`EQ_COLOURS`), the same
in all three coloured looks, with no number or label. One session owns both
canvases, so `screensaver.js` starts, stops, resizes and loses it the same
way whichever kind is up. At random each look is on for 30 to 60 s, never
the same twice running, varied in colour and motion within bounds each look
declares, from a seeded generator; a **Look** choice on the settings line
(after the other controls) offers random, random monochrome, random
equalisers, or a look by name, which holds it, kept with the other settings.
The guide says how to read the colours (`playing-live.md`, "Reading the
equaliser looks").

Found on the way, each by measuring rather than reading. (1) In butterchurn's
JavaScript equations a q variable is `a.q1`; bare `q1` is GLSL only, and three
looks threw on every frame (0 frames drawn). (2) Butterchurn draws a custom
wave's y as (-2y + 1) times the inverse aspect, so on a landscape screen only
about y = 1/6 to 5/6 is seen: a line at y = 0.1 was off the screen; and wave
mode 6 ignores `wave_y`. The looks that want the foot set q4 from
`a.aspecty`. (3) Mirror's first comp folded the picture into one octant and
went black within five seconds once the trail drifted out of it (with no comp
the frame stayed lit, 25 to 40 of 255): it now takes the brightest of four
mirrored samples. (4) No flash fired at all on plucked chords: the level was
never over 1.2 times butterchurn's `_att` levels, which follow it closely; an
attack is now the level over 1.6 times its own one-second average. (5) A gap
of 14 frames let three flashes into one second (frames 0, 14, 28); it is 16
frames and 0.55 s, so no second has more than two (WCAG 2.3.1 allows three),
by both counts since butterchurn's clock is its estimate of the frame rate.
(6) Curve took 27 ms a frame at 1280 by 800 in software (Chromium with no
GPU), the wide glow strokes over 192 points costing most; at twelve points an
octave and three passes, 15 ms (Aurora 11, the bars 1; Curve's first form 37
at 1920 by 1080). (7) Playwright's installed fake clock runs on with the wall between calls, so
the order test reads each switch from the frame clock's record, not from
margins of a few hundred milliseconds.

Tests (`test_ui_visualiser.py`, 80, was 48): the catalogue against both
files; the choices and pools; 3000 seeded picks per selection with no repeat
and every look shown; times within 30 to 60 s; variations within bounds; every
look's equations driven with a loud attack on every frame, at the wall's clock
and at twice it, never three flashes in a second and each gone in four
frames; the axis, the bands (every FFT bin's power shared out once, at 48 and
44.1 kHz), a band's level, the ballistics, peaks and glow; the help naming the
colours in order; and in the page, every look held by name drawing with no
page error, no shader that fails to compile or link (checked by wrapping
`compileShader` and `linkProgram`, and a broken shader shown to be caught),
the random order on the fake clock, a held look staying, a random selection
keeping to its looks, the chooser kept across a reload and taken up by a
session already made, and a lost 2D context on an equaliser look doing what a
lost WebGL one does (a `contextlost` sent by hand: Chromium has no way to
lose a 2D context from a page). Each key test shown failing with its feature
taken out (never-repeat, the time bounds, the flash gaps, the frame gap
alone, hold, the kept look, the 2D lost-context handler, the bins' shares,
the variation, a selection's pool, peak hold, a broken shader); with
never-repeat taken out, the page's order test still passed (seed 7 did not
happen to repeat in 8), and the pure test failed. All the `test_ui`
files, before #197 was merged: 553 passed and 1 failed: the plain-files guard, which did not know the new
file yet, and now does. The fast suite after merging master at e64b58a
(#197): 5920 passed, 22 skipped, 293 deselected, 1 failed. That one is
`test_live_close`, the known flake (#170), which passed three times out of
three on its own.
**Not tried:** a real GPU (all of it ran on SwiftShader, renamed), the rig,
real guitar through PipeWire (the looks were watched on a synthetic chord of
saws plucked every 0.6 s), Firefox, and anybody watching for a while by eye,
the photosensitivity of the flashes included. *(2026-11-20)*

**The visualiser's looks, after PR #201's review (#196).**

(1) **One flash limit for the whole visualiser.**
- *Found:* during a 4 s blend, butterchurn runs both looks' frame equations in
  each frame and draws both. Each look had its own gate, so the two schedules
  added up: the review's simulation had Shutter into Tunnel, strummed every
  0.3 s, flash at frames 63, 72, 81 and 90.
- *Fixed:* one gate on `globalThis`, made afresh per session, which every
  look's flash checks and sets. Both runners see the same clock in a frame,
  so whichever flashes first shuts the other out. The review's script now
  finds at most 2 in any 30 frames.

(2) **The equaliser looks fall back over 0.5 s, not 0.2.**
- *Found:* in the review's model, choked staccato at 3 Hz swung a level by
  0.55 of the display.
- *Fixed:* it now swings 0.29; at 4, 5 and 3.5 Hz the swings are 0.44, 0.41
  and 0.25 before and 0.22, 0.20 and 0.12 after.
- The rise is not limited, since a pick attack must show. The reference says
  the equaliser looks are outside the flash helper and why.

(3) **Every look is checked for light.** On a plucked chord fed in place of
the capture, a screenshot decoded in the page must have a mean luminance of
at least 0.5/255 and a spread of at least 4. The lowest seen was Shutter
between flashes, at 1.2 and 11.1.

(4) **Curve's cost.**
- The equaliser canvas is half the buffer's size, scaled up by CSS. Curve is
  two passes over 12 points an octave; without the 8 px pass it holds its
  look.
- In software, median and p95: Curve 5.0 and 7.8 ms at 640 by 400, was about
  15 ms at full size. At 960 by 540 (half 1080p) it is 7.4 and 11.4 ms.
- A look whose median frame is over 10 ms draws at 15 fps (`eqFps`).

(5) **The guide's colours.** The high strings' open notes (G3, B3, E4) are in
orange's octave, not yellow's. A test now holds each guide line to `rig.js`'s
words, and the notes to the map.

(6) **Hum stays dark.**
- *Measured* in Chromium: 50 and 60 Hz hum at -60 dBFS peak, with its second
  and third harmonics, reads -74 dB in the loudest band (-77 in Aurora's
  bands, -80 in Curve's).
- *Before:* the foot was 54 dB under a top floored at -50, so -104, and hum
  lit half the display.
- *Fixed:* the foot is never below -70 dB and the top's floor is -40. A test
  plays real hum through each equaliser look and checks nothing is lit at
  -60 dBFS while something is at -40.

(7) **WebGL given back.** After a lost 2D context or a failed make, the
visualiser loses butterchurn's WebGL context at once (`WEBGL_lose_context`)
instead of leaving it for the garbage collector, and the next try gets a
fresh canvas.

(8) **The order test runs on a paused clock** (`pause_at`; in Playwright's
Python a number is seconds). It keeps `fast_forward` for the long stretch:
`run_for` over 45 s would draw some 1400 of butterchurn's frames a look in
SwiftShader.

(9) **A look shown again is re-timed on `run()`.** Its time had run on while
it was away, so it switched on the first frame.

**Each fix has a test that fails without it.** Checked one at a time:
- a gate per look;
- the release back at 0.2;
- a comp that draws black;
- a full-size canvas;
- no 15 fps fallback;
- orange's old words;
- no absolute foot;
- `dispose`, or the failed make, keeping the context;
- no re-timing.

**Counts.**
- `test_ui_visualiser.py`: 87, was 80.
- The fast suite, with every `test_ui` file, after merging master at 9622c45
  (#199): 6027 passed, 22 skipped, 293 deselected, none failed.

**Not tried:** a real GPU, the rig, a real guitar, Firefox, and eyes on the
flashes. *(2026-11-20)*

**`plugins add` missed Calf in the multiarch folder, and `up` said only that
Sushi exited (#188).** On the owner's laptop (Ubuntu, XPS 9320, 2026-11-19)
`sushi-rig up --rig synth-lead` printed "Sushi exited during startup", and
`sushi.log` "Failed to load tracks from the Json config file". Ubuntu's
`calf-plugins` there installs `calf.lv2` into `/usr/lib/x86_64-linux-gnu/lv2`;
`plugins add` searched `/usr/lib/lv2` alone, so it found no Calf, and being
all or nothing it copied none of the eight bundles the rig lacked, guitarix's
and abGate's included. `--from /usr/lib/lv2 --from /usr/lib/x86_64-linux-gnu/lv2`
fixed it there. Now: (1) **`add` and `assemble` search `/usr/lib/lv2`, then
the multiarch folder `/usr/lib/<triplet>/lv2`, each where it exists**
(`plugins.default_sources`; the triplet is `sysconfig`'s `MULTIARCH`, else a
glob of `/usr/lib/*-linux-gnu/lv2`, this machine's architecture's first). In
`LV2_PATH` order: of two bundles declaring one URI lilv takes the higher
version and, between equal ones, the earlier folder (checked with lilv
0.24.22: a duplicate URI warns and keeps the first), so the same bundle in
both is copied once, from `/usr/lib/lv2`, and a split between two bundles of
one name is refused naming both, as before, now saying to leave one folder
out with `--from`. A multiarch folder that is a link to `/usr/lib/lv2` is
searched once. `--from` still replaces them. `add`'s choice of what is new
(by where `decide` took it from, #186) and its name-clash refusal see one
bundle per name either way. (2) **A URI with no provider says where it is
instead**: in another standard folder (`~/.lv2`, `/usr/local/lib/lv2`, the
multiarch folder when `--from` left it out), with the `--from`s that would
take it; built here, with its script (string-machine chorus, Rubber Band 4's
Live shifter); or nowhere, to install it. (3) **`up` checks first**
(`rig.check_plugins`, in `prepare_launch`, so the agent's start and
`restart` check too): each plugin the chain loads must be declared by a
bundle in `plugins/`, read from the manifests without lilv
(`library.declared_plugins`, which agreed with lilv on all 693 URIs of this
machine's 274-bundle `/usr/lib/lv2`, in 0.2 s against 4.5 s; what it
finds missing is asked of lilv too where lilv is installed, so a manifest it
cannot parse refuses nothing). Otherwise
nothing starts, the message names each URI, where it is and the commands in
order (the build scripts before `plugins add`, which copies nothing while
anything is missing), and `up` exits 1. The amp is a warning, not a refusal:
Carla loads it, and a rig with no amp plays. `up` already exited 1 after
"Sushi exited during startup", directly (`RigError` to `sys.exit`) and
through the agent (409, `lifecycle_result`'s 1); a test now pins it. (4) **A
rig switch is refused the same way** (`409 plugins_missing`), after the
compile and before anything is touched, live or by restart, for `POST
/rig/switch` (the picker and the stage's dropdown, #184), a Program Change,
and a revert or preset load; the page shows the reason as it does any
refusal, so app.js is unchanged. The plugins folder is `rig.plugins_folder`
for the check and `LV2_PATH` alike, and `Switching.plugins` for a switch.
Tests supply one: a stand-in bundle declaring every URI the manifest and the
frozen rigs name (`rig_fixtures.stand_in_plugins`), in `frozen_checkout`,
`up_world` and the switch worlds, so the check runs for real everywhere and
nothing skips it. New tests: the defaults and their order, the link, the
glob; Calf only in a fake multiarch folder found by `add` with no `--from`;
the same bundle in both; a split; each kind of "no provider" note; the
preflight and its refusal; `up` refusing through the CLI, exit 1, nothing
forked; the agent's `/rig/up` and `/rig/switch` refusals; the page's Start
and the stage dropdown showing them. NOT tested: a real Ubuntu multiarch
layout (this machine has no `/usr/lib/*-linux-gnu/lv2`), and Carla with
the amp missing from `plugins/` (the warning says it cannot load it, which
is inferred, not watched). *(2026-11-19)*

**The review of PR #198 (#188).** Nine findings, each fixed with a test
shown failing without it. (1) **A revert or a preset load wrote the rig
file, then the switch's plugins check refused it** (409 `not_switched`,
`written: true`): the check now runs on the compiled point or preset in
`_revert_compile` and `_plan_load`, before the write (`_rigfile_plugins`,
409 `plugins_missing`), and the file is left as it was. (2) **A restart was
checked only by its `up`, after `down`**, so a refused restart left no rig:
both `restart`s now compile or read the rig first
(`rig.restart_plugins_refusal`; the agent's through `World.restart_refusal`)
and refuse before stopping anything ("Nothing was stopped: … plays on").
(3) **The lilv cross-check could end the process**: `find_spec("lilv")`
finds python3-lilv while its `CDLL("liblilv-0.so")` raises OSError without
liblilv-dev, and `probe._world` turns an ImportError into `sys.exit`, whose
SystemExit passes the MIDI handler's `except Exception`. lilv is now
imported and asked under `except (Exception, SystemExit)`, and any failure
is "no lilv" (`plugins._lilv_plugins`); tested with stand-in lilvs raising
OSError and ImportError, and a world that exits. (4) **The reader dropped
three manifests lilv loads**: an `@base` with a relative plugin IRI
(`urljoin` dropped the `#` of an absolute `lv2:` prefix under a base of the
same scheme; absolute IRIs are now left alone), a UTF-8 BOM, and a Latin-1
byte in a literal (decoded with replacement, and said). Without lilv each
was a false refusal. `library.manifest_plugins` also returns the bundles it
could not read; with no lilv and one unread, what is unseen is warned of,
not refused. (5) **Binaries were never checked**: the manifest's
`lv2:binary` (or lilv's, where the manifest names none) must be a file, so
a `cp -r` Calf with `calf.so` a link to nothing is refused, naming the
bundle, with `rm -r` of it first in the fix. (6) **The prescribed `plugins
add` could itself refuse**, since `add` requires the whole manifest and
every config: the refusal now dry-runs `decide` over that and waives by name
what `add` would still miss and the rig does not load (NAM carried by hand,
a plugin built for another rig); a test runs the command it gives through
the CLI and it exits 0. The pedals and string-machine guides say when to
`--waive` the amp. (7) **The amp followed `amp.prepare`'s rule** only
loosely: it is now asked for exactly when an amp will start (`_amp` with a
model, or `--amp-model` with no `_amp`), and an `_amp` without `plugin`
neither raises nor refuses. (8) **The multiarch glob** is now
`*-linux-gnu*/lv2` (arm's `-gnueabihf`), filtered by Debian's name for
`platform.machine()` (i686, armv7l, aarch64, x86_64), and none of this
machine's means no multiarch folder, not all of them. (9) The guides'
"whatever was playing keeps playing" is now true of every refusal, and
`switch_route`'s docstring lists `plugins_missing`. *(2026-11-20)*

**The re-review of PR #198 (#188).** Three fixes, each with a test shown
failing without it. (1) A broken bundle no source provides was `rm -r`'d by
the prescribed fix and then waived as "not loaded by this rig": a broken URI
is now the rig's own like a missing one, never waived, with what provides it
again (its build script, its package) beside it and in the steps. (2) A
`manifest.ttl` that is a link elsewhere was read resolved, so `lv2:binary
<foo.so>` was looked for beside the link's target, a false refusal: the
bundle is resolved and its manifest read there, as lilv does. (3) A restart's
refusal said the rig "plays on" even when the agent was restarting a rig
that had crashed: it says so only when the rig is running
(`rig.restart_is_playing`), and otherwise "Nothing was stopped". *(2026-11-20)*

**The tap, round 3 of PR #200's review (#195).** (1) A close while the agent
started the tap left the late answer holding and renewing for ever: each
acquire has a ticket, which a release (and a newer acquire) moves on, and an
answer for a stale ticket holds nothing; a timeout releases only its own.
(2) A second agent (another port, a dev run) stopped the first's live tap
at its start: the record names its owner by pid and start time, and a tap
whose owner still runs is left to it. (3) `vistap.json` is written beside
itself and renamed over (`os.replace`); a left tap is stopped through a
pidfd opened before its start time and name (`pw-loopback`) are checked,
so a pid reused between check and signal cannot be hit, and a recorded pid
that is not a `pw-loopback` is never signalled (`procs.stop_recorded`,
replacing `stop_pid`). Each with a test that fails without it.
*(2026-11-20)*

**The pedalboard, part 2: assigning pedal controls in the rack (#192).** The
user's design: a device in the machine file has a type and assignable
controls, and the rig's controls are assigned on the rack, not by touching
the pedal. *Built:* a pedal badge beside each effect's on/off and each
channel's name opens a panel of selects in its row (an effect's **On/off** and
**pedal sweeps** one of its parameters; a channel's **On/off** and **Volume**),
offering only the controls whose `takes` can take that target, never A or B.
A control in use elsewhere moves only after a confirm naming where it is now.
**PEDALS**, under the strips, says what each control does on this rig, the
device's state (listening, not connected, waiting) and a light per control
when a message from it is heard, with the pedal's value. The new route `POST
/rig/midi/assign {"control", <binding>: <target>}` or `{"control", "none":
true}` writes the running rig's file's `midi:` (`rigedit.with_assignment`),
compiled first and refused with `compile_midi`'s words, under the same locks
and refusals as a channel edit, filling in `controller` when the machine file
has one typed device and asking (`which_controller`) when it has several.
*Decided:* an assignment whose compile leaves Sushi's `cc_mappings` as they
run (a footswitch on a bypass, a momentary one on a mute) is applied live:
the running config's `_midi_agent` is replaced and the listener re-planned;
anything Sushi maps (a sweep, a volume, a blend) plays after the restart the
answer offers, and is refused while unsaved work would be lost by it. Not
in `/live/log` and not undone by Undo, as a channel added is not. A target
holds one control of a binding; the last control taken off takes `midi:` out
unless it has `programs`. *Found:* `yamlmerge` matched the map's controls by
position, so taking one out of the middle handed each later control the
comment of the one before; lists whose items all have `control` are now
matched by it, as chains are by `name`. `/health`'s `agent.midi.seen` gives
each control's count, last value and age, bound or not (`Feed.controls`, from
the machine file); the page lights a control when its count moves between two
polls, so a phone's clock does not matter. Behind the page's lock. The fake
gains pedals (`Served(save=True, pedals=True)`, `ui_fake.py --pedals`): the
FBV in its machine file and the agent's real listener on a fake port.
Tests: `test_agent_midi_assign.py` (29) and `test_ui_midi_assign.py` (16);
the re-plan, the `control` matching, the heard counts, the lock, the move's
confirm, the controller filled in, the live-or-restart decision, the unsaved
refusal, the takes filter and the replaced control were each shown failing
with their code taken out. Not run on the rig: no board has arrived, and the
assignments and lights are tested only against fakes of the board and Sushi.
*(2026-11-20)*

**Pedalboard 2, after review (PR #202).** Each fix with a test that fails
without it. (1) A write for the restart could turn MIDI off for the running
rig, A and B included: the listener read the controller, and so which pedal
is `required`, from the rig file as it now is, so a file that lost its
`midi:` failed the next re-sync (a refused restart's, a failed switch's) and
one that gained a map made the rig wait for a pedal it does not use. A
compiled config with a map now records its controller (`_meta`'s
`midi_controller`) and `plan_for` plans from it; a config with nothing of a
map needs no pedal; an older one still reads the file. (2) "Live" checked
only Sushi's `midi` section, so C could be bound live to a plugin taken out
live, or D to a channel added to the file and not yet restarted, which also
blocked SAVE: an assignment is live only when every binding names a
processor the running rig has (`assignment_not_live`), else it waits for the
restart, refused while unsaved work would be lost. (3) A live assignment
stopped and restarted the listeners, so a queued press was dropped silently
and a heel's silencing in flight landed for a listener that no longer
counted it, leaving the channel silent with the pedal up: a plan on the same
ports is now swapped in place (`_midi_swap`), keeping each unchanged
binding's state; a press a stopped listener heard is said as dropped. (4)
The move's confirm shows the control picked in its select. (5) The panel's
lock words are `R.lockRefusal`'s. (6) `none` for a control the map lacks,
and an assignment the map already says, answer `unchanged` and write
nothing; an unknown control is `409 no_control`. (7) The badge has
`aria-controls`, the focus goes back to it, and each light is said in words.
(8) `plan_for` no longer rebinds its `described`. (9) The running config and
the state file are written through a scratch file and a rename, and a write
that outlasts the answer is followed by the listener once it is over. A
fixture of `test_midi_listener.py` (a map of sweeps compiled with no
cc_mappings, which no compile makes) was given its cc_mappings. *(2026-11-20)*

**Pedalboard 2, re-review (PR #202).** Each fix with a test that fails
without it. (1) A Save as recorded the new file's compile as the running
config, so a file carrying a pedal assigned for the restart made the run
claim cc_mappings, a MIDI input and a controller Sushi never loaded, and the
listener then silenced the channel at the heel with no mapping to bring it
back (older than #192, but against its premise). When `rigfile.diff` says
the new file needs a restart, the running config is kept, renamed
(`renamed_running`), and the answer's `restart` says why; a channel added to
the file for the restart is the same case and is handled the same way. (2) A
write that outlasted its 504 could land after a later restart or switch: it
now re-reads the state file in its thread and writes nothing, and is not
followed, when the run has changed. (3) Following a late write holds the
lifecycle lock as `busy: "MIDI"`, not `None`. (4) `write_atomically` used one
scratch name for every writer and did not flush: each write now has its own
`mkstemp` file, fsynced, renamed over, the directory synced, and the file's
mode kept (two threads writing at once tested). (5) A heel's silencing
refused as busy was lost, likelier now an assignment holds the agent while
the player is on the pedals: it waits until the lifecycle lock is free and
goes again from the pedal's latest value, ended by a `down` or a switch.
*(2026-11-20)*

**Pedalboard 2, fourth review (PR #202).** Each fix with a test that fails
without it. (1) The page did not show a Save as's `restart`: `saveOutcome`
now says the rig plays as it was loaded until it restarts, with why, and
offers the restart behind a confirm. (2) A late write could still point a
run started since its check at its rig's config: the state file is compared
again just before it is written (`run_changed`). (3) A heel's silencing
waiting for a busy agent could resume on a binding a swapped plan had
dropped: it stops when the plan no longer has that binding. *(2026-11-20)*

**The FBV Express MkII's machine entry, as the board sends it (#191).** It
arrived on 2026-11-22. `aseqdump` on the laptop: out of the box its switches
send MMC transport SysEx (Record, Stop, Play, Rewind) and its pedal nothing,
on any of its four ports. The owner set it up in Line 6's FBV Control
(Windows), kept as `machines/fbv/sushi-rig-line-6.fbv`, and a second capture
heard: A to D on CC 20 to 23, channel 1, first port, CC *n* = 0 on a press
and CC 0 = 0 on release (FBV Control's "Momentary", with no 127 at all), so
`behaviour: single`; the pedal on CC 7 in Vol and CC 11 in Wah, its heel 8
to 13 at rest, so `range: [15, 127]` for the agent's silence, with margin; the toe switch
CC 43 toggling 127 / 0 as it flips Vol and Wah, `latching`. Both machine
files and the docs say so, and `test_machine.py` holds the entry to it in
place of the old "every line marked unverified". Replayed through the real
compile and `dispatch` on the synth-lead rig with every control assigned:
A and B step, C toggles a bypass, D a mute, CC 0 does nothing, the heel at 8
to 12 silences the volume and 13 does not, and the toe sets its effect on and
off. Not yet run with the board through the agent and Sushi. *(2026-11-22)*

**The FBV entry, after a quick review (#191).** The heel moves from 12 to 15:
the capture has it resting at up to 13, and 14 to 17 just after a move, and a
foot resting at 13 would have left the volume 36 dB down, not silent.
`docs/reference/midi.md` still had the guessed entry and the "is a guess"
steps; it now has the captured one, says FBV Control's "Momentary" came out as
`single` on this board, and the steps describe what to note for another board.
The pedals guide names the toe switch and the wah. The machine files mark
"set the press to 127 for momentary proper" as not tried. A new listener test
replays the board's own messages (CC *n* = 0 then CC 0 = 0, the heel at 8 to
16, the toe's 127 / 0) through the committed machine file and the real compile
on a rig using every control; with the old guessed `momentary` or a heel of 0
it fails. `tests/ui_fake.py`'s stand-in FBV is still the old guess, which the
UI tests exercise; bringing it to the captured board is a follow-up.
*(2026-11-22)*

**A MIDI rig: the write-up (PR #206).** The owner plans a Fishman
TriplePlay Express (USB-C) and a rig whose channels can be synths played by
it, beside dry-guitar channels; pads and a plucked double bass first;
chords needed, per-string bends nice to have. `docs/design/midi-rig.md`
gathers what Fishman and others say of the pickup (Poly mode on channel 1 by
default, Mono mode a channel a string, Linux class compliance likely but not
stated), what #166's spike already measured of synths in Sushi 1.3.0, the
rig design (an `instrument` device, `input: midi` channels with channel
filters, a Sushi MIDI port per device), candidate synths, and a spike to run
before the pickup arrives. A review against the repo's own records corrected
it: the probe marks every synth not drivable today (its MIDI input is an atom
port it needs), so a synth can have no profile until the probe takes a MIDI
input; the rig has string-machine's chorus, not its synth; the spike's synth
runs were offline with nothing heard and never used Sushi's MIDI input; sfizz
may take its samples through `patch:`, which Sushi cannot set; the FBV sends
only CCs, so the spike plays from a keyboard or the MPD218. A section says how
we would write our own Linux control app for the pickup if one were needed.
Nothing is built. *(2026-11-23)*

**The FBV in the rig (#210).** The owner's diagnosis on the laptop with the
board found four things. (1) Nothing linked a pedal to Sushi's own MIDI input:
the patchbay links audio only, and the agent reads the pedal on a client of
its own, so Sushi's `cc_mappings` never heard it; Sushi 1.3.0 with `-j` is
ALSA client `Sushi`, input port 0 `listen:in`, and `aconnect "FBV Express Mk
II:0" "Sushi:0"` made a volume pedal follow. Each listener's `AlsaPort` now
makes that link through alsa-midi, by name, at its open, on a hot-plug and
when a Sushi starts, leaving a link already there alone; `plan_for` links
only the map's controller, and only when Sushi maps something of it (its
cc_mappings, on their port), a map of sweeps alone is a feed of its own so it
is linked, `/health`'s feeds say `linked_to_sushi` (from ALSA's own list),
`link_wanted` and why, the PEDALS line says "listening, not linked" where a
link is wanted, and `up` with no agent links the rig's pedal once
(`link_once`, the same rule). The review found the first version linked every
pedal it listened to, never took a link down (one made at the start drove a
mapping an assignment had since made a clash, while `/health` said "not
linked"), and never relinked after a link taken down by hand when Sushi
restarted with the unsubscription announced first: a listener now takes down
the links this agent made that the plan no longer asks for (never another's),
and the by-hand hold is for that one Sushi only. (2) An
assignment of what Sushi maps needed a restart, and the owner was asked only
to save: the `unsaved` refusal said "save first, then make the edit", and the
assignment was then made again with its restart offer under the strips. The
page now offers **Save, then assign**, focuses the restart offer, and
PEDALS offers the restart whenever `GET /midi`'s new `behind` says the
running map is behind the file; and an assignment of Sushi's mappings is
tried live first, through elkpy's `connect_cc_to_parameter` and
`disconnect_cc`, read back from Sushi's own list, with the restart as the
fallback. The read-back compares ranges and mode too (a blend turned round
is a live change, not a mapping "still there"), a failed change takes back
the call in flight, and a Sushi whose list then is not the running config's
marks it (`_midi_unconfirmed`), so the next switch restarts; PEDALS says
"Pedal ranges changed. Restart to apply." when a Save moved only ranges, and
Save, then assign waits for its own save. **That live path is unverified on a
real Sushi.** (3) A mute set the
track's `mute`, which Sushi applies after the track's plugins, so after the
send: only the stem went silent, and C's toggles (cc 22) were in the log and
not heard (D, on the delay's bypass, worked). A mute is now the channel's send bypassed, by the agent, for every
control (Sushi has no CC-to-bypass); the send's gain, a volume pedal's, is not
touched. Chosen over a gain processor before every send (a compiler-owned
processor that save, switch, panel and page would all have to know) and the
master's return (every channel at once). CI then found a bypassed send
still sending in an offline render; on a running Sushi 1.3.0 (its dummy
frontend, the master recorded by Sushi's `wav_writer`, the bypass set over
gRPC as the agent sets it) the master goes silent and comes back, the stem
playing throughout. The difference is Sushi's: the send's bypass is an event
the audio thread must receive, and the offline frontend never delivers it
(send_plugin.cpp, offline_frontend.cpp), so an offline render of a bypassed
send hears it. `test_send_return.py` holds both, with the not-bypassed
control.
(4) The heel was 15, and the board comes to rest at 14 to 17 just after a
move: 35 dB down instead of silent. It is 20 in both machine files. Save,
Save as and a switch were checked to keep a rig's `midi:` section, and tests
now hold them to it; nothing there needed fixing. (5) From the laptop: a
pedal could not be given SWH lcrDelay's `Dry/Wet level`, a parameter Sushi
names with a slash; a parameter target is now split at its first two slashes,
the parameter the rest. *(2026-11-23)*

**Presets become channels from other rigs (#208).** The owner: "presets
shouldn't be their own thing, they should just be the channels from the other
configs." Channel presets (#127) are gone: `config/channels/` (all seven
files: string-ensemble, string-octave and synth-lead are channels of the
string-machine and synth-lead rigs; tremolo, flanger, shimmer and tape-echo
are in the Library and the pedals rig), `GET /presets`, Save channel as…
(`POST /rig/channels/<c>/save-as`), the preset as "start from", and the
`committed_presets` test guard. `POST /rig/channels/<c>/load` now takes
`{"from": {"rig", "channel"}}`: that channel of that rig's file as it stands,
its chain, settings, bypass and level, onto a channel of the running rig,
with everything a preset load had (the same live-or-restart switch, revert
point, provenance line, `discard`, MIDI following or `drop_midi`, the amp
and width notes, #188's plugins check before the write), the target's input,
width and strip its own, and none of the source rig's MIDI map. A missing rig
or channel is `no_source`. `presets.py` became `channelcopy.py`, keeping the
names, the MIDI and the amp logic; the provenance line reads `# Chain copied
from <rig> / <channel> (…)` and replaces an old preset line too. On the page,
a strip's **Load…** (was Preset…) lists every rig's channels as `rig /
channel`, grouped by rig, the strip's own left out, and "start from" labels
them the same way. The
guide `channel-presets.md` is now [Use a channel from another
rig](docs/guide/channel-from-another-rig.md); the reference, effects,
string-machine and building-a-rig pages follow. The #127 entries above
describe what was removed. The panel's words are few: its picker is
**From** (Choose…), the button **Load**, a refusal's second tap **Load
anyway** or **Drop N and load**, and no line of explanation under it but the
lock's. A MIDI parameter target with a slash in the parameter's name (#210)
follows its plugin whole (tested). Not tried on the rig. *(2026-11-24)*

**Presets become channels: the review of PR #234 (#208).** Four findings,
each with a test. (1) "Start from" copied names as written, so two channels
of a new rig from one channel, or a channel added from its own rig's
channel, were the compiler's `duplicate name`; it now copies as a load does
(`channelcopy.source_of`, `loaded_chain`, `name_problems`), each plugin named
for the new channel, and `rigedit.source_channel` is gone. (2) A load's
answer was the panel's, not its channel's: one waiting on a strip could be
shown in another strip's panel, and its second tap sent there. The answer
now names its channel and rig and shows only in that panel, its offer goes
to that channel, and the other strips' Load… is off while a load waits
(a browser test holds the request). (3) What git says of a source file was
read under the lifecycle lock; it is read just before the lock is taken
now, within `SAVE_TIMEOUT` (`_sources_git_before`), for a load and for
"start from" alike, `null` past it. Read before the write, it says what
was copied even from the rig being written (the re-review: read after it,
a copy from the same rig always said `changed`). (4) A load takes `"rig"`, the rig the page drew, and
is `409 changed` when another is running by the time the lock is won (a
Program Change between). Not tried on the rig. *(2026-11-24)*

**One Undo for everything, and far less text on the page (#209).** The
owner: "too much text explaining various decisions … give me an undo button
and if there does need to be a message about deleting something or
overwriting something, make it simple 1-2 words." The agent now keeps a
history of what can be put back (`history.py`, `GET /undo`, `POST /undo`),
50 steps deep, in its memory: shared by every page, kept across a reload,
cleared by an agent restart. A step is a live edit (by its live log index,
undone by the live undo; a fader's drag within 2 s is one step), a rig file
write (the bytes before and a digest of what was written: a channel, an
input, a pedal, a Save over the running rig's file, a revert, a new rig),
a delete into the bin, or a Save as (recorded, and answered "can't undo").
Undoing a write puts the bytes back only while the file is as the write left
it, then does again what the write did to the running rig: a revert's switch,
a pedal's bindings live, or nothing for an edit that waited for a restart
the rig has not had (the file is what plays again), else a restart offered.
A Save's undo withdraws its log entry (`withdrawn`), so what it wrote is
unsaved again, and gives the chain log back. A step that cannot be put back
is 409 `cant_undo` and dropped, so the next press goes on.

The page has one **Undo** in each screen's header, beside the Lock: its
title says what it would take back ("Undo delete clean"), "Nothing to undo"
or "Can't undo: …"; a press says "Undone: …" for 15 s. Locked, it holds what
the lock holds of the change itself (a move, an add, a remove, the amp's
model, a pedal); on the stage it undoes live edits only. The Undo above
Save, its Skip, and the picker's 15 s "Undo: put back" offers are gone.
Delete, Remove, a revert point and a pedal moved off what it did no longer
ask; Stop, a restart and the amp's model ask "Stop?", "Restart?", "Restart
amp?" with Yes and No, and a revert refused for unsaved work "Drop changes?".
Explanatory paragraphs are gone from the sidebars, panels and results: a
result says its title and keeps the rest in its `title`; a refusal is cut to
its first clause (`R.shortSaid`, which passes over a leading "nothing was
written: "), whole on hover; a refused result box shows that clause beside
its title. A channel preset's load is a file write with `apply="switch"`,
undone by putting the file back and switching into it, as a revert's undo
is: one `_history_file` call where it writes, which is all #208's channel
loaded from another rig needs too.

Merged with #210 (the FBV in the rig): a pedal's assignment whose Sushi
mappings were made live through elkpy is undone the same way, its file put
back and the mappings taken back live (`_undo_bindings` shares
`_map_plan`, `_record_running` and `_map_cc_live` with the assignment), the
restart offered where the forward change needed one. A channel's mute from
a footswitch, its send bypassed, is a live step like any bypass, said as
"mute vocal". #210's new words follow the less-text rule: **Save & assign**
(its title says the rest), PEDALS' "Ranges changed" or "Not playing yet"
with a one-word **Restart**, "waiting" for the board, "Device" for its
picker, and the restart confirm "Restart?" with Yes and No. A refusal shown
under a heading that its words repeat ("Not switched to x: ...") is cut past
it, and a take that is not whole says "1 problem" on its result. The UI tests
of the stage, the takes, the phone line, the visualiser's line and the lock
read the new words, with what was said whole in the element's title. Not run
on the rig. *(2026-11-24)*

**One Undo, PR #235's review (#209).** Eight findings, fixed. (1) The Undo
of a revert or a channel load switched the rig and left the MIDI listener
stopped: it now follows the rig after (`_midi_sync`), as the revert does.
(2) That switch dropped unsaved live work with no word (a step a press
could not undo still plays): it is held as a revert is, 409 `unsaved` with
the step kept, until `"discard": true`; the page asks "Drop changes?". (3)
What a file step does to the rig is decided at the Undo: a rig running now
in a run other than the write's (switched to, or restarted, since) plays
what was written, so putting it back offers a restart. (4) `POST /undo`
takes `{"seq"}`, the step the page showed: another is 409 `changed`, with
`next`, and the live undo is told which log entry it is for. (5) Locked,
the button holds the Undo of a load and of a revert; with `"restart":
false`, which the page sends, a revert or a switch back that would restart
Sushi is 409 `restarts` with why, and the page asks "Restart?" first. (6)
The words beside the button name the step dropped ("Can't undo: delete
clean") and say when Sushi or the agent did not answer. (7) A press never
passes over a step to undo an older one: a live step the live log no
longer holds is `cant_undo` "too old", and a drag put back only in part is
"Partly undone". (8) `up`, `down` and `restart` end the live steps, as a
switch does. `ui_fake.UiSave` now follows a switch into another rig of its
config/rigs/, as the state file does. Not run on the rig. *(2026-11-24)*

**Merged with #208 (channels from other rigs).** The one Undo's step for a
channel preset's load moved to #208's channel load (`POST
/rig/channels/{channel}/load`), the same one `_history_file` call where it
writes, label "load accustomed / board", with its tests in
`test_agent_channel_load.py`, and the review's fixes apply to it as to a
revert's (the pedals follow after, unsaved work held). The Load… panel's
answer is a few words, its notes in its title, and "Locked" with the lock's
words its title. Not run on the rig. *(2026-11-24)*

**One Undo, PR #235's re-review (#209).** (1) "Restart?" was not asked when
"Drop changes?" was answered Yes and the work dropped added, removed or
moved a plugin: `_would_restart` compared the two configs only, and the
live plan, made against Sushi's reading, refuses such chains as `drifted`
and restarts. It now counts the dropped work by the switch's own rule
(`_touched`, `discard_plan`): structural work, or a value whose before Sushi
did not report, is a restart reason, `discarded`. Still not known before
the switch: a chain moved from the panel, and a live switch failing
part-way. (2) Live steps were dropped by any lifecycle command that ran,
even an `up` refused for a rig already up: now only when it succeeded or the
run changed (`_run_identity` of `describe_rig`'s answer before and after).
Not run on the rig. *(2026-11-24)*

**Remove a channel from a rig (#190).** The rack could add a channel and
remove a plugin, not take a whole channel out. Each strip's input line now
has **Remove** beside Load…: its panel asks **Remove?** (Yes, No) over one
line of what goes ("vocal · 1 plugin · 2 MIDI", each by name on hover: the
chain, the send, and the controls of the rig's MIDI map that name the
channel, from `GET /midi`), says **Last channel** and asks nothing on a rig
with one, and is behind the lock as a load is. `POST
/rig/channels/<c>/remove {"rig"?, "discard"?, "drop_midi"?, "restart"?}` is
made as a load is: the rig file written in place, comments kept, compiled
first, the file as it was kept as a revert point, then the running rig
switched into it (`_revert_switch`), the pedals' listener and its links to
Sushi following after (`_midi_sync`). Refused before anything is written:
`last_channel`, `no_channel`, `changed`, `unsaved` (**Remove anyway**),
`midi` (a parameter or bypass of its plugins, its mute, its volume, a blend
of it and another, since a blend needs two channels: **Drop N and remove**,
the controls named on the page), and with `"restart": false` a removal that
would restart Sushi, `restarts`, which the page asks as **Restart?**. One
Undo step (`act: "remove_channel"`, held by the lock): the bytes back and
the rig switched into them, which is a restart, asked, since the live
operations make no tracks. **Live where the running rig allows**, which
needed a new live operation: `rigfile.diff(..., remove_tracks=...)` plans a
track the caller names as one `remove_track` step (its processors, its
send among them, go with it) instead of the `track_removed` restart, and
`live.remove_live_track` takes each processor off back to front, then calls
elkpy's `delete_track`. Only the removal passes `remove_tracks`: a rig
switch never removes a track live. So the file's last channel, and one
added since the rig started (nothing to take out), go live; one in front of
another moves that one's engine input (`track`), and dropping a knob's
mapping changes Sushi's `cc_mappings` (`midi`): both restart. `load_refusal`
takes its words, and the revert point its keeping (`_keep_for_revert`), for
both. Docs: the agent, web UI and building-a-rig pages. **Unverified**: Sushi
1.3.0 deleting a track while it plays, and letting go of its engine
connections, read from elkpy's source and never run; a failure there fails
the step and the switch restarts into the edited file, as any live switch
that fails part-way does. Shown against `test_agent.RigLive` and the UI's
fake. Not tried on the rig. *(2026-11-24)*

**The delay a sound reference holds is the earliest path, not the strongest
(#143).** Two references held their delay to a path that was not the dry
signal, with a tolerance of 0, and would have failed on delay alone had the
paths traded places. Found by rendering one change at a time, here, with Sushi
1.3.0's release AppImage over this machine's Ubuntu 24.04 packages and the
two built plugins (the CI image's set; `nulltest --all` on master passed all
44 checks first). (1) **electric-delay's 19440** (its rig reference and its
frozen one) **is the delay pedal's echo**: lcrDelay's L, C and R delay all at
0.15 of 2700 ms, 405 ms, 19440 samples at 48 kHz. Set all three to 0.10 and it
moves to 12960; bypass the pedal and the strongest path is the dry at 0; 38882
is the second echo, gone with Feedback at 0.5 (none). The echo outweighs the
dry by 2 dB (0.169 against 0.135) only since the copy to stereo: lcrDelay's
delay line is fed `in_l + in_r`, so with both sides fed the echo doubles
(0.084 in the v1 render and with the copies taken out, the dry the same), and
at a Dry/Wet of 0.55 instead of 0.61 the dry is the strongest again. (2)
**electric_board's 4163** (its `.v1-mono` reference and its frozen one, both
of a board that still has the gx_detune_ pair; the rig's own has measured 1
since #152) **is not the delay pedal's echo**, as its note guessed: lcrDelay
at its defaults is fully dry (Dry/Wet 0), and bypassing it changes nothing.
It is each gx_detune_ unit's delayed copy: bypass both and the strongest is
the dry at 1; bypass either and 4163 stays and 8323, the two in series, goes.
The dry was 7 dB under the strongest, with 8323 at 0.77 of it. **The fix:**
`nulltest.fingerprint` measures the delay with `analysis.estimate_latency`,
the earliest of `find_delays`' peaks at a lag of 0 or more and at least 0.1 of
the strongest (`estimate_delay`'s strongest when there is none, as for an
octave fully wet, whose number is a correlation, not a lag), so the dry and an
echo can trade places without moving it. Rendered under it, every reference
measured as before but five, by delay alone: electric-delay's two 19440 to 0
(the dry at 0.80 of the echo), electric_board's two 4163 to 1 (0.43), and
`string-machine.strings` 276 to 103, its ensemble's two taps (fully wet, at
0.86 of each other: the same hazard, not named in #143). Those five values are
rewritten by hand, every other number and every tolerance as it was, and
electric_board's note on its delay with them; the two frozen references' new
sha256 are in `test_rig_fixtures.py`. After: `nulltest --all` here passes all
44, and the earliest path was the same in four renders of each changed one
(electric_board's included, gx_detune_ and all). Not yet run in CI's container
at the time of writing. *(2026-11-24)*

**A report to Elk of the two-links fault is drafted, and waits to be posted
(#143).** `docs/upstream/sushi-pipewire-two-links.md`: under PipeWire, a Sushi
1.3.0 input fed by two links carries only the first 64 frames of each quantum
(#81, #106; the rig's 31 Oct measurement), with the versions, the steps, the
measurement, the source line as #81 recorded it (`jack_frontend.cpp:345`,
`jack_port_get_buffer(port, AUDIO_CHUNK_SIZE)` per chunk, not re-read) and
the rig's workaround (a probe track on an input nothing else feeds). Not
posted: its link goes here and in #143 once it is. *(2026-11-24)*

**The earliest-path delay: the review of PR #237 (#143).** Seven findings.
(1) **A strongest peak at a negative lag is the answer**, and no path at 0 or
later is looked for against it. Before, a fully wet octave up (negative: on a
log sweep an octave reads as 24083 samples, less the shifter's latency) into a
reverb fell through to the first tail peak at 0 or later over the floor, at a
lag set by the tail (simulated: 14 to 3349 samples); the two octave references'
own tails were 0.059 and 0.073 of the strongest, under the 0.1 floor by a
factor of two at most. Measured here, as before. (2) **`--calibrate` says each
delay's margins** (`analysis.Latency`, `nulltest.delay_margins`): the chosen
path's share of the strongest, the strongest earlier peak under the floor,
and the strongest rival that would change the answer by overtaking; and warns
when one is within a factor of two of the floor (0.05 to 0.2) or a rival at
0.8. Measured on all 44: synth-lead 138 and pedals 3 are the strongest
paths, nothing earlier, rivals 0.061 and none; `string-machine.strings` 103
is 0.857 of the strongest (276), rival 0.726 (at -4); electric_board's 1 is
0.43 (rival 0.23), electric-delay's 0 is 0.80. **The two octaves warn**: each
has a second peak at 0.985 (electric-octave) and 0.975 (string-machine) of
the strongest, so their -19380 and -20277 sit on a near tie, as they did
before this change; renders are identical twice over, so nothing flips
between runs, but a small change of the octave's sound could move them by
hundreds of samples. Not changed here. (3) string-machine.strings' note says
its 103 is the leading edge of a modulated tap, which its LFOs move;
`estimate_latency`'s docstring says the same of a chorus fully wet. (4)
`tests/rig_fixtures.py` names the two frozen references changed. (5)
`selftest.measure_delay` takes the earliest path too: through electric-delay's
chain the strongest is the echo, 76 quanta late. `null_test(align=True)`
keeps the strongest, which is the alignment it needs. (6) The Elk draft claims
no xrun count, which that run did not record, says the one-track repro was not
run in that form, and gives its single-link control as the second input fed by
A alone, not a disconnect. (7) The docstring no longer gives gx_detune_ as a
source of negative lags (it gave delayed copies, at 4163), and says an octave
down fully wet peaks at +24083 plus the latency and reads as one (tested on a
synthetic shift). After: `nulltest --all` passes all 44 here, and
`--calibrate --all` in a copy wrote every delay as committed. *(2026-11-24)*

**Remove a channel: PR #238's review, and the live removal tried on a real
Sushi (#190).** Run against Sushi 1.3.0's release AppImage here (dummy
frontend, gRPC; the probe now in
[`tool/spikes/live_remove_track/`](tool/spikes/live_remove_track/README.md), some nine hundred runs), `live.remove_live_track` took the track, its
processors and its send out while it played, and the master went on with the
other channel alone, nothing of the removed one in it. But not every time:
with the processors taken off send first, as the agent does, 3 runs in 300
had Sushi stop at `delete_track` on the emptied track, neither applying nor
confirming it, and then ignore SIGTERM (killed); taken off in the other
order, 1 in 132 stuck at the send; and about one command in twenty on a
fresh connection was applied and never confirmed (elkpy subscribes to
Sushi's command notices on a thread of its own, and a command sent before
that is up is never confirmed: 10 first commands of 150 without a wait,
none of 150 with half a second), which would fail the step and restart the
rig unasked. Sushi's own `delete_track` takes a track's processors off
itself (its `AudioGraphController::delete_track`, read from the source): sent
alone, on a track still holding them, it did so 300 times in 300, none stuck
or unconfirmed. That is the lead for making it live, not yet enough to (one
stuck run in a hundred would pass 300 about one time in twenty). So
**`Live.at` gives no `remove_track`**: removing a playing
channel is a restart, asked first ("Restart?"), and the live path stays for
the stand-ins of the tests and a Sushi shown to do it every time. The
real-Sushi run was first a slow test (`tests/test_live_remove_track.py`);
it is a probe now, since a stuck Sushi ignores SIGTERM and would hold up
CI. Two wav_writers drift apart on the dummy frontend (11168 frames in one
run), so it reads the master by its spectrum (440 Hz left, 660 Hz removed),
not against a second recording. Also from the review: a channel added to the
file and not yet playing is written out of the file alone (`how: "file"`, no
unsaved refusal, no switch, so no `op: "rig"`, the live steps kept and no
take stopped; its Undo `apply: "none"`); a removal written and not switched
is said under the strips, "Not switched", the reason and the pedals' note on
hover; that notice shows under its own rig only; a load and a removal wait
for each other on the page; `rigfile.diff`'s `remove_tracks` is a collection
of names, a bare `str` refused; and tests for a `remove_track` step that
fails (the switch restarts into the file, the Undo step kept) and for unsaved
work on the channel removed, with `discard`. The re-review: that file-only
removal is said "Removed from file", never "Restarted"; it is taken only
while every running channel is still in the file, so a channel renamed by
hand while it plays goes through the switch and is asked; and "Removed X" is
cleared once another rig is drawn, so it does not come back with its rig.
Not tried on the rig. *(2026-11-24)*

**The running mute test's flake was its recordings, not Sushi (#243).**
`test_send_return.py`'s running-Sushi mute test failed once in CI's slow job
(PR #238): `['copy', 'muted']`, the master's last phase missing. The question
behind it was whether Sushi 1.3.0 sometimes ignores a send's un-bypass, which
would leave a player's mute stuck on stage. **It did not, here.** A probe of
the test as it stood (Sushi 1.3.0's release AppImage, dummy frontend, gRPC,
this container, not the rig) ran 402 times, 302 of them beside another
running Sushi for load: every bypass read back true at once and 0.2 s later, every
un-bypass read back false at once, 0.2 s later and before the recording
stopped, every command was confirmed (none of #241's unconfirmed first
commands, about 1600 of them), and the master's own recording played again
after the mute in all 402, for 6.6 s of audio at the least. The test failed 6
times in the 402 (and once more in 3 runs before), and in each the master
played after the mute but its last phase did not line up with the stem's
recording: the two wav_writers had drifted apart (by 272 to 576 frames, as
near as the sine's 1200-frame repeat lets it be said; 42 of the 402 ended out
of line, most too late to cost a phase). Why, read in Sushi's source and not
isolated: the dummy frontend runs as fast as it can (about 17 times real
time here), and a wav_writer pushes each chunk into a ring buffer a worker
empties, losing what does not fit, so each writer loses its own chunks. So
the agent's mute is unchanged: it sets the send's bypass and needs Sushi's
confirmation, as before. **The test** now records one wav_writer: the send,
as the rig makes it, carries the stimulus on one side of the channel only,
and a second send, a tap after it, carries the stem to the master's other
side, so the master is read on its own timeline, block by block, the send's
side against the stem's. It runs once with the sine on the left and once on
the right, so each of the send's channels is heard muted and coming back. The three-phase assertion is as it was; the un-muted
phase is 1.5 s (was 0.5 s); `read_live_bypass` is asserted after each change
and again before the recording stops; a failure says each phase's length in
blocks. A fast test holds the classifier to a made-up recording, each side (a
stream gap, a ramp, a late copy, the sides swapped). Measured after: 55 runs
of each side passed of 55, 15 of them beside the old probe for load (and
before the second side, 130 of the left alone, 60 under load); 20 more, run
to read the phases, had 11 to 14 s of copy, 10 to 12 s muted and 28 to 35 s
of copy again, in audio. Tried against faults, on each side: the un-bypass
not sent fails at its read-back, and not applied but read back as asked
fails the three phases; the bypass never set fails as a bypassed send heard.
PR #244's review: the master's other side, the classifier's reference, was
never itself checked, so a bypassed send leaking into it during the mute
would have passed. It is now held to the stem at its level in the copy
blocks (`stem_side_extras`, within 1e-4 relative; measured, every block
where the stem played throughout had the same level to the last bit), in
every copy, mute and ramp block, and a block where the stem does not play
in each 64-frame chunk is quiet, not judged. A real recording with the
stem's copy 60 dB down added on the other side during the mute fails it, on
each side; the fast test holds the same. 22 runs of each side passed of 22.
**Not covered:** the rig's JACK frontend, which runs in real time and is
where a stuck mute would matter. *(2026-11-24)*

**The page's fonts, its home-screen install, and pushed changes (#139, the
first three of its five).** (1) Newsreader, Instrument Sans and Geist Mono are
bundled under `tool/src/sushi_rig/ui/static/fonts/`: each project's own
variable WOFF2, byte for byte (Newsreader 1.003 at productiontype/Newsreader
`1ece6a8`, Instrument Sans 1.000 at Instrument/instrument-sans `7fa2230`,
Geist Mono 1.700 at vercel/geist-font `v1.9.2`), with its OFL 1.1 licence
beside it, upright only, 375 KB together; `fonts/README.md` gives the URLs
and checksums, which a test holds. `style.css` and `guide.css` declare them,
and the page asks for them before its first draw. With every request to
anywhere but the agent refused, Chromium draws the stage, the rack and the
guide in them (`test_ui_install.py`, by DevTools' platform fonts for a node).
Their metrics moved two things, both set to hold: the record head's Help link
(Newsreader's line is shorter than the system serif's) and, at 1200 px, the
rack's header rewrapping as LOAD's first reading came in. (2)
`manifest.webmanifest`: standalone, opening on `/#stage`, `--ground` as its
colours, the page's knob as icons at 192 and 512 and a maskable 512
(`icons/`, SVG rasterised by `tests/ui_icons.py`), and an apple-touch-icon.
No service worker: Chromium finds the page installable without one, so
nothing can serve a stale `app.js` (the files stay `no-cache` against their
ETag) and every other answer of the agent's is now `Cache-Control: no-store`.
Android's Chrome installs only from HTTPS, which the rig's plain LAN address
is not. (3) `GET /events`, server-sent events (`events.py`): a `changed`
event naming what changed (a write answered, a log entry, a command's end,
a pedal heard, a crash), and the page polls at once; the poll stays at its
second for what the agent cannot see and when the stream drops. At most four
events a second a stream, a stuck client dropped after 5 s, at most 32
streams, behind the cross-site guard as a write is, every stream ended on
shutdown before aiohttp waits for handlers (without it a stop waited out
aiohttp's 60 s, tried). In Chromium, two pages, the watching one's clock stopped:
a bypass shows in about 0.1 s, a knob in 0.3 s; the stream comes back after
an agent restart and the page reads what it missed. Two things found on the
way: pushing a command's *start* made every page drop its chain for each rig
file edit, so only the end is pushed; and a push read mid-write took a
panel's focus away, so a page holds a push until 0.3 s after its own write.
Not opened on a phone or installed from one, not tried through a proxy or
with a pedal, not run on the rig. *(2026-11-24)*

**Pushed changes, PR #242's review (#139).** Six findings. (1) A swept pedal
or a dragged knob made every page poll back to back, each a full read of
Sushi: now a `midi` push (a message of a control the machine file names;
none for any other) reads `/health` alone, a push reads the whole rig at most
twice a second a page, and `GET /live` requests that come while a read is
under way, with no change since it began, share it (in flight only, never a
finished read, so Sushi gone or back is read afresh). Three pages, 40
footswitch presses in two seconds: 6 reads of the rig, against 27 before. (2)
The 5 s write timeout never fires for writes this small, so a phone gone
without closing held a stream for the kernel's ~15 minutes: each stream's
socket now has `TCP_USER_TIMEOUT` 30 s and keepalive from 10 s (read back in
a test; no half-open peer is made), and one address may hold 4 streams
(loopback only the total of 32, for a proxy on the rig). (3) The hold after
the page's own write is by time (0.3 s after its end), since the answer
usually comes before the push. (4) The hub knows its loop from the app's
start. (5) `index.html` preloads the fonts; the wait before the first draw is
0.5 s, and the stream opens after it. (6) The stream tests assert order and
counts, not short wall-clock limits. Not run on the rig. *(2026-11-24)*

**Pushed changes, PR #242's re-review (#139).** (1) A `midi`-only push
skipped `/live`, but MIDI moves parameters: Sushi's own cc_mappings (a
sweep, a volume, a blend) and the heel's snap of a send's gain, none of
which writes anything the agent would push. A message of a CC the running
config maps (`Feed.sushi_ccs`, from its cc_mappings, for the feed linked to
Sushi) or a snap binding now pushes `live` with `midi`; a footswitch on
nothing stays `/health` alone (both shown in Chromium against the fake, the
pedal mapped by assigning it and restarting). (2) A Program Change, a
message's decision (`_midi_decided`) and an action's failure
(`_midi_error`) change `/health`'s `midi.last` and `last_error`: each pushes
`midi`. (3) A lights-only read is dropped if a poll began meanwhile, and a
`midi` push while one reads asks for one more after it. Not run on the rig.
*(2026-11-24)*


**The amp goes missing after a no-amp rig, causes 2 to 4 (#246).** Traced in
the code at 6fbcd51, not reproduced on the rig; cause 1 (giving an amp-less
rig an amp) waits for the owner. (2) A switch by restart kept only `up`'s
stdout, so "amp did not start", "amp exited during startup … NO AMP", "THE AMP
IS NOT WIRED" and unmade NAM links were lost from every switch: the page's, a
revert's, a channel load or removal's, an Undo's and the FBV A/B pedal's.
Every switch's answer now carries `warnings` (`up_warnings`), and `/health`'s
`agent.warnings` keeps the running run's, since a pedal has no page to answer.
The page says them in a word or two ("No amp", "Amp not wired", "N warnings",
`warningsTag`) with every line on hover, in the problem boxes and on a
switch's or restart's notice. And Carla can run with the link into
`NAM:Input` or out of `NAM:Output` not made: `GET /amp`'s `wiring` and
`/health`'s `agent.amp_wiring` now read it off the graph (`amp_live.read_links`,
one look per Carla run and 10 s), and the card says **Amp not wired**. (3)
`amp_requested: false` stuck: a run started with `--no-amp` carried it into
every restart and switch. Now only a switch into the same rig keeps it
(`keeps_no_amp`: a revert, a channel loaded or removed, an Undo, a fallback);
a switch to another rig drops it, by restart where that rig has an amp. Four
tests encoded the old rule: two in `test_agent.py` (a no-amp run switching
live to a rig with another model, and dropping amp steps, both "since a
restart would start none", which is no longer so), one in `test_agent_midi.py`
and one in `test_agent_rigfiles.py` (where `--no-amp` was incidental): each
now shows both rules. The amp card offers **Amp on** for a run with no amp
whose config has one (`GET /amp`'s `amp_on`), which asks "Restart?" and
restarts through `POST /rig/restart {"amp": true}` (`sushi-rig restart
--amp`). (4) A dead or unwired Carla survived a live switch with no amp step:
`amp_blockers` makes it a restart (`amp_down`, `amp_unwired`), asked first
where the page asks (`_would_restart`). Not run against a real Carla or
PipeWire, nor on the rig. *(2026-11-24)*

**#246, PR #247's review.** Five findings. (1) A not-wired look, kept for
10 s, could make a live switch an `amp_unwired` restart after qpwgraph had made
the links: a not-wired look is looked at again first (`_amp_wiring_decided`).
(2) "No amp" stayed in /health after a model change brought Carla back, since
`rig.amp_restarted_state` keeps `started_at`: once Carla plays again (new
model, or the old put back) the amp's warnings (`amp_warning`) go, and the
restart's link problems take their place. (3) Every poll past the 10 s started
its own `pw-dump` and `pw-link -l`: one look at a time now, shared and
shielded, and `/health` answers the last look while a new one runs behind it.
(4) A dead clause in `_would_restart`'s amp check is gone. (5) Only the amp's
warnings and links not made are boxes for the whole run (`boxedWarnings`, "Links
not made"); the rest are on the notice that said them, and in
`agent.warnings`. Not run on the rig. *(2026-11-25)*

**An amp for a rig with none, #246's cause 1.** A rig whose file has no
`amp:` (made on the New rig screen, or given its channels by loads, which
never brought the amp) could get one only by editing the YAML: a restart, Amp
on and Save all kept it amp-less. Two ways now, both through the agent's
rig-file path (lifecycle lock then live lock, `write_rig` in place with the
comments, a revert point, the one Undo, `library` read outside the lock) and
both a switch by restart into the file that brings the amp even into a run
started with `--no-amp` (`_switch_held`'s `amp_on`, which `_revert_switch`
passes through). (1) **Add amp**: `GET /amp`'s 409 `no_amp` says `add_amp`
when the running rig's file has no `amp:`, a case apart from #247's `amp_on`
(a no-amp run of a file that has one); the card offers **Add amp** over Amp
on, a **Model** picker of `GET /amp/models`, then **Restart?**, and `POST
/amp/add {"model", "rig"}` writes NAM, that model and the amp's defaults
(`amp.DEFAULTS`, as a save writes an amp: `rigedit.new_amp`) above the
channels (`rigedit.with_amp`), refused `has_amp`, `unsaved` (unless
`discard`, **Add anyway**), `changed`, `panel`, and for a model that is not
one, unreadable or at another rate. Behind the page's lock, and so is its
Undo (`act: "add_amp"`). (2) **Load with amp**: `GET /rigs/<rig>/channels`
says `amp`; a strip's Load… offers **Load with amp** beside **Load** from a
rig with an amp onto a running rig with none, asks **Restart?**, and loads
with `"with_amp": true`, which copies the source rig's `amp:` whole
(`channelcopy.rig_amp`) in the same write (`amp_copied` in the answer;
refused `no_amp` from a rig with none, `has_amp` onto one with one). The
plain load is unchanged. `channel_load_request` takes `with_amp` and still
answers its four values (`load_with_amp` reads it), so no test's expectation
changed. Tested against the real compiler and switch with a stand-in Sushi
and `FakeRunner` (`test_agent_amp_add.py`), and in Chromium against the UI
fakes. Not run against a real Carla, nor on the rig. *(2026-11-25)*

**#246, PR #248's review.** Three cleanups, no bug. (1) An amp added and a
channel removed now write through one path (`_write_removal` calls
`_write_planned`: `write_rig` in place, then the revert point); a load keeps
its own, for `replace_chains` and the provenance line. (2) `GET /amp` is polled
each second, and on a rig with no amp its offer parsed the rig file every
time: the answer is kept by the file's path, size and `st_mtime_ns`
(`_amp_addable_seen`), and `save_refusal` is still asked each poll, since the
run can change without the file. Tested: two polls parse once, and a write is
parsed again. (3) Add amp's picker shares the model picker's CSS rules. Not run
on the rig. *(2026-11-25)*

**#143 closed out: the four leftovers of the October audit.** (1) **The
delay tolerances**: done in #237, the delay a reference holds now the earliest
path (the two entries of 2026-11-24 above). (2) **The report to Elk**:
`docs/upstream/sushi-pipewire-two-links.md`, checked against Sushi's source
here and still a draft, for the owner to post; its link goes here and in #143
once it is. The call the first draft quoted, `jack_port_get_buffer(port,
AUDIO_CHUNK_SIZE)`, was not the line: `jack_frontend.cpp:345` at 1.3.0 is
`jack_port_get_buffer(_input_ports[i], framecount)) + start_frame` inside
`process_audio(start_frame, framecount, ...)`, which `internal_process_callback`
calls once per 64-frame chunk as `process_audio(frame, AUDIO_CHUNK_SIZE, ...)`
(lines 295 to 300). The same 64 frames asked for once per chunk, so the
mechanism and the fix stand; the report quotes the line and its caller.
**Sushi 1.4.0** (tag 1.4.0, `c6ddde6`, 2026-10-12) has the same lines: the one
change to the file is line 273's chunk-size check, `AUDIO_CHUNK_SIZE` for the
literal 64 ("Allow buffersizes < 64 in JackFrontend"), so the fault is there
still, as read; 1.4.0 not run. elk-audio/sushi has no issue on it (seven
issues in all; nothing for "jack_port_get_buffer", "pipewire", "pw-jack",
"jack input zeros" or "chunk jack"). (3) **The two identical rigs**
(`electric-chorus-hall`, `hard-feelings`) are kept as they are, by the
owner's decision: "Let me police which rigs we keep and delete." Recorded
under *Three configs are one tone under three names*. (4) **The version
number is dropped**, by the owner's decision: "Rigs will have their own
identity and the setlist functionality will make them more usable." The rule
is marked dropped in section 4. `version:` is gone from every rig in
`config/rigs/` (fifteen; `pedals` had none) and from the eleven frozen rigs,
whose new sha256 are in `test_rig_fixtures.py` (the frozen set's rule: a file
changes with the code that reads it). A rig file that still has
`meta.version` loads, and **it is ignored silently** (`rigfile.RETIRED_META`):
nothing ever read it, and a note would be said at every compile until the
file's next save. It is kept out of the compiled `_meta` (`parse_rig`), a save
or Save as writes the file without it (`fold_state`, with a `meta` that held
nothing else), and `convert` neither writes a v1 config's version into a rig
nor holds the rig to it (`to_rig`, `differences`). New rig and a channel copy
never wrote one; tested so. Pinned by three tests in `test_rigfile.py` and one
in `test_convert.py`; the only existing expectations changed are those
eleven checksums. Left as it is:
the v1 path's `_meta.version` (`save_config`, `config/*.json`,
`config/src/`, `config/archive/`), which is being retired on its own branch,
and the frozen v1 fixtures, which are the input `convert` drops it from. Every
other "version" is another thing and is kept: `schema_version`, a profile's
`plugin.version`, the agent's `VERSION`, the panel's and the patchbay's file
versions, the fonts'. No sound reference changed: `meta` is not rendered and
not in `rig_hash`. *(2026-11-26)*

**A list of the rig's dependencies, to check for updates (#143's follow-on).**
`docs/reference/dependencies.md`: one row per outside project the rig runs on
or is built with (Sushi, elkpy, the NAM plugin, Carla, PipeWire and
pipewire-jack, qpwgraph, JACK, fmit, the LV2 plugin groups, lilv, Python and
the packages of `tool/pyproject.toml`, Playwright and Chromium, the fonts,
butterchurn, CI's base image and actions), each with the version used and the
file that pins or records it ("not recorded" where none does: the NAM plugin,
Carla, qpwgraph as run, most of the rig machine's packages), where to look
upstream, a one-liner to check, and the upstream faults worked around. There
is no lockfile. Checked from here on 2026-11-26; newer upstream: Sushi 1.4.0,
an elkpy 1.4.0 tag (PyPI still 1.3.0), PipeWire 1.6.11 (GitHub mirror; the rig
records 1.6.2), qpwgraph 1.0.5, guitarix 0.47.0, Calf 0.90.9, mda-lv2 1.2.12,
Ardour 9.10, lilv 0.28.0, Carla 2.5.10 (the rig's not recorded), Python 3.15,
python-osc 1.10.3, numpy 2.5.5, pytest 9.2.0, Playwright 1.65.2, and v7 of
checkout, setup-python and upload-artifact. Not checked from here:
gitlab.freedesktop.org, x42-plugins.com and GitHub's release pages. Nothing
was upgraded. *(2026-11-26)*

**A change is confirmed by Sushi's notice or by reading it back (#241).**
Against Sushi 1.3.0, 10 first commands in 150 on a new elkpy connection were
applied and never confirmed (the probe in `tool/spikes/live_remove_track/`),
and the agent makes a new connection for every request, so every live change
is its connection's first command: a change that was made could come back
`502` and a switch's step could restart the rig unasked. Read from elkpy
1.3.0's source, there are two ways to lose the notice. (1) It comes before
the caller's thread has registered the command's response
(`validate_command_response` runs after the RPC returns; the notification
thread's `command_responses.get` then finds nothing and drops it): possible on
any command. `live.Confirmations`, the connection's `command_responses` now,
keeps such a notice and sets the response when it is registered. (2) It comes
before the notification thread's own subscription is up: Sushi never sends it,
and nothing elkpy exposes says when the stream is up (waiting for the channel
to be ready does not: the command channel is already up, elkpy's constructor
made an RPC on it, and the stream's channel is not reachable). So every strict
command reads its change back when no notice has come after
`READBACK_AFTER` (0.25 s), and every 0.25 s after: the parameter's value within
`verify.TOLERANCE`, the bypass, the chain's order, the processor or track
there or gone, the CC mapping held or not. Sushi holding it is done; not
holding it at the 5 s deadline is "not applied"; a parameter held at another
value is "may or may not have been applied" (a stepped one is held at its
step); a notice that says it failed is a failure whatever is read. A command
that was applied is never reported as failed, and one that was not is never
reported as done. Not a sleep: a notice that comes is taken at once, and the
reading costs only the change whose notice was lost. A third way, found by
CI: elkpy 1.4.0, which pip gives Python 3.12 (the rig container's; 1.4.0
wants Python below 3.13, so 3.13 and 3.14 get 1.3.0), no longer subscribes to
those notices unless asked (`auto_update_async_command_responses` now
defaults to False), so there no strict command was ever confirmed by its
notice; `live._controller` asks for it by name. 1.4.0 also ships Sushi's gRPC
modules generated, and needs no grpcio-tools. Tested in
`test_live_confirm.py`: elkpy's matching on stand-ins, every strict command
applied-and-silent and neither, and the real elkpy against a gRPC server in the
test that plays Sushi and loses the notice each way (each loss reproduced
first with elkpy's own dict and timing), built from the generated modules the
installed elkpy uses. That half needs elkpy, as `test_live_close.py`'s does;
run here against elkpy 1.3.0 (Python 3.13) and 1.4.0 (a Python 3.12 venv, as
the container has it), and with elkpy hidden for the other half. Not run against a real Sushi: whether Sushi's
request ids are unique across clients (assumed, since a kept notice is matched
by id), and the probe rerun with the read-back, are the checks left.

**The Open Stage Control panel is retired (#139, #218).** The owner's call:
"Let's retire it and fix forwards if stuff is missing." The page replaced it,
so `up` no longer generates a panel (`panel.py`, `sushi-rig panel`), starts
`open-stage-control`, or runs the OSC listener behind its SAVE, reorder, amp
and record buttons (`listen.py`, `sushi-rig listen`, `transport.Transport`).
Every run is what was called headless: `plan_children` plans no listener,
`start_children` generates and serves nothing after Sushi answers, and the
state file carries no `mode`. With nothing else writing to Carla or moving
processors past the agent, the agent's `panel` refusals are gone (save,
record, revert, channel edits, load, remove, Add amp, a switch's `panel`
blocker, the amp's `known: "panel"` and `409 panel`), and so is
`rig.runs_panel`. Kept for what was written before: `up --headless` and
`"headless": true` are taken and change nothing, `"headless": false` is
refused, and a state file an older `up` wrote with `"mode": "panel"` is read
as any other (a panel run still playing at the upgrade should be restarted,
since its listener would still write to Carla). `--direct` is not the
panel's: it is the CLI acting with no agent (#29), and stays. Tests that
existed only for the panel and the listener went with them; the record bar's
session tests now drive `TakeSession` as the recorder does. Not run on the
rig. *(2026-11-26)*

**The v1 path is retired, and every rig is a rig of channels (#218).** With
the panel gone, nothing needed the v1 configs, and retiring the panel was the
decision #218 waited for on making `--rig` the default: it is now what `up`
always does. `sushi-rig up <name>` runs `config/rigs/<name>.yaml`
(`prepare_launch` always compiles through `prepare_rig`, and every run gets
the recorder); `--rig` is taken and changes nothing, and `"rig": false` in
`POST /rig/up` is refused. `restart_arguments`, `parse_lifecycle` and the
agent's switch steps carry no `rig`; a state file an older `up` wrote for a v1
config is brought back as the rig of channels of its name (`switching_from`,
`fallback_arguments`), and until then a save and a take refuse it (`409 v1`,
reworded). `sushi-rig save` writes only a rig file (`save_config` and its
archive are gone; a rig.yaml of tracks is refused). `verify --all`, `plugins`
and `doctor` read every rig of `config/rigs/`, compiled as nulltest renders it
(`verify.config_to_check`, no MIDI map, so the CI container needs no machine
file); `nulltest --all` still holds a v1 config left in `config/`, of which
there are none. The ten v1 configs, their three `config/src/` sources and
their `.v1-mono` references were moved, not deleted, to `config/retired/v1/`
(all but electric_board and guitar_vocal were tones saved from the panel);
`config/archive/` is left as it was. Tests that read them as a convenience
read the frozen copies (`tests/fixtures/v1/`) or the rigs; tests of
`save_config` went with it. For the tests, `verify.configs_to_check` of the
real checkout is the frozen rigs unless a test is marked `committed_rigs`
(conftest.py), since a refusal's `plugins add` advice is now worked out over
the rigs. `emit`, `push`, `probes`, `patchbay generate` and `convert` still
read a rig.yaml of tracks or a v1 config by path. Not run on the rig.
*(2026-11-26)*

**Retiring the panel, PR #253's review (#139, #218, #217).** Nine findings.
(1) A rig an older `up` started with the panel is not stopped by a pull: its
listener and Open Stage Control run on in the rig's group, the old code,
until the rig is stopped, and with nothing reading `mode` the page switched
such a run live and the old SAVE would have written the next rig's sound into
the previous rig's file. `rig.started_with_panel` (a state file saying
`"mode": "panel"`, or recording a `listen` or `open-stage-control` child) is
now read again: a switch of such a run is a restart (`panel`), and save,
record, edits of its file, Add amp, loads, removes and every amp write are
`409 panel` until it is restarted (a revert or a switch-back Undo is answered
with discard, since it restarts); GET /amp says `known: "panel"`, /health
`"panel": true`, and the page offers no Save and no amp change, saying why.
A run this `up` started says neither. (2) `transport.jack_port` counted the
names a port is listed under, de-duplicated, so two of one interface (one
alias, one description, so one JACK name) were taken for one socket; it counts
nodes now. (3) A graph that cannot be read (`transport.GraphUnreadable`) is
doctor's UNCHECKED, needing PipeWire, not a FAULT. (4) An integer on a log
scale (a hidden 1 to 64) never moved by wheel or key, a hundredth of the
travel rounding back; a step now moves it one whole number at least. (5) A
hidden parameter's `scale_points` were dropped, so an enumerated one was a
knob; it is a selector of the plugin's names. (6) The visualiser's on-demand
spike called the removed `headless` and `generate_panel`; updated, not run.
(7) A card's All showed the plugin's own bypass or on switch (GxTS9 BYPASS,
calf Bypass, a-reverb Enable, string-machine Enabled), which the profiles hide
because Sushi's bypass is the one; no profile fact marks them, so they are
left out by the word, whole, in the name or symbol (`R.ownSwitch`; the
profile now carries `symbol`). As shipped, GxTS9's profile hides nothing else,
so its card has no All; the browser test hides its Level on the way to the
page. (8) Stale docs. (9) CI's slow job refused a skip: `test_stereo`'s v1
renders were parametrised over `config/*.json`, empty since #218; they measure
the frozen v1 configs now, and a fast test fails should those go. None of it
run on the rig. *(2026-11-26)*

**#245: the top of the page in three zones, and every answer in one bar.**
The owner, after #209: "a lot of scrolling is required to read and address
some of the messages", then, of the mock-ups: one activity bar at the top
(option A), with "status information in one area, changes and any action
needed in another, and then anything that we can change (eg. volume) in
another". So the rack's header is a **status** zone (the name, up and for
how long, LOAD, XRUNS, AMP, and the rig's problems as boxes of a word or two,
"No amp", "Amp not wired", the reason on hover) and a **controls** zone (the
master, the Lock, Stage and Help); under it, sticky at the top of the window
once the header has gone, the **activity** zone: the newest question
(Restart?, Stop?, Drop changes?, Remove?), what is running, the last results
(three on a laptop with their times, one on a phone), a "+n" for the rest,
and Undo. The stage has the same bar under its header, with its Undo. On a
phone the status is the name and a dot, a tap away from the rest, and Stage
and Help are at the foot, so the top is two rows. Every result, refusal and
second tap that was drawn where its action was taken (the strips' foot, a
Load… or Remove panel, the save column, the pedal panel, a unit's row, an
add's place, the record bar, the problem boxes) is now said in the bar: each
region hands its result or question to the zone as it draws (`actResult`,
`actAsk`), with the same buttons calling the same functions, so an answer
still goes to the strip and the rig it was asked for. A result or question
about a channel carries its chip, which shows that strip, and the strip a
question came from is marked. Which is shown is rig.js's (`activityView`,
`activitySeen`, `activityBusy`), tested pure; the zones, the sticky bar, a
question answered from it and the stage in Chromium (`test_ui_activity.py`).
About 110 assertions in twelve `test_ui_*.py` files that looked for results
where they were drawn now look in the zone for the same words and titles.
What belongs to an open editor stays in it: the pickers' own checks, the
New rig form's result, the drawer's "why", a knob's "refused:" note, the amp
card's state, a removal panel's "what goes". Not tried on a real phone or in
Safari: sticky positioning is seen in headless Chromium only. *(2026-11-26)*

**#245, the second part: the past, and changes made elsewhere.** The "+n"
list also keeps the last 20 results gone (dismissed, answered, expired,
replaced), their words and times only (`activityRemember`). And a change
another page, a pedal's switch or the CLI made is said in the bar, tagged
"elsewhere", for 15 s. The agent's log keeps no origin, so it is inferred on
the page: every write's answer carries the log entry the agent made for it,
which the page keeps by its signature (op, time, arguments:
`answerEntry`, `logSignature`), and a new entry of the kinds that change the
rig's shape (rig, save, add, remove, move, undo, amp model) whose signature
is not one of the page's is someone else's (`elsewhereSeen`). It is judged
only while none of the page's writes is in flight, so its own is never
caught between the log and the answer; knobs and bypasses are never said. A
rig file edited from elsewhere (an input, a channel added) is not in the log
and is not said. Tested pure and with two pages in Chromium. *(2026-11-26)*

**#245, PR #251's review.** Thirteen findings. (1) The page's own Undo was
said as made elsewhere: `POST /undo`'s answer carried no log entry. Every
write's answer now carries `logged`, the entries the request made, where it
does not carry them already (a middleware, `_say_logged`, fed by `_record`
through a context variable); the page reads it (`answerEntries`). (2) A
redraw of the bar dropped a focused Yes to the page's body, and a lost focus
went to Undo: the focus is put back by what it was (`actFocus`,
`actRefocus`), else kept by the zone, and only Undo's own words send it to
Undo. (3) A refusal said again took back its first place: each refusal is
an object of its own. (4) The times kept let go of what was still shown
first: now the longest unseen. (5) A start not known reset the log's
baseline: only a known, different start does. (6) A write whose answer never
came: for 10 s after, nothing new is said as elsewhere, the lesser fault.
(7) On a phone the newest question hid an older one: "2 asks" on the chip,
and every strip with one waiting marked; a strip's question is keyed by its
channel and rig. (8) A stage test could pass on nothing: it asserts the words
are there first; a knob test narrowed to the zone is page-wide again. (9) The
bar's words are one or two: "Add · Not added", "Moved", "Switched". (10) The
status line is no control on a laptop. (11) The rig's name and state are
never cut on a laptop: the tiles' second words go to their titles. (12) While
"Restart?" is asked, the result beside it drops its own Restart. (13) On a
phone a question, "+n" and Undo fit one row. Tested in Chromium, the
reviewer's two repro tests among them. Not tried on a real phone or in
Safari. *(2026-11-26)*

**A stop's SIGINT is heard however the rig was started (#236).** A process
started with SIGINT ignored (a background job of a non-interactive shell, a
script or service wrapper, and pytest started that way) passed it to every
child, since exec keeps "ignored": each child then sat through the SIGINT step
of a stop and died of the next signal, its clean exit never run. Measured here,
with the test process ignoring SIGINT: a restart through the agent's supervisor
(`test_a_restart_by_an_agent_started_with_sigint_ignored_stops_its_children_at_sigint`,
real `SHUTDOWN_STEPS`, stand-in children) took 3.12 to 3.13 s, the children
dying of SIGTERM, before; 0.12 to 0.19 s after, each dying of SIGINT. The
timing test that PR #235's review met
(`test_stopping_a_verification_sushi_does_not_wait_out_the_grace_period`, under
`python3 -c 'import signal,sys,pytest; signal.signal(signal.SIGINT, signal.SIG_IGN); ...'`)
failed at 2.56 to 2.57 s before and passes in 0.05 to 0.06 s after. Two changes.
(1) Every spawn of a child the rig stops (`rig.spawn_child`,
`supervisor._spawn`, `start_qpwgraph`, a verification's Sushi) passes
`procs.stop_signals_preexec()`: None where neither SIGINT nor SIGTERM is
ignored, so nothing runs between fork and exec (the running agent: aiohttp
handles both, and exec resets a handled signal); where one is ignored, a
`preexec_fn` that resets the two and does nothing else. Popen's
`restore_signals` does not cover them (SIGPIPE, SIGXFZ, SIGXFSZ only). The
forked supervisor, the group's leader, puts back Python's own SIGINT handler
and SIGTERM's default after its `setsid` (`rig._honour_stop_signals`). (2)
`stop_group` and `stop_recorded` do not wait out a step whose signal every
member left ignores (`procs.ignores`, `/proc/<pid>/status` `SigIgn`; zombies
ignore nothing): the next is sent at once, so a child that ignores SIGINT
itself, or one started before (1), costs nothing either; the #235 test, whose
child is a plain Popen of pytest's, passes by this. Each change was taken out
in turn and its tests failed (five without (1), three without (2)).
`group_members` moved from `supervisor.py` to `procs.py`. Tested with real
processes (`test_child_signals.py`, `test_procs.py`, `test_supervisor.py`); not
with a real Sushi, qpwgraph or Carla, nor on the rig. *(2026-11-26)*

**One recording port resolver (#217).** A take's ports were found twice: the
plan named each machine-file port as JACK sees it, off the live `pw-dump`
(`transport.jack_port`), and passed on any it could not name; then the capture
engine looked each up among its JACK client's ports by name *or by JACK alias*
(`capture.match_sources`). The two could disagree (a port the plan left as
written, found by the engine through an alias the plan never saw), and the
engine's alias match was never seen to work on the rig (the `pw-jack jack_lsp
-A` check is still to do); the plan's was, on 2026-11-06. With the panel's
listener gone (it planned before Sushi registered, which is why the plan
passed unknown ports on), the forgiving branch had no caller left. Now the
plan is the one resolver, and strict: a port the live graph does not list, one
it lists under two nodes, and a graph that cannot be read (`_live_jack_names`
raises `PlanError`) refuse the plan; the engine and `doctor`'s record check
find each named port by its JACK name alone. The recorder's status plans a
refusal again after `REPLAN_S` (5 s) with the files unchanged, since the graph
changes without them. Pinned: which port each stem of a take of a rig with a
mono and a stereo channel records from, with the amp and without
(`test_a_take_records_these_ports_for_a_mono_and_a_stereo_channel`). The
tests stand the live graph in (conftest's `GraphAsWritten`) instead of reading
the machine's. Not run on the rig. *(2026-11-26)*

**Broken, the meters, the room left and a take's stems on the page (#139,
the last of it).** The design is the canvas's own: its S9 frame ("Something
broke: what, why, and the one fix") and its S7 Record frame (a meter a stem
under the take's name, "94 GB free, about 26 h of takes", an Open on each
take), read from a copy of the canvas's frames kept from 2026-11-01; the
canvas itself is a private doc of Sonny's, and the repository had recorded
only that these were not built. **Broken is a state of the stage and the
rack, not a screen**: the canvas reached S9 through a "Health" tab the page
has no bar for, a page that jumped screens would take the player off theirs
mid-song, and a broken rig often still plays, so the master, the record bar
and Stop stay in reach. A red band held at the foot of both screens (sticky,
above the screens' bar; first drawn under the activity zone, where its
coming moved a fader under a finger, which test_ui_tabs.py's finding 1
caught), the header turned red (`R.brokenView`, `brokenRegion`): the worst fault in a word or two, how many
more, all of them and the log in its title, the log's path, and the fix:
Restart and Stop, each asked first in the activity zone and not behind the
lock, or Start again for a start that failed. Broken is Sushi not answering,
a child of this run that exited, a start or restart that failed, the amp
missing or not wired, a channel's links not made. **The meters** are the
recorder's: `recorder.Meter` takes each column's peak in the writer thread,
on the blocks it writes (`column_peaks`, folding rows in halves, five times
`abs().max(axis=0)`), never in `push`, and only for `METER_LEASE_S` (2 s)
after a read; `GET /record/levels` reads it; the page asks ten times a second
only while the stage shows a take running and is in view, and draws a bar,
a 1.5 s hold and a 3 s red at −0.1 dBFS per stem in place. No node, link or
client is added to the graph; the first idea, the visualiser's tap, carries
the master only and is a graph follower the page leases only while it
listens, so it was not used. Measured in a container, an eight-column take
pushed at a 256 quantum's pace, 20 s each: the process serving the agent and
the recorder 4.5% of a core with no page before and after, 5.0 / 5.3–5.5% with
the rack open, 5.1 / 6.6–6.8% with the stage's meters; Chromium 2.3% / 9.1–9.8%
on the stage, about 4.5 points of it the requests themselves; the writer 21 us
a 4096-frame chunk while measuring, 0.2 us not, beside a 130 us write.
**Room left**: `GET /record`'s `space` (`doctor.free_bytes`, renamed from
`_free_bytes`, of the takes folder; the recorder's `bytes_per_second`, its
channels by its rate by four bytes; `seconds_left`), "41 h left" at the bar's
foot, amber under an hour, red under ten minutes. **Takes**: `GET
/takes/{take}/{file}`, read-only, a plain take name directly in the takes
folder and a plain file directly in it, checked again once resolved
(`take_file`; `..`, encoded slashes, NUL, `_archive`, hidden files and links
out are 404, tested), `audio/wav` or text or only a download, `nosniff` and a
sandboxing CSP, refused to another site's page; on the stage's record bar and
the rack, **Takes** opens a take's stems in the browser's own audio element
with Save. **Tests**: `test_agent_record_levels.py` (the meter, the recorder's
answer, the routes, traversal) and `test_ui_broken_meters.py` (rig.js's
decisions; in Chromium, Broken from a crash, a failed start and Sushi not
answering on both screens and at 320 px, the meters from `ui_fake.Playing`
into the real recorder, the reads stopping on the rack and after Stop and the
recorder's meter disarming, the room left, a stem played in Chromium's audio
element and saved). **Not run on the rig**: no level has been read from a
live PipeWire, the recorder process has not measured on the rig laptop, and
nothing has been played from a phone's own browser. *(2026-11-26)*

**A tuner inside the rig: the spike (#58).** Whether `fmit` can give way to
an LV2 tuner on the guitar channel, read by the page. A spike,
[`tool/spikes/tuner/`](tool/spikes/tuner/README.md); no rig code changed.
Run in CI's rig image built here with the real Sushi 1.3.0, on JACK's dummy
driver at 48 kHz and a 256 period, with a 110 Hz sine and steps of 5 cents.
**Candidates**: x42's tuner (`tuna#one`/`#two`) and GxTuner (`gxtuner#tuner`)
come with packages the rig installs; neither is in `plugin-manifest.txt`.
**x42's tuner cannot be hosted**: Sushi aborts ("stack smashing detected")
as soon as it hears a note, because the plugin writes 12-byte MTS SysEx and
Sushi copies every MIDI event a plugin writes into a 4-byte array
(`to_midi_data_byte`'s loop runs to `std::max(size, 4)`; the smashed frame
held the SysEx, under gdb; the same code in 1.4.0's source). **GxTuner
works, and its reading can be read**: Sushi registers output control ports
as parameters (`Direction::OUTPUT`, not automatable), and
`get_parameter_value_in_domain` reads `FREQ` in hertz from the plugin's
buffer; 110.000 for 110 Hz, +4.99 to +5.01 cents for +5, the low E and E4
right to 0.02 cents, 0 in silence. **How fast**: the value changes 11.3
times a second however fast it is read; from a step to a reading within a
cent that stays, 83–175 ms in 120 steps (median 126–131) polled at 100 Hz,
96–201 ms by notifications; three of four earlier runs had a slowest step of
0.5–1.3 s, not explained. At 10–30 reads a second on a held connection, a read
0.6–0.9 ms (median), 0.4–1.3 points of a core in the reader and 0.2–0.7 in
Sushi; a fresh connection a read (what the agent's `Live` does) 3.4–4.5 ms
and 6.5–14.5% of a core. **Cost** (Sushi's timings, a 64-frame chunk is 1333
us): running 4.3–5.0 us a chunk, about the rig's compressor; bypassed
0.19–0.27 us, Sushi's CPU at its no-tuner level (3.5–3.7% against
3.6–3.9%); the guitar passes unchanged either way. A bypassed tuner holds
its last reading, and is right 179–191 ms after it is engaged again.
**Recommended**: GxTuner first on the guitar channel, put there by the
compiler, bypassed except while a page tunes, on a lease, read on one held
connection at about 10 Hz and served to the page as the record meters are
(#254). Not a tuning state (it would spend a switch to save nothing); a
detector on a tap is the fallback, if GxTuner cannot track a string through
the amp, which sits in front of the channel. **Not measured**: the rig, its
PipeWire and realtime scheduling (`sushi-rig top` needs PipeWire), a real
string, the amp, the agent and the page; Sushi on JACK here needed a
stand-in for ALSA's sequencer, preloaded into Sushi alone. *(2026-11-26)*

**Reload the running rig's file, offered after an edit, and move a channel
(#142).** The running rig's own file was read again only by a restart: after
Add channel, Change input or a hand edit the agent said the change "takes
effect when it restarts". `POST /rig/reload {"rig"?, "discard"?,
"restart"?}` now plays the file as it is now through the live switch into
it (`_revert_switch`, as a revert and a channel load do), nothing written:
live where `rigfile.diff` can (a parameter, a bypass, a plugin added,
removed or moved), by restart where it cannot (a channel added, removed or
moved, an input on another role, Sushi's MIDI map, the amp's model), and
with `"restart": false` a restart is `409 restarts` with `why` first.
Refused while there is unsaved live work unless `discard`
(`reload_refusal`), for a file that will not compile or whose plugins are
missing, and for another rig than the page drew. A file that is what plays
is a no-op that says so (`how: "unchanged"`). One Undo step, `act:
"reload"`: the file put back as it played and the rig switched into it,
with the rack edits that waited for the reload inside it. `GET /rig/reload`
says whether the file differs from what plays and what a reload would do;
**what plays** is the file whose compile the switch would plan nothing for,
or the bytes the agent knows play this run (a save over the file as it
played writes live values into it and leaves the running config as Sushi
loaded it, so the config alone would call every save a change). The page
reads it every three seconds: **File changed** in the status zone, and
**Reload** in the activity bar beside **Live** or **Restart?**, which an
edit's own answer offers in place of the old Restart. `POST
/rigs/<rig>/channels/<c>/move {"direction"}` swaps a channel with its
neighbour by Add channel's rules (in place, comments moving with it,
compiled first, refused for the running rig while it has unsaved changes),
with **↑** and **↓** on each strip. **Channel order is played by Sushi**:
the compiler gives each channel its track in the file's order, its engine
inputs from the first free one and its own output bus by its place, which
the patchbay wires and the recorder's stems read; the sends (each into
`master_return`) and the master (always last) do not change. So a move is
`track_order` and `track` in `rigfile.diff`, a restart, never live. Reload,
a move and their Undos are behind the lock. Found on the way: `_would_restart`
asked the Sushi link whether it can remove a track even with none to remove,
which a link that answers nothing (the rig files tests' stand-in) turned
into an `unreadable` restart; it now asks only with tracks to remove. Docs:
the agent, the web UI and building-a-rig. **Not run against a live Sushi or
on the rig**: shown against `test_agent.RigLive` with the agent's real
switch, and the UI's fake. The pedal assignment that waits for a restart
still offers Restart; the file differs from what plays then, so File
changed offers Reload beside it. *(2026-11-27)*

**What plays is recorded where it starts to play: PR #256's review (#142).**
The first build guessed what plays in the agent's memory, from its own
polls: a save made before any look, a save undone and saved again, the
second of two saves undone, and a poll landing mid-save each said File
changed wrongly or not at all, and a reload's Undo, after a hand edit no
look had seen, put back the hand-edited file the rig never played. Now
every config compiled from a rig file carries the SHA-256 and the bytes it
was compiled from (`rig.stamp_source`, `_meta.source_sha256` and
`source_text`), so whatever makes the rig play a file (`up`, a restart, any
live switch, a pedal's Program Change) records it in the same write as the
config Sushi loads, under the lock that plays it, and the state file's
config carries it across an agent restart, to the CLI and the pedals. Kept
in the config rather than beside it in the state file: the config is the
one thing every play path already writes from the very bytes it compiled,
so no path needs a step of its own to keep the two in step. A save over the
file while it was what plays, and a pedal assigned live, stamp what they
wrote inside the write's own held section, before git; their Undo stamps
back. `GET /rig/reload` only compares hashes, compiling just to say Live
or Restart?, cached by the file, the configs, the machine file's contents,
the plugins and amp models there are and the port table (it was the
machine file's path), and takes the amp's last wiring look as /health does
(it forced a `pw-link -l` per poll while the amp was unwired). A reload's
Undo puts back the recorded bytes, folding only rack edits made since the
file last was what plays, and says it cannot be undone past a save or a
pedal over an unplayed edit, whose writing it would otherwise lose. On the
page, an edit's Reload goes once the file is what plays again or on Undo,
and a Yes given after the lock came on says Locked. Each repro is a test
(`test_agent_reload.py`, `test_agent_midi_assign.py`, `test_ui_reload.py`).
Not run on the rig. *(2026-11-27)*

**C is Next and D is Mute all: the pedals' fixed jobs (#224, PR 1 of the
setlists).** Agreed with the owner on 2026-11-28: A and B lose their jobs
and are a rig's to assign like any switch; C's default job is Next and D's
is Mute all, both in the machine file (`job: next`, with `next-rig` kept as
an alias, and `job: mute-all`), both reassignable. A rig's map that takes C
or D is allowed: the listener leaves that switch's job out on that rig
(`midi_listener.job_bindings`), and `GET /midi`'s `jobs_lost`
(`machine.jobs_lost`) says what the board is then without, which PEDALS
shows: "on this rig no pedal moves on", "…no pedal mutes". Before, a typed
control with a job could not be assigned by a rig at all (`compile_midi`
refused it, `rigfile.takes` gave it nothing, the page never offered it).
**Next** steps through `config/rigs/` as before and now goes round from the
last rig to the first; the agent's `_next_order` is the one place the order
is chosen, which the playing setlist takes over in PR 2. **Old machine
files keep working as written**: A's `previous-rig` steps back (stopping at
the first, as it did), B's `next-rig` is `next`; nothing is moved onto C
and D behind the file's back, since a board that changed its behaviour by
itself mid-set is worse than one that needs its file edited.
`machines/example.yaml` and the laptop's file now say the new plan.
**Mute all is the master track's own mute.** Sushi 1.3.0 applies a track's
mute after its plugins, which on a channel missed the send (#210) and on the
master is exactly what the monitors get; each stem is its own track's
output, upstream of the master, so takes keep recording every channel (the
take's `master.wav`, what reached the monitors, is silent while muted). It is
a switch apart from a channel's mute (the send bypassed), so a channel muted
on its own stays muted after Unmute. Measured on a running Sushi 1.3.0 in
CI's rig image with jackd2 (`tool/spikes/master_mute/`, the rig's own
compiled guitar_vocal, sines into both inputs, all six outputs recorded,
each change by the agent's own gRPC calls): Mute all took the master to
digital silence with both stems unchanged to a tenth of a dB, a vocal muted
alone stayed 60 dB and more down through Mute all and Unmute, and a config
with the master's mute in its `initial_state` started silent. `POST
/rig/mute {"muted"}` and D's press (a toggle, from what Sushi holds) share
`Agent._mute_all`; not logged, so not an Undo step; not behind the page's
lock. **Held in the state file** (`muted`): a live switch never plans the
master's mute (`rigfile.diff`), a switch by restart and a restart pass `up
--muted` (`rig.restart_arguments`, `agent.switch_steps`), which loads the
config with the master already muted (`rigfile.muted_master`), so a restart
never comes back loud; `down` ends it with the run. (A first version also
refused the master's mute through `POST /live/parameter`; existing tests
batch it as an ordinary parameter, so that refusal was taken out: the page
never sends it.) **The page**: PEDALS says C "Next" and D "Mute all", each
marked default, and offers both in a badge's select ("C · Next"); while muted, both screens show a red MUTED band with
the pedal's disc and a one-tap Unmute, a red dot and "Muted" in the status,
MASTER reading "Muted" with its fader greyed, a red rule under the head and
"Muted" in the activity zone, after the canvas's `10-stage-muted`; the
page's own Mute all is beside the master on the rack and beside the Lock on
the stage, where on a phone the master's fader needs the row. The tests
that pinned A and B stepping rigs (in `test_machine`, `test_midi_listener`,
`test_rigfile`, `test_agent_midi`, `test_agent_midi_assign` and the fake
board of `ui_fake.py` the Chromium pedal tests use) now pin C's Next and
D's Mute all, and Next going round where a step past the last rig was
refused. **PR #258's review**: what the page shows as muted is Sushi's own
master mute (`GET /live`), the state file's word only where Sushi could not
be read, so a mute the file missed still shows, with Unmute; a switch and
every restart wait for a live change in flight before reading the state
file, so a mute landing as one starts is not lost to it; the agent's held
record of its rig keeps Mute all for a restart without a state file; a
muted start is read back and its mute set and said if it did not apply;
`verify` compares the master's mute with the config again, or with the
state file's `muted` where given; `jobs_lost` is read from the compiled
config that plays, as the listener's bindings are; and PEDALS says
**Taken** and "C · Next", the sentences in titles. **Not tried on the real
FBV or heard through the monitors**; the agent and page against fakes
only. *(2026-11-28)*

**The rig box: Stop, New rig, Save, Save as and Revert at the top of RIGS
(#257).** The owner's words: "At the moment, I have to scroll to save rigs
and things. I would like stop rig, new rig, save, save as and revert to all
be together at the top of the rigs section in a smaller box." Before it,
the rack's right column was RIGS's list, then a full-width Stop and a New
rig… link (72 px tall: it carried the New rig screen's own class, `.new-rig`,
and its padding), then a SAVE heading over a full-width Save, then Save as…
and Revert…, all 48 px. Measured in Chromium against `ui_fake` with twelve
rigs, a rig up and one unsaved change, the tops were Stop 790, New rig 846,
Save 1023, Save as and Revert 1079 px, at both 1440 by 900 and 1280 by 800:
only Stop was in view, and only at 900. **Now** RIGS is the column's head
alone (room for #224's "Rigs | Setlists" switch), then one bordered box:
Start or Switch, Stop and New rig… in a row, Save (with its count), Save
as… and Revert… in the next, the last save's time and "About saving" under
them, and Save as's form and Revert's list opening inside it; the list of
rigs under the box. On a laptop the buttons are 34 px at 13 px and a rig's
row 36 px; the same measurement puts Stop and New rig at 171 px and Save,
Save as and Revert at 211 px (bottoms 205 and 245) at both sizes, the
column 979 px tall where it was 1370. The SAVE heading went: nothing hung
off it but the heading (the unsaved count was already on Save, and stays
there). Labels are a word or two, the rest in `title`: Stop, Start and
Switch show one word on the rack (`rigPicker`'s `short`), Save shows "Save"
(`saveView`'s `short`), and each button's accessible name is still its
whole label ("Stop electric_board", "Save to electric_board, 1 unsaved
change"), so a screen reader, and the tests that click by name, are
unchanged. Save as… and Revert… keep their ellipses, as Load… and New rig…
do: each opens something first. Behaviour is unchanged: the same functions,
Stop's second tap asked as **Stop?** in the activity zone, results through
`actResult`/`actAsk`, and none of the five behind the lock on the rack. At
phone width (rack at 320 and 390) the box is the same two rows, wrapping,
each button and rig row its full 48 px, nothing wider than the screen; the
box is above the list there too, the one change to the phone's rack. The
stage is untouched: its dropdown path in `rigsRegion` is as it was, its
Start and Stop say the whole label. `test_ui_rig_box.py` pins the order,
the five in view at both laptop sizes without scrolling the page or the
column, the phone widths, and each of the five (and Start and Switch)
working while locked. Two older assertions that had gone vacuous with the
SAVE column (`aside.changes .change`, `.changes-list button`) now look in
the rig box. The guide's `start-a-rig.png` and `save-and-revert.png` were
taken again (`guide_shots.py`); `rack.png` was not, since the shorter
column brings the takes folder's temporary path into its view. Not tried
on the rig's own browser or a real phone. *(2026-11-28)*

**Setlists in the agent: C steps through the songs (#224, PR 2 of the
setlists).** Scenes were cut by the owner on 28 Nov; setlists are what
remains, and this part is the agent's, with no page beyond a field in
`/health`. **The file** is `config/setlists/<name>.yaml`
([setlist-file.md](docs/reference/setlist-file.md), `setlist.py`): `kind:
setlist`, `schema_version: 1`, and `songs`, each `rig` (a rig's file name in
`config/rigs/`, by the rig bin's plain-name rule) and an optional `name` for
the stage, the rig's name otherwise; the same rig may come more than once,
and nothing else is in it. Refused with every problem, in the rig file's
words. A song whose rig is gone is `missing`, never refused: a setlist
outlives its rigs. **The playing setlist** is the state file's `setlist:
{name, song}`, carried as `muted` is: a live switch spreads the state
(`switched_state`, `saved_as_state`), a switch by restart and a restart pass
`up --setlist NAME --song N` (`rig.restart_arguments`, `switch_steps`,
`lifecycle_arguments`, `parse_lifecycle`, `Launch`, `state_record`), the
supervisor's held record keeps it (`keep_setlist`), `describe_rig` and
`status` say it, and `down` ends it. **C with a setlist playing** goes to
the next song whose rig is there, round from the last to the first, by
`_song_change`, which takes the lifecycle lock (`busy: "song change"`),
reads the state file once it is held, and switches by `_switch_held`, told
the song so the state file names rig and song in one write (live: with the
next rig's config; by restart: the `up`'s arguments; a failed restart's
fallback brings the previous rig back at the song it was on). `_next_order`
stays the rigs' order while none plays; the press is handed to the songs
before it is asked. **A song on the rig already up switches nothing**: the
state file moves to the song, so the sound does not stop and live work is
kept; a switch into the same rig would have put every knob back to the file
and ended the live Undo steps, for no change of sound. Every song missing is
refused, naming the rigs. **Routes**: `GET /setlists`, `GET
/setlists/<name>` (songs with `missing`), `POST /setlists/new`,
`/<name>/songs` (the whole list), `/<name>/rename`, `/<name>/delete` (a
copy kept in `config/setlists/.deleted/`, refused for the playing setlist),
and `POST /rig/setlist/play {"setlist", "song"?}` (the first song there
when none is given), `/next`, `/back` (stops at the first, no wrap, and an
older file's `previous-rig` does it while a setlist plays), `/song
{"song"}` and `/leave` (no switch). `/health`'s `rig.setlist`, only while one
plays: the song's index, the count, the current song's title and rig,
`on_song`, and `next` (where C goes). **A switch from the picker, a Program
Change or a revert keeps following the setlist** at the song it was on, so C
goes on to the song after; `on_song` is false meanwhile. **Edits** take the
lifecycle lock as rig file edits do, and are one Undo step each (a new kind,
`setlist`: the bytes before of every file touched, put back while each is as
the edit left it); the agent holds no lock of the page's, as for every edit.
When an edit moves or removes the playing setlist's current song it follows
its entry, matched by rig and name, the k-th alike before to the k-th
after; removed, the song that followed it is current (the last when none
did) with no switch; emptied, the setlist stops; or the body's `song` says
which. A rename of the playing setlist moves the state with it, and its Undo
moves it back. **Deleting a rig** names the setlists that use it (`setlists`,
and the `note`) and is not refused. Song changes are not Undo steps and not
edits: the switch's own `op: "rig"` entry is logged as every switch's is,
with `setlist` and `song`, which ends the live steps as a switch does.
Expectations changed: `test_agent_cross_site`'s reviewed GET routes gain
`/setlists` and `/setlists/x`. Tested against the fake Sushi, the fake ports
and a runner that writes the state file as `up` does
(`test_agent_setlists.py`; Mute all held across a song change by restart and
live), the supervisor's real restart with fake children
(`test_supervisor.py`), and the format and stepping on their own
(`test_setlist.py`). **Not run against a live Sushi or on the rig**, and no
FBV press has stepped a song. *(2026-11-28)*

**Setlists in the agent, PR #260's review (#224).** Three faults, each now a
test. **An edit in place of the playing song was a removal**: `follow`
matched songs by rig and name, so retitling the current song, or putting it
on another rig, moved current to the song after and C skipped one. A current
song with no match whose place in the new list holds a song nothing matched is
now `edited`, and stays current; on another rig nothing switches, the band
says `on_song: false`, and C goes on to the song after. **Undo did not put
the current song back**: [A, B, C] with B current, saved as [A, C], left C
current; the Undo restored the list and kept C, so C's next press went round
to A. The history now keeps the edit's move (`was`, and the song it left, or
that it stopped the setlist), and an Undo with the state still there puts
`was` back; a setlist an edit emptied plays again at `was` unless another was
played since; a current song moved by a song change since follows its entry,
as before. **A bad setlist name**: `up --setlist gig.yaml` was followed, and
every press of C refused `gone`; a name in the state file that is not plain
made every switch by restart raise in `switch_steps` after finishing a take
and stopping the pedals (a 500); and `.foo.yaml` was listed as `.foo`. Now the
CLI (`--direct` and through the agent alike, which also refuses `--song`
without `--setlist`, once dropped on the way to the agent) and `POST /rig/up`
refuse a setlist that is not there, `prepare_launch` and `parse_lifecycle` a
name that is not plain, `names()` skips one, and the state file's record that
is not one is no setlist (`setlist.playing`): a switch drops it, said on
stderr and as `setlist_dropped`, before it touches a take or the pedals. Also:
a song on the rig already up says what it plays (`kept_live_edits`,
`file_changed`, in the answer and the band); the page's Lock holds a setlist
edit's Undo (`UNDO_LOCKED_ACTS`); at most 500 songs; the band's parse kept
until the file changes; the supervisor's record kept on the loop, as
`keep_muted` is; and a note that C deciding song or rig outside the lock is
benign (the press is said either way). Expectations changed: none beyond the
first build's own tests (`follow`'s "the one that followed, moved" case, a
song moved in place, is now an edit; the band carries the two new fields).
Not run against a live Sushi or on the rig. *(2026-11-28)*

**A pedal blend from the page (#222, its first slice).** A channel strip's
pedal panel has a **Blend** row under On/off and Volume, where two or more
channels play: the expression control and the other channel (never the
master), sent as `blend: [this, other]`, this channel at the heel and the
other at the toe (said in the row's `title`); **Swap** sends it turned
round, and **none** takes it off. Seen from either strip: both badges name
the control, both panels have the row filled in, both faders say "driven
by". A blend whose other channel or control changes keeps each channel at
its end, so a control changed is the same target and the old one comes off
it. The agent's route already took a blend, and its Undo was the file's
like any assignment's; one thing was wrong for a swap: `with_assignment`
called it a move, so the page said the pedal "came off blend board, vocal",
which it had not. It is now `change.swapped`, `moved` None, and the page says
"Heel and toe swapped". One driver per channel stays the compiler's to
refuse; the page says it ahead only in an option's `title` ("(has Volume)")
and says the refusal as "vocal already driven". Tested in rig.js on its own,
in Chromium against the real agent over `ui_fake` (assign, both strips,
Swap, none, locked, a second driver refused, Save & assign, the one Undo,
phone width: `test_ui_pedal_blend.py`), and in the agent's tests (swapped,
each step undone, a blend moved from a volume, given to another control,
the second driver refused, Swap and its Undo live against the stand-in for
Sushi's mappings). Expectations changed: none. Not run against a live Sushi
or on the rig; a rig of three or more channels only in rig.js. Tied,
Opposite and heel/toe cuffs on the knob are the rest of #222.
*(2026-11-29)*

**The blend's review (PR #264).** A blend's pair is now the same target in
either order for `replaced` (`rigedit.same_target`): the wah on [vocal,
board] takes the pedal off [board, vocal], where it was refused as two
drivers while the same order was a replace; it drives the same two volumes,
and the swap's detection already read the pair that way. Also: a blend to a
new channel by the same control says "now blends board and keys", not "came
off"; a blend's other channel not playing yet is shown as the file says,
"(not playing)"; another blend's channel is hinted "(already driven)", as
the refusal says it. Expectations changed: the "a second blend" case of
`test_one_driver_per_channel_refuses_a_second_driver_beside_a_blend` is now
[vocal, keys] (the reversed pair is a replace, its own test), and the own
channel's words in the row's title are "vocal (has Volume): …".
*(2026-11-29)*

**The running mute test failed on the recording's lost chunks, not a leak;
and a git timeout test raced its own write (CI on adc37bc, 0e9009c, 7ec9f5a
and PR #263).** (1) `test_on_a_running_sushi_a_bypassed_send_sends_nothing_and_the_stem_plays_on`
failed `stem_side_extras` in three of the four slow runs: one to three
blocks, scattered through copy runs, where the stem's side was not at the
copy blocks' median level within 1e-4. **Not #258**: nothing the test runs
changed between 55d0cfb and adc37bc (its config is its own, Sushi's
internal plugins only; `live.py`, `signals.py`, `render.py`, conftest, the
test file and `ci/Dockerfile` are untouched), the same check failed CI on
PR #249 before it (an Intel 8573C runner), and here (Sushi 1.3.0's
AppImage in CI's image with jackd2, dummy frontend, a 4-core Xeon) it
failed 2 runs of 20 on 55d0cfb, 1 of 20 on adc37bc and 1 of 20 on 7ec9f5a.
The three master failures and PR #263's ran on AMD EPYC 9V74 runners;
0e9009c's, which passed this test, on a 7763; PR #264's passed twice. **What
the flagged blocks are**, in the local failures: copy blocks, the send's
side equal to the stem's to the bit, with the 440 Hz sine spliced once at a
multiple of 64 frames into the file, its phase moved by a whole number of
64-frame chunks (7, 35 and 24 of them, modulo the 75 that make the block)
and its peak unchanged. A 100 ms block holds a whole number of the sine's
1200-frame repeat, so its level is the same to the last bit until a splice,
which moves it by 1.1e-4 to 9e-4. Two wav_writers on one master lost
different numbers of chunks at the same moment, so it is the writer
dropping chunks when its worker falls behind (as #243 read in Sushi's
source), from both sides at once: not the stem's source, its level, or a
leak. **The check** is now chunk by chunk against the tone the channel
plays: every 64-frame chunk of the stem's side in a copy, mute or ramp
block must be a 440 Hz sine of peak 0.5 and nothing else, to `EXACT`
(1e-6), at whatever phase it has. Not a weakening: a chunk loss is no
longer seen (it is the recorder's, not the mute's), but the stem is now
held to the source's own level rather than the run's median, and to its
shape; in 162 recordings the worst chunk was 9e-8 from the tone. The
made-up case's leak 60 dB down still fails in its three blocks; added
there, a lost-chunk splice that passes and a stem 0.01 dB quiet that fails.
On every one of the 162 recordings, the stem's copy added 60 dB down during
the mute failed every muted block, and white noise 100 dB down in one
muted block failed that block. (2) `test_a_git_that_does_not_answer_leaves_the_sources_git_not_known`
504'd once (0e9009c): it held git for 5 s against `SAVE_TIMEOUT` 0.5 s, and
the load's real compile and write (0.25 s here) are held to the same
budget, so on a loaded runner the write ran out of it. Here, with six busy
loops beside it, it failed the same way 2 runs in 10. Git is now held until
the agent has answered (`calls`' `answered`), so it cannot answer in time
whatever the budget, and the budget is 2 s; let go, it answers a state, so
an agent that waited for it fails (seen: with the budget past the 30 s
backstop both tests fail rather than hang). The old stub answered `None`,
so an agent that never timed out would have passed it. The same shape in
`test_agent_rigfiles.py` (1 s against 5 s) is changed alike. Expectations
changed: its `library_note` says 2s, not 1s; the load's test now also holds
that git was asked of the source first and that the written file's git is
not known. **After**, in the container: the running test passed 10 of 10 a
side, 25 of 25 a side more, and 10 of 10 a side beside three busy loops; 2
of those 90 recordings had a chunk loss the old check fails. The two git
tests passed 10 of 10 each, and 10 of 10 each beside six busy loops (the
load's, before: 8 of 10). **Not established:** why the writer falls behind
more on some runners; the CI recordings themselves were not seen, only
their failure lines, which match. *(2026-11-29)*

**Dismissing a problem on the page (#261).** The owner: "Is there a way I
can get rid of an error message on the bottom bar once it appears? e.g. the
'Tuner exited' error." The bottom bar on a laptop is Broken's band (#139),
held at the foot; the status zone's box says the same at the top ("The tuner
(fmit) exited"). Each problem box (rack, stage, New rig) and the band now
has an ×, "Dismiss <title>", its title "Hide this until it happens again",
that hides it in this browser: kept in `localStorage`
(`sushi-rig.dismissed`, every read and write in a try), seen by other tabs,
not behind the lock, and no agent route, since hiding a message changes
nothing on the rig. **The key** is the problem's title, reason and `at`
(`R.problemKey`), so a crash again (a new `at`) or a warning that changes
shows again, and a standing warning with no `at` stays hidden while its
reason is the same; the band's faults carry the key of the box that says
them, so one × hides both. **Forgetting**: a key whose problem has cleared is
dropped (`R.keepDismissed`), but only once the read it came from is in (the
agent answering and not busy, the reload read for the running rig, the
profiles), else a page just loaded would forget what it had not yet read;
at most 200 kept. **Broken stays said**: a dismissal hides the band, never
the broken state. The header keeps its red (`.is-broken`, from the whole
`brokenView`), and with every fault the band would say hidden the status
zone shows **Show N hidden** (its title names them), which brings the band
and its Restart back: the band is the fix, and a stray tap on a stage must
not take it away for good. With nothing broken, every box dismissed leaves
the zone empty. Expectations changed: two of `test_ui_broken_meters.py`'s
lists of the band's buttons are now of its fix (`.broken-acts`), with the ×
asserted beside them by name. Tested in Chromium against the fake rig
(`test_ui_dismiss.py`: dismiss, a reload, a new `at`, locked, the stage at
390 px, storage refused, two tabs) and the key and the clearing in
`rig.js` on their own. Not run on the rig or on a real phone. *(2026-11-29)*

**Dismissing a problem, PR #263's review (#261).** Two faults, each now a
test. **A dismissed "Sushi unreachable" could come back**: it is read from
`GET /live`, but its dismissal was filed under /health's source, so a page
whose /health was in and /live not yet could forget it; it now has a source
of its own, `live`, settled only once /live has been read for the run
/health shows (`state.liveRun`). **Its key was its words**, and they are not
steady: elkpy's text for a Sushi gone is gRPC's, the agent's outage record
lets its message follow, and a refusal's words may carry what changed; the
key is now the failure's status (503, 504, 502) and the run
(`R.unreachableKey`), so a dismissal holds for the outage and the next one
is said. A browser test with words that change on every read failed with
the old key. Every other fault was checked against its source: the band's
other faults and every status-zone box are /health's, File changed the
reload's, and the profiles' and plugins' problems the page's own, each
already settled only once its read is in. Expectations changed: none. Not
run on the rig. *(2026-11-29)*

**Dismissing a failed read's Last error (#261, PR #263's review).** During
an outage the agent writes GET /live's failure into `last_error` on every
failed read, with a new `at` and (but for an outage it already holds, whose
start stays) new words, so the status zone's "Last error (GET /live)" box,
dismissed, was back a second later. A `last_error` of kind `live` and a GET
is now keyed, while /live is not answering, by its command, the kind of
failure (`liveReadClass`, from the start of the agent's words: Sushi gone,
not answering in time, failed) and the run (`R.liveReadKey`), from /live's
source; Broken's "Sushi unreachable" has the same key (`unreachableKey`, by
the answer's status), so one × hides both. Once /live answers that key is
not current and is forgotten, so the next outage is said again; the record
the agent keeps after it (all but an outage's, until a live change works) is
keyed by its words and `at` again, and the dismissal is carried to it
(`carryLiveRead`), so the box does not come back when Sushi does.
Expectations changed: the previous Sushi-unreachable browser test expected
nothing kept once Sushi answered; it now expects the carried record's key,
from /health, and no /live key. A browser test with words and `at` new on
every read failed with the old key. Not run on the rig. *(2026-11-29)*

**Pedal jobs always win over a rig's own assignment (#266).** The owner tried
#224 on the real FBV on 29 Nov: C and D worked "apart from when they were
already assigned", which is how #224 built it (a rig's map that took C or D
won on that rig, and PEDALS said **Taken**). Decided: **jobs always win**. A
switch with a job (the machine file's `job:`: C Next, D Mute all, and an older
file's A `previous-rig` and B `next-rig` alike) does it on every rig, and only
the machine file changes or removes it. **The compiler**: a rig file's line on
such a switch is left out (`rigfile.ignored_controls`), not refused, so an old
rig file still compiles and plays; the warning names the rig, the control, its
job and the line ("C is Next on every rig (its job in the machine file), so
this rig's `{control: c, bypass: lead/drive}` is not used: …"), is kept in the
compiled config's `_meta.midi_ignored` and is the first of `prepare_rig`'s
warnings, so `up` prints it, the agent returns it with a start or a restart,
and /health keeps it with the run's. `rigfile.takes` is empty for a switch with
a job. **The listener** binds every job whatever the map says, and drops a
running config's own binding of a job switch (one compiled before this).
**The agent**: `POST /rig/midi/assign` refuses a switch with a job, `409 job`,
naming the machine file; `none` on one is never refused, which is the Drop.
**`jobs_lost` is removed** (`machine.jobs_lost`, `JOB_LOST`,
`Agent._jobs_lost`, `GET /midi`'s key), not reduced: a job is never lost now.
In its place `GET /midi` has `ignored`, the running rig file's lines on a
switch with a job (`{control, job, line, warning}`), read from the file since
that is what Drop changes. **The page**: a switch with a job is shown disabled
in a pedal panel's selects ("C · Next", the reason in the option's `title`);
PEDALS marks C and D **every rig** (no longer **default**), never says
**Taken**, and where the running rig's file has a line on one says **Not
used** (the line in its `title`) with a one-tap **Drop**: POST
/rig/midi/assign with `none`, behind the lock, one Undo step, said in the
activity zone. Such a line is not an assignment on the page (no badge, no
select shows it). Docs: midi.md, machine-file.md, rig-file.md, web-ui.md,
agent.md, the guide's playing-live.md, and both committed machine files'
comments. **Tests changed** (a deliberate change of behaviour the owner chose,
not a weakening): `test_rigfile` (the FBV fixture's latching switch is B;
the switch-behaviour tests use A and B; `test_a_switch_with_a_job_may_be_taken_by_a_rigs_map`
is now `test_a_rigs_line_on_a_switch_with_a_job_is_not_compiled_and_said`;
the kind refusals use A and B; `test_what_each_control_may_take` pins C and D
taking nothing); `test_midi_listener`
(`test_a_control_the_rigs_map_takes_loses_its_job_on_that_rig` removed, with
`job_bindings`' `taken`; `..._takes_cs_job_when_it_binds_c` is now
`..._c_keeps_its_job_on_a_rig_that_maps_it`; the real FBV's replay has C and D
do their jobs on a rig that maps every control); `test_machine` (the
`jobs_lost` test is now one of `JOB_WORDS`); `test_mute_all` (D's map
binding now loses to Mute all; the `jobs_lost` test is now one of `ignored`);
`test_agent_midi` (`PedalboardWorld` drops a job switch's own binding, the
latching mute is on B, GET /midi's C takes nothing and lists the line);
`test_agent_midi_assign`, `test_agent_undo` and `test_ui_undo` assign A and B
where they assigned C and D; `test_ui_midi_assign` (C and D disabled; the
"Taken" test is now one of "Not used" and Drop) and `test_ui_mute_all`
("every rig"; the "Taken" Chromium test is now Not used, Drop and its Undo;
the select test checks C and D disabled with their reason). **Added**: the
warning in `prepare_rig` (`test_rig`), the compiled `_meta` and a line that
binds what a switch cannot take (`test_rigfile`), the listener and the real
compile leaving C its job (`test_midi_listener`), the `job` refusal, a running
rig whose file maps C, and Drop with its Undo (`test_agent_midi_assign`), and
Not used and Drop at phone width (`test_ui_mute_all`). **Not tried on the real
FBV**, and nothing heard: the agent and the page against fakes only.
*(2026-11-29)*

**A job wins over a rig's map: PR #268's review (#266).** Two gaps, both a
stale line on a job switch still acting as a pedal. **What a map names is
now checked where it is compiled, not when the file is read**: the target,
bound-twice and one-driver checks moved from `check_rig` (which runs with no
machine file, so cannot know which lines a job wins over) to
`rigfile.map_problems`, run by `compile_midi` against the controller and
skipping the job switches' lines. A line on C naming a plugin or channel the
rig lacks, the master's volume, a second driver of a volume, or C twice no
longer refuses the rig: it loads, plays, restarts and switches, C is Next,
and GET /midi lists the line for Drop. Every path that plays a rig or writes
one from the page compiles against the controller, so a used line is refused
as before; what changed is that `parse_rig` alone (a routing-only compile, a
read of the file) no longer refuses for a map's targets. **The line drives
no volume**: `blended_channels`, `blend_controls`, `fold_state`, a save, the
rig's channels for the page, a channel's removal (`rigedit.midi_naming`) and
load (`channelcopy.midi_after_load`) leave the job switches' lines out
(`rigfile.map_jobs`, from the run's machine file), so a fader no longer says
"driven by c", a save writes the level, a real pedal on that volume is
assigned, and removing a channel the line names is not refused for it. `none`
takes out each of a control's lines. **The agent tests of a job winning go
through the real `plan_for`** (`test_agent_midi.real_plan_agent`), and
`PedalboardWorld` refuses a binding on a job switch, so the rule is no longer
re-implemented in a fake: a press of C on a rig whose file and config map C
switches the rig and toggles nothing; D on one that binds D mutes all. **The
page**: the stale line is said on a line of its own under the switch's row,
"Old line" + Drop (the line in its title), as "Not used" beside "Next" read
as Next not being used; a Drop refused for unsaved work offers **Save &
drop**; GET /midi sends each line already in flow style (`said`). Cleanups:
`pedal_name`, `flow`, `job_controls` in rigfile; `ignored_controls` once per
compile; GET /midi's machine read once. Tests changed: the map-target cases
of `test_a_midi_map_that_names_what_the_rig_lacks...` (now `..._is_refused_where_it_compiles`),
`test_a_pedal_on_the_masters_volume_is_refused_naming_the_cap`,
`test_two_controls_on_one_channels_volume_are_refused` and
`test_limiter.test_a_midi_map_cannot_reach_the_limiter` assert the refusal
at `compile_midi`, where it now is; `test_ui_channel_remove`'s mapped rig uses
B and A; the Drop UI tests say "Old line". Added: each of the review's five
stale lines (the rig plays and restarts, C is Next, Drop), a stale volume
line driving nothing, channel removal and load, a C press end to end, D end
to end, a job refused with `controller`, an old file's A and B refused,
Drop refused while busy, Save & drop. **Not tried on the real FBV.**
*(2026-11-29)*

**A blend is an equal-power crossfade, served by the agent (#267).** The
owner, trying a blend (PR #264): "the toe position mutes one channel but the
midpoint on the pedal still has the quieter channel muted". A blend compiled
to two Sushi `cc_mappings` on the sends' `gain`, each a straight line in the
send's normalised domain, which is linear in dB from -120 to +24: the
channel fading out was 60 dB down half way along. The volume pedal had had
the same fault (#191's 40 dB floor and heel snap); blend never got a fix.
**Decided by the owner: equal power**, x = CC/127: the heel channel at its
level + 20·log10(cos(x·π/2)), the toe channel at its level +
20·log10(sin(x·π/2)), both 3 dB down at the middle, each silent at its far
end. A cc_mapping cannot draw that, so **`compile_midi` writes a blend into
`_midi_agent`** (`{control, cc, channel, blend, sends, levels, curve, heel,
toe}`: the pair as written, their sends, their levels as normalised gain,
the curve and its ends) **and no cc_mapping**. The curve and its ends are in
one place (`midi_listener.BLEND_CURVE`, `BLEND_HEEL` 0, `BLEND_TOE` 127,
`blend_gains`) for the heel and toe cuffs (#222) to feed. **Silence** is the
send's gain at its minimum, 0.0, as the volume's heel snap sets it; a blend
never touches the send's bypass, which is a mute's. **The agent serves it**
on the port it already reads: `dispatch` makes every CC on the blend's
control a `Blend`, and the agent's pedal task (the volume snap's task,
generalised: `_midi_snap`) sets both sends' `gain` for the pedal's latest
value, the heel channel's send first, always, both sent back to back
(`Live.set_parameters`, `live.set_live_parameters`: ids looked up once a
connection, confirmations polled every 1 ms; `set_parameter` twice where a
connection lacks it). **Coalesced**: values that come while it sets are not
queued; when Sushi has answered it sets the latest, once. **The connection is
kept** `MIDI_PEDAL_LINGER` (1 s) after the last value, then closed; a stop
wakes and ends it. Everything that reads blends still does:
`blended_channels`, `blend_controls` (with #266's `ignore`), `fold_state`
never saving a blended channel's gain, "driven by", the one-driver check,
Undo, Swap and the assign route (a blend is now the agent's bindings alone,
so it is **live with no restart**, and no longer refused for unsaved work);
`assignment_not_live` checks both sends are on the running rig. **A rig
compiled before this** keeps its blend as Sushi's old mappings, and nothing
of it in `_midi_agent`: chosen to leave it playing as it was, alone, until a
restart (the listener serves no blend for it, the pedal stays linked to
Sushi), and `map_behind` says `curve: true` with `midi` and `restart`, so
PEDALS says **New blend curve** and offers Restart. **Without the agent a
blend does nothing** now, as a mute and a bypass: said in midi.md, rig-file.md,
v1-workflow.md and the guide. **Measured** (tool/spikes/blend_curve/, the
real agent and elkpy against a stand-in Sushi gRPC server with a 256-frame
period model, **not a real Sushi**: the CI image needs the Sushi AppImage
from elk-audio/sushi, which this session could not fetch, so the old
mapping's latency is not measured at all): CC to both gains 6.1 to 6.7 ms
median (p95 under 9.4) on a held connection, about 15 ms on a new one, the
two sends 0.2 ms apart; every value set up to 100 CCs a second, about 185
pairs a second past that with no backlog, the last CC's value landing 4 to
11 ms after it; the sequential fallback (a 20 ms confirmation poll) held to
21 to 25 pairs a second, which is why the sets go together. **Tests
changed**: `test_rigfile` (the blend's mapping test is now
`test_a_blend_is_the_agents_crossfade_and_not_a_cc_mapping`; the routing
test and the agent-bindings test expect the blend's binding and no
cc_mappings; the slow Sushi-load test maps a volume, since a blend no longer
puts a mapping on a send); `test_rig` (the compiled config carries the
blend's binding); `test_agent_channel_remove` (a blend dropped with its
channel is now live, `..._dropped_live`); `test_agent_midi_assign` (the
ranges-only live test uses a volume whose level moved; a blend's Swap and
Undo are live through the agent's bindings, asking nothing of Sushi; the
exact `behind` dicts gain `curve`); `test_ui_pedal_blend` (a blend with
unsaved work now plays at once, `..._plays_at_once_and_asks_for_no_save`).
**Added**: the curve, pure (-3 dB ±0.1 at the middle, full level at each
channel's end, silent at the far one, monotonic, its ends as parameters),
the binding's parse and refusals and `dispatch` (`test_midi_listener`), the
real compile through `plan_for` for a new and an old config; the agent end
to end with the fake Sushi: a pedal move sets both sends heel first, a burst
coalesced, the connection kept and let go, the sets together, a busy wait
(`test_agent_midi`); `map_behind`'s `curve`, /midi on an old config and its
restart, a blend's sends on the running rig (`test_agent_midi_assign`);
`set_live_parameters` (`test_live_set`); the page's note
(`test_ui_midi_assign`). **Not run on a real Sushi or the rig**, and nothing
heard: the crossfade's evenness, its latency against the old mapping, and
`set_live_parameters` on Sushi 1.3.0. *(2026-11-30)*

**The blend's review (PR #269, #267).** Eight findings. **The pedal's
travel**: a blend's heel and toe are now the machine file's typed `range`,
as a volume's heel is (0 and 127 for an untyped control), and a value below
the heel is the heel end: on the owner's FBV (`range: [20, 127]`, the heel
resting at 8 to 13) the toe channel was 12 to 20 dB down at rest, heard; it
is silent there now. The machine file is unchanged. **A value lost while
the connection closed** (reproduced): the pedal task checked for a new
value and returned inside its connection, whose close awaits Sushi; a value
arriving then found the task still running and was dropped. The task looks
once more after the close, with no await before it ends, and goes on with a
new connection, as the heel snap's loop did before the blend shared it. The
pedal's message count is the agent's own now, so a re-plan that forgets a
pedal's value cannot bring back a count a waiting task has seen. **After a
busy wait** the task carries on with the newest action (a Swap applied live)
rather than drop it; **a stop mid-set** ends the linger at once. **"New blend
curve"** only for the old blend's exact shape (one CC, falling on one
blended send and rising on the other), not a volume's mapping. **A blended
channel's level moved in the file** says **Ranges changed** with Restart
again, and so does a pedal's `range:` moved in the machine file
(`map_behind`'s `ranges`, `blend_scale_only`). Docs: a live assignment
moves an old rig onto the curve too, and after upgrading the
agent must be restarted (an older one refuses the `blend` binding and turns
every pedal off). **A slow test on a real Sushi** (`test_blend_sushi.py`):
the compiled blend through the real agent and `set_live_parameters`, both
sends read back at the curve's values, timings said in a warning for CI's
log, nothing asserted of them; run here only against the spike's stand-in,
since no Sushi could be fetched. Tests added: the travel (`test_rigfile`),
the close race for a blend and for the heel snap, a Swap during a busy
wait, a stop mid-set (`test_agent_midi`, each failing on the commit before),
the old shape, a level moved, a live assignment on an old rig
(`test_agent_midi_assign`). *(2026-11-30)*

**The blend's re-review (PR #269, #267).** The close-race fix let a blend
come back after its pedal was reassigned live to a volume: the foot above
the heel bumps the pedal's count but decides nothing, so the lingering task,
seeing a new count after its close, set both sends on the old curve against
Sushi's volume mapping, and went on doing so while the pedal moved. The
task now checks its action is still the plan's before every set and before
going on after a close, and `_midi_swap` forgets a changed control's action
and wakes its waiting task, which ends at once. A pedal's `range:` edited in
the machine file moves a blend's `heel` and `toe`, and says **Ranges
changed** too. Tests: the reassignment to a volume (failing on the commit
before), a range moved (`test_agent_midi`, `test_agent_midi_assign`).
*(2026-11-30)*

**A blend's sets returned before Sushi held them (#267, CI on c4f176a).**
The rig container's real Sushi 1.3.0 failed the new slow test: read straight
after `set_live_parameters` returned, the heel's send still had its 0 dB
gain and the toe's its new one. Most likely not a set dropped: the reads are
made heel first, so the toe's new value with the heel's old one says, read
as Sushi applies events in order, that both sets landed between the two
reads, after the call had returned (one read cannot rule out a drop, which
the fix covers too). `_wait` returns at once
on an answer that is not an async response (no `is_set`), and reads back
only when a notice is late, never when it has come, so neither Sushi's
answer nor a confirmation was ever the value held. The confirmation cannot
match the wrong send (each response is its own object, matched by Sushi's
request id; each read-back is bound to its own ids). Fix, in
`set_live_parameters`, the pedal's path only: after the sends and their
confirmations, each value is read back (`_holds_value`) until Sushi holds
it, every 1 ms for up to `PEDAL_HELD_TIMEOUT` (0.25 s); one not held is sent
once more, in order, and one still not held is `LiveError` naming it, which
the pedal's task says in /health. Whether `set_live_parameter`, a page's
set, has the same gap is likely (the same `_wait`) and not changed here.
The slow test is unchanged. Fast tests with a Sushi that answers at once and
holds a set some reads later (failing on c4f176a's `live.py`), drops the
heel's first set (sent again), or never holds it (`LiveError`). Measured
again against the stand-in: the same latency, the rate past 100 CCs a
second down from about 185 pairs a second to 145. *(2026-11-30)*

**The weekly dependency check (#143).** `docs/reference/dependencies.md`
checked again; nothing was upgraded and no pinned version changed. New
upstream since 2026-11-26: PipeWire 1.6.12 (nothing in its NEWS, or 1.6.3's
to 1.6.11's, on how several links into one port are mixed) and, on Ubuntu
26.04, pipewire 1.6.2-1ubuntu1.3 (Bluetooth fixes only; the rig has
1.6.2-1ubuntu1.2). Reached for the first time: gitlab.freedesktop.org,
gitlab.com, Launchpad's API and x42-plugins.com (which names no release).
Still unreadable: GitHub's release pages and REST API outside this
repository, and gareus.org (403). Read from the sources: Sushi's `master`
and `develop` are 1.4.0, whose `jack_frontend.cpp` still gets each port's
buffer for 64 frames once per chunk (the two-links fault), whose gRPC API is
1.3.0's submodule commit, and whose `delete_track` path and offline frontend
are unchanged; guitarix 0.47.0's `detune.cc` still reads one past `fpb` and
`expect` (the NaN fault), while Ubuntu 26.04 ships 0.47.0, so the rig likely
runs it rather than the 0.46.0 the spike records; qpwgraph 1.0.5 recovers
from the stale single-instance key that is #14's first cause. Carla 2.5.10
is 26.04's, so likely the rig's. *(2026-11-30)*

**A blend's cuffs (#222).** Each channel of a blend fades over its own span
of the pedal's travel, in whole percent: `fades: {clean: [0, 60], lead: [30,
100]}` on the blend's line. The heel channel is full before its span, on cos
over it and silent after; the toe channel silent before its own, on sin over
it and full after. Free lanes: the spans may overlap or leave a gap. Both at
`[0, 100]` is #267's curve exactly (a fast test checks it at every CC) and
writes nothing, neither in the file nor in the binding, so old files and old
compiled configs are as they were. Refused when the file is read: fades on
anything but a blend, a channel not the blend's, a span not two whole
percents from 0 to 100 with the first below. `compile_midi` puts them in the
blend binding heel channel first, as `sends` and `levels`;
`midi_listener.blend_db`, `blend_gains` and `Binding.blend_at` take them, so
the curve stays in one place; `parse_bindings` takes a binding with or
without them. `POST /rig/midi/assign` takes `fades` beside `blend`: the
agent's bindings alone, so live with no restart, behind the lock, one Undo
step, written in place; Swap keeps each channel's own, a blend of other
channels drops them. A hand edit is `BLEND_SCALE`'s: **Ranges changed** with
Restart. The rack: a blended channel's volume fader on its strip becomes the
pedal's travel, its thumb put away, with two cuffs on it (`role="slider"`,
44 px high, arrow keys 1%, sent when let go), the percent on hover, focus or
drag, and a line where `/health` last heard the pedal (`agent.midi.seen`,
already there for PEDALS' lights, so nothing new in the agent). **Even**
beside Swap, with where the lanes meet in its title. Not on the stage.
Setting a cuff from the pedal's position is not there. Tests:
`test_midi_listener` (the curve, the binding), `test_rigfile` (compile,
refusals, a write keeping comments), `test_agent_midi_assign` (live, the
pedal on the cuffed curve through the fake Sushi, Undo, Swap, Even, the
lock, refusals, `map_behind`), `test_ui_blend_cuffs` (rig.js, and the rack
in Chromium: drag, keys, Even, locked, the pedal line, phone width). Two
locators in `test_ui_knobs` name the fader's slider, since a blended strip's
fader now holds its cuffs too. Found on the way: after an assignment the
strips were sometimes rebuilt empty and then whole (a `/live` read refused
while `/health` said the agent was free, during the re-plan), which dropped
the focus from whatever was in them; the list now keeps what had the focus
across that and gives it back. Not heard on the rig, and not tried on a
touch screen. *(2026-11-30)*

**The cuffs' review (PR #272, #222).** Seven findings, each fixed. **A
pedal at rest** stayed on the old curve after its cuffs moved: `_midi_swap`
dropped the pedal's value with its binding. A blend rebound on the same
control and the same two sends (cuffs moved, Swap, Even) now keeps the
value and sets the new curve at once through the pedal's own task
(`_midi_snap`: heel first, read back), and sends nothing for a pedal not
heard. **Swap mirrors the spans**, `[100 - to, 100 - from]`, so the
crossfade is the mirror image and a gap stays a gap; it kept the numbers,
which turned a gap into an overlap. `test_swap_keeps_each_channels_cuffs`
became `test_swap_mirrors_each_channels_cuffs`, its expectation changed
with the behaviour. **Stacked cuffs** at [99, 100] could not be pulled
apart with the pointer (the end, on top, could not move); closer than a
cuff's grab width, the first move picks the cuff (`R.cuffPick`). **A
request naming one channel** no longer resets the other's span. **`fades`
with `"none": true`** is a 400. **Another control taking a cuffed blend**
says its cuffs were dropped (`replaced`'s `fades`, the note, the page's
result). **The strips' kept focus** lasted any number of renders; it is
now dropped by the first rebuild with live strips. Tests: the pedal at rest
through the fake Sushi, and never heard; the mirror, and on `blend_db` the
swapped blend at x equal to the original at 100 - x; one channel named;
`none` with fades; the dropped cuffs said (`test_agent_midi_assign`);
`cuffPick` and the stacked pair in Chromium (`test_ui_blend_cuffs`). The
kept focus is not tested in Chromium: bringing a removed channel back live
is not something the fake rig does. *(2026-11-30)*

**A cuff's key lost after an answer that came while busy (#275).**
`test_the_arrow_keys_move_a_cuff_and_a_key_let_go_is_one_change` failed
about one run in six, and it was the page, not the test. An assignment
holds the agent busy for its re-plan; a poll that lands then reads no
`/live`, and while there is no `/live` the rack keeps its strips but runs
none of their updaters. When the `[0, 97]` call was answered in that
window, its render drew no cuff, so the track's `shown` stayed at the
`[0, 99]` of the call before, while the cuff itself still showed 97 from
what it had sent. The next key moved from `shown`: one Left drew 98, a
move the wrong way, the second 97, and the key let go committed `[0, 97]`,
the file's own value, so `R.cuffCall` sent nothing and the press was lost.
Found by logging each keydown, draw, send and GET /midi in the page and
comparing failing runs with passing ones: in every failing run the first
key after the flush read `shown` one call old, and the render after the
answer had no `/live`. A player tapping or holding the arrows just after a
move commits can hit it the same way. The fix is in `cuffTrack`: a key or a
press starts from the file as read now (`draw()` first, not the last
drawn `shown`), and the track draws itself once its calls are done, since
`render` will not while the agent is busy. New,
`test_a_key_after_an_answer_that_came_while_the_agent_was_busy_moves_from_that_answer`
forces the order: the page's `/health` says busy from before the first key
(the agent itself is free and writes), and the open panel's Even title,
drawn after the GET /midi that follows the answer, says when to press
again. Without the fix it failed five runs in five; the old test then
passed 60 runs in a row. Not tried on the rig, and a drag started in that
window is fixed by the same line but not tested. *(2026-11-30)*

**fmit removed (#262).** The owner: "Can we get rid of fmit and then build
a tuner in the rig please?" This is the first half: the rig no longer starts
fmit, the external tuner, and a tuner in the rig replaces it later (#58).
Gone: the child `plan_children` started first, and with it `tuner` from
`up`, `prepare_launch`, `prepare_rig`, `Launch`, the agent's supervisor and
the state file (`tuner_requested` is no longer written); the generated
patchbay's tap off the guitar role, `tuner_problem` and its warning, and the
tap in the committed `Patchbay/rig.qpwgraph`; `_unmade_link_problems`'
"the tuner is running but has no link" problem; `qpwgraph.ports_without_sources`
and `node_ports`, which nothing called once that check had moved; fmit's
row in `top` and its words in `supervisor.CHILD_ROLES` and the page's
`CHILD_WORD`, so doctor's account of an absent rig node has nothing to say
of a tuner; the advice in doctor's clock check that named it. `--no-tuner`
on `up` and on `patchbay generate`, and `"tuner"` in `POST /rig/up`, are
still taken and change nothing, as `--rig` and `--headless` are, so a
command or a client written before still runs (`machines/loopback-test.yaml`
gives one). **Old files keep working and show no tuner.** One list,
`state.RETIRED_CHILDREN`, names fmit: `describe_rig` and `status_lines`
leave it out of a run's children, alive or dead, so `status`, /rig, /health,
the page, doctor and the agent's load reading never show it;
`patchbay.without_retired` drops a saved patchbay's links to or from it in
any of the forms a rig child answers to, before `patchbay check`, doctor and
`up`'s link check read them, so none is stale, "rig down" or unmade; a
restart ignores `tuner_requested`; and the CLI's `status` through an agent
and the page (`R.retiredChild`) pass over a crash record of it, which only
an agent still running the old code could send, since the page's files are
read from disk. **`down` still stops an fmit an older `up` started**: it
was started into the rig's process group, and `down` signals the recorded
group, never a list of children, so nothing is left orphaned and no code
was needed for it. Tests: deleted, those whose subject was the tuner (its
planning, environment and autoconnect, its tap, its refusals and warning,
the unwired-tuner problem, the unwired-port helpers); changed, those that
used fmit as their example of an optional child, now the amp, the recorder
or qpwgraph, and those that passed or expected the tuner option; added, an
old state file, an old patchbay and an old agent's /health, each showing
nothing of a tuner, and `down` taking an old fmit with the group. Not run on
the rig: a state file and a patchbay from a real older run were not tried,
only built to match. *(2026-11-30)*

**The guitar's tuner in the rig (#58).** The second half of the owner's
"get rid of fmit and then build a tuner in the rig": GxTuner, from
guitarix-lv2, inside Sushi, **always on** (never bypassed) and read by the
page all the time, as decided with the owner on 29 Nov. **It hears the
guitar before the amp and every effect.** The amp is not in Sushi:
`amp.amp_patchbay` puts Carla's NAM between the guitar's port and the guitar
channel's Sushi input, so a plugin first on the guitar channel would have
heard the amp. So the compiler gives the tuner a track of its own, `tuner`,
carrying `guitar_tuner` alone, one channel wide (two for a stereo guitar),
on the **top of Sushi's frontend** (engine input 7, or 6 and 7), with **no
output**, its source the guitar's role: the patchbay generated from the rig
links the guitar's port straight into it, and `amp_patchbay` now leaves
that link dry (`dry_inputs`, which `amp.prepare` reads off the compiled
config, `dry_inputs_of`), as it always left fmit's tap. Chosen over a
detector outside Sushi on a tap (a new process and client, a pitch tracker
of our own) and over the plugin on the guitar channel (it would hear the
amp); the top of the frontend so that no channel's input moves and the link
is the same in every rig. No machine file and no iD14 routing value changed.
**The compiler's, as the limiter is**: in every rig with a channel on
`guitar-in` (one for two channels sharing it), never in a rig file (its two
names refused), never saved (`fold_state`), never rendered (`rigfile.heard`
leaves it out, so no sound reference changed: `nulltest --all` sounds the
same), its settings the compiler's over any capture (`merged_state`):
bypassed false and `MIDI_ON` pinned at 0. The ceiling counts its inputs.
GxTuner's URI is in `plugin-manifest.txt`, its `1 1` in `plugin-ports.txt`
(CI's lilv check reads it), and `probe` no longer counts an atom **output**
against a plugin (`output_atom_ports`): GxTuner's one atom port is the MIDI
it writes, so it is drivable, and x42's tuna, with an atom input, is still
not. The Library lists it and never offers it (`addable: false`, as the
amp). `verify` holds a compiled rig to it (`verify.tuner_problems`: the
track, the top inputs, no output, wired to `guitar-in`, the settings) and
the deep check to Sushi applying them; `verify --all` passes every committed
rig with it. `GET /live` leaves the tuner and its track out; the live routes
refuse to move, remove, bypass or retune it or add to its track
(`rigfile.tuner_problem`, `live.protected_processor`); `/machine/roles`
does not count it a channel; selftest's probes say it is not probed.
**The reading**: `GET /tuner`, the note, octave and cents against A4 fixed
at 440 Hz (`tuner.note_of`, cents from -50 up to +50), always 200 with a
`state` (`note`, `quiet` for FREQ 0, `starting`, `stale`, `no_rig`,
`no_tuner`, `busy`, `unreachable`), never in /health. `tuner.TunerReader`
holds one connection on a thread of its own and reads FREQ about ten times
a second, on a lease like the record meters' (#254): each ask arms it for
2 s, every page shares the reading, and with no page asking it closes the
connection and stops; it holds nothing while a lifecycle command runs, finds
the tuner's ids again once a second and after any failure, and a read Sushi
does not answer is said and waited for. **The page** (`R.tunerView`): the
note and octave, signed cents ("+3¢", "−22¢"), a needle over −50 to +50
with the centre and the ±3 cent zone marked, green within ±3 cents as shown
and amber outside, no note greyed with "—" and no needle and never hidden,
the hertz, A440 and "before the amp" in its `title`; small beside MASTER in
the rack's header, a band under the stage's head, a strip on a phone always
(and on a laptop under 1241 px, where the pill would cut the rig's name),
and **big under the MUTED band while muted** by D or Mute all, with
"Tuning" beside MUTED and Flat, Sharp or In tune; Unmute or D again puts it
back. Mute all itself is unchanged. Asked every 100 ms only while a rig is
up and the rack or stage is in view, once a second while the agent says
there is none, and never shown first by an answer that read nothing.
Tests: `test_tuner.py` (the compiler, the patchbay's dry link, verify, the
maths and its edges, the reader and its lease against a fake Sushi, the
agent's route and refusals), `test_ui_tuner.py` (the states in Chromium on
the rack, the stage, a phone and muted, and the header never cut at eight
widths), `test_probe.py`'s two against lilv, and **`test_tuner_sushi.py`**,
slow, on Sushi 1.3.0's dummy frontend in CI's image: the compiled tuner
loads and applies as compiled and the agent reads it; with mda TestTone
stood in front of GxTuner for the string, A2, E2, a third-octave sine (D#3
+32 cents) and silence come back through `GET /tuner` as their note and
cents, or no note, on one held connection at about ten reads a second,
about 105 ms from a change to the page's next reading. Run here in that
image: the whole slow suite, `verify --all` and `nulltest --all` passed.
Found on the way: the dummy frontend's input is not silence (GxTuner names
a random note in it), so silence is TestTone's "---". **Not run on the
rig**: a real string (harmonics, the low E, a pluck's decay), the iD14's
noise against GxTuner's −50 dB threshold, the JACK frontend's input 7 under
PipeWire and qpwgraph keeping its link, and the amp in front of the guitar
and not the tuner. A rig started before this has no tuner until it
restarts, and a switch between a rig with a guitar channel and one without
is a restart. *(2026-11-30)*

**The tuner's review (PR #277, #58).** Eight findings, each fixed. **A rig
with no tuner was looked at every read:** a miss left the ids unset, so the
reader looked for the tuner ten times a second while the page, asking once
a second about a rig with none, kept its lease; the lookup now runs when a
connection is made and then every `TUNER_FIND_S`, found or not.
**Any command under the lifecycle lock greyed it:** the reader stood back
for saves, rig file and setlist edits, an amp change, an undo and the MIDI
follow-up, dropping and reopening its connection each time; it now stands
back only while `_lifecycle_steps` or `_switch_held` runs (`_changes_sushi`),
the starts, stops, restarts and switches. **A draw inside a draw:** the
page's tuner, finding in a draw that no rig is up, drew the page again from
inside it, so the activity zone's items were gathered twice; that draw is
now the next task's, and the page counts draws begun inside another
(`sushiRigNestedRenders`) for the test. **A lopsided green zone:** Python's
`round(-3.5)` is -4 and JavaScript's `Math.round(-3.5)` is -3, so the page
showed -3.5 as "−3¢" in green and +3.5 as "+4¢" in amber, and
`tuner.in_tune` disagreed with it; both now round a half away from zero on
the size alone (`tuner.shown_cents`, `tunerView`), held to one table on
both sides. **`/live/plugins` called the tuner a "return":** it now leaves
the tuner and its track out, as `/live` does. **A connection left open:** a
connect in flight when the reader stopped, and a close queued behind a call
Sushi had not answered (cancelled by the thread pool's shutdown, or by the
wait on it timing out), left a connection open; a late connection is now
closed when it comes, the close is shielded from the wait, and the pool is
shut down without cancelling what is queued. The docs said the page reads
the tuner all the time (it reads only on a lease while the rack or stage is
in view) and that a lifecycle command made it stand back; both corrected.
The stage's order check passed over every hidden child; it now passes over
the tuner's empty place alone. Tests: each fix's, in `test_tuner.py` and
`test_ui_tuner.py`, each seen to fail without its fix. *(2026-11-30)*

**The setlist panel and the Library's Rigs tab (#224, PR 3 of the
setlists).** The page side of part 2's routes, as the 28 Nov mock-ups have
it. **The rig column's head is a switch, Rigs | Setlists**, kept in the
browser as the open tab is. **Setlists** lists `config/setlists/` in a
select, opens one (the playing one, or the first), and shows its songs: a
grip, the number, the name (a tap chooses it for Play or Go), "now",
"missing" (struck through) or "added", ↑ ↓ and ×; then Add rigs…, Play or
Leave and Go, More… (Delete), and New setlist…, which needs just a name.
**Every edit is the whole list** sent to `POST /setlists/<name>/songs`, so
each is one step of the one Undo with no new route; for the playing
setlist the page sends the current song after the edit (`song`), so a song
moved is followed exactly even with two songs on one rig, with what the
edit was made on (`base`, in the review's entry below). **Play** (from song 1 or the song chosen),
**Go** and **Leave** are `POST /rig/setlist/play` and `/leave`, not Undo
steps. **The Library drawer has tabs, Plugins | Rigs.** Rigs lists
`config/rigs/` with each rig's channels in a word and the detail on hover,
where it is in the setlist ("in", "in ×2", "song 4"), a search, and Place;
Add puts a rig at the Place, which then follows it. On a laptop the drawer
docks beside the rig column, which (with the activity zone and its Undo)
stays out of the inert rest, and a rig is dragged into a gap between songs
with pointer events (a gap opens where it would land; let go elsewhere,
nothing happens); on a phone it is the sheet, and Add with Place is the
touch path, a finger on a rig's card scrolling and never dragging it. A
song moves by its grip the same way, by mouse, pen or finger, or by ↑ and ↓. No list-reorder drag existed to reuse; this one
keeps the knobs' conventions (`bindGestures`: captured, ended by release,
cancel or a lost capture, nothing under it rebuilt meanwhile). **The lock**
holds every edit (`setlistEditBlocked`, `SETLIST_LOCKED`) and, as part 2 made it, their
Undo; Play, Go and Leave are allowed locked, as the rack's picker switches
rigs locked. **A rig deleted** now says the setlists that keep a song on it
in the activity zone ("Deleted clean · In friday"), which part 2's answer
carried and no page showed. The activity zone says each edit as the mock-up
does ("fuzz-lead · Added · song 2", with Undo). `ui_fake`'s switch now takes
a song change's setlist and writes it into the state file, as the real
switch does. Expectations changed: `test_ui_rig_box`'s column order (the
heading is the switch now, the hidden Setlists side after the list; still
the heading alone over the box, then the list). Tests: `test_ui_setlists.py`
(rig.js's decisions; in Chromium against the agent's real routes: the drag
on a laptop, a drag let go elsewhere, Add and Place at a phone's width,
reorder by grip and arrows, remove, missing after a rig's delete, Play, Go
and Leave, the playing setlist edited and undone, locked, New and Delete).
**Not run on the rig**, on its touch screen or on a real phone; no song
change made from the page has been heard. *(2026-11-30)*

**The setlist panel, PR #278's review (#224).** Six findings. **The playing
song removed from a run of one rig made the wrong song current**: [A, B, A]
with the first A playing, less that song, made the second A current and C
skipped B, because `setlist.follow` matched songs by kind alone (the k-th A
before to the k-th after). It now matches by order first, along a longest
common subsequence found by dynamic programming (a first try with
`difflib`'s greedy longest block was still wrong on a, b, a, b, a less its
b), then by kind for a song moved out of the order; and the page, which knows which song it removed, sends the song that
followed it as current (at its place, the last song when none followed).
**Edits were made on whatever the page last read**, so an edit right after
this page's Undo put the undone change back, another page's edit was lost,
a drag landed on a list a poll had replaced, and an ↑ tapped after C moved
on put the state file back on the song before while the next song's rig
played. `POST /setlists/<name>/songs` now takes `base`, the songs and the
current song the edit was made on, and refuses with `409 changed`, writing
nothing, when either is not what the file and the state file say; the page
sends it with every edit (a row's and a drag's base are the list they were
drawn from), says **Changed elsewhere** with the agent's words on hover,
reads again, and never resends. A save with no `base` is checked for
nothing, as before. **New setlist and Delete** now drop a read of the
setlists in flight from before them, as an edit does (an old list could
reopen the setlist just deleted), and so does an Undo. **The "added" tag**
is on a song only while that song is still the rig added, and goes when the
list changes under it. **Escape in the New setlist name** closed the docked
Library as well; the drawer now leaves an Escape already taken. The docs
named the lock's rule `lockRefusal(…, "setlist")`, which the code reaches
only through `setlistEditBlocked`; they now name that, and say that a
finger never drags a rig's card but does drag a song's grip. Tests:
`test_setlist.py` (the run of one rig, and every single removal, insertion
and move enumerated on lists with and without repeats), `test_agent_setlists.py` (`base`:
matched, the list changed, the song moved by C, none given, and a base that
is not one; the removal through the route), `test_ui_setlists.py` (an edit
right after an Undo, an edit after C between two reads, the removal, a read
from before a Delete, Escape, the tag), each UI one but the removal seen to
fail without its fix. Not run on the rig. *(2026-11-30)*

**A stereo channel on a `mono_to_stereo` input could not be recorded
(#279).** Found on the rig: a rig whose guitar channel is stereo refused every
take, "channel '…' is stereo but 'guitar-in' has 1 port(s), so its dry tap is
not one input". The machine file declares `guitar-in` one port with
`mono_to_stereo: true`, and the patchbay feeds that port into both halves of a
stereo channel (`patchbay._pair_source`), so the rig played; but
`transport.rig_stems` compared the role's port count with each channel's width
alone, which takes no account of the declaration, and refused the plan, so
the whole take and not only its dry tap. The check dated from 16 Nov, and no
committed rig had a stereo channel. A role declared `mono_to_stereo` with one
port now gives a one-channel dry tap, recorded once, whatever the width of the
channels playing from it, shared as before when more than one does; every
other mismatch is still refused, a stereo channel on a plain one-port role
with the same words. `capture.plan_columns`, `take check` and repair, the
take's stem list and the recorder's (`stems_shown`) read the plan's channel
count and needed no change. Tests (`test_record_session.py`): the stereo
channel plans a 1-channel dry stem, one column, listed as one channel; the
same on a role without the declaration is refused with the same message; a
mono and a stereo channel on one declared role share one 1-channel
`guitar-in-dry.wav`; and a take of the stereo plan, through the recorder and a
stood-in engine, has a one-channel `guitar-dry.wav` and checks clean. The
three that plan or record failed without the fix. Not run on the rig: no take
of a stereo channel has been recorded. *(2026-11-30)*

**The stage's song band (#224, PR 4 of the setlists).** As the 28 Nov
mock-ups have it (3a, 3b, 3d, 3e, 5a). **While a setlist plays**, a band
under the stage's first row: "3 / 12", the song (its name, else its rig),
and C's disc with NEXT and the song C goes to. Where C goes is `/health`'s
`rig.setlist.next`, the agent's own answer, so a missing song is skipped
and the last song goes round to the first exactly as a press of C does;
the page only says it ("It skips 1 missing song", "This is the last song"
in the title). The disc is the switch whose job is Next on the machine
file's device (`GET /midi`, now read on the stage while a setlist plays);
with no such switch the band says Next alone rather than a C that is not
there. On a phone C's Next comes first and the count sits at the right
(5a). With no setlist playing there is no band and the stage is unchanged.
**Locked** it only shows. **Unlocked** the song opens the setlist's songs
over the page (3d): any one is played by `POST /rig/setlist/play`, as the
rack's Go, with Leave at the foot; and **Back** and **Leave** join Stop in
the slim row (3e). None is an Undo step. **Back goes round**, as asked
("wrapping as C does"), which part 2's route did not: `POST
/rig/setlist/back` stopped at the first song, as the older `previous-rig`
pedal does. It now takes `{"round": true}` (`setlist.previous_song`'s
`wrap`), decided under the agent's lock like every song change, and
`/health`'s band carries `back` (or `back_why`), where it would go, for
Back's title; without `round` it stops at the first as before, so the
pedal is unchanged. **Muted**, the band stays between the MUTED band and
the big tuner, slimmer (44 px, NEXT inline, the song's name dropped on a
phone), so neither covers the other and the tuner keeps its room. **Found
on the way**: on a phone, muted by D with the tuner shown, D's disc,
MUTED, Tuning and Unmute were 400 px in a band of 260 to 330, and Unmute
went past the screen's edge (the page scrolled sideways), setlist or not;
MUTED is smaller on a phone now, and under 361 px Tuning is left to the big
tuner. The rack's Play, Go and Leave and the band's share one request path
(`songRequest`) and one at a time. Tests: `test_setlist.py` and
`test_agent_setlists.py` (Back round and its refusals, the band's `back`;
two existing band equality checks gain the new key),
`test_ui_song_band.py` (rig.js's `songBand`, `bandSongs` and
`nextControl`; in Chromium against the agent's real routes: shown and
hidden, "n / N" and the next song with the wrap and a missing song
skipped, a press of C on the fake board, locked and unlocked, the list's
jump, Escape and a tap outside, Back round and past a missing song, Leave
from the row and from the list, the Lock closing it all, 320, 390 and
1280 px locked and unlocked, muted with the big tuner, and the MUTED band
on a phone). **Not run on the rig**, on its touch screen or on a real
phone, and no C pressed on the real FBV with a setlist playing.
*(2026-11-30)*

**The stage's song band, PR #281's review (#224).** Four findings. **A
song tapped in the list was sent with no check of what the list showed**:
`POST /rig/setlist/play {setlist, song}` takes anything, so a tap after a
Leave or another setlist's Play elsewhere started the old setlist again,
and after a reorder elsewhere or a hand edit of the file (which moves
nothing the band's key holds) played whatever now sat at that number; and a
reopened list showed its old answer, tappable, until the new read came
back. `POST /rig/setlist/song` now takes `base`, `{setlist, song, songs}`,
the setlist believed playing, its current song and the songs as read, and
refuses `409 changed`, switching nothing, when any of it is no longer so
(`setlist.jump_changed`, checked under the agent's lock); without `base`
it is as before. The page sends it with every tap (`R.jumpCall`), says
**Changed elsewhere**, keeps the list open, reads it again and never
resends; and only an answer read for the band as it is now can be tapped
(the list says "Reading…" until then, every time it opens). **A current
song past the end** (the file shortened by hand) read "6 / 3", and Back's
title said "round" for a step back: it is counted as the last song, as the
agent steps from it, and Back's round and skipped songs are worked out
from the real step. **The focus fell to the page after Back or Leave** in
the slim row, which is drawn again while the change runs and again when the
switch lands: the button that had it has it again, Back after Back, and
Stop after a Leave takes Back and Leave away. **The guide said no pedal
goes back a song**; an older machine file's `previous-rig` does, stopping
at the first song, and only going round is the page's. Tests:
`test_setlist.py` and `test_agent_setlists.py` (the jump's base matched,
and refused for a Leave, another setlist, C, a reorder and a renamed song;
a base that is not one), `test_ui_song_band.py` (a tap after a Leave and
after another Play elsewhere, after a hand reorder then the second tap, the
reopened list while its read is held, the focus after Back, Enter and
Leave, a song past the end, the jump's call), each browser one seen to fail
without its fix. Not run on the rig. *(2026-11-30)*

**The page's colours named, and a scale for what is built next (#232, the
first step of the UI plan of 2 Dec).** The design review of 1 Dec counted
what `style.css` had grown into: 24 named colours and 20 more written by
hand in the rules that used them, seven shadows and washes written by hand
as `rgba()`, about 22 type sizes, ten control heights,
fourteen corner sizes, six different fades for "disabled". Nothing was wrong
with any one of them; together they are why the same job looks a little
different in different places, and why a skin (#232) could not be a list of
values. **The 27 colours are named** in `:root`, each with the value it had
(45 uses): the 20, and the seven with a transparency of their own (three
shadows, the Library's backdrop, a hover wash, the busy pulse's ring, the
visualiser's hint). A rule in `style.css` now names a colour and never
writes one, as a hex, `rgb()`, `rgba()`, `hsl()`, `hsla()` or a colour's CSS
name. The page's scripts still set a few of their own (app.js a unit's
swatch, visualiser-eq.js its drawing), which are not named. **No pixel
changed**, and that was measured, not assumed: every element's computed
colour, background, borders, outline, fill, stroke, shadow and opacity, and
its `::before` and `::after`, read in Chromium before and after over 26
states of the page (the rack locked, open, unlocked, a pedal panel, muted,
the Library, Stop's ask; the stage locked and unlocked; the amp card; a rig
that is down; the New rig screen; each at 1280 and 390 px): 9,596 elements,
no difference. The seven `rgba()` names were measured the same way, the
sheet before them and after swapped in place in each state: 54 states (the
rack locked, unlocked, plugins open with one off, a pedal panel, Stop's ask,
the Library's two tabs, a blend, the Setlists column; the stage locked,
unlocked, a setlist playing, its song list open, muted; the rack muted; a
crashed amp on both screens, locked and unlocked, with a problem's × pointed
at; a rig that is down; the New rig screen; each at 1280 and 390 px), 23,024
elements, no difference. The busy pulse, a dragged song and the activity's
list are in none of those states, so each of the nine declarations that
changed was also computed on its own, written before and after: the same.
**A scale is declared** for rules written from now on (five
type sizes, four steps of space, two corners, a control's height, one fade)
and `--ok`, green for a rig that is up with nothing wrong, which the owner
chose on 2 Dec; none is used yet. The rules already there keep their sizes:
moving them onto the scale changes how the page looks, and belongs with the
screen that replaces them. `tests/test_ui_tokens.py`, new, holds the sheet
to it as text: no colour written in a declaration outside `:root` (a hex,
`rgb()`, `rgba()`, `hsl()`, `hsla()`, or a colour's name in a property that
takes a colour), no value under two names however it is spelt (`#000` and
`#000000`, `.2` and `0.2`), every name a rule uses declared, and the scale's
values; a fifth shows the pattern what it must catch and leave (`#add` is a
selector, `white-space` no colour). Three of the five fail on the sheet as it
was. Not run on the rig: there is nothing to see. *(2026-12-02)*

**Nothing moves: a test that holds the page to it, and a harder stand-in
rig.** The UI review of 1 Dec measured the rack on the real rig moving under
the player: Mute all in three places depending on the state, a row that
shrinks when its plugin is switched off. Its rule is that nothing moves, and
that a test holds it. This is that test, before the new screen it is for:
tests only, no change to the page. `tool/tests/layout_hold.py` takes a page,
a list of named controls (a CSS selector each) and a list of states (a
function each that puts the page there, or a pair that also puts it back);
it measures every control's box at rest and in each state, once the page
has settled, and reports each control that moved or changed size (any edge
more than half a pixel), or came or went (not drawn, faded out, clipped away,
covered), or whose selector matches a different number of elements, as which
control, in which state, and dx, dy, dw, dh; and the window scrolling, the
page's size changing, and a state that never settles. `walk` returns that;
`assert_holds` fails with it, one change a line. A control found nowhere is
a wrong selector, and fails too; so does a selector that matches more than
one element, unless the caller names it. `ui_fake.harder_rig`
is the stand-in made harder, for a test that asks for it (every other test
keeps the rig it had): nine plugins on the board, one of them #280's
`board_x42_compo_cynamic_compressor_stereo`, and a tuner reading 438 Hz.
`test_ui_layout_hold.py` tests the helper on pages written for it (nothing
moves; a control pushed down, grown, hidden, shown, removed; a selector that
matches nothing; the tolerance; a state that does not put the page back; and
the review's cases, below), and then walks today's rack on the harder rig at
1280x800 and asserts that it finds what the review measured, by direction,
not by pixel. The rack's walks put the window back where it was at rest
before each measurement (a click scrolls the tall page), by name, and turn
the visualiser off. Found on the stand-in: **unlocked**,
the lock 100 to 152 px and Mute all and the master 52 px left (the rig: 156,
56); **muted**, the header's controls down 82 px and the tabs, strips and rig
list 458 px, and Mute all 5 px wider as Unmute (the rig: 82 and 458);
**two problems** in the status zone, the header down 13 px and the rest 26
(the rig: 13 to 26), where one alone moved nothing; **Stop's question**, all
under the activity zone down 10 px; **the delay switched off**, its row 183
to 46 px, its light up 68 and the rows below it 137 (the rig: the same);
**a rig switching** (the agent held busy), every plugin row gone from the
page; **the engine down** (Sushi's exit recorded, every connection refused),
the header down 13 and the rest 26, and the board's volume and every plugin
row gone. When the new screen comes, the helper is pointed at it and must
find nothing. Not here: the stage, a phone's width, and the real rig.
*(2026-12-02)*

**Nothing moves, PR #295's review.** Seven ways `assert_holds` passed a page
that had changed, each now a page in `test_ui_layout_hold.py` that failed on
the helper as it was. **A hidden or covered control counted as there**: a
full-window overlay, `opacity: 0`, a parent that clips its overflow shrinking
to nothing. A control is now there only if drawn at some opacity, of some
size, not clipped away by any ancestor that clips, and, where its centre is
in the window, the element drawn there is it or inside it. **The first of
several matching elements stood in for the control**, so the second slid
into the first's place unseen ("board tab" matched 3 on the rack, "first
rig" 22): a selector that matches more than one is refused unless named in
`several`, and a change in how many it matches is a change; the rack's
selectors now match one each. **The walk stopped waiting too soon**: it
missed a transition still in its delay and a move 200 ms after a state was
entered. It now waits for every finite animation and transition to end, then
for the layout to hold still 1.2 s, a little over the page's one-second
poll. **At its timeout it took whatever it saw last**, the baseline too: the
state, or "at rest", is now reported as not settled. **Putting the window
back where it was at rest hid any scroll the page made itself**, and where a
shorter page clamped the scroll, a control stuck to the window was reported
moved (by 1720 px in a probe): the window's scroll and the page's scroll
size are now compared, and the old putting-back is an opt-out,
`restore_scroll`, which the rack takes, by name, since a click scrolls it; a
control fixed or stuck to the window is compared where it is on the screen
when the scroll could not be the same. **The tolerance** is now half a pixel
on each edge, so a right edge that moved with neither place nor width past
it is caught. A state may not be called "at rest" or start with "after ",
which the report uses, and the rack's page is closed if it fails to open.
On today's rack the findings are as before; no assertion changed, the
Broken band covering no watched control that is still on the page. Two
things on the rack showed up only under the stricter walk: every state
changes the page's height (2161 px at rest, 1174 to 2619 in the states),
and the visualiser, ten seconds untouched, adds a line at the page's foot in
this headless browser ("draws WebGL in software"), which the rack's tests now
avoid by turning it off in the browser. The 31 tests take 157 s, the eight
on the rack 70 s of it (21 s before). *(2026-12-02)*

**A blend cuffs test that failed one run in three.**
`test_ui_blend_cuffs.py`'s test of a key pressed after an answer that came
while the agent was busy routed `/health` through a handler that fetches the
answer, marks the agent busy and fulfils it. At its end it unrouted that
handler while a poll could be inside it, between the fetch and the fulfil; the
unroute handed the request on, and the handler's fulfil then failed with
"Route is already handled!". It showed when other test files ran first, about
one run in three, before any change of ours. The test now waits for the
handler to finish before removing it (`unroute_all(behavior="wait")`; the
handler is the page's only route). The test asserts what it did before. Its
review found the same race, narrower, where `test_ui_library.py` (four
times) and `test_ui_song_band.py` take away a `/health` route the page is
polling; they now wait in the same way. The
batch that showed it (install, blend_cuffs, synth, push) passed twelve runs
in a row afterwards, against two failures in six before. *(2026-12-02)*

**The desk's frame (`#desk`, the UI plan of 2 Dec, its third step).** The
new screen, at its own address beside the rack and the stage, which are
untouched and stay the page until it can do all they do. One screen at
1280x800 in the mock-up's proportions ("Rack", Option 1): a top row of six
plates (Rig, Status, Load, Master, Mute, Mode), one message line with Undo,
and under them three empty frames the next steps fill (Tuner, Song and
Record; the rack; the mix). Every part is built once at its final place and
size; only words, lights and titles change. What it shows is rig.js's, as
pure functions with their tests: `deskLamps` (six lamps, green when the
part is up and nothing is wrong, red when something is, dark when off or not
known, from the same sources as the rack's problem boxes and from /health
and /live, the agent's words only in a lamp's `title`), `deskRig` (the
name and a word or two, never "rig": while a switch runs or the agent is
silent, the last name seen), `deskLoad` (the LOAD and XRUNS tiles, on a
plate of their own, never cut), `deskMode` (the lock, shown and held until
Play and Edit are built), `deskUndo` and `deskMessage` (the line tells,
never asks: an Undo the agent holds for an answer is asked on the Undo key
itself, "Undo?", a second press answering yes, eight seconds left alone
answering no). Master, Mute all and Undo are the rack's own calls. Closes,
on the desk, the review's observations 19 and 20 (the tiles crushed to "LO"
and "XR"), 22 (the rig's name has a `title` when cut), 24 (Muted said once,
on its key, and once on the line) and the raw program error in the header.
`tests/test_ui_desk.py`, new, 25 tests: the decisions, the screen (its
plates, Load never cut at 1280 and 1920 px, Master, Mute, Undo and its
second press, the line cut and never grown, a problem and the engine down
said without the raw text, a switch with /health naming no rig, the old
screens as they were), and `assert_holds` with its strict defaults through
muted, a problem, two problems, a plugin off, a question, a rig switching,
the engine down, the agent not answering, and unlocked then locked, on the
harder stand-in and the plain one: nothing moved, nothing scrolled, the
page the window's size throughout. Made sure the walk can fail: the Mute key
made 8 px narrower while lit, and it said so. Found while taking the
owner's screenshots and fixed: the agent keeps its record of a failed read
of Sushi after Sushi answers again, so the Engine lamp stayed red through a
switch that followed an outage; a failed read is now red only while /live
is failing, and past otherwise, in the Agent lamp's title. Not yet on the
desk: Start, Stop and Save (their places are kept), the restart Undo offers
after an undo that needs one, File changed and its Reload, dismissing a
problem, the visualiser's settings, a phone's width. Not run on the rig.
*(2026-12-02)*

**The desk's frame, PR #297's review.** Four faults and four smaller
things, each fixed with a test that failed before. **The Rig plate read
"Up 12 min" while Sushi did not answer /live**, where the rack says "Up,
but Sushi did not answer": it reads "No sound", red. **It was green while
muted**: a silent rig is never shown as healthy, so it is red then, as the
Mute key (the nothing-moves walk still finds nothing). **The Record lamp
was green whenever a rig was up**: it now reads GET /record, green only
when a take can be recorded, red for `no_recorder`, `recorder_timeout`, a
take that cannot be planned or GET /record refused, dark for `no_rig` and
an old run (`v1`, `panel`). **Any last error lit Agent red, and so the Rig
plate, for good**: the kinds are now read as `agent.py` records them. Those
it clears once over light a lamp while they hold (`lifecycle` the Agent's;
`live` the Engine's, or Record's for /record and /takes, a failed read of
/live only while /live fails; `master` and /health's `master_down` the
Engine's); the rest (`mute`, `request`, any other) are past: in the Agent
lamp's title, and on the message line once, for NOTICE_MS. **The group
holder's and the visualiser tap's exits lit Engine and Agent red**, though
the sound is as it was: now in their lamp's title and once on the line,
lighting nothing; the unit test that held the vistap's red was holding the
fault, and says the opposite now. **A held "Undo?" could act on another
step**: the second press sends the step held, by its number (the agent
refuses `changed`), and the key lets go when the next step changes or Undo
cannot be pressed; `undo()` takes that step, and keeps it when the agent
holds a press. **The held Undo's timer outlived leaving the desk** and
answered the rack's "Drop changes?": stopped on any change of screen, and
looked at again when it fires. **The line could show the agent's words**
("Not muted · 500 Internal Server Error"): it shows the page's own words,
the rest in its title, and the test reads the whole screen. With an amp,
**Links is dark until its links were seen made**. The desk's walk watches
30 parts, not the 31 said in the first report. `tests/test_ui_desk.py` has
37 tests. Not run on the rig. *(2026-12-02)*

**Play and Edit on the desk (`#desk`, the UI plan of 2 Dec, its fourth
step).** The Mode plate works. Play is today's lock on and Edit the lock
off: one flag under the lock's own key in this browser and one arming, so
the rack's and the stage's Lock button and the desk always agree, and the
rack's button is driven by the same decision (`modePress`), its behaviour
unchanged. Into Edit takes two presses of Edit within four seconds (the
first reads "Edit?", the line says "Press Edit again to edit", Play or the
time lets it go); back to Play, one press. One rule for what Play holds,
`PLAY_RULE` in rig.js, asked through `playRule` and `playHeld`: live in both
a dial, a plugin's light, Mute, the master, Undo, Record, the tuner, Save,
Start, Stop, dismissing, leaving a setlist; picking a song allowed with a
second press when it switches rig; everything else held, an unknown action
too. It holds all `lockRefusal` refuses on either screen, and what the rack
let through locked (channel volumes, switching rig, a plugin's other
controls, a channel's input, the rigs' management), which is the design
review's 4.1 asymmetry gone on the desk; `lockRefusal` stays for the old
screens until the switch-over. A held control stays in place, unlit and
`aria-disabled` but pressable; a press sends nothing and the line says
"Edit first", the why in its title. On the desk so far that is Undo, whose
step is held as what it takes back is (`undoAction`, `deskUndoHeld`: a
superset of what `undoButton` holds locked). Closes, on the desk, the
review's observation 21 and DESIGN-REVIEW.md 4.1. `tests/test_ui_desk.py`:
five decision tests (the presses, the rule and the owner's lists, Play
holding all the lock refuses, Undo steps), three on the screen (two presses
and one, kept across a reload, let go by Play and by time; the rack, the
stage and the desk agreeing whichever sets it; a held press said and not
sent), and the strict walk extended with Edit's first press, Edit, and a
press held in Play, on both stand-ins: nothing moved. Made sure it can
fail: the armed Edit key and the held Undo made narrower, and it said so.
Two assertions of #297's that pinned the placeholder Mode plate ("Play and
Edit come next", `aria-disabled`) now assert the working plate. Not run on
the rig, nor on a touch screen. *(2026-12-02)*

**Play and Edit: the review of PR #298.** No bugs found; six things put
right. The cross-check that Play holds all the lock refuses could not see
a missing row, since an action not in `PLAY_RULE` is held anyway: rig.js
now exports `LOCK_OPS`, every op `lockRefusal` refuses, which `lockRefusal`
reads first, and the test builds its list from it and asserts each has a
row of its own that says held (it failed with the `amp_on`, `switch` or
`move` row deleted from a copy, and with an op added to `LOCK_OPS` and no
mapping). The desk's tests no longer race the four seconds Edit's first
press stays armed: `window.SUSHI_TEST_UNLOCK_MS`, set by an init script
before the page runs, can only lengthen `UNLOCK_MS`, and the page never
sets it; the tests of the four seconds themselves leave it, and one checks
the first press really is let go by the time. The walk holds the first
press for its settle and asserts it was still armed when measured (it
failed with `UNLOCK_MS` cut to 300 ms in a copy). The time beside "Press
Edit again to edit" is the press's, set when it arms on any screen, not
when the desk was next drawn. The held Undo's title is the desk's words,
"move delay: held in Play, since …", not the lock's "Locked: …"; the rack's
Undo is unchanged, and the desk test from #297 that pinned "Locked: move"
on the desk now asserts the desk's words. "Edit first" goes when the
screen changes (it stayed, when the desk was shown again, in a copy
without the fix). `lockRefusal` of a name every object has, such as
`toString`, returned "Locked: undefined …"; it is null now, as it always
was for any other op it does not know. *(2026-12-02)*

**The rack on the desk (`#desk`, the UI plan of 2 Dec, its fifth step;
#280's points 1, 5 and 6).** The Rack region is filled. A tab per channel
and a third, Master, for the master's own plugins (the plan's item 12 puts
the master's chain there; its limiter is not shown yet); the open tab is the
rack's own, kept in this browser. Under the tabs a frame of fixed size holds
the open chain as rack units, eight showing: fewer plugins leave blank
plates, more scroll inside the frame, which never grows, and whose
scrollbar's room is always kept so a ninth plugin narrows nothing. A unit
is one fixed height with ears and screws: the name at the left, cut with an
ellipsis, all of it in its `title` (#280.5); up to three dials, each with
its value over its name beside it, as tall as the dial and centred on it
(#280.6); the light at the far right, at the same x on every unit (#280.1);
between the dials and the light, the room kept for the unit's keys (Move,
Remove, the pedal: the next step). Decisions in rig.js with their tests:
`deskDials` (the profile's phone priorities, else the first three of what
the rack's row shows, never the plugin's own BYPASS or Enable, which the
unit's light does, nor a control that cannot be set), `deskRackSlots`,
`deskDialAngle`, `deskLight`. A dial is a knob's gestures and calls
(`bindGestures`, `parameterIo`, `mixIo`), the light the bypass button's
call; both live in Play by the rule as it was (`playHeld` asked, nothing new
held). While the agent or Sushi does not answer, the chain last read for
the run stays. `tests/test_ui_desk_rack.py`, new, 20 tests: the decisions;
the light's x on all nine units of the harder rig and on the plain rig; the
long name cut; every dial's text centred on it; BYPASS not drawn on an
unprofiled plugin that has one first; eight with blank plates; nine
scrolling with the plate, the frame and the mix the plain rig's size; the
same POSTs and Sushi calls as the old rack's for a dial and a light; both in
Play and in Edit; and `assert_holds`, strict defaults, through a plugin off
from elsewhere and by its light, a long name added, Edit's first press,
Edit, the engine down and the agent not answering, on both stand-ins (made
sure it fails: names 12 px narrower while off, and it said so).
`test_ui_desk.py`'s check that every region is an empty frame now leaves the
Rack out, which is filled. Not run on the rig. *(2026-12-02)*

**The desk's rack: PR #299's review.** Two faults, a flaky test and a gap.
The focus was put back by place, so a plugin removed from elsewhere left
it on the plugin that took its place (Space then switched the octave), and
one moved dropped it; it now follows its plugin by name to its new place,
and goes with a plugin removed. The rack drew its chain before the profiles
answered and while another rig's plugins were read, so every load drew
plain dials and then reordered them (a drag aimed at Drive turned Tone);
it now holds the chain back where the rack's chain does (`profilesDue`, and
`chainReading`, the rack's own condition, now one function both ask),
showing the chain last drawn for the run or blank plates meanwhile.
`test_dials_and_lights_work_in_play_and_in_edit`, which that made flaky,
waits for the profile's dials too. New tests: a refused dial and light
marked failed with "Refused: " and the reason in the title, cleared by the
next good send; the focus following a plugin moved and leaving one
removed; the dials drawn once with /profiles answering a second late, and
on a switch to a rig whose plugins are slow to read (each of the three
fails on the code before); and the rack's walk now also checks which plugin
and which dials are in each place in every state it measures. 24 tests;
the file passed six runs in a row. *(2026-12-02)*

**A rack unit's keys on the desk (`#desk`, the UI plan of 2 Dec, its sixth
step; #280's points 2 and 4).** In the 152 px PR 5 kept between a unit's
dials and its light, nothing else moved: **Move** up and down, stacked;
**Remove**, on every unit, the plugin on or off; and the **pedal**, a round
key with the light's diameter, edge and shadow, beside it, its treadle (the
same 2 px stroke as the design) grey while no pedal control is on the plugin
and lit in the light's own colour, with its glow, while one is. Each is the
old rack's own: Move sends the old row's step (`move`), Remove the old
row's Remove (`removeUnit`, one Undo step each, the last plugin of a channel
leaving eight blank plates), and the pedal key opens the old row's pedal
panel (`pedalPanelIn`, split out of `pedalSlots` with `pedalToggle`, the
rack unchanged) in a popover laid over the rack under its unit, its right
edge at the key's so the lights stay in sight, above the unit where there
is no room below; Escape, a press outside, the key again, Play, or the frame
scrolled close it, and an assignment's answer is said on the message line.
`move` and `removeUnit` now return the agent's answer, for the key to mark a
refusal (`failed`, "Refused: " and the reason in its title, as a dial; the
next press of that key that goes through clears it); the focus goes back to
the pedal key after an assignment by `[data-pedal]`, the rack's badge or the
desk's key. How each key reads is rig.js's, `deskUnitKeys`, with its tests:
at a chain's end the impossible Move is off in place (`aria-disabled`, not
`disabled`, so the focus that followed its plugin there stays), its reason
in its title; on a rig with no pedal board the pedal key is off in place;
in Play all three are held through `playHeld` (move, remove and pedal were
already in `PLAY_RULE` and `LOCK_OPS`, a test now says so), pressable, a
press saying "Edit first". The desk reads GET /midi as the rack does. Past
eight plugins the tab row says "+N more" at its right, in an 88 px place
kept empty at eight or fewer, its title how many in all (`deskRackCount`,
the owner's, 2 Dec). Move's keys are 44 px wide but 24 px tall: two 44 px
keys do not fit in a 56 px unit. `tests/test_ui_desk_keys.py`, new, 19
tests: the decisions; the keys' places and sizes on all nine units, the
pedal's equal to the light's; Move, Remove and an assignment sending the
same POST bodies and Sushi calls (and writing the same rig file) as the old
rack's; Remove on a plugin on and off with one Undo; a channel's last
plugin; Move's ends; the focus following a move; the pedal's two states and
its popover; the popover's closing; all held in Play and live in Edit; a
refusal on each key; and `assert_holds`, strict defaults, through Play, a
plugin moved, one removed and undone, and (with the stand-in's pedals) the
popover open and a pedal assigned, on both stand-ins. The rack's walk in
`test_ui_desk_rack.py` watches the four keys of every place and the count
too, and two count tests are there. Made sure the focus and Play tests can
fail: with the move keys' `data-focus` taken out, and with the Play check
taken out of a press. `test_dials_and_lights_work_in_play_and_in_edit`
asserted nothing in the rack was held in Play; it now asserts no dial or
light is, and that in Play exactly the keys are. The new file passed five
whole runs in a row. Not run on the rig, nor on a touch screen; the
popover's above-the-unit placing and its closing on a scroll of the frame
are not tested; a refusal for unsaved work offers Save & assign on the
rack's activity zone, which the desk's line cannot, so on the desk it only
says it. *(2026-12-02)*

**A rack unit's keys: the owner's changes and PR #300's review.** **The
pedal key's icon is a gear**, eight teeth round a ring and a hub, in the
same 2 px stroke, grey while no control is on the plugin and lit as the
light while one is; the key is the light's size, edge and shadow as before.
**A plugin is moved by dragging its unit's ears** ("Drag should be on the
ends of the pedals as they fit in the rack"); the Move keys are gone, and
the 52 px they had are left empty, so Remove, the pedal, the dials and the
light are where they were. The ears have a grip between their screws, a
hit area 54 px tall reaching past each into the gap beside it (32 px wide
on the left, 26 px on the right; the light and the name are not covered),
`cursor: grab` in Edit and not in Play, and "Drag to move" in their title.
Dragged (pointer events), the unit lifts and follows the pointer and the
others make room (transforms only, so no box moves); dropped inside the
frame, the plugin goes to that place by the old rack's own call, POST
/live/move, a step at a time, since the agent has no move to an index.
**One drop is one Undo step**: `history.py` now keeps a run of one
plugin's moves within two seconds as one entry, as it keeps a fader's
drag, undone step by step, newest first (`test_agent_undo.py`: the merge,
and one Undo taking back a plugin moved two places; both fail without the
change). Two quick moves of one plugin on the old rack are now one Undo
step too. Escape, a drop outside the frame or a press with no drag sends
nothing; past eight, the pointer near the frame's top or bottom scrolls
it; a drop below the last plugin puts it last; the places stay as drawn
until the chain is the one the drop asked for, so nothing is drawn halfway.
The left ear is focusable: ArrowUp and ArrowDown move a place and the focus
follows; at a chain's end its title says why. In Play a press, drag or
arrow on an ear says "Edit first" and moves nothing. Decisions in rig.js
with their tests: `deskUnitKeys` (its `ear`), `deskDropIndex`,
`deskMakeRoom`, `deskMoveSteps`, `chainAfterDrop`, `deskDragScroll`.
**Ticks round each dial** (the owner's): eleven, at 0, 10 … 100 % of the
pointer's 270° (`deskDialTicks`), those at 0, 50 and 100 % longer and in a
lighter grey (`--dim` over `--lamp-off`); inside the dial's 36 px box, its
face shrunk from 36 to 26 px, so the box, the text beside it and the unit
are as they were; they fade with the dial when the plugin is off. The
review's findings, each with a test that failed before: **Remove was dead
for five seconds after Remove and a quick Undo** (a done remove was kept
until it expired): it is forgotten once its plugin is gone from the
chains, as the rack's row does; **the test meant to catch it could not
fail** (a click waits out `aria-disabled`): it now looks at the key first,
briefly, and failed on the code before; **the keyboard could leave the
pedal popover open, and Shift+Tab from it landed on the last unit**: the
focus leaving the popover or its key for anything else closes it,
Shift+Tab from its first control goes to its key and Tab from its last to
the unit's light; **a pedal panel opened on one screen opened on the
other**: a change of screen closes it. **The CI failure** at 93406c3
(`test_the_pedal_key_opens_the_old_rows_panel_and_assigns_as_it_does`):
the wait that timed out was the stand-in board's press turning the
overdrive off, on the old rack's side, which pressed as soon as the rig
file was written; the agent writes the file and only then follows it with
its bindings (`_midi_sync`), so a press in between is not heard. A probe
that slows `_midi_sync` by half a second loses the press every time in
that order, and hears it when the test first waits for the agent's answer,
as `test_ui_midi_assign.py` does; the test now waits for it. That test
passed 20 runs alone; `test_ui_desk_keys.py`, 28 tests, five whole runs.
Made sure the drag, the held drag and the quick-Undo Remove tests can
fail: with nothing sent on a drop, with Play's check taken out of a press
on an ear, and with the fix for the review's bug taken out. Not run on
the rig, nor on a touch screen; the drag is pointer events and was driven
here by the mouse only. *(2026-12-02)*

**The desk's units, after the second review of their ears** (#300). Three
fixes, each with a test that failed on the code before. **Tab from the pedal
popover's last control did nothing where the unit's light was disabled**
(Sushi not saying whether the plugin is on): the focus was sent to the
light, which cannot take it, so the Tab was lost and the popover stayed
open; it now goes to the next control that can take the focus after the
key (the next unit's ear), and the popover closes. **An Undo pressed while a
drop's steps were still going could take back part of the run**: the
agent keeps one plugin's quick moves as one step, so Undo took back the
steps landed and the next with them, and the last landed after it as a new
step; while a drop sends, the desk's Undo is held, "Moving NAME…" in its
title (`deskUndoMoving`), and a press sends nothing. **A drop's run could
outlast the rack's nine-second hold**: the rack was then drawn afresh
half-way through, and a refusal after that was not marked on the ear; the
hold now lasts until the run ends, each step given nine seconds to answer
(the safety net, should the agent stop answering), and the answer of the
step the run stopped on is marked whether the hold lasted or not; tested
with two steps each 5.5 s late, the second refused. Found while testing:
an agent slower than two seconds between one drop's steps still splits it
into more than one Undo step (`history.py`'s window), as said before; the
Undo test keeps its steps under that. **The CI failure** at 367c242
(`test_the_desk_is_its_own_screen_with_six_plates_and_three_empty_regions`:
the Rack region read as its legend alone, no tab): the rack's tabs are held,
as its chain is, until /profiles first answers (pull request 5), and the
test read the region as soon as the Rig and Load plates were drawn. A probe
that makes /profiles answer 1.5 s late fails it every time as CI did, and
one making /live late does not; the test now waits for the first tab, and
checks what it did. That test passed 20 runs alone; `test_ui_desk.py`,
three whole runs. No other desk test reads the rack before waiting for it.
Not run on the rig. *(2026-12-02)*

**The desk's panel** (#280's point 3). A unit's **More** key, in the 52 px
the Move keys left (40 px and the 12 px gap, so the dials, Remove, the gear
and the light did not move), opens **one panel over the rack**: from the
frame's left edge to 8 px short of the More keys, the frame's full height,
so every unit's More, Remove, gear, light and right ear stay in view and
pressable, and More again or another unit's More works without closing
first. Nothing outside it moves. Its head is the plugin's tape, its name
(cut, all of it in the `title`), its own light and Close; a hidden tab slot
waits for the later tabs. Its body scrolls inside it, with **all the
plugin's controls, on or off**, drawn by the old row's `detail` with the
desk's dial (ticks, and a value to type into) for a knob and the old row's
switch and selector, styled for the desk; the profile's hidden ones are
behind an All of the desk's own, never the old row's. The plugin's pedal
settings follow, by `pedalPanelIn`; an assignment there leaves the panel
open and the focus on the select. Closed by Close, Escape, More again,
Play, the plugin removed, another tab, another rig or another screen; kept
by the plugin's name, so a moved plugin keeps it (`deskPanelKept`, rig.js).
The focus goes to Close on opening and back to More on closing; Shift+Tab
from its first control is More, Tab from its last goes on to what follows
More, and the dials and left ears it covers are `inert` while it is open.
The panel's Tab handler listens on the way down, since a value field stops
its keys from reaching the panel (found by the focus test). In Play, More is
held through the Play rule's "panel" row (`deskMoreKey`), which was already
there; `LOCK_OPS` is unchanged, since the old rack's row opens locked, and a
test says so. `tests/test_ui_desk_panel.py`, new, 21 tests: the decisions;
the old row's controls, headings and value fields matched one for one for
three plugins on each stand-in, profiled and not, with All; a dial, a typed
value, a switch, a selector and the light sending the same POSTs and Sushi
calls as the old row's (over a test profile for MDA Delay with a switch and a
selector, since no shipped one over the stand-ins has them); a bypassed
plugin's panel; Play; the focus; following a move and closing on five
causes; a refusal on a dial, a switch and a selector; the pedal; the
scroll; and two `assert_holds` walks, strict defaults, of what the panel does
not cover and of its own head. The rack's walk watches More on every place,
and adds More pressed in Play and the panel opened and closed. A panel open
cannot be in that walk: it covers names and dials, which is what it is for.
Three keys tests were changed for More: the room the Move keys left is no
longer empty, and in Play More is held too. Made sure the Play test fails
with More's Play check taken out and with Play no longer closing the panel,
and the follows test with the panel kept by place. The new file passed five
whole runs in a row. Not run on the rig, nor on a touch screen; the panel
was not seen with a rig's pedals in a screenshot, only in its test; a header
light Sushi says nothing of is skipped by Tab by the same rule as the rack's,
but no test makes one. *(2026-12-03)*

**The desk's left column: Tuner, Song and Record** (the UI plan's eighth
pull request; the review's observations 31, 33, 34 and 35). The empty
frame under the top row is three plates, each a fixed size, drawn from what
the stage reads and making the stage's calls; the decisions are rig.js's,
with their tests: `deskTuner` (over `tunerView`), `deskSong` (over
`songBand`), `deskRecord` (over `recordBar`) and `takeShort`. **Tuner**:
the note big in the serif, its octave, the cents signed and a word, and a
needle over −50 to +50 cents with the ±3-cent box; only the needle moves.
The stage reads GET /tuner whenever a rig is up and draws it big only while
muted, which was drawing, not a reason to read less: the desk shows it while
a rig is up. **Song**: "3 / 12 · friday-crown", the song in the serif,
"Next · song" and **Next**, which posts what pedal C's press does (POST
/rig/setlist/next, the agent's `_song_change` "next"), said on the line as
the stage says a song change. The old page had no Next key, and C never
asks twice, so Next is one press in Play and in Edit (the Play rule's new
"next" row, live); picking from the list keeps its second press. With no
setlist the plate keeps its size, says "No setlist", and Next is held in
place with the reason in its title (observation 31). **Record**: one key,
Record, and Stop while a take runs, red and lit, in the sans, its detail in
the title ("Stop the take, NAME. Nothing is lost."); no rig Stop here
(observations 33 and 34). The well says the state once ("Ready · take 02",
"Recording · take 02"), the time, a standing meter a stem from the stage's
GET /record/levels in a box of its own, and stems and space. Record and
Stop post what the stage's record bar posts, with the agent's take name, in
Play and in Edit, since the stage recorded locked. Where nothing can be
recorded the well says it in a word or two and the reason is in the titles,
once (observation 35), and Record is held in place. **The owner's decision
of 2 Dec**: the Status plate's Record lamp is red whenever a rig is up and
the recorder cannot record, an old run's (v1, the retired panel's) and one
with no take that can be planned included, which were dark; dark only with
no rig, or before GET /record is read (`deskLamps`, its tables in rig.js).
The stage's Record button passed its click to `recordStart` as the take's
name once `recordStart` took one; it passes nothing now.
`tests/test_ui_desk_left.py`, new, 23 tests: the decisions and the lamp;
the plates' places, fonts and tabular figures; the tuner following the
stand-in's guitar; Next against C on the stand-in's FBV, the same switch and
song after each, the same call; Next and Record in Play and in Edit;
Record and Stop against the stage's record bar, the same POSTs and take,
neither an Undo step; the meters; no setlist, no recorder and an old run,
held with why, a press saying it and sending nothing; the focus kept on a
key while it redraws; and an `assert_holds` walk, strict defaults, of 28
parts through the tuner's values, recording on and off, no recorder, a song
changed by Next, no setlist, and Edit's first press and Edit. Four tests in
`test_ui_desk.py` changed for the lamp: the Record lamp's own test now
expects red for an old run and for no plan; the screen test, whose
stand-in run is an old one, expects Record red and the Rig plate's well
"bad" before it routes GET /record to a ready recorder and checks the rest
green; and the problem and last-error tests, which want only the lamp they
light red, route GET /record to a ready recorder first. None was loosened.
Made sure the tests fail with Next posting /rig/setlist/back, the old run's
lamp dark again, Next or Record refused in Play, a key `disabled` while it
works, Next or Record not held, the needle not drawn, and the cents or the
take's well not fixed in width. Not run on the rig, a real FBV, a real
string or a touch screen. *(2026-12-03)*

**The desk's left column, after its review** (#302). Two faults and five
nits. **A sharp note was cut**: the note's box (104 px) was narrower than
"C#", "D#", "F#", "G#" and "A#" in the serif at 84 px; the agent names a
sharp "#" (tuner.py's NOTE_NAMES), D# the widest at 121 px. The box is 124
px, the octave beside it and the cents and word narrower (96 px), all
still fixed. **A stop left Record held, "Asking"**: `recordStop` set the
record read to nothing until GET /record answered, so the bar was
"unknown" and a quick press of Record recorded nothing. A stop the agent
accepted now keeps the bar ready, its stems, space and names as last read
(`recordStopped`, rig.js); the stage's record bar shares the path, and its
tests pass. Nits: Record and Stop keep their one word in the 84 px key while
a take starts or stops ("Starting…" had been ellipsed), the well saying the
rest; Next is held while the agent is busy ("Waiting", the line saying
"Busy…"), where it had posted and been refused; the old rack's zone says a
desk Next in its own words, the desk's line in the desk's; the Record key
has no `aria-pressed` ("Stop, pressed"); and the no-recorder test waits for
what a press says, and a round trip, before it finds nothing sent. Tests:
a sharp fits (every name the agent sends, in the box's own font), a sharp
added to the walk; after a stop with GET /record held back, the key is
never held nor the well "Asking", and Record pressed at once starts the
next take; no key cut in any state, a start and a stop held mid-way;
Next held while busy; the rack's words; and the stop's and busy's
decisions. Each failed with its fix taken out. The Play and Edit test of
Record waits for Record not held, as asked, but passes on the old build
too, the held moment being short; the quick-press test is what holds it.
*(2026-12-03)*

**The desk's mix** (the plan's ninth step; the review's observations 15,
16, 18 and 50). The Mix plate, right of the rack, is a strip per channel,
two in sight, each a fixed 55 px: the name in the serif, cut, all of it in
its `title`; a vertical fader (a 6 px track, the accent's fill from the
bottom, a 24 px cap); its level in a well; and More, a 44 px key. One
channel leaves a blank strip in the second place; three or more scroll
sideways inside the plate (a strip a wheel notch, no scroll-snap, which had
moved the frame as a channel came), "+N more" in the plate's head. Strips
are kept by their channel's name and reordered by moving only what is out
of place, so nothing else moves and the focus stays. Left of each fader a
6 px lane the fader's height is kept empty for the blend's cuffs (the
twelfth step). **The fader is the old strip's**: the same scale, sticky
whole dB and keys (`volumeKey`, which the old fader now uses too), and the
same call, POST /live/parameter for the send's gain through the same
sender, the newest value winning, sent as it is dragged, so a drag is one
Undo step. **Play holds the faders and More** (the Play rule's
"channel_volume" and new "channel_panel" rows), in place, faded, a press
saying "Edit first"; a fader a MIDI blend drives is off in both modes
(`deskFader`). **More opens the panel over the rack for the channel**:
input (Change input's pickers, Apply), order (Left, Right: the old move up
and down), Load (and With amp), Remove, and the channel's pedal settings,
each key making the old strip's call and saying its words on the message
line; a key that can do nothing now stays, `aria-disabled`, and says why
(`deskChannelKeys`). The panel is kept by its kind and name
(`{kind: "channel", name}`; a key with no kind is a plugin's), so a plugin
and a channel may share a name. **Remove asks on its own key**: a first
press arms it in place, red, "Sure?", the line saying what goes; a second
removes; it lets go after 8 s, on Escape, or as the focus leaves
(`deskArmPress`, new: neither page had an arm-then-act rule). Where the
agent asks again (a restart, unsaved changes, MIDI naming the channel) the
key arms again, "Restart?" or "Drop?" (`deskAskOf`); With amp asks the same
way. Pedal labels are in sentence case, in the panel and the gear's popover
(observation 16). The desk now reads roles and every rig's channels while a
rig is up, as the old rack did, for Load's choices. Not built on the desk:
Reload. `tests/test_ui_desk_mix.py`, new: the scale, keys and wheel against
the old fader's POSTs; a drag sending as it goes and undone in one step;
Play holding the faders and More, mute and the master live; the panel's
focus, Escape and closing for Play, a rig switched and the channel removed;
a plugin's panel and a channel's told apart; Change input, Left, Load and
Remove against the old strip's calls; Remove armed, let go by time, Escape
and blur, and armed again by the agent's question; MIDI dropped on the
armed press; 1, 2, 3 and 6 channels; and an `assert_holds` walk, strict
defaults, over the plate and all the desk but the rack, through a fader
moved, −60 and +6, Play, a channel's panel, Remove armed, a long name and
six channels. Two old tests changed: `test_ui_desk.py`'s screen test
expected the Mix plate to say only "mix" and now expects its legend and
the first strip's name; `test_ui_desk_panel.py`'s Tab test clicked the Mix
plate's centre, "which has no control yet", and now clicks its legend,
since the centre is a strip. Neither was loosened. Not run on the rig, a
touch screen or a real MIDI blend. *(2026-12-03)*

**The desk's mix, after its review** (#303). Six findings. **A drag sent
the same level again**: whether the level had changed was asked with `===`
against the level worked back from Sushi's gain, which most tenths of a dB
do not give back exactly (−58.4 is −58.39999999999999), so a pointer moved
across at −12.3 sent −12.3 at every move. A drag now sends where the
well's tenth changes (`deskFaderMoved`). **The Input picker kept an undone
choice**: the draft was taken once an opening, so after Apply and Undo the
picker still held keys-in and Apply would redo it; the draft now follows
the file's input whenever that changes, and is kept while it does not
(`deskInputDraft`). **The focus test passed without the refocus**: it now
moves vocal's strip before board's, so the strip is taken out and put in
again. **The focus after a removal went to the oldest strip**, not the
first shown, and could stay out of sight: it goes to the first strip on
the screen, scrolled into the plate's sight. **Load, With amp and Remove
did not wait for a rig starting, stopping, switching or restarting**, as
the old strip's do: they are held, busy, their `title` saying what is
under way. **An armed key that could no longer act** (the file read again
making it the last channel, a restart) kept the line asking for its
second press: it lets go (`deskArmKept`). Each has a test that fails with
its fix taken out. *(2026-12-03)*

**The desk's library** (the plan's tenth step; the review's observations
14, 38 to 42, 43 and 45). Rigs, Setlists and Plugins, three tabs of the
panel over the rack, which for them takes the rack's whole frame. The Rig
plate's name opens Rigs, the Song plate's well Setlists, and a new **Add**
in the rack's head (between the tabs and the count, the head now 44 px)
Plugins (`deskOpener`); the panel follows its opener in the keyboard's
order, the focus on its tab, the arrows along the tabs, Escape back to the
opener. Each tab makes the old page's calls through the old functions:
Start, Switch, Delete, New rig (the New rig screen's form, its width's
reasons in its title), Save as and Revert (`deskRigRows`, `deskRigFile`,
`deskRevertKey`); a setlist picked, Go, Up, Down, Remove, a song added at a
place, Leave, a new setlist and Delete (`deskSongKeys`,
`deskSetlistKeys`; the setlists named alone, observation 40; a rig's songs
in words, observation 42); the Library's plugins by kind, searchable, Add
at the place chosen (`deskAddPlaces`, `deskPluginKey`; `addFrom` split so
the drawer and the desk share `addPlugin`). **Play** holds every key that
changes a file or the rig's shape, the reason in its title; Start, Leave
and Go are live, and the openers but Add (a new "library" row in
`PLAY_RULE`, live). **The one rule for "are you sure?"** is checked
against history.py: Switch is no Undo step, so it asks on its own key
(`deskArmPress`, "Switch?"), in Play and in Edit. Go on a song is no Undo
step either, but never asks (the owner's decision after #304's review,
below): one press, switching rig where it must. Delete (a `bin` step: the design
review's 4.2 listed it as not undoable, and it is), Revert, New rig, the
setlist edits and an add act at once; Save as too, which Undo cannot take
back but which loses nothing. A revert the agent refuses arms its key with
the question. Rows are rebuilt only when what they list changes, the rest
drawn in place. Not built: Stop and Save in Rigs (the Rig plate's, the
eleventh step), Save as's restart offer, dragging songs and rigs.
`tests/test_ui_desk_library.py`, new, 15 tests: rig.js's decisions; the
openers, focus and Tab order; Play's holds, each press refused and nothing
sent; a song going at its first press (a second press where it switched
rig, until the owner's decision below); the old page's
calls, with Undo; and an `assert_holds` walk. Each failed on a build
broken for it; the rows' rebuild (drawn in place) had no such test until
the review below. Two old tests changed: `test_ui_desk_rack.py` counts the
rack's held keys in Play with Add, and asserts Add held; the pedal
popover's "press outside" in `test_ui_desk_keys.py` moves from the Rig
plate's name, now a key, to the Load plate's figure. Neither was loosened.
Not run on the rig or a touch screen. *(2026-12-03)*

**The desk's library, after its review** (#304). Seven findings. **Tab
reached the rack's keys under the library**: only the dials and left ears
were made inert, so Tab from the panel's last control landed on a hidden
unit's Remove; every unit is now inert while the library shows.
**The Song plate opened the setlist last looked at**, not the one a pedal
or another page had started, and Go on its song acted at once, changing
setlist mid-set: the plate opens on the setlist playing. Go on a song of
another setlist asked on its key ("Change?") for a while, and a song on
another rig "Switch?"; **the owner then decided Go on a song never asks**,
in Play or in Edit, whatever it switches: its first press plays, and its
title says what happens ("… on clean: switches rig from electric_board.
saturday is playing: this plays friday instead. Not an Undo step."). The
Play rule's "second" (a second press for a song that switches rig, in the
fourth and eighth steps' entries above) went with it: a song is "live", and
`playRule` takes no `switches`. Switch on the Rigs tab still asks
"Switch?". **A revert's question was lost** when another tab was
opened before the agent answered: the line says "Not reverted", and the
key asks it on the Rigs tab's return. **An opener closing the library**
gave the focus to the opener that had opened it; it goes to the one
pressed. **Add could not close its Plugins in Play**: closing wins over
the hold (`deskOpener`). **The desk's saves stayed "Reading…"** where the
rack's Revert… was left open for another rig; and, found by its test, a
rig with no saves stayed "Reading…" for ever: the saves' key, cut down
when the rows came to be drawn in place, told loading from empty by
neither. The seventh point, that rows are rebuilt only when what they
list changes, now has a test: a rig's channels read and a song becoming
the one playing keep the key and the focus on it. A save's age, drawn in
place too, has none (it changes by the minute). Eight tests, each failing
with its fix taken out; the revert test also waits for Undo to hold the
revert before pressing it, which one run in five did not.
**Tests changed for the owner's decision that Go never asks**, each
asserting the arm before and each now asserting the first press sends
POST /rig/setlist/play with the setlist and song, and the rig switching:
`test_a_song_asks_only_where_it_switches_rig_in_play_and_in_edit` became
`test_a_songs_go_never_asks_in_play_or_in_edit_and_its_title_says_what_it_switches`
(no `asks`, no `armKey`, an old-shaped arm not arming Go, the titles);
`test_a_song_on_the_rig_up_goes_at_once_and_one_that_switches_rig_asks_on_its_key`
became `test_a_song_goes_on_its_first_press_on_the_rig_up_and_on_another_in_play`
(Play: songs 1, 2 and back to 1 by one press each, the rig switching;
Next kept one press); `test_in_edit_a_song_that_switches_rig_asks_as_well`
became `test_in_edit_a_song_that_switches_rig_goes_on_its_first_press_as_well`;
`test_closing_wins_over_play_and_go_on_another_setlist_asks_only_to_switch_rig`
became `test_closing_wins_over_play_and_go_on_another_setlist_never_asks`
(the arm words are Switch's and the rest, no "change");
`test_the_song_plate_opens_the_setlist_playing_and_go_on_another_asks_only_to_switch_rig`
became `test_the_song_plate_opens_the_setlist_playing_and_go_on_another_plays_it_at_once`
(friday's song 2, on clean, while saturday plays: one press);
`test_nothing_moves_through_play_an_armed_key_and_a_song_playing` walks
"a song switching rig" where it walked "a song armed" (Switch armed is
still walked on Rigs). Three old tests asserted the Play rule's "second"
for a song: `test_one_rule_for_what_play_holds` (test_ui_desk.py),
`test_next_and_record_are_live_in_play` (test_ui_desk_left.py) and
`test_the_openers_open_their_tabs_and_only_add_is_held_in_play` now
assert a song "live", and that no row of `PLAY_RULE` is anything but
"live" or "held". The six first-press tests fail on this build with Go's
arm put back. Switch's and Revert's arm tests are unchanged. Two waits
found by running the file three at a time: the setlist test pressed Undo
the moment the deleted file was gone, when Undo still held "new setlist
saturday" half the time (it now waits for "Undo delete setlist
saturday"), and read a new setlist made but not yet written
(`write_new` creates, then writes: `songs_of` says "being written"); the
revert test's next bypass met the agent still busy with the Undo, and
asks again while the answer is "busy".
*(2026-12-03)*

**The desk's Rig plate** (the UI plan's eleventh step; #280.7,
observations 25, 32 and 44). The plate's two empty places now hold keys:
**Start or Stop** (84x64) left of the rig's name, **Save** (72x64) right
of it; the name still opens Rigs. Both go through the old page's calls
(`lifecycle`, `save`) and are live in Play, as they always were under the
lock (`PLAY_RULE`; none is in `LOCK_OPS`). **Stop asks on its own key**
through the desk's one arm rule (`deskArmPress`): "Sure?", red, the line
saying what a second press does; Escape, blur, the screen changing,
another key's question or 8 s let it go. Its label is "Stop", the rig's
name in its title (observation 32). **Start is one press**: the browser
keeps the last rig it saw up (`sushi-rig.last-rig`, localStorage in
try/catch; a rig started from a pedal or another page counts; with storage
refusing, kept for the page's life), and with no rig up the plate shows
that name and Start starts it. With none kept, or one config/rigs/ no
longer lists, Start is still "Start", never held (observation 44), and
opens the Rigs tab. **Save is lit** while the agent counts unsaved
changes; unlit it still saves; with no rig it is off. **A refused start
says what to do** (`deskRefusalWords`, `deskLifecycleWords`): POST
/rig/up's 409 carries no code, only `reason` (`up`'s warnings, then
`str(RigError)`), so the causes are read from the words the agent's code
writes: the interface missing (`no live port with alias '…'`, from
`patchbay.resolve_port`) is "Interface not connected · plug it in", the
title naming the device, what to press, and the agent's words whole; then
PipeWire unread, wiring refused, a rig or an old rig's group still up, a
state file unclear, another Sushi, the rig file gone, plugins or an amp
model missing, Sushi not starting, the machine file or rig file
unreadable, a timeout, busy, no agent; else "Not started ·" and the
agent's first words. The Agent lamp, lit by the agent's record of the same
refusal, says the same words on the line (`deskLastErrorWords`), so the
line does not change words at the next poll.
`tests/test_ui_desk_rig.py`, new, 22 tests: rig.js's decisions, the
refusals made by the real code (`prepare_rig` over the rig machine's
captured PipeWire graph with the interface's nodes taken out, and
`plugins_refusal`); the same POSTs as the rack's Start, Stop and Save on
fresh stand-ins; Stop arming and letting go; the kept rig, with storage
refusing; Save lit and unlit; refused starts through the agent's real
route; busy through the agent's real lock; Play; an `assert_holds` walk
(Stop armed, Save lit, no rig, a refused start, Play and Edit). Each fails
on a build broken for it. No old test changed; the library test's
docstring now points here. Not run on the rig, with a real interface
unplugged, or on a touch screen. *(2026-12-03)*

**The desk's Rig plate, after its review** (#305). **Stop let go of its
arm at once** where a channel's panel was open on a channel named as the
rig: the panel's keep-check (`deskArmKept`) read Stop's key ("stop", then
the rig's name) as one of its own; it now leaves an arm another part of
the desk set (its `panel`) alone. **Stop's second press stopped whatever
was up**: the page's /health is up to a poll old, and POST /rig/down names
no rig, so a pedal's switch between the presses stopped the other rig and
said the first one stopped. The press now asks GET /rig first and stops
only the rig armed for, else "Rig changed · not stopped" (`deskStopRecheck`);
a switch between that answer and the POST is still not caught. **Another
tab's last rig** now reaches this one through a `storage` listener, as
dismissed problems do. **The interface's alias in double quotes** (Python's
repr of one holding "'") is read too. **The Agent lamp gave a refused
start's advice ("plug it in") with a rig up** (started from the CLI, say):
with a rig up it says its own words for all but a refused stop, and the
agent's `also` is kept in its item's title. **Save counts this page's own
start, stop or switch as busy**, as its comment said. **A kept rig is a
name the agent's `CONFIG_NAME` takes.** **Start**, pressed while the rig's
name had Rigs open, now takes the panel over, so Escape returns to it, and
carries `aria-expanded` beside its `aria-controls`. New tests: the arm let
go when the rig stops or switches elsewhere and when another key asks;
the refused start's page item and the lamp's each seen alone (the polls
held without the agent's record, then let through); Save's second press
waits for its answer. Nine new tests in `test_ui_desk_rig.py` (31 in all),
each failing on a build with its fix taken out; no old test changed. The
intermittent "'NoneType' object is not iterable" warning is an
`unraisable` one, not a test's: an agent-server socket transport left
unclosed at a stand-in's teardown is collected later, and its `__del__`
calls asyncio's `Server._detach`, whose `_wakeup` had already run (Python
3.13's `base_events.py`). With these tests it is seen in most runs of
the file, reported against the test after the two-tab one; a script
repeating that test's steps 30 times saw it once, with or without a yield
after the runner's cleanup, so the fixture is not changed. Not fixed.
*(2026-12-03)*

**The desk's amp and the master's limiter** (the plan's pull request 12,
its first part: the rack side; the review's observation 29). **The amp**,
where the running rig has one, is a unit pinned at the head of the chain
the old rack puts its card on (`placeAmp`): "Amp" over its model's name,
cut, its file and what the model calls itself in the `title`; its two
levels as dials with the old fader's call and key (POST /amp/parameter),
live in Play; a light that only shows, since the amp has no switch; and
More, held in Play, which opens the panel on the model, the old card's
notes, every level with its value to type, Quality shown, and the picker,
whose Load makes the old picker's call (POST /amp/model) after
"Restart?". A rig with no amp is offered **Amp on** or **Add amp** in the
panel of the channel the amp would play in front of, each asking first,
and asking again ("Drop?") after a refusal over unsaved changes. **The
limiter** is pinned at the foot of Master, the old tab's read-only line
short on it ("−1.0 dBFS ceiling · not set from here", "Bypassed · restart
the rig", "None · restart to put it in") and whole in its `title`; the
master's own plugins were already units there, the limiter left out
(`rackModel`), so that much of #135 was complete. Each pinned unit takes
one of the eight places, so the chain beside it has seven and scrolls past
them, and the frame never grows. Calls are the old page's; none is new.
`tests/test_ui_desk_amp.py` (20 tests) holds it, with an `assert_holds`
walk over the amp's unit and the Master tab. Not every behaviour fails a
browser test when broken: that Amp on and Add amp are held in Play is
checked only by the rig.js test (`playHeld`), since in Play no panel is
open to show them; and "Drop?" after a refusal over unsaved changes is
tested nowhere (see below). The review's corrections follow in the next
entry. **One old test changed**:
`test_ui_desk_rack.py`'s
`test_the_rack_shows_the_open_chain_as_units_and_a_tab_per_channel_and_master`
expected eight blanks on Master; it now expects seven and the limiter,
which is what this change puts there. Not run on the rig: what a model
change sounds like, how long the amp is silent, Carla's own refusals,
and the "Drop?" path, which no stand-in refuses. *(2026-12-03)*

**The desk's amp and limiter: the review's corrections** (the plan's pull
request 12, its first part). **The amp's tab** is decided from /health's
word that the rig has an amp, the roles and the rig's file, a bounded
while (`placeAmp`), not by the old card, which GET /amp answering busy
hides and which then gave the first channel: on a rig whose guitar is
not its first channel the amp no longer stands a moment on the vocal's
tab. Its place is kept by run, the last four, not in one slot; the
overwrite that slot allowed was not reached (the desk drops the chain
whenever it is held for a new run), so the frame-by-frame walk through a
restart and a switch guards it but passes with one slot too. **A dial's
value on a unit** is its number alone ("23", "−3.0"; `deskDialText`),
all of it in the pair's `title`, the dial's `aria-valuetext` and a
panel's typed field; the amp's levels are "Input" and "Output" on its
unit (`deskAmpLevelName`). **An armed Load** is let go when the model
changes underneath it (`arm.over`), and its press goes by the key's own
`armed`. **The limiter** says "Ceiling not read" where Sushi has not
given its threshold, rather than the rig's −1 as if read; the old page's
line is unchanged. **A light that only shows** is flat and set in, as a
well is. New tests, each failing on a build with its fix taken out: the
amp on the guitar's tab where it is not the first, steady and with the
agent busy; the restart and switch walk; the dial texts in rig.js and no
value or name running past its room on the amp's unit and the harder
stand-in's units at 1280x800; Load let go by the focus leaving, by its
eight seconds and by a model loaded underneath; the limiter's unread
ceiling; the shown lights' shadows. `tests/test_ui_desk_amp.py` now
holds 29. **Changed tests**: the amp tests' expected unit values lose
their unit ("−3.0 dB" to "−3.0") and its names are "Input" and "Output",
which is what the change shows; `test_in_play_the_offer_is_held_and_says_edit_first`
never checked the hold and is renamed
`test_play_closes_the_channels_panel_with_amp_on_armed_and_sends_nothing`,
its assertions unchanged (the hold of Amp on and Add amp in Play is the
rig.js test's alone). **Not done**: More stays 40 px across. The unit's
key room is 152 px, More 40, Remove and the pedal 44 each at 52 and 108
px into it with 12 px gaps, and `test_ui_desk_keys.py` holds every one of
those; 44 px needs a wider room (the name and dials move) or narrower
gaps (Remove and the pedal move). **Not tested**: a dB-profiled plugin's
dial on a unit (no stand-in shows one; the amp's dB levels and a
reverb's "23 %" are covered); "Drop?"; the rig itself. Plugin units'
own long names ("Semitones", "Room size") are still cut, as before.
*(2026-12-03)*

**The desk's Takes, Pedals, Messages and Help** (the plan's pull request
12, its second part; the review's observation 26). Four tabs join Rigs,
Setlists and Plugins in the panel over the rack, seven in the head's one
row at 80 px each (the panel's name and light, which the library never
showed, give their room up). **Openers**: the message line opens
Messages, the Record plate's well opens Takes, the Status plate's Pedals
lamp opens the pedals list. Each is a key with no words laid over the
part (`deskHitKey`), so the part keeps its place, size, words, title and
roles; the pointer presses the part itself, the key is the keyboard's
and the reader's; the lamp's key is a thumb high, into the plate's
margin. Help has no opener: it is the tab row's last tab. **Messages**:
the rig's problems, each with Dismiss by the old x's rule and storage
(#261), so the old rack hides it too; Show hidden; "All hidden" where all
are. Then every message the page keeps, the line's own and its past (the
desk now keeps the past as the old zone does), each with its time and
the whole of what it said, wrapped, never cut; Dismiss on one its region
can take back. **Takes**: the folder and Open folder (off, "Not here",
from a phone), the old player's takes, each stem to play or save (GET
/takes when the tab opens, again on Read again and after a stop while it
shows). **Pedals**: the old PEDALS: device, each control's light, job,
"Every rig" and value, an old line's Drop. **Help**: eleven guide pages,
`?from=desk`, whose Back now returns to the desk (`guide.BACK`). **Play**:
every tab opens; Dismiss, Show hidden, Open folder and the takes are
live (the takes have a `PLAY_RULE` row, "live"; none is in `LOCK_OPS`);
Drop is held as every pedal edit is. Nothing asks. Calls are the old
page's; none is new. `tests/test_ui_desk_tabs.py` (17 tests) holds it,
two `assert_holds` walks among them; each of 20 behaviours broken in turn
fails a test. **Two old tests changed**: `test_ui_desk_library.py`'s
`test_the_openers_open_their_tabs_and_only_add_is_held_in_play` asserted
the three library tabs and now asserts all seven in order;
`test_ui_desk_left.py`'s
`test_the_column_is_three_plates_in_the_mock_ups_places` asserted one
button on the Record plate and now asserts two, Record and the well's
Takes key (by class, `data-opener` and name, and that neither reads
Stop). **Not built**: the old pedal result's offer to restart; the old
Broken band's fixes. **Not run** on the real rig or with real FBV pedals.
*(2026-12-03)*

**The desk's Takes, Pedals, Messages and Help: the review's
corrections.** A red lamp's message has one id while its fault lasts
(the lamp and each fault's kind, not its whole title, which changed each
poll with a stuck-call count and filled the 20-message past, pushing real
messages out). Dismissing "Takes not read" takes it off the desk's line
only; the old player's failure stays. A stem playing pauses once the
Takes tab stops showing. `readTakes` asked while a read is out reads once
more after it (the old page too; its tests pass unchanged). A drag, a
click ending a selection, and a double click leave the panel as it was.
The line's live region is its words alone, not the key over it.
"No takes", "Nothing yet", "Elsewhere" replace this change's longer words.
`tests/test_ui_desk_tabs.py` now holds 22; each fix's test fails without
it. Not testable here: a click ending a selection on the line, since the
desk's text cannot be selected (`.desk-screen`'s `user-select: none`);
pausing on a change of screen beyond what the browser does for an element
taken out of the page. *(2026-12-03)*

**The rest of the desk's twelfth step: the blend's cuffs, Reload, the
visualiser's settings and the amp's model bar** (the plan's pull request
12, its third part; the review's observation 27; the owner's request of
3 Dec 2026). **Cuffs**: a blended channel's strip has the old strip's
cuffs in the lane PR 9 kept left of its fader, upright (heel at the
foot), with the same limits, keys, stacked-cuff pick and call (`cuffCall`
through the old pedal assignment), sent once let go; a channel in no
blend has none and its lane stays empty; held in Play as the old lock
holds them. Each is 44 px across and 28 px along the travel, as the old
page's are turned upright. **Reload**: in a channel's panel, beside Order,
the old activity zone's call (POST /rig/reload); a well says Live,
Restarts, No rig, Reading, Won't load or No change; a restart asks
"Restart?" and dropping unsaved work "Drop?" on the key, by the desk's
arm rule, and the agent's own question after a press arms it again;
held in Play. **Visualiser**: a Visualiser section in Help (seven tabs
and Close fill the row): Visualiser, Idle time, Show now, Input, Channel,
Look and the note, each label short and the foot line's sentence in its
`title`. screensaver.js keeps the settings as before
(`sushi-rig.visualiser`) and now says what it has
(`sushi-rig:visualiser`) and takes changes (`sushi-rig:visualiser-set`),
its own foot line using the same setters, so the two pages agree; live in
Play. The Load plate's well opens Help. **Amp bar**: the model's name bar
in the amp's panel is the picker, the playing model shown until another
is chosen, Load at its end; the separate Model line is gone and the
levels moved up; notes, description and all of Load's asking and letting
go are kept, and Load keeps its room while the agent is busy. **Six
channels** in the rack's tab row: the fifth tab is cut 3 px and the sixth
and Master are past the row's edge; not fixed, since fitting them means
narrower tabs and every tab moving. `tests/test_ui_desk_rest.py` (27
tests) holds it, with `assert_holds` walks over the cuffs, Help's
settings, Reload's panel and the amp's bar; each of 20 behaviours broken
in turn fails a test. **Three old tests changed**:
`test_ui_desk_tabs.py`'s
`test_the_panels_seven_tabs_and_the_three_new_openers` now also expects
the Load plate's opener for Help; `test_ui_desk_amp.py`'s
`test_more_opens_the_amps_panel_its_model_notes_levels_and_quality`
asserted the name well and the "Model [picker] [Load]" line, and now
asserts the bar (its class, the playing model checked, its title, every
option and which are off), no name well, Load in the bar's row on its
centre line at its end, the levels below and one model row, with every
other assertion kept; `test_ui_desk_keys.py`'s
`test_the_popover_closes_by_its_key_escape_and_a_press_outside` pressed
outside on the Load plate's well, now Help's opener, and presses its
legend instead, also asserting the panel stays shut. **Known**: a cuff
within about 4 % of the middle covers the (off) fader's centre; the amp's
levels empty while the agent is busy, as before this change. **Not run**
on the real rig, with a real MIDI blend pedal, on a touch screen, or with
a real microphone or WebGL in the visualiser. *(2026-12-04)*

**The rest of the desk's twelfth step: the review's corrections.** A
Reload whose panel closed (or showed another channel) while its POST was
out left the agent's "Restart?" in `reloadUi.ask`, unseen on the desk,
later in the rack's activity zone, and hiding the rack's Reload offer
meanwhile; it is now said on the line as "Not reloaded" and cleared
(`deskReloadUnasked`), the next press asking again. Help drawn before
screensaver.js's first word asked for it inside a render, and the
synchronous answer rendered inside that render; it now renders after.
"Model notes" in the amp's panel has a chevron, turning in place as they
open. A keyed cuff change ends on the key-up of the key that began it,
not any key, so Shift tapped mid-hold sends nothing (the desk's lane
only; the old page is unchanged). `test_ui_desk_rest.py`'s
`test_reload_is_held_in_play_as_the_old_lock_refuses_it` is renamed
`test_play_closes_reloads_panel_and_its_more_is_held_so_nothing_is_sent`,
saying what it checks; its assertions are unchanged. The amp panel's walk
now also holds the notes' summary. Each fix's test fails without it. The
rack's six-channel tab row is left as it is, awaiting the owner. **Not
run** on the real rig or with a real MIDI blend pedal. *(2026-12-04)*

**The desk on a phone: stacked, no sideways scroll, every target a
thumb.** At 932 px wide and under (every phone held either way:
`R.deskStacked`), `#desk` is one column, the Rack skin only; wider, it is
the laptop's desk, unchanged. `/` still opens what it did. The message
line and Undo are held at the top of the screen, so what a press far down
or in the panel says is always in sight. Then the top row's plates
wrapped in their own order (Rig, Status, Load and Master, Mute and Mode);
then **Song first**, so Next is on the first screen upright, then Tuner
and Record; the rack; the mix. The rack shows eight units of three rows
(name; dials; handle, More, Remove, pedal and light), scrolling inside its
frame past eight; a unit's left ear becomes a 44 px handle and the right
ear is not drawn. The rack's tabs wrap into even rows (`R.deskTabGrid`:
six channels and Master in rows of four and three upright, one row
sideways), the Mix plate shows every channel up to what fits at 46 px a
strip (`R.deskMixColumns`: six at 360 px), and both are decided by the
count and the width only: they change when a rig loads with other
channels or the phone is turned, and are kept while no rig is loaded
(`R.deskKeptGrid`), so a rig going down and up moves nothing. The panel
opens over the whole column under the line, its seven tabs and Close in
rows, and what it covers is `inert` meanwhile; its rows wrap where the
laptop's sit on one line. Every target is 44 px each way, More, Master's
fader and value field, the dials, the cuffs (44 along the lane, picked by
the first move when two overlap: `R.deskCuffPick`'s new `grab`) and
everything in the panel and the pedal's popover. What Play holds keeps
its place and size but is drawn as the plate's card with muted words,
6.7:1, not faded to 3.9:1 (observation 36). `tests/test_ui_desk_phone.py`
(46 tests) holds it at 360, 390, 430 and 844x390: rig.js's decisions;
the order; no sideways scroll, nothing past the window and no untitled
cut text with one, four and six channels and long rig, plugin and channel
names, in Play and Edit; every target 44 px on the screen, in each panel
tab at its start and end, a plugin's, a channel's and the amp's panels,
the cuffs and the popover; the tabs' rows, and again with the phone
turned; held keys' contrast; and two `assert_holds` walks per size (the
laptop walk's states, and the rig down and up, recording, Next, no
setlist, a message, Stop armed, Play and Edit). No existing test changed.
**More on the laptop stays 40 px**: 44 fits in the key room without
moving Remove or the panel's edge, but `test_ui_desk_keys.py` holds it at
40, so it is left for the owner to decide. **Known**: on the laptop, held
keys are still faded to about 3.9:1, and a bypassed unit's dial names to
2.4:1 on both (observation 30); sideways, a rig's row in the panel puts
its keys under its name though they would fit beside it. **Not run** on a
real phone: touch, a swipe inside the rack's frame, the on-screen
keyboard under the fixed line, safe areas and notches, pinch zoom.
*(2026-12-04)*

**The desk on a phone: the review's fixes.** *Touch:* a finger scrolls
unless it clearly means a control. A dial turns only for a finger going
across first, 8 px (`R.deskTouchAcross`), right for up, and the page is
held still meanwhile; a mix fader, a unit's handle and a cuff in Play take
a finger only from the cap or after a 250 ms hold (`R.deskTouchHold`),
so a swipe that starts elsewhere on them scrolls and sends nothing.
Master's range, the browser's own, jumped to where a finger landed, so a
swipe through it set the master; on a phone it takes no pointer and its
box moves it for a finger going across (`deskRangeAcross`). A dial's
finger turn was also dropped at once, its first capture's loss mistaken
for the dial's. Mouse and pen, and the laptop, are as they were.
*The rack:* as tall as the loaded rig's busiest tab needs, 1 to 8 units
(`R.deskRackUnits`), decided when a rig loads or switches and kept while
it is down and through Edit; past that it scrolls in its frame.
*Close cuffs* are picked by which side of their midpoint the press lands
(`R.deskCuffPickAt`), so a 40-60 pair can be narrowed. *Mute* is in the
band beside Undo, in sight with the panel open; Mode takes its row. *The
panel* spans the window (sideways, its seven tabs and Close one row),
holds the page still while open (`overscroll-behavior: contain`, the
root's scroll locked) and on close scrolls its opener into sight. *A
rig's row* has Switch and Delete beside its name where they fit with
twelve letters of it. *The fit check* counts only what shows of a target
past its clipping ancestors. *The width*: a phone's browser widened its
layout to the laptop's desk once drawn, keeping the desk the laptop's; it
is now decided from the media query and set as the frame is built. The
stacked order and band test was updated to the review's new order (Mute
out of its plate). `tests/test_ui_desk_phone.py` (70 tests) adds real
touch through the browser's input at 360 and 844x390, and the rig down/up
walk holds all six strips (it fails with the mix's keep broken) and a unit
added in Edit. Each fix's test fails without it. **Not run** on a real
phone. *(2026-12-04)*

**The rack frame lets a swipe at its end go on to the page.** The review
asked for `overscroll-behavior: contain` on the phone's rack frame; on one
that could not scroll it held the page still under the whole rack, and on
one that could (more than eight units, 1080 px) a swipe at its end stayed
there. It is dropped: sized to the rig, the frame seldom scrolls, and
where it does the browser's own chaining hands the page a swipe at its
end. The panel's list keeps it (the page under it is locked). A new test
scrolls a nine-unit frame to each end and the next swipe the page; it
fails with `contain` back. *(2026-12-04)*

**The desk on a phone: the re-review's four.** A cuff in Edit takes a
finger only once held a moment, as the fader's lane and a unit's handle
do, so a swipe through the mix that starts on one scrolls and moves no
fade. The phone's walks hold Master's slider as well as its box: the
slider takes no pointer there, so `layout_hold` gains `pass_through`,
naming a control measured but not hit-tested (default none, so every
other walk is as it was). A new walk lets the page go however the panel
closes: on a rig switch and on Play, not only Close. The breakpoint is in
one place, `R.deskPhoneQuery` from `DESK_PHONE_MAX`; `R.deskStacked`, read
by nothing but its test, is gone, and the query itself is tested, matched
in a window at each width. Each fix's test fails without it. *(2026-12-04)*

**The play log: the rig records itself while it is played.** The owner
asked for latency figures and more telemetry the next time they play, on a
laptop nobody else reaches. The agent now appends JSON lines to
`$XDG_STATE_HOME/sushi-rig/playlogs/` (one file a day, 30 days, 50 MB) by
itself whenever a rig is up, with nothing to start: a `sample` every 10 s
(load and xruns from the pw-top run the LOAD tile shares, never a second
one; CPU and memory of Sushi, Carla, the recorder, PipeWire and the agent
from `/proc`; governor, clocks, temperatures and power from whatever `/sys`
has; pages, requests per route with p50/p95, MIDI heard, a take recording;
and the sample's own CPU), a `latency` line at each start and graph change
(the chain from the guitar's capture port to the monitors from one
read-only `pw-dump`, the ALSA period and headroom, each plugin's declared
latency, and the round trip predicted, labelled "reported, not measured"),
`event` lines (starts, stops, switches and restarts with their phases, which
the supervisor now marks as it goes and does nothing else differently; a
child's exit; a Broken-band problem raised and cleared; xrun bursts; takes)
and `meta` (versions, the machine file's name and hash, the commit).
`sushi-rig playlog` summarises the last session or a day, and `--bundle`
packs it to send. A start the agent did not make (`up --direct`, or `up`
with no agent) is noted by the CLI with its path; the agent, when running,
samples that rig from its next sample, and with no agent nothing does. A
log that cannot write says so once and backs off; the rig and the agent go
on. `SUSHI_RIG_PLAY_LOG=0` or `--no-play-log` turns it off. Sushi's own
timing statistics are left off: turned on over gRPC in a container they
took Sushi's busy time from about 505 µs to 595-765 µs a cycle, so the log
only reads them if someone has turned them on. Against a private PipeWire
1.0.5 and a real Sushi 1.3.0 in a container, the chain came out as
capture 288 frames plus playback 256, 11.33 ms at Q 256, matching
2 x Q + the headroom, and a sample cost about 1.2 ms of CPU.
`tests/test_playlog.py` (79) and `tests/test_agent_playlog.py` (6) pin the
pure parts and the log in an agent, including a full disk and a folder that
cannot be made. **Not run on the rig**: the iD14's latency params, the
laptop's `/sys`, and the cost there are the next play's to show.
*(2026-12-05)*

**The play log, after review: lighter, private, and never in the way.**
pw-top, and with it PipeWire's profiler, ran every 10 s even with no page
open; the log now uses a page's fresh run when there is one and otherwise
runs its own at most once a minute (`PW_TOP_OWN_EVERY`), saying in each
sample which it had (`cost.pw_top`). ERR counts are cumulative, so the
xruns stay exact; the load is a snapshot a minute apart. Battery, mains and
the ACPI thermal zones go through firmware that can stall a CPU, so they
are read only at a run's start and end, at an xrun burst (at most once a
minute) and every 5 min, in a `sys` line; a sample reads only cpufreq and
the CPU's own hwmon temperature. No line names the machine file (they are
named after the host), only its hash, and the home folder and the host's
names are taken out of every value written and every file bundled. Every
call the agent makes into the log is guarded: with a log whose every method
raises, up, a live switch, a switch whose restart fails and falls back to
the previous rig, and down answer exactly as without one. The latency line
waits for a pw-top run and uses the quantum and rate the graph granted, and
says so, or says it used the requested ones and why. The audio device's
xruns are kept apart from the rig's, so the log's total is the XRUNS
tile's. A live switch no longer counts Sushi's xruns again from zero: a run
is its supervisor and start, not its rig's name. Cut: reading Sushi's
timings, faults, per-route p50/p95 (now a count and total time per route),
EPP, platform profile, throttle counts, power, rescanning children each
sample, per-sample realtime threads (each rig process's scheduling is read
once at its start), and the CLI's note of a start with no agent: such a rig
is not sampled until an agent finds it, and the CLI says nothing of a log.
The summary is per song, start and switch phases, the latency line, the
temperature range and the log's own cost. `playlog.py` went from 2080 lines
to 1612. Each fix has a test that fails without it. **Not run on the
rig**, as before. *(2026-12-05)*

**The play log, re-review.** A run whose nodes pw-top did not list had no
granted quantum and no load error, so it never had a meta or a latency
line. The meta is now written at a run's start, whatever pw-top shows. The
latency line uses the requested quantum, saying why, once pw-top misses
the rig's nodes or a minute after the run began. A page's pw-top output
from before a restart is no longer taken for the new run, where the old
Sushi's cumulative ERR read as xruns. The scrubber takes a host's name out
only as a whole token and never when it is a process or node name
(`sushi`, `carla`, a node pw-top lists). It also scrubs what is written as
its `repr` and each file's first meta. Each fix has a test that fails
without it. *(2026-12-05)*

**Undo pressed just after a change stood for the step before it.** The
desk's cuff test (`test_a_drag_is_one_call_the_old_pages_and_one_undo_takes_it_back`)
failed twice in CI's 3.13 fast job, near the end of the run: Undo pressed,
the drag never taken back. The test was right; the page was not. Its Undo
stands for GET /undo's `next`, read by the poll, and a press sends that
step's `seq`. Once the page's own write landed it said so on the line
("Assigned pedal: …") with Undo beside it still standing for the step
before (here the fixture's assignment, also "pedal", so its title did not
change either); pressed before the next read came back, it sent the old
`seq` and the agent refused it `changed` ("Changed: press again"). The
owner on a slow agent could hit it too. Now a write of the page's that
lands marks the answer stale (`undoWritten`, from `request`), and the key
is drawn as it was. GET /undo is read again once, 150 ms after the last
write of a burst (`readUndo`, one of its reads at a time), and the poll
skips its own read until then, so a dial dragged is one read, not one a
write. Once that read is out the poll's may go alongside it: harmless,
and it settles the answer should that read hang. A poll's read begun
before a write never overwrites a fresher answer. A plain press while
stale, or while a write of the page's is still in flight, is held, the
key "Undoing…", and reads at once. It sends the newest step only where
that is the page's own or was on the key when pressed: the agent now
records which page made each step (an `x-sushi-rig-page` header, a
random word per page) and GET /undo says `mine: true` to that page
alone, not for a pedal's step or one merged from two pages. Another
device's change landed meanwhile is drawn on the key with "Changed:
press again", and a second press undoes it. A fresh read with nothing
to undo, or that failed, says so; a step the key would not send
(locked; on the stage, the rack's; held in Play) is said on the line in
the key's own words. Nothing is sent in any of these. A press answering
"Undo?" is unchanged. Found
by slowing the stand-in: every request 25 ms late, the test failed 18 of
20 and 28 of 30 on the old page, 100 ms 10 of 10, delaying GET /undo alone
10 of 10; a traced run showed `POST /undo {"seq": 1}` answered 409
`changed` with step 2 the newest. With the fix 0 of 50 at 25 ms and 0 of
50 at 100 ms, in each version of it. CPU load alone (stress-ng, 8
workers) failed 0 of 50 on the old page. The cuff code PR #310 changed is not on the path: nothing it
touched reads or sends Undo. New tests: with the page's reads of /undo
held after a drag, a press sends nothing, then once released sends the
drag's step and takes it back; over an agent slow to answer GET /undo, a
press straight after a drag is answered 200, never "Changed: press
again"; a dial dragged through 18 or more writes never turns the key off
and reads /undo at most three times, none while it moves; a stale press
whose read finds nothing left says so and sends nothing. From the
review of PR #312: another device's change landed while the reads are
held is not undone by the press but shown, and undone by a second; a
press while the drag's own write is held waits for it and undoes the
drag, not the step before; on the stage, a held press undoes the page's
own bypass, and one whose fresh step is another device's rig delete says
"Undo delete clean on the rack" and sends nothing; a held read answered
503 says "Sushi not answering", sends nothing, and the key is back at the
next read; and the agent says `mine` to the page that made a step only.
Each page test fails on the page before this fix; the another-device,
in-flight and stage rack-step tests also fail on the version before
them, and the agent's fails without its change. The flaky test itself is
unchanged. The re-review's three: a held press waits at most 3 s
(`UNDO_WAIT_MS`) for its read and for a write of the page's in flight (a
switch's could hold it two minutes), then says "Busy: press again" and
sends nothing; the agent keeps the page's header only in the page's own
form (hex, 1 to 64), anything else being no page; and the MIDI follow a
switch starts (`_midi_sync_when`) no longer inherits the page of the
request that started it. Each has a test that fails without it. **Not
run** on the rig. *(2026-12-05)*

**The laptop desk: More a thumb across, and six channels' tabs on one
line** (the owner, 5 Dec 2026). *More* on a rack unit is 44 px, as every
other key, not 40: its gap to Remove is 8 px in place of 12, so the key
room stays 152 px, More's left edge (which the panel's edge follows),
Remove at 52 and the pedal at 108 do not move. `test_ui_desk_keys.py`'s
pin of it goes from 40 to 44 (and its two hit points to the new middles,
22 and 48), with the 44 px least made explicit; nothing else in it
changed. *The rack's tabs*: six channels and Master need 720 px at 96 px
a tab and the row has 509, so the rest ran past it, out of sight.
`R.deskTabWidth` decides each tab's width from the count and the row's
width alone. app.js works it out on every render with tabs and keeps it
while no rig is loaded (`R.deskKeptGrid`); it holds still because its
inputs do (the count changes only when a rig loads or switches, the row
is a fixed 509 px), so nothing played moves it: 96 px
while they fit, else the row shared out in whole pixels, never under
44, each name cut with an ellipsis and all of it in its title. One to
three channels are as they were, to the pixel. Four channels' five tabs
were already 3 px past the row (Master's edge cut) and five channels'
six hid Master, so they narrow too, to 95 and 78 px; six are 65 px.
Past what fits at 44 px (nine channels and Master, 512 px) each tab is
44 and the row scrolls inside itself, as it did; the page does not, and
a tab taken by the keyboard is brought wholly into sight. The phone's
rows are unchanged. The tabs are still 36 px tall, as they were.
`tests/test_ui_desk_fit.py` (13): the decision's cases; one to six and
nine channels at 1280x800 (one line, no sideways scroll, every tab at
least 44 px across, its name in its title); a rig back up with fewer
channels laid out again; and `assert_holds` with six channels through
Play and Edit, a message, and the rig down and up. Those with four
channels or more fail on the old page; those with one to three pass on
it, as they should. **Not run** on the real rig. **Not tested: a live
switch between six channels and three.** The compiler caps a rig at
three channels (Sushi 1.3.0's eight JACK outputs,
`rigfile.MAX_FRONTEND_CHANNELS`), so no rig file of six exists to switch
into, and the stand-in's six are its own tracks, which a switch into
another rig leaves as they are: such a test would be the test's
invention. A real rig has at most four tabs, 408 px, which fit at 96.
*(2026-12-05)*

**Three desk guards: a song goes as its list showed, Plugins adds to the
run it was opened on, and a held dial keeps the rack as drawn** (found
porting the old page's tests to the desk; bugs, not choices). *SONGGUARD.* The desk's Go sent
only the setlist and the song's place, so a list reordered by hand, left
or played elsewhere since it was read played a song its key did not
name (on the stand-in: Go on clean after a hand reorder played
electric-delay). Go now sends what its list showed: `R.deskGoCall` is
Play with `base: {songs, playing}`, the songs as read and the setlist
the key was drawn with playing (null for none). The agent's Play
refuses it `409 changed`, nothing switched, when the file's songs are
not those (`setlist.songs_changed`, which `jump_changed` now ends with)
or another setlist plays than the one shown, or none
(`setlist.playing_changed`: a Leave or a Play elsewhere); never for the
song playing, so Go after a press of C the page has not heard of yet
plays the song it names at once (the review of #314: it was the band's
jump on the setlist playing, which named the song playing, and took a
second press). Without `base`, as before. Refused, the line says
"Changed elsewhere" and the list is read again; while it is, its rows
stay where they were, each key held (aria-disabled, "Reading the
setlist again…" in its title, "Reading…" said on a press), and the
Setlists tab opened again does the same. The arrow keys passing through
the tab are no open of it and read nothing (the review: the list was
emptied while read, and the rows under the pointer went). Nothing
changed, Go is one press, and Next (pedal C's route) is untouched.
`test_ui_desk_library.py`: `R.deskGoCall`'s cases and the held keys; a
hand reorder with the list playing and not playing (refused, nothing
switched, the rows held while read again, then one press plays the
song now shown); a Leave and another setlist played elsewhere under a
list still showing friday playing; C pressed unseen, then Go; the
reopened list; the arrow keys; and the nothing-moves walk with a Go
refused and the list reopened, and the Add row. Each fails before the
change. Three tests there asserted Go's exact body; they assert the new
exact bodies. `test_setlist.py` and `test_agent_setlists.py` pin
`songs_changed`, `playing_changed` and Play's `base`: what is wrong
inside one (400, said), an empty list of songs and too few (refused),
songs named twice (played), and C pressed, a Leave or another setlist
played since (played, refused, refused); the first fails on master,
which read no `base`. *RUNGUARD.* The Plugins tab followed the rig up,
so one opened before a switch or a restart added to the new run at the
place chosen before (on the stand-in: Add pressed in a tab opened on
electric_board, after a switch, added mda_delay to the new rig's board
chain). It now keeps the run it was opened on, as the old drawer did
(`R.deskPluginsRun`; none while no rig is up, so a tab opened then takes
the first run that comes up): on another, each Add is off, "Rig changed",
the tab's line says so with the rig up now in its title ("The rig
restarted since Plugins was opened" where the same rig was started
again with nothing switched), and a press says "Rig changed" and sends
nothing, until the tab is opened again. The add itself is refused on
another run too (`addPlugin`), in the desk's words: "Rig changed", "Open
Plugins again" (a key drawn before the poll heard of the change, pressed
in that moment; the review of #314). The words are the key's off-words,
said on a press and on the tab's line; the key keeps "Add", held in
place, as every desk key does. Tests: the decision's cases, a switch and
a restart under an open tab, an Add pressed as the poll hears of a
switch (each fails before the change), and a tab opened with no rig up
adding to the rig started after. That last press is refused in the same
draw as the switch's "Switched", which the line shows over it; Messages
has both.
*HELDSLOT.* While a dial is held, a plugin added, moved or removed from
elsewhere so that the held unit's place changed left that place drawn as
it was and drew the rest anew round it (`deskUnitSlot` does not rebuild
a place whose dial has the pointer), so a plugin was drawn twice and
another not at all. On the stand-in, delay's dial held: grit added after
overdrive drew overdrive, grit, delay, delay (octave missing); delay
moved up from elsewhere drew overdrive, delay, delay; octave removed
drew overdrive, delay, delay. There "draw the chain as it now is" and
"keep the held dial under the hand" cannot both hold, and the owner
chose (5 Dec 2026) that nothing moves: while a dial in the rack is held,
every place stays as it was drawn (`R.deskRackHold`), the count too, so
nothing is drawn twice or dropped, and the chain is drawn as it is when
it is let go (the dial's own end of drag draws the page). A turn goes to
its plugin by its name, the agent's id for it: checked on master, a held
delay's turns went to delay after each of those changes, never to the
plugin then in its place. A held plugin removed elsewhere is sent
nothing more (on master each turn was sent, for the agent to refuse),
its dial is left as it was drawn, and once let go the line says "Removed
elsewhere", the detail in its title (`R.processorOnRig`). Tests in
`test_ui_desk_rack.py`: the decision's cases; a dial held through an add
ahead, a move, a remove ahead and an add behind (each place untouched
while held, its turns to delay, the chain as it is once let go), all
four failing on master (the add behind because grit was drawn while the
dial was held); and the held plugin removed, failing on master for the
turn it sent. The old page's four HELDSLOT tests
asserted the new chain drawn while the dial was held, which the owner's
choice rules out. **Not run** on the rig. *(2026-12-05)*

**The desk's messages: a failed rig, a pedal not playing yet, a fader a
pedal sets.** The owner asked (5 Dec 2026) for all three in the existing
messages box: each is said on the message line and in Messages, with no
new band, badge or mark, and no key inside a message; it says in words
what to press, and the player presses the desk's own key. *A failed
rig:* the desk already said most of this through its lamps, so that
voice says more rather than a second one starting. A failure a restart
brings back, on a rig that is up and not busy, is said on the line by
what failed and the keys (`R.deskBroken`): "Amp exited · Stop, then
Start" (a crash recorded for the amp, or an amp the run's warnings say
did not start), "Sushi unreachable · Stop, then Start" (Sushi not
answering while the rig is up), and "<part> not running"; the title and
the Messages entry give the cause and "To bring it back, press Stop (it
asks: press it again), then Start, which starts <rig> again". What a
restart cannot mend, or is mending, is said as before. A refused Start,
and a restart refused with the rig left down, add "Press Start to try
again." to their title (`R.deskRefusalWords`), not where the cause is a
rig already running or a file gone; the page's own refusal goes from the
line to Messages' past once a rig has come up since (`R.deskRefusalOver`),
as the lamp's items do. A meter read failing already fades the meters
and says nothing; a test now holds that. *Not playing yet:* a pedal
setting written to the rig file that waits for a restart is a message,
"Not playing yet", its title the old Pedals section's words and
"Restart to play it: press Stop (it asks: press it again), then Start,
which starts <rig> again" (`R.deskPedalBehind`); it goes once the rig
has started again from its file. The old offer keys are not on the desk.
*A fader a pedal sets:* a channel whose volume a pedal drives was
already held on the desk but its title called the pedal "a MIDI blend".
Its title now names the device and the pedal and how it drives the
fader ("Driven by fbv's pedal, the pedal on vocal's volume: it follows
the pedal, so it is not set from here …", `R.deskDriver`); touched,
dragged, keyed or wheeled, the line says "Pedal sets it" and nothing is
sent, and the cap
stays where the pedal put it. No mark on the fader. Tests:
`test_ui_desk_messages.py` (the decisions' cases; in Chromium the amp
exited, Sushi not answering, a Start refused, the meters faded, a pedal
setting waiting and one assigned from the desk's pedal key, the driven
fader dragged, keyed and wheeled, and a nothing-moves walk through the
pedal messages at 1280 and 390 px); the amp exited, Sushi not answering
and a Start refused added to the laptop's nothing-moves walk, the first
two to the phone's, and the refused Start to the phone's rig-down walk
(on the phone the rack's units go with the rig, so it is walked where
they are not watched). Every new test fails on master but the meters'
guard. *Known gap:* which channels a pedal drives is read from the rig
file, so a pedal moved off a channel's volume in the file frees its
fader before the restart that frees it in Sushi; that was so before.
**Not run** on the rig: crashes, Sushi refusing, a refused start, a
restart compiling the pedals and the pedal moving a volume were all the
stand-ins'. *(2026-12-05)*

**The desk's messages: the review's fixes.** *The phone cut them:* at
390 px the line's words had 114 px beside its clock ("Not playing y…",
"Amp exited · …"), at 360 px even "Pedal sets it" was cut. On a phone the
line has no clock now (Messages has the time) and its words wrap to two
lines of 14 px on 18 in a box of fixed height inside the 48 px line,
clamped, a one-line message in its middle; the laptop's line is as it
was. A refused start's few words are whole at 360; the agent's cause after
them is cut at the end of the second line where it is long, whole in
Messages and the title. *What waits hid a failure:* the amp silent, then a
sweep assigned, and the line said "Not playing yet". What waits ("Not
playing yet", tone "info", plain: the accent is a key waiting for its
second press) never holds the line over a red lamp's failure
(`R.deskMessage`, the lamp's items `holds`); a press refused, a moment's,
does not hold it over what waits. *Sushi's exit said "Engine: 2
problems":* the supervisor restarts nothing, so its crash record and the
failed read after it, and the agent's record of that read, are one
failure, "Sushi exited · Stop, then Start", the read's words in its
title. *The wheel said nothing* on a fader a pedal drives: a wheel meant
for it (focused, or rested on) says "Pedal sets it", as a press and a
key do; only there: held in Play, the wheel over a fader is the page's
again, and scrolls it under a thumb (the re-review: at 390 px in Play a
wheel resting on the board's fader stopped the page and said "Edit
first"). *A fader's "Not playing yet" could be wrong:* GET /midi's
`behind` is the whole file's (any mapping new, only ranges moved, a
blend's curve) and does not say which control's mapping waits, so the
fader no longer says it; the line's message says what waits, for the
file. The page's own restart refused, once a poll sees no rig up after
it, says "Press Start to try again", as the agent's record of it does
(`R.deskLifecycleWords`'s `down`); that bookkeeping is the poll's now, not
the draw's. Tests: Sushi's exit with and without the agent's record of
the read; what waits under a failure, in rig.js and in Chromium; the
fader's title on a whole-file `behind`, ranges and a curve; each way into
a driven fader from a line saying nothing (a drag, a key, the wheel, a
finger's tap); a wheel over a held fader, and over the blank strips with
no rig up, scrolling the page, the line as it was, nothing sent (the held
one fails on the commit before; the blank strips' never took the wheel,
and a channel fader's "No rig" is only drawn before its first /live); each message whole on a phone's line at 360 and 390 px;
the pedal walk at 360 too. Each fails on the commit before, but for the
drag and the key (they said it already), the tap (not reached there: the
wheel fails first) and the 360 walk (not run there). The line's clock is no longer one
of the phone walk's parts. Two of this entry's own tests were corrected:
the tone, and the fader's claim. `test_ui_desk.py`'s engine down said
"^Engine: "; it now says "Sushi exited · Stop, then Start". **Not run**
on the rig, nor on a phone's own browser: Chromium's emulation of one.
*(2026-12-05)*

**The owner's small desk additions** (the owner, 5 Dec 2026): eight of
the old page's touches, on the desk, each in its own commit with desk
tests in `tool/tests/test_ui_desk_adds.py` that fail on master and pass
after, and each new state in a nothing-moves walk at 1280x800 and
390x844. *TABMARKS.* An amp fault or a refused change is a dot on its
chain's tab, in a place always there; what it is about is the tab's
title under its name (`R.deskTabMarks`, the old `tabMarks`).
*NOTMEASURED.* "Unmeasured" beside Up on the Rig plate when the rig's
sound was not measured, the old glance's words in its title
(`R.deskMeasured`); the word beside it is whole up to "Up 9 h 59 min",
longer uptimes cut with all of it in the title. *PHONEURL.* The address
to open on a phone, as links, or "Localhost only", "No network" or "Not
said", in Help, a Phone section last, so nothing above it moves
(`R.deskPhone`); on the laptop it is below Help's fold. *TYPEDVOL.* A
strip's level is a field to type into, as the old strip's was; what is
half typed survives a redraw, and is given back to the new strip when
its channel's strip must be rebuilt (`R.deskVolumeTyped`). On a phone
the field is a thumb high, its fader 12 px shorter. *MONOMARK.* A mono
plugin's unit is marked "Mono" under its name, a warning where a stereo
plugin comes before it (`R.deskMono`). *PLUGNAME.* The plugin's own
name, from the library, else its profile, else its URI's end, under the
unit's name, written in place when the library answers late
(`R.deskPluginName`). *STRIPTAB.* A press on a channel's strip, off its
fader, cuffs, level and More, opens its chain's tab, in Play as in Edit;
the open tab's strip is marked, as the tab is, and a fader dragged and
let go over the strip moves the fader only (`R.deskStripTab`). The
master has no strip on the desk. *SETLISTDRAG.* In the Setlists tab, in
Edit, Add carries the rig chosen into a gap among the songs, by the
desk's drag rules (4 px, or a hold on a phone; Escape or a drop
elsewhere sends nothing); the gap is drawn over the songs with the song
it would be, nothing moving for it (`R.deskSongGap`). *BACK*, a key to
go back a song, is not built: the Song plate's well and Next fill it,
and it would not fit without moving one. Existing tests changed for the
level now being a field (the mix and phone suites read it as a value),
a unit's name now inside a label (the rack suite finds its dials from
the unit), and a strip name's title now two lines (the mix suite reads
its first). *The review of #316.* A finger's drag sends no click after it,
so the click it was to eat waited for the next tap on Add and ate that: a
press now clears it. Escape, then a release over Add, added the rig: the
click after an Escape is eaten too. The wheel over a fader did not take
the value from a half-typed level, so the blur after sent the typed level
over the wheel: a press, a key and the wheel each commit it first
(`R.DESK_TYPED_ON_GESTURE`). A half-typed level crossed a switch (the
strips are kept by channel and send) and was sent to the rig switched to,
and a level waiting to be given back was given on the new run: what was
typed is dropped on another run (`R.deskTypedKept`, `R.deskGiveBack`).
The level is 44 px on the laptop too, the fader 12 px shorter, the Mix
plate as it was. A level that is not one keeps its why in the field's
title through redraws; the mono mark is an image named by its title; a
marked tab's fault is its accessible description. The give-back's
window, the drag's gate and drop, and a strip's own parts are rig.js's.
Each has a test that fails on the branch before it. *The re-review of
#316.* One failed `/health` poll was a new run (`[null, null]`), so a
half-typed level was dropped by a blip and Enter set nothing: runs are
compared only between two answers heard (`R.deskRunHeard`). After Escape
and a release over the songs, the click Escape set to be eaten never came,
so it ate the next Enter on Add: only a pointer's click is eaten
(`R.deskSongDragEats`), and Enter or Space clears it, as a press does.
Each has a test that fails on the commit before. **Not run** on the
rig. *(2026-12-05)*

**Back on the Song plate** (the owner, 6 Dec 2026, layout (a)). The
Song plate has Back under Next: Next's height is shared, Next 84x48 on
top and Back 84x44 under it, 4 px apart as the Mode plate's keys, so the
column is the 96 px Next was and the well, the plate and the column are
where they were (on a phone the Song plate is still first under Mode, and
Back is on the first screen upright). Back goes back one song in the
setlist playing, missing songs skipped, one press in Play or Edit as Next
and pedal C (`PLAY_RULE`'s new "back", live), by the agent's back route
with no body, `POST /rig/setlist/back` (`R.DESK_BACK_CALL`): the route
the switch (step 14) flagged as no longer called is called again. With no
body the agent stops at the first song, where the old stage's Back
(`round: true`) went round to the last: at the first song whose rig is
there the key is off, as it is with no setlist, an unreadable one, the
agent busy (another page's switch, pedal C's), aria-disabled and held in
place with why in its title, a press saying it on the line and sending
nothing (`R.deskBack`, its rule worked out from `/health`'s
`rig.setlist.back`, which the agent works out round: one at or after the
song playing is round, so off). Its word is "Back" alone; the song it goes
to, and any missing songs it skips, are in its title, and the line says
the song it went to ("Song 2 · electric-chorus"), as Next's. Next has no
"Changed elsewhere" guard (it sends no `base`) and neither does Back: a
Back pressed on a song changed elsewhere is the agent's to refuse (409
`first` at the first song), said as "Not back". Tests in
`tool/tests/test_ui_desk_back.py` (the decision's cases; the sizes at
1280x800 and 390x844; the call and the song it lands on, over a missing
one; Play and Edit; held at the first song and with no setlist; held
while the agent is busy; refused after a change elsewhere; the focus
kept), each failing on the branch before it; Back's states (pressed, and
held at the first song) are in the left column's and the phone's
nothing-moves walks. `test_ui_desk_left.py` asserted Next 84x96; it now
asserts 84x48 and Back 84x44. The old stage's two Back tests
(`test_ui_song_band.py`) are as they were. *Tabs.* The owner chose on 6
Dec 2026 to leave the laptop's channel tabs 36 px tall. *Review.* Two
quick presses on a slow switch send one call, for Back and for Next (each
failing with its press's `busy` guard taken out); held at the first song
past missing ones, where the song playing is missing too, the title says
no song before it has its rig there, not that it is the first whose rig
is; Next is asserted 84x48 exactly; and the phone's stacked walk, over a
checkout now, walks Back's two states as well. **Not run** on the rig.
*(2026-12-06)*

**The switch: the desk is the page (step 14), in part.** `/` opens the
desk at every width. `#rack` and `#stage` open the desk as it is, and
`#new-rig` opens the Rigs tab with New rig's form in Edit (Play holds the
form). Each address is put back to `/` (`R.deskAddress`). The manifest
starts at `/` and keeps its `id`, so an installed app stays the same app.
There is no service worker, and the page and its files are `no-cache`.
The rack, the stage and New rig's screen are gone from app.js (3,972
lines), and their rules from style.css (843 lines; `cssprune`, by the
classes the scripts still name). The lock's 19 checks: six went with the
screens, one was a comment, and the twelve under calls the desk makes now
ask `R.playHeld`. Play holds everything the lock refused, so no guard
went. `R.lockRefusal` and `LOCK_OPS` stay, because the desk's tests read
them and reachable code still names `lockRefusal`: the amp card
(`R.ampCard`, its Amp on and amp-model reasons, rig.js:2512 and 2551) and
`R.addAmpOffer` (rig.js:2577), which the desk calls with no `locked`, so
what it shows in Play is `R.playHeld`'s; `R.addBlocked` and
`R.setlistEditBlocked` called it too until the review of #318, and now say
Play's words. Twenty-six top-level rig.js declarations only the old
screens reached stay too (about 162 lines; 29 and 176 counting
`channelLevels`, `eqX` and `eqOctave`, unreachable on master already),
because pure tests with no desk counterpart test them: `mixValueOf`,
`summaryOf`, `unitRow`, `unitTapped`, `bypassSeen`, `tabLeft`,
`isDismissed`, `rigSelect`, `rigSelected`, `lastSaveText`,
`VOLUME_HOLD_MS`, `VOLUME_REPEAT_MS`, `VOLUME_REPEAT_MAX`,
`VOLUME_SAME_DB`, `volumeNudged`, `stageAmp`, `takeTyped`,
`addChannelCall`, `cuffPercent`, `ACTIVITY_SHOWN`, `activityView`,
`gapAt`, `setlistActs`, `rigMatch`, `jumpCall` and `bandSongs` (a
reachability pass from app.js's calls; the count was 33 and 240 lines
when this was first written, which was wrong). `docs/guide/*` and
`docs/reference/web-ui.md` still describe the old screens (the stage, the
rack, the Lock, Add channel) until the plan's step 15, and the desk's
Help links to the guide: `docs/guide/README.md`, `building-a-rig.md`,
`channel-from-another-rig.md`, `effects.md`, `getting-started.md`,
`mixing.md`, `playing-live.md`, `playing-out.md`, `recording.md`,
`saving.md`, `shaping-a-sound.md`, `string-machine.md` and
`troubleshooting.md` (`audio-interface.md` names none of them).
Screenshots of the desk before and after, at 1280x800 and 390x844, in
Play, in Edit and with a panel open, are pixel-identical apart from the
message line's clock. The desk's suites pass, with the edits
`tests/REPLACED-TESTS.md` lists: 492 old-page test ids removed or ported,
each beside its desk replacement or the reason it went. The owner decided
the gaps on 5 Dec 2026: SONGGUARD and RUNGUARD are done on the desk (#314)
and their six ids ported; HELDSLOT's four ids are dropped, the held dial
freezing the rack (#314); the message line's offers (OFFERS), naming a
take (TAKENAME), Save & assign (SAVEASSIGN), the stage's half-dB steps
(STEPS) and Add channel (ADDCHAN) are dropped, "leave it": 42 ids, 40 of
them removed now with their rows (Save & assign's two went in the switch). **Not finished** when this was written (all of it since
done on the desk and mapped, in the two entries after this one): 24 old-page browser tests
still drove the gone screens and failed, each a feature being built (the
broken state, Not playing yet and driven-by-pedal as messages on the line,
on another branch; Back, the tab marks, sound not measured, the phone's
address, a half-typed volume, the mono mark, the setlist drag, and the
plugin's name and the strip's tab unless the owner says no). They are
listed at the table's end, not deleted. Agent routes the page no longer
calls: `POST /rig/setlist/back` (called again since #317, by the Song
plate's Back), `POST /rig/setlist/song` (the band's
jump) and `POST /rigs/<rig>/channels/add`. They are flagged here, not
removed. By the owner's decision the last of those, Add channel's, is now
unused for good, and so are Save & assign's paths: `saveThenAssign` in
app.js and the `saveThen` it reads off a refusal `unsaved` (the pedal
panel's offer, which the desk never draws); and `R.addChannelCall`, which
names the route. Flagged, not removed.
**Not tested:** a real
phone, an installed app's upgrade to the new start, and an evening's
playing. *(2026-12-05)*

**The switch after the desk's messages and additions (#315, #316).**
With master merged in, the broken state, Not playing yet and
driven-by-pedal (#315, as messages on the line) and the tab marks, sound
not measured, the phone's address, a half-typed level, the mono mark,
the plugin's name, the strip's tab and the setlist drag (#316) are done
on the desk. The 22 of their old-page ids still in the tree move to
section 1 of `tests/REPLACED-TESTS.md`, one replaced and 21 ported (part),
each naming the desk test that holds it and what the desk does
differently (Broken is a message with no keys, as the owner dropped keys
in messages; "Unmeasured" is a word beside Up; the phone's address is in
Help; the master has no strip; a rig is carried by the Add key, not
dragged from a library drawer). Their old tests are removed in the same
commits: the table held 514 ids then, and section 4 two, Back's.
`POST /rigs/<rig>/channels/add` and `POST /rig/setlist/song` stay flagged. *The merge's own fixes.*
Four of the switch's ported tests read the line as it was before #315.
Three assigned or saved a pedal map that waits for a restart and read the
result on the line; since #315 the line holds "Not playing yet" while it
waits and the result is in Messages, and the stand-in's old run puts
"Record: no recorder" over results by turns, so they failed or passed by
timing. They now make the recorder ready and read "Not playing yet" on the
line and the result's own words in Messages, as #315's tests do. The
fourth held the old rack's rule that the wheel over a fader a blend
drives is the page's; since #315 a wheel meant for a driven fader (rested
on, or focused) is taken to say "Pedal sets it". It now holds the old rule
for a wheel not meant and #315's for one rested on, and its row in
`REPLACED-TESTS.md` is ported (part). **Not run** on the rig or on a
phone. *(2026-12-06)*

**The switch after Back (#317).** With master merged in, Back is on
the Song plate, under Next. Its two old-page ids move to section 1 of
`tests/REPLACED-TESTS.md`, both ported (part), and their old tests are
removed with their rows. `test_back_goes_to_the_song_before_and_round_from_the_first`:
the song before, the skip over a missing song and not an Undo step are
held by `test_ui_desk_back.py`; the round is not, because the desk's Back
stops at the first song (the owner was told and has not asked for it to
go round). `test_back_and_leave_in_the_slim_row_keep_the_focus`: Back's
focus is held; Leave's is not, the desk's Leave being the Setlists tab's.
The table holds 516 ids and section 4 none: no old-page test is left
failing. `POST /rig/setlist/back` is used again, by #317's Back, so it is
no longer flagged as a route the page does not call; `POST
/rig/setlist/song` and `POST /rigs/<rig>/channels/add` stay flagged.
`freeze_health` in `test_ui_song_band.py`, which the switch had removed
with its last users, is back for #317's tests. **Not run** on the rig or
on a phone. *(2026-12-06)*

**The switch after the review of #318.** *320 px.* `PHONES` starts at
320x568 now, so every stacked-desk test that walks the phones runs there.
Before the fix six of them failed at 320 (the mix scrolled sideways with
six channels, the rack's seven tabs fell in rows of 3, 3 and 1, the
panel's and the amp's value fields were 40 px, and the walk could not
reach strip 6). Below six strips across (`DESK_MIX_ROW`), the Mix wraps
into even rows (`R.deskMixGrid`: six channels at 320 are two rows of
three, each strip 46 px or more, the 44 px keys kept), and the plate grows
by a row's height so nothing below it moves under a press. The rack's tab
rows are shared out evenly, the longer first (`R.deskTabRowStarts`: seven
tabs in three rows are 3, 2 and 2). A panel's controls are two a row
where three would make a value field narrower than two thumbs (320); 360
is unchanged at three. Turning a phone re-lays the desk out (an
`orientation` listener), since 320 to 568 crosses no width query. At 320x568
`test_a_phone_gets_the_desk_stacked_with_what_is_played_first[320]` wants
the Song plate's Next on the first screen, and the four top rows (Rig,
Status, Load and Master, Mode) took 472 px, so Next ended at 629. The
owner's call: below 360 px those rows are tighter (96 px, not 112: each
plate's padding 6 px above and below, its legend 4 px over what it holds,
Status's lamps 24 px tall rather than 30, from the top, so the Pedals
lamp's key still ends at the plate's foot), every plate, lamp and its
words kept and every key at its size, and Next ends at 565. With Next in sight the same test found the message line
120 px wide at 320, under the 160 it keeps for its words, so below 360 px
the band's Undo is 64 px wide and Mute 60 (88 and 80 above), each a thumb
with "Undo?" and "Mute" whole: the line is 164. Nothing at 360 px and over
changes, and a 320 px phone turned sideways is over it. *Smaller
fixes.* Amp on from the panel says Play's refusal
first, as the amp card does (not reachable from the page today, since
Play closes the panel). Applying a setlist, making one and deleting one
say Play's words where they said the lock's. A key armed while the page
draws (a new rig followed by the agent's revert question, kept) is drawn
armed after that draw, not by a draw inside it. An old address followed from the desk
goes back rather than leaving a second history entry for Back. Undo's
`screen` defaults to the desk, and `saveThenDrop`, uncalled, is gone.
*Tests.* The refused-change test also has the line's words with the vocal
tab open and a recorder crash lighting the Record lamp; the drawer's add
is ported, and names what it does not hold (the units after the new one
are rebuilt one place down; Add is not marked busy); Play's hold on a
fader adds a tap on the lane and the wheel each way; a channel's removal
keeps board's MIDI control `a`. In `tests/REPLACED-TESTS.md` the 122
rows whose note was a matched word ("holds \"…\"") now say what the desk
test asserts: 33 cite another test (7 of them also reclassified), 31 are
ported (part) with what is missing named, 65 keep their test with a
precise note. The [320] rows cite tests that run at 320. The table is
176 replaced, 177 ported, 99 ported (part), 18 dropped by design, 42
dropped by the owner and 4 for #314: 516 ids. **Not run** on the rig or
on a phone. *(2026-12-06)*

**Three desk gaps** (the owner, 6 Dec 2026): what the old screens did
that the desk did not yet. *The rig box (#257).* New rig, Save as… and
Revert… are one row at the top of the Rigs tab, above the rigs, as the old
rig box had them ("together at the top of the rigs section in a smaller
box"): each a third of the row's width and a thumb high, each opening its
part under the row (New rig's form, Save as's name and key, the running
rig's saves with their Reverts) and closing it again, one part open at a
time (`R.deskRigOpen`, `R.deskRigOpeners`); the row and everything above
it stay where they are as a part opens. Save as… and Revert… are live in
Play (opening is looking); Save as and each save's Revert are held there
as before, and New rig too. The rigs scroll with the panel, as before, with
no scroll of their own, so with few rigs the keys end at one edge. With a
dozen rigs the row is in sight without scrolling at 1440x900, 1280x800,
390x844, 375x667, 360x640, 320x568, 320x480 and 844x390, and the rows of
rigs wholly in sight on opening are 6 at 1280x800, 7 at 390x844 and 3 at
320x568. (A first version, before the review, gave the list a scroll box of
its own with the three under it; it showed about two rows at 1280x800.)
*The amp on its own.* With no chain of this run read (Sushi not answering
from the first poll, or a new run's first polls) and the rig with an amp,
the rack frame shows the amp's unit at its head and seven blank places, no
tabs, its levels turning (`R.deskAmpAlone`; `R.deskRackPins(null, {alone:
true})`). It stays alone through a poll unanswered (/health failing) and
through a busy spell of the agent on the run it went alone on; only
another run, the rig going down or a chain read takes it away. Its dials
are drawn without `/live` only while it is alone and `GET /amp` answered,
so in its tab, with the agent busy or not answering, they say what they
last said. Its More is off while it is alone (its panel is a run's): its
word stays More, a press says "Not yet", why in its title
(`R.deskAmpMore`'s `alone`). When the chains come it is in its tab, in the
same place when that tab opens; a hand on its dial keeps it alone until let
go, and with the focus on it and its tab not the one open the focus goes
to its tab. *Add where its place has gone.* A place chosen in Plugins is
kept with its chain and run (`R.deskAddChosen`); when it is no longer on
the chain, the select keeps it (off, "After delay"), the list, the scroll
and the focus stay, each Add is off with the sentence ("delay is no longer
on board: choose another place.") in its title, and the tab's line says
"Place gone"; a press of Add says it on the message line and in Messages
and adds nothing. Nothing is pushed to the line by the drawing itself.
Choosing another place clears it, and with nothing ever chosen Add stays
at the chain's end (`R.deskAddPlaces`' `gone`). The tab's line is now
always there, 20 px, saying nothing until there is something to say, so
nothing under it moves as it comes and goes. A plugin of the gone one's
name added anywhere on the chain makes the place good again (Add then puts
the new one after it); that is left as it is. The old drawer said "close
this and choose another place."; on the desk nothing needs closing. 32
tests in `tool/tests/test_ui_desk_gaps.py` (14 for the rig box, 12 for the
amp, 6 for Add), each failing on the commit before its change (the
no-choice and other-chain tests are guards that pass there too).
`test_ui_desk_library.py`'s `test_a_plugins_place_and_its_add` asserted
the fallback to the end this changes; it now asserts the place kept and
gone. Five of its desk tests press Save as… or Revert… before using what
is under them; nothing they assert changed. **Not run** on the rig, a phone
or Carla. *(2026-12-07)*

**The switch after the three desk gaps (#319).** With master merged in,
the rig box's row, the amp on its own and Add refused where its place has
gone are on the desk the switch made the page. *The merge's own fixes.*
#319 drew the amp alone's levels only under `screen === "desk"`, a name
the switch had taken out of `renderOnce` with the old screens, so it read
`window.screen` and the levels were never drawn (four of
`test_ui_desk_gaps.py`'s amp tests, five ids, failed); the desk being the page, the
condition is gone. `#new-rig` set `deskLib.newOpen`, which #319 replaced
with `deskLib.rigOpen`: it now opens New rig's part under the Rigs tab's
row in Edit, and in Play leaves it shut. Five of the switch's desk tests
typed Save as's name or pressed a save's Revert without opening its part
(`test_ui_desk_ported.py`'s `save_as`, and one each in
`test_ui_desk_ported_page.py`, `test_ui_desk_ported_tabs.py`,
`test_ui_desk_ported_undo.py` and `test_ui_desk_library.py`, the last the
review of #318's new rig after a kept revert question); each now presses
Save as… or Revert… first, as #319 did for its own five, and nothing they
assert changed. *The table.* In `tests/REPLACED-TESTS.md` AMPALONE's two
ids and the drawer's place taken away
(`test_another_device_adding_and_removing_moves_nothing_in_the_open_drawer`)
are ported, each citing the `test_ui_desk_gaps.py` test that holds what
was missing. RIGBOX's two laptop ids cite it too but stay ported (part):
the old box was in the window's top third, and the desk's row of three
ends 403 px down at 1440x900 and at 1280x800, under the panel's head. The
rig box's two phone ids, and the drawer's focus test for its "no longer on
board", also name the gaps tests now; their classes are as they were. The
table is 176 replaced, 180 ported, 96 ported (part), 18 dropped by design,
42 dropped by the owner and 4 for #314: 516 ids. The four ported tests
whose docstrings said the desk lacked these now name the gaps tests.
*Unreachable code.* A reachability pass from the page's scripts over
rig.js finds the same 29 top-level declarations listed above, none of
them #319's, and #319 calls none of them. *Left as it is.* A revert
question kept for the Rigs tab arms its save's Revert, which is in the
Revert… part; `#new-rig` followed while it is kept opens New rig's part
instead, so the armed key is drawn shut away. **Not run** on the rig, a phone or Carla.
*(2026-12-07)*

**In a setlist on the desk (the owner's evening of 8 Dec 2026).** Two
complaints: it was hard to tell a setlist was playing, and stepping on
through it brought in songs that were never put in it. *The extra songs.*
The evening's play log has it: the setlist moved on by C to its third
song, five pedal assignments on that song's rig, a stop of the rig and a
start of it six seconds later (counted as `POST /rig/up`, no
`/rig/restart`), after which the samples follow no setlist, and C then
went to the next two rigs in config/rigs/ by file name, neither in the
setlist. The desk has no Restart, so a restart there is Stop and Start,
and Start sent `POST /rig/up` with the rig's name alone; `rig.down` clears
the state file and `up` writes it afresh, so the run came up in no
setlist and C, whose job is Next, stepped through every rig. No setlist
file was written; only the record of which one plays was lost. The page
now keeps the setlist the rig up was playing, in this browser as it keeps
the last rig (`R.deskSetlistKept`, `sushi-rig.last-setlist`), and a Start
of that rig sends `setlist` and `song` with it (`R.deskStartResume`), its
title saying so; a Leave, or another rig started, drops what was kept, and
a Start the agent refuses as `gone` drops it too. The stand-in's `up` now
follows only the setlist it is asked for (`UiSave.came_up`), as `up` does,
which it did not model before; the phone's walk through the rig down and up (`test_ui_desk_phone.py`) now brings the rig up in the setlist it found it in, as the desk's Start does, since its song states that follow need one playing. *Being in one.* While a setlist plays the
Song plate's legend says "Setlist" (else "Song"), the well is lit amber
and its count bold amber (`R.deskSong`'s `playing` and `legend`), and its
title says how to leave: the well opens the Setlists tab, whose Leave is
live in Play. Only words and light change; nothing on the plate moves
between the two. Tests in `test_ui_desk_in_setlist.py`: rig.js's keeping,
resuming and the plate's words, the log's sequence in Chromium against the
agent's real MIDI listener on a stand-in FBV, a Start after a Leave, and
the plate at 1280x800 and 390x844 with Leave pressed from it. *Left as it
is.* Mute all is lost through a Stop and a Start the same way. A Leave key
on the plate itself would need room the column does not have. **Not run**
on the rig, a real FBV or a phone. *(2026-12-08)*

**The weekly dependency check (#143).** `docs/reference/dependencies.md`
checked again; nothing was upgraded and no pinned version changed. New
upstream since 2026-11-30: Ardour 9.11 (nothing under `libs/plugins/`
changed from 9.10, so `a-reverb` is the same), Playwright 1.65.3 (its driver
1.65.2, a lockfile bump for advisories and Node 26.14.0; Chromium
unchanged), and a rebuilt `ubuntu:24.04` image (2026-12-03). Release notes
read for the first time, all with nothing the rig relies on: lilv 0.26.4 and
0.28.0 (the duplicate-bundle change is for equal versions only, so the
higher Rubber Band still wins), python-osc 1.10.3 (the rig only sends an int
and a float over UDP), numpy 2.5.5, and Calf 0.90.4 to 0.90.9. Ubuntu 26.04
ships Calf 0.90.9 and x42-plugins 20251025, so the rig likely runs those,
not the versions recorded. Read from the source: Sushi's `master` and
`develop` are still 1.4.0, whose `jack_frontend.cpp` still gets each port's
buffer for 64 frames once per chunk (`jack_port_get_buffer(port,
framecount)`, lines 295 to 300 and 345); guitarix has no release past
0.47.0 and nothing on `detune` since. The qpwgraph row called #14 open; it
was closed on 2026-09-21. Still unreadable: GitHub's release pages and REST
API outside this repository, and gareus.org (403). *(2026-12-07)*

**qpwgraph 1.0.5, prepared for the rig (#321).** The owner said yes to
moving the patchbay from apt's 0.9.9 to upstream's 1.0.5, built from
source. `scripts/install-qpwgraph.sh` builds the tag `v1.0.5` (commit
`60aba1e`, the same on GitHub and gitlab.freedesktop.org; `46dc7a1` is in
it, and not in `v0.9.9`) into `/opt/qpwgraph-1.0.5`, links
`/usr/local/bin/qpwgraph` to it, and `--revert` removes both; the rig
starts `qpwgraph` by name, so PATH decides ([Environment](docs/reference/environment.md#qpwgraph-105-built-here-321)).
*Read from the source, `v0.9.9..v1.0.5`:* `qpwgraph_patchbay.cpp` is the
same file in both tags. Loading never reads the `version` attribute (it
is compared with "0.5.0" only under `CONFIG_CLEANUP_NODE_NAMES`, which
`qpwgraph_canvas.h` undefines), and the file is written only by Save (or
the quit prompt), with the running version in it; so a `version="0.9.9"`
file loads unchanged and `patchbay.PATCHBAY_VERSION` stays. Exclusive
mode, link maintenance and `-a` (`--activated`, a switch: the file is the
positional argument) and `-m` are unchanged; `-h` and `--help-all` are
gone (`-?`, `--help`), `-r`/`--remote` is new. The single-instance name
gained the PipeWire remote in 1.0.1 (`/tmp/qpwgraph:<user>:pipewire-0@<host>`,
commits `2c9795b`, `7624c06`), which the rig's `/tmp/qpwgraph:*` still
matches. `46dc7a1` adds one branch to `setupServer`: when the shared
memory can be neither created nor attached, it asks the socket, and with
nothing answering it takes over. Nothing on the session manager. Also a
use-after-free when a port goes away (`050d247`). "Qt >= 6.11" in the
ChangeLog is upstream's packaging (the rpm spec); the source still builds
against Qt 5 or 6, and did against 26.04's Qt 6.10.2 and PipeWire 1.6.2.
*Tried in an ubuntu:26.04 container*, headless (offscreen Qt, a session
bus, PipeWire 1.6.2 and WirePlumber 0.5.13), with stand-ins named as the
rig's: two virtual nodes with the iD14's description and port aliases, and
a JACK client called `sushi` with Sushi's port names, through `pw-jack`.
Each of apt's 0.9.9-1, a 1.0.4 built the same way (the release before
`46dc7a1`) and 1.0.5 was started as the rig starts it (`-a <copy of
Patchbay/rig.qpwgraph> -m`), from a clean slate each time, against the
same Qt and PipeWire:

| | 0.9.9 | 1.0.4 | 1.0.5 |
|---|---|---|---|
| makes the file's six links | 6/6 | | 6/6 |
| puts back a link removed with `pw-link -d` | yes | | yes |
| leaves a link not in its file (not exclusive) | yes | | yes |
| next start after SIGKILL, nothing cleared | exit 2, then up | exit 2, then up | up |
| next start after SIGTERM, nothing cleared | exit 2, then up | exit 2, then up | up |
| after SIGKILL, only `/tmp/qpwgraph:*` removed | exit 2 | | up |
| a second instance beside a running one | refused (2) | refused (2) | refused (2) |
| the same, after a recovery from a stale key | refused (2) | refused (2) | **both run** |
| the patchbay file afterwards | unchanged | unchanged | unchanged |

The failed start is what clears the stale key in 0.9.9. That 1.0.5 comes
up shows that after a kill both create and attach fail (the branch
`46dc7a1` adds), and 0.9.9's code is the same but for that branch; the
0.9.9 start that exits 2 leaves neither the key file nor the segment
behind (seen), so the start after it works. The rig's own
`start_qpwgraph`, run unchanged in the same container, took 2 attempts
after a SIGKILL and 2 after a SIGTERM with 0.9.9, and 1 each with 1.0.5.
Two things here differ from the #14 entry above, which is left as it was:
removing the socket alone did not let 0.9.9 start, and a retry always
did. That entry's "relaunch → dies; delete the socket first → survives"
would also follow if the relaunch that died had cleared the key itself;
whether it did on the rig is not known. SIGTERM, which `pkill -x` sends,
leaves the key exactly as SIGKILL does. A 1.0.5 that has recovered runs
with no key file and no segment (seen), so until it exits a second 1.0.5
creates them, starts beside it and, by the code, takes the socket's name; the rig stops every
qpwgraph before starting its own, so only one started by hand beside a
rig could do it. **Not run on the rig**: a real session (Wayland, a
session manager, the tray), the agent's systemd PATH, the iD14, Sushi, and
whether 1.0.5 starts first time there; the socket clearing, the
`SESSION_MANAGER` drop and the retries stay until it has. `sushi-rig doctor`
does not report qpwgraph's version, so nothing there changes. *(2026-12-07)*

**qpwgraph 1.0.5: the review's fixes (#321).** *apt could upgrade the
rig.* Each `-dev` package the build needs wants its library at its own
exact version, so on a machine behind the archive, installing them
upgrades PipeWire, ALSA or Qt as a side effect: the first container run
of the script had already upgraded three packages that way (`libssl3t64`,
`openssl-provider-legacy`, `perl-base`) without a word. The script now asks
apt first (`apt-get -s`) and, if any installed package would be upgraded,
lists it with both versions and installs nothing; `--allow-upgrades` goes
ahead after the list, `--yes` never does, and a removal is always refused.
Tried in two fresh ubuntu:26.04 containers. One was set behind the
archive, with PipeWire's libraries held at 1.6.2-1ubuntu1.1 against the
archive's 1ubuntu1.3, as the rig records 1ubuntu1.2: `--yes` refused and
listed six upgrades (the three PipeWire packages among them), and nothing
was installed; `--allow-upgrades --yes` then installed, and apt reported
exactly those six upgraded. The other was upgraded first: no upgrades, 0
upgraded, installed. *The rest:* the built binary's whole first
`--version` line must be `qpwgraph 1.0.5` (a binary saying
`qpwgraph 1.0.5 [HEAD]` is refused); a reinstall keeps a copy of the old
prefix aside and points the link at it in one rename while the prefix is
replaced (4.6 million checks of the link during a reinstall found it
pointing at nothing none of the times); `--revert` also removes what a run
stopped mid-way leaves (`.new`, `.old`); nothing is removed without the
script's `BUILT-FROM` in it; apt's `/usr/bin/qpwgraph` must be there before
anything is done; and the agent's PATH is read from the running agent's
process (its systemd main pid, or the pid in `agent.json`), else the user
manager's, with a warning when it finds another qpwgraph than the shell's
(tried with a stand-in process). `/usr/local/bin` before `/usr/bin` is now
written as expected and checked, not as fact. **Not run**: the refusal of a
removal (no state that makes one was found), and anything on the rig.
*(2026-12-07)*

**A restart no longer leaves the rig down (rig review of 4 Dec, B3: the
agent's restart and the CLI's).** *Before:* a restart checked only that its
rig's plugins were in plugins/, and let a rig that would not compile or wire
through, for `up` to refuse "in its own words" once `down` had already
stopped the rig. The review saw it with a broken machine file (Restart
pressed, the rig stopped, `up` refused, no rig at all), and the same follows
from the code with the interface unplugged or the amp's model file renamed.
*Now:* before anything is stopped, the restart compiles its rig and wires it
against the run's machine file and the live graph (`check_rig`,
`prepare_rig`'s compile and wiring with nothing written), finds the amp's
model file when the restart asks for the amp (`amp.resolve_model`,
read-only), then checks the plugins as before. A rig that fails is refused
with "X was not restarted: …", the reason in `prepare_rig`'s or
`resolve_model`'s words, and what became of the rig left as it was:
"Nothing was stopped: X plays on." only when its group runs and its Sushi
and amp are alive; "Nothing was stopped, but X is NOT playing: sushi (pid N)
has exited; its log is …" when the holder outlived a crash of either (the
agent reads what its watch saw, the CLI the recorded pids); "Nothing was
stopped." when its group is gone. If `up` still fails after `down` (a child
that will not start, a file edited since), a rig whose group was running is
brought back as it was running: compiled from the rig file bytes its
compiled config records (#142's `_meta`, read before `down`), with the
options it ran with, so neither an edit of the file since nor `restart
--amp` is in it. That includes a rig whose Sushi or amp had crashed, which
bringing back can only make sound again; a rig whose group is gone is not
brought back, and its restart fails as before. Before bringing it back, the
failed start's logs are moved to `logs/failed-restart/` (an earlier
failure's emptied first), and the failure names them there. The answer is
still the restart's failure, then "The restart did not take, so X was
brought back as it was before the restart: it plays on." when nothing says
otherwise; when the start that brought it back warned (an amp that did not
start, a link not made), its warnings follow and "plays on" is not said;
when its Sushi or amp is not alive, "but it is NOT playing: …"; or
"Bringing X back as it was playing failed too: …". A start whose processes
did not all stop is not brought back beside: the agent keeps that group
held and in `/health` for `down`, and the CLI's `up` now says the group is
left (`StuckStart`) and how to stop it: with `ps` and `kill` on the group,
since its supervisor writes the state file only once the rig is up, so a
failed start leaves none for `down` to find. (Corrected in the review of
PR #329: this said the state file that names the group was kept, which
that path never reaches.) For the agent, a restart that brought the rig back is a start
like any other: its warnings are kept for `/health` (`agent.warnings`), the
master dip and the measured block of the run before are dropped, Mute all
is checked against Sushi, and the play log records the failed start's first
line (`cause`) beside the last line of the answer, and counts the run from
its start. `/health` names the rig a failed restart was for
(`last_error.rig`) only when no rig is running after it, since a Start
offered for a rig that plays on would be refused. The whole restart, the
bringing back included, is one LIFECYCLE_TIMEOUT (120 s); a restart that
runs out while bringing the rig back says the failure it was bringing it
back for in its 504. Tested with the supervisor's real process groups (a
restart whose Sushi will not start, brought back; one whose start warns
as it comes back; both failing; a start whose group will not stop, not
brought back; the failed start's logs kept; a Sushi killed and a restart
refused; a restart abandoned while bringing back), the real compile and
wiring of a frozen rig against the captured graph (a broken machine file;
an empty graph for the interface gone; a model renamed or named and gone),
and the CLI's `restart` with `down` and `up` stood in. With the source of
the first commit reverted and the three stand-ins of `check_rig` taken out,
10 of the first 13 tests fail (the other three check what must not change);
with the review fixes reverted, 18 of the 22 tests added for them fail; of
the other four, three (the rig bytes handed on by `up` and `prepare_launch`,
and read before `up`) fail when that forwarding is dropped or the read is
moved after `up`, and one is the control of a model that is there. **Not run**: real Sushi, qpwgraph or
Carla through a restart that fails and comes back, the iD14 unplugged on
the rig, and a 504 while bringing back in anything but a stand-in. The
page's band, its reason and its Start button are not part of this.

**Words and pictures for the desk (step 15, #224 part 5, #21).** The
guides, the reference and the README describe the desk, the one screen, in
its own labels: the plates (Rig, Status, Load, Master, Mute, Mode), the
message line and Undo, Tuner, Song and Record, the rack and its units, the
mix and a channel's panel, and the panel's seven tabs. Nothing in them
names the old rack, the stage, the lock, the New rig screen, the Library
drawer, RIGS, PEDALS or the song band, except as the history of a route or
a measurement. *New.* `docs/guide/setlists.md`, #224's part 5: the Song
plate, making, playing and changing a setlist, songs whose rig has gone,
the phone, and what goes wrong; the guides' README and the root README
link it. `troubleshooting.md` gains "From a terminal" (#21: `status`,
`up`, `down`, `restart`, the PATH and "a rig is already running"); `sushi-
rig logs` and `up --headless`, which #21 names, are not commands now and
are not written. *Changed.* `web-ui.md` goes from 2,526 lines to 1,334:
the old screens' sections are gone, and it says what the desk is, with the
phone's layout, the dials and faders, and a note that every run on the rig
it records was made on the screens the desk replaced. `midi.md`'s
"Assigning from the rack (#192)" is "Assigning from the page (#192)", and
its links and `agent.md`'s follow. `docs/ui/rack.png` and
`docs/ui/stage.png`, which nothing links now, are gone. *Pictures.*
`tests/guide_shots.py` takes them all from the fake rig in Chromium at
1280x800 and 390x844, at twice the density: desk, desk-phone, setlists,
setlists-phone, start-a-rig, shaping-a-sound, amp, add-a-plugin, save-and-
revert, recording, channel and pedals; rack, stage-phone, library and new-
rig are gone. *Left as it is.* New rig's form in the Rigs tab draws its
fields about 142 px tall, before and after the switch (#318), so it has no
picture; `guide.py`'s docstrings still name the old screens' `from`
values. No Help key leads to the Setlists guide yet (the User guide key
does). *After review.* A key that cannot act now keeps its word and is
faded; a press says why on the message line (Save's "No rig", Remove's
"Last channel"), and the guides say so where they had it reading the word.
Switch and Stop ask before dropping unsaved changes (C, Go, Next and Back
do not); Save as is an Undo step that cannot be taken back; Save as… and
Revert… open in Play; Back is live in Play. The pictures wait for what
each shows; the free space, the saves' times, the commit's dates and that
page's clock are fixed, so save-and-revert.png is the same file run to
run; a stand-in with no recorder answers GET /record as the real recorder
does for its rig. Troubleshooting adds the patchbay (qpwgraph, the Links
lamp) and `LV2_PATH` for a hand-run Sushi (#21); #21's crossover note is
left out (no rig's plugin with bands and crossovers was found to check it
against), and HOWTO.md is the guide. Mute all is released, never Unmuted
(the desk's key always reads Mute), and xruns are the Load plate's; a test
keeps the old screen's MUTED band, XRUNS tile and Unmute out of every page;
the Master fader's title while muted says Mute all too.
**Not run** on the rig, a phone or Carla: every word was checked against
the page over the fake rig only.
*(2026-12-08)*

**The visualiser: 30 s, a rig starting, and the Load plate's key (#230).**
*Idle time.* It shows after 30 s with no touch unless set otherwise; it was
10 s. The whole setting was always kept, so a browser holding 10 s it was
never asked for waits 30 s now; a time typed in Help is kept (`idleSet`).
*While a rig is
brought up (#230).* A command running with no rig up (a restart between
its down and its up, a Start) shows it at once, hearing nothing: no
capture and no tap, so nothing is added to the graph being wired. It goes
as soon as the command ends, whether the rig came up, the previous one
came back or it failed, with the failure on the line, and after 60 s
whatever happens; a touch puts it away for that start, and a whole idle
spell follows before it shows by itself. A live switch, a refused restart
and a Stop show nothing. *After review.* Only a Start, or a command that
can restart a rig (restart, switch, reload, Add amp, revert, undo, a song
change, a channel loaded or removed) begun with a rig up, counts: a
setlist's edit with no rig showed it and swallowed the next press. One
unanswered /health no longer closes and reopens it. A showing still
opening its input as a restart begins stops the capture and lets the tap
go. WebGL and the microphone's permission are read as the page loads, so
the key is faded with its reason from the start; a Show now refused at its
start says why on the line, and a microphone allowed later brings the
key back. Help's note says "Stopped by a glitch", "Graphics lost" and
"Could not start here", not "Stopped" and "Off". Whether a rig was up is
taken only from an answer between commands, so an undo after a Stop does
not count. *The Load plate's key.* As the owner chose on 8
Dec 2026: Load 216 px, Status 234 and Master 126 (they were 126, 270 and
180), the Rig plate as it was. Beside the load, on the laptop only, a
**Visualiser** key shows it now, as Help's Show now does; where it cannot
start here it is faded in place, its title says why (screensaver.js now
says its gate's reason as `why`), and a press says it on the line
(`R.deskVisualiserKey`). The desk stacked (932 px or less) has none: a
phone is no secure context, so it could never show it; a laptop window 900
to 932 px wide has no key but still shows it. A lamp's sides are 4 px on the
laptop, so Record is whole; the master's value is capped at its plate.
Tests hold every lamp's word, the master's widest values ("−60.0 dB",
"−∞ dB"), the key's word and the Rig plate's name and state whole at 1280
and 1440, and nothing moving as the key fades, comes back and is pressed.
The guide pictures with the top row are taken again. **Not run** on the
rig: the restart path ran over the fake agent's own `busy` only.
*(2026-12-08)*

**New rig's form a thumb high, its picture, and a Help key for Setlists.**
*Fixed.* In the Rigs tab New rig's form drew a channel's name field 142 px
tall and its pickers 177: the old screen's share of a wrapping row (180
and 200 px) was taken as a height in the panel's column. Each field is now
a row, its word then its control at 44 px, across the channel's box; a
channel's name field says Name under its Channel N legend, its accessible
name unchanged. A test holds every field 44 px high beside its word, with
two channels, at 1280x800 and 390x844 (fits, no sideways scroll); it fails
without the fix (157 and 177 px). *New.* `docs/guide/img/new-rig.png`
(`guide_shots.py`'s new_rig: the form with a name typed, from Rig name to
Create; at 1280x800 the panel is 8 px short of holding the row of Close
form, Save as… and Revert… whole as well, so the picture starts below it
rather than show it cut by the tabs) in building-a-rig.md. Help's twelfth key, Setlists, opens
setlists.md (`HELP.setlists`, "About setlists"), last, filling the fourth
row of three, so no key moved. Tests: the decision (`deskHelpLinks`,
`helpLink`) and the key in Chromium to the guide and Back to the desk.
**Not run** on the rig or a phone. *(2026-12-08)*

**The agent not answering, said and timed (the rig review of 4 Dec 2026,
B2a and B2b, the page's half).** *Fixed.* The page's `fetch` had no limit,
so a hung agent, or the laptop's Wi-Fi gone, left the desk on "Up" for as
long as it lasted (observed in the review: 30 s of a stopped clock). A GET
now has one (`R.requestTimeout`): /health 4 s, any other 30 s, longer than
the agent's own 20 s for a read of Sushi so that a slow Sushi is said in
its words; a write has none. With /health unanswered the Rig plate reads
Not answering, and beside it, in "Unmeasured"'s place, when the agent was
last heard ("5 s ago", counting; `R.deskHeard`), also in the Agent lamp's
title; the line's words stay "Agent: not answering", so it is one message
while it lasts. What writes is faded, as the agent being gone already made
it. *Held.* A child of the run gone with no crash record, as after an agent
restarted and adopted the rig, was shown only on the old desk; the desk is
every screen now, and a test holds it red on the laptop and the phone.
Tests: the limits, the words, a hung /health at 1280x800 and 390x844
(Not answering within 7 s, counting, Start and Save faded, Up again once
answered), and the dead child at both; each fails without its fix.
**Not run** on the rig: the hang was a /health left unanswered in Chromium,
not a stopped agent or a dropped Wi-Fi. *After review.* A 4 s limit took
a busy rig for a gone one: with /health taking 5 s every one was given up
unheard, and the desk went Not answering for as long as it lasted, Mute
all faded and unlit on a muted rig ("No rig is up to mute"), the lamps
dark, the record clock 0:00 and Stop faded, the visualiser closed. On the
rig /health can take seconds (`describe` is synchronous: the first wiring
look waits on pw-dump and pw-link, a setlist adds its files). Now a
/health still waiting past 4 s is said Slow, counting ("Slow · 6 s",
`R.deskHeard`), and the desk keeps what the agent said last; it is given up
at 15 s, and only then Not answering. Mute all is never faded or unlit on
the agent not answering alone (`R.agentUnheard`): it stays as the agent
last said, and a press is still sent. The Sender's rig is the one last
heard (`R.healthHeard`), so a fader's move queued behind one in flight is
no longer dropped, unsaid, when a /health fails between. /live and
/live/plugins wait 45 s, longer than the agent's 20 s to reach Sushi and
20 s for its snapshot; the limit is a timer and an AbortController, for
Safari before iOS 16, and covers the body, so a body cut off by it is the
agent not answering, not "200 OK"; times are `performance.now()`. Tests:
the limits, the slow words, Mute all and the rig kept, an agent answering
/health in 5 s over 20 s (Mute all enabled and lit, the lamps, Stop and
the clock kept, the visualiser told the rig runs at every poll, Slow said),
a hung /health at both sizes (Slow from 4 s, Not answering at 15 s, Mute
all lit and pressable), and a fader's queued move sent across a failed
/health; each failed on the code before. A body cut off after its headers
has no test. *After the re-review.* Slow was kept
in one slot every /health set and cleared, so a push's own /health
(`readLights`, on a pedal's "midi") answered while the poll's still waited
hid it, and covered /health alone, so a poll held on /live said nothing
for its 45 s: Slow is now the poll's (`state.pollAt`, set and cleared by
the poll alone), whichever of its questions waits. Mute all's press was a
write with no limit, the key faded and unsaid while it hung: it says
"Sending…" on the line, and at 15 s (`R.MUTE_TIMEOUT_MS`) "Not confirmed",
that it may or may not have landed (`R.muteOutcome`); its body names the
state asked for, so a late one cannot invert a later press. `muteView`'s
unused `unheard` and `R.healthHeard`, never called, are gone. Known and
left: the Sender keyed on the rig last heard sends a fader's queued move
across an outage, so if the rig was switched elsewhere meanwhile it goes
to that rig, where before it was dropped unsaid; the browser tab's title
(`R.rigStatus`) does not say Slow, the desk being every screen; and
`performance.now()` does not move while a laptop or phone sleeps, so
"N s ago" reads low after a wake. Tests: a push's /health answered during
the poll's, a poll held on /live (Slow from 4 s, counting), a mute press
left unanswered (Sending…, then Not confirmed at 15 s, the key back), the
outcome's words and the limit; each failed on the code before. Slow's
title says "No full answer from the rig", the whole poll's, /live
included. Left: "Not confirmed" stays on the line after a poll has shown
where Mute all is. *(2026-12-09)*

**Words that were wrong (the rig review of 4 Dec 2026, B8, the page's
half).** *Fixed.* Mute's key and D's Mute all job said the guitar's tuner is
shown big while muted; the big tuner went with the stage and the rack, and
the Tuner plate reads on the same size, so neither says it now, nor do
app.js's and style.css's comments on the tuner. Play's title in Edit read "Back to Play: one press.
dials, …"; the sentence now starts with a capital. The visualiser, stopped
by a glitch or unable to start, said to tick its box again; the box went
with the foot line, so it says to switch Visualiser off and on again in
Help. Tests: each title and line in a bare page or Chromium; each fails
without its fix. *Left to the agent:* "the guitar runs dry" where it is
silent; "Rig down" while an orphaned rig plays (/health has no `orphaned`
for the page to read, so the page's half waits on the agent's); "Sushi did
not answer within 20s" left up after a recovered hang; "Amp not wired"
after a PipeWire restart (B2d). **Not run** on the rig. *(2026-12-08)*

**/live every 5 s while the push stream is open (the rig review of 4 Dec
2026, A3, the page's half).** *Changed.* The page read `/live`, a full read
of Sushi on the laptop that plays, once a second for as long as it was
open, beside the push stream that already brings every change the agent
makes or hears; the reason in its comment, an OSC panel talking to Sushi
past the agent, was retired. With the stream open it now reads `/live`
every 5 s (`R.pollReadsLive`, `R.LIVE_STREAM_MS`), and at once on a push
or a gesture of its own; with the stream down, or no good answer of this
run held, every second as before. `/health`, the log, the amp, the
recorder and Undo stay at the second. The agent pushes `live` for every
CC the running rig's cc_mappings map (`moves_sushi`, read in the code). The
agent's half, one held Sushi connection instead of one per request, is
not in this. Tests: the decision; a page's reads over 10 s of its clock,
one to three of `/live` with the stream open (ten without the change) and
ten with it refused, as before; and a change at Sushi that nothing pushes
(the delay bypassed at the fake, as something outside the agent would)
shown within 5 s of the page's clock with the stream open, so the slower
path stays in sight. The browser tests that changed the fake Sushi
directly, standing in for a pedal, a restart or a crash, leaned on the
second's read; they now push as the agent does for those (`Served.push`:
`live`, or `supervisor` for a crash recorded), found by running them all
with the stream's read at 60 s. One stands for what no agent pushes,
Sushi gone quiet: its line waits 7 s for "Sushi unreachable", the 5 s and
a poll's second. One held the next read of `/live` and waited 5 s for it
(2 of 6 runs missed it): it pushes, as a read is asked for. A control's value sent is shown until a read of the rig
begun after the agent confirmed it (`R.Sender`), and a poll that only held
the read made before the change counted as one: the control went back for
a moment, until the push's read (a phone swipe's master was found so, in
3 of 6 runs of a few tests together, and in none without A3). The held read's poll is now the one checked (`liveSeq`);
the amp, read every poll, is checked against the poll. Test: a bypass
whose push does not come stays as sent through such a poll, and the read
within 5 s has it. From the review: a poll starts a second after the last
ends, so the read was due by 6 s, not 5; it is now due a second sooner
(`pollReadsLive`'s `pollMs`), and comes by 5 s and one poll's own time.
"Streaming" was the EventSource being open, and one left open with
nothing on it (a phone that roamed, a laptop gone without closing) held
the page at 5 s for as long as it stayed so: the agent's 15 s heartbeat is
a comment, which a page never sees. The stream now counts while the agent
is heard on it (its `hello`, each `changed`), and one quiet for 30 polls is
taken for gone (`R.streamHeard`, `R.STREAM_QUIET_POLLS`): `/live` every
second, and the stream opened again. Polls, not the clock, so a clock that
jumps is not 30 s of nothing. **The agent changed too:** its heartbeat,
every 15 s of quiet, is a named event, `heartbeat` (`data: {}`, no `id`),
not a comment (events.py `HEARTBEAT_LINE`), so a quiet stream that is fine
is heard on and kept. The
stream's first open reads the rig too when a read began before it was
there. Two more tests changed the fake Sushi and passed on a push that
happened to follow something else (the master's limiter bypassed after an
add, a pedal's volume): they push, as the agent does; and Sushi gone quiet
in the states the desk holds still for waits 7 s, as its own test does,
since nothing pushes it. Found by reading every place a test changes the
fake, and each shown to fail with the read at 60 s and to pass with its
push. Tests: the agent's heartbeat as a named event, again after a change
(times out with the comment); a quiet stream with heartbeats kept past 40
polls, never opened again, `/live` every 5 s (fails both with the comment
and with the page not listening for it); the decisions; a stream that says hello and then nothing,
read every 5 s, opened again after 30 polls, and read every second while
the new one says nothing (it fails without the change at the reopen, and,
reopened but still counted as streaming, at the second's read); and the
delay bypassed at the fake while the stream is held back, shown as it
opens with the page's clock stopped (it fails without the first open's
read). **Not
run** on the rig: the saving in CPU is not measured, and no phone has
roamed with the page open. *(2026-12-09; the review, 2026-12-11)*

**Undo is read once this page's writes have landed, not mid-drag.** *Fixed.*
The page reads `GET /undo` again once its writes pause for 150 ms
(`UNDO_READ_MS`), so a dial's drag is one read, not one a write. The pause
was timed from the last write that landed, and the next of a drag is sent
as that one lands: on the rig, a write slower than 150 ms had the page read
Undo mid-drag, and the poll read it too once the pause had run out. Now a
write sent stops the pause, nothing reads Undo while one of this page's is
in flight (the pause's own read, the poll's), and the pause starts from
the last landing with none outstanding (`undoReadLater`). A press of Undo
still reads at once and waits, as it did. So while a long write of this
page's runs (a rig switched), the poll does not read Undo, and a change
another device makes meanwhile shows on the key once it ends. Test: a
dial's drag with one write held 600 ms before it goes: no read of `/undo`
from the first write sent to the last landed, and the first after it at
least 150 ms on (failed 3 of 3 without the change, a read mid-drag).
From the review: a write in flight held the read back for as long as it
hung (a POST stuck on a dead phone connection, a long switch), so a change
another device made meanwhile never reached the key; one held 6 s kept it
stale throughout. A write now holds the read back for 3 s from when it was
sent (`UNDO_WAIT_MS`, `R.writesHoldUndo`), the bound a press already waits:
the key is stale no longer than that and a poll. Tests: the decision; a
bypass of this page's held unanswered, another device's change named on
the key after 3 s and a poll (4.3 s in 3 of 3 runs), not at 2 s (failed 3
of 3 without the bound). *Known, not fixed here:* the same stuck write
holds a push's read back for as long as it hangs (`settlePush` waits
while any write is in flight), so the page shows another device's changes
only at the 5 s read meanwhile. **Not run** on the rig. *(2026-12-11)*

**"Not confirmed" for a change that may have landed, "Not changed" for a
refusal.** *Changed.* Every failed write of a control was said as "Not
changed: …" on the line, "Refused: " in its title and "was refused" on its
tab. With #358 the agent answers 502 when Sushi does not confirm a set
within about 0.5 s, and the value may land after; a 504, or no answer at
all (the connection dropped), is as uncertain. Those are now said as "Not
confirmed: …", "Not confirmed: " and the reason in the control's title,
and "A change to delay may not have been applied." on the tab
(`R.writeUncertain`, `R.writeFailedWord`, `R.failedLine`, `tabMarks`'s
`unconfirmed`); the rack's channel input says the same. The 502 is told by
its `code: "not_held"` alone, never its words; a 502 with no code is said
as a refusal, as are a 4xx, a 500 and the page's own refusals. Not every
502 the agent gives with no code is one yet: a set past its strict
timeout, Sushi gone during the change, and /live/parameters (the mix's
knob, whose answer drops the code) may have landed, and #367, an agent
change, marks them `not_held`. A 504 where nothing changed (the
version probe, Sushi not answering) is said as not confirmed, on the safe
side. From #366's review: Mute all said "Not muted" for a 502 `not_held`
(it goes to Sushi as a set of the master, which may land a moment later)
and for a connection dropped, and now says "Not confirmed"
(`muteOutcome`); a pedal's assignment said "Refused: Not assigned: the
agent did not answer" and says "Not confirmed: A: …" on the line and in
the pedal key's title (`pedalOutcome`); a unit's remove, move and pedal
keys take the same decision for their titles.
Tests: the decision for each status and code; the tab's words; and on the
desk, a dial's write answered 502 `not_held`, 504 and dropped (each fails
without the change on the line, and again with the title or the tab left
as it was) beside 502 with another code and 409, said as before; Mute
all's decision for each status, and on the desk its 502 `not_held` and a
drop; the bypass light, a strip's fader, a panel's switch and a pedal's
assignment, each answered uncertain (each fails with its title put back
to "Refused: "). One assertion changed: a mute whose connection failed
with no status was "Not muted", and is "Not confirmed". With
it, two from the second reviews of #356 and #357: three test comments
still called the heartbeat a comment line the page never sees, and now
name the `heartbeat` event; and a write's age, which bounds how long it
holds Undo's read back, was by the wall clock, so a clock stepped back
left a hung write young and the key stale for as long as the step. It is
by `performance.now()` (test: the clock stepped back an hour with a write
held, the key updated within 5.5 s; fails with the wall clock). And
`volumeFader` reads its failure's words once, not twice. **Not run** on
the rig, nor against the agent that sends `not_held`. *(2026-12-11)*

**The desk reads the agent's graph and links looks, and a take's trouble
(#344 and #347, the page's half).** *New.* The agent's halves (#344,
#347) are said on the desk. A supervisor problem of `kind: graph`
(Sushi not in the audio graph, PipeWire stalled, PipeWire not running)
lights Engine, not Agent's "a problem", with "Not in audio graph · Stop,
then Start" (or "PipeWire stalled", "PipeWire not running") on the line.
`supervisor.links` lights Links red, naming the links missing ("Not
linked: Sushi out 1 → iface playback FL"), with "Not linked · Stop, then
Start"; a look that could not be made is dark, "could not look", its
problem the title. The agent's words name a Restart, which guards unsaved
work. The desk has no Restart key (the owner, 5 Dec 2026), so it says
Stop then Start, and the title says to Save first where there are unsaved
changes, since Stop and Start reload the rig file (`deskRestartTell`).
The rack's Broken band keeps its Restart. The interface is not guessed
at: every link of the patchbay touches it, so links missing cannot tell
an interface unplugged from one link taken away by hand. A take that
stopped writing (GET /record's `error`) says "Not writing · take 02",
red, and to press Stop; one losing frames (`lost_frames`) says "Audio
lost · take 02", with how long; either lights Record red
(`recordTrouble`). A Record refused for room (409 `space`) says "Disk full
· not recording", the seconds that fit in its title. GET /live's 504 at
its 2 s deadline, "Sushi is not answering: …", is the same timeout as
"Sushi did not answer within …" (`liveReadClass`), so a dismissal of the
one holds as the agent's words turn into the other. The shapes are
master's agent (#344, #347, the recorder's `space`), not in this branch:
the tests build them, or stand them in on /health and GET /record. Tests: each
decision, and in Chromium the graph problem, links missing then not
looked at, a take that stopped writing, and a Record refused for room;
each fails without the change. With it, from #345's review: Mute all's
"Not confirmed" stayed on the line until dismissed, though the key shows
what the agent says once a poll reads it; it now goes once a poll begun
after the press has /health answered, and Messages keeps it
(`R.unconfirmedOver`; tests: the decision, and on the desk with /health
held then let go, failing without it). The two Mute tests of #366's
review hold /health while they read the line, since it no longer stays.
And from #366's re-review: a move's or remove's line said "Not moved" or
"Not removed" where its key's title said "Not confirmed"; the line now
takes the same decision ("Not confirmed: move delay up",
`R.failedTitle`), and the channel panel's Load, Remove and Reload say
"Not confirmed: " in their titles where they hard-coded "Refused: "
(tests: the decision; a unit's Remove and a move answered 502
`not_held`, which fail with the key's `uncertain` forced off and again
with the old line words; the panel's Remove with its connection dropped,
failing with "Refused: " put back). Mute's reason has a colon where it
had a comma. **Not run** on the rig, nor against master's agent.
*(2026-12-11)*

**After the switch: the docs say the desk, and REPLACED-TESTS.md is
retired.** web-ui.md's present-tense "old page" lines now say the old
screens in the past, its notes on the stage at a phone's width and the
drawer on a phone are about the desk, and its account of the old
addresses is corrected: `#desk` is left as it is, not put back to `/`
(rig.js's `OLD_ADDRESSES`). ui/__init__.py's module docstring, which
described the rack and the stage screen, is rewritten for the desk and
points to web-ui.md for what each part shows. The stage's band, LOAD and
XRUNS in agent.py, setlist.py, amp_live.py and top.py are the desk's Song
and Load plates; words only. One behaviour moves: the guide's "Back to
the rig" (`guide.BACK`) goes to `/` for `desk`, `stage` and `rack`, where
it went to `/#desk`, `/#stage` and `/#rack`, which the desk drew the same
or put back to `/`; `new-rig` still goes to `/#new-rig`, which opens New
rig's form. Tests: test_guide.py's expected hrefs and a new pure test of
all four, and test_ui_desk_tabs.py's two Help tests, each failing with the
old `BACK`. tool/tests/REPLACED-TESTS.md had nothing left to move (its
section 4 empty): its "Feature gaps for the owner" table is moved whole,
every row and column in its own words, into web-ui.md's "Old features
left off the desk" (the owner's 5 Dec decisions, the sizes, the old tests
that held each, and the caveats: RIGBOX still ported (part) for the top
third, the desk without a master strip, BACK stopping at the first song),
and the file is removed. The test files that named it
by path name it alone, in the past tense; web-ui.md says how to read its
last version from git. What only ui/__init__.py's old docstring said and
the desk still does is now in web-ui.md: a stop's `take check` verdict and
the recorder's clock (Record), Save's count of what the agent saw and its
refusal for a v1 run (the Rig plate), and Save as's name rule (Rigs). No
code, CSS, route or test is removed. **Not run**
on the rig. *(2026-12-17)*

**Old page, part 1: rig.js's rack and activity-zone helpers removed.**
Fourteen top-level declarations in rig.js that nothing on the desk reaches
(no call from app.js, index.html, screensaver.js or visualiser-eq.js, nor
from rig.js itself) are removed, with the comments above them: the rack's
`mixValueOf`, `summaryOf`, `channelLevels`, `unitRow`, `unitTapped`,
`bypassSeen` and `tabLeft`; the old page's `isDismissed`, `lastSaveText`,
`takeTyped` and `cuffPercent`; the stage's `stageAmp`; and the old
activity bar's `ACTIVITY_SHOWN` and `activityView`. The desk's own
(`keyDismissed`, `deskDials`, `deskCuffPercent`, `recordCall`,
`activitySeen`, `deskMessageRows`) stay, and five comments that named the
removed ones say what the desk does instead. A reachability check over
the static files found the same declarations unreached after as before,
less these fourteen, so nothing else became dead. Tests: five pure tests
of removed code only are removed (the last save's text, the stage's amp,
the activity bar's choice, the slim rows, the typed take name, whose one
live line, `recordCall("")`, another test already asserts); nine keep
their live checks and lose only the lines on removed code, six of them
asking the live function instead (dismissed keys through `keyDismissed`,
and five cards' first dials through `deskDials` where their phone summary
was read); the shimmer's and the echo's Mix value, which the summary said,
is asserted as the desk's dial says it (`mixPosition`, `formatValue`,
`deskDialText`: "50"). No CSS, route or desk behaviour changes. **Not run** on the rig.
*(2026-12-17)*

**Old page, part 2: the stage's step buttons and rig dropdown removed.**
The owner left the stage's half-dB step buttons off the desk (STEPS,
5 Dec 2026), and the stage is gone, so rig.js's decisions for them and
for the stage's rig dropdown are removed: `VOLUME_HOLD_MS`,
`VOLUME_REPEAT_MS`, `VOLUME_REPEAT_MAX`, `VOLUME_SAME_DB` and
`volumeNudged`, and `rigSelect` and `rigSelected`. Nothing on the desk
called them; the desk's faders step with `volumeStepped` and `volumeKey`,
and the Rigs tab picks with `rigPicker`, which stay. The CSS for the
volumes the desk never builds goes too: `.volume-stage`, `.volume-rack`
and `.volume-strip` (the one fader the page draws is the desk's master,
`.volume-desk`). A reachability check over the static files finds no
declaration newly unreached. Tests: test_ui_stage.py's step test and
dropdown test are removed, being tests of removed code; the step test's
two lines on live code (a step is `VOLUME_STEP_DB`, half a dB, and a
wheel's notch near a whole dB snaps to it) move into test_ui_knobs.py's
volume test. test_ui_stage.py keeps its lock test for now. **Not run** on
the rig. *(2026-12-17)*

**Old page, part 3: the band's jump list, the rack's setlist buttons and
Add channel's call removed.** The owner left Add channel off the desk
(ADDCHAN, 5 Dec 2026), and the stage's song band and the rack's setlist
panel went with the old screens, so rig.js's decisions for them that
nothing on the desk calls are removed: `addChannelCall` (Add channel's
call), `jumpCall` and `bandSongs` (the band's list of songs to jump to),
`setlistActs` (the rack's Play, Go and Leave), `gapAt` (the rack's drop
gap) and `rigMatch` (the old Rigs search). The desk's own setlist and
song calls, `setlistSongsCall`, `songsBody`, `setlistRows`, `songBand` and
`newRigCall`, stay. A reachability check over the static files leaves
only `eqX` and `eqOctave` unreached, which the visualiser's work has. The
agent's routes stay: `POST /rigs/<name>/channels/add`, which the agent
tests use to set a rig up, and `POST /rig/setlist/song`, an API route the
owner has not decided on. Tests: test_ui_song_band.py's jump and band
list tests are removed, being tests of removed code; test_ui_setlists.py
and test_ui_channel_load.py lose only their lines on removed code. **Not
run** on the rig. *(2026-12-17)*

**Old page, part 4: the old screens' lock removed.** Play is the desk's
lock, by its own rule (`PLAY_RULE`, `playHeld`), and every live caller of
the old lock passed it nothing, so rig.js's lock goes: `lockRefusal`,
`LOCK_OPS`, `STRUCTURAL` and `SETLIST_LOCKED`; the `locked` option of
`ampCard` and `addAmpOffer`, which the desk never passes (it holds Amp on,
Add amp and the model by `playHeld`); `undoButton`'s `screen` and its
"stage" branch, with the `screen` the page's Undo carried to it, always
"desk"; and Help's `from` for the stage, the rack and New rig, so a link
names only the desk (the guide's Back still takes the old screens' `from`
from a link kept elsewhere). `undoButton`'s `locked`, which is Play, stays.
A reachability check over the static files leaves only `eqX` and
`eqOctave` unreached. The six desk tests that read `LOCK_OPS` to hold
that Play holds everything the old lock refused now read a frozen copy of
it, test_ui_desk.py's `OLD_LOCK_OPS` (checked equal to `LOCK_OPS` before
it went), so none is weaker; test_ui_desk.py's test of it asks
`playHeld` of each op, locked and not. Tests of the old lock's own words
go: test_ui.py's `test_the_lock_refuses_structure_and_lets_sound_through`,
and test_ui_stage.py, whose one test left was the stage's lock; the lock
lines in test_ui.py's two amp card tests (and its model picker's locked
case), test_ui_channel_load.py,
test_ui_channel_remove.py, test_ui_midi_assign.py, test_ui_reload.py and
test_ui_setlists.py go, the rest of each kept. test_ui_help.py asks the
desk's links, and that an old screen's is no longer carried. web-ui.md
names `OLD_LOCK_OPS` where it named `LOCK_OPS`, and ui_fake.py's note on
32-bit values names the desk's ported stage tests. **Not run** on the rig.
*(2026-12-17)*

**Old page, part 5: the page's own leftovers in app.js.** What the old
screens drew and the desk never does goes from app.js: the level and strip
updaters (`window.sushiRigUpdaters` counts the rack, the amp and the
master); the offers on activity results, which the desk never draws (the
pedal panel's Save & assign and `saveThenAssign`, the wiring result's
Reload or Restart and `startReload`, the failure line's action and Add
amp's offer), while an outcome's own `offer`, which a key's second press
sends, stays; the activity zone's questions (`actAsk`), since the desk asks
on its armed keys, with `wiringActivity`'s and `loadActivity`'s and the
load panel's `ampAsk`; `restartForEdit` and the restart confirms, which
nothing set. rig.js's `songBand` loses `canOpen`, its `locked` option and
its own Leave, since the desk's Song plate and Back key always passed
`locked` and Leave is the Setlists tab's; `setlistSong` becomes
`setlistLeave`, its one call. test_ui_song_band.py drops its lines on
those three, the rest kept. Four desk tests (keys, rest, rig, panel) and
the amp's drop their checks that an op is or is not in test_ui_desk.py's
frozen `OLD_LOCK_OPS`, which were constant once the lock went; each keeps
its check of Play's rule, and test_ui_desk.py's test holds Play to every
op in the list. web-ui.md notes that ADDCHAN's and STEPS's tests were
removed, and midi.md says a refusal for unsaved work is saved on the
desk's Save key. **Not run** on the rig. *(2026-12-19)*

**Old page, part 6: the old page's CSS.** style.css loses the rules that
can match nothing the desk draws: 132 rules whose every selector needs a
class no live script or index.html sets (the old rack, stage, drawer,
activity zone, Pedals panel, tuner, lock, Undo, steps and the rest), and
the dead selectors in 9 lists whose others live (`.empty`, `.act`,
`.channels .agent`, `.shown .label/.value/.note`, `.wiring .selector`,
`.files code`). Five of those went dead with part 5's offers (`.act`,
`.rig-act.primary`, `.rigfile-result .offer`) or never matched on the desk
(`a.rig-act`, `.dismiss.small`). Comments left describing removed rules go
with them, and so do the empty phone blocks and blank runs left by earlier
pruning. Every rule removed holds a dead selector, and no other rule
changed, checked by comparing the parsed rules. Every element's computed
style in the desk's Play, Edit, a unit's panel and each of the panel's
tabs, at 1280x800 and 390x844 over the stand-in rig, is the same before
and after. **Not run** on the rig. *(2026-12-19)*

**When the amp dies, the guitar plays dry, and the amp comes back alone (rig
review of 4 Dec, B1).** *Before:* the review killed Carla and the guitar went
silent within half a second, with the rest of the rig healthy and nothing
done about it until the whole rig was restarted; a manual `pw-link` of the
guitar into Sushi brought the sound back, and qpwgraph left that link alone.
A rig whose amp model file was gone was refused outright, so a renamed model
was no sound at all. *Now:* when the amp exits, while the rig plays or as it
starts, the agent's supervisor links the guitar's port straight into the
Sushi inputs the amp fed, read off the amp patchbay the run loaded
(`amp.dry_ports`) and linked by the live names with `pw-link`
(`amp_live.link_dry`). It says so loudly: "THE AMP IS GONE: …" on stderr,
the crash record's `means` ("the guitar is playing DRY, linked straight into
Sushi with no amp, until the amp is restarted alone (POST /amp/restart) or
the rig is", or that the guitar is SILENT when the link could not be made),
and `agent.supervisor.amp_dry` in `/health` (when, the links, the problems).
Nothing is restarted on its own (principle 9; its page now records this
exception). `POST /amp/restart` restarts Carla alone, on the model it had
and with the parameters last sent: it takes the dry links away first, so
the dry guitar never sounds under the amped one, clears the amp's crash
once it plays, and links the guitar dry again if no amp comes back. It is
refused with nothing touched (409) when no rig is held or the model file is
gone, and answers 502 with what became of the guitar when Carla does not
start. A rig whose model file is gone at start now starts without the amp,
on the dry patchbay, with a NO AMP warning; a restart is no longer refused
for it (the check before `down` added in the restart change would have
refused it), since the rig it brings back plays dry rather than not at
all. A refused restart's "plays on" counts an amp gone with the guitar
linked dry as sounding. Tested with the supervisor's real process groups (a
stand-in Carla killed by SIGKILL while up and while starting; linked dry,
or not; restarted alone after it, the dry links taken away before Carla
starts; a restart that brings no amp back, linked dry again), the agent's
route over the supervisor, `link_dry` and `unlink_dry` with a stand-in
`pw-link`, and `prepare_launch` on a frozen rig with its model file
deleted. Observed with a private PipeWire and JACK stand-ins for the
guitar, Sushi and NAM (Input to Output, 0.8 gain), with the amp patchbay
`amp_patchbay` makes: through the amp Sushi's inputs peaked 0.40; NAM
killed, 0.00; after `link_dry` by the real `pw-dump` and `pw-link`, 0.50
on both inputs (the dry guitar); after `unlink_dry` and the amp's links
back, 0.40 (no doubling, which would read 0.90). **Not run**: real Carla,
real Sushi, qpwgraph and the agent together in that graph, and anything
on the rig. "Restart on its own" is read as one request that restarts the
amp alone, not an automatic restart, which principle 9 rules out. The dry
guitar is not level-matched to the amp's output. The page's band still
says to restart the rig, and does not yet read `amp_dry` or offer the amp
restart. An amp that starts but plays nothing (a model that will not load)
is not covered. *(2026-12-08)*

**A Sushi that does not answer is killed after half a second, not six (rig
review of 4 Dec, B5).** *Before:* every stop sent SIGINT and waited 3 s,
then SIGTERM and 3 s, then SIGKILL. The review froze Sushi with SIGSTOP, and
Restart took 9.3 s, waiting out two signals it could not act on. *Now:*
`stop_group` reads the group's states from /proc while it waits. From
half a second after a polite signal, a stopped member (T, t) gets the group
SIGCONT, once, so it can act on the signal pending for it; one still
stopped half a second after that sends the group straight to the last
step, SIGKILL. A member that acts on SIGINT has had it first. A member in
uninterruptible sleep (D) is not counted: a recorder finishing its take, or
Sushi paging from the disk, is in D for a moment and acts on its signal
after, and SIGKILL reaches it no sooner (corrected in its review: the first
version counted D, on every look until the escalation's end, so a take
finishing on SIGINT could be cut off). Through the agent, a `down` or
`restart` while a call to Sushi has timed out and not returned
(`stuck_live_calls`) uses `HUNG_STEPS`: SIGINT, half a second, then SIGKILL,
and says so in the stop's output. That covers a hung Sushi that is not
stopped but deadlocked, which /proc cannot tell from a sleeping one. Tested
with real processes: a group with one stopped member and one that writes a
file on SIGINT (the second exits cleanly, the first is killed, in under 2 s
where it took over 6), and the supervisor stopping a stand-in Sushi whose
SIGINT handler never returns (under 2 s hung, at least 3 s as before when
not), and a member stopped for good (killed within 2 s), stopped and
continued (it acts on SIGINT and exits cleanly), and read as D by a
stand-in state reader (not killed early; it exits on its own after 1.5 s).
**Not run**: real Sushi, and whether PipeWire frees a SIGKILLed Sushi's
JACK ports on the rig as it did in the review's container. A Sushi hung
in D for good waits out the full escalation, as before B5. *(2026-12-08)*

**The amp restarted alone, made safe without qpwgraph (review of B5).**
*Before:* with qpwgraph not running (it exits on its own, #14), the new
Carla's links were not looked at and taken as made: an amp restarted
after a crash was healed and answered ok, its dry links gone, and the
guitar silent. A Carla that came up unlinked was left running beside the
dry links, so anything that linked it later summed the dry guitar with the
amped one. The dry links go before Carla is stopped, so a Carla that would
not stop left the guitar silent. `POST /amp/model` said "the previous model
was brought back" of one that came back unlinked. *Now:* with no qpwgraph,
one look at the amp's links, with no wait (`amp_live.read_links`); not
linked, or a look that fails, is `not_linked`. A Carla that comes up
unlinked is stopped again before the guitar is linked dry, and the answer
has no pid; the agent tells a refusal from that by the answer's code
(`AmpRestart.refused`), not by its missing pid. A Carla that would not stop
has the dry links made again before the answer. The model route says the
previous model came back unlinked only as the reason does. Also: the
recorder's stop docstring names the hung stop; the stopped-member check
reads /proc once per member, pgrp and state from one `stat`, so a reused
pid is not misjudged. Tested with the supervisor's real process groups
(qpwgraph killed, then Carla, then the amp restarted with its links
unmade, made, and not looked at; an unlinked Carla stopped; a Carla that
would not stop) and the agent's routes over a stand-in supervisor. Each
test was shown failing with its fix taken out. **Not run**: real qpwgraph,
Carla and Sushi together, and anything on the rig. A Carla linked by hand
while qpwgraph is down is seen by the one look only if the link is made
before it. A call to Sushi that never returns keeps the next stop on
`HUNG_STEPS` until the agent restarts. *(2026-12-08)*

**The amp's dry link, made to hold (review of PR #329).** *Before:* an
amp restarted alone whose own links qpwgraph did not make was healed and
answered ok, the dry links already gone, so the guitar was silent while
everything said it played (the patchbay check leaves the amp's links out,
#274). A `pw-link` that hung while linking dry lost the links already
made, so they could not be taken away before Carla came back; a dry link
that could not be removed was said, and Carla started beside it anyway.
qpwgraph ran with `-m`, which is only `--minimized`: whether it took a link
its file does not name away was up to the user's own `qpwgraph.conf`.
`POST /amp/restart` answered 502 and left a last error when the model came
back at the second try and played; GET /amp said "its config has no _amp"
of a rig started with its model missing; Carla down said only `POST
/rig/restart`; and an amp that exited as the rig started was said to leave
"the guitar running dry", which only a rig the agent holds makes true.
After a failed restart whose start would not stop, the CLI said both "no
state file … kill -KILL" and "stop that first (POST /rig/down, or sushi-rig
down)". *Now:* after Carla is restarted alone its two links are waited for
(`amp_live.wait_amp_links`, the patchbay's settle); without them the guitar
is linked dry again, the amp's exit stays, and the answer is 502
`not_linked` (a model change made that way is logged, so Undo puts the old
model back). `link_dry` catches each `pw-link`, as `unlink_dry` does. A dry
link that cannot be removed refuses the restart (409 `dry_stuck`), with the
guitar linked dry again. qpwgraph is started with `-n` (`--nonexclusive`),
read in its option parser at the v0.9.9 and v1.0.5 tags; and the dry links
are looked at again a second after they are made, one taken away said and
not counted. The model coming back at the second try is a 200 with
`"restored": true`. GET /amp tells a missing model from no `_amp` by the
running config; Carla down names `POST /amp/restart`; the start's warning
says the guitar is silent unless it is linked dry. The stuck-start advice
follows the path: `kill` by group for the CLI, `POST /rig/down` for the
agent, which still holds the group. The principles page and the agent
reference say the dry link is for the agent's held rig only. Tested with
the supervisor's real process groups (an amp restarted unlinked, a dry
link that will not go, a dry link taken away again), `link_dry` with a
stand-in `pw-link` that hangs on the second sink, `dry_links_gone` on a
stand-in listing, the agent's routes over a stand-in supervisor, and the
wording. **Not run**: real qpwgraph with `-n` (the source was read, not
run; qpwgraph may write `Exclusive=false` back to its own config when it
saves its state), real Carla, Sushi and qpwgraph together, and anything on
the rig. Linking dry while an unlinked Carla runs doubles the guitar if
qpwgraph makes Carla's links later than its settle. *(2026-12-08)*

**The quantum: 128 by default, another per start (`--quantum`), and the
loopback machine file's FBV.** *Before:* every start asked PipeWire for 256
samples (`rig.QUANTUM`), with no way to ask for another short of editing
the code; nothing recorded the quantum a run asked for, so `doctor` checked
Sushi against the constant and the play log's events did not say it. The
loopback test's machine file described the MPD218 alone, so a rig whose
`midi:` names the FBV was refused there (the live run of 8 Dec, its Step
3). *Now:* `QUANTUM = 128` in `tool/src/sushi_rig/rig.py`, from the owner's
loopback measurements (the interface alone at 28 to 29.5 ms round trip at
256, 20.4 ms at 128, 15.7 ms at 64; an empty Sushi added nothing
measurable); going back to 256 for every start is that one line. `up
--quantum N` and `restart --quantum N` (64, 128, 256 or 512; anything else
refused before anything starts or stops), with `"quantum"` on `POST
/rig/up` and `/rig/restart`, ask for another, on Sushi, the amp and the
recorder alike. The state file records the quantum asked of PipeWire
(`quantum`) and one asked for (`quantum_requested`): a restart and a switch
by restart keep an asked one, and a start that asked for none comes back on
what `QUANTUM` says then. `status` and `GET /rig` say it; the agent's play
log says it at each start and restart; `doctor` checks Sushi's node against
the running rig's (256 for a rig left up from before it was recorded); the
recorder plans its takes at its own `PIPEWIRE_QUANTUM`. Tests and
docstrings that took 256 for the default read `rig.QUANTUM`; measurements
taken at 256 stay as measured. The loopback machine file has the FBV,
copied control for control from the laptop's own file. Step 3's order is
the tones first (`stereo_check.py tones &`), then `sushi-rig up`: without
them the guitar's port is not there and nothing starts, which is the
refusal as it should be. Tested: each layer as data (the plan, the
refusals, the state file, restart's and a switch's arguments, the agent's
and the supervisor's options, the CLI direct and through the agent, the
play log, doctor's expected quantum, the recorder's engine), the
supervisor's real process groups through up, restart and `restart
--quantum`, and the loopback file compiling and wiring a rig that names the
FBV against a captured graph with the tones' ports added, and refused
without them. Each test was shown failing with its change taken out.
Observed: real Sushi 1.3.0 under a private PipeWire, started from
`plan_children`'s own command and environment, ran at 64, 128, 256 and 512
as asked (pw-top's QUANT, and Sushi's `node.force-quantum` with
`node.lock-quantum`), with no errors over the two samples. **Not run**:
anything on the rig: whether 128 plays without xruns through the iD14 with
NAM and a full chain on the laptop, and NAM in real Carla at 128. The
loopback file's header still shows `--no-tuner`, which `up` takes and
ignores. *(2026-12-08)*

**The amp restart and the hung stop, the last of #330's re-review.**
*Before:* an unlinked Carla that would not stop was still linked dry
beside, so anything that linked it later doubled the guitar; with qpwgraph
down, an amp patchbay file that could not be read was taken as linked, and
the restarted Carla healed with the dry links gone, the guitar silent; the
recorder's docstring did not say what a hung stop does to a stopped member.
*Now:* a Carla that would not stop is not linked dry beside: the answer says
the guitar is SILENT and that `POST /rig/restart` is needed. With qpwgraph
down, no patchbay file to read is `not_linked` like any other unlinked
answer. The docstring says that under `HUNG_STEPS` SIGKILL comes at half a
second, and that a SIGCONT, if one goes out, goes with it: the review
expected none, and 2 runs in 7 here sent one at the step's last tick, too
late to act on. Tested with the supervisor's real process groups (a Carla
that would not stop, qpwgraph killed and no patchbay file) and `stop_group`
on a member read as stopped; each test was shown failing without its change.
**Not run**: anything on the rig. *(2026-12-08)*

**The pedals' MIDI port opened again after a read error (rig review of 4
Dec, B7).** *Before:* any read error on a pedal's port, the sequencer's
input overflowing among them (ALSA's -ENOSPC, which alsa-midi raises),
ended its listener for good: "Bypass and rig switching from the pedals on
it are off until the rig is next brought up or restarted", so getting the
pedals back cost the sound. *Now:* the listener closes the port and opens
it again after 1 s, then 2 s, then every 5 s (`REOPEN_SECONDS`), a reopen
that fails counting as one more failure; never faster, so a port that fails
for good is a try every 5 s, not a hot thread. A port that then reads for
30 s starts again at 1 s. Meanwhile /health says the feed `failed`, with
the wait (`reopen_in`) and the count (`read_failures`); stderr says the
first failure once and the first time it reads again once, however many
tries it takes. A port that will not open at the start is still said once
and not retried, as before. Tested with stand-in ports: a read error
reopened and read again, the waits growing and capped (at a twentieth of
the real ones), the count reset after a good read, a stop during the wait,
and through the agent the pedals acting again on the reopened port and a
port failing four times said once. Each test was shown failing with its
change taken out. **Not run**: a real sequencer (no /dev/snd/seq here) and
the FBV, so whether a reopened client reads again after a real -ENOSPC is
from the review's reading of ALSA, not seen. A link to Sushi taken down by
hand is made again by a reopen, as it is by a restart. *(2026-12-08)*

**The quantum's one-line rollback made one line, and what was left of it
(review of the quantum piece).** *Before:* four tests in `test_quantum.py`
pinned a literal 128, so `QUANTUM = 256` turned CI red; nothing showed that
`prepare_launch` hands its quantum to `plan_children` (taken out, every test
still passed, and the state file would say 64 while the rig ran at the
default); doctor expected the default of an orphaned rig, whose quantum
`describe_rig` does not say, and blamed an override; an unlinked Carla that
would not stop was answered with `pid` None, as if none ran; `quantum_requested`
outliving a later change of `QUANTUM` was not said; and a few figures still
spoke of 256. *Now:* those tests are written in terms of `QUANTUM`, and the
pin checks only that it is one of `QUANTA`; with `QUANTUM = 256` the whole
non-UI suite passed (the one failure, `test_rigfile`'s midi-map load, needs a
`./sushi` this checkout lacks, and fails at 128 alike). A test calls the real
`prepare_launch` with `quantum=64` on a frozen rig and finds 64 asked of Sushi,
the amp and the recorder. Doctor reads an orphaned rig's quantum from the
state file (256 when it has none). The surviving Carla's pid is returned.
commands.md says a quantum asked for stays asked for, and that `down` then
`up` clears it. The ramp's margin, the design note's buffer, the take offset
(measured at 256) and the play log's `event` row are worded for 128; the hung
stop's bound is 1.5 s. Each new test was shown failing with its change taken
out. **Not run**: anything on the rig. *(2026-12-08)*

**The MIDI reopen said each fault, and kept its link (review of B7).**
*Before:* what the reopen had said was kept for the whole listening, so after
one fault and its recovery a second fault was silent, and the last line on
stderr said "read again" over dead pedals; a reopen that found the pedal
unplugged kept `reopen_in` while it waited, and never said "read again" once
it was plugged in; nothing showed the reopen asked for the link to Sushi
again. *Now:* a fault is said at the listener's first failure, which starts
again only after 30 s of reading, and its recovery once, from whether the
failure was said rather than from the port's state; waiting for an unplugged
pedal clears `reopen_in`. A link to Sushi taken down by hand comes back with
the reopened port, as it does with a restart: said in `AlsaPort`'s docstring,
its problem text and the docs. Tested: fault, recovery, fault, recovery as
four lines and a flap as none; an unplugged reopen waiting untimed and said
when it reads; the reopen asking for the same link, through the listener and
the agent; and a reopened `AlsaPort` subscribing to the FBV again through the
stand-in for alsa-midi. The first two were shown failing on the code
before; the link tests with the link dropped from the reopen, and the
`AlsaPort` one with the reopen taken out.
**Not run**: a real sequencer and the FBV. *(2026-12-08)*

**Sushi lists a pedal's ranges as whole numbers (found while researching
#325-#327).** *Every live CC mapping with a fractional range was refused.*
Sushi 1.3.0 plays a `cc_mappings` range as floats
(`midi_dispatcher.cpp:122`) but lists it through `static_cast<int>`
(`src/engine/controller/midi_controller.cpp:59-60`, into
`control::MidiCCConnection`'s int fields; 1.4.0 still does). Seen on the
real binary from the CI image, with elkpy 1.3.0 and 1.4.0: a config's
0.25-0.75 mapping, and one connected live at 0.3-0.6, both list as 0 and 0
over `GetAllCCInputConnections` and `GetCCInputConnectionsForProcessor`; 0
and 1 list as themselves. `live._holds_cc` and the agent's
`cc_disagreement` compared what Sushi listed with the mapping's own floats,
so a volume pedal's mapping, always fractional, was "not there" after
every live assignment: undone, and answered as a restart (on the real
binary's list, `cc_disagreement` said "not there" before the fix and
nothing after). And a disconnect whose notice was lost was confirmed by the
mapping's absence from a list that never showed it. A range end Sushi lists
now matches within the old tolerance or as its whole part
(`live.cc_range_reads_as`); in `cc_disagreement` each listed entry counts
for one add at most, so a range moved from 0.5-0.8 to 0.6-0.9, which lists
0-0 before and after, is still caught when the old one stays. After an
undo (review of #337) every listed entry no add claims is reported, so a
copy left beside the running config's is caught, and an undo Sushi refuses
leaves the mappings marked not known, so the next switch restarts. What the
read-back cannot do is tell two ranges with the same whole parts apart:
said where it is defined. SaveSession's `midi_state` carries the floats, but
its answer did not parse on the same binary ("Exception deserializing
response!", 30 of 30 calls over 10 starts; one other run's parsed), so it is
no way round, and the agent's add, remove and move, which read
`SaveSession`, are worth a look of their own. **Not run**: a live assignment
on the rig, and a real pedal through a live mapping. *(2026-12-08)*

**Three plugins from packages the rig has: GxTape, SWH Reverse Delay, Calf
Multi Chorus (#325, #326, #327).** Each is in `plugin-manifest.txt` and
`plugin-ports.txt` (1 1, 1 1, 2 2) and has a profile, written from its probe
in CI's image (frozen in `tool/tests/fixtures/`), every judgement draft. GxTape:
Drive and Level shown; Drive is the level too, silent at 0, and its
description gives a pedal 35 to 75 %; Hiss is under More and says it is on
at 0.4 (a profile holds no values, so a GxTape added from the library
hisses until it is turned down). Reverse Delay: Time, Feedback, Wet, Dry;
Time starts at 0, which does nothing, and says so. Calf Multi Chorus: Depth
(the pedal's), Rate, Voices, Wet, Dry; its x64 gains and its own switch
hidden. *Found:* the reverse delay's Wet Level is inside its feedback loop.
At Feedback 100 % and Wet 0 dB its repeats hold at one level, about -17
dBFS, for as long as nothing is played (24 s here, 0.6 s and 0.25 s slices
alike); at Wet -1 dB they fall, and at -3 dB, the research's setting, they
die as it said. So the profile says a pedal on Feedback stops at 90 %,
where they die at Wet 0 dB. `config/rigs/reverse-reverb.yaml`, a draft rig
in the pattern of `pedals`, shows the reverse reverb: the guitar on one
channel, and beside it GxZita_rev1 fully wet into the reverse delay wet
only; its two references are calibrated in CI's image, and `nulltest --all`
there says every rig sounds the same. `tests/test_tape_reverse_chorus.py`:
15 fast, 6 slow (GxTape silent at Drive 0 and over 6 dB louder at 75 % than
35 %, hissing at its default; the reverse delay swelling, dying at 90 % and
holding at 100 %, and after a wet hall; the chorus stereo). *Found on the
way:* with `LV2_PATH` set to `plugins/` alone, probe reports no Calf units
(lilv has no units vocabulary there), so validating a Calf profile that way
fails on its restated units; validated against the system path, as its
fixture was, it is clean; the Envelope Filter's does the same. **Not run**:
anything heard; PipeWire at the rig's quantum; a real FBV through a mapping;
the rig's own packages, which are likely Ubuntu 26.04's (guitarix 0.47.0,
calf 0.90.9) and not CI's. *(2026-12-08)*

**The three alternatives: bluesbreaker, Airwindows GlitchShifter, fomp's
Triple chorus (#325, #326, #327).** Each is in `plugin-manifest.txt` and
`plugin-ports.txt` (1 1, 2 2, 1 3) and has a profile written from its probe
in CI's image (frozen in `tool/tests/fixtures/`), every judgement draft and
each version pin checked. Two are built here, in the pattern of
`build-string-machine-chorus.sh`: `scripts/build-bluesbreaker.sh DIR`
compiles bluesbreaker's DSP alone at commit 3ec021c (no X11 interface, no
submodule), with the repository's MOD Turtle; `scripts/build-glitchshifter.sh
DIR` configures airwindows-lv2's tag v34.0 (commit 1dfdf28) with meson and
builds GlitchShifter's library alone, in a bundle of its own. Each pins and
checks its source, keeps the bundle DIR had if it fails, installs nothing
outside DIR, and takes `--revert DIR`, which removes only a bundle carrying
its `BUILT-FROM`. `plugins.BUILT` names both, so `up`, `add` and `check` say
which script to run. The Triple chorus comes from the `fomp` package. CI's
image installs `fomp` and builds both in stages of their own; the image
itself was not built here (each stage's packages and script were run in a
fresh ubuntu:24.04 container, and the final stage's assemble, check and
`BUILT-FROM` lines in a container of CI's image). Panels: the Bluesbreaker's
Gain, Tone and Level, the pedal on Level, its own `lv2:enabled` switch
hidden at 1; GlitchShifter's Interval, Feedback (the pedal), Tighten (its
own name: up is less glitchy) and Mix; the Triple chorus's Depth (the
pedal), Rate and Delay, saying it is wet only. *Found:* the Bluesbreaker's
Level is not silent at 0 (-54.6 dBFS, the guitar alone -24.6) and does most
of its rising in its first quarter, so its description says so; its Gain
moves the level under 1 dB. The compiler takes a `1 3` line as stereo: no
copy after the Triple chorus. Docs: plugins.md has the rig's steps, which
ask apt first and stop if anything installed would be upgraded or removed,
and their revert. **Until those steps run on the rig, `plugins check`
fails and `plugins add` refuses**, naming these three.
`tests/test_bluesbreaker_glitchshifter_triple_chorus.py`: 21 fast (each
fails without the change), 7 slow, run in a container of CI's image with
the builds in plugins/. **Not run**: anything heard; PipeWire at the rig's
quantum; a real FBV; the steps on the rig; fomp 1.2.4 (26.04's: CI has
1.2.2); CI's image build itself. *Review of #338:* a card's All list and a
unit's dials leave out GxTape's On and the chorus's Active, as they did a
plugin's bypass, so neither can be set to 0 while the rack shows it on (on
or active only as the whole name or symbol: an LFO's Active stays); the
rig steps' apt guard takes `--no-upgrade`, so an installed git or g++ with
an update out no longer stops it, and the steps say what to do when it
does, and how to waive the three for a `plugins add` before the builds;
`--revert` keeps a staging folder that holds `old.lv2`; the reverse reverb
says why its hall is the stereo Zita (guitarix-lv2 ships no mono one).
*(2026-12-08)*

**Two flaky tests: gRPC's pollers counted as a leak (#170), and a git
timeout that took the write's budget with it (#239).** (1)
`test_a_real_elkpy_connection_closed_here_leaves_no_descriptors_behind`
failed 10 times in 100 run alone on a quiet machine, and 5 in 50 beside
four busy loops, always "4 descriptors left". The four are two pairs of
gRPC's poller descriptors (an epoll and an eventfd each), which gRPC closes
on threads of its own about 20 ms after a batch's channels close: not other
tests' descriptors, and not a leak, since the count never grows past them.
The test now counts the fewest open over 0.25 s after each warm batch, and
waits up to 5 s for the last count to come down to the one before plus
two; the limit is unchanged. Then: 100 in 100 alone, 50 in 50 beside the
busy loops. With elkpy's own close in place of `close_controller` it still
fails, 45 left. (2)
`test_a_git_that_does_not_answer_leaves_the_sources_git_not_known` gave
its hung git a 2 s `SAVE_TIMEOUT`, which the load's real write was held to
as well; with the write made 2.5 s slow it was a 504, "writing
config/rigs/guitar_vocal.yaml did not finish within 2s". The agent's reads
of git alone (the sources before a copy, a rig file after its write, a
binned file's commits, a file's saves and commits) now have their own
`GIT_TIMEOUT`, the same 20 s, so a test times git out and leaves the write
its budget. The load test, and `/rigs/new`'s and the saves listing's like
it, set `GIT_TIMEOUT` (0.5 s, 0.3 s), and the two that write make the
write a second slow, past git's budget: with the git reads back on
`SAVE_TIMEOUT` all three fail. The two writers passed 25 in 25 beside six
busy loops, and the 2.5 s write passes. **Changed in `tool/src`**:
`agent.py`'s four git reads and their notes, for the test; no deadline
moved. *(2026-12-09)*

**`asyncio.iscoroutinefunction` out of the tests.** `test_agent_playlog.py`'s
stand-in play log asked `asyncio.iscoroutinefunction` which of `PlayLog`'s
members are coroutines, and on Python 3.14 each ask warned that it is
deprecated and goes in 3.16: 34 warnings in that file's run. It asks
`inspect.iscoroutinefunction` now, which gives the same answer for every
member of `PlayLog` (8 coroutines, checked one by one on 3.14). The file:
9 passed and 34 warnings before, 9 passed and none after (3.14, with
`-W always`); 9 passed on 3.13. *(2026-12-09)*

**CI runs the rig's Python and elkpy (review A1).** `ci.yml`'s fast suite
ran on Python 3.11 and 3.13 without the `live` extra, so the 27 tests
guarded by `pytest.importorskip("elkpy")` skipped there, and the container
ran Python 3.12 with whatever elkpy pip chose (1.4.0); the rig runs Python
3.14 with elkpy 1.3.0. A third leg now runs the fast suite on 3.14 with
`live`, which is pinned to `elkpy==1.3.0`, and fails if any test skips for
want of elkpy; 3.11 and 3.13 stay as they were. elkpy 1.3.0 installs on
3.14 from wheels (grpcio-tools has `cp314` wheels). The fast suite on 3.14
with `live`, run here in chunks: 7759 passed, and the only skips left are
for lilv, Sushi and plugins/; CI's 3.13 on master: 7732 passed, 80 skipped,
27 of them for elkpy. The files that use elkpy, on 3.13 without `live` then
on 3.14 with it: 681 passed and 27 skipped, then 708 passed. The pin moves the container to 1.3.0, and
1.3.0 compiles Sushi's proto each time a controller is constructed (not
when it is imported), into the working directory or beside the running
script, and imports it from `sys.path`. Under the `pytest` script neither
is there, and in the container 6 tests failed and
5 errored with "No module named 'sushi_rpc_pb2'"; as `python -m pytest`
the same files passed (719), so the container runs the suite that way, as
`ci.yml` and the rig already do. In the container built from this change,
on 1.3.0: every slow test (294), the non-UI fast tests, `verify --all` and
`nulltest --all` passed. `tests/test_ci_rig_python.py` reads the rig's
Python and elkpy from `dependencies.md` and holds the matrix, the pin, the
skip check and the container's invocation to them. **Not run here**: the
browser tests in the container on 1.3.0 (they do not import elkpy but one
pure test), and the jobs on GitHub's runners. The 3.14 leg takes 3.14's
newest release, not the rig's 3.14.4, and grpcio and protobuf are
whatever pip resolves; the rig's are not recorded. The spread table's 14
tests construct no elkpy controller (none of the compiled modules was
written anywhere) and passed under the `pytest` script in the image; its
command in `testing.md` says `python -m pytest` all the same, as does every
other way of running the suite written down. `ElkpyMissing`'s hint was
`pip install elkpy`, which gives Python 3.12 1.4.0 against the pin; it now
says `pip install -e "tool[live]"`. *(2026-12-08)*

**The workflows' actions on Node 24 (#322).** `actions/checkout@v4`,
`actions/setup-python@v5` and `actions/upload-artifact@v4` target Node 20;
the runner already forced them onto Node 24 and warned so in every job
(master's run of 2026-12-07: "Node.js 20 is deprecated … forced to run on
Node.js 24: actions/checkout@v4, actions/setup-python@v5" in fast-tests,
and checkout in the container job, where neither upload ran). All three
are now `@v7`, whose `action.yml` runs on `node24`. Read from each action's
tags with git: the inputs the workflows pass (`python-version`; `name`,
`path`, `if-no-files-found`) are the same in v7, which adds optional ones
only; upload-artifact's new `archive` defaults to `true`, so each upload
is still a zip under the same name. Nothing in the repository downloads
the artifacts (no `download-artifact`): they are read from the run's page
or the API, and printed in the log as well. checkout v7 refuses a fork's
PR under `pull_request_target` and `workflow_run`, which neither workflow
uses. `tests/test_ci_actions.py` holds every `actions/` action to its first
Node 24 major and `dependencies.md` to the versions and files the workflows
use; its row said setup-python was used by the container job too, which
it is not. **Not run**: either upload step on v7. They run only when a
committed rig is STALE or `nulltest --all` fails. *(2026-12-08)*

**The browser tests run once, in shards (review A15, A14).** Each
of `ci.yml`'s fast legs and the container job ran every browser test, the
ones that drive the page in Chromium, and those were nearly all of each
job's time: on master's run of 2026-12-07 (dc660cd), read from the log's
timestamps, 64 of the 3.13 leg's 73 minutes, 58 of the 3.11 leg's 66 and 58
of the container's 66. The browser tests now run once, in `ci.yml`'s
`browser-tests`, on the rig's Python with everything the 3.14 leg installs,
split over six runners by `--shard K/N` (conftest: every N-th test of the
sorted selection from the K-th, so the shards are disjoint and together are
all of it), and fail on any skip as the container does. The fast legs run
`-m "not slow and not browser"`, and the container `-m "not browser or
slow"`. The marker `browser` is given by conftest to every test that uses
the `browser` fixture, never by hand. The job collects only
`tests/test_ui*.py`, so `test_probe.py`'s skip for want of lilv is not
counted against it; every module that can have the fixture is held to that
name. Collection took 81 s of every run (here; 1.5 to 2.5 minutes on
GitHub's runners), almost all of it `test_ui_mix.py` reading every profile
600 times for one module-level table; it reads the hall's once now, and the
whole suite collects in 3 s. A test of `blank` alone, which only imports
rig.js, no longer starts a stand-in agent of its own: it opens a page from
a server of the page's own files, shared by the session, which answers
nothing else, so a test that does need the agent fails rather than
passing; 23 tests that read the agent's `/profiles` or `/help` ask for
`served` now, by name. The 402 tests of `blank` alone took 218 to 236 s
before and 68 to 70 s after, here, run twice each, interleaved. pip's downloads are cached between runs
(`cache: pip`), and Chromium under the playwright version
(`actions/cache@v6`). Collected ids, before and after, per job: every id
that ran before runs after, the six shards share none, no browser test runs
in two jobs, and the only new ids are the 22 added here
(`tests/test_ci_split.py`, one in `test_ci_rig_python.py`); in the
container image as well, where `test_probe.py` collects too.
`tests/test_ci_split.py` holds the three selections to running every kind
of test (quick, slow, browser, slow browser) in a job that can run it, and
the shards, the skip check and the cache to the workflow. **Changed by
this**: the browser tests ran on Python 3.11, 3.12, 3.13 and 3.14; they run
on 3.14 only now. The Python they exercise is the agent's, which the fast
legs still test on every Python without the page. **Not run here**: the
workflows on GitHub's runners, so every time after the change is an
estimate. From the review of the PR: a browser shard stops at 30 minutes,
not GitHub's 360; Chromium's cache key names the runner's architecture as
well as its OS; and each suite whose log a skip check greps for
`^SKIPPED` (the fast legs, the shards, the container) runs with
`PY_COLORS=0`, since a coloured skip line starts with an escape and
`FORCE_COLOR` would colour it (asked of pytest in `test_ci_split.py`).
*(2026-12-08)*

A test that came from master after this was written (#338's
`test_a_cards_all_leaves_out_gxtapes_on_and_the_choruss_active`, both
cases) read `/profiles` from `blank` alone, which on master was still a
stand-in agent; here it is the page's own files, which answer `/profiles`
with a 404 page, so the test failed in shards 3 and 4 with `"<!DOCTYPE "...
is not valid JSON`, as the server was meant to make it. It asks for
`served` now, like the other 23. Every test of `blank` without `served`
was run after the merge (381): those two were the only failures. *(2026-12-10)*

Two of `test_ci_split.py`'s tests named what they held to: the shard
test took one file's browser tests (`test_ui_help.py`, at least three),
and the marks test one `test_ui.py` test asking for `browser` itself. A branch that
removed the old page's tests left `test_ui_help.py` two and that test gone,
and both failed on the merge of master. They now take what the job takes,
`tests/test_ui*.py` as found: the shards are of the whole browser selection,
and every test in those files that asks for `browser` itself or for
`blank` is held to being marked, at least one of each. *(2026-12-11)*

**"Sushi gone while up" said once an outage, whatever elkpy's words (found
by the 3.14 leg, #331).** *Before:* the agent printed the line again
whenever elkpy's message differed from the last one it printed, and gRPC's
"failed to connect" names whichever address it tried last,
`ipv6:%5B::1%5D:<port>` on one poll and `ipv4:127.0.0.1:<port>` on the next,
so a dead Sushi was announced at each change (three times in three polls on
CI). *Now:* it is printed once per outage, in the words the outage began
with, and printed again only after Sushi has answered or the rig has gone
down, as before; /health's record still follows the latest words. A new
test varies the words between polls and saw the line 4 times in 4 polls
without the change. With it, `test_agent.py` passed on 3.14 with elkpy
(293) and on 3.13 without (282, and 11 skipped for elkpy), and the
real-elkpy test that failed on CI passed 25 times in 25. **Not run**: the
rig. *(2026-12-09)*

**A model change's busy refusal asked for while the restart still runs, not
by the clock.** `test_agent_amp.py`'s
`test_a_model_change_is_busy_while_a_lifecycle_command_runs_and_busy_itself`
failed once on this PR's 3.11 leg with `KeyError: 'code'`: its stand-in
restart took 0.2 s and the test asked `/health`, `/rig/down` and a knob
after 0.05 s, so on a loaded runner the restart was over before `/rig/down`
came, which then succeeded and carried no `code`. Nothing in the agent
changed; this PR's own change is to the unreachable line only. The
restart now waits until the test has asked, and the test asks once the
restart has begun. With each GET held 0.3 s (as a loaded runner might),
the old test failed 2 of 2 with the CI's error, and the new one passes with
0.3 s and 1 s; 20 of 20 under six busy loops on 3.11 (the old test also
passed 20 of 20 there: the race needs a slower runner than this one).
*(2026-12-10)*

**Flaky tests on master: a second counted from the page's load.**
`test_the_meters_are_read_only_while_a_take_runs_on_the_stage_and_cost_nothing_after`
counted the record bar's reads of `/record/levels` over "one second" from
every request the page had made since it loaded, so the reads made while
the meters appeared, and any while the test's thread was behind the page,
were counted too (CI, #341's browser shard 3: 14 where 5 to 12 is the
claim). It now counts by the page's own clock: the reads whose start falls
within a second from the moment the meters show (resource timing, cleared
then). The claim is unchanged, 5 to 12. With the test's thread held 0.5 s
behind the page, the old count was 15 in 2 runs of 2; the new one passed
(9 or 10 reads, also at 1 s behind), and 20 runs of 20 under 4 busy loops.
*(2026-12-09)*

*A writer slow to start, read as a second dropout.*
`test_a_stalled_writer_loses_frames_from_every_stem_alike_and_says_so`
stalls the recorder's writer and pushes a second of audio at once,
expecting one dropout at the end: the files hold the take's first frames,
row for row. Under load the writer thread sometimes took its first block
only after the ring had overflowed; that freed room, so the producer
kept what fitted after a gap, and the files held a second stretch from
later in the take (4 runs of 30 failed under 4 busy loops, "row for
row"; every time with the writer's first pull held until the ring had
overflowed). The recorder did what it should, a gap recorded where it
was; the test now pushes the first block, waits until the writer has
taken it and stalled, then pushes the rest, and keeps its claim as it
was. 40 runs of 40 under 4 busy loops; with the writer's first pull 0.3 s
late, 2 of 2. *(2026-12-09)*

**A dropout in the middle of a take, held to its own expectation.** What
the stalled-writer test used to fall into by chance, a writer that comes
back after the ring has overflowed and a take that goes on, was right and
then untested. `test_a_dropout_mid_take_leaves_every_stem_the_audio_without_its_gap_row_for_row`
drives it on purpose: the writer is held on a block mid-take, a ringful is
kept and 30 blocks after it are lost, the writer is let go, and the rest
of two seconds is pushed only as fast as the writer makes room. Both stems
are the audio with the one reported gap taken out, row for row, and
`dropouts()` says where and how much. With the ring's gap moved one block
later, it fails; 40 runs of 40 under 4 busy loops. The stalled-writer test
lets its writer go and stops the recorder in a `finally`, so a failed
assertion no longer leaves the writer thread held. *(2026-12-10)*

**/health frozen before the change the test makes, not after it.**
`test_ui_desk_library.py`'s
`test_nothing_moves_through_play_an_armed_key_and_a_song_playing` failed
2 runs in 10 on master: Go, pressed after the setlist was played from
elsewhere, said "Playing" where "Changed elsewhere" was asked for.
`frozen_health` routed /health and waited, in `expect_response`, for a
response: when one of the page's polls was already in flight, its own
answer was that response, and nothing was frozen yet. The test played
the setlist, the page read /health again at once, through the route for
the first time, and the route froze what the agent said then: playing.
The page drew it and sent Go on the same base the agent had, so Go was
taken. `frozen_health` now waits, pumped, for a read of the page's own
(its `x-sushi-rig-page` header) to come through the route; the page
reads /health one at a time, so none of its reads is in flight unrouted
after that. With the page's polls answered 0.6 s late and the route's
own read at once, the old helper failed 7 runs in 10 with CI's words,
each time on a response the route had not seen; the new one passed 6 of
6, 22 of 22 under 4 busy loops without the delay, and the file 36 of 36.
The same shape in `held_reads`, for GET /setlists/<name>, is below.
*(2026-12-11)*

**A setlist read in flight when `held_reads` routes it, waited out.**
`held_reads` holds GET /setlists/<name>, but a read the page began
before the route reaches the agent unheld, and the page takes its
answer: only its own press, an Undo or a reopen drops a read. In the
`changed` step above, played elsewhere a moment after the route, that
answer named the song playing, Go's `playing` fell back on it, and Go
was taken ("Playing"); `test_go_on_a_list_reordered_by_hand…` has the
same shape. Never seen to fail unforced: the window is a few
milliseconds. `lib_page` now keeps the page's requests in flight as
Playwright saw them begin and end, and `held_reads` waits, after a round
trip, until no read of the setlist begun before its route is still in
flight. With the agent holding a setlist read that came while nothing
played until a setlist was played (2 or 3 s at most), the old helper
failed 7 runs of 7 with "Playing"; the new one passed 4 of 4, both cases
of the reordered test with it, 22 of 22 under 4 busy loops without it,
the file 36 of 36 and `test_ui_desk_gaps.py` 32 of 32. *(2026-12-11)*

**The laptop kept awake while a rig is up (rig review of 4 Dec, B6).**
*Before:* nothing held logind off while a rig played, so the laptop sleeping,
idling into suspend or suspending when its lid closed stopped the sound;
doctor's `lid` check said what the lid would do, but only `/doctor` and the
command showed it. *Now:* `up` and the agent plan a first child, the sleep
lock (`sleep-lock` in the state file): `systemd-inhibit --no-ask-password
--what=sleep:idle:handle-lid-switch --who=sushi-rig --why="a rig is up"
--mode=block sleep infinity`, in the rig's group, so `down` releases it with
the rest. It is optional: one that will not start, or that logind refuses
(`--no-ask-password`: refused at once, never a prompt nobody sees), leaves a
rig that plays. Its exit is never a crash, which the page would show as the
rig broken: it is `/health`'s `agent.supervisor.sleep_lock_lost`, whose
`means` is that nothing now stops the machine sleeping, said once on the
agent's stderr, and, when it went during the start, `up`'s warning. On the
page, from rig.js as it is, that is the Start notice's "· 1 warning" and its
text, and nothing else: no lamp, no Broken band, the Rig plate up. Doctor's
`lid` check tells the rig's own lock from a desktop's (a desktop's still
named, unverified: no desktop tried), and `/health`'s `agent.lid` is that
check, never waited for: the last look, or `unchecked` "looking" before the
first, looked at again on a thread of its own, one look at a time, on the
first `/health` 30 s after the last and on the first after the lock starts
or goes; a look that fails is `unchecked`, not a 500. With no logind to say
what the lid does, who holds it is not asked either (up to four `busctl`
calls become two). Tested with stand-ins: the plan (first, optional, the
exact command, none without asking), `prepare_launch` planning it for a real
frozen rig, the lock in the agent's group and released by `down`, a refused
lock and a missing `systemd-inhibit` each leaving a rig that plays, a lock
refused or killed kept out of `crashed` and forgotten by the next start, a
failed start not listing it beside its cause, the lamps, the Rig plate,
Broken and the message line given the `/health` a refused lock makes (shown
failing with the lock in `crashed`: Agent lamp red, "Sleep-lock exited"),
the Start notice, the lid check with the rig's lock alone and beside a
desktop's, and `/health` not held by a slow look (shown failing with the
look waited for), one look at a time, a failed look, and looking again when
the lock changes. The re-review: `down` forgets a lost lock, its loss is
pushed to the pages, `sushi-rig status` prints it (`NO LOCK`, with its
meaning and log) and the play log has it as a `child_exit`, each shown
failing without it. With it, from #336's review: a MIDI port failing again
soon after its reading again was said is said again (it was counted and not
said, leaving "read again" the last line over dead pedals), and reading
again is a read that did not fail (the listener's new `on_reading`), not
the port opening, so a port that opens and fails its first read every time
is one line, not two every 5 s; each shown failing on the code before. The
amp restart's comments say the pid it returns may be an unlinked Carla's
that would not stop. **Not run**: a real
logind. Whether polkit grants the lock to the agent as a user service, which is in no login session (this
machine's polkit defaults give `inhibit-block-sleep` and
`inhibit-handle-lid-switch` to active and inactive sessions only), whether
`systemd-inhibit` lets go on `down`'s SIGINT, and what closing the lid then
does, all need the real rig. *(2026-12-08)*

**The amp's patchbay links checked, and three silent failures said (#274;
rig review of 4 Dec, B2c, B2d, B2f).** *Before:* `up`'s link check looked
for a rig node's own name among the children running, so every link to or
from the amp's `NAM` was dropped as a child not running, even with the amp
up. A Sushi stopped or hung kept its port open, so `GET /live` waited 20 s
while the page showed a rig up and the guitar was silent. A PipeWire
restarted left every child alive with no ports in the graph, and a
PipeWire stopped was silence, both with /health green. A disk that filled
mid-take was said only in the take's folder once it was stopped, and a
RECORD with seconds of room started. *Now:* a rig node is taken to the
child that owns it (`patchbay.child_of_node`, shared with `doctor`), so the
amp's links are waited for and said while it runs and left out while it
does not; after an amp restart its own links are left to the wiring look.
Before `GET /live` connects, the agent asks Sushi its version on a channel
of its own with a 2 s gRPC deadline (`live.answers`): no answer is 504
"Sushi is not answering", remembered for /health; the reads and changes
keep their 20 s. While a held rig plays, the supervisor runs `pw-dump`
every 5 s (2 s allowed): two looks in a row with no `sushi` node, or no
answer, are a supervisor problem of kind `graph`, said and pushed to the
pages, and a good look clears it; no `pw-dump`, or a look that fails, says
nothing. A recording status carries the writer's `error` and the
`lost_frames` so far, as the stop will say them, and the recorder's log
says the failure once; a RECORD with under 60 s of room for the take's
stems is refused, 409 `space`. Each fix was shown failing with it taken
out, and every mutant of the new code tried was caught. The probe makes
its one call with gRPC alone, by its name in elkpy's proto, not through
elkpy's stubs: it first took them from where elkpy 1.3.0 compiles them
(`sushicontroller.sushi_proto`), which 1.4.0 does not have, so in a
container with 1.4.0 every `GET /live` was a 502 (5 tests failed; the
stand-ins in the agent's tests hid it). **Not run**: any
of it on the rig. The probe was shown against a listener that never
answers, a closed port and a gRPC server under Sushi's names that answers
or holds the call, with elkpy 1.3.0 and 1.4.0, and in the container
against the real Sushi (the tuner's tests), not a SIGSTOPped Sushi; the graph look was read
from a recorded `pw-dump` and stand-ins, not a PipeWire restarted under a
rig; no disk has been filled under a real take. The page shows the graph
problem as the supervisor's fault on the Agent lamp and does not yet word
the record bar's `error` or `space`. *(2026-12-08)*

**Doctor checks the patchbay the rig loaded (rig review of 4 Dec, A2).**
*Before:* `doctor`, the page's doctor and `patchbay check` compared the live
graph with the committed `Patchbay/rig.qpwgraph`, the v1 layout's patchbay,
which no rig of channels loads: each run writes its own. When a channel was
silent, the one check meant for healthy-looking silence looked at the wrong
file, and could report a fault that was not there or miss one that was. Its
advice for a stale node was `patchbay generate`, which takes a v1 rig of
tracks. *Now:* with no file named, they check the patchbay the running rig's
qpwgraph was started with: its patchbay-file argument (positional; `-a` is
`--activated`, a flag), read off the process the state file names, checked to
be this user's, not exited, qpwgraph, and in the rig's process group
(`doctor.run_patchbay`; its `/proc` read as bytes, since a name cut to 15
bytes can split a character); the supervisor's `rig._patchbay_in` reads the
planned command the same way. Not the file beside the run's config, which a
live switch does not write. With no rig up, or its qpwgraph not running, there
is nothing loaded to compare, and doctor says so (`patchbay check` says so and
exits 0, as a rig that is down does; it exits 2 when the rig's qpwgraph could
not be asked). A node missing from the run's patchbay has gone since the
start, since the rig writes it from the live graph: the advice is to put the
device back and restart the rig (Save first if you've changed it). A file
named with `--patchbay` or `patchbay check FILE` is checked as before, with
advice for one made by hand unless it is the running rig's own. Each part was
shown failing with it taken out. **Not run**: on the rig, or with a real
qpwgraph's `/proc` entry; tested with a stand-in `/proc` and graph. qpwgraph's
usage line was read from 0.6.1 here, not the rig's version, and Qt's X11
options from the names in its libraries; that every start puts qpwgraph in the
rig's process group is from the code, not watched on the rig. Not changed: the
committed file itself (its retirement is A16), the machine file's comment
naming `config/src/` (machine files are not this change's), and the advice
when qpwgraph will not stay up, which still names the committed file (to
follow once the start's change, C2, is merged). *(2026-12-09)*

**A page's parameter write returns once Sushi holds it (#270).**
*Before:* `live.set_live_parameter`, which every parameter the agent sets
goes through (the page's writes, an undo, a live switch's steps, the
master's dip), took Sushi's answer for the value applied. #269's CI run
found Sushi 1.3.0 answers a set before it holds it, and the pedal's
`set_live_parameters` was made to read its sets back; this one was not.
Against a real Sushi 1.3.0 here, a read on another connection the moment
the call returned found the value from before for 26 to 32 of 40 sets
(five runs), so a `GET /live`, a live switch's check (a switch read back as
not the next rig is a restart) or a Save straight after a write could see
the old value. *Now:* it reads the value Sushi held before the set, sends
it, and reads it back every 2 ms until Sushi holds it, the read-back the
pedal's sets use (`live._until_held`, shared): the value asked, or one that
is no longer the value from before, which is how a stepped or clamped
parameter held next to the value asked reads. Not held within 0.25 s
(`live.HELD_TIMEOUT`), it is sent once more; still not held, it is
`LiveError` naming it, the agent's 502, with nothing logged. On the same
Sushi every read was the value set, a call taking 4 to 7 ms (median) and
15 ms at most (`tests/test_live_set_sushi.py`, slow, which the container
runs). Stand-in tests for a set held some reads later, one dropped and
sent again, one never held, one held at a step, the order of the reads, and
a reading that fails; each shown failing with its part taken out, and the
real-Sushi test failing with the read-back taken out. Two tests of the ids
looked up now use the stand-in that can be read back, their assertions
unchanged, since a set that cannot be read back is never held. **Not
run**: on the rig; with a stepped or enumerated LV2 parameter on a real
Sushi, so whether Sushi holds such a parameter at its step, and so whether
a set that rounds to the step already held is the 502 it would be here, is
not known; and the agent's routes end to end on a real Sushi (the call is
shown alone, through two connections). *(2026-12-11)*

**A bypass returns once Sushi holds it, and a small change waits too (after #270).**
*Before:* `live.set_live_bypass` returned on Sushi's answer. On a real Sushi
1.3.0, a channel's send's bypass read on another connection the moment the
call returned still had the state from before in 18 to 28 of 40 (the internal
gain and passthrough plugins in none), so a pad's mute pressed again quickly,
a `GET /live` or a live switch's check could read the old state. And a page's
parameter set (#270) took a reading within `verify.TOLERANCE` of the value
asked as held, so a change smaller than that (0.5 to 0.503) returned before
Sushi held it: 20 to 25 of 40 read stale on a real Sushi. *Now:* a bypass is
read back until Sushi holds exactly the state asked, sent once more if not
held within `HELD_TIMEOUT`, and `LiveError` "Sushi does not hold <processor>
bypassed" if still not, by the loop a parameter's set uses (`_not_held`, which
`_until_held` now calls). From a pad, the error is the page's last error and
nothing is logged; the next press reads Sushi again. A page's parameter set
whose value from before was read is held once a reading is no longer that
value (`UNCHANGED`, 1e-6), not within `TOLERANCE` of the value asked, and
a set to the value already held, within 1e-6 or a few float32 steps of the
domain's far end over its width where that is more (`_unchanged_margin`: on
[990, 1000] a value only Sushi's float32 round trip makes the one held came
back 1.2e-6 from itself, a 502), is held at once; without one (a pedal's
sets, or a failed read) it is held as before. A change still not held after
the resend is `LiveNotHeld`, which the agent answers 502 with `code:
"not_held"` (it may yet be applied); a refusal stays 502 with no code, and
undo, a switch, a pad and /health's remembered error take both alike. The error for a
change not held now says it may or may not be applied yet. Documented: a
change Sushi does not hold keeps the live lock for about half a second, which
a pedal waits behind. Two existing tests use the stand-in that can be read
back, assertions unchanged. Each part was shown failing with it taken out; on
a real Sushi the bypass test passed 5 of 5 and failed 5 of 5 (23 to 34 of 40
stale) without the read-back, and the small-change test passed 3 of 3 and
failed 3 of 3 without its rule. Moves were probed the same way and never read
stale (0 of 39, five runs): unchanged. **Not run**: on the rig; a bypass of an
LV2 plugin on a real Sushi (none here); the agent's routes and pads end to end
on a real Sushi; the resend and the error on a real Sushi (every change was
held in the first window). The page still says "Not changed" for this 502 (its
wording is the desk's). *(2026-12-11)*

**Every patchbay link looked at while a rig plays (rig review of 4 Dec,
B2e).** *Before:* the agent looked at the amp's two links every 10 s and at
nothing else. A link dropped while qpwgraph was not running (the monitors,
say) was never made again, the channel it fed was silent, and /health said
the amp was wired and nothing more. *Now:* every 10 s while a rig the agent
holds plays, the supervisor takes one look at every link of the patchbay
qpwgraph loaded (`rig.patchbay_links_now`: one `pw-link -l` and one
`pw-dump`, no waiting), with the links of children not running left out as
`up` leaves them out, and the amp's own left to `amp_wiring`. /health's
`supervisor.links` has the last look: `linked`, the `missing` links, the
`patchbay` file and `at`, or `linked: null` with the `problem` when it could
not be looked at. A link is kept as missing, said in the log and pushed
once two looks in a row find it missing, the second 2 s after the first
(one look is not a drop: qpwgraph remakes a link in about 0.2 s; and a link
flapping beside it does not hold a real drop back; at most three looks a
settle apart, and a look that cannot be made forgets nothing), named six at
most, with
advice by whether qpwgraph still runs; links made again are said only when
they were said missing and the same children are looked at, so a crash is
not "made again"; a look whose children changed under it is dropped; links
the start warned of (not the amp's own) are kept without being said again;
and `links` is null while the rig stops or is stuck. It says; it
does not remake. Each part was shown failing with it taken out.
**Not run**: a real PipeWire and qpwgraph; tested with a stand-in
`pw-link -l` and looks stood in. The 2 s settle is a guess, not measured.
The page does not read `links` yet: it is for the Links lamp. A rig the
agent did not start is not looked at. *Follow-up:* the graph look (B2d),
this look and the amp's wiring look each read PipeWire on their own, about
every 10 s; one shared read of the graph per tick would serve all three.
*(2026-12-08)*

**The agent keeps the setlist through a stop.** The page's own copy of
the setlist playing (above, in this browser only) is replaced by the
agent's. When a `down` the agent runs stops a rig playing a setlist, it
keeps `{rig, name, song}` in `setlist-kept.json` beside the state file in
the runtime dir: `rig.down` clears the state file and this outlives it,
and the agent restarting (12 h at most: see the review below, since a
logout or a reboot clears the runtime dir only where no session lingers
and not in the ~/.cache stand-in). A
later `POST /rig/up` of that rig that names no setlist plays on in it at
that song, whatever sent it: the desk, a phone, `sushi-rig up` through the
agent, which prints the line. Its answer says `resumed` (`said`: "plays on
in setlist X, song n"), and the page's message "Plays on in setlist X,
song n"; /health says, while no rig is up, `rig.kept_setlist`, which
Start's title reads. Dropped by any `up` that brings a rig up (another
rig, an `up` naming another setlist, or `"setlist": null`, new, which asks
for none, as `sushi-rig up --no-setlist` does), by Leave (live on the
Setlists tab for the kept setlist while the rig is down), and by the start
that finds the setlist gone, unreadable, shorter, or naming another rig at
that song (`setlist.resume_refusal`): that rig starts following none, and
the answer's `not_resumed` says why. A start that fails keeps the record
for the next; a switch by restart whose next rig fails and whose previous
rig is brought back keeps none, since that rig is up. Pedals start no rig
(the listener runs only while one is up), so they have no path to cover.
Not covered: `sushi-rig up --direct` or `down --direct`, which do not go
through the agent, a restart that fails and leaves no rig up (kept since:
see Restart beside "Not playing yet", below), and a rig that dies on its
own. The page sends the rig's name alone and drops the
old `sushi-rig.last-setlist` key. The stand-in's `down` now drops the
state file's setlist and its `up` names the rig it brings up, as the real
ones do; every test's kept record is written to its own folder (conftest).
Tests: `test_agent_setlist_kept.py` (18) and `test_ui_desk_in_setlist.py`.
**Not run** on the rig, a real FBV or a phone. *(2026-12-08)*

**The setlist kept through a stop, reviewed.** *Before:* a rig switched
off the setlist's song (from the picker or by a Program Change, which
keeps following the setlist at that song) and then stopped and started was
refused its setlist, "song 3 of test is chorus-wide now, not clean-delay",
though the setlist had not changed; Start promised a resume the agent would
refuse; the record was read before the lifecycle lock, so a Leave could
drop it between the read and the `up`; a `down` of a rig playing no
setlist left an older record behind; a renamed rig, or another, dropped the
record without a word; Leave and an `up` left a record that would not read
in place; the page said "No setlist" on the Song plate while Start would
play on in one, and after a Leave with the rig down that "the rig that is
up stays up"; a reason ending with a full stop was said with two.
*Now:* the record also keeps the rig the song named when the rig stopped
and when (`song_rig`, `at`), and a start is refused only when the setlist
changed under it, or after 12 h (`setlist.KEPT_FOR_S`); the rig off its song
comes up as itself, following the setlist at that song, off it. The record
is read for a start under the lifecycle lock. A `down` through the agent of
a rig playing none drops any record, as Leave and any `up` that brings a
rig up drop whatever is there. A start of another rig says the record was
that rig's. /health's `rig.kept_setlist` adds `refusal`, and Start's title,
and Leave's, say "won't play on" and why instead of promising. The Song
plate, with no rig up, says "Setlist test · song 3 at Start" for the rig
Start starts, unlit. The reference docs (agent, commands) and the
`--no-setlist` help say all of this, and that `--direct` neither plays on
nor drops. Tests: 6 more in `test_agent_setlist_kept.py` (24) and more cases
in `test_ui_desk_in_setlist.py`; each fix was shown failing with it taken
out. **Not run** on the rig, a real FBV or a phone. *(2026-12-09)*

**Restart beside "Not playing yet".** *Before:* a pedal setting that waits
for a restart said "press Stop (it asks: press it again), then Start": a
`down` and an `up`, which the owner's evening of 8 Dec 2026 shows losing
the setlist, and two presses on two keys mid-song. A restart that failed
and left no rig up lost the setlist too, since nothing kept it. *Now:* the
message's row in Messages (the line is pressed to open it) has Restart in
the place its key goes, 80 px as Dismiss is: a first press asks
("Restart?", the line saying what a second does), the second sends the
agent's `POST /rig/restart`, the busy command `restart`, live in Play as
Stop and Start are; refused over unsaved work, it asks "Drop?" and sends
`{"discard": true}`. The line itself still has no key (the owner, 5 Dec
2026), and nothing is added to the desk. The agent's restart keeps the
setlist and Mute all (`rig.restart_arguments`; tested already in
`test_supervisor.py`, `test_mute_all.py`, `test_agent_setlists.py`, so
nothing to fix there). A restart that fails and leaves no rig up now keeps
the setlist as a stop does, and the next Start plays on in it; one that
brings the rig back keeps nothing. A Restart key on the Rig plate was
measured and not added: at 1280 the top row is full (an 80 px key needs
about 82 px from another plate, or the rig's name well cut from 174 to
about 90 px, which cuts "electric_board"); at 390 the plate already uses
350 of 374 px, so it needs a second row (the plate about 56 to 64 px
taller, everything under it moved down) or the name cut. A 120 px "Restart
now" was tried in the row first and ran past it at 1280 and off a 390 px
phone; the tests now check the key inside its row and the screen, at 1280,
390 and 320. Tests: two in `test_agent_setlist_kept.py`, and in
`test_ui_desk_messages.py` the row's key, the restart in Play, the
"Drop?" path and the fit on a phone; each shown failing with its change
taken out. REPLACED-TESTS.md's rows for the old Restart offer say where it
is now. **Not run** on the rig, a real FBV or a phone. *(2026-12-09)*

**The setlist kept through a stop, second review.** *Before:* a `down` or
a restart with no rig up dropped the kept setlist: a second device's Stop,
a `sushi-rig down` to make sure, a failed Start's group cleared with Stop,
or a stale page's Restart refused "no rig to restart". `rig.down` answers
0, "No rig is running.", so the agent took it for a rig stopped while
playing no setlist; the stand-in answered 1, which hid it. A kept time of
-Infinity (which JSON reads) made Start a 500 and hid `kept_setlist`, and
one ahead of the clock never aged. A phone whose own last rig was another
showed nothing of the setlist kept, and its Start started that rig and
dropped the record without a word. *Now:* a `down` or restart run with no
rig up (read before it runs) leaves the record as it is, and the stand-in's
`down` with no rig up answers 0 as the real one does. A time that is not
finite is taken as none, and one more than a minute ahead of the clock is
refused, its age not known. While a setlist is kept, the desk's Start,
the Rig plate's name and the Song plate are the rig it was kept for, where
config/rigs/ lists it (`deskStartRig`): the record is only kept while no
rig has come up since, through any device, so its rig is the last one up
anywhere; Start's title says "the last rig up, which stopped in the
setlist NAME". *Left as it is:* Restart in Messages sends no rig's name,
so a page that has not yet seen another device change the rig (about a
second, its poll) restarts the rig that is up, as Stop and the Rig
plate's keys do. The `--no-setlist` help says `--direct` leaves an older
record in place, and agent.md says all of the above. Tests: no-rig `down`
and restart keeping the record, the times, the Start rig in rig.js and
from a browser whose last rig was another; each shown failing with its
change taken out, the no-rig ones with the review's own probe too.
**Not run** on the rig, a real FBV or a phone. *(2026-12-09)*

**The setlist kept through a stop, third review.** *Before:* "no rig up"
was read from `describe_rig`'s `running`, which is false for a rig
orphaned (its holder dead, Sushi still sounding: what `up` tells the
player to stop) and one gone (a stale state file), so their stop, or a
failed recovery restart, dropped the setlist their state file named. A
record the agent would refuse to play on in (too old, the setlist changed,
the rig renamed) still made its rig the desk's Start. *Now:* only a `down`
or restart with no state file at all (verdict `absent`) leaves the record
alone; orphaned, gone and running rigs keep what their state file names. A
refused record leaves Start to this browser's own last rig, where it has
one. agent.md says that after a `--direct` session Start still prefers the
record's rig. Tests: a stop of an orphaned and of a gone rig, a failed
restart of a gone one, and the refused record's Start; each shown failing
with its change taken out, the first with the review's probe too. **Not
run** on the rig, a real FBV or a phone. *(2026-12-09)*

**The room a take needs, asked of the disk once in its test.**
`test_recorder_process.py`'s
`test_the_room_a_take_needs_is_measured_where_takes_go` compared
`free_bytes` of a folder not yet made with a second reading of the disk's
free space, and failed on a CI runner's 3.11 leg when something wrote to
the disk between the two (92581498880 against 92581535744). What the test
means is where the room is measured: the nearest folder that exists. It
now gives `shutil.disk_usage` a stand-in that records the folder it is
asked about and answers a fixed size, and asserts that folder and that
size, with no tolerance. With a megabyte written and synced after every
reading of the disk, the old test failed 3 runs of 3 and the new one
passed 3 of 3; measuring the folder above instead fails it.
*(2026-12-11)*

**Sushi's tests ask for the rig's plugins as well as Sushi.** Six test
files guarded on `./sushi` alone, and every config the compiler writes has
the master's limiter in it, which Sushi loads from the rig's `plugins/`: on
a machine with `./sushi` and no `plugins/` they failed (as the rig file's
MIDI map test did) rather than skipping. `needs_sushi` in
`test_limiter_sushi.py`, `test_pedals.py`, `test_render_spread.py`,
`test_stereo.py` and `test_tuner_sushi.py` now asks for `plugins/` too, as
`test_configs.py`'s and `test_take.py`'s do; `test_convert.py`'s two
renders against the references take a guard of the same kind, and
`test_stereo.py`'s port table, read with lilv over `plugins/` and no Sushi,
takes the plugins half alone. In the CI image with `plugins/` moved away,
226 of these tests failed before and skip now; as built, all 349 run and
pass with no skip. `test_rigfile_live.py`, `test_blend_sushi.py`,
`test_live_set_sushi.py` and `test_send_return.py` load no plugin and
passed with `plugins/` away, so they keep their guard.

**The stand-in agent closes a connection it takes as it closes.** A
`PytestUnraisableExceptionWarning` came and went when `test_supervisor.py`
and `test_ui_desk_rig.py` ran together. Traced to its source: a browser
connecting while `Served.close` ran (seen in
`test_start_opens_the_rigs_and_takes_them_over_from_the_rigs_name`, which
closes one stand-in and opens another). asyncio takes a connection off the
listening socket in one turn and makes its transport the next; made after
the server had closed, the transport fails half-built with its socket open,
and when the garbage collector found it later, in whatever test was
running, its `__del__` raised `TypeError` on Python 3.13 and 3.14 (on 3.11
it warns of an unclosed transport). Now `Served.close` stops accepting,
lets a connection already taken become one of the server's, and only then
closes the server, which closes it. Three turns, not one: before Python
3.12, aiohttp's handler for a new connection starts a turn late, and still
starting it held the shutdown for its whole timeout. A test forces the turn
by holding the stand-in's loop while a client connects and the close is
asked for; without the change it fails on 3.11, 3.13 and 3.14, and with it
passes on all three. Not done: the warning made an error for
`test_ui_desk_rig.py`, since an unraisable exception surfaces in whichever
test is running when the collector runs, not the one that left it.
*(2026-12-11)*

**The rig file's MIDI map test, guarded as its peers are.**
`test_rigfile.py`'s
`test_a_rig_with_a_midi_map_loads_in_sushi_with_its_mappings` runs Sushi
and had no guard, so a machine with `./sushi` and no `plugins/` failed it
with "Failed to load tracks from the Json config file": every config
`emit_rig` writes has the master's limiter in it, loaded from
`plugins/`, whatever the chains hold. It takes the file's `needs_sushi`
now, which asks for `plugins/` as well as the binary, as the other
files' guards do; the example's load test, under the same guard, needed
it too. Here, with neither: both skip. In the CI image with `plugins/`
moved away: the old test failed with those words, and the new one
skips. In the CI image as it is: both run and pass, so the container
job, which fails on any skip, still runs them. *(2026-12-11)*

**Keep that: the last minute or so of playing, saved as a take (#225).**
*Before:* a take recorded only what was played after RECORD; something
good played with nothing recording was gone. *Now:* a machine file's
`recorder: {keep: off|mix|stems, keep_seconds: 60–120}`, `off` by default,
turns on a buffer in the recorder (`keep.KeepBuffer`): planned as a take is,
through a JACK client of its own (`sushi-rig-keep`), holding the last
`keep_seconds` (90 by default) of the master (`mix`) or every stem (`stems`)
in a history nothing drains, started again, empty, when the rig, its stems,
the quantum or the setting changes. With it off nothing is armed: no
client, no ports, no memory, and the agent sends the recorder nothing new.
`POST /record/keep {"name"?}` saves it as a take of its own, named, finished
and checked like any other, written oldest first straight from the live
history (no copy), with `kept: {seconds, mode}` in take.yaml and
`recorded_at` when the playing began; a running take carries on, and a take
started while the buffer runs reads its client. The take's capture counts
xruns, skipped blocks, quantum changes, engine errors and silent blocks
inside the kept window only, from marks in the history; a write overtaken
by playing is cut and says so. Refused `not_armed`, `empty`, `space`,
`name`. `GET /record` carries `keep`, /health `agent.keep`; the agent arms
every 2 s while keep is on, and at once after a lifecycle command. A
switch's `job: keep` (in `machine.JOBS`, bound to no switch by any file)
does the same from a pedal, and PEDALS names it "Keep that". Each piece was
shown failing with it taken out (28 mutants, all caught). **Not run**: any
of it on the rig. The engines were stood in; the buffer's xruns over a long
session at quantum 128 (mix and 8 columns, on and off), the free memory it
leaves, a keep's write time while playing, a real keep through `take
check`, an FBV press and a switch re-arming it all need the rig. The page's
button is not built. After review: keep turned off while a take reads the
buffer is sent until the recorder answers off, so the client and its memory
go when the take stops; the recorder parses the machine file only when a
stat of it changes, and the agent, with keep off, makes one stat per arm; a
take sharing the client matches, checks and re-links its ports as any take
does; a buffer whose capture stopped is `stalled`, its keep refused `stale`
and it is armed again; a keep's write runs outside the recorder's lock and
the amp's, and a pedal's outside the MIDI lock; a shared take's errors and
slowest callback are its own window's. 30 more mutants, all caught. **Not
run**: the re-link after a real replug, the stall on a real server shutdown,
the arm's cost on the rig. *(2026-12-11)* After re-review: two tests that
hung under their mutant now fail within seconds; a take sharing a client the
server shut down says so, and a keep meanwhile is refused `stale`; the
recorder's close waits for a keep still writing, 2.5 s at most, inside the
`down`'s SIGTERM; each arm, a take sharing or not, looks at the buffer's
own links and makes a dropped one again, a look that fails as the graph
changes said and not fatal. 15 more mutants, all caught, none by a hang.
**Not run**: the arm's link look on the rig.

**A live change that may have landed says so, however it failed.** The
page says "Not confirmed" for a `502` with `code: "not_held"` and calls any
other `502` a refusal, but several answers that left the rig changed, or
perhaps changed, carried no code. `not_held` now means the rig may not be as
it was before the request: read `/live`. A `502` carries it whenever the
change, or any undo or put-back of it, may have landed, or certainly left the
rig partly changed, and has no code only when the rig is certainly as it
was. So: a strict command Sushi did not confirm in time, with a reading that
could not show it unapplied, is `live.LiveUncertain` (of which `LiveNotHeld`
is one); Sushi going away once a change is under way is coded;
`POST /live/parameters` keeps a set's code, as the dip does, and is coded
when a parameter could not be put back; so is an edit whose dip could not
put the master back, and in both a pool-full `503`, which the page takes for
a refusal, is a `502`; an add or remove Sushi confirmed whose read-back is
not what was meant is coded; so is an undo's plugin, put back, that could be
neither set as it was nor removed again, and the answer says it may or may
not still be there when the removal may have landed. A plugin and its
copy to stereo moved, added or removed, whose second command or undo failed,
names every state the pair may be in (taking Sushi to carry out commands in
order, not seen on a real Sushi: a second command that lands late lands
before the undo), and is a plain refusal only for a second command refused
and an undo done. A `TimeoutError` from the call and a raw gRPC error elkpy passes on are a known
gap, left uncoded and said so in `_sushi`. Tests through the routes, the
strict deadline through the real setters against a stand-in controller that
never confirms, and each pair's wrapper against a stand-in graph for every
second command and undo, refused or not confirmed, and for Sushi gone:
without this change's source, 51 of the 53 new or reworded cases fail, five
of those only for want of `LiveUncertain` (the cases that pin a certain
failure as an uncoded refusal); the two that pass pin that a bypass read back
unapplied and a plugin Sushi will not name stay refusals. *(2026-12-11)*

**The weekly dependency check (#143).** `docs/reference/dependencies.md`
checked again; nothing was upgraded and no pinned version changed. New
upstream since 2026-12-07: qpwgraph v1.1.0 (layout and Find only: a layered
arrangement, a tidier topological one, a coloured Find field; its one crash
fix is for code the same release added, and the patchbay code is unchanged,
so #321 stays pinned to v1.0.5), Playwright 1.66.0 (Chromium 160; its
breaking changes, an awaited `wait_for_function` promise, `[required]` in aria
snapshots, cookie default paths and Python-only regex syntax, were looked for
in every branch on origin and none is used), Geist v1.10.0 (its Next.js
package only, no font file), and Python 3.15.3 and 3.14.11. Ubuntu 26.04 has
PipeWire 1.6.2-1ubuntu1.4 in `resolute-proposed` (a Bluetooth MIDI fix and
`pw-record` writing more than two channels, likely what limits the stereo
spike, `stereo_check.py`, to two channels; not confirmed). Read again from the source: Sushi's `master` and `develop` are
still 1.4.0, and its JACK frontend still calls `jack_port_get_buffer(port,
framecount)` once per 64-frame chunk. *(2026-12-14)*

**A channel's pan and mute in the mix (#141).** *Before:* a channel had a
level and nothing else in the mix; its strip's pan and mute act after its
send, on the stem, and a mute was only ever a pedal's. *Now:* `pan:` on a
channel (a whole percentage, -100 left to 100 right; a fraction is refused
with the percentage to write) and `mute: true`. A channel at
the centre keeps its one send, so a rig file without them compiles to the
same config, byte for byte. A panned channel has two sends,
`<channel>_send` the left side and `<channel>_send_r` the right, each one
channel wide, at its side's gain on Sushi's own pan law (`calc_l_r_gain`:
+3.00 dB on the side it is turned to, so the level is 21 dB at most hard
over, refused with the arithmetic past it; short of hard over, a level that
would put the quieter side at the send's -120 dB floor is refused too). On a stereo input it is a
balance, not a pan. A mute bypasses the sends in `initial_state`, their
gain kept, and the agent checks after `up` or a restart that Sushi holds
each. SAVE writes level and pan back from the two sends, a pan back at the
centre as none, and a mute as `bypassed` is written; compiled, read back
through a float32 capture and folded, the file comes back the same, hard
left and right and at the 21 dB edge included. The agent's
`POST /live/level`, `/live/pan` and `/live/mute` set a channel's sends
together, read back, logged and undone as one; a pan of a channel with one
send adds its right send inside the master's dip, kept until the rig loads
again (so the next switch restarts). A volume pedal on a panned channel
maps each side; a blend blends each side from its own level; a MIDI mute
bypasses every send the channel has as it acts. **Refused:** a level or pan
set live on a channel a pedal drives (`409 pedal`: set `pan:` in the rig
file), and `/live/parameter`, `/live/parameters` or `/live/bypass` on one
send of a channel with two (`409 two_sends`), which is what the page's
fader and mute use today, so on a panned channel they are refused until
the page uses the new routes. Older single-send undo entries are undone as
the channel's level or mute. **Observed** on Sushi 1.3.0: the compiled
sends rendered offline on the law to the sample; in dummy mode a compiled
mute held at load on one send and on two, and the live add of the right
send read back as set. **Not run**: the agent's routes, undo and pedal
paths against a real Sushi (stand-ins only); the sound of a live add inside
the dip; any of it on the rig. *(2026-12-11)* **Review (#368):** a pan is
a whole percentage in the file and the agent; SAVE leaves a file whose
sends read back as its own level and pan, reads two sends as a pan only
when routed as compiled, and keeps the file's mute where the sends disagree
or the start could not check them, each kept said in the answer; a level
that would floor the quieter side is refused; an older one-send gain is
undone as the level (another of its parameters `stale`); a pedal or blend
driving one of a channel's two sends waits for the restart; a pan that
added a right send is structural to a discard; a live add under a send's
name is refused; a half pan or mute that cannot be put back, and a right
send that may double the channel (the master then left down), are
`not_held`; no live undo reaches past a start or a stop; a MIDI mute reads
both sends. Against stand-ins only. *(2026-12-17)* **Delta review:** the
floor is where the compiled config writes a side's gain as 0 at its six
decimals, not the -120 dB itself (-95.563 dB at pan -94 was kept and read
back as -100), and the refusal names the lowest level that pan takes; the
right sends a pan added live are kept outside the live log, which trims at
500 entries; a right send whose add Sushi did not confirm and a second look
reads as absent is a plain failure, the master put back; a pan suggestion
rounds a half away from 0. Against stand-ins only. *(2026-12-17)*

**Silent or playing: a detail beside `busy` (#230).** A page could not tell
a restart, which takes the sound away for seconds, from a live switch, which
plays on: both are `busy` (`up`, `restart`, `switch`). `/health`'s agent now
has `busy_detail` beside it, `null` when nothing runs, `{"silent": true,
"rig", "since"}` while a lifecycle command has the rig down to bring one up
(`up`, `restart`, a switch that restarts, from its first step until its last
returns, a failed switch's fallback `up` included) and `{"silent": false}`
otherwise; `busy` keeps its values. It is set in `_lifecycle_steps`, the one
place `up`, `restart` and a restarting switch run their commands, and cleared
there however the steps end, so the mute checks after a start are not
silence. Each change is pushed as `busy` on `/events`, its start too, so a
page shows something while the rig is quiet (the visualiser, #333, reads it
later). Ten agent tests against the stand-in runner, all failing without the
change. Not seen on the rig. *(2026-12-17)* **Review (#372):** the silence
now begins when the supervisor says the sound stops (`sound_stops`: a
`down` beginning its escalation, a start beginning the children, Carla
stopped alone), so a restart refused before `down`, an `up` refused against
a running rig, or a switch whose `down` is refused, is never said silent,
and `since` is when the sound stopped; an amp restart or model change is
silent too; its clearing on a failure or an exception and the rig named for
`up`'s first argument alone are pinned by tests. What remains is in
agent.md. *(2026-12-17)*

**The visualiser follows the rig (#229).** A rig file may now carry
`visualiser:`, with a `palette` (colours) and `looks` (favourite looks).
The names are the page's own: the equaliser's octave colours and the looks'
menu names. A test reads them from `rig.js`, so the two lists cannot drift
apart. A bad value is refused by name, as the rest of the file is. The look
is compiled into the config as `_visualiser`, which Sushi ignores, and a
switch between rigs that differ only in it stays live. The agent serves it
on `/health`'s `rig.visualiser` and on `/rig`, read from the running config
(so it is the rig as it runs) once per file as written, not on every poll.
Like `setlist`, it is there only for a rig that has one.

The expression pedal's position is pushed on `/events` as a `pedal` event:
0 at the heel to 1 at the toe over the machine file's `range`, clamped.
Only the newest position of each pedal goes, at most one event every 0.1 s
(`POSITION_GAP`, a guess: the visualiser draws at 30 frames a second at
most and eases between positions). It carries no `id` and moves no `seq`,
since it is not a change a page needs to poll for. The `changed` events keep
their own gap, and neither kind waits for the other. The issue said the
listener already computed the position; it computed only a blend's. The
position is new, worked out from the machine file's `range`.

A position changes colours, never brightness. The page's flashes stay under
its own limit (`flashGap`: two a second, under the guidance of three).
Scenes wait on #224, and the page does not read any of this yet.

The look is placed in `nulltest.NOT_RENDERED`: it is drawn, never heard, so
it is left out of a reference's hash. A test shows that changing it leaves
what Sushi renders the same on every frozen rig.

Mutants: 44 tried, 41 killed by the tests. Two are equivalent:
- a parse result with problems, which `parse_rig` refuses anyway;
- a sweep's kind check, since the machine file gives a range only to an
  expression pedal.

One was dead code, a CC-only guard that `control_of` already made, and it
was removed. Three gaps in the tests (the code was right) were closed:
- a change or position left waiting out its gap, sent only when the stream
  was next woken, would have passed;
- a stream spinning through a gap rather than sleeping would have passed;
- a config rewritten in place, with no switch between, left unread would
  have passed.

Against stand-ins and aiohttp's runner only. **Not run:** the rig, the FBV's
pedal, or a page that reads any of this. *(2026-12-17)*

**Review (#375).**
- A Reload of a file whose only edit was `visualiser:` said there was
  nothing to reload, since the switch's plan leaves the look out, and
  /health kept the old look. `_plays_as` now compares the look too, so such
  a reload goes live and writes the config /health reads.
- The look's cache is keyed on the config's path, inode, modification time
  and size, so a rewrite within one tick of the clock is read again. The
  stat is off the loop with the read, and a config that cannot be looked at
  is read at each poll.
- agent.md says when a pedal's position is pushed at all: only while the
  agent listens to its controller, which the rig's map names or whose
  switches have a job.
- The gap test no longer rests on wall time. It covers both orders, and the
  two tests of ranges the machine file refuses say so.

Mutants for these: 7 tried, all killed. *(2026-12-17)*

**The rig's lid lock said beside a desktop's, and no login name said
(#349's laptop run).** With GNOME's gsd-power holding a `handle-lid-switch`
inhibitor beside the rig's sleep lock, doctor's `lid` check (and so
`/health`'s `agent.lid`) named only the desktop. It now says the rig's lock
holds the lid switch first and names the desktop after it, with who wins as
logind's documentation gives it (logind.conf(5), systemd.io's "Inhibitor
Locks", org.freedesktop.login1(5)): any holder stops logind acting on the
lid, the desktop does what its own power settings say, and a suspend it then
asks for is refused by the lock's `sleep` block from systemd 257, not before
for the lock's own user. The remedy says to set the desktop not to suspend
on the lid and to check `systemctl --version`. gsd-power gives the user's
login as its `who`: a holder named by this login is said as "a program of
this login's session", and the play log's `Scrubber` now takes the login's
names (`USER`, `LOGNAME`, the uid's) out as `<user>`, whole tokens of three
letters or more, not `root` nor the log's own words, from every line and
every bundle; it did not before (home and host only). Tests use fake names;
13 mutants, all killed; the non-UI suite passes run as a named login. Not
tried with a real logind, GNOME or KDE. *(2026-12-17)* **Review (#381):** a login
that is a short word wrecked the log: with `rig`, the key `rig` became
`<user>`, `rig_seen` `<user>_seen` and `sushi-rig` `sushi-<user>`. Keys now
keep login-sized words except in maps of names; a login that is one of the
log's words (`playlog.log_words`), all digits, `user` or `host` is not taken
out; a login's token edges take in `_`; scrubbing twice is scrubbing once (a
login `user` wrote `<<user>>` on a bundle's second pass), and a host called
`user` or `host` is not taken out either. The rig's own lock keeps its name
in the lid check whatever the login is called. Run under the logins `root`,
`rig`, `max`, `why`, `user`, `host` and `1000`; 10 more mutants, all killed.
Left as it was: with `ListInhibitors` failing while logind says the lid
switch is held, the holder is still said as "a desktop program", which may
be the rig's own lock. *(2026-12-19)*

**The rig's clock is the guitar's device (#382).** `doctor`'s `clock-driver`
passed when the rig was clocked by any device the machine file names, so
with a USB microphone added as a third input role a rig it clocked would have
read as ok. It now wants the device the `guitar-in` role's ports are on
(`doctor.role_clients`): clocked by it is ok; by another device the file
names is a fault naming both, with the remedy of a higher `priority.driver`
for the guitar's interface (a suggestion, not tried); by a device the file
does not name keeps the webcam message it had. A file with no `guitar-in`
accepts any device it names and says so. The machine file's format is
unchanged: a stated `clock:` device would be a format change for the owner
to decide. 8 mutants, all killed. Not tried on the rig or with a USB
microphone. *(2026-12-19)*

The review found the guitar's device told by name alone, the old match of a
node's name starting with the client's and a space: with generic names a
microphone called "USB Audio Device" counted as an interface called "USB
Audio", and a rig it clocked read as ok. The guitar's device is now
PipeWire's `device.id` (`doctor.device_id`),
read off the nodes whose names equal one the file gives it
(`doctor.devices_named`), so any node of that device, its playback too, is
its clock and a node of another device is not; where no node has the exact
name the name match stands. Tested with the capture's two devices given
generic names, the mic named and not, and with the iD14's playback node as
the driver; 4 more mutants, all killed, and the 8 above rerun against the new
code, all killed. Not tried with a real USB microphone, whose `device.id`
and names are only what a USB audio device's usually are. *(2026-12-19)*

The re-review found a driver with no `device.id` judged by id all the same:
with the ids gone and the iD14's playback node driving under only its longer
name, it read as a device the file does not name, where by name it was the
guitar's. A driver without an integer `device.id` is now told by name, as
before ids were read, and `device_id` no longer stands in a node's
`node.name` for its device. A test has that playback node drive with no id
of its own, beside a capture node with one and with every id gone; 2 more
mutants, both killed. *(2026-12-19)*

The #386 review: that name match still let a microphone called "USB Audio
Device", with no id, pass as the guitar's "USB Audio" by its name's
beginning, even with the file naming "USB Audio Device" exactly for another
role. Without ids the match now goes in order: exactly the guitar's device's
name is ok, exactly another named device's is a fault, and only then does a
name beginning with the guitar's count as it. Tests: the mic case, the
iD14's playback node by its longer name (still ok), and the iD14 named twice
in a file, its nick for `guitar-in` and its description for another role,
still ok. 2 mutants (the old prefix match, no exact-guitar first), both
killed. *(2026-12-19)*

**The play log's stop loses no line (#384's review).**
`test_a_rig_up_for_a_few_samples_writes_well_formed_lines` failed now and
then with `3 >= 4`. The cause, found in review: `PlayLog.stop` cancels the
sampling task, and when that task was inside `_flush` it had already taken
the lines off the queue and was waiting on the thread that writes them;
cancelled, a write that had not yet started was dropped with its lines. Each
write is now its own task (`PlayLog._write`), awaited through
`asyncio.shield` so a cancelled flush does not cancel it, and each waits for
the write before it, so `stop`'s own flush, `agent_stop` in it, lands after
any write under way and last. Chained rather than putting the lines back on
the queue on cancellation: a write already under way may still land, and its
lines put back would be written twice. `stop` now also cancels a pending
delayed flush, whose lines its own flush then writes. A test with one writer
thread kept busy stops the log while a write waits its turn and wants every
line, in order (before the fix it got `['agent_stop']`); another wants
`agent_stop` after a write that was under way. 3 mutants (no shield, no
chain, the old flush), all killed.

The test itself waits for the second sample after its requests end, not for
any four (a request is counted into the next sample to take the counts, so a
sample under way may already have taken them), and fails after 30 s rather
than hanging if the samples stall: pytest-timeout is not installed here.
The `3 >= 4` failure was the reviewer's, under full CPU load: 4 runs in 25
before the wait was changed, 2 in 25 after, none in 30 with the write
shielded. Not run on the rig.

That chain broke CI on 3.11: a test runs one log under two `asyncio.run`s,
and the second's first write waited on the first loop's last write, a task
of a loop closed by then (`Event loop is closed`; 3.14 refuses it too, 3.13
let it by). A write now waits only for one still running in its own loop: a
finished one has nothing to wait for, and one of another loop never finishes
in this one. A test runs a log under three loops, the last after a write
left pending in a loop since closed, and wants every line; it fails without
the check on 3.11, 3.13 and 3.14. Dropping the finished-write half of the
check alone changes nothing a test can see (a finished write of this loop
is waited for at once, one of another loop is caught by the loop half), so
that mutant survives as equivalent. *(2026-12-19)*

The re-review: `stop` waited for a write under way only by queuing its own
behind it, so with nothing of its own to write it could return mid-write;
and its cancelling of the delayed flush could be taken out with no test
failing, since `agent_stop`'s event asked for a new one at once. `stop` now
ends by cancelling the delayed flush there is then (its lines written just
before) and waiting for the last write, each only if it is still running in
this loop (`_of_this_loop`, which `_write` uses too); the early cancel went,
as that end does its work. Two tests: a stop with no line of its own while a
write is held is not done until the write is let go, and a stop leaves the
delayed flush cancelled, not waited out, and no task of the log pending. 3
mutants (no wait for the write, no cancel, 1f26170's stop) killed on 3.11,
3.13 and 3.14; keeping a finished task in `_of_this_loop` survives, as
equivalent for the reason above. *(2026-12-19)*

The #386 review: a write whose thread never returns (a stuck disk) made
`stop` wait for ever and hung the agent's shutdown. `stop`'s flush and its
wait are now bounded by `PlayLog(stop_wait=)`, 10 s by default
(`playlog.STOP_WAIT`); past it `stop` says in the agent's log that it
stopped without its last writes and how many lines may not have been
written (`_unwritten`, counted as writes begin and end). The write given up
is shielded, not cancelled: it may yet land. A test holds a write in its
thread with `stop_wait` at 0.3 s, with and without a line of `stop`'s own,
after a write of three lines that ended first, and wants `stop` back and
exactly the stuck write's lines said; 5 mutants (unbounded, no shield,
lines not counted, never subtracted, nothing said), all killed on 3.11,
3.13 and 3.14.

Not fixed: the stuck thread itself. The agent runs under aiohttp's
`web.run_app`, which closes its loop without waiting for the default
executor (`loop.close()` shuts it down without waiting), so the loop and
the rest of the cleanup end on time. What holds the process is
`concurrent.futures`' exit hook, which joins the executor's worker threads
at interpreter exit: a stuck write thread holds the exit until it returns,
and with `systemd/sushi-rig-agent.service` setting no `TimeoutStopSec`,
systemd's default of 90 s passes before it kills the agent (seen here, on
3.11, 3.13 and 3.14: a loop closed as `run_app` closes it with a 3 s thread
in its executor closed at once, and the process ended 3 s later). The
writes could run on `in_daemon` (playlog.py), whose daemon thread the exit
does not join, so the exit would no longer wait. But no choice of thread
frees one stuck in the kernel on a disk that does not answer: the thread
stays where it is, and only the exit stops waiting for it. *(2026-12-19)*

**The weekly dependency check (#143).** `docs/reference/dependencies.md`
checked again; nothing was upgraded and no pinned version changed. New
upstream since 2026-12-14: Neural Amp Modeler LV2 v0.2.4 and v0.2.5 (the
plugin's own source unchanged; its NeuralAudio submodule faster, with no
allocation on the audio thread in WaveNet and dynamic LSTM processing, and sequential and linear models; whether
either is newer than the rig's build is not known), Ardour 9.12 (nothing
under `libs/plugins/` changed, so `a-reverb` is 9.10's), PyYAML 6.0.5 (merge
key regressions and a cap on base60 ints; no YAML file in the repository has
a `<<` merge key), Playwright 1.66.1 (browser rolls only, Chromium 161; the
browser tests were not run against it), Python 3.16.0a3 (a pre-release), a
rebuilt `ubuntu:24.04` (2026-12-20) and Ubuntu 24.04's `python3.12`
3.12.3-1ubuntu0.19 (security fixes). PipeWire 1.6.2-1ubuntu1.4 is still in
`resolute-proposed`. Read again from the source: Sushi's `master` and
`develop` are still 1.4.0 (`c6ddde6`), and its JACK frontend still calls
`jack_port_get_buffer(port, framecount)` once per 64-frame chunk
(`jack_frontend.cpp`, lines 295 to 300 and 345). *(2026-12-21)*

**qpwgraph's watch overlaps the rest of the start, and the start's polls
are tightened (rig review of 4 Dec, C2).** *Before:* a start ran in order: qpwgraph started and then watched for
1.5 s before anything else (the check for #14, where it exits silently
within about a second), then the recorder, Sushi and the amp, then Sushi's
gRPC waited for. The 1.5 s was spent every start and every restart-type
switch, with nothing else happening. *Now:* qpwgraph is started first and
the rest is started at once; once Sushi's gRPC is up, only what is left of
the 1.5 s is waited for (`qpwgraph.keep_qpwgraph`), and a qpwgraph that died
is started again as before, up to three attempts, in the rig's process
group. It is handed on in the plan's place, so the state file is unchanged,
on the agent's path too (`Held.add` orders the children by the plan); a
start that fails or is abandoned before then hands it on to be stopped
with the rest, even a qpwgraph that has exited by then: a failed start has
always said one that exited while it started, and a test holds it to
that. A start abandoned while qpwgraph is kept stops there, with no links
waited for. The agent and `up` with no agent do the same
(`rig.start_children`, which takes `launch_qpwgraph` and `keep_qpwgraph`,
both required; the old `qpwgraph.start_qpwgraph`, launch and keep in one,
is gone, as nothing called it). The play log names the wait `qpwgraph_kept`. In a
second commit, so each can be timed alone, the waits after poll faster:
Sushi's gRPC every 0.05 s (was 0.25), the patchbay's links every 0.1 s (was
1.0), Carla's OSC port every 0.05 s (was 0.2); the deadlines are unchanged.
The wait for the amp's links after it is restarted alone keeps its own
0.5 s. A start whose
links never come now runs `pw-link -l` and `pw-dump` a few times a second
for its 10 s, where it ran them once. Each part was shown failing with it
taken out. **Not run**: on the rig, or with a
real qpwgraph; tested with stand-ins. The time saved is not measured: the
review's estimate is about 0.5 to 1.5 s of the 2.1 to 2.4 s start, a
hypothesis. To measure: five timed `up`s and `restart`s before, after the
first commit and after the second (the play log's `phases`). The links of children up before qpwgraph rest on
its patchbay being activated, which it is, but has not been watched on the
rig. *(2026-12-09)*

**A qpwgraph started again is said (#349, after its run on the rig).**

On the rig, #349's start passed: restarts went from 3.77 s to 2.38 s mean
over five each, and the kill test recovered. One gap showed. When qpwgraph
died during `up` and was started again, neither `up`'s output nor the agent's
log said so. Only the play log's `qpwgraph_kept` phase hinted at it: 2.97 s,
about two watches.

Now:
- `keep_qpwgraph` reports each retry with its number and the status the one
  before exited with.
- `start_children` writes a line to the agent's log for each retry.
- One that stayed up after a retry is a warning from `up`, with the attempt it
  took, with or without the agent.
- The play log's start event carries `qpwgraph_attempts`. It is reset at each
  start, so a start that fails before qpwgraph is kept carries none.

Mutants: 14 tried, all killed.

Against stand-ins only; **not run on the rig.** *(2026-12-17)*

**Review (#349):** a step refused before it started anything (an `up` while
a rig runs, a restart refused before its `down`) carried the previous
start's `qpwgraph_attempts` onto its start event: the count is now cleared
at each step, as the marks are. A restart that fails and brings the rig back
counts the bringing back's starts, the qpwgraph that now runs, documented and
pinned by a test (the failed start's retries are still in the agent's log).
*(2026-12-19)* A start given up on while qpwgraph was kept no longer counts
when its thread's keep returns, which could land after the next step had
cleared the count for its own start. *(2026-12-19)*

**Plugin presets, the first slice (#370).** One plugin's control values
saved under a name and put back live, through the agent only (no page yet).
`presets.py` holds the file format and every decision that needs no Sushi:
all of one plugin's presets in `config/presets/<plugin>.yaml`, found by the
URI inside it, named after the profile; names of 1 to 40 characters, one
plugin's differing by more than case; the plan of a recall.
`GET /plugin-presets`, `POST /plugin-presets/save` (every control of the
running plugin Sushi can set, its automatable ones, its own bypass switch
included, the profile's version recorded; a file step of the one Undo, kind
`presets`) and
`POST /live/preset` (as `/live/parameters`: one log entry, one Undo step
"preset Slapback on tape"). Not `/presets`: that was the retired channel
presets' listing (#208), which stays a 404 so nothing that still asks for
it gets an answer of another shape. A recall leaves a control a pedal
drives on the running rig (read off the running config's MIDI mappings) and
one the plugin lacks, and names each; it refuses only when nothing is left
to set. The rig file does not record which preset was recalled. A file
that will not read is never written over. Not in the slice: factory
presets, amp presets, rename and delete, a pushed event, comparing the
plugin's version. Tests against a stand-in Sushi (`tests/test_presets.py`);
not run against a real Sushi or on the rig. *(2026-12-22)*

The review of #370's first slice found seven things, all fixed with a test
that fails without the fix. Two recalls within two seconds merged into one
Undo step (the history merges a drag's changes of one control set): a
recall is now a step of its own. A plugin with no profile is named after
the last part of its URI, so two (`darc#mono`, `fil4#mono`) both wanted
`mono.yaml` and the second save was always refused; a new file is now
numbered (`mono-2.yaml`) where another plugin's file has its name, numbered
rather than named from more of the URI because a number always settles it
and the URI inside the file is what finds it. A recall read which controls
the pedals drive from the running config alone, and said nothing when that
would not read or its mappings were not confirmed: it now reads Sushi's own
list (`live.read_live_cc`) beside the config, and says so where neither can
be trusted. That read is not yet seen on a real Sushi, and the real
connection always makes it, so (from the re-review) a read Sushi refuses
(502) falls back to the config's list, said, rather than failing every
recall; a read that times out (504) still stops the recall. A newline in a hand-edited `plugin.name` broke the file's
comment on the next save: the name is checked as one line, and the comment
and a new file's name are made one line. The listing of every plugin did
not say when two files claim one plugin, as the docs said every answer
does. A save of the bytes already there was an Undo step: it now writes
nothing and is none. A value Sushi gives that is not a number was dropped
unsaid: it is in `problems`. The docs had a plugin with no profile named
after its name (it is its URI) and a preset holding every control (it is
those Sushi can set). The first slice's note that every mutant was killed
was wrong: two survived, the guard against an identical save being an Undo
step, and the `presets` branch of the Undo's check before a press (its
undoer checks again, so only `GET /undo`'s `can` showed it). Both are now
killed, with 13 mutants for the review's fixes and the first slice's 19
again. *(2026-12-22)*

**The performance power profile held while a rig is up.** Sonny's rig
crackled through a set on 22 Dec 2026. A capture on the laptop found it in
power-saver: the ACPI platform profile "quiet", the CPU near 1.3 GHz.
PipeWire counted about two errors a second on the interface's input, and the
monitors lost 149 whole periods of 128 samples in 117 s, though Sushi's busy
share of a quantum had a median of 0.10 and NAM's 0.24. The rig left the
profile alone.

Now a rig holds performance while it is up. A new optional child,
`power-hold`, comes after the sleep lock and before the sound:
`powerprofilesctl launch --profile performance --reason "a rig is up" --appid
sushi-rig -- sleep infinity`, in the rig's group. power-profiles-daemon holds
a profile until its holder quits, `ReleaseProfile` is called, or the profile
is changed by hand, and then puts back the profile set before (its D-Bus
interface's documentation). So it is held until `down`, or until the rig's
whole group goes, as the sleep lock is. A crash of Sushi or Carla leaves
it held until `down`, and stopping the agent's service leaves the rig and
its hold running. A live switch and an amp restart keep it; a restart's
new group takes it again.

Its exit is kept apart from crashes, as the sleep lock's is:
`supervisor.power_hold_lost`, `NO HOLD` in `status`, a `child_exit` in the
play log. A hold refused (polkit allows it only to an active local session),
no daemon, or no `powerprofilesctl` leaves a rig that plays, and `up`'s
warning says what it costs and gives `powerprofilesctl set performance`.

A change by hand drops the hold with its holder still running. That is seen
by a look at the daemon, by `busctl --json`, as the lid is looked at: off the
loop, every 10 s and when the rig or its hold changes. While a rig is up, its
hold runs, the daemon answers and the profile is not performance,
`/health`'s `agent.power.warning` says the profile, who holds it, why the
rig's hold is not doing its job (dropped by hand, or outranked by a
power-saver hold) and the fix. That line is in `agent.warnings` too
(`POWER` in `status`). A hold that exited is not said again, and a machine
with no daemon gets no warning for the whole run. doctor has a
new check, `power-profile`: a fault for power-saver with a rig up, unchecked
with no daemon, ok otherwise, naming the holds.

The desk shows it: rig.js's `boxedWarnings` boxes the line, which lights
the Engine lamp red ("not in Performance") and is said on the message line.
The old page has a problem box for it.

Tests:

- the plan;
- `up`'s words;
- with a stand-in `powerprofilesctl` whose daemon counts a hold only while
  its holder runs: held in the group, let go by `down` and by the group
  killed whole, taken again by a restart, kept by an amp restart, refused,
  no daemon, not installed, lost while playing (and a change by hand not
  taken for a loss), and not listed beside a failed start's cause;
- a live switch's state;
- `/health`'s look, its refresh, its "looking" after the rig or its hold
  changes, and no warning for a hold already said or for no daemon;
- the desk's Engine lamp and message line and the old page's box, in
  Chromium, against a real agent with its look stood in;
- doctor's three outcomes and its run;
- `status`;
- the play log;
- the parsers on busctl 255's JSON shape.

Each test fails with its piece taken out (by mutation), except the live
switch's, which guards behaviour that was already there. Ubuntu 26.04 ships
power-profiles-daemon 0.30-2, with `powerprofilesctl` and its polkit policy
(packages.ubuntu.com, resolute). tuned-ppd offers the same interface, but
whether it ships `powerprofilesctl` is not known here.

How `powerprofilesctl launch` behaves on a refusal and on SIGTERM, and that
the daemon releases a hold when its holder's bus name goes, is read from
power-profiles-daemon 0.30's source, not run on the rig. **Not run** on the
rig, against a real daemon, or from the user service. For
the user service: polkit maps a process in no login session to the user's
display session, so the hold should be granted while that session is active,
but this is not verified. *(2026-12-22)*

**Sonny's rig set-up no longer gates a merge.** The rigs of `config/rigs/`
change often, and the machine file (`machines/`) and qpwgraph patchbay
(`Patchbay/`) will differ on each machine the rig runs on, so the gating
run no longer depends on any of them (Sonny's decision, 22 Dec, so the rig
can run on other machines). Tests that check them as they are now carry one
marker, `rig_setup` (it was `committed_rigs`, rigs only), and run in a job
of their own, `rig-setup.yml` ("your rig set-up (non-blocking)"), and in no
job that gates a merge. That job builds the same image as
`rig-container.yml` and runs every such test, slow and browser ones too. It
fails on any skip, and a failure is a red check with an annotation naming
each failed test, and so the rig or file. It is a workflow of its own, not
`continue-on-error`, which would show it green. `conftest.py` leaves the
marker out of any run whose `-m` does not name it, so plain `pytest` runs
without them, and each gating job's `-m` also says `not rig_setup`. Tests
that need a machine file or patchbay they know now read frozen copies,
`tests/fixtures/setup/laptop.yaml` and `setup/rig.qpwgraph`, checksummed
with the other frozen files; where a test also checked the live file, it
keeps a marked live case beside the frozen one. The guard now also fails an
unmarked test that reads `machines/` or `Patchbay/`; it failed 48 test
cases here that read one, among them the agent's own `/machine/roles` and `/doctor`
reading the laptop's file through the checkout root. A test that took its
cases from both the committed rigs and the frozen ones is split so its
frozen cases still gate: the pairs and sets of `test_rig_diff.py`, the
copies to stereo, and the frozen-rigs check of `test_rig_fixtures.py`.
Before this, nine tests with cases from `config/rigs/` were unmarked: the
probes' two, three of `test_stereo.py`, the detune spread, a mix step, the
plugin-parameter check, and the pairs. The container's two commands are
split the same way. `verify --all` checks `config/rigs/` alone, so it moved
to `rig-setup.yml`. `nulltest` has a new `--only frozen|committed`, and
`--all` alone is still both halves. The gating job runs `--only frozen`
(the frozen rigs and any v1 config), which reads nothing of the set-up, and
`rig-setup.yml` runs `--only committed`, with its STALE and orphan
warnings. Each half's orphan check looks only at its own references. How the
rig finds its machine file and patchbay at run time is unchanged.
*(2026-12-22)*

**Review of #399: frozen cases that gated nowhere now gate, and the gating
run no longer depends on what the set-up holds.** Three tests that mixed
frozen and committed cases were marked as a whole (two in `test_probes.py`,
one in `test_rigfile_master.py`), so 39 frozen and v1 cases ran in no gating
job; each is now marked on its committed cases alone, and a new check fails
if any case whose id says "frozen" is left to the non-blocking job. Checks of
the code and plugins that had only committed cases now have frozen ones
that gate: `test_stereo.py`'s plugin and rig balance tests, and the plugin
parameter names check. `machines/loopback-test.yaml` and the template
`machines/example.yaml` are frozen too (`tests/fixtures/setup/`), and their
tests gate on the copies. The template is shipped rather than Sonny's, but a
gating check of the live one would fail on any checkout whose `machines/`
held something else; the non-blocking job still checks it. The guard's own
tests now read a name that is never there, so a rig or machine file that
does not parse cannot fail them. With every file of `config/rigs/`,
`machines/` and `Patchbay/` replaced by invalid YAML and two rigs added, the
whole fast gating selection passes. *(2026-12-23)*

**The synth-lead post-mortem moved into the docs.** *Before:* Sonny's
write-up of synth-lead exiting on `up` (19 Nov: Calf in the multiarch LV2
folder, `plugins add` searching `/usr/lib/lv2` alone, and `add` copying
nothing while anything was missing) sat at the repository's root as
`synth-lead-exit-writeup.md`, linked from nowhere. *Now:* it is
`docs/design/synth-lead-exit.md`, moved with its history, and listed in the
design pages and the repository layout. Design, because it records why
`plugins add` searches the multiarch folder and why `up` checks `plugins/`
first; it is not a guide, a reference page or a report to another project.
Read against master, all four changes it suggests were made by #188, merged
in PR #198 on 2026-11-20: the multiarch folder among `add`'s and
`assemble`'s sources, a "no provider" message that names where the URI is,
the check before Sushi starts, and a test of a bundle only in the multiarch
folder. A dated note at its top says so. Its text is otherwise as Sonny
wrote it, file and line numbers of 19 Nov included. *(2026-12-22)*

**A synth's MIDI input no longer makes it undrivable (#285).** *Before:*
`probe.is_config_drivable` failed any plugin with an atom port it needs
connected, and a synth's MIDI input is one, so mda JX10 and DX10 probed not
drivable and `profile.py` refused controls for any synth. *Now:* an atom
input that declares `atom:supports midi:MidiEvent` and no other type does
not count; probe reports these as `midi_atom_inputs`, and `sushi-rig probe
URI` says so under "config drivable". It is where notes and performance
messages arrive, which Sushi sends from the track's MIDI connections, and it
takes no `patch:` or `state:` message; MIDI can still change a synth's sound
inside it (a Program Change loading one of its presets), which is the
compiler's to keep off synth channels (#286). Everything
else the check guards stays: a `patch:writable` or `state:interface` still
fails a plugin, Calf Monosynth still fails on `state:interface`, and an atom
input that supports anything beside MIDI, or declares nothing, still counts
(x42's MIDI delay, which takes `time:Position` too, and x42's tuner). Over
the manifest four plugins change, all mda: DX10, EPiano, JX10 and Piano.
Tested against the TTL of Ubuntu 24.04's mda-lv2, calf-plugins and
x42-plugins as installed (the CI image's), and a JX10 profile, from a frozen
probe, is accepted, and a profile's `instrument.midi_in` is now a fact,
checked against `midi_atom_inputs`. The plugin-profile skill says how to
profile a synth.
No rig and no profile changed. *(2026-12-24)*

**Synth channels: a MIDI pickup in the machine file, `input: midi` in the
rig file (#286).** *Before:* a channel played from an audio role and nothing
else, and the machine file's MIDI devices were controllers, so a pickup had
nowhere to go. *Now:* a machine file's `type: instrument` entry describes a
MIDI pickup by its port and mode (`mono`, a MIDI channel per string, the
six listed in `strings`; or `poly`, one `channel`). A rig's channel with
`input: midi` and `device:` plays from one, optionally hearing only some of
its MIDI channels (`midi_channels`, the string split), and its chain starts
with a synth, with only MIDI effects before it; anything else is refused by
name. The compiler gives each instrument its own Sushi MIDI input after the
pedal's and keyboard (`raw_midi: false`) track connections, one per MIDI
channel heard, and writes which input in `_meta.midi_instruments`. Read from
Sushi 1.3.0's source, cited in docs/reference/midi.md: a CC is looked up by
the input it came in on, so the pickup's CC 7 cannot move the FBV's volume
mapping; a keyboard connection passes notes, bend, aftertouch and the mod
wheel and never a Program Change, so the pickup's Hardware Mode buttons
cannot load a synth's own preset (#285's review); and each note keeps its
MIDI channel into the LV2 plugin. The agent links the pickup to its input,
as it does the pedal, not the patchbay, which links audio alone; a missing
pickup is a fault and the rig plays on, and so is one the machine file stops
describing after `up`, the pedal kept as it was. A take records a synth channel's
sound with no dry tap. A sound reference's hash takes in `device` and
`midi_channels`, which Sushi's part of a render reads; no existing hash
changes. Run offline with Sushi 1.3.0's release AppImage: the
frozen example rig (`tool/tests/fixtures/synth/`, a guitar, a pad and a
transposed bass split by string) loads with its connections, and JX10 sounds
a note on a track with no audio input; Sushi's MIDI routing itself cannot
run offline and is unheard. The pickup's port is a placeholder until it
arrives: docs/reference/machine-file.md, "When the pickup arrives", has the
lines Sonny adds. No machine file, rig or patchbay changed. *(2026-12-24)*

**A design for setting up inputs, amps and recording on the desk (#408).**
*Before:* a new interface, the RØDE USB mic or another laptop meant editing
the machine file by hand, and nothing showed which of Sushi's 8 inputs, 8
outputs and 32 tracks a rig used. *Now:* `docs/design/io-setup.md` designs
two desk screens, Sonny's tables of 24 Dec made editable: a rig's inputs,
tracks and outputs, each row's source, amp and recording group picked in
place, one shared amp or an amp per channel (with a CPU warning), the tuner
fixed on input 1, and a layout that does not fit refused with the arithmetic; and this
machine's devices, where ports are named and typed (instrument, mic,
output, MIDI) instead of written in YAML. It proposes one schema for the
two files (a role's optional `label` and `kind`; a channel's `amp:` as
ADR-0003 has it; groups left to #400), the saving rules (the machine file
written only when the user presses Save, never by tests) and the API. An interactive
mock-up, `tool/spikes/io-setup/mock.html`, standalone in the desk's Glass
and Rack skins, shows Sonny's layout on his laptop's real ports and a
second machine that is invented; its renders are beside it. The one piece
of code is read-only: `devices.from_pw_dump` lists a snapshot's devices and
their physical ports (the iD14 as one device of two nodes, the RØDE's
`capture_MONO`, no program's ports), on `patchbay.ports_with_nodes`, tested
against the rig's capture. No endpoint, screen, rig or machine file changed.
*(2026-12-24)*

**The set-up screens' back end: devices, a layout check and the machine file's Save (#408).**
*Before:* naming a new interface's ports, or the RØDE USB mic, meant
editing the machine file by hand, and nothing could say whether a rig and
a machine file together fit Sushi without starting it. *Now:* the agent
answers `GET /devices` (this machine's devices and ports from one
`pw-dump`, which role or controller names each, and what is not plugged
in), `GET /machine`, `POST /layout/check` (an edit of the machine file and
a rig, compiled and wired as `up --rig` would, with which of Sushi's 8
inputs, 8 outputs and 32 tracks each track takes, refused in the
compiler's own words), and `POST /machine`, the Save: the only thing that
writes the machine file, keeping its comments, refusing a file changed
since it was read and a role a rig still uses. A role may carry a `label`
and a `kind` (instrument, mic, output) and a controller a `label`, checked
by `machine check`; a pickup (#286's instrument) may have a label too.
The answers carry the option lists the screens'
dropdowns need, and the mock-up now uses dropdowns for every choice, as
Sonny asked. No screen yet; the channel amp and the recording groups
are left to their own issues. Tested on copies of the frozen machine file
and the rig's pw-dump capture; not tried on the rig.
*(2026-12-24)*


**qpwgraph's node label is checked against the capture, and against
qpwgraph's source (#62).** *Before:* the one assumption #62 named, that
qpwgraph labels a node by `node.description`, falling back to the nick and
then `node.name`, was in the code as an inference from one device's labels.
The test of it against the real `pw-dump` (`fixtures/pw-dump-rig.json`)
asked only whether the saved names were among any of a node's names, so it
would have passed with the nick first. *Now:* a test takes every `node=`
label in the patchbay qpwgraph's GUI saved (`fixtures/patchbay-handmade.qpwgraph`)
whose node is in the capture, four of them, and requires each to be that
node's description, behind the application name for the tuner's ALSA
stream. Three of the four have a nick or `node.name` that differs, so the
test tells the three apart; with the nick put first in `_display_name`, it
fails on `Audient iD14`. The fallback below the description cannot be seen
in the capture, since no node qpwgraph saved a label for lacks one. It was
read instead from qpwgraph's source, `qpwgraph_registry_event_global` in
`src/qpwgraph_pipewire.cpp` on its main branch, read on 24 Dec 2026: the
description, else the nick, else `node.name`, else the word "node", with
`<application.name>/` in front when the application name is set and is not
the label itself. That is the order the code already used. Which qpwgraph
version Sonny's laptop runs was not checked. *(2026-12-24)*

**What the tool needs of elkpy's insides is in one place, checked against
the elkpy installed (#214).** *Before:* closing a connection
(`live.close_controller`) read and wrote elkpy's notification thread, loop,
`_async`, `tasks` and `_parent` and each sub-controller's `_parent`; the
print filter (`live.quiet_elkpy`) gave a list of elkpy's modules a `print`
of their own; and `live._controller` put `Confirmations` in place of
`command_responses`. elkpy 1.3.0 offers no public way to do any of the
three. Their tests use fakes built to 1.3.0's shape, so an elkpy that
changed would have left them green. *Now:* those reads and writes are
`elkpy_seam`'s alone, and `live` calls it; nothing else in `tool/src`
touches a private name of elkpy's or its stubs (searched). At run time the
seam does less, and never raises, on an elkpy it does not fit.
`tests/test_elkpy_seam.py` reads the installed elkpy, its objects and its
source: the version must be one the seam was read against (1.3.0); a real
connection must have every attribute the seam reads, and once closed must
be freed with the cyclic collector off; the modules that call `print` must
be exactly the ones given one; and elkpy must use `command_responses` by
storing, `.get` and `.pop` alone, the three `Confirmations` overrides. With
the seam made to leave a back-reference and to miss a printing module, the
tests fail on both. Run against elkpy 1.4.0 (Python 3.12), they fail two
ways, recorded in the dependencies page: what a move of the pin would have
to fit first. The rig container (Python 3.12) found a cycle the seam's test
names and `disarm` does not reach: a cancelled task of elkpy's keeps its
`CancelledError`, whose traceback holds `close_controller`'s frame, and so
the controller, while grpc's call holds the task. `close_controller` now
takes each cancelled task's error off it once they are done; the test
fails on 3.12 without that and passes with it, with grpcio 1.85.4 and
1.86.1 alike, and 3.13 never kept it. And an elkpy the seam does not fit is no
longer quiet: the first connection of a process says, once, on stderr, an
elkpy not in the versions it was read against and what of it is missing,
and /health carries it (`agent.elkpy`), since a close the seam cannot finish
leaves a connection's descriptors behind. Like every elkpy test they skip without elkpy, and CI's 3.14
leg and the rig container fail on such a skip. *(2026-12-24)*

**An amp per channel (#128), part 1: how to host more than one NAM.** *Before:*
one amp per rig, in one Carla, named `NAM` and set over OSC port 22752 as
plugin 0. Nobody knew what a second Carla would do. *Now:* a spike
(`tool/spikes/amp_hosting/`, run in a container on a dummy-driver jackd with
Ubuntu's Carla 2.5.8 and NAM v0.2.5) answers it, and
`docs/adr/0003-amp-per-channel.md` proposes one Carla per amped channel.
- Two Carlas started as the rig starts one today clash and say nothing. The
  second's plugin became `Carla.01/NAM`, and its OSC moved one port up.
- An OSC path is for the engine whose name it starts with, so today's
  `/Carla/0/…` works only because the engine is called `Carla`.
- With its own engine name, plugin name and OSC port, each Carla is
  addressed on its own. Restarting one, as a model change does, left the
  other playing with no silent block.
- One Carla holding both NAMs silenced both for about 0.3 s on a restart.
  Carla 2.5.8 can't change a model without one, since its OSC
  `set_custom_data` is a TODO.

The ADR keeps today's rig-level `amp:` as one NAM shared by every channel on
the guitar role, so no committed rig changes. It also says what each answer
to Sonny's two open questions (the tuner's input, and a vocal mic when both
iD14 inputs are instruments) would change. The CPU of two NAMs, the
dry-to-amped offset and a model change's gap are Sonny's to measure on the
rig. Proposed. *(2026-12-24)*

**An amp per channel (#128), part 2: the rig file and the compiler.** *Before:*
a rig had one amp or none, the rig's `amp:`, in front of every channel on the
guitar's input, and a channel could not refuse it. *Now:* ADR-0003 is
accepted, with Sonny's answers recorded, and the rig file takes both forms.
- A channel may carry its own `amp:`, compiled to `_amps`: its name, model,
  every knob, and the Carla engine name, plugin name and OSC port it will be
  started with (`Carla-<channel>`, `NAM-<channel>`, 22760 + 10 for each).
  A rig with both forms is refused, as is an amped channel's name too long
  for JACK.
- `amp: none` on a channel means no amp on it, in either form. Behind the
  shared amp it takes the socket dry while the rest stay behind the NAM
  (`_amp_dry`, which the amp patchbay reads).
- `rigfile.amp_per_channel` and `rigfile.shared_amp` convert between the
  forms, copying the knob values across. Each says what it did, and is
  refused where the other form can't say what the rig does.
- The shared amp may sit on another input: the rig-level `amp:` takes an
  `input:` role, the guitar's when left out. A save keeps it. Two inputs
  never share one amp (Sonny's decision): a conversion that would need it
  is refused.
- The tuner stays on iD14 input 1 (the guitar's role), the rule as it was.
- A start with channel amps is refused by name until part 3 starts them.
- Every committed rig compiles as before: `emit`, `patchbay generate` and
  `amp.prepare`, run for every rig under config/rigs/ and the frozen rigs
  against every machine file, gave the same files before and after, byte
  for byte. The two new fixture rigs are under `tool/tests/fixtures/amps/`.
Nothing here starts a second Carla yet. *(2026-12-24)*


**Recording groups: a rig records by group, not by channel (#400).**
*Before:* every channel's track had an output of its own, its stem, on
out 2-3, 4-5 or 6-7, so a rig had at most three channels, every channel was
recorded, and a take held a stem per channel. *Now:* a rig may say
`recording: {groups: [a, b, c]}` and put each channel in one group,
`group: a`, or in none. Then no channel has an output of its own, and each
group is a group track of the compiler's, `group_<name>`: its return, which
its channels' sends reach in place of the master's, then a send at unity
into the master's return, its own output the group's stem, the first group
on out 2-3. The group tracks come after every channel and the tuner and
before the master, the one place no group is a chunk late (the spike's
measurement, on CI's Sushi 1.3.0). A group's stem is its channels as the
master hears them, at their level, pan and mute, and a channel in no group
is in the master alone. With the outputs the master's and at most three
groups', a grouped rig's channels are held by its eight inputs alone. An
empty group keeps its track, so the outputs do not move; a take does not
record it. The take planner records the dry taps, each group with a channel
in it (`group_<name>.wav`) and the master; take.yaml says which channels
each group's stem holds, and `take check` holds the take to the rig in its
folder. The agent takes no group track for a channel and puts no plugin on
one; SAVE writes the groups back as they were; a live pan sends its new
right side where the left goes. A rig without `recording:` compiles exactly
as before: all 18 committed rigs on each of the three machine files, config
and patchbay, are byte for byte the same. schema_version stays 1. No
committed rig names groups yet, and the desk's Live switch and group
pickers are still to come. *(2026-12-24)*

**The machine file's Save no longer leaves a rig unable to start (#408, #418's review).**
*Before:* the Save refused only taking away a role a rig used. Making
guitar-in stereo, as the Devices screen's "Stereo, with the next port"
writes it, saved, and two rigs then failed to wire at their next start or
switch; an `output` kind on a capture saved; a role edit dropped the label
and kind it did not repeat; a tab could go into a label; a dict of ports
was taken and None a 500; every check read all of config/rigs/. *Now:* an
edit that takes a role away or rewires one (its ports, `mono_to_stereo`,
`kind`) compiles and wires every rig naming it against the edited file
and is refused naming any that would not come up, in the compiler's
words, and while a rig file will not read; with a graph, a kind its ports
contradict is refused; a role edit patches; labels refuse control
characters; config/rigs/ is read only when a role is taken away or
rewired. The busy refusal and two saves at once are tested. Not tried on
the rig.
*(2026-12-24)*

**The set-up screens on the desk (#408).**
*Before:* the set-up back end answered, but nothing on the desk used it:
naming a socket or moving a channel to another input meant editing a file.
*Now:* the Rigs tab's **Set up inputs and devices…** opens two screens over
the desk's body. **Inputs, tracks and outputs** shows the rig picked as
Sushi's 8 inputs, its tracks and 8 outputs, with how many of each it takes;
a channel's input, amp (the shared amp, greyed with the reason off its
role, its own, or No amp, `amp: none`), model and recording group, the
shared amp's input and model, the master's output and new groups are all
dropdowns. **This machine's devices** names a socket by picking what it is,
pairs it, labels it and sets a controller's port. Each change is checked
by the agent as it is made, and its refusals are shown in the compiler's
words; Save writes the machine file and then the rig, through the rig
files' own write (`GET`/`POST /rigs/{name}/layout`, new), and is held in
Play. With the rig up, the line says what a save will do, live or a
restart. The devices are read on open and on Refresh, never polled. Live
mode's switch has a place and is not built. Tested in Chromium against a
real agent over a temporary checkout and the rig's pw-dump capture; not
tried on the rig, nor in the glass skin, which is not in this branch.

**The machine file's Save: four small mends from #418's review (#408).**
*Before:* a rig that already failed to come up on this machine (a plugin
missing, a device it lacks) blocked every rewire of a role it named; a kind
saved offline, or with its ports unplugged, was a plain 200; a pw-dump ran
for any edit that gave `ports` or `kind`, changed or not; and a role named
as a mapping's key in a rig file was not seen. *Now:* only a rig the edit
stops coming up is refused, and one broken either way is a warning; an
unchecked kind is saved with a warning that says so; the graph is read
only for a role with a kind whose kind or ports change; and a mapping's
key counts as naming a role. Not tried on the rig.
*(2026-12-24)*

**An amp per channel (#128), part 2: the review's fixes.**
- A shared amp's `input:` that no channel plays from is refused at
  compile; it had put the amp in front of input 1 in silence.
- At the start, a shared amp off the guitar's role is wired only from a
  role of exactly one port. Otherwise it is left unwired, and the start
  says `THE AMP IS NOT WIRED` with the reason. The guitar's own fallback to
  Sushi's first input is unchanged.
- Converting to an amp per channel refuses a shared amp whose knobs a
  channel's `amp:` may not have, rather than writing a file the compiler
  refuses.
- A channel `amp:` must be on a mono channel.
- Converting to one shared amp refuses channels with different models
  unless the caller names the one to keep. It writes `input: guitar-in`
  when the caller says the file stated it.
- `selftest`'s probes, a load's note on the amp, the page's amp card and
  the desk's Add amp all follow the shared amp's role and `amp: none`
  instead of `guitar-in`. GET /amp now gives `role` and `dry`.
- Add amp counts a channel's own amp, and `doctor` lists channel-amp
  models.
- A guard over the frozen rigs checks that none compiles `_amps` or
  `_amp_dry`, and that each `_amp` is the file's `amp:` exactly.
  *(2026-12-24)*

**Recording groups, from the review (#400).** *Before:* GET /live listed a
group track as a channel, with a mix of its own, and GET /live/plugins gave
its return and send roles, so the desk drew a strip for it whose fader
POST /live/level refused. A take missing a group's stem passed `take check`.
A grouped rig was never counted against Sushi's 32 tracks, so a rig of 40
synth channels compiled to a config of 44 that Sushi 1.3.0 cannot load. A
group could be called `-a`, or a name so long its return passed 64
characters. A live pan whose left send's destination could not be read
sent the right side to the master's return, past the channel's group.
*Now:* the group tracks are left out of GET /live, its mix and GET
/live/plugins as the tuner's are, and the rack gives a reading that still
has one no strip. A take of a grouped rig needs the stem of each group with
a channel in it, at the start and in `take check`. Every rig is counted:
channels, the tuner, the groups and the master, at most 32 (`MAX_TRACKS`),
refused with the sum, so whatever compiles a rig to check its layout has
the compiler's count and words. A group's name matches the names' rule itself,
and its return must fit it, so a name is at most 51 characters. A live pan
reads the left send's destination before it adds anything, and refuses
with the channel as it was where it cannot. And a guard for "existing rigs
unchanged": every frozen rig, the synth fixture's included, on every frozen
machine file, config and patchbay, held by sha256 per pair in
tool/tests/fixtures/compiled-sha256.json (60 pairs, 55 compiled, 5 refused
for a role the machine lacks), the same on master as on this change, with
the step to regenerate it in tool/tests/test_compiled_unchanged.py.
*(2026-12-24)*

**The set-up screens: recording groups renamed, removed, and recorded as
the master alone (#408).** *Before:* the screens could add a group and put a
channel in it, and nothing else: no way back to a stem per channel, no
rename, no removal, and no group on the tracks plate. *Now:* "Records" is a
dropdown, a stem per channel, in groups, or the master alone (`groups: []`,
offered by name); a group's name is edited in place, renaming it on every
channel in the same save; Remove takes a group away and clears its
channels' `group:`, and the last one gone is a stem per channel again, no
`recording:`; the tracks plate lists each group, greyed with none in it,
from the check's track kinds (`rigfile.is_group_track`, `is_tuner_track`).
Saving the running rig's groups restarts it at the reload, and the line
says so, with why, before Save. Tested in Chromium against the fake rig;
not tried on the rig. *(2026-12-24)*
