# synth-lead exited on `sushi-rig up` (19 Nov, XPS 9320)

**Since fixed** (note added 2026-12-22): all four suggested changes below are
on master, from #188 in PR #198 (merged 2026-11-20). `plugins add` and
`assemble` now search `/usr/lib/lv2` and then the multiarch folder
(`plugins.default_sources`). A URI with no provider names the folder that
has it and the `--from` to use. `up`, the agent's start and a rig switch
check `plugins/` before starting Sushi (`rig.check_plugins`). Tests cover a
bundle found only in a multiarch folder. `up` exiting 1 after "Sushi exited
during startup" is now pinned by a test. The file and line numbers below are
as they were on 19 Nov. The MANIFEST entry for #188 has the detail.

## Symptom

`sushi-rig up --rig synth-lead` printed "Sushi exited during startup" and stopped everything it had started. `sushi.log` said only:

    Failed to load tracks from the Json config file.

This happened after running `sudo apt install calf-plugins abgate guitarix-lv2`, `scripts/build-string-machine-chorus.sh ~/Sushi/plugins` and `sushi-rig plugins add`.

## Root cause

- **Calf is in a different folder.** Ubuntu's `calf-plugins` installs into the multiarch folder `/usr/lib/x86_64-linux-gnu/lv2/calf.lv2`, not `/usr/lib/lv2`.
- **`plugins add` only searches `/usr/lib/lv2` by default.** That default is `SYSTEM_LV2_DIR` in `tool/src/sushi_rig/plugins.py:62`, used by `cli.py:110` and `cli.py:116`. So it could not find `http://calf.sourceforge.net/plugins/EnvelopeFilter`, which synth-lead's `filter` uses.
- **`add` is all-or-nothing.** That one miss meant it copied none of the bundles, including the guitarix and abGate ones it could find in `/usr/lib/lv2`. It said so ("1 required plugin URI(s) have no provider in …/plugins and /usr/lib/lv2") and exited 1.
- **What `plugins check` showed:** 8 required URIs with no provider in `plugins/`: Calf EnvelopeFilter, `hippie.lt/lv2/gate` (abGate), and guitarix bmp, flanger, shimmizita, tremolo, zita_rev1_stereo and echocat.
- **Why Sushi quit:** the rig loads plugins only from `plugins/`. Sushi could not build the chain and quit with the bare "Failed to load tracks" line.

## What was changed (laptop only, nothing in the repo)

```bash
sushi-rig plugins add --from /usr/lib/lv2 --from /usr/lib/x86_64-linux-gnu/lv2
```

- **Copied into `plugins/`** (git-ignored): `abGate.lv2`, `calf.lv2`, `gx_bmp.lv2`, `gx_flanger.lv2`, `gx_shimmizita.lv2`, `gx_tremolo.lv2`, `gx_zita_rev1.lv2`, `gxechocat.lv2`.
- **`plugins check`:** all 65 required plugin URIs resolve with LV2_PATH set to `plugins/` alone.
- **Libraries:** `ldd` on the new `.so` files shows no missing libraries.
- **`up --rig synth-lead --headless`:** all five processes start: fmit, qpwgraph, recorder, sushi and the amp (Neve 2).
- **Chain:** the running chain matches the file. `lead` is compressor, fuzz, filter and echo, with stereo copies where needed; master is master_limiter.

## Suggested repo changes (not made)

1. **Default sources** (`plugins.py` / `cli.py`): search `/usr/lib/lv2`, then `/usr/lib/<multiarch>/lv2` where it exists, for both `add` and `assemble`. The multiarch triplet can come from `sysconfig.get_config_var("MULTIARCH")` or a glob of `/usr/lib/*-linux-gnu/lv2`.
2. **The "no provider" message:** when a missing URI exists elsewhere on the system's LV2 path, name that folder and the `--from` that would pick it up.
3. **Plugin check in `up`:** run the plugins check before starting Sushi, so a missing bundle is named instead of the generic "Failed to load tracks".
4. **A test** for (1): a Calf-style bundle that is only in a multiarch folder is found by `add` with default sources.

## Checked / not checked

- **Checked:** `plugins check` and `plugins add` both exit 1 when they fail, so scripts can rely on them.
- **Not checked:** whether `sushi-rig up` exits non-zero after "Sushi exited during startup". It ran through the agent, and its exit status was not captured.
- **Not checked:** the synth-lead plugins (Calf filter and the rest) were not listened to or measured, only confirmed to load.

## Unrelated, not touched

On master, the laptop's working tree shows six `config/rigs/electric-*.yaml` files deleted and `clean.yaml` modified. The rig files `chorus.yaml`, `clean-hall.yaml`, `delay.yaml` and `own-skin.yaml` are untracked.
